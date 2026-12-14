#!/opt/homebrew/bin/python3.13
"""
Episode: tea-seven-infusions (50.0s, 1280x720, 30fps)
Original "Nocturnal Slate & Lantern Gold" visual essay on Tea Extraction Chemistry:
Dissolution curves (Caffeine/Catechins vs L-Theanine) -> Over-steeping bitterness ->
Seven Gongfu infusions lightening from deep amber to clear sweet gold -> Speaking out as pouring out.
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

SLUG = "tea-seven-infusions"
OUT_DIR = ROOT / "out" / SLUG
DURATION = 50.0

BG_DARK = make_nocturnal_bg(WIDTH, HEIGHT, star_count=70, seed=34.5)

SCHEDULE = [
    (0, 120, [([("为什么老茶客总说：好茶千万", False), ("不能久闷", True), ("？", False)], "Why do tea masters warn never to over-steep good tea?")]),
    (120, 265, [([("茶叶里，鲜甜的茶氨酸溶出快，苦涩的儿茶素溶出慢", False)], "Sweet L-theanine dissolves first; bitter catechins seep out slowly")]),
    (265, 420, [([("一直闷在壶里不出汤，苦涩浓度便会一路飙升", False)], "Leave the leaves trapped in hot water, and bitterness takes over")]),
    (420, 575, [([("所以功夫茶讲究快出汤：一泡、二泡……直到第七泡", False)], "Gongfu tea pours out quickly—one, two, up to seven infusions")]),
    (575, 735, [([("茶汤由深琥珀渐变为清金，苦味散去，留下一口回甘", False)], "The liquor clears from dark amber to pale gold, leaving sweetness")]),
    (735, 905, [([("人的心事，其实也像一壶闷着的热茶", False)], "Unspoken worries are just like leaves left steeping too long")]),
    (905, 1070, [([("越是不肯说出口，越在心里反复浸泡、越泡越苦", False)], "The longer you keep them sealed inside, the heavier they turn")]),
    (1070, 1230, [([("找个人聊聊，或者写给夜色——", False), ("说出来，就是出汤", True)], "Tell a friend, or write it down—speaking out is pouring the tea")]),
    (1230, 1365, [([("不必一次倒干净，每次倒出一杯，心就轻一分", False)], "You don't have to empty it at once—each cup leaves it lighter")]),
    (1365, 1500, [
        ([("心事闷着越苦，说出来就是出汤", False)], "Sealed sorrow grows bitter; spoken aloud, it pours clear—"),
        ([("一泡一泡淡下去，", False), ("苦过会回甘", True)], "infusion by infusion, sweetness returns"),
    ]),
]


def draw_extraction_chart(canvas: Image.Image, prog: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    x0, y0, x1, y1 = 230, 235, 1020, 565
    d.line((x0, y1, x1, y1), fill=(138, 174, 192, 210), width=2)
    d.line((x0, y1, x0, y0), fill=(138, 174, 192, 210), width=2)
    f_ax = get_font("zh", 16)
    d.text((x1 - 75, y1 + 14), "闷泡时间 t", font=f_ax, fill=(178, 206, 220, 220))
    d.text((x0 - 82, y0 - 8), "溶出浓度", font=f_ax, fill=(178, 206, 220, 220))

    # Grid lines
    for i in range(1, 5):
        gy = y1 - (y1 - y0) * (i / 4.0)
        d.line((x0, gy, x1, gy), fill=(68, 94, 108, 90), width=1)

    steps = max(2, int(80 * prog))
    pts_sweet = []
    pts_bitter = []
    for i in range(steps):
        u = i / 79.0
        px = x0 + (x1 - x0) * u
        # L-Theanine: fast rise then plateau
        y_s = y1 - (y1 - y0) * (0.52 * (1.0 - math.exp(-5.2 * u)))
        # Catechins / Bitterness: slower start, rises high with over-steeping
        y_b = y1 - (y1 - y0) * (0.88 * (1.0 - math.exp(-2.1 * u)) ** 1.35)
        pts_sweet.append((px, y_s))
        pts_bitter.append((px, y_b))

    if len(pts_sweet) >= 2:
        d.line(pts_sweet, fill=(248, 206, 98, 240), width=4)
        d.line(pts_bitter, fill=(214, 102, 88, 240), width=4)
        sx, sy = pts_sweet[-1]
        bx, by = pts_bitter[-1]
        d.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(248, 206, 98, 255))
        d.ellipse((bx - 6, by - 6, bx + 6, by + 6), fill=(214, 102, 88, 255))
        if prog > 0.45:
            d.text((min(sx + 14, x1 - 155), sy - 10), "茶氨酸（鲜甜回甘）", font=f_ax, fill=(248, 214, 126, 245))
            d.text((min(bx + 14, x1 - 170), by - 14), "儿茶素/咖啡碱（苦涩）", font=f_ax, fill=(236, 136, 120, 245))


def draw_seven_cups(canvas: Image.Image, n_lit: int, y_center: float = 445.0, scale: float = 1.0, active_glow: float = 0.0):
    d = ImageDraw.Draw(canvas, "RGBA")
    cup_colors = [
        (134, 62, 34),
        (168, 86, 42),
        (198, 118, 52),
        (222, 154, 66),
        (238, 184, 84),
        (246, 210, 118),
        (246, 232, 168),
    ]
    spacing = 136 * scale
    start_x = WIDTH * 0.5 - 3 * spacing
    f_c = get_font("zh", int(16 * scale))
    for i in range(7):
        cx = start_x + i * spacing
        w = 88 * scale
        h = 66 * scale
        lit = i < n_lit
        col = cup_colors[i]
        # Cup body
        if lit:
            if i >= 4 and active_glow > 0.1:
                gl = Image.new("RGBA", (int(w * 2), int(h * 2)), (0, 0, 0, 0))
                gd = ImageDraw.Draw(gl, "RGBA")
                gd.ellipse((w * 0.3, h * 0.3, w * 1.7, h * 1.7), fill=(248, 212, 118, int(80 * active_glow)))
                gl = gl.filter(ImageFilter.GaussianBlur(radius=10))
                canvas.alpha_composite(gl, (int(cx - w), int(y_center - h)))
            d.rounded_rectangle((cx - w * 0.44, y_center - h * 0.32, cx + w * 0.44, y_center + h * 0.42), radius=int(18 * scale), fill=(col[0], col[1], col[2], 225))
        d.rounded_rectangle((cx - w * 0.48, y_center - h * 0.45, cx + w * 0.48, y_center + h * 0.46), radius=int(20 * scale), outline=(176, 204, 218, 215 if lit else 95), width=2)
        lbl = f"第{i + 1}泡"
        d.text((cx - d.textlength(lbl, font=f_c) * 0.5, y_center + h * 0.62), lbl, font=f_c, fill=(224, 236, 242, 235 if lit else 100))


def render_frame(frame: int) -> Image.Image:
    canvas = BG_DARK.copy()
    d = ImageDraw.Draw(canvas, "RGBA")

    if frame < 420:
        prog = smooth_out(frame, 15, 340, 0.05, 1.0)
        draw_extraction_chart(canvas, prog)

    elif frame < 735:
        n_lit = int(smooth_out(frame, 425, 680, 1, 7.99))
        glow = smooth_out(frame, 575, 700, 0.0, 1.0)
        draw_seven_cups(canvas, n_lit, y_center=445.0, scale=1.0, active_glow=glow)

    elif frame < 1070:
        # Solitary figure next to a dark sealed teapot / heavy amber cloud
        op = smooth_out(frame, 735, 780, 0.0, 1.0)
        darken = smooth(frame, 780, 1020, 0.0, 1.0)
        px, py = WIDTH * 0.5 + 150, 445
        gl = Image.new("RGBA", (280, 280), (0, 0, 0, 0))
        gd = ImageDraw.Draw(gl, "RGBA")
        gd.ellipse((45, 45, 235, 235), fill=(138, 56, 36, int((95 + 65 * darken) * op)))
        gl = gl.filter(ImageFilter.GaussianBlur(radius=22))
        canvas.alpha_composite(gl, (int(px - 140), int(py - 140)))
        d.rounded_rectangle((px - 68, py - 52, px + 68, py + 58), radius=30, fill=(38, 28, 24, int(235 * op)), outline=(188, 128, 86, int(210 * op)), width=3)
        d.ellipse((px - 22, py - 66, px + 22, py - 44), fill=(188, 128, 86, int(210 * op)))
        draw_mist_tag(canvas, px, py + 102, "闷太久 · 越泡越苦", "Over-steeped in silence", op, compact=True)
        draw_lonely_black_figure(canvas, WIDTH * 0.5 - 150, 610, scale=1.12, opacity=op, rim_color=(152, 190, 210), rim_strength=0.82, halo_intensity=0.25, phase=frame * 0.07)

    else:
        # Act 3: Seven pale-gold glowing cups below + warm rising tea steam + solitary black figure in lantern gold
        t = smooth_out(frame, 1070, 1340, 0.0, 1.0)
        draw_seven_cups(canvas, 7, y_center=565.0, scale=0.78, active_glow=t)
        # Soft rising steam ribbons
        for i in range(5):
            bx = WIDTH * 0.5 + (i - 2) * 110
            pts = []
            for k in range(14):
                yy = 470 - k * 14
                xx = bx + math.sin(frame * 0.06 + k * 0.45 + i) * 14
                pts.append((xx, yy))
            d.line(pts, fill=(248, 218, 136, int(85 * t)), width=3)
        draw_lonely_black_figure(
            canvas, WIDTH * 0.5, 475, scale=1.08, opacity=1.0,
            rim_color=(252, 220, 128), rim_strength=0.95,
            halo_color=(248, 204, 96), halo_intensity=0.4 + 0.55 * t,
            phase=frame * 0.06,
        )

    cap = get_caption_from_schedule(frame, SCHEDULE)
    if cap is not None:
        lines, op, dy = cap
        draw_stacked_caption(canvas, lines, op, dy)

    if frame < 575:
        draw_ref_footer(canvas, "食品化学原理：茶叶内含物溶出动力学（茶氨酸 / 咖啡碱 / 儿茶素）", "Tea infusion extraction kinetics", show_illustrative=True)
    elif frame >= 1365:
        draw_ref_footer(canvas, "参考：茶叶浸出动力学与功夫茶冲泡工艺", "")

    return canvas.convert("RGB")


def render_covers():
    im16 = make_nocturnal_bg(WIDTH, HEIGHT, star_count=75, seed=34.5)
    draw_seven_cups(im16, 7, y_center=510.0, scale=0.92, active_glow=1.0)
    draw_stacked_caption(im16, [
        ([("心事闷着越苦", False)], "Unspoken worries grow bitter"),
        ([("说出来，就是", False), ("出汤", True)], "speaking out is pouring the tea"),
    ], 1.0, top_y=46.0)
    im16.convert("RGB").save(OUT_DIR / "cover.png", format="PNG", optimize=True)

    cw, ch = 1080, 1260
    im67 = make_nocturnal_bg(cw, ch, star_count=85, seed=34.5)
    d = ImageDraw.Draw(im67, "RGBA")
    # 5 glowing tea cups in a gentle row for 6:7
    cup_colors = [(142, 66, 36), (186, 102, 46), (222, 154, 66), (242, 198, 98), (248, 230, 162)]
    for i, col in enumerate(cup_colors):
        cx = cw * 0.5 + (i - 2) * 175
        cy = 840
        d.rounded_rectangle((cx - 56, cy - 36, cx + 56, cy + 44), radius=24, fill=(col[0], col[1], col[2], 235), outline=(228, 236, 242, 210), width=3)
    draw_lonely_black_figure(im67, cw * 0.5, 760, scale=1.22, rim_color=(252, 218, 126), rim_strength=0.95, halo_intensity=0.88)

    f_badge = get_font("zh", 28)
    btxt = "生活化学 · 视觉科普"
    bw = d.textlength(btxt, font=f_badge) + 36
    d.rounded_rectangle((56, 56, 56 + bw, 108), radius=10, fill=(18, 36, 48, 215), outline=(120, 178, 198, 165), width=2)
    d.text((74, 66), btxt, font=f_badge, fill=(216, 238, 246, 245))

    f_top, f_big = get_font("zh", 74), get_font("zh", 106)
    l1, l2 = "心事如茶不能闷", "七泡终会回甘"
    d.text((cw * 0.5 - d.textlength(l1, font=f_top) * 0.5, 168), l1, font=f_top, fill=(246, 250, 252, 255), stroke_width=4, stroke_fill=(6, 12, 18, 245))
    d.text((cw * 0.5 - d.textlength(l2, font=f_big) * 0.5, 286), l2, font=f_big, fill=(255, 228, 124, 255), stroke_width=5, stroke_fill=(10, 16, 24, 245))

    f_sub = get_font("zh", 40)
    stxt = "把心事说出来 · 就是给情绪出汤"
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
        short_title="心事如茶闷太久会越来越苦",
        douyin_title="茶叶溶出动力学：为什么好茶不能久闷？心事也一样，说出来就是出汤",
        desc_body=(
            "为什么老茶客总说，好茶千万不能久闷？\n"
            "因为茶叶里鲜甜的茶氨酸溶出很快，苦涩的儿茶素却会随时间持续释放——一直闷在壶里不出汤，再好的茶也会又苦又涩。\n\n"
            "功夫茶讲究快出汤，七泡下来，茶汤由深琥珀慢慢变清透，苦味散去，只留一口回甘。\n"
            "人的心事也一样。别一直闷在心里反复浸泡，找个人聊聊，或者写下来——说出来，就是出汤。\n\n"
            "👍 今天愿意把心事倒出来一点，点个「推荐」\n"
            "👉 转给那个总爱把话憋在心里的朋友\n"
            "💬 你现在心里闷着哪件小事？评论区当一回「出汤」吧"
        ),
        tags=["生活科普", "情感治愈", "茶文化", "视觉科普", "情绪"],
        pinned_comment="💬 有什么一直憋在心里没说出口的小事，评论区倒出一杯吧。",
        followup_comment="💡 不必一次倒干净，一泡一泡淡下去，苦过之后自有回甘。",
        collection_name="科学浪漫与视觉科普",
    )


if __name__ == "__main__":
    main()
