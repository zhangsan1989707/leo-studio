#!/opt/homebrew/bin/python3.13
"""
Original v3 programmatic renderer for episode `life-4000-weeks` (55.0s, 1280x720, 30fps),
16:9 landscape cover (`cover.png`), and 6:7 WeChat Channels feed cover (`cover_shipinhao_6x7.png`).

Art Direction (Original "Nocturnal Slate & Lantern Gold"):
- Solitary ink-black silhouette figure with soft rim-light and long cast shadow
- Deep midnight-slate & twilight-teal sky with foggy silver-amber horizon mist
- Rounded-glass twilight-cyan tiles, weathered terracotta elapsed zone (0..29 = 1,560),
  luminous lantern-gold present & awakening shockwave (exact 80x52 = 4,160 cells)
- 7 vertical light-bar capsules (周一..周日) in single-week & flyover scenes
- Minimalist Harvard telemetry sampling card & segmented 46.9% open-arc ring
- 100% original literary Chinese + English copy (30-year anchor: 1560 / 2600)
"""

from __future__ import annotations

import math
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
OUT_DIR = ROOT / "out" / "life-4000-weeks"
BGM_PATH = ROOT / "episodes" / "life-4000-weeks" / "bgm_healing_piano.mp3"

FONT_ZH_PATH = ROOT / "scripts" / "cover" / "fonts" / "AlibabaPuHuiTi-Heavy.ttf"
FONT_EN_ITALIC_PATH = Path("/System/Library/Fonts/Supplemental/Georgia Italic.ttf")

WIDTH = 1280
HEIGHT = 720
FPS = 30
DURATION_FRAMES = 1650  # 55.00 seconds

GRID_COLS = 80
GRID_ROWS = 52
TOTAL_CELLS = GRID_COLS * GRID_ROWS  # 4160 exact
ANCHOR_AGE = 30
USED_CELLS = ANCHOR_AGE * GRID_ROWS  # 1560 exact
REMAINING_CELLS = TOTAL_CELLS - USED_CELLS  # 2600 exact
WANDERING_PCT = 46.9
WANDERING_DIM_COUNT = round(REMAINING_CELLS * WANDERING_PCT / 100.0)  # 1219 exact

WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

REF_BURKEMAN_ZH = "参考：Oliver Burkeman《Four Thousand Weeks》(2021)"
REF_BURKEMAN_EN = "Oliver Burkeman, Four Thousand Weeks (2021)"
REF_SCIENCE_ZH = "数据：Killingsworth & Gilbert (2010), Science 330:932（2250人 / 约25万次采样）"
REF_SCIENCE_EN = "Killingsworth & Gilbert (2010), Science 330: 932"

_FONT_CACHE: dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}


def get_font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key not in _FONT_CACHE:
        path = FONT_EN_ITALIC_PATH if (kind == "en_italic" and FONT_EN_ITALIC_PATH.exists()) else FONT_ZH_PATH
        _FONT_CACHE[key] = ImageFont.truetype(str(path), size)
    return _FONT_CACHE[key]


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def ease_io(t: float) -> float:
    t = clamp(t)
    return 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2


def ease_out(t: float) -> float:
    t = clamp(t)
    return 1 - pow(1 - t, 3)


def smooth(frame: float, a: float, b: float, out_a: float = 0.0, out_b: float = 1.0) -> float:
    if b <= a:
        return out_b
    return out_a + (out_b - out_a) * ease_io((frame - a) / (b - a))


def smooth_out(frame: float, a: float, b: float, out_a: float = 0.0, out_b: float = 1.0) -> float:
    if b <= a:
        return out_b
    return out_a + (out_b - out_a) * ease_out((frame - a) / (b - a))


def hash2d(ix: int, iz: int) -> float:
    v = math.sin(ix * 127.1 + iz * 311.7) * 43758.5453123
    return v - math.floor(v)


def _build_remaining_wandering_mask() -> np.ndarray:
    mask = np.zeros((GRID_COLS, GRID_ROWS), dtype=np.bool_)
    rem_indices = [(c, r) for c in range(ANCHOR_AGE, GRID_COLS) for r in range(GRID_ROWS)]
    seed = 20264000
    for i in range(len(rem_indices) - 1, 0, -1):
        seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
        j = seed % (i + 1)
        rem_indices[i], rem_indices[j] = rem_indices[j], rem_indices[i]
    for c, r in rem_indices[:WANDERING_DIM_COUNT]:
        mask[c, r] = True
    return mask


WANDERING_MASK = _build_remaining_wandering_mask()
assert int(WANDERING_MASK.sum()) == WANDERING_DIM_COUNT

_YY, _XX = np.mgrid[0:HEIGHT, 0:WIDTH].astype(np.float32)


def _build_nocturnal_bg() -> np.ndarray:
    """Deep midnight-slate & twilight-teal atmospheric backdrop."""
    dx = (_XX - WIDTH * 0.5) / (WIDTH * 0.68)
    dy = (_YY - HEIGHT * 0.46) / (HEIGHT * 0.68)
    dist = np.clip(np.sqrt(dx * dx + dy * dy), 0.0, 1.0)
    r = 12 * (1 - dist) + 5 * dist
    g = 24 * (1 - dist) + 10 * dist
    b = 34 * (1 - dist) + 16 * dist
    arr = np.stack([r, g, b], axis=-1).astype(np.uint8)
    for i in range(60):
        sx = int(hash2d(i, 3.1) * WIDTH)
        sy = int(hash2d(i, 8.7) * HEIGHT)
        br = int(95 + 85 * hash2d(i, 6.2))
        if 1 <= sx < WIDTH - 1 and 1 <= sy < HEIGHT - 1:
            arr[sy, sx] = [int(br * 0.85), br, min(255, int(br * 1.12))]
    return arr


NOCTURNAL_BG = _build_nocturnal_bg()

MIST_MOTES = [
    (hash2d(i, 13.7) * WIDTH, hash2d(i, 23.1) * HEIGHT, 1.1 + hash2d(i, 4.9) * 2.1, 0.35 + hash2d(i, 9.1) * 0.8, i * 1.9)
    for i in range(48)
]


# ==============================================================================
# 1. SOLITARY BLACK SILHOUETTE FIGURE (LONELY, ATMOSPHERIC, RIM-LIT)
# ==============================================================================
def draw_lonely_black_figure(
    canvas: Image.Image,
    x: float,
    y: float,
    scale: float = 1.0,
    opacity: float = 1.0,
    rim_color: Tuple[int, int, int] = (145, 205, 228),
    rim_strength: float = 0.72,
    halo_color: Tuple[int, int, int] = (245, 198, 92),
    halo_intensity: float = 0.65,
    shadow_stretch: float = 1.0,
    phase: float = 0.0,
) -> None:
    """
    Draws a slender, solitary ink-black silhouette figure in a quiet long coat,
    slightly bowed head / contemplative posture, subtle backlit rim-light edge,
    and an elongated dark shadow cast backward across the ground.
    """
    if opacity <= 0.01:
        return
    w = int(220 * scale)
    h = int(260 * scale)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cx = w * 0.5
    foot_y = h - 52 * scale
    breathe = math.sin(phase) * 1.2 * scale

    # 1. Soft lantern-gold / moonlit glow pool beneath feet
    if halo_intensity > 0.01:
        halo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        hd = ImageDraw.Draw(halo, "RGBA")
        hd.ellipse(
            (cx - 60 * scale, foot_y - 16 * scale, cx + 60 * scale, foot_y + 20 * scale),
            fill=(halo_color[0], halo_color[1], halo_color[2], int(145 * halo_intensity * opacity)),
        )
        halo = halo.filter(ImageFilter.GaussianBlur(radius=max(2, 11 * scale)))
        layer.alpha_composite(halo)

    # 2. Elongated lonely shadow stretching forward-downward toward viewer
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh, "RGBA")
    sh_len = (28.0 + 18.0 * shadow_stretch) * scale
    sd.polygon(
        [
            (cx - 12 * scale, foot_y - 2 * scale),
            (cx + 12 * scale, foot_y - 2 * scale),
            (cx + 26 * scale, foot_y + sh_len),
            (cx - 26 * scale, foot_y + sh_len),
        ],
        fill=(4, 6, 10, int(155 * opacity)),
    )
    sh = sh.filter(ImageFilter.GaussianBlur(radius=max(2, 5 * scale)))
    layer.alpha_composite(sh)

    # 3. Build crisp silhouette mask first, then composite rim-light + obsidian-black body
    sil = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(sil, "RGBA")
    ink = (10, 13, 20, int(255 * opacity))

    # Slender legs (quietly standing close together)
    d.rounded_rectangle(
        (cx - 9.5 * scale, foot_y - 46 * scale + breathe, cx - 2.0 * scale, foot_y + breathe),
        radius=3.5 * scale,
        fill=ink,
    )
    d.rounded_rectangle(
        (cx + 2.0 * scale, foot_y - 46 * scale + breathe, cx + 9.5 * scale, foot_y + breathe),
        radius=3.5 * scale,
        fill=ink,
    )

    # Long quiet overcoat / cloak silhouette (slender sloped shoulders -> softly flared hem)
    coat_poly = [
        (cx - 14.5 * scale, foot_y - 98 * scale + breathe),   # left shoulder
        (cx + 14.5 * scale, foot_y - 98 * scale + breathe),   # right shoulder
        (cx + 19.5 * scale, foot_y - 68 * scale + breathe),   # right sleeve/elbow
        (cx + 21.0 * scale, foot_y - 34 * scale + breathe),   # right coat hem
        (cx - 21.0 * scale, foot_y - 34 * scale + breathe),   # left coat hem
        (cx - 19.5 * scale, foot_y - 68 * scale + breathe),   # left sleeve/elbow
    ]
    d.polygon(coat_poly, fill=ink)
    # Softly rounded shoulders
    d.ellipse(
        (cx - 17 * scale, foot_y - 103 * scale + breathe, cx + 17 * scale, foot_y - 84 * scale + breathe),
        fill=ink,
    )

    # Neck
    d.rectangle(
        (cx - 4.5 * scale, foot_y - 110 * scale + breathe, cx + 4.5 * scale, foot_y - 98 * scale + breathe),
        fill=ink,
    )

    # Slightly contemplative head (proportionally more realistic & poetic than cartoon big head)
    hr_x = 13.0 * scale
    hr_y = 14.5 * scale
    hy_c = foot_y - 121.5 * scale + breathe
    d.ellipse((cx - hr_x, hy_c - hr_y, cx + hr_x, hy_c + hr_y), fill=ink)

    # 4. Delicate backlit rim-light aura around silhouette edges so black figure stands out vividly
    if rim_strength > 0.02:
        alpha_ch = sil.split()[3]
        # Dilate silhouette slightly upward/outward to create edge rim
        rim_blur = alpha_ch.filter(ImageFilter.MaxFilter(size=3))
        rim_layer = Image.new("RGBA", (w, h), (rim_color[0], rim_color[1], rim_color[2], 0))
        rim_alpha = np.array(rim_blur, dtype=np.float32) * (0.85 * rim_strength)
        rim_layer.putalpha(Image.fromarray(np.clip(rim_alpha, 0, 255).astype(np.uint8), mode="L"))
        rim_glow = rim_layer.filter(ImageFilter.GaussianBlur(radius=max(1.5, 2.5 * scale)))
        layer.alpha_composite(rim_glow, (0, int(-1.2 * scale)))
        layer.alpha_composite(rim_layer, (0, int(-0.8 * scale)))

    # 5. Composite deep obsidian-black silhouette cleanly on top
    layer.alpha_composite(sil)

    canvas.alpha_composite(layer, (int(x - w * 0.5), int(y - foot_y)))


# ==============================================================================
# 2. VECTORIZED 3D TWILIGHT-TEAL & LANTERN-GOLD FLOOR SCENE
# ==============================================================================
def render_3d_nocturnal_horizon(
    horizon_y: float,
    cam_y: float,
    cam_z: float,
    mist_x_frac: float,
    mist_intensity: float,
    beacon_intensity: float,
    hero_u: float = 0.0,
    hero_v: float = 2.0,
    hero_gold: float = 1.0,
    darken_progress: float = 0.0,
    wandering_pattern: float = 0.0,
    shockwave_r: float = -1.0,
    board_half_w: float = 13.5,
    board_z_near: float = 1.2,
    board_z_far: float = 34.0,
    frame: int = 0,
    out_w: int = WIDTH,
    out_h: int = HEIGHT,
    tile_shift_x: float = 0.0,
) -> Image.Image:
    """
    Nocturnal slate-teal sky, quiet foggy silver-amber horizon mist (not pink-peach),
    rounded-glass twilight-cyan 3D tiles, distant dim beacon, and warm lantern-gold ripple.
    """
    if out_w == WIDTH and out_h == HEIGHT:
        xx, yy = _XX, _YY
    else:
        yy, xx = np.mgrid[0:out_h, 0:out_w].astype(np.float32)

    hy = horizon_y
    m = clamp(mist_intensity)

    # Sky gradient: deep obsidian-navy -> slate-teal -> foggy muted amber-silver at horizon
    t_sky = np.clip(yy / max(1.0, hy), 0.0, 1.0)
    r_sky = np.where(
        t_sky < 0.52,
        6 + (16 - 6) * (t_sky / 0.52),
        np.where(
            t_sky < 0.84,
            16 + ((52 * m + 16 * (1 - m)) - 16) * ((t_sky - 0.52) / 0.32),
            (52 * m + 16 * (1 - m)) + ((148 * m + 20 * (1 - m)) - (52 * m + 16 * (1 - m))) * ((t_sky - 0.84) / 0.16),
        ),
    )
    g_sky = np.where(
        t_sky < 0.52,
        12 + (30 - 12) * (t_sky / 0.52),
        np.where(
            t_sky < 0.84,
            30 + ((66 * m + 28 * (1 - m)) - 30) * ((t_sky - 0.52) / 0.32),
            (66 * m + 28 * (1 - m)) + ((126 * m + 32 * (1 - m)) - (66 * m + 28 * (1 - m))) * ((t_sky - 0.84) / 0.16),
        ),
    )
    b_sky = np.where(
        t_sky < 0.52,
        20 + (44 - 20) * (t_sky / 0.52),
        np.where(
            t_sky < 0.84,
            44 + ((78 * m + 42 * (1 - m)) - 44) * ((t_sky - 0.52) / 0.32),
            (78 * m + 42 * (1 - m)) + ((114 * m + 46 * (1 - m)) - (78 * m + 42 * (1 - m))) * ((t_sky - 0.84) / 0.16),
        ),
    )

    t_fl = np.clip((yy - hy) / max(1.0, out_h - hy), 0.0, 1.0)
    r_bg = np.where(yy < hy, r_sky, 14 * (1 - t_fl) + 5 * t_fl)
    g_bg = np.where(yy < hy, g_sky, 22 * (1 - t_fl) + 9 * t_fl)
    b_bg = np.where(yy < hy, b_sky, 30 * (1 - t_fl) + 14 * t_fl)

    # Subtle moonlit/misty horizon glow (cooler & lonelier until shockwave warms it)
    mist_x = out_w * mist_x_frac
    if m > 0.02:
        warm_boost = 1.0 if shockwave_r > 2.0 else 0.0
        d_mist = np.sqrt((xx - mist_x) ** 2 + ((yy - hy) * 1.85) ** 2)
        g_wide = np.clip(1.0 - d_mist / (out_w * 0.36), 0.0, 1.0) ** 2.3 * m
        g_core = np.clip(1.0 - d_mist / (out_w * 0.13), 0.0, 1.0) ** 2.5 * m
        below_atten = np.where(yy < hy, 1.0, np.clip(1.0 - (yy - hy) / 115.0, 0.12, 1.0))
        r_bg = np.clip(r_bg + ((118 + 90 * warm_boost) * g_wide + (110 + 45 * warm_boost) * g_core) * below_atten, 0, 255)
        g_bg = np.clip(g_bg + ((112 + 52 * warm_boost) * g_wide + (116 + 35 * warm_boost) * g_core) * below_atten, 0, 255)
        b_bg = np.clip(b_bg + ((118 - 18 * warm_boost) * g_wide + (114 - 18 * warm_boost) * g_core) * below_atten, 0, 255)

    # Ray-plane projection onto horizontal 3D rounded-glass tile sea
    focal = 520.0 * (out_w / float(WIDTH))
    dy = np.maximum(0.5, yy - hy)
    world_z = (cam_y * focal) / dy + cam_z
    world_x = ((xx - out_w * 0.5) * (world_z - cam_z)) / focal

    in_floor = (yy > hy + 1.0) & (np.abs(world_x) <= board_half_w) & (world_z >= board_z_near) & (world_z <= board_z_far)

    if np.any(in_floor):
        wx = world_x[in_floor]
        wz = world_z[in_floor]

        wx_s = wx + tile_shift_x
        col_i = np.floor(wx_s).astype(np.int32)
        row_i = np.floor(wz).astype(np.int32)
        fx = wx_s - col_i
        fz = wz - row_i

        # Rounded-square SDF for sleek glass tiles (distinct from original sharp squares!)
        qx = np.abs(fx - 0.5) - 0.34
        qz = np.abs(fz - 0.5) - 0.34
        sdf = np.sqrt(np.maximum(qx, 0.0) ** 2 + np.maximum(qz, 0.0) ** 2) - 0.09
        tile_mask = np.clip(-sdf / 0.032, 0.0, 1.0)
        inner_pad = np.clip(-(sdf + 0.065) / 0.055, 0.0, 1.0)

        h_val = np.sin(col_i * 127.1 + row_i * 311.7) * 43758.5453123
        h_val = h_val - np.floor(h_val)

        depth_fade = np.clip(1.0 - (wz - board_z_near) / max(1.0, board_z_far - board_z_near + 3.0), 0.10, 1.0) ** 0.78

        # Base moonlit twilight-teal / slate-cyan glass tile
        tr = 42.0 + 38.0 * inner_pad + 12.0 * (h_val - 0.5)
        tg = 86.0 + 52.0 * inner_pad + 14.0 * (h_val - 0.5)
        tb = 112.0 + 58.0 * inner_pad + 16.0 * (h_val - 0.5)

        if wandering_pattern > 0.01:
            is_dim = (h_val < 0.469).astype(np.float32) * wandering_pattern
            tr = tr * (1.0 - 0.72 * is_dim)
            tg = tg * (1.0 - 0.72 * is_dim)
            tb = tb * (1.0 - 0.70 * is_dim)

        if darken_progress > 0.01:
            dark_front = np.clip((darken_progress * 1.45 - (wz - board_z_near) / 14.0), 0.0, 1.0)
            tr = tr * (1.0 - 0.84 * dark_front) + 12.0 * dark_front
            tg = tg * (1.0 - 0.84 * dark_front) + 18.0 * dark_front
            tb = tb * (1.0 - 0.82 * dark_front) + 24.0 * dark_front

        # Lantern-gold hero tile right beneath the dark figure
        is_hero = (col_i == int(math.floor(hero_u))) & (row_i == int(math.floor(hero_v)))
        if hero_gold > 0.01:
            hg = is_hero.astype(np.float32) * hero_gold
            tr = tr * (1.0 - hg) + (236.0 + 19.0 * inner_pad) * hg
            tg = tg * (1.0 - hg) + (182.0 + 54.0 * inner_pad) * hg
            tb = tb * (1.0 - hg) + (68.0 + 48.0 * inner_pad) * hg

        # Warm lantern-gold shockwave expanding outward from hero tile
        if shockwave_r >= 0.0:
            dist_h = np.sqrt((wx - (math.floor(hero_u) + 0.5)) ** 2 + (wz - (math.floor(hero_v) + 0.5)) ** 2)
            in_gold = np.clip((shockwave_r - dist_h) / 1.5, 0.0, 1.0)
            ring_glow = np.exp(-(((dist_h - shockwave_r) / 0.40) ** 2))
            gr = 224.0 + 28.0 * inner_pad + 12.0 * (h_val - 0.5)
            gg = 166.0 + 54.0 * inner_pad + 10.0 * (h_val - 0.5)
            gb = 64.0 + 42.0 * inner_pad
            tr = tr * (1.0 - in_gold) + gr * in_gold + 245.0 * ring_glow
            tg = tg * (1.0 - in_gold) + gg * in_gold + 215.0 * ring_glow
            tb = tb * (1.0 - in_gold) + gb * in_gold + 150.0 * ring_glow

        # Subtle silver-amber reflection shimmering down the center
        if m > 0.05:
            refl_x = np.exp(-(((wx - (mist_x_frac - 0.5) * 14.0) / (2.4 + 0.14 * wz)) ** 2))
            refl_amt = refl_x * m * (0.42 if shockwave_r < 2.0 else 0.65)
            tr = tr + 95.0 * refl_amt
            tg = tg + 92.0 * refl_amt
            tb = tb + 78.0 * refl_amt

        grout_r, grout_g, grout_b = 7.0, 12.0, 18.0
        fr = grout_r * (1.0 - tile_mask) + np.clip(tr, 0, 255) * tile_mask
        fg = grout_g * (1.0 - tile_mask) + np.clip(tg, 0, 255) * tile_mask
        fb = grout_b * (1.0 - tile_mask) + np.clip(tb, 0, 255) * tile_mask

        r_bg[in_floor] = r_bg[in_floor] * (1.0 - depth_fade) + fr * depth_fade
        g_bg[in_floor] = g_bg[in_floor] * (1.0 - depth_fade) + fg * depth_fade
        b_bg[in_floor] = b_bg[in_floor] * (1.0 - depth_fade) + fb * depth_fade

    # Distant dim beacon needle on horizon ("某一天")
    if beacon_intensity > 0.02:
        bx = out_w * 0.50
        in_sky = (yy <= hy + 8) & (yy >= hy - 66)
        p_core = np.exp(-(((xx - bx) / 5.5) ** 2)) * np.clip(1.0 - np.maximum(0.0, hy - yy) / 66.0, 0.0, 1.0)
        p_halo = np.exp(-(((xx - bx) / 34.0) ** 2)) * np.clip(1.0 - np.abs(yy - hy + 16) / 76.0, 0.0, 1.0)
        p_floor = np.where(
            yy > hy,
            np.exp(-(((xx - bx) / (12.0 + 0.12 * (yy - hy))) ** 2)) * np.clip(1.0 - (yy - hy) / 320.0, 0.0, 1.0),
            0.0,
        )
        b_amt = (0.90 * p_core * in_sky + 0.36 * p_halo + 0.40 * p_floor) * beacon_intensity
        r_bg = np.clip(r_bg + 215 * b_amt, 0, 255)
        g_bg = np.clip(g_bg + 225 * b_amt, 0, 255)
        b_bg = np.clip(b_bg + 235 * b_amt, 0, 255)

    img = Image.fromarray(np.stack([r_bg, g_bg, b_bg], axis=-1).astype(np.uint8), mode="RGB").convert("RGBA")

    # Subtle drifting atmospheric motes (cool silver-mist in lonely act, warm gold in finale)
    d = ImageDraw.Draw(img, "RGBA")
    is_warm = shockwave_r > 2.0
    p_op = clamp((shockwave_r - 2.0) / 8.0) if is_warm else 0.35
    for sx, sy, sr, spd, ph in MIST_MOTES:
        px = sx * (out_w / float(WIDTH))
        cy_p = (sy * (out_h / float(HEIGHT)) - frame * spd * (1.05 if is_warm else 0.4)) % (out_h * 0.72)
        tw = int(180 * p_op * (0.35 + 0.65 * (0.5 + 0.5 * math.sin(frame * 0.08 + ph))))
        col = (255, 232, 175, tw) if is_warm else (175, 208, 224, tw)
        d.ellipse((px - sr, cy_p - sr, px + sr, cy_p + sr), fill=col)

    return img


# ==============================================================================
# 3. BEAT 2: SINGLE LANTERN-GOLD WEEK TILE WITH 7 VERTICAL LIGHT-BAR CAPSULES
# ==============================================================================
def render_week_capsules_scene(frame: int) -> Image.Image:
    local = frame - 96
    scale = smooth_out(local, 0, 42, 0.80, 1.0)
    tile = int(244 * scale)
    gap = int(20 * scale)
    step = tile + gap
    cx = WIDTH * 0.5
    cy = HEIGHT * 0.60

    img = Image.new("RGBA", (WIDTH, HEIGHT), (7, 13, 20, 255))
    d = ImageDraw.Draw(img, "RGBA")

    for gc in range(-3, 4):
        for gr in range(-2, 3):
            x0 = cx + (gc - 0.5) * step
            y0 = cy + (gr - 0.5) * step
            x1 = x0 + tile
            y1 = y0 + tile
            pad = int(tile * 0.12)
            rad = int(tile * 0.12)
            is_center = (gc == 0 and gr == 0)
            is_past = (gc < 0) or (gc == 0 and gr < 0)

            if is_center:
                glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
                gd = ImageDraw.Draw(glow, "RGBA")
                gd.rounded_rectangle((x0 - 16, y0 - 16, x1 + 16, y1 + 16), radius=rad + 8, fill=(245, 196, 86, 125))
                glow = glow.filter(ImageFilter.GaussianBlur(radius=22))
                img.alpha_composite(glow)
                d = ImageDraw.Draw(img, "RGBA")
                d.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=(238, 186, 74, 255))
                d.rounded_rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), radius=int(rad * 0.7), fill=(252, 224, 132, 255))
            elif is_past:
                d.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=(20, 26, 34, 255))
                d.rounded_rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), radius=int(rad * 0.7), fill=(26, 34, 44, 255))
            else:
                d.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=(40, 78, 100, 255))
                d.rounded_rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), radius=int(rad * 0.7), fill=(72, 122, 148, 255))

    # 7 sleek vertical light-bar capsules (周一..周日) instead of 7 dots
    bar_w = max(8, int(14 * scale))
    bar_h = max(36, int(68 * scale))
    spacing = 29.0 * scale
    start_x = cx - spacing * 3
    bar_cy = cy - 12 * scale
    f_day = get_font("zh", max(10, int(13 * scale)))

    for i, day in enumerate(WEEKDAYS):
        lit = smooth(local, 12 + i * 8, 22 + i * 8, 0.0, 1.0)
        bx = start_x + i * spacing
        by0 = bar_cy - bar_h * 0.5
        by1 = bar_cy + bar_h * 0.5
        fill_c = (255, 252, 240, 255) if lit > 0.5 else (142, 104, 42, 195)
        d.rounded_rectangle(
            (bx - bar_w * 0.5, by0, bx + bar_w * 0.5, by1),
            radius=bar_w * 0.5,
            fill=fill_c,
            outline=(38, 26, 12, 210),
            width=2,
        )
        dw = d.textlength(day, font=f_day)
        d.text((bx - dw * 0.5, by1 + 12 * scale), day, font=f_day, fill=(28, 20, 10, 235))

    return img


# ==============================================================================
# 4. BEATS 3-7 & FINALE: EDITORIAL 80x52=4,160 MATRIX BOARD
# ==============================================================================
def _find_persp_coeffs(dst_pts: List[Tuple[float, float]], src_pts: List[Tuple[float, float]]) -> List[float]:
    matrix, rhs = [], []
    for (x, y), (u, v) in zip(dst_pts, src_pts):
        matrix.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        rhs.append(u)
        matrix.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        rhs.append(v)
    return np.linalg.solve(np.array(matrix, dtype=np.float64), np.array(rhs, dtype=np.float64)).tolist()


def render_editorial_matrix_scene(
    used_sweep: float,
    used_dark_before: bool,
    remaining_hi: float,
    wandering_dim: float,
    golden_mode: float,
    board_scale: float = 1.0,
    shift_x: float = -54.0,
    shift_y: float = 42.0,
    counter_value: Optional[float] = None,
    counter_zh: str = "",
    counter_en: str = "",
    counter_color: Tuple[int, int, int] = (232, 244, 250),
    counter_opacity: float = 0.0,
    show_axes: bool = True,
    show_age30_callout: float = 0.0,
    frame: int = 0,
) -> Image.Image:
    """
    Exact 80x52 = 4,160 cell matrix in Nocturnal Slate / Twilight-Cyan / Terracotta / Lantern-Gold.
    """
    img = Image.fromarray(NOCTURNAL_BG, mode="RGB").convert("RGBA")

    cell_px = 10
    bw_flat = GRID_COLS * cell_px  # 800
    bh_flat = GRID_ROWS * cell_px  # 520

    cols_idx = np.arange(GRID_COLS, dtype=np.float32)[:, None]
    rows_idx = np.arange(GRID_ROWS, dtype=np.float32)[None, :]
    h_cell = np.sin(cols_idx * 127.1 + rows_idx * 311.7) * 43758.5453123
    h_cell = h_cell - np.floor(h_cell)

    if golden_mode > 0.01:
        flare_c = 42.0 + 18.0 * math.sin(frame * 0.03)
        flare_r = 24.0 + 7.0 * math.cos(frame * 0.025)
        d_flare = np.sqrt(((cols_idx - flare_c) / 15.0) ** 2 + ((rows_idx - flare_r) / 10.0) ** 2)
        flare = np.exp(-(d_flare ** 2)) * 0.55
        cr = np.clip(226.0 + 28.0 * flare + 14.0 * (h_cell - 0.5), 0, 255)
        cg = np.clip(170.0 + 62.0 * flare + 12.0 * (h_cell - 0.5), 0, 255)
        cb = np.clip(64.0 + 96.0 * flare + 10.0 * (h_cell - 0.5), 0, 255)
    else:
        # Remaining 50 columns (30..79) in twilight-cyan
        boost = 1.0 + 0.16 * remaining_hi
        cr = np.clip((68.0 + 16.0 * (h_cell - 0.5)) * boost, 0, 255)
        cg = np.clip((136.0 + 22.0 * (h_cell - 0.5)) * boost, 0, 255)
        cb = np.clip((168.0 + 24.0 * (h_cell - 0.5)) * boost, 0, 255)

        is_used_zone = cols_idx < ANCHOR_AGE
        swept = cols_idx < (used_sweep * ANCHOR_AGE)
        if used_dark_before:
            cr = np.where(is_used_zone & ~swept, 18.0 + 6.0 * h_cell, cr)
            cg = np.where(is_used_zone & ~swept, 28.0 + 6.0 * h_cell, cg)
            cb = np.where(is_used_zone & ~swept, 36.0 + 8.0 * h_cell, cb)

        # Elapsed 30-year zone in weathered terracotta / burnt copper (distinct from orange)
        dim_u = 1.0 - 0.25 * remaining_hi
        cr = np.where(swept, (176.0 + 22.0 * h_cell) * dim_u, cr)
        cg = np.where(swept, (98.0 + 16.0 * h_cell) * dim_u, cg)
        cb = np.where(swept, (76.0 + 12.0 * h_cell) * dim_u, cb)

        if wandering_dim > 0.01:
            dm = WANDERING_MASK.astype(np.float32) * wandering_dim
            cr = cr * (1.0 - dm) + 20.0 * dm
            cg = cg * (1.0 - dm) + 32.0 * dm
            cb = cb * (1.0 - dm) + 42.0 * dm

    tile_rgb = np.zeros((bh_flat, bw_flat, 3), dtype=np.uint8)
    cr_t, cg_t, cb_t = cr.T, cg.T, cb.T
    tile_rgb[:, :, 0] = 9
    tile_rgb[:, :, 1] = 16
    tile_rgb[:, :, 2] = 22
    for dy_p in range(1, 9):
        for dx_p in range(1, 9):
            is_inner = (2 <= dy_p <= 7) and (2 <= dx_p <= 7)
            mult = 1.12 if is_inner else 0.86
            tile_rgb[dy_p::cell_px, dx_p::cell_px, 0] = np.clip(cr_t * mult, 0, 255).astype(np.uint8)
            tile_rgb[dy_p::cell_px, dx_p::cell_px, 1] = np.clip(cg_t * mult, 0, 255).astype(np.uint8)
            tile_rgb[dy_p::cell_px, dx_p::cell_px, 2] = np.clip(cb_t * mult, 0, 255).astype(np.uint8)

    flat_im = Image.fromarray(tile_rgb, mode="RGB").convert("RGBA")

    out_w = int(688 * board_scale)
    out_h = int(420 * board_scale)
    inset_top = int(28 * board_scale) if golden_mode < 0.2 else int(52 * board_scale)
    dst_pts = [(inset_top, 0), (out_w - inset_top, 0), (out_w, out_h), (0, out_h)]
    src_pts = [(0, 0), (bw_flat, 0), (bw_flat, bh_flat), (0, bh_flat)]
    tilted = flat_im.transform((out_w, out_h), Image.Transform.PERSPECTIVE, _find_persp_coeffs(dst_pts, src_pts), Image.Resampling.BICUBIC)

    bx0 = int(WIDTH * 0.5 + shift_x - out_w * 0.5)
    by0 = int(HEIGHT * 0.5 + shift_y - out_h * 0.5)

    bloom = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bloom, "RGBA")
    bcol = (245, 192, 82, 62) if golden_mode > 0.3 else (72, 152, 186, 44)
    bd.polygon([(bx0 + p[0], by0 + p[1]) for p in dst_pts], fill=bcol)
    bloom = bloom.filter(ImageFilter.GaussianBlur(radius=28))
    img.alpha_composite(bloom)
    img.alpha_composite(tilted, (bx0, by0))

    d = ImageDraw.Draw(img, "RGBA")

    # Glowing lantern-gold coordinate beacon at column 30
    if golden_mode < 0.2:
        u_now = ANCHOR_AGE / float(GRID_COLS)
        v_now = 0.50
        top_x = bx0 + inset_top + u_now * (out_w - 2 * inset_top)
        bot_x = bx0 + u_now * out_w
        now_x = top_x * (1 - v_now) + bot_x * v_now
        now_y = by0 + v_now * out_h

        gdot = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        gd = ImageDraw.Draw(gdot, "RGBA")
        gd.ellipse((now_x - 20, now_y - 20, now_x + 20, now_y + 20), fill=(255, 218, 112, 175))
        gdot = gdot.filter(ImageFilter.GaussianBlur(radius=10))
        img.alpha_composite(gdot)
        d = ImageDraw.Draw(img, "RGBA")
        d.ellipse((now_x - 5, now_y - 5, now_x + 5, now_y + 5), fill=(255, 248, 215, 255))

        if show_age30_callout > 0.01:
            op = show_age30_callout
            cb_w, cb_h = 204, 54
            cb_x0 = bx0 + 14
            cb_y0 = by0 + 18
            # Clean right-angle editorial leader line (distinct from diagonal line!)
            d.line(
                [(cb_x0 + cb_w, cb_y0 + cb_h * 0.5), (now_x, cb_y0 + cb_h * 0.5), (now_x, now_y - 6)],
                fill=(248, 206, 108, int(220 * op)),
                width=2,
            )
            d.rounded_rectangle(
                (cb_x0, cb_y0, cb_x0 + cb_w, cb_y0 + cb_h),
                radius=8,
                fill=(12, 20, 28, int(230 * op)),
                outline=(238, 194, 102, int(200 * op)),
                width=1,
            )
            f_c1, f_c2 = get_font("zh", 19), get_font("en_italic", 12)
            t1, t2 = "30 岁 · 此刻坐标", "age 30 · present coordinate"
            d.text((cb_x0 + (cb_w - d.textlength(t1, font=f_c1)) * 0.5, cb_y0 + 8), t1, font=f_c1, fill=(252, 224, 146, int(255 * op)))
            d.text((cb_x0 + (cb_w - d.textlength(t2, font=f_c2)) * 0.5, cb_y0 + 34), t2, font=f_c2, fill=(195, 210, 218, int(205 * op)))

    if show_axes and golden_mode < 0.2:
        ax_col = (165, 202, 218, 155)
        lx = bx0 - 18
        d.line([(lx + 8, by0), (lx, by0), (lx, by0 + out_h), (lx + 8, by0 + out_h)], fill=ax_col, width=1)
        f_ax, f_ax_en = get_font("zh", 15), get_font("en_italic", 12)
        d.text((lx - 68, by0 + out_h * 0.44), "52 周/年", font=f_ax, fill=(205, 228, 238, 210))
        d.text((lx - 68, by0 + out_h * 0.44 + 21), "52 wks/yr", font=f_ax_en, fill=(155, 188, 204, 175))

        by_tick = by0 + out_h + 7
        for age, lbl in [(0, "0 岁"), (30, "30 岁"), (60, "60 岁"), (80, "80 岁")]:
            tx = bx0 + (age / 80.0) * out_w
            d.line([(tx, by_tick), (tx, by_tick + 6)], fill=ax_col, width=1)
            lw = d.textlength(lbl, font=f_ax)
            col_t = (248, 208, 108, 235) if (age == 30 and used_sweep > 0.7) else (195, 218, 230, 200)
            d.text((tx - lw * 0.5, by_tick + 9), lbl, font=f_ax, fill=col_t)

    # Right-side clean editorial stat column with thin accent hairline
    if counter_opacity > 0.01 and counter_value is not None:
        op = counter_opacity
        rx = WIDTH - 156
        ry = HEIGHT * 0.50 - 30
        f_num = get_font("zh", 54)
        f_sub = get_font("zh", 18)
        f_en = get_font("en_italic", 13)
        nstr = f"{round(counter_value)}"
        nw = d.textlength(nstr, font=f_num)
        d.line([(rx - 70, ry - 12), (rx + 70, ry - 12)], fill=(counter_color[0], counter_color[1], counter_color[2], int(140 * op)), width=2)
        d.text((rx - nw * 0.5, ry + 3), nstr, font=f_num, fill=(4, 8, 14, int(200 * op)))
        d.text(
            (rx - nw * 0.5, ry),
            nstr,
            font=f_num,
            fill=(counter_color[0], counter_color[1], counter_color[2], int(255 * op)),
            stroke_width=2,
            stroke_fill=(8, 14, 22, int(220 * op)),
        )
        if counter_zh:
            zw = d.textlength(counter_zh, font=f_sub)
            d.text((rx - zw * 0.5, ry + 68), counter_zh, font=f_sub, fill=(220, 236, 244, int(230 * op)))
        if counter_en:
            ew = d.textlength(counter_en, font=f_en)
            d.text((rx - ew * 0.5, ry + 92), counter_en, font=f_en, fill=(168, 194, 208, int(185 * op)))

    return img


# ==============================================================================
# 5. BEATS 8-9: OVERHEAD GLIDE WITH 7 VERTICAL LIGHT-BARS PER TILE
# ==============================================================================
def render_flyover_capsules_scene(frame: int) -> Image.Image:
    t = (frame - 660) / 30.0
    scroll_x = t * 2.3
    scroll_y = t * 0.42

    img = Image.new("RGBA", (WIDTH, HEIGHT), (7, 13, 20, 255))
    d = ImageDraw.Draw(img, "RGBA")

    tile_w, tile_h, gap = 104.0, 84.0, 12.0
    step_x, step_y = tile_w + gap, tile_h + gap
    col0 = int(math.floor(scroll_x)) - 2
    row0 = int(math.floor(scroll_y)) - 2

    for r in range(row0, row0 + 12):
        vy = (r - scroll_y) * step_y + 18.0
        if vy < -100 or vy > HEIGHT + 100:
            continue
        depth_s = 0.72 + 0.34 * clamp(vy / HEIGHT)
        for c in range(col0, col0 + 16):
            vx = (c - scroll_x) * step_x + (r - scroll_y) * 12.0 - 40.0
            if vx < -140 or vx > WIDTH + 140:
                continue
            w, h = tile_w * depth_s, tile_h * depth_s
            x0, y0, x1, y1 = vx, vy, vx + w, vy + h
            pad = w * 0.13
            rad = max(4, int(w * 0.11))

            is_dim = hash2d(c, r) < 0.469
            if is_dim:
                d.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=(18, 26, 36, 255))
                d.rounded_rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), radius=int(rad * 0.7), fill=(24, 34, 46, 255))
                for k in range(7):
                    bx = x0 + w * (0.20 + 0.60 * (k / 6.0))
                    bh = h * 0.24
                    d.line([(bx, y0 + h * 0.5 - bh * 0.5), (bx, y0 + h * 0.5 + bh * 0.5)], fill=(62, 82, 98, 120), width=max(1, int(2 * depth_s)))
            else:
                d.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=(42, 82, 104, 255))
                d.rounded_rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), radius=int(rad * 0.7), fill=(78, 134, 160, 255))
                for k in range(7):
                    bx = x0 + w * (0.20 + 0.60 * (k / 6.0))
                    bh = h * 0.30
                    d.line([(bx, y0 + h * 0.5 - bh * 0.5), (bx, y0 + h * 0.5 + bh * 0.5)], fill=(232, 248, 255, 235), width=max(2, int(2.6 * depth_s)))

    vig = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig, "RGBA")
    for y in range(180):
        a = int(175 * (1.0 - y / 179.0) ** 1.4)
        vd.line([(0, y), (WIDTH, y)], fill=(5, 10, 16, a))
    img.alpha_composite(vig)
    return img


# ==============================================================================
# 6. ORIGINAL UI OVERLAYS (TELEMETRY CARD, OPEN-ARC RING, MIST TAGS, CAPTIONS)
# ==============================================================================
def draw_science_telemetry_card(canvas: Image.Image, opacity: float, highlight_right: float) -> None:
    """Minimalist scientific telemetry ping card (distinct from iOS notification clone)."""
    if opacity <= 0.01:
        return
    d = ImageDraw.Draw(canvas, "RGBA")
    cw, ch = 640, 236
    x0, y0 = WIDTH * 0.5 - cw * 0.5, HEIGHT * 0.58 - ch * 0.5

    d.rounded_rectangle(
        (x0, y0, x0 + cw, y0 + ch),
        radius=16,
        fill=(11, 20, 29, int(240 * opacity)),
        outline=(92, 152, 178, int(135 * opacity)),
        width=2,
    )
    # Top telemetry bar
    d.ellipse((x0 + 28, y0 + 27, x0 + 38, y0 + 37), fill=(96, 198, 216, int(255 * opacity)))
    d.text((x0 + 48, y0 + 22), "哈佛经验取样 · 随机记录", font=get_font("zh", 17), fill=(158, 204, 220, int(225 * opacity)))
    rt = "2,250 人 · 25 万次采样"
    f_rt = get_font("zh", 14)
    d.text((x0 + cw - 28 - d.textlength(rt, font=f_rt), y0 + 25), rt, font=f_rt, fill=(138, 174, 190, int(195 * opacity)))
    d.line([(x0 + 26, y0 + 54), (x0 + cw - 26, y0 + 54)], fill=(78, 122, 142, int(90 * opacity)), width=1)

    d.text((x0 + 28, y0 + 70), "这一秒，你的注意力停在哪里？", font=get_font("zh", 31), fill=(244, 250, 252, int(255 * opacity)))
    d.text((x0 + 28, y0 + 114), "Where is your attention anchored at this exact moment?", font=get_font("en_italic", 16), fill=(172, 202, 214, int(215 * opacity)))

    bw, bh, by = 280, 56, y0 + 154
    d.rounded_rectangle(
        (x0 + 28, by, x0 + 28 + bw, by + bh),
        radius=10,
        fill=(24, 40, 52, int(215 * opacity)),
        outline=(78, 118, 138, int(125 * opacity)),
        width=1,
    )
    f_b1, f_b2 = get_font("zh", 20), get_font("en_italic", 13)
    t1z, t1e = "沉浸当下", "anchored in the present"
    d.text((x0 + 28 + (bw - d.textlength(t1z, font=f_b1)) * 0.5, by + 8), t1z, font=f_b1, fill=(224, 238, 245, int(235 * opacity)))
    d.text((x0 + 28 + (bw - d.textlength(t1e, font=f_b2)) * 0.5, by + 35), t1e, font=f_b2, fill=(160, 192, 206, int(200 * opacity)))

    rx0 = x0 + cw - 28 - bw
    hr = clamp(highlight_right)
    br = int(24 * (1 - hr) + 238 * hr)
    bg = int(40 * (1 - hr) + 178 * hr)
    bb = int(52 * (1 - hr) + 68 * hr)
    txt_col = (18, 14, 10, int(255 * opacity)) if hr > 0.5 else (224, 238, 245, int(235 * opacity))
    sub_col = (52, 38, 18, int(230 * opacity)) if hr > 0.5 else (160, 192, 206, int(200 * opacity))
    d.rounded_rectangle(
        (rx0, by, rx0 + bw, by + bh),
        radius=10,
        fill=(br, bg, bb, int(245 * opacity)),
        outline=(252, 222, 134, int((105 + 150 * hr) * opacity)),
        width=2 if hr > 0.3 else 1,
    )
    t2z, t2e = "思绪游离", "drifting elsewhere"
    d.text((rx0 + (bw - d.textlength(t2z, font=f_b1)) * 0.5, by + 8), t2z, font=f_b1, fill=txt_col)
    d.text((rx0 + (bw - d.textlength(t2e, font=f_b2)) * 0.5, by + 35), t2e, font=f_b2, fill=sub_col)


def draw_open_arc_469(canvas: Image.Image, progress: float, opacity: float) -> None:
    """Clean 270-degree gauge arc + concise bilingual legend."""
    if opacity <= 0.01:
        return
    d = ImageDraw.Draw(canvas, "RGBA")
    cx, cy, r = WIDTH - 156, 326, 76
    bbox = (cx - r, cy - r, cx + r, cy + r)
    d.arc(bbox, start=135, end=405, fill=(36, 54, 68, int(175 * opacity)), width=13)
    pct = WANDERING_PCT * clamp(progress)
    sweep = (pct / 100.0) * 270.0
    if sweep > 1.0:
        d.arc(bbox, start=135, end=135 + sweep, fill=(242, 188, 86, int(248 * opacity)), width=13)

    f_pct = get_font("zh", 42)
    pstr = f"{pct:.1f}%"
    d.text((cx - d.textlength(pstr, font=f_pct) * 0.5, cy - 26), pstr, font=f_pct, fill=(246, 224, 158, int(255 * opacity)))

    f_z, f_e = get_font("zh", 17), get_font("en_italic", 12)
    s1, s2 = "清醒时刻在走神", "waking hours elsewhere"
    d.text((cx - d.textlength(s1, font=f_z) * 0.5, cy + 88), s1, font=f_z, fill=(224, 236, 244, int(230 * opacity)))
    d.text((cx - d.textlength(s2, font=f_e) * 0.5, cy + 112), s2, font=f_e, fill=(168, 194, 208, int(185 * opacity)))

    lx, ly1 = cx - 88, cy + 152
    d.rounded_rectangle((lx, ly1, lx + 24, ly1 + 24), radius=6, fill=(78, 138, 166, int(255 * opacity)))
    d.text((lx + 34, ly1 - 2), "亮格 · 在场", font=f_z, fill=(228, 240, 246, int(238 * opacity)))
    d.text((lx + 34, ly1 + 19), "lit · present", font=f_e, fill=(162, 192, 206, int(185 * opacity)))

    ly2 = cy + 198
    d.rounded_rectangle((lx, ly2, lx + 24, ly2 + 24), radius=6, fill=(28, 42, 54, int(255 * opacity)))
    d.text((lx + 34, ly2 - 2), "暗格 · 走神", font=f_z, fill=(198, 214, 224, int(218 * opacity)))
    d.text((lx + 34, ly2 + 19), "dim · wandering", font=f_e, fill=(148, 174, 188, int(175 * opacity)))


def draw_mist_tag(
    canvas: Image.Image,
    x: float,
    y: float,
    zh: str,
    en: str,
    opacity: float,
    anchor: Optional[Tuple[float, float]] = None,
    compact: bool = False,
) -> None:
    if opacity <= 0.01:
        return
    d = ImageDraw.Draw(canvas, "RGBA")
    f_z = get_font("zh", 26 if not compact else 22)
    f_e = get_font("en_italic", 14 if not compact else 13)
    wz, we = d.textlength(zh, font=f_z), d.textlength(en, font=f_e)
    bw = max(wz, we) + (40 if not compact else 30)
    bh = 66 if not compact else 56
    x0, y0 = x - bw * 0.5, y - bh * 0.5

    if anchor is not None:
        ax, ay = anchor
        d.line([(x, y0 + bh), (ax, ay)], fill=(182, 214, 228, int(150 * opacity)), width=1)
        d.ellipse((ax - 3.5, ay - 3.5, ax + 3.5, ay + 3.5), fill=(228, 244, 250, int(210 * opacity)))

    d.rounded_rectangle(
        (x0, y0, x0 + bw, y0 + bh),
        radius=10,
        fill=(12, 22, 31, int(222 * opacity)),
        outline=(118, 162, 182, int(140 * opacity)),
        width=1,
    )
    d.text((x - wz * 0.5, y0 + 8), zh, font=f_z, fill=(238, 246, 250, int(255 * opacity)))
    d.text((x - we * 0.5, y0 + (41 if not compact else 35)), en, font=f_e, fill=(176, 204, 218, int(210 * opacity)))


def draw_stacked_caption(
    canvas: Image.Image,
    lines: List[Tuple[List[Tuple[str, bool]], str]],
    opacity: float,
    y_offset: float = 0.0,
) -> None:
    if opacity <= 0.01:
        return
    d = ImageDraw.Draw(canvas, "RGBA")
    is_two = len(lines) == 2
    cur_y = (38.0 if is_two else 52.0) + y_offset

    for segments, en_text in lines:
        total_chars = sum(len(t) for t, _ in segments)
        fsize = 52 if is_two else (40 if total_chars > 18 else 48)
        f_zh = get_font("zh", fsize)
        f_en = get_font("en_italic", 20 if is_two else 19)

        seg_ws = [d.textlength(t, font=f_zh) for t, _ in segments]
        cur_x = WIDTH * 0.5 - sum(seg_ws) * 0.5

        for (txt, is_gold), sw in zip(segments, seg_ws):
            fill_c = (246, 198, 88, int(255 * opacity)) if is_gold else (244, 248, 250, int(255 * opacity))
            d.text((cur_x, cur_y + 4), txt, font=f_zh, fill=(4, 8, 14, int(210 * opacity)))
            d.text(
                (cur_x, cur_y),
                txt,
                font=f_zh,
                fill=fill_c,
                stroke_width=3,
                stroke_fill=(7, 13, 20, int(245 * opacity)),
            )
            cur_x += sw

        cur_y += fsize + 6
        ew = d.textlength(en_text, font=f_en)
        d.text((WIDTH * 0.5 - ew * 0.5, cur_y + 2), en_text, font=f_en, fill=(4, 8, 14, int(205 * opacity)))
        d.text((WIDTH * 0.5 - ew * 0.5, cur_y), en_text, font=f_en, fill=(216, 232, 240, int(228 * opacity)))
        cur_y += 28


def draw_hud(canvas: Image.Image, frame: int) -> None:
    d = ImageDraw.Draw(canvas, "RGBA")
    # Bottom-left contextual academic reference card (zero personal logo, clean editorial footer)
    if 96 <= frame < 834:
        is_sci = frame >= 480
        rz = REF_SCIENCE_ZH if is_sci else REF_BURKEMAN_ZH
        re = REF_SCIENCE_EN if is_sci else REF_BURKEMAN_EN
        fz, fe = get_font("zh", 12), get_font("en_italic", 11)
        bw = max(d.textlength(rz, font=fz), d.textlength(re, font=fe)) + 22
        d.rounded_rectangle((22, HEIGHT - 50, 22 + bw, HEIGHT - 12), radius=6, fill=(9, 17, 25, 180))
        d.text((32, HEIGHT - 45), rz, font=fz, fill=(210, 228, 238, 215))
        d.text((32, HEIGHT - 27), re, font=fe, fill=(162, 188, 202, 185))
    elif frame >= 1425:
        fz = get_font("zh", 12)
        txt = "资料来源：Burkeman《Four Thousand Weeks》(2021) · Killingsworth & Gilbert, Science (2010)"
        d.text((28, HEIGHT - 28), txt, font=fz, fill=(205, 222, 232, 165))

    if 564 <= frame < 834:
        f_ill = get_font("zh", 12)
        lbl = "数据可视化示意 · illustrative"
        lw = d.textlength(lbl, font=f_ill)
        d.rounded_rectangle((WIDTH - lw - 40, HEIGHT - 40, WIDTH - 20, HEIGHT - 14), radius=6, fill=(14, 24, 34, 185))
        d.text((WIDTH - lw - 30, HEIGHT - 34), lbl, font=f_ill, fill=(195, 218, 228, 198))


# ==============================================================================
# 7. MASTER 55-SECOND FRAME ORCHESTRATOR (1650 FRAMES @ 30 FPS)
# ==============================================================================
def render_frame(frame: int) -> Image.Image:
    if frame < 96:
        # Beat 1 (0.0-3.2s): Nocturnal twilight horizon + solitary black figure standing right-of-center
        cam_z = smooth(frame, 0, 96, -1.6, -0.6)
        canvas = render_3d_nocturnal_horizon(
            horizon_y=304.0, cam_y=3.2, cam_z=cam_z, mist_x_frac=0.45,
            mist_intensity=0.92, beacon_intensity=0.18,
            hero_u=1.0, hero_v=4.0, hero_gold=smooth(frame, 16, 50, 0.0, 1.0),
            frame=frame,
        )
        # Compute exact pixel of tile center (wx=1.5, wz=4.5) for current cam_z
        dz = 4.5 - cam_z
        fx = WIDTH * 0.5 + (1.5 * 520.0) / dz
        fy = 304.0 + (3.2 * 520.0) / dz
        draw_lonely_black_figure(
            canvas, fx, fy, scale=1.08, opacity=1.0,
            rim_color=(165, 214, 232), rim_strength=0.78,
            halo_color=(245, 198, 88), halo_intensity=smooth(frame, 16, 50, 0.25, 0.85),
            shadow_stretch=1.1, phase=frame * 0.07,
        )

    elif frame < 186:
        # Beat 2 (3.2-6.2s): Zoom onto single lantern-gold week tile with 7 vertical light-bars
        wk = render_week_capsules_scene(frame)
        if frame < 112:
            prev = render_3d_nocturnal_horizon(
                horizon_y=304.0, cam_y=3.2, cam_z=-0.6, mist_x_frac=0.45,
                mist_intensity=0.92, beacon_intensity=0.18,
                hero_u=1.0, hero_v=4.0, hero_gold=1.0, frame=frame,
            )
            dz = 4.5 - (-0.6)
            draw_lonely_black_figure(
                prev, WIDTH * 0.5 + (1.5 * 520.0) / dz, 304.0 + (3.2 * 520.0) / dz,
                scale=1.08, opacity=1.0, phase=frame * 0.07,
            )
            canvas = Image.blend(prev, wk, smooth(frame, 96, 112, 0.0, 1.0))
        else:
            canvas = wk

    elif frame < 666:
        # Beats 3-7 (6.2-22.2s): Exact 80x52 = 4,160 editorial matrix
        if frame < 285:
            used_sw, used_dark, rem_hi, wander = 0.0, True, 0.0, 0.0
            c_val = smooth_out(frame, 190, 268, 0.0, float(TOTAL_CELLS))
            c_zh, c_en, c_col = "格 · 80 年 × 52 周", "tiles · 80 yrs × 52 wks", (232, 244, 250)
            c_op = smooth(frame, 190, 208, 0.0, 1.0)
            age_tag = 0.0
            b_sc = smooth_out(frame, 186, 224, 1.32, 1.0)
        elif frame < 390:
            used_sw = smooth(frame, 285, 352, 0.0, 1.0)
            used_dark, rem_hi, wander = True, 0.0, 0.0
            c_val = smooth_out(frame, 288, 360, 0.0, float(USED_CELLS))
            c_zh, c_en, c_col = "已翻篇的周", "weeks behind you", (214, 134, 108)
            c_op = 1.0
            age_tag = smooth(frame, 324, 352, 0.0, 1.0)
            b_sc = 1.0
        elif frame < 480:
            used_sw, used_dark, wander = 1.0, False, 0.0
            rem_hi = smooth(frame, 392, 428, 0.0, 1.0)
            c_val = smooth_out(frame, 392, 456, 0.0, float(REMAINING_CELLS))
            c_zh, c_en, c_col = "剩下的空白", "weeks unwritten", (126, 198, 224)
            c_op = smooth(frame, 466, 480, 1.0, 0.0) if frame > 466 else 1.0
            age_tag = 1.0
            b_sc = 1.0
        elif frame < 564:
            used_sw, used_dark, rem_hi, wander = 1.0, False, 0.15, 0.0
            c_val, c_zh, c_en, c_col, c_op, age_tag, b_sc = None, "", "", (232, 244, 250), 0.0, 0.0, 0.94
        else:
            used_sw, used_dark, rem_hi = 1.0, False, 0.0
            wander = smooth(frame, 568, 620, 0.0, 1.0)
            c_val, c_zh, c_en, c_col, c_op, age_tag, b_sc = None, "", "", (232, 244, 250), 0.0, 1.0, 0.96

        wall_im = render_editorial_matrix_scene(
            used_sweep=used_sw, used_dark_before=used_dark, remaining_hi=rem_hi,
            wandering_dim=wander, golden_mode=0.0, board_scale=b_sc,
            shift_x=-52.0 if frame < 480 or frame >= 564 else 0.0,
            shift_y=46.0,
            counter_value=c_val, counter_zh=c_zh, counter_en=c_en, counter_color=c_col, counter_opacity=c_op,
            show_axes=(frame < 480), show_age30_callout=age_tag, frame=frame,
        )

        if frame < 204:
            canvas = Image.blend(render_week_capsules_scene(185), wall_im, smooth(frame, 186, 204, 0.0, 1.0))
        else:
            canvas = wall_im

        if 480 <= frame < 572:
            ph_op = min(smooth(frame, 480, 498, 0.0, 1.0), smooth(frame, 554, 572, 1.0, 0.0))
            draw_science_telemetry_card(canvas, ph_op, smooth(frame, 520, 542, 0.0, 1.0))

        if frame >= 564:
            draw_open_arc_469(canvas, smooth(frame, 568, 628, 0.0, 1.0), smooth(frame, 564, 586, 0.0, 1.0))

    elif frame < 834:
        # Beats 8-9 (22.2-27.8s): Angled glide over 7-bar lit/dim tiles
        fly = render_flyover_capsules_scene(frame)
        if frame < 684:
            prev_w = render_editorial_matrix_scene(
                used_sweep=1.0, used_dark_before=False, remaining_hi=0.0, wandering_dim=1.0,
                golden_mode=0.0, board_scale=0.96, shift_x=-52.0, shift_y=46.0,
                show_axes=False, show_age30_callout=1.0, frame=665,
            )
            draw_open_arc_469(prev_w, 1.0, 1.0)
            canvas = Image.blend(prev_w, fly, smooth(frame, 666, 684, 0.0, 1.0))
        else:
            canvas = fly

        if frame >= 752:
            op_l = min(smooth(frame, 752, 774, 0.0, 1.0), smooth(frame, 818, 834, 1.0, 0.0))
            draw_mist_tag(canvas, WIDTH - 128, 405, "某一天 →", "someday", op_l, compact=True)

    elif frame < 1450:
        # Beats 10-14 (27.8-48.3s): Solitary black figure facing dim horizon -> lone gold tile -> lantern-gold ripple
        if frame < 1170:
            hy = 298.0
            cam_y = 3.1
            cam_z = -1.6 + smooth(frame, 834, 1170, 0.0, 0.35)
            mist = smooth(frame, 1060, 1170, 0.88, 0.48)
            beacon = 1.0
            wander_pat = smooth(frame, 954, 1050, 1.0, 0.0)
            darken = smooth(frame, 954, 1140, 0.0, 0.96)
            hero_g = smooth(frame, 1120, 1165, 0.0, 1.0)
            shock_r = -1.0
            fig_sc = 1.06
            rim_col = (145, 198, 218)
        elif frame < 1254:
            hy = smooth(frame, 1170, 1254, 298.0, 152.0)
            cam_y = smooth(frame, 1170, 1254, 3.1, 2.35)
            cam_z = -1.25 + smooth(frame, 1170, 1254, 0.0, 0.45)
            mist = smooth(frame, 1170, 1225, 0.48, 0.10)
            beacon = smooth(frame, 1170, 1225, 1.0, 0.0)
            wander_pat, darken, hero_g, shock_r = 0.0, 1.0, 1.0, -1.0
            fig_sc = smooth(frame, 1170, 1254, 1.06, 1.20)
            rim_col = (242, 198, 104)
        else:
            hy = smooth(frame, 1265, 1380, 152.0, 292.0)
            cam_y = smooth(frame, 1265, 1450, 2.35, 4.1)
            cam_z = -0.80 - smooth(frame, 1280, 1450, 0.0, 1.1)
            mist = smooth(frame, 1265, 1360, 0.10, 0.95)
            beacon, wander_pat, darken, hero_g = 0.0, 0.0, 1.0, 1.0
            shock_r = smooth_out(frame, 1254, 1390, 0.4, 38.0)
            fig_sc = smooth(frame, 1265, 1450, 1.20, 0.94)
            rim_col = (255, 224, 132)

        hor_im = render_3d_nocturnal_horizon(
            horizon_y=hy, cam_y=cam_y, cam_z=cam_z, mist_x_frac=0.50,
            mist_intensity=mist, beacon_intensity=beacon,
            hero_u=-0.5, hero_v=3.0, hero_gold=hero_g, darken_progress=darken,
            wandering_pattern=wander_pat, shockwave_r=shock_r, frame=frame,
        )
        # Keep black figure's feet locked directly on center of hero tile (wx=0.0, wz=3.5)
        dz = 3.5 - cam_z
        fy = hy + (cam_y * 520.0) / dz
        draw_lonely_black_figure(
            hor_im, WIDTH * 0.5, min(HEIGHT - 44.0, fy), scale=fig_sc, opacity=1.0,
            rim_color=rim_col, rim_strength=0.92 if shock_r > 0 else 0.72,
            halo_color=(248, 202, 92) if hero_g > 0.2 else (112, 174, 198),
            halo_intensity=0.95 if shock_r > 0 else (0.78 if hero_g > 0.2 else 0.32),
            shadow_stretch=1.35 if shock_r < 0 else 0.75, phase=frame * 0.07,
        )

        if frame < 854:
            canvas = Image.blend(render_flyover_capsules_scene(frame), hor_im, smooth(frame, 834, 854, 0.0, 1.0))
        else:
            canvas = hor_im

        if 848 <= frame < 1185:
            b_op = min(smooth(frame, 848, 872, 0.0, 1.0), smooth(frame, 1162, 1185, 1.0, 0.0))
            draw_mist_tag(canvas, WIDTH * 0.5, 286, "某一天", "someday", b_op, compact=True)

        # Original 30-year postponement tags drifting in mist
        if 865 <= frame < 972:
            op1 = min(smooth(frame, 865, 886, 0.0, 1.0), smooth(frame, 952, 972, 1.0, 0.0))
            draw_mist_tag(canvas, 326, 412, "等手头项目收尾", "once this project ends", op1, anchor=(385, 574))
        if 900 <= frame < 1010:
            op2 = min(smooth(frame, 900, 922, 0.0, 1.0), smooth(frame, 990, 1010, 1.0, 0.0))
            draw_mist_tag(canvas, 940, 412, "等收入再稳一点", "once income feels safer", op2, anchor=(820, 535))
        if 968 <= frame < 1066:
            op3 = min(smooth(frame, 968, 988, 0.0, 1.0), smooth(frame, 1046, 1066, 1.0, 0.0))
            draw_mist_tag(canvas, 290, 526, "等孩子长大省心", "once the kids grow up", op3, anchor=(422, 490))
        if 1005 <= frame < 1098:
            op4 = min(smooth(frame, 1005, 1025, 0.0, 1.0), smooth(frame, 1078, 1098, 1.0, 0.0))
            draw_mist_tag(canvas, 986, 526, "等房贷彻底清零", "once the mortgage clears", op4, anchor=(825, 456))
        if 1052 <= frame < 1126:
            op5 = min(smooth(frame, 1052, 1070, 0.0, 1.0), smooth(frame, 1108, 1126, 1.0, 0.0))
            draw_mist_tag(canvas, 928, 412, "等真正清闲下来", "once life slows down", op5, anchor=(790, 380))
        if 1118 <= frame < 1188:
            op6 = min(smooth(frame, 1118, 1136, 0.0, 1.0), smooth(frame, 1168, 1188, 1.0, 0.0))
            draw_mist_tag(canvas, 336, 412, "等下一个“某一天”……", 'waiting for another "someday"...', op6)

    else:
        # Beat 15 (48.3-55.0s): Pullback high into floating 4,160 golden constellation board
        fin_sc = smooth_out(frame, 1450, 1650, 1.18, 0.78)
        fin_im = render_editorial_matrix_scene(
            used_sweep=0.0, used_dark_before=False, remaining_hi=0.0,
            wandering_dim=0.0, golden_mode=1.0, board_scale=fin_sc,
            shift_x=0.0, shift_y=124.0, show_axes=False, frame=frame,
        )
        if frame < 1495:
            prev_g = render_3d_nocturnal_horizon(
                horizon_y=292.0, cam_y=smooth(frame, 1450, 1495, 4.1, 6.2), cam_z=-1.9, mist_x_frac=0.50,
                mist_intensity=smooth(frame, 1450, 1495, 0.95, 0.20), beacon_intensity=0.0,
                hero_u=-0.5, hero_v=3.0, hero_gold=1.0, darken_progress=1.0, shockwave_r=38.0, frame=frame,
            )
            draw_lonely_black_figure(
                prev_g, WIDTH * 0.5, 616.0, scale=0.88, opacity=smooth(frame, 1450, 1480, 1.0, 0.0),
                rim_color=(255, 224, 132), rim_strength=0.9, halo_intensity=1.0, phase=frame * 0.07,
            )
            canvas = Image.blend(prev_g, fin_im, smooth(frame, 1450, 1495, 0.0, 1.0))
        else:
            canvas = fin_im

    caption_spec = _get_caption_for_frame(frame)
    if caption_spec is not None:
        lines, op, dy = caption_spec
        draw_stacked_caption(canvas, lines, op, dy)

    draw_hud(canvas, frame)
    return canvas.convert("RGB")


def _get_caption_for_frame(frame: int):
    """100% original literary Chinese + English copy across all 15 beats."""
    schedule = [
        (0, 96, [
            ([("按 80 岁算", False)], "At eighty years,"),
            ([("人生满打满算，也就 ", False), ("4000", True), (" 个星期", False)], "a lifetime fits into 4,000 weeks"),
        ]),
        (96, 186, [([("眼前这一格，就是完整的一周", False)], "This single tile holds seven whole days")]),
        (186, 285, [([("纵向 52 格，拼出一整年", False)], "Fifty-two tiles stacked make a single year")]),
        (285, 390, [([("走到 30 岁，前 1560 格已经翻篇", False)], "By thirty, 1,560 tiles are already behind you")]),
        (390, 480, [([("往后余生，还剩 2600 格空白", False)], "Ahead of you, 2,600 tiles remain unwritten")]),
        (480, 564, [([("哈佛团队曾随机追踪 2250 人的日常", False)], "Harvard researchers pinged 2,250 people at random")]),
        (564, 666, [([("高达 ", False), ("46.9%", True), (" 的清醒时刻，我们都在走神", False)], "46.9% of waking hours, our minds are elsewhere")]),
        (666, 750, [([("而思绪飘走时，人往往更难感到快乐", False)], "And a wandering mind is rarely a happier one")]),
        (750, 834, [([("我们总习惯把重心，押在“某一天”", False)], 'We keep placing our weight on "someday"')]),
        (834, 954, [([("心里默念：熬过这阵，就好了", False)], "Telling ourselves: once this passes, life begins")]),
        (954, 1086, [([("于是，眼下的日子全成了垫脚石", False)], "So ordinary days get demoted to stepping stones")]),
        (1086, 1170, [([("可真正走到那天，又开始等下一次", False)], "Yet when that day arrives, another wait begins")]),
        (1170, 1254, [([("你苦苦等的那一格，究竟在哪？", False)], "Where is the tile you've been waiting for?")]),
        (1254, 1425, [
            ([("其实没有遥远的“某一天”", False)], 'There is no distant "someday"'),
            ([("只有脚下这一格 ", False), ("今天", True)], "only the today beneath your feet"),
        ]),
        (1425, 1650, [
            ([("4000", True), (" 个星期", False)], "Four thousand weeks—"),
            ([("每一格，都不该只是", False), ("彩排", True)], "not a single one is a rehearsal"),
        ]),
    ]
    for idx, (s, e, lines) in enumerate(schedule):
        if s <= frame < e:
            local = frame - s
            dur = e - s
            fi = smooth_out(local, 0, 11, 0.0, 1.0)
            fo = 1.0 if idx == len(schedule) - 1 else smooth(local, dur - 11, dur, 1.0, 0.0)
            return lines, min(fi, fo), smooth_out(local, 0, 12, 8.0, 0.0)
    return None


# ==============================================================================
# 8. COVERS: 16:9 LANDSCAPE (`cover.png`) + 6:7 WECHAT CHANNELS (`cover_shipinhao_6x7.png`)
# ==============================================================================
def render_cover_16x9(out_path: Path) -> None:
    canvas = render_3d_nocturnal_horizon(
        horizon_y=328.0, cam_y=3.1, cam_z=-1.5, mist_x_frac=0.50,
        mist_intensity=0.95, beacon_intensity=0.35,
        hero_u=0.0, hero_v=4.0, hero_gold=1.0, frame=24, tile_shift_x=0.5,
    )
    vig = Image.new("RGBA", (WIDTH, 320), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig, "RGBA")
    for y in range(320):
        a = int(185 * (1.0 - y / 319.0) ** 1.35)
        vd.line([(0, y), (WIDTH, y)], fill=(5, 10, 16, a))
    canvas.alpha_composite(vig, (0, 0))

    # Exact tile center (wx=0.0, wz=4.5) with cam_z=-1.5 -> dz=6.0 -> fy = 328 + 1612/6 = 596.7
    draw_lonely_black_figure(
        canvas, WIDTH * 0.5, 597.0, scale=1.18, opacity=1.0,
        rim_color=(248, 214, 124), rim_strength=0.92,
        halo_color=(246, 198, 86), halo_intensity=0.95,
        shadow_stretch=1.25, phase=0.2,
    )

    d = ImageDraw.Draw(canvas, "RGBA")
    f_l1 = get_font("zh", 58)
    l1 = "人这一生"
    w1 = d.textlength(l1, font=f_l1)
    d.text((WIDTH * 0.5 - w1 * 0.5, 54), l1, font=f_l1, fill=(246, 250, 252, 255), stroke_width=3, stroke_fill=(6, 12, 18, 240))

    f_side, f_big = get_font("zh", 70), get_font("zh", 106)
    p1, p2, p3 = "满打满算 ", "4000", " 周"
    wp1, wp2, wp3 = d.textlength(p1, font=f_side), d.textlength(p2, font=f_big), d.textlength(p3, font=f_side)
    sx = WIDTH * 0.5 - (wp1 + wp2 + wp3) * 0.5

    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    gd.text((sx + wp1, 118), p2, font=f_big, fill=(246, 198, 82, 155))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=14))
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas, "RGBA")

    for txt, font, tx, ty, col in [
        (p1, f_side, sx, 146, (246, 218, 124, 255)),
        (p2, f_big, sx + wp1, 118, (255, 232, 134, 255)),
        (p3, f_side, sx + wp1 + wp2, 146, (246, 218, 124, 255)),
    ]:
        d.text((tx, ty + 5), txt, font=font, fill=(6, 10, 16, 225))
        d.text((tx, ty), txt, font=font, fill=col, stroke_width=3, stroke_fill=(10, 16, 24, 240))

    f_en = get_font("en_italic", 21)
    en = "Four Thousand Weeks · Not a Single One Is a Rehearsal"
    d.text((WIDTH * 0.5 - d.textlength(en, font=f_en) * 0.5, 244), en, font=f_en, fill=(214, 232, 240, 230))

    draw_mist_tag(canvas, WIDTH - 154, HEIGHT - 52, "30岁 · 已翻篇1560格", "age 30 · 2,600 left", 1.0, compact=True)

    canvas.convert("RGB").save(out_path, format="PNG", optimize=True)
    print(f"[cover-16x9] saved {out_path} ({out_path.stat().st_size} bytes)", flush=True)


def render_cover_shipinhao_6x7(out_path: Path) -> None:
    """WeChat Channels 6:7 portrait/feed cover (1080x1260) — high-impact mobile readability."""
    cw, ch = 1080, 1260
    canvas = render_3d_nocturnal_horizon(
        horizon_y=620.0, cam_y=3.3, cam_z=-1.6, mist_x_frac=0.50,
        mist_intensity=0.95, beacon_intensity=0.38,
        hero_u=0.0, hero_v=3.0, hero_gold=1.0, frame=24,
        out_w=cw, out_h=ch, tile_shift_x=0.5,
    )
    # Dark top vignette for bold headline legibility at 200px thumbnail scale
    vig = Image.new("RGBA", (cw, 560), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig, "RGBA")
    for y in range(560):
        a = int(205 * (1.0 - y / 559.0) ** 1.3)
        vd.line([(0, y), (cw, y)], fill=(5, 10, 16, a))
    canvas.alpha_composite(vig, (0, 0))

    # Exact tile center (wx=0.0, wz=3.5) with cam_z=-1.6 -> dz=5.1, focal=520*(1080/1280)=438.75
    focal_p = 520.0 * (cw / float(WIDTH))
    fy = 620.0 + (3.3 * focal_p) / (3.5 - (-1.6))
    draw_lonely_black_figure(
        canvas, cw * 0.5, fy, scale=1.58, opacity=1.0,
        rim_color=(250, 218, 128), rim_strength=0.95,
        halo_color=(248, 200, 88), halo_intensity=1.0,
        shadow_stretch=1.35, phase=0.2,
    )

    d = ImageDraw.Draw(canvas, "RGBA")
    # Series corner badge (top-left, subtle)
    f_badge = get_font("zh", 28)
    btxt = "时间刻度 · 视觉科普"
    bw = d.textlength(btxt, font=f_badge) + 36
    d.rounded_rectangle((56, 56, 56 + bw, 108), radius=10, fill=(18, 36, 48, 215), outline=(120, 178, 198, 165), width=2)
    d.text((74, 66), btxt, font=f_badge, fill=(216, 238, 246, 245))

    # Big 2-line headline (>1/8 frame height for 200px thumbnail legibility)
    f_top = get_font("zh", 84)
    l1 = "人这一生只有"
    d.text((cw * 0.5 - d.textlength(l1, font=f_top) * 0.5, 168), l1, font=f_top, fill=(246, 250, 252, 255), stroke_width=4, stroke_fill=(6, 12, 18, 245))

    f_num = get_font("zh", 156)
    f_unit = get_font("zh", 94)
    p_num, p_unit = "4000", " 周"
    wn, wu = d.textlength(p_num, font=f_num), d.textlength(p_unit, font=f_unit)
    sx = cw * 0.5 - (wn + wu) * 0.5

    glow = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    gd.text((sx, 274), p_num, font=f_num, fill=(248, 198, 82, 165))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=18))
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas, "RGBA")

    d.text((sx, 278), p_num, font=f_num, fill=(8, 12, 18, 230))
    d.text((sx, 272), p_num, font=f_num, fill=(255, 228, 124, 255), stroke_width=5, stroke_fill=(12, 18, 26, 245))
    d.text((sx + wn, 326), p_unit, font=f_unit, fill=(248, 218, 122, 255), stroke_width=4, stroke_fill=(12, 18, 26, 245))

    # Concise bottom sub-hook pill (within safe zone above bottom UI)
    f_sub = get_font("zh", 42)
    stxt = "30 岁已用 1560 格 · 46.9% 还在走神"
    sw = d.textlength(stxt, font=f_sub) + 56
    d.rounded_rectangle((cw * 0.5 - sw * 0.5, 1084, cw * 0.5 + sw * 0.5, 1158), radius=16, fill=(10, 20, 30, 225), outline=(240, 196, 98, 190), width=2)
    d.text((cw * 0.5 - d.textlength(stxt, font=f_sub) * 0.5, 1098), stxt, font=f_sub, fill=(248, 232, 178, 255))

    canvas.convert("RGB").save(out_path, format="PNG", optimize=True)
    print(f"[cover-6x7] saved {out_path} ({out_path.stat().st_size} bytes)", flush=True)


def render_video(out_mp4: Path) -> None:
    t0 = time.time()
    cmd = [
        "/opt/homebrew/bin/ffmpeg",
        "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{WIDTH}x{HEIGHT}",
        "-pix_fmt", "rgb24",
        "-r", str(FPS),
        "-i", "-",
        "-i", str(BGM_PATH),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-t", "55",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-crf", "18",
        "-preset", "fast",
        "-movflags", "+faststart",
        "-c:a", "aac",
        "-b:a", "192k",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    for f in range(DURATION_FRAMES):
        img = render_frame(f)
        proc.stdin.write(img.tobytes())
        if (f + 1) % 150 == 0 or f == DURATION_FRAMES - 1:
            print(f"[video] frame {f + 1}/{DURATION_FRAMES} ({time.time() - t0:.1f}s)", flush=True)

    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    rc = proc.wait()
    if rc != 0:
        print(err[-2000:], file=sys.stderr)
        raise RuntimeError(f"ffmpeg failed ({rc})")
    print(f"[video] saved {out_mp4} ({out_mp4.stat().st_size} bytes) in {time.time() - t0:.1f}s", flush=True)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    render_cover_16x9(OUT_DIR / "cover.png")
    render_cover_shipinhao_6x7(OUT_DIR / "cover_shipinhao_6x7.png")
    render_video(OUT_DIR / "life-4000-weeks.mp4")


if __name__ == "__main__":
    main()
