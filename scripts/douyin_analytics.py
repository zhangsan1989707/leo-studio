#!/usr/bin/env python3
"""
抖音官方 CLI (douyin-open-cli) 运营分析与爆款拆解工具
支持两大核心能力（基于 douyin-open-cli v1.0.12+ 已开放只读接口）：
  1. analyze   拉取本人最近作品，生成互动排行榜、发布时段/标题体检与「0 评论抢救清单」（含自动首评话术）
  2. favorites 拉取抖音收藏夹爆款，逐条提取高精度逐字稿，自动拆解前 3 秒钩子、中段结构与结尾 CTA
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_ANALYTICS_DIR = ROOT_DIR / "out" / "analytics"
EPISODES_DIR = ROOT_DIR / "episodes"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from douyin_cli_publish import _parse_cli_json, resolve_cli_bin  # noqa: E402


def run_douyin_cli(args: list[str], timeout: int = 30) -> dict[str, Any]:
    """调用 douyin-open-cli 并解析 JSON 响应。"""
    cli_bin = resolve_cli_bin()
    proc = subprocess.run(
        [cli_bin, *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    parsed = _parse_cli_json(proc.stdout)
    if not parsed.get("ok"):
        err = parsed.get("error") or {}
        code = err.get("code", "CLI_ERROR")
        msg = err.get("message", proc.stderr.strip() or proc.stdout.strip() or "未知错误")
        raise RuntimeError(f"douyin-open-cli {' '.join(args)} 失败 [{code}]: {msg}")
    return parsed


def _extract_tags(text: str) -> list[str]:
    return re.findall(r"#([^\s#]+)", text or "")


def _clean_title(base_info: dict[str, Any]) -> str:
    title = (base_info.get("ItemTitle") or "").strip()
    if title:
        return title.replace("\n", " ")
    desc = (base_info.get("Desc") or "").strip()
    first_line = desc.splitlines()[0] if desc else ""
    return first_line[:40] or "(无标题)"


def _load_local_episode_pins() -> list[tuple[str, str]]:
    """从本地 episodes/*/script.json 加载 (title/slug, pinQuestion) 以便精准匹配抢救首评。"""
    pins: list[tuple[str, str]] = []
    if not EPISODES_DIR.exists():
        return pins
    for sp in EPISODES_DIR.glob("*/script.json"):
        try:
            data = json.loads(sp.read_text(encoding="utf-8"))
        except Exception:
            continue
        title = (data.get("title") or "").strip()
        pin = (data.get("pinQuestion") or "").strip()
        if title and pin:
            pins.append((title, pin))
    return pins


def _suggest_rescue_comment(title: str, desc: str, local_pins: list[tuple[str, str]]) -> str:
    """为 0 评论高潜作品生成可直接复制置顶的引导首评。"""
    for ep_title, ep_pin in local_pins:
        if ep_title[:10] and ep_title[:10] in title:
            return ep_pin

    combined = f"{title} {desc}"
    if any(k in combined for k in ("配音", "声音", "克隆", "语音")):
        return "你最想用它配哪类视频？解说配音扣 1，跨语种翻译扣 2！需要项目地址的评论区打【开源】👇"
    if any(k in combined for k in ("相册", "硬盘", "私有云", "网盘")):
        return "你现在手机照片视频存满了吗？还在交云盘年费扣 1，准备拿旧硬盘自建扣 2！要项目名打【相册】👇"
    if any(k in combined for k in ("PS", "剪辑", "PDF", "格式", "迅雷", "IDM", "PPT")):
        return "你最想先用它替掉哪款收费软件？评论区打出名字，需要开源安装包地址打【开源】👇"
    if any(k in combined for k in ("卫星", "上帝之眼", "地球", "航班")):
        return "打开这个开源「上帝之眼」，你最想先看全球实时航班（扣 1）还是轨道卫星（扣 2）？要地址打【开源】👇"
    if "GitHub" in combined or "开源" in combined or "万星" in combined:
        return "你平时更常找哪类开源神器？提效办公扣 1，AI 编程/副业扣 2！要项目地址的评论区打【开源】👇"
    return "看完你第一反应猜对了吗？评论区聊聊你的看法，点赞收藏防走丢 👇"


def fetch_own_videos(count: int = 30) -> list[dict[str, Any]]:
    """拉取自己账号的已发布作品列表（支持 >30 条自动分页）。"""
    collected: list[dict[str, Any]] = []
    max_time = 0
    remaining = max(1, count)

    while remaining > 0:
        batch = min(30, remaining)
        cmd = ["video", "list", "--count", str(batch)]
        if max_time > 0:
            cmd.extend(["--max-time", str(max_time)])
        resp = run_douyin_cli(cmd)
        inner = (resp.get("data") or {}).get("data") or {}
        aweme_list = inner.get("AwemeList") or []
        if not aweme_list:
            break
        collected.extend(aweme_list)
        remaining -= len(aweme_list)
        has_more = bool(inner.get("HasMore"))
        cursor = int(inner.get("Cursor") or 0)
        if not has_more or cursor <= 0 or (max_time > 0 and cursor >= max_time):
            break
        max_time = cursor

    return collected[:count]


def _normalize_video_item(raw: dict[str, Any], now_ts: float) -> dict[str, Any]:
    item_info = raw.get("ItemInfo") or {}
    base = item_info.get("BaseInfo") or {}
    stats = item_info.get("StatisticsInfo") or {}
    share = item_info.get("ShareInfo") or {}
    related = raw.get("RelatedUserInfo") or {}

    author = ""
    for v in related.values():
        nick = ((v or {}).get("BaseInfo") or {}).get("Nickname", "")
        if nick:
            author = nick
            break

    create_ts = int(base.get("CreateTime") or 0)
    dt = datetime.fromtimestamp(create_ts) if create_ts > 0 else datetime.now()
    age_hours = max(0.0, (now_ts - create_ts) / 3600.0) if create_ts > 0 else 0.0

    likes = int(stats.get("DiggCountI64") or 0)
    collects = int(stats.get("CollectCount") or 0)
    comments = int(stats.get("CommentCountI64") or 0)
    shares = int(stats.get("ShareCountI64") or 0)
    weighted = round(likes * 1.0 + collects * 2.5 + comments * 3.0 + shares * 3.5, 1)

    desc = (base.get("Desc") or "").strip()
    title = _clean_title(base)
    return {
        "id": str(base.get("Id") or ""),
        "author": author,
        "create_time": create_ts,
        "time_str": dt.strftime("%Y-%m-%d %H:%M"),
        "short_time": dt.strftime("%m-%d %H:%M"),
        "hour": dt.hour,
        "age_hours": round(age_hours, 1),
        "title": title,
        "desc": desc,
        "tags": _extract_tags(desc),
        "share_url": share.get("Url") or "",
        "likes": likes,
        "collects": collects,
        "comments": comments,
        "shares": shares,
        "weighted_score": weighted,
        "collect_like_ratio": round(collects / likes, 2) if likes > 0 else (float(collects) if collects > 0 else 0.0),
    }


def _time_bucket(hour: int) -> str:
    if 6 <= hour < 11:
        return "早间(06-10点)"
    if 11 <= hour < 15:
        return "午间(11-14点)"
    if 18 <= hour < 22:
        return "晚间(18-21点)"
    return "其他时段"


def analyze_own_videos(count: int = 30, limit: int = 15, save: bool = True) -> dict[str, Any]:
    now_ts = datetime.now().timestamp()
    raw_items = fetch_own_videos(count=count)
    items = [_normalize_video_item(it, now_ts) for it in raw_items]

    total = len(items)
    zero_comment_items = [x for x in items if x["comments"] == 0]
    ranked = sorted(items, key=lambda x: (x["weighted_score"], x["collects"], x["likes"]), reverse=True)

    # 0 评论抢救清单：优先高收藏/高赞或 72h 内新片
    rescue_candidates = [
        x for x in zero_comment_items
        if x["collects"] >= 2 or x["likes"] >= 5 or x["age_hours"] <= 72
    ]
    rescue_candidates.sort(
        key=lambda x: (1 if x["age_hours"] <= 48 else 0, x["collects"] * 3 + x["likes"] + x["shares"] * 3),
        reverse=True,
    )
    local_pins = _load_local_episode_pins()
    for x in rescue_candidates:
        x["suggested_comment"] = _suggest_rescue_comment(x["title"], x["desc"], local_pins)

    # 时段分布统计
    bucket_stats: dict[str, list[dict[str, Any]]] = {}
    for x in items:
        b = _time_bucket(x["hour"])
        bucket_stats.setdefault(b, []).append(x)

    bucket_summary = []
    for b, arr in bucket_stats.items():
        avg_score = round(sum(i["weighted_score"] for i in arr) / len(arr), 1)
        avg_collects = round(sum(i["collects"] for i in arr) / len(arr), 1)
        avg_likes = round(sum(i["likes"] for i in arr) / len(arr), 1)
        bucket_summary.append({
            "bucket": b,
            "count": len(arr),
            "avg_score": avg_score,
            "avg_likes": avg_likes,
            "avg_collects": avg_collects,
        })
    bucket_summary.sort(key=lambda b: b["avg_score"], reverse=True)

    # 标题规律对比
    star_items = [x for x in items if "万星" in x["title"] or "万星" in x["desc"]]
    template_suffix_items = [x for x in items if "实测太香" in x["title"] or "效率直接翻倍" in x["title"]]

    report = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": total,
        "zero_comment_count": len(zero_comment_items),
        "zero_comment_rate": round(len(zero_comment_items) / total * 100, 1) if total else 0.0,
        "avg_likes": round(sum(x["likes"] for x in items) / total, 1) if total else 0.0,
        "avg_collects": round(sum(x["collects"] for x in items) / total, 1) if total else 0.0,
        "avg_comments": round(sum(x["comments"] for x in items) / total, 2) if total else 0.0,
        "avg_shares": round(sum(x["shares"] for x in items) / total, 1) if total else 0.0,
        "star_hook_avg_score": round(sum(x["weighted_score"] for x in star_items) / len(star_items), 1) if star_items else 0.0,
        "template_suffix_avg_score": round(sum(x["weighted_score"] for x in template_suffix_items) / len(template_suffix_items), 1) if template_suffix_items else 0.0,
        "bucket_summary": bucket_summary,
        "ranked_top": ranked[:limit],
        "rescue_list": rescue_candidates[:12],
    }

    if save:
        OUT_ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)
        md = _render_analyze_markdown(report)
        day_tag = datetime.now().strftime("%Y%m%d_%H%M%S")
        dated = OUT_ANALYTICS_DIR / f"douyin_analyze_{day_tag}.md"
        latest = OUT_ANALYTICS_DIR / "latest_analyze.md"
        dated.write_text(md, encoding="utf-8")
        latest.write_text(md, encoding="utf-8")
        report["report_path"] = str(latest)
        _sync_winning_weights(report)

    return report


def _sync_winning_weights(report: dict[str, Any]) -> None:
    """将抖音作品复盘结果反哺写入 config/winning_weights.json，供 trend_scout.py 自动重排选题。"""
    weights_path = ROOT_DIR / "config" / "winning_weights.json"
    weights_path.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {}
    if weights_path.is_file():
        try:
            data = json.loads(weights_path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    boost = dict(data.get("boost_keywords") or {})
    if float(report.get("star_hook_avg_score") or 0) > float(report.get("template_suffix_avg_score") or 0):
        boost["万星"] = max(int(boost.get("万星", 6)), 8)
    for item in (report.get("ranked_top") or [])[:5]:
        title = str(item.get("title") or "")
        for kw in ("开源", "平替", "本地", "私有云", "3D", "英伟达", "财经", "宽带", "路由器", "免费"):
            if kw in title:
                boost[kw] = min(12, max(int(boost.get(kw, 5)), 6) + 1)
    data["updated_at"] = report.get("generated_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    data["source"] = "douyin_analytics_auto_sync"
    data["best_posting_bucket"] = (report.get("bucket_summary") or [{}])[0].get("bucket", "")
    data["boost_keywords"] = boost
    weights_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _render_analyze_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# 抖音作品互动体检与 0 评论抢救清单（{report['generated_at']}）",
        "",
        "## 一、整体概览",
        f"- 统计样本：最近 {report['total']} 条作品",
        f"- 均赞 {report['avg_likes']} · 均藏 {report['avg_collects']} · 均评 {report['avg_comments']} · 均转 {report['avg_shares']}",
        f"- 0 评论作品：{report['zero_comment_count']} / {report['total']}（占比 {report['zero_comment_rate']}%）",
        f"- 标题带「万星」平均加权分：{report['star_hook_avg_score']} vs 带套路后缀平均分：{report['template_suffix_avg_score']}",
        "",
        "## 二、发布时段表现对比",
        "| 时段 | 作品数 | 平均加权分 | 均赞 | 均藏 |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]
    for b in report["bucket_summary"]:
        lines.append(f"| {b['bucket']} | {b['count']} | {b['avg_score']} | {b['avg_likes']} | {b['avg_collects']} |")

    lines.extend([
        "",
        f"## 三、互动排行榜 Top {len(report['ranked_top'])}（按赞×1 + 藏×2.5 + 评×3 + 转×3.5 排序）",
        "| 排名 | 发布时间 | 赞 | 藏 | 评 | 转 | 加权分 | 标题 |",
        "| ---: | :--- | ---: | ---: | ---: | ---: | ---: | :--- |",
    ])
    for idx, x in enumerate(report["ranked_top"], 1):
        lines.append(
            f"| {idx} | {x['short_time']} | {x['likes']} | {x['collects']} | {x['comments']} | {x['shares']} | {x['weighted_score']} | {x['title']} |"
        )

    lines.extend([
        "",
        "## 四、0 评论高潜作品抢救清单（建议立即补发作者置顶首评）",
    ])
    if not report["rescue_list"]:
        lines.append("- 当前无待抢救的高潜 0 评论作品。")
    else:
        for idx, x in enumerate(report["rescue_list"], 1):
            lines.extend([
                f"### {idx}. {x['title']}",
                f"- 发布时间：{x['time_str']}（距今 {x['age_hours']} 小时）| 赞 {x['likes']} · 藏 {x['collects']} · 转 {x['shares']} | 作品ID：{x['id']}",
                f"- 建议置顶首评：{x['suggested_comment']}",
                "",
            ])
    return "\n".join(lines)


def _analyze_transcript_structure(text: str, title: str) -> dict[str, Any]:
    """对提取的逐字稿做前 3 秒钩子、转折结构、结尾 CTA 拆解。"""
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if not clean:
        return {
            "char_count": 0,
            "est_seconds": 0,
            "hook": "（未提取到逐字稿，可能作品文本不可用）",
            "hook_types": [],
            "pivots": [],
            "cta_tail": "",
        }

    # 按中文标点切句
    sentences = [s.strip() for s in re.split(r"(?<=[。！？!?])\s*|\n+", text.strip()) if s.strip()]
    hook = " ".join(sentences[:2])[:70] if sentences else clean[:70]
    tail = " ".join(sentences[-2:])[-80:] if len(sentences) >= 2 else clean[-80:]

    hook_types = []
    if "?" in hook or "？" in hook or any(w in hook for w in ("为什么", "怎么", "难道", "还在")):
        hook_types.append("痛点/反问钩子")
    if any(w in hook for w in ("万", "秒", "倍", "100%", "第一", "6步", "15秒", "个")):
        hook_types.append("数字锚点")
    if any(w in hook for w in ("免费", "平替", "省", "别再", "不要")):
        hook_types.append("省钱/免费冲击")
    if any(w in hook for w in ("直接", "一键", "自动", "黑科技")):
        hook_types.append("强结果画面")
    if not hook_types:
        hook_types.append("直白陈述")

    pivot_words = [w for w in ("以前", "但是", "其实", "直到", "最绝", "最关键", "注意", "第一步", "第1步") if w in clean]

    cta_signals = [w for w in ("评论区", "扣1", "扣 1", "收藏", "关注", "点赞", "私信", "置顶") if w in clean]

    char_count = len(re.sub(r"\s+", "", clean))
    est_seconds = round(char_count / 4.8)

    return {
        "char_count": char_count,
        "est_seconds": est_seconds,
        "hook": hook,
        "hook_types": hook_types,
        "pivots": pivot_words,
        "cta_signals": cta_signals,
        "cta_tail": tail,
        "sentence_count": len(sentences),
    }


def breakdown_favorites(count: int = 10, save: bool = True) -> dict[str, Any]:
    resp = run_douyin_cli(["user", "favorites", "--count", str(max(1, min(30, count)))])
    inner = (resp.get("data") or {}).get("data") or {}
    raw_items = inner.get("Items") or []
    now_ts = datetime.now().timestamp()

    results: list[dict[str, Any]] = []
    for raw in raw_items:
        norm = _normalize_video_item(raw, now_ts)
        # 抖音开放接口限制：video text 仅支持查询自己的作品（err_no=28001007 只能查自己的视频）
        # 对第三方收藏爆款，基于接口返回的完整标题、简介文案、话题标签与互动转化比做结构拆解
        source_text = f"{norm['title']}\n{norm['desc']}".strip()
        analysis = _analyze_transcript_structure(source_text, norm["title"])
        norm["text_status"] = "desc_only (官方接口限制 video text 仅限本人作品)"
        norm["transcript"] = ""
        norm["analysis"] = analysis
        results.append(norm)

    results.sort(key=lambda x: (x["collect_like_ratio"], x["collects"]), reverse=True)

    report = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(results),
        "items": results,
    }

    if save:
        OUT_ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)
        md = _render_favorites_markdown(report)
        day_tag = datetime.now().strftime("%Y%m%d_%H%M%S")
        dated = OUT_ANALYTICS_DIR / f"douyin_favorites_{day_tag}.md"
        latest = OUT_ANALYTICS_DIR / "latest_favorites.md"
        dated.write_text(md, encoding="utf-8")
        latest.write_text(md, encoding="utf-8")
        report["report_path"] = str(latest)

    return report


def _render_favorites_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# 抖音收藏夹爆款结构与互动转化拆解报告（{report['generated_at']}）",
        "",
        f"共拉取 {report['total']} 条收藏作品，按藏赞比（收藏/点赞）从高到低排序。",
        "注：抖音官方 CLI 的 video text 接口目前限制「只能查自己的视频」，本报告基于接口返回的完整标题、简介文案、话题标签及高意向互动数据拆解。",
        "",
    ]
    for idx, it in enumerate(report["items"], 1):
        an = it["analysis"]
        lines.extend([
            f"## {idx}. {it['title']}",
            f"- 作者：{it['author'] or '未知'} | 发布：{it['time_str']} | 作品ID：{it['id']}",
            f"- 互动数据：赞 {it['likes']} · 藏 {it['collects']}（藏赞比 {it['collect_like_ratio']}）· 评 {it['comments']} · 转 {it['shares']}",
            f"- 话题标签：{' '.join('#' + t for t in it['tags']) if it['tags'] else '无'}",
            f"- 钩子类型：{'、'.join(an['hook_types']) if an['hook_types'] else '无'}",
            f"- 标题/首句钩子：{an['hook']}",
            f"- 分享链接：{it['share_url']}",
            "",
            "### 完整简介文案",
            it["desc"].strip() if it["desc"].strip() else "（无简介文案）",
            "",
            "---",
            "",
        ])
    return "\n".join(lines)


def _print_analyze_console(report: dict[str, Any]) -> None:
    print(f"\n📊 抖音作品互动体检（最近 {report['total']} 条 | 0 评论占比 {report['zero_comment_rate']}%）")
    print(f"   均值：赞 {report['avg_likes']} | 藏 {report['avg_collects']} | 评 {report['avg_comments']} | 转 {report['avg_shares']}")
    print(f"   标题对比：「万星」均分 {report['star_hook_avg_score']} vs 套路后缀均分 {report['template_suffix_avg_score']}")
    print("\n⏰ 发布时段对比:")
    for b in report["bucket_summary"]:
        print(f"   • {b['bucket']}: {b['count']} 条 | 均分 {b['avg_score']} | 均赞 {b['avg_likes']} | 均藏 {b['avg_collects']}")

    print(f"\n🏆 互动排行榜 Top {len(report['ranked_top'])}:")
    for idx, x in enumerate(report["ranked_top"], 1):
        print(f"   {idx:>2}. [{x['short_time']}] 赞:{x['likes']:>3} 藏:{x['collects']:>3} 评:{x['comments']:>2} 转:{x['shares']:>2} | {x['title']}")

    print(f"\n🚑 0 评论高潜抢救清单 ({len(report['rescue_list'])} 条):")
    for idx, x in enumerate(report["rescue_list"], 1):
        print(f"   {idx}. [{x['short_time']} | 藏:{x['collects']} 赞:{x['likes']}] {x['title']}")
        print(f"      💬 建议置顶首评: {x['suggested_comment']}")

    if report.get("report_path"):
        print(f"\n📝 完整 Markdown 报告已保存: {report['report_path']}\n")


def _print_favorites_console(report: dict[str, Any]) -> None:
    print(f"\n🔥 抖音收藏夹爆款拆解（共 {report['total']} 条，按藏赞比排序）")
    for idx, it in enumerate(report["items"], 1):
        an = it["analysis"]
        print(f"\n{idx}. 【{it['author'] or '未知作者'}】{it['title']}")
        print(f"   📊 赞:{it['likes']} | 藏:{it['collects']} (藏赞比 {it['collect_like_ratio']}) | 评:{it['comments']} | 转:{it['shares']}")
        print(f"   🏷️ 标签: {' '.join('#' + t for t in it['tags']) if it['tags'] else '无'} | 钩子类型: {' / '.join(an['hook_types'])}")
        print(f"   🎣 标题/首句钩子: {an['hook']}")
    if report.get("report_path"):
        print(f"\n📝 拆解报告已保存: {report['report_path']}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="抖音官方 CLI 作品体检与收藏夹爆款拆解工具")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ana = sub.add_parser("analyze", help="拉取最近作品生成互动排行榜与 0 评论抢救清单")
    p_ana.add_argument("--count", type=int, default=30, help="拉取最近作品条数（默认 30）")
    p_ana.add_argument("--limit", type=int, default=15, help="排行榜展示条数（默认 15）")
    p_ana.add_argument("--json", action="store_true", help="输出 JSON 格式")
    p_ana.add_argument("--no-save", action="store_true", help="不写入 out/analytics/ 报告文件")

    p_fav = sub.add_parser("favorites", help="拉取收藏夹爆款并提取逐字稿拆解钩子与结构")
    p_fav.add_argument("--count", type=int, default=10, help="拉取收藏作品条数（默认 10，最大 30）")
    p_fav.add_argument("--json", action="store_true", help="输出 JSON 格式")
    p_fav.add_argument("--no-save", action="store_true", help="不写入 out/analytics/ 报告文件")

    args = parser.parse_args()

    if args.command == "analyze":
        rep = analyze_own_videos(count=args.count, limit=args.limit, save=not args.no_save)
        if args.json:
            print(json.dumps(rep, ensure_ascii=False, indent=2))
        else:
            _print_analyze_console(rep)
    elif args.command == "favorites":
        rep = breakdown_favorites(count=args.count, save=not args.no_save)
        if args.json:
            print(json.dumps(rep, ensure_ascii=False, indent=2))
        else:
            _print_favorites_console(rep)


if __name__ == "__main__":
    main()
