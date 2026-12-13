#!/opt/homebrew/bin/python3.13
"""
Episode 1: 《成年人的崩溃，都是静音的》 (75.0s, 1280x720, 30fps, Silent -an)
100% Local Zero-API 3D Spatial Cinematography + True 3D SDF Raymarched Character Renderer.

Combines:
  - Real 3D Perspective Camera (24mm / 35mm / 50mm) + 3D world-space architecture & VFX
  - True 3D SDF Raymarched Volumetric Character (`scripts/core/character_3d.py`) with
    multi-angle 3D camera rotation (front, 3/4, side profile, 172° OTS back view),
    PBR matte shading, 3D surface normals, Fresnel rim lighting, and animated walk/breath cycles.
"""
from __future__ import annotations

import math
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.core.character_3d import render_character_sprite

SLUG = "adult-silent-breakdown"
OUT_DIR = ROOT / "out" / SLUG
EP_DIR = ROOT / "episodes" / SLUG
WORKBENCH_CACHE_DIR = ROOT / "workbench" / ".run"

W, H = 1280, 720
FPS = 30
TOTAL_SEC = 75.0
TOTAL_FRAMES = int(TOTAL_SEC * FPS)

FONT_CANDIDATES = [
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
]


def load_font(size: int) -> ImageFont.FreeTypeFont:
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# True 3D SDF Character Sprite Cache (Multi-Angle, PBR Shaded, Fast Pre-Bake)
# ---------------------------------------------------------------------------
_CHAR_CACHE: dict[tuple[str, int, int, str, int], Image.Image] = {}


def prebake_3d_character_sprites() -> None:
    """Pre-render quantized 3D SDF raymarched character poses across all 5 shots in parallel."""
    jobs: list[tuple[str, int, int, str, int]] = []
    # Shot 1: Seated/idle 3/4 view in subway (-34 deg)
    for ph in range(8):
        jobs.append(("B", -34, 8, "idle", ph))
    # Shot 2: Over-the-shoulder 3D BACK VIEW walking down rainy street (170 deg)
    for ph in range(12):
        jobs.append(("B", 170, 6, "walk", ph))
    # Shot 3: 3D Side profile at convenience store (-74 deg)
    for ph in range(8):
        jobs.append(("B", -74, 5, "idle", ph))
    # Shot 4: 3D 3/4 back-left facing the glowing apartment door (-118 deg)
    for ph in range(8):
        jobs.append(("B", -118, 4, "idle", ph))
    # Shot 5: 3D Front-3/4 stepping into warm room (22 deg)
    for ph in range(10):
        jobs.append(("B", 22, 5, "walk", ph))

    unique_jobs = list(dict.fromkeys(jobs))

    def _worker(key: tuple[str, int, int, str, int]) -> tuple[tuple[str, int, int, str, int], Image.Image]:
        ch, yaw, pitch, pose, ph_idx = key
        n_buckets = 12 if pose == "walk" and yaw == 170 else (10 if pose == "walk" else 8)
        phase = ph_idx / float(n_buckets)
        sp = render_character_sprite(
            ch,
            width=260,
            height=340,
            yaw_deg=float(yaw),
            pitch_deg=float(pitch),
            pose=pose,
            expression="normal",
            phase=phase,
            bg_theme="dark",
            supersample=1,
        )
        return key, sp

    workers = max(2, min(8, os.cpu_count() or 4))
    print(f"🎨 Pre-baking {len(unique_jobs)} true 3D SDF raymarched character sprites on {workers} threads...", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for key, sp in ex.map(_worker, unique_jobs):
            _CHAR_CACHE[key] = sp
    print("  ✅ 3D SDF character sprite cache ready!", flush=True)


def get_3d_char_sprite(yaw: int, pitch: int, pose: str, phase: float, n_buckets: int = 8) -> Image.Image:
    ph_idx = int((phase % 1.0) * n_buckets) % n_buckets
    key = ("B", yaw, pitch, pose, ph_idx)
    if key not in _CHAR_CACHE:
        _CHAR_CACHE[key] = render_character_sprite(
            "B", width=260, height=340, yaw_deg=float(yaw), pitch_deg=float(pitch),
            pose=pose, expression="normal", phase=ph_idx / float(n_buckets), bg_theme="dark", supersample=1,
        )
    return _CHAR_CACHE[key]


# ---------------------------------------------------------------------------
# 3D Perspective Camera (+X right, +Y up, +Z forward)
# ---------------------------------------------------------------------------
class Camera3D:
    def __init__(self, eye: tuple[float, float, float], target: tuple[float, float, float], fov_deg: float = 55.0, up: tuple[float, float, float] = (0.0, 1.0, 0.0)):
        self.eye = np.array(eye, dtype=np.float64)
        self.target = np.array(target, dtype=np.float64)
        fwd = self.target - self.eye
        self.fwd = fwd / (np.linalg.norm(fwd) + 1e-9)
        right = np.cross(np.array(up, dtype=np.float64), self.fwd)
        self.right = right / (np.linalg.norm(right) + 1e-9)
        self.up = np.cross(self.fwd, self.right)
        self.f = (W * 0.5) / math.tan(math.radians(fov_deg) * 0.5)

    def project(self, pt: tuple[float, float, float] | np.ndarray) -> tuple[float, float, float] | None:
        v = np.asarray(pt, dtype=np.float64) - self.eye
        z = float(np.dot(v, self.fwd))
        if z <= 0.12:
            return None
        x = float(np.dot(v, self.right))
        y = float(np.dot(v, self.up))
        return W * 0.5 + (x / z) * self.f, H * 0.5 - (y / z) * self.f, z

    def project_poly(self, pts: list[tuple[float, float, float]]) -> tuple[list[tuple[float, float]], float] | None:
        out, zs = [], []
        for p in pts:
            pr = self.project(p)
            if pr is None:
                return None
            out.append((pr[0], pr[1]))
            zs.append(pr[2])
        return out, sum(zs) / len(zs)


def composite_layer(base: Image.Image, draw_fn, blur_radius: int = 0) -> Image.Image:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(layer))
    if blur_radius > 0:
        layer = layer.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    return Image.alpha_composite(base, layer)


def draw_3d_box(
    cam: Camera3D,
    faces: list[tuple[float, list[tuple[float, float]], tuple[int, int, int, int], tuple[int, int, int, int] | None]],
    cx: float, cy: float, cz: float,
    sx: float, sy: float, sz: float,
    col_front: tuple[int, int, int, int],
    col_side: tuple[int, int, int, int],
    col_top: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] | None = None,
) -> None:
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    v = [
        (cx - hx, cy - hy, cz - hz), (cx + hx, cy - hy, cz - hz),
        (cx + hx, cy + hy, cz - hz), (cx - hx, cy + hy, cz - hz),
        (cx - hx, cy - hy, cz + hz), (cx + hx, cy - hy, cz + hz),
        (cx + hx, cy + hy, cz + hz), (cx - hx, cy + hy, cz + hz),
    ]
    for pts, col in (
        ([v[0], v[1], v[2], v[3]], col_front),
        ([v[4], v[5], v[6], v[7]], col_front),
        ([v[0], v[4], v[7], v[3]], col_side),
        ([v[1], v[5], v[6], v[2]], col_side),
        ([v[3], v[2], v[6], v[7]], col_top),
    ):
        pr = cam.project_poly(pts)
        if pr is not None:
            faces.append((pr[1], pr[0], col, outline))


def place_sdf_character_3d(
    img: Image.Image,
    cam: Camera3D,
    px: float, py: float, pz: float,
    *,
    height: float = 1.78,
    yaw: int = -34,
    pitch: int = 6,
    pose: str = "idle",
    phase: float = 0.0,
    n_buckets: int = 8,
    tint_rgb: tuple[float, float, float] = (1.0, 1.0, 1.0),
    phone_glow: bool = False,
) -> Image.Image:
    """Project and composite a true 3D SDF raymarched character into 3D world space."""
    p_foot = cam.project((px, py, pz))
    p_head = cam.project((px, py + height, pz))
    if p_foot is None or p_head is None:
        return img
    fx, fy, _ = p_foot
    hx, hy, _ = p_head
    sh = abs(fy - hy)
    if sh < 18:
        return img

    # Sprite covers ~76% vertical height of the 260x340 canvas (from y=10% to y=88%)
    target_h = max(24, int(round(sh * 1.28)))
    target_w = max(18, int(round(target_h * (260.0 / 340.0))))

    sp = get_3d_char_sprite(yaw, pitch, pose, phase, n_buckets=n_buckets)
    sp_res = sp.resize((target_w, target_h), Image.Resampling.LANCZOS)

    # Apply subtle scene-ambient lighting tint so the 3D character matches cool/warm environments
    if tint_rgb != (1.0, 1.0, 1.0):
        arr = np.asarray(sp_res, dtype=np.float32)
        arr[..., 0] = np.clip(arr[..., 0] * tint_rgb[0], 0, 255)
        arr[..., 1] = np.clip(arr[..., 1] * tint_rgb[1], 0, 255)
        arr[..., 2] = np.clip(arr[..., 2] * tint_rgb[2], 0, 255)
        sp_res = Image.fromarray(arr.astype(np.uint8), mode="RGBA")

    # Align sprite feet (at ~88% height) cleanly to projected 3D floor point (fx, fy)
    paste_x = int(round(fx - target_w * 0.5))
    paste_y = int(round(fy - target_h * 0.88))

    # Soft ground contact shadow in 3D space
    def _sh(d: ImageDraw.ImageDraw) -> None:
        sw = sh * 0.34
        d.ellipse([fx - sw, fy - sh * 0.04, fx + sw * 1.1, fy + sh * 0.05], fill=(3, 5, 8, 155))
    img = composite_layer(img, _sh, blur_radius=max(2, int(sh * 0.025)))

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    layer.paste(sp_res, (paste_x, paste_y), sp_res)
    img = Image.alpha_composite(img, layer)

    if phone_glow:
        def _pg(d: ImageDraw.ImageDraw) -> None:
            r = sh * 0.22
            d.ellipse([fx - r, hy + sh * 0.36 - r * 0.7, fx + r, hy + sh * 0.36 + r * 0.9], fill=(135, 222, 255, 72))
        img = composite_layer(img, _pg, blur_radius=16)

    return img


# Precomputed vignette
_YY, _XX = np.mgrid[0:H, 0:W].astype(np.float32)
_RR = np.sqrt(((_XX - W * 0.5) / (W * 0.5)) ** 2 + ((_YY - H * 0.5) / (H * 0.5)) ** 2)
_VIG_MASK = (1.0 - 0.34 * np.clip((_RR - 0.52) / 0.85, 0.0, 1.0) ** 1.75)[:, :, None]


def post_cinema(img: Image.Image, frame_idx: int, bloom_str: float = 0.62, grain_amp: float = 1.5) -> Image.Image:
    rgb = img.convert("RGB")
    arr = np.asarray(rgb, dtype=np.float32)
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    mask = np.clip((lum - 165.0) / 90.0, 0.0, 1.0)[:, :, None]
    bright = Image.fromarray(np.clip(arr * mask, 0, 255).astype(np.uint8))
    glow = bright.filter(ImageFilter.GaussianBlur(radius=18))
    arr = np.clip(arr + np.asarray(glow, dtype=np.float32) * bloom_str, 0, 255)
    arr *= _VIG_MASK
    rng = np.random.default_rng(frame_idx + 101)
    g = rng.normal(0.0, grain_amp, (H // 2, W // 2, 1)).astype(np.float32)
    arr = np.clip(arr + np.repeat(np.repeat(g, 2, axis=0), 2, axis=1), 0, 255)
    arr[:36, :, :] = 0
    arr[H - 36 :, :, :] = 0
    return Image.fromarray(arr.astype(np.uint8))


# ---------------------------------------------------------------------------
# SHOT 1 (0-15s): 24mm 低角度推进 · 末班地铁车厢
# ---------------------------------------------------------------------------
def render_shot_1_subway(u: float, t: float) -> Image.Image:
    vib_y = 0.012 * math.sin(t * 9.5) + 0.008 * math.cos(t * 4.2)
    cam = Camera3D(
        eye=(-0.22 + 0.14 * math.sin(t * 0.45), 0.78 + vib_y, -1.6 + u * 2.2),
        target=(0.18, 1.06, 14.0),
        fov_deg=66.0,
    )
    img = Image.new("RGBA", (W, H), (5, 13, 16, 255))
    draw = ImageDraw.Draw(img)

    cw, ch = 3.2, 2.75
    zs = np.linspace(20.0, 0.3, 22)
    for i in range(len(zs) - 1):
        z1, z0 = float(zs[i]), float(zs[i + 1])
        fog = math.exp(-z1 * 0.09)
        p_fl = cam.project_poly([(-cw / 2, 0, z0), (cw / 2, 0, z0), (cw / 2, 0, z1), (-cw / 2, 0, z1)])
        if p_fl:
            draw.polygon(p_fl[0], fill=(int(10 + 16 * fog), int(22 + 26 * fog), int(24 + 26 * fog), 255), outline=(14, 32, 34, 255))
        p_ce = cam.project_poly([(-cw / 2, ch, z0), (cw / 2, ch, z0), (cw / 2, ch, z1), (-cw / 2, ch, z1)])
        if p_ce:
            draw.polygon(p_ce[0], fill=(int(12 + 20 * fog), int(28 + 34 * fog), int(30 + 32 * fog), 255))
        for s in (-1, 1):
            x = s * cw / 2
            p_w = cam.project_poly([(x, 0, z0), (x, ch, z0), (x, ch, z1), (x, 0, z1)])
            if p_w:
                draw.polygon(p_w[0], fill=(int(12 + 22 * fog), int(32 + 44 * fog), int(34 + 42 * fog), 255), outline=(7, 20, 22, 255))

    for zw in [2.6, 6.2, 9.8, 13.4]:
        for s in (-1, 1):
            x = s * (cw / 2 - 0.02)
            p_win = cam.project_poly([(x, 1.02, zw - 1.25), (x, 2.02, zw - 1.25), (x, 2.02, zw + 1.25), (x, 1.02, zw + 1.25)])
            if p_win:
                draw.polygon(p_win[0], fill=(6, 10, 16, 255), outline=(34, 56, 58, 255))
                for k in range(4):
                    lz = zw - 1.1 + ((k * 0.72 - t * 6.5) % 2.2)
                    ly = 1.22 + (k % 3) * 0.28
                    pl = cam.project((x, ly, lz))
                    if pl:
                        rad = max(3, int(36 / max(1.0, pl[2])))
                        col = (255, 182, 78, 255) if k % 2 == 0 else (95, 225, 210, 220)
                        draw.ellipse([pl[0] - rad * 3.5, pl[1] - rad * 0.45, pl[0] + rad * 3.5, pl[1] + rad * 0.45], fill=col)

    faces: list[Any] = []
    for zb in [13.5, 9.5, 5.5, 2.2]:
        for s in (-1, 1):
            draw_3d_box(cam, faces, s * 1.28, 0.36, zb, 0.62, 0.72, 2.6, (26, 48, 50, 255), (18, 36, 38, 255), (36, 64, 66, 255), (12, 24, 26, 255))
    faces.sort(key=lambda f: f[0], reverse=True)
    for _, poly, col, outl in faces:
        draw.polygon(poly, fill=col, outline=outl)

    flicker = 0.65 if (int(t * 14) % 19 == 0) else 1.0
    for idx_l, zl in enumerate([3.0, 6.8, 10.6, 14.4, 18.0]):
        fl = flicker if idx_l == 2 else 1.0
        p_lt = cam.project_poly([(-0.36, ch - 0.03, zl - 0.7), (0.36, ch - 0.03, zl - 0.7), (0.36, ch - 0.03, zl + 0.7), (-0.36, ch - 0.03, zl + 0.7)])
        if p_lt:
            draw.polygon(p_lt[0], fill=(int(185 * fl), int(252 * fl), int(242 * fl), 255))

    for s in (-1, 1):
        p1, p2 = cam.project((s * 0.78, ch - 0.36, 0.8)), cam.project((s * 0.78, ch - 0.36, 17.5))
        if p1 and p2:
            draw.line([(p1[0], p1[1]), (p2[0], p2[1])], fill=(115, 148, 148, 255), width=3)
        for zs_h in [2.6, 4.4, 6.2, 8.0, 9.8, 11.6]:
            sway = math.sin(t * 2.8 + zs_h * 0.9) * 0.11
            pt_top = cam.project((s * 0.78, ch - 0.36, zs_h))
            pt_bot = cam.project((s * 0.78 + sway, ch - 0.74, zs_h))
            if pt_top and pt_bot:
                w_s = max(1, int(14 / max(1.0, pt_top[2])))
                draw.line([(pt_top[0], pt_top[1]), (pt_bot[0], pt_bot[1])], fill=(85, 110, 110, 230), width=max(1, w_s // 2))
                r_h = max(3, int(24 / max(1.0, pt_bot[2])))
                draw.ellipse([pt_bot[0] - r_h, pt_bot[1] - r_h * 0.5, pt_bot[0] + r_h, pt_bot[1] + r_h * 1.4], outline=(165, 200, 198, 235), width=max(1, w_s // 2))

    def _vol(ld: ImageDraw.ImageDraw) -> None:
        for zl in [3.0, 6.8, 10.6, 14.4]:
            pc = cam.project_poly([(-0.38, ch - 0.05, zl), (0.38, ch - 0.05, zl), (1.35, 0.0, zl), (-1.35, 0.0, zl)])
            if pc:
                ld.polygon(pc[0], fill=(95, 228, 212, 22))
            pr = cam.project_poly([(-0.55, 0.01, zl - 0.8), (0.55, 0.01, zl - 0.8), (0.55, 0.01, zl + 0.8), (-0.55, 0.01, zl + 0.8)])
            if pr:
                ld.polygon(pr[0], fill=(115, 235, 218, 38))
    img = composite_layer(img, _vol, blur_radius=15)

    # True 3D SDF volumetric character in late-night subway
    img = place_sdf_character_3d(
        img, cam, px=0.82, py=0.14, pz=5.8, height=1.62,
        yaw=-34, pitch=8, pose="idle", phase=t * 0.32, n_buckets=8,
        tint_rgb=(0.90, 1.04, 1.08), phone_glow=True,
    )

    def _fg_pole(fd: ImageDraw.ImageDraw) -> None:
        p1, p2 = cam.project((-0.92, 0.0, 1.0 + u * 2.2)), cam.project((-0.92, ch, 1.0 + u * 2.2))
        if p1 and p2:
            fd.line([(p1[0], p1[1]), (p2[0], p2[1])], fill=(45, 72, 74, 240), width=26)
            fd.line([(p1[0] + 5, p1[1]), (p2[0] + 5, p2[1])], fill=(195, 242, 238, 180), width=6)
    img = composite_layer(img, _fg_pole, blur_radius=4)
    return img


# ---------------------------------------------------------------------------
# SHOT 2 (15-30s): 35mm 过肩跟拍 · 雨夜霓虹街道 (真实 3D 背面行走人物)
# ---------------------------------------------------------------------------
def render_shot_2_rainy_street(u: float, t: float) -> Image.Image:
    walk_z = 2.0 + u * 4.2
    cam = Camera3D(
        eye=(-0.52 + 0.06 * math.sin(t * 2.4), 1.48 + 0.03 * abs(math.sin(t * 3.8)), walk_z - 3.3),
        target=(0.22, 1.35, walk_z + 16.0),
        fov_deg=56.0,
    )
    img = Image.new("RGBA", (W, H), (6, 12, 18, 255))
    draw = ImageDraw.Draw(img)

    for y in range(int(H * 0.56)):
        k = y / (H * 0.56)
        draw.line([(0, y), (W, y)], fill=(int(6 + 12 * k), int(14 + 26 * k), int(22 + 30 * k), 255))

    road = cam.project_poly([(-5.5, 0, walk_z - 2.0), (5.5, 0, walk_z - 2.0), (6.5, 0, walk_z + 36.0), (-6.5, 0, walk_z + 36.0)])
    if road:
        draw.polygon(road[0], fill=(12, 18, 24, 255))
    for zc in np.linspace(walk_z + 1.0, walk_z + 28.0, 10):
        pd = cam.project_poly([(-0.12, 0.01, float(zc)), (0.12, 0.01, float(zc)), (0.12, 0.01, float(zc) + 1.1), (-0.12, 0.01, float(zc) + 1.1)])
        if pd:
            draw.polygon(pd[0], fill=(42, 56, 62, 180))

    faces: list[Any] = []
    neons: list[tuple[float, float, float, float, float, tuple[int, int, int, int]]] = []
    rng_b = np.random.default_rng(202)
    for i in range(14):
        bz = walk_z + 2.0 + i * 2.6
        for s in (-1, 1):
            bh = float(rng_b.uniform(6.5, 12.0))
            bx = s * 6.8
            fog = math.exp(-(bz - walk_z) * 0.045)
            cf = (int(14 + 14 * fog), int(24 + 24 * fog), int(30 + 26 * fog), 255)
            cs = (int(10 + 12 * fog), int(18 + 20 * fog), int(24 + 22 * fog), 255)
            draw_3d_box(cam, faces, bx, bh * 0.5, bz, 3.2, bh, 2.3, cf, cs, cf, (8, 16, 20, 255))
            if i % 2 == 0:
                ncol = (255, 168, 68, 255) if (i + (1 if s > 0 else 0)) % 3 == 0 else ((55, 235, 195, 255) if i % 4 == 0 else (255, 92, 118, 255))
                neons.append((s * 4.5, 3.2 + (i % 3) * 1.1, bz, 0.65, 1.75, ncol))
    faces.sort(key=lambda f: f[0], reverse=True)
    for _, poly, col, outl in faces:
        draw.polygon(poly, fill=col, outline=outl)

    def _neon_fx(nd: ImageDraw.ImageDraw) -> None:
        for nx, ny, nz, nw, nh, col in neons:
            p_n = cam.project_poly([(nx, ny - nh / 2, nz - 0.1), (nx, ny + nh / 2, nz - 0.1), (nx, ny + nh / 2, nz + nw), (nx, ny - nh / 2, nz + nw)])
            if p_n:
                nd.polygon(p_n[0], fill=col)
            p_r = cam.project_poly([(nx * 0.62, 0.01, nz - 0.5), (nx * 0.88, 0.01, nz - 0.5), (nx * 0.88, 0.01, nz + 1.2), (nx * 0.62, 0.01, nz + 1.2)])
            if p_r:
                nd.polygon(p_r[0], fill=(col[0], col[1], col[2], 58))
        for k in range(3):
            car_z = walk_z + 6.0 + ((k * 9.5 + t * 4.2) % 24.0)
            car_x = 1.6 if k % 2 == 0 else -1.8
            col = (255, 72, 65, 230) if k % 2 == 0 else (255, 232, 180, 220)
            for dx in (-0.45, 0.45):
                pc = cam.project((car_x + dx, 0.65, car_z))
                if pc:
                    r = max(3, int(65 / max(1.5, pc[2])))
                    nd.ellipse([pc[0] - r, pc[1] - r, pc[0] + r, pc[1] + r], fill=col)
    img = composite_layer(img, _neon_fx, blur_radius=7)

    def _ripples(rd: ImageDraw.ImageDraw) -> None:
        rng_r = np.random.default_rng(303)
        for i in range(18):
            rx = float(rng_r.uniform(-3.2, 3.2))
            rz = walk_z + float(rng_r.uniform(0.5, 14.0))
            phase = (t * 1.4 + i * 0.37) % 1.0
            pr = cam.project((rx, 0.01, rz))
            if pr:
                rad = max(2, int((8 + phase * 36) / max(1.0, pr[2] * 0.35)))
                a = int(120 * (1.0 - phase))
                rd.ellipse([pr[0] - rad, pr[1] - rad * 0.32, pr[0] + rad, pr[1] + rad * 0.32], outline=(165, 225, 225, a), width=1)
    img = composite_layer(img, _ripples, blur_radius=0)

    # True 3D SDF BACK-VIEW character walking down the neon street!
    img = place_sdf_character_3d(
        img, cam, px=-0.30, py=0.0, pz=walk_z + 0.85, height=1.78,
        yaw=170, pitch=6, pose="walk", phase=t * 0.65, n_buckets=12,
        tint_rgb=(0.88, 1.06, 1.08),
    )

    def _rain(rd: ImageDraw.ImageDraw) -> None:
        rng_p = np.random.default_rng(777)
        for i in range(130):
            px = float(rng_p.random())
            py = float(rng_p.random())
            spd = 0.7 + (i % 4) * 0.35
            x = int((px * W - t * spd * 95) % (W + 60)) - 30
            y = int((py * H + t * spd * 420) % (H + 80)) - 40
            ln = int(14 + (i % 3) * 10)
            a = 55 + (i % 3) * 35
            rd.line([(x, y), (x - 4, y + ln)], fill=(185, 232, 230, a), width=1)
    img = composite_layer(img, _rain, blur_radius=0)
    return img


# ---------------------------------------------------------------------------
# SHOT 3 (30-45s): 50mm 侧面中景 · 24小时便利店外长椅 (真实 3D 侧面人物)
# ---------------------------------------------------------------------------
def render_shot_3_convenience_store(u: float, t: float) -> Image.Image:
    cam = Camera3D(
        eye=(-3.2 + u * 1.1, 1.28, -3.6 + u * 0.8),
        target=(0.35, 1.15, 2.2),
        fov_deg=48.0,
    )
    img = Image.new("RGBA", (W, H), (7, 14, 20, 255))
    draw = ImageDraw.Draw(img)

    gnd = cam.project_poly([(-12, 0, -5), (12, 0, -5), (12, 0, 22), (-12, 0, 22)])
    if gnd:
        draw.polygon(gnd[0], fill=(15, 22, 28, 255))

    faces: list[Any] = []
    draw_3d_box(cam, faces, 2.2, 2.2, 4.5, 6.2, 4.4, 3.6, (26, 34, 38, 255), (18, 24, 28, 255), (22, 28, 32, 255))
    draw_3d_box(cam, faces, 2.0, 1.65, 2.66, 5.2, 2.7, 0.08, (255, 214, 138, 255), (235, 185, 105, 255), (255, 228, 165, 255), (42, 34, 28, 255))
    draw_3d_box(cam, faces, 2.0, 3.25, 2.55, 5.6, 0.55, 0.35, (255, 185, 85, 255), (215, 135, 55, 255), (255, 215, 125, 255))
    draw_3d_box(cam, faces, 2.0, 2.95, 2.0, 5.6, 0.14, 1.5, (52, 68, 66, 255), (38, 52, 50, 255), (65, 82, 80, 255))
    draw_3d_box(cam, faces, 0.35, 0.28, 1.35, 1.9, 0.52, 0.62, (62, 68, 74, 255), (46, 52, 58, 255), (82, 88, 94, 255), (32, 36, 42, 255))
    faces.sort(key=lambda f: f[0], reverse=True)
    for _, poly, col, outl in faces:
        draw.polygon(poly, fill=col, outline=outl)

    for mx in [0.2, 1.4, 2.6, 3.8]:
        p1, p2 = cam.project((mx, 0.3, 2.60)), cam.project((mx, 2.98, 2.60))
        if p1 and p2:
            draw.line([(p1[0], p1[1]), (p2[0], p2[1])], fill=(45, 38, 34, 220), width=4)

    def _store_glow(gd: ImageDraw.ImageDraw) -> None:
        p_sp = cam.project_poly([(-0.6, 0.02, 2.6), (4.6, 0.02, 2.6), (5.5, 0.02, -1.5), (-1.8, 0.02, -1.5)])
        if p_sp:
            gd.polygon(p_sp[0], fill=(255, 185, 85, 85))
    img = composite_layer(img, _store_glow, blur_radius=18)

    # True 3D SDF side-profile character resting outside the glowing convenience store
    img = place_sdf_character_3d(
        img, cam, px=0.25, py=0.22, pz=1.32, height=1.52,
        yaw=-74, pitch=5, pose="idle", phase=t * 0.28, n_buckets=8,
        tint_rgb=(1.08, 1.00, 0.88),
    )

    def _steam(sd: ImageDraw.ImageDraw) -> None:
        for k in range(6):
            p = (k * 0.17 + t * 0.42) % 1.0
            sx = -0.08 + math.sin(p * 6.0 + k) * 0.14
            sy = 0.92 + p * 0.72
            ps = cam.project((sx, sy, 1.12))
            if ps:
                r = int(8 + p * 18)
                a = int(105 * (1.0 - p))
                sd.ellipse([ps[0] - r, ps[1] - r, ps[0] + r, ps[1] + r], fill=(245, 238, 225, a))
        for k in range(10):
            dx = -0.5 + k * 0.55
            dp = (t * 1.6 + k * 0.31) % 1.0
            p_d = cam.project((dx, 2.88 - dp * 2.85, 1.28))
            if p_d:
                sd.line([(p_d[0], p_d[1]), (p_d[0], p_d[1] + 12)], fill=(215, 235, 240, 150), width=1)
    img = composite_layer(img, _steam, blur_radius=4)

    def _rain3(rd: ImageDraw.ImageDraw) -> None:
        rng_p = np.random.default_rng(888)
        for i in range(95):
            x = int((float(rng_p.random()) * W - t * 65) % (W + 40)) - 20
            y = int((float(rng_p.random()) * H + t * 340) % (H + 60)) - 30
            rd.line([(x, y), (x - 3, y + 16)], fill=(180, 224, 226, 58), width=1)
    img = composite_layer(img, _rain3, blur_radius=0)
    return img


# ---------------------------------------------------------------------------
# SHOT 4 (45-60s): 24mm 低角度推进 · 老楼道与门缝暖光 (真实 3D 侧背人物)
# ---------------------------------------------------------------------------
def render_shot_4_hallway(u: float, t: float) -> Image.Image:
    cam = Camera3D(
        eye=(0.35 - u * 0.25, 0.76 + 0.03 * math.sin(t * 1.2), -2.4 + u * 3.8),
        target=(-0.18, 1.02, 12.5),
        fov_deg=66.0,
    )
    img = Image.new("RGBA", (W, H), (5, 12, 14, 255))
    draw = ImageDraw.Draw(img)

    cw, ch = 3.5, 3.05
    zs = np.linspace(21.0, 0.4, 22)
    for i in range(len(zs) - 1):
        z1, z0 = float(zs[i]), float(zs[i + 1])
        fog = math.exp(-z1 * 0.095)
        p_fl = cam.project_poly([(-cw / 2, 0, z0), (cw / 2, 0, z0), (cw / 2, 0, z1), (-cw / 2, 0, z1)])
        if p_fl:
            draw.polygon(p_fl[0], fill=(int(8 + 13 * fog), int(18 + 24 * fog), int(20 + 24 * fog), 255), outline=(14, 30, 32, 255))
        p_ce = cam.project_poly([(-cw / 2, ch, z0), (cw / 2, ch, z0), (cw / 2, ch, z1), (-cw / 2, ch, z1)])
        if p_ce:
            draw.polygon(p_ce[0], fill=(int(7 + 10 * fog), int(15 + 18 * fog), int(18 + 18 * fog), 255))
        for side in (-1, 1):
            x = side * cw / 2
            p_w = cam.project_poly([(x, 0, z0), (x, ch, z0), (x, ch, z1), (x, 0, z1)])
            if p_w:
                tint = 1.0 if side < 0 else 0.85
                draw.polygon(p_w[0], fill=(int((10 + 18 * fog) * tint), int((28 + 44 * fog) * tint), int((30 + 40 * fog) * tint), 255), outline=(6, 18, 20, 255))
            p_d = cam.project_poly([(x, 0, z0), (x, 1.22, z0), (x, 1.22, z1), (x, 0, z1)])
            if p_d:
                draw.polygon(p_d[0], fill=(int(8 + 15 * fog), int(34 + 46 * fog), int(32 + 40 * fog), 255), outline=(5, 16, 18, 255))

    for s in (-1, 1):
        p1, p2 = cam.project((s * (cw / 2 - 0.14), ch - 0.16, 0.5)), cam.project((s * (cw / 2 - 0.14), ch - 0.16, 20.5))
        if p1 and p2:
            draw.line([(p1[0], p1[1]), (p2[0], p2[1])], fill=(26, 48, 48, 255), width=5)

    door_x = -cw / 2 + 0.02
    p_door = cam.project_poly([(door_x, 0.0, 7.8), (door_x, 2.28, 7.8), (door_x, 2.28, 9.1), (door_x, 0.0, 9.1)])
    if p_door:
        draw.polygon(p_door[0], fill=(22, 26, 28, 255), outline=(78, 62, 46, 255))
    p_slit = cam.project_poly([(door_x, 0.0, 7.82), (door_x, 0.10, 7.82), (door_x, 0.10, 9.08), (door_x, 0.0, 9.08)])
    if p_slit:
        draw.polygon(p_slit[0], fill=(255, 222, 135, 255))
    p_knob = cam.project((door_x + 0.04, 1.02, 8.02))
    if p_knob:
        draw.ellipse([p_knob[0] - 4, p_knob[1] - 4, p_knob[0] + 4, p_knob[1] + 4], fill=(235, 190, 95, 255))

    for idx_b, zl in enumerate([3.6, 8.5, 13.4, 18.2]):
        fl = 0.55 if (idx_b == 2 and int(t * 10) % 17 == 0) else 1.0
        p_b = cam.project((0.0, ch - 0.08, zl))
        if p_b:
            r = max(3, int(36 / max(1.0, p_b[2])))
            col = (int(255 * fl), int(218 * fl), int(145 * fl), 255) if idx_b % 2 == 1 else (int(180 * fl), int(248 * fl), int(235 * fl), 255)
            draw.ellipse([p_b[0] - r, p_b[1] - r * 0.7, p_b[0] + r, p_b[1] + r * 0.7], fill=col)

    def _hall_glow(ld: ImageDraw.ImageDraw) -> None:
        p_sp1 = cam.project_poly([(door_x, 0.01, 7.8), (door_x, 0.01, 9.1), (1.35, 0.01, 10.2), (1.35, 0.01, 6.9)])
        if p_sp1:
            ld.polygon(p_sp1[0], fill=(255, 172, 65, 105))
        p_sp2 = cam.project_poly([(door_x, 0.01, 7.9), (door_x, 0.01, 9.0), (0.35, 0.01, 9.5), (0.35, 0.01, 7.5)])
        if p_sp2:
            ld.polygon(p_sp2[0], fill=(255, 220, 128, 155))
        for zl in [3.6, 8.5, 13.4]:
            pc = cam.project_poly([(-0.35, ch - 0.08, zl), (0.35, ch - 0.08, zl), (1.25, 0.0, zl), (-1.25, 0.0, zl)])
            if pc:
                ld.polygon(pc[0], fill=(115, 225, 205, 18))
    img = composite_layer(img, _hall_glow, blur_radius=15)

    # True 3D SDF 3/4-back character pausing in front of the glowing apartment door
    img = place_sdf_character_3d(
        img, cam, px=-0.94, py=0.0, pz=8.45, height=1.78,
        yaw=-118, pitch=4, pose="idle", phase=t * 0.28, n_buckets=8,
        tint_rgb=(1.08, 1.00, 0.88),
    )

    def _dust(dd: ImageDraw.ImageDraw) -> None:
        rng_d = np.random.default_rng(404)
        for i in range(42):
            dx = float(rng_d.uniform(-1.6, 1.2))
            dy = (float(rng_d.uniform(0.1, 2.4)) + t * 0.08) % 2.4
            dz = float(rng_d.uniform(4.5, 10.5))
            pd = cam.project((dx + math.sin(t * 0.8 + i) * 0.12, dy, dz))
            if pd:
                r = max(1, int(2 + (i % 3)))
                dd.ellipse([pd[0] - r, pd[1] - r, pd[0] + r, pd[1] + r], fill=(255, 228, 158, 155))
    img = composite_layer(img, _dust, blur_radius=0)
    return img


# ---------------------------------------------------------------------------
# SHOT 5 (60-75s): 35mm 室内逆光拉镜 · 推门见暖灯与热汤 (真实 3D 正侧人物步入暖光)
# ---------------------------------------------------------------------------
def render_shot_5_warm_home(u: float, t: float) -> Image.Image:
    cam = Camera3D(
        eye=(-0.35 - u * 0.35, 1.32, -2.4 - u * 1.35),
        target=(0.35, 1.18, 5.5),
        fov_deg=54.0,
    )
    img = Image.new("RGBA", (W, H), (22, 16, 12, 255))
    draw = ImageDraw.Draw(img)

    fl = cam.project_poly([(-5.5, 0, -4), (5.5, 0, -4), (5.5, 0, 7.5), (-5.5, 0, 7.5)])
    if fl:
        draw.polygon(fl[0], fill=(42, 28, 18, 255))
    bw = cam.project_poly([(-5.5, 0, 6.2), (5.5, 0, 6.2), (5.5, 3.6, 6.2), (-5.5, 3.6, 6.2)])
    if bw:
        draw.polygon(bw[0], fill=(54, 38, 24, 255))
    lw = cam.project_poly([(-3.8, 0, -4), (-3.8, 3.6, -4), (-3.8, 3.6, 6.2), (-3.8, 0, 6.2)])
    if lw:
        draw.polygon(lw[0], fill=(46, 32, 20, 255))

    door_open = min(1.0, u * 1.4)
    p_frame = cam.project_poly([(0.75, 0.0, 6.18), (2.25, 0.0, 6.18), (2.25, 2.38, 6.18), (0.75, 2.38, 6.18)])
    if p_frame:
        draw.polygon(p_frame[0], fill=(16, 48, 56, 255), outline=(34, 22, 14, 255))
    ang = math.radians(15.0 + door_open * 68.0)
    dx_tip = 0.75 + 1.48 * math.cos(ang)
    dz_tip = 6.18 - 1.48 * math.sin(ang)
    p_leaf = cam.project_poly([(0.75, 0.0, 6.18), (dx_tip, 0.0, dz_tip), (dx_tip, 2.36, dz_tip), (0.75, 2.36, 6.18)])
    if p_leaf:
        draw.polygon(p_leaf[0], fill=(38, 24, 16, 255), outline=(72, 48, 32, 255))

    # True 3D SDF character stepping from cool blue hallway into warm golden home!
    step_z = 6.0 - min(1.0, u * 1.2) * 1.4
    img = place_sdf_character_3d(
        img, cam, px=1.48, py=0.0, pz=step_z, height=1.78,
        yaw=22, pitch=5, pose="walk", phase=t * 0.48 if u < 0.78 else 0.0, n_buckets=10,
        tint_rgb=(1.12, 1.02, 0.86),
    )
    draw = ImageDraw.Draw(img)

    faces: list[Any] = []
    draw_3d_box(cam, faces, -1.05, 0.76, 1.35, 2.4, 0.10, 1.3, (96, 62, 34, 255), (74, 46, 24, 255), (122, 82, 46, 255), (48, 30, 16, 255))
    draw_3d_box(cam, faces, -2.05, 0.36, 0.85, 0.12, 0.72, 0.12, (64, 40, 22, 255), (50, 32, 18, 255), (78, 50, 28, 255))
    draw_3d_box(cam, faces, -0.05, 0.36, 0.85, 0.12, 0.72, 0.12, (64, 40, 22, 255), (50, 32, 18, 255), (78, 50, 28, 255))
    draw_3d_box(cam, faces, -1.48, 0.96, 1.35, 0.18, 0.30, 0.18, (185, 142, 72, 255), (145, 108, 52, 255), (215, 175, 96, 255))
    draw_3d_box(cam, faces, -1.48, 1.36, 1.35, 0.56, 0.48, 0.56, (255, 222, 142, 255), (242, 198, 112, 255), (255, 236, 175, 255), (195, 142, 68, 255))
    draw_3d_box(cam, faces, -0.58, 0.90, 1.25, 0.42, 0.18, 0.42, (165, 148, 128, 255), (132, 118, 102, 255), (235, 188, 112, 255), (96, 82, 68, 255))
    faces.sort(key=lambda f: f[0], reverse=True)
    for _, poly, col, outl in faces:
        draw.polygon(poly, fill=col, outline=outl)

    def _lamp_warmth(wd: ImageDraw.ImageDraw) -> None:
        pl = cam.project((-1.48, 1.32, 1.35))
        if pl:
            for r, a in [(380, 42), (240, 68), (130, 105)]:
                wd.ellipse([pl[0] - r, pl[1] - r, pl[0] + r, pl[1] + r], fill=(255, 188, 88, a))
        for k in range(7):
            p = (k * 0.15 + t * 0.38) % 1.0
            sx = -0.58 + math.sin(p * 5.5 + k) * 0.12
            sy = 1.02 + p * 0.85
            ps = cam.project((sx, sy, 1.25))
            if ps:
                r = int(10 + p * 22)
                a = int(115 * (1.0 - p))
                wd.ellipse([ps[0] - r, ps[1] - r, ps[0] + r, ps[1] + r], fill=(255, 244, 224, a))
    img = composite_layer(img, _lamp_warmth, blur_radius=12)

    def _home_dust(dd: ImageDraw.ImageDraw) -> None:
        rng_h = np.random.default_rng(505)
        for i in range(45):
            dx = float(rng_h.uniform(-2.2, 2.0))
            dy = (float(rng_h.uniform(0.3, 2.5)) + t * 0.07) % 2.5
            dz = float(rng_h.uniform(0.5, 4.5))
            pd = cam.project((dx + math.sin(t * 0.7 + i) * 0.1, dy, dz))
            if pd:
                r = max(1, int(2 + (i % 3)))
                dd.ellipse([pd[0] - r, pd[1] - r, pd[0] + r, pd[1] + r], fill=(255, 232, 170, 155))
    img = composite_layer(img, _home_dust, blur_radius=0)
    return img


CAPTIONS = [
    {"start": 0.6, "end": 5.2, "isTitle": True, "lines": ["成年人的崩溃", "都是静音的"]},
    {"start": 6.0, "end": 13.8, "lines": ["白天在人群里不动声色", "直到坐上空荡的末班地铁"]},
    {"start": 15.8, "end": 22.0, "lines": ["走出地铁口，外面正下着雨", "街灯把每个人的影子都拉得很长"]},
    {"start": 23.0, "end": 29.0, "lines": ["原来大家都在自己的雨里", "一边淋湿，一边赶路"]},
    {"start": 30.8, "end": 37.2, "lines": ["在便利店门口坐了十分钟", "捧着一杯刚买的热豆浆"]},
    {"start": 38.2, "end": 44.0, "lines": ["不哭不闹，只是安静地", "把那阵难过咽回心里"]},
    {"start": 45.8, "end": 52.2, "lines": ["走到家门口，手搭在门把上", "先深呼吸，把疲惫留在门外"]},
    {"start": 53.2, "end": 59.0, "lines": ["门缝里漏出来的那一束暖光", "是整座城市唯一不催你的地方"]},
    {"start": 60.8, "end": 67.8, "lines": ["生活很重，但推开门的那一刻", "你终于可以不用再撑着了"]},
    {"start": 68.6, "end": 73.8, "lines": ["今晚早点睡", "辛苦了，一直很努力的你"]},
]


def draw_subtitles(img: Image.Image, t: float, f_title: ImageFont.FreeTypeFont, f_sub: ImageFont.FreeTypeFont) -> Image.Image:
    active = None
    for c in CAPTIONS:
        if c["start"] <= t <= c["end"]:
            active = c
            break
    if not active:
        return img

    fade = 0.45
    alpha = 1.0
    if t - active["start"] < fade:
        alpha = max(0.0, (t - active["start"]) / fade)
    elif active["end"] - t < fade:
        alpha = max(0.0, (active["end"] - t) / fade)

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    scrim_h = 150
    for dy in range(scrim_h):
        a = int((dy / scrim_h) ** 1.4 * 145 * alpha)
        draw.line([(0, H - 36 - scrim_h + dy), (W, H - 36 - scrim_h + dy)], fill=(6, 9, 13, a))

    lines = active["lines"]
    is_title = bool(active.get("isTitle"))
    fnt = f_title if is_title else f_sub
    sizes = [draw.textbbox((0, 0), ln, font=fnt) for ln in lines]
    ws = [b[2] - b[0] for b in sizes]
    hs = [b[3] - b[1] for b in sizes]
    gap = 14 if is_title else 12
    total_h = sum(hs) + gap * max(0, len(lines) - 1)
    y_cur = (H // 2 - total_h // 2) if is_title else (H - 36 - 42 - total_h)

    ta, sa = int(248 * alpha), int(195 * alpha)
    color = (255, 240, 205, ta) if is_title else (248, 246, 240, ta)
    for ln, lw, lh in zip(lines, ws, hs):
        x = (W - lw) // 2
        for dx, dy in ((0, 2), (2, 2), (-1, 1)):
            draw.text((x + dx, y_cur + dy), ln, font=fnt, fill=(0, 0, 0, sa))
        draw.text((x, y_cur), ln, font=fnt, fill=color)
        y_cur += lh + gap

    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def render_covers(hero_rgb: Image.Image) -> None:
    specs = [
        ("cover.png", 1080, 1440),
        ("cover_3x4.png", 1080, 1440),
        ("cover_shipinhao_3x4.png", 1080, 1440),
        ("cover_shipinhao_6x7.png", 1080, 1260),
        ("cover_shipinhao_4x3.png", 1440, 1080),
        ("cover_16x9.png", 1280, 720),
    ]
    title_lines = ["成年人的崩溃", "都是静音的"]
    subtitle = "推开门的那一刻，才敢卸下防备"
    hero_clean = hero_rgb.crop((0, 36, hero_rgb.width, hero_rgb.height - 36))
    for fname, cw, ch in specs:
        sc = max(cw / hero_clean.width, ch / hero_clean.height)
        im = hero_clean.resize((int(round(hero_clean.width * sc)), int(round(hero_clean.height * sc))), Image.Resampling.LANCZOS)
        x0, y0 = (im.width - cw) // 2, (im.height - ch) // 2
        im = ImageEnhance.Contrast(im.crop((x0, y0, x0 + cw, y0 + ch))).enhance(1.06)

        ov = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        grad_h = int(ch * 0.48)
        for dy in range(grad_h):
            d.line([(0, ch - grad_h + dy), (cw, ch - grad_h + dy)], fill=(6, 9, 14, int((dy / grad_h) ** 1.5 * 215)))

        ts = max(44, int(min(cw, ch) * 0.088))
        ss = max(24, int(min(cw, ch) * 0.038))
        ft, fs = load_font(ts), load_font(ss)
        y_pos = int(ch * (0.56 if cw > ch else 0.64))
        for ln in title_lines:
            bb = d.textbbox((0, 0), ln, font=ft)
            lw, lh = bb[2] - bb[0], bb[3] - bb[1]
            x = (cw - lw) // 2
            d.text((x + 3, y_pos + 3), ln, font=ft, fill=(0, 0, 0, 215))
            d.text((x, y_pos), ln, font=ft, fill=(255, 242, 210, 252))
            y_pos += lh + int(ts * 0.24)
        bb = d.textbbox((0, 0), subtitle, font=fs)
        x = (cw - (bb[2] - bb[0])) // 2
        d.text((x + 2, y_pos + 16), subtitle, font=fs, fill=(0, 0, 0, 195))
        d.text((x, y_pos + 14), subtitle, font=fs, fill=(215, 226, 234, 238))
        Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB").save(OUT_DIR / fname, quality=94)
        print(f"  [COVER OK] {fname}", flush=True)


def clear_workbench_cache() -> None:
    if WORKBENCH_CACHE_DIR.is_dir():
        for p in WORKBENCH_CACHE_DIR.glob("summary_cache.sqlite3*"):
            try:
                p.unlink()
            except Exception:
                pass


SHOT_FNS = [
    render_shot_1_subway,
    render_shot_2_rainy_street,
    render_shot_3_convenience_store,
    render_shot_4_hallway,
    render_shot_5_warm_home,
]
SHOT_DUR = 15.0
FADE_SEC = 0.85


def render_frame_at(fi: int, f_title: ImageFont.FreeTypeFont, f_sub: ImageFont.FreeTypeFont) -> Image.Image:
    t = fi / FPS
    idx = min(len(SHOT_FNS) - 1, int(t // SHOT_DUR))
    local_t = t - idx * SHOT_DUR
    u = max(0.0, min(1.0, local_t / SHOT_DUR))
    raw = SHOT_FNS[idx](u, t)

    if idx + 1 < len(SHOT_FNS) and (SHOT_DUR - local_t) < FADE_SEC:
        blend = 1.0 - (SHOT_DUR - local_t) / FADE_SEC
        blend = blend * blend * (3.0 - 2.0 * blend)
        nxt = SHOT_FNS[idx + 1](0.0, t)
        raw = Image.blend(raw, nxt, blend)

    fin = post_cinema(raw, fi)
    if t < 1.0:
        fin = Image.fromarray((np.asarray(fin, dtype=np.float32) * t).astype(np.uint8))
    elif TOTAL_SEC - t < 1.4:
        fin = Image.fromarray((np.asarray(fin, dtype=np.float32) * max(0.0, (TOTAL_SEC - t) / 1.4)).astype(np.uint8))
    return draw_subtitles(fin, t, f_title, f_sub)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    prebake_3d_character_sprites()

    mp4_path = OUT_DIR / f"{SLUG}.mp4"
    f_title = load_font(46)
    f_sub = load_font(34)

    env = os.environ.copy()
    env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-", "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(mp4_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    assert proc.stdin is not None

    print(f"=== Rendering {SLUG} (75.0s, True 3D SDF Character + 5 3D Shots, silent) ===", flush=True)
    hero_img: Image.Image | None = None
    for fi in range(TOTAL_FRAMES):
        frame = render_frame_at(fi, f_title, f_sub)
        proc.stdin.write(frame.tobytes())
        if fi == int(52.0 * FPS):
            hero_img = post_cinema(render_shot_4_hallway(0.47, 52.0), fi)
        if (fi + 1) % (FPS * 15) == 0:
            print(f"  progress: {fi + 1}/{TOTAL_FRAMES} frames ({(fi + 1) / FPS:.1f}s)", flush=True)

    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg error:\n{err[-600:]}")

    if hero_img is not None:
        render_covers(hero_img)
    clear_workbench_cache()
    mb = mp4_path.stat().st_size / (1024 * 1024)
    print(f"=== DONE: {mp4_path} ({mb:.2f} MB, 75.0s, silent) ===", flush=True)


if __name__ == "__main__":
    main()
