#!/opt/homebrew/bin/python3.13
"""
Standalone Cinematic Essay Renderer:
《后来我才懂，父母从来不说“我想你”》(parents-never-say-miss-you)

Style: 暗夜暖金·纯中文对比视觉散文 (1280x720, 30fps, 54.0s, Silent -an output)
Features:
- 0.0-5.2s Left-vs-Right instant contrast hook (嘴上说的话 vs 心里藏的爱)
- 5.2-17.5s Layered dusk mountain silhouettes + glowing old house + porch light cone + chimney smoke & dinner steam
- 17.5-28.5s Rounded rearview mirror perspective + receding red taillight streaks + parents at gate + distance pill
- 28.5-38.5s Deep night sky + glowing phone aura + floating message card「到了吗」+ golden ripple rings
- 38.5-54.0s Midnight -> Golden Dawn over home horizon + glowing path connecting home light & traveler silhouette
- Outputs silent MP4 (parents-never-say-miss-you_silent.mp4) + seamless covers + publish info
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

SLUG = "parents-never-say-miss-you"
DURATION = 54.0
EP_DIR = ROOT / "episodes" / SLUG
OUT_DIR = ROOT / "out" / SLUG

_RNG = np.random.default_rng(2026121403)
STARS = [
    (
        float(_RNG.uniform(20, W - 20)),
        float(_RNG.uniform(18, H * 0.56)),
        float(_RNG.uniform(1.0, 2.2)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.4, 1.0)),
    )
    for _ in range(95)
]
STEAM_PARTICLES = [
    (
        float(_RNG.uniform(-1.0, 1.0)),
        float(_RNG.uniform(0.0, 1.0)),
        float(_RNG.uniform(6.0, 14.0)),
        float(_RNG.uniform(0.25, 0.55)),
    )
    for _ in range(18)
]
DUST_MOTES = [
    (
        float(_RNG.uniform(0.08, 0.92)),
        float(_RNG.uniform(0.20, 0.86)),
        float(_RNG.uniform(1.8, 4.4)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.03, 0.07)),
    )
    for _ in range(50)
]

CAPTIONS = [
    (0.0, 5.2, "后来我才懂，父母从来不说“我想你”", ["父母从来不说", "我想你"], "嘴上总说着随便做了点，心里却把所有的爱都亮成一盏灯"),
    (5.2, 11.4, "每次快到家，山脚老屋的炊烟早就升起来了", ["老屋的炊烟"], "门口那盏暖黄的灯，永远比天黑先一步为你亮起"),
    (11.4, 17.5, "一桌你提过一句的菜冒着热气，嘴上却说随便做了点", ["随便做了点"], "他们不太会表达温柔，只会把牵挂一勺勺盛进碗里"),
    (17.5, 23.0, "临走时后备箱塞得满满当当，车子拐出院门口弯道", ["后备箱", "弯道"], "总催他们快回屋吧，却忘了他们站了很久才等来这一面"),
    (23.0, 28.5, "从后视镜里再回头看一眼，红尾灯拉出长长光轨", ["后视镜"], "离家越来越远，老屋门口那道小小的身影竟然还在原处"),
    (28.5, 33.5, "直到夜深城市安静下来，手机屏幕轻轻亮起一束微光", ["手机屏幕"], "没有多余的寒暄，只有悄悄发来的短短三个字"),
    (33.5, 38.5, "屏幕上只有一句「到了吗」，暖光一圈圈向夜空荡开", ["「到了吗」"], "原来中国式父母所有的唠叨，翻译过来都是我想你"),
    (38.5, 46.0, "原来中国式父母最深沉的爱，都藏在笨拙克制的日常里", ["最深沉的爱", "笨拙克制的日常"], "清晨金光照亮回家的路，那盏灯把两代人的心紧紧连在一起"),
    (46.0, 54.0, "有空多给家里打个电话吧，他们一直都在等你", ["打个电话吧", "一直都在等你"], "别让那句没说出口的牵挂，只在夜深人静时悄悄亮起"),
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
    warm_mix: float = 0.0,
) -> None:
    if alpha <= 2:
        return
    s = scale
    body = lerp_rgb((10, 15, 25), (24, 17, 14), warm_mix)
    d.ellipse((fx - 22 * s, fy - 4 * s, fx + 22 * s, fy + 5 * s), fill=(3, 5, 10, int(alpha * 0.55)))
    d.line((fx - 4 * s, fy - 36 * s, fx - 5 * s, fy), fill=(*body, alpha), width=max(2, int(6 * s)))
    d.line((fx + 4 * s, fy - 36 * s, fx + 5 * s, fy), fill=(*body, alpha), width=max(2, int(6 * s)))
    coat = [
        (fx - 12 * s, fy - 24 * s),
        (fx + 12 * s, fy - 24 * s),
        (fx + 14 * s, fy - 72 * s),
        (fx - 13 * s, fy - 72 * s),
    ]
    d.polygon(coat, fill=(*body, alpha))
    rx = fx + (13 if facing >= 0 else -13) * s
    d.line([(rx, fy - 24 * s), (rx + facing * s, fy - 72 * s)], fill=(*rim_col, int(alpha * 0.9)), width=max(2, int(2.2 * s)))
    hx, hy = fx, fy - 84 * s
    hr = 10.5 * s
    d.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=(*body, alpha))
    if facing >= 0:
        d.arc((hx - hr, hy - hr, hx + hr, hy + hr), start=-60, end=65, fill=(*rim_col, int(alpha * 0.9)), width=max(2, int(2.0 * s)))
    else:
        d.arc((hx - hr, hy - hr, hx + hr, hy + hr), start=115, end=240, fill=(*rim_col, int(alpha * 0.9)), width=max(2, int(2.0 * s)))


def _draw_cottage(
    overlay: Image.Image,
    d: ImageDraw.ImageDraw,
    cx: float,
    base_y: float,
    scale: float,
    alpha: int,
    glow_strength: float = 1.0,
) -> None:
    s = scale
    # Chimney + house body + pitched roof
    d.rectangle((cx + 38 * s, base_y - 148 * s, cx + 58 * s, base_y - 88 * s), fill=(46, 36, 34, alpha))
    d.rectangle((cx - 88 * s, base_y - 86 * s, cx + 88 * s, base_y), fill=(26, 28, 36, alpha), outline=(72, 66, 62, alpha), width=max(1, int(2 * s)))
    d.polygon([(cx - 106 * s, base_y - 84 * s), (cx, base_y - 144 * s), (cx + 106 * s, base_y - 84 * s)], fill=(38, 30, 28, alpha), outline=(*GOLD, int(alpha * 0.45)))

    # Warm glowing windows & doorway
    _draw_glow_circle(overlay, cx, base_y - 45 * s, 125 * s * glow_strength, (255, 192, 92), int(alpha * 0.52 * glow_strength))
    d.rounded_rectangle((cx - 18 * s, base_y - 62 * s, cx + 18 * s, base_y), radius=max(1, int(3 * s)), fill=(255, 218, 134, alpha))
    for wx in (cx - 56 * s, cx + 56 * s):
        d.rounded_rectangle((wx - 17 * s, base_y - 62 * s, wx + 17 * s, base_y - 28 * s), radius=max(1, int(3 * s)), fill=(255, 224, 148, alpha), outline=(66, 48, 32, alpha), width=max(1, int(2 * s)))


def _draw_act1_split_hook(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float) -> None:
    draw_split_hook_chrome(
        d,
        left_pill="嘴上说的话",
        left_val="随便做了点",
        left_sub="别乱花钱 · 别老往回买东西",
        right_pill="心里藏的爱",
        right_badge="中国式牵挂",
        right_val="灯总先亮着",
        right_sub="满箱特产 · 深夜三字「到了吗」",
    )

    # Left panel: muted cold restrained wave + understated speech tag
    for g in range(5):
        gy = 285 + g * 44
        d.line((112, gy, 580, gy), fill=(48, 66, 86, 75), width=1)
    pts = []
    for i in range(60):
        u = i / 59.0
        wx = lerp(124, 568, u)
        wy = 415 + math.sin(u * 12.0 + t * 2.4) * 9.0 * math.sin(u * math.pi)
        pts.append((wx, wy))
    d.line(pts, fill=(*SILVER, 185), width=3)
    d.rounded_rectangle((226, 294, 466, 354), radius=24, fill=(24, 34, 48, 225), outline=(*SILVER, 150), width=2)
    lbl_l = "“快回屋吧，不用管我”"
    d.text((346 - d.textlength(lbl_l, font=font("zh", 21)) * 0.5, 312), lbl_l, font=font("zh", 21), fill=(*SILVER, 230))

    # Right panel: warm glowing cottage + expanding golden heartbeat pulse
    pulse = (t * 0.75) % 1.0
    for k in range(3):
        ph = (pulse + k * 0.33) % 1.0
        pr = lerp(52, 148, ph)
        pa = int(170 * (1.0 - ph))
        d.ellipse((934 - pr, 405 - pr * 0.78, 934 + pr, 405 + pr * 0.78), outline=(*GOLD, pa), width=2)
    _draw_cottage(overlay, d, 934, 486, scale=0.88, alpha=250, glow_strength=1.05)


def _draw_act2_dusk_house(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    if alpha <= 2:
        return
    hy = int(H * 0.68)

    # Layered dusk mountain silhouettes (3 depth planes)
    layers = [
        (hy - 135, 58, 0.0042, 0.4, (14, 22, 38)),
        (hy - 85, 42, 0.0058, 1.7, (11, 18, 31)),
        (hy - 38, 28, 0.0075, 2.9, (8, 14, 24)),
    ]
    for base_y, amp, freq, ph, col in layers:
        pts = [(0, hy)]
        for x in range(0, W + 24, 24):
            y = base_y - amp * (0.6 * math.sin(x * freq + ph) + 0.4 * math.cos(x * freq * 1.9 - ph))
            pts.append((x, y))
        pts.append((W, hy))
        d.polygon(pts, fill=(*col, alpha))

    # Courtyard ground
    d.rectangle((0, hy, W, H), fill=(11, 16, 25, alpha))
    d.line((0, hy, W, hy), fill=(*GOLD, int(alpha * 0.25)), width=2)

    # Warm glowing old house centered at x=610
    hc_x, hc_y = 610, hy + 18
    # Porch golden light cone spilling onto courtyard
    d.polygon([(hc_x - 24, hc_y - 68), (hc_x + 24, hc_y - 68), (hc_x + 175, H), (hc_x - 175, H)], fill=(255, 194, 92, int(alpha * 0.24)))
    _draw_cottage(overlay, d, hc_x, hc_y, scale=1.42, alpha=alpha, glow_strength=1.15)

    # Smooth curved chimney smoke drifting into twilight sky
    chim_x, chim_y = hc_x + 68, hc_y - 210
    for k in range(4):
        pts = []
        for j in range(22):
            u = j / 21.0
            sx = chim_x + u * 64 + math.sin(u * 4.8 - t * 1.8 + k * 1.4) * (8.0 + u * 14.0)
            sy = chim_y - u * 155
            pts.append((sx, sy))
        d.line(pts, fill=(210, 218, 232, int(alpha * (0.38 - k * 0.06))), width=4)

    # Warm dinner steam particles rising softly near kitchen window
    for px, py_off, rad, spd in STEAM_PARTICLES:
        ph = (t * spd + py_off) % 1.0
        sx = hc_x + 80 + px * 26 + math.sin(ph * 5.0 + px * 4.0) * 8.0
        sy = hc_y - 52 - ph * 88
        sa = int(alpha * (1.0 - ph) * 0.42)
        sr = rad * (0.6 + ph * 0.8)
        d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(255, 240, 210, sa))

    # Two parent silhouettes waiting gently in the porch light
    _draw_person(overlay, d, hc_x - 36, hc_y + 18, scale=0.96, rim_col=GOLD, alpha=alpha, facing=1, warm_mix=0.6)
    _draw_person(overlay, d, hc_x + 34, hc_y + 18, scale=0.90, rim_col=GOLD, alpha=alpha, facing=-1, warm_mix=0.6)


def _draw_act3_rearview_mirror(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    if alpha <= 2:
        return
    p3 = clamp((t - 17.5) / 11.0)

    # Dark car cabin interior framing the rearview mirror
    d.rectangle((0, 120, W, H), fill=(5, 8, 14, alpha))
    # Rearview mirror stem & metallic bezel
    d.rectangle((624, 120, 656, 165), fill=(24, 30, 40, alpha))
    mx0, my0, mx1, my1 = 225, 160, 1055, 520
    d.rounded_rectangle((mx0 - 12, my0 - 12, mx1 + 12, my1 + 12), radius=46, fill=(28, 36, 48, alpha), outline=(*SILVER, int(alpha * 0.55)), width=3)
    d.rounded_rectangle((mx0, my0, mx1, my1), radius=36, fill=(7, 12, 22, alpha), outline=(*GOLD, int(alpha * 0.45)), width=2)

    # Inside mirror: winding night road receding into distance
    horizon_m = 295
    d.polygon([(mx0 + 6, horizon_m), (mx1 - 6, horizon_m), (mx1 - 6, my1 - 6), (mx0 + 6, my1 - 6)], fill=(10, 16, 26, alpha))
    # Winding road curve
    road_l, road_r = [], []
    for i in range(28):
        u = i / 27.0
        ry = lerp(horizon_m + 6, my1 - 4, u ** 1.4)
        cx_r = 640 - 95 * (1.0 - u) + math.sin(u * 3.4) * 55 * (1.0 - u)
        hw = lerp(12, 215, u ** 1.35)
        road_l.append((cx_r - hw, ry))
        road_r.append((cx_r + hw, ry))
    d.polygon(road_l + list(reversed(road_r)), fill=(18, 25, 38, alpha))

    # Receding red taillight streaks along the winding road
    for side in (-1, 1):
        streak_pts = []
        for i in range(18):
            u = i / 17.0
            ry = lerp(horizon_m + 48, my1 - 28, u ** 1.3)
            cx_r = 640 - 95 * (1.0 - u) + math.sin(u * 3.4) * 55 * (1.0 - u)
            sx = cx_r + side * lerp(10, 68, u ** 1.2)
            streak_pts.append((sx, ry))
        _draw_glow_circle(overlay, streak_pts[-1][0], streak_pts[-1][1], 44, CORAL, int(alpha * 0.55))
        d.line(streak_pts, fill=(*CORAL, int(alpha * 0.85)), width=5)

    # Distant warm house gate & tiny glowing silhouette of parents still standing
    gate_scale = lerp(0.55, 0.28, ease_io(p3))
    gx, gy = 545, horizon_m + 14
    _draw_glow_circle(overlay, gx, gy - 18 * gate_scale, 75 * gate_scale + 18, GOLD, int(alpha * 0.78))
    d.rounded_rectangle((gx - 28 * gate_scale, gy - 42 * gate_scale, gx + 28 * gate_scale, gy), radius=4, fill=(42, 34, 28, alpha))
    d.ellipse((gx - 10 * gate_scale, gy - 34 * gate_scale, gx + 10 * gate_scale, gy - 14 * gate_scale), fill=(255, 224, 148, alpha))
    _draw_person(overlay, d, gx - 12 * gate_scale, gy + 4, scale=0.58 * gate_scale + 0.14, rim_col=GOLD, alpha=alpha, facing=1, warm_mix=0.8)
    _draw_person(overlay, d, gx + 14 * gate_scale, gy + 4, scale=0.54 * gate_scale + 0.14, rim_col=GOLD, alpha=alpha, facing=-1, warm_mix=0.8)

    # Subtle glass glare inside mirror
    d.line((310, my0 + 20, 405, my1 - 22), fill=(195, 220, 240, int(alpha * 0.10)), width=10)

    # Live distance pill: 离家距离：50 m -> 300 m
    cur_dist = int(round(lerp(50.0, 300.0, ease_io(p3))))
    d.rounded_rectangle((845, 585, 1218, 668), radius=16, fill=(10, 16, 28, int(alpha * 0.88)), outline=(*GOLD, int(alpha * 0.82)), width=2)
    d.text((868, 598), "离家距离：50 m → 300 m", font=font("zh", 23), fill=(*GOLD, alpha))
    d.text((868, 632), f"当前驶离：{cur_dist:03d} m · 身影还在原处", font=font("zh", 20), fill=(*SILVER, alpha))


def _draw_act4_phone_message(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    if alpha <= 2:
        return
    p4 = clamp((t - 28.5) / 10.0)
    cx, cy = W * 0.5, H * 0.54

    # Soft glowing phone light aura in deep night sky
    _draw_glow_circle(overlay, cx, cy, 240, GOLD, int(alpha * 0.42))
    _draw_glow_circle(overlay, cx, cy, 115, (255, 228, 162), int(alpha * 0.55))

    # Expanding warm golden ripple rings radiating into the night sky
    for k in range(4):
        ph = (t * 0.42 + k * 0.25) % 1.0
        rr = lerp(110, 440, ease_out(ph))
        ra = int(alpha * (1.0 - ph) * 0.65)
        d.ellipse((cx - rr, cy - rr * 0.68, cx + rr, cy + rr * 0.68), outline=(*GOLD, ra), width=2)

    # Crisp floating glowing message card "到了吗"
    card_pop = ease_out(clamp(p4 / 0.18))
    cw = lerp(240, 430, card_pop)
    ch = lerp(120, 198, card_pop)
    x0, y0, x1, y1 = cx - cw * 0.5, cy - ch * 0.5, cx + cw * 0.5, cy + ch * 0.5
    d.rounded_rectangle((x0, y0, x1, y1), radius=24, fill=(14, 20, 34, int(alpha * 0.92)), outline=(*GOLD, int(alpha * 0.9)), width=3)

    if card_pop > 0.6:
        ta = int(alpha * clamp((card_pop - 0.6) / 0.4))
        d.rounded_rectangle((x0 + 26, y0 + 24, x0 + 136, y0 + 58), radius=17, fill=(*GOLD, int(ta * 0.9)))
        d.text((x0 + 48, y0 + 29), "家里来信", font=font("zh", 20), fill=(18, 22, 30, ta))
        d.text((x1 - 102, y0 + 29), "23:42", font=font("zh", 22), fill=(*SILVER, ta))

        msg = "「到了吗」"
        f_msg = font("zh", 64)
        mw = d.textlength(msg, font=f_msg)
        d.text((cx - mw * 0.5 + 2, cy - 12 + 2), msg, font=f_msg, fill=(0, 0, 0, int(ta * 0.6)))
        d.text((cx - mw * 0.5, cy - 12), msg, font=f_msg, fill=(*GOLD, ta))

        sub = "没有多余的字，却是夜深后最重的牵挂"
        f_sub = font("zh", 20)
        sw = d.textlength(sub, font=f_sub)
        d.text((cx - sw * 0.5, y1 - 40), sub, font=f_sub, fill=(*WARM_SUB, int(ta * 0.9)))


def _draw_act5_home_dawn(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, warm_mix: float, alpha: int) -> None:
    if alpha <= 2:
        return
    hy = int(H * 0.64)

    # Golden sunrise over home horizon
    sun_x, sun_y = W * 0.36, lerp(hy + 40, hy - 52, ease_out(warm_mix))
    _draw_glow_circle(overlay, sun_x, sun_y, 310 * warm_mix + 80, (245, 168, 76), int(alpha * (0.35 + 0.55 * warm_mix)))
    _draw_glow_circle(overlay, sun_x, sun_y, 130 * warm_mix + 35, (255, 228, 158), int(alpha * (0.45 + 0.5 * warm_mix)))
    r_sun = 44 * warm_mix + 16
    d.ellipse((sun_x - r_sun, sun_y - r_sun, sun_x + r_sun, sun_y + r_sun), fill=(255, 238, 188, int(alpha * (0.45 + 0.55 * warm_mix))))

    # Rolling dawn hills & foreground plain
    hill_col = lerp_rgb((12, 18, 30), (54, 34, 24), warm_mix)
    pts = [(0, hy)]
    for x in range(0, W + 24, 24):
        y = hy - 22 - 26 * math.sin(x * 0.0055 + 0.8)
        pts.append((x, y))
    pts.append((W, hy))
    d.polygon(pts, fill=(*hill_col, alpha))
    d.polygon([(0, hy), (W, hy), (W, H), (0, H)], fill=(*lerp_rgb((8, 13, 22), (28, 19, 15), warm_mix), alpha))
    d.line((0, hy, W, hy), fill=(*GOLD, int(alpha * (0.4 + 0.55 * warm_mix))), width=2)

    # Glowing winding path connecting home cottage on left to traveler silhouette on right
    home_x, home_y = 285, hy + 16
    trav_x, trav_y = 955, hy + 52
    path_pts = []
    for i in range(36):
        u = i / 35.0
        px = lerp(home_x + 28, trav_x - 20, u)
        py = lerp(home_y + 4, trav_y, u) + math.sin(u * math.pi * 2.0) * 18.0
        path_pts.append((px, py))
    d.line(path_pts, fill=(*GOLD, int(alpha * (0.45 + 0.45 * warm_mix))), width=6)
    # Traveling golden pulse dot moving along the connecting path
    pulse_idx = int(((t * 0.45) % 1.0) * (len(path_pts) - 1))
    px_p, py_p = path_pts[pulse_idx]
    _draw_glow_circle(overlay, px_p, py_p, 26, GOLD, int(alpha * 0.85))
    d.ellipse((px_p - 5, py_p - 5, px_p + 5, py_p + 5), fill=(255, 244, 204, alpha))

    # Warm home cottage & parents waiting at left; traveler looking toward home on right
    _draw_cottage(overlay, d, home_x, home_y, scale=0.92, alpha=alpha, glow_strength=1.1)
    _draw_person(overlay, d, trav_x, trav_y, scale=1.28, rim_col=GOLD, alpha=alpha, facing=-1, warm_mix=warm_mix)

    # Floating golden dust motes
    for dx, dy, dr, ph, spd in DUST_MOTES:
        mx = dx * W + math.sin(t * 0.8 + ph) * 18.0
        my = ((dy * H - t * spd * 140.0) % (H - 120)) + 100
        a_m = int(alpha * (0.30 + 0.55 * (0.5 + 0.5 * math.sin(t * 2.5 + ph))))
        _draw_glow_circle(overlay, mx, my, dr * 2.2, GOLD, int(a_m * 0.35))
        d.ellipse((mx - dr, my - dr, mx + dr, my + dr), fill=(255, 232, 165, a_m))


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
        _draw_act2_dusk_house(overlay, d, t, a)
    elif t < 28.5:
        a = int(255 * min(clamp((t - 17.5) / 0.40), clamp((28.5 - t) / 0.40)))
        _draw_act3_rearview_mirror(overlay, d, t, a)
    elif t < 38.5:
        a = int(255 * min(clamp((t - 28.5) / 0.40), clamp((38.5 - t) / 0.40)))
        _draw_act4_phone_message(overlay, d, t, a)
    else:
        a = int(255 * clamp((t - 38.5) / 0.45))
        _draw_act5_home_dawn(overlay, d, t, warm_mix, a)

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
        badge_text="中国式亲情",
        title_16x9=("后来我才懂", "父母从来不说我想你"),
        title_3x4=("父母从来不说", "我想你"),
        bottom_pill="所有克制的唠叨 · 都是最笨拙的牵挂",
    )
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover_3x4.png")
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover.png")

    tags = ["中国式亲情", "父母", "情感共鸣", "深夜治愈", "视觉散文"]
    tag_line = "".join(f"#{t} " for t in tags)
    pub_txt = (
        "========================================\n"
        "抖音 / 视频号发布文案（暗夜暖金·54秒精炼版）\n"
        "========================================\n\n"
        "【主标题】\n"
        "后来我才懂，父母从来不说“我想你”\n\n"
        "【正文 + 标签】\n"
        "嘴上总说着“随便做了点”“别乱买东西”，转过身却把后备箱塞满、在门口灯下站了很久，直到深夜才发来短短三个字“到了吗”。原来父母最深沉的爱，都藏在这些笨拙克制的日常里。\n\n"
        f"{tag_line}\n\n"
        "【置顶首评】\n"
        "父母对你说过最口是心非、却让你瞬间破防的一句话是什么？\n"
    )
    (OUT_DIR / "douyin_publish_info.txt").write_text(pub_txt, encoding="utf-8")
    print(f"Rendered silent video: {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB, {DURATION:.1f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
