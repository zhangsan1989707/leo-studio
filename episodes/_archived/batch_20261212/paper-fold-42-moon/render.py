#!/opt/homebrew/bin/python3.13
"""
Episode: paper-fold-42-moon (50.0s, 1280x720, 30fps)
Original "Nocturnal Slate & Lantern Gold" visual essay on exponential folding (0.1mm x 2^n):
0.1mm sheet -> x23 (838.9m > Burj Khalifa 828m) -> x42 (440,000 km > Moon 384,000 km) ->
2002 Britney Gallivan 12-fold record -> 0.1mm exam paper -> golden life layers rising to the Moon.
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

SLUG = "paper-fold-42-moon"
OUT_DIR = ROOT / "out" / SLUG
DURATION = 50.0

BG_NIGHT = make_nocturnal_bg(WIDTH, HEIGHT, star_count=120, seed=9.1)

SCHEDULE = [
    (0, 110, [
        ([("一张 ", False), ("0.1 毫米", True), (" 的纸", False)], "A single sheet, 0.1 millimeters thick"),
        ([("对折 ", False), ("42 次", True), ("，竟能触到月球？", False)], "folded 42 times, reaches the Moon?"),
    ]),
    (110, 230, [([("每多折一次，厚度便翻一倍", False)], "Every single fold doubles its height")]),
    (230, 360, [([("第 ", False), ("23 次", True), ("，已高过世界第一高楼", False)], "Fold 23 towers past the tallest skyscraper")]),
    (360, 500, [([("第 ", False), ("42 次", True), ("，44 万公里直抵月球", False)], "Fold 42 spans 440,000 km—past the Moon")]),
    (500, 645, [([("2002 年，一名高中生亲手折出了 ", False), ("12 次", True)], "In 2002, a high schooler broke the myth with 12 folds")]),
    (645, 795, [([("一张考卷，也不过 ", False), ("0.1 毫米", True)], "An exam sheet is only 0.1 millimeters too")]),
    (795, 960, [([("可人们总习惯，用这一页定义你", False)], "Yet we're told one thin page defines our worth")]),
    (960, 1140, [([("读过的书、走过的夜路，都在你身上叠加", False)], "Every book read and hard night walked stacks inside you")]),
    (1140, 1320, [
        ([("一张纸太薄", False)], "A single sheet is far too thin"),
        ([("装不下你的", False), ("整个人生", True)], "to hold the weight of your whole life"),
    ]),
    (1320, 1500, [
        ([("每一层默默叠加", False)], "Layer by quiet layer,"),
        ([("终会带你触碰", False), ("月亮", True)], "you too will reach the Moon"),
    ]),
]


def draw_moon(canvas: Image.Image, cx: float, cy: float, r: float):
    glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    gd.ellipse((cx - r * 1.45, cy - r * 1.45, cx + r * 1.45, cy + r * 1.45), fill=(248, 224, 152, 95))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(6, r * 0.35)))
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas, "RGBA")
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(228, 222, 204, 255), outline=(255, 246, 214, 220), width=2)
    # Subtle craters
    for dx, dy, cr in [(-0.28, -0.18, 0.16), (0.22, 0.12, 0.22), (-0.08, 0.30, 0.12)]:
        d.ellipse((cx + dx * r - cr * r, cy + dy * r - cr * r, cx + dx * r + cr * r, cy + dy * r + cr * r), fill=(198, 192, 174, 145))


def draw_stat_box(canvas: Image.Image, x: float, y: float, label: str, big: str, sub: str):
    d = ImageDraw.Draw(canvas, "RGBA")
    bw, bh = 228, 118
    d.rounded_rectangle((x, y, x + bw, y + bh), radius=12, fill=(10, 20, 30, 220), outline=(112, 168, 190, 155), width=1)
    f1, f2, f3 = get_font("zh", 15), get_font("zh", 36), get_font("zh", 17)
    d.text((x + (bw - d.textlength(label, font=f1)) * 0.5, y + 12), label, font=f1, fill=(168, 204, 220, 215))
    d.text((x + (bw - d.textlength(big, font=f2)) * 0.5, y + 36), big, font=f2, fill=(248, 208, 98, 255))
    d.text((x + (bw - d.textlength(sub, font=f3)) * 0.5, y + 84), sub, font=f3, fill=(228, 240, 246, 230))


def render_frame(frame: int) -> Image.Image:
    canvas = BG_NIGHT.copy()
    d = ImageDraw.Draw(canvas, "RGBA")

    if frame < 230:
        # Thin glowing sheet folding & doubling
        folds = smooth_out(frame, 110, 215, 0.0, 10.0)
        h_px = 6 + folds * 18
        cx, cy = WIDTH * 0.5, 435
        # Glowing isometric paper stack
        for k in range(max(1, int(folds) + 1)):
            yy = cy - k * 14
            d.polygon([(cx - 140, yy), (cx, yy - 38), (cx + 140, yy), (cx, yy + 38)], fill=(76, 134, 162, 220), outline=(188, 230, 246, 220))
        thick = 0.1 * (2 ** int(folds))
        unit = f"{thick:.1f} 毫米" if thick < 1000 else f"{thick / 1000:.2f} 米"
        draw_stat_box(canvas, WIDTH - 275, 290, "对折次数 · folds", f"× {int(folds)}", unit)

    elif frame < 360:
        # Fold 23 > Burj Khalifa (828m)
        prog = smooth_out(frame, 230, 335, 0.0, 1.0)
        n_fold = int(round(10 + 13 * prog))
        h_tower = 420 * prog
        # Ground horizon
        d.line([(80, 625), (WIDTH - 80, 625)], fill=(96, 148, 172, 160), width=2)
        # Burj Khalifa reference line at 828m (y=215)
        d.line([(360, 220), (880, 220)], fill=(158, 204, 222, 140), width=1)
        f_lbl = get_font("zh", 15)
        d.text((365, 198), "哈利法塔 · 828 米", font=f_lbl, fill=(182, 214, 228, 215))
        # Luminous folding pillar
        d.rectangle((WIDTH * 0.5 - 16, 625 - h_tower, WIDTH * 0.5 + 16, 625), fill=(246, 202, 92, 240), outline=(255, 242, 192, 255), width=2)
        h_m = 0.0001 * (2 ** n_fold)
        draw_stat_box(canvas, WIDTH - 275, 270, "对折次数 · folds", f"× {n_fold}", f"{h_m:.1f} 米")

    elif frame < 500:
        # Fold 42 reaching past the Moon (440,000 km vs 384,000 km)
        prog = smooth_out(frame, 360, 470, 0.0, 1.0)
        draw_moon(canvas, 640, 250, 74)
        # Luminous vertical beam shooting up past Moon
        y_top = 640 - prog * 470
        d.rectangle((632, y_top, 648, 640), fill=(248, 206, 96, 245))
        f_m = get_font("zh", 16)
        d.text((405, 242), "地月平均距离 · 38.4 万公里", font=f_m, fill=(195, 220, 232, 220))
        d.line([(595, 250), (628, 250)], fill=(195, 220, 232, 170), width=1)
        n_f = int(round(23 + 19 * prog))
        km = (0.0000001 * (2 ** n_f)) / 10000.0
        draw_stat_box(canvas, WIDTH - 275, 280, "理论高度 · 0.1mm×2ⁿ", f"× {n_f}", f"{km:.1f} 万公里")

    elif frame < 645:
        # 2002 Britney Gallivan 12-fold bar chart breaking 8-fold myth
        prog = smooth_out(frame, 505, 610, 0.0, 1.0)
        cur = int(round(12 * prog))
        x0, base_y = 260, 560
        for i in range(1, 13):
            bx = x0 + (i - 1) * 64
            bh = 24 + i * 24
            active = i <= cur
            col = (248, 204, 92, 245) if (i > 8 and active) else ((78, 146, 176, 235) if active else (24, 38, 48, 175))
            d.rounded_rectangle((bx, base_y - bh, bx + 44, base_y), radius=6, fill=col)
            f_n = get_font("zh", 15)
            d.text((bx + 12, base_y + 10), f"{i}", font=f_n, fill=(205, 224, 236, 210))
        # Myth line at 8
        y8 = base_y - (24 + 8 * 24)
        d.line([(240, y8), (1040, y8)], fill=(214, 118, 96, 200), width=2)
        d.text((248, y8 - 24), "流传已久的“极限”：8 次", font=get_font("zh", 16), fill=(232, 148, 124, 235))
        d.text((810, base_y - 340), "2002 吉尼斯纪录：12 次", font=get_font("zh", 18), fill=(252, 220, 128, 255))

    elif frame < 960:
        # 0.1mm exam paper tilted in cold lonely mist + solitary black figure beside it
        prog = smooth(frame, 645, 795, 0.0, 1.0)
        # Tilted paper card
        px0, py0, pw, ph = 490, 245, 300, 360
        d.rounded_rectangle((px0, py0, px0 + pw, py0 + ph), radius=8, fill=(228, 232, 236, 242), outline=(140, 160, 175, 220), width=2)
        d.text((px0 + 36, py0 + 32), "阶段测验卷", font=get_font("zh", 26), fill=(28, 36, 46, 235))
        d.ellipse((px0 + 195, py0 + 24, px0 + 265, py0 + 94), outline=(188, 72, 62, 220), width=3)
        d.text((px0 + 210, py0 + 40), "58", font=get_font("zh", 34), fill=(188, 72, 62, 235))
        for row in range(6):
            ry = py0 + 125 + row * 34
            d.line([(px0 + 34, ry), (px0 + pw - 34, ry)], fill=(158, 170, 182, 165), width=2)
        draw_lonely_black_figure(
            canvas, 330, 610, scale=1.08, rim_color=(148, 198, 222), rim_strength=0.82,
            halo_color=(110, 168, 196), halo_intensity=0.35, phase=frame * 0.07,
        )

    else:
        # Act 3 (960..1500): Golden life layers stack into a luminous stairway rising to the Moon!
        prog = smooth_out(frame, 960, 1340, 0.0, 1.0)
        draw_moon(canvas, 1020, 240, 68)
        layers = [
            "读过的每一本书", "熬过的每一个夜", "跨过的每一次低谷",
            "学会的每一项本领", "爱过与同行的人", "坚持至今的你自己",
        ]
        # Diagonal luminous golden bridge of stacked layers rising toward the Moon
        for idx, lbl in enumerate(layers):
            t_l = clamp((prog - idx * 0.11) / 0.28)
            if t_l <= 0.01:
                continue
            lx = 220 + idx * 126
            ly = 580 - idx * 54
            w_b, h_b = 112, 24
            al = int(245 * t_l)
            d.rounded_rectangle((lx, ly, lx + w_b, ly + h_b), radius=6, fill=(246, 198, 86, al), outline=(255, 242, 192, al), width=2)
            f_l = get_font("zh", 14)
            d.text((lx + (w_b - d.textlength(lbl, font=f_l)) * 0.5, ly + 30), lbl, font=f_l, fill=(238, 226, 188, int(225 * t_l)))
        # Golden beam connecting top step to Moon
        if prog > 0.65:
            b_op = clamp((prog - 0.65) / 0.30)
            d.line([(925, 316), (968, 268)], fill=(255, 232, 156, int(220 * b_op)), width=4)

        # Solitary black figure standing proudly on the first golden step, bathed in warm golden rim-light!
        draw_lonely_black_figure(
            canvas, 276, 580, scale=1.05,
            rim_color=(255, 224, 132), rim_strength=0.95,
            halo_color=(248, 202, 88), halo_intensity=0.92, phase=frame * 0.07,
        )

    cap = get_caption_from_schedule(frame, SCHEDULE)
    if cap is not None:
        lines, op, dy = cap
        draw_stacked_caption(canvas, lines, op, dy)

    if frame < 645:
        draw_ref_footer(
            canvas,
            "参考：理论厚度 0.1mm×2ⁿ · 地月平均距离 38.4 万 km · Britney Gallivan (2002) 吉尼斯 12 次对折纪录",
            "Gallivan (2002), How to Fold Paper in Half Twelve Times",
            show_illustrative=True,
        )
    elif frame >= 1320:
        draw_ref_footer(canvas, "资料来源：Guinness World Records (2002) · 指数级增长模型", "")

    return canvas.convert("RGB")


def render_covers():
    # 16:9 cover
    im16 = make_nocturnal_bg(WIDTH, HEIGHT, star_count=130, seed=9.1)
    d = ImageDraw.Draw(im16, "RGBA")
    draw_moon(im16, 1020, 265, 72)
    for idx in range(5):
        lx, ly = 340 + idx * 116, 585 - idx * 54
        d.rounded_rectangle((lx, ly, lx + 102, ly + 22), radius=6, fill=(246, 198, 86, 240), outline=(255, 242, 192, 255), width=2)
    draw_lonely_black_figure(im16, 391, 585, scale=1.12, rim_color=(255, 224, 132), rim_strength=0.95, halo_intensity=0.92)
    draw_stacked_caption(im16, [
        ([("一张纸对折 ", False), ("42 次", True)], "Fold a single sheet 42 times"),
        ([("就能触碰", False), ("月亮", True)], "and it reaches past the Moon"),
    ], 1.0, top_y=52.0)
    im16.convert("RGB").save(OUT_DIR / "cover.png", format="PNG", optimize=True)

    # 6:7 WeChat Channels cover (1080x1260)
    cw, ch = 1080, 1260
    im67 = make_nocturnal_bg(cw, ch, star_count=160, seed=9.1)
    d = ImageDraw.Draw(im67, "RGBA")
    draw_moon(im67, 815, 595, 88)
    for idx in range(5):
        lx, ly = 180 + idx * 126, 965 - idx * 66
        d.rounded_rectangle((lx, ly, lx + 114, ly + 26), radius=7, fill=(246, 198, 86, 242), outline=(255, 242, 192, 255), width=2)
    draw_lonely_black_figure(im67, 237, 965, scale=1.42, rim_color=(255, 224, 132), rim_strength=0.95, halo_intensity=0.95)

    f_badge = get_font("zh", 28)
    btxt = "数学浪漫 · 视觉科普"
    bw = d.textlength(btxt, font=f_badge) + 36
    d.rounded_rectangle((56, 56, 56 + bw, 108), radius=10, fill=(18, 36, 48, 215), outline=(120, 178, 198, 165), width=2)
    d.text((74, 66), btxt, font=f_badge, fill=(216, 238, 246, 245))

    f_top = get_font("zh", 76)
    l1 = "一张纸对折 42 次"
    d.text((cw * 0.5 - d.textlength(l1, font=f_top) * 0.5, 168), l1, font=f_top, fill=(246, 250, 252, 255), stroke_width=4, stroke_fill=(6, 12, 18, 245))

    f_big = get_font("zh", 118)
    l2 = "就能碰到月亮"
    d.text((cw * 0.5 - d.textlength(l2, font=f_big) * 0.5, 286), l2, font=f_big, fill=(255, 228, 124, 255), stroke_width=5, stroke_fill=(10, 16, 24, 245))

    f_sub = get_font("zh", 40)
    stxt = "一张 0.1mm 试卷 · 装不下你的一生"
    sw = d.textlength(stxt, font=f_sub) + 54
    d.rounded_rectangle((cw * 0.5 - sw * 0.5, 1084, cw * 0.5 + sw * 0.5, 1158), radius=16, fill=(10, 20, 30, 225), outline=(240, 196, 98, 190), width=2)
    d.text((cw * 0.5 - d.textlength(stxt, font=f_sub) * 0.5, 1098), stxt, font=f_sub, fill=(248, 232, 178, 255))

    im67.convert("RGB").save(OUT_DIR / "cover_shipinhao_6x7.png", format="PNG", optimize=True)
    print(f"[{SLUG}] covers saved", flush=True)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    render_covers()
    encode_video_with_bgm(OUT_DIR / f"{SLUG}.mp4", DURATION, render_frame)
    write_publish_kit(
        out_dir=OUT_DIR,
        slug=SLUG,
        duration_sec=DURATION,
        short_title="一张纸对折42次碰到月亮",
        douyin_title="一张0.1毫米的纸对折42次直抵月球：可一张试卷装不下你的一生",
        desc_body=(
            "一张 0.1 毫米的纸，每对折一次厚度翻一倍：折到第 23 次已高过 828 米的哈利法塔，第 42 次更是达到 44 万公里，直接越过月球。\n"
            "2002 年，一名高中生用长纸卷亲手折出 12 次，打破了流传多年的“最多折 8 次”的刻板印象。\n\n"
            "一张考卷也只有 0.1 毫米，可它装不下你的整个人生——读过的书、走过的夜路、扛过的低谷，每一层默默叠加，终会带你触碰月亮。\n\n"
            "👍 正在默默努力的你，点个「推荐」给自己打气\n"
            "👉 转给正在备考或迷茫的朋友\n"
            "💬 你的人生里，哪一次看似微小的坚持后来翻倍回报了你？评论区聊聊"
        ),
        tags=["数学浪漫", "硬核科普", "成长感悟", "视觉科普", "治愈"],
        pinned_comment="💬 你曾经有没有因为一张试卷或一次考核怀疑过自己？现在回头看，那只是人生里很薄的一页对吧？",
        followup_comment="💡 指数增长最迷人的地方在于：前 20 次几乎看不见变化，真正的跃升全在后面。",
        collection_name="数学浪漫与视觉科普",
    )


if __name__ == "__main__":
    main()
