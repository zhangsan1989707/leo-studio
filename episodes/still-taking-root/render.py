#!/opt/homebrew/bin/python3.13
"""
Episode 5: 《别急着否定自己，你只是还在扎根》 (75.0s, 1280x720, 30fps, Silent -an)
Style: 立体地平线剖面电影 × 地上寒冬暴雪冷蓝 vs 地下生长发光金色根系 + 真3D SDF立体人物
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path("/Users/USER/project/kepu-video")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.core.cinema3d_lib import (
    Camera3D, H, SDFCharacterBank, W,
    composite_layer, render_5shot_episode,
)

SLUG = "still-taking-root"
BANK = SDFCharacterBank()


def _draw_cutaway_world(
    cam: Camera3D,
    t: float,
    *,
    root_growth: float = 1.0,  # 0.0 -> 1.0 animated growth progress
    dawn: float = 0.0,         # 0.0 = cold winter night, 1.0 = golden sunrise thaw
    snow_density: int = 75,
    show_buds: bool = False,
    show_person: bool = True,
) -> Image.Image:
    img = Image.new("RGBA", (W, H), (10, 18, 34, 255))
    draw = ImageDraw.Draw(img)

    # Project ground horizon line for sky gradient split
    p_hor = cam.project((0.0, 0.35, 16.0))
    hor_y = int(max(40, min(H - 40, p_hor[1] if p_hor else H * 0.48)))

    for y in range(hor_y):
        u = y / max(1, hor_y)
        r = int((12 + 34 * u) * (1.0 - dawn) + (42 + 200 * (u ** 1.6)) * dawn)
        g = int((26 + 52 * u) * (1.0 - dawn) + (46 + 130 * (u ** 1.5)) * dawn)
        b = int((56 + 68 * u) * (1.0 - dawn) + (82 + 48 * u) * dawn)
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

    # Golden sunrise disc on dawn shot
    if dawn > 0.15:
        def _sun(sd: ImageDraw.ImageDraw) -> None:
            ps = cam.project((3.8, 1.5 + dawn * 1.4, 28.0))
            if ps:
                for rad, a in [(220, int(55 * dawn)), (130, int(95 * dawn)), (65, int(175 * dawn))]:
                    sd.ellipse([ps[0] - rad, ps[1] - rad, ps[0] + rad, ps[1] + rad], fill=(255, 218, 138, a))
        img = composite_layer(img, _sun, blur_radius=18)
        draw = ImageDraw.Draw(img)

    # Distant mountain ridge
    m_pts = [(0, hor_y)]
    for x in range(0, W + 40, 40):
        mh = 46 + 26 * math.sin(x * 0.008) + 15 * math.cos(x * 0.021)
        m_pts.append((x, hor_y - mh))
    m_pts.append((W, hor_y))
    draw.polygon(m_pts, fill=(int(30 + 36 * dawn), int(52 + 22 * dawn), int(82 - 12 * dawn), 255))

    # 3D Snowy ground top plane
    snow_top = cam.project_poly([(-12, 0.25, 0.0), (12, 0.25, 0.0), (16, 0.35, 18.0), (-16, 0.35, 18.0)])
    if snow_top:
        sc = (int(195 + 40 * dawn), int(218 + 14 * dawn), int(238 - 18 * dawn), 255)
        draw.polygon(snow_top[0], fill=sc, outline=(235, 244, 255, 255))

    # 3D Geological Underground Cutaway strata
    strata_cols = [
        (0.25, -0.22, (140, 174, 200, 255)),
        (-0.22, -1.3, (34, 27, 30, 255)),
        (-1.3, -2.8, (25, 19, 21, 255)),
        (-2.8, -6.5, (15, 11, 15, 255)),
    ]
    for y_hi, y_lo, col in strata_cols:
        ps = cam.project_poly([(-12.0, y_hi, 0.0), (12.0, y_hi, 0.0), (12.0, y_lo, 0.0), (-12.0, y_lo, 0.0)])
        if ps:
            draw.polygon(ps[0], fill=col)

    # Above-ground lone winter tree + optional glowing golden spring buds
    bud_pts: list[tuple[float, float]] = []

    def draw_branch(x0: float, y0: float, z0: float, angle: float, length: float, depth: int, width: float) -> None:
        if depth <= 0:
            if show_buds:
                pb = cam.project((x0, y0, z0))
                if pb:
                    bud_pts.append((pb[0], pb[1]))
            return
        x1 = x0 + math.sin(angle) * length
        y1 = y0 + math.cos(angle) * length
        p0, p1 = cam.project((x0, y0, z0)), cam.project((x1, y1, z0))
        if p0 and p1:
            draw.line([(p0[0], p0[1]), (p1[0], p1[1])], fill=(30, 40, 56, 255), width=max(1, int(width)))
            draw.line([(p0[0], p0[1] - 1), (p1[0], p1[1] - 1)], fill=(205, 228, 248, 185), width=1)
        draw_branch(x1, y1, z0, angle - 0.48, length * 0.70, depth - 1, width * 0.68)
        draw_branch(x1, y1, z0, angle + 0.44, length * 0.68, depth - 1, width * 0.68)

    draw_branch(0.0, 0.25, 0.2, 0.03, 1.05, 5, 12)

    if show_buds and bud_pts:
        def _buds(bd: ImageDraw.ImageDraw) -> None:
            for bx, by in bud_pts:
                bd.ellipse([bx - 5, by - 5, bx + 5, by + 5], fill=(255, 218, 112, 235))
        img = composite_layer(img, _buds, blur_radius=2)

    # Soft underground amber glow behind growing golden roots
    pulse = 0.85 + 0.15 * math.sin(t * 2.4)
    if root_growth > 0.05:
        def _rg(rd: ImageDraw.ImageDraw) -> None:
            pc = cam.project((0.0, -1.6, 0.0))
            if pc:
                rx = int(310 * root_growth)
                ry = int(210 * root_growth)
                rd.ellipse([pc[0] - rx, pc[1] - ry, pc[0] + rx, pc[1] + ry], fill=(255, 148, 38, int(52 * pulse * root_growth)))
        img = composite_layer(img, _rg, blur_radius=36)
        draw = ImageDraw.Draw(img)

        # Animated recursive 3D glowing golden root network!
        max_levels = 5.0 * root_growth

        def draw_root(x0: float, y0: float, z0: float, angle: float, length: float, level: float, width: float) -> None:
            if level <= 0.05:
                return
            seg_frac = min(1.0, level)
            x1 = x0 + math.sin(angle) * length * seg_frac
            y1 = y0 - math.cos(angle) * length * seg_frac
            z1 = z0 + math.sin(angle * 2.0) * 0.12 * seg_frac
            p0, p1 = cam.project((x0, y0, z0)), cam.project((x1, y1, z1))
            if p0 and p1:
                draw.line([(p0[0], p0[1]), (p1[0], p1[1])], fill=(255, 165, 48, 255), width=max(3, int(width * 2.1)))
                draw.line([(p0[0], p0[1]), (p1[0], p1[1])], fill=(255, 236, 165, 255), width=max(1, int(width)))
            if level > 1.0:
                draw_root(x1, y1, z1, angle - 0.48, length * 0.75, level - 1.0, width * 0.70)
                draw_root(x1, y1, z1, angle + 0.44, length * 0.74, level - 1.0, width * 0.70)

        draw_root(0.0, 0.15, 0.0, -0.20, 0.94, max_levels, 9)
        draw_root(0.0, 0.15, 0.0, 0.22, 0.96, max_levels, 9)

    # True 3D SDF traveler holding warm golden lantern on the snowy ridge beside the tree
    if show_person:
        img = BANK.place(
            img, cam, -1.65, 0.26, 0.85,
            char_id="B", height=1.35, yaw=28, pitch=4, pose="lantern_warm",
            phase=t * 0.25, n_buckets=8, tint_rgb=(1.02, 1.02, 1.08) if dawn < 0.3 else (1.14, 1.04, 0.88),
        )

    # 3D Falling snow above ground + rising golden embers underground
    def _particles(pd: ImageDraw.ImageDraw) -> None:
        rng_p = np.random.default_rng(505)
        for i in range(snow_density):
            px = float(rng_p.uniform(-8.5, 8.5))
            pz = float(rng_p.uniform(-2.0, 8.0))
            py = 0.35 + ((float(rng_p.uniform(0.0, 4.8)) - t * 0.85) % 4.8)
            ps = cam.project((px + math.sin(t + i) * 0.18, py, pz))
            if ps:
                r = max(1, int(14 / max(1.5, ps[2])))
                pd.ellipse([ps[0] - r, ps[1] - r, ps[0] + r, ps[1] + r], fill=(235, 246, 255, 195))
        if root_growth > 0.1:
            for i in range(int(55 * root_growth)):
                px = float(rng_p.uniform(-4.5, 4.5))
                py = -4.0 + ((float(rng_p.uniform(0.0, 3.8)) + t * 0.48) % 3.8)
                ps = cam.project((px, py, -0.05))
                if ps:
                    r = max(2, int(2.5 + (i % 3)))
                    pd.ellipse([ps[0] - r, ps[1] - r, ps[0] + r, ps[1] + r], fill=(255, 224, 130, 220))
    return composite_layer(img, _particles, blur_radius=0)


# Shot 1 (0-15s): 35mm 地上寒冬风雪，孤树与提灯人伫立雪坡，看似寂静无声
def shot_1_winter_surface(u: float, t: float) -> Image.Image:
    cam = Camera3D(eye=(-0.8 + u * 0.8, 1.85 - u * 0.35, -8.5 + u * 1.2), target=(0.0, 1.35, 1.5), fov_deg=50.0)
    return _draw_cutaway_world(cam, t, root_growth=0.0, dawn=0.0, snow_density=95, show_person=True)


# Shot 2 (15-30s): 镜头缓缓下沉穿过地平线，揭开冻土之下第一缕金色根芽
def shot_2_descend_horizon(u: float, t: float) -> Image.Image:
    cam = Camera3D(eye=(0.0, 1.50 - u * 1.55, -9.2), target=(0.0, 0.9 - u * 1.2, 1.5), fov_deg=52.0)
    return _draw_cutaway_world(cam, t, root_growth=0.15 + u * 0.45, dawn=0.0, snow_density=70, show_person=True)


# Shot 3 (30-45s): 50mm 地下深层推镜，金色根系在黑暗泥土里不断向深处生长蔓延
def shot_3_roots_growing_deep(u: float, t: float) -> Image.Image:
    cam = Camera3D(eye=(0.0, -1.25 - u * 0.35, -8.2 + u * 1.4), target=(0.0, -1.65, 0.5), fov_deg=48.0)
    return _draw_cutaway_world(cam, t, root_growth=0.58 + u * 0.42, dawn=0.0, snow_density=40, show_person=False)


# Shot 4 (45-60s): 28mm 立体地平线全貌，地上风雪依旧，地下已是璀璨庞大的金色根网
def shot_4_split_master_shot(u: float, t: float) -> Image.Image:
    cam = Camera3D(eye=(0.0, 0.25, -10.6 + u * 0.8), target=(0.0, -0.20, 2.0), fov_deg=54.0)
    return _draw_cutaway_world(cam, t, root_growth=1.0, dawn=u * 0.25, snow_density=65, show_person=True)


# Shot 5 (60-75s): 28mm 晨曦破晓拉远，金色朝阳映亮雪山，枝头绽放点点金芽
def shot_5_sunrise_thaw(u: float, t: float) -> Image.Image:
    cam = Camera3D(eye=(0.0, 0.45 + u * 0.45, -10.0 - u * 1.4), target=(0.0, 0.15, 2.5), fov_deg=54.0)
    return _draw_cutaway_world(cam, t, root_growth=1.0, dawn=0.35 + u * 0.65, snow_density=25, show_buds=True, show_person=True)


CAPTIONS = [
    {"start": 0.6, "end": 5.2, "isTitle": True, "lines": ["别急着否定自己", "你只是还在扎根"]},
    {"start": 6.0, "end": 13.8, "lines": ["有时候你会觉得，自己努力了很久", "却好像什么都没改变，四周依然很冷"]},
    {"start": 15.8, "end": 22.0, "lines": ["别只盯着地面上的荒芜", "把视线往下挪一点，看看看不见的地方"]},
    {"start": 23.0, "end": 29.0, "lines": ["在厚厚的冻土下面", "你熬过的每一个夜，都在悄悄长出新的根系"]},
    {"start": 30.8, "end": 37.2, "lines": ["竹子用了四年时间，只长高了三厘米", "但它在看不见的地下，已经延伸了几百米"]},
    {"start": 38.2, "end": 44.0, "lines": ["所有让你焦虑的停滞期", "其实都是在积蓄撑起未来的力量"]},
    {"start": 45.8, "end": 52.2, "lines": ["你走过的弯路、吞下的委屈、坚持的日常", "没有一步是白费的"]},
    {"start": 53.2, "end": 59.0, "lines": ["根扎得越深，未来的风雪", "就越难把你吹倒"]},
    {"start": 60.8, "end": 67.8, "lines": ["天快亮了，请再给自己一点耐心", "你的花期，只是来得晚一点"]},
    {"start": 68.6, "end": 73.8, "lines": ["沉住气，慢慢来", "你正在变成更好的自己"]},
]


def main() -> None:
    BANK.prebake([
        ("B", 28, 4, "lantern_warm", 8),
    ])
    render_5shot_episode(
        slug=SLUG,
        shot_fns=[shot_1_winter_surface, shot_2_descend_horizon, shot_3_roots_growing_deep, shot_4_split_master_shot, shot_5_sunrise_thaw],
        captions=CAPTIONS,
        cover_title_lines=["别急着否定自己", "你只是还在扎根"],
        cover_subtitle="看不见的地下，正在悄悄积蓄力量",
        hero_shot_idx=3,
    )


if __name__ == "__main__":
    main()
