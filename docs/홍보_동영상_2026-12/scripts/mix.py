# -*- coding: utf-8 -*-
"""해설 + 음악 믹싱 → audio/mix_<voice>.wav (−17 LUFS).   python mix.py female|male"""
import json
import os
import re
import subprocess
import sys
from math import gcd

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

WORK = r"D:\dronemag_promo_work"
FF = r"C:\dokdo\.venv\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v7.1.exe"
SR = 48000
v = sys.argv[1]
T = json.load(open(os.path.join(WORK, "timeline.json"), encoding="utf-8"))
N = int(T["frames"] / T["fps"] * SR)

sr, m = wavfile.read(os.path.join(WORK, "audio", "music.wav"))
assert sr == SR
m = m.astype("float32")[:N] / 32768
m = np.pad(m, ((0, N - len(m)), (0, 0)))

vo = np.zeros(N, "float32")
for l in T["lines"]:
    s, x = wavfile.read(os.path.join(WORK, "voice", v, f"L{l['id']:02d}.wav"))
    x = x.astype("float32") / (32768 if x.dtype == np.int16 else 1)
    x = x.mean(1) if x.ndim > 1 else x
    if s != SR:
        g = gcd(s, SR)
        x = resample_poly(x, SR // g, s // g).astype("float32")
    a = np.sqrt((x[np.abs(x) > 0.02] ** 2).mean())
    x = x * (0.115 / a)                                       # 줄마다 같은 크기로
    i = int(l["t0"] * SR)
    n = min(len(x), N - i)
    vo[i:i + n] += x[:n]

env = np.zeros(N, "float32")                                  # 해설이 나올 때 음악을 낮춘다
for l in T["lines"]:
    env[int(max(0, l["t0"] - 0.25) * SR):int((l["t1"] + 0.15) * SR)] = 1
k = int(0.45 * SR)
c = np.cumsum(np.pad(env, (k // 2 + 1, k // 2)))
env = (c[k:] - c[:-k])[:N] / k
env = np.pad(env, (0, N - len(env)))
gain = 0.36 * (1 - 0.52 * env)
y = m * gain[:, None] + vo[:, None]
y = y / max(1, np.abs(y).max() / 0.97)

raw = os.path.join(WORK, "audio", f"raw_{v}.wav")
out = os.path.join(WORK, "audio", f"mix_{v}.wav")
wavfile.write(raw, SR, (y * 32767).astype("<i2"))
f = "loudnorm=I=-17:TP=-2:LRA=11"
e = subprocess.run([FF, "-hide_banner", "-i", raw, "-af", f + ":print_format=json", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8").stderr
j = json.loads(e[e.rindex("{"):e.rindex("}") + 1])
f += f":measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true"
subprocess.run([FF, "-y", "-loglevel", "error", "-i", raw, "-af", f, "-ar", str(SR), out], check=True)
e = subprocess.run([FF, "-hide_banner", "-i", out, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8").stderr
s, d = wavfile.read(out)
q = env[:len(d)] > 0.95


def db(z):
    return round(float(20 * np.log10(np.sqrt((z ** 2).mean()) + 1e-9)), 1)


print(v, "초", round(len(d) / s, 2), re.findall(r"I:\s+(\S+) LUFS", e)[-1], "LUFS", re.findall(r"Peak:\s+(\S+)", e)[-1], "dBTP | 해설 구간: 목소리", db(vo[q]), "음악",
      db((m * gain[:, None])[q]))
