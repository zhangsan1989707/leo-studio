"""WeChat Official Account (mp) article discovery, caching, schedule guard, and starter builder."""

from __future__ import annotations

import json
import re
import sys
import threading
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
WORKBENCH_DIR = Path(__file__).resolve().parent.parent
ARTICLES_DIR = ROOT_DIR / "articles"
OUT_ARTICLES_DIR = ROOT_DIR / "out" / "articles"
PUBLIC_DIR = ROOT_DIR / "public"
SHARED_ASSETS_DIR = PUBLIC_DIR / "shared"

if str(ROOT_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "scripts"))
from mp import pipeline as mp_pipe  # noqa: E402

BJT_TZ = timezone(timedelta(hours=8))
PST_TZ = timezone(timedelta(hours=-8))

ALLOWED_ARTICLE_IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

_ARTICLE_CACHE_LOCK = threading.Lock()
_ARTICLE_CACHE: dict[str, tuple[tuple[Any, ...], dict[str, Any]]] = {}


def invalidate_article_cache(slug: str | None = None) -> None:
    with _ARTICLE_CACHE_LOCK:
        if not slug:
            _ARTICLE_CACHE.clear()
            return
        for k in [k for k in _ARTICLE_CACHE if f"/{slug}/" in k]:
            _ARTICLE_CACHE.pop(k, None)


def default_toutiao_meta() -> dict[str, Any]:
    return {
        "enabled": False,
        "status": "draft",  # draft | exported | published
        "contentType": "article",  # article | weitoutiao
        "claimOriginal": True,
        "claimExclusive": False,  # 首发不是必选，仅 S/A 级独家稿勾选
        "publishedAtBjt": "",
        "exclusiveLockUntilBjt": "",  # ISO 8601 (+08:00), publishedAt + 72h
        "activityName": "",
        "seriesTag": "",
        "aiDisclosed": True,
        "boostPackUsed": 0,
        "notes": "",
    }


def get_toutiao_exclusive_lock_info(meta: dict[str, Any] | None) -> dict[str, Any]:
    """Check whether Toutiao 72h exclusive lock is currently active."""
    tt = (meta or {}).get("toutiao") if isinstance(meta, dict) else None
    if not isinstance(tt, dict):
        return {"locked": False, "unlockAtBjt": "", "remainingHours": 0.0}
    if not tt.get("claimExclusive") or tt.get("status") != "published":
        return {"locked": False, "unlockAtBjt": "", "remainingHours": 0.0}
    lock_str = str(tt.get("exclusiveLockUntilBjt") or "").strip()
    if not lock_str:
        return {"locked": False, "unlockAtBjt": "", "remainingHours": 0.0}
    try:
        unlock_dt = datetime.fromisoformat(lock_str)
        if unlock_dt.tzinfo is None:
            unlock_dt = unlock_dt.replace(tzinfo=BJT_TZ)
        now_bjt = datetime.now(BJT_TZ)
        diff_sec = (unlock_dt - now_bjt).total_seconds()
        if diff_sec > 0:
            return {
                "locked": True,
                "unlockAtBjt": unlock_dt.astimezone(BJT_TZ).strftime("%Y-%m-%d %H:%M BJT"),
                "remainingHours": round(diff_sec / 3600.0, 1),
            }
    except Exception:
        pass
    return {"locked": False, "unlockAtBjt": "", "remainingHours": 0.0}


def default_article_meta() -> dict[str, Any]:
    return {
        "status": "draft",  # draft | draft_pushed | scheduled | published | archived
        "draftMediaId": "",
        "pushedAtBjt": "",
        "pushedAtPst": "",
        "scheduledAtBjt": "",
        "publishedAtBjt": "",
        "checklist": {
            "originalDeclared": False,
            "inlineAdEnabled": False,
            "collectionTagged": False,
            "sourceUrlChecked": False,
            "safeZoneChecked": False,
        },
        "metrics": {
            "views48h": None,
            "recommend48h": None,
            "shares48h": None,
            "collects48h": None,
            "search7d": None,
            "views7d": None,
            "revenueYuan": None,
            "rpm": None,
        },
        "toutiao": default_toutiao_meta(),
        "toutiaoLock": {"locked": False, "unlockAtBjt": "", "remainingHours": 0.0},
        "notes": "",
        "recommendation": None,
    }


def _normalize_article_recommendation(raw: Any) -> dict[str, str] | None:
    if not isinstance(raw, dict):
        return None
    reason = str(raw.get("reason") or "").strip()
    benefit = str(raw.get("benefit") or "").strip()
    if not reason and not benefit:
        return None
    out: dict[str, str] = {
        "priority": str(raw.get("priority") or "A").strip().upper() or "A",
        "reason": reason,
        "benefit": benefit,
    }
    timing = str(raw.get("timing") or "").strip()
    if timing:
        out["timing"] = timing
    return out


def merge_article_meta(stored: dict[str, Any] | None, fallback_rec: Any = None) -> dict[str, Any]:
    base = default_article_meta()
    if isinstance(stored, dict):
        for k in ("status", "draftMediaId", "pushedAtBjt", "pushedAtPst", "scheduledAtBjt", "publishedAtBjt", "notes"):
            if isinstance(stored.get(k), str):
                base[k] = stored[k]
        if isinstance(stored.get("checklist"), dict):
            base["checklist"].update(stored["checklist"])
        if isinstance(stored.get("metrics"), dict):
            base["metrics"].update(stored["metrics"])
        if isinstance(stored.get("toutiao"), dict):
            base["toutiao"].update(stored["toutiao"])
        rec = _normalize_article_recommendation(stored.get("recommendation"))
        if rec is not None:
            base["recommendation"] = rec
    if base["recommendation"] is None:
        base["recommendation"] = _normalize_article_recommendation(fallback_rec)
    base["toutiaoLock"] = get_toutiao_exclusive_lock_info(base)
    # 自动计算 RPM（元 / 千读）
    rev = base["metrics"].get("revenueYuan")
    views = base["metrics"].get("views7d") or base["metrics"].get("views48h")
    if isinstance(rev, (int, float)) and isinstance(views, (int, float)) and views > 0:
        base["metrics"]["rpm"] = round((rev / views) * 1000.0, 2)
    return base


def _scan_article_assets(slug: str, art_dir: Path, topic_id: str = "") -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    assets_dir = art_dir / "assets"
    if assets_dir.is_dir():
        for f in sorted(assets_dir.iterdir()):
            if f.is_file() and f.suffix.lower() in ALLOWED_ARTICLE_IMG_EXTS:
                mtime = int(f.stat().st_mtime)
                items.append({
                    "name": f.name,
                    "relPath": f"assets/{f.name}",
                    "scope": "article",
                    "sizeKb": round(f.stat().st_size / 1024, 1),
                    "url": f"/media/articles/{urllib.parse.quote(slug)}/assets/{urllib.parse.quote(f.name)}?v={mtime}",
                })
    if topic_id:
        shared_dir = SHARED_ASSETS_DIR / topic_id
        if shared_dir.is_dir():
            for f in sorted(shared_dir.iterdir()):
                if f.is_file() and f.suffix.lower() in ALLOWED_ARTICLE_IMG_EXTS:
                    mtime = int(f.stat().st_mtime)
                    items.append({
                        "name": f.name,
                        "relPath": f"shared/{topic_id}/{f.name}",
                        "scope": "shared",
                        "sizeKb": round(f.stat().st_size / 1024, 1),
                        "url": f"/media/public/shared/{urllib.parse.quote(topic_id)}/{urllib.parse.quote(f.name)}?v={mtime}",
                    })
    return items


def _get_article_build_info(slug: str, art_dir: Path) -> dict[str, Any]:
    out_dir = OUT_ARTICLES_DIR / slug
    html_file = out_dir / "formatted.html"
    cov_full = out_dir / "cover_235x1.png"
    cov_1x1 = out_dir / "cover_1x1_preview.png"
    md_file = art_dir / "article.md"

    md_mtime = md_file.stat().st_mtime if md_file.is_file() else 0.0
    html_mtime = html_file.stat().st_mtime if html_file.is_file() else 0.0
    has_html = html_file.is_file()
    if not has_html:
        build_status = "none"
    elif md_mtime > html_mtime + 2.0:
        build_status = "stale"
    else:
        build_status = "ready"

    tt_dir = out_dir / "toutiao"
    tt_bundle = tt_dir / "publish_bundle.json"
    tt_cov = tt_dir / "cover_16x9.png"
    return {
        "status": build_status,
        "hasHtml": has_html,
        "hasCover": cov_full.is_file(),
        "hasCover1x1": cov_1x1.is_file(),
        "htmlMtime": int(html_mtime * 1000) if html_mtime else None,
        "coverUrl": (
            f"/media/out-articles/{urllib.parse.quote(slug)}/cover_235x1.png?v={int(cov_full.stat().st_mtime)}"
            if cov_full.is_file()
            else None
        ),
        "cover1x1Url": (
            f"/media/out-articles/{urllib.parse.quote(slug)}/cover_1x1_preview.png?v={int(cov_1x1.stat().st_mtime)}"
            if cov_1x1.is_file()
            else None
        ),
        "hasToutiaoBundle": tt_bundle.is_file(),
        "toutiaoCoverUrl": (
            f"/media/out-articles/{urllib.parse.quote(slug)}/toutiao/cover_16x9.png?v={int(tt_cov.stat().st_mtime)}"
            if tt_cov.is_file()
            else None
        ),
    }


def _article_cache_key(art_json: Path, ws_meta: dict[str, Any]) -> tuple[Any, ...]:
    slug = art_json.parent.name
    md_path = art_json.parent / "article.md"
    out_dir = OUT_ARTICLES_DIR / slug
    html_path = out_dir / "formatted.html"
    cov_path = out_dir / "cover_235x1.png"
    def _mt(p: Path) -> int:
        try:
            return p.stat().st_mtime_ns if p.is_file() else 0
        except OSError:
            return 0
    meta_str = json.dumps(ws_meta.get("articles", {}).get(slug) or {}, sort_keys=True, ensure_ascii=False)
    return (str(art_json), _mt(art_json), _mt(md_path), _mt(html_path), _mt(cov_path), meta_str)


def summarize_article(art_json: Path, ws_meta: dict[str, Any]) -> dict[str, Any]:
    slug = art_json.parent.name
    art_dir = art_json.parent
    try:
        data = json.loads(art_json.read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "slug": slug,
            "title": f"[JSON 解析失败] {slug}",
            "kind": "article",
            "tier": "A",
            "track": "bigtech_capital",
            "topicId": "",
            "linkedEpisode": "",
            "author": "Leohang",
            "digest": str(exc),
            "template": "modern_minimal",
            "collectionTag": "",
            "ctaKeyword": "",
            "sourceUrl": "",
            "score": 0,
            "scheduleDateBjt": "",
            "scheduleSlotBjt": "20:30",
            "hasRealPersonOrEvent": False,
            "wordCount": 0,
            "imageCount": 0,
            "validation": {"errors": [str(exc)], "warnings": [], "status": "error"},
            "build": _get_article_build_info(slug, art_dir),
            "assets": [],
            "meta": default_article_meta(),
        }

    md_path = art_dir / "article.md"
    md = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
    errs, warns, stats = mp_pipe.validate_article(slug, meta=data, md=md, art_dir=art_dir)
    val_status = "error" if errs else ("warn" if warns else "ok")
    topic_id = str(data.get("topicId") or "").strip()

    return {
        "slug": slug,
        "targetPlatform": str(data.get("targetPlatform") or "wechat_mp"),
        "title": str(data.get("title") or slug),
        "kind": str(data.get("kind") or "article"),
        "tier": str(data.get("tier") or "A"),
        "track": str(data.get("track") or "bigtech_capital"),
        "topicId": topic_id,
        "linkedEpisode": str(data.get("linkedEpisode") or ""),
        "author": str(data.get("author") or "Leohang"),
        "digest": str(data.get("digest") or ""),
        "template": str(data.get("template") or "modern_minimal"),
        "collectionTag": str(data.get("collectionTag") or ""),
        "ctaKeyword": str(data.get("ctaKeyword") or ""),
        "sourceUrl": str(data.get("sourceUrl") or ""),
        "score": int(data.get("score") or 80),
        "scheduleDateBjt": str(data.get("scheduleDateBjt") or ""),
        "scheduleSlotBjt": str(data.get("scheduleSlotBjt") or "20:30"),
        "hasRealPersonOrEvent": bool(data.get("hasRealPersonOrEvent", False)),
        "wordCount": stats["wordCount"],
        "imageCount": stats["imageCount"],
        "validation": {"errors": errs, "warnings": warns, "status": val_status},
        "build": _get_article_build_info(slug, art_dir),
        "assets": _scan_article_assets(slug, art_dir, topic_id=topic_id),
        "meta": merge_article_meta(ws_meta.get("articles", {}).get(slug), fallback_rec=data.get("recommendation")),
    }


def summarize_article_cached(art_json: Path, ws_meta: dict[str, Any]) -> dict[str, Any]:
    key = _article_cache_key(art_json, ws_meta)
    cid = str(art_json)
    with _ARTICLE_CACHE_LOCK:
        hit = _ARTICLE_CACHE.get(cid)
        if hit is not None and hit[0] == key:
            return hit[1]
    summary = summarize_article(art_json, ws_meta)
    with _ARTICLE_CACHE_LOCK:
        _ARTICLE_CACHE[cid] = (key, summary)
    return summary


def list_all_articles(ws_meta: dict[str, Any]) -> list[dict[str, Any]]:
    if not ARTICLES_DIR.is_dir():
        return []
    paths = sorted(ARTICLES_DIR.glob("*/article.json"), key=lambda p: p.parent.name)
    return [summarize_article_cached(p, ws_meta) for p in paths]


def _load_wechat_mp_decisions_by_date() -> tuple[dict[str, dict[str, Any]], int]:
    """只读查询 data/growth.sqlite3 中公众号的动态发布决策与单日上限。"""
    import sqlite3

    db_path = ROOT_DIR / "data" / "growth.sqlite3"
    default_hard_max = 1
    if not db_path.is_file():
        return {}, default_hard_max

    by_date: dict[str, dict[str, Any]] = {}
    latest_hard_max = default_hard_max
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=2.0)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                """
                SELECT decision_date, recommended_count, decision_action, status,
                       resource_constraints_json, created_at
                FROM daily_publish_decisions
                WHERE platform = 'wechat_mp'
                ORDER BY decision_date DESC, created_at DESC
                LIMIT 30
                """
            ).fetchall()
            for r in rows:
                d_str = str(r["decision_date"] or "").strip()
                if not d_str or d_str in by_date:
                    continue
                hard_max = default_hard_max
                try:
                    rc = json.loads(r["resource_constraints_json"] or "{}")
                    plat_rc = (rc.get("platforms") or {}).get("wechat_mp") or {}
                    if isinstance(plat_rc.get("hard_max"), int):
                        hard_max = max(0, int(plat_rc["hard_max"]))
                except Exception:
                    pass
                if not by_date:
                    latest_hard_max = hard_max
                by_date[d_str] = {
                    "recommendedCount": int(r["recommended_count"]),
                    "decisionAction": str(r["decision_action"] or ""),
                    "decisionStatus": str(r["status"] or ""),
                    "hardMax": hard_max,
                }
        finally:
            conn.close()
    except Exception:
        return {}, default_hard_max
    return by_date, latest_hard_max


def build_bjt_schedule_strip(articles: list[dict[str, Any]], days: int = 7) -> list[dict[str, Any]]:
    """生成未来 N 天北京日历排期条（优先接入 Growth OS 2.0 动态发布评估，含 BJT/PST 双时区标签）。"""
    now_bjt = datetime.now(BJT_TZ)
    by_date: dict[str, list[dict[str, Any]]] = {}
    for art in articles:
        if art.get("targetPlatform") == "toutiao":
            continue
        if (art.get("meta") or {}).get("status") == "archived":
            continue
        d = str(art.get("scheduleDateBjt") or "").strip()
        if d:
            by_date.setdefault(d, []).append({
                "slug": art["slug"],
                "title": art["title"],
                "track": art["track"],
                "kind": art["kind"],
                "status": art["meta"]["status"],
            })

    decisions_by_date, default_hard_max = _load_wechat_mp_decisions_by_date()
    strip: list[dict[str, Any]] = []
    weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    for offset in range(days):
        day_bjt = now_bjt + timedelta(days=offset)
        date_str = day_bjt.strftime("%Y-%m-%d")
        # 20:30 BJT 对应的 PST 时间
        slot_bjt = day_bjt.replace(hour=20, minute=30, second=0, microsecond=0)
        slot_pst = slot_bjt.astimezone(PST_TZ)
        items = by_date.get(date_str, [])
        dec = decisions_by_date.get(date_str)
        hard_max = dec["hardMax"] if dec else default_hard_max
        strip.append({
            "dateBjt": date_str,
            "labelBjt": f"{day_bjt.strftime('%m/%d')} {weekdays[day_bjt.weekday()]}",
            "labelPst": f"{slot_pst.strftime('%m/%d %H:%M')} PST",
            "isToday": offset == 0,
            "collision": len(items) > hard_max,
            "recommendedCount": dec["recommendedCount"] if dec else None,
            "hardMax": hard_max,
            "decisionAction": dec["decisionAction"] if dec else "",
            "decisionStatus": dec["decisionStatus"] if dec else "",
            "items": items,
        })
    return strip


def build_starter_article(
    slug: str,
    title: str,
    track: str = "bigtech_capital",
    tier: str = "A",
    kind: str = "article",
    digest: str = "",
    schedule_date_bjt: str = "",
    topic_id: str = "",
    linked_episode: str = "",
) -> tuple[dict[str, Any], str, str]:
    is_tools = track == "ai_tools_config"
    article_json = {
        "slug": slug,
        "topicId": topic_id or slug,
        "linkedEpisode": linked_episode,
        "kind": kind or "article",
        "tier": tier or ("B" if is_tools else "A"),
        "track": track or "bigtech_capital",
        "title": title[:32],
        "author": "Leohang",
        "digest": (digest or title)[:90],
        "template": "modern_minimal",
        "collectionTag": "#Claude Code 实战" if is_tools else "#AI与硅谷算力深度",
        "ctaKeyword": slug.split("-")[0],
        "sourceUrl": "",
        "score": 82,
        "scheduleDateBjt": schedule_date_bjt,
        "scheduleSlotBjt": "20:30",
        "hasRealPersonOrEvent": not is_tools,
        "cover": {
            "bgImage": "",
            "fgImage": "",
            "badge": "AI 工具实测 · 附配置" if is_tools else "AI 算力资本深度",
            "badgeBg": "#134E4A" if is_tools else "#0C4A6E",
            "badgeBorder": "#2DD4BF" if is_tools else "#38BDF8",
            "badgeFg": "#CCFBF1" if is_tools else "#BAE6FD",
            "h1": title[:9],
            "h2": title[9:18],
            "h2Color": "#34D399" if is_tools else "#FBBF24",
            "sub": (digest or title)[:24],
        },
        "photos": [],
    }

    md = (
        f"# {title}\n\n"
        f"{digest or '这里写 150-250 字强场景开头：具体时间点 + 真实痛点/事件 + 反常识核心结论。'}\n\n"
        f"## 一、事件核心与硬核数据对比\n\n"
        f"在这里补齐一手数据与现场证据。\n\n"
        f"| 维度 | 传统方案 / 旧格局 | 最新变化 / 实测结果 |\n"
        f"| --- | --- | --- |\n"
        f"| 核心指标 | 待补充 | 待补充 |\n\n"
        f"## 二、底层逻辑与真实边界\n\n"
        f"拆解背后为什么发生、哪些场景不适用、普通人容易踩的坑。\n\n"
        f"## 三、一屏可抄速查清单（收藏防走丢）\n\n"
        f"```bash\n"
        f"# 在这里放可直接复制的配置或 3 步排查命令\n"
        f"```\n\n"
        f"如果这篇拆解帮到你，**顺手转给一起关注 AI 的同事或技术群**，回复关键词【{article_json['ctaKeyword']}】获取完整速查清单。\n"
    )
    sources_md = (
        f"# 资料来源（内部留档，永不进入正文）\n\n"
        f"- 选题：{title}\n"
        f"- 创建时间：{datetime.now(BJT_TZ).strftime('%Y-%m-%d %H:%M BJT')}\n"
    )
    return article_json, md, sources_md
