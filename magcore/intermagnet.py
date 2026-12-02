"""Substitute base-station data from a public INTERMAGNET geomagnetic
observatory, for surveys where no local base station was measured at all.

A local base log captures the true local diurnal (Sq) variation plus
whatever local/instrumental noise it happens to have. A remote observatory
cannot capture the local part, but the diurnal correction applied elsewhere
in this app (processing/diurnal.py::apply_diurnal_correction) only ever
uses (base_interp - reference_within_flight_window) - i.e. it removes the
*variation* relative to the survey window's own mean, never the absolute
field level. That means a remote station's absolute baseline offset from
the true local field cancels out automatically, so its time series can be
plugged in as a drop-in "base_raw" substitute to capture the shared,
regional/solar-driven part of the variation (a reasonable approximation
when nothing local was recorded), while still missing any genuinely local
diurnal/cultural signal a real local base station would have caught.

Two ways to get an observatory's data into this shape:
  - parse_iaga2002(): parse an IAGA-2002 text file (the standard format
    INTERMAGNET/observatories publish), whether fetched automatically or
    downloaded by hand from https://intermagnet.org and uploaded.
  - fetch_iaga2002_text(): pull that same text automatically from the BGS
    Global INTERMAGNET Node's public web service, for observatories/dates
    the network policy of wherever this server runs allows reaching.
"""
from __future__ import annotations

import json
import math
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from .despike import despike


class IagaParseError(ValueError):
    pass


class IntermagnetFetchError(RuntimeError):
    pass


class IntermagnetUnavailable(IntermagnetFetchError):
    """The service could not be reached or kept failing - says nothing
    about whether the data exists, so it is worth asking again later."""


@dataclass
class IagaObservatoryData:
    station_name: str
    iaga_code: str
    lat: float | None
    lon: float | None
    elevation_m: float | None
    reported: str
    df: pd.DataFrame  # columns: timestamp, mag (nT total field)
    # Total field computed from the vector components, for files that
    # report a scalar F *and* X/Y/Z (or H/Z): the same quantity from a
    # second instrument, which is how a disturbed scalar record is told
    # from a real change of the field - see combine_observatory_files.
    # Columns timestamp, mag; None when the file has only one of the two.
    df_vector: pd.DataFrame | None = None


# Component-code combinations that can be turned into a total field F
# without needing declination (D), which IAGA-2002 files store in units
# (minutes vs. degrees) that vary enough between sources to be a footgun
# for an unattended conversion - so if a file doesn't report F directly or
# give us X/Y/Z or H/Z to combine, we raise rather than guess.
def _total_field(values: dict[str, np.ndarray]) -> np.ndarray:
    if "F" in values:
        return values["F"]
    if {"X", "Y", "Z"}.issubset(values):
        return np.sqrt(values["X"] ** 2 + values["Y"] ** 2 + values["Z"] ** 2)
    if {"H", "Z"}.issubset(values):
        return np.sqrt(values["H"] ** 2 + values["Z"] ** 2)
    raise IagaParseError(
        f"총자력(F)을 계산할 수 없는 성분 조합입니다: {sorted(values)} "
        "(F, 또는 X/Y/Z, 또는 H/Z 성분이 필요합니다 - 편각(D)만으로는 변환하지 않습니다)."
    )


_HEADER_LABEL_END = 24  # IAGA-2002 fixed-width header: label occupies columns [1:24)
_FILL_THRESHOLD = 90000.0  # standard fill value is 99999.00; anything this large is missing


def parse_iaga2002(text: str) -> IagaObservatoryData:
    """Parse IAGA-2002 formatted text (as published by INTERMAGNET
    observatories/GINs) into an IagaObservatoryData with a (timestamp, mag)
    DataFrame ready to use as a diurnal-correction base series."""
    lines = text.splitlines()
    header, data_start = _parse_iaga_header(lines)

    if data_start is None or data_start >= len(lines):
        raise IagaParseError("IAGA-2002 형식이 아닙니다 (DATE로 시작하는 컬럼 헤더 줄을 찾을 수 없음).")

    reported = header.get("Reported", "").strip()
    components = [c for c in reported if c.isalpha()]
    if not components:
        raise IagaParseError("헤더에 'Reported' 필드(측정 성분, 예: XYZF)가 없습니다.")

    timestamps: list = []
    values_by_component: dict[str, list] = {c: [] for c in components}
    for line in lines[data_start:]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        tokens = line.split()
        if len(tokens) < 3 + len(components):
            continue
        date_str, time_str = tokens[0], tokens[1]
        value_tokens = tokens[3 : 3 + len(components)]
        try:
            ts = pd.Timestamp(f"{date_str} {time_str}")
            vals = [float(v) for v in value_tokens]
        except ValueError:
            continue
        timestamps.append(ts)
        for c, v in zip(components, vals):
            values_by_component[c].append(v)

    if not timestamps:
        raise IagaParseError("IAGA-2002 자료에서 유효한 데이터 행을 찾지 못했습니다.")

    arrays = {c: np.array(v, dtype=float) for c, v in values_by_component.items()}
    for arr in arrays.values():
        arr[arr >= _FILL_THRESHOLD] = np.nan

    mag = _total_field(arrays)
    df = pd.DataFrame({"timestamp": pd.to_datetime(timestamps), "mag": mag})
    df = df.dropna(subset=["mag"]).sort_values("timestamp").reset_index(drop=True)

    df_vector = None
    vector_only = {c: v for c, v in arrays.items() if c != "F"}
    if "F" in arrays and ({"X", "Y", "Z"}.issubset(vector_only) or {"H", "Z"}.issubset(vector_only)):
        df_vector = pd.DataFrame({"timestamp": pd.to_datetime(timestamps), "mag": _total_field(vector_only)})
        df_vector = df_vector.dropna(subset=["mag"]).sort_values("timestamp").reset_index(drop=True)
    if df.empty and df_vector is not None and not df_vector.empty:
        # the scalar magnetometer recorded nothing (F is all fill values)
        # but the components are there: the file still has a total field
        df, df_vector = df_vector, None
    if df.empty:
        raise IagaParseError("총자력 계산 후 유효한 데이터가 남지 않았습니다 (결측값 비율이 너무 높음).")

    return replace(_station_from_header(header), reported=reported, df=df, df_vector=df_vector)


def _parse_iaga_header(lines: list[str]) -> tuple[dict[str, str], int | None]:
    """IAGA-2002 header fields, and the index of the first data line
    (None if the column-heading line was not reached)."""
    header: dict[str, str] = {}
    for i, line in enumerate(lines):
        stripped = line.rstrip()
        if stripped.startswith(("DATE", "date")):
            return header, i + 1
        if line.startswith(" ") and not line.startswith(" #"):
            content = stripped[:-1] if stripped.endswith("|") else stripped
            label = content[1:_HEADER_LABEL_END].strip()
            value = content[_HEADER_LABEL_END:].strip()
            if label:
                header[label] = value
    return header, None


def _station_from_header(header: dict[str, str]) -> IagaObservatoryData:
    """Station identity and position from header fields alone, no data."""
    lat = _parse_float(header.get("Geodetic Latitude"))
    lon = _parse_float(header.get("Geodetic Longitude"))
    if lon is not None and lon > 180:
        lon -= 360  # IAGA-2002 reports longitude as 0-360 east; normalize to -180..180
    return IagaObservatoryData(
        station_name=header.get("Station Name", "").strip() or header.get("IAGA CODE", "").strip() or "unknown",
        iaga_code=(header.get("IAGA CODE", "") or header.get("IAGA Code", "")).strip(),
        lat=lat,
        lon=lon,
        elevation_m=_parse_float(header.get("Elevation")),
        reported=header.get("Reported", "").strip(),
        df=pd.DataFrame({"timestamp": pd.Series(dtype="datetime64[ns]"), "mag": pd.Series(dtype="float64")}),
    )


def _parse_float(value: str | None) -> float | None:
    if not value:
        return None
    m = re.search(r"-?\d+\.?\d*", value)
    return float(m.group()) if m else None


# A day's scalar F is set aside for the total field computed from X/Y/Z
# when the two part ways by more than this (95th percentile of the
# departure from the day's own median difference). Measured on the
# Cheongyang (CYG) provisional 1-minute files of 2026-11:
#
#   day     |F - F(XYZ)|, 95th pct   minute-to-minute std, 00-08 UTC
#                                    F        F(XYZ)
#   11-03   0.16 nT                  0.11     0.11
#   11-10   0.17                     0.24     0.24
#   11-11   5.5                      0.72     0.23
#   11-12   0.12                     0.17     0.18
#
# On 11-11 the scalar record ran up to 9.5 nT low between 02 and 08 UTC
# (11-17 h local - working hours) with 3 nT jumps from one minute to the
# next that the fluxgate did not see. A real change of the field reaches
# both instruments, and against three other observatories (KNY, KAK, MMB)
# the XYZ-derived series differenced as quietly as on any other day (0.19
# to 0.23 nT per minute) while the scalar one did not (0.71 to 0.72): the
# scalar sensor was disturbed. Used as the base, that day's F would have
# put up to 8 nT of it into the drone data flown that afternoon.
_SCALAR_VECTOR_DISAGREEMENT_NT = 1.0


# Fewer minutes than this with both a scalar and a vector reading and the
# day's difference between the two is not measured from that day.
_MIN_SCALAR_VECTOR_OVERLAP = 30


def _scalar_and_vector(data: IagaObservatoryData) -> pd.DataFrame:
    """The file as (timestamp, mag, mag_vector): the total field it reports
    and, where the file also carries the components, the total field
    computed from them. Either may be missing at a given time - a scalar
    magnetometer that was off for an hour leaves fill values in F while
    X/Y/Z run on."""
    f = data.df[["timestamp", "mag"]]
    if data.df_vector is None or data.df_vector.empty:
        return f.assign(mag_vector=np.nan)
    v = data.df_vector.rename(columns={"mag": "mag_vector"})
    return f.merge(v, on="timestamp", how="outer").sort_values("timestamp", kind="stable").reset_index(drop=True)


def _reconcile_scalar_with_vector(rows: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """One total-field value per row from the scalar and the vector-derived
    columns, day by day (`rows` has timestamp, mag, mag_vector, day):

      - a day whose scalar record disagrees with the vector one
        (_SCALAR_VECTOR_DISAGREEMENT_NT) is taken from the vector one;
      - on any other day the scalar record is used, and minutes it is
        missing are filled from the vector one.

    Vector values are shifted by the day's median (scalar - vector), so the
    record keeps the scalar level throughout; a day with too little overlap
    to measure that takes the median of the other days' (zero when no day
    has one - then everything is on the vector level and still consistent).

    Returns the rows that ended up with a value, and per day (ISO date)
    what was done: {"scalar_disagreement": {...} | None, "n_from_vector": n}."""
    rows = rows.copy()
    diff = rows["mag"] - rows["mag_vector"]
    groups = rows.groupby("day").groups
    offsets: dict = {}
    for day, idx in groups.items():
        dd = diff.loc[idx].dropna()
        if len(dd) >= _MIN_SCALAR_VECTOR_OVERLAP:
            offsets[day] = float(dd.median())
    fallback = float(np.median(list(offsets.values()))) if offsets else 0.0

    done: dict[str, dict] = {}
    for day, idx in groups.items():
        offset = offsets.get(day, fallback)
        has_vector = rows.loc[idx, "mag_vector"].notna()
        disagreement = None
        if day in offsets:
            departure = (diff.loc[idx].dropna() - offset).abs()
            p95 = float(departure.quantile(0.95))
            if p95 > _SCALAR_VECTOR_DISAGREEMENT_NT:
                disagreement = {"p95_nt": p95, "max_nt": float(departure.max())}
        take = has_vector if disagreement is not None else (has_vector & rows.loc[idx, "mag"].isna())
        take_idx = take[take].index
        rows.loc[take_idx, "mag"] = rows.loc[take_idx, "mag_vector"] + offset
        done[day.date().isoformat()] = {
            "scalar_disagreement": disagreement,
            # minutes the scalar record did not have, when it was not set aside as a whole
            "n_filled_from_vector": 0 if disagreement is not None else int(len(take_idx)),
        }
    return rows[rows["mag"].notna()].reset_index(drop=True), done


def combine_observatory_files(files: list[tuple[str, str]]) -> tuple[IagaObservatoryData, dict]:
    """A folder of IAGA-2002 files downloaded by hand from one observatory
    (one file per day, as the observatory's own site hands them out - e.g.
    the Korea Meteorological Administration's Cheongyang files,
    cyg20261103pmin.min) as one base series.

    `files` is (file name, text) for everything found in the folder. Files
    that are not IAGA-2002 are passed over and listed in the report rather
    than failing the whole folder - a download folder holds other things.
    What is refused outright is a folder mixing two observatories: their
    absolute levels differ by hundreds of nT, and joined end to end that
    difference would be read as a change of the field between two days.

    Where two files cover the same day (the 1-minute and the 1-second file
    of that day), the one with more samples is used for that day and the
    other is reported as not used.

    A day on which the file's scalar F and its own X/Y/Z disagree is taken
    from X/Y/Z instead, and minutes the scalar record is missing are filled
    from X/Y/Z - see _reconcile_scalar_with_vector, and the note at
    _SCALAR_VECTOR_DISAGREEMENT_NT for the day that made this necessary.

    The report says, per day, which file supplied it, its sampling interval,
    how much of the day is present (missing minutes are stored as 99999 and
    dropped by parse_iaga2002) and where X/Y/Z stood in for F."""
    parsed: list[tuple[str, IagaObservatoryData, dict]] = []
    skipped: list[dict] = []
    for name, text in files:
        try:
            data = parse_iaga2002(text)
        except IagaParseError as exc:
            skipped.append({"name": name, "reason": str(exc)})
            continue
        header, _ = _parse_iaga_header(text.splitlines())
        parsed.append((name, data, header))
    if not parsed:
        raise IagaParseError(
            "폴더에서 관측소 자료(IAGA-2002 형식, 예: cyg20261103pmin.min)를 찾지 못했습니다."
            + (f" 읽지 못한 파일 {len(skipped)}개 - 첫 번째: {skipped[0]['name']}: {skipped[0]['reason']}" if skipped else "")
        )

    stations = {(d.iaga_code or d.station_name).upper(): d for _, d, _ in parsed}
    if len(stations) > 1:
        raise IagaParseError(
            "폴더에 서로 다른 관측소의 파일이 섞여 있습니다 (" + ", ".join(sorted(stations)) + "). "
            "관측소마다 기준 자력값이 달라 이어 붙일 수 없습니다 - 한 관측소의 파일만 남겨 주세요."
        )

    frames = []
    for i, (_, data, _) in enumerate(parsed):
        f = _scalar_and_vector(data)
        f["file"] = i
        f["day"] = f["timestamp"].dt.normalize()
        frames.append(f)
    rows = pd.concat(frames, ignore_index=True)
    counts = rows.groupby(["day", "file"]).size().rename("n").reset_index()
    # most samples wins a day; a tie goes to the file listed first
    best = counts.sort_values(["day", "n", "file"], ascending=[True, False, True]).drop_duplicates("day")
    chosen = dict(zip(best["day"], best["file"]))
    rows = rows[rows["file"] == rows["day"].map(chosen)]
    rows = rows.sort_values("timestamp", kind="stable").drop_duplicates("timestamp", keep="first").reset_index(drop=True)
    rows, reconciled = _reconcile_scalar_with_vector(rows)

    days = []
    for day, part in rows.groupby("day"):
        step = part["timestamp"].diff().dt.total_seconds().median() if len(part) > 1 else float("nan")
        expected = 86400.0 / step if step and step > 0 else float("nan")
        name, _, header = parsed[int(part["file"].iloc[0])]
        days.append({
            # scalar_disagreement: set when the day's scalar F was disturbed and X/Y/Z was used;
            # n_filled_from_vector: minutes missing from F that X/Y/Z supplied
            **reconciled[day.date().isoformat()],
            "date": day.date().isoformat(),
            "file": name,
            "n_points": int(len(part)),
            "interval_seconds": float(step) if step == step else None,
            "coverage_frac": float(min(1.0, len(part) / expected)) if expected == expected else None,
            "data_type": header.get("Data Type", "").strip() or None,
        })
    used = {d["file"] for d in days}
    not_used = [name for name, _, _ in parsed if name not in used]

    first = parsed[0][1]
    combined = replace(first, df=rows[["timestamp", "mag"]].copy())
    report = {
        "n_files_read": len(parsed),
        "days": days,
        "files_not_used": not_used,          # a denser file covers the same day
        "files_skipped": skipped,            # not IAGA-2002
    }
    return combined, report


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# BGS Edinburgh is one of INTERMAGNET's three official Global INTERMAGNET
# Nodes (GINs) and serves definitive/adjusted/reported minute data for the
# whole INTERMAGNET network through this public web service. Reachability
# depends on the deploying server's own outbound network policy - see
# fetch_iaga2002_text's docstring.
_GIN_BASE_URL = "https://imag-data.bgs.ac.uk/GIN_V1/GINServices"


def fetch_iaga2002_text(iaga_code: str, start_date: date, days: int = 2, timeout_seconds: float = 20.0) -> str:
    """Download `days` days of minute-resolution IAGA-2002 data for
    observatory `iaga_code` starting at `start_date`, from the BGS
    INTERMAGNET GIN web service.

    This makes a live outbound HTTPS request. It has not been exercised
    against the real service in every deployment environment - some
    networks (locked-down corporate/sandboxed egress policies in
    particular) block it entirely, in which case this raises
    IntermagnetFetchError and the caller should fall back to a manually
    downloaded IAGA-2002 file instead (see the /base/iaga2002 upload
    endpoint, which uses the same parse_iaga2002() and needs no outbound
    network access at all)."""
    if not re.fullmatch(r"[A-Za-z0-9]{3,4}", iaga_code or ""):
        raise IntermagnetFetchError(f"올바르지 않은 IAGA 관측소 코드입니다: {iaga_code!r}")

    params = _gin_params(iaga_code, start_date, days)
    resp = _gin_get(params, timeout_seconds)
    if resp.status_code != 200:
        raise IntermagnetFetchError(
            f"INTERMAGNET 서버가 오류를 반환했습니다 (HTTP {resp.status_code}). "
            "관측소 코드/날짜를 확인하거나, 해당 날짜 자료가 아직 게시되지 않았을 수 있습니다."
        )
    text = resp.text
    if "Reported" not in text or "DATE" not in text:
        raise IntermagnetFetchError("응답이 IAGA-2002 형식이 아닙니다 - 관측소 코드나 날짜를 확인하세요.")
    return text


def _gin_params(iaga_code: str, start_date: date, days: int) -> dict:
    return {
        "Request": "GetData",
        "format": "IAGA2002",
        "testObsys": "0",
        "observatoryIagaCode": iaga_code.upper(),
        # Total samples per UTC day, not a word - the GIN service silently
        # rejects/misinterprets a non-numeric value here. 1440 = one-minute
        # cadence (60*24), the standard INTERMAGNET publication resolution
        # and plenty fine for diurnal correction (confirmed against a
        # known-working third-party GIN client's exact request string,
        # which uses 86400 for 1-second data - 1440 is the minute-cadence
        # equivalent of that same numeric convention).
        "samplesPerDay": "1440",
        "publicationState": "adj-or-rep",
        "recordTermination": "UNIX",
        "dataStartDate": f"{start_date.isoformat()}T00:00:00.000Z",
        "dataDuration": str(max(1, int(days))),
    }


def _gin_get(params: dict, timeout_seconds: float, stream: bool = False):
    """GET from the GIN service, retrying what is worth retrying.

    A timeout or a 5xx is usually the service or the line having a bad
    moment, not a verdict on the data - and a single one of those used to
    cost a whole station its place in the blend. Retried a couple of times
    with a short pause; a 4xx (no such data) is answered at once. Measured
    against the service on a bad day: single-day requests took 4-22 s and
    about a third failed outright, the same station succeeding minutes
    later.
    """
    kwargs = {"params": params, "timeout": timeout_seconds}
    if stream:
        kwargs["stream"] = True
    for attempt in range(_FETCH_ATTEMPTS):
        try:
            resp = requests.get(_GIN_BASE_URL, **kwargs)
        except requests.RequestException as exc:
            if attempt + 1 < _FETCH_ATTEMPTS:
                _sleep(_FETCH_BACKOFF_SECONDS[attempt])
                continue
            raise IntermagnetUnavailable(
                f"INTERMAGNET 관측소 자료 요청에 실패했습니다 (네트워크 접근이 막혀 있을 수 있습니다): {exc}"
            ) from exc
        if resp.status_code >= 500 or resp.status_code == 429:
            if attempt + 1 < _FETCH_ATTEMPTS:
                _sleep(_FETCH_BACKOFF_SECONDS[attempt])
                continue
            raise IntermagnetUnavailable(
                f"INTERMAGNET 서버가 계속 오류를 반환했습니다 (HTTP {resp.status_code}) - 잠시 후 다시 시도하세요."
            )
        return resp
    return resp


def fetch_observatory_header(
    iaga_code: str, d: date, timeout_seconds: float = 15.0
) -> IagaObservatoryData | None:
    """Where an observatory is, read from the header of a response and
    nothing more. None if the station cannot be reached right now.

    Choosing stations only needs their positions, and those sit in the
    first ~2 KB of a day's file; the rest is ~100 KB of minute data. On a
    slow line that difference is most of the wait - measured at 3.6-5.7 s
    to the header against 10-46 s for the whole day - so the response is
    read only as far as the column-heading line and then dropped.
    Observatories do not move, so a position once read is remembered
    (see _remember_station) and never fetched again.
    """
    known = _known_station(iaga_code)
    if known is not None:
        return known
    if not re.fullmatch(r"[A-Za-z0-9]{3,4}", iaga_code or ""):
        return None
    try:
        resp = _gin_get(_gin_params(iaga_code, d, 1), timeout_seconds, stream=True)
    except IntermagnetFetchError:
        return None
    try:
        if resp.status_code != 200:
            return None
        buf = b""
        try:
            for chunk in resp.iter_content(2048):
                buf += chunk
                k = buf.find(b"\nDATE")
                if k >= 0 and buf.find(b"\n", k + 1) >= 0:
                    break
        except requests.RequestException:
            pass
        text = buf.decode("utf-8", errors="replace")
        if "\nDATE" not in text:
            text = resp.text      # stream not honoured - the whole body is here anyway
        header, data_start = _parse_iaga_header(text.splitlines())
        if data_start is None:
            return None
        station = _station_from_header(header)
    except requests.RequestException:
        return None
    finally:
        close = getattr(resp, "close", None)
        if callable(close):
            close()
    if station.lat is None or station.lon is None or not station.iaga_code:
        return None
    _remember_station(station)
    return station


def _stations_file() -> Path:
    return _cache_dir() / "stations.json"


_stations_lock = threading.Lock()


def _known_station(iaga_code: str) -> IagaObservatoryData | None:
    with _stations_lock:
        try:
            known = json.loads(_stations_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
    entry = known.get(iaga_code.upper())
    if not entry:
        return None
    return replace(
        _station_from_header({}),
        station_name=entry.get("name") or iaga_code.upper(),
        iaga_code=iaga_code.upper(),
        lat=entry["lat"],
        lon=entry["lon"],
        elevation_m=entry.get("elevation_m"),
    )


def _remember_station(station: IagaObservatoryData) -> None:
    if station.lat is None or station.lon is None or not station.iaga_code:
        return
    with _stations_lock:
        path = _stations_file()
        try:
            known = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            known = {}
        code = station.iaga_code.upper()
        entry = {"name": station.station_name, "lat": station.lat, "lon": station.lon,
                 "elevation_m": station.elevation_m}
        if known.get(code) == entry:
            return
        known[code] = entry
        try:
            path.write_text(json.dumps(known, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass


_FETCH_ATTEMPTS = 3
_FETCH_BACKOFF_SECONDS = (1.0, 3.0)
_sleep = time.sleep          # indirection so tests do not actually wait

# Parallel requests to the GIN service. Enough to turn a few dozen
# sequential day requests into a few seconds; few enough to stay a polite
# client of a shared public service.
_FETCH_WORKERS = 6

# Set to a directory to keep downloaded observatory days between runs
# (tests point it at a temporary directory). Unset: the app's own data dir.
CACHE_DIR_ENV = "MAGNETIC_INTERMAGNET_CACHE_DIR"


def _cache_dir() -> Path:
    override = os.environ.get(CACHE_DIR_ENV)
    if override:
        path = Path(override)
    else:
        from .paths import data_dir
        path = data_dir() / "intermagnet_cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def fetch_observatory_day(
    iaga_code: str, d: date, timeout_seconds: float = 15.0
) -> IagaObservatoryData | None:
    """One observatory, one UT day - from the local cache if it has been
    fetched before, otherwise from the service. None if the day cannot be
    had right now. See fetch_observatory_day_text for what is cached."""
    found = fetch_observatory_day_text(iaga_code, d, timeout_seconds)
    return found[1] if found is not None else None


def fetch_observatory_day_text(
    iaga_code: str, d: date, timeout_seconds: float = 15.0
) -> tuple[str, IagaObservatoryData] | None:
    """The same day as the IAGA-2002 text the service sent and what it
    parses to - the text is what combine_observatory_files reads, so a
    downloaded day goes through the checks a hand-downloaded file does.

    Only a day that came back substantially complete is cached, and never
    one from the last two days, which may still be filling in. So a run
    cut short by a bad connection keeps everything it did get, and running
    it again only asks for what is missing - rather than starting over and
    meeting the same timeouts on the same requests.
    """
    code = iaga_code.upper()
    cache_file = _cache_dir() / f"{code}_{d.isoformat()}.iaga2002"
    if cache_file.exists():
        try:
            text = cache_file.read_text(encoding="utf-8")
            data = parse_iaga2002(text)
            if _day_coverage(data.df, d) >= _MIN_DAY_COVERAGE:
                return text, data
        except (OSError, IagaParseError):
            pass
    if day_known_unpublished(code, d):
        return None
    try:
        text = fetch_iaga2002_text(code, d, days=1, timeout_seconds=timeout_seconds)
        data = parse_iaga2002(text)
    except IntermagnetUnavailable:
        return None
    except (IntermagnetFetchError, IagaParseError):
        # The service answered, and the answer was "nothing usable" - a
        # station that does not publish to the network, or a day it has
        # not published (a file of fill values). Remembered for a while,
        # so the next run does not spend a slow request finding out again:
        # on the HaeNam survey five such stations cost 242 requests and
        # half an hour on every run before this.
        _mark_unpublished(code, d)
        return None
    _remember_station(data)
    if _day_coverage(data.df, d) >= _MIN_DAY_COVERAGE and d <= date.today() - timedelta(days=2):
        try:
            cache_file.write_text(text, encoding="utf-8")
        except OSError:
            pass
    return text, data


# The observatory a survey in Korea uses when it has no base of its own -
# see the comparison in docs/TECHNICAL_MANUAL.md 3.7.0 (Cheongyang alone
# against blends with observatories 560 km and more away).
CHEONGYANG_IAGA_CODE = "CYG"


def fetch_observatory_record(
    iaga_code: str, dates: list[date], timeout_seconds: float = 20.0
) -> tuple[IagaObservatoryData, dict]:
    """Exactly the given days of one observatory, downloaded and joined
    the way a folder of its day files is (combine_observatory_files): the
    scalar record checked against the components day by day, holes in F
    filled - "청양 자료 내려받기", for when the files were not downloaded
    by hand.

    Checked 2026-12-02 against the four Cheongyang files downloaded by
    hand for the GaSaDo survey (11-03, 11-10 to 11-12): what the service
    sends is the same record - 1,440 minutes a day, F and X/Y/Z identical
    to 0.000 nT, the same "Provisional" data type - at about 2 s a day,
    and the day before the check was already there.

    A day the service does not have is not estimated from its neighbours
    (fetch_observatory_dates does that for a blend of stations); it is
    left out and named in the report's `dates_not_available`, so the
    flight-day coverage shows it as missing."""
    code = (iaga_code or "").upper()
    if not re.fullmatch(r"[A-Z0-9]{3,4}", code):
        raise IntermagnetFetchError(f"올바르지 않은 IAGA 관측소 코드입니다: {iaga_code!r}")
    wanted = sorted(set(dates))
    if not wanted:
        raise IntermagnetFetchError("내려받을 날짜가 없습니다.")
    with ThreadPoolExecutor(max_workers=min(_FETCH_WORKERS, len(wanted))) as pool:
        found = list(pool.map(lambda d: fetch_observatory_day_text(code, d, timeout_seconds), wanted))
    files = [(f"{code} {d.isoformat()} (내려받음)", f[0]) for d, f in zip(wanted, found) if f is not None]
    missing = [d.isoformat() for d, f in zip(wanted, found) if f is None]
    if not files:
        raise IntermagnetFetchError(
            f"{code} 관측소의 {wanted[0].isoformat()}"
            + (f" ~ {wanted[-1].isoformat()}" if len(wanted) > 1 else "")
            + " 자료를 받아오지 못했습니다. 인터넷 연결을 확인하거나(자료 서버에 닿지 않을 수 있습니다), "
            "그 날짜 자료가 아직 게시되지 않았을 수 있습니다. 직접 받은 파일이 있으면 폴더 선택으로 넣을 수 있습니다."
        )
    data, report = combine_observatory_files(files)
    # a file holds exactly its day, but nothing outside the asked-for days is kept either way
    keep = set(wanted)
    data = replace(data, df=data.df[data.df["timestamp"].dt.date.isin(keep)].reset_index(drop=True))
    report["days"] = [d for d in report["days"] if date.fromisoformat(d["date"]) in keep]
    report["downloaded"] = True
    report["dates_not_available"] = missing
    return data, report


# How long a "nothing published for that day" answer is trusted before the
# day is asked about again. Long enough to cover repeated runs while the
# base is being built; short enough that a day published late is picked up.
_UNPUBLISHED_TTL_SECONDS = 3 * 24 * 3600


def _unpublished_marker(code: str, d: date) -> Path:
    return _cache_dir() / f"{code.upper()}_{d.isoformat()}.none"


def _mark_unpublished(code: str, d: date) -> None:
    try:
        _unpublished_marker(code, d).touch()
    except OSError:
        pass


# How long a station that answered nothing at all - while others answered
# - is left out before being tried again. Short, because unlike an
# "unpublished" answer this is only an observation about the connection.
_UNREACHABLE_TTL_SECONDS = 6 * 3600


def _unreachable_marker(code: str) -> Path:
    return _cache_dir() / f"{code.upper()}.unreachable"


def _mark_unreachable(code: str) -> None:
    """Every date asked of this station failed to arrive, in a run where
    other stations did answer - so it is this station, not the line. On
    the HaeNam survey three stations behaved like this on every run and
    were the whole of what was left of the wait once everything useful
    was cached."""
    try:
        _unreachable_marker(code).touch()
    except OSError:
        pass


def _screen_out_unreachable(code: str, rejected: dict[str, str]) -> bool:
    try:
        recent = time.time() - _unreachable_marker(code).stat().st_mtime < _UNREACHABLE_TTL_SECONDS
    except OSError:
        return False
    if recent:
        rejected[code] = "최근 조회에서 응답 없음 (6시간 후 다시 시도)"
    return recent


def day_known_unpublished(code: str, d: date) -> bool:
    """True if the service recently said it has nothing usable for this
    station and day (as opposed to not answering at all)."""
    marker = _unpublished_marker(code, d)
    try:
        return time.time() - marker.stat().st_mtime < _UNPUBLISHED_TTL_SECONDS
    except OSError:
        return False


def fetch_observatory_days(
    requests_wanted: list[tuple[str, date]], timeout_seconds: float = 15.0
) -> dict[tuple[str, date], IagaObservatoryData | None]:
    """Many (station, day) pairs at once, in parallel."""
    wanted = list(dict.fromkeys((c.upper(), d) for c, d in requests_wanted))
    if not wanted:
        return {}
    with ThreadPoolExecutor(max_workers=min(_FETCH_WORKERS, len(wanted))) as pool:
        results = pool.map(lambda cd: fetch_observatory_day(cd[0], cd[1], timeout_seconds), wanted)
        return dict(zip(wanted, results))


def _bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Initial compass bearing (0-360, 0=north) from point 1 to point 2."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlambda = math.radians(lon2 - lon1)
    x = math.sin(dlambda) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dlambda)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def _candidates_by_rough_distance(target_lat: float, target_lon: float, limit: int):
    from .intermagnet_stations import COUNTRY_CENTROIDS, OBSERVATORY_ROSTER

    ranked = []
    for entry in OBSERVATORY_ROSTER:
        centroid = COUNTRY_CENTROIDS.get(entry.country)
        if centroid is None:
            continue
        d = haversine_km(target_lat, target_lon, centroid[0], centroid[1])
        ranked.append((d, entry))
    ranked.sort(key=lambda t: t[0])
    return [entry for _, entry in ranked[:limit]]


def _pick_direction_diverse(
    probed: list[tuple[float, float, "IagaObservatoryData"]], n_stations: int
) -> list[tuple[float, float, "IagaObservatoryData"]]:
    """Picks up to n_stations, preferring the nearest station in each
    unclaimed 90-degree compass quadrant (N/E/S/W) around the target
    first, then fills any remaining slots with the next-nearest stations
    overall. A handful of stations clustered on one side of the target
    would otherwise dominate a plain nearest-N pick, giving a
    directionally lopsided (and so less trustworthy) interpolation."""
    by_quadrant: dict[int, tuple[float, float, "IagaObservatoryData"]] = {}
    for d, bearing, data in probed:
        q = int(((bearing + 45) % 360) // 90)  # 0=N, 1=E, 2=S, 3=W
        if q not in by_quadrant or d < by_quadrant[q][0]:
            by_quadrant[q] = (d, bearing, data)

    selected = sorted(by_quadrant.values(), key=lambda t: t[0])[:n_stations]
    selected_codes = {data.iaga_code for _, _, data in selected}
    if len(selected) < n_stations:
        # Fill remaining slots by TRUE (header-derived) distance, nearest
        # first - not by probed's own iteration order, which just follows
        # _candidates_by_rough_distance's coarse country-centroid ranking
        # and can disagree with the real distance now on hand for every
        # candidate.
        for d, bearing, data in sorted(probed, key=lambda t: t[0]):
            if data.iaga_code in selected_codes:
                continue
            selected.append((d, bearing, data))
            selected_codes.add(data.iaga_code)
            if len(selected) >= n_stations:
                break
    return selected


_MINUTES_PER_DAY = 24 * 60
# Minutes two stations must share before one's level can be measured
# against the other's. An hour is long enough that the difference
# measured is the stations' levels rather than one disturbed stretch,
# and short enough that a station present for only part of a day
# still gets levelled instead of falling back to its own mean.
_MIN_STATION_OVERLAP_SAMPLES = 60
# Minutes either side of a station handover used to measure the step it
# produced. Half an hour is long enough to average out ordinary minute-to
# -minute variation and short enough that the real diurnal curve barely
# bends across it.
_HANDOVER_WINDOW_MINUTES = 30
_MIN_HANDOVER_SAMPLES = 10
# Below this a handover is not worth levelling - it is within what two
# observatories' curves ordinarily disagree by from one minute to the next.
_MIN_HANDOVER_STEP_NT = 1.0
# Real samples either side of a rebuilt day used to anchor it onto its
# neighbours, and the fewest that makes the measurement worth trusting.
_ANCHOR_WINDOW_MINUTES = 120
_MIN_ANCHOR_SAMPLES = 20
_MIN_DAY_COVERAGE = 0.5
# A station needing more than this share of its days estimated is not
# measuring the survey's days in any useful sense - see
# select_nearest_observatories.
MAX_ESTIMATED_DAY_FRACTION = 0.34

# Despiking applied to each station before blending. Conservative: a
# 1-minute observatory series is smooth, so only a sample standing far out
# from its own neighbours is touched.
_STATION_DESPIKE_WINDOW = 11
_STATION_DESPIKE_K = 6.0  # below this fraction of samples present, treat the whole day as missing rather than gap-interpolate it


def _edge_offset(
    values: np.ndarray, template_at: np.ndarray, valid: np.ndarray, take_last: bool
) -> float | None:
    """How far real data sits above the template at one end of a run, from
    the `_ANCHOR_WINDOW_MINUTES` real samples closest to that end. None if
    there are too few to measure with."""
    idx = np.flatnonzero(valid)
    if len(idx) < _MIN_ANCHOR_SAMPLES:
        return None
    idx = idx[-_ANCHOR_WINDOW_MINUTES:] if take_last else idx[:_ANCHOR_WINDOW_MINUTES]
    return float(np.median(values[idx] - template_at[idx]))


def _anchor_offsets(
    values: np.ndarray,
    template: np.ndarray,
    valid: np.ndarray,
    day_of: pd.DatetimeIndex,
    minute_of_day: np.ndarray,
    d: pd.Timestamp,
    n_minutes: int,
) -> np.ndarray | None:
    """A per-minute offset that makes a templated day join the real data on
    both sides of it, ramped linearly from one edge to the other. None when
    the day is not bounded by real data on both sides.

    A synthesized day anchored by one constant offset joins whichever
    neighbour the offset was taken from and steps at its other end. That
    step is not a small matter downstream: the diurnal correction is
    drone - (base - reference), so a step in the base lands in the survey
    one for one, and because a day boundary is midnight it lands on any
    flight that starts at 00:00. Measured here on a station whose field
    drifts 4 nT/day: one day removed and rebuilt sat 4.00 nT off and left
    an 8.10 nT step at the following midnight.

    Continuity is therefore preferred over the day's own sparse samples
    when both are available. The day is an estimate either way - a couple
    of nT of level error in it is ordinary estimate error, while a step is
    an artifact that propagates into the anomaly undiminished.
    """
    before = (day_of < d)
    after = (day_of > d)
    if not (before.any() and after.any()):
        return None

    left = _edge_offset(values[before], template[minute_of_day[before]], valid[before], take_last=True)
    right = _edge_offset(values[after], template[minute_of_day[after]], valid[after], take_last=False)
    if left is None or right is None:
        return None
    return np.linspace(left, right, n_minutes)


def fill_missing_days(df: pd.DataFrame, start_date: date, end_date: date) -> tuple[pd.DataFrame, list[str]]:
    """Estimates any calendar day within [start_date, end_date] that's
    entirely or mostly missing from an observatory's downloaded data - a
    common gap for BGS GIN feeds, since the most recent day or two often
    isn't published yet (definitive/adjusted data lags real time), and any
    single day here or there may simply be absent for other reasons.

    The estimate is a "typical day" template: for each minute-of-day, the
    median value across whichever OTHER days in this same request DO have
    data. That template is then anchored (shifted by a constant offset) to
    match the closest real data available for the missing day - its own
    sparse samples if it has any, otherwise the nearest good day's own
    offset from the template - so the filled-in day doesn't jump away from
    real neighboring values. This is a best-effort fallback for an
    unattended pipeline, not a scientific reconstruction of what the field
    actually did that day; callers should disclose which dates were
    estimated this way (the second return value) rather than silently
    treating them as measured.

    Interior gaps of a few minutes within an otherwise-present day are
    left to the existing small-gap linear interpolation (see
    estimate_base_from_observatories) - only whole/mostly-missing days are
    templated here."""
    if df.empty:
        return df, []

    grid = pd.date_range(start_date, pd.Timestamp(end_date) + pd.Timedelta(days=1), freq="1min", inclusive="left")
    series = df.drop_duplicates(subset="timestamp").set_index("timestamp")["mag"].reindex(grid)
    values = series.to_numpy(dtype=float)

    day_of = grid.normalize()
    minute_of_day = (grid.hour * 60 + grid.minute).to_numpy()
    valid = ~np.isnan(values)

    unique_days = [pd.Timestamp(d) for d in pd.unique(day_of)]
    coverage = {d: valid[day_of == d].mean() if (day_of == d).any() else 0.0 for d in unique_days}
    good_days = [d for d, c in coverage.items() if c >= _MIN_DAY_COVERAGE]
    bad_days = [d for d in unique_days if d not in good_days]
    if not good_days or not bad_days:
        return df, []

    good_mask = day_of.isin(good_days) & valid
    template = np.full(_MINUTES_PER_DAY, np.nan)
    for m in range(_MINUTES_PER_DAY):
        sel = good_mask & (minute_of_day == m)
        if sel.any():
            template[m] = np.nanmedian(values[sel])
    template = pd.Series(template).interpolate(limit_direction="both").to_numpy()

    filled = values.copy()
    filled_dates: list[str] = []
    for d in bad_days:
        day_mask = day_of == d
        day_values = values[day_mask]
        day_minutes = minute_of_day[day_mask]
        day_template = template[day_minutes]
        day_valid = valid[day_mask]
        # Join the real data either side of this day where that is
        # possible, so the rebuilt day does not step at midnight - see
        # _anchor_offsets for why that is preferred over the day's own
        # sparse samples.
        offset = _anchor_offsets(values, template, valid, day_of, minute_of_day, d, int(day_mask.sum()))
        if offset is None and day_valid.any():
            offset = np.nanmedian(day_values[day_valid] - day_template[day_valid])
        elif offset is None:
            nearest_day = min(good_days, key=lambda gd: abs((gd - d).days))
            nearest_mask = day_of == nearest_day
            nearest_values = values[nearest_mask]
            nearest_template = template[minute_of_day[nearest_mask]]
            nearest_valid = valid[nearest_mask]
            offset = np.nanmedian(nearest_values[nearest_valid] - nearest_template[nearest_valid])

        day_filled = day_values.copy()
        to_fill = ~day_valid
        day_offset = offset[to_fill] if isinstance(offset, np.ndarray) else offset
        day_filled[to_fill] = day_template[to_fill] + day_offset
        filled[day_mask] = day_filled
        filled_dates.append(str(d.date()))

    out_series = pd.Series(filled, index=grid).interpolate(limit=5, limit_area="inside")
    out = pd.DataFrame({"timestamp": out_series.index, "mag": out_series.to_numpy()}).dropna(subset=["mag"]).reset_index(drop=True)
    return out, filled_dates


def _day_coverage(df: pd.DataFrame, d: date) -> float:
    """Fraction of a single calendar day's expected 1-minute samples that
    are actually present in df."""
    if df.empty:
        return 0.0
    grid = pd.date_range(d, periods=_MINUTES_PER_DAY, freq="1min")
    series = df.drop_duplicates(subset="timestamp").set_index("timestamp")["mag"].reindex(grid)
    return float(series.notna().mean())


_EMPTY_MAG_DF = pd.DataFrame({"timestamp": pd.Series(dtype="datetime64[ns]"), "mag": pd.Series(dtype="float64")})


def fetch_observatory_dates(
    iaga_code: str, dates: list[date], timeout_seconds: float = 15.0
) -> tuple[IagaObservatoryData, list[str]]:
    """Downloads exactly the calendar dates a survey actually needs - one
    IAGA-2002 fetch per requested date - rather than the full inclusive
    span between its earliest and latest flight date, which for a survey
    flown on a handful of separate days weeks apart would mostly be empty
    padding (see Project._survey_dates).

    Any requested date that comes back missing or mostly missing is
    estimated from its own immediate day-before/day-after neighbors alone
    (fetched specially just for that one date's estimate, via
    fill_missing_days scoped to that 3-day window) - never from unrelated
    data elsewhere in the survey's date span. A date with neither real nor
    estimable data is silently dropped from the result (matching
    estimate_base_from_observatories's existing behavior for any gap).

    Returns the observatory's data (station metadata taken from whichever
    requested date's fetch succeeded first) restricted to just the
    requested dates, plus the list of dates that had to be estimated."""
    dates = sorted(set(dates))
    day_data: dict[date, IagaObservatoryData | None] = {
        d: v for (_, d), v in fetch_observatory_days(
            [(iaga_code, d) for d in dates], timeout_seconds=timeout_seconds).items()
    }

    def _fetch_day(d: date) -> IagaObservatoryData | None:
        if d not in day_data:
            day_data[d] = fetch_observatory_day(iaga_code, d, timeout_seconds=timeout_seconds)
        return day_data[d]
    header = next((v for v in day_data.values() if v is not None), None)

    result_frames = []
    estimated_dates: list[str] = []
    for d in dates:
        data = day_data[d]
        df = data.df if data is not None else _EMPTY_MAG_DF
        if _day_coverage(df, d) >= _MIN_DAY_COVERAGE:
            result_frames.append(df)
            continue

        neighbor_frames = [df]
        for neighbor in (d - timedelta(days=1), d + timedelta(days=1)):
            neighbor_data = _fetch_day(neighbor)
            if header is None and neighbor_data is not None:
                header = neighbor_data
            neighbor_frames.append(neighbor_data.df if neighbor_data is not None else _EMPTY_MAG_DF)

        local_df = pd.concat(neighbor_frames, ignore_index=True)
        filled, local_filled_dates = fill_missing_days(local_df, d - timedelta(days=1), d + timedelta(days=1))
        day_result = filled[filled["timestamp"].dt.date == d]
        if not day_result.empty:
            result_frames.append(day_result)
            # only count it as an estimate if fill_missing_days actually
            # synthesized values for d - a below-threshold day that
            # couldn't be improved (e.g. no usable neighbor either) still
            # keeps whatever sparse real samples it had, unchanged
            if str(d) in local_filled_dates:
                estimated_dates.append(str(d))

    if header is None:
        raise IntermagnetFetchError(f"{iaga_code} 관측소의 요청한 날짜 자료를 하나도 받아오지 못했습니다.")

    combined = pd.concat(result_frames, ignore_index=True) if result_frames else _EMPTY_MAG_DF
    combined = (
        combined.dropna(subset=["mag"]).drop_duplicates(subset="timestamp").sort_values("timestamp").reset_index(drop=True)
    )
    if combined.empty:
        raise IntermagnetFetchError(f"{iaga_code} 관측소의 요청한 날짜 자료를 하나도 받아오지 못했습니다.")

    return replace(header, df=combined), estimated_dates


DEFAULT_MAX_STATION_DISTANCE_KM = 2000.0
"""Recommended cutoff for how far an INTERMAGNET observatory can be from the
survey area and still be trusted for diurnal correction. The IDW combine
weight (~1/distance**2, see estimate_base_from_observatories) already makes
distant stations nearly irrelevant most of the time, but on exactly the days
a *nearby* station has a gap, a distant substitute's own signal is used
almost undiluted for that stretch - and a very distant station's diurnal
(Sq) curve isn't just a weaker copy of the local one, it can be shifted
in both phase and amplitude: Sq peaks near local solar noon, so an east-west
separation shows up as a peak-time offset (~1h per ~15 degrees of longitude,
i.e. roughly one hour of shift per ~1300km at mid-latitudes), and Sq
amplitude itself depends strongly on geomagnetic latitude (auroral/
equatorial electrojet zones a swing away). 2000km keeps that phase/latitude
drift modest for typical mid-latitude surveys while still reaching most of a
region's INTERMAGNET network; it is a default, not a hard physical
threshold - callers can loosen or disable it (max_distance_km=None)."""


def select_nearest_observatories(
    target_lat: float,
    target_lon: float,
    dates: list[date],
    n_stations: int = 4,
    max_candidates: int = 20,
    timeout_seconds: float = 15.0,
    max_distance_km: float | None = DEFAULT_MAX_STATION_DISTANCE_KM,
    report: dict | None = None,
) -> tuple[list[IagaObservatoryData], dict[str, list[str]]]:
    """Finds up to n_stations INTERMAGNET observatories spread around
    (target_lat, target_lon), for combining into a substitute base series
    when no local base station was measured at all (see
    estimate_base_from_observatories).

    Rather than relying on a hand-maintained (and inevitably imprecise or
    stale) table of station coordinates, this narrows the full ~130-station
    roster to the max_candidates most plausible ones by a coarse
    country-centroid distance (see intermagnet_stations.py), then actually
    fetches each candidate's real data for a single day - just enough to
    read coordinates and rank candidates, cheap even with many candidates
    - and reads its authoritative coordinates straight from that file's
    own IAGA-2002 header - so the final selection and every distance
    reported to the user is always based on real, current observatory
    metadata, never a guess. It tries dates[0] first and only falls
    through to later dates in `dates` if literally none of the candidates
    published anything that day (e.g. the survey's earliest date happens
    to be one none of them have posted yet); candidates with no data for
    whichever probe date succeeds are silently skipped.

    Once the n_stations winners are picked, each is re-fetched for every
    date in `dates` via fetch_observatory_dates() (only the selected few,
    not every candidate) - dates is typically the survey's own distinct
    flight dates (see Project._survey_dates), not a padded calendar
    range, so a survey flown on a handful of separate days weeks apart
    only ever downloads those exact days. Any requested date that comes
    back missing is estimated from its own immediate neighbors - see
    fetch_observatory_dates's docstring. A selected station that still
    cannot cover every date is replaced by the next candidate in its
    direction (see the comment in the body for why coverage of every
    flight date is required). Returns both the station data and a
    {iaga_code: [estimated ISO dates]} map so callers can disclose exactly
    which dates in the result are real measurements vs. best-effort
    estimates; pass `report` (a dict) to also get which stations were
    dropped and why.

    Requests run in parallel, are retried on timeouts and server errors,
    and every complete day fetched is cached on disk
    (fetch_observatory_day), so a run cut short by a bad connection
    resumes where it stopped. These are live outbound HTTPS requests -
    see fetch_iaga2002_text's docstring on network reachability.

    max_distance_km (default DEFAULT_MAX_STATION_DISTANCE_KM) drops any
    candidate farther than that from (target_lat, target_lon) BEFORE the
    direction-diverse pick runs, so a quadrant with no truly nearby
    observatory simply contributes fewer than n_stations rather than
    reaching arbitrarily far to fill its slot - i.e. n_stations is a
    ceiling, not a guaranteed count, whenever the cutoff binds. Pass
    max_distance_km=None to disable the cutoff and restore the old
    reach-as-far-as-needed behavior."""
    candidates = _candidates_by_rough_distance(target_lat, target_lon, max_candidates)
    # Positions only - see fetch_observatory_header. Stations already
    # known cost nothing; the rest are asked in parallel. The first date
    # is tried first and later ones only if nobody answered at all.
    probed: list[tuple[float, float, IagaObservatoryData]] = []
    for probe_date in dates:
        with ThreadPoolExecutor(max_workers=min(_FETCH_WORKERS, max(1, len(candidates)))) as pool:
            headers = list(pool.map(
                lambda entry: fetch_observatory_header(entry.iaga_code, probe_date, timeout_seconds),
                candidates))
        for station in headers:
            if station is None or station.lat is None or station.lon is None:
                continue
            d = haversine_km(target_lat, target_lon, station.lat, station.lon)
            if max_distance_km is not None and d > max_distance_km:
                continue
            bearing = _bearing_deg(target_lat, target_lon, station.lat, station.lon)
            probed.append((d, bearing, station))
        if probed:
            break

    if not probed:
        distance_note = (
            f" (최대 거리 {max_distance_km:.0f}km 이내 관측소가 없었을 수 있습니다)" if max_distance_km is not None else ""
        )
        raise IntermagnetFetchError(
            "근처 INTERMAGNET 관측소 자료를 하나도 받아오지 못했습니다 (네트워크 접근이 막혀 있거나, "
            f"해당 날짜 자료가 아직 게시되지 않았을 수 있습니다){distance_note}."
        )

    # Every selected station must cover every flight date. Flight dates
    # are UT dates taken from the drone's own timestamps, so a flight that
    # crosses 00:00 UT - which is 09:00 in Korea, mid-morning, when drone
    # surveys fly - already contributes both of its dates. A station
    # holding all of them is therefore present for every minute there is
    # drone data, and the set being blended cannot change under a flight;
    # a station that drops out for one date would make the blend step at
    # that date's 00:00 UT, inside the flight that crosses it.
    #
    # A station that cannot cover them is replaced by the next candidate in
    # its direction rather than simply lost. Only the flight dates are
    # fetched: the weeks between flight periods hold no drone data, and
    # asking for them (as this briefly did) multiplied the requests several
    # times over - 228 instead of 40 on the HaeNam survey - which on a slow
    # connection meant long waits and stations dropped for timeouts.
    accepted: dict[str, tuple[IagaObservatoryData, list[str]]] = {}
    rejected: dict[str, str] = {}
    fallback: dict[str, tuple[IagaObservatoryData, list[str]]] = {}
    while True:
        pool = [p for p in probed if p[2].iaga_code not in rejected]
        picks = _pick_direction_diverse(pool, n_stations)
        todo = [p for p in picks if p[2].iaga_code not in accepted]
        if not todo:
            break
        # warm the cache for every (station, date) this round needs, in parallel
        todo = [p for p in todo if not _screen_out_unreachable(p[2].iaga_code, rejected)]
        if not todo:
            continue
        # Ask for just enough dates to tell whether a station can possibly
        # qualify: if every one of these is absent it has already missed
        # more than the allowed share, and the rest need not be requested.
        gate = dates[: int(MAX_ESTIMATED_DAY_FRACTION * len(dates)) + 1]
        prefetched = fetch_observatory_days(
            [(p[2].iaga_code, d) for p in todo for d in gate], timeout_seconds=timeout_seconds
        )
        answered_somewhere = any(v is not None for v in prefetched.values())
        dead = {p[2].iaga_code for p in todo
                if all(prefetched.get((p[2].iaga_code.upper(), d)) is None for d in gate)}
        for code in dead:
            if answered_somewhere and not any(day_known_unpublished(code, d) for d in gate):
                _mark_unreachable(code)
        prefetched.update(fetch_observatory_days(
            [(p[2].iaga_code, d) for p in todo if p[2].iaga_code not in dead for d in dates[len(gate):]],
            timeout_seconds=timeout_seconds,
        ))
        for _, _, probe_data in todo:
            code = probe_data.iaga_code
            if code in dead:
                unpublished = [d for d in gate if day_known_unpublished(code, d)]
                rejected[code] = (
                    "비행일 자료 미게시" if len(unpublished) == len(gate)
                    else "응답 없음 (네트워크)"
                )
                continue
            # A station with nothing for most flight dates is out already.
            # Handing it to fetch_observatory_dates would go looking for
            # the neighbouring day of every missing date, two more slow
            # requests each, to estimate days for a station that is going
            # to be rejected anyway.
            absent = [d for d in dates if prefetched.get((code.upper(), d)) is None]
            if len(absent) > MAX_ESTIMATED_DAY_FRACTION * len(dates):
                unpublished = [d for d in absent if day_known_unpublished(code, d)]
                rejected[code] = (
                    f"비행일 {len(dates)}일 중 {len(unpublished)}일 자료 미게시"
                    if len(unpublished) == len(absent)
                    else f"비행일 {len(dates)}일 중 {len(absent)}일을 받지 못함 (네트워크)"
                )
                continue
            try:
                station_data, estimated = fetch_observatory_dates(code, dates, timeout_seconds=timeout_seconds)
            except IntermagnetFetchError:
                rejected[code] = "자료를 받지 못함"
                continue
            missing = [d for d in dates if _day_coverage(station_data.df, d) < _MIN_DAY_COVERAGE]
            if missing:
                rejected[code] = "비행일 자료 없음: " + ", ".join(str(d) for d in missing)
                fallback[code] = (station_data, estimated)
            elif len(estimated) > MAX_ESTIMATED_DAY_FRACTION * len(dates):
                rejected[code] = f"비행일 {len(dates)}일 중 {len(estimated)}일이 추정값"
                fallback[code] = (station_data, estimated)
            else:
                accepted[code] = (station_data, estimated)

    chosen = [p for p in _pick_direction_diverse(
        [p for p in probed if p[2].iaga_code in accepted], n_stations)]
    chosen.sort(key=lambda t: t[0])
    result = [accepted[p[2].iaga_code] for p in chosen]

    # Nothing covers every flight date: better a base with seams, said so,
    # than no base at all.
    used_fallback = False
    if not result and fallback:
        used_fallback = True
        ranked = sorted((p for p in probed if p[2].iaga_code in fallback), key=lambda t: t[0])
        result = [fallback[p[2].iaga_code] for p in ranked[:n_stations]]

    if not result:
        raise IntermagnetFetchError(
            "주변 관측소 자료를 받아오지 못했습니다 - 네트워크 상태를 확인하고 다시 시도하세요 "
            "(이미 받은 날짜는 저장되어 있어 다시 받지 않습니다)."
        )

    if report is not None:
        report.update({
            "n_probed": len(probed),
            "dropped": [{"iaga_code": c, "reason": r} for c, r in rejected.items()],
            "used_incomplete_stations": used_fallback,
        })
    stations = [data for data, _ in result]
    estimated_dates_by_code = {data.iaga_code: est for data, est in result if est}
    return stations, estimated_dates_by_code


def _level_stations_onto_one_baseline(
    series_by_station: list[pd.Series], weights: np.ndarray
) -> tuple[list[np.ndarray], np.ndarray]:
    """Put every station on a common level, measured where they overlap.

    This is what keeps the blended series continuous when the set of
    contributing stations changes. Referencing each station to its OWN
    mean instead leaves them at levels that differ by however much their
    diurnal curves differ over their own coverage - so the instant a
    station drops in or out and the weights renormalise, the blend steps
    by that difference.

    That is not hypothetical. Observatory data is fetched one calendar day
    at a time per station (fetch_observatory_dates), so a station's
    coverage begins and ends at midnight and the active set can only ever
    change there. The 2026-09 HaeNam base file built by the older code has
    exactly that signature: its 1-minute changes have a median of 0.13 nT
    and a 99.9th percentile of 2.12 nT, and it jumps 20.86 nT at
    2026-09-09 00:00:00 and 26.34 nT at 2026-08-03 00:00:00 - both at
    midnight, both far outside anything the field does in a minute.

    That step lands in the survey one for one. The diurnal correction is
    drone - (base - reference), so between two times the reference
    cancels exactly:

        corrected(t2) - corrected(t1)
            = [drone(t2) - drone(t1)] - [base(t2) - base(t1)]

    No choice of reference - per day, per flight, or one for the whole
    survey - can remove a step that is inside the base series itself. It
    has to not be there. On the HaeNam block that 20.86 nT base jump
    measured as a 20.86 nT level step between the blocks flown either side
    of that midnight.

    Levels are fixed to the highest-weighted (nearest) station where
    possible, chaining through an intermediate station for one that does
    not overlap it directly; a station overlapping nothing keeps its own
    mean, which is the old behaviour and the best available when there is
    no shared minute to measure against.
    """
    n = len(series_by_station)
    values = [s.to_numpy(dtype=float) for s in series_by_station]
    valid = [np.isfinite(v) for v in values]
    offsets = np.array([
        float(np.mean(v[m])) if m.any() else 0.0 for v, m in zip(values, valid)
    ])

    anchor = int(np.argmax(weights))
    resolved = {anchor}
    # Breadth-first over "shares enough minutes with something already
    # resolved", so a station reachable only through a third one still
    # gets a measured level rather than falling back to its own mean.
    progress = True
    while progress and len(resolved) < n:
        progress = False
        for i in range(n):
            if i in resolved:
                continue
            best_j, best_overlap = None, 0
            for j in resolved:
                shared = int((valid[i] & valid[j]).sum())
                if shared > best_overlap:
                    best_j, best_overlap = j, shared
            if best_j is None or best_overlap < _MIN_STATION_OVERLAP_SAMPLES:
                continue
            shared = valid[i] & valid[best_j]
            # median, not mean: robust to a spike or a short disturbed
            # stretch in either station over the minutes they share
            offsets[i] = float(np.median(
                values[i][shared] - (values[best_j][shared] - offsets[best_j])
            ))
            resolved.add(i)
            progress = True

    levelled = [v - off for v, off in zip(values, offsets)]
    return levelled, offsets


def _edge_value(values: np.ndarray, at_start: bool) -> float:
    """Where a straight line through `values` reaches the edge of the
    window - its start if `at_start`, otherwise just past its end."""
    n = len(values)
    x = np.arange(n, dtype=float)
    slope, intercept = np.polyfit(x, values, 1)
    return float(intercept + slope * (0.0 if at_start else n - 1 + 1.0))


def _remove_handover_steps(
    mag: np.ndarray, active: np.ndarray, window: int = _HANDOVER_WINDOW_MINUTES
) -> list[dict]:
    """Make the blend continuous where the set of contributing stations
    changes. Edits `mag` in place; returns what it did, per handover.

    Levelling the stations onto a common baseline
    (_level_stations_onto_one_baseline) removes the *constant* part of
    their disagreement, which is the large part - hundreds of nT, set by
    latitude. It cannot remove the rest: two observatories' Sq curves
    differ in amplitude and in phase (roughly an hour of phase per 15
    degrees of longitude), so at any given minute their levelled values
    still differ by something like ten nT. The moment the active set
    changes, the blend moves by that instantaneous difference, and a
    station's coverage begins and ends at midnight because the data is
    fetched a calendar day at a time - so the jump lands at midnight,
    which is where flights that start at 00:00 sit.

    There is no way to cross-fade out of it: at the minute a station's
    data stops there is nothing left of it to fade. But the step is known
    to be an artifact - the field did not move ten nT in a minute, the
    estimator changed its mind about who to listen to - and the absolute
    level of this series carries no meaning for the diurnal correction,
    which only ever uses (base - reference). So the series after each
    handover is shifted onto the level before it, measured as the
    difference of medians over `window` minutes either side.

    The one thing this can get wrong is a genuine rapid change that
    happens to coincide with a handover, which would be partly absorbed.
    That is the better trade: a sudden storm onset at exactly midnight is
    rare, the median window is half an hour wide, and the alternative is a
    twenty-nanotesla artifact going into the survey unannounced - measured
    at 20.86 nT on the 2026-09 HaeNam base, and landing in the anomaly as
    a 20.86 nT step between the blocks flown either side of it.
    """
    changes = [
        k for k in range(1, len(mag))
        if active[k] != active[k - 1] and np.isfinite(mag[k]) and np.isfinite(mag[k - 1])
    ]
    applied: list[dict] = []
    for k in changes:
        before = mag[max(0, k - window):k]
        after = mag[k:k + window]
        before = before[np.isfinite(before)]
        after = after[np.isfinite(after)]
        if len(before) < _MIN_HANDOVER_SAMPLES or len(after) < _MIN_HANDOVER_SAMPLES:
            continue
        # Fit a line on each side and read both at the break, rather than
        # differencing two medians: the curves either side have different
        # slopes, and a median sits half a window away from the boundary,
        # so a median difference measures the step plus half a window of
        # slope mismatch.
        step = float(_edge_value(after, at_start=True) - _edge_value(before, at_start=False))
        if abs(step) < _MIN_HANDOVER_STEP_NT:
            continue
        mag[k:] -= step
        applied.append({"index": k, "step_nt": step,
                        "before": active[k - 1], "after": active[k]})
    return applied


def estimate_base_from_observatories(
    stations: list[IagaObservatoryData], target_lat: float, target_lon: float, power: float = 2.0
) -> pd.DataFrame:
    """Combines multiple observatories' scalar total-field (F) series into
    one virtual base station series for (target_lat, target_lon), using
    inverse-distance weighting (weight proportional to 1/distance**power,
    normalized to sum to 1 - the standard IDW spatial interpolation
    scheme).

    The per-timestamp weights are not fixed: whichever stations have data
    at a given minute get their weights renormalised to sum to 1 at that
    minute, so the effective weighting changes as stations drop in and out
    of coverage. Blending raw absolute F values under a changing weight
    set would make the combined series jump by however much those
    stations' absolute levels differ - tens of thousands of nT, since that
    is dominated by latitude/IGRF main-field strength rather than by
    anything the field is doing that day.

    So the stations are first put on one common level, measured over the
    minutes they share (_level_stations_onto_one_baseline), and that level
    is added back once at the end. Measuring it from the overlap rather
    than from each station's own mean is what makes the blend continuous
    across a change in the active set - see that function for the real
    base file this exists because of, and for why no choice of diurnal
    reference can repair such a step afterwards.

    The absolute level of the result carries no meaning for the diurnal
    correction, which only ever uses (base - reference); it is set to the
    nearest contributing station's own level so the series still reads as
    a plausible field strength.
    """
    if not stations:
        raise IntermagnetFetchError("결합할 관측소 자료가 없습니다.")

    weights = np.array([1.0 / max(haversine_km(target_lat, target_lon, s.lat, s.lon), 1.0) ** power for s in stations])
    weights = weights / weights.sum()

    start = min(s.df["timestamp"].min() for s in stations)
    end = max(s.df["timestamp"].max() for s in stations)
    grid = pd.date_range(start, end, freq="1min")

    series_by_station = []
    for s in stations:
        series = s.df.drop_duplicates(subset="timestamp").set_index("timestamp")["mag"].reindex(grid)
        # Interpolate only small internal gaps (a station's own brief
        # dropouts) - never extrapolate past a station's real coverage.
        series = series.interpolate(limit=5, limit_area="inside")
        # Despike each station before it is blended, not just the blend
        # afterwards. The nearest station carries most of the weight, so
        # one of its spikes arrives nearly undiluted - Cheongyang jumped
        # 39 nT for a single minute on 2026-09-08 and put a 33 nT spike in
        # the combined series - and a spike also corrupts the levels and
        # handover steps measured from the minutes around it.
        values = series.to_numpy(dtype=float)
        ok = np.isfinite(values)
        if ok.sum() > _STATION_DESPIKE_WINDOW:
            cleaned, _ = despike(values[ok], window_size=_STATION_DESPIKE_WINDOW,
                                 threshold_k=_STATION_DESPIKE_K, adaptive=False)
            values[ok] = cleaned
            series = pd.Series(values, index=series.index)
        series_by_station.append(series)

    levelled, offsets = _level_stations_onto_one_baseline(series_by_station, weights)
    common_level = float(offsets[int(np.argmax(weights))])

    weighted_sum = np.zeros(len(grid))
    weight_total = np.zeros(len(grid))
    for w, deviation in zip(weights, levelled):
        ok = np.isfinite(deviation)
        weighted_sum[ok] += w * deviation[ok]
        weight_total[ok] += w

    has_data = weight_total > 0
    mag = np.full(len(grid), np.nan)
    mag[has_data] = common_level + weighted_sum[has_data] / weight_total[has_data]

    # Which stations actually contributed to each minute. A change here is
    # the only thing that can step the blend once the stations share a
    # level - see _remove_handover_steps.
    codes = [s.iaga_code for s in stations]
    present = np.array([np.isfinite(dev) for dev in levelled])       # (n_stations, n_minutes)
    active = np.array([
        ",".join(c for c, on in zip(codes, present[:, i]) if on) or "-"
        for i in range(len(grid))
    ])
    handovers = _remove_handover_steps(mag, active)

    out = pd.DataFrame({"timestamp": grid, "mag": mag}).dropna(subset=["mag"]).reset_index(drop=True)
    out.attrs["station_handovers"] = [
        {"timestamp": str(grid[h["index"]]), "step_nt": h["step_nt"],
         "stations_before": h["before"], "stations_after": h["after"]}
        for h in handovers
    ]
    if out.empty:
        raise IntermagnetFetchError("선택된 관측소들의 자료가 겹치는 시간대가 없습니다.")
    return out
