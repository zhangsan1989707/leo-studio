"""参考视频（抖音下载、本地上传、逐帧切镜分析、拆解笔记与 Cookie 设置）API 路由。"""

from __future__ import annotations

import asyncio
import urllib.parse
from pathlib import Path

from aiohttp import web

from routes.common import json_err, json_ok, open_in_finder, read_json_body, save_uploaded_stream
from services import references as ref_svc

ALLOWED_VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}


async def list_references(_request: web.Request) -> web.Response:
    items = await asyncio.to_thread(ref_svc.list_references)
    cookie_status = await asyncio.to_thread(ref_svc.get_cookie_status, verify=False)
    wx_status = await asyncio.to_thread(ref_svc.get_wx_downloader_status)
    return json_ok({"references": items, "cookie": cookie_status, "wxStatus": wx_status})


async def get_reference(request: web.Request) -> web.Response:
    ref_id = request.match_info["ref_id"]
    if not ref_svc.is_valid_ref_id(ref_id):
        return json_err("非法的参考视频 ID", 400)
    detail = await asyncio.to_thread(ref_svc.get_reference_detail, ref_id)
    if not detail:
        return json_err(f"找不到参考视频 {ref_id}", 404)
    return json_ok(detail)


async def download_douyin_reference(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        raw_input = str(body.get("input") or body.get("url") or "").strip()
        if not raw_input:
            return json_err("请粘贴抖音或微信视频号分享链接/文案", 400)
        scene_threshold = float(body.get("sceneThreshold") or 0.3)
        sample_fps = float(body.get("sampleFps") or 1.0)
        rec = ref_svc.launch_douyin_download_task(
            raw_input,
            scene_threshold=scene_threshold,
            sample_fps=sample_fps,
        )
        return json_ok({"ok": True, "task": rec.to_dict()}, status=202)
    except Exception as exc:
        return json_err(f"启动参考视频下载任务失败: {exc}", 500)


async def upload_local_reference(request: web.Request) -> web.Response:
    try:
        raw_name = urllib.parse.unquote(request.rel_url.query.get("filename", "video.mp4"))
        ext = Path(raw_name).suffix.lower() or ".mp4"
        if ext not in ALLOWED_VIDEO_EXTS:
            return json_err(f"不支持的视频格式 {ext}（支持 mp4/mov/m4v/webm/mkv）", 400)
        scene_threshold = float(request.rel_url.query.get("sceneThreshold") or 0.3)
        sample_fps = float(request.rel_url.query.get("sampleFps") or 1.0)
        ref_id, dest = ref_svc.create_uploaded_reference(raw_name)
        await save_uploaded_stream(request, dest, max_bytes=300 * 1024 * 1024, prefix=".ref_")
        rec = ref_svc.launch_analyze_task(ref_id, scene_threshold=scene_threshold, sample_fps=sample_fps)
        return json_ok({"ok": True, "id": ref_id, "task": rec.to_dict()}, status=202)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"上传参考视频失败: {exc}", 500)


async def reanalyze_reference(request: web.Request) -> web.Response:
    ref_id = request.match_info["ref_id"]
    if not ref_svc.is_valid_ref_id(ref_id):
        return json_err("非法的参考视频 ID", 400)
    try:
        body = await read_json_body(request)
        scene_threshold = float(body.get("sceneThreshold") or 0.3)
        sample_fps = float(body.get("sampleFps") or 1.0)
        rec = ref_svc.launch_analyze_task(ref_id, scene_threshold=scene_threshold, sample_fps=sample_fps)
        return json_ok({"ok": True, "task": rec.to_dict()}, status=202)
    except FileNotFoundError as exc:
        return json_err(str(exc), 404)
    except Exception as exc:
        return json_err(f"启动重新分析失败: {exc}", 500)


async def save_reference_breakdown(request: web.Request) -> web.Response:
    ref_id = request.match_info["ref_id"]
    if not ref_svc.is_valid_ref_id(ref_id):
        return json_err("非法的参考视频 ID", 400)
    try:
        body = await read_json_body(request)
        saved = await asyncio.to_thread(ref_svc.save_breakdown, ref_id, body)
        return json_ok({"ok": True, "breakdown": saved})
    except FileNotFoundError as exc:
        return json_err(str(exc), 404)
    except Exception as exc:
        return json_err(f"保存拆解笔记失败: {exc}", 500)


async def open_reference_folder(request: web.Request) -> web.Response:
    ref_id = request.match_info["ref_id"]
    if not ref_svc.is_valid_ref_id(ref_id):
        return json_err("非法的参考视频 ID", 400)
    ref_dir = ref_svc.get_ref_dir(ref_id)
    if not ref_dir.is_dir():
        return json_err(f"找不到目录 {ref_id}", 404)
    return open_in_finder(ref_dir)


async def delete_reference(request: web.Request) -> web.Response:
    ref_id = request.match_info["ref_id"]
    if not ref_svc.is_valid_ref_id(ref_id):
        return json_err("非法的参考视频 ID", 400)
    ok = await asyncio.to_thread(ref_svc.delete_reference, ref_id)
    return json_ok({"ok": ok})


async def get_cookie_status(request: web.Request) -> web.Response:
    verify = request.rel_url.query.get("verify") in ("1", "true", "yes")
    status = await asyncio.to_thread(ref_svc.get_cookie_status, verify=verify)
    return json_ok(status)


async def update_cookie(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        cookie = str(body.get("cookie") or "").strip()
        ua = str(body.get("userAgent") or "").strip()
        status = await asyncio.to_thread(ref_svc.save_cookie_config, cookie, ua, "manual")
        return json_ok({"ok": True, "cookie": status})
    except Exception as exc:
        return json_err(f"保存 Cookie 失败: {exc}", 500)


async def import_legacy_cookie(_request: web.Request) -> web.Response:
    try:
        status = await asyncio.to_thread(ref_svc.import_legacy_cookie)
        return json_ok({"ok": True, "cookie": status})
    except FileNotFoundError as exc:
        return json_err(str(exc), 404)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"导入旧项目 Cookie 失败: {exc}", 500)


async def get_wx_status(_request: web.Request) -> web.Response:
    status = await asyncio.to_thread(ref_svc.get_wx_downloader_status)
    return json_ok(status)


async def start_wx_login(_request: web.Request) -> web.Response:
    try:
        rec = ref_svc.launch_wx_downloader_login_task()
        return json_ok({"ok": True, "task": rec.to_dict()}, status=202)
    except FileNotFoundError as exc:
        return json_err(str(exc), 404)
    except RuntimeError as exc:
        return json_err(str(exc), 409)
    except Exception as exc:
        return json_err(f"唤起视频号扫码登录失败: {exc}", 500)


async def start_cookie_qr_login(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        timeout_sec = int(body.get("timeoutSec") or 180)
        rec = ref_svc.launch_cookie_login_task(timeout_sec=timeout_sec)
        return json_ok({"ok": True, "task": rec.to_dict()}, status=202)
    except FileNotFoundError as exc:
        return json_err(str(exc), 404)
    except RuntimeError as exc:
        return json_err(str(exc), 409)
    except Exception as exc:
        return json_err(f"启动抖音扫码登录失败: {exc}", 500)


def setup_reference_routes(app: web.Application) -> None:
    ref_re = r"{ref_id:[a-zA-Z0-9_-]+}"
    app.router.add_get("/api/references", list_references)
    app.router.add_post("/api/references/download", download_douyin_reference)
    app.router.add_post("/api/references/upload", upload_local_reference)
    app.router.add_get("/api/references/cookie/status", get_cookie_status)
    app.router.add_put("/api/references/cookie", update_cookie)
    app.router.add_post("/api/references/cookie/import-legacy", import_legacy_cookie)
    app.router.add_post("/api/references/cookie/login", start_cookie_qr_login)
    app.router.add_get("/api/references/wx/status", get_wx_status)
    app.router.add_post("/api/references/wx/login", start_wx_login)
    app.router.add_get(f"/api/references/{ref_re}", get_reference)
    app.router.add_post(f"/api/references/{ref_re}/analyze", reanalyze_reference)
    app.router.add_put(f"/api/references/{ref_re}/breakdown", save_reference_breakdown)
    app.router.add_post(f"/api/references/{ref_re}/open-folder", open_reference_folder)
    app.router.add_delete(f"/api/references/{ref_re}", delete_reference)
