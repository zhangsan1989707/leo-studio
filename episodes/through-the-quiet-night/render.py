#!/opt/homebrew/bin/python3.13
"""
Standalone Cinematic Essay Renderer (Extended 76s Silent Version for Douyin Native BGM):
「真正能走远的感情，从来不是从不吵架」(through-the-quiet-night)

Style: 暗夜暖金·纯情感双人剪影长篇视觉散文 (1280x720, 30fps, 76.0s, Silent / Zero Audio Track)
5-Act Emotional Arc:
- Act 1 (0.0-6.5s): Left-vs-Right instant contrast hook (冷战消耗 vs 先递台阶)
- Act 2 (6.5-21.5s): Rainy midnight balcony, two silhouettes back-to-back in silence
- Act 3 (21.5-37.5s): Misty midnight street with two distant lamps, walking apart & hesitating
- Act 4 (37.5-55.5s): Rain slows into fireflies, one turns back with warm lantern to meet in the middle
- Act 5 (55.5-76.0s): Midnight -> Golden Sunrise over tranquil lake, standing side-by-side in gold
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
    W,
    WHITE,
    build_seamless_covers,
    clamp,
    draw_pure_zh_captions,
    draw_split_hook_chrome,
    ease_io,
    ease_out,
    lerp,
    lerp_rgb,
)

SLUG = "through-the-quiet-night"
DURATION = 76.0
EP_DIR = ROOT / "episodes" / SLUG
OUT_DIR = ROOT / "out" / SLUG

ROSE_GOLD = (244, 178, 146)
COOL_BLUE = (132, 178, 226)

_RNG = np.random.default_rng(20261214)
STARS = [
    (
        float(_RNG.uniform(18, W - 18)),
        float(_RNG.uniform(18, H * 0.60)),
        float(_RNG.uniform(1.0, 2.4)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.4, 1.0)),
    )
    for _ in range(110)
]

RAINDROPS = [
    (
        float(_RNG.uniform(0, W + 160)),
        float(_RNG.uniform(0, H)),
        float(_RNG.uniform(20, 44)),
        float(_RNG.uniform(420, 680)),
    )
    for _ in range(78)
]

FIREFLIES = [
    (
        float(_RNG.uniform(70, W - 70)),
        float(_RNG.uniform(H * 0.36, H * 0.72)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.6, 1.4)),
    )
    for _ in range(34)
]

CITY_TOWERS = [
    (x, int(_RNG.uniform(35, 115)), int(_RNG.uniform(28, 62)))
    for x in range(10, W, 68)
]

CAPTIONS = [
    (0.15, 6.3, "真正能走远的感情，从来不是从不吵架", ["从不吵架"], "而是吵完之后，依然有人愿意先转过身"),
    (6.7, 13.8, "每段感情，都会走到一个很安静的阶段", ["很安静的阶段"], "热恋的滤镜褪去，连争吵都开始觉得疲惫"),
    (14.1, 21.3, "明明心里还惦记着，嘴上却一句软话都不肯说", ["一句软话都不肯说"], "最怕的不是大吵一架，而是两个人都学会了沉默"),
    (21.7, 29.3, "有多少本来能走一辈子的人，都散在了这里", ["都散在了这里"], "不是不爱了，只是谁都不肯先迈出那一步"),
    (29.6, 37.3, "其实低头从来不丢人，骄傲才最容易让人错过", ["低头从来不丢人"], "赢了道理，却输掉了最想留在身边的人"),
    (37.7, 46.2, "所谓偏爱，就是明知道自己也有委屈", ["所谓偏爱"], "却还是在转身的瞬间，先心疼了你的眼泪"),
    (46.5, 55.2, "成熟的爱，不是永远没有裂痕", ["成熟的爱"], "而是每次快要散场时，总有人把灯重新点亮"),
    (55.6, 62.3, "熬过了最沉默的那段黑夜，天就会慢慢亮起来", ["熬过了最沉默"], "原来真正的契合，都是在一次次和解里长出来的"),
    (62.6, 69.3, "这世上没有天生完美的两个人", ["没有天生完美"], "只有吵完之后，依然选择紧握双手的人"),
    (69.6, 75.8, "如果此刻你们正闹别扭，别等天亮了", ["别等天亮了"], "先给对方发一句：我还是想和你走下去"),
]


def _draw_glow(overlay: Image.Image, cx: float, cy: float, radius: float, color: tuple[int, int, int], alpha: int) -> None:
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


def _draw_rain(d: ImageDraw.ImageDraw, t: float, intensity: float, alpha: int) -> None:
    if intensity <= 0.02 or alpha <= 2:
        return
    a = int(alpha * 0.36 * intensity)
    for rx, ry, rlen, spd in RAINDROPS:
        y = (ry + t * spd) % (H + 80) - 40
        x = (rx - t * spd * 0.16) % (W + 160) - 80
        d.line((x, y, x - rlen * 0.16, y + rlen), fill=(158, 188, 224, a), width=1)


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
    hold_lantern: bool = False,
) -> None:
    if alpha <= 2:
        return
    s = scale * (1.0 if variant == "male" else 0.91)
    body = lerp_rgb((11, 15, 25), (22, 15, 14), warm_mix)
    f = float(facing)

    # Ground shadow & reflection
    d.ellipse((foot_x - 24 * s, foot_y - 4 * s, foot_x + 24 * s, foot_y + 6 * s), fill=(4, 6, 12, int(alpha * 0.65)))
    if aura_strength > 0.05:
        _draw_glow(overlay, foot_x, foot_y - 46 * s, 44 * s, rim_col, int(alpha * 0.36 * aura_strength))
        _draw_glow(overlay, foot_x, foot_y + 3 * s, 26 * s, rim_col, int(alpha * 0.28 * aura_strength))

    stride = math.sin(walk_phase) * 8.5 * s
    bob = abs(math.cos(walk_phase)) * 2.0 * s if abs(walk_phase) > 1e-4 else 0.0
    by = foot_y - bob

    # Legs
    d.line((foot_x - 3 * s, by - 32 * s, foot_x - 3 * s - stride, foot_y), fill=(*body, alpha), width=max(2, int(5.5 * s)))
    d.line((foot_x + 3 * s, by - 32 * s, foot_x + 3 * s + stride, foot_y), fill=(*body, alpha), width=max(2, int(5.5 * s)))

    if variant == "male":
        hem_sway = math.sin(t * 3.2) * 2.2 * wind * s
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
                (foot_x + 12 * s * f, by - 19 * s),
            ],
            fill=(*rim_col, int(alpha * 0.92)),
            width=max(2, int(2.6 * s)),
        )
        hx, hy, hr = foot_x + 1.5 * s * f, by - 84 * s, 10.5 * s
        d.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=(*body, alpha))
        a0, a1 = (-65, 65) if facing > 0 else (115, 245)
        d.arc((hx - hr, hy - hr, hx + hr, hy + hr), start=a0, end=a1, fill=(*rim_col, int(alpha * 0.92)), width=max(2, int(2.2 * s)))
    else:
        flutter = math.sin(t * 4.0 + 0.8) * 4.2 * wind * s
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

    if hold_lantern:
        hand_x = foot_x + 19 * s * f
        hand_y = by - 47 * s
        d.line((foot_x + 8 * s * f, by - 58 * s, hand_x, hand_y), fill=(*body, alpha), width=max(2, int(3.8 * s)))
        lx, ly = hand_x, hand_y + 10 * s
        d.line((hand_x, hand_y, lx, ly - 4 * s), fill=(*GOLD, int(alpha * 0.85)), width=max(1, int(1.5 * s)))
        _draw_glow(overlay, lx, ly, 32 * s, GOLD, int(alpha * 0.85))
        d.rounded_rectangle((lx - 3.5 * s, ly - 5 * s, lx + 3.5 * s, ly + 5 * s), radius=max(1, int(2 * s)), fill=(255, 234, 174, alpha), outline=(*GOLD, alpha))


def _draw_act1_split_hook(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float) -> None:
    draw_split_hook_chrome(
        d,
        left_pill="冷战消耗",
        left_val="越沉默越远 · 等成陌路",
        left_sub="都在等对方先低头，熬凉了彼此的心",
        right_pill="先递台阶",
        right_badge="长久密码",
        right_val="有人先转身 · 重新点亮",
        right_sub="不是谁输了，只是舍不得弄丢你",
    )
    prog = clamp((t - 0.35) / 5.4)
    p = ease_io(prog)
    gy = 472

    # Left panel: two silhouettes turning backs & drifting apart
    d.line((112, gy, 580, gy), fill=(82, 98, 122, 175), width=2)
    lx1 = lerp(295, 195, p)
    lx2 = lerp(395, 495, p)
    _draw_person(overlay, d, lx1, gy, 1.05, -1, "female", t, t * 2.8 if p < 0.92 else 0.0, COOL_BLUE, 0.25, 0.0, 230, wind=0.5)
    _draw_person(overlay, d, lx2, gy, 1.05, +1, "male", t, t * 2.8 if p < 0.92 else 0.0, SILVER, 0.22, 0.0, 230, wind=0.4)
    for gx in range(int(lx1 + 26), int(lx2 - 26), 18):
        d.line((gx, gy - 48, gx + 8, gy - 48), fill=(*CORAL, 140), width=2)

    # Right panel: one turns back with warm lantern & crosses the gap
    d.line((700, gy, 1168, gy), fill=(*GOLD, 210), width=2)
    rx1 = lerp(815, 902, ease_io(clamp((p - 0.35) / 0.65)))
    rx2 = lerp(1070, 962, p)
    meet_glow = ease_out(clamp((p - 0.45) / 0.55))
    if meet_glow > 0.02:
        _draw_glow(overlay, 932, gy - 54, 96 * meet_glow + 16, GOLD, int(200 * meet_glow))
    _draw_person(overlay, d, rx1, gy, 1.08, +1, "female", t, t * 2.6 if (0.35 < p < 0.94) else 0.0, ROSE_GOLD, 0.55 + 0.4 * meet_glow, 0.45 * meet_glow, 255, wind=0.3)
    _draw_person(overlay, d, rx2, gy, 1.08, -1, "male", t, t * 3.2 if p < 0.94 else 0.0, GOLD, 0.70 + 0.3 * meet_glow, 0.45 * meet_glow, 255, wind=0.3, hold_lantern=True)


def _draw_act2_rainy_balcony(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    """Act 2 (6.5-21.5s): Rainy midnight city skyline balcony, two silhouettes back-to-back in silence."""
    if alpha <= 2:
        return
    hy = int(H * 0.68)

    # Distant dim midnight city skyline silhouettes
    for tx, th, tw in CITY_TOWERS:
        d.rectangle((tx, hy - th, tx + tw, hy), fill=(10, 17, 30, int(alpha * 0.85)))
        # Sparse warm distant apartment lights
        for wy in range(hy - th + 12, hy - 14, 18):
            if (tx + wy) % 3 == 0:
                d.rectangle((tx + 8, wy, tx + 13, wy + 6), fill=(*GOLD, int(alpha * 0.25)))

    # Wet terrace floor & railing
    d.polygon([(0, hy), (W, hy), (W, H), (0, H)], fill=(8, 12, 22, int(alpha * 0.96)))
    d.line((0, hy - 34, W, hy - 34), fill=(48, 64, 88, int(alpha * 0.80)), width=3)
    for rx in range(24, W, 72):
        d.line((rx, hy - 34, rx, hy), fill=(32, 44, 64, int(alpha * 0.72)), width=2)
    d.line((0, hy, W, hy), fill=(*COOL_BLUE, int(alpha * 0.45)), width=2)

    # Slanted midnight rain + puddle ripples
    _draw_rain(d, t, 1.0, alpha)
    for k in range(5):
        pr_x = 180 + k * 230
        pr_y = hy + 65 + (k % 2) * 45
        phase = (t * 0.9 + k * 0.37) % 1.0
        rr = lerp(4, 34, phase)
        ra = int(alpha * 0.35 * (1.0 - phase))
        d.ellipse((pr_x - rr, pr_y - rr * 0.28, pr_x + rr, pr_y + rr * 0.28), outline=(*COOL_BLUE, ra), width=2)

    # Two silhouettes standing back-to-back in quiet tension, slowly drifting slightly farther apart
    p2 = clamp((t - 6.5) / 15.0)
    sep = lerp(38, 125, ease_io(p2))
    foot_y = hy + 34
    _draw_person(overlay, d, W * 0.5 - sep, foot_y, 1.46, -1, "female", t, 0.0, COOL_BLUE, 0.38, 0.0, alpha, wind=0.75)
    _draw_person(overlay, d, W * 0.5 + sep, foot_y, 1.46, +1, "male", t, 0.0, SILVER, 0.35, 0.0, alpha, wind=0.55)


def _draw_act3_4_street_reunion(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    """Act 3 (21.5-37.5s) parting & hesitation -> Act 4 (37.5-55.5s) turning back with warm lantern."""
    if alpha <= 2:
        return
    hy = int(H * 0.68)

    # Wet night promenade
    d.polygon([(0, hy), (W, hy), (W, H), (0, H)], fill=(8, 13, 23, int(alpha * 0.95)))
    d.line((0, hy, W, hy), fill=(*lerp_rgb(COOL_BLUE, GOLD, clamp((t - 37.5) / 14.0)), int(alpha * 0.58)), width=2)

    # Two distant warm streetlamps + center lamp that warms up during Act 4
    reunion_p = clamp((t - 37.5) / 18.0)
    for idx_l, lx in enumerate((270, 640, 1010)):
        d.line((lx, hy - 205, lx, hy), fill=(28, 38, 56, alpha), width=4)
        d.arc((lx - 20, hy - 218, lx + 20, hy - 190), start=180, end=360, fill=(44, 56, 76, alpha), width=3)
        lamp_bright = 0.55 if idx_l != 1 else lerp(0.22, 0.85, ease_out(reunion_p))
        _draw_glow(overlay, lx, hy - 200, 76, GOLD, int(alpha * lamp_bright))
        d.ellipse((lx - 7, hy - 206, lx + 7, hy - 194), fill=(255, 232, 174, int(alpha * (0.45 + 0.55 * lamp_bright))))
        for k in range(6):
            ry = hy + 18 + k * 24
            rw = lerp(42, 12, k / 5.0) + math.sin(t * 2.0 + k + lx) * 5.0
            d.line((lx - rw, ry, lx + rw, ry), fill=(*GOLD, int(alpha * lamp_bright * (0.45 - k * 0.06))), width=2)

    # Rain gradually fades out in Act 4 and gives way to warm floating fireflies
    rain_int = clamp(1.0 - reunion_p * 1.4)
    _draw_rain(d, t, rain_int, alpha)
    if reunion_p > 0.1:
        ff_vis = clamp((reunion_p - 0.1) / 0.45)
        for fx, fy, ph, spd in FIREFLIES:
            x = (fx + math.sin(t * 0.7 * spd + ph) * 24.0) % W
            y = fy + math.cos(t * 0.8 * spd + ph) * 16.0
            a_f = int(alpha * ff_vis * (0.3 + 0.55 * (0.5 + 0.5 * math.sin(t * 2.4 + ph))))
            d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(*GOLD, a_f))

    foot_y = hy + 28
    if t < 37.5:
        # Act 3: Slowly walking to opposite lamps, then pausing in hesitation
        p3 = clamp((t - 21.5) / 16.0)
        move3 = ease_out(clamp(p3 / 0.62))
        fx = lerp(520, 315, move3)
        mx = lerp(760, 965, move3)
        walk3 = t * 2.8 if p3 < 0.62 else 0.0
        _draw_person(overlay, d, fx, foot_y, 1.40, -1, "female", t, walk3, COOL_BLUE, 0.35, 0.0, alpha, wind=0.6)
        _draw_person(overlay, d, mx, foot_y, 1.40, +1, "male", t, walk3, SILVER, 0.32, 0.0, alpha, wind=0.5)
    else:
        # Act 4: He turns around with warm lantern first (0..0.35), walks across; she turns & meets him at center!
        m_move = ease_io(clamp((reunion_p - 0.08) / 0.78))
        f_turn = reunion_p > 0.34
        f_move = ease_io(clamp((reunion_p - 0.38) / 0.50))
        mx = lerp(965, 672, m_move)
        fx = lerp(315, 608, f_move)
        walk_m = t * 3.1 if (0.08 < reunion_p < 0.88) else 0.0
        walk_f = t * 3.0 if (0.38 < reunion_p < 0.90) else 0.0
        closeness = ease_out(clamp((reunion_p - 0.25) / 0.68))

        if closeness > 0.12:
            _draw_glow(overlay, (fx + mx) * 0.5, foot_y - 65, 145 * closeness + 24, GOLD, int(alpha * 0.68 * closeness))

        _draw_person(overlay, d, fx, foot_y, 1.42, +1 if f_turn else -1, "female", t, walk_f, lerp_rgb(COOL_BLUE, ROSE_GOLD, closeness), 0.45 + 0.50 * closeness, 0.35 * closeness, alpha, wind=0.35)
        _draw_person(overlay, d, mx, foot_y, 1.42, -1, "male", t, walk_m, GOLD, 0.70 + 0.30 * closeness, 0.40 * closeness, alpha, wind=0.35, hold_lantern=True)


def _draw_act5_golden_lake_sunrise(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, warm_mix: float, alpha: int) -> None:
    """Act 5 (55.5-76.0s): Extended golden sunrise over tranquil lake, two silhouettes side-by-side on pier."""
    if alpha <= 2:
        return
    hy = int(H * 0.64)
    p5 = clamp((t - 55.5) / 20.5)
    sun_x = W * 0.58
    sun_y = lerp(hy + 78, hy - 42, ease_out(warm_mix))

    # Rising golden sun + broad warm atmospheric glow
    if warm_mix > 0.02:
        _draw_glow(overlay, sun_x, sun_y, 330 * warm_mix + 70, (245, 166, 78), int(alpha * 0.80 * warm_mix))
        _draw_glow(overlay, sun_x, sun_y, 145 * warm_mix + 32, (255, 226, 158), int(alpha * 0.90 * warm_mix))
        r_sun = 50 * warm_mix + 16
        d.ellipse((sun_x - r_sun, sun_y - r_sun, sun_x + r_sun, sun_y + r_sun), fill=(255, 240, 196, int(alpha * warm_mix)))

    # Distant soft mountain silhouette on far shore
    mtns = [(0, hy), (180, hy - 36), (370, hy - 14), (560, hy - 44), (820, hy - 18), (1050, hy - 48), (W, hy - 20), (W, hy)]
    d.polygon(mtns, fill=(*lerp_rgb((12, 18, 32), (62, 38, 28), warm_mix), int(alpha * 0.88)))

    # Calm golden lake
    lake_col = lerp_rgb((8, 14, 26), (52, 32, 22), warm_mix)
    d.polygon([(0, hy), (W, hy), (W, H), (0, H)], fill=(*lake_col, alpha))
    d.line((0, hy, W, hy), fill=(*GOLD, int(alpha * (0.40 + 0.58 * warm_mix))), width=2)

    # Shimmering golden water reflections
    for k in range(11):
        ly = hy + 14 + k * 21
        half_w = lerp(310, 52, k / 10.0) * (0.32 + 0.68 * warm_mix)
        drift = math.sin(t * 1.6 + k * 0.85) * 14.0
        a_l = int(alpha * (0.20 + 0.58 * warm_mix) * (1.0 - k * 0.068))
        d.line((sun_x - half_w + drift, ly, sun_x + half_w + drift, ly), fill=(*GOLD, a_l), width=2)

    # Gentle warm floating light specks
    for fx, fy, ph, spd in FIREFLIES:
        x = (fx + math.sin(t * 0.55 * spd + ph) * 20.0) % W
        y = (fy - t * 12.0 * spd) % (hy + 10)
        a_f = int(alpha * (0.28 + 0.52 * warm_mix) * (0.5 + 0.5 * math.sin(t * 2.2 + ph)))
        d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(*GOLD, a_f))

    # Foreground dark lakeside pier / hill
    pier = [(0, H), (0, hy + 84), (260, hy + 68), (540, hy + 68), (760, hy + 104), (1020, H)]
    d.polygon(pier, fill=(*lerp_rgb((7, 11, 20), (19, 13, 12), warm_mix), alpha))
    d.line([(0, hy + 84), (260, hy + 68), (540, hy + 68), (760, hy + 104)], fill=(*GOLD, int(alpha * (0.35 + 0.62 * warm_mix))), width=2)

    # Both silhouettes walk slowly together to the edge of the pier, then stand close watching the sunrise
    walk_p = clamp(p5 / 0.34)
    base_x = lerp(235, 420, ease_out(walk_p))
    base_y = lerp(hy + 74, hy + 70, ease_out(walk_p))
    walk_c = t * 2.6 if walk_p < 0.97 else 0.0

    _draw_glow(overlay, base_x + 24, base_y - 68, 130 * (0.45 + 0.55 * warm_mix), GOLD, int(alpha * (0.38 + 0.48 * warm_mix)))
    _draw_person(overlay, d, base_x, base_y, 1.40, +1, "female", t, walk_c, lerp_rgb(ROSE_GOLD, GOLD, warm_mix), 0.85, warm_mix, alpha, wind=0.4)
    _draw_person(overlay, d, base_x + 46, base_y + 2, 1.42, +1, "male", t, walk_c + 0.25, GOLD, 0.85, warm_mix, alpha, wind=0.32, hold_lantern=True)


def render_frame(idx: int, with_captions: bool = True) -> Image.Image:
    t = idx / float(FPS)
    warm_mix = ease_io(clamp((t - 55.2) / 5.2))

    bg_arr = BG_NIGHT * (1.0 - warm_mix) + BG_DAWN * warm_mix
    img = Image.fromarray(np.clip(bg_arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay, "RGBA")

    star_vis = clamp(1.0 - warm_mix * 0.82)
    for sx, sy, sr, ph, br in STARS:
        tw = 0.55 + 0.45 * math.sin(t * 2.0 + ph)
        a = int(215 * br * tw * star_vis)
        if a > 8:
            col = GOLD if ph > 4.5 else WHITE
            d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*col, a))

    if t < 6.5:
        _draw_act1_split_hook(overlay, d, t)
    elif t < 21.5:
        a = int(255 * min(clamp((t - 6.5) / 0.5), clamp((21.5 - t) / 0.5)))
        _draw_act2_rainy_balcony(overlay, d, t, a)
    elif t < 55.5:
        a = int(255 * min(clamp((t - 21.5) / 0.5), clamp((55.5 - t) / 0.55)))
        _draw_act3_4_street_reunion(overlay, d, t, a)
    else:
        a = int(255 * clamp((t - 55.5) / 0.6))
        _draw_act5_golden_lake_sunrise(overlay, d, t, warm_mix, a)

    if with_captions:
        draw_pure_zh_captions(d, CAPTIONS, t, warm_mix)

    img.alpha_composite(overlay)
    rgb = img.convert("RGB")
    fade = min(clamp(t / 0.5), clamp((DURATION - t) / 0.9))
    if fade < 0.999:
        arr = (np.asarray(rgb, dtype=np.float32) * fade).astype(np.uint8)
        return Image.fromarray(arr, "RGB")
    return rgb


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_mp4 = OUT_DIR / f"{SLUG}.mp4"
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

    clean_hero = render_frame(int(66.0 * FPS), False)
    build_seamless_covers(
        clean_hero,
        OUT_DIR,
        badge_text="深夜治愈",
        title_16x9=("真正能走远的感情", "从来不是从不吵架"),
        title_3x4=("真正能走远", "都愿意先转身"),
        bottom_pill="熬过沉默的黑夜 · 一起等到天亮",
    )
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover_3x4.png")
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover.png")

    tags = ["情感共鸣", "恋爱观", "双向奔赴", "深夜治愈", "感情长久"]
    tag_line = "".join(f"#{t} " for t in tags)
    pub_txt = (
        "========================================\n"
        "抖音发布文案（76秒加长版·纯情感双人剪影无声版，抖音内自选配乐）\n"
        "========================================\n\n"
        "【抖音标题】\n"
        "真正能走远的感情，从来不是从不吵架，而是吵完依然有人先转身\n\n"
        "【正文 + 标签】（可直接复制）\n"
        "最怕的不是大吵一架，而是两个人都学会了沉默。这世上没有天生完美的两个人，只有每次快要散场时，依然愿意把灯重新点亮的人。\n\n"
        f"{tag_line}\n\n"
        "【推荐配乐方向】（在抖音发布页直接搜）\n"
        "1分15秒以上抒情钢琴/治愈系人声/慢燃氛围后摇（前 55 秒安静克制，55.5 秒日出转暖推高潮）\n\n"
        "【置顶首评】\n"
        "吵架冷战的时候，你是那个先低头给台阶的人，还是总在等对方先开口的人？评论区聊聊。\n\n"
        "【封面文件】\n"
        "抖音 3:4 竖版封面：cover_3x4.png（1080×1440）\n"
        "16:9 横屏封面：cover_16x9.png（1280×720）\n"
    )
    (OUT_DIR / "douyin_publish_info.txt").write_text(pub_txt, encoding="utf-8")
    print(f"Rendered 76s silent Douyin romance essay: {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
