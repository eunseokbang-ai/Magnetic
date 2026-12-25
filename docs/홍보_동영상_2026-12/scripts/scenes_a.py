# -*- coding: utf-8 -*-
"""앞부분 장면: 땅속과 자기장 → 드론 측정 → 드론 자료의 어려움 → 제목 → 자료 올리기.

장면 함수는 f(t, d, L) → 1920×1080 RGB. t 는 장면 시작부터의 초, d 는 장면 길이, L[문장 번호] = (시작, 끝)."""
import os
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw

from kit import (A, ACC, BG, CAN, CY, DIM, FULL, GRN, H, INK, RED, SEA, W, arr, bg, card, chip, clip01, drone, flush, layer, lerp, npz, out_cubic,
                 over_base, overlay, paste, polyline, ramp, rgba, round_corners, shadow_box, smooth, text, text_size, to_screen, view, window)

PLACE = "가사도 탐사 (전남 진도)"          # 화면에 적는 탐사지 이름. 밖에 내보내기 전에 바꾸거나 비울 수 있다.


def fade_in(img, t, sec=1.0):
    if t >= sec:
        return img
    return Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img, smooth(t / sec))


# ============================================================ 1. 땅속과 자기장
GY, BX, BY = 650, 1100, 850
INC = np.radians(51.0)                      # 가사도의 복각(역산 요약 50.96°)
B0 = np.array([np.cos(INC), np.sin(INC)])   # 화면 오른쪽이 북, 아래가 땅속


def _dip(p):
    r = p - np.array([BX, BY], float)
    r2 = (r ** 2).sum(-1) + 95.0 ** 2
    rh = r / np.sqrt(r2)[..., None]
    return (2 * (rh @ B0)[..., None] * rh - B0) / r2[..., None]


@lru_cache(maxsize=None)
def _streams(level):
    k = level / 20.0 * 150.0 ** 2 * 2.6
    seeds = np.array([[x, -60.0] for x in np.arange(-1100, 1900, 92)])
    p = seeds.copy()
    out = [p.copy()]
    for _ in range(330):
        v = B0 + k * _dip(p)
        v /= np.linalg.norm(v, axis=-1, keepdims=True)
        p = p + v * 6.0
        out.append(p.copy())
    return np.stack(out, 1)                 # (선, 걸음, 2)


@lru_cache(maxsize=1)
def _anomaly():
    xs = np.arange(160, 1761, 4.0)
    v = _dip(np.stack([xs, np.full_like(xs, GY - 70.0)], 1)) @ B0
    return xs, v / np.abs(v).max()


@lru_cache(maxsize=1)
def _earth_back():
    y = np.arange(H, dtype="float32")[:, None, None]
    sky = np.array([10, 18, 34], "float32") + np.array([14, 22, 34], "float32") * np.clip(y / GY, 0, 1)
    under = np.array([46, 38, 34], "float32") * np.clip(1.15 - (y - GY) / 700, 0.5, 1.2)
    img = np.where(y < GY, sky, under) * np.ones((1, W, 1), "float32")
    rng = np.random.default_rng(3)
    img[GY:] += rng.normal(0, 2.2, (H - GY, W, 1))
    im = Image.fromarray(np.clip(img, 0, 255).astype("uint8"))
    d = ImageDraw.Draw(im)
    for k, yy in enumerate((715, 790, 880, 985)):
        pts = [(x, yy + 14 * np.sin(x / 260.0 + k * 1.7) + 0.02 * x) for x in range(0, W + 40, 40)]
        d.line(pts, fill=(70, 58, 50), width=2)
    d.line((0, GY, W, GY), fill=(150, 138, 118), width=4)
    return im


def earth(t, d, L):
    img = _earth_back().copy()
    t1, t2 = L[1][0], L[2][0]
    glow = ramp(t, t1 + 1.0, t1 + 3.4)
    S = _streams(int(round(glow * 20)))
    ov, dr = overlay()
    off = int(t * 16) % 12
    for k in range(S.shape[0]):
        p = S[k]
        for i in range(off, p.shape[0] - 8, 12):
            seg = p[i:i + 8]
            if seg[0, 0] < -40 or seg[0, 0] > W + 40 or seg[0, 1] > H + 30:
                continue
            a = 0.5 if seg[2, 1] < GY else 0.3
            dr.line([tuple(q) for q in seg], fill=rgba(CY, a), width=3)
    for r, c, a in ((1.0, (140, 40, 30), 0.55), (0.72, (214, 86, 40), 0.75), (0.42, (250, 170, 80), 0.9)):
        dr.ellipse((BX - 170 * r, BY - 78 * r, BX + 170 * r, BY + 78 * r), fill=rgba(c, a * (0.25 + 0.75 * glow)))
    # 자기이상 곡선: 센서가 땅 위를 지나가며 그린다
    xs, v = _anomaly()
    p = ramp(t, t2 + 0.6, t2 + 6.4)
    base = 395
    if p > 0:
        n = max(2, int(len(xs) * p))
        dr.line((160, base, 1760, base), fill=rgba(DIM, 0.45), width=1)
        polyline(dr, np.stack([xs[:n], base - v[:n] * 165], 1), ACC, 5)
        sx = xs[n - 1]
        drone(dr, sx, GY - 96, 1.25, 1.0, t, sensor=(sx - 10 + 6 * np.sin(t * 5), GY - 52))
        dr.line((sx, GY - 46, sx, base - v[n - 1] * 165), fill=rgba(ACC, 0.35), width=1)
    flush(img, ov)
    text(img, (150, 150), "지구 자기장", 40, CY, 600, ramp(t, 0.9, 1.9), shadow=3)
    text(img, (BX + 205, BY - 4), "자성을 띤 암석", 38, (255, 214, 170), 600, glow, "lm", shadow=3)
    text(img, (1700, base - 150), "자기이상", 40, ACC, 600, ramp(t, t2 + 1.2, t2 + 2.2), "rb", shadow=3)
    text(img, (1700, base - 100), "지구 자기장에서 벗어난 값 (nT)", 28, DIM, 500, ramp(t, t2 + 1.6, t2 + 2.6), "rb", shadow=3)
    return fade_in(img, t, 1.3)


# ============================================================ 2. 드론이 잰다
@lru_cache(maxsize=1)
def _order():
    return np.load(os.path.join(A, "order.npy")), np.load(os.path.join(A, "ordercol.npy")), np.asarray(layer("base"))


def drone_scene(t, d, L):
    order, col, base = _order()
    P = npz("points")
    p = clip01((t - 0.5) / (d - 1.9)) ** 0.9
    out = base.copy()
    m = order <= p
    out[m] = col[m]
    s = FULL["s"] * lerp(0.94, 1.04, smooth(t / d))
    cx, cy = FULL["cx"] + 330 / s, FULL["cy"]
    img = view(out, cx, cy, s)
    i = min(len(P["x"]) - 1, int(p * len(P["x"])))
    j = max(0, i - 40)
    x, y = to_screen(P["x"][i], P["y"][i], cx, cy, s)
    x2, y2 = to_screen(P["x"][j], P["y"][j], cx, cy, s)
    ov, dr = overlay()
    if 0 < p < 1:
        drone(dr, x, y, 1.0, 1.0, t, sensor=(x2 + 4 * np.sin(t * 6), y2 + 4 * np.cos(t * 5)))
    card(dr, (1250, 300, 1830, 800), ramp(t, 0.6, 1.4))
    flush(img, ov)
    a = ramp(t, 0.7, 1.5)
    text(img, (1290, 334), PLACE, 34, ACC, 600, a)
    text(img, (1290, 392), "드론에 자력계를 매달아 측정", 30, DIM, 500, a)
    text(img, (1290, 470), "측정점", 30, DIM, 500, a)
    text(img, (1790, 458), f"{int(p * len(P['x'])):,}", 76, INK, 700, a, "rt")
    a2 = ramp(t, L[4][0] + 0.2, L[4][0] + 1.0)
    for k, (lab, val) in enumerate((("비행", "41편 · 4일"), ("측선 간격", "50 m"), ("기록", "1초에 10번"))):
        text(img, (1290, 590 + k * 62), lab, 30, DIM, 500, a2)
        text(img, (1790, 586 + k * 62), val, 36, INK, 600, a2, "rt")
    return fade_in(img, t, 0.7)


# ============================================================ 3. 드론 자료의 어려움
CX0, CW, CGAP, CY0, CH = 90, 410, 33, 250, 520
FLOW = ["자료 취득", "일변화 보정", "IGRF 보정", "레벨링", "그리딩", "해석"]


@lru_cache(maxsize=1)
def _stripe_tile():
    im = Image.fromarray(np.clip(over_base("g_before_n"), 0, 255).astype("uint8"))
    g = CAN["grid"]
    x0 = (g[0] - CAN["x0"]) * CAN["pxm"]
    y0 = (CAN["y1"] - g[3]) * CAN["pxm"]
    box = (int(x0 + 150), int(y0 + 1150), int(x0 + 500), int(y0 + 1450))      # 섬 남서쪽의 조용한 구역
    return round_corners(im.crop(box).resize((350, 300), Image.BICUBIC), 14)


def problem(t, d, L):
    img = bg()
    t5, t6, t7, t8 = L[5][0], L[6][0], L[7][0], L[8][0]
    text(img, (CX0, 110), "드론 자료는 다루기 까다롭다", 60, INK, 700, ramp(t, t5 - 0.3, t5 + 0.6))
    shows = [t6 + 0.1, t6 + 2.6, t6 + 5.4, t7 + 0.1]
    names = ["센서 흔들림", "기체 방향(헤딩)", "고도 변화", "기준국 없음"]
    subs = ["줄에 매달린 센서가 흔들리며\n잡음이 섞인다", "나는 방향에 따라 값이 달라\n지도에 줄무늬가 생긴다", "지형을 따라 오르내려\n측정 높이가 계속 바뀐다", "하루 동안의 자기장 변화를\n걷어 낼 기준이 없다"]
    ov, dr = overlay()
    al = [out_cubic((t - s0) / 0.7) for s0 in shows]
    for k in range(4):
        x = CX0 + k * (CW + CGAP)
        yy = CY0 + (1 - al[k]) * 40
        card(dr, (x, yy, x + CW, yy + CH), al[k])
    # 1 흔들림
    if al[0] > 0:
        x, yy = CX0, CY0 + (1 - al[0]) * 40
        px_, py_ = x + CW / 2, yy + 60
        th = 0.42 * np.sin(t * 4.4)
        sx, sy = px_ + 120 * np.sin(th), py_ + 120 * np.cos(th)
        drone(dr, px_, py_, 0.95, al[0], t, sensor=(sx, sy))
        xs = np.linspace(0, 1, 140)
        yv = 58 * np.exp(-((xs - 0.5) / 0.16) ** 2) + 13 * np.sin(2 * np.pi * (9 * xs - 1.4 * t)) * (0.55 + 0.45 * np.sin(2 * np.pi * (1.3 * xs + 0.2 * t)))
        polyline(dr, np.stack([x + 40 + xs * (CW - 80), yy + 330 - yv], 1), RED, 3, al[0])
        polyline(dr, np.stack([x + 40 + xs * (CW - 80), yy + 330 - 58 * np.exp(-((xs - 0.5) / 0.16) ** 2)], 1), INK, 2, al[0] * 0.6)
    # 3 고도
    if al[2] > 0:
        x, yy = CX0 + 2 * (CW + CGAP), CY0 + (1 - al[2]) * 40
        Q = npz("profile")
        sel = Q["dist"] < 2600
        u = Q["dist"][sel] / 2600
        top = max(Q["alt"][sel].max(), 1)
        gy = lambda v: yy + 330 - v / top * 240
        n = max(2, int(sel.sum() * ramp(t, shows[2] + 0.3, shows[2] + 3.0)))
        g = np.stack([x + 40 + u * (CW - 80), gy(np.maximum(Q["ground"][sel], 0))], 1)
        dr.polygon([(x + 40, yy + 330)] + [tuple(q) for q in g] + [(x + CW - 40, yy + 330)], fill=rgba((84, 96, 86), al[2] * 0.9))
        polyline(dr, np.stack([x + 40 + u[:n] * (CW - 80), gy(Q["alt"][sel][:n])], 1), CY, 4, al[2])
    # 4 기준국
    if al[3] > 0:
        x, yy = CX0 + 3 * (CW + CGAP), CY0 + (1 - al[3]) * 40
        Bs = npz("base_series")
        v = Bs["v"][:1440]
        u = np.linspace(0, 1, len(v))
        n = max(2, int(len(v) * ramp(t, shows[3] + 0.2, shows[3] + 2.6)))
        yv = yy + 300 - (v - v.min()) / (v.max() - v.min()) * 200
        polyline(dr, np.stack([x + 40 + u[:n] * (CW - 80), yv[:n]], 1), ACC, 4, al[3])
        dr.line((x + 40, yy + 320, x + CW - 40, yy + 320), fill=rgba(DIM, al[3] * 0.5), width=1)
    flush(img, ov)
    if al[1] > 0:
        x, yy = CX0 + CW + CGAP, CY0 + (1 - al[1]) * 40
        paste(img, _stripe_tile(), (x + 30, yy + 40), al[1])
    for k in range(4):
        x = CX0 + k * (CW + CGAP)
        yy = CY0 + (1 - al[k]) * 40
        text(img, (x + 30, yy + 372), names[k], 40, INK, 700, al[k])
        text(img, (x + 30, yy + 430), subs[k], 26, DIM, 500, al[k], spacing=8)
    if al[2] > 0:
        text(img, (CX0 + 2 * (CW + CGAP) + 44, CY0 + 52), "센서 고도", 24, CY, 600, al[2])
        text(img, (CX0 + 2 * (CW + CGAP) + CW - 44, CY0 + 300), "지면", 24, (170, 182, 170), 600, al[2], "rt")
    if al[3] > 0:
        text(img, (CX0 + 3 * (CW + CGAP) + 44, CY0 + 52), "하루 동안의 자기장", 24, ACC, 600, al[3])
    # 기존 처리 흐름: 네 문제를 다룰 자리가 없다
    a8 = ramp(t, t8 - 0.2, t8 + 0.7)
    if a8 > 0:
        text(img, (CX0, 790), "유인 항공 탐사에 맞춰 다듬어진 처리 흐름", 28, DIM, 500, a8)
        x = CX0
        for k, s in enumerate(FLOW):
            ak = a8 * ramp(t, t8 + 0.2 + 0.18 * k, t8 + 0.7 + 0.18 * k)
            w = text_size(s, 32, 600)[0] + 40
            chip(img, None, (x, 838), s, ak, 32, (190, 200, 216))
            if k < len(FLOW) - 1:
                text(img, (x + w + 14, 844), "→", 34, DIM, 500, ak)
            x += w + 62
        for k in range(4):
            ak = ramp(t, t8 + 2.2 + 0.35 * k, t8 + 2.7 + 0.35 * k)
            chip(img, None, (CX0 + k * (CW + CGAP) + CW - 22, CY0 - 22), "다룰 자리 없음", ak, 26, RED, "rt", fill=(52, 20, 22))
    return fade_in(img, t, 0.6)


# ============================================================ 4. 제목
STEPS = ["올리기", "보정", "격자", "해석", "보고서"]


@lru_cache(maxsize=None)
def ui(name, w=None):
    im = Image.open(os.path.join(A, f"ui_{name}.png")).convert("RGB")
    if w:
        im = im.resize((w, int(im.height * w / im.width)), Image.LANCZOS)
    return im


def title(t, d, L):
    img = bg()
    t9, t10 = L[9][0], L[10][0]
    up = smooth((t - (t10 - 0.5)) / 1.1)
    a = ramp(t, t9 + 0.9, t9 + 1.7)
    ty = lerp(470, 72, up)
    sz = lerp(150, 66, up)
    text(img, (W / 2, ty), "DroneMag Studio", sz, INK, 800, a, "mm", shadow=6)
    text(img, (W / 2, ty + lerp(120, 58, up)), "드론 자력탐사 자료처리 · 해석 프로그램", lerp(44, 28, up), ACC, 600, ramp(t, t9 + 1.5, t9 + 2.3), "mm")
    if up > 0:
        shot = round_corners(ui("main", 1180), 16)
        y = lerp(H + 40, 192, out_cubic(up))
        shadow_box(img, ((W - 1180) / 2, y, (W + 1180) / 2, y + shot.height))
        paste(img, shot, ((W - 1180) / 2, y))
        widths = [text_size(s, 34, 600)[0] + 40 for s in STEPS]
        total = sum(widths) + 70 * (len(STEPS) - 1)
        x = (W - total) / 2
        for k, s in enumerate(STEPS):
            ak = ramp(t, t10 + 0.9 + 0.5 * k, t10 + 1.4 + 0.5 * k)
            chip(img, None, (x, 876), s, ak, 34, ACC)
            if k < len(STEPS) - 1:
                text(img, (x + widths[k] + 18, 882), "→", 36, INK, 600, ak)
            x += widths[k] + 70
    return fade_in(img, t, 0.6)


# ============================================================ 5. 자료 올리기 · 측선 가려내기
def load(t, d, L):
    order, _, base = _order()
    t11, t12 = L[11][0], L[12][0]
    allp, kept, ex = arr("pts_all"), arr("pts_kept"), arr("pts_ex")
    p = clip01((t - t11) / 3.6)
    k2 = ramp(t, t12 + 0.2, t12 + 1.6)
    gone = ramp(t, t12 + 2.4, t12 + 3.8)
    out = base.astype("float32")
    a_all = (allp[..., 3:4] / 255.0) * (order <= p)[..., None] * (1 - k2)
    out = out * (1 - a_all) + allp[..., :3] * a_all
    a_k = kept[..., 3:4] / 255.0 * k2
    out = out * (1 - a_k) + kept[..., :3] * a_k
    blink = 0.65 + 0.35 * np.sin(t * 9)
    a_e = ex[..., 3:4] / 255.0 * k2 * (1 - gone) * blink
    out = out * (1 - a_e) + ex[..., :3] * a_e
    s = FULL["s"] * 0.98
    cx, cy = FULL["cx"] - 360 / s, FULL["cy"]
    img = view(out, cx, cy, s)
    ov, dr = overlay()
    card(dr, (80, 200, 700, 880), ramp(t, 0.3, 1.0))
    flush(img, ov)
    a = ramp(t, 0.4, 1.1)
    text(img, (120, 236), "01", 30, ACC, 700, a)
    text(img, (176, 226), "자료 올리기", 50, INK, 700, a)
    rows = [("비행 파일", "41편", t11 + 0.3), ("측정점", f"{int(p * 580450):,}", t11 + 0.6), ("기간", "11월 3일 ~ 12일", t11 + 1.4),
            ("측선 판별", "74개", t12 + 0.3), ("제외한 구간", "126,429점", t12 + 2.0)]
    for k, (lab, val, ts) in enumerate(rows):
        ak = ramp(t, ts, ts + 0.6)
        text(img, (120, 340 + k * 100), lab, 30, DIM, 500, ak)
        text(img, (660, 328 + k * 100), val, 46, INK if k < 3 else (ACC if k == 3 else RED), 700, ak, "rt")
    text(img, (120, 836), "이착륙 · 선회 · 이동 구간은 자동으로 덜어 낸다", 24, DIM, 500, ramp(t, t12 + 2.2, t12 + 2.9), "lb")
    return fade_in(img, t, 0.6)
