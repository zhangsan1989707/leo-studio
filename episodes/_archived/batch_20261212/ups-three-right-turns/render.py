#!/opt/homebrew/bin/python3.13
"""
Episode: ups-three-right-turns (50.0s, 1280x720, 30fps)
Original "Nocturnal Slate & Lantern Gold" visual essay on UPS right-turn routing (<10% left turns,
10M gallons saved, 350k extra packages) -> Life detours aren't falling behind; they're moving forward.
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

SLUG = "ups-three-right-turns"
OUT_DIR = ROOT / "out" / SLUG
DURATION = 50.0

BG_CITY = make_nocturnal_bg(WIDTH, HEIGHT, star_count=55, seed=8.8)

SCHEDULE = [
    (0, 120, [
        ([("右转三次 = 左转一次", False)], "Three right turns equal one left turn—"),
        ([("这不是在", False), ("绕远路", True), ("吗？", False)], "isn't that just taking a detour?"),
    ]),
    (120, 260, [([("可全球物流巨头 UPS，左转占比竟不到 ", False), ("10%", True)], "Yet UPS keeps left turns under 10% of all routes")]),
    (260, 410, [([("左转要横穿对向车流，停在路口干等、空烧油", False)], "Turning left means waiting across traffic, idling and burning fuel")]),
    (410, 560, [([("绕三个右转虽多走几步，却一路顺畅不停顿", False)], "Three right turns go slightly farther, yet never stop moving")]),
    (560, 710, [([("一年少烧 ", False), ("1000 万加仑", True), ("油，多送 ", False), ("35 万", True), ("件包裹", False)], "Saving 10 million gallons a year, delivering 350,000 more packages")]),
    (710, 880, [([("人生的路，其实也常常要绕", False)], "Life's roads often require detours too")]),
    (880, 1055, [([("换专业、转行、停下重来，你以为自己落后了", False)], "Switching majors, changing careers—it feels like falling behind")]),
    (1055, 1220, [([("可拉高视角再看，你只是避开了死胡同与拥堵", False)], "Zoom out, and you've simply bypassed dead ends and gridlock")]),
    (1220, 1365, [([("绕远的路，有时才是更稳的路", False)], "The longer loop is sometimes the steadier way")]),
    (1365, 1500, [
        ([("慢一点也没关系", False)], "It's okay to take the long way—"),
        ([("你一直在", False), ("往前走", True)], "you have always been moving forward"),
    ]),
]


def draw_city_grid(canvas: Image.Image, warm_gold: float = 0.0):
    d = ImageDraw.Draw(canvas, "RGBA")
    # Clean isometric-style urban block grid
    for gx in range(180, WIDTH - 140, 140):
        d.line([(gx, 200), (gx, 620)], fill=(48, 84, 106, 135), width=2)
    for gy in range(220, 640, 110):
        d.line([(160, gy), (WIDTH - 160, gy)], fill=(48, 84, 106, 135), width=2)
    # Dark city blocks inside grid
    for gx in range(180, WIDTH - 260, 140):
        for gy in range(220, 550, 110):
            fill_c = (42, 36, 26, 180) if warm_gold > 0.5 else (14, 24, 34, 195)
            d.rounded_rectangle((gx + 16, gy + 16, gx + 124, gy + 94), radius=6, fill=fill_c, outline=(72, 114, 136, 95), width=1)


def render_frame(frame: int) -> Image.Image:
    canvas = BG_CITY.copy()
    d = ImageDraw.Draw(canvas, "RGBA")

    if frame < 710:
        draw_city_grid(canvas, warm_gold=0.0)
        # Left-turn stuck path (terracotta red) vs Right-turn flowing path (cyan -> gold)
        if frame < 410:
            # Left turn stuck at (600, 440)
            d.line([(600, 610), (600, 440)], fill=(218, 106, 88, 235), width=5)
            d.ellipse((590, 430, 610, 450), fill=(238, 114, 94, 255))
            if frame > 260:
                sec = int(smooth(frame, 260, 405, 1, 18))
                draw_mist_tag(canvas, 445, 420, f"等左转 · {sec} 秒", "idling · burning fuel", 1.0, compact=True)
        # Three right turns smooth loop!
        prog = smooth_out(frame, 120, 540, 0.0, 1.0)
        pts = [(600, 610), (600, 330), (740, 330), (740, 440), (320, 440)]
        # Draw progressive polyline
        seg_t = prog * (len(pts) - 1)
        for i in range(len(pts) - 1):
            t_s = clamp(seg_t - i)
            if t_s <= 0:
                break
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            ex, ey = x0 + (x1 - x0) * t_s, y0 + (y1 - y0) * t_s
            d.line([(x0, y0), (ex, ey)], fill=(248, 206, 96, 245), width=6)
            if t_s < 1.0:
                d.ellipse((ex - 8, ey - 8, ex + 8, ey + 8), fill=(255, 244, 202, 255))

        if frame >= 540:
            bx, by = WIDTH - 275, 255
            d.rounded_rectangle((bx, by, bx + 235, by + 195), radius=12, fill=(10, 20, 30, 230), outline=(242, 198, 92, 175), width=2)
            f1, f2 = get_font("zh", 15), get_font("zh", 34)
            d.text((bx + 20, by + 16), "UPS 右转优先算法", font=f1, fill=(176, 210, 226, 220))
            d.text((bx + 20, by + 48), "1000 万加仑", font=f2, fill=(248, 208, 98, 255))
            d.text((bx + 20, by + 90), "每年减少燃油消耗", font=f1, fill=(214, 230, 240, 210))
            d.text((bx + 20, by + 124), "+35 万件", font=f2, fill=(116, 206, 232, 255))
            d.text((bx + 20, by + 166), "同等时间多送包裹", font=f1, fill=(214, 230, 240, 210))

    else:
        # Act 2 -> Act 3 (710..1500): Aerial life-grid with glowing golden winding path rising above straight lines!
        warm = smooth(frame, 1055, 1365, 0.0, 1.0)
        draw_city_grid(canvas, warm_gold=warm)
        prog = smooth_out(frame, 720, 1350, 0.0, 1.0)
        # Straight faded lines for "others"
        d.line([(320, 610), (320, 215)], fill=(96, 138, 160, 115), width=3)
        d.line([(960, 610), (960, 215)], fill=(96, 138, 160, 115), width=3)

        # Winding golden path (detours that keep climbing!)
        wpts = [(460, 600), (460, 490), (600, 490), (600, 380), (740, 380), (740, 270), (640, 220)]
        seg_t = prog * (len(wpts) - 1)
        head_x, head_y = wpts[0]
        for i in range(len(wpts) - 1):
            t_s = clamp(seg_t - i)
            if t_s <= 0:
                break
            x0, y0 = wpts[i]
            x1, y1 = wpts[i + 1]
            head_x, head_y = x0 + (x1 - x0) * t_s, y0 + (y1 - y0) * t_s
            d.line([(x0, y0), (head_x, head_y)], fill=(248, 206, 94, 245), width=7)

        if 860 <= frame < 1180:
            draw_mist_tag(canvas, 340, 490, "换专业", "switched major", 0.95, compact=True)
            draw_mist_tag(canvas, 865, 380, "辞职重来", "started over", 0.95, compact=True)

        draw_lonely_black_figure(
            canvas, head_x, head_y, scale=0.82,
            rim_color=(252, 220, 128), rim_strength=0.95,
            halo_color=(248, 202, 88), halo_intensity=0.92, shadow_stretch=0.6, phase=frame * 0.08,
        )

    cap = get_caption_from_schedule(frame, SCHEDULE)
    if cap is not None:
        lines, op, dy = cap
        draw_stacked_caption(canvas, lines, op, dy)

    if frame < 710:
        draw_ref_footer(canvas, "参考：UPS ORION 路线优化（2004 起推广 · TIME / The Conversation 2017 报道）", "Kendall (2017), Why UPS drivers don't turn left", show_illustrative=True)
    elif frame >= 1365:
        draw_ref_footer(canvas, "资料来源：UPS 物流运筹优化公开数据", "")

    return canvas.convert("RGB")


def render_covers():
    im16 = make_nocturnal_bg(WIDTH, HEIGHT, star_count=65, seed=8.8)
    draw_city_grid(im16, warm_gold=0.8)
    d = ImageDraw.Draw(im16, "RGBA")
    wpts = [(460, 610), (460, 500), (600, 500), (600, 390), (740, 390), (740, 290)]
    for i in range(len(wpts) - 1):
        d.line([wpts[i], wpts[i + 1]], fill=(248, 206, 94, 245), width=8)
    draw_lonely_black_figure(im16, 600, 500, scale=1.05, rim_color=(252, 220, 128), rim_strength=0.95, halo_intensity=0.92)
    draw_stacked_caption(im16, [
        ([("右转三次 = 左转一次", False)], "Three right turns equal one left turn"),
        ([("绕远的路，有时是", False), ("更好的路", True)], "The longer way can be the better road"),
    ], 1.0, top_y=46.0)
    im16.convert("RGB").save(OUT_DIR / "cover.png", format="PNG", optimize=True)

    cw, ch = 1080, 1260
    im67 = make_nocturnal_bg(cw, ch, star_count=80, seed=8.8)
    d = ImageDraw.Draw(im67, "RGBA")
    for gx in range(140, cw - 100, 160):
        d.line([(gx, 520), (gx, 1020)], fill=(52, 88, 110, 135), width=2)
    for gy in range(540, 1040, 120):
        d.line([(120, gy), (cw - 120, gy)], fill=(52, 88, 110, 135), width=2)
    wpts67 = [(300, 990), (300, 860), (540, 860), (540, 720), (780, 720), (780, 570)]
    for i in range(len(wpts67) - 1):
        d.line([wpts67[i], wpts67[i + 1]], fill=(248, 206, 94, 248), width=10)
    draw_lonely_black_figure(im67, 540, 860, scale=1.38, rim_color=(252, 220, 128), rim_strength=0.95, halo_intensity=0.95)

    f_badge = get_font("zh", 28)
    btxt = "运筹浪漫 · 视觉科普"
    bw = d.textlength(btxt, font=f_badge) + 36
    d.rounded_rectangle((56, 56, 56 + bw, 108), radius=10, fill=(18, 36, 48, 215), outline=(120, 178, 198, 165), width=2)
    d.text((74, 66), btxt, font=f_badge, fill=(216, 238, 246, 245))

    f_top, f_big = get_font("zh", 74), get_font("zh", 108)
    l1, l2 = "右转三次不左转", "反而更快更省油"
    d.text((cw * 0.5 - d.textlength(l1, font=f_top) * 0.5, 168), l1, font=f_top, fill=(246, 250, 252, 255), stroke_width=4, stroke_fill=(6, 12, 18, 245))
    d.text((cw * 0.5 - d.textlength(l2, font=f_big) * 0.5, 286), l2, font=f_big, fill=(255, 228, 124, 255), stroke_width=5, stroke_fill=(10, 16, 24, 245))

    f_sub = get_font("zh", 40)
    stxt = "绕远的路有时更稳 · 慢一点也在往前走"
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
        short_title="为什么UPS尽量不左转",
        douyin_title="右转三次等于左转一次？UPS靠绕路年省1000万加仑油：人生弯路亦如此",
        desc_body=(
            "右转三次 = 左转一次，这不是在绕远路吗？可全球物流巨头 UPS 规划路线时，左转占比不到 10%。\n"
            "因为左转要横穿车流干等空烧油；绕右转虽多走几步，却一路不停顿，一年少烧 1000 万加仑油、多送 35 万件包裹。\n\n"
            "人生的路也常常要绕：换专业、转行、停下重来，你以为自己落后了，拉高视角再看，你只是避开了拥堵。慢一点，你一直在往前走。\n\n"
            "👍 正在走弯路的你，点个「推荐」稳住节奏\n"
            "👉 转给那个焦虑自己“落后别人”的朋友\n"
            "💬 你曾经走过哪一段“看似绕远、后来却庆幸”的弯路？"
        ),
        tags=["运筹学", "硬核科普", "人生弯路", "视觉科普", "治愈"],
        pinned_comment="💬 回头看，你走过哪一段当时觉得“绕远了”、后来却庆幸走过的弯路？",
        followup_comment="💡 很多时候不是别人跑得快，只是我们在不同路口避开了看不见的拥堵。",
        collection_name="科学浪漫与视觉科普",
    )


if __name__ == "__main__":
    main()
