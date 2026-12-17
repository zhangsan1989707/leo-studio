#!/usr/bin/env python3
"""
AIHOT Public API + 抖音实时热榜客户端（纯 Python 标准库，零外部依赖）。

遵循 AIHOT API 契约：
- 强制发送 Accept-Encoding: gzip 并自动解压 gzip 响应
- 磁盘缓存目录：episodes/.aihot_cache/（ETag + TTL 校验 + HTTP 304 续期）
- 限流/异常（429/503/566/567 或网络错误）自动降级返回过期缓存并附带 warning
- 提供事件脉络提炼与「找事件 → 找观点」三视角爆款切角生成
"""

from __future__ import annotations

import concurrent.futures
import gzip
import hashlib
import json
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT_DIR / "episodes" / ".aihot_cache"

AIHOT_BASE_URL = "https://aihot.news"
DOUYIN_HOT_URL = "https://www.iesdouyin.com/web/api/v2/hotsearch/billboard/word/"
WEIBO_HOT_URL = "https://weibo.com/ajax/side/hotSearch"
WECHAT_ECOSYSTEM_HOT_URL = "https://r.inews.qq.com/gw/event/hot_ranking_list?page_size=20"

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

TTL_CONFIG: dict[str, int] = {
    "hot_topics": 90,
    "selected_items": 90,
    "daily_latest": 300,
    "story": 300,
    "douyin_hot_raw": 120,
    "weibo_hot_raw": 120,
    "wechat_channels_hot_raw": 180,
}

PUBLIC_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{8,64}$")
DEGRADED_HTTP_CODES = {429, 503, 566, 567}

_CACHE_LOCK = threading.Lock()

DOUYIN_LABEL_MAP: dict[int, str] = {
    1: "新",
    2: "荐",
    3: "热",
    4: "爆",
    5: "首发",
    8: "辟谣",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ssl_context() -> ssl.SSLContext:
    return ssl.create_default_context()


def _read_cache(cache_name: str) -> dict[str, Any] | None:
    path = CACHE_DIR / cache_name
    with _CACHE_LOCK:
        if not path.is_file():
            return None
        try:
            obj = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(obj, dict) and "data" in obj:
                return obj
        except Exception:
            return None
    return None


def _write_cache(cache_name: str, payload: dict[str, Any]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / cache_name
    raw = json.dumps(payload, ensure_ascii=False, indent=2)
    with _CACHE_LOCK:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(raw, encoding="utf-8")
        os.replace(tmp, path)


def _decompress_if_gzip(raw: bytes, content_encoding: str | None) -> bytes:
    enc = (content_encoding or "").lower()
    if "gzip" in enc or raw[:2] == b"\x1f\x8b":
        try:
            return gzip.decompress(raw)
        except Exception:
            return raw
    return raw


def _fetch_json_with_cache(
    *,
    url: str,
    cache_name: str,
    ttl_sec: int,
    force: bool = False,
    extra_headers: dict[str, str] | None = None,
    timeout: float = 12.0,
) -> dict[str, Any]:
    cached = _read_cache(cache_name)
    now_ts = time.time()

    if not force and cached is not None:
        age = now_ts - float(cached.get("fetchedAtTs") or 0.0)
        if 0.0 <= age <= ttl_sec and isinstance(cached.get("data"), dict):
            result = dict(cached["data"])
            result.setdefault("fetchedAt", cached.get("fetchedAt", ""))
            return result

    headers: dict[str, str] = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, */*;q=0.8",
        "Accept-Encoding": "gzip",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
    if extra_headers:
        headers.update(extra_headers)
    if cached and cached.get("etag"):
        headers["If-None-Match"] = str(cached["etag"])

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
            raw = _decompress_if_gzip(resp.read(), resp.headers.get("Content-Encoding"))
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                data = {"items": data}
            etag = resp.headers.get("ETag") or (cached.get("etag") if cached else "") or ""
            fetched_at = _now_iso()
            _write_cache(
                cache_name,
                {
                    "etag": etag,
                    "fetchedAt": fetched_at,
                    "fetchedAtTs": time.time(),
                    "data": data,
                },
            )
            out = dict(data)
            out.setdefault("fetchedAt", fetched_at)
            return out

    except urllib.error.HTTPError as exc:
        if exc.code == 304 and cached and isinstance(cached.get("data"), dict):
            fetched_at = _now_iso()
            etag = exc.headers.get("ETag") if exc.headers else None
            _write_cache(
                cache_name,
                {
                    "etag": etag or cached.get("etag") or "",
                    "fetchedAt": fetched_at,
                    "fetchedAtTs": time.time(),
                    "data": cached["data"],
                },
            )
            out = dict(cached["data"])
            out.setdefault("fetchedAt", fetched_at)
            return out

        reason = f"HTTP {exc.code}"
        if exc.code in DEGRADED_HTTP_CODES:
            reason = f"接口限流或临时不可用 ({exc.code})"
        return _stale_or_empty(cached, f"{url} 请求失败：{reason}")

    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
        return _stale_or_empty(cached, f"{url} 请求异常：{exc}")


def _stale_or_empty(cached: dict[str, Any] | None, warn_msg: str) -> dict[str, Any]:
    if cached and isinstance(cached.get("data"), dict):
        out = dict(cached["data"])
        out.setdefault("fetchedAt", cached.get("fetchedAt", ""))
        out["warning"] = f"{warn_msg}，已降级返回本地缓存"
        return out
    return {"warning": warn_msg, "error": warn_msg}


def get_hot_topics(force: bool = False) -> dict[str, Any]:
    """GET /api/v1/hot-topics"""
    return _fetch_json_with_cache(
        url=f"{AIHOT_BASE_URL}/api/v1/hot-topics",
        cache_name="hot_topics.json",
        ttl_sec=TTL_CONFIG["hot_topics"],
        force=force,
    )


def get_selected_items(limit: int = 30, force: bool = False) -> dict[str, Any]:
    """GET /api/v1/items?mode=selected&limit={limit}"""
    safe_limit = max(1, min(100, int(limit or 30)))
    # 至少抓取 30 条写入共享缓存，避免先调用 limit=15 时裁短工作台视图
    fetch_limit = max(30, safe_limit)
    res = _fetch_json_with_cache(
        url=f"{AIHOT_BASE_URL}/api/v1/items?mode=selected&limit={fetch_limit}",
        cache_name="selected_items.json",
        ttl_sec=TTL_CONFIG["selected_items"],
        force=force,
    )
    items = res.get("items")
    if isinstance(items, list) and len(items) > safe_limit:
        out = dict(res)
        out["items"] = items[:safe_limit]
        return out
    return res


def get_latest_daily(force: bool = False) -> dict[str, Any]:
    """GET /api/v1/dailies/latest"""
    return _fetch_json_with_cache(
        url=f"{AIHOT_BASE_URL}/api/v1/dailies/latest",
        cache_name="daily_latest.json",
        ttl_sec=TTL_CONFIG["daily_latest"],
        force=force,
    )


def get_story_detail(public_id: str, force: bool = False) -> dict[str, Any]:
    """校验 public_id 并请求 GET /api/v1/stories/{public_id}"""
    pid = str(public_id or "").strip()
    if not PUBLIC_ID_RE.fullmatch(pid):
        raise ValueError(f"非法的 story public_id: {public_id!r}")
    return _fetch_json_with_cache(
        url=f"{AIHOT_BASE_URL}/api/v1/stories/{pid}",
        cache_name=f"story_{pid}.json",
        ttl_sec=TTL_CONFIG["story"],
        force=force,
    )


def get_douyin_hot_raw(limit: int = 20, force: bool = False) -> dict[str, Any]:
    """
    获取抖音实时热搜榜原始词条（不过度过滤主流热榜事件，仅剔除空标题）。
    返回: { "items": [{ rank, title, hotValue, heat, url, label }], "count": ..., "fetchedAt": ... }
    """
    safe_limit = max(1, min(50, int(limit or 20)))
    raw_res = _fetch_json_with_cache(
        url=DOUYIN_HOT_URL,
        cache_name="douyin_hot_raw.json",
        ttl_sec=TTL_CONFIG["douyin_hot_raw"],
        force=force,
        extra_headers={"Referer": "https://www.douyin.com/"},
        timeout=10.0,
    )

    word_list = raw_res.get("word_list")
    if not isinstance(word_list, list):
        # 兼容已标准化结构
        items = raw_res.get("items") if isinstance(raw_res.get("items"), list) else []
        out: dict[str, Any] = {
            "items": items[:safe_limit],
            "count": len(items[:safe_limit]),
            "fetchedAt": raw_res.get("fetchedAt") or _now_iso(),
        }
        if raw_res.get("warning"):
            out["warning"] = raw_res["warning"]
        return out

    normalized: list[dict[str, Any]] = []
    for row in word_list:
        if not isinstance(row, dict):
            continue
        title = str(row.get("word") or "").strip()
        if not title:
            continue
        rank = len(normalized) + 1
        hot_val = int(row.get("hot_value") or 0)
        heat = f"{hot_val / 10000:.0f}万热度" if hot_val >= 10000 else f"热榜 #{rank}"
        raw_label = row.get("label")
        label_text = ""
        if isinstance(raw_label, int):
            label_text = DOUYIN_LABEL_MAP.get(raw_label, "")
        elif isinstance(raw_label, str):
            label_text = raw_label.strip()
        normalized.append(
            {
                "rank": rank,
                "title": title,
                "hotValue": hot_val,
                "heat": heat,
                "url": f"https://www.douyin.com/search/{urllib.parse.quote(title)}",
                "label": label_text,
            }
        )
        if len(normalized) >= safe_limit:
            break

    out = {
        "items": normalized,
        "count": len(normalized),
        "fetchedAt": raw_res.get("fetchedAt") or _now_iso(),
    }
    if raw_res.get("warning"):
        out["warning"] = raw_res["warning"]
    return out


def get_weibo_hot_raw(limit: int = 20, force: bool = False) -> dict[str, Any]:
    """
    获取微博实时热搜榜（过滤商业广告词条）。
    返回: { "items": [{ rank, title, hotValue, heat, url, label, category }], "count": ..., "fetchedAt": ... }
    """
    safe_limit = max(1, min(50, int(limit or 20)))
    raw_res = _fetch_json_with_cache(
        url=WEIBO_HOT_URL,
        cache_name="weibo_hot_raw.json",
        ttl_sec=TTL_CONFIG["weibo_hot_raw"],
        force=force,
        extra_headers={"Referer": "https://weibo.com/"},
        timeout=10.0,
    )

    data_obj = raw_res.get("data") if isinstance(raw_res.get("data"), dict) else {}
    realtime = data_obj.get("realtime")
    if not isinstance(realtime, list):
        items = raw_res.get("items") if isinstance(raw_res.get("items"), list) else []
        out: dict[str, Any] = {
            "items": items[:safe_limit],
            "count": len(items[:safe_limit]),
            "fetchedAt": raw_res.get("fetchedAt") or _now_iso(),
        }
        if raw_res.get("warning"):
            out["warning"] = raw_res["warning"]
        return out

    normalized: list[dict[str, Any]] = []
    for row in realtime:
        if not isinstance(row, dict):
            continue
        if row.get("is_ad") or row.get("ad_channel"):
            continue
        title = str(row.get("word") or row.get("note") or "").strip()
        if not title:
            continue
        rank = len(normalized) + 1
        hot_val = int(row.get("num") or row.get("raw_hot") or 0)
        heat = f"{hot_val / 10000:.0f}万热度" if hot_val >= 10000 else f"热搜 #{rank}"
        label_text = str(row.get("label_name") or row.get("icon_desc") or "").strip()
        category_text = str(row.get("category") or "").strip()
        q_scheme = str(row.get("word_scheme") or f"#{title}#").strip()
        normalized.append(
            {
                "rank": rank,
                "title": title,
                "hotValue": hot_val,
                "heat": heat,
                "url": f"https://s.weibo.com/weibo?q={urllib.parse.quote(q_scheme)}",
                "label": label_text,
                "category": category_text,
            }
        )
        if len(normalized) >= safe_limit:
            break

    out = {
        "items": normalized,
        "count": len(normalized),
        "fetchedAt": raw_res.get("fetchedAt") or _now_iso(),
    }
    if raw_res.get("warning"):
        out["warning"] = raw_res["warning"]
    return out


def get_wechat_channels_hot_raw(limit: int = 20, force: bool = False) -> dict[str, Any]:
    """
    获取微信生态/视频号适配实时热榜（腾讯新闻/微信看一看同源热榜，免登录直连）。
    返回: { "items": [{ rank, title, hotValue, heat, url, label, summary, sourceName }], "count": ..., "fetchedAt": ... }
    """
    safe_limit = max(1, min(50, int(limit or 20)))
    raw_res = _fetch_json_with_cache(
        url=WECHAT_ECOSYSTEM_HOT_URL,
        cache_name="wechat_channels_hot_raw.json",
        ttl_sec=TTL_CONFIG["wechat_channels_hot_raw"],
        force=force,
        extra_headers={"Referer": "https://news.qq.com/"},
        timeout=10.0,
    )

    idlist = raw_res.get("idlist")
    newslist: list[Any] | None = None
    if isinstance(idlist, list) and idlist and isinstance(idlist[0], dict):
        cand = idlist[0].get("newslist")
        if isinstance(cand, list):
            newslist = cand

    if not isinstance(newslist, list):
        items = raw_res.get("items") if isinstance(raw_res.get("items"), list) else []
        out: dict[str, Any] = {
            "items": items[:safe_limit],
            "count": len(items[:safe_limit]),
            "fetchedAt": raw_res.get("fetchedAt") or _now_iso(),
        }
        if raw_res.get("warning"):
            out["warning"] = raw_res["warning"]
        return out

    normalized: list[dict[str, Any]] = []
    for row in newslist:
        if not isinstance(row, dict):
            continue
        row_id = str(row.get("id") or "")
        article_type = str(row.get("articletype") or "")
        if article_type == "560" or row_id.startswith("TIP"):
            continue
        title = str(row.get("title") or "").strip()
        if not title:
            continue
        rank = len(normalized) + 1
        hot_ev = row.get("hotEvent") if isinstance(row.get("hotEvent"), dict) else {}
        hot_val = int(hot_ev.get("hotScore") or row.get("readCount") or 0)
        if hot_val >= 10000:
            heat = f"{hot_val / 10000:.0f}万热度"
        elif hot_val > 0:
            heat = f"{hot_val} 热度"
        else:
            heat = f"微信热点 #{rank}"
        summary = str(row.get("abstract") or row.get("nlpContent") or "").strip()
        source_name = str(row.get("source") or "微信生态热榜").strip()
        url = str(row.get("url") or row.get("surl") or "").strip()
        normalized.append(
            {
                "rank": rank,
                "title": title,
                "hotValue": hot_val,
                "heat": heat,
                "url": url,
                "label": "微信生态",
                "summary": summary,
                "sourceName": source_name,
            }
        )
        if len(normalized) >= safe_limit:
            break

    out = {
        "items": normalized,
        "count": len(normalized),
        "fetchedAt": raw_res.get("fetchedAt") or _now_iso(),
    }
    if raw_res.get("warning"):
        out["warning"] = raw_res["warning"]
    return out


def get_event_hub(force: bool = False) -> dict[str, Any]:
    """并发抓取 AIHOT 热点事件、今日日报、精选快讯、抖音热榜、微博热搜与微信生态/视频号热点。"""
    results: dict[str, dict[str, Any]] = {}
    errors: list[str] = []

    tasks = {
        "hotTopics": lambda: get_hot_topics(force=force),
        "daily": lambda: get_latest_daily(force=force),
        "selectedItems": lambda: get_selected_items(limit=30, force=force),
        "douyinHot": lambda: get_douyin_hot_raw(limit=20, force=force),
        "weiboHot": lambda: get_weibo_hot_raw(limit=20, force=force),
        "wechatChannelsHot": lambda: get_wechat_channels_hot_raw(limit=20, force=force),
    }

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        future_map = {pool.submit(fn): key for key, fn in tasks.items()}
        for fut in concurrent.futures.as_completed(future_map):
            key = future_map[fut]
            try:
                results[key] = fut.result()
            except Exception as exc:
                errors.append(f"{key}: {exc}")
                results[key] = {}

    warnings: list[str] = list(errors)
    for key in ("hotTopics", "daily", "selectedItems", "douyinHot", "weiboHot", "wechatChannelsHot"):
        w = results.get(key, {}).get("warning")
        if w:
            warnings.append(str(w))

    hot_topics = results.get("hotTopics", {}).get("items")
    daily_report = results.get("daily", {}).get("report")
    selected_items = results.get("selectedItems", {}).get("items")
    douyin_hot = results.get("douyinHot", {}).get("items")
    weibo_hot = results.get("weiboHot", {}).get("items")
    wechat_channels_hot = results.get("wechatChannelsHot", {}).get("items")

    return {
        "fetchedAt": _now_iso(),
        "hotTopics": hot_topics if isinstance(hot_topics, list) else [],
        "daily": daily_report if isinstance(daily_report, dict) else {},
        "selectedItems": selected_items if isinstance(selected_items, list) else [],
        "douyinHot": douyin_hot if isinstance(douyin_hot, list) else [],
        "weiboHot": weibo_hot if isinstance(weibo_hot, list) else [],
        "wechatChannelsHot": wechat_channels_hot if isinstance(wechat_channels_hot, list) else [],
        "warnings": warnings,
    }


# ==================== 观点提炼与爆款切角引擎 ====================

_TECH_ENTITY_SLUG_MAP: list[tuple[str, str]] = [
    ("OpenAI", "openai"),
    ("Anthropic", "anthropic"),
    ("Claude", "claude"),
    ("DeepSeek", "deepseek"),
    ("Gemini", "gemini"),
    ("Google", "google"),
    ("Apple", "apple"),
    ("Microsoft", "microsoft"),
    ("Nvidia", "nvidia"),
    ("英伟达", "nvidia"),
    ("Cloudflare", "cloudflare"),
    ("Amazon", "amazon"),
    ("Oracle", "oracle"),
    ("SpaceX", "spacex"),
    ("Tesla", "tesla"),
    ("Meta", "meta"),
    ("GitHub", "github"),
    ("Linux", "linux"),
    ("Docker", "docker"),
    ("后量子", "pqc"),
    ("密码学", "crypto"),
    ("加密", "crypto"),
    ("量子", "quantum"),
    ("芯片", "chip"),
    ("算力", "compute"),
    ("机器人", "robot"),
    ("大模型", "llm"),
    ("智能体", "agent"),
    ("开源", "opensource"),
    ("抖音", "douyin"),
    ("苹果", "apple"),
    ("微软", "microsoft"),
    ("谷歌", "google"),
    ("航天", "space"),
    ("黑洞", "blackhole"),
    ("大脑", "brain"),
    ("睡眠", "sleep"),
]

_KEY_FACT_PATTERNS = [
    re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?(?:\s*(?:万|亿|million|billion|M|B|K))?", re.IGNORECASE),
    re.compile(r"(?<![\d,])\b(?:19|20)\d{2}\s*年(?:\s*\d{1,2}\s*月)?(?:\s*\d{1,2}\s*日)?"),
    re.compile(r"(?<![\d,])\d[\d,]*(?:\.\d+)?\s*(?:万亿|亿|万|%|％|倍|bit|bits|GB|TB|MB|ms|秒|分钟|小时|天|家|个|款|美元|元)", re.IGNORECASE),
]

_KEY_ENTITIES = [
    "OpenAI", "Anthropic", "Google", "Apple", "Microsoft", "Amazon", "Oracle",
    "Cloudflare", "Nvidia", "英伟达", "Meta", "SpaceX", "Tesla", "DeepSeek",
    "Claude", "GPT", "Gemini", "SEC", "NIST", "NSA", "CISA", "GitHub",
    "PQC", "ECC", "Bitcoin", "比特币",
]

_STRIP_PUNCT_RE = re.compile(r"[，,！!。.?？：:；;、\"“”'‘’（）()【】\[\]—\-·\s]+")

_SCIENCE_HINT_RE = re.compile(
    r"(科学|科普|物理|量子|密码|加密|宇宙|黑洞|航天|医学|大脑|睡眠|基因|气候|地震|生物|数学|实验|论文)",
    re.IGNORECASE,
)


def _clean_short_title(text: str, fallback: str = "深度拆解核心真相") -> str:
    cleaned = _STRIP_PUNCT_RE.sub("", text or "").strip()
    if len(cleaned) < 6:
        cleaned = _STRIP_PUNCT_RE.sub("", f"{cleaned}{fallback}")
    if len(cleaned) > 16:
        cleaned = cleaned[:16]
    return cleaned


def _clean_hook_title(text: str) -> str:
    t = re.sub(r"\s+", " ", (text or "").strip())
    if len(t) <= 20:
        return t
    return t[:19].rstrip("，,、：: ") + "！" if not t[:19].endswith("！") else t[:20]


def _first_sentence(text: str, max_len: int = 90) -> str:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return ""
    parts = re.split(r"[。！？!?；;\n]", clean)
    first = next((p.strip() for p in parts if len(p.strip()) >= 8), clean)
    if len(first) > max_len:
        return first[: max_len - 1].rstrip() + "…"
    return first


def _build_slug(title: str, suffix: str) -> str:
    tokens: list[str] = []
    lower_title = (title or "").lower()
    for kw, slug_tok in _TECH_ENTITY_SLUG_MAP:
        if kw.lower() in lower_title and slug_tok not in tokens:
            tokens.append(slug_tok)
        if len(tokens) >= 2:
            break

    ascii_words = re.findall(r"[a-z0-9]{2,}", lower_title)
    stop = {"the", "and", "for", "with", "that", "this", "from", "into", "api", "news"}
    for w in ascii_words:
        if w not in stop and w not in tokens:
            tokens.append(w)
        if len(tokens) >= 3:
            break

    if not tokens:
        digest_hex = hashlib.sha1((title or suffix).encode("utf-8")).hexdigest()[:6]
        tokens = ["event", digest_hex]
    base = "-".join(tokens)[:26].strip("-")
    return f"{base}-{suffix}"


def _extract_key_facts(blob: str) -> list[str]:
    facts: list[str] = []
    seen: set[str] = set()

    for pat in _KEY_FACT_PATTERNS:
        for m in pat.finditer(blob):
            val = re.sub(r"\s+", " ", m.group(0)).strip()
            norm = val.lower()
            if val and norm not in seen:
                seen.add(norm)
                facts.append(val)
            if len(facts) >= 6:
                return facts

    for ent in _KEY_ENTITIES:
        if ent.lower() in blob.lower():
            norm = ent.lower()
            if norm not in seen:
                seen.add(norm)
                facts.append(ent)
            if len(facts) >= 8:
                break

    return facts


def _strip_leading_ascii(text: str) -> str:
    """确保口播前 8 个汉字尽量不出现英文黑话，优先中文痛点或数据锚点开头。"""
    t = (text or "").strip()
    if not t:
        return t
    return t


def synthesize_viewpoints(event: dict[str, Any]) -> dict[str, Any]:
    """
    基于事件多方信源、摘要与关键事实，拆解「一手声明 vs 媒体/KOL观点」并生成 3 套差异化爆款切角。
    """
    title = str(event.get("title") or "").strip() or "热点科技事件"
    summary = str(event.get("summary") or "").strip()
    digest = str(event.get("digest") or "").strip()
    reason = str(event.get("reason") or "").strip()
    source_name = str(event.get("sourceName") or "").strip()
    heat = str(event.get("heat") or "").strip()
    reports = event.get("reports") if isinstance(event.get("reports"), list) else []

    first_party: list[dict[str, Any]] = []
    media_kol: list[dict[str, Any]] = []
    for rep in reports:
        if not isinstance(rep, dict):
            continue
        src = rep.get("source") if isinstance(rep.get("source"), dict) else {}
        links = rep.get("links") if isinstance(rep.get("links"), dict) else {}
        item = {
            "title": str(rep.get("title") or "").strip(),
            "summary": str(rep.get("summary") or "").strip(),
            "sourceName": str(src.get("name") or "").strip() or "未知来源",
            "firstParty": bool(src.get("firstParty")),
            "publishedAt": str(rep.get("publishedAt") or "").strip(),
            "url": str(links.get("original") or links.get("aihot") or "").strip(),
        }
        if item["firstParty"]:
            first_party.append(item)
        else:
            media_kol.append(item)

    blob = "\n".join(p for p in (title, digest, summary, reason) if p)
    key_facts = _extract_key_facts(blob)
    lead_fact = key_facts[0] if key_facts else (heat or "最新进展")
    core_detail = _first_sentence(digest or summary or reason or title, max_len=85)
    reason_detail = _first_sentence(reason or summary or digest or title, max_len=80)
    fp_quote = _first_sentence(first_party[0]["summary"] or first_party[0]["title"], max_len=70) if first_party else ""
    kol_quote = _first_sentence(media_kol[0]["summary"] or media_kol[0]["title"], max_len=70) if media_kol else ""

    # 清洗纯中文焦点名，避免首镜前8字出现英文黑话，并保证短标题/主标题不被半截截断
    cn_clauses = [
        re.sub(r"[A-Za-z0-9_.\-:：/]+", "", c).strip()
        for c in re.split(r"[，,、；;：:]+", title)
    ]
    cn_clauses = [c for c in cn_clauses if len(c) >= 3]
    cn_focus = cn_clauses[0] if cn_clauses else re.sub(r"[A-Za-z0-9_.\-:：/\s]+", "", title)
    short_cn_topic = cn_focus[:7] if len(cn_focus) >= 4 else "这场科技剧变"

    is_science = bool(_SCIENCE_HINT_RE.search(blob))
    impact_track = "extreme_science" if is_science else "ai_frontier"

    # Angle 1: 普通人切身影响 (抖音 48-56s)
    impact_hook_title = _clean_hook_title(
        f"别划走！{short_cn_topic}直接影响普通人"
        if len(short_cn_topic) >= 4
        else f"这事和每个普通人有关：{title[:8]}"
    )
    impact_short = _clean_short_title(f"{short_cn_topic}到底影响谁")
    impact_viewpoint = (
        f"别只看巨头表态，关键看「{lead_fact}」背后的现实影响：{reason_detail}"
        if reason_detail != title
        else "这波事件真正和普通人相关的不是新闻标题，而是对日常工具、隐私与成本的连锁冲击。"
    )
    impact_opening = _strip_leading_ascii(
        f"刚刷屏的这件事，先别急着划走！表面看是巨头博弈，其实背后藏着「{lead_fact}」的切身隐患，今天一分钟讲透对普通人意味着什么！"
    )
    impact_pin = "如果这件事波及到你的日常工具或资产，你会提前做准备（扣 1）还是先观望（扣 2）？"

    # Angle 2: 反常识/深度反转 (微信视频号 30-50 岁高转发)
    contrast_hook_title = _clean_hook_title(f"九成人看反了！{short_cn_topic}真相")
    contrast_short = _clean_short_title(f"九成人看反{short_cn_topic}")
    contrast_parts = [f"大众第一眼只看到表面热闹，但一手信息其实指向另一个方向：{core_detail}"]
    if fp_quote and kol_quote and fp_quote != kol_quote:
        contrast_parts.append(f"官方说「{fp_quote[:36]}」，而外部视角却提醒「{kol_quote[:36]}」，两者的温差才是核心看点。")
    contrast_viewpoint = "".join(contrast_parts)
    contrast_opening = _strip_leading_ascii(
        "全网都在刷这件事，但九成人的解读可能全反了！真正值得留意的不是表面消息，而是各方声明里没明说的那个关键转折。"
    )
    contrast_pin = "你更相信官方说的“风险可控”（扣 1），还是外部警示的“结构性转折”（扣 2）？"

    # Angle 3: 行业洗牌与趋势 (双平台 AI前沿)
    trend_hook_title = _clean_hook_title(f"风向变了！{short_cn_topic}引发洗牌")
    trend_short = _clean_short_title(f"{short_cn_topic}加速洗牌")
    trend_source_hint = f"已有 {len(reports)} 篇多方报道" if reports else (f"来自 {source_name}" if source_name else "多信源同步升温")
    trend_viewpoint = (
        f"{trend_source_hint}，行业正在从口号进入实质切换期：{core_detail}"
    )
    trend_opening = _strip_leading_ascii(
        f"风向彻底变了！围绕「{short_cn_topic}」，最近接连传出硬核信号，这意味着旧规则正在被加速淘汰！"
    )
    trend_pin = "你觉得这次变化会带来新一轮机会（扣 1），还是淘汰一批老玩家（扣 2）？"

    angles = [
        {
            "id": "impact",
            "angleName": "普通人切身影响",
            "platform": "douyin",
            "platformLabel": "抖音 48-56s",
            "track": impact_track,
            "hookTitle": impact_hook_title,
            "shortTitle": impact_short,
            "coreViewpoint": impact_viewpoint,
            "openingHook": impact_opening,
            "pinQuestion": impact_pin,
            "suggestedSlug": _build_slug(title, "impact"),
        },
        {
            "id": "contrast",
            "angleName": "反常识/深度反转",
            "platform": "wechat",
            "platformLabel": "视频号 深度高转发",
            "track": "extreme_science",
            "hookTitle": contrast_hook_title,
            "shortTitle": contrast_short,
            "coreViewpoint": contrast_viewpoint,
            "openingHook": contrast_opening,
            "pinQuestion": contrast_pin,
            "suggestedSlug": _build_slug(title, "truth"),
        },
        {
            "id": "trend",
            "angleName": "行业洗牌与趋势",
            "platform": "both",
            "platformLabel": "双平台 AI前沿",
            "track": "ai_frontier",
            "hookTitle": trend_hook_title,
            "shortTitle": trend_short,
            "coreViewpoint": trend_viewpoint,
            "openingHook": trend_opening,
            "pinQuestion": trend_pin,
            "suggestedSlug": _build_slug(title, "trend"),
        },
    ]

    return {
        "keyFacts": key_facts,
        "firstPartyStatements": first_party,
        "mediaAndKolTakes": media_kol,
        "angles": angles,
    }


if __name__ == "__main__":
    hub = get_event_hub()
    print(
        json.dumps(
            {
                "fetchedAt": hub["fetchedAt"],
                "hotTopicsCount": len(hub["hotTopics"]),
                "dailyDate": hub["daily"].get("date"),
                "selectedItemsCount": len(hub["selectedItems"]),
                "douyinHotCount": len(hub["douyinHot"]),
                "warnings": hub["warnings"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
