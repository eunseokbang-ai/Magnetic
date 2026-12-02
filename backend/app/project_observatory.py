"""INTERMAGNET observatory data as the base station: preview, apply, the
nearest-observatory virtual base. Part of store.Project.

Split out of store.py in 2026-11; the methods are unchanged. They rely on
the attributes store.Project declares (this class has no state of its
own) and are only meant to be used through it.
"""
from __future__ import annotations

import pandas as pd

from magcore.intermagnet import (
    CHEONGYANG_IAGA_CODE,
    DEFAULT_MAX_STATION_DISTANCE_KM,
    IagaParseError,
    IntermagnetFetchError,
    _bearing_deg,
    combine_observatory_files,
    estimate_base_from_observatories,
    fetch_observatory_dates,
    fetch_observatory_record,
    haversine_km,
    parse_iaga2002,
    select_nearest_observatories,
)
from .project_common import ProjectError


class ObservatoryMixin:
    def _preview_from_iaga(self, data, estimated_dates: list | None = None) -> dict:
        self.intermagnet_preview = data
        centroid = self._survey_centroid()
        distance_km = (
            haversine_km(centroid[0], centroid[1], data.lat, data.lon)
            if centroid is not None and data.lat is not None and data.lon is not None
            else None
        )
        return {
            "station_name": data.station_name,
            "iaga_code": data.iaga_code,
            "lat": data.lat,
            "lon": data.lon,
            "elevation_m": data.elevation_m,
            "reported": data.reported,
            "n_points": len(data.df),
            "time_range": [data.df["timestamp"].min().isoformat(), data.df["timestamp"].max().isoformat()],
            "distance_from_survey_km": distance_km,
            "estimated_dates": estimated_dates or [],
        }

    def preview_intermagnet_text(self, text: str) -> dict:
        """Parse a manually-downloaded IAGA-2002 file (from
        https://intermagnet.org or any GIN) without touching the network at
        all - the fallback path when fetch_intermagnet_preview can't reach
        the data service from wherever this server is deployed."""
        try:
            data = parse_iaga2002(text)
        except IagaParseError as exc:
            raise ProjectError(str(exc)) from exc
        return self._preview_from_iaga(data)

    def fetch_intermagnet_preview(self, iaga_code: str, dates: list) -> dict:
        """Download and parse an INTERMAGNET observatory's IAGA-2002 data
        for exactly the given calendar dates (typically the survey's own
        distinct flight dates - see _survey_dates - not a padded
        min-to-max range). Requires this server's own outbound network to
        reach the BGS GIN web service - see
        intermagnet.py::fetch_iaga2002_text for what to do when that's
        blocked (e.g. a locked-down deployment network) - use
        preview_intermagnet_text with a manually downloaded file instead.

        Any requested date that comes back entirely or mostly missing
        (definitive data for the most recent day or two often isn't
        published yet, and any specific day may simply be absent) is
        estimated from its own immediate neighbors - see
        processing/intermagnet.py::fetch_observatory_dates - and disclosed
        via estimated_dates in the returned preview."""
        try:
            data, estimated_dates = fetch_observatory_dates(iaga_code, dates)
        except IntermagnetFetchError as exc:
            raise ProjectError(str(exc)) from exc
        return self._preview_from_iaga(data, estimated_dates)

    def apply_intermagnet_preview(self) -> dict:
        """Commit the most recently previewed observatory data as this
        project's base (diurnal) station series - a separate confirm step
        so the user sees the station name/location/distance before it's
        used, rather than it being silently substituted."""
        if self.intermagnet_preview is None:
            raise ProjectError("먼저 INTERMAGNET 관측소 자료를 업로드하거나 다운로드하여 미리보기를 확인하세요.")
        data = self.intermagnet_preview
        self.base_raw = data.df
        self.base_source = {
            "type": "intermagnet",
            "station_name": data.station_name,
            "iaga_code": data.iaga_code,
            "lat": data.lat,
            "lon": data.lon,
        }
        self.intermagnet_preview = None
        self.mark_changed()
        return self.base_summary()

    def load_observatory_files(self, files: list[tuple[str, str]]) -> dict:
        """Use a folder of observatory files the user downloaded themselves
        (one IAGA-2002 file per day - the Cheongyang files the Korea
        Meteorological Administration hands out) as the base station, in
        one step: no preview-then-apply, because unlike a single fetched
        file there is nothing to choose between - the folder is the choice.
        See intermagnet.py::combine_observatory_files for what is read,
        what is passed over and what is refused."""
        try:
            data, report = combine_observatory_files(files)
        except IagaParseError as exc:
            raise ProjectError(str(exc)) from exc
        with self._edit_lock:
            self.base_raw = data.df
            self.base_source = {
                "type": "observatory_files",
                "station_name": data.station_name,
                "iaga_code": data.iaga_code,
                "lat": data.lat,
                "lon": data.lon,
                **report,
            }
            self.intermagnet_preview = None
            self.mark_changed()
            return self.base_summary()

    def fetch_observatory_files(self, dates: list, iaga_code: str = CHEONGYANG_IAGA_CODE) -> dict:
        """The same base as load_observatory_files, without the files: the
        given days (the survey's own flight days - see _survey_dates) of
        the Cheongyang record are downloaded and used at once. Needs this
        server's outbound network; without it the folder upload is the way.
        The download runs outside the edit lock - it can take a while and
        changes nothing until it has succeeded."""
        try:
            data, report = fetch_observatory_record(iaga_code, dates)
        except (IntermagnetFetchError, IagaParseError) as exc:
            raise ProjectError(str(exc)) from exc
        with self._edit_lock:
            self.base_raw = data.df
            self.base_source = {
                "type": "observatory_files",
                "station_name": data.station_name,
                "iaga_code": data.iaga_code,
                "lat": data.lat,
                "lon": data.lon,
                **report,
            }
            self.intermagnet_preview = None
            self.mark_changed()
            return self.base_summary()

    def export_observatory_files_csv(self) -> tuple[bytes, str]:
        """The folder of observatory files as one record, after the checks
        of combine_observatory_files (days joined, a disturbed scalar
        record replaced by the vector total, holes in F filled) - in the
        same plain (timestamp, mag_nT) CSV as export_nearest_intermagnet_csv,
        times in UTC, so it can be kept beside the daily files and used as
        an ordinary base upload in another project (io_/base_loader.py
        reads it back; the processing step leaves a 1-minute record like
        this one unfiltered - see store.py::_is_observatory_record).

        Values are written to 0.001 nT: the files carry 0.01 nT, and the
        vector total computed from X/Y/Z would otherwise print 12 digits
        of arithmetic noise. Returns the bytes and a file name made of the
        observatory code and the first and last day."""
        source = self.base_source or {}
        if self.base_raw is None or source.get("type") != "observatory_files":
            raise ProjectError("먼저 청양(관측소) 자료를 폴더 선택이나 내려받기로 베이스 자료로 불러오세요.")
        df = self.base_raw
        out = pd.DataFrame(
            {
                "timestamp": df["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S"),
                "mag_nT": df["mag"].round(3),
            }
        )
        days = sorted(d["date"] for d in source.get("days", []))
        code = (source.get("iaga_code") or "observatory").lower()
        if days:
            span = days[0].replace("-", "") if len(days) == 1 else f"{days[0].replace('-', '')}_{days[-1].replace('-', '')}"
            name = f"{code}_base_{span}.csv"
        else:
            name = f"{code}_base.csv"
        return out.to_csv(index=False).encode("utf-8"), name

    def fetch_nearest_intermagnet_preview(
        self,
        dates: list,
        n_stations: int = 4,
        target_lat: float | None = None,
        target_lon: float | None = None,
        max_distance_km: float | None = DEFAULT_MAX_STATION_DISTANCE_KM,
    ) -> dict:
        """Auto-select a directionally spread set of nearby INTERMAGNET
        observatories (defaulting to the survey's own average GPS
        position when target_lat/target_lon aren't given) and combine
        their data into one substitute base station series - see
        processing/intermagnet.py::select_nearest_observatories /
        estimate_base_from_observatories. Requires this server's own
        outbound network to reach the data service.

        `dates` is typically the survey's own distinct flight dates (see
        _survey_dates), not a padded min-to-max range. Any requested date
        that comes back entirely or mostly missing for a selected station
        is estimated from its own immediate neighbors - see
        select_nearest_observatories's docstring and the per-station
        estimated_dates in the returned preview.

        max_distance_km caps candidate distance (see
        select_nearest_observatories's docstring) - n_stations selected
        may come back fewer than requested if the cutoff leaves fewer
        than n_stations candidates; the returned dict's n_requested vs.
        len(stations) tells the caller whether that happened."""
        if target_lat is None or target_lon is None:
            centroid = self._survey_centroid()
            if centroid is None:
                raise ProjectError("대상 좌표가 없습니다 - 드론 자료를 먼저 업로드하거나 좌표를 직접 입력하세요.")
            target_lat, target_lon = centroid
        try:
            selection_report: dict = {}
            stations, estimated_dates_by_code = select_nearest_observatories(
                target_lat, target_lon, dates, n_stations=n_stations, max_distance_km=max_distance_km,
                report=selection_report,
            )
            combined = estimate_base_from_observatories(stations, target_lat, target_lon)
        except IntermagnetFetchError as exc:
            raise ProjectError(str(exc)) from exc

        result = {
            "target_lat": target_lat,
            "target_lon": target_lon,
            "stations": stations,
            "df": combined,
            "estimated_dates_by_code": estimated_dates_by_code,
        }
        self.intermagnet_nearest_preview = result
        self.intermagnet_nearest_last_result = result
        return {
            "target_lat": target_lat,
            "target_lon": target_lon,
            "stations": [
                {
                    "station_name": s.station_name,
                    "iaga_code": s.iaga_code,
                    "lat": s.lat,
                    "lon": s.lon,
                    "distance_km": haversine_km(target_lat, target_lon, s.lat, s.lon),
                    "bearing_deg": _bearing_deg(target_lat, target_lon, s.lat, s.lon),
                    "estimated_dates": estimated_dates_by_code.get(s.iaga_code, []),
                }
                for s in stations
            ],
            "n_requested": n_stations,
            "max_distance_km": max_distance_km,
            "n_points": len(combined),
            "time_range": [combined["timestamp"].min().isoformat(), combined["timestamp"].max().isoformat()],
            # Where the set of contributing observatories changed and the
            # blend had to be levelled across the handover. Reported rather
            # than left silent: a handover is where this estimate is least
            # trustworthy, and because station data is fetched a calendar
            # day at a time, handovers land at midnight - which is exactly
            # where a flight that starts at 00:00 sits. See
            # processing/intermagnet.py::_remove_handover_steps.
            "station_handovers": combined.attrs.get("station_handovers", []),
            # Stations passed over because they could not supply every
            # flight date (usually a network timeout or an unpublished
            # day), and whether the result had to fall back to incomplete
            # stations because none could.
            "dropped_stations": selection_report.get("dropped", []),
            "used_incomplete_stations": selection_report.get("used_incomplete_stations", False),
        }

    def apply_nearest_intermagnet_preview(self) -> dict:
        """Commit the most recently previewed multi-observatory estimate
        as this project's base (diurnal) station series - a separate
        confirm step, matching apply_intermagnet_preview's UX."""
        if self.intermagnet_nearest_preview is None:
            raise ProjectError("먼저 주변 관측소 자료를 조회하여 미리보기를 확인하세요.")
        preview = self.intermagnet_nearest_preview
        self.base_raw = preview["df"]
        self.base_source = {
            "type": "intermagnet_nearest",
            "station_name": " + ".join(s.iaga_code for s in preview["stations"]),
            "iaga_code": None,
            "lat": preview["target_lat"],
            "lon": preview["target_lon"],
        }
        self.intermagnet_nearest_preview = None
        self.mark_changed()
        return self.base_summary()

    def get_nearest_intermagnet_comparison(self) -> dict:
        """The individual raw series of each station used in the most
        recent nearest-observatory fetch, alongside the combined (IDW)
        estimate built from them - for the user to visually sanity-check
        the estimate against the real station data (applied or still just
        previewed; see intermagnet_nearest_last_result)."""
        if self.intermagnet_nearest_last_result is None:
            raise ProjectError("먼저 주변 관측소 자료를 조회하세요.")
        result = self.intermagnet_nearest_last_result
        target_lat, target_lon = result["target_lat"], result["target_lon"]
        combined = result["df"]
        estimated_dates_by_code = result.get("estimated_dates_by_code", {})
        return {
            "combined": {
                "timestamp": combined["timestamp"].astype(str).tolist(),
                "mag": combined["mag"].tolist(),
            },
            "stations": [
                {
                    "station_name": s.station_name,
                    "iaga_code": s.iaga_code,
                    "distance_km": haversine_km(target_lat, target_lon, s.lat, s.lon),
                    "bearing_deg": _bearing_deg(target_lat, target_lon, s.lat, s.lon),
                    "timestamp": s.df["timestamp"].astype(str).tolist(),
                    "mag": s.df["mag"].tolist(),
                    "estimated_dates": estimated_dates_by_code.get(s.iaga_code, []),
                }
                for s in result["stations"]
            ],
        }

    def export_nearest_intermagnet_csv(self) -> bytes:
        """The combined multi-observatory estimate as plain CSV - for
        inspection, or reuse in another project via the IAGA-2002-style
        manual upload path (see preview_intermagnet_text) - though this
        export is plain (timestamp, mag) CSV, not IAGA-2002 fixed-width."""
        if self.intermagnet_nearest_preview is None:
            raise ProjectError("먼저 주변 관측소 자료를 조회하여 미리보기를 확인하세요.")
        df = self.intermagnet_nearest_preview["df"]
        out = df.rename(columns={"mag": "mag_nT"}).copy()
        out["timestamp"] = out["timestamp"].astype(str)
        return out.to_csv(index=False).encode("utf-8")
