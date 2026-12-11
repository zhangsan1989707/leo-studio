#!/usr/bin/env python3
"""
「AI风向标」专属免版权 BGM 音乐库生成器
使用减法合成 + 立体声延迟/混响 + 完整鼓组(Kick/808/Snare/Clap/Rim/HiHat) + 琶音(Arp) + 氛围铺底(Pad/Choir/Strings)
在 public/bgm/ 目录下生成 27 首不同情绪的高品质、可循环、100% 无版权背景音乐，供所有视频重复使用。
"""

import json
import os
import subprocess
from pathlib import Path

import numpy as np
from scipy.signal import butter, lfilter, sosfilt
import soundfile as sf

SR = 44100
ROOT_DIR = Path(__file__).resolve().parent.parent
BGM_DIR = ROOT_DIR / "public" / "bgm"


def midi_to_hz(m: float) -> float:
    return 440.0 * (2.0 ** ((m - 69.0) / 12.0))


def lowpass(x: np.ndarray, cutoff: float, order: int = 3) -> np.ndarray:
    nyq = 0.5 * SR
    norm_cut = min(0.95, max(0.002, cutoff / nyq))
    sos = butter(order, norm_cut, btype="low", output="sos")
    return sosfilt(sos, x)


def highpass(x: np.ndarray, cutoff: float, order: int = 2) -> np.ndarray:
    nyq = 0.5 * SR
    norm_cut = min(0.95, max(0.002, cutoff / nyq))
    sos = butter(order, norm_cut, btype="high", output="sos")
    return sosfilt(sos, x)


def bandpass(x: np.ndarray, low: float, high: float, order: int = 2) -> np.ndarray:
    nyq = 0.5 * SR
    lo = min(0.92, max(0.002, low / nyq))
    hi = min(0.96, max(lo + 0.01, high / nyq))
    sos = butter(order, [lo, hi], btype="band", output="sos")
    return sosfilt(sos, x)


def saw_wave(freq: float, t: np.ndarray) -> np.ndarray:
    return 2.0 * ((freq * t) % 1.0) - 1.0


def tri_wave(freq: float, t: np.ndarray) -> np.ndarray:
    return 2.0 * np.abs(2.0 * ((freq * t) % 1.0) - 1.0) - 1.0


def add_stereo_delay(stereo: np.ndarray, delay_sec: float, feedback: float = 0.35, mix: float = 0.28) -> np.ndarray:
    """Ping-pong stereo delay for lush electronic space."""
    d_l = int(delay_sec * SR)
    d_r = int(delay_sec * 1.5 * SR)
    out = stereo.copy()
    n = len(stereo)
    buf_l = np.zeros(n)
    buf_r = np.zeros(n)
    # 3-tap analytical ping-pong (fast vectorized)
    for tap in range(1, 5):
        gain = (feedback ** tap) * mix
        off_l = d_l * tap
        off_r = d_r * tap
        if off_l < n:
            buf_l[off_l:] += stereo[: n - off_l, 1 if tap % 2 else 0] * gain
        if off_r < n:
            buf_r[off_r:] += stereo[: n - off_r, 0 if tap % 2 else 1] * gain
    out[:, 0] += lowpass(buf_l, 3200, order=2)
    out[:, 1] += lowpass(buf_r, 3200, order=2)
    return out


def add_simple_reverb(stereo: np.ndarray, mix: float = 0.22) -> np.ndarray:
    """Vectorized multi-tap Schroeder-style stereo room reverb."""
    taps_l = [(0.0297, 0.50), (0.0371, 0.42), (0.0533, 0.34), (0.0789, 0.25), (0.112, 0.16)]
    taps_r = [(0.0313, 0.50), (0.0419, 0.42), (0.0591, 0.34), (0.0843, 0.25), (0.119, 0.16)]
    n = len(stereo)
    wet = np.zeros_like(stereo)
    for d, g in taps_l:
        off = int(d * SR)
        if off < n:
            wet[off:, 0] += stereo[: n - off, 0] * g
    for d, g in taps_r:
        off = int(d * SR)
        if off < n:
            wet[off:, 1] += stereo[: n - off, 1] * g
    wet[:, 0] = lowpass(wet[:, 0], 4000, order=2)
    wet[:, 1] = lowpass(wet[:, 1], 4000, order=2)
    return stereo + wet * mix


def synth_kick(punch: float = 1.0) -> np.ndarray:
    n = int(0.32 * SR)
    t = np.arange(n) / SR
    freq = 46.0 + 135.0 * np.exp(-t * 34.0)
    phase = 2.0 * np.pi * np.cumsum(freq) / SR
    body = np.sin(phase) * np.exp(-t * 9.5)
    click = np.sin(2.0 * np.pi * 1400.0 * t) * np.exp(-t * 140.0) * 0.22
    return np.tanh((body + click) * (1.25 * punch))


def synth_snare(rng: np.random.Generator) -> np.ndarray:
    n = int(0.22 * SR)
    t = np.arange(n) / SR
    noise = bandpass(rng.standard_normal(n), 900, 7500, order=2) * np.exp(-t * 18.0)
    tone = np.sin(2.0 * np.pi * (185.0 + 60.0 * np.exp(-t * 45.0)) * t) * np.exp(-t * 24.0) * 0.55
    return np.tanh((noise * 0.75 + tone) * 1.1)


def synth_clap(rng: np.random.Generator) -> np.ndarray:
    n = int(0.24 * SR)
    t = np.arange(n) / SR
    env = (
        np.exp(-((t - 0.000) / 0.004) ** 2) * 0.6
        + np.exp(-((t - 0.011) / 0.005) ** 2) * 0.7
        + np.exp(-((t - 0.022) / 0.006) ** 2) * 0.85
        + np.where(t > 0.022, np.exp(-(t - 0.022) * 16.0), 0.0)
    )
    noise = bandpass(rng.standard_normal(n), 1100, 5800, order=2)
    return np.tanh(noise * env * 0.65)


def synth_hihat(rng: np.random.Generator, open_hat: bool = False) -> np.ndarray:
    dur = 0.20 if open_hat else 0.055
    n = int(dur * SR)
    t = np.arange(n) / SR
    decay = 13.0 if open_hat else 65.0
    noise = highpass(rng.standard_normal(n), 6800, order=2)
    return noise * np.exp(-t * decay) * (0.24 if open_hat else 0.18)


def synth_pluck(midi_note: float, dur_sec: float, brightness: float = 2400.0) -> np.ndarray:
    n = int(dur_sec * SR)
    t = np.arange(n) / SR
    f = midi_to_hz(midi_note)
    # Detuned supersaw/tri blend
    w = (
        0.45 * saw_wave(f, t)
        + 0.35 * saw_wave(f * 1.004, t)
        + 0.20 * tri_wave(f * 2.0, t)
    )
    env = np.minimum(1.0, t / 0.006) * np.exp(-t / max(0.08, dur_sec * 0.42))
    return lowpass(w * env, brightness, order=2)


def synth_pad_chord(midi_notes: list[int], dur_sec: float, cutoff: float = 1350.0) -> np.ndarray:
    n = int(dur_sec * SR)
    t = np.arange(n) / SR
    left = np.zeros(n)
    right = np.zeros(n)
    for idx, m in enumerate(midi_notes):
        f = midi_to_hz(m)
        w1 = 0.55 * saw_wave(f * 0.997, t) + 0.45 * np.sin(2.0 * np.pi * f * t)
        w2 = 0.55 * saw_wave(f * 1.003, t) + 0.45 * np.sin(2.0 * np.pi * f * 2.0 * t) * 0.25
        if idx % 2 == 0:
            left += w1
            right += w2
        else:
            left += w2
            right += w1
    fade_in = np.minimum(1.0, t / 0.35)
    fade_out = np.minimum(1.0, (dur_sec - t) / 0.35)
    env = fade_in * fade_out
    left = lowpass(left * env, cutoff, order=3)
    right = lowpass(right * env, cutoff, order=3)
    return np.stack([left, right], axis=1) / max(1, len(midi_notes))


def synth_bass_note(midi_note: float, dur_sec: float, cutoff: float = 520.0) -> np.ndarray:
    n = int(dur_sec * SR)
    t = np.arange(n) / SR
    f = midi_to_hz(midi_note)
    sub = np.sin(2.0 * np.pi * f * t) * 0.65
    saw = saw_wave(f, t) * 0.35
    env = np.minimum(1.0, t / 0.008) * np.exp(-t / max(0.12, dur_sec * 0.75))
    return lowpass((sub + saw) * env, cutoff, order=3)


def synth_808_sub(midi_note: float, dur_sec: float, drive: float = 2.1) -> np.ndarray:
    """Deep, punchy 808 sub-bass with transient pitch-drop and warm saturation."""
    n = max(1, int(dur_sec * SR))
    t = np.arange(n) / SR
    f_target = midi_to_hz(midi_note)
    freq = f_target + max(65.0, f_target * 2.1) * np.exp(-t * 42.0)
    phase = 2.0 * np.pi * np.cumsum(freq) / SR
    sub = np.sin(phase)
    harm = 0.32 * np.sin(2.0 * phase) + 0.14 * np.sin(3.0 * phase)
    click = np.sin(2.0 * np.pi * 1100.0 * t) * np.exp(-t * 150.0) * 0.18
    env = np.minimum(1.0, t / 0.005) * np.exp(-t / max(0.28, dur_sec * 0.85))
    sig = np.tanh((sub + harm) * drive) * env + click
    return lowpass(sig, 240.0, order=3)


def synth_rim_snap(rng: np.random.Generator) -> np.ndarray:
    """Crisp dark trap rimshot / snap transient."""
    n = int(0.11 * SR)
    t = np.arange(n) / SR
    wood = np.sin(2.0 * np.pi * 430.0 * t) * np.exp(-t * 58.0) * 0.65
    ring = np.sin(2.0 * np.pi * 1680.0 * t) * np.exp(-t * 85.0) * 0.45
    snap = bandpass(rng.standard_normal(n), 2400.0, 7200.0, order=2) * np.exp(-t * 72.0) * 0.55
    return np.tanh((wood + ring + snap) * 1.35)


def synth_dark_choir_pad(
    midi_notes: list[int], dur_sec: float, f1: float = 420.0, f2: float = 960.0
) -> np.ndarray:
    """Haunting multi-detuned vocal-formant bandpass choir pad."""
    n = max(1, int(dur_sec * SR))
    t = np.arange(n) / SR
    left = np.zeros(n)
    right = np.zeros(n)
    vib = 1.0 + 0.0028 * np.sin(2.0 * np.pi * 5.1 * t)
    detunes = (-0.007, -0.003, 0.0, 0.0035, 0.0075)
    for idx, m in enumerate(midi_notes):
        f_base = midi_to_hz(m)
        voice_l = np.zeros(n)
        voice_r = np.zeros(n)
        for d_i, det in enumerate(detunes):
            freq = f_base * (1.0 + det) * vib
            phase = np.cumsum(freq) / SR
            osc = 0.65 * (2.0 * (phase % 1.0) - 1.0) + 0.35 * np.sin(2.0 * np.pi * phase)
            if d_i % 2 == 0:
                voice_l += osc
            else:
                voice_r += osc
        if idx % 2 == 0:
            left += voice_l * 1.1 + voice_r * 0.7
            right += voice_r * 1.1 + voice_l * 0.7
        else:
            left += voice_r * 1.1 + voice_l * 0.7
            right += voice_l * 1.1 + voice_r * 0.7
    fade_in = np.minimum(1.0, t / 0.45)
    fade_out = np.minimum(1.0, np.maximum(0.0, (dur_sec - t) / 0.45))
    env = fade_in * fade_out
    ch_l = bandpass(left * env, f1 * 0.62, f1 * 1.48, order=2) * 0.72 + bandpass(
        left * env, f2 * 0.72, f2 * 1.35, order=2
    ) * 0.48
    ch_r = bandpass(right * env, f1 * 0.62, f1 * 1.48, order=2) * 0.72 + bandpass(
        right * env, f2 * 0.72, f2 * 1.35, order=2
    ) * 0.48
    return np.stack([ch_l, ch_r], axis=1) / max(1, len(midi_notes))


def synth_dark_lead(midi_note: float, dur_sec: float, cutoff: float = 2800.0) -> np.ndarray:
    """Aggressive distorted dark synth lead for post-drop hooks."""
    n = max(1, int(dur_sec * SR))
    t = np.arange(n) / SR
    f = midi_to_hz(midi_note)
    w = (
        0.48 * saw_wave(f, t)
        + 0.32 * saw_wave(f * 1.005, t)
        + 0.25 * saw_wave(f * 0.5, t)
        + 0.20 * np.sign(np.sin(2.0 * np.pi * f * t))
    )
    env = np.minimum(1.0, t / 0.006) * np.exp(-t / max(0.10, dur_sec * 0.62))
    driven = np.tanh(w * 2.2) * env
    return lowpass(highpass(driven, 140.0, order=2), cutoff, order=3)


def synth_impact_boom(rng: np.random.Generator, dur_sec: float = 1.6) -> np.ndarray:
    """Cinematic sub-bass drop impact + crisp crash burst."""
    n = max(1, int(dur_sec * SR))
    t = np.arange(n) / SR
    freq = 36.0 + 165.0 * np.exp(-t * 22.0)
    phase = 2.0 * np.pi * np.cumsum(freq) / SR
    sub = np.sin(phase) * np.exp(-t * 2.1)
    punch = np.tanh(sub * 2.0)
    crash_l = highpass(rng.standard_normal(n), 2800.0, order=2) * np.exp(-t * 3.8) * 0.30
    crash_r = highpass(rng.standard_normal(n), 2950.0, order=2) * np.exp(-t * 3.6) * 0.30
    return np.stack([punch + crash_l, punch + crash_r], axis=1)


def synth_riser(rng: np.random.Generator, dur_sec: float = 4.2) -> np.ndarray:
    """Sweeping tension noise + pitch riser leading into a drop."""
    n = max(1, int(dur_sec * SR))
    t = np.arange(n) / SR
    prog = t / max(0.1, dur_sec)
    noise = bandpass(rng.standard_normal(n), 900.0, 5200.0, order=2)
    sweep_tone = saw_wave(110.0 + 380.0 * (prog ** 2.2), t) * 0.22
    env = (prog ** 2.6) * np.minimum(1.0, (dur_sec - t) / 0.04)
    l = (noise * 0.55 + sweep_tone) * env
    r = (bandpass(rng.standard_normal(n), 1100.0, 5600.0, order=2) * 0.55 + sweep_tone) * env
    return np.stack([l, r], axis=1)


def synth_piano_bell(midi_note: float, dur_sec: float) -> np.ndarray:
    """Warm emotional piano-bell tone for reflective intros."""
    n = max(1, int(dur_sec * SR))
    t = np.arange(n) / SR
    f = midi_to_hz(midi_note)
    fund = np.sin(2.0 * np.pi * f * t) * np.exp(-t * 2.4)
    h2 = 0.34 * np.sin(2.0 * np.pi * f * 2.0 * t) * np.exp(-t * 4.2)
    h3 = 0.14 * np.sin(2.0 * np.pi * f * 3.0 * t) * np.exp(-t * 7.5)
    hammer = np.sin(2.0 * np.pi * f * 5.0 * t) * np.exp(-t * 38.0) * 0.08
    env = np.minimum(1.0, t / 0.005)
    return lowpass((fund + h2 + h3 + hammer) * env, 3600.0, order=2)


def synth_cinematic_strings(midi_notes: list[int], dur_sec: float, cutoff: float = 2600.0) -> np.ndarray:
    """Lush wide-stereo soaring cinematic string ensemble."""
    n = max(1, int(dur_sec * SR))
    t = np.arange(n) / SR
    left = np.zeros(n)
    right = np.zeros(n)
    vib = 1.0 + 0.003 * np.sin(2.0 * np.pi * 5.4 * t)
    for idx, m in enumerate(midi_notes):
        f = midi_to_hz(m)
        # Bowed saw stack + high octave shimmer on top voice
        oct_mul = 2.0 if idx == len(midi_notes) - 1 else 1.0
        for det, pan_side in ((-0.0045, 0), (0.0, 2), (0.0045, 1)):
            phase = np.cumsum(f * oct_mul * (1.0 + det) * vib) / SR
            bow = 0.65 * (2.0 * (phase % 1.0) - 1.0) + 0.35 * (2.0 * np.abs(2.0 * (phase % 1.0) - 1.0) - 1.0)
            if pan_side == 0:
                left += bow
                right += bow * 0.45
            elif pan_side == 1:
                right += bow
                left += bow * 0.45
            else:
                left += bow * 0.72
                right += bow * 0.72
    fade_in = np.minimum(1.0, t / 0.42)
    fade_out = np.minimum(1.0, np.maximum(0.0, (dur_sec - t) / 0.42))
    env = fade_in * fade_out
    return np.stack([lowpass(left * env, cutoff, order=3), lowpass(right * env, cutoff, order=3)], axis=1) / max(
        1, len(midi_notes) * 1.4
    )


def place_mono(mix: np.ndarray, sig: np.ndarray, start: int, gain: float = 1.0, pan: float = 0.0) -> None:
    if start >= len(mix):
        return
    end = min(len(mix), start + len(sig))
    seg = sig[: end - start] * gain
    gl = np.cos((pan + 1.0) * np.pi / 4.0)
    gr = np.sin((pan + 1.0) * np.pi / 4.0)
    mix[start:end, 0] += seg * gl
    mix[start:end, 1] += seg * gr


def place_stereo(mix: np.ndarray, sig: np.ndarray, start: int, gain: float = 1.0) -> None:
    if start >= len(mix):
        return
    end = min(len(mix), start + len(sig))
    mix[start:end] += sig[: end - start] * gain


def render_track(spec: dict, out_mp3: Path) -> None:
    rng = np.random.default_rng(spec["seed"])
    bpm = spec["bpm"]
    beat = 60.0 / bpm
    step16 = beat / 4.0
    bars = spec["bars"]
    bar_sec = 4.0 * beat
    total_sec = bars * bar_sec
    total_samples = int(total_sec * SR)

    drums = np.zeros((total_samples, 2))
    music = np.zeros((total_samples, 2))
    sidechain = np.ones(total_samples)

    kick = synth_kick(spec.get("kick_punch", 1.0))
    snare = synth_snare(rng)
    clap = synth_clap(rng)
    rim = synth_rim_snap(rng)

    chords = spec["chords"]
    bass_notes = spec["bass"]
    arp_pattern = spec["arp_pattern"]
    kick_steps = set(spec["kick_steps"])
    snare_steps = set(spec["snare_steps"])
    hat_style = spec.get("hat_style", "16th")
    use_clap = spec.get("use_clap", True)
    use_rim = spec.get("use_rim", False)
    use_808 = spec.get("sub_808", False)
    use_choir = spec.get("choir_pad", False)
    piano_until_bar = spec.get("piano_until_bar")
    strings_from_bar = spec.get("strings_from_bar")
    drums_from_bar = int(spec.get("drums_from_bar", 2))
    lead_pattern = spec.get("lead_pattern")
    drop_at_sec = float(spec.get("drop_at_sec") or 0.0)
    drop_silence_sec = float(spec.get("drop_silence_sec", 0.45))
    buildup_gain = float(spec.get("buildup_gain", 0.42))
    drop_gain = float(spec.get("drop_gain", 1.35))
    drop_silence_start = max(0.0, drop_at_sec - drop_silence_sec) if drop_at_sec > 0 else -1.0

    for bar in range(bars):
        bar_sec_start = bar * bar_sec
        bar_start = int(bar_sec_start * SR)
        chord_idx = bar % len(chords)
        chord = chords[chord_idx]
        bass_root = bass_notes[chord_idx]

        # Arrangement dynamics:
        # bars 0..drums_from_bar-1: intro (pad/piano + arp + light hats)
        # bars drums_from_bar..bars-1: full groove with optional drop/soar orchestration
        is_intro = bar < drums_from_bar
        is_break = (bars >= 24) and (bar in (16, 17))
        full_drums = not is_intro and not is_break

        # 1. Warm stereo Pad / Choir / Cinematic Strings
        pad_gain = spec.get("pad_gain", 0.34) * (1.15 if is_break else 1.0)
        if use_choir:
            pad_sig = synth_dark_choir_pad(
                chord,
                bar_sec + 0.20,
                f1=spec.get("choir_f1", 410.0),
                f2=spec.get("choir_f2", 940.0),
            )
            place_stereo(music, pad_sig, bar_start, gain=pad_gain)
        elif strings_from_bar is not None and bar >= int(strings_from_bar):
            swell = min(1.18, 0.72 + 0.12 * (bar - int(strings_from_bar)))
            str_sig = synth_cinematic_strings(chord, bar_sec + 0.25, cutoff=spec.get("pad_cutoff", 2600.0))
            place_stereo(music, str_sig, bar_start, gain=pad_gain * swell)
        else:
            pad_sig = synth_pad_chord(chord, bar_sec + 0.15, cutoff=spec.get("pad_cutoff", 1300))
            place_stereo(music, pad_sig, bar_start, gain=pad_gain)

        # 2. Step sequencer (16 steps per bar)
        for s in range(16):
            step_sec = bar_sec_start + s * step16
            st = int(step_sec * SR)
            if st >= total_samples:
                break

            post_drop = (drop_at_sec <= 0.0) or (step_sec >= drop_at_sec - 1e-4)

            # Kick + Sidechain ducking
            if full_drums and s in kick_steps:
                k_gain = spec.get("kick_gain", 0.85) * (1.25 if (drop_at_sec > 0 and post_drop) else 1.0)
                place_mono(drums, kick, st, gain=k_gain, pan=0.0)
                duck_n = int(0.18 * SR)
                de = min(total_samples, st + duck_n)
                curve = 0.42 + 0.58 * (np.linspace(0.0, 1.0, de - st) ** 0.55)
                sidechain[st:de] = np.minimum(sidechain[st:de], curve)

            # Snare / Clap / Rim Snap
            if full_drums and s in snare_steps:
                hit = rim if use_rim else (clap if use_clap else snare)
                place_mono(drums, hit, st, gain=spec.get("snare_gain", 0.58), pan=0.05)

            # Hi-hats
            if not is_break:
                if hat_style == "trap":
                    if s % 2 == 0 or (full_drums and s in (7, 13, 15)):
                        is_open = (s == 14) and full_drums
                        hat = synth_hihat(rng, open_hat=is_open)
                        vel = 0.92 if (s % 4 == 2) else (0.62 if s % 2 == 0 else 0.46)
                        place_mono(drums, hat, st, gain=vel * spec.get("hat_gain", 0.48), pan=0.18 if s % 2 else -0.18)
                    if full_drums and bar % 2 == 1 and s == 15:
                        # Trap triplet micro-roll before downbeat
                        for sub in (1, 2):
                            sub_st = st + int((step16 * sub / 3.0) * SR)
                            place_mono(drums, synth_hihat(rng, open_hat=False), sub_st, gain=0.38 * spec.get("hat_gain", 0.48), pan=0.22)
                elif hat_style == "16th":
                    is_open = (s == 14) and full_drums
                    hat = synth_hihat(rng, open_hat=is_open)
                    vel = 0.9 if (s % 4 == 2) else (0.55 if s % 2 == 0 else 0.35)
                    if is_intro and s % 2 == 1:
                        continue
                    place_mono(drums, hat, st, gain=vel * spec.get("hat_gain", 0.55), pan=0.18 if s % 2 else -0.15)
                elif hat_style == "8th" and s % 2 == 0:
                    hat = synth_hihat(rng, open_hat=(s == 14 and full_drums))
                    vel = 0.85 if (s % 4 == 2) else 0.5
                    place_mono(drums, hat, st, gain=vel * spec.get("hat_gain", 0.45), pan=0.12)

            # Rolling Bassline or Deep 808 Sub
            if not is_break and s in spec["bass_steps"]:
                if drop_at_sec > 0 and not post_drop:
                    # Keep pre-drop tension taut with filtered mid-bass pulse
                    b_sig = synth_bass_note(bass_root + 12, step16 * 1.4, cutoff=280.0)
                    place_mono(music, b_sig, st, gain=spec.get("bass_gain", 0.58) * 0.55, pan=0.0)
                elif use_808:
                    dur_808 = step16 * (3.6 if s in (0, 8) else 2.2)
                    b_sig = synth_808_sub(bass_root, dur_808, drive=spec.get("sub_drive", 2.2))
                    place_mono(music, b_sig, st, gain=spec.get("bass_gain", 0.95), pan=0.0)
                else:
                    oct_up = 12 if (s in (6, 14)) else 0
                    b_sig = synth_bass_note(bass_root + oct_up, step16 * 1.9, cutoff=spec.get("bass_cutoff", 520))
                    place_mono(music, b_sig, st, gain=spec.get("bass_gain", 0.58), pan=0.0)

            # Melodic Synth Arpeggio Pluck / Piano-Bell Intro
            arp_idx = arp_pattern[s]
            if arp_idx is not None:
                note_m = chord[arp_idx % len(chord)] + (12 if arp_idx >= len(chord) else 0)
                if piano_until_bar is not None and bar < int(piano_until_bar):
                    p_sig = synth_piano_bell(note_m, step16 * 3.0)
                else:
                    p_sig = synth_pluck(note_m, step16 * 2.2, brightness=spec.get("arp_bright", 2500))
                pan = -0.35 if (s % 2 == 0) else 0.35
                place_mono(music, p_sig, st, gain=spec.get("arp_gain", 0.30), pan=pan)

            # Aggressive Post-Drop Dark Synth Lead
            if lead_pattern is not None and post_drop and s < len(lead_pattern):
                lead_idx = lead_pattern[s]
                if lead_idx is not None:
                    l_note = chord[lead_idx % len(chord)] + (12 if lead_idx >= len(chord) else 0)
                    l_sig = synth_dark_lead(l_note, step16 * 2.1, cutoff=spec.get("lead_cutoff", 2900.0))
                    place_mono(music, l_sig, st, gain=spec.get("lead_gain", 0.36), pan=0.15 if s % 4 == 0 else -0.15)

    # Apply stereo delay & reverb to melodic/pad layer (keep drums dry & punchy!)
    music = add_stereo_delay(music, delay_sec=beat * 0.75, feedback=0.32, mix=0.26)
    music = add_simple_reverb(music, mix=0.22)

    # Apply sidechain compression to music bus
    music[:, 0] *= sidechain
    music[:, 1] *= sidechain

    mix = drums + music

    # Dynamic Tension -> Silence Gap -> Massive Drop Envelope (e.g. 15.0s drop)
    if drop_at_sec > 0.0:
        sil_start_idx = min(total_samples, int(drop_silence_start * SR))
        drop_idx = min(total_samples, int(drop_at_sec * SR))
        riser_dur = min(4.2, drop_silence_start)
        if riser_dur > 0.5 and sil_start_idx > int(riser_dur * SR):
            riser_sig = synth_riser(rng, riser_dur)
            place_stereo(mix, riser_sig, sil_start_idx - len(riser_sig), gain=0.48)

        # Build-up envelope (0..drop_silence_start): tight restrained tension
        if sil_start_idx > 0:
            ramp = np.linspace(buildup_gain * 0.86, buildup_gain * 1.15, sil_start_idx)[:, None]
            mix[:sil_start_idx] *= ramp
            fade_cut = min(sil_start_idx, int(0.025 * SR))
            if fade_cut > 0:
                mix[sil_start_idx - fade_cut : sil_start_idx] *= np.linspace(1.0, 0.0, fade_cut)[:, None]

        # Dramatic silence drop window right before drop_at_sec
        if drop_idx > sil_start_idx:
            mix[sil_start_idx:drop_idx] = 0.0

        # Massive bass/synth slam at exact drop_at_sec
        if drop_idx < total_samples:
            mix[drop_idx:] *= drop_gain
            boom_sig = synth_impact_boom(rng, dur_sec=1.8)
            place_stereo(mix, boom_sig, drop_idx, gain=0.85 * drop_gain)
            # Re-trigger lead + 808 hit right on exact drop sample if between grid steps
            drop_bar = min(bars - 1, int(drop_at_sec / bar_sec))
            drop_chord = chords[drop_bar % len(chords)]
            drop_bass = bass_notes[drop_bar % len(bass_notes)]
            place_mono(mix, synth_808_sub(drop_bass, 0.95, drive=2.2), drop_idx, gain=0.82 * drop_gain, pan=0.0)
            place_mono(mix, synth_dark_lead(drop_chord[0] + 12, 0.65, cutoff=3200.0), drop_idx, gain=0.42 * drop_gain, pan=0.0)
    elif spec.get("soar_intro_gain") is not None and spec.get("strings_from_bar") is not None:
        # Gentle intimate intro -> swelling lush soaring chorus arc
        intro_end_sec = int(spec["strings_from_bar"]) * bar_sec
        intro_idx = min(total_samples, int(intro_end_sec * SR))
        sw_end_idx = min(total_samples, int((intro_end_sec + bar_sec * 2.0) * SR))
        g0 = float(spec.get("soar_intro_gain", 0.45))
        g1 = float(spec.get("soar_chorus_gain", 1.15))
        if intro_idx > 0:
            mix[:intro_idx] *= g0
        if sw_end_idx > intro_idx:
            mix[intro_idx:sw_end_idx] *= np.linspace(g0, g1, sw_end_idx - intro_idx)[:, None]
        if sw_end_idx < total_samples:
            mix[sw_end_idx:] *= g1

    # Smooth loop-safe fade at very edges (0.2s)
    fade = int(0.25 * SR)
    mix[:fade] *= np.linspace(0.0, 1.0, fade)[:, None]
    mix[-fade:] *= np.linspace(1.0, 0.0, fade)[:, None]

    # Gentle bus mastering (soft tape saturation + peak normalize to -1.2dB)
    mix = np.tanh(mix * 1.15)
    peak = np.max(np.abs(mix)) + 1e-9
    mix = mix / peak * 0.88

    tmp_wav = out_mp3.with_suffix(".wav")
    tmp_mp3 = out_mp3.with_name(f"{out_mp3.stem}.tmp.mp3")
    try:
        sf.write(str(tmp_wav), mix, SR)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(tmp_wav),
                "-c:a",
                "libmp3lame",
                "-b:a",
                "192k",
                str(tmp_mp3),
            ],
            check=True,
        )
        os.replace(tmp_mp3, out_mp3)
    finally:
        tmp_wav.unlink(missing_ok=True)
        tmp_mp3.unlink(missing_ok=True)
    print(f"  ✓ 已生成 {out_mp3.name} ({total_sec:.1f}s | {bpm} BPM | {spec['label']})")


TRACKS = [
    {
        "id": "tech_pulse",
        "label": "科技硬核律动 (116 BPM)",
        "best_for": "AI 架构拆解、大模型原理、芯片算力、硬核科普（默认推荐）",
        "seed": 101,
        "bpm": 116,
        "bars": 44,
        "chords": [[57, 60, 64, 67], [53, 57, 60, 64], [48, 52, 55, 60], [55, 59, 62, 67]],
        "bass": [33, 29, 36, 31],
        "kick_steps": [0, 4, 8, 12],
        "snare_steps": [4, 12],
        "bass_steps": [0, 2, 4, 6, 8, 10, 12, 14],
        "arp_pattern": [0, None, 1, 2, None, 3, 2, 1, 0, None, 2, 3, 4, None, 2, 1],
        "hat_style": "16th",
        "use_clap": True,
        "pad_cutoff": 1400,
        "arp_bright": 2800,
        "arp_gain": 0.32,
        "pad_gain": 0.34,
    },
    {
        "id": "suspense_reveal",
        "label": "悬念揭秘推进 (105 BPM)",
        "best_for": "「你敢信吗」「颠覆认知」「内幕揭秘」类强钩子爆款科普",
        "seed": 202,
        "bpm": 105,
        "bars": 40,
        "chords": [[50, 53, 57, 62], [46, 50, 53, 58], [48, 52, 55, 60], [45, 49, 52, 57]],
        "bass": [38, 34, 36, 33],
        "kick_steps": [0, 6, 8, 14],
        "snare_steps": [4, 12],
        "bass_steps": [0, 3, 6, 8, 11, 14],
        "arp_pattern": [0, 2, None, 1, 3, None, 2, 0, 1, None, 3, 2, None, 4, 2, 1],
        "hat_style": "16th",
        "use_clap": False,
        "pad_cutoff": 1100,
        "arp_bright": 2200,
        "arp_gain": 0.28,
        "pad_gain": 0.40,
    },
    {
        "id": "cyber_drive",
        "label": "赛博高速动感 (124 BPM)",
        "best_for": "快节奏方案 PK、AI 新品速递、性能跑分榜单",
        "seed": 303,
        "bpm": 124,
        "bars": 48,
        "chords": [[52, 55, 59, 64], [48, 52, 55, 60], [55, 59, 62, 67], [50, 54, 57, 62]],
        "bass": [40, 36, 31, 38],
        "kick_steps": [0, 4, 8, 12],
        "snare_steps": [4, 12],
        "bass_steps": [0, 2, 3, 6, 8, 10, 11, 14],
        "arp_pattern": [0, 1, 2, 3, 2, 1, 0, 2, 3, 4, 3, 2, 1, 2, 3, 1],
        "hat_style": "16th",
        "use_clap": True,
        "pad_cutoff": 1650,
        "arp_bright": 3400,
        "arp_gain": 0.34,
        "pad_gain": 0.30,
    },
    {
        "id": "future_minimal",
        "label": "极简未来冷静 (98 BPM)",
        "best_for": "深度行业分析、商业逻辑、趋势预判（轻柔不抢人声）",
        "seed": 404,
        "bpm": 98,
        "bars": 36,
        "chords": [[48, 52, 55, 59], [57, 60, 64, 67], [53, 57, 60, 64], [55, 59, 62, 66]],
        "bass": [36, 33, 29, 31],
        "kick_steps": [0, 10],
        "snare_steps": [4, 12],
        "bass_steps": [0, 6, 10],
        "arp_pattern": [0, None, None, 2, None, 1, None, 3, 0, None, 2, None, 3, None, 1, None],
        "hat_style": "8th",
        "use_clap": True,
        "kick_gain": 0.65,
        "snare_gain": 0.42,
        "pad_cutoff": 1050,
        "arp_bright": 1900,
        "arp_gain": 0.25,
        "pad_gain": 0.38,
    },
    {
        "id": "epic_breakthrough",
        "label": "史诗突破燃向 (112 BPM)",
        "best_for": "国产科技突围、历史里程碑、燃向科技逆袭",
        "seed": 505,
        "bpm": 112,
        "bars": 42,
        "chords": [[48, 51, 55, 60], [56, 60, 63, 68], [51, 55, 58, 63], [58, 62, 65, 70]],
        "bass": [36, 32, 39, 34],
        "kick_steps": [0, 4, 8, 12, 14],
        "snare_steps": [4, 12],
        "bass_steps": [0, 2, 4, 8, 10, 12],
        "arp_pattern": [0, None, 2, None, 3, 2, 1, None, 0, 2, 3, None, 4, 3, 2, 1],
        "hat_style": "16th",
        "use_clap": False,
        "kick_punch": 1.2,
        "pad_cutoff": 1750,
        "arp_bright": 3000,
        "arp_gain": 0.33,
        "pad_gain": 0.42,
    },
    {
        "id": "dark_matrix",
        "label": "暗黑矩阵黑客风 (110 BPM)",
        "best_for": "网络安全、底层黑匣子揭秘、算法博弈",
        "seed": 606,
        "bpm": 110,
        "bars": 42,
        "chords": [[50, 53, 57, 60], [51, 55, 58, 63], [48, 52, 55, 60], [45, 49, 52, 57]],
        "bass": [38, 39, 36, 33],
        "kick_steps": [0, 3, 8, 11],
        "snare_steps": [4, 12],
        "bass_steps": [0, 2, 3, 6, 8, 10, 11, 14],
        "arp_pattern": [0, 1, None, 2, 3, None, 1, 2, 0, 3, None, 2, 1, None, 3, 2],
        "hat_style": "16th",
        "use_clap": False,
        "pad_cutoff": 1200,
        "arp_bright": 2600,
        "arp_gain": 0.32,
        "pad_gain": 0.35,
    },
    {
        "id": "quantum_leap",
        "label": "量子跃迁高能电音 (120 BPM)",
        "best_for": "量子计算、物理前沿、颠覆性技术突破",
        "seed": 707,
        "bpm": 120,
        "bars": 46,
        "chords": [[54, 57, 61, 66], [50, 54, 57, 62], [57, 61, 64, 69], [52, 56, 59, 64]],
        "bass": [30, 38, 33, 40],
        "kick_steps": [0, 4, 8, 12],
        "snare_steps": [4, 12],
        "bass_steps": [0, 2, 4, 6, 8, 10, 12, 14],
        "arp_pattern": [0, 2, 1, 3, 4, 3, 2, 1, 0, 2, 3, 4, 3, 2, 1, 2],
        "hat_style": "16th",
        "use_clap": True,
        "pad_cutoff": 1550,
        "arp_bright": 3200,
        "arp_gain": 0.33,
        "pad_gain": 0.33,
    },
    {
        "id": "neural_flow",
        "label": "神经网络深度思考 (102 BPM)",
        "best_for": "深度学习原理、思维模型、长逻辑链条拆解",
        "seed": 808,
        "bpm": 102,
        "bars": 38,
        "chords": [[55, 58, 62, 67], [51, 55, 58, 63], [53, 57, 60, 65], [50, 54, 57, 62]],
        "bass": [31, 39, 29, 38],
        "kick_steps": [0, 6, 10],
        "snare_steps": [4, 12],
        "bass_steps": [0, 4, 6, 10, 12],
        "arp_pattern": [0, None, 1, 2, None, 3, None, 2, 0, None, 2, 3, None, 1, 2, None],
        "hat_style": "8th",
        "use_clap": True,
        "pad_cutoff": 1180,
        "arp_bright": 2100,
        "arp_gain": 0.28,
        "pad_gain": 0.38,
    },
    {
        "id": "silicon_storm",
        "label": "硅谷算力风暴 (128 BPM)",
        "best_for": "科技巨头大战、算力军备竞赛、高燃数据飙升",
        "seed": 909,
        "bpm": 128,
        "bars": 48,
        "chords": [[52, 55, 59, 64], [55, 59, 62, 67], [57, 60, 64, 69], [50, 54, 57, 62]],
        "bass": [40, 31, 33, 38],
        "kick_steps": [0, 4, 8, 12, 15],
        "snare_steps": [4, 12],
        "bass_steps": [0, 1, 2, 4, 6, 8, 9, 10, 12, 14],
        "arp_pattern": [0, 1, 2, 3, 4, 3, 2, 3, 0, 2, 1, 3, 4, 2, 3, 1],
        "hat_style": "16th",
        "use_clap": True,
        "kick_punch": 1.2,
        "pad_cutoff": 1700,
        "arp_bright": 3500,
        "arp_gain": 0.35,
        "pad_gain": 0.31,
    },
    {
        "id": "mystery_code",
        "label": "神秘代码悬疑解码 (95 BPM)",
        "best_for": "99%的人不知道的真相、冷门技术辟谣、悬疑开篇",
        "seed": 1010,
        "bpm": 95,
        "bars": 36,
        "chords": [[48, 51, 55, 59], [44, 48, 51, 56], [46, 50, 53, 58], [43, 47, 50, 55]],
        "bass": [36, 32, 34, 31],
        "kick_steps": [0, 7, 10],
        "snare_steps": [4, 12],
        "bass_steps": [0, 7, 10, 14],
        "arp_pattern": [0, None, 2, None, 1, None, 3, None, 0, None, 3, None, 2, None, 1, None],
        "hat_style": "8th",
        "use_clap": False,
        "pad_cutoff": 980,
        "arp_bright": 1850,
        "arp_gain": 0.27,
        "pad_gain": 0.42,
    },
    {
        "id": "neon_horizon",
        "label": "霓虹地平线复古未来 (114 BPM)",
        "best_for": "技术发展史、时间轴演进、未来趋势展望",
        "seed": 1111,
        "bpm": 114,
        "bars": 44,
        "chords": [[57, 60, 64, 69], [52, 55, 59, 64], [53, 57, 60, 65], [55, 59, 62, 67]],
        "bass": [33, 40, 29, 31],
        "kick_steps": [0, 4, 8, 12],
        "snare_steps": [4, 12],
        "bass_steps": [0, 2, 4, 6, 8, 10, 12, 14],
        "arp_pattern": [0, 1, 2, None, 3, 2, 1, None, 0, 2, 3, None, 4, 3, 2, None],
        "hat_style": "16th",
        "use_clap": False,
        "pad_cutoff": 1500,
        "arp_bright": 2750,
        "arp_gain": 0.31,
        "pad_gain": 0.37,
    },
    {
        "id": "victory_march",
        "label": "破局逆袭高燃进行曲 (118 BPM)",
        "best_for": "国产AI破局、开源逆袭、打破垄断高燃叙事",
        "seed": 1212,
        "bpm": 118,
        "bars": 44,
        "chords": [[48, 51, 55, 60], [51, 55, 58, 63], [53, 56, 60, 65], [55, 59, 62, 67]],
        "bass": [36, 39, 29, 31],
        "kick_steps": [0, 4, 8, 10, 12],
        "snare_steps": [4, 12],
        "bass_steps": [0, 2, 4, 6, 8, 10, 12, 14],
        "arp_pattern": [0, 2, 3, 2, 1, 3, 4, 3, 0, 2, 3, 4, 3, 2, 1, 3],
        "hat_style": "16th",
        "use_clap": True,
        "kick_punch": 1.25,
        "pad_cutoff": 1800,
        "arp_bright": 3100,
        "arp_gain": 0.34,
        "pad_gain": 0.40,
    },
    {
        "id": "cosmic_voyage",
        "label": "深空星际探索 (92 BPM)",
        "best_for": "宇宙天文、航天航空、物理终极问题、宏大世界观科普",
        "seed": 1313,
        "bpm": 92,
        "bars": 34,
        "chords": [[50, 57, 62, 65], [46, 53, 58, 62], [48, 55, 60, 64], [45, 52, 57, 61]],
        "bass": [38, 34, 36, 33],
        "kick_steps": [0, 8],
        "snare_steps": [4, 12],
        "bass_steps": [0, 6, 8, 14],
        "arp_pattern": [0, None, 2, 3, None, 1, None, 2, 0, None, 3, 2, None, 1, None, 3],
        "hat_style": "8th",
        "use_clap": False,
        "pad_cutoff": 1150,
        "arp_bright": 2100,
        "arp_gain": 0.26,
        "pad_gain": 0.44,
    },
    {
        "id": "bio_genesis",
        "label": "生命基因脉冲 (106 BPM)",
        "best_for": "脑机接口、生物科技、AI制药、人体与大脑奥秘",
        "seed": 1414,
        "bpm": 106,
        "bars": 40,
        "chords": [[52, 55, 59, 62], [48, 52, 55, 59], [50, 54, 57, 62], [47, 50, 54, 59]],
        "bass": [40, 36, 38, 35],
        "kick_steps": [0, 3, 8, 10],
        "snare_steps": [4, 12],
        "bass_steps": [0, 3, 6, 8, 10, 14],
        "arp_pattern": [0, 1, 2, None, 1, 2, 3, None, 0, 2, 1, None, 3, 2, 1, None],
        "hat_style": "16th",
        "use_clap": True,
        "pad_cutoff": 1320,
        "arp_bright": 2450,
        "arp_gain": 0.30,
        "pad_gain": 0.36,
    },
    {
        "id": "robot_awakening",
        "label": "具身智能觉醒 (115 BPM)",
        "best_for": "人形机器人、自动驾驶、智能硬件、工业黑科技",
        "seed": 1515,
        "bpm": 115,
        "bars": 44,
        "chords": [[53, 56, 60, 65], [49, 53, 56, 61], [51, 55, 58, 63], [48, 52, 55, 60]],
        "bass": [29, 37, 39, 36],
        "kick_steps": [0, 4, 8, 12],
        "snare_steps": [4, 12],
        "bass_steps": [0, 2, 4, 6, 8, 10, 12, 15],
        "arp_pattern": [0, None, 1, 3, 2, None, 3, 1, 0, None, 2, 3, 4, None, 3, 1],
        "hat_style": "16th",
        "use_clap": False,
        "kick_punch": 1.15,
        "pad_cutoff": 1480,
        "arp_bright": 2900,
        "arp_gain": 0.32,
        "pad_gain": 0.34,
    },
    {
        "id": "capital_game",
        "label": "商业资本博弈 (108 BPM)",
        "best_for": "科技商业内幕、大厂财报拆解、投融资与行业洗牌",
        "seed": 1616,
        "bpm": 108,
        "bars": 40,
        "chords": [[55, 58, 62, 65], [51, 55, 58, 62], [48, 51, 55, 60], [50, 54, 57, 62]],
        "bass": [31, 39, 36, 38],
        "kick_steps": [0, 6, 8, 12],
        "snare_steps": [4, 12],
        "bass_steps": [0, 4, 6, 8, 12, 14],
        "arp_pattern": [0, None, 2, None, 3, 2, None, 1, 0, None, 3, None, 2, 1, None, 2],
        "hat_style": "16th",
        "use_clap": True,
        "pad_cutoff": 1260,
        "arp_bright": 2350,
        "arp_gain": 0.29,
        "pad_gain": 0.37,
    },
    {
        "id": "daily_hack",
        "label": "极客效率神器 (122 BPM)",
        "best_for": "AI工具实测、效率神器推荐、程序员技巧、保姆级教程",
        "seed": 1717,
        "bpm": 122,
        "bars": 46,
        "chords": [[60, 64, 67, 71], [57, 60, 64, 69], [53, 57, 60, 65], [55, 59, 62, 67]],
        "bass": [36, 33, 29, 31],
        "kick_steps": [0, 4, 8, 12],
        "snare_steps": [4, 12],
        "bass_steps": [0, 2, 4, 6, 8, 10, 12, 14],
        "arp_pattern": [0, 1, 2, 3, 2, 1, 2, 3, 0, 2, 3, 4, 3, 2, 1, 2],
        "hat_style": "16th",
        "use_clap": True,
        "pad_cutoff": 1620,
        "arp_bright": 3300,
        "arp_gain": 0.33,
        "pad_gain": 0.32,
    },
    {
        "id": "math_beauty",
        "label": "数学逻辑之美 (100 BPM)",
        "best_for": "算法推导、数学悖论、逻辑思维、图灵机与信息论",
        "seed": 1818,
        "bpm": 100,
        "bars": 38,
        "chords": [[57, 60, 64, 69], [53, 57, 60, 64], [50, 53, 57, 62], [52, 56, 59, 64]],
        "bass": [33, 29, 38, 40],
        "kick_steps": [0, 8],
        "snare_steps": [4, 12],
        "bass_steps": [0, 4, 8, 12],
        "arp_pattern": [0, 1, 2, 3, 1, 2, 3, 4, 0, 2, 1, 3, 2, 3, 1, 2],
        "hat_style": "8th",
        "use_clap": False,
        "pad_cutoff": 1120,
        "arp_bright": 2250,
        "arp_gain": 0.30,
        "pad_gain": 0.36,
    },
    {
        "id": "red_alert",
        "label": "危机预警追踪 (126 BPM)",
        "best_for": "AI安全伦理、深度伪造防骗、技术泡沫警示、算力焦虑",
        "seed": 1919,
        "bpm": 126,
        "bars": 48,
        "chords": [[50, 53, 57, 61], [51, 55, 58, 63], [49, 52, 56, 61], [50, 53, 57, 62]],
        "bass": [38, 39, 37, 38],
        "kick_steps": [0, 3, 6, 8, 11, 14],
        "snare_steps": [4, 12],
        "bass_steps": [0, 2, 3, 6, 8, 10, 11, 14],
        "arp_pattern": [0, 1, 0, 2, 3, 1, 2, 3, 0, 1, 3, 2, 4, 3, 1, 2],
        "hat_style": "16th",
        "use_clap": False,
        "kick_punch": 1.2,
        "pad_cutoff": 1450,
        "arp_bright": 3100,
        "arp_gain": 0.34,
        "pad_gain": 0.34,
    },
    {
        "id": "chip_foundry",
        "label": "纳米芯片智造 (119 BPM)",
        "best_for": "光刻机、半导体制造、硬件底层架构、显卡与存储",
        "seed": 2020,
        "bpm": 119,
        "bars": 44,
        "chords": [[54, 57, 61, 64], [52, 56, 59, 64], [50, 54, 57, 61], [49, 53, 56, 61]],
        "bass": [30, 40, 38, 37],
        "kick_steps": [0, 4, 8, 12],
        "snare_steps": [4, 12],
        "bass_steps": [0, 2, 4, 6, 8, 10, 12, 14],
        "arp_pattern": [0, None, 2, 1, 3, None, 2, 3, 0, None, 3, 1, 4, None, 2, 1],
        "hat_style": "16th",
        "use_clap": True,
        "pad_cutoff": 1520,
        "arp_bright": 2950,
        "arp_gain": 0.32,
        "pad_gain": 0.34,
    },
    {
        "id": "clean_energy",
        "label": "绿色能源未来 (110 BPM)",
        "best_for": "可控核聚变、固态电池、新能源科技、材料科学突破",
        "seed": 2121,
        "bpm": 110,
        "bars": 42,
        "chords": [[59, 62, 66, 69], [55, 59, 62, 67], [57, 61, 64, 69], [54, 57, 61, 66]],
        "bass": [35, 31, 33, 30],
        "kick_steps": [0, 4, 8, 12],
        "snare_steps": [4, 12],
        "bass_steps": [0, 3, 4, 8, 11, 12],
        "arp_pattern": [0, 2, None, 3, 1, 2, None, 3, 0, 3, None, 2, 4, 3, None, 1],
        "hat_style": "16th",
        "use_clap": True,
        "pad_cutoff": 1450,
        "arp_bright": 2700,
        "arp_gain": 0.31,
        "pad_gain": 0.37,
    },
    {
        "id": "agent_swarm",
        "label": "智能体协同流 (117 BPM)",
        "best_for": "AI Agent 多智能体、自动化工作流、软件工程革命",
        "seed": 2222,
        "bpm": 117,
        "bars": 44,
        "chords": [[56, 59, 63, 66], [52, 56, 59, 64], [54, 58, 61, 66], [51, 54, 58, 63]],
        "bass": [32, 40, 30, 39],
        "kick_steps": [0, 4, 8, 12],
        "snare_steps": [4, 12],
        "bass_steps": [0, 2, 4, 6, 8, 10, 12, 14],
        "arp_pattern": [0, 1, 3, 2, 0, 2, 3, 1, 0, 1, 4, 3, 2, 3, 1, 2],
        "hat_style": "16th",
        "use_clap": True,
        "pad_cutoff": 1500,
        "arp_bright": 2850,
        "arp_gain": 0.32,
        "pad_gain": 0.35,
    },
    {
        "id": "deep_ocean",
        "label": "深海寂静算力 (90 BPM)",
        "best_for": "冷知识盘点、睡前深度科普、哲学与AGI终极思考",
        "seed": 2323,
        "bpm": 90,
        "bars": 34,
        "chords": [[46, 50, 53, 57], [51, 55, 58, 62], [48, 51, 55, 60], [50, 53, 57, 60]],
        "bass": [34, 39, 36, 38],
        "kick_steps": [0, 10],
        "snare_steps": [4, 12],
        "bass_steps": [0, 6, 10],
        "arp_pattern": [0, None, None, 1, None, 2, None, 3, 0, None, 2, None, 1, None, 3, None],
        "hat_style": "8th",
        "use_clap": False,
        "kick_gain": 0.60,
        "snare_gain": 0.38,
        "pad_cutoff": 920,
        "arp_bright": 1700,
        "arp_gain": 0.24,
        "pad_gain": 0.43,
    },
    {
        "id": "hyper_growth",
        "label": "指数级爆发增长 (130 BPM)",
        "best_for": "行业爆发盘点、年度科技榜单、高节奏快闪科普",
        "seed": 2424,
        "bpm": 130,
        "bars": 48,
        "chords": [[57, 60, 64, 67], [55, 59, 62, 67], [53, 57, 60, 65], [52, 55, 59, 64]],
        "bass": [33, 31, 29, 40],
        "kick_steps": [0, 4, 8, 12, 14],
        "snare_steps": [4, 12],
        "bass_steps": [0, 1, 2, 4, 6, 8, 9, 10, 12, 14],
        "arp_pattern": [0, 1, 2, 3, 4, 3, 2, 1, 0, 2, 3, 4, 3, 4, 2, 1],
        "hat_style": "16th",
        "use_clap": True,
        "kick_punch": 1.22,
        "pad_cutoff": 1780,
        "arp_bright": 3600,
        "arp_gain": 0.35,
        "pad_gain": 0.32,
    },
    {
        "id": "dark_choir_808",
        "label": "暗黑圣咏重低音 808 (92 BPM)",
        "best_for": "暗黑认知短片、人性博弈、无口播纯视觉压迫感爆款（对标《如何拿下任何人》）",
        "seed": 2525,
        "bpm": 92,
        "bars": 16,
        "chords": [[50, 53, 57, 62], [46, 50, 53, 58], [43, 46, 50, 55], [45, 49, 52, 57]],
        "bass": [26, 34, 31, 33],
        "kick_steps": [0, 3, 8, 10],
        "snare_steps": [4, 12],
        "bass_steps": [0, 3, 8, 10, 14],
        "arp_pattern": [0, None, None, 2, None, None, 3, None, 0, None, None, 1, None, 2, None, None],
        "hat_style": "trap",
        "use_clap": False,
        "use_rim": True,
        "sub_808": True,
        "sub_drive": 2.15,
        "choir_pad": True,
        "choir_f1": 450.0,
        "choir_f2": 1150.0,
        "drums_from_bar": 1,
        "kick_punch": 1.25,
        "kick_gain": 0.85,
        "snare_gain": 0.95,
        "hat_gain": 0.92,
        "bass_gain": 0.68,
        "arp_bright": 1950,
        "arp_gain": 0.20,
        "pad_gain": 1.15,
    },
    {
        "id": "tension_drop_15s",
        "label": "15秒蓄力白闪反转重低音 (94 BPM)",
        "best_for": "暗黑认知反转剧（0–14.5s 窒息蓄力 → 0.45s 急停白闪 → 15.0s 炸裂 Drop）",
        "seed": 2626,
        "bpm": 94,
        "bars": 17,
        "chords": [[48, 51, 55, 60], [44, 48, 51, 56], [41, 44, 48, 53], [43, 47, 50, 55]],
        "bass": [24, 32, 29, 31],
        "kick_steps": [0, 4, 8, 10, 14],
        "snare_steps": [4, 12],
        "bass_steps": [0, 3, 6, 8, 10, 14],
        "arp_pattern": [0, None, 2, None, 1, None, 3, None, 0, None, 2, None, 3, None, 1, None],
        "lead_pattern": [0, None, 2, 3, None, 2, 1, None, 0, None, 3, 2, None, 4, 3, 2],
        "hat_style": "trap",
        "use_clap": True,
        "sub_808": True,
        "sub_drive": 2.25,
        "drums_from_bar": 2,
        "drop_at_sec": 15.0,
        "drop_silence_sec": 0.45,
        "buildup_gain": 0.42,
        "drop_gain": 1.18,
        "kick_punch": 1.30,
        "kick_gain": 0.90,
        "snare_gain": 0.68,
        "hat_gain": 0.56,
        "bass_gain": 0.85,
        "lead_cutoff": 3000.0,
        "lead_gain": 0.42,
        "pad_cutoff": 1250,
        "arp_bright": 2200,
        "arp_gain": 0.24,
        "pad_gain": 0.42,
    },
    {
        "id": "epic_curve_soar",
        "label": "史诗曲线情绪攀升 (88 BPM)",
        "best_for": "自我认知曲线、成长顿悟、治愈反转长弧线短片（0–12s 钢琴引入 → 14–48s 弦乐爆发）",
        "seed": 2727,
        "bpm": 88,
        "bars": 19,
        "chords": [[57, 60, 64, 69], [53, 57, 60, 65], [48, 52, 55, 60], [55, 59, 62, 67]],
        "bass": [33, 29, 36, 31],
        "kick_steps": [0, 6, 8, 14],
        "snare_steps": [4, 12],
        "bass_steps": [0, 4, 8, 12],
        "arp_pattern": [0, 1, 2, 3, 2, 1, 0, 2, 1, 2, 3, 4, 3, 2, 1, 2],
        "hat_style": "8th",
        "use_clap": False,
        "piano_until_bar": 5,
        "strings_from_bar": 5,
        "drums_from_bar": 5,
        "soar_intro_gain": 0.48,
        "soar_chorus_gain": 1.15,
        "kick_punch": 1.15,
        "kick_gain": 0.88,
        "snare_gain": 0.58,
        "hat_gain": 0.42,
        "bass_cutoff": 480,
        "bass_gain": 0.66,
        "pad_cutoff": 2650,
        "arp_bright": 2400,
        "arp_gain": 0.30,
        "pad_gain": 0.78,
    },
]


TRACK_MAP = {spec["id"]: spec for spec in TRACKS}


def ensure_track(track_id: str, force: bool = False) -> Path | None:
    """按需懒生成单首 BGM，避免因缺其他曲目而全量重渲染全部 24 首。"""
    spec = TRACK_MAP.get(track_id)
    if spec is None:
        return None
    BGM_DIR.mkdir(parents=True, exist_ok=True)
    out_mp3 = BGM_DIR / f"{spec['id']}.mp3"
    if force or not out_mp3.exists() or out_mp3.stat().st_size == 0:
        render_track(spec, out_mp3)
    return out_mp3


def build_library(force: bool = False) -> None:
    BGM_DIR.mkdir(parents=True, exist_ok=True)
    catalog = []
    print(f"🎵 正在构建「AI风向标」可复用免版权 BGM 音乐库 -> {BGM_DIR}\n")
    for spec in TRACKS:
        out_mp3 = BGM_DIR / f"{spec['id']}.mp3"
        if out_mp3.exists() and out_mp3.stat().st_size > 0 and not force:
            print(f"  ⚡ 已存在，跳过生成: {out_mp3.name} ({spec['label']})")
        else:
            render_track(spec, out_mp3)
        catalog.append(
            {
                "id": spec["id"],
                "file": f"bgm/{spec['id']}.mp3",
                "label": spec["label"],
                "bpm": spec["bpm"],
                "best_for": spec["best_for"],
            }
        )
    catalog_path = BGM_DIR / "catalog.json"
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n✅ 音乐库构建完成！共 {len(catalog)} 首曲目，目录索引已保存至: {catalog_path}")


if __name__ == "__main__":
    build_library()
