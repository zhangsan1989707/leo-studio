#!/opt/homebrew/bin/python3.13
"""
Episode: go-board-hindsight-fog (50.0s, 1280x720, 30fps)
Original "Nocturnal Slate & Lantern Gold" visual essay on Go combinatorics (361 points, 2x10^170)
and Hindsight Bias: Seeing 3 moves in the fog -> Reviewing the whole board later -> Be gentle to your past self.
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

SLUG = "go-board-hindsight-fog"
OUT_DIR = ROOT / "out" / SLUG
DURATION = 50.0

BG_MIST = make_nocturnal_bg(WIDTH, HEIGHT, star_count=60, seed=9.9)

SCHEDULE = [
    (0, 120, [([("如果能重来，你还会走", False), ("那一步", True), ("吗？", False)], "If you could go back, would you make the same move?")]),
    (120, 260, [([("一盘围棋有 ", False), ("361", True), (" 个落点，局面超全宇宙原子数 90 位", False)], "361 intersections—2×10¹⁷⁰ states, dwarfing atoms in the universe")]),
    (260, 410, [([("当时的你，站在浓雾里，只看得清", False), ("眼前三步", True)], "Back then, standing in fog, you could only see three moves ahead")]),
    (410, 560, [([("多年后复盘，整盘棋一览无余，错处一眼看穿", False)], "Years later in review, the whole board is crystal clear")]),
    (560, 710, [([("心理学称作", False), ("后见之明偏差", True), ("：知结局便觉早该知道", False)], "Hindsight bias makes past outcomes look obvious all along")]),
    (710, 880, [([("于是你用今天的答案，苛责当年雾里的自己", False)], "So you judge your fog-bound self with today's answers")]),
    (880, 1055, [([("可就算今天的你退回那天，依然只能看清三步", False)], "Even if today's you walked back, you'd still see only three steps")]),
    (1055, 1230, [([("你只是借着当时仅有的光，做完了能做的最好", False)], "You simply did your best with the only light you had")]),
    (1230, 1365, [([("而此刻的你，也同样站在未知的雾里", False)], "And right now, you are standing in the fog once more")]),
    (1365, 1500, [
        ([("你不是下错了棋", False)], "You didn't play it wrong—"),
        ([("你只是，", False), ("在雾里", True)], "you were just in the fog"),
    ]),
]


def draw_go_board(canvas: Image.Image, cx: float, cy: float, size: float, fog_alpha: float = 0.0, show_markers: bool = False):
    d = ImageDraw.Draw(canvas, "RGBA")
    x0, y0 = cx - size * 0.5, cy - size * 0.5
    d.rounded_rectangle((x0 - 16, y0 - 16, x0 + size + 16, y0 + size + 16), radius=10, fill=(28, 38, 48, 240), outline=(118, 158, 178, 175), width=2)
    step = size / 18.0
    for i in range(19):
        p = i * step
        d.line([(x0 + p, y0), (x0 + p, y0 + size)], fill=(122, 156, 174, 125), width=1)
        d.line([(x0, y0 + p), (x0 + size, y0 + p)], fill=(122, 156, 174, 125), width=1)

    # Deterministic stones on the board
    stones = [(6, 7, 0), (7, 8, 1), (8, 7, 0), (8, 9, 1), (9, 8, 0), (10, 9, 1), (7, 10, 0), (11, 8, 1), (10, 11, 0), (12, 10, 1), (9, 10, 0), (6, 9, 1)]
    r = step * 0.42
    for gx, gy, is_white in stones:
        sx, sy = x0 + gx * step, y0 + gy * step
        fill_c = (232, 240, 246, 255) if is_white else (12, 18, 26, 255)
        out_c = (140, 168, 186, 220) if is_white else (106, 142, 164, 210)
        d.ellipse((sx - r, sy - r, sx + r, sy + r), fill=fill_c, outline=out_c, width=1)

    if show_markers:
        # Highlight "当年这步" in terracotta & "早该下这" in teal-gold
        mx, my = x0 + 9 * step, y0 + 8 * step
        d.ellipse((mx - r * 1.4, my - r * 1.4, mx + r * 1.4, my + r * 1.4), outline=(228, 104, 88, 245), width=3)
        ox, oy = x0 + 11 * step, y0 + 10 * step
        d.ellipse((ox - r * 1.4, oy - r * 1.4, ox + r * 1.4, oy + r * 1.4), outline=(104, 212, 176, 245), width=3)

    if fog_alpha > 0.02:
        fog = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        fd = ImageDraw.Draw(fog, "RGBA")
        fd.rectangle((x0 - 20, y0 - 20, x0 + size + 20, y0 + size + 20), fill=(10, 18, 26, int(218 * fog_alpha)))
        # Clear lantern-lit 3-move circle around center
        lx, ly = x0 + 9 * step, y0 + 8 * step
        fd.ellipse((lx - 78, ly - 78, lx + 78, ly + 78), fill=(0, 0, 0, 0))
        fog = fog.filter(ImageFilter.GaussianBlur(radius=18))
        canvas.alpha_composite(fog)


def render_frame(frame: int) -> Image.Image:
    canvas = BG_MIST.copy()
    d = ImageDraw.Draw(canvas, "RGBA")

    if frame < 120:
        draw_go_board(canvas, WIDTH * 0.5, 425, 390, fog_alpha=0.85)
    elif frame < 260:
        # 2 x 10^170 matrix of zeros vs 10^81 universe atoms
        prog = smooth_out(frame, 125, 240, 0.0, 1.0)
        f_z = get_font("zh", 24)
        digits = "2" + "0" * 170
        n_show = int(len(digits) * prog)
        for row in range(6):
            chunk = digits[row * 30 : min(n_show, (row + 1) * 30)]
            if not chunk:
                break
            col = (108, 188, 224, 245) if row < 3 else (246, 204, 96, 245)
            d.text((195, 255 + row * 44), " ".join(chunk), font=f_z, fill=col)
        d.text((195, 535), "青色（前 81 位）：全宇宙原子总数约 10⁸¹   ·   金色：围棋局面多出的 90 位量级", font=get_font("zh", 16), fill=(195, 218, 232, 220))

    elif frame < 410:
        draw_go_board(canvas, WIDTH * 0.5, 425, 390, fog_alpha=0.92)
        draw_mist_tag(canvas, WIDTH * 0.5 + 265, 330, "当时仅能看清：3 步", "visible then: 3 moves", 1.0, compact=True)

    elif frame < 710:
        fog_out = smooth(frame, 410, 485, 0.92, 0.0)
        draw_go_board(canvas, WIDTH * 0.5, 425, 390, fog_alpha=fog_out, show_markers=True)
        if frame > 470:
            op = smooth(frame, 470, 505, 0.0, 1.0)
            draw_mist_tag(canvas, 215, 365, "当年这步 ×", "blamed move", op, compact=True)
            draw_mist_tag(canvas, WIDTH - 215, 455, "早该下这", "obvious in hindsight", op, compact=True)

    else:
        # Act 2 -> Act 3 (710..1500): Past self in fog & today's self walking back with a golden lantern!
        walk_back = smooth(frame, 880, 1180, 0.0, 1.0)
        warm = smooth(frame, 1055, 1365, 0.0, 1.0)
        # Misty horizon ground
        d.rectangle((0, 600, WIDTH, HEIGHT), fill=(8, 14, 22, 255))
        # Subtle mist band
        mist = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        md = ImageDraw.Draw(mist, "RGBA")
        md.rectangle((0, 340, WIDTH, 600), fill=(46, 68, 84, int(90 * (1 - 0.5 * warm))))
        mist = mist.filter(ImageFilter.GaussianBlur(radius=28))
        canvas.alpha_composite(mist)

        px = 420.0
        tx = smooth(frame, 880, 1180, 890.0, 540.0)

        # Warm golden lantern glow between them as today's self forgives past self
        if warm > 0.02:
            lg = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
            ld = ImageDraw.Draw(lg, "RGBA")
            lx = (px + tx) * 0.5
            ld.ellipse((lx - 210, 330, lx + 210, 670), fill=(248, 202, 88, int(115 * warm)))
            lg = lg.filter(ImageFilter.GaussianBlur(radius=42))
            canvas.alpha_composite(lg)

        rim_p = (int(142 * (1 - warm) + 252 * warm), int(192 * (1 - warm) + 218 * warm), int(218 * (1 - warm) + 124 * warm))
        draw_lonely_black_figure(canvas, px, 600, scale=0.98, rim_color=rim_p, rim_strength=0.88, halo_color=(248, 202, 92), halo_intensity=0.35 + 0.6 * warm, phase=frame * 0.07)
        draw_lonely_black_figure(canvas, tx, 600, scale=1.08, rim_color=(252, 218, 126), rim_strength=0.92, halo_color=(248, 202, 92), halo_intensity=0.55 + 0.4 * warm, phase=frame * 0.07 + 1.0)

        if frame < 1100:
            draw_mist_tag(canvas, px, 395, "当年的你", "past self in fog", 1.0, compact=True)
            draw_mist_tag(canvas, tx, 385, "今天的你", "today's self", 1.0, compact=True)

    cap = get_caption_from_schedule(frame, SCHEDULE)
    if cap is not None:
        lines, op, dy = cap
        draw_stacked_caption(canvas, lines, op, dy)

    if frame < 710:
        draw_ref_footer(canvas, "参考：围棋合法局面数约 2.08×10¹⁷⁰（Tromp 2016）· 心理学「后见之明偏差」（Fischhoff 1975）", "Tromp (2016) · Fischhoff (1975) Hindsight Bias", show_illustrative=True)
    elif frame >= 1365:
        draw_ref_footer(canvas, "资料来源：Fischhoff (1975) Hindsight Bias · 围棋组合数学", "")

    return canvas.convert("RGB")


def render_covers():
    im16 = make_nocturnal_bg(WIDTH, HEIGHT, star_count=80, seed=9.9)
    draw_go_board(im16, WIDTH * 0.5, 450, 360, fog_alpha=0.78, show_markers=True)
    draw_stacked_caption(im16, [
        ([("复盘看得见整盘棋", False)], "In hindsight you see the whole board"),
        ([("当时的你，只在", False), ("雾里", True)], "back then, you were standing in the fog"),
    ], 1.0, top_y=44.0)
    im16.convert("RGB").save(OUT_DIR / "cover.png", format="PNG", optimize=True)

    cw, ch = 1080, 1260
    im67 = make_nocturnal_bg(cw, ch, star_count=90, seed=9.9)
    d = ImageDraw.Draw(im67, "RGBA")
    draw_go_board(im67, cw * 0.5, 755, 480, fog_alpha=0.76, show_markers=True)

    f_badge = get_font("zh", 28)
    btxt = "心理认知 · 视觉科普"
    bw = d.textlength(btxt, font=f_badge) + 36
    d.rounded_rectangle((56, 56, 56 + bw, 108), radius=10, fill=(18, 36, 48, 215), outline=(120, 178, 198, 165), width=2)
    d.text((74, 66), btxt, font=f_badge, fill=(216, 238, 246, 245))

    f_top, f_big = get_font("zh", 74), get_font("zh", 108)
    l1, l2 = "别用今天的答案", "审判昨天的自己"
    d.text((cw * 0.5 - d.textlength(l1, font=f_top) * 0.5, 168), l1, font=f_top, fill=(246, 250, 252, 255), stroke_width=4, stroke_fill=(6, 12, 18, 245))
    d.text((cw * 0.5 - d.textlength(l2, font=f_big) * 0.5, 286), l2, font=f_big, fill=(255, 228, 124, 255), stroke_width=5, stroke_fill=(10, 16, 24, 245))

    f_sub = get_font("zh", 40)
    stxt = "复盘看清整盘棋 · 当时只能看见三步"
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
        short_title="别用今天答案审判昨天自己",
        douyin_title="围棋361格藏着后见之明偏差：别用今天的答案审判雾里的自己",
        desc_body=(
            "一盘围棋有 361 个落点，可能局面高达 2×10¹⁷⁰ 种，比全宇宙的原子总数还多出 90 位。\n"
            "多年后复盘，整盘棋一览无余，心理学称作「后见之明偏差」——知道了结局，就误以为自己早该知道。\n\n"
            "可当时的你站在浓雾里，只能看清眼前三步。你不是下错了棋，只是借着仅有的光，做完了能做的最好。\n\n"
            "👍 愿意和过去的自己和解，点个「推荐」\n"
            "👉 转给那个总爱反复自责的朋友\n"
            "💬 如果能对三年前站在雾里的自己说一句话，你会说什么？"
        ),
        tags=["心理学", "后见之明偏差", "自我和解", "视觉科普", "治愈"],
        pinned_comment="💬 如果能穿越回去拍拍当年那个迷茫的自己，你最想对 TA 说哪句话？",
        followup_comment="💡 今天的我们同样站在未来的雾里，所以请对此刻的自己也温柔一点。",
        collection_name="心理认知与视觉科普",
    )


if __name__ == "__main__":
    main()
