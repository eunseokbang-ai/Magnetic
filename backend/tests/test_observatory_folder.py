"""'청양 베이스 자료 이용': a folder of observatory files the user downloaded
(one IAGA-2002 file per day) used as the base station at once.

Synthetic files are format-accurate IAGA-2002 text written here; the last
test reads the real Cheongyang files of the GaSaDo survey when they are on
this machine (they are not in the repository).
"""
import io
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.store import store
from magcore.intermagnet import IagaParseError, combine_observatory_files

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"
GASADO = pathlib.Path(r"C:\magnetic\GaSaDo")


def iaga_day(day: str, code: str = "CYG", name: str = "Cheongyang", step_s: int = 60, level: float = 0.0,
             scalar_error=None, missing=()) -> str:
    """One day of XYZF. The field has a smooth daily swing; `scalar_error`
    (a function of the minute of day) is added to the F column only, the way
    a disturbed scalar sensor shows up; `missing` minutes get the fill value."""
    head = [
        " Format                 IAGA-2002                                    |",
        " Source of Data         Korea Meteorological Administration          |",
        f" Station Name           {name:<45}|",
        f" IAGA Code              {code:<45}|",
        " Geodetic Latitude      36.370                                       |",
        " Geodetic Longitude     126.854                                      |",
        " Elevation              165                                          |",
        " Reported               XYZF                                         |",
        " Data Type              Provisional                                  |",
        " # This is 1-minute data with baseline value.                        |",
        f"DATE       TIME         DOY     {code}X      {code}Y      {code}Z      {code}F   |",
    ]
    t = pd.date_range(day, periods=86400 // step_s, freq=f"{step_s}s")
    minute = (t.hour * 60 + t.minute + t.second / 60.0).to_numpy()
    swing = 10.0 * np.sin(2 * np.pi * (minute - 120) / 1440.0)
    x = 30000.0 + level + swing
    y = -4500.0 + 0.3 * swing
    z = 40570.0 + 0.5 * swing
    f = np.sqrt(x**2 + y**2 + z**2)
    if scalar_error is not None:
        f = f + scalar_error(minute)
    rows = []
    for i, ts in enumerate(t):
        if int(minute[i]) in missing:
            rows.append(f"{ts:%Y-%m-%d %H:%M:%S}.000 {ts.dayofyear:03d}     99999.00  99999.00  99999.00  99999.00")
        else:
            rows.append(f"{ts:%Y-%m-%d %H:%M:%S}.000 {ts.dayofyear:03d}     {x[i]:.2f}  {y[i]:.2f}  {z[i]:.2f}  {f[i]:.2f}")
    return "\r\n".join(head + rows) + "\r\n"


def vector_total(text: str) -> pd.Series:
    rows = [ln.split() for ln in text.splitlines() if ln[:2] == "20"]
    t = pd.to_datetime([f"{r[0]} {r[1]}" for r in rows])
    v = np.array([[float(c) for c in r[3:6]] for r in rows])
    return pd.Series(np.sqrt((v**2).sum(axis=1)), index=t)


def test_a_folder_of_day_files_becomes_one_record_and_other_files_are_passed_over():
    files = [
        ("cyg20261110pmin.min", iaga_day("2026-11-10")),
        ("notes.min", "these are my notes about the download\n"),
        ("cyg20261103pmin.min", iaga_day("2026-11-03")),
    ]
    data, report = combine_observatory_files(files)

    assert data.iaga_code == "CYG" and data.station_name == "Cheongyang"
    assert len(data.df) == 2 * 1440
    assert data.df["timestamp"].is_monotonic_increasing
    assert [d["date"] for d in report["days"]] == ["2026-11-03", "2026-11-10"]
    assert [d["file"] for d in report["days"]] == ["cyg20261103pmin.min", "cyg20261110pmin.min"]
    assert all(d["interval_seconds"] == 60.0 and d["coverage_frac"] == 1.0 and d["data_type"] == "Provisional" for d in report["days"])
    assert [s["name"] for s in report["files_skipped"]] == ["notes.min"]
    assert report["files_not_used"] == []


def test_a_folder_with_no_observatory_file_or_with_two_observatories_is_refused():
    with pytest.raises(IagaParseError, match="찾지 못했습니다"):
        combine_observatory_files([("a.min", "nothing here\n")])
    with pytest.raises(IagaParseError, match="서로 다른 관측소"):
        combine_observatory_files([
            ("cyg20261103pmin.min", iaga_day("2026-11-03")),
            ("kny20261110pmin.min", iaga_day("2026-11-10", code="KNY", name="Kanoya", level=-800.0)),
        ])


def test_the_denser_file_of_a_day_is_used_and_missing_minutes_are_counted():
    files = [
        ("cyg20261103pmin.min", iaga_day("2026-11-03")),
        ("cyg20261103psec.sec", iaga_day("2026-11-03", step_s=10)),
        ("cyg20261110pmin.min", iaga_day("2026-11-10", missing=set(range(600, 900)))),
    ]
    data, report = combine_observatory_files(files)
    by_date = {d["date"]: d for d in report["days"]}

    assert by_date["2026-11-03"]["file"] == "cyg20261103psec.sec"
    assert by_date["2026-11-03"]["interval_seconds"] == 10.0
    assert report["files_not_used"] == ["cyg20261103pmin.min"]
    assert not data.df["timestamp"].duplicated().any()
    # 300 of 1440 minutes hold the fill value: dropped, not read as 99999 nT
    assert by_date["2026-11-10"]["n_points"] == 1140
    assert by_date["2026-11-10"]["coverage_frac"] == pytest.approx(1140 / 1440)
    assert data.df["mag"].max() < 60000


def test_a_day_whose_scalar_record_is_disturbed_is_taken_from_the_vector_components():
    # 02-08 UTC: the scalar sensor reads up to 7 nT low with minute-to-minute
    # jumps the fluxgate does not see (the Cheongyang record of 2026-11-11)
    rng = np.random.default_rng(3)
    jumps = rng.normal(0.0, 1.0, 1440)

    def disturbed(minute):
        inside = (minute >= 120) & (minute < 480)
        return np.where(inside, -7.0 * np.sin(np.pi * (minute - 120) / 360.0) + jumps[minute.astype(int)], 0.0) - 0.2

    clean_text = iaga_day("2026-11-10", scalar_error=lambda m: np.full(len(m), -0.2))
    bad_text = iaga_day("2026-11-11", scalar_error=disturbed)
    data, report = combine_observatory_files([("cyg20261110pmin.min", clean_text), ("cyg20261111pmin.min", bad_text)])
    by_date = {d["date"]: d for d in report["days"]}
    record = data.df.set_index("timestamp")["mag"]

    assert by_date["2026-11-10"]["scalar_disagreement"] is None
    assert by_date["2026-11-11"]["scalar_disagreement"]["max_nt"] > 5.0

    # the clean day is the file's own F, to the last digit
    clean_f = pd.Series({pd.Timestamp(f"{r[0]} {r[1]}"): float(r[6]) for r in (ln.split() for ln in clean_text.splitlines() if ln[:2] == "20")})
    assert np.allclose(record.loc[clean_f.index].to_numpy(), clean_f.to_numpy())

    # the disturbed day follows the vector field, at the scalar record's level
    truth = vector_total(bad_text)
    used = record.loc[truth.index]
    assert np.std(used.to_numpy() - truth.to_numpy()) < 0.02
    assert float(np.median(used.to_numpy() - truth.to_numpy())) == pytest.approx(-0.2, abs=0.05)
    assert np.abs(np.diff(used.to_numpy())).max() < 0.2          # no 1 nT jumps left


# ---------------------------------------------------------------- through the API

@pytest.fixture
def client():
    return TestClient(app)


def _project_with_drone(client) -> str:
    pid = client.post("/api/projects").json()["project_id"]
    drone = FIXTURES / "sample_drone_survey.csv"           # flown 2026-07-24 06:21-06:58
    r = client.post(f"/api/projects/{pid}/upload/drone", files={"files": (drone.name, drone.read_bytes(), "text/csv")})
    assert r.status_code == 200, r.text
    return pid


def _upload_folder(client, pid, files):
    return client.post(
        f"/api/projects/{pid}/base/observatory-files/upload",
        files=[("files", (name, text.encode("utf-8"), "application/octet-stream")) for name, text in files],
    )


def test_uploading_the_folder_makes_it_the_base_and_the_survey_processes_with_it(client):
    pid = _project_with_drone(client)
    r = _upload_folder(client, pid, [
        ("cyg20260723pmin.min", iaga_day("2026-07-23")),
        ("cyg20260724pmin.min", iaga_day("2026-07-24")),
        ("readme.txt", "downloaded from the observatory site\n"),
    ])
    assert r.status_code == 200, r.text
    summary = r.json()

    assert summary["n_points"] == 2 * 1440
    source = summary["source"]
    assert source["type"] == "observatory_files" and source["iaga_code"] == "CYG"
    assert [d["date"] for d in source["days"]] == ["2026-07-23", "2026-07-24"]
    assert [s["name"] for s in source["files_skipped"]] == ["readme.txt"]
    assert source["distance_from_survey_km"] > 100          # the sample survey is far from Cheongyang
    assert summary["flight_coverage"] == [{"date": "2026-07-24", "covered_frac": 1.0}]

    r = client.post(f"/api/projects/{pid}/process", json={})
    assert r.status_code == 200, r.text
    diurnal = r.json()["diurnal"]
    assert diurnal["mode"] == "base_station" and diurnal["coverage_pct"] == 100.0


def test_a_flight_day_missing_from_the_folder_is_reported_at_upload(client):
    pid = _project_with_drone(client)
    r = _upload_folder(client, pid, [("cyg20260723pmin.min", iaga_day("2026-07-23"))])
    assert r.status_code == 200, r.text
    assert r.json()["flight_coverage"] == [{"date": "2026-07-24", "covered_frac": 0.0}]


def test_a_folder_without_observatory_files_is_an_error_the_user_can_read(client):
    pid = _project_with_drone(client)
    r = _upload_folder(client, pid, [("a.min", "hello\n")])
    assert r.status_code == 400
    assert "찾지 못했습니다" in r.json()["detail"]
    assert store.get(pid).base_raw is None


def test_where_the_base_came_from_survives_saving_and_reopening(client):
    pid = _project_with_drone(client)
    assert _upload_folder(client, pid, [("cyg20260724pmin.min", iaga_day("2026-07-24"))]).status_code == 200
    assert client.post(f"/api/projects/{pid}/process", json={}).status_code == 200
    bundle = store.get(pid).save_project_bundle()

    other = store.get(client.post("/api/projects").json()["project_id"])
    other.load_project_bundle(bundle)
    source = other.base_summary()["source"]
    assert source["type"] == "observatory_files"
    assert source["station_name"] == "Cheongyang"
    assert [d["date"] for d in source["days"]] == ["2026-07-24"]

    # a plain base log uploaded afterwards is not labelled as the observatory
    base = FIXTURES / "sample_base_station.csv"
    if base.exists():
        r = client.post(f"/api/projects/{pid}/upload/base", files={"files": (base.name, base.read_bytes(), "text/csv")})
        assert r.status_code == 200, r.text
        assert r.json()["source"] is None


# ---------------------------------------------------------------- the real folder

@pytest.mark.skipif(not (GASADO / "base_CYG").is_dir() or not (GASADO / "compensated").is_dir(),
                    reason="GaSaDo survey and its Cheongyang files are not on this machine")
def test_gasado_with_its_cheongyang_folder(client):
    pid = client.post("/api/projects").json()["project_id"]
    flights = sorted((GASADO / "compensated").glob("*.csv"), key=lambda f: int(f.name.split("ACQU")[1].split("-")[0]))
    r = client.post(f"/api/projects/{pid}/upload/drone", files=[("files", (f.name, f.read_bytes(), "text/csv")) for f in flights])
    assert r.status_code == 200, r.text
    folder = sorted(p for p in (GASADO / "base_CYG").iterdir() if p.is_file())
    r = client.post(f"/api/projects/{pid}/base/observatory-files/upload",
                    files=[("files", (p.name, p.read_bytes(), "application/octet-stream")) for p in folder])
    assert r.status_code == 200, r.text
    summary = r.json()
    source = summary["source"]

    assert source["station_name"] == "Cheongyang" and source["iaga_code"] == "CYG"
    assert 200 < source["distance_from_survey_km"] < 240
    days = {d["date"]: d for d in source["days"]}
    assert {"2026-11-03", "2026-11-10", "2026-11-11", "2026-11-12"} <= set(days)
    # every flight day is in the folder
    assert all(c["covered_frac"] == 1.0 for c in summary["flight_coverage"])
    # 11-11: the scalar F ran up to 9.5 nT away from X/Y/Z during the flights; the other days agree
    assert days["2026-11-11"]["scalar_disagreement"]["max_nt"] > 5.0
    assert all(days[d]["scalar_disagreement"] is None for d in ("2026-11-03", "2026-11-10", "2026-11-12"))

    r = client.post(f"/api/projects/{pid}/process", json={})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["diurnal"]["coverage_pct"] == 100.0 and out["diurnal"]["n_extrapolated"] == 0
    with_base = out["statistical_leveling"]["roughness_before_nt"]
    r = client.post(f"/api/projects/{pid}/process", json={"diurnal_params": {"mode": "assume_constant"}})
    without = r.json()["statistical_leveling"]["roughness_before_nt"]
    # neighbouring lines agree better once the Cheongyang variation is taken out (2.53 -> about 1.8 nT)
    assert with_base < 0.8 * without


def test_an_observatory_record_is_used_as_it_is_while_a_field_log_is_still_despiked(client):
    """The trim and despike are for a field logger; on a filtered 1-minute
    observatory record they alter good values (145 of 5,760 on the GaSaDo
    Cheongyang files)."""
    pid = _project_with_drone(client)
    assert _upload_folder(client, pid, [("cyg20260724pmin.min", iaga_day("2026-07-24"))]).status_code == 200
    r = client.post(f"/api/projects/{pid}/process", json={})
    assert r.status_code == 200, r.text
    qc = r.json()["base_qc"]
    assert qc["skipped_for_observatory_record"] is True
    assert qc["n_points_corrected"] == qc["n_points_raw"] == 1440
    assert qc["n_spikes_removed"] == 0 and qc["n_trimmed_start"] == 0 and qc["n_trimmed_end"] == 0
    project = store.get(pid)
    assert np.array_equal(project.base_processed["mag"].to_numpy(), project.base_raw["mag"].to_numpy())

    base = FIXTURES / "sample_base_station.csv"
    r = client.post(f"/api/projects/{pid}/upload/base", files={"files": (base.name, base.read_bytes(), "text/csv")})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/projects/{pid}/process", json={})
    assert r.status_code == 200, r.text
    assert r.json()["base_qc"]["skipped_for_observatory_record"] is False


# ---------------------------------------------------------------- found in review

def _drop_scalar(text: str, minutes) -> str:
    """The same file with the F column replaced by the fill value on the
    given minutes of the day (the scalar magnetometer was off; X/Y/Z ran on)."""
    out = []
    for ln in text.splitlines():
        if ln[:2] == "20":
            parts = ln.split()
            hh, mm = int(parts[1][0:2]), int(parts[1][3:5])
            if hh * 60 + mm in minutes:
                parts[6] = "99999.00"
                ln = f"{parts[0]} {parts[1]} {parts[2]}     " + "  ".join(parts[3:])
        out.append(ln)
    return "\r\n".join(out) + "\r\n"


def test_minutes_missing_from_the_scalar_record_are_filled_from_the_components():
    whole = iaga_day("2026-11-10", scalar_error=lambda m: np.full(len(m), -0.2))
    holed = _drop_scalar(whole, set(range(180, 420)))            # 03-07 UTC: four hours without F
    data, report = combine_observatory_files([("cyg20261110pmin.min", holed)])
    day = report["days"][0]

    assert day["n_points"] == 1440 and day["coverage_frac"] == 1.0
    assert day["n_filled_from_vector"] == 240
    assert day["scalar_disagreement"] is None
    # the filled stretch is the field that was there, on the scalar record's level
    full, _ = combine_observatory_files([("cyg20261110pmin.min", whole)])
    assert np.abs(data.df["mag"].to_numpy() - full.df["mag"].to_numpy()).max() < 0.02


def test_a_day_with_no_scalar_record_at_all_is_still_read_and_sits_on_the_other_days_level():
    clean = iaga_day("2026-11-10", scalar_error=lambda m: np.full(len(m), -0.2))
    no_scalar = _drop_scalar(iaga_day("2026-11-11", scalar_error=lambda m: np.full(len(m), -0.2)), set(range(1440)))
    data, report = combine_observatory_files([("cyg20261110pmin.min", clean), ("cyg20261111pmin.min", no_scalar)])

    assert [d["date"] for d in report["days"]] == ["2026-11-10", "2026-11-11"]
    assert report["files_skipped"] == []
    assert len(data.df) == 2 * 1440
    # the file with no F at all is the vector field as it stands: 0.2 nT above the scalar level here,
    # not the hundreds of nT a different observatory would be
    second = data.df[data.df["timestamp"] >= "2026-11-11"]["mag"].to_numpy()
    assert np.abs(second - vector_total(no_scalar).to_numpy()).max() < 0.02


def test_flight_day_coverage_is_sent_again_when_the_flights_are_uploaded_after_the_base(client):
    """Codex review, 2026-11-14: the coverage was worked out only when the
    base was uploaded, so a base loaded first (or flights replaced later)
    left the screen without it - or with the previous survey's."""
    pid = client.post("/api/projects").json()["project_id"]
    r = _upload_folder(client, pid, [("cyg20260723pmin.min", iaga_day("2026-07-23"))])
    assert r.status_code == 200, r.text
    assert r.json()["flight_coverage"] is None              # no flights yet: nothing to say

    drone = FIXTURES / "sample_drone_survey.csv"            # flown 2026-07-24: not in the folder
    r = client.post(f"/api/projects/{pid}/upload/drone", files={"files": (drone.name, drone.read_bytes(), "text/csv")})
    assert r.status_code == 200, r.text
    refreshed = r.json()["base_summary"]
    assert refreshed["flight_coverage"] == [{"date": "2026-07-24", "covered_frac": 0.0}]
    assert refreshed["source"]["distance_from_survey_km"] > 100

    # and a project without a base gets no base summary with its flights
    other = client.post("/api/projects").json()["project_id"]
    r = client.post(f"/api/projects/{other}/upload/drone", files={"files": (drone.name, drone.read_bytes(), "text/csv")})
    assert "base_summary" not in r.json()


# ---------------------------------------------------------------- saved as one CSV

def test_the_checked_record_is_saved_as_one_csv_in_the_nearest_observatory_format(client):
    """'CSV로 파일 저장': the days joined and the disturbed scalar day
    already replaced, as plain (timestamp, mag_nT) rows."""
    pid = _project_with_drone(client)
    bump = lambda m: np.where((m > 300) & (m < 500), 6.0 * np.sin((m - 300) / 200 * np.pi), 0.0)   # noqa: E731
    assert _upload_folder(client, pid, [
        ("cyg20260722pmin.min", iaga_day("2026-07-22")),
        ("cyg20260724pmin.min", iaga_day("2026-07-24", scalar_error=bump)),
    ]).status_code == 200

    r = client.get(f"/api/projects/{pid}/base/observatory-files/csv")
    assert r.status_code == 200, r.text
    assert "cyg_base_20260722_20260724.csv" in r.headers["content-disposition"]
    lines = r.text.splitlines()
    assert lines[0] == "timestamp,mag_nT"
    assert lines[1].startswith("2026-07-22 00:00:00,") and lines[-1].startswith("2026-07-24 23:59:00,")
    assert len(lines) == 1 + 2 * 1440

    saved = pd.read_csv(io.StringIO(r.text))
    project = store.get(pid)
    assert np.abs(saved["mag_nT"].to_numpy() - project.base_raw["mag"].to_numpy()).max() <= 0.0005
    # what is saved is the corrected record: the 6 nT scalar bump is not in it
    day2 = saved["mag_nT"].to_numpy()[1440:]
    assert np.abs(np.diff(day2)).max() < 0.2


def test_saving_needs_a_folder_loaded_first(client):
    pid = _project_with_drone(client)
    r = client.get(f"/api/projects/{pid}/base/observatory-files/csv")
    assert r.status_code == 400 and "폴더" in r.json()["detail"]
    base = FIXTURES / "sample_base_station.csv"
    assert client.post(f"/api/projects/{pid}/upload/base", files={"files": (base.name, base.read_bytes(), "text/csv")}).status_code == 200
    assert client.get(f"/api/projects/{pid}/base/observatory-files/csv").status_code == 400


def test_the_saved_csv_used_as_a_base_file_gives_the_same_result_as_the_folder(client):
    """The CSV goes back in through the ordinary base upload. It is a
    1-minute observatory record whichever door it comes through, so the
    field-logger trim and despike leave it alone (they changed 145 of
    5,760 values of the real Cheongyang CSV, by up to 1.0 nT)."""
    pid = _project_with_drone(client)
    assert _upload_folder(client, pid, [("cyg20260724pmin.min", iaga_day("2026-07-24"))]).status_code == 200
    r = client.post(f"/api/projects/{pid}/process", json={})
    assert r.status_code == 200, r.text
    from_folder = store.get(pid).processed["mag_diurnal_corrected"].to_numpy().copy()
    csv = client.get(f"/api/projects/{pid}/base/observatory-files/csv").content

    pid2 = _project_with_drone(client)
    r = client.post(f"/api/projects/{pid2}/upload/base", files={"files": ("cyg_base_20260724.csv", csv, "text/csv")})
    assert r.status_code == 200, r.text
    assert r.json()["n_points"] == 1440
    r = client.post(f"/api/projects/{pid2}/process", json={})
    assert r.status_code == 200, r.text
    qc = r.json()["base_qc"]
    assert qc["skipped_for_observatory_record"] is True
    assert qc["n_points_corrected"] == 1440 and qc["n_spikes_removed"] == 0
    from_csv = store.get(pid2).processed["mag_diurnal_corrected"].to_numpy()
    assert np.abs(from_csv - from_folder).max() < 0.002


@pytest.mark.skipif(not (GASADO / "base_CYG").exists(), reason="the GaSaDo Cheongyang files are not on this machine")
def test_gasado_cheongyang_csv_has_the_vector_total_on_the_disturbed_day(client):
    pid = client.post("/api/projects").json()["project_id"]
    files = sorted((GASADO / "base_CYG").glob("cyg*pmin.min"))
    assert _upload_folder(client, pid, [(f.name, f.read_text(encoding="utf-8", errors="replace")) for f in files]).status_code == 200
    r = client.get(f"/api/projects/{pid}/base/observatory-files/csv")
    assert r.status_code == 200, r.text
    saved = pd.read_csv(io.StringIO(r.text), parse_dates=["timestamp"])
    assert len(saved) == 1440 * len(files)
    step = saved["timestamp"].diff().dt.total_seconds()
    assert step.min() == 60.0                         # every minute once, in order
    day = saved[saved["timestamp"].dt.strftime("%Y-%m-%d") == "2026-11-11"]["mag_nT"].to_numpy()
    assert np.abs(np.diff(day)).max() < 1.5           # the scalar record of that day jumps by several nT


# ---------------------------------------------------------------- downloaded instead of picked

def _service(monkeypatch, days: dict, asked: list | None = None):
    """Stand in for the data service: `days` maps an ISO date to the text
    it sends (None = the service has nothing for that day)."""
    from magcore import intermagnet

    def fake(iaga_code, start_date, days_wanted=1, timeout_seconds=20.0, **kwargs):
        if asked is not None:
            asked.append((iaga_code, start_date.isoformat()))
        text = days.get(start_date.isoformat())
        if text is None:
            raise intermagnet.IntermagnetFetchError("no data for that day")
        return text

    monkeypatch.setattr(intermagnet, "fetch_iaga2002_text", lambda code, d, days=1, timeout_seconds=20.0: fake(code, d, days, timeout_seconds))


def test_the_flight_days_of_cheongyang_are_downloaded_and_used_like_a_folder(client, monkeypatch):
    """'청양 자료 내려받기': no files on disk - the flight days only."""
    asked = []
    bump = lambda m: np.where((m > 300) & (m < 500), 6.0 * np.sin((m - 300) / 200 * np.pi), 0.0)   # noqa: E731
    _service(monkeypatch, {"2026-07-24": iaga_day("2026-07-24", scalar_error=bump)}, asked)
    pid = _project_with_drone(client)                      # flown 2026-07-24

    r = client.post(f"/api/projects/{pid}/base/observatory-files/fetch")
    assert r.status_code == 200, r.text
    summary = r.json()
    assert asked == [("CYG", "2026-07-24")]                # that day and nothing else
    source = summary["source"]
    assert source["type"] == "observatory_files" and source["iaga_code"] == "CYG"
    assert source["downloaded"] is True and source["dates_not_available"] == []
    assert [d["date"] for d in source["days"]] == ["2026-07-24"]
    assert source["days"][0]["scalar_disagreement"] is not None       # the same check as a file gets
    assert summary["n_points"] == 1440
    assert summary["flight_coverage"] == [{"date": "2026-07-24", "covered_frac": 1.0}]

    r = client.post(f"/api/projects/{pid}/process", json={})
    assert r.status_code == 200, r.text
    assert r.json()["base_qc"]["skipped_for_observatory_record"] is True
    assert client.get(f"/api/projects/{pid}/base/observatory-files/csv").status_code == 200


def test_a_downloaded_record_is_the_same_as_the_folder_of_the_same_days(client, monkeypatch):
    texts = {"2026-07-23": iaga_day("2026-07-23"), "2026-07-24": iaga_day("2026-07-24")}
    _service(monkeypatch, texts)
    pid = _project_with_drone(client)
    r = client.post(f"/api/projects/{pid}/base/observatory-files/fetch", json={"start_date": "2026-07-23", "end_date": "2026-07-24"})
    assert r.status_code == 200, r.text
    downloaded = store.get(pid).base_raw.copy()

    pid2 = _project_with_drone(client)
    assert _upload_folder(client, pid2, [(f"cyg{d.replace('-', '')}pmin.min", t) for d, t in texts.items()]).status_code == 200
    from_folder = store.get(pid2).base_raw
    assert len(downloaded) == len(from_folder) == 2880
    assert np.array_equal(downloaded["mag"].to_numpy(), from_folder["mag"].to_numpy())
    assert (downloaded["timestamp"].to_numpy() == from_folder["timestamp"].to_numpy()).all()


def test_a_day_the_service_does_not_have_is_named_not_estimated(client, monkeypatch):
    _service(monkeypatch, {"2026-07-23": iaga_day("2026-07-23"), "2026-07-24": None})
    pid = _project_with_drone(client)
    r = client.post(f"/api/projects/{pid}/base/observatory-files/fetch", json={"start_date": "2026-07-23", "end_date": "2026-07-24"})
    assert r.status_code == 200, r.text
    summary = r.json()
    assert summary["source"]["dates_not_available"] == ["2026-07-24"]
    assert summary["n_points"] == 1440                                     # nothing made up for the 24th
    assert summary["flight_coverage"] == [{"date": "2026-07-24", "covered_frac": 0.0}]


def test_nothing_downloaded_leaves_the_base_as_it_was_and_says_why(client, monkeypatch):
    _service(monkeypatch, {})
    pid = _project_with_drone(client)
    base = FIXTURES / "sample_base_station.csv"
    before = client.post(f"/api/projects/{pid}/upload/base", files={"files": (base.name, base.read_bytes(), "text/csv")}).json()
    r = client.post(f"/api/projects/{pid}/base/observatory-files/fetch")
    assert r.status_code == 400
    assert "받아오지 못했습니다" in r.json()["detail"] and "폴더 선택" in r.json()["detail"]
    project = store.get(pid)
    assert len(project.base_raw) == before["n_points"] and project.base_source is None


def test_downloading_needs_flight_days_or_dates(client, monkeypatch):
    _service(monkeypatch, {})
    pid = client.post("/api/projects").json()["project_id"]
    r = client.post(f"/api/projects/{pid}/base/observatory-files/fetch")
    assert r.status_code == 400 and "드론 자료" in r.json()["detail"]
