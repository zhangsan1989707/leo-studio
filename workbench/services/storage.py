"""工作台元数据原子持久化与 out/ 输出目录归档管理服务。"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
EPISODES_DIR = ROOT_DIR / "episodes"
OUT_DIR = ROOT_DIR / "out"
DOCU_ENGINE_DIR = ROOT_DIR / "engines" / "knowledge-video"
DOCU_EPISODES_DIR = DOCU_ENGINE_DIR / "episodes"
DOCU_OUT_DIR = OUT_DIR
LEGACY_DOCU_OUT_DIR = DOCU_ENGINE_DIR / "out"
META_FILE = EPISODES_DIR / "workspace_meta.json"
PUBLISHED_ROOT = OUT_DIR / "已发布"
ARCHIVED_ROOT = OUT_DIR / "归档"

_META_LOCK = threading.Lock()


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _load_workspace_meta_unlocked() -> dict[str, Any]:
    if not META_FILE.exists():
        return {"version": 2, "episodes": {}, "articles": {}, "customIdeas": []}
    try:
        data = json.loads(META_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"version": 2, "episodes": {}, "articles": {}, "customIdeas": []}
        data["version"] = max(2, int(data.get("version") or 1))
        data.setdefault("episodes", {})
        data.setdefault("articles", {})
        data.setdefault("customIdeas", [])
        return data
    except Exception:
        return {"version": 2, "episodes": {}, "articles": {}, "customIdeas": []}


def load_workspace_meta() -> dict[str, Any]:
    with _META_LOCK:
        return _load_workspace_meta_unlocked()


def save_workspace_meta(data: dict[str, Any]) -> None:
    with _META_LOCK:
        atomic_write_json(META_FILE, data)


def update_workspace_meta(mutator: Callable[[dict[str, Any]], Any]) -> tuple[dict[str, Any], Any]:
    """在 _META_LOCK 保护下原子完成读-改-写，避免并发请求互相覆盖。"""
    with _META_LOCK:
        ws_meta = _load_workspace_meta_unlocked()
        result = mutator(ws_meta)
        atomic_write_json(META_FILE, ws_meta)
        return ws_meta, result


def resolve_out_dir(slug: str) -> tuple[Path, bool, bool, str]:
    """
    统一解析剧集输出目录，兼容 4 种状态：
    1. out/<slug>（待发布活跃目录）
    2. out/已发布/<slug>-已发布（标准已发布归档目录）
    3. out/<slug>-已发布（外层散落旧目录）
    4. out/归档/<slug>*（废弃/撞题归档目录）
    返回 (resolved_dir, is_published_dir, has_duplicate_dirs, bucket)
    """
    if not slug or ".." in slug or "/" in slug or "\\" in slug:
        raise ValueError(f"非法的剧集 slug: {slug!r}")
    std_dir = OUT_DIR / slug
    nested_pub_dir = PUBLISHED_ROOT / f"{slug}-已发布"
    nested_pub_plain = PUBLISHED_ROOT / slug
    flat_pub_dir = OUT_DIR / f"{slug}-已发布"

    arch_match: Path | None = None
    if ARCHIVED_ROOT.is_dir():
        for cand in sorted(ARCHIVED_ROOT.iterdir()):
            if cand.is_dir() and (cand.name == slug or cand.name.startswith(f"{slug}-")):
                arch_match = cand
                break

    pub_candidates = [d for d in (nested_pub_dir, nested_pub_plain, flat_pub_dir) if d.is_dir()]
    std_exists = std_dir.is_dir()

    if std_exists and pub_candidates:
        pub_dir = pub_candidates[0]
        std_final = std_dir / f"{slug}_final.mp4"
        pub_final = pub_dir / f"{slug}_final.mp4"
        std_m = std_final.stat().st_mtime if std_final.exists() else std_dir.stat().st_mtime
        pub_m = pub_final.stat().st_mtime if pub_final.exists() else pub_dir.stat().st_mtime
        if std_m >= pub_m:
            return std_dir, True, True, "published"
        return pub_dir, True, True, "published"
    if pub_candidates:
        return pub_candidates[0], True, len(pub_candidates) > 1, "published"
    if arch_match is not None:
        return arch_match, False, False, "archived"
    legacy_docu_dir = LEGACY_DOCU_OUT_DIR / slug
    if not std_exists and legacy_docu_dir.is_dir():
        return legacy_docu_dir, False, False, "pending"
    return std_dir, False, False, "pending"


def organize_out_directories() -> dict[str, Any]:
    """一键整理 out/ 目录：将散落在外层的 *-已发布 移入 out/已发布/，误放的 *-待发布 移回 out/<slug>。"""
    PUBLISHED_ROOT.mkdir(parents=True, exist_ok=True)
    ARCHIVED_ROOT.mkdir(parents=True, exist_ok=True)
    moved: list[dict[str, str]] = []
    skipped: list[str] = []

    for d in sorted(OUT_DIR.iterdir()):
        if not d.is_dir() or d.name in ("已发布", "归档"):
            continue
        if d.name.endswith("-已发布"):
            target = PUBLISHED_ROOT / d.name
            if not target.exists():
                shutil.move(str(d), str(target))
                moved.append({"from": f"out/{d.name}", "to": f"out/已发布/{target.name}"})
            else:
                skipped.append(f"out/{d.name}（目标已存在）")
        elif d.name.endswith("-归档") or d.name.endswith("-撞题归档"):
            target = ARCHIVED_ROOT / d.name
            if not target.exists():
                shutil.move(str(d), str(target))
                moved.append({"from": f"out/{d.name}", "to": f"out/归档/{target.name}"})
            else:
                skipped.append(f"out/{d.name}（目标已存在）")

    for d in sorted(PUBLISHED_ROOT.iterdir()):
        if not d.is_dir():
            continue
        if d.name.endswith("-待发布"):
            clean_slug = d.name[:-4]
            target = OUT_DIR / clean_slug
            if not target.exists():
                shutil.move(str(d), str(target))
                moved.append({"from": f"out/已发布/{d.name}", "to": f"out/{target.name}"})
            else:
                skipped.append(f"out/已发布/{d.name}（目标已存在）")

    return {"moved": moved, "skipped": skipped, "movedCount": len(moved)}
