#!/opt/homebrew/bin/python3.13
"""
v3 10x Native 3:4 Cinema Visual Essay:
《后来我才懂，父母从来不说「我想你」》(parents-never-say-miss-you)
Format: 1080x1440 (3:4), 30fps, ~49s, Calm Documentary Voice + CC-BY 4.0 Touching Strings BGM
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path("/Users/USER/project/leo-studio")
sys.path.insert(0, str(ROOT / "episodes"))

from _cinematic_essay_v3 import (  # noqa: E402
    AMBER,
    CORAL,
    CREAM,
    GOLD,
    H,
    SILVER,
    TEAL,
    W,
    WHITE,
    BeatSpec,
    TimedBeat,
    clamp,
    draw_bloom,
    ease_io,
    ease_out,
    font,
    lerp,
    lerp_rgb,
    render_v3_episode,
)

SLUG = "parents-never-say-miss-you"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG
BGM_PATH = ROOT / "public" / "bgm" / "emo_touching_circle.mp3"

_RNG = np.random.default_rng(2026121501)
STARS = [
    (
        float(_RNG.uniform(28, W - 28)),
        float(_RNG.uniform(48, 1080)),
        float(_RNG.uniform(1.0, 2.3)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.35, 1.0)),
    )
    for _ in range(72)
]
STEAM = [
    (
        float(_RNG.uniform(-1.0, 1.0)),
        float(_RNG.uniform(0.0, 1.0)),
        float(_RNG.uniform(14.0, 28.0)),
        float(_RNG.uniform(0.35, 0.75)),
    )
    for _ in range(20)
]
MOTES = [
    (
        float(_RNG.uniform(110, W - 110)),
        float(_RNG.uniform(460, 1020)),
        float(_RNG.uniform(22.0, 56.0)),
        float(_RNG.uniform(1.8, 4.2)),
        float(_RNG.uniform(0.0, 6.28)),
    )
    for _ in range(46)
]


def _draw_house(
    canvas: Image.Image,
    d: ImageDraw.ImageDraw,
    cx: float,
    base_y: float,
    scale: float,
    t: float,
    warm_mix: float,
    alpha: int,
) -> tuple[float, float]:
    s = scale
    wall_col = lerp_rgb((16, 22, 34), (36, 24, 18), warm_mix)
    rim_col = lerp_rgb((118, 140, 172), GOLD, 0.5 + 0.5 * warm_mix)

    # Warm porch aura
    draw_bloom(canvas, cx, base_y - 38 * s, int(155 * s), AMBER, int(alpha * (0.45 + 0.25 * warm_mix)))
    draw_bloom(canvas, cx, base_y - 32 * s, int(75 * s), GOLD, int(alpha * 0.62))
    d = ImageDraw.Draw(canvas, "RGBA")

    # Chimney + gentle rising translucent dinner smoke (composited on transparent overlay!)
    ch_x = cx + 48 * s
    ch_top = base_y - 122 * s
    d.rectangle((ch_x - 10 * s, ch_top, ch_x + 10 * s, base_y - 72 * s), fill=(*wall_col, alpha), outline=(*rim_col, int(alpha * 0.65)), width=2)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov, "RGBA")
    for ox, phase, rad, op in STEAM:
        prog = (t * 0.19 + phase) % 1.0
        sx = ch_x + ox * 14 * s + math.sin(t * 1.2 + phase * 6.28) * 18 * s * prog + prog * 28 * s
        sy = ch_top - 10 * s - prog * 195 * s
        sr = rad * s * (0.6 + 1.45 * prog)
        sa = int(alpha * op * 0.16 * math.sin(prog * math.pi))
        if sa > 2:
            od.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(224, 214, 198, sa))

    # Doorway light spilling onto ground (silky translucent golden beam)
    cone = [(cx - 14 * s, base_y - 48 * s), (cx + 14 * s, base_y - 48 * s), (cx + 72 * s, base_y + 36 * s), (cx - 72 * s, base_y + 36 * s)]
    od.polygon(cone, fill=(246, 200, 110, int(alpha * 0.22)))
    canvas.alpha_composite(ov)
    d = ImageDraw.Draw(canvas, "RGBA")

    # Main cottage wall & pitched roof
    d.rectangle((cx - 86 * s, base_y - 78 * s, cx + 86 * s, base_y), fill=(*wall_col, alpha), outline=(*rim_col, int(alpha * 0.72)), width=2)
    roof = [(cx - 108 * s, base_y - 74 * s), (cx, base_y - 134 * s), (cx + 108 * s, base_y - 74 * s)]
    d.polygon(roof, fill=(*lerp_rgb((12, 16, 28), (28, 18, 14), warm_mix), alpha), outline=(*rim_col, int(alpha * 0.85)))

    # Glowing warm windows (left & right) + doorway
    win_col = (255, 226, 154, alpha)
    for wx in (cx - 48 * s, cx + 48 * s):
        d.rounded_rectangle((wx - 16 * s, base_y - 58 * s, wx + 16 * s, base_y - 30 * s), radius=max(2, int(4 * s)), fill=win_col)
        d.line((wx, base_y - 58 * s, wx, base_y - 30 * s), fill=(*wall_col, alpha), width=2)
        d.line((wx - 16 * s, base_y - 44 * s, wx + 16 * s, base_y - 44 * s), fill=(*wall_col, alpha), width=2)

    d.rounded_rectangle((cx - 14 * s, base_y - 50 * s, cx + 14 * s, base_y), radius=max(2, int(4 * s)), fill=(255, 232, 168, alpha))
    return (cx, base_y - 44 * s)


def _draw_two_figures(d: ImageDraw.ImageDraw, cx: float, base_y: float, scale: float, alpha: int) -> None:
    if alpha <= 4:
        return
    s = scale
    col = (18, 22, 34, alpha)
    rim = (*GOLD, int(alpha * 0.82))
    # Taller father (left) & slightly shorter mother (right)
    for dx, h_mul in ((-14 * s, 1.0), (14 * s, 0.90)):
        fx = cx + dx
        bh = 52 * s * h_mul
        hr = 9.5 * s * h_mul
        d.ellipse((fx - hr, base_y - bh - hr * 1.9, fx + hr, base_y - bh + hr * 0.1), fill=col, outline=rim, width=2)
        d.rounded_rectangle((fx - 11 * s * h_mul, base_y - bh, fx + 11 * s * h_mul, base_y), radius=max(2, int(6 * s)), fill=col, outline=rim, width=2)


def render_stage(
    canvas: Image.Image,
    d: ImageDraw.ImageDraw,
    t: float,
    duration: float,
    warm_mix: float,
    timed: list[TimedBeat],
) -> None:
    t_b2 = timed[1].t0
    t_b3 = timed[2].t0  # Rearview mirror departure
    t_b4 = timed[3].t0  # Distance growing, figures stay at gate
    t_b5 = timed[4].t0  # Early sunrise pivot: Midnight phone glow 「到了吗」
    t_b6 = timed[5].t0  # Golden dawn bridge connecting two lights

    # Atmospheric starfield
    star_vis = 1.0 - warm_mix * 0.55
    for sx, sy, sr, ph, br in STARS:
        tw = 0.55 + 0.45 * math.sin(t * 1.9 + ph)
        a = int(175 * br * tw * star_vis)
        if a > 8:
            col = GOLD if (warm_mix > 0.35 or ph > 4.6) else WHITE
            d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*col, a))

    # -----------------------------------------------------------------------
    # PHASE 1 (Beats 1-2): Twilight Mountain Ridge + Warm Porch Light + Floating Unspoken Phrases
    # -----------------------------------------------------------------------
    if t < t_b3:
        fade_out = clamp((t_b3 - t) / 0.45)
        a1 = int(250 * fade_out)
        hy = 885.0

        # Layered twilight mountain silhouettes
        m1 = [(0, hy), (180, hy - 140), (410, hy - 55), (690, hy - 165), (930, hy - 80), (W, hy - 115), (W, H), (0, H)]
        d.polygon(m1, fill=(10, 17, 30, int(a1 * 0.85)))
        m2 = [(0, hy + 18), (240, hy - 48), (540, hy - 10), (830, hy - 64), (W, hy + 8), (W, H), (0, H)]
        d.polygon(m2, fill=(7, 12, 22, a1))

        # Ground horizon line & glowing home
        d.line((90, hy + 20, W - 90, hy + 20), fill=(*GOLD, int(a1 * 0.35)), width=2)
        _draw_house(canvas, d, W * 0.5, hy + 18, scale=1.35, t=t, warm_mix=0.22, alpha=a1)
        d = ImageDraw.Draw(canvas, "RGBA")

        # Gentle floating spoken-vs-unspoken warm pills (Beat 2)
        if t >= t_b2 - 0.15:
            p2 = ease_out(clamp((t - (t_b2 - 0.15)) / 0.55))
            a2 = int(a1 * p2)
            pills = [
                ("「随便做了点」", 260, 560),
                ("「多带两箱菜」", 820, 590),
                ("「路上慢点开」", 270, 995),
                ("「家里都挺好」", 815, 995),
            ]
            fp = font("zh", 30)
            for idx, (ptxt, px, py) in enumerate(pills):
                dy = math.sin(t * 2.0 + idx * 1.5) * 6.0
                tw = d.textlength(ptxt, font=fp)
                d.rounded_rectangle(
                    (px - tw * 0.5 - 22, py + dy - 10, px + tw * 0.5 + 22, py + dy + 42),
                    radius=24,
                    fill=(14, 20, 34, int(a2 * 0.96)),
                    outline=(*GOLD, int(a2 * 0.80)),
                    width=2,
                )
                d.text((px - tw * 0.5, py + dy), ptxt, font=fp, fill=(*CREAM, a2))
        return

    # -----------------------------------------------------------------------
    # PHASE 2 (Beats 3-4): Car Rearview Mirror + Receding Red Taillights + Parents at Gate
    # -----------------------------------------------------------------------
    if t < t_b5:
        p = clamp((t - t_b3) / max(t_b5 - t_b3, 0.1))
        a_in = int(250 * min(ease_out(clamp((t - t_b3) / 0.40)), clamp((t_b5 - t) / 0.40)))

        # Perspective night road & receding red taillight streaks behind mirror
        for side in (-1, 1):
            pts = [
                (W * 0.5 + side * 42, 760),
                (W * 0.5 + side * 210, 940),
                (W * 0.5 + side * 440, 1140),
            ]
            d.line(pts, fill=(*CORAL, int(a_in * 0.52)), width=6)
            d.line([(x, y + 4) for x, y in pts], fill=(255, 160, 140, int(a_in * 0.25)), width=14)

        # Sleek rounded rearview mirror frame centered at y=680
        mx0, my0, mx1, my1 = 135, 505, W - 135, 855
        draw_bloom(canvas, W * 0.5, 680, 290, GOLD, int(a_in * 0.26))
        d = ImageDraw.Draw(canvas, "RGBA")
        # Mirror mount stem
        d.rectangle((W * 0.5 - 16, 445, W * 0.5 + 16, my0 + 4), fill=(22, 30, 44, a_in))
        d.rounded_rectangle(
            (mx0, my0, mx1, my1),
            radius=58,
            fill=(10, 16, 28, int(a_in * 0.96)),
            outline=(118, 138, 168, a_in),
            width=5,
        )
        # Inner glass bevel
        d.rounded_rectangle(
            (mx0 + 12, my0 + 12, mx1 - 12, my1 - 12),
            radius=48,
            fill=(9, 14, 24, a_in),
            outline=(*GOLD, int(a_in * 0.45)),
            width=2,
        )

        # Inside mirror: shrinking porch light + two tiny figures still standing at gate!
        shrink = lerp(1.0, 0.42, ease_io(p))
        m_base = lerp(792, 735, ease_io(p))
        d.line((mx0 + 46, m_base + 4, mx1 - 46, m_base + 4), fill=(*GOLD, int(a_in * 0.35)), width=2)
        draw_bloom(canvas, W * 0.5, m_base - 48 * shrink, int(135 * shrink + 25), GOLD, int(a_in * 0.72))
        d = ImageDraw.Draw(canvas, "RGBA")
        _draw_two_figures(d, W * 0.5, m_base, scale=1.28 * shrink, alpha=a_in)

        # Subtle mirror diagonal glass sheen (composited on transparent overlay)
        ov_m = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od_m = ImageDraw.Draw(ov_m, "RGBA")
        od_m.line((mx0 + 70, my0 + 26, mx0 + 170, my1 - 26), fill=(255, 255, 255, int(a_in * 0.08)), width=26)
        od_m.line((mx0 + 125, my0 + 26, mx0 + 225, my1 - 26), fill=(255, 255, 255, int(a_in * 0.04)), width=12)
        canvas.alpha_composite(ov_m)
        d = ImageDraw.Draw(canvas, "RGBA")

        # Distance readout pill below mirror (shows distance growing while they never move)
        dist_m = int(lerp(40, 850, ease_io(p)))
        dist_txt = f"离家 {dist_m} 米 · 门口那两道身影还在原处" if t >= t_b4 - 0.2 else f"车子拐出院门 · 后视镜里的光"
        fd = font("zh", 28)
        dw = d.textlength(dist_txt, font=fd)
        d.rounded_rectangle(
            ((W - dw) * 0.5 - 28, 938, (W + dw) * 0.5 + 28, 996),
            radius=28,
            fill=(16, 22, 34, int(a_in * 0.96)),
            outline=(*GOLD, int(a_in * 0.85)),
            width=2,
        )
        d.text(((W - dw) * 0.5, 951), dist_txt, font=fd, fill=(*GOLD, a_in))
        return

    # -----------------------------------------------------------------------
    # PHASE 3 (Beat 5): EARLY GOLDEN SUNRISE PIVOT — Midnight Phone Glow「到了吗」+ Ripples
    # -----------------------------------------------------------------------
    if t < t_b6:
        p5 = clamp((t - t_b5) / max(t_b6 - t_b5, 0.1))
        a5 = int(252 * min(ease_out(clamp((t - t_b5) / 0.35)), clamp((t_b6 - t) / 0.40)))
        cx, cy = W * 0.5, 720.0

        # Expanding golden ripples radiating from the message
        for k in range(4):
            rp = (p5 * 1.4 + k * 0.25) % 1.0
            rad = lerp(75, 430, rp)
            ra = int(a5 * (1.0 - rp) * 0.65)
            if ra > 4:
                d.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), outline=(*GOLD, ra), width=3)

        draw_bloom(canvas, cx, cy, 240, GOLD, int(a5 * 0.52))
        d = ImageDraw.Draw(canvas, "RGBA")

        # Minimalist dark glass smartphone silhouette
        pw, ph = 310, 520
        d.rounded_rectangle(
            (cx - pw * 0.5, cy - ph * 0.5, cx + pw * 0.5, cy + ph * 0.5),
            radius=44,
            fill=(14, 18, 28, int(a5 * 0.96)),
            outline=(*GOLD, int(a5 * 0.78)),
            width=3,
        )
        # Lock screen time
        ft = font("zh", 56)
        ttxt = "23:42"
        d.text((cx - d.textlength(ttxt, font=ft) * 0.5, cy - 190), ttxt, font=ft, fill=(*CREAM, int(a5 * 0.90)))
        fsub = font("zh", 22)
        stxt = "12 月 · 深夜"
        d.text((cx - d.textlength(stxt, font=fsub) * 0.5, cy - 118), stxt, font=fsub, fill=(*SILVER, int(a5 * 0.75)))

        # Glowing incoming message notification card
        pop = ease_out(clamp((p5 - 0.08) / 0.28))
        if pop > 0.02:
            card_y = cy - 18 + (1.0 - pop) * 26
            ca = int(a5 * pop)
            d.rounded_rectangle(
                (cx - 245, card_y - 54, cx + 245, card_y + 92),
                radius=26,
                fill=(24, 20, 16, int(ca * 0.98)),
                outline=(*GOLD, ca),
                width=3,
            )
            fm1 = font("zh", 24)
            d.text((cx - 210, card_y - 34), "妈妈  ·  刚刚", font=fm1, fill=(*GOLD, ca))
            fm2 = font("zh", 48)
            msg = "「到了吗」"
            d.text((cx - d.textlength(msg, font=fm2) * 0.5, card_y + 10), msg, font=fm2, fill=(*WHITE, ca))

        # Translation whisper below phone
        if p5 > 0.35:
            ta = int(a5 * ease_out(clamp((p5 - 0.35) / 0.25)))
            tr = "翻译过来，其实是：我想你了"
            ftr = font("zh", 30)
            d.text((cx - d.textlength(tr, font=ftr) * 0.5, cy + 292), tr, font=ftr, fill=(*GOLD, ta))
        return

    # -----------------------------------------------------------------------
    # PHASE 4 (Beats 6-7): Golden Sunrise Bridge Connecting Old Home & Distant City
    # -----------------------------------------------------------------------
    p6 = clamp((t - t_b6) / max(duration - t_b6, 0.1))
    a6 = int(252 * ease_out(clamp((t - t_b6) / 0.55)))
    hy = 910.0

    # Rising golden sun glow on horizon
    draw_bloom(canvas, W * 0.5, hy - 25, 360, AMBER, int(a6 * 0.45 * warm_mix))
    draw_bloom(canvas, W * 0.5, hy - 15, 190, GOLD, int(a6 * 0.55 * warm_mix))
    d = ImageDraw.Draw(canvas, "RGBA")

    # Horizon reflection ripples
    d.line((70, hy, W - 70, hy), fill=(*GOLD, int(a6 * 0.60)), width=2)
    for k in range(6):
        ry = hy + 24 + k * 24
        rw = lerp(420, 130, k / 5.0)
        sh = math.sin(t * 1.5 + k) * 14
        d.line((W * 0.5 - rw * 0.5 + sh, ry, W * 0.5 + rw * 0.5 + sh, ry), fill=(*GOLD, int(a6 * (0.42 - k * 0.05))), width=2)

    # Left: Warm Old Home | Right: Traveler's Distant Window
    p_left = (230.0, hy - 32.0)
    p_right = (W - 230.0, hy - 32.0)
    _draw_house(canvas, d, p_left[0], hy, scale=0.82, t=t, warm_mix=warm_mix, alpha=a6)
    d = ImageDraw.Draw(canvas, "RGBA")

    # Right minimalist city tower silhouette with single warm lit window
    rx = p_right[0]
    d.rectangle((rx - 36, hy - 145, rx + 36, hy), fill=(26, 20, 18, a6), outline=(*GOLD, int(a6 * 0.65)), width=2)
    draw_bloom(canvas, rx, hy - 98, 52, GOLD, int(a6 * 0.68))
    d = ImageDraw.Draw(canvas, "RGBA")
    d.rounded_rectangle((rx - 14, hy - 112, rx + 14, hy - 84), radius=4, fill=(255, 232, 168, a6))

    # Glowing golden light arc connecting both hearts across distance
    arc_pts = []
    for i in range(41):
        u = i / 40.0
        ax = lerp(p_left[0], p_right[0], u)
        ay = lerp(p_left[1], p_right[1], u) - math.sin(u * math.pi) * 215.0
        arc_pts.append((ax, ay))
    d.line(arc_pts, fill=(*GOLD, int(a6 * 0.88)), width=5)

    # Travelling warm pulse orb moving back and forth along the bridge
    pulse_u = 0.5 + 0.45 * math.sin(t * 1.25 - 1.2)
    idx_p = int(pulse_u * (len(arc_pts) - 1))
    px, py = arc_pts[idx_p]
    draw_bloom(canvas, px, py, 48, GOLD, int(a6 * 0.85))
    d = ImageDraw.Draw(canvas, "RGBA")
    d.ellipse((px - 9, py - 9, px + 9, py + 9), fill=(255, 248, 224, a6))

    # Labels under both endpoints (clear of doorway cone and soul question card)
    if t < duration - 6.8:
        fl = font("zh", 24)
        for txt, lx in (("老屋那盏灯", p_left[0]), ("远方的你", p_right[0])):
            d.text((lx - d.textlength(txt, font=fl) * 0.5, hy + 48), txt, font=fl, fill=(*CREAM, int(a6 * 0.90)))

    # Floating warm golden ember motes
    for mx, my, speed, mr, ph in MOTES:
        ry = my - ((t - t_b6) * speed) % 480.0
        rx_m = mx + math.sin(t * 1.4 + ph) * 16.0
        if 390 < ry < hy - 14:
            ma = int(170 * warm_mix * (0.5 + 0.5 * math.sin(t * 2.1 + ph)))
            d.ellipse((rx_m - mr, ry - mr, rx_m + mr, ry + mr), fill=(*GOLD, ma))


BEATS = [
    BeatSpec(
        id="b01_hook",
        voice_text="后来我才懂，中国式父母，一辈子都很少说出我想你。",
        caption_lines=["后来我才懂", "父母从来不说「我想你」"],
        highlights=["从来不说", "我想你"],
        pause_after=0.35,
    ),
    BeatSpec(
        id="b02_home",
        voice_text="每次快到家，老屋的炊烟早就升起来了，一桌你提过的菜，嘴上却说随便做了点。",
        caption_lines=["一桌你提过的菜", "嘴上却说「随便做了点」"],
        highlights=["随便做了点"],
        pause_after=0.35,
        sfx="pulse",
        sfx_offset=0.05,
    ),
    BeatSpec(
        id="b03_leave",
        voice_text="临走时他们把后备箱塞得满满当当，反复催你早点上路，别耽误赶车。",
        caption_lines=["后备箱塞得满满当当", "嘴上催你早点上路"],
        highlights=["塞得满满当当"],
        pause_after=0.32,
    ),
    BeatSpec(
        id="b04_mirror",
        voice_text="可车子拐出院门，从后视镜回头看一眼，门口那两道小小的身影，竟然还站在原处。",
        caption_lines=["从后视镜回头看一眼", "门口的身影竟然还在原处"],
        highlights=["竟然还在原处"],
        pause_after=0.45,
        sfx="snap",
        sfx_offset=0.08,
    ),
    BeatSpec(
        id="b05_phone",
        voice_text="直到深夜手机亮起微光，没有多余的寒暄，只有悄悄发来的三个字：到了吗。",
        caption_lines=["深夜手机轻轻亮起", "只有短短三个字：「到了吗」"],
        highlights=["到了吗"],
        pause_after=0.45,
        sfx="swell",
        sfx_offset=0.05,
    ),
    BeatSpec(
        id="b06_translate",
        voice_text="原来他们所有的唠叨和笨拙，翻译过来，全都是那句不好意思说出口的牵挂。",
        caption_lines=["他们所有的笨拙与唠叨", "翻译过来都是我想你"],
        highlights=["都是我想你"],
        pause_after=0.42,
    ),
    BeatSpec(
        id="b07_finale",
        voice_text="有空多给家里打个电话吧，那盏为你亮着的灯，一直都在等你。",
        caption_lines=["有空多给家里打个电话", "那盏灯一直都在等你"],
        highlights=["打个电话", "一直在等你"],
        pause_after=0.40,
        sfx="chime",
        sfx_offset=2.2,
    ),
]


def main() -> int:
    res = render_v3_episode(
        slug=SLUG,
        ep_dir=EP_DIR,
        out_dir=OUT_DIR,
        beats=BEATS,
        bgm_path=BGM_PATH,
        bgm_start_sec=0.0,
        render_stage_fn=render_stage,
        sunrise_time_fn=lambda timed, dur: timed[4].t0 - 0.15,  # Early sunrise right on Beat 5 (~24-26s)!
        hero_time_fn=lambda timed, dur: timed[6].t0 + 1.8,      # Golden dawn bridge connecting home & traveler
        series_tag="现象背面 · 万物与人生",
        soul_question=["你家父母最常说的那句", "「替我想你」的口头禅是什么？"],
        share_hint="转给家人，或那个很久没给家里打电话的朋友",
        cover_badge="现象背面 · 亲情共振",
        cover_title=("父母从来不说", "我想你"),
        cover_pill="所有笨拙的唠叨 · 翻译过来都是牵挂",
        short_title="后来才懂父母从来不说我想你",
        desc_body=(
            "后来我才懂，中国式父母一辈子都很少说出「我想你」。\n"
            "• 每次快到家，老屋的炊烟早就升起来，一桌你提过的菜嘴上却说「随便做了点」\n"
            "• 车子拐出院门，从后视镜回头看一眼，门口那两道小小的身影竟然还在原处\n"
            "• 直到深夜手机亮起微光，只有短短三个字：「到了吗」\n\n"
            "原来他们所有的笨拙和唠叨，翻译过来都是牵挂。有空多给家里打个电话吧。\n\n"
            "👉 转给家里人，或那个很久没回家的朋友\n"
            "💬 你家父母最常说的那句「代替我想你」的口头禅是什么？评论区留一句"
        ),
        tags=["亲情", "人生感悟", "治愈系", "中国式父母", "情感共鸣"],
        pinned_comment=(
            "💬 说说你家父母最常发的一句话吧：\n"
            "1. 「到了吗 / 吃了吗」\n"
            "2. 「家里挺好的，别惦记」\n"
            "3. 什么都不说，只把后备箱塞满\n"
            "评论区留一句话，今晚有空记得给家里打个电话。"
        ),
        followup_comment="💡 很多父母不是不想说，而是他们那一代人把所有的爱都折算成了饭菜、后备箱和深夜那句「到了吗」。",
        originality_md=(
            "# 原创度说明：parents-never-say-miss-you（v3 10x 升级版）\n\n"
            "- 创意母题：中国式含蓄亲情表达的日常符号解构（炊烟餐桌、后视镜身影、深夜「到了吗」）。\n"
            "- 视觉与音频：100% 原生 3:4 程序化电影动画（老屋炊烟、后视镜渐变缩影、手机光波涟漪、双灯金桥），搭配 CC-BY 4.0 实录弦乐钢琴与磁性男声旁白。\n"
            "- 规格校验：1080×1440 30fps，提前情绪日出转折，尾帧居中安全区互动卡。\n"
        ),
        voice="zh-CN-YunyangNeural",
        rate="+4%",
        pitch="-3Hz",
        tail_hold_sec=4.3,
        cover_genre="emotion",
        cover_template="S16_polaroid",
    )
    print("RENDERED_V3_PARENTS:", res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
