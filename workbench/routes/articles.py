"""公众号图文与贴图 (mp) 路由模块。"""

from __future__ import annotations

import json
import re
import urllib.parse
from pathlib import Path
from typing import Any

from aiohttp import web

from mp import pipeline as mp_pipe
from routes.common import (
    json_err,
    json_ok,
    open_in_finder,
    read_json_body,
    safe_under,
    save_uploaded_stream,
)
from services import events as ev
from services.articles import (
    ALLOWED_ARTICLE_IMG_EXTS,
    ARTICLES_DIR,
    OUT_ARTICLES_DIR,
    build_starter_article,
    invalidate_article_cache,
    merge_article_meta,
    summarize_article,
)
from services.storage import atomic_write_json, load_workspace_meta, update_workspace_meta
from services.wechat_mp import (
    get_mp_status,
    launch_derive_from_article,
    launch_mp_build,
    launch_mp_cover,
    launch_mp_push,
)


def _emit_article_patch(slug: str, summary: dict[str, Any]) -> None:
    ev.next_rev()
    ev.emit("article.patch", {"slug": slug, "summary": summary})


async def get_article(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    art_json = ARTICLES_DIR / slug / "article.json"
    if not art_json.is_file():
        return json_err(f"找不到公众号文章 {slug}", 404)
    try:
        article_data = json.loads(art_json.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return json_err(f"article.json 解析失败: {exc}", 422)
    md_path = ARTICLES_DIR / slug / "article.md"
    src_path = ARTICLES_DIR / slug / "sources.md"
    html_path = OUT_ARTICLES_DIR / slug / "formatted.html"
    markdown = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
    sources = src_path.read_text(encoding="utf-8") if src_path.is_file() else ""
    formatted_html = html_path.read_text(encoding="utf-8") if html_path.is_file() else mp_pipe.render_wechat_html(markdown, article_data)
    summary = summarize_article(art_json, load_workspace_meta())
    return json_ok({
        "summary": summary,
        "article": article_data,
        "markdown": markdown,
        "sources": sources,
        "formattedHtml": formatted_html,
        "mpStatus": get_mp_status(),
    })


async def create_article(request: web.Request) -> web.Response:
    try:
        body = await read_json_body(request)
        slug = re.sub(r"[^a-z0-9_-]", "-", str(body.get("slug") or "").strip().lower()).strip("-_")
        if not slug or len(slug) < 2:
            return json_err("slug 需为至少 2 位的小写字母/数字/连字符", 400)
        art_dir = ARTICLES_DIR / slug
        if (art_dir / "article.json").exists():
            return json_err(f"文章 {slug} 已存在", 409)
        (art_dir / "assets").mkdir(parents=True, exist_ok=True)
        art_json, md_text, src_text = build_starter_article(
            slug=slug,
            title=str(body.get("title") or slug).strip(),
            track=str(body.get("track") or "ai_bigtech").strip(),
            target_date_bjt=str(body.get("targetDateBjt") or body.get("scheduleDateBjt") or "").strip(),
            digest=str(body.get("digest") or "").strip(),
            source_episode=str(body.get("sourceEpisode") or body.get("linkedEpisode") or "").strip(),
            cover_variant=str(body.get("coverVariant") or "").strip(),
        )
        atomic_write_json(art_dir / "article.json", art_json)
        (art_dir / "article.md").write_text(md_text, encoding="utf-8")
        (art_dir / "sources.md").write_text(src_text, encoding="utf-8")
        invalidate_article_cache(slug)
        summary = summarize_article(art_dir / "article.json", load_workspace_meta())
        _emit_article_patch(slug, summary)
        return json_ok({"ok": True, "slug": slug, "summary": summary}, status=201)
    except Exception as exc:
        return json_err(f"创建公众号文章失败: {exc}", 400)


async def save_article(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    art_dir = ARTICLES_DIR / slug
    art_json = art_dir / "article.json"
    if not art_json.is_file():
        return json_err("文章不存在", 404)
    try:
        body = await read_json_body(request)
        if isinstance(body.get("article"), dict):
            atomic_write_json(art_json, body["article"])
        if isinstance(body.get("markdown"), str):
            (art_dir / "article.md").write_text(body["markdown"], encoding="utf-8")
        if isinstance(body.get("sources"), str):
            (art_dir / "sources.md").write_text(body["sources"], encoding="utf-8")
        invalidate_article_cache(slug)
        summary = summarize_article(art_json, load_workspace_meta())
        art_data = json.loads(art_json.read_text(encoding="utf-8"))
        md_text = (art_dir / "article.md").read_text(encoding="utf-8") if (art_dir / "article.md").is_file() else ""
        _emit_article_patch(slug, summary)
        return json_ok({
            "ok": True,
            "summary": summary,
            "article": art_data,
            "formattedHtml": mp_pipe.render_wechat_html(md_text, art_data),
        })
    except Exception as exc:
        return json_err(f"保存文章失败: {exc}", 400)


async def save_article_meta(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    try:
        patch = await read_json_body(request)

        def _mutate(ws_meta: dict[str, Any]) -> dict[str, Any]:
            cur = merge_article_meta(ws_meta.get("articles", {}).get(slug))
            for k in ("status", "scheduledDateBjt", "publishedAt", "draftMediaId", "notes", "derivedEpisodeSlug"):
                if k in patch:
                    cur[k] = patch[k]
            if isinstance(patch.get("metrics"), dict):
                cur["metrics"].update(patch["metrics"])
            ws_meta.setdefault("articles", {})[slug] = cur
            return cur

        ws_meta, current = update_workspace_meta(_mutate)
        invalidate_article_cache(slug)
        art_json = ARTICLES_DIR / slug / "article.json"
        if art_json.is_file():
            _emit_article_patch(slug, summarize_article(art_json, ws_meta))
        return json_ok({"ok": True, "meta": current})
    except Exception as exc:
        return json_err(f"更新文章状态失败: {exc}", 400)


async def validate_article_draft(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    art_dir = ARTICLES_DIR / slug
    try:
        body = await read_json_body(request)
        art_obj = body.get("article") if isinstance(body.get("article"), dict) else {}
        md_text = str(body.get("markdown") or "")
        errs, warns = mp_pipe.validate_article(art_dir, art_obj, md_text)
        status = "error" if errs else ("warn" if warns else "ok")
        return json_ok({"validation": {"errors": errs, "warnings": warns, "status": status}})
    except Exception as exc:
        return json_err(f"校验文章失败: {exc}", 400)


async def upload_article_image(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    art_dir = ARTICLES_DIR / slug
    if not (art_dir / "article.json").is_file():
        return json_err("文章不存在", 404)
    try:
        raw_name = urllib.parse.unquote(request.rel_url.query.get("filename", "image.png"))
        ext = Path(raw_name).suffix.lower()
        if ext not in ALLOWED_ARTICLE_IMG_EXTS:
            return json_err(f"不支持的图片格式 {ext}", 400)
        safe_stem = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(raw_name).stem).strip("_") or "img"
        dest = safe_under(art_dir / "assets", f"{safe_stem}{ext}")
        if not dest:
            return json_err("非法的图片文件名", 400)
        await save_uploaded_stream(request, dest, max_bytes=20 * 1024 * 1024, prefix=".mpimg_")
        invalidate_article_cache(slug)
        summary = summarize_article(art_dir / "article.json", load_workspace_meta())
        _emit_article_patch(slug, summary)
        ver = int(dest.stat().st_mtime)
        return json_ok({
            "ok": True,
            "name": dest.name,
            "relPath": f"assets/{dest.name}",
            "markdownSnippet": f"![图片说明](assets/{dest.name})",
            "url": f"/media/articles/{urllib.parse.quote(slug)}/assets/{urllib.parse.quote(dest.name)}?v={ver}",
            "summary": summary,
        })
    except ValueError as exc:
        return json_err(str(exc), 400)
    except Exception as exc:
        return json_err(f"上传配图失败: {exc}", 500)


async def build_article(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    try:
        body = await read_json_body(request)
        rec = launch_mp_build(slug, also_cover=bool(body.get("withCover") or body.get("alsoCover")))
        return json_ok({"ok": True, "task": rec.to_dict()}, status=202)
    except Exception as exc:
        return json_err(f"构建文章失败: {exc}", 500)


async def render_article_cover(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    try:
        rec = launch_mp_cover(slug)
        return json_ok({"ok": True, "task": rec.to_dict()}, status=202)
    except Exception as exc:
        return json_err(f"生成文章封面失败: {exc}", 500)


async def push_article_draft(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    try:
        body = await read_json_body(request)
        rec = launch_mp_push(slug, dry_run=bool(body.get("dryRun", False)), force=bool(body.get("force", False)))
        return json_ok({"ok": True, "task": rec.to_dict()}, status=202)
    except Exception as exc:
        return json_err(f"推送草稿箱失败: {exc}", 500)


async def open_article_folder(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    target = ARTICLES_DIR / slug
    return open_in_finder(target if target.is_dir() else ARTICLES_DIR)


async def derive_episode(request: web.Request) -> web.Response:
    slug = request.match_info["slug"]
    try:
        rec = launch_derive_from_article(slug)
        return json_ok({"ok": True, "task": rec.to_dict()}, status=202)
    except Exception as exc:
        return json_err(f"文章转视频失败: {exc}", 500)


def setup_article_routes(app: web.Application) -> None:
    slug_re = r"{slug:[a-zA-Z0-9_-]+}"
    app.router.add_get(f"/api/articles/{slug_re}", get_article)
    app.router.add_post("/api/articles", create_article)
    app.router.add_put(f"/api/articles/{slug_re}", save_article)
    app.router.add_put(f"/api/articles/{slug_re}/meta", save_article_meta)
    app.router.add_post(f"/api/articles/{slug_re}/validate", validate_article_draft)
    app.router.add_post(f"/api/articles/{slug_re}/upload", upload_article_image)
    app.router.add_post(f"/api/articles/{slug_re}/build", build_article)
    app.router.add_post(f"/api/articles/{slug_re}/cover", render_article_cover)
    app.router.add_post(f"/api/articles/{slug_re}/push", push_article_draft)
    app.router.add_post(f"/api/articles/{slug_re}/open-folder", open_article_folder)
    app.router.add_post(f"/api/articles/{slug_re}/derive-episode", derive_episode)
