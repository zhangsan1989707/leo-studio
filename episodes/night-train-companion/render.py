#!/opt/homebrew/bin/python3.13
"""
Episode 2: 《有些人的出现，只是陪你走一段夜路》 (75.0s, 1280x720, 30fps, Silent -an)
Style: 复古绿皮夜车 × 50mm 车厢纵深透视 + 雨夜站台离别 + 真3D SDF双人立体人物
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

SLUG = "night-train-companion"
BANK = SDFCharacterBank()


def _draw_train_interior(cam: Camera3D, t: float, *, speed: float = 2.8) -> Image.Image:
    img = Image.new("RGBA", (W, H), (8, 16, 15, 255))
    draw = ImageDraw.Draw(img)
    tw, th = 2.9, 2.75
    zs = np.linspace(18.5, 0.2, 20)
    for i in range(len(zs) - 1):
        z1, z0 = float(zs[i]), float(zs[i + 1])
        fog = math.exp(-z1 * 0.085)
        p_fl = cam.project_poly([(-tw / 2, 0, z0), (tw / 2, 0, z0), (tw / 2, 0, z1), (-tw / 2, 0, z1)])
        if p_fl:
            draw.polygon(p_fl[0], fill=(int(18 + 20 * fog), int(26 + 24 * fog), int(22 + 16 * fog), 255), outline=(14, 22, 18, 255))
        p_ce = cam.project_poly([(-tw / 2, th, z0), (tw / 2, th, z0), (tw / 2, th, z1), (-tw / 2, th, z1)])
        if p_ce:
            draw.polygon(p_ce[0], fill=(int(28 + 36 * fog), int(44 + 42 * fog), int(36 + 32 * fog), 255))
        for s in (-1, 1):
            x = s * tw / 2
            p_w = cam.project_poly([(x, 0, z0), (x, th, z0), (x, th, z1), (x, 0, z1)])
            if p_w:
                draw.polygon(p_w[0], fill=(int(14 + 26 * fog), int(38 + 46 * fog), int(30 + 34 * fog), 255), outline=(8, 22, 18, 255))

    # Overhead luggage racks
    for s in (-1, 1):
        p1, p2 = cam.project((s * 1.05, 2.22, 0.5)), cam.project((s * 1.05, 2.22, 17.5))
        if p1 and p2:
            draw.line([(p1[0], p1[1]), (p2[0], p2[1])], fill=(115, 132, 118, 220), width=3)

    # Night windows with rushing city/town bokeh lights
    for zw in [2.2, 5.0, 7.8, 10.6, 13.4]:
        for s in (-1, 1):
            x = s * (tw / 2 - 0.02)
            p_win = cam.project_poly([(x, 0.95, zw - 0.85), (x, 2.05, zw - 0.85), (x, 2.05, zw + 0.85), (x, 0.95, zw + 0.85)])
            if p_win:
                draw.polygon(p_win[0], fill=(8, 15, 30, 255), outline=(44, 66, 54, 255))
                for k in range(3):
                    lz = zw - 0.7 + ((k * 0.65 - t * speed) % 1.4)
                    ly = 1.25 + (k % 2) * 0.38
                    pl = cam.project((x, ly, lz))
                    if pl:
                        rad = max(3, int(36 / max(1.0, pl[2])))
                        col = (255, 195, 95, 255) if (k + int(zw)) % 2 == 0 else (120, 210, 255, 255)
                        draw.ellipse([pl[0] - rad * 2.4, pl[1] - rad * 0.55, pl[0] + rad * 2.4, pl[1] + rad * 0.55], fill=col)

    faces: list[Any] = []
    for zb in [12.5, 9.7, 6.9, 4.1, 1.8]:
        for s in (-1, 1):
            draw_3d_box(cam, faces, s * 0.92, 0.45, zb, 0.95, 0.90, 0.48, (22, 64, 48, 255), (14, 44, 34, 255), (34, 88, 64, 255), (10, 30, 22, 255))
            draw_3d_box(cam, faces, s * 1.12, 0.76, zb + 0.72, 0.55, 0.06, 0.52, (98, 68, 42, 255), (72, 48, 30, 255), (125, 88, 52, 255))
    faces.sort(key=lambda f: f[0], reverse=True)
    for _, poly, col, outl in faces:
        draw.polygon(poly, fill=col, outline=outl)

    for zl in [3.2, 6.4, 9.6, 12.8, 16.0]:
        pg = cam.project((0.0, th - 0.12, zl))
        if pg:
            r = max(4, int(52 / max(1.0, pg[2])))
            draw.ellipse([pg[0] - r, pg[1] - r * 0.65, pg[0] + r, pg[1] + r * 0.65], fill=(255, 232, 165, 255))

    def _lights(ld: ImageDraw.ImageDraw) -> None:
        for zl in [3.2, 6.4, 9.6, 12.8]:
            pc = cam.project_poly([(-0.28, th - 0.12, zl), (0.28, th - 0.12, zl), (1.35, 0.0, zl), (-1.35, 0.0, zl)])
            if pc:
                ld.polygon(pc[0], fill=(255, 200, 108, 24))
            pp = cam.project_poly([(-0.85, 0.02, zl - 0.9), (0.85, 0.02, zl - 0.9), (0.85, 0.02, zl + 0.9), (-0.85, 0.02, zl + 0.9)])
            if pp:
                ld.polygon(pp[0], fill=(255, 195, 95, 34))
    return composite_layer(img, _lights, blur_radius=18)


# Shot 1 (0-15s): 50mm 车厢纵深推进，两人在摇晃的绿皮夜车里并肩同行
def shot_1_train_aisle(u: float, t: float) -> Image.Image:
    cam = Camera3D(
        eye=(0.05 * math.sin(t * 2.1), 1.38 + 0.025 * math.cos(t * 4.2), -0.9 + u * 2.2),
        target=(0.0, 1.24, 15.0),
        fov_deg=46.0,
    )
    img = _draw_train_interior(cam, t, speed=3.2)
    img = BANK.place(img, cam, -0.36, 0.0, 6.8, char_id="B", height=1.74, yaw=24, pitch=5, pose="idle", phase=t * 0.28, n_buckets=8, tint_rgb=(1.08, 1.00, 0.88))
    img = BANK.place(img, cam, 0.36, 0.0, 7.05, char_id="A", height=1.52, yaw=-28, pitch=6, pose="idle", phase=t * 0.32 + 0.3, n_buckets=8, tint_rgb=(1.08, 1.00, 0.88))
    return img


# Shot 2 (15-30s): 35mm 窗边小桌对坐，热茶冒着白气，窗外夜色掠过
def shot_2_window_table(u: float, t: float) -> Image.Image:
    cam = Camera3D(
        eye=(-0.55 + u * 0.35, 1.35 + 0.02 * math.sin(t * 3.8), 2.1 + u * 0.9),
        target=(1.2, 1.18, 5.2),
        fov_deg=50.0,
    )
    img = _draw_train_interior(cam, t, speed=4.0)
    # Two characters seated across the wooden window table (z ~ 4.8)
    img = BANK.place(img, cam, 0.72, 0.12, 4.35, char_id="B", height=1.50, yaw=45, pitch=5, pose="idle", phase=t * 0.25, n_buckets=8, tint_rgb=(1.08, 1.00, 0.88))
    img = BANK.place(img, cam, 0.76, 0.12, 5.45, char_id="A", height=1.36, yaw=-135, pitch=5, pose="think", phase=t * 0.25, n_buckets=8, tint_rgb=(1.08, 1.00, 0.88))
    # Steaming teacup on the wooden table
    def _steam(sd: ImageDraw.ImageDraw) -> None:
        pt = cam.project((1.08, 0.85, 4.82))
        if pt:
            sd.rounded_rectangle([pt[0] - 9, pt[1] - 12, pt[0] + 9, pt[1] + 6], radius=3, fill=(235, 228, 212, 240))
        for k in range(6):
            p = (k * 0.17 + t * 0.40) % 1.0
            ps = cam.project((1.08 + math.sin(p * 6 + k) * 0.08, 0.92 + p * 0.65, 4.82))
            if ps:
                r = int(8 + p * 18)
                sd.ellipse([ps[0] - r, ps[1] - r, ps[0] + r, ps[1] + r], fill=(255, 244, 222, int(105 * (1.0 - p))))
    return composite_layer(img, _steam, blur_radius=5)


# Shot 3 (30-45s): 28mm 雨夜小站站台，列车停靠，暖黄站灯穿透薄雾
def shot_3_station_platform(u: float, t: float) -> Image.Image:
    cam = Camera3D(
        eye=(-2.6 + u * 1.1, 1.42, -3.5 + u * 1.8),
        target=(0.6, 1.35, 11.0),
        fov_deg=60.0,
    )
    img = Image.new("RGBA", (W, H), (7, 13, 20, 255))
    draw = ImageDraw.Draw(img)
    for y in range(int(H * 0.55)):
        k = y / (H * 0.55)
        draw.line([(0, y), (W, y)], fill=(int(7 + 12 * k), int(14 + 22 * k), int(24 + 26 * k), 255))

    # Wet concrete platform + train track
    plat = cam.project_poly([(-6.5, 0, -4), (1.4, 0, -4), (1.4, 0, 28), (-6.5, 0, 28)])
    if plat:
        draw.polygon(plat[0], fill=(22, 28, 32, 255))
    yellow_line = cam.project_poly([(1.05, 0.01, -4), (1.28, 0.01, -4), (1.28, 0.01, 28), (1.05, 0.01, 28)])
    if yellow_line:
        draw.polygon(yellow_line[0], fill=(210, 168, 52, 235))

    # Parked vintage green train cars along right side (x = 2.8)
    faces: list[Any] = []
    for zc in [2.5, 11.5, 20.5]:
        draw_3d_box(cam, faces, 3.2, 1.65, zc, 2.8, 3.3, 8.4, (20, 58, 44, 255), (15, 46, 36, 255), (28, 68, 52, 255), (10, 28, 22, 255))
        # Warm glowing train windows facing platform
        for wz in (zc - 2.4, zc, zc + 2.4):
            draw_3d_box(cam, faces, 1.76, 1.85, wz, 0.06, 0.95, 1.45, (255, 212, 128, 255), (255, 212, 128, 255), (255, 228, 160, 255))
    # Platform canopy roof & vintage lamp posts
    for zp in [3.5, 10.5, 17.5]:
        draw_3d_box(cam, faces, -2.2, 2.1, zp, 0.16, 4.2, 0.16, (44, 52, 56, 255), (34, 42, 46, 255), (52, 60, 64, 255))
    faces.sort(key=lambda f: f[0], reverse=True)
    for _, poly, col, outl in faces:
        draw.polygon(poly, fill=col, outline=outl)

    # Volumetric warm station lamp cones + wet platform reflections
    def _lamps(ld: ImageDraw.ImageDraw) -> None:
        for zp in [3.5, 10.5, 17.5]:
            pl = cam.project((-2.2, 4.15, zp))
            if pl:
                r = max(5, int(48 / max(1.0, pl[2])))
                ld.ellipse([pl[0] - r, pl[1] - r, pl[0] + r, pl[1] + r], fill=(255, 224, 145, 245))
            pc = cam.project_poly([(-2.5, 4.1, zp), (-1.9, 4.1, zp), (0.4, 0.0, zp), (-4.6, 0.0, zp)])
            if pc:
                ld.polygon(pc[0], fill=(255, 198, 102, 28))
        # Warm window glow spilled onto wet platform
        ps = cam.project_poly([(1.6, 0.02, -1), (1.6, 0.02, 24), (-0.8, 0.02, 24), (-0.8, 0.02, -1)])
        if ps:
            ld.polygon(ps[0], fill=(255, 188, 92, 48))
    img = composite_layer(img, _lamps, blur_radius=16)

    # Character A stepping out onto the misty platform while Character B pauses by the train door
    step_x = 0.65 - u * 1.45
    img = BANK.place(img, cam, step_x, 0.0, 5.2, char_id="A", height=1.56, yaw=-74, pitch=5, pose="walk", phase=t * 0.55, n_buckets=10, tint_rgb=(1.08, 1.00, 0.88))
    img = BANK.place(img, cam, 1.05, 0.0, 5.8, char_id="B", height=1.74, yaw=-34, pitch=5, pose="idle", phase=t * 0.25, n_buckets=8, tint_rgb=(1.08, 1.00, 0.88))

    # Fine night mist & gentle rain streaks
    def _mist(md: ImageDraw.ImageDraw) -> None:
        rng = np.random.default_rng(203)
        for i in range(85):
            x = int((float(rng.random()) * W - t * 48) % (W + 40)) - 20
            y = int((float(rng.random()) * H + t * 260) % (H + 60)) - 30
            md.line([(x, y), (x - 2, y + 14)], fill=(195, 224, 226, 52), width=1)
    return composite_layer(img, _mist, blur_radius=0)


# Shot 4 (45-60s): 50mm 站台目送，绿皮列车在3D景深中缓缓驶离
def shot_4_train_departing(u: float, t: float) -> Image.Image:
    cam = Camera3D(
        eye=(-2.0, 1.35, -2.5 - u * 1.1),
        target=(0.8, 1.35, 11.0),
        fov_deg=48.0,
    )
    img = Image.new("RGBA", (W, H), (7, 13, 20, 255))
    draw = ImageDraw.Draw(img)
    plat = cam.project_poly([(-6.5, 0, -5), (1.4, 0, -5), (1.4, 0, 32), (-6.5, 0, 32)])
    if plat:
        draw.polygon(plat[0], fill=(22, 28, 32, 255))
    yl = cam.project_poly([(1.05, 0.01, -5), (1.28, 0.01, -5), (1.28, 0.01, 32), (1.05, 0.01, 32)])
    if yl:
        draw.polygon(yl[0], fill=(210, 168, 52, 235))

    # Smoothly accelerating green train gliding forward into the night!
    shift_z = (u ** 1.5) * 18.0
    faces: list[Any] = []
    for base_z in [-4.5, 4.5, 13.5, 22.5]:
        zc = base_z + shift_z
        if zc > 36.0 or zc < -6.0:
            continue
        draw_3d_box(cam, faces, 3.2, 1.65, zc, 2.8, 3.3, 8.4, (20, 58, 44, 255), (15, 46, 36, 255), (28, 68, 52, 255), (10, 28, 22, 255))
        for wz in (zc - 2.4, zc, zc + 2.4):
            draw_3d_box(cam, faces, 1.76, 1.85, wz, 0.06, 0.95, 1.45, (255, 212, 128, 255), (255, 212, 128, 255), (255, 228, 160, 255))
    # Tail car red glowing rear lights
    tail_z = -4.5 + shift_z - 4.25
    faces.sort(key=lambda f: f[0], reverse=True)
    for _, poly, col, outl in faces:
        draw.polygon(poly, fill=col, outline=outl)

    def _glow(gd: ImageDraw.ImageDraw) -> None:
        if tail_z > 0.5:
            for dx in (2.4, 3.8):
                pt = cam.project((dx, 1.15, tail_z))
                if pt:
                    r = max(4, int(52 / max(1.0, pt[2])))
                    gd.ellipse([pt[0] - r, pt[1] - r, pt[0] + r, pt[1] + r], fill=(255, 68, 58, 240))
        pc = cam.project_poly([(-1.6, 4.2, 5.0), (-0.8, 4.2, 5.0), (1.0, 0.0, 5.0), (-3.6, 0.0, 5.0)])
        if pc:
            gd.polygon(pc[0], fill=(255, 200, 108, 32))
    img = composite_layer(img, _glow, blur_radius=15)

    # Character A standing calmly on platform watching the train depart
    img = BANK.place(img, cam, -0.55, 0.0, 5.0, char_id="A", height=1.60, yaw=135, pitch=5, pose="idle", phase=t * 0.25, n_buckets=8, tint_rgb=(1.08, 1.00, 0.88))
    return img


# Shot 5 (60-75s): 24mm 车厢恢复安静，一人继续前行，对面空座洒满暖光与金尘
def shot_5_quiet_continuation(u: float, t: float) -> Image.Image:
    cam = Camera3D(
        eye=(0.04 * math.sin(t * 2.0), 1.32 + 0.02 * math.cos(t * 4.0), 0.2 + u * 1.4),
        target=(0.0, 1.22, 16.0),
        fov_deg=54.0,
    )
    img = _draw_train_interior(cam, t, speed=3.0)
    img = BANK.place(img, cam, -0.45, 0.0, 6.8, char_id="B", height=1.74, yaw=24, pitch=5, pose="idle", phase=t * 0.26, n_buckets=8, tint_rgb=(1.10, 1.02, 0.86))
    # Floating golden dust motes in the quiet carriage
    def _dust(dd: ImageDraw.ImageDraw) -> None:
        rng = np.random.default_rng(205)
        for i in range(44):
            dx = float(rng.uniform(-1.1, 1.1))
            dy = (float(rng.uniform(0.3, 2.4)) + t * 0.06) % 2.4
            dz = float(rng.uniform(2.5, 11.0))
            pd = cam.project((dx + math.sin(t * 0.7 + i) * 0.08, dy, dz))
            if pd:
                r = max(1, int(2 + (i % 3)))
                dd.ellipse([pd[0] - r, pd[1] - r, pd[0] + r, pd[1] + r], fill=(255, 228, 155, 165))
    return composite_layer(img, _dust, blur_radius=0)


CAPTIONS = [
    {"start": 0.6, "end": 5.2, "isTitle": True, "lines": ["有些人的出现", "只是陪你走一段夜路"]},
    {"start": 6.0, "end": 13.8, "lines": ["人生就像一趟绿皮夜车", "沿途会有人上车，陪你并肩坐一会儿"]},
    {"start": 15.8, "end": 22.0, "lines": ["你们聊过天，分过一杯热茶", "窗外漆黑的夜，突然就不那么难熬了"]},
    {"start": 23.0, "end": 29.0, "lines": ["你以为这一段路可以一直走下去", "直到广播响起，报出对方的站名"]},
    {"start": 30.8, "end": 37.2, "lines": ["车门打开，站台的晚风吹进来", "有些人到站了，不得不先下车"]},
    {"start": 38.2, "end": 44.0, "lines": ["没有争吵，也没有谁亏欠谁", "只是彼此的终点，本来就不同"]},
    {"start": 45.8, "end": 52.2, "lines": ["列车重新启动，站台慢慢退远", "心里空了一块，却也多了一份温柔"]},
    {"start": 53.2, "end": 59.0, "lines": ["不必遗憾没能走到最后", "在最黑的那段夜路里，他们照亮过你"]},
    {"start": 60.8, "end": 67.8, "lines": ["谢谢每一段短暂却真诚的同行", "车厢安静下来，而你已经更有力量"]},
    {"start": 68.6, "end": 73.8, "lines": ["祝你前路灯火长明", "也祝下车的人，一路平安"]},
]


def main() -> None:
    BANK.prebake([
        ("B", 24, 5, "idle", 8),
        ("A", -28, 6, "idle", 8),
        ("B", 45, 5, "idle", 8),
        ("A", -135, 5, "think", 8),
        ("A", -74, 5, "walk", 10),
        ("B", -34, 5, "idle", 8),
        ("A", 135, 5, "idle", 8),
    ])
    render_5shot_episode(
        slug=SLUG,
        shot_fns=[shot_1_train_aisle, shot_2_window_table, shot_3_station_platform, shot_4_train_departing, shot_5_quiet_continuation],
        captions=CAPTIONS,
        cover_title_lines=["有些人的出现", "只是陪你走一段夜路"],
        cover_subtitle="不必遗憾到站告别，那段路曾被温柔照亮",
        hero_shot_idx=0,
    )


if __name__ == "__main__":
    main()
