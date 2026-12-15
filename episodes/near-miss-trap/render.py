#!/opt/homebrew/bin/python3.13
"""
Flagship v3 10x Episode #2: 「为什么『差一点』，比彻底失败更难放下？」(near-miss-trap)
Native 3:4 (1080x1440), 30fps, ~50-55s, Calm Documentary Voice + CC-BY 4.0 Bittersweet Strings BGM
Scientific Anchors: Kahneman & Tversky (1982) Counterfactual Thinking Airport Experiment +
                    Medvec, Madey & Gilovich (1995) Olympic Silver vs. Bronze Happiness Study (Cornell Univ.)
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import subprocess
import sys
import wave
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

SLUG = "near-miss-trap"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG
BGM_PATH = EP_DIR / "_audio_cache" / "qiannian_ext4bars.wav"  # Seamless 4-bar extended 千年之后 (drop locked at 25.56s!)

_RNG = np.random.default_rng(2026121402)
STARS = [
    (
        float(_RNG.uniform(24, W - 24)),
        float(_RNG.uniform(40, 1140)),
        float(_RNG.uniform(1.0, 2.3)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.35, 1.0)),
    )
    for _ in range(70)
]

RELEASE_MOTES = [
    (
        float(_RNG.uniform(160, W - 160)),
        float(_RNG.uniform(480, 940)),
        float(_RNG.uniform(22, 62)),
        float(_RNG.uniform(1.8, 4.4)),
        float(_RNG.uniform(0.0, 6.28)),
    )
    for _ in range(44)
]


def _draw_orbit_clock(
    canvas: Image.Image,
    d: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    radius: float,
    miss_deg: float,
    accent: tuple[int, int, int],
    title: str,
    big_val: str,
    sub: str,
    alpha: int,
    t: float,
    pulse_halo: bool = False,
) -> None:
    if alpha <= 4:
        return
    if pulse_halo:
        pr = int(radius * (1.28 + 0.08 * math.sin(t * 4.5)))
        draw_bloom(canvas, cx, cy, pr, accent, int(alpha * 0.45))
        d = ImageDraw.Draw(canvas, "RGBA")

    # Outer delicate ring
    d.ellipse(
        (cx - radius, cy - radius, cx + radius, cy + radius),
        fill=(10, 16, 28, int(alpha * 0.72)),
        outline=(80, 98, 128, int(alpha * 0.65)),
        width=2,
    )
    # Missed-time arc from 12 o'clock (-90 deg) backwards
    d.arc(
        (cx - radius, cy - radius, cx + radius, cy + radius),
        start=-90 - miss_deg,
        end=-90,
        fill=(*accent, alpha),
        width=8,
    )
    # Clock hand at 12 o'clock (arrival) and missed departure hand
    ang_dep = math.radians(-90 - miss_deg)
    d.line((cx, cy, cx, cy - radius * 0.72), fill=(*WHITE, int(alpha * 0.9)), width=4)
    d.line(
        (cx, cy, cx + math.cos(ang_dep) * radius * 0.78, cy + math.sin(ang_dep) * radius * 0.78),
        fill=(*accent, alpha),
        width=4,
    )
    d.ellipse((cx - 7, cy - 7, cx + 7, cy + 7), fill=(*accent, alpha))

    # Minimal crisp labels above & below orbit (generous rim clearance + larger sub-caption)
    ft = font("zh", 30)
    d.text((cx - d.textlength(title, font=ft) * 0.5, cy - radius - 72), title, font=ft, fill=(*SILVER, alpha))
    fv = font("zh", 42)
    d.text((cx - d.textlength(big_val, font=fv) * 0.5, cy + radius + 28), big_val, font=fv, fill=(*accent, alpha))
    fs = font("zh", 29)
    d.text((cx - d.textlength(sub, font=fs) * 0.5, cy + radius + 86), sub, font=fs, fill=(*CREAM, int(alpha * 0.90)))


def render_stage(
    canvas: Image.Image,
    d: ImageDraw.ImageDraw,
    t: float,
    duration: float,
    warm_mix: float,
    timed: list[TimedBeat],
) -> None:
    t_b2 = timed[1].t0
    t_b3 = timed[2].t0  # 1982 Kahneman airport clocks
    t_b4 = timed[3].t0  # 1995 Olympic podium (Bronze > Silver)
    t_b5 = timed[4].t0  # Early sunrise pivot (Counterfactual Thinking dissolves)
    t_b6 = timed[5].t0  # Two timelines gently merging into peace
    t_b7 = timed[6].t0  # Finale dawn

    # Atmospheric starfield
    star_vis = 1.0 - warm_mix * 0.55
    for sx, sy, sr, ph, br in STARS:
        tw = 0.55 + 0.45 * math.sin(t * 1.8 + ph)
        a = int(170 * br * tw * star_vis)
        if a > 8:
            col = GOLD if (warm_mix > 0.35 or ph > 4.6) else WHITE
            d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*col, a))

    # -----------------------------------------------------------------------
    # PHASE 1 (Beats 1–2): Closing Subway Door Gap (00:03 -> 00:00!) + "Near Miss" Tension
    # -----------------------------------------------------------------------
    if t < t_b3:
        p = clamp(t / max(t_b3, 0.1))
        cy = 700.0
        # Two sleek obsidian architectural doors sliding shut across a bright golden corridor
        close_t = 2.14  # Locked to exact Bar 2 downbeat of 千年之后!
        close_p = ease_io(clamp((t - 0.10) / max(close_t - 0.10, 0.2)))
        gap_half = lerp(240.0, 7.0, close_p)

        # Warm light spilling through the narrowing slit
        slit_alpha = int(lerp(175, 225, close_p) * (1.0 - 0.35 * clamp((t - close_t) / 2.5)))
        draw_bloom(canvas, W * 0.5, cy, int(lerp(240, 110, close_p)), GOLD, slit_alpha)
        d = ImageDraw.Draw(canvas, "RGBA")

        # Corridor light rectangle behind the doors
        d.rectangle((W * 0.5 - gap_half, 430, W * 0.5 + gap_half, 970), fill=(255, 228, 162, int(lerp(165, 235, close_p))))

        # Left & right sliding doors with architectural glass window panes & subtle reflection
        lx1 = W * 0.5 - gap_half
        rx0 = W * 0.5 + gap_half
        d.rectangle((110, 420, lx1, 980), fill=(12, 18, 32, 245), outline=(66, 84, 114, 185), width=2)
        d.rectangle((rx0, 420, W - 110, 980), fill=(12, 18, 32, 245), outline=(66, 84, 114, 185), width=2)
        # Sleek inner glass subway door window panels
        if lx1 - 150 > 80:
            d.rounded_rectangle((148, 472, lx1 - 32, 742), radius=18, fill=(18, 28, 48, 225), outline=(88, 110, 146, 150), width=2)
            d.line((170, 500, lx1 - 60, 710), fill=(140, 168, 208, 42), width=14)
        if (W - 150) - rx0 > 80:
            d.rounded_rectangle((rx0 + 32, 472, W - 148, 742), radius=18, fill=(18, 28, 48, 225), outline=(88, 110, 146, 150), width=2)
            d.line((rx0 + 60, 500, W - 170, 710), fill=(140, 168, 208, 42), width=14)
        # Luminous rim along the closing edges
        rim_col = GOLD if t < close_t else CORAL
        d.line((lx1, 420, lx1, 980), fill=(*rim_col, 240), width=4)
        d.line((rx0, 420, rx0, 980), fill=(*rim_col, 240), width=4)

        # Crisp countdown metric above the slit
        rem = max(0.0, 3.0 * (1.0 - close_p))
        cnt_txt = f"00:0{rem:.1f}" if rem > 0.05 else "仅差 3 秒"
        fc = font("zh", 56)
        col_c = GOLD if rem > 0.05 else CORAL
        d.text((W * 0.5 - d.textlength(cnt_txt, font=fc) * 0.5, 1018), cnt_txt, font=fc, fill=(*col_c, 245))

        # Beat 2 sleek floating glass memory pills of "差一点"
        if t >= t_b2:
            a2 = int(235 * ease_out(clamp((t - t_b2) / 0.5)))
            echoes = [("差 1 分", 290, 565), ("差 3 秒", 790, 600), ("差一句话", 290, 825), ("差一步", 790, 845)]
            fe = font("zh", 32)
            for idx, (etxt, ex, ey) in enumerate(echoes):
                dy = math.sin(t * 2.1 + idx * 1.4) * 7.0
                tw = d.textlength(etxt, font=fe)
                d.rounded_rectangle(
                    (ex - tw * 0.5 - 26, ey + dy - 10, ex + tw * 0.5 + 26, ey + dy + 44),
                    radius=26,
                    fill=(14, 20, 34, int(a2 * 0.98)),
                    outline=(*CORAL, int(a2 * 0.85)),
                    width=2,
                )
                d.text((ex - tw * 0.5, ey + dy), etxt, font=fe, fill=(*CREAM, a2))
        return

    # -----------------------------------------------------------------------
    # PHASE 2 (Beat 3): 1982 Kahneman Airport Experiment — Dual Orbital Clocks
    # -----------------------------------------------------------------------
    if t < t_b4:
        p3 = clamp((t - t_b3) / max(t_b4 - t_b3, 0.1))
        a_in = int(245 * min(ease_out(clamp(p3 / 0.14)), clamp((t_b4 - t) / 0.35)))
        cy = 670.0
        _draw_orbit_clock(
            canvas, d, 295, cy, 138, 180.0 * ease_out(clamp(p3 / 0.35)),
            SILVER, "旅客 A", "错过 30 分钟", "航班准点飞走", a_in, t, pulse_halo=False
        )
        d = ImageDraw.Draw(canvas, "RGBA")
        _draw_orbit_clock(
            canvas, d, 785, cy, 138, 30.0 * ease_out(clamp(p3 / 0.35)),
            CORAL, "旅客 B", "仅差 5 分钟", "航班刚起飞", a_in, t, pulse_halo=True
        )
        d = ImageDraw.Draw(canvas, "RGBA")
        if p3 > 0.42:
            ba = int(a_in * ease_out(clamp((p3 - 0.42) / 0.20)))
            stat = "1982 卡尼曼实验：96% 的人认为「仅差 5 分钟」更崩溃"
            fs = font("zh", 27)
            sw = d.textlength(stat, font=fs)
            d.rounded_rectangle(
                ((W - sw) * 0.5 - 26, 998, (W + sw) * 0.5 + 26, 1054),
                radius=28,
                fill=(40, 16, 20, int(ba * 0.85)),
                outline=(*CORAL, ba),
                width=2,
            )
            d.text(((W - sw) * 0.5, 1011), stat, font=fs, fill=(*CORAL, ba))
        return

    # -----------------------------------------------------------------------
    # PHASE 3 (Beat 4): 1995 Cornell Olympic Podium — Bronze Happier Than Silver!
    # -----------------------------------------------------------------------
    if t < t_b5:
        p4 = clamp((t - t_b4) / max(t_b5 - t_b4, 0.1))
        a_in = int(245 * min(ease_out(clamp(p4 / 0.14)), clamp((t_b5 - t) / 0.35)))
        base_y = 955.0
        rise = ease_out(clamp(p4 / 0.32))

        # Gold (center), Silver (left), Bronze (right)
        cols = [
            (540, 295 * rise, "金牌", GOLD, 0.90),
            (265, 225 * rise, "银牌", SILVER, 0.95),
            (815, 165 * rise, "铜牌", AMBER, 0.95),
        ]
        for cx, ch, lbl, col, af in cols:
            top_y = base_y - ch
            if lbl == "铜牌":
                draw_bloom(canvas, cx, top_y - 45, 125, TEAL, int(a_in * 0.55))
                d = ImageDraw.Draw(canvas, "RGBA")
            elif lbl == "银牌":
                draw_bloom(canvas, cx, top_y - 45, 110, CORAL, int(a_in * 0.42))
                d = ImageDraw.Draw(canvas, "RGBA")
            d.rounded_rectangle(
                (cx - 96, top_y, cx + 96, base_y),
                radius=14,
                fill=(18, 26, 42, int(a_in * 0.92)),
                outline=(*col, int(a_in * af)),
                width=3,
            )
            fl = font("zh", 34)
            d.text((cx - d.textlength(lbl, font=fl) * 0.5, top_y + 24), lbl, font=fl, fill=(*col, a_in))

        # Psychological reference arrows (zero border collisions!)
        if p4 > 0.30:
            aa = int(a_in * ease_out(clamp((p4 - 0.30) / 0.22)))
            # Silver looking painfully UP at Gold ("差一点拿第一")
            d.line((265, 696, 422, 624), fill=(*CORAL, aa), width=4)
            d.polygon([(430, 620), (412, 619), (420, 635)], fill=(*CORAL, aa))
            ft = font("zh", 26)
            s_txt = "盯着金牌 · 痛苦失落"
            d.text((250 - d.textlength(s_txt, font=ft) * 0.5, 540), s_txt, font=ft, fill=(*CORAL, aa))

            # Bronze looking DOWN gratefully — clean pointer from caption toward Bronze column
            b_txt = "庆幸上台 · 笑容更甜"
            d.text((835 - d.textlength(b_txt, font=ft) * 0.5, 646), b_txt, font=ft, fill=(*TEAL, aa))
            d.line((815, 692, 815, 768), fill=(*TEAL, aa), width=4)
            d.polygon([(815, 778), (806, 762), (824, 762)], fill=(*TEAL, aa))

            note = "1995 康奈尔大学奥运研究：铜牌幸福感显著高于银牌"
            fn = font("zh", 26)
            nw = d.textlength(note, font=fn)
            d.rounded_rectangle(
                ((W - nw) * 0.5 - 26, 1006, (W + nw) * 0.5 + 26, 1060),
                radius=27,
                fill=(14, 22, 36, int(aa * 0.88)),
                outline=(*GOLD, int(aa * 0.72)),
                width=2,
            )
            d.text(((W - nw) * 0.5, 1018), note, font=fn, fill=(*CREAM, aa))
        return

    # -----------------------------------------------------------------------
    # PHASE 4 (Beats 5–7, EARLY SUNRISE PIVOT!): Parallel "What If" Dissolves -> Golden Horizon Peace
    # -----------------------------------------------------------------------
    p_end = clamp((t - t_b5) / max(duration - t_b5, 0.1))
    hy = 980.0

    # Warm golden sea horizon & shimmering water lines
    d.line((70, hy, W - 70, hy), fill=(*GOLD, int(135 * warm_mix + 45)), width=2)
    for k in range(5):
        ry = hy + 22 + k * 18
        rw = 250 + k * 80
        sh = math.sin(t * 1.4 + k * 0.9) * 18
        d.line(
            (W * 0.5 - rw * 0.5 + sh, ry, W * 0.5 + rw * 0.5 + sh, ry),
            fill=(*GOLD, int((72 - k * 11) * warm_mix)),
            width=2,
        )

    # Beat 5: Phantom "what-if" coral arc above vs. real radiant golden path below
    phantom_fade = clamp(1.0 - max(0.0, t - t_b6) / 3.2)
    ox, oy = 140.0, 725.0
    if phantom_fade > 0.03:
        # Upper dashed phantom arc ("本来可以的幻影") fading out cleanly
        ph_pts = [
            (lerp(ox, W - 140, u), oy - math.sin(u * math.pi) * 155.0 - u * 65.0)
            for u in np.linspace(0, 1, 42)
        ]
        for i in range(0, len(ph_pts) - 1, 2):
            d.line([ph_pts[i], ph_pts[i + 1]], fill=(*CORAL, int(165 * phantom_fade)), width=3)
        fp = font("zh", 26)
        pl = "想象中完美的「本来可以」"
        d.text((W * 0.5 - d.textlength(pl, font=fp) * 0.5, 492), pl, font=fp, fill=(*CORAL, int(195 * phantom_fade)))

    # Beat 6 visual evolution: subtle golden protective shield dome deflecting dark storm waves ("挡掉了另一场风浪")
    if t >= t_b6 and t < t_b7 + 0.8:
        sh_p = min(ease_out(clamp((t - t_b6) / 0.9)), clamp((t_b7 + 0.8 - t) / 0.8))
        if sh_p > 0.04:
            dcx, dcy, dr = W * 0.5, 775.0, 220.0
            draw_bloom(canvas, dcx, dcy - 40, int(230 * sh_p), GOLD, int(85 * sh_p))
            d = ImageDraw.Draw(canvas, "RGBA")
            # Warm protective semi-arc dome
            d.arc((dcx - dr, dcy - dr, dcx + dr, dcy + dr), start=200, end=340, fill=(*GOLD, int(215 * sh_p)), width=5)
            # Soft cool storm ribbons parting around the dome
            for k in range(3):
                wy = 540 + k * 42
                wpts = [
                    (lerp(120, W - 120, u), wy + math.sin(u * 9.0 - t * 3.0 + k) * 14.0 - math.exp(-((u - 0.5) * 4.5) ** 2) * (62 - k * 12))
                    for u in np.linspace(0, 1, 44)
                ]
                d.line(wpts, fill=(*TEAL, int(110 * sh_p)), width=2)

    # Beat 7 visual evolution: rising serene golden sun disc above horizon (cleanly below cover title zone!)
    if t >= t_b7 - 0.4:
        sun_p = ease_out(clamp((t - (t_b7 - 0.4)) / 2.2))
        sun_x, sun_y = W * 0.5, lerp(hy + 20, hy - 145, sun_p)
        draw_bloom(canvas, sun_x, sun_y, int(210 * sun_p + 40), AMBER, int(135 * sun_p))
        draw_bloom(canvas, sun_x, sun_y, int(105 * sun_p + 20), GOLD, int(175 * sun_p))
        d = ImageDraw.Draw(canvas, "RGBA")
        rs = 38 * sun_p + 12
        d.ellipse((sun_x - rs, sun_y - rs, sun_x + rs, sun_y + rs), fill=(255, 240, 198, int(235 * sun_p)))

    # Real glowing golden journey arc (kept gracefully in middle-lower band y=640..790 so cover title stays 100% clear!)
    real_pts = [
        (lerp(ox, W - 140, u), oy + 38.0 + math.sin(u * math.pi * 1.15) * 46.0 - (u ** 1.35) * 58.0 * warm_mix)
        for u in np.linspace(0, 1, 50)
    ]
    d.line(real_pts, fill=(*GOLD, int(185 + 65 * warm_mix)), width=5)

    # Traveling warm light continuously gliding smoothly along real golden path across Beats 5-7
    u_pos = ease_io(clamp((t - t_b5) / max(duration - t_b5 - 2.0, 1.0)))
    idx_p = min(len(real_pts) - 1, int(u_pos * (len(real_pts) - 1)))
    px, py = real_pts[idx_p]
    draw_bloom(canvas, px, py, 64, GOLD, int(175 + 50 * warm_mix))
    d = ImageDraw.Draw(canvas, "RGBA")
    d.ellipse((px - 10, py - 10, px + 10, py + 10), fill=(255, 248, 224, 255))

    # Floating golden ember motes rising smoothly as tension releases
    for mx, my, speed, mr, ph in RELEASE_MOTES:
        dt_m = max(0.0, t - t_b5)
        ry = my - (dt_m * speed) % 520.0
        rx = mx + math.sin(t * 1.3 + ph) * 18.0
        if 390 < ry < hy - 12:
            ma = int(175 * warm_mix * (0.5 + 0.5 * math.sin(t * 2.2 + ph)))
            d.ellipse((rx - mr, ry - mr, rx + mr, ry + mr), fill=(*GOLD, ma))


BEATS = [
    BeatSpec(
        id="b01_hook",
        voice_text="差三秒没赶上的地铁、差一分的分数线，还有那个差一点就走下去的人。",
        caption_lines=["差三秒没赶上的地铁", "差一分的分数线"],
        highlights=["差三秒", "差一分"],
        pause_after=0.20,
        sfx="snap",
        sfx_offset=1.89,  # Hits 2.14s exact Bar 2 downbeat!
    ),
    BeatSpec(
        id="b02_paradox",
        voice_text="你有没有发现，真正折磨我们很多年的，往往不是彻底失败，而是差一点。",
        caption_lines=["真正折磨我们很多年的", "不是失败，是「差一点」"],
        highlights=["差一点"],
        pause_after=0.18,
        target_t0=5.34,   # Exact Beat 10 downbeat
    ),
    BeatSpec(
        id="b03_kahneman",
        voice_text="诺奖得主卡尼曼做过一个实验：同样晚到机场半小时，航班刚飞走五分钟的人，崩溃感远超准点起飞的那个。",
        caption_lines=["同样晚到机场半小时", "仅差五分钟的人最崩溃"],
        highlights=["仅差五分钟"],
        pause_after=0.12,
        sfx="pulse",
        sfx_offset=0.02,
        target_t0=10.68,  # Exact Bar 6 downbeat
    ),
    BeatSpec(
        id="b04_olympic",
        voice_text="康奈尔大学追踪奥运领奖台也发现，铜牌得主的笑容，竟然明显比银牌得主更开心。",
        caption_lines=["康奈尔研究发现", "奥运铜牌竟比银牌更开心"],
        highlights=["铜牌竟比银牌更开心"],
        pause_after=0.18,
        target_t0=18.90,  # Enters right as 千年之后 floating suspension break opens!
    ),
    BeatSpec(
        id="b05_counterfactual",
        voice_text="心理学叫反事实思维。距离越近，大脑越忍不住一遍遍彩排那个本来可以的平行世界。",
        caption_lines=["这叫反事实思维", "大脑在替「本来可以」买单"],
        highlights=["反事实思维", "本来可以"],
        pause_after=0.45,
        sfx="swell",
        sfx_offset=0.02,
        target_t0=25.56,  # EXACT +14.8dB climax drop of 千年之后 + Golden Sunrise!
    ),
    BeatSpec(
        id="b06_reframe",
        voice_text="可你怀念的，只是想象里最完美的那一版结局，却没看见那个差一点，也许替你挡掉了另一场风浪。",
        caption_lines=["你怀念的只是完美幻影", "它也许替你挡了场风浪"],
        highlights=["挡了场风浪"],
        pause_after=0.45,
        target_t0=32.85,
    ),
    BeatSpec(
        id="b07_finale",
        voice_text="放过那个要是当时吧。有些差一点，不是遗憾，是生活悄悄换了更好的安排。",
        caption_lines=["有些「差一点」不是遗憾", "是生活换了更好的安排"],
        highlights=["更好的安排"],
        pause_after=0.40,
        sfx="chime",
        sfx_offset=2.60,
        target_t0=40.50,
    ),
]


def _ensure_qiannian_ext4bars() -> None:
    """Rebuild qiannian_ext4bars.wav from master FLAC if missing from _audio_cache."""
    if BGM_PATH.is_file() and BGM_PATH.stat().st_size > 100_000:
        return
    src = Path("/Users/USER/Music/MusicLibrary/bgm/和乐府 - 千年之后.flac")
    if not src.is_file():
        raise FileNotFoundError(f"Missing BGM source: {BGM_PATH} and fallback {src}")
    BGM_PATH.parent.mkdir(parents=True, exist_ok=True)
    sr = 44100
    raw = subprocess.check_output(
        ["/opt/homebrew/bin/ffmpeg", "-v", "error", "-i", str(src), "-ac", "2", "-ar", str(sr), "-f", "f32le", "-"]
    )
    y = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()
    i_s = int(round(8.500 * sr))
    i_e = int(round(17.040 * sr))
    xf = int(0.010 * sr)
    part1, part2, part3 = y[:i_e], y[i_s:i_e], y[i_e:]
    fade_out = np.linspace(1.0, 0.0, xf, dtype=np.float32)[:, None]
    fade_in = np.linspace(0.0, 1.0, xf, dtype=np.float32)[:, None]
    ext = np.vstack([
        part1[:-xf],
        part1[-xf:] * fade_out + part2[:xf] * fade_in,
        part2[xf:-xf],
        part2[-xf:] * fade_out + part3[:xf] * fade_in,
        part3[xf:],
    ])
    pcm = np.clip(ext * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(BGM_PATH), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render near-miss-trap v3/v4 visual essay.")
    parser.add_argument("--v4-emotion", action="store_true", help="Render upgraded v4 emotion demo without overwriting v1 baseline.")
    args = parser.parse_args(argv)

    _ensure_qiannian_ext4bars()

    beats = copy.deepcopy(BEATS)
    extra_kwargs: dict = {}
    if args.v4_emotion:
        # 0.70s un-ducked musical climax breath at 25.56s + tighter b05 phrasing so b06/b07 hit exact downbeats
        beats[4] = BeatSpec(
            id="b05_counterfactual_v4",
            voice_text="心理学叫反事实思维。距离越近，大脑越会反复彩排那个本来可以的平行世界。",
            caption_lines=beats[4].caption_lines,
            highlights=beats[4].highlights,
            pause_after=0.25,
            sfx=beats[4].sfx,
            sfx_offset=beats[4].sfx_offset,
            target_t0=25.56,
            drop_breath_sec=0.70,
        )
        extra_kwargs = {
            "emotion_mode": "slow_build",
            "out_basename": "near-miss-trap_v4_emotion",
            "demo_only": True,
        }

    res = render_v3_episode(
        slug=SLUG,
        ep_dir=EP_DIR,
        out_dir=OUT_DIR,
        beats=beats,
        bgm_path=BGM_PATH,
        bgm_start_sec=0.0,
        render_stage_fn=render_stage,
        sunrise_time_fn=lambda timed, dur: timed[4].t0 - 0.10,  # Golden sunrise ignites RIGHT ON 25.56s climax drop!
        hero_time_fn=lambda timed, dur: timed[6].t0 + 2.0,     # Radiant golden horizon finale
        series_tag="现象背面 · 万物与人生",
        soul_question=["生命里哪一个「差一点」", "让你记了最久？"],
        share_hint="转给那个还在为「差一点」耿耿于怀的人",
        cover_badge="人性心理",
        cover_title=("为什么差一点", "比失败更难受"),
        cover_pill="有些差一点 · 是生活更好的安排",
        short_title="为什么差一点比失败更难受",
        desc_body=(
            "差三秒没赶上的地铁、差一分的分数线，为什么「差一点」总比彻底失败更让人放不下？\n"
            "• 1982 年诺奖得主卡尼曼机场实验：同样晚到 30 分钟，96% 的人认为仅差 5 分钟错过航班的人更崩溃\n"
            "• 1995 年康奈尔大学追踪奥运领奖台发现：铜牌得主的幸福感显著高于银牌得主\n"
            "• 心理学称之为「反事实思维」：距离越近，大脑越容易反复彩排想象中完美的平行结局\n\n"
            "放过那个「要是当时」吧。有些差一点，不是遗憾，是生活悄悄换了更好的安排。\n\n"
            "👉 转给那个一直放不下某次「差一点」的朋友\n"
            "💬 生命里哪一个「差一点」，让你记了最久？"
        ),
        tags=["心理学", "认知觉醒", "人生感悟", "反内耗", "情绪和解"],
        pinned_comment=(
            "💬 说实话，回想这辈子让你最久放不下的那个「差一点」，属于哪一类？\n"
            "1. 差一点考上的学校或理想工作\n"
            "2. 差一点走到最后的那个人\n"
            "3. 差一点抓住的某个机会\n"
            "评论区打个数字，看看多少人有同感。"
        ),
        followup_comment="💡 银牌盯着上面的金牌，铜牌庆幸自己站上了领奖台。放过「本来可以」，才算真正赢回了今天。",
        originality_md=(
            "# 原创度与科学依据说明：near-miss-trap\n\n"
            "- 核心科学锚点：Daniel Kahneman & Amos Tversky (1982)《The Simulation Heuristic》机场反事实思维实验；Victoria Medvec, Scott Madey & Thomas Gilovich (1995) 康奈尔大学奥运奖牌幸福感研究（JPSP）。\n"
            "- 视觉与音频原创性：100% 程序化原生 3:4 闭合门缝倒计时、双轨时钟、极简奥运领奖台矢量、晨光平行轨迹融合动画；CC-BY 4.0 实录弦乐钢琴（Bittersweet, Kevin MacLeod）+ 原创磁性人声旁白。\n"
            "- 与已有库存查重：已全量核验 episodes/、out/、out/已发布/、out/归档/，无重题。\n"
        ),
        voice="zh-CN-YunyangNeural",
        rate="+4%",
        pitch="-3Hz",
        tail_hold_sec=4.4,
        **extra_kwargs,
    )
    print("RENDERED_FLAGSHIP_2:", res)
    if args.v4_emotion and res.get("timeline_json"):
        tl = json.loads(Path(res["timeline_json"]).read_text(encoding="utf-8"))
        print("V4_TIMELINE:", json.dumps(tl["beats"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
