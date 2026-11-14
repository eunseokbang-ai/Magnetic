"""Interpretation products drawn or computed in the wrong place.

Found in the whole-program review of 2026-11-14 (Codex, GPT-6-Astra).
"""
from __future__ import annotations

import base64
import io
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np
import pytest
import rasterio
from PIL import Image
from pyproj import Transformer
from rasterio.transform import from_origin

from magcore.depth_estimation import CONTACT_DEPTH_FACTOR, analytic_signal_depth_estimates
from magcore.inversion import InversionResult, build_mesh, path_slice_3d, render_section_png, vertical_section
from magcore.overlay_image import load_geotiff_overlay
from magcore.vector_layer import load_vector_layer


# ------------------------------------------------------------------ inversion section

def _model(nx=12, ny=10, n_layers=8, depth=150.0):
    x = 1000.0 + 20.0 * np.arange(nx)
    y = 5000.0 + 20.0 * np.arange(ny)
    mesh = build_mesh(x, y, np.zeros((ny, nx)), 20.0, depth, n_layers, growth_factor=1.15)
    chi = np.zeros(mesh.active.shape)
    return mesh, chi


def _result(mesh, chi):
    return InversionResult(mesh=mesh, susceptibility=chi, predicted_nt=np.zeros(1), observed_nt=np.zeros(1),
                           rms_misfit_nt=0.0, n_active_cells=int(mesh.active.sum()), n_obs=1, iterations=1)


def test_a_section_draws_each_layer_between_its_own_top_and_bottom():
    mesh, chi = _model()
    chi[:, :, 2] = 0.05                                    # one layer: the third
    path_x = np.linspace(mesh.x_centers[0], mesh.x_centers[-1], 60)
    path_y = np.full(60, mesh.y_centers[4])
    section, distance, ground = vertical_section(_result(mesh, chi), path_x, path_y)
    png = render_section_png(section, distance, mesh.z_centers, ground, path_x, path_y, mesh.x_centers, mesh.y_centers,
                             profile="ew", cmap_name="viridis", layer_thickness_m=mesh.layer_thickness_m)

    top = -np.concatenate([[0.0], np.cumsum(mesh.layer_thickness_m)[:-1]])
    bottom = -np.cumsum(mesh.layer_thickness_m)
    assert png["layer_top_m"] == pytest.approx(top) and png["layer_bottom_m"] == pytest.approx(bottom)
    assert png["layer_bottom_m"][-1] == pytest.approx(-150.0)

    # where the coloured band is in the picture: between the third layer's top and bottom
    image = np.asarray(Image.open(io.BytesIO(base64.b64decode(png["image_data_url"].split(",")[1]))).convert("RGB")).astype(int)
    h, w, _ = image.shape
    left, right, axes_top, axes_bottom = 0.09 * w, 0.87 * w, (1 - 0.88) * h, (1 - 0.13) * h     # the axes rectangle in render_section_png
    column = image[:, int(0.75 * (left + right) / 1.0 * 0 + (left + 0.75 * (right - left)))]     # clear of the locator inset
    background = column[int(axes_bottom) - 3]                                                     # the deepest layer: zero
    band = np.nonzero(np.abs(column - background).sum(axis=1) > 60)[0]
    band = band[(band > axes_top + 2) & (band < axes_bottom - 2)]
    assert len(band) > 3

    def elevation(row):                                    # picture row -> elevation, from the axes' own limits
        return 0.0 - (row - axes_top) / (axes_bottom - axes_top) * 150.0

    assert elevation(band.min()) == pytest.approx(top[2], abs=2.5)
    assert elevation(band.max()) == pytest.approx(bottom[2], abs=2.5)
    # drawn as equal rows between the first and last layer centres it sat 46 m down, not 31 m
    assert abs(0.5 * (elevation(band.min()) + elevation(band.max())) - mesh.z_centers[2]) < 2.5


def test_a_section_line_drawn_past_the_model_shows_nothing_there():
    mesh, chi = _model()
    chi[:, -1, :] = 0.08                                   # a body in the easternmost column
    path_x = np.linspace(mesh.x_centers[0] - 100.0, mesh.x_centers[-1] + 200.0, 200)
    path_y = np.full(200, mesh.y_centers[4])
    section, _, ground = vertical_section(_result(mesh, chi), path_x, path_y)
    beyond = path_x > mesh.x_centers[-1] + 10.0
    inside = (path_x >= mesh.x_centers[-1] - 10.0) & (path_x <= mesh.x_centers[-1] + 10.0)
    assert np.isnan(section[:, beyond]).all() and np.isnan(ground[beyond]).all()
    assert np.nanmax(section[:, inside]) == pytest.approx(0.08)
    assert np.isnan(section[:, path_x < mesh.x_centers[0] - 10.0]).all()

    plane = path_slice_3d(_result(mesh, chi), path_x, path_y)
    values = np.array(plane["value"], dtype=float)
    assert np.isnan(values[:, beyond]).all()


# ------------------------------------------------------------------ Euler, structural index 0

def test_structural_index_zero_returns_solutions_instead_of_discarding_every_window():
    from magcore.euler_deconvolution import run_euler_deconvolution

    # the edge of a broad body 40 m below the grid: a contact, curved (a
    # perfectly straight one leaves the position along strike unsolvable
    # whatever the index)
    cell = 10.0
    easting = cell * np.arange(200)
    northing = 5000.0 + cell * np.arange(200)
    X, Y = np.meshgrid(easting, northing)
    r = np.hypot(X - 1000.0, Y - 6000.0)
    field = 200.0 * np.arctan((r - 500.0) / 40.0)
    solutions = run_euler_deconvolution(field, easting, northing, cell, 32652, structural_index=0.0, window_size_m=100.0,
                                        max_depth_uncertainty_pct=50.0)
    assert len(solutions) > 20                             # every window used to be thrown away: always none
    assert all(np.isfinite(s.depth_m) and s.depth_m > 0 for s in solutions)
    to_xy = Transformer.from_crs("EPSG:4326", "EPSG:32652", always_xy=True)
    xy = np.array([to_xy.transform(s.lon, s.lat) for s in solutions])
    on_edge = np.abs(np.hypot(xy[:, 0] - 1000.0, xy[:, 1] - 6000.0) - 500.0)
    assert np.median(on_edge) < 40.0                       # the solutions sit on the contact
    assert 15.0 < np.median([s.depth_m for s in solutions]) < 90.0

    # the other indices still solve for the background as well
    with_background = run_euler_deconvolution(field + 50000.0, easting, northing, cell, 32652, structural_index=1.0,
                                              window_size_m=100.0, max_depth_uncertainty_pct=50.0)
    assert with_background and all(np.isfinite(s.base_level_nt) for s in with_background)


# ------------------------------------------------------------------ analytic-signal depth

def test_the_analytic_signal_pick_is_given_for_a_thin_sheet_and_for_a_contact():
    # two contacts 30 m down, a kilometre apart (the two sides of a broad body)
    cell = 5.0
    easting = cell * np.arange(400)
    northing = cell * np.arange(60)
    X, _ = np.meshgrid(easting, northing)
    depth = 30.0
    field = 500.0 * (np.arctan((X - 500.0) / depth) - np.arctan((X - 1500.0) / depth))
    result = analytic_signal_depth_estimates(field, easting, northing, cell, 32652, search_radius_cells=40)
    assert result["available"]
    assert result["contact_depth_factor"] == pytest.approx(1 / np.sqrt(3)) == CONTACT_DEPTH_FACTOR
    as_sheet, as_contact = result["depth_stats"]["median"], result["depth_stats_contact"]["median"]
    assert as_contact == pytest.approx(as_sheet / np.sqrt(3))
    assert as_sheet > 1.7 * depth                           # the half-width itself: 52 m and more for a contact at 30 m
    assert abs(as_contact - depth) < 0.35 * depth           # read as the contact it is
    assert all(p["depth_contact_m"] == pytest.approx(p["depth_m"] * CONTACT_DEPTH_FACTOR) for p in result["points"])


# ------------------------------------------------------------------ reference GeoTIFF

def _marker_geotiff(crs: str, centre_lon: float, centre_lat: float, size_m: float = 4000.0, rotation_deg: float = 0.0) -> tuple[bytes, list]:
    """A square picture with a small bright block near each of two corners;
    returns the bytes and the blocks' true [lat, lon]."""
    n = 400
    to_xy = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    to_ll = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    cx, cy = to_xy.transform(centre_lon, centre_lat)
    px = size_m / n
    transform = from_origin(cx - size_m / 2, cy + size_m / 2, px, px)
    if rotation_deg:
        transform = transform * rasterio.Affine.rotation(rotation_deg, pivot=(n / 2, n / 2))
    data = np.full((3, n, n), 40, dtype=np.uint8)
    marks = [(30, 30), (370, 370)]                          # (row, col) block centres
    truth = []
    for r, c in marks:
        data[:, r - 4:r + 5, c - 4:c + 5] = 255
        x, y = transform * (c + 0.5, r + 0.5)
        lon, lat = to_ll.transform(x, y)
        truth.append([lat, lon])
    buf = io.BytesIO()
    with rasterio.open(buf, "w", driver="GTiff", width=n, height=n, count=3, dtype="uint8", crs=crs, transform=transform) as dst:
        dst.write(data)
    return buf.getvalue(), truth


def _drawn_positions(overlay: dict) -> list:
    """Where the bright blocks land on the map: the picture is stretched
    between its bounds along the map's (Web Mercator) axes."""
    image = np.asarray(Image.open(io.BytesIO(base64.b64decode(overlay["image_data_url"].split(",")[1]))).convert("RGBA")).astype(int)
    (south, west), (north, east) = overlay["bounds"]
    to_merc = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    to_ll = Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True)
    x0, y0 = to_merc.transform(west, south)
    x1, y1 = to_merc.transform(east, north)
    h, w, _ = image.shape
    bright = (image[..., 0] > 200) & (image[..., 3] > 0)
    from scipy import ndimage

    labels, n = ndimage.label(bright)
    out = []
    for r, c in ndimage.center_of_mass(bright, labels, range(1, n + 1)):
        lon, lat = to_ll.transform(x0 + (c + 0.5) / w * (x1 - x0), y1 - (r + 0.5) / h * (y1 - y0))
        out.append([lat, lon])
    return out


def _metres(a, b):
    return float(np.hypot((a[0] - b[0]) * 110540.0, (a[1] - b[1]) * 111320.0 * np.cos(np.radians(a[0]))))


@pytest.mark.parametrize("crs,lon,lat,rotation", [
    ("EPSG:32652", 126.05, 34.47, 0.0),      # UTM 52 at GaSaDo: 1.7 degrees of convergence
    ("EPSG:5187", 128.70, 36.57, 0.0),       # the Korean east belt at Andong: nearly none
    ("EPSG:32652", 126.05, 34.47, 20.0),     # a raster stored rotated
])
def test_a_projected_reference_raster_is_drawn_where_it_is(crs, lon, lat, rotation):
    data, truth = _marker_geotiff(crs, lon, lat, rotation_deg=rotation)
    drawn = _drawn_positions(load_geotiff_overlay(io.BytesIO(data), "ref"))
    assert len(drawn) == len(truth)
    for t in truth:
        # 10 m is one pixel of the picture; stretched between the raster's own corners the UTM one was 80 m out
        assert min(_metres(t, d) for d in drawn) < 12.0


def test_the_corners_a_resampled_raster_does_not_reach_are_transparent():
    data, _ = _marker_geotiff("EPSG:32652", 126.05, 34.47, rotation_deg=20.0)
    overlay = load_geotiff_overlay(io.BytesIO(data), "ref")
    alpha = np.asarray(Image.open(io.BytesIO(base64.b64decode(overlay["image_data_url"].split(",")[1]))).convert("RGBA"))[..., 3]
    assert alpha[0, 0] == 0 and alpha[-1, -1] == 0 and alpha[alpha.shape[0] // 2, alpha.shape[1] // 2] == 255


# ------------------------------------------------------------------ polygons with holes

def test_a_polygon_keeps_the_rings_cut_out_of_it():
    geojson = json.dumps({"type": "FeatureCollection", "features": [{
        "type": "Feature", "properties": {"name": "permit"},
        "geometry": {"type": "Polygon", "coordinates": [
            [[126.0, 34.0], [126.1, 34.0], [126.1, 34.1], [126.0, 34.1], [126.0, 34.0]],
            [[126.04, 34.04], [126.06, 34.04], [126.06, 34.06], [126.04, 34.06], [126.04, 34.04]],
        ]}}]})
    layer = load_vector_layer(geojson.encode("utf-8"), "permit.geojson")
    feature = layer["features"][0]
    assert feature["geometry"] == "Polygon" and len(feature["coordinates"]) == 5
    assert feature["holes"] == [[[34.04, 126.04], [34.04, 126.06], [34.06, 126.06], [34.06, 126.04], [34.04, 126.04]]]

    kml = """<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>permit</name>
    <Polygon><outerBoundaryIs><LinearRing><coordinates>126.0,34.0 126.1,34.0 126.1,34.1 126.0,34.1 126.0,34.0</coordinates></LinearRing></outerBoundaryIs>
    <innerBoundaryIs><LinearRing><coordinates>126.04,34.04 126.06,34.04 126.06,34.06 126.04,34.06 126.04,34.04</coordinates></LinearRing></innerBoundaryIs>
    </Polygon></Placemark></Document></kml>"""
    feature = load_vector_layer(kml.encode("utf-8"), "permit.kml")["features"][0]
    assert len(feature["coordinates"]) == 5 and len(feature["holes"]) == 1 and feature["holes"][0][0] == [34.04, 126.04]

    # a polygon without holes is exactly what it was
    plain = json.dumps({"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [[[126.0, 34.0], [126.1, 34.0], [126.1, 34.1], [126.0, 34.0]]]}})
    assert "holes" not in load_vector_layer(plain.encode("utf-8"), "a.geojson")["features"][0]
