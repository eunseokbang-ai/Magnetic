"""Seminar figures from the Gasado 2026-11 drone survey (41 flights).

Maps of the case study are drawn from the delivered GeoTIFFs in
C:\\magnetic\\GaSaDo\\product (anomaly, RTP, AS, 1VD at 10 m). Everything
else comes from running DroneMag Studio's backend in-process on the
flight files with the Cheongyang (CYG) observatory folder as the base:

  raw files          -> heading offset before compensation
  compensated files  -> the processing of record (lines, transit runs,
                        levelling), sensor-height correction against the
                        0.5 m DSM, 3-D inversion on the 5 m DTM

Stage 1 is cached in fig/cache/gasado_state.pkl; --fresh (or
SEMINAR_FRESH=1) reprocesses. No network is used. No borehole or sample
locations are drawn. Numbers go to fig/gasado_summary.json.
"""
from __future__ import annotations

import io
import json
import pickle
import time
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

from fig_common import CACHE, DPI, FIG, FRESH, client, code_version, log, project, run_all, setup_matplotlib

plt = setup_matplotlib()

G = Path(r"C:\magnetic\GaSaDo")
PRODUCT = G / "product"
CELL = 10.0
GRID = {"value": "anomaly", "cell_size_m": CELL}
FRAME_COLS = ["point_id", "timestamp", "lat", "lon", "x", "y", "mag_raw", "anomaly", "line_id", "exclusion_reason", "source_file_index"]
# 매뉴얼 3.7.2절의 표 (가사도, 기준국 QC 없이, 통계 레벨링 전 인접 측선 거칠기, nT)
MANUAL_BASE_TABLE = [("기준국 없음", 2.53), ("청양 단독\n(222 km)", 1.80), ("청양+가노야\n위도 비례 혼합", 1.80), ("가노야 단독\n(564 km)", 1.93),
                     ("가노야+가키오카\n+메만베쓰", 1.92), ("앱의 주변\n관측소 합성", 2.10)]


def _acq(f):
    return int(f.name.split("ACQU")[1].split("-")[0])


def _key_numbers(p: dict) -> dict:
    nq, sl, tr, hc = p.get("noise_qc") or {}, p.get("statistical_leveling") or {}, p.get("transit") or {}, p.get("heading_correction") or {}
    return {"n_points": p.get("n_points"), "n_lines": p.get("n_lines"), "n_kept": p.get("n_kept"), "line_spacing_m": p.get("line_spacing_m"),
            "heading_offset_nt": hc.get("offset_nt"), "heading_offset_spread_nt": hc.get("offset_spread_nt"), "heading_applied": hc.get("applied"),
            "roughness_before_nt": sl.get("roughness_before_nt"), "roughness_after_nt": sl.get("roughness_after_nt"),
            "leveling_max_shift_nt": sl.get("max_shift_nt"),
            "noise_rms_4th_diff_nt": nq.get("overall_rms_4th_diff_nt"), "n_lines_flagged": nq.get("n_lines_flagged"),
            "transit_runs_removed": tr.get("n_removed"), "transit_length_removed_m": tr.get("length_removed_m")}


def run_pipeline() -> dict:
    c = client()
    cyg_files = [("files", (f.name, f.read_bytes(), "application/octet-stream")) for f in sorted((G / "base_CYG").glob("*.min"))]

    def new_project(files, base=True):
        pid = c.post("/api/projects").json()["project_id"]
        r = c.post(f"/api/projects/{pid}/upload/drone", files=[("files", (f.name, f.read_bytes(), "text/csv")) for f in files])
        assert r.status_code == 200, r.text[:400]
        up = r.json()
        cyg = None
        if base:
            r = c.post(f"/api/projects/{pid}/base/observatory-files/upload", files=cyg_files)
            assert r.status_code == 200, r.text[:400]
            cyg = r.json()
        return pid, up, cyg

    def process(pid, **params):
        r = c.post(f"/api/projects/{pid}/process", json=params)
        assert r.status_code == 200, r.text[:500]
        return r.json()

    def grid(pid):
        r = c.post(f"/api/projects/{pid}/grid/geotiff", json=GRID)
        assert r.status_code == 200, r.text[:300]
        return r.content

    raw_files = sorted(G.glob("SRVY0-ACQU*-10Hz.csv"), key=_acq)
    comp_files = sorted((G / "compensated").glob("*.csv"), key=_acq)

    log("raw files (before heading compensation), no line levelling")
    pid, up_raw, _ = new_project(raw_files)
    raw_default = _key_numbers(process(pid))          # with levelling: gives the roughness before it
    raw = _key_numbers(process(pid, statistical_leveling={"enabled": False}))
    grid_raw = grid(pid)

    log("compensated files, no base at all")
    pid0, _, _ = new_project(comp_files, base=False)
    no_base = _key_numbers(process(pid0, diurnal_params={"mode": "assume_constant"}))

    log("compensated files + Cheongyang folder")
    pid, up, cyg = new_project(comp_files)
    no_transit = _key_numbers(process(pid, line_params={"remove_transit": False}))
    process(pid, statistical_leveling={"enabled": False})
    grid_nolevel = grid(pid)
    proc = process(pid)
    P = project(pid)
    frame = P.processed[FRAME_COLS].copy()
    frame["excluded"] = ~P._active_mask().to_numpy()
    grid_final = grid(pid)

    log("sensor height against the 0.5 m DSM")
    with open(next((G / "dsm").glob("*.tif")), "rb") as fh:
        r = c.post(f"/api/projects/{pid}/sensor-height/apply", data={"mode": "apply"}, files={"file": ("dsm.tif", fh, "image/tiff")})
    assert r.status_code == 200, r.text[:500]
    sensor_height = r.json()["sensor_height"]
    status = c.get(f"/api/projects/{pid}/sensor-height").json()
    df = project(pid).processed
    heights = pd.DataFrame({"timestamp": df["timestamp"], "gps_msl_m": df["altitude_gps_msl_m"], "corrected_msl_m": df["altitude_msl_m"],
                            "sigma_m": df["altitude_sigma_m"], "flight": df["source_file_index"]}).iloc[::20].reset_index(drop=True)

    log("3-D inversion on the 5 m DTM")
    dtm = next((G / "dtm").glob("*.tif"))
    assert c.post(f"/api/projects/{pid}/upload/dem", files={"file": (dtm.name, dtm.read_bytes(), "image/tiff")}).status_code == 200
    t0 = time.time()
    r = c.post(f"/api/projects/{pid}/inversion", json={"dem_geoid_offset_m": float(status.get("geoid_separation_m") or 0.0), "assumed_noise_nt": 5.0})
    assert r.status_code == 200, r.text[:500]
    inversion = r.json()
    inversion["seconds"] = round(time.time() - t0, 1)
    inv_npz = c.get(f"/api/projects/{pid}/inversion/export").content

    return {"upload": up, "upload_raw": up_raw, "cyg": cyg, "proc": proc, "frame": frame, "raw": raw, "raw_default": raw_default, "no_base": no_base,
            "no_transit": no_transit, "grid_raw": grid_raw, "grid_nolevel": grid_nolevel, "grid_final": grid_final,
            "sensor_height": sensor_height, "sensor_status": {k: v for k, v in status.items() if k in ("checks", "geoid_separation_m")},
            "heights": heights, "inversion": inversion, "inv_npz": inv_npz,
            "n_files": len(comp_files), "code_version": code_version(), "run_at": time.strftime("%Y-%m-%d %H:%M")}


state_file = CACHE / "gasado_state.pkl"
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

proc, pts = state["proc"], state["frame"]
kept = pts[~pts["excluded"]]
inv = state["inversion"]
times = pd.to_datetime(pts["timestamp"])
summary = {
    "code_version": state["code_version"], "run_at": state["run_at"], "n_files": state["n_files"],
    "input": "GaSaDo/compensated/*.csv (헤딩 효과 보상한 41개 비행 파일) + GaSaDo/base_CYG/*.min (청양 1분값 4일)",
    "upload": {k: v for k, v in state["upload"].items() if not isinstance(v, dict)},
    "flight_dates": sorted({str(d) for d in times.dt.date.unique()}),
    "process": {**_key_numbers(proc), **{k: proc.get(k) for k in ("utm_epsg", "inclination_deg", "declination_deg", "diurnal", "despike", "line_resolution", "anomaly_stats")}},
    "transit": {k: v for k, v in (proc.get("transit") or {}).items() if k != "runs"},
    "exclusion_reasons": {str(k): int(v) for k, v in pts["exclusion_reason"].fillna("측선 자료").value_counts().items()},
    "compare_raw_files_no_leveling": state["raw"], "compare_raw_files_default": state["raw_default"],
    "compare_no_base": state["no_base"], "compare_transit_exclusion_off": state["no_transit"],
    "cheongyang": state["cyg"]["source"], "cheongyang_flight_coverage": state["cyg"].get("flight_coverage"),
    "sensor_height": state["sensor_height"], "geoid_separation_m": state["sensor_status"].get("geoid_separation_m"),
    "inversion": {k: v for k, v in inv.items() if k not in ("layer_thickness_m", "layer_elevations_m", "depth_resolution")},
    "manual_base_table_nt": {k.replace("\n", " "): v for k, v in MANUAL_BASE_TABLE},
}


def _open(src):
    with (rasterio.open(io.BytesIO(src)) if isinstance(src, bytes) else rasterio.open(src)) as s:
        arr = s.read(1).astype(float)
        if s.nodata is not None and np.isfinite(s.nodata):
            arr[arr == s.nodata] = np.nan
        return arr, s.bounds


product = {k: _open(PRODUCT / f"{k}_10m.tif") for k in ("anomaly", "rtp", "as", "1vd")}
anom, b = product["anomaly"]
x0, y0 = b.left, b.bottom
ext_km = (0, (b.right - b.left) / 1000, 0, (b.top - b.bottom) / 1000)
final, fb = _open(state["grid_final"])
if final.shape == anom.shape:
    d = final - anom
    m = np.isfinite(d)
    summary["product_vs_this_run"] = {"note": "납품 격자(product/anomaly_10m.tif)와 이 스크립트가 같은 설정(10 m, 선형)으로 만든 격자의 차",
                                      "rms_nt": float(np.sqrt(np.mean(d[m] ** 2))), "max_abs_nt": float(np.abs(d[m]).max()),
                                      "product_range_nt": [float(np.nanmin(anom)), float(np.nanmax(anom))]}


def panel(ax, arr, title, unit, cmap="RdBu_r", sym=True, lim=None, extent=None, contour=False):
    extent = extent or ext_km
    v = arr[np.isfinite(arr)]
    lo, hi = np.percentile(v, [1, 99])
    if sym:
        m_ = max(abs(lo), abs(hi))
        lo, hi = -m_, m_
    if lim is not None:
        lo, hi = lim
    im = ax.imshow(arr, extent=extent, origin="upper", cmap=cmap, vmin=lo, vmax=hi, interpolation="nearest")
    if contour:
        ax.contour(np.linspace(extent[0], extent[1], arr.shape[1]), np.linspace(extent[3], extent[2], arr.shape[0]), arr, levels=12, colors="k", linewidths=0.3, alpha=0.6)
    ax.set_title(title, fontsize=11)
    ax.set_xlabel("동 (km)"); ax.set_ylabel("북 (km)"); ax.set_aspect("equal")
    cb = plt.colorbar(im, ax=ax, fraction=0.046, pad=0.03)
    cb.set_label(unit, fontsize=9)
    cb.ax.tick_params(labelsize=8)
    return lo, hi


SPEC = {"anomaly": ("총자기장 이상", "nT", "RdBu_r", True), "rtp": ("극자화 변환 (RTP)", "nT", "RdBu_r", True),
        "as": ("해석신호 (AS)", "nT/m", "magma", False), "1vd": ("1차 수직미분", "nT/m", "RdBu_r", True)}


def _maps(keys, name, figsize):
    fig, axes = plt.subplots(1, len(keys), figsize=figsize, squeeze=False)
    for ax, k in zip(axes[0], keys):
        t, u, cm, sym = SPEC[k]
        panel(ax, product[k][0], f"{t} — 납품 격자 10 m", u, cm, sym, contour=(k == "anomaly"))
    fig.tight_layout()
    fig.savefig(FIG / name, dpi=DPI)
    plt.close(fig)


def fig_maps():
    _maps(["anomaly"], "gasado_anomaly.png", (6.2, 6.6))
    _maps(["anomaly", "rtp"], "gasado_anomaly_rtp.png", (12.4, 6.6))
    _maps(["as", "1vd"], "gasado_as_1vd.png", (12.4, 6.6))


def fig_lines():
    X, Y = (pts["x"] - x0) / 1000, (pts["y"] - y0) / 1000
    r = pts["exclusion_reason"].fillna("")
    fig, ax = plt.subplots(figsize=(6.4, 7.2))
    other = (r != "") & (r != "transit")
    ax.scatter(X[other][::3], Y[other][::3], s=0.5, color="#b8bec6", linewidth=0, label="이착륙·선회·겹침 (제외)", rasterized=True)
    k = r == ""
    v = pts.loc[k, "anomaly"].to_numpy()
    m_ = max(abs(np.percentile(v, 1)), abs(np.percentile(v, 99)))
    sc = ax.scatter(X[k][::3], Y[k][::3], c=v[::3], s=0.6, cmap="RdBu_r", vmin=-m_, vmax=m_, linewidth=0, rasterized=True)
    t = r == "transit"
    ax.scatter(X[t], Y[t], s=3.0, color="#111111", linewidth=0, label="이동 구간 (자동 제외)", rasterized=True)
    tr = proc.get("transit") or {}
    ax.set_title(f"가사도: 측선 {proc['n_lines']}개 (색: 자기이상), 이동 구간 {tr.get('n_removed')}개 {tr.get('length_removed_m', 0) / 1000:.1f} km 제외", fontsize=10.5)
    ax.set_xlabel("동 (km)"); ax.set_ylabel("북 (km)"); ax.set_aspect("equal")
    cb = plt.colorbar(sc, ax=ax, fraction=0.04, pad=0.02)
    cb.set_label("자기이상 (nT)")
    leg = ax.legend(fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=2, frameon=False)
    for h in leg.legend_handles:
        h.set_sizes([30])
    fig.tight_layout()
    fig.savefig(FIG / "gasado_lines.png", dpi=DPI)
    plt.close(fig)


def _read_iaga(path):
    rows = []
    for line in path.read_text(encoding="latin-1").splitlines():
        if line[:2] == "20" and len(line.split()) >= 7:
            p = line.split()
            rows.append((f"{p[0]} {p[1]}", float(p[3]), float(p[4]), float(p[5]), float(p[6])))
    df = pd.DataFrame(rows, columns=["t", "x", "y", "z", "f"])
    df["t"] = pd.to_datetime(df["t"])
    df = df.replace([99999.0, 99999.9, 88888.0], np.nan)
    df["f_xyz"] = np.sqrt(df["x"] ** 2 + df["y"] ** 2 + df["z"] ** 2)
    return df


def fig_cyg_fxyz():
    """Scalar F against the total field from X, Y, Z, day by day (the files' own columns)."""
    days = {p.name[3:11]: _read_iaga(p) for p in sorted((G / "base_CYG").glob("*.min"))}
    fig, axes = plt.subplots(2, 1, figsize=(10.5, 5.6), gridspec_kw={"height_ratios": [1.15, 1]})
    d11 = days["20261111"]
    hours = (d11["t"] - d11["t"].iloc[0]).dt.total_seconds() / 3600
    off = np.nanmedian(d11["f"] - d11["f_xyz"])
    axes[0].plot(hours, d11["f"] - np.nanmedian(d11["f_xyz"]) - off, color="#c0392b", lw=1.0, label="스칼라 F (파일의 F 열)")
    axes[0].plot(hours, d11["f_xyz"] - np.nanmedian(d11["f_xyz"]), color="#1f4e79", lw=1.0, label="X·Y·Z로 계산한 총자력")
    day = times.dt.date == pd.Timestamp("2026-11-11").date()
    first = True
    for _f, g in times[day].groupby(pts.loc[day, "source_file_index"]):
        h0, h1 = [(t_ - d11["t"].iloc[0]).total_seconds() / 3600 for t_ in (g.min(), g.max())]
        axes[0].axvspan(h0, h1, color="#e39b2f", alpha=0.22, lw=0, label="비행 시간" if first else None)
        first = False
    axes[0].set_title("2026-11-11 청양(CYG): 스칼라 F만 02–08 UTC에 흔들린다", fontsize=11)
    axes[0].set_ylabel("nT (중앙값 기준)"); axes[0].legend(fontsize=9, ncol=3, loc="lower right"); axes[0].grid(alpha=0.3); axes[0].set_xlim(0, 24)
    colors = {"20261103": "#7f8c8d", "20261110": "#2e8b57", "20261111": "#c0392b", "20261112": "#1f4e79"}
    stats = {}
    for day, df in days.items():
        diff = df["f"] - df["f_xyz"]
        dev = (diff - np.nanmedian(diff)).to_numpy()
        p95 = float(np.nanpercentile(np.abs(dev), 95))
        stats[day] = {"p95_abs_deviation_nt": p95, "max_abs_deviation_nt": float(np.nanmax(np.abs(dev)))}
        hrs = (df["t"] - df["t"].iloc[0]).dt.total_seconds() / 3600
        axes[1].plot(hrs, dev, color=colors.get(day, "k"), lw=1.3 if day == "20261111" else 0.8, label=f"{day[4:6]}-{day[6:]}: 95 % {p95:.2f} nT")
    axes[1].axhline(1.0, color="k", ls=":", lw=0.8); axes[1].axhline(-1.0, color="k", ls=":", lw=0.8)
    axes[1].set_title("F - F(XYZ), 그날 중앙값 기준 — 95번째 백분위가 1 nT를 넘는 날은 X·Y·Z 값을 쓴다", fontsize=11)
    axes[1].set_xlabel("시각 (UTC, 시)"); axes[1].set_ylabel("nT"); axes[1].legend(fontsize=9, ncol=4, loc="lower left"); axes[1].grid(alpha=0.3); axes[1].set_xlim(0, 24)
    fig.tight_layout()
    fig.savefig(FIG / "gasado_cyg_fxyz.png", dpi=DPI)
    plt.close(fig)
    summary["cheongyang_f_vs_xyz"] = stats


def fig_base_compare():
    names, vals = zip(*MANUAL_BASE_TABLE)
    fig, ax = plt.subplots(figsize=(10.5, 4.2))
    colors = ["#7f8c8d", "#c0392b", "#e39b2f", "#1f4e79", "#1f4e79", "#1f4e79"]
    bars = ax.bar(names, vals, color=colors, width=0.62)
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.03, f"{v:.2f}", ha="center", fontsize=12, weight="bold")
    ax.set_ylim(0, 2.9)
    ax.set_ylabel("인접 측선 간 거칠기 (nT)\n통계 레벨링 전")
    ax.set_title("가사도: 같은 자료에 기준국만 바꿔 처리한 결과 (낮을수록 좋음)", fontsize=11)
    ax.grid(alpha=0.3, axis="y"); ax.tick_params(axis="x", labelsize=9.5)
    fig.tight_layout()
    fig.savefig(FIG / "gasado_base_compare.png", dpi=DPI)
    plt.close(fig)
    summary["base_table_check_this_run"] = {"기준국 없음": state["no_base"]["roughness_before_nt"], "청양 단독": proc["statistical_leveling"]["roughness_before_nt"]}


def fig_heading():
    a, _ = _open(state["grid_raw"])
    c_, _ = _open(state["grid_nolevel"])
    r, cmp_ = state["raw"], _key_numbers(proc)
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 6.9))
    lim = panel(axes[0], a, f"보상 전: 헤딩 오프셋 {r['heading_offset_nt']:.1f} nT (구역별 산포 {r['heading_offset_spread_nt']:.1f} nT)", "nT")
    panel(axes[1], c_, f"헤딩 효과 보상 후: 오프셋 {cmp_['heading_offset_nt']:.1f} nT", "nT", lim=lim)
    fig.suptitle("가사도 자기이상 격자(10 m), 측선 간 레벨링은 둘 다 하지 않음", fontsize=12)
    fig.tight_layout()
    fig.savefig(FIG / "gasado_heading.png", dpi=DPI)
    plt.close(fig)
    summary["heading"] = {"raw_offset_nt": r["heading_offset_nt"], "raw_offset_spread_nt": r["heading_offset_spread_nt"],
                          "raw_roughness_before_leveling_nt": state["raw_default"]["roughness_before_nt"],
                          "compensated_offset_nt": cmp_["heading_offset_nt"], "compensated_roughness_before_leveling_nt": cmp_["roughness_before_nt"]}


def fig_sensor_height():
    checks = pd.DataFrame(state["sensor_status"]["checks"])
    sh = state["sensor_height"]
    h = state["heights"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13.5, 4.6), gridspec_kw={"width_ratios": [1.9, 1]})
    used = checks[checks["used"]].sort_values("time_s").reset_index(drop=True)
    a1.axhline(0, color="k", lw=0.6)
    a1.axhline(sh["model"]["mean_m"], color="#c0392b", ls="--", lw=1.2, label=f"평균 편향 +{sh['model']['mean_m']:.1f} m")
    for kind, marker, label in (("takeoff", "^", "이륙 전"), ("landing", "v", "착륙 후")):
        k = used[used["kind"] == kind]
        a1.scatter(k.index, k["error_m"], marker=marker, s=34, color="#1f4e79" if kind == "takeoff" else "#e39b2f", label=f"{label} 지상 검사", zorder=3)
    for _f, g in used.groupby("flight"):
        if len(g) == 2:
            a1.plot(g.index, g["error_m"], color="#7f8c8d", lw=0.8, zorder=2)
    a1.set_xlabel("지상 검사 (시간순, 선으로 이은 둘이 한 비행)"); a1.set_ylabel("GPS 고도 - 지면 표고 (m)")
    a1.set_title(f"센서가 땅에 놓인 순간의 GPS 고도 오차 — 검사 {sh['n_checks_used']}개, {sh['n_flights']}개 비행", fontsize=11)
    a1.legend(fontsize=9, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.14), frameon=False); a1.grid(alpha=0.3)
    v = sh["validation"][0]
    v5 = sh["validation"][1]
    labels = ["보정 안 함", "평균만 뺌", "이 보정\n(가까운 검사 포함)", "이 보정\n(5분 이상 떨어진\n검사만)"]
    vals = [v["rms_uncorrected_m"], v["rms_mean_only_m"], v["rms_kriged_m"], v5["rms_kriged_m"]]
    bars = a2.bar(labels, vals, color=["#7f8c8d", "#e39b2f", "#2e8b57", "#2e8b57"], width=0.62)
    for bar, val in zip(bars, vals):
        a2.text(bar.get_x() + bar.get_width() / 2, val + 0.25, f"{val:.1f} m", ha="center", fontsize=11, weight="bold")
    a2.set_ylim(0, max(vals) * 1.2); a2.set_ylabel("검사 하나를 빼고 예측한 오차 (rms, m)")
    a2.set_title("남는 오차", fontsize=11); a2.grid(alpha=0.3, axis="y"); a2.tick_params(axis="x", labelsize=8.5)
    fig.tight_layout()
    fig.savefig(FIG / "gasado_sensor_height.png", dpi=DPI)
    plt.close(fig)
    summary["sensor_height_sigma_on_samples_m"] = {"median": float(np.nanmedian(h["sigma_m"])), "correction_median_m": float(np.nanmedian(h["gps_msl_m"] - h["corrected_msl_m"]))}


def fig_gap_rule():
    """The same block gridded three ways: all lines, one line missing, three
    adjacent lines missing (the program's own gridder, automatic mask)."""
    from magcore.gridding import grid_points

    spacing = float(proc["line_spacing_m"])
    cent = kept.groupby("line_id")[["x", "y"]].median().sort_values("x")
    mid = len(cent) // 2
    ids = list(cent.index)
    cx, cy = cent["x"].iloc[mid], cent["y"].iloc[mid]
    half, cut = 450.0, 250.0          # the lines are cut over 2 x cut metres, so the hole is enclosed by data
    win = kept[(kept["x"].between(cx - half - 200, cx + half + 200)) & (kept["y"].between(cy - half - 200, cy + half + 200))]
    cases = [("측선을 모두 쓴 격자", []), (f"측선 1개가 {2 * cut:.0f} m 빠짐 (틈 {2 * spacing:.0f} m): 메운다", ids[mid:mid + 1]),
             (f"측선 3개가 {2 * cut:.0f} m 빠짐 (틈 {4 * spacing:.0f} m): 가운데를 비운다", ids[mid - 1:mid + 2])]
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.2))
    lim, out = None, {}
    for ax, (title, drop) in zip(axes, cases):
        w = win[~(win["line_id"].isin(drop) & ((win["y"] - cy).abs() < cut))]
        res = grid_points(w["x"].to_numpy(), w["y"].to_numpy(), w["anomaly"].to_numpy(), CELL, method="linear",
                          line_id=w["line_id"].to_numpy(), along_line_smooth_wavelength_m=spacing, typical_line_spacing_m=spacing)
        e, n, z = np.asarray(res.easting), np.asarray(res.northing), np.asarray(res.values)
        if n[0] < n[-1]:
            z, n = z[::-1], n[::-1]
        ex = ((e[0] - cx) / 1000, (e[-1] - cx) / 1000, (n[-1] - cy) / 1000, (n[0] - cy) / 1000)
        v = z[np.isfinite(z)]
        if lim is None:
            m_ = max(abs(np.percentile(v, 2)), abs(np.percentile(v, 98)))
            lim = (-m_, m_)
        ax.set_facecolor("#d9dee5")
        im = ax.imshow(z, extent=ex, origin="upper", cmap="RdBu_r", vmin=lim[0], vmax=lim[1], interpolation="nearest")
        ax.scatter((w["x"] - cx)[::4] / 1000, (w["y"] - cy)[::4] / 1000, s=0.15, color="k", linewidth=0, alpha=0.5, rasterized=True)
        ax.set_xlim(-half / 1000, half / 1000); ax.set_ylim(-half / 1000, half / 1000)
        ax.set_title(title, fontsize=10); ax.set_xlabel("동 (km)"); ax.set_aspect("equal")
        gx, gy = np.meshgrid((e - cx), (n - cy))
        hole = (np.abs(gx) < 2 * spacing) & (np.abs(gy) < cut)
        blank = hole & ~np.isfinite(z)
        width = float(blank.sum(axis=1).max() * CELL) if blank.any() else 0.0
        out[title] = {"blank_cells": int(blank.sum()), "blank_width_m": width}
    axes[0].set_ylabel("북 (km)")
    cb = plt.colorbar(im, ax=axes, fraction=0.015, pad=0.01)
    cb.set_label("자기이상 (nT) — 회색: 비운 곳, 검은 점: 측점")
    fig.savefig(FIG / "gasado_gap_rule.png", dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    summary["gap_rule"] = {"line_spacing_m": spacing, "rule": "측선 간격의 2.4배보다 넓은 공백은 가운데부터 비움", **out}


def fig_inversion():
    z = np.load(io.BytesIO(state["inv_npz"]), allow_pickle=True)
    obs = np.asarray(z["obs_values"], dtype=float)
    support = np.asarray(z["data_support"]).astype(bool)
    e, n = np.asarray(z["obs_easting"], dtype=float), np.asarray(z["obs_northing"], dtype=float)
    pred = np.full(obs.shape, np.nan)
    finite = np.isfinite(obs)
    if int(finite.sum()) == len(z["predicted_nt"]):
        pred[finite] = np.asarray(z["predicted_nt"], dtype=float)
        obs_used = np.full(obs.shape, np.nan)
        obs_used[finite] = np.asarray(z["observed_nt"], dtype=float)
    else:
        raise RuntimeError("observation grid and predicted vector do not line up")
    sus = np.asarray(z["susceptibility"], dtype=float)
    active = np.asarray(z["active"]).astype(bool)
    sus = np.where(active, sus, np.nan)
    zc = np.asarray(z["z_centers"], dtype=float)
    flip = n[0] < n[-1]

    def img(a):
        return a[::-1] if flip else a

    half = float(z["obs_cell_size_m"]) / 2
    ex = ((e[0] - half - x0) / 1000, (e[-1] + half - x0) / 1000, (n.min() - half - y0) / 1000, (n.max() + half - y0) / 1000)
    # the layer holding the most model under the data, and the east-west section through the strongest column
    under = np.where(support[..., None], sus, np.nan)
    thick = np.asarray(z["layer_thickness_m"], dtype=float)
    layer = int(np.nanargmax(np.nansum(np.nansum(under, axis=0), axis=0) * thick))
    col_sum = np.nansum(under * thick, axis=2)
    iy, ix = np.unravel_index(int(np.nanargmax(col_sum)), col_sum.shape)
    depth_to = np.cumsum(thick) - thick / 2
    res = pred - obs_used
    fig, axes = plt.subplots(1, 4, figsize=(18, 5.4))
    lim = panel(axes[0], img(obs_used), "관측 (수준 제거 후)", "nT", extent=ex)
    panel(axes[1], img(pred), "모델이 계산한 값", "nT", extent=ex, lim=lim)
    rr = float(np.sqrt(np.nanmean(res ** 2)))
    panel(axes[2], img(res), f"잔차 (rms {rr:.1f} nT)", "nT", extent=ex, lim=(-lim[1] / 4, lim[1] / 4))
    wsum = np.nansum(np.where(np.isfinite(under), thick, 0.0), axis=2)
    sl = img(np.where(wsum > 0, np.nansum(under * thick, axis=2) / np.where(wsum > 0, wsum, 1), np.nan))
    axes[3].set_facecolor("#d9dee5")
    vmax = float(np.nanpercentile(sl[np.isfinite(sl)], 99.5))
    im = axes[3].imshow(sl, extent=ex, origin="upper", cmap="viridis", vmin=0, vmax=vmax, interpolation="nearest")
    axes[3].set_title("모델 자화율의 심도 평균 — 자료 아래만 표시", fontsize=11)
    axes[3].set_xlabel("동 (km)"); axes[3].set_ylabel("북 (km)"); axes[3].set_aspect("equal")
    cb = plt.colorbar(im, ax=axes[3], fraction=0.046, pad=0.03)
    cb.set_label("자화율 (SI)", fontsize=9)
    for s_ in (inv.get("remanence_check") or {}).get("sources", []):
        if s_.get("verdict") == "remanent":
            from pyproj import Transformer

            sx, sy = Transformer.from_crs("EPSG:4326", f"EPSG:{int(z['utm_epsg'])}", always_xy=True).transform(s_["lon"], s_["lat"])
            for ax in (axes[0], axes[3]):
                ax.plot((sx - x0) / 1000, (sy - y0) / 1000, marker="o", ms=13, mfc="none", mec="#c0392b", mew=2.0)
    fig.tight_layout()
    fig.savefig(FIG / "gasado_inversion.png", dpi=DPI)
    plt.close(fig)
    summary["inversion_figure"] = {"layer_index": layer, "layer_depth_m": float(depth_to[layer]), "residual_rms_nt": rr,
                                   "z_centers_m": [float(v) for v in zc[:3]], "note": "빨간 원: 잔류자화 확인이 지목한 이상"}


failed = run_all((fig_maps, fig_lines, fig_cyg_fxyz, fig_base_compare, fig_heading, fig_sensor_height, fig_gap_rule, fig_inversion))
summary["figures_failed"] = failed
(FIG / "gasado_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
log("done:", sorted(p.name for p in FIG.glob("gasado_*.png")), "failed:", failed)
