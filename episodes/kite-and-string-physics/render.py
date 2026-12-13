#!/opt/homebrew/bin/python3.13
"""
Episode: kite-and-string-physics (45.0s, 1280x720, 30fps)
Original "Nocturnal Slate & Lantern Gold" visual essay on Kite Aerodynamics:
Vector force diagram (Wind + Tension -> Angle of Attack -> Lift) ->
Snapping the string -> Losing angle of attack & tumbling ->
Solitary black figure holding a glowing golden tether in the night sky.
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

SLUG = "kite-and-string-physics"
OUT_DIR = ROOT / "out" / SLUG
DURATION = 45.0

BG_DARK = make_nocturnal_bg(WIDTH, HEIGHT, star_count=90, seed=53.8)

SCHEDULE = [
    (0, 115, [([("让风筝飞上高空的，从来不只是", False), ("风", True)], "What lifts a kite into the sky is never just the wind")]),
    (115, 255, [([("只有风的推力加上线的拉力，风筝才会倾斜出迎角", False)], "Wind push plus string tension tilts the kite into an angle of attack")]),
    (255, 405, [([("迎角把横风折成向上的升力，它才得以稳稳悬在天空", False)], "That angle deflects airflow into upward lift, holding it aloft")]),
    (405, 565, [([("如果以为线是束缚，一把剪断——", False)], "If you mistake the string for a cage and cut it—")]),
    (565, 725, [([("失去拉力，迎角瞬间归零，风筝只会失衡翻滚坠落", False)], "Without tension, lift vanishes and the kite tumbles straight down")]),
    (725, 895, [([("长大后我们也常嫌烦：父母的叮嘱、朋友的牵挂", False)], "Growing up, we often brush off parents' calls and friends' care")]),
    (895, 1060, [([("以为挣脱所有牵绊，就能飞得更高更自由", False)], "Thinking that cutting every tether would finally set us free")]),
    (1060, 1215, [([("直到逆风吹来才明白，是那根线稳住了我们的姿态", False)], "Until headwinds hit—and we realize that tether kept us steady")]),
    (1215, 1350, [
        ([("那些看起来拽着你的线", False)], "The strings that seemed to hold you back—"),
        ([("恰恰是你", False), ("飞起来的理由", True)], "are the very reason you can fly"),
    ]),
]


def draw_arrow(d: ImageDraw.ImageDraw, x0: float, y0: float, x1: float, y1: float, color: tuple, width: int = 4):
    d.line((x0, y0, x1, y1), fill=color, width=width)
    ang = math.atan2(y1 - y0, x1 - x0)
    hl = 13
    p1 = (x1 - hl * math.cos(ang - 0.45), y1 - hl * math.sin(ang - 0.45))
    p2 = (x1 - hl * math.cos(ang + 0.45), y1 - hl * math.sin(ang + 0.45))
    d.polygon([(x1, y1), p1, p2], fill=color)


def draw_kite(canvas: Image.Image, cx: float, cy: float, angle_deg: float, scale: float = 1.0, gold: float = 0.5):
    d = ImageDraw.Draw(canvas, "RGBA")
    rad = math.radians(angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def rot(px, py):
        return (cx + (px * ca - py * sa) * scale, cy + (px * sa + py * ca) * scale)

    pts = [rot(0, -64), rot(44, -10), rot(0, 74), rot(-44, -10)]
    fill_c = (int(110 + 138 * gold), int(162 + 44 * gold), int(186 - 88 * gold), 215)
    d.polygon(pts, fill=fill_c, outline=(248, 244, 232, 235), width=2)
    d.line([pts[0], pts[2]], fill=(248, 244, 232, 180), width=2)
    d.line([pts[1], pts[3]], fill=(248, 244, 232, 180), width=2)

    # Tail ribbon
    tail = []
    for k in range(10):
        tx, ty = rot(math.sin(k * 0.8 + cx * 0.03) * 10, 74 + k * 14)
        tail.append((tx, ty))
    d.line(tail, fill=(248, 214, 124, 195), width=2)


def render_frame(frame: int) -> Image.Image:
    canvas = BG_DARK.copy()
    d = ImageDraw.Draw(canvas, "RGBA")

    if frame < 405:
        # Act 1: Aerodynamics force diagram
        kx, ky = 685.0, 355.0 + math.sin(frame * 0.08) * 6.0
        # Wind lines
        for i in range(6):
            wy = 225 + i * 62
            wx = ((frame * 7 + i * 210) % (WIDTH + 220)) - 220
            d.line((wx, wy, wx + 130, wy), fill=(116, 178, 204, 95), width=2)

        # String from bottom-left to kite
        d.line((250, 625, kx, ky), fill=(248, 206, 98, 225), width=3)
        draw_kite(canvas, kx, ky, angle_deg=34.0, scale=1.1, gold=0.75)

        f_v = get_font("zh", 18)
        op_v = smooth_out(frame, 95, 145, 0.0, 1.0)
        if op_v > 0.02:
            # Wind push (right)
            draw_arrow(d, kx - 155, ky, kx - 62, ky, (116, 198, 224, int(240 * op_v)), 4)
            d.text((kx - 225, ky - 32), "风的推力 F", font=f_v, fill=(142, 212, 236, int(240 * op_v)))
            # Tension (down-left)
            draw_arrow(d, kx, ky, kx - 105, ky + 72, (248, 206, 98, int(245 * op_v)), 4)
            d.text((kx - 195, ky + 82), "线的拉力 T", font=f_v, fill=(248, 214, 126, int(245 * op_v)))
        op_l = smooth_out(frame, 235, 280, 0.0, 1.0)
        if op_l > 0.02:
            # Lift (up)
            draw_arrow(d, kx, ky, kx, ky - 118, (124, 214, 168, int(245 * op_l)), 5)
            d.text((kx + 18, ky - 112), "迎角产生升力 L", font=f_v, fill=(148, 228, 186, int(245 * op_l)))
            # Gravity (down)
            draw_arrow(d, kx, ky, kx, ky + 95, (196, 112, 102, int(215 * op_l)), 3)
            d.text((kx + 16, ky + 74), "重力 G", font=f_v, fill=(216, 136, 124, int(215 * op_l)))

    elif frame < 725:
        # Act 2A: String snaps -> kite tumbles & drops
        snap_t = clamp((frame - 455) / 230.0, 0.0, 1.0)
        if frame < 455:
            kx, ky = 685.0, 355.0
            d.line((250, 625, kx, ky), fill=(248, 206, 98, 225), width=3)
            draw_kite(canvas, kx, ky, angle_deg=34.0, scale=1.08, gold=0.7)
            # Snap flash marker
            if frame >= 425:
                d.line((455, 480, 485, 510), fill=(236, 104, 92, 245), width=4)
                d.line((485, 480, 455, 510), fill=(236, 104, 92, 245), width=4)
        else:
            kx = 685.0 + snap_t * 175.0
            ky = 355.0 + (snap_t ** 1.7) * 340.0
            ang = 34.0 + snap_t * 420.0
            # Limp falling string
            d.line((250, 625, 430, 560 + snap_t * 65), fill=(186, 164, 110, 140), width=2)
            draw_kite(canvas, kx, ky, angle_deg=ang, scale=1.0, gold=0.25)
            draw_mist_tag(canvas, 640, 290, "失角 · 升力归零", "Zero angle, zero lift", smooth_out(frame, 520, 565, 0.0, 1.0), compact=True)

    else:
        # Act 3: Night hill + solitary black figure holding a glowing golden string to a bright golden kite
        t = smooth_out(frame, 725, 1180, 0.0, 1.0)
        # Soft dark hill silhouette
        d.ellipse((-180, 555, WIDTH + 180, 960), fill=(12, 22, 32, 245), outline=(92, 134, 156, 120), width=2)

        fx, fy = 330.0, 610.0
        kx, ky = 890.0, 285.0 + math.sin(frame * 0.06) * 8.0

        # Glowing golden tether (quadratic curve)
        pts = []
        for i in range(28):
            u = i / 27.0
            qx = (1 - u) ** 2 * (fx + 14) + 2 * (1 - u) * u * 560 + u ** 2 * kx
            qy = (1 - u) ** 2 * (fy - 68) + 2 * (1 - u) * u * 510 + u ** 2 * ky
            pts.append((qx, qy))
        d.line(pts, fill=(248, 212, 112, int(190 + 60 * t)), width=3)

        # Warm glowing halo around kite
        gl = Image.new("RGBA", (220, 220), (0, 0, 0, 0))
        gd = ImageDraw.Draw(gl, "RGBA")
        gd.ellipse((40, 40, 180, 180), fill=(248, 206, 98, int(95 * t)))
        gl = gl.filter(ImageFilter.GaussianBlur(radius=20))
        canvas.alpha_composite(gl, (int(kx - 110), int(ky - 110)))

        draw_kite(canvas, kx, ky, angle_deg=30.0, scale=0.95, gold=1.0)
        draw_lonely_black_figure(
            canvas, fx, fy, scale=1.15, opacity=1.0,
            rim_color=(252, 220, 128), rim_strength=0.95,
            halo_color=(248, 204, 96), halo_intensity=0.4 + 0.55 * t,
            phase=frame * 0.06,
        )

        if 760 <= frame < 1180:
            mop = min(smooth_out(frame, 760, 805, 0.0, 1.0), smooth(frame, 1135, 1180, 1.0, 0.0))
            draw_mist_tag(canvas, 590, 485, "家人的叮嘱 · 朋友的牵挂", "Love that steadies your flight", mop, compact=True)

    cap = get_caption_from_schedule(frame, SCHEDULE)
    if cap is not None:
        lines, op, dy = cap
        draw_stacked_caption(canvas, lines, op, dy)

    if frame < 565:
        draw_ref_footer(canvas, "物理原理：NASA Glenn Research Center 风筝空气动力学受力模型", "Aerodynamic lift requires tension to maintain angle of attack", show_illustrative=True)
    elif frame >= 1215:
        draw_ref_footer(canvas, "参考：风筝空气动力学迎角与升力平衡原理", "")

    return canvas.convert("RGB")


def render_covers():
    im16 = make_nocturnal_bg(WIDTH, HEIGHT, star_count=90, seed=53.8)
    d = ImageDraw.Draw(im16, "RGBA")
    d.ellipse((-180, 565, WIDTH + 180, 960), fill=(12, 22, 32, 245))
    d.line((345, 540, 885, 300), fill=(248, 212, 112, 235), width=3)
    draw_kite(im16, 885, 300, angle_deg=32.0, scale=1.05, gold=1.0)
    draw_lonely_black_figure(im16, 330, 610, scale=1.15, rim_color=(252, 218, 126), rim_strength=0.95, halo_intensity=0.9)
    draw_stacked_caption(im16, [
        ([("那些拽着你的线", False)], "The strings that seem to hold you"),
        ([("是你", False), ("飞起来的理由", True)], "are the reason you can fly"),
    ], 1.0, top_y=44.0)
    im16.convert("RGB").save(OUT_DIR / "cover.png", format="PNG", optimize=True)

    cw, ch = 1080, 1260
    im67 = make_nocturnal_bg(cw, ch, star_count=95, seed=53.8)
    d = ImageDraw.Draw(im67, "RGBA")
    d.line((320, 920, 740, 615), fill=(248, 212, 112, 240), width=4)
    draw_kite(im67, 740, 615, angle_deg=32.0, scale=1.35, gold=1.0)
    draw_lonely_black_figure(im67, 305, 995, scale=1.35, rim_color=(252, 218, 126), rim_strength=0.95, halo_intensity=0.92)

    f_badge = get_font("zh", 28)
    btxt = "物理治愈 · 视觉科普"
    bw = d.textlength(btxt, font=f_badge) + 36
    d.rounded_rectangle((56, 56, 56 + bw, 108), radius=10, fill=(18, 36, 48, 215), outline=(120, 178, 198, 165), width=2)
    d.text((74, 66), btxt, font=f_badge, fill=(216, 238, 246, 245))

    f_top, f_big = get_font("zh", 74), get_font("zh", 104)
    l1, l2 = "让风筝飞起来的", "从来不只是风"
    d.text((cw * 0.5 - d.textlength(l1, font=f_top) * 0.5, 168), l1, font=f_top, fill=(246, 250, 252, 255), stroke_width=4, stroke_fill=(6, 12, 18, 245))
    d.text((cw * 0.5 - d.textlength(l2, font=f_big) * 0.5, 286), l2, font=f_big, fill=(255, 228, 124, 255), stroke_width=5, stroke_fill=(10, 16, 24, 245))

    f_sub = get_font("zh", 40)
    stxt = "拽着你的线 · 恰恰是你飞起来的理由"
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
        short_title="让风筝飞起来的不只是风",
        douyin_title="空气动力学告诉你：断线的风筝飞不高只会坠落，那些牵挂是你飞起来的理由",
        desc_body=(
            "让风筝飞上高空的，从来不只是风。\n"
            "空气动力学里，只有风的推力加上线的拉力，风筝才能倾斜出迎角、把横风折成向上的升力；一旦剪断那根线，迎角归零，它只会失衡坠落。\n\n"
            "长大后我们也常嫌烦：父母的叮嘱、朋友的牵挂，总以为挣脱一切就能更自由。\n"
            "直到逆风吹来才明白：那些看起来拽着你的线，恰恰是你飞起来的理由。\n\n"
            "👍 想起心里那根牵着你的线，点个「推荐」\n"
            "👉 转给那个一直在地面拉着线等你的人\n"
            "💬 谁是你人生里最稳的那根「风筝线」？"
        ),
        tags=["物理科普", "亲情治愈", "风筝", "视觉科普", "人生感悟"],
        pinned_comment="💬 谁是那个一直在地面拉着线、稳住你姿态的人？",
        followup_comment="💡 自由从来不是断线漂泊，而是逆风而上时，背后有人替你稳住迎角。",
        collection_name="科学浪漫与视觉科普",
    )


if __name__ == "__main__":
    main()
