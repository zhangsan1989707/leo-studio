"""Resolver, smart mood-matched selector & metadata lookup for local Douyin BGM library (public/douyin_bgm/)."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DOUYIN_BGM_DIR = ROOT_DIR / "public" / "douyin_bgm"
DOUYIN_CATALOG_PATH = DOUYIN_BGM_DIR / "catalog.json"
HISTORY_PATH = ROOT_DIR / ".cache" / "douyin_bgm_history.json"
MAX_HISTORY = 30

AUDIO_EXTS = (".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac")
DOUYIN_POOL_KEYS = ("random", "auto", "safe", "high", "medium", "calm", "fav", "favorite", "vocal")

# 赛道 / 主题 -> 偏好的抖音曲库节奏档位与理想 BPM 区间
_TRACK_TEMPO_PREFS: dict[str, tuple[tuple[str, ...], tuple[float, float]]] = {
    "ai_tools": (("high", "medium"), (108.0, 146.0)),
    "ai_frontier": (("high", "medium"), (104.0, 142.0)),
    "extreme_science": (("medium", "high"), (96.0, 136.0)),
    "history_deep": (("calm", "medium"), (74.0, 118.0)),
}

_THEME_TEMPO_PREFS: dict[str, tuple[tuple[str, ...], tuple[float, float]]] = {
    "terminal": (("high", "medium"), (110.0, 148.0)),
    "dark_yellow": (("high", "medium"), (104.0, 142.0)),
    "apple": (("medium", "calm"), (92.0, 128.0)),
    "financial": (("medium", "high"), (98.0, 132.0)),
    "claude": (("calm", "medium"), (78.0, 116.0)),
    "dark_psych": (("calm", "medium"), (72.0, 112.0)),
}

_CATALOG_CACHE: tuple[float, list[dict[str, Any]]] | None = None


def load_douyin_catalog() -> list[dict[str, Any]]:
    """Load tracks from public/douyin_bgm/catalog.json with mtime caching."""
    global _CATALOG_CACHE
    if not DOUYIN_CATALOG_PATH.is_file():
        return []
    try:
        mtime = DOUYIN_CATALOG_PATH.stat().st_mtime
        if _CATALOG_CACHE is not None and _CATALOG_CACHE[0] == mtime:
            return _CATALOG_CACHE[1]
        data = json.loads(DOUYIN_CATALOG_PATH.read_text(encoding="utf-8"))
        tracks = [t for t in (data.get("tracks") or []) if isinstance(t, dict) and t.get("filename")]
        _CATALOG_CACHE = (mtime, tracks)
        return tracks
    except Exception:
        return []


def is_douyin_bgm_spec(bgm_name: str | None) -> bool:
    if not bgm_name:
        return False
    s = str(bgm_name).strip()
    sl = s.lower()
    return sl.startswith("douyin:") or sl.startswith("douyin_bgm/")


def _valid_track(track: dict[str, Any]) -> bool:
    fname = str(track.get("filename") or "")
    if not fname:
        return False
    p = DOUYIN_BGM_DIR / fname
    return p.is_file() and p.stat().st_size > 0


def _load_recent_history() -> list[str]:
    if not HISTORY_PATH.is_file():
        return []
    try:
        data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [str(x) for x in data if isinstance(x, str)]
    except Exception:
        pass
    return []


def _record_recent_history(filename: str) -> None:
    if not filename:
        return
    try:
        HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
        hist = [h for h in _load_recent_history() if h != filename]
        hist.append(filename)
        hist = hist[-MAX_HISTORY:]
        HISTORY_PATH.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def lookup_douyin_track_by_rel(bgm_rel: str | None) -> dict[str, Any] | None:
    """Find catalog metadata for a resolved 'douyin_bgm/<filename>' path."""
    if not bgm_rel:
        return None
    s = str(bgm_rel).strip()
    if not s.lower().startswith("douyin_bgm/"):
        return None
    fname = Path(s).name
    for t in load_douyin_catalog():
        if t.get("filename") == fname:
            return t
    return None


def _weighted_pick(
    candidates: list[dict[str, Any]],
    *,
    ideal_bpm: tuple[float, float] = (96.0, 140.0),
    exclude_recent: bool = True,
) -> dict[str, Any]:
    """Weighted random choice favoring longer duration (>=45s), comfortable energy, ideal BPM, and non-recent tracks."""
    recent = set(_load_recent_history()) if exclude_recent else set()
    fresh = [t for t in candidates if t.get("filename") not in recent]
    pool = fresh if fresh else candidates

    lo_bpm, hi_bpm = ideal_bpm
    mid_bpm = (lo_bpm + hi_bpm) * 0.5
    weights: list[float] = []
    for t in pool:
        w = 1.0
        dur = float(t.get("duration") or 0.0)
        if dur >= 45.0:
            w *= 1.8
        elif dur >= 35.0:
            w *= 1.35
        elif dur < 22.0:
            w *= 0.45

        if t.get("favorite"):
            w *= 1.6

        energy = t.get("energy_db")
        if isinstance(energy, (int, float)):
            if -16.0 <= energy <= -5.0:
                w *= 1.35
            elif energy < -22.0 or energy > -2.5:
                w *= 0.55

        bpm = float(t.get("bpm") or 0.0)
        if lo_bpm <= bpm <= hi_bpm:
            w *= 1.5
        elif bpm > 0:
            dist = min(abs(bpm - mid_bpm), 60.0)
            w *= max(0.6, 1.2 - dist / 100.0)

        weights.append(max(0.1, w))

    return random.choices(pool, weights=weights, k=1)[0]


def pick_douyin_bgm_for_episode(
    *,
    content_track: str | None = None,
    theme: str | None = None,
    tempo_tier: str | None = None,
    min_duration_sec: float = 35.0,
    narration_safe_only: bool = True,
    exclude_recent: bool = True,
    record_history: bool = True,
) -> tuple[str | None, dict[str, Any] | None]:
    """
    Smart selector for public/douyin_bgm/:
    - Prioritizes narration_safe=True and duration >= 35s (avoids awkward 10s-looping)
    - Matches content_track / theme tempo tier & ideal BPM range
    - Filters extreme energy outliers & avoids repeating recently used tracks
    """
    if not DOUYIN_BGM_DIR.is_dir():
        return None, None
    tracks = [t for t in load_douyin_catalog() if _valid_track(t)]
    if not tracks:
        files = sorted(
            p for p in DOUYIN_BGM_DIR.iterdir()
            if p.is_file() and p.suffix.lower() in AUDIO_EXTS and p.stat().st_size > 0
        )
        if not files:
            return None, None
        chosen_f = random.choice(files)
        if record_history:
            _record_recent_history(chosen_f.name)
        return f"douyin_bgm/{chosen_f.name}", None

    # Determine preferred tempo tiers & ideal BPM range
    pref_tiers: tuple[str, ...] = ("medium", "high")
    ideal_bpm: tuple[float, float] = (98.0, 140.0)
    if tempo_tier and tempo_tier in ("high", "medium", "calm"):
        pref_tiers = (tempo_tier,)
        ideal_bpm = {
            "high": (118.0, 155.0),
            "medium": (95.0, 125.0),
            "calm": (70.0, 102.0),
        }[tempo_tier]
    elif content_track and str(content_track).strip().lower() in _TRACK_TEMPO_PREFS:
        pref_tiers, ideal_bpm = _TRACK_TEMPO_PREFS[str(content_track).strip().lower()]
    elif theme and str(theme).strip().lower() in _THEME_TEMPO_PREFS:
        pref_tiers, ideal_bpm = _THEME_TEMPO_PREFS[str(theme).strip().lower()]

    # Progressive filtering so we always pick the highest-quality subset without returning empty
    base = [t for t in tracks if t.get("narration_safe")] if narration_safe_only else tracks
    if not base:
        base = tracks

    # 1. Duration preference: >= min_duration_sec (default 35s) -> >= 25s -> all
    dur_pool = [t for t in base if float(t.get("duration") or 0.0) >= min_duration_sec]
    if len(dur_pool) < 4:
        dur_pool = [t for t in base if float(t.get("duration") or 0.0) >= 25.0] or base

    # 2. Energy sanity filter (-20 dB .. -3 dB)
    energy_pool = [
        t for t in dur_pool
        if not isinstance(t.get("energy_db"), (int, float)) or (-20.0 <= float(t["energy_db"]) <= -3.0)
    ]
    if len(energy_pool) >= 4:
        dur_pool = energy_pool

    # 3. Tempo-tier matching
    tier_pool = [t for t in dur_pool if t.get("tempo_tier") in pref_tiers]
    pool = tier_pool if len(tier_pool) >= 3 else dur_pool

    chosen = _weighted_pick(pool, ideal_bpm=ideal_bpm, exclude_recent=exclude_recent)
    if record_history:
        _record_recent_history(str(chosen["filename"]))
    return f"douyin_bgm/{chosen['filename']}", chosen


def resolve_douyin_bgm(
    bgm_name: str,
    *,
    content_track: str | None = None,
    theme: str | None = None,
    min_duration_sec: float = 35.0,
    exclude_recent: bool = True,
    record_history: bool = True,
) -> tuple[str | None, dict[str, Any] | None]:
    """
    Resolve a Douyin BGM specifier to ('douyin_bgm/<filename>', track_meta).
    Supported forms:
      - 'douyin_bgm/<filename>'
      - 'douyin:003' / 'douyin:3'        (by 1-based catalog index)
      - 'douyin:safe'                    (smart narration-safe track, duration >= 35s)
      - 'douyin:high' / 'medium' / 'calm'(smart tempo tier, narration-safe & duration >= 35s)
      - 'douyin:fav' / 'douyin:favorite' (favorite track, fallback to safe)
      - 'douyin:vocal'                   (vocal/MV track, duration >= 30s preferred)
      - 'douyin:random' / 'douyin:auto'  (smart track/theme-matched narration-safe track)
      - 'douyin:<keyword>'               (first track matching title/author/filename)
    """
    raw = str(bgm_name or "").strip()
    if not raw or not DOUYIN_BGM_DIR.is_dir():
        return None, None

    # 1. Direct relative path: douyin_bgm/<filename>
    if raw.lower().startswith("douyin_bgm/"):
        fname = raw[len("douyin_bgm/"):]
        cand = DOUYIN_BGM_DIR / fname
        if cand.is_file() and cand.stat().st_size > 0:
            rel = f"douyin_bgm/{cand.name}"
            if record_history:
                _record_recent_history(cand.name)
            return rel, lookup_douyin_track_by_rel(rel)
        return None, None

    if not raw.lower().startswith("douyin:"):
        return None, None

    key = raw.split(":", 1)[1].strip()
    key_l = key.lower()
    tracks = [t for t in load_douyin_catalog() if _valid_track(t)]

    # Fallback scan if catalog.json is missing
    if not tracks:
        files = sorted(
            p for p in DOUYIN_BGM_DIR.iterdir()
            if p.is_file() and p.suffix.lower() in AUDIO_EXTS and p.stat().st_size > 0
        )
        if not files:
            return None, None
        if key.isdigit():
            prefix = f"[抖音]_{int(key):03d}_"
            for p in files:
                if p.name.startswith(prefix):
                    return f"douyin_bgm/{p.name}", None
        chosen = random.choice(files)
        return f"douyin_bgm/{chosen.name}", None

    # 2. Index lookup: douyin:3 / douyin:003
    if key.isdigit():
        idx = int(key)
        for t in tracks:
            if int(t.get("index") or 0) == idx:
                if record_history:
                    _record_recent_history(str(t["filename"]))
                return f"douyin_bgm/{t['filename']}", t
        return None, None

    # 3. Smart pool lookup
    if key_l in ("random", "auto", "", "safe"):
        return pick_douyin_bgm_for_episode(
            content_track=content_track,
            theme=theme,
            min_duration_sec=min_duration_sec,
            narration_safe_only=True,
            exclude_recent=exclude_recent,
            record_history=record_history,
        )

    if key_l in ("high", "medium", "calm"):
        return pick_douyin_bgm_for_episode(
            content_track=content_track,
            theme=theme,
            tempo_tier=key_l,
            min_duration_sec=min_duration_sec,
            narration_safe_only=True,
            exclude_recent=exclude_recent,
            record_history=record_history,
        )

    if key_l in ("fav", "favorite"):
        fav_pool = [t for t in tracks if t.get("favorite")]
        if fav_pool:
            chosen = _weighted_pick(fav_pool, exclude_recent=exclude_recent)
            if record_history:
                _record_recent_history(str(chosen["filename"]))
            return f"douyin_bgm/{chosen['filename']}", chosen
        return pick_douyin_bgm_for_episode(
            content_track=content_track,
            theme=theme,
            min_duration_sec=min_duration_sec,
            narration_safe_only=True,
            exclude_recent=exclude_recent,
            record_history=record_history,
        )

    if key_l == "vocal":
        pool = [t for t in tracks if not t.get("narration_safe") and float(t.get("duration") or 0.0) >= 30.0]
        if not pool:
            pool = [t for t in tracks if not t.get("narration_safe")] or tracks
        chosen = _weighted_pick(pool, exclude_recent=exclude_recent)
        if record_history:
            _record_recent_history(str(chosen["filename"]))
        return f"douyin_bgm/{chosen['filename']}", chosen

    # 4. Keyword / filename match
    for t in tracks:
        hay = f"{t.get('filename', '')} {t.get('title', '')} {t.get('author', '')}".lower()
        if key_l in hay:
            if record_history:
                _record_recent_history(str(t["filename"]))
            return f"douyin_bgm/{t['filename']}", t

    return None, None


def validate_douyin_bgm_spec(bgm_name: str) -> tuple[bool, str | None]:
    """Check whether a douyin: / douyin_bgm/ specifier resolves to an existing local track."""
    rel, _ = resolve_douyin_bgm(bgm_name, exclude_recent=False, record_history=False)
    if rel is not None:
        return True, None
    return False, f"指定抖音 BGM {bgm_name!r} 未在 public/douyin_bgm/ 中找到匹配曲目，渲染时将回退到默认曲库"
