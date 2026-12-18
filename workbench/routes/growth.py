"""Leo Studio 2.0 增长决策 OS 只读 API 路由（Stage 3）。

设计原则：
- 本阶段全部为只读 GET 接口，严格使用 `GrowthDB.read_conn()`，不触碰任何既有生产/发布链路。
- 所有 SQLite 查询均通过 `asyncio.to_thread` 卸载到线程池，不阻塞 aiohttp 事件循环。
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Optional

from datetime import datetime, timedelta, timezone

from aiohttp import web

from routes.common import ROOT_DIR, json_err, json_ok, read_json_body
from services import events as ev
from services.growth.db import GrowthDB
from services.growth.services.closed_loop import (
    create_controlled_experiment,
    promote_signal_action,
    run_daily_decisions_all_platforms,
    sync_and_refresh_growth_state,
    update_decision_status,
    update_opportunity_status,
)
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
_BJT_TZ = timezone(timedelta(hours=8))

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


def _compute_ready_capacity_by_platform(repo_root: Path) -> Optional[dict[str, int]]:
    """读取工作台四平台实时可发布就绪产能，口径与今日总控台 brief.py 保持一致。"""
    if repo_root.resolve() != ROOT_DIR.resolve():
        return None
    from services.dashboard.store import (
        list_all_articles,
        list_all_episodes,
        list_toutiao_articles_for_dashboard,
        load_workspace_meta,
    )

    ws_meta = load_workspace_meta()
    dismissed_recs = ws_meta.get("dismissedRecommendations") or []
    if not isinstance(dismissed_recs, list):
        dismissed_recs = []

    def _is_dismissed(plat: str, slug: str = "", title: str = "") -> bool:
        s_norm = (slug or "").strip()
        t_norm = (title or "").strip()
        for d in dismissed_recs:
            if not isinstance(d, dict):
                continue
            dp = str(d.get("platform") or "").strip()
            if dp and dp != plat:
                continue
            ds = str(d.get("slug") or "").strip()
            dt = str(d.get("title") or "").strip()
            if s_norm and ds and s_norm == ds:
                return True
            if t_norm and dt and not ds and t_norm == dt:
                return True
        return False

    episodes = list_all_episodes(ws_meta, slim=True)
    articles = list_all_articles(ws_meta)
    tt_articles = list_toutiao_articles_for_dashboard(ws_meta)

    ready_dy = 0
    ready_wx = 0
    for ep in episodes:
        slug = str(ep.get("dirSlug") or "")
        title = str(ep.get("title") or "")
        render = ep.get("render") or {}
        if not bool(render.get("hasFinal")):
            continue
        if render.get("outBucket") in ("published", "archived"):
            continue
        meta = ep.get("meta") or {}
        plats_meta = meta.get("platforms") or {}
        targets = ep.get("targetPlatforms") or []
        primary = ep.get("primaryPlatform")

        if (primary == "douyin" or "douyin" in targets) and not (plats_meta.get("douyin") or {}).get("published"):
            if not _is_dismissed("douyin", slug, title):
                ready_dy += 1
        if (primary == "wechat" or "wechat" in targets) and not (plats_meta.get("wechat") or {}).get("published"):
            if not _is_dismissed("wechat_channels", slug, title):
                ready_wx += 1

    ready_mp = 0
    for art in articles:
        am = art.get("meta") or {}
        st = str(am.get("status") or "draft")
        if st in ("published", "archived"):
            continue
        if _is_dismissed("wechat_mp", str(art.get("slug") or ""), str(art.get("title") or "")):
            continue
        build = art.get("build") or {}
        if st == "draft_pushed" or bool(build.get("hasHtml")):
            ready_mp += 1

    ready_tt = 0
    for art in tt_articles:
        tm = art.get("meta") or {}
        st = str(tm.get("status") or "draft")
        if st in ("published", "archived"):
            continue
        if _is_dismissed("toutiao", str(art.get("slug") or ""), str(art.get("title") or "")):
            continue
        if bool(art.get("hasBundle")):
            ready_tt += 1

    return {
        "douyin": ready_dy,
        "wechat_channels": ready_wx,
        "wechat_mp": ready_mp,
        "toutiao": ready_tt,
    }


def _parse_capacity_override(raw: Any) -> Optional[dict[str, int]]:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("available_capacity_by_platform 必须为 {platform: non_negative_int} 对象")
    out: dict[str, int] = {}
    for k, v in raw.items():
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise ValueError(f"available_capacity_by_platform['{k}'] 必须为非负整数")
        out[str(k)] = v
    return out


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


async def post_api_growth_sync(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        as_of_date = str(body.get("as_of_date") or "").strip() or None
        db = _resolve_db(request)
        repo_root = _resolve_repo_root(request)
        res = await asyncio.to_thread(
            sync_and_refresh_growth_state,
            db,
            repo_root=repo_root,
            as_of_date=as_of_date,
        )
        ev.emit("growth.updated", {"action": "sync", "as_of_date": res.get("as_of_date")})
        return json_ok({"ok": True, **res})
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"同步增长快照与基线失败: {exc}", 500)


async def post_api_growth_generate_decisions(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        decision_date = (
            str(body.get("decision_date") or "").strip()
            or datetime.now(_BJT_TZ).strftime("%Y-%m-%d")
        )
        platforms = body.get("platforms")
        if platforms is not None and not isinstance(platforms, list):
            return json_err("platforms 必须为字符串数组", 400)
        cap_map = _parse_capacity_override(body.get("available_capacity_by_platform"))
        enforce_ready = bool(body.get("enforce_ready_capacity", True))
        if cap_map is None and enforce_ready:
            repo_root = _resolve_repo_root(request)
            cap_map = await asyncio.to_thread(_compute_ready_capacity_by_platform, repo_root)
        force_regen = bool(body.get("force_regenerate_proposed", False))
        db = _resolve_db(request)
        res = await asyncio.to_thread(
            run_daily_decisions_all_platforms,
            db,
            decision_date=decision_date,
            platforms=platforms,
            resource_constraints=body.get("resource_constraints"),
            available_capacity_by_platform=cap_map,
            force_regenerate_proposed=force_regen,
        )
        ev.emit("growth.updated", {"action": "generate_decisions", "decision_date": decision_date})
        return json_ok({"ok": True, "available_capacity_by_platform": cap_map, **res}, status=201)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"生成动态发布决策失败: {exc}", 500)


async def put_api_growth_decision_status(request: web.Request) -> web.Response:
    decision_id = request.match_info["decision_id"]
    try:
        body = await read_json_body(request)
        status = str(body.get("status") or "").strip()
        if not status:
            return json_err("缺少 status 参数", 400)
        db = _resolve_db(request)
        updated = await asyncio.to_thread(
            update_decision_status, db, decision_id=decision_id, status=status
        )
        ev.emit("growth.updated", {"action": "decision_status", "decision_id": decision_id, "status": status})
        return json_ok({"ok": True, "decision": updated})
    except KeyError as exc:
        return json_err(str(exc), 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"更新决策状态失败: {exc}", 500)


async def post_api_growth_promote_opportunity(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        signal_ids = body.get("signal_ids")
        if not isinstance(signal_ids, list) or not signal_ids:
            return json_err("signal_ids 必须为非空数组", 400)
        db = _resolve_db(request)
        opp = await asyncio.to_thread(
            promote_signal_action,
            db,
            signal_ids=signal_ids,
            title=str(body.get("title") or ""),
            target_platform=body.get("target_platform"),
            angle_summary=body.get("angle_summary"),
            demand_score=float(body.get("demand_score", 75.0)),
            competition_score=float(body.get("competition_score", 40.0)),
            intent_type=str(body.get("intent_type") or "curiosity"),
            expires_at=body.get("expires_at"),
        )
        ev.emit("growth.updated", {"action": "promote_opportunity", "opportunity_id": opp.get("opportunity_id")})
        return json_ok({"ok": True, "opportunity": opp}, status=201)
    except KeyError as exc:
        return json_err(str(exc), 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"信号晋升机会失败: {exc}", 500)


async def put_api_growth_opportunity_status(request: web.Request) -> web.Response:
    opportunity_id = request.match_info["opportunity_id"]
    try:
        body = await read_json_body(request)
        status = str(body.get("status") or "").strip()
        if not status:
            return json_err("缺少 status 参数", 400)
        db = _resolve_db(request)
        updated = await asyncio.to_thread(
            update_opportunity_status, db, opportunity_id=opportunity_id, status=status
        )
        ev.emit("growth.updated", {"action": "opportunity_status", "opportunity_id": opportunity_id, "status": status})
        return json_ok({"ok": True, "opportunity": updated})
    except KeyError as exc:
        return json_err(str(exc), 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"更新机会状态失败: {exc}", 500)


async def post_api_growth_create_experiment(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        db = _resolve_db(request)
        exp = await asyncio.to_thread(
            create_controlled_experiment,
            db,
            name=str(body.get("name") or ""),
            platform=str(body.get("platform") or ""),
            variable_name=str(body.get("variable_name") or ""),
            primary_metric=str(body.get("primary_metric") or "views"),
            hypothesis=body.get("hypothesis"),
            control_desc=body.get("control_desc"),
            treatment_desc=body.get("treatment_desc"),
            start_at=body.get("start_at"),
            end_at=body.get("end_at"),
            min_sample_per_arm=int(body.get("min_sample_per_arm", 5)),
        )
        ev.emit("growth.updated", {"action": "create_experiment", "experiment_id": exp.get("experiment_id")})
        return json_ok({"ok": True, "experiment": exp}, status=201)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"创建受控实验失败: {exc}", 500)


def setup_growth_routes(app: web.Application) -> None:
    # Read-only GET endpoints (Stage 3)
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

    # Controlled write endpoints (Stage 4)
    app.router.add_post("/api/growth/actions/sync", post_api_growth_sync)
    app.router.add_post("/api/growth/actions/generate-decisions", post_api_growth_generate_decisions)
    app.router.add_put(r"/api/growth/decisions/{decision_id:[a-zA-Z0-9_-]+}/status", put_api_growth_decision_status)
    app.router.add_post("/api/growth/opportunities/promote", post_api_growth_promote_opportunity)
    app.router.add_put(r"/api/growth/opportunities/{opportunity_id:[a-zA-Z0-9_-]+}/status", put_api_growth_opportunity_status)
    app.router.add_post("/api/growth/experiments", post_api_growth_create_experiment)
