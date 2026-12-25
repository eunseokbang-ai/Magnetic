# -*- coding: utf-8 -*-
"""측점을 캔버스에 미리 그려 둔다(장면마다 수십만 점을 다시 그리지 않도록). → assets/

  order.npy      각 화소에 처음 닿은 측점의 순서(0~1, 없으면 2) — 비행이 진행되는 모습
  ordercol.npy   그 화소의 색(자기이상 색)
  pts_all.png    모든 측점(비행 날짜마다 조금 다른 푸른빛)
  pts_kept.png   남긴 측선(오가는 방향에 따라 두 색)
  pts_ex.png     덜어 낸 구간(이착륙 · 선회 · 이동)
  dist.npy       남긴 측점에서의 거리(화소) — 격자가 측선에서 번져 나오는 모습
  mine_*.png     지뢰탐지 그림에서 잘라 낸 판
"""
import os

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, maximum_filter, minimum_filter

from kit import A, CAN

P = np.load(os.path.join(A, "points.npz"), allow_pickle=True)
Wc, Hc = CAN["w"], CAN["h"]
x = np.clip(np.round(P["x"]).astype(int), 1, Wc - 2)
y = np.clip(np.round(P["y"]).astype(int), 1, Hc - 2)
n = len(x)
order = np.full((Hc, Wc), 2.0, "float32")
idx = np.arange(n, dtype="float32") / n
np.minimum.at(order, (y, x), idx)
order = minimum_filter(order, 3)
col = np.zeros((Hc, Wc, 3), "uint8")
col[y, x] = P["c"]
col = maximum_filter(col, size=(3, 3, 1))
np.save(os.path.join(A, "order.npy"), order)
np.save(os.path.join(A, "ordercol.npy"), col)


def stamp(sel, colors, size=3):
    out = np.zeros((Hc, Wc, 4), "uint8")
    out[y[sel], x[sel], :3] = colors
    out[y[sel], x[sel], 3] = 255
    return maximum_filter(out, size=(size, size, 1))


days = sorted(set(P["day"]))
tint = np.array([(120, 170, 235), (140, 200, 230), (165, 185, 240), (125, 205, 215)], "uint8")
dayi = np.searchsorted(days, P["day"])
Image.fromarray(stamp(np.ones(n, bool), tint[dayi])).save(os.path.join(A, "pts_all.png"))
keep = ~P["ex"] & (P["line"] >= 0)
par = (P["line"][keep] % 2).astype(int)
Image.fromarray(stamp(keep, np.array([(245, 158, 66), (96, 200, 224)], "uint8")[par])).save(os.path.join(A, "pts_kept.png"))
ex = P["ex"]
Image.fromarray(stamp(ex, np.full((int(ex.sum()), 3), (236, 96, 86), "uint8"))).save(os.path.join(A, "pts_ex.png"))
m = np.ones((Hc, Wc), bool)
m[y[keep], x[keep]] = False
np.save(os.path.join(A, "dist.npy"), distance_transform_edt(m).astype("float32"))
print("points", n, "kept", int(keep.sum()), "excluded", int(ex.sum()), "days", days)

f = Image.open(r"C:\magnetic\docs\seminar\fig\landmine_grids.png").convert("RGB")
for name, box in (("drone", (103, 43, 451, 516)), ("robot", (681, 43, 1029, 516)))      # 축 안쪽만: drone_0.5m, robot1:
    f.crop(box).save(os.path.join(A, f"mine_{name}.png"))
print("mine panels", f.size)
