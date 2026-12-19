"""Leo Studio 2.0 增长决策 OS 只读 API 路由（Stage 3）。

设计原则：
- 本阶段全部为只读 GET 接口，严格使用 `GrowthDB.read_conn()`，不触碰任何既有生产/发布链路。
- 所有 SQLite 查询均通过 `asyncio.to_thread` 卸载到线程池，不阻塞 aiohttp 事件循环。
"""

from __future__ import annotations

import asyncio
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from aiohttp import web

from routes.common import ROOT_DIR, json_err, json_ok, read_json_body
from services import events as ev
from services.growth.db import GrowthDB
from services.growth.repo.experiment import ExperimentRepo
from services.growth.services.closed_loop import (
    auto_bind_experiment_snapshots,
    create_controlled_experiment,
    promote_signal_action,
    run_daily_decisions_all_platforms,
    sync_and_refresh_growth_state,
    update_decision_status,
    update_opportunity_status,
)
from services.growth.services.experiment_engine import FORMAL_WIN_RATIO
from services.growth.services.experiment_lifecycle_service import (
    ExperimentLifecycleService,
    PlatformMetricPolicyError,
)
from services.growth.services.snapshot_eligibility import (
    validate_experiment_snapshot_for_binding,
)
from services.growth.services.read_model import (
    _has_experiment_lifecycle_tables,
    get_decision_snapshot_detail,
    get_growth_baselines,
    get_growth_calibration_summary,
    get_growth_decisions,
    get_growth_experiment_detail,
    get_growth_experiment_metric_policy,
    get_growth_experiment_playbook,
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

    from services.dashboard.tomorrow_planner import (
        classify_episode_for_platform,
        load_video_production_candidates,
    )

    episodes = list_all_episodes(ws_meta, slim=True)
    articles = list_all_articles(ws_meta)
    tt_articles = list_toutiao_articles_for_dashboard(ws_meta)

    ready_dy = 0
    ready_wx = 0
    ep_slugs: set[str] = set()
    for ep in episodes:
        slug = str(ep.get("dirSlug") or "")
        ep_slugs.add(slug)
        title = str(ep.get("title") or "")
        if classify_episode_for_platform(ep, "douyin")["candidateState"] == "ready":
            if not _is_dismissed("douyin", slug, title):
                ready_dy += 1
        if classify_episode_for_platform(ep, "wechat_channels")["candidateState"] == "ready":
            if not _is_dismissed("wechat_channels", slug, title):
                ready_wx += 1

    # S1.5.2: include completed + technical QC passed + unpublished video_production_tasks
    for vt in load_video_production_candidates(root_dir=repo_root, existing_episode_slugs=ep_slugs):
        if vt.get("candidateState") != "ready":
            continue
        for plat in vt.get("targetPlatforms") or []:
            if plat == "douyin" and not _is_dismissed("douyin", vt.get("slug") or "", vt.get("title") or ""):
                ready_dy += 1
            elif plat == "wechat_channels" and not _is_dismissed("wechat_channels", vt.get("slug") or "", vt.get("title") or ""):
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


class _LifecycleSchemaNotReadyError(RuntimeError):
    """Raised when S1.3.1 (0002) lifecycle tables are not yet migrated in the target DB."""


def _ensure_lifecycle_ready(db: GrowthDB) -> None:
    if not db.db_path.is_file():
        raise _LifecycleSchemaNotReadyError("增长数据库尚未初始化，无法执行实验生命周期操作")
    with db.read_conn() as conn:
        if not _has_experiment_lifecycle_tables(conn):
            raise _LifecycleSchemaNotReadyError(
                "当前数据库尚未升级至实验生命周期表结构（0002），请先在隔离或迁移完成后再执行实验写入操作"
            )


def _normalize_actor(raw: Any, default: str = "workbench_ui") -> str:
    val = str(raw or "").strip()
    return val or default


async def post_api_growth_create_experiment(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        db = _resolve_db(request)
        await asyncio.to_thread(_ensure_lifecycle_ready, db)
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
            status=str(body.get("status") or "running"),
            actor=_normalize_actor(body.get("actor"), "closed_loop_api"),
        )
        ev.emit("growth.updated", {"action": "create_experiment", "experiment_id": exp.get("experiment_id")})
        return json_ok({"ok": True, "experiment": exp}, status=201)
    except _LifecycleSchemaNotReadyError as exc:
        return json_err(str(exc), 409)
    except (ValueError, PlatformMetricPolicyError) as exc:
        return json_err(str(exc), 400)
    except sqlite3.IntegrityError as exc:
        return json_err(f"实验数据约束冲突: {exc}", 409)
    except Exception as exc:
        return json_err(f"创建受控实验失败: {exc}", 500)


# ── S1.3.2 Experiment Lifecycle API ─────────────────────────────────────────

async def get_api_growth_experiment_metric_policy(request: web.Request) -> web.Response:
    try:
        return json_ok(get_growth_experiment_metric_policy())
    except Exception as exc:
        return json_err(f"加载实验指标白名单失败: {exc}", 500)


async def get_api_growth_experiment_playbook(request: web.Request) -> web.Response:
    platform: Optional[str] = request.rel_url.query.get("platform", "all").strip() or "all"
    adoption_status: Optional[str] = request.rel_url.query.get("adoption_status", "").strip() or None
    try:
        limit = _parse_int_query(request, "limit", 100, 1, 200)
        db = _resolve_db(request)
        payload = await asyncio.to_thread(
            get_growth_experiment_playbook,
            db,
            platform=platform,
            adoption_status=adoption_status,
            limit=limit,
        )
        return json_ok(payload)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"加载实验规则库失败: {exc}", 500)


async def post_api_growth_experiments_auto_bind(request: web.Request) -> web.Response:
    """S1.3.5: 自动回填运行中实验的观测快照并返回可立即评估的实验清单。"""
    try:
        body = await read_json_body(request)
    except Exception:
        body = {}
    obs_window = str((body or {}).get("obs_window") or "t_72h").strip() or "t_72h"
    platform = (body or {}).get("platform")
    actor = str((body or {}).get("actor") or "workbench_user").strip() or "workbench_user"
    try:
        db = _resolve_db(request)
        result = await asyncio.to_thread(
            auto_bind_experiment_snapshots,
            db,
            obs_window=obs_window,
            platform=platform,
            actor=actor,
        )
        if not result.get("lifecycle_ready"):
            return json_err(
                "实验生命周期表（0002）尚未迁移，无法执行自动回填观测快照",
                409,
            )
        return json_ok(result)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"自动回填实验观测快照失败: {exc}", 500)


async def get_api_growth_experiment_detail(request: web.Request) -> web.Response:
    experiment_id = request.match_info["experiment_id"]
    try:
        db = _resolve_db(request)
        detail = await asyncio.to_thread(
            get_growth_experiment_detail, db, experiment_id=experiment_id
        )
        if detail is None:
            return json_err(f"未找到实验: {experiment_id}", 404)
        return json_ok(detail)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"加载实验详情失败: {exc}", 500)


def _run_experiment_transition(
    db: GrowthDB,
    *,
    experiment_id: str,
    action: str,
    actor: str,
    stop_reason: Optional[str] = None,
    actual_started_at: Optional[str] = None,
    actual_ended_at: Optional[str] = None,
) -> dict[str, Any]:
    _ensure_lifecycle_ready(db)
    svc = ExperimentLifecycleService(db)
    act = action.strip().lower()
    if act == "start":
        return svc.start_experiment(
            experiment_id=experiment_id,
            actor=actor,
            actual_started_at=actual_started_at,
        )
    if act == "complete":
        return svc.complete_experiment(
            experiment_id=experiment_id,
            actor=actor,
            actual_ended_at=actual_ended_at,
        )
    if act == "stop":
        return svc.stop_experiment(
            experiment_id=experiment_id,
            stop_reason=str(stop_reason or ""),
            actor=actor,
            actual_ended_at=actual_ended_at,
        )
    if act == "invalidate":
        return svc.invalidate_experiment(
            experiment_id=experiment_id,
            stop_reason=str(stop_reason or ""),
            actor=actor,
            actual_ended_at=actual_ended_at,
        )
    raise ValueError(f"不支持的实验状态流转动作 '{action}'，允许: ['start', 'complete', 'stop', 'invalidate']")


async def post_api_growth_experiment_transition(request: web.Request) -> web.Response:
    experiment_id = request.match_info["experiment_id"]
    try:
        body = await read_json_body(request)
        action = str(body.get("action") or "").strip()
        if not action:
            return json_err("缺少 action 参数", 400)
        actor = _normalize_actor(body.get("actor"))
        db = _resolve_db(request)
        exp = await asyncio.to_thread(
            _run_experiment_transition,
            db,
            experiment_id=experiment_id,
            action=action,
            actor=actor,
            stop_reason=body.get("stop_reason"),
            actual_started_at=body.get("actual_started_at"),
            actual_ended_at=body.get("actual_ended_at"),
        )
        ev.emit(
            "growth.updated",
            {"action": "experiment_transition", "experiment_id": experiment_id, "status": exp.get("status")},
        )
        return json_ok({"ok": True, "experiment": exp})
    except _LifecycleSchemaNotReadyError as exc:
        return json_err(str(exc), 409)
    except KeyError as exc:
        return json_err(str(exc), 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except sqlite3.IntegrityError as exc:
        return json_err(f"实验状态流转受数据库约束拒绝: {exc}", 409)
    except Exception as exc:
        return json_err(f"更新实验生命周期状态失败: {exc}", 500)


def _assign_experiment_sample(
    db: GrowthDB,
    *,
    experiment_id: str,
    arm: str,
    actor: str,
    platform: Optional[str] = None,
    pub_id: Optional[str] = None,
    content_id: Optional[str] = None,
    obs_snapshot_id: Optional[int] = None,
    expected_obs_window: Optional[str] = None,
    assignment_status: Optional[str] = None,
    published_at: Optional[str] = None,
    observed_at: Optional[str] = None,
    notes: Optional[str] = None,
) -> dict[str, Any]:
    _ensure_lifecycle_ready(db)
    clean_arm = arm.strip().lower()
    if clean_arm not in ("control", "treatment"):
        raise ValueError(f"arm 必须为 'control' 或 'treatment'，收到: {arm!r}")

    repo = ExperimentRepo(db)
    with db.write_tx() as conn:
        exp = repo.get_experiment(experiment_id, conn=conn)
        if exp is None:
            raise KeyError(f"Experiment not found: {experiment_id}")
        resolved_platform = (platform or "").strip().lower() or str(exp["platform"])

        clean_pub = (pub_id or "").strip() or None
        clean_content = (content_id or "").strip() or None
        if clean_pub and clean_content is None:
            pub_row = conn.execute(
                "SELECT content_id, published_at FROM content_publications WHERE pub_id = ?",
                (clean_pub,),
            ).fetchone()
            if pub_row is not None:
                clean_content = pub_row["content_id"]
                if published_at is None:
                    published_at = pub_row["published_at"]

        if obs_snapshot_id is not None:
            if isinstance(obs_snapshot_id, bool) or not isinstance(obs_snapshot_id, int):
                raise ValueError("obs_snapshot_id 必须为整数")
            if not clean_pub:
                raise ValueError("绑定观测快照时必须提供 pub_id")
            if resolved_platform != str(exp["platform"]):
                raise ValueError(
                    f"Sample platform '{resolved_platform}' does not match experiment platform '{exp['platform']}'"
                )
            validate_experiment_snapshot_for_binding(
                conn,
                exp=exp,
                pub_id=clean_pub,
                obs_snapshot_id=obs_snapshot_id,
                expected_obs_window=(expected_obs_window or "").strip() or None,
            )
            asgn = repo.assign_sample(
                experiment_id=experiment_id,
                platform=resolved_platform,
                arm=clean_arm,
                content_id=clean_content,
                pub_id=clean_pub,
                assignment_status="published",
                published_at=published_at,
                notes=notes,
                conn=conn,
            )
            asgn = repo.bind_observation_snapshot(
                assignment_id=int(asgn["assignment_id"]),
                obs_snapshot_id=obs_snapshot_id,
                observed_at=observed_at,
                expected_obs_window=(expected_obs_window or "").strip() or None,
                conn=conn,
            )
        else:
            status = (assignment_status or "").strip().lower() or ("published" if clean_pub else "enrolled")
            asgn = repo.assign_sample(
                experiment_id=experiment_id,
                platform=resolved_platform,
                arm=clean_arm,
                content_id=clean_content,
                pub_id=clean_pub,
                assignment_status=status,
                published_at=published_at,
                observed_at=observed_at,
                notes=notes,
                conn=conn,
            )

        repo.append_event(
            experiment_id=experiment_id,
            event_type="sample_assigned",
            actor=actor,
            payload={
                "assignment_id": asgn["assignment_id"],
                "arm": asgn["arm"],
                "pub_id": asgn.get("pub_id"),
                "obs_snapshot_id": asgn.get("obs_snapshot_id"),
                "assignment_status": asgn.get("assignment_status"),
            },
            conn=conn,
        )
        return asgn


async def post_api_growth_experiment_assign_sample(request: web.Request) -> web.Response:
    experiment_id = request.match_info["experiment_id"]
    try:
        body = await read_json_body(request)
        arm = str(body.get("arm") or "").strip()
        if not arm:
            return json_err("缺少 arm 参数（control / treatment）", 400)
        raw_snap = body.get("obs_snapshot_id")
        snap_id: Optional[int] = None
        if raw_snap is not None and raw_snap != "":
            if isinstance(raw_snap, bool):
                return json_err("obs_snapshot_id 必须为整数", 400)
            try:
                snap_id = int(raw_snap)
            except (TypeError, ValueError):
                return json_err("obs_snapshot_id 必须为整数", 400)

        db = _resolve_db(request)
        asgn = await asyncio.to_thread(
            _assign_experiment_sample,
            db,
            experiment_id=experiment_id,
            arm=arm,
            actor=_normalize_actor(body.get("actor")),
            platform=body.get("platform"),
            pub_id=body.get("pub_id"),
            content_id=body.get("content_id"),
            obs_snapshot_id=snap_id,
            expected_obs_window=body.get("expected_obs_window"),
            assignment_status=body.get("assignment_status"),
            published_at=body.get("published_at"),
            observed_at=body.get("observed_at"),
            notes=body.get("notes"),
        )
        ev.emit(
            "growth.updated",
            {"action": "sample_assigned", "experiment_id": experiment_id, "assignment_id": asgn["assignment_id"]},
        )
        return json_ok({"ok": True, "assignment": asgn}, status=201)
    except _LifecycleSchemaNotReadyError as exc:
        return json_err(str(exc), 409)
    except KeyError as exc:
        return json_err(str(exc), 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except sqlite3.IntegrityError as exc:
        return json_err(f"样本分配冲突（可能重复入组或跨平台受限）: {exc}", 409)
    except Exception as exc:
        return json_err(f"分配实验样本失败: {exc}", 500)


def _exclude_experiment_sample(
    db: GrowthDB,
    *,
    experiment_id: str,
    assignment_id: int,
    exclusion_reason: str,
    actor: str,
) -> dict[str, Any]:
    _ensure_lifecycle_ready(db)
    with db.read_conn() as conn:
        row = conn.execute(
            "SELECT experiment_id FROM experiment_assignments WHERE assignment_id = ?",
            (assignment_id,),
        ).fetchone()
    if row is None:
        raise KeyError(f"Assignment not found: {assignment_id}")
    if str(row["experiment_id"]) != experiment_id:
        raise ValueError(
            f"Assignment {assignment_id} belongs to experiment '{row['experiment_id']}', not '{experiment_id}'"
        )
    svc = ExperimentLifecycleService(db)
    return svc.exclude_sample(
        assignment_id=assignment_id,
        exclusion_reason=exclusion_reason,
        actor=actor,
    )


async def post_api_growth_experiment_exclude_sample(request: web.Request) -> web.Response:
    experiment_id = request.match_info["experiment_id"]
    try:
        assignment_id = int(request.match_info["assignment_id"])
    except ValueError:
        return json_err("assignment_id 必须为整数", 400)

    try:
        body = await read_json_body(request)
        reason = str(body.get("exclusion_reason") or "").strip()
        if not reason:
            return json_err("缺少 exclusion_reason（剔除原因必填）", 400)
        db = _resolve_db(request)
        asgn = await asyncio.to_thread(
            _exclude_experiment_sample,
            db,
            experiment_id=experiment_id,
            assignment_id=assignment_id,
            exclusion_reason=reason,
            actor=_normalize_actor(body.get("actor")),
        )
        ev.emit(
            "growth.updated",
            {"action": "sample_excluded", "experiment_id": experiment_id, "assignment_id": assignment_id},
        )
        return json_ok({"ok": True, "assignment": asgn})
    except _LifecycleSchemaNotReadyError as exc:
        return json_err(str(exc), 409)
    except KeyError as exc:
        return json_err(str(exc), 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except sqlite3.IntegrityError as exc:
        return json_err(f"剔除样本受数据库约束拒绝: {exc}", 409)
    except Exception as exc:
        return json_err(f"剔除实验样本失败: {exc}", 500)


def _evaluate_and_record_experiment(
    db: GrowthDB,
    *,
    experiment_id: str,
    obs_window: str,
    is_interim: bool,
    win_ratio: Any,
    actor: str,
    evaluation_id: Optional[str] = None,
    caller_metadata: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    _ensure_lifecycle_ready(db)
    eval_id = (evaluation_id or "").strip() or f"eval_{uuid.uuid4().hex[:12]}"
    svc = ExperimentLifecycleService(db)
    return svc.evaluate_and_record(
        evaluation_id=eval_id,
        experiment_id=experiment_id,
        obs_window=obs_window,
        actor=actor,
        is_interim=is_interim,
        win_ratio=win_ratio,
        caller_metadata=caller_metadata,
    )


async def post_api_growth_experiment_evaluate(request: web.Request) -> web.Response:
    experiment_id = request.match_info["experiment_id"]
    try:
        body = await read_json_body(request)
        obs_window = str(body.get("obs_window") or "").strip()
        if not obs_window:
            return json_err("缺少 obs_window 参数（如 t_72h / t_7d / latest）", 400)
        is_interim = bool(body.get("is_interim", True))
        raw_wr = body.get("win_ratio", FORMAL_WIN_RATIO)
        if raw_wr is None or raw_wr == "":
            raw_wr = FORMAL_WIN_RATIO
        db = _resolve_db(request)
        evaluation = await asyncio.to_thread(
            _evaluate_and_record_experiment,
            db,
            experiment_id=experiment_id,
            obs_window=obs_window,
            is_interim=is_interim,
            win_ratio=raw_wr,
            actor=_normalize_actor(body.get("actor")),
            evaluation_id=body.get("evaluation_id"),
            caller_metadata=body.get("caller_metadata"),
        )
        ev.emit(
            "growth.updated",
            {"action": "evaluation_recorded", "experiment_id": experiment_id, "evaluation_id": evaluation["evaluation_id"]},
        )
        return json_ok({"ok": True, "evaluation": evaluation}, status=201)
    except _LifecycleSchemaNotReadyError as exc:
        return json_err(str(exc), 409)
    except KeyError as exc:
        return json_err(str(exc), 404)
    except (ValueError, PlatformMetricPolicyError) as exc:
        return json_err(str(exc), 400)
    except sqlite3.IntegrityError as exc:
        return json_err(f"评估记录冲突（正式最终评估每个实验仅允许一条）: {exc}", 409)
    except Exception as exc:
        return json_err(f"执行实验评估失败: {exc}", 500)


def _create_experiment_conclusion(
    db: GrowthDB,
    *,
    experiment_id: str,
    evaluation_id: str,
    verdict: str,
    confidence_level: str,
    summary: str,
    recommended_action: str,
    actor: str,
    conclusion_id: Optional[str] = None,
) -> dict[str, Any]:
    _ensure_lifecycle_ready(db)
    conc_id = (conclusion_id or "").strip() or f"conc_{uuid.uuid4().hex[:12]}"
    clean_verdict = verdict.strip().lower()
    if clean_verdict not in ("treatment_wins", "control_wins", "inconclusive", "invalid"):
        raise ValueError(
            f"Invalid verdict '{verdict}'; allowed: ['treatment_wins', 'control_wins', 'inconclusive', 'invalid']"
        )
    clean_conf = confidence_level.strip().lower()
    if clean_conf not in ("low", "medium", "high"):
        raise ValueError(f"Invalid confidence_level '{confidence_level}'; allowed: ['low', 'medium', 'high']")
    if not summary.strip():
        raise ValueError("summary 不能为空")
    if not recommended_action.strip():
        raise ValueError("recommended_action 不能为空")

    svc = ExperimentLifecycleService(db)
    return svc.create_conclusion(
        conclusion_id=conc_id,
        experiment_id=experiment_id,
        evaluation_id=evaluation_id.strip(),
        verdict=clean_verdict,
        confidence_level=clean_conf,
        summary=summary.strip(),
        recommended_action=recommended_action.strip(),
        actor=actor,
    )


async def post_api_growth_experiment_create_conclusion(request: web.Request) -> web.Response:
    experiment_id = request.match_info["experiment_id"]
    try:
        body = await read_json_body(request)
        evaluation_id = str(body.get("evaluation_id") or "").strip()
        if not evaluation_id:
            return json_err("缺少 evaluation_id 参数", 400)
        db = _resolve_db(request)
        conc = await asyncio.to_thread(
            _create_experiment_conclusion,
            db,
            experiment_id=experiment_id,
            evaluation_id=evaluation_id,
            verdict=str(body.get("verdict") or ""),
            confidence_level=str(body.get("confidence_level") or "medium"),
            summary=str(body.get("summary") or ""),
            recommended_action=str(body.get("recommended_action") or ""),
            actor=_normalize_actor(body.get("actor")),
            conclusion_id=body.get("conclusion_id"),
        )
        ev.emit(
            "growth.updated",
            {"action": "conclusion_created", "experiment_id": experiment_id, "conclusion_id": conc["conclusion_id"]},
        )
        return json_ok({"ok": True, "conclusion": conc}, status=201)
    except _LifecycleSchemaNotReadyError as exc:
        return json_err(str(exc), 409)
    except KeyError as exc:
        return json_err(str(exc), 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except sqlite3.IntegrityError as exc:
        return json_err(f"创建实验结论受约束拒绝（可能已存在结论或跨实验引用）: {exc}", 409)
    except Exception as exc:
        return json_err(f"创建实验结论失败: {exc}", 500)


def _transition_conclusion_adoption(
    db: GrowthDB,
    *,
    conclusion_id: str,
    action: str,
    actor: str,
    decision: Optional[str] = None,
) -> dict[str, Any]:
    _ensure_lifecycle_ready(db)
    svc = ExperimentLifecycleService(db)
    act = action.strip().lower()
    if act == "review":
        dec = str(decision or "").strip().lower()
        if dec not in ("approved", "rejected"):
            raise ValueError("review 动作必须提供 decision='approved' 或 'rejected'")
        return svc.review_conclusion(
            conclusion_id=conclusion_id,
            decision=dec,
            reviewed_by=actor,
        )
    if act == "apply":
        return svc.apply_conclusion(
            conclusion_id=conclusion_id,
            applied_by=actor,
        )
    if act == "supersede":
        return svc.supersede_conclusion(
            conclusion_id=conclusion_id,
            superseded_by=actor,
        )
    raise ValueError(f"不支持的采纳动作 '{action}'，允许: ['review', 'apply', 'supersede']")


async def post_api_growth_conclusion_adoption(request: web.Request) -> web.Response:
    conclusion_id = request.match_info["conclusion_id"]
    try:
        body = await read_json_body(request)
        action = str(body.get("action") or "").strip()
        if not action:
            return json_err("缺少 action 参数（review / apply / supersede）", 400)
        actor = str(body.get("actor") or "").strip()
        if not actor:
            return json_err("缺少 actor 参数（审批/执行/替代责任人必填）", 400)
        db = _resolve_db(request)
        conc = await asyncio.to_thread(
            _transition_conclusion_adoption,
            db,
            conclusion_id=conclusion_id,
            action=action,
            actor=actor,
            decision=body.get("decision"),
        )
        ev.emit(
            "growth.updated",
            {
                "action": f"conclusion_{action.lower()}",
                "conclusion_id": conclusion_id,
                "experiment_id": conc.get("experiment_id"),
                "adoption_status": conc.get("adoption_status"),
            },
        )
        return json_ok({"ok": True, "conclusion": conc})
    except _LifecycleSchemaNotReadyError as exc:
        return json_err(str(exc), 409)
    except KeyError as exc:
        return json_err(str(exc), 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except sqlite3.IntegrityError as exc:
        return json_err(f"结论采纳状态流转受数据库约束拒绝: {exc}", 409)
    except Exception as exc:
        return json_err(f"更新结论采纳状态失败: {exc}", 500)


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

    # S1.3.2 / S1.3.3 / S1.3.5 Experiment Lifecycle, Playbook & Auto-Bind API (register static routes before /{experiment_id})
    app.router.add_get("/api/growth/experiments/metric-policy", get_api_growth_experiment_metric_policy)
    app.router.add_get("/api/growth/experiments/playbook", get_api_growth_experiment_playbook)
    app.router.add_post("/api/growth/experiments/auto-bind", post_api_growth_experiments_auto_bind)
    app.router.add_get(
        r"/api/growth/experiments/{experiment_id:[a-zA-Z0-9_-]+}",
        get_api_growth_experiment_detail,
    )
    app.router.add_post(
        r"/api/growth/experiments/{experiment_id:[a-zA-Z0-9_-]+}/transition",
        post_api_growth_experiment_transition,
    )
    app.router.add_post(
        r"/api/growth/experiments/{experiment_id:[a-zA-Z0-9_-]+}/samples",
        post_api_growth_experiment_assign_sample,
    )
    app.router.add_post(
        r"/api/growth/experiments/{experiment_id:[a-zA-Z0-9_-]+}/samples/{assignment_id:[0-9]+}/exclude",
        post_api_growth_experiment_exclude_sample,
    )
    app.router.add_post(
        r"/api/growth/experiments/{experiment_id:[a-zA-Z0-9_-]+}/evaluate",
        post_api_growth_experiment_evaluate,
    )
    app.router.add_post(
        r"/api/growth/experiments/{experiment_id:[a-zA-Z0-9_-]+}/conclusions",
        post_api_growth_experiment_create_conclusion,
    )
    app.router.add_post(
        r"/api/growth/conclusions/{conclusion_id:[a-zA-Z0-9_-]+}/adoption",
        post_api_growth_conclusion_adoption,
    )
