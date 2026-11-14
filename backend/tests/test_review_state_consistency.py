"""What the project holds stays consistent with the readings it holds.

Found in the whole-program review of 2026-11-14 (Codex, GPT-6-Astra): each
test is a sequence of ordinary actions after which the project used to hold,
show or save something that no longer described its data.
"""
from __future__ import annotations

import inspect
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import project_grids, project_inversion
from app import store as store_module
from app.autosave import AutosaveManager
from app.main import app
from app.models import (
    DEFAULT_GRID_METHOD,
    BlockShiftApplyRequest,
    InversionParams,
    InversionSliceRequest,
    ManualExcludeRequest,
    RepeatPassApplyRequest,
    SourceRemovalRequest,
)
from app.store import Project, ProjectError
from app.store import store as project_store

DRONE_CSV = "tests/fixtures/sample_drone_survey.csv"
BASE_CSV = "tests/fixtures/sample_base_station.csv"


def _processed():
    client = TestClient(app)
    pid = client.post("/api/projects").json()["project_id"]
    with open(DRONE_CSV, "rb") as f:
        client.post(f"/api/projects/{pid}/upload/drone", files={"files": ("d.csv", f, "text/csv")})
    with open(BASE_CSV, "rb") as f:
        client.post(f"/api/projects/{pid}/upload/base", files={"files": ("b.csv", f, "text/csv")})
    r = client.post(f"/api/projects/{pid}/process", json={"line_params": {}, "diurnal_params": {}})
    assert r.status_code == 200, r.text
    return client, pid, project_store.get(pid)


def _on_line_ids(project, n=40):
    """Ids of readings that are in use (on a survey line), from the middle of the survey."""
    df = project.processed
    ids = df.loc[df["line_id"] >= 0, "point_id"]
    start = len(ids) // 2
    return [int(i) for i in ids.iloc[start:start + n]]


def _plant_two_flights(project, step_nt=7.0):
    """The longest line flown again in a second flight, reading step_nt higher."""
    df = project.processed_base
    on_line = df[df["line_id"] >= 0]
    longest = on_line["line_id"].value_counts().index[0]
    repeated = df[df["line_id"] == longest].copy()
    repeated["source_file_index"] = 1
    repeated["line_id"] = int(on_line["line_id"].max()) + 1
    repeated["point_id"] = repeated["point_id"] + df["point_id"].max() + 1
    for col in ("anomaly", "tmi"):
        repeated[col] = repeated[col] + step_nt
    df = df.copy()
    df["source_file_index"] = 0
    combined = pd.concat([df, repeated], ignore_index=True)
    project.processed_base = combined
    project.processed = combined.copy()
    project._invalidate_derived()


def _plant_three_files(project):
    """The survey's lines dealt out to three files, west to east."""
    df = project.processed_base.copy()
    edges = np.quantile(df["x"], [1 / 3, 2 / 3])
    df["source_file_index"] = np.digitize(df["x"].to_numpy(), edges)
    project.processed_base = df
    project.processed = df.copy()
    project._invalidate_derived()


# ------------------------------------------------------------------ levelling

def test_levelling_flights_a_second_time_keeps_the_first_levelling():
    client, pid, project = _processed()
    _plant_two_flights(project, step_nt=7.0)
    client.post(f"/api/projects/{pid}/repeat-passes/apply", json={"mode": "apply"})
    first = dict(project.repeat_pass_offsets)
    assert abs(first[1] - first[0] - 7.0) < 1.0

    again = client.post(f"/api/projects/{pid}/repeat-passes/apply", json={"mode": "apply"})
    assert again.status_code == 200, again.text
    # the second press finds nothing left to remove and adds that nothing
    assert abs((project.repeat_pass_offsets[1] - project.repeat_pass_offsets[0]) - 7.0) < 1.0
    measured = client.post(f"/api/projects/{pid}/repeat-passes", json={}).json()
    assert measured["median_offset_nt"] < 1.0                       # the step did not come back


def test_redoing_one_file_of_a_block_leaves_the_other_files_shift_alone():
    _, _, project = _processed()
    _plant_three_files(project)
    project.apply_block_shift(BlockShiftApplyRequest(mode="manual", target_files=[1, 2], manual_constant_nt=20.0))
    project.apply_block_shift(BlockShiftApplyRequest(mode="manual", target_files=[2], manual_constant_nt=25.0))

    by_file = {tuple(s["files"]): s["constant_nt"] for s in project.block_shifts}
    assert by_file == {(1,): 20.0, (2,): 25.0}
    base, now = project.processed_base, project.processed
    for index, expected in ((0, 0.0), (1, 20.0), (2, 25.0)):
        rows = base["source_file_index"].to_numpy() == index
        assert np.allclose(base["anomaly"].to_numpy()[rows] - now["anomaly"].to_numpy()[rows], expected)

    # and taking file 2's shift off again leaves file 1's
    project.apply_block_shift(BlockShiftApplyRequest(mode="reset", target_files=[2]))
    assert [(s["files"], s["constant_nt"]) for s in project.block_shifts] == [([1], 20.0)]


def test_a_levelling_change_takes_off_the_height_normalisation_fitted_before_it_and_says_so():
    client, pid, project = _processed()
    _plant_three_files(project)
    assert client.post(f"/api/projects/{pid}/height-normalization/apply", json={"mode": "apply"}).status_code == 200
    assert project.height_normalization is not None

    r = client.post(f"/api/projects/{pid}/block-leveling/apply",
                    json={"mode": "manual", "reference_files": [], "target_files": [2], "manual_constant_nt": 5.0})
    assert r.status_code == 200, r.text
    assert r.json()["height_normalization_reset"] is True
    assert project.height_normalization is None
    assert r.json()["process_summary"]["height_normalization"]["applied"] is False

    # with none in force there is nothing to report
    r = client.post(f"/api/projects/{pid}/block-leveling/apply",
                    json={"mode": "manual", "reference_files": [], "target_files": [2], "manual_constant_nt": 6.0})
    assert r.json()["height_normalization_reset"] is False


# ------------------------------------------------------------------ new readings

def test_uploading_other_flights_drops_what_was_worked_out_on_the_old_ones():
    client, pid, project = _processed()
    ids = _on_line_ids(project)
    project.set_manual_exclude(ManualExcludeRequest(mode="point_ids", action="exclude", point_ids=ids))
    assert project.manual_overrides and project.processed is not None

    with open(DRONE_CSV, "rb") as f:
        r = client.post(f"/api/projects/{pid}/upload/drone", files={"files": ("other.csv", f, "text/csv")})
    assert r.status_code == 200, r.text
    assert project.processed is None and project.processed_base is None
    assert project.manual_overrides == {} and project.manual_smooth_point_ids == set()

    # saved now and opened again, the new readings carry none of the old exclusions
    reopened = Project(id="reopened-after-upload")
    reopened.load_project_bundle(project.save_project_bundle())
    assert reopened.manual_overrides == {}


def test_opening_a_file_does_not_keep_the_previous_projects_sensor_height_or_inversion(monkeypatch):
    _, _, saved = _processed()
    bundle = saved.save_project_bundle()

    _, _, target = _processed()
    target.sensor_height = object()                       # stands in for a correction fitted on other flights
    target.inversion_summary_cache = {"n_obs": 1}
    object.__setattr__(target, "inversion_result", object())

    def must_not_be_called(self, df):
        raise AssertionError("the previous project's sensor heights were written into the opened file's readings")

    monkeypatch.setattr(Project, "_write_sensor_height", must_not_be_called)
    summary = target.load_project_bundle(bundle)
    assert target.sensor_height is None
    assert target.inversion_result is None and summary["inversion_restored"] is False


# ------------------------------------------------------------------ stale results

def test_results_computed_before_an_edit_are_reported_stale_until_recomputed():
    client, pid, project = _processed()
    r = client.post(f"/api/projects/{pid}/euler-deconvolution", json={})
    assert r.status_code == 200, r.text
    assert project.euler_summary_cache is not None
    assert project.process_summary()["stale_results"] == []

    ids = _on_line_ids(project)
    summary = project.set_manual_exclude(ManualExcludeRequest(mode="point_ids", action="exclude", point_ids=ids))
    assert summary["stale_results"] == [{"key": "euler_summary_cache", "label": "오일러 디컨볼루션"}]
    assert project.is_stale("euler_summary_cache")

    assert client.post(f"/api/projects/{pid}/euler-deconvolution", json={}).status_code == 200
    assert project.process_summary()["stale_results"] == []


def test_a_new_prospectivity_map_is_not_built_from_layers_older_than_the_data(monkeypatch):
    _, _, project = _processed()
    project.lineament_summary_cache = {"available": True, "lineaments": [{"points_latlon": [[46.48, 106.27]]}]}
    project.contact_summary_cache = {"available": True, "contacts": [{"points_latlon": [[46.48, 106.27]]}]}
    seen = {}

    def fake(*args, **kwargs):
        seen.update(lineaments=kwargs["lineament_points_latlon"], contacts=kwargs["contact_points_latlon"])
        return {"available": True, "targets": []}

    monkeypatch.setattr("app.project_interpretation.compute_prospectivity", fake)
    from app.models import ProspectivityRequest

    project.run_prospectivity(ProspectivityRequest())
    assert seen["lineaments"] and seen["contacts"]                  # current: used

    ids = _on_line_ids(project)
    project.set_manual_exclude(ManualExcludeRequest(mode="point_ids", action="exclude", point_ids=ids))
    project.run_prospectivity(ProspectivityRequest())
    assert seen["lineaments"] is None and seen["contacts"] is None   # older than the readings: left out


# ------------------------------------------------------------------ inversion

def test_an_inversion_after_height_normalisation_places_the_readings_at_the_reference_altitude(monkeypatch):
    client, pid, project = _processed()
    assert client.post(f"/api/projects/{pid}/height-normalization/apply", json={"mode": "apply"}).status_code == 200
    z_ref = project.height_normalization.z_ref_m
    flown = project.processed["altitude_ellipsoidal_m"].to_numpy(dtype=float)
    assert np.nanmax(flown) - np.nanmin(flown) > 5.0             # the survey was not flown level
    heights = {}
    real = project_inversion.build_sensitivity_matrix

    def recording(obs_x, obs_y, obs_z, *args, **kwargs):
        heights["z"] = np.asarray(obs_z, dtype=float).copy()
        return real(obs_x, obs_y, obs_z, *args, **kwargs)

    monkeypatch.setattr(project_inversion, "build_sensitivity_matrix", recording)
    project.run_inversion(InversionParams(max_iterations=2))
    assert np.allclose(heights["z"], z_ref)

    # and the slice put on the map is what a click on the map reads
    project.get_inversion_horizontal_slice(InversionSliceRequest(layer_index=0))
    assert project.last_overlay.label == "inversion_slice"
    assert project.last_overlay.values.shape == project.inversion_result.mesh.active.shape[:2]


def test_an_inversion_file_from_another_projection_is_refused_and_never_changes_the_field_direction():
    _, _, project = _processed()
    project.run_inversion(InversionParams(max_iterations=2))
    npz = project.export_inversion_npz()
    epsg, inclination, declination = project.utm_epsg, project.inclination_deg, project.declination_deg

    # the same model, labelled as made somewhere else
    import io

    with np.load(io.BytesIO(npz), allow_pickle=False) as loaded:
        fields = {k: loaded[k] for k in loaded.files}
    fields.update(utm_epsg=np.array(32652 if epsg != 32652 else 32651), inclination_deg=np.array(10.0), declination_deg=np.array(20.0))
    buf = io.BytesIO()
    np.savez_compressed(buf, **fields)
    with pytest.raises(ProjectError, match="다른 좌표계"):
        project.import_inversion_npz(buf.getvalue())
    assert (project.utm_epsg, project.inclination_deg, project.declination_deg) == (epsg, inclination, declination)

    # in this project's own projection it loads, and the field direction is still the project's
    fields.update(utm_epsg=np.array(epsg))
    buf = io.BytesIO()
    np.savez_compressed(buf, **fields)
    project.import_inversion_npz(buf.getvalue())
    assert (project.inclination_deg, project.declination_deg) == (inclination, declination)


# ------------------------------------------------------------------ grids

def test_the_report_and_every_other_default_caller_grid_the_way_the_screen_does():
    assert inspect.signature(Project._grid_for).parameters["method"].default == DEFAULT_GRID_METHOD == "linear"


def test_a_grid_finished_after_an_edit_is_not_put_in_front_of_the_next_request(monkeypatch):
    _, _, project = _processed()
    real = project_grids.grid_points

    def edited_meanwhile(*args, **kwargs):
        result = real(*args, **kwargs)
        project._invalidate_derived()                 # someone excluded points while this was computing
        return result

    monkeypatch.setattr(project_grids, "grid_points", edited_meanwhile)
    project._grid_for("anomaly", 20.0)
    assert project.grid_cache == {}                  # the result of the old readings went nowhere

    monkeypatch.setattr(project_grids, "grid_points", real)
    project._grid_for("anomaly", 20.0)
    assert len(project.grid_cache) == 1              # an undisturbed one is cached as before


# ------------------------------------------------------------------ structure removal

def test_a_batch_of_structures_that_fails_part_way_removes_none_of_them(monkeypatch):
    _, _, project = _processed()
    calls = {"n": 0}

    class Fitted:
        def summary(self):
            return {}

    def second_one_fails(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise ValueError("주변 측점이 부족합니다")
        return Fitted()

    monkeypatch.setattr(store_module, "fit_source_removal", second_one_fails)
    monkeypatch.setattr(store_module, "apply_source_removals", lambda x, y, v, removals: v)
    lat, lon = float(project.processed["lat"].mean()), float(project.processed["lon"].mean())
    square = [[lat, lon], [lat + 1e-4, lon], [lat + 1e-4, lon + 1e-4], [lat, lon + 1e-4]]
    with pytest.raises(ProjectError):
        project.set_source_removal(SourceRemovalRequest(mode="add", polygons=[square, square]))
    assert calls["n"] == 2 and project.source_removals == []


# ------------------------------------------------------------------ autosave

def test_an_autosave_id_cannot_name_a_file_outside_the_autosave_folder(tmp_path):
    folder = tmp_path / "autosave"
    folder.mkdir()
    victims = [tmp_path / "victim.magproj", tmp_path / "victim.json"]
    for v in victims:
        v.write_text("not ours")
    manager = AutosaveManager(project_store, directory=folder)

    for bad in ("..\\victim", "../victim", "..", "a/b", ""):
        manager.delete(bad)
        assert manager.has_saved(bad) is False
        with pytest.raises(FileNotFoundError):
            manager.restore(bad)
    assert all(v.read_text() == "not ours" for v in victims)

    client = TestClient(app)
    assert client.post("/api/projects/..%5cvictim/open").status_code == 404


def test_uploading_a_calibration_flight_or_removing_the_terrain_model_counts_as_a_change():
    client, pid, project = _processed()
    project.changed_at = 0.0
    with open(DRONE_CSV, "rb") as f:
        project.load_heading_calibration([f])
    assert project.changed_at > 0.0
    project.changed_at = 0.0
    project.clear_dem()
    assert project.changed_at > 0.0


# ------------------------------------------------------------------ what the screen is told

def test_a_smoothing_response_says_what_was_smoothed_before_it():
    """Undo on a reopened project goes back to the smoothing it came with,
    which the screen only knows from this."""
    client, pid, project = _processed()
    first = _on_line_ids(project, 20)
    r = client.post(f"/api/projects/{pid}/smooth", json={"mode": "point_ids", "point_ids": first}).json()
    assert r["manual_smooth_point_ids_before"] == [] and r["manual_smooth_point_ids"] == sorted(first)

    reopened = Project(id="reopened-with-smoothing")
    reopened.load_project_bundle(project.save_project_bundle())
    more = [i for i in _on_line_ids(reopened, 60) if i not in first][:10]
    from app.models import ManualSmoothRequest

    r = reopened.set_manual_smoothing(ManualSmoothRequest(mode="point_ids", point_ids=more))
    assert r["manual_smooth_point_ids_before"] == sorted(first)        # what one undo must restore
    assert r["manual_smooth_point_ids"] == sorted(first + more)


def test_the_repeatability_flight_is_saved_with_the_project():
    _, _, project = _processed()
    with open(DRONE_CSV, "rb") as f:
        info = project.load_repeatability([f])
    reopened = Project(id="reopened-with-repeatability")
    summary = reopened.load_project_bundle(project.save_project_bundle())
    assert reopened.repeatability_raw is not None and len(reopened.repeatability_raw) == info["n_points"]
    assert summary["repeatability_upload"]["n_points"] == info["n_points"]

    plain = Project(id="reopened-without-repeatability")
    _, _, other = _processed()
    assert plain.load_project_bundle(other.save_project_bundle())["repeatability_upload"] is None


def test_what_an_edit_left_behind_is_said_once_and_cleared_by_the_next_edit():
    client, pid, project = _processed()
    _plant_three_files(project)
    assert project.process_summary()["edit_notices"] == []
    client.post(f"/api/projects/{pid}/height-normalization/apply", json={"mode": "apply"})
    r = client.post(f"/api/projects/{pid}/block-leveling/apply",
                    json={"mode": "manual", "reference_files": [], "target_files": [2], "manual_constant_nt": 5.0}).json()
    notices = r["process_summary"]["edit_notices"]
    assert len(notices) == 1 and "비행 고도 정규화" in notices[0] and "해제" in notices[0]

    summary = project.set_manual_exclude(ManualExcludeRequest(mode="point_ids", action="exclude", point_ids=_on_line_ids(project, 5)))
    assert summary["edit_notices"] == []
