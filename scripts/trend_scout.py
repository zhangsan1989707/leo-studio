#!/usr/bin/env python3
"""
热点雷达（trend_scout.py）— 互联网实时热点 + 国内外热门平台科普选题抓取器。

两级优先级架构（与 AGENTS.md §8 与 .agents/skills/topic-scout/SKILL.md 对齐）：
  1. 第一优先级（realtime）：互联网实时热点
     - 国内：36氪、IT之家、百度实时热搜（科普过滤）、知乎热榜（科普过滤）、抖音热点榜（科普过滤）
     - 海外：Hacker News Top、Nature News、ScienceDaily、NASA Breaking News、TechCrunch AI
  2. 第二优先级（platform）：国内外热门平台高偏好题材
     - 国内：B站知识区热榜、B站科技区热榜、少数派
     - 海外：YouTube 头部科普频道官方 RSS（Veritasium / Kurzgesagt / Two Minute Papers /
       Fireship / Real Engineering / 3Blue1Brown / Vsauce / Cleo Abram）、
       Reddit（r/science / r/todayilearned / r/explainlikeimfive / r/LocalLLaMA）

零外部依赖（纯 Python 标准库），多线程并发抓取、单源超时容错，结果缓存至
episodes/.trends_cache.json，供 CLI、Agent 对话与 Workbench 选题雷达共同消费。
"""

from __future__ import annotations

import argparse
import concurrent.futures
import email.utils
import hashlib
import html
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
EPISODES_DIR = ROOT_DIR / "episodes"
CACHE_PATH = EPISODES_DIR / ".trends_cache.json"

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# 赛道关键词分类表
AI_TOOLS_KEYWORDS = [
    "github", "open source", "open-source", "开源", "自托管", "self-hosted", "free alternative",
    "免费替代", "开源替代", "神器", "local", "本地运行", "desktop app", "cli", "studio",
    "ocr", "watermark", "去水印", "语音克隆", "tts", "video editor", "剪辑", "pdf", "notion",
    "photoshop", "capcut", "workflow", "自动化", "效率工具", "downloader", "remote desktop",
]

AI_KEYWORDS = [
    "ai", "人工智能", "大模型", "llm", "gpt", "claude", "gemini", "openai", "anthropic",
    "deepseek", "qwen", "千问", "通义", "豆包", "kimi", "算力", "芯片", "gpu", "英伟达",
    "nvidia", "华为", "昇腾", "机器人", "具身", "agent", "智能体", "自动驾驶", "脑机",
    "量子", "算法", "神经网络", "开源模型", "sora", "veo", "token", "芯片", "半导体",
    "coding", "programming", "software", "computer", "neural", "robot", "robotics",
    "machine learning", "transformer", "cuda", "asic", "tpu", "apple", "google", "meta",
    "microsoft", "tesla", "spacex", "starlink",
]

SCIENCE_KEYWORDS = [
    "科学", "科普", "物理", "化学", "生物", "宇宙", "黑洞", "航天", "火箭", "太空", "月球",
    "火星", "太阳", "地球", "地震", "海洋", "深海", "基因", "dna", "细胞", "大脑", "人体",
    "免疫", "病毒", "医学", "睡眠", "心理", "错觉", "时间", "光速", "核聚变", "电池", "能源",
    "材料", "超导", "气象", "台风", "极光", "化石", "恐龙", "进化", "动物", "植物", "数学",
    "为什么", "原理", "真相", "实验", "发现", "研究", "论文", "科学家", "诺贝尔", "nasa",
    "science", "physics", "biology", "space", "universe", "black hole", "brain", "human",
    "quantum", "fusion", "energy", "earth", "ocean", "climate", "mars", "moon", "math",
    "experiment", "study", "research", "discovery", "evolution", "virus", "cancer", "sleep",
    "engineering", "how ", "why ",
]

HISTORY_KEYWORDS = [
    "历史", "古代", "古人", "朝代", "皇帝", "秦始皇", "汉朝", "唐朝", "宋朝", "明朝", "清朝",
    "三国", "战国", "考古", "文物", "博物馆", "文明", "帝国", "战役", "战争", "二战", "冷战",
    "发明史", "科学史", "王阳明", "诸葛亮", "项羽", "刘邦", "丝绸之路", "长城", "金字塔",
    "history", "ancient", "archaeology", "empire", "civilization", "century", "roman", "egypt",
]

# 通用热搜过滤：排除明显娱乐八卦/体育比分
NOISE_KEYWORDS = [
    "明星", "恋情", "离婚", "出轨", "综艺", "剧透", "票房", "热播", "演唱会", "粉丝",
    "穿搭", "美妆", "网红", "八卦", "绯闻", "官宣", "结婚", "生子", "女团", "男团",
    "国足", "中超", "nba季后赛", "英超", "西甲", "抽奖", "双色球", "大乐透",
]

# YouTube 头部科普频道（官方 RSS，无需 API Key）
YOUTUBE_CHANNELS: list[tuple[str, str, str]] = [
    ("yt_veritasium", "YouTube · Veritasium", "UCHnyfMqiRRG1u-2MsSQLbXA"),
    ("yt_kurzgesagt", "YouTube · Kurzgesagt", "UCsXVk37bltHxD1rDPwtNM8Q"),
    ("yt_twominutepapers", "YouTube · Two Minute Papers", "UCbfYPyITQ-7l4upoX8nvctg"),
    ("yt_fireship", "YouTube · Fireship", "UCsBjURrPoezykLs9EqgamOA"),
    ("yt_realengineering", "YouTube · Real Engineering", "UCR1IuLEqb6UEA_zQ81kwXfg"),
    ("yt_3b1b", "YouTube · 3Blue1Brown", "UCYO_jab_esuFRV4b17AJtAw"),
    ("yt_vsauce", "YouTube · Vsauce", "UC6nSFpj9HTCZ5t-N3Rm3-HA"),
    # ("yt_cleoabram", "YouTube · Cleo Abram", "UC415bOPUcGSKtmhummZgIIg"),  # 404 已失效
]

# RSS 信源定义: (id, name, tier, region, url, filter_general)
RSS_SOURCES: list[tuple[str, str, str, str, str, bool]] = [
    # ("kr36", "36氪快讯", "realtime", "cn", "https://36kr.com/feed", False),  # 返回 HTML 非 XML
    ("ithome", "IT之家", "realtime", "cn", "https://www.ithome.com/rss/", False),
    ("sspai", "少数派", "platform", "cn", "https://sspai.com/feed", False),
    ("sciencedaily", "ScienceDaily", "realtime", "global", "https://www.sciencedaily.com/rss/top/science.xml", False),
    ("nature_news", "Nature News", "realtime", "global", "https://www.nature.com/nature.rss", False),
    ("nasa", "NASA News", "realtime", "global", "https://www.nasa.gov/rss/dyn/breaking_news.rss", False),
    ("techcrunch_ai", "TechCrunch AI", "realtime", "global", "https://techcrunch.com/category/artificial-intelligence/feed/", False),
]

REDDIT_SUBS: list[tuple[str, str, str]] = [
    # 以下 4 个 Reddit JSON 端点长期返回 403 拦截，已停用避免每次扫描报失败
    # ("reddit_science", "Reddit · r/science", "science"),
    # ("reddit_til", "Reddit · r/todayilearned", "todayilearned"),
    # ("reddit_eli5", "Reddit · r/explainlikeimfive", "explainlikeimfive"),
    # ("reddit_localllama", "Reddit · r/LocalLLaMA", "LocalLLaMA"),
]


def _ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    return ctx


def _http_get(url: str, timeout: float = 8.0, headers: dict[str, str] | None = None) -> bytes:
    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, application/xml, text/xml, */*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
        return resp.read()


def _clean_text(raw: str | None, max_len: int = 180) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        text = text[: max_len - 1].rstrip() + "…"
    return text


def _parse_pubdate(raw: str | None) -> str:
    if not raw:
        return ""
    raw = raw.strip()
    # ISO 8601 (含日期或完整时间戳，如 dc:date 2026-12-06 / 2026-12-06T00:00:00Z)
    if re.match(r"^\d{4}-\d{2}-\d{2}(?:[T ]|$)", raw):
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).isoformat()
        except Exception:
            pass
    # RFC 2822
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except Exception:
        return ""


def _hours_ago(iso_str: str) -> float | None:
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        diff = (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0
        return max(0.0, diff)
    except Exception:
        return None


def _match_keywords(text: str, keywords: list[str]) -> list[str]:
    low = text.lower()
    hits: list[str] = []
    for kw in keywords:
        if kw in low:
            hits.append(kw)
    return hits


def _classify_item(title: str, summary: str, source_id: str) -> tuple[str, int, list[str]]:
    """返回 (track, relevance_score, matched_keywords)"""
    blob = f"{title} {summary}"
    tool_hits = _match_keywords(blob, AI_TOOLS_KEYWORDS)
    ai_hits = _match_keywords(blob, AI_KEYWORDS)
    sci_hits = _match_keywords(blob, SCIENCE_KEYWORDS)
    his_hits = _match_keywords(blob, HISTORY_KEYWORDS)
    noise_hits = _match_keywords(blob, NOISE_KEYWORDS)

    # 基于来源自带赛道先验
    if source_id == "github_rising":
        return "ai_tools", max(20, len(tool_hits) * 10 + 18), list(dict.fromkeys(tool_hits + ai_hits))[:5]
    if source_id in ("techcrunch_ai", "reddit_localllama", "yt_twominutepapers", "yt_fireship"):
        ai_hits.append(source_id)
    elif source_id in ("sciencedaily", "nature_news", "nasa", "reddit_science", "yt_veritasium", "yt_kurzgesagt", "yt_vsauce", "yt_realengineering", "yt_3b1b", "yt_cleoabram"):
        sci_hits.append(source_id)

    scores = {
        "ai_tools": len(tool_hits) * 13,
        "ai_frontier": len(ai_hits) * 12,
        "extreme_science": len(sci_hits) * 11,
        "history_deep": len(his_hits) * 12,
    }
    best_track = max(scores, key=lambda k: scores[k])
    relevance = max(scores.values()) - len(noise_hits) * 20
    if scores[best_track] == 0:
        best_track = "extreme_science"
    matched = list(dict.fromkeys([k for k in (tool_hits + ai_hits + sci_hits + his_hits) if not k.startswith(("yt_", "reddit_", "techcrunch", "science", "nature", "nasa", "github_"))]))[:5]
    return best_track, relevance, matched


def _suggest_slug(title: str, item_id: str) -> str:
    ascii_words = re.findall(r"[a-zA-Z0-9]+", title.lower())
    stop = {"the", "a", "an", "of", "to", "in", "for", "on", "and", "or", "is", "are", "with", "that", "this", "from", "by", "at", "as", "it", "be", "your", "you"}
    clean = [w for w in ascii_words if w not in stop and len(w) >= 2][:4]
    if len(clean) >= 2:
        return "-".join(clean)[:36]
    return f"trend-{item_id[:8]}"


# 跨语言/同题材去重概念簇：(簇名, 必须同时命中的关键词组列表)
# 只要候选题与已发/已有剧集同时命中同一簇的所有关键词组，即判定为同类题材已覆盖
TOPIC_DEDUP_CLUSTERS: list[tuple[str, list[tuple[str, ...]]]] = [
    (
        "tv_adblock_launcher",
        [
            ("cleanyourtv", "tvos", "android tv", "google tv", "智能电视", "国产电视", "小米电视", "电视盒子", "电视"),
            ("cleanyourtv", "开机广告", "去广告", "无广告", "广告", "debloat", "launcher", "桌面", "推荐流", "推荐瀑布流"),
        ],
    ),
]


def _hits_dedup_cluster(blob: str) -> set[str]:
    low = blob.lower()
    matched: set[str] = set()
    for name, groups in TOPIC_DEDUP_CLUSTERS:
        if all(any(kw in low for kw in grp) for grp in groups):
            matched.add(name)
    return matched


def _extract_repo_names(text: str) -> set[str]:
    repos: set[str] = set()
    for m in re.finditer(r"github\.com/([a-z0-9_.-]+/[a-z0-9_.-]+)", text.lower()):
        full = m.group(1).rstrip("/")
        repos.add(full)
        repo = full.split("/")[-1]
        if len(repo) >= 5:
            repos.add(repo)
    return repos


def _load_existing_topics() -> list[str]:
    """扫描 episodes/（含 _archived/）、IDEAS.md 及最新多平台发布快照，用于去重提示"""
    existing: list[str] = []
    if EPISODES_DIR.is_dir():
        for sp in EPISODES_DIR.rglob("script.json"):
            try:
                data = json.loads(sp.read_text(encoding="utf-8"))
                sources_str = " ".join(str(s) for s in (data.get("sources") or []))
                existing.append(
                    f"{sp.parent.name} {data.get('title', '')} {data.get('topic', '')} {sources_str}".lower()
                )
            except Exception:
                existing.append(sp.parent.name.lower())
    ideas_md = EPISODES_DIR / "IDEAS.md"
    if ideas_md.is_file():
        for line in ideas_md.read_text(encoding="utf-8").splitlines():
            if line.startswith("| S") or line.startswith("| C") or line.startswith("### "):
                existing.append(line.lower())

    # 纳入最新多平台已发布作品快照（防止已发过的抖音/视频号/公众号题材再次推荐）
    snap_dir = ROOT_DIR / "out" / "analytics" / "snapshots"
    if snap_dir.is_dir():
        snaps = sorted(snap_dir.glob("*.json"), reverse=True)
        for snap_path in snaps[:1]:
            try:
                snap = json.loads(snap_path.read_text(encoding="utf-8"))
                live_cache = snap.get("liveCache") or {}
                for plat_data in live_cache.values():
                    if not isinstance(plat_data, dict):
                        continue
                    for item in plat_data.get("items") or []:
                        if not isinstance(item, dict):
                            continue
                        t = str(item.get("title") or "")
                        d = str(item.get("desc") or "")
                        if t or d:
                            existing.append(f"{t} {d}".lower())
            except Exception:
                pass
    return existing


def _is_already_covered(title: str, existing_blobs: list[str], summary: str = "", url: str = "") -> bool:
    cand_blob = f"{title} {summary} {url}".lower()

    # 1. GitHub 仓库精确匹配
    cand_repos = _extract_repo_names(cand_blob)
    if cand_repos:
        for blob in existing_blobs:
            if any(r in blob for r in cand_repos):
                return True

    # 2. 跨语言/同类题材概念簇匹配（如 CleanYourTV vs 已发「国产电视开机广告/tvOS桌面」）
    cand_clusters = _hits_dedup_cluster(cand_blob)
    if cand_clusters:
        for blob in existing_blobs:
            if cand_clusters & _hits_dedup_cluster(blob):
                return True

    # 3. 字面词重叠匹配
    tokens = set(re.findall(r"[\u4e00-\u9fff]{2,}|[a-z0-9]{4,}", title.lower()))
    if not tokens:
        return False
    for blob in existing_blobs:
        hit = sum(1 for t in tokens if t in blob)
        if hit >= 2 and hit / max(1, len(tokens)) >= 0.45:
            return True
    return False


def _build_eval_scaffold(track: str, title: str, summary: str, tier: str) -> dict[str, Any]:
    """5 维选题评估脚手架（Phase 3：痛点/视觉实证/反常识/转发触发/平台适配）。"""
    blob = f"{title} {summary}".lower()
    if track == "ai_tools":
        suggested_platforms = ["douyin", "wechat_mp"]
    elif track == "extreme_science":
        suggested_platforms = ["wechat_channels", "toutiao"]
    elif track == "ai_frontier":
        suggested_platforms = ["wechat_mp", "wechat_channels", "toutiao"]
    else:
        suggested_platforms = ["wechat_channels"]

    return {
        "audiencePain": any(k in blob for k in ("免费", "平替", "替代", "省", "痛点", "限速", "收费", "会员", "失眠", "焦虑")),
        "visualProof": any(k in blob for k in ("demo", "视频", "实测", "界面", "开源", "github", "实验", "卫星", "芯片")),
        "counterIntuitive": any(k in blob for k in ("为什么", "反转", "真相", "竟然", "居然", "叫停", "警报", "反常识", "why ")),
        "shareTrigger": "breaking_12h" if tier == "realtime" else "curiosity_or_utility",
        "platformFit": suggested_platforms,
    }


def _make_item(
    *,
    tier: str,
    region: str,
    source_id: str,
    source_name: str,
    title: str,
    url: str,
    summary: str = "",
    published_at: str = "",
    heat: str = "",
    heat_bonus: int = 0,
    platform: str | None = None,
) -> dict[str, Any]:
    title_clean = _clean_text(title, max_len=120)
    summary_clean = _clean_text(summary, max_len=180)
    item_id = hashlib.sha1(f"{source_id}:{url or title_clean}".encode("utf-8")).hexdigest()[:10]
    track, relevance, keywords = _classify_item(title_clean, summary_clean, source_id)

    # 综合打分：Tier 1 实时热点天然加权 + 时效加权 + 科普相关度 + 热度
    base = 55 if tier == "realtime" else 42
    hrs = _hours_ago(published_at)
    recency_bonus = 0
    if hrs is not None:
        if hrs <= 12:
            recency_bonus = 20
        elif hrs <= 48:
            recency_bonus = 14
        elif hrs <= 168:
            recency_bonus = 8
        elif hrs <= 360:
            recency_bonus = 3
    else:
        # 实时热榜通常没有单独时间戳，默认当下极热
        recency_bonus = 16 if tier == "realtime" else 6

    weight_delta = _apply_winning_weights(track, f"{title_clean} {summary_clean}", platform=platform)
    score = max(1, min(100, base + recency_bonus + min(22, max(-15, relevance)) + min(15, heat_bonus) + weight_delta))
    suggested_format = "deep" if track == "history_deep" else "short"

    return {
        "id": item_id,
        "tier": tier,
        "region": region,
        "sourceId": source_id,
        "sourceName": source_name,
        "title": title_clean,
        "summary": summary_clean,
        "url": url,
        "publishedAt": published_at,
        "heat": heat,
        "track": track,
        "format": suggested_format,
        "keywords": keywords,
        "relevance": relevance,
        "weightDelta": weight_delta,
        "score": score,
        "suggestedSlug": _suggest_slug(title_clean, item_id),
        "alreadyCovered": False,
        "evalScaffold": _build_eval_scaffold(track, title_clean, summary_clean, tier),
    }


_WINNING_WEIGHTS_CACHE: dict[str, Any] | None = None


def _load_winning_weights() -> dict[str, Any]:
    global _WINNING_WEIGHTS_CACHE
    if _WINNING_WEIGHTS_CACHE is None:
        wp = ROOT_DIR / "config" / "winning_weights.json"
        if wp.is_file():
            try:
                _WINNING_WEIGHTS_CACHE = json.loads(wp.read_text(encoding="utf-8"))
            except Exception:
                _WINNING_WEIGHTS_CACHE = {}
        else:
            _WINNING_WEIGHTS_CACHE = {}
    return _WINNING_WEIGHTS_CACHE


def _apply_winning_weights(track: str, text: str, platform: str | None = None) -> int:
    """加载 config/winning_weights.json（兼容 v2 平台隔离权重），动态微调热点评分。"""
    cfg = _load_winning_weights()
    if not cfg:
        return 0
    low = text.lower()
    delta = int((cfg.get("track_bonus") or {}).get(track, 0))

    platforms_cfg = cfg.get("platforms") if isinstance(cfg.get("platforms"), dict) else {}
    norm_platform = (platform or "").strip().lower()
    if norm_platform and norm_platform != "all" and isinstance(platforms_cfg.get(norm_platform), dict):
        p_cfg = platforms_cfg[norm_platform]
        boost_map = p_cfg.get("boost_keywords") or {}
        penalty_map = p_cfg.get("penalty_keywords") or {}
    else:
        boost_map = cfg.get("boost_keywords") or {}
        penalty_map = cfg.get("penalty_keywords") or {}

    for kw, bonus in boost_map.items():
        if str(kw).lower() in low:
            delta += int(bonus)
    for kw, pen in penalty_map.items():
        if str(kw).lower() in low:
            delta += int(pen)
    return max(-18, min(18, delta))


# ==================== 各信源抓取器 ====================

def _fetch_rss(source_id: str, name: str, tier: str, region: str, url: str, filter_general: bool, limit: int = 8) -> list[dict[str, Any]]:
    raw = _http_get(url, timeout=8.0)
    root = ET.fromstring(raw)
    items: list[dict[str, Any]] = []

    # RSS 2.0
    for node in root.findall(".//item")[: limit * 2]:
        title = (node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        desc = (node.findtext("description") or "").strip()
        pub = _parse_pubdate(node.findtext("pubDate"))
        if not title:
            continue
        it = _make_item(
            tier=tier, region=region, source_id=source_id, source_name=name,
            title=title, url=link, summary=desc, published_at=pub,
        )
        if filter_general and it["relevance"] <= 0:
            continue
        items.append(it)
        if len(items) >= limit:
            break

    # Atom (YouTube / 少数派等)
    if not items:
        ns = {"atom": "http://www.w3.org/2005/Atom", "media": "http://search.yahoo.com/mrss/"}
        entries = root.findall(".//atom:entry", ns) or root.findall(".//{http://www.w3.org/2005/Atom}entry")
        for entry in entries[:limit]:
            title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
            link_el = entry.find("atom:link", ns)
            link = link_el.attrib.get("href", "") if link_el is not None else ""
            pub = _parse_pubdate(
                entry.findtext("atom:published", default="", namespaces=ns)
                or entry.findtext("atom:updated", default="", namespaces=ns)
            )
            desc = (
                entry.findtext("media:group/media:description", default="", namespaces=ns)
                or entry.findtext("atom:summary", default="", namespaces=ns)
                or ""
            )
            views = ""
            heat_bonus = 0
            stat_el = entry.find("media:group/media:community/media:statistics", ns)
            if stat_el is not None and stat_el.attrib.get("views"):
                try:
                    v = int(stat_el.attrib["views"])
                    views = f"{v / 10000:.1f}万播放" if v >= 10000 else f"{v}播放"
                    if v >= 1_000_000:
                        heat_bonus = 14
                    elif v >= 300_000:
                        heat_bonus = 10
                    elif v >= 100_000:
                        heat_bonus = 6
                except Exception:
                    pass
            if not title:
                continue
            items.append(
                _make_item(
                    tier=tier, region=region, source_id=source_id, source_name=name,
                    title=title, url=link, summary=desc, published_at=pub,
                    heat=views, heat_bonus=heat_bonus,
                )
            )

    # RSS 1.0 / RDF (Nature News 等)
    if not items:
        rss1_ns = "http://purl.org/rss/1.0/"
        dc_ns = "http://purl.org/dc/elements/1.1/"
        for node in root.findall(f".//{{{rss1_ns}}}item")[: limit * 2]:
            title = (node.findtext(f"{{{rss1_ns}}}title") or "").strip()
            link = (node.findtext(f"{{{rss1_ns}}}link") or "").strip()
            desc = (node.findtext(f"{{{rss1_ns}}}description") or "").strip()
            pub = _parse_pubdate(node.findtext(f"{{{dc_ns}}}date"))
            if not title:
                continue
            it = _make_item(
                tier=tier, region=region, source_id=source_id, source_name=name,
                title=title, url=link, summary=desc, published_at=pub,
            )
            if filter_general and it["relevance"] <= 0:
                continue
            items.append(it)
            if len(items) >= limit:
                break
    return items


def _fetch_hacker_news(limit: int = 12) -> list[dict[str, Any]]:
    ids = json.loads(_http_get("https://hacker-news.firebaseio.com/v0/topstories.json", timeout=7.0))[:18]

    def _one(sid: int) -> dict[str, Any] | None:
        try:
            d = json.loads(_http_get(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json", timeout=5.0))
            if not d or not d.get("title"):
                return None
            pts = int(d.get("score") or 0)
            pub = datetime.fromtimestamp(int(d.get("time") or time.time()), tz=timezone.utc).isoformat()
            return _make_item(
                tier="realtime",
                region="global",
                source_id="hackernews",
                source_name="Hacker News",
                title=d["title"],
                url=d.get("url") or f"https://news.ycombinator.com/item?id={sid}",
                summary=f"{pts} points · {d.get('descendants', 0)} comments",
                published_at=pub,
                heat=f"{pts} pts",
                heat_bonus=12 if pts >= 300 else (8 if pts >= 150 else 4),
            )
        except Exception:
            return None

    out: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(_one, ids):
            if res:
                out.append(res)
    out.sort(key=lambda x: x["score"], reverse=True)
    return out[:limit]


def _fetch_baidu_hot(limit: int = 10) -> list[dict[str, Any]]:
    data = json.loads(_http_get("https://top.baidu.com/api/board?platform=wise&tab=realtime", timeout=7.0))
    cards = (data.get("data") or {}).get("cards") or []
    content = (cards[0].get("content") or []) if cards else []
    # 兼容嵌套 content[0].content 结构
    if content and isinstance(content[0], dict) and "content" in content[0]:
        content = content[0]["content"] or []

    out: list[dict[str, Any]] = []
    for idx, row in enumerate(content[:40], start=1):
        title = str(row.get("word") or row.get("query") or "").strip()
        desc = str(row.get("desc") or "").strip()
        url = str(row.get("url") or row.get("appUrl") or "").strip()
        if not title:
            continue
        it = _make_item(
            tier="realtime",
            region="cn",
            source_id="baidu_hot",
            source_name="百度实时热搜",
            title=title,
            url=url,
            summary=desc,
            heat=f"热搜 #{idx}",
            heat_bonus=12 if idx <= 10 else 6,
        )
        # 百度热搜为全品类，只保留具科普/科技/历史转化价值的条目
        if it["relevance"] > 0:
            out.append(it)
            if len(out) >= limit:
                break
    return out


def _fetch_douyin_hot(limit: int = 10) -> list[dict[str, Any]]:
    data = json.loads(
        _http_get(
            "https://www.iesdouyin.com/web/api/v2/hotsearch/billboard/word/",
            timeout=7.0,
            headers={"Referer": "https://www.douyin.com/"},
        )
    )
    words = data.get("word_list") or []
    out: list[dict[str, Any]] = []
    for idx, row in enumerate(words[:50], start=1):
        title = str(row.get("word") or "").strip()
        hot_val = int(row.get("hot_value") or 0)
        if not title:
            continue
        heat = f"热榜 #{idx} · {hot_val / 10000:.0f}万" if hot_val >= 10000 else f"热榜 #{idx}"
        it = _make_item(
            tier="realtime",
            region="cn",
            source_id="douyin_hot",
            source_name="抖音热点榜",
            title=title,
            url=f"https://www.douyin.com/search/{urllib.request.quote(title)}",
            summary="抖音实时热搜话题（可借势做科普切入）",
            heat=heat,
            heat_bonus=13 if idx <= 15 else 7,
        )
        if it["relevance"] > 0:
            out.append(it)
            if len(out) >= limit:
                break
    return out


def _fetch_bilibili_ranking(rid: int, source_id: str, source_name: str, limit: int = 8) -> list[dict[str, Any]]:
    url = f"https://api.bilibili.com/x/web-interface/ranking/v2?rid={rid}&type=all"
    data = json.loads(
        _http_get(
            url,
            timeout=7.0,
            headers={"Referer": "https://www.bilibili.com/"},
        )
    )
    rows = ((data.get("data") or {}).get("list") or [])[:limit]
    out: list[dict[str, Any]] = []
    for row in rows:
        title = str(row.get("title") or "").strip()
        bvid = str(row.get("bvid") or "").strip()
        desc = str(row.get("desc") or "").strip()
        stat = row.get("stat") or {}
        views = int(stat.get("view") or 0)
        pub_ts = int(row.get("pubdate") or 0)
        pub = datetime.fromtimestamp(pub_ts, tz=timezone.utc).isoformat() if pub_ts else ""
        if not title:
            continue
        out.append(
            _make_item(
                tier="platform",
                region="cn",
                source_id=source_id,
                source_name=source_name,
                title=title,
                url=f"https://www.bilibili.com/video/{bvid}" if bvid else "https://www.bilibili.com/",
                summary=desc or f"UP主: {(row.get('owner') or {}).get('name', '')}",
                published_at=pub,
                heat=f"{views / 10000:.1f}万播放" if views >= 10000 else f"{views}播放",
                heat_bonus=12 if views >= 500_000 else (8 if views >= 150_000 else 4),
            )
        )
    return out


def _fetch_reddit(source_id: str, source_name: str, sub: str, limit: int = 6) -> list[dict[str, Any]]:
    url = f"https://www.reddit.com/r/{sub}/hot.json?limit=15"
    data = json.loads(
        _http_get(
            url,
            timeout=7.0,
            headers={"User-Agent": "leo-studio-trend-scout/1.0 (science education pipeline)"},
        )
    )
    children = ((data.get("data") or {}).get("children") or [])
    out: list[dict[str, Any]] = []
    for ch in children:
        d = ch.get("data") or {}
        if d.get("stickied"):
            continue
        title = str(d.get("title") or "").strip()
        ups = int(d.get("ups") or 0)
        permalink = str(d.get("permalink") or "")
        created = float(d.get("created_utc") or 0)
        pub = datetime.fromtimestamp(created, tz=timezone.utc).isoformat() if created else ""
        if not title:
            continue
        out.append(
            _make_item(
                tier="platform",
                region="global",
                source_id=source_id,
                source_name=source_name,
                title=title,
                url=f"https://www.reddit.com{permalink}" if permalink else str(d.get("url") or ""),
                summary=str(d.get("selftext") or "")[:160],
                published_at=pub,
                heat=f"{ups} ↑",
                heat_bonus=12 if ups >= 3000 else (8 if ups >= 500 else 4),
            )
        )
        if len(out) >= limit:
            break
    return out


def _fetch_github_rising_stars(limit: int = 12, days: int = 180) -> list[dict[str, Any]]:
    """抓取近 6 个月内创建的 GitHub 高星新锐开源项目（抖音 ai_tools 主力信源，支持可选 GITHUB_TOKEN）。"""
    since_date = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    query = urllib.request.quote(f"created:>{since_date} stars:>1500")
    url = f"https://api.github.com/search/repositories?q={query}&sort=stars&order=desc&per_page=20"
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.loads(_http_get(url, timeout=9.0, headers=headers))
    repos = data.get("items") or []
    out: list[dict[str, Any]] = []
    for r in repos:
        if r.get("archived") or r.get("fork"):
            continue
        full_name = str(r.get("full_name") or "").strip()
        repo_name = str(r.get("name") or full_name).strip()
        desc = str(r.get("description") or "").strip()
        stars = int(r.get("stargazers_count") or 0)
        html_url = str(r.get("html_url") or "").strip()
        created_at = str(r.get("created_at") or "").strip()
        lang = str(r.get("language") or "").strip()
        if not full_name:
            continue
        stars_label = f"{stars / 10000:.1f}万星" if stars >= 10000 else f"{stars:,}★"
        heat = f"{stars_label} · {lang}" if lang else stars_label
        heat_bonus = 15 if stars >= 20000 else (12 if stars >= 8000 else 8)
        title = f"{stars_label}新星 {repo_name}：{desc[:50]}" if desc else f"{stars_label}新星 {full_name}"
        it = _make_item(
            tier="realtime",
            region="global",
            source_id="github_rising",
            source_name="GitHub 近半年新星",
            title=title,
            url=html_url,
            summary=f"{full_name} | {desc}" if desc else full_name,
            published_at=created_at,
            heat=heat,
            heat_bonus=heat_bonus,
        )
        it["format"] = "short"
        it["suggestedSlug"] = re.sub(r"[^a-z0-9-]", "-", repo_name.lower()).strip("-")[:32] or it["suggestedSlug"]
        out.append(it)
        if len(out) >= limit:
            break
    return out


def _import_aihot_client() -> Any:
    try:
        import aihot_client  # type: ignore
        return aihot_client
    except Exception:
        try:
            from scripts import aihot_client  # type: ignore
            return aihot_client
        except Exception:
            return None


def _fetch_aihot_hot(limit: int = 10) -> list[dict[str, Any]]:
    mod = _import_aihot_client()
    if mod is None:
        return []
    res = mod.get_hot_topics()
    items = res.get("items") or []
    out: list[dict[str, Any]] = []
    for row in items[:limit]:
        if not isinstance(row, dict):
            continue
        title = str(row.get("title") or "").strip()
        if not title:
            continue
        rank = int(row.get("rank") or (len(out) + 1))
        src_count = int(row.get("sourceCount") or 0)
        sig_count = int(row.get("signalCount") or 0)
        src_names = row.get("sourceNames") or []
        links = row.get("links") or {}
        url = str(links.get("story") or links.get("original") or links.get("aihot") or "").strip()
        summary = "信源：" + "、".join(str(x) for x in src_names[:4]) if src_names else f"AIHOT 聚合热点 #{rank}"
        heat = f"AIHOT #{rank} · {src_count}信源/{sig_count}信号"
        out.append(
            _make_item(
                tier="realtime",
                region="global",
                source_id="aihot_hot",
                source_name="AIHOT 热点事件",
                title=title,
                url=url,
                summary=summary,
                published_at=str(row.get("latestAt") or ""),
                heat=heat,
                heat_bonus=14 if rank <= 3 else (11 if rank <= 6 else 8),
            )
        )
    return out


def _fetch_aihot_selected(limit: int = 15) -> list[dict[str, Any]]:
    mod = _import_aihot_client()
    if mod is None:
        return []
    res = mod.get_selected_items(limit=limit)
    items = res.get("items") or []
    out: list[dict[str, Any]] = []
    for row in items[:limit]:
        if not isinstance(row, dict):
            continue
        title = str(row.get("title") or "").strip()
        if not title:
            continue
        links = row.get("links") or {}
        url = str(links.get("original") or links.get("aihot") or "").strip()
        summary = str(row.get("reason") or row.get("summary") or "").strip()
        score_val = int(row.get("score") or 0)
        cat = str(row.get("category") or "").strip()
        heat = f"{score_val}分 · {cat}" if cat else (f"{score_val}分" if score_val else "AIHOT 精选")
        out.append(
            _make_item(
                tier="realtime",
                region="global",
                source_id="aihot_selected",
                source_name="AIHOT 精选快讯",
                title=title,
                url=url,
                summary=summary,
                published_at=str(row.get("publishedAt") or ""),
                heat=heat,
                heat_bonus=13 if score_val >= 75 else (10 if score_val >= 60 else 7),
            )
        )
    return out


# ==================== 主聚合逻辑 ====================

def scout_trends(
    *,
    tier_filter: str = "all",
    track_filter: str = "all",
    region_filter: str = "all",
    platform_filter: str = "all",
    use_cache: bool = True,
    cache_ttl_sec: int = 1800,
) -> dict[str, Any]:
    """抓取全网实时热点 + 国内外平台热门科普，返回结构化结果并写入缓存"""
    if use_cache and CACHE_PATH.is_file():
        try:
            cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            age = time.time() - float(cached.get("fetchedAtTs") or 0)
            if 0 <= age <= cache_ttl_sec and cached.get("items"):
                return _filter_result(cached, tier_filter, track_filter, region_filter, from_cache=True, platform_filter=platform_filter)
        except Exception:
            pass

    jobs: list[tuple[str, str, str, str, Any]] = [
        # Tier 1: 互联网实时热点 + AIHOT 聚合热点 + GitHub 新锐开源神器（抖音 80% 主力）
        ("aihot_hot", "AIHOT 热点事件", "realtime", "global", lambda: _fetch_aihot_hot(10)),
        ("aihot_selected", "AIHOT 精选快讯", "realtime", "global", lambda: _fetch_aihot_selected(15)),
        ("github_rising", "GitHub 近半年新星", "realtime", "global", lambda: _fetch_github_rising_stars(12)),
        ("baidu_hot", "百度实时热搜", "realtime", "cn", lambda: _fetch_baidu_hot(10)),
        ("douyin_hot", "抖音热点榜", "realtime", "cn", lambda: _fetch_douyin_hot(10)),
        ("hackernews", "Hacker News", "realtime", "global", lambda: _fetch_hacker_news(12)),
        # Tier 2: 国内热门平台
        ("bili_knowledge", "B站知识区热榜", "platform", "cn", lambda: _fetch_bilibili_ranking(36, "bili_knowledge", "B站知识区热榜", 8)),
        ("bili_tech", "B站科技区热榜", "platform", "cn", lambda: _fetch_bilibili_ranking(188, "bili_tech", "B站科技区热榜", 8)),
    ]

    for sid, sname, stier, sregion, surl, sfilt in RSS_SOURCES:
        jobs.append((sid, sname, stier, sregion, lambda a=sid, b=sname, c=stier, d=sregion, e=surl, f=sfilt: _fetch_rss(a, b, c, d, e, f, limit=7)))

    for sid, sname, ch_id in YOUTUBE_CHANNELS:
        yt_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={ch_id}"
        jobs.append((sid, sname, "platform", "global", lambda a=sid, b=sname, u=yt_url: _fetch_rss(a, b, "platform", "global", u, False, limit=4)))

    for sid, sname, sub in REDDIT_SUBS:
        jobs.append((sid, sname, "platform", "global", lambda a=sid, b=sname, s=sub: _fetch_reddit(a, b, s, limit=5)))

    all_items: list[dict[str, Any]] = []
    source_stats: list[dict[str, Any]] = []

    def _run_job(job: tuple[str, str, str, str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        sid, sname, stier, sregion, fn = job
        t0 = time.time()
        try:
            res = fn()
            return (
                {
                    "id": sid,
                    "name": sname,
                    "tier": stier,
                    "region": sregion,
                    "ok": True,
                    "count": len(res),
                    "ms": int((time.time() - t0) * 1000),
                    "error": "",
                },
                res,
            )
        except Exception as exc:
            return (
                {
                    "id": sid,
                    "name": sname,
                    "tier": stier,
                    "region": sregion,
                    "ok": False,
                    "count": 0,
                    "ms": int((time.time() - t0) * 1000),
                    "error": str(exc)[:120],
                },
                [],
            )

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for stat, res in pool.map(_run_job, jobs):
            source_stats.append(stat)
            all_items.extend(res)

    # 去重（按归一化标题）+ 标记已覆盖剧集
    existing_blobs = _load_existing_topics()
    seen_titles: set[str] = set()
    deduped: list[dict[str, Any]] = []
    for it in sorted(all_items, key=lambda x: x["score"], reverse=True):
        norm = re.sub(r"[\W_]+", "", it["title"].lower())[:40]
        if not norm or norm in seen_titles:
            continue
        seen_titles.add(norm)
        it["alreadyCovered"] = _is_already_covered(
            it["title"],
            existing_blobs,
            summary=str(it.get("summary") or ""),
            url=str(it.get("url") or ""),
        )
        deduped.append(it)

    now_ts = time.time()
    payload = {
        "fetchedAt": datetime.fromtimestamp(now_ts, tz=timezone.utc).isoformat(),
        "fetchedAtLocal": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "fetchedAtTs": now_ts,
        "fromCache": False,
        "totalCount": len(deduped),
        "sources": source_stats,
        "items": deduped,
    }

    # 仅在抓到有效数据时覆盖缓存
    if deduped:
        EPISODES_DIR.mkdir(parents=True, exist_ok=True)
        tmp = CACHE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(CACHE_PATH)

    return _filter_result(payload, tier_filter, track_filter, region_filter, from_cache=False, platform_filter=platform_filter)


def _filter_result(
    payload: dict[str, Any],
    tier_filter: str,
    track_filter: str,
    region_filter: str,
    from_cache: bool,
    platform_filter: str = "all",
) -> dict[str, Any]:
    track_alias = {
        "tools": "ai_tools",
        "opensource": "ai_tools",
        "github": "ai_tools",
        "ai": "ai_frontier",
        "science": "extreme_science",
        "history": "history_deep",
    }
    norm_track = track_alias.get(track_filter, track_filter)
    norm_platform = (platform_filter or "all").strip().lower()

    items = payload.get("items") or []
    filtered: list[dict[str, Any]] = []
    for it in items:
        if not (
            (tier_filter == "all" or it.get("tier") == tier_filter)
            and (norm_track == "all" or it.get("track") == norm_track)
            and (region_filter == "all" or it.get("region") == region_filter)
        ):
            continue
        item_copy = dict(it)
        if "evalScaffold" not in item_copy:
            item_copy["evalScaffold"] = _build_eval_scaffold(
                str(item_copy.get("track") or "extreme_science"),
                str(item_copy.get("title") or ""),
                str(item_copy.get("summary") or ""),
                str(item_copy.get("tier") or "platform"),
            )
        if norm_platform and norm_platform != "all":
            old_delta = int(item_copy.get("weightDelta") or 0)
            new_delta = _apply_winning_weights(
                str(item_copy.get("track") or ""),
                f"{item_copy.get('title', '')} {item_copy.get('summary', '')}",
                platform=norm_platform,
            )
            item_copy["weightDelta"] = new_delta
            item_copy["score"] = max(1, min(100, int(item_copy.get("score") or 50) - old_delta + new_delta))
            item_copy["scoredForPlatform"] = norm_platform
        filtered.append(item_copy)

    if norm_platform and norm_platform != "all":
        filtered.sort(key=lambda x: x.get("score", 0), reverse=True)

    out = dict(payload)
    out["fromCache"] = from_cache
    out["platform"] = norm_platform
    out["items"] = filtered
    out["filteredCount"] = len(filtered)
    return out


def print_pretty_report(result: dict[str, Any], limit: int = 20) -> None:
    sources = result.get("sources") or []
    ok_cnt = sum(1 for s in sources if s.get("ok"))
    cache_tag = "（命中本地缓存，--no-cache 可强制刷新）" if result.get("fromCache") else "（实时抓取）"
    print(f"\n📡 热点雷达扫描完成 {cache_tag}")
    print(f"   时间：{result.get('fetchedAtLocal', '')} ｜ 信源成功：{ok_cnt}/{len(sources)} ｜ 命中条目：{len(result.get('items') or [])}")

    items = result.get("items") or []
    realtime = [i for i in items if i["tier"] == "realtime"][: limit // 2 + 2]
    platform = [i for i in items if i["tier"] == "platform"][: limit // 2 + 2]

    track_labels = {
        "ai_tools": "开源神器",
        "ai_frontier": "AI前沿",
        "extreme_science": "硬核科普",
        "history_deep": "历史深度",
    }

    print("\n🔥 第一优先级：互联网实时热点（优先抢 48h–7 天流量窗口）")
    print("-" * 78)
    if not realtime:
        print("  （暂无实时热点条目，请检查网络或稍后重试）")
    for idx, it in enumerate(realtime, start=1):
        cov = " [已覆盖]" if it.get("alreadyCovered") else ""
        heat = f" | {it['heat']}" if it.get("heat") else ""
        tl = track_labels.get(it["track"], it["track"])
        print(f"  {idx:02d}. [{it['score']}分][{tl}] {it['title']}{cov}")
        print(f"      来源：{it['sourceName']}{heat} ｜ 形态：{it['format']} ｜ {it['url']}")

    print("\n🌍 第二优先级：国内外热门平台高偏好题材（抖音/B站/YouTube/Reddit 爆款迁移）")
    print("-" * 78)
    if not platform:
        print("  （暂无平台条目，如未开代理海外 YouTube/Reddit 可能超时）")
    for idx, it in enumerate(platform, start=1):
        cov = " [已覆盖]" if it.get("alreadyCovered") else ""
        heat = f" | {it['heat']}" if it.get("heat") else ""
        tl = track_labels.get(it["track"], it["track"])
        print(f"  {idx:02d}. [{it['score']}分][{tl}] {it['title']}{cov}")
        print(f"      来源：{it['sourceName']}{heat} ｜ 形态：{it['format']} ｜ {it['url']}")

    failed = [s for s in sources if not s.get("ok")]
    if failed:
        names = ", ".join(s["name"] for s in failed[:6])
        more = f" 等 {len(failed)} 个" if len(failed) > 6 else ""
        print(f"\n⚠️ 部分信源超时/受限（已自动跳过）：{names}{more}")
    print(f"💾 缓存已写入：{CACHE_PATH.relative_to(ROOT_DIR)}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="互联网实时热点 + 国内外热门平台科普选题雷达")
    parser.add_argument("--tier", choices=["all", "realtime", "platform"], default="all", help="按优先级分层过滤")
    parser.add_argument(
        "--track",
        choices=["all", "tools", "github", "ai", "science", "history", "ai_tools", "ai_frontier", "extreme_science", "history_deep"],
        default="all",
        help="按赛道过滤",
    )
    parser.add_argument("--region", choices=["all", "cn", "global"], default="all", help="按国内外区域过滤")
    parser.add_argument(
        "--platform",
        choices=["all", "douyin", "wechat_channels", "wechat_mp", "toutiao"],
        default="all",
        help="按目标平台套用 v2 平台隔离权重（默认 all）",
    )
    parser.add_argument("--limit", type=int, default=20, help="终端展示条数上限（默认 20）")
    parser.add_argument("--no-cache", action="store_true", help="忽略 30 分钟本地缓存，强制重新全网抓取")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出结果")
    args = parser.parse_args()

    result = scout_trends(
        tier_filter=args.tier,
        track_filter=args.track,
        region_filter=args.region,
        platform_filter=args.platform,
        use_cache=not args.no_cache,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_pretty_report(result, limit=args.limit)


if __name__ == "__main__":
    main()
