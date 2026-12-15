#!/opt/homebrew/bin/python3.13
"""
Standalone Cinematic Essay Renderer (Silent Version for Douyin Native BGM):
「好的感情，从来不是谁追着谁跑」(two-lights-same-pace)

Style: 暗夜暖金·纯情感双人剪影视觉散文 (1280x720, 30fps, 48.0s, Silent / Zero Audio Track)
Features:
- Pure emotional / relationship resonance (Zero popular-science content)
- 0-5.5s Left-vs-Right instant contrast hook (单向奔赴 vs 双向靠近)
- Two native matte-obsidian silhouettes (male coat + female flowing hair/scarf) with warm/cool rim lighting, walking, pausing, turning back, and standing side-by-side at sunrise
- 36.5s Midnight -> Golden Sunrise breakthrough over calm golden sea
- Outputs silent MP4 + Douyin 3:4 & 16:9 covers + Douyin publish info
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

SLUG = "two-lights-same-pace"
DURATION = 48.0
EP_DIR = ROOT / "episodes" / SLUG
OUT_DIR = ROOT / "out" / SLUG

ROSE_GOLD = (244, 178, 146)
COOL_BLUE = (130, 176, 224)

_RNG = np.random.default_rng(20261213)
STARS = [
    (
        float(_RNG.uniform(18, W - 18)),
        float(_RNG.uniform(18, H * 0.60)),
        float(_RNG.uniform(1.0, 2.4)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.4, 1.0)),
    )
    for _ in range(105)
]

FIREFLIES = [
    (
        float(_RNG.uniform(80, W - 80)),
        float(_RNG.uniform(H * 0.42, H * 0.72)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.6, 1.5)),
    )
    for _ in range(28)
]

CAPTIONS = [
    (0.15, 5.4, "好的感情，从来不是谁追着谁跑", ["谁追着谁跑"], "一个人拼命追赶，终究会先耗尽满腔热忱"),
    (5.6, 11.4, "人最容易犯的错，是把委屈当成深情", ["把委屈当成深情"], "以为只要跑得够快，就能追上不肯回头的人"),
    (11.6, 17.4, "可真正爱你的人，舍不得让你一个人赶路", ["真正爱你的人"], "他会放慢脚步，回头看你有没有跟上来"),
    (17.6, 23.6, "感情里最动人的瞬间，不是海誓山盟", ["最动人的瞬间"], "而是你刚停下来喘口气，他恰好也转过了身"),
    (23.8, 29.8, "不用刻意讨好，也不用小心翼翼猜心思", ["不用刻意讨好"], "你在前面等一等，我往前面走一走"),
    (30.0, 36.3, "原来最舒服的关系，是各自发着光", ["各自发着光"], "却又心照不宣地，朝同一个方向走"),
    (36.6, 42.4, "山海可以很远，只要身边的人步调一致", ["步调一致"], "再长的黑夜，也能一起走到天亮"),
    (42.6, 47.8, "愿你遇到的那个人，不用你拼命追赶", ["不用你拼命追赶"], "一抬头，他刚好也向你走来"),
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


def _draw_person(
    overlay: Image.Image,
    d: ImageDraw.ImageDraw,
    foot_x: float,
    foot_y: float,
    scale: float,
    facing: int,  # +1 right, -1 left
    variant: str,  # "male" or "female"
    t: float,
    walk_phase: float,
    rim_col: tuple[int, int, int],
    aura_strength: float,
    warm_mix: float,
    alpha: int = 255,
    wind: float = 0.4,
) -> None:
    """Draw a graceful matte-obsidian human silhouette with rim light, ground reflection & subtle motion."""
    if alpha <= 2:
        return
    s = scale * (1.0 if variant == "male" else 0.91)
    body = lerp_rgb((11, 15, 25), (22, 15, 14), warm_mix)
    f = float(facing)

    # Soft ground reflection & shadow
    d.ellipse((foot_x - 24 * s, foot_y - 4 * s, foot_x + 24 * s, foot_y + 6 * s), fill=(4, 6, 12, int(alpha * 0.65)))
    if aura_strength > 0.05:
        _draw_glow(overlay, foot_x, foot_y - 46 * s, 44 * s, rim_col, int(alpha * 0.38 * aura_strength))
        _draw_glow(overlay, foot_x, foot_y + 3 * s, 26 * s, rim_col, int(alpha * 0.30 * aura_strength))

    stride = math.sin(walk_phase) * 8.5 * s
    bob = abs(math.cos(walk_phase)) * 2.2 * s if abs(walk_phase) > 1e-4 else 0.0
    by = foot_y - bob

    # Legs
    d.line((foot_x - 3 * s, by - 32 * s, foot_x - 3 * s - stride, foot_y), fill=(*body, alpha), width=max(2, int(5.5 * s)))
    d.line((foot_x + 3 * s, by - 32 * s, foot_x + 3 * s + stride, foot_y), fill=(*body, alpha), width=max(2, int(5.5 * s)))

    if variant == "male":
        # Tailored long trench coat silhouette
        hem_sway = math.sin(t * 3.4) * 2.5 * wind * s
        coat = [
            (foot_x - 11 * s, by - 72 * s),
            (foot_x + 11 * s, by - 72 * s),
            (foot_x + 13 * s, by - 45 * s),
            (foot_x + 13 * s - hem_sway, by - 18 * s),
            (foot_x - 13 * s - hem_sway, by - 18 * s),
            (foot_x - 13 * s, by - 45 * s),
        ]
        d.polygon(coat, fill=(*body, alpha))
        # Rim light on facing side
        d.line(
            [
                (foot_x + 10 * s * f, by - 72 * s),
                (foot_x + 13 * s * f, by - 45 * s),
                (foot_x + 11 * s * f, by - 19 * s),
            ],
            fill=(*rim_col, int(alpha * 0.92)),
            width=max(2, int(2.6 * s)),
        )
        # Head
        hx, hy, hr = foot_x + 1.5 * s * f, by - 84 * s, 10.5 * s
        d.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=(*body, alpha))
        a0, a1 = (-65, 65) if facing > 0 else (115, 245)
        d.arc((hx - hr, hy - hr, hx + hr, hy + hr), start=a0, end=a1, fill=(*rim_col, int(alpha * 0.92)), width=max(2, int(2.2 * s)))
    else:
        # Graceful flared coat + gently flowing scarf/hair
        flutter = math.sin(t * 4.2 + 0.8) * 4.5 * wind * s
        coat = [
            (foot_x - 9 * s, by - 70 * s),
            (foot_x + 9 * s, by - 70 * s),
            (foot_x + 13 * s, by - 42 * s),
            (foot_x + 17 * s - flutter * 0.4, by - 17 * s),
            (foot_x - 17 * s - flutter * 0.4, by - 17 * s),
            (foot_x - 12 * s, by - 42 * s),
        ]
        d.polygon(coat, fill=(*body, alpha))
        # Subtle warm scarf trailing slightly behind
        scarf = [
            (foot_x - 4 * s * f, by - 69 * s),
            (foot_x - 16 * s * f, by - 62 * s + flutter * 0.4),
            (foot_x - 24 * s * f, by - 52 * s + flutter),
            (foot_x - 18 * s * f, by - 49 * s + flutter),
            (foot_x - 8 * s * f, by - 61 * s),
        ]
        d.polygon(scarf, fill=(*lerp_rgb(body, rim_col, 0.32), alpha))
        d.line(
            [
                (foot_x + 8 * s * f, by - 70 * s),
                (foot_x + 12 * s * f, by - 42 * s),
                (foot_x + 16 * s * f, by - 18 * s),
            ],
            fill=(*rim_col, int(alpha * 0.92)),
            width=max(2, int(2.6 * s)),
        )
        # Head + soft hair flow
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
        left_pill="单向奔赴",
        left_val="越追越累 · 终会失散",
        left_sub="一个人踮脚奔跑，迟早会先耗尽热忱",
        right_pill="双向靠近",
        right_badge="刚刚好",
        right_val="步调同频 · 彼此照亮",
        right_sub="你迈出一步，对方也刚好迎上来",
    )
    prog = clamp((t - 0.3) / 4.4)
    p = ease_io(prog)
    gy = 472

    # Left panel: ground line + one chasing while other drifts away
    d.line((112, gy, 580, gy), fill=(82, 98, 122, 175), width=2)
    chaser_x = lerp(175, 315, p)
    away_x = lerp(355, 520, p)
    _draw_person(overlay, d, chaser_x, gy, 1.05, +1, "female", t, t * 5.2, CORAL, 0.55 * (1.0 - 0.5 * p), 0.0, 240, wind=0.9)
    _draw_person(overlay, d, away_x, gy, 1.05, +1, "male", t, t * 4.5, SILVER, 0.2, 0.0, 210, wind=0.4)
    # Dashed widening gap line
    gap_y = gy - 48
    for gx in range(int(chaser_x + 28), int(away_x - 24), 16):
        d.line((gx, gap_y, gx + 7, gap_y), fill=(*CORAL, 145), width=2)

    # Right panel: ground line + two silhouettes walking steadily toward each other & meeting in gold glow
    d.line((700, gy, 1168, gy), fill=(*GOLD, 210), width=2)
    left_x = lerp(770, 906, p)
    right_x = lerp(1098, 962, p)
    meet_glow = ease_out(clamp((p - 0.45) / 0.55))
    if meet_glow > 0.02:
        _draw_glow(overlay, 934, gy - 54, 95 * meet_glow + 15, GOLD, int(195 * meet_glow))
    walk_c = t * 3.4 if p < 0.94 else 0.0
    _draw_person(overlay, d, left_x, gy, 1.08, +1, "female", t, walk_c, ROSE_GOLD, 0.65 + 0.35 * meet_glow, 0.5 * meet_glow, 255, wind=0.35)
    _draw_person(overlay, d, right_x, gy, 1.08, -1, "male", t, walk_c, GOLD, 0.65 + 0.35 * meet_glow, 0.5 * meet_glow, 255, wind=0.35)


def _draw_bridge_scene(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, warm_mix: float, alpha: int) -> None:
    """Act 2 (5.5-17.5s) & Act 3 (17.5-30.0s): Night waterside promenade with streetlamps, ripples & two figures."""
    if alpha <= 2:
        return
    hy = int(H * 0.68)

    # Water & promenade ground
    d.polygon([(0, hy), (W, hy), (W, H), (0, H)], fill=(8, 13, 24, int(alpha * 0.94)))
    d.line((0, hy, W, hy), fill=(*lerp_rgb(COOL_BLUE, GOLD, 0.4 + 0.5 * warm_mix), int(alpha * 0.6)), width=2)

    # Subtle bridge railing posts
    for rx in range(40, W, 96):
        d.line((rx, hy - 22, rx, hy), fill=(36, 48, 68, int(alpha * 0.7)), width=2)
    d.line((0, hy - 22, W, hy - 22), fill=(46, 62, 86, int(alpha * 0.75)), width=2)

    # 3 warm glowing streetlamps along the promenade + water reflections
    for lx in (240, 640, 1040):
        d.line((lx, hy - 195, lx, hy), fill=(30, 40, 58, alpha), width=4)
        d.arc((lx - 20, hy - 208, lx + 20, hy - 180), start=180, end=360, fill=(44, 56, 76, alpha), width=3)
        _draw_glow(overlay, lx, hy - 190, 72, GOLD, int(alpha * 0.58))
        d.ellipse((lx - 7, hy - 196, lx + 7, hy - 184), fill=(255, 232, 174, alpha))
        # Rippling reflections below horizon
        for k in range(6):
            ry = hy + 18 + k * 24
            rw = lerp(42, 12, k / 5.0) + math.sin(t * 2.2 + k + lx) * 5.0
            d.line((lx - rw, ry, lx + rw, ry), fill=(*GOLD, int(alpha * (0.38 - k * 0.05))), width=2)

    # Floating firefly / light specks
    for fx, fy, ph, spd in FIREFLIES:
        x = (fx + math.sin(t * 0.7 * spd + ph) * 24.0) % W
        y = fy + math.cos(t * 0.9 * spd + ph) * 14.0
        a_f = int(alpha * (0.25 + 0.55 * (0.5 + 0.5 * math.sin(t * 2.3 + ph))))
        d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(*GOLD, a_f))

    foot_y = hy + 26
    if t < 17.5:
        # Act 2: Distance stretches as one walks ahead and the other tries to keep up
        p2 = clamp((t - 5.5) / 12.0)
        f_x = lerp(290, 440, ease_io(p2))
        m_x = lerp(480, 880, ease_io(p2))
        _draw_person(overlay, d, f_x, foot_y, 1.38, +1, "female", t, t * 3.8, ROSE_GOLD, 0.55, 0.1, alpha, wind=0.65)
        _draw_person(overlay, d, m_x, foot_y, 1.38, +1, "male", t, t * 4.4, COOL_BLUE, 0.35, 0.0, alpha, wind=0.45)
        # Subtle fading tether line showing emotional distance
        dist_a = int(alpha * 0.45 * (1.0 - 0.5 * p2))
        for gx in range(int(f_x + 36), int(m_x - 36), 22):
            d.line((gx, foot_y - 68, gx + 10, foot_y - 68), fill=(*SILVER, dist_a), width=2)
    else:
        # Act 3: He stops under the center-right lamp, turns back, and both walk toward each other!
        p3 = clamp((t - 17.5) / 12.5)
        # First 2.5s pause & turn, then steady walk toward center (640)
        move_p = ease_io(clamp((p3 - 0.14) / 0.80))
        f_x = lerp(440, 608, move_p)
        m_x = lerp(880, 672, move_p)
        m_facing = -1 if p3 > 0.08 else +1
        walk_f = t * 3.2 if (0.14 < p3 < 0.94) else 0.0
        walk_m = t * 3.2 if (0.14 < p3 < 0.94) else 0.0
        closeness = ease_out(move_p)

        # Warm merging halo as they approach each other
        if closeness > 0.15:
            _draw_glow(overlay, (f_x + m_x) * 0.5, foot_y - 64, 130 * closeness + 25, GOLD, int(alpha * 0.65 * closeness))

        # Soft golden arc connecting their hearts/silhouettes
        if closeness > 0.05:
            arc_pts = []
            for i in range(25):
                u = i / 24.0
                ax = lerp(f_x + 12, m_x - 12, u)
                ay = foot_y - 74 - math.sin(math.pi * u) * (58.0 * (1.0 - 0.65 * closeness))
                arc_pts.append((ax, ay))
            d.line(arc_pts, fill=(*GOLD, int(alpha * (0.35 + 0.55 * closeness))), width=3)

        _draw_person(overlay, d, f_x, foot_y, 1.42, +1, "female", t, walk_f, ROSE_GOLD, 0.65 + 0.35 * closeness, 0.4 * closeness, alpha, wind=0.35)
        _draw_person(overlay, d, m_x, foot_y, 1.42, m_facing, "male", t, walk_m, lerp_rgb(COOL_BLUE, GOLD, closeness), 0.55 + 0.45 * closeness, 0.4 * closeness, alpha, wind=0.35)


def _draw_sunrise_together(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, warm_mix: float, alpha: int) -> None:
    """Act 4 (30.0-36.5s) & Act 5 (36.5-48.0s): Walking side by side into the golden sunrise over the sea."""
    if alpha <= 2:
        return
    hy = int(H * 0.66)
    sun_x = W * 0.58
    sun_y = lerp(hy + 75, hy - 34, ease_out(warm_mix))

    # Rising golden sun
    if warm_mix > 0.02:
        _draw_glow(overlay, sun_x, sun_y, 310 * warm_mix + 65, (245, 166, 78), int(alpha * 0.78 * warm_mix))
        _draw_glow(overlay, sun_x, sun_y, 135 * warm_mix + 30, (255, 224, 154), int(alpha * 0.88 * warm_mix))
        r_sun = 48 * warm_mix + 16
        d.ellipse((sun_x - r_sun, sun_y - r_sun, sun_x + r_sun, sun_y + r_sun), fill=(255, 238, 192, int(alpha * warm_mix)))

    # Calm horizon sea
    sea_col = lerp_rgb((8, 14, 26), (48, 30, 22), warm_mix)
    d.polygon([(0, hy), (W, hy), (W, H), (0, H)], fill=(*sea_col, alpha))
    d.line((0, hy, W, hy), fill=(*GOLD, int(alpha * (0.38 + 0.55 * warm_mix))), width=2)

    # Golden shimmer ripples on sea
    for k in range(10):
        ly = hy + 14 + k * 21
        half_w = lerp(290, 55, k / 9.0) * (0.35 + 0.65 * warm_mix)
        drift = math.sin(t * 1.8 + k * 0.9) * 14.0
        a_l = int(alpha * (0.20 + 0.55 * warm_mix) * (1.0 - k * 0.07))
        d.line((sun_x - half_w + drift, ly, sun_x + half_w + drift, ly), fill=(*GOLD, a_l), width=2)

    # Soft floating warm particles rising gently
    for fx, fy, ph, spd in FIREFLIES:
        x = (fx + math.sin(t * 0.6 * spd + ph) * 20.0) % W
        y = (fy - t * 14.0 * spd) % (hy + 20)
        a_f = int(alpha * (0.3 + 0.5 * warm_mix) * (0.5 + 0.5 * math.sin(t * 2.5 + ph)))
        d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(*GOLD, a_f))

    # Foreground dark shoreline / overlook hill
    hill = [
        (0, H), (0, hy + 88), (220, hy + 68), (520, hy + 64),
        (780, hy + 98), (1040, H),
    ]
    d.polygon(hill, fill=(*lerp_rgb((7, 11, 20), (19, 13, 12), warm_mix), alpha))
    d.line([(0, hy + 88), (220, hy + 68), (520, hy + 64), (780, hy + 98)], fill=(*GOLD, int(alpha * (0.35 + 0.60 * warm_mix))), width=2)

    # Act 4: walking side by side along the ridge -> Act 5: standing close together facing the golden sunrise
    walk_p = clamp((t - 30.0) / 7.2)
    base_x = lerp(225, 430, ease_out(walk_p))
    base_y = lerp(hy + 74, hy + 68, ease_out(walk_p))
    walk_c = t * 2.8 if walk_p < 0.97 else 0.0

    # Shared warm golden aura enveloping both silhouettes
    _draw_glow(overlay, base_x + 24, base_y - 68, 120 * (0.45 + 0.55 * warm_mix), GOLD, int(alpha * (0.35 + 0.45 * warm_mix)))

    # Female slightly left, male slightly right, standing side-by-side in golden backlight
    _draw_person(overlay, d, base_x, base_y, 1.38, +1, "female", t, walk_c, lerp_rgb(ROSE_GOLD, GOLD, warm_mix), 0.85, warm_mix, alpha, wind=0.45)
    _draw_person(overlay, d, base_x + 48, base_y + 2, 1.40, +1, "male", t, walk_c + 0.3, GOLD, 0.85, warm_mix, alpha, wind=0.35)


def render_frame(idx: int, with_captions: bool = True) -> Image.Image:
    t = idx / float(FPS)
    warm_mix = ease_io(clamp((t - 36.2) / 4.2))

    bg_arr = BG_NIGHT * (1.0 - warm_mix) + BG_DAWN * warm_mix
    img = Image.fromarray(np.clip(bg_arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay, "RGBA")

    # Starfield fades gently into sunrise
    star_vis = clamp(1.0 - warm_mix * 0.80)
    for sx, sy, sr, ph, br in STARS:
        tw = 0.55 + 0.45 * math.sin(t * 2.0 + ph)
        a = int(215 * br * tw * star_vis)
        if a > 8:
            col = GOLD if ph > 4.5 else WHITE
            d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*col, a))

    if t < 5.5:
        _draw_act1_split_hook(overlay, d, t)
    elif t < 30.0:
        a = int(255 * min(clamp((t - 5.5) / 0.45), clamp((30.0 - t) / 0.45)))
        _draw_bridge_scene(overlay, d, t, warm_mix, a)
    else:
        a = int(255 * clamp((t - 30.0) / 0.55))
        _draw_sunrise_together(overlay, d, t, warm_mix, a)

    if with_captions:
        draw_pure_zh_captions(d, CAPTIONS, t, warm_mix)

    img.alpha_composite(overlay)
    rgb = img.convert("RGB")
    fade = min(clamp(t / 0.5), clamp((DURATION - t) / 0.8))
    if fade < 0.999:
        arr = (np.asarray(rgb, dtype=np.float32) * fade).astype(np.uint8)
        return Image.fromarray(arr, "RGB")
    return rgb


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_mp4 = OUT_DIR / f"{SLUG}.mp4"
    n_frames = int(DURATION * FPS)

    # Silent MP4 (-an, zero audio stream) for Douyin native BGM pairing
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

    # Hero frame at golden sunrise (t=43.0s)
    clean_hero = render_frame(int(43.0 * FPS), False)
    build_seamless_covers(
        clean_hero,
        OUT_DIR,
        badge_text="深夜治愈",
        title_16x9=("好的感情", "从来不是谁追着谁跑"),
        title_3x4=("好的感情", "从来不是追赶"),
        bottom_pill="你走一步 · 我也刚好迎上来",
    )
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover_3x4.png")
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover.png")

    tags = ["情感共鸣", "爱情观", "双向奔赴", "深夜治愈", "视觉散文"]
    tag_line = "".join(f"#{t} " for t in tags)
    pub_txt = (
        "========================================\n"
        "抖音发布文案（纯情感双人剪影·无声版，抖音内自选配乐）\n"
        "========================================\n\n"
        "【抖音标题】\n"
        "好的感情，从来不是谁追着谁跑，而是你走一步我也迎上来\n\n"
        "【正文 + 标签】（可直接复制）\n"
        "一个人拼命追赶，终究会先耗尽满腔热忱。真正爱你的人，舍不得让你一个人赶路——你刚停下来喘口气，他恰好也转过了身。\n\n"
        f"{tag_line}\n\n"
        "【推荐配乐方向】（在抖音发布页直接搜）\n"
        "治愈系钢琴纯音乐 / 温柔吉他 / 深夜氛围后摇（前 36 秒安静克制，36.5 秒日出转暖上扬）\n\n"
        "【置顶首评】\n"
        "你更希望遇到一个让你拼命追赶的人，还是一个愿意为你放慢脚步的人？评论区说说。\n\n"
        "【封面文件】\n"
        "抖音 3:4 竖版封面：cover_3x4.png（1080×1440）\n"
        "16:9 横屏封面：cover_16x9.png（1280×720）\n"
    )
    (OUT_DIR / "douyin_publish_info.txt").write_text(pub_txt, encoding="utf-8")
    print(f"Rendered silent Douyin romance essay: {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
