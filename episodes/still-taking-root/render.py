#!/opt/homebrew/bin/python3.13
"""
Standalone Cinematic Essay Renderer (Silent Master):
「别急着否定自己，你只是还在扎根」(still-taking-root)

Style: 暗夜暖金·纯中文对比视觉散文 (1280x720, 30fps, 54.0s, Silent / Zero Audio Track)
Features:
- 0.0-5.2s Left-vs-Right instant contrast hook (地面能看见的 4年仅长3厘米 vs 冻土下看不见的 地下扎根数百米)
- 5.2-16.5s Winter horizon profile + layered parallax snow (70 flakes) + lone lantern silhouette beside tiny sprout
- 16.5-29.5s Smooth vertical camera pan into subterranean cutaway + growing recursive golden root network + energy pulses
- 29.5-38.5s Resonant full subterranean golden root web + rising golden energy orbs
- 38.5-54.0s Midnight -> Golden Dawn sunrise thaw + luminous sprout unfurling golden leaves + floating gold particles
- Outputs silent MP4 (out/still-taking-root/still-taking-root_silent.mp4) + 16:9 / 3:4 / 6:7 covers + Douyin publish info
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

SLUG = "still-taking-root"
DURATION = 54.0
EP_DIR = ROOT / "episodes" / SLUG
OUT_DIR = ROOT / "out" / SLUG

ICE_BLUE = (142, 194, 238)
AMBER = (242, 152, 62)

# Deterministic starfield, 70 parallax snowflakes, underground energy orbs, and dawn gold motes
_RNG = np.random.default_rng(20261214)

STARS = [
    (
        float(_RNG.uniform(18, W - 18)),
        float(_RNG.uniform(16, H * 0.56)),
        float(_RNG.uniform(1.0, 2.3)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.4, 1.0)),
    )
    for _ in range(90)
]

# 70 layered parallax snow flakes: (x0, y0, size, speed_y, drift_amp, phase, is_fg)
SNOW_FLAKES = [
    (
        float(_RNG.uniform(0, W)),
        float(_RNG.uniform(0, H)),
        float(_RNG.uniform(2.2, 4.2) if i < 24 else _RNG.uniform(1.1, 2.2)),
        float(_RNG.uniform(58.0, 92.0) if i < 24 else _RNG.uniform(28.0, 52.0)),
        float(_RNG.uniform(14.0, 28.0) if i < 24 else _RNG.uniform(6.0, 14.0)),
        float(_RNG.uniform(0.0, 6.28)),
        i < 24,
    )
    for i in range(70)
]

# Hook-card snowflakes clipped to left panel
HOOK_SNOW = [
    (
        float(_RNG.uniform(96, 596)),
        float(_RNG.uniform(252, 474)),
        float(_RNG.uniform(1.4, 3.0)),
        float(_RNG.uniform(30.0, 65.0)),
        float(_RNG.uniform(0.0, 6.28)),
    )
    for _ in range(28)
]

# Rising underground energy orbs
ENERGY_ORBS = [
    (
        float(_RNG.uniform(-340.0, 340.0)),
        float(_RNG.uniform(60.0, 420.0)),
        float(_RNG.uniform(0.55, 1.35)),
        float(_RNG.uniform(2.5, 5.2)),
        float(_RNG.uniform(0.0, 6.28)),
    )
    for _ in range(38)
]

# Dawn floating gold particles
DAWN_MOTES = [
    (
        float(_RNG.uniform(60, W - 60)),
        float(_RNG.uniform(90, H - 60)),
        float(_RNG.uniform(1.5, 3.8)),
        float(_RNG.uniform(12.0, 28.0)),
        float(_RNG.uniform(0.0, 6.28)),
    )
    for _ in range(42)
]

CAPTIONS = [
    (0.15, 5.2, "别急着否定自己，你只是还在扎根", ["还在扎根"], "地上看似毫无动静，冻土之下正悄悄蓄力"),
    (5.4, 11.0, "有时候努力了很久，四周却依然寒冷", ["依然寒冷"], "表面上似乎毫无进展，很容易让人开始自我怀疑"),
    (11.2, 16.4, "别只盯着地面上的荒芜，把视线往下挪", ["视线往下挪"], "真正撑起高度的力量，往往长在看不见的暗处"),
    (16.7, 23.0, "竹子用四年时间，只长高了三厘米", ["三厘米"], "但它已在冻土深处，默默延展出数百米根系"),
    (23.2, 29.4, "你熬过的夜、吞下的委屈，都没有白费", ["没有白费"], "每一次看似停滞的坚持，都在地下生出新根"),
    (29.7, 38.3, "所有让你焦虑的沉默期，都在攒底气", ["攒底气"], "根系织得越密，能量就越源源不断涌向枝头"),
    (38.6, 46.2, "根扎得越深，未来的风雪就越难把你吹倒", ["根扎得越深", "吹倒"], "黑夜终会过去，冻土也会在黎明时分悄悄融化"),
    (46.4, 53.7, "沉住气，慢慢来，你的花期只是来得晚一点", ["沉住气", "来得晚一点"], "再给自己一点耐心，你正在变成更好的自己"),
]


def _build_root_segments(
    seed: int,
    max_depth: int = 6,
    base_len: float = 96.0,
    spread: float = 0.48,
) -> list[tuple[float, float, float, float, int, float, int]]:
    """
    Generate normalized fractal root segments anchored at (0, 0) pointing downward (+y).
    Each segment: (x0, y0, x1, y1, depth_idx, thickness, branch_id)
    """
    rng = np.random.default_rng(seed)
    segs: list[tuple[float, float, float, float, int, float, int]] = []
    branch_counter = 0

    def rec(x: float, y: float, angle: float, length: float, depth: int, thick: float) -> None:
        nonlocal branch_counter
        if depth >= max_depth:
            return
        # Slight organic curve via 2 sub-steps
        mid_ang = angle + float(rng.uniform(-0.10, 0.10))
        xm = x + math.sin(mid_ang) * (length * 0.5)
        ym = y + math.cos(mid_ang) * (length * 0.5)
        end_ang = mid_ang + float(rng.uniform(-0.12, 0.12))
        x1 = xm + math.sin(end_ang) * (length * 0.5)
        y1 = ym + math.cos(end_ang) * (length * 0.5)

        bid = branch_counter
        branch_counter += 1
        segs.append((x, y, xm, ym, depth, thick, bid))
        segs.append((xm, ym, x1, y1, depth, thick * 0.92, bid))

        # Split into 2 main child branches (plus occasional fine lateral rootlet)
        jitter_l = float(rng.uniform(-0.10, 0.08))
        jitter_r = float(rng.uniform(-0.08, 0.10))
        decay = float(rng.uniform(0.73, 0.81))
        rec(x1, y1, end_ang - spread * (0.85 - depth * 0.05) + jitter_l, length * decay, depth + 1, thick * 0.68)
        rec(x1, y1, end_ang + spread * (0.85 - depth * 0.05) + jitter_r, length * decay, depth + 1, thick * 0.68)
        if depth in (1, 2, 3) and rng.random() > 0.45:
            side = -1.0 if rng.random() < 0.5 else 1.0
            rec(xm, ym, end_ang + side * spread * 1.15, length * 0.52, depth + 2, thick * 0.50)

    # Central taproot + twin primary shoulders
    rec(0.0, 0.0, -0.22, base_len * 0.92, 0, 7.2)
    rec(0.0, 0.0, 0.24, base_len * 0.95, 0, 7.2)
    rec(0.0, 0.0, 0.01, base_len * 1.05, 0, 8.2)
    return segs


HOOK_ROOTS = _build_root_segments(seed=101, max_depth=5, base_len=52.0, spread=0.48)
MAIN_ROOTS = _build_root_segments(seed=202, max_depth=6, base_len=98.0, spread=0.49)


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


def _draw_traveler(
    overlay: Image.Image,
    d: ImageDraw.ImageDraw,
    foot_x: float,
    foot_y: float,
    scale: float,
    t: float,
    wind_strength: float,
    warm_mix: float,
    alpha: int = 255,
    facing: int = 1,
) -> None:
    """Native matte-obsidian cloaked traveler with warm rim light & glowing lantern."""
    if alpha <= 2:
        return
    s = scale
    f = float(facing)
    rim = lerp_rgb(ICE_BLUE, GOLD, clamp(0.35 + 0.65 * warm_mix))
    body = lerp_rgb((11, 15, 25), (22, 16, 14), warm_mix)

    d.ellipse((foot_x - 30 * s, foot_y - 4 * s, foot_x + 30 * s, foot_y + 7 * s), fill=(4, 6, 12, int(alpha * 0.65)))
    _draw_glow_circle(overlay, foot_x + 14 * s * f, foot_y + 2 * s, 30 * s, GOLD, int(alpha * (0.36 + 0.28 * warm_mix)))

    breathe = math.sin(t * 1.8) * 1.2 * s
    base_y = foot_y - breathe

    # Legs standing calmly
    d.line((foot_x - 4 * s, base_y - 26 * s, foot_x - 5 * s, foot_y), fill=(*body, alpha), width=max(2, int(5 * s)))
    d.line((foot_x + 4 * s, base_y - 26 * s, foot_x + 5 * s, foot_y), fill=(*body, alpha), width=max(2, int(5 * s)))

    # Cloak swaying gently
    flutter1 = math.sin(t * 3.4) * 4.2 * wind_strength * s
    flutter2 = math.cos(t * 4.6 + 1.0) * 3.2 * wind_strength * s
    trail = (13.0 + 12.0 * wind_strength) * s
    cloak = [
        (foot_x - 6 * s * f, base_y - 68 * s),
        (foot_x + 10 * s * f, base_y - 66 * s),
        (foot_x + 14 * s * f, base_y - 44 * s),
        (foot_x + 12 * s * f, base_y - 18 * s),
        (foot_x - 6 * s * f, base_y - 16 * s),
        (foot_x - trail * f + flutter1, base_y - 18 * s + flutter2 * 0.3),
        (foot_x - trail * 0.72 * f + flutter2, base_y - 44 * s),
    ]
    d.polygon(cloak, fill=(*body, alpha))
    d.line(
        [
            (foot_x + 8 * s * f, base_y - 66 * s),
            (foot_x + 14 * s * f, base_y - 44 * s),
            (foot_x + 12 * s * f, base_y - 20 * s),
        ],
        fill=(*rim, int(alpha * 0.92)),
        width=max(2, int(2.5 * s)),
    )

    hx, hy, hr = foot_x + 2 * s * f, base_y - 78 * s, 11.2 * s
    d.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=(*body, alpha))
    a0, a1 = (-60, 65) if facing > 0 else (115, 240)
    d.arc((hx - hr, hy - hr, hx + hr, hy + hr), start=a0, end=a1, fill=(*rim, int(alpha * 0.92)), width=max(2, int(2.2 * s)))

    # Extended arm holding warm golden lantern
    hand_x = foot_x + 20 * s * f
    hand_y = base_y - 46 * s
    d.line((foot_x + 8 * s * f, base_y - 56 * s, hand_x, hand_y), fill=(*body, alpha), width=max(2, int(3.8 * s)))
    sway = math.sin(t * 2.8) * 2.2 * wind_strength * s
    lx, ly = hand_x + sway, hand_y + 10 * s
    d.line((hand_x, hand_y, lx, ly - 4 * s), fill=(*GOLD, int(alpha * 0.85)), width=max(1, int(1.5 * s)))
    _draw_glow_circle(overlay, lx, ly, 28 * s, GOLD, int(alpha * 0.85))
    d.rounded_rectangle((lx - 3.5 * s, ly - 5 * s, lx + 3.5 * s, ly + 5 * s), radius=max(1, int(2 * s)), fill=(255, 234, 174, alpha), outline=(*GOLD, alpha))


def _draw_tiny_sprout(
    d: ImageDraw.ImageDraw,
    bx: float,
    by: float,
    scale: float,
    t: float,
    warm_mix: float,
    alpha: int,
) -> None:
    """Small winter sprout shivering gently on frozen ground."""
    if alpha <= 2:
        return
    sway = math.sin(t * 3.8) * 2.5 * scale * (1.0 - 0.6 * warm_mix)
    stem_col = lerp_rgb((128, 166, 198), GOLD, warm_mix)
    leaf_col = lerp_rgb((162, 204, 236), (255, 224, 138), warm_mix)
    tx, ty = bx + sway, by - 28 * scale
    d.line((bx, by, bx + sway * 0.4, by - 14 * scale, tx, ty), fill=(*stem_col, alpha), width=max(2, int(2.8 * scale)))
    d.polygon([(tx, ty), (tx - 10 * scale, ty - 7 * scale), (tx - 3 * scale, ty + 3 * scale)], fill=(*leaf_col, alpha))
    d.polygon([(tx, ty + 3 * scale), (tx + 11 * scale, ty - 5 * scale), (tx + 4 * scale, ty + 5 * scale)], fill=(*leaf_col, alpha))


def _draw_fractal_roots(
    overlay: Image.Image,
    d: ImageDraw.ImageDraw,
    segs: list[tuple[float, float, float, float, int, float, int]],
    origin_x: float,
    origin_y: float,
    scale_x: float,
    scale_y: float,
    growth: float,
    max_depth: int,
    t: float,
    alpha: int,
    pulse_strength: float = 1.0,
) -> None:
    """Draw animated fractal golden roots with outer glow and traveling energy light pulses."""
    if alpha <= 2 or growth <= 0.01:
        return
    active_depth = growth * max_depth
    pulse = 0.80 + 0.20 * math.sin(t * 2.8) * pulse_strength

    for x0, y0, x1, y1, depth, thick, bid in segs:
        if depth >= active_depth:
            continue
        seg_frac = clamp(active_depth - depth)
        px0 = origin_x + x0 * scale_x
        py0 = origin_y + y0 * scale_y
        px1 = origin_x + lerp(x0, x1, seg_frac) * scale_x
        py1 = origin_y + lerp(y0, y1, seg_frac) * scale_y

        depth_fade = 1.0 - depth * 0.10
        w_outer = max(2, int(thick * 1.85 * scale_x))
        w_core = max(1, int(thick * 0.72 * scale_x))
        a_outer = int(alpha * 0.34 * depth_fade * pulse)
        a_core = int(alpha * 0.92 * depth_fade)

        d.line((px0, py0, px1, py1), fill=(*AMBER, a_outer), width=w_outer)
        d.line((px0, py0, px1, py1), fill=(*GOLD, a_core), width=w_core)

        # Traveling bright energy light pulse along active root segments
        wave = (t * 0.95 - depth * 0.24 + (bid % 7) * 0.14) % 1.6
        if 0.0 <= wave <= 1.0 and seg_frac > 0.35:
            u = wave
            ex = lerp(px0, px1, u)
            ey = lerp(py0, py1, u)
            r_p = max(2.0, thick * 0.65 * scale_x)
            d.ellipse((ex - r_p, ey - r_p, ex + r_p, ey + r_p), fill=(255, 246, 200, int(alpha * 0.95)))


def _draw_snow(d: ImageDraw.ImageDraw, t: float, y_limit: float, alpha: int) -> None:
    if alpha <= 2:
        return
    for x0, y0, sz, spd_y, amp_x, ph, is_fg in SNOW_FLAKES:
        y = (y0 + t * spd_y) % max(40.0, y_limit)
        x = (x0 + math.sin(t * 1.3 + ph) * amp_x - t * (16.0 if is_fg else 8.0)) % W
        a = int(alpha * (0.78 if is_fg else 0.45))
        col = WHITE if is_fg else SILVER
        d.ellipse((x - sz, y - sz, x + sz, y + sz), fill=(*col, a))


def _draw_act1_split_hook(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float) -> None:
    draw_split_hook_chrome(
        d,
        left_pill="地面能看见的",
        left_val="4年仅长 3 厘米",
        left_sub="寒冬荒芜 · 看似停滞毫无进展",
        right_pill="冻土下看不见的",
        right_badge="蓄力爆发",
        right_val="地下扎根数百米",
        right_sub="默默延展 · 积蓄撑起未来的力量",
    )

    # Left panel: frozen barren winter horizon + shivering tiny sprout + cold falling snow
    l_hy = 474
    d.polygon([(94, l_hy), (598, l_hy), (598, 514), (94, 514)], fill=(14, 22, 36, 220))
    d.line((94, l_hy, 598, l_hy), fill=(*ICE_BLUE, 185), width=2)
    # Distant faint snowy hill
    d.polygon([(94, l_hy), (210, l_hy - 26), (346, l_hy - 12), (485, l_hy - 30), (598, l_hy)], fill=(18, 28, 46, 190))
    _draw_tiny_sprout(d, 346, l_hy, 1.15, t, 0.0, 235)
    for x0, y0, sz, spd, ph in HOOK_SNOW:
        y = 252 + ((y0 - 252 + t * spd) % (l_hy - 256))
        x = 96 + ((x0 - 96 + math.sin(t * 2.0 + ph) * 10.0) % 500)
        d.ellipse((x - sz, y - sz, x + sz, y + sz), fill=(*SILVER, 185))

    # Right panel: frozen surface line at top + glowing fractal golden root network growing downward
    r_hy = 316
    d.polygon([(682, r_hy), (1186, r_hy), (1186, 516), (682, 516)], fill=(18, 14, 16, 230))
    d.line((682, r_hy, 1186, r_hy), fill=(*GOLD, 210), width=2)
    _draw_tiny_sprout(d, 934, r_hy, 0.85, t, 0.55, 225)
    g = ease_out(clamp((t - 0.12) / 4.2))
    _draw_glow_circle(overlay, 934, 412, 115 * g + 20, AMBER, int(130 * g + 25))
    _draw_fractal_roots(overlay, d, HOOK_ROOTS, 934, r_hy + 2, 1.08, 0.92, g, 5, t, 250)


def _draw_act2_winter_surface(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    """5.2-16.5s: Winter horizon profile + layered parallax snow (70 flakes) + lone lantern silhouette beside tiny sprout."""
    if alpha <= 2:
        return
    hy = int(H * 0.68)

    # Distant winter mountains
    ridge = [
        (0, hy), (130, hy - 54), (310, hy - 24), (520, hy - 72),
        (740, hy - 32), (960, hy - 66), (1160, hy - 28), (W, hy - 44), (W, hy),
    ]
    d.polygon(ridge, fill=(13, 21, 36, int(alpha * 0.92)))
    d.line(ridge[:-1], fill=(*ICE_BLUE, int(alpha * 0.38)), width=2)

    # Frozen snow ground plane
    d.polygon([(0, hy), (W, hy), (W, H), (0, H)], fill=(10, 17, 30, int(alpha * 0.96)))
    d.line((0, hy, W, hy), fill=(*ICE_BLUE, int(alpha * 0.72)), width=2)
    for k in range(5):
        sy = hy + 26 + k * 34
        d.line((120 + k * 45, sy, W - 140 - k * 30, sy), fill=(*SILVER, int(alpha * (0.18 - k * 0.03))), width=1)

    # Tiny resilient sprout on frozen ground catching warm lantern rim light
    sprout_x = W * 0.54
    _draw_glow_circle(overlay, sprout_x, hy - 14, 34, ICE_BLUE, int(alpha * 0.30))
    _draw_tiny_sprout(d, sprout_x, hy, 1.35, t, 0.12, alpha)

    # Lone lantern silhouette standing calmly beside the tiny sprout
    _draw_traveler(overlay, d, W * 0.43, hy + 16, 1.30, t, wind_strength=0.75, warm_mix=0.18, alpha=alpha, facing=1)

    # Layered parallax snow
    _draw_snow(d, t, hy + 20, alpha)


def _draw_act3_4_subterranean_roots(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    """16.5-38.5s: Smooth vertical pan into subterranean cutaway + growing fractal golden roots + energy orbs + live pill."""
    if alpha <= 2:
        return

    # Smooth vertical camera pan down between 16.5s and 20.8s
    pan_p = ease_io(clamp((t - 16.5) / 4.3))
    hy = int(lerp(H * 0.68, H * 0.25, pan_p))

    # Above-ground cold winter strip
    ridge = [
        (0, hy), (150, hy - 34), (360, hy - 16), (560, hy - 44),
        (820, hy - 20), (1050, hy - 38), (W, hy - 18), (W, hy),
    ]
    d.polygon(ridge, fill=(13, 21, 36, int(alpha * 0.90)))
    d.line((0, hy, W, hy), fill=(*ICE_BLUE, int(alpha * 0.72)), width=2)

    # Tiny sprout & fading traveler at surface center for poetic scale contrast
    _draw_tiny_sprout(d, W * 0.50, hy, lerp(1.30, 0.95, pan_p), t, 0.20, alpha)
    trav_alpha = int(alpha * clamp(1.0 - pan_p * 0.65))
    _draw_traveler(overlay, d, W * 0.42, hy + 10, lerp(1.25, 0.85, pan_p), t, wind_strength=0.65, warm_mix=0.22, alpha=trav_alpha, facing=1)

    # Subterranean cutaway strata
    d.polygon([(0, hy), (W, hy), (W, H), (0, H)], fill=(12, 11, 16, int(alpha * 0.97)))
    strata_defs = [
        (0, 26, (28, 38, 54)),
        (26, 130, (22, 18, 22)),
        (130, 280, (16, 13, 17)),
        (280, H, (10, 8, 12)),
    ]
    for dy0, dy1, col in strata_defs:
        y0 = min(H, hy + dy0)
        y1 = min(H, hy + dy1)
        if y1 > y0:
            d.rectangle((0, y0, W, y1), fill=(*col, int(alpha * 0.95)))
    # Subtle geological strata lines
    for k in range(5):
        sy = hy + 68 + k * 88
        if sy < H - 10:
            d.line((40, sy, W - 40, sy), fill=(62, 50, 42, int(alpha * 0.25)), width=1)

    # Snow still falling calmly above the frozen crust
    _draw_snow(d, t, hy + 8, int(alpha * 0.85))

    # Root network growth across Act 3 (16.5-29.5s), full resonant web in Act 4 (29.5-38.5s)
    growth = ease_io(clamp((t - 17.2) / 11.4))
    resonant_p = clamp((t - 29.5) / 9.0)
    pulse_boost = 1.0 + 0.55 * resonant_p

    # Deep warm amber aura behind root network
    _draw_glow_circle(overlay, W * 0.50, hy + 210 * growth + 40, 260 * growth + 40, AMBER, int(alpha * (0.28 + 0.22 * resonant_p)))
    _draw_fractal_roots(
        overlay, d, MAIN_ROOTS, W * 0.50, hy + 2, 1.48, 1.16,
        growth, 6, t, alpha, pulse_strength=pulse_boost,
    )

    # Act 4 (29.5-38.5s): Golden energy orbs rising upward toward the surface center
    if t >= 29.2:
        orb_vis = clamp((t - 29.2) / 1.2)
        for ox, oy_span, spd, sz, ph in ENERGY_ORBS:
            prog = (t * 0.28 * spd + ph / 6.28) % 1.0
            # Funnel gently inward toward surface sprout at (W * 0.5, hy)
            x = W * 0.50 + ox * (1.0 - prog * 0.82) + math.sin(t * 2.2 + ph) * 12.0 * (1.0 - prog * 0.5)
            y = hy + oy_span * (1.0 - prog)
            if hy < y < H - 10:
                a_o = int(alpha * orb_vis * math.sin(prog * math.pi) * 0.92)
                if a_o > 8:
                    d.ellipse((x - sz * 1.8, y - sz * 1.8, x + sz * 1.8, y + sz * 1.8), fill=(*AMBER, int(a_o * 0.35)))
                    d.ellipse((x - sz, y - sz, x + sz, y + sz), fill=(255, 238, 178, a_o))

    # Live telemetry pill (bottom-right)
    if t >= 17.5:
        pill_a = int(alpha * clamp((t - 17.5) / 0.8))
        px0, py0, px1, py1 = 834, 606, 1228, 678
        d.rounded_rectangle((px0, py0, px1, py1), radius=16, fill=(12, 14, 22, int(pill_a * 0.88)), outline=(*GOLD, int(pill_a * 0.82)), width=2)
        lbl = "地下根系延展：0 m → 320 m"
        f_p = font("zh", 23)
        lw = d.textlength(lbl, font=f_p)
        d.text(((px0 + px1 - lw) * 0.5, py0 + 13), lbl, font=f_p, fill=(*GOLD, pill_a))
        # Animated progress track inside pill
        bx0, bx1, by_b = px0 + 26, px1 - 26, py1 - 16
        d.rounded_rectangle((bx0, by_b - 4, bx1, by_b + 4), radius=4, fill=(44, 48, 62, pill_a))
        fill_w = max(8.0, (bx1 - bx0) * growth)
        d.rounded_rectangle((bx0, by_b - 4, bx0 + fill_w, by_b + 4), radius=4, fill=(*GOLD, pill_a))


def _draw_luminous_sprout_dawn(
    overlay: Image.Image,
    d: ImageDraw.ImageDraw,
    bx: float,
    by: float,
    unfurl: float,
    t: float,
    alpha: int,
) -> None:
    """Luminous young tree/sprout rising and unfurling glowing golden leaves with warm halos."""
    if alpha <= 2:
        return
    h_stem = lerp(42.0, 185.0, ease_out(unfurl))
    sway = math.sin(t * 1.6) * 4.0

    # Radiant halo behind crown
    _draw_glow_circle(overlay, bx + sway, by - h_stem * 0.72, 135 * unfurl + 42, GOLD, int(alpha * (0.45 + 0.35 * unfurl)))

    # Graceful curved main stem
    stem_pts = []
    for i in range(14):
        u = i / 13.0
        sx = bx + math.sin(u * math.pi * 0.8) * 6.0 + sway * (u ** 1.4)
        sy = by - h_stem * u
        stem_pts.append((sx, sy))
    d.line(stem_pts, fill=(*GOLD, alpha), width=6)
    d.line(stem_pts, fill=(255, 240, 190, alpha), width=2)

    # Unfurling luminous golden leaves along upper stem
    leaves = [
        (0.45, -1, 44.0, 0.10),
        (0.58, 1, 50.0, 0.18),
        (0.72, -1, 56.0, 0.28),
        (0.84, 1, 52.0, 0.38),
        (0.96, -1, 42.0, 0.48),
        (1.00, 1, 46.0, 0.54),
    ]
    for frac, side, base_sz, delay in leaves:
        lf = ease_out(clamp((unfurl - delay) / 0.45))
        if lf <= 0.05:
            continue
        anchor_x = bx + math.sin(frac * math.pi * 0.8) * 6.0 + sway * (frac ** 1.4)
        anchor_y = by - h_stem * frac
        L = base_sz * lf
        tip_x = anchor_x + side * L * 1.15
        tip_y = anchor_y - L * 0.65 + math.sin(t * 2.1 + delay * 8.0) * 2.5
        leaf_poly = [
            (anchor_x, anchor_y),
            (anchor_x + side * L * 0.45, anchor_y - L * 0.58),
            (tip_x, tip_y),
            (anchor_x + side * L * 0.58, anchor_y - L * 0.05),
        ]
        _draw_glow_circle(overlay, (anchor_x + tip_x) * 0.5, (anchor_y + tip_y) * 0.5, 26 * lf, GOLD, int(alpha * 0.42 * lf))
        d.polygon(leaf_poly, fill=(*GOLD, int(alpha * 0.92)), outline=(255, 246, 210, alpha))


def _draw_act5_sunrise_thaw(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, warm_mix: float, alpha: int) -> None:
    """38.5-54.0s: Midnight->Golden Dawn sunrise thaw + luminous sprout rising and unfurling golden leaves + traveler."""
    if alpha <= 2:
        return
    p5 = clamp((t - 38.5) / 15.5)
    hy = int(H * 0.66)
    sun_x = W * 0.66
    sun_y = lerp(hy + 70, hy - 44, ease_out(warm_mix))

    # Rising golden sun disc + broad atmospheric dawn glow
    if warm_mix > 0.02:
        _draw_glow_circle(overlay, sun_x, sun_y, 320 * warm_mix + 65, (245, 166, 76), int(alpha * 0.78 * warm_mix))
        _draw_glow_circle(overlay, sun_x, sun_y, 145 * warm_mix + 32, (255, 226, 154), int(alpha * 0.90 * warm_mix))
        r_sun = 48 * warm_mix + 16
        d.ellipse((sun_x - r_sun, sun_y - r_sun, sun_x + r_sun, sun_y + r_sun), fill=(255, 240, 196, int(alpha * warm_mix)))

    # Soft distant mountains catching golden dawn rim light
    ridge = [
        (0, hy), (150, hy - 44), (340, hy - 20), (540, hy - 56),
        (780, hy - 22), (1020, hy - 50), (W, hy - 24), (W, hy),
    ]
    d.polygon(ridge, fill=(*lerp_rgb((13, 21, 36), (62, 38, 28), warm_mix), int(alpha * 0.90)))
    d.line(ridge[:-1], fill=(*GOLD, int(alpha * (0.25 + 0.55 * warm_mix))), width=2)

    # Thawed dark earth below horizon with subtle lingering golden root veins underneath
    earth_col = lerp_rgb((10, 14, 24), (24, 16, 14), warm_mix)
    d.polygon([(0, hy), (W, hy), (W, H), (0, H)], fill=(*earth_col, alpha))
    d.line((0, hy, W, hy), fill=(*GOLD, int(alpha * (0.45 + 0.52 * warm_mix))), width=2)

    # Subtle glowing underground root foundation beneath the luminous sprout
    _draw_glow_circle(overlay, W * 0.52, hy + 88, 165, AMBER, int(alpha * 0.34))
    _draw_fractal_roots(
        overlay, d, MAIN_ROOTS, W * 0.52, hy + 2, 1.10, 0.55,
        1.0, 5, t, int(alpha * 0.58), pulse_strength=0.6,
    )

    # Shimmering horizon reflections on thawed earth/dew
    for k in range(6):
        ly = hy + 16 + k * 24
        hw = lerp(240, 70, k / 5.0) * warm_mix
        d.line((sun_x - hw, ly, sun_x + hw, ly), fill=(*GOLD, int(alpha * warm_mix * (0.42 - k * 0.05))), width=2)

    # Luminous sprout rising & unfurling golden leaves
    unfurl = clamp((t - 38.5) / 6.2)
    _draw_luminous_sprout_dawn(overlay, d, W * 0.52, hy + 2, unfurl, t, alpha)

    # Lone lantern traveler standing calmly in golden dawn backlight
    _draw_traveler(overlay, d, W * 0.34, hy + 18, 1.24, t, wind_strength=lerp(0.6, 0.3, warm_mix), warm_mix=warm_mix, alpha=alpha, facing=1)

    # Floating gold particles rising in warm dawn sky
    for mx, my, sz, spd, ph in DAWN_MOTES:
        x = (mx + math.sin(t * 0.75 + ph) * 22.0) % W
        y = (my - t * spd) % (H - 40)
        a_m = int(alpha * (0.28 + 0.62 * warm_mix) * (0.45 + 0.55 * math.sin(t * 2.4 + ph)))
        if a_m > 6:
            d.ellipse((x - sz, y - sz, x + sz, y + sz), fill=(*GOLD, a_m))


def render_frame(idx: int, with_captions: bool = True) -> Image.Image:
    t = idx / float(FPS)
    warm_mix = ease_io(clamp((t - 38.5) / 4.2))

    bg_arr = BG_NIGHT * (1.0 - warm_mix) + BG_DAWN * warm_mix
    img = Image.fromarray(np.clip(bg_arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay, "RGBA")

    # Starfield fades gently during golden sunrise
    star_vis = clamp(1.0 - warm_mix * 0.82)
    for sx, sy, sr, ph, br in STARS:
        tw = 0.55 + 0.45 * math.sin(t * 2.0 + ph)
        a = int(215 * br * tw * star_vis)
        if a > 8:
            col = GOLD if ph > 4.6 else WHITE
            d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*col, a))

    if t < 5.2:
        _draw_act1_split_hook(overlay, d, t)
    elif t < 16.5:
        a = int(255 * min(clamp((t - 5.2) / 0.45), clamp((16.5 - t) / 0.45)))
        _draw_act2_winter_surface(overlay, d, t, a)
    elif t < 38.5:
        a = int(255 * min(clamp((t - 16.5) / 0.45), clamp((38.5 - t) / 0.50)))
        _draw_act3_4_subterranean_roots(overlay, d, t, a)
    else:
        a = int(255 * clamp((t - 38.5) / 0.55))
        _draw_act5_sunrise_thaw(overlay, d, t, warm_mix, a)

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
        badge_text="自我成长",
        title_16x9=("别急着否定自己", "你只是还在扎根"),
        title_3x4=("别急着否定自己", "你只是还在扎根"),
        bottom_pill="看不见的地下 · 正在悄悄积蓄力量",
    )
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover_3x4.png")
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover.png")

    print(f"Rendered silent video: {out_silent} ({out_silent.stat().st_size / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
