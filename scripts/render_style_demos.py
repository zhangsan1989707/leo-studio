#!/opt/homebrew/bin/python3.13
"""Generate 10 radically distinct visual style demos (PNG cards + 2x5 grid + 40s animated reel).

Outputs under /Users/USER/project/kepu-video/out/_style_demos/:
- style_01_*.png .. style_10_*.png (1280x720)
- 00_all_10_styles_grid.png (2x5 comparison sheet)
- 00_all_10_styles_reel.mp4 (40s silent 30fps animated preview, 4s per style)
"""

from __future__ import annotations

import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
OUT_DIR = ROOT / "out" / "_style_demos"
W, H = 1280, 720
FPS = 30
SEC_PER_STYLE = 4.0

FONT_ZH = str(ROOT / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf")
FONT_TITLE = str(ROOT / "scripts/cover/fonts/YouSheBiaoTiHei.ttf")

_FC: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def fnt(kind: str, sz: int) -> ImageFont.FreeTypeFont:
    k = (kind, sz)
    if k not in _FC:
        _FC[k] = ImageFont.truetype(FONT_TITLE if kind == "title" else FONT_ZH, sz)
    return _FC[k]


def vgrad(c_top, c_mid, c_bot, hy=0.62) -> np.ndarray:
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    arr = np.zeros((H, W, 3), dtype=np.float32)
    t1 = np.clip(ys / hy, 0.0, 1.0)
    t2 = np.clip((ys - hy) / max(1e-4, 1.0 - hy), 0.0, 1.0)
    m = ys <= hy
    for c in range(3):
        arr[:, :, c] = np.where(m, c_top[c] * (1 - t1) + c_mid[c] * t1, c_mid[c] * (1 - t2) + c_bot[c] * t2)
    return np.clip(arr, 0, 255).astype(np.uint8)


def glow(ov: Image.Image, cx: float, cy: float, r: float, col: tuple[int, int, int], alpha: int) -> None:
    if alpha <= 2 or r <= 1:
        return
    ri = int(r)
    sz = ri * 2 + 4
    p = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    pd = ImageDraw.Draw(p, "RGBA")
    for k in range(5, 0, -1):
        rk = int(ri * k / 5.0)
        ak = int(alpha * (1.0 - (k - 1) / 5.0) * 0.48)
        pd.ellipse((ri + 2 - rk, ri + 2 - rk, ri + 2 + rk, ri + 2 + rk), fill=(*col, ak))
    p = p.filter(ImageFilter.GaussianBlur(radius=max(2, ri // 5)))
    ov.alpha_composite(p, (int(cx - ri - 2), int(cy - ri - 2)))


def draw_badge(d: ImageDraw.ImageDraw, code: str, name: str, bg, fg, outline=None) -> None:
    txt = f"风格 {code} · {name}"
    ff = fnt("zh", 24)
    tw = d.textlength(txt, font=ff)
    d.rounded_rectangle((36, 28, 36 + tw + 40, 74), radius=23, fill=bg, outline=outline, width=2 if outline else 0)
    d.text((56, 37), txt, font=ff, fill=fg)


def draw_centered(d: ImageDraw.ImageDraw, text: str, y: int, kind: str, sz: int, fill, shadow=None) -> None:
    ff = fnt(kind, sz)
    tw = d.textlength(text, font=ff)
    x = (W - tw) * 0.5
    if shadow:
        d.text((x + 2, y + 3), text, font=ff, fill=shadow)
    d.text((x, y), text, font=ff, fill=fill)


# Precompute deterministic textures/points
_RNG = np.random.default_rng(777)
PAPER_NOISE = _RNG.normal(0, 4.5, (H, W, 1)).astype(np.float32)
STARS = [(float(_RNG.uniform(20, W - 20)), float(_RNG.uniform(20, H * 0.65)), float(_RNG.uniform(1.0, 2.5)), float(_RNG.uniform(0, 6.28))) for _ in range(90)]
BOKEH = [(float(_RNG.uniform(40, W - 40)), float(_RNG.uniform(110, H - 110)), float(_RNG.uniform(22, 68)), int(_RNG.integers(0, 3)), float(_RNG.uniform(0, 6.28))) for _ in range(24)]

# Cached backgrounds
BG01 = vgrad((7, 11, 20), (22, 24, 38), (12, 10, 14), 0.66)
BG02 = np.clip(vgrad((246, 240, 229), (242, 234, 220), (235, 225, 208), 0.5).astype(np.float32) + PAPER_NOISE, 0, 255).astype(np.uint8)
BG03 = vgrad((5, 22, 21), (10, 34, 31), (6, 16, 17), 0.60)
BG04 = np.clip(vgrad((236, 233, 224), (228, 224, 213), (218, 213, 201), 0.55).astype(np.float32) + PAPER_NOISE * 1.1, 0, 255).astype(np.uint8)
BG05 = vgrad((42, 42, 82), (168, 106, 132), (245, 190, 152), 0.58)
BG06 = np.clip(vgrad((34, 24, 18), (58, 40, 28), (24, 17, 13), 0.62).astype(np.float32) + PAPER_NOISE * 1.4, 0, 255).astype(np.uint8)
BG07 = vgrad((11, 11, 13), (18, 18, 21), (8, 8, 10), 0.65)
BG08 = vgrad((20, 22, 26), (22, 24, 29), (17, 19, 23), 0.5)
BG09 = vgrad((5, 16, 32), (8, 36, 56), (4, 12, 24), 0.55)
BG10_TOP = vgrad((16, 24, 38), (26, 38, 56), (20, 28, 40), 0.5)
BG10_BOT = vgrad((28, 19, 14), (20, 14, 10), (12, 8, 6), 0.5)


def render_style_01(t: float) -> Image.Image:
    """01 暗夜暖金·电影剪影"""
    img = Image.fromarray(BG01, "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    for x, y, r, ph in STARS:
        a = int(160 + 80 * math.sin(t * 2.2 + ph))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(245, 220, 170, a))
    hy = 480
    glow(ov, 640, hy - 20, 210, (245, 174, 82), 175)
    d.ellipse((596, hy - 64, 684, hy + 24), fill=(255, 236, 186, 245))
    d.rectangle((0, hy, W, H), fill=(12, 14, 22, 245))
    d.line((0, hy, W, hy), fill=(245, 194, 107, 210), width=2)
    for k in range(9):
        ly = hy + 18 + k * 22
        hw = 220 - k * 20 + math.sin(t * 2 + k) * 10
        d.line((640 - hw, ly, 640 + hw, ly), fill=(245, 194, 107, 165 - k * 14), width=2)
    # Solo lantern figure
    fx = 390 + t * 14
    d.polygon([(fx - 14, hy + 12), (fx + 14, hy + 12), (fx + 10, hy - 58), (fx - 10, hy - 58)], fill=(14, 16, 22, 255))
    d.ellipse((fx - 11, hy - 80, fx + 11, hy - 58), fill=(14, 16, 22, 255))
    glow(ov, fx + 22, hy - 34, 34, (245, 194, 107), 215)
    d.rounded_rectangle((fx + 18, hy - 40, fx + 26, hy - 28), radius=2, fill=(255, 240, 190, 255))
    draw_badge(d, "01", "暗夜暖金·电影剪影", (245, 194, 107, 235), (16, 20, 28, 255))
    draw_centered(d, "熬过漫长黑夜，总有微光照亮前路", 112, "zh", 42, (250, 246, 238, 255), (0, 0, 0, 140))
    draw_centered(d, "适合：深夜治愈 · 独行感悟 · 情绪反转", 170, "zh", 22, (232, 208, 172, 230))
    img.alpha_composite(ov)
    return img.convert("RGB")


def render_style_02(t: float) -> Image.Image:
    """02 日式胶片·暖米手账"""
    img = Image.fromarray(BG02, "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # Editorial double frame
    d.rectangle((28, 24, W - 28, H - 24), outline=(196, 184, 164, 210), width=2)
    d.rectangle((38, 34, W - 38, H - 34), outline=(214, 204, 188, 160), width=1)
    # Soft diagonal window sunlight beam drifting slowly
    shift = math.sin(t * 0.9) * 18
    d.polygon([(740 + shift, 34), (1080 + shift, 34), (1242, 460), (920 + shift, 686), (620 + shift, 686)], fill=(255, 248, 226, 75))
    # Polaroid / book card in center-left
    d.rounded_rectangle((115, 210, 610, 600), radius=10, fill=(252, 249, 243, 245), outline=(206, 194, 176, 220), width=2)
    d.rectangle((140, 235, 585, 505), fill=(228, 236, 232, 255))
    # Minimal tea cup + steam inside polaroid
    d.rounded_rectangle((305, 405, 420, 470), radius=16, fill=(201, 84, 59, 235))
    d.arc((405, 415, 442, 455), -90, 90, fill=(201, 84, 59, 235), width=6)
    d.line((255, 472, 470, 472), fill=(91, 122, 107, 220), width=3)
    for k in range(3):
        sx = 338 + k * 24
        pts = [(sx + math.sin(t * 2.5 + u * 4 + k) * 6, 392 - u * 65) for u in np.linspace(0, 1, 14)]
        d.line(pts, fill=(140, 156, 148, 185), width=3)
    d.text((155, 532), "23:40 · 留一盏暖灯给自己", font=fnt("zh", 24), fill=(91, 122, 107, 240))
    # Right side editorial typography
    d.text((675, 240), "把节奏慢下来，", font=fnt("zh", 48), fill=(28, 34, 43, 255))
    d.text((675, 312), "允许自己慢慢来。", font=fnt("zh", 48), fill=(201, 84, 59, 255))
    d.line((675, 396, 980, 396), fill=(196, 184, 164, 210), width=2)
    d.text((675, 422), "清透纸感 · 高级杂志排布", font=fnt("zh", 24), fill=(95, 102, 112, 235))
    d.text((675, 464), "适合：清醒语录 · 生活散文 · 温柔日常", font=fnt("zh", 22), fill=(91, 122, 107, 240))
    draw_badge(d, "02", "日式胶片·暖米手账", (28, 34, 43, 240), (248, 243, 234, 255))
    img.alpha_composite(ov)
    return img.convert("RGB")


def render_style_03(t: float) -> Image.Image:
    """03 王家卫港风·雨夜霓虹"""
    img = Image.fromarray(BG03, "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    palette = [(255, 59, 92), (255, 174, 52), (48, 216, 198)]
    for bx, by, br, ci, ph in BOKEH:
        x = (bx - t * (35 + ci * 18)) % (W + 120) - 60
        y = by + math.sin(t * 1.4 + ph) * 8
        glow(ov, x, y, br, palette[ci], 115)
    # Subway / rain window frame
    d.rounded_rectangle((120, 125, W - 120, H - 145), radius=24, outline=(36, 86, 80, 210), width=5)
    # Speeding tunnel light streaks
    for k in range(8):
        ly = 180 + k * 52
        lx = W - 140 - ((t * 520 + k * 190) % 1040)
        col = (255, 170, 51) if k % 2 == 0 else (255, 59, 92)
        d.line((lx, ly, lx + 140, ly), fill=(*col, 130), width=3)
    # Silhouette sitting by window
    d.ellipse((355, 290, 425, 360), fill=(6, 14, 15, 245))
    d.polygon([(330, 572), (460, 572), (440, 365), (345, 365)], fill=(6, 14, 15, 245))
    d.arc((355, 290, 425, 360), -50, 75, fill=(255, 86, 112, 235), width=4)
    # Cinema letterbox bars
    d.rectangle((0, 0, W, 86), fill=(4, 9, 10, 255))
    d.rectangle((0, H - 104, W, H), fill=(4, 9, 10, 255))
    draw_badge(d, "03", "王家卫港风·雨夜霓虹", (255, 59, 92, 235), (255, 255, 255, 255))
    draw_centered(d, "成年人的崩溃，往往连声音都是静音的", H - 82, "zh", 34, (255, 216, 98, 255), (0, 0, 0, 200))
    draw_centered(d, "适合：深夜地铁 · 都市孤独 · 情绪大片", 34, "zh", 20, (148, 205, 196, 220))
    img.alpha_composite(ov)
    return img.convert("RGB")


def render_style_04(t: float) -> Image.Image:
    """04 水墨留白·新中式国风"""
    img = Image.fromarray(BG04, "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # Layered distant ink mountains
    m1 = [(0, H), (0, 430), (220, 310), (460, 390), (740, 265), (1020, 355), (W, 295), (W, H)]
    d.polygon(m1, fill=(176, 178, 174, 145))
    m2 = [(0, H), (0, 510), (280, 415), (560, 495), (860, 395), (1140, 465), (W, 430), (W, H)]
    d.polygon(m2, fill=(116, 120, 120, 175))
    m3 = [(0, H), (0, 585), (340, 545), (690, 590), (1050, 530), (W, 565), (W, H)]
    d.polygon(m3, fill=(44, 48, 52, 215))
    # Pale ink mist band
    mist = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    md = ImageDraw.Draw(mist, "RGBA")
    md.rectangle((0, 460, W, 560), fill=(236, 233, 224, 155))
    mist = mist.filter(ImageFilter.GaussianBlur(radius=28))
    ov.alpha_composite(mist)
    # Lone boat drifting gently
    bx = 760 + math.sin(t * 0.8) * 28
    by = 598
    d.polygon([(bx - 65, by), (bx + 65, by), (bx + 42, by + 16), (bx - 42, by + 16)], fill=(24, 27, 31, 245))
    d.line((bx + 8, by, bx + 28, by - 46), fill=(24, 27, 31, 230), width=3)
    d.ellipse((bx - 16, by - 34, bx - 2, by - 20), fill=(24, 27, 31, 245))
    # Vermilion sun / seal stamp
    d.ellipse((950, 128, 1044, 222), fill=(184, 50, 39, 225))
    d.rounded_rectangle((1120, 130, 1170, 238), radius=6, fill=(184, 50, 39, 230))
    for i, ch in enumerate("随缘"):
        d.text((1133, 142 + i * 42), ch, font=fnt("zh", 26), fill=(246, 241, 232, 255))
    draw_badge(d, "04", "水墨留白·新中式国风", (26, 29, 33, 235), (242, 238, 228, 255))
    draw_centered(d, "人生如逆旅，聚散皆是缘", 136, "zh", 48, (26, 29, 33, 255))
    draw_centered(d, "适合：东方哲思 · 缘分释怀 · 极简意境", 204, "zh", 22, (98, 102, 104, 235))
    img.alpha_composite(ov)
    return img.convert("RGB")


def render_style_05(t: float) -> Image.Image:
    """05 莫兰迪治愈·粉蓝黄昏"""
    img = Image.fromarray(BG05, "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # Glowing pastel sun & fluffy dusk clouds
    glow(ov, 640, 420, 240, (255, 224, 182), 180)
    for i in range(9):
        cx = ((i * 180 + t * 22) % (W + 280)) - 140
        cy = 435 + (i % 3) * 28
        d.ellipse((cx - 130, cy - 42, cx + 130, cy + 52), fill=(252, 206, 188, 135))
    # Rooftop silhouette with two seated figures side by side
    d.polygon([(0, H), (0, 565), (W, 565), (W, H)], fill=(38, 34, 62, 245))
    d.line((0, 520, W, 520), fill=(62, 56, 92, 210), width=3)
    for rx in range(40, W, 90):
        d.line((rx, 520, rx, 565), fill=(62, 56, 92, 190), width=2)
    for sx, h_off in [(585, 0), (655, -8)]:
        d.ellipse((sx - 16, 488 + h_off, sx + 16, 520 + h_off), fill=(30, 26, 52, 255))
        d.polygon([(sx - 20, 568), (sx + 20, 568), (sx + 16, 520 + h_off), (sx - 16, 520 + h_off)], fill=(30, 26, 52, 255))
    # Floating golden pollen
    for x, y, r, ph in STARS[:40]:
        px = (x + t * 18) % W
        py = y + math.sin(t * 1.8 + ph) * 10
        d.ellipse((px - r, py - r, px + r, py + r), fill=(255, 240, 212, 165))
    draw_badge(d, "05", "莫兰迪治愈·粉蓝黄昏", (255, 236, 224, 230), (54, 46, 86, 255))
    draw_centered(d, "能让你安静下来的人，才是对的人", 122, "zh", 44, (255, 248, 242, 255), (42, 34, 72, 140))
    draw_centered(d, "适合：温柔爱情 · 松弛陪伴 · 治愈系文案", 182, "zh", 22, (255, 232, 218, 235))
    img.alpha_composite(ov)
    return img.convert("RGB")


def render_style_06(t: float) -> Image.Image:
    """06 复古胶片·老火车记忆"""
    img = Image.fromarray(BG06, "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # Warm sepia vignette & vintage train window
    d.rounded_rectangle((170, 160, W - 170, 580), radius=34, fill=(48, 34, 24, 210), outline=(146, 108, 76, 210), width=6)
    # Passing utility poles & warm station lamps outside window
    for k in range(5):
        px = W - 170 - ((t * 280 + k * 240) % 980)
        if 185 < px < W - 185:
            d.line((px, 166, px, 574), fill=(28, 19, 14, 175), width=5)
            glow(ov, px, 270, 52, (238, 168, 86), 130)
    # Warm curtain on left edge of window
    d.polygon([(176, 166), (295, 166), (245 + math.sin(t * 2.2) * 8, 574), (176, 574)], fill=(86, 54, 34, 225))
    # Film timestamp at bottom-right
    d.text((W - 290, H - 64), "1998 · 08 · 19", font=fnt("zh", 24), fill=(224, 138, 68, 210))
    draw_badge(d, "06", "复古胶片·火车记忆", (217, 120, 59, 235), (255, 246, 232, 255))
    draw_centered(d, "有些人的出现，只是陪你走一段夜路", 64, "zh", 42, (242, 228, 204, 255), (0, 0, 0, 170))
    draw_centered(d, "适合：亲情回忆 · 车站离别 · 怀旧叙事", H - 108, "zh", 22, (218, 188, 152, 225))
    img.alpha_composite(ov)
    return img.convert("RGB")


def render_style_07(t: float) -> Image.Image:
    """07 黑白高反差·单色点睛"""
    img = Image.fromarray(BG07, "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # Dramatic diagonal spotlight beam
    d.polygon([(480, 0), (800, 0), (960, H), (320, H)], fill=(255, 255, 255, 22))
    hy = 560
    d.line((0, hy, W, hy), fill=(110, 110, 118, 180), width=2)
    # Grayscale crowd silhouettes walking left/right
    for k, cx in enumerate([160, 270, 385, 895, 1015, 1125]):
        x = cx + math.sin(t * 1.2 + k) * 16
        d.ellipse((x - 14, hy - 125, x + 14, hy - 97), fill=(52, 52, 58, 225))
        d.polygon([(x - 18, hy), (x + 18, hy), (x + 15, hy - 94), (x - 15, hy - 94)], fill=(52, 52, 58, 225))
    # Center protagonist with the ONLY vivid crimson umbrella
    px = 640
    d.ellipse((px - 15, hy - 130, px + 15, hy - 100), fill=(242, 242, 242, 255))
    d.polygon([(px - 18, hy), (px + 18, hy), (px + 14, hy - 96), (px - 14, hy - 96)], fill=(242, 242, 242, 255))
    glow(ov, px, hy - 150, 95, (230, 57, 70), 145)
    d.pieslice((px - 76, hy - 205, px + 76, hy - 105), 180, 360, fill=(230, 57, 70, 250))
    d.line((px, hy - 155, px, hy - 95), fill=(242, 242, 242, 230), width=3)
    draw_badge(d, "07", "黑白高反差·单色点睛", (230, 57, 70, 240), (255, 255, 255, 255))
    draw_centered(d, "人群再热闹，撑伞的始终是自己", 118, "zh", 46, (245, 245, 247, 255))
    draw_centered(d, "适合：扎心金句 · 独立清醒 · 强烈情绪反差", 180, "zh", 22, (175, 175, 184, 230))
    img.alpha_composite(ov)
    return img.convert("RGB")


def render_style_08(t: float) -> Image.Image:
    """08 极简几何·包豪斯动态构成"""
    img = Image.fromarray(BG08, "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # Crisp Bauhaus architectural grid
    for gx in range(80, W, 160):
        d.line((gx, 0, gx, H), fill=(40, 44, 52, 130), width=1)
    for gy in range(80, H, 160):
        d.line((0, gy, W, gy), fill=(40, 44, 52, 130), width=1)
    # Two geometric circles orbiting / syncing smoothly
    dist = 135 - 75 * (0.5 + 0.5 * math.sin(t * 1.4))
    cy = 415
    c1x, c2x = 640 - dist, 640 + dist
    d.ellipse((c1x - 105, cy - 105, c1x + 105, cy + 105), fill=(29, 92, 255, 210))
    d.ellipse((c2x - 105, cy - 105, c2x + 105, cy + 105), fill=(242, 183, 5, 210))
    d.ellipse((c1x - 125, cy - 125, c1x + 125, cy + 125), outline=(244, 241, 234, 150), width=2)
    d.ellipse((c2x - 125, cy - 125, c2x + 125, cy + 125), outline=(244, 241, 234, 150), width=2)
    d.line((c1x, cy, c2x, cy), fill=(244, 241, 234, 230), width=3)
    draw_badge(d, "08", "极简几何·包豪斯构成", (29, 92, 255, 240), (255, 255, 255, 255))
    draw_centered(d, "各自完整，又彼此重叠", 118, "zh", 48, (244, 241, 234, 255))
    draw_centered(d, "适合：抽象隐喻 · 认知思考 · 高级设计感", 182, "zh", 22, (176, 184, 198, 230))
    img.alpha_composite(ov)
    return img.convert("RGB")


def render_style_09(t: float) -> Image.Image:
    """09 深海极光·青蓝梦境"""
    img = Image.fromarray(BG09, "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # Flowing aurora ribbons
    for band, (col, y_base, amp) in enumerate([
        ((56, 232, 208), 320, 46),
        ((124, 107, 240), 390, 38),
        ((72, 196, 255), 455, 32),
    ]):
        pts = [(x, y_base + math.sin(x * 0.006 + t * 1.4 + band) * amp + math.cos(x * 0.011 - t) * 16) for x in range(0, W + 20, 20)]
        d.line(pts, fill=(*col, 195), width=8)
        d.line([(x, y + 14) for x, y in pts], fill=(*col, 75), width=20)
    # Floating bioluminescent orbs
    for x, y, r, ph in STARS[:45]:
        py = (y - t * 28) % H
        px = x + math.sin(t * 1.5 + ph) * 14
        glow(ov, px, py, r * 6, (56, 232, 208), 95)
        d.ellipse((px - r, py - r, px + r, py + r), fill=(210, 255, 248, 225))
    draw_badge(d, "09", "深海极光·青蓝梦境", (56, 232, 208, 230), (6, 20, 34, 255))
    draw_centered(d, "允许自己安静潜入深海，再浮出水面", 118, "zh", 42, (232, 252, 250, 255), (0, 0, 0, 150))
    draw_centered(d, "适合：失眠治愈 · 孤独自由 · 冥想氛围", 178, "zh", 22, (148, 224, 222, 230))
    img.alpha_composite(ov)
    return img.convert("RGB")


def render_style_10(t: float) -> Image.Image:
    """10 双层剖面·微观生态图鉴"""
    hy = 375
    arr = np.vstack([BG10_TOP[:hy], BG10_BOT[hy:]])
    img = Image.fromarray(arr, "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # Ground horizon line
    d.line((0, hy, W, hy), fill=(247, 201, 92, 210), width=3)
    # Above ground: tiny sapling in cold night wind
    sway = math.sin(t * 3.0) * 6
    d.line((640, hy, 640 + sway, hy - 58), fill=(224, 234, 245, 240), width=4)
    d.ellipse((640 + sway - 14, hy - 74, 640 + sway + 4, hy - 56), fill=(116, 214, 168, 235))
    d.ellipse((640 + sway - 2, hy - 68, 640 + sway + 16, hy - 50), fill=(116, 214, 168, 235))
    # Below ground: glowing golden root network expanding downward!
    grow = 0.72 + 0.28 * math.sin(t * 1.1)
    glow(ov, 640, hy + 135, 190, (247, 194, 82), 115)
    branches = [
        [(640, hy), (620, hy + 65), (540, hy + 145), (430, hy + 215), (345, hy + 275)],
        [(640, hy), (662, hy + 72), (748, hy + 152), (860, hy + 225), (955, hy + 280)],
        [(640, hy), (636, hy + 90), (618, hy + 185), (590, hy + 275)],
        [(640, hy), (648, hy + 95), (685, hy + 195), (720, hy + 290)],
        [(540, hy + 145), (495, hy + 230)],
        [(748, hy + 152), (792, hy + 240)],
    ]
    for br in branches:
        pts = [(640 + (x - 640) * grow, hy + (y - hy) * grow) for x, y in br]
        d.line(pts, fill=(247, 201, 92, 235), width=4)
        for x, y in pts[1:]:
            d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=(255, 238, 178, 240))
    # Left annotations
    d.text((54, hy - 52), "地上 · 看似毫无动静", font=fnt("zh", 22), fill=(168, 188, 214, 225))
    d.text((54, hy + 24), "地下 · 根系已蔓延千里", font=fnt("zh", 22), fill=(247, 201, 92, 240))
    draw_badge(d, "10", "双层剖面·生长隐喻", (247, 201, 92, 235), (24, 18, 12, 255))
    draw_centered(d, "别急着否定自己，你只是还在扎根", 108, "zh", 44, (246, 248, 252, 255), (0, 0, 0, 150))
    draw_centered(d, "适合：低谷蓄力 · 长期主义 · 强视觉隐喻", 168, "zh", 22, (186, 202, 224, 230))
    img.alpha_composite(ov)
    return img.convert("RGB")


STYLES = [
    ("01", "暗夜暖金", render_style_01),
    ("02", "暖米手账", render_style_02),
    ("03", "港风雨夜霓虹", render_style_03),
    ("04", "新中式水墨", render_style_04),
    ("05", "莫兰迪粉蓝黄昏", render_style_05),
    ("06", "复古胶片火车", render_style_06),
    ("07", "黑白单色点睛", render_style_07),
    ("08", "包豪斯极简几何", render_style_08),
    ("09", "深海极光梦境", render_style_09),
    ("10", "双层剖面隐喻", render_style_10),
]


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    thumbs: list[Image.Image] = []

    # 1. Save 10 individual 1280x720 PNG style cards
    for code, name, fn in STYLES:
        frame = fn(2.0)
        p = OUT_DIR / f"style_{code}_{name}.png"
        frame.save(p, "PNG", optimize=True)
        thumbs.append(frame.resize((640, 360), Image.Resampling.LANCZOS))
        print(f"[PNG] {p.name}")

    # 2. Build 2x5 high-res comparison grid (1280x1800)
    grid = Image.new("RGB", (1280, 1800), (12, 14, 18))
    for i, th in enumerate(thumbs):
        col = i % 2
        row = i // 2
        grid.paste(th, (col * 640, row * 360))
    grid_path = OUT_DIR / "00_all_10_styles_grid.png"
    grid.save(grid_path, "PNG", optimize=True)
    print(f"[GRID] {grid_path}")

    # 3. Render 40s animated silent MP4 reel (4s per style)
    reel_path = OUT_DIR / "00_all_10_styles_reel.mp4"
    cmd = [
        "/opt/homebrew/bin/ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-an",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(reel_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    frames_per_style = int(SEC_PER_STYLE * FPS)
    for _, _, fn in STYLES:
        for fi in range(frames_per_style):
            t = fi / float(FPS)
            fr = fn(t)
            # Subtle 0.25s cross-fade at start/end of each style clip
            fade = min(1.0, fi / 7.5, (frames_per_style - 1 - fi) / 7.5)
            if fade < 0.999:
                arr = (np.asarray(fr, dtype=np.float32) * fade).astype(np.uint8)
                proc.stdin.write(arr.tobytes())
            else:
                proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("FFmpeg failed while rendering style demo reel")
    print(f"[REEL] {reel_path} ({reel_path.stat().st_size / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
