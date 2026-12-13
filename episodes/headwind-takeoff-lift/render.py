#!/opt/homebrew/bin/python3.13
"""
Standalone Cinematic Essay Renderer (Silent Version for Douyin Native BGM):
「为什么飞机起飞，偏要逆着风？」(headwind-takeoff-lift)

Style: 暗夜暖金·纯中文对比视觉散文 (1280x720, 30fps, 52.0s, Silent / Zero Audio Track)
Features:
- 0-5.5s Left-vs-Right instant contrast hook (顺风助跑 vs 逆风迎头)
- Native matte-obsidian cloaked traveler with glowing lantern walking/facing the wind
- Laminar airfoil airflow & lift physics visualization
- 38.5s Midnight -> Golden Sunrise breakthrough above the clouds
- Outputs silent MP4 + 4 cover formats (16:9, 3:4, 6:7, 4:3) + Douyin publish info
"""

from __future__ import annotations

import math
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

SLUG = "headwind-takeoff-lift"
DURATION = 52.0
EP_DIR = ROOT / "episodes" / SLUG
OUT_DIR = ROOT / "out" / SLUG

# Precompute deterministic starfield
_RNG = np.random.default_rng(20261212)
STARS = [
    (
        float(_RNG.uniform(20, W - 20)),
        float(_RNG.uniform(18, H * 0.62)),
        float(_RNG.uniform(1.0, 2.3)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.4, 1.0)),
    )
    for _ in range(95)
]

CAPTIONS = [
    (0.15, 5.4, "为什么飞机起飞，偏要逆着风？", ["逆着风"], "直觉以为顺风省力，航空物理却恰恰相反"),
    (5.6, 12.0, "决定起飞的，从来不是你跑得多快", ["决定起飞"], "而是流过机翼的空气，到底有多快"),
    (12.2, 18.4, "迎面吹来的风，还没加速就先给了你升力", ["迎面吹来", "升力"], "逆风 30 公里，起飞滑跑距离直接缩短近三成"),
    (18.6, 25.2, "气流被机翼切开，上方加速、下方托举", ["上方加速", "下方托举"], "顺风会把相对气流抵消，逆风却在替你托底"),
    (25.4, 31.8, "风越稳，机翼下方的托举力就越扎实", ["托举力"], "所以全世界每一座机场，都按当地风向修跑道"),
    (32.0, 38.3, "那些迎面撞来的阻力，看起来都在拦你", ["迎面撞来", "阻力"], "其实每一缕风，都在悄悄帮你攒升力"),
    (38.6, 45.2, "顺风适合赶路，逆风才适合起飞", ["顺风适合赶路", "逆风才适合起飞"], "人生也是如此，迎着阻力才能真正离地"),
    (45.4, 51.8, "下次觉得处处逆风，别急着怀疑自己", ["处处逆风"], "也许，你正滑行在起飞前的最后一段跑道"),
]


def _draw_glow_circle(overlay: Image.Image, cx: float, cy: float, radius: float, color: tuple[int, int, int], alpha: int) -> None:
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


def _draw_airplane(
    d: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    scale: float,
    angle_deg: float,
    body_col: tuple[int, int, int],
    rim_col: tuple[int, int, int],
    alpha: int = 255,
) -> None:
    """Draw a sleek minimalist airliner silhouette rotated by angle_deg (negative = nose up)."""
    rad = math.radians(angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def xf(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
        out = []
        for x, y in pts:
            rx = (x * ca - y * sa) * scale + cx
            ry = (x * sa + y * ca) * scale + cy
            out.append((rx, ry))
        return out

    fuselage = [
        (-54, 2), (-40, -3), (12, -5), (44, -2), (56, 2),
        (52, 6), (38, 8), (-42, 7), (-54, 4),
    ]
    tail = [(-52, 1), (-62, -22), (-48, -22), (-34, -2)]
    wing = [(-14, 3), (14, 2), (-18, 22), (-28, 20)]
    upper_wing = [(-8, -2), (10, -3), (-10, -14), (-18, -12)]

    d.polygon(xf(upper_wing), fill=(*lerp_rgb(body_col, rim_col, 0.25), alpha))
    d.polygon(xf(tail), fill=(*body_col, alpha), outline=(*rim_col, int(alpha * 0.85)))
    d.polygon(xf(fuselage), fill=(*body_col, alpha), outline=(*rim_col, alpha))
    d.polygon(xf(wing), fill=(*lerp_rgb(body_col, rim_col, 0.18), alpha), outline=(*rim_col, int(alpha * 0.9)))


def _draw_traveler(
    overlay: Image.Image,
    d: ImageDraw.ImageDraw,
    foot_x: float,
    foot_y: float,
    scale: float,
    t: float,
    walk_phase: float,
    wind_strength: float,
    warm_mix: float,
    alpha: int = 255,
) -> None:
    """Native matte-obsidian cloaked traveler with warm rim light, animated cloak & glowing lantern."""
    if alpha <= 2:
        return
    s = scale
    rim = lerp_rgb((150, 195, 235), GOLD, clamp(0.45 + 0.55 * warm_mix))
    body = lerp_rgb((12, 16, 26), (22, 16, 14), warm_mix)

    # Subtle ground shadow & warm reflection
    sh_w = 34 * s
    sh_h = 8 * s
    d.ellipse((foot_x - sh_w, foot_y - sh_h * 0.5, foot_x + sh_w, foot_y + sh_h * 0.8), fill=(4, 6, 12, int(alpha * 0.65)))
    _draw_glow_circle(overlay, foot_x + 14 * s, foot_y + 2 * s, 32 * s, GOLD, int(alpha * (0.35 + 0.25 * warm_mix)))

    # Walking leg stride
    stride = math.sin(walk_phase) * 9.0 * s
    bob = abs(math.cos(walk_phase)) * 2.5 * s
    base_y = foot_y - bob

    # Legs
    d.line((foot_x - 3 * s, base_y - 26 * s, foot_x - 4 * s - stride, foot_y), fill=(*body, alpha), width=max(2, int(5 * s)))
    d.line((foot_x + 3 * s, base_y - 26 * s, foot_x + 4 * s + stride, foot_y), fill=(*body, alpha), width=max(2, int(5 * s)))

    # Wind-billowing cloak silhouette (wind blows right -> left, so cloak trails left)
    flutter1 = math.sin(t * 4.8) * 5.0 * wind_strength * s
    flutter2 = math.cos(t * 6.2 + 1.1) * 4.0 * wind_strength * s
    trail = (14.0 + 18.0 * wind_strength) * s
    cloak = [
        (foot_x - 6 * s, base_y - 68 * s),
        (foot_x + 10 * s, base_y - 66 * s),
        (foot_x + 14 * s, base_y - 44 * s),
        (foot_x + 12 * s, base_y - 20 * s),
        (foot_x - 6 * s, base_y - 16 * s),
        (foot_x - trail + flutter1, base_y - 18 * s + flutter2 * 0.4),
        (foot_x - trail * 0.72 + flutter2, base_y - 44 * s),
    ]
    d.polygon(cloak, fill=(*body, alpha))
    # Warm golden rim light on right edge facing the wind / sunrise
    d.line(
        [
            (foot_x + 8 * s, base_y - 66 * s),
            (foot_x + 14 * s, base_y - 44 * s),
            (foot_x + 12 * s, base_y - 20 * s),
        ],
        fill=(*rim, int(alpha * 0.92)),
        width=max(2, int(2.6 * s)),
    )

    # Head + hood silhouette
    hx, hy = foot_x + 2 * s, base_y - 78 * s
    hr = 11.5 * s
    d.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=(*body, alpha))
    # Rim arc on face/hood side
    d.arc((hx - hr, hy - hr, hx + hr, hy + hr), start=-60, end=65, fill=(*rim, int(alpha * 0.9)), width=max(2, int(2.2 * s)))

    # Extended arm holding small warm golden lantern
    hand_x = foot_x + 20 * s
    hand_y = base_y - 46 * s
    d.line((foot_x + 8 * s, base_y - 56 * s, hand_x, hand_y), fill=(*body, alpha), width=max(2, int(4 * s)))
    # Lantern cord + warm glow
    sway = math.sin(t * 3.2) * 2.5 * wind_strength * s
    lx, ly = hand_x - sway, hand_y + 10 * s
    d.line((hand_x, hand_y, lx, ly - 4 * s), fill=(*GOLD, int(alpha * 0.85)), width=max(1, int(1.5 * s)))
    _draw_glow_circle(overlay, lx, ly, 26 * s, GOLD, int(alpha * 0.82))
    d.rounded_rectangle((lx - 3.5 * s, ly - 5 * s, lx + 3.5 * s, ly + 5 * s), radius=max(1, int(2 * s)), fill=(255, 232, 168, alpha), outline=(*GOLD, alpha))


def _draw_wind_streams(d: ImageDraw.ImageDraw, t: float, y_min: float, y_max: float, count: int, speed: float, col: tuple[int, int, int], alpha: int) -> None:
    if alpha <= 2:
        return
    for i in range(count):
        frac = (i + 0.5) / count
        y = lerp(y_min, y_max, frac) + math.sin(t * 1.4 + i * 1.7) * 8.0
        seg_len = 130 + (i % 4) * 55
        x_end = W + seg_len - ((t * speed + i * 237.0) % (W + seg_len * 2))
        x_start = x_end + seg_len
        a = int(alpha * (0.45 + 0.55 * math.sin(frac * math.pi)))
        d.line((x_end, y, x_start, y), fill=(*col, a), width=2)
        # Small arrowhead pointing left (headwind)
        d.line((x_end + 10, y - 4, x_end, y, x_end + 10, y + 4), fill=(*col, a), width=2)


def _draw_act1_split_hook(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float) -> None:
    draw_split_hook_chrome(
        d,
        left_pill="顺风助跑",
        left_val="跑道用尽 · 难离地",
        left_sub="风从背后吹，相对空速被抵消",
        right_pill="逆风迎头",
        right_badge="黄金法则",
        right_val="提前 30% 腾空",
        right_sub="迎风叠加速度，机翼升力飙升",
    )
    prog = clamp((t - 0.35) / 4.4)
    p_ease = ease_io(prog)

    # Left panel runway (x: 112..580, y: 472)
    ly = 472
    d.line((112, ly, 580, ly), fill=(95, 110, 134, 180), width=3)
    for k in range(8):
        rx = 128 + k * 58
        d.line((rx, ly + 8, rx + 26, ly + 8), fill=(80, 96, 120, 130), width=2)
    # Tailwind arrows pushing left->right
    for row in range(3):
        wy = 335 + row * 40
        wx = 130 + ((t * 150 + row * 95) % 380)
        d.line((wx, wy, wx + 62, wy), fill=(*CORAL, 165), width=2)
        d.line((wx + 54, wy - 4, wx + 62, wy, wx + 54, wy + 4), fill=(*CORAL, 165), width=2)
    # Left plane: rolls all the way to end, barely tilts, stays stuck on runway
    lx_plane = lerp(170, 515, p_ease)
    _draw_airplane(d, lx_plane, ly - 14, 0.72, -1.5 if prog > 0.75 else 0.0, (42, 54, 72), SILVER, 240)
    if prog > 0.65:
        pulse = int(170 + 80 * math.sin(t * 10.0))
        d.text((438, 412), "升力不足!", font=font("zh", 22), fill=(*CORAL, pulse))

    # Right panel runway (x: 700..1168, y: 472)
    ry = 472
    d.line((700, ry, 1168, ry), fill=(*GOLD, 210), width=3)
    for k in range(8):
        rx = 716 + k * 58
        d.line((rx, ry + 8, rx + 26, ry + 8), fill=(*GOLD, 150), width=2)
    # Headwind streams rushing right->left
    for row in range(3):
        wy = 335 + row * 40
        wx = 1140 - ((t * 210 + row * 105) % 390)
        d.line((wx, wy, wx - 68, wy), fill=(*GOLD, 195), width=2)
        d.line((wx - 58, wy - 4, wx - 68, wy, wx - 58, wy + 4), fill=(*GOLD, 195), width=2)
    # Right plane: accelerates and lifts off steeply around prog=0.45
    lift_p = ease_out(clamp((prog - 0.35) / 0.55))
    rx_plane = lerp(755, 1085, p_ease)
    ry_plane = ry - 14 - lift_p * 145
    r_angle = -22.0 * clamp(lift_p * 1.4)
    _draw_glow_circle(overlay, rx_plane, ry_plane + 10, 42 * lift_p + 12, GOLD, int(120 * lift_p + 35))
    _draw_airplane(d, rx_plane, ry_plane, 0.76, r_angle, (24, 28, 38), GOLD, 255)
    if lift_p > 0.2:
        # Upward lift arrows under wings
        for dx in (-18, 0, 18):
            ax = rx_plane + dx
            ay = ry_plane + 28
            d.line((ax, ay + 24, ax, ay), fill=(*TEAL, int(230 * lift_p)), width=2)
            d.line((ax - 4, ay + 7, ax, ay, ax + 4, ay + 7), fill=(*TEAL, int(230 * lift_p)), width=2)


def _draw_act2_runway_traveler(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    """Midnight runway perspective + solo traveler walking into the headwind + airliner accelerating."""
    if alpha <= 2:
        return
    hy = int(H * 0.68)
    vp_x = W * 0.62

    # Perspective runway tarmac
    d.polygon([(0, hy), (W, hy), (W, H), (0, H)], fill=(8, 13, 23, int(alpha * 0.92)))
    d.polygon([(vp_x - 36, hy), (vp_x + 36, hy), (W * 1.08, H), (W * 0.14, H)], fill=(14, 21, 34, alpha))
    # Horizon line glow
    d.line((0, hy, W, hy), fill=(*GOLD, int(alpha * 0.55)), width=2)

    # Perspective runway centerline lights (warm gold receding)
    for k in range(14):
        z = (k / 13.0) ** 1.7
        ly = lerp(hy + 4, H - 10, z)
        lx = lerp(vp_x, W * 0.61, z)
        lw = lerp(2.0, 14.0, z)
        lh = lerp(1.5, 4.5, z)
        d.ellipse((lx - lw, ly - lh, lx + lw, ly + lh), fill=(*GOLD, int(alpha * (0.45 + 0.55 * z))))
        if k >= 6:
            _draw_glow_circle(overlay, lx, ly, lerp(10, 26, z), GOLD, int(alpha * 0.32 * z))
    # Edge runway lights
    for side in (-1, 1):
        for k in range(10):
            z = (k / 9.0) ** 1.65
            ly = lerp(hy + 6, H - 14, z)
            lx = lerp(vp_x + side * 34, W * (0.61 + side * 0.45), z)
            r = lerp(1.5, 5.0, z)
            d.ellipse((lx - r, ly - r, lx + r, ly + r), fill=(*TEAL, int(alpha * 0.72)))

    # Headwind ribbons across sky
    _draw_wind_streams(d, t, 170, hy - 35, 11, 240.0, GOLD, int(alpha * 0.55))

    # Airliner rolling down runway and lifting off slightly at end of Act 2
    p2 = clamp((t - 5.5) / 13.0)
    plane_x = lerp(290, 960, ease_io(p2))
    lift2 = ease_out(clamp((p2 - 0.62) / 0.38))
    plane_y = hy - 22 - lift2 * 135
    plane_ang = -16.0 * lift2
    _draw_glow_circle(overlay, plane_x + 35, plane_y + 4, 48, GOLD, int(alpha * 0.45))
    _draw_airplane(d, plane_x, plane_y, lerp(0.95, 1.35, p2), plane_ang, (18, 24, 38), GOLD, alpha)

    # Native solo traveler walking slowly rightwards into the headwind on foreground shoulder
    tx = lerp(185, 290, p2)
    ty = H - 72
    _draw_traveler(overlay, d, tx, ty, scale=1.32, t=t, walk_phase=t * 3.1, wind_strength=1.0, warm_mix=0.2, alpha=alpha)

    # Minimalist live metric tag on bottom-right
    if p2 > 0.15:
        a_m = int(alpha * clamp((p2 - 0.15) / 0.2))
        spd_ground = int(lerp(80, 230, p2))
        spd_air = spd_ground + 32
        d.rounded_rectangle((870, 560, 1218, 668), radius=14, fill=(10, 16, 28, int(a_m * 0.85)), outline=(*GOLD, int(a_m * 0.75)), width=2)
        d.text((898, 578), f"地面滑跑：{spd_ground} km/h", font=font("zh", 22), fill=(*SILVER, a_m))
        d.text((898, 616), f"迎风空速：{spd_air} km/h (+32)", font=font("zh", 24), fill=(*GOLD, a_m))


def _draw_act3_airfoil_physics(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    """Poetic minimalist airfoil lift & laminar airflow visualization."""
    if alpha <= 2:
        return
    p3 = clamp((t - 18.5) / 13.5)
    cx, cy = 640, 395

    # Subtle radial glow behind wing
    _draw_glow_circle(overlay, cx, cy, 210, GOLD, int(alpha * 0.25))

    # Airfoil profile points (nose at right, facing headwind rushing right->left)
    upper = []
    lower = []
    chord = 420.0
    for i in range(41):
        u = i / 40.0  # 0 at trailing edge (left), 1 at leading edge (right)
        x = cx - chord * 0.48 + u * chord
        # Cambered NACA-like thickness
        yt = 54.0 * (1.45 * math.sqrt(max(1e-4, 1.0 - u)) - 0.62 * (1.0 - u) - 0.83 * ((1.0 - u) ** 2))
        yc = 24.0 * math.sin(math.pi * u)
        upper.append((x, cy - yc - yt))
        lower.append((x, cy - yc + yt * 0.42))
    foil = upper + list(reversed(lower))
    d.polygon(foil, fill=(18, 26, 40, alpha), outline=(*GOLD, alpha))
    # Bright top camber highlight
    d.line(upper, fill=(*GOLD, alpha), width=4)

    # Animated laminar airflow streamlines curving around airfoil (right -> left)
    for k, y_off in enumerate([-130, -90, -54, -22, 22, 58, 96]):
        pts = []
        is_top = y_off < 0
        for i in range(48):
            u = i / 47.0
            x = lerp(120, W - 120, u)
            dist_x = (x - cx) / 260.0
            bump = math.exp(-dist_x * dist_x * 2.2)
            if is_top:
                y = cy + y_off - bump * (56.0 / (1.0 + abs(y_off) / 70.0))
            else:
                y = cy + y_off + bump * (24.0 / (1.0 + abs(y_off) / 80.0))
            pts.append((x, y))
        col = TEAL if is_top else GOLD
        d.line(pts, fill=(*col, int(alpha * 0.42)), width=2)

        # Flowing bright tracer pulse along each streamline (faster on top!)
        vel = 1.15 if is_top else 0.72
        phase = 1.0 - ((t * vel * 0.55 + k * 0.17) % 1.0)
        idx = int(phase * (len(pts) - 6))
        seg = pts[max(0, idx) : min(len(pts), idx + 7)]
        if len(seg) >= 2:
            d.line(seg, fill=(*col, int(alpha * 0.95)), width=4)

    # Upward Lift vectors below airfoil
    lift_a = int(alpha * clamp((p3 - 0.1) / 0.25))
    if lift_a > 4:
        for lx in (500, 595, 690, 785):
            bob = math.sin(t * 3.5 + lx * 0.02) * 8.0
            y1 = cy + 132 + bob
            y0 = cy + 56 + bob
            d.line((lx, y1, lx, y0), fill=(*GOLD, lift_a), width=4)
            d.polygon([(lx, y0 - 12), (lx - 8, y0 + 4), (lx + 8, y0 + 4)], fill=(*GOLD, lift_a))

        # Labels
        d.rounded_rectangle((465, 195, 815, 240), radius=22, fill=(14, 28, 42, int(lift_a * 0.88)), outline=(*TEAL, lift_a), width=2)
        lbl_top = "机翼上方：气流加速 · 气压降低"
        d.text((640 - d.textlength(lbl_top, font=font("zh", 22)) * 0.5, 206), lbl_top, font=font("zh", 22), fill=(*TEAL, lift_a))

        d.rounded_rectangle((465, 558, 815, 604), radius=22, fill=(28, 22, 14, int(lift_a * 0.90)), outline=(*GOLD, lift_a), width=2)
        lbl_bot = "机翼下方：高压向上托举产生升力"
        d.text((640 - d.textlength(lbl_bot, font=font("zh", 22)) * 0.5, 569), lbl_bot, font=font("zh", 22), fill=(*GOLD, lift_a))


def _draw_act4_5_sunrise_soar(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, warm_mix: float, alpha: int) -> None:
    """Breakthrough climb through clouds into golden sunrise + solo traveler standing on ridge."""
    if alpha <= 2:
        return
    hy = int(H * 0.68)
    p45 = clamp((t - 32.0) / 20.0)

    # Rising golden sun disc on horizon
    sun_x = W * 0.64
    sun_y = lerp(hy + 70, hy - 35, ease_out(warm_mix))
    if warm_mix > 0.02:
        _draw_glow_circle(overlay, sun_x, sun_y, 290 * warm_mix + 60, (245, 168, 76), int(alpha * 0.72 * warm_mix))
        _draw_glow_circle(overlay, sun_x, sun_y, 130 * warm_mix + 30, (255, 222, 148), int(alpha * 0.85 * warm_mix))
        r_sun = 44 * warm_mix + 16
        d.ellipse((sun_x - r_sun, sun_y - r_sun, sun_x + r_sun, sun_y + r_sun), fill=(255, 236, 186, int(alpha * warm_mix)))

    # Layered sea of clouds below horizon
    cloud_col_back = lerp_rgb((16, 26, 44), (112, 68, 42), warm_mix)
    cloud_col_front = lerp_rgb((10, 17, 30), (58, 36, 26), warm_mix)
    for layer, (cy_base, col, spd) in enumerate([
        (hy + 18, cloud_col_back, 16.0),
        (hy + 58, cloud_col_front, 26.0),
    ]):
        for i in range(11):
            cx = ((i * 155 - t * spd + layer * 60) % (W + 260)) - 130
            rx = 115 + (i % 3) * 35
            ry = 44 + (i % 2) * 18
            d.ellipse((cx - rx, cy_base - ry, cx + rx, cy_base + ry + 90), fill=(*col, alpha))

    # Golden horizon shimmer lines on cloud sea
    if warm_mix > 0.1:
        for k in range(7):
            ly = hy + 12 + k * 24
            half_w = lerp(260, 75, k / 6.0) * warm_mix
            a_line = int(alpha * warm_mix * (0.55 - k * 0.06))
            d.line((sun_x - half_w, ly, sun_x + half_w, ly), fill=(*GOLD, a_line), width=2)

    # Wind ribbons turning from cool silver to warm gold
    wind_col = lerp_rgb(SILVER, GOLD, warm_mix)
    _draw_wind_streams(d, t, 170, hy - 40, 9, 190.0, wind_col, int(alpha * 0.45))

    # Aircraft soaring smoothly upward into the sunrise sky with twin golden wingtip trails
    px = lerp(280, 920, ease_io(p45))
    py = lerp(495, 248, ease_out(p45))
    ang = lerp(-20.0, -7.0, ease_io(p45))
    # Contrail / wingtip glow ribbon
    trail_pts = []
    for k in range(28):
        u = k / 27.0
        tx = lerp(px - 340 * min(1.0, p45 * 2.2), px - 24, u)
        ty = lerp(py + 125 * min(1.0, p45 * 2.2), py + 8, u ** 0.85)
        trail_pts.append((tx, ty))
    if len(trail_pts) >= 2:
        d.line(trail_pts, fill=(*GOLD, int(alpha * (0.35 + 0.45 * warm_mix))), width=4)
    _draw_glow_circle(overlay, px, py, 56, GOLD, int(alpha * (0.35 + 0.45 * warm_mix)))
    _draw_airplane(d, px, py, 1.28, ang, lerp_rgb((18, 24, 36), (34, 22, 16), warm_mix), GOLD, alpha)

    # Dark foreground overlook ridge on left-bottom
    ridge = [(0, H), (0, hy + 88), (240, hy + 68), (430, hy + 108), (580, H)]
    d.polygon(ridge, fill=(*lerp_rgb((7, 11, 20), (18, 13, 12), warm_mix), alpha))
    d.line([(0, hy + 88), (240, hy + 68), (430, hy + 108)], fill=(*GOLD, int(alpha * (0.35 + 0.55 * warm_mix))), width=2)

    # Native solo traveler walking to the ridge overlook and pausing in sunrise backlight
    walk_p = clamp((t - 32.0) / 7.5)
    trav_x = lerp(145, 248, ease_out(walk_p))
    trav_y = lerp(hy + 82, hy + 72, ease_out(walk_p))
    walk_cycle = t * 3.0 if walk_p < 0.98 else 0.0
    _draw_traveler(overlay, d, trav_x, trav_y, scale=1.18, t=t, walk_phase=walk_cycle, wind_strength=lerp(0.95, 0.45, warm_mix), warm_mix=warm_mix, alpha=alpha)


def render_frame(idx: int, with_captions: bool = True) -> Image.Image:
    t = idx / float(FPS)
    warm_mix = ease_io(clamp((t - 37.8) / 4.2))

    # Base sky gradient (Midnight -> Golden Sunrise)
    bg_arr = BG_NIGHT * (1.0 - warm_mix) + BG_DAWN * warm_mix
    img = Image.fromarray(np.clip(bg_arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay, "RGBA")

    # Starfield fades gently during golden sunrise
    star_vis = clamp(1.0 - warm_mix * 0.78)
    for sx, sy, sr, ph, br in STARS:
        tw = 0.55 + 0.45 * math.sin(t * 2.1 + ph)
        a = int(215 * br * tw * star_vis)
        if a > 8:
            col = GOLD if ph > 4.6 else WHITE
            d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*col, a))

    # Scene routing with smooth crossfades
    if t < 5.5:
        _draw_act1_split_hook(overlay, d, t)
    elif t < 18.5:
        a = int(255 * min(clamp((t - 5.5) / 0.45), clamp((18.5 - t) / 0.45)))
        _draw_act2_runway_traveler(overlay, d, t, a)
    elif t < 32.0:
        a = int(255 * min(clamp((t - 18.5) / 0.45), clamp((32.0 - t) / 0.45)))
        _draw_act3_airfoil_physics(overlay, d, t, a)
    else:
        a = int(255 * clamp((t - 32.0) / 0.55))
        _draw_act4_5_sunrise_soar(overlay, d, t, warm_mix, a)

    if with_captions:
        draw_pure_zh_captions(d, CAPTIONS, t, warm_mix)

    # Fade in/out at video start & end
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

    # Generate covers (16:9, 3:4, 6:7) from clean golden sunrise hero frame (t=44.0s)
    clean_hero = render_frame(int(44.0 * FPS), False)
    build_seamless_covers(
        clean_hero,
        OUT_DIR,
        badge_text="物理浪漫",
        title_16x9=("为什么飞机起飞", "偏要逆着风？"),
        title_3x4=("为什么起飞", "偏要逆着风"),
        bottom_pill="顺风适合赶路 · 逆风才适合起飞",
    )
    # Alias cover.png -> cover_3x4.png for Douyin workbench compatibility
    import shutil
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover_3x4.png")
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover.png")

    # Generate Douyin publish info
    tags = ["硬核科普", "人生感悟", "物理浪漫", "认知觉醒", "逆风起飞"]
    tag_line = "".join(f"#{t} " for t in tags)
    pub_txt = (
        "========================================\n"
        "抖音发布文案（暗夜暖金·无声版，抖音内自选配乐）\n"
        "========================================\n\n"
        "【抖音标题】\n"
        "为什么飞机起飞偏要逆着风？顺风适合赶路，逆风才适合起飞\n\n"
        "【正文 + 标签】（可直接复制）\n"
        "直觉以为顺风最省力，但在航空物理里，顺风反而让飞机难以离地；迎着阻力逆风滑跑，升力才足够托起整架飞机。那些看起来在拦你的风，其实都在悄悄给你攒升力。\n\n"
        f"{tag_line}\n\n"
        "【推荐配乐方向】（在抖音发布页直接搜）\n"
        "孤独感转治愈/破晓钢琴曲、氛围后摇或纯音乐（前 38 秒克制低沉，38.5 秒起日出转暖上扬）\n\n"
        "【置顶首评】\n"
        "你现在正处在顺风赶路，还是逆风起飞的阶段？评论区留一句话给正在熬的自己。\n\n"
        "【封面文件】\n"
        "抖音竖版封面：cover_3x4.png（1080×1440）\n"
        "横屏封面：cover_16x9.png（1280×720）\n"
    )
    (OUT_DIR / "douyin_publish_info.txt").write_text(pub_txt, encoding="utf-8")
    print(f"Rendered silent Douyin video: {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
