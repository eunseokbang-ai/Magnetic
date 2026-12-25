# -*- coding: utf-8 -*-
"""받아 둔 탐사 자료(data_fetch.py)를 영상용 그림 재료로 바꾼다. → D:\\dronemag_promo_work\\assets

한 장의 캔버스(가사도 격자 범위 + 사방 700 m, UTM 52N, 0.42 px/m)에 모든 것을 맞춘다.
  base.png            드론 DSM 음영기복(바다는 남색)
  g_<이름>.png        격자를 색으로 칠한 것(자료 밖은 투명). 음영을 입혀 입체로 보이게 한다
  points.npz          측점의 캔버스 좌표 · 시간 순서 · 측선 · 제외 여부 · 색
  euler.npz           오일러 해의 좌표와 깊이
  inv.npz             역산 자화율(층별)
  base_series.npz     청양 관측소 1분값과 비행 시간대
  profile.npz         측선 하나의 센서 고도와 지면 표고
"""
import glob
import json
import os

import numpy as np
import pandas as pd
import rasterio
from matplotlib import colormaps
from PIL import Image
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from scipy.ndimage import gaussian_filter, zoom

D = r"D:\dronemag_promo_work\data"
A = r"D:\dronemag_promo_work\assets"
os.makedirs(A, exist_ok=True)
PAD, PXM = 700.0, 0.42
with rasterio.open(os.path.join(D, "grid_anomaly.tif")) as d:
    GB = d.bounds
    GSHAPE = d.shape
X0, Y1 = GB.left - PAD, GB.top + PAD
W = int(round((GB.right - GB.left + 2 * PAD) * PXM))
H = int(round((GB.top - GB.bottom + 2 * PAD) * PXM))
json.dump(dict(x0=X0, y1=Y1, pxm=PXM, w=W, h=H, grid=[GB.left, GB.bottom, GB.right, GB.top]), open(os.path.join(A, "canvas.json"), "w"))
px = lambda x: (np.asarray(x) - X0) * PXM
py = lambda y: (Y1 - np.asarray(y)) * PXM


def shade(z, cell, az=315.0, alt=45.0, zf=1.0):
    gy, gx = np.gradient(z * zf, cell)
    slope = np.pi / 2 - np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    a, b = np.radians(360 - az + 90), np.radians(alt)
    return np.clip(np.sin(b) * np.sin(slope) + np.cos(b) * np.cos(slope) * np.cos(a - aspect), 0, 1)


# --- 바탕: 드론 DSM 음영기복 -------------------------------------------------
tr = from_origin(X0, Y1, 1 / PXM, 1 / PXM)
with rasterio.open(r"C:\magnetic\GaSaDo\dsm\dsm(0.5m).tif") as src:
    with WarpedVRT(src, crs="EPSG:32652", transform=tr, width=W, height=H, resampling=Resampling.average, nodata=-32767) as v:
        z = v.read(1).astype("float32")
land = z > -1000
land &= z > 0.6                                             # 바다(표고 0 근처)는 뺀다
zf = np.where(land, z, 0.0)
hs = shade(gaussian_filter(zf, 1.0), 1 / PXM, zf=2.2)
soft = gaussian_filter(land.astype("float32"), 1.2)
sea = np.array([14, 26, 44], "float32")
rel = np.clip((zf - 0) / 170.0, 0, 1)[..., None]
tint = np.array([58, 70, 66], "float32") * (1 - rel) + np.array([120, 118, 100], "float32") * rel
rgb = tint * (0.45 + 0.95 * hs[..., None])
coast = np.clip(gaussian_filter(land.astype("float32"), 9) * 1.4, 0, 1)[..., None]     # 섬 둘레의 옅은 빛
base = (sea + np.array([10, 22, 30], "float32") * coast) * (1 - soft[..., None]) + rgb * soft[..., None]
Image.fromarray(np.clip(base, 0, 255).astype("uint8")).save(os.path.join(A, "base.png"))
np.save(os.path.join(A, "land.npy"), land)
print("base", W, H, "land", round(float(land.mean()), 3), flush=True)

# --- 격자 ---------------------------------------------------------------------
gx0, gy0 = int(round(px(GB.left))), int(round(py(GB.top)))
gw, gh = int(round((GB.right - GB.left) * PXM)), int(round((GB.top - GB.bottom) * PXM))
SPEC = {  # 이름: (파일, 색, 대칭, 백분위, 음영 세기)
    "anomaly": ("grid_anomaly.tif", "RdYlBu_r", False, (1.5, 98.5), 1.0),
    "before": ("grid_anomaly_before.tif", "RdYlBu_r", False, None, 1.0),
    "rtp": ("grid_rtp.tif", "RdYlBu_r", False, (1.5, 98.5), 1.0),
    "as": ("grid_as.tif", "magma", False, (2, 99), 0.7),
    "1vd": ("grid_1vd.tif", "RdBu_r", True, (2, 98), 0.8),
    "tilt": ("grid_tilt.tif", "PuOr_r", True, (1, 99), 0.5),
    "up300": ("grid_upward_continuation.tif", "RdYlBu_r", False, None, 1.0),
    "after_n": ("grid_anomaly.tif", "RdYlBu_r", False, "narrow", 1.0),      # 조용한 구역의 줄무늬가 보이도록 좁힌 색 눈금
    "before_n": ("grid_anomaly_before.tif", "RdYlBu_r", False, "narrow", 1.0),
}
rng = {}
for name, (f, cm, sym, pct, k) in SPEC.items():
    with rasterio.open(os.path.join(D, f)) as d:
        a = d.read(1).astype("float64")
    ok = np.isfinite(a)
    if pct == "narrow":
        if "after_n" in rng:
            lo, hi = rng["after_n"]
        else:
            md = np.median(a[ok]); lo, hi = md - 45.0, md + 45.0
    elif pct is None:
        lo, hi = rng["anomaly"]                              # 같은 색 눈금으로 견준다
    else:
        lo, hi = np.percentile(a[ok], pct)
        if sym:
            hi = max(abs(lo), abs(hi)); lo = -hi
    rng[name] = (float(lo), float(hi))
    fill = np.where(ok, a, np.nanmedian(a[ok]))
    for _ in range(6):                                      # 가장자리 값이 확대할 때 번지지 않게 안쪽 값을 밖으로 편다
        sm = gaussian_filter(np.where(ok, fill, 0), 1.5) / np.maximum(gaussian_filter(ok.astype(float), 1.5), 1e-6)
        fill = np.where(ok, fill, sm)
    zy, zx = gh / a.shape[0], gw / a.shape[1]
    big = zoom(fill, (zy, zx), order=3)[:gh, :gw]
    m = zoom(ok.astype("float32"), (zy, zx), order=1)[:gh, :gw]
    t = np.clip((big - lo) / (hi - lo), 0, 1)
    if name in ("as",):
        t = t ** 0.6
    col = colormaps[cm](t)[..., :3]
    span = hi - lo
    hsg = shade(gaussian_filter(big, 1.2) / span * 260.0, 1 / PXM)
    col = col * (0.62 + 0.55 * k * hsg[..., None] + 0.38 * (1 - k))
    al = np.clip((m - 0.5) * 6 + 0.5, 0, 1)
    out = np.zeros((H, W, 4), "uint8")
    out[gy0:gy0 + gh, gx0:gx0 + gw, :3] = np.clip(col * 255, 0, 255).astype("uint8")
    out[gy0:gy0 + gh, gx0:gx0 + gw, 3] = (al * 255).astype("uint8")
    Image.fromarray(out).save(os.path.join(A, f"g_{name}.png"))
    print(name, a.shape, "range", round(lo, 2), round(hi, 2), flush=True)
json.dump(rng, open(os.path.join(A, "ranges.json"), "w"))

# --- 측점 ---------------------------------------------------------------------
p = pd.read_csv(os.path.join(D, "points.csv"))
t = pd.to_datetime(p.timestamp)
lo, hi = rng["anomaly"]
c = (colormaps["RdYlBu_r"](np.clip((p.anomaly_nt.values - lo) / (hi - lo), 0, 1))[:, :3] * 255).astype("uint8")
day = t.dt.strftime("%Y-%m-%d").values
flights = (t.diff().dt.total_seconds().fillna(0) > 60).cumsum().values
np.savez(os.path.join(A, "points.npz"), x=px(p.x_m).astype("float32"), y=py(p.y_m).astype("float32"), ex=p.excluded.values.astype(bool),
         line=p.line_id.values.astype("int32"), c=c, flight=flights.astype("int32"), day=day, sec=(t - t.iloc[0]).dt.total_seconds().values)
print("points", len(p), "flights", flights.max() + 1, "days", sorted(set(day)), "kept", int((~p.excluded).sum()), "lines", p.line_id[p.line_id >= 0].nunique(), flush=True)

# --- 오일러 -------------------------------------------------------------------
e = json.load(open(os.path.join(D, "euler.json"), encoding="utf-8"))
from pyproj import Transformer
T = Transformer.from_crs(4326, 32652, always_xy=True)
s = e["solutions"]
ex, ey = T.transform([q["lon"] for q in s], [q["lat"] for q in s])
np.savez(os.path.join(A, "euler.npz"), x=px(ex).astype("float32"), y=py(ey).astype("float32"), depth=np.array([q["depth_m"] for q in s], "float32"),
         conf=np.array([q["confidence"] for q in s], "float32"))
dp = np.array([q["depth_m"] for q in s])
print("euler", len(s), "depth pct", np.round(np.percentile(dp, [5, 50, 95]), 1), e.get("depth_stats"), flush=True)

# --- 역산 ---------------------------------------------------------------------
z = np.load(os.path.join(D, "inversion.npz"), allow_pickle=True)
np.savez(os.path.join(A, "inv.npz"), sus=z["susceptibility"].astype("float32"), active=z["active"], support=z["data_support"], xc=px(z["x_centers"]), yc=py(z["y_centers"]),
         zc=z["z_centers"], th=z["layer_thickness_m"], ground=z["ground_elevation"], cell=float(z["cell_size_m"]) * PXM)
sus = z["susceptibility"][z["active"]]
print("inv", z["susceptibility"].shape, "sus pct", np.round(np.percentile(sus, [50, 90, 99, 99.9]), 4), "rms", float(z["rms_misfit_nt"]), "z", np.round(z["z_centers"], 0), flush=True)

# --- 청양 관측소 --------------------------------------------------------------
b = json.load(open(os.path.join(D, "base.json"), encoding="utf-8"))
bt = pd.to_datetime(pd.Series(b["corrected_timestamp"]))
fl = pd.DataFrame(dict(t=t, f=flights)).groupby("f").t.agg(["min", "max"])
np.savez(os.path.join(A, "base_series.npz"), t=bt.values.astype("datetime64[s]").astype("int64"), v=np.array(b["corrected_mag"], "float64"),
         f0=fl["min"].values.astype("datetime64[s]").astype("int64"), f1=fl["max"].values.astype("datetime64[s]").astype("int64"))
print("base", len(bt), bt.iloc[0], bt.iloc[-1], "range", round(min(b["corrected_mag"]), 1), round(max(b["corrected_mag"]), 1), flush=True)

# --- 측선 하나의 고도 단면 ----------------------------------------------------
import csv


def read_track(f):
    """MagArrow CSV: 줄마다 칸 수가 달라 pandas 가 읽지 못하므로 필요한 칸만 손으로 읽는다."""
    with open(f, newline="", encoding="utf-8", errors="replace") as fh:
        r = csv.reader(fh)
        head = [c.strip() for c in next(r)]
        i = [head.index(k) for k in ("Latitude", "Longitude", "Altitude")]
        rows = [[row[k] for k in i] for row in r if len(row) > max(i)]
    q = pd.DataFrame(rows, columns=["Latitude", "Longitude", "Altitude"]).apply(pd.to_numeric, errors="coerce").dropna()
    return q[(q.Latitude > 30) & (q.Longitude > 120)]


best = None
for f in sorted(glob.glob(r"C:\magnetic\GaSaDo\compensated\*.csv")):
    q = read_track(f)
    if best is None or len(q) > len(best):
        best = q
x, y = T.transform(best.Longitude.values, best.Latitude.values)
with rasterio.open(r"C:\magnetic\GaSaDo\dtm\Terra_DEM_KOREA_Sea_Islands_5m.tif") as d:
    T2 = Transformer.from_crs(32652, d.crs, always_xy=True)
    gx, gy = T2.transform(x, y)
    g = np.array([v[0] for v in d.sample(zip(gx, gy))], "float64")
g[g < -100] = 0
dist = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]
np.savez(os.path.join(A, "profile.npz"), dist=dist, alt=best.Altitude.values.astype("float64"), ground=g, x=px(x), y=py(y))
print("profile", len(best), "alt", np.round(np.percentile(best.Altitude, [5, 50, 95]), 1), "ground", np.round(np.percentile(g, [5, 50, 95]), 1), "len km", round(dist[-1] / 1000, 1))
