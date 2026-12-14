#!/opt/homebrew/bin/python3.13
"""
Episode: calendar-365-as-1-day (50.0s, 1280x720, 30fps)
Original "Nocturnal Slate & Lantern Gold" visual essay on the Holiday Paradox:
Tearing 365 calendar pages -> Childhood summer vs Adult year memory filmstrips ->
365 days compressing into 1 repeated day -> Small daily shifts lighting up the 365-tile memory wall.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _visual_essay_lib import (
    HEIGHT,
    ROOT,
    WIDTH,
    clamp,
    draw_lonely_black_figure,
    draw_ref_footer,
    draw_stacked_caption,
    encode_video_with_bgm,
    get_caption_from_schedule,
    get_font,
    hash2d,
    make_nocturnal_bg,
    smooth,
    smooth_out,
    write_publish_kit,
)

SLUG = "calendar-365-as-1-day"
OUT_DIR = ROOT / "out" / SLUG
DURATION = 50.0

BG_DARK = make_nocturnal_bg(WIDTH, HEIGHT, star_count=70, seed=13.3)

SCHEDULE = [
    (0, 120, [([("日历撕了 ", False), ("365 页", True), ("，回头却只记得 1 页？", False)], "365 pages torn off, yet only one stays in memory?")]),
    (120, 260, [([("小时候一个暑假长得像一辈子，长大后一年眨眼就过", False)], "Childhood summers felt endless; adult years vanish in a blink")]),
    (260, 410, [([("大脑只按", False), ("新鲜记忆", True), ("的密度标定时间，重复日会被折叠", False)], "The brain measures time by novelty, compressing identical days")]),
    (410, 560, [([("心理学称之为", False), ("假期悖论", True)], "Psychologists call this the Holiday Paradox")]),
    (560, 720, [([("所以很多人不是活了 365 天，而是把同一天过了 365 次", False)], "Many of us don't live 365 days—we live one day 365 times")]),
    (720, 880, [([("闹钟、通勤、工位、外卖、熬夜……明天再循环一遍", False)], "Alarm, commute, desk, takeout, scroll—repeat tomorrow")]),
    (880, 1050, [([("想让一年变长，不用活得更久，只需每天", False), ("换一点点", True)], "To lengthen a year, just change one small thing each day")]),
    (1050, 1215, [([("换条路回家、吃家没试过的小店、下班看一次日落", False)], "Take a new street home, try a new cafe, catch one sunset")]),
    (1215, 1365, [([("当新记忆一格格点亮，一年就被真正记住了", False)], "As fresh moments light up, the year expands again")]),
    (1365, 1500, [
        ([("别把 365 天，过成 1 天", False)], "Don't fold 365 days into one—"),
        ([("今天，就是", False), ("新的一页", True)], "today is a brand new page"),
    ]),
]


def draw_calendar_card(canvas: Image.Image, cx: float, cy: float, day_str: str, sub: str, warm: float = 0.0):
    d = ImageDraw.Draw(canvas, "RGBA")
    cw, ch = 220, 260
    x0, y0 = cx - cw * 0.5, cy - ch * 0.5
    top_col = (236, 176, 68, 255) if warm > 0.5 else (152, 74, 62, 255)
    d.rounded_rectangle((x0, y0, x0 + cw, y0 + ch), radius=14, fill=(232, 238, 242, 245), outline=(120, 156, 174, 190), width=2)
    d.rounded_rectangle((x0, y0, x0 + cw, y0 + 58), radius=14, fill=top_col)
    d.rectangle((x0, y0 + 36, x0 + cw, y0 + 58), fill=top_col)
    f_hdr = get_font("zh", 20)
    f_num = get_font("zh", 64 if len(day_str) >= 4 else 84)
    f_sub = get_font("zh", 18)
    hdr = "新的一页" if warm > 0.5 else "年度日历"
    d.text((cx - d.textlength(hdr, font=f_hdr) * 0.5, y0 + 18), hdr, font=f_hdr, fill=(255, 252, 244, 255))
    num_y = y0 + (98 if len(day_str) >= 4 else 82)
    d.text((cx - d.textlength(day_str, font=f_num) * 0.5, num_y), day_str, font=f_num, fill=(18, 26, 36, 255))
    d.text((cx - d.textlength(sub, font=f_sub) * 0.5, y0 + 212), sub, font=f_sub, fill=(88, 102, 118, 235))


def render_frame(frame: int) -> Image.Image:
    canvas = BG_DARK.copy()
    d = ImageDraw.Draw(canvas, "RGBA")

    if frame < 120:
        day_n = int(smooth_out(frame, 5, 110, 1, 365))
        draw_calendar_card(canvas, WIDTH * 0.5, 420, f"{day_n}", f"第 {day_n} 天 / 365")

    elif frame < 560:
        # Filmstrip comparison: Childhood summer (10 vivid scenes) vs Adult year (2 grey loops)
        f_lbl = get_font("zh", 20)
        d.text((160, 225), "小时候 · 一个暑假（2 个月）", font=f_lbl, fill=(246, 212, 118, 240))
        colors_child = [(232, 148, 86), (92, 178, 206), (126, 196, 138), (242, 198, 88), (186, 132, 196), (96, 166, 212), (224, 126, 108), (112, 192, 168), (244, 186, 98), (108, 168, 216)]
        n_vis = int(smooth_out(frame, 125, 245, 1, 10))
        for i in range(n_vis):
            fx = 160 + i * 96
            d.rounded_rectangle((fx, 265, fx + 84, 345), radius=8, fill=(*colors_child[i], 235), outline=(248, 250, 252, 190), width=2)

        d.text((160, 405), "长大后 · 一整年（12 个月）", font=f_lbl, fill=(168, 192, 206, 225))
        for i in range(2):
            fx = 160 + i * 96
            d.rounded_rectangle((fx, 445, fx + 84, 525), radius=8, fill=(52, 64, 76, 225), outline=(108, 126, 140, 175), width=2)
        d.text((375, 474), "← 重复的日常被大脑自动折叠", font=get_font("zh", 18), fill=(168, 192, 206, 220))

    elif frame < 880:
        # 365 collapsing into 1 + solitary black figure standing beside grey loop tags
        n_c = int(smooth(frame, 560, 680, 365, 1))
        draw_calendar_card(canvas, WIDTH * 0.5 + 80, 420, f"{n_c}天", "365 天 → 1 天")
        draw_lonely_black_figure(canvas, 340, 610, scale=1.08, rim_color=(142, 188, 210), rim_strength=0.82, halo_intensity=0.3, phase=frame * 0.07)

    else:
        # Act 3 (880..1500): 365 memory tiles wall lighting up one by one in warm gold & teal + fresh "今天" calendar!
        prog = smooth_out(frame, 880, 1340, 0.0, 1.0)
        cols, rows = 25, 11
        cw_t, ch_t, gap = 38, 32, 6
        sx0 = (WIDTH - (cols * (cw_t + gap) - gap)) * 0.5
        sy0 = 195
        total = cols * rows
        lit_n = int(total * prog)
        for idx in range(total):
            r, c = divmod(idx, cols)
            x0, y0 = sx0 + c * (cw_t + gap), sy0 + r * (ch_t + gap)
            if idx < lit_n:
                is_g = hash2d(c, r) > 0.45
                col = (242, 196, 86, 190) if is_g else (78, 152, 182, 190)
            else:
                col = (20, 32, 42, 150)
            d.rounded_rectangle((x0, y0, x0 + cw_t, y0 + ch_t), radius=5, fill=col)

        if frame >= 1215:
            op = smooth(frame, 1215, 1265, 0.0, 1.0)
            if op > 0.2:
                draw_calendar_card(canvas, WIDTH * 0.5, 430, "今天", "宜：过一点不一样的", warm=1.0)

    cap = get_caption_from_schedule(frame, SCHEDULE)
    if cap is not None:
        lines, op, dy = cap
        draw_stacked_caption(canvas, lines, op, dy)

    if frame < 720:
        draw_ref_footer(canvas, "心理学原理：假期悖论（Holiday Paradox · Claudia Hammond, Time Warped）", "Retrospective vs. prospective subjective time", show_illustrative=True)
    elif frame >= 1365:
        draw_ref_footer(canvas, "参考：时间知觉与情景记忆密度研究", "")

    return canvas.convert("RGB")


def render_covers():
    im16 = make_nocturnal_bg(WIDTH, HEIGHT, star_count=80, seed=13.3)
    draw_calendar_card(im16, WIDTH * 0.5 + 110, 455, "今天", "宜：过一点不一样的", warm=1.0)
    draw_lonely_black_figure(im16, WIDTH * 0.5 - 150, 610, scale=1.12, rim_color=(252, 218, 126), rim_strength=0.95, halo_intensity=0.88)
    draw_stacked_caption(im16, [
        ([("日历撕了 ", False), ("365 页", True)], "365 pages torn off"),
        ([("回头只记得 1 页？", False)], "yet only one stays in memory?"),
    ], 1.0, top_y=46.0)
    im16.convert("RGB").save(OUT_DIR / "cover.png", format="PNG", optimize=True)

    cw, ch = 1080, 1260
    im67 = make_nocturnal_bg(cw, ch, star_count=90, seed=13.3)
    d = ImageDraw.Draw(im67, "RGBA")
    draw_calendar_card(im67, cw * 0.5 + 125, 760, "1天", "365 天 → 1 天", warm=1.0)
    draw_lonely_black_figure(im67, cw * 0.5 - 165, 960, scale=1.42, rim_color=(252, 218, 126), rim_strength=0.95, halo_intensity=0.92)

    f_badge = get_font("zh", 28)
    btxt = "时间知觉 · 视觉科普"
    bw = d.textlength(btxt, font=f_badge) + 36
    d.rounded_rectangle((56, 56, 56 + bw, 108), radius=10, fill=(18, 36, 48, 215), outline=(120, 178, 198, 165), width=2)
    d.text((74, 66), btxt, font=f_badge, fill=(216, 238, 246, 245))

    f_top, f_big = get_font("zh", 74), get_font("zh", 106)
    l1, l2 = "为什么越长大", "一年过得越快"
    d.text((cw * 0.5 - d.textlength(l1, font=f_top) * 0.5, 168), l1, font=f_top, fill=(246, 250, 252, 255), stroke_width=4, stroke_fill=(6, 12, 18, 245))
    d.text((cw * 0.5 - d.textlength(l2, font=f_big) * 0.5, 286), l2, font=f_big, fill=(255, 228, 124, 255), stroke_width=5, stroke_fill=(10, 16, 24, 245))

    f_sub = get_font("zh", 40)
    stxt = "不是时间变快 · 是把同一天过了365次"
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
        short_title="为什么越长大一年越快",
        douyin_title="日历撕了365页回头只记得1页：不是时间变快，是把同一天过了365次",
        desc_body=(
            "为什么小时候一个暑假长得像过不完，长大后一整年却眨眼就没了？\n"
            "心理学称之为「假期悖论」：大脑只认真记录新鲜记忆，重复的通勤、工位与外卖会被直接折叠跳过。\n\n"
            "想让一年变长，不用活得更久，只需每天换一点点：换条路回家、吃一家新店、看一次日落。别把 365 天过成 1 天。\n\n"
            "👍 今天就想做点小改变，点个「推荐」\n"
            "👉 转给那个总感叹“一年怎么又没了”的朋友\n"
            "💬 今天你打算做哪一件和昨天不一样的小事？评论区打卡"
        ),
        tags=["时间知觉", "心理学", "生活感悟", "视觉科普", "治愈"],
        pinned_comment="💬 回想一下今年，你脑海里立刻浮现出来的「最鲜活的一天」是哪一天？",
        followup_comment="💡 只要今天换一条没走过的下班路，大脑就会为这一天按下快门。",
        collection_name="时间刻度与认知科普",
    )


if __name__ == "__main__":
    main()
