"""剧集、选题、素材上传、发布归档与批量复盘路由。"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Any

from aiohttp import web

from routes.common import (
    EPISODES_DIR,
    OUT_DIR,
    PUBLIC_DIR,
    ROOT_DIR,
    Y2D_PYTHON,
    json_err,
    json_ok,
    open_in_finder,
    read_json_body,
    safe_under,
    save_uploaded_stream,
)
from services import events as ev
from services.episodes import (
    ALLOWED_UPLOAD_EXTS,
    _build_starter_script,
    _build_structured_publish_copy,
    _estimate_duration_sec,
    _find_episode_script,
    _infer_platform_routing,
    _invalidate_summary_cache,
    _merge_episode_meta,
    _scan_episode_assets,
    _summarize_episode,
    kp,
    slim_episode_summary,
    y2d_compliance,
)
from services.storage import (
    ARCHIVED_ROOT,
    DOCU_ENGINE_DIR,
    DOCU_OUT_DIR,
    PUBLISHED_ROOT,
    atomic_write_json,
    load_workspace_meta,
    organize_out_directories,
    resolve_out_dir,
    update_workspace_meta,
)
from services.tasks import start_task
from services.wechat_mp import launch_derive_from_episode


def _emit_episode_patch(slug: str, summary: dict[str, Any]) -> None:
    ev.next_rev()
    ev.emit("episode.patch", {"slug": slug, "summary": slim_episode_summary(summary)})


async def get_episode(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    sp, pipeline = _find_episode_script(slug)
    if not sp:
        return json_err(f"找不到剧集 {slug}", 404)
    try:
        script_data = json.loads(sp.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return json_err(f"{sp.name} JSON 解析失败: {exc}", 422)

    ws_meta = load_workspace_meta()
    summary = _summarize_episode(sp, ws_meta)
    out_dir, _, _, _ = resolve_out_dir(slug)
    pub_file = out_dir / "douyin_publish_info.txt"
    pub_text = pub_file.read_text(encoding="utf-8") if pub_file.is_file() else ""
    wx_pub_file = out_dir / "wechat_publish_info.txt"
    wx_pub_text = wx_pub_file.read_text(encoding="utf-8") if wx_pub_file.is_file() else ""
    docu_notes = ""
    if pipeline == "docu":
        notes_file = sp.parent / "notes.md"
        if notes_file.is_file():
            docu_notes = notes_file.read_text(encoding="utf-8")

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
    elif pipeline == "docu":
        tm_file = sp.parent / "timing.json"
        if tm_file.is_file():
            try:
                tm = json.loads(tm_file.read_text(encoding="utf-8"))
                for b in tm.get("beats") or []:
                    if b.get("id") and b.get("durationSec"):
                        scene_timings[b["id"]] = round(float(b["durationSec"]), 1)
            except Exception:
                pass

    viral_score = kp.score_episode_script(script_data) if pipeline == "remotion" else None

    return json_ok({
        "summary": summary,
        "script": script_data,
        "publishInfoText": pub_text,
        "wechatPublishInfoText": wx_pub_text,
        "docuNotes": docu_notes,
        "publishCopy": _build_structured_publish_copy(script_data, pipeline=pipeline, out_dir=out_dir),
        "sceneTimings": scene_timings,
        "viralScore": viral_score,
    })


async def create_episode(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        slug = re.sub(r"[^a-z0-9-]", "-", str(body.get("slug") or "").strip().lower()).strip("-")
        if not slug or len(slug) < 2:
            return json_err("slug 需为至少 2 位的小写字母/数字/连字符", 400)
        ep_dir = EPISODES_DIR / slug
        sp = ep_dir / "script.json"
        if sp.exists() or (ep_dir / "dub_script.json").exists():
            return json_err(f"剧集 {slug} 已存在", 409)
        starter = _build_starter_script(
            slug,
            str(body.get("title") or slug).strip(),
            str(body.get("topic") or "").strip(),
            str(body.get("contentTrack") or "extreme_science").strip(),
            str(body.get("contentFormat") or "short").strip(),
            str(body.get("shortTitle") or "").strip(),
            template_id=str(body.get("templateId") or "").strip(),
        )
        atomic_write_json(sp, starter)
        summary = _summarize_episode(sp, load_workspace_meta())
        _emit_episode_patch(slug, summary)
        return json_ok({"ok": True, "slug": slug, "summary": summary}, status=201)
    except Exception as exc:
        return json_err(f"创建剧集失败: {exc}", 400)


async def save_episode_script(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    sp, _ = _find_episode_script(slug)
    if not sp:
        return json_err("剧集不存在", 404)
    try:
        body = await read_json_body(request)
        script_data = body.get("script") if "script" in body else body
        if not isinstance(script_data, dict):
            return json_err("script 必须是 JSON 对象", 400)
        atomic_write_json(sp, script_data)
        _invalidate_summary_cache(slug)
        summary = _summarize_episode(sp, load_workspace_meta())
        _emit_episode_patch(slug, summary)
        return json_ok({"ok": True, "summary": summary, "script": script_data})
    except Exception as exc:
        return json_err(f"保存失败: {exc}", 400)


def apply_episode_platform_patch(cur_plat: dict[str, Any], plat_patch: dict[str, Any]) -> dict[str, Any]:
    """统一处理剧集单平台(抖音/视频号)的发布与定时状态迁移，防止定时被误记为已发布。"""
    cur_plat.setdefault("published", False)
    cur_plat.setdefault("publishedAt", "")
    cur_plat.setdefault("scheduled", False)
    cur_plat.setdefault("scheduledAt", "")
    cur_plat.setdefault("url", "")

    for k, v in plat_patch.items():
        if k in ("scheduledAt", "publishedAt", "url") and isinstance(v, str):
            cur_plat[k] = v.strip()
        else:
            cur_plat[k] = v

    if plat_patch.get("published") is True:
        cur_plat["published"] = True
        cur_plat["scheduled"] = False
        cur_plat["scheduledAt"] = ""
    elif plat_patch.get("scheduled") is True:
        cur_plat["scheduled"] = True
        cur_plat["published"] = False
        cur_plat["publishedAt"] = ""
    elif plat_patch.get("scheduled") is False:
        cur_plat["scheduled"] = False
        cur_plat["scheduledAt"] = ""

    return cur_plat


async def save_episode_meta(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    try:
        patch = await read_json_body(request)
        sp_meta, pipeline_meta = _find_episode_script(slug)
        if pipeline_meta in ("y2d", "docu"):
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
        _, is_legacy_pub, _, _ = resolve_out_dir(slug)

        def _mutate(ws_meta: dict[str, Any]) -> dict[str, Any]:
            cur = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), is_legacy_pub, target_platforms)
            if isinstance(patch.get("platforms"), dict):
                for plat in ("douyin", "wechat"):
                    if isinstance(patch["platforms"].get(plat), dict):
                        apply_episode_platform_patch(cur["platforms"][plat], patch["platforms"][plat])
            if isinstance(patch.get("metrics"), dict):
                for plat in ("douyin", "wechat"):
                    if isinstance(patch["metrics"].get(plat), dict):
                        cur["metrics"][plat].update(patch["metrics"][plat])
            if isinstance(patch.get("checklist"), dict):
                cur["checklist"].update(patch["checklist"])
            if isinstance(patch.get("notes"), str):
                cur["notes"] = patch["notes"]
            ws_meta.setdefault("episodes", {})[slug] = cur
            return cur

        ws_meta, current = update_workspace_meta(_mutate)
        _invalidate_summary_cache(slug)
        if sp_meta:
            _emit_episode_patch(slug, _summarize_episode(sp_meta, ws_meta))
        return json_ok({"ok": True, "meta": current})
    except Exception as exc:
        return json_err(f"更新状态失败: {exc}", 400)


async def validate_episode_draft(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    try:
        body = await read_json_body(request)
        script_data = body.get("script") if "script" in body else body
        _, detected_pipeline = _find_episode_script(slug)
        is_y2d = detected_pipeline == "y2d" or (isinstance(script_data, dict) and "segments" in script_data and "scenes" not in script_data)
        errs: list[str] = []
        warns: list[str] = []
        with tempfile.TemporaryDirectory() as td:
            tmp_ep_dir = Path(td) / slug
            tmp_ep_dir.mkdir(parents=True, exist_ok=True)
            tmp_sp = tmp_ep_dir / ("dub_script.json" if is_y2d else "script.json")
            tmp_sp.write_text(json.dumps(script_data, ensure_ascii=False, indent=2), encoding="utf-8")
            if is_y2d:
                if y2d_compliance is not None:
                    for f in y2d_compliance.check_json_detailed(tmp_sp):
                        (errs if f.level == "block" else warns).append(f"[{f.location}] {f.message}")
            else:
                errs, warns = kp.validate_script(tmp_sp)
        status = "error" if errs else ("warn" if warns else "ok")
        if is_y2d:
            segs = (script_data.get("segments") or []) if isinstance(script_data, dict) else []
            total_chars = sum(len(re.sub(r"\s+", "", str(s.get("text") or ""))) for s in segs if isinstance(s, dict))
            est_sec = round(float(segs[-1].get("end") or 0.0), 1) if segs and isinstance(segs[-1], dict) else 0.0
        else:
            total_chars, est_sec = _estimate_duration_sec(script_data)
        viral_score = None if is_y2d else kp.score_episode_script(script_data)
        return json_ok({
            "validation": {"errors": errs, "warnings": warns, "status": status},
            "totalChars": total_chars,
            "estDurationSec": est_sec,
            "viralScore": viral_score,
        })
    except Exception as exc:
        return json_err(f"预检失败: {exc}", 400)


async def auto_optimize_episode(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    try:
        body = await read_json_body(request)
        script_data = body.get("script") if "script" in body else None
        sp, pipeline = _find_episode_script(slug)
        if script_data is None:
            if not sp:
                return json_err("剧集不存在", 404)
            script_data = json.loads(sp.read_text(encoding="utf-8"))
        if pipeline == "y2d" or (isinstance(script_data, dict) and "segments" in script_data and "scenes" not in script_data):
            return json_err("一键爆款优化仅支持 Remotion 分镜脚本", 400)
        optimized, changes = kp.auto_optimize_script(script_data)
        with tempfile.TemporaryDirectory() as td:
            tmp_ep_dir = Path(td) / slug
            tmp_ep_dir.mkdir(parents=True, exist_ok=True)
            tmp_sp = tmp_ep_dir / "script.json"
            tmp_sp.write_text(json.dumps(optimized, ensure_ascii=False, indent=2), encoding="utf-8")
            errs, warns = kp.validate_script(tmp_sp)
        status = "error" if errs else ("warn" if warns else "ok")
        total_chars, est_sec = _estimate_duration_sec(optimized)
        viral_score = kp.score_episode_script(optimized)
        if bool(body.get("save")) and sp:
            atomic_write_json(sp, optimized)
            _invalidate_summary_cache(slug)
            _emit_episode_patch(slug, _summarize_episode(sp, load_workspace_meta()))
        return json_ok({
            "ok": True,
            "script": optimized,
            "changes": changes,
            "viralScore": viral_score,
            "validation": {"errors": errs, "warnings": warns, "status": status},
            "totalChars": total_chars,
            "estDurationSec": est_sec,
        })
    except Exception as exc:
        return json_err(f"自动优化失败: {exc}", 400)


async def list_templates(_request: web.Request) -> web.Response:
    return json_ok({"templates": kp.TEMPLATE_CATALOG})


async def upload_episode_asset(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    sp = EPISODES_DIR / slug / "script.json"
    if not sp.is_file():
        return json_err("剧集不存在", 404)
    try:
        q = request.rel_url.query
        raw_name = urllib.parse.unquote(q.get("filename", "clip.mp4"))
        scene_id = q.get("sceneId", "")
        kind = q.get("kind", "video")
        target_rel_param = urllib.parse.unquote(q.get("targetRel", "")).strip()

        ext = Path(raw_name).suffix.lower()
        if ext not in ALLOWED_UPLOAD_EXTS:
            return json_err(f"不支持的文件格式 {ext}（支持 mp4/mov/webm/png/jpg/webp/gif）", 400)

        if target_rel_param and not target_rel_param.upper().startswith("TODO"):
            rel_path = target_rel_param
        else:
            safe_stem = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(raw_name).stem).strip("_") or "asset"
            rel_path = f"episodes/{slug}/{'clips' if kind == 'video' else 'media'}/{safe_stem}{ext}"

        dest = safe_under(PUBLIC_DIR, rel_path)
        if not dest:
            return json_err("非法的目标路径", 400)

        await save_uploaded_stream(request, dest, max_bytes=300 * 1024 * 1024)

        script_data = json.loads(sp.read_text(encoding="utf-8"))
        updated_script = False
        if scene_id:
            for sc in script_data.get("scenes") or []:
                if sc.get("id") == scene_id:
                    slot = sc.setdefault("visual", {}).setdefault("video" if kind == "video" else "media", {})
                    if slot.get("src") != rel_path:
                        slot["src"] = rel_path
                        updated_script = True
                    break
            if updated_script:
                atomic_write_json(sp, script_data)

        _invalidate_summary_cache(slug)
        _emit_episode_patch(slug, _summarize_episode(sp, load_workspace_meta()))
        return json_ok({
            "ok": True,
            "relPath": rel_path,
            "updatedScript": updated_script,
            "assets": _scan_episode_assets(slug, script_data),
            "script": script_data,
        })
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"上传失败: {exc}", 500)


async def publish_episode(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    sp, pipeline = _find_episode_script(slug)
    if not sp:
        return json_err("剧集不存在", 404)
    try:
        body = await read_json_body(request)
        ep = json.loads(sp.read_text(encoding="utf-8"))
        if pipeline in ("y2d", "docu"):
            primary_platform, target_platforms = "wechat", ["douyin", "wechat"]
        else:
            track = ep.get("contentTrack") or kp._detect_content_track(ep)
            primary_platform, target_platforms = _infer_platform_routing(track)
        platform = str(body.get("platform") or primary_platform).strip().lower()
        move_dir = bool(body.get("moveDir", True))

        out_dir, _, _, _ = resolve_out_dir(slug)
        moved_to: str | None = None
        if move_dir and out_dir.is_dir():
            PUBLISHED_ROOT.mkdir(parents=True, exist_ok=True)
            dest = PUBLISHED_ROOT / f"{slug}-已发布"
            if out_dir.resolve() != dest.resolve():
                if dest.exists():
                    for item in out_dir.iterdir():
                        dst_item = dest / item.name
                        if dst_item.exists():
                            shutil.rmtree(dst_item) if dst_item.is_dir() else dst_item.unlink()
                        shutil.move(str(item), str(dst_item))
                    shutil.rmtree(out_dir)
                else:
                    shutil.move(str(out_dir), str(dest))
                moved_to = f"out/已发布/{dest.name}"

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        plats = ["douyin", "wechat"] if platform == "all" else ([platform] if platform in ("douyin", "wechat") else [primary_platform])

        def _mutate(ws_meta: dict[str, Any]) -> None:
            cur = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), True, target_platforms)
            for p in plats:
                cur["platforms"][p]["published"] = True
                cur["platforms"][p]["scheduled"] = False
                cur["platforms"][p]["scheduledAt"] = ""
                cur["platforms"][p].setdefault("publishedAt", now_str)
                if not cur["platforms"][p]["publishedAt"]:
                    cur["platforms"][p]["publishedAt"] = now_str
            ws_meta.setdefault("episodes", {})[slug] = cur

        ws_meta, _ = update_workspace_meta(_mutate)
        _invalidate_summary_cache(slug)
        summary = _summarize_episode(sp, ws_meta)
        _emit_episode_patch(slug, summary)
        return json_ok({"ok": True, "movedTo": moved_to, "summary": summary})
    except Exception as exc:
        return json_err(f"标记已发布失败: {exc}", 500)


async def unpublish_episode(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    sp, pipeline = _find_episode_script(slug)
    if not sp:
        return json_err("剧集不存在", 404)
    try:
        out_dir, _, _, _ = resolve_out_dir(slug)
        moved_to: str | None = None
        dest = OUT_DIR / slug
        if out_dir.is_dir() and out_dir.resolve() != dest.resolve() and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(out_dir), str(dest))
            moved_to = f"out/{slug}"

        def _mutate(ws_meta: dict[str, Any]) -> None:
            cur = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), False)
            for p in ("douyin", "wechat"):
                cur["platforms"][p]["published"] = False
            ws_meta.setdefault("episodes", {})[slug] = cur

        ws_meta, _ = update_workspace_meta(_mutate)
        _invalidate_summary_cache(slug)
        summary = _summarize_episode(sp, ws_meta)
        _emit_episode_patch(slug, summary)
        return json_ok({"ok": True, "movedTo": moved_to, "summary": summary})
    except Exception as exc:
        return json_err(f"撤销发布失败: {exc}", 500)


async def archive_episode(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    sp, _ = _find_episode_script(slug)
    if not sp:
        return json_err("剧集不存在", 404)
    try:
        out_dir, _, _, _ = resolve_out_dir(slug)
        moved_to: str | None = None
        if out_dir.is_dir():
            ARCHIVED_ROOT.mkdir(parents=True, exist_ok=True)
            dest = ARCHIVED_ROOT / f"{slug}-归档"
            if out_dir.resolve() != dest.resolve() and not dest.exists():
                shutil.move(str(out_dir), str(dest))
                moved_to = f"out/归档/{dest.name}"
        _invalidate_summary_cache(slug)
        summary = _summarize_episode(sp, load_workspace_meta())
        _emit_episode_patch(slug, summary)
        return json_ok({"ok": True, "movedTo": moved_to, "summary": summary})
    except Exception as exc:
        return json_err(f"归档失败: {exc}", 500)


async def rebuild_publish_info(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    sp, pipeline = _find_episode_script(slug)
    if not sp:
        return json_err("剧集不存在", 404)
    try:
        ep = json.loads(sp.read_text(encoding="utf-8"))
        out_dir, _, _, _ = resolve_out_dir(slug)
        out_dir.mkdir(parents=True, exist_ok=True)
        if pipeline == "docu":
            env = dict(os.environ)
            env["PATH"] = f"/opt/homebrew/bin:/usr/local/bin:{env.get('PATH', '')}"
            await asyncio.to_thread(
                subprocess.run,
                ["/opt/homebrew/bin/npm", "--prefix", str(DOCU_ENGINE_DIR), "run", "publish-pack", "--", slug],
                check=True,
                cwd=str(ROOT_DIR),
                env=env,
            )
            docu_out = DOCU_OUT_DIR / slug
            if docu_out.is_dir() and docu_out.resolve() != out_dir.resolve():
                synced_names = ("douyin_publish_info.txt", "wechat_publish_info.txt", "publish_meta.json")
                for fname in synced_names:
                    src_f = docu_out / fname
                    if src_f.is_file():
                        shutil.copy2(str(src_f), str(out_dir / fname))
                remaining = [p.name for p in docu_out.iterdir() if p.name not in synced_names]
                if not remaining:
                    shutil.rmtree(docu_out, ignore_errors=True)
            pub_path = out_dir / "douyin_publish_info.txt"
            text = pub_path.read_text(encoding="utf-8") if pub_path.is_file() else ""
        elif pipeline == "y2d":
            await asyncio.to_thread(
                subprocess.run,
                [Y2D_PYTHON, str(ROOT_DIR / "scripts" / "y2d" / "pipeline.py"), "package", "--script", str(sp), "--publish-only"],
                check=True,
                cwd=str(ROOT_DIR),
            )
            pub_path = out_dir / "douyin_publish_info.txt"
            text = pub_path.read_text(encoding="utf-8") if pub_path.is_file() else ""
        else:
            pub_path = await asyncio.to_thread(kp.write_douyin_publish_info, ep, out_dir)
            text = pub_path.read_text(encoding="utf-8")
        wx_pub_path = out_dir / "wechat_publish_info.txt"
        wx_text = wx_pub_path.read_text(encoding="utf-8") if wx_pub_path.is_file() else ""
        _invalidate_summary_cache(slug)
        return json_ok({
            "ok": True,
            "publishInfoText": text,
            "wechatPublishInfoText": wx_text,
            "publishCopy": _build_structured_publish_copy(ep, pipeline=pipeline, out_dir=out_dir),
            "outDirName": out_dir.name,
        })
    except Exception as exc:
        return json_err(f"生成发布文案失败: {exc}", 500)


async def open_episode_folder(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    out_dir, _, _, _ = resolve_out_dir(slug)
    return open_in_finder(out_dir if out_dir.is_dir() else OUT_DIR)


async def fetch_github_assets(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    sp, _ = _find_episode_script(slug)
    if not sp:
        return json_err(f"找不到剧集 {slug}", 404)
    try:
        body = await read_json_body(request)
        repo_url = str(body.get("repoUrl") or "").strip()
        if not re.match(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?$", repo_url):
            return json_err("请输入标准 GitHub 仓库地址，例如 https://github.com/owner/repo", 400)
        cmd = [sys.executable, str(ROOT_DIR / "scripts" / "fetch_github_assets.py"), "--repo", repo_url, "--slug", slug]
        rec = start_task("fetch-assets", slug, f"拉取 GitHub 素材 · {slug}", cmd, on_complete=lambda _r, s=slug: _invalidate_summary_cache(s))
        _invalidate_summary_cache(slug)
        return json_ok({"ok": True, "task": rec.to_dict()}, status=202)
    except Exception as exc:
        return json_err(f"启动素材拉取失败: {exc}", 500)


async def import_y2d(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        slug = re.sub(r"[^a-z0-9_-]", "_", str(body.get("slug") or "").strip().lower()).strip("_-")
        url = str(body.get("url") or "").strip()
        title = str(body.get("title") or "").strip()
        if not slug or len(slug) < 2:
            return json_err("slug 需为至少 2 位的字母/数字/下划线/连字符", 400)
        if not url.startswith(("http://", "https://")):
            return json_err("请输入有效的 YouTube 视频链接（以 http:// 或 https:// 开头）", 400)
        if _find_episode_script(slug)[0] is not None:
            return json_err(f"剧集 {slug} 已存在", 409)
        cmd = [Y2D_PYTHON, str(ROOT_DIR / "scripts" / "y2d" / "import_youtube.py"), "--url", url, "--ep", slug]
        if title:
            cmd.extend(["--title", title])
        rec = start_task("import", slug, f"导入 YouTube 视频(y2d) · {slug}", cmd)
        return json_ok({"ok": True, "slug": slug, "task": rec.to_dict()}, status=202)
    except RuntimeError as exc:
        return json_err(str(exc), 409)
    except Exception as exc:
        return json_err(f"启动导入失败: {exc}", 400)


async def clean_y2d_temp(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    sp, pipeline = _find_episode_script(slug)
    if not sp or pipeline != "y2d":
        return json_err("当前清理入口仅用于 y2d 海外复刻剧集（Remotion 干声母版用于 2 秒换 BGM）", 400)
    try:
        cmd = [Y2D_PYTHON, str(ROOT_DIR / "scripts" / "y2d" / "pipeline.py"), "clean", "--ep", slug]
        rec = start_task("clean", slug, f"清理中间产物(y2d) · {slug}", cmd)
        return json_ok({"ok": True, "task": rec.to_dict()}, status=202)
    except Exception as exc:
        return json_err(f"清理失败: {exc}", 500)


async def derive_article(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    try:
        rec = launch_derive_from_episode(slug)
        return json_ok({"ok": True, "task": rec.to_dict()}, status=202)
    except Exception as exc:
        return json_err(f"视频转文章失败: {exc}", 500)


async def create_idea(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        slug = re.sub(r"[^a-z0-9-]", "-", str(body.get("slug") or "").strip().lower()).strip("-")
        title = str(body.get("title") or "").strip()
        if not slug or not title:
            return json_err("slug 和标题为必填项", 400)

        def _mutate(ws_meta: dict[str, Any]) -> None:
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

        update_workspace_meta(_mutate)
        ev.next_rev()
        ev.emit("ideas.updated", {"slug": slug})
        return json_ok({"ok": True}, status=201)
    except Exception as exc:
        return json_err(f"添加选题失败: {exc}", 400)


async def batch_metrics(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        platform = str(body.get("platform") or "douyin").strip().lower()
        if platform not in ("douyin", "wechat"):
            return json_err("platform 必须是 douyin 或 wechat", 400)
        rows = body.get("rows") or []
        if not isinstance(rows, list) or not rows:
            return json_err("rows 不能为空", 400)
        metric_fields = ("views", "completionRate", "fiveSecRate", "twoSecBounce", "likes", "shares", "comments")

        def _mutate(ws_meta: dict[str, Any]) -> list[str]:
            updated: list[str] = []
            for row in rows:
                if not isinstance(row, dict):
                    continue
                slug = str(row.get("slug") or "").strip()
                sp, pipeline = _find_episode_script(slug) if slug else (None, "")
                if not sp:
                    continue
                _, is_pub, _, _ = resolve_out_dir(slug)
                cur = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), is_pub, ["douyin", "wechat"] if pipeline == "y2d" else [platform])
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

        ws_meta, updated_slugs = update_workspace_meta(_mutate)
        for s in updated_slugs:
            _invalidate_summary_cache(s)
            sp, _ = _find_episode_script(s)
            if sp:
                _emit_episode_patch(s, _summarize_episode(sp, ws_meta))
        return json_ok({"ok": True, "updatedCount": len(updated_slugs), "updatedSlugs": updated_slugs})
    except Exception as exc:
        return json_err(f"批量导入复盘数据失败: {exc}", 400)


async def organize_workspace(_request: web.Request) -> web.Response:
    try:
        result = await asyncio.to_thread(organize_out_directories)
        _invalidate_summary_cache(None)
        ev.next_rev()
        ev.emit("workspace.refresh", {})
        return json_ok({"ok": True, **result})
    except Exception as exc:
        return json_err(f"整理目录失败: {exc}", 500)


def setup_episode_routes(app: web.Application) -> None:
    slug_re = r"{slug:[a-zA-Z0-9_-]+}"
    app.router.add_get(f"/api/episodes/{slug_re}", get_episode)
    app.router.add_post("/api/episodes", create_episode)
    app.router.add_put(f"/api/episodes/{slug_re}/script", save_episode_script)
    app.router.add_put(f"/api/episodes/{slug_re}/meta", save_episode_meta)
    app.router.add_post(f"/api/episodes/{slug_re}/validate", validate_episode_draft)
    app.router.add_post(f"/api/episodes/{slug_re}/auto-optimize", auto_optimize_episode)
    app.router.add_get("/api/templates", list_templates)
    app.router.add_post(f"/api/episodes/{slug_re}/upload", upload_episode_asset)
    app.router.add_post(f"/api/episodes/{slug_re}/publish", publish_episode)
    app.router.add_post(f"/api/episodes/{slug_re}/unpublish", unpublish_episode)
    app.router.add_post(f"/api/episodes/{slug_re}/archive", archive_episode)
    app.router.add_post(f"/api/episodes/{slug_re}/publish-info", rebuild_publish_info)
    app.router.add_post(f"/api/episodes/{slug_re}/open-folder", open_episode_folder)
    app.router.add_post(f"/api/episodes/{slug_re}/fetch-github-assets", fetch_github_assets)
    app.router.add_post(f"/api/episodes/{slug_re}/clean-temp", clean_y2d_temp)
    app.router.add_post(f"/api/episodes/{slug_re}/derive-article", derive_article)
    app.router.add_post("/api/y2d/import", import_y2d)
    app.router.add_post("/api/ideas", create_idea)
    app.router.add_post("/api/metrics/batch", batch_metrics)
    app.router.add_post("/api/workspace/organize", organize_workspace)
