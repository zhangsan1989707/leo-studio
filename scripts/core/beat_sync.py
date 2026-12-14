"""BGM Beat-Grid computation and frame-accurate beat-snapped scene timing engine."""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    import bgm_library
except Exception:
    bgm_library = None  # type: ignore[assignment]

from .douyin_bgm import is_douyin_bgm_spec, lookup_douyin_track_by_rel, resolve_douyin_bgm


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
            _, dy_meta = resolve_douyin_bgm(raw_str)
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
    """Build a frame-accurate beat grid (beatFrames, downbeatFrames, dropFrame) for Remotion."""
    meta = resolve_bgm_metadata(bgm_rel)
    bpm = max(60.0, min(200.0, float(meta["bpm"])))
    beat_interval_sec = 60.0 / bpm
    beat_interval_frames = beat_interval_sec * fps
    beats_per_bar = int(meta.get("beatsPerBar", 4))

    beat_frames: list[int] = []
    downbeat_frames: list[int] = []
    n_beats = int(math.ceil(total_frames / max(1.0, beat_interval_frames))) + 1
    for b in range(n_beats):
        f = int(round(b * beat_interval_frames))
        if f > total_frames + fps:
            break
        beat_frames.append(f)
        if b % beats_per_bar == 0:
            downbeat_frames.append(f)

    drop_at = meta.get("dropAtSec")
    drop_frame = int(round(drop_at * fps)) if isinstance(drop_at, (int, float)) and drop_at > 0 else None

    return {
        "trackId": meta["id"],
        "bpm": round(bpm, 2),
        "beatIntervalSec": round(beat_interval_sec, 4),
        "beatIntervalFrames": round(beat_interval_frames, 3),
        "beatsPerBar": beats_per_bar,
        "dropFrame": drop_frame,
        "beatFrames": beat_frames,
        "downbeatFrames": downbeat_frames,
    }


def apply_beat_sync_to_episode(
    episode: dict[str, Any],
    bgm_rel: str | None,
    fps: int = 30,
) -> dict[str, Any]:
    """
    Micro-snap each scene's end boundary to the nearest BGM beat (or bar downbeat for peak scenes)
    within safe natural padding bounds so speech is NEVER truncated while cuts feel rhythmically locked.
    Writes `episode["beatGrid"]` and updates `startFrame`, `durationInFrames`, `totalDurationInFrames`.
    """
    scenes = episode.get("scenes") or []
    if not scenes:
        return episode

    meta = resolve_bgm_metadata(bgm_rel)
    bpm = max(60.0, min(200.0, float(meta["bpm"])))
    beat_frames_f = (60.0 / bpm) * fps
    bar_frames_f = beat_frames_f * int(meta.get("beatsPerBar", 4))
    snap_enabled = episode.get("beatSync", True) is not False

    cur_frame = 0
    snapped_transitions: list[dict[str, Any]] = []

    for idx, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            continue
        base_dur = int(sc.get("durationInFrames") or 150)
        is_silent = not str(sc.get("narration") or "").strip()
        is_last = idx == len(scenes) - 1

        sc["startFrame"] = cur_frame

        if snap_enabled and not is_silent and not is_last:
            raw_end = cur_frame + base_dur
            # Allow tiny tighten (-3 frames max, ~0.10s) or gentle breathe (+8 frames max, ~0.27s)
            # Peak/climax next scenes prefer bar downbeat if within reach; otherwise nearest beat.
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

            if prefer_downbeat:
                nearest_bar = int(round(raw_end / bar_frames_f) * bar_frames_f)
                delta_bar = nearest_bar - raw_end
                if -3 <= delta_bar <= 9:
                    best_end = nearest_bar
                    snap_kind = "downbeat"

            if snap_kind == "none":
                nearest_beat = int(round(raw_end / beat_frames_f) * beat_frames_f)
                delta_beat = nearest_beat - raw_end
                if -3 <= delta_beat <= 8:
                    best_end = nearest_beat
                    snap_kind = "beat"
                else:
                    # Snap forward to next beat if within +10f
                    next_beat = int(math.ceil(raw_end / beat_frames_f) * beat_frames_f)
                    if 0 <= (next_beat - raw_end) <= 10:
                        best_end = next_beat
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
    grid = compute_beat_grid(bgm_rel, cur_frame, fps=fps)
    grid["snappedTransitions"] = snapped_transitions
    grid["enabled"] = snap_enabled
    episode["beatGrid"] = grid
    return episode
