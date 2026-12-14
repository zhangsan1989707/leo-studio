#!/opt/homebrew/bin/python3.13
"""
Original 68 BPM G-major / C-major healing felt-piano + warm chamber-strings BGM synthesizer
for episode `life-4000-weeks` (55.0s, -14 LUFS), replicating the tempo, warm tonal palette,
and 3-act dynamic arc (0-24s warm flow -> 24-39s intimate quiet drop -> 39-51s golden bloom -> 51-55s decay)
without copying the original copyrighted audio.
"""

from __future__ import annotations

import math
import subprocess
import wave
from pathlib import Path
from typing import List, Tuple

import numpy as np

ROOT = Path("/Users/USER/project/kepu-video")
EP_DIR = ROOT / "episodes" / "life-4000-weeks"
OUT_WAV = EP_DIR / "bgm_healing_piano.wav"
OUT_MP3 = EP_DIR / "bgm_healing_piano.mp3"

SR = 44100
DURATION = 55.0
N_SAMPLES = int(SR * DURATION)
BPM = 68.0
BEAT = 60.0 / BPM  # ~0.88235s per quarter note


def midi_to_freq(midi: int) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def synth_felt_piano_note(
    midi: int,
    dur: float,
    vel: float,
    pan: float = 0.0,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Physical-inspired warm felt-piano note:
    - 7 inharmonic partials with fast high-partial decay (felt hammer warmth)
    - Unison string pair slight detune (+/- 0.55 cents)
    - Soft felt hammer transient
    """
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    f0 = midi_to_freq(midi)
    # Stiffness coefficient B increases slightly in upper register
    B = 0.00018 if midi < 60 else 0.00032

    sig = np.zeros(n, dtype=np.float32)
    # Felt piano harmonic weights (warm fundamental + 2nd/3rd, gentle upper harmonics)
    partial_amps = [1.0, 0.42, 0.20, 0.10, 0.055, 0.028, 0.014]
    base_decay = 2.9 if midi < 55 else (2.3 if midi < 72 else 1.7)

    for k, amp in enumerate(partial_amps, start=1):
        fk = f0 * k * math.sqrt(1.0 + B * k * k)
        if fk > 7200.0:
            break
        # Higher partials decay significantly faster (felt damper character)
        tau = base_decay / (k ** 1.28)
        env = np.exp(-t / tau)
        # Dual unison strings for organic richness
        phase1 = 2.0 * math.pi * fk * t
        phase2 = 2.0 * math.pi * (fk * 1.00032) * t + 0.4 * k
        sig += amp * env * (0.58 * np.sin(phase1) + 0.42 * np.sin(phase2))

    # Smooth attack (7ms soft felt impact) + gentle release at end of buffer
    atk_n = max(1, int(SR * 0.009))
    atk = np.linspace(0.0, 1.0, atk_n, dtype=np.float32) ** 0.7
    sig[:atk_n] *= atk
    rel_n = min(n, int(SR * 0.12))
    sig[-rel_n:] *= np.linspace(1.0, 0.0, rel_n, dtype=np.float32)

    # Subtle felt hammer thump (low-passed noise burst 18ms)
    thump_n = min(n, int(SR * 0.018))
    rng = np.random.default_rng(midi * 1009 + int(vel * 100))
    noise = rng.standard_normal(thump_n).astype(np.float32)
    # Simple moving-average lowpass for warm woody thump
    kernel = np.ones(18, dtype=np.float32) / 18.0
    thump = np.convolve(noise, kernel, mode="same") * np.exp(-np.linspace(0, 5, thump_n, dtype=np.float32))
    sig[:thump_n] += 0.045 * vel * thump

    sig *= vel * 0.24
    # Equal-power stereo pan (low notes slightly left, high notes slightly right)
    angle = (pan + 1.0) * math.pi * 0.25
    return sig * math.cos(angle), sig * math.sin(angle)


def synth_warm_pad_chord(
    midis: List[int],
    dur: float,
    gain: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """Warm chamber-strings / cello pad with slow vibrato and stereo spread."""
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)

    # Slow swell envelope
    fade_in = min(n // 2, int(SR * 0.95))
    fade_out = min(n // 2, int(SR * 1.15))
    env = np.ones(n, dtype=np.float32)
    env[:fade_in] = 0.5 - 0.5 * np.cos(np.linspace(0, math.pi, fade_in, dtype=np.float32))
    env[-fade_out:] = 0.5 + 0.5 * np.cos(np.linspace(0, math.pi, fade_out, dtype=np.float32))

    vib = 0.0022 * np.sin(2.0 * math.pi * 4.8 * t)

    for idx, m in enumerate(midis):
        f0 = midi_to_freq(m)
        pan = -0.35 + 0.7 * (idx / max(1, len(midis) - 1))
        voice = np.zeros(n, dtype=np.float32)
        # Warm string harmonic stack (soft roll-off above 3rd harmonic)
        for k, w in [(1, 1.0), (2, 0.45), (3, 0.22), (4, 0.10), (5, 0.04)]:
            for det in (-0.0014, 0.0, 0.0014):
                freq = f0 * k * (1.0 + det)
                phase = 2.0 * math.pi * freq * (t + vib / (2.0 * math.pi * 4.8)) + idx * 0.7
                voice += (w / 3.0) * np.sin(phase)
        angle = (pan + 1.0) * math.pi * 0.25
        left += voice * math.cos(angle)
        right += voice * math.sin(angle)

    scale = gain * 0.11 / max(1, math.sqrt(len(midis)))
    return left * env * scale, right * env * scale


def add_stereo(
    buf_l: np.ndarray,
    buf_r: np.ndarray,
    start_sec: float,
    note_l: np.ndarray,
    note_r: np.ndarray,
) -> None:
    i0 = int(start_sec * SR)
    if i0 >= len(buf_l):
        return
    if i0 < 0:
        note_l = note_l[-i0:]
        note_r = note_r[-i0:]
        i0 = 0
    i1 = min(len(buf_l), i0 + len(note_l))
    length = i1 - i0
    if length > 0:
        buf_l[i0:i1] += note_l[:length]
        buf_r[i0:i1] += note_r[:length]


def apply_concert_reverb(left: np.ndarray, right: np.ndarray, wet: float = 0.34) -> Tuple[np.ndarray, np.ndarray]:
    """Lush stereo concert-hall reverb via multi-tap early reflections + damped feedback tails."""
    n = len(left)
    wet_l = np.zeros(n, dtype=np.float32)
    wet_r = np.zeros(n, dtype=np.float32)

    # Early reflections (distinct stereo delays in seconds, amplitudes)
    taps_l = [(0.023, 0.32), (0.047, 0.26), (0.079, 0.22), (0.127, 0.18), (0.193, 0.14), (0.281, 0.11), (0.419, 0.08)]
    taps_r = [(0.029, 0.32), (0.053, 0.26), (0.089, 0.22), (0.139, 0.18), (0.211, 0.14), (0.307, 0.11), (0.443, 0.08)]

    for d_s, g in taps_l:
        d = int(d_s * SR)
        if d < n:
            wet_l[d:] += left[:-d] * g + right[:-d] * (g * 0.35)
    for d_s, g in taps_r:
        d = int(d_s * SR)
        if d < n:
            wet_r[d:] += right[:-d] * g + left[:-d] * (g * 0.35)

    # Late diffuse tail (exponentially decaying multi-delay taps up to 2.2s)
    for step in range(1, 14):
        dl = int((0.16 * step + 0.017 * (step % 3)) * SR)
        dr = int((0.16 * step + 0.029 * ((step + 1) % 3)) * SR)
        decay = 0.24 * (0.76 ** step)
        if dl < n:
            wet_l[dl:] += (left[:-dl] * 0.65 + right[:-dl] * 0.35) * decay
        if dr < n:
            wet_r[dr:] += (right[:-dr] * 0.65 + left[:-dr] * 0.35) * decay

    # Warm low-pass damping on reverb tail (removes any metallic sheen)
    k_lp = np.hanning(19).astype(np.float32)
    k_lp /= k_lp.sum()
    wet_l = np.convolve(wet_l, k_lp, mode="same")
    wet_r = np.convolve(wet_r, k_lp, mode="same")

    out_l = left * (1.0 - wet * 0.35) + wet_l * wet
    out_r = right * (1.0 - wet * 0.35) + wet_r * wet
    return out_l, out_r


def compose_bgm() -> Tuple[np.ndarray, np.ndarray]:
    """
    Compose 55.0s healing felt-piano + warm strings piece in G major (68 BPM, 16 bars ~ 56.5s).
    Progression (4-bar cycles):
      Bar 0: Em9   (E2, B2, F#3, G3, B3)
      Bar 1: Cmaj9 (C2, G2, D3, E3, G3)
      Bar 2: Gmaj9 (G2, D3, A3, B3, D4)
      Bar 3: Dadd9 (D2, A2, E3, F#3, A3)

    Dynamic 3-act arc matching reference video:
      - Act 1 (Bars 0-6, 0-24.7s): Warm flowing arpeggios + tender melody + gentle pad
      - Act 2 (Bars 7-10, 24.7-38.8s): Intimate quiet drop (sparse fragile high notes, soft whisper pad)
      - Act 3 (Bars 11-14, 38.8-52.9s): Emotional golden bloom (full rich chords + soaring octave melody + lush strings)
      - Outro (52.9-55.0s): Warm Gmaj9 final chord decaying naturally into silence
    """
    buf_l = np.zeros(N_SAMPLES, dtype=np.float32)
    buf_r = np.zeros(N_SAMPLES, dtype=np.float32)

    chords = [
        # (bass, arp_notes[4], pad_notes, melody_act1, melody_act2, melody_act3)
        # Em9
        (40, [47, 54, 55, 59], [40, 47, 55, 59, 66],
         [(0.0, 71, 2.2), (2.0, 69, 1.2), (3.0, 67, 1.5)],
         [(0.0, 71, 2.8), (2.5, 67, 1.8)],
         [(0.0, 79, 2.0), (1.5, 78, 1.2), (2.5, 76, 1.8), (3.5, 74, 1.2)]),
        # Cmaj9
        (36, [43, 50, 52, 55], [36, 43, 52, 55, 62],
         [(0.0, 64, 2.2), (2.0, 67, 1.2), (3.0, 69, 1.5)],
         [(0.0, 64, 3.0), (3.0, 67, 1.6)],
         [(0.0, 76, 2.0), (2.0, 74, 1.2), (3.0, 72, 1.6)]),
        # Gmaj9
        (43, [50, 57, 59, 62], [43, 50, 59, 62, 69],
         [(0.0, 71, 1.8), (1.5, 74, 1.6), (3.0, 71, 1.6)],
         [(0.0, 74, 2.8), (2.5, 71, 1.8)],
         [(0.0, 79, 1.8), (1.5, 83, 1.8), (3.0, 81, 1.6)]),
        # Dadd9
        (38, [45, 52, 54, 57], [38, 45, 54, 57, 64],
         [(0.0, 69, 2.4), (2.5, 66, 1.8)],
         [(0.0, 69, 3.2)],
         [(0.0, 78, 2.0), (2.0, 76, 1.2), (3.0, 74, 1.8)]),
    ]

    rng = np.random.default_rng(4000)

    for bar in range(15):
        bar_t = bar * 4.0 * BEAT
        if bar_t >= DURATION - 1.2:
            break
        bass, arp, pad_notes, mel1, mel2, mel3 = chords[bar % 4]

        # Determine section dynamics
        if bar < 7:
            # Act 1 (0 - 24.7s): warm steady flow
            dyn = 0.86 if bar == 0 else 0.94
            pad_gain = 0.55 if bar >= 1 else 0.30
            mel = mel1
            sparse = False
        elif bar < 11:
            # Act 2 (24.7 - 38.8s): intimate quiet valley ("今天成了过渡")
            dyn = 0.54
            pad_gain = 0.24
            mel = mel2
            sparse = True
        else:
            # Act 3 (38.8 - 52.9s): golden emotional swell ("每一格，都是正片")
            dyn = 1.12 if bar < 14 else 0.92
            pad_gain = 1.05 if bar < 14 else 0.72
            mel = mel3
            sparse = False

        # 1. Warm strings pad per bar
        pl, pr = synth_warm_pad_chord(pad_notes, 4.35 * BEAT, pad_gain)
        add_stereo(buf_l, buf_r, bar_t, pl, pr)

        # 2. Deep warm bass octave on beat 1 (plus gentle beat 3 in Act 3)
        for b_off, b_vel in ([(0.0, 0.92 * dyn), (2.0, 0.65 * dyn)] if (bar >= 11 and bar < 14) else [(0.0, 0.85 * dyn)]):
            jitter = float(rng.uniform(-0.008, 0.008))
            nl, nr = synth_felt_piano_note(bass, 3.6 * BEAT, b_vel, pan=-0.28)
            add_stereo(buf_l, buf_r, bar_t + b_off * BEAT + jitter, nl, nr)
            if not sparse:
                nl2, nr2 = synth_felt_piano_note(bass + 12, 3.2 * BEAT, b_vel * 0.72, pan=-0.18)
                add_stereo(buf_l, buf_r, bar_t + b_off * BEAT + 0.025 + jitter, nl2, nr2)

        # 3. Flowing 8th-note piano arpeggio (gentle sparse in Act 2)
        arp_pattern = [0, 1, 2, 3, 2, 1, 3, 2]
        for step, a_idx in enumerate(arp_pattern):
            if sparse and step in (1, 3, 5, 7):
                continue
            note_m = arp[a_idx]
            if bar >= 11 and step in (2, 6):
                note_m += 12  # shimmer octave lift in Act 3
            t_note = bar_t + step * 0.5 * BEAT + float(rng.uniform(-0.010, 0.010))
            vel = (0.56 + 0.10 * math.sin(step * 0.8)) * dyn
            pan = -0.15 + 0.09 * a_idx
            nl, nr = synth_felt_piano_note(note_m, 2.3 * BEAT, vel, pan=pan)
            add_stereo(buf_l, buf_r, t_note, nl, nr)

        # 4. Expressive singing right-hand melody
        for m_beat, m_midi, m_dur in mel:
            t_m = bar_t + m_beat * BEAT + float(rng.uniform(-0.010, 0.012))
            vel = 0.88 * dyn
            pan = 0.16 + 0.015 * (m_midi - 68)
            nl, nr = synth_felt_piano_note(m_midi, m_dur * BEAT * 1.15, vel, pan=max(-0.4, min(0.45, pan)))
            add_stereo(buf_l, buf_r, t_m, nl, nr)
            # In Act 3 golden bloom, add warm harmony 6th/octave beneath melody
            if bar >= 11 and bar < 14:
                nl_h, nr_h = synth_felt_piano_note(m_midi - 12, m_dur * BEAT, vel * 0.55, pan=0.05)
                add_stereo(buf_l, buf_r, t_m + 0.018, nl_h, nr_h)

    # Final warm resolving Gmaj9 chord at 51.8s (rings gently to 55.0s)
    for idx, m in enumerate([43, 50, 59, 62, 66, 71]):
        nl, nr = synth_felt_piano_note(m, 3.6, 0.62 - 0.04 * idx, pan=-0.2 + 0.1 * idx)
        add_stereo(buf_l, buf_r, 51.4 + idx * 0.055, nl, nr)

    # Concert-hall stereo reverb
    buf_l, buf_r = apply_concert_reverb(buf_l, buf_r, wet=0.36)

    # Gentle fade-in (1.0s) & clean fade-out (2.8s)
    fi = int(SR * 1.0)
    fo = int(SR * 2.8)
    buf_l[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    buf_r[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    buf_l[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32) ** 1.4
    buf_r[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32) ** 1.4

    # Soft limiter & normalize peak to -1.5 dBFS
    peak = max(float(np.max(np.abs(buf_l))), float(np.max(np.abs(buf_r))), 1e-6)
    target = 0.84
    buf_l = np.tanh((buf_l / peak) * 1.12) * target
    buf_r = np.tanh((buf_r / peak) * 1.12) * target
    return buf_l, buf_r


def main() -> None:
    left, right = compose_bgm()
    interleaved = np.empty(N_SAMPLES * 2, dtype=np.int16)
    interleaved[0::2] = np.clip(left * 32767.0, -32768, 32767).astype(np.int16)
    interleaved[1::2] = np.clip(right * 32767.0, -32768, 32767).astype(np.int16)

    with wave.open(str(OUT_WAV), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(interleaved.tobytes())

    # Convert to -14 LUFS mastered MP3 via FFmpeg
    subprocess.run(
        [
            "/opt/homebrew/bin/ffmpeg",
            "-y",
            "-i", str(OUT_WAV),
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
            "-c:a", "libmp3lame",
            "-b:a", "192k",
            str(OUT_MP3),
        ],
        check=True,
        stderr=subprocess.DEVNULL,
    )
    print(f"[bgm] generated {OUT_MP3} ({OUT_MP3.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
