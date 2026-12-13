#!/opt/homebrew/bin/python3.13
"""
「星轨几何诗」(geo-poetry) Pilot 02
Slug: golden-angle-1375
Title: 偏转 137.5°，谁也不用挡住谁的光（黄金角 · 斐波那契螺旋）
Format: 1280x720 (16:9), 30fps, 30.0s, H.264/AAC (-14 LUFS)
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _geo_poetry_lib import (
    CORAL,
    CYAN,
    FPS,
    GOLD,
    H,
    ROSE,
    ROOT,
    SILVER,
    W,
    WHITE,
    clamp,
    draw_geo_poetry_caption,
    draw_subtle_math_tag,
    ease_io,
    ease_out,
    font,
    lerp,
    lerp_rgb,
    make_3d_matte_sphere,
    make_celestial_backdrop,
    make_glow_orb,
    paste_centered,
    project_3d,
    render_geo_poetry_episode,
)

SLUG = "golden-angle-1375"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG
DUR = 30.0

CAPTIONS = [
    (0.0, 5.2, "如果每一步都按 90° 整齐排列，反而会互相挡住", ["90°", "互相挡住"]),
    (5.2, 12.0, "直到把角度偏转到 137.5°——大自然最完美的黄金角", ["137.5°", "黄金角"]),
    (12.0, 17.8, "每一颗种子，都恰好落在别人留出的空隙里", ["留出的空隙"]),
    (17.8, 24.8, "当维度展开，每一份错位都长成了盛开", ["维度展开", "长成了盛开"]),
    (24.8, 30.0, "偏转一个刚刚好的角度，谁也不用挡住谁的光", ["刚刚好的角度", "挡住谁的光"]),
]

BACKDROP = make_celestial_backdrop(seed=202612132)
GOLDEN_DEG = 137.507764
N_SEEDS = 210
MAX_R = 232.0


def render_frame(frame_idx: int, with_captions: bool = True) -> Image.Image:
    t = frame_idx / FPS
    canvas = BACKDROP.copy()
    d = ImageDraw.Draw(canvas, "RGBA")

    # Determine divergence angle theta_deg over time
    if t < 2.8:
        angle_deg = 90.0
        n_vis = int(lerp(24, N_SEEDS, ease_out(t / 2.2)))
    elif t < 5.2:
        angle_deg = lerp(90.0, 120.0, ease_io((t - 2.8) / 1.4))
        n_vis = N_SEEDS
    elif t < 11.8:
        # Mesmerizing continuous sweep 120.0° -> 137.508°
        angle_deg = lerp(120.0, GOLDEN_DEG, ease_io((t - 5.2) / 5.4))
        n_vis = N_SEEDS
    else:
        angle_deg = GOLDEN_DEG
        n_vis = N_SEEDS

    # 2D -> 3D dimensional bloom starting at t = 17.8s
    leap = ease_io((t - 17.8) / 3.6) if t > 17.8 else 0.0
    yaw = leap * (0.45 + (t - 17.8) * 0.32)
    pitch = leap * 0.88
    cx_base = W * 0.5
    cy_base = H * 0.44 + leap * 24.0

    # Ambient golden radial halo behind center
    if t >= 10.5:
        ha = clamp((t - 10.5) / 2.5)
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov, "RGBA")
        r_h = int(lerp(180, 260, leap))
        od.ellipse((cx_base - r_h, cy_base - r_h * 0.82, cx_base + r_h, cy_base + r_h * 0.82), fill=(247, 185, 85, int(42 * ha)))
        canvas.alpha_composite(ov.filter(ImageFilter.GaussianBlur(radius=28)))
        d = ImageDraw.Draw(canvas, "RGBA")

    # Compute 3D coordinates of all seeds
    angle_rad = math.radians(angle_deg)
    spin_2d = t * 0.14 if leap < 0.1 else 0.0
    seeds_3d: list[tuple[float, float, float, float, int]] = []  # (depth_z, sx, sy, scale, idx)
    pts_2d_map: dict[int, tuple[float, float]] = {}

    for i in range(1, n_vis + 1):
        u = math.sqrt(i / float(N_SEEDS))
        r = u * MAX_R
        phi = i * angle_rad + spin_2d
        x = r * math.cos(phi)
        y = r * math.sin(phi)
        # In 3D bloom, lift center up into a luminous dome / celestial lotus
        z = -155.0 * leap * (1.0 - u * u) + 32.0 * leap * math.sin(u * math.pi * 2.0 - t * 1.4) * 0.18
        if leap < 1e-4:
            sx, sy, sc = cx_base + x, cy_base + y, 1.0
            z_sort = 0.0
        else:
            # Rotate to get depth for proper painter's algorithm sorting
            cyw, syw = math.cos(yaw), math.sin(yaw)
            cph, sph = math.cos(pitch), math.sin(pitch)
            x1 = x * cyw + z * syw
            z1 = -x * syw + z * cyw
            y2 = y * cph - z1 * sph
            z2 = y * sph + z1 * cph
            sc = 820.0 / max(120.0, 840.0 + z2)
            sx, sy = cx_base + x1 * sc, cy_base + y2 * sc
            z_sort = z2
        seeds_3d.append((z_sort, sx, sy, sc, i))
        pts_2d_map[i] = (sx, sy)

    # Highlight Fibonacci spiral arms (step +13 and +21) during 12.0 - 18.2s
    if 12.0 <= t < 18.6:
        arm_a = int(175 * min(clamp((t - 12.0) / 1.2), clamp((18.6 - t) / 1.0)))
        for start in range(1, 14):
            chain = [pts_2d_map[k] for k in range(start, n_vis + 1, 13) if k in pts_2d_map]
            if len(chain) >= 2:
                d.line(chain, fill=(*GOLD, arm_a), width=2)
        for start in range(1, 22):
            chain = [pts_2d_map[k] for k in range(start, n_vis + 1, 21) if k in pts_2d_map]
            if len(chain) >= 2:
                d.line(chain, fill=(*CYAN, int(arm_a * 0.65)), width=1)

    # Sort back-to-front by z_sort so 3D matte spheres occlude naturally
    seeds_3d.sort(key=lambda item: -item[0])

    # Color transition: cool silver-cyan when misaligned -> radiant gold/coral/rose at 137.5° & 3D bloom
    harmony = clamp(1.0 - abs(angle_deg - GOLDEN_DEG) / 12.0)
    for z_sort, sx, sy, sc, idx in seeds_3d:
        u = math.sqrt(idx / float(N_SEEDS))
        if harmony < 0.2:
            col = lerp_rgb(SILVER, CYAN, u)
        else:
            # Radiant golden core transitioning to warm coral-rose petals at outer rim
            petal_col = lerp_rgb(GOLD, ROSE if leap > 0.25 else CORAL, clamp((u - 0.35) / 0.65))
            col = lerp_rgb(SILVER, petal_col, harmony)

        base_r = lerp(5.0, 10.5, u * 0.65 + 0.35) * sc
        ri = max(4, int(round(base_r)))
        if leap > 0.15:
            # True 3D PBR matte-shaded spheres!
            paste_centered(canvas, make_3d_matte_sphere(ri, col), sx, sy)
        else:
            # Crisp glowing dots
            if idx % 3 == 0 and harmony > 0.5:
                paste_centered(canvas, make_glow_orb(max(5, ri), col), sx, sy)
            else:
                d.ellipse((sx - ri, sy - ri, sx + ri, sy + ri), fill=(*col, 238))

    # Live angle readout in upper-right during sweep (0 - 17.5s)
    if t < 17.5:
        a_rd = int(235 * (1.0 - clamp((t - 16.0) / 1.5)))
        ang_txt = f"{angle_deg:.1f}°"
        col_rd = GOLD if abs(angle_deg - GOLDEN_DEG) < 0.5 else SILVER
        d.text((W - 220, 44), ang_txt, font=font("zh", 44), fill=(*col_rd, a_rd))
        sub_rd = "黄金角 · 零遮挡" if abs(angle_deg - GOLDEN_DEG) < 0.5 else "发散角偏转中"
        d.text((W - 220, 98), sub_rd, font=font("zh", 18), fill=(*col_rd, int(a_rd * 0.85)))

    if t > 11.0:
        draw_subtle_math_tag(d, "黄金角 · 137.508°", clamp((t - 11.0) / 1.2))

    if with_captions:
        draw_geo_poetry_caption(d, CAPTIONS, t)

    if t < 0.4 or t > DUR - 0.8:
        fade = clamp(t / 0.4) if t < 0.4 else clamp((DUR - t) / 0.8)
        canvas.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * (1.0 - fade)))))

    return canvas.convert("RGB")


def main() -> None:
    out_mp4 = render_geo_poetry_episode(
        slug=SLUG,
        ep_dir=EP_DIR,
        out_dir=OUT_DIR,
        duration=DUR,
        render_frame_fn=render_frame,
        hero_time_s=24.0,
        badge_text="星轨几何诗",
        title_16x9=("大自然藏着 137.5°", "谁也不挡谁的光"),
        title_3x4=("为什么是137.5°", "谁也不挡谁的光"),
        bottom_pill="黄金角 · 每一份错位都长成盛开",
        short_title="为什么大自然偏爱137.5度",
        desc_body=(
            "为什么向日葵、松果和花瓣，从来不会互相挡住阳光？\n\n"
            "如果每长出一片叶子都按 90° 或 120° 整齐排列，很快就会挤在几条直线上互相遮挡。只有偏转 137.508°——由黄金分割决定的「黄金角」，每一颗种子才能恰好落在别人留出的空隙里。\n\n"
            "人与人之间也一样：偏转一个刚刚好的角度，既能彼此照亮，又谁也不用挡住谁的光。\n\n"
            "👍 被大自然的数学浪漫惊艳到，点个「推荐」\n"
            "👉 转给那个让你觉得舒服不拥挤的人\n"
            "💬 你觉得最舒服的关系，是不是也像这 137.5°？"
        ),
        tags=["黄金角", "斐波那契", "数学之美", "科学探索", "人生感悟"],
        pinned_comment="💬 刚才从 120° 滑到 137.5° 瞬间对齐的那一秒，你有没有觉得特别治愈？",
        followup_comment="💡 360° ÷ φ² ≈ 137.508°，因为黄金比例 φ 是最难被分数逼近的无理数，所以种子永远不会排成重叠的直线。",
        originality_md=(
            "# 原创说明（golden-angle-1375 · 星轨几何诗 02）\n\n"
            "- **数学原理**：Vogel 叶序模型（Phyllotaxis）与黄金角 $360^\\circ / \\varphi^2 \\approx 137.508^\\circ$（13 与 21 斐波那契双螺旋）。\n"
            "- **原创构建**：全新 30 秒一镜到底代码动画，包含 90°→120°→137.5° 实时偏转奇观、双螺旋验证、18 秒 2D→3D PBR 立体穹顶绽放及本地合成原创星轨钢琴配乐。\n"
        ),
        bgm_key_shift=3,
        bgm_tempo_bpm=80.0,
    )
    print(f"DONE_GEO_POETRY: {out_mp4}")


if __name__ == "__main__":
    main()
