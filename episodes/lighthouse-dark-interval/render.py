#!/opt/homebrew/bin/python3.13
"""
100% Original Visual Science Essay (Distilled WeChat Channels Method — Pure Chinese, Instant Hook v2)
Slug: lighthouse-dark-interval
Title: 全世界的灯塔，为什么都故意「亮一秒，黑四秒」？
Format: 1280x720 (16:9), 30fps, 54.0s, H.264/AAC (-14 LUFS)
"""

from __future__ import annotations

import math
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/leo-studio")
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / "lighthouse-dark-interval"

W, H = 1280, 720
FPS = 30
DUR = 54.0
N_FRAMES = int(DUR * FPS)

FONT_ZH_PATH = str(ROOT / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf")
FONT_COVER_PATH = str(ROOT / "scripts/cover/fonts/YouSheBiaoTiHei.ttf")

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key not in _FONT_CACHE:
        path = FONT_COVER_PATH if kind == "cover" else FONT_ZH_PATH
        _FONT_CACHE[key] = ImageFont.truetype(path, size)
    return _FONT_CACHE[key]


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * clamp(t)


def lerp_rgb(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = clamp(t)
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def ease_io(t: float) -> float:
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def ease_out(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


# ---------------------------------------------------------------------------
# 1. Original Healing Solo Piano + Warm Pad BGM (reuse if already generated)
# ---------------------------------------------------------------------------
def ensure_original_piano_bgm(wav_path: Path, mp3_path: Path) -> None:
    if mp3_path.exists() and mp3_path.stat().st_size > 100_000:
        return
    sr = 44100
    n_samples = int((DUR + 0.5) * sr)
    buf_l = np.zeros(n_samples, dtype=np.float64)
    buf_r = np.zeros(n_samples, dtype=np.float64)

    def midi_to_hz(m: float) -> float:
        return 440.0 * (2.0 ** ((m - 69.0) / 12.0))

    def add_piano_note(start_s: float, midi: float, dur_s: float, vel: float = 0.22, pan: float = 0.0):
        i0 = int(start_s * sr)
        length = int(min(dur_s + 2.4, DUR + 0.4 - start_s) * sr)
        if i0 >= n_samples or length <= 10:
            return
        i1 = min(n_samples, i0 + length)
        t = np.arange(i1 - i0, dtype=np.float64) / sr
        f0 = midi_to_hz(midi)
        env = (1.0 - np.exp(-t / 0.012)) * np.exp(-t / (1.35 + 0.45 * clamp((72 - midi) / 24.0)))
        sig = (
            1.00 * np.sin(2.0 * math.pi * f0 * t)
            + 0.42 * np.sin(2.0 * math.pi * 2.0 * f0 * t) * np.exp(-t / 0.85)
            + 0.16 * np.sin(2.0 * math.pi * 3.0 * f0 * t) * np.exp(-t / 0.50)
            + 0.06 * np.sin(2.0 * math.pi * 4.0 * f0 * t) * np.exp(-t / 0.28)
        ) * env * vel
        pan_l = math.cos((pan + 1.0) * math.pi * 0.25)
        pan_r = math.sin((pan + 1.0) * math.pi * 0.25)
        buf_l[i0:i1] += sig * pan_l
        buf_r[i0:i1] += sig * pan_r

    def add_warm_pad(start_s: float, midis: list[int], dur_s: float, vel: float = 0.055):
        i0 = int(start_s * sr)
        i1 = min(n_samples, int((start_s + dur_s) * sr))
        if i0 >= i1:
            return
        t = np.arange(i1 - i0, dtype=np.float64) / sr
        env = np.minimum(1.0, t / 1.4) * np.minimum(1.0, np.maximum(0.0, (dur_s - t) / 1.8))
        pad_l = np.zeros_like(t)
        pad_r = np.zeros_like(t)
        for idx, m in enumerate(midis):
            f = midi_to_hz(m)
            detune = 1.0 + (idx - 1) * 0.0018
            pad_l += (np.sin(2.0 * math.pi * f * t) + 0.25 * np.sin(2.0 * math.pi * 2.0 * f * t)) * 0.5
            pad_r += (np.sin(2.0 * math.pi * f * detune * t) + 0.25 * np.sin(2.0 * math.pi * 2.0 * f * detune * t)) * 0.5
        buf_l[i0:i1] += pad_l * env * vel
        buf_r[i0:i1] += pad_r * env * vel

    bars = [
        (0, 50, [57, 62, 65], [(0.0, 69, 0.19), (2.0, 67, 0.16), (3.0, 65, 0.15)]),
        (1, 46, [53, 58, 62], [(0.0, 65, 0.18), (2.0, 64, 0.15), (3.0, 62, 0.15)]),
        (2, 41, [53, 57, 60], [(0.0, 60, 0.17), (1.5, 65, 0.16), (3.0, 69, 0.18)]),
        (3, 48, [55, 60, 62], [(0.0, 67, 0.18), (2.5, 64, 0.15)]),
        (4, 50, [57, 62, 65], [(0.0, 69, 0.20), (1.5, 72, 0.18), (3.0, 69, 0.16)]),
        (5, 46, [53, 58, 65], [(0.0, 67, 0.19), (2.0, 65, 0.16), (3.0, 62, 0.16)]),
        (6, 45, [52, 57, 60], [(0.0, 64, 0.18), (2.0, 69, 0.19), (3.0, 67, 0.17)]),
        (7, 48, [55, 60, 64], [(0.0, 67, 0.18), (1.5, 64, 0.15), (3.0, 62, 0.15)]),
        (8, 50, [57, 62, 65], [(0.0, 74, 0.21), (1.5, 72, 0.19), (3.0, 69, 0.18)]),
        (9, 46, [53, 58, 62], [(0.0, 67, 0.19), (2.0, 65, 0.17), (3.0, 64, 0.16)]),
        (10, 43, [50, 55, 58], [(0.0, 65, 0.18), (1.5, 62, 0.16), (3.0, 60, 0.16)]),
        (11, 48, [55, 60, 62], [(0.0, 64, 0.17), (2.0, 67, 0.19), (3.5, 69, 0.18)]),
        (12, 41, [53, 57, 60, 65], [(0.0, 72, 0.24), (1.5, 74, 0.21), (3.0, 72, 0.20)]),
        (13, 48, [52, 55, 60, 64], [(0.0, 69, 0.22), (2.0, 67, 0.19), (3.0, 65, 0.18)]),
        (14, 50, [53, 57, 62, 64], [(0.0, 69, 0.22), (1.5, 72, 0.20), (3.0, 69, 0.18)]),
        (15, 46, [53, 58, 62, 65], [(0.0, 67, 0.20), (2.0, 65, 0.18), (3.0, 60, 0.17)]),
        (16, 41, [53, 57, 60, 67], [(0.0, 65, 0.20), (2.0, 69, 0.18)]),
    ]
    beat = 0.8
    for bar_idx, bass, chord, melody in bars:
        t0 = bar_idx * 4.0 * beat
        if t0 >= DUR:
            break
        pad_vel = 0.025 if bar_idx < 4 else (0.040 if bar_idx < 12 else 0.072)
        add_warm_pad(t0, [bass + 12] + chord[:3], 4.2 * beat, vel=pad_vel)
        add_piano_note(t0, bass, 3.6 * beat, vel=0.20 if bar_idx < 12 else 0.23, pan=-0.25)
        for k, m in enumerate(chord[:3]):
            add_piano_note(t0 + (0.5 + k * 0.5) * beat, m, 2.4 * beat, vel=0.11, pan=-0.12 + k * 0.12)
        add_piano_note(t0 + 2.5 * beat, chord[0] + 12, 1.8 * beat, vel=0.09, pan=0.15)
        for boff, m, vel in melody:
            add_piano_note(t0 + boff * beat, m, 2.2 * beat, vel=vel, pan=0.18)

    reverb_l, reverb_r = buf_l.copy(), buf_r.copy()
    for delay_ms, gain in [(43, 0.24), (89, 0.18), (157, 0.13), (241, 0.09), (367, 0.05)]:
        d_samp = int(delay_ms * sr / 1000.0)
        reverb_l[d_samp:] += buf_r[:-d_samp] * gain
        reverb_r[d_samp:] += buf_l[:-d_samp] * gain

    t_all = np.arange(n_samples) / sr
    fade = np.minimum(1.0, t_all / 1.2) * np.minimum(1.0, np.maximum(0.0, (DUR - t_all) / 2.2))
    reverb_l *= fade
    reverb_r *= fade
    peak = max(np.max(np.abs(reverb_l)), np.max(np.abs(reverb_r)), 1e-6)
    pcm = np.clip(np.stack([reverb_l / peak * 0.82, reverb_r / peak * 0.82], axis=1) * 32767.0, -32768, 32767).astype(np.int16)
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    subprocess.run(
        ["/opt/homebrew/bin/ffmpeg", "-y", "-v", "error", "-i", str(wav_path),
         "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-t", f"{DUR:.2f}",
         "-c:a", "libmp3lame", "-b:a", "192k", str(mp3_path)],
        check=True,
    )


# ---------------------------------------------------------------------------
# 2. Pure Chinese Subtitles (Zero English, Instant Hook, Warm Gold Highlights)
# ---------------------------------------------------------------------------
GOLD = (245, 194, 107)
WHITE = (244, 246, 250)
SILVER = (176, 192, 214)
WARM_SUB = (232, 208, 172)
TEAL = (96, 212, 200)
CORAL = (238, 110, 96)

# (t0, t1, main_line, highlights, optional_chinese_subline)
CAPTIONS = [
    (0.0, 5.2, "全世界的灯塔，为什么都故意「亮一秒，黑四秒」？", ["亮一秒，黑四秒"], "明明一直常亮更省事，为什么要故意熄灭？"),
    (5.2, 10.6, "原因一：如果灯塔一直常亮，暴风雨夜反而会害死人", ["一直常亮", "害死人"], "在漆黑海面上，一直亮着的光根本分不清是谁"),
    (10.6, 15.6, "船长完全分不清：哪颗是暗礁灯塔，哪颗是渔船或路灯", ["暗礁灯塔"], "没有节奏的光，只会淹没在整条海岸线的噪音里"),
    (15.6, 23.0, "原因二：把散光聚成一道旋转光束，射程从 8 公里暴涨到 40 公里", ["8 公里", "40 公里"], "1822 年菲涅尔透镜诞生，让一盏灯的射程直接翻了 5 倍"),
    (23.0, 28.0, "原因三：每座灯塔都有专属节拍——亮 0.5 秒，黑 4.5 秒", ["亮 0.5 秒", "黑 4.5 秒"], "国际海事航标给每座灯塔编排了独一无二的光影密码"),
    (28.0, 33.0, "恰恰是那几秒的「黑暗停顿」，让迷航的船一眼认出了它", ["黑暗停顿"], "不是一直亮着才有用，有停顿，才有了辨识度"),
    (33.0, 38.8, "可我们总逼自己，像一盏永不熄灭的灯，24 小时在线不敢停下", ["永不熄灭", "24 小时在线"], "生怕暗下来一秒，就会被世界忘掉、被别人替代"),
    (38.8, 46.4, "其实，不是常亮才叫强大", ["不是常亮才叫强大"], "允许自己暗下来的停顿，是为了把下一束光聚得更亮"),
    (46.4, 54.0, "累了，就安心暗几秒。下一束光，会照得更远。", ["安心暗几秒", "照得更远"], "愿你在拼命发光的路上，也拥有放心停顿的底气"),
]


def draw_highlighted_zh(d: ImageDraw.ImageDraw, text: str, highlights: list[str], y: int, size: int = 40, alpha: int = 255):
    f = font("zh", size)
    runs: list[tuple[str, bool]] = []
    i = 0
    while i < len(text):
        matched = None
        for h in highlights:
            if h and text.startswith(h, i):
                matched = h
                break
        if matched:
            runs.append((matched, True))
            i += len(matched)
        else:
            if runs and not runs[-1][1]:
                runs[-1] = (runs[-1][0] + text[i], False)
            else:
                runs.append((text[i], False))
            i += 1

    total_w = sum(d.textlength(seg, font=f) for seg, _ in runs)
    x = (W - total_w) * 0.5
    for seg, is_hi in runs:
        col = (*GOLD, alpha) if is_hi else (*WHITE, alpha)
        d.text((x + 2, y + 2), seg, font=f, fill=(0, 0, 0, int(alpha * 0.6)))
        d.text((x, y), seg, font=f, fill=col)
        x += d.textlength(seg, font=f)


def draw_captions(d: ImageDraw.ImageDraw, t: float, warm_mix: float):
    for t0, t1, zh, hi, sub_zh in CAPTIONS:
        if t0 <= t < t1:
            fade_in = clamp((t - t0) / 0.35)
            fade_out = clamp((t1 - t) / 0.30)
            a = int(255 * min(fade_in, fade_out))
            sz = 44 if len(zh) <= 18 else (38 if len(zh) <= 25 else 34)
            draw_highlighted_zh(d, zh, hi, 44, size=sz, alpha=a)
            if sub_zh:
                fs = font("zh", 21)
                sw = d.textlength(sub_zh, font=fs)
                sub_col = lerp_rgb(SILVER, WARM_SUB, warm_mix)
                d.text(((W - sw) * 0.5 + 1, 102), sub_zh, font=fs, fill=(0, 0, 0, int(a * 0.45)))
                d.text(((W - sw) * 0.5, 101), sub_zh, font=fs, fill=(*sub_col, int(a * 0.90)))
            break


# ---------------------------------------------------------------------------
# 3. Backgrounds & Visual Helpers
# ---------------------------------------------------------------------------
def make_vertical_gradient(top_rgb, mid_rgb, bot_rgb, horizon_y: float = 0.68) -> np.ndarray:
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    arr = np.zeros((H, W, 3), dtype=np.float32)
    t1 = np.clip(ys / horizon_y, 0.0, 1.0)
    t2 = np.clip((ys - horizon_y) / (1.0 - horizon_y), 0.0, 1.0)
    mask_top = ys <= horizon_y
    for c in range(3):
        arr[:, :, c] = np.where(mask_top, top_rgb[c] * (1.0 - t1) + mid_rgb[c] * t1, mid_rgb[c] * (1.0 - t2) + bot_rgb[c] * t2)
    return arr


BG_NIGHT = make_vertical_gradient((6, 10, 19), (12, 22, 39), (5, 9, 16), horizon_y=0.68)
BG_DAWN = make_vertical_gradient((22, 16, 20), (88, 52, 32), (24, 18, 16), horizon_y=0.68)

RNG = np.random.default_rng(20261212)
STARS = [(int(RNG.integers(30, W - 30)), int(RNG.integers(140, 450)), float(RNG.uniform(0.3, 1.0)), float(RNG.uniform(0, 6.28))) for _ in range(55)]
SHORE_LIGHTS = [(int(140 + i * 56 + RNG.integers(-16, 16)), int(455 + RNG.integers(-18, 22)), float(RNG.uniform(2.5, 4.5))) for i in range(18)]
OFFICE_GRID = [(int(180 + col * 42), int(215 + row * 34), float(RNG.uniform(0, 6.28)), float(RNG.uniform(0.6, 1.0))) for row in range(7) for col in range(22)]


def draw_lighthouse_silhouette(d: ImageDraw.ImageDraw, cx: float, base_y: float, scale: float = 1.0, lit: float = 1.0, warm_mix: float = 0.0):
    h = 155 * scale
    top_y = base_y - h
    w_bot, w_top = 24 * scale, 12 * scale
    tower_col = lerp_rgb((24, 34, 52), (42, 28, 22), warm_mix)
    edge_col = lerp_rgb((82, 106, 140), (218, 168, 108), warm_mix)

    d.polygon(
        [(cx - 52 * scale, base_y + 10 * scale), (cx - 34 * scale, base_y - 4 * scale),
         (cx + 34 * scale, base_y - 4 * scale), (cx + 52 * scale, base_y + 10 * scale)],
        fill=(*tower_col, 245), outline=(*edge_col, 140),
    )
    d.polygon(
        [(cx - w_bot, base_y), (cx - w_top, top_y + 24 * scale),
         (cx + w_top, top_y + 24 * scale), (cx + w_bot, base_y)],
        fill=(*tower_col, 250), outline=(*edge_col, 190),
    )
    d.rectangle((cx - 19 * scale, top_y + 20 * scale, cx + 19 * scale, top_y + 26 * scale), fill=(*edge_col, 220))
    lamp_col = lerp_rgb((55, 70, 92), (255, 225, 145), lit)
    d.rectangle((cx - 10 * scale, top_y + 4 * scale, cx + 10 * scale, top_y + 20 * scale), fill=(*lamp_col, 250), outline=(*edge_col, 220))
    d.polygon([(cx - 13 * scale, top_y + 4 * scale), (cx, top_y - 10 * scale), (cx + 13 * scale, top_y + 4 * scale)], fill=(*edge_col, 235))
    return (cx, top_y + 12 * scale)


def draw_beam_wedge(canvas: Image.Image, origin: tuple[float, float], angle_rad: float, length: float, half_spread: float, alpha_peak: float, col: tuple[int, int, int] = GOLD):
    if alpha_peak <= 0.01:
        return
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay, "RGBA")
    ox, oy = origin
    for spread_mul, len_mul, a_mul in [(1.9, 0.92, 0.22), (1.1, 1.0, 0.38), (0.45, 0.86, 0.55)]:
        sp = half_spread * spread_mul
        ln = length * len_mul
        p1 = (ox + math.cos(angle_rad - sp) * ln, oy + math.sin(angle_rad - sp) * ln)
        p2 = (ox + math.cos(angle_rad + sp) * ln, oy + math.sin(angle_rad + sp) * ln)
        od.polygon([(ox, oy), p1, p2], fill=(*col, int(255 * alpha_peak * a_mul)))
    r_core = 24
    od.ellipse((ox - r_core, oy - r_core, ox + r_core, oy + r_core), fill=(255, 240, 195, int(220 * alpha_peak)))
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=6))
    canvas.alpha_composite(overlay)


def draw_pulse_bar(d: ImageDraw.ImageDraw, t: float, mode: str, alpha: float = 1.0):
    """Pure-Chinese optical pulse waveform bar at bottom."""
    a = int(255 * clamp(alpha))
    if a <= 4:
        return
    x0, y0, x1, y1 = 210, 565, W - 210, 650
    d.rounded_rectangle((x0, y0, x1, y1), radius=10, fill=(8, 14, 26, int(a * 0.78)), outline=(70, 92, 126, int(a * 0.55)), width=1)
    base_y, top_y = y1 - 18, y0 + 28
    pts = []
    for i in range(160):
        u = i / 159.0
        px = x0 + 24 + u * (x1 - x0 - 48)
        sample_t = t - (1.0 - u) * 10.0
        if mode == "pulse":
            phase = sample_t % 5.0
            amp = 1.0 if phase < 0.55 else (1.0 - (phase - 0.55) / 0.20 if phase < 0.75 else 0.0)
            py = base_y - amp * (base_y - top_y)
        else:
            py = top_y + 4 + math.sin(sample_t * 38.0 + i * 0.9) * 3.5
        pts.append((px, py))

    d.line(pts, fill=((*GOLD, a) if mode == "pulse" else (*CORAL, a)), width=3)
    fz = font("zh", 16)
    if mode == "pulse":
        d.text((x0 + 24, y0 + 5), "国际航标灯质节拍", font=fz, fill=(*SILVER, int(a * 0.88)))
        lbl_r = "亮 0.5 秒  /  黑 4.5 秒"
        d.text((x1 - 24 - d.textlength(lbl_r, font=fz), y0 + 5), lbl_r, font=fz, fill=(*GOLD, a))
    else:
        d.text((x0 + 24, y0 + 5), "24 小时满负荷常亮 · 零停顿过载", font=fz, fill=(*CORAL, a))
        lbl_r = "100% 在线"
        d.text((x1 - 24 - d.textlength(lbl_r, font=fz), y0 + 5), lbl_r, font=fz, fill=(*CORAL, a))


def render_frame(frame_idx: int) -> Image.Image:
    t = frame_idx / FPS
    warm_mix = ease_io((t - 38.4) / 3.4) if t > 38.4 else 0.0

    bg_arr = (BG_NIGHT * (1.0 - warm_mix) + BG_DAWN * warm_mix).astype(np.uint8)
    canvas = Image.fromarray(bg_arr, mode="RGB").convert("RGBA")
    d = ImageDraw.Draw(canvas, "RGBA")
    horizon_y = int(H * 0.68)

    star_a_scale = 1.0 - warm_mix * 0.85
    if star_a_scale > 0.05:
        for sx, sy, br, ph in STARS:
            tw = 0.55 + 0.45 * math.sin(t * 2.1 + ph)
            d.ellipse((sx - 1, sy - 1, sx + 1, sy + 1), fill=(215, 228, 248, int(170 * br * tw * star_a_scale)))

    if warm_mix > 0.01:
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow, "RGBA")
        sun_y = horizon_y - int(18 * warm_mix)
        for r, a_f in [(340, 0.16), (220, 0.24), (120, 0.36), (55, 0.52)]:
            gd.ellipse((W * 0.5 - r, sun_y - r * 0.65, W * 0.5 + r, sun_y + r * 0.65), fill=(245, 186, 102, int(255 * warm_mix * a_f)))
        canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(radius=18)))
        d = ImageDraw.Draw(canvas, "RGBA")

    # Horizon + ripples (skip full horizon during split-screen Act 1)
    if t >= 5.2:
        hor_col = lerp_rgb((46, 68, 104), (242, 188, 114), warm_mix)
        d.line((0, horizon_y, W, horizon_y), fill=(*hor_col, 130), width=1)
        for k in range(10):
            ry = horizon_y + 18 + k * 20
            rw = 140 + k * 55
            shimmer = math.sin(t * 1.8 + k * 0.9) * 28
            rip_col = lerp_rgb((58, 86, 128), (245, 194, 107), warm_mix)
            d.line((W * 0.5 - rw * 0.5 + shimmer, ry, W * 0.5 + rw * 0.5 + shimmer, ry), fill=(*rip_col, int(45 + 65 * warm_mix)), width=2)

    # -----------------------------------------------------------------------
    # ACT 1 (0.0 - 5.2s): INSTANT VISUAL PARADOX SPLIT-SCREEN HOOK!
    # Left: 一直常亮 → 只照 8 公里 (dim small circle)
    # Right: 亮一秒、黑四秒 → 照出 40 公里 (×5 piercing golden beam!)
    # -----------------------------------------------------------------------
    if t < 5.2:
        # Two crisp side-by-side comparison cards
        d.rounded_rectangle((76, 168, 616, 646), radius=16, fill=(10, 16, 28, 215), outline=(72, 90, 118, 140), width=2)
        d.rounded_rectangle((664, 168, 1204, 646), radius=16, fill=(16, 18, 28, 225), outline=(*GOLD, 210), width=2)

        # Left card: Constant dim lamp (8 km)
        l_cx, l_by = 346, 510
        d.line((96, l_by, 596, l_by), fill=(52, 70, 96, 130), width=1)
        l_lamp = draw_lighthouse_silhouette(d, l_cx, l_by, scale=0.88, lit=0.65, warm_mix=0.0)
        # Small weak omnidirectional halo (8 km)
        ov_l = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        odl = ImageDraw.Draw(ov_l, "RGBA")
        odl.ellipse((l_lamp[0] - 82, l_lamp[1] - 82, l_lamp[0] + 82, l_lamp[1] + 82), fill=(180, 195, 220, 68))
        odl.ellipse((l_lamp[0] - 42, l_lamp[1] - 42, l_lamp[0] + 42, l_lamp[1] + 42), fill=(210, 222, 240, 95))
        canvas.alpha_composite(ov_l.filter(ImageFilter.GaussianBlur(radius=8)))
        d = ImageDraw.Draw(canvas, "RGBA")

        d.rounded_rectangle((186, 194, 506, 242), radius=24, fill=(36, 46, 64, 220))
        lt = "一直常亮 · 看似最稳"
        d.text((346 - d.textlength(lt, font=font("zh", 24)) * 0.5, 205), lt, font=font("zh", 24), fill=(*SILVER, 245))
        l_val = "只照 8 公里"
        d.text((346 - d.textlength(l_val, font=font("zh", 36)) * 0.5, 540), l_val, font=font("zh", 36), fill=(*SILVER, 225))
        l_sub = "且极易与岸边路灯混淆"
        d.text((346 - d.textlength(l_sub, font=font("zh", 20)) * 0.5, 592), l_sub, font=font("zh", 20), fill=(138, 152, 174, 210))

        # Right card: Pulsing lighthouse (40 km, ×5!)
        r_cx, r_by = 825, 510
        d.line((684, r_by, 1184, r_by), fill=(*GOLD, 120), width=1)
        phase = t % 2.2
        lit_val = 1.0 if phase < 0.85 else (clamp(1.0 - (phase - 0.85) / 0.35) if phase < 1.2 else 0.14)
        r_lamp = draw_lighthouse_silhouette(d, r_cx, r_by, scale=0.88, lit=lit_val, warm_mix=0.2)
        draw_beam_wedge(canvas, r_lamp, -0.04, 355, 0.14, 0.95 * lit_val)
        d = ImageDraw.Draw(canvas, "RGBA")

        d.rounded_rectangle((754, 194, 1114, 242), radius=24, fill=(*GOLD, 235))
        rt = "亮一秒、黑四秒 · 真实做法"
        d.text((934 - d.textlength(rt, font=font("zh", 24)) * 0.5, 205), rt, font=font("zh", 24), fill=(18, 22, 30, 255))

        # Bold badge + 40 km result
        badge = "射程 ×5 倍"
        d.rounded_rectangle((1030, 278, 1176, 322), radius=22, fill=(*CORAL, 235))
        d.text((1103 - d.textlength(badge, font=font("zh", 22)) * 0.5, 288), badge, font=font("zh", 22), fill=(*WHITE, 255))

        r_val = "直照 40 公里！"
        d.text((934 - d.textlength(r_val, font=font("zh", 38)) * 0.5, 538), r_val, font=font("zh", 38), fill=(*GOLD, 255))
        r_sub = "远方航船一眼就能认出它的名字"
        d.text((934 - d.textlength(r_sub, font=font("zh", 20)) * 0.5, 592), r_sub, font=font("zh", 20), fill=(*WARM_SUB, 235))

        # Center VS badge
        d.ellipse((W * 0.5 - 30, 385 - 30, W * 0.5 + 30, 385 + 30), fill=(18, 26, 42, 245), outline=(*GOLD, 220), width=2)
        d.text((W * 0.5 - d.textlength("对比", font=font("zh", 20)) * 0.5, 373), "对比", font=font("zh", 20), fill=(*GOLD, 255))

    elif t < 15.6:
        # ACT 2: Cluttered constant shore lights -> Pure Chinese warning
        p = (t - 5.2) / 10.4
        for idx, (lx, ly, lr) in enumerate(SHORE_LIGHTS):
            d.ellipse((lx - lr * 3, ly - lr * 3, lx + lr * 3, ly + lr * 3), fill=(220, 232, 250, 26))
            d.ellipse((lx - lr, ly - lr, lx + lr, ly + lr), fill=(242, 246, 255, 225))
            if idx in (3, 9, 14) and p > 0.25:
                lbl = {3: "岸边路灯", 9: "暗礁灯塔？", 14: "渔船桅灯"}[idx]
                f_sm = font("zh", 22)
                d.line((lx, ly - 10, lx, ly - 56), fill=(*SILVER, 165), width=1)
                d.text((lx - d.textlength(lbl, font=f_sm) * 0.5, ly - 86), lbl, font=f_sm, fill=(*(GOLD if idx == 9 else SILVER), 240))

        scan_x = lerp(220, W - 220, ease_io((t - 5.6) / 8.8))
        d.rounded_rectangle((scan_x - 44, 418, scan_x + 44, 496), radius=8, outline=(*CORAL, 220), width=2)
        warn = "全都一直亮着 → 暴风雨夜完全无法区分暗礁"
        d.rounded_rectangle((W * 0.5 - 260, 565, W * 0.5 + 260, 616), radius=10, fill=(44, 16, 20, 220), outline=(*CORAL, 200), width=2)
        d.text((W * 0.5 - d.textlength(warn, font=font("zh", 22)) * 0.5, 578), warn, font=font("zh", 22), fill=(*CORAL, 250))

    elif t < 23.0:
        # ACT 3A: 1822 Fresnel Lens Optical Cross-Section (8.0 km -> 40.0 km)
        p = clamp((t - 15.6) / 6.4)
        ep = ease_io(p)
        ox, oy = 300, 395

        for k in range(5):
            r_ring = 36 + k * 24
            d.arc((ox - r_ring, oy - r_ring, ox + r_ring, oy + r_ring), start=-65, end=65, fill=(*GOLD, int(110 + 125 * ep)), width=3)
        d.ellipse((ox - 12, oy - 12, ox + 12, oy + 12), fill=(255, 242, 200, 250))

        beam_spread = lerp(0.85, 0.08, ep)
        beam_len = lerp(220, 750, ep)
        for j in range(-4, 5):
            ang = j * beam_spread * 0.25
            d.line((ox, oy, ox + math.cos(ang) * beam_len, oy + math.sin(ang) * beam_len), fill=(*GOLD, int(130 + 100 * ep)), width=2)
        draw_beam_wedge(canvas, (ox, oy), 0.0, beam_len, max(0.05, beam_spread * 0.5), 0.65)
        d = ImageDraw.Draw(canvas, "RGBA")

        km = lerp(8.0, 40.0, ep)
        d.line((ox, 535, ox + 750, 535), fill=(*SILVER, 110), width=2)
        for mark_km in (8, 16, 24, 32, 40):
            mx = ox + (mark_km / 40.0) * 750
            d.line((mx, 528, mx, 542), fill=(*SILVER, 160), width=2)
            lbl_m = f"{mark_km}公里"
            d.text((mx - d.textlength(lbl_m, font=font("zh", 15)) * 0.5, 550), lbl_m, font=font("zh", 15), fill=(*SILVER, 195))
        cur_x = ox + (km / 40.0) * 750
        d.line((ox, 535, cur_x, 535), fill=(*GOLD, 245), width=4)
        d.ellipse((cur_x - 6, 535 - 6, cur_x + 6, 535 + 6), fill=(*GOLD, 255))

        val_txt = f"{km:04.1f} 公里"
        d.text((W - 355, 205), val_txt, font=font("zh", 54), fill=(*GOLD, 250))
        d.text((W - 355, 274), "1822 菲涅尔透镜 · 射程翻 5 倍", font=font("zh", 20), fill=(*SILVER, 225))

    elif t < 33.0:
        # ACT 3B: Rhythmic Dark Interval -> Ship Locks Target in Pure Chinese
        cx, cy = 340, horizon_y
        phase = (t - 23.0) % 5.0
        is_on = phase < 0.65
        lit_val = 1.0 if phase < 0.5 else (clamp(1.0 - (phase - 0.5) / 0.25) if phase < 0.75 else 0.06)
        lamp = draw_lighthouse_silhouette(d, cx, cy, scale=1.0, lit=lit_val, warm_mix=0.0)
        draw_beam_wedge(canvas, lamp, 0.08, 680, 0.09, 0.92 * lit_val)
        d = ImageDraw.Draw(canvas, "RGBA")

        sx, sy = 960, horizon_y
        d.polygon([(sx - 34, sy), (sx - 24, sy - 10), (sx + 26, sy - 10), (sx + 38, sy)], fill=(180, 200, 224, 225))
        d.rectangle((sx - 8, sy - 22, sx + 10, sy - 10), fill=(180, 200, 224, 225))

        lock_p = ease_out((t - 27.0) / 1.4)
        if lock_p > 0.01:
            r_lock = int(lerp(82, 46, lock_p))
            a_lock = int(240 * lock_p)
            d.ellipse((sx - r_lock, sy - 10 - r_lock, sx + r_lock, sy - 10 + r_lock), outline=(*TEAL, a_lock), width=2)
            lbl = "已认出坐标 · 安全绕开暗礁"
            d.text((sx - d.textlength(lbl, font=font("zh", 22)) * 0.5, sy - 96), lbl, font=font("zh", 22), fill=(*TEAL, a_lock))

        st_txt = "● 亮 0.5 秒 · 聚光发射" if is_on else "○ 黑 4.5 秒 · 蓄能停顿"
        st_col = GOLD if is_on else TEAL
        d.text((cx - d.textlength(st_txt, font=font("zh", 24)) * 0.5, 248), st_txt, font=font("zh", 24), fill=(*st_col, 245))
        draw_pulse_bar(d, t, "pulse", alpha=1.0)

    elif t < 38.8:
        # ACT 4A: Sleepless 24/7 Constant Overload Grid
        p = clamp((t - 33.0) / 5.8)
        for gx, gy, ph, br in OFFICE_GRID:
            flick = 0.65 + 0.35 * math.sin(t * 9.0 + ph)
            a = int(185 * br * flick * clamp(p * 3.0))
            col = CORAL if (int(ph * 10) % 7 == 0) else (235, 240, 250)
            d.rounded_rectangle((gx, gy, gx + 26, gy + 16), radius=3, fill=(*col, a))
        draw_pulse_bar(d, t, "overload", alpha=1.0)

    else:
        # ACT 4B (38.8s - 54.0s): Golden Sunrise Transition & Serene Lighthouse
        if t < 45.2:
            fade_e = 1.0 - clamp((t - 41.2) / 4.0)
            for idx, (gx, gy, ph, _) in enumerate(OFFICE_GRID[::3]):
                ey = gy - (t - 38.8) * (28 + (idx % 5) * 8)
                if 140 < ey < horizon_y:
                    d.ellipse((gx - 2, ey - 2, gx + 2, ey + 2), fill=(*GOLD, int(190 * fade_e)))

        cx, cy = W * 0.5, horizon_y
        pulse = 0.35 + 0.65 * (0.5 + 0.5 * math.sin((t - 38.8) * 1.15))
        lamp = draw_lighthouse_silhouette(d, cx, cy, scale=1.18, lit=pulse, warm_mix=warm_mix)
        draw_beam_wedge(canvas, lamp, -0.06, 560, 0.13, 0.72 * pulse, col=(255, 212, 132))
        draw_beam_wedge(canvas, lamp, math.pi + 0.06, 560, 0.13, 0.72 * pulse, col=(255, 212, 132))
        d = ImageDraw.Draw(canvas, "RGBA")

        if t >= 46.4:
            ep = ease_out((t - 46.4) / 1.2)
            a_end = int(240 * ep)
            q = "允许自己暗几秒，是为了照得更远"
            fq = font("zh", 28)
            d.text(((W - d.textlength(q, font=fq)) * 0.5, 570), q, font=fq, fill=(*GOLD, a_end))
            src = "光学依据：国际航标灯质标准 · 1822 菲涅尔透镜光学原理"
            fs = font("zh", 16)
            d.text(((W - d.textlength(src, font=fs)) * 0.5, 622), src, font=fs, fill=(*WARM_SUB, int(a_end * 0.76)))

    draw_captions(d, t, warm_mix)

    if t < 0.45 or t > DUR - 1.0:
        fade = clamp(t / 0.45) if t < 0.45 else clamp((DUR - t) / 1.0)
        black = Image.new("RGBA", (W, H), (0, 0, 0, int(255 * (1.0 - fade))))
        canvas.alpha_composite(black)

    return canvas.convert("RGB")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wav_path = EP_DIR / "bgm_lighthouse_piano.wav"
    mp3_path = EP_DIR / "bgm_lighthouse_piano.mp3"
    ensure_original_piano_bgm(wav_path, mp3_path)

    out_mp4 = OUT_DIR / "lighthouse-dark-interval.mp4"
    cmd = [
        "/opt/homebrew/bin/ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-i", str(mp3_path),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for idx in range(N_FRAMES):
        proc.stdin.write(render_frame(idx).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("FFmpeg render failed")
    print(f"DONE_V2: {out_mp4}")


if __name__ == "__main__":
    main()
