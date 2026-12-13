#!/opt/homebrew/bin/python3.13
"""
Programmatic 55s 1280x720 30fps renderer for `life-weeks-original` (30-year-old anchor).
Mirrors the Remotion composition in `episodes/life-weeks-original/remotion/LifeWeeksOriginal.tsx`.

Original Art Direction: "Obsidian Ledger & Brass Chronos Dial"
- Warm obsidian-espresso (#0F0D0B) + parchment cream (#F4EDE2) + burnished brass/amber (#E5A93C)
  + vermilion elapsed (#D9534F) + sage teal (#5FA89D)
- Circular 80-year radial Chronos Dial (NOT an 80x52 square grid)
- 30-year-old ledger deduction bar (2,600 -> Sleep 867 + Work/Routine 780 -> 953 free waking weeks)
- 3 Experience Currency cards (50 summers / 200 deep-read books / 3-4 major life bets)
- Burkeman《Four Thousand Weeks》efficiency trap vs 1/2600 golden ticket
- Original synthesized warm ambient Cmaj7/Am9/Fmaj7/G6 chord bed BGM
"""

from __future__ import annotations

import math
import subprocess
import sys
import time
import wave
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
EP_DIR = ROOT / "episodes" / "life-weeks-original"
OUT_DIR = ROOT / "out" / "life-weeks-original"

FONT_HEAVY = ROOT / "scripts" / "cover" / "fonts" / "AlibabaPuHuiTi-Heavy.ttf"
FONT_TITLE = ROOT / "scripts" / "cover" / "fonts" / "YouSheBiaoTiHei.ttf"

WIDTH = 1280
HEIGHT = 720
FPS = 30
DURATION_SEC = 55
DURATION_FRAMES = DURATION_SEC * FPS  # 1650

# Exact verified math constants (Burkeman Four Thousand Weeks + 30yo anchor)
LIFESPAN_YRS = 80
WEEKS_PER_YR = 52
TOTAL_WEEKS = LIFESPAN_YRS * WEEKS_PER_YR  # 4160
ANCHOR_AGE = 30
USED_WEEKS = ANCHOR_AGE * WEEKS_PER_YR  # 1560 (37.5%)
REMAINING_WEEKS = TOTAL_WEEKS - USED_WEEKS  # 2600 (62.5%)
SLEEP_WEEKS = 867  # ~1/3 of 2600
WORK_WEEKS = 780   # 30% of 2600
FREE_WEEKS = REMAINING_WEEKS - SLEEP_WEEKS - WORK_WEEKS  # 953 exact
assert USED_WEEKS + REMAINING_WEEKS == TOTAL_WEEKS
assert SLEEP_WEEKS + WORK_WEEKS + FREE_WEEKS == REMAINING_WEEKS

# Palette
BG = (15, 13, 11)
SURFACE = (26, 22, 19)
TEXT = (244, 237, 226)
MUTED = (163, 152, 140)
ELAPSED = (217, 83, 79)
AMBER = (229, 169, 60)
AMBER_BRIGHT = (246, 206, 110)
SAGE = (95, 168, 157)
SLEEP_COL = (74, 85, 104)
WORK_COL = (140, 98, 68)

_FONTS: dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(size: int, kind: str = "heavy") -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key not in _FONTS:
        p = FONT_TITLE if (kind == "title" and FONT_TITLE.exists()) else FONT_HEAVY
        _FONTS[key] = ImageFont.truetype(str(p), size)
    return _FONTS[key]


def clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def ease_out(t: float) -> float:
    t = clamp01(t)
    return 1.0 - (1.0 - t) ** 3


def ease_io(t: float) -> float:
    t = clamp01(t)
    return 4 * t * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2


def interp(f: float, a: float, b: float, va: float = 0.0, vb: float = 1.0, ease=ease_io) -> float:
    if b <= a:
        return vb
    return va + (vb - va) * ease((f - a) / (b - a))


def fade_win(f: float, s: float, e: float, pad: float = 12.0) -> float:
    fi = clamp01((f - s) / pad)
    fo = clamp01((e - f) / pad)
    return min(fi, fo)


# Precompute warm obsidian-espresso radial background + subtle brass grid
def _make_bg() -> Image.Image:
    yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH].astype(np.float32)
    dx = (xx - WIDTH * 0.5) / (WIDTH * 0.58)
    dy = (yy - HEIGHT * 0.42) / (HEIGHT * 0.62)
    d = np.clip(np.sqrt(dx * dx + dy * dy), 0.0, 1.0)
    r = 32 * (1 - d) + 14 * d
    g = 26 * (1 - d) + 12 * d
    b = 21 * (1 - d) + 10 * d
    arr = np.stack([r, g, b], axis=-1).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB").convert("RGBA")
    draw = ImageDraw.Draw(img, "RGBA")
    for x in range(0, WIDTH, 80):
        draw.line([(x, 0), (x, HEIGHT)], fill=(229, 169, 60, 14), width=1)
    for y in range(0, HEIGHT, 80):
        draw.line([(0, y), (WIDTH, y)], fill=(229, 169, 60, 14), width=1)
    return img


BASE_BG = _make_bg()


def synthesize_original_bgm(wav_path: Path, mp3_path: Path) -> None:
    """Synthesizes an original 55.5s warm ambient chord pad (Cmaj7 -> Am9 -> Fmaj7 -> G6)."""
    sr = 44100
    dur = 55.5
    n = int(sr * dur)
    t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)

    chords = [
        [130.81, 196.00, 246.94, 329.63],  # Cmaj7
        [110.00, 164.81, 246.94, 293.66],  # Am9
        [174.61, 220.00, 261.63, 329.63],  # Fmaj7
        [196.00, 246.94, 329.63, 392.00],  # G6
    ]
    bar_sec = 5.0
    sig = np.zeros(n, dtype=np.float32)

    for bar_i in range(int(math.ceil(dur / bar_sec))):
        s_idx = int(bar_i * bar_sec * sr)
        e_idx = min(n, int((bar_i + 1) * bar_sec * sr))
        if s_idx >= n:
            break
        lt = t[s_idx:e_idx] - bar_i * bar_sec
        env = np.minimum(lt / 0.9, 1.0) * np.minimum((bar_sec - lt) / 1.1, 1.0)
        env = np.clip(env, 0.0, 1.0)
        freqs = chords[bar_i % len(chords)]
        bar_wave = np.zeros_like(lt)
        for fi, freq in enumerate(freqs):
            bar_wave += (0.28 / (fi + 1) ** 0.45) * np.sin(2 * np.pi * freq * lt)
            bar_wave += 0.06 * np.sin(2 * np.pi * (freq * 2.0) * lt)
        # Gentle plucked bell motif at start of bar
        pluck_env = np.exp(-lt * 1.45)
        bar_wave += 0.14 * pluck_env * np.sin(2 * np.pi * (freqs[-1] * 2.0) * lt)
        sig[s_idx:e_idx] += bar_wave * env

    # Master fade in/out
    fade_in = np.minimum(t / 1.5, 1.0)
    fade_out = np.minimum((dur - t) / 2.5, 1.0)
    sig = sig * fade_in * fade_out
    peak = float(np.max(np.abs(sig))) + 1e-6
    sig = (sig / peak) * 0.34
    pcm = (np.clip(sig, -1.0, 1.0) * 32767).astype(np.int16)

    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())

    subprocess.run(
        ["/opt/homebrew/bin/ffmpeg", "-y", "-i", str(wav_path), "-c:a", "libmp3lame", "-b:a", "192k", str(mp3_path)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def draw_centered(draw: ImageDraw.ImageDraw, cx: float, y: float, text: str, f: ImageFont.FreeTypeFont, fill: Tuple[int, ...]) -> None:
    w = draw.textlength(text, font=f)
    draw.text((cx - w * 0.5, y), text, font=f, fill=fill)


def draw_header(draw: ImageDraw.ImageDraw) -> None:
    draw.ellipse((56, 33, 65, 42), fill=(*AMBER, 255))
    draw.text((75, 27), "时间账本 · 30岁锚点", font=font(16), fill=(214, 200, 184, 235))
    src = "来源：Oliver Burkeman《Four Thousand Weeks》(2021)"
    f_src = font(14)
    w = draw.textlength(src, font=f_src)
    draw.text((WIDTH - 56 - w, 28), src, font=f_src, fill=(*MUTED, 210))


def draw_chronos_dial(canvas: Image.Image, cx: float, cy: float, reveal: float, split: float, alpha: float) -> None:
    if alpha <= 0.01:
        return
    layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer, "RGBA")

    # Ambient brass ring
    d.ellipse((cx - 178, cy - 178, cx + 178, cy + 178), outline=(*AMBER, int(36 * alpha)), width=42)
    d.ellipse((cx - 194, cy - 194, cx + 194, cy + 194), outline=(*TEXT, int(38 * alpha)), width=2)

    r_in, r_out = 136, 178
    for i in range(80):
        frac = i / 80.0
        if frac > reveal:
            continue
        ang = -math.pi / 2 + frac * math.pi * 2
        major = (i % 10 == 0)
        r0 = r_in - (8 if major else 0)
        r1 = r_out + (6 if major else 0)
        x1, y1 = cx + math.cos(ang) * r0, cy + math.sin(ang) * r0
        x2, y2 = cx + math.cos(ang) * r1, cy + math.sin(ang) * r1
        is_elapsed = (i < 30) and ((i / 30.0) <= split)
        if is_elapsed:
            col = (*ELAPSED, int(242 * alpha))
        elif split > 0.05 and i >= 30:
            col = (*AMBER, int(235 * alpha))
        else:
            col = (*TEXT, int(175 * alpha))
        d.line([(x1, y1), (x2, y2)], fill=col, width=4 if major else 2)

    # Age 30 needle
    if split > 0.2:
        op_n = clamp01((split - 0.2) * 2.2) * alpha
        ang = -math.pi / 2 + (30.0 / 80.0) * math.pi * 2
        x1, y1 = cx + math.cos(ang) * 110, cy + math.sin(ang) * 110
        x2, y2 = cx + math.cos(ang) * 204, cy + math.sin(ang) * 204
        d.line([(x1, y1), (x2, y2)], fill=(*TEXT, int(245 * op_n)), width=3)
        d.ellipse((x2 - 6, y2 - 6, x2 + 6, y2 + 6), fill=(*AMBER_BRIGHT, int(255 * op_n)))

    # Center disk
    d.ellipse((cx - 104, cy - 104, cx + 104, cy + 104), fill=(*SURFACE, int(250 * alpha)), outline=(*AMBER, int(85 * alpha)), width=2)
    lbl = "30 岁时间坐标" if split > 0.1 else "80 年人生总盘"
    draw_centered(d, cx, cy - 48, lbl, font(16), (*MUTED, int(235 * alpha)))
    val = int(round(interp(split, 0.1, 1.0, 4160, 2600))) if split > 0.1 else int(round(reveal * 4160))
    vcol = AMBER_BRIGHT if split > 0.1 else TEXT
    draw_centered(d, cx, cy - 16, f"{val:,}", font(46), (*vcol, int(255 * alpha)))
    sub = "剩余周数 (62.5%)" if split > 0.1 else "周 (80 × 52)"
    draw_centered(d, cx, cy + 42, sub, font(15), (*MUTED, int(225 * alpha)))

    canvas.alpha_composite(layer)


CAPTIONS: List[Tuple[int, int, str, str]] = [
    (0, 105, "30岁那年，我们总以为人生才刚过三分之一", "直到把80年折算成星期，才看清真正的余额"),
    (105, 270, "按80岁算，人生满打满算也就 4,160 周", "作家 Burkeman 称之为「四千周」的有限人生"),
    (270, 480, "走到 30 岁，前 1,560 周已经翻篇", "账面上还剩 2,600 周——听起来好像还很充裕"),
    (480, 750, "扣掉睡觉 867 周、谋生与琐事 780 周", "真正可自由支配的深度清醒时间，只剩 953 周"),
    (750, 1080, "换算成真实体验，时间立刻变得触手可及", "50 个盛夏 · 200 本深读好书 · 3 到 4 次全力转身"),
    (1080, 1380, "焦虑从不是因为时间太少，而是想把一切都塞进清单", "试图「全部做完」，反而把人生过成了无尽的彩排"),
    (1380, 1650, "承认有限，反而是清醒与自由的起点", "这一周，先留给一件真正值得花掉 1/2600 的事"),
]


def draw_caption(canvas: Image.Image, frame: int) -> None:
    for idx, (s, e, l1, l2) in enumerate(CAPTIONS):
        if s <= frame < e:
            op = clamp01((frame - s) / 10.0) if idx == len(CAPTIONS) - 1 else fade_win(frame, s, e, 10.0)
            if op <= 0.01:
                return
            layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            d = ImageDraw.Draw(layer, "RGBA")
            f1, f2 = font(28), font(19)
            w1, w2 = d.textlength(l1, font=f1), d.textlength(l2, font=f2)
            bw = min(WIDTH - 120, max(w1, w2) + 64)
            bh = 88
            x0 = WIDTH * 0.5 - bw * 0.5
            y0 = HEIGHT - 46 - bh  # safe zone: bottom margin 46px (y = 586..674)
            d.rounded_rectangle(
                (x0, y0, x0 + bw, y0 + bh),
                radius=14,
                fill=(15, 13, 11, int(220 * op)),
                outline=(*AMBER, int(85 * op)),
                width=2,
            )
            draw_centered(d, WIDTH * 0.5, y0 + 14, l1, f1, (*TEXT, int(255 * op)))
            draw_centered(d, WIDTH * 0.5, y0 + 52, l2, f2, (*AMBER_BRIGHT, int(245 * op)))
            canvas.alpha_composite(layer)
            return


def render_frame(frame: int) -> Image.Image:
    canvas = BASE_BG.copy()
    d = ImageDraw.Draw(canvas, "RGBA")
    draw_header(d)

    # ACT 1: 0..115 Hook
    if frame < 115:
        op = fade_win(frame, 0, 115, 10)
        layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer, "RGBA")
        # Pill
        pill = "30 岁的人生余额体检"
        fp = font(21)
        pw = ld.textlength(pill, font=fp) + 46
        ld.rounded_rectangle(
            (WIDTH * 0.5 - pw * 0.5, 138, WIDTH * 0.5 + pw * 0.5, 182),
            radius=22,
            fill=(229, 169, 60, int(32 * op)),
            outline=(*AMBER, int(120 * op)),
            width=2,
        )
        draw_centered(ld, WIDTH * 0.5, 148, pill, fp, (*AMBER_BRIGHT, int(255 * op)))

        num = int(round(interp(frame, 8, 66, 0, 4000, ease_out)))
        f_big, f_unit = font(142), font(54)
        nstr = f"{num:,}"
        wn, wu = ld.textlength(nstr, font=f_big), ld.textlength(" 周", font=f_unit)
        sx = WIDTH * 0.5 - (wn + wu) * 0.5
        ld.text((sx, 210), nstr, font=f_big, fill=(*AMBER_BRIGHT, int(255 * op)))
        ld.text((sx + wn, 286), " 周", font=f_unit, fill=(*TEXT, int(255 * op)))
        draw_centered(ld, WIDTH * 0.5, 392, "Four Thousand Weeks · 80 年满打满算的时间总盘", font(22), (*MUTED, int(230 * op)))
        canvas.alpha_composite(layer)

    # ACT 2 & 3: 100..490 Chronos Dial + 30yo Split
    if 100 <= frame < 490:
        op = fade_win(frame, 100, 490, 14)
        reveal = interp(frame, 112, 235, 0.0, 1.0, ease_out)
        split = interp(frame, 278, 375, 0.0, 1.0, ease_io)
        draw_chronos_dial(canvas, 360, 326, reveal, split, op)

        layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer, "RGBA")
        rx = 650
        ld.text((rx, 152), "LIFE LEDGER · 80 YEARS × 52 WEEKS = 4,160", font=font(16), fill=(*MUTED, int(230 * op)))

        # Elapsed card
        c1_op = interp(frame, 265, 295, 0.35, 1.0) * op
        used_v = int(round(interp(frame, 280, 365, 0, USED_WEEKS, ease_out)))
        ld.rounded_rectangle(
            (rx, 196, rx + 510, 314),
            radius=16,
            fill=(*SURFACE, int(245 * c1_op)),
            outline=(*ELAPSED, int(170 * c1_op)) if split > 0.1 else (255, 255, 255, int(30 * c1_op)),
            width=2,
        )
        ld.text((rx + 28, 220), "0 – 30 岁 · 已使用", font=font(17), fill=(*MUTED, int(235 * c1_op)))
        ld.text((rx + 28, 252), "占 80 年总盘 37.5%", font=font(22), fill=(*TEXT, int(250 * c1_op)))
        u_str = f"{used_v:,} 周"
        fu = font(42)
        ld.text((rx + 482 - ld.textlength(u_str, font=fu), 232), u_str, font=fu, fill=(*ELAPSED, int(255 * c1_op)))

        # Remaining card
        c2_op = interp(frame, 320, 355, 0.35, 1.0) * op
        rem_v = int(round(interp(frame, 330, 420, 0, REMAINING_WEEKS, ease_out)))
        ld.rounded_rectangle(
            (rx, 342, rx + 510, 460),
            radius=16,
            fill=(*SURFACE, int(245 * c2_op)),
            outline=(*AMBER, int(195 * c2_op)) if split > 0.4 else (255, 255, 255, int(30 * c2_op)),
            width=2,
        )
        ld.text((rx + 28, 366), "30 – 80 岁 · 账面余额", font=font(17), fill=(*MUTED, int(235 * c2_op)))
        ld.text((rx + 28, 398), "占 80 年总盘 62.5%", font=font(22), fill=(*TEXT, int(250 * c2_op)))
        r_str = f"{rem_v:,} 周"
        ld.text((rx + 482 - ld.textlength(r_str, font=fu), 378), r_str, font=fu, fill=(*AMBER_BRIGHT, int(255 * c2_op)))
        canvas.alpha_composite(layer)

    # ACT 4: 475..760 Time Ledger Deductions (2600 -> 953)
    if 475 <= frame < 760:
        op = fade_win(frame, 475, 760, 14)
        layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer, "RGBA")

        x0, bar_w, y_bar, bar_h = 100, 1080, 294, 94
        ld.text((x0, 152), "剩余 2,600 周 · 现实扣减账本", font=font(18), fill=(*MUTED, int(235 * op)))
        ld.text((x0, 188), "真正由你自由支配的清醒时间", font=font(36), fill=(*TEXT, int(255 * op)))

        free_v = int(round(interp(frame, 505, 650, REMAINING_WEEKS, FREE_WEEKS, ease_out)))
        f_num = font(74)
        f_str = f"{free_v:,} 周"
        ld.text((x0 + bar_w - ld.textlength(f_str, font=f_num), 156), f_str, font=f_num, fill=(*AMBER_BRIGHT, int(255 * op)))

        sleep_frac = interp(frame, 505, 565, 0.0, SLEEP_WEEKS / REMAINING_WEEKS, ease_out)
        work_frac = interp(frame, 565, 625, 0.0, WORK_WEEKS / REMAINING_WEEKS, ease_out)
        w_sleep = int(bar_w * sleep_frac)
        w_work = int(bar_w * work_frac)
        w_free = bar_w - w_sleep - w_work

        ld.rounded_rectangle((x0, y_bar, x0 + bar_w, y_bar + bar_h), radius=14, fill=(36, 31, 27, int(255 * op)), outline=(*AMBER, int(110 * op)), width=2)
        if w_sleep > 4:
            ld.rectangle((x0 + 2, y_bar + 2, x0 + w_sleep, y_bar + bar_h - 2), fill=(*SLEEP_COL, int(245 * op)))
            if w_sleep > 190:
                draw_centered(ld, x0 + w_sleep * 0.5, y_bar + 20, "睡眠 ~867 周", font(19), (*TEXT, int(250 * op)))
                draw_centered(ld, x0 + w_sleep * 0.5, y_bar + 52, "约 1/3 生理必需", font(14), (*TEXT, int(200 * op)))
        if w_work > 4:
            ld.rectangle((x0 + w_sleep, y_bar + 2, x0 + w_sleep + w_work, y_bar + bar_h - 2), fill=(*WORK_COL, int(245 * op)))
            if w_work > 190:
                draw_centered(ld, x0 + w_sleep + w_work * 0.5, y_bar + 20, "谋生与琐事 ~780 周", font(19), (*TEXT, int(250 * op)))
                draw_centered(ld, x0 + w_sleep + w_work * 0.5, y_bar + 52, "工作 · 通勤 · 家务", font(14), (*TEXT, int(200 * op)))
        if w_free > 4:
            ld.rectangle((x0 + w_sleep + w_work, y_bar + 2, x0 + bar_w - 2, y_bar + bar_h - 2), fill=(*AMBER, int(255 * op)))
            draw_centered(ld, x0 + w_sleep + w_work + w_free * 0.5, y_bar + 20, "自由清醒 953 周", font(22), (23, 18, 13, int(255 * op)))
            draw_centered(ld, x0 + w_sleep + w_work + w_free * 0.5, y_bar + 54, "约合 18.3 年纯净时间", font(14), (36, 28, 18, int(235 * op)))

        ld.text((x0, y_bar + bar_h + 24), "按日均睡眠 8 小时 (33.3%) + 工作通勤琐事约 30% 估算", font=font(15), fill=(*MUTED, int(225 * op)))
        chk = "953 + 780 + 867 = 2,600 周（精确核对）"
        ld.text((x0 + bar_w - ld.textlength(chk, font=font(16)), y_bar + bar_h + 23), chk, font=font(16), fill=(*AMBER_BRIGHT, int(240 * op)))
        canvas.alpha_composite(layer)

    # ACT 5: 745..1090 Experience Currency Cards
    if 745 <= frame < 1090:
        op = fade_win(frame, 745, 1090, 14)
        layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer, "RGBA")
        draw_centered(ld, WIDTH * 0.5, 118, "把 2,600 周换算成真实的人生体验", font(22), (*AMBER_BRIGHT, int(250 * op)))

        cards = [
            (765, "50", "个盛夏", "与 50 次中秋团圆", ["若每年见父母 2 次，", "往后能面对面吃饭的机会", "大约只剩 40–60 次"], ELAPSED),
            (835, "200", "本好书", "按每季度深读 1 本", ["信息无限，注意力有限，", "你不可能追完所有热榜，", "只能精挑真正塑造你的书"], SAGE),
            (905, "3–4", "次转身", "全力押注的大选择", ["每次深耕至少需 3–5 年，", "30 岁后的复利，", "靠的是敢于放弃次要选项"], AMBER_BRIGHT),
        ]
        cw, ch, gap = 352, 330, 28
        start_x = (WIDTH - (cw * 3 + gap * 2)) * 0.5
        for idx, (st, num, unit, title, lines, col) in enumerate(cards):
            prog = interp(frame, st, st + 26, 0.0, 1.0, ease_out)
            if prog <= 0.01:
                continue
            cx0 = start_x + idx * (cw + gap)
            cy0 = 178 + (1.0 - prog) * 34
            a = op * prog
            ld.rounded_rectangle((cx0, cy0, cx0 + cw, cy0 + ch), radius=18, fill=(*SURFACE, int(248 * a)), outline=(*AMBER, int(75 * a)), width=2)
            ld.rectangle((cx0 + 18, cy0, cx0 + cw - 18, cy0 + 5), fill=(*col, int(255 * a)))

            fn, fu = font(62), font(22)
            ld.text((cx0 + 28, cy0 + 30), num, font=fn, fill=(*col, int(255 * a)))
            wn = ld.textlength(num, font=fn)
            ld.text((cx0 + 36 + wn, cy0 + 66), unit, font=fu, fill=(*TEXT, int(245 * a)))
            ld.text((cx0 + 28, cy0 + 122), title, font=font(21), fill=(*TEXT, int(250 * a)))
            for li, line in enumerate(lines):
                ld.text((cx0 + 28, cy0 + 168 + li * 30), line, font=font(16), fill=(*MUTED, int(235 * a)))
        canvas.alpha_composite(layer)

    # ACT 6: 1075..1390 Burkeman Efficiency Trap vs 1/2600 Ticket
    if 1075 <= frame < 1390:
        op = fade_win(frame, 1075, 1390, 14)
        strike = interp(frame, 1130, 1230, 0.0, 1.0)
        glow_p = interp(frame, 1190, 1280, 0.0, 1.0)
        layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer, "RGBA")

        # Left card
        lx, ly, lw, lh = 104, 152, 490, 356
        lop = op * (1.0 - 0.42 * strike)
        ld.rounded_rectangle((lx, ly, lx + lw, ly + lh), radius=18, fill=(*SURFACE, int(230 * lop)), outline=(255, 255, 255, int(45 * lop)), width=2)
        ld.text((lx + 28, ly + 26), "效率陷阱 · EFFICIENCY TRAP", font=font(15), fill=(*ELAPSED, int(240 * lop)))
        ld.text((lx + 28, ly + 56), "以为「清完清单」就能松口气", font=font(24), fill=(*TEXT, int(250 * lop)))
        todos = [
            "□ 回复完今天所有 64 条消息",
            "□ 追平收藏夹里 300 篇干货",
            "□ 把副业、健身、考证同时拉满",
            "□ 等彻底清闲，再去过真正的生活",
        ]
        for i, td in enumerate(todos):
            ty = ly + 118 + i * 52
            crossed = strike > i * 0.22
            tcol = (120, 110, 102, int(220 * lop)) if crossed else (*TEXT, int(235 * lop))
            ft = font(18)
            ld.text((lx + 28, ty), td, font=ft, fill=tcol)
            if crossed:
                tw = ld.textlength(td, font=ft)
                ld.line([(lx + 28, ty + 12), (lx + 28 + tw, ty + 12)], fill=(*ELAPSED, int(210 * lop)), width=2)

        # Right card: 1 / 2,600 golden ticket
        rx, ry, rw, rh = 656, 152, 520, 356
        ld.rounded_rectangle(
            (rx, ry, rx + rw, ry + rh),
            radius=20,
            fill=(32, 26, 20, int(250 * op)),
            outline=(*AMBER_BRIGHT, int((110 + 145 * glow_p) * op)),
            width=3,
        )
        ld.text((rx + 34, ry + 30), "BURKEMAN · FOUR THOUSAND WEEKS", font=font(15), fill=(*AMBER, int(240 * op)))
        ld.text((rx + 34, ry + 66), "1 / 2,600", font=font(56), fill=(*AMBER_BRIGHT, int(255 * op)))
        ld.text((rx + 34, ry + 148), "你永远做不完所有事，", font=font(25), fill=(*TEXT, int(255 * op)))
        ld.text((rx + 34, ry + 184), "这恰恰是最好的解脱。", font=font(25), fill=(*AMBER_BRIGHT, int(255 * op)))
        ld.text((rx + 34, ry + 240), "放弃「什么都要」的幻觉，", font=font(17), fill=(*MUTED, int(235 * op)))
        ld.text((rx + 34, ry + 272), "才能心安理得把眼前这一周，", font=font(17), fill=(*MUTED, int(235 * op)))
        ld.text((rx + 34, ry + 304), "花在真正重要的人和事上。", font=font(17), fill=(*MUTED, int(235 * op)))
        canvas.alpha_composite(layer)

    # ACT 7: 1375..1650 Golden Finale
    if frame >= 1375:
        op = clamp01((frame - 1375) / 26.0)
        pulse = 1.0 + 0.025 * math.sin((frame - 1375) * 0.09)
        layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer, "RGBA")
        cx, cy = WIDTH * 0.5, 250
        rad = int(116 * pulse)
        # Soft amber glow
        glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow, "RGBA")
        gd.ellipse((cx - rad - 18, cy - rad - 18, cx + rad + 18, cy + rad + 18), fill=(*AMBER, int(75 * op)))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=24))
        canvas.alpha_composite(glow)

        ld.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=(26, 21, 16, int(240 * op)), outline=(*AMBER_BRIGHT, int(245 * op)), width=3)
        draw_centered(ld, cx, cy - 62, "本周额度", font(17), (*MUTED, int(235 * op)))
        draw_centered(ld, cx, cy - 26, "1 / 2600", font(48), (*AMBER_BRIGHT, int(255 * op)))
        draw_centered(ld, cx, cy + 40, "不可续期 · 仅此一次", font(16), (*TEXT, int(230 * op)))

        draw_centered(ld, WIDTH * 0.5, 412, "承认有限，才真正开始活着", font(40), (*TEXT, int(255 * op)))
        draw_centered(ld, WIDTH * 0.5, 472, "转发给同样 30 岁左右、总在替未来透支今天的朋友", font(18), (*MUTED, int(235 * op)))
        canvas.alpha_composite(layer)

    draw_caption(canvas, frame)
    return canvas.convert("RGB")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wav_path = EP_DIR / "bgm_original_obsidian.wav"
    mp3_path = EP_DIR / "bgm_original_obsidian.mp3"
    print("[bgm] synthesizing original warm ambient chord bed...", flush=True)
    synthesize_original_bgm(wav_path, mp3_path)

    out_mp4 = OUT_DIR / "life-weeks-original_final.mp4"
    t0 = time.time()
    cmd = [
        "/opt/homebrew/bin/ffmpeg",
        "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{WIDTH}x{HEIGHT}",
        "-pix_fmt", "rgb24",
        "-r", str(FPS),
        "-i", "-",
        "-i", str(mp3_path),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-t", str(DURATION_SEC),
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-crf", "18",
        "-preset", "fast",
        "-movflags", "+faststart",
        "-c:a", "aac",
        "-b:a", "192k",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    for f in range(DURATION_FRAMES):
        im = render_frame(f)
        proc.stdin.write(im.tobytes())
        if (f + 1) % 330 == 0 or f == DURATION_FRAMES - 1:
            print(f"[video] {f + 1}/{DURATION_FRAMES} ({time.time() - t0:.1f}s)", flush=True)
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    rc = proc.wait()
    if rc != 0:
        print(err[-1500:], file=sys.stderr)
        raise RuntimeError(f"ffmpeg failed ({rc})")
    print(f"[video] DONE {out_mp4} ({out_mp4.stat().st_size} bytes) in {time.time() - t0:.1f}s", flush=True)

    # Save key visual frames for cover generation & QC inspection
    for label, fno in [("key_dial", 390), ("key_ledger", 660), ("key_cards", 960), ("key_finale", 1500)]:
        render_frame(fno).save(OUT_DIR / f"{label}.png", format="PNG")
    print("[frames] saved key QC frames", flush=True)


if __name__ == "__main__":
    main()
