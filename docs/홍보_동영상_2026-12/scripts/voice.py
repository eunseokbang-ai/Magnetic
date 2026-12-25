# -*- coding: utf-8 -*-
"""해설 합성 — Supertonic-3. 독도 영상에서 쓴 dub_pair.py 의 함수를 읽어만 쓴다.

    C:\\dokdo\\.venv\\Scripts\\python.exe voice.py male|female [번호 ...]

문장마다 합성한 소리를 음성 인식으로 되받아 적어, 읽는 글과 가장 잘 맞는 것을 남긴다.
→ D:\\dronemag_promo_work\\voice/<라벨>/Lnn.wav · voice.json
"""
import json
import os
import sys

import numpy as np
from scipy.io import wavfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, r"C:\dokdo\docs\화산체_일대기_동영상\scripts"]
import dub_pair as D  # noqa: E402
from lines import LINES  # noqa: E402

D.TERMS = ["드론", "자력탐사", "자기장", "기준국", "측선", "레벨링", "등가층", "자기이상", "자극 변환", "틸트각",
           "오일러 디컨볼루션", "자화율", "역산", "정사영상", "불발탄", "마인맥", "드론맥 스튜디오", "나노테슬라"]
WORK = r"D:\dronemag_promo_work"          # 영문 경로: 받아쓰기 프로그램이 한글 경로의 파일을 읽지 못한다
lab = sys.argv[1]
sid = D.SPK[lab][0]
out = os.path.join(WORK, "voice", lab)
os.makedirs(out, exist_ok=True)
ONLY = {int(x) for x in sys.argv[2:]}            # 번호를 주면 그 문장만 다시 만든다
todo = [l for l in LINES if not ONLY or l[0] in ONLY]
SP = 0.97 if lab == "female" else 1.0
eng = D.K.init()
best = {}
for rnd in range(4):
    fs = []
    for i, cap, read, gap in todo:
        sr, v = D.K.synth(eng, read, sid, SP, 8 if rnd == 0 else 12)
        y = D.trim(v, sr)
        p = os.path.join(out, f"t{rnd}_{i:02d}.wav")
        wavfile.write(p, sr, (np.clip(y, -1, 1) * 32767).astype("<i2"))
        fs.append((i, read, p, len(y) / sr))
    for (i, read, p, sec), h in zip(fs, D.asr([f[2] for f in fs])):
        m, miss = D.score(read, h)
        s = m - .1 * len(miss)
        if i not in best or s > best[i]["s"]:
            best[i] = dict(s=s, m=m, miss=miss, heard=h, p=p, sec=round(sec, 3))
    todo = [l for l in todo if best[l[0]]["s"] < .97]
    if not todo:
        break
D.K.destroy(eng)
for i, b in best.items():
    q = os.path.join(out, f"L{i:02d}.wav")
    os.replace(b["p"], q)
    b["p"] = q
for f in os.listdir(out):
    if f.startswith("t") and f.endswith(".wav"):
        os.remove(os.path.join(out, f))
if ONLY:
    old = json.load(open(os.path.join(out, "voice.json"), encoding="utf-8"))
    old.update({str(k): v for k, v in best.items()})
    best = old
json.dump(best, open(os.path.join(out, "voice.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(lab, "합", round(sum(b["sec"] for b in best.values()), 1), "초")
for i, b in best.items():
    print(i, b["sec"], b["m"], b["miss"], b["heard"] if b["m"] < .97 else "")
