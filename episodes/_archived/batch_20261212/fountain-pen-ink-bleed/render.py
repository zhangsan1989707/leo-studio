#!/opt/homebrew/bin/python3.13
"""
Episode: fountain-pen-ink-bleed (50.0s, 1280x720, 30fps)
Original "Nocturnal Slate & Lantern Gold" visual essay on capillary ink diffusion:
Resting nib -> 200x cellulose paper fibers pulling ink -> bleeding through to next page ->
Solitary black figure beside a dark-night notebook -> Lifting the pen onto a fresh golden page.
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
    hash2d,
    make_nocturnal_bg,
    smooth,
    smooth_out,
    write_publish_kit,
)

SLUG = "fountain-pen-ink-bleed"
OUT_DIR = ROOT / "out" / SLUG
DURATION = 50.0

BG_DESK = make_nocturnal_bg(WIDTH, HEIGHT, star_count=45, seed=22.4)

SCHEDULE = [
    (0, 120, [([("钢笔笔尖停得越久，墨就", False), ("晕得越大", True)], "The longer a nib rests, the wider the ink bleeds")]),
    (120, 260, [([("因为纸张纤维会借", False), ("毛细作用", True), ("持续吸走墨水", False)], "Paper fibers keep pulling ink outward by capillary action")]),
    (260, 405, [([("只要笔尖不抬起，晕染就永远不会停", False)], "Until you lift the nib, the spreading never truly stops")]),
    (405, 565, [([("人也一样：写到一个名字，笔突然停住了", False)], "We do the same—pausing at a single name on the page")]),
    (565, 735, [([("从深夜停到天亮，墨一点点吞没整行字", False)], "From midnight till dawn, the blot swallows the whole line")]),
    (735, 905, [([("翻到下一页，洇透的影子依然留在那里", False)], "Turn the page, and the bled-through shadow is still there")]),
    (905, 1075, [([("时间只能让它慢一点，却无法替你停下来", False)], "Time only slows the bleed; it cannot lift the pen for you")]),
    (1075, 1245, [([("能让它停下的，只有你亲手", False), ("把笔抬起", True)], "The only way it stops is when you lift the pen yourself")]),
    (1245, 1380, [([("留下的印子不必抹去，它会成为这一页的一部分", False)], "The mark stays, and that's okay—it belongs to that chapter")]),
    (1380, 1500, [
        ([("别在一个名字上停太久", False)], "Don't linger too long on one name—"),
        ([("下一页，仍是", False), ("空白", True)], "the next page is still blank"),
    ]),
]


def draw_ink_blot(canvas: Image.Image, cx: float, cy: float, radius: float, alpha: int = 230, color=(28, 52, 86)):
    if radius <= 1.5:
        return
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer, "RGBA")
    pts = []
    for k in range(36):
        ang = (k / 36.0) * math.tau
        wobble = 0.86 + 0.24 * math.sin(ang * 5 + 0.7) + 0.12 * math.cos(ang * 9)
        r = radius * wobble
        pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
    d.polygon(pts, fill=(color[0], color[1], color[2], alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(radius=max(1.5, radius * 0.08)))
    canvas.alpha_composite(layer)


def draw_fountain_pen(canvas: Image.Image, tip_x: float, tip_y: float, lift: float = 0.0):
    d = ImageDraw.Draw(canvas, "RGBA")
    tx, ty = tip_x + lift * 22, tip_y - lift * 38
    # Golden nib
    d.polygon([(tx, ty), (tx + 36, ty + 14), (tx + 24, ty + 32)], fill=(238, 194, 92, 255), outline=(92, 68, 28, 240))
    d.line([(tx, ty), (tx + 24, ty + 18)], fill=(42, 32, 16, 220), width=2)
    # Obsidian pen barrel extending down-right
    d.polygon([(tx + 36, ty + 14), (tx + 24, ty + 32), (tx + 210, ty + 172), (tx + 232, ty + 142)], fill=(18, 26, 36, 255), outline=(126, 168, 192, 180))
    # Gold collar ring
    d.line([(tx + 40, ty + 17), (tx + 28, ty + 35)], fill=(246, 206, 98, 255), width=4)


def draw_notebook_page(canvas: Image.Image, warm_fresh: float = 0.0):
    d = ImageDraw.Draw(canvas, "RGBA")
    px0, py0, pw, ph = 240, 175, 800, 470
    r = int(34 * (1 - warm_fresh) + 46 * warm_fresh)
    g = int(42 * (1 - warm_fresh) + 54 * warm_fresh)
    b = int(52 * (1 - warm_fresh) + 56 * warm_fresh)
    d.rounded_rectangle((px0, py0, px0 + pw, py0 + ph), radius=10, fill=(r, g, b, 242), outline=(112, 152, 172, 155), width=2)
    for ry in range(py0 + 68, py0 + ph - 30, 52):
        d.line([(px0 + 48, ry), (px0 + pw - 48, ry)], fill=(138, 168, 186, 65), width=1)
    return px0, py0, pw, ph


def render_frame(frame: int) -> Image.Image:
    canvas = BG_DESK.copy()
    d = ImageDraw.Draw(canvas, "RGBA")

    if frame < 120:
        px0, py0, pw, ph = draw_notebook_page(canvas)
        r = smooth_out(frame, 10, 115, 6.0, 56.0)
        draw_ink_blot(canvas, 610, 395, r, alpha=235, color=(56, 124, 178))
        draw_fountain_pen(canvas, 610, 395, lift=0.0)

    elif frame < 405:
        # 200x magnified cellulose fiber mesh + ink spreading along fibers
        prog = smooth_out(frame, 125, 395, 0.0, 1.0)
        r_spread = 28 + prog * 310
        cx, cy = WIDTH * 0.5, 405
        # Background ink pool under fibers
        draw_ink_blot(canvas, cx, cy, r_spread, alpha=190, color=(46, 118, 176))
        # Interwoven paper cellulose fibers
        for i in range(65):
            x0 = hash2d(i, 1.7) * WIDTH
            y0 = 165 + hash2d(i, 3.9) * 510
            ang = hash2d(i, 7.1) * math.pi
            L = 180 + hash2d(i, 9.4) * 260
            x1 = x0 + math.cos(ang) * L
            y1 = y0 + math.sin(ang) * L
            dist_c = math.hypot((x0 + x1) * 0.5 - cx, (y0 + y1) * 0.5 - cy)
            soaked = dist_c < r_spread
            col = (88, 168, 224, 215) if soaked else (142, 162, 174, 135)
            d.line([(x0, y0), (x1, y1)], fill=col, width=4)

    elif frame < 735:
        # Notebook line pausing on a name -> ink expanding from midnight to dawn
        px0, py0, pw, ph = draw_notebook_page(canvas)
        f_txt = get_font("zh", 30)
        d.text((px0 + 78, py0 + 84), "今晚又路过那条街，", font=f_txt, fill=(214, 228, 238, 230))
        d.text((px0 + 78, py0 + 136), "笔尖停在你的名字上……", font=f_txt, fill=(214, 228, 238, 230))
        prog = smooth_out(frame, 415, 720, 0.0, 1.0)
        draw_ink_blot(canvas, px0 + 382, py0 + 162, 14 + prog * 115, alpha=220, color=(48, 108, 168))
        draw_fountain_pen(canvas, px0 + 382, py0 + 162, lift=0.0)

    elif frame < 1075:
        # Bleed-through shadow on the next page + solitary black figure looking on
        px0, py0, pw, ph = draw_notebook_page(canvas)
        f_d = get_font("zh", 22)
        d.text((px0 + 78, py0 + 84), "下一页 · 新的日子", font=f_d, fill=(182, 208, 222, 215))
        draw_ink_blot(canvas, px0 + 440, py0 + 235, 92, alpha=110, color=(64, 106, 148))
        draw_lonely_black_figure(canvas, 148, 635, scale=1.02, rim_color=(156, 208, 230), rim_strength=0.85, halo_intensity=0.35, phase=frame * 0.07)

    else:
        # Act 3 (1075..1500): Lifting the pen -> fresh warm lantern-gold blank page & new line written!
        lift = smooth_out(frame, 1075, 1185, 0.0, 1.0)
        fresh = smooth(frame, 1245, 1380, 0.0, 1.0)
        px0, py0, pw, ph = draw_notebook_page(canvas, warm_fresh=fresh)
        if fresh < 0.7:
            draw_ink_blot(canvas, px0 + 382, py0 + 162, 85, alpha=int(180 * (1 - fresh)), color=(48, 108, 168))
        else:
            # Fresh golden line writing onward!
            write_p = smooth_out(frame, 1340, 1460, 0.0, 1.0)
            d.line([(px0 + 78, py0 + 170), (px0 + 78 + 560 * write_p, py0 + 170)], fill=(248, 208, 98, 235), width=3)
            f_new = get_font("zh", 26)
            d.text((px0 + 78, py0 + 116), "新的一章，从今天落笔。", font=f_new, fill=(252, 232, 168, int(245 * write_p)))
        pen_x = smooth(frame, 1340, 1460, px0 + 382, px0 + 638) if fresh >= 0.7 else px0 + 382
        pen_y = py0 + 170 if fresh >= 0.7 else py0 + 162
        draw_fountain_pen(canvas, pen_x, pen_y, lift=lift if fresh < 0.7 else 0.0)
        draw_lonely_black_figure(canvas, 148, 635, scale=1.02, rim_color=(252, 220, 128), rim_strength=0.92, halo_color=(248, 202, 88), halo_intensity=0.85, phase=frame * 0.07)

    cap = get_caption_from_schedule(frame, SCHEDULE)
    if cap is not None:
        lines, op, dy = cap
        draw_stacked_caption(canvas, lines, op, dy)

    if frame < 405:
        draw_ref_footer(canvas, "物理机制：纸张纤维毛细作用（Capillary Action）持续吸附墨液扩散", "Washburn capillary diffusion in porous cellulose", show_illustrative=True)
    elif frame >= 1380:
        draw_ref_footer(canvas, "科学原理：流体毛细现象与纸张纤维渗透", "")

    return canvas.convert("RGB")


def render_covers():
    im16 = make_nocturnal_bg(WIDTH, HEIGHT, star_count=55, seed=22.4)
    draw_notebook_page(im16, warm_fresh=0.45)
    draw_ink_blot(im16, 610, 415, 72, alpha=220, color=(56, 132, 192))
    draw_fountain_pen(im16, 610, 415, lift=0.3)
    draw_stacked_caption(im16, [
        ([("钢笔停得越久，墨", False), ("晕得越大", True)], "The longer the nib rests, the wider the ink bleeds"),
        ([("别在一个名字上停太久", False)], "Don't linger too long on one name"),
    ], 1.0, top_y=44.0)
    im16.convert("RGB").save(OUT_DIR / "cover.png", format="PNG", optimize=True)

    cw, ch = 1080, 1260
    im67 = make_nocturnal_bg(cw, ch, star_count=70, seed=22.4)
    d = ImageDraw.Draw(im67, "RGBA")
    d.rounded_rectangle((120, 480, 960, 1020), radius=14, fill=(36, 46, 56, 240), outline=(116, 162, 184, 165), width=2)
    draw_ink_blot(im67, 510, 740, 118, alpha=230, color=(58, 138, 202))
    draw_fountain_pen(im67, 510, 740, lift=0.25)

    f_badge = get_font("zh", 28)
    btxt = "物理治愈 · 视觉科普"
    bw = d.textlength(btxt, font=f_badge) + 36
    d.rounded_rectangle((56, 56, 56 + bw, 108), radius=10, fill=(18, 36, 48, 215), outline=(120, 178, 198, 165), width=2)
    d.text((74, 66), btxt, font=f_badge, fill=(216, 238, 246, 245))

    f_top, f_big = get_font("zh", 74), get_font("zh", 110)
    l1, l2 = "笔尖停得越久", "墨就晕得越大"
    d.text((cw * 0.5 - d.textlength(l1, font=f_top) * 0.5, 168), l1, font=f_top, fill=(246, 250, 252, 255), stroke_width=4, stroke_fill=(6, 12, 18, 245))
    d.text((cw * 0.5 - d.textlength(l2, font=f_big) * 0.5, 286), l2, font=f_big, fill=(255, 228, 124, 255), stroke_width=5, stroke_fill=(10, 16, 24, 245))

    f_sub = get_font("zh", 40)
    stxt = "别在一个名字上停太久 · 下一页还是空白"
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
        short_title="笔尖停越久墨晕得越大",
        douyin_title="毛细作用告诉你：钢笔停得越久墨晕越大，别在一个名字上停太久",
        desc_body=(
            "钢笔笔尖停在纸上越久，墨就晕得越大——不是笔按下去的，而是纸张纤维借着毛细作用不断把墨吸走，甚至洇透下一页。\n"
            "时间只能让它晕得慢一点，唯一能让它停下来的方式，是你亲手把笔抬起来。\n\n"
            "停过的地方不必抹去，它会成为这一页的一部分。抬起笔，下一页还是空白。\n\n"
            "👍 正在学着翻篇的你，点个「推荐」\n"
            "👉 转给那个一直困在过去里的朋友\n"
            "💬 你的笔尖，曾经在哪个名字或哪一年停了很久？"
        ),
        tags=["物理科普", "情感治愈", "毛细作用", "视觉科普", "释怀"],
        pinned_comment="💬 你的墨，曾经停在谁的名字或者哪一段往事上？现在抬起笔了吗？",
        followup_comment="💡 很多执念不是时间抹平的，而是你终于决定翻开下一页。",
        collection_name="科学浪漫与视觉科普",
    )


if __name__ == "__main__":
    main()
