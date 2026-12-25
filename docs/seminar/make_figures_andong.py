"""Seminar figures from the Andong 2026-10-28 drone survey, produced by
driving DroneMag Studio's own backend in-process (no server).

Stage 1 (cached in fig/cache/andong_state.pkl): upload -> INTERMAGNET
virtual base -> processing -> grid/transform GeoTIFFs -> Euler ->
confidence layers -> survey design -> report. Run with --fresh (or
SEMINAR_FRESH=1) to delete the cache and reprocess with the current code.
Stage 2 (every run): the figures, from the cached outputs. Figures land
in fig/, numbers in fig/andong_summary.json and
fig/andong_process_summary.json. See fig_common.py for MAGNETIC_ROOT and
the network notes.
"""
from __future__ import annotations

import base64
import io
import json
import math
import pickle
import time
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import requests
from PIL import Image
from rasterio.warp import Resampling, reproject, transform_bounds

from fig_common import CACHE, DPI, FETCH_TILES, FIG, FRESH, SHOW_BOREHOLES, client, code_version, log, project, run_all, setup_matplotlib

plt = setup_matplotlib()

DATA = Path(r"C:\magnetic\AnDong_Mag\20261028")
KMZ = next(Path(r"C:\magnetic\AnDong_Mag").glob("안동시추위치*.kmz"), None)
AIRBORNE = Path(r"C:\magnetic\AnDong_Mag\AnDong_RTP_EPSG5187.tif")
ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
UA = "DroneMag-Studio/1.0 (seminar figures)"
ORIGIN = 20037508.342789244
CELL = 5.0
# The gridding request as sent. Everything not named here is the program's
# default: linear interpolation, along-line smoothing on, automatic
# coverage mask, no regional/trend removal.
GRID = {"value": "anomaly", "cell_size_m": CELL}
KINDS = [("grid", {}), ("rtp", {}), ("as", {}), ("thdr", {}), ("1vd", {}), ("tilt", {}), ("upward_continuation", {"continuation_height_m": 50.0})]
PROCESS = {"filter_cutoff_hz": 1.0, "line_params": {},
           "diurnal_params": {"time_offset_seconds": 0.0, "reference": "mean"},
           "heading_correction": {"enabled": True, "quiet_percentile": 40.0}}
FRAME_COLS = ["point_id", "timestamp", "lat", "lon", "x", "y", "mag_raw", "mag_filtered", "mag_diurnal_corrected", "igrf_total",
              "anomaly", "tmi", "line_id", "exclusion_reason", "source_file_index", "altitude_msl_m"]


# ------------------------------------------------------------ basemap helpers
def tile_xy(lat, lon, z):
    n = 2 ** z
    return (lon + 180.0) / 360.0 * n, (1.0 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2.0 * n


def esri_mosaic(west, south, east, north, z):
    x0, y1 = tile_xy(south, west, z)
    x1, y0 = tile_xy(north, east, z)
    xs, ys = range(int(x0), int(x1) + 1), range(int(y0), int(y1) + 1)
    im = Image.new("RGB", (256 * len(xs), 256 * len(ys)), (40, 40, 40))
    missing = 0
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            tile_path = CACHE / "esri" / f"{z}_{x}_{y}.jpg"
            if tile_path.exists():
                im.paste(Image.open(tile_path).convert("RGB"), (256 * i, 256 * j))
                continue
            if not FETCH_TILES:
                missing += 1
                continue
            for attempt in range(4):
                try:
                    r = requests.get(ESRI.format(z=z, x=x, y=y), headers={"User-Agent": UA}, timeout=40)
                    if r.status_code == 200:
                        tile_path.parent.mkdir(exist_ok=True)
                        tile_path.write_bytes(r.content)
                        im.paste(Image.open(io.BytesIO(r.content)).convert("RGB"), (256 * i, 256 * j))
                        break
                except requests.RequestException:
                    time.sleep(2 + 3 * attempt)
    if missing:
        log(f"basemap: {missing} tiles not in fig/cache/esri (left grey; SEMINAR_FETCH_TILES=1 to fetch)")
    span = 2 * ORIGIN / 2 ** z
    bounds = (-ORIGIN + xs[0] * span, ORIGIN - (ys[-1] + 1) * span, -ORIGIN + (xs[-1] + 1) * span, ORIGIN - ys[0] * span)
    return im, bounds


def merc(lat, lon):
    return lon * ORIGIN / 180.0, math.log(math.tan((90 + lat) * math.pi / 360.0)) * ORIGIN / math.pi


# ------------------------------------------------------------ stage 1: pipeline
def _slim(d: dict) -> dict:
    """A response without its picture (data URLs are megabytes)."""
    return {k: v for k, v in d.items() if not (isinstance(v, str) and v.startswith("data:")) and k != "color_stops"}


def _key_numbers(p: dict) -> dict:
    nq, sl, tr = p.get("noise_qc") or {}, p.get("statistical_leveling") or {}, p.get("transit") or {}
    return {"n_lines": p.get("n_lines"), "n_kept": p.get("n_kept"),
            "noise_rms_4th_diff_nt": nq.get("overall_rms_4th_diff_nt"), "n_lines_flagged": nq.get("n_lines_flagged"),
            "roughness_before_nt": sl.get("roughness_before_nt"), "roughness_after_nt": sl.get("roughness_after_nt"),
            "transit_runs_removed": tr.get("n_removed"), "transit_length_removed_m": tr.get("length_removed_m")}


def run_pipeline() -> dict:
    c = client()
    files = sorted(DATA.glob("*.csv"))
    uploads = [("files", (f.name, f.read_bytes(), "text/csv")) for f in files]

    def process(pid, **extra):
        r = c.post(f"/api/projects/{pid}/process", json={**PROCESS, **extra})
        assert r.status_code == 200, r.text[:500]
        return r.json()

    pid = c.post("/api/projects").json()["project_id"]
    log("uploading", len(files), "files")
    r = c.post(f"/api/projects/{pid}/upload/drone", files=uploads)
    assert r.status_code == 200, r.text
    drone = r.json()
    log("INTERMAGNET nearest fetch")
    r = c.post(f"/api/projects/{pid}/base/intermagnet/nearest/fetch", json={"n_stations": 4, "max_distance_km": 2000.0})
    assert r.status_code == 200, r.text
    near = r.json()
    base_csv = c.get(f"/api/projects/{pid}/base/intermagnet/nearest/csv").content
    assert c.post(f"/api/projects/{pid}/base/intermagnet/nearest/apply").status_code == 200

    log("comparison run: transit exclusion off")
    no_transit = _key_numbers(process(pid, line_params={"remove_transit": False}))
    log("comparison run: statistical levelling off")
    no_level = _key_numbers(process(pid, statistical_leveling={"enabled": False}))
    grid_nolevel = c.post(f"/api/projects/{pid}/grid/geotiff", json=GRID).content

    log("processing")
    proc = process(pid)
    P = project(pid)
    frame = P.processed[FRAME_COLS].copy()
    frame["excluded"] = ~P._active_mask().to_numpy()
    grid_info = _slim(c.post(f"/api/projects/{pid}/grid", json=GRID).json())
    grids = {}
    for kind, extra in KINDS:
        log("grid", kind)
        if kind == "grid":
            r = c.post(f"/api/projects/{pid}/grid/geotiff", json=GRID)
        else:
            r = c.post(f"/api/projects/{pid}/transform/geotiff", json={"transform": kind, **GRID, **extra})
        assert r.status_code == 200, (kind, r.text[:300])
        grids[kind] = r.content
    log("euler")
    r = c.post(f"/api/projects/{pid}/euler-deconvolution", json={"cell_size_m": CELL, "structural_index": 1.0, "window_size_m": 100.0})
    euler = r.json() if r.status_code == 200 else None

    log("confidence layers")
    conf = {"grid": c.post(f"/api/projects/{pid}/grid/confidence", json={"cell_size_m": CELL, "method": "linear"}).json()}
    for kind in ("rtp", "1vd", "as"):
        conf[kind] = c.post(f"/api/projects/{pid}/transform/confidence", json={"transform": kind, **GRID}).json()

    log("survey design")
    lr = proc.get("line_resolution") or {}
    dist = float(lr.get("source_distance_m") or 38.0)
    design = c.post("/api/survey-design/recommend", json={"target_depth_m": 0.0, "flight_height_m": dist, "product": "first_derivative"}).json()
    plan = c.post("/api/survey-design/plan", json={"polygon": proc["display_boundary_polygon"], "line_spacing_m": round(design["line_spacing_m"]), "azimuth_deg": 0.0}).json()  # north-south, as flown

    log("report, QC certificate, Geosoft XYZ")
    report_pdf = c.get(f"/api/projects/{pid}/report/pdf").content
    sizes = {fmt: len(c.get(f"/api/projects/{pid}/report/{fmt}").content) for fmt in ("docx", "html")}
    qc = c.post(f"/api/projects/{pid}/qc-certificate", json={}).json()
    xyz_head = c.get(f"/api/projects/{pid}/points/geosoft-xyz").text[:900]

    # the same survey with Cheongyang alone as the base (the choice now recommended for surveys in Korea)
    cyg = None
    try:
        pid2 = c.post("/api/projects").json()["project_id"]
        assert c.post(f"/api/projects/{pid2}/upload/drone", files=uploads).status_code == 200
        r = c.post(f"/api/projects/{pid2}/base/observatory-files/fetch", json={})
        assert r.status_code == 200, r.text[:300]
        cyg = {"source": r.json().get("source"), "numbers": _key_numbers(process(pid2)),
               "csv": c.get(f"/api/projects/{pid2}/base/observatory-files/csv").content}
        log("Cheongyang-only comparison run done")
    except Exception as exc:  # noqa: BLE001 - the comparison is optional
        log("Cheongyang-only comparison skipped:", repr(exc))

    return {"drone": drone, "near": near, "base_csv": base_csv, "proc": proc, "frame": frame, "grids": grids, "grid_info": grid_info,
            "grid_nolevel": grid_nolevel, "no_transit": no_transit, "no_level": no_level, "euler": euler, "conf": conf,
            "design": design, "plan": plan, "report_pdf": report_pdf, "report_sizes": sizes, "qc": qc, "xyz_head": xyz_head,
            "cyg": cyg, "n_files": len(files), "code_version": code_version(), "run_at": time.strftime("%Y-%m-%d %H:%M")}


state_file = CACHE / "andong_state.pkl"
if FRESH and state_file.exists():
    state_file.unlink()
    log("cache deleted (--fresh)")
if state_file.exists():
    state = pickle.loads(state_file.read_bytes())
    log("using cached pipeline outputs from", state.get("run_at"), "- code", state.get("code_version"))
else:
    state = run_pipeline()
    state_file.write_bytes(pickle.dumps(state))
    log("pipeline outputs cached")

drone, near, proc, euler = state["drone"], state["near"], state["proc"], state["euler"]
base = pd.read_csv(io.BytesIO(state["base_csv"]))
pts = state["frame"]
kept = pts[~pts["excluded"]]
(FIG / "andong_process_summary.json").write_text(json.dumps(proc, ensure_ascii=False, indent=1, default=str), encoding="utf-8")

summary = {
    "code_version": state["code_version"], "run_at": state["run_at"], "n_files": state["n_files"],
    "process_request": PROCESS,
    "grid_request": GRID,
    "grid_settings": {"cell_size_m": CELL, "method": "linear (기본값)", "along_line_smooth": True, "max_distance_m": "자동", "regional_removal": "none"},
    "grid_notes": {k: v for k, v in state["grid_info"].items() if "warn" in k.lower() or "note" in k.lower() or "advice" in k.lower()},
    "drone": {k: v for k, v in drone.items() if not isinstance(v, (list, dict))},
    "intermagnet": {"stations": [{k: s.get(k) for k in ("iaga_code", "station_name", "distance_km", "bearing_deg")} for s in near["stations"]],
                    "n_points": near["n_points"], "time_range": near["time_range"], "dropped": near.get("dropped_stations")},
    "process": {k: proc.get(k) for k in ("n_points", "n_lines", "n_kept", "n_excluded_auto", "line_spacing_m", "utm_epsg", "dominant_azimuth_deg",
                                         "inclination_deg", "declination_deg", "despike", "heading_correction", "statistical_leveling", "diurnal",
                                         "anomaly_stats", "tmi_stats", "line_resolution", "striping")},
    "transit": {k: v for k, v in (proc.get("transit") or {}).items() if k != "runs"},
    "exclusion_reasons": {str(k): int(v) for k, v in pts["exclusion_reason"].fillna("측선 자료").value_counts().items()},
    "noise_qc": {k: v for k, v in (proc.get("noise_qc") or {}).items() if not isinstance(v, list)},
    "compare_transit_exclusion_off": state["no_transit"],
    "compare_statistical_leveling_off": state["no_level"],
    "confidence": {k: {kk: v.get(kk) for kk in ("low_fraction", "base_low_fraction", "cell_size_m", "stats")} for k, v in state["conf"].items()},
    "survey_design": state["design"],
    "flight_plan": {k: v for k, v in state["plan"].items() if k != "layer"},
    "report": {"pdf_bytes": len(state["report_pdf"]), **{f"{k}_bytes": v for k, v in state["report_sizes"].items()}},
    "qc_certificate": state["qc"],
    "geosoft_xyz_head": state["xyz_head"].splitlines()[:6],
}
if state.get("cyg"):
    summary["cheongyang_only"] = {"source": {k: v for k, v in (state["cyg"]["source"] or {}).items() if k != "days"}, **state["cyg"]["numbers"]}


def _open(data):
    with rasterio.open(io.BytesIO(data)) as src:
        arr = src.read(1).astype(float)
        if src.nodata is not None:
            arr[arr == src.nodata] = np.nan
        return arr, src.bounds, src.crs


grids = {k: _open(v) for k, v in state["grids"].items()}
for k, (arr, b, crs) in grids.items():
    summary.setdefault("grids", {})[k] = {"shape": list(arr.shape), "crs": str(crs), "min": float(np.nanmin(arr)), "max": float(np.nanmax(arr))}

# ------------------------------------------------------------ stage 2: figures
anom, b, crs = grids["grid"]
x0, x1, y0, y1 = b.left, b.right, b.bottom, b.top
ext_km = (0, (x1 - x0) / 1000, 0, (y1 - y0) / 1000)
GRID_LABEL = f"셀 {CELL:g} m, 선형 보간"


def panel(ax, arr, title, unit, cmap="RdBu_r", sym=True, contour=False, lim=None):
    v = arr[np.isfinite(arr)]
    lo, hi = np.percentile(v, [1, 99])
    if sym:
        m = max(abs(lo), abs(hi))
        lo, hi = -m, m
    if lim is not None:
        lo, hi = lim
    im = ax.imshow(arr, extent=ext_km, origin="upper", cmap=cmap, vmin=lo, vmax=hi, interpolation="nearest")
    if contour:
        ax.contour(np.linspace(ext_km[0], ext_km[1], arr.shape[1]), np.linspace(ext_km[3], ext_km[2], arr.shape[0]), arr, levels=12, colors="k", linewidths=0.3, alpha=0.6)
    ax.set_title(title, fontsize=11)
    ax.set_xlabel("동 (km)")
    ax.set_ylabel("북 (km)")
    ax.set_aspect("equal")
    cb = plt.colorbar(im, ax=ax, fraction=0.046, pad=0.03)
    cb.set_label(unit, fontsize=9)
    cb.ax.tick_params(labelsize=8)
    return lo, hi


def fig_anomaly():
    fig, ax = plt.subplots(figsize=(6.5, 5.6))
    panel(ax, anom, f"총자기장 이상 (일변화·IGRF·레벨링 후, {GRID_LABEL})", "nT", contour=True)
    fig.tight_layout()
    fig.savefig(FIG / "andong_anomaly.png", dpi=DPI)
    plt.close(fig)


def fig_derivatives():
    spec = [("rtp", "극자화 변환 (RTP)", "nT", "RdBu_r", True), ("as", "해석신호 (AS)", "nT/m", "magma", False),
            ("thdr", "총수평미분 (THDR)", "nT/m", "magma", False), ("1vd", "1차 수직미분", "nT/m", "RdBu_r", True),
            ("tilt", "틸트각", "°", "RdBu_r", True), ("upward_continuation", "상향연속 50 m", "nT", "RdBu_r", True)]
    fig, axes = plt.subplots(2, 3, figsize=(15, 9.2))
    for ax, (k, t, u, cm, sym) in zip(axes.ravel(), spec):
        panel(ax, grids[k][0], t, u, cm, sym)
    fig.tight_layout()
    fig.savefig(FIG / "andong_derivatives.png", dpi=DPI)
    plt.close(fig)


def fig_structure():
    """The case-study view of the derived grids: where the sources' edges are."""
    rtp, tilt, thdr = grids["rtp"][0], grids["tilt"][0], grids["thdr"][0]
    xs = np.linspace(ext_km[0], ext_km[1], rtp.shape[1])
    ys = np.linspace(ext_km[3], ext_km[2], rtp.shape[0])
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.6))
    panel(axes[0], rtp, "RTP 위에 틸트각 0° 등치선 (이상원의 가장자리)", "nT")
    axes[0].contour(xs, ys, tilt, levels=[0.0], colors="k", linewidths=0.8)
    panel(axes[1], thdr, "총수평미분의 능선 = 자화 경계", "nT/m", "magma", False)
    fig.tight_layout()
    fig.savefig(FIG / "andong_structure.png", dpi=DPI)
    plt.close(fig)


def fig_lines():
    """Survey lines coloured by the raw sensor reading (mag_raw: before any correction)."""
    lat, lon, val = kept["lat"].to_numpy(), kept["lon"].to_numpy(), kept["mag_raw"].to_numpy()
    alat, alon = pts["lat"].to_numpy(), pts["lon"].to_numpy()
    pad = 0.004
    base_img, mb = esri_mosaic(alon.min() - pad, alat.min() - pad, alon.max() + pad, alat.max() + pad, 16)
    fig, ax = plt.subplots(figsize=(7.5, 6.5))
    ax.imshow(base_img, extent=(mb[0], mb[2], mb[1], mb[3]))
    mx, my = zip(*[merc(a, o) for a, o in zip(lat[::5], lon[::5])])
    sc = ax.scatter(mx, my, c=val[::5], s=1.2, cmap="RdBu_r", vmin=np.percentile(val, 2), vmax=np.percentile(val, 98))
    xmin, ymin = merc(alat.min() - pad, alon.min() - pad)
    xmax, ymax = merc(alat.max() + pad, alon.max() + pad)
    ax.set_xlim(xmin, xmax); ax.set_ylim(ymin, ymax); ax.set_xticks([]); ax.set_yticks([])
    cb = plt.colorbar(sc, ax=ax, fraction=0.046, pad=0.02)
    cb.set_label("원시 총자기장 (nT)")
    ax.set_title(f"측선 {proc['n_lines']}개와 원시 총자기장 — {state['n_files']}개 비행, 측선 자료 {len(kept):,}점", fontsize=11)
    fig.tight_layout()
    fig.savefig(FIG / "andong_lines.png", dpi=DPI)
    plt.close(fig)


def _series(df):
    tcol = next((c for c in df.columns if any(k in c.lower() for k in ("time", "date", "utc", "timestamp"))), df.columns[0])
    vcols = [c for c in df.columns if c != tcol and pd.api.types.is_numeric_dtype(df[c])]
    ycol = next((c for c in vcols if any(k in c.lower() for k in ("estimate", "combined", "total", "tmi", "base", "value", "mag"))), vcols[0])
    return pd.to_datetime(df[tcol], errors="coerce"), df[ycol].to_numpy(float)


def fig_base():
    t, v = _series(base)
    fig, ax = plt.subplots(figsize=(10, 3.4))
    ax.plot(t, v - np.nanmedian(v), lw=1.0, color="#1f4e79", label="주변 4관측소 합성 (이 사례에 쓴 것)")
    if state.get("cyg"):
        t2, v2 = _series(pd.read_csv(io.BytesIO(state["cyg"]["csv"])))
        ax.plot(t2, v2 - np.nanmedian(v2), lw=0.8, color="#c0392b", alpha=0.85, label="청양 단독")
        both = pd.DataFrame({"a": pd.Series(v - np.nanmedian(v), index=t)}).join(pd.Series(v2 - np.nanmedian(v2), index=t2, name="b"), how="inner")
        ft = pd.to_datetime(kept["timestamp"])
        day = both[(both.index >= ft.min()) & (both.index <= ft.max())]
        d = (day["a"] - day["b"]).dropna()
        summary.setdefault("cheongyang_only", {})["base_difference_during_survey_nt"] = {"rms": float(np.sqrt(np.mean((d - d.mean()) ** 2))), "max_abs": float(np.abs(d - d.mean()).max())}
    for day_, g in pd.to_datetime(kept["timestamp"]).groupby(pd.to_datetime(kept["timestamp"]).dt.date):
        ax.axvspan(g.min(), g.max(), color="#e39b2f", alpha=0.18, lw=0)
    ax.set_ylabel("일변화 (nT, 중앙값 기준)")
    ax.set_xlabel("시각 (UTC) — 노란 띠: 비행 시간")
    codes = ", ".join(s["iaga_code"] for s in near["stations"])
    ax.set_title(f"안동 탐사 이틀의 기준국 시계열 — 합성에 쓴 관측소: {codes}", fontsize=11)
    ax.legend(fontsize=9, loc="lower left")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "andong_base.png", dpi=DPI)
    plt.close(fig)


def _holes():
    if not SHOW_BOREHOLES or KMZ is None:
        return []
    from magcore.vector_layer import load_vector_layer

    return load_vector_layer(KMZ.read_bytes(), KMZ.name)["features"]


def fig_anomaly_on_imagery():
    with rasterio.open(io.BytesIO(state["grids"]["grid"])) as src:
        west, south, east, north = transform_bounds(src.crs, "EPSG:4326", *src.bounds)
        bimg, mb2 = esri_mosaic(west - 0.003, south - 0.003, east + 0.003, north + 0.003, 16)
        w, h = bimg.size
        dst_tr = rasterio.transform.from_bounds(*mb2, w, h)
        out = np.full((h, w), np.nan, dtype="float32")
        reproject(rasterio.band(src, 1), out, dst_transform=dst_tr, dst_crs="EPSG:3857", resampling=Resampling.bilinear, dst_nodata=np.nan)
        if src.nodata is not None:
            out[out == src.nodata] = np.nan
    fig, ax = plt.subplots(figsize=(7.5, 6.5))
    ax.imshow(bimg, extent=(mb2[0], mb2[2], mb2[1], mb2[3]))
    v = out[np.isfinite(out)]
    m = max(abs(np.percentile(v, 1)), abs(np.percentile(v, 99)))
    im = ax.imshow(out, extent=(mb2[0], mb2[2], mb2[1], mb2[3]), cmap="RdBu_r", vmin=-m, vmax=m, alpha=0.65)
    for f in _holes():
        la, lo = f["coordinates"][0]
        hx, hy = merc(la, lo)
        ax.plot(hx, hy, marker="o", ms=9, mfc="yellow", mec="k")
    ax.set_xticks([]); ax.set_yticks([])
    cb = plt.colorbar(im, ax=ax, fraction=0.046, pad=0.02)
    cb.set_label("자기이상 (nT)")
    ax.set_title("자기이상 격자를 위성영상 위에 겹친 모습", fontsize=11)
    fig.tight_layout()
    fig.savefig(FIG / "andong_anomaly_on_imagery.png", dpi=DPI)
    plt.close(fig)


def fig_airborne_vs_drone():
    with rasterio.open(io.BytesIO(state["grids"]["rtp"])) as src:
        rw, rs, re_, rn = transform_bounds(src.crs, "EPSG:4326", *src.bounds)
        padd = 0.006
        win_w, win_s, win_e, win_n = rw - padd, rs - padd, re_ + padd, rn + padd
        mw, ms = merc(win_s, win_w)
        me, mn = merc(win_n, win_e)
        W = 900
        H = int(900 * (mn - ms) / (me - mw))
        dst_tr = rasterio.transform.from_bounds(mw, ms, me, mn, W, H)
        out2 = np.full((H, W), np.nan, dtype="float32")
        reproject(rasterio.band(src, 1), out2, dst_transform=dst_tr, dst_crs="EPSG:3857", resampling=Resampling.bilinear, dst_nodata=np.nan)
        if src.nodata is not None:
            out2[out2 == src.nodata] = np.nan
    with rasterio.open(AIRBORNE) as src:
        air = np.zeros((4, H, W), dtype="uint8")
        for bnd in range(4):
            reproject(rasterio.band(src, bnd + 1), air[bnd], dst_transform=dst_tr, dst_crs="EPSG:3857", resampling=Resampling.bilinear)
    bimg3, mb3 = esri_mosaic(win_w, win_s, win_e, win_n, 15)
    fig, axes = plt.subplots(1, 2, figsize=(13, 6))
    axes[0].imshow(bimg3, extent=(mb3[0], mb3[2], mb3[1], mb3[3]))
    axes[0].imshow(np.moveaxis(air, 0, -1), extent=(mw, me, ms, mn))
    axes[0].set_title("기존 항공 자력탐사 RTP 도면 (지오레퍼런싱한 그림)", fontsize=11)
    axes[1].imshow(bimg3, extent=(mb3[0], mb3[2], mb3[1], mb3[3]))
    v = out2[np.isfinite(out2)]
    m = max(abs(np.percentile(v, 1)), abs(np.percentile(v, 99)))
    im = axes[1].imshow(out2, extent=(mw, me, ms, mn), cmap="RdBu_r", vmin=-m, vmax=m, alpha=0.8)
    axes[1].set_title(f"드론 자력탐사 RTP (DroneMag Studio, {GRID_LABEL})", fontsize=11)
    for ax in axes:
        ax.set_xlim(mw, me); ax.set_ylim(ms, mn); ax.set_xticks([]); ax.set_yticks([])
        for f in _holes():
            la, lo = f["coordinates"][0]
            hx, hy = merc(la, lo)
            ax.plot(hx, hy, marker="o", ms=7, mfc="yellow", mec="k")
    cb = plt.colorbar(im, ax=axes[1], fraction=0.046, pad=0.02)
    cb.set_label("RTP (nT)")
    fig.tight_layout()
    fig.savefig(FIG / "andong_airborne_vs_drone.png", dpi=DPI)
    plt.close(fig)


def _euler_frame():
    sol = pd.DataFrame(euler["solutions"])
    from pyproj import Transformer

    tr = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    sx, sy = tr.transform(sol["lon"].to_numpy(), sol["lat"].to_numpy())
    sol["ex"], sol["ey"] = (sx - x0) / 1000, (sy - y0) / 1000
    return sol


def fig_euler():
    if not euler or not isinstance(euler.get("solutions"), list) or not euler["solutions"]:
        log("no euler solutions")
        return
    sol = _euler_frame()
    fig, ax = plt.subplots(figsize=(6.5, 5.6))
    v = anom[np.isfinite(anom)]; m = max(abs(np.percentile(v, 1)), abs(np.percentile(v, 99)))
    ax.imshow(anom, extent=ext_km, origin="upper", cmap="Greys", vmin=-m, vmax=m, interpolation="nearest", alpha=0.6)
    ax.set_title(f"오일러 디컨볼루션 해 (SI=1, 창 100 m, 셀 {CELL:g} m) — 바탕: 자기이상(회색)", fontsize=10.5)
    ax.set_xlabel("동 (km)"); ax.set_ylabel("북 (km)"); ax.set_aspect("equal")
    order = np.argsort(sol["depth_m"].to_numpy())[::-1]
    sc = ax.scatter(sol["ex"].to_numpy()[order], sol["ey"].to_numpy()[order], c=sol["depth_m"].to_numpy()[order], cmap="viridis", s=9, alpha=0.85, linewidth=0)
    cb = plt.colorbar(sc, ax=ax, fraction=0.046, pad=0.03)
    cb.set_label("심도 (m)")
    fig.tight_layout()
    fig.savefig(FIG / "andong_euler.png", dpi=DPI)
    plt.close(fig)
    summary["euler"] = {"cell_size_m": CELL, "structural_index": 1.0, "window_size_m": 100.0, "n_solutions": int(len(sol)),
                        "n_outside_boundary": int(euler.get("n_outside_boundary", 0)),
                        "depth_median_m": float(sol["depth_m"].median()), "depth_stats": euler.get("depth_stats"),
                        "n_low_confidence": euler.get("n_low_confidence"), "low_confidence_threshold": euler.get("low_confidence_threshold"),
                        "altitude_warning": euler.get("altitude_warning")}


def _along(g):
    return np.r_[0, np.cumsum(np.hypot(np.diff(g["x"]), np.diff(g["y"])))]


def fig_profile():
    """One line, the raw sensor reading against the processed anomaly, both about
    their own median so they share an axis; and what processing changed."""
    lid = kept.groupby("line_id").size().idxmax()
    g = kept[kept["line_id"] == lid].sort_values("timestamp")
    d = _along(g)
    raw = g["mag_raw"].to_numpy() - np.nanmedian(g["mag_raw"])
    out = g["anomaly"].to_numpy() - np.nanmedian(g["anomaly"])
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 4.6), sharex=True, gridspec_kw={"height_ratios": [3, 2]})
    a1.plot(d, raw, color="#888", lw=1.6, label="원시 총자기장 (mag_raw)")
    a1.plot(d, out, color="#b42318", lw=0.9, label="처리 후 자기이상 (스파이크·필터·일변화·IGRF·레벨링)")
    a1.set_ylabel("nT (각자의 중앙값 기준)"); a1.legend(fontsize=9); a1.grid(alpha=0.3)
    a1.set_title(f"측선 {lid} ({len(g):,}점): 원시값과 처리 후 값", fontsize=11)
    a2.plot(d, out - raw, color="#1f4e79", lw=0.9)
    a2.set_ylabel("처리로 바뀐 양 (nT)"); a2.set_xlabel("측선 거리 (m)"); a2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "andong_profile.png", dpi=DPI)
    plt.close(fig)
    ch = out - raw
    summary["profile"] = {"line_id": int(lid), "n_points": int(len(g)), "change_p2p_nt": float(np.nanmax(ch) - np.nanmin(ch)), "change_std_nt": float(np.nanstd(ch))}


def fig_noise_qc():
    nq = proc["noise_qc"]
    lines = pd.DataFrame(nq["lines"])
    med = float(lines["rms_4th_diff_nt"].median())
    fig, ax = plt.subplots(figsize=(10, 3.8))
    colors = np.where(lines["flagged"], "#c0392b", "#1f4e79")
    ax.bar(lines["line_id"], lines["rms_4th_diff_nt"], color=colors, width=0.8)
    ax.set_yscale("log")
    ax.axhline(med, color="#2e8b57", lw=1.2, ls="-", label=f"이 탐사의 중앙값 {med:.4f} nT")
    ax.axhline(3 * med, color="#c0392b", lw=1.2, ls="--", label=f"표시 기준 = 중앙값의 3배 ({3 * med:.4f} nT)")
    ax.axhline(nq["reference_threshold_4th_diff_nt"], color="#7f8c8d", lw=1.0, ls=":", label=f"참고값 {nq['reference_threshold_4th_diff_nt']:.1f} nT (10 Hz 기준, 판정에는 안 씀)")
    ax.set_xlabel("측선 번호"); ax.set_ylabel("정규화 4차 차분 RMS (nT)")
    ax.set_title(f"측선별 잡음 — 표시된 측선 {nq['n_lines_flagged']}개(빨강), 전체 RMS {nq['overall_rms_4th_diff_nt']:.3f} nT", fontsize=11)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _p: f"{v:g}"))
    ax.legend(fontsize=8.5, loc="center right"); ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(FIG / "andong_noise_qc.png", dpi=DPI)
    plt.close(fig)
    summary["noise_qc"]["median_line_rms_4th_diff_nt"] = med


def fig_transit():
    """What line detection kept and what it set aside, by reason."""
    X, Y = (pts["x"] - x0) / 1000, (pts["y"] - y0) / 1000
    r = pts["exclusion_reason"].fillna("")
    fig, ax = plt.subplots(figsize=(7.2, 6.4))
    groups = [("이착륙·선회·짧은 조각 (제외)", r.isin(["takeoff_ramp", "landing_ramp", "off_azimuth_turn", "turn_buffer", "short_line", "takeoff_landing_or_low_speed", "overlap_duplicate"]), "#b8bec6", 0.6),
              ("측선 자료", r == "", "#1f4e79", 0.5),
              ("이동 구간 (자동 제외)", r == "transit", "#c0392b", 7.0)]
    for label, mask, color, size in groups:
        ax.scatter(X[mask][::2], Y[mask][::2], s=size, color=color, linewidth=0, label=label, rasterized=True)
    tr = proc.get("transit") or {}
    ax.set_title(f"이동 구간 자동 제외 — {tr.get('n_removed')}개 구간, {tr.get('length_removed_m', 0) / 1000:.2f} km", fontsize=11)
    ax.set_xlabel("동 (km)"); ax.set_ylabel("북 (km)"); ax.set_aspect("equal")
    leg = ax.legend(fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, frameon=False)
    for h in leg.legend_handles:
        h.set_sizes([30])
    fig.tight_layout()
    fig.savefig(FIG / "andong_transit.png", dpi=DPI)
    plt.close(fig)


def fig_leveling():
    before = _open(state["grid_nolevel"])[0]
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.9))
    lim = panel(axes[0], before, "통계 레벨링 전", "nT")
    panel(axes[1], anom, "통계 레벨링 후", "nT", lim=lim)
    if before.shape == anom.shape:
        panel(axes[2], anom - before, "차이 (후 - 전): 측선별로 옮긴 양", "nT")
    sl = proc["statistical_leveling"]
    fig.suptitle(f"안동: 이웃 측선 간 거칠기 {sl['roughness_before_nt']:.1f} → {sl['roughness_after_nt']:.1f} nT (추세창 {sl['trend_window_lines']}측선)", fontsize=12)
    fig.tight_layout()
    fig.savefig(FIG / "andong_leveling.png", dpi=DPI)
    plt.close(fig)


def _data_url_image(d):
    return Image.open(io.BytesIO(base64.b64decode(d["image_data_url"].split(",", 1)[1]))).convert("RGBA")


def fig_confidence():
    """The program's own confidence pictures (0 red - 1 green) for the grid and
    two derived grids, and the Euler solutions coloured by the same score."""
    conf = state["conf"]
    fig, axes = plt.subplots(1, 4, figsize=(17, 4.6))
    for ax, (k, title) in zip(axes[:3], [("grid", "자기이상 격자"), ("rtp", "RTP"), ("as", "해석신호")]):
        ax.imshow(_data_url_image(conf[k]))
        ax.set_title(f"{title}: 0.5 미만 셀 {100 * conf[k]['low_fraction']:.1f} %", fontsize=11)
        ax.set_xticks([]); ax.set_yticks([])
    ax = axes[3]
    sol = _euler_frame()
    v = anom[np.isfinite(anom)]; m = max(abs(np.percentile(v, 1)), abs(np.percentile(v, 99)))
    ax.imshow(anom, extent=ext_km, origin="upper", cmap="Greys", vmin=-m, vmax=m, alpha=0.5)
    sc = ax.scatter(sol["ex"], sol["ey"], c=sol["confidence"], cmap="RdYlGn", vmin=0, vmax=1, s=7, linewidth=0)
    ax.set_title(f"오일러 해 {len(sol):,}개 중 0.5 미만 {euler.get('n_low_confidence')}개", fontsize=11)
    ax.set_xticks([]); ax.set_yticks([]); ax.set_aspect("equal")
    cb = plt.colorbar(sc, ax=axes, fraction=0.012, pad=0.01)
    cb.set_label("자료 뒷받침 (0 보간 – 1 측점)")
    fig.savefig(FIG / "andong_confidence.png", dpi=DPI, bbox_inches="tight")
    plt.close(fig)


def fig_design():
    d, plan = state["design"], state["plan"]
    lr = proc.get("line_resolution") or {}
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13.5, 5.2), gridspec_kw={"width_ratios": [1, 1.25]})
    names = ["자기장 지도", "1차 미분\n(구배·해석신호·틸트)", "2차 미분"]
    vals = [d["spacing_by_product"][k] for k in ("field", "first_derivative", "second_derivative")]
    bars = a1.bar(names, vals, color=["#1f4e79", "#2e8b57", "#e39b2f"], width=0.6)
    for bar, v in zip(bars, vals):
        a1.text(bar.get_x() + bar.get_width() / 2, v + 2, f"{v:.0f} m", ha="center", fontsize=12, weight="bold")
    if lr.get("line_spacing_m"):
        a1.axhline(lr["line_spacing_m"], color="#c0392b", ls="--", lw=1.4)
        a1.text(2.3, lr["line_spacing_m"] + 2, f"실제 비행 간격 {lr['line_spacing_m']:.0f} m", color="#c0392b", ha="right", fontsize=10)
    a1.set_ylabel("권장 측선 간격 (m)")
    a1.set_ylim(0, max(vals + [lr.get("line_spacing_m") or 0]) * 1.2)
    a1.set_title(f"필요한 산출물 → 권장 간격 (센서–이상원 거리 {d['source_distance_m']:.0f} m, 접힘 허용 5 %)", fontsize=11)
    a1.grid(alpha=0.3, axis="y")
    styles = {"survey": ("#1f4e79", 0.6, "측선"), "tie": ("#c0392b", 1.4, "타이라인"), "repeat": ("#e39b2f", 2.6, "재비행 측선")}
    seen = set()
    for f in plan["layer"]["features"]:
        co = np.asarray(f["coordinates"], dtype=float)
        if co.ndim != 2 or len(co) < 2:
            continue
        props = f.get("properties") or {}
        kind = str(props.get("kind") or props.get("type") or f.get("name") or "")
        key = "tie" if "tie" in kind.lower() or "타이" in kind else "repeat" if "repeat" in kind.lower() or "재비행" in kind else "survey"
        if f.get("geometry", "").lower().startswith("polygon"):
            a2.plot(co[:, 1], co[:, 0], color="k", lw=1.0)
            continue
        color, lw, label = styles[key]
        a2.plot(co[:, 1], co[:, 0], color=color, lw=lw, label=None if key in seen else label)
        seen.add(key)
    a2.set_aspect(1 / math.cos(math.radians(float(np.mean(pts["lat"])))))
    a2.set_xticks([]); a2.set_yticks([])
    L = plan["length_m"]
    a2.set_title(f"비행 계획 (KML로 저장): 측선 {plan['n_survey_lines']}개·타이라인 {plan['n_tie_lines']}개·재비행 1개, 총 {L['total'] / 1000:.0f} km, {plan['n_sorties']}회 비행", fontsize=10.5)
    a2.legend(fontsize=9, loc="lower right")
    fig.tight_layout()
    fig.savefig(FIG / "andong_design.png", dpi=DPI)
    plt.close(fig)


def fig_report_pages():
    """Pages of the PDF report exactly as the program wrote it."""
    import fitz

    doc = fitz.open(stream=state["report_pdf"], filetype="pdf")
    pages = [Image.open(io.BytesIO(p.get_pixmap(dpi=70).tobytes("png"))).convert("RGB") for p in doc]
    summary["report"]["pdf_pages"] = len(pages)
    pages = [p.crop((0, 0, p.size[0], int(p.size[1] * 0.6))) for p in pages[:8]]   # the lower part of each page is blank
    cols = 4
    rows = math.ceil(len(pages) / cols)
    w, h = pages[0].size
    gap = 14
    sheet = Image.new("RGB", (cols * w + (cols + 1) * gap, rows * h + (rows + 1) * gap), (225, 229, 235))
    for i, p in enumerate(pages):
        sheet.paste(p.resize((w, h)), (gap + (i % cols) * (w + gap), gap + (i // cols) * (h + gap)))
    sheet.save(FIG / "andong_report_pages.png")


failed = run_all((fig_anomaly, fig_derivatives, fig_structure, fig_lines, fig_base, fig_anomaly_on_imagery, fig_airborne_vs_drone, fig_euler,
                  fig_profile, fig_noise_qc, fig_transit, fig_leveling, fig_confidence, fig_design, fig_report_pages))
summary["figures_failed"] = failed
summary["boreholes_drawn"] = bool(SHOW_BOREHOLES)
(FIG / "andong_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
log("done:", sorted(p.name for p in FIG.glob("andong_*.png")), "failed:", failed)
