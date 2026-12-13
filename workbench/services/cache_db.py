"""基于标准库 sqlite3 (WAL 模式) 的持久化摘要缓存。

服务重启后首屏 /api/overview 直接从 L2 SQLite 命中（<15ms），无需重新扫描解析 126+ 剧集脚本或加载 numpy/pipeline。
"""

from __future__ import annotations

import json
import sqlite3
import sys
import threading
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent.parent / ".run" / "summary_cache.sqlite3"
_LOCK = threading.Lock()
_CONN: sqlite3.Connection | None = None


def _conn() -> sqlite3.Connection:
    global _CONN
    if _CONN is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS summary_cache (
                cache_id TEXT PRIMARY KEY,
                cache_key TEXT NOT NULL,
                payload TEXT NOT NULL
            )
            """
        )
        c.commit()
        _CONN = c
    return _CONN


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def get_cached(cache_id: str, key_str: str) -> dict[str, Any] | None:
    try:
        with _LOCK:
            row = _conn().execute(
                "SELECT cache_key, payload FROM summary_cache WHERE cache_id = ?",
                (cache_id,),
            ).fetchone()
        if row and row[0] == key_str:
            return json.loads(row[1])
    except Exception as exc:
        print(f"[cache_db] get_cached 异常 ({cache_id}): {exc}", file=sys.stderr)
    return None


def put_cached(cache_id: str, key_str: str, payload: dict[str, Any]) -> None:
    try:
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        with _LOCK:
            c = _conn()
            c.execute(
                "INSERT OR REPLACE INTO summary_cache (cache_id, cache_key, payload) VALUES (?, ?, ?)",
                (cache_id, key_str, raw),
            )
            c.commit()
    except Exception as exc:
        print(f"[cache_db] put_cached 异常 ({cache_id}): {exc}", file=sys.stderr)


def invalidate(slug: str | None = None) -> None:
    try:
        with _LOCK:
            c = _conn()
            if not slug:
                c.execute("DELETE FROM summary_cache")
            else:
                escaped = _escape_like(slug)
                c.execute(
                    "DELETE FROM summary_cache WHERE cache_id LIKE ? ESCAPE '\\'",
                    (f"%/{escaped}/%",),
                )
            c.commit()
    except Exception as exc:
        print(f"[cache_db] invalidate 异常 ({slug}): {exc}", file=sys.stderr)
