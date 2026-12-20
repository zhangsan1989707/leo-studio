"""独立头条号 (Leohang) 平台路由模块（与公众号 articles/ 物理隔离）。"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from aiohttp import web

from routes.common import (
    json_err,
    json_ok,
    open_in_finder,
    read_json_body,
    safe_under,
    save_uploaded_stream,
)
from services.articles import ALLOWED_ARTICLE_IMG_EXTS
from services.storage import atomic_write_json, load_workspace_meta, update_workspace_meta
from toutiao.export import OUT_TOUTIAO_DIR, TOUTIAO_ARTICLES_DIR, export_toutiao_bundle

BJT_TZ = timezone(timedelta(hours=8))


VALID_TOUTIAO_STATUSES = ("draft", "exported", "scheduled", "published", "archived")


def _default_tt_meta() -> dict[str, Any]:
    return {
        "status": "draft",  # draft | exported | scheduled | published | archived
        "contentType": "article",  # article | weitoutiao
        "claimOriginal": True,
        "claimExclusive": True,  # 独立平台不与公众号重复，默认可勾首发
        "aiDisclosed": False,  # 2026-12-19 升级：全网搜索实图+去AI味原创，默认不勾选 AI 辅助标识
        "activityName": "",
        "seriesTag": "",
        "scheduledAtBjt": "",
        "publishedAtBjt": "",
        "platformItemId": "",
        "boostPackUsed": 0,
        "notes": "",
    }


def _merge_tt_meta(stored: dict[str, Any] | None) -> dict[str, Any]:
    base = _default_tt_meta()
    if isinstance(stored, dict):
        base.update(stored)
    return base


def _scan_assets(slug: str, art_dir: Path) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    assets_dir = art_dir / "assets"
    if assets_dir.is_dir():
        for f in sorted(assets_dir.iterdir()):
            if f.is_file() and f.suffix.lower() in ALLOWED_ARTICLE_IMG_EXTS:
                ver = int(f.stat().st_mtime)
                items.append({
                    "name": f.name,
                    "relPath": f"assets/{f.name}",
                    "sizeKb": round(f.stat().st_size / 1024, 1),
                    "url": f"/media/toutiao/{urllib.parse.quote(slug)}/assets/{urllib.parse.quote(f.name)}?v={ver}",
                })
    return items


def _summarize_toutiao(art_json: Path, ws_meta: dict[str, Any]) -> dict[str, Any]:
    slug = art_json.parent.name
    art_dir = art_json.parent
    try:
        data = json.loads(art_json.read_text(encoding="utf-8"))
    except Exception:
        data = {"slug": slug, "title": slug}

    md_path = art_dir / "article.md"
    md = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
    cn_words = len(re.findall(r"[\u4e00-\u9fff]", md)) + len(re.findall(r"[A-Za-z0-9]+", md))

    bundle_path = OUT_TOUTIAO_DIR / slug / "publish_bundle.json"
    cov_path = OUT_TOUTIAO_DIR / slug / "cover_16x9.png"
    bundle_meta = None
    if bundle_path.is_file():
        try:
            bundle_meta = json.loads(bundle_path.read_text(encoding="utf-8"))
        except Exception:
            bundle_meta = None

    meta = _merge_tt_meta((ws_meta.get("toutiao") or {}).get(slug))
    return {
        "slug": slug,
        "title": str(data.get("title") or slug),
        "digest": str(data.get("digest") or ""),
        "track": str(data.get("track") or "bigtech_capital"),
        "tier": str(data.get("tier") or "A"),
        "author": str(data.get("author") or "Leohang"),
        "scheduleDateBjt": str(data.get("scheduleDateBjt") or ""),
        "scheduleSlotBjt": str(data.get("scheduleSlotBjt") or ""),
        "wordCount": cn_words,
        "hasBundle": bundle_meta is not None,
        "complianceStatus": (bundle_meta.get("compliance") or {}).get("status") if bundle_meta else None,
        "cover16x9Url": (
            f"/media/out-toutiao/{urllib.parse.quote(slug)}/cover_16x9.png?v={int(cov_path.stat().st_mtime)}"
            if cov_path.is_file()
            else None
        ),
        "assets": _scan_assets(slug, art_dir),
        "meta": meta,
    }


async def list_toutiao_articles(_request: web.Request) -> web.Response:
    TOUTIAO_ARTICLES_DIR.mkdir(parents=True, exist_ok=True)
    ws_meta = load_workspace_meta()
    paths = sorted(TOUTIAO_ARTICLES_DIR.glob("*/article.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    items = [_summarize_toutiao(p, ws_meta) for p in paths]
    return json_ok({"items": items})


async def get_toutiao_article(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    art_dir = TOUTIAO_ARTICLES_DIR / slug
    art_json = art_dir / "article.json"
    if not art_json.is_file():
        return json_err(f"找不到头条文章 {slug}", 404)
    article_data = json.loads(art_json.read_text(encoding="utf-8"))
    md_path = art_dir / "article.md"
    src_path = art_dir / "sources.md"
    markdown = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
    sources = src_path.read_text(encoding="utf-8") if src_path.is_file() else ""

    bundle_path = OUT_TOUTIAO_DIR / slug / "publish_bundle.json"
    bundle = None
    if bundle_path.is_file():
        try:
            bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
        except Exception:
            bundle = None

    ws_meta = load_workspace_meta()
    return json_ok({
        "summary": _summarize_toutiao(art_json, ws_meta),
        "article": article_data,
        "markdown": markdown,
        "sources": sources,
        "bundle": bundle,
    })


async def create_toutiao_article(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        slug = re.sub(r"[^a-z0-9_-]", "-", str(body.get("slug") or "").strip().lower()).strip("-_")
        if not slug or len(slug) < 2:
            return json_err("slug 需为至少 2 位的小写字母/数字/连字符", 400)
        art_dir = TOUTIAO_ARTICLES_DIR / slug
        if (art_dir / "article.json").exists():
            return json_err(f"头条文章 {slug} 已存在", 409)
        (art_dir / "assets").mkdir(parents=True, exist_ok=True)
        title = str(body.get("title") or slug).strip()
        digest = str(body.get("digest") or "").strip()
        now_date = datetime.now(BJT_TZ).strftime("%Y-%m-%d")
        art_data = {
            "slug": slug,
            "targetPlatform": "toutiao",
            "title": title,
            "author": "Leohang",
            "digest": digest,
            "track": str(body.get("track") or "bigtech_capital"),
            "tier": str(body.get("tier") or "A"),
            "scheduleDateBjt": str(body.get("scheduleDateBjt") or now_date),
            "sourceUrl": "",
            "commentHook": "",
            "cover": {"layout": "toutiao_closeup", "bgImage": ""},
            "photos": [],
        }
        md_text = (
            f"# {title}\n\n"
            f"{digest or '直接说人话：把最核心的事和价格/变化摆出来，控制在 900–1,400 字，配 ≥4 张全网搜索实图。'}\n\n"
            f"## 发生了什么\n\n待补充一手事实与真实图片（严禁 AI 绘图）。\n\n"
            f"## 实际用起来怎么样\n\n用第一人称大白话讲真体验和注意点，少用加粗和八股过渡词。\n"
        )
        atomic_write_json(art_dir / "article.json", art_data)
        (art_dir / "article.md").write_text(md_text, encoding="utf-8")
        (art_dir / "sources.md").write_text(f"# 资料来源\n\n- 选题：{title}\n", encoding="utf-8")
        summary = _summarize_toutiao(art_dir / "article.json", load_workspace_meta())
        return json_ok({"ok": True, "slug": slug, "summary": summary}, status=201)
    except Exception as exc:
        return json_err(f"创建头条文章失败: {exc}", 400)


async def save_toutiao_article(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    art_dir = TOUTIAO_ARTICLES_DIR / slug
    art_json = art_dir / "article.json"
    if not art_json.is_file():
        return json_err("头条文章不存在", 404)
    try:
        body = await read_json_body(request)
        if isinstance(body.get("article"), dict):
            atomic_write_json(art_json, body["article"])
        if isinstance(body.get("markdown"), str):
            (art_dir / "article.md").write_text(body["markdown"], encoding="utf-8")
        if isinstance(body.get("sources"), str):
            (art_dir / "sources.md").write_text(body["sources"], encoding="utf-8")
        summary = _summarize_toutiao(art_json, load_workspace_meta())
        return json_ok({"ok": True, "summary": summary})
    except Exception as exc:
        return json_err(f"保存头条文章失败: {exc}", 400)


def apply_toutiao_meta_patch(existing: dict[str, Any] | None, patch: dict[str, Any]) -> dict[str, Any]:
    """应用头条文章元数据补丁，严格维护 draft/exported/scheduled/published 生命周期。"""
    cur = _merge_tt_meta(existing)
    prev_status = str(cur.get("status") or "draft")
    clean_patch = dict(patch or {})
    if "status" in clean_patch:
        new_status = str(clean_patch.get("status") or "").strip().lower()
        if new_status not in VALID_TOUTIAO_STATUSES:
            raise ValueError(f"不支持的头条状态: {new_status}（仅允许 {', '.join(VALID_TOUTIAO_STATUSES)}）")
        clean_patch["status"] = new_status
    if "scheduledAtBjt" in clean_patch:
        clean_patch["scheduledAtBjt"] = str(clean_patch.get("scheduledAtBjt") or "").strip()
    if "publishedAtBjt" in clean_patch:
        clean_patch["publishedAtBjt"] = str(clean_patch.get("publishedAtBjt") or "").strip()

    cur.update(clean_patch)
    final_status = str(cur.get("status") or "draft")

    if final_status == "scheduled":
        # 定时状态绝不保留实发时间，避免把定时操作时间冒充为已发布时间
        cur["publishedAtBjt"] = ""
    elif final_status in ("draft", "exported"):
        # 取消定时/退回草稿或已导出时，清除有效定时与实发时间
        if prev_status == "scheduled" or "scheduledAtBjt" not in clean_patch:
            cur["scheduledAtBjt"] = ""
        if prev_status in ("scheduled", "published") and "publishedAtBjt" not in clean_patch:
            cur["publishedAtBjt"] = ""
    elif final_status == "published":
        if not cur.get("publishedAtBjt"):
            cur["publishedAtBjt"] = datetime.now(BJT_TZ).strftime("%Y-%m-%d %H:%M BJT")
    return cur


async def save_toutiao_meta(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    try:
        patch = await read_json_body(request)

        def _mutate(ws_meta: dict[str, Any]) -> dict[str, Any]:
            cur = apply_toutiao_meta_patch((ws_meta.get("toutiao") or {}).get(slug), patch)
            ws_meta.setdefault("toutiao", {})[slug] = cur
            return cur

        ws_meta, current = update_workspace_meta(_mutate)
        art_json = TOUTIAO_ARTICLES_DIR / slug / "article.json"
        summary = _summarize_toutiao(art_json, ws_meta) if art_json.is_file() else None
        return json_ok({"ok": True, "meta": current, "summary": summary})
    except Exception as exc:
        return json_err(f"更新头条状态失败: {exc}", 400)


async def export_toutiao_standalone(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    try:
        bundle = export_toutiao_bundle(slug)

        def _mutate(ws_meta: dict[str, Any]) -> dict[str, Any]:
            cur = _merge_tt_meta((ws_meta.get("toutiao") or {}).get(slug))
            if cur.get("status") == "draft":
                cur["status"] = "exported"
            ws_meta.setdefault("toutiao", {})[slug] = cur
            return cur

        ws_meta, current = update_workspace_meta(_mutate)
        art_json = TOUTIAO_ARTICLES_DIR / slug / "article.json"
        summary = _summarize_toutiao(art_json, ws_meta) if art_json.is_file() else None
        return json_ok({"ok": True, "bundle": bundle, "meta": current, "summary": summary})
    except FileNotFoundError as exc:
        return json_err(str(exc), 404)
    except Exception as exc:
        return json_err(f"导出头条发布包失败: {exc}", 500)


async def upload_toutiao_image(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    art_dir = TOUTIAO_ARTICLES_DIR / slug
    if not (art_dir / "article.json").is_file():
        return json_err("头条文章不存在", 404)
    try:
        raw_name = urllib.parse.unquote(request.rel_url.query.get("filename", "image.png"))
        ext = Path(raw_name).suffix.lower()
        if ext not in ALLOWED_ARTICLE_IMG_EXTS:
            return json_err(f"不支持的图片格式 {ext}", 400)
        safe_stem = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(raw_name).stem).strip("_") or "img"
        dest = safe_under(art_dir / "assets", f"{safe_stem}{ext}")
        if not dest:
            return json_err("非法的图片文件名", 400)
        await save_uploaded_stream(request, dest, max_bytes=20 * 1024 * 1024, prefix=".ttimg_")
        summary = _summarize_toutiao(art_dir / "article.json", load_workspace_meta())
        return json_ok({
            "ok": True,
            "name": dest.name,
            "relPath": f"assets/{dest.name}",
            "summary": summary,
        })
    except Exception as exc:
        return json_err(f"上传配图失败: {exc}", 500)


async def open_toutiao_standalone_folder(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    out_dir = OUT_TOUTIAO_DIR / slug
    src_dir = TOUTIAO_ARTICLES_DIR / slug
    return open_in_finder(out_dir if out_dir.is_dir() else src_dir)


async def get_toutiao_browser_status(_request: web.Request) -> web.Response:
    root_dir = Path(__file__).resolve().parent.parent.parent
    profile_dir = root_dir / ".cache" / "toutiao-browser-profile"
    has_profile = profile_dir.is_dir() and any(profile_dir.iterdir())
    return json_ok({
        "hasProfile": has_profile,
        "profileDir": str(profile_dir),
    })


async def fill_toutiao_draft(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    root_dir = Path(__file__).resolve().parent.parent.parent
    script_path = root_dir / "scripts" / "toutiao" / "fill_draft.py"
    if not script_path.is_file():
        return json_err("找不到 scripts/toutiao/fill_draft.py", 404)

    try:
        body = await read_json_body(request)
    except Exception:
        body = {}

    login_only = bool(body.get("loginOnly", False))
    claim_exclusive = bool(body.get("claimExclusive", True))

    if not login_only and not (TOUTIAO_ARTICLES_DIR / slug / "article.json").is_file():
        return json_err(f"找不到头条文章 {slug}", 404)

    out_dir = OUT_TOUTIAO_DIR / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "fill_draft.log"

    python_bin = "/opt/homebrew/bin/python3.13" if Path("/opt/homebrew/bin/python3.13").is_file() else sys.executable
    cmd = [python_bin, str(script_path)]
    if login_only:
        cmd.append("--login-only")
    else:
        cmd.append(slug)
        if not claim_exclusive:
            cmd.append("--no-exclusive")

    try:
        log_fp = open(log_path, "w", encoding="utf-8")
        proc = subprocess.Popen(
            cmd,
            cwd=str(root_dir),
            stdout=log_fp,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        return json_ok({
            "ok": True,
            "pid": proc.pid,
            "logPath": str(log_path),
            "message": (
                "已弹出头条登录窗口，扫码登录后自动保存登录态"
                if login_only
                else "已启动本机浏览器自动填充草稿（绝不自动点发布，请到弹出的浏览器中核对并手动发布）"
            ),
        })
    except Exception as exc:
        return json_err(f"启动本机填草稿脚本失败: {exc}", 500)


def setup_toutiao_routes(app: web.Application) -> None:
    slug_re = r"{slug:[a-zA-Z0-9_-]+}"
    app.router.add_get("/api/toutiao", list_toutiao_articles)
    app.router.add_post("/api/toutiao", create_toutiao_article)
    app.router.add_get("/api/toutiao/browser-status", get_toutiao_browser_status)
    app.router.add_get(f"/api/toutiao/{slug_re}", get_toutiao_article)
    app.router.add_put(f"/api/toutiao/{slug_re}", save_toutiao_article)
    app.router.add_put(f"/api/toutiao/{slug_re}/meta", save_toutiao_meta)
    app.router.add_post(f"/api/toutiao/{slug_re}/export", export_toutiao_standalone)
    app.router.add_post(f"/api/toutiao/{slug_re}/upload", upload_toutiao_image)
    app.router.add_post(f"/api/toutiao/{slug_re}/open-folder", open_toutiao_standalone_folder)
    app.router.add_post(f"/api/toutiao/{slug_re}/fill-draft", fill_toutiao_draft)
