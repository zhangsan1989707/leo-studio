"""Resolver & metadata lookup for local Douyin favorite BGM library (public/douyin_bgm/)."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DOUYIN_BGM_DIR = ROOT_DIR / "public" / "douyin_bgm"
DOUYIN_CATALOG_PATH = DOUYIN_BGM_DIR / "catalog.json"

AUDIO_EXTS = (".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac")
DOUYIN_POOL_KEYS = ("random", "auto", "safe", "high", "medium", "calm", "fav", "favorite", "vocal")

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


def resolve_douyin_bgm(bgm_name: str) -> tuple[str | None, dict[str, Any] | None]:
    """
    Resolve a Douyin BGM specifier to ('douyin_bgm/<filename>', track_meta).
    Supported forms:
      - 'douyin_bgm/<filename>'
      - 'douyin:003' / 'douyin:3'        (by 1-based catalog index)
      - 'douyin:safe'                    (random narration-safe track)
      - 'douyin:high' / 'medium' / 'calm'(random tempo tier, preferring narration-safe)
      - 'douyin:fav' / 'douyin:favorite' (random favorite track, fallback to safe)
      - 'douyin:vocal'                   (random vocal/MV track)
      - 'douyin:random' / 'douyin:auto'  (random track from full Douyin library)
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
                return f"douyin_bgm/{t['filename']}", t
        return None, None

    # 3. Pool lookup
    if key_l in ("random", "auto", ""):
        chosen = random.choice(tracks)
        return f"douyin_bgm/{chosen['filename']}", chosen

    if key_l == "safe":
        pool = [t for t in tracks if t.get("narration_safe")] or tracks
        chosen = random.choice(pool)
        return f"douyin_bgm/{chosen['filename']}", chosen

    if key_l in ("high", "medium", "calm"):
        pool = [t for t in tracks if t.get("tempo_tier") == key_l and t.get("narration_safe")]
        if not pool:
            pool = [t for t in tracks if t.get("tempo_tier") == key_l] or tracks
        chosen = random.choice(pool)
        return f"douyin_bgm/{chosen['filename']}", chosen

    if key_l in ("fav", "favorite"):
        pool = [t for t in tracks if t.get("favorite")]
        if not pool:
            pool = [t for t in tracks if t.get("narration_safe")] or tracks
        chosen = random.choice(pool)
        return f"douyin_bgm/{chosen['filename']}", chosen

    if key_l == "vocal":
        pool = [t for t in tracks if not t.get("narration_safe")] or tracks
        chosen = random.choice(pool)
        return f"douyin_bgm/{chosen['filename']}", chosen

    # 4. Keyword / filename match
    for t in tracks:
        hay = f"{t.get('filename', '')} {t.get('title', '')} {t.get('author', '')}".lower()
        if key_l in hay:
            return f"douyin_bgm/{t['filename']}", t

    return None, None


def validate_douyin_bgm_spec(bgm_name: str) -> tuple[bool, str | None]:
    """Check whether a douyin: / douyin_bgm/ specifier resolves to an existing local track."""
    rel, _ = resolve_douyin_bgm(bgm_name)
    if rel is not None:
        return True, None
    return False, f"指定抖音 BGM {bgm_name!r} 未在 public/douyin_bgm/ 中找到匹配曲目，渲染时将回退到默认曲库"
