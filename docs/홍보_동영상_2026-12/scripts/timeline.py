# -*- coding: utf-8 -*-
"""문장 길이(두 목소리 중 긴 쪽)로 시간표를 만든다 → timeline.json. 화면은 두 목소리가 함께 쓴다.

장면(cut)은 해설 문장에 묶여 있다: 장면 이름, 시작하는 문장, 그 문장보다 몇 초 먼저 화면이 바뀌는가."""
import json
import os

from lines import LINES

WORK = r"D:\dronemag_promo_work"
FPS = 30
LEAD = 1.6                       # 첫 문장 앞의 여백
TAIL = 5.5                       # 마지막 문장 뒤(맺음 화면)
SCENES = [  # (이름, 첫 문장, 앞당김 초)
    ("earth", 1, None), ("drone", 3, 1.0), ("problem", 5, 1.1), ("title", 9, 1.3), ("load", 11, 1.1), ("diurnal", 13, 1.1),
    ("heading", 15, 1.1), ("height", 17, 0.9), ("grid", 18, 1.1), ("depth", 20, 1.1), ("context", 22, 1.1), ("lowfly", 23, 1.2),
    ("minemag", 25, 1.2), ("trust", 26, 1.2), ("closing", 28, 1.4),
]


def build():
    d = {k: json.load(open(os.path.join(WORK, "voice", k, "voice.json"), encoding="utf-8")) for k in ("male", "female")}
    t = LEAD
    L = {}
    for i, cap, read, gap in LINES:
        t += gap
        n = max(d[k][str(i)]["sec"] for k in d)
        L[i] = dict(id=i, cap=cap, t0=round(t, 3), t1=round(t + n, 3))
        t += n
    end = t + TAIL
    starts = [0.0 if lead is None else L[first]["t0"] - lead for _, first, lead in SCENES]
    cuts = {}
    for (name, first, _), a, b in zip(SCENES, starts, starts[1:] + [end]):
        cuts[name] = [round(a * FPS), round(b * FPS)]
    return dict(fps=FPS, frames=round(end * FPS), lines=list(L.values()), cuts=cuts)


if __name__ == "__main__":
    T = build()
    json.dump(T, open(os.path.join(WORK, "timeline.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("전체", round(T["frames"] / FPS, 1), "초")
    for n, c in T["cuts"].items():
        print(f"{n:9s} {c[0] / FPS:7.1f} ~ {c[1] / FPS:7.1f}  {(c[1] - c[0]) / FPS:5.1f} 초")
