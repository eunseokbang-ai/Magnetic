"""What the screen is handed when a project is opened again (2026-12 web
app review): the DEM it holds and the geoid correction its last inversion
used, the heading calibration flight, and the count of smoothed readings -
none of which were in the answer, so the screen showed "no DEM" over a
project that had one and re-ran the inversion with correction 0."""
import io
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np
import rasterio
from fastapi.testclient import TestClient
from rasterio.crs import CRS
from rasterio.transform import from_origin

from app.main import app
from app.store import store as project_store

DRONE_CSV = "tests/fixtures/sample_drone_survey.csv"
BASE_CSV = "tests/fixtures/sample_base_station.csv"
INVERSION = {"obs_cell_size_m": 40.0, "depth_extent_m": 100.0, "n_layers": 4}


def _processed_project(client):
    pid = client.post("/api/projects").json()["project_id"]
    with open(DRONE_CSV, "rb") as f:
        drone = f.read()
    client.post(f"/api/projects/{pid}/upload/drone", files={"files": ("d.csv", drone, "text/csv")})
    with open(BASE_CSV, "rb") as f:
        client.post(f"/api/projects/{pid}/upload/base", files={"files": ("b.csv", f.read(), "text/csv")})
    r = client.post(f"/api/projects/{pid}/process", json={})
    assert r.status_code == 200, r.text
    return pid, drone


def _upload_flat_dem(client, pid, tmp_path, name="site_dem.tif"):
    project = project_store.get(pid)
    df = project.processed
    xmin, xmax = df["x"].min() - 500, df["x"].max() + 500
    ymin, ymax = df["y"].min() - 500, df["y"].max() + 500
    path = str(tmp_path / "dem.tif")
    w = h = 40
    with rasterio.open(
        path, "w", driver="GTiff", height=h, width=w, count=1, dtype="float32", crs=CRS.from_epsg(project.utm_epsg),
        transform=from_origin(xmin, ymax, (xmax - xmin) / w, (ymax - ymin) / h),
    ) as dst:
        dst.write(np.full((h, w), 50.0, dtype="float32"), 1)
    with open(path, "rb") as f:
        r = client.post(f"/api/projects/{pid}/upload/dem", files={"file": (name, f, "image/tiff")})
    assert r.status_code == 200, r.text


def test_a_project_without_a_dem_or_a_calibration_flight_says_so():
    client = TestClient(app)
    pid, _drone = _processed_project(client)
    body = client.post(f"/api/projects/{pid}/open").json()
    assert body["dem_status"] is None
    assert body["dem_geoid_offset_m"] is None            # no inversion was run
    assert body["heading_calibration_summary"] is None
    assert body["process_summary"]["n_manual_smoothed"] == 0


def test_reopening_from_memory_hands_back_the_dem_and_its_geoid_correction(tmp_path):
    client = TestClient(app)
    pid, drone = _processed_project(client)
    _upload_flat_dem(client, pid, tmp_path)
    # a DEM alone: it is there, no correction has been used yet
    body = client.post(f"/api/projects/{pid}/open").json()
    assert body["dem_status"] == {"name": "site_dem.tif"} and body["dem_geoid_offset_m"] is None

    assert client.post(f"/api/projects/{pid}/inversion", json={**INVERSION, "dem_geoid_offset_m": 25.0}).status_code == 200
    r = client.post(f"/api/projects/{pid}/upload/heading_calibration", files={"files": ("cal.csv", drone, "text/csv")})
    assert r.status_code == 200, r.text
    body = client.post(f"/api/projects/{pid}/open").json()
    assert body["source"] == "memory"
    assert body["dem_status"] == {"name": "site_dem.tif"}
    assert body["dem_geoid_offset_m"] == 25.0
    assert body["heading_calibration_summary"]["n_points"] == r.json()["n_points"] > 0


def test_a_saved_project_comes_back_with_its_dem_state_and_smoothing_count(tmp_path):
    client = TestClient(app)
    pid, _drone = _processed_project(client)
    _upload_flat_dem(client, pid, tmp_path)
    assert client.post(f"/api/projects/{pid}/inversion", json={**INVERSION, "dem_geoid_offset_m": 25.0}).status_code == 200
    ids = [int(i) for i in project_store.get(pid).processed["point_id"].to_numpy()[100:140]]
    r = client.post(f"/api/projects/{pid}/smooth", json={"mode": "point_ids", "point_ids": ids})
    assert r.status_code == 200, r.text
    n_smoothed = r.json()["n_manual_smoothed"]
    assert n_smoothed > 0
    bundle = client.get(f"/api/projects/{pid}/save").content

    # opened over a project that has an inversion of its own with another correction
    other, _ = _processed_project(client)
    _upload_flat_dem(client, other, tmp_path, name="other_dem.tif")
    assert client.post(f"/api/projects/{other}/inversion", json={**INVERSION, "dem_geoid_offset_m": 7.0}).status_code == 200
    r = client.post(f"/api/projects/{other}/load", files={"file": ("p.zip", io.BytesIO(bundle), "application/zip")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["dem_status"] == {"name": "site_dem.tif"}
    assert body["dem_geoid_offset_m"] == 25.0
    assert body["process_summary"]["n_manual_smoothed"] == n_smoothed

    # a file saved without a DEM, opened over a project that has one: its state is the file's
    plain, _ = _processed_project(client)
    bundle_plain = client.get(f"/api/projects/{plain}/save").content
    r = client.post(f"/api/projects/{other}/load", files={"file": ("p.zip", io.BytesIO(bundle_plain), "application/zip")})
    assert r.status_code == 200, r.text
    assert r.json()["dem_status"] is None and r.json()["dem_geoid_offset_m"] is None
