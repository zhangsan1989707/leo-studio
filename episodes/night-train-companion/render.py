#!/opt/homebrew/bin/python3.13
"""
Standalone Cinematic Essay Renderer:
《有些人的出现，只是陪你走一段夜路》(night-train-companion)

Style: 暗夜暖金·纯中文对比视觉散文 (1280x720, 30fps, 54.0s, Silent -an output)
Features:
- 0.0-5.2s Left-vs-Right instant contrast hook (执着同行到底 vs 珍惜同程夜路)
- 5.2-17.5s Vintage green night-train curved window + rushing starlight & town lights + warm tea steam + route pill
- 17.5-28.5s Rainy small-town station platform + glowing amber platform lamps + two silhouettes parting
- 28.5-38.5s Train restarting down converging dual perspective rails + receding lamp into golden star + lone silhouette
- 38.5-54.0s Midnight -> Golden Dawn sunrise illuminating rails in warm gold + floating fireflies
- Outputs silent MP4 (night-train-companion_silent.mp4) + seamless covers + publish info
"""

from __future__ import annotations

import math
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path("/Users/USER/project/leo-studio")
sys.path.insert(0, str(ROOT / "episodes"))

from _cinematic_essay_lib import (  # noqa: E402
    BG_DAWN,
    BG_NIGHT,
    CORAL,
    FPS,
    GOLD,
    H,
    SILVER,
    TEAL,
    W,
    WARM_SUB,
    WHITE,
    build_seamless_covers,
    clamp,
    draw_pure_zh_captions,
    draw_split_hook_chrome,
    ease_io,
    ease_out,
    font,
    lerp,
    lerp_rgb,
)

SLUG = "night-train-companion"
DURATION = 54.0
EP_DIR = ROOT / "episodes" / SLUG
OUT_DIR = ROOT / "out" / SLUG

_RNG = np.random.default_rng(2026121402)
STARS = [
    (
        float(_RNG.uniform(20, W - 20)),
        float(_RNG.uniform(18, H * 0.58)),
        float(_RNG.uniform(1.0, 2.2)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.4, 1.0)),
    )
    for _ in range(95)
]
RAIN_DROPS = [
    (
        float(_RNG.uniform(0.0, 1.0)),
        float(_RNG.uniform(0.0, 1.0)),
        float(_RNG.uniform(0.75, 1.3)),
        int(_RNG.integers(14, 24)),
        int(_RNG.integers(50, 115)),
    )
    for _ in range(105)
]
FIREFLIES = [
    (
        float(_RNG.uniform(0.08, 0.92)),
        float(_RNG.uniform(0.24, 0.88)),
        float(_RNG.uniform(2.0, 4.8)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.03, 0.08)),
    )
    for _ in range(48)
]

CAPTIONS = [
    (0.0, 5.2, "有些人的出现，只是陪你走一段夜路", ["陪你走一段夜路"], "越执着同行到底越容易拉扯受伤，学会温柔释怀才算长大"),
    (5.2, 11.2, "人生就像一趟穿行在长夜里的绿皮火车", ["绿皮火车"], "沿途总有人上车，坐在你对面分一杯冒热气的清茶"),
    (11.2, 17.5, "车窗外星光和远镇灯火掠过，黑夜忽然就不难熬了", ["远镇灯火"], "你以为这一段路会一直走下去，直到广播报出对方的站名"),
    (17.5, 23.0, "雨夜小站的暖灯亮起，车门打开，晚风轻轻吹进车厢", ["雨夜小站"], "有些人到站了，不得不先下车去奔赴自己的下一程"),
    (23.0, 28.5, "没有争吵，也没有谁亏欠谁，只是彼此终点本来就不同", ["终点本来就不同"], "站台上的金色虚线，温柔地道出这一次体面告别"),
    (28.5, 33.5, "列车重新启动，两道铁轨在夜色里向远方缓缓交汇", ["列车重新启动"], "站台上那盏暖黄的灯越退越远，缩成黑夜里一颗金星"),
    (33.5, 38.5, "站在窗边的你比从前更稳了，眼神不再轻易被夜色动摇", ["更稳了"], "不必遗憾没能走到最后，在最黑的那段夜路里，他们照亮过你"),
    (38.5, 46.0, "谢谢每一段短暂却真诚的同行，你已经更有力量", ["短暂却真诚", "更有力量"], "清晨金光正把整条铁轨点亮，所有陪伴都变成了前行的底气"),
    (46.0, 54.0, "祝你前路灯火长明，也祝下车的人一路平安", ["灯火长明", "一路平安"], "愿我们都在各自的轨道上，继续奔赴下一场天亮"),
]


def _draw_glow_circle(
    overlay: Image.Image,
    cx: float,
    cy: float,
    radius: float,
    color: tuple[int, int, int],
    alpha: int,
) -> None:
    if alpha <= 2 or radius <= 1:
        return
    r = int(radius)
    size = r * 2 + 4
    patch = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pd = ImageDraw.Draw(patch, "RGBA")
    for k in range(5, 0, -1):
        rk = int(r * k / 5.0)
        ak = int(alpha * (1.0 - (k - 1) / 5.0) * 0.45)
        pd.ellipse((r + 2 - rk, r + 2 - rk, r + 2 + rk, r + 2 + rk), fill=(*color, ak))
    patch = patch.filter(ImageFilter.GaussianBlur(radius=max(2, r // 5)))
    overlay.alpha_composite(patch, (int(cx - r - 2), int(cy - r - 2)))


def _draw_person(
    overlay: Image.Image,
    d: ImageDraw.ImageDraw,
    fx: float,
    fy: float,
    scale: float,
    rim_col: tuple[int, int, int],
    alpha: int = 255,
    facing: int = 1,
    lantern: bool = False,
    lantern_phase: float = 0.0,
    warm_mix: float = 0.0,
) -> None:
    if alpha <= 2:
        return
    s = scale
    body = lerp_rgb((10, 16, 26), (24, 17, 14), warm_mix)
    d.ellipse((fx - 26 * s, fy - 5 * s, fx + 26 * s, fy + 6 * s), fill=(3, 5, 10, int(alpha * 0.58)))
    d.line((fx - 5 * s, fy - 38 * s, fx - 6 * s, fy), fill=(*body, alpha), width=max(2, int(6.5 * s)))
    d.line((fx + 5 * s, fy - 38 * s, fx + 6 * s, fy), fill=(*body, alpha), width=max(2, int(6.5 * s)))
    coat = [
        (fx - 13 * s, fy - 24 * s),
        (fx + 13 * s, fy - 24 * s),
        (fx + 15 * s, fy - 74 * s),
        (fx - 14 * s, fy - 74 * s),
    ]
    d.polygon(coat, fill=(*body, alpha))
    rx = fx + (14 if facing >= 0 else -14) * s
    d.line([(rx, fy - 24 * s), (rx + facing * 1 * s, fy - 74 * s)], fill=(*rim_col, int(alpha * 0.9)), width=max(2, int(2.4 * s)))
    hx, hy = fx, fy - 87 * s
    hr = 11.0 * s
    d.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=(*body, alpha))
    if facing >= 0:
        d.arc((hx - hr, hy - hr, hx + hr, hy + hr), start=-60, end=65, fill=(*rim_col, int(alpha * 0.9)), width=max(2, int(2.2 * s)))
    else:
        d.arc((hx - hr, hy - hr, hx + hr, hy + hr), start=115, end=240, fill=(*rim_col, int(alpha * 0.9)), width=max(2, int(2.2 * s)))

    if lantern:
        hand_x, hand_y = fx + facing * 22 * s, fy - 50 * s
        d.line((fx + facing * 10 * s, fy - 66 * s, hand_x, hand_y), fill=(*body, alpha), width=max(2, int(4 * s)))
        lx = hand_x + math.sin(lantern_phase) * 2.0 * s
        ly = hand_y + 11 * s
        d.line((hand_x, hand_y, lx, ly - 5 * s), fill=(*GOLD, int(alpha * 0.88)), width=max(1, int(1.6 * s)))
        _draw_glow_circle(overlay, lx, ly, 28 * s, GOLD, int(alpha * 0.85))
        d.rounded_rectangle((lx - 4 * s, ly - 5.5 * s, lx + 4 * s, ly + 5.5 * s), radius=max(1, int(2 * s)), fill=(255, 232, 168, alpha), outline=(*GOLD, alpha))


def _draw_act1_split_hook(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float) -> None:
    draw_split_hook_chrome(
        d,
        left_pill="执着同行到底",
        left_val="越拉扯越痛",
        left_sub="总怕离别 · 困在告别那一刻",
        right_pill="珍惜同程夜路",
        right_badge="温柔释怀",
        right_val="曾照亮黑夜",
        right_sub="不必遗憾 · 感谢真诚陪过一程",
    )

    # Left panel: broken dashed cold rail + pulling apart
    pull = math.sin(t * 2.4) * 6.0
    for k in range(5):
        x0 = 132 + k * 42
        y0 = 468 - k * 14
        d.line((x0, y0, x0 + 26, y0 - 9), fill=(*SILVER, 190), width=4)
    # Jagged snap gap in middle, then dropping broken cold rail on right half
    for k in range(5):
        x0 = 368 + k * 42
        y0 = 408 + k * 14
        d.line((x0, y0, x0 + 26, y0 + 9), fill=(*CORAL, 180), width=4)
    # Coral spark / tension cross at break
    d.line((336, 376, 356, 396), fill=(*CORAL, 220), width=3)
    d.line((356, 376, 336, 396), fill=(*CORAL, 220), width=3)

    _draw_person(overlay, d, 250 - pull, 494, scale=0.92, rim_col=SILVER, alpha=230, facing=-1)
    _draw_person(overlay, d, 442 + pull, 494, scale=0.92, rim_col=CORAL, alpha=230, facing=1)

    # Right panel: continuous golden glowing track + two silhouettes with lantern
    pts_top, pts_bot = [], []
    for i in range(36):
        u = i / 35.0
        px = lerp(708, 1164, u)
        py = 465 - math.sin(u * math.pi * 0.65) * 42
        pts_top.append((px, py - 4))
        pts_bot.append((px, py + 4))
    _draw_glow_circle(overlay, 934, 435, 85, GOLD, 65)
    d.line(pts_top, fill=(*GOLD, 245), width=3)
    d.line(pts_bot, fill=(*GOLD, 185), width=2)
    for k in range(10):
        u = k / 9.0
        px = lerp(724, 1148, u)
        py = 465 - math.sin(u * math.pi * 0.65) * 42
        d.line((px - 4, py - 9, px + 4, py + 9), fill=(*GOLD, 165), width=3)

    _draw_person(overlay, d, 886, 488, scale=0.96, rim_col=GOLD, alpha=250, facing=1, lantern=True, lantern_phase=t * 2.5, warm_mix=0.5)
    _draw_person(overlay, d, 974, 488, scale=0.92, rim_col=GOLD, alpha=245, facing=-1, warm_mix=0.5)


def _draw_act2_train_window(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    if alpha <= 2:
        return
    p2 = clamp((t - 5.2) / 12.3)

    # Vintage dark-green train wall framing a large curved panoramic night window
    d.rectangle((0, 128, W, H), fill=(11, 24, 21, alpha))
    wx0, wy0, wx1, wy1 = 230, 152, 1050, 520
    # Outer brass/wood window frame
    d.rounded_rectangle((wx0 - 16, wy0 - 16, wx1 + 16, wy1 + 16), radius=42, fill=(28, 46, 38, alpha), outline=(*GOLD, int(alpha * 0.62)), width=3)
    # Night sky inside curved window
    d.rounded_rectangle((wx0, wy0, wx1, wy1), radius=32, fill=(5, 10, 20, alpha), outline=(66, 92, 78, alpha), width=2)

    # Distant rolling hill silhouettes rushing past inside window
    hill_pts = [(wx0 + 4, wy1 - 4)]
    for i in range(42):
        u = i / 41.0
        hx = lerp(wx0 + 4, wx1 - 4, u)
        hy_h = wy1 - 68 - 28 * math.sin(u * 5.2 + t * 1.1) - 14 * math.cos(u * 11.0 + t * 2.1)
        hill_pts.append((hx, hy_h))
    hill_pts.append((wx1 - 4, wy1 - 4))
    d.polygon(hill_pts, fill=(11, 19, 32, alpha))

    # Streaming starlight & distant warm town lights rushing past (right -> left)
    for k in range(18):
        spd = 190.0 + (k % 4) * 85.0
        sx = wx1 - 16 - ((t * spd + k * 78.0) % (wx1 - wx0 - 40))
        sy = wy0 + 36 + (k * 43) % 210
        streak = 18 + (k % 3) * 14
        col = GOLD if k % 3 == 0 else WHITE
        d.line((sx, sy, min(wx1 - 8, sx + streak), sy), fill=(*col, int(alpha * 0.78)), width=2)

    for k in range(11):
        spd = 260.0 + (k % 3) * 70.0
        tx = wx1 - 24 - ((t * spd + k * 115.0) % (wx1 - wx0 - 48))
        ty = wy1 - 36 - (k % 4) * 14
        _draw_glow_circle(overlay, tx, ty, 14, GOLD, int(alpha * 0.62))
        d.ellipse((tx - 4, ty - 4, tx + 4, ty + 4), fill=(255, 224, 142, alpha))

    # Window center horizontal bar & faint diagonal glass reflection
    d.line((wx0 + 6, wy0 + 130, wx1 - 6, wy0 + 130), fill=(36, 56, 46, alpha), width=6)
    d.line((340, wy0 + 28, 445, wy1 - 24), fill=(195, 228, 232, int(alpha * 0.12)), width=12)
    d.line((375, wy0 + 28, 480, wy1 - 24), fill=(195, 228, 232, int(alpha * 0.08)), width=6)

    # Wooden window table & warm seats in foreground
    d.polygon([(0, 520), (W, 520), (W, H), (0, H)], fill=(18, 32, 26, alpha))
    d.rounded_rectangle((360, 504, 920, 536), radius=10, fill=(84, 56, 34, alpha), outline=(*GOLD, int(alpha * 0.55)), width=2)

    # Two silhouettes seated softly on left & right of window table
    _draw_glow_circle(overlay, 640, 485, 85, GOLD, int(alpha * 0.42))
    _draw_person(overlay, d, 305, 610, scale=1.22, rim_col=GOLD, alpha=alpha, facing=1, warm_mix=0.45)
    _draw_person(overlay, d, 975, 610, scale=1.18, rim_col=GOLD, alpha=alpha, facing=-1, warm_mix=0.45)

    # Warm teacup on table + rising smooth steam curves
    d.rounded_rectangle((618, 476, 662, 504), radius=6, fill=(242, 234, 218, alpha), outline=(*GOLD, alpha), width=2)
    for k in range(4):
        pts = []
        for j in range(18):
            u = j / 17.0
            sx = 628 + k * 7 + math.sin(u * 5.2 - t * 3.0 + k * 1.3) * (5.0 + u * 8.0)
            sy = 472 - u * 78
            pts.append((sx, sy))
        d.line(pts, fill=(255, 242, 218, int(alpha * 0.62)), width=2)

    # Live route progress pill: 旅途进度：第 1 站 -> 第 3 站
    station = 1 + int(clamp(p2 * 2.99))
    d.rounded_rectangle((845, 585, 1218, 668), radius=16, fill=(10, 18, 24, int(alpha * 0.88)), outline=(*GOLD, int(alpha * 0.82)), width=2)
    d.text((868, 598), "旅途进度：第 1 站 → 第 3 站", font=font("zh", 22), fill=(*GOLD, alpha))
    # Mini station dots
    for idx_s in range(3):
        dx = 882 + idx_s * 52
        dy = 644
        active = (idx_s + 1) <= station
        if idx_s < 2:
            d.line((dx, dy, dx + 52, dy), fill=(*(GOLD if active else SILVER), int(alpha * 0.7)), width=2)
        d.ellipse((dx - 6, dy - 6, dx + 6, dy + 6), fill=(*(GOLD if active else (46, 62, 74)), alpha))
    d.text((1038, 632), f"当前第 {station} 站", font=font("zh", 20), fill=(*SILVER, alpha))


def _draw_act3_station_platform(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    if alpha <= 2:
        return
    p3 = clamp((t - 17.5) / 11.0)
    hy = int(H * 0.67)

    # Rainy small-town station platform deck & yellow safety line
    d.rectangle((0, hy, W, H), fill=(15, 21, 30, alpha))
    d.line((0, hy, W, hy), fill=(62, 78, 94, alpha), width=3)
    d.rectangle((0, hy + 24, W, hy + 34), fill=(212, 168, 56, int(alpha * 0.85)))

    # Parked vintage green train carriage on right edge
    tx0 = lerp(740, 810, p3 * 0.25)
    d.rounded_rectangle((tx0, 210, W + 40, hy + 6), radius=12, fill=(18, 52, 42, alpha), outline=(64, 102, 86, alpha), width=2)
    for kx in (tx0 + 48, tx0 + 210, tx0 + 372):
        d.rounded_rectangle((kx, 265, kx + 125, 365), radius=8, fill=(255, 210, 128, int(alpha * 0.88)), outline=(48, 72, 62, alpha), width=2)

    # Platform steel canopy pillars & glowing amber platform lamps with soft halo
    for lx in (250, 610):
        d.line((lx, 175, lx, hy), fill=(42, 54, 64, alpha), width=8)
        d.polygon([(lx - 32, 225), (lx + 32, 225), (lx + 18, 198), (lx - 18, 198)], fill=(54, 68, 78, alpha))
        _draw_glow_circle(overlay, lx, 232, 145, (255, 198, 96), int(alpha * 0.56))
        d.ellipse((lx - 14, 224, lx + 14, 244), fill=(255, 232, 168, alpha))
        # Soft light cone onto wet platform
        d.polygon([(lx - 22, 240), (lx + 22, 240), (lx + 150, hy + 45), (lx - 150, hy + 45)], fill=(255, 198, 96, int(alpha * 0.14)))

    # Gentle puddle ripples on wet platform
    for k in range(9):
        ph = (t * 0.8 + k * 0.27) % 1.0
        rx = 130 + (k * 105) % 920
        ry = hy + 52 + (k * 29) % 130
        rad = lerp(6, 38, ph)
        col_r = GOLD if rx < 700 else SILVER
        d.ellipse((rx - rad, ry - rad * 0.28, rx + rad, ry + rad * 0.28), outline=(*col_r, int(alpha * (1.0 - ph) * 0.52)), width=2)

    # Two silhouettes parting gently on platform with soft golden distance line
    x_left = lerp(520, 385, ease_io(p3))
    x_right = lerp(640, 725, ease_io(p3))
    _draw_person(overlay, d, x_left, hy + 28, scale=1.24, rim_col=GOLD, alpha=alpha, facing=1, warm_mix=0.45)
    _draw_person(overlay, d, x_right, hy + 28, scale=1.28, rim_col=GOLD, alpha=alpha, facing=-1, warm_mix=0.45)

    # Soft golden dashed distance line between them
    ly_mid = hy - 35
    x_a, x_b = x_left + 32, x_right - 32
    if x_b > x_a + 18:
        step = 18
        cur = x_a
        while cur < x_b:
            d.line((cur, ly_mid, min(x_b, cur + 10), ly_mid), fill=(*GOLD, int(alpha * 0.85)), width=3)
            cur += step

    # Gentle diagonal rain streaks
    for px, py, spd, ln, ra in RAIN_DROPS:
        x = ((px * W - t * spd * 62.0) % (W + 60)) - 30
        y = ((py * H + t * spd * 320.0) % (H + 60)) - 30
        d.line((x, y, x - 3, y + ln), fill=(188, 224, 232, int(ra * alpha / 255.0)), width=1)


def _draw_act4_departing_rails(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    if alpha <= 2:
        return
    p4 = clamp((t - 28.5) / 10.0)
    hy = int(H * 0.56)
    vp_x = W * 0.52

    # Dark ground below horizon
    d.polygon([(0, hy), (W, hy), (W, H), (0, H)], fill=(8, 13, 22, alpha))
    d.line((0, hy, W, hy), fill=(*GOLD, int(alpha * 0.35)), width=2)

    # Converging dual perspective rails with animated rushing wooden sleepers
    speed = lerp(0.8, 3.2, ease_io(p4))
    for k in range(16):
        z = ((k / 16.0) + (t * speed) * 0.25) % 1.0
        z_p = z ** 1.85
        sy = lerp(hy + 4, H - 6, z_p)
        sw = lerp(18, 430, z_p)
        d.line((vp_x - sw, sy, vp_x + sw, sy), fill=(48, 56, 68, int(alpha * (0.35 + 0.65 * z_p))), width=max(1, int(lerp(1, 8, z_p))))

    for side in (-1, 1):
        d.line((vp_x + side * 8, hy, vp_x + side * 365, H), fill=(*SILVER, int(alpha * 0.85)), width=4)
        d.line((vp_x + side * 6, hy, vp_x + side * 361, H), fill=(*GOLD, int(alpha * 0.45)), width=2)

    # Receding warm amber platform lamp shrinking into a bright golden star
    lamp_u = ease_out(p4)
    lx = lerp(vp_x + 150, vp_x + 12, lamp_u)
    ly = lerp(hy - 22, hy - 10, lamp_u)
    glow_r = lerp(120, 26, lamp_u)
    _draw_glow_circle(overlay, lx, ly, glow_r, GOLD, int(alpha * 0.85))
    star_r = lerp(12, 4, lamp_u)
    d.ellipse((lx - star_r, ly - star_r, lx + star_r, ly + star_r), fill=(255, 240, 188, alpha))
    # Subtle star cross glint as it shrinks into a golden star
    glint = lerp(8, 22, lamp_u)
    d.line((lx - glint, ly, lx + glint, ly), fill=(255, 238, 180, int(alpha * 0.85)), width=2)
    d.line((lx, ly - glint, lx, ly + glint), fill=(255, 238, 180, int(alpha * 0.85)), width=2)

    # Foreground train window frame on left + lone silhouette standing steadier
    d.rectangle((0, 120, 310, H), fill=(12, 24, 21, int(alpha * 0.92)))
    d.rounded_rectangle((46, 165, 275, 540), radius=24, fill=(7, 13, 22, alpha), outline=(*GOLD, int(alpha * 0.55)), width=3)
    _draw_glow_circle(overlay, 178, 435, 65, GOLD, int(alpha * 0.45))
    _draw_person(overlay, d, 182, 535, scale=1.28, rim_col=GOLD, alpha=alpha, facing=1, warm_mix=lerp(0.35, 0.75, p4))


def _draw_act5_dawn_rails(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, warm_mix: float, alpha: int) -> None:
    if alpha <= 2:
        return
    hy = int(H * 0.60)
    vp_x = W * 0.58

    # Rising golden sun directly above the converging rails horizon
    sun_y = lerp(hy + 45, hy - 42, ease_out(warm_mix))
    _draw_glow_circle(overlay, vp_x, sun_y, 300 * warm_mix + 75, (245, 168, 76), int(alpha * (0.35 + 0.55 * warm_mix)))
    _draw_glow_circle(overlay, vp_x, sun_y, 130 * warm_mix + 35, (255, 228, 158), int(alpha * (0.45 + 0.5 * warm_mix)))
    r_sun = 44 * warm_mix + 16
    d.ellipse((vp_x - r_sun, sun_y - r_sun, vp_x + r_sun, sun_y + r_sun), fill=(255, 238, 188, int(alpha * (0.45 + 0.55 * warm_mix))))

    # Morning earth ground & golden horizon glow
    d.polygon([(0, hy), (W, hy), (W, H), (0, H)], fill=(*lerp_rgb((9, 14, 24), (32, 21, 16), warm_mix), alpha))
    d.line((0, hy, W, hy), fill=(*GOLD, int(alpha * (0.4 + 0.55 * warm_mix))), width=2)

    # Converging perspective rails gleaming in warm golden dawn light
    for k in range(14):
        z = (k / 13.0) ** 1.7
        sy = lerp(hy + 6, H - 8, z)
        sw = lerp(16, 440, z)
        col_sl = lerp_rgb((46, 56, 72), (105, 72, 42), warm_mix)
        d.line((vp_x - sw, sy, vp_x + sw, sy), fill=(*col_sl, int(alpha * (0.4 + 0.55 * z))), width=max(1, int(lerp(1, 7, z))))

    rail_col = lerp_rgb(SILVER, GOLD, warm_mix)
    for side in (-1, 1):
        d.line((vp_x + side * 8, hy, vp_x + side * 380, H), fill=(*rail_col, int(alpha * 0.92)), width=5)

    # Foreground dark overlook ridge on left + traveler standing steady with lantern
    d.polygon([(0, H), (0, hy + 68), (295, hy + 52), (480, H)], fill=(*lerp_rgb((7, 11, 20), (20, 14, 12), warm_mix), alpha))
    _draw_person(overlay, d, 220, hy + 60, scale=1.22, rim_col=GOLD, alpha=alpha, facing=1, lantern=True, lantern_phase=t * 2.2, warm_mix=warm_mix)

    # Floating golden fireflies
    for fx, fy, fr, ph, spd in FIREFLIES:
        mx = fx * W + math.sin(t * 0.9 + ph) * 20.0
        my = ((fy * H - t * spd * 130.0) % (H - 120)) + 100
        a_f = int(alpha * (0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * 2.8 + ph))))
        _draw_glow_circle(overlay, mx, my, fr * 2.6, GOLD, int(a_f * 0.4))
        d.ellipse((mx - fr, my - fr, mx + fr, my + fr), fill=(255, 232, 165, a_f))


def render_frame(idx: int, with_captions: bool = True) -> Image.Image:
    t = idx / float(FPS)
    warm_mix = ease_io(clamp((t - 38.0) / 4.2))

    bg_arr = BG_NIGHT * (1.0 - warm_mix) + BG_DAWN * warm_mix
    img = Image.fromarray(np.clip(bg_arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay, "RGBA")

    star_vis = clamp(1.0 - warm_mix * 0.78)
    for sx, sy, sr, ph, br in STARS:
        tw = 0.55 + 0.45 * math.sin(t * 2.1 + ph)
        a = int(210 * br * tw * star_vis)
        if a > 8:
            col = GOLD if ph > 4.6 else WHITE
            d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*col, a))

    if t < 5.2:
        _draw_act1_split_hook(overlay, d, t)
    elif t < 17.5:
        a = int(255 * min(clamp((t - 5.2) / 0.40), clamp((17.5 - t) / 0.40)))
        _draw_act2_train_window(overlay, d, t, a)
    elif t < 28.5:
        a = int(255 * min(clamp((t - 17.5) / 0.40), clamp((28.5 - t) / 0.40)))
        _draw_act3_station_platform(overlay, d, t, a)
    elif t < 38.5:
        a = int(255 * min(clamp((t - 28.5) / 0.40), clamp((38.5 - t) / 0.40)))
        _draw_act4_departing_rails(overlay, d, t, a)
    else:
        a = int(255 * clamp((t - 38.5) / 0.45))
        _draw_act5_dawn_rails(overlay, d, t, warm_mix, a)

    if with_captions:
        draw_pure_zh_captions(d, CAPTIONS, t, warm_mix)

    img.alpha_composite(overlay)
    rgb = img.convert("RGB")
    fade = min(clamp(t / 0.15), clamp((DURATION - t) / 0.8))
    if fade < 0.999:
        arr = (np.asarray(rgb, dtype=np.float32) * fade).astype(np.uint8)
        return Image.fromarray(arr, "RGB")
    return rgb


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_mp4 = OUT_DIR / f"{SLUG}_silent.mp4"
    n_frames = int(DURATION * FPS)

    cmd = [
        "/opt/homebrew/bin/ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-an",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for idx in range(n_frames):
        proc.stdin.write(render_frame(idx, True).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg failed for {SLUG}")

    clean_hero = render_frame(int(46.0 * FPS), False)
    build_seamless_covers(
        clean_hero,
        OUT_DIR,
        badge_text="人生感悟",
        title_16x9=("有些人的出现", "只陪你走一段夜路"),
        title_3x4=("有些人的出现", "只陪你走夜路"),
        bottom_pill="不必遗憾到站告别 · 曾被温柔照亮",
    )
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover_3x4.png")
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover.png")

    tags = ["人生感悟", "治愈系", "情感共鸣", "夜路同行", "视觉散文"]
    tag_line = "".join(f"#{t} " for t in tags)
    pub_txt = (
        "========================================\n"
        "抖音 / 视频号发布文案（暗夜暖金·54秒精炼版）\n"
        "========================================\n\n"
        "【主标题】\n"
        "有些人的出现，只是陪你走一段夜路\n\n"
        "【正文 + 标签】\n"
        "人生就像一趟穿行在长夜里的绿皮火车，有人陪你聊过天、分过热茶，到站时挥挥手先下了车。不必遗憾没能走到最后，在最黑的那段夜路里，他们曾真诚地照亮过你。\n\n"
        f"{tag_line}\n\n"
        "【置顶首评】\n"
        "你生命里有没有这样一位已经下车、但曾经照亮过你的同行者？\n"
    )
    (OUT_DIR / "douyin_publish_info.txt").write_text(pub_txt, encoding="utf-8")
    print(f"Rendered silent video: {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB, {DURATION:.1f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
