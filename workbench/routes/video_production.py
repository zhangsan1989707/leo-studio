"""S1.4.1 Video Production MVP API routes."""

from __future__ import annotations

import asyncio
import logging
import threading
from pathlib import Path

from aiohttp import web

from routes.common import ROOT_DIR, json_err, json_ok, read_json_body, safe_under, serve_media_file
from services import events as ev
from services.inspiration.db import InspirationDB
from services.video_production import (
    archive_existing_output,
    create_video_task,
    execute_production_task,
    get_video_task_detail,
    get_video_tasks_db,
    list_video_tasks,
    update_content_quality,
    update_publishing_status,
)

logger = logging.getLogger(__name__)

VIDEO_TASKS_DB_KEY: web.AppKey[InspirationDB] = web.AppKey("video_tasks_db", InspirationDB)
VIDEO_TASKS_ROOT_KEY: web.AppKey[Path] = web.AppKey("video_tasks_root", Path)


def _resolve_db(request: web.Request) -> InspirationDB:
    custom = request.app.get(VIDEO_TASKS_DB_KEY)
    return custom if custom is not None else get_video_tasks_db()


def _resolve_root(request: web.Request) -> Path:
    custom = request.app.get(VIDEO_TASKS_ROOT_KEY)
    return Path(custom) if custom is not None else ROOT_DIR


async def get_video_tasks(request: web.Request) -> web.Response:
    db = _resolve_db(request)
    try:
        data = await asyncio.to_thread(lambda: list_video_tasks(db))
        return json_ok(data)
    except Exception:
        logger.exception("Failed to list video production tasks")
        return json_err("加载视频生产任务失败", 500)


async def post_video_task(request: web.Request) -> web.Response:
    db = _resolve_db(request)
    root = _resolve_root(request)
    if not db.db_path.is_file():
        return json_err("灵感库/任务库尚未初始化，请先显式初始化", 409)
    try:
        body = await read_json_body(request)
    except Exception:
        return json_err("请求体必须是合法 JSON", 400)

    try:
        task = await asyncio.to_thread(
            lambda: create_video_task(
                db,
                slug=str(body.get("slug") or ""),
                title=str(body.get("title") or ""),
                engine_type=str(body.get("engine_type") or "cinematic_v3"),
                target_platform=str(body.get("target_platform") or "wechat_channels"),
                source_type=str(body.get("source_type") or "manual"),
                source_ref_id=body.get("source_ref_id"),
                source_article_slug=body.get("source_article_slug"),
                topic_id=body.get("topic_id"),
                script_rel_path=body.get("script_rel_path"),
                config=body.get("config") if isinstance(body.get("config"), dict) else {},
                repo_root=root,
            )
        )
        ev.emit("video_tasks.updated", {"task_id": task["task_id"]})
        return json_ok({"ok": True, "task": task}, status=201)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception:
        logger.exception("Failed to create video production task")
        return json_err("创建视频生产任务失败", 500)


async def get_video_task(request: web.Request) -> web.Response:
    task_id = request.match_info["task_id"]
    db = _resolve_db(request)
    try:
        detail = await asyncio.to_thread(lambda: get_video_task_detail(db, task_id))
        if detail is None:
            return json_err(f"未找到视频生产任务: {task_id}", 404)
        return json_ok(detail)
    except Exception:
        logger.exception("Failed to load video task detail: %s", task_id)
        return json_err("加载视频生产任务详情失败", 500)


async def post_video_task_run(request: web.Request) -> web.Response:
    task_id = request.match_info["task_id"]
    db = _resolve_db(request)
    root = _resolve_root(request)
    detail = await asyncio.to_thread(lambda: get_video_task_detail(db, task_id))
    if detail is None:
        return json_err(f"未找到视频生产任务: {task_id}", 404)

    try:
        body = await read_json_body(request)
    except Exception:
        body = {}
    sync = bool(body.get("sync", False))

    if sync:
        try:
            res = await asyncio.to_thread(lambda: execute_production_task(db, task_id, repo_root=root))
            ev.emit("video_tasks.updated", {"task_id": task_id})
            return json_ok(res, status=200 if res.get("ok") else 500)
        except Exception:
            logger.exception("Failed to execute video task: %s", task_id)
            return json_err("执行视频生产任务失败", 500)

    def _bg() -> None:
        try:
            execute_production_task(db, task_id, repo_root=root)
        finally:
            ev.emit("video_tasks.updated", {"task_id": task_id})

    threading.Thread(target=_bg, name=f"video-task-{task_id}", daemon=True).start()
    return json_ok({"ok": True, "accepted": True, "task_id": task_id}, status=202)


async def post_video_task_qc(request: web.Request) -> web.Response:
    task_id = request.match_info["task_id"]
    db = _resolve_db(request)
    root = _resolve_root(request)
    try:
        res = await asyncio.to_thread(lambda: archive_existing_output(db, task_id, repo_root=root))
        ev.emit("video_tasks.updated", {"task_id": task_id})
        return json_ok(res)
    except KeyError:
        return json_err(f"未找到视频生产任务: {task_id}", 404)
    except Exception:
        logger.exception("Failed to run QC/archive for video task: %s", task_id)
        return json_err("执行技术质检与归档失败", 500)


async def put_video_task_quality(request: web.Request) -> web.Response:
    task_id = request.match_info["task_id"]
    db = _resolve_db(request)
    try:
        body = await read_json_body(request)
        task = await asyncio.to_thread(
            lambda: update_content_quality(
                db,
                task_id,
                status=str(body.get("status") or ""),
                notes=body.get("notes"),
            )
        )
        ev.emit("video_tasks.updated", {"task_id": task_id})
        return json_ok({"ok": True, "task": task})
    except KeyError:
        return json_err(f"未找到视频生产任务: {task_id}", 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception:
        logger.exception("Failed to update content quality: %s", task_id)
        return json_err("更新内容质量状态失败", 500)


async def put_video_task_publishing(request: web.Request) -> web.Response:
    task_id = request.match_info["task_id"]
    db = _resolve_db(request)
    try:
        body = await read_json_body(request)
        task = await asyncio.to_thread(
            lambda: update_publishing_status(
                db,
                task_id,
                status=str(body.get("status") or ""),
            )
        )
        ev.emit("video_tasks.updated", {"task_id": task_id})
        return json_ok({"ok": True, "task": task})
    except KeyError:
        return json_err(f"未找到视频生产任务: {task_id}", 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception:
        logger.exception("Failed to update publishing status: %s", task_id)
        return json_err("更新发布状态失败", 500)


async def get_video_task_artifact(request: web.Request) -> web.StreamResponse:
    task_id = request.match_info["task_id"]
    run_id = request.match_info["run_id"]
    rel_name = request.match_info["tail"]
    db = _resolve_db(request)
    root = _resolve_root(request)

    detail = await asyncio.to_thread(lambda: get_video_task_detail(db, task_id))
    if detail is None:
        raise web.HTTPNotFound(text="Task not found")
    run = next((r for r in detail["runs"] if r["run_id"] == run_id), None)
    if run is None:
        raise web.HTTPNotFound(text="Run not found")

    delivery_root = (root / str(run["delivery_dir"])).resolve()
    target = safe_under(delivery_root, rel_name)
    if target is None:
        raise web.HTTPForbidden(text="Forbidden path")
    if not target.is_file():
        raise web.HTTPNotFound(text="Artifact not found")
    return serve_media_file(target, no_cache=True)


def setup_video_production_routes(app: web.Application) -> None:
    app.router.add_get("/api/video-tasks", get_video_tasks)
    app.router.add_post("/api/video-tasks", post_video_task)
    app.router.add_get(r"/api/video-tasks/{task_id:[a-zA-Z0-9_-]+}", get_video_task)
    app.router.add_post(r"/api/video-tasks/{task_id:[a-zA-Z0-9_-]+}/run", post_video_task_run)
    app.router.add_post(r"/api/video-tasks/{task_id:[a-zA-Z0-9_-]+}/qc", post_video_task_qc)
    app.router.add_put(r"/api/video-tasks/{task_id:[a-zA-Z0-9_-]+}/quality", put_video_task_quality)
    app.router.add_put(r"/api/video-tasks/{task_id:[a-zA-Z0-9_-]+}/publishing", put_video_task_publishing)
    app.router.add_get(
        r"/api/video-tasks/{task_id:[a-zA-Z0-9_-]+}/runs/{run_id:[a-zA-Z0-9_-]+}/artifact/{tail:.+}",
        get_video_task_artifact,
    )
