#!/opt/homebrew/bin/python3.13
"""
Shared Production Engine for Solidified Style:
「暗夜暖金·纯中文对比视觉散文」(cinematic-essay)
Spec: 1280x720 (16:9), 30fps, 50-55s, H.264/AAC (-14 LUFS), Pure Chinese,
0-5s Left-vs-Right Instant Contrast Hook, ~38.5s Midnight->Golden Sunrise Transition.
"""

from __future__ import annotations

import math
import subprocess
import wave
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
W, H = 1280, 720
FPS = 30

FONT_ZH_PATH = str(ROOT / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf")
FONT_COVER_PATH = str(ROOT / "scripts/cover/fonts/YouSheBiaoTiHei.ttf")

GOLD = (245, 194, 107)
WHITE = (244, 246, 250)
SILVER = (176, 192, 214)
WARM_SUB = (232, 208, 172)
TEAL = (96, 212, 200)
CORAL = (238, 110, 96)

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


def make_vertical_gradient(
    top_rgb: tuple[int, int, int],
    mid_rgb: tuple[int, int, int],
    bot_rgb: tuple[int, int, int],
    horizon_y: float = 0.68,
) -> np.ndarray:
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    arr = np.zeros((H, W, 3), dtype=np.float32)
    t1 = np.clip(ys / horizon_y, 0.0, 1.0)
    t2 = np.clip((ys - horizon_y) / (1.0 - horizon_y), 0.0, 1.0)
    mask_top = ys <= horizon_y
    for c in range(3):
        arr[:, :, c] = np.where(
            mask_top,
            top_rgb[c] * (1.0 - t1) + mid_rgb[c] * t1,
            mid_rgb[c] * (1.0 - t2) + bot_rgb[c] * t2,
        )
    return arr


BG_NIGHT = make_vertical_gradient((6, 10, 19), (12, 22, 39), (5, 9, 16), horizon_y=0.68)
BG_DAWN = make_vertical_gradient((22, 16, 20), (88, 52, 32), (24, 18, 16), horizon_y=0.68)


# ---------------------------------------------------------------------------
# 1. Original Healing Solo Piano + Warm Pad BGM Synthesizer (-14 LUFS)
# ---------------------------------------------------------------------------
def synth_original_piano_bgm(
    wav_path: Path,
    mp3_path: Path,
    duration: float = 54.0,
    key_shift: int = 0,
    tempo_bpm: float = 75.0,
    sunrise_bar: int = 12,
    force: bool = False,
) -> None:
    """Synthesize a unique per-episode healing piano + warm pad score with minor->major sunrise turn."""
    if not force and mp3_path.exists() and mp3_path.stat().st_size > 100_000:
        return

    sr = 44100
    n_samples = int((duration + 0.5) * sr)
    buf_l = np.zeros(n_samples, dtype=np.float64)
    buf_r = np.zeros(n_samples, dtype=np.float64)

    def midi_to_hz(m: float) -> float:
        return 440.0 * (2.0 ** (((m + key_shift) - 69.0) / 12.0))

    def add_piano_note(start_s: float, midi: float, dur_s: float, vel: float = 0.22, pan: float = 0.0):
        i0 = int(start_s * sr)
        length = int(min(dur_s + 2.4, duration + 0.4 - start_s) * sr)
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
        buf_l[i0:i1] += sig * math.cos((pan + 1.0) * math.pi * 0.25)
        buf_r[i0:i1] += sig * math.sin((pan + 1.0) * math.pi * 0.25)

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
    beat = 60.0 / tempo_bpm
    for bar_idx, bass, chord, melody in bars:
        t0 = bar_idx * 4.0 * beat
        if t0 >= duration:
            break
        pad_vel = 0.025 if bar_idx < 4 else (0.040 if bar_idx < sunrise_bar else 0.072)
        add_warm_pad(t0, [bass + 12] + chord[:3], 4.2 * beat, vel=pad_vel)
        add_piano_note(t0, bass, 3.6 * beat, vel=0.20 if bar_idx < sunrise_bar else 0.23, pan=-0.25)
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
    fade = np.minimum(1.0, t_all / 1.2) * np.minimum(1.0, np.maximum(0.0, (duration - t_all) / 2.2))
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
        [
            "/opt/homebrew/bin/ffmpeg", "-y", "-v", "error", "-i", str(wav_path),
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-t", f"{duration:.2f}",
            "-c:a", "libmp3lame", "-b:a", "192k", str(mp3_path),
        ],
        check=True,
    )


# ---------------------------------------------------------------------------
# 2. Pure-Chinese Top Captions & Split-Screen Hook Card Helpers
# ---------------------------------------------------------------------------
def draw_highlighted_zh(
    d: ImageDraw.ImageDraw,
    text: str,
    highlights: list[str],
    y: int,
    size: int = 40,
    alpha: int = 255,
) -> None:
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


def draw_pure_zh_captions(
    d: ImageDraw.ImageDraw,
    captions: list[tuple[float, float, str, list[str], str]],
    t: float,
    warm_mix: float,
) -> None:
    for t0, t1, zh, hi, sub_zh in captions:
        if t0 <= t < t1:
            a = int(255 * min(clamp((t - t0) / 0.35), clamp((t1 - t) / 0.30)))
            sz = 44 if len(zh) <= 18 else (38 if len(zh) <= 25 else 34)
            draw_highlighted_zh(d, zh, hi, 44, size=sz, alpha=a)
            if sub_zh:
                fs = font("zh", 21)
                sw = d.textlength(sub_zh, font=fs)
                sub_col = lerp_rgb(SILVER, WARM_SUB, warm_mix)
                d.text(((W - sw) * 0.5 + 1, 102), sub_zh, font=fs, fill=(0, 0, 0, int(a * 0.45)))
                d.text(((W - sw) * 0.5, 101), sub_zh, font=fs, fill=(*sub_col, int(a * 0.90)))
            break


def draw_split_hook_chrome(
    d: ImageDraw.ImageDraw,
    left_pill: str,
    left_val: str,
    left_sub: str,
    right_pill: str,
    right_badge: str,
    right_val: str,
    right_sub: str,
) -> None:
    """Draws the standardized 0-5s Left-vs-Right contrast card chrome."""
    d.rounded_rectangle((76, 168, 616, 646), radius=16, fill=(10, 16, 28, 215), outline=(72, 90, 118, 140), width=2)
    d.rounded_rectangle((664, 168, 1204, 646), radius=16, fill=(16, 18, 28, 225), outline=(*GOLD, 210), width=2)

    d.rounded_rectangle((186, 194, 506, 242), radius=24, fill=(36, 46, 64, 220))
    d.text((346 - d.textlength(left_pill, font=font("zh", 24)) * 0.5, 205), left_pill, font=font("zh", 24), fill=(*SILVER, 245))
    d.text((346 - d.textlength(left_val, font=font("zh", 36)) * 0.5, 540), left_val, font=font("zh", 36), fill=(*SILVER, 225))
    d.text((346 - d.textlength(left_sub, font=font("zh", 20)) * 0.5, 592), left_sub, font=font("zh", 20), fill=(138, 152, 174, 210))

    d.rounded_rectangle((754, 194, 1114, 242), radius=24, fill=(*GOLD, 235))
    d.text((934 - d.textlength(right_pill, font=font("zh", 24)) * 0.5, 205), right_pill, font=font("zh", 24), fill=(18, 22, 30, 255))
    if right_badge:
        d.rounded_rectangle((1030, 278, 1176, 322), radius=22, fill=(*CORAL, 235))
        d.text((1103 - d.textlength(right_badge, font=font("zh", 22)) * 0.5, 288), right_badge, font=font("zh", 22), fill=(*WHITE, 255))
    d.text((934 - d.textlength(right_val, font=font("zh", 38)) * 0.5, 538), right_val, font=font("zh", 38), fill=(*GOLD, 255))
    d.text((934 - d.textlength(right_sub, font=font("zh", 20)) * 0.5, 592), right_sub, font=font("zh", 20), fill=(*WARM_SUB, 235))

    d.ellipse((W * 0.5 - 30, 385 - 30, W * 0.5 + 30, 385 + 30), fill=(18, 26, 42, 245), outline=(*GOLD, 220), width=2)
    d.text((W * 0.5 - d.textlength("对比", font=font("zh", 20)) * 0.5, 373), "对比", font=font("zh", 20), fill=(*GOLD, 255))


# ---------------------------------------------------------------------------
# 3. Seamless Alpha-Composite Covers (16:9, 3:4, 6:7) & Publish Docs
# ---------------------------------------------------------------------------
def _apply_smooth_vignette(img: Image.Image, top_h: int, top_a: int, bot_h: int = 0, bot_a: int = 0) -> Image.Image:
    w, h = img.size
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov, "RGBA")
    for y in range(top_h):
        a = int(top_a * ((1.0 - y / max(top_h, 1)) ** 1.6))
        od.line((0, y, w, y), fill=(6, 10, 18, a))
    for y in range(h - bot_h, h):
        a = int(bot_a * (((y - (h - bot_h)) / max(bot_h, 1)) ** 1.6))
        od.line((0, y, w, y), fill=(6, 10, 18, a))
    out = img.convert("RGBA")
    out.alpha_composite(ov)
    return out


def build_seamless_covers(
    hero_frame: Image.Image,
    out_dir: Path,
    badge_text: str,
    title_16x9: tuple[str, str],
    title_3x4: tuple[str, str],
    bottom_pill: str,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1) 16:9 cover
    c16 = _apply_smooth_vignette(hero_frame, top_h=300, top_a=215)
    d = ImageDraw.Draw(c16, "RGBA")
    for txt, fnt, col, yy in [
        (title_16x9[0], font("cover", 82), WHITE, 52),
        (title_16x9[1], font("cover", 94), GOLD, 146),
    ]:
        tw = d.textlength(txt, font=fnt)
        d.text(((W - tw) * 0.5 + 3, yy + 4), txt, font=fnt, fill=(0, 0, 0, 175))
        d.text(((W - tw) * 0.5, yy), txt, font=fnt, fill=(*col, 255))
    c16.convert("RGB").save(out_dir / "cover_16x9.png")

    # 2) 3:4 WeChat Channels cover (1080x1440)
    cw, ch = 1080, 1440
    scale = max(cw / W, (ch * 0.85) / H)
    rw, rh = int(W * scale), int(H * scale)
    bg = hero_frame.resize((rw, rh), Image.Resampling.LANCZOS)
    c34 = Image.new("RGB", (cw, ch), (22, 16, 20))
    x0 = (rw - cw) // 2
    c34.paste(bg.crop((x0, 0, x0 + cw, rh)), (0, ch - rh))
    c34 = _apply_smooth_vignette(c34, top_h=640, top_a=225, bot_h=440, bot_a=220)
    d = ImageDraw.Draw(c34, "RGBA")

    d.rounded_rectangle((68, 198, 256, 256), radius=29, fill=(*GOLD, 240))
    d.text((162 - d.textlength(badge_text, font=font("zh", 30)) * 0.5, 210), badge_text, font=font("zh", 30), fill=(18, 22, 30, 255))

    fm = font("cover", 156)
    for ln, col, yy in [(title_3x4[0], WHITE, 282), (title_3x4[1], GOLD, 456)]:
        tw = d.textlength(ln, font=fm)
        d.text(((cw - tw) * 0.5 + 4, yy + 6), ln, font=fm, fill=(0, 0, 0, 185))
        d.text(((cw - tw) * 0.5, yy), ln, font=fm, fill=(*col, 255))

    fs = font("zh", 42)
    sw = d.textlength(bottom_pill, font=fs)
    d.rounded_rectangle(((cw - sw) * 0.5 - 36, 1118, (cw + sw) * 0.5 + 36, 1190), radius=36, fill=(14, 20, 32, 225), outline=(*GOLD, 210), width=3)
    d.text(((cw - sw) * 0.5, 1132), bottom_pill, font=fs, fill=(*GOLD, 255))
    c34.convert("RGB").save(out_dir / "cover_shipinhao_3x4.png")

    # 3) 6:7 WeChat feed cover (1080x1260)
    c34.crop((0, 90, 1080, 1350)).convert("RGB").save(out_dir / "cover_shipinhao_6x7.png")


def write_cinematic_publish_docs(
    out_dir: Path,
    short_title: str,
    desc_body: str,
    tags: list[str],
    pinned_comment: str,
    followup_comment: str,
    originality_md: str,
) -> None:
    tag_str = "".join(f"#{t} " for t in tags)
    push_txt = (
        "========================================\n"
        "微信视频号发布文案（暗夜暖金·纯中文对比视觉散文）\n"
        "========================================\n\n"
        f"【短标题】（{len(short_title)}字 · 零标点）\n"
        f"{short_title}\n\n"
        "【视频描述】（可直接全选复制）\n"
        f"{desc_body.strip()}\n\n"
        f"{tag_str}\n\n"
        "========================================\n"
        "【置顶首评】（发布后 1 分钟内自评置顶）\n"
        f"{pinned_comment.strip()}\n\n"
        "【5 分钟补刀神评】\n"
        f"{followup_comment.strip()}\n"
    )
    (out_dir / "push.txt").write_text(push_txt, encoding="utf-8")
    (out_dir / "ORIGINALITY.md").write_text(originality_md, encoding="utf-8")


def render_cinematic_essay(
    slug: str,
    ep_dir: Path,
    out_dir: Path,
    duration: float,
    render_frame_fn: Callable[[int, bool], Image.Image],
    hero_time_s: float,
    badge_text: str,
    title_16x9: tuple[str, str],
    title_3x4: tuple[str, str],
    bottom_pill: str,
    short_title: str,
    desc_body: str,
    tags: list[str],
    pinned_comment: str,
    followup_comment: str,
    originality_md: str,
    bgm_key_shift: int = 0,
    bgm_tempo_bpm: float = 75.0,
    share_cta: str = "",
    vertical_ratios: tuple[str, ...] = (),
    vertical_header: str = "",
    vertical_quote: str = "",
    sunrise_start_s: float = 38.5,
) -> Path:
    """Single-call end-to-end production pipeline for the solidified cinematic-essay style."""
    out_dir.mkdir(parents=True, exist_ok=True)
    wav_path = ep_dir / f"bgm_{slug}.wav"
    mp3_path = ep_dir / f"bgm_{slug}.mp3"
    synth_original_piano_bgm(wav_path, mp3_path, duration=duration, key_shift=bgm_key_shift, tempo_bpm=bgm_tempo_bpm)

    out_mp4 = out_dir / f"{slug}.mp4"
    n_frames = int(duration * FPS)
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
    for idx in range(n_frames):
        frame = render_frame_fn(idx, True)
        if share_cta:
            frame = draw_end_share_cta_on_frame(frame, share_cta, idx / FPS, duration)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg failed for {slug}")

    clean_hero = render_frame_fn(int(hero_time_s * FPS), False)
    build_seamless_covers(clean_hero, out_dir, badge_text, title_16x9, title_3x4, bottom_pill)
    write_cinematic_publish_docs(out_dir, short_title, desc_body, tags, pinned_comment, followup_comment, originality_md)

    for ratio in vertical_ratios:
        tag = ratio.replace(":", "x")
        export_vertical_from_mp4(
            src_mp4=out_mp4,
            out_mp4=out_dir / f"{slug}_{tag}.mp4",
            ratio=ratio,
            badge_text=badge_text,
            header_title=vertical_header or short_title,
            bottom_quote=vertical_quote or bottom_pill,
            share_cta=share_cta,
            sunrise_start_s=sunrise_start_s,
        )
    return out_mp4


# ---------------------------------------------------------------------------
# 4. Vertical 3:4 / 9:16 Native Wrapper & End-Frame Directed Share CTA
# ---------------------------------------------------------------------------
VERTICAL_PRESETS: dict[str, tuple[int, int]] = {
    "3:4": (1080, 1440),
    "9:16": (1080, 1920),
}

_VERT_BG_CACHE: dict[tuple[str, str], np.ndarray] = {}
_FEATHER_MASK_CACHE: dict[tuple[int, int, int], Image.Image] = {}


def _make_vertical_bg(w: int, h: int, top_rgb: tuple[int, int, int], mid_rgb: tuple[int, int, int], bot_rgb: tuple[int, int, int]) -> np.ndarray:
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    arr = np.zeros((h, w, 3), dtype=np.float32)
    hy = 0.56
    t1 = np.clip(ys / hy, 0.0, 1.0)
    t2 = np.clip((ys - hy) / (1.0 - hy), 0.0, 1.0)
    mask_top = ys <= hy
    for c in range(3):
        arr[:, :, c] = np.where(
            mask_top,
            top_rgb[c] * (1.0 - t1) + mid_rgb[c] * t1,
            mid_rgb[c] * (1.0 - t2) + bot_rgb[c] * t2,
        )
    return arr


def _get_vertical_bgs(ratio: str) -> tuple[np.ndarray, np.ndarray]:
    vw, vh = VERTICAL_PRESETS[ratio]
    if (ratio, "night") not in _VERT_BG_CACHE:
        _VERT_BG_CACHE[(ratio, "night")] = _make_vertical_bg(vw, vh, (5, 9, 18), (11, 20, 36), (5, 9, 16))
        _VERT_BG_CACHE[(ratio, "dawn")] = _make_vertical_bg(vw, vh, (20, 14, 19), (72, 42, 27), (19, 14, 15))
    return _VERT_BG_CACHE[(ratio, "night")], _VERT_BG_CACHE[(ratio, "dawn")]


def _get_feather_mask(w: int, h: int, feather: int = 40) -> Image.Image:
    key = (w, h, feather)
    if key not in _FEATHER_MASK_CACHE:
        ys = np.ones((h, 1), dtype=np.float32)
        if feather > 0:
            ramp = np.linspace(0.0, 1.0, feather, dtype=np.float32)[:, None] ** 1.4
            ys[:feather] = ramp
            ys[-feather:] = ramp[::-1]
        alpha = np.repeat((ys * 255.0).astype(np.uint8), w, axis=1)
        _FEATHER_MASK_CACHE[key] = Image.fromarray(alpha, mode="L")
    return _FEATHER_MASK_CACHE[key]


def draw_end_share_cta_on_frame(
    frame: Image.Image,
    share_cta: str,
    t: float,
    duration: float,
    lead_sec: float = 6.5,
) -> Image.Image:
    """Subtle warm-gold directed share prompt during the final seconds of a 16:9 frame."""
    if not share_cta or t < duration - lead_sec:
        return frame
    fade_in = ease_out((t - (duration - lead_sec)) / 0.85)
    fade_out = clamp((duration - t) / 0.35)
    alpha = int(235 * min(fade_in, fade_out))
    if alpha <= 4:
        return frame
    out = frame.convert("RGBA")
    d = ImageDraw.Draw(out, "RGBA")
    f_cta = font("zh", 22)
    tw = d.textlength(share_cta, font=f_cta)
    w, h = out.size
    px = (w - tw) * 0.5
    py = h - 56
    d.rounded_rectangle(
        (px - 24, py - 8, px + tw + 24, py + 32),
        radius=20,
        fill=(14, 18, 28, int(alpha * 0.78)),
        outline=(*GOLD, int(alpha * 0.85)),
        width=2,
    )
    d.text((px, py), share_cta, font=f_cta, fill=(*GOLD, alpha))
    return out.convert("RGB")


def compose_vertical_frame(
    frame_16x9: Image.Image,
    ratio: str = "3:4",
    t: float = 0.0,
    duration: float = 54.0,
    badge_text: str = "",
    header_title: str = "",
    bottom_quote: str = "",
    share_cta: str = "",
    sunrise_start_s: float = 38.5,
) -> Image.Image:
    """Wrap a 1280x720 cinematic-essay frame into a zero-black-bar 3:4 or 9:16 WeChat Channels canvas."""
    if ratio not in VERTICAL_PRESETS:
        raise ValueError(f"Unsupported ratio {ratio}; choose from {list(VERTICAL_PRESETS)}")
    vw, vh = VERTICAL_PRESETS[ratio]
    bg_night, bg_dawn = _get_vertical_bgs(ratio)
    warm_mix = ease_io((t - sunrise_start_s) / 2.6) if t > sunrise_start_s else 0.0
    bg_arr = (bg_night * (1.0 - warm_mix) + bg_dawn * warm_mix).astype(np.uint8)
    canvas = Image.fromarray(bg_arr, mode="RGB").convert("RGBA")

    # Scale 16:9 cinema strip to full 1080px width (1080x608) with seamless top/bottom feathering
    scaled_w = vw
    scaled_h = int(round(vw * frame_16x9.height / frame_16x9.width))
    cinema = frame_16x9.resize((scaled_w, scaled_h), Image.Resampling.LANCZOS).convert("RGBA")
    mask = _get_feather_mask(scaled_w, scaled_h, feather=38)
    cinema_y = (vh - scaled_h) // 2 + (10 if ratio == "3:4" else -40)
    canvas.paste(cinema, (0, cinema_y), mask)

    d = ImageDraw.Draw(canvas, "RGBA")
    accent = lerp_rgb(SILVER, GOLD, 0.35 + 0.65 * warm_mix)

    # Upper safe zone: subtle series pill + clean title (keeps clear of top 10% WeChat HUD)
    top_y = 148 if ratio == "3:4" else 230
    if badge_text:
        fb = font("zh", 26)
        bw = d.textlength(badge_text, font=fb)
        d.rounded_rectangle(
            ((vw - bw) * 0.5 - 24, top_y, (vw + bw) * 0.5 + 24, top_y + 44),
            radius=22,
            fill=(16, 24, 38, 210),
            outline=(*GOLD, 195),
            width=2,
        )
        d.text(((vw - bw) * 0.5, top_y + 8), badge_text, font=fb, fill=(*GOLD, 245))
        top_y += 66

    if header_title:
        f_size = 48 if len(header_title) <= 13 else 40
        fh = font("cover", f_size)
        hw = d.textlength(header_title, font=fh)
        d.text(((vw - hw) * 0.5 + 3, top_y + 3), header_title, font=fh, fill=(0, 0, 0, 160))
        d.text(((vw - hw) * 0.5, top_y), header_title, font=fh, fill=(*WHITE, 245))
        # Subtle hairline divider
        d.line(((vw * 0.5 - 88, top_y + f_size + 22), (vw * 0.5 + 88, top_y + f_size + 22)), fill=(*accent, 120), width=2)

    # Lower safe zone (above WeChat Channels bottom ~240px description HUD)
    bot_anchor = cinema_y + scaled_h + (86 if ratio == "3:4" else 118)
    cta_start = max(duration - 6.8, sunrise_start_s + 2.0)
    cta_mix = ease_out((t - cta_start) / 0.9) if (share_cta and t >= cta_start) else 0.0

    if bottom_quote and cta_mix < 0.98:
        qa = int(215 * (1.0 - cta_mix))
        fq = font("zh", 28)
        qw = d.textlength(bottom_quote, font=fq)
        qcol = lerp_rgb(SILVER, WARM_SUB, warm_mix)
        d.text(((vw - qw) * 0.5, bot_anchor), bottom_quote, font=fq, fill=(*qcol, qa))

    if share_cta and cta_mix > 0.02:
        ca = int(250 * cta_mix)
        fc = font("zh", 30 if len(share_cta) <= 22 else 26)
        cw = d.textlength(share_cta, font=fc)
        pad_x = 34
        box_y = bot_anchor - 12
        d.rounded_rectangle(
            ((vw - cw) * 0.5 - pad_x, box_y, (vw + cw) * 0.5 + pad_x, box_y + 62),
            radius=31,
            fill=(18, 22, 34, int(ca * 0.88)),
            outline=(*GOLD, ca),
            width=3,
        )
        d.text(((vw - cw) * 0.5, box_y + 14), share_cta, font=fc, fill=(*GOLD, ca))

    return canvas.convert("RGB")


def export_vertical_from_mp4(
    src_mp4: Path,
    out_mp4: Path,
    ratio: str = "3:4",
    badge_text: str = "",
    header_title: str = "",
    bottom_quote: str = "",
    share_cta: str = "",
    sunrise_start_s: float = 38.5,
) -> Path:
    """Convert any existing 16:9 cinematic-essay MP4 into a native 3:4 or 9:16 WeChat Channels MP4."""
    import json as _json

    probe = subprocess.check_output(
        [
            "/opt/homebrew/bin/ffprobe", "-v", "error",
            "-show_entries", "format=duration:stream=width,height,r_frame_rate,codec_type",
            "-of", "json", str(src_mp4),
        ]
    ).decode("utf-8")
    info = _json.loads(probe)
    duration = float(info["format"]["duration"])
    vstream = next(s for s in info["streams"] if s["codec_type"] == "video")
    sw, sh = int(vstream["width"]), int(vstream["height"])
    fps_parts = str(vstream["r_frame_rate"]).split("/")
    fps = float(fps_parts[0]) / float(fps_parts[1]) if len(fps_parts) == 2 else float(fps_parts[0])
    vw, vh = VERTICAL_PRESETS[ratio]

    dec_cmd = [
        "/opt/homebrew/bin/ffmpeg", "-v", "error",
        "-i", str(src_mp4),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    enc_cmd = [
        "/opt/homebrew/bin/ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{vw}x{vh}", "-pix_fmt", "rgb24", "-r", f"{fps:.3f}",
        "-i", "-",
        "-i", str(src_mp4),
        "-map", "0:v:0", "-map", "1:a:0?",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ]
    dec = subprocess.Popen(dec_cmd, stdout=subprocess.PIPE)
    enc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE)
    assert dec.stdout is not None and enc.stdin is not None
    frame_bytes = sw * sh * 3
    idx = 0
    try:
        while True:
            buf = dec.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            src_img = Image.frombytes("RGB", (sw, sh), buf)
            vert_img = compose_vertical_frame(
                src_img,
                ratio=ratio,
                t=idx / fps,
                duration=duration,
                badge_text=badge_text,
                header_title=header_title,
                bottom_quote=bottom_quote,
                share_cta=share_cta,
                sunrise_start_s=sunrise_start_s,
            )
            enc.stdin.write(vert_img.tobytes())
            idx += 1
    finally:
        dec.stdout.close()
        enc.stdin.close()
        dec_rc = dec.wait()
        enc_rc = enc.wait()
    if dec_rc != 0 or enc_rc != 0:
        raise RuntimeError(f"Vertical export failed ({ratio}): dec={dec_rc}, enc={enc_rc}")
    return out_mp4


def load_hook_frames_from_mp4(mp4_path: Path) -> list[Image.Image]:
    """Decode a pre-rendered Three.js 0-5s 3D hook MP4 (1280x720) into RGB PIL frames for seamless Act 1 compositing."""
    cmd = [
        "/opt/homebrew/bin/ffmpeg",
        "-v",
        "error",
        "-i",
        str(mp4_path),
        "-vf",
        f"scale={W}:{H},fps={FPS}",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-",
    ]
    raw = subprocess.check_output(cmd)
    frame_bytes = W * H * 3
    count = len(raw) // frame_bytes
    return [
        Image.frombytes("RGB", (W, H), raw[i * frame_bytes : (i + 1) * frame_bytes])
        for i in range(count)
    ]


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Cinematic Essay vertical exporter for WeChat Channels")
    ap.add_argument("src_mp4", type=Path)
    ap.add_argument("out_mp4", type=Path)
    ap.add_argument("--ratio", choices=list(VERTICAL_PRESETS.keys()), default="3:4")
    ap.add_argument("--badge", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--quote", default="")
    ap.add_argument("--share-cta", default="")
    ap.add_argument("--sunrise", type=float, default=38.5)
    args = ap.parse_args()
    out_p = export_vertical_from_mp4(
        src_mp4=args.src_mp4,
        out_mp4=args.out_mp4,
        ratio=args.ratio,
        badge_text=args.badge,
        header_title=args.title,
        bottom_quote=args.quote,
        share_cta=args.share_cta,
        sunrise_start_s=args.sunrise,
    )
    print(f"Exported vertical video: {out_p}")
