#!/usr/bin/env python3
"""leo-studio 创作工作台后端服务（aiohttp 异步架构 + gzip + ETag + SSE 实时事件流 + 零拷贝媒体 Range 流）。"""

from __future__ import annotations

import asyncio
import os
import re
import sys
import urllib.parse
from pathlib import Path

from aiohttp import web

WORKBENCH_DIR = Path(__file__).resolve().parent
ROOT_DIR = WORKBENCH_DIR.parent
for p in (str(WORKBENCH_DIR), str(ROOT_DIR / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from routes.articles import setup_article_routes  # noqa: E402
from routes.common import (  # noqa: E402
    BGM_DIR,
    DIST_DIR,
    OUT_DIR,
    PUBLIC_DIR,
    gzip_middleware,
    safe_under,
    serve_media_file,
)
from routes.dashboard import setup_dashboard_routes  # noqa: E402
from routes.douyin import setup_douyin_routes  # noqa: E402
from routes.episodes import setup_episode_routes  # noqa: E402
from routes.evaluations import setup_evaluation_routes  # noqa: E402
from routes.growth import setup_growth_routes  # noqa: E402
from routes.inspiration import setup_inspiration_routes  # noqa: E402
from routes.references import setup_reference_routes  # noqa: E402
from routes.tasks_events import setup_task_and_event_routes  # noqa: E402
from routes.toutiao import setup_toutiao_routes  # noqa: E402
from routes.video_production import setup_video_production_routes  # noqa: E402
from services import events as ev  # noqa: E402
from services.articles import ARTICLES_DIR, OUT_ARTICLES_DIR  # noqa: E402
from toutiao.export import OUT_TOUTIAO_DIR, TOUTIAO_ARTICLES_DIR  # noqa: E402
from services.dashboard import start_dashboard_auto_sync_loop  # noqa: E402
from services.douyin_cli import _trigger_scheduled_douyin_job  # noqa: E402
from services.douyin_scheduler import start_scheduler_loop  # noqa: E402
from services.references import REFERENCES_DIR  # noqa: E402
from services.storage import DOCU_ENGINE_DIR, DOCU_OUT_DIR, resolve_out_dir  # noqa: E402
from services.tasks import cleanup_running_tasks  # noqa: E402


async def media_static(root: Path, no_cache: bool, request: web.Request) -> web.StreamResponse:
    rel = urllib.parse.unquote(request.match_info["tail"])
    target = safe_under(root, rel)
    if not target:
        raise web.HTTPForbidden(text="Forbidden")
    return serve_media_file(target, no_cache=no_cache)


async def media_out(request: web.Request) -> web.StreamResponse:
    slug = request.match_info["slug"]
    fname = urllib.parse.unquote(request.match_info["tail"])
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", slug):
        raise web.HTTPBadRequest(text="Invalid slug")
    out_dir, _, _, _ = resolve_out_dir(slug)
    resolved_out = out_dir.resolve()
    if not (
        resolved_out.is_relative_to(OUT_DIR.resolve())
        or resolved_out.is_relative_to(DOCU_OUT_DIR.resolve())
    ):
        raise web.HTTPForbidden(text="Forbidden")
    target = safe_under(out_dir, fname)
    if not target:
        raise web.HTTPForbidden(text="Forbidden")
    return serve_media_file(target, no_cache=True)


async def serve_spa(request: web.Request) -> web.StreamResponse:
    rel = request.match_info.get("tail", "").lstrip("/") or "index.html"
    asset = safe_under(DIST_DIR, rel)
    if asset and asset.is_file():
        is_hashed = bool(re.search(r"-[A-Za-z0-9]{6,}\.(js|css)$", asset.name))
        headers = {"Cache-Control": "public, max-age=31536000, immutable" if is_hashed else "no-cache"}
        return web.FileResponse(path=asset, headers=headers)
    index_html = DIST_DIR / "index.html"
    if index_html.is_file():
        return web.FileResponse(path=index_html, headers={"Cache-Control": "no-cache"})
    raise web.HTTPNotFound(text="Frontend not built. Run npm run workbench.")


async def on_startup(app: web.Application) -> None:
    ev.bind_loop(asyncio.get_running_loop())
    start_scheduler_loop(_trigger_scheduled_douyin_job)
    sync_hour = int(os.environ.get("DASHBOARD_AUTO_SYNC_HOUR", "9") or "9")
    start_dashboard_auto_sync_loop(
        on_synced=lambda res: ev.emit("dashboard.updated", {"date": res.get("date")}),
        target_hour=sync_hour,
    )


async def on_cleanup(_app: web.Application) -> None:
    cleanup_running_tasks()


def create_app() -> web.Application:
    app = web.Application(
        middlewares=[gzip_middleware],
        client_max_size=320 * 1024 * 1024,
    )
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)

    # 媒体流路由（aiohttp.web.FileResponse 原生支持 HTTP Range 零拷贝流式拖拽）
    app.router.add_get("/media/bgm/{tail:.+}", lambda r: media_static(BGM_DIR, False, r))
    app.router.add_get("/media/public/{tail:.+}", lambda r: media_static(PUBLIC_DIR, True, r))
    app.router.add_get("/media/articles/{tail:.+}", lambda r: media_static(ARTICLES_DIR, True, r))
    app.router.add_get("/media/out-articles/{tail:.+}", lambda r: media_static(OUT_ARTICLES_DIR, True, r))
    app.router.add_get("/media/toutiao/{tail:.+}", lambda r: media_static(TOUTIAO_ARTICLES_DIR, True, r))
    app.router.add_get("/media/out-toutiao/{tail:.+}", lambda r: media_static(OUT_TOUTIAO_DIR, True, r))
    app.router.add_get("/media/references/{tail:.+}", lambda r: media_static(REFERENCES_DIR, True, r))
    app.router.add_get("/media/docu-assets/{tail:.+}", lambda r: media_static(DOCU_ENGINE_DIR / "public" / "assets", True, r))
    app.router.add_get("/media/out/{slug}/{tail:.+}", media_out)

    # 业务 API 路由
    setup_task_and_event_routes(app)
    setup_dashboard_routes(app)
    setup_growth_routes(app)
    setup_inspiration_routes(app)
    setup_evaluation_routes(app)
    setup_video_production_routes(app)
    setup_episode_routes(app)
    setup_article_routes(app)
    setup_toutiao_routes(app)
    setup_douyin_routes(app)
    setup_reference_routes(app)

    # 前端静态资源与 SPA Fallback
    app.router.add_get("/", serve_spa)
    app.router.add_get("/{tail:.+}", serve_spa)
    return app


def run_server() -> None:
    host = os.environ.get("WORKBENCH_HOST", "127.0.0.1")
    port = int(os.environ.get("WORKBENCH_PORT", "4180"))
    print(f"🚀 Leo自媒体工作台已启动: http://{host}:{port}")
    print(f"   工作区目录: {ROOT_DIR}")
    print("   按 Ctrl+C 停止服务")
    web.run_app(create_app(), host=host, port=port, print=None, access_log=None)


if __name__ == "__main__":
    run_server()
