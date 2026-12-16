"""Real audio-driven BGM Beat-Grid analysis and frame-accurate beat-snapped scene timing engine."""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import stft

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
PUBLIC_DIR = ROOT_DIR / "public"
SCRIPTS_DIR = Path(__file__).resolve().parent.parent
BEAT_CACHE_DIR = ROOT_DIR / ".cache" / "beat_analysis"
ANALYZER_VERSION = "v2"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    import bgm_library
except Exception:
    bgm_library = None  # type: ignore[assignment]

from .douyin_bgm import is_douyin_bgm_spec, lookup_douyin_track_by_rel, resolve_douyin_bgm


def _ffmpeg_bin() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for cand in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        if Path(cand).is_file():
            return cand
    return "ffmpeg"


def _resolve_audio_abs(bgm_rel: str | None) -> Path | None:
    if not bgm_rel:
        return None
    raw = str(bgm_rel).strip()
    p = Path(raw)
    if p.is_file():
        return p
    cand = PUBLIC_DIR / raw.lstrip("/")
    if cand.is_file():
        return cand
    if not raw.startswith(("bgm/", "douyin_bgm/")):
        for ext in ("", ".mp3", ".m4a", ".wav"):
            c2 = PUBLIC_DIR / "bgm" / f"{raw}{ext}"
            if c2.is_file():
                return c2
    return None


def _decode_mono_f32(audio_path: Path, sr: int = 22050, max_sec: float = 75.0) -> np.ndarray:
    """Decode up to max_sec of audio into mono float32 numpy array using ffmpeg."""
    cmd = [
        _ffmpeg_bin(),
        "-v", "error",
        "-t", f"{max_sec:.1f}",
        "-i", str(audio_path),
        "-ac", "1",
        "-ar", str(sr),
        "-f", "f32le",
        "pipe:1",
    ]
    res = subprocess.run(cmd, capture_output=True, check=True)
    if not res.stdout:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(res.stdout, dtype=np.float32).copy()


def _normalize_bpm_octave(bpm: float) -> float:
    """Keep effective cutting BPM in the comfortable 84-164 BPM range."""
    if bpm <= 0:
        return 112.0
    while bpm < 84.0:
        bpm *= 2.0
    while bpm > 164.0:
        bpm *= 0.5
    return float(bpm)


def analyze_audio_beats(
    audio_path: Path,
    hint_bpm: float | None = None,
    fps: int = 30,
) -> dict[str, Any]:
    """
    Analyze real audio waveform to extract:
      - bgmStartSec: leading silence trim point so music hits immediately on frame 0
      - bpm: refined effective BPM (octave-normalized for crisp video cuts)
      - beatOffsetSec / beatOffsetFrames: phase of the first real beat relative to bgmStartSec
      - dropAtSec: strongest energy jump (chorus / beat drop) relative to bgmStartSec
      - rmsDb: active RMS loudness in dBFS (for uniform BGM loudness compensation)
      - onsetBeatsSec: locally peak-snapped beat timestamps (relative to bgmStartSec)
    Results are cached on disk under .cache/beat_analysis/.
    """
    st = audio_path.stat()
    cache_key = hashlib.md5(
        f"{ANALYZER_VERSION}|{audio_path.name}|{st.st_size}|{int(st.st_mtime)}|{hint_bpm or 0:.2f}|{fps}".encode("utf-8")
    ).hexdigest()[:16]
    cache_file = BEAT_CACHE_DIR / f"{cache_key}.json"
    if cache_file.is_file():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and cached.get("version") == ANALYZER_VERSION:
                return cached
        except Exception:
            pass

    sr = 22050
    hop = 256  # 11.61 ms per frame
    nperseg = 1024
    y = _decode_mono_f32(audio_path, sr=sr, max_sec=75.0)
    if y.size < sr:
        return {
            "version": ANALYZER_VERSION,
            "analyzed": False,
            "bpm": _normalize_bpm_octave(float(hint_bpm or 112.0)),
            "bgmStartSec": 0.0,
            "beatOffsetSec": 0.0,
            "beatOffsetFrames": 0,
            "dropAtSec": None,
            "rmsDb": -14.0,
            "onsetBeatsSec": [],
        }

    # 1. Leading silence detection (trim dead intro > 0.12s, cap at 3.5s)
    peak = float(np.max(np.abs(y))) + 1e-9
    win = int(sr * 0.02)
    n_win = y.size // win
    if n_win > 0:
        frames_rms = np.sqrt(np.mean(y[: n_win * win].reshape(n_win, win) ** 2, axis=1) + 1e-12)
        thresh = max(peak * 0.025, 1e-4)  # ~ -32 dB below peak
        above = np.flatnonzero(frames_rms >= thresh)
        first_active_sec = float(above[0] * 0.02) if above.size > 0 else 0.0
    else:
        first_active_sec = 0.0
    bgm_start_sec = round(max(0.0, first_active_sec - 0.03), 3) if 0.12 <= first_active_sec <= 3.5 else 0.0

    # Trim audio view to start from bgm_start_sec
    start_sample = int(round(bgm_start_sec * sr))
    y_trim = y[start_sample:] if start_sample < y.size - sr else y
    if y_trim.size < sr:
        y_trim = y
        bgm_start_sec = 0.0

    # Active RMS dB (for loudness normalization in mix_bgm_and_master)
    rms_all = float(np.sqrt(np.mean(y_trim ** 2) + 1e-12))
    rms_db = round(max(-36.0, min(-1.0, 20.0 * math.log10(rms_all + 1e-9))), 2)

    # 2. Multi-band spectral flux onset strength envelope
    freqs, times, zxx = stft(y_trim, fs=sr, nperseg=nperseg, noverlap=nperseg - hop)
    mag = np.log1p(10.0 * np.abs(zxx))
    diff = np.maximum(0.0, np.diff(mag, axis=1, prepend=mag[:, :1]))

    low_mask = (freqs >= 35.0) & (freqs <= 220.0)
    mid_mask = (freqs > 220.0) & (freqs <= 4200.0)
    onset_low = np.mean(diff[low_mask], axis=0) if np.any(low_mask) else np.zeros(diff.shape[1])
    onset_mid = np.mean(diff[mid_mask], axis=0) if np.any(mid_mask) else np.zeros(diff.shape[1])
    onset = 1.75 * onset_low + 1.0 * onset_mid

    # Subtract local moving average to sharpen percussive transients
    k_ma = 15  # ~174 ms window
    kernel = np.ones(k_ma, dtype=np.float32) / k_ma
    local_mean = np.convolve(onset, kernel, mode="same")
    onset = np.maximum(0.0, onset - local_mean * 0.85)
    onset_max = float(np.max(onset)) + 1e-9
    onset = onset / onset_max

    env_sr = sr / hop  # ~86.1328 Hz

    # 3. BPM estimation / refinement around hint_bpm via autocorrelation
    base_bpm = _normalize_bpm_octave(float(hint_bpm)) if hint_bpm and hint_bpm > 0 else 0.0
    ac_len = min(onset.size, int(env_sr * 30.0))
    ac_sig = onset[:ac_len] - float(np.mean(onset[:ac_len]))
    ac = np.correlate(ac_sig, ac_sig, mode="full")[ac_len - 1 :]

    def _ac_score(bpm_cand: float) -> float:
        lag = int(round(env_sr * 60.0 / bpm_cand))
        if lag <= 2 or lag >= ac.size - 2:
            return -1e9
        s1 = float(ac[lag])
        s2 = float(ac[2 * lag]) if 2 * lag < ac.size else 0.0
        s4 = float(ac[4 * lag]) if 4 * lag < ac.size else 0.0
        return s1 + 0.65 * s2 + 0.35 * s4

    if base_bpm > 0:
        # Fine-tune within ±2.5% of hint_bpm (and check exact hint vs refined)
        cands = np.linspace(base_bpm * 0.975, base_bpm * 1.025, 21)
        best_bpm = max(cands, key=_ac_score)
        # Only deviate from catalog hint if autocorrelation peak is clearly stronger
        if _ac_score(best_bpm) <= _ac_score(base_bpm) * 1.08:
            best_bpm = base_bpm
    else:
        cands = np.linspace(86.0, 160.0, 149)
        best_bpm = max(cands, key=_ac_score)

    best_bpm = round(float(best_bpm), 2)
    period_frames = env_sr * 60.0 / best_bpm

    # 4. Phase-lock search: find beatOffsetSec maximizing onset energy on beat & downbeat grid
    n_phase = max(24, int(round(period_frames * 2)))
    best_phase_f = 0.0
    best_phase_score = -1.0
    max_env_idx = onset.size - 1

    # Also test 4 possible bar-downbeat alignments (0..3)
    best_downbeat_shift = 0
    for p_i in range(n_phase):
        phi = (p_i / n_phase) * period_frames
        ks = np.arange(0, int((max_env_idx - phi) / period_frames) + 1)
        idxs = np.round(phi + ks * period_frames).astype(np.int32)
        idxs = idxs[(idxs >= 0) & (idxs <= max_env_idx)]
        if idxs.size == 0:
            continue
        # Soft 3-frame neighborhood max around each beat tick
        vals = onset[idxs]
        if max_env_idx >= 2:
            vals = np.maximum(vals, 0.7 * onset[np.clip(idxs - 1, 0, max_env_idx)])
            vals = np.maximum(vals, 0.7 * onset[np.clip(idxs + 1, 0, max_env_idx)])
        score = float(np.mean(vals))
        if score > best_phase_score:
            best_phase_score = score
            best_phase_f = phi

    # Determine which of the 4 beats in a bar carries the strongest low-end downbeat
    low_norm = onset_low / (float(np.max(onset_low)) + 1e-9)
    bar_scores = []
    for shift in range(4):
        ks = np.arange(shift, int((max_env_idx - best_phase_f) / period_frames) + 1, 4)
        idxs = np.round(best_phase_f + ks * period_frames).astype(np.int32)
        idxs = idxs[(idxs >= 0) & (idxs <= max_env_idx)]
        bar_scores.append(float(np.mean(low_norm[idxs])) if idxs.size > 0 else 0.0)
    best_downbeat_shift = int(np.argmax(bar_scores))

    beat_offset_sec = round(float(best_phase_f / env_sr), 4)
    beat_offset_frames = int(round(beat_offset_sec * fps))

    # Locally snap each detected beat within ±35ms (~3 env frames) to strongest real onset peak
    snap_rad = max(2, int(round(0.035 * env_sr)))
    onset_beats_sec: list[float] = []
    n_grid_beats = int((max_env_idx - best_phase_f) / period_frames) + 1
    for k in range(n_grid_beats):
        center = int(round(best_phase_f + k * period_frames))
        lo = max(0, center - snap_rad)
        hi = min(max_env_idx, center + snap_rad)
        if hi >= lo:
            sub = onset[lo : hi + 1]
            peak_local = int(np.argmax(sub))
            snapped_idx = lo + peak_local if float(sub[peak_local]) >= 0.18 else center
            onset_beats_sec.append(round(float(snapped_idx / env_sr), 4))

    # 5. Drop detection: biggest positive RMS energy jump after 3s
    drop_at_sec: float | None = None
    dur_trim = y_trim.size / sr
    if dur_trim >= 10.0:
        win_sec = 2.0
        step_sec = 0.5
        w_samps = int(win_sec * sr)
        st_samps = int(step_sec * sr)
        energies = []
        t_pos = []
        for pos in range(0, y_trim.size - w_samps, st_samps):
            e = float(np.sqrt(np.mean(y_trim[pos : pos + w_samps] ** 2) + 1e-12))
            energies.append(e)
            t_pos.append(pos / sr)
        if len(energies) >= 8:
            e_arr = np.array(energies)
            e_med = float(np.median(e_arr)) + 1e-9
            best_jump = 0.0
            best_t = None
            for i in range(4, len(energies) - 2):
                if t_pos[i] < 3.0 or t_pos[i] > min(35.0, dur_trim - 3.0):
                    continue
                before = float(np.mean(e_arr[max(0, i - 4) : i]))
                after = float(np.mean(e_arr[i : min(len(e_arr), i + 4)]))
                jump = (after - before) / e_med
                if jump > best_jump and after > before * 1.28:
                    best_jump = jump
                    best_t = t_pos[i]
            if best_t is not None and best_jump >= 0.35:
                # Snap drop_at_sec to nearest downbeat
                beat_sec = 60.0 / best_bpm
                nearest_k = round((best_t - beat_offset_sec) / beat_sec)
                drop_at_sec = round(max(0.0, beat_offset_sec + nearest_k * beat_sec), 3)

    result = {
        "version": ANALYZER_VERSION,
        "analyzed": True,
        "bpm": best_bpm,
        "bgmStartSec": bgm_start_sec,
        "beatOffsetSec": beat_offset_sec,
        "beatOffsetFrames": beat_offset_frames,
        "downbeatShift": best_downbeat_shift,
        "dropAtSec": drop_at_sec,
        "rmsDb": rms_db,
        "onsetBeatsSec": onset_beats_sec,
    }
    try:
        BEAT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return result


def resolve_bgm_metadata(bgm_rel: str | None) -> dict[str, Any]:
    """Return BPM, drop_at_sec, and drums_from_bar for a BGM track."""
    default_meta = {
        "id": "unknown",
        "bpm": 112.0,
        "dropAtSec": None,
        "drumsFromBar": 2,
        "beatsPerBar": 4,
    }
    if not bgm_rel:
        return default_meta
    raw_str = str(bgm_rel).strip()
    if is_douyin_bgm_spec(raw_str):
        dy_meta = lookup_douyin_track_by_rel(raw_str)
        if dy_meta is None:
            _, dy_meta = resolve_douyin_bgm(raw_str, exclude_recent=False, record_history=False)
        if dy_meta is not None:
            return {
                "id": f"douyin:{int(dy_meta.get('index') or 0):03d}",
                "bpm": float(dy_meta.get("bpm") or 112.0),
                "dropAtSec": None,
                "drumsFromBar": 2,
                "beatsPerBar": 4,
            }
    stem = Path(raw_str.removeprefix("bgm/")).stem
    if bgm_library is not None and stem in bgm_library.TRACK_MAP:
        spec = bgm_library.TRACK_MAP[stem]
        return {
            "id": stem,
            "bpm": float(spec.get("bpm", 112)),
            "dropAtSec": float(spec["drop_at_sec"]) if spec.get("drop_at_sec") else None,
            "drumsFromBar": int(spec.get("drums_from_bar", 2)),
            "beatsPerBar": 4,
        }
    return {**default_meta, "id": stem}


def compute_beat_grid(bgm_rel: str | None, total_frames: int, fps: int = 30) -> dict[str, Any]:
    """Build a real audio-driven frame-accurate beat grid (beatFrames, downbeatFrames, bgmStartSec, dropFrame)."""
    meta = resolve_bgm_metadata(bgm_rel)
    hint_bpm = float(meta["bpm"])
    beats_per_bar = int(meta.get("beatsPerBar", 4))

    analysis: dict[str, Any] | None = None
    audio_abs = _resolve_audio_abs(bgm_rel)
    if audio_abs is not None:
        try:
            analysis = analyze_audio_beats(audio_abs, hint_bpm=hint_bpm, fps=fps)
        except Exception:
            analysis = None

    if analysis and analysis.get("analyzed"):
        bpm = max(60.0, min(200.0, float(analysis["bpm"])))
        bgm_start_sec = float(analysis.get("bgmStartSec") or 0.0)
        beat_offset_sec = float(analysis.get("beatOffsetSec") or 0.0)
        beat_offset_frames = int(analysis.get("beatOffsetFrames") or 0)
        downbeat_shift = int(analysis.get("downbeatShift") or 0)
        rms_db = float(analysis.get("rmsDb") if analysis.get("rmsDb") is not None else -14.0)
        onset_beats_sec: list[float] = list(analysis.get("onsetBeatsSec") or [])
        drop_at = meta.get("dropAtSec") or analysis.get("dropAtSec")
        analyzed = True
    else:
        bpm = max(60.0, min(200.0, _normalize_bpm_octave(hint_bpm)))
        bgm_start_sec = 0.0
        beat_offset_sec = 0.0
        beat_offset_frames = 0
        downbeat_shift = 0
        rms_db = -14.0
        onset_beats_sec = []
        drop_at = meta.get("dropAtSec")
        analyzed = False

    beat_interval_sec = 60.0 / bpm
    beat_interval_frames = beat_interval_sec * fps

    beat_frames: list[int] = []
    downbeat_frames: list[int] = []

    # Use real onset-snapped beats while within analyzed track duration, then seamlessly extend on phase-locked grid
    max_frame_needed = total_frames + fps
    if onset_beats_sec:
        for b_idx, t_sec in enumerate(onset_beats_sec):
            f = int(round(t_sec * fps))
            if f > max_frame_needed:
                break
            if not beat_frames or f > beat_frames[-1]:
                beat_frames.append(f)
                if (b_idx - downbeat_shift) % beats_per_bar == 0:
                    downbeat_frames.append(f)

    # Extend beyond analyzed audio length (for looped BGM)
    next_b = len(beat_frames)
    while True:
        t_sec = beat_offset_sec + next_b * beat_interval_sec
        f = int(round(t_sec * fps))
        if f > max_frame_needed:
            break
        if not beat_frames or f > beat_frames[-1]:
            beat_frames.append(f)
            if (next_b - downbeat_shift) % beats_per_bar == 0:
                downbeat_frames.append(f)
        next_b += 1

    drop_frame = int(round(drop_at * fps)) if isinstance(drop_at, (int, float)) and drop_at > 0 else None

    return {
        "trackId": meta["id"],
        "bpm": round(bpm, 2),
        "beatIntervalSec": round(beat_interval_sec, 4),
        "beatIntervalFrames": round(beat_interval_frames, 3),
        "beatsPerBar": beats_per_bar,
        "bgmStartSec": round(bgm_start_sec, 3),
        "beatOffsetSec": round(beat_offset_sec, 4),
        "beatOffsetFrames": beat_offset_frames,
        "rmsDb": round(rms_db, 2),
        "analyzed": analyzed,
        "dropFrame": drop_frame,
        "beatFrames": beat_frames,
        "downbeatFrames": downbeat_frames,
    }


def _nearest_in_list(target: int, candidates: list[int], min_delta: int, max_delta: int) -> int | None:
    best: int | None = None
    best_abs = 10**9
    for c in candidates:
        d = c - target
        if min_delta <= d <= max_delta:
            ad = abs(d)
            if ad < best_abs:
                best_abs = ad
                best = c
    return best


def apply_beat_sync_to_episode(
    episode: dict[str, Any],
    bgm_rel: str | None,
    fps: int = 30,
) -> dict[str, Any]:
    """
    Micro-snap each scene's end boundary to the nearest REAL phase-locked BGM beat
    (or bar downbeat for peak scenes) within safe natural padding bounds so speech is NEVER
    truncated while cuts feel rhythmically locked to actual audio transients.
    """
    scenes = episode.get("scenes") or []
    if not scenes:
        return episode

    snap_enabled = episode.get("beatSync", True) is not False
    est_total = sum(int(sc.get("durationInFrames") or 150) for sc in scenes if isinstance(sc, dict)) + fps * 6
    grid = compute_beat_grid(bgm_rel, est_total, fps=fps)
    beat_frames: list[int] = grid.get("beatFrames") or []
    downbeat_frames: list[int] = grid.get("downbeatFrames") or []

    cur_frame = 0
    snapped_transitions: list[dict[str, Any]] = []

    for idx, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            continue
        base_dur = int(sc.get("durationInFrames") or 150)
        is_silent = not str(sc.get("narration") or "").strip()
        is_last = idx == len(scenes) - 1

        sc["startFrame"] = cur_frame

        if snap_enabled and not is_silent and not is_last and beat_frames:
            raw_end = cur_frame + base_dur
            next_sc = scenes[idx + 1] if idx + 1 < len(scenes) else {}
            prefer_downbeat = (
                isinstance(next_sc, dict)
                and (
                    next_sc.get("tensionLevel") == "peak"
                    or next_sc.get("type") in ("bignumber", "beforeafter", "dramastage", "bars")
                )
            )

            best_end = raw_end
            snap_kind = "none"

            if prefer_downbeat and downbeat_frames:
                cand_bar = _nearest_in_list(raw_end, downbeat_frames, -3, 10)
                if cand_bar is not None:
                    best_end = cand_bar
                    snap_kind = "downbeat"

            if snap_kind == "none":
                cand_beat = _nearest_in_list(raw_end, beat_frames, -3, 9)
                if cand_beat is not None:
                    best_end = cand_beat
                    snap_kind = "beat"
                else:
                    cand_fwd = _nearest_in_list(raw_end, beat_frames, 0, 12)
                    if cand_fwd is not None:
                        best_end = cand_fwd
                        snap_kind = "beat"

            snapped_dur = max(45, best_end - cur_frame)
            delta = snapped_dur - base_dur
            sc["durationInFrames"] = snapped_dur
            sc["durationInSeconds"] = round(snapped_dur / fps, 3)
            if snap_kind != "none":
                snapped_transitions.append({
                    "sceneId": sc.get("id") or f"scene-{idx + 1}",
                    "cutFrame": cur_frame + snapped_dur,
                    "deltaFrames": delta,
                    "snapKind": snap_kind,
                })
            cur_frame += snapped_dur
        else:
            sc["durationInFrames"] = base_dur
            cur_frame += base_dur

    episode["totalDurationInFrames"] = cur_frame
    # Trim beatFrames / downbeatFrames to final episode length + 1s
    max_f = cur_frame + fps
    grid["beatFrames"] = [f for f in beat_frames if f <= max_f]
    grid["downbeatFrames"] = [f for f in downbeat_frames if f <= max_f]
    grid["snappedTransitions"] = snapped_transitions
    grid["enabled"] = snap_enabled
    episode["beatGrid"] = grid
    return episode


def _compute_window_rms(
    y: np.ndarray,
    sr: int,
    win_sec: float,
    step_sec: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute sliding-window RMS values and start timestamps in seconds."""
    w_samps = max(1, int(round(win_sec * sr)))
    st_samps = max(1, int(round(step_sec * sr)))
    if y.size < w_samps:
        rms = float(np.sqrt(np.mean(y ** 2) + 1e-12)) if y.size > 0 else 0.0
        return np.array([0.0], dtype=np.float32), np.array([rms], dtype=np.float32)
    starts = np.arange(0, y.size - w_samps + 1, st_samps, dtype=np.int64)
    energies = np.empty(starts.size, dtype=np.float32)
    for idx, pos in enumerate(starts):
        seg = y[pos : pos + w_samps]
        energies[idx] = float(np.sqrt(np.mean(seg * seg) + 1e-12))
    return (starts.astype(np.float32) / float(sr)), energies


def _find_refined_drop(
    y_base: np.ndarray,
    sr: int,
    beats_sec: list[float],
    beat_offset_sec: float,
    beat_sec: float,
    allow_soft_peak: bool = False,
) -> tuple[float | None, float]:
    """
    Locate the real climax drop (relative to y_base start) and refine it from the
    2s lookahead window to the exact transient onset.
    Returns (drop_sec_or_none, jump_strength).
    """
    dur_base = y_base.size / float(sr)
    if dur_base < 8.0:
        return None, 0.0

    t_pos, e_arr = _compute_window_rms(y_base, sr, win_sec=2.0, step_sec=0.5)
    if e_arr.size < 8:
        return None, 0.0

    e_med = float(np.median(e_arr)) + 1e-9
    max_search_t = min(45.0, dur_base - 2.5)
    best_jump = 0.0
    best_t: float | None = None

    for i in range(3, e_arr.size - 2):
        ti = float(t_pos[i])
        if ti < 3.0 or ti > max_search_t:
            continue
        before = float(np.mean(e_arr[max(0, i - 4) : i]))
        after = float(np.mean(e_arr[i : min(e_arr.size, i + 4)]))
        jump = (after - before) / e_med
        if jump > best_jump and after > before * 1.25:
            best_jump = jump
            best_t = ti

    if (best_t is None or best_jump < 0.35) and allow_soft_peak:
        soft_jump = -1e9
        soft_t: float | None = None
        for i in range(2, e_arr.size - 2):
            ti = float(t_pos[i])
            if ti < 3.0 or ti > max_search_t:
                continue
            before = float(np.mean(e_arr[max(0, i - 4) : i]))
            after = float(np.mean(e_arr[i : min(e_arr.size, i + 4)]))
            jump = (after - before) / e_med
            if jump > soft_jump and after > before * 1.04:
                soft_jump = jump
                soft_t = ti
        if soft_t is not None:
            best_t = soft_t
            best_jump = max(0.0, soft_jump)
        else:
            valid = (t_pos >= 3.0) & (t_pos <= max_search_t)
            if np.any(valid):
                best_idx = int(np.argmax(np.where(valid, e_arr, -1.0)))
                best_t = float(t_pos[best_idx])
                best_jump = max(0.0, best_jump)

    if best_t is None or (not allow_soft_peak and best_jump < 0.35):
        return None, best_jump

    # Fine-grain onset refinement in [best_t - 0.5, best_t + 1.5]
    lo_t = max(1.0, best_t - 0.5)
    hi_t = min(dur_base - 1.0, best_t + 1.5)
    half_w = int(0.35 * sr)
    best_fine_score = -1.0
    fine_t = best_t
    for t_cand in np.arange(lo_t, hi_t, 0.025):
        ic = int(round(t_cand * sr))
        if ic - half_w < 0 or ic + half_w > y_base.size:
            continue
        eb = float(np.sqrt(np.mean(y_base[ic - half_w : ic] ** 2) + 1e-12))
        ea = float(np.sqrt(np.mean(y_base[ic : ic + half_w] ** 2) + 1e-12))
        if ea <= eb:
            continue
        score = (ea - eb) * min(4.0, ea / (eb + 1e-6))
        if score > best_fine_score:
            best_fine_score = score
            fine_t = float(t_cand)

    # Snap to nearest real detected beat within ±0.14s
    snapped_t = fine_t
    if beats_sec:
        nearest = min(beats_sec, key=lambda b: abs(b - fine_t))
        if abs(nearest - fine_t) <= 0.14:
            snapped_t = nearest
    elif beat_sec > 0:
        nearest_k = round((fine_t - beat_offset_sec) / beat_sec)
        cand_grid = beat_offset_sec + nearest_k * beat_sec
        if abs(cand_grid - fine_t) <= 0.14 and cand_grid >= 0.0:
            snapped_t = cand_grid

    return round(max(0.0, snapped_t), 3), round(float(best_jump), 4)


def _find_high_energy_start(
    y_base: np.ndarray,
    sr: int,
    beats_sec: list[float],
    beat_offset_sec: float,
    downbeat_shift: int,
    beat_sec: float,
    drop_rel: float | None,
    drop_jump: float,
) -> float:
    """Locate the highest-energy chorus/drop downbeat relative to y_base start."""
    dur_base = y_base.size / float(sr)
    if dur_base < 4.0:
        return 0.0

    t_pos, e_arr = _compute_window_rms(y_base, sr, win_sec=4.0, step_sec=0.5)
    max_start_t = max(1.0, dur_base - 10.0) if dur_base > 16.0 else max(0.5, dur_base - 4.0)
    valid = t_pos <= max_start_t
    valid_e = np.where(valid, e_arr, -1.0)
    peak_idx = int(np.argmax(valid_e))
    peak_t = float(t_pos[peak_idx])
    global_max = float(valid_e[peak_idx])

    downbeats = [b for idx, b in enumerate(beats_sec) if (idx - downbeat_shift) % 4 == 0 and b <= max_start_t]

    target_t = peak_t
    is_drop_target = False
    if drop_rel is not None and drop_jump >= 0.35 and drop_rel <= max_start_t:
        i0 = int(round(drop_rel * sr))
        i1 = min(y_base.size, i0 + int(4.0 * sr))
        if i1 > i0:
            drop_e = float(np.sqrt(np.mean(y_base[i0:i1] ** 2) + 1e-12))
            if drop_e >= 0.82 * global_max:
                target_t = drop_rel
                is_drop_target = True

    snap_tol = 0.14 if is_drop_target else 1.2
    if downbeats:
        nearest_db = min(downbeats, key=lambda b: abs(b - target_t))
        if abs(nearest_db - target_t) <= snap_tol:
            return round(max(0.0, nearest_db), 3)
    if is_drop_target:
        return round(max(0.0, target_t), 3)
    if beat_sec > 0:
        bar_sec = beat_sec * 4.0
        first_db = beat_offset_sec + (downbeat_shift % 4) * beat_sec
        k = max(0, round((target_t - first_db) / bar_sec))
        cand = max(0.0, min(max_start_t, first_db + k * bar_sec))
        return round(cand, 3)
    return round(max(0.0, target_t), 3)


def _build_impulse_curve(
    t_frames: np.ndarray,
    event_times: list[float],
    rise_sec: float,
    decay_sec: float,
) -> list[float]:
    """Generate a smooth [0.0, 1.0] impulse curve with fast attack and exponential decay."""
    curve = np.zeros(t_frames.size, dtype=np.float32)
    if not event_times or t_frames.size == 0:
        return curve.tolist()
    horizon = decay_sec * 5.0
    for ev in event_times:
        dt = t_frames - float(ev)
        if rise_sec > 0.0:
            rise_mask = (dt >= -rise_sec) & (dt < 0.0)
            if np.any(rise_mask):
                curve[rise_mask] = np.maximum(curve[rise_mask], (dt[rise_mask] + rise_sec) / rise_sec)
        dec_mask = (dt >= 0.0) & (dt <= horizon)
        if np.any(dec_mask):
            curve[dec_mask] = np.maximum(curve[dec_mask], np.exp(-dt[dec_mask] / decay_sec))
    return [round(float(v), 4) for v in np.clip(curve, 0.0, 1.0)]


def analyze_music_emotion_profile(
    audio_path: Path,
    mode: str = "auto",
    duration_sec: float = 55.0,
    fps: int = 30,
    bgm_start_sec: float | None = None,
    hint_bpm: float | None = None,
) -> dict[str, Any]:
    """
    Analyze a BGM track into a 3-mode Music-Driven Audio-Visual Emotion & Beat-Sync Profile:
      - "slow_build": starts from bgm_start_sec (or trimmed silence), locates climax dropAtSec
        and pre-drop tension window [dropAtSec - 0.55, dropAtSec].
      - "beat_node": sharper beat/downbeat pulse curves emphasizing rhythmic visual nodes.
      - "cold_open": if bgm_start_sec is None, starts directly on highEnergyStartSec (peak chorus/drop).
      - "auto": classifies from RMS energy ratio and drop jump strength.
    Returns frame-accurate curves of length int(math.ceil(duration_sec * fps)) relative to resolved bgmStartSec.
    """
    n_frames = max(1, int(math.ceil(max(0.1, float(duration_sec)) * max(1, int(fps)))))
    valid_modes = {"auto", "slow_build", "beat_node", "cold_open"}
    req_mode = str(mode or "auto").strip().lower()
    if req_mode not in valid_modes:
        req_mode = "auto"

    fallback_bpm = _normalize_bpm_octave(float(hint_bpm or 112.0))
    if not Path(audio_path).is_file():
        zeros = [0.0] * n_frames
        return {
            "mode": "slow_build" if req_mode == "auto" else req_mode,
            "bpm": round(fallback_bpm, 2),
            "bgmStartSec": float(bgm_start_sec or 0.0),
            "dropAtSec": None,
            "preDropWindowSec": None,
            "highEnergyStartSec": float(bgm_start_sec or 0.0),
            "beatTimesSec": [],
            "downbeatTimesSec": [],
            "energyCurve": zeros,
            "beatPulseCurve": zeros,
            "downbeatPulseCurve": zeros,
            "dropPulseCurve": zeros,
        }

    sr = 22050
    base = analyze_audio_beats(Path(audio_path), hint_bpm=hint_bpm, fps=fps)
    trim_start_sec = float(base.get("bgmStartSec") or 0.0)
    bpm = max(60.0, min(200.0, float(base.get("bpm") or fallback_bpm)))
    beat_sec = 60.0 / bpm
    beat_offset_sec = float(base.get("beatOffsetSec") or 0.0)
    downbeat_shift = int(base.get("downbeatShift") or 0)
    onset_beats_base = list(base.get("onsetBeatsSec") or [])

    y_all = _decode_mono_f32(Path(audio_path), sr=sr, max_sec=max(95.0, float(duration_sec) + 45.0))
    if y_all.size < sr:
        zeros = [0.0] * n_frames
        return {
            "mode": "slow_build" if req_mode == "auto" else req_mode,
            "bpm": round(bpm, 2),
            "bgmStartSec": float(bgm_start_sec or 0.0),
            "dropAtSec": None,
            "preDropWindowSec": None,
            "highEnergyStartSec": float(bgm_start_sec or 0.0),
            "beatTimesSec": [],
            "downbeatTimesSec": [],
            "energyCurve": zeros,
            "beatPulseCurve": zeros,
            "downbeatPulseCurve": zeros,
            "dropPulseCurve": zeros,
        }

    trim_idx = int(round(trim_start_sec * sr))
    y_base = y_all[trim_idx:] if trim_idx < y_all.size - sr else y_all
    if y_base is y_all:
        trim_start_sec = 0.0

    # Locate drop and high-energy chorus downbeat on the trimmed track
    allow_soft = req_mode == "slow_build"
    drop_rel_base, drop_jump = _find_refined_drop(
        y_base, sr, onset_beats_base, beat_offset_sec, beat_sec, allow_soft_peak=allow_soft
    )
    high_energy_rel = _find_high_energy_start(
        y_base, sr, onset_beats_base, beat_offset_sec, downbeat_shift, beat_sec, drop_rel_base, drop_jump
    )
    high_energy_start_sec = round(trim_start_sec + high_energy_rel, 3)

    # Auto classification using RMS energy ratio + drop jump
    if req_mode == "auto":
        _, e_2s = _compute_window_rms(y_base, sr, win_sec=2.0, step_sec=0.5)
        e_max = float(np.max(e_2s)) if e_2s.size > 0 else 1.0
        early_slice = e_2s[: min(e_2s.size, 10)]  # 0..5s
        early_rms = float(np.max(early_slice)) if early_slice.size > 0 else 0.0
        if drop_rel_base is not None and drop_jump >= 0.35:
            resolved_mode = "slow_build"
        elif e_max > 1e-6 and early_rms >= 0.85 * e_max:
            resolved_mode = "cold_open"
        else:
            resolved_mode = "beat_node"
    else:
        resolved_mode = req_mode

    # Resolve bgmStartSec
    if bgm_start_sec is not None:
        resolved_start_sec = round(max(0.0, float(bgm_start_sec)), 3)
    elif resolved_mode == "cold_open":
        resolved_start_sec = high_energy_start_sec
    else:
        resolved_start_sec = round(trim_start_sec, 3)

    # Extract playback audio slice starting at resolved_start_sec (looped if shorter than duration_sec)
    need_samples = int(math.ceil(float(duration_sec) * sr)) + sr
    start_samp = int(round(resolved_start_sec * sr))
    if start_samp >= y_all.size:
        start_samp = 0
        resolved_start_sec = 0.0
    tail_audio = y_all[start_samp:]
    if tail_audio.size < need_samples:
        reps = int(math.ceil(need_samples / max(1, y_all.size))) + 1
        y_seg = np.concatenate([tail_audio] + [y_all] * reps)[:need_samples]
    else:
        y_seg = tail_audio[:need_samples]

    # Shift beat/downbeat timestamps relative to resolved_start_sec
    shift_delta = resolved_start_sec - trim_start_sec
    beat_times_sec: list[float] = []
    downbeat_times_sec: list[float] = []
    if onset_beats_base:
        for b_idx, tb in enumerate(onset_beats_base):
            t_rel = tb - shift_delta
            if t_rel < -0.02:
                continue
            if t_rel > duration_sec + 0.5:
                break
            t_clean = round(max(0.0, t_rel), 4)
            if not beat_times_sec or t_clean > beat_times_sec[-1] + 0.08:
                beat_times_sec.append(t_clean)
                if (b_idx - downbeat_shift) % 4 == 0:
                    downbeat_times_sec.append(t_clean)

    # Extend beat/downbeat grid to cover full duration_sec
    last_b = beat_times_sec[-1] if beat_times_sec else max(0.0, beat_offset_sec - shift_delta)
    cur_idx = len(beat_times_sec)
    if not beat_times_sec:
        phase = (beat_offset_sec - shift_delta) % beat_sec
        t_cur = phase
        while t_cur <= duration_sec + 0.5:
            t_clean = round(max(0.0, t_cur), 4)
            beat_times_sec.append(t_clean)
            if (cur_idx - downbeat_shift) % 4 == 0:
                downbeat_times_sec.append(t_clean)
            cur_idx += 1
            t_cur += beat_sec
    else:
        t_cur = last_b + beat_sec
        while t_cur <= duration_sec + 0.5:
            t_clean = round(t_cur, 4)
            beat_times_sec.append(t_clean)
            if (cur_idx - downbeat_shift) % 4 == 0:
                downbeat_times_sec.append(t_clean)
            cur_idx += 1
            t_cur += beat_sec

    # Resolve dropAtSec relative to resolved_start_sec
    drop_at_out: float | None = None
    if drop_rel_base is not None:
        d_rel = round(drop_rel_base - shift_delta, 3)
        if 0.5 <= d_rel <= duration_sec - 0.5:
            drop_at_out = d_rel
    if resolved_mode == "slow_build" and drop_at_out is None:
        # Fallback locate peak/drop inside the playback window itself
        seg_drop, _ = _find_refined_drop(
            y_seg[: int(min(len(y_seg), duration_sec * sr))],
            sr,
            beat_times_sec,
            beat_times_sec[0] if beat_times_sec else 0.0,
            beat_sec,
            allow_soft_peak=True,
        )
        if seg_drop is not None and 0.5 <= seg_drop <= duration_sec - 0.5:
            drop_at_out = seg_drop

    pre_drop_win = (
        [round(max(0.0, drop_at_out - 0.55), 3), round(drop_at_out, 3)]
        if drop_at_out is not None
        else None
    )

    # Frame-accurate curves of length n_frames
    t_frames = np.arange(n_frames, dtype=np.float32) / float(fps)

    # 1. Smoothed RMS energyCurve in [0.0, 1.0]
    half_win = max(64, int(0.08 * sr))
    rms_raw = np.empty(n_frames, dtype=np.float32)
    for fi in range(n_frames):
        ic = int(round(t_frames[fi] * sr))
        i0 = max(0, ic - half_win)
        i1 = min(y_seg.size, ic + half_win)
        if i1 > i0:
            rms_raw[fi] = float(np.sqrt(np.mean(y_seg[i0:i1] ** 2) + 1e-12))
        else:
            rms_raw[fi] = 0.0
    k_sm = max(3, int(round(0.24 * fps)) | 1)
    sm_kernel = np.hanning(k_sm + 2)[1:-1].astype(np.float32)
    sm_kernel /= float(np.sum(sm_kernel))
    rms_smooth = np.convolve(np.pad(rms_raw, k_sm // 2, mode="edge"), sm_kernel, mode="valid")[:n_frames]
    e_lo = float(np.percentile(rms_smooth, 5))
    e_hi = float(np.percentile(rms_smooth, 99))
    if e_hi > e_lo + 1e-6:
        energy_norm = np.clip((rms_smooth - e_lo) / (e_hi - e_lo), 0.0, 1.0)
    else:
        energy_norm = np.full(n_frames, 0.5, dtype=np.float32)
    energy_curve = [round(float(v), 4) for v in energy_norm]

    # 2. beatPulseCurve (0.03s rise, exponential decay ~0.20s, sharper ~0.15s in beat_node)
    beat_decay = 0.15 if resolved_mode == "beat_node" else 0.20
    beat_pulse_curve = _build_impulse_curve(t_frames, beat_times_sec, rise_sec=0.03, decay_sec=beat_decay)

    # 3. downbeatPulseCurve (0.03s rise, exponential decay ~0.28s, sharper ~0.23s in beat_node)
    down_decay = 0.23 if resolved_mode == "beat_node" else 0.28
    downbeat_pulse_curve = _build_impulse_curve(t_frames, downbeat_times_sec, rise_sec=0.03, decay_sec=down_decay)

    # 4. dropPulseCurve (0 before dropAtSec, explosive 1.0 hit at dropAtSec, smooth decay over ~1.4s)
    drop_arr = np.zeros(n_frames, dtype=np.float32)
    if drop_at_out is not None:
        dt_d = t_frames - float(drop_at_out)
        active = (dt_d >= 0.0) & (dt_d <= 1.45)
        if np.any(active):
            d_act = dt_d[active]
            drop_arr[active] = np.exp(-d_act / 0.48) * np.clip(1.0 - d_act / 1.45, 0.0, 1.0)
        # Ensure explosive 1.0 peak right on the drop frame
        hit_idx = int(np.searchsorted(t_frames, float(drop_at_out), side="left"))
        if 0 <= hit_idx < n_frames:
            drop_arr[hit_idx] = 1.0
    drop_pulse_curve = [round(float(v), 4) for v in np.clip(drop_arr, 0.0, 1.0)]

    return {
        "mode": resolved_mode,
        "bpm": round(bpm, 2),
        "bgmStartSec": round(resolved_start_sec, 3),
        "dropAtSec": drop_at_out,
        "preDropWindowSec": pre_drop_win,
        "highEnergyStartSec": round(high_energy_start_sec, 3),
        "beatTimesSec": beat_times_sec,
        "downbeatTimesSec": downbeat_times_sec,
        "energyCurve": energy_curve,
        "beatPulseCurve": beat_pulse_curve,
        "downbeatPulseCurve": downbeat_pulse_curve,
        "dropPulseCurve": drop_pulse_curve,
    }
