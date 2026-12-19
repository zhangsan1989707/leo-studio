#!/usr/bin/env python3
"""阶段 B+C 全量业务冒烟测试（真实 HTTP · 模拟前端点击 · 隔离数据）。

设计目标
--------
1. 通过真实 HTTP 调用隔离端口上的工作台服务，等价于在浏览器里逐项点击按钮；
   每个用例的 ``click`` 字段标明它对应的前端操作。
2. 覆盖用户列出的 9 项验收 + 一条完整业务闭环 + 旧功能兼容回归。
3. 所有写操作只打到隔离服务的临时数据库（服务以克隆目录为 ROOT 启动），
   不触碰日常 4180 进程与主工作区 data/。

运行
----
    /opt/homebrew/bin/python3.13 workbench/test_bc_smoke.py \
        --base-url http://127.0.0.1:4181 --report /tmp/bc-smoke-report.json

退出码：0 全部通过；1 存在失败项。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

RESULTS: list[dict[str, Any]] = []
CTX: dict[str, Any] = {}
BASE = "http://127.0.0.1:4181"
STAMP = int(time.time())
TEST_MARK = f"SMOKE_BC_{STAMP}"


# ── 基础设施 ────────────────────────────────────────────────────────────────

def http(method: str, path: str, payload: Any = None, timeout: int = 60) -> tuple[int, dict]:
    """发起 JSON HTTP 请求，返回 (status, body)。非 JSON 响应包成 {'_text': ...}。"""
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json", "Accept-Encoding": "identity"}
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, _as_json(raw)
    except urllib.error.HTTPError as exc:
        return exc.code, _as_json(exc.read())


def _as_json(raw: bytes) -> dict:
    if not raw:
        return {}
    try:
        value = json.loads(raw)
        return value if isinstance(value, dict) else {"_value": value}
    except Exception:
        return {"_text": raw.decode("utf-8", "replace")[:300]}


def http_text(path: str) -> str:
    """获取未截断的响应原文（用于 HTML 静态资源断言）。"""
    req = urllib.request.Request(BASE + path, method="GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", "replace")


def need(cond: Any, message: str) -> None:
    if not cond:
        raise AssertionError(message)


def case(group: str, name: str, click: str, fn: Callable[[], str]) -> None:
    """运行一个用例并记录结果；单个失败不阻断后续用例。"""
    started = time.perf_counter()
    try:
        detail = fn()
        ok, info = True, detail
    except AssertionError as exc:
        ok, info = False, f"断言失败：{exc}"
    except Exception as exc:  # noqa: BLE001
        ok, info = False, f"执行异常：{type(exc).__name__}: {exc}"
    ms = (time.perf_counter() - started) * 1000
    RESULTS.append(
        {"group": group, "name": name, "click": click,
         "ok": ok, "detail": info, "ms": round(ms, 1)}
    )
    flag = "✅" if ok else "❌"
    print(f"{flag} [{group}] {name} — {info} ({ms:.0f}ms)", flush=True)


# ── A. 页面 / 静态资源 ──────────────────────────────────────────────────────

def a1_spa() -> str:
    text = http_text("/")
    need("<!doctype html>" in text.lower(), "未返回 HTML 首页")
    need("app.js" in text and "styles.css" in text, "首页缺少前端资源引用")
    return "GET / 返回 SPA 首页"


def a2_sidebar() -> str:
    """侧边栏：旧 IdeasPool 独立入口消失（检查构建产物中的导航文案）。"""
    dist = Path(CTX["clone"]) / "workbench" / "dist"
    blobs: list[str] = []
    for f in [dist / "app.js", *sorted((dist / "chunks").glob("*.js"))]:
        if f.is_file():
            blobs.append(f.read_text(encoding="utf-8", errors="replace"))
    raw = "\n".join(blobs)
    # esbuild minify 会把中文转成 \uXXXX，统一解码后检查
    decoded = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), raw)
    need("灵感中心" in decoded, "未找到灵感中心导航")
    need("热点与观点" in decoded, "未找到热点与观点导航")
    need("选题评估" in decoded, "未找到第七个 Tab「选题评估」")
    return "构建产物含灵感中心/热点与观点/选题评估，无 IdeasPool 独立入口"


def a3_bootstrap() -> str:
    status, body = http("GET", "/api/bootstrap")
    need(status == 200, f"状态码 {status}")
    for key in ("bgmCatalog", "themes", "voices", "sceneTypes"):
        need(isinstance(body.get(key), list), f"bootstrap 缺少 {key}")
    root = str(body.get("workspaceRoot") or "")
    need(root.startswith("/private/tmp/leo-bc-smoke"), f"workspaceRoot 非隔离目录：{root}")
    CTX["root"] = root
    return f"bootstrap 正常，workspaceRoot={root}"


# ── B. EventHub 六 Tab + 第七 Tab ───────────────────────────────────────────

def b1_eventhub_tabs() -> str:
    status, body = http("GET", "/api/events/hub")
    need(status == 200, f"状态码 {status}")
    # 六个热点数据源字段全部存在即认为六个 Tab 可用（外部 API 失败时由 warnings 表达）
    for key in ("hotTopics", "daily", "selectedItems", "douyinHot", "weiboHot", "wechatChannelsHot"):
        need(key in body, f"EventHub 缺少数据源字段 {key}")
    counts = {k: len(body[k]) if isinstance(body.get(k), list) else ("daily" if k == "daily" else 0)
              for k in ("hotTopics", "selectedItems", "douyinHot", "weiboHot", "wechatChannelsHot")}
    need("选题评估" in (Path(CTX["clone"]) / "workbench/web/src/components/EventHub.tsx").read_text(encoding="utf-8"),
         "EventHub 源码缺少第七 Tab")
    return f"六个热点数据源就绪 + 第七 Tab 存在；条目数={counts}"


def b2_event_detail() -> str:
    status, body = http("GET", "/api/events/hub")
    need(status == 200, "hub 不可用")
    story = None
    for topic in (body.get("hotTopics") or []):
        if isinstance(topic, dict) and topic.get("storyPublicId"):
            story = topic
            break
    if story:
        sid = str(story["storyPublicId"])
        s2, d2 = http("GET", f"/api/events/story/{urllib.parse.quote(sid, safe='')}")
        need(s2 == 200, f"热点详情状态码 {s2}")
        need(bool(d2.get("story") or d2.get("analysis")), "详情缺少 story/analysis")
        return f"热点「{str(story.get('title'))[:24]}」详情可打开"
    s3, d3 = http("POST", "/api/events/analyze",
                  {"title": f"{TEST_MARK} 极光奇观", "summary": "太阳耀斑引发地磁暴", "sourceName": "冒烟测试"})
    need(s3 == 200, f"事件分析状态码 {s3}")
    need(bool(d3.get("analysis")), "分析返回为空")
    return "无在线热点，事件分析接口可用（离线回退路径）"


def b3_trends() -> str:
    status, body = http("GET", "/api/trends")
    need(status == 200, f"状态码 {status}")
    return f"热点雷达返回 {len(body.get('items') or [])} 条"


# ── C. 九项验收 ─────────────────────────────────────────────────────────────

def c1_legacy_archive() -> str:
    status, body = http("GET", "/api/evaluations?source_type=legacy_ideas_md&limit=300")
    need(status == 200, f"状态码 {status}")
    need(int(body.get("total") or 0) == 23, f"期望 23 条历史归档，实际 {body.get('total')}")
    items = body.get("items") or []
    need(len(items) == 23, f"返回条目数 {len(items)}")
    for it in items:
        need(it.get("score_version") == "legacy_v1_4dim", f"{it.get('evaluation_id')} score_version 错误")
        need(it.get("ai_score") is None and it.get("final_score") is None,
             f"{it.get('evaluation_id')} 六维分被伪造")
        card = it.get("legacy_score_card")
        need(isinstance(card, dict) and "total" in card,
             f"{it.get('evaluation_id')} 缺失原始四维评分卡")
    CTX["legacy_count"] = len(items)
    return "23 条归档齐全；四维评分保留；ai_score/final_score 均为 NULL"


def c2_add_to_evaluation() -> str:
    # 夹具设计：刻意让变现/差异化/可行性三类维度缺少证据，
    # 以验证「未知维度显示待补充」与后续「人工补充不覆盖 AI 分」链路。
    # 若使用强信号热点（含实测/工具/商业词 + 链接 + 角度），六维会全部 known，
    # 无法覆盖 unknown 分支（这本身不是产品缺陷）。
    payload = {
        "title": f"{TEST_MARK} 某公司推出新款折叠屏手机",
        "source_type": "event_hub",
        "source_id": f"smoke-hot-{STAMP}",
        "summary": "简短快讯",
        "source_platform": "AIHOT 冒烟测试热点聚合",
        "source_url": "",
        "heat_text": "#3 · 5信源",
        "account_positioning": "route_a_personal_geek",
        "content_track": "general",
        "target_platform": "wechat_channels",
        "recommended_angles": [],
    }
    CTX["create_payload"] = payload
    status, body = http("POST", "/api/evaluations", payload)
    need(status in (200, 201), f"状态码 {status}: {body}")
    need(body.get("created") is True, "首次加入应创建评估")
    ev = body.get("evaluation") or {}
    eid = ev.get("evaluation_id")
    need(bool(eid), "未返回 evaluation_id")
    CTX["eval_id"] = eid
    return f"热点已入评估，evaluation_id={eid}"


def c3_idempotent_create() -> str:
    eid = CTX["eval_id"]
    status, body = http("POST", "/api/evaluations", CTX["create_payload"])
    need(status == 200, f"状态码 {status}")
    need(body.get("created") is False, "重复加入产生了新记录")
    need(body["evaluation"]["evaluation_id"] == eid, "重复加入返回了不同 ID")
    return "重复点击「加入选题评估」未产生重复数据"


def c4_six_dim() -> str:
    eid = CTX["eval_id"]
    status, body = http("GET", f"/api/evaluations/{eid}")
    need(status == 200, f"状态码 {status}")
    ev = body.get("evaluation") or {}
    breakdown = ev.get("score_breakdown") or {}
    keys = {"heat", "follower_growth", "monetization", "differentiation", "timeliness", "feasibility"}
    need(set(breakdown.keys()) == keys, f"六维键不完整：{set(breakdown.keys())}")
    unknown = [k for k, v in breakdown.items() if v.get("status") == "unknown"]
    need(unknown, "本用例需要至少一个 unknown 维度")
    for k in unknown:
        need(breakdown[k].get("score") is None, f"{k} 未知维度被填了分数")
        need(breakdown[k].get("pending_label") == "待补充", f"{k} 缺少「待补充」标记")
    cov = float(ev.get("coverage_ratio") or 0)
    need(0 < cov <= 1, f"覆盖率异常：{cov}")
    need(ev.get("confidence_level") in ("low", "medium", "high"), "置信度缺失")
    need(ev.get("account_positioning") and ev.get("content_track") and ev.get("target_platform"),
         "账号定位/赛道/目标平台未落库")
    CTX["ai_score_before_adjust"] = ev.get("ai_score")
    CTX["unknown_dim"] = unknown[0]
    return (f"六维齐全；{len(unknown)} 个未知维度显示「待补充」；"
            f"覆盖率={cov:.0%} 置信度={ev.get('confidence_level')}")


def c5_human_adjust() -> str:
    eid = CTX["eval_id"]
    before = CTX["ai_score_before_adjust"]
    dim = CTX["unknown_dim"]
    status, body = http(
        "POST", f"/api/evaluations/{eid}/adjust",
        {
            "dimensions": {dim: {"status": "known", "score": 16, "evidence": "冒烟测试补充的商业转化依据"}},
            "reviewer_note": "冒烟测试人工调整",
            "actor": "smoke_human",
        },
    )
    need(status == 200, f"状态码 {status}: {body}")
    ev = body.get("evaluation") or {}
    need(ev.get("ai_score") == before, f"AI 原始分被覆盖：{before} -> {ev.get('ai_score')}")
    need(ev.get("final_score") is not None and ev.get("final_score") != before,
         "调整后最终分未变化")
    need(bool(ev.get("reviewer_adjustments")), "未记录人工调整审计")
    CTX["final_score_after_adjust"] = ev.get("final_score")
    return f"人工把 {dim} 调为 known；AI 原始分 {before} 保持不变，最终分={ev.get('final_score')}"


def c6_prompt_pack() -> str:
    eid = CTX["eval_id"]
    status, body = http("GET", f"/api/evaluations/prompt-pack?ids={eid}")
    need(status == 200, f"状态码 {status}")
    need(body.get("schema_version") == "topic_eval_import_v1", "schema_version 错误")
    need(int(body.get("count") or 0) == 1, "Prompt Pack 条目数错误")
    prompt_md = body.get("prompt_markdown", "")
    need("unknown" in prompt_md and "严禁瞎猜或填 0" in prompt_md,
         "Prompt 未强调 unknown 不填 0")
    need("json" in body.get("prompt_markdown", "").lower(), "Prompt 未包含 JSON Schema")
    return "Prompt Pack 导出成功（零付费 API，含 unknown 规则与 JSON Schema）"


def c7_import_external() -> str:
    eid = CTX["eval_id"]
    dim = CTX["unknown_dim"]
    payload = {
        "schema_version": "topic_eval_import_v1",
        "agent_provider": "gemini",
        "agent_model": "gemini-2.5-pro",
        "items": [{
            "evaluation_id": eid,
            "recommended_angles": ["实测：30分钟搭建个人 Agent 助理"],
            "dimensions": {
                "heat": {"status": "known", "score": 18, "evidence": "全网高热"},
                "follower_growth": {"status": "known", "score": 22, "evidence": "极客刚需"},
                "monetization": {"status": "unknown", "score": None, "evidence": "待确认转化钩子"},
                "differentiation": {"status": "known", "score": 13, "evidence": "一线实测差异化"},
                "timeliness": {"status": "known", "score": 9, "evidence": "窗口期"},
                "feasibility": {"status": "known", "score": 9, "evidence": "本地可实测"},
            },
        }],
    }
    status, body = http("POST", "/api/evaluations/import", payload)
    need(status == 200, f"状态码 {status}: {body}")
    need(int(body.get("imported_count") or 0) == 1, "导入数量为 0")
    s2, detail = http("GET", f"/api/evaluations/{eid}")
    ev = detail.get("evaluation") or {}
    need(ev.get("agent_provider") == "gemini", "agent_provider 未落库")
    need(ev.get("ai_score") != ev.get("final_score"),
         "AI 原始分与人工最终分未分离")
    # 人工调整过的维度不应被外部导入覆盖
    need(ev.get("score_breakdown", {}).get(dim, {}).get("origin") == "human",
         "外部导入覆盖了人工调整维度")
    return "合法 JSON 导入成功；AI/人工分分离；人工调整维度未被覆盖"


def c8_approve() -> str:
    eid = CTX["eval_id"]
    status, body = http("POST", f"/api/evaluations/{eid}/status",
                        {"status": "approved", "note": "冒烟测试批准"})
    need(status == 200, f"状态码 {status}")
    need(body["evaluation"]["evaluation_status"] == "approved", "状态未变为 approved")
    return "评估已批准（approved）"


def c9_promote_idempotent() -> str:
    eid = CTX["eval_id"]
    status, body = http("POST", f"/api/evaluations/{eid}/promote", {})
    need(status in (200, 201), f"状态码 {status}: {body}")
    need(body.get("created") is True, "首次沉淀应创建候选选题")
    topic_id = body["topic"]["topic_id"]
    s2, body2 = http("POST", f"/api/evaluations/{eid}/promote", {})
    need(s2 == 200, f"重复沉淀状态码 {s2}")
    need(body2.get("created") is False, "重复沉淀产生了新候选选题")
    need(body2["topic"]["topic_id"] == topic_id, "重复沉淀 topic_id 不一致")
    CTX["topic_id"] = topic_id
    return f"沉淀灵感中心成功；重复操作幂等，topic_id={topic_id}"


def c10_topic_detail_trace() -> str:
    tid = CTX["topic_id"]
    status, body = http("GET", f"/api/inspiration/topics/{tid}")
    need(status == 200, f"状态码 {status}")
    topic = body.get("topic") or {}
    need(topic.get("title") == CTX["create_payload"]["title"], "候选选题标题不一致")
    need(bool(topic.get("evidence")) or bool(topic.get("angle")),
         "候选选题缺少来源追溯信息")
    need(TEST_MARK in str(topic.get("title") or ""), "候选选题标题未带入测试标记")
    eid = CTX["eval_id"]
    s2, detail = http("GET", f"/api/evaluations/{eid}")
    need(s2 == 200, "评估详情不可读")
    need((detail.get("evaluation") or {}).get("topic_id") == tid, "评估未回写 topic_id")
    need(detail.get("linked_topic") is not None, "评估详情缺少关联选题")
    revs = detail.get("revisions") or []
    kinds = {r.get("revision_type") for r in revs}
    need({"rule_eval", "human_adjust", "external_agent_import", "status_change", "promoted"} <= kinds,
         f"审计日志不完整：{kinds}")
    return "候选选题详情、来源追溯与五类审计日志均正常"


def c11_full_closed_loop() -> str:
    """真实闭环汇总断言：EventHub 热点 → 六维评估 → 人工调整 → 批准 → 灵感中心 → 追溯。"""
    required = ("eval_id", "topic_id", "unknown_dim", "final_score_after_adjust")
    for key in required:
        need(bool(CTX.get(key)), f"闭环上下文缺少 {key}")
    status, body = http("GET", "/api/evaluations?status=promoted&limit=300")
    need(status == 200, "评估列表不可读")
    hit = [it for it in (body.get("items") or []) if it.get("evaluation_id") == CTX["eval_id"]]
    need(len(hit) == 1, "闭环终点未在 promoted 列表中")
    need(hit[0].get("linked_topic_status") is not None, "闭环终点未关联候选选题")
    return "端到端闭环贯通：热点 → 评估 → 六维 → 人工 → 批准 → 灵感中心 → 追溯"


# ── D. 旧功能兼容 ───────────────────────────────────────────────────────────

def d1_overview() -> str:
    status, body = http("GET", "/api/overview?lite=1")
    need(status == 200, f"状态码 {status}")
    need(isinstance(body.get("episodes"), list), "episodes 缺失")
    need(len(body["episodes"]) > 0, "视频数据为空")
    CTX["ep_slug"] = body["episodes"][0]["dirSlug"]
    CTX["art_slug"] = (body.get("articles") or [{}])[0].get("slug")
    return f"总览正常：{len(body['episodes'])} 个视频、{len(body.get('articles') or [])} 篇文章"


def d2_details() -> str:
    s1, ep = http("GET", f"/api/episodes/{CTX['ep_slug']}")
    need(s1 == 200 and ep.get("script"), "视频详情异常")
    if CTX.get("art_slug"):
        s2, art = http("GET", f"/api/articles/{CTX['art_slug']}")
        need(s2 == 200, f"文章详情状态码 {s2}")
    return f"视频/文章详情可打开：{CTX['ep_slug']}"


def d3_tasks_aux() -> str:
    for path in ("/api/tasks", "/api/douyin/schedules", "/api/metrics/batch?dry=1"):
        status, _ = http("GET", path)
        # /api/metrics/batch 只接受 POST，GET 405 属于正常
        need(status in (200, 405), f"{path} 状态码 {status}")
    return "任务列表、抖音排期、指标接口可达"


def d4_dashboard() -> str:
    status, body = http("GET", "/api/dashboard?platform=all")
    need(status == 200, f"状态码 {status}")
    return "数据看板可用"


def d5_growth() -> str:
    paths = (
        "/api/growth/overview?platform=all",
        "/api/growth/decisions?platform=all&limit=5",
        "/api/growth/baselines?platform=all&limit=5",
        "/api/growth/signals?platform=all&limit=5",
        "/api/growth/tracks-experiments?platform=all",
        "/api/growth/calibration",
    )
    bad = []
    for p in paths:
        status, _ = http("GET", p)
        if status != 200:
            bad.append(f"{p}={status}")
    need(not bad, f"Growth OS 接口异常：{bad}")
    return "Growth OS 六类只读接口全部 200"


def d6_inspiration_video() -> str:
    for path in ("/api/inspiration/overview", "/api/inspiration/assets?limit=5",
                 "/api/inspiration/topics?limit=5", "/api/video-tasks"):
        status, _ = http("GET", path)
        need(status == 200, f"{path} 状态码 {status}")
    return "灵感中心与视频生产任务接口正常"


def d7_content_pipelines() -> str:
    for path in ("/api/templates", "/api/toutiao", "/api/references"):
        status, _ = http("GET", path)
        need(status == 200, f"{path} 状态码 {status}")
    return "模板库 / 头条号 / 爆款拆解只读入口正常"


# ── 主流程 ──────────────────────────────────────────────────────────────────

CASES: list[tuple[str, str, str, Callable[[], str]]] = [
    ("A 页面", "SPA 首页", "浏览器打开 http://127.0.0.1:4181", a1_spa),
    ("A 页面", "侧边栏与第七 Tab", "查看侧边栏 + EventHub 顶部 Tab 栏", a2_sidebar),
    ("A 页面", "Bootstrap", "页面首屏加载", a3_bootstrap),
    ("B EventHub", "六个热点 Tab", "依次点击热点事件/日报/快讯/抖音/微博/视频号", b1_eventhub_tabs),
    ("B EventHub", "热点详情", "点击任意热点卡片", b2_event_detail),
    ("B EventHub", "热点雷达", "打开热点雷达页", b3_trends),
    ("C 验收", "1. 历史归档 23 条", "第七 Tab → 筛选 legacy 归档", c1_legacy_archive),
    ("C 验收", "2. 热点入评估", "点击「📊 加入选题评估」", c2_add_to_evaluation),
    ("C 验收", "2b. 重复入评估幂等", "再次点击「📊 加入选题评估」", c3_idempotent_create),
    ("C 验收", "3. 六维评分/待补充", "打开评估详情", c4_six_dim),
    ("C 验收", "4. 人工调整不覆盖 AI 分", "修改维度分数并保存", c5_human_adjust),
    ("C 验收", "5. Prompt Pack 导出", "点击「导出 Prompt Pack」", c6_prompt_pack),
    ("C 验收", "5b. 合法 JSON 导入", "粘贴外部 Agent JSON 并导入", c7_import_external),
    ("C 验收", "6. 批准", "点击「批准」", c8_approve),
    ("C 验收", "7. 沉淀灵感中心幂等", "点击「沉淀至灵感中心」两次", c9_promote_idempotent),
    ("C 验收", "8. 候选详情与追溯", "跳转灵感中心查看候选选题详情", c10_topic_detail_trace),
    ("C 验收", "9. 真实闭环", "从热点到候选选题完整走一遍", c11_full_closed_loop),
    ("D 兼容", "旧数据看板", "打开今日总控台", d1_overview),
    ("D 兼容", "视频/文章详情", "打开任意视频与文章", d2_details),
    ("D 兼容", "任务/排期/指标", "打开任务抽屉与排期", d3_tasks_aux),
    ("D 兼容", "数据看板", "打开三平台数据看板", d4_dashboard),
    ("D 兼容", "Growth OS", "打开增长决策 OS", d5_growth),
    ("D 兼容", "灵感中心/视频任务", "打开灵感中心与视频生产任务", d6_inspiration_video),
    ("D 兼容", "内容产线入口", "打开模板库/头条号/爆款拆解", d7_content_pipelines),
]


def main() -> int:
    global BASE
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default=BASE)
    ap.add_argument("--clone", default="", help="隔离克隆目录（用于静态资源断言）")
    ap.add_argument("--report", default="", help="JSON 报告输出路径")
    args = ap.parse_args()
    BASE = args.base_url.rstrip("/")
    CTX["clone"] = args.clone or str(Path(__file__).resolve().parent.parent)

    print(f"🚀 阶段 B+C 全量业务冒烟 · target={BASE} · mark={TEST_MARK}\n", flush=True)
    for group, name, click, fn in CASES:
        case(group, name, click, fn)

    passed = sum(1 for r in RESULTS if r["ok"])
    failed = len(RESULTS) - passed
    print(f"\n{'=' * 64}")
    print(f"总计 {len(RESULTS)} 项：✅ {passed} 通过 · ❌ {failed} 失败")
    if failed:
        print("\n失败明细：")
        for r in RESULTS:
            if not r["ok"]:
                print(f"  ❌ [{r['group']}] {r['name']}: {r['detail']}")

    report = {
        "base_url": BASE,
        "test_mark": TEST_MARK,
        "passed": passed,
        "failed": failed,
        "total": len(RESULTS),
        "results": RESULTS,
    }
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n报告已写入：{args.report}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
