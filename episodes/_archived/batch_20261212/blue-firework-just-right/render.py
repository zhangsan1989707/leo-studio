#!/opt/homebrew/bin/python3.13
"""
Episode: blue-firework-just-right (45.0s, 1280x720, 30fps)
Original "Nocturnal Slate & Lantern Gold" visual essay on blue fireworks & CuCl flame chemistry:
Metal flame colors (Sr/Ba/Na/Cu) -> CuCl narrow temperature window (too hot -> white, too cold -> dim) ->
Two solitary black silhouettes on a night pier -> sapphire & lantern-gold fireworks blooming together.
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

SLUG = "blue-firework-just-right"
OUT_DIR = ROOT / "out" / SLUG
DURATION = 45.0

BG_NIGHT = make_nocturnal_bg(WIDTH, HEIGHT, star_count=110, seed=7.7)

SCHEDULE = [
    (0, 105, [([("夜空烟火有红有金，可你见过纯正的", False), ("蓝", True), ("吗？", False)], "Fireworks glow red and gold—but have you seen pure blue?")]),
    (105, 235, [([("焰色来自金属盐：锶红、钡绿、钠金、", False), ("铜蓝", True)], "Colors come from metals: Sr red, Ba green, Na gold, Cu blue")]),
    (235, 375, [([("可发出蓝光的氯化亚铜，极度畏惧", False), ("高温", True)], "Yet blue copper chloride breaks down in excess heat")]),
    (375, 515, [([("火太旺，蓝会烧成白；火太弱，根本亮不起来", False)], "Too hot, it washes white; too cool, it never lights")]),
    (515, 655, [([("唯有温度", False), ("刚刚好", True), ("，纯蓝才会绽放", False)], "Only at the exact right warmth does pure blue bloom")]),
    (655, 815, [([("人与人之间的靠近，其实也一样", False)], "Closeness between two people works the same way")]),
    (815, 975, [([("爱得太急会灼白彼此，退得太远又无声熄灭", False)], "Too urgent burns it white; too distant lets it fade")]),
    (975, 1140, [([("不烫不冷、不远不近，才是最难的", False), ("刚刚好", True)], "Neither scorching nor cold—just right is the rarest balance")]),
    (1140, 1350, [
        ([("纯蓝烟火很稀有", False)], "Pure blue fireworks are rare—"),
        ([("刚刚好的人，", False), ("也是", True)], "and so is the person who fits just right"),
    ]),
]


def draw_firework(canvas: Image.Image, cx: float, cy: float, radius: float, col: Tuple[int, int, int], progress: float, seed: float = 1.0):
    if progress <= 0.01 or progress >= 1.0:
        return
    d = ImageDraw.Draw(canvas, "RGBA")
    fade = clamp(1.0 - max(0.0, progress - 0.55) / 0.45)
    r_now = radius * ease_out_fast(progress)
    for i in range(42):
        ang = (i / 42.0) * math.tau + hash2d(i, seed) * 0.14
        spd = 0.55 + 0.45 * hash2d(i + 11, seed)
        r_tail = max(0.0, r_now * spd - 26)
        r_head = r_now * spd
        x0, y0 = cx + math.cos(ang) * r_tail, cy + math.sin(ang) * r_tail + 18 * progress * progress
        x1, y1 = cx + math.cos(ang) * r_head, cy + math.sin(ang) * r_head + 24 * progress * progress
        al = int(235 * fade)
        d.line([(x0, y0), (x1, y1)], fill=(col[0], col[1], col[2], al), width=2)
        d.ellipse((x1 - 2.5, y1 - 2.5, x1 + 2.5, y1 + 2.5), fill=(255, 255, 255, int(210 * fade)))


def ease_out_fast(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 2.4


def draw_pier_ground(canvas: Image.Image, y_base: float = 615):
    d = ImageDraw.Draw(canvas, "RGBA")
    # Dark water reflection & pier silhouette
    d.rectangle((0, y_base, WIDTH, HEIGHT), fill=(6, 11, 18, 255))
    d.line([(0, y_base), (WIDTH, y_base)], fill=(72, 118, 146, 125), width=2)


def render_frame(frame: int) -> Image.Image:
    canvas = BG_NIGHT.copy()
    d = ImageDraw.Draw(canvas, "RGBA")

    if frame < 105:
        draw_pier_ground(canvas, 615)
        p1 = clamp((frame % 75) / 74.0)
        p2 = clamp(((frame + 35) % 75) / 74.0)
        draw_firework(canvas, 420, 290, 125, (238, 112, 118), p1, 1.1)
        draw_firework(canvas, 860, 310, 130, (248, 206, 98), p2, 2.3)
        draw_lonely_black_figure(canvas, WIDTH * 0.5, 615, scale=1.08, rim_color=(158, 206, 228), rim_strength=0.85, halo_intensity=0.35, phase=frame * 0.07)

    elif frame < 235:
        # 4 sleek periodic element cards: Sr, Ba, Na, Cu
        elems = [
            ("Sr", "锶", "绯红", (222, 92, 96)),
            ("Ba", "钡", "翠绿", (94, 198, 136)),
            ("Na", "钠", "暖金", (246, 198, 86)),
            ("Cu", "铜", "纯蓝", (78, 168, 255)),
        ]
        for idx, (sym, zh, col_name, rgb) in enumerate(elems):
            op = smooth_out(frame, 112 + idx * 22, 136 + idx * 22, 0.0, 1.0)
            if op <= 0.01:
                continue
            cx = 260 + idx * 252
            cy = 395
            cw, ch = 186, 210
            x0, y0 = cx - cw * 0.5, cy - ch * 0.5
            is_cu = (idx == 3)
            d.rounded_rectangle(
                (x0, y0, x0 + cw, y0 + ch), radius=14,
                fill=(12, 22, 32, int(230 * op)),
                outline=(rgb[0], rgb[1], rgb[2], int((245 if is_cu else 175) * op)),
                width=3 if is_cu else 2,
            )
            f_sym, f_z, f_c = get_font("zh", 64), get_font("zh", 24), get_font("zh", 20)
            d.text((cx - d.textlength(sym, font=f_sym) * 0.5, y0 + 36), sym, font=f_sym, fill=(rgb[0], rgb[1], rgb[2], int(255 * op)))
            d.text((cx - d.textlength(zh, font=f_z) * 0.5, y0 + 116), zh, font=f_z, fill=(232, 242, 248, int(240 * op)))
            d.text((cx - d.textlength(col_name, font=f_c) * 0.5, y0 + 154), col_name, font=f_c, fill=(rgb[0], rgb[1], rgb[2], int(225 * op)))
            if is_cu and op > 0.6:
                draw_firework(canvas, cx, y0 + 48, 95, (86, 178, 255), clamp((frame - 185) / 52.0), 4.5)

    elif frame < 655:
        # CuCl temperature window thermometer + live flame orb (too hot -> white, too cold -> dim, just right -> sapphire blue!)
        if frame < 375:
            temp = smooth(frame, 235, 365, 0.50, 0.94)  # overheating -> white
        elif frame < 515:
            temp = smooth(frame, 375, 505, 0.94, 0.14)  # cooling -> dim
        else:
            temp = smooth(frame, 515, 610, 0.14, 0.52)  # just right -> pure sapphire blue!

        # Thermometer on left
        tx, ty0, ty1 = 310, 225, 565
        d.rounded_rectangle((tx - 16, ty0, tx + 16, ty1), radius=16, fill=(18, 28, 38, 230), outline=(128, 168, 188, 180), width=2)
        # Green/blue "sweet spot" band in middle
        d.rectangle((tx - 24, 378, tx + 24, 412), fill=(68, 158, 248, 85), outline=(108, 192, 255, 220), width=1)
        fill_y = ty1 - temp * (ty1 - ty0)
        bar_col = (248, 248, 252, 240) if temp > 0.72 else ((86, 176, 255, 245) if 0.42 <= temp <= 0.62 else (96, 114, 132, 210))
        d.rounded_rectangle((tx - 10, fill_y, tx + 10, ty1 - 4), radius=10, fill=bar_col)

        f_lbl = get_font("zh", 16)
        d.text((tx + 34, ty0 + 8), "过热 · 氯化亚铜分解 → 烧成白光", font=f_lbl, fill=(235, 240, 246, 220))
        d.text((tx + 34, 385), "刚刚好 · 约 1000–1200℃ → 纯蓝", font=f_lbl, fill=(116, 198, 255, 255))
        d.text((tx + 34, ty1 - 24), "过冷 · 能量不足 → 亮不起来", font=f_lbl, fill=(148, 168, 184, 210))

        # Live flame orb / blue firework on right
        ox, oy = 845, 395
        if temp > 0.72:
            glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow, "RGBA")
            gd.ellipse((ox - 96, oy - 96, ox + 96, oy + 96), fill=(255, 255, 255, 215))
            glow = glow.filter(ImageFilter.GaussianBlur(radius=28))
            canvas.alpha_composite(glow)
            d = ImageDraw.Draw(canvas, "RGBA")
            d.ellipse((ox - 34, oy - 34, ox + 34, oy + 34), fill=(255, 255, 255, 255))
            d.text((ox - 54, oy + 96), "过度灼烧 · 泛白", font=f_lbl, fill=(235, 240, 246, 225))
        elif temp < 0.35:
            d.ellipse((ox - 26, oy - 26, ox + 26, oy + 26), fill=(62, 74, 88, 175))
            d.text((ox - 52, oy + 96), "温度不足 · 黯淡", font=f_lbl, fill=(148, 168, 184, 210))
        else:
            p_bw = clamp((frame - 530) / 95.0) if frame >= 530 else 0.45
            draw_firework(canvas, ox, oy, 145, (72, 168, 255), p_bw, 7.2)
            d.text((ox - 52, oy + 125), "刚刚好 · 纯蓝", font=get_font("zh", 20), fill=(116, 202, 255, 255))

    else:
        # Act 2 -> Act 3 (655..1350): Two solitary black silhouettes adjusting distance -> pure blue + lantern-gold fireworks bloom!
        draw_pier_ground(canvas, 615)
        if frame < 815:
            # Too close / urgent -> overexposed white glare between them
            sep = smooth(frame, 655, 790, 120.0, 44.0)
            glare = smooth(frame, 700, 790, 0.0, 1.0)
            if glare > 0.05:
                g = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
                gd = ImageDraw.Draw(g, "RGBA")
                gd.ellipse((WIDTH * 0.5 - 110, 390, WIDTH * 0.5 + 110, 610), fill=(255, 255, 255, int(180 * glare)))
                g = g.filter(ImageFilter.GaussianBlur(radius=32))
                canvas.alpha_composite(g)
            rim_c = (240, 246, 252)
        elif frame < 975:
            # Too far -> cold dark separation
            sep = smooth(frame, 815, 955, 44.0, 260.0)
            rim_c = (112, 148, 172)
        else:
            # Just right distance -> pure sapphire blue & warm lantern-gold fireworks bloom overhead!
            sep = smooth(frame, 975, 1110, 260.0, 82.0)
            rim_c = (128, 204, 255)
            p_b1 = clamp(((frame - 990) % 120) / 118.0)
            p_b2 = clamp(((frame - 1040) % 120) / 118.0)
            p_g1 = clamp(((frame - 1085) % 120) / 118.0)
            if frame >= 990:
                draw_firework(canvas, WIDTH * 0.5, 275, 165, (74, 172, 255), p_b1, 3.1)
            if frame >= 1040:
                draw_firework(canvas, WIDTH * 0.5 - 245, 325, 125, (92, 184, 255), p_b2, 5.4)
            if frame >= 1085:
                draw_firework(canvas, WIDTH * 0.5 + 245, 320, 130, (248, 204, 96), p_g1, 8.8)

        draw_lonely_black_figure(canvas, WIDTH * 0.5 - sep, 615, scale=1.08, rim_color=rim_c, rim_strength=0.90, halo_color=(86, 178, 255) if frame >= 975 else (140, 172, 194), halo_intensity=0.65, phase=frame * 0.07)
        draw_lonely_black_figure(canvas, WIDTH * 0.5 + sep, 615, scale=1.02, rim_color=rim_c, rim_strength=0.90, halo_color=(248, 204, 96) if frame >= 1085 else (140, 172, 194), halo_intensity=0.65, phase=frame * 0.07 + 1.1)

    cap = get_caption_from_schedule(frame, SCHEDULE)
    if cap is not None:
        lines, op, dy = cap
        draw_stacked_caption(canvas, lines, op, dy)

    if 105 <= frame < 655:
        draw_ref_footer(
            canvas,
            "参考：金属盐焰色反应（锶红/钡绿/钠黄/铜蓝）· 氯化亚铜（CuCl）高温易分解致蓝光泛白",
            "Pyrotechnic flame chemistry · Copper(I) chloride emission window",
            show_illustrative=True,
        )
    elif frame >= 1140:
        draw_ref_footer(canvas, "科学原理：焰色反应与氯化亚铜热稳定性窗口", "")

    return canvas.convert("RGB")


def render_covers():
    # 16:9 cover
    im16 = make_nocturnal_bg(WIDTH, HEIGHT, star_count=130, seed=7.7)
    draw_pier_ground(im16, 615)
    draw_firework(im16, WIDTH * 0.5, 310, 175, (74, 174, 255), 0.55, 3.1)
    draw_firework(im16, WIDTH * 0.5 - 290, 360, 115, (248, 204, 96), 0.50, 5.4)
    draw_lonely_black_figure(im16, WIDTH * 0.5 - 76, 615, scale=1.12, rim_color=(128, 206, 255), rim_strength=0.95, halo_color=(82, 176, 255), halo_intensity=0.85)
    draw_lonely_black_figure(im16, WIDTH * 0.5 + 76, 615, scale=1.06, rim_color=(252, 218, 126), rim_strength=0.95, halo_color=(248, 202, 92), halo_intensity=0.85)
    draw_stacked_caption(im16, [
        ([("火太旺，", False), ("蓝", True), ("会烧成白", False)], "Too hot, and blue washes into white"),
        ([("爱太急，人会被推远", False)], "Too urgent, and love pushes away"),
    ], 1.0, top_y=50.0)
    im16.convert("RGB").save(OUT_DIR / "cover.png", format="PNG", optimize=True)

    # 6:7 WeChat Channels cover (1080x1260)
    cw, ch = 1080, 1260
    im67 = make_nocturnal_bg(cw, ch, star_count=150, seed=7.7)
    d = ImageDraw.Draw(im67, "RGBA")
    d.rectangle((0, 1005, cw, ch), fill=(6, 11, 18, 255))
    d.line([(0, 1005), (cw, 1005)], fill=(76, 126, 156, 130), width=2)
    draw_firework(im67, cw * 0.5, 595, 225, (74, 174, 255), 0.55, 3.1)
    draw_firework(im67, cw * 0.5 + 265, 650, 135, (248, 204, 96), 0.52, 8.8)
    draw_lonely_black_figure(im67, cw * 0.5 - 88, 1005, scale=1.44, rim_color=(128, 206, 255), rim_strength=0.95, halo_color=(82, 176, 255), halo_intensity=0.90)
    draw_lonely_black_figure(im67, cw * 0.5 + 88, 1005, scale=1.38, rim_color=(252, 218, 126), rim_strength=0.95, halo_color=(248, 202, 92), halo_intensity=0.90)

    f_badge = get_font("zh", 28)
    btxt = "化学浪漫 · 视觉科普"
    bw = d.textlength(btxt, font=f_badge) + 36
    d.rounded_rectangle((56, 56, 56 + bw, 108), radius=10, fill=(18, 36, 48, 215), outline=(120, 178, 198, 165), width=2)
    d.text((74, 66), btxt, font=f_badge, fill=(216, 238, 246, 245))

    f_top = get_font("zh", 76)
    l1 = "为什么烟花里"
    d.text((cw * 0.5 - d.textlength(l1, font=f_top) * 0.5, 168), l1, font=f_top, fill=(246, 250, 252, 255), stroke_width=4, stroke_fill=(6, 12, 18, 245))

    f_big = get_font("zh", 118)
    l2 = "最难调出纯蓝"
    d.text((cw * 0.5 - d.textlength(l2, font=f_big) * 0.5, 286), l2, font=f_big, fill=(116, 202, 255, 255), stroke_width=5, stroke_fill=(10, 16, 24, 245))

    f_sub = get_font("zh", 40)
    stxt = "火太旺会烧成白 · 爱太急会被推远"
    sw = d.textlength(stxt, font=f_sub) + 54
    d.rounded_rectangle((cw * 0.5 - sw * 0.5, 1084, cw * 0.5 + sw * 0.5, 1158), radius=16, fill=(10, 20, 30, 225), outline=(116, 202, 255, 190), width=2)
    d.text((cw * 0.5 - d.textlength(stxt, font=f_sub) * 0.5, 1098), stxt, font=f_sub, fill=(224, 242, 255, 255))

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
        short_title="为什么纯蓝烟花最罕见",
        douyin_title="烟花里最难调的颜色竟是纯蓝：火太旺会烧成白，爱太急会推远",
        desc_body=(
            "夜空里的烟花有红有绿、有金有紫，唯独纯正的蓝色最罕见。\n"
            "烟花色彩来自金属盐焰色反应：锶烧红、钡烧绿、钠烧金，而蓝色依赖氯化亚铜——可它极度怕热，温度太高会被烧成刺眼的白光，温度太低又根本亮不起来。\n\n"
            "人与人之间其实也一样：爱得太急会灼白彼此，退得太远又无声熄灭。不烫不冷、不远不近，才是最稀有的「刚刚好」。\n\n"
            "👍 愿你也遇见那朵刚刚好的蓝色烟花，点个「推荐」\n"
            "👉 转给那个和你相处最舒服的人\n"
            "💬 你身边有没有那个不用用力讨好、却刚好合拍的人？"
        ),
        tags=["化学浪漫", "硬核科普", "情感共鸣", "视觉科普", "治愈"],
        pinned_comment="💬 你见过真正的蓝色烟花吗？或者，你遇见那个「不远不近、刚刚好」的人了吗？",
        followup_comment="💡 很多感情不是不够喜欢，而是火候太急，把最珍贵的蓝色烧成了刺眼的白。",
        collection_name="科学浪漫与视觉科普",
    )


if __name__ == "__main__":
    main()
