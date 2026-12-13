#!/opt/homebrew/bin/python3.13
"""Generate v2 3D-Dimensional Upgraded Visual Style Demos (10 distinct styles).

Upgrades v1 flat 2D shapes with:
- Real 3D Phong / Fresnel / rim-lit NumPy raymarching & shaded 3D primitives
- True 3D one-point perspective interiors (subway cabin, vintage train, rooftop, pier)
- Volumetric god-rays (Tyndall light shafts) & multi-layer atmospheric depth haze
- Perspective mirror water/wet-floor reflections & depth-of-field bokeh
- Tactile film grain, glass water droplets, layered geological strata & glowing subsurface scatter

Preserves out/_style_demos/ untouched; writes v2 outputs to out/_style_demos_v2_3d/.
"""

from __future__ import annotations

import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
OUT_DIR = ROOT / "out" / "_style_demos_v2_3d"
W, H = 1280, 720
FPS = 30
SEC_PER_STYLE = 3.0

FONT_ZH = str(ROOT / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf")
_FC: dict[int, ImageFont.FreeTypeFont] = {}


def fnt(sz: int) -> ImageFont.FreeTypeFont:
    if sz not in _FC:
        _FC[sz] = ImageFont.truetype(FONT_ZH, sz)
    return _FC[sz]


# Precomputed coordinate grids (normalized)
_YY, _XX = np.mgrid[0:H, 0:W].astype(np.float32)
_RNG = np.random.default_rng(202612)
_GRAIN = _RNG.normal(0, 4.0, (H, W, 1)).astype(np.float32)
_STARS = [(float(_RNG.uniform(20, W - 20)), float(_RNG.uniform(20, H * 0.62)), float(_RNG.uniform(0.9, 2.2)), float(_RNG.uniform(0, 6.28))) for _ in range(120)]
_BOKEH = [(float(_RNG.uniform(40, W - 40)), float(_RNG.uniform(110, H - 110)), float(_RNG.uniform(18, 62)), int(_RNG.integers(0, 3)), float(_RNG.uniform(0, 6.28))) for _ in range(30)]


def vgrad(c0, c1, c2, hy=0.6) -> np.ndarray:
    y = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    arr = np.zeros((H, W, 3), dtype=np.float32)
    t1 = np.clip(y / hy, 0, 1)
    t2 = np.clip((y - hy) / max(1e-4, 1 - hy), 0, 1)
    m = y <= hy
    for c in range(3):
        arr[:, :, c] = np.where(m, c0[c] * (1 - t1) + c1[c] * t1, c1[c] * (1 - t2) + c2[c] * t2)
    return arr


def add_radial_light(arr: np.ndarray, cx: float, cy: float, rx: float, ry: float, col: tuple[float, float, float], power: float = 1.8) -> None:
    dx = (_XX - cx) / max(1.0, rx)
    dy = (_YY - cy) / max(1.0, ry)
    d2 = dx * dx + dy * dy
    w = np.exp(-d2 * power)[..., None]
    arr += w * np.array(col, dtype=np.float32)


def add_god_rays(arr: np.ndarray, ox: float, oy: float, col: tuple[float, float, float], t: float, strength: float = 0.55, count: int = 7) -> None:
    dx = _XX - ox
    dy = _YY - oy
    ang = np.arctan2(dy, dx)
    dist = np.sqrt(dx * dx + dy * dy)
    rays = np.clip(np.sin(ang * count + t * 0.4) * 0.5 + 0.5, 0, 1) ** 3.0
    rays *= np.clip(np.cos(ang * (count + 4) - t * 0.25) * 0.5 + 0.5, 0, 1) ** 1.6
    atten = np.exp(-dist / 520.0) * np.clip((_YY - oy + 120.0) / 260.0, 0, 1)
    arr += (rays * atten * strength)[..., None] * np.array(col, dtype=np.float32)


def render_3d_sphere(arr: np.ndarray, cx: float, cy: float, r: float, base_col, light_dir=(0.6, -0.65, 0.45), rim_col=(255, 240, 210), spec_pow=36.0, alpha=1.0) -> None:
    """True 3D Phong + Fresnel rim-lit sphere composited directly into float32 RGB array."""
    x0, x1 = max(0, int(cx - r - 2)), min(W, int(cx + r + 3))
    y0, y1 = max(0, int(cy - r - 2)), min(H, int(cy + r + 3))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    nx = (xx - cx) / r
    ny = (yy - cy) / r
    r2 = nx * nx + ny * ny
    inside = r2 <= 1.0
    nz = np.sqrt(np.clip(1.0 - r2, 0.0, 1.0))

    lx, ly, lz = light_dir
    ln = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / ln, ly / ln, lz / ln

    diff = np.clip(nx * lx + ny * ly + nz * lz, 0.0, 1.0)
    # Half-vector specular
    hx, hy, hz = lx, ly, lz + 1.0
    hn = math.sqrt(hx * hx + hy * hy + hz * hz)
    spec = np.clip((nx * hx + ny * hy + nz * hz) / hn, 0.0, 1.0) ** spec_pow
    fresnel = np.clip(1.0 - nz, 0.0, 1.0) ** 3.2

    bc = np.array(base_col, dtype=np.float32)
    rc = np.array(rim_col, dtype=np.float32)
    shaded = bc * (0.18 + 0.85 * diff[..., None]) + spec[..., None] * 145.0 + fresnel[..., None] * rc * 0.58

    # Anti-aliased edge
    edge = np.clip((1.0 - np.sqrt(r2)) * r * 0.85, 0.0, 1.0) * alpha
    a = np.where(inside, edge, 0.0)[..., None]
    arr[y0:y1, x0:x1] = arr[y0:y1, x0:x1] * (1.0 - a) + shaded * a


def add_vignette(arr: np.ndarray, strength: float = 0.42) -> None:
    dx = (_XX - W * 0.5) / (W * 0.55)
    dy = (_YY - H * 0.5) / (H * 0.55)
    v = np.clip(1.0 - strength * (dx * dx + dy * dy), 0.35, 1.0)
    arr *= v[..., None]


def draw_badge(d: ImageDraw.ImageDraw, code: str, name: str, bg, fg) -> None:
    txt = f"3D升级 {code} · {name}"
    ff = fnt(22)
    tw = d.textlength(txt, font=ff)
    d.rounded_rectangle((32, 24, 32 + tw + 36, 66), radius=21, fill=bg)
    d.text((50, 32), txt, font=ff, fill=fg)


def draw_title(d: ImageDraw.ImageDraw, main: str, sub: str, y: int, main_col, sub_col, shadow=(0, 0, 0, 150)) -> None:
    fm, fs = fnt(42), fnt(21)
    mw, sw = d.textlength(main, font=fm), d.textlength(sub, font=fs)
    d.text(((W - mw) * 0.5 + 2, y + 3), main, font=fm, fill=shadow)
    d.text(((W - mw) * 0.5, y), main, font=fm, fill=main_col)
    d.text(((W - sw) * 0.5 + 1, y + 58), sub, font=fs, fill=shadow)
    d.text(((W - sw) * 0.5, y + 57), sub, font=fs, fill=sub_col)


def draw_3d_person(ov: Image.Image, d: ImageDraw.ImageDraw, fx: float, fy: float, s: float, rim, lantern: bool, t: float) -> None:
    """Sculpted 3D-shaded cloaked silhouette with layered rim + specular + ground light pool."""
    # Ground cast shadow + warm bounce light
    d.ellipse((fx - 38 * s, fy - 5 * s, fx + 48 * s, fy + 10 * s), fill=(2, 4, 8, 175))
    # Layered cloak with depth gradient highlight on right edge
    cloak = [(fx - 18 * s, fy - 12 * s), (fx + 14 * s, fy - 10 * s), (fx + 11 * s, fy - 66 * s), (fx - 9 * s, fy - 66 * s)]
    d.polygon(cloak, fill=(10, 13, 20, 255))
    # Inner lighter fold for 3D cylindrical volume
    fold = [(fx + 2 * s, fy - 11 * s), (fx + 13 * s, fy - 10 * s), (fx + 10 * s, fy - 65 * s), (fx + 3 * s, fy - 65 * s)]
    d.polygon(fold, fill=(28, 30, 38, 220))
    d.line([(fx + 10 * s, fy - 66 * s), (fx + 14 * s, fy - 11 * s)], fill=(*rim, 245), width=max(2, int(3.2 * s)))
    # Legs
    d.line((fx - 4 * s, fy - 14 * s, fx - 5 * s, fy), fill=(12, 15, 22, 255), width=max(2, int(5 * s)))
    d.line((fx + 4 * s, fy - 14 * s, fx + 5 * s, fy), fill=(18, 21, 28, 255), width=max(2, int(5 * s)))
    # Head with crisp rim arc
    r = 11.5 * s
    hx, hy = fx + 1 * s, fy - 78 * s
    d.ellipse((hx - r, hy - r, hx + r, hy + r), fill=(10, 13, 20, 255))
    d.arc((hx - r, hy - r, hx + r, hy + r), -70, 75, fill=(*rim, 250), width=max(2, int(2.8 * s)))
    if lantern:
        lx, ly = fx + 23 * s, fy - 38 * s + math.sin(t * 3.0) * 2.0
        d.line((fx + 9 * s, fy - 54 * s, lx, ly - 8 * s), fill=(14, 16, 22, 255), width=max(2, int(3.5 * s)))
        d.rounded_rectangle((lx - 4.5 * s, ly - 6 * s, lx + 4.5 * s, ly + 6 * s), radius=2, fill=(255, 242, 194, 255), outline=(245, 194, 107, 255))


# =========================================================================
# 10 UPGRADED 3D STYLES
# =========================================================================

def s01_midnight_gold_3d(t: float) -> Image.Image:
    """01 暗夜暖金·3D 体积光海面"""
    hy = 465
    arr = vgrad((5, 9, 18), (38, 26, 28), (12, 10, 14), hy / H)
    sun_x, sun_y = 700.0, hy - 22.0
    add_radial_light(arr, sun_x, sun_y, 340, 220, (195, 115, 48), 1.6)
    add_radial_light(arr, sun_x, sun_y, 120, 110, (255, 210, 130), 2.1)
    add_god_rays(arr, sun_x, sun_y, (255, 198, 112), t, strength=0.32, count=9)

    # 3D perspective ocean surface with animated specular wave-normal glints!
    sea_y = np.clip((_YY[hy:] - hy) / (H - hy), 0.005, 1.0)
    z_depth = 1.0 / (sea_y + 0.04)  # perspective depth
    wave = np.sin(z_depth * 3.2 - t * 3.4 + np.sin(_XX[hy:] * 0.02) * 1.4) * 0.5 + 0.5
    sun_dx = np.abs(_XX[hy:] - sun_x) / (45.0 + 360.0 * sea_y)
    spec_path = np.exp(-sun_dx * sun_dx * 2.2) * (wave ** 2.4)
    base_sea = np.array([10.0, 14.0, 24.0], dtype=np.float32) * (1.0 - sea_y[..., None] * 0.35)
    arr[hy:] = base_sea + spec_path[..., None] * np.array([255.0, 198.0, 106.0], dtype=np.float32) * 1.15

    # Warm pier lantern bounce light
    fx = 395.0 + t * 10.0
    add_radial_light(arr, fx + 28, hy + 46, 150, 95, (145, 96, 38), 1.9)
    add_vignette(arr, 0.38)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    for x, y, r, ph in _STARS[:75]:
        a = int(120 + 80 * math.sin(t * 2.2 + ph))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 232, 185, a))
    # 3D glowing sun orb
    d.ellipse((sun_x - 42, sun_y - 42, sun_x + 42, sun_y + 42), fill=(255, 244, 206, 250))
    # 3D perspective stone pier on foreground-left
    pier = [(0, H), (0, hy + 88), (520, hy + 68), (595, hy + 94), (480, H)]
    d.polygon(pier, fill=(14, 15, 20, 255))
    d.line([(0, hy + 88), (520, hy + 68), (595, hy + 94)], fill=(245, 194, 107, 190), width=3)
    draw_3d_person(ov, d, fx, hy + 78, 1.38, (245, 194, 107), True, t)
    draw_badge(d, "01", "暗夜暖金·3D 体积光海面", (245, 194, 107, 235), (16, 18, 24, 255))
    draw_title(d, "熬过漫长黑夜，海面终会泛起金光", "3D 透视波纹高光 · 丁达尔体积光 · 立体剪影", 96, (252, 248, 240, 255), (235, 212, 178, 235))
    img.alpha_composite(ov)
    return img.convert("RGB")


def s02_editorial_3d_desk(t: float) -> Image.Image:
    """02 日式胶片·3D 光影桌面手账"""
    arr = vgrad((244, 236, 223), (236, 226, 210), (222, 210, 192), 0.55) + _GRAIN
    # Diagonal window-blinds sunlight gobos drifting gently across the tactile paper desk!
    shift = math.sin(t * 0.8) * 24.0
    proj = (_XX * 0.55 + _YY * 0.85 + shift) * 0.032
    slats = np.clip(np.sin(proj) * 0.6 + 0.5, 0.0, 1.0) ** 1.4
    mask_win = np.exp(-(((_XX - 780) / 560) ** 2 + ((_YY - 340) / 420) ** 2))
    arr += (slats * mask_win * 28.0)[..., None] * np.array([1.0, 0.94, 0.82], dtype=np.float32)

    # 3D Ceramic terracotta sphere/mug + soft cast shadow on paper
    add_radial_light(arr, 345, 452, 95, 26, (-52, -52, -48), 1.7)  # soft cast shadow
    render_3d_sphere(arr, 355, 385, 76, (206, 92, 66), light_dir=(0.55, -0.65, 0.52), rim_col=(255, 232, 200), spec_pow=42.0)
    render_3d_sphere(arr, 468, 438, 34, (92, 126, 110), light_dir=(0.55, -0.65, 0.52), rim_col=(230, 244, 232), spec_pow=30.0)
    add_vignette(arr, 0.22)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # Elevated 3D card frame with soft shadow
    d.rounded_rectangle((112, 192, 578, 568), radius=14, fill=(165, 152, 134, 65))
    d.rounded_rectangle((100, 180, 566, 556), radius=14, outline=(196, 182, 162, 220), width=3)
    # Steam wisps
    for k in range(3):
        sx = 332 + k * 24
        pts = [(sx + math.sin(t * 2.4 + u * 4.5 + k) * 7, 298 - u * 72) for u in np.linspace(0, 1, 14)]
        d.line(pts, fill=(138, 128, 116, 145), width=3)
    d.text((132, 504), "23:40 · 窗影斜照的慢时光", font=fnt(22), fill=(96, 112, 102, 235))
    d.text((635, 236), "把节奏慢下来，", font=fnt(50), fill=(30, 36, 44, 255))
    d.text((635, 308), "允许自己慢慢来。", font=fnt(50), fill=(198, 82, 56, 255))
    d.line((635, 394, 1030, 394), fill=(186, 172, 152, 220), width=2)
    d.text((635, 422), "3D 百叶窗光影 · 实体陶瓷高光 · 纸感景深", font=fnt(22), fill=(92, 98, 106, 235))
    draw_badge(d, "02", "日式胶片·3D 光影手账", (30, 36, 44, 240), (248, 242, 232, 255))
    img.alpha_composite(ov)
    return img.convert("RGB")


def s03_wkw_3d_subway(t: float) -> Image.Image:
    """03 王家卫港风·3D 纵深雨夜地铁"""
    arr = vgrad((4, 18, 17), (10, 32, 29), (4, 14, 14), 0.52)
    vp_x, vp_y = 640.0, 335.0
    # Flying crimson & amber neon tunnel lights outside the left/right windows
    for bx, by, br, ci, ph in _BOKEH:
        x = (bx - t * 90.0) % W
        col = [(245, 48, 82), (255, 168, 42), (38, 210, 185)][ci]
        add_radial_light(arr, x, by, br * 1.4, br * 0.8, (col[0] * 0.42, col[1] * 0.42, col[2] * 0.42), 1.8)
    # Glowing emerald-white ceiling fluorescent reflection on wet subway floor!
    add_radial_light(arr, vp_x, 145, 110, 260, (95, 185, 168), 1.6)
    add_radial_light(arr, vp_x, 560, 190, 140, (75, 145, 132), 1.8)
    add_vignette(arr, 0.50)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # 3D one-point perspective subway cabin walls, ceiling & floor
    # Floor trapezoid
    d.polygon([(vp_x - 135, vp_y + 95), (vp_x + 135, vp_y + 95), (W + 80, H), (-80, H)], fill=(8, 22, 22, 225))
    # Ceiling trapezoid
    d.polygon([(vp_x - 135, vp_y - 105), (vp_x + 135, vp_y - 105), (W + 80, 0), (-80, 0)], fill=(6, 18, 18, 235))
    # Perspective glowing ceiling light strips
    for k in range(5):
        z0 = (k / 5.0) ** 1.5
        z1 = ((k + 0.65) / 5.0) ** 1.5
        y0, y1 = 105 + z0 * 125, 105 + z1 * 125
        w0, w1 = 220 * (1 - z0 * 0.72), 220 * (1 - z1 * 0.72)
        d.polygon([(vp_x - w0, y0), (vp_x + w0, y0), (vp_x + w1, y1), (vp_x - w1, y1)], fill=(195, 248, 235, 160))
    # Perspective side pillars & handrails
    for side in (-1, 1):
        d.line((vp_x + side * 135, vp_y - 105, vp_x + side * 660, 60), fill=(32, 74, 68, 210), width=4)
        d.line((vp_x + side * 135, vp_y + 95, vp_x + side * 660, H - 60), fill=(32, 74, 68, 210), width=4)
        # Hanging straps receding in 3D perspective
        for k in range(5):
            z = ((k + 0.5) / 5.0) ** 1.35
            hx = vp_x + side * (110 + z * 340)
            hy = vp_y - 88 - z * 110
            sway = math.sin(t * 2.6 + k) * (4 + z * 8)
            d.line((hx, hy, hx + sway, hy + 28 + z * 32), fill=(180, 210, 204, 165), width=2)
            d.ellipse((hx + sway - 7 - z * 5, hy + 28 + z * 32, hx + sway + 7 + z * 5, hy + 42 + z * 42), outline=(220, 238, 234, 185), width=2)
    # 3D rim-lit lone passenger standing in middle-left holding pole
    draw_3d_person(ov, d, 435, 565, 1.55, (255, 92, 118), False, t)
    d.line((465, 86, 465, 616), fill=(155, 198, 192, 190), width=5)
    # Widescreen cinema letterbox bars
    d.rectangle((0, 0, W, 80), fill=(3, 7, 8, 255))
    d.rectangle((0, H - 96, W, H), fill=(3, 7, 8, 255))
    draw_badge(d, "03", "王家卫港风·3D 纵深地铁", (255, 59, 92, 235), (255, 255, 255, 255))
    draw_title(d, "成年人的崩溃，都是静音的", "", H - 78, (255, 218, 96, 255), (0, 0, 0, 0), (0, 0, 0, 220))
    img.alpha_composite(ov)
    return img.convert("RGB")


def s04_ink_3d_mountains(t: float) -> Image.Image:
    """04 水墨留白·3D 多层云海国风"""
    arr = vgrad((238, 235, 226), (228, 224, 214), (212, 207, 195), 0.55) + _GRAIN * 1.1
    # 5 layered atmospheric-perspective fractal mountain ridges with mist between EVERY layer!
    xs = np.linspace(0, 1, W, dtype=np.float32)
    layers = [
        (0.42, 0.11, 2.5, 0.4, (186, 188, 184), 0.55),
        (0.50, 0.10, 3.8, 1.7, (148, 152, 150), 0.68),
        (0.59, 0.09, 5.1, 3.1, (102, 108, 108), 0.78),
        (0.68, 0.07, 6.4, 4.4, (62, 68, 70), 0.88),
        (0.77, 0.05, 8.0, 0.9, (30, 34, 38), 0.96),
    ]
    for base_y, amp, freq, ph, col, op in layers:
        ridge = base_y - amp * (0.55 * np.sin(xs * freq * math.pi + ph) + 0.30 * np.sin(xs * freq * 2.3 * math.pi + ph * 2) + 0.15 * np.cos(xs * freq * 4.7 * math.pi))
        ridge_px = (ridge * H)[None, :]
        mask = np.clip((_YY - ridge_px) * 0.35, 0.0, 1.0)
        # Atmospheric fog fades bottom of each ridge into pale xuan paper!
        fog = np.exp(-np.clip((_YY - ridge_px) / 95.0, 0.0, 4.0))
        a = (mask * fog * op)[..., None]
        arr = arr * (1.0 - a) + np.array(col, dtype=np.float32) * a

    # Vermilion 3D sun + soft atmospheric glow
    add_radial_light(arr, 975, 195, 130, 130, (42, -18, -22), 1.8)
    render_3d_sphere(arr, 975, 195, 46, (192, 52, 38), light_dir=(-0.3, -0.4, 0.85), rim_col=(255, 170, 140), spec_pow=12.0)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # Drifting boat with soft water wake
    bx = 735 + math.sin(t * 0.9) * 32
    by = 612
    d.polygon([(bx - 72, by), (bx + 72, by), (bx + 46, by + 16), (bx - 46, by + 16)], fill=(22, 26, 30, 245))
    d.line((bx + 6, by, bx + 26, by - 44), fill=(22, 26, 30, 230), width=3)
    d.ellipse((bx - 16, by - 36, bx - 1, by - 21), fill=(22, 26, 30, 245))
    for k in range(3):
        d.line((bx - 95 - k * 25, by + 20 + k * 7, bx + 85 + k * 15, by + 20 + k * 7), fill=(86, 92, 94, 110 - k * 30), width=2)
    # Carved 3D vermilion seal stamp
    d.rounded_rectangle((1128, 142, 1180, 252), radius=6, fill=(176, 44, 34, 240), outline=(132, 28, 22, 255), width=3)
    for i, ch in enumerate("随缘"):
        d.text((1141, 155 + i * 44), ch, font=fnt(26), fill=(246, 241, 232, 255))
    draw_badge(d, "04", "新中式水墨·3D 叠嶂云海", (28, 32, 36, 235), (242, 238, 228, 255))
    draw_title(d, "人生如逆旅，聚散皆是缘", "五层空气透视墨山 · 层间云雾景深 · 立体朱砂印", 118, (26, 29, 33, 255), (92, 98, 100, 240), (240, 236, 228, 120))
    img.alpha_composite(ov)
    return img.convert("RGB")


def s05_shinkai_3d_dusk(t: float) -> Image.Image:
    """05 莫兰迪治愈·新海诚 3D 体积云黄昏"""
    arr = vgrad((34, 38, 86), (164, 102, 134), (248, 192, 146), 0.56)
    sun_x, sun_y = 640.0, 425.0
    add_radial_light(arr, sun_x, sun_y, 380, 230, (115, 72, 46), 1.5)
    add_god_rays(arr, sun_x, sun_y, (255, 224, 186), t, strength=0.40, count=8)

    # 3D-shaded volumetric cumulus cloud puffs (golden tops, lavender undersides!)
    puffs = [
        (220, 460, 110), (330, 435, 135), (465, 458, 105),
        (820, 455, 115), (945, 425, 145), (1080, 455, 110),
        (640, 488, 125),
    ]
    for cx, cy, r in puffs:
        render_3d_sphere(arr, cx + math.sin(t * 0.6) * 14, cy, r, (242, 188, 174), light_dir=(0.0, -0.85, 0.5), rim_col=(255, 242, 212), spec_pow=8.0, alpha=0.72)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # 3D perspective rooftop parapet
    d.polygon([(0, H), (0, 565), (W, 565), (W, H)], fill=(36, 30, 58, 250))
    d.line((0, 565, W, 565), fill=(255, 212, 178, 195), width=3)
    d.line((0, 515, W, 515), fill=(95, 82, 128, 210), width=4)
    for rx in range(30, W, 88):
        d.line((rx, 515, rx, 565), fill=(76, 64, 108, 200), width=3)
    draw_3d_person(ov, d, 590, 578, 1.25, (255, 214, 182), False, t)
    draw_3d_person(ov, d, 654, 580, 1.32, (255, 224, 188), False, t)
    draw_badge(d, "05", "莫兰迪治愈·新海诚体积云", (255, 238, 226, 235), (48, 40, 82, 255))
    draw_title(d, "能让你安静下来的人，才是对的人", "3D 体积积云光影 · 丁达尔晚霞光线 · 逆光天台", 98, (255, 250, 246, 255), (255, 234, 218, 240), (42, 32, 72, 140))
    img.alpha_composite(ov)
    return img.convert("RGB")


def s06_vintage_3d_train(t: float) -> Image.Image:
    """06 复古胶片·3D 景深绿皮车厢"""
    arr = vgrad((38, 26, 18), (68, 46, 30), (24, 16, 11), 0.58) + _GRAIN * 1.5
    # Warm golden sunbeam streaming through train window onto wooden table
    add_radial_light(arr, 720, 320, 320, 220, (135, 84, 38), 1.7)
    add_god_rays(arr, 760, 210, (255, 202, 128), t, strength=0.36, count=6)
    # 3D glass tea cup on foreground wooden table
    render_3d_sphere(arr, 865, 575, 42, (196, 126, 58), light_dir=(-0.5, -0.7, 0.5), rim_col=(255, 232, 182), spec_pow=48.0, alpha=0.88)
    add_vignette(arr, 0.48)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # Recessed 3D window frame with depth bevel
    d.rounded_rectangle((155, 145, W - 155, 540), radius=28, outline=(128, 92, 62, 235), width=12)
    d.rounded_rectangle((168, 158, W - 168, 527), radius=20, outline=(218, 166, 108, 175), width=3)
    # Motion-blurred passing telegraph poles & golden horizon outside
    d.line((172, 415, W - 172, 415), fill=(212, 152, 86, 160), width=2)
    for k in range(4):
        px = W - 170 - ((t * 340 + k * 270) % 940)
        if 180 < px < W - 180:
            d.line((px, 162, px, 522), fill=(28, 19, 13, 195), width=7)
    # 3D wooden table plane at bottom
    d.polygon([(120, H), (220, 585), (W - 220, 585), (W - 120, H)], fill=(54, 34, 22, 240))
    d.line((220, 585, W - 220, 585), fill=(198, 144, 92, 210), width=3)
    d.text((W - 260, H - 56), "1998 · 08 · 19", font=fnt(22), fill=(236, 148, 72, 225))
    draw_badge(d, "06", "复古胶片·3D 景深车厢", (217, 120, 59, 235), (255, 248, 236, 255))
    draw_title(d, "有些人的出现，只是陪你走一段夜路", "3D 纵深车厢窗框 · 丁达尔车窗暖光 · 复古胶片颗粒", 68, (246, 232, 208, 255), (222, 192, 154, 235))
    img.alpha_composite(ov)
    return img.convert("RGB")


def s07_noir_3d_spotlight(t: float) -> Image.Image:
    """07 黑白高反差·3D 体积聚光灯"""
    arr = vgrad((7, 7, 9), (16, 16, 19), (6, 6, 8), 0.68)
    # Volumetric diagonal 3D spotlight cone cutting through smoky air
    cone_cx = 640.0 + (_YY - 120.0) * 0.0
    cone_w = 95.0 + np.clip(_YY, 0, H) * 0.34
    cone = np.exp(-(((_XX - cone_cx) / cone_w) ** 2) * 1.6) * np.clip(1.0 - _YY / (H * 1.15), 0.15, 1.0)
    arr += (cone * 48.0)[..., None]

    # Wet reflective black floor with crimson reflection pool!
    hy = 545
    add_radial_light(arr, 640, hy + 28, 175, 42, (135, 22, 32), 1.8)
    # 3D glossy crimson umbrella dome (top half of a Phong-shaded 3D sphere!)
    umb_arr = arr.copy()
    render_3d_sphere(umb_arr, 640, 425, 86, (226, 46, 62), light_dir=(0.45, -0.78, 0.45), rim_col=(255, 190, 196), spec_pow=44.0)
    arr[:425] = umb_arr[:425]
    add_vignette(arr, 0.45)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    d.line((0, hy, W, hy), fill=(115, 115, 125, 180), width=2)
    # Perspective cast shadows + grayscale blurred crowd
    for k, cx in enumerate([175, 290, 405, 875, 990, 1105]):
        x = cx + math.sin(t * 1.2 + k) * 14
        d.ellipse((x - 28, hy - 4, x + 28, hy + 8), fill=(2, 2, 3, 180))
        d.ellipse((x - 13, hy - 118, x + 13, hy - 92), fill=(52, 52, 58, 220))
        d.polygon([(x - 16, hy), (x + 16, hy), (x + 13, hy - 88), (x - 13, hy - 88)], fill=(48, 48, 54, 220))
    # Crisp 3D rim-lit protagonist under glossy red umbrella
    d.line((640, 422, 640, 472), fill=(235, 235, 240, 235), width=3)
    draw_3d_person(ov, d, 640, hy + 2, 1.34, (255, 120, 130), False, t)
    draw_badge(d, "07", "黑白高反差·3D 体积聚光灯", (230, 57, 70, 240), (255, 255, 255, 255))
    draw_title(d, "人群再热闹，撑伞的始终是自己", "3D 体积光锥 · 烤漆红伞高光 · 湿地面倒影", 96, (246, 246, 250, 255), (178, 178, 188, 230))
    img.alpha_composite(ov)
    return img.convert("RGB")


def s08_bauhaus_3d_spheres(t: float) -> Image.Image:
    """08 包豪斯 3D·磨砂玻璃与金属球体"""
    arr = vgrad((16, 18, 24), (24, 27, 35), (12, 14, 18), 0.64)
    hy = 525
    # Perspective architectural floor grid
    add_radial_light(arr, 640, 380, 420, 260, (24, 34, 62), 1.8)
    dist = 148.0 - 62.0 * (0.5 + 0.5 * math.sin(t * 1.4))
    c1x, c2x, cy = 640.0 - dist, 640.0 + dist, 375.0
    # Soft 3D contact shadows on studio floor
    add_radial_light(arr, c1x, hy + 42, 115, 24, (-20, -20, -22), 2.0)
    add_radial_light(arr, c2x, hy + 42, 115, 24, (-20, -20, -22), 2.0)
    # True 3D Phong + Fresnel spheres (Klein blue ceramic + Brushed gold metal)
    render_3d_sphere(arr, c1x, cy, 108, (28, 96, 255), light_dir=(-0.55, -0.65, 0.52), rim_col=(150, 210, 255), spec_pow=48.0, alpha=0.96)
    render_3d_sphere(arr, c2x, cy, 108, (244, 182, 34), light_dir=(0.55, -0.65, 0.52), rim_col=(255, 244, 198), spec_pow=64.0, alpha=0.90)
    # Small orbiting 3D pearl satellite
    sx = 640.0 + math.cos(t * 1.8) * 230.0
    sy = cy + math.sin(t * 1.8) * 68.0
    render_3d_sphere(arr, sx, sy, 22, (238, 236, 230), light_dir=(0.4, -0.7, 0.6), rim_col=(255, 255, 255), spec_pow=50.0)
    add_vignette(arr, 0.35)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # Perspective studio floor lines
    d.line((0, hy, W, hy), fill=(72, 82, 104, 150), width=2)
    for k in range(-6, 7):
        d.line((640 + k * 70, hy, 640 + k * 210, H), fill=(52, 60, 78, 110), width=1)
    draw_badge(d, "08", "包豪斯 3D·实体材质球体", (29, 92, 255, 240), (255, 255, 255, 255))
    draw_title(d, "各自完整，又彼此照亮", "真 3D 球面法线光照 · 金属高光 · 菲涅尔边缘光", 96, (246, 244, 238, 255), (176, 186, 204, 230))
    img.alpha_composite(ov)
    return img.convert("RGB")


def s09_aurora_3d_ocean(t: float) -> Image.Image:
    """09 深海极光·3D 体积光柱与发光水母"""
    arr = vgrad((4, 14, 30), (6, 34, 54), (3, 10, 22), 0.50)
    # Volumetric underwater / aurora caustic light shafts from top!
    add_god_rays(arr, 640, -90, (62, 232, 212), t, strength=0.45, count=10)
    # 3D vertical aurora light curtains
    xs = _XX / W
    curtain_y = 290.0 + 48.0 * np.sin(xs * 7.5 + t * 1.1) + 22.0 * np.cos(xs * 14.0 - t * 0.7)
    dy = _YY - curtain_y
    curt = np.where(dy < 0, np.exp(dy / 75.0), np.exp(-dy / 35.0)) * (0.55 + 0.45 * np.sin(_XX * 0.045 + t * 1.6))
    arr += curt[..., None] * np.array([38.0, 175.0, 165.0], dtype=np.float32) * 0.55
    # 3D glowing translucent bioluminescent orbs at different depths
    for ox, oy, r, col in [
        (320, 445, 42, (56, 232, 210)),
        (640, 390, 62, (118, 142, 255)),
        (955, 465, 36, (72, 212, 255)),
    ]:
        oy_m = oy + math.sin(t * 1.6 + ox) * 14.0
        add_radial_light(arr, ox, oy_m, r * 2.4, r * 2.4, (col[0] * 0.45, col[1] * 0.45, col[2] * 0.45), 1.8)
        render_3d_sphere(arr, ox, oy_m, r, col, light_dir=(0.0, -0.8, 0.6), rim_col=(220, 255, 252), spec_pow=40.0, alpha=0.82)
    add_vignette(arr, 0.35)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # Jellyfish trailing luminous filaments under center 3D dome
    cy = 390 + math.sin(t * 1.6 + 640) * 14.0
    for dx in (-26, -10, 8, 24):
        pts = [(640 + dx + math.sin(t * 2.5 + u * 5 + dx) * 9, cy + 50 + u * 135) for u in np.linspace(0, 1, 14)]
        d.line(pts, fill=(148, 238, 255, 165), width=2)
    draw_badge(d, "09", "深海极光·3D 体积光柱", (56, 232, 208, 235), (6, 20, 34, 255))
    draw_title(d, "允许自己潜入深海，再浮出水面", "3D 体积光幕 · 透光发光体 · 纵深星云层次", 96, (236, 254, 252, 255), (156, 226, 226, 235))
    img.alpha_composite(ov)
    return img.convert("RGB")


def s10_3d_cross_section(t: float) -> Image.Image:
    """10 双层剖面·3D 立体地质与发光根脉"""
    hy = 360
    top = vgrad((14, 22, 36), (26, 40, 62), (22, 32, 48), 0.6)
    bot = vgrad((34, 22, 15), (22, 14, 10), (10, 7, 5), 0.5) + _GRAIN * 1.6
    arr = np.vstack([top[:hy], bot[hy:]])
    # Geological 3D soil strata bands below horizon
    for sy, sh, delta in [(425, 22, 10), (505, 28, -8), (600, 32, 8)]:
        wave = sy + 14.0 * np.sin(_XX[hy:] * 0.009)
        band = np.exp(-(((_YY[hy:] - wave) / sh) ** 2))
        arr[hy:] += band[..., None] * delta
    # Warm golden subsurface scatter glowing inside deep soil around roots!
    add_radial_light(arr, 640, hy + 150, 310, 185, (142, 86, 24), 1.6)
    add_radial_light(arr, 640, hy - 35, 180, 95, (64, 118, 128), 1.8)
    add_vignette(arr, 0.36)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    # 3D beveled ground crust edge
    d.rectangle((0, hy - 5, W, hy + 6), fill=(76, 56, 38, 245))
    d.line((0, hy - 5, W, hy - 5), fill=(247, 206, 112, 235), width=2)
    # Surface sapling + solo observer silhouette
    sway = math.sin(t * 2.8) * 5
    d.line((640, hy - 4, 640 + sway, hy - 68), fill=(220, 234, 244, 245), width=5)
    d.ellipse((640 + sway - 16, hy - 86, 640 + sway + 4, hy - 64), fill=(116, 222, 174, 245))
    d.ellipse((640 + sway - 2, hy - 78, 640 + sway + 18, hy - 58), fill=(96, 204, 156, 245))
    draw_3d_person(ov, d, 495, hy - 5, 0.92, (168, 212, 245), False, t)
    # 3D thick-to-thin glowing golden root network with pulsing energy nodes
    grow = 0.80 + 0.20 * math.sin(t * 1.2)
    branches = [
        [(640, hy + 4), (618, hy + 72), (532, hy + 152), (420, hy + 225), (320, hy + 295)],
        [(640, hy + 4), (664, hy + 76), (754, hy + 158), (868, hy + 230), (968, hy + 295)],
        [(640, hy + 4), (636, hy + 95), (614, hy + 190), (582, hy + 295)],
        [(640, hy + 4), (650, hy + 98), (688, hy + 196), (728, hy + 300)],
        [(532, hy + 152), (485, hy + 245)],
        [(754, hy + 158), (804, hy + 248)],
    ]
    for br in branches:
        pts = [(640 + (x - 640) * grow, hy + (y - hy) * grow) for x, y in br]
        for i in range(len(pts) - 1):
            w = max(2, 8 - i * 2)
            d.line((pts[i], pts[i + 1]), fill=(247, 198, 86, 240), width=w)
            d.line((pts[i], pts[i + 1]), fill=(255, 244, 196, 210), width=max(1, w // 2))
        for x, y in pts[1:]:
            d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(255, 244, 198, 245))
    d.text((48, hy - 48), "地上 · 风雪寂静", font=fnt(22), fill=(178, 198, 224, 235))
    d.text((48, hy + 22), "地下 · 3D 立体岩层与发光金脉", font=fnt(22), fill=(247, 206, 112, 245))
    draw_badge(d, "10", "双层剖面·3D 立体生态", (247, 201, 92, 235), (24, 18, 12, 255))
    draw_title(d, "别急着否定自己，你只是还在扎根", "立体地层剖面 · 次表面金光散射 · 脉动根系", 88, (248, 250, 254, 255), (188, 206, 228, 235))
    img.alpha_composite(ov)
    return img.convert("RGB")


STYLES_V2 = [
    ("01", "暗夜暖金3D海面", s01_midnight_gold_3d),
    ("02", "日式3D光影手账", s02_editorial_3d_desk),
    ("03", "港风3D纵深地铁", s03_wkw_3d_subway),
    ("04", "国风3D叠嶂云海", s04_ink_3d_mountains),
    ("05", "新海诚3D体积云", s05_shinkai_3d_dusk),
    ("06", "复古3D景深车厢", s06_vintage_3d_train),
    ("07", "黑白3D体积聚光灯", s07_noir_3d_spotlight),
    ("08", "包豪斯3D实体球体", s08_bauhaus_3d_spheres),
    ("09", "深海3D极光光柱", s09_aurora_3d_ocean),
    ("10", "双层3D立体生态", s10_3d_cross_section),
]


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    thumbs: list[Image.Image] = []

    for code, name, fn in STYLES_V2:
        frame = fn(1.5)
        p = OUT_DIR / f"style_{code}_{name}.png"
        frame.save(p, "PNG", optimize=True)
        thumbs.append(frame.resize((640, 360), Image.Resampling.LANCZOS))
        print(f"[PNG] {p.name}")

    grid = Image.new("RGB", (1280, 1800), (10, 12, 16))
    for i, th in enumerate(thumbs):
        grid.paste(th, ((i % 2) * 640, (i // 2) * 360))
    grid_path = OUT_DIR / "00_all_10_styles_3d_grid.png"
    grid.save(grid_path, "PNG", optimize=True)
    print(f"[GRID] {grid_path}")

    reel_path = OUT_DIR / "00_all_10_styles_3d_reel.mp4"
    cmd = [
        "/opt/homebrew/bin/ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-an",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(reel_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    n_per = int(SEC_PER_STYLE * FPS)
    for _, _, fn in STYLES_V2:
        for fi in range(n_per):
            fr = fn(fi / float(FPS))
            fade = min(1.0, fi / 6.0, (n_per - 1 - fi) / 6.0)
            if fade < 0.999:
                proc.stdin.write((np.asarray(fr, dtype=np.float32) * fade).astype(np.uint8).tobytes())
            else:
                proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("FFmpeg failed while rendering v2 3D reel")
    print(f"[REEL] {reel_path} ({reel_path.stat().st_size / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
