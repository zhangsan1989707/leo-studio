#!/opt/homebrew/bin/python3.13
"""
Episode: finger-trap-white-bear (50.0s, 1280x720, 30fps)
Original "Nocturnal Slate & Lantern Gold" visual essay on Chinese Finger Trap + Wegner (1987) White Bear Effect:
Braided helical trap tightening under outward pull -> Wegner's ironic monitoring radar ->
Midnight insomnia loop around solitary black figure -> Pushing inward to release.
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

SLUG = "finger-trap-white-bear"
OUT_DIR = ROOT / "out" / SLUG
DURATION = 50.0

BG_DARK = make_nocturnal_bg(WIDTH, HEIGHT, star_count=75, seed=29.1)

SCHEDULE = [
    (0, 125, [([("手指伸进竹编", False), ("指套陷阱", True), ("，越用力往外拽越咬死", False)], "Pull harder on a finger trap, and the weave locks tighter")]),
    (125, 265, [([("因为螺旋编织一旦拉长，管径就会被物理收窄", False)], "Stretching the helix narrows its radius by pure geometry")]),
    (265, 415, [([("大脑也有一模一样的陷阱：心理学称作", False), ("白熊效应", True)], "The mind has the same trap: Wegner's White Bear Effect")]),
    (415, 570, [([("1987 年哈佛实验：越命令自己「别想白熊」，想得越频", False)], "Harvard 1987: the harder you ban a white bear, the more it returns")]),
    (570, 730, [([("因为大脑会派出一枚「哨兵」，每秒巡逻检查你有没有想", False)], "Your brain posts an ironic monitor—checking every second")]),
    (730, 895, [([("失眠时命令自己快睡着、难过时逼自己别再想 TA", False)], "Ordering yourself to sleep, forcing yourself to forget")]),
    (895, 1060, [([("每一次用力推开，其实都在给它加固一圈", False)], "Every forceful push only tightens the knot one more turn")]),
    (1060, 1225, [([("解开指套的唯一办法，不是猛拽，而是", False), ("轻轻往里推", True)], "The only release isn't pulling—it's pushing gently inward")]),
    (1225, 1365, [([("允许念头来，也允许它待一会儿再走", False)], "Let the thought arrive, linger a moment, and leave on its own")]),
    (1365, 1500, [
        ([("越对抗，越咬死", False)], "The harder you fight it, the tighter it grips—"),
        ([("松开一点，", False), ("放过它也放过自己", True)], "loosen your grip, and let yourself breathe"),
    ]),
]


def draw_finger_trap(canvas: Image.Image, cx: float, cy: float, stretch: float, warm: float = 0.0, show_label: bool = True):
    """stretch in [-0.6 (pushed in/loose), +1.0 (pulled hard/tight)]."""
    d = ImageDraw.Draw(canvas, "RGBA")
    half_len = 185.0 + 75.0 * stretch
    half_rad = 68.0 - 28.0 * stretch
    x0, x1 = cx - half_len, cx + half_len

    # Two fingers entering from left & right
    f_col = (188, 206, 218, 210)
    f_gap = max(0.0, -stretch) * 45.0
    d.rounded_rectangle((x0 - 150 - f_gap, cy - 30, x0 + 55 - f_gap, cy + 30), radius=26, fill=f_col, outline=(120, 150, 168, 220), width=2)
    d.rounded_rectangle((x1 - 55 + f_gap, cy - 30, x1 + 150 + f_gap, cy + 30), radius=26, fill=f_col, outline=(120, 150, 168, 220), width=2)

    # Tube backdrop
    d.rounded_rectangle((x0, cy - half_rad, x1, cy + half_rad), radius=14, fill=(14, 24, 34, 220))

    # Crossed helical weave lines
    n_strands = 12
    col_a = (242, 198, 92, 235) if warm > 0.5 else (178, 138, 84, 235)
    col_b = (124, 186, 208, 220) if warm > 0.5 else (204, 108, 94, 225)
    step = (x1 - x0) / n_strands
    for i in range(n_strands):
        sx = x0 + i * step
        d.line((sx, cy - half_rad + 4, sx + step * 1.4, cy + half_rad - 4), fill=col_a, width=4)
        d.line((sx + step * 1.4, cy - half_rad + 4, sx, cy + half_rad - 4), fill=col_b, width=4)

    d.rounded_rectangle((x0, cy - half_rad, x1, cy + half_rad), radius=14, outline=(228, 204, 146, 180), width=2)

    # Force arrows
    f_lbl = get_font("zh", 20)
    if stretch > 0.15:
        ac = (224, 104, 92, 235)
        d.line((x0 - 165, cy, x0 - 235, cy), fill=ac, width=5)
        d.polygon([(x0 - 245, cy), (x0 - 225, cy - 11), (x0 - 225, cy + 11)], fill=ac)
        d.line((x1 + 165, cy, x1 + 235, cy), fill=ac, width=5)
        d.polygon([(x1 + 245, cy), (x1 + 225, cy - 11), (x1 + 225, cy + 11)], fill=ac)
        if show_label:
            txt = "越用力外拉 · 管径越收紧"
            d.text((cx - d.textlength(txt, font=f_lbl) * 0.5, cy + half_rad + 32), txt, font=f_lbl, fill=(236, 142, 128, 235))
    elif stretch < -0.15:
        ac = (248, 206, 98, 240)
        d.line((x0 - 235, cy, x0 - 165, cy), fill=ac, width=5)
        d.polygon([(x0 - 155, cy), (x0 - 175, cy - 11), (x0 - 175, cy + 11)], fill=ac)
        d.line((x1 + 235, cy, x1 + 165, cy), fill=ac, width=5)
        d.polygon([(x1 + 155, cy), (x1 + 175, cy - 11), (x1 + 175, cy + 11)], fill=ac)
        if show_label:
            txt = "轻轻往里一推 · 编织自然松开"
            d.text((cx - d.textlength(txt, font=f_lbl) * 0.5, cy + half_rad + 32), txt, font=f_lbl, fill=(248, 214, 126, 245))


def draw_radar_sentry(canvas: Image.Image, cx: float, cy: float, frame: int, op: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    for r in (65, 125, 185):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(98, 152, 174, int(120 * op)), width=2)
    ang = (frame * 0.08) % math.tau
    sx = cx + math.cos(ang) * 185
    sy = cy + math.sin(ang) * 185
    d.line((cx, cy, sx, sy), fill=(224, 108, 96, int(230 * op)), width=3)
    # Center "白熊" target blinking every sweep
    pulse = 0.55 + 0.45 * math.sin(frame * 0.25)
    d.ellipse((cx - 38, cy - 38, cx + 38, cy + 38), fill=(216, 94, 84, int(165 * pulse * op)), outline=(248, 210, 126, int(225 * op)), width=2)
    f_c = get_font("zh", 24)
    lbl = "白熊"
    d.text((cx - d.textlength(lbl, font=f_c) * 0.5, cy - 14), lbl, font=f_c, fill=(252, 248, 244, int(250 * op)))
    # Orbiting sentry ping
    draw_mist_tag(canvas, cx + 275, cy - 75, "反讽监控哨兵", "Ironic Process Monitor", op, compact=True)
    draw_mist_tag(canvas, cx - 285, cy + 68, "越禁止越提醒", "Suppression = Rebound", op, compact=True)


def render_frame(frame: int) -> Image.Image:
    canvas = BG_DARK.copy()
    d = ImageDraw.Draw(canvas, "RGBA")

    if frame < 265:
        stretch = smooth(frame, 20, 220, 0.0, 0.95)
        draw_finger_trap(canvas, WIDTH * 0.5, 425, stretch, warm=0.0)

    elif frame < 730:
        op = smooth_out(frame, 265, 305, 0.0, 1.0)
        draw_radar_sentry(canvas, WIDTH * 0.5, 435, frame, op)

    elif frame < 1060:
        # Solitary figure surrounded by tightening thought rings
        op = smooth_out(frame, 730, 770, 0.0, 1.0)
        cx, cy = WIDTH * 0.5, 455
        tight = smooth(frame, 760, 1020, 1.0, 0.68)
        for i, rr in enumerate((215, 165, 118)):
            r_now = rr * tight
            d.ellipse((cx - r_now, cy - r_now * 0.8, cx + r_now, cy + r_now * 0.8), outline=(212, 102, 92, int((110 + i * 40) * op)), width=2)
        draw_lonely_black_figure(canvas, cx, 610, scale=1.12, opacity=op, rim_color=(152, 192, 212), rim_strength=0.82, halo_intensity=0.25, phase=frame * 0.08)
        draw_mist_tag(canvas, cx - 280, 355, "快点睡着", "Fall asleep now", op, compact=True)
        draw_mist_tag(canvas, cx + 280, 355, "别再想 TA", "Stop thinking", op, compact=True)
        draw_mist_tag(canvas, cx + 260, 505, "别焦虑了", "Don't panic", op, compact=True)

    elif frame < 1225:
        stretch = smooth(frame, 1065, 1190, 0.75, -0.58)
        draw_finger_trap(canvas, WIDTH * 0.5, 425, stretch, warm=1.0)

    else:
        # Act 3: Rings dissolve outward into warm stardust; solitary figure glows warmly
        t = smooth_out(frame, 1225, 1410, 0.0, 1.0)
        cx, cy = WIDTH * 0.5, 455
        for i in range(18):
            ang = (i / 18.0) * math.tau + t * 0.6
            rad = 90 + 230 * t + (i % 3) * 28
            px = cx + math.cos(ang) * rad
            py = cy + math.sin(ang) * rad * 0.65
            pr = max(2, int(5 * (1.0 - t * 0.4)))
            d.ellipse((px - pr, py - pr, px + pr, py + pr), fill=(248, 208, 106, int(195 * (1.0 - t * 0.35))))
        draw_lonely_black_figure(
            canvas, cx, 615, scale=1.18, opacity=1.0,
            rim_color=(252, 220, 128), rim_strength=0.96,
            halo_color=(248, 204, 96), halo_intensity=0.45 + 0.55 * t,
            phase=frame * 0.06,
        )

    cap = get_caption_from_schedule(frame, SCHEDULE)
    if cap is not None:
        lines, op, dy = cap
        draw_stacked_caption(canvas, lines, op, dy)

    if frame < 730:
        draw_ref_footer(canvas, "心理学来源：Daniel Wegner (1987) 白熊实验与反讽过程理论（Ironic Process Theory）", "Journal of Personality and Social Psychology, 53(1)", show_illustrative=True)
    elif frame >= 1365:
        draw_ref_footer(canvas, "参考：Wegner (1987) 反讽过程理论 · 接纳承诺心理机制", "")

    return canvas.convert("RGB")


def render_covers():
    im16 = make_nocturnal_bg(WIDTH, HEIGHT, star_count=80, seed=29.1)
    draw_finger_trap(im16, WIDTH * 0.5, 455, 0.72, warm=0.0)
    draw_stacked_caption(im16, [
        ([("越逼自己别想", False)], "The harder you ban a thought"),
        ([("大脑", False), ("越咬得死", True)], "the tighter it grips you"),
    ], 1.0, top_y=44.0)
    im16.convert("RGB").save(OUT_DIR / "cover.png", format="PNG", optimize=True)

    cw, ch = 1080, 1260
    im67 = make_nocturnal_bg(cw, ch, star_count=90, seed=29.1)
    d = ImageDraw.Draw(im67, "RGBA")
    draw_finger_trap(im67, cw * 0.5, 645, 0.78, warm=0.0, show_label=False)
    draw_lonely_black_figure(im67, cw * 0.5, 985, scale=1.24, rim_color=(252, 218, 126), rim_strength=0.92, halo_intensity=0.86)

    f_badge = get_font("zh", 28)
    btxt = "心理力学 · 视觉科普"
    bw = d.textlength(btxt, font=f_badge) + 36
    d.rounded_rectangle((56, 56, 56 + bw, 108), radius=10, fill=(18, 36, 48, 215), outline=(120, 178, 198, 165), width=2)
    d.text((74, 66), btxt, font=f_badge, fill=(216, 238, 246, 245))

    f_top, f_big = get_font("zh", 74), get_font("zh", 104)
    l1, l2 = "为什么越逼自己", "反而越放不下"
    d.text((cw * 0.5 - d.textlength(l1, font=f_top) * 0.5, 168), l1, font=f_top, fill=(246, 250, 252, 255), stroke_width=4, stroke_fill=(6, 12, 18, 245))
    d.text((cw * 0.5 - d.textlength(l2, font=f_big) * 0.5, 286), l2, font=f_big, fill=(255, 228, 124, 255), stroke_width=5, stroke_fill=(10, 16, 24, 245))

    f_sub = get_font("zh", 40)
    stxt = "指套陷阱 × 白熊效应 · 往里推才能松开"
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
        short_title="越逼自己别想反而越难忘",
        douyin_title="指套陷阱×白熊效应：越命令自己别想它，大脑哨兵越每秒提醒你",
        desc_body=(
            "手指伸进竹编「指套陷阱」，越用力往外拽，螺旋编织收得越紧；想要解开，反而得轻轻往里推一推。\n"
            "1987 年哈佛「白熊实验」发现了同样的心理机制：越命令自己「别想白熊」，大脑越会派出哨兵每秒巡逻检查，结果想得更频繁。\n\n"
            "失眠时逼自己快睡着、难过时逼自己别再想一个人——越对抗，越咬死。\n"
            "允许念头来，也允许它待一会儿再走。松开一点，放过它，也放过自己。\n\n"
            "👍 今晚不想再和自己较劲了，点个「推荐」\n"
            "👉 转给那个最近失眠或陷入内耗的朋友\n"
            "💬 你越想忘掉、反而越清晰的一件事是什么？"
        ),
        tags=["心理学", "白熊效应", "反内耗", "视觉科普", "治愈"],
        pinned_comment="💬 你有没有试过失眠时越逼自己快睡着、反而越清醒的夜晚？",
        followup_comment="💡 很多念头不是被你赶走的，而是你不再盯着它之后，它自己慢慢走远的。",
        collection_name="心理认知与视觉科普",
    )


if __name__ == "__main__":
    main()
