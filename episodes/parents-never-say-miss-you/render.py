#!/opt/homebrew/bin/python3.13
"""
Episode 3: 《后来我才懂，父母从来不说“我想你”》 (75.0s, 1280x720, 30fps, Silent -an)
Style: 45° 移轴微缩老屋 × 手作暖光光学浅景深 + 真3D SDF双人立体人物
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

SLUG = "parents-never-say-miss-you"
BANK = SDFCharacterBank()


def _draw_miniature_village(cam: Camera3D, t: float, *, car_z: float = -3.8, show_car: bool = True) -> Image.Image:
    img = Image.new("RGBA", (W, H), (20, 24, 38, 255))
    draw = ImageDraw.Draw(img)
    for y in range(H):
        u = y / H
        draw.line([(0, y), (W, y)], fill=(int(18 + 28 * (u ** 1.4)), int(22 + 26 * (u ** 1.3)), int(42 + 20 * (1.0 - u)), 255))

    gnd = cam.project_poly([(-12, 0, -10), (12, 0, -10), (12, 0, 14), (-12, 0, 14)])
    if gnd:
        draw.polygon(gnd[0], fill=(42, 50, 56, 255))

    # Winding stone road
    for i in range(14):
        z0 = -8.0 + i * 1.4
        z1 = z0 + 1.45
        x0 = 1.9 + 1.15 * math.sin(z0 * 0.35)
        x1 = 1.9 + 1.15 * math.sin(z1 * 0.35)
        pr = cam.project_poly([(x0 - 0.85, 0.02, z0), (x0 + 0.85, 0.02, z0), (x1 + 0.85, 0.02, z1), (x1 - 0.85, 0.02, z1)])
        if pr:
            draw.polygon(pr[0], fill=(58, 62, 72, 255), outline=(48, 52, 60, 255))

    def _porch_spill(ld: ImageDraw.ImageDraw) -> None:
        ps = cam.project_poly([(-1.0, 0.03, -1.2), (0.5, 0.03, -1.2), (1.7, 0.03, -4.8), (-1.9, 0.03, -4.8)])
        if ps:
            ld.polygon(ps[0], fill=(255, 192, 92, 118))
    img = composite_layer(img, _porch_spill, blur_radius=12)
    draw = ImageDraw.Draw(img)

    faces: list[Any] = []
    # Main warm plaster house + chimney + courtyard stone wall
    draw_3d_box(cam, faces, -0.5, 1.25, 0.5, 4.2, 2.5, 3.2, (205, 184, 154, 255), (165, 145, 120, 255), (185, 166, 140, 255), (95, 78, 62, 255))
    draw_3d_box(cam, faces, 0.8, 3.2, 0.9, 0.55, 1.6, 0.55, (148, 92, 72, 255), (118, 72, 56, 255), (165, 108, 86, 255))
    draw_3d_box(cam, faces, -2.9, 0.42, -1.8, 0.35, 0.84, 3.0, (125, 118, 110, 255), (105, 98, 92, 255), (148, 142, 134, 255))
    draw_3d_box(cam, faces, -0.45, 0.85, -1.14, 0.95, 1.65, 0.08, (255, 208, 112, 255), (235, 175, 85, 255), (255, 220, 140, 255), (92, 62, 38, 255))
    draw_3d_box(cam, faces, -1.75, 1.35, -1.14, 0.85, 0.85, 0.08, (255, 218, 128, 255), (230, 180, 90, 255), (255, 230, 150, 255), (92, 62, 38, 255))
    draw_3d_box(cam, faces, 0.85, 1.35, -1.14, 0.85, 0.85, 0.08, (255, 218, 128, 255), (230, 180, 90, 255), (255, 230, 150, 255), (92, 62, 38, 255))

    for tx, tz, th_s in [(-4.2, 1.5, 1.2), (-3.8, -0.8, 0.95), (4.0, 2.2, 1.3), (4.6, 0.2, 1.0)]:
        draw_3d_box(cam, faces, tx, 0.45, tz, 0.28, 0.9, 0.28, (88, 62, 46, 255), (68, 48, 36, 255), (96, 70, 52, 255))
        draw_3d_box(cam, faces, tx, 1.25 * th_s, tz, 1.35 * th_s, 0.85, 1.35 * th_s, (46, 86, 66, 255), (34, 68, 52, 255), (62, 108, 82, 255))
        draw_3d_box(cam, faces, tx, 1.95 * th_s, tz, 0.85 * th_s, 0.72, 0.85 * th_s, (56, 98, 76, 255), (42, 78, 60, 255), (74, 120, 92, 255))

    car_x = 1.9 + 1.15 * math.sin(car_z * 0.35)
    if show_car:
        draw_3d_box(cam, faces, car_x, 0.35, car_z, 0.88, 0.56, 1.60, (190, 198, 210, 255), (150, 158, 172, 255), (218, 224, 235, 255))

    faces.sort(key=lambda f: f[0], reverse=True)
    for _, poly, col, outl in faces:
        draw.polygon(poly, fill=col, outline=outl)

    rf = cam.project_poly([(-2.85, 2.45, -1.35), (1.85, 2.45, -1.35), (1.85, 3.85, 0.5), (-2.85, 3.85, 0.5)])
    rb = cam.project_poly([(-2.85, 2.45, 2.35), (1.85, 2.45, 2.35), (1.85, 3.85, 0.5), (-2.85, 3.85, 0.5)])
    if rb:
        draw.polygon(rb[0], fill=(125, 68, 52, 255), outline=(85, 44, 34, 255))
    if rf:
        draw.polygon(rf[0], fill=(168, 88, 64, 255), outline=(105, 54, 40, 255))

    def _smoke(sd: ImageDraw.ImageDraw) -> None:
        for k in range(5):
            p = (k * 0.22 + t * 0.28) % 1.0
            ps = cam.project((0.8 + p * 0.9, 4.1 + p * 2.2, 0.9 + math.sin(p * 5) * 0.25))
            if ps:
                r = int(14 + p * 26)
                sd.ellipse([ps[0] - r, ps[1] - r, ps[0] + r, ps[1] + r], fill=(225, 228, 238, int(125 * (1.0 - p))))
    img = composite_layer(img, _smoke, blur_radius=8)

    if show_car:
        draw = ImageDraw.Draw(img)
        for dx in (-0.25, 0.25):
            pt = cam.project((car_x + dx, 0.35, car_z + 0.80))
            if pt:
                draw.ellipse([pt[0] - 6, pt[1] - 4, pt[0] + 6, pt[1] + 4], fill=(255, 72, 60, 255))
    return img


# Shot 1 (0-15s): 45° 移轴微缩老屋，黄昏炊烟袅袅，父母在门口亮起灯等待
def shot_1_old_house_dusk(u: float, t: float) -> Image.Image:
    ang = math.radians(34.0 - u * 16.0)
    cam = Camera3D(eye=(13.5 * math.sin(ang), 8.2, -13.5 * math.cos(ang)), target=(0.0, 1.0, 0.4), fov_deg=38.0)
    img = _draw_miniature_village(cam, t, show_car=False)
    img = BANK.place(img, cam, -0.45, 0.02, -1.85, char_id="A", height=1.42, yaw=-15, pitch=12, pose="idle", phase=t * 0.25, n_buckets=8, tint_rgb=(1.10, 1.02, 0.88))
    return img


# Shot 2 (15-30s): 35mm 暖黄厨房餐桌，一桌热菜冒着白气，父母忙碌的背影
def shot_2_warm_kitchen(u: float, t: float) -> Image.Image:
    cam = Camera3D(eye=(-0.8 + u * 0.55, 1.42, -2.5 + u * 0.65), target=(0.2, 1.05, 3.8), fov_deg=52.0)
    img = Image.new("RGBA", (W, H), (28, 20, 14, 255))
    draw = ImageDraw.Draw(img)
    fl = cam.project_poly([(-5, 0, -4), (5, 0, -4), (5, 0, 6), (-5, 0, 6)])
    if fl:
        draw.polygon(fl[0], fill=(48, 34, 22, 255))
    bw = cam.project_poly([(-5, 0, 5.2), (5, 0, 5.2), (5, 3.5, 5.2), (-5, 3.5, 5.2)])
    if bw:
        draw.polygon(bw[0], fill=(64, 46, 30, 255))

    # Hanging warm tungsten bulb overhead
    pb = cam.project((0.0, 2.55, 1.8))
    ptop = cam.project((0.0, 3.5, 1.8))
    if pb and ptop:
        draw.line([(ptop[0], ptop[1]), (pb[0], pb[1])], fill=(45, 35, 28, 255), width=3)
        draw.ellipse([pb[0] - 16, pb[1] - 12, pb[0] + 16, pb[1] + 16], fill=(255, 236, 175, 255))

    # Parent figure standing behind dining table
    img = BANK.place(img, cam, 0.55, 0.0, 3.1, char_id="A", height=1.62, yaw=-22, pitch=5, pose="idle", phase=t * 0.30, n_buckets=8, tint_rgb=(1.12, 1.02, 0.86))
    draw = ImageDraw.Draw(img)

    faces: list[Any] = []
    # Wooden dining table + 3 warm steaming bowls
    draw_3d_box(cam, faces, 0.0, 0.76, 1.65, 2.6, 0.10, 1.35, (108, 72, 40, 255), (84, 54, 30, 255), (132, 92, 54, 255), (56, 36, 20, 255))
    for bx, bz, col in [(-0.62, 1.55, (235, 188, 112, 255)), (0.05, 1.72, (240, 152, 96, 255)), (0.68, 1.52, (225, 212, 152, 255))]:
        draw_3d_box(cam, faces, bx, 0.88, bz, 0.38, 0.14, 0.38, (175, 162, 145, 255), (142, 130, 115, 255), col, (96, 84, 72, 255))
    faces.sort(key=lambda f: f[0], reverse=True)
    for _, poly, col, outl in faces:
        draw.polygon(poly, fill=col, outline=outl)

    def _warmth(wd: ImageDraw.ImageDraw) -> None:
        if pb:
            for r, a in [(360, 38), (210, 62), (110, 95)]:
                wd.ellipse([pb[0] - r, pb[1] - r, pb[0] + r, pb[1] + r], fill=(255, 195, 95, a))
        for bx in (-0.62, 0.05, 0.68):
            for k in range(5):
                p = (k * 0.21 + t * 0.38 + bx) % 1.0
                ps = cam.project((bx + math.sin(p * 6 + k) * 0.09, 0.98 + p * 0.78, 1.6))
                if ps:
                    r = int(9 + p * 20)
                    wd.ellipse([ps[0] - r, ps[1] - r, ps[0] + r, ps[1] + r], fill=(255, 245, 228, int(105 * (1.0 - p))))
    return composite_layer(img, _warmth, blur_radius=10)


# Shot 3 (30-45s): 45° 移轴院门口道别，车停在院外，父母站在暖灯下送行
def shot_3_courtyard_farewell(u: float, t: float) -> Image.Image:
    ang = math.radians(24.0 - u * 10.0)
    cam = Camera3D(eye=(12.2 * math.sin(ang), 7.6, -12.2 * math.cos(ang)), target=(0.3, 0.9, -1.2), fov_deg=38.0)
    img = _draw_miniature_village(cam, t, car_z=-3.6, show_car=True)
    img = BANK.place(img, cam, -0.45, 0.02, -1.85, char_id="A", height=1.42, yaw=-35, pitch=12, pose="idle", phase=t * 0.25, n_buckets=8, tint_rgb=(1.10, 1.02, 0.88))
    img = BANK.place(img, cam, 0.85 + u * 0.35, 0.02, -2.95, char_id="B", height=1.56, yaw=145, pitch=12, pose="walk", phase=t * 0.45, n_buckets=10, tint_rgb=(1.05, 1.00, 0.92))
    return img


# Shot 4 (45-60s): 45° 移轴渐远公路，小车沿着暮色弯道驶离，老屋门口那盏灯一直没关
def shot_4_departing_road(u: float, t: float) -> Image.Image:
    cam = Camera3D(eye=(4.8 + u * 1.4, 8.8 + u * 1.6, -12.8 - u * 2.2), target=(0.2, 0.8, -1.0), fov_deg=40.0)
    img = _draw_miniature_village(cam, t, car_z=-3.8 - u * 5.2, show_car=True)
    img = BANK.place(img, cam, -0.45, 0.02, -1.85, char_id="A", height=1.42, yaw=-25, pitch=14, pose="idle", phase=t * 0.22, n_buckets=8, tint_rgb=(1.10, 1.02, 0.88))
    return img


# Shot 5 (60-75s): 50mm 静谧暮色星空与远处不灭的暖灯，漂浮的温暖萤火光点
def shot_5_distant_warm_light(u: float, t: float) -> Image.Image:
    cam = Camera3D(eye=(2.5 - u * 0.8, 5.2, -11.5 - u * 2.0), target=(-0.4, 1.2, 0.5), fov_deg=42.0)
    img = _draw_miniature_village(cam, t, show_car=False)
    img = BANK.place(img, cam, -0.45, 0.02, -1.85, char_id="A", height=1.42, yaw=-15, pitch=10, pose="idle", phase=t * 0.22, n_buckets=8, tint_rgb=(1.12, 1.04, 0.88))
    def _fireflies(fd: ImageDraw.ImageDraw) -> None:
        rng = np.random.default_rng(305)
        for i in range(48):
            fx = float(rng.uniform(-5.5, 5.5))
            fy = (float(rng.uniform(0.3, 4.2)) + t * 0.12) % 4.2
            fz = float(rng.uniform(-4.5, 2.5))
            pf = cam.project((fx + math.sin(t * 0.9 + i) * 0.2, fy, fz))
            if pf:
                r = max(2, int(2 + (i % 3)))
                a = int(120 + 95 * math.sin(t * 2.2 + i))
                fd.ellipse([pf[0] - r, pf[1] - r, pf[0] + r, pf[1] + r], fill=(255, 224, 140, max(30, a)))
    return composite_layer(img, _fireflies, blur_radius=1)


CAPTIONS = [
    {"start": 0.6, "end": 5.2, "isTitle": True, "lines": ["后来我才懂", "父母从来不说“我想你”"]},
    {"start": 6.0, "end": 13.8, "lines": ["每次快到家的时候，老屋的炊烟早就升起来了", "门口那盏灯，总比天黑先亮"]},
    {"start": 15.8, "end": 22.0, "lines": ["餐桌上摆满你提过一句爱吃的菜", "嘴上却只说“随便做了点，趁热吃”"]},
    {"start": 23.0, "end": 29.0, "lines": ["他们不太会表达温柔", "只会把牵挂，一勺一勺盛进碗里"]},
    {"start": 30.8, "end": 37.2, "lines": ["临走前，后备箱被塞得满满当当", "从土鸡蛋到切好的水果，一样都不肯落下"]},
    {"start": 38.2, "end": 44.0, "lines": ["总嫌他们唠叨，催着说“快回屋吧”", "却忘了他们站了很久，才等到这一面"]},
    {"start": 45.8, "end": 52.2, "lines": ["车子拐过弯，从后视镜里再看一眼", "门口那道小小的身影，竟然还站在原处"]},
    {"start": 53.2, "end": 59.0, "lines": ["直到夜深了，手机屏幕轻轻一亮", "只有短短三个字：“到了吗”"]},
    {"start": 60.8, "end": 67.8, "lines": ["原来中国式父母最深沉的爱", "都藏在这些笨拙又克制的日常里"]},
    {"start": 68.6, "end": 73.8, "lines": ["有空，多给家里打个电话吧", "他们其实一直都在等你"]},
]


def main() -> None:
    BANK.prebake([
        ("A", -15, 12, "idle", 8),
        ("A", -22, 5, "idle", 8),
        ("A", -35, 12, "idle", 8),
        ("B", 145, 12, "walk", 10),
        ("A", -25, 14, "idle", 8),
        ("A", -15, 10, "idle", 8),
    ])
    render_5shot_episode(
        slug=SLUG,
        shot_fns=[shot_1_old_house_dusk, shot_2_warm_kitchen, shot_3_courtyard_farewell, shot_4_departing_road, shot_5_distant_warm_light],
        captions=CAPTIONS,
        cover_title_lines=["后来我才懂", "父母从来不说“我想你”"],
        cover_subtitle="所有克制的唠叨，都是最笨拙的牵挂",
        hero_shot_idx=0,
        tilt_shift_shots={0, 2, 3, 4},
    )


if __name__ == "__main__":
    main()
