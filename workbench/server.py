#!/usr/bin/env python3
"""
kepu-video 创作工作台本地后端服务
- 零第三方 Python 依赖（纯标准库 ThreadingHTTPServer + 直接复用 scripts/pipeline.py）
- 支持视频/音频 HTTP Range 分段流式播放（流畅拖拽进度条）
- 支持 script.json 原子写入与实时草稿预检
- 兼容识别现有 out/<slug>-已发布 目录，状态统一落盘 episodes/workspace_meta.json
- 支持后台渲染 / 2秒无损换BGM / 批量渲染 / Remotion Studio 任务管理与实时日志流
"""

from __future__ import annotations

import atexit
import json
import mimetypes
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

ROOT_DIR = Path(__file__).resolve().parent.parent
WORKBENCH_DIR = Path(__file__).resolve().parent
DIST_DIR = WORKBENCH_DIR / "dist"
EPISODES_DIR = ROOT_DIR / "episodes"
OUT_DIR = ROOT_DIR / "out"
PUBLIC_DIR = ROOT_DIR / "public"
BGM_DIR = PUBLIC_DIR / "bgm"
IDEAS_FILE = EPISODES_DIR / "IDEAS.md"
META_FILE = EPISODES_DIR / "workspace_meta.json"

# 让 workbench/services、scripts/pipeline.py 与 trend_scout.py 可直接导入复用
if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))
sys.path.insert(0, str(ROOT_DIR / "scripts"))
import pipeline as kp  # noqa: E402
import trend_scout  # noqa: E402
import aihot_client  # noqa: E402
from services.storage import (  # noqa: E402
    ARCHIVED_ROOT,
    PUBLISHED_ROOT,
    _META_LOCK,
    atomic_write_json as _atomic_write_json,
    load_workspace_meta as _load_workspace_meta,
    organize_out_directories as _organize_out_directories,
    resolve_out_dir as _resolve_out_dir,
    save_workspace_meta as _save_workspace_meta,
    update_workspace_meta as _update_workspace_meta,
)
from services.tasks import (  # noqa: E402
    HEAVY_QUEUE,
    TASK_ORDER,
    TASKS,
    TaskRecord,
    _TASK_LOCK,
    cancel_task as _cancel_task,
    cleanup_running_tasks as _cleanup_running_tasks,
    start_task as _start_task,
)
from services.douyin_scheduler import (  # noqa: E402
    add_schedule as _add_douyin_schedule,
    build_douyin_publish_cmd as _build_douyin_publish_cmd,
    cancel_schedule as _cancel_douyin_schedule,
    list_schedules as _list_douyin_schedules,
    start_scheduler_loop as _start_douyin_scheduler,
)

# 让 scripts/y2d 合规质检模块可直接导入复用
Y2D_DIR = ROOT_DIR / "scripts" / "y2d"
if str(Y2D_DIR) not in sys.path:
    sys.path.insert(0, str(Y2D_DIR))
try:
    import douyin_compliance as y2d_compliance  # noqa: E402
except Exception:
    y2d_compliance = None

Y2D_PYTHON = "/opt/homebrew/bin/python3.13" if Path("/opt/homebrew/bin/python3.13").exists() else sys.executable


from services.episodes import (  # noqa: E402
    ALLOWED_UPLOAD_EXTS,
    SCENE_TYPES,
    THEMES_INFO,
    VOICES_INFO,
    _DOUYIN_QR_LOCK,
    _DOUYIN_QR_PATH,
    _build_starter_script,
    _build_structured_publish_copy,
    _default_episode_meta,
    _episode_cache_key,
    _estimate_duration_sec,
    _find_episode_script,
    _first_y2d_title,
    _get_render_info,
    _infer_platform_routing,
    _invalidate_summary_cache,
    _load_bgm_catalog,
    _merge_episode_meta,
    _parse_ideas,
    _resolve_remotion_cover,
    _resolve_y2d_covers,
    _scan_episode_assets,
    _summarize_episode,
    _summarize_episode_cached,
)
from services.douyin_cli import (  # noqa: E402
    _launch_douyin_publish_job,
    _resolve_douyin_cli,
    _run_douyin_cli_json,
    _trigger_scheduled_douyin_job,
)
from services.articles import (  # noqa: E402
    ALLOWED_ARTICLE_IMG_EXTS,
    ARTICLES_DIR,
    OUT_ARTICLES_DIR,
    build_bjt_schedule_strip as _build_bjt_schedule_strip,
    build_starter_article as _build_starter_article,
    invalidate_article_cache as _invalidate_article_cache,
    list_all_articles as _list_all_articles,
    merge_article_meta as _merge_article_meta,
    summarize_article as _summarize_article,
)
from services.wechat_mp import (  # noqa: E402
    get_mp_status as _get_mp_status,
    launch_derive_from_article as _launch_derive_from_article,
    launch_derive_from_episode as _launch_derive_from_episode,
    launch_mp_build as _launch_mp_build,
    launch_mp_cover as _launch_mp_cover,
    launch_mp_push as _launch_mp_push,
)
from mp import pipeline as mp_pipe  # noqa: E402


class WorkbenchHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        # 仅在需要时打印精简日志，避免轮询刷屏；兼容 log_error 传入 HTTPStatus 枚举参数
        if args and isinstance(args[0], str) and "/api/tasks" in args[0]:
            return
        sys.stderr.write(f"[workbench] {self.address_string()} - {format % args}\n")

    def _send_json(self, payload: Any, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return

    def _send_error_json(self, message: str, status: int = 400) -> None:
        self._send_json({"error": message}, status=status)

    def _read_json_body(self) -> Any:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _serve_file_with_range(self, file_path: Path, no_cache: bool = False) -> None:
        if not file_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return

        file_size = file_path.stat().st_size
        ctype, _ = mimetypes.guess_type(str(file_path))
        if not ctype:
            ctype = "application/octet-stream"

        range_header = self.headers.get("Range")
        start = 0
        end = file_size - 1
        status = HTTPStatus.OK

        if range_header and range_header.startswith("bytes="):
            try:
                spec = range_header[6:].split(",")[0].strip()
                s_str, e_str = spec.split("-")
                if s_str:
                    start = int(s_str)
                    end = int(e_str) if e_str else file_size - 1
                else:
                    suffix = int(e_str)
                    start = max(0, file_size - suffix)
                    end = file_size - 1
                if start > end or start >= file_size:
                    try:
                        self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                        self.send_header("Content-Range", f"bytes */{file_size}")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        pass
                    return
                end = min(end, file_size - 1)
                status = HTTPStatus.PARTIAL_CONTENT
            except Exception:
                start, end, status = 0, file_size - 1, HTTPStatus.OK

        chunk_len = max(0, end - start + 1) if file_size > 0 else 0
        try:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(chunk_len))
            if status == HTTPStatus.PARTIAL_CONTENT:
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
            if no_cache:
                self.send_header("Cache-Control", "no-cache")
            else:
                self.send_header("Cache-Control", "public, max-age=300")
            self.end_headers()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return

        if self.command == "HEAD" or chunk_len == 0:
            return

        try:
            with file_path.open("rb") as f:
                f.seek(start)
                remaining = chunk_len
                while remaining > 0:
                    buf = f.read(min(65536, remaining))
                    if not buf:
                        break
                    self.wfile.write(buf)
                    remaining -= len(buf)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _safe_under(self, base: Path, rel: str) -> Path | None:
        try:
            target = (base / rel).resolve()
            if target.is_relative_to(base.resolve()):
                return target
        except Exception:
            pass
        return None

    # ---------- HEAD / GET ----------
    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        # 媒体流路由
        if path.startswith("/media/bgm/"):
            fname = urllib.parse.unquote(path[len("/media/bgm/"):])
            target = self._safe_under(BGM_DIR, fname)
            if not target:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            self._serve_file_with_range(target)
            return

        if path.startswith("/media/public/"):
            rel = urllib.parse.unquote(path[len("/media/public/"):])
            target = self._safe_under(PUBLIC_DIR, rel)
            if not target:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            self._serve_file_with_range(target, no_cache=True)
            return

        if path.startswith("/media/articles/"):
            rel = urllib.parse.unquote(path[len("/media/articles/"):])
            target = self._safe_under(ARTICLES_DIR, rel)
            if not target:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            self._serve_file_with_range(target, no_cache=True)
            return

        if path.startswith("/media/out-articles/"):
            rel = urllib.parse.unquote(path[len("/media/out-articles/"):])
            target = self._safe_under(OUT_ARTICLES_DIR, rel)
            if not target:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            self._serve_file_with_range(target, no_cache=True)
            return

        if path.startswith("/media/out/"):
            rest = urllib.parse.unquote(path[len("/media/out/"):])
            parts = rest.split("/", 1)
            if len(parts) != 2:
                self.send_error(HTTPStatus.BAD_REQUEST)
                return
            slug, fname = parts
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", slug):
                self.send_error(HTTPStatus.BAD_REQUEST)
                return
            out_dir, _, _, _ = _resolve_out_dir(slug)
            if not out_dir.resolve().is_relative_to(OUT_DIR.resolve()):
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            target = self._safe_under(out_dir, fname)
            if not target:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            self._serve_file_with_range(target, no_cache=True)
            return

        # API 路由
        if path == "/api/overview":
            ws_meta = _load_workspace_meta()
            script_paths = sorted(
                list(EPISODES_DIR.glob("*/script.json")) + list(EPISODES_DIR.glob("*/dub_script.json")),
                key=lambda p: p.parent.name,
            )
            episodes = [_summarize_episode_cached(sp, ws_meta) for sp in script_paths]
            articles = _list_all_articles(ws_meta)
            existing_slugs = {e["dirSlug"] for e in episodes}
            ideas = _parse_ideas(existing_slugs, ws_meta)
            with _TASK_LOCK:
                tasks = [TASKS[tid].to_dict(since=max(0, TASKS[tid].total_logs - 5)) for tid in reversed(TASK_ORDER)]
            self._send_json({
                "episodes": episodes,
                "articles": articles,
                "bjtScheduleStrip": _build_bjt_schedule_strip(articles, days=7),
                "mpStatus": _get_mp_status(),
                "ideas": ideas,
                "bgmCatalog": _load_bgm_catalog(),
                "themes": THEMES_INFO,
                "voices": VOICES_INFO,
                "sceneTypes": SCENE_TYPES,
                "tasks": tasks,
                "workspaceRoot": str(ROOT_DIR),
            })
            return

        m_art = re.fullmatch(r"/api/articles/([a-zA-Z0-9_-]+)", path)
        if m_art:
            slug = m_art.group(1)
            art_json = ARTICLES_DIR / slug / "article.json"
            if not art_json.is_file():
                self._send_error_json(f"找不到公众号文章 {slug}", 404)
                return
            try:
                article_data = json.loads(art_json.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                self._send_error_json(f"article.json 解析失败: {exc}", 422)
                return
            md_path = ARTICLES_DIR / slug / "article.md"
            src_path = ARTICLES_DIR / slug / "sources.md"
            html_path = OUT_ARTICLES_DIR / slug / "formatted.html"
            markdown = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
            sources = src_path.read_text(encoding="utf-8") if src_path.is_file() else ""
            formatted_html = html_path.read_text(encoding="utf-8") if html_path.is_file() else mp_pipe.render_wechat_html(markdown, article_data)
            ws_meta = _load_workspace_meta()
            summary = _summarize_article(art_json, ws_meta)
            self._send_json({
                "summary": summary,
                "article": article_data,
                "markdown": markdown,
                "sources": sources,
                "formattedHtml": formatted_html,
                "mpStatus": _get_mp_status(),
            })
            return

        m_ep = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)", path)
        if m_ep:
            slug = m_ep.group(1)
            sp, pipeline = _find_episode_script(slug)
            if not sp:
                self._send_error_json(f"找不到剧集 {slug}", 404)
                return
            try:
                script_data = json.loads(sp.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                self._send_error_json(f"{sp.name} JSON 解析失败: {exc}", 422)
                return
            ws_meta = _load_workspace_meta()
            summary = _summarize_episode(sp, ws_meta)
            out_dir, _, _, _ = _resolve_out_dir(slug)
            pub_file = out_dir / "douyin_publish_info.txt"
            pub_text = pub_file.read_text(encoding="utf-8") if pub_file.is_file() else ""

            scene_timings: dict[str, float] = {}
            if pipeline == "remotion":
                tl_file = EPISODES_DIR / slug / "timeline.json"
                if tl_file.is_file():
                    try:
                        tl = json.loads(tl_file.read_text(encoding="utf-8"))
                        fps = tl.get("fps") or 30
                        for sc in tl.get("scenes") or []:
                            if sc.get("id") and sc.get("durationInFrames"):
                                scene_timings[sc["id"]] = round(sc["durationInFrames"] / fps, 1)
                    except Exception:
                        pass

            self._send_json({
                "summary": summary,
                "script": script_data,
                "publishInfoText": pub_text,
                "publishCopy": _build_structured_publish_copy(script_data, pipeline=pipeline),
                "sceneTimings": scene_timings,
            })
            return

        if path == "/api/tasks":
            with _TASK_LOCK:
                tasks = [TASKS[tid].to_dict(since=max(0, TASKS[tid].total_logs - 20)) for tid in reversed(TASK_ORDER)]
            self._send_json({"tasks": tasks})
            return

        if path == "/api/douyin/auth/status":
            cli_bin = _resolve_douyin_cli()
            if not cli_bin:
                self._send_json({
                    "installed": False,
                    "cliPath": None,
                    "loggedIn": False,
                    "canPublish": False,
                    "credentialStatus": "not_installed",
                    "reauthorizationRequired": True,
                    "error": "未检测到 douyin-open-cli，请先安装",
                })
                return
            try:
                rc, parsed, stderr = _run_douyin_cli_json(["auth", "status"], timeout=20)
                data = parsed.get("data") if isinstance(parsed.get("data"), dict) else {}
                missing = data.get("missing_scopes") or []
                can_publish = bool(data.get("logged_in")) and ("video.create" not in missing)
                self._send_json({
                    "installed": True,
                    "cliPath": cli_bin,
                    "ok": bool(rc == 0 and parsed.get("ok")),
                    "loggedIn": bool(data.get("logged_in")),
                    "canPublish": can_publish,
                    "credentialStatus": str(data.get("credential_status") or "unknown"),
                    "openId": str(data.get("open_id") or ""),
                    "expiresAt": str(data.get("expires_at") or ""),
                    "missingScopes": missing,
                    "reauthorizationRequired": bool(data.get("reauthorization_required", not data.get("logged_in"))),
                    "error": stderr if rc != 0 else "",
                })
            except Exception as exc:
                self._send_error_json(f"查询抖音登录状态失败: {exc}", 500)
            return

        if path == "/api/douyin/auth/qr":
            with _DOUYIN_QR_LOCK:
                qr_path = _DOUYIN_QR_PATH
            if not qr_path or not qr_path.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "QR image not available")
                return
            self._serve_file_with_range(qr_path, no_cache=True)
            return

        if path == "/api/douyin/schedules":
            slug_filter = (qs.get("slug") or [""])[0].strip() or None
            self._send_json({"schedules": _list_douyin_schedules(slug_filter)})
            return

        if path == "/api/trends":
            cache_file = trend_scout.CACHE_PATH
            if cache_file.is_file():
                try:
                    cached = json.loads(cache_file.read_text(encoding="utf-8"))
                    cached["fromCache"] = True
                    self._send_json(cached)
                    return
                except Exception:
                    pass
            self._send_json({
                "fetchedAt": "",
                "fetchedAtLocal": "",
                "fetchedAtTs": 0,
                "fromCache": True,
                "totalCount": 0,
                "sources": [],
                "items": [],
            })
            return

        if path == "/api/events/hub":
            try:
                refresh = (qs.get("refresh") or [""])[0].strip().lower() in ("1", "true", "yes")
                hub = aihot_client.get_event_hub(force=refresh)
                self._send_json(hub)
            except Exception as exc:
                self._send_error_json(f"获取事件聚合失败: {exc}", 500)
            return

        m_story = re.fullmatch(r"/api/events/story/([a-zA-Z0-9_-]{8,64})", path)
        if m_story:
            public_id = m_story.group(1)
            try:
                refresh = (qs.get("refresh") or [""])[0].strip().lower() in ("1", "true", "yes")
                res = aihot_client.get_story_detail(public_id, force=refresh)
                story_obj = res.get("story") if isinstance(res.get("story"), dict) else {}
                if not story_obj and res.get("error"):
                    self._send_error_json(str(res.get("error")), 502)
                    return
                analysis = aihot_client.synthesize_viewpoints(story_obj)
                self._send_json({
                    "story": story_obj,
                    "analysis": analysis,
                    "warning": res.get("warning"),
                })
            except ValueError as exc:
                self._send_error_json(str(exc), 400)
            except Exception as exc:
                self._send_error_json(f"获取事件详情失败: {exc}", 500)
            return

        m_task = re.fullmatch(r"/api/tasks/([a-zA-Z0-9_-]+)", path)
        if m_task:
            tid = m_task.group(1)
            since = int((qs.get("since") or ["0"])[0])
            with _TASK_LOCK:
                rec = TASKS.get(tid)
                if not rec:
                    self._send_error_json("任务不存在", 404)
                    return
                payload = rec.to_dict(since=since)
            self._send_json(payload)
            return

        # 静态前端资源
        rel_asset = path.lstrip("/") or "index.html"
        asset_path = self._safe_under(DIST_DIR, rel_asset)
        if asset_path and asset_path.is_file():
            self._serve_file_with_range(asset_path, no_cache=(asset_path.suffix in (".html", ".js", ".css")))
            return
        index_html = DIST_DIR / "index.html"
        if index_html.is_file():
            self._serve_file_with_range(index_html, no_cache=True)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Frontend not built. Run npm run workbench.")

    # ---------- PUT ----------
    def do_PUT(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        m_script = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/script", path)
        if m_script:
            slug = m_script.group(1)
            sp, _ = _find_episode_script(slug)
            if not sp:
                self._send_error_json("剧集不存在", 404)
                return
            try:
                body = self._read_json_body()
                script_data = body.get("script") if isinstance(body, dict) and "script" in body else body
                if not isinstance(script_data, dict):
                    self._send_error_json("script 必须是 JSON 对象", 400)
                    return
                _atomic_write_json(sp, script_data)
                _invalidate_summary_cache(slug)
                ws_meta = _load_workspace_meta()
                summary = _summarize_episode(sp, ws_meta)
                self._send_json({"ok": True, "summary": summary, "script": script_data})
            except Exception as exc:
                self._send_error_json(f"保存失败: {exc}", 400)
            return

        m_meta = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/meta", path)
        if m_meta:
            slug = m_meta.group(1)
            try:
                patch = self._read_json_body()
                sp_meta, pipeline_meta = _find_episode_script(slug)
                if pipeline_meta == "y2d":
                    target_platforms = ["douyin", "wechat"]
                else:
                    ep_track = "ai_frontier"
                    if sp_meta and sp_meta.is_file():
                        try:
                            ep_obj = json.loads(sp_meta.read_text(encoding="utf-8"))
                            ep_track = ep_obj.get("contentTrack") or kp._detect_content_track(ep_obj)
                        except Exception:
                            pass
                    _, target_platforms = _infer_platform_routing(ep_track)
                _, is_legacy_pub, _, _ = _resolve_out_dir(slug)

                def _mutate_meta(ws_meta: dict[str, Any]) -> dict[str, Any]:
                    current = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), is_legacy_pub, target_platforms)
                    if isinstance(patch.get("platforms"), dict):
                        for plat in ("douyin", "wechat"):
                            if isinstance(patch["platforms"].get(plat), dict):
                                current["platforms"][plat].update(patch["platforms"][plat])
                    if isinstance(patch.get("metrics"), dict):
                        for plat in ("douyin", "wechat"):
                            if isinstance(patch["metrics"].get(plat), dict):
                                current["metrics"][plat].update(patch["metrics"][plat])
                    if isinstance(patch.get("checklist"), dict):
                        current["checklist"].update(patch["checklist"])
                    if isinstance(patch.get("notes"), str):
                        current["notes"] = patch["notes"]
                    ws_meta.setdefault("episodes", {})[slug] = current
                    return current

                _, current = _update_workspace_meta(_mutate_meta)
                self._send_json({"ok": True, "meta": current})
            except Exception as exc:
                self._send_error_json(f"更新状态失败: {exc}", 400)
            return

        # 保存公众号文章（article.json + article.md + sources.md）
        m_art_put = re.fullmatch(r"/api/articles/([a-zA-Z0-9_-]+)", path)
        if m_art_put:
            slug = m_art_put.group(1)
            art_dir = ARTICLES_DIR / slug
            art_json = art_dir / "article.json"
            if not art_json.is_file():
                self._send_error_json("文章不存在", 404)
                return
            try:
                body = self._read_json_body()
                if isinstance(body.get("article"), dict):
                    _atomic_write_json(art_json, body["article"])
                if isinstance(body.get("markdown"), str):
                    (art_dir / "article.md").write_text(body["markdown"], encoding="utf-8")
                if isinstance(body.get("sources"), str):
                    (art_dir / "sources.md").write_text(body["sources"], encoding="utf-8")
                _invalidate_article_cache(slug)
                ws_meta = _load_workspace_meta()
                summary = _summarize_article(art_json, ws_meta)
                art_data = json.loads(art_json.read_text(encoding="utf-8"))
                md_text = (art_dir / "article.md").read_text(encoding="utf-8") if (art_dir / "article.md").is_file() else ""
                self._send_json({
                    "ok": True,
                    "summary": summary,
                    "article": art_data,
                    "formattedHtml": mp_pipe.render_wechat_html(md_text, art_data),
                })
            except Exception as exc:
                self._send_error_json(f"保存文章失败: {exc}", 400)
            return

        # 更新公众号文章状态、Checklist 与流量主复盘指标
        m_art_meta = re.fullmatch(r"/api/articles/([a-zA-Z0-9_-]+)/meta", path)
        if m_art_meta:
            slug = m_art_meta.group(1)
            try:
                patch = self._read_json_body()
                def _mutate_art_meta(ws_meta: dict[str, Any]) -> dict[str, Any]:
                    cur = _merge_article_meta(ws_meta.get("articles", {}).get(slug))
                    for k in ("status", "draftMediaId", "pushedAtBjt", "pushedAtPst", "publishedAtBjt", "notes"):
                        if isinstance(patch.get(k), str):
                            cur[k] = patch[k]
                    if isinstance(patch.get("checklist"), dict):
                        cur["checklist"].update(patch["checklist"])
                    if isinstance(patch.get("metrics"), dict):
                        cur["metrics"].update(patch["metrics"])
                    cur = _merge_article_meta(cur)
                    ws_meta.setdefault("articles", {})[slug] = cur
                    return cur
                _, current = _update_workspace_meta(_mutate_art_meta)
                _invalidate_article_cache(slug)
                self._send_json({"ok": True, "meta": current})
            except Exception as exc:
                self._send_error_json(f"更新文章状态失败: {exc}", 400)
            return

        self._send_error_json("未知 PUT 路由", 404)

    # ---------- POST ----------
    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        # 新建剧集
        if path == "/api/episodes":
            try:
                body = self._read_json_body()
                slug = re.sub(r"[^a-z0-9-]", "-", str(body.get("slug") or "").strip().lower()).strip("-")
                if not slug or len(slug) < 2:
                    self._send_error_json("slug 需为至少 2 位的小写字母/数字/连字符", 400)
                    return
                ep_dir = EPISODES_DIR / slug
                sp = ep_dir / "script.json"
                dp = ep_dir / "dub_script.json"
                if sp.exists() or dp.exists():
                    self._send_error_json(f"剧集 {slug} 已存在", 409)
                    return
                title = str(body.get("title") or slug).strip()
                topic = str(body.get("topic") or "").strip()
                short_title = str(body.get("shortTitle") or "").strip()
                track = str(body.get("contentTrack") or "extreme_science").strip()
                fmt = str(body.get("contentFormat") or "short").strip()
                starter = _build_starter_script(slug, title, topic, track, fmt, short_title)
                _atomic_write_json(sp, starter)
                ws_meta = _load_workspace_meta()
                summary = _summarize_episode(sp, ws_meta)
                self._send_json({"ok": True, "slug": slug, "summary": summary}, status=201)
            except Exception as exc:
                self._send_error_json(f"创建剧集失败: {exc}", 400)
            return

        # 从 YouTube 链接导入海外复刻剧集 (y2d)
        if path == "/api/y2d/import":
            try:
                body = self._read_json_body()
                slug = re.sub(r"[^a-z0-9_-]", "_", str(body.get("slug") or "").strip().lower()).strip("_-")
                url = str(body.get("url") or "").strip()
                title = str(body.get("title") or "").strip()
                if not slug or len(slug) < 2:
                    self._send_error_json("slug 需为至少 2 位的字母/数字/下划线/连字符", 400)
                    return
                if not url.startswith(("http://", "https://")):
                    self._send_error_json("请输入有效的 YouTube 视频链接（以 http:// 或 https:// 开头）", 400)
                    return
                existing_sp, _ = _find_episode_script(slug)
                if existing_sp is not None:
                    self._send_error_json(f"剧集 {slug} 已存在", 409)
                    return
                cmd = [
                    Y2D_PYTHON,
                    str(ROOT_DIR / "scripts" / "y2d" / "import_youtube.py"),
                    "--url", url,
                    "--ep", slug,
                ]
                if title:
                    cmd.extend(["--title", title])
                rec = _start_task("import", slug, f"导入 YouTube 视频(y2d) · {slug}", cmd)
                self._send_json({"ok": True, "slug": slug, "task": rec.to_dict()}, status=202)
            except RuntimeError as exc:
                self._send_error_json(str(exc), 409)
            except Exception as exc:
                self._send_error_json(f"启动导入失败: {exc}", 400)
            return

        # 热点雷达：强制实时抓取全网热点 + 国内外平台科普题材
        if path == "/api/trends/refresh":
            try:
                body = self._read_json_body() if int(self.headers.get("Content-Length") or "0") > 0 else {}
                tier = str(body.get("tier") or "all")
                track = str(body.get("track") or "all")
                region = str(body.get("region") or "all")
                result = trend_scout.scout_trends(
                    tier_filter=tier,
                    track_filter=track,
                    region_filter=region,
                    use_cache=False,
                )
                self._send_json(result)
            except Exception as exc:
                self._send_error_json(f"抓取热点失败: {exc}", 500)
            return

        # 事件与观点提炼：从任意事件载荷生成关键事实、信源分流与 3 个爆款切角
        if path == "/api/events/analyze":
            try:
                body = self._read_json_body()
                if not isinstance(body, dict):
                    self._send_error_json("请求体必须是 JSON 对象", 400)
                    return
                analysis = aihot_client.synthesize_viewpoints(body)
                self._send_json({"analysis": analysis})
            except Exception as exc:
                self._send_error_json(f"提炼观点失败: {exc}", 400)
            return

        # 新建自定义选题
        if path == "/api/ideas":
            try:
                body = self._read_json_body()
                slug = re.sub(r"[^a-z0-9-]", "-", str(body.get("slug") or "").strip().lower()).strip("-")
                title = str(body.get("title") or "").strip()
                if not slug or not title:
                    self._send_error_json("slug 和标题为必填项", 400)
                    return
                def _mutate_ideas(ws_meta: dict[str, Any]) -> None:
                    custom = ws_meta.setdefault("customIdeas", [])
                    custom.insert(0, {
                        "id": f"N{len(custom) + 1}",
                        "slug": slug,
                        "title": title,
                        "priority": body.get("priority") or "S",
                        "mainType": body.get("mainType") or "video",
                        "timeliness": body.get("timeliness") or "🆕 自建选题",
                        "potential": body.get("potential") or "⭐⭐⭐⭐⭐",
                        "topic": body.get("topic") or "",
                        "numbers": body.get("numbers") or "",
                        "logic": body.get("logic") or "",
                    })

                _update_workspace_meta(_mutate_ideas)
                self._send_json({"ok": True}, status=201)
            except Exception as exc:
                self._send_error_json(f"添加选题失败: {exc}", 400)
            return

        # 实时预检草稿 script.json / dub_script.json（无需先保存）
        m_val = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/validate", path)
        if m_val:
            slug = m_val.group(1)
            try:
                body = self._read_json_body()
                script_data = body.get("script") if isinstance(body, dict) and "script" in body else body
                _, detected_pipeline = _find_episode_script(slug)
                is_y2d = detected_pipeline == "y2d" or (isinstance(script_data, dict) and "segments" in script_data and "scenes" not in script_data)
                errs: list[str] = []
                warns: list[str] = []
                with tempfile.TemporaryDirectory() as td:
                    tmp_ep_dir = Path(td) / slug
                    tmp_ep_dir.mkdir(parents=True, exist_ok=True)
                    tmp_name = "dub_script.json" if is_y2d else "script.json"
                    tmp_sp = tmp_ep_dir / tmp_name
                    tmp_sp.write_text(json.dumps(script_data, ensure_ascii=False, indent=2), encoding="utf-8")
                    if is_y2d:
                        if y2d_compliance is not None:
                            for f in y2d_compliance.check_json_detailed(tmp_sp):
                                msg = f"[{f.location}] {f.message}"
                                if f.level == "block":
                                    errs.append(msg)
                                else:
                                    warns.append(msg)
                    else:
                        errs, warns = kp.validate_script(tmp_sp)
                status = "error" if errs else ("warn" if warns else "ok")
                if is_y2d:
                    segs = (script_data.get("segments") or []) if isinstance(script_data, dict) else []
                    total_chars = sum(len(re.sub(r"\s+", "", str(s.get("text") or ""))) for s in segs if isinstance(s, dict))
                    est_sec = round(float(segs[-1].get("end") or 0.0), 1) if segs and isinstance(segs[-1], dict) else 0.0
                else:
                    total_chars, est_sec = _estimate_duration_sec(script_data)
                self._send_json({
                    "validation": {"errors": errs, "warnings": warns, "status": status},
                    "totalChars": total_chars,
                    "estDurationSec": est_sec,
                })
            except Exception as exc:
                self._send_error_json(f"预检失败: {exc}", 400)
            return

        # 上传 Veo/Flow 视频片段或图文素材
        m_up = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/upload", path)
        if m_up:
            slug = m_up.group(1)
            sp = EPISODES_DIR / slug / "script.json"
            if not sp.is_file():
                self._send_error_json("剧集不存在", 404)
                return
            try:
                raw_name = urllib.parse.unquote((qs.get("filename") or ["clip.mp4"])[0])
                scene_id = (qs.get("sceneId") or [""])[0]
                kind = (qs.get("kind") or ["video"])[0]
                target_rel_param = urllib.parse.unquote((qs.get("targetRel") or [""])[0]).strip()

                ext = Path(raw_name).suffix.lower()
                if ext not in ALLOWED_UPLOAD_EXTS:
                    self._send_error_json(f"不支持的文件格式 {ext}（支持 mp4/mov/webm/png/jpg/webp/gif）", 400)
                    return

                # 如果指定了原 targetRel 且不是 TODO，直接覆盖归位到期望文件名；否则保存到 clips/ 或 media/
                if target_rel_param and not target_rel_param.upper().startswith("TODO"):
                    rel_path = target_rel_param
                else:
                    safe_stem = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(raw_name).stem).strip("_") or "asset"
                    sub_folder = "clips" if kind == "video" else "media"
                    rel_path = f"episodes/{slug}/{sub_folder}/{safe_stem}{ext}"

                dest = self._safe_under(PUBLIC_DIR, rel_path)
                if not dest:
                    self._send_error_json("非法的目标路径", 400)
                    return

                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0 or length > 300 * 1024 * 1024:
                    self._send_error_json("文件大小须在 1B ~ 300MB 之间", 400)
                    return

                dest.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp_name = tempfile.mkstemp(prefix=".upload_", dir=str(dest.parent))
                try:
                    with os.fdopen(fd, "wb") as out_f:
                        remaining = length
                        while remaining > 0:
                            chunk = self.rfile.read(min(65536, remaining))
                            if not chunk:
                                break
                            out_f.write(chunk)
                            remaining -= len(chunk)
                    os.replace(tmp_name, dest)
                except Exception:
                    if os.path.exists(tmp_name):
                        os.unlink(tmp_name)
                    raise

                # 若传了 sceneId，同步回写 script.json 中的 src（如果原 src 为空或 TODO）
                script_data = json.loads(sp.read_text(encoding="utf-8"))
                updated_script = False
                if scene_id:
                    for sc in script_data.get("scenes") or []:
                        if sc.get("id") == scene_id:
                            vis = sc.setdefault("visual", {})
                            if kind == "video":
                                vc = vis.setdefault("video", {})
                                if vc.get("src") != rel_path:
                                    vc["src"] = rel_path
                                    updated_script = True
                            elif kind == "media":
                                mc = vis.setdefault("media", {})
                                if mc.get("src") != rel_path:
                                    mc["src"] = rel_path
                                    updated_script = True
                            break
                    if updated_script:
                        _atomic_write_json(sp, script_data)

                _invalidate_summary_cache(slug)
                assets = _scan_episode_assets(slug, script_data)
                self._send_json({
                    "ok": True,
                    "relPath": rel_path,
                    "updatedScript": updated_script,
                    "assets": assets,
                    "script": script_data,
                })
            except Exception as exc:
                self._send_error_json(f"上传失败: {exc}", 500)
            return

        # 一键整理 out/ 杂乱目录
        if path == "/api/workspace/organize":
            try:
                result = _organize_out_directories()
                self._send_json({"ok": True, **result})
            except Exception as exc:
                self._send_error_json(f"整理目录失败: {exc}", 500)
            return

        # 一键打开成片所在 Finder 目录
        m_open = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/open-folder", path)
        if m_open:
            slug = m_open.group(1)
            out_dir, _, _, _ = _resolve_out_dir(slug)
            target = out_dir if out_dir.is_dir() else OUT_DIR
            try:
                subprocess.Popen(["open", str(target)])
                self._send_json({"ok": True, "path": str(target)})
            except Exception as exc:
                self._send_error_json(f"打开目录失败: {exc}", 500)
            return

        # 一键标记已发布并归档进 out/已发布/<slug>-已发布
        m_mark_pub = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/publish", path)
        if m_mark_pub:
            slug = m_mark_pub.group(1)
            sp, pipeline = _find_episode_script(slug)
            if not sp:
                self._send_error_json("剧集不存在", 404)
                return
            try:
                body = self._read_json_body()
                ep = json.loads(sp.read_text(encoding="utf-8"))
                if pipeline == "y2d":
                    primary_platform, target_platforms = "wechat", ["douyin", "wechat"]
                else:
                    track = ep.get("contentTrack") or kp._detect_content_track(ep)
                    primary_platform, target_platforms = _infer_platform_routing(track)
                platform = str(body.get("platform") or primary_platform).strip().lower()
                move_dir = bool(body.get("moveDir", True))

                out_dir, _, _, _ = _resolve_out_dir(slug)
                moved_to: str | None = None
                if move_dir and out_dir.is_dir():
                    PUBLISHED_ROOT.mkdir(parents=True, exist_ok=True)
                    dest = PUBLISHED_ROOT / f"{slug}-已发布"
                    if out_dir.resolve() != dest.resolve():
                        if dest.exists():
                            for item in out_dir.iterdir():
                                dst_item = dest / item.name
                                if dst_item.exists():
                                    if dst_item.is_dir():
                                        shutil.rmtree(dst_item)
                                    else:
                                        dst_item.unlink()
                                shutil.move(str(item), str(dst_item))
                            shutil.rmtree(out_dir)
                        else:
                            shutil.move(str(out_dir), str(dest))
                        moved_to = f"out/已发布/{dest.name}"

                now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
                plats_to_mark = ["douyin", "wechat"] if platform == "all" else ([platform] if platform in ("douyin", "wechat") else [primary_platform])

                def _mutate_publish(ws_meta: dict[str, Any]) -> None:
                    current = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), True, target_platforms)
                    for p in plats_to_mark:
                        current["platforms"][p]["published"] = True
                        if not current["platforms"][p].get("publishedAt"):
                            current["platforms"][p]["publishedAt"] = now_str
                    ws_meta.setdefault("episodes", {})[slug] = current

                ws_meta, _ = _update_workspace_meta(_mutate_publish)
                _invalidate_summary_cache(slug)
                summary = _summarize_episode(sp, ws_meta)
                self._send_json({"ok": True, "movedTo": moved_to, "summary": summary})
            except Exception as exc:
                self._send_error_json(f"标记已发布失败: {exc}", 500)
            return

        # 撤销已发布并移回 out/<slug>
        m_unpub = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/unpublish", path)
        if m_unpub:
            slug = m_unpub.group(1)
            sp, _ = _find_episode_script(slug)
            if not sp:
                self._send_error_json("剧集不存在", 404)
                return
            try:
                out_dir, _, _, _ = _resolve_out_dir(slug)
                moved_to: str | None = None
                dest = OUT_DIR / slug
                if out_dir.is_dir() and out_dir.resolve() != dest.resolve() and not dest.exists():
                    shutil.move(str(out_dir), str(dest))
                    moved_to = f"out/{slug}"

                def _mutate_unpub(ws_meta: dict[str, Any]) -> None:
                    current = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), False)
                    for p in ("douyin", "wechat"):
                        current["platforms"][p]["published"] = False
                    ws_meta.setdefault("episodes", {})[slug] = current

                ws_meta, _ = _update_workspace_meta(_mutate_unpub)
                _invalidate_summary_cache(slug)
                summary = _summarize_episode(sp, ws_meta)
                self._send_json({"ok": True, "movedTo": moved_to, "summary": summary})
            except Exception as exc:
                self._send_error_json(f"撤销发布失败: {exc}", 500)
            return

        # 移入 out/归档/<slug>-归档
        m_arch = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/archive", path)
        if m_arch:
            slug = m_arch.group(1)
            sp, _ = _find_episode_script(slug)
            if not sp:
                self._send_error_json("剧集不存在", 404)
                return
            try:
                out_dir, _, _, _ = _resolve_out_dir(slug)
                moved_to: str | None = None
                if out_dir.is_dir():
                    ARCHIVED_ROOT.mkdir(parents=True, exist_ok=True)
                    dest = ARCHIVED_ROOT / f"{slug}-归档"
                    if out_dir.resolve() != dest.resolve() and not dest.exists():
                        shutil.move(str(out_dir), str(dest))
                        moved_to = f"out/归档/{dest.name}"
                _invalidate_summary_cache(slug)
                ws_meta = _load_workspace_meta()
                summary = _summarize_episode(sp, ws_meta)
                self._send_json({"ok": True, "movedTo": moved_to, "summary": summary})
            except Exception as exc:
                self._send_error_json(f"归档失败: {exc}", 500)
            return

        # 0.1秒重建发布文案
        m_pub = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/publish-info", path)
        if m_pub:
            slug = m_pub.group(1)
            sp, pipeline = _find_episode_script(slug)
            if not sp:
                self._send_error_json("剧集不存在", 404)
                return
            try:
                ep = json.loads(sp.read_text(encoding="utf-8"))
                out_dir, _, _, _ = _resolve_out_dir(slug)
                out_dir.mkdir(parents=True, exist_ok=True)
                if pipeline == "y2d":
                    subprocess.run(
                        [Y2D_PYTHON, str(ROOT_DIR / "scripts" / "y2d" / "pipeline.py"), "package", "--script", str(sp), "--publish-only"],
                        check=True,
                        cwd=str(ROOT_DIR),
                    )
                    pub_path = out_dir / "douyin_publish_info.txt"
                    text = pub_path.read_text(encoding="utf-8") if pub_path.is_file() else ""
                else:
                    pub_path = kp.write_douyin_publish_info(ep, out_dir)
                    text = pub_path.read_text(encoding="utf-8")
                self._send_json({
                    "ok": True,
                    "publishInfoText": text,
                    "publishCopy": _build_structured_publish_copy(ep, pipeline=pipeline),
                    "outDirName": out_dir.name,
                })
            except Exception as exc:
                self._send_error_json(f"生成发布文案失败: {exc}", 500)
            return

        # 启动单期渲染任务（自动路由 remotion 与 y2d 两条产线）
        if path == "/api/tasks/render":
            try:
                body = self._read_json_body()
                slug = str(body.get("slug") or "").strip()
                sp, pipeline = _find_episode_script(slug)
                if not sp:
                    self._send_error_json(f"找不到剧集 {slug}", 404)
                    return
                if pipeline == "y2d":
                    y2d_entry = str(ROOT_DIR / "scripts" / "y2d" / "pipeline.py")
                    if body.get("checkOnly"):
                        cmd = [Y2D_PYTHON, y2d_entry, "check", "--script", str(sp)]
                        label = f"合规质检(y2d) · {slug}"
                    elif body.get("coversOnly"):
                        cmd = [Y2D_PYTHON, y2d_entry, "package", "--script", str(sp), "--covers-only"]
                        label = f"重出四尺寸封面(y2d) · {slug}"
                    else:
                        cmd = [Y2D_PYTHON, y2d_entry, "run", "--script", str(sp), "--clean-temp"]
                        label = f"海外复刻全流程(y2d) · {slug}"
                    rec = _start_task("render", slug, label, cmd)
                else:
                    cmd = [sys.executable, str(ROOT_DIR / "scripts" / "pipeline.py"), "render", str(sp)]
                    if body.get("forceTts"):
                        cmd.append("--force-tts")
                    if body.get("bgm"):
                        cmd.extend(["--bgm", str(body["bgm"])])
                    if body.get("theme"):
                        cmd.extend(["--theme", str(body["theme"])])
                    rec = _start_task("render", slug, f"渲染成片 · {slug}", cmd)
                self._send_json({"ok": True, "task": rec.to_dict()})
            except RuntimeError as exc:
                self._send_error_json(str(exc), 409)
            except Exception as exc:
                self._send_error_json(f"启动渲染失败: {exc}", 500)
            return

        # 3秒极速单独重渲封面（支持 remotion 单封面 与 y2d 四尺寸封面）
        if path == "/api/tasks/cover":
            try:
                body = self._read_json_body()
                slug = str(body.get("slug") or "").strip()
                sp, pipeline = _find_episode_script(slug)
                if not sp:
                    self._send_error_json(f"找不到剧集 {slug}", 404)
                    return
                out_dir, _, _, _ = _resolve_out_dir(slug)
                out_dir.mkdir(parents=True, exist_ok=True)
                if pipeline == "y2d":
                    cmd = [Y2D_PYTHON, str(ROOT_DIR / "scripts" / "y2d" / "pipeline.py"), "package", "--script", str(sp), "--covers-only"]
                    rec = _start_task("cover", slug, f"重出四尺寸封面(y2d) · {slug}", cmd)
                else:
                    cmd = [sys.executable, str(ROOT_DIR / "scripts" / "pipeline.py"), "cover", str(sp), "--out", str(out_dir)]
                    rec = _start_task("cover", slug, f"极速重渲封面 · {slug}", cmd)
                self._send_json({"ok": True, "task": rec.to_dict()})
            except Exception as exc:
                self._send_error_json(f"启动封面渲染失败: {exc}", 500)
            return

        # 2秒无损替换 BGM
        if path == "/api/tasks/swap-bgm":
            try:
                body = self._read_json_body()
                slug = str(body.get("slug") or "").strip()
                bgm = str(body.get("bgm") or "random").strip()
                volume = float(body.get("volume") if body.get("volume") is not None else 0.24)
                sync_script = bool(body.get("syncScript", True))

                out_dir, _, _, _ = _resolve_out_dir(slug)
                final_mp4 = out_dir / f"{slug}_final.mp4"
                if not final_mp4.is_file():
                    self._send_error_json(f"未找到成片 {final_mp4.name}，请先渲染一次视频", 404)
                    return

                if sync_script and bgm != "random":
                    sp = EPISODES_DIR / slug / "script.json"
                    if sp.is_file():
                        ep = json.loads(sp.read_text(encoding="utf-8"))
                        ep["bgm"] = bgm
                        ep["bgmVolume"] = volume
                        _atomic_write_json(sp, ep)

                cmd = [
                    sys.executable,
                    str(ROOT_DIR / "scripts" / "pipeline.py"),
                    "swap-bgm",
                    str(final_mp4),
                    bgm,
                    "--volume",
                    str(volume),
                ]
                rec = _start_task("swap-bgm", slug, f"极速换 BGM · {slug} → {bgm}", cmd)
                self._send_json({"ok": True, "task": rec.to_dict()})
            except Exception as exc:
                self._send_error_json(f"换 BGM 失败: {exc}", 500)
            return

        # 批量增量渲染
        if path == "/api/tasks/batch-render":
            try:
                body = self._read_json_body()
                cmd = [sys.executable, str(ROOT_DIR / "scripts" / "pipeline.py"), "batch-render"]
                slugs = body.get("slugs") or []
                for s in slugs:
                    sp = EPISODES_DIR / str(s) / "script.json"
                    if sp.is_file():
                        cmd.append(str(sp))
                if body.get("force"):
                    cmd.append("--force")
                if body.get("forceTts"):
                    cmd.append("--force-tts")
                label = f"批量渲染 ({len(slugs)} 期)" if slugs else "批量增量渲染全部剧集"
                rec = _start_task("batch-render", "batch", label, cmd)
                self._send_json({"ok": True, "task": rec.to_dict()})
            except RuntimeError as exc:
                self._send_error_json(str(exc), 409)
            except Exception as exc:
                self._send_error_json(f"启动批量渲染失败: {exc}", 500)
            return

        # 启动 Remotion Studio
        if path == "/api/tasks/studio":
            try:
                with _TASK_LOCK:
                    for tid in reversed(TASK_ORDER):
                        if TASKS[tid].kind == "studio" and TASKS[tid].status == "running":
                            self._send_json({"ok": True, "task": TASKS[tid].to_dict(), "url": "http://localhost:3000"})
                            return
                rec = _start_task("studio", "studio", "Remotion Studio 预览服务", ["npm", "run", "studio"])
                self._send_json({"ok": True, "task": rec.to_dict(), "url": "http://localhost:3000"})
            except Exception as exc:
                self._send_error_json(f"启动 Remotion Studio 失败: {exc}", 500)
            return

        # 一键稀疏克隆拉取 GitHub 仓库官方 Demo 视频与高清截图
        m_gh = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/fetch-github-assets", path)
        if m_gh:
            slug = m_gh.group(1)
            sp, _ = _find_episode_script(slug)
            if not sp:
                self._send_error_json(f"找不到剧集 {slug}", 404)
                return
            try:
                body = self._read_json_body()
                repo_url = str(body.get("repoUrl") or "").strip()
                if not re.match(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?$", repo_url):
                    self._send_error_json("请输入标准 GitHub 仓库地址，例如 https://github.com/owner/repo", 400)
                    return
                cmd = [
                    sys.executable,
                    str(ROOT_DIR / "scripts" / "fetch_github_assets.py"),
                    "--repo",
                    repo_url,
                    "--slug",
                    slug,
                ]
                rec = _start_task(
                    "fetch-assets",
                    slug,
                    f"拉取 GitHub 素材 · {slug}",
                    cmd,
                    on_complete=lambda _r, s=slug: _invalidate_summary_cache(s),
                )
                _invalidate_summary_cache(slug)
                self._send_json({"ok": True, "task": rec.to_dict()}, status=202)
            except Exception as exc:
                self._send_error_json(f"启动素材拉取失败: {exc}", 500)
            return

        # 批量导入复盘指标（供双平台复盘页粘贴表格/CSV 一键回填）
        if path == "/api/metrics/batch":
            try:
                body = self._read_json_body()
                platform = str(body.get("platform") or "douyin").strip().lower()
                if platform not in ("douyin", "wechat"):
                    self._send_error_json("platform 必须是 douyin 或 wechat", 400)
                    return
                rows = body.get("rows") or []
                if not isinstance(rows, list) or not rows:
                    self._send_error_json("rows 不能为空", 400)
                    return
                metric_fields = ("views", "completionRate", "fiveSecRate", "twoSecBounce", "likes", "shares", "comments")

                def _mutate_batch(ws_meta: dict[str, Any]) -> list[str]:
                    updated: list[str] = []
                    for row in rows:
                        if not isinstance(row, dict):
                            continue
                        slug = str(row.get("slug") or "").strip()
                        if not slug:
                            continue
                        sp, pipeline = _find_episode_script(slug)
                        if not sp:
                            continue
                        _, is_pub, _, _ = _resolve_out_dir(slug)
                        target_plats = ["douyin", "wechat"] if pipeline == "y2d" else [platform]
                        cur = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), is_pub, target_plats)
                        changed = False
                        for field_name in metric_fields:
                            val = row.get(field_name)
                            if val is not None and val != "":
                                try:
                                    cur["metrics"][platform][field_name] = float(val) if field_name in ("completionRate", "fiveSecRate", "twoSecBounce") else int(float(val))
                                    changed = True
                                except (TypeError, ValueError):
                                    pass
                        if changed:
                            ws_meta.setdefault("episodes", {})[slug] = cur
                            updated.append(slug)
                    return updated

                _, updated_slugs = _update_workspace_meta(_mutate_batch)
                self._send_json({"ok": True, "updatedCount": len(updated_slugs), "updatedSlugs": updated_slugs})
            except Exception as exc:
                self._send_error_json(f"批量导入复盘数据失败: {exc}", 400)
            return

        # y2d 一鱼两吃：从 16:9 终版截取 9:16 抖音高潮引流短切
        if path == "/api/tasks/y2d-clip":
            try:
                body = self._read_json_body()
                slug = str(body.get("slug") or "").strip()
                sp, pipeline = _find_episode_script(slug)
                if not sp or pipeline != "y2d":
                    self._send_error_json(f"剧集 {slug} 不是 y2d 海外复刻产线", 400)
                    return
                out_dir, _, _, _ = _resolve_out_dir(slug)
                final_mp4 = out_dir / f"{slug}_final.mp4"
                if not final_mp4.is_file() and out_dir.is_dir():
                    cands = sorted(out_dir.glob("*_final.mp4"))
                    if cands:
                        final_mp4 = cands[0]
                if not final_mp4.is_file():
                    self._send_error_json("未找到 16:9 终版成片，请先完成全流程渲染", 404)
                    return
                start_s = float(body.get("start"))
                end_s = float(body.get("end"))
                line1 = str(body.get("line1") or "").strip()
                line2 = str(body.get("line2") or "").strip()
                if end_s <= start_s or not line1 or not line2:
                    self._send_error_json("请填写有效的起止秒数（end > start）及两行竖屏钩子标题", 400)
                    return
                cmd = [
                    Y2D_PYTHON,
                    str(ROOT_DIR / "scripts" / "y2d" / "pipeline.py"),
                    "clip",
                    "--video", str(final_mp4),
                    "--start", str(start_s),
                    "--end", str(end_s),
                    "--line1", line1,
                    "--line2", line2,
                ]
                if body.get("tag"):
                    cmd.extend(["--tag", str(body["tag"]).strip()])
                if body.get("cta"):
                    cmd.extend(["--cta", str(body["cta"]).strip()])
                rec = _start_task("y2d-clip", slug, f"9:16 高潮短切(y2d) · {slug}", cmd)
                self._send_json({"ok": True, "task": rec.to_dict()}, status=202)
            except Exception as exc:
                self._send_error_json(f"启动 9:16 短切失败: {exc}", 400)
            return

        # 清理 y2d 中间大文件（保留成片、封面、字幕与发布文案）
        m_clean = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/clean-temp", path)
        if m_clean:
            slug = m_clean.group(1)
            sp, pipeline = _find_episode_script(slug)
            if not sp or pipeline != "y2d":
                self._send_error_json("当前清理入口仅用于 y2d 海外复刻剧集（Remotion 干声母版用于 2 秒换 BGM）", 400)
                return
            try:
                cmd = [Y2D_PYTHON, str(ROOT_DIR / "scripts" / "y2d" / "pipeline.py"), "clean", "--ep", slug]
                rec = _start_task("clean", slug, f"清理中间产物(y2d) · {slug}", cmd)
                self._send_json({"ok": True, "task": rec.to_dict()}, status=202)
            except Exception as exc:
                self._send_error_json(f"清理失败: {exc}", 500)
            return

        # 抖音 CLI 扫码登录：发起 / 完成 / 退出
        if path == "/api/douyin/auth/login-begin":
            try:
                body = self._read_json_body() if int(self.headers.get("Content-Length") or "0") > 0 else {}
                cli_args = ["auth", "login", "--begin"]
                if body.get("force"):
                    cli_args.append("--force")
                rc, parsed, stderr = _run_douyin_cli_json(cli_args, timeout=45)
                data = parsed.get("data") if isinstance(parsed.get("data"), dict) else {}
                qr_raw = str(data.get("qr_image_path") or "").strip()
                has_qr = False
                if qr_raw and Path(qr_raw).is_file():
                    with _DOUYIN_QR_LOCK:
                        global _DOUYIN_QR_PATH
                        _DOUYIN_QR_PATH = Path(qr_raw).resolve()
                    has_qr = True
                status_str = str(data.get("status") or ("success" if parsed.get("ok") else "error"))
                err_msg = ""
                if not parsed.get("ok"):
                    err_obj = parsed.get("error")
                    err_msg = err_obj.get("message", "") if isinstance(err_obj, dict) else (stderr or "发起扫码失败")
                self._send_json({
                    "ok": bool(rc == 0 and parsed.get("ok")),
                    "status": status_str,
                    "hasQr": has_qr,
                    "qrUrl": f"/api/douyin/auth/qr?v={int(time.time() * 1000)}" if has_qr else None,
                    "expiresAt": str(data.get("expires_at") or ""),
                    "verificationUrl": str(data.get("verification_url") or ""),
                    "retryAfterSeconds": int(data.get("retry_after_seconds") or 3),
                    "error": err_msg,
                })
            except Exception as exc:
                self._send_error_json(f"发起抖音扫码登录失败: {exc}", 500)
            return

        if path == "/api/douyin/auth/login-complete":
            try:
                rc, parsed, stderr = _run_douyin_cli_json(["auth", "login", "--complete"], timeout=45)
                data = parsed.get("data") if isinstance(parsed.get("data"), dict) else {}
                status_str = str(data.get("status") or ("success" if parsed.get("ok") else "error"))
                if status_str == "success":
                    with _DOUYIN_QR_LOCK:
                        _DOUYIN_QR_PATH = None
                err_obj = parsed.get("error")
                err_msg = err_obj.get("message", "") if isinstance(err_obj, dict) else (stderr if rc != 0 else "")
                self._send_json({
                    "ok": bool(rc == 0 and parsed.get("ok")),
                    "status": status_str,
                    "loggedIn": status_str == "success",
                    "error": err_msg,
                })
            except Exception as exc:
                self._send_error_json(f"核对抖音登录状态失败: {exc}", 500)
            return

        if path == "/api/douyin/auth/logout":
            try:
                rc, parsed, stderr = _run_douyin_cli_json(["auth", "logout"], timeout=20)
                with _DOUYIN_QR_LOCK:
                    _DOUYIN_QR_PATH = None
                self._send_json({"ok": bool(rc == 0 and parsed.get("ok")), "error": stderr if rc != 0 else ""})
            except Exception as exc:
                self._send_error_json(f"退出抖音登录失败: {exc}", 500)
            return

        # 上传 / 替换当前剧集的自定义抖音封面图
        m_dy_cov = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/douyin-cover", path)
        if m_dy_cov:
            slug = m_dy_cov.group(1)
            sp, _ = _find_episode_script(slug)
            if not sp:
                self._send_error_json(f"找不到剧集 {slug}", 404)
                return
            try:
                raw_name = urllib.parse.unquote((qs.get("filename") or ["cover.jpeg"])[0])
                ext = Path(raw_name).suffix.lower()
                if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
                    self._send_error_json(f"封面格式不支持 {ext}（支持 jpg/jpeg/png/webp）", 400)
                    return
                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0 or length > 15 * 1024 * 1024:
                    self._send_error_json("封面图片大小须在 1B ~ 15MB 之间", 400)
                    return
                out_dir, _, _, _ = _resolve_out_dir(slug)
                out_dir.mkdir(parents=True, exist_ok=True)
                target_name = f"{slug}_cover.jpeg" if ext in (".jpg", ".jpeg") else f"{slug}_cover_custom{ext}"
                dest = out_dir / target_name
                fd, tmp_name = tempfile.mkstemp(prefix=".cover_", dir=str(out_dir))
                try:
                    with os.fdopen(fd, "wb") as out_f:
                        remaining = length
                        while remaining > 0:
                            chunk = self.rfile.read(min(65536, remaining))
                            if not chunk:
                                break
                            out_f.write(chunk)
                            remaining -= len(chunk)
                    os.replace(tmp_name, dest)
                except Exception:
                    if os.path.exists(tmp_name):
                        os.unlink(tmp_name)
                    raise
                _invalidate_summary_cache(slug)
                ver = int(dest.stat().st_mtime)
                cover_url = f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(dest.name)}?v={ver}"
                self._send_json({"ok": True, "coverName": dest.name, "coverUrl": cover_url})
            except Exception as exc:
                self._send_error_json(f"上传封面失败: {exc}", 500)
            return

        # 通过 douyin-open-cli 上传并投稿当前剧集到抖音
        m_dy_pub = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/douyin-publish", path)
        if m_dy_pub:
            slug = m_dy_pub.group(1)
            sp, pipeline = _find_episode_script(slug)
            if not sp:
                self._send_error_json(f"找不到剧集 {slug}", 404)
                return
            try:
                body = self._read_json_body()
                rec = _launch_douyin_publish_job(slug, pipeline, body)
                self._send_json({"ok": True, "task": rec.to_dict()}, status=202)
            except ValueError as exc:
                self._send_error_json(str(exc), 400)
            except FileNotFoundError as exc:
                self._send_error_json(str(exc), 404)
            except RuntimeError as exc:
                self._send_error_json(str(exc), 409)
            except Exception as exc:
                self._send_error_json(f"启动抖音 CLI 投稿失败: {exc}", 500)
            return

        # 创建抖音 CLI 本地定时发布任务
        m_dy_sched = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/douyin-schedule", path)
        if m_dy_sched:
            slug = m_dy_sched.group(1)
            sp, pipeline = _find_episode_script(slug)
            if not sp:
                self._send_error_json(f"找不到剧集 {slug}", 404)
                return
            try:
                body = self._read_json_body()
                scheduled_at = str(body.get("scheduledAt") or "").strip()
                if not scheduled_at:
                    self._send_error_json("请选择定时发布时间", 400)
                    return
                try:
                    dt = datetime.fromisoformat(scheduled_at)
                except ValueError:
                    self._send_error_json("定时时间格式无效，请重新选择", 400)
                    return
                sched_ts = dt.timestamp()
                if sched_ts <= time.time() + 15:
                    self._send_error_json("定时发布时间必须晚于当前时间", 400)
                    return
                text = str(body.get("text") or "")
                if not text.strip():
                    self._send_error_json("投稿文案不能为空", 400)
                    return
                if len(text) > 1000:
                    self._send_error_json(f"投稿文案共 {len(text)} 字，超出抖音 1000 字上限", 400)
                    return
                job = _add_douyin_schedule(
                    slug=slug,
                    scheduled_at=dt.strftime("%Y-%m-%d %H:%M"),
                    scheduled_ts=sched_ts,
                    payload={
                        "text": text,
                        "useCover": bool(body.get("useCover", True)),
                        "coverName": str(body.get("coverName") or "").strip(),
                        "coverTsp": body.get("coverTsp"),
                        "privateStatus": int(body.get("privateStatus", 0)),
                        "comment": str(body.get("comment") or "").strip(),
                        "autoArchive": bool(body.get("autoArchive", True)),
                    },
                )
                self._send_json({"ok": True, "schedule": job}, status=201)
            except Exception as exc:
                self._send_error_json(f"创建定时发布失败: {exc}", 500)
            return

        # 取消本地定时发布任务
        m_dy_sched_cancel = re.fullmatch(r"/api/douyin/schedules/([a-zA-Z0-9_-]+)/cancel", path)
        if m_dy_sched_cancel:
            job_id = m_dy_sched_cancel.group(1)
            ok = _cancel_douyin_schedule(job_id)
            self._send_json({"ok": ok})
            return

        # 取消任务
        m_cancel = re.fullmatch(r"/api/tasks/([a-zA-Z0-9_-]+)/cancel", path)
        if m_cancel:
            tid = m_cancel.group(1)
            ok = _cancel_task(tid)
            self._send_json({"ok": ok})
            return

        # ---------- 公众号图文与贴图 (mp) 路由 ----------
        if path == "/api/articles":
            try:
                body = self._read_json_body()
                slug = re.sub(r"[^a-z0-9_-]", "-", str(body.get("slug") or "").strip().lower()).strip("-_")
                if not slug or len(slug) < 2:
                    self._send_error_json("slug 需为至少 2 位的小写字母/数字/连字符", 400)
                    return
                art_dir = ARTICLES_DIR / slug
                if (art_dir / "article.json").exists():
                    self._send_error_json(f"文章 {slug} 已存在", 409)
                    return
                (art_dir / "assets").mkdir(parents=True, exist_ok=True)
                art_json, md_text, src_text = _build_starter_article(
                    slug=slug,
                    title=str(body.get("title") or slug).strip(),
                    track=str(body.get("track") or "bigtech_capital").strip(),
                    tier=str(body.get("tier") or "A").strip(),
                    kind=str(body.get("kind") or "article").strip(),
                    digest=str(body.get("digest") or "").strip(),
                    schedule_date_bjt=str(body.get("scheduleDateBjt") or "").strip(),
                    topic_id=str(body.get("topicId") or slug).strip(),
                    linked_episode=str(body.get("linkedEpisode") or "").strip(),
                )
                _atomic_write_json(art_dir / "article.json", art_json)
                (art_dir / "article.md").write_text(md_text, encoding="utf-8")
                (art_dir / "sources.md").write_text(src_text, encoding="utf-8")
                _invalidate_article_cache()
                ws_meta = _load_workspace_meta()
                summary = _summarize_article(art_dir / "article.json", ws_meta)
                self._send_json({"ok": True, "slug": slug, "summary": summary}, status=201)
            except Exception as exc:
                self._send_error_json(f"创建公众号文章失败: {exc}", 400)
            return

        m_art_val = re.fullmatch(r"/api/articles/([a-zA-Z0-9_-]+)/validate", path)
        if m_art_val:
            slug = m_art_val.group(1)
            try:
                body = self._read_json_body()
                art_data = body.get("article") if isinstance(body.get("article"), dict) else None
                md_text = body.get("markdown") if isinstance(body.get("markdown"), str) else None
                errs, warns, stats = mp_pipe.validate_article(slug, meta=art_data, md=md_text, art_dir=ARTICLES_DIR / slug)
                status = "error" if errs else ("warn" if warns else "ok")
                self._send_json({"validation": {"errors": errs, "warnings": warns, "status": status}, "stats": stats})
            except Exception as exc:
                self._send_error_json(f"文章预检失败: {exc}", 400)
            return

        m_art_up = re.fullmatch(r"/api/articles/([a-zA-Z0-9_-]+)/upload", path)
        if m_art_up:
            slug = m_art_up.group(1)
            art_dir = ARTICLES_DIR / slug
            if not (art_dir / "article.json").is_file():
                self._send_error_json("文章不存在", 404)
                return
            try:
                raw_name = urllib.parse.unquote((qs.get("filename") or ["image.png"])[0])
                ext = Path(raw_name).suffix.lower()
                if ext not in ALLOWED_ARTICLE_IMG_EXTS:
                    self._send_error_json(f"不支持的图片格式 {ext}", 400)
                    return
                safe_stem = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(raw_name).stem).strip("_") or "img"
                dest = art_dir / "assets" / f"{safe_stem}{ext}"
                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0 or length > 30 * 1024 * 1024:
                    self._send_error_json("图片大小须在 1B ~ 30MB 之间", 400)
                    return
                dest.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp_name = tempfile.mkstemp(prefix=".img_", dir=str(dest.parent))
                try:
                    with os.fdopen(fd, "wb") as out_f:
                        remaining = length
                        while remaining > 0:
                            chunk = self.rfile.read(min(65536, remaining))
                            if not chunk:
                                break
                            out_f.write(chunk)
                            remaining -= len(chunk)
                    os.replace(tmp_name, dest)
                except Exception:
                    if os.path.exists(tmp_name):
                        os.unlink(tmp_name)
                    raise
                _invalidate_article_cache(slug)
                ws_meta = _load_workspace_meta()
                summary = _summarize_article(art_dir / "article.json", ws_meta)
                self._send_json({"ok": True, "relPath": f"assets/{dest.name}", "summary": summary})
            except Exception as exc:
                self._send_error_json(f"上传图片失败: {exc}", 500)
            return

        m_art_build = re.fullmatch(r"/api/articles/([a-zA-Z0-9_-]+)/build", path)
        if m_art_build:
            slug = m_art_build.group(1)
            body = self._read_json_body() if int(self.headers.get("Content-Length") or "0") > 0 else {}
            rec = _launch_mp_build(slug, also_cover=bool(body.get("alsoCover", False)))
            self._send_json({"ok": True, "task": rec.to_dict()}, status=202)
            return

        m_art_cov = re.fullmatch(r"/api/articles/([a-zA-Z0-9_-]+)/cover", path)
        if m_art_cov:
            slug = m_art_cov.group(1)
            rec = _launch_mp_cover(slug)
            self._send_json({"ok": True, "task": rec.to_dict()}, status=202)
            return

        m_art_push = re.fullmatch(r"/api/articles/([a-zA-Z0-9_-]+)/push", path)
        if m_art_push:
            slug = m_art_push.group(1)
            body = self._read_json_body() if int(self.headers.get("Content-Length") or "0") > 0 else {}
            rec = _launch_mp_push(slug, dry_run=bool(body.get("dryRun", False)), force=bool(body.get("force", False)))
            self._send_json({"ok": True, "task": rec.to_dict()}, status=202)
            return

        m_art_open = re.fullmatch(r"/api/articles/([a-zA-Z0-9_-]+)/open-folder", path)
        if m_art_open:
            slug = m_art_open.group(1)
            target = ARTICLES_DIR / slug
            if not target.is_dir():
                self._send_error_json("文章目录不存在", 404)
                return
            subprocess.Popen(["open", str(target)])
            self._send_json({"ok": True, "path": str(target)})
            return

        m_art_derive = re.fullmatch(r"/api/articles/([a-zA-Z0-9_-]+)/derive-episode", path)
        if m_art_derive:
            slug = m_art_derive.group(1)
            body = self._read_json_body() if int(self.headers.get("Content-Length") or "0") > 0 else {}
            rec = _launch_derive_from_article(slug, target_slug=str(body.get("targetSlug") or "").strip())
            self._send_json({"ok": True, "task": rec.to_dict()}, status=202)
            return

        m_ep_derive = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/derive-article", path)
        if m_ep_derive:
            slug = m_ep_derive.group(1)
            body = self._read_json_body() if int(self.headers.get("Content-Length") or "0") > 0 else {}
            rec = _launch_derive_from_episode(slug, target_slug=str(body.get("targetSlug") or "").strip())
            self._send_json({"ok": True, "task": rec.to_dict()}, status=202)
            return

        self._send_error_json("未知 POST 路由", 404)



def run_server() -> None:
    host = os.environ.get("WORKBENCH_HOST", "127.0.0.1")
    port = int(os.environ.get("WORKBENCH_PORT") or os.environ.get("PORT") or "4180")
    _start_douyin_scheduler(_trigger_scheduled_douyin_job)
    server = ThreadingHTTPServer((host, port), WorkbenchHandler)
    shutting_down = threading.Event()

    def _handle_sigterm(_signum: int, _frame: Any) -> None:
        if shutting_down.is_set():
            return
        shutting_down.set()

        def _stop() -> None:
            _cleanup_running_tasks()
            server.shutdown()

        threading.Thread(target=_stop, daemon=True).start()

    signal.signal(signal.SIGTERM, _handle_sigterm)
    print(f"🚀 AI风向标 · 创作工作台已启动: http://{host}:{port}", flush=True)
    print(f"   工作区目录: {ROOT_DIR}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 创作工作台已停止", flush=True)
    finally:
        _cleanup_running_tasks()
        server.server_close()


if __name__ == "__main__":
    run_server()
