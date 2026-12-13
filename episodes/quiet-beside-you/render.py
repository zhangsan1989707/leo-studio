#!/opt/homebrew/bin/python3.13
"""
Episode 4: 《能让你安静下来的人，才是对的人》 (75.0s, 1280x720, 30fps, Silent -an)
Style: 新海诚暮色天台 × 28mm 逆光大景深 + 霓虹喧嚣转粉紫晚霞 + 真3D SDF双人立体人物
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path("/Users/USER/project/kepu-video")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.core.cinema3d_lib import (
    Camera3D, H, SDFCharacterBank, W,
    composite_layer, draw_3d_box, render_5shot_episode,
)

SLUG = "quiet-beside-you"
BANK = SDFCharacterBank()


def _draw_rooftop_dusk(cam: Camera3D, t: float, *, twilight: float = 0.0) -> Image.Image:
    """twilight: 0.0 = bright pink-gold sunset, 1.0 = deep starry blue-violet dusk."""
    img = Image.new("RGBA", (W, H), (20, 16, 44, 255))
    draw = ImageDraw.Draw(img)
    for y in range(H):
        u = y / H
        if u < 0.42:
            k = u / 0.42
            r = int((18 + 68 * k) * (1.0 - 0.45 * twilight))
            g = int((24 + 34 * k) * (1.0 - 0.40 * twilight))
            b = int((80 + 62 * k) * (1.0 - 0.20 * twilight))
        elif u < 0.68:
            k = (u - 0.42) / 0.26
            r = int((86 + 158 * k) * (1.0 - 0.55 * twilight))
            g = int((58 + 78 * k) * (1.0 - 0.48 * twilight))
            b = int((142 - 22 * k) * (1.0 - 0.12 * twilight))
        else:
            k = (u - 0.68) / 0.32
            r = int((244 - 90 * k) * (1.0 - 0.55 * twilight))
            g = int((136 - 50 * k) * (1.0 - 0.48 * twilight))
            b = int((120 - 55 * k) * (1.0 - 0.15 * twilight))
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

    # Twinkling twilight stars as dusk deepens
    if twilight > 0.2:
        rng_s = np.random.default_rng(412)
        for i in range(60):
            sx = int(rng_s.uniform(0, W))
            sy = int(rng_s.uniform(36, H * 0.44))
            a = int(190 * twilight * (0.55 + 0.45 * math.sin(t * 2.5 + i)))
            draw.ellipse([sx - 1, sy - 1, sx + 1, sy + 1], fill=(245, 240, 255, max(10, a)))

    def _sky_glow(sd: ImageDraw.ImageDraw) -> None:
        sun_p = cam.project((2.6, 3.8 - twilight * 2.2, 48.0))
        if sun_p and twilight < 0.85:
            sx, sy, _ = sun_p
            fade = 1.0 - twilight
            for rad, a in [(220, int(40 * fade)), (140, int(75 * fade)), (80, int(140 * fade)), (40, int(230 * fade))]:
                sd.ellipse([sx - rad, sy - rad, sx + rad, sy + rad], fill=(255, 224, 168, a))
        for i in range(14):
            cx = -26 + i * 4.4 + math.sin(t * 0.25 + i) * 0.8
            cy = 7.8 + (i % 4) * 2.1
            cz = 36.0 + (i % 3) * 6.0
            pc = cam.project((cx, cy, cz))
            if pc:
                rw = int(125 + (i % 3) * 50)
                rh = int(24 + (i % 2) * 12)
                sd.ellipse([pc[0] - rw, pc[1] - rh, pc[0] + rw, pc[1] + rh], fill=(92, 66, 132, int(125 * (1.0 - 0.35 * twilight))))
                sd.ellipse([pc[0] - rw * 0.88, pc[1] - rh * 0.1, pc[0] + rw * 0.88, pc[1] + rh * 0.85], fill=(255, 168, 135, int(115 * (1.0 - 0.55 * twilight))))
    img = composite_layer(img, _sky_glow, blur_radius=16)
    draw = ImageDraw.Draw(img)

    # 3D City Skyline with warm lit windows
    faces: list[Any] = []
    win_dots: list[tuple[float, float, float]] = []
    rng_b = np.random.default_rng(88)
    for i in range(28):
        bx = -22.0 + i * 1.65 + float(rng_b.uniform(-0.3, 0.3))
        bz = float(rng_b.uniform(14.0, 32.0))
        bh = float(rng_b.uniform(5.0, 14.0))
        bw = float(rng_b.uniform(1.1, 2.2))
        fog = math.exp(-(bz - 12.0) * 0.055)
        cf = (int(30 + 38 * (1 - fog)), int(26 + 26 * (1 - fog)), int(58 + 42 * (1 - fog)), 255)
        cs = (int(22 + 34 * (1 - fog)), int(20 + 24 * (1 - fog)), int(44 + 38 * (1 - fog)), 255)
        ct = (int(58 + 40 * (1 - fog)), int(44 + 32 * (1 - fog)), int(84 + 34 * (1 - fog)), 255)
        draw_3d_box(cam, faces, bx, bh * 0.5 - 5.5, bz, bw, bh, bw, cf, cs, ct)
        for wy in np.linspace(-2.0, bh - 6.2, 7):
            if rng_b.random() > (0.45 - 0.25 * twilight):
                win_dots.append((bx + float(rng_b.uniform(-bw * 0.3, bw * 0.3)), float(wy), bz - bw * 0.52))
    faces.sort(key=lambda f: f[0], reverse=True)
    for _, poly, col, outl in faces:
        draw.polygon(poly, fill=col, outline=outl)
    for wx, wy, wz in win_dots:
        pw = cam.project((wx, wy, wz))
        if pw and pw[1] < H * 0.72:
            draw.rectangle([pw[0] - 2, pw[1] - 2, pw[0] + 2, pw[1] + 2], fill=(255, 224, 155, 235))

    # Solid concrete rooftop floor + parapet + metal railing
    roof_fl = cam.project_poly([(-14, 0, -6.0), (14, 0, -6.0), (14, 0, 5.2), (-14, 0, 5.2)])
    if roof_fl:
        draw.polygon(roof_fl[0], fill=(28, 25, 42, 255))
    p_edge = cam.project((0, 0, 5.1))
    if p_edge and int(p_edge[1]) < H:
        draw.rectangle([0, max(0, int(p_edge[1])), W, H], fill=(24, 21, 36, 255))
    parapet = cam.project_poly([(-14, 0, 5.1), (14, 0, 5.1), (14, 0.95, 5.1), (-14, 0.95, 5.1)])
    if parapet:
        draw.polygon(parapet[0], fill=(38, 34, 54, 255), outline=(145, 108, 128, 255))

    for ry in [0.95, 1.48, 2.0]:
        p1, p2 = cam.project((-11, ry, 5.05)), cam.project((11, ry, 5.05))
        if p1 and p2:
            draw.line([(p1[0], p1[1]), (p2[0], p2[1])], fill=(26, 22, 40, 255), width=4)
            draw.line([(p1[0], p1[1] - 1), (p2[0], p2[1] - 1)], fill=(255, 195, 145, 210), width=1)
    for rx in np.linspace(-8.0, 8.0, 15):
        p1, p2 = cam.project((float(rx), 0.95, 5.05)), cam.project((float(rx), 2.1, 5.05))
        if p1 and p2:
            draw.line([(p1[0], p1[1]), (p2[0], p2[1])], fill=(30, 24, 44, 255), width=4)
    return img


# Shot 1 (0-15s): 24mm 喧嚣霓虹十字路口，光轨疾驰，主角在人群洪流中显得格格不入
def shot_1_noisy_neon_rush(u: float, t: float) -> Image.Image:
    cam = Camera3D(eye=(0.0, 1.32, -3.4 + u * 1.4), target=(0.0, 1.45, 16.0), fov_deg=66.0)
    img = Image.new("RGBA", (W, H), (10, 10, 22, 255))
    draw = ImageDraw.Draw(img)
    road = cam.project_poly([(-7, 0, -4), (7, 0, -4), (8, 0, 32), (-8, 0, 32)])
    if road:
        draw.polygon(road[0], fill=(16, 16, 28, 255))

    faces: list[Any] = []
    neons: list[tuple[float, float, float, float, float, tuple[int, int, int, int]]] = []
    rng = np.random.default_rng(401)
    for i in range(14):
        bz = 2.0 + i * 2.4
        for s in (-1, 1):
            bh = float(rng.uniform(7.5, 14.0))
            draw_3d_box(cam, faces, s * 7.2, bh * 0.5, bz, 3.4, bh, 2.1, (20, 18, 36, 255), (14, 12, 28, 255), (24, 22, 42, 255))
            ncol = (255, 72, 138, 255) if i % 3 == 0 else ((65, 225, 255, 255) if i % 3 == 1 else (255, 195, 72, 255))
            neons.append((s * 4.8, 3.0 + (i % 4) * 1.4, bz, 0.85, 2.2, ncol))
    faces.sort(key=lambda f: f[0], reverse=True)
    for _, poly, col, outl in faces:
        draw.polygon(poly, fill=col, outline=outl)

    def _rush(rd: ImageDraw.ImageDraw) -> None:
        for nx, ny, nz, nw, nh, col in neons:
            pn = cam.project_poly([(nx, ny - nh / 2, nz), (nx, ny + nh / 2, nz), (nx, ny + nh / 2, nz + nw), (nx, ny - nh / 2, nz + nw)])
            if pn:
                rd.polygon(pn[0], fill=col)
        # Fast streaking horizontal car/crowd light trails rushing past!
        for k in range(18):
            y_l = 0.7 + (k % 5) * 0.45
            z_l = 2.5 + (k % 6) * 2.2
            x_l = -6.0 + ((k * 1.9 + t * (7.5 if k % 2 == 0 else -6.5)) % 12.0)
            p1, p2 = cam.project((x_l, y_l, z_l)), cam.project((x_l + 2.4, y_l, z_l))
            if p1 and p2:
                col = (255, 92, 145, 175) if k % 2 == 0 else (82, 232, 255, 175)
                rd.line([(p1[0], p1[1]), (p2[0], p2[1])], fill=col, width=max(3, int(24 / max(1.0, p1[2]))))
    img = composite_layer(img, _rush, blur_radius=6)

    return BANK.place(img, cam, 0.0, 0.0, 3.2, char_id="B", height=1.76, yaw=172, pitch=5, pose="idle", phase=t * 0.25, n_buckets=8, tint_rgb=(0.95, 0.92, 1.15))


# Shot 2 (15-30s): 35mm 推开天台铁门，冷暗楼道瞬间豁然开朗进入粉紫晚霞
def shot_2_rooftop_arrival(u: float, t: float) -> Image.Image:
    cam = Camera3D(eye=(-2.2 + u * 1.2, 1.50, -3.5 + u * 1.1), target=(0.4, 2.0, 14.0), fov_deg=58.0)
    img = _draw_rooftop_dusk(cam, t, twilight=0.05)
    walk_z = 0.6 + u * 2.4
    img = BANK.place(img, cam, -0.45, 0.0, walk_z, char_id="B", height=1.76, yaw=165, pitch=5, pose="walk", phase=t * 0.50, n_buckets=10, tint_rgb=(1.12, 0.98, 0.92))
    img = BANK.place(img, cam, 0.42, 0.0, walk_z + 0.25, char_id="A", height=1.56, yaw=-165, pitch=5, pose="walk", phase=t * 0.50 + 0.4, n_buckets=10, tint_rgb=(1.12, 0.98, 0.92))
    return img


# Shot 3 (30-45s): 28mm 天台大景深逆光，两人在栏杆前并肩看城市落日
def shot_3_rooftop_sunset_wide(u: float, t: float) -> Image.Image:
    cam = Camera3D(eye=(-1.6 + u * 1.8, 1.55, -4.2), target=(0.3, 2.20, 18.0), fov_deg=62.0)
    img = _draw_rooftop_dusk(cam, t, twilight=0.15 + u * 0.15)
    img = BANK.place(img, cam, -0.42, 0.0, 3.6, char_id="B", height=1.76, yaw=162, pitch=5, pose="idle", phase=t * 0.24, n_buckets=8, tint_rgb=(1.14, 0.98, 0.88))
    img = BANK.place(img, cam, 0.40, 0.0, 3.72, char_id="A", height=1.56, yaw=-162, pitch=5, pose="idle", phase=t * 0.24 + 0.3, n_buckets=8, tint_rgb=(1.14, 0.98, 0.88))
    return img


# Shot 4 (45-60s): 50mm 温柔近景，落日余晖与微风中的飘散光斑，无需多言的松弛感
def shot_4_rooftop_intimate(u: float, t: float) -> Image.Image:
    cam = Camera3D(eye=(0.0 + 0.35 * math.sin(u * math.pi), 1.48, -0.2 + u * 0.55), target=(0.0, 1.68, 14.0), fov_deg=44.0)
    img = _draw_rooftop_dusk(cam, t, twilight=0.35 + u * 0.20)
    img = BANK.place(img, cam, -0.36, 0.0, 3.55, char_id="B", height=1.76, yaw=155, pitch=4, pose="idle", phase=t * 0.22, n_buckets=8, tint_rgb=(1.12, 0.96, 0.90))
    img = BANK.place(img, cam, 0.36, 0.0, 3.62, char_id="A", height=1.56, yaw=-155, pitch=4, pose="idle", phase=t * 0.22 + 0.3, n_buckets=8, tint_rgb=(1.12, 0.96, 0.90))
    def _petals(pd: ImageDraw.ImageDraw) -> None:
        rng = np.random.default_rng(404)
        for i in range(42):
            px = float(rng.uniform(-3.0, 3.0)) + math.sin(t * 0.8 + i) * 0.45
            py = (float(rng.uniform(0.5, 3.2)) + t * 0.14) % 3.2
            pz = float(rng.uniform(1.0, 4.8))
            pp = cam.project((px, py, pz))
            if pp:
                r = max(2, int(2 + (i % 3)))
                pd.ellipse([pp[0] - r, pp[1] - r, pp[0] + r, pp[1] + r], fill=(255, 214, 178, 175))
    return composite_layer(img, _petals, blur_radius=1)


# Shot 5 (60-75s): 24mm 缓缓拉远入夜，万家灯火与星空下安静并肩的剪影
def shot_5_starry_calm_pullback(u: float, t: float) -> Image.Image:
    cam = Camera3D(eye=(0.0, 1.65 + u * 0.35, -3.5 - u * 2.2), target=(0.0, 2.15, 18.0), fov_deg=64.0)
    img = _draw_rooftop_dusk(cam, t, twilight=0.60 + u * 0.35)
    img = BANK.place(img, cam, -0.38, 0.0, 3.6, char_id="B", height=1.76, yaw=162, pitch=5, pose="idle", phase=t * 0.20, n_buckets=8, tint_rgb=(1.05, 0.96, 1.05))
    img = BANK.place(img, cam, 0.38, 0.0, 3.68, char_id="A", height=1.56, yaw=-162, pitch=5, pose="idle", phase=t * 0.20 + 0.3, n_buckets=8, tint_rgb=(1.05, 0.96, 1.05))
    return img


CAPTIONS = [
    {"start": 0.6, "end": 5.2, "isTitle": True, "lines": ["能让你安静下来的人", "才是对的人"]},
    {"start": 6.0, "end": 13.8, "lines": ["这个世界太吵了，到处都在催你赶路", "连和人相处，也常常需要小心翼翼地找话题"]},
    {"start": 15.8, "end": 22.0, "lines": ["直到你遇到那样一个人", "推开门，喧嚣一下子被关在身后"]},
    {"start": 23.0, "end": 29.0, "lines": ["在他面前，你不用假装情绪稳定", "也不用刻意表现得有趣或完美"]},
    {"start": 30.8, "end": 37.2, "lines": ["哪怕只是并肩站在傍晚的天台", "看着天色从粉紫慢慢沉成深蓝"]},
    {"start": 38.2, "end": 44.0, "lines": ["你们可以聊很久的天", "也可以什么都不说，各自发一会儿呆"]},
    {"start": 45.8, "end": 52.2, "lines": ["真正舒服的关系，从来不是费力讨好", "而是沉默的时候，心里依然觉得安稳"]},
    {"start": 53.2, "end": 59.0, "lines": ["风吹过来，心里所有的焦虑", "都在那一刻慢慢落了地"]},
    {"start": 60.8, "end": 67.8, "lines": ["热闹的人很多，但能接住你沉默的人很少", "如果遇到了，请一定好好珍惜"]},
    {"start": 68.6, "end": 73.8, "lines": ["愿你早日遇见那个人", "在彼此身边，做最松弛的自己"]},
]


def main() -> None:
    BANK.prebake([
        ("B", 172, 5, "idle", 8),
        ("B", 165, 5, "walk", 10),
        ("A", -165, 5, "walk", 10),
        ("B", 162, 5, "idle", 8),
        ("A", -162, 5, "idle", 8),
        ("B", 155, 4, "idle", 8),
        ("A", -155, 4, "idle", 8),
    ])
    render_5shot_episode(
        slug=SLUG,
        shot_fns=[shot_1_noisy_neon_rush, shot_2_rooftop_arrival, shot_3_rooftop_sunset_wide, shot_4_rooftop_intimate, shot_5_starry_calm_pullback],
        captions=CAPTIONS,
        cover_title_lines=["能让你安静下来的人", "才是对的人"],
        cover_subtitle="哪怕什么都不说，心里也觉得安稳",
        hero_shot_idx=2,
    )


if __name__ == "__main__":
    main()
