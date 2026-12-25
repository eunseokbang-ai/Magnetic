# -*- coding: utf-8 -*-
"""뒷부분 장면: 일변화 → 헤딩 · 레벨링 → 고도 → 격자 · 파생 → 깊이 · 3차원 → 겹쳐 보기 → 낮게 나는 이유 → MineMag → 신뢰 → 맺음."""
import json
import os
from functools import lru_cache

import numpy as np
from matplotlib import colormaps
from PIL import Image

from kit import (A, ACC, CAN, CY, DIM, FULL, GRN, H, INK, RED, W, arr, bg, card, chip, clip01, drone, flush, layer, lerp, npz, out_cubic, over_base,
                 overlay, paste, polyline, ramp, rgba, round_corners, shadow_box, smooth, text, text_size, to_screen, view)
from scenes_a import fade_in, ui


def head(img, num, name, a=1.0, x=90, y=64):
    text(img, (x, y + 12), num, 30, ACC, 700, a, shadow=3)
    text(img, (x + 56, y), name, 52, INK, 700, a, shadow=4)


def facts():
    p = os.path.join(A, "facts.json")
    d = dict(tests=1056, modules=72, manual_pages=0, commits=192)
    if os.path.exists(p):
        d.update(json.load(open(p, encoding="utf-8")))
    return d


# ============================================================ 6. 일변화
def diurnal(t, d, L):
    img = bg()
    t13, t14 = L[13][0], L[14][0]
    B = npz("base_series")
    day = (B["t"] // 86400)
    days = np.unique(day)
    lo, hi = B["v"].min() - 2, B["v"].max() + 2
    X0, X1, Y0, Y1 = 150, 1770, 300, 740
    pw = (X1 - X0 - 30 * (len(days) - 1)) / len(days)
    draw = ramp(t, t13 - 0.3, t13 + 3.6)
    flat = smooth((t - (t14 + 5.0)) / 1.8)
    got = t14 + 2.6
    head(img, "02", "일변화 보정", ramp(t, 0.2, 0.9))
    ov, dr = overlay()
    mean = B["v"].mean()
    for k, dd in enumerate(days):
        x0 = X0 + k * (pw + 30)
        sel = day == dd
        card(dr, (x0, Y0, x0 + pw, Y1), 1.0, fill=(18, 28, 46), outline=(46, 60, 86), r=14)
        u = (B["t"][sel] - dd * 86400) / 86400.0
        v = lerp(B["v"][sel], mean, flat * 0.96)
        for f0, f1 in zip(B["f0"], B["f1"]):
            if f0 // 86400 == dd:
                a = ramp(t, t14 + 0.2, t14 + 1.0)
                dr.rectangle((x0 + (f0 - dd * 86400) / 86400 * pw, Y0 + 8, x0 + (f1 - dd * 86400) / 86400 * pw, Y1 - 8), fill=rgba(CY, 0.20 * a))
        prog = clip01(draw * len(days) - k)
        n = int(sel.sum() * prog)
        if n > 1:
            polyline(dr, np.stack([x0 + u[:n] * pw, Y1 - 30 - (v[:n] - lo) / (hi - lo) * (Y1 - Y0 - 60)], 1), ACC, 4)
    flush(img, ov)
    for k, dd in enumerate(days):
        x0 = X0 + k * (pw + 30)
        date = np.datetime64(int(dd), "D").astype(object)
        text(img, (x0 + 18, Y0 + 14), f"{date.month}월 {date.day}일", 30, INK, 600, ramp(t, 0.4 + 0.15 * k, 1.0 + 0.15 * k))
        ak = ramp(t, got + 0.35 * k, got + 0.35 * k + 0.4)
        chip(img, None, (x0 + pw - 16, Y0 + 12), "받음 ✓", ak, 24, GRN, "rt")
    a13 = ramp(t, t13, t13 + 0.8)
    text(img, (X0, 226), "청양 지자기 관측소 1분 기록 (날짜는 UTC)", 34, ACC, 600, a13)
    text(img, (X1, 232), f"4일 동안의 변화 폭  {B['v'].max() - B['v'].min():.0f} nT", 30, DIM, 500, a13 * (1 - flat), "rt")
    text(img, (X1, 232), "이 변화를 드론 측정값에서 뺀다", 30, GRN, 600, flat, "rt")
    a14 = ramp(t, t14 + 0.3, t14 + 1.1)
    text(img, (X0, 772), "■", 26, CY, 500, a14 * 0.7)
    text(img, (X0 + 36, 768), "드론이 비행한 시간", 28, DIM, 500, a14)
    text(img, (X1, 768), "탐사지에서 222 km · 비행한 날짜만 자료 서버에서 직접 받는다", 28, DIM, 500, ramp(t, got - 0.4, got + 0.4), "rt")
    return fade_in(img, t, 0.5)


# ============================================================ 7. 헤딩 · 레벨링
def heading(t, d, L):
    t15, t16 = L[15][0], L[16][0]
    s = 1.5 * lerp(1.0, 1.06, smooth(t / d))
    cx, cy = 720, 1480
    img = view(over_base("g_before_n"), cx, cy, s)
    wipe = smooth((t - (t15 + 2.6)) / (L[16][1] - t15 - 3.2))
    xw = int(W * wipe)
    if xw > 0:
        after = view(over_base("g_after_n"), cx, cy, s)
        img.paste(after.crop((0, 0, xw, H)), (0, 0))
    ov, dr = overlay()
    if 0 < xw < W:
        dr.rectangle((xw - 3, 0, xw + 3, H), fill=rgba((255, 255, 255), 0.9))
        dr.rectangle((xw - 14, 0, xw + 14, H), fill=rgba((255, 255, 255), 0.18))
    flush(img, ov)
    head(img, "03", "헤딩 보정 · 레벨링", ramp(t, 0.2, 0.9))
    chip(img, None, (W - 90, 80), "보정 전 — 나는 방향을 따라 줄무늬", (1 - ramp(t, t16 + 1.2, t16 + 2.0)) * ramp(t, 0.5, 1.2), 30, RED, "rt")
    chip(img, None, (90, 170), "보정 후", ramp(t, t15 + 3.4, t15 + 4.2), 30, GRN, "lt")
    text(img, (W - 90, H - 170), "실제 자료의 조용한 구역 · 색 눈금 90 nT", 26, INK, 500, ramp(t, 1.0, 1.8) * 0.9, "rb", shadow=4)
    return fade_in(img, t, 0.5)


# ============================================================ 8. 고도
def height(t, d, L):
    img = bg()
    Q = npz("profile")
    sel = Q["dist"] < 5200
    u = Q["dist"][sel] / 5200
    X0, X1, YB = 170, 1750, 760
    top = Q["alt"][sel].max() * 1.12
    gy = lambda v: YB - np.asarray(v) / top * 430
    m = smooth((t - (L[17][0] + 1.5)) / 1.9)
    ref = Q["alt"][sel].max()
    alt = lerp(Q["alt"][sel], ref, m)
    ov, dr = overlay()
    g = np.stack([X0 + u * (X1 - X0), gy(np.maximum(Q["ground"][sel], 0))], 1)
    dr.polygon([(X0, YB)] + [tuple(q) for q in g] + [(X1, YB)], fill=rgba((78, 92, 82), 0.95))
    dr.line((X0, YB, X1, YB), fill=rgba(DIM, 0.6), width=2)
    n = max(2, int(sel.sum() * ramp(t, 0.3, 1.5)))
    polyline(dr, np.stack([X0 + u[:n] * (X1 - X0), gy(alt[:n])], 1), lerp(np.array(CY, float), np.array(GRN, float), m).astype(int), 6)
    if 0 < m:
        polyline(dr, np.stack([X0 + u[:n] * (X1 - X0), gy(Q["alt"][sel][:n])], 1), CY, 2, 0.35 * m)
    flush(img, ov)
    head(img, "04", "비행 고도 정규화", ramp(t, 0.2, 0.9))
    text(img, (X0, 236), "지형을 따라 오르내린 센서 고도", 34, CY, 600, 1 - m)
    text(img, (X0, 236), "한 높이에서 잰 값으로 환산 (등가층)", 34, GRN, 600, m)
    text(img, (X1, YB + 18), "측선을 따라 5 km · 실제 비행 기록", 26, DIM, 500, ramp(t, 0.6, 1.2), "rt")
    text(img, (X0 + 20, YB - 46), "지면", 28, (190, 200, 190), 600, ramp(t, 0.4, 1.0))
    return fade_in(img, t, 0.45)


# ============================================================ 9. 격자 · 파생 지도
TILES = [("g_rtp", "자극 변환 (RTP)"), ("g_as", "해석 신호 (AS)"), ("g_1vd", "1차 수직 미분"), ("g_tilt", "틸트각")]
TW, TH = 400, 346


@lru_cache(maxsize=None)
def _tile(name):
    s = TH / CAN["h"] * 1.12
    return round_corners(view(over_base(name), FULL["cx"], FULL["cy"], s, size=(TW, TH)), 16)


@lru_cache(maxsize=1)
def _dist():
    return np.load(os.path.join(A, "dist.npy"))


def grid(t, d, L):
    t18, t19 = L[18][0], L[19][0]
    base, g, kept = arr("base"), arr("g_anomaly"), arr("pts_kept")
    R = lerp(0, 34, smooth((t - (t18 + 0.5)) / 2.6))
    a = np.clip((R - _dist()) / 5.0, 0, 1)[..., None] * (g[..., 3:4] / 255.0)
    out = base * (1 - a) + g[..., :3] * a
    pk = kept[..., 3:4] / 255.0 * (1 - ramp(t, t18 + 2.2, t18 + 3.4)) * 0.9
    out = out * (1 - pk) + kept[..., :3] * pk
    s = FULL["s"] * 0.98
    cx, cy = FULL["cx"] + 400 / s, FULL["cy"] + 10
    img = view(out, cx, cy, s)
    head(img, "05", "격자 · 파생 지도", ramp(t, 0.2, 0.9))
    chip(img, None, (90, 170), "자기이상 지도 · 격자 10 m", ramp(t, t18 + 1.6, t18 + 2.4), 30, ACC)
    words = [0.0, 1.15, 2.3, 3.35]
    for k, (name, lab) in enumerate(TILES):
        ak = out_cubic((t - (t19 + words[k])) / 0.6)
        if ak <= 0:
            continue
        x = 1010 + (k % 2) * (TW + 30)
        y = 104 + (k // 2) * (TH + 66) + (1 - ak) * 30
        shadow_box(img, (x, y, x + TW, y + TH), 16, 18, 0.5 * ak)
        paste(img, _tile(name), (x, y), ak)
        text(img, (x + 6, y + TH + 8), lab, 30, INK, 600, ak, shadow=3)
    return fade_in(img, t, 0.5)


# ============================================================ 10. 깊이 · 3차원
@lru_cache(maxsize=1)
def _grey():
    b, g = arr("base"), arr("g_anomaly")
    lum = g[..., :3] @ np.array([0.3, 0.59, 0.11], "float32")
    grey = np.clip(lum[..., None] * np.array([0.52, 0.56, 0.64], "float32") + 8, 0, 255)
    a = g[..., 3:4] / 255.0
    return (b * (1 - a) + grey * a).astype("uint8")


@lru_cache(maxsize=1)
def _euler():
    from scipy.ndimage import minimum_filter
    E = npz("euler")
    inside = minimum_filter(arr("g_anomaly")[..., 3] > 0, size=31)        # 격자 가장자리 70 m 안쪽만 (가장자리 해는 외삽 인공물)
    xi = np.clip(E["x"].astype(int), 0, inside.shape[1] - 1)
    yi = np.clip(E["y"].astype(int), 0, inside.shape[0] - 1)
    keep = inside[yi, xi]
    E = {k: E[k][keep] for k in ("x", "y", "depth")}
    o = np.argsort(E["depth"])
    c = (colormaps["viridis_r"](np.clip(E["depth"][o] / 150.0, 0, 1))[:, :3] * 255).astype(int)
    return E["x"][o], E["y"][o], E["depth"][o], c


LAYERS = [9, 10, 11, 12, 13, 14]


@lru_cache(maxsize=1)
def _inv_layers():
    V = npz("inv")
    out = []
    for k in LAYERS:
        v = V["sus"][:, :, k][::-1]
        ok = (V["active"][:, :, k] & V["support"])[::-1]
        u = np.clip(v / 0.6, 0, 1)
        hot = colormaps["inferno"](0.30 + 0.70 * u)[..., :3]
        mix = np.clip(u * 1.8, 0, 1)[..., None]
        rgb_ = np.array([0.24, 0.29, 0.42]) * (1 - mix) + hot * mix
        al = np.where(ok, 0.82, 0.0)
        im = Image.fromarray((np.dstack([rgb_, al]) * 255).astype("uint8"), "RGBA").resize((51 * 9, 61 * 9), Image.BICUBIC)
        w, h = im.size
        h2 = int(h * 0.42)
        sh = 0.55
        im = im.resize((w, h2), Image.BICUBIC).transform((w + int(h2 * sh), h2), Image.AFFINE, (1, sh, -h2 * sh, 0, 1, 0), resample=Image.BICUBIC)
        out.append((im, float(V["zc"][k])))
    return out


def depth(t, d, L):
    t20, t21 = L[20][0], L[21][0]
    s = FULL["s"] * 0.98
    cx, cy = FULL["cx"] + 430 / s, FULL["cy"] + 10
    img = view(_grey(), cx, cy, s)
    ex, ey, ed, ec = _euler()
    n = int(len(ex) * ramp(t, t20 + 1.6, t20 + 6.4))
    sx, sy = to_screen(ex[:n], ey[:n], cx, cy, s)
    ov, dr = overlay()
    for i in range(n):
        dr.ellipse((sx[i] - 4, sy[i] - 4, sx[i] + 4, sy[i] + 4), fill=(int(ec[i][0]), int(ec[i][1]), int(ec[i][2]), 235))
    a3 = ramp(t, t21 - 0.5, t21 + 0.4)
    card(dr, (1000, 150, 1850, 900), a3, fill=(14, 22, 38))
    flush(img, ov)
    head(img, "06", "깊이 · 3차원", ramp(t, 0.2, 0.9))
    ae = ramp(t, t20 + 1.4, t20 + 2.2)
    text(img, (90, 172), "오일러 디컨볼루션 — 이상원의 깊이", 30, ACC, 600, ae, shadow=4)
    bar = Image.fromarray((colormaps["viridis_r"](np.linspace(0, 1, 300))[None, :, :3].repeat(18, 0) * 255).astype("uint8"))
    paste(img, round_corners(bar, 6), (90, 880), ae)
    text(img, (90, 846), "얕다", 26, INK, 500, ae, shadow=3)
    text(img, (390, 846), "150 m", 26, INK, 500, ae, "rt", shadow=3)
    text(img, (410, 874), f"해 {n:,}개", 28, INK, 600, ae, shadow=3)
    if a3 > 0:
        text(img, (1040, 176), "3차원 역산 — 자화율 분포", 30, ACC, 600, a3)
        text(img, (1810, 180), "실험적 기능", 24, DIM, 500, a3, "rt")
        Ls = _inv_layers()
        gap = lerp(40, 84, smooth((t - (t21 + 0.2)) / 2.4))
        y0 = 240
        for k in range(len(Ls) - 1, -1, -1):
            im, z = Ls[k]
            ak = a3 * ramp(t, t21 - 0.3 + 0.12 * k, t21 + 0.3 + 0.12 * k)
            paste(img, im, (1070, y0 + k * gap), ak)
        for k, (im, z) in enumerate(Ls):
            if k in (0, 3, 5):
                ak = a3 * ramp(t, t21 + 1.6, t21 + 2.4)
                text(img, (1830, y0 + k * gap + im.height * 0.5), f"해발 {z:+.0f} m", 26, INK, 500, ak, "rm", shadow=3)
    return fade_in(img, t, 0.5)


# ============================================================ 11. 겹쳐 보기
def context(t, d, L):
    img = bg()
    head(img, "07", "지질도와 겹쳐 보기", ramp(t, 0.2, 0.8))
    im = ui("geology", 1380)
    w, h = im.size
    z = lerp(1.0, 1.04, smooth(t / d))
    c = im.resize((int(w * z), int(h * z)), Image.BICUBIC)
    c = c.crop(((c.width - w) // 2, (c.height - h) // 2, (c.width - w) // 2 + w, (c.height - h) // 2 + h))
    ak = out_cubic((t - 0.25) / 0.7)
    x, y = (W - w) / 2, 150 + (1 - ak) * 30
    shadow_box(img, (x, y, x + w, y + h), 16, 20, 0.5 * ak)
    paste(img, round_corners(c, 16), (x, y), ak)
    text(img, (W - 90, 84), "DroneMag Studio 화면 · 한국지질자원연구원 1:5만 지질도 위의 자기이상", 26, DIM, 500, ramp(t, 0.8, 1.5), "rt")
    return fade_in(img, t, 0.45)


# ============================================================ 12. 낮게 나는 이유
def lowfly(t, d, L):
    t23, t24 = L[23][0], L[24][0]
    s = FULL["s"] * 0.98
    cx, cy = FULL["cx"] + 420 / s, FULL["cy"] + 10
    low, high = over_base("g_anomaly"), over_base("g_up300")
    up = smooth((t - (t23 + 2.6)) / 2.4)
    back = smooth((t - (t24 + 0.2)) / 3.0)
    img = view(low * (1 - up) + high * up if 0 < up < 1 else (high if up >= 1 else low), cx, cy, s)
    if back > 0:
        xw = int(W * 0.58 * back) if back < 1 else W
        img.paste(view(low, cx, cy, s).crop((0, 0, xw, H)), (0, 0))
        if back < 1:
            ov, dr = overlay()
            dr.rectangle((xw - 3, 0, xw + 3, H), fill=rgba((255, 255, 255), 0.9))
            flush(img, ov)
    head(img, "08", "낮게 나는 이유", ramp(t, 0.2, 0.9))
    ov, dr = overlay()
    card(dr, (1180, 190, 1840, 880), ramp(t, 0.5, 1.2), fill=(14, 22, 38))
    YG = 800
    dr.polygon([(1210, YG), (1300, YG - 40), (1420, YG - 14), (1560, YG - 62), (1700, YG - 22), (1810, YG - 34), (1810, 850), (1210, 850)], fill=rgba((78, 92, 82), ramp(t, 0.6, 1.2)))
    yl, yh = YG - 110, YG - 470
    yy = lerp(yl, yh, up) if back <= 0 else lerp(yh, yl, back)
    dr.line((1400, YG - 20, 1400, yy + 26), fill=rgba(DIM, 0.6 * ramp(t, 0.8, 1.4)), width=2)
    drone(dr, 1400, yy, 1.5, ramp(t, 0.8, 1.4), t, sensor=(1400 + 6 * np.sin(t * 5), yy + 40))
    flush(img, ov)
    a = ramp(t, 0.9, 1.6)
    hi_now = up > 0.5 and back < 0.5
    text(img, (1460, yy - 10), "300 m 위" if hi_now else "드론 측정 높이", 34, ACC if hi_now else CY, 700, a, "lm")
    text(img, (1210, 222), "같은 자료, 다른 높이", 34, INK, 700, a)
    text(img, (1210, 276), "300 m 위의 값은 상향 연속으로 계산", 26, DIM, 500, a * ramp(t, t23 + 2.4, t23 + 3.2))
    chip(img, None, (90, 170), "300 m 위에서 — 작은 구조가 뭉개진다", ramp(t, t23 + 4.4, t23 + 5.2) * (1 - ramp(t, t24, t24 + 0.8)), 30, ACC)
    chip(img, None, (90, 170), "드론 — 세부 구조가 갈라져 보인다", ramp(t, t24 + 1.2, t24 + 2.0), 30, CY)
    return fade_in(img, t, 0.5)


# ============================================================ 13. MineMag
def minemag(t, d, L):
    img = bg()
    t25 = L[25][0]
    text(img, (150, 250), "MineMag", 110, INK, 800, ramp(t, 0.3, 1.1), shadow=5)
    text(img, (156, 400), "지뢰 · 불발탄 근지표 표적 탐지", 42, ACC, 600, ramp(t, 0.7, 1.5))
    text(img, (156, 480), "DroneMag Studio와 같은 계산 엔진(magcore)", 30, DIM, 500, ramp(t, t25 + 0.3, t25 + 1.1))
    for k, s_ in enumerate(("0.125 m 격자", "표적 자동 피킹", "깊이 · 자화 방향 추정")):
        chip(img, None, (156, 580 + k * 74), s_, ramp(t, t25 + 3.0 + 0.5 * k, t25 + 3.6 + 0.5 * k), 30, CY)
    for k, (name, lab) in enumerate((("drone", "드론 0.5 m 비행"), ("robot", "사족보행 로봇 측정"))):
        im = layer(f"mine_{name}")
        hh = 600
        im2 = round_corners(im.resize((int(im.width * hh / im.height), hh), Image.LANCZOS), 14)
        ak = out_cubic((t - (t25 + 0.8 + 1.4 * k)) / 0.8)
        x, y = 900 + k * 480, 170 + (1 - ak) * 30
        shadow_box(img, (x, y, x + im2.width, y + hh), 14, 18, 0.5 * ak)
        paste(img, im2, (x, y), ak)
        text(img, (x + 6, y + hh + 14), lab, 30, INK, 600, ak)
    text(img, (900, 850), "시험장에 묻은 표적 위에서 잰 자기이상 · 색 눈금 ±400 nT", 26, DIM, 500, ramp(t, t25 + 2.2, t25 + 3.0))
    return fade_in(img, t, 0.5)


# ============================================================ 14. 신뢰
@lru_cache(maxsize=None)
def _page(p):
    im = Image.open(p).convert("RGB")
    return im.resize((360, int(im.height * 360 / im.width)), Image.LANCZOS)


@lru_cache(maxsize=1)
def _qc():
    im = Image.open(os.path.join(A, "ui_qc.png")).convert("RGB")
    hh = 640
    return round_corners(im.resize((int(im.width * hh / im.height), hh), Image.LANCZOS), 14)


def trust(t, d, L):
    img = bg()
    t26, t27 = L[26][0], L[27][0]
    F = facts()
    head(img, "09", "근거와 기록", ramp(t, 0.2, 0.9))
    items = [(F["modules"], "개", "처리 · 해석 모듈", t26 + 0.4), (F["manual_pages"], "쪽", "기술 매뉴얼 — 기본값과 근거", t26 + 1.6), (F["tests"], "개", "자동 시험", t26 + 3.6)]
    sh = smooth((t - (t27 - 0.4)) / 1.0)
    for slot, (v, unit, lab, ts) in enumerate(items):
        if not v:
            continue
        a = ramp(t, ts, ts + 0.6)
        cnt = int(v * out_cubic((t - ts) / 1.6))
        x = lerp(330 + slot * 630, 230 + slot * 300, sh)
        y = lerp(430, 240, sh)
        sz = lerp(150, 80, sh)
        text(img, (x, y), f"{cnt:,}", sz, ACC if slot == 2 else INK, 800, a, "mm")
        w = text_size(f"{cnt:,}", int(sz), 800)[0]
        text(img, (x + w / 2 + 10, y + sz * 0.18), unit, sz * 0.36, DIM, 600, a, "lm")
        text(img, (x, y + sz * 0.78), lab, lerp(34, 22, sh), DIM, 500, a, "mm")
    if sh > 0:
        for k in range(4):
            p = os.path.join(A, f"report_{k + 1}.png")
            if not os.path.exists(p):
                continue
            im = _page(p)
            ak = out_cubic((t - (t27 + 0.2 + 0.4 * k)) / 0.8)
            x, y = 130 + k * 433, 404 + (1 - ak) * 40
            shadow_box(img, (x, y, x + im.width, y + im.height), 6, 16, 0.5 * ak)
            paste(img, im, (x, y), ak)
        if os.path.exists(os.path.join(A, "ui_qc.png")):
            q = _qc()
            ak = out_cubic((t - (t27 + 2.2)) / 0.8)
            x, y = 1840 - q.width, 190 + (1 - ak) * 40
            shadow_box(img, (x, y, x + q.width, y + q.height), 14, 18, 0.5 * ak)
            paste(img, q, (x, y), ak)
            text(img, (x + 6, y + q.height + 12), "품질 인증서", 28, INK, 600, ak)
        text(img, (130, 356), "처리 보고서 (Word · HTML · PDF) — 적용한 보정 · 지도 · 품질 인증서 · 설정 전체", 28, INK, 600, ramp(t, t27 + 0.3, t27 + 1.0))
    return fade_in(img, t, 0.5)


# ============================================================ 15. 맺음
def closing(t, d, L):
    t28, t29 = L[28][0], L[29][0]
    s = FULL["s"] * lerp(1.25, 1.12, smooth(t / d))
    back = view(over_base("g_anomaly"), FULL["cx"], FULL["cy"], s)
    img = Image.blend(Image.new("RGB", (W, H), (8, 13, 24)), back, 0.34)
    up = smooth((t - (t29 - 0.5)) / 1.0)
    for k, (w_, ts) in enumerate((("작고 세밀하게,", t28), ("낮고 자주.", t28 + 1.15))):
        a = ramp(t, ts, ts + 0.5) * (1 - up)
        text(img, (W / 2, 400 + k * 150), w_, 120, INK, 800, a, "mm", shadow=6)
    if up > 0:
        text(img, (W / 2, 400), "DroneMag Studio", 150, INK, 800, up, "mm", shadow=6)
        text(img, (W / 2, 540), "드론 자력탐사의 처음부터 끝까지", 46, ACC, 600, ramp(t, t29 + 0.4, t29 + 1.2), "mm", shadow=4)
        a = ramp(t, L[29][1] + 0.3, L[29][1] + 1.2)
        text(img, (W / 2, 760), "한국지질자원연구원", 38, INK, 600, a, "mm", shadow=4)
        text(img, (W / 2, 826), "지자기 기록: 청양 지자기 관측소(INTERMAGNET) · 배경지도: © OpenStreetMap contributors · 지질도: 한국지질자원연구원", 24, DIM, 500, a, "mm", shadow=3)
        text(img, (W / 2, 866), "화면의 지도와 수치는 실제 탐사 자료를 이 프로그램으로 처리한 결과입니다", 24, DIM, 500, a, "mm", shadow=3)
    out = fade_in(img, t, 0.6)
    k = smooth((t - (d - 1.3)) / 1.2)
    return Image.blend(out, Image.new("RGB", (W, H), (0, 0, 0)), k) if k > 0 else out
