#!/opt/homebrew/bin/python3.13
"""
Standalone Cinematic Essay Renderer:
《成年人的崩溃，都是静音的》(adult-silent-breakdown)

Style: 暗夜暖金·纯中文对比视觉散文 (1280x720, 30fps, 54.0s, Silent -an output)
Features:
- 0.0-5.2s Left-vs-Right instant contrast hook (白天人群里 vs 深夜独处时)
- 5.2-17.0s Late-night subway perspective + streaming neon + live 28 dB -> 0 dB telemetry
- 17.0-28.5s Rainy midnight street & warm 24h convenience store + puddle ripples + hot soy milk steam
- 28.5-38.5s Dark corridor approaching home door with widening vertical golden light beam
- 38.5-54.0s Midnight -> Golden Dawn warm home sunrise + floating golden dust motes
- Outputs silent MP4 (adult-silent-breakdown_silent.mp4) + seamless covers + publish info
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

SLUG = "adult-silent-breakdown"
DURATION = 54.0
EP_DIR = ROOT / "episodes" / SLUG
OUT_DIR = ROOT / "out" / SLUG

_RNG = np.random.default_rng(2026121401)
STARS = [
    (
        float(_RNG.uniform(20, W - 20)),
        float(_RNG.uniform(18, H * 0.58)),
        float(_RNG.uniform(1.0, 2.2)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.4, 1.0)),
    )
    for _ in range(90)
]
RAIN_DROPS = [
    (
        float(_RNG.uniform(0.0, 1.0)),
        float(_RNG.uniform(0.0, 1.0)),
        float(_RNG.uniform(0.75, 1.35)),
        int(_RNG.integers(14, 28)),
        int(_RNG.integers(55, 125)),
    )
    for _ in range(120)
]
DUST_MOTES = [
    (
        float(_RNG.uniform(0.08, 0.92)),
        float(_RNG.uniform(0.18, 0.88)),
        float(_RNG.uniform(1.5, 4.2)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.02, 0.06)),
    )
    for _ in range(52)
]

CAPTIONS = [
    (0.0, 5.2, "成年人的崩溃，往往都是静音的", ["静音"], "白天人群里情绪稳定，深夜独处才悄悄卸下防备"),
    (5.2, 11.0, "白天在人群里不动声色，从不露出一丝破绽", ["不动声色"], "直到坐上空荡的末班地铁，才敢安静地喘口气"),
    (11.0, 17.0, "玻璃倒映着疲惫的影子，车窗外霓虹飞速掠过", ["霓虹飞速掠过"], "环境声压一点点降到 0 dB，只剩自己的呼吸"),
    (17.0, 22.8, "走出地铁口，凌晨的雨点斜斜落在积水里", ["凌晨的雨点"], "原来大家都在各自的夜色里，一边淋湿一边赶路"),
    (22.8, 28.5, "坐在 24 小时便利店窗外，捧一杯冒热气的热豆浆", ["24 小时便利店", "热豆浆"], "不哭不闹，只是安静地把那一阵委屈悄悄咽下"),
    (28.5, 33.5, "走到老楼道尽头，手轻轻搭在冰凉的门把上", ["门把"], "先深呼吸，把一整天的风雪和疲惫都留在门外"),
    (33.5, 38.5, "门缝里透出的那束金色暖光，正在一点点变宽", ["金色暖光"], "那是整座城市里，唯一不催促你坚强的地方"),
    (38.5, 46.0, "生活很重，但推开门的那一刻，你终于可以不用再撑着了", ["推开门的那一刻", "不用再撑着了"], "夜色慢慢退成清晨的金光，所有委屈都被温柔接住"),
    (46.0, 54.0, "今晚早点睡，辛苦了，一直很努力的你", ["今晚早点睡", "辛苦了"], "明天醒来之前，请允许自己先做一会儿普通人"),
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


def _draw_silhouette_person(
    overlay: Image.Image,
    d: ImageDraw.ImageDraw,
    foot_x: float,
    foot_y: float,
    scale: float,
    rim_col: tuple[int, int, int],
    alpha: int = 255,
    seated: bool = False,
    head_tilt: float = 0.0,
    lantern: bool = False,
    lantern_phase: float = 0.0,
    warm_mix: float = 0.0,
) -> None:
    """Clean procedural matte-obsidian human silhouette with crisp rim lighting."""
    if alpha <= 2:
        return
    s = scale
    body = lerp_rgb((10, 15, 25), (22, 16, 14), warm_mix)
    d.ellipse((foot_x - 28 * s, foot_y - 5 * s, foot_x + 28 * s, foot_y + 7 * s), fill=(3, 5, 10, int(alpha * 0.6)))

    if seated:
        # Seated silhouette (legs bent forward, shoulders slightly hunched)
        d.line((foot_x + 2 * s, foot_y - 32 * s, foot_x + 22 * s, foot_y - 24 * s, foot_x + 24 * s, foot_y), fill=(*body, alpha), width=max(2, int(7 * s)))
        d.line((foot_x - 4 * s, foot_y - 32 * s, foot_x + 14 * s, foot_y - 22 * s, foot_x + 15 * s, foot_y), fill=(*body, alpha), width=max(2, int(6 * s)))
        torso = [
            (foot_x - 14 * s, foot_y - 30 * s),
            (foot_x + 10 * s, foot_y - 30 * s),
            (foot_x + 14 * s, foot_y - 68 * s),
            (foot_x - 10 * s, foot_y - 70 * s),
        ]
        d.polygon(torso, fill=(*body, alpha))
        d.line([(foot_x + 10 * s, foot_y - 30 * s), (foot_x + 14 * s, foot_y - 68 * s)], fill=(*rim_col, int(alpha * 0.9)), width=max(2, int(2.2 * s)))
        # Arms resting forward holding cup or phone
        d.line((foot_x + 8 * s, foot_y - 60 * s, foot_x + 24 * s, foot_y - 44 * s), fill=(*body, alpha), width=max(2, int(5 * s)))
        hx, hy = foot_x + 4 * s + head_tilt * 4 * s, foot_y - 82 * s + abs(head_tilt) * 3 * s
        hr = 11.5 * s
        d.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=(*body, alpha))
        d.arc((hx - hr, hy - hr, hx + hr, hy + hr), start=-60, end=65, fill=(*rim_col, int(alpha * 0.9)), width=max(2, int(2.2 * s)))
    else:
        # Standing silhouette
        d.line((foot_x - 6 * s, foot_y - 40 * s, foot_x - 7 * s, foot_y), fill=(*body, alpha), width=max(2, int(7 * s)))
        d.line((foot_x + 6 * s, foot_y - 40 * s, foot_x + 7 * s, foot_y), fill=(*body, alpha), width=max(2, int(7 * s)))
        coat = [
            (foot_x - 14 * s, foot_y - 26 * s),
            (foot_x + 14 * s, foot_y - 26 * s),
            (foot_x + 16 * s, foot_y - 76 * s),
            (foot_x - 15 * s, foot_y - 76 * s),
        ]
        d.polygon(coat, fill=(*body, alpha))
        d.line([(foot_x + 14 * s, foot_y - 26 * s), (foot_x + 16 * s, foot_y - 76 * s)], fill=(*rim_col, int(alpha * 0.92)), width=max(2, int(2.4 * s)))
        hx, hy = foot_x + 1 * s + head_tilt * 3 * s, foot_y - 90 * s + abs(head_tilt) * 2 * s
        hr = 11.5 * s
        d.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=(*body, alpha))
        d.arc((hx - hr, hy - hr, hx + hr, hy + hr), start=-55, end=65, fill=(*rim_col, int(alpha * 0.92)), width=max(2, int(2.2 * s)))

    if lantern:
        hand_x, hand_y = foot_x + 22 * s, foot_y - 52 * s
        d.line((foot_x + 12 * s, foot_y - 68 * s, hand_x, hand_y), fill=(*body, alpha), width=max(2, int(4.5 * s)))
        sway = math.sin(lantern_phase) * 2.5 * s
        lx, ly = hand_x + sway, hand_y + 11 * s
        d.line((hand_x, hand_y, lx, ly - 5 * s), fill=(*GOLD, int(alpha * 0.85)), width=max(1, int(1.6 * s)))
        _draw_glow_circle(overlay, lx, ly, 26 * s, GOLD, int(alpha * 0.82))
        d.rounded_rectangle((lx - 4 * s, ly - 5.5 * s, lx + 4 * s, ly + 5.5 * s), radius=max(1, int(2 * s)), fill=(255, 232, 168, alpha), outline=(*GOLD, alpha))


def _draw_act1_split_hook(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float) -> None:
    draw_split_hook_chrome(
        d,
        left_pill="白天人群里",
        left_val="情绪稳定 100%",
        left_sub="笑脸迎人 · 看不出一丝破绽",
        right_pill="深夜独处时",
        right_badge="0 dB 静音",
        right_val="静音式崩溃",
        right_sub="不哭不闹 · 把委屈悄悄咽下",
    )

    # Left panel: steady flat cyan heartbeat/waveform + neat upright silhouette
    for g in range(5):
        gy = 285 + g * 44
        d.line((112, gy, 580, gy), fill=(48, 72, 94, 80), width=1)
    wave_pts = []
    for i in range(65):
        u = i / 64.0
        wx = lerp(116, 576, u)
        beat_pos = (u * 2.6 - t * 0.55) % 1.0
        spike = 0.0
        if 0.42 < beat_pos < 0.46:
            spike = -24.0 * math.sin((beat_pos - 0.42) / 0.04 * math.pi)
        elif 0.46 <= beat_pos < 0.50:
            spike = 14.0 * math.sin((beat_pos - 0.46) / 0.04 * math.pi)
        wy = 342 + spike
        wave_pts.append((wx, wy))
    d.line(wave_pts, fill=(*TEAL, 225), width=3)
    _draw_glow_circle(overlay, 346, 445, 58, TEAL, 60)
    _draw_silhouette_person(overlay, d, 346, 505, scale=1.08, rim_col=TEAL, alpha=245, seated=False, head_tilt=0.0, lantern=False)

    # Right panel: trembling amber micro-wave dropping to silence + lone lantern silhouette
    for g in range(5):
        gy = 285 + g * 44
        d.line((700, gy, 1168, gy), fill=(76, 62, 48, 75), width=1)
    prog = clamp((t - 0.4) / 4.5)
    amp = lerp(22.0, 2.5, ease_io(prog))
    r_pts = []
    for i in range(85):
        u = i / 84.0
        wx = lerp(704, 1164, u)
        tremor = amp * (0.65 * math.sin(u * 48.0 + t * 14.0) + 0.35 * math.cos(u * 92.0 - t * 21.0)) * math.sin(u * math.pi)
        wy = 344 + tremor
        r_pts.append((wx, wy))
    _draw_glow_circle(overlay, 934, 344, 48, CORAL, 52)
    d.line(r_pts, fill=(*GOLD, 235), width=3)

    _draw_glow_circle(overlay, 920, 455, 68, GOLD, 85)
    _draw_silhouette_person(
        overlay,
        d,
        904,
        506,
        scale=1.05,
        rim_col=GOLD,
        alpha=250,
        seated=True,
        head_tilt=0.45,
        lantern=True,
        lantern_phase=t * 2.4,
        warm_mix=0.45,
    )


def _draw_act2_subway(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    if alpha <= 2:
        return
    p2 = clamp((t - 5.2) / 11.8)
    vib_y = math.sin(t * 9.0) * 2.5 + math.cos(t * 4.3) * 1.5
    vp_x, vp_y = W * 0.56, H * 0.50 + vib_y

    # Perspective subway car walls, ceiling & floor
    fl_pts = [(0, H), (W, H), (vp_x + 190, vp_y + 115), (vp_x - 190, vp_y + 115)]
    d.polygon(fl_pts, fill=(10, 17, 26, alpha))
    ce_pts = [(0, 128), (W, 128), (vp_x + 190, vp_y - 125), (vp_x - 190, vp_y - 125)]
    d.polygon(ce_pts, fill=(12, 22, 34, alpha))
    # Far car bulkhead
    d.rectangle((vp_x - 190, vp_y - 125, vp_x + 190, vp_y + 115), fill=(8, 15, 24, alpha), outline=(36, 56, 72, alpha), width=2)
    d.rounded_rectangle((vp_x - 42, vp_y - 95, vp_x + 42, vp_y + 112), radius=6, fill=(14, 26, 38, alpha), outline=(56, 86, 102, alpha), width=2)

    # Overhead light panels with faint flicker
    for k in range(5):
        z = (k / 4.0) ** 1.4
        lx = lerp(vp_x, W * 0.54, z)
        ly = lerp(vp_y - 118, 148, z)
        lw = lerp(26, 125, z)
        lh = lerp(6, 22, z)
        fl = 0.58 if (k == 2 and int(t * 13) % 17 == 0) else 1.0
        d.rounded_rectangle((lx - lw, ly - lh * 0.5, lx + lw, ly + lh * 0.5), radius=4, fill=(int(175 * fl), int(238 * fl), int(235 * fl), int(alpha * 0.85)))
        if k >= 2:
            _draw_glow_circle(overlay, lx, ly, lw * 0.9, TEAL, int(alpha * 0.16 * fl))

    # Streaming neon city streaks outside left & right subway windows
    win_l = [(70, 220), (vp_x - 210, vp_y - 68), (vp_x - 210, vp_y + 38), (70, 445)]
    win_r = [(vp_x + 210, vp_y - 68), (W - 70, 220), (W - 70, 445), (vp_x + 210, vp_y + 38)]
    for w_poly, side in ((win_l, -1), (win_r, 1)):
        d.polygon(w_poly, fill=(4, 8, 16, alpha), outline=(44, 68, 86, alpha))
        for s_idx in range(10):
            u_streak = ((t * (1.2 + (s_idx % 3) * 0.45) + s_idx * 0.19) % 1.0)
            y_frac = 0.16 + (s_idx % 5) * 0.17
            if side < 0:
                x0 = lerp(vp_x - 215, 76, u_streak)
                y0 = lerp(vp_y - 64 + y_frac * 98, 226 + y_frac * 210, u_streak)
                x1 = lerp(vp_x - 215, 76, clamp(u_streak + 0.22))
                y1 = lerp(vp_y - 64 + y_frac * 98, 226 + y_frac * 210, clamp(u_streak + 0.22))
            else:
                x0 = lerp(vp_x + 215, W - 76, u_streak)
                y0 = lerp(vp_y - 64 + y_frac * 98, 226 + y_frac * 210, u_streak)
                x1 = lerp(vp_x + 215, W - 76, clamp(u_streak + 0.22))
                y1 = lerp(vp_y - 64 + y_frac * 98, 226 + y_frac * 210, clamp(u_streak + 0.22))
            col = GOLD if s_idx % 3 == 0 else (TEAL if s_idx % 3 == 1 else CORAL)
            d.line((x0, y0, x1, y1), fill=(*col, int(alpha * 0.85)), width=max(2, int(2 + u_streak * 4)))
        # Diagonal glass reflections
        cx_w = (w_poly[0][0] + w_poly[1][0]) * 0.5
        cy_w = (w_poly[0][1] + w_poly[2][1]) * 0.5
        d.line((cx_w - 50, cy_w - 60, cx_w + 30, cy_w + 55), fill=(195, 225, 240, int(alpha * 0.16)), width=8)
        d.line((cx_w - 22, cy_w - 60, cx_w + 58, cy_w + 55), fill=(195, 225, 240, int(alpha * 0.10)), width=4)

    # Swaying overhead hand straps
    for side_x in (-1, 1):
        for k in range(5):
            z = 0.22 + k * 0.17
            rx = lerp(vp_x + side_x * 115, W * 0.56 + side_x * 420, z)
            ry = lerp(vp_y - 98, 178, z)
            sway = math.sin(t * 2.8 + k * 1.1) * (8.0 + z * 10.0)
            strap_h = lerp(24, 58, z)
            d.line((rx, ry, rx + sway, ry + strap_h), fill=(105, 130, 148, int(alpha * 0.78)), width=2)
            rr = lerp(6, 13, z)
            d.ellipse((rx + sway - rr, ry + strap_h, rx + sway + rr, ry + strap_h + rr * 1.6), outline=(170, 200, 212, int(alpha * 0.85)), width=2)

    # Subway bench & lone exhausted silhouette
    d.polygon([(0, 505), (465, 455), (465, 530), (0, 625)], fill=(20, 32, 46, alpha), outline=(52, 76, 98, alpha))
    _draw_glow_circle(overlay, 285, 470, 75, TEAL, int(alpha * 0.35))
    _draw_silhouette_person(
        overlay,
        d,
        282,
        562,
        scale=1.42,
        rim_col=TEAL,
        alpha=alpha,
        seated=True,
        head_tilt=0.55,
        lantern=False,
    )

    # Live glowing telemetry pill: 环境声压：28 dB -> 0 dB
    cur_db = int(round(lerp(28.0, 0.0, ease_io(p2))))
    pill_x0, pill_y0, pill_x1, pill_y1 = 835, 585, 1218, 668
    d.rounded_rectangle((pill_x0, pill_y0, pill_x1, pill_y1), radius=16, fill=(10, 16, 28, int(alpha * 0.88)), outline=(*GOLD, int(alpha * 0.82)), width=2)
    _draw_glow_circle(overlay, 868, 626, 24, TEAL if cur_db > 6 else GOLD, int(alpha * 0.45))
    d.text((858, 598), "环境声压：28 dB → 0 dB", font=font("zh", 23), fill=(*GOLD, alpha))
    d.text((858, 632), f"当前读数：{cur_db:02d} dB · 深夜静音", font=font("zh", 20), fill=(*SILVER, alpha))


def _draw_act3_convenience_store(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    if alpha <= 2:
        return
    hy = int(H * 0.68)

    # Distant night city skyline & wet asphalt ground
    for i, bx in enumerate(range(40, W, 95)):
        bh = 95 + (i * 53) % 140
        d.rectangle((bx, hy - bh, bx + 78, hy), fill=(9, 15, 25, int(alpha * 0.92)))
    d.rectangle((0, hy, W, H), fill=(7, 12, 20, alpha))

    # Warm amber 24h convenience store facade (x: 560..1120)
    sx0, sy0, sx1, sy1 = 560, 215, 1110, hy
    d.rectangle((sx0, sy0, sx1, sy1), fill=(24, 24, 30, alpha), outline=(65, 55, 45, alpha), width=2)
    # Glowing store sign & awning
    d.rounded_rectangle((sx0 - 14, sy0 - 18, sx1 + 14, sy0 + 44), radius=8, fill=(215, 138, 52, alpha), outline=(*GOLD, alpha), width=2)
    d.text((712, sy0 - 4), "24H 便利店 · 深夜营业", font=font("zh", 28), fill=(24, 16, 12, alpha))

    # Glowing amber shopfront glass
    _draw_glow_circle(overlay, 835, 385, 250, (255, 185, 88), int(alpha * 0.58))
    d.rectangle((sx0 + 34, sy0 + 68, sx1 - 34, sy1 - 12), fill=(255, 208, 128, int(alpha * 0.94)), outline=(58, 42, 32, alpha), width=3)
    # Interior warm shelf silhouettes
    for mx in (690, 835, 980):
        d.line((mx, sy0 + 68, mx, sy1 - 12), fill=(52, 38, 28, alpha), width=4)
    for sh_y in (345, 395, 445):
        d.line((sx0 + 44, sh_y, sx1 - 44, sh_y), fill=(158, 102, 48, int(alpha * 0.55)), width=4)

    # Warm amber light spill onto wet street & reflections
    d.polygon([(sx0 + 20, hy), (sx1 - 20, hy), (sx1 + 90, H), (sx0 - 140, H)], fill=(255, 182, 82, int(alpha * 0.24)))
    for rx, rw in ((640, 85), (820, 120), (985, 75)):
        d.ellipse((rx - rw, hy + 48, rx + rw, hy + 78), fill=(255, 192, 92, int(alpha * 0.22)))

    # Bench & seated silhouette holding warm cup of hot soy milk
    d.rounded_rectangle((355, hy - 34, 525, hy - 18), radius=4, fill=(44, 34, 28, alpha))
    d.line((372, hy - 18, 372, hy + 4), fill=(36, 28, 24, alpha), width=6)
    d.line((508, hy - 18, 508, hy + 4), fill=(36, 28, 24, alpha), width=6)

    _draw_glow_circle(overlay, 465, hy - 68, 55, GOLD, int(alpha * 0.52))
    _draw_silhouette_person(
        overlay,
        d,
        435,
        hy + 4,
        scale=1.24,
        rim_col=GOLD,
        alpha=alpha,
        seated=True,
        head_tilt=0.45,
        warm_mix=0.65,
    )
    # Hot soy milk cup & curved rising warm steam
    cup_x, cup_y = 468, hy - 54
    d.rounded_rectangle((cup_x - 8, cup_y - 10, cup_x + 8, cup_y + 10), radius=3, fill=(248, 240, 224, alpha), outline=(*GOLD, alpha))
    for k in range(4):
        pts = []
        for j in range(18):
            u = j / 17.0
            sx = cup_x - 4 + k * 3 + math.sin(u * 5.2 - t * 3.2 + k * 1.4) * (5.0 + u * 8.0)
            sy = cup_y - 14 - u * 72
            pts.append((sx, sy))
        d.line(pts, fill=(255, 244, 222, int(alpha * 0.62)), width=2)

    # Expanding puddle ripples
    for k in range(10):
        ph = (t * 0.85 + k * 0.23) % 1.0
        rx = 160 + (k * 108) % 980
        ry = hy + 36 + (k * 37) % 145
        rad = lerp(6, 42, ph)
        a_r = int(alpha * (1.0 - ph) * 0.58)
        col_r = GOLD if rx > 480 else SILVER
        d.ellipse((rx - rad, ry - rad * 0.28, rx + rad, ry + rad * 0.28), outline=(*col_r, a_r), width=2)

    # Diagonal silver rain streaks
    for px, py, spd, ln, ra in RAIN_DROPS:
        x = ((px * W - t * spd * 92.0) % (W + 80)) - 40
        y = ((py * H + t * spd * 410.0) % (H + 80)) - 40
        d.line((x, y, x - 5, y + ln), fill=(192, 224, 236, int(ra * alpha / 255.0)), width=1)


def _draw_act4_door_crack(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    if alpha <= 2:
        return
    p4 = clamp((t - 28.5) / 10.0)
    push = ease_io(p4)
    hy = int(H * 0.62)

    # Dark apartment corridor converging toward the glowing doorway
    corridor_w = lerp(190, 290, push)
    corridor_h = lerp(165, 255, push)
    cx, cy = W * 0.52, hy - corridor_h * 0.5

    # Corridor floor, ceiling & side walls
    d.polygon([(0, H), (W, H), (cx + corridor_w, cy + corridor_h), (cx - corridor_w, cy + corridor_h)], fill=(9, 13, 21, alpha))
    d.polygon([(0, 120), (W, 120), (cx + corridor_w, cy - corridor_h), (cx - corridor_w, cy - corridor_h)], fill=(6, 9, 16, alpha))
    d.polygon([(0, 120), (cx - corridor_w, cy - corridor_h), (cx - corridor_w, cy + corridor_h), (0, H)], fill=(11, 17, 28, alpha))
    d.polygon([(W, 120), (cx + corridor_w, cy - corridor_h), (cx + corridor_w, cy + corridor_h), (W, H)], fill=(11, 17, 28, alpha))

    # Corridor far wall & dark door frame
    door_x0, door_y0 = cx - corridor_w * 0.48, cy - corridor_h * 0.72
    door_x1, door_y1 = cx + corridor_w * 0.48, cy + corridor_h
    d.rectangle((cx - corridor_w, cy - corridor_h, cx + corridor_w, cy + corridor_h), fill=(13, 19, 30, alpha))
    d.rectangle((door_x0 - 8, door_y0 - 8, door_x1 + 8, door_y1), fill=(26, 22, 20, alpha), outline=(65, 52, 42, alpha), width=2)

    # Widening golden light crack on right edge of door
    crack_w = lerp(7.0, 118.0, ease_out(clamp((p4 - 0.12) / 0.88)))
    # Door leaf swinging inward slightly
    d.rectangle((door_x0, door_y0, door_x1 - crack_w, door_y1), fill=(20, 22, 28, alpha), outline=(88, 68, 48, alpha), width=2)
    # Bright golden vertical beam inside door crack
    _draw_glow_circle(overlay, door_x1 - crack_w * 0.5, (door_y0 + door_y1) * 0.5, 90 + crack_w * 1.4, GOLD, int(alpha * 0.78))
    d.rectangle((door_x1 - crack_w, door_y0, door_x1, door_y1), fill=(255, 232, 168, alpha))

    # Golden light fan spilling across corridor floor toward viewer
    beam_poly = [
        (door_x1 - crack_w, door_y1),
        (door_x1, door_y1),
        (cx + crack_w * 3.8 + 180, H),
        (cx - crack_w * 2.2 - 120, H),
    ]
    d.polygon(beam_poly, fill=(255, 198, 102, int(alpha * lerp(0.18, 0.38, push))))

    # Approaching lone silhouette standing right before the door in golden rim light
    trav_x = lerp(cx - 140, cx - 55, push)
    trav_y = lerp(door_y1 + 125, door_y1 + 165, push)
    trav_s = lerp(1.08, 1.32, push)
    _draw_silhouette_person(
        overlay,
        d,
        trav_x,
        trav_y,
        scale=trav_s,
        rim_col=GOLD,
        alpha=alpha,
        seated=False,
        head_tilt=0.1,
        warm_mix=lerp(0.2, 0.75, push),
    )

    # Floating golden dust motes inside the warm door beam
    for dx, dy, dr, ph, spd in DUST_MOTES[:26]:
        mx = lerp(door_x1 - 240, door_x1 + 220, dx) + math.sin(t * 0.9 + ph) * 14.0
        my = ((dy * H - t * spd * 140.0) % (H - 160)) + 140
        ma = int(alpha * (0.35 + 0.45 * math.sin(t * 2.5 + ph)))
        d.ellipse((mx - dr, my - dr, mx + dr, my + dr), fill=(255, 228, 158, ma))


def _draw_act5_golden_home(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, warm_mix: float, alpha: int) -> None:
    if alpha <= 2:
        return
    hy = int(H * 0.68)

    # Warm sunlit window on right-center revealing rising golden sun on horizon
    sun_x, sun_y = W * 0.68, lerp(hy + 45, hy - 55, ease_out(warm_mix))
    _draw_glow_circle(overlay, sun_x, sun_y, 310 * warm_mix + 90, (245, 168, 78), int(alpha * (0.35 + 0.55 * warm_mix)))
    _draw_glow_circle(overlay, sun_x, sun_y, 130 * warm_mix + 45, (255, 228, 158), int(alpha * (0.45 + 0.5 * warm_mix)))
    r_sun = 44 * warm_mix + 18
    d.ellipse((sun_x - r_sun, sun_y - r_sun, sun_x + r_sun, sun_y + r_sun), fill=(255, 238, 190, int(alpha * (0.4 + 0.6 * warm_mix))))

    # Subtle home window mullion silhouette & diagonal golden sunbeams
    wx0, wy0, wx1, wy1 = 640, 150, 1140, hy - 10
    d.rectangle((wx0, wy0, wx1, wy1), outline=(72, 48, 30, int(alpha * 0.85)), width=6)
    d.line((wx0, (wy0 + wy1) * 0.5, wx1, (wy0 + wy1) * 0.5), fill=(72, 48, 30, int(alpha * 0.78)), width=4)
    d.line(((wx0 + wx1) * 0.5, wy0, (wx0 + wx1) * 0.5, wy1), fill=(72, 48, 30, int(alpha * 0.78)), width=4)

    # Diagonal golden sunbeam shafts sweeping into room
    for k in range(3):
        bx0 = wx0 + 40 + k * 145
        beam = [(bx0, wy0 + 10), (bx0 + 115, wy0 + 10), (bx0 - 260, H), (bx0 - 410, H)]
        d.polygon(beam, fill=(255, 212, 132, int(alpha * (0.08 + 0.14 * warm_mix))))

    # Foreground warm floor & cozy table with warm lamp + hot mug
    d.polygon([(0, hy), (W, hy), (W, H), (0, H)], fill=(*lerp_rgb((14, 18, 28), (36, 24, 18), warm_mix), alpha))
    d.line((0, hy, W, hy), fill=(*GOLD, int(alpha * (0.4 + 0.45 * warm_mix))), width=2)

    # Warm wooden table on left
    d.rounded_rectangle((170, hy - 48, 495, hy - 32), radius=5, fill=(78, 50, 30, alpha), outline=(*GOLD, int(alpha * 0.45)), width=2)
    d.line((210, hy - 32, 210, hy + 28), fill=(58, 36, 22, alpha), width=10)
    d.line((455, hy - 32, 455, hy + 28), fill=(58, 36, 22, alpha), width=10)
    # Warm table lamp
    _draw_glow_circle(overlay, 260, hy - 110, 120, GOLD, int(alpha * 0.65))
    d.line((260, hy - 48, 260, hy - 90), fill=(115, 86, 52, alpha), width=6)
    d.polygon([(232, hy - 90), (288, hy - 90), (274, hy - 126), (246, hy - 126)], fill=(255, 228, 162, alpha), outline=(*GOLD, alpha))
    # Steaming mug
    d.rounded_rectangle((365, hy - 68, 389, hy - 48), radius=4, fill=(248, 238, 218, alpha))
    for k in range(3):
        pts = []
        for j in range(14):
            u = j / 13.0
            sx = 373 + k * 4 + math.sin(u * 4.5 - t * 2.6 + k) * (4.0 + u * 6.0)
            sy = hy - 72 - u * 48
            pts.append((sx, sy))
        d.line(pts, fill=(255, 244, 220, int(alpha * 0.58)), width=2)

    # Relaxed silhouette standing peacefully near window in warm sunrise backlight
    _draw_silhouette_person(
        overlay,
        d,
        555,
        hy + 22,
        scale=1.34,
        rim_col=GOLD,
        alpha=alpha,
        seated=False,
        head_tilt=0.0,
        warm_mix=warm_mix,
    )

    # Floating golden dust motes
    for dx, dy, dr, ph, spd in DUST_MOTES:
        mx = dx * W + math.sin(t * 0.8 + ph) * 18.0
        my = ((dy * H - t * spd * 150.0) % (H - 120)) + 90
        a_m = int(alpha * (0.28 + 0.55 * (0.5 + 0.5 * math.sin(t * 2.4 + ph))) * (0.45 + 0.55 * warm_mix))
        d.ellipse((mx - dr, my - dr, mx + dr, my + dr), fill=(255, 230, 165, a_m))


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
        a = int(205 * br * tw * star_vis)
        if a > 8:
            col = GOLD if ph > 4.6 else WHITE
            d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*col, a))

    if t < 5.2:
        _draw_act1_split_hook(overlay, d, t)
    elif t < 17.0:
        a = int(255 * min(clamp((t - 5.2) / 0.40), clamp((17.0 - t) / 0.40)))
        _draw_act2_subway(overlay, d, t, a)
    elif t < 28.5:
        a = int(255 * min(clamp((t - 17.0) / 0.40), clamp((28.5 - t) / 0.40)))
        _draw_act3_convenience_store(overlay, d, t, a)
    elif t < 38.5:
        a = int(255 * min(clamp((t - 28.5) / 0.40), clamp((38.5 - t) / 0.40)))
        _draw_act4_door_crack(overlay, d, t, a)
    else:
        a = int(255 * clamp((t - 38.5) / 0.45))
        _draw_act5_golden_home(overlay, d, t, warm_mix, a)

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
        badge_text="深夜治愈",
        title_16x9=("成年人的崩溃", "都是静音的"),
        title_3x4=("成年人的崩溃", "都是静音的"),
        bottom_pill="推开门的那一刻 · 终于不用再撑着",
    )
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover_3x4.png")
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover.png")

    tags = ["情感共鸣", "深夜治愈", "成年人的世界", "生活碎片", "视觉散文"]
    tag_line = "".join(f"#{t} " for t in tags)
    pub_txt = (
        "========================================\n"
        "抖音 / 视频号发布文案（暗夜暖金·54秒精炼版）\n"
        "========================================\n\n"
        "【主标题】\n"
        "成年人的崩溃，都是静音的\n\n"
        "【正文 + 标签】\n"
        "白天在人群里情绪稳定，直到坐上空荡的末班地铁、在深夜便利店捧起一杯热豆浆，才敢悄悄卸下防备。生活很重，但推开门看见那束暖光的那一刻，你终于可以不用再撑着了。\n\n"
        f"{tag_line}\n\n"
        "【置顶首评】\n"
        "你上一次在深夜悄悄崩溃又自己扛过去，是因为什么？评论区抱一抱。\n"
    )
    (OUT_DIR / "douyin_publish_info.txt").write_text(pub_txt, encoding="utf-8")
    print(f"Rendered silent video: {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB, {DURATION:.1f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
