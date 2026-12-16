#!/opt/homebrew/bin/python3.13
"""
Standalone Cinematic Essay Renderer (WeChat Channels):
《别眨眼：黑豹的“假静止”视错觉》(panther-freeze-illusion)

Spec: 1280x720 (16:9), 30fps, 52.0s, H.264/AAC 48kHz stereo, Pure Chinese + ASCII numbers/units.
Outputs:
  - out/panther-freeze-illusion/panther-freeze-illusion_silent.mp4 (0 audio streams)
  - out/panther-freeze-illusion/panther-freeze-illusion.mp4 (with custom unflattened procedural score)
  - out/panther-freeze-illusion/cover_16x9.png, cover_shipinhao_3x4.png, cover_shipinhao_6x7.png, cover_3x4.png, cover.png
  - out/panther-freeze-illusion/push.txt
"""

from __future__ import annotations

import math
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path("/Users/USER/project/leo-studio")
sys.path.insert(0, str(ROOT / "episodes"))

from _cinematic_essay_lib import (  # noqa: E402
    BG_DAWN,
    BG_NIGHT,
    CORAL,
    FONT_COVER_PATH,
    FONT_ZH_PATH,
    FPS,
    GOLD,
    H,
    SILVER,
    TEAL,
    W,
    WARM_SUB,
    WHITE,
    build_seamless_covers,
    clamp,
    draw_highlighted_zh,
    draw_pure_zh_captions,
    draw_split_hook_chrome,
    ease_io,
    ease_out,
    font,
    lerp,
    lerp_rgb,
)

SLUG = "panther-freeze-illusion"
DURATION = 52.0
EP_DIR = ROOT / "episodes" / SLUG
OUT_DIR = ROOT / "out" / SLUG

_RNG = np.random.default_rng(20261214)

STARS = [
    (
        float(_RNG.uniform(24, W - 24)),
        float(_RNG.uniform(20, H * 0.58)),
        float(_RNG.uniform(1.0, 2.2)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.42, 1.0)),
    )
    for _ in range(96)
]

SPARKS = [
    (
        float(_RNG.uniform(-0.85, 0.95)),
        float(_RNG.uniform(-0.75, 0.55)),
        float(_RNG.uniform(120.0, 480.0)),
        float(_RNG.uniform(1.8, 4.5)),
        float(_RNG.uniform(0.5, 1.0)),
    )
    for _ in range(36)
]

DAWN_DUST = [
    (
        float(_RNG.uniform(40, W - 40)),
        float(_RNG.uniform(140, H - 60)),
        float(_RNG.uniform(1.4, 3.4)),
        float(_RNG.uniform(10.0, 28.0)),
        float(_RNG.uniform(0.0, 6.28)),
    )
    for _ in range(42)
]

GRASS_BLADES = [
    (
        float(x),
        float(_RNG.uniform(22.0, 64.0)),
        float(_RNG.uniform(-22.0, 22.0)),
        float(_RNG.uniform(2.5, 5.2)),
    )
    for x in np.linspace(30, W - 30, 46)
]

CAPTIONS: list[tuple[float, float, str, list[str], str]] = [
    (2.15, 5.4, "你以为视频卡了？其实是大脑被骗了", ["大脑被骗了"], ""),
    (5.4, 11.2, "人眼和猎物的视网膜，天生只追踪变化", ["追踪变化"], "面对绝对静止的物体，神经信号会在 2 秒内急速衰减"),
    (11.2, 17.0, "在生物学里，这叫视觉神经适应", ["神经适应"], "只要完全不动，大脑就会把危险当成背景自动忽略"),
    (17.0, 22.8, "黑豹潜伏时把速度压到绝对的零", ["绝对的零"], "把猎物的视觉警戒降到最低，再瞬间引爆全部动能"),
    (22.8, 28.5, "人脑处理视觉信号，天生有约 0.1 秒延迟", ["0.1 秒延迟"], "等你发现它动了，其实它已经在扑向你的路上"),
    (28.5, 33.5, "刚才那两秒，你的大脑也落入了同样陷阱", ["同样陷阱"], "画面一停，大脑立刻惯性判定为卡顿，防备瞬间松懈"),
    (33.5, 38.5, "下一秒的突然爆发，制造了极强的预测误差", ["预测误差"], "顶级电影与自然界猎手，都在用静默替高潮蓄力"),
    (38.5, 45.2, "真正厉害的发力，往往始于不动声色的蓄势", ["不动声色的蓄势"], "看似停在原地的时刻，其实是在把能量攒到极致"),
    (45.2, 51.5, "别怕自己暂时静止，把力量攒够", ["把力量攒够"], "下一秒，自然会惊艳破局"),
]


# ---------------------------------------------------------------------------
# Glyph Verification Helper
# ---------------------------------------------------------------------------
def verify_font_glyphs() -> None:
    """Verify every character used in video rendering exists in AlibabaPuHuiTi-Heavy.ttf."""
    from fontTools.ttLib import TTFont

    texts = [
        "别眨眼",
        "画面没有卡住",
        "动态靠近",
        "一眼被发现",
        "猎物视觉神经瞬间拉响警报",
        "0帧假静止",
        "视觉盲区",
        "大脑自动忽略",
        "绝对静止约2秒 · 轮廓逐渐隐身",
        "运动信号 94%",
        "静止信号 12%",
        "运动信号：94%",
        "静止信号：12%",
        "静止目标：神经信号急速衰减",
        "大脑视觉延迟：约 0.1 秒",
        "猫科瞬时爆发：0.3 秒",
        "速度",
        "时间",
        "大脑预期：静止延续",
        "实际刺激：突发跃迁",
        "预测误差爆发",
        "对比",
    ]
    for _, _, zh, _, sub in CAPTIONS:
        texts.append(zh)
        texts.append(sub)

    tt = TTFont(FONT_ZH_PATH)
    cmap = tt.getBestCmap()
    missing = set()
    for s in texts:
        for ch in s:
            if ord(ch) not in cmap:
                missing.add(ch)
    if missing:
        raise RuntimeError(f"Missing glyphs in AlibabaPuHuiTi-Heavy.ttf: {sorted(missing)}")


# ---------------------------------------------------------------------------
# Geometry & Glow Helpers
# ---------------------------------------------------------------------------
def _catmull_rom(pts: list[tuple[float, float]], steps_per_seg: int = 8) -> list[tuple[float, float]]:
    if len(pts) < 4:
        return pts
    res: list[tuple[float, float]] = []
    ext = [pts[0]] + list(pts) + [pts[-1]]
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for s in range(steps_per_seg):
            u = s / float(steps_per_seg)
            u2 = u * u
            u3 = u2 * u
            x = 0.5 * (
                (2.0 * p1[0])
                + (-p0[0] + p2[0]) * u
                + (2.0 * p0[0] - 5.0 * p1[0] + 4.0 * p2[0] - p3[0]) * u2
                + (-p0[0] + 3.0 * p1[0] - 3.0 * p2[0] + p3[0]) * u3
            )
            y = 0.5 * (
                (2.0 * p1[1])
                + (-p0[1] + p2[1]) * u
                + (2.0 * p0[1] - 5.0 * p1[1] + 4.0 * p2[1] - p3[1]) * u2
                + (-p0[1] + 3.0 * p1[1] - 3.0 * p2[1] + p3[1]) * u3
            )
            res.append((x, y))
    res.append(ext[-2])
    return res


def _draw_glow_circle(
    overlay: Image.Image,
    cx: float,
    cy: float,
    radius: float,
    color: tuple[int, int, int],
    alpha: int,
) -> None:
    if alpha <= 2 or radius <= 1:
        return
    r = int(radius)
    size = r * 2 + 4
    patch = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pd = ImageDraw.Draw(patch, "RGBA")
    for k in range(5, 0, -1):
        rk = max(1, int(r * k / 5.0))
        ak = int(alpha * (1.0 - (k - 1) / 5.0) * 0.44)
        pd.ellipse((r + 2 - rk, r + 2 - rk, r + 2 + rk, r + 2 + rk), fill=(*color, ak))
    patch = patch.filter(ImageFilter.GaussianBlur(radius=max(2, r // 5)))
    overlay.alpha_composite(patch, (int(cx - r - 2), int(cy - r - 2)))


def _draw_dashed_poly(
    d: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    color: tuple[int, int, int, int],
    width: int = 2,
    dash_on: int = 2,
    dash_off: int = 2,
) -> None:
    step = dash_on + dash_off
    for i in range(0, len(pts) - 1, step):
        seg = pts[i : min(len(pts), i + dash_on + 1)]
        if len(seg) >= 2:
            d.line(seg, fill=color, width=width)


def _draw_tracking_bracket(
    d: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    half: float,
    color: tuple[int, int, int],
    alpha: int,
    width: int = 3,
    arm: float = 11.0,
) -> None:
    if alpha <= 2:
        return
    c = (*color, alpha)
    x0, y0, x1, y1 = cx - half, cy - half, cx + half, cy + half
    # 4 corner brackets
    d.line([(x0, y0 + arm), (x0, y0), (x0 + arm, y0)], fill=c, width=width)
    d.line([(x1 - arm, y0), (x1, y0), (x1, y0 + arm)], fill=c, width=width)
    d.line([(x0, y1 - arm), (x0, y1), (x0 + arm, y1)], fill=c, width=width)
    d.line([(x1 - arm, y1), (x1, y1), (x1, y1 - arm)], fill=c, width=width)


# ---------------------------------------------------------------------------
# Organic Black Panther Silhouettes (Crouching, Leaping, Perched)
# ---------------------------------------------------------------------------
def _crouching_panther_points(cx: float, cy: float, scale: float) -> tuple[list[tuple[float, float]], list[tuple[float, float]], list[tuple[float, float]], tuple[float, float], tuple[float, float]]:
    """Return body polygon, arched spine rim, tucked tail polyline, and left/right eye centers."""
    # Sleek crouching feline facing front-slightly-forward with low head & arched back
    raw_body = [
        (-138, 42),   # rear paw tip
        (-112, 22),   # rear lower leg
        (-118, -14),  # muscular haunch rear
        (-78, -56),   # high arched lower back
        (-18, -68),   # peak shoulder/spine arch
        (46, -54),    # lowered muscular shoulder
        (76, -68),    # neck/head crown
        (82, -84),    # left ear tip
        (92, -70),    # forehead between ears
        (106, -84),   # right ear tip
        (114, -64),   # cheek/brow
        (124, -42),   # muzzle/chin
        (112, -26),   # jaw under-curve
        (90, -24),    # throat
        (96, 18),     # front crouched elbow
        (124, 44),    # front paw forward
        (72, 46),     # front paw base
        (58, 18),     # chest underbelly
        (4, 16),      # taut belly
        (-54, 24),    # flank
        (-86, 46),    # hind foot
    ]
    body_pts = _catmull_rom([(cx + x * scale, cy + y * scale) for x, y in raw_body], steps_per_seg=6)

    rim_pts = _catmull_rom(
        [(cx + x * scale, cy + y * scale) for x, y in [(-114, -18), (-78, -56), (-18, -68), (46, -54), (76, -68), (92, -70), (114, -64)]],
        steps_per_seg=6,
    )
    tail_pts = _catmull_rom(
        [(cx + x * scale, cy + y * scale) for x, y in [(-112, -16), (-152, 4), (-184, 34), (-212, 38), (-230, 26)]],
        steps_per_seg=6,
    )
    eye_l = (cx + 91 * scale, cy - 52 * scale)
    eye_r = (cx + 109 * scale, cy - 52 * scale)
    return body_pts, rim_pts, tail_pts, eye_l, eye_r


def _draw_crouching_panther(
    overlay: Image.Image,
    d: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    scale: float,
    body_alpha: int = 255,
    rim_alpha: int = 180,
    eye_intensity: float = 1.0,
    dashed_only: bool = False,
    rim_col: tuple[int, int, int] = SILVER,
) -> None:
    body_pts, rim_pts, tail_pts, eye_l, eye_r = _crouching_panther_points(cx, cy, scale)

    if dashed_only:
        _draw_dashed_poly(d, body_pts + [body_pts[0]], (*TEAL, rim_alpha), width=2, dash_on=2, dash_off=3)
        _draw_dashed_poly(d, tail_pts, (*TEAL, int(rim_alpha * 0.8)), width=3, dash_on=2, dash_off=3)
        return

    if body_alpha > 4:
        # Subtle shadow under belly
        d.ellipse((cx - 148 * scale, cy + 34 * scale, cx + 132 * scale, cy + 56 * scale), fill=(2, 4, 9, int(body_alpha * 0.72)))
        # Tail
        d.line(tail_pts, fill=(8, 12, 20, body_alpha), width=max(4, int(13 * scale)))
        # Sleek matte-black panther body
        d.polygon(body_pts, fill=(7, 10, 18, body_alpha))
        if rim_alpha > 2:
            d.line(rim_pts, fill=(*rim_col, rim_alpha), width=max(2, int(2.4 * scale)))

    # Glowing amber-gold staring eyes
    if eye_intensity > 0.03:
        ea = int(clamp(eye_intensity) * 255)
        er = max(2.2, 5.2 * scale)
        for ex, ey in (eye_l, eye_r):
            _draw_glow_circle(overlay, ex, ey, 22 * scale * (0.7 + 0.5 * eye_intensity), (255, 178, 52), int(ea * 0.78))
            d.ellipse((ex - er * 1.25, ey - er * 0.85, ex + er * 1.25, ey + er * 0.85), fill=(255, 204, 72, ea))
            # Sharp vertical feline pupil slit
            d.ellipse((ex - er * 0.30, ey - er * 0.72, ex + er * 0.30, ey + er * 0.72), fill=(12, 8, 6, ea))
            # Tiny specular catchlight
            d.ellipse((ex - er * 0.45, ey - er * 0.45, ex - er * 0.10, ey - er * 0.10), fill=(255, 248, 220, int(ea * 0.9)))


def _draw_leaping_panther(
    overlay: Image.Image,
    d: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    scale: float,
    angle_deg: float,
    body_alpha: int,
    rim_col: tuple[int, int, int] = GOLD,
    rim_alpha: int = 220,
    with_eyes: bool = True,
) -> None:
    """Extended mid-air feline leap silhouette rotated by angle_deg."""
    if body_alpha <= 3:
        return
    rad = math.radians(angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def xf(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [(cx + (x * ca - y * sa) * scale, cy + (x * sa + y * ca) * scale) for x, y in pts]

    raw_body = [
        (-134, 24),   # stretched hind leg kick
        (-96, 2),
        (-54, -26),   # taut lower back
        (10, -34),    # stretched torso
        (68, -28),    # shoulder
        (98, -42),    # ear
        (114, -30),   # brow
        (134, -14),   # muzzle
        (116, 0),     # jaw
        (92, 4),      # throat
        (146, 24),    # outstretched forepaws reaching forward
        (138, 36),
        (82, 16),     # chest
        (20, 6),      # slim waist
        (-48, 8),
        (-120, 38),   # trailing hind paw
    ]
    body_pts = _catmull_rom(xf(raw_body), steps_per_seg=5)
    rim_pts = _catmull_rom(xf([(-96, 2), (-54, -26), (10, -34), (68, -28), (98, -42), (114, -30), (134, -14)]), steps_per_seg=5)
    tail_pts = _catmull_rom(xf([(-72, -10), (-124, -18), (-174, -4), (-212, 18)]), steps_per_seg=5)

    d.line(tail_pts, fill=(10, 14, 22, body_alpha), width=max(3, int(11 * scale)))
    d.polygon(body_pts, fill=(8, 11, 19, body_alpha))
    if rim_alpha > 4:
        d.line(rim_pts, fill=(*rim_col, rim_alpha), width=max(2, int(2.8 * scale)))

    if with_eyes:
        ex, ey = xf([(114, -20)])[0]
        _draw_glow_circle(overlay, ex, ey, 16 * scale, GOLD, int(body_alpha * 0.85))
        d.ellipse((ex - 4 * scale, ey - 3 * scale, ex + 4 * scale, ey + 3 * scale), fill=(255, 220, 105, body_alpha))


def _draw_perched_panther(
    overlay: Image.Image,
    d: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    scale: float,
    warm_mix: float,
    alpha: int = 255,
) -> None:
    """Calm, powerful black panther silhouette perched on mountain ridge at dawn."""
    if alpha <= 3:
        return
    raw_body = [
        (-56, 8),     # hind haunch base on rock
        (-62, -32),   # curved haunch
        (-36, -78),   # strong upper back
        (4, -110),    # shoulder crest
        (26, -138),   # neck back
        (22, -158),   # rear ear tip
        (36, -146),   # crown
        (46, -158),   # front ear tip
        (56, -136),   # forehead/muzzle facing sunrise
        (68, -122),   # nose
        (56, -108),   # chin
        (40, -100),   # chest
        (44, -52),    # straight foreleg
        (50, 8),      # front paw on ridge
        (24, 10),     # front paw back
        (16, -48),    # inner foreleg
        (-12, -46),   # belly
        (-16, 8),     # hind paw
    ]
    body_pts = _catmull_rom([(cx + x * scale, cy + y * scale) for x, y in raw_body], steps_per_seg=6)
    rim_pts = _catmull_rom(
        [(cx + x * scale, cy + y * scale) for x, y in [(4, -110), (26, -138), (46, -158), (56, -136), (68, -122), (56, -108), (40, -100), (44, -52)]],
        steps_per_seg=6,
    )
    tail_pts = _catmull_rom(
        [(cx + x * scale, cy + y * scale) for x, y in [(-54, -18), (-88, 12), (-106, 48), (-84, 72), (-52, 66)]],
        steps_per_seg=6,
    )

    body_col = lerp_rgb((8, 11, 18), (16, 11, 10), warm_mix)
    rim_col = lerp_rgb(SILVER, GOLD, clamp(0.35 + 0.65 * warm_mix))
    d.line(tail_pts, fill=(*body_col, alpha), width=max(4, int(11 * scale)))
    d.polygon(body_pts, fill=(*body_col, alpha))
    d.line(rim_pts, fill=(*rim_col, int(alpha * (0.45 + 0.55 * warm_mix))), width=max(2, int(2.6 * scale)))

    ex, ey = cx + 52 * scale, cy - 130 * scale
    _draw_glow_circle(overlay, ex, ey, 14 * scale, GOLD, int(alpha * 0.72))
    d.ellipse((ex - 3.6 * scale, ey - 2.6 * scale, ex + 3.6 * scale, ey + 2.6 * scale), fill=(255, 218, 96, alpha))


# ---------------------------------------------------------------------------
# Scene Renderers
# ---------------------------------------------------------------------------
def _draw_grass_and_brackets(d: ImageDraw.ImageDraw, frozen: bool, t: float, alpha: int = 255) -> None:
    """Subtle night grass silhouette along bottom + thin camera focus corner brackets."""
    if alpha <= 3:
        return
    # Dark horizon grass bank
    d.rectangle((0, H - 44, W, H), fill=(4, 7, 13, alpha))
    for bx, bh, lean, bw in GRASS_BLADES:
        sway = 0.0 if frozen else math.sin(t * 1.9 + bx * 0.03) * 5.0
        tip_x = bx + lean + sway
        tip_y = H - 36 - bh
        pts = _catmull_rom([(bx - bw, H - 30), (bx + lean * 0.35, H - 36 - bh * 0.55), (tip_x, tip_y), (bx + bw * 0.6, H - 30)], steps_per_seg=4)
        d.polygon(pts, fill=(5, 9, 16, alpha))

    # Thin camera focus corner brackets around the lurking panther
    b_col = (*SILVER, int(alpha * 0.42))
    bx0, by0, bx1, by1 = 230, 175, 1050, 615
    arm = 32
    d.line([(bx0, by0 + arm), (bx0, by0), (bx0 + arm, by0)], fill=b_col, width=2)
    d.line([(bx1 - arm, by0), (bx1, by0), (bx1, by0 + arm)], fill=b_col, width=2)
    d.line([(bx0, by1 - arm), (bx0, by1), (bx0 + arm, by1)], fill=b_col, width=2)
    d.line([(bx1 - arm, by1), (bx1, by1), (bx1, by1 - arm)], fill=b_col, width=2)
    # Minimalist center focus cross
    cx, cy = 640, 415
    d.line([(cx - 12, cy), (cx - 4, cy)], fill=(*GOLD, int(alpha * 0.35)), width=1)
    d.line([(cx + 4, cy), (cx + 12, cy)], fill=(*GOLD, int(alpha * 0.35)), width=1)
    d.line([(cx, cy - 12), (cx, cy - 4)], fill=(*GOLD, int(alpha * 0.35)), width=1)
    d.line([(cx, cy + 4), (cx, cy + 12)], fill=(*GOLD, int(alpha * 0.35)), width=1)


def _draw_act1_frozen_hook(overlay: Image.Image, d: ImageDraw.ImageDraw, with_captions: bool) -> None:
    """Frames 0..64 (0.0s-2.15s): ZERO motion! Instant crisp frozen scene."""
    _draw_grass_and_brackets(d, frozen=True, t=0.0, alpha=255)
    # Subtle static dim floor glow under panther
    _draw_glow_circle(overlay, 640, 480, 220, (24, 42, 72), 85)
    _draw_crouching_panther(
        overlay,
        d,
        cx=622,
        cy=455,
        scale=1.55,
        body_alpha=255,
        rim_alpha=155,
        eye_intensity=1.0,
        rim_col=SILVER,
    )
    if with_captions:
        draw_highlighted_zh(d, "别眨眼", ["别眨眼"], 44, size=46, alpha=255)
        fs = font("zh", 22)
        sub = "画面没有卡住"
        sw = d.textlength(sub, font=fs)
        d.text(((W - sw) * 0.5 + 1, 104), sub, font=fs, fill=(0, 0, 0, 120))
        d.text(((W - sw) * 0.5, 103), sub, font=fs, fill=(*SILVER, 230))


def _draw_act1b_burst_and_split(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float) -> None:
    """2.15s-2.85s explosive leap burst -> 2.85s-5.4s split contrast hook."""
    if t < 2.85:
        p = clamp((t - 2.15) / 0.70)
        pe = ease_out(p)
        _draw_grass_and_brackets(d, frozen=False, t=t, alpha=int(255 * (1.0 - p * 0.6)))

        # Expanding shockwave ring from origin of leap
        origin_x, origin_y = 630, 415
        ring_r = 28 + pe * 460
        ring_a = int(245 * (1.0 - p) ** 1.1)
        if ring_a > 4:
            d.ellipse((origin_x - ring_r, origin_y - ring_r, origin_x + ring_r, origin_y + ring_r), outline=(*GOLD, ring_a), width=4)
            r2 = ring_r * 0.68
            d.ellipse((origin_x - r2, origin_y - r2, origin_x + r2, origin_y + r2), outline=(*CORAL, int(ring_a * 0.75)), width=2)

        # Eye flare flash in first 0.18s
        if p < 0.30:
            flare_a = int(220 * (1.0 - p / 0.30))
            _draw_glow_circle(overlay, 765, 374, 85 * (1.0 + p * 3.0), GOLD, flare_a)

        # Flying dust sparks
        for dx, dy, spd, sz, br in SPARKS:
            sx = origin_x + dx * spd * pe
            sy = origin_y + dy * spd * pe
            sa = int(240 * br * (1.0 - p))
            if sa > 5:
                d.line((sx, sy, sx - dx * 26, sy - dy * 26), fill=(*GOLD, sa), width=max(1, int(sz)))

        # Glowing golden motion-blur afterimage ghosts
        for g in range(5):
            gp = clamp(p - (4 - g) * 0.085)
            gx = lerp(520, 965, ease_out(gp))
            gy = lerp(435, 310, ease_out(gp)) - math.sin(gp * math.pi) * 65
            ga = int((45 + g * 26) * (1.0 - p * 0.55))
            _draw_leaping_panther(overlay, d, gx, gy, scale=1.28, angle_deg=-14.0, body_alpha=ga, rim_col=GOLD, rim_alpha=ga, with_eyes=False)

        # Main leaping panther
        px = lerp(540, 1020, pe)
        py = lerp(435, 295, pe) - math.sin(pe * math.pi) * 75
        _draw_glow_circle(overlay, px, py, 110, GOLD, int(115 * (1.0 - p * 0.35)))
        _draw_leaping_panther(overlay, d, px, py, scale=1.35, angle_deg=-14.0, body_alpha=255, rim_col=GOLD, rim_alpha=255, with_eyes=True)
        return

    # 2.85s-5.4s: Smoothly snap into Left-vs-Right split contrast
    fade_in = clamp((t - 2.85) / 0.25)
    split_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(split_ov, "RGBA")
    draw_split_hook_chrome(
        sd,
        left_pill="动态靠近",
        left_val="一眼被发现",
        left_sub="猎物视觉神经瞬间拉响警报",
        right_pill="0帧假静止",
        right_badge="视觉盲区",
        right_val="大脑自动忽略",
        right_sub="绝对静止约2秒 · 轮廓逐渐隐身",
    )

    # Left panel: moving prey/panther dot + red tracking box
    p_sp = clamp((t - 2.85) / 2.55)
    dot_x = lerp(165, 515, p_sp)
    dot_y = 385 + math.sin(t * 4.5) * 28
    for trail_i in range(4):
        tx = dot_x - (trail_i + 1) * 22
        ty = 385 + math.sin((t - (trail_i + 1) * 0.08) * 4.5) * 28
        sd.ellipse((tx - 5, ty - 5, tx + 5, ty + 5), fill=(*CORAL, 140 - trail_i * 30))
    _draw_glow_circle(split_ov, dot_x, dot_y, 26, CORAL, 175)
    sd.ellipse((dot_x - 9, dot_y - 9, dot_x + 9, dot_y + 9), fill=(*CORAL, 255))
    _draw_tracking_bracket(sd, dot_x, dot_y, 32, CORAL, 240, width=3, arm=10)
    sd.text((dot_x - 38, dot_y - 58), "运动锁定", font=font("zh", 19), fill=(*CORAL, 240))

    # Right panel: motionless panther fading into dashed contour over ~2s
    fade_p = clamp((t - 3.0) / 1.9)
    b_alpha = int(lerp(220, 26, ease_io(fade_p)))
    r_alpha = int(lerp(180, 65, ease_io(fade_p)))
    _draw_crouching_panther(split_ov, sd, cx=930, cy=428, scale=0.88, body_alpha=b_alpha, rim_alpha=r_alpha, eye_intensity=lerp(0.95, 0.25, fade_p), rim_col=GOLD)
    if fade_p > 0.35:
        _draw_crouching_panther(split_ov, sd, cx=930, cy=428, scale=0.88, body_alpha=0, rim_alpha=int(160 * fade_p), eye_intensity=0.0, dashed_only=True)

    if fade_in < 0.999:
        arr = np.array(split_ov, dtype=np.float32)
        arr[:, :, 3] *= fade_in
        split_ov = Image.fromarray(arr.astype(np.uint8), "RGBA")
    overlay.alpha_composite(split_ov)


def _draw_act2_retinal_adaptation(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    """5.4s-17.0s: Procedural retinal scan grid + moving bait vs fading motionless panther + live telemetry."""
    if alpha <= 3:
        return
    p2 = clamp((t - 5.4) / 11.6)

    # Subtle retinal grid
    gx0, gy0, gx1, gy1 = 74, 160, 1206, 668
    d.rounded_rectangle((gx0, gy0, gx1, gy1), radius=18, fill=(8, 14, 24, int(alpha * 0.72)), outline=(58, 86, 118, int(alpha * 0.55)), width=2)
    for gx in range(gx0 + 60, gx1, 72):
        d.line((gx, gy0 + 10, gx, gy1 - 10), fill=(48, 78, 108, int(alpha * 0.24)), width=1)
    for gy in range(gy0 + 50, gy1, 64):
        d.line((gx0 + 10, gy, gx1 - 10, gy), fill=(48, 78, 108, int(alpha * 0.24)), width=1)

    # Sweeping vertical retinal scan beam
    scan_x = lerp(gx0 + 24, gx1 - 24, ((t - 5.4) * 0.36) % 1.0)
    d.line((scan_x, gy0 + 8, scan_x, gy1 - 8), fill=(*TEAL, int(alpha * 0.65)), width=3)
    for k in range(1, 7):
        d.line((scan_x - k * 8, gy0 + 12, scan_x - k * 8, gy1 - 12), fill=(*TEAL, int(alpha * (0.30 - k * 0.04))), width=2)

    # Left half: motionless panther dimming into faint dashed contour over first 3s
    dim_p = clamp((t - 5.8) / 3.2)
    panther_a = int(alpha * lerp(0.92, 0.14, ease_io(dim_p)))
    _draw_crouching_panther(
        overlay,
        d,
        cx=345,
        cy=462,
        scale=1.18,
        body_alpha=panther_a,
        rim_alpha=int(alpha * lerp(0.70, 0.18, dim_p)),
        eye_intensity=lerp(0.9, 0.18, dim_p) * (alpha / 255.0),
        rim_col=TEAL,
    )
    _draw_crouching_panther(
        overlay,
        d,
        cx=345,
        cy=462,
        scale=1.18,
        body_alpha=0,
        rim_alpha=int(alpha * lerp(0.25, 0.55, dim_p)),
        eye_intensity=0.0,
        dashed_only=True,
    )
    tag_l = "静止目标：神经信号急速衰减"
    d.rounded_rectangle((175, 250, 515, 290), radius=14, fill=(14, 24, 38, int(alpha * 0.88)), outline=(*TEAL, int(alpha * 0.55)), width=1)
    d.text((345 - d.textlength(tag_l, font=font("zh", 20)) * 0.5, 259), tag_l, font=font("zh", 20), fill=(*SILVER, int(alpha * 0.85)))

    # Right-upper field: moving bait dots triggering bright coral tracking brackets
    baits = [
        (820 + math.sin(t * 1.9) * 145, 315 + math.cos(t * 2.5) * 65),
        (955 + math.cos(t * 2.2 + 1.1) * 120, 395 + math.sin(t * 1.8 + 0.7) * 70),
        (760 + math.sin(t * 2.7 + 2.3) * 95, 455 + math.cos(t * 2.1 + 1.5) * 45),
    ]
    for idx_b, (bx, by) in enumerate(baits):
        _draw_glow_circle(overlay, bx, by, 26, CORAL, int(alpha * 0.65))
        d.ellipse((bx - 8, by - 8, bx + 8, by + 8), fill=(*CORAL, alpha))
        _draw_tracking_bracket(d, bx, by, 28, CORAL, alpha, width=3, arm=9)
        if idx_b == 0:
            lbl = "运动信号 94%"
            d.rounded_rectangle((bx - 76, by - 66, bx + 76, by - 36), radius=12, fill=(36, 16, 20, int(alpha * 0.90)), outline=(*CORAL, alpha), width=2)
            d.text((bx - d.textlength(lbl, font=font("zh", 18)) * 0.5, by - 60), lbl, font=font("zh", 18), fill=(*CORAL, alpha))

    # Label near panther showing 静止信号 12%
    static_val = int(lerp(68, 12, ease_io(dim_p)))
    slbl = f"静止信号 {static_val}%"
    d.rounded_rectangle((268, 535, 428, 568), radius=12, fill=(14, 22, 34, int(alpha * 0.88)), outline=(*TEAL, int(alpha * 0.65)), width=2)
    d.text((348 - d.textlength(slbl, font=font("zh", 19)) * 0.5, 541), slbl, font=font("zh", 19), fill=(*TEAL, alpha))

    # Bottom-right live telemetry box
    d.rounded_rectangle((842, 524, 1184, 646), radius=14, fill=(10, 16, 28, int(alpha * 0.92)), outline=(*GOLD, int(alpha * 0.80)), width=2)
    d.text((866, 540), "运动信号：94%", font=font("zh", 23), fill=(*CORAL, alpha))
    d.rounded_rectangle((1052, 548, 1164, 564), radius=6, fill=(32, 40, 56, alpha))
    d.rounded_rectangle((1052, 548, 1052 + int(112 * 0.94), 564), radius=6, fill=(*CORAL, alpha))

    d.text((866, 590), f"静止信号：{static_val}%", font=font("zh", 23), fill=(*TEAL, alpha))
    d.rounded_rectangle((1052, 598, 1164, 614), radius=6, fill=(32, 40, 56, alpha))
    d.rounded_rectangle((1052, 598, 1052 + max(8, int(112 * (static_val / 100.0))), 614), radius=6, fill=(*TEAL, alpha))


def _draw_act3_feline_physics(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    """17.0s-28.5s: 0.3s explosive strike vs 0.1s brain latency physics chart + sleek leap diagram."""
    if alpha <= 3:
        return
    p3 = clamp((t - 17.0) / 11.5)

    # Top trajectory panel: coiled crouch -> explosive leap
    d.rounded_rectangle((86, 158, 1194, 344), radius=16, fill=(10, 16, 28, int(alpha * 0.76)), outline=(68, 86, 114, int(alpha * 0.55)), width=2)
    _draw_crouching_panther(overlay, d, cx=240, cy=278, scale=0.68, body_alpha=int(alpha * 0.52), rim_alpha=int(alpha * 0.55), eye_intensity=0.6 * (alpha / 255.0), rim_col=SILVER)

    leap_prog = ease_out(clamp((p3 - 0.12) / 0.55))
    arc_pts = []
    for k in range(28):
        u = k / 27.0
        if u > leap_prog:
            break
        ax = lerp(340, 960, u)
        ay = 290 - math.sin(u * math.pi) * 90
        arc_pts.append((ax, ay))
    if len(arc_pts) >= 2:
        d.line(arc_pts, fill=(*GOLD, int(alpha * 0.85)), width=4)
    if leap_prog > 0.02:
        lx = lerp(360, 955, leap_prog)
        ly = 278 - math.sin(leap_prog * math.pi) * 86
        _draw_glow_circle(overlay, lx, ly, 60, GOLD, int(alpha * 0.45))
        _draw_leaping_panther(overlay, d, lx, ly, scale=0.76, angle_deg=-10.0 * (1.0 - leap_prog), body_alpha=alpha, rim_col=GOLD, rim_alpha=alpha)

    # Bottom main chart: Velocity-Time physics curve
    cx0, cy0, cx1, cy1 = 86, 366, 1194, 666
    d.rounded_rectangle((cx0, cy0, cx1, cy1), radius=16, fill=(10, 16, 28, int(alpha * 0.88)), outline=(*GOLD, int(alpha * 0.55)), width=2)

    ax_x0, ax_x1 = 165, 1130
    ax_y_zero = 602
    ax_y_top = 412
    # Axes
    d.line((ax_x0, ax_y_zero, ax_x1, ax_y_zero), fill=(110, 130, 158, int(alpha * 0.8)), width=2)
    d.line((ax_x0, ax_y_zero, ax_x0, ax_y_top - 12), fill=(110, 130, 158, int(alpha * 0.8)), width=2)
    d.text((104, 412), "速度", font=font("zh", 22), fill=(*SILVER, alpha))
    d.text((1095, 616), "时间", font=font("zh", 22), fill=(*SILVER, alpha))

    # Strike onset at x_strike = 560; 0.1s brain latency window = 560..675; 0.3s strike window = 560..895
    x_strike = 560
    x_lat_end = 675
    x_burst_end = 895

    # Highlighted latency & strike windows
    win_a = int(alpha * clamp((p3 - 0.15) / 0.25))
    if win_a > 4:
        # Coral latency band (0.1s)
        d.rectangle((x_strike, ax_y_top, x_lat_end, ax_y_zero), fill=(*CORAL, int(win_a * 0.22)))
        d.line((x_lat_end, ax_y_top, x_lat_end, ax_y_zero), fill=(*CORAL, int(win_a * 0.85)), width=2)
        # Golden burst band (0.3s)
        d.rectangle((x_lat_end, ax_y_top, x_burst_end, ax_y_zero), fill=(*GOLD, int(win_a * 0.14)))
        d.line((x_burst_end, ax_y_top, x_burst_end, ax_y_zero), fill=(*GOLD, int(win_a * 0.78)), width=2)

        # Callout pills
        lbl_lat = "大脑视觉延迟：约 0.1 秒"
        d.rounded_rectangle((440, 384, 718, 424), radius=14, fill=(38, 16, 22, int(win_a * 0.94)), outline=(*CORAL, win_a), width=2)
        d.text((579 - d.textlength(lbl_lat, font=font("zh", 20)) * 0.5, 392), lbl_lat, font=font("zh", 20), fill=(*CORAL, win_a))

        lbl_bst = "猫科瞬时爆发：0.3 秒"
        d.rounded_rectangle((748, 384, 1020, 424), radius=14, fill=(34, 26, 12, int(win_a * 0.94)), outline=(*GOLD, win_a), width=2)
        d.text((884 - d.textlength(lbl_bst, font=font("zh", 20)) * 0.5, 392), lbl_bst, font=font("zh", 20), fill=(*GOLD, win_a))

    # Velocity curve: completely flat zero up to x_strike, then sudden vertical spike!
    curve_pts = []
    sweep_x = lerp(ax_x0, ax_x1 - 20, ease_io(clamp(p3 * 1.15)))
    for px in range(ax_x0, int(sweep_x), 4):
        if px <= x_strike:
            vy = ax_y_zero - 2
        else:
            u = (px - x_strike) / float(x_burst_end - x_strike)
            if u <= 0.18:
                # Near-vertical explosive acceleration spike
                vy = lerp(ax_y_zero - 2, ax_y_top + 18, ease_out(u / 0.18))
            elif u <= 1.0:
                # High sustained kinetic peak
                vy = ax_y_top + 18 + 18 * ((u - 0.18) ** 1.3)
            else:
                vy = lerp(ax_y_top + 36, ax_y_zero - 36, clamp((px - x_burst_end) / 190.0))
        curve_pts.append((px, vy))

    # Flat zero portion in TEAL, explosive portion in GOLD
    flat_pts = [pt for pt in curve_pts if pt[0] <= x_strike]
    spike_pts = [pt for pt in curve_pts if pt[0] >= x_strike]
    if len(flat_pts) >= 2:
        d.line(flat_pts, fill=(*TEAL, alpha), width=5)
    if len(spike_pts) >= 2:
        d.line(spike_pts, fill=(*GOLD, alpha), width=6)
        tip_x, tip_y = spike_pts[-1]
        _draw_glow_circle(overlay, tip_x, tip_y, 26, GOLD, int(alpha * 0.85))
        d.ellipse((tip_x - 6, tip_y - 6, tip_x + 6, tip_y + 6), fill=(255, 244, 200, alpha))


def _draw_act4_prediction_error(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    """28.5s-38.5s: Steady dashed cyan brain prediction wave diverging sharply from golden impulse spike."""
    if alpha <= 3:
        return
    p4 = clamp((t - 28.5) / 10.0)

    cx0, cy0, cx1, cy1 = 82, 168, 1198, 654
    d.rounded_rectangle((cx0, cy0, cx1, cy1), radius=18, fill=(9, 15, 26, int(alpha * 0.86)), outline=(76, 98, 130, int(alpha * 0.60)), width=2)

    mid_y = 468
    x_start, x_end = 138, 1142
    x_div = 560  # divergence point

    # Subtle baseline grid
    for gy in (260, 364, mid_y, 572):
        d.line((x_start, gy, x_end, gy), fill=(48, 68, 98, int(alpha * 0.30)), width=1)

    # 1) Brain prediction wave (steady dashed cyan line)
    pred_pts = []
    for x in range(x_start, x_end, 4):
        py = mid_y + math.sin((x - x_start) * 0.024 - t * 2.2) * 8.0
        pred_pts.append((float(x), py))
    _draw_dashed_poly(d, pred_pts, (*TEAL, int(alpha * 0.90)), width=4, dash_on=3, dash_off=3)

    # 2) Actual stimulus impulse wave (follows prediction, then explodes into golden spike!)
    sweep = lerp(x_start + 80, x_end, ease_io(clamp(p4 * 1.15)))
    act_pts = []
    for x in range(x_start, int(sweep), 3):
        if x < x_div:
            ay = mid_y + math.sin((x - x_start) * 0.024 - t * 2.2) * 8.0
        else:
            dx = (x - x_div) / 55.0
            spike = math.exp(-((dx - 1.15) ** 2) * 2.4) * 238.0
            ring_tail = math.sin((x - x_div) * 0.055) * math.exp(-(x - x_div) / 220.0) * 38.0
            ay = mid_y - spike - ring_tail
        act_pts.append((float(x), ay))

    if len(act_pts) >= 2:
        d.line(act_pts, fill=(*GOLD, alpha), width=5)
        hx, hy = act_pts[-1]
        _draw_glow_circle(overlay, hx, hy, 28, GOLD, int(alpha * 0.85))
        d.ellipse((hx - 6, hy - 6, hx + 6, hy + 6), fill=(255, 245, 210, alpha))

    # Concentric resonance rings from divergence / spike peak
    peak_x, peak_y = x_div + 62, mid_y - 220
    if sweep > peak_x:
        for k in range(3):
            rp = ((t * 0.95 + k * 0.33) % 1.0)
            rr = 16 + rp * 185
            ra = int(alpha * (1.0 - rp) * 0.72)
            col = GOLD if k % 2 == 0 else CORAL
            d.ellipse((peak_x - rr, peak_y - rr, peak_x + rr, peak_y + rr), outline=(*col, ra), width=3)

    # Gap shading between prediction & actual spike
    if sweep > x_div + 10:
        d.line((peak_x, peak_y + 12, peak_x, mid_y - 12), fill=(*CORAL, int(alpha * 0.85)), width=3)
        lbl_err = "预测误差爆发"
        d.rounded_rectangle((peak_x + 28, 232, peak_x + 210, 274), radius=14, fill=(38, 16, 20, int(alpha * 0.92)), outline=(*CORAL, alpha), width=2)
        d.text((peak_x + 119 - d.textlength(lbl_err, font=font("zh", 21)) * 0.5, 241), lbl_err, font=font("zh", 21), fill=(*CORAL, alpha))

    # Legend pills
    d.rounded_rectangle((146, 558, 396, 600), radius=14, fill=(14, 28, 40, int(alpha * 0.90)), outline=(*TEAL, alpha), width=2)
    t1 = "大脑预期：静止延续"
    d.text((271 - d.textlength(t1, font=font("zh", 20)) * 0.5, 567), t1, font=font("zh", 20), fill=(*TEAL, alpha))

    d.rounded_rectangle((422, 558, 672, 600), radius=14, fill=(34, 24, 12, int(alpha * 0.90)), outline=(*GOLD, alpha), width=2)
    t2 = "实际刺激：突发跃迁"
    d.text((547 - d.textlength(t2, font=font("zh", 20)) * 0.5, 567), t2, font=font("zh", 20), fill=(*GOLD, alpha))


def _draw_act5_sunrise_panther(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, warm_mix: float, alpha: int) -> None:
    """38.5s-52.0s: Golden sun rising behind mountain ridge + calm powerful perched panther + floating golden dust."""
    if alpha <= 3:
        return
    hy = int(H * 0.68)
    sun_x = W * 0.58
    sun_y = lerp(hy + 75, hy - 55, ease_out(warm_mix))

    if warm_mix > 0.02:
        _draw_glow_circle(overlay, sun_x, sun_y, 310 * warm_mix + 65, (245, 168, 76), int(alpha * 0.72 * warm_mix))
        _draw_glow_circle(overlay, sun_x, sun_y, 145 * warm_mix + 35, (255, 224, 152), int(alpha * 0.88 * warm_mix))
        r_sun = 52 * warm_mix + 18
        d.ellipse((sun_x - r_sun, sun_y - r_sun, sun_x + r_sun, sun_y + r_sun), fill=(255, 238, 192, int(alpha * warm_mix)))

    # Far layered mountain range
    far_col = lerp_rgb((12, 19, 34), (58, 34, 26), warm_mix)
    far_ridge = [(0, H), (0, hy + 18), (190, hy - 22), (390, hy + 16), (630, hy - 34), (860, hy + 12), (1080, hy - 26), (W, hy + 8), (W, H)]
    d.polygon(far_ridge, fill=(*far_col, alpha))

    # Foreground rocky ridge where panther perches calmly
    near_col = lerp_rgb((6, 10, 18), (18, 12, 11), warm_mix)
    near_ridge = [
        (0, H),
        (0, hy + 88),
        (240, hy + 56),
        (480, hy + 18),
        (690, hy + 12),
        (830, hy + 52),
        (1060, hy + 82),
        (W, hy + 72),
        (W, H),
    ]
    d.polygon(near_ridge, fill=(*near_col, alpha))
    d.line(
        [(0, hy + 88), (240, hy + 56), (480, hy + 18), (690, hy + 12), (830, hy + 52), (1060, hy + 82), (W, hy + 72)],
        fill=(*GOLD, int(alpha * (0.28 + 0.65 * warm_mix))),
        width=2,
    )

    # Calm powerful panther silhouette perched on the ridge overlooking the sunrise
    _draw_perched_panther(overlay, d, cx=602, cy=hy + 14, scale=1.35, warm_mix=warm_mix, alpha=alpha)

    # Floating golden dust particles
    for dx, dy, dr, spd, ph in DAWN_DUST:
        px = (dx + math.sin(t * 0.7 + ph) * 24.0) % W
        py = (dy - (t - 38.5) * spd) % (H - 80) + 40
        pa = int(alpha * (0.35 + 0.65 * warm_mix) * (0.45 + 0.55 * math.sin(t * 2.2 + ph)))
        if pa > 6:
            d.ellipse((px - dr, py - dr, px + dr, py + dr), fill=(*GOLD, pa))


# ---------------------------------------------------------------------------
# Master Frame Renderer
# ---------------------------------------------------------------------------
def render_frame(idx: int, with_captions: bool = True) -> Image.Image:
    t = idx / float(FPS)
    frozen = idx <= 64  # frames 0..64 (0.0s..2.133s): 100% static frozen frame!
    warm_mix = ease_io(clamp((t - 38.5) / 4.2))

    bg_arr = BG_NIGHT * (1.0 - warm_mix) + BG_DAWN * warm_mix
    img = Image.fromarray(np.clip(bg_arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay, "RGBA")

    # Starfield (completely frozen on frames 0..64, twinkling gently thereafter, fading at dawn)
    star_vis = clamp(1.0 - warm_mix * 0.80)
    for sx, sy, sr, ph, br in STARS:
        tw = 0.78 if frozen else (0.55 + 0.45 * math.sin(t * 2.1 + ph))
        a = int(210 * br * tw * star_vis)
        if a > 8:
            col = GOLD if ph > 4.6 else WHITE
            d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*col, a))

    # Act routing
    if frozen:
        _draw_act1_frozen_hook(overlay, d, with_captions=with_captions)
    elif t < 5.4:
        _draw_act1b_burst_and_split(overlay, d, t)
    elif t < 17.0:
        a = int(255 * min(clamp((t - 5.4) / 0.35), clamp((17.0 - t) / 0.35)))
        _draw_act2_retinal_adaptation(overlay, d, t, a)
    elif t < 28.5:
        a = int(255 * min(clamp((t - 17.0) / 0.35), clamp((28.5 - t) / 0.35)))
        _draw_act3_feline_physics(overlay, d, t, a)
    elif t < 38.5:
        a = int(255 * min(clamp((t - 28.5) / 0.35), clamp((38.5 - t) / 0.35)))
        _draw_act4_prediction_error(overlay, d, t, a)
    else:
        a = int(255 * clamp((t - 38.5) / 0.45))
        _draw_act5_sunrise_panther(overlay, d, t, warm_mix, a)

    # Captions (Act 1 frozen caption is drawn statically inside _draw_act1_frozen_hook;
    # Act 1b caption starts sharply at t=2.15s with no slow fade-in)
    if with_captions and not frozen:
        if 2.15 <= t < 5.4:
            a_cap = int(255 * clamp((5.4 - t) / 0.25))
            draw_highlighted_zh(d, "你以为视频卡了？其实是大脑被骗了", ["大脑被骗了"], 44, size=36, alpha=a_cap)
        else:
            draw_pure_zh_captions(d, CAPTIONS, t, warm_mix)

    img.alpha_composite(overlay)
    rgb = img.convert("RGB")

    # End fade-out ONLY (0.0s..2.15s has NO fade-in!)
    if t > DURATION - 0.85:
        fade_out = clamp((DURATION - t) / 0.85)
        arr = (np.asarray(rgb, dtype=np.float32) * fade_out).astype(np.uint8)
        return Image.fromarray(arr, "RGB")
    return rgb


# ---------------------------------------------------------------------------
# Custom Original Procedural Audio (48kHz Stereo, Natural Unflattened Dynamics)
# ---------------------------------------------------------------------------
def synthesize_panther_score(wav_path: Path, duration: float = DURATION) -> None:
    """
    Synthesize dedicated 52.0s 48kHz stereo score WITHOUT loudnorm flattening:
    - 0.00-2.12s: ultra-quiet 55Hz sub-bass tension hum (-36 dBFS)
    - 2.15s: crisp dramatic low-frequency bass impact + bright metallic transient whoosh
    - 2.30-38.5s: atmospheric minor-key piano + subtle rhythmic pulse + warm pad
    - 38.5-52.0s: warm major-key dawn chord swell + smooth 2.5s fade-out
    True peak kept <= -1.5 dBTP via linear headroom scaling (preserves dynamic range).
    """
    sr = 48000
    n_samples = int(round(duration * sr))
    buf_l = np.zeros(n_samples, dtype=np.float64)
    buf_r = np.zeros(n_samples, dtype=np.float64)
    t_all = np.arange(n_samples, dtype=np.float64) / sr

    def midi_to_hz(m: float) -> float:
        return 440.0 * (2.0 ** ((m - 69.0) / 12.0))

    # 1) 0.00-2.12s: Ultra-quiet 55Hz sub-bass tension hum (-36 dBFS = 0.01585 peak)
    sub_mask = (t_all < 2.14).astype(np.float64)
    sub_env = np.minimum(1.0, t_all / 0.04) * np.where(t_all > 2.08, np.maximum(0.0, (2.14 - t_all) / 0.06), 1.0) * sub_mask
    sub_hum = (0.85 * np.sin(2.0 * math.pi * 55.0 * t_all) + 0.15 * np.sin(2.0 * math.pi * 110.0 * t_all)) * sub_env * 0.015
    buf_l += sub_hum
    buf_r += sub_hum

    # 2) 2.15s: Crisp dramatic low-frequency bass impact + bright metallic transient whoosh
    imp_start = int(2.145 * sr)
    imp_len = int(1.6 * sr)
    i1 = min(n_samples, imp_start + imp_len)
    ti = np.arange(i1 - imp_start, dtype=np.float64) / sr
    # Pitch-dropping sub thump (115Hz -> 38Hz) + punchy click
    f_drop = 38.0 + 82.0 * np.exp(-ti / 0.055)
    phase_drop = 2.0 * math.pi * np.cumsum(f_drop) / sr
    bass_hit = np.sin(phase_drop) * (1.0 - np.exp(-ti / 0.003)) * np.exp(-ti / 0.42) * 0.62
    # Bright metallic transient + air whoosh
    rng_a = np.random.default_rng(777)
    noise = rng_a.normal(0.0, 1.0, len(ti))
    # Simple one-pole high-pass feel via difference for metallic shimmer + resonant partials
    hi_noise = np.diff(noise, prepend=0.0) * 0.25
    metallic = (
        0.35 * np.sin(2.0 * math.pi * 1320.0 * ti) * np.exp(-ti / 0.22)
        + 0.25 * np.sin(2.0 * math.pi * 2180.0 * ti) * np.exp(-ti / 0.16)
        + 0.18 * np.sin(2.0 * math.pi * 3420.0 * ti) * np.exp(-ti / 0.11)
        + hi_noise * np.exp(-ti / 0.19)
    ) * (1.0 - np.exp(-ti / 0.002)) * 0.34
    buf_l[imp_start:i1] += bass_hit + metallic * 0.92
    buf_r[imp_start:i1] += bass_hit + metallic * 1.04

    def add_piano(start_s: float, midi: float, dur_s: float, vel: float, pan: float = 0.0) -> None:
        s0 = int(start_s * sr)
        s1 = min(n_samples, s0 + int((dur_s + 2.2) * sr))
        if s0 >= n_samples or s1 <= s0 + 16:
            return
        t = np.arange(s1 - s0, dtype=np.float64) / sr
        f0 = midi_to_hz(midi)
        env = (1.0 - np.exp(-t / 0.010)) * np.exp(-t / (1.15 + 0.35 * clamp((72 - midi) / 24.0)))
        sig = (
            1.00 * np.sin(2.0 * math.pi * f0 * t)
            + 0.38 * np.sin(2.0 * math.pi * 2.0 * f0 * t) * np.exp(-t / 0.80)
            + 0.14 * np.sin(2.0 * math.pi * 3.0 * f0 * t) * np.exp(-t / 0.45)
        ) * env * vel
        buf_l[s0:s1] += sig * math.cos((pan + 1.0) * math.pi * 0.25)
        buf_r[s0:s1] += sig * math.sin((pan + 1.0) * math.pi * 0.25)

    def add_pad(start_s: float, midis: list[int], dur_s: float, vel: float) -> None:
        s0 = int(start_s * sr)
        s1 = min(n_samples, int((start_s + dur_s) * sr))
        if s0 >= s1:
            return
        t = np.arange(s1 - s0, dtype=np.float64) / sr
        env = np.minimum(1.0, t / 1.2) * np.minimum(1.0, np.maximum(0.0, (dur_s - t) / 1.5))
        pl = np.zeros_like(t)
        pr = np.zeros_like(t)
        for idx_m, m in enumerate(midis):
            f = midi_to_hz(m)
            det = 1.0 + (idx_m - 1) * 0.0016
            pl += (np.sin(2.0 * math.pi * f * t) + 0.22 * np.sin(2.0 * math.pi * 2.0 * f * t)) * 0.45
            pr += (np.sin(2.0 * math.pi * f * det * t) + 0.22 * np.sin(2.0 * math.pi * 2.0 * f * det * t)) * 0.45
        buf_l[s0:s1] += pl * env * vel
        buf_r[s0:s1] += pr * env * vel

    def add_pulse(start_s: float, midi: float, vel: float) -> None:
        s0 = int(start_s * sr)
        s1 = min(n_samples, s0 + int(0.45 * sr))
        if s0 >= s1:
            return
        t = np.arange(s1 - s0, dtype=np.float64) / sr
        f = midi_to_hz(midi)
        env = (1.0 - np.exp(-t / 0.005)) * np.exp(-t / 0.14)
        sig = (np.sin(2.0 * math.pi * f * t) + 0.25 * np.sin(2.0 * math.pi * 2.0 * f * t)) * env * vel
        buf_l[s0:s1] += sig
        buf_r[s0:s1] += sig

    # 3) 2.30-38.5s: Atmospheric D minor piano + subtle rhythmic pulse + warm pad
    minor_bars = [
        (2.35, 38, [50, 57, 60, 65], [(0.0, 69, 0.14), (1.2, 67, 0.12), (2.4, 65, 0.12)]),
        (5.95, 34, [46, 53, 58, 62], [(0.0, 65, 0.14), (1.2, 64, 0.12), (2.4, 62, 0.11)]),
        (9.55, 36, [48, 55, 60, 64], [(0.0, 67, 0.15), (1.2, 69, 0.13), (2.4, 65, 0.12)]),
        (13.15, 38, [50, 57, 62, 65], [(0.0, 69, 0.15), (1.2, 72, 0.13), (2.4, 69, 0.12)]),
        (16.75, 34, [46, 53, 58, 65], [(0.0, 67, 0.15), (1.2, 65, 0.13), (2.4, 62, 0.12)]),
        (20.35, 33, [45, 52, 57, 64], [(0.0, 64, 0.15), (1.2, 69, 0.14), (2.4, 67, 0.13)]),
        (23.95, 36, [48, 55, 60, 64], [(0.0, 67, 0.15), (1.2, 64, 0.13), (2.4, 62, 0.12)]),
        (27.55, 38, [50, 57, 62, 65], [(0.0, 74, 0.16), (1.2, 72, 0.14), (2.4, 69, 0.13)]),
        (31.15, 34, [46, 53, 58, 62], [(0.0, 67, 0.15), (1.2, 65, 0.13), (2.4, 64, 0.12)]),
        (34.75, 36, [48, 55, 60, 62], [(0.0, 64, 0.14), (1.2, 67, 0.15), (2.4, 69, 0.15)]),
    ]
    for b_start, bass_m, chord_ms, mel in minor_bars:
        add_pad(b_start, chord_ms[:3], 3.8, vel=0.028)
        add_piano(b_start, bass_m + 12, 3.2, vel=0.14, pan=-0.22)
        for off_s, m_n, vel in mel:
            add_piano(b_start + off_s, m_n, 2.2, vel=vel, pan=0.16)
        # Subtle rhythmic pulse every 0.6s inside bar
        for k in range(6):
            pt = b_start + k * 0.6
            if 2.6 < pt < 38.4:
                add_pulse(pt, bass_m, 0.045 if k % 2 == 0 else 0.026)

    # 4) 38.5-52.0s: Warm major-key dawn chord swell (F major -> C major -> Dm7 -> Bbmaj7 -> Fmaj9)
    dawn_bars = [
        (38.5, 41, [53, 57, 60, 65, 69], [(0.0, 72, 0.17), (1.4, 74, 0.15), (2.8, 72, 0.14)]),
        (42.2, 36, [48, 55, 60, 64, 67], [(0.0, 69, 0.16), (1.4, 67, 0.15), (2.8, 65, 0.14)]),
        (45.9, 34, [46, 53, 58, 62, 69], [(0.0, 69, 0.15), (1.4, 72, 0.14), (2.6, 69, 0.13)]),
        (49.2, 41, [53, 57, 60, 67], [(0.0, 65, 0.13)]),
    ]
    for b_start, bass_m, chord_ms, mel in dawn_bars:
        add_pad(b_start, chord_ms, 4.0, vel=0.052)
        add_piano(b_start, bass_m + 12, 3.4, vel=0.16, pan=-0.20)
        for idx_c, cm in enumerate(chord_ms[1:4]):
            add_piano(b_start + 0.35 * (idx_c + 1), cm, 2.6, vel=0.085, pan=-0.10 + 0.10 * idx_c)
        for off_s, m_n, vel in mel:
            if b_start + off_s < duration - 1.5:
                add_piano(b_start + off_s, m_n, 2.8, vel=vel, pan=0.18)

    # Light natural stereo room reflections ONLY after 2.14s so 0.00-2.12s stays ultra-clean
    wet_l, wet_r = buf_l.copy(), buf_r.copy()
    cut_idx = int(2.14 * sr)
    for delay_ms, gain in [(47, 0.20), (97, 0.15), (163, 0.10), (257, 0.06)]:
        ds = int(delay_ms * sr / 1000.0)
        src_r = np.zeros_like(buf_r)
        src_l = np.zeros_like(buf_l)
        src_r[cut_idx:] = buf_r[cut_idx:]
        src_l[cut_idx:] = buf_l[cut_idx:]
        wet_l[ds:] += src_r[:-ds] * gain
        wet_r[ds:] += src_l[:-ds] * gain

    # Smooth 2.5s fade-out at end (49.5s -> 52.0s)
    end_fade = np.minimum(1.0, np.maximum(0.0, (duration - t_all) / 2.5))
    wet_l *= end_fade
    wet_r *= end_fade

    # Linear peak safety scaling (NO dynamic compression / loudnorm!) so true peak <= -1.5 dBTP (<= 0.80)
    peak = max(float(np.max(np.abs(wet_l))), float(np.max(np.abs(wet_r))), 1e-6)
    if peak > 0.78:
        scale = 0.78 / peak
        wet_l *= scale
        wet_r *= scale

    pcm = np.clip(np.stack([wet_l, wet_r], axis=1) * 32767.0, -32768, 32767).astype(np.int16)
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


# ---------------------------------------------------------------------------
# Publish Docs & Main Pipeline
# ---------------------------------------------------------------------------
def write_channels_push_txt(out_dir: Path) -> None:
    short_title = "别眨眼黑豹假静止骗过大脑"
    assert len(short_title) == 12
    push_txt = (
        "============================================================\n"
        f"微信视频号（WeChat Channels）一键发布包 · {SLUG}\n"
        "============================================================\n\n"
        "【一、文件清单（均已就绪）】\n"
        f"• 成片视频：out/{SLUG}/{SLUG}.mp4（1280×720 横屏 · 30fps · 52.0s · 原创动态立体声配乐）\n"
        f"• 无声母版：out/{SLUG}/{SLUG}_silent.mp4（1280×720 · 0 音轨备份）\n"
        f"• 视频号封面（6:7 推荐流主力）：out/{SLUG}/cover_shipinhao_6x7.png（1080×1260）\n"
        f"• 竖版封面（3:4）：out/{SLUG}/cover_3x4.png（1080×1440）\n"
        f"• 横屏封面（16:9 分享卡片）：out/{SLUG}/cover_16x9.png（1280×720）\n\n"
        "------------------------------------------------------------\n"
        "【二、短标题（12字 · 零标点，直接复制填入）】\n"
        f"{short_title}\n\n"
        "------------------------------------------------------------\n"
        "【三、视频描述 + #话题（直接整段复制，末标签已保留半角空格）】\n"
        "开头那两秒，你是不是以为视频卡住了？其实不是网速问题，是你的大脑被黑豹的「假静止」骗了。\n\n"
        "人眼和猎物的视网膜天生只追踪变化。面对绝对静止的目标，视觉神经会在 2 秒内急速适应并把它当成背景忽略；黑豹正是把速度压到绝对的零，再在 0.3 秒内引爆动能，抢在人脑 0.1 秒的视觉延迟前完成扑击。\n\n"
        "其实人生里的许多积淀也是如此：看似停在原地的沉默蓄势，都是在把能量攒到极致。别怕暂时静止，把力量攒够，下一秒自然会惊艳破局。\n\n"
        "👉 转给那个刚刚也被前 2 秒骗到、或者正在沉默蓄力的朋友\n\n"
        "#视觉错觉 #冷知识 #科普 #大脑科学 #自然奇观 \n\n"
        "------------------------------------------------------------\n"
        "【四、视频号发布页操作清单】\n"
        "[ ] 发布时间：优先 12:00–12:30 或 21:00–22:00（间隔 >=9 小时）\n"
        "[ ] 封面上传：手动上传 out/panther-freeze-illusion/cover_shipinhao_6x7.png（横屏卡片可用 cover_16x9.png）\n"
        "[ ] 声明原创：务必勾选底部「声明原创」（全代码原创动效 + 原创定制动态配乐）\n"
        "[ ] 位置信息：不选具体城市，面向全国泛科普与视觉奇观池分发\n"
        "[ ] 添加合集：归入「视觉奇观与硬核科普」合集\n"
        "[ ] 冷启动破冰：发布后 1 分钟内发置顶首评 + 立刻自点「推荐」并转发 1~2 个活跃群\n\n"
        "------------------------------------------------------------\n"
        "【五、发布后评论区破冰话术】\n"
        "1. 置顶首评（发布 1 分钟内发并置顶）：\n"
        "刚才前 2 秒，你真的以为视频卡住了吗？\n"
        "A：真以为卡了，差点划走\n"
        "B：看出来在蓄力，但没想到这么快\n"
        "C：瞬间被黑豹惊艳到\n\n"
        "2. 5 分钟补刀神评：\n"
        "其实大自然里很多顶级猎手都懂这个道理：真正致命的爆发，从来都是悄无声息开始的。你现在也在「蓄力」阶段吗？\n"
    )
    (out_dir / "push.txt").write_text(push_txt, encoding="utf-8")


def main() -> int:
    verify_font_glyphs()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    silent_mp4 = OUT_DIR / f"{SLUG}_silent.mp4"
    final_mp4 = OUT_DIR / f"{SLUG}.mp4"
    wav_path = EP_DIR / f"score_{SLUG}.wav"
    n_frames = int(DURATION * FPS)

    # 1) Render clean silent MP4 (0 audio streams)
    cmd_vid = [
        "/opt/homebrew/bin/ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-an",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(silent_mp4),
    ]
    proc = subprocess.Popen(cmd_vid, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for idx in range(n_frames):
        proc.stdin.write(render_frame(idx, with_captions=True).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg video encode failed for {SLUG}")

    # 2) Synthesize original 48kHz stereo score & mux without loudnorm flattening
    synthesize_panther_score(wav_path, duration=DURATION)
    subprocess.run(
        [
            "/opt/homebrew/bin/ffmpeg", "-y", "-v", "error",
            "-i", str(silent_mp4),
            "-i", str(wav_path),
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-shortest", "-movflags", "+faststart",
            str(final_mp4),
        ],
        check=True,
    )

    # 3) Seamless covers from clean hero frame at t=45.5s
    clean_hero = render_frame(int(45.5 * FPS), with_captions=False)
    build_seamless_covers(
        clean_hero,
        OUT_DIR,
        badge_text="视觉奇观",
        title_16x9=("别眨眼", "黑豹假静止骗过大脑"),
        title_3x4=("别眨眼", "黑豹假静止"),
        bottom_pill="你以为画面卡了 · 其实是大脑被骗了",
    )
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover_3x4.png")
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover.png")

    # 4) WeChat Channels push.txt
    write_channels_push_txt(OUT_DIR)
    print(f"Rendered {final_mp4} ({final_mp4.stat().st_size / 1e6:.2f} MB)")
    print(f"Silent backup {silent_mp4} ({silent_mp4.stat().st_size / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
