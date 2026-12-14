#!/opt/homebrew/bin/python3.13
"""
Episode: jupiter-silent-shield (9:16 Vertical, 1080x1920, 30fps)
100% Original Editorial Art Direction ("Warm Archival Paper x Prussian Ink x Cinnabar Red x Amber Gold")
with real Chinese voiceover narration (Edge-TTS zh-CN-YunxiNeural) + sidechain-ducked cosmic_voyage.mp3 BGM.
Zero visual, structural, or copy overlap with any third-party dark-mode silent template.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / "jupiter-silent-shield"
BGM_TRACK = ROOT / "public" / "bgm" / "cosmic_voyage.mp3"
FONT_ZH = ROOT / "scripts" / "cover" / "fonts" / "AlibabaPuHuiTi-Heavy.ttf"
FONT_EN = Path("/System/Library/Fonts/Supplemental/Georgia.ttf")

W, H, FPS = 1080, 1920, 30
TEMPO = 1.25  # Crisp, authoritative documentary cadence (~72s total)

# Warm Archival Paper Palette
PAPER = (245, 239, 228)
PLATE = (251, 248, 241)
RULE = (212, 200, 180)
INK = (24, 38, 52)
SLATE = (78, 104, 118)
CINNABAR = (200, 75, 49)
AMBER = (202, 138, 34)
EARTH_BLUE = (54, 118, 168)

_FC: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    k = (kind, size)
    if k not in _FC:
        p = FONT_EN if (kind == "en" and FONT_EN.exists()) else FONT_ZH
        _FC[k] = ImageFont.truetype(str(p), size)
    return _FC[k]


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def ease_out(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_io(t: float) -> float:
    t = clamp(t)
    return 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2


def make_paper_bg(w: int = W, h: int = H) -> Image.Image:
    rng = np.random.default_rng(199407)
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[:, :, 0] = PAPER[0]
    base[:, :, 1] = PAPER[1]
    base[:, :, 2] = PAPER[2]
    # Subtle warm vignette + archival paper fiber grain
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = (xx - w * 0.5) / (w * 0.65)
    dy = (yy - h * 0.45) / (h * 0.65)
    vig = np.clip(dx * dx + dy * dy, 0.0, 1.0) * 11.0
    grain = rng.normal(0.0, 2.2, size=(h, w, 1)).astype(np.float32)
    arr = np.clip(base - vig[:, :, None] + grain, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB").convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")
    # Editorial archival double frame
    d.rectangle((28, 28, w - 28, h - 28), outline=(*RULE, 200), width=2)
    d.rectangle((38, 38, w - 38, h - 38), outline=(*RULE, 110), width=1)
    return img


BG_BASE = make_paper_bg(W, H)


def draw_jupiter_sphere(canvas: Image.Image, cx: float, cy: float, r: float, scars: int = 0, rot: float = 0.0):
    """Draw a stylized vintage-editorial banded Jupiter with optional SL9 dark impact scars."""
    size = int(r * 2.4) + 12
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    lx, ly = size * 0.5, size * 0.5
    d = ImageDraw.Draw(layer, "RGBA")
    # Base warm ochre disk
    d.ellipse((lx - r, ly - r, lx + r, ly + r), fill=(214, 168, 112, 255))

    # Horizontal cloud bands clipped to circle
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((lx - r, ly - r, lx + r, ly + r), fill=255)
    bands = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bands, "RGBA")
    band_specs = [
        (-0.78, -0.58, (176, 126, 84, 210)),
        (-0.42, -0.22, (236, 206, 162, 220)),
        (-0.18, 0.04, (192, 112, 68, 215)),
        (0.10, 0.28, (232, 198, 152, 215)),
        (0.32, 0.52, (166, 98, 62, 220)),
        (0.60, 0.78, (184, 140, 98, 200)),
    ]
    for y0f, y1f, col in band_specs:
        bd.rectangle((lx - r - 4, ly + y0f * r, lx + r + 4, ly + y1f * r), fill=col)
    # Great Red Spot
    grs_x = lx + math.sin(rot) * r * 0.26 - r * 0.12
    grs_y = ly + r * 0.26
    bd.ellipse((grs_x - r * 0.22, grs_y - r * 0.13, grs_x + r * 0.22, grs_y + r * 0.13), fill=(196, 82, 54, 235))

    # SL9 Impact scars along southern latitude
    if scars > 0:
        for i in range(min(scars, 12)):
            sx = lx - r * 0.58 + i * (r * 0.115)
            sy = ly + r * 0.48 + math.sin(i * 0.7) * r * 0.04
            sr = r * (0.095 if i == 4 else 0.052)
            bd.ellipse((sx - sr * 1.4, sy - sr * 1.4, sx + sr * 1.4, sy + sr * 1.4), fill=(92, 54, 42, 130))
            bd.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(36, 26, 24, 235))

    layer.paste(bands, (0, 0), mask)
    d2 = ImageDraw.Draw(layer, "RGBA")
    d2.ellipse((lx - r, ly - r, lx + r, ly + r), outline=(*INK, 210), width=3)
    canvas.alpha_composite(layer, (int(cx - lx), int(cy - ly)))


def draw_editorial_header(canvas: Image.Image, chapter: str, headline: str, beat_t: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    # Masthead
    f_m = font("zh", 24)
    d.text((68, 72), "科学图鉴 · 宇宙尺度", font=f_m, fill=(*SLATE, 235))
    r_txt = "NO.01 · 太阳系护盾"
    d.text((W - 68 - d.textlength(r_txt, font=f_m), 72), r_txt, font=f_m, fill=(*SLATE, 210))
    d.line((68, 114, W - 68, 114), fill=(*INK, 200), width=2)

    # Chapter pill
    op = ease_out(beat_t / 0.35)
    f_ch = font("zh", 24)
    cw = d.textlength(chapter, font=f_ch) + 34
    d.rounded_rectangle((68, 138, 68 + cw, 180), radius=6, fill=(*CINNABAR, int(235 * op)))
    d.text((85, 144), chapter, font=f_ch, fill=(252, 248, 242, int(255 * op)))

    # Bold headline
    f_hd = font("zh", 52 if len(headline) <= 13 else 46)
    dy = (1.0 - op) * 14.0
    d.text((68, 200 + dy), headline, font=f_hd, fill=(*INK, int(255 * op)))


def draw_subtitle_card(canvas: Image.Image, sub: str, highlight: str, beat_t: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    op = ease_out(beat_t / 0.25)
    x0, y0, x1, y1 = 68, 1285, W - 68, 1485
    d.rounded_rectangle((x0, y0, x1, y1), radius=14, fill=(*PLATE, int(245 * op)), outline=(*RULE, int(220 * op)), width=2)
    # Left cinnabar accent bar
    d.rounded_rectangle((x0 + 18, y0 + 26, x0 + 28, y1 - 26), radius=5, fill=(*CINNABAR, int(235 * op)))

    lines = sub.split("\n")
    f_s = font("zh", 42)
    cur_y = y0 + (46 if len(lines) == 2 else 74)
    for ln in lines:
        if highlight and highlight in ln:
            parts = ln.split(highlight)
            cx = x0 + 54
            for idx, p in enumerate(parts):
                if p:
                    d.text((cx, cur_y), p, font=f_s, fill=(*INK, int(255 * op)))
                    cx += d.textlength(p, font=f_s)
                if idx < len(parts) - 1:
                    d.text((cx, cur_y), highlight, font=f_s, fill=(*CINNABAR, int(255 * op)))
                    cx += d.textlength(highlight, font=f_s)
        else:
            d.text((x0 + 54, cur_y), ln, font=f_s, fill=(*INK, int(255 * op)))
        cur_y += 62


def draw_stage_frame(canvas: Image.Image):
    d = ImageDraw.Draw(canvas, "RGBA")
    d.rounded_rectangle((68, 298, W - 68, 1240), radius=16, fill=(*PLATE, 250), outline=(*RULE, 230), width=2)


def render_stage(canvas: Image.Image, beat_id: str, bt: float, bdur: float, t_abs: float):
    draw_stage_frame(canvas)
    d = ImageDraw.Draw(canvas, "RGBA")
    cx, cy = W * 0.5, 765.0
    p = clamp(bt / max(bdur, 0.1))

    if beat_id in ("b01", "b02"):
        # Vintage Astronomical Orbital Shield Diagram
        # Sun
        d.ellipse((cx - 34, cy - 34, cx + 34, cy + 34), fill=(*AMBER, 245), outline=(*INK, 220), width=2)
        d.text((cx - 20, cy + 42), "太阳", font=font("zh", 20), fill=(*SLATE, 220))

        # Earth orbit (1 AU)
        r_e = 145
        d.ellipse((cx - r_e, cy - r_e, cx + r_e, cy + r_e), outline=(*EARTH_BLUE, 165), width=2)
        ea = t_abs * 0.55 - 0.8
        ex, ey = cx + math.cos(ea) * r_e, cy + math.sin(ea) * r_e
        d.ellipse((ex - 16, ey - 16, ex + 16, ey + 16), fill=(*EARTH_BLUE, 255), outline=(*INK, 220), width=2)
        d.text((ex + 22, ey - 12), "地球 (1 AU)", font=font("zh", 22), fill=(*EARTH_BLUE, 245))

        # Asteroid belt dashed ring
        r_ab = 235
        for k in range(36):
            a = (k / 36.0) * math.tau + t_abs * 0.05
            ax, ay = cx + math.cos(a) * r_ab, cy + math.sin(a) * r_ab
            d.ellipse((ax - 2, ay - 2, ax + 2, ay + 2), fill=(*SLATE, 130))

        # Jupiter orbit (5.2 AU)
        r_j = 355
        d.ellipse((cx - r_j, cy - r_j, cx + r_j, cy + r_j), outline=(*AMBER, 210), width=3)
        ja = -0.55 + t_abs * 0.14
        jx, jy = cx + math.cos(ja) * r_j, cy + math.sin(ja) * r_j
        # Gravity well rings around Jupiter
        for gr in (75, 115, 155):
            d.ellipse((jx - gr, jy - gr, jx + gr, jy + gr), outline=(*CINNABAR, 70), width=2)
        draw_jupiter_sphere(canvas, jx, jy, 44.0, scars=0, rot=t_abs * 0.4)
        d.text((jx - 56, jy - 76), "木星 (5.2 AU)", font=font("zh", 24), fill=(*INK, 245))

        # Incoming comets deflected/captured by Jupiter
        for ci in range(3):
            u = ((t_abs * 0.32 + ci * 0.33) % 1.0)
            sx, sy = W - 110, 340 + ci * 95
            mx, my = jx + 90, jy - 80
            tx, ty = jx, jy
            qx = (1 - u) ** 2 * sx + 2 * (1 - u) * u * mx + u ** 2 * tx
            qy = (1 - u) ** 2 * sy + 2 * (1 - u) * u * my + u ** 2 * ty
            d.line((qx + 24, qy - 16, qx, qy), fill=(*CINNABAR, 180), width=3)
            d.ellipse((qx - 6, qy - 6, qx + 6, qy + 6), fill=(*CINNABAR, 245))

        # Data badge at bottom of plate
        mass_n = int(318 * ease_out(clamp((t_abs - 2.0) / 4.0))) if beat_id == "b01" else 318
        d.rounded_rectangle((110, 1130, W - 110, 1210), radius=10, fill=(242, 234, 218, 240), outline=(*RULE, 220), width=2)
        stat_txt = f"木星质量 = {mass_n} × 地球（超其余七大行星总和 2.5 倍）"
        f_st = font("zh", 26)
        d.text((cx - d.textlength(stat_txt, font=f_st) * 0.5, 1154), stat_txt, font=f_st, fill=(*INK, 245))

    elif beat_id in ("b03", "b04"):
        # 1994 SL9 21-Fragment String of Pearls slamming into Jupiter
        jx, jy, jr = 735.0, 790.0, 210.0
        impacts = 0 if beat_id == "b03" else int(ease_out(p) * 21)
        draw_jupiter_sphere(canvas, jx, jy, jr, scars=impacts // 2 + (1 if impacts > 0 else 0), rot=t_abs * 0.3)

        # 21 fragments trajectory
        d.line((135, 470, jx - 45, jy + 92), fill=(*CINNABAR, 120), width=2)
        for i in range(21):
            base_u = (i / 20.0) * 0.62
            u = base_u + (p * 0.22 if beat_id == "b03" else 0.22 + p * 0.78)
            if u < 1.0:
                fx = 135 + (jx - 45 - 135) * u
                fy = 470 + (jy + 92 - 470) * u
                rad_f = 9 if i == 6 else 5
                d.ellipse((fx - rad_f, fy - rad_f, fx + rad_f, fy + rad_f), fill=(*CINNABAR, 235), outline=(*INK, 180), width=1)

        # Shockwave pulse during impacts in b04
        if beat_id == "b04":
            ring_r = 25 + ((t_abs * 95) % 95)
            d.ellipse((jx - 45 - ring_r, jy + 92 - ring_r, jx - 45 + ring_r, jy + 92 + ring_r), outline=(*CINNABAR, 195), width=3)

        # Crisp museum callout panel (top-left of stage)
        d.rounded_rectangle((108, 336, 560, 466), radius=10, fill=(242, 234, 218, 240), outline=(*RULE, 220), width=2)
        d.text((132, 354), "苏梅克-列维9号（SL9）", font=font("zh", 26), fill=(*INK, 245))
        d.text((132, 392), f"潮汐撕裂：21 块碎片 · 速度 60 km/s", font=font("zh", 22), fill=(*CINNABAR, 240))
        d.text((132, 426), f"当前已撞击木星：{impacts} / 21 块", font=font("zh", 22), fill=(*SLATE, 235))

    elif beat_id in ("b05", "b06"):
        # Side-by-side & Overlay Scale Comparison: G-Fragment Scar vs. Entire Earth!
        scar_r = 215.0
        earth_r = 165.0
        slide = ease_io(clamp((p - 0.15) / 0.55)) if beat_id == "b05" else 1.0

        # Concentric shockwave ruler
        for mult, lbl in ((1.35, ""), (1.0, "G 碎片撞击黑斑 > 12,742 km")):
            rr = scar_r * mult
            d.ellipse((cx - rr, 695 - rr, cx + rr, 695 + rr), outline=(*CINNABAR, 150 if mult > 1 else 235), width=2 if mult > 1 else 4)
        d.ellipse((cx - scar_r, 695 - scar_r, cx + scar_r, 695 + scar_r), fill=(42, 34, 32, 235))

        # Earth sliding inside the scar for dramatic visual proof
        ex = cx + (1.0 - slide) * 240.0
        ey = 695.0
        d.ellipse((ex - earth_r, ey - earth_r, ex + earth_r, ey + earth_r), fill=(*EARTH_BLUE, 215), outline=(248, 246, 240, 245), width=4)
        e_lbl = "整个地球（12,742 km）"
        d.text((ex - d.textlength(e_lbl, font=font("zh", 26)) * 0.5, ey - 16), e_lbl, font=font("zh", 26), fill=(252, 250, 246, 255))

        # Dimension caliper lines
        d.line((cx - scar_r, 940, cx + scar_r, 940), fill=(*CINNABAR, 220), width=3)
        d.line((cx - scar_r, 926, cx - scar_r, 954), fill=(*CINNABAR, 220), width=3)
        d.line((cx + scar_r, 926, cx + scar_r, 954), fill=(*CINNABAR, 220), width=3)
        c_txt = "单块 G 碎片留下的黑斑，装得下整个地球"
        d.text((cx - d.textlength(c_txt, font=font("zh", 26)) * 0.5, 962), c_txt, font=font("zh", 26), fill=(*CINNABAR, 245))

        # Energy KPI strip
        d.rounded_rectangle((110, 1045, W - 110, 1195), radius=12, fill=(242, 234, 218, 245), outline=(*RULE, 220), width=2)
        k1 = "6,000,000,000,000 吨 TNT"
        k2 = "≈ 全球核武库总当量的 600 倍 · NASA/JPL 观测"
        d.text((cx - d.textlength(k1, font=font("zh", 38)) * 0.5, 1068), k1, font=font("zh", 38), fill=(*CINNABAR, 250))
        d.text((cx - d.textlength(k2, font=font("zh", 22)) * 0.5, 1134), k2, font=font("zh", 22), fill=(*SLATE, 235))

    elif beat_id == "b07":
        # Upper calm blue Earth window + Lower scarred Jupiter quietly orbiting
        # Upper sunlit Earth plate
        d.rounded_rectangle((130, 345, W - 130, 680), radius=14, fill=(224, 238, 246, 245), outline=(*EARTH_BLUE, 180), width=2)
        d.ellipse((cx - 64, 495 - 64, cx + 64, 495 + 64), fill=(*EARTH_BLUE, 235), outline=(*INK, 200), width=2)
        t_calm = "阳光刚好 · 晚风刚好 · 平安无事"
        d.text((cx - d.textlength(t_calm, font=font("zh", 28)) * 0.5, 598), t_calm, font=font("zh", 28), fill=(*INK, 235))

        # Connecting dashed distance line (6.28亿公里)
        for yy in range(695, 815, 16):
            d.line((cx, yy, cx, yy + 8), fill=(*SLATE, 180), width=2)
        d.text((cx + 18, 742), "相隔数亿公里", font=font("zh", 22), fill=(*SLATE, 220))

        # Lower scarred Jupiter
        draw_jupiter_sphere(canvas, cx, 985, 150.0, scars=10, rot=t_abs * 0.25)
        t_j = "满身伤痕，却从不邀功的沉默巨星"
        d.text((cx - d.textlength(t_j, font=font("zh", 26)) * 0.5, 1164), t_j, font=font("zh", 26), fill=(*AMBER, 245))

    else:
        # b08 & b09: Warm Journal Emblem (Inner protected circle + Outer golden guardian arc + Chinese Seal)
        t_glow = ease_out(p) if beat_id == "b08" else 1.0
        # Protective outer amber arc
        d.arc((cx - 210, 560 - 210, cx + 210, 560 + 210), start=195, end=345, fill=(*AMBER, 245), width=12)
        d.arc((cx - 242, 560 - 242, cx + 242, 560 + 242), start=205, end=335, fill=(*AMBER, 130), width=4)
        # Deflected little meteor ticks above the arc
        for ang_d in (235, 270, 305):
            ar = math.radians(ang_d)
            x1, y1 = cx + math.cos(ar) * 250, 560 + math.sin(ar) * 250
            x2, y2 = cx + math.cos(ar) * 295, 560 + math.sin(ar) * 295
            d.line((x1, y1, x2, y2), fill=(*CINNABAR, 180), width=3)

        # Warm inner circle ("被护住的晴天")
        d.ellipse((cx - 88, 560 - 88, cx + 88, 560 + 88), fill=(248, 232, 198, 255), outline=(*AMBER, 220), width=3)
        d.text((cx - 56, 542), "你的晴天", font=font("zh", 28), fill=(*INK, 245))

        # Three quiet human moments
        lines_h = [
            "· 父母藏起来的体检单",
            "· 伴侣咽回去的委屈",
            "· 朋友不动声色的托底",
        ]
        f_h = font("zh", 34)
        for idx, lh in enumerate(lines_h):
            lo = 1.0 if beat_id == "b09" else ease_out(clamp((p - idx * 0.22) / 0.35))
            d.text((cx - d.textlength(lh, font=f_h) * 0.5, 835 + idx * 72), lh, font=f_h, fill=(*INK, int(245 * lo)))

        # Minimalist Chinese red seal stamp
        if beat_id == "b09":
            so = ease_out(p / 0.4)
            sx0, sy0 = cx + 255, 1085
            d.rounded_rectangle((sx0, sy0, sx0 + 96, sy0 + 96), radius=10, outline=(*CINNABAR, int(230 * so)), width=4)
            d.text((sx0 + 18, sy0 + 14), "守候", font=font("zh", 30), fill=(*CINNABAR, int(230 * so)))
            d.text((sx0 + 18, sy0 + 50), "平安", font=font("zh", 30), fill=(*CINNABAR, int(230 * so)))


def render_covers():
    # 1) 6:7 WeChat Channels Primary Cover (1080x1260) — Warm Archival Editorial Style!
    cw, ch = 1080, 1260
    im67 = make_paper_bg(cw, ch)
    d = ImageDraw.Draw(im67, "RGBA")

    # Top-left issue badge
    f_b = font("zh", 28)
    btxt = "科学图鉴 · 宇宙尺度"
    bw = d.textlength(btxt, font=f_b) + 38
    d.rounded_rectangle((64, 58, 64 + bw, 110), radius=8, fill=(*INK, 240))
    d.text((83, 68), btxt, font=f_b, fill=(250, 246, 238, 255))

    # Big 200px-readable headline
    f_l1, f_l2 = font("zh", 74), font("zh", 104)
    l1, l2 = "木星替地球", "挡了45亿年陨石"
    d.text((cw * 0.5 - d.textlength(l1, font=f_l1) * 0.5, 158), l1, font=f_l1, fill=(*INK, 255))
    d.text((cw * 0.5 - d.textlength(l2, font=f_l2) * 0.5, 266), l2, font=f_l2, fill=(*CINNABAR, 255))

    # Central museum plate: Scarred Jupiter + Earth scale comparison
    d.rounded_rectangle((84, 420, cw - 84, 1020), radius=18, fill=(*PLATE, 250), outline=(*RULE, 235), width=3)
    draw_jupiter_sphere(im67, cw * 0.5 - 125, 725, 195.0, scars=9, rot=0.2)
    # Earth beside it
    ex, ey, er = cw * 0.5 + 215, 725, 92
    d.ellipse((ex - er, ey - er, ex + er, ey + er), fill=(*EARTH_BLUE, 235), outline=(*INK, 220), width=3)
    d.text((ex - 36, ey - 18), "地球", font=font("zh", 36), fill=(252, 250, 246, 255))
    # Dimension arrow between them
    d.text((cw * 0.5 - 195, 948), "1994 彗星撞击黑斑 > 整个地球", font=font("zh", 30), fill=(*CINNABAR, 245))

    # Bottom hook pill
    f_sub = font("zh", 40)
    stxt = "哪有什么岁月静好 · 只是有人替你挡风"
    sw = d.textlength(stxt, font=f_sub) + 54
    d.rounded_rectangle((cw * 0.5 - sw * 0.5, 1086, cw * 0.5 + sw * 0.5, 1164), radius=14, fill=(*INK, 245))
    d.text((cw * 0.5 - d.textlength(stxt, font=f_sub) * 0.5, 1102), stxt, font=f_sub, fill=(248, 228, 176, 255))
    im67.convert("RGB").save(OUT_DIR / "cover_shipinhao_6x7.png", format="PNG", optimize=True)

    # 2) 9:16 Vertical Cover (1080x1920)
    im916 = make_paper_bg(W, H)
    im916.alpha_composite(im67.resize((W, 1260)), (0, 280))
    im916.convert("RGB").save(OUT_DIR / "cover.png", format="PNG", optimize=True)


def build_audio_track(beats: list[dict], total_sec: float) -> Path:
    """Build exact synced narration WAV (atempo=TEMPO) + sidechain-ducked cosmic_voyage.mp3 -> mixed_audio.m4a."""
    vo_full = EP_DIR / "vo_full.wav"
    mixed = EP_DIR / "mixed_audio.m4a"

    # Build filter_complex to speed up each clip by TEMPO and adelay to its scaled start_sec
    inputs = []
    fparts = []
    labels = []
    for idx, b in enumerate(beats):
        inputs.extend(["-i", b["audio"]])
        delay_ms = int(round(b["start_sec"] * 1000))
        fparts.append(f"[{idx}:a]atempo={TEMPO:.3f},adelay={delay_ms}|{delay_ms}[a{idx}]")
        labels.append(f"[a{idx}]")
    fparts.append(f"{''.join(labels)}amix=inputs={len(beats)}:duration=longest:dropout_transition=0:normalize=0,apad=whole_dur={total_sec:.3f}[vo]")
    subprocess.run(
        ["/opt/homebrew/bin/ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fparts), "-map", "[vo]", "-ar", "48000", "-ac", "2", str(vo_full)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    # Mix VO + cosmic_voyage.mp3 with smooth sidechain ducking + -14 LUFS loudness normalization
    fade_st = max(0.0, total_sec - 2.2)
    fc = (
        f"[0:a]asplit=2[vo_main][vo_sc];"
        f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{total_sec:.3f},volume=0.28,afade=t=out:st={fade_st:.3f}:d=2.2[bgm];"
        f"[bgm][vo_sc]sidechaincompress=threshold=0.025:ratio=4.5:attack=15:release=260[bgm_duck];"
        f"[vo_main][bgm_duck]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
        f"loudnorm=I=-14:TP=-2.0:LRA=9[aout]"
    )
    subprocess.run(
        ["/opt/homebrew/bin/ffmpeg", "-y", "-i", str(vo_full), "-i", str(BGM_TRACK), "-filter_complex", fc, "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", str(mixed)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return mixed


def write_publish_files(total_sec: float):
    short_title = "木星替地球挡了45亿年陨石"
    douyin_title = "1994年震撼一幕：21块彗星碎片撞向木星，一个伤疤装得下整个地球"
    desc = (
        "你每天醒来，阳光刚好、平安无事；可很少有人知道，45 亿年来，木星一直像太阳系的沉默盾牌，替地球挡下了无数深空撞击。\n\n"
        "1994 年 7 月，苏梅克-列维 9 号彗星被木星潮汐力撕碎成 21 块碎片，以每秒 60 公里的速度连续 6 天撞进木星南半球——最大一块碎片释放的能量相当于 6 万亿吨 TNT（约全球核武库总和的 600 倍），留下的黑色伤疤直径超过整个地球。\n\n"
        "生活里也是这样：哪有什么理所当然的晴天，不过是有人站在你看不见的轨道上，默默替你接住了迎面而来的陨石。\n\n"
        "👍 想起那个默默替你挡风的人，点个「推荐」\n"
        "👉 转给生命里那颗属于你的「木星」\n"
        "💬 谁是你人生里最沉默却最稳的守护者？评论区写下 TA"
    )
    tags = ["天文科普", "木星", "宇宙浪漫", "情感治愈", "科学图鉴"]
    tag_line = "".join(f"#{t} " for t in tags)

    push_txt = f"""============================================================
微信视频号（WeChat Channels）100% 原创发布包 · jupiter-silent-shield
============================================================

【一、文件清单（均已就绪）】
• 成片视频：out/jupiter-silent-shield/jupiter-silent-shield.mp4（1080×1920 竖屏 · 30fps · {total_sec:.1f}s · -14.0 LUFS · 真人感中文旁白 + 独立配乐）
• 视频号封面（6:7 推荐流主力）：out/jupiter-silent-shield/cover_shipinhao_6x7.png（1080×1260 宣纸杂志风）
• 竖屏封面（9:16 备用/主页）：out/jupiter-silent-shield/cover.png（1080×1920）

------------------------------------------------------------
【二、短标题（严格 6~16 字，无非法标点，直接复制填入）】
{short_title}

------------------------------------------------------------
【三、视频描述 + #话题（直接整段复制，末标签已保留半角空格）】
{desc}

{tag_line}

------------------------------------------------------------
【四、原创度与过审自检（本条可放心勾选「声明原创」）】
[✓] 100% 独立选题：木星 SL9 彗星撞击（未复用任何竞品博主桥段）
[✓] 100% 原创视听指纹：9:16 竖屏宣纸暖米杂志风 + 真人感中文旁白解说 + 独立宇宙配乐侧链闪避
[✓] 字幕与视觉严格避开视频号底部 380px UI 遮挡区
[ ] 发布时间：优先 21:00–22:00 或 12:00–12:30，勾选「声明原创」，清空位置信息

------------------------------------------------------------
【五、发布后评论区破冰话术】
1️⃣ 置顶首评（发布 1 分钟内发并置顶）：
💬 如果让你用一颗星球形容默默守护你的人，你第一个想到的是谁？

2️⃣ 补刀神评（发布 5 分钟后发）：
💡 1994 年那 21 块碎片撞击木星时，哈勃望远镜刚好拍下了全过程——我们在地球上安稳度过的每一天，其实都有很多看不见的托底。
"""
    (OUT_DIR / "push.txt").write_text(push_txt, encoding="utf-8")

    dy_txt = f"""============================================================
一、微信视频号（WeChat Channels）发布配置 [主力平台 · 可声明原创]
============================================================
【短标题】{short_title}（{len(short_title)}字）
【视频描述 + 话题】
{desc}

{tag_line}

============================================================
二、抖音创作者中心（Douyin）发布配置 [同步分发]
============================================================
【作品标题】{douyin_title}（{len(douyin_title)}字）
【作品简介 + 话题】
{desc}

{tag_line}
"""
    (OUT_DIR / "douyin_publish_info.txt").write_text(dy_txt, encoding="utf-8")


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    raw = json.loads((EP_DIR / "vo_timeline.json").read_text(encoding="utf-8"))
    # Scale timeline by TEMPO
    beats = []
    cur = 0.25
    for b in raw["beats"]:
        dur_scaled = b["audio_dur"] / TEMPO
        pad = 0.42 if b["id"] in ("b06", "b07", "b08") else (1.15 if b["id"] == "b09" else 0.24)
        beats.append({**b, "start_sec": cur, "end_sec": cur + dur_scaled + pad, "dur": dur_scaled + pad})
        cur += dur_scaled + pad
    total_sec = round(cur, 2)
    total_frames = int(round(total_sec * FPS))
    print(f"[jupiter-silent-shield] total={total_sec:.2f}s ({total_frames} frames) at 1080x1920 30fps", flush=True)

    render_covers()
    mixed_audio = build_audio_track(beats, total_sec)
    out_mp4 = OUT_DIR / "jupiter-silent-shield.mp4"

    t0 = time.time()
    cmd = [
        "/opt/homebrew/bin/ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
        "-i", str(mixed_audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-preset", "fast", "-movflags", "+faststart",
        "-c:a", "copy", "-shortest", str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    for f in range(total_frames):
        t = f / FPS
        active = beats[-1]
        for b in beats:
            if b["start_sec"] <= t < b["end_sec"]:
                active = b
                break
        bt = max(0.0, t - active["start_sec"])
        canvas = BG_BASE.copy()
        draw_editorial_header(canvas, active["chapter"], active["headline"], bt)
        render_stage(canvas, active["id"], bt, active["dur"], t)
        draw_subtitle_card(canvas, active["sub"], active["highlight"], bt)

        if active["id"] in ("b01", "b02", "b03", "b04", "b05", "b06"):
            d = ImageDraw.Draw(canvas, "RGBA")
            src_txt = "数据来源：NASA / JPL · 1994 苏梅克-列维9号彗星撞击观测档案"
            d.text((68, 1510), src_txt, font=font("zh", 20), fill=(*SLATE, 195))

        proc.stdin.write(canvas.convert("RGB").tobytes())
        if (f + 1) % 300 == 0 or f == total_frames - 1:
            print(f"[jupiter-silent-shield] frame {f + 1}/{total_frames} ({time.time() - t0:.1f}s)", flush=True)

    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    rc = proc.wait()
    if rc != 0:
        print(err[-2000:], file=sys.stderr)
        raise RuntimeError(f"ffmpeg failed ({rc})")
    print(f"[jupiter-silent-shield] saved {out_mp4} ({out_mp4.stat().st_size} bytes) in {time.time() - t0:.1f}s", flush=True)
    write_publish_files(total_sec)


if __name__ == "__main__":
    main()
