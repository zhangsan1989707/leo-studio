#!/opt/homebrew/bin/python3.13
"""
Standalone Cinematic Essay Renderer (Silent Master):
「能让你安静下来的人，才是对的人」(quiet-beside-you)

Style: 暗夜暖金·纯中文对比视觉散文 (1280x720, 30fps, 54.0s, Silent / Zero Audio Track)
Features:
- 0.0-5.2s Left-vs-Right instant contrast hook (消耗你的关系 85 dB 喧嚣内耗 vs 对的人在身边 沉默也觉安稳)
- 5.2-17.0s Noisy neon intersection with rushing light trails + jagged audio spectrum bars + live pill 85 dB
- 17.0-28.5s Stepping onto dusk rooftop: jagged spectrum flattens into gentle ripples + twilight lavender-amber shift
- 28.5-38.5s Rooftop dusk silhouette skyline + twinkling city lights + drifting petals + two silhouettes side by side
- 38.5-54.0s Twilight -> Golden Dawn glow + warm halo behind the two silhouettes + shimmering horizon reflections
- Outputs silent MP4 (out/quiet-beside-you/quiet-beside-you_silent.mp4) + 16:9 / 3:4 / 6:7 covers
"""

from __future__ import annotations

import math
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path("/Users/USER/project/kepu-video")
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
    make_vertical_gradient,
)

SLUG = "quiet-beside-you"
DURATION = 54.0
EP_DIR = ROOT / "episodes" / SLUG
OUT_DIR = ROOT / "out" / SLUG

ROSE_GOLD = (244, 178, 146)
COOL_BLUE = (130, 176, 224)
LAVENDER = (182, 146, 214)

BG_TWILIGHT = make_vertical_gradient((16, 15, 34), (72, 46, 74), (24, 18, 32), horizon_y=0.66)

_RNG = np.random.default_rng(20261215)

STARS = [
    (
        float(_RNG.uniform(18, W - 18)),
        float(_RNG.uniform(16, H * 0.56)),
        float(_RNG.uniform(1.0, 2.3)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.4, 1.0)),
    )
    for _ in range(95)
]

# City skyline buildings: (x, width, height, layer_0_back_1_front)
SKYLINE_BUILDINGS = [
    (
        i * 42.0 + float(_RNG.uniform(-6, 6)),
        float(_RNG.uniform(32, 56)),
        float(_RNG.uniform(75, 225)),
        i % 2,
    )
    for i in range(32)
]

# Twinkling city window lights: (x, y_offset_from_hy, phase)
CITY_WINDOWS = [
    (
        float(_RNG.uniform(18, W - 18)),
        float(_RNG.uniform(12, 165)),
        float(_RNG.uniform(0.0, 6.28)),
    )
    for _ in range(130)
]

# Drifting warm light petals / fireflies
PETALS = [
    (
        float(_RNG.uniform(40, W - 40)),
        float(_RNG.uniform(120, H - 100)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.6, 1.45)),
        float(_RNG.uniform(2.0, 4.0)),
    )
    for _ in range(36)
]

# Neon intersection signs: (x, y, w, h, col)
NEON_SIGNS = [
    (95, 210, 44, 130, CORAL),
    (168, 250, 36, 96, TEAL),
    (265, 190, 52, 145, (238, 128, 174)),
    (368, 268, 40, 88, GOLD),
    (860, 238, 42, 110, TEAL),
    (955, 195, 56, 140, CORAL),
    (1065, 245, 38, 95, (238, 128, 174)),
    (1145, 210, 46, 125, GOLD),
]

CAPTIONS = [
    (0.15, 5.2, "能让你安静下来的人，才是对的人", ["安静下来"], "消耗你的关系让人心累，对的人让你卸下防备"),
    (5.4, 11.2, "这个世界太吵了，到处都在催你赶路", ["太吵了"], "连和人相处，也常常需要小心翼翼地找话题"),
    (11.4, 17.0, "怕冷场、怕尴尬，连沉默都要硬撑", ["连沉默都要硬撑"], "越是费力维持的关系，内心噪音就越大"),
    (17.3, 23.0, "直到你遇到那样一个人，喧嚣瞬间褪去", ["喧嚣瞬间褪去"], "在他面前，不用假装完美，也不用刻意找话"),
    (23.2, 28.5, "哪怕并肩走到傍晚天台，什么都不说", ["什么都不说"], "心跳会慢慢放缓，所有紧绷都跟着松弛下来"),
    (28.8, 38.3, "真正舒服的关系，从不需要费力讨好", ["舒服的关系"], "风吹过来时，心里的焦虑都在那一刻悄悄落地"),
    (38.6, 46.2, "热闹的人很多，能接住你沉默的人很少", ["接住你沉默"], "遇到了请好好珍惜"),
    (46.4, 53.7, "愿你早日遇见那个人", ["遇见那个人"], "在彼此身边做最松弛的自己"),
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
        ak = int(alpha * (1.0 - (k - 1) / 5.0) * 0.46)
        pd.ellipse((r + 2 - rk, r + 2 - rk, r + 2 + rk, r + 2 + rk), fill=(*color, ak))
    patch = patch.filter(ImageFilter.GaussianBlur(radius=max(2, r // 5)))
    overlay.alpha_composite(patch, (int(cx - r - 2), int(cy - r - 2)))


def _draw_person(
    overlay: Image.Image,
    d: ImageDraw.ImageDraw,
    foot_x: float,
    foot_y: float,
    scale: float,
    facing: int,
    variant: str,
    t: float,
    walk_phase: float,
    rim_col: tuple[int, int, int],
    aura_strength: float,
    warm_mix: float,
    alpha: int = 255,
    wind: float = 0.4,
) -> None:
    """Graceful matte-obsidian silhouette with rim light, ground reflection & subtle breeze motion."""
    if alpha <= 2:
        return
    s = scale * (1.0 if variant == "male" else 0.92)
    body = lerp_rgb((11, 15, 25), (22, 15, 14), warm_mix)
    f = float(facing)

    d.ellipse((foot_x - 24 * s, foot_y - 4 * s, foot_x + 24 * s, foot_y + 6 * s), fill=(4, 6, 12, int(alpha * 0.65)))
    if aura_strength > 0.05:
        _draw_glow_circle(overlay, foot_x, foot_y - 46 * s, 44 * s, rim_col, int(alpha * 0.36 * aura_strength))

    stride = math.sin(walk_phase) * 8.0 * s
    bob = abs(math.cos(walk_phase)) * 2.0 * s if abs(walk_phase) > 1e-4 else 0.0
    by = foot_y - bob

    d.line((foot_x - 3 * s, by - 32 * s, foot_x - 3 * s - stride, foot_y), fill=(*body, alpha), width=max(2, int(5.4 * s)))
    d.line((foot_x + 3 * s, by - 32 * s, foot_x + 3 * s + stride, foot_y), fill=(*body, alpha), width=max(2, int(5.4 * s)))

    if variant == "male":
        hem_sway = math.sin(t * 3.0) * 2.2 * wind * s
        coat = [
            (foot_x - 11 * s, by - 72 * s),
            (foot_x + 11 * s, by - 72 * s),
            (foot_x + 13 * s, by - 45 * s),
            (foot_x + 13 * s - hem_sway, by - 18 * s),
            (foot_x - 13 * s - hem_sway, by - 18 * s),
            (foot_x - 13 * s, by - 45 * s),
        ]
        d.polygon(coat, fill=(*body, alpha))
        d.line(
            [
                (foot_x + 10 * s * f, by - 72 * s),
                (foot_x + 13 * s * f, by - 45 * s),
                (foot_x + 11 * s * f, by - 19 * s),
            ],
            fill=(*rim_col, int(alpha * 0.92)),
            width=max(2, int(2.6 * s)),
        )
        hx, hy, hr = foot_x + 1.5 * s * f, by - 84 * s, 10.5 * s
        d.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=(*body, alpha))
        a0, a1 = (-65, 65) if facing > 0 else (115, 245)
        d.arc((hx - hr, hy - hr, hx + hr, hy + hr), start=a0, end=a1, fill=(*rim_col, int(alpha * 0.92)), width=max(2, int(2.2 * s)))
    else:
        flutter = math.sin(t * 3.8 + 0.8) * 4.2 * wind * s
        coat = [
            (foot_x - 9 * s, by - 70 * s),
            (foot_x + 9 * s, by - 70 * s),
            (foot_x + 13 * s, by - 42 * s),
            (foot_x + 17 * s - flutter * 0.4, by - 17 * s),
            (foot_x - 17 * s - flutter * 0.4, by - 17 * s),
            (foot_x - 12 * s, by - 42 * s),
        ]
        d.polygon(coat, fill=(*body, alpha))
        scarf = [
            (foot_x - 4 * s * f, by - 69 * s),
            (foot_x - 16 * s * f, by - 62 * s + flutter * 0.4),
            (foot_x - 24 * s * f, by - 52 * s + flutter),
            (foot_x - 18 * s * f, by - 49 * s + flutter),
            (foot_x - 8 * s * f, by - 61 * s),
        ]
        d.polygon(scarf, fill=(*lerp_rgb(body, rim_col, 0.34), alpha))
        d.line(
            [
                (foot_x + 8 * s * f, by - 70 * s),
                (foot_x + 12 * s * f, by - 42 * s),
                (foot_x + 16 * s * f, by - 18 * s),
            ],
            fill=(*rim_col, int(alpha * 0.92)),
            width=max(2, int(2.6 * s)),
        )
        hx, hy, hr = foot_x + 1.0 * s * f, by - 82 * s, 10.0 * s
        d.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=(*body, alpha))
        hair = [
            (hx - 4 * s * f, hy - 6 * s),
            (hx - 14 * s * f, hy + 4 * s + flutter * 0.35),
            (hx - 10 * s * f, hy + 14 * s + flutter * 0.45),
            (hx - 2 * s * f, hy + 8 * s),
        ]
        d.polygon(hair, fill=(*body, alpha))
        a0, a1 = (-65, 65) if facing > 0 else (115, 245)
        d.arc((hx - hr, hy - hr, hx + hr, hy + hr), start=a0, end=a1, fill=(*rim_col, int(alpha * 0.92)), width=max(2, int(2.2 * s)))


def _draw_act1_split_hook(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float) -> None:
    draw_split_hook_chrome(
        d,
        left_pill="消耗你的关系",
        left_val="85 dB 喧嚣内耗",
        left_sub="小心翼翼 · 拼命找话题怕冷场",
        right_pill="对的人在身边",
        right_badge="松弛同频",
        right_val="沉默也觉安稳",
        right_sub="卸下防备 · 什么都不说也很舒服",
    )

    # Left panel: jagged chaotic red/cyan spectrum + lone tense silhouette
    l_gy = 496
    d.line((112, l_gy, 580, l_gy), fill=(86, 98, 122, 170), width=2)
    pts_c = []
    pts_t = []
    for k in range(34):
        u = k / 33.0
        wx = lerp(118, 574, u)
        amp_c = 18.0 + 44.0 * abs(math.sin(t * 9.5 + k * 1.45)) * (0.5 + 0.5 * math.cos(k * 0.7 - t * 6.0))
        amp_t = 14.0 + 36.0 * abs(math.cos(t * 8.2 + k * 1.9))
        pts_c.append((wx, 348 - amp_c * (1 if k % 2 == 0 else -0.75)))
        pts_t.append((wx, 348 + amp_t * (0.8 if k % 2 == 0 else -0.95)))
        # Jagged vertical bar highlights
        bh = 10 + 38 * abs(math.sin(t * 10.5 + k * 1.7))
        col_b = CORAL if k % 2 == 0 else TEAL
        d.line((wx, l_gy - 4, wx, l_gy - 4 - bh), fill=(*col_b, 145), width=4)
    d.line(pts_c, fill=(*CORAL, 215), width=2)
    d.line(pts_t, fill=(*TEAL, 185), width=2)
    _draw_person(overlay, d, 346, l_gy, 0.96, 1, "male", t, 0.0, CORAL, 0.35, 0.0, 235, wind=0.6)

    # Right panel: two smooth synchronized golden sine waves + two silhouettes side by side
    r_gy = 496
    d.line((700, r_gy, 1168, r_gy), fill=(*GOLD, 200), width=2)
    wave_1 = []
    wave_2 = []
    for k in range(44):
        u = k / 43.0
        wx = lerp(708, 1160, u)
        env = math.sin(math.pi * u)
        wy1 = 352 + math.sin(u * 4.0 * math.pi - t * 2.6) * 24.0 * env
        wy2 = 352 + math.sin(u * 4.0 * math.pi - t * 2.6 + 0.45) * 18.0 * env
        wave_1.append((wx, wy1))
        wave_2.append((wx, wy2))
    d.line(wave_1, fill=(*GOLD, 225), width=3)
    d.line(wave_2, fill=(*ROSE_GOLD, 180), width=2)
    _draw_glow_circle(overlay, 934, r_gy - 52, 95, GOLD, 155)
    _draw_person(overlay, d, 912, r_gy, 0.98, 1, "female", t, 0.0, ROSE_GOLD, 0.72, 0.75, 250, wind=0.25)
    _draw_person(overlay, d, 956, r_gy + 2, 1.00, 1, "male", t, 0.0, GOLD, 0.72, 0.75, 250, wind=0.25)


def _draw_neon_city_noise(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    """5.2-17.0s: Noisy neon intersection with rushing light trails + jagged spectrum bars + lone silhouette + 85 dB pill."""
    if alpha <= 2:
        return
    road_y = int(H * 0.72)

    # Layered dark urban buildings
    for bx, bw, bh, layer in SKYLINE_BUILDINGS:
        if 380 < bx < 820 and layer == 0:
            bh_use = bh * 0.75
        else:
            bh_use = bh * 1.35
        col = (12, 14, 28) if layer == 0 else (18, 20, 38)
        d.rectangle((bx, road_y - bh_use, bx + bw, road_y), fill=(*col, int(alpha * 0.92)))

    # Glowing neon signs on flanks
    for nx, ny, nw, nh, col in NEON_SIGNS:
        flick = 0.80 + 0.20 * math.sin(t * 7.5 + nx)
        _draw_glow_circle(overlay, nx + nw * 0.5, ny + nh * 0.5, max(nw, nh) * 0.75, col, int(alpha * 0.35 * flick))
        d.rounded_rectangle((nx, ny, nx + nw, ny + nh), radius=6, fill=(*col, int(alpha * 0.28 * flick)), outline=(*col, int(alpha * 0.82 * flick)), width=2)

    # Street asphalt & neon wet reflections
    d.polygon([(0, road_y), (W, road_y), (W, H), (0, H)], fill=(9, 11, 22, int(alpha * 0.95)))
    d.line((0, road_y, W, road_y), fill=(*TEAL, int(alpha * 0.45)), width=2)

    # Rushing horizontal car/crowd light trails streaking across the intersection
    for k in range(16):
        y_l = road_y - 115 + (k % 5) * 24
        spd = 420.0 if k % 2 == 0 else -360.0
        seg_w = 180 + (k % 3) * 75
        if spd > 0:
            x_l = ((t * spd + k * 195.0) % (W + seg_w * 2)) - seg_w
        else:
            x_l = W - ((t * abs(spd) + k * 210.0) % (W + seg_w * 2))
        col = CORAL if k % 2 == 0 else TEAL
        d.line((x_l, y_l, x_l + seg_w, y_l), fill=(*col, int(alpha * 0.58)), width=3)
        d.line((x_l + 20, y_l, x_l + seg_w - 20, y_l), fill=(*WHITE, int(alpha * 0.42)), width=1)

    # Lone silhouette walking steadily through drifting city lights
    p2 = clamp((t - 5.2) / 11.8)
    walk_x = lerp(240, 560, ease_io(p2))
    _draw_person(overlay, d, walk_x, road_y + 18, 1.38, 1, "female", t, t * 3.8, COOL_BLUE, 0.48, 0.0, alpha, wind=0.75)

    # High-energy jagged audio spectrum bars across bottom
    bar_n = 48
    base_y = H - 36
    for i in range(bar_n):
        bx = lerp(110, W - 110, i / (bar_n - 1))
        bh = 16.0 + 72.0 * abs(math.sin(t * 9.5 + i * 0.85)) * (0.45 + 0.55 * abs(math.cos(t * 5.2 - i * 0.4)))
        col = CORAL if (i % 3 == 0) else (TEAL if i % 3 == 1 else (232, 138, 180))
        d.rounded_rectangle((bx - 6, base_y - bh, bx + 6, base_y), radius=3, fill=(*col, int(alpha * 0.82)))

    # Live telemetry pill: 内心噪音：85 dB
    px0, py0, px1, py1 = 928, 148, 1222, 198
    d.rounded_rectangle((px0, py0, px1, py1), radius=24, fill=(18, 12, 22, int(alpha * 0.88)), outline=(*CORAL, int(alpha * 0.88)), width=2)
    lbl = "内心噪音：85 dB"
    f_p = font("zh", 24)
    lw = d.textlength(lbl, font=f_p)
    d.text(((px0 + px1 - lw) * 0.5, py0 + 11), lbl, font=f_p, fill=(*CORAL, alpha))


def _draw_rooftop_dusk_and_dawn(
    overlay: Image.Image,
    d: ImageDraw.ImageDraw,
    t: float,
    calm_p: float,
    warm_mix: float,
    alpha: int,
) -> None:
    """
    17.0-54.0s unified rooftop world:
    - 17.0-28.5s: stepping onto dusk rooftop, jagged spectrum flattens into gentle breathing ripples, pill 85 dB -> 静谧同频
    - 28.5-38.5s: rooftop dusk skyline + twinkling city windows + drifting warm petals + two silhouettes side by side
    - 38.5-54.0s: golden dusk-dawn glow + warm golden halo behind the two silhouettes + shimmering horizon reflections
    """
    if alpha <= 2:
        return
    hy = int(H * 0.66)

    # Golden dusk-dawn sun glow behind the two silhouettes (peaks smoothly after 38.5s)
    sun_x = W * 0.50
    sun_y = lerp(hy + 45, hy - 58, ease_out(warm_mix))
    if warm_mix > 0.02:
        _draw_glow_circle(overlay, sun_x, sun_y, 330 * warm_mix + 65, (245, 168, 78), int(alpha * 0.78 * warm_mix))
        _draw_glow_circle(overlay, sun_x, sun_y, 155 * warm_mix + 34, (255, 226, 156), int(alpha * 0.88 * warm_mix))
        r_sun = 46 * warm_mix + 14
        d.ellipse((sun_x - r_sun, sun_y - r_sun, sun_x + r_sun, sun_y + r_sun), fill=(255, 240, 196, int(alpha * warm_mix)))
    else:
        # Soft twilight lavender-amber horizon glow
        _draw_glow_circle(overlay, sun_x, hy - 15, 240 * calm_p + 60, (198, 128, 118), int(alpha * 0.34 * calm_p))

    # Distant twilight/dawn city skyline below rooftop view
    for bx, bw, bh, layer in SKYLINE_BUILDINGS:
        scale_h = 0.72 if layer == 0 else 0.92
        b_col = lerp_rgb((18, 18, 36), (34, 24, 24), warm_mix) if layer == 0 else lerp_rgb((12, 13, 28), (24, 17, 18), warm_mix)
        top_y = hy - bh * scale_h * 0.55
        d.rectangle((bx, top_y, bx + bw, hy + 40), fill=(*b_col, int(alpha * 0.92)))

    # Twinkling warm city lights below horizon
    win_vis = clamp(0.35 + 0.65 * calm_p) * (1.0 - 0.25 * warm_mix)
    for wx, wy_off, ph in CITY_WINDOWS:
        wy = hy - 55 + wy_off * 0.45
        if wy < hy + 28:
            tw = 0.55 + 0.45 * math.sin(t * 2.1 + ph)
            a_w = int(alpha * win_vis * tw * 0.82)
            if a_w > 10:
                d.rectangle((wx - 2, wy - 2, wx + 2, wy + 2), fill=(255, 222, 154, a_w))

    # Distant harbor / twilight water band & shimmering horizon reflections
    water_col = lerp_rgb((14, 15, 30), (46, 28, 22), warm_mix)
    d.polygon([(0, hy + 18), (W, hy + 18), (W, hy + 108), (0, hy + 108)], fill=(*water_col, int(alpha * 0.92)))
    for k in range(7):
        ry = hy + 28 + k * 11
        hw = lerp(310, 85, k / 6.0) * (0.38 + 0.62 * warm_mix)
        drift = math.sin(t * 1.5 + k * 0.85) * 12.0
        a_r = int(alpha * (0.18 + 0.52 * warm_mix) * (1.0 - k * 0.08))
        d.line((sun_x - hw + drift, ry, sun_x + hw + drift, ry), fill=(*GOLD, a_r), width=2)

    # Rooftop deck & horizontal metal railing
    deck_y = hy + 68
    deck_col = lerp_rgb((12, 13, 24), (20, 14, 15), warm_mix)
    d.polygon([(0, deck_y), (W, deck_y), (W, H), (0, H)], fill=(*deck_col, alpha))
    rail_col = lerp_rgb(LAVENDER, GOLD, 0.35 + 0.65 * warm_mix)
    for ry in (deck_y - 38, deck_y - 18):
        d.line((0, ry, W, ry), fill=(*rail_col, int(alpha * 0.68)), width=2)
    for rx in range(28, W, 88):
        d.line((rx, deck_y - 38, rx, deck_y), fill=(38, 34, 54, int(alpha * 0.88)), width=3)
    d.line((0, deck_y, W, deck_y), fill=(*rail_col, int(alpha * 0.55)), width=2)

    # Drifting warm light petals / fireflies
    petal_vis = clamp((t - 22.0) / 5.0)
    if petal_vis > 0.02:
        for px0, py0, ph, spd, sz in PETALS:
            x = (px0 + math.sin(t * 0.65 * spd + ph) * 28.0 + t * 14.0) % W
            y = (py0 - t * 10.0 * spd + math.cos(t * 0.8 + ph) * 14.0) % (deck_y + 10)
            a_p = int(alpha * petal_vis * (0.35 + 0.55 * (0.5 + 0.5 * math.sin(t * 2.2 + ph))))
            col_p = lerp_rgb(ROSE_GOLD, GOLD, warm_mix)
            d.ellipse((x - sz, y - sz, x + sz, y + sz), fill=(*col_p, a_p))

    # Two silhouettes walking toward the rooftop railing (17.0-27.5s), then standing peacefully side by side
    walk_p = clamp((t - 17.0) / 10.2)
    move_e = ease_out(walk_p)
    fx = lerp(330, 610, move_e)
    mx = lerp(260, 666, move_e)
    walk_c = t * 2.7 if walk_p < 0.96 else 0.0
    foot_y = deck_y + 22

    # Warm golden halo behind the two silhouettes
    halo_strength = 0.25 + 0.40 * ease_out(clamp((t - 24.0) / 6.0)) + 0.55 * warm_mix
    _draw_glow_circle(overlay, (fx + mx) * 0.5, foot_y - 72, 130 * halo_strength + 30, GOLD, int(alpha * 0.52 * halo_strength))

    rim_f = lerp_rgb(ROSE_GOLD, GOLD, 0.35 + 0.65 * warm_mix)
    rim_m = lerp_rgb(LAVENDER, GOLD, 0.45 + 0.55 * warm_mix)
    _draw_person(overlay, d, fx, foot_y, 1.38, 1, "female", t, walk_c, rim_f, 0.72 + 0.28 * warm_mix, warm_mix, alpha, wind=0.35)
    _draw_person(overlay, d, mx, foot_y + 2, 1.40, 1, "male", t, walk_c + 0.25, rim_m, 0.72 + 0.28 * warm_mix, warm_mix, alpha, wind=0.30)

    # Bottom spectrum flattening morph (17.0-28.5s): jagged bars attenuate into gentle breathing ripples
    if t < 31.0:
        morph = ease_io(clamp((t - 17.0) / 6.0))
        fade_out = 1.0 - clamp((t - 28.5) / 2.5)
        bar_n = 48
        base_y = H - 36
        if morph < 0.98:
            for i in range(bar_n):
                bx = lerp(110, W - 110, i / (bar_n - 1))
                bh = (16.0 + 70.0 * abs(math.sin(t * 9.0 + i * 0.85))) * (1.0 - morph)
                if bh > 2.0:
                    col = lerp_rgb(CORAL if i % 2 == 0 else TEAL, LAVENDER, morph)
                    d.rounded_rectangle((bx - 5, base_y - bh, bx + 5, base_y), radius=3, fill=(*col, int(alpha * (1.0 - morph) * 0.78)))

        # Gentle breathing sine ripples emerging as noise subsides
        if morph > 0.05:
            for r_idx, (amp, freq, ph_off, col_r) in enumerate([(10.0, 2.5, 0.0, GOLD), (6.5, 3.5, 1.1, ROSE_GOLD)]):
                pts = []
                for k in range(60):
                    u = k / 59.0
                    wx = lerp(130, W - 130, u)
                    env = math.sin(math.pi * u)
                    wy = (H - 52) + math.sin(u * freq * math.pi - t * 1.6 + ph_off) * amp * env * morph
                    pts.append((wx, wy))
                d.line(pts, fill=(*col_r, int(alpha * morph * fade_out * (0.85 - r_idx * 0.25))), width=2)

    # Live pill fading from "85 dB" -> "85 dB → 静谧同频" during Act 3 (17.0-28.5s)
    if t < 29.5:
        pill_fade = min(clamp((t - 17.0) / 0.5), clamp((29.5 - t) / 1.0))
        pill_a = int(alpha * pill_fade)
        if pill_a > 6:
            morph_p = ease_io(clamp((t - 17.6) / 3.8))
            col_b = lerp_rgb(CORAL, GOLD, morph_p)
            bg_c = lerp_rgb((18, 12, 22), (16, 18, 28), morph_p)
            lbl = "85 dB → 静谧同频" if morph_p > 0.35 else "内心噪音：85 dB"
            px0, py0, px1, py1 = 918, 148, 1222, 198
            d.rounded_rectangle((px0, py0, px1, py1), radius=24, fill=(*bg_c, int(pill_a * 0.88)), outline=(*col_b, int(pill_a * 0.88)), width=2)
            f_p = font("zh", 23)
            lw = d.textlength(lbl, font=f_p)
            d.text(((px0 + px1 - lw) * 0.5, py0 + 11), lbl, font=f_p, fill=(*col_b, pill_a))


def render_frame(idx: int, with_captions: bool = True) -> Image.Image:
    t = idx / float(FPS)
    twilight_mix = ease_io(clamp((t - 17.0) / 5.5))
    warm_mix = ease_io(clamp((t - 38.5) / 4.2))

    # Multi-stage sky gradient: Cold Night -> Lavender-Amber Twilight -> Golden Dusk-Dawn
    base_mid = BG_NIGHT * (1.0 - twilight_mix) + BG_TWILIGHT * twilight_mix
    bg_arr = base_mid * (1.0 - warm_mix) + BG_DAWN * warm_mix
    img = Image.fromarray(np.clip(bg_arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay, "RGBA")

    # Starfield shines gently in night/twilight and softens into golden dawn
    star_vis = clamp(1.0 - warm_mix * 0.78)
    for sx, sy, sr, ph, br in STARS:
        tw = 0.55 + 0.45 * math.sin(t * 2.0 + ph)
        a = int(215 * br * tw * star_vis)
        if a > 8:
            col = GOLD if ph > 4.5 else WHITE
            d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*col, a))

    if t < 5.2:
        _draw_act1_split_hook(overlay, d, t)
    elif t < 17.0:
        a = int(255 * min(clamp((t - 5.2) / 0.45), clamp((17.0 - t) / 0.45)))
        _draw_neon_city_noise(overlay, d, t, a)
    else:
        a = int(255 * clamp((t - 17.0) / 0.50))
        _draw_rooftop_dusk_and_dawn(overlay, d, t, twilight_mix, warm_mix, a)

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
    out_silent = OUT_DIR / f"{SLUG}_silent.mp4"
    n_frames = int(DURATION * FPS)

    cmd = [
        "/opt/homebrew/bin/ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-an",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out_silent),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for idx in range(n_frames):
        proc.stdin.write(render_frame(idx, True).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg failed for {SLUG}")

    # Seamless covers at clean hero frame t=46.0s
    clean_hero = render_frame(int(46.0 * FPS), False)
    build_seamless_covers(
        clean_hero,
        OUT_DIR,
        badge_text="治愈情感",
        title_16x9=("能让你安静下来的人", "才是对的人"),
        title_3x4=("能让你安静下来", "才是对的人"),
        bottom_pill="哪怕什么都不说 · 心里依然觉得安稳",
    )
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover_3x4.png")
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover.png")

    print(f"Rendered silent video: {out_silent} ({out_silent.stat().st_size / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
