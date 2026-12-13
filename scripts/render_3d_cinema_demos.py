#!/opt/homebrew/bin/python3.13
"""
100% Local Zero-API 3D Spatial Cinematography Engine (Pure Python + NumPy + Pillow).

Uses a real 3D perspective camera (eye, target, up, FOV), 3D world-space geometry,
depth-sorted 3D polygons, true alpha-composited volumetric light shafts, wet floor
reflections, optical bloom/halation, depth-of-field / tilt-shift blur, and 35mm film grain.

Outputs:
  out/_style_demos_v3_local3d/
    01_subway_corridor_24mm.png
    02_green_train_50mm.png
    03_tiltshift_home_45deg.png
    04_rooftop_dusk_28mm.png
    05_underground_roots_cutaway.png
    00_all_5_local3d_grid.png
    00_all_5_local3d_reel.mp4  (15s animated 3D camera motion preview, 30fps, silent)
"""
from __future__ import annotations

import math
import os
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
OUT_DIR = ROOT / "out" / "_style_demos_v3_local3d"
W, H = 1280, 720
FPS = 30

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
# Real 3D Perspective Camera (LookAt + Pinhole Projection, +X right, +Y up, +Z forward)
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
        if z <= 0.15:
            return None
        x = float(np.dot(v, self.right))
        y = float(np.dot(v, self.up))
        sx = W * 0.5 + (x / z) * self.f
        sy = H * 0.5 - (y / z) * self.f
        return sx, sy, z

    def project_poly(self, pts: list[tuple[float, float, float]]) -> tuple[list[tuple[float, float]], float] | None:
        out = []
        zs = []
        for p in pts:
            pr = self.project(p)
            if pr is None:
                return None
            out.append((pr[0], pr[1]))
            zs.append(pr[2])
        return out, sum(zs) / len(zs)


def composite_glow_layer(base: Image.Image, draw_fn, blur_radius: int = 0) -> Image.Image:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ldraw = ImageDraw.Draw(layer)
    draw_fn(ldraw)
    if blur_radius > 0:
        layer = layer.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    return Image.alpha_composite(base, layer)


def add_bloom(img: Image.Image, threshold: int = 165, radius: int = 18, strength: float = 0.65) -> Image.Image:
    arr = np.asarray(img, dtype=np.float32)
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    mask = np.clip((lum - threshold) / max(1.0, 255.0 - threshold), 0.0, 1.0)[:, :, None]
    bright = Image.fromarray(np.clip(arr * mask, 0, 255).astype(np.uint8))
    glow = bright.filter(ImageFilter.GaussianBlur(radius=radius))
    out = np.clip(arr + np.asarray(glow, dtype=np.float32) * strength, 0, 255).astype(np.uint8)
    return Image.fromarray(out)


def add_film_finish(img: Image.Image, grain_amp: float = 3.2, vignette_str: float = 0.36, seed: int = 1) -> Image.Image:
    arr = np.asarray(img, dtype=np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx - W * 0.5) / (W * 0.5)
    ny = (yy - H * 0.5) / (H * 0.5)
    r = np.sqrt(nx * nx + ny * ny)
    vig = 1.0 - vignette_str * np.clip((r - 0.52) / 0.85, 0.0, 1.0) ** 1.7
    arr *= vig[:, :, None]

    rng = np.random.default_rng(seed)
    g = rng.normal(0.0, grain_amp, (H // 2, W // 2, 1)).astype(np.float32)
    g = np.repeat(np.repeat(g, 2, axis=0), 2, axis=1)
    arr = np.clip(arr + g, 0, 255)
    return Image.fromarray(arr.astype(np.uint8))


def draw_3d_box(
    cam: Camera3D,
    faces_buf: list[tuple[float, list[tuple[float, float]], tuple[int, int, int, int], tuple[int, int, int, int] | None]],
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
    quads = [
        ([v[0], v[1], v[2], v[3]], col_front),
        ([v[4], v[5], v[6], v[7]], col_front),
        ([v[0], v[4], v[7], v[3]], col_side),
        ([v[1], v[5], v[6], v[2]], col_side),
        ([v[3], v[2], v[6], v[7]], col_top),
    ]
    for pts, col in quads:
        pr = cam.project_poly(pts)
        if pr is not None:
            faces_buf.append((pr[1], pr[0], col, outline))


def draw_rimlit_person_3d(
    img: Image.Image,
    cam: Camera3D,
    px: float, py: float, pz: float,
    height: float = 1.72,
    body_col: tuple[int, int, int, int] = (14, 18, 24, 255),
    rim_col: tuple[int, int, int, int] = (255, 200, 120, 220),
    rim_side: int = 1,
) -> Image.Image:
    p_foot = cam.project((px, py, pz))
    p_head = cam.project((px, py + height, pz))
    if p_foot is None or p_head is None:
        return img
    fx, fy, _ = p_foot
    hx, hy, _ = p_head
    sh = abs(fy - hy)
    if sh < 8:
        return img

    # Soft cast shadow on separate composited layer
    def _shadow(d: ImageDraw.ImageDraw) -> None:
        sw = sh * 0.38
        d.ellipse([fx - sw, fy - sh * 0.035, fx + sw * 1.1, fy + sh * 0.045], fill=(4, 6, 10, 145))

    img = composite_glow_layer(img, _shadow, blur_radius=max(2, int(sh * 0.02)))

    def _body(d: ImageDraw.ImageDraw) -> None:
        sh_y = hy + sh * 0.21
        waist_y = hy + sh * 0.56
        hem_y = hy + sh * 0.84
        w_sh = sh * 0.145
        w_hem = sh * 0.165

        leg_w = max(2, int(sh * 0.040))
        d.rectangle([fx - w_sh * 0.42 - leg_w // 2, hem_y - 4, fx - w_sh * 0.42 + leg_w // 2, fy], fill=body_col)
        d.rectangle([fx + w_sh * 0.36 - leg_w // 2, hem_y - 4, fx + w_sh * 0.36 + leg_w // 2, fy], fill=body_col)

        coat = [
            (fx - w_sh, sh_y + sh * 0.03),
            (fx - w_sh * 0.55, sh_y - sh * 0.02),
            (fx + w_sh * 0.55, sh_y - sh * 0.02),
            (fx + w_sh, sh_y + sh * 0.03),
            (fx + w_hem * 0.92, waist_y),
            (fx + w_hem, hem_y),
            (fx - w_hem, hem_y),
            (fx - w_hem * 0.92, waist_y),
        ]
        d.polygon(coat, fill=body_col)

        hr = sh * 0.080
        hcy = hy + hr * 1.15
        d.ellipse([fx - hr, hcy - hr, fx + hr, hcy + hr], fill=body_col)

        rx = rim_side
        rim_pts = [
            (fx + rx * w_sh * 0.55, sh_y - sh * 0.02),
            (fx + rx * w_sh, sh_y + sh * 0.03),
            (fx + rx * w_hem * 0.95, waist_y),
            (fx + rx * w_hem, hem_y),
        ]
        d.line(rim_pts, fill=rim_col, width=max(2, int(sh * 0.016)))
        d.arc([fx - hr, hcy - hr, fx + hr, hcy + hr], start=-70 if rx > 0 else 110, end=70 if rx > 0 else 250, fill=rim_col, width=max(2, int(sh * 0.014)))

    return composite_glow_layer(img, _body, blur_radius=0)


# ---------------------------------------------------------------------------
# SCENE 1: 王家卫暗夜走廊 (24mm 低角度推进 + 柔和体积光束 + 湿滑地面倒影 + 门缝暖光)
# ---------------------------------------------------------------------------
def render_scene_1_corridor(t: float) -> Image.Image:
    cam = Camera3D(
        eye=(0.35 - 0.16 * math.sin(t * 0.6), 0.72 + 0.04 * math.sin(t * 1.1), -2.2 + t * 0.55),
        target=(-0.08, 1.05, 14.0),
        fov_deg=68.0,
    )
    img = Image.new("RGBA", (W, H), (5, 12, 14, 255))
    draw = ImageDraw.Draw(img)

    corridor_w = 3.6
    corridor_h = 3.1
    z_slices = np.linspace(22.0, 0.5, 22)
    for i in range(len(z_slices) - 1):
        z1, z0 = float(z_slices[i]), float(z_slices[i + 1])
        fog = math.exp(-z1 * 0.095)
        p_fl = cam.project_poly([(-corridor_w / 2, 0, z0), (corridor_w / 2, 0, z0), (corridor_w / 2, 0, z1), (-corridor_w / 2, 0, z1)])
        if p_fl:
            c = (int(8 + 12 * fog), int(18 + 24 * fog), int(20 + 24 * fog), 255)
            draw.polygon(p_fl[0], fill=c, outline=(14, 30, 32, 255))
        p_ce = cam.project_poly([(-corridor_w / 2, corridor_h, z0), (corridor_w / 2, corridor_h, z0), (corridor_w / 2, corridor_h, z1), (-corridor_w / 2, corridor_h, z1)])
        if p_ce:
            c = (int(6 + 9 * fog), int(15 + 18 * fog), int(18 + 18 * fog), 255)
            draw.polygon(p_ce[0], fill=c)
        for side in (-1, 1):
            x = side * corridor_w / 2
            p_w = cam.project_poly([(x, 0, z0), (x, corridor_h, z0), (x, corridor_h, z1), (x, 0, z1)])
            if p_w:
                tint = 1.0 if side < 0 else 0.85
                c = (int((10 + 18 * fog) * tint), int((28 + 44 * fog) * tint), int((30 + 40 * fog) * tint), 255)
                draw.polygon(p_w[0], fill=c, outline=(6, 18, 20, 255))
            p_d = cam.project_poly([(x, 0, z0), (x, 1.22, z0), (x, 1.22, z1), (x, 0, z1)])
            if p_d:
                c = (int(8 + 15 * fog), int(34 + 46 * fog), int(32 + 40 * fog), 255)
                draw.polygon(p_d[0], fill=c, outline=(5, 16, 18, 255))

    # Left apartment doorway + warm amber slit
    door_x = -corridor_w / 2 + 0.02
    p_door = cam.project_poly([(door_x, 0.0, 7.8), (door_x, 2.28, 7.8), (door_x, 2.28, 9.1), (door_x, 0.0, 9.1)])
    if p_door:
        draw.polygon(p_door[0], fill=(22, 26, 28, 255), outline=(72, 58, 44, 255))
    p_slit = cam.project_poly([(door_x, 0.0, 7.82), (door_x, 0.09, 7.82), (door_x, 0.09, 9.08), (door_x, 0.0, 9.08)])
    if p_slit:
        draw.polygon(p_slit[0], fill=(255, 215, 125, 255))

    # Distant warm exit door glow
    p_end = cam.project_poly([(-0.85, 0.0, 21.8), (0.85, 0.0, 21.8), (0.85, 2.35, 21.8), (-0.85, 2.35, 21.8)])
    if p_end:
        draw.polygon(p_end[0], fill=(255, 172, 78, 255))

    # Overhead ceiling fluorescent tubes
    for zl in [3.5, 7.5, 11.5, 15.5, 19.5]:
        p_lt = cam.project_poly([(-0.42, corridor_h - 0.03, zl - 0.55), (0.42, corridor_h - 0.03, zl - 0.55), (0.42, corridor_h - 0.03, zl + 0.55), (-0.42, corridor_h - 0.03, zl + 0.55)])
        if p_lt:
            draw.polygon(p_lt[0], fill=(195, 255, 240, 255))

    # Soft alpha-composited volumetric light cones & wet floor reflections!
    def _volumetric(ld: ImageDraw.ImageDraw) -> None:
        for zl in [3.5, 7.5, 11.5, 15.5]:
            p_cone = cam.project_poly([(-0.45, corridor_h - 0.05, zl), (0.45, corridor_h - 0.05, zl), (1.35, 0.0, zl), (-1.35, 0.0, zl)])
            if p_cone:
                ld.polygon(p_cone[0], fill=(95, 225, 205, 24))
            p_ref = cam.project_poly([(-0.55, 0.01, zl - 0.75), (0.55, 0.01, zl - 0.75), (0.55, 0.01, zl + 0.75), (-0.55, 0.01, zl + 0.75)])
            if p_ref:
                ld.polygon(p_ref[0], fill=(115, 235, 215, 42))
        # Warm golden light fan spilling from under the apartment door across the wet floor
        p_sp1 = cam.project_poly([(door_x, 0.01, 7.8), (door_x, 0.01, 9.1), (1.15, 0.01, 10.0), (1.15, 0.01, 7.1)])
        if p_sp1:
            ld.polygon(p_sp1[0], fill=(255, 168, 62, 95))
        p_sp2 = cam.project_poly([(door_x, 0.01, 7.9), (door_x, 0.01, 9.0), (0.25, 0.01, 9.4), (0.25, 0.01, 7.6)])
        if p_sp2:
            ld.polygon(p_sp2[0], fill=(255, 215, 118, 145))

    img = composite_glow_layer(img, _volumetric, blur_radius=14)

    # Rim-lit lone person pausing at the warm door
    img = draw_rimlit_person_3d(img, cam, px=-0.95, py=0.0, pz=8.45, height=1.74, body_col=(10, 14, 18, 255), rim_col=(255, 205, 112, 240), rim_side=-1)

    # Shallow-DOF foreground vertical chrome handrail on right
    def _fg_pole(fd: ImageDraw.ImageDraw) -> None:
        p1 = cam.project((1.12, 0.0, 0.9 + t * 0.55))
        p2 = cam.project((1.12, 3.1, 0.9 + t * 0.55))
        if p1 and p2:
            fd.line([(p1[0], p1[1]), (p2[0], p2[1])], fill=(45, 72, 72, 235), width=26)
            fd.line([(p1[0] - 5, p1[1]), (p2[0] - 5, p2[1])], fill=(195, 240, 235, 175), width=6)

    img = composite_glow_layer(img, _fg_pole, blur_radius=4)

    rgb = add_bloom(img.convert("RGB"), threshold=155, radius=20, strength=0.68)
    return add_film_finish(rgb, grain_amp=4.0, vignette_str=0.40, seed=int(t * 30) + 11)


# ---------------------------------------------------------------------------
# SCENE 2: 复古绿皮夜车 (50mm 车厢纵深透视 + 窗外流光 + 柔和暖黄顶灯)
# ---------------------------------------------------------------------------
def render_scene_2_green_train(t: float) -> Image.Image:
    sway_x = 0.05 * math.sin(t * 2.1)
    sway_y = 0.025 * math.cos(t * 4.2)
    cam = Camera3D(
        eye=(sway_x, 1.38 + sway_y, -0.8 + t * 0.32),
        target=(0.0, 1.25, 16.0),
        fov_deg=46.0,
    )
    img = Image.new("RGBA", (W, H), (8, 16, 15, 255))
    draw = ImageDraw.Draw(img)

    tw, th = 2.9, 2.75
    zs = np.linspace(18.0, 0.2, 20)
    for i in range(len(zs) - 1):
        z1, z0 = float(zs[i]), float(zs[i + 1])
        fog = math.exp(-z1 * 0.085)
        p_fl = cam.project_poly([(-tw / 2, 0, z0), (tw / 2, 0, z0), (tw / 2, 0, z1), (-tw / 2, 0, z1)])
        if p_fl:
            draw.polygon(p_fl[0], fill=(int(18 + 20 * fog), int(26 + 24 * fog), int(22 + 16 * fog), 255))
        p_ce = cam.project_poly([(-tw / 2, th, z0), (tw / 2, th, z0), (tw / 2, th, z1), (-tw / 2, th, z1)])
        if p_ce:
            draw.polygon(p_ce[0], fill=(int(28 + 36 * fog), int(44 + 42 * fog), int(36 + 32 * fog), 255))
        for s in (-1, 1):
            x = s * tw / 2
            p_w = cam.project_poly([(x, 0, z0), (x, th, z0), (x, th, z1), (x, 0, z1)])
            if p_w:
                draw.polygon(p_w[0], fill=(int(14 + 26 * fog), int(38 + 46 * fog), int(30 + 34 * fog), 255), outline=(8, 22, 18, 255))

    # Night windows with rushing city bokeh lights outside
    for zw in [2.2, 5.0, 7.8, 10.6, 13.4]:
        for s in (-1, 1):
            x = s * (tw / 2 - 0.02)
            p_win = cam.project_poly([(x, 0.95, zw - 0.85), (x, 2.05, zw - 0.85), (x, 2.05, zw + 0.85), (x, 0.95, zw + 0.85)])
            if p_win:
                draw.polygon(p_win[0], fill=(8, 15, 30, 255), outline=(44, 66, 54, 255))
                for k in range(3):
                    lz = zw - 0.7 + ((k * 0.65 - t * 2.6) % 1.4)
                    ly = 1.25 + (k % 2) * 0.38
                    pl = cam.project((x, ly, lz))
                    if pl:
                        rad = max(3, int(36 / max(1.0, pl[2])))
                        col = (255, 195, 95, 255) if (k + int(zw)) % 2 == 0 else (120, 210, 255, 255)
                        draw.ellipse([pl[0] - rad * 2.4, pl[1] - rad * 0.6, pl[0] + rad * 2.4, pl[1] + rad * 0.6], fill=col)

    # 3D Facing green leather bench seats + wooden tables
    faces: list[Any] = []
    for zb in [12.5, 9.7, 6.9, 4.1, 1.8]:
        for s in (-1, 1):
            bx = s * 0.92
            draw_3d_box(cam, faces, bx, 0.45, zb, 0.95, 0.90, 0.48, (22, 64, 48, 255), (14, 44, 34, 255), (34, 88, 64, 255), (10, 30, 22, 255))
            draw_3d_box(cam, faces, s * 1.12, 0.76, zb + 0.72, 0.55, 0.06, 0.52, (98, 68, 42, 255), (72, 48, 30, 255), (125, 88, 52, 255))
    faces.sort(key=lambda f: f[0], reverse=True)
    for _, poly, col, outl in faces:
        draw.polygon(poly, fill=col, outline=outl)

    # Overhead warm tungsten globes
    for zl in [3.2, 6.4, 9.6, 12.8, 16.0]:
        pg = cam.project((0.0, th - 0.12, zl))
        if pg:
            r = max(4, int(52 / max(1.0, pg[2])))
            draw.ellipse([pg[0] - r, pg[1] - r * 0.65, pg[0] + r, pg[1] + r * 0.65], fill=(255, 232, 165, 255))

    # Soft alpha-composited warm volumetric light pools down the aisle!
    def _train_lights(ld: ImageDraw.ImageDraw) -> None:
        for zl in [3.2, 6.4, 9.6, 12.8]:
            p_cone = cam.project_poly([(-0.28, th - 0.12, zl), (0.28, th - 0.12, zl), (1.35, 0.0, zl), (-1.35, 0.0, zl)])
            if p_cone:
                ld.polygon(p_cone[0], fill=(255, 200, 108, 26))
            p_pool = cam.project_poly([(-0.85, 0.02, zl - 0.9), (0.85, 0.02, zl - 0.9), (0.85, 0.02, zl + 0.9), (-0.85, 0.02, zl + 0.9)])
            if p_pool:
                ld.polygon(p_pool[0], fill=(255, 195, 95, 36))

    img = composite_glow_layer(img, _train_lights, blur_radius=18)

    # Two silhouettes standing in the warm-lit aisle
    img = draw_rimlit_person_3d(img, cam, px=-0.42, py=0.0, pz=7.1, height=1.68, body_col=(14, 18, 20, 255), rim_col=(255, 215, 130, 235), rim_side=1)
    img = draw_rimlit_person_3d(img, cam, px=0.42, py=0.0, pz=7.45, height=1.62, body_col=(16, 20, 24, 255), rim_col=(255, 215, 130, 235), rim_side=-1)

    rgb = add_bloom(img.convert("RGB"), threshold=165, radius=22, strength=0.72)
    return add_film_finish(rgb, grain_amp=4.2, vignette_str=0.42, seed=int(t * 30) + 22)


# ---------------------------------------------------------------------------
# SCENE 3: 45° 移轴微缩老屋 (手作暖光 + 真实 45° 俯角移轴光学浅景深)
# ---------------------------------------------------------------------------
def render_scene_3_tiltshift_home(t: float) -> Image.Image:
    ang = math.radians(32.0 - t * 4.2)
    dist = 13.5
    cam = Camera3D(
        eye=(dist * math.sin(ang), 8.2, -dist * math.cos(ang)),
        target=(0.0, 1.0, 0.5),
        fov_deg=38.0,
    )
    img = Image.new("RGBA", (W, H), (22, 26, 40, 255))
    draw = ImageDraw.Draw(img)

    for y in range(H):
        u = y / H
        r = int(20 + 28 * (u ** 1.4))
        g = int(24 + 26 * (u ** 1.3))
        b = int(44 + 20 * (1.0 - u))
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

    ground_poly = cam.project_poly([(-10, 0, -8), (10, 0, -8), (10, 0, 12), (-10, 0, 12)])
    if ground_poly:
        draw.polygon(ground_poly[0], fill=(42, 50, 56, 255))

    # Winding stone road
    for i in range(12):
        z0 = -6.0 + i * 1.4
        z1 = z0 + 1.45
        x0 = 1.8 + 1.1 * math.sin(z0 * 0.35)
        x1 = 1.8 + 1.1 * math.sin(z1 * 0.35)
        pr = cam.project_poly([(x0 - 0.85, 0.02, z0), (x0 + 0.85, 0.02, z0), (x1 + 0.85, 0.02, z1), (x1 - 0.85, 0.02, z1)])
        if pr:
            draw.polygon(pr[0], fill=(58, 62, 72, 255), outline=(48, 52, 60, 255))

    # Soft warm porch light spill on cobblestone courtyard
    def _porch_spill(ld: ImageDraw.ImageDraw) -> None:
        p_sp = cam.project_poly([(-1.0, 0.03, -1.2), (0.5, 0.03, -1.2), (1.6, 0.03, -4.6), (-1.9, 0.03, -4.6)])
        if p_sp:
            ld.polygon(p_sp[0], fill=(255, 192, 92, 115))

    img = composite_glow_layer(img, _porch_spill, blur_radius=12)
    draw = ImageDraw.Draw(img)

    faces: list[Any] = []
    # Main plaster house body
    draw_3d_box(cam, faces, -0.5, 1.25, 0.5, 4.2, 2.5, 3.2, (205, 184, 154, 255), (165, 145, 120, 255), (185, 166, 140, 255), (95, 78, 62, 255))
    # Chimney
    draw_3d_box(cam, faces, 0.8, 3.2, 0.9, 0.55, 1.6, 0.55, (148, 92, 72, 255), (118, 72, 56, 255), (165, 108, 86, 255))
    # Low courtyard wall
    draw_3d_box(cam, faces, -2.9, 0.42, -1.8, 0.35, 0.84, 3.0, (125, 118, 110, 255), (105, 98, 92, 255), (148, 142, 134, 255))
    # Glowing recessed doorway & warm windows with dark timber frames
    draw_3d_box(cam, faces, -0.45, 0.85, -1.14, 0.95, 1.65, 0.08, (255, 208, 112, 255), (235, 175, 85, 255), (255, 220, 140, 255), (92, 62, 38, 255))
    draw_3d_box(cam, faces, -1.75, 1.35, -1.14, 0.85, 0.85, 0.08, (255, 218, 128, 255), (230, 180, 90, 255), (255, 230, 150, 255), (92, 62, 38, 255))
    draw_3d_box(cam, faces, 0.85, 1.35, -1.14, 0.85, 0.85, 0.08, (255, 218, 128, 255), (230, 180, 90, 255), (255, 230, 150, 255), (92, 62, 38, 255))

    # Miniature trees
    for tx, tz, th_scale in [(-4.2, 1.5, 1.2), (-3.8, -0.8, 0.95), (3.8, 2.2, 1.3), (4.4, 0.2, 1.0)]:
        draw_3d_box(cam, faces, tx, 0.45, tz, 0.28, 0.9, 0.28, (88, 62, 46, 255), (68, 48, 36, 255), (96, 70, 52, 255))
        draw_3d_box(cam, faces, tx, 1.25 * th_scale, tz, 1.35 * th_scale, 0.85, 1.35 * th_scale, (46, 86, 66, 255), (34, 68, 52, 255), (62, 108, 82, 255))
        draw_3d_box(cam, faces, tx, 1.95 * th_scale, tz, 0.85 * th_scale, 0.72, 0.85 * th_scale, (56, 98, 76, 255), (42, 78, 60, 255), (74, 120, 92, 255))

    # Tiny departing car on winding road
    cz = -3.8 - t * 0.42
    cx = 1.8 + 1.1 * math.sin(cz * 0.35)
    draw_3d_box(cam, faces, cx, 0.35, cz, 0.85, 0.55, 1.55, (185, 192, 204, 255), (145, 152, 166, 255), (210, 218, 228, 255))

    faces.sort(key=lambda f: f[0], reverse=True)
    for _, poly, col, outl in faces:
        draw.polygon(poly, fill=col, outline=outl)

    # Pitched terracotta roof
    roof_f = cam.project_poly([(-2.85, 2.45, -1.35), (1.85, 2.45, -1.35), (1.85, 3.85, 0.5), (-2.85, 3.85, 0.5)])
    roof_b = cam.project_poly([(-2.85, 2.45, 2.35), (1.85, 2.45, 2.35), (1.85, 3.85, 0.5), (-2.85, 3.85, 0.5)])
    if roof_b:
        draw.polygon(roof_b[0], fill=(125, 68, 52, 255), outline=(85, 44, 34, 255))
    if roof_f:
        draw.polygon(roof_f[0], fill=(168, 88, 64, 255), outline=(105, 54, 40, 255))

    # Soft chimney smoke puffs
    def _smoke(sd: ImageDraw.ImageDraw) -> None:
        for k in range(5):
            u = (k * 0.22 + t * 0.28) % 1.0
            ps = cam.project((0.8 + u * 0.9, 4.1 + u * 2.2, 0.9 + math.sin(u * 5) * 0.25))
            if ps:
                r = int(14 + u * 26)
                a = int(125 * (1.0 - u))
                sd.ellipse([ps[0] - r, ps[1] - r, ps[0] + r, ps[1] + r], fill=(225, 228, 238, a))

    img = composite_glow_layer(img, _smoke, blur_radius=8)

    # Parent figure standing at the warm doorway
    img = draw_rimlit_person_3d(img, cam, px=-0.45, py=0.02, pz=-1.65, height=1.35, body_col=(34, 28, 26, 255), rim_col=(255, 220, 130, 240), rim_side=1)

    # Car red taillights
    draw = ImageDraw.Draw(img)
    for dx in (-0.25, 0.25):
        pt = cam.project((cx + dx, 0.35, cz + 0.78))
        if pt:
            draw.ellipse([pt[0] - 6, pt[1] - 4, pt[0] + 6, pt[1] + 4], fill=(255, 70, 60, 255))

    rgb = add_bloom(img.convert("RGB"), threshold=170, radius=18, strength=0.68)

    # Optical tilt-shift DOF blur
    blurred = rgb.filter(ImageFilter.GaussianBlur(radius=7))
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None, None]
    sharp_mask = np.exp(-((yy - 0.52) / 0.24) ** 2)
    comp = np.asarray(rgb, dtype=np.float32) * sharp_mask + np.asarray(blurred, dtype=np.float32) * (1.0 - sharp_mask)
    return add_film_finish(Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8)), grain_amp=2.4, vignette_str=0.30, seed=int(t * 30) + 33)


# ---------------------------------------------------------------------------
# SCENE 4: 新海诚暮色天台逆光 (28mm 天台大景深 + 柔和晚霞云层 + 城市万家灯火)
# ---------------------------------------------------------------------------
def render_scene_4_rooftop_dusk(t: float) -> Image.Image:
    cam = Camera3D(
        eye=(-1.6 + t * 0.28, 1.55, -4.2),
        target=(0.6, 2.25, 18.0),
        fov_deg=62.0,
    )
    img = Image.new("RGBA", (W, H), (22, 18, 48, 255))
    draw = ImageDraw.Draw(img)

    for y in range(H):
        u = y / H
        if u < 0.42:
            k = u / 0.42
            r, g, b = int(18 + 68 * k), int(24 + 34 * k), int(80 + 62 * k)
        elif u < 0.68:
            k = (u - 0.42) / 0.26
            r, g, b = int(86 + 158 * k), int(58 + 78 * k), int(142 - 22 * k)
        else:
            k = (u - 0.68) / 0.32
            r, g, b = int(244 - 90 * k), int(136 - 50 * k), int(120 - 55 * k)
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

    # Soft glowing sunset + blurred painterly twilight clouds on composited layer!
    def _sky_glow(sd: ImageDraw.ImageDraw) -> None:
        sun_p = cam.project((2.8, 3.8, 48.0))
        if sun_p:
            sx, sy, _ = sun_p
            for rad, a in [(220, 40), (140, 75), (80, 145), (42, 235)]:
                sd.ellipse([sx - rad, sy - rad, sx + rad, sy + rad], fill=(255, 224, 168, a))
        for i in range(14):
            cx = -26 + i * 4.4 + math.sin(t * 0.25 + i) * 0.8
            cy = 7.8 + (i % 4) * 2.1
            cz = 36.0 + (i % 3) * 6.0
            pc = cam.project((cx, cy, cz))
            if pc:
                rw = int(125 + (i % 3) * 50)
                rh = int(24 + (i % 2) * 12)
                sd.ellipse([pc[0] - rw, pc[1] - rh, pc[0] + rw, pc[1] + rh], fill=(92, 66, 132, 130))
                sd.ellipse([pc[0] - rw * 0.88, pc[1] - rh * 0.1, pc[0] + rw * 0.88, pc[1] + rh * 0.85], fill=(255, 168, 135, 120))

    img = composite_glow_layer(img, _sky_glow, blur_radius=16)
    draw = ImageDraw.Draw(img)

    # 3D Distant City Skyline with lit warm apartment windows
    faces: list[Any] = []
    win_dots: list[tuple[float, float, float]] = []
    rng_b = np.random.default_rng(88)
    for i in range(28):
        bx = -22.0 + i * 1.65 + float(rng_b.uniform(-0.3, 0.3))
        bz = float(rng_b.uniform(14.0, 32.0))
        bh = float(rng_b.uniform(5.0, 14.0))
        bw = float(rng_b.uniform(1.1, 2.2))
        fog = math.exp(-(bz - 12.0) * 0.055)
        cf = (int(34 + 45 * (1 - fog)), int(30 + 30 * (1 - fog)), int(62 + 45 * (1 - fog)), 255)
        cs = (int(24 + 40 * (1 - fog)), int(22 + 28 * (1 - fog)), int(48 + 42 * (1 - fog)), 255)
        ct = (int(65 + 45 * (1 - fog)), int(50 + 35 * (1 - fog)), int(90 + 35 * (1 - fog)), 255)
        draw_3d_box(cam, faces, bx, bh * 0.5 - 5.5, bz, bw, bh, bw, cf, cs, ct)
        # Warm city window lights on front face
        for wy in np.linspace(-2.0, bh - 6.2, 6):
            if rng_b.random() > 0.38:
                win_dots.append((bx + float(rng_b.uniform(-bw * 0.3, bw * 0.3)), float(wy), bz - bw * 0.52))
    faces.sort(key=lambda f: f[0], reverse=True)
    for _, poly, col, outl in faces:
        draw.polygon(poly, fill=col, outline=outl)
    for wx, wy, wz in win_dots:
        pw = cam.project((wx, wy, wz))
        if pw and pw[1] < H * 0.72:
            draw.rectangle([pw[0] - 2, pw[1] - 2, pw[0] + 2, pw[1] + 2], fill=(255, 224, 155, 230))

    # Solid concrete rooftop floor covering the entire lower frame cleanly!
    roof_fl = cam.project_poly([(-12, 0, -4.0), (12, 0, -4.0), (12, 0, 5.2), (-12, 0, 5.2)])
    if roof_fl:
        draw.polygon(roof_fl[0], fill=(28, 25, 42, 255))
    # Fill below roof slab in case camera sees beneath horizon
    p_edge = cam.project((0, 0, 5.1))
    if p_edge:
        draw.rectangle([0, int(p_edge[1]), W, H], fill=(26, 23, 38, 255))
    parapet = cam.project_poly([(-12, 0, 5.1), (12, 0, 5.1), (12, 0.95, 5.1), (-12, 0.95, 5.1)])
    if parapet:
        draw.polygon(parapet[0], fill=(38, 34, 54, 255), outline=(145, 108, 128, 255))

    # 3D Rooftop metal railing bars with sunset rim highlights
    for ry in [0.95, 1.48, 2.0]:
        p1, p2 = cam.project((-10, ry, 5.05)), cam.project((10, ry, 5.05))
        if p1 and p2:
            draw.line([(p1[0], p1[1]), (p2[0], p2[1])], fill=(26, 22, 40, 255), width=4)
            draw.line([(p1[0], p1[1] - 1), (p2[0], p2[1] - 1)], fill=(255, 195, 145, 210), width=1)
    for rx in np.linspace(-7.0, 7.0, 13):
        p1, p2 = cam.project((float(rx), 0.95, 5.05)), cam.project((float(rx), 2.1, 5.05))
        if p1 and p2:
            draw.line([(p1[0], p1[1]), (p2[0], p2[1])], fill=(30, 24, 44, 255), width=4)

    # Two backlit silhouettes standing side-by-side at the rooftop railing
    img = draw_rimlit_person_3d(img, cam, px=-0.42, py=0.0, pz=3.6, height=1.74, body_col=(18, 15, 28, 255), rim_col=(255, 205, 145, 245), rim_side=1)
    img = draw_rimlit_person_3d(img, cam, px=0.38, py=0.0, pz=3.75, height=1.63, body_col=(20, 17, 30, 255), rim_col=(255, 205, 145, 245), rim_side=-1)

    rgb = add_bloom(img.convert("RGB"), threshold=160, radius=24, strength=0.76)
    return add_film_finish(rgb, grain_amp=2.2, vignette_str=0.28, seed=int(t * 30) + 44)


# ---------------------------------------------------------------------------
# SCENE 5: 立体地平线剖面 (地上寒冬孤树飞雪 vs 地下温热发光金色根系)
# ---------------------------------------------------------------------------
def render_scene_5_underground_roots(t: float) -> Image.Image:
    cam = Camera3D(
        eye=(0.0, 0.25, -10.2 + t * 0.45),
        target=(0.0, -0.15, 2.0),
        fov_deg=52.0,
    )
    img = Image.new("RGBA", (W, H), (10, 18, 34, 255))
    draw = ImageDraw.Draw(img)

    horizon_y = int(H * 0.48)
    for y in range(horizon_y):
        u = y / horizon_y
        draw.line([(0, y), (W, y)], fill=(int(12 + 34 * u), int(26 + 52 * u), int(56 + 68 * u), 255))

    m_pts = [(0, horizon_y)]
    for x in range(0, W + 40, 40):
        mh = 48 + 28 * math.sin(x * 0.008) + 16 * math.cos(x * 0.021)
        m_pts.append((x, horizon_y - mh))
    m_pts.append((W, horizon_y))
    draw.polygon(m_pts, fill=(30, 52, 82, 255))

    snow_top = cam.project_poly([(-10, 0.25, 0.0), (10, 0.25, 0.0), (15, 0.35, 16.0), (-15, 0.35, 16.0)])
    if snow_top:
        draw.polygon(snow_top[0], fill=(195, 218, 238, 255), outline=(230, 244, 255, 255))

    strata_cols = [
        (0.25, -0.22, (140, 174, 200, 255)),
        (-0.22, -1.2, (34, 27, 30, 255)),
        (-1.2, -2.6, (25, 19, 21, 255)),
        (-2.6, -5.5, (15, 11, 15, 255)),
    ]
    for y_hi, y_lo, col in strata_cols:
        ps = cam.project_poly([(-10.5, y_hi, 0.0), (10.5, y_hi, 0.0), (10.5, y_lo, 0.0), (-10.5, y_lo, 0.0)])
        if ps:
            draw.polygon(ps[0], fill=col)

    # Full winter tree fitted cleanly inside upper sky frame
    def draw_branch_3d(x0: float, y0: float, z0: float, angle: float, length: float, depth: int, width: float) -> None:
        if depth <= 0:
            return
        x1 = x0 + math.sin(angle) * length
        y1 = y0 + math.cos(angle) * length
        p0, p1 = cam.project((x0, y0, z0)), cam.project((x1, y1, z0))
        if p0 and p1:
            draw.line([(p0[0], p0[1]), (p1[0], p1[1])], fill=(30, 40, 56, 255), width=max(1, int(width)))
            # Subtle snow highlight on top edge of branch
            draw.line([(p0[0], p0[1] - 1), (p1[0], p1[1] - 1)], fill=(195, 222, 245, 180), width=1)
        draw_branch_3d(x1, y1, z0, angle - 0.48, length * 0.70, depth - 1, width * 0.68)
        draw_branch_3d(x1, y1, z0, angle + 0.44, length * 0.68, depth - 1, width * 0.68)

    draw_branch_3d(0.0, 0.25, 0.2, 0.03, 1.05, 5, 12)

    # Soft underground amber glow behind roots
    pulse = 0.85 + 0.15 * math.sin(t * 2.4)

    def _root_glow(rd: ImageDraw.ImageDraw) -> None:
        pc = cam.project((0.0, -1.5, 0.0))
        if pc:
            rd.ellipse([pc[0] - 280, pc[1] - 180, pc[0] + 280, pc[1] + 200], fill=(255, 145, 38, int(48 * pulse)))

    img = composite_glow_layer(img, _root_glow, blur_radius=36)
    draw = ImageDraw.Draw(img)

    # Underground glowing 3D golden root network
    def draw_root_3d(x0: float, y0: float, z0: float, angle: float, length: float, depth: int, width: float) -> None:
        if depth <= 0:
            return
        x1 = x0 + math.sin(angle) * length
        y1 = y0 - math.cos(angle) * length
        z1 = z0 + math.sin(angle * 2.0) * 0.12
        p0, p1 = cam.project((x0, y0, z0)), cam.project((x1, y1, z1))
        if p0 and p1:
            draw.line([(p0[0], p0[1]), (p1[0], p1[1])], fill=(255, 165, 48, 255), width=max(3, int(width * 2.1)))
            draw.line([(p0[0], p0[1]), (p1[0], p1[1])], fill=(255, 236, 165, 255), width=max(1, int(width)))
        draw_root_3d(x1, y1, z1, angle - 0.48, length * 0.75, depth - 1, width * 0.70)
        draw_root_3d(x1, y1, z1, angle + 0.44, length * 0.74, depth - 1, width * 0.70)

    draw_root_3d(0.0, 0.15, 0.0, -0.20, 0.92, 5, 9)
    draw_root_3d(0.0, 0.15, 0.0, 0.22, 0.95, 5, 9)

    # 3D Parallax falling snowflakes + rising golden underground embers
    def _particles(pd: ImageDraw.ImageDraw) -> None:
        rng_p = np.random.default_rng(505)
        for i in range(75):
            px = float(rng_p.uniform(-8.0, 8.0))
            pz = float(rng_p.uniform(-2.0, 8.0))
            py = 0.35 + ((float(rng_p.uniform(0.0, 4.5)) - t * 0.85) % 4.5)
            ps = cam.project((px + math.sin(t + i) * 0.15, py, pz))
            if ps:
                r = max(1, int(14 / max(1.5, ps[2])))
                pd.ellipse([ps[0] - r, ps[1] - r, ps[0] + r, ps[1] + r], fill=(235, 246, 255, 195))
        for i in range(50):
            px = float(rng_p.uniform(-4.2, 4.2))
            py = -3.8 + ((float(rng_p.uniform(0.0, 3.6)) + t * 0.45) % 3.6)
            ps = cam.project((px, py, -0.05))
            if ps:
                r = max(2, int(2.5 + (i % 3)))
                pd.ellipse([ps[0] - r, ps[1] - r, ps[0] + r, ps[1] + r], fill=(255, 224, 130, 220))

    img = composite_glow_layer(img, _particles, blur_radius=0)

    rgb = add_bloom(img.convert("RGB"), threshold=155, radius=22, strength=0.82)
    return add_film_finish(rgb, grain_amp=2.6, vignette_str=0.35, seed=int(t * 30) + 55)


SCENES = [
    ("01_subway_corridor_24mm", "01 王家卫暗夜走廊 · 24mm 低角度推进", render_scene_1_corridor),
    ("02_green_train_50mm", "02 复古绿皮夜车 · 50mm 纵深车厢", render_scene_2_green_train),
    ("03_tiltshift_home_45deg", "03 45° 移轴微缩老屋 · 光学浅景深", render_scene_3_tiltshift_home),
    ("04_rooftop_dusk_28mm", "04 新海诚暮色天台 · 28mm 逆光大景深", render_scene_4_rooftop_dusk),
    ("05_underground_roots_cutaway", "05 立体地平线剖面 · 寒冬 vs 地下金根", render_scene_5_underground_roots),
]


def add_label_badge(im: Image.Image, text: str) -> Image.Image:
    out = im.copy().convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    fnt = load_font(28)
    bb = draw.textbbox((0, 0), text, font=fnt)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    draw.rounded_rectangle([22, 20, 22 + tw + 32, 20 + th + 20], radius=10, fill=(8, 12, 18, 185), outline=(255, 225, 165, 125), width=1)
    draw.text((38, 28), text, font=fnt, fill=(255, 245, 225, 250))
    return Image.alpha_composite(out, overlay).convert("RGB")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stills: list[Image.Image] = []

    print("=== Rendering 5 Local Pure-Code 3D Spatial Cinema Stills ===", flush=True)
    for fname, label, fn in SCENES:
        im = fn(1.5)
        labeled = add_label_badge(im, label)
        p = OUT_DIR / f"{fname}.png"
        labeled.save(p, quality=94)
        stills.append(labeled)
        print(f"  [OK] {p.name}", flush=True)

    tw, th = 640, 360
    grid = Image.new("RGB", (tw * 2, th * 3), (10, 12, 16))
    for i, im in enumerate(stills):
        r, c = divmod(i, 2)
        grid.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (c * tw, r * th))
    info = Image.new("RGB", (tw, th), (14, 18, 24))
    idraw = ImageDraw.Draw(info)
    f1 = load_font(30)
    f2 = load_font(22)
    idraw.text((40, 85), "100% 本地纯代码 3D 空间引擎", font=f1, fill=(255, 232, 175))
    idraw.text((40, 145), "• 零外部 API / 零联网 / 全自动出片", font=f2, fill=(210, 220, 232))
    idraw.text((40, 185), "• 真实 3D 透视相机 (24mm/28mm/50mm/45°)", font=f2, fill=(210, 220, 232))
    idraw.text((40, 225), "• 体积光束 + 湿滑倒影 + 移轴景深 + 35mm颗粒", font=f2, fill=(210, 220, 232))
    grid.paste(info, (tw, th * 2))
    grid_path = OUT_DIR / "00_all_5_local3d_grid.png"
    grid.save(grid_path, quality=94)
    print(f"  [GRID OK] {grid_path.name}", flush=True)

    reel_path = OUT_DIR / "00_all_5_local3d_reel.mp4"
    env = os.environ.copy()
    env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-", "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(reel_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    assert proc.stdin is not None

    print("=== Rendering 15s Animated 3D Camera Motion Reel ===", flush=True)
    frames_per_scene = FPS * 3
    for fname, label, fn in SCENES:
        for fi in range(frames_per_scene):
            t = fi / FPS
            frame = add_label_badge(fn(t), label)
            proc.stdin.write(frame.tobytes())
        print(f"  [REEL] {fname} done", flush=True)

    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg error:\n{err[-500:]}")
    mb = reel_path.stat().st_size / (1024 * 1024)
    print(f"=== ALL DONE: {reel_path} ({mb:.2f} MB) ===", flush=True)


if __name__ == "__main__":
    main()
