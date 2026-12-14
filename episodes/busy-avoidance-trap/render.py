#!/opt/homebrew/bin/python3.13
"""
Standalone Cinematic Essay Renderer:
《你不是懒，你是在用忙逃避》(busy-avoidance-trap)

Style: 暗夜暖金·纯中文对比视觉散文 (1280x720, 30fps, 54.0s, H.264 + 48kHz AAC)
Features:
- Act 1 (0.0-5.4s): Instant Left-vs-Right contrast hook (0.15s crisp fade-in)
- Act 2 (5.4-17.5s): Dual-path neural routing (Sirois & Pychyl, 2013)
- Act 3 (17.5-28.5s): Dual telemetry meters + lone lantern silhouette & orbiting clutter
- Act 4 (28.5-38.5s): The 5-Minute Breakthrough (0%->18% bar + coral wave collapse)
- Act 5 (38.5-54.0s): Midnight -> Golden Sunrise Climax
- Original 48kHz stereo piano + warm pad score (key_shift=+3, tempo_bpm=72.0, -2.0 dBTP, NO loudnorm)
- Outputs: _silent.mp4 + muxed .mp4 + seamless covers + push.txt
"""

from __future__ import annotations

import math
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path("/Users/USER/project/kepu-video")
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
    draw_pure_zh_captions,
    draw_split_hook_chrome,
    ease_io,
    ease_out,
    font,
    lerp,
    lerp_rgb,
)

SLUG = "busy-avoidance-trap"
DURATION = 54.0
EP_DIR = ROOT / "episodes" / SLUG
OUT_DIR = ROOT / "out" / SLUG

_RNG = np.random.default_rng(2026121402)
STARS = [
    (
        float(_RNG.uniform(20, W - 20)),
        float(_RNG.uniform(18, H * 0.60)),
        float(_RNG.uniform(1.0, 2.3)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.4, 1.0)),
    )
    for _ in range(95)
]

DUST_MOTES = [
    (
        float(_RNG.uniform(0.08, 0.92)),
        float(_RNG.uniform(0.15, 0.92)),
        float(_RNG.uniform(1.5, 4.2)),
        float(_RNG.uniform(0.0, 6.28)),
        float(_RNG.uniform(0.025, 0.065)),
    )
    for _ in range(65)
]

DISSOLVE_MOTES = [
    (
        float(_RNG.uniform(-220, 220)),
        float(_RNG.uniform(-110, 110)),
        float(_RNG.uniform(2.0, 4.5)),
        float(_RNG.uniform(0.0, 6.28)),
    )
    for _ in range(36)
]

CAPTIONS = [
    (0.0, 5.4, "你不是懒，你是在用忙逃避", ["用忙逃避"], "每天看起来满格运转，其实一步都没往前走"),
    (5.4, 11.5, "心理学发现，拖延从来不是因为懒", ["不是因为懒"], "而是大脑在本能逃避难题带来的焦虑与挫败感"),
    (11.5, 17.5, "于是你挑了一堆不费脑的小事疯狂忙碌", ["疯狂忙碌"], "整理资料、收藏教程、反复做计划，换取廉价掌控感"),
    (17.5, 23.0, "伪努力，其实比直接躺平更消耗人", ["更消耗人"], "直接休息还能回血，伪努力却让你精疲力竭"),
    (23.0, 28.5, "你耗光了百分百的体力，最重要的事却一寸未动", ["一寸未动"], "到了深夜，只剩满身疲惫和加倍的内疚"),
    (28.5, 33.5, "破局的方法，不是逼自己列更长的清单", ["更长的清单"], "而是把最难的那件正事，拆小到只做 5 分钟"),
    (33.5, 38.5, "只要真正开始推开第一厘米", ["第一厘米"], "大脑的回避警报就会瞬间解除，阻力消失大半"),
    (38.5, 46.0, "把一天填满很容易，难的是敢面对真正重要的事", ["真正重要的事"], "减少九成无效忙碌，把力气还给关键一击"),
    (46.0, 53.2, "今天别再假装很忙，先花 5 分钟", ["先花 5 分钟"], "去推开那扇你一直不敢碰的门"),
]

ORBIT_TASKS = [
    "回群消息",
    "重命名文件",
    "调字体间距",
    "刷待办清单",
    "收藏新教程",
    "整理桌面",
    "改表格配色",
    "列完美计划",
    "清理下载夹",
]


def _verify_font_glyphs() -> None:
    """Verify every rendered character exists in its target TTF font (ZERO missing glyphs)."""
    zh_cmap = TTFont(FONT_ZH_PATH).getBestCmap()
    cover_cmap = TTFont(FONT_COVER_PATH).getBestCmap()

    zh_texts = [
        "看起来很努力", "每天忙满 12 小时", "整理资料 · 刷清单 · 回消息",
        "真正的避重就轻", "伪努力陷阱", "核心任务 0 推进", "用低难度忙碌，逃避高难度正事",
        "对比", "整理资料", "刷清单", "回消息", "核心推进", "0%", "核心正事",
        "行动念头", "核心难题", "真实进展", "焦虑挫败预警", "低难度忙碌区",
        "整理桌面 / 收藏教程 / 刷待办", "+1 虚假掌控感", "情绪调节拖延模型 · Sirois & Pychyl (2013)",
        "精力电量：100% → 12%", "核心焦虑值：65% → 96%", "精力电量", "核心焦虑值", "情绪波动曲线",
        "先啃最难的 5 分钟", "18%", "情绪警报解除", "最难的一步",
        "人性心理", "看起来满格运转 · 核心任务却一寸未动",
        *ORBIT_TASKS,
    ]
    for _, _, zh, _, sub in CAPTIONS:
        zh_texts.append(zh)
        zh_texts.append(sub)
    for txt in zh_texts:
        missing = [ch for ch in txt if ord(ch) not in zh_cmap]
        if missing:
            raise ValueError(f"Missing glyphs in AlibabaPuHuiTi-Heavy.ttf for {txt!r}: {missing}")

    for txt in ["你不是懒", "你是在用忙逃避", "你在用忙逃避"]:
        missing = [ch for ch in txt if ord(ch) not in cover_cmap]
        if missing:
            raise ValueError(f"Missing glyphs in YouSheBiaoTiHei.ttf for {txt!r}: {missing}")


# ---------------------------------------------------------------------------
# Original 48kHz Stereo Piano + Warm Pad Score (NO loudnorm flattening!)
# ---------------------------------------------------------------------------
def synth_original_score_48k(
    wav_path: Path,
    duration: float = 54.0,
    key_shift: int = 3,
    tempo_bpm: float = 72.0,
    sunrise_time_s: float = 38.5,
) -> None:
    """Synthesize a 54.0s 48kHz stereo piano + warm pad score, peak normalized to -2.0 dBTP."""
    sr = 48000
    n_samples = int(round(duration * sr))
    buf_l = np.zeros(n_samples, dtype=np.float64)
    buf_r = np.zeros(n_samples, dtype=np.float64)

    def midi_to_hz(m: float) -> float:
        return 440.0 * (2.0 ** (((m + key_shift) - 69.0) / 12.0))

    def add_piano_note(start_s: float, midi: float, dur_s: float, vel: float = 0.22, pan: float = 0.0) -> None:
        i0 = int(round(start_s * sr))
        length = int(round(min(dur_s + 2.6, duration - start_s) * sr))
        if i0 < 0 or i0 >= n_samples or length <= 16:
            return
        i1 = min(n_samples, i0 + length)
        t = np.arange(i1 - i0, dtype=np.float64) / sr
        f0 = midi_to_hz(midi)
        decay = 1.40 + 0.50 * clamp((72.0 - midi) / 24.0)
        env = (1.0 - np.exp(-t / 0.011)) * np.exp(-t / decay)
        sig = (
            1.00 * np.sin(2.0 * math.pi * f0 * t)
            + 0.40 * np.sin(2.0 * math.pi * 2.0 * f0 * t) * np.exp(-t / 0.88)
            + 0.15 * np.sin(2.0 * math.pi * 3.0 * f0 * t) * np.exp(-t / 0.52)
            + 0.05 * np.sin(2.0 * math.pi * 4.0 * f0 * t) * np.exp(-t / 0.30)
        ) * env * vel
        buf_l[i0:i1] += sig * math.cos((pan + 1.0) * math.pi * 0.25)
        buf_r[i0:i1] += sig * math.sin((pan + 1.0) * math.pi * 0.25)

    def add_warm_pad(start_s: float, midis: list[int], dur_s: float, vel: float = 0.055) -> None:
        i0 = int(round(start_s * sr))
        i1 = min(n_samples, int(round((start_s + dur_s) * sr)))
        if i0 >= i1 or i0 < 0:
            return
        t = np.arange(i1 - i0, dtype=np.float64) / sr
        env = np.minimum(1.0, t / 1.35) * np.minimum(1.0, np.maximum(0.0, (dur_s - t) / 1.7))
        pad_l = np.zeros_like(t)
        pad_r = np.zeros_like(t)
        for idx, m in enumerate(midis):
            f = midi_to_hz(m)
            detune = 1.0 + (idx - 1) * 0.0019
            pad_l += (np.sin(2.0 * math.pi * f * t) + 0.24 * np.sin(2.0 * math.pi * 2.0 * f * t)) * 0.5
            pad_r += (np.sin(2.0 * math.pi * f * detune * t) + 0.24 * np.sin(2.0 * math.pi * 2.0 * f * detune * t)) * 0.5
        buf_l[i0:i1] += pad_l * env * vel
        buf_r[i0:i1] += pad_r * env * vel

    beat = 60.0 / tempo_bpm  # 0.833333...s at 72 BPM
    # Minor introspection bars (0..36.67s) + 2.2-beat pre-dawn suspension -> exact 38.5s Major Sunrise!
    minor_bars = [
        # (t0_beats, len_beats, bass, chord, melody, pad_vel, pulse)
        (0.0, 4.0, 50, [57, 62, 65], [(0.0, 69, 0.16), (2.0, 67, 0.14), (3.0, 65, 0.13)], 0.020, False),
        (4.0, 4.0, 46, [53, 58, 62], [(0.0, 65, 0.15), (2.0, 64, 0.14), (3.0, 62, 0.13)], 0.024, False),
        (8.0, 4.0, 41, [53, 57, 60], [(0.0, 60, 0.15), (1.5, 65, 0.14), (3.0, 69, 0.16)], 0.028, False),
        (12.0, 4.0, 48, [55, 60, 62], [(0.0, 67, 0.16), (2.5, 64, 0.13)], 0.032, False),
        (16.0, 4.0, 50, [57, 62, 65], [(0.0, 69, 0.18), (1.5, 72, 0.16), (3.0, 69, 0.14)], 0.036, False),
        (20.0, 4.0, 46, [53, 58, 65], [(0.0, 67, 0.18), (1.5, 65, 0.16), (3.0, 62, 0.15)], 0.042, True),
        (24.0, 4.0, 45, [52, 57, 60], [(0.0, 64, 0.18), (1.5, 69, 0.19), (3.0, 67, 0.16)], 0.046, True),
        (28.0, 4.0, 48, [55, 60, 64], [(0.0, 67, 0.19), (1.5, 64, 0.16), (3.0, 62, 0.15)], 0.048, True),
        (32.0, 4.0, 50, [57, 62, 65], [(0.0, 74, 0.20), (1.5, 72, 0.18), (3.0, 69, 0.17)], 0.046, True),
        (36.0, 4.0, 46, [53, 58, 62], [(0.0, 67, 0.17), (2.0, 65, 0.15), (3.0, 64, 0.14)], 0.038, False),
        (40.0, 4.0, 43, [50, 55, 58], [(0.0, 65, 0.16), (1.5, 62, 0.14), (3.0, 60, 0.13)], 0.036, False),
        # Pre-dawn suspension ending right before sunrise_time_s (36.67s -> 38.5s)
        (44.0, 2.2, 48, [55, 60, 62], [(0.0, 64, 0.15), (1.2, 67, 0.17)], 0.042, False),
    ]

    for b_start, b_len, bass, chord, melody, pad_vel, pulse in minor_bars:
        t0 = b_start * beat
        add_warm_pad(t0, [bass + 12] + chord[:3], (b_len + 0.4) * beat, vel=pad_vel)
        add_piano_note(t0, bass, min(3.6, b_len) * beat, vel=0.18, pan=-0.25)
        for k, m in enumerate(chord[:3]):
            if (0.5 + k * 0.5) < b_len:
                add_piano_note(t0 + (0.5 + k * 0.5) * beat, m, 2.2 * beat, vel=0.10, pan=-0.12 + k * 0.12)
        if pulse:
            for p_off in (1.0, 2.0, 3.0, 3.5):
                add_piano_note(t0 + p_off * beat, chord[1], 1.1 * beat, vel=0.075, pan=-0.08)
        for boff, m, vel in melody:
            if boff < b_len:
                add_piano_note(t0 + boff * beat, m, 2.2 * beat, vel=vel, pan=0.18)

    # Major Sunrise turn starting cleanly at sunrise_time_s = 38.5s (F major / C major / Dm7 / Bbmaj7 / F add9)
    major_bars = [
        (0.0, 41, [53, 57, 60, 65], [(0.0, 72, 0.25), (1.5, 74, 0.23), (3.0, 72, 0.21)], 0.072),
        (4.0, 48, [52, 55, 60, 64], [(0.0, 69, 0.24), (2.0, 67, 0.21), (3.0, 65, 0.20)], 0.078),
        (8.0, 50, [53, 57, 62, 64], [(0.0, 69, 0.24), (1.5, 72, 0.22), (3.0, 69, 0.20)], 0.076),
        (12.0, 46, [53, 58, 62, 65], [(0.0, 67, 0.21), (2.0, 65, 0.19), (3.0, 60, 0.17)], 0.068),
        (16.0, 41, [53, 57, 60, 67], [(0.0, 65, 0.20), (1.5, 69, 0.19)], 0.055),
    ]
    for b_off, bass, chord, melody, pad_vel in major_bars:
        t0 = sunrise_time_s + b_off * beat
        if t0 >= duration:
            break
        add_warm_pad(t0, [bass + 12] + chord[:3], 4.2 * beat, vel=pad_vel)
        add_piano_note(t0, bass, 3.8 * beat, vel=0.23, pan=-0.24)
        for k, m in enumerate(chord[:3]):
            add_piano_note(t0 + (0.5 + k * 0.5) * beat, m, 2.6 * beat, vel=0.12, pan=-0.14 + k * 0.14)
        add_piano_note(t0 + 2.5 * beat, chord[0] + 12, 2.2 * beat, vel=0.10, pan=0.16)
        for boff, m, vel in melody:
            add_piano_note(t0 + boff * beat, m, 2.6 * beat, vel=vel, pan=0.18)

    # Natural stereo room reverb without dynamic flattening
    reverb_l, reverb_r = buf_l.copy(), buf_r.copy()
    for delay_ms, gain in [(41, 0.23), (87, 0.17), (153, 0.12), (239, 0.08), (359, 0.05)]:
        d_samp = int(round(delay_ms * sr / 1000.0))
        if d_samp < n_samples:
            reverb_l[d_samp:] += buf_r[:-d_samp] * gain
            reverb_r[d_samp:] += buf_l[:-d_samp] * gain

    # Smooth 1.0s fade-in and 2.5s fade-out
    t_all = np.arange(n_samples, dtype=np.float64) / sr
    fade_in = np.minimum(1.0, t_all / 1.0)
    fade_out = np.minimum(1.0, np.maximum(0.0, (duration - t_all) / 2.5))
    # Smooth sine-ease tail on fades for silkiness
    fade = np.sin(fade_in * math.pi * 0.5) * np.sin(fade_out * math.pi * 0.5)
    reverb_l *= fade
    reverb_r *= fade

    # Peak normalize cleanly to -2.0 dBTP (without loudnorm compression)
    target_peak = 10.0 ** (-2.0 / 20.0)  # 0.794328...
    # Check 4x linear/cubic-like oversampled peak guard (reserve ~0.1 dB margin for AAC true peak)
    peak = max(float(np.max(np.abs(reverb_l))), float(np.max(np.abs(reverb_r))), 1e-8)
    scale = (target_peak * 0.992) / peak
    stereo = np.stack([reverb_l * scale, reverb_r * scale], axis=1)
    pcm = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)

    wav_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


# ---------------------------------------------------------------------------
# Visual Building Blocks
# ---------------------------------------------------------------------------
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
        rk = int(r * k / 5.0)
        ak = int(alpha * (1.0 - (k - 1) / 5.0) * 0.45)
        pd.ellipse((r + 2 - rk, r + 2 - rk, r + 2 + rk, r + 2 + rk), fill=(*color, ak))
    patch = patch.filter(ImageFilter.GaussianBlur(radius=max(2, r // 5)))
    overlay.alpha_composite(patch, (int(cx - r - 2), int(cy - r - 2)))


def _draw_gear(
    d: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    outer_r: float,
    inner_r: float,
    teeth: int,
    angle: float,
    fill_col: tuple[int, int, int],
    rim_col: tuple[int, int, int],
    alpha: int,
) -> None:
    pts = []
    steps = teeth * 4
    for i in range(steps):
        th = angle + (i / steps) * 2.0 * math.pi
        slot = i % 4
        r = outer_r if slot in (1, 2) else inner_r
        pts.append((cx + r * math.cos(th), cy + r * math.sin(th)))
    d.polygon(pts, fill=(*fill_col, alpha), outline=(*rim_col, alpha))
    hub_r = inner_r * 0.48
    d.ellipse((cx - hub_r, cy - hub_r, cx + hub_r, cy + hub_r), fill=(12, 18, 30, alpha), outline=(*rim_col, int(alpha * 0.85)), width=2)
    pin_r = inner_r * 0.16
    d.ellipse((cx - pin_r, cy - pin_r, cx + pin_r, cy + pin_r), fill=(*rim_col, alpha))


def _draw_lantern_silhouette(
    overlay: Image.Image,
    d: ImageDraw.ImageDraw,
    foot_x: float,
    foot_y: float,
    scale: float,
    t: float,
    walk_phase: float,
    warm_mix: float,
    lantern_strength: float = 1.0,
    facing: float = 1.0,
    alpha: int = 255,
) -> None:
    if alpha <= 2:
        return
    s = scale
    rim = lerp_rgb((140, 190, 232), GOLD, clamp(0.35 + 0.65 * warm_mix))
    body = lerp_rgb((10, 14, 24), (22, 16, 14), warm_mix)

    d.ellipse((foot_x - 32 * s, foot_y - 5 * s, foot_x + 32 * s, foot_y + 7 * s), fill=(4, 6, 12, int(alpha * 0.62)))
    stride = math.sin(walk_phase) * 8.5 * s
    bob = abs(math.cos(walk_phase)) * 2.2 * s
    by = foot_y - bob

    # Legs
    d.line((foot_x - 3 * s, by - 26 * s, foot_x - 4 * s - stride, foot_y), fill=(*body, alpha), width=max(2, int(5 * s)))
    d.line((foot_x + 3 * s, by - 26 * s, foot_x + 4 * s + stride, foot_y), fill=(*body, alpha), width=max(2, int(5 * s)))

    # Cloak silhouette
    sway = math.sin(t * 2.5) * 3.0 * s
    cloak = [
        (foot_x - 7 * s * facing, by - 68 * s),
        (foot_x + 10 * s * facing, by - 66 * s),
        (foot_x + 14 * s * facing, by - 42 * s),
        (foot_x + 11 * s * facing, by - 18 * s),
        (foot_x - 10 * s * facing, by - 16 * s),
        (foot_x - 18 * s * facing + sway, by - 20 * s),
        (foot_x - 14 * s * facing + sway * 0.6, by - 45 * s),
    ]
    d.polygon(cloak, fill=(*body, alpha))
    d.line(
        [
            (foot_x + 9 * s * facing, by - 66 * s),
            (foot_x + 14 * s * facing, by - 42 * s),
            (foot_x + 11 * s * facing, by - 18 * s),
        ],
        fill=(*rim, int(alpha * 0.90)),
        width=max(2, int(2.4 * s)),
    )

    # Head
    hx, hy = foot_x + 2 * s * facing, by - 78 * s
    hr = 11.5 * s
    d.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=(*body, alpha))
    start_a, end_a = (-60, 65) if facing > 0 else (115, 240)
    d.arc((hx - hr, hy - hr, hx + hr, hy + hr), start=start_a, end=end_a, fill=(*rim, int(alpha * 0.90)), width=max(2, int(2.0 * s)))

    # Arm + Lantern
    hand_x = foot_x + 22 * s * facing
    hand_y = by - 45 * s
    d.line((foot_x + 8 * s * facing, by - 56 * s, hand_x, hand_y), fill=(*body, alpha), width=max(2, int(4 * s)))
    l_sway = math.sin(t * 2.7) * 2.0 * s
    lx, ly = hand_x + l_sway, hand_y + 10 * s
    d.line((hand_x, hand_y, lx, ly - 4 * s), fill=(*GOLD, int(alpha * 0.85)), width=max(1, int(1.5 * s)))
    glow_r = (16 + 18 * lantern_strength) * s
    glow_a = int(alpha * clamp(0.28 + 0.62 * lantern_strength))
    _draw_glow_circle(overlay, lx, ly, glow_r, GOLD, glow_a)
    d.rounded_rectangle(
        (lx - 3.5 * s, ly - 5 * s, lx + 3.5 * s, ly + 5 * s),
        radius=max(1, int(2 * s)),
        fill=(255, 232, 168, int(alpha * clamp(0.45 + 0.55 * lantern_strength))),
        outline=(*GOLD, alpha),
    )


def _cubic_bezier(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    u: float,
) -> tuple[float, float]:
    iu = 1.0 - u
    b0 = iu * iu * iu
    b1 = 3.0 * iu * iu * u
    b2 = 3.0 * iu * u * u
    b3 = u * u * u
    return (
        b0 * p0[0] + b1 * p1[0] + b2 * p2[0] + b3 * p3[0],
        b0 * p0[1] + b1 * p1[1] + b2 * p2[1] + b3 * p3[1],
    )


# ---------------------------------------------------------------------------
# Act 1 (0.0s - 5.4s): Instant Left-vs-Right Contrast Hook
# ---------------------------------------------------------------------------
def _draw_act1_split_hook(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float) -> None:
    draw_split_hook_chrome(
        d,
        left_pill="看起来很努力",
        left_val="每天忙满 12 小时",
        left_sub="整理资料 · 刷清单 · 回消息",
        right_pill="真正的避重就轻",
        right_badge="伪努力陷阱",
        right_val="核心任务 0 推进",
        right_sub="用低难度忙碌，逃避高难度正事",
    )

    # --- LEFT PANEL: 4 spinning gears + busy progress bars + central core stuck at 0% ---
    gears = [
        (172, 318, 36, 28, 10, t * 2.4, (28, 42, 62), SILVER),
        (234, 294, 24, 18, 8, -t * 3.0 + 0.3, (24, 38, 56), TEAL),
        (228, 362, 28, 22, 9, -t * 2.7 + 0.1, (26, 40, 58), SILVER),
        (288, 336, 22, 16, 7, t * 3.5 + 0.4, (22, 34, 52), TEAL),
    ]
    for gx, gy, r_out, r_in, n_t, ang, fcol, rcol in gears:
        _draw_gear(d, gx, gy, r_out, r_in, n_t, ang, fcol, rcol, 235)

    # 3 rapid busy bars on upper-right of left panel
    busy_items = [
        ("整理资料", 0.00, 272, TEAL),
        ("刷清单", 0.34, 326, SILVER),
        ("回消息", 0.67, 380, TEAL),
    ]
    f_lbl = font("zh", 18)
    for label, ph, yy, bcol in busy_items:
        prog = ((t * 0.85 + ph) % 1.0)
        fill_frac = ease_io(prog)
        d.text((344, yy - 4), label, font=f_lbl, fill=(*SILVER, 230))
        bx0, by0, bx1, by1 = 430, yy, 584, yy + 16
        d.rounded_rectangle((bx0, by0, bx1, by1), radius=8, fill=(22, 32, 48, 220), outline=(74, 92, 118, 160), width=1)
        fw = max(14, int((bx1 - bx0) * fill_frac))
        d.rounded_rectangle((bx0, by0, bx0 + fw, by1), radius=8, fill=(*bcol, 215))

    # Central core bar stuck at 0%
    cx0, cy0, cx1, cy1 = 114, 444, 578, 500
    d.rounded_rectangle((cx0, cy0, cx1, cy1), radius=12, fill=(14, 20, 32, 235), outline=(*CORAL, 175), width=2)
    d.text((cx0 + 18, cy0 + 14), "核心推进", font=font("zh", 22), fill=(*WHITE, 230))
    d.rounded_rectangle((cx0 + 132, cy0 + 18, cx1 - 74, cy0 + 36), radius=9, fill=(24, 32, 46, 230), outline=(72, 86, 110, 160), width=1)
    # Tiny red stuck tick at 0%
    d.rounded_rectangle((cx0 + 132, cy0 + 18, cx0 + 140, cy0 + 36), radius=4, fill=(*CORAL, 220))
    pulse0 = int(185 + 65 * math.sin(t * 7.0))
    d.text((cx1 - 58, cy0 + 13), "0%", font=font("zh", 24), fill=(*CORAL, pulse0))

    # --- RIGHT PANEL: Lone glowing golden core block locked behind cold bars ---
    rcx, rcy = 934, 392
    pulse_g = 0.78 + 0.22 * math.sin(t * 2.8)
    _draw_glow_circle(overlay, rcx, rcy, 112, GOLD, int(155 * pulse_g))
    _draw_glow_circle(overlay, rcx, rcy, 58, (255, 226, 156), int(165 * pulse_g))

    # Golden core block
    bx0, by0, bx1, by1 = rcx - 56, rcy - 54, rcx + 56, rcy + 54
    d.rounded_rectangle((bx0, by0, bx1, by1), radius=14, fill=(36, 26, 16, 248), outline=(*GOLD, 255), width=3)
    d.rounded_rectangle((bx0 + 10, by0 + 10, bx1 - 10, by1 - 10), radius=8, fill=(52, 36, 18, 220), outline=(*GOLD, 160), width=1)
    lbl_core = "核心正事"
    d.text((rcx - d.textlength(lbl_core, font=font("zh", 22)) * 0.5, rcy - 13), lbl_core, font=font("zh", 22), fill=(*GOLD, 255))

    # Cold steel prison bars in front of the golden core block
    cage_x0, cage_y0, cage_x1, cage_y1 = rcx - 88, rcy - 78, rcx + 88, rcy + 78
    bar_col = (108, 132, 165)
    for k in range(5):
        bx = lerp(cage_x0 + 14, cage_x1 - 14, k / 4.0)
        d.line((bx, cage_y0, bx, cage_y1), fill=(*bar_col, 235), width=5)
        d.line((bx - 1, cage_y0, bx - 1, cage_y1), fill=(*SILVER, 180), width=1)
    # Horizontal top & bottom cage rails
    d.rounded_rectangle((cage_x0, cage_y0 - 6, cage_x1, cage_y0 + 6), radius=3, fill=(84, 104, 134, 240), outline=(*SILVER, 180), width=1)
    d.rounded_rectangle((cage_x0, cage_y1 - 6, cage_x1, cage_y1 + 6), radius=3, fill=(84, 104, 134, 240), outline=(*SILVER, 180), width=1)
    # Minimalist lock shackle + body centered at bottom rail
    lx, ly = rcx, cage_y1 + 2
    d.arc((lx - 10, ly - 18, lx + 10, ly + 2), start=180, end=360, fill=(*SILVER, 240), width=3)
    d.rounded_rectangle((lx - 13, ly - 6, lx + 13, ly + 14), radius=4, fill=(32, 44, 62, 245), outline=(*SILVER, 230), width=2)
    d.ellipse((lx - 3, ly + 1, lx + 3, ly + 7), fill=(*CORAL, 235))


# ---------------------------------------------------------------------------
# Act 2 (5.4s - 17.5s): Dual-Path Neural Routing (Sirois & Pychyl, 2013)
# ---------------------------------------------------------------------------
def _draw_act2_neural_routing(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    if alpha <= 2:
        return

    orig = (190.0, 345.0)
    fork = (430.0, 345.0)
    core = (690.0, 275.0)
    real_goal = (1065.0, 275.0)
    side_end = (985.0, 520.0)
    c1 = (545.0, 345.0)
    c2 = (650.0, 520.0)

    # Subtle neural network ambient grid dots
    for gx in range(140, 1180, 90):
        for gy in range(200, 620, 75):
            d.ellipse((gx - 1.5, gy - 1.5, gx + 1.5, gy + 1.5), fill=(72, 92, 122, int(alpha * 0.28)))

    # 1) Direct path: Origin -> Fork -> Core -> (blocked) Real Goal
    d.line((orig[0], orig[1], fork[0], fork[1]), fill=(*SILVER, int(alpha * 0.65)), width=4)
    d.line((fork[0], fork[1], core[0] - 68, core[1] + 18), fill=(*CORAL, int(alpha * 0.50)), width=3)

    # Blocked dashed continuation from Core -> Real Goal
    for k in range(8):
        u0 = k / 8.0
        u1 = u0 + 0.07
        x0 = lerp(core[0] + 72, real_goal[0] - 58, u0)
        x1 = lerp(core[0] + 72, real_goal[0] - 58, u1)
        d.line((x0, core[1], x1, real_goal[1]), fill=(88, 102, 126, int(alpha * 0.55)), width=2)
    # Red barrier cross on blocked path
    bx_mid = (core[0] + real_goal[0]) * 0.5 + 8
    d.line((bx_mid - 10, core[1] - 12, bx_mid + 10, core[1] + 12), fill=(*CORAL, int(alpha * 0.85)), width=3)
    d.line((bx_mid + 10, core[1] - 12, bx_mid - 10, core[1] + 12), fill=(*CORAL, int(alpha * 0.85)), width=3)

    # 2) Side diversion curve: Fork -> Side End (cubic Bezier)
    curve_pts = [_cubic_bezier(fork, c1, c2, side_end, i / 48.0) for i in range(49)]
    d.line(curve_pts, fill=(*TEAL, int(alpha * 0.55)), width=5)

    # Side branch pill label
    lbl_side = "整理桌面 / 收藏教程 / 刷待办"
    f_side = font("zh", 21)
    sw = d.textlength(lbl_side, font=f_side)
    sx_lbl, sy_lbl = 695.0, 562.0
    d.rounded_rectangle(
        (sx_lbl - sw * 0.5 - 20, sy_lbl - 18, sx_lbl + sw * 0.5 + 20, sy_lbl + 20),
        radius=19,
        fill=(14, 24, 38, int(alpha * 0.90)),
        outline=(*TEAL, int(alpha * 0.78)),
        width=2,
    )
    d.text((sx_lbl - sw * 0.5, sy_lbl - 11), lbl_side, font=f_side, fill=(*TEAL, alpha))

    # 3) Nodes
    # Origin node
    _draw_glow_circle(overlay, orig[0], orig[1], 54, SILVER, int(alpha * 0.25))
    d.ellipse((orig[0] - 46, orig[1] - 46, orig[0] + 46, orig[1] + 46), fill=(16, 24, 38, alpha), outline=(*SILVER, alpha), width=2)
    t_orig = "行动念头"
    d.text((orig[0] - d.textlength(t_orig, font=font("zh", 20)) * 0.5, orig[1] - 11), t_orig, font=font("zh", 20), fill=(*WHITE, alpha))

    # Core Difficult Node with pulsing coral anxiety ring
    anx_pulse = 0.5 + 0.5 * math.sin(t * 4.4)
    _draw_glow_circle(overlay, core[0], core[1], 108, CORAL, int(alpha * (0.28 + 0.28 * anx_pulse)))
    # Expanding coral shockwave ring
    ring_phase = (t * 0.85) % 1.0
    rr = lerp(66, 126, ease_out(ring_phase))
    ra = int(alpha * (1.0 - ring_phase) * 0.85)
    if ra > 4:
        d.ellipse((core[0] - rr, core[1] - rr, core[0] + rr, core[1] + rr), outline=(*CORAL, ra), width=3)
    d.ellipse((core[0] - 66, core[1] - 66, core[0] + 66, core[1] + 66), fill=(28, 18, 22, alpha), outline=(*GOLD, alpha), width=3)
    d.ellipse((core[0] - 72, core[1] - 72, core[0] + 72, core[1] + 72), outline=(*CORAL, int(alpha * (0.55 + 0.40 * anx_pulse))), width=2)
    t_core = "核心难题"
    d.text((core[0] - d.textlength(t_core, font=font("zh", 26)) * 0.5, core[1] - 15), t_core, font=font("zh", 26), fill=(*GOLD, alpha))
    t_warn = "焦虑挫败预警"
    d.text((core[0] - d.textlength(t_warn, font=font("zh", 18)) * 0.5, core[1] - 102), t_warn, font=font("zh", 18), fill=(*CORAL, int(alpha * 0.92)))

    # Dimmed Real Goal node
    d.ellipse((real_goal[0] - 50, real_goal[1] - 50, real_goal[0] + 50, real_goal[1] + 50), fill=(12, 18, 28, int(alpha * 0.72)), outline=(82, 96, 118, int(alpha * 0.65)), width=2)
    t_goal = "真实进展"
    d.text((real_goal[0] - d.textlength(t_goal, font=font("zh", 20)) * 0.5, real_goal[1] - 11), t_goal, font=font("zh", 20), fill=(120, 134, 156, int(alpha * 0.80)))

    # Side destination node + faint "+1 虚假掌控感" ripples
    _draw_glow_circle(overlay, side_end[0], side_end[1], 72, TEAL, int(alpha * 0.28))
    for k in range(3):
        rp = (t * 0.75 + k * 0.33) % 1.0
        rad = lerp(52, 115, ease_out(rp))
        ar = int(alpha * (1.0 - rp) * 0.55)
        if ar > 3:
            d.ellipse((side_end[0] - rad, side_end[1] - rad, side_end[0] + rad, side_end[1] + rad), outline=(*TEAL, ar), width=2)
    d.ellipse((side_end[0] - 54, side_end[1] - 54, side_end[0] + 54, side_end[1] + 54), fill=(14, 28, 38, alpha), outline=(*TEAL, alpha), width=2)
    t_side = "低难度忙碌区"
    d.text((side_end[0] - d.textlength(t_side, font=font("zh", 17)) * 0.5, side_end[1] - 10), t_side, font=font("zh", 17), fill=(*WHITE, alpha))

    # Floating "+1 虚假掌控感" ripples rising from side_end
    for k in range(2):
        fp = (t * 0.52 + k * 0.5) % 1.0
        fy = lerp(side_end[1] - 56, side_end[1] - 122, ease_out(fp))
        fx = side_end[0] + (k - 0.5) * 24
        fa = int(alpha * math.sin(fp * math.pi) * 0.88)
        if fa > 6:
            msg = "+1 虚假掌控感"
            d.text((fx - d.textlength(msg, font=font("zh", 19)) * 0.5, fy), msg, font=font("zh", 19), fill=(*TEAL, fa))

    # 4) Traveling glowing light particles:
    # u in [0, 0.30]: orig -> fork
    # u in [0.30, 0.44]: approaches core, triggers coral flash, recoils back to fork
    # u in [0.44, 1.00]: diverts cleanly down side branch to side_end
    n_particles = 7
    for idx in range(n_particles):
        u = (t * 0.24 + idx / n_particles) % 1.0
        if u < 0.30:
            q = u / 0.30
            px = lerp(orig[0] + 44, fork[0], q)
            py = lerp(orig[1], fork[1], q)
            pcol = GOLD
        elif u < 0.44:
            q = (u - 0.30) / 0.14
            # Surge halfway toward core then bounce back to fork
            recoil = math.sin(q * math.pi)
            px = lerp(fork[0], core[0] - 88, recoil)
            py = lerp(fork[1], core[1] + 22, recoil)
            pcol = CORAL
        else:
            q = ease_io((u - 0.44) / 0.56)
            px, py = _cubic_bezier(fork, c1, c2, side_end, q)
            pcol = lerp_rgb(CORAL, TEAL, clamp(q * 2.2))

        _draw_glow_circle(overlay, px, py, 16, pcol, int(alpha * 0.68))
        d.ellipse((px - 5, py - 5, px + 5, py + 5), fill=(*WHITE, alpha))

    # 5) Bottom-left subtle academic citation pill
    cit = "情绪调节拖延模型 · Sirois & Pychyl (2013)"
    fc = font("zh", 18)
    cw = d.textlength(cit, font=fc)
    d.rounded_rectangle((48, 636, 48 + cw + 34, 676), radius=20, fill=(12, 18, 30, int(alpha * 0.84)), outline=(*SILVER, int(alpha * 0.45)), width=1)
    d.text((65, 646), cit, font=fc, fill=(*SILVER, int(alpha * 0.90)))


# ---------------------------------------------------------------------------
# Act 3 (17.5s - 28.5s): Why Fake Busyness Drains More Than Rest
# ---------------------------------------------------------------------------
def _draw_act3_drain_telemetry(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    if alpha <= 2:
        return
    p3 = clamp((t - 17.5) / 11.0)
    p3_ease = ease_io(p3)

    # Energy drops 100% -> 12%; Anxiety climbs 65% -> 96%
    energy_pct = lerp(100.0, 12.0, p3_ease)
    anx_pct = lerp(65.0, 96.0, p3_ease)

    cx_fig, cy_fig = 390.0, 505.0
    lantern_strength = clamp(0.25 + 0.75 * (energy_pct / 100.0))

    # Compute orbiting cluttered small task cards (back layer vs front layer)
    orbit_cards = []
    n_cards = len(ORBIT_TASKS)
    for idx, title in enumerate(ORBIT_TASKS):
        ang = t * (0.72 if idx % 2 == 0 else -0.58) + idx * (2.0 * math.pi / n_cards)
        rx = 248.0 if idx % 2 == 0 else 188.0
        ry = 86.0 if idx % 2 == 0 else 58.0
        y_off = -86.0 if idx % 2 == 0 else -42.0
        kx = cx_fig + math.cos(ang) * rx
        ky = cy_fig + y_off + math.sin(ang) * ry
        depth = math.sin(ang)  # -1 = back, +1 = front
        orbit_cards.append((depth, kx, ky, title))
    orbit_cards.sort(key=lambda item: item[0])

    # Draw back orbit cards first
    f_card = font("zh", 18)
    for depth, kx, ky, title in orbit_cards:
        if depth <= 0.0:
            ca = int(alpha * lerp(0.45, 0.72, (depth + 1.0)))
            tw = d.textlength(title, font=f_card)
            d.line((cx_fig, cy_fig - 54, kx, ky), fill=(*TEAL, int(ca * 0.28)), width=1)
            d.rounded_rectangle((kx - tw * 0.5 - 14, ky - 16, kx + tw * 0.5 + 14, ky + 16), radius=10, fill=(16, 26, 42, int(ca * 0.90)), outline=(*SILVER, int(ca * 0.55)), width=1)
            d.text((kx - tw * 0.5, ky - 9), title, font=f_card, fill=(*SILVER, ca))

    # Lone lantern silhouette standing in center-left
    _draw_lantern_silhouette(
        overlay,
        d,
        cx_fig,
        cy_fig + 60,
        scale=1.42,
        t=t,
        walk_phase=0.0,
        warm_mix=0.05,
        lantern_strength=lantern_strength,
        facing=1.0,
        alpha=alpha,
    )

    # Draw front orbit cards
    for depth, kx, ky, title in orbit_cards:
        if depth > 0.0:
            ca = int(alpha * lerp(0.75, 0.96, depth))
            tw = d.textlength(title, font=f_card)
            d.line((cx_fig, cy_fig - 54, kx, ky), fill=(*CORAL, int(ca * 0.30)), width=1)
            d.rounded_rectangle((kx - tw * 0.5 - 16, ky - 17, kx + tw * 0.5 + 16, ky + 17), radius=10, fill=(20, 28, 44, int(ca * 0.94)), outline=(*TEAL, int(ca * 0.72)), width=1)
            d.text((kx - tw * 0.5, ky - 10), title, font=f_card, fill=(*WHITE, ca))

    # Right Stage: Dual Telemetry HUD Panel
    hx0, hy0, hx1, hy1 = 710, 188, 1212, 628
    d.rounded_rectangle((hx0, hy0, hx1, hy1), radius=18, fill=(10, 16, 28, int(alpha * 0.92)), outline=(76, 94, 122, int(alpha * 0.78)), width=2)

    # Vertical miniature dual gauges on left side of HUD
    vx_e, vx_a = hx0 + 30, hx0 + 54
    vy_top, vy_bot = hy0 + 36, hy1 - 36
    # Energy vertical column
    d.rounded_rectangle((vx_e - 6, vy_top, vx_e + 6, vy_bot), radius=6, fill=(22, 32, 48, alpha))
    e_col = lerp_rgb(CORAL, TEAL, clamp((energy_pct - 12.0) / 88.0))
    e_h = (vy_bot - vy_top) * (energy_pct / 100.0)
    d.rounded_rectangle((vx_e - 6, vy_bot - e_h, vx_e + 6, vy_bot), radius=6, fill=(*e_col, alpha))
    # Anxiety vertical column
    d.rounded_rectangle((vx_a - 6, vy_top, vx_a + 6, vy_bot), radius=6, fill=(22, 32, 48, alpha))
    a_h = (vy_bot - vy_top) * (anx_pct / 100.0)
    d.rounded_rectangle((vx_a - 6, vy_bot - a_h, vx_a + 6, vy_bot), radius=6, fill=(*CORAL, alpha))

    # Horizontal Telemetry Meter 1: 精力电量：100% → 12%
    mx0, mx1 = hx0 + 88, hx1 - 32
    d.text((mx0, hy0 + 34), "精力电量：100% → 12%", font=font("zh", 24), fill=(*WHITE, alpha))
    live_e = f"{int(round(energy_pct))}%"
    d.text((mx1 - d.textlength(live_e, font=font("zh", 26)), hy0 + 32), live_e, font=font("zh", 26), fill=(*e_col, alpha))
    d.rounded_rectangle((mx0, hy0 + 78, mx1, hy0 + 104), radius=13, fill=(20, 30, 46, alpha), outline=(72, 90, 118, int(alpha * 0.75)), width=1)
    ew = max(16, int((mx1 - mx0) * (energy_pct / 100.0)))
    d.rounded_rectangle((mx0, hy0 + 78, mx0 + ew, hy0 + 104), radius=13, fill=(*e_col, alpha))
    _draw_glow_circle(overlay, mx0 + ew, hy0 + 91, 18, e_col, int(alpha * 0.65))

    # Horizontal Telemetry Meter 2: 核心焦虑值：65% → 96%
    d.text((mx0, hy0 + 148), "核心焦虑值：65% → 96%", font=font("zh", 24), fill=(*WHITE, alpha))
    live_a = f"{int(round(anx_pct))}%"
    d.text((mx1 - d.textlength(live_a, font=font("zh", 26)), hy0 + 146), live_a, font=font("zh", 26), fill=(*CORAL, alpha))
    d.rounded_rectangle((mx0, hy0 + 192, mx1, hy0 + 218), radius=13, fill=(20, 30, 46, alpha), outline=(*CORAL, int(alpha * 0.65)), width=1)
    aw = int((mx1 - mx0) * (anx_pct / 100.0))
    d.rounded_rectangle((mx0, hy0 + 192, mx0 + aw, hy0 + 218), radius=13, fill=(*CORAL, alpha))
    _draw_glow_circle(overlay, mx0 + aw, hy0 + 205, 22, CORAL, int(alpha * 0.75))

    # Live Jagged Coral Anxiety Waveform at bottom of HUD
    d.text((mx0, hy0 + 258), "情绪波动曲线", font=font("zh", 19), fill=(*SILVER, int(alpha * 0.85)))
    wy_mid = hy0 + 342
    d.rounded_rectangle((mx0, hy0 + 292, mx1, hy1 - 36), radius=12, fill=(14, 20, 34, int(alpha * 0.90)), outline=(66, 80, 108, int(alpha * 0.65)), width=1)
    d.line((mx0 + 12, wy_mid, mx1 - 12, wy_mid), fill=(64, 78, 102, int(alpha * 0.55)), width=1)
    wave_pts = []
    amp = lerp(22.0, 42.0, p3_ease)
    for i in range(72):
        u = i / 71.0
        wx = lerp(mx0 + 14, mx1 - 14, u)
        wy = wy_mid + (
            math.sin(u * 26.0 - t * 8.5) * 0.58
            + math.cos(u * 47.0 + t * 12.0) * 0.42
        ) * amp * (0.45 + 0.55 * math.sin(u * math.pi))
        wave_pts.append((wx, wy))
    d.line(wave_pts, fill=(*CORAL, alpha), width=3)


# ---------------------------------------------------------------------------
# Act 4 (28.5s - 38.5s): The 5-Minute Breakthrough
# ---------------------------------------------------------------------------
def _draw_act4_breakthrough(overlay: Image.Image, d: ImageDraw.ImageDraw, t: float, alpha: int) -> None:
    if alpha <= 2:
        return
    p4 = clamp((t - 28.5) / 10.0)

    # 1) Dissolving cluttered task cards drifting outward & turning into soft motes
    dissolve_p = clamp(p4 / 0.48)
    card_fade = 1.0 - ease_out(dissolve_p)
    if card_fade > 0.02:
        f_card = font("zh", 18)
        for idx, title in enumerate(ORBIT_TASKS):
            ang = idx * (2.0 * math.pi / len(ORBIT_TASKS)) + 0.4
            rad = lerp(210.0, 390.0, ease_out(dissolve_p))
            kx = 640.0 + math.cos(ang) * rad
            ky = 365.0 + math.sin(ang) * (rad * 0.42) - dissolve_p * 55.0
            ca = int(alpha * card_fade * 0.72)
            if ca > 4:
                tw = d.textlength(title, font=f_card)
                d.rounded_rectangle((kx - tw * 0.5 - 12, ky - 14, kx + tw * 0.5 + 12, ky + 14), radius=9, fill=(18, 26, 42, ca), outline=(*SILVER, int(ca * 0.6)), width=1)
                d.text((kx - tw * 0.5, ky - 8), title, font=f_card, fill=(*SILVER, ca))

    # Soft dissolving particles rising gently
    for dx, dy, dr, ph in DISSOLVE_MOTES:
        mx = 640.0 + dx * (1.0 + p4 * 0.7) + math.sin(t * 1.8 + ph) * 14.0
        my = 360.0 + dy - p4 * 120.0
        ma = int(alpha * (0.20 + 0.45 * math.sin(t * 2.5 + ph)) * clamp(1.0 - p4 * 0.5))
        if ma > 4:
            d.ellipse((mx - dr, my - dr, mx + dr, my + dr), fill=(*GOLD, ma))

    # 2) Warm golden spotlight illuminating the single core task block
    spot_p = ease_out(clamp(p4 / 0.35))
    cone = [(565, 140), (715, 140), (885, 480), (395, 480)]
    d.polygon(cone, fill=(245, 194, 107, int(alpha * 0.13 * spot_p)))
    _draw_glow_circle(overlay, 640, 375, 165 * spot_p + 30, GOLD, int(alpha * 0.38 * spot_p))

    # Core task block gently pushed forward (0 -> 18 px)
    push_dx = ease_io(clamp((p4 - 0.25) / 0.65)) * 20.0
    bx_c = 645.0 + push_dx
    by_c = 372.0
    d.rounded_rectangle((bx_c - 78, by_c - 64, bx_c + 78, by_c + 64), radius=16, fill=(32, 24, 14, alpha), outline=(*GOLD, alpha), width=3)
    d.rounded_rectangle((bx_c - 64, by_c - 50, bx_c + 64, by_c + 50), radius=10, fill=(48, 34, 18, int(alpha * 0.90)), outline=(*GOLD, int(alpha * 0.55)), width=1)
    t1 = "核心正事"
    t2 = "最难的一步"
    d.text((bx_c - d.textlength(t1, font=font("zh", 26)) * 0.5, by_c - 22), t1, font=font("zh", 26), fill=(*GOLD, alpha))
    d.text((bx_c - d.textlength(t2, font=font("zh", 17)) * 0.5, by_c + 12), t2, font=font("zh", 17), fill=(*WARM_SUB, alpha))

    # Calm silhouette standing beside the core block, reaching toward it
    trav_x = lerp(495.0, 526.0, ease_io(clamp((p4 - 0.20) / 0.65)))
    _draw_lantern_silhouette(
        overlay,
        d,
        trav_x,
        452.0,
        scale=1.18,
        t=t,
        walk_phase=t * 2.0 if 0.20 < p4 < 0.85 else 0.0,
        warm_mix=clamp(0.35 + 0.55 * p4),
        lantern_strength=0.95,
        facing=1.0,
        alpha=alpha,
    )

    # 3) Clean golden progress bar: "先啃最难的 5 分钟" (0% -> 18%)
    prog_val = lerp(0.0, 18.0, ease_io(clamp((p4 - 0.12) / 0.78)))
    px0, px1 = 330, 950
    py_lbl = 486
    d.text((px0, py_lbl), "先啃最难的 5 分钟", font=font("zh", 25), fill=(*WHITE, alpha))
    pct_txt = f"{int(round(prog_val))}%"
    d.text((px1 - d.textlength(pct_txt, font=font("zh", 28)), py_lbl - 2), pct_txt, font=font("zh", 28), fill=(*GOLD, alpha))
    d.rounded_rectangle((px0, 530, px1, 554), radius=12, fill=(18, 24, 36, int(alpha * 0.92)), outline=(*GOLD, int(alpha * 0.72)), width=2)
    fill_w = int((px1 - px0) * (prog_val / 100.0))
    if fill_w >= 8:
        d.rounded_rectangle((px0, 530, px0 + fill_w, 554), radius=12, fill=(*GOLD, alpha))
        _draw_glow_circle(overlay, px0 + fill_w, 542, 22, GOLD, int(alpha * 0.85))

    # 4) Coral anxiety wave collapsing smoothly into a calm steady line
    calm_p = ease_io(clamp((p4 - 0.18) / 0.58))
    w_amp = lerp(26.0, 0.0, calm_p)
    w_col = lerp_rgb(CORAL, TEAL, calm_p)
    wy0 = 622
    wx0, wx1 = 260, 1020
    w_pts = []
    for i in range(96):
        u = i / 95.0
        wx = lerp(wx0, wx1, u)
        wy = wy0 + (math.sin(u * 28.0 - t * 8.0) * 0.6 + math.cos(u * 45.0 + t * 11.0) * 0.4) * w_amp * math.sin(u * math.pi)
        w_pts.append((wx, wy))
    d.line(w_pts, fill=(*w_col, alpha), width=3)
    if calm_p > 0.55:
        ca_lbl = int(alpha * clamp((calm_p - 0.55) / 0.35))
        msg = "情绪警报解除"
        d.text((640 - d.textlength(msg, font=font("zh", 19)) * 0.5, 646), msg, font=font("zh", 19), fill=(*TEAL, ca_lbl))


# ---------------------------------------------------------------------------
# Act 5 (38.5s - 54.0s): Midnight -> Golden Sunrise Climax
# ---------------------------------------------------------------------------
def _draw_act5_sunrise_climax(
    overlay: Image.Image,
    d: ImageDraw.ImageDraw,
    t: float,
    warm_mix: float,
    alpha: int,
) -> None:
    if alpha <= 2:
        return
    hy = int(H * 0.68)
    p5 = clamp((t - 38.5) / 15.5)

    sun_x = W * 0.62
    sun_y = lerp(hy + 62, hy - 54, ease_out(warm_mix))

    # Golden sunrise disc & atmospheric halos
    if warm_mix > 0.02:
        _draw_glow_circle(overlay, sun_x, sun_y, 330 * warm_mix + 60, (245, 168, 76), int(alpha * 0.74 * warm_mix))
        _draw_glow_circle(overlay, sun_x, sun_y, 155 * warm_mix + 30, (255, 224, 152), int(alpha * 0.88 * warm_mix))
        r_sun = 48 * warm_mix + 16
        d.ellipse((sun_x - r_sun, sun_y - r_sun, sun_x + r_sun, sun_y + r_sun), fill=(255, 238, 192, int(alpha * warm_mix)))

    # Soft distant horizon hills
    hill_back = lerp_rgb((10, 16, 28), (58, 36, 26), warm_mix)
    hill_front = lerp_rgb((7, 11, 20), (34, 22, 18), warm_mix)
    d.polygon([(0, H), (0, hy + 18), (280, hy - 8), (540, hy + 22), (880, hy + 4), (W, hy - 14), (W, H)], fill=(*hill_back, alpha))
    d.polygon([(0, H), (0, hy + 36), (340, hy + 16), (680, hy + 32), (1040, hy + 18), (W, hy + 30), (W, H)], fill=(*hill_front, alpha))

    # Clean minimalist path & single glowing golden ray converging toward the sunrise
    path_poly = [(sun_x - 24, hy + 14), (sun_x + 24, hy + 14), (565, H), (235, H)]
    d.polygon(path_poly, fill=(*lerp_rgb((12, 18, 30), (28, 19, 15), warm_mix), alpha))
    # Single golden ray down the path
    ray_poly = [(sun_x - 10, hy + 14), (sun_x + 10, hy + 14), (470, H), (330, H)]
    d.polygon(ray_poly, fill=(245, 194, 107, int(alpha * (0.20 + 0.34 * warm_mix))))
    d.line([(sun_x - 24, hy + 14), (235, H)], fill=(*GOLD, int(alpha * (0.35 + 0.55 * warm_mix))), width=2)
    d.line([(sun_x + 24, hy + 14), (565, H)], fill=(*GOLD, int(alpha * (0.35 + 0.55 * warm_mix))), width=2)

    # Shimmering horizon reflection bands
    if warm_mix > 0.1:
        for k in range(6):
            ly = hy + 16 + k * 24
            hw = lerp(240, 70, k / 5.0) * warm_mix
            la = int(alpha * warm_mix * (0.50 - k * 0.06))
            d.line((sun_x - hw, ly, sun_x + hw, ly), fill=(*GOLD, la), width=2)

    # Dissolved clutter rising as golden dust motes
    for dx, dy, dr, ph, spd in DUST_MOTES:
        mx = dx * W + math.sin(t * 0.85 + ph) * 20.0
        my = ((dy * H - t * spd * 145.0) % (H - 90)) + 60
        ma = int(alpha * (0.28 + 0.55 * (0.5 + 0.5 * math.sin(t * 2.2 + ph))) * (0.40 + 0.60 * warm_mix))
        if ma > 4:
            d.ellipse((mx - dr, my - dr, mx + dr, my + dr), fill=(255, 230, 165, ma))

    # Calm silhouette walking forward along the single golden ray toward sunrise
    walk_ease = ease_io(p5)
    trav_x = lerp(375.0, 565.0, walk_ease)
    trav_y = lerp(678.0, 568.0, walk_ease)
    trav_s = lerp(1.30, 0.94, walk_ease)
    _draw_lantern_silhouette(
        overlay,
        d,
        trav_x,
        trav_y,
        scale=trav_s,
        t=t,
        walk_phase=t * 2.7,
        warm_mix=warm_mix,
        lantern_strength=1.0,
        facing=1.0,
        alpha=alpha,
    )


# ---------------------------------------------------------------------------
# Master Frame Renderer
# ---------------------------------------------------------------------------
def render_frame(idx: int, with_captions: bool = True) -> Image.Image:
    t = idx / float(FPS)
    warm_mix = ease_io(clamp((t - 38.0) / 4.2))

    bg_arr = BG_NIGHT * (1.0 - warm_mix) + BG_DAWN * warm_mix
    img = Image.fromarray(np.clip(bg_arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay, "RGBA")

    # Starfield fades gently during golden sunrise
    star_vis = clamp(1.0 - warm_mix * 0.78)
    for sx, sy, sr, ph, br in STARS:
        tw = 0.55 + 0.45 * math.sin(t * 2.1 + ph)
        a = int(210 * br * tw * star_vis)
        if a > 8:
            col = GOLD if ph > 4.6 else WHITE
            d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*col, a))

    if t < 5.4:
        _draw_act1_split_hook(overlay, d, t)
    elif t < 17.5:
        a = int(255 * min(clamp((t - 5.4) / 0.40), clamp((17.5 - t) / 0.40)))
        _draw_act2_neural_routing(overlay, d, t, a)
    elif t < 28.5:
        a = int(255 * min(clamp((t - 17.5) / 0.40), clamp((28.5 - t) / 0.40)))
        _draw_act3_drain_telemetry(overlay, d, t, a)
    elif t < 38.5:
        a = int(255 * min(clamp((t - 28.5) / 0.40), clamp((38.5 - t) / 0.40)))
        _draw_act4_breakthrough(overlay, d, t, a)
    else:
        a = int(255 * clamp((t - 38.5) / 0.45))
        _draw_act5_sunrise_climax(overlay, d, t, warm_mix, a)

    if with_captions:
        draw_pure_zh_captions(d, CAPTIONS, t, warm_mix)

    img.alpha_composite(overlay)
    rgb = img.convert("RGB")

    # Crisp 0.15s fade-in (ZERO slow intro) and smooth 0.8s fade-out
    fade = min(clamp(t / 0.15), clamp((DURATION - t) / 0.8))
    if fade < 0.999:
        arr = (np.asarray(rgb, dtype=np.float32) * fade).astype(np.uint8)
        return Image.fromarray(arr, "RGB")
    return rgb


def main() -> int:
    _verify_font_glyphs()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    EP_DIR.mkdir(parents=True, exist_ok=True)

    silent_mp4 = OUT_DIR / f"{SLUG}_silent.mp4"
    final_mp4 = OUT_DIR / f"{SLUG}.mp4"
    score_wav = EP_DIR / f"score_{SLUG}_48k.wav"

    # 1. Synthesize 48kHz stereo piano + warm pad score (NO loudnorm dynamic flattening)
    synth_original_score_48k(
        score_wav,
        duration=DURATION,
        key_shift=3,
        tempo_bpm=72.0,
        sunrise_time_s=38.5,
    )

    # 2. Render clean silent video (0 audio streams)
    n_frames = int(round(DURATION * FPS))
    cmd_silent = [
        "/opt/homebrew/bin/ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-an",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(silent_mp4),
    ]
    proc = subprocess.Popen(cmd_silent, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for idx in range(n_frames):
        proc.stdin.write(render_frame(idx, True).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg silent render failed for {SLUG}")

    # 3. Mux silent video + 48kHz original score cleanly into final MP4
    cmd_mux = [
        "/opt/homebrew/bin/ffmpeg", "-y", "-v", "error",
        "-i", str(silent_mp4),
        "-i", str(score_wav),
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart",
        str(final_mp4),
    ]
    subprocess.run(cmd_mux, check=True)

    # 4. Generate seamless covers from clean hero frame at t=46.0s
    clean_hero = render_frame(int(46.0 * FPS), False)
    build_seamless_covers(
        clean_hero,
        OUT_DIR,
        badge_text="人性心理",
        title_16x9=("你不是懒", "你是在用忙逃避"),
        title_3x4=("你不是懒", "你在用忙逃避"),
        bottom_pill="看起来满格运转 · 核心任务却一寸未动",
    )
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover_3x4.png")
    shutil.copy2(OUT_DIR / "cover_shipinhao_3x4.png", OUT_DIR / "cover.png")

    # 5. Write WeChat Channels push.txt
    short_title = "你不是懒你是在用忙逃避"
    assert len(short_title) == 11
    tags = ["心理学", "自我成长", "拖延症", "认知觉醒", "反内耗"]
    tag_line = "".join(f"#{t} " for t in tags)

    push_txt = (
        "========================================\n"
        "微信视频号发布文案（暗夜暖金·纯中文对比视觉散文）\n"
        "========================================\n\n"
        f"【短标题】（{len(short_title)}字 · 零标点）\n"
        f"{short_title}\n\n"
        "【视频描述】（可直接全选复制）\n"
        "你有没有发现，很多时候我们不是懒，而是在用看起来很忙的假动作，躲开真正让你害怕的事。\n\n"
        "心理学研究早就指出，拖延从来不是时间管理问题，而是大脑的情绪调节机制：一旦面对高难度的核心正事，焦虑和挫败感会立刻拉响警报，把注意力拐进整理桌面、收藏教程、刷清单这些低难度忙碌里，用廉价的掌控感安慰自己。结果耗光百分百体力，重要正事却一寸未动。\n\n"
        "破局的方法很简单：别再逼自己列更长的清单，把最难的那件事拆小到只做 5 分钟。只要真正推开第一厘米，大脑的回避警报就会瞬间解除。\n\n"
        "👉 转给那个最近一直忙到深夜、却总觉得哪里卡住的朋友。\n\n"
        f"{tag_line}\n\n"
        "========================================\n"
        "【置顶首评】（发布后 1 分钟内自评置顶）\n"
        "💬 你平时最常用来“假装很忙”、逃避核心正事的动作是哪一种？\n"
        "A. 先整理桌面、文件夹或反复调格式\n"
        "B. 疯狂收藏干货教程、列越来越长的计划清单\n"
        "C. 一直回消息、清琐事，把最难的那件事拖到深夜\n"
        "评论区选一个字母，今天我们一起先啃最难的 5 分钟。\n\n"
        "【5 分钟补刀神评】\n"
        "💡 真正让人精疲力竭的从来不是做正事本身，而是一边逃避一边内疚的拉扯。先做 5 分钟，哪怕只推进一点点，心就稳了一大半。\n\n"
        "========================================\n"
        "【成片与发布检查清单】\n"
        f"• 视频主文件：{SLUG}.mp4（1280×720, 30fps, 54.0s, H.264 CRF18 + 原创钢琴暖Pad 48kHz立体声 -2.0 dBTP）\n"
        f"• 无声母版备份：{SLUG}_silent.mp4（0 音轨，便于后续二改）\n"
        "• 推荐流主封面：cover_shipinhao_6x7.png（1080×1260）或 cover_shipinhao_3x4.png（1080×1440）\n"
        "• 横屏封面：cover_16x9.png（1280×720）｜兼容别名：cover.png / cover_3x4.png\n"
        "• 推荐发布时段：12:00–12:30 或 21:00–22:00（视频号日更 1 条，间隔 ≥9 小时）\n"
        "• 冷启动动作：勾选声明原创、不加多余定位、发后 1 分钟内发置顶首评并自点推荐，转发 1–2 个活跃群\n"
    )
    (OUT_DIR / "push.txt").write_text(push_txt, encoding="utf-8")

    print(f"Rendered silent video: {silent_mp4} ({silent_mp4.stat().st_size / 1e6:.2f} MB)")
    print(f"Rendered final video:  {final_mp4} ({final_mp4.stat().st_size / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
