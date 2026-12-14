#!/opt/homebrew/bin/python3.13
"""
Episode: starlight-400-years (45.0s, 1280x720, 30fps)
Original "Nocturnal Slate & Lantern Gold" visual essay on light-travel delay:
Moon 1.3s -> Sun 8m20s -> Polaris 433 ly -> Andromeda 2.5M ly ->
Solitary black figures separated by years -> Golden bridge of meeting now.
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
    hash2d,
    make_nocturnal_bg,
    smooth,
    smooth_out,
    write_publish_kit,
)

SLUG = "starlight-400-years"
OUT_DIR = ROOT / "out" / SLUG
DURATION = 45.0

BG_SPACE = make_nocturnal_bg(WIDTH, HEIGHT, star_count=140, seed=4.2)

SCHEDULE = [
    (0, 105, [([("你今晚抬头看见的", False), ("北极星", True)], "The North Star you see tonight")]),
    (105, 210, [([("光速再快，也得穿过漫长距离", False)], "Even light needs time to cross the dark")]),
    (210, 330, [([("月光抵达双眼，需要 ", False), ("1.3 秒", True)], "Moonlight takes 1.3 seconds to reach you")]),
    (330, 465, [([("此刻照在你身上的太阳，已是 ", False), ("8 分钟前", True)], "The sunlight on your skin left 8 minutes ago")]),
    (465, 615, [([("北极星的这束光，已跋涉 ", False), ("433 年", True)], "Polaris's beam has traveled 433 years")]),
    (615, 765, [([("仙女座星系的光，出发于 ", False), ("250 万年前", True)], "Andromeda's light left 2.5 million years ago")]),
    (765, 915, [([("隔得越远，看见的就越是", False), ("过去", True)], "The farther the distance, the older the image")]),
    (915, 1065, [([("久未谋面的人，你记住的仍是旧模样", False)], "For those far away, we only hold who they used to be")]),
    (1065, 1200, [([("唯有走近，看见的才是", False), ("此刻", True)], "Only by drawing close do we see the present")]),
    (1200, 1350, [
        ([("星光总会迟到", False)], "Starlight is always late—"),
        ([("但你可以，", False), ("现在就去见", True)], "but you don't have to be"),
    ]),
]


def draw_star_flare(canvas: Image.Image, cx: float, cy: float, r: float, col=(255, 240, 195), intensity: float = 1.0):
    if intensity <= 0.02:
        return
    glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    gd.ellipse((cx - r * 2.2, cy - r * 2.2, cx + r * 2.2, cy + r * 2.2), fill=(col[0], col[1], col[2], int(125 * intensity)))
    gd.line([(cx - r * 3.8, cy), (cx + r * 3.8, cy)], fill=(255, 250, 235, int(190 * intensity)), width=2)
    gd.line([(cx, cy - r * 3.8), (cx, cy + r * 3.8)], fill=(255, 250, 235, int(190 * intensity)), width=2)
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(2, r * 0.45)))
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas, "RGBA")
    d.ellipse((cx - r * 0.45, cy - r * 0.45, cx + r * 0.45, cy + r * 0.45), fill=(255, 254, 248, int(255 * intensity)))


def draw_celestial_body(canvas: Image.Image, cx: float, cy: float, r: float, base_col, rim_col, label: str = ""):
    d = ImageDraw.Draw(canvas, "RGBA")
    glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    gd.ellipse((cx - r * 1.25, cy - r * 1.25, cx + r * 1.25, cy + r * 1.25), fill=(rim_col[0], rim_col[1], rim_col[2], 70))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(3, r * 0.28)))
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas, "RGBA")
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(base_col[0], base_col[1], base_col[2], 255), outline=(rim_col[0], rim_col[1], rim_col[2], 210), width=2)
    # Subtle crescent highlight
    d.arc((cx - r + 2, cy - r + 2, cx + r - 2, cy + r - 2), start=-55, end=55, fill=(255, 252, 238, 170), width=3)
    if label:
        f = get_font("zh", 16)
        d.text((cx - d.textlength(label, font=f) * 0.5, cy + r + 10), label, font=f, fill=(205, 224, 235, 210))


def draw_city_silhouette(canvas: Image.Image, y_base: float, warm_glow: float = 0.0):
    d = ImageDraw.Draw(canvas, "RGBA")
    # Dark skyline left & right with subtle glowing windows
    buildings = [
        (0, 110, 180), (110, 90, 130), (200, 130, 210), (330, 85, 110),
        (865, 95, 125), (960, 125, 200), (1085, 105, 155), (1190, 95, 185),
    ]
    for bx, bw, bh in buildings:
        by0 = y_base - bh
        d.rectangle((bx, by0, bx + bw, HEIGHT), fill=(8, 13, 20, 255))
        # Tiny dim windows
        for wy in range(int(by0 + 18), int(y_base - 18), 22):
            for wx in range(int(bx + 14), int(bx + bw - 14), 20):
                if hash2d(wx, wy) > 0.55:
                    col = (245, 206, 118, int(90 + 95 * warm_glow)) if hash2d(wx * 2, wy) > 0.4 else (112, 168, 192, 75)
                    d.rectangle((wx, wy, wx + 8, wy + 10), fill=col)
    # Quiet hill ground
    d.polygon([(0, y_base), (WIDTH * 0.35, y_base - 18), (WIDTH * 0.5, y_base - 26), (WIDTH * 0.65, y_base - 18), (WIDTH, y_base), (WIDTH, HEIGHT), (0, HEIGHT)], fill=(6, 10, 16, 255))


def render_frame(frame: int) -> Image.Image:
    canvas = BG_SPACE.copy()
    d = ImageDraw.Draw(canvas, "RGBA")

    if frame < 210:
        # Opening: Polaris gleaming high over solitary black figure gazing up
        pulse = 1.0 + 0.15 * math.sin(frame * 0.1)
        draw_star_flare(canvas, WIDTH * 0.5, 235, 24 * pulse, (255, 236, 178), 1.0)
        draw_city_silhouette(canvas, 610, warm_glow=0.2)
        draw_lonely_black_figure(
            canvas, WIDTH * 0.5, 594, scale=1.05,
            rim_color=(168, 214, 234), rim_strength=0.82,
            halo_color=(245, 204, 104), halo_intensity=0.45, phase=frame * 0.07,
        )

    elif frame < 330:
        # Earth -> Moon light beam (1.3s)
        prog = smooth_out(frame, 218, 305, 0.0, 1.0)
        draw_celestial_body(canvas, 340, 390, 96, (26, 72, 108), (112, 192, 224), "地球")
        draw_celestial_body(canvas, 960, 390, 34, (132, 146, 162), (218, 228, 238), "月球")
        bx1 = 924 - prog * (924 - 442)
        d.line([(924, 390), (bx1, 390)], fill=(252, 224, 134, 235), width=4)
        draw_star_flare(canvas, bx1, 390, 10, (255, 238, 170), 0.95)
        f_big = get_font("zh", 50)
        val = f"{1.3 * prog:.1f} 秒"
        d.text((WIDTH * 0.5 - d.textlength(val, font=f_big) * 0.5, 515), val, font=f_big, fill=(248, 206, 98, 255))
        f_sub = get_font("zh", 16)
        st = "月地距离约 38 万公里 · 光速 30 万公里/秒"
        d.text((WIDTH * 0.5 - d.textlength(st, font=f_sub) * 0.5, 578), st, font=f_sub, fill=(182, 208, 222, 210))

    elif frame < 465:
        # Sun -> Earth light beam (8m20s)
        prog = smooth_out(frame, 338, 442, 0.0, 1.0)
        draw_celestial_body(canvas, 1110, 390, 210, (226, 146, 52), (255, 224, 132), "")
        draw_celestial_body(canvas, 210, 390, 34, (32, 86, 126), (126, 204, 236), "地球")
        bx1 = 894 - prog * (894 - 248)
        d.line([(894, 390), (bx1, 390)], fill=(255, 212, 108, 240), width=4)
        draw_star_flare(canvas, bx1, 390, 11, (255, 234, 155), 0.95)
        sec_now = int(round(500 * prog))
        m_v, s_v = divmod(sec_now, 60)
        f_big = get_font("zh", 50)
        val = f"{m_v} 分 {s_v:02d} 秒"
        d.text((WIDTH * 0.5 - d.textlength(val, font=f_big) * 0.5, 515), val, font=f_big, fill=(248, 206, 98, 255))
        f_sub = get_font("zh", 16)
        st = "日地距离约 1.5 亿公里"
        d.text((WIDTH * 0.5 - d.textlength(st, font=f_sub) * 0.5, 578), st, font=f_sub, fill=(182, 208, 222, 210))

    elif frame < 615:
        # Polaris 433 light years: radial starfield warp tunnel
        prog = smooth_out(frame, 465, 600, 0.0, 1.0)
        cx, cy = WIDTH * 0.5, 375
        for i in range(95):
            ang = hash2d(i, 1.3) * math.tau
            r0 = 28 + hash2d(i, 5.7) * 140
            r1 = r0 + (40 + 260 * prog) * (0.4 + 0.6 * hash2d(i, 9.2))
            al = int(70 + 135 * hash2d(i, 3.3))
            d.line([(cx + math.cos(ang) * r0, cy + math.sin(ang) * r0), (cx + math.cos(ang) * r1, cy + math.sin(ang) * r1)], fill=(185, 220, 240, al), width=1)
        draw_star_flare(canvas, cx, cy, 26, (255, 238, 176), 1.0)
        f_big = get_font("zh", 52)
        yr = int(round(433 * prog))
        val = f"{yr} 光年"
        d.text((cx - d.textlength(val, font=f_big) * 0.5, 512), val, font=f_big, fill=(248, 206, 98, 255))
        f_sub = get_font("zh", 17)
        st = "它出发的时候，人间还是明朝"
        d.text((cx - d.textlength(st, font=f_sub) * 0.5, 578), st, font=f_sub, fill=(205, 224, 236, 220))

    elif frame < 765:
        # Andromeda 2.5M light years: procedural spiral galaxy
        prog = smooth_out(frame, 615, 745, 0.0, 1.0)
        cx, cy = WIDTH * 0.5, 375
        rot = frame * 0.012
        for arm in range(2):
            for k in range(110):
                t = k / 110.0
                ang = arm * math.pi + t * 4.2 + rot
                rx = (18 + t * 210) * math.cos(ang)
                ry = (18 + t * 210) * math.sin(ang) * 0.42
                px = cx + rx * 0.92 - ry * 0.38
                py = cy + rx * 0.38 + ry * 0.92
                al = int(220 * (1 - t * 0.72))
                sr = 1.5 + 2.2 * (1 - t)
                col = (245, 222, 168, al) if t < 0.3 else (142, 198, 232, al)
                d.ellipse((px - sr, py - sr, px + sr, py + sr), fill=col)
        draw_star_flare(canvas, cx, cy, 18, (255, 240, 195), 0.95)
        f_big = get_font("zh", 50)
        val = f"{250 * prog:.0f} 万光年"
        d.text((cx - d.textlength(val, font=f_big) * 0.5, 515), val, font=f_big, fill=(248, 206, 98, 255))
        f_sub = get_font("zh", 17)
        st = "这束光启程时，地球上尚未出现现代人类"
        d.text((cx - d.textlength(st, font=f_sub) * 0.5, 578), st, font=f_sub, fill=(205, 224, 236, 220))

    else:
        # Act 2 -> Act 3 (765..1350): Two solitary black silhouettes separated across the night -> walking together under warm golden starlight!
        meet = smooth(frame, 1065, 1215, 0.0, 1.0)
        draw_city_silhouette(canvas, 610, warm_glow=0.15 + 0.85 * meet)

        # Warm golden horizon glow blooming as they draw near
        if meet > 0.02:
            glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow, "RGBA")
            gd.ellipse((WIDTH * 0.5 - 320, 410, WIDTH * 0.5 + 320, 740), fill=(245, 192, 82, int(105 * meet)))
            glow = glow.filter(ImageFilter.GaussianBlur(radius=48))
            canvas.alpha_composite(glow)
            d = ImageDraw.Draw(canvas, "RGBA")

        lx = smooth(frame, 1065, 1215, 290.0, 588.0)
        rx = smooth(frame, 1065, 1215, 990.0, 692.0)

        # Faint beam connecting them in Act 2
        if frame < 1120:
            al_b = int(130 * (1.0 - meet))
            d.line([(lx + 24, 480), (rx - 24, 480)], fill=(158, 206, 228, al_b), width=2)

        # Memory tag in Act 2
        if 860 <= frame < 1075:
            op_m = min(smooth(frame, 860, 885, 0.0, 1.0), smooth(frame, 1045, 1075, 1.0, 0.0))
            draw_mist_tag(canvas, WIDTH * 0.5, 360, "记忆里的 TA · 三年前", "last met: 3 years ago", op_m, compact=True)

        rim_c = (
            int(156 * (1 - meet) + 252 * meet),
            int(208 * (1 - meet) + 216 * meet),
            int(228 * (1 - meet) + 124 * meet),
        )
        draw_lonely_black_figure(
            canvas, lx, 594, scale=1.08, rim_color=rim_c, rim_strength=0.85,
            halo_color=(248, 202, 92), halo_intensity=0.35 + 0.60 * meet, phase=frame * 0.07,
        )
        draw_lonely_black_figure(
            canvas, rx, 594, scale=1.02, rim_color=rim_c, rim_strength=0.85,
            halo_color=(248, 202, 92), halo_intensity=0.35 + 0.60 * meet, phase=frame * 0.07 + 1.2,
        )
        draw_star_flare(canvas, WIDTH * 0.5, 255, 16 + 10 * meet, (255, 232, 162), 0.75 + 0.25 * meet)

    cap = get_caption_from_schedule(frame, SCHEDULE)
    if cap is not None:
        lines, op, dy = cap
        draw_stacked_caption(canvas, lines, op, dy)

    if 210 <= frame < 765:
        draw_ref_footer(
            canvas,
            "参考：光速约 30 万 km/s · 月地 38 万 km · 日地 1.5 亿 km · 北极星约 433 光年 · 仙女座约 250 万光年",
            "Astronomical distances & light-travel time",
            show_illustrative=True,
        )
    elif frame >= 1200:
        draw_ref_footer(canvas, "数据来源：NASA / ESA 天文观测常数", "")

    return canvas.convert("RGB")


def render_covers():
    # 16:9 cover
    im16 = make_nocturnal_bg(WIDTH, HEIGHT, star_count=150, seed=4.2)
    draw_city_silhouette(im16, 610, warm_glow=0.65)
    draw_star_flare(im16, WIDTH * 0.5, 315, 28, (255, 232, 162), 1.0)
    draw_lonely_black_figure(im16, 585, 596, scale=1.12, rim_color=(252, 218, 126), rim_strength=0.92, halo_intensity=0.85)
    draw_lonely_black_figure(im16, 695, 596, scale=1.06, rim_color=(252, 218, 126), rim_strength=0.92, halo_intensity=0.85)
    draw_stacked_caption(im16, [
        ([("你看到的北极星", False)], "The North Star you see tonight"),
        ([("是 ", False), ("433 年前", True), (" 的光", False)], "left its surface 433 years ago"),
    ], 1.0, top_y=52.0)
    im16.convert("RGB").save(OUT_DIR / "cover.png", format="PNG", optimize=True)

    # 6:7 WeChat Channels cover (1080x1260)
    cw, ch = 1080, 1260
    im67 = make_nocturnal_bg(cw, ch, star_count=180, seed=4.2)
    d = ImageDraw.Draw(im67, "RGBA")
    # Quiet hill at bottom
    d.polygon([(0, 1020), (cw * 0.5, 972), (cw, 1020), (cw, ch), (0, ch)], fill=(6, 10, 16, 255))
    draw_star_flare(im67, cw * 0.5, 565, 38, (255, 232, 162), 1.0)
    draw_lonely_black_figure(im67, cw * 0.5 - 78, 995, scale=1.45, rim_color=(252, 218, 126), rim_strength=0.95, halo_intensity=0.92)
    draw_lonely_black_figure(im67, cw * 0.5 + 78, 995, scale=1.38, rim_color=(252, 218, 126), rim_strength=0.95, halo_intensity=0.92)

    f_badge = get_font("zh", 28)
    btxt = "宇宙尺度 · 视觉科普"
    bw = d.textlength(btxt, font=f_badge) + 36
    d.rounded_rectangle((56, 56, 56 + bw, 108), radius=10, fill=(18, 36, 48, 215), outline=(120, 178, 198, 165), width=2)
    d.text((74, 66), btxt, font=f_badge, fill=(216, 238, 246, 245))

    f_top = get_font("zh", 78)
    l1 = "抬头看见的星光"
    d.text((cw * 0.5 - d.textlength(l1, font=f_top) * 0.5, 168), l1, font=f_top, fill=(246, 250, 252, 255), stroke_width=4, stroke_fill=(6, 12, 18, 245))

    f_num, f_unit = get_font("zh", 142), get_font("zh", 84)
    p1, p2 = "433", " 年前出发"
    w1, w2 = d.textlength(p1, font=f_num), d.textlength(p2, font=f_unit)
    sx = cw * 0.5 - (w1 + w2) * 0.5
    d.text((sx, 272), p1, font=f_num, fill=(255, 228, 124, 255), stroke_width=5, stroke_fill=(10, 16, 24, 245))
    d.text((sx + w1, 326), p2, font=f_unit, fill=(248, 218, 122, 255), stroke_width=4, stroke_fill=(10, 16, 24, 245))

    f_sub = get_font("zh", 42)
    stxt = "星光总会迟到 · 想见的人现在去见"
    sw = d.textlength(stxt, font=f_sub) + 56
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
        short_title="北极星的光433年前出发",
        douyin_title="抬头看见的北极星竟是433年前的光：离得越远越是过去",
        desc_body=(
            "光速每秒 30 万公里，可抬头看见的每一颗星，依然都是它过去的样子。\n"
            "月光抵达双眼需要 1.3 秒，太阳需要 8 分 20 秒，北极星这束光跋涉了 433 年，仙女座星系的光甚至出发于 250 万年前。\n\n"
            "隔得越远，看见的就越是过去。久未谋面的人，你记住的仍是几年前的旧模样。\n"
            "星光总会迟到，但你可以，现在就去见。\n\n"
            "👍 看完心里一动点个「推荐」，别让牵挂一直停在回忆里\n"
            "👉 转给那个你很久没见、却一直想见的人\n"
            "💬 你此刻脑海里第一个浮现的人，有多久没见了？评论区写下时间"
        ),
        tags=["星空科普", "天文学", "视觉科普", "人生感悟", "治愈"],
        pinned_comment="💬 你现在最想见的那个人，上一次见面是什么时候？评论区写下那个年份或月份吧！",
        followup_comment="💡 很多人把「改天约」一拖就是三年，等再见面才发现，彼此早已不是记忆里的样子。",
        collection_name="宇宙尺度与视觉科普",
    )


if __name__ == "__main__":
    main()
