"""Leo Studio 2.0 增长决策 OS 只读 API 路由（Stage 3）。

设计原则：
- 本阶段全部为只读 GET 接口，严格使用 `GrowthDB.read_conn()`，不触碰任何既有生产/发布链路。
- 所有 SQLite 查询均通过 `asyncio.to_thread` 卸载到线程池，不阻塞 aiohttp 事件循环。
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Optional

from aiohttp import web

from routes.common import ROOT_DIR, json_err, json_ok
from services.growth.db import GrowthDB
from services.growth.services.read_model import (
    get_decision_snapshot_detail,
    get_growth_baselines,
    get_growth_calibration_summary,
    get_growth_decisions,
    get_growth_overview,
    get_growth_signals_and_opportunities,
    get_growth_tracks_and_experiments,
)

DEFAULT_GROWTH_DB_PATH = ROOT_DIR / "data" / "growth.sqlite3"
DEFAULT_GROWTH_BACKUP_ROOT = ROOT_DIR / "data" / "backups"

GROWTH_DB_KEY: web.AppKey[GrowthDB] = web.AppKey("growth_db", GrowthDB)
GROWTH_BACKUP_ROOT_KEY: web.AppKey[Path] = web.AppKey("growth_backup_root", Path)
GROWTH_REPO_ROOT_KEY: web.AppKey[Path] = web.AppKey("growth_repo_root", Path)


def _resolve_db(request: web.Request) -> GrowthDB:
    custom = request.app.get(GROWTH_DB_KEY)
    if custom is not None and hasattr(custom, "read_conn"):
        return custom
    return GrowthDB(DEFAULT_GROWTH_DB_PATH)


def _resolve_backup_root(request: web.Request) -> Path:
    custom = request.app.get(GROWTH_BACKUP_ROOT_KEY)
    if custom is not None:
        return Path(custom)
    return DEFAULT_GROWTH_BACKUP_ROOT


def _resolve_repo_root(request: web.Request) -> Path:
    custom = request.app.get(GROWTH_REPO_ROOT_KEY)
    if custom is not None:
        return Path(custom)
    return ROOT_DIR


def _parse_int_query(request: web.Request, key: str, default: int, min_v: int, max_v: int) -> int:
    raw = request.rel_url.query.get(key)
    if raw is None or not raw.strip():
        return default
    try:
        val = int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid integer parameter '{key}': {raw}") from exc
    return max(min_v, min(val, max_v))


async def get_api_growth_overview(request: web.Request) -> web.Response:
    platform: Optional[str] = request.rel_url.query.get("platform", "all").strip() or "all"
    try:
        db = _resolve_db(request)
        backup_root = _resolve_backup_root(request)
        payload = await asyncio.to_thread(
            get_growth_overview, db, platform=platform, backup_root=backup_root
        )
        return json_ok(payload)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"加载增长总览失败: {exc}", 500)


async def get_api_growth_decisions(request: web.Request) -> web.Response:
    platform: Optional[str] = request.rel_url.query.get("platform", "all").strip() or "all"
    verify = request.rel_url.query.get("verify", "1").strip() not in ("0", "false", "False")
    try:
        limit = _parse_int_query(request, "limit", 20, 1, 100)
        db = _resolve_db(request)
        payload = await asyncio.to_thread(
            get_growth_decisions,
            db,
            platform=platform,
            limit=limit,
            verify_snapshots=verify,
        )
        return json_ok(payload)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"加载动态发布决策失败: {exc}", 500)


async def get_api_growth_snapshot(request: web.Request) -> web.Response:
    sha = request.match_info["snapshot_sha256"]
    try:
        db = _resolve_db(request)
        detail = await asyncio.to_thread(
            get_decision_snapshot_detail, db, snapshot_sha256=sha
        )
        if detail is None:
            return json_err("未找到对应的不可变决策输入快照", 404)
        return json_ok(detail)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"读取决策快照失败: {exc}", 500)


async def get_api_growth_baselines(request: web.Request) -> web.Response:
    platform: Optional[str] = request.rel_url.query.get("platform", "all").strip() or "all"
    try:
        limit = _parse_int_query(request, "limit", 100, 1, 200)
        db = _resolve_db(request)
        payload = await asyncio.to_thread(
            get_growth_baselines, db, platform=platform, limit=limit
        )
        return json_ok(payload)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"加载 5 维平台基线失败: {exc}", 500)


async def get_api_growth_signals(request: web.Request) -> web.Response:
    platform: Optional[str] = request.rel_url.query.get("platform", "all").strip() or "all"
    try:
        limit = _parse_int_query(request, "limit", 50, 1, 150)
        db = _resolve_db(request)
        payload = await asyncio.to_thread(
            get_growth_signals_and_opportunities, db, platform=platform, limit=limit
        )
        return json_ok(payload)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"加载市场信号与机会失败: {exc}", 500)


async def get_api_growth_tracks_experiments(request: web.Request) -> web.Response:
    platform: Optional[str] = request.rel_url.query.get("platform", "all").strip() or "all"
    try:
        db = _resolve_db(request)
        payload = await asyncio.to_thread(
            get_growth_tracks_and_experiments, db, platform=platform
        )
        return json_ok(payload)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"加载赛道与实验状态失败: {exc}", 500)


async def get_api_growth_calibration(request: web.Request) -> web.Response:
    try:
        db = _resolve_db(request)
        repo_root = _resolve_repo_root(request)
        payload = await asyncio.to_thread(
            get_growth_calibration_summary, db, repo_root=repo_root
        )
        return json_ok(payload)
    except Exception as exc:
        return json_err(f"运行干净校准审计失败: {exc}", 500)


def setup_growth_routes(app: web.Application) -> None:
    app.router.add_get("/api/growth/overview", get_api_growth_overview)
    app.router.add_get("/api/growth/decisions", get_api_growth_decisions)
    app.router.add_get(
        r"/api/growth/snapshots/{snapshot_sha256:[a-fA-F0-9]{64}}",
        get_api_growth_snapshot,
    )
    app.router.add_get("/api/growth/baselines", get_api_growth_baselines)
    app.router.add_get("/api/growth/signals", get_api_growth_signals)
    app.router.add_get("/api/growth/tracks-experiments", get_api_growth_tracks_experiments)
    app.router.add_get("/api/growth/calibration", get_api_growth_calibration)
