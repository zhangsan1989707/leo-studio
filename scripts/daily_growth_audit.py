#!/usr/bin/env python3
"""三平台每日增长诊断与内容参数归因脚本（抖音 / 视频号 / 公众号）。

功能：
1. 读取 out/analytics/snapshots/ 最新与历史快照，计算三平台近 7 天 / 近 14 天中位数基线与日环比增量。
2. 自动关联本地 episodes/*/script.json、cover.json 与 articles/*/article.md，提取内容生产参数。
3. 自动判定三平台当前各自最痛的 1 个流量漏斗卡点，并输出可执行的硬优化建议与 0 评论抢救清单。
4. 输出结构化诊断文件：
   - out/analytics/daily_diagnosis.json
   - out/analytics/daily_diagnosis.md

用法：
  /opt/homebrew/bin/python3.13 scripts/daily_growth_audit.py
  /opt/homebrew/bin/python3.13 scripts/daily_growth_audit.py --sync
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
ANALYTICS_DIR = ROOT_DIR / "out" / "analytics"
SNAPSHOTS_DIR = ANALYTICS_DIR / "snapshots"
EPISODES_DIR = ROOT_DIR / "episodes"
ARTICLES_DIR = ROOT_DIR / "articles"
DIAGNOSIS_JSON = ANALYTICS_DIR / "daily_diagnosis.json"
DIAGNOSIS_MD = ANALYTICS_DIR / "daily_diagnosis.md"


def _norm_text(s: str) -> str:
    return re.sub(r"[\s\W_]+", "", (s or "").lower())


def _safe_median(vals: list[float | int | None]) -> float | None:
    clean = [float(v) for v in vals if v is not None]
    if not clean:
        return None
    return round(statistics.median(clean), 2)


def _safe_mean(vals: list[float | int | None]) -> float | None:
    clean = [float(v) for v in vals if v is not None]
    if not clean:
        return None
    return round(statistics.mean(clean), 2)


def _parse_date(date_str: str | None) -> datetime | None:
    if not date_str:
        return None
    s = str(date_str).strip()[:10]
    try:
        return datetime.strptime(s, "%Y-%m-%d")
    except ValueError:
        return None


def _parse_hour(published_at: str | None) -> int | None:
    if not published_at:
        return None
    m = re.search(r"\b(\d{1,2}):\d{2}\b", str(published_at))
    return int(m.group(1)) if m else None


def _load_snapshots() -> list[tuple[str, dict[str, Any]]]:
    if not SNAPSHOTS_DIR.exists():
        return []
    snaps: list[tuple[str, dict[str, Any]]] = []
    for p in sorted(SNAPSHOTS_DIR.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            snaps.append((p.stem, data))
        except Exception:
            continue
    return snaps


def _index_local_episodes() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    if not EPISODES_DIR.exists():
        return records
    for ep_dir in sorted(EPISODES_DIR.iterdir()):
        if not ep_dir.is_dir():
            continue
        sp = ep_dir / "script.json"
        if not sp.is_file():
            continue
        try:
            script = json.loads(sp.read_text(encoding="utf-8"))
        except Exception:
            continue
        cover_meta: dict[str, Any] = {}
        cp = ep_dir / "cover.json"
        if cp.is_file():
            try:
                cover_meta = json.loads(cp.read_text(encoding="utf-8"))
            except Exception:
                cover_meta = {}
        scenes = script.get("scenes") or []
        shot1 = scenes[0] if scenes and isinstance(scenes[0], dict) else {}
        hook_text = str(shot1.get("narration") or shot1.get("text") or "").strip()
        shot1_has_video = bool(
            (isinstance(shot1.get("video"), dict) and shot1["video"].get("src"))
            or shot1.get("videoSrc")
        )
        title = str(script.get("title") or script.get("shortTitle") or ep_dir.name).strip()
        records.append({
            "slug": ep_dir.name,
            "title": title,
            "normTitle": _norm_text(title),
            "shortTitle": str(script.get("shortTitle") or "").strip(),
            "theme": script.get("theme"),
            "sceneCount": len(scenes),
            "hookPreview": hook_text[:36],
            "shot1Type": shot1.get("type"),
            "shot1HasVideo": shot1_has_video,
            "coverTemplate": cover_meta.get("template") or script.get("coverStyle"),
            "pinQuestion": str(script.get("pinQuestion") or "").strip(),
        })
    return records


def _index_local_articles() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    if not ARTICLES_DIR.exists():
        return records
    for art_dir in sorted(ARTICLES_DIR.iterdir()):
        if not art_dir.is_dir():
            continue
        md_path = art_dir / "article.md"
        meta_path = art_dir / "meta.json"
        title = ""
        track = None
        cover_style = None
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                title = str(meta.get("title") or "").strip()
                track = meta.get("track") or meta.get("category")
                cover_style = meta.get("coverStyle") or meta.get("cover_style")
            except Exception:
                pass
        word_count = 0
        if md_path.is_file():
            try:
                txt = md_path.read_text(encoding="utf-8")
                word_count = len(re.sub(r"\s+", "", txt))
                if not title:
                    for line in txt.splitlines():
                        if line.startswith("# "):
                            title = line[2:].strip()
                            break
            except Exception:
                pass
        if title:
            records.append({
                "slug": art_dir.name,
                "title": title,
                "normTitle": _norm_text(title),
                "track": track,
                "coverStyle": cover_style,
                "wordCount": word_count,
            })
    return records


def _match_local(title: str, index: list[dict[str, Any]]) -> dict[str, Any] | None:
    nt = _norm_text(title)
    if len(nt) < 4:
        return None
    best: tuple[int, dict[str, Any]] | None = None
    for rec in index:
        rn = rec.get("normTitle") or ""
        if len(rn) < 4:
            continue
        # Direct containment or prefix overlap
        if rn in nt or nt in rn:
            score = min(len(rn), len(nt)) * 2
        else:
            # 4-gram overlap
            grams_a = {nt[i : i + 4] for i in range(max(0, len(nt) - 3))}
            grams_b = {rn[i : i + 4] for i in range(max(0, len(rn) - 3))}
            overlap = len(grams_a & grams_b)
            if overlap < 2:
                continue
            score = overlap
        if best is None or score > best[0]:
            best = (score, rec)
    return best[1] if best else None


def _filter_recent(items: list[dict[str, Any]], ref_date: datetime, days: int) -> list[dict[str, Any]]:
    cutoff = ref_date - timedelta(days=days)
    out = []
    for it in items:
        d = _parse_date(it.get("publishedDate") or it.get("publishedAt"))
        if d is not None and d >= cutoff:
            out.append(it)
    out.sort(key=lambda x: str(x.get("publishedAt") or x.get("publishedDate") or ""), reverse=True)
    return out


def _suggest_douyin_pin(title: str, local_meta: dict[str, Any] | None) -> str:
    if local_meta and local_meta.get("pinQuestion"):
        return local_meta["pinQuestion"]
    if any(k in title for k in ("平替", "免费", "收费", "软件")):
        return "你最想先替掉电脑里哪款收费软件？评论区打名字，要开源地址扣【开源】👇"
    if any(k in title for k in ("GPT", "AI", "模型", "代码")):
        return "你觉得这个方向半年内会彻底普及吗？会扣 1，还早扣 2！👇"
    return "看完你最想先试哪个功能？评论区聊聊，要项目地址扣【开源】👇"


def _diagnose_douyin(
    items: list[dict[str, Any]],
    prev_items_map: dict[str, dict[str, Any]],
    ref_date: datetime,
    ep_index: list[dict[str, Any]],
) -> dict[str, Any]:
    recent_14 = _filter_recent(items, ref_date, 14)
    recent_7 = _filter_recent(items, ref_date, 7)
    sample = recent_7 if len(recent_7) >= 3 else recent_14[:10]

    med_views = _safe_median([x.get("views") for x in sample])
    med_2s = _safe_median([x.get("twoSecBounce") for x in sample])
    med_5s = _safe_median([x.get("fiveSecRate") for x in sample])
    med_comp = _safe_median([x.get("completionRate") for x in sample])
    med_watch = _safe_median([x.get("avgWatchSec") for x in sample])
    zero_comment_cnt = sum(1 for x in sample if (x.get("comments") or 0) == 0)
    zero_comment_rate = round(zero_comment_cnt / len(sample) * 100, 1) if sample else 0.0

    # Primary bottleneck decision tree
    if med_2s is not None and med_2s >= 42.0:
        bottleneck = {
            "code": "HOOK_2S_BOUNCE",
            "metric": f"近{len(sample)}条中位2秒跳出率 {med_2s}%（警戒线 ≥42%）",
            "action": "强制改造 Shot 1：前 8 字禁放英文产品名/抽象概念，首帧直接上全屏动态实测画面或强对比结果，禁用静态开场。",
        }
    elif med_5s is not None and med_5s < 35.0:
        bottleneck = {
            "code": "RETENTION_5S_LOW",
            "metric": f"近{len(sample)}条中位5秒完播率 {med_5s}%（目标 ≥35%）",
            "action": "压缩前 5 秒铺垫，3 秒内直接抛省钱/提效结果，Shot 2 在第 4 秒必须切换新视觉镜头。",
        }
    elif med_comp is not None and med_comp < 4.0:
        bottleneck = {
            "code": "COMPLETION_LOW",
            "metric": f"近{len(sample)}条中位总完播率 {med_comp}%（目标 ≥4%）",
            "action": "把全片时长压回 45–55 秒以内，删除中段原理科普，保留「痛点→实测效果→3步抄作业→结尾钩子」。",
        }
    elif zero_comment_rate >= 50.0:
        bottleneck = {
            "code": "ZERO_COMMENT_HIGH",
            "metric": f"近{len(sample)}条 0 评论占比 {zero_comment_rate}%",
            "action": "立刻给高潜 0 评论作品补发作者置顶首评；新片 Shot 5 提前放收藏提示，结尾改「扣1/扣2」二选一互动。",
        }
    else:
        bottleneck = {
            "code": "SCALE_WINNERS",
            "metric": f"漏斗健康（2s跳出 {med_2s}% / 5s完播 {med_5s}% / 完播 {med_comp}%）",
            "action": "复制近 14 天 Top 2 爆款选题结构做系列化续集（EP.02/合集款），拉高点击与吸粉转化。",
        }

    enriched = []
    rescue_list = []
    for it in sample:
        prev = prev_items_map.get(it.get("id", ""))
        delta_views = (
            (it.get("views") or 0) - (prev.get("views") or 0)
            if prev and prev.get("views") is not None and it.get("views") is not None
            else None
        )
        local = _match_local(it.get("title", ""), ep_index)
        row = {
            "title": it.get("title"),
            "publishedAt": it.get("publishedAt"),
            "views": it.get("views"),
            "deltaViews": delta_views,
            "likes": it.get("likes"),
            "collects": it.get("collects"),
            "comments": it.get("comments"),
            "shares": it.get("shares"),
            "twoSecBounce": it.get("twoSecBounce"),
            "fiveSecRate": it.get("fiveSecRate"),
            "completionRate": it.get("completionRate"),
            "avgWatchSec": it.get("avgWatchSec"),
            "localSlug": local["slug"] if local else None,
            "localTheme": local["theme"] if local else None,
            "shot1HasVideo": local["shot1HasVideo"] if local else None,
            "coverTemplate": local["coverTemplate"] if local else None,
        }
        enriched.append(row)
        if (it.get("comments") or 0) == 0 and ((it.get("views") or 0) >= 200 or (it.get("likes") or 0) >= 5):
            rescue_list.append({
                "title": it.get("title"),
                "publishedAt": it.get("publishedAt"),
                "views": it.get("views"),
                "likes": it.get("likes"),
                "collects": it.get("collects"),
                "suggestedPin": _suggest_douyin_pin(it.get("title", ""), local),
            })

    top_hits = sorted(recent_14, key=lambda x: x.get("views") or 0, reverse=True)[:3]
    return {
        "sampleCount": len(sample),
        "window": "7d" if len(recent_7) >= 3 else "14d",
        "baseline": {
            "medianViews": med_views,
            "medianTwoSecBounce": med_2s,
            "medianFiveSecRate": med_5s,
            "medianCompletionRate": med_comp,
            "medianAvgWatchSec": med_watch,
            "zeroCommentRate": zero_comment_rate,
        },
        "bottleneck": bottleneck,
        "recentItems": enriched,
        "topHits14d": [
            {
                "title": x.get("title"),
                "publishedAt": x.get("publishedAt"),
                "views": x.get("views"),
                "twoSecBounce": x.get("twoSecBounce"),
                "completionRate": x.get("completionRate"),
                "collects": x.get("collects"),
            }
            for x in top_hits
        ],
        "zeroCommentRescue": rescue_list[:5],
    }


def _diagnose_channels(
    items: list[dict[str, Any]],
    prev_items_map: dict[str, dict[str, Any]],
    ref_date: datetime,
    ep_index: list[dict[str, Any]],
) -> dict[str, Any]:
    recent_14 = _filter_recent(items, ref_date, 14)
    recent_7 = _filter_recent(items, ref_date, 7)
    sample = recent_7 if len(recent_7) >= 3 else recent_14[:10]

    share_rates = []
    collect_rates = []
    enriched = []
    for it in sample:
        views = it.get("views") or 0
        shares = it.get("shares") or 0
        collects = it.get("collects") or 0
        sr = round(shares / views * 100, 2) if views > 0 else 0.0
        cr = round(collects / views * 100, 2) if views > 0 else 0.0
        share_rates.append(sr)
        collect_rates.append(cr)
        prev = prev_items_map.get(it.get("id", ""))
        delta_views = (
            views - (prev.get("views") or 0)
            if prev and prev.get("views") is not None
            else None
        )
        local = _match_local(it.get("title", ""), ep_index)
        enriched.append({
            "title": (it.get("title") or "")[:48],
            "publishedAt": it.get("publishedAt"),
            "views": views,
            "deltaViews": delta_views,
            "likes": it.get("likes"),
            "collects": collects,
            "comments": it.get("comments"),
            "shares": shares,
            "shareRatePct": sr,
            "collectRatePct": cr,
            "localSlug": local["slug"] if local else None,
            "coverTemplate": local["coverTemplate"] if local else None,
        })

    med_views = _safe_median([x.get("views") for x in sample])
    med_share_rate = _safe_median(share_rates)
    med_collect_rate = _safe_median(collect_rates)

    if med_share_rate is not None and med_share_rate < 1.0:
        bottleneck = {
            "code": "CHANNELS_SHARE_LOW",
            "metric": f"近{len(sample)}条中位转发率 {med_share_rate}%（目标 ≥1.0%）",
            "action": "视频号靠社交裂变推流：强化「生活场景+身份认同+可转发金句」，减少纯客观知识罗列，封面突出单主体+数字冲突。",
        }
    elif med_views is not None and med_views < 600:
        bottleneck = {
            "code": "CHANNELS_INITIAL_POOL_STUCK",
            "metric": f"近{len(sample)}条中位播放 {med_views}（卡在 300–500 基础池）",
            "action": "发布后 10 分钟内完成自推荐+1–2个活跃群冷启动；选题向高收藏/高转发母题（反常识生活物理、人物大实话、重大科技突发）集中。",
        }
    else:
        bottleneck = {
            "code": "CHANNELS_SCALE_SOCIAL",
            "metric": f"表现稳健（中位播放 {med_views} / 中位转发率 {med_share_rate}%）",
            "action": "放大近 14 天高收藏高转发母题，保持每 3–5 秒画面切换与大字关键词字幕。",
        }

    top_hits = sorted(recent_14, key=lambda x: x.get("views") or 0, reverse=True)[:3]
    return {
        "sampleCount": len(sample),
        "window": "7d" if len(recent_7) >= 3 else "14d",
        "baseline": {
            "medianViews": med_views,
            "medianShareRatePct": med_share_rate,
            "medianCollectRatePct": med_collect_rate,
        },
        "bottleneck": bottleneck,
        "recentItems": enriched,
        "topHits14d": [
            {
                "title": (x.get("title") or "")[:48],
                "publishedAt": x.get("publishedAt"),
                "views": x.get("views"),
                "shares": x.get("shares"),
                "collects": x.get("collects"),
            }
            for x in top_hits
        ],
    }


def _diagnose_mp(
    items: list[dict[str, Any]],
    account: dict[str, Any],
    prev_items_map: dict[str, dict[str, Any]],
    ref_date: datetime,
    art_index: list[dict[str, Any]],
) -> dict[str, Any]:
    recent_14 = _filter_recent(items, ref_date, 14)
    recent_7 = _filter_recent(items, ref_date, 7)
    sample = recent_7 if len(recent_7) >= 3 else recent_14[:10]

    morning_views = []
    evening_views = []
    share_rates = []
    enriched = []
    for it in sample:
        views = it.get("views") or 0
        shares = it.get("shares") or 0
        sr = round(shares / views * 100, 2) if views > 0 else 0.0
        share_rates.append(sr)
        hr = _parse_hour(it.get("publishedAt"))
        if hr is not None:
            if 6 <= hr < 12:
                morning_views.append(views)
            elif hr >= 17:
                evening_views.append(views)
        prev = prev_items_map.get(it.get("id", ""))
        delta_views = (
            views - (prev.get("views") or 0)
            if prev and prev.get("views") is not None
            else None
        )
        local = _match_local(it.get("title", ""), art_index)
        enriched.append({
            "title": it.get("title"),
            "publishedAt": it.get("publishedAt"),
            "views": views,
            "deltaViews": delta_views,
            "likes": it.get("likes"),
            "shares": shares,
            "comments": it.get("comments"),
            "recommend48h": it.get("recommend48h"),
            "shareRatePct": sr,
            "titleLen": len(it.get("title") or ""),
            "localSlug": local["slug"] if local else None,
            "track": local["track"] if local else None,
        })

    med_views = _safe_median([x.get("views") for x in sample])
    med_share_rate = _safe_median(share_rates)

    if med_views is not None and med_views < 150:
        bottleneck = {
            "code": "MP_CTR_TITLE_LOW",
            "metric": f"近{len(sample)}篇中位阅读 {med_views}（未进公域推荐池）",
            "action": "早间档（08:00–10:00 BJT）死磕大厂/算力/安全危机强冲突热点；标题 ≤28 字且前 12 字必须有权威背书或极端数字反差，前 300 字放首张实测图/动图。",
        }
    elif med_share_rate is not None and med_share_rate < 3.0:
        bottleneck = {
            "code": "MP_SHARE_LOW",
            "metric": f"近{len(sample)}篇中位分享率 {med_share_rate}%（目标 ≥3.0%）",
            "action": "75% 处必须放「可直接照抄的配置表/清单」，文末改二选一投票（扣1/扣2）拉评论和转发。",
        }
    else:
        bottleneck = {
            "code": "MP_AMPLIFY_RPM",
            "metric": f"公域与分享表现健康（中位阅读 {med_views} / 中位分享率 {med_share_rate}%）",
            "action": "继续主推高 RPM 大厂资本与安全危机母题，晚间档配实测清单拉长尾搜一搜。",
        }

    top_hits = sorted(recent_14, key=lambda x: x.get("views") or 0, reverse=True)[:3]
    return {
        "sampleCount": len(sample),
        "window": "7d" if len(recent_7) >= 3 else "14d",
        "accountSummary": {
            "followers": account.get("followers"),
            "yesterdayViews": account.get("yesterdayViews"),
            "yesterdayShares": account.get("yesterdayShares"),
            "followersGain": account.get("followersGain"),
        },
        "baseline": {
            "medianViews": med_views,
            "medianShareRatePct": med_share_rate,
            "morningMedianViews": _safe_median(morning_views),
            "eveningMedianViews": _safe_median(evening_views),
        },
        "bottleneck": bottleneck,
        "recentItems": enriched,
        "topHits14d": [
            {
                "title": x.get("title"),
                "publishedAt": x.get("publishedAt"),
                "views": x.get("views"),
                "shares": x.get("shares"),
                "comments": x.get("comments"),
            }
            for x in top_hits
        ],
    }


def _render_markdown(diag: dict[str, Any]) -> str:
    dy = diag["platforms"]["douyin"]
    wx = diag["platforms"]["wechat_channels"]
    mp = diag["platforms"]["wechat_mp"]

    lines = [
        f"# 三平台每日增长诊断报告（{diag['snapshotDate']}）",
        f"- 生成时间：{diag['generatedAt']} | 对比快照：{diag.get('previousSnapshotDate') or '无（首次基线）'}",
        "",
        "## 一、三平台核心基线与唯一瓶颈",
        "| 平台 | 样本窗口 | 中位播放/阅读 | 核心过程指标 | 当前最大卡点 |",
        "| :--- | :--- | ---: | :--- | :--- |",
        f"| **抖音** | 近{dy['sampleCount']}条({dy['window']}) | {dy['baseline']['medianViews']} | 2s跳出 {dy['baseline']['medianTwoSecBounce']}% · 5s完播 {dy['baseline']['medianFiveSecRate']}% · 完播 {dy['baseline']['medianCompletionRate']}% | {dy['bottleneck']['code']} |",
        f"| **视频号** | 近{wx['sampleCount']}条({wx['window']}) | {wx['baseline']['medianViews']} | 转发率 {wx['baseline']['medianShareRatePct']}% · 收藏率 {wx['baseline']['medianCollectRatePct']}% | {wx['bottleneck']['code']} |",
        f"| **公众号** | 近{mp['sampleCount']}篇({mp['window']}) | {mp['baseline']['medianViews']} | 分享率 {mp['baseline']['medianShareRatePct']}% · 昨日阅读 {mp['accountSummary'].get('yesterdayViews')} | {mp['bottleneck']['code']} |",
        "",
        "## 二、今日强制优化动作（按漏斗对症下药）",
        f"- **抖音（{dy['bottleneck']['metric']}）**：{dy['bottleneck']['action']}",
        f"- **视频号（{wx['bottleneck']['metric']}）**：{wx['bottleneck']['action']}",
        f"- **公众号（{mp['bottleneck']['metric']}）**：{mp['bottleneck']['action']}",
        "",
        "## 三、近 14 天三平台 Top 爆款参考",
        "### 抖音 Top 3",
    ]
    for x in dy["topHits14d"]:
        lines.append(f"- [{x['publishedAt']}] 播放 {x['views']} · 2s跳出 {x['twoSecBounce']}% · 完播 {x['completionRate']}% · 藏 {x['collects']} | {x['title']}")
    lines.append("")
    lines.append("### 视频号 Top 3")
    for x in wx["topHits14d"]:
        lines.append(f"- [{x['publishedAt']}] 播放 {x['views']} · 转发 {x['shares']} · 收藏 {x['collects']} | {x['title']}")
    lines.append("")
    lines.append("### 公众号 Top 3")
    for x in mp["topHits14d"]:
        lines.append(f"- [{x['publishedAt']}] 阅读 {x['views']} · 分享 {x['shares']} · 评论 {x['comments']} | {x['title']}")

    if dy["zeroCommentRescue"]:
        lines.extend(["", "## 四、抖音 0 评论高潜作品抢救清单"])
        for x in dy["zeroCommentRescue"]:
            lines.append(f"- **{x['title']}**（播放 {x['views']} / 赞 {x['likes']} / 藏 {x['collects']}）")
            lines.append(f"  - 建议置顶首评：{x['suggestedPin']}")

    return "\n".join(lines) + "\n"


def run_audit(sync_first: bool = False) -> dict[str, Any]:
    sync_status = "skipped"
    if sync_first:
        sync_script = ROOT_DIR / "scripts" / "dashboard_sync.py"
        proc = subprocess.run(
            [sys.executable, str(sync_script)],
            capture_output=True,
            text=True,
            timeout=150,
        )
        sync_status = "ok" if proc.returncode == 0 else f"failed({proc.returncode}): {(proc.stderr or proc.stdout).strip()[-200:]}"

    snaps = _load_snapshots()
    if not snaps:
        raise RuntimeError(f"未找到任何快照文件：{SNAPSHOTS_DIR}")

    latest_date_str, latest_snap = snaps[-1]
    prev_date_str, prev_snap = snaps[-2] if len(snaps) >= 2 else (None, None)
    ref_date = _parse_date(latest_date_str) or datetime.now()

    live = latest_snap.get("liveCache") or {}
    prev_live = (prev_snap.get("liveCache") or {}) if prev_snap else {}

    def _id_map(platform: str) -> dict[str, dict[str, Any]]:
        arr = (prev_live.get(platform) or {}).get("items") or []
        return {str(x.get("id") or ""): x for x in arr if x.get("id")}

    ep_index = _index_local_episodes()
    art_index = _index_local_articles()

    dy_items = (live.get("douyin") or {}).get("items") or []
    wx_items = (live.get("wechat_channels") or {}).get("items") or []
    mp_items = (live.get("wechat_mp") or {}).get("items") or []
    mp_account = (live.get("wechat_mp") or {}).get("account") or (
        ((latest_snap.get("platformTotals") or {}).get("wechat_mp") or {}).get("account") or {}
    )

    diag = {
        "generatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "syncStatus": sync_status,
        "snapshotDate": latest_date_str,
        "previousSnapshotDate": prev_date_str,
        "localIndexCounts": {
            "episodes": len(ep_index),
            "articles": len(art_index),
        },
        "platforms": {
            "douyin": _diagnose_douyin(dy_items, _id_map("douyin"), ref_date, ep_index),
            "wechat_channels": _diagnose_channels(wx_items, _id_map("wechat_channels"), ref_date, ep_index),
            "wechat_mp": _diagnose_mp(mp_items, mp_account, _id_map("wechat_mp"), ref_date, art_index),
        },
    }

    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)
    DIAGNOSIS_JSON.write_text(json.dumps(diag, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    DIAGNOSIS_MD.write_text(_render_markdown(diag), encoding="utf-8")
    return diag


def main() -> int:
    parser = argparse.ArgumentParser(description="三平台每日增长诊断与归因脚本")
    parser.add_argument("--sync", action="store_true", help="诊断前先运行 dashboard_sync.py 拉取最新三平台快照")
    parser.add_argument("--json", action="store_true", help="输出完整 JSON")
    args = parser.parse_args()

    diag = run_audit(sync_first=args.sync)
    if args.json:
        print(json.dumps(diag, ensure_ascii=False, indent=2))
    else:
        print(f"✅ 每日增长诊断已生成：{DIAGNOSIS_MD}")
        print(f"   JSON 数据：{DIAGNOSIS_JSON}")
        for pid, label in (("douyin", "抖音"), ("wechat_channels", "视频号"), ("wechat_mp", "公众号")):
            p = diag["platforms"][pid]
            print(f"   • {label}: 中位播放/阅读 {p['baseline']['medianViews']} | 卡点 [{p['bottleneck']['code']}] {p['bottleneck']['metric']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
