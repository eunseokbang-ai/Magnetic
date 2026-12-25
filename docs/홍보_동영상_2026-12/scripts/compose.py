# -*- coding: utf-8 -*-
"""장면을 프레임으로 그린다. → D:\\dronemag_promo_work\\comp\\f00000.jpg (1920×1080, 30 fps)

    python compose.py                 전체
    python compose.py 1200 1500       그 프레임 구간만
    python compose.py sheet [장면…]   장면마다 몇 장씩 뽑아 한 장으로(확인용) → check_<장면>.jpg
"""
import json
import os
import sys
from multiprocessing import Pool

from PIL import Image

from kit import H, INK, W, WORK, ramp, smooth, text

T = json.load(open(os.path.join(WORK, "timeline.json"), encoding="utf-8"))
FPS = T["fps"]
COMP = os.path.join(WORK, "comp")
XF = 0.5                                     # 장면이 바뀔 때 겹치는 시간(초)


def scenes():
    import scenes_a as a
    import scenes_b as b
    return dict(earth=a.earth, drone=a.drone_scene, problem=a.problem, title=a.title, load=a.load, diurnal=b.diurnal, heading=b.heading, height=b.height,
                grid=b.grid, depth=b.depth, context=b.context, lowfly=b.lowfly, minemag=b.minemag, trust=b.trust, closing=b.closing)


def scene_frame(S, name, f):
    f0, f1 = T["cuts"][name]
    t0 = f0 / FPS
    L = {l["id"]: (l["t0"] - t0, l["t1"] - t0) for l in T["lines"]}
    return S[name]((f - f0) / FPS, (f1 - f0) / FPS, L)


def subtitle(img, f):
    t = f / FPS
    for l in T["lines"]:
        if l["t0"] - 0.15 <= t <= l["t1"] + 0.35:
            a = min(ramp(t, l["t0"] - 0.15, l["t0"] + 0.1), 1 - ramp(t, l["t1"] + 0.1, l["t1"] + 0.35))
            text(img, (W / 2, H - 46), l["cap"], 40, INK, 600, a, "mb", spacing=10, shadow=5)


def frame(S, f, subs=True):
    names = list(T["cuts"])
    k = next(i for i, n in enumerate(names) if T["cuts"][n][0] <= f < T["cuts"][n][1]) if f < T["frames"] else len(names) - 1
    img = scene_frame(S, names[k], f)
    f0 = T["cuts"][names[k]][0]
    if k > 0 and (f - f0) / FPS < XF:           # 앞 장면이 조금 더 이어지며 겹친다
        prev = scene_frame(S, names[k - 1], f)
        img = Image.blend(prev, img, smooth((f - f0) / FPS / XF))
    if subs:
        subtitle(img, f)
    return img


_S = None


def work(f):
    global _S
    if _S is None:
        _S = scenes()
    frame(_S, f).save(os.path.join(COMP, f"f{f:05d}.jpg"), quality=93, subsampling=0)
    return f


def sheet(which):
    S = scenes()
    for name in which or list(T["cuts"]):
        f0, f1 = T["cuts"][name]
        fs = [int(f0 + (f1 - f0) * u) for u in (0.12, 0.3, 0.5, 0.7, 0.9, 0.985)]
        out = Image.new("RGB", (960 * 3, 540 * 2))
        for i, f in enumerate(fs):
            out.paste(frame(S, f).resize((960, 540), Image.LANCZOS), ((i % 3) * 960, (i // 3) * 540))
        out.save(os.path.join(WORK, f"check_{name}.jpg"), quality=88)
        print(name, fs, flush=True)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "sheet":
        sheet(sys.argv[2:])
    else:
        os.makedirs(COMP, exist_ok=True)
        a, b = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (0, T["frames"])
        with Pool(int(os.environ.get("WORKERS", "10"))) as p:
            for n, f in enumerate(p.imap_unordered(work, range(a, b), 8)):
                if n % 300 == 0:
                    print(n, "/", b - a, flush=True)
        print("끝", b - a)
