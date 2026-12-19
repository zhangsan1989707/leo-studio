"""EventHub Topic Evaluation API routes (`/api/evaluations/*`).

Lightweight topic evaluation & 6-dim scoring endpoints:
- GET  /api/evaluations
- POST /api/evaluations
- GET  /api/evaluations/prompt-pack
- POST /api/evaluations/import
- GET  /api/evaluations/{evaluation_id}
- POST /api/evaluations/{evaluation_id}/reevaluate
- POST /api/evaluations/{evaluation_id}/adjust
- POST /api/evaluations/{evaluation_id}/status
- POST /api/evaluations/{evaluation_id}/promote
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from aiohttp import web

from routes.common import json_err, json_ok, read_json_body
from routes.inspiration import INSPIRATION_DB_KEY
from services import events as ev

try:
    from workbench.services.inspiration.constants import DEFAULT_INSPIRATION_DB_PATH
    from workbench.services.inspiration.db import InspirationDB
    from workbench.services.inspiration.repo.evaluations import (
        TopicEvaluationRepo,
        VALID_EVAL_STATUSES,
        VALID_SOURCE_TYPES,
    )
except ModuleNotFoundError:
    from services.inspiration.constants import DEFAULT_INSPIRATION_DB_PATH
    from services.inspiration.db import InspirationDB
    from services.inspiration.repo.evaluations import (
        TopicEvaluationRepo,
        VALID_EVAL_STATUSES,
        VALID_SOURCE_TYPES,
    )

logger = logging.getLogger(__name__)


def _resolve_db(request: web.Request) -> InspirationDB:
    custom = request.app.get(INSPIRATION_DB_KEY)
    if custom is not None:
        return custom
    return InspirationDB(DEFAULT_INSPIRATION_DB_PATH)


def _is_db_initialized(db: InspirationDB) -> bool:
    return db.db_path.is_file()


def _parse_int(raw: Optional[str], default: int, *, min_v: int, max_v: int) -> int:
    if raw is None or not str(raw).strip():
        return default
    try:
        val = int(str(raw).strip())
    except ValueError:
        raise ValueError(f"参数必须为整数: {raw}")
    return max(min_v, min(max_v, val))


async def get_evaluations(request: web.Request) -> web.Response:
    db = _resolve_db(request)
    q = request.rel_url.query
    status = (q.get("status") or "").strip() or None
    source_type = (q.get("source_type") or "").strip() or None
    target_platform = (q.get("target_platform") or "").strip() or None
    account_positioning = (q.get("account_positioning") or "").strip() or None
    search = (q.get("q") or "").strip() or None
    sort_by = (q.get("sort_by") or "score").strip()
    high_only = (q.get("high_potential_only") or "").strip().lower() in ("1", "true", "yes")

    if source_type and source_type not in VALID_SOURCE_TYPES:
        return json_err(f"非法 source_type: {source_type}", 400)

    try:
        limit = _parse_int(q.get("limit"), 100, min_v=1, max_v=300)
        offset = _parse_int(q.get("offset"), 0, min_v=0, max_v=100000)
    except ValueError as exc:
        return json_err(str(exc), 400)

    if not _is_db_initialized(db):
        return json_ok({"initialized": False, "items": [], "total": 0, "summary": {}})

    try:
        data = await asyncio.to_thread(
            lambda: TopicEvaluationRepo(db).list_evaluations(
                status=status,
                source_type=source_type,
                target_platform=target_platform,
                account_positioning=account_positioning,
                high_potential_only=high_only,
                search=search,
                sort_by=sort_by,
                limit=limit,
                offset=offset,
            )
        )
        data["initialized"] = True
        return json_ok(data)
    except Exception:
        logger.exception("Failed to list topic evaluations")
        return json_err("查询选题评估列表失败", 500)


async def post_evaluation(request: web.Request) -> web.Response:
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化，请先执行数据库迁移", 409)
    try:
        body = await read_json_body(request)
    except Exception:
        return json_err("请求体必须是合法 JSON", 400)
    if not isinstance(body, dict):
        return json_err("请求体必须是 JSON 对象", 400)

    try:
        res = await asyncio.to_thread(
            lambda: TopicEvaluationRepo(db).create_or_get_evaluation(
                title=str(body.get("title") or ""),
                source_type=str(body.get("source_type") or "event_hub"),
                source_id=body.get("source_id"),
                summary=str(body.get("summary") or ""),
                source_platform=str(body.get("source_platform") or ""),
                source_url=str(body.get("source_url") or ""),
                heat_text=str(body.get("heat_text") or ""),
                account_positioning=str(body.get("account_positioning") or ""),
                content_track=str(body.get("content_track") or ""),
                target_platform=str(body.get("target_platform") or ""),
                recommended_angles=body.get("recommended_angles")
                if isinstance(body.get("recommended_angles"), list)
                else None,
                actor=str(body.get("actor") or "local_rule"),
            )
        )
        ev.emit(
            "evaluations.updated",
            {"evaluation_id": res["evaluation"]["evaluation_id"], "created": res["created"]},
        )
        return json_ok({"ok": True, **res}, status=201 if res["created"] else 200)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception:
        logger.exception("Failed to create topic evaluation")
        return json_err("创建选题评估失败", 500)


async def get_evaluation_detail(request: web.Request) -> web.Response:
    evaluation_id = request.match_info["evaluation_id"]
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化", 404)
    try:
        detail = await asyncio.to_thread(lambda: TopicEvaluationRepo(db).get_evaluation(evaluation_id))
        if detail is None:
            return json_err(f"未找到选题评估: {evaluation_id}", 404)
        return json_ok(detail)
    except Exception:
        logger.exception("Failed to load evaluation detail: %s", evaluation_id)
        return json_err("加载选题评估详情失败", 500)


async def post_evaluation_reevaluate(request: web.Request) -> web.Response:
    evaluation_id = request.match_info["evaluation_id"]
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化", 404)
    try:
        body = await read_json_body(request)
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    try:
        updated = await asyncio.to_thread(
            lambda: TopicEvaluationRepo(db).reevaluate(
                evaluation_id,
                account_positioning=body.get("account_positioning"),
                content_track=body.get("content_track"),
                target_platform=body.get("target_platform"),
                reset_human=bool(body.get("reset_human", False)),
                actor=str(body.get("actor") or "local_rule"),
            )
        )
        ev.emit("evaluations.updated", {"evaluation_id": evaluation_id, "action": "reevaluate"})
        return json_ok({"ok": True, "evaluation": updated})
    except KeyError:
        return json_err(f"未找到选题评估: {evaluation_id}", 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception:
        logger.exception("Failed to reevaluate topic: %s", evaluation_id)
        return json_err("重新评估失败", 500)


async def post_evaluation_adjust(request: web.Request) -> web.Response:
    evaluation_id = request.match_info["evaluation_id"]
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化", 404)
    try:
        body = await read_json_body(request)
    except Exception:
        return json_err("请求体必须是合法 JSON", 400)
    if not isinstance(body, dict):
        return json_err("请求体必须是 JSON 对象", 400)

    try:
        updated = await asyncio.to_thread(
            lambda: TopicEvaluationRepo(db).adjust_evaluation(
                evaluation_id,
                dimensions=body.get("dimensions") if isinstance(body.get("dimensions"), dict) else None,
                reviewer_note=body.get("reviewer_note"),
                account_positioning=body.get("account_positioning"),
                content_track=body.get("content_track"),
                target_platform=body.get("target_platform"),
                recommended_angles=body.get("recommended_angles")
                if isinstance(body.get("recommended_angles"), list)
                else None,
                actor=str(body.get("actor") or "human"),
            )
        )
        ev.emit("evaluations.updated", {"evaluation_id": evaluation_id, "action": "adjust"})
        return json_ok({"ok": True, "evaluation": updated})
    except KeyError:
        return json_err(f"未找到选题评估: {evaluation_id}", 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception:
        logger.exception("Failed to adjust evaluation: %s", evaluation_id)
        return json_err("保存人工调整失败", 500)


async def post_evaluation_status(request: web.Request) -> web.Response:
    evaluation_id = request.match_info["evaluation_id"]
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化", 404)
    try:
        body = await read_json_body(request)
    except Exception:
        return json_err("请求体必须是合法 JSON", 400)
    if not isinstance(body, dict):
        return json_err("请求体必须是 JSON 对象", 400)

    status = str(body.get("status") or "").strip()
    if status not in VALID_EVAL_STATUSES:
        return json_err(f"无效状态: {status}", 400)

    try:
        updated = await asyncio.to_thread(
            lambda: TopicEvaluationRepo(db).update_status(
                evaluation_id,
                status,
                note=body.get("note"),
                actor=str(body.get("actor") or "human"),
            )
        )
        ev.emit("evaluations.updated", {"evaluation_id": evaluation_id, "status": status})
        return json_ok({"ok": True, "evaluation": updated})
    except KeyError:
        return json_err(f"未找到选题评估: {evaluation_id}", 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception:
        logger.exception("Failed to update evaluation status: %s", evaluation_id)
        return json_err("更新评估状态失败", 500)


async def post_evaluation_promote(request: web.Request) -> web.Response:
    evaluation_id = request.match_info["evaluation_id"]
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化", 404)
    try:
        body = await read_json_body(request)
    except Exception:
        body = {}
    actor = str(body.get("actor") or "human") if isinstance(body, dict) else "human"

    try:
        res = await asyncio.to_thread(
            lambda: TopicEvaluationRepo(db).promote_to_inspiration_topic(
                evaluation_id,
                actor=actor,
            )
        )
        ev.emit("evaluations.updated", {"evaluation_id": evaluation_id, "promoted": True})
        ev.emit("inspiration.updated", {"topic_id": res["topic"]["topic_id"], "from_evaluation": evaluation_id})
        return json_ok({"ok": True, **res}, status=201 if res["created"] else 200)
    except KeyError:
        return json_err(f"未找到选题评估: {evaluation_id}", 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception:
        logger.exception("Failed to promote evaluation to inspiration topic: %s", evaluation_id)
        return json_err("沉淀至灵感中心失败", 500)


async def get_evaluations_prompt_pack(request: web.Request) -> web.Response:
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化", 409)
    q = request.rel_url.query
    ids_raw = (q.get("ids") or "").strip()
    eval_ids = [s.strip() for s in ids_raw.split(",") if s.strip()] if ids_raw else None
    status_filter = (q.get("status") or "pending").strip()
    try:
        limit = _parse_int(q.get("limit"), 15, min_v=1, max_v=50)
    except ValueError as exc:
        return json_err(str(exc), 400)

    try:
        pack = await asyncio.to_thread(
            lambda: TopicEvaluationRepo(db).export_prompt_pack(
                evaluation_ids=eval_ids,
                status_filter=status_filter,
                limit=limit,
            )
        )
        return json_ok({"ok": True, **pack})
    except Exception:
        logger.exception("Failed to export evaluation prompt pack")
        return json_err("导出外部 Agent 评估任务包失败", 500)


async def post_evaluations_import(request: web.Request) -> web.Response:
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化", 409)
    try:
        body = await read_json_body(request)
    except Exception:
        return json_err("请求体必须是合法 JSON", 400)

    try:
        res = await asyncio.to_thread(lambda: TopicEvaluationRepo(db).import_external_analyses(body))
        ev.emit("evaluations.updated", {"imported_count": res["imported_count"]})
        return json_ok({"ok": True, **res})
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception:
        logger.exception("Failed to import external evaluation analyses")
        return json_err("导入外部 Agent 评估结果失败", 500)


def setup_evaluation_routes(app: web.Application) -> None:
    app.router.add_get("/api/evaluations", get_evaluations)
    app.router.add_post("/api/evaluations", post_evaluation)
    app.router.add_get("/api/evaluations/prompt-pack", get_evaluations_prompt_pack)
    app.router.add_post("/api/evaluations/import", post_evaluations_import)
    app.router.add_get(
        r"/api/evaluations/{evaluation_id:[a-zA-Z0-9_-]+}",
        get_evaluation_detail,
    )
    app.router.add_post(
        r"/api/evaluations/{evaluation_id:[a-zA-Z0-9_-]+}/reevaluate",
        post_evaluation_reevaluate,
    )
    app.router.add_post(
        r"/api/evaluations/{evaluation_id:[a-zA-Z0-9_-]+}/adjust",
        post_evaluation_adjust,
    )
    app.router.add_post(
        r"/api/evaluations/{evaluation_id:[a-zA-Z0-9_-]+}/status",
        post_evaluation_status,
    )
    app.router.add_post(
        r"/api/evaluations/{evaluation_id:[a-zA-Z0-9_-]+}/promote",
        post_evaluation_promote,
    )
