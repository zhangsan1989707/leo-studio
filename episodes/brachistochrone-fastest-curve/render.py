#!/opt/homebrew/bin/python3.13
"""
「星轨几何诗」(geo-poetry) Pilot 01
Slug: brachistochrone-fastest-curve
Title: 两点之间，直线真的最快吗？（最速降线 · 摆线）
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

SLUG = "brachistochrone-fastest-curve"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG
DUR = 30.0

CAPTIONS = [
    (0.0, 5.0, "两点之间，直线真的最快吗？", ["直线", "最快"]),
    (5.0, 12.0, "先向下俯冲的弧线，反而最先抵达终点", ["先向下俯冲", "最先抵达"]),
    (12.0, 18.2, "无论从哪一处出发，它们都在同一瞬间到达", ["同一瞬间到达"]),
    (18.2, 24.8, "下沉不是走弯路，是在为远方积蓄势能", ["积蓄势能"]),
    (24.8, 30.0, "看似最直的路，往往不是最快到达的路", ["最直的路", "最快到达"]),
]

BACKDROP = make_celestial_backdrop(seed=202612131)

# Exact cycloid geometry (R=162 -> dx = pi*R = 508.9, dy = 2*R = 324)
R_CYC = 162.0
X_START = -math.pi * R_CYC * 0.5
Y_START = -R_CYC
X_END = math.pi * R_CYC * 0.5
Y_END = R_CYC


def cycloid_pt(theta: float) -> tuple[float, float]:
    x = X_START + R_CYC * (theta - math.sin(theta))
    y = Y_START + R_CYC * (1.0 - math.cos(theta))
    return x, y


def line_pt(u: float) -> tuple[float, float]:
    return lerp(X_START, X_END, u), lerp(Y_START, Y_END, u)


def render_frame(frame_idx: int, with_captions: bool = True) -> Image.Image:
    t = frame_idx / FPS
    canvas = BACKDROP.copy()
    d = ImageDraw.Draw(canvas, "RGBA")

    # 2D -> 3D camera transition starting at t = 18.0s
    leap = ease_io((t - 18.0) / 3.4) if t > 18.0 else 0.0
    yaw = leap * (0.42 + 0.28 * math.sin((t - 18.0) * 0.55))
    pitch = leap * 0.48
    cx_base = W * 0.5
    cy_base = H * 0.44

    def proj(x: float, y: float, z: float = 0.0) -> tuple[float, float, float]:
        if leap < 1e-4:
            return cx_base + x, cy_base + y, 1.0
        return project_3d(x, y, z, yaw_rad=yaw, pitch_rad=pitch, cx=cx_base, cy=cy_base, cam_dist=840.0, fov=840.0)

    # Subtle bloom layer for glowing curves & 3D ribbon
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")

    # 1) Draw 3D extruded golden cycloid ribbon when leap > 0
    n_seg = 64
    thetas = [i * math.pi / n_seg for i in range(n_seg + 1)]
    if leap > 0.02:
        half_w = 56.0 * leap
        # Draw translucent 3D ribbon quads (front & back edges + glowing ribs)
        edge_f = [proj(*cycloid_pt(th), -half_w)[:2] for th in thetas]
        edge_b = [proj(*cycloid_pt(th), +half_w)[:2] for th in thetas]
        for i in range(n_seg):
            quad = [edge_f[i], edge_f[i + 1], edge_b[i + 1], edge_b[i]]
            d.polygon(quad, fill=(247, 185, 85, int(48 * leap)))
            if i % 4 == 0:
                d.line((edge_f[i], edge_b[i]), fill=(255, 224, 152, int(90 * leap)), width=1)
        gd.line(edge_f, fill=(*GOLD, int(185 * leap)), width=6)
        gd.line(edge_b, fill=(*GOLD, int(130 * leap)), width=4)
        d.line(edge_f, fill=(255, 238, 195, int(235 * leap)), width=2)
        d.line(edge_b, fill=(*GOLD, int(180 * leap)), width=2)

    # 2) Straight path (fades subtly during tautochrone & 3D finale)
    line_alpha = 1.0 if t < 12.0 else (1.0 - ease_io((t - 12.0) / 1.4) * 0.72)
    if line_alpha > 0.05:
        l_pts = [proj(*line_pt(i / 40.0), 0.0)[:2] for i in range(41)]
        gd.line(l_pts, fill=(*SILVER, int(85 * line_alpha)), width=6)
        d.line(l_pts, fill=(*SILVER, int(195 * line_alpha)), width=2)

    # 3) Main glowing cycloid curve
    c_pts = [proj(*cycloid_pt(th), 0.0)[:2] for th in thetas]
    gd.line(c_pts, fill=(*GOLD, 165), width=8)
    d.line(c_pts, fill=(255, 236, 186, 245), width=3)

    # Endpoints A & B
    ax, ay, _ = proj(X_START, Y_START, 0.0)
    bx, by, _ = proj(X_END, Y_END, 0.0)
    d.ellipse((ax - 6, ay - 6, ax + 6, ay + 6), fill=(*WHITE, 235))
    d.ellipse((bx - 7, by - 7, bx + 7, by + 7), fill=(*GOLD, 250))
    if t < 18.5:
        a_ep = int(220 * (1.0 - clamp((t - 17.0) / 1.5)))
        d.text((ax - 24, ay - 36), "起点", font=font("zh", 20), fill=(*SILVER, a_ep))
        d.text((bx - 20, by + 18), "终点", font=font("zh", 20), fill=(*GOLD, a_ep))

    # Composite curve glow before spheres
    canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(radius=6)))
    d = ImageDraw.Draw(canvas, "RGBA")

    # -----------------------------------------------------------------------
    # ACT 1 (0 - 5.0s): Gentle anticipation glow on both paths
    # -----------------------------------------------------------------------
    if t < 5.0:
        paste_centered(canvas, make_glow_orb(14, SILVER), ax, ay)
        paste_centered(canvas, make_glow_orb(14, GOLD), ax, ay)
        # Subtle path tags
        mx_l, my_l, _ = proj(*line_pt(0.52), 0.0)
        mx_c, my_c, _ = proj(*cycloid_pt(math.pi * 0.55), 0.0)
        d.text((mx_l + 12, my_l - 38), "直线路径", font=font("zh", 20), fill=(*SILVER, 220))
        d.text((mx_c - 64, my_c + 24), "弧线（摆线）", font=font("zh", 20), fill=(*GOLD, 245))

    # -----------------------------------------------------------------------
    # ACT 2 (5.0 - 12.0s): True Physics Race! Cycloid beats straight line by 18.5%
    # Two clean race cycles so viewers can savor the overtake
    # -----------------------------------------------------------------------
    elif t < 12.0:
        # Cycle 1: 5.0 -> 8.5s, Cycle 2: 8.5 -> 12.0s
        local_t = (t - 5.0) % 3.5
        t_cyc_dur = 2.05
        t_line_dur = t_cyc_dur * 1.186  # Exact physics ratio!

        u_cyc = clamp(local_t / t_cyc_dur)
        # Exact constant-acceleration straight line: s ~ t^2
        u_line = clamp((local_t / t_line_dur) ** 2)

        cx_p, cy_p, _ = proj(*cycloid_pt(u_cyc * math.pi), 0.0)
        lx_p, ly_p, _ = proj(*line_pt(u_line), 0.0)

        # Glowing motion trails
        if u_cyc > 0.01:
            tr_c = [proj(*cycloid_pt(u_cyc * math.pi * k / 24.0), 0.0)[:2] for k in range(25)]
            d.line(tr_c, fill=(*GOLD, 220), width=4)
        if u_line > 0.01:
            tr_l = [proj(*line_pt(u_line * k / 20.0), 0.0)[:2] for k in range(21)]
            d.line(tr_l, fill=(*CYAN, 175), width=3)

        paste_centered(canvas, make_3d_matte_sphere(15, CYAN), lx_p, ly_p)
        paste_centered(canvas, make_glow_orb(15, GOLD), cx_p, cy_p)
        paste_centered(canvas, make_3d_matte_sphere(14, GOLD), cx_p, cy_p)

        # Arrival burst ring when golden ball hits B
        if local_t >= t_cyc_dur:
            rp = clamp((local_t - t_cyc_dur) / 0.85)
            rr = lerp(14, 95, ease_out(rp))
            d.ellipse((bx - rr, by - rr, bx + rr, by + rr), outline=(*GOLD, int(230 * (1.0 - rp))), width=3)
            d.text((bx + 24, by - 16), "弧线先到", font=font("zh", 22), fill=(*GOLD, int(245 * clamp(rp * 3))))

    # -----------------------------------------------------------------------
    # ACT 3 (12.0 - 18.2s): Tautochrone Magic — 3 balls from 3 heights arrive simultaneously!
    # -----------------------------------------------------------------------
    elif t < 18.2:
        local_t = (t - 12.0) % 3.1
        t_dur = 2.05
        p = clamp(local_t / t_dur)
        starts = [
            (0.05, GOLD, "高处出发"),
            (0.32 * math.pi, CORAL, "中段出发"),
            (0.62 * math.pi, CYAN, "近处出发"),
        ]
        for th0, col, lbl in starts:
            # Exact tautochrone equation: cos(th/2) = cos(th0/2) * cos((pi/2)*p)
            c_val = math.cos(th0 * 0.5) * math.cos(math.pi * 0.5 * p)
            th = 2.0 * math.acos(clamp(c_val, -1.0, 1.0))
            px, py, _ = proj(*cycloid_pt(th), 0.0)
            paste_centered(canvas, make_glow_orb(13, col), px, py)
            paste_centered(canvas, make_3d_matte_sphere(13, col), px, py)
            if local_t < 0.9:
                sx, sy, _ = proj(*cycloid_pt(th0), 0.0)
                d.text((sx - 36, sy - 38), lbl, font=font("zh", 18), fill=(*col, int(220 * (1.0 - local_t / 0.9))))

        if local_t >= t_dur:
            rp = clamp((local_t - t_dur) / 0.85)
            rr = lerp(16, 125, ease_out(rp))
            d.ellipse((bx - rr, by - rr, bx + rr, by + rr), outline=(*GOLD, int(240 * (1.0 - rp))), width=4)
            d.text((bx - 52, by - 58), "同时抵达！", font=font("zh", 24), fill=(*GOLD, int(250 * (1.0 - rp * 0.4))))

    # -----------------------------------------------------------------------
    # ACT 4 & 5 (18.2 - 30.0s): 2D -> 3D Dimensional Leap! 3D Glowing Ribbon & Racing 3D Spheres
    # -----------------------------------------------------------------------
    else:
        for idx, (z_off, col, phase_off) in enumerate([(-26.0, GOLD, 0.0), (0.0, CORAL, 0.33), (26.0, CYAN, 0.66)]):
            u = ((t - 18.2) * 0.36 + phase_off) % 1.0
            th = u * math.pi
            px, py, sc = proj(*cycloid_pt(th), z_off * leap)
            r_sp = max(9, int(15 * sc))
            paste_centered(canvas, make_glow_orb(r_sp, col), px, py)
            paste_centered(canvas, make_3d_matte_sphere(r_sp, col), px, py)

    # Subtle top-left math tag from 12s onward
    if t > 11.5:
        draw_subtle_math_tag(d, "最速降线 · 摆线（1696）", clamp((t - 11.5) / 1.2))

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
        hero_time_s=23.5,
        badge_text="星轨几何诗",
        title_16x9=("两点之间直线最快？", "这条弯路反而先到"),
        title_3x4=("直线真的最快吗", "这条弯路反而先到"),
        bottom_pill="最速降线 · 下沉是为了积蓄势能",
        short_title="两点之间直线真的最快吗",
        desc_body=(
            "两点之间，直线一定最快吗？\n\n"
            "1696 年数学家约翰·伯努利提出了著名的「最速降线」问题：在重力作用下，真正让小球最快抵达终点的不是直线，而是一条先向下俯冲的摆线。\n\n"
            "更神奇的是，无论从摆线上的哪一处同时出发，它们都会在同一瞬间抵达终点。下沉不是走弯路，是在为远方积蓄势能。\n\n"
            "👍 认同「弯路也能变成加速度」，点个「推荐」\n"
            "👉 转给那个正在经历低谷的朋友\n"
            "💬 你走过的哪一段「弯路」，后来反而成了捷径？"
        ),
        tags=["最速降线", "数学之美", "几何", "科学探索", "人生感悟"],
        pinned_comment="💬 评论区聊聊：哪一段看似「下沉」的经历，后来反而给了你最快的加速度？",
        followup_comment="💡 物理上摆线同时具备「最速降线」和「等时曲线」两大神迹——从任意高度滑下，到达底端的时间完全相同。",
        originality_md=(
            "# 原创说明（brachistochrone-fastest-curve · 星轨几何诗 01）\n\n"
            "- **数学原理**：1696 年约翰·伯努利最速降线问题（Brachistochrone / Cycloid 摆线）与等时曲线（Tautochrone）精确物理方程。\n"
            "- **原创构建**：全新选题与 30 秒一镜到底代码动画，包含物理竞速、三球等时抵达、18 秒 2D→3D 发光彩带升维及本地合成原创星轨钢琴配乐。\n"
        ),
        bgm_key_shift=0,
        bgm_tempo_bpm=82.0,
    )
    print(f"DONE_GEO_POETRY: {out_mp4}")


if __name__ == "__main__":
    main()
