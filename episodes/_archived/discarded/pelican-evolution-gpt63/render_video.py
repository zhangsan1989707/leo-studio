#!/usr/bin/env python3
"""
High-craft 9:16 vertical (1080x1920 @ 30fps) beat-synced motion-graphics renderer
for '鹈鹕骑车动画大模型演变史！GPT-6.3 Astra登顶'.
Uses multiprocessing Pillow vector/alpha compositing + NumPy audio mixing + FFmpeg H.264 encoding.
"""
import json
import math
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/leo-studio")
EP_SLUG = "pelican-evolution-gpt63"
TIMELINE_PATH = ROOT / "src" / "pelican" / "timeline.json"
OUT_DIR = ROOT / "out" / EP_SLUG
OUT_DIR.mkdir(parents=True, exist_ok=True)

FFMPEG = "/opt/homebrew/bin/ffmpeg"
FONT_DISPLAY = str(ROOT / "scripts/cover/fonts/YouSheBiaoTiHei.ttf")
FONT_HEAVY = str(ROOT / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf")
FONT_MONO = "/System/Library/Fonts/Menlo.ttc"
if not os.path.exists(FONT_MONO):
    FONT_MONO = FONT_HEAVY

W, H = 1080, 1920
FPS = 30

# Load timeline globally for worker processes
with open(TIMELINE_PATH, "r", encoding="utf-8") as f:
    TL = json.load(f)

BEAT_FRAMES = TL["beatFrames"]
ENERGY_CURVE = TL["energyCurve"]
SCENES = TL["scenes"]
TOTAL_FRAMES = TL["totalDurationInFrames"]

# Font cache per worker
_FONTS = {}


def get_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    key = (path, size)
    if key not in _FONTS:
        _FONTS[key] = ImageFont.truetype(path, size)
    return _FONTS[key]


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def ease_out_back(t: float) -> float:
    t = clamp(t, 0.0, 1.0)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def ease_out_cubic(t: float) -> float:
    t = clamp(t, 0.0, 1.0)
    return 1.0 - (1.0 - t) ** 3


def get_beat_pulse(global_frame: int) -> tuple[float, float]:
    dist = 999
    for b in BEAT_FRAMES:
        d = global_frame - b
        if 0 <= d < dist:
            dist = d
        if b > global_frame:
            break
    pulse = math.exp(-dist * 0.36) if dist <= 10 else 0.0
    energy = ENERGY_CURVE[min(global_frame, len(ENERGY_CURVE) - 1)] if ENERGY_CURVE else 0.5
    return pulse, energy


def draw_centered_text(draw: ImageDraw.ImageDraw, cx: float, y: float, text: str, font, fill, stroke_width=0, stroke_fill=(0, 0, 0)):
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
    tw = bbox[2] - bbox[0]
    draw.text((cx - tw / 2, y), text, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=stroke_fill)


def draw_rounded_box(draw: ImageDraw.ImageDraw, box, radius, fill=None, outline=None, width=2):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


# =============================================================================
# 4-ERA PROCEDURAL ANIMATED PELICAN-ON-A-BICYCLE RENDERERS
# =============================================================================

def draw_pelican_2024(img: Image.Image, box, variant: str, frame: int, beat_pulse: float):
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    draw = ImageDraw.Draw(img, "RGBA")
    draw_rounded_box(draw, box, 18, fill=(11, 16, 32, 255), outline=(71, 85, 105, 120), width=2)

    # Blueprint grid
    step = max(24, int(bw / 14))
    for gx in range(int(x0) + step, int(x1), step):
        draw.line([(gx, y0 + 4), (gx, y1 - 4)], fill=(255, 255, 255, 16), width=1)
    for gy in range(int(y0) + step, int(y1), step):
        draw.line([(x0 + 4, gy), (x1 - 4, gy)], fill=(255, 255, 255, 16), width=1)

    s = min(bw / 420.0, bh / 300.0)
    sx = sy = s
    ox = x0 + (bw - 420.0 * s) / 2.0
    oy = y0 + (bh - 300.0 * s) / 2.0

    def pt(px, py):
        return (ox + px * s, oy + py * s)

    wobble = math.sin(frame * 0.16) * 5.0
    jitter = math.sin(frame * 0.35) * 4.0 if variant == "llama3" else 0.0
    f_mono = get_font(FONT_MONO, max(14, int(15 * sx)))

    if variant == "gpt4o":
        # Detached floating wheels
        r1 = 38 * sx
        c1 = pt(95, 230 + wobble * 0.4)
        draw.ellipse([c1[0] - r1, c1[1] - r1, c1[0] + r1, c1[1] + r1], outline=(96, 165, 250, 255), width=max(3, int(5 * sx)))
        r2 = 44 * sx
        c2 = pt(325, 192 - wobble * 0.3)
        draw.ellipse([c2[0] - r2, c2[1] - r2, c2[0] + r2, c2[1] + r2], outline=(96, 165, 250, 255), width=max(3, int(5 * sx)))
        # Broken frame
        draw.line([pt(120, 210), pt(220, 155), pt(290, 220)], fill=(248, 113, 113, 255), width=max(3, int(5 * sx)))
        # Floating oval bird
        draw.ellipse([*pt(138, 72 + wobble * 0.5), *pt(254, 140 + wobble * 0.5)], fill=(226, 232, 240, 240))
        draw.ellipse([*pt(228, 56 + wobble * 0.5), *pt(268, 96 + wobble * 0.5)], fill=(226, 232, 240, 255))
        draw.polygon([pt(262, 65 + wobble * 0.5), pt(365, 92 + wobble), pt(258, 108 + wobble * 0.5)], fill=(251, 146, 60, 255))
        draw.ellipse([*pt(249, 68 + wobble * 0.5), *pt(258, 77 + wobble * 0.5)], fill=(15, 23, 42, 255))
        draw.text(pt(16, 16), "<!-- wheel_2: offset err -->", font=f_mono, fill=(148, 163, 184, 220))

    elif variant == "claude35":
        r = 36 * sx
        for cx in (115, 230):
            c = pt(cx, 225)
            draw.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], outline=(167, 139, 250, 255), width=max(3, int(5 * sx)))
        draw.polygon([pt(115, 225), pt(170, 165), pt(230, 225)], outline=(196, 181, 253, 255), width=max(2, int(4 * sx)))
        # Bird floating far away top-right
        dy = wobble
        draw.ellipse([*pt(245, 68 + dy), *pt(325, 120 + dy)], fill=(241, 245, 249, 255))
        draw.ellipse([*pt(295, 56 + dy), *pt(325, 86 + dy)], fill=(241, 245, 249, 255))
        draw.polygon([pt(315, 68 + dy), pt(382, 76 + dy), pt(312, 95 + dy)], fill=(245, 158, 11, 255))
        draw.line([pt(276, 120 + dy), pt(272, 148 + dy)], fill=(245, 158, 11, 255), width=max(2, int(4 * sx)))
        draw.line([pt(294, 120 + dy), pt(300, 148 + dy)], fill=(245, 158, 11, 255), width=max(2, int(4 * sx)))
        draw.text(pt(16, 16), "<!-- pelican riding bike -->", font=f_mono, fill=(196, 181, 253, 230))
        draw.text(pt(225, 162), "gap: 140px ???", font=f_mono, fill=(248, 113, 113, 240))

    elif variant == "gemini15":
        r = 34 * sx
        for cx in (110, 300):
            c = pt(cx, 220)
            draw.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], outline=(52, 211, 153, 255), width=max(3, int(4 * sx)))
        draw.line([pt(110, 220), pt(300, 220)], fill=(52, 211, 153, 255), width=max(3, int(4 * sx)))
        # Handlebar flying into space
        draw.line([pt(270, 220), pt(342, 52)], fill=(52, 211, 153, 255), width=max(3, int(4 * sx)))
        draw.line([pt(318, 52), pt(370, 44)], fill=(250, 204, 21, 255), width=max(3, int(5 * sx)))
        # Stick bird
        draw.ellipse([*pt(152, 126), *pt(218, 164)], fill=(226, 232, 240, 255))
        draw.line([pt(215, 140), pt(295, 118)], fill=(251, 146, 60, 255), width=max(4, int(7 * sx)))
        draw.line([pt(180, 164), pt(170, 216)], fill=(251, 146, 60, 255), width=max(2, int(3 * sx)))
        draw.text(pt(16, 16), '<line x2="342" y2="52"/>', font=f_mono, fill=(110, 231, 183, 230))

    else:  # llama3 Picasso
        r1 = 42 * sx
        c1 = pt(135 + jitter, 205)
        draw.ellipse([c1[0] - r1, c1[1] - r1, c1[0] + r1, c1[1] + r1], outline=(244, 114, 182, 255), width=max(3, int(6 * sx)))
        r2 = 28 * sx
        c2 = pt(255 - jitter, 142)
        draw.ellipse([c2[0] - r2, c2[1] - r2, c2[0] + r2, c2[1] + r2], outline=(56, 189, 248, 255), width=max(3, int(6 * sx)))
        draw.polygon([pt(85 + jitter, 120), pt(215, 72), pt(182, 192)], fill=(251, 191, 36, 220))
        draw.rectangle([*pt(210, 185), *pt(325, 210)], fill=(226, 232, 240, 230))
        draw.ellipse([*pt(155, 105), *pt(175, 125)], fill=(15, 23, 42, 255))
        draw.text(pt(16, 16), "<!-- modern art?? -->", font=f_mono, fill=(244, 114, 182, 230))


def draw_spoked_wheel(draw, cx, cy, r, angle_rad, rim_col, spoke_col, hub_col, rim_w=8):
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=rim_col, width=rim_w)
    for k in range(6):
        a = angle_rad + k * (math.pi / 3.0)
        dx, dy = math.cos(a) * (r - rim_w * 0.6), math.sin(a) * (r - rim_w * 0.6)
        draw.line([(cx - dx, cy - dy), (cx + dx, cy + dy)], fill=spoke_col, width=2)
    hr = max(6, int(r * 0.16))
    draw.ellipse([cx - hr, cy - hr, cx + hr, cy + hr], fill=hub_col)


def draw_pelican_2025(img: Image.Image, box, stage: str, frame: int, beat_pulse: float):
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    draw = ImageDraw.Draw(img, "RGBA")
    draw_rounded_box(draw, box, 26, fill=(15, 23, 42, 255), outline=(56, 189, 248, 120), width=3)

    s = min(bw / 600.0, bh / 380.0)
    sx = sy = s
    ox = x0 + (bw - 600.0 * s) / 2.0
    oy = y0 + (bh - 380.0 * s) / 2.0
    def pt(px, py):
        return (ox + px * s, oy + py * s)

    # Ground line
    draw.line([pt(36, 326), pt(564, 326)], fill=(51, 65, 85, 255), width=max(3, int(5 * sx)))

    wheel_rad = (frame * 0.18) if stage == "gpt5" else 0.0
    rim_col = (56, 189, 248, 255) if stage == "gpt5" else (148, 163, 184, 255)
    for wx in (185, 425):
        cx, cy = pt(wx, 266)
        draw_spoked_wheel(draw, cx, cy, 56 * sx, wheel_rad, rim_col, (148, 163, 184, 160), (248, 250, 252, 255), max(5, int(8 * sx)))

    # Proper diamond frame
    f_col = (250, 204, 21, 255) if stage == "gpt5" else (96, 165, 250, 255)
    fw = max(5, int(8 * sx))
    draw.line([pt(185, 266), pt(295, 266), pt(258, 178), pt(185, 266)], fill=f_col, width=fw)
    draw.line([pt(295, 266), pt(392, 178), pt(258, 178)], fill=f_col, width=fw)
    draw.line([pt(392, 178), pt(425, 266)], fill=f_col, width=fw)
    draw.line([pt(240, 172), pt(278, 172)], fill=(226, 232, 240, 255), width=max(6, int(10 * sx)))
    draw.line([pt(392, 178), pt(384, 148), pt(418, 148)], fill=(226, 232, 240, 255), width=max(5, int(8 * sx)))

    if stage == "deepseek":
        # Bird standing next to bike
        draw.ellipse([*pt(52, 192), *pt(142, 252)], fill=(248, 250, 252, 255))
        draw.line([pt(112, 198), pt(116, 134)], fill=(248, 250, 252, 255), width=max(12, int(20 * sx)))
        draw.ellipse([*pt(98, 114), *pt(136, 152)], fill=(248, 250, 252, 255))
        draw.polygon([pt(128, 124), pt(208, 138), pt(196, 154), pt(126, 144)], fill=(251, 146, 60, 255))
        draw.ellipse([*pt(116, 124), *pt(124, 132)], fill=(15, 23, 42, 255))
        draw.line([pt(86, 252), pt(84, 322)], fill=(249, 115, 22, 255), width=max(4, int(6 * sx)))
        draw.line([pt(106, 252), pt(110, 322)], fill=(249, 115, 22, 255), width=max(4, int(6 * sx)))

    elif stage == "claude37":
        # Stacked mini bike!
        r_mini = 22 * sx
        for mx in (248, 326):
            mc = pt(mx, 156)
            draw.ellipse([mc[0] - r_mini, mc[1] - r_mini, mc[0] + r_mini, mc[1] + r_mini], outline=(192, 132, 252, 255), width=max(4, int(5 * sx)))
        draw.polygon([pt(248, 156), pt(286, 124), pt(326, 156)], outline=(232, 121, 249, 255), width=max(3, int(5 * sx)))
        draw.ellipse([*pt(225, 88), *pt(320, 140)], fill=(248, 250, 252, 255))
        draw.ellipse([*pt(294, 52), *pt(328, 86)], fill=(248, 250, 252, 255))
        draw.polygon([pt(322, 62), pt(400, 76), pt(388, 92), pt(318, 82)], fill=(251, 146, 60, 255))
        draw.ellipse([*pt(310, 62), *pt(318, 70)], fill=(15, 23, 42, 255))
        draw.text(pt(188, 34), "+ 叠一辆小车强行适配!", font=get_font(FONT_HEAVY, max(20, int(24 * sx))), fill=(232, 121, 249, 255))

    else:  # gpt5 — actually pedaling!
        pedal_a = frame * 0.22
        px = 295 + math.cos(pedal_a) * 24
        py = 266 + math.sin(pedal_a) * 24
        bob = math.sin(frame * 0.44) * 4
        # Crank & pedaling leg
        draw.ellipse([*pt(278, 249), *pt(312, 283)], outline=(250, 204, 21, 255), width=max(3, int(4 * sx)))
        draw.line([pt(295, 266), pt(px, py)], fill=(226, 232, 240, 255), width=max(4, int(5 * sx)))
        draw.line([pt(266, 168 + bob), pt(px, py)], fill=(249, 115, 22, 255), width=max(6, int(9 * sx)))
        # Pelican body sitting on saddle
        draw.ellipse([*pt(214, 102 + bob), *pt(326, 174 + bob)], fill=(248, 250, 252, 255))
        # Wing holding handlebar
        draw.line([pt(295, 134 + bob), pt(398, 148)], fill=(203, 213, 225, 255), width=max(9, int(13 * sx)))
        # Neck & Head
        draw.line([pt(308, 122 + bob), pt(326, 62 + bob)], fill=(248, 250, 252, 255), width=max(14, int(20 * sx)))
        draw.ellipse([*pt(306, 38 + bob), *pt(346, 78 + bob)], fill=(248, 250, 252, 255))
        draw.polygon([pt(342, 48 + bob), pt(436, 64 + bob), pt(424, 80 + bob), pt(338, 72 + bob)], fill=(251, 146, 60, 255))
        draw.ellipse([*pt(328, 48 + bob), *pt(337, 57 + bob)], fill=(15, 23, 42, 255))
        # Beat pulse ring on crank
        pr = (28 + beat_pulse * 16) * sx
        pc = pt(295, 266)
        draw.ellipse([pc[0] - pr, pc[1] - pr, pc[0] + pr, pc[1] + pr], outline=(250, 204, 21, int(130 + beat_pulse * 120)), width=3)


def draw_pelican_2026_html(img: Image.Image, box, frame: int, beat_pulse: float):
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    # Draw into sub-canvas so scrolling elements clip cleanly
    canvas = Image.new("RGBA", (int(bw), int(bh)), (14, 165, 233, 255))
    draw = ImageDraw.Draw(canvas, "RGBA")
    s = min(bw / 640.0, bh / 400.0)
    sx = sy = s
    ox = (bw - 640.0 * s) / 2.0
    oy = (bh - 400.0 * s) / 2.0
    def pt(px, py):
        return (ox + px * s, oy + py * s)

    # Sky gradient bands
    for i in range(20):
        t = i / 20.0
        r = int(14 + t * 140)
        g = int(165 + t * 60)
        b = int(233 + t * 20)
        draw.rectangle([0, int(bh * 0.6 * t), bw, int(bh * 0.6 * (t + 0.06))], fill=(r, g, b, 255))

    # Sun pulsing on beat
    sr = (36 + beat_pulse * 7) * sx
    sc = pt(535, 76)
    draw.ellipse([sc[0] - sr, sc[1] - sr, sc[0] + sr, sc[1] + sr], fill=(254, 240, 138, 245))

    # Scrolling clouds
    c_off = (frame * 2.2) % 760
    for base_x, cy in ((660, 62), (340, 108)):
        cx = ((base_x - c_off) % 760) - 60
        draw.ellipse([*pt(cx - 46, cy - 18), *pt(cx + 46, cy + 18)], fill=(255, 255, 255, 215))
        draw.ellipse([*pt(cx - 10, cy - 26), *pt(cx + 56, cy + 10)], fill=(255, 255, 255, 215))

    # Ocean & coastal road
    draw.rectangle([0, int(235 * sy), bw, int(308 * sy)], fill=(2, 132, 199, 255))
    draw.rectangle([0, int(306 * sy), bw, bh], fill=(30, 41, 59, 255))
    draw.rectangle([0, int(306 * sy), bw, int(314 * sy)], fill=(100, 116, 139, 255))

    # Scrolling yellow road dashes
    road_off = (frame * 15) % 120
    for rx in range(-120, 720, 120):
        draw.rounded_rectangle([*pt(rx - road_off, 348), *pt(rx - road_off + 68, 358)], radius=4, fill=(250, 204, 21, 225))

    # Wind streaks
    for idx, wy in enumerate((122, 178, 224)):
        lx = 640 - ((frame * 20 + idx * 210) % 720)
        draw.line([pt(lx, wy), pt(lx + 65, wy)], fill=(255, 255, 255, 110), width=3)

    # Bike + articulated legs
    wheel_rad = frame * 0.28
    pedal_a = frame * 0.24
    px1, py1 = 300 + math.cos(pedal_a) * 26, 282 + math.sin(pedal_a) * 26
    px2, py2 = 300 + math.cos(pedal_a + math.pi) * 26, 282 + math.sin(pedal_a + math.pi) * 26
    bob = math.sin(frame * 0.48) * 5

    # Ground shadow
    draw.ellipse([*pt(155, 334), *pt(475, 360)], fill=(0, 0, 0, 95))

    # Back leg behind frame (GPT-6 Astra milestone!)
    draw.line([pt(274, 194 + bob), pt(px2, py2)], fill=(234, 88, 12, 255), width=max(7, int(10 * sx)))

    for wx in (180, 445):
        cx, cy = pt(wx, 282)
        draw_spoked_wheel(draw, cx, cy, 60 * sx, wheel_rad, (15, 23, 42, 255), (203, 213, 225, 200), (249, 115, 22, 255), max(8, int(12 * sx)))
        draw.ellipse([cx - 52 * sx, cy - 52 * sx, cx + 52 * sx, cy + 52 * sx], outline=(226, 232, 240, 255), width=max(2, int(4 * sx)))

    # Red racing frame
    fw = max(6, int(9 * sx))
    draw.line([pt(180, 282), pt(300, 282), pt(260, 185), pt(180, 282)], fill=(239, 68, 68, 255), width=fw)
    draw.line([pt(300, 282), pt(406, 185), pt(260, 185)], fill=(239, 68, 68, 255), width=fw)
    draw.line([pt(406, 185), pt(445, 282)], fill=(239, 68, 68, 255), width=fw)
    draw.line([pt(242, 176), pt(284, 176)], fill=(30, 41, 59, 255), width=max(8, int(11 * sx)))
    draw.line([pt(406, 185), pt(398, 150), pt(436, 154)], fill=(226, 232, 240, 255), width=max(6, int(8 * sx)))

    # Front leg in front of frame
    draw.line([pt(268, 192 + bob), pt(px1, py1)], fill=(251, 146, 60, 255), width=max(7, int(10 * sx)))
    # Pelican body, wing, head, iconic orange pouch
    draw.ellipse([*pt(214, 112 + bob), *pt(342, 188 + bob)], fill=(255, 255, 255, 255))
    wing_dy = math.sin(frame * 0.25) * 9
    draw.polygon([pt(254, 142 + bob), pt(318, 114 + bob + wing_dy), pt(354, 148 + bob), pt(300, 170 + bob)], fill=(226, 232, 240, 255), outline=(148, 163, 184, 255))
    draw.line([pt(332, 144 + bob), pt(426, 154)], fill=(241, 245, 249, 255), width=max(9, int(13 * sx)))
    draw.line([pt(326, 126 + bob), pt(346, 62 + bob)], fill=(255, 255, 255, 255), width=max(16, int(24 * sx)))
    draw.ellipse([*pt(322, 34 + bob), *pt(368, 80 + bob)], fill=(255, 255, 255, 255))
    draw.polygon([pt(362, 46 + bob), pt(470, 64 + bob), pt(458, 82 + bob), pt(392, 102 + bob), pt(356, 72 + bob)], fill=(251, 146, 60, 255), outline=(234, 88, 12, 255))
    draw.ellipse([*pt(346, 46 + bob), *pt(357, 57 + bob)], fill=(15, 23, 42, 255))

    # Top-left HUD badge
    draw.rounded_rectangle([*pt(18, 18), *pt(210, 54)], radius=16, fill=(15, 23, 42, 205))
    draw.ellipse([*pt(30, 30), *pt(42, 42)], fill=(34, 197, 94, 255))
    draw.text(pt(50, 26), "60FPS HTML SVG", font=get_font(FONT_MONO, max(15, int(17 * sx))), fill=(248, 250, 252, 255))

    # Rounded mask clip paste
    mask = Image.new("L", (int(bw), int(bh)), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, int(bw), int(bh)], radius=26, fill=255)
    img.paste(canvas, (int(x0), int(y0)), mask)


def draw_pelican_gpt63_cyber(img: Image.Image, box, frame: int, beat_pulse: float, art_mode: int = 0):
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    themes = [
        {"bg": (7, 11, 30), "sky2": (30, 27, 75), "accent": (0, 240, 255), "gold": (255, 214, 10), "bike": (250, 204, 21)},
        {"bg": (22, 22, 26), "sky2": (48, 48, 56), "accent": (241, 245, 249), "gold": (226, 232, 240), "bike": (244, 244, 245)},  # Ink Wash
        {"bg": (28, 20, 13), "sky2": (64, 38, 20), "accent": (245, 158, 11), "gold": (253, 230, 138), "bike": (251, 191, 36)},   # Han Stone
        {"bg": (14, 10, 32), "sky2": (56, 18, 72), "accent": (244, 114, 182), "gold": (255, 214, 10), "bike": (0, 240, 255)},    # Cinema Gold
    ]
    t = themes[art_mode % len(themes)]

    canvas = Image.new("RGBA", (int(bw), int(bh)), (*t["bg"], 255))
    draw = ImageDraw.Draw(canvas, "RGBA")
    s = min(bw / 680.0, bh / 430.0)
    sx = sy = s
    ox = (bw - 680.0 * s) / 2.0
    oy = (bh - 430.0 * s) / 2.0
    def pt(px, py):
        return (ox + px * s, oy + py * s)

    # Sky gradient
    for i in range(18):
        f = i / 18.0
        col = tuple(int(t["bg"][k] * (1 - f) + t["sky2"][k] * f) for k in range(3)) + (255,)
        draw.rectangle([0, int(bh * 0.62 * f), bw, int(bh * 0.62 * (f + 0.07))], fill=col)

    # Beat-reactive glowing sun portal
    sun_r = (95 + beat_pulse * 22) * sx
    sc = pt(340, 185)
    draw.ellipse([sc[0] - sun_r * 1.35, sc[1] - sun_r * 1.35, sc[0] + sun_r * 1.35, sc[1] + sun_r * 1.35], fill=(*t["gold"], 45))
    draw.ellipse([sc[0] - sun_r, sc[1] - sun_r, sc[0] + sun_r, sc[1] + sun_r], fill=(*t["gold"], 195))
    draw.ellipse([sc[0] - sun_r * 1.15, sc[1] - sun_r * 1.15, sc[0] + sun_r * 1.15, sc[1] + sun_r * 1.15], outline=(*t["accent"], int(120 + beat_pulse * 130)), width=3)

    # 3D Perspective Highway Grid
    draw.rectangle([0, int(260 * sy), bw, bh], fill=(3, 7, 20, 255))
    draw.line([pt(0, 260), pt(680, 260)], fill=(*t["accent"], 220), width=3)
    for bx in range(-280, 980, 110):
        draw.line([pt(340, 260), pt(bx, 430)], fill=(*t["accent"], 105), width=2)
    grid_z = (frame * 0.085) % 1.0
    for i in range(7):
        p = (i + grid_z) / 7.0
        gy = 260 + (p * p) * 170
        draw.line([pt(0, gy), pt(680, gy)], fill=(*t["accent"], int(60 + p * 170)), width=max(1, int(1 + p * 3)))

    # Speed light streaks
    for idx, wy in enumerate((110, 165, 222, 315, 360)):
        lx = 680 - ((frame * (26 + idx * 4) + idx * 140) % 780)
        col = t["accent"] if idx % 2 == 0 else t["gold"]
        draw.line([pt(lx, wy), pt(lx + 90, wy)], fill=(*col, 155), width=3)

    # Neon ground reflection
    draw.ellipse([*pt(145, 352), *pt(515, 384)], fill=(*t["accent"], int(65 + beat_pulse * 65)))

    wheel_rad = frame * 0.38
    pedal_a = frame * 0.30
    px1, py1 = 315 + math.cos(pedal_a) * 28, 296 + math.sin(pedal_a) * 28
    px2, py2 = 315 + math.cos(pedal_a + math.pi) * 28, 296 + math.sin(pedal_a + math.pi) * 28
    bob = math.sin(frame * 0.60) * 5

    # Back leg
    draw.line([pt(286, 202 + bob), pt(px2, py2)], fill=(234, 88, 12, 255), width=max(8, int(11 * sx)))

    # Glowing Neon Wheels
    for wx in (188, 468):
        cx, cy = pt(wx, 296)
        # Outer neon halo
        draw.ellipse([cx - 72 * sx, cy - 72 * sx, cx + 72 * sx, cy + 72 * sx], outline=(*t["accent"], 90), width=max(8, int(14 * sx)))
        draw_spoked_wheel(draw, cx, cy, 65 * sx, wheel_rad, (*t["accent"], 255), (255, 255, 255, 175), (*t["gold"], 255), max(7, int(10 * sx)))
        draw.ellipse([cx - 52 * sx, cy - 52 * sx, cx + 52 * sx, cy + 52 * sx], outline=(*t["gold"], 220), width=max(2, int(3 * sx)))

    # Chrome Cyber Frame
    fw = max(7, int(10 * sx))
    draw.line([pt(188, 296), pt(315, 296), pt(274, 192), pt(188, 296)], fill=(*t["bike"], 255), width=fw)
    draw.line([pt(315, 296), pt(428, 192), pt(274, 192)], fill=(*t["bike"], 255), width=fw)
    draw.line([pt(428, 192), pt(468, 296)], fill=(*t["bike"], 255), width=fw)
    draw.line([pt(252, 184), pt(298, 184)], fill=(255, 255, 255, 255), width=max(8, int(11 * sx)))
    draw.line([pt(428, 192), pt(420, 154), pt(462, 158)], fill=(255, 255, 255, 255), width=max(7, int(9 * sx)))

    # Front leg & Heroic Shaded Pelican with Cyber Visor
    draw.line([pt(280, 198 + bob), pt(px1, py1)], fill=(251, 146, 60, 255), width=max(8, int(11 * sx)))
    draw.ellipse([*pt(220, 110 + bob), *pt(360, 194 + bob)], fill=(248, 250, 252, 255))
    draw.ellipse([*pt(228, 134 + bob), *pt(346, 190 + bob)], fill=(203, 213, 225, 180))
    draw.polygon([pt(262, 146 + bob), pt(334, 110 + bob), pt(376, 152 + bob), pt(318, 180 + bob)], fill=(226, 232, 240, 255), outline=(*t["gold"], 255))
    draw.line([pt(346, 148 + bob), pt(448, 158)], fill=(255, 255, 255, 255), width=max(10, int(14 * sx)))
    draw.line([pt(342, 128 + bob), pt(364, 58 + bob)], fill=(255, 255, 255, 255), width=max(18, int(26 * sx)))
    draw.ellipse([*pt(338, 28 + bob), *pt(386, 76 + bob)], fill=(255, 255, 255, 255))
    # Cyber Visor
    draw.rounded_rectangle([*pt(360, 42 + bob), *pt(390, 54 + bob)], radius=4, fill=(*t["accent"], 255))
    # Glowing Beak + Pouch
    draw.polygon([pt(382, 46 + bob), pt(500, 64 + bob), pt(488, 82 + bob), pt(424, 112 + bob), pt(376, 72 + bob)], fill=(251, 146, 60, 255), outline=(*t["gold"], 255))

    # Top-left HUD (clean non-overlapping)
    draw.rounded_rectangle([18, 18, 258, 56], radius=18, fill=(2, 6, 23, 215), outline=(*t["accent"], 210), width=2)
    draw.ellipse([32, 31, 44, 43], fill=(*t["gold"], 255))
    draw.text((54, 26), "GPT-6.3 ASTRA", font=get_font(FONT_MONO, 19), fill=(255, 255, 255, 255))

    mask = Image.new("L", (int(bw), int(bh)), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, int(bw), int(bh)], radius=28, fill=255)
    img.paste(canvas, (int(x0), int(y0)), mask)


def draw_equalizer(draw, y_bottom, frame, energy, beat_pulse, color=(0, 240, 255)):
    bars = 28
    bar_w = 12
    gap = 10
    total_w = bars * bar_w + (bars - 1) * gap
    x_start = (W - total_w) / 2
    for i in range(bars):
        wave = abs(math.sin(frame * 0.25 + i * 0.6))
        bh = max(8, min(58, (10 + wave * 34) * (0.55 + energy * 0.75 + beat_pulse * 0.65)))
        x = x_start + i * (bar_w + gap)
        col = (255, 214, 10, 230) if i % 4 == 0 else (*color, int(150 + beat_pulse * 100))
        draw.rounded_rectangle([x, y_bottom - bh, x + bar_w, y_bottom], radius=5, fill=col)


# =============================================================================
# TOP TIMELINE BAR & HIGHLIGHTED KINETIC SUBTITLES
# =============================================================================

def draw_top_bar(draw, active_step: int, era: str, beat_pulse: float):
    # Era pill
    f_era = get_font(FONT_HEAVY, 26)
    f_tag = get_font(FONT_MONO, 22)
    draw_rounded_box(draw, [54, 114, 430, 168], 27, fill=(10, 24, 52, 220), outline=(0, 240, 255, int(160 + beat_pulse * 95)), width=2)
    draw.text((80, 126), era, font=f_era, fill=(255, 214, 10, 255))
    draw.text((772, 128), "PELICAN BENCHMARK", font=f_tag, fill=(148, 163, 184, 220))

    milestones = ["2024 抽象", "2025 推理", "2026 动画", "6.3 登顶"]
    seg_w = (W - 108 - 30) / 4
    f_ms = get_font(FONT_HEAVY, 22)
    for i, m in enumerate(milestones):
        sx0 = 54 + i * (seg_w + 10)
        sx1 = sx0 + seg_w
        if i == active_step:
            bar_col = (255, 214, 10, 255)
            txt_col = (255, 214, 10, 255)
        elif i < active_step:
            bar_col = (56, 189, 248, 255)
            txt_col = (226, 232, 240, 230)
        else:
            bar_col = (255, 255, 255, 45)
            txt_col = (148, 163, 184, 130)
        draw.rounded_rectangle([sx0, 186, sx1, 194], radius=4, fill=bar_col)
        draw_centered_text(draw, (sx0 + sx1) / 2, 202, m, f_ms, txt_col)


def draw_scene_title(draw, title: str, subtag: str, local_frame: int, accent=(0, 240, 255)):
    t = ease_out_cubic(local_frame / 14.0)
    dy = int((1.0 - t) * 32)
    alpha = int(255 * t)
    f_sub = get_font(FONT_HEAVY, 23)
    title_size = 68
    f_title = get_font(FONT_DISPLAY, title_size)
    while draw.textlength(title, font=f_title) > W - 116 and title_size > 40:
        title_size -= 2
        f_title = get_font(FONT_DISPLAY, title_size)
    draw_centered_text(draw, W / 2, 250 + dy, subtag, f_sub, (*accent, alpha))
    draw_centered_text(draw, W / 2, 290 + dy, title, f_title, (255, 255, 255, alpha), stroke_width=3, stroke_fill=(5, 8, 22, alpha))


def draw_highlighted_caption(draw, text: str, highlights: list[str], local_frame: int):
    font = get_font(FONT_HEAVY, 42)
    max_w = W - 190

    # Split into highlight tokens
    escaped = [re.escape(h) for h in sorted(highlights, key=len, reverse=True) if h]
    parts = re.split(f"({'|'.join(escaped)})", text) if escaped else [text]
    hl_set = set(highlights)

    # Break into character-level colored tokens for clean Chinese line wrapping
    chars = []
    for p in parts:
        is_hl = p in hl_set
        for ch in p:
            chars.append((ch, is_hl))

    lines = []
    cur_line = []
    cur_w = 0
    for ch, is_hl in chars:
        cw = draw.textlength(ch, font=font)
        if cur_w + cw > max_w and cur_line:
            lines.append(cur_line)
            cur_line = [(ch, is_hl)]
            cur_w = cw
        else:
            cur_line.append((ch, is_hl))
            cur_w += cw
    if cur_line:
        lines.append(cur_line)

    line_h = 56
    box_h = len(lines) * line_h + 36
    # Position cleanly in Douyin safe zone (above bottom 210px UI)
    y_bot = 1690
    y_top = y_bot - box_h
    draw_rounded_box(draw, [52, y_top, W - 86, y_bot], 22, fill=(5, 9, 22, 225), outline=(56, 189, 248, 125), width=2)

    cx = (52 + W - 86) / 2
    for li, line in enumerate(lines):
        full_str = "".join(c for c, _ in line)
        lw = draw.textlength(full_str, font=font)
        x = cx - lw / 2
        y = y_top + 18 + li * line_h
        for ch, is_hl in line:
            col = (255, 214, 10, 255) if is_hl else (248, 250, 252, 255)
            draw.text((x, y), ch, font=font, fill=col, stroke_width=2, stroke_fill=(0, 0, 0, 230))
            x += draw.textlength(ch, font=font)


# =============================================================================
# MASTER FRAME RENDERER
# =============================================================================

# Precompute dark radial gradient background once per process
_BG_BASE = None


def get_bg_base() -> Image.Image:
    global _BG_BASE
    if _BG_BASE is None:
        yy, xx = np.mgrid[0:H, 0:W]
        dx = (xx - W * 0.5) / (W * 0.65)
        dy = (yy - H * 0.28) / (H * 0.55)
        d = np.clip(np.sqrt(dx * dx + dy * dy), 0, 1)
        r = (20 * (1 - d) + 3 * d).astype(np.uint8)
        g = (32 * (1 - d) + 5 * d).astype(np.uint8)
        b = (68 * (1 - d) + 14 * d).astype(np.uint8)
        a = np.full((H, W), 255, dtype=np.uint8)
        _BG_BASE = Image.fromarray(np.dstack([r, g, b, a]), mode="RGBA")
    return _BG_BASE.copy()


def render_frame_rgb(global_frame: int) -> bytes:
    img = get_bg_base()
    draw = ImageDraw.Draw(img, "RGBA")
    beat_pulse, energy = get_beat_pulse(global_frame)

    # Beat-reactive ambient halo
    if beat_pulse > 0.05:
        rad = int(340 + beat_pulse * 120)
        draw.ellipse([W // 2 - rad, 780 - rad, W // 2 + rad, 780 + rad], fill=(0, 240, 255, int(28 * beat_pulse)))

    # Locate active scene
    sc = SCENES[-1]
    for s in SCENES:
        if s["startFrame"] <= global_frame < s["startFrame"] + s["durationInFrames"]:
            sc = s
            break
    lf = global_frame - sc["startFrame"]
    progress = lf / max(1, sc["durationInFrames"])
    sid = sc["id"]

    # ---- SCENE 0: HOOK ----
    if sid == "hook":
        phase = (lf // 42) % 4
        draw_top_bar(draw, phase, "2024 → 2026.12 · 史诗演变", beat_pulse)

        # Badge
        draw_rounded_box(draw, [315, 260, 765, 316], 14, fill=(255, 214, 10, 255))
        draw_centered_text(draw, W / 2, 270, "GPT-6.3 ASTRA 登顶", get_font(FONT_HEAVY, 32), (5, 8, 22, 255))

        # Giant Hero Title
        draw_centered_text(draw, W / 2, 344, "鹈鹕骑车动画", get_font(FONT_DISPLAY, 98), (255, 255, 255, 255), stroke_width=4, stroke_fill=(5, 8, 22, 255))
        draw_centered_text(draw, W / 2, 456, "大模型演变史", get_font(FONT_DISPLAY, 98), (0, 240, 255, 255), stroke_width=4, stroke_fill=(5, 8, 22, 255))

        # Stage Box
        pad = int(beat_pulse * 10)
        sbox = (64 - pad, 610 - pad, W - 64 + pad, 1210 + pad)
        if phase == 0:
            draw_pelican_2024(img, sbox, "gpt4o", global_frame, beat_pulse)
        elif phase == 1:
            draw_pelican_2025(img, sbox, "gpt5", global_frame, beat_pulse)
        elif phase == 2:
            draw_pelican_2026_html(img, sbox, global_frame, beat_pulse)
        else:
            draw_pelican_gpt63_cyber(img, sbox, global_frame, beat_pulse, 0)
        draw_rounded_box(draw, sbox, 28, outline=(0, 240, 255, int(180 + beat_pulse * 75)), width=4)

        era_labels = ["2024 · 抽象碎片", "2025 · 矢量蹬车", "2026 · HTML动画", "2026.12 · GPT-6.3 3D"]
        draw_rounded_box(draw, [W - 420, 1138, W - 84, 1196], 14, fill=(2, 6, 23, 225), outline=(255, 214, 10, 255), width=2)
        draw_centered_text(draw, W - 252, 1150, era_labels[phase], get_font(FONT_HEAVY, 28), (255, 214, 10, 255))
        draw_equalizer(draw, 1300, global_frame, energy, beat_pulse)

    # ---- SCENE 1: 2024.10 ORIGIN ----
    elif sid == "origin_2024":
        draw_top_bar(draw, 0, sc["era"], beat_pulse)
        draw_scene_title(draw, sc["title"], sc["subtitleTag"], lf)

        # Terminal Box
        draw_rounded_box(draw, [54, 415, W - 54, 688], 24, fill=(11, 17, 32, 245), outline=(56, 189, 248, 170), width=3)
        for i, col in enumerate(((239, 68, 68), (245, 158, 11), (34, 197, 94))):
            draw.ellipse([84 + i * 28, 442, 100 + i * 28, 458], fill=(*col, 255))
        draw.text((186, 439), "simonwillison.net · 2024-10-25", font=get_font(FONT_MONO, 22), fill=(148, 163, 184, 230))

        prompt = "Generate an SVG of a pelican riding a bicycle."
        typed = prompt[: min(len(prompt), int(lf * 1.1))]
        cursor = "▌" if (lf // 10) % 2 == 0 else ""
        draw.text((84, 495), "$ llm \"" + typed[:28], font=get_font(FONT_MONO, 28), fill=(56, 189, 248, 255))
        if len(typed) > 28:
            draw.text((84, 538), "  " + typed[28:] + "\"" + cursor, font=get_font(FONT_MONO, 28), fill=(255, 214, 10, 255))
        else:
            draw.text((84, 538), cursor, font=get_font(FONT_MONO, 28), fill=(255, 214, 10, 255))
        draw.text((84, 608), '<svg viewBox="0 0 500 400"><!-- blind SVG coords --></svg>', font=get_font(FONT_MONO, 22), fill=(100, 116, 139, 230))

        # 3 Hell-Mode Challenge Cards
        cards = [
            ("01", "盲写 SVG 坐标", "纯文本模型看不见画面，全凭脑内空间计算"),
            ("02", "自行车几何地狱", "双轮、三角车架、链条、车把极易错位"),
            ("03", "跨物种反物理", "长喙大喉囊的巨鸟怎么稳稳踩上踏板？"),
        ]
        for idx, (num, title, desc) in enumerate(cards):
            t = ease_out_back((lf - 50 - idx * 45) / 18.0)
            if t <= 0.01:
                continue
            cy0 = 735 + idx * 205
            dx = int((1.0 - t) * -90)
            draw_rounded_box(draw, [54 + dx, cy0, W - 54 + dx, cy0 + 178], 24, fill=(15, 23, 42, 235), outline=(255, 214, 10, 150), width=2)
            draw_rounded_box(draw, [82 + dx, cy0 + 44, 174 + dx, cy0 + 134], 18, fill=(255, 214, 10, 255))
            draw_centered_text(draw, 128 + dx, cy0 + 62, num, get_font(FONT_DISPLAY, 48), (5, 8, 22, 255))
            draw.text((204 + dx, cy0 + 38), title, font=get_font(FONT_HEAVY, 38), fill=(255, 214, 10, 255))
            draw.text((204 + dx, cy0 + 96), desc, font=get_font(FONT_HEAVY, 26), fill=(203, 213, 225, 240))

    # ---- SCENE 2: 2024 PICASSO 2x2 ----
    elif sid == "era_2024_picasso":
        draw_top_bar(draw, 0, sc["era"], beat_pulse)
        draw_scene_title(draw, sc["title"], sc["subtitleTag"], lf, accent=(248, 113, 113))

        items = [
            ("gpt4o", "GPT-4o", "车轮离家出走", 8),
            ("claude35", "Claude 3.5", "鸟车分离", 65),
            ("gemini15", "Gemini 1.5", "车把飞向太空", 130),
            ("llama3", "Llama 3", "毕加索抽象派", 190),
        ]
        cw, ch = 472, 430
        for idx, (var, name, roast, delay) in enumerate(items):
            t = ease_out_back((lf - delay) / 16.0)
            if t <= 0.01:
                continue
            col_i, row_i = idx % 2, idx // 2
            bx0 = 52 + col_i * (cw + 32)
            by0 = 425 + row_i * (ch + 30)
            draw_rounded_box(draw, [bx0, by0, bx0 + cw, by0 + ch], 24, fill=(15, 23, 42, 245), outline=(248, 113, 113, 165), width=2)
            draw_pelican_2024(img, (bx0 + 16, by0 + 16, bx0 + cw - 16, by0 + 338), var, global_frame, beat_pulse)
            draw.text((bx0 + 22, by0 + 362), name, font=get_font(FONT_MONO, 28), fill=(255, 255, 255, 255))
            draw_rounded_box(draw, [bx0 + cw - 204, by0 + 356, bx0 + cw - 16, by0 + 404], 12, fill=(239, 68, 68, 65), outline=(248, 113, 113, 240), width=2)
            draw_centered_text(draw, bx0 + cw - 110, by0 + 366, roast, get_font(FONT_HEAVY, 22), (252, 165, 165, 255))

    # ---- SCENE 3: 2025 REASONING ----
    elif sid == "era_2025_reasoning":
        stage = "deepseek" if progress < 0.30 else ("claude37" if progress < 0.56 else "gpt5")
        meta = {
            "deepseek": ("2025.01 · DeepSeek-R1", "开源推理觉醒 · 车架首次清晰成形，鸟还站在一旁", (56, 189, 248)),
            "claude37": ("2025.02 · Claude 3.7 Sonnet", "脑洞叠出“大小双车”强行解决体型比例难题", (192, 132, 252)),
            "gpt5": ("2025.08 · GPT-5 年度里程碑", "链条车架齐全 · 鹈鹕第一次真正踩上踏板开蹬！", (250, 204, 21)),
        }[stage]

        draw_top_bar(draw, 1, sc["era"], beat_pulse)
        draw_scene_title(draw, sc["title"], sc["subtitleTag"], lf, accent=meta[2])
        draw_pelican_2025(img, (54, 425, W - 54, 1040), stage, global_frame, beat_pulse)

        draw_rounded_box(draw, [54, 1072, W - 54, 1236], 24, fill=(15, 23, 42, 240), outline=(*meta[2], 235), width=3)
        draw.text((86, 1098), meta[0], font=get_font(FONT_HEAVY, 36), fill=(*meta[2], 255))
        draw.text((86, 1158), meta[1], font=get_font(FONT_HEAVY, 28), fill=(226, 232, 240, 245))

        if progress > 0.76:
            draw_rounded_box(draw, [54, 1264, W - 54, 1344], 20, fill=(88, 28, 135, 175), outline=(192, 132, 252, 245), width=2)
            draw.text((86, 1286), "2025.10 社区开卷 POV-Ray 3D 光追 · Opus 4.5 / GPT-5.2", font=get_font(FONT_HEAVY, 27), fill=(255, 255, 255, 255))

    # ---- SCENE 4: 2026 ANIMATED HTML & RIVALS ----
    elif sid == "era_2026_animation":
        draw_top_bar(draw, 2, sc["era"], beat_pulse)
        draw_scene_title(draw, sc["title"], sc["subtitleTag"], lf, accent=(56, 189, 248))

        draw_pelican_2026_html(img, (54, 418, W - 54, 988), global_frame, beat_pulse)
        draw_rounded_box(draw, [54, 418, W - 54, 988], 26, outline=(56, 189, 248, 210), width=3)

        rivals = [
            ("GPT-6 Astra (Max)", 94, "双腿稳跨车架 · Low档<$0.10", (255, 214, 10)),
            ("Claude Opus 5.5", 89, "精致构图与结构稳健", (192, 132, 252)),
            ("DeepSeek-V4.1-Flash", 86, "真正流畅上路骑行", (56, 189, 248)),
            ("Gemini 4 Neon", 85, "多帧动画与色彩出众", (52, 211, 153)),
        ]
        for idx, (name, score, note, col) in enumerate(rivals):
            t = ease_out_cubic((lf - 45 - idx * 28) / 22.0)
            ry = 1018 + idx * 96
            draw_rounded_box(draw, [54, ry, W - 54, ry + 82], 18, fill=(15, 23, 42, 235), outline=(*col, 135), width=2)
            draw.text((78, ry + 14), name, font=get_font(FONT_MONO, 24), fill=(255, 255, 255, 255))
            draw.text((W - 445, ry + 14), note, font=get_font(FONT_HEAVY, 23), fill=(*col, 255))
            # Progress bar
            bx0, bx1 = 78, W - 78
            draw.rounded_rectangle([bx0, ry + 56, bx1, ry + 68], radius=6, fill=(255, 255, 255, 32))
            fill_w = int((bx1 - bx0) * (score / 100.0) * t)
            if fill_w > 6:
                draw.rounded_rectangle([bx0, ry + 56, bx0 + fill_w, ry + 68], radius=6, fill=(*col, 255))

    # ---- SCENE 5: GPT-6.3 ASTRA PART 1 ----
    elif sid == "era_2026_gpt63_part1":
        art_mode = (lf // 72) % 4
        art_labels = ["赛博霓虹 3D", "东方水墨丹青", "汉画像石拓片", "电影级黄金光影"]
        draw_top_bar(draw, 3, sc["era"], beat_pulse)
        draw_scene_title(draw, sc["title"], sc["subtitleTag"], lf, accent=(255, 214, 10))

        pad = int(beat_pulse * 8)
        sbox = (54 - pad, 420 - pad, W - 54 + pad, 1025 + pad)
        draw_pelican_gpt63_cyber(img, sbox, global_frame, beat_pulse, art_mode)
        bcol = (255, 214, 10, 255) if beat_pulse > 0.35 else (0, 240, 255, 235)
        draw_rounded_box(draw, sbox, 28, outline=bcol, width=4)

        draw_rounded_box(draw, [78, 948, 560, 1004], 14, fill=(2, 6, 23, 225), outline=(255, 214, 10, 255), width=2)
        draw.text((100, 960), f"20种艺术史风格：{art_labels[art_mode]}", font=get_font(FONT_HEAVY, 26), fill=(255, 214, 10, 255))

        stats = [("24 小时", "持续深度推理"), ("原生音视频", "非字幕直读理解"), ("WebDev #1", "LMArena 登顶")]
        sw = (W - 108 - 36) / 3
        for idx, (k, v) in enumerate(stats):
            t = ease_out_back((lf - 30 - idx * 20) / 16.0)
            if t <= 0.01:
                continue
            sx0 = 54 + idx * (sw + 18)
            draw_rounded_box(draw, [sx0, 1066, sx0 + sw, 1216], 22, fill=(15, 23, 42, 235), outline=(255, 214, 10, 165), width=2)
            draw_centered_text(draw, sx0 + sw / 2, 1094, k, get_font(FONT_HEAVY, 34), (255, 214, 10, 255))
            draw_centered_text(draw, sx0 + sw / 2, 1154, v, get_font(FONT_HEAVY, 23), (203, 213, 225, 240))

        draw_equalizer(draw, 1308, global_frame, energy, beat_pulse, color=(255, 214, 10))

    # ---- SCENE 6: GPT-6.3 ASTRA PART 2 ----
    elif sid == "era_2026_gpt63_part2":
        draw_top_bar(draw, 3, sc["era"], beat_pulse)
        draw_scene_title(draw, sc["title"], sc["subtitleTag"], lf, accent=(0, 240, 255))

        draw_pelican_gpt63_cyber(img, (54, 412, W - 54, 742), global_frame, beat_pulse, 3)
        draw_rounded_box(draw, [54, 412, W - 54, 742], 24, outline=(0, 240, 255, 200), width=3)

        feats = [
            ("BLENDER 5.2 CYCLES · 全3D渲染", "77次工具调用 · 252帧 1080p 海滨动画", "Codex 单次运行 61.6 分钟，build.py 全自动生成羽毛与链条", (56, 189, 248), 10),
            ("SIMON WILLISON 实测 · 代码造视频", "手搓 1,635 行 C++ 定制动画引擎", "tears.h 流体 + cycling.h 腿部形变 + 660 行 Python 作曲配音", (255, 214, 10), 175),
            ("THREE.JS · 浏览器开放世界", "一句话跑出「鹈鹕版 GTA」", "48 辆车同屏穿梭、昼夜切换与触控操作，浏览器直接开玩！", (244, 114, 182), 360),
        ]
        for idx, (tag, title, detail, col, delay) in enumerate(feats):
            t = ease_out_back((lf - delay) / 18.0)
            if t <= 0.01:
                continue
            fy = 772 + idx * 204
            dy = int((1.0 - t) * 45)
            draw_rounded_box(draw, [54, fy + dy, W - 54, fy + 182 + dy], 24, fill=(9, 14, 32, 242), outline=(*col, 235), width=3)
            draw.text((84, fy + 22 + dy), tag, font=get_font(FONT_HEAVY, 22), fill=(*col, 255))
            draw.text((84, fy + 60 + dy), title, font=get_font(FONT_HEAVY, 35), fill=(255, 255, 255, 255))
            draw.text((84, fy + 116 + dy), detail, font=get_font(FONT_HEAVY, 24), fill=(203, 213, 225, 240))

    # ---- SCENE 7: OUTRO ----
    else:
        draw_top_bar(draw, 3, sc["era"], beat_pulse)
        draw_scene_title(draw, sc["title"], sc["subtitleTag"], lf, accent=(255, 214, 10))

        cw, ch = 472, 340
        grid_items = [
            ("2024 · 抽象碎片", (248, 113, 113)),
            ("2025 · 矢量蹬车", (56, 189, 248)),
            ("2026 · 动态HTML", (52, 211, 153)),
            ("GPT-6.3 · 代码造世界", (255, 214, 10)),
        ]
        for idx, (label, col) in enumerate(grid_items):
            col_i, row_i = idx % 2, idx // 2
            bx0 = 52 + col_i * (cw + 32)
            by0 = 425 + row_i * (ch + 24)
            draw_rounded_box(draw, [bx0, by0, bx0 + cw, by0 + ch], 22, fill=(11, 17, 32, 245), outline=(*col, 235), width=3)
            ibox = (bx0 + 12, by0 + 12, bx0 + cw - 12, by0 + 278)
            if idx == 0:
                draw_pelican_2024(img, ibox, "gpt4o", global_frame, beat_pulse)
            elif idx == 1:
                draw_pelican_2025(img, ibox, "gpt5", global_frame, beat_pulse)
            elif idx == 2:
                draw_pelican_2026_html(img, ibox, global_frame, beat_pulse)
            else:
                draw_pelican_gpt63_cyber(img, ibox, global_frame, beat_pulse, 0)
            draw_centered_text(draw, bx0 + cw / 2, by0 + 292, label, get_font(FONT_HEAVY, 27), (*col, 255))

        # Pulsing CTA Pill
        pad = int(beat_pulse * 8)
        draw_rounded_box(draw, [64 - pad, 1175 - pad, W - 64 + pad, 1265 + pad], 45, fill=(255, 214, 10, 255))
        draw_centered_text(draw, W / 2, 1200, "评论区聊聊：下一代 AI 还能怎么玩？ · 关注我", get_font(FONT_HEAVY, 32), (5, 8, 22, 255))

    # ---- KINETIC SUBTITLES ----
    for cap in sc["captions"]:
        if cap["startFrame"] <= lf < cap["endFrame"]:
            draw_highlighted_caption(draw, cap["text"], sc["highlights"], lf - cap["startFrame"])
            break

    # ---- TRANSITION FLASH ON SCENE CUTS ----
    if lf < 7:
        flash_a = int(145 * (1.0 - lf / 7.0))
        draw.rectangle([0, 0, W, H], fill=(255, 255, 255, flash_a))

    # ---- BOTTOM PROGRESS BAR ----
    draw.rounded_rectangle([54, H - 46, W - 54, H - 38], radius=4, fill=(255, 255, 255, 40))
    pw = int((W - 108) * (global_frame / max(1, TOTAL_FRAMES)))
    if pw > 4:
        draw.rounded_rectangle([54, H - 46, 54 + pw, H - 38], radius=4, fill=(0, 240, 255, 255))

    return img.convert("RGB").tobytes()


# =============================================================================
# 3:4 DOUYIN COVER GENERATOR (1080x1440)
# =============================================================================

def render_cover():
    cw, ch = 1080, 1440
    yy, xx = np.mgrid[0:ch, 0:cw]
    dx = (xx - cw * 0.5) / (cw * 0.65)
    dy = (yy - ch * 0.35) / (ch * 0.55)
    d = np.clip(np.sqrt(dx * dx + dy * dy), 0, 1)
    r = (32 * (1 - d) + 5 * d).astype(np.uint8)
    g = (26 * (1 - d) + 8 * d).astype(np.uint8)
    b = (78 * (1 - d) + 22 * d).astype(np.uint8)
    img = Image.fromarray(np.dstack([r, g, b, np.full((ch, cw), 255, dtype=np.uint8)]), mode="RGBA")
    draw = ImageDraw.Draw(img, "RGBA")

    # Top bar
    draw_rounded_box(draw, [54, 58, 490, 126], 16, fill=(255, 214, 10, 255))
    draw_centered_text(draw, 272, 74, "2024 → 2026.12 演变史", get_font(FONT_HEAVY, 34), (5, 8, 22, 255))
    draw.text((710, 74), "GPT-6.3 ASTRA", font=get_font(FONT_MONO, 34), fill=(0, 240, 255, 255))

    # Giant Headline (2 lines, ultra-bold black outline)
    draw_centered_text(draw, cw / 2, 168, "鹈鹕骑车演变史", get_font(FONT_DISPLAY, 122), (255, 255, 255, 255), stroke_width=6, stroke_fill=(2, 6, 23, 255))
    draw_centered_text(draw, cw / 2, 314, "GPT-6.3 登顶！", get_font(FONT_DISPLAY, 118), (255, 214, 10, 255), stroke_width=6, stroke_fill=(2, 6, 23, 255))

    # Split Visual: 2024 vs GPT-6.3
    box_l = (54, 490, 524, 1190)
    box_r = (556, 490, 1026, 1190)
    draw_pelican_2024(img, box_l, "gpt4o", 30, 0.5)
    draw_pelican_gpt63_cyber(img, box_r, 90, 0.85, 0)
    draw_rounded_box(draw, box_l, 26, outline=(248, 113, 113, 255), width=5)
    draw_rounded_box(draw, box_r, 26, outline=(255, 214, 10, 255), width=5)

    draw_rounded_box(draw, [78, 1106, 368, 1166], 12, fill=(239, 68, 68, 245))
    draw_centered_text(draw, 223, 1118, "2024 · 抽象碎片", get_font(FONT_HEAVY, 30), (255, 255, 255, 255))
    draw_rounded_box(draw, [580, 1106, 916, 1166], 12, fill=(255, 214, 10, 255))
    draw_centered_text(draw, 748, 1118, "GPT-6.3 · 代码造3D", get_font(FONT_HEAVY, 30), (5, 8, 22, 255))

    # Bottom 3-Fact Strip
    draw_rounded_box(draw, [54, 1244, cw - 54, 1368], 22, fill=(15, 23, 42, 240), outline=(0, 240, 255, 190), width=3)
    draw.text((92, 1286), "1635行C++引擎", font=get_font(FONT_HEAVY, 34), fill=(248, 250, 252, 255))
    draw.text((426, 1286), "Blender 252帧", font=get_font(FONT_HEAVY, 34), fill=(255, 214, 10, 255))
    draw.text((764, 1286), "鹈鹕版GTA", font=get_font(FONT_HEAVY, 34), fill=(0, 240, 255, 255))

    out_cover = OUT_DIR / "cover.png"
    img.convert("RGB").save(out_cover, "PNG")
    print(f"Saved cover -> {out_cover}")


# =============================================================================
# MASTER AUDIO MIXER (VOICEOVERS + DOUYIN BGM AUTO-DUCKING + 17 SFX CUES)
# =============================================================================

def decode_stereo_48k(path: Path, max_sec: float | None = None) -> np.ndarray:
    cmd = [FFMPEG, "-y", "-i", str(path)]
    if max_sec is not None:
        cmd += ["-t", str(max_sec)]
    cmd += ["-ac", "2", "-ar", "48000", "-f", "f32le", "-"]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
    arr = np.frombuffer(p.stdout, dtype=np.float32)
    return arr.reshape(-1, 2)


def mix_audio() -> Path:
    sr = 48000
    total_sec = TOTAL_FRAMES / FPS
    n_samples = int(math.ceil(total_sec * sr))
    mix = np.zeros((n_samples, 2), dtype=np.float32)

    # 1. Load Douyin BGM and build smooth ducking envelope
    bgm_path = ROOT / "public" / TL["bgmFile"]
    bgm = decode_stereo_48k(bgm_path, max_sec=total_sec + 1.0)
    if len(bgm) < n_samples:
        reps = int(math.ceil(n_samples / len(bgm)))
        bgm = np.tile(bgm, (reps, 1))
    bgm = bgm[:n_samples].copy()

    # Build speaking mask for auto-ducking
    duck = np.full(n_samples, 0.30, dtype=np.float32)
    for sc in SCENES:
        s0 = int(((sc["startFrame"] + sc["voStartFrame"]) / FPS) * sr)
        s1 = int(((sc["startFrame"] + sc["voStartFrame"] + sc["voDurationFrames"]) / FPS) * sr)
        duck[max(0, s0) : min(n_samples, s1)] = 0.13
    # Smooth ducking transitions (~0.25s moving average)
    k_len = int(0.22 * sr)
    kernel = np.ones(k_len, dtype=np.float32) / k_len
    duck = np.convolve(duck, kernel, mode="same")
    # Smooth fade-out last 1.8 seconds
    fo = int(1.8 * sr)
    duck[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)

    mix += bgm * duck[:, None]

    # 2. Layer all 8 Edge-TTS voiceovers
    for sc in SCENES:
        vo_path = ROOT / "public" / sc["audioFile"]
        vo = decode_stereo_48k(vo_path)
        start_s = int(((sc["startFrame"] + sc["voStartFrame"]) / FPS) * sr)
        end_s = min(n_samples, start_s + len(vo))
        if end_s > start_s:
            mix[start_s:end_s] += vo[: end_s - start_s] * 1.12

    # 3. Layer all precision SFX cues
    for sc in SCENES:
        for sfx in sc["sfx"]:
            sfx_path = ROOT / "public" / sfx["file"]
            if not sfx_path.exists():
                continue
            arr = decode_stereo_48k(sfx_path)
            start_s = int(((sc["startFrame"] + sfx["frame"]) / FPS) * sr)
            end_s = min(n_samples, start_s + len(arr))
            if end_s > start_s:
                mix[start_s:end_s] += arr[: end_s - start_s] * float(sfx["volume"]) * 0.72

    # Soft limiter to prevent clipping
    peak = float(np.max(np.abs(mix)))
    if peak > 0.96:
        mix = mix * (0.96 / peak)

    wav_path = OUT_DIR / "mixed_audio.wav"
    pcm16 = (np.clip(mix, -1.0, 1.0) * 32767.0).astype(np.int16)
    cmd = [
        FFMPEG, "-y",
        "-f", "s16le", "-ar", str(sr), "-ac", "2", "-i", "-",
        str(wav_path),
    ]
    subprocess.run(cmd, input=pcm16.tobytes(), stderr=subprocess.DEVNULL, check=True)
    print(f"Mixed audio -> {wav_path} ({total_sec:.2f}s, peak={peak:.2f})")
    return wav_path


def main():
    t0 = time.time()
    render_cover()
    wav_path = mix_audio()

    out_mp4 = OUT_DIR / "video.mp4"
    ffmpeg_cmd = [
        FFMPEG, "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{W}x{H}",
        "-pix_fmt", "rgb24",
        "-r", str(FPS),
        "-i", "-",
        "-i", str(wav_path),
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "19",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        "-shortest",
        str(out_mp4),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    workers = min(8, os.cpu_count() or 4)
    print(f"Rendering {TOTAL_FRAMES} frames ({TOTAL_FRAMES/FPS:.2f}s) with {workers} workers...")
    batch_size = 64
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for start in range(0, TOTAL_FRAMES, batch_size):
            end = min(TOTAL_FRAMES, start + batch_size)
            frames = list(ex.map(render_frame_rgb, range(start, end)))
            for raw in frames:
                proc.stdin.write(raw)
            if start % 512 == 0 or end == TOTAL_FRAMES:
                pct = 100.0 * end / TOTAL_FRAMES
                print(f"  Progress: {end}/{TOTAL_FRAMES} ({pct:.1f}%) | elapsed={time.time()-t0:.1f}s", flush=True)

    proc.stdin.close()
    err = proc.stderr.read().decode(errors="ignore")
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg failed (rc={rc}):\n{err[-1500:]}")
    # Remove intermediate wav to keep output clean
    wav_path.unlink(missing_ok=True)
    size_mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"\nDONE! Rendered {out_mp4} ({size_mb:.2f} MB) in {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
