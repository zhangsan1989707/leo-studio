#!/opt/homebrew/bin/python3.13
"""
v3 10x Native 3:4 Cinema Visual Essay:
《为什么痛快哭一场真的会轻松？情绪眼泪的蛋白质多出 24%》(tears-three-types-24pct)
Format: 1080x1440 (3:4), 30fps, ~50s, Calm Documentary Voice + CC-BY 4.0 Piano/Strings BGM
Scientific Anchors: Dr. William H. Frey II (1981) St. Paul-Ramsey Medical Center Tear Biochemistry Study +
                    Rose-Lynn Fisher Polarized Light Tear Crystallization Microscopy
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

SLUG = "tears-three-types-24pct"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG
BGM_PATH = ROOT / "public" / "bgm" / "emo_lasting_hope.mp3"

_RNG = np.random.default_rng(2026121502)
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
MOTES = [
    (
        float(_RNG.uniform(120, W - 120)),
        float(_RNG.uniform(460, 1000)),
        float(_RNG.uniform(20.0, 52.0)),
        float(_RNG.uniform(1.8, 4.2)),
        float(_RNG.uniform(0.0, 6.28)),
    )
    for _ in range(44)
]

_DROP_CACHE: dict[tuple[int, tuple[int, int, int]], Image.Image] = {}


def make_3d_teardrop(radius: int, base_rgb: tuple[int, int, int]) -> Image.Image:
    """True 3D ray-shaded translucent glass/liquid teardrop with Fresnel rim & caustic core."""
    key = (radius, base_rgb)
    if key in _DROP_CACHE:
        return _DROP_CACHE[key]
    rw, rh = int(radius * 2.3), int(radius * 3.1)
    ys, xs = np.mgrid[0:rh, 0:rw].astype(np.float32)
    ux = (xs - rw * 0.5) / float(radius)
    uy = (ys - rh * 0.58) / float(radius)

    t_top = np.clip((uy + 1.38) / 1.72, 0.0, 1.0)
    max_r = np.where(
        uy < 0.34,
        np.sin(np.clip(t_top, 0.0, 1.0) * math.pi * 0.5) ** 1.38 * 0.96,
        np.sqrt(np.clip(1.0 - ((uy - 0.34) / 0.72) ** 2, 0.0, 1.0)) * 0.96,
    )
    inside = (uy >= -1.38) & (uy <= 1.06) & (np.abs(ux) < max_r)
    safe_r = np.maximum(max_r, 1e-4)
    nx = np.clip(ux / safe_r, -1.0, 1.0)
    ny = np.clip((uy - 0.12) / 1.25, -1.0, 1.0) * 0.65
    nz = np.sqrt(np.clip(1.0 - nx * nx - ny * ny * 0.55, 0.02, 1.0))
    nlen = np.sqrt(nx * nx + ny * ny + nz * nz + 1e-6)
    nx, ny, nz = nx / nlen, ny / nlen, nz / nlen

    ndotl = np.clip(nx * (-0.48) + ny * (-0.56) + nz * 0.68, 0.0, 1.0)
    caustic = np.clip(nx * 0.15 + ny * 0.78 + nz * 0.45, 0.0, 1.0) ** 2.4
    fresnel = (1.0 - np.clip(nz, 0.0, 1.0)) ** 2.2
    spec = np.clip(nx * (-0.32) + ny * (-0.42) + nz * 0.85, 0.0, 1.0) ** 42.0

    b = np.array(base_rgb, dtype=np.float32)
    rgb = (
        b * (0.28 + 0.65 * ndotl[..., None] + 0.72 * caustic[..., None])
        + (b * 0.65 + 95.0) * (fresnel[..., None] * 0.85)
        + np.array([255.0, 250.0, 238.0], dtype=np.float32) * (spec[..., None] * 0.95)
    )
    dist_edge = max_r - np.abs(ux)
    edge_a = np.clip(dist_edge * radius * 0.65, 0.0, 1.0)
    alpha = np.where(inside, edge_a * (0.72 + 0.28 * fresnel + 0.25 * spec), 0.0)

    rgba = np.zeros((rh, rw, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    img = Image.fromarray(rgba, mode="RGBA")
    _DROP_CACHE[key] = img
    return img


def _paste_drop(
    canvas: Image.Image,
    cx: float,
    cy: float,
    radius: int,
    col: tuple[int, int, int],
    opacity: float = 1.0,
) -> None:
    if opacity <= 0.02:
        return
    sp = make_3d_teardrop(radius, col)
    if opacity < 0.99:
        arr = np.asarray(sp, dtype=np.float32).copy()
        arr[..., 3] *= clamp(opacity)
        sp = Image.fromarray(arr.astype(np.uint8), mode="RGBA")
    canvas.alpha_composite(sp, (int(cx - sp.width * 0.5), int(cy - sp.height * 0.56)))


def _draw_crystal_branch(
    d: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    radius: float,
    arms: int,
    rot: float,
    col: tuple[int, int, int],
    alpha: int,
    style: str,
) -> None:
    if alpha <= 4:
        return
    for i in range(arms):
        ang = rot + i * (2.0 * math.pi / arms)
        x1 = cx + math.cos(ang) * radius
        y1 = cy + math.sin(ang) * radius
        d.line((cx, cy, x1, y1), fill=(*col, alpha), width=3)
        sub_count = 3 if style == "fern" else (2 if style == "star" else 1)
        for k in range(1, sub_count + 1):
            frac = k / float(sub_count + 1)
            bx = lerp(cx, x1, frac)
            by = lerp(cy, y1, frac)
            blen = radius * (0.36 if style == "fern" else 0.26) * (1.0 - frac * 0.4)
            spread = 0.55 if style == "fern" else 0.85
            for sgn in (-1, 1):
                sx = bx + math.cos(ang + sgn * spread) * blen
                sy = by + math.sin(ang + sgn * spread) * blen
                d.line((bx, by, sx, sy), fill=(*col, int(alpha * 0.85)), width=2)
    d.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), fill=(*col, alpha))


def render_stage(
    canvas: Image.Image,
    d: ImageDraw.ImageDraw,
    t: float,
    duration: float,
    warm_mix: float,
    timed: list[TimedBeat],
) -> None:
    t_b2 = timed[1].t0  # Three types of tears reveal
    t_b3 = timed[2].t0  # 1981 Frey +24% protein scale
    t_b4 = timed[3].t0  # Polarized microscope crystals
    t_b5 = timed[4].t0  # Early sunrise pivot: release of pressure in warm dawn
    t_b6 = timed[5].t0  # Finale calm dawn water ripples

    # Atmospheric starfield
    star_vis = 1.0 - warm_mix * 0.55
    for sx, sy, sr, ph, br in STARS:
        tw = 0.55 + 0.45 * math.sin(t * 1.9 + ph)
        a = int(170 * br * tw * star_vis)
        if a > 8:
            col = GOLD if (warm_mix > 0.35 or ph > 4.6) else WHITE
            d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*col, a))

    # -----------------------------------------------------------------------
    # PHASE 1 (Beats 1-2): 3D Translucent Teardrops Floating in Dark Space
    # -----------------------------------------------------------------------
    if t < t_b3:
        fade_out = clamp((t_b3 - t) / 0.40)
        a1 = int(250 * fade_out)

        if t < t_b2 - 0.15:
            # Beat 1: Single giant radiant golden teardrop falling slowly & hovering
            cy = 720.0 + math.sin(t * 2.2) * 14.0
            draw_bloom(canvas, W * 0.5, cy + 16, 260, GOLD, int(a1 * 0.46))
            _paste_drop(canvas, W * 0.5, cy, 132, GOLD, opacity=fade_out)
            d = ImageDraw.Draw(canvas, "RGBA")
            # Subtle water ripple ring directly beneath the drop
            rp = (t * 0.65) % 1.0
            rw = lerp(65, 290, rp)
            rh = rw * 0.24
            d.ellipse((W * 0.5 - rw, 945 - rh, W * 0.5 + rw, 945 + rh), outline=(*GOLD, int(a1 * (1.0 - rp) * 0.72)), width=3)
            # Crisp floating stat pill
            stat = "情绪眼泪 · 蛋白质含量 +24%"
            fs = font("zh", 30)
            sw = d.textlength(stat, font=fs)
            d.rounded_rectangle(((W - sw) * 0.5 - 28, 1005, (W + sw) * 0.5 + 28, 1062), radius=28, fill=(18, 20, 32, int(a1 * 0.96)), outline=(*GOLD, a1), width=2)
            d.text(((W - sw) * 0.5, 1018), stat, font=fs, fill=(*GOLD, a1))
        else:
            # Beat 2: Three distinct 3D teardrops aligned horizontally
            p2 = ease_out(clamp((t - (t_b2 - 0.15)) / 0.55))
            a2 = int(a1 * p2)
            drops = [
                (235, 700, 72, SILVER, "基础泪", "日常滋润眼球"),
                (540, 700, 76, TEAL, "反射泪", "切洋葱排异物"),
                (845, 685, 96, GOLD, "情绪泪", "人类独有出口"),
            ]
            for idx, (dx, dy, rad, col, title, sub) in enumerate(drops):
                bob = math.sin(t * 2.1 + idx * 1.4) * 10.0
                draw_bloom(canvas, dx, dy + bob, int(rad * 1.9), col, int(a2 * (0.55 if idx == 2 else 0.28)))
                _paste_drop(canvas, dx, dy + bob, rad, col, opacity=fade_out * p2)
                d = ImageDraw.Draw(canvas, "RGBA")
                ft = font("zh", 32 if idx == 2 else 28)
                d.text((dx - d.textlength(title, font=ft) * 0.5, dy + rad * 1.55 + 22), title, font=ft, fill=(*col, a2))
                fs = font("zh", 23)
                d.text((dx - d.textlength(sub, font=fs) * 0.5, dy + rad * 1.55 + 68), sub, font=fs, fill=(*CREAM, int(a2 * 0.85)))
        return

    # -----------------------------------------------------------------------
    # PHASE 2 (Beat 3): 1981 Frey Lab Balance Scale (+24% Protein & Stress Hormones)
    # -----------------------------------------------------------------------
    if t < t_b4:
        p3 = clamp((t - t_b3) / max(t_b4 - t_b3, 0.1))
        a3 = int(250 * min(ease_out(clamp((t - t_b3) / 0.35)), clamp((t_b4 - t) / 0.38)))
        cx, cy = W * 0.5, 760.0
        tilt = lerp(0.0, 12.5, ease_io(clamp(p3 / 0.45)))  # Right side (emotional tear) tips heavier!
        rad_t = math.radians(tilt)

        # Fulcrum triangle & beam
        d.polygon([(cx, cy), (cx - 44, cy + 125), (cx + 44, cy + 125)], fill=(20, 28, 44, a3), outline=(*SILVER, int(a3 * 0.72)), width=2)
        d.line((cx - 120, cy + 125, cx + 120, cy + 125), fill=(*SILVER, int(a3 * 0.80)), width=4)

        arm = 310.0
        lx = cx - math.cos(rad_t) * arm
        ly = cy - math.sin(rad_t) * arm
        rx = cx + math.cos(rad_t) * arm
        ry = cy + math.sin(rad_t) * arm
        d.line((lx, ly, rx, ry), fill=(*GOLD, a3), width=6)
        d.ellipse((cx - 11, cy - 11, cx + 11, cy + 11), fill=(*GOLD, a3))

        # Left pan: Reflex tear (lighter)
        d.line((lx - 75, ly + 8, lx + 75, ly + 8), fill=(*TEAL, a3), width=4)
        _paste_drop(canvas, lx, ly - 70, 58, TEAL, opacity=a3 / 255.0)
        d = ImageDraw.Draw(canvas, "RGBA")
        fl = font("zh", 26)
        d.text((lx - d.textlength("洋葱反射泪", font=fl) * 0.5, ly + 28), "洋葱反射泪", font=fl, fill=(*TEAL, a3))

        # Right pan: Emotional tear (heavier +24% protein)
        draw_bloom(canvas, rx, ry - 75, 165, GOLD, int(a3 * 0.48))
        d = ImageDraw.Draw(canvas, "RGBA")
        d.line((rx - 85, ry + 8, rx + 85, ry + 8), fill=(*GOLD, a3), width=4)
        _paste_drop(canvas, rx, ry - 82, 76, GOLD, opacity=a3 / 255.0)
        d = ImageDraw.Draw(canvas, "RGBA")
        d.text((rx - d.textlength("情绪眼泪", font=fl) * 0.5, ry + 28), "情绪眼泪", font=fl, fill=(*GOLD, a3))

        # Big +24% numeric badge & released molecule tags
        pct = int(lerp(0, 24, ease_out(clamp(p3 / 0.45))))
        fb = font("zh", 64)
        btxt = f"+{pct}%"
        d.text((rx - d.textlength(btxt, font=fb) * 0.5, ry - 265), btxt, font=fb, fill=(*GOLD, a3))

        if p3 > 0.30:
            ma = int(a3 * ease_out(clamp((p3 - 0.30) / 0.25)))
            stat = "1981 弗雷实验室：携带压力荷尔蒙与天然镇痛物质"
            fs = font("zh", 26)
            sw = d.textlength(stat, font=fs)
            d.rounded_rectangle(((W - sw) * 0.5 - 26, 978, (W + sw) * 0.5 + 26, 1034), radius=26, fill=(24, 20, 16, int(ma * 0.96)), outline=(*GOLD, ma), width=2)
            d.text(((W - sw) * 0.5, 991), stat, font=fs, fill=(*CREAM, ma))
        return

    # -----------------------------------------------------------------------
    # PHASE 3 (Beat 4): Polarized Microscope Tear Crystallization Fingerprints
    # -----------------------------------------------------------------------
    if t < t_b5:
        p4 = clamp((t - t_b4) / max(t_b5 - t_b4, 0.1))
        a4 = int(250 * min(ease_out(clamp((t - t_b4) / 0.35)), clamp((t_b5 - t) / 0.38)))

        # Three circular polarized-microscope viewports
        scopes = [
            (255, 620, 132, TEAL, 6, "star", "洋葱刺激泪"),
            (825, 620, 132, SILVER, 8, "simple", "喜极而泣"),
            (540, 865, 165, GOLD, 10, "fern", "悲伤情绪泪"),
        ]
        grow = ease_out(clamp(p4 / 0.42))
        for idx, (sx, sy, sr, col, arms, style, lbl) in enumerate(scopes):
            draw_bloom(canvas, sx, sy, int(sr * 1.45), col, int(a4 * (0.42 if idx == 2 else 0.24)))
            d = ImageDraw.Draw(canvas, "RGBA")
            d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(10, 16, 28, int(a4 * 0.94)), outline=(*col, int(a4 * 0.85)), width=3)
            _draw_crystal_branch(d, sx, sy, sr * 0.78 * grow, arms, t * 0.25 * (1 if idx != 1 else -1), col, a4, style)
            fl = font("zh", 26 if idx == 2 else 24)
            d.text((sx - d.textlength(lbl, font=fl) * 0.5, sy + sr + 16), lbl, font=fl, fill=(*col, a4))
        return

    # -----------------------------------------------------------------------
    # PHASE 4 (Beats 5-7): EARLY GOLDEN SUNRISE PIVOT — Teardrops Dissolving Into Calm Dawn Ripples
    # -----------------------------------------------------------------------
    p5 = clamp((t - t_b5) / max(duration - t_b5, 0.1))
    a5 = int(252 * ease_out(clamp((t - t_b5) / 0.45)))
    hy = 920.0

    # Warm golden horizon glow
    draw_bloom(canvas, W * 0.5, hy - 35, 370, AMBER, int(a5 * 0.46 * warm_mix))
    draw_bloom(canvas, W * 0.5, hy - 20, 200, GOLD, int(a5 * 0.58 * warm_mix))
    d = ImageDraw.Draw(canvas, "RGBA")

    # Calm mirror water surface + concentric golden ripples from gently falling tear
    d.line((70, hy, W - 70, hy), fill=(*GOLD, int(a5 * 0.58)), width=2)
    for k in range(5):
        rp = ((t - t_b5) * 0.36 + k * 0.20) % 1.0
        rw = lerp(48, 430, rp)
        rh = rw * 0.20
        ra = int(a5 * (1.0 - rp) * (0.45 + 0.35 * warm_mix))
        if ra > 4:
            d.ellipse((W * 0.5 - rw, hy + 42 - rh, W * 0.5 + rw, hy + 42 + rh), outline=(*GOLD, ra), width=3)

    # Radiant luminous golden teardrop floating softly above the dawn horizon
    drop_y = 660.0 + math.sin(t * 1.6) * 14.0
    draw_bloom(canvas, W * 0.5, drop_y + 10, 220, GOLD, int(a5 * (0.45 + 0.35 * warm_mix)))
    _paste_drop(canvas, W * 0.5, drop_y, 108, GOLD, opacity=a5 / 255.0)
    d = ImageDraw.Draw(canvas, "RGBA")

    # Floating warm golden motes rising as emotional weight lifts
    for mx, my, speed, mr, ph in MOTES:
        ry = my - ((t - t_b5) * speed) % 490.0
        rx_m = mx + math.sin(t * 1.3 + ph) * 18.0
        if 390 < ry < hy - 14:
            ma = int(175 * warm_mix * (0.5 + 0.5 * math.sin(t * 2.2 + ph)))
            d.ellipse((rx_m - mr, ry - mr, rx_m + mr, ry + mr), fill=(*GOLD, ma))


BEATS = [
    BeatSpec(
        id="b01_hook",
        voice_text="为什么痛快哭一场之后，胸口真的会突然变轻？其实切洋葱和委屈流的泪，根本不是同一种水。",
        caption_lines=["切洋葱和委屈流的泪", "化学成分完全不同"],
        highlights=["完全不同"],
        pause_after=0.35,
    ),
    BeatSpec(
        id="b02_three",
        voice_text="人类有三种眼泪：润眼的基础泪、排异的反射泪，以及唯有情绪触发的情绪泪。",
        caption_lines=["人类其实有三种眼泪", "只有情绪泪独一无二"],
        highlights=["三种眼泪", "情绪泪"],
        pause_after=0.35,
        sfx="pulse",
        sfx_offset=0.05,
    ),
    BeatSpec(
        id="b03_frey",
        voice_text="1981 年生物化学家弗雷发现，情绪眼泪里的蛋白质，竟然比洋葱刺激出的反射泪高出百分之二十四。",
        caption_lines=["情绪泪的蛋白质含量", "比反射泪高出 24%"],
        highlights=["高出 24%"],
        pause_after=0.35,
        sfx="snap",
        sfx_offset=0.08,
    ),
    BeatSpec(
        id="b04_crystal",
        voice_text="里面藏着与压力相关的荷尔蒙和天然镇痛物质。放到偏振光显微镜下，每种情绪的泪滴，甚至会结晶出不同的雪花。",
        caption_lines=["在偏振光显微镜下", "每种情绪都有专属结晶"],
        highlights=["专属结晶"],
        pause_after=0.40,
    ),
    BeatSpec(
        id="b05_adult",
        voice_text="可长大以后，我们学会了在深夜的车里多坐十分钟，把所有的委屈死死咽回去。",
        caption_lines=["可长大后我们总在深夜", "死死忍住不掉眼泪"],
        highlights=["死死忍住"],
        pause_after=0.45,
        sfx="swell",
        sfx_offset=0.05,
    ),
    BeatSpec(
        id="b06_release",
        voice_text="其实流泪从来不是失控的证据，而是身体在你快撑不住时，主动替你卸载重量的温柔机制。",
        caption_lines=["流泪从来不是失控", "是身体在替你卸载重量"],
        highlights=["卸载重量"],
        pause_after=0.42,
    ),
    BeatSpec(
        id="b07_finale",
        voice_text="想哭的时候，就安心哭一场吧。你只是心还柔软，并非软弱。",
        caption_lines=["你只是心还柔软", "并非软弱"],
        highlights=["心还柔软", "并非软弱"],
        pause_after=0.40,
        sfx="chime",
        sfx_offset=2.0,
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
        sunrise_time_fn=lambda timed, dur: timed[4].t0 - 0.15,  # Early warm sunrise right at Beat 5 (~25s)!
        hero_time_fn=lambda timed, dur: timed[6].t0 + 1.8,      # Radiant golden teardrop over dawn ripples
        series_tag="现象背面 · 万物与人生",
        soul_question=["上一次痛快哭完觉得轻松", "是因为什么？"],
        share_hint="转给那个最近一直硬撑、不敢示弱的朋友",
        cover_badge="现象背面 · 人体科学",
        cover_title=("情绪眼泪", "蛋白质多 24%"),
        cover_pill="流泪不是软弱 · 是身体在替你卸载压力",
        short_title="为什么情绪眼泪蛋白质多24%",
        desc_body=(
            "为什么痛快哭一场真的会轻松？切洋葱流的泪和委屈流的泪，在化学成分上根本不是同一种水。\n"
            "• 人类拥有三种眼泪：润眼的基础泪、排异的反射泪，以及人类情感独有的情绪泪\n"
            "• 1981 年生物化学家弗雷发现：情绪泪比反射泪多出约 24% 的蛋白质，携带压力相关荷尔蒙与天然镇痛物质\n"
            "• 在偏振光显微镜下风干结晶，喜极而泣、悲伤与洋葱刺激会长出完全不同的微观雪花\n\n"
            "流泪从来不是失控的证据，而是身体主动替你卸载压力的温柔机制。你只是心还柔软，并非软弱。\n\n"
            "👉 转给那个最近一直硬撑、不敢示弱的朋友\n"
            "💬 上一次让你痛快哭完觉得轻松的瞬间，是什么时候？评论区留一句"
        ),
        tags=["人体科普", "心理学", "情绪和解", "认知觉醒", "冷知识"],
        pinned_comment=(
            "💬 说实话，成年之后你上一次真正痛快哭出来，大概是什么时候？\n"
            "1. 最近一个月，在车里或被窝里悄悄哭过\n"
            "2. 已经记不清多久没好好哭一场了\n"
            "3. 哭完确实觉得胸口轻了很多\n"
            "评论区留个数字，允许自己柔软一点。"
        ),
        followup_comment="💡 1981 年弗雷博士最初做这个实验时，让受试者分别切洋葱和看催泪电影收集眼泪对比，才第一次用化学数据证明「情绪泪」真的在排压。",
        originality_md=(
            "# 原创度与科学依据说明：tears-three-types-24pct（v3 10x 升级版）\n\n"
            "- 核心科学锚点：William H. Frey II (1981) St. Paul-Ramsey Medical Center 眼泪生化成分研究（情绪泪较反射泪蛋白含量高约 24%）；Rose-Lynn Fisher 偏振光显微镜泪滴结晶摄影研究。\n"
            "- 视觉与音频：100% 原生 3:4 程序化 3D 光影折射泪滴、实验室天平、偏振光显微镜结晶雪花与晨光水波动画；CC-BY 4.0 实录钢琴弦乐 + 原创磁性人声旁白。\n"
            "- 规格校验：1080×1440 30fps，提前情绪日出转折，尾帧居中安全区互动卡。\n"
        ),
        voice="zh-CN-YunyangNeural",
        rate="+4%",
        pitch="-3Hz",
        tail_hold_sec=4.3,
        cover_genre="bio",
        cover_template="S02_cream_note",
    )
    print("RENDERED_V3_TEARS:", res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
