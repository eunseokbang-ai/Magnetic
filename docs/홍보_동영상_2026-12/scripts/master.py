# -*- coding: utf-8 -*-
"""프레임 검사 → 인코딩 → 해설 두 벌 붙이기.   python master.py"""
import json
import os
import re
import subprocess
from multiprocessing import Pool

from PIL import Image

WORK = r"D:\dronemag_promo_work"
OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FF = r"C:\dokdo\.venv\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v7.1.exe"
T = json.load(open(os.path.join(WORK, "timeline.json"), encoding="utf-8"))
N = T["frames"]


def ok(f):
    try:
        with Image.open(os.path.join(WORK, "comp", f"f{f:05d}.jpg")) as im:
            im.load()
            return None if im.size == (1920, 1080) else f
    except Exception:
        return f


if __name__ == "__main__":
    with Pool(8) as p:
        bad = [f for f in p.imap_unordered(ok, range(N), 32) if f is not None]
    if bad:
        raise SystemExit(f"빠지거나 깨진 프레임 {len(bad)}: {sorted(bad)[:10]}")
    v = os.path.join(WORK, "video.mp4")
    subprocess.run([FF, "-y", "-loglevel", "error", "-framerate", str(T["fps"]), "-i", os.path.join(WORK, "comp", "f%05d.jpg"), "-frames:v", str(N),
                    "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", v], check=True)
    for k, n in (("female", "여성해설"), ("male", "남성해설")):
        o = os.path.join(OUT, f"DroneMag_Studio_홍보영상_{n}.mp4")
        subprocess.run([FF, "-y", "-loglevel", "error", "-i", v, "-i", os.path.join(WORK, "audio", f"mix_{k}.wav"), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", o], check=True)
        e = subprocess.run([FF, "-hide_banner", "-i", o, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8").stderr
        print(n, round(os.path.getsize(o) / 1e6, 1), "MB", re.search(r"Duration: (\S+),", e)[1], "프레임", re.findall(r"frame=\s*(\d+)", e)[-1],
              re.findall(r"I:\s+(\S+) LUFS", e)[-1], "LUFS", re.findall(r"Peak:\s+(\S+)", e)[-1], "dBTP")
