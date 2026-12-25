# -*- coding: utf-8 -*-
"""장면들이 함께 쓰는 도구: 글자, 판, 지도 보기, 움직임 곡선."""
import json
import os
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

WORK = r"D:\dronemag_promo_work"
A = os.path.join(WORK, "assets")
W, H = 1920, 1080
BG = (11, 18, 32)
INK = (236, 240, 247)
DIM = (150, 162, 184)
ACC = (245, 158, 66)
CY = (96, 200, 224)
RED = (236, 96, 86)
GRN = (120, 205, 150)
SEA = (14, 26, 44)
_FONTS = next(q for q in (r"C:\Windows\Fonts", os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Fonts")) if os.path.exists(os.path.join(q, "NotoSansKR-VF.ttf")))


@lru_cache(maxsize=None)
def font(size, weight=500):
    f = ImageFont.truetype(os.path.join(_FONTS, "NotoSansKR-VF.ttf"), int(size))
    f.set_variation_by_axes([weight])
    return f


clip01 = lambda x: 0.0 if x < 0 else 1.0 if x > 1 else float(x)
smooth = lambda x: (lambda u: u * u * (3 - 2 * u))(clip01(x))
ramp = lambda t, a, b: smooth((t - a) / (b - a)) if b > a else float(t >= a)
out_cubic = lambda x: 1 - (1 - clip01(x)) ** 3
lerp = lambda a, b, u: a + (b - a) * u
window = lambda t, a, b, fi=0.4, fo=0.4: min(ramp(t, a, a + fi), 1 - ramp(t, b - fo, b))   # a~b 동안 보였다 사라지는 정도


@lru_cache(maxsize=4000)
def _mask(s, size, weight, spacing):
    f = font(size, weight)
    d = ImageDraw.Draw(Image.new("L", (8, 8)))
    l, t, r, b = d.multiline_textbbox((0, 0), s, font=f, spacing=spacing, align="center")
    l, t, r, b = int(l) - 1, int(t) - 1, int(r + 1.999), int(b + 1.999)
    m = Image.new("L", (r - l + 8, b - t + 8), 0)
    ImageDraw.Draw(m).multiline_text((4 - l, 4 - t), s, font=f, fill=255, spacing=spacing, align="center")
    return m, (r - l, b - t)


def text_size(s, size, weight=500, spacing=10):
    return _mask(s, size, weight, spacing)[1]


def text(img, xy, s, size, color=INK, weight=500, a=1.0, anchor="lt", spacing=10, shadow=0):
    """anchor: 가로 l/m/r + 세로 t/m/b. shadow > 0 이면 그만큼 번진 어두운 그림자를 깐다."""
    if a <= 0.003 or not s:
        return
    m, (w, h) = _mask(s, int(size), weight, spacing)
    x = xy[0] - (0 if anchor[0] == "l" else w / 2 if anchor[0] == "m" else w)
    y = xy[1] - (0 if anchor[1] == "t" else h / 2 if anchor[1] == "m" else h)
    p = (int(round(x)) - 4, int(round(y)) - 4)
    if shadow:
        sm = _shadow(s, int(size), weight, spacing, shadow)
        img.paste((0, 0, 0), (p[0] - shadow * 3, p[1] - shadow * 3 + 2), sm.point(lambda v: int(v * a * 0.85)))
    img.paste(tuple(color), p, m if a >= 0.997 else m.point(lambda v: int(v * a)))


@lru_cache(maxsize=600)
def _shadow(s, size, weight, spacing, r):
    m, _ = _mask(s, size, weight, spacing)
    big = Image.new("L", (m.width + r * 6, m.height + r * 6), 0)
    big.paste(m, (r * 3, r * 3))
    return big.filter(ImageFilter.GaussianBlur(r))


def overlay():
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return ov, ImageDraw.Draw(ov)


def flush(img, ov):
    img.paste(ov, (0, 0), ov)


def rgba(c, a=1.0):
    return (int(c[0]), int(c[1]), int(c[2]), int(255 * clip01(a)))


def card(d, box, a=1.0, fill=(22, 32, 52), outline=(60, 76, 104), r=22, width=2):
    d.rounded_rectangle(box, r, fill=rgba(fill, a * 0.92), outline=rgba(outline, a), width=width)


def chip(img, d_unused, xy, s, a=1.0, size=30, color=ACC, anchor="lt", fill=None):
    """작은 이름표(둥근 테두리 + 글자). 테두리는 바로 그린다."""
    if a <= 0.003:
        return
    w, h = text_size(s, size, 600)
    px_, py_ = 20, 11
    x = xy[0] - (0 if anchor[0] == "l" else (w + 2 * px_) / 2 if anchor[0] == "m" else w + 2 * px_)
    y = xy[1] - (0 if anchor[1] == "t" else (h + 2 * py_) / 2 if anchor[1] == "m" else h + 2 * py_)
    ov, d = overlay()
    d.rounded_rectangle((x, y, x + w + 2 * px_, y + h + 2 * py_), (h + 2 * py_) / 2, fill=rgba(fill or (16, 24, 40), a * 0.86), outline=rgba(color, a), width=2)
    flush(img, ov)
    text(img, (x + px_, y + py_ - 2), s, size, color, 600, a)


@lru_cache(maxsize=1)
def backdrop():
    y, x = np.mgrid[0:H, 0:W].astype("float32")
    r = np.hypot((x - W * 0.5) / W, (y - H * 0.42) / H)
    g = np.clip(1.25 - r * 1.35, 0.35, 1.25)[..., None]
    base = np.array([16, 26, 46], "float32") * g
    return Image.fromarray(np.clip(base, 0, 255).astype("uint8"))


def bg():
    return backdrop().copy()


# --- 지도 캔버스 -------------------------------------------------------------
CAN = json.load(open(os.path.join(A, "canvas.json"))) if os.path.exists(os.path.join(A, "canvas.json")) else None


@lru_cache(maxsize=None)
def layer(name):
    """캔버스 크기의 그림. base 는 RGB, 격자(g_*)는 RGBA."""
    return Image.open(os.path.join(A, name + ".png")).copy()


@lru_cache(maxsize=None)
def arr(name):
    return np.asarray(layer(name)).astype("float32")


@lru_cache(maxsize=None)
def over_base(name, strength=1.0):
    """바탕 위에 격자를 얹은 RGB 배열."""
    b, g = arr("base"), arr(name)
    a = g[..., 3:4] / 255.0 * strength
    return b * (1 - a) + g[..., :3] * a


@lru_cache(maxsize=None)
def npz(name):
    z = np.load(os.path.join(A, name + ".npz"), allow_pickle=True)
    return {k: z[k] for k in z.files}


def view(src, cx, cy, s, size=(W, H), at=None, fill=SEA):
    """캔버스 그림(src: PIL 또는 배열)의 (cx, cy)를 화면 at 에 두고 s 배로 본다."""
    im = src if isinstance(src, Image.Image) else Image.fromarray(np.clip(src, 0, 255).astype("uint8"))
    fx, fy = at or (size[0] / 2, size[1] / 2)
    return im.transform(size, Image.AFFINE, (1 / s, 0, cx - fx / s, 0, 1 / s, cy - fy / s), resample=Image.BILINEAR, fillcolor=fill)


def to_screen(x, y, cx, cy, s, at=(W / 2, H / 2)):
    return (np.asarray(x) - cx) * s + at[0], (np.asarray(y) - cy) * s + at[1]


FULL = dict(cx=None, cy=None, s=None)
if CAN:
    FULL = dict(cx=CAN["w"] / 2, cy=CAN["h"] / 2 + 20, s=H / CAN["h"] * 1.16)      # 섬 전체가 화면 높이에 차는 보기


def round_corners(im, r):
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, im.width - 1, im.height - 1), r, fill=255)
    out = im.convert("RGBA")
    out.putalpha(m)
    return out


def paste(img, src, xy, a=1.0):
    """RGBA/RGB 그림을 a 만큼 비치게 붙인다."""
    if a <= 0.003:
        return
    x, y = int(round(xy[0])), int(round(xy[1]))
    if src.mode != "RGBA":
        src = src.convert("RGBA")
    if a < 0.997:
        src = src.copy()
        src.putalpha(src.getchannel("A").point(lambda v: int(v * a)))
    img.paste(src, (x, y), src)


def shadow_box(img, box, r=26, blur=28, a=0.55):
    x0, y0, x1, y1 = [int(v) for v in box]
    pad = blur * 3
    m = Image.new("L", (x1 - x0 + 2 * pad, y1 - y0 + 2 * pad), 0)
    ImageDraw.Draw(m).rounded_rectangle((pad, pad + 10, pad + x1 - x0, pad + y1 - y0 + 10), r, fill=int(255 * a))
    img.paste((0, 0, 0), (x0 - pad, y0 - pad), m.filter(ImageFilter.GaussianBlur(blur)))


def polyline(d, pts, color, width=3, a=1.0):
    if len(pts) >= 2:
        d.line([(float(x), float(y)) for x, y in pts], fill=rgba(color, a), width=width, joint="curve")


def drone(d, x, y, s=1.0, a=1.0, spin=0.0, sensor=None):
    """위에서 본 멀티콥터 + 줄에 매달린 센서."""
    c = rgba((240, 244, 250), a)
    if sensor is not None:
        d.line((x, y, sensor[0], sensor[1]), fill=rgba((200, 210, 225), a * 0.8), width=max(1, int(2 * s)))
        d.ellipse((sensor[0] - 6 * s, sensor[1] - 6 * s, sensor[0] + 6 * s, sensor[1] + 6 * s), fill=rgba(ACC, a), outline=rgba((255, 255, 255), a), width=1)
    for k in range(4):
        ang = np.pi / 4 + k * np.pi / 2
        ex, ey = x + np.cos(ang) * 22 * s, y + np.sin(ang) * 22 * s
        d.line((x, y, ex, ey), fill=c, width=max(2, int(4 * s)))
        d.ellipse((ex - 11 * s, ey - 11 * s, ex + 11 * s, ey + 11 * s), outline=rgba(CY, a), width=max(1, int(2 * s)))
        ba = spin * 9 + k
        d.line((ex - np.cos(ba) * 10 * s, ey - np.sin(ba) * 10 * s, ex + np.cos(ba) * 10 * s, ey + np.sin(ba) * 10 * s), fill=rgba((255, 255, 255), a * 0.7), width=1)
    d.ellipse((x - 8 * s, y - 8 * s, x + 8 * s, y + 8 * s), fill=c)
