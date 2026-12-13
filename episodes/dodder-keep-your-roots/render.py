#!/opt/homebrew/bin/python3.13
"""
Episode: dodder-keep-your-roots (50.0s, 1280x720, 30fps)
Original "Nocturnal Slate & Lantern Gold" visual essay on Dodder (Cuscuta, Science 2006):
Rootless vine sniffing host volatiles -> Coiling & piercing with haustoria ->
Severing its own roots -> Straining the host -> Healthy love as two trees with their own roots.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _visual_essay_lib import (
    HEIGHT,
    ROOT,
    WIDTH,
    clamp,
    draw_lonely_black_figure,
    draw_mist_tag,
    draw_ref_footer,
    draw_stacked_caption,
    encode_video_with_bgm,
    get_caption_from_schedule,
    get_font,
    make_nocturnal_bg,
    smooth,
    smooth_out,
    write_publish_kit,
)

SLUG = "dodder-keep-your-roots"
OUT_DIR = ROOT / "out" / SLUG
DURATION = 50.0

BG_DARK = make_nocturnal_bg(WIDTH, HEIGHT, star_count=80, seed=41.2)

SCHEDULE = [
    (0, 120, [([("有一种植物，找到依靠后第一件事就是", False), ("扔掉自己的根", True)], "One plant drops its own roots the moment it finds support")]),
    (120, 265, [([("《Science》2006 发现：菟丝子没有叶绿素，靠嗅觉寻寄主", False)], "Science (2006): chlorophyll-free dodder sniffs out host plants")]),
    (265, 420, [([("短短几天，它缠上树干、扎进吸器，随即自断地底的根", False)], "Within days it coils, pierces with haustoria, and severs its roots")]),
    (420, 575, [([("从此全部养分都靠对方供给，直到把寄主一点点拖垮", False)], "Living purely off the host until both begin to bend and wither")]),
    (575, 735, [([("人在亲密关系里，有时也会悄悄活成一株菟丝子", False)], "In love, we sometimes quietly turn into dodder vines ourselves")]),
    (735, 905, [([("以为找到依靠，就把情绪、生活和根基全都交了出去", False)], "Handing over every mood, habit, and anchor to someone else")]),
    (905, 1065, [([("可谁也承不起另一整个人生的全部重量", False)], "Yet no single person can carry the entire weight of another life")]),
    (1065, 1225, [([("真正长久的关系，从来不是一株藤缠死一棵树", False)], "Lasting love is never one vine suffocating a single tree")]),
    (1225, 1365, [([("而是两棵树各自扎稳地底的根，枝叶在风里轻轻相触", False)], "It is two trees rooted deep in the earth, touching in the breeze")]),
    (1365, 1500, [
        ([("别为了靠近谁，扔掉自己的根", False)], "Never cut your own roots just to lean closer—"),
        ([("好的爱，是", False), ("两棵树各自扎根", True)], "true love is two trees standing strong side by side"),
    ]),
]


def draw_tree(canvas: Image.Image, cx: float, ground_y: float, height: float, color_trunk: tuple, color_canopy: tuple, lean: float = 0.0, root_strength: float = 1.0):
    d = ImageDraw.Draw(canvas, "RGBA")
    top_x = cx + lean * 42
    top_y = ground_y - height
    # Trunk
    d.polygon([
        (cx - 14, ground_y),
        (cx + 14, ground_y),
        (top_x + 6, top_y),
        (top_x - 6, top_y),
    ], fill=color_trunk)
    # Canopy circles
    for ox, oy, rr in ((0, -28, 52), (-38, -8, 38), (38, -8, 38), (-20, -48, 34), (22, -46, 34)):
        d.ellipse((top_x + ox - rr, top_y + oy - rr, top_x + ox + rr, top_y + oy + rr), fill=color_canopy)
    # Roots underground
    if root_strength > 0.05:
        ra = int(210 * root_strength)
        rc = (168, 136, 94, ra)
        for dx, dy in ((-68, 42), (-36, 56), (0, 62), (38, 54), (70, 40)):
            d.line((cx, ground_y, cx + dx * root_strength, ground_y + dy * root_strength), fill=rc, width=3)


def render_frame(frame: int) -> Image.Image:
    canvas = BG_DARK.copy()
    d = ImageDraw.Draw(canvas, "RGBA")
    ground_y = 560

    if frame < 575:
        # Ground horizon
        d.line((120, ground_y, WIDTH - 120, ground_y), fill=(96, 132, 148, 165), width=2)
        d.rectangle((120, ground_y, WIDTH - 120, HEIGHT - 50), fill=(10, 18, 26, 150))

        # Host tree on right
        strain = smooth(frame, 360, 560, 0.0, 1.0)
        can_col = (int(84 - 30 * strain), int(152 - 58 * strain), int(132 - 42 * strain), 215)
        draw_tree(canvas, 780, ground_y, 235, (112, 96, 84, 235), can_col, lean=-0.55 * strain, root_strength=1.0)

        # Volatile scent ripples from host tree (0..265)
        if frame < 300:
            for k in range(3):
                rr = ((frame * 3.2 + k * 75) % 240) + 30
                op = max(0.0, 1.0 - rr / 270.0)
                d.ellipse((780 - rr, 410 - rr * 0.7, 780 + rr, 410 + rr * 0.7), outline=(124, 194, 198, int(130 * op)), width=2)

        # Dodder vine reaching from left (x=470) -> coiling up host (x=780)
        reach = smooth_out(frame, 30, 260, 0.0, 1.0)
        coil = smooth_out(frame, 250, 460, 0.0, 1.0)
        root_alive = smooth(frame, 310, 410, 1.0, 0.0)

        # Dodder's own vanishing root
        if root_alive > 0.02:
            for dx, dy in ((-22, 28), (0, 36), (20, 26)):
                d.line((470, ground_y, 470 + dx, ground_y + dy), fill=(214, 174, 86, int(215 * root_alive)), width=2)

        pts = []
        for i in range(45):
            u = i / 44.0
            if u <= reach:
                vx = 470 + (780 - 470) * u
                vy = ground_y - 115 * math.sin(u * math.pi * 0.82)
                pts.append((vx, vy))
        if len(pts) >= 2:
            # Fade base stem once roots sever
            stem_alpha = int(235 * (0.25 + 0.75 * root_alive))
            d.line(pts, fill=(238, 194, 84, stem_alpha), width=4)

        if coil > 0.02:
            cpts = []
            steps = int(60 * coil)
            for i in range(steps):
                u = i / 59.0
                hx = 780 - 22 * strain * u + math.sin(u * 18.0) * 18
                hy = ground_y - 40 - u * 185
                cpts.append((hx, hy))
            if len(cpts) >= 2:
                d.line(cpts, fill=(242, 198, 86, 240), width=4)
            if frame >= 310:
                draw_mist_tag(canvas, 470, 620, "自断根系", "Roots severed", smooth_out(frame, 310, 355, 0.0, 1.0), compact=True)
                draw_mist_tag(canvas, 980, 420, "吸器扎入寄主", "Haustoria attached", smooth_out(frame, 290, 335, 0.0, 1.0), compact=True)

    elif frame < 1065:
        # Act 2: Two figures, one leaning heavily onto the other
        op = smooth_out(frame, 575, 620, 0.0, 1.0)
        d.line((180, 610, WIDTH - 180, 610), fill=(92, 126, 142, int(150 * op)), width=2)
        draw_lonely_black_figure(canvas, WIDTH * 0.5 + 32, 610, scale=1.12, opacity=op, rim_color=(148, 192, 212), rim_strength=0.82, halo_intensity=0.25, phase=frame * 0.06)
        draw_lonely_black_figure(canvas, WIDTH * 0.5 - 32, 610, scale=1.02, opacity=op, rim_color=(214, 146, 108), rim_strength=0.72, halo_intensity=0.15, phase=frame * 0.08)
        draw_mist_tag(canvas, WIDTH * 0.5 - 275, 425, "交出全部情绪", "Handing over everything", op, compact=True)
        draw_mist_tag(canvas, WIDTH * 0.5 + 275, 425, "难以独自承受", "Too heavy for one", op, compact=True)

    else:
        # Act 3: Two strong independent trees with deep glowing roots + two figures standing side by side
        t = smooth_out(frame, 1065, 1340, 0.0, 1.0)
        d.line((120, ground_y, WIDTH - 120, ground_y), fill=(116, 156, 174, 185), width=2)
        d.rectangle((120, ground_y, WIDTH - 120, HEIGHT - 50), fill=(10, 18, 26, 165))
        draw_tree(canvas, WIDTH * 0.5 - 120, ground_y, 225, (124, 106, 90, 235), (86, 158, 146, 200), lean=0.18, root_strength=t)
        draw_tree(canvas, WIDTH * 0.5 + 120, ground_y, 225, (124, 106, 90, 235), (222, 182, 92, 200), lean=-0.18, root_strength=t)

        draw_lonely_black_figure(canvas, WIDTH * 0.5 - 78, ground_y, scale=0.95, opacity=1.0, rim_color=(158, 212, 228), rim_strength=0.92, halo_color=(138, 198, 218), halo_intensity=0.35 + 0.45 * t, phase=frame * 0.06)
        draw_lonely_black_figure(canvas, WIDTH * 0.5 + 78, ground_y, scale=0.95, opacity=1.0, rim_color=(252, 220, 128), rim_strength=0.95, halo_color=(248, 204, 96), halo_intensity=0.35 + 0.55 * t, phase=frame * 0.06 + 1.2)

    cap = get_caption_from_schedule(frame, SCHEDULE)
    if cap is not None:
        lines, op, dy = cap
        draw_stacked_caption(canvas, lines, op, dy)

    if frame < 575:
        draw_ref_footer(canvas, "科学来源：Runyon et al., Science (2006) 菟丝子寄生化学趋向性研究", "Volatile chemical cues guide host location in Cuscuta", show_illustrative=True)
    elif frame >= 1365:
        draw_ref_footer(canvas, "参考：Runyon et al., Science (2006) · 独立亲密关系隐喻", "")

    return canvas.convert("RGB")


def render_covers():
    im16 = make_nocturnal_bg(WIDTH, HEIGHT, star_count=85, seed=41.2)
    d = ImageDraw.Draw(im16, "RGBA")
    d.line((120, 580, WIDTH - 120, 580), fill=(116, 156, 174, 185), width=2)
    draw_tree(im16, WIDTH * 0.5 - 115, 580, 210, (124, 106, 90, 235), (86, 158, 146, 205), lean=0.18, root_strength=1.0)
    draw_tree(im16, WIDTH * 0.5 + 115, 580, 210, (124, 106, 90, 235), (222, 182, 92, 205), lean=-0.18, root_strength=1.0)
    draw_stacked_caption(im16, [
        ([("别为了靠近谁", False)], "Never cut your own roots"),
        ([("扔掉自己的", False), ("根", True)], "just to lean closer"),
    ], 1.0, top_y=44.0)
    im16.convert("RGB").save(OUT_DIR / "cover.png", format="PNG", optimize=True)

    cw, ch = 1080, 1260
    im67 = make_nocturnal_bg(cw, ch, star_count=90, seed=41.2)
    d = ImageDraw.Draw(im67, "RGBA")
    gy = 900
    d.line((100, gy, cw - 100, gy), fill=(116, 156, 174, 185), width=3)
    draw_tree(im67, cw * 0.5 - 135, gy, 245, (124, 106, 90, 235), (86, 158, 146, 205), lean=0.22, root_strength=1.0)
    draw_tree(im67, cw * 0.5 + 135, gy, 245, (124, 106, 90, 235), (222, 182, 92, 205), lean=-0.22, root_strength=1.0)
    draw_lonely_black_figure(im67, cw * 0.5 - 88, gy, scale=1.05, rim_color=(158, 212, 228), rim_strength=0.92, halo_color=(138, 198, 218), halo_intensity=0.75)
    draw_lonely_black_figure(im67, cw * 0.5 + 88, gy, scale=1.05, rim_color=(252, 218, 126), rim_strength=0.95, halo_color=(248, 204, 96), halo_intensity=0.82)

    f_badge = get_font("zh", 28)
    btxt = "植物隐喻 · 视觉科普"
    bw = d.textlength(btxt, font=f_badge) + 36
    d.rounded_rectangle((56, 56, 56 + bw, 108), radius=10, fill=(18, 36, 48, 215), outline=(120, 178, 198, 165), width=2)
    d.text((74, 66), btxt, font=f_badge, fill=(216, 238, 246, 245))

    f_top, f_big = get_font("zh", 74), get_font("zh", 104)
    l1, l2 = "别为了靠近谁", "扔掉自己的根"
    d.text((cw * 0.5 - d.textlength(l1, font=f_top) * 0.5, 168), l1, font=f_top, fill=(246, 250, 252, 255), stroke_width=4, stroke_fill=(6, 12, 18, 245))
    d.text((cw * 0.5 - d.textlength(l2, font=f_big) * 0.5, 286), l2, font=f_big, fill=(255, 228, 124, 255), stroke_width=5, stroke_fill=(10, 16, 24, 245))

    f_sub = get_font("zh", 40)
    stxt = "菟丝子启示 · 好的爱是两棵树各自扎根"
    sw = d.textlength(stxt, font=f_sub) + 48
    d.rounded_rectangle((cw * 0.5 - sw * 0.5, 1084, cw * 0.5 + sw * 0.5, 1158), radius=16, fill=(10, 20, 30, 225), outline=(240, 196, 98, 190), width=2)
    d.text((cw * 0.5 - d.textlength(stxt, font=f_sub) * 0.5, 1098), stxt, font=f_sub, fill=(248, 232, 178, 255))
    im67.convert("RGB").save(OUT_DIR / "cover_shipinhao_6x7.png", format="PNG", optimize=True)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    render_covers()
    encode_video_with_bgm(OUT_DIR / f"{SLUG}.mp4", DURATION, render_frame)
    write_publish_kit(
        out_dir=OUT_DIR,
        slug=SLUG,
        duration_sec=DURATION,
        short_title="别为靠近谁扔掉自己的根",
        douyin_title="Science研究菟丝子：找到依靠就扔掉根，反而会拖垮彼此，好的爱是各自扎根",
        desc_body=(
            "《Science》2006 年研究过一种奇特的植物——菟丝子。它没有叶绿素，发芽后循着气味缠上寄主树干、扎进吸器，第一件事就是自断地底的根。\n"
            "从此全部养分都靠对方供给，直到把整棵树一点点拖垮。\n\n"
            "亲密关系里也一样：把情绪、安全感和全部重量都交给另一个人，只会让彼此都喘不过气。\n"
            "别为了靠近谁，扔掉自己的根。好的爱，是两棵树各自扎根，枝叶在风里轻轻相触。\n\n"
            "👍 认同「势均力敌、各自扎根」，点个「推荐」\n"
            "👉 转给那个值得一起长成大树的人\n"
            "💬 你心目中最好的亲密关系是什么样子？"
        ),
        tags=["植物科普", "亲密关系", "独立成长", "视觉科普", "治愈"],
        pinned_comment="💬 你觉得好的关系，是「融为一体」还是「两棵树各自扎根」？",
        followup_comment="💡 只有各自站在稳固的泥土里，风来的时候，枝叶的相拥才不会变成互相拖拽。",
        collection_name="科学浪漫与视觉科普",
    )


if __name__ == "__main__":
    main()
