# -*- coding: utf-8 -*-
"""배경 음악 · 효과음을 직접 합성한다(내려받은 음원 없음). → audio/music.wav (48 kHz 스테레오)

구성: 도입(땅속 · 낮은 패드) → 드론(분산화음 시작) → 문제(단조 · 어둡게) → 제목(밝게 열림)
      → 처리 단계(일정한 박의 분산화음: 작업이 차례로 이어지는 느낌) → 낮게 나는 이유(가볍게) → 신뢰(쌓아 올림) → 맺음(으뜸화음).
"""
import json
import os

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, sosfilt

WORK = r"D:\dronemag_promo_work"
T = json.load(open(os.path.join(WORK, "timeline.json"), encoding="utf-8"))
SR = 48000
DUR = T["frames"] / T["fps"]
N = int((DUR + 4) * SR)
C = {k: (a / T["fps"], b / T["fps"]) for k, (a, b) in T["cuts"].items()}
L = {l["id"]: l for l in T["lines"]}
rng = np.random.default_rng(11)
bus = {k: np.zeros((N, 2), "float32") for k in ("pad", "keys", "arp", "low", "fx")}


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def lp(x, f, o=2):
    return sosfilt(butter(o, f, "low", fs=SR, output="sos"), x, axis=0)


def hp(x, f):
    return sosfilt(butter(2, f, "high", fs=SR, output="sos"), x, axis=0)


def add(b, t, x, g=1.0, pan=0.0):
    i = int(t * SR)
    if i < 0:
        x, i = x[-i:], 0
    x = x[:max(0, N - i)]
    if len(x):
        bus[b][i:i + len(x), 0] += x * g * np.cos((pan + 1) * np.pi / 4)
        bus[b][i:i + len(x), 1] += x * g * np.sin((pan + 1) * np.pi / 4)


def key(m, d=3.5, br=1.0):
    """부드러운 전기 피아노풍 음."""
    t = np.arange(int(d * SR)) / SR
    f = hz(m)
    y = sum(a * np.sin(2 * np.pi * f * k * (1 + 0.0004 * k * k) * t + k) * np.exp(-t * (0.9 + 0.55 * k * k ** 0.35) * (f / 330) ** 0.4)
            for k, a in ((1, 1), (2, 0.42 * br), (3, 0.20 * br), (4, 0.09 * br), (5, 0.04 * br)))
    y *= np.minimum(1, t / 0.006)
    y[-2400:] *= np.linspace(1, 0, 2400)
    return y.astype("float32")


def pluck(m, d=0.9):
    """짧고 맑은 음(분산화음용)."""
    t = np.arange(int(d * SR)) / SR
    f = hz(m)
    y = (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 2 * f * t + 0.5) * np.exp(-t * 9) + 0.12 * np.sin(2 * np.pi * 3 * f * t) * np.exp(-t * 14)) * np.exp(-t * 4.2)
    y *= np.minimum(1, t / 0.004)
    y[-1200:] *= np.linspace(1, 0, 1200)
    return y.astype("float32")


def pad(ms, d, cut=900):
    t = np.arange(int(d * SR)) / SR
    out = np.zeros((len(t), 2))
    for m in ms:
        for c in range(2):
            for det in (-0.06, 0.05, 0.0):
                ph = rng.random() * 6.28
                f = hz(m + det + 0.015 * (c * 2 - 1))
                out[:, c] += sum(np.sin(2 * np.pi * f * k * t + ph * k + 0.25 * np.sin(2 * np.pi * 0.13 * t + ph)) / k ** 1.35 for k in range(1, 7)) / 3
    a = min(2.2, d / 3)
    e = np.minimum(1, t / a) * np.minimum(1, (d - t) / a)
    return lp(out * (e ** 1.3)[:, None], cut)


def whoosh(t0, d=2.4, g=0.09, a=-0.7, b=0.7):
    n = int(d * SR)
    x = rng.standard_normal(n)
    t = np.linspace(0, 1, n)
    y = sum(hp(lp(x, f * 1.6), f * 0.6) * np.exp(-((t - c) / 0.22) ** 2) for f, c in ((500, 0.15), (1100, 0.4), (2200, 0.6), (1200, 0.85))) * np.sin(np.pi * t) ** 2
    p = np.linspace(a, b, n)
    i = int(max(0, t0) * SR)
    y = y[:N - i]
    bus["fx"][i:i + len(y), 0] += y * g * np.cos((p + 1) * np.pi / 4)[:len(y)]
    bus["fx"][i:i + len(y), 1] += y * g * np.sin((p + 1) * np.pi / 4)[:len(y)]


def boom(t0, g=0.5):
    t = np.arange(int(2.6 * SR)) / SR
    add("low", t0, np.sin(2 * np.pi * (38 * t + 30 * (1 - np.exp(-t * 9)) / 9)) * np.exp(-t * 1.9) * np.minimum(1, t / 0.01), g)


def tick(t0, m=84, g=0.05, pan=0.0):
    add("fx", t0, pluck(m, 0.5), g, pan)


# ---------------------------------------------------------------- 화음 (바장조 / 라단조). (뿌리, 화음)
F = (41, (60, 65, 69, 72))
Am = (45, (60, 64, 69, 72))
Dm = (38, (62, 65, 69, 72))
Bb = (46, (58, 62, 65, 70))
C_ = (36, (60, 64, 67, 72))
Gm = (43, (58, 62, 67, 70))

prog = []                      # (시작, 길이, 뿌리, 화음, 장면)


def lay(seq, name):
    t0, t1 = C[name]
    n = max(1, round((t1 - t0) / 4.0))
    d = (t1 - t0) / n
    for i in range(n):
        prog.append((t0 + i * d, d, *seq[i % len(seq)], name))


lay([Dm, Bb, F, C_], "earth")
lay([F, C_, Dm, Bb], "drone")
lay([Dm, Gm, Am, Dm, Bb, Gm, Am], "problem")
lay([F, C_, Bb], "title")
for nm in ("load", "diurnal", "heading", "height"):
    lay([F, Dm, Bb, C_], nm)
lay([Bb, F, C_, Dm], "grid")
lay([Dm, Bb, F, C_], "depth")
lay([Bb, C_], "context")
lay([F, Am, Bb, C_], "lowfly")
lay([Dm, Bb, C_], "minemag")
lay([Bb, C_, Dm, Bb, C_], "trust")
lay([F, Bb, F], "closing")

LEVEL = dict(earth=0.8, drone=1.0, problem=0.85, title=1.2, load=1.0, diurnal=1.0, heading=1.0, height=1.0, grid=1.1, depth=1.0, context=1.0, lowfly=1.05,
             minemag=0.95, trust=1.15, closing=1.25)
ARP = dict(drone=8, load=8, diurnal=8, heading=8, height=8, grid=8, depth=8, context=8, lowfly=8, trust=8, closing=4)      # 화음 하나에 음 몇 개
DARK = {"problem", "earth"}

intro = pad((38, 45, 50), C["earth"][0] + 5, 300)
bus["pad"][:len(intro)] += intro[:N] * 0.45
for t0, d, r, ch, name in prog:
    g = LEVEL[name]
    p = pad([r + 12] + list(ch), d + 1.8, 600 if name in DARK else 1000)
    i0 = int(max(0, t0 - 0.5) * SR)
    p = p[:N - i0]
    bus["pad"][i0:i0 + len(p)] += p * 0.20 * g
    tt = np.arange(int((d + 0.6) * SR)) / SR
    add("low", t0, np.sin(2 * np.pi * hz(r) * tt) * np.minimum(1, tt / 0.5) * np.minimum(1, (d + 0.6 - tt) / 0.8), 0.15)
    seq = [ch[0], ch[2]] if name in DARK else [ch[0] + 12, ch[2] + 12, ch[1] + 12, ch[3] + 12]
    for k, m in enumerate(seq):
        add("keys", t0 + k * d / len(seq) + rng.uniform(0, 0.012), key(m if k else m - 12, 4.2), (0.15 if k else 0.21) * g, (-0.35, 0.3, -0.1, 0.4)[k % 4])
    if name in ARP:
        n = ARP[name]
        st = d / n
        for k in range(n):
            m = (ch[0], ch[2], ch[1], ch[3], ch[2], ch[3], ch[1], ch[2])[k % 8] + 12
            add("arp", t0 + k * st, pluck(m, 1.0), 0.07 * g * (1.2 if k % 4 == 0 else 0.8), 0.6 * np.sin(k * 1.7))

# ---------------------------------------------------------------- 효과음
boom(C["title"][0] + 0.15, 0.5)
boom(C["closing"][0] + 0.1, 0.4)
boom(L[29]["t0"] - 0.4, 0.45)
whoosh(C["drone"][0] - 0.9, 2.8, 0.09)
whoosh(C["title"][0] - 1.4, 2.8, 0.10, 0.6, -0.6)
whoosh(L[15]["t0"] + 2.2, 3.4, 0.07, -0.8, 0.8)            # 줄무늬를 닦아 내는 장면
whoosh(L[23]["t0"] + 2.4, 2.6, 0.07, 0.0, 0.0)             # 드론이 300 m 로 올라간다
whoosh(L[24]["t0"] + 0.1, 2.6, 0.07, 0.0, 0.0)
for k in range(4):                                         # 문제 카드 넷
    tick(L[6]["t0"] + (0.2, 2.2, 5.2)[k] if k < 3 else L[7]["t0"] + 0.2, 77 - 2 * k, 0.06, (-0.5, -0.15, 0.2, 0.5)[k])
for k in range(4):                                         # 관측소 자료 '받음'
    tick(L[14]["t0"] + 2.6 + 0.35 * k, 84 + (0, 2, 4, 7)[k], 0.05, -0.5 + 0.33 * k)
for k, w in enumerate((0.0, 1.15, 2.3, 3.35)):             # 파생 지도 넷
    tick(L[19]["t0"] + w, 81 + (0, 3, 5, 7)[k], 0.06, 0.3 + 0.1 * k)

# ---------------------------------------------------------------- 잔향 · 합치기
n = int(2.6 * SR)
ir = rng.standard_normal((n, 2)) * np.exp(-np.arange(n) / SR * 2.6)[:, None]
ir = hp(lp(ir, 5200), 180)
ir /= np.sqrt((ir ** 2).sum(0))
wet = sum(bus[k] * g for k, g in (("pad", 0.4), ("keys", 1.0), ("arp", 1.1), ("fx", 0.9)))
rv = np.column_stack([fftconvolve(wet[:, c], ir[:, c])[:N] for c in range(2)])
mix = bus["pad"] * 0.62 + bus["keys"] + bus["arp"] + bus["low"] + bus["fx"] + rv * 0.42
mix = mix[:int(DUR * SR)]
e = np.ones(len(mix))
k = int(1.2 * SR)
e[:k] = np.linspace(0, 1, k)
k = int(2.2 * SR)
e[-k:] = np.linspace(1, 0, k) ** 1.2
mix *= e[:, None]
mix = np.tanh(mix / np.abs(mix).max() * 1.25) * 0.8
os.makedirs(os.path.join(WORK, "audio"), exist_ok=True)
wavfile.write(os.path.join(WORK, "audio", "music.wav"), SR, (mix * 32767).astype("<i2"))
print({nm: round(20 * np.log10(np.sqrt((mix[int(a * SR):int(b * SR)] ** 2).mean()) + 1e-9), 1) for nm, (a, b) in C.items()})
