#!/opt/homebrew/bin/python3.13
"""
Episode: saturn-v-first-stage (50.0s, 1280x720, 30fps)
Original "Nocturnal Slate & Lantern Gold" visual essay on NASA Saturn V S-IC first stage:
76% launch mass (2,214t / 2,900t), 168s burn to 67km, stage separation into the Atlantic ->
People who only walk one stretch of the road with you -> Thank you for lifting me here.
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

SLUG = "saturn-v-first-stage"
OUT_DIR = ROOT / "out" / SLUG
DURATION = 50.0

BG_SPACE = make_nocturnal_bg(WIDTH, HEIGHT, star_count=140, seed=16.1)

SCHEDULE = [
    (0, 120, [([("火箭挣脱引力时，最拼命的是", False), ("第一级", True)], "To escape gravity, the first stage gives everything")]),
    (120, 250, [([("它占了整箭四分之三重量，却只燃烧 ", False), ("168 秒", True)], "Three-quarters of the rocket's mass, burning for 168 seconds")]),
    (250, 390, [([("推到 67 公里高空后，燃料耗尽、安静分离", False)], "At 67 kilometers up, empty and spent, it lets go")]),
    (390, 540, [([("因为空箱只剩重量，带着它，谁也飞不上轨道", False)], "An empty tank is pure drag; carrying it keeps both grounded")]),
    (540, 690, [([("它独自坠回大西洋，连掌声都听不见", False)], "It falls back to the ocean alone, far from the applause")]),
    (690, 855, [([("人生这一路，也有许多陪跑的", False), ("第一级", True)], "In life, many people are our first stage too")]),
    (855, 1020, [([("教你走路的人松开手，陪你熬夜的人换了城", False)], "Hands that steadied you step back; friends move to distant cities")]),
    (1020, 1185, [([("你以为是把他们弄丢了，其实是他们用光了力气", False)], "You thought you lost them—they simply gave all they had")]),
    (1185, 1340, [([("然后停在看不见的路口，目送你继续飞", False)], "And stayed at a quiet crossroads, watching you climb")]),
    (1340, 1500, [
        ([("有些人只陪你走过一段路", False)], "Some people only walk one stretch with you—"),
        ([("谢谢你，", False), ("送我到这里", True)], "thank you for getting me here"),
    ]),
]


def draw_rocket(canvas: Image.Image, cx: float, cy: float, scale: float, flame: float, separated: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    # Upper stages (silver-teal + dark stripes)
    uw = 26 * scale
    uh = 110 * scale
    # Nose cone
    d.polygon([(cx, cy - uh - 32 * scale), (cx - uw * 0.5, cy - uh), (cx + uw * 0.5, cy - uh)], fill=(228, 238, 246, 255))
    d.rectangle((cx - uw * 0.5, cy - uh, cx + uw * 0.5, cy), fill=(214, 226, 236, 255), outline=(92, 128, 148, 220), width=1)
    d.rectangle((cx - uw * 0.5, cy - uh * 0.45, cx + uw * 0.5, cy - uh * 0.30), fill=(18, 28, 38, 255))

    # First stage (S-IC) detaches downward when separated > 0
    sep_dy = separated * 190 * scale
    sep_dx = separated * 42 * scale
    s1_w = 34 * scale
    s1_h = 115 * scale
    sx, sy = cx + sep_dx, cy + sep_dy
    d.rectangle((sx - s1_w * 0.5, sy, sx + s1_w * 0.5, sy + s1_h), fill=(192, 206, 218, 255), outline=(72, 98, 116, 220), width=1)
    # Iconic roll-pattern dark bands
    d.rectangle((sx - s1_w * 0.5, sy + s1_h * 0.65, sx + s1_w * 0.5, sy + s1_h * 0.92), fill=(16, 24, 34, 255))
    # Fins
    d.polygon([(sx - s1_w * 0.5, sy + s1_h - 24 * scale), (sx - s1_w * 0.95, sy + s1_h + 6 * scale), (sx - s1_w * 0.5, sy + s1_h)], fill=(48, 66, 82, 255))
    d.polygon([(sx + s1_w * 0.5, sy + s1_h - 24 * scale), (sx + s1_w * 0.95, sy + s1_h + 6 * scale), (sx + s1_w * 0.5, sy + s1_h)], fill=(48, 66, 82, 255))

    # Exhaust plume
    if flame > 0.05:
        glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow, "RGBA")
        fy = sy + s1_h if separated < 0.05 else cy
        fx = sx if separated < 0.05 else cx
        fl_h = (95 + 35 * math.sin(flame * 18)) * scale * flame
        gd.polygon([(fx - s1_w * 0.45, fy), (fx + s1_w * 0.45, fy), (fx, fy + fl_h)], fill=(252, 198, 86, 220))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=max(3, 10 * scale)))
        canvas.alpha_composite(glow)
        d = ImageDraw.Draw(canvas, "RGBA")
        d.polygon([(fx - s1_w * 0.28, fy), (fx + s1_w * 0.28, fy), (fx, fy + fl_h * 0.72)], fill=(255, 244, 206, 245))


def draw_earth_curve(canvas: Image.Image, y_top: float = 550):
    d = ImageDraw.Draw(canvas, "RGBA")
    glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    gd.ellipse((-420, y_top - 16, WIDTH + 420, y_top + 960), fill=(72, 152, 188, 95))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=24))
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas, "RGBA")
    d.ellipse((-420, y_top, WIDTH + 420, y_top + 960), fill=(14, 38, 54, 255), outline=(126, 204, 232, 215), width=3)


def render_frame(frame: int) -> Image.Image:
    canvas = BG_SPACE.copy()
    d = ImageDraw.Draw(canvas, "RGBA")

    if frame < 250:
        # Ignition & ascent with telemetry HUD
        prog = smooth_out(frame, 18, 245, 0.0, 1.0)
        ry = 480 - prog * 180
        draw_rocket(canvas, WIDTH * 0.5, ry, 1.0, flame=1.0, separated=0.0)
        # Right telemetry panel
        alt = 67.0 * prog
        sec = 168.0 * prog
        bx, by = WIDTH - 265, 250
        d.rounded_rectangle((bx, by, bx + 225, by + 160), radius=12, fill=(10, 20, 30, 220), outline=(112, 168, 190, 150), width=1)
        f1, f2 = get_font("zh", 15), get_font("zh", 32)
        d.text((bx + 20, by + 16), "S-IC 第一级 · 76% 起飞质量", font=f1, fill=(172, 206, 222, 220))
        d.text((bx + 20, by + 48), f"{alt:4.1f} 公里", font=f2, fill=(248, 208, 98, 255))
        d.text((bx + 20, by + 98), f"已燃烧 {int(sec):3d} / 168 秒", font=get_font("zh", 18), fill=(224, 238, 246, 230))
        # Fuel bar draining
        d.rounded_rectangle((bx + 20, by + 132, bx + 205, by + 144), radius=6, fill=(26, 40, 52, 210))
        d.rounded_rectangle((bx + 20, by + 132, bx + 20 + int(185 * (1 - prog * 0.92)), by + 144), radius=6, fill=(246, 198, 86, 240))

    elif frame < 690:
        # Stage separation over curved Earth horizon
        sep = smooth(frame, 260, 480, 0.0, 1.0)
        draw_earth_curve(canvas, y_top=535)
        draw_rocket(canvas, WIDTH * 0.5, 315 - sep * 65, 0.92, flame=0.85 if frame > 310 else 0.2, separated=sep)
        if frame >= 360:
            op = smooth(frame, 360, 400, 0.0, 1.0)
            draw_mist_tag(canvas, WIDTH * 0.5 + 185, 455, "S-IC 第一级 · 坠入大西洋", "spent booster returns alone", op, compact=True)

    elif frame < 1185:
        # Quiet twilight crossroads: two solitary black figures -> one stops at a glowing lamp post while the other walks forward!
        walk = smooth(frame, 740, 1150, 0.0, 1.0)
        # Perspective road into twilight mist
        d.polygon([(WIDTH * 0.5 - 32, 320), (WIDTH * 0.5 + 32, 320), (WIDTH * 0.5 + 380, HEIGHT), (WIDTH * 0.5 - 380, HEIGHT)], fill=(12, 22, 32, 245))
        d.line([(WIDTH * 0.5, 325), (WIDTH * 0.5, HEIGHT)], fill=(246, 204, 108, 95), width=2)
        # Warm streetlamp glow on left roadside where companion stays behind
        lamp_x, lamp_y = 430, 540
        g = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(g, "RGBA")
        gd.ellipse((lamp_x - 120, lamp_y - 160, lamp_x + 120, lamp_y + 70), fill=(248, 202, 92, 95))
        g = g.filter(ImageFilter.GaussianBlur(radius=30))
        canvas.alpha_composite(g)
        # Companion figure stays at the roadside lamp post
        draw_lonely_black_figure(
            canvas, lamp_x, 580, scale=0.92, rim_color=(248, 208, 118), rim_strength=0.88,
            halo_color=(248, 202, 92), halo_intensity=0.72, phase=frame * 0.06,
        )
        # Main figure moves farther up the road toward horizon light
        fx = smooth(frame, 740, 1150, 560.0, WIDTH * 0.5)
        fy = smooth(frame, 740, 1150, 620.0, 468.0)
        fsc = smooth(frame, 740, 1150, 1.12, 0.68)
        draw_lonely_black_figure(
            canvas, fx, fy, scale=fsc, rim_color=(168, 218, 238), rim_strength=0.90,
            halo_color=(248, 208, 108), halo_intensity=0.55, phase=frame * 0.08,
        )

    else:
        # Finale (1185..1500): Golden spacecraft gliding peacefully above Earth's horizon + warm glow
        prog = smooth(frame, 1185, 1500, 0.0, 1.0)
        draw_earth_curve(canvas, y_top=520)
        sx = 420 + prog * 440
        sy = 365 - math.sin(prog * math.pi) * 45
        # Sleek golden spacecraft + solar wings
        glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow, "RGBA")
        gd.ellipse((sx - 70, sy - 70, sx + 70, sy + 70), fill=(252, 208, 98, 130))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=22))
        canvas.alpha_composite(glow)
        d = ImageDraw.Draw(canvas, "RGBA")
        d.line([(sx - 92, sy), (sx + 92, sy)], fill=(128, 198, 232, 235), width=8)
        d.rounded_rectangle((sx - 22, sy - 16, sx + 22, sy + 16), radius=6, fill=(248, 206, 98, 255), outline=(255, 244, 202, 255), width=2)

    cap = get_caption_from_schedule(frame, SCHEDULE)
    if cap is not None:
        lines, op, dy = cap
        draw_stacked_caption(canvas, lines, op, dy)

    if frame < 690:
        draw_ref_footer(
            canvas,
            "参考：NASA Saturn V（S-IC 第一级满载约 2,214 吨 / 整箭起飞约 2,900 吨 / 燃烧约 168 秒）",
            "NASA Apollo / Saturn V Flight Manual",
            show_illustrative=True,
        )
    elif frame >= 1340:
        draw_ref_footer(canvas, "资料来源：NASA Saturn V 运载火箭分级参数", "")

    return canvas.convert("RGB")


def render_covers():
    im16 = make_nocturnal_bg(WIDTH, HEIGHT, star_count=140, seed=16.1)
    draw_earth_curve(im16, y_top=535)
    draw_rocket(im16, WIDTH * 0.5, 365, 1.0, flame=1.0, separated=0.35)
    draw_stacked_caption(im16, [
        ([("火箭最用力的是", False), ("第一级", True)], "The first stage gives everything"),
        ([("有些人只陪你走过一段路", False)], "Some people only walk one stretch with you"),
    ], 1.0, top_y=48.0)
    im16.convert("RGB").save(OUT_DIR / "cover.png", format="PNG", optimize=True)

    cw, ch = 1080, 1260
    im67 = make_nocturnal_bg(cw, ch, star_count=170, seed=16.1)
    d = ImageDraw.Draw(im67, "RGBA")
    d.ellipse((-320, 960, cw + 320, 1800), fill=(14, 38, 54, 255), outline=(126, 204, 232, 215), width=3)
    draw_rocket(im67, cw * 0.5, 675, 1.25, flame=1.0, separated=0.45)

    f_badge = get_font("zh", 28)
    btxt = "航天隐喻 · 视觉科普"
    bw = d.textlength(btxt, font=f_badge) + 36
    d.rounded_rectangle((56, 56, 56 + bw, 108), radius=10, fill=(18, 36, 48, 215), outline=(120, 178, 198, 165), width=2)
    d.text((74, 66), btxt, font=f_badge, fill=(216, 238, 246, 245))

    f_top, f_big = get_font("zh", 76), get_font("zh", 112)
    l1, l2 = "火箭最用力的", "是第一级"
    d.text((cw * 0.5 - d.textlength(l1, font=f_top) * 0.5, 168), l1, font=f_top, fill=(246, 250, 252, 255), stroke_width=4, stroke_fill=(6, 12, 18, 245))
    d.text((cw * 0.5 - d.textlength(l2, font=f_big) * 0.5, 286), l2, font=f_big, fill=(255, 228, 124, 255), stroke_width=5, stroke_fill=(10, 16, 24, 245))

    f_sub = get_font("zh", 40)
    stxt = "有些人只陪你一程 · 却把你送到了这里"
    sw = d.textlength(stxt, font=f_sub) + 52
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
        short_title="火箭最用力的是第一级",
        douyin_title="土星五号第一级占3/4重量只燃168秒：有些人只陪你一程却送你上天",
        desc_body=(
            "土星五号第一级占了整箭四分之三重量，却只燃烧 168 秒，把火箭推到 67 公里高空后就安静分离、独自坠入大西洋。\n"
            "因为烧空的燃料箱只剩重量，带着它，谁也飞不上轨道。\n\n"
            "人生路上也有很多个「第一级」：松开手的父母、奔赴另一座城市的挚友、在某个路口下车的人。\n"
            "别怪离开的人，谢谢你，用最用力的一段，送我到这里。\n\n"
            "👍 想起陪你走过一程的人，点个「推荐」\n"
            "👉 转给那个曾用力托举过你的人\n"
            "💬 谁是你人生里的「第一级」？评论区写下对 TA 的一句话"
        ),
        tags=["航天科普", "离别治愈", "人生感悟", "视觉科普", "成长"],
        pinned_comment="💬 谁是你人生里的「第一级」？哪怕后来走散了，评论区留一句谢谢吧。",
        followup_comment="💡 每一枚飞上太空的火箭，都是一路卸下重量才抵达轨道的；我们其实也是某个人的第一级。",
        collection_name="宇宙尺度与视觉科普",
    )


if __name__ == "__main__":
    main()
