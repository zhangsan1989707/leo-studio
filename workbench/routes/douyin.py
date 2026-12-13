"""抖音 CLI 登录、二维码、自定义封面上传、立即投稿与定时发布路由。"""

from __future__ import annotations

import asyncio
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

from aiohttp import web

from routes.common import json_err, json_ok, read_json_body, save_uploaded_stream, serve_media_file
from services import episodes as ep_svc
from services import events as ev
from services.douyin_cli import _launch_douyin_publish_job, _resolve_douyin_cli, _run_douyin_cli_json
from services.douyin_scheduler import add_schedule, cancel_schedule, list_schedules
from services.episodes import _find_episode_script, _invalidate_summary_cache
from services.storage import resolve_out_dir


async def douyin_auth_status(_request: web.Request) -> web.Response:
    cli_bin = _resolve_douyin_cli()
    if not cli_bin:
        return json_ok({
            "installed": False,
            "cliPath": None,
            "loggedIn": False,
            "canPublish": False,
            "credentialStatus": "not_installed",
            "reauthorizationRequired": True,
            "error": "未检测到 douyin-open-cli，请先安装",
        })
    try:
        rc, parsed, stderr = await asyncio.to_thread(_run_douyin_cli_json, ["auth", "status"], 20)
        data = parsed.get("data") if isinstance(parsed.get("data"), dict) else {}
        missing = data.get("missing_scopes") or []
        return json_ok({
            "installed": True,
            "cliPath": cli_bin,
            "ok": bool(rc == 0 and parsed.get("ok")),
            "loggedIn": bool(data.get("logged_in")),
            "canPublish": bool(data.get("logged_in")) and ("video.create" not in missing),
            "credentialStatus": str(data.get("credential_status") or "unknown"),
            "openId": str(data.get("open_id") or ""),
            "expiresAt": str(data.get("expires_at") or ""),
            "missingScopes": missing,
            "reauthorizationRequired": bool(data.get("reauthorization_required", not data.get("logged_in"))),
            "error": stderr if rc != 0 else "",
        })
    except Exception as exc:
        return json_err(f"查询抖音登录状态失败: {exc}", 500)


async def douyin_auth_qr(_request: web.Request) -> web.StreamResponse:
    with ep_svc._DOUYIN_QR_LOCK:
        qr_path = ep_svc._DOUYIN_QR_PATH
    return serve_media_file(qr_path, no_cache=True)


async def douyin_login_begin(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        cli_args = ["auth", "login", "--begin"] + (["--force"] if body.get("force") else [])
        rc, parsed, stderr = await asyncio.to_thread(_run_douyin_cli_json, cli_args, 45)
        data = parsed.get("data") if isinstance(parsed.get("data"), dict) else {}
        qr_raw = str(data.get("qr_image_path") or "").strip()
        has_qr = False
        if qr_raw and Path(qr_raw).is_file():
            with ep_svc._DOUYIN_QR_LOCK:
                ep_svc._DOUYIN_QR_PATH = Path(qr_raw).resolve()
            has_qr = True
        status_str = str(data.get("status") or ("success" if parsed.get("ok") else "error"))
        err_obj = parsed.get("error")
        err_msg = "" if parsed.get("ok") else (err_obj.get("message", "") if isinstance(err_obj, dict) else (stderr or "发起扫码失败"))
        return json_ok({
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
        return json_err(f"发起抖音扫码登录失败: {exc}", 500)


async def douyin_login_complete(_request: web.Request) -> web.Response:
    try:
        rc, parsed, stderr = await asyncio.to_thread(_run_douyin_cli_json, ["auth", "login", "--complete"], 45)
        data = parsed.get("data") if isinstance(parsed.get("data"), dict) else {}
        status_str = str(data.get("status") or ("success" if parsed.get("ok") else "error"))
        if status_str == "success":
            with ep_svc._DOUYIN_QR_LOCK:
                ep_svc._DOUYIN_QR_PATH = None
        err_obj = parsed.get("error")
        err_msg = err_obj.get("message", "") if isinstance(err_obj, dict) else (stderr if rc != 0 else "")
        return json_ok({
            "ok": bool(rc == 0 and parsed.get("ok")),
            "status": status_str,
            "loggedIn": status_str == "success",
            "error": err_msg,
        })
    except Exception as exc:
        return json_err(f"核对抖音登录状态失败: {exc}", 500)


async def douyin_logout(_request: web.Request) -> web.Response:
    try:
        rc, parsed, stderr = await asyncio.to_thread(_run_douyin_cli_json, ["auth", "logout"], 20)
        with ep_svc._DOUYIN_QR_LOCK:
            ep_svc._DOUYIN_QR_PATH = None
        return json_ok({"ok": bool(rc == 0 and parsed.get("ok")), "error": stderr if rc != 0 else ""})
    except Exception as exc:
        return json_err(f"退出抖音登录失败: {exc}", 500)


async def upload_douyin_cover(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    if not _find_episode_script(slug)[0]:
        return json_err(f"找不到剧集 {slug}", 404)
    try:
        raw_name = urllib.parse.unquote(request.rel_url.query.get("filename", "cover.jpeg"))
        ext = Path(raw_name).suffix.lower()
        if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
            return json_err(f"封面格式不支持 {ext}（支持 jpg/jpeg/png/webp）", 400)
        out_dir, _, _, _ = resolve_out_dir(slug)
        target_name = f"{slug}_cover.jpeg" if ext in (".jpg", ".jpeg") else f"{slug}_cover_custom{ext}"
        dest = out_dir / target_name
        await save_uploaded_stream(request, dest, max_bytes=15 * 1024 * 1024, prefix=".cover_")
        _invalidate_summary_cache(slug)
        ver = int(dest.stat().st_mtime)
        return json_ok({
            "ok": True,
            "coverName": dest.name,
            "coverUrl": f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(dest.name)}?v={ver}",
        })
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"上传封面失败: {exc}", 500)


async def publish_douyin_cli(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    sp, pipeline = _find_episode_script(slug)
    if not sp:
        return json_err(f"找不到剧集 {slug}", 404)
    try:
        body = await read_json_body(request)
        rec = _launch_douyin_publish_job(slug, pipeline, body)
        return json_ok({"ok": True, "task": rec.to_dict()}, status=202)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except FileNotFoundError as exc:
        return json_err(str(exc), 404)
    except RuntimeError as exc:
        return json_err(str(exc), 409)
    except Exception as exc:
        return json_err(f"启动抖音 CLI 投稿失败: {exc}", 500)


async def get_douyin_schedules(request: web.Request) -> web.Response:
    slug_filter = request.rel_url.query.get("slug", "").strip() or None
    return json_ok({"schedules": list_schedules(slug_filter)})


async def create_douyin_schedule(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    if not _find_episode_script(slug)[0]:
        return json_err(f"找不到剧集 {slug}", 404)
    try:
        body = await read_json_body(request)
        scheduled_at = str(body.get("scheduledAt") or "").strip()
        if not scheduled_at:
            return json_err("请选择定时发布时间", 400)
        try:
            dt = datetime.fromisoformat(scheduled_at)
        except ValueError:
            return json_err("定时时间格式无效，请重新选择", 400)
        sched_ts = dt.timestamp()
        if sched_ts <= time.time() + 15:
            return json_err("定时发布时间必须晚于当前时间", 400)
        text = str(body.get("text") or "")
        if not text.strip():
            return json_err("投稿文案不能为空", 400)
        if len(text) > 1000:
            return json_err(f"投稿文案共 {len(text)} 字，超出抖音 1000 字上限", 400)
        comment_val = str(body.get("comment") or body.get("commentText") or "").strip()
        job = add_schedule(
            slug=slug,
            scheduled_at=dt.strftime("%Y-%m-%d %H:%M"),
            scheduled_ts=sched_ts,
            payload={
                "text": text,
                "useCover": bool(body.get("useCover", True)),
                "coverName": str(body.get("coverName") or "").strip(),
                "coverTsp": body.get("coverTsp"),
                "privateStatus": int(body.get("privateStatus", 0)),
                "sendComment": bool(body.get("sendComment", False)),
                "comment": comment_val,
                "commentText": comment_val,
                "autoArchive": bool(body.get("autoArchive", True)),
                "dryRun": bool(body.get("dryRun", False)),
            },
        )
        ev.emit("douyin.schedule", {"slug": slug})
        return json_ok({"ok": True, "schedule": job}, status=201)
    except Exception as exc:
        return json_err(f"创建定时任务失败: {exc}", 500)


async def cancel_douyin_schedule(request: web.Request) -> web.Response:
    job_id = request.match_info["job_id"]
    ok = cancel_schedule(job_id)
    if ok:
        ev.emit("douyin.schedule", {"jobId": job_id})
    return json_ok({"ok": ok})


def setup_douyin_routes(app: web.Application) -> None:
    slug_re = r"{slug:[a-zA-Z0-9_-]+}"
    app.router.add_get("/api/douyin/auth/status", douyin_auth_status)
    app.router.add_get("/api/douyin/auth/qr", douyin_auth_qr)
    app.router.add_post("/api/douyin/auth/login-begin", douyin_login_begin)
    app.router.add_post("/api/douyin/auth/login-complete", douyin_login_complete)
    app.router.add_post("/api/douyin/auth/logout", douyin_logout)
    app.router.add_post(f"/api/episodes/{slug_re}/douyin-cover", upload_douyin_cover)
    app.router.add_post(f"/api/episodes/{slug_re}/douyin-publish", publish_douyin_cli)
    app.router.add_get("/api/douyin/schedules", get_douyin_schedules)
    app.router.add_post(f"/api/episodes/{slug_re}/douyin-schedule", create_douyin_schedule)
    app.router.add_post(r"/api/douyin/schedules/{job_id:[a-zA-Z0-9_-]+}/cancel", cancel_douyin_schedule)
