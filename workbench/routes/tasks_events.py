"""总览/引导、后台任务、热点雷达、事件聚合与 SSE 实时流路由。"""

from __future__ import annotations

import asyncio
import json
import sys
from typing import Any

from aiohttp import web

from routes.common import (
    EPISODES_DIR,
    ROOT_DIR,
    Y2D_PYTHON,
    json_err,
    json_ok,
    json_with_etag,
    read_json_body,
)
from services import events as ev
from services.articles import build_bjt_schedule_strip, list_all_articles
from services.episodes import (
    SCENE_TYPES,
    THEMES_INFO,
    _find_episode_script,
    _invalidate_summary_cache,
    _load_bgm_catalog,
    _parse_ideas,
    _resolve_final_mp4,
    _summarize_episode,
    delete_bgm_track,
    get_available_voices,
    list_all_episodes,
    slim_episode_summary,
)
from services.storage import DOCU_ENGINE_DIR, DOCU_OUT_DIR, atomic_write_json, load_workspace_meta, resolve_out_dir
from services.tasks import cancel_task, find_running_task, get_task_snapshot, list_recent_tasks, start_task
from services.wechat_mp import get_mp_status


def _lazy_trend_scout() -> Any:
    import trend_scout
    return trend_scout


def _lazy_aihot() -> Any:
    import aihot_client
    return aihot_client


def _on_episode_task_done(slug: str) -> Any:
    def _cb(_rec: Any) -> None:
        _invalidate_summary_cache(slug)
        sp, _ = _find_episode_script(slug)
        if sp:
            summary = _summarize_episode(sp, load_workspace_meta())
            ev.next_rev()
            ev.emit("episode.patch", {"slug": slug, "summary": slim_episode_summary(summary)})
    return _cb


def _read_workbench_version() -> str:
    pkg_path = ROOT_DIR / "package.json"
    try:
        data = json.loads(pkg_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("version"):
            return str(data["version"])
    except Exception:
        pass
    return "2.5.0"


async def get_bootstrap(request: web.Request) -> web.Response:
    """静态字典配置（ETag 协商缓存），不再随 overview 重复下发。"""
    payload = {
        "version": _read_workbench_version(),
        "bgmCatalog": _load_bgm_catalog(),
        "themes": THEMES_INFO,
        "voices": get_available_voices(),
        "sceneTypes": SCENE_TYPES,
        "workspaceRoot": str(ROOT_DIR),
    }
    return json_with_etag(request, payload, cache_control="no-cache")


async def delete_bgm(request: web.Request) -> web.Response:
    """删除内置或抖音曲库中的指定音频文件并更新 catalog.json。"""
    try:
        body = await read_json_body(request)
        track_id = str(body.get("id") or "").strip()
        if not track_id:
            return json_err("缺少曲目 id 参数", 400)
        res = await asyncio.to_thread(delete_bgm_track, track_id)
        catalog = await asyncio.to_thread(_load_bgm_catalog)
        ev.next_rev()
        ev.emit("bgm.updated", {"deletedId": res["deletedId"]})
        return json_ok({**res, "bgmCatalog": catalog})
    except ValueError as exc:
        return json_err(str(exc), 400)
    except FileNotFoundError as exc:
        return json_err(str(exc), 404)
    except Exception as exc:
        return json_err(f"删除音频失败: {exc}", 500)


async def get_overview(request: web.Request) -> web.Response:
    """总览列表：默认返回 Slim Summary + ETag/gzip，支持 ?full=1 兼容旧调用方。"""
    q = request.rel_url.query
    slim = q.get("full", "0") not in ("1", "true")
    include_static = q.get("lite", "0") not in ("1", "true")

    def _build() -> dict[str, Any]:
        ws_meta = load_workspace_meta()
        episodes = list_all_episodes(ws_meta, slim=slim)
        articles = list_all_articles(ws_meta)
        existing_slugs = {e["dirSlug"] for e in episodes}
        ideas = _parse_ideas(existing_slugs, ws_meta)
        payload: dict[str, Any] = {
            "rev": ev.current_rev(),
            "episodes": episodes,
            "articles": articles,
            "bjtScheduleStrip": build_bjt_schedule_strip(articles, days=7),
            "mpStatus": get_mp_status(),
            "ideas": ideas,
            "tasks": list_recent_tasks(tail_logs=5),
        }
        if include_static:
            payload.update({
                "bgmCatalog": _load_bgm_catalog(),
                "themes": THEMES_INFO,
                "voices": get_available_voices(),
                "sceneTypes": SCENE_TYPES,
                "workspaceRoot": str(ROOT_DIR),
            })
        return payload

    data = await asyncio.to_thread(_build)
    return json_with_etag(request, data, cache_control="no-cache")


async def stream_events(request: web.Request) -> web.StreamResponse:
    """单条 SSE 实时通道：推送 task.log / task.update / episode.patch / article.patch / douyin.schedule。"""
    resp = web.StreamResponse(
        status=200,
        headers={
            "Content-Type": "text/event-stream; charset=utf-8",
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
    await resp.prepare(request)
    q = ev.subscribe()
    try:
        await resp.write(f"event: connected\ndata: {json.dumps({'rev': ev.current_rev()})}\n\n".encode("utf-8"))
        while True:
            try:
                frame = await asyncio.wait_for(q.get(), timeout=20.0)
            except asyncio.TimeoutError:
                frame = ev.heartbeat_frame()
            await resp.write(frame.encode("utf-8"))
    except (asyncio.CancelledError, ConnectionResetError, BrokenPipeError):
        pass
    finally:
        ev.unsubscribe(q)
    return resp


async def list_tasks(_request: web.Request) -> web.Response:
    return json_ok({"tasks": list_recent_tasks(tail_logs=20)})


async def get_task(request: web.Request) -> web.Response:
    tid = request.match_info["tid"]
    try:
        since = max(0, int(request.rel_url.query.get("since", "0") or 0))
    except ValueError:
        return json_err("since 参数必须为非负整数", 400)
    snap = get_task_snapshot(tid, since=since)
    if not snap:
        return json_err("任务不存在", 404)
    return json_ok(snap)


async def cancel_task_route(request: web.Request) -> web.Response:
    return json_ok({"ok": cancel_task(request.match_info["tid"])})


async def start_render(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        slug = str(body.get("slug") or "").strip()
        sp, pipeline = _find_episode_script(slug)
        if not sp:
            return json_err(f"找不到剧集 {slug}", 404)
        if pipeline == "docu":
            cmd = ["/opt/homebrew/bin/npm", "--prefix", str(DOCU_ENGINE_DIR), "run", "render", "--", slug]
            label = f"横屏纪录片全流程(docu) · {slug}"
        elif pipeline == "y2d":
            y2d_entry = str(ROOT_DIR / "scripts" / "y2d" / "pipeline.py")
            if body.get("checkOnly"):
                cmd, label = [Y2D_PYTHON, y2d_entry, "check", "--script", str(sp)], f"合规质检(y2d) · {slug}"
            elif body.get("coversOnly"):
                cmd, label = [Y2D_PYTHON, y2d_entry, "package", "--script", str(sp), "--covers-only"], f"重出四尺寸封面(y2d) · {slug}"
            else:
                cmd, label = [Y2D_PYTHON, y2d_entry, "run", "--script", str(sp), "--clean-temp"], f"海外复刻全流程(y2d) · {slug}"
        else:
            cmd = [Y2D_PYTHON, str(ROOT_DIR / "scripts" / "pipeline.py"), "render", str(sp)]
            if body.get("commercial"):
                cmd.append("--commercial")
            if body.get("forceTts"):
                cmd.append("--force-tts")
            if body.get("bgm"):
                cmd.extend(["--bgm", str(body["bgm"])])
            if body.get("theme"):
                cmd.extend(["--theme", str(body["theme"])])
            label = f"商业动态渲染 · {slug}" if body.get("commercial") else f"渲染成片 · {slug}"
        rec = start_task("render", slug, label, cmd, on_complete=_on_episode_task_done(slug))
        return json_ok({"ok": True, "task": rec.to_dict()})
    except RuntimeError as exc:
        return json_err(str(exc), 409)
    except Exception as exc:
        return json_err(f"启动渲染失败: {exc}", 500)


async def start_cover(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        slug = str(body.get("slug") or "").strip()
        sp, pipeline = _find_episode_script(slug)
        if not sp:
            return json_err(f"找不到剧集 {slug}", 404)
        out_dir, _, _, _ = resolve_out_dir(slug)
        out_dir.mkdir(parents=True, exist_ok=True)
        if pipeline == "docu":
            num = slug[:3]
            if not num.isdigit() or len(num) != 3:
                return json_err(f"非法的 docu 剧集编号: {slug}", 400)
            browser_flag = ' --browser-executable=/tmp/chrome-single.sh' if Path('/tmp/chrome-single.sh').is_file() else ''
            cmd = [
                "bash", "-lc",
                f'export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH" && cd "{DOCU_ENGINE_DIR}" && npx remotion still Ep{num}Cover "{out_dir}/cover.png"{browser_flag} --log=error && npx remotion still Ep{num}CoverLandscape "{out_dir}/cover-landscape.png"{browser_flag} --log=error',
            ]
            label = f"重渲双封面 3:4+4:3 (docu) · {slug}"
        elif pipeline == "y2d":
            cmd = [Y2D_PYTHON, str(ROOT_DIR / "scripts" / "y2d" / "pipeline.py"), "package", "--script", str(sp), "--covers-only"]
            label = f"重出四尺寸封面(y2d) · {slug}"
        else:
            cmd = [Y2D_PYTHON, str(ROOT_DIR / "scripts" / "pipeline.py"), "cover", str(sp), "--out", str(out_dir)]
            label = f"极速重渲封面 · {slug}"
        rec = start_task("cover", slug, label, cmd, on_complete=_on_episode_task_done(slug))
        return json_ok({"ok": True, "task": rec.to_dict()})
    except Exception as exc:
        return json_err(f"启动封面渲染失败: {exc}", 500)


async def start_swap_bgm(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        slug = str(body.get("slug") or "").strip()
        bgm = str(body.get("bgm") or "random").strip()
        try:
            volume = max(0.0, min(1.0, float(body.get("volume") if body.get("volume") is not None else 0.24)))
        except (TypeError, ValueError):
            return json_err("volume 参数必须为 0~1 之间的数字", 400)
        _, pipeline = _find_episode_script(slug)
        out_dir, _, _, _ = resolve_out_dir(slug)
        final_mp4 = _resolve_final_mp4(out_dir, slug, pipeline=pipeline or "remotion")
        if not final_mp4.is_file():
            return json_err(f"未找到成片 {final_mp4.name}，请先渲染一次视频", 404)
        if bool(body.get("syncScript", True)) and bgm != "random":
            sp = EPISODES_DIR / slug / "script.json"
            if sp.is_file():
                ep = json.loads(sp.read_text(encoding="utf-8"))
                ep["bgm"], ep["bgmVolume"] = bgm, volume
                atomic_write_json(sp, ep)
        cmd = [Y2D_PYTHON, str(ROOT_DIR / "scripts" / "pipeline.py"), "swap-bgm", str(final_mp4), bgm, "--volume", str(volume)]
        rec = start_task("swap-bgm", slug, f"极速换 BGM · {slug} → {bgm}", cmd, on_complete=_on_episode_task_done(slug))
        return json_ok({"ok": True, "task": rec.to_dict()})
    except Exception as exc:
        return json_err(f"换 BGM 失败: {exc}", 500)


async def start_batch_render(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        cmd = [Y2D_PYTHON, str(ROOT_DIR / "scripts" / "pipeline.py"), "batch-render"]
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
        rec = start_task("batch-render", "batch", label, cmd, on_complete=lambda _r: (_invalidate_summary_cache(None), ev.emit("workspace.refresh", {})))
        return json_ok({"ok": True, "task": rec.to_dict()})
    except RuntimeError as exc:
        return json_err(str(exc), 409)
    except Exception as exc:
        return json_err(f"启动批量渲染失败: {exc}", 500)


async def start_docu_sfx(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        slug = str(body.get("slug") or "").strip()
        sp, pipeline = _find_episode_script(slug)
        if not sp or pipeline != "docu":
            return json_err(f"剧集 {slug} 不是横屏纪录片(docu)产线", 400)
        docu_out = DOCU_OUT_DIR / slug
        if not (docu_out / f"{slug}.mp4").is_file() and not (docu_out / f"{slug}_raw.mp4").is_file():
            return json_err(f"未在 engines/knowledge-video/out/{slug}/ 找到原片（如已发布归档请先撤销发布或重新全流程渲染）", 400)
        cmd = ["/opt/homebrew/bin/npm", "--prefix", str(DOCU_ENGINE_DIR), "run", "sfx", "--", slug]
        rec = start_task("docu-sfx", slug, f"重合成帧级音效+BGM(docu) · {slug}", cmd, on_complete=_on_episode_task_done(slug))
        return json_ok({"ok": True, "task": rec.to_dict()})
    except Exception as exc:
        return json_err(f"启动音效合成失败: {exc}", 500)


async def start_docu_review(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        slug = str(body.get("slug") or "").strip()
        sp, pipeline = _find_episode_script(slug)
        if not sp or pipeline != "docu":
            return json_err(f"剧集 {slug} 不是横屏纪录片(docu)产线", 400)
        cmd = ["/opt/homebrew/bin/npm", "--prefix", str(DOCU_ENGINE_DIR), "run", "review", "--", slug]
        rec = start_task("docu-review", slug, f"生成总览自查图(docu) · {slug}", cmd, on_complete=_on_episode_task_done(slug))
        return json_ok({"ok": True, "task": rec.to_dict()})
    except Exception as exc:
        return json_err(f"启动截帧自查失败: {exc}", 500)


async def start_studio(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        pipeline = str(body.get("pipeline") or "remotion").strip().lower()
        if pipeline == "docu":
            running = find_running_task("docu-studio")
            if running:
                return json_ok({"ok": True, "task": running, "url": "http://localhost:3001"})
            cmd = [
                "bash", "-lc",
                f'export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH" && cd "{DOCU_ENGINE_DIR}" && npx remotion studio --port 3001',
            ]
            rec = start_task("docu-studio", "docu-studio", "横屏纪录片 Remotion Studio (:3001)", cmd)
            return json_ok({"ok": True, "task": rec.to_dict(), "url": "http://localhost:3001"})
        running = find_running_task("studio")
        if running:
            return json_ok({"ok": True, "task": running, "url": "http://localhost:3000"})
        rec = start_task("studio", "studio", "Remotion Studio 预览服务", ["/opt/homebrew/bin/npm", "run", "studio"])
        return json_ok({"ok": True, "task": rec.to_dict(), "url": "http://localhost:3000"})
    except Exception as exc:
        return json_err(f"启动 Remotion Studio 失败: {exc}", 500)


async def start_y2d_clip(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        slug = str(body.get("slug") or "").strip()
        sp, pipeline = _find_episode_script(slug)
        if not sp or pipeline != "y2d":
            return json_err(f"剧集 {slug} 不是 y2d 海外复刻产线", 400)
        out_dir, _, _, _ = resolve_out_dir(slug)
        final_mp4 = _resolve_final_mp4(out_dir, slug, pipeline="y2d")
        if not final_mp4.is_file():
            return json_err("未找到 16:9 终版成片，请先完成全流程渲染", 404)
        start_s, end_s = float(body.get("start")), float(body.get("end"))
        line1, line2 = str(body.get("line1") or "").strip(), str(body.get("line2") or "").strip()
        if end_s <= start_s or not line1 or not line2:
            return json_err("请填写有效的起止秒数（end > start）及两行竖屏钩子标题", 400)
        cmd = [Y2D_PYTHON, str(ROOT_DIR / "scripts" / "y2d" / "pipeline.py"), "clip", "--video", str(final_mp4), "--start", str(start_s), "--end", str(end_s), "--line1", line1, "--line2", line2]
        if body.get("tag"):
            cmd.extend(["--tag", str(body["tag"]).strip()])
        if body.get("cta"):
            cmd.extend(["--cta", str(body["cta"]).strip()])
        rec = start_task("y2d-clip", slug, f"9:16 高潮短切(y2d) · {slug}", cmd)
        return json_ok({"ok": True, "task": rec.to_dict()}, status=202)
    except Exception as exc:
        return json_err(f"启动 9:16 短切失败: {exc}", 400)


async def get_trends(_request: web.Request) -> web.Response:
    from services.scoring import enrich_trends_payload
    ts = _lazy_trend_scout()
    if ts.CACHE_PATH.is_file():
        try:
            cached = json.loads(ts.CACHE_PATH.read_text(encoding="utf-8"))
            cached["fromCache"] = True
            return json_ok(enrich_trends_payload(cached))
        except Exception:
            pass
    return json_ok({"fetchedAt": "", "fetchedAtLocal": "", "fetchedAtTs": 0, "fromCache": True, "totalCount": 0, "sources": [], "items": []})


async def refresh_trends(request: web.Request) -> web.Response:
    try:
        from services.scoring import enrich_trends_payload
        body = await read_json_body(request)
        ts = _lazy_trend_scout()
        res = await asyncio.to_thread(
            ts.scout_trends,
            tier_filter=str(body.get("tier") or "all"),
            track_filter=str(body.get("track") or "all"),
            region_filter=str(body.get("region") or "all"),
            use_cache=False,
        )
        return json_ok(enrich_trends_payload(res))
    except Exception as exc:
        return json_err(f"抓取热点失败: {exc}", 500)


async def get_events_hub(request: web.Request) -> web.Response:
    try:
        from services.scoring import enrich_event_hub_payload
        refresh = request.rel_url.query.get("refresh", "").lower() in ("1", "true", "yes")
        hub = await asyncio.to_thread(_lazy_aihot().get_event_hub, force=refresh)
        return json_ok(enrich_event_hub_payload(hub))
    except Exception as exc:
        return json_err(f"获取事件聚合失败: {exc}", 500)


async def get_event_story(request: web.Request) -> web.Response:
    public_id = request.match_info["public_id"]
    try:
        refresh = request.rel_url.query.get("refresh", "").lower() in ("1", "true", "yes")
        ah = _lazy_aihot()
        res = await asyncio.to_thread(ah.get_story_detail, public_id, force=refresh)
        story_obj = res.get("story") if isinstance(res.get("story"), dict) else {}
        if not story_obj and res.get("error"):
            return json_err(str(res.get("error")), 502)
        return json_ok({"story": story_obj, "analysis": ah.synthesize_viewpoints(story_obj), "warning": res.get("warning")})
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"获取事件详情失败: {exc}", 500)


async def analyze_event(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        return json_ok({"analysis": _lazy_aihot().synthesize_viewpoints(body)})
    except Exception as exc:
        return json_err(f"提炼观点失败: {exc}", 400)


def setup_task_and_event_routes(app: web.Application) -> None:
    app.router.add_get("/api/bootstrap", get_bootstrap)
    app.router.add_get("/api/overview", get_overview)
    app.router.add_get("/api/stream", stream_events)
    app.router.add_post("/api/bgm/delete", delete_bgm)
    app.router.add_get("/api/tasks", list_tasks)
    app.router.add_get(r"/api/tasks/{tid:[a-zA-Z0-9_-]+}", get_task)
    app.router.add_post(r"/api/tasks/{tid:[a-zA-Z0-9_-]+}/cancel", cancel_task_route)
    app.router.add_post("/api/tasks/render", start_render)
    app.router.add_post("/api/tasks/cover", start_cover)
    app.router.add_post("/api/tasks/swap-bgm", start_swap_bgm)
    app.router.add_post("/api/tasks/batch-render", start_batch_render)
    app.router.add_post("/api/tasks/studio", start_studio)
    app.router.add_post("/api/tasks/y2d-clip", start_y2d_clip)
    app.router.add_post("/api/tasks/docu-sfx", start_docu_sfx)
    app.router.add_post("/api/tasks/docu-review", start_docu_review)
    app.router.add_get("/api/trends", get_trends)
    app.router.add_post("/api/trends/refresh", refresh_trends)
    app.router.add_get("/api/events/hub", get_events_hub)
    app.router.add_get(r"/api/events/story/{public_id:[a-zA-Z0-9_-]{8,64}}", get_event_story)
    app.router.add_post("/api/events/analyze", analyze_event)
