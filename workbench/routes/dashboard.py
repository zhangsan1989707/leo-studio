"""多平台数据看板 API 路由：总览查询、一键同步、通用数据接入、自定义平台注册与单条指标补录。"""

from __future__ import annotations

import asyncio

from aiohttp import web

from routes.common import json_err, json_ok, read_json_body
from services import dashboard as dash_svc
from services import events as ev


async def get_dashboard(request: web.Request) -> web.Response:
    platform = request.rel_url.query.get("platform", "all").strip() or "all"
    try:
        payload = await asyncio.to_thread(dash_svc.build_dashboard_payload, platform)
        return json_ok(payload)
    except Exception as exc:
        return json_err(f"加载数据看板失败: {exc}", 500)


async def post_dashboard_sync(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        targets = body.get("platforms")
        if targets is not None and not isinstance(targets, list):
            return json_err("platforms 参数必须为字符串数组", 400)
        res = await asyncio.to_thread(dash_svc.sync_platforms, targets)
        ev.emit("dashboard.updated", {"date": res.get("date")})
        return json_ok(res)
    except Exception as exc:
        return json_err(f"同步平台数据失败: {exc}", 500)


async def post_dashboard_ingest(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        platform_id = str(body.get("platform") or "").strip()
        rows = body.get("items") or body.get("rows") or []
        snapshot_date = str(body.get("date") or "").strip() or None
        if not platform_id:
            return json_err("缺少 platform 参数", 400)
        if not isinstance(rows, list) or not rows:
            return json_err("items 参数必须为非空数组", 400)
        res = await asyncio.to_thread(dash_svc.ingest_items, platform_id, rows, snapshot_date)
        ev.emit("dashboard.updated", {"platform": platform_id})
        return json_ok(res)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"导入数据失败: {exc}", 500)


async def get_dashboard_platforms(_request: web.Request) -> web.Response:
    return json_ok({"platforms": await asyncio.to_thread(dash_svc.list_platforms)})


async def post_dashboard_platform(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        entry = await asyncio.to_thread(dash_svc.register_custom_platform, body)
        ev.emit("dashboard.updated", {"platform": entry["id"]})
        return json_ok({"ok": True, "platform": entry}, status=201)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"注册自定义平台失败: {exc}", 500)


async def delete_dashboard_platform(request: web.Request) -> web.Response:
    pid = request.match_info["platform_id"]
    try:
        ok = await asyncio.to_thread(dash_svc.delete_custom_platform, pid)
        if ok:
            ev.emit("dashboard.updated", {"platform": pid})
        return json_ok({"ok": ok})
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"删除平台失败: {exc}", 500)


async def get_dashboard_snapshots(_request: web.Request) -> web.Response:
    dates = await asyncio.to_thread(dash_svc.list_snapshot_dates)
    return json_ok({"dates": dates})


async def put_dashboard_item(request: web.Request) -> web.Response:
    pid = request.match_info["platform_id"]
    item_id = request.match_info["item_id"]
    try:
        body = await read_json_body(request)
        res = await asyncio.to_thread(dash_svc.update_single_item, pid, item_id, body)
        ev.emit("dashboard.updated", {"platform": pid, "itemId": item_id})
        return json_ok(res)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"更新单条作品指标失败: {exc}", 500)


async def post_dashboard_rec_dismiss(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        res = await asyncio.to_thread(
            dash_svc.dismiss_recommendation,
            str(body.get("platform") or ""),
            str(body.get("kind") or ""),
            str(body.get("slug") or ""),
            str(body.get("title") or ""),
        )
        ev.emit("dashboard.updated", {"platform": body.get("platform")})
        return json_ok(res)
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"跳过推荐失败: {exc}", 500)


async def post_dashboard_rec_restore(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        plat = str(body.get("platform") or "").strip() or None
        res = await asyncio.to_thread(dash_svc.restore_dismissed_recommendations, plat)
        ev.emit("dashboard.updated", {"platform": plat or "all"})
        return json_ok(res)
    except Exception as exc:
        return json_err(f"恢复跳过推荐失败: {exc}", 500)


async def post_dashboard_tomorrow_plan_action(request: web.Request) -> web.Response:
    """S1.5.4: 人工确认/延后/插队/替换/取消确认明日预排条目（写入 content_platform_targets，绝不自动发布）。"""
    try:
        from routes.growth import DEFAULT_GROWTH_DB_PATH, GROWTH_DB_KEY
        from services.growth.db import GrowthDB
        from services.growth.repo.content import ContentRepo

        body = await read_json_body(request)
        content_id = str(body.get("contentId") or body.get("content_id") or "").strip()
        platform = str(body.get("platform") or "").strip()
        action = str(body.get("action") or "").strip().lower()
        planned_date = str(body.get("plannedDate") or body.get("planned_date") or "").strip() or None
        reason = str(body.get("reason") or "").strip() or None
        title = str(body.get("title") or "").strip() or None
        slug = str(body.get("slug") or "").strip() or None
        asset_type = str(body.get("assetType") or body.get("asset_type") or "").strip() or None
        confirmed_by = str(body.get("confirmedBy") or "workbench_user").strip() or "workbench_user"

        if not content_id or not platform or not action:
            return json_err("缺少必要参数 contentId / platform / action", 400)

        custom_db = request.app.get(GROWTH_DB_KEY)
        db = custom_db if (custom_db is not None and hasattr(custom_db, "write_tx")) else GrowthDB(DEFAULT_GROWTH_DB_PATH)
        repo = ContentRepo(db)

        def _exec() -> dict:
            from datetime import datetime, timedelta, timezone

            eff_date = planned_date or (
                datetime.now(timezone(timedelta(hours=8))) + timedelta(days=1)
            ).strftime("%Y-%m-%d")
            return repo.record_manual_plan_action(
                content_id=content_id,
                platform=platform,
                title=title or content_id,
                action=action,
                target_date=eff_date,
                reason=reason,
                local_slug=slug,
                asset_type=asset_type or ("article" if platform in ("wechat_mp", "toutiao") else "short_video"),
                actor=confirmed_by,
            )

        target = await asyncio.to_thread(_exec)
        ev.emit("dashboard.updated", {"platform": platform, "action": action, "contentId": content_id})
        return json_ok({"ok": True, "target": target})
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"更新明日预排人工操作失败: {exc}", 500)


def setup_dashboard_routes(app: web.Application) -> None:
    app.router.add_get("/api/dashboard", get_dashboard)
    app.router.add_post("/api/dashboard/sync", post_dashboard_sync)
    app.router.add_post("/api/dashboard/ingest", post_dashboard_ingest)
    app.router.add_get("/api/dashboard/platforms", get_dashboard_platforms)
    app.router.add_post("/api/dashboard/platforms", post_dashboard_platform)
    app.router.add_delete(r"/api/dashboard/platforms/{platform_id:[a-z0-9_-]+}", delete_dashboard_platform)
    app.router.add_get("/api/dashboard/snapshots", get_dashboard_snapshots)
    app.router.add_put(r"/api/dashboard/items/{platform_id:[a-z0-9_-]+}/{item_id:.+}", put_dashboard_item)
    app.router.add_post("/api/dashboard/recommendations/dismiss", post_dashboard_rec_dismiss)
    app.router.add_post("/api/dashboard/recommendations/restore", post_dashboard_rec_restore)
    app.router.add_post("/api/dashboard/tomorrow-plan/action", post_dashboard_tomorrow_plan_action)
