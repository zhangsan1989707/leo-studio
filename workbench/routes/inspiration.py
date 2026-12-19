"""Inspiration Hub I1 minimal read-only and scan API routes.

Round 2 safety invariants:
- GET endpoints NEVER create or initialize `data/inspiration/inspiration.sqlite3`.
- POST /api/inspiration/scan NEVER auto-initializes the database; uninitialized DB returns 409.
- Concurrent scans return 409 Conflict via single-flight guard.
- Raw file preview checks EVERY ancestor directory component + leaf for symlinks AND enforces `safe_under`.
- Error messages and scan payloads never leak host absolute filesystem paths.
"""

from __future__ import annotations

import asyncio
import errno
import logging
import mimetypes
import os
import stat
from pathlib import Path
from typing import Optional

from aiohttp import web

from routes.common import ROOT_DIR, json_err, json_ok, read_json_body, safe_under
from services import events as ev
try:
    from workbench.services.inspiration.constants import (
        DEFAULT_DEBOUNCE_SEC,
        DEFAULT_INBOX_DIR,
        DEFAULT_INSPIRATION_DB_PATH,
        FILE_TYPE_SET,
        INGEST_STATUS_SET,
        MAX_FILE_BYTES,
        PRIMARY_CATEGORY_SET,
        REVIEW_STATUS_SET,
    )
    from workbench.services.inspiration.db import InspirationDB
    from workbench.services.inspiration.repo.analysis import InspirationAnalysisRepo
    from workbench.services.inspiration.repo.assets import InspirationAssetRepo
    from workbench.services.inspiration.repo.topics import TopicRepo, VALID_REVIEW_STATUSES
    from workbench.services.inspiration.services.intelligence import (
        GeminiAnalyzer,
        MockRuleAnalyzer,
        analyze_asset,
        export_prompt_pack,
        import_external_analyses,
    )
    from workbench.services.inspiration.services.scanner import ScanInProgressError, scan_inbox
    from workbench.services.inspiration.services.topics import promote_topic_to_video_task
except ModuleNotFoundError:
    from services.inspiration.constants import (
        DEFAULT_DEBOUNCE_SEC,
        DEFAULT_INBOX_DIR,
        DEFAULT_INSPIRATION_DB_PATH,
        FILE_TYPE_SET,
        INGEST_STATUS_SET,
        MAX_FILE_BYTES,
        PRIMARY_CATEGORY_SET,
        REVIEW_STATUS_SET,
    )
    from services.inspiration.db import InspirationDB
    from services.inspiration.repo.analysis import InspirationAnalysisRepo
    from services.inspiration.repo.assets import InspirationAssetRepo
    from services.inspiration.repo.topics import TopicRepo, VALID_REVIEW_STATUSES
    from services.inspiration.services.intelligence import (
        GeminiAnalyzer,
        MockRuleAnalyzer,
        analyze_asset,
        export_prompt_pack,
        import_external_analyses,
    )
    from services.inspiration.services.scanner import ScanInProgressError, scan_inbox
    from services.inspiration.services.topics import promote_topic_to_video_task

logger = logging.getLogger(__name__)

INSPIRATION_DB_KEY: web.AppKey[InspirationDB] = web.AppKey("inspiration_db", InspirationDB)
INSPIRATION_INBOX_DIR_KEY: web.AppKey[Path] = web.AppKey("inspiration_inbox_dir", Path)
INSPIRATION_ROOT_KEY: web.AppKey[Path] = web.AppKey("inspiration_root", Path)


def _resolve_db(request: web.Request) -> InspirationDB:
    custom = request.app.get(INSPIRATION_DB_KEY)
    if custom is not None:
        return custom
    return InspirationDB(DEFAULT_INSPIRATION_DB_PATH)


def _resolve_inbox_dir(request: web.Request) -> Path:
    custom = request.app.get(INSPIRATION_INBOX_DIR_KEY)
    if custom is not None:
        return Path(custom)
    return DEFAULT_INBOX_DIR


def _resolve_root(request: web.Request) -> Path:
    custom = request.app.get(INSPIRATION_ROOT_KEY)
    if custom is not None:
        return Path(custom)
    return ROOT_DIR


def _is_db_initialized(db: InspirationDB) -> bool:
    return db.db_path.is_file()


def _sanitize_scan_run_row(row: Optional[dict]) -> Optional[dict]:
    if not row:
        return None
    clean = dict(row)
    clean.pop("root_dir", None)
    return clean


def _has_symlink_component(root_dir: Path, rel_path: str) -> bool:
    """Check EVERY path component from root_dir down to rel_path for symlinks."""
    cur = root_dir
    for part in Path(rel_path).parts:
        cur = cur / part
        if cur.is_symlink():
            return True
    return False


def _parse_int(raw: Optional[str], default: int, *, min_v: int, max_v: int) -> int:
    if raw is None or not str(raw).strip():
        return default
    try:
        val = int(str(raw).strip())
    except ValueError:
        raise ValueError(f"参数必须为整数: {raw}")
    return max(min_v, min(max_v, val))


async def get_inspiration_overview(request: web.Request) -> web.Response:
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_ok({
            "initialized": False,
            "total_assets": 0,
            "present_assets": 0,
            "missing_assets": 0,
            "total_aliases": 0,
            "by_ingest_status": {},
            "by_review_status": {},
            "by_file_type": {},
            "by_category": {},
            "latest_scan": None,
        })
    try:
        data = await asyncio.to_thread(lambda: InspirationAssetRepo(db).get_overview())
        data["latest_scan"] = _sanitize_scan_run_row(data.get("latest_scan"))
        data["initialized"] = True
        return json_ok(data)
    except Exception:
        logger.exception("Failed to load inspiration overview")
        return json_err("加载灵感中心总览失败", 500)


async def get_inspiration_assets(request: web.Request) -> web.Response:
    db = _resolve_db(request)
    q = request.rel_url.query
    ingest_status = (q.get("ingest_status") or "").strip() or None
    review_status = (q.get("review_status") or "").strip() or None
    file_type = (q.get("file_type") or "").strip() or None
    primary_category = (q.get("primary_category") or "").strip() or None
    present_raw = (q.get("present") or "").strip().lower()
    search_q = (q.get("q") or "").strip() or None

    if ingest_status and ingest_status not in INGEST_STATUS_SET:
        return json_err(f"非法 ingest_status: {ingest_status}", 400)
    if review_status and review_status not in REVIEW_STATUS_SET:
        return json_err(f"非法 review_status: {review_status}", 400)
    if file_type and file_type not in FILE_TYPE_SET:
        return json_err(f"非法 file_type: {file_type}", 400)
    if primary_category and primary_category not in PRIMARY_CATEGORY_SET:
        return json_err(f"非法 primary_category: {primary_category}", 400)

    present_only: Optional[bool] = None
    if present_raw in ("1", "true", "yes"):
        present_only = True
    elif present_raw in ("0", "false", "no"):
        present_only = False

    try:
        limit = _parse_int(q.get("limit"), 50, min_v=1, max_v=200)
        offset = _parse_int(q.get("offset"), 0, min_v=0, max_v=100000)
    except ValueError as exc:
        return json_err(str(exc), 400)

    if not _is_db_initialized(db):
        return json_ok({"initialized": False, "total": 0, "limit": limit, "offset": offset, "items": []})

    try:
        data = await asyncio.to_thread(
            lambda: InspirationAssetRepo(db).list_assets(
                ingest_status=ingest_status,
                review_status=review_status,
                file_type=file_type,
                primary_category=primary_category,
                present_only=present_only,
                query=search_q,
                limit=limit,
                offset=offset,
            )
        )
        data["initialized"] = True
        return json_ok(data)
    except Exception:
        logger.exception("Failed to list inspiration assets")
        return json_err("查询灵感列表失败", 500)


async def get_inspiration_asset_detail(request: web.Request) -> web.Response:
    asset_id = request.match_info["asset_id"]
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化", 404)
    try:
        detail = await asyncio.to_thread(lambda: InspirationAssetRepo(db).get_asset_detail(asset_id))
        if detail is None:
            return json_err(f"未找到灵感资产: {asset_id}", 404)
        return json_ok(detail)
    except Exception:
        logger.exception("Failed to load inspiration asset detail: %s", asset_id)
        return json_err("加载灵感详情失败", 500)


def _open_raw_no_follow_fd(root_dir: Path, rel_path: str) -> tuple[int, os.stat_result]:
    """Open `rel_path` strictly under `root_dir` via step-by-step `dir_fd` + `O_NOFOLLOW`.

    Eliminates TOCTOU races on both ancestor directories and leaf file.
    Fail-closed if `os.O_NOFOLLOW` or `os.O_DIRECTORY` is unavailable.
    """
    o_nofollow = getattr(os, "O_NOFOLLOW", None)
    o_directory = getattr(os, "O_DIRECTORY", None)
    if not o_nofollow or not o_directory:
        raise RuntimeError("Platform lacks O_NOFOLLOW/O_DIRECTORY; refusing raw preview")
    cloexec = getattr(os, "O_CLOEXEC", 0)

    parts = Path(rel_path).parts
    if not rel_path or rel_path.startswith(("/", "\\")) or not parts or any(p in ("", ".", "..") for p in parts):
        raise PermissionError("Forbidden path")

    cur_fd = os.open(str(root_dir.resolve()), os.O_RDONLY | o_directory | cloexec)
    try:
        for dir_part in parts[:-1]:
            next_fd = os.open(dir_part, os.O_RDONLY | o_directory | o_nofollow | cloexec, dir_fd=cur_fd)
            os.close(cur_fd)
            cur_fd = next_fd
        leaf_fd = os.open(parts[-1], os.O_RDONLY | o_nofollow | cloexec, dir_fd=cur_fd)
        try:
            st = os.fstat(leaf_fd)
            if not stat.S_ISREG(st.st_mode):
                os.close(leaf_fd)
                raise PermissionError("Not a regular file")
            if int(st.st_size) > MAX_FILE_BYTES:
                os.close(leaf_fd)
                raise PermissionError("File exceeds max preview size")
            return leaf_fd, st
        except BaseException:
            raise
    finally:
        os.close(cur_fd)


async def get_inspiration_asset_raw(request: web.Request) -> web.StreamResponse:
    asset_id = request.match_info["asset_id"]
    db = _resolve_db(request)
    inbox_dir = _resolve_inbox_dir(request)
    if not _is_db_initialized(db):
        raise web.HTTPNotFound(text="Inspiration database not initialized")

    detail = await asyncio.to_thread(lambda: InspirationAssetRepo(db).get_asset_detail(asset_id))
    if detail is None:
        raise web.HTTPNotFound(text="Asset not found")

    rel_path = str(detail["asset"]["rel_path"])
    parts = Path(rel_path).parts
    if not rel_path or rel_path.startswith(("/", "\\")) or not parts or any(p in ("", ".", "..") for p in parts):
        raise web.HTTPForbidden(text="Forbidden path")

    # Keep safe_under as defense-in-depth check before fd-walk open
    if _has_symlink_component(inbox_dir, rel_path):
        raise web.HTTPForbidden(text="Symlink access forbidden")
    if safe_under(inbox_dir, rel_path) is None:
        raise web.HTTPForbidden(text="Forbidden path")

    try:
        leaf_fd, st = await asyncio.to_thread(lambda: _open_raw_no_follow_fd(inbox_dir, rel_path))
    except PermissionError:
        raise web.HTTPForbidden(text="Forbidden path")
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR, errno.EACCES, errno.EPERM):
            raise web.HTTPForbidden(text="Symlink or path access forbidden")
        if exc.errno == errno.ENOENT:
            raise web.HTTPNotFound(text="Raw file not found")
        logger.exception("Failed to open raw inspiration asset: %s", asset_id)
        raise web.HTTPInternalServerError(text="Raw preview failed")
    except RuntimeError:
        raise web.HTTPInternalServerError(text="Safe raw preview unavailable on this platform")

    mime_type, _ = mimetypes.guess_type(parts[-1])
    resp = web.StreamResponse(
        status=200,
        headers={
            "Content-Type": mime_type or "application/octet-stream",
            "Content-Length": str(int(st.st_size)),
            "Cache-Control": "no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )
    fd_owned_by_file = False
    try:
        await resp.prepare(request)
        f = os.fdopen(leaf_fd, "rb")
        fd_owned_by_file = True
        with f:
            while True:
                chunk = await asyncio.to_thread(f.read, 65536)
                if not chunk:
                    break
                await resp.write(chunk)
        await resp.write_eof()
    finally:
        if not fd_owned_by_file:
            os.close(leaf_fd)
    return resp


async def get_inspiration_scan_runs(request: web.Request) -> web.Response:
    db = _resolve_db(request)
    try:
        limit = _parse_int(request.rel_url.query.get("limit"), 20, min_v=1, max_v=100)
    except ValueError as exc:
        return json_err(str(exc), 400)
    if not _is_db_initialized(db):
        return json_ok({"initialized": False, "items": []})
    try:
        raw_items = await asyncio.to_thread(lambda: InspirationAssetRepo(db).list_scan_runs(limit=limit))
        items = [_sanitize_scan_run_row(r) for r in raw_items]
        return json_ok({"initialized": True, "items": items})
    except Exception:
        logger.exception("Failed to list inspiration scan runs")
        return json_err("查询扫描记录失败", 500)


async def post_inspiration_scan(request: web.Request) -> web.Response:
    db = _resolve_db(request)
    inbox_dir = _resolve_inbox_dir(request)
    try:
        body = await read_json_body(request)
    except Exception:
        body = {}

    dry_run = bool(body.get("dry_run", False))
    debounce_raw = body.get("debounce_sec")
    try:
        debounce_sec = float(DEFAULT_DEBOUNCE_SEC if debounce_raw is None else debounce_raw)
        if debounce_sec < 0:
            return json_err("debounce_sec 必须 >= 0", 400)
    except (TypeError, ValueError):
        return json_err("debounce_sec 必须为数字", 400)

    # Explicit initialization boundary: scan API never creates or migrates DB
    if not dry_run and not _is_db_initialized(db):
        return json_err("灵感库尚未初始化，请先通过 CLI --init 显式初始化", 409)

    def _run() -> dict:
        rep = scan_inbox(
            db,
            inbox_dir,
            trigger_source="manual_api",
            debounce_sec=debounce_sec,
            dry_run=dry_run,
        )
        return rep.to_dict(include_root_dir=False)

    try:
        report = await asyncio.to_thread(_run)
        if not dry_run:
            ev.emit("inspiration.updated", {"scan_run_id": report["scan_run_id"], "status": report["status"]})
        return json_ok({"ok": report["status"] != "failed", "dry_run": dry_run, "scan": report})
    except ScanInProgressError:
        return json_err("已有扫描任务正在执行，请稍后再试", 409)
    except FileNotFoundError:
        logger.warning("Inbox directory not found during scan")
        return json_err("inbox 目录不存在", 404)
    except Exception:
        logger.exception("Failed to scan inspiration inbox")
        return json_err("扫描 inbox 失败", 500)


async def get_inspiration_asset_analysis(request: web.Request) -> web.Response:
    asset_id = request.match_info["asset_id"]
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化", 404)
    try:
        data = await asyncio.to_thread(lambda: InspirationAnalysisRepo(db).get_asset_analysis(asset_id))
        if data is None:
            return json_err(f"未找到灵感资产: {asset_id}", 404)
        return json_ok(data)
    except Exception:
        logger.exception("Failed to load inspiration analysis: %s", asset_id)
        return json_err("加载灵感分析结果失败", 500)


async def post_inspiration_asset_analyze(request: web.Request) -> web.Response:
    asset_id = request.match_info["asset_id"]
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化，请先通过 CLI --init 显式初始化", 409)
    try:
        body = await read_json_body(request)
    except Exception:
        body = {}

    provider_name = str(body.get("provider") or "gemini").strip().lower()
    tier = str(body.get("tier") or "flash").strip().lower()
    model_override = str(body.get("model") or "").strip() or None
    force_rerun = bool(body.get("force_rerun", False))

    if provider_name == "mock":
        provider = MockRuleAnalyzer()
    elif provider_name == "gemini":
        provider = GeminiAnalyzer(tier=tier, model_name=model_override)
    else:
        return json_err(f"不支持的分析 provider: {provider_name}", 400)

    try:
        result = await asyncio.to_thread(
            lambda: analyze_asset(db, asset_id, provider=provider, force_rerun=force_rerun)
        )
        ev.emit("inspiration.updated", {"asset_id": asset_id, "analyzed": not result.get("skipped")})
        return json_ok({"ok": True, "result": result})
    except KeyError:
        return json_err(f"未找到灵感资产: {asset_id}", 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception:
        logger.exception("Failed to analyze inspiration asset: %s", asset_id)
        return json_err("执行灵感分析失败", 500)


async def get_inspiration_prompt_pack(request: web.Request) -> web.Response:
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化，请先通过 CLI --init 显式初始化", 409)
    try:
        limit = _parse_int(request.rel_url.query.get("limit"), 20, min_v=1, max_v=100)
    except ValueError as exc:
        return json_err(str(exc), 400)
    include_analyzed = (request.rel_url.query.get("include_analyzed") or "").strip().lower() in ("1", "true", "yes")
    try:
        pack = await asyncio.to_thread(
            lambda: export_prompt_pack(db, limit=limit, include_analyzed=include_analyzed)
        )
        return json_ok({"ok": True, **pack})
    except Exception:
        logger.exception("Failed to export inspiration prompt pack")
        return json_err("导出分析任务包失败", 500)


async def post_inspiration_analysis_import(request: web.Request) -> web.Response:
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化，请先通过 CLI --init 显式初始化", 409)
    try:
        body = await read_json_body(request)
    except Exception:
        return json_err("请求体必须是合法 JSON", 400)

    force_rerun = bool(body.get("force_rerun", False)) if isinstance(body, dict) else False
    batch_id = str(body.get("batch_id") or "").strip() or None if isinstance(body, dict) else None
    model_name = str(body.get("model_name") or "external-agent").strip() if isinstance(body, dict) else "external-agent"

    try:
        res = await asyncio.to_thread(
            lambda: import_external_analyses(
                db,
                body,
                batch_id=batch_id,
                default_model_name=model_name or "external-agent",
                force_rerun=force_rerun,
            )
        )
        # 导入成功后自动沉淀候选选题（幂等，不影响已有人工修改）
        topics_gen: dict = {}
        if res["imported_count"] > 0:
            topics_gen = await asyncio.to_thread(lambda: TopicRepo(db).auto_generate_topics())
        ev.emit("inspiration.updated", {"batch_id": res["batch_id"], "imported_count": res["imported_count"]})
        status_code = 200 if res["status"] != "failed" else 400
        return json_ok(
            {"ok": res["status"] != "failed", "import": res, "topics": topics_gen},
            status=status_code,
        )
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception:
        logger.exception("Failed to import external inspiration analyses")
        return json_err("导入外部分析结果失败", 500)


async def get_inspiration_topics(request: web.Request) -> web.Response:
    db = _resolve_db(request)
    q = request.rel_url.query
    review_status = (q.get("review_status") or "").strip() or None
    if review_status and review_status not in VALID_REVIEW_STATUSES:
        return json_err(f"非法 review_status: {review_status}", 400)
    try:
        limit = _parse_int(q.get("limit"), 50, min_v=1, max_v=200)
        offset = _parse_int(q.get("offset"), 0, min_v=0, max_v=100000)
    except ValueError as exc:
        return json_err(str(exc), 400)

    if not _is_db_initialized(db):
        return json_ok({"initialized": False, "total": 0, "limit": limit, "offset": offset, "items": []})

    try:
        data = await asyncio.to_thread(
            lambda: TopicRepo(db).list_topics(review_status=review_status, limit=limit, offset=offset)
        )
        data["initialized"] = True
        return json_ok(data)
    except Exception:
        logger.exception("Failed to list inspiration topics")
        return json_err("查询候选选题列表失败", 500)


async def post_inspiration_topics_generate(request: web.Request) -> web.Response:
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化，请先通过 CLI --init 显式初始化", 409)
    try:
        result = await asyncio.to_thread(lambda: TopicRepo(db).auto_generate_topics())
        if result.get("needs_migration"):
            return json_ok(
                {
                    "ok": False,
                    "error": "灵感库缺少 0004 候选选题表迁移（inspiration_topics 不存在），请先执行数据库迁移",
                    **result,
                },
                status=409,
            )
        if result.get("created"):
            ev.emit("inspiration.updated", {"topics_generated": result["created"]})
        return json_ok({"ok": True, **result})
    except Exception:
        logger.exception("Failed to auto-generate inspiration topics")
        return json_err("生成候选选题失败", 500)


async def get_inspiration_topic(request: web.Request) -> web.Response:
    topic_id = request.match_info["topic_id"]
    db = _resolve_db(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化", 404)
    try:
        detail = await asyncio.to_thread(lambda: TopicRepo(db).get_topic(topic_id))
        if detail is None:
            return json_err(f"未找到候选选题: {topic_id}", 404)
        return json_ok(detail)
    except Exception:
        logger.exception("Failed to load inspiration topic: %s", topic_id)
        return json_err("加载候选选题详情失败", 500)


async def put_inspiration_topic(request: web.Request) -> web.Response:
    topic_id = request.match_info["topic_id"]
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
        topic = await asyncio.to_thread(lambda: TopicRepo(db).update_topic(topic_id, body))
        ev.emit("inspiration.updated", {"topic_id": topic_id, "edited": True})
        return json_ok({"ok": True, "topic": topic})
    except KeyError:
        return json_err(f"未找到候选选题: {topic_id}", 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception:
        logger.exception("Failed to update inspiration topic: %s", topic_id)
        return json_err("更新候选选题失败", 500)


async def post_inspiration_topic_review(request: web.Request) -> web.Response:
    topic_id = request.match_info["topic_id"]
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
    reviewer = body.get("reviewer")
    if not status:
        return json_err("status 不能为空（pending_review / adopted / rejected）", 400)
    try:
        topic = await asyncio.to_thread(
            lambda: TopicRepo(db).review_topic(topic_id, status, reviewer)
        )
        ev.emit("inspiration.updated", {"topic_id": topic_id, "review_status": status})
        return json_ok({"ok": True, "topic": topic})
    except KeyError:
        return json_err(f"未找到候选选题: {topic_id}", 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception:
        logger.exception("Failed to review inspiration topic: %s", topic_id)
        return json_err("审核候选选题失败", 500)


async def post_inspiration_topic_create_video_task(request: web.Request) -> web.Response:
    topic_id = request.match_info["topic_id"]
    db = _resolve_db(request)
    root = _resolve_root(request)
    if not _is_db_initialized(db):
        return json_err("灵感库尚未初始化", 404)
    try:
        body = await read_json_body(request)
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}
    engine_type = str(body.get("engine_type") or "cinematic_v3").strip()
    try:
        task = await asyncio.to_thread(
            lambda: promote_topic_to_video_task(
                db,
                topic_id,
                engine_type=engine_type,
                repo_root=root,
            )
        )
        ev.emit("video_tasks.updated", {"task_id": task["task_id"], "topic_id": topic_id})
        return json_ok({"ok": True, "task": task}, status=201)
    except KeyError:
        return json_err(f"未找到候选选题: {topic_id}", 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception:
        logger.exception("Failed to promote topic to video task: %s", topic_id)
        return json_err("选题转视频生产任务失败", 500)


def setup_inspiration_routes(app: web.Application) -> None:
    app.router.add_get("/api/inspiration/overview", get_inspiration_overview)
    app.router.add_get("/api/inspiration/assets", get_inspiration_assets)
    app.router.add_get("/api/inspiration/prompt-pack", get_inspiration_prompt_pack)
    app.router.add_post("/api/inspiration/analysis/import", post_inspiration_analysis_import)
    app.router.add_get(
        r"/api/inspiration/assets/{asset_id:[a-zA-Z0-9_-]+}",
        get_inspiration_asset_detail,
    )
    app.router.add_get(
        r"/api/inspiration/assets/{asset_id:[a-zA-Z0-9_-]+}/raw",
        get_inspiration_asset_raw,
    )
    app.router.add_get(
        r"/api/inspiration/assets/{asset_id:[a-zA-Z0-9_-]+}/analysis",
        get_inspiration_asset_analysis,
    )
    app.router.add_post(
        r"/api/inspiration/assets/{asset_id:[a-zA-Z0-9_-]+}/analyze",
        post_inspiration_asset_analyze,
    )
    app.router.add_get("/api/inspiration/scan-runs", get_inspiration_scan_runs)
    app.router.add_post("/api/inspiration/scan", post_inspiration_scan)

    # ── S1.4.5 候选选题管理（人工审核 + 选题转视频生产）──
    app.router.add_get("/api/inspiration/topics", get_inspiration_topics)
    app.router.add_post("/api/inspiration/topics/generate", post_inspiration_topics_generate)
    app.router.add_get(
        r"/api/inspiration/topics/{topic_id:[a-zA-Z0-9_-]+}",
        get_inspiration_topic,
    )
    app.router.add_put(
        r"/api/inspiration/topics/{topic_id:[a-zA-Z0-9_-]+}",
        put_inspiration_topic,
    )
    app.router.add_post(
        r"/api/inspiration/topics/{topic_id:[a-zA-Z0-9_-]+}/review",
        post_inspiration_topic_review,
    )
    app.router.add_post(
        r"/api/inspiration/topics/{topic_id:[a-zA-Z0-9_-]+}/create-video-task",
        post_inspiration_topic_create_video_task,
    )
