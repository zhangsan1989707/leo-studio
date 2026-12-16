"""微信公众号草稿箱 API（纯标准库）、14 天排期看板与幂等推送模块。"""

from __future__ import annotations

import json
import mimetypes
import re
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .common import (
    ARTICLES_DIR,
    BJT_TZ,
    META_FILE,
    MP_ENV_PATH,
    OUT_ARTICLES_DIR,
    PST_TZ,
    _bjt_weekday_cn,
    atomic_write_json,
    collect_pushed_dates,
    collect_scheduled_dates,
    load_article_bundle,
    resolve_image_path,
    resolve_mp_env,
    today_bjt_str,
)
from .cover_builder import generate_cover
from .html_builder import build_article

def _http_get_json(url: str) -> dict[str, Any]:
    with urllib.request.urlopen(url, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_post_json(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_post_file(url: str, field_name: str, filepath: Path) -> dict[str, Any]:
    boundary = "----WebKitFormBoundary" + uuid.uuid4().hex[:16]
    ctype = mimetypes.guess_type(str(filepath))[0] or "application/octet-stream"
    file_bytes = filepath.read_bytes()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field_name}"; filename="{filepath.name}"\r\n'
        f"Content-Type: {ctype}\r\n\r\n"
    ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _update_article_meta_after_push(slug: str, media_id: str, title: str) -> None:
    if META_FILE.is_file():
        try:
            ws_meta = json.loads(META_FILE.read_text(encoding="utf-8"))
        except Exception:
            ws_meta = {"version": 2, "episodes": {}, "articles": {}, "customIdeas": []}
    else:
        ws_meta = {"version": 2, "episodes": {}, "articles": {}, "customIdeas": []}
    ws_meta["version"] = max(2, int(ws_meta.get("version") or 1))
    articles_map = ws_meta.setdefault("articles", {})
    now_utc = datetime.now(timezone.utc)
    cur = articles_map.get(slug) if isinstance(articles_map.get(slug), dict) else {}
    cur["status"] = "draft_pushed"
    cur["draftMediaId"] = media_id
    cur["pushedTitle"] = title
    cur["pushedAtBjt"] = now_utc.astimezone(BJT_TZ).strftime("%Y-%m-%d %H:%M BJT")
    cur["pushedAtPst"] = now_utc.astimezone(PST_TZ).strftime("%Y-%m-%d %H:%M PST")
    articles_map[slug] = cur
    atomic_write_json(META_FILE, ws_meta)


def _print_daily_guard_banner(target_bjt: str, slot_bjt: str, today_bjt: str) -> None:
    wd = _bjt_weekday_cn(target_bjt)
    print("=" * 66, flush=True)
    if target_bjt > today_bjt:
        print(f"🛡️ 【一天只发一篇提醒】本篇排期为未来日期：{target_bjt} ({wd}) {slot_bjt} BJT", flush=True)
        print(f"⚠️ 推送到草稿箱后，请务必在微信后台设置【定时发表：{target_bjt}】！", flush=True)
        print("🚫 严禁点击「立即发表」，以免与今日或已定时文章撞车导致权重归零！", flush=True)
    else:
        print(f"🛡️ 【一天只发一篇安检通过】今日({target_bjt} {wd} BJT) 第 1/1 篇，今日额度将满！", flush=True)
        print("📌 发表后今日严禁再发第 2 篇；30 分钟内转 1-2 个群做 48h 推荐冷启动。", flush=True)
    print("=" * 66, flush=True)


def show_schedule(days_back: int = 3, days_ahead: int = 14, check_wechat: bool = False) -> int:
    """打印近 N 天北京日历排期与「一天只发一篇」防撞车看板。"""
    now_utc = datetime.now(timezone.utc)
    now_bjt = now_utc.astimezone(BJT_TZ)
    now_pst = now_utc.astimezone(PST_TZ)
    today_str = now_bjt.strftime("%Y-%m-%d")

    by_date: dict[str, list[dict[str, str]]] = {}
    unscheduled: list[dict[str, str]] = []
    if ARTICLES_DIR.is_dir():
        for aj in sorted(ARTICLES_DIR.glob("*/article.json")):
            slug = aj.parent.name
            try:
                d = json.loads(aj.read_text(encoding="utf-8"))
            except Exception:
                continue
            sd = str(d.get("scheduleDateBjt") or "").strip()
            item = {
                "slug": slug,
                "slot": str(d.get("scheduleSlotBjt") or "--:--").strip(),
                "track": str(d.get("track") or "").strip(),
                "title": str(d.get("title") or slug).strip(),
            }
            if sd:
                by_date.setdefault(sd, []).append(item)
            else:
                unscheduled.append(item)

    pushed_map = collect_pushed_dates()

    print("=" * 78, flush=True)
    print(
        f"📅 公众号「一天只发一篇」北京日历排期看板  |  当前: {now_bjt.strftime('%Y-%m-%d %H:%M BJT')} "
        f"({now_pst.strftime('%m-%d %H:%M PST')})",
        flush=True,
    )
    today_items = by_date.get(today_str, [])
    today_pushed = pushed_map.get(today_str, [])
    if len(today_items) >= 2:
        print(f"🚨 今日({today_str} BJT) 严重撞车！已排 {len(today_items)} 篇，请立即错峰！", flush=True)
    elif len(today_items) == 1 or today_pushed:
        print(f"🔒 今日({today_str} BJT) 限额已满 (1/1)，今日严禁再群发第 2 篇！", flush=True)
    else:
        print(f"✅ 今日({today_str} BJT) 尚有 1 个空档，可安排今日唯一一篇。", flush=True)
    print("=" * 78, flush=True)

    has_collision = False
    for offset in range(-days_back, days_ahead + 1):
        dt = (now_bjt + timedelta(days=offset)).strftime("%Y-%m-%d")
        wd = _bjt_weekday_cn(dt)
        marker = "◀ 今天" if dt == today_str else "      "
        items = by_date.get(dt, [])
        if len(items) >= 2:
            if dt >= today_str:
                has_collision = True
                print(f"🚨 {dt} ({wd}) {marker} | 撞车 ({len(items)} 篇！必须移走多余篇目)：", flush=True)
            else:
                print(f"⚠️ {dt} ({wd}) {marker} | 历史双发 ({len(items)} 篇，已过去)：", flush=True)
            for it in items:
                print(f"      - [{it['slot']}] {it['slug']} — {it['title'][:30]}", flush=True)
        elif len(items) == 1:
            it = items[0]
            print(f"🔒 {dt} ({wd}) {marker} | [{it['slot']}] {it['slug']} — {it['title'][:30]}", flush=True)
        else:
            print(f"🟢 {dt} ({wd}) {marker} | 空档（可排 1 篇）", flush=True)

    if unscheduled:
        print("-" * 78, flush=True)
        print(f"📝 未填写 scheduleDateBjt 的本地文章 ({len(unscheduled)} 篇，推送前建议补齐排期)：", flush=True)
        for it in unscheduled[:10]:
            print(f"   - {it['slug']} — {it['title'][:32]}", flush=True)

    if check_wechat:
        print("-" * 78, flush=True)
        env, _ = resolve_mp_env()
        appid, secret = env.get("WECHAT_APPID"), env.get("WECHAT_SECRET")
        if not appid or not secret:
            print("⚠️ 未配置 WECHAT_APPID / WECHAT_SECRET，跳过微信草稿箱实时核对", flush=True)
        else:
            try:
                tok = _http_get_json(
                    f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={appid}&secret={secret}"
                )
                token = tok.get("access_token")
                if not token:
                    print(f"⚠️ 获取微信 access_token 失败: {tok}", flush=True)
                else:
                    bg = _http_post_json(
                        f"https://api.weixin.qq.com/cgi-bin/draft/batchget?access_token={token}",
                        {"offset": 0, "count": 20, "no_content": 1},
                    )
                    drafts = bg.get("item", [])
                    print(f"☁️ 微信草稿箱实时待发 ({len(drafts)} 条，按更新时间倒序)：", flush=True)
                    for it in drafts[:10]:
                        ut = int(it.get("update_time") or 0)
                        ut_bjt = datetime.fromtimestamp(ut, BJT_TZ).strftime("%Y-%m-%d %H:%M BJT") if ut else "未知"
                        titles = [ni.get("title", "") for ni in it.get("content", {}).get("news_item", [])]
                        flag = " 🔥[今日写入]" if ut_bjt.startswith(today_str) else ""
                        print(f"   - [{ut_bjt}]{flag} {' / '.join(titles)}", flush=True)
            except Exception as exc:
                print(f"⚠️ 拉取微信草稿箱失败: {exc}", flush=True)

    print("=" * 78, flush=True)
    return 1 if has_collision else 0


def push_article_to_draft(slug: str, dry_run: bool = False, force: bool = False) -> dict[str, Any]:
    art_dir, meta, md = load_article_bundle(slug)
    from .pipeline import validate_article
    errors, warnings, _ = validate_article(slug, meta=meta, md=md, art_dir=art_dir)

    # 单日限发 1 篇实时安检（即使 scheduleDateBjt 留空也强制按今日北京日校验）
    today_bjt = today_bjt_str()
    sched_date = str(meta.get("scheduleDateBjt") or "").strip()
    sched_slot = str(meta.get("scheduleSlotBjt") or "20:30").strip()
    target_bjt = sched_date or today_bjt
    if not sched_date:
        all_sched = collect_scheduled_dates(exclude_slug=slug)
        if today_bjt in all_sched:
            errors.append(
                f"【一天只发一篇拦截】本篇未设排期日，而今日({today_bjt} BJT) 已有排期文章："
                f"{', '.join(all_sched[today_bjt])}！请先设置未来空闲的 scheduleDateBjt 再推送"
            )
        pushed_map = collect_pushed_dates(exclude_slug=slug)
        if today_bjt in pushed_map:
            others = [x["slug"] for x in pushed_map[today_bjt]]
            errors.append(
                f"【一天只发一篇拦截】本篇未设排期日，而今日({today_bjt} BJT) 已推送过："
                f"{', '.join(others)}！若为提前备稿，请设置未来空闲的 scheduleDateBjt"
            )

    if errors and not force:
        raise RuntimeError("红线质检未通过，已阻断推送：\n" + "\n".join(f"- {e}" for e in errors))
    for w in warnings:
        print(f"⚠️ {w}", flush=True)

    out_dir = OUT_ARTICLES_DIR / slug
    html_path = out_dir / "formatted.html"
    if not html_path.is_file():
        html_path = build_article(slug, also_cover=True)
    cover_path = out_dir / "cover_235x1.png"
    if not cover_path.is_file():
        legacy_cov = art_dir / "cover.png"
        if legacy_cov.is_file():
            cover_path = legacy_cov
        else:
            cover_path, _ = generate_cover(slug)

    html = html_path.read_text(encoding="utf-8")
    title = str(meta.get("title") or slug).strip()
    author = str(meta.get("author") or "Leohang").strip()
    source_url = str(meta.get("sourceUrl") or "").strip()
    topic_id = str(meta.get("topicId") or "").strip()

    local_imgs = sorted(
        {
            m
            for m in re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', html)
            if not m.startswith(("http://", "https://", "data:"))
        }
    )

    if dry_run:
        _print_daily_guard_banner(target_bjt, sched_slot, today_bjt)
        print(f"[DRY-RUN] 标题: {title}", flush=True)
        print(f"[DRY-RUN] 封面: {cover_path}", flush=True)
        print(f"[DRY-RUN] 待上传正文图片 ({len(local_imgs)} 张): {local_imgs}", flush=True)
        print(f"[DRY-RUN] 阅读原文: {source_url or '(无)'}", flush=True)
        return {"ok": True, "dryRun": True, "title": title, "images": len(local_imgs), "targetBjt": target_bjt}

    env, env_src = resolve_mp_env()
    appid = env.get("WECHAT_APPID")
    secret = env.get("WECHAT_SECRET")
    if not appid or not secret:
        raise RuntimeError(
            f"未配置 WECHAT_APPID / WECHAT_SECRET。请在 {MP_ENV_PATH} 中填写凭证。"
        )
    print(f"🔑 使用凭证源: {env_src}", flush=True)

    tok = _http_get_json(
        f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={appid}&secret={secret}"
    )
    if "access_token" not in tok:
        raise RuntimeError(f"获取 access_token 失败（请检查公众号后台 IP 白名单）: {tok}")
    token = tok["access_token"]

    # 幂等查重 + 微信草稿箱「今日单日限额 1 篇」实时核对
    if not force:
        try:
            bg = _http_post_json(
                f"https://api.weixin.qq.com/cgi-bin/draft/batchget?access_token={token}",
                {"offset": 0, "count": 20, "no_content": 1},
            )
            today_other_drafts: list[str] = []
            for it in bg.get("item", []):
                ut = int(it.get("update_time") or 0)
                ut_bjt_day = datetime.fromtimestamp(ut, BJT_TZ).strftime("%Y-%m-%d") if ut else ""
                for ni in it.get("content", {}).get("news_item", []):
                    nt = str(ni.get("title") or "").strip()
                    if nt == title:
                        print(f"⏭️ 草稿箱已存在同名文章《{title}》，跳过重复推送（加 --force 可强制推送）", flush=True)
                        return {"ok": True, "skipped": True, "title": title}
                    if ut_bjt_day == today_bjt and nt:
                        today_other_drafts.append(nt)
            if today_other_drafts:
                if target_bjt == today_bjt:
                    raise RuntimeError(
                        f"🚨【一天只发一篇硬门禁】微信草稿箱今日({today_bjt} BJT) 已有其他草稿："
                        f"{' / '.join(today_other_drafts)}。严禁同一北京自然日发 ≥2 篇！"
                        "若本篇是提前备稿，请先将 article.json 的 scheduleDateBjt 设为未来空闲日期再推（或加 --force）。"
                    )
                else:
                    print(
                        f"⚠️ 提示：微信草稿箱今日({today_bjt} BJT) 已有草稿：{' / '.join(today_other_drafts)}；"
                        f"本篇排期为未来 {target_bjt}，允许提前入箱但切勿今日群发！",
                        flush=True,
                    )
        except RuntimeError:
            raise
        except Exception as exc:
            print(f"⚠️ 拉取草稿箱列表失败，继续执行: {exc}", flush=True)

    _print_daily_guard_banner(target_bjt, sched_slot, today_bjt)

    # 1. 上传封面
    print(f"📤 上传封面: {cover_path.name}", flush=True)
    cov_res = _http_post_file(
        f"https://api.weixin.qq.com/cgi-bin/material/add_material?access_token={token}&type=image",
        "media",
        cover_path,
    )
    if "media_id" not in cov_res:
        raise RuntimeError(f"封面上传失败: {cov_res}")
    thumb_media_id = cov_res["media_id"]

    # 2. 上传正文配图并替换路径
    for img_rel in local_imgs:
        img_abs = resolve_image_path(art_dir, img_rel, topic_id=topic_id)
        if img_abs is None:
            raise FileNotFoundError(f"找不到正文图片: {img_rel}")
        print(f"📤 上传正文图: {img_abs.name}", flush=True)
        up = _http_post_file(
            f"https://api.weixin.qq.com/cgi-bin/media/uploadimg?access_token={token}",
            "media",
            img_abs,
        )
        if "url" not in up:
            raise RuntimeError(f"正文图片上传失败 ({img_rel}): {up}")
        html = html.replace(img_rel, up["url"])

    # 3. 推送草稿箱
    plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()
    digest = str(meta.get("digest") or plain[:90]).strip()[:110]
    res = _http_post_json(
        f"https://api.weixin.qq.com/cgi-bin/draft/add?access_token={token}",
        {
            "articles": [
                {
                    "title": title,
                    "author": author,
                    "digest": digest,
                    "content": html,
                    "content_source_url": source_url,
                    "thumb_media_id": thumb_media_id,
                    "need_open_comment": 1,
                    "only_fans_can_comment": 0,
                }
            ]
        },
    )
    if "media_id" not in res:
        raise RuntimeError(f"写入草稿箱失败: {res}")

    media_id = res["media_id"]
    _update_article_meta_after_push(slug, media_id, title)
    print(f"✅ 推送草稿箱成功！media_id={media_id}", flush=True)
    return {"ok": True, "mediaId": media_id, "title": title}

