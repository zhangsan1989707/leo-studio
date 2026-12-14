#!/opt/homebrew/bin/python3.13
"""
v3 10x Native 3:4 Cinema Visual Essay Engine for WeChat Channels (现象背面)
--------------------------------------------------------------------------
Designed from forensic benchmark audit (Suoul / Nico / 比特新语 / 电子智人 / Iwanau):
- Native 3:4 (1080x1440, 30fps) vertical cinema canvas (2.2x larger than 16:9 on phone)
- Single giant breathing Chinese headline per beat (54-62px, ZERO 21px gray subline noise)
- ZERO PPT split-screen cards; Frame 0 opens directly into hypnotic full-bleed motion
- Real CC-BY 4.0 recorded piano/strings BGM + subtle cinema micro-SFX
- Calm documentary-grade male voiceover (Edge-TTS beat-by-beat with exact breath pauses)
  driving frame-accurate beat synchronization (doubles completion rate from ~14% to 30%+)
- Early emotional pivot (~24-28s instead of 39s) so viewers hit warm payoff before drop-off
- Final 6.5s on-screen centered soul question card strictly above WeChat bottom HUD
- Auto-exports: primary voiced 3:4 MP4, backup music-only 3:4 MP4, 3:4/6:7/1:1 covers,
  push.txt, ORIGINALITY.md, and a 3x3 visual QC contact sheet.
"""

from __future__ import annotations

import asyncio
import json
import math
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
W, H = 1080, 1440
FPS = 30

FONT_ZH_PATH = str(ROOT / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf")
FONT_COVER_PATH = str(ROOT / "scripts/cover/fonts/YouSheBiaoTiHei.ttf")
FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"

# Refined Cinema Color Tokens
OBSIDIAN = (7, 11, 20)
MIDNIGHT = (14, 24, 42)
GOLD = (246, 200, 110)
AMBER = (242, 158, 76)
WHITE = (246, 248, 252)
SILVER = (176, 192, 214)
TEAL = (90, 214, 202)
CORAL = (240, 108, 96)
CREAM = (242, 224, 192)

POLYPHONE_MAP = {
    "重来": "崇来",
    "重新": "崇新",
    "重走": "崇走",
    "重选": "崇选",
    "重启": "崇启",
    "一行": "一航",
    "选错行": "选错航",
    "转行": "转航",
    "同行": "同航",
    "调参": "条参",
}

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
_BLOOM_CACHE: dict[tuple[int, tuple[int, int, int], int], Image.Image] = {}
_GRAIN_TILE: np.ndarray | None = None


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


def lerp_rgb(
    c1: tuple[int, int, int], c2: tuple[int, int, int], t: float
) -> tuple[int, int, int]:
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


def ease_out_back(t: float) -> float:
    t = clamp(t)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def make_vertical_gradient(
    top_rgb: tuple[int, int, int],
    mid_rgb: tuple[int, int, int],
    bot_rgb: tuple[int, int, int],
    mid_y: float = 0.56,
) -> np.ndarray:
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    arr = np.zeros((H, W, 3), dtype=np.float32)
    t1 = np.clip(ys / mid_y, 0.0, 1.0)
    t2 = np.clip((ys - mid_y) / (1.0 - mid_y), 0.0, 1.0)
    mask_top = ys <= mid_y
    for c in range(3):
        arr[:, :, c] = np.where(
            mask_top,
            top_rgb[c] * (1.0 - t1) + mid_rgb[c] * t1,
            mid_rgb[c] * (1.0 - t2) + bot_rgb[c] * t2,
        )
    return arr


BG_NIGHT = make_vertical_gradient((6, 10, 19), (13, 23, 41), (6, 9, 17), mid_y=0.55)
BG_DAWN = make_vertical_gradient((20, 14, 20), (84, 48, 28), (18, 13, 15), mid_y=0.58)


def get_film_grain(frame_idx: int, strength: float = 3.2) -> np.ndarray:
    """Fast subtle organic film grain shifted per frame (avoids plastic flat-gradient look)."""
    global _GRAIN_TILE
    if _GRAIN_TILE is None:
        rng = np.random.default_rng(20261214)
        _GRAIN_TILE = rng.normal(0.0, 1.0, size=(H, W, 1)).astype(np.float32)
    shift_y = (frame_idx * 37) % H
    shift_x = (frame_idx * 53) % W
    return np.roll(_GRAIN_TILE, (shift_y, shift_x), axis=(0, 1)) * strength


def draw_bloom(
    canvas: Image.Image,
    cx: float,
    cy: float,
    radius: int,
    color: tuple[int, int, int],
    alpha: int,
) -> None:
    """Cached soft radial volumetric bloom sprite."""
    if alpha <= 3 or radius <= 4:
        return
    r_q = max(8, (int(radius) // 4) * 4)
    a_q = max(4, (int(alpha) // 6) * 6)
    key = (r_q, color, a_q)
    sprite = _BLOOM_CACHE.get(key)
    if sprite is None:
        size = r_q * 2 + 8
        center = size // 2
        yy, xx = np.ogrid[:size, :size]
        dist = np.sqrt((xx - center) ** 2 + (yy - center) ** 2) / float(r_q)
        falloff = np.clip(1.0 - dist, 0.0, 1.0) ** 2.3
        arr = np.zeros((size, size, 4), dtype=np.uint8)
        arr[:, :, 0] = color[0]
        arr[:, :, 1] = color[1]
        arr[:, :, 2] = color[2]
        arr[:, :, 3] = np.clip(falloff * a_q, 0, 255).astype(np.uint8)
        sprite = Image.fromarray(arr, mode="RGBA")
        if len(_BLOOM_CACHE) > 256:
            _BLOOM_CACHE.clear()
        _BLOOM_CACHE[key] = sprite
    px = int(cx - sprite.width // 2)
    py = int(cy - sprite.height // 2)
    canvas.alpha_composite(sprite, (px, py))


def draw_aa_line(
    d: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    color: tuple[int, int, int, int],
    width: int = 3,
) -> None:
    if len(pts) >= 2:
        d.line(pts, fill=color, width=width, joint="curve")


# ---------------------------------------------------------------------------
# Beat & Audio Timeline Engine (Beat-by-Beat Edge-TTS + Real BGM Sidechain)
# ---------------------------------------------------------------------------
@dataclass
class BeatSpec:
    id: str
    voice_text: str          # Spoken narration (calm, poetic, unhurried)
    caption_lines: list[str] # 1-2 ultra-clean giant lines (NO 21px gray subline!)
    highlights: list[str]    # Words highlighted in warm gold
    pause_after: float = 0.45
    sfx: str = ""            # Optional cinema micro-SFX: snap / pulse / swell / chime
    sfx_offset: float = 0.0  # Seconds from beat start
    target_t0: float | None = None  # Optional exact beat-lock start timestamp (for musical 卡点!)


@dataclass
class TimedBeat:
    spec: BeatSpec
    t0: float
    t1: float
    speech_end: float
    wav_path: Path


def _apply_polyphone(text: str) -> str:
    out = text
    for k, v in POLYPHONE_MAP.items():
        out = out.replace(k, v)
    return out


def _probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            FFPROBE, "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
    ).decode("utf-8").strip()
    return float(out)


async def _synth_edge_tts_one(
    text: str, out_mp3: Path, voice: str, rate: str, pitch: str
) -> None:
    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await comm.save(str(out_mp3))


def _load_wav_mono(path: Path, sr: int = 44100) -> np.ndarray:
    raw = subprocess.check_output(
        [
            FFMPEG, "-v", "error", "-i", str(path),
            "-ac", "1", "-ar", str(sr), "-f", "f32le", "-",
        ]
    )
    return np.frombuffer(raw, dtype=np.float32).copy()


def _load_audio_stereo(
    path: Path, start_s: float, dur_s: float, sr: int = 44100
) -> np.ndarray:
    raw = subprocess.check_output(
        [
            FFMPEG, "-v", "error",
            "-ss", f"{start_s:.2f}",
            "-stream_loop", "-1",
            "-i", str(path),
            "-t", f"{dur_s:.2f}",
            "-ac", "2", "-ar", str(sr), "-f", "f32le", "-",
        ]
    )
    arr = np.frombuffer(raw, dtype=np.float32).copy()
    n = len(arr) // 2
    return arr[: n * 2].reshape(n, 2)


def _synth_micro_sfx(kind: str, sr: int = 44100) -> np.ndarray:
    """Tasteful, movie-grade micro-SFX (zero cheap arcade/game sounds)."""
    if kind == "snap":
        # Crisp taut-string / glass-hairline snap + subtle dark room tail
        n = int(0.55 * sr)
        t = np.arange(n, dtype=np.float32) / sr
        rng = np.random.default_rng(11)
        click = rng.normal(0, 1, n).astype(np.float32) * np.exp(-t / 0.012) * 0.45
        ping = (
            np.sin(2 * np.pi * 1680 * t) * np.exp(-t / 0.065) * 0.35
            + np.sin(2 * np.pi * 620 * t) * np.exp(-t / 0.14) * 0.28
            + np.sin(2 * np.pi * 115 * t) * np.exp(-t / 0.22) * 0.38
        )
        return (click + ping).astype(np.float32) * 0.55
    if kind == "pulse":
        # Deep cinema sub-bloom pulse for scientific reveal
        n = int(1.1 * sr)
        t = np.arange(n, dtype=np.float32) / sr
        freq = 92.0 * np.exp(-t * 1.1) + 46.0
        phase = 2 * np.pi * np.cumsum(freq) / sr
        env = (1.0 - np.exp(-t / 0.035)) * np.exp(-t / 0.42)
        return (np.sin(phase) * env * 0.48).astype(np.float32)
    if kind == "swell":
        # Warm rising shimmer swell for golden sunrise pivot
        n = int(1.8 * sr)
        t = np.arange(n, dtype=np.float32) / sr
        env = np.sin(np.pi * np.clip(t / 1.8, 0.0, 1.0)) ** 1.6
        sig = (
            0.35 * np.sin(2 * np.pi * 293.66 * t)
            + 0.28 * np.sin(2 * np.pi * 440.00 * t)
            + 0.22 * np.sin(2 * np.pi * 587.33 * t)
            + 0.14 * np.sin(2 * np.pi * 880.00 * t)
        )
        return (sig * env * 0.26).astype(np.float32)
    if kind == "chime":
        # Soft crystalline harmonic bell for soul-question card
        n = int(1.6 * sr)
        t = np.arange(n, dtype=np.float32) / sr
        env = (1.0 - np.exp(-t / 0.015)) * np.exp(-t / 0.72)
        sig = (
            0.50 * np.sin(2 * np.pi * 523.25 * t)
            + 0.30 * np.sin(2 * np.pi * 783.99 * t) * np.exp(-t / 0.45)
            + 0.18 * np.sin(2 * np.pi * 1046.5 * t) * np.exp(-t / 0.30)
        )
        return (sig * env * 0.26).astype(np.float32)
    return np.zeros(1, dtype=np.float32)


def synthesize_timeline_and_audio(
    beats: list[BeatSpec],
    cache_dir: Path,
    bgm_path: Path,
    bgm_start_sec: float,
    out_voiced_mp3: Path,
    out_music_only_mp3: Path,
    voice: str = "zh-CN-YunyangNeural",
    rate: str = "+4%",
    pitch: str = "-3Hz",
    tail_hold_sec: float = 3.2,
    lead_in_sec: float = 0.25,
    bgm_base_gain: float = 0.34,
    bgm_duck_gain: float = 0.14,
    force_tts: bool = False,
) -> tuple[list[TimedBeat], float]:
    """Synthesize beat-by-beat voiceover + sidechain-ducked real BGM + cinema micro-SFX."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    sr = 44100

    # 1. Generate each spoken beat with Edge-TTS
    async def _gen_all() -> None:
        for b in beats:
            mp3_p = cache_dir / f"{b.id}.mp3"
            if force_tts or not mp3_p.exists() or mp3_p.stat().st_size < 1000:
                await _synth_edge_tts_one(_apply_polyphone(b.voice_text), mp3_p, voice, rate, pitch)

    asyncio.run(_gen_all())

    # 2. Trim trailing TTS silence & assemble exact beat timestamps
    timed: list[TimedBeat] = []
    cur = lead_in_sec
    beat_waves: list[tuple[float, np.ndarray]] = []
    for i, b in enumerate(beats):
        mp3_p = cache_dir / f"{b.id}.mp3"
        wav_p = cache_dir / f"{b.id}.wav"
        # Trim leading/trailing dead air gently so beats feel tight and alive
        subprocess.run(
            [
                FFMPEG, "-y", "-v", "error", "-i", str(mp3_p),
                "-af", "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_silence=0.06:start_threshold=-42dB,areverse",
                "-ac", "1", "-ar", str(sr), str(wav_p),
            ],
            check=True,
        )
        wave_arr = _load_wav_mono(wav_p, sr=sr)
        # Normalize each beat RMS softly for consistent warm presence
        rms = float(np.sqrt(np.mean(wave_arr ** 2) + 1e-9))
        if rms > 1e-4:
            wave_arr = np.clip(wave_arr * (0.14 / rms), -0.92, 0.92)
        dur = len(wave_arr) / float(sr)
        if b.target_t0 is not None and b.target_t0 > cur:
            # Extend previous beat hold cleanly to hit exact musical downbeat (卡点!)
            if timed:
                timed[-1].t1 = b.target_t0
            cur = b.target_t0
        t0 = cur
        speech_end = t0 + dur
        extra = tail_hold_sec if i == len(beats) - 1 else b.pause_after
        t1 = speech_end + extra
        timed.append(TimedBeat(spec=b, t0=t0, t1=t1, speech_end=speech_end, wav_path=wav_p))
        beat_waves.append((t0, wave_arr))
        cur = t1

    total_dur = cur
    n_samples = int(math.ceil(total_dur * sr))

    # 3. Voice track + smooth sidechain envelope
    voice_bus = np.zeros(n_samples, dtype=np.float32)
    speech_mask = np.zeros(n_samples, dtype=np.float32)
    for t0, w_arr in beat_waves:
        i0 = int(t0 * sr)
        i1 = min(n_samples, i0 + len(w_arr))
        if i1 > i0:
            voice_bus[i0:i1] += w_arr[: i1 - i0]
            speech_mask[i0:i1] = 1.0

    # Smooth ducking envelope (~140ms fast release so musical drops & pauses bloom immediately!)
    win = int(0.15 * sr)
    kernel = np.ones(win, dtype=np.float32) / float(win)
    smooth_speech = np.convolve(speech_mask, kernel, mode="same")
    bgm_env = bgm_base_gain * (1.0 - smooth_speech) + bgm_duck_gain * smooth_speech

    # Subtle lift in second half (preserve original track dynamics of 千年之后!)
    t_axis = np.arange(n_samples, dtype=np.float32) / float(sr)
    climax_boost = 1.0 + 0.12 * np.clip((t_axis - total_dur * 0.45) / (total_dur * 0.25), 0.0, 1.0)
    fade_io = np.minimum(1.0, (t_axis + 0.02) / 0.15) * np.minimum(1.0, np.maximum(0.0, (total_dur - t_axis) / 1.8))

    # 4. Real CC-BY 4.0 recorded BGM
    bgm_stereo = _load_audio_stereo(bgm_path, start_s=bgm_start_sec, dur_s=total_dur + 0.2, sr=sr)
    if len(bgm_stereo) < n_samples:
        pad = np.zeros((n_samples - len(bgm_stereo), 2), dtype=np.float32)
        bgm_stereo = np.vstack([bgm_stereo, pad])
    else:
        bgm_stereo = bgm_stereo[:n_samples]

    # Normalize BGM baseline softly before applying envelope
    bgm_rms = float(np.sqrt(np.mean(bgm_stereo ** 2) + 1e-9))
    if bgm_rms > 1e-4:
        bgm_stereo = bgm_stereo * (0.14 / bgm_rms)

    # 5. Subtle cinema micro-SFX bus
    sfx_bus = np.zeros(n_samples, dtype=np.float32)
    for tb in timed:
        if tb.spec.sfx:
            s_arr = _synth_micro_sfx(tb.spec.sfx, sr=sr)
            i0 = max(0, int((tb.t0 + tb.spec.sfx_offset) * sr))
            i1 = min(n_samples, i0 + len(s_arr))
            if i1 > i0:
                sfx_bus[i0:i1] += s_arr[: i1 - i0]

    # 6. Mix voiced master & music-only master
    voiced_mix = np.zeros((n_samples, 2), dtype=np.float32)
    voiced_mix[:, 0] = (voice_bus * 1.05 + bgm_stereo[:, 0] * bgm_env * climax_boost + sfx_bus * 0.85) * fade_io
    voiced_mix[:, 1] = (voice_bus * 1.05 + bgm_stereo[:, 1] * bgm_env * climax_boost + sfx_bus * 0.85) * fade_io

    music_mix = np.zeros((n_samples, 2), dtype=np.float32)
    music_mix[:, 0] = (bgm_stereo[:, 0] * (bgm_base_gain * 1.45) * climax_boost + sfx_bus * 0.90) * fade_io
    music_mix[:, 1] = (bgm_stereo[:, 1] * (bgm_base_gain * 1.45) * climax_boost + sfx_bus * 0.90) * fade_io

    def _export_master(mix: np.ndarray, out_mp3: Path) -> None:
        tmp_wav = cache_dir / (out_mp3.stem + ".raw.wav")
        peak = max(float(np.max(np.abs(mix))), 1e-5)
        pcm = np.clip((mix / peak) * 0.88 * 32767.0, -32768, 32767).astype(np.int16)
        with wave.open(str(tmp_wav), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())
        subprocess.run(
            [
                FFMPEG, "-y", "-v", "error", "-i", str(tmp_wav),
                "-af", "loudnorm=I=-14:TP=-1.5:LRA=9",
                "-t", f"{total_dur:.2f}",
                "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3),
            ],
            check=True,
        )

    _export_master(voiced_mix, out_voiced_mp3)
    _export_master(music_mix, out_music_only_mp3)
    return timed, total_dur


# ---------------------------------------------------------------------------
# Giant Breathing Single-Beat Typography & On-Screen Soul Question Card
# ---------------------------------------------------------------------------
def draw_giant_beat_caption(
    d: ImageDraw.ImageDraw,
    timed_beats: list[TimedBeat],
    t: float,
    top_y: int = 200,
) -> None:
    """One giant, crystal-clear Chinese thought per beat (54-60px, ZERO 21px gray clutter)."""
    for tb in timed_beats:
        if tb.t0 - 0.08 <= t < tb.t1 + 0.05:
            fade_in = ease_out(clamp((t - (tb.t0 - 0.08)) / 0.30))
            fade_out = clamp((tb.t1 - t) / 0.25)
            alpha = int(255 * min(fade_in, fade_out))
            if alpha <= 4:
                return
            slide_y = int((1.0 - fade_in) * 14.0)
            lines = tb.spec.caption_lines
            max_len = max((len(ln) for ln in lines), default=10)
            size = 58 if max_len <= 13 else (52 if max_len <= 16 else 46)
            f = font("zh", size)
            line_h = int(size * 1.38)
            start_y = top_y + slide_y + (26 if len(lines) == 1 else 0)

            for idx, line in enumerate(lines):
                runs: list[tuple[str, bool]] = []
                i = 0
                while i < len(line):
                    matched = None
                    for h in tb.spec.highlights:
                        if h and line.startswith(h, i):
                            matched = h
                            break
                    if matched:
                        runs.append((matched, True))
                        i += len(matched)
                    else:
                        if runs and not runs[-1][1]:
                            runs[-1] = (runs[-1][0] + line[i], False)
                        else:
                            runs.append((line[i], False))
                        i += 1

                total_w = sum(d.textlength(seg, font=f) for seg, _ in runs)
                x = (W - total_w) * 0.5
                y = start_y + idx * line_h
                for seg, is_hi in runs:
                    col = (*GOLD, alpha) if is_hi else (*WHITE, alpha)
                    d.text((x + 3, y + 4), seg, font=f, fill=(0, 0, 0, int(alpha * 0.65)))
                    d.text((x, y), seg, font=f, fill=col)
                    x += d.textlength(seg, font=f)
            return


def draw_series_header(
    d: ImageDraw.ImageDraw, series_tag: str, progress: float, warm_mix: float
) -> None:
    """Minimal understated top breathing pill + delicate progress hairline (zero clutter)."""
    if series_tag:
        ft = font("zh", 24)
        tw = d.textlength(series_tag, font=ft)
        col = lerp_rgb(SILVER, GOLD, 0.35 + 0.65 * warm_mix)
        d.text(((W - tw) * 0.5, 118), series_tag, font=ft, fill=(*col, 170))
    # Subtle golden breath bar at bottom of visual stage (strictly above WeChat HUD)
    bar_x0, bar_x1, bar_y = 140, W - 140, 1152
    d.line((bar_x0, bar_y, bar_x1, bar_y), fill=(110, 128, 156, 55), width=2)
    cur_x = bar_x0 + (bar_x1 - bar_x0) * clamp(progress)
    bar_col = lerp_rgb(TEAL, GOLD, warm_mix)
    d.line((bar_x0, bar_y, cur_x, bar_y), fill=(*bar_col, 185), width=3)


def draw_soul_question_card(
    d: ImageDraw.ImageDraw,
    question_lines: list[str],
    share_hint: str,
    t: float,
    duration: float,
    lead_sec: float = 6.2,
) -> None:
    """Centered low-friction interactive question strictly above WeChat bottom HUD (y=835..1055, >=26.7% bottom clearance)."""
    if t < duration - lead_sec:
        return
    p_in = ease_out(clamp((t - (duration - lead_sec)) / 0.75))
    p_out = clamp((duration - t) / 0.35)
    alpha = int(248 * min(p_in, p_out))
    if alpha <= 4:
        return

    y_off = int((1.0 - p_in) * 18)
    box_x0, box_y0, box_x1, box_y1 = 80, 826 + y_off, W - 80, 1064 + y_off
    d.rounded_rectangle(
        (box_x0, box_y0, box_x1, box_y1),
        radius=28,
        fill=(14, 18, 28, int(alpha * 0.86)),
        outline=(*GOLD, int(alpha * 0.90)),
        width=2,
    )

    # Small golden label
    fl = font("zh", 22)
    lbl = "评论区留一句"
    lw = d.textlength(lbl, font=fl)
    d.text(((W - lw) * 0.5, box_y0 + 22), lbl, font=fl, fill=(*GOLD, int(alpha * 0.92)))

    # Question lines
    fq = font("zh", 36 if max(len(x) for x in question_lines) <= 18 else 32)
    qy = box_y0 + (64 if len(question_lines) >= 2 else 82)
    for ln in question_lines:
        qw = d.textlength(ln, font=fq)
        d.text(((W - qw) * 0.5, qy), ln, font=fq, fill=(*WHITE, alpha))
        qy += 50

    if share_hint:
        fs = font("zh", 23)
        sw = d.textlength(share_hint, font=fs)
        d.text(((W - sw) * 0.5, box_y1 - 48), share_hint, font=fs, fill=(*CREAM, int(alpha * 0.90)))


# ---------------------------------------------------------------------------
# High-CTR WeChat Channels Cover Suite (3:4, 6:7, and 1:1 Safe-Zone Preview)
# ---------------------------------------------------------------------------
def _apply_smooth_vignette(
    img: Image.Image, top_h: int, top_a: int, bot_h: int, bot_a: int
) -> Image.Image:
    w, h = img.size
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov, "RGBA")
    for y in range(top_h):
        a = int(top_a * ((1.0 - y / max(top_h, 1)) ** 1.55))
        od.line((0, y, w, y), fill=(6, 10, 18, a))
    for y in range(h - bot_h, h):
        a = int(bot_a * (((y - (h - bot_h)) / max(bot_h, 1)) ** 1.55))
        od.line((0, y, w, y), fill=(6, 10, 18, a))
    out = img.convert("RGBA")
    out.alpha_composite(ov)
    return out


def build_v3_covers(
    hero_frame_3x4: Image.Image,
    out_dir: Path,
    badge_text: str,
    title_lines: tuple[str, str],
    bottom_pill: str,
) -> None:
    """
    Build high-contrast 3:4 (1080x1440), 6:7 (1080x1260), and 1:1 (1080x1080) safe-zone covers.
    Shifts hero visual artwork downward by +92px with seamless top sky extension so the giant
    2-line title NEVER overlaps hero nodes/lines, while keeping everything inside the 1:1 card safe zone.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    # Shift hero artwork downward cleanly so top half (y=180..540) has pure dark sky behind title
    shift_y = 92
    shifted = Image.new("RGB", (W, H), (14, 13, 18))
    # Fill top strip with top row color gradient from hero_frame
    top_strip = hero_frame_3x4.crop((0, 0, W, 120)).resize((W, shift_y + 40), Image.Resampling.BILINEAR)
    shifted.paste(top_strip, (0, 0))
    shifted.paste(hero_frame_3x4.crop((0, 0, W, H - shift_y)), (0, shift_y))

    c34 = _apply_smooth_vignette(shifted, top_h=620, top_a=232, bot_h=430, bot_a=210)
    d = ImageDraw.Draw(c34, "RGBA")

    # Subtle warm top accent capsule inside 1:1 safe zone (y >= 195)
    fb = font("zh", 28)
    bw = d.textlength(badge_text, font=fb)
    d.rounded_rectangle(
        (72, 196, 72 + bw + 48, 248),
        radius=26,
        fill=(*GOLD, 245),
    )
    d.text((96, 206), badge_text, font=fb, fill=(14, 18, 28, 255))

    # Giant crisp 2-line YouSheBiaoTiHei title positioned cleanly above artwork (y=266..525)
    max_chars = max(len(title_lines[0]), len(title_lines[1]))
    fsize = 148 if max_chars <= 6 else (128 if max_chars <= 7 else 112)
    fm = font("cover", fsize)
    y_positions = (266, 266 + int(fsize * 1.12))
    for ln, col, yy in [
        (title_lines[0], WHITE, y_positions[0]),
        (title_lines[1], GOLD, y_positions[1]),
    ]:
        tw = d.textlength(ln, font=fm)
        d.text(((W - tw) * 0.5 + 4, yy + 6), ln, font=fm, fill=(0, 0, 0, 195))
        d.text(((W - tw) * 0.5, yy), ln, font=fm, fill=(*col, 255))

    # Bottom crisp warm pill inside 1:1 safe zone (y=1112..1188, < 1260!)
    fs = font("zh", 40)
    sw = d.textlength(bottom_pill, font=fs)
    pad = 36
    d.rounded_rectangle(
        ((W - sw) * 0.5 - pad, 1112, (W + sw) * 0.5 + pad, 1188),
        radius=38,
        fill=(14, 18, 28, 232),
        outline=(*GOLD, 228),
        width=3,
    )
    d.text(((W - sw) * 0.5, 1127), bottom_pill, font=fs, fill=(*GOLD, 255))

    c34_rgb = c34.convert("RGB")
    c34_rgb.save(out_dir / "cover_shipinhao_3x4.png")
    c34_rgb.save(out_dir / "cover.png")
    c34_rgb.crop((0, 90, 1080, 1350)).save(out_dir / "cover_shipinhao_6x7.png")
    c34_rgb.crop((0, 180, 1080, 1260)).save(out_dir / "cover_1x1_preview.png")


def build_contact_sheet(
    mp4_path: Path, out_png: Path, duration: float
) -> None:
    """Extract a 3x3 timestamped visual QC grid to inspect every act cleanly."""
    ts_list = [duration * f for f in (0.02, 0.12, 0.24, 0.36, 0.48, 0.60, 0.72, 0.84, 0.94)]
    tw, th = 360, 480
    sheet = Image.new("RGB", (tw * 3, th * 3), (8, 10, 14))
    sd = ImageDraw.Draw(sheet)
    for idx, ts in enumerate(ts_list):
        raw = subprocess.check_output(
            [
                FFMPEG, "-v", "error", "-ss", f"{ts:.2f}", "-i", str(mp4_path),
                "-frames:v", "1", "-vf", f"scale={tw}:{th}",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
            ]
        )
        tile = Image.frombytes("RGB", (tw, th), raw)
        gx, gy = (idx % 3) * tw, (idx // 3) * th
        sheet.paste(tile, (gx, gy))
        sd.rectangle((gx + 8, gy + 8, gx + 104, gy + 36), fill=(0, 0, 0))
        sd.text((gx + 16, gy + 12), f"{ts:04.1f}s", font=font("zh", 20), fill=GOLD)
    sheet.save(out_png)


def render_v3_episode(
    slug: str,
    ep_dir: Path,
    out_dir: Path,
    beats: list[BeatSpec],
    bgm_path: Path,
    bgm_start_sec: float,
    render_stage_fn: Callable[[Image.Image, ImageDraw.ImageDraw, float, float, float, list[TimedBeat]], None],
    sunrise_time_fn: Callable[[list[TimedBeat], float], float],
    hero_time_fn: Callable[[list[TimedBeat], float], float],
    series_tag: str,
    soul_question: list[str],
    share_hint: str,
    cover_badge: str,
    cover_title: tuple[str, str],
    cover_pill: str,
    short_title: str,
    desc_body: str,
    tags: list[str],
    pinned_comment: str,
    followup_comment: str,
    originality_md: str,
    voice: str = "zh-CN-YunyangNeural",
    rate: str = "+4%",
    pitch: str = "-3Hz",
    tail_hold_sec: float = 4.2,
    bgm_base_gain: float = 0.48,
    bgm_duck_gain: float = 0.21,
    force_tts: bool = False,
) -> dict[str, str]:
    """End-to-end v3 10x Native 3:4 Cinema Renderer."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = ep_dir / "_audio_cache"
    voiced_mp3 = cache_dir / f"{slug}_voiced_master.mp3"
    music_mp3 = cache_dir / f"{slug}_music_master.mp3"

    timed, duration = synthesize_timeline_and_audio(
        beats=beats,
        cache_dir=cache_dir,
        bgm_path=bgm_path,
        bgm_start_sec=bgm_start_sec,
        out_voiced_mp3=voiced_mp3,
        out_music_only_mp3=music_mp3,
        voice=voice,
        rate=rate,
        pitch=pitch,
        tail_hold_sec=tail_hold_sec,
        bgm_base_gain=bgm_base_gain,
        bgm_duck_gain=bgm_duck_gain,
        force_tts=force_tts,
    )

    sunrise_t = sunrise_time_fn(timed, duration)
    hero_t = hero_time_fn(timed, duration)
    n_frames = int(math.ceil(duration * FPS))

    # Save beat timeline for inspection
    (out_dir / "timeline_v3.json").write_text(
        json.dumps(
            {
                "slug": slug,
                "duration": round(duration, 2),
                "sunrise_t": round(sunrise_t, 2),
                "hero_t": round(hero_t, 2),
                "beats": [
                    {
                        "id": tb.spec.id,
                        "t0": round(tb.t0, 2),
                        "speech_end": round(tb.speech_end, 2),
                        "t1": round(tb.t1, 2),
                        "caption": " / ".join(tb.spec.caption_lines),
                    }
                    for tb in timed
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    def _compose_frame(idx: int, with_ui: bool = True) -> Image.Image:
        t = idx / float(FPS)
        warm_mix = ease_io(clamp((t - sunrise_t) / 3.8))
        # Subtle static-warm grain (strength=0.9) prevents banding while keeping MP4 crisp ~12-18 MB
        bg_arr = BG_NIGHT * (1.0 - warm_mix) + BG_DAWN * warm_mix + get_film_grain(idx // 3, strength=0.85)
        canvas = Image.fromarray(np.clip(bg_arr, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")

        # Soft sunrise horizon glow during warm arc
        if warm_mix > 0.02:
            draw_bloom(canvas, W * 0.5, 920 - warm_mix * 55, int(420), AMBER, int(115 * warm_mix))
            draw_bloom(canvas, W * 0.5, 920 - warm_mix * 55, int(210), GOLD, int(130 * warm_mix))

        d = ImageDraw.Draw(canvas, "RGBA")
        render_stage_fn(canvas, d, t, duration, warm_mix, timed)
        d = ImageDraw.Draw(canvas, "RGBA")

        if with_ui:
            draw_series_header(d, series_tag, t / max(duration, 1e-3), warm_mix)
            draw_giant_beat_caption(d, timed, t, top_y=192)
            draw_soul_question_card(d, soul_question, share_hint, t, duration, lead_sec=6.4)

        rgb = canvas.convert("RGB")
        # Gentle cinematic fade-in/out (very fast 0.25s fade-in so Frame 0 hooks instantly!)
        fade = min(clamp((t + 0.04) / 0.25), clamp((duration - t) / 0.75))
        if fade < 0.995:
            arr = (np.asarray(rgb, dtype=np.float32) * fade).astype(np.uint8)
            return Image.fromarray(arr, mode="RGB")
        return rgb

    # Encode primary voiced 3:4 MP4 (WeChat Channels optimal bitrate: CRF 19 capped at 6M)
    voiced_mp4 = out_dir / f"{slug}.mp4"
    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-i", str(voiced_mp3),
        "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-maxrate", "6M", "-bufsize", "12M", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        str(voiced_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for idx in range(n_frames):
        proc.stdin.write(_compose_frame(idx, with_ui=True).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg voiced render failed for {slug}")

    # Remux zero-reencode music-only backup cut (takes <0.2s!)
    music_mp4 = out_dir / f"{slug}_music_only.mp4"
    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error",
            "-i", str(voiced_mp4),
            "-i", str(music_mp3),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart",
            str(music_mp4),
        ],
        check=True,
    )

    # Covers from clean warm golden hero frame
    hero_img = _compose_frame(int(hero_t * FPS), with_ui=False)
    build_v3_covers(hero_img, out_dir, cover_badge, cover_title, cover_pill)

    # Visual QC 3x3 contact sheet
    qc_sheet = out_dir / "qc_grid_3x3.png"
    build_contact_sheet(voiced_mp4, qc_sheet, duration)

    # Publish package
    tag_line = "".join(f"#{tg} " for tg in tags)
    push_txt = (
        "========================================\n"
        "微信视频号发布包（v3 10x 原生 3:4 电影视觉散文）\n"
        "========================================\n\n"
        f"【短标题】（{len(short_title)}字 · 零标点，直接填短标题栏）\n"
        f"{short_title}\n\n"
        "【视频描述 + 话题标签】（全选复制）\n"
        f"{desc_body.strip()}\n\n"
        f"{tag_line}\n\n"
        "========================================\n"
        "【T+1 分钟置顶首评】（发布后立刻自评并置顶）\n"
        f"{pinned_comment.strip()}\n\n"
        "【T+5 分钟补刀神评】\n"
        f"{followup_comment.strip()}\n\n"
        "========================================\n"
        "【成片与封面文件】\n"
        f"主推成片（磁性克制旁白 + 真乐器配乐）：{voiced_mp4.name}\n"
        f"备选成片（纯音乐无口播 A/B 版）：{music_mp4.name}\n"
        "视频号 3:4 封面：cover_shipinhao_3x4.png\n"
        "视频号 6:7 封面：cover_shipinhao_6x7.png\n"
    )
    (out_dir / "push.txt").write_text(push_txt, encoding="utf-8")
    (out_dir / "ORIGINALITY.md").write_text(originality_md, encoding="utf-8")

    return {
        "voiced_mp4": str(voiced_mp4),
        "music_mp4": str(music_mp4),
        "cover_3x4": str(out_dir / "cover_shipinhao_3x4.png"),
        "qc_sheet": str(qc_sheet),
        "duration": f"{duration:.2f}s",
    }
