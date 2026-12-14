#!/opt/homebrew/bin/python3.13
"""
Episode: flower-clock-your-hour (50.0s, 1280x720, 30fps)
Original "Nocturnal Slate & Lantern Gold" visual essay on Linnaeus's Floral Clock (1751):
24-hour celestial floral clock -> 4 flowers blooming at their own hours ->
Human anxiety over a single standard timeline -> Everyone blooms at their own hour.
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

SLUG = "flower-clock-your-hour"
OUT_DIR = ROOT / "out" / SLUG
DURATION = 50.0

BG_DARK = make_nocturnal_bg(WIDTH, HEIGHT, star_count=85, seed=21.7)

SCHEDULE = [
    (0, 115, [([("1751 年，植物学家林奈提出过一座", False), ("「花钟」", True)], "In 1751, Carl Linnaeus imagined a living Floral Clock")]),
    (115, 250, [([("清晨五点牵牛花醒来，上午九点睡莲舒展", False)], "Morning glories wake at 5 a.m.; water lilies open at 9")]),
    (250, 390, [([("傍晚五点紫茉莉绽放，深夜十点昙花才亮灯", False)], "Four-o'clocks bloom at dusk; epiphyllum waits for 10 p.m.")]),
    (390, 535, [([("没有哪朵花，会因为别的花先开而慌张", False)], "No flower panics simply because another bloomed earlier")]),
    (535, 695, [([("可人总习惯把所有人，按在同一只表上", False)], "Yet humans force every life onto a single clock")]),
    (695, 860, [([("22 岁毕业、28 岁安家、30 岁稳定……慢一步就像输了", False)], "Graduate at 22, settle by 30—one step behind feels like failure")]),
    (860, 1045, [([("可有人 18 岁站上巅峰，也有人 40 岁才刚启程", False)], "Some peak at 18, while others only begin their voyage at 40")]),
    (1045, 1215, [([("黄公望画出《富春山居图》时，已经八十岁", False)], "Huang Gongwang painted his masterpiece at eighty years old")]),
    (1215, 1365, [([("每种生命都有自己的节律，不必照着别人的钟赶路", False)], "Every life keeps its own rhythm—don't race by someone else's clock")]),
    (1365, 1500, [
        ([("你不是落在了后面", False)], "You are not falling behind—"),
        ([("只是还没到", False), ("你的时辰", True)], "your hour simply hasn't arrived yet"),
    ]),
]

# (hour_24, zh_name, en_name, color_rgb, reveal_frame)
FLOWERS = [
    (5, "05:00 牵牛花", "Morning Glory", (118, 188, 224), 120),
    (9, "09:00 睡莲", "Water Lily", (232, 240, 246), 185),
    (17, "17:00 紫茉莉", "Four O'Clock", (214, 122, 138), 260),
    (22, "22:00 昙花", "Night Epiphyllum", (248, 206, 98), 325),
]


def draw_blossom(canvas: Image.Image, cx: float, cy: float, radius: float, petals: int, color: tuple, open_t: float):
    if open_t <= 0.02:
        return
    r = radius * open_t
    glow = Image.new("RGBA", (int(r * 4 + 24), int(r * 4 + 24)), (0, 0, 0, 0))
    gcx = glow.width * 0.5
    gcy = glow.height * 0.5
    gd = ImageDraw.Draw(glow, "RGBA")
    gd.ellipse((gcx - r * 1.4, gcy - r * 1.4, gcx + r * 1.4, gcy + r * 1.4), fill=(color[0], color[1], color[2], int(80 * open_t)))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(2, r * 0.45)))
    canvas.alpha_composite(glow, (int(cx - gcx), int(cy - gcy)))

    d = ImageDraw.Draw(canvas, "RGBA")
    for i in range(petals):
        ang = (i / petals) * math.tau - math.pi * 0.5
        px = cx + math.cos(ang) * r * 0.62
        py = cy + math.sin(ang) * r * 0.62
        pr = r * 0.48
        d.ellipse((px - pr, py - pr, px + pr, py + pr), fill=(color[0], color[1], color[2], int(215 * open_t)))
    d.ellipse((cx - r * 0.28, cy - r * 0.28, cx + r * 0.28, cy + r * 0.28), fill=(252, 232, 152, int(250 * open_t)))


def draw_clock_dial(canvas: Image.Image, cx: float, cy: float, rad: float, hour_val: float, alpha: float = 1.0):
    d = ImageDraw.Draw(canvas, "RGBA")
    a = int(255 * alpha)
    d.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=(10, 20, 30, int(190 * alpha)), outline=(112, 162, 184, int(165 * alpha)), width=2)
    d.ellipse((cx - rad * 0.86, cy - rad * 0.86, cx + rad * 0.86, cy + rad * 0.86), outline=(72, 108, 126, int(110 * alpha)), width=1)
    f_h = get_font("zh", 15)
    for h in range(24):
        ang = (h / 24.0) * math.tau - math.pi * 0.5
        inner = rad * (0.87 if h % 3 == 0 else 0.92)
        outer = rad * 0.98
        x0, y0 = cx + math.cos(ang) * inner, cy + math.sin(ang) * inner
        x1, y1 = cx + math.cos(ang) * outer, cy + math.sin(ang) * outer
        d.line((x0, y0, x1, y1), fill=(154, 194, 212, int((200 if h % 3 == 0 else 110) * alpha)), width=2 if h % 3 == 0 else 1)
        if h % 6 == 0:
            tx = cx + math.cos(ang) * (rad * 0.74)
            ty = cy + math.sin(ang) * (rad * 0.74)
            lbl = f"{h:02d}:00"
            d.text((tx - d.textlength(lbl, font=f_h) * 0.5, ty - 9), lbl, font=f_h, fill=(176, 206, 220, int(195 * alpha)))

    # Clock hand
    hang = (hour_val / 24.0) * math.tau - math.pi * 0.5
    hx = cx + math.cos(hang) * (rad * 0.68)
    hy = cy + math.sin(hang) * (rad * 0.68)
    d.line((cx, cy, hx, hy), fill=(248, 206, 98, a), width=4)
    d.ellipse((cx - 7, cy - 7, cx + 7, cy + 7), fill=(248, 206, 98, a))


def render_frame(frame: int) -> Image.Image:
    canvas = BG_DARK.copy()
    d = ImageDraw.Draw(canvas, "RGBA")

    if frame < 535:
        # Act 1: 24-hour Floral Clock
        cx, cy, rad = WIDTH * 0.5, 428.0, 210.0
        hour_now = smooth_out(frame, 10, 380, 0.0, 23.0)
        draw_clock_dial(canvas, cx, cy, rad, hour_now, 1.0)
        f_lbl = get_font("zh", 18)
        f_en = get_font("en_italic", 13)
        for hr, zh, en, col, rf in FLOWERS:
            if frame >= rf:
                ot = smooth_out(frame, rf, rf + 38, 0.0, 1.0)
                ang = (hr / 24.0) * math.tau - math.pi * 0.5
                fx = cx + math.cos(ang) * (rad * 0.98)
                fy = cy + math.sin(ang) * (rad * 0.98)
                draw_blossom(canvas, fx, fy, 26.0, 6, col, ot)
                # Label outside
                lx = cx + math.cos(ang) * (rad + 115)
                ly = cy + math.sin(ang) * (rad + 48)
                if hr == 5:
                    lx, ly = cx + rad + 125, cy - 78
                elif hr == 9:
                    lx, ly = cx + rad + 125, cy + 125
                elif hr == 17:
                    lx, ly = cx - rad - 135, cy + 72
                elif hr == 22:
                    lx, ly = cx - rad - 135, cy - 125
                draw_mist_tag(canvas, lx, ly, zh, en, ot, compact=True)

    elif frame < 860:
        # Act 2A: Rigid standard timeline + solitary figure
        op = smooth_out(frame, 535, 575, 0.0, 1.0)
        y_line = 395
        d.line((170, y_line, WIDTH - 170, y_line), fill=(118, 152, 168, int(190 * op)), width=3)
        milestones = [
            (280, "22 岁", "毕业"),
            (540, "28 岁", "买房安家"),
            (800, "30 岁", "事业稳定"),
            (1030, "35 岁", "标准答案"),
        ]
        f_age, f_sub = get_font("zh", 24), get_font("zh", 16)
        for i, (mx, age, desc) in enumerate(milestones):
            m_op = smooth_out(frame, 565 + i * 35, 605 + i * 35, 0.0, 1.0)
            if m_op > 0.02:
                d.ellipse((mx - 8, y_line - 8, mx + 8, y_line + 8), fill=(196, 98, 86, int(235 * m_op)))
                d.text((mx - d.textlength(age, font=f_age) * 0.5, y_line - 52), age, font=f_age, fill=(238, 244, 248, int(245 * m_op)))
                d.text((mx - d.textlength(desc, font=f_sub) * 0.5, y_line + 20), desc, font=f_sub, fill=(166, 192, 206, int(215 * m_op)))
        draw_lonely_black_figure(canvas, 420, 625, scale=1.08, opacity=op, rim_color=(142, 188, 210), rim_strength=0.82, halo_intensity=0.28, phase=frame * 0.07)

    elif frame < 1215:
        # Act 2B: Diverse human blooming timelines (18 / 40 / 80)
        rows = [
            (265, "18 岁", "年少成名 · 朝阳花期", 0.28, (118, 188, 224), 865),
            (395, "40 岁", "中年启程 · 午后花期", 0.56, (214, 156, 112), 945),
            (525, "80 岁", "黄公望画《富春山居图》", 0.88, (248, 206, 98), 1045),
        ]
        f_lbl = get_font("zh", 22)
        f_desc = get_font("zh", 18)
        for ry, age, desc, ratio, col, rf in rows:
            ro = smooth_out(frame, rf, rf + 45, 0.0, 1.0)
            if ro <= 0.01:
                continue
            x0, x1 = 220, WIDTH - 200
            bx = x0 + (x1 - x0) * ratio
            d.line((x0, ry, x1, ry), fill=(68, 96, 112, int(140 * ro)), width=2)
            d.line((x0, ry, bx, ry), fill=(col[0], col[1], col[2], int(215 * ro)), width=4)
            draw_blossom(canvas, bx, ry, 24.0, 6, col, ro)
            d.text((115, ry - 14), age, font=f_lbl, fill=(col[0], col[1], col[2], int(250 * ro)))
            d.text((x0, ry - 38), desc, font=f_desc, fill=(224, 236, 242, int(235 * ro)))

    else:
        # Act 3: Solitary black figure standing inside glowing midnight floral clock as their own gold flower blooms
        t_warm = smooth_out(frame, 1215, 1380, 0.0, 1.0)
        cx, cy = WIDTH * 0.5, 448.0
        draw_clock_dial(canvas, cx, cy, 195.0, 22.5, alpha=0.42)
        draw_blossom(canvas, cx + 125, cy - 88, 38.0, 8, (248, 206, 98), t_warm)
        draw_blossom(canvas, cx - 135, cy - 42, 22.0, 6, (124, 190, 218), t_warm * 0.85)
        draw_lonely_black_figure(
            canvas, cx, 615, scale=1.18, opacity=1.0,
            rim_color=(252, 220, 128), rim_strength=0.95,
            halo_color=(248, 204, 96), halo_intensity=0.45 + 0.55 * t_warm,
            phase=frame * 0.06,
        )

    cap = get_caption_from_schedule(frame, SCHEDULE)
    if cap is not None:
        lines, op, dy = cap
        draw_stacked_caption(canvas, lines, op, dy)

    if frame < 535:
        draw_ref_footer(canvas, "科学来源：Carl Linnaeus《植物哲学》(Philosophia Botanica, 1751) 花钟昼夜节律", "Circadian floral opening schedule", show_illustrative=True)
    elif frame >= 1365:
        draw_ref_footer(canvas, "参考：植物昼夜节律与林奈花钟（1751）", "")

    return canvas.convert("RGB")


def render_covers():
    im16 = make_nocturnal_bg(WIDTH, HEIGHT, star_count=85, seed=21.7)
    draw_clock_dial(im16, WIDTH * 0.5 + 150, 445, 185, 22.0, alpha=0.75)
    draw_blossom(im16, WIDTH * 0.5 + 150 + 185 * math.cos(-math.pi * 0.8), 445 + 185 * math.sin(-math.pi * 0.8), 32, 8, (248, 206, 98), 1.0)
    draw_lonely_black_figure(im16, WIDTH * 0.5 - 165, 610, scale=1.15, rim_color=(252, 218, 126), rim_strength=0.95, halo_intensity=0.88)
    draw_stacked_caption(im16, [
        ([("你不是落在了后面", False)], "You are not falling behind"),
        ([("只是还没到", False), ("你的时辰", True)], "your hour simply hasn't arrived"),
    ], 1.0, top_y=44.0)
    im16.convert("RGB").save(OUT_DIR / "cover.png", format="PNG", optimize=True)

    cw, ch = 1080, 1260
    im67 = make_nocturnal_bg(cw, ch, star_count=95, seed=21.7)
    d = ImageDraw.Draw(im67, "RGBA")
    draw_clock_dial(im67, cw * 0.5, 760, 235, 22.0, alpha=0.75)
    for hr, _, _, col, _ in FLOWERS:
        ang = (hr / 24.0) * math.tau - math.pi * 0.5
        draw_blossom(im67, cw * 0.5 + math.cos(ang) * 230, 760 + math.sin(ang) * 230, 32, 6, col, 1.0)
    draw_lonely_black_figure(im67, cw * 0.5, 935, scale=1.35, rim_color=(252, 218, 126), rim_strength=0.95, halo_intensity=0.92)

    f_badge = get_font("zh", 28)
    btxt = "植物节律 · 视觉科普"
    bw = d.textlength(btxt, font=f_badge) + 36
    d.rounded_rectangle((56, 56, 56 + bw, 108), radius=10, fill=(18, 36, 48, 215), outline=(120, 178, 198, 165), width=2)
    d.text((74, 66), btxt, font=f_badge, fill=(216, 238, 246, 245))

    f_top, f_big = get_font("zh", 74), get_font("zh", 104)
    l1, l2 = "1751年林奈花钟", "花期各有早晚"
    d.text((cw * 0.5 - d.textlength(l1, font=f_top) * 0.5, 168), l1, font=f_top, fill=(246, 250, 252, 255), stroke_width=4, stroke_fill=(6, 12, 18, 245))
    d.text((cw * 0.5 - d.textlength(l2, font=f_big) * 0.5, 286), l2, font=f_big, fill=(255, 228, 124, 255), stroke_width=5, stroke_fill=(10, 16, 24, 245))

    f_sub = get_font("zh", 40)
    stxt = "你不是落后了 · 只是还没到你的时辰"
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
        short_title="你不是落后只是未到时辰",
        douyin_title="1751年林奈花钟告诉你：牵牛花清晨开，昙花深夜开，人生从无统一时刻表",
        desc_body=(
            "1751 年，植物学家林奈提出「花钟」设想：清晨五点牵牛花醒来，上午九点睡莲舒展，傍晚五点紫茉莉绽放，深夜十点昙花才亮灯。\n"
            "没有哪朵花，会因为别的花先开而慌张。\n\n"
            "可我们总习惯把所有人按在同一只表上：22 岁毕业、28 岁安家、30 岁稳定……慢一步就觉得自己落后了。\n"
            "其实有人 18 岁夺冠，也有人 80 岁才画出《富春山居图》。你不是落在了后面，只是还没到你的时辰。\n\n"
            "👍 愿意按自己的节奏慢慢走，点个「推荐」\n"
            "👉 转给那个最近因为年龄焦虑的朋友\n"
            "💬 你觉得自己正处在一天的几点钟？评论区留个时间"
        ),
        tags=["植物科普", "反焦虑", "人生节奏", "视觉科普", "治愈"],
        pinned_comment="💬 如果人生是一座 24 小时花钟，你觉得自己现在是几点钟？",
        followup_comment="💡 深夜十点才开的昙花，从不羡慕清晨五点的牵牛花；你的花期，只听你自己的节律。",
        collection_name="科学浪漫与视觉科普",
    )


if __name__ == "__main__":
    main()
