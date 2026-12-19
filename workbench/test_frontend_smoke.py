#!/usr/bin/env python3
"""4180 正式工作台前端真实交互验收（Playwright 驱动系统 Chrome）。

原则
----
- 只读验收：真实点击导航、Tab、详情、面板与筛选器，但**不提交任何写操作**
  （不点「加入选题评估 / 批准 / 转入灵感中心 / 按新版六维重新评估 / 导入」的提交按钮）。
- 原因：正式库 topic_evaluations 仅 23 条 legacy 归档、无 V2 六维业务数据；
  且 topic_evaluation_revisions 为 append-only（DELETE 会触发 IntegrityError），
  一旦写入测试数据就无法完全清理，与「不污染正式数据库」冲突。
- 写操作类业务链路已由 test_bc_smoke.py 在隔离环境 24/24 覆盖。

运行
----
    /opt/homebrew/bin/python3.13 workbench/test_frontend_smoke.py \
        --base-url http://127.0.0.1:4180 \
        --screenshot-dir workbench/.run/frontend-smoke \
        --report workbench/.run/frontend-smoke-report.json
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any, Callable

from playwright.sync_api import sync_playwright

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
RESULTS: list[dict[str, Any]] = []
CTX: dict[str, Any] = {}


def need(cond: Any, message: str) -> None:
    if not cond:
        raise AssertionError(message)


def case(name: str, fn: Callable[[], str]) -> None:
    t0 = time.perf_counter()
    try:
        ok, info = True, fn()
    except AssertionError as exc:
        ok, info = False, f"断言失败：{exc}"
    except Exception as exc:  # noqa: BLE001
        ok, info = False, f"执行异常：{type(exc).__name__}: {exc}"
    ms = (time.perf_counter() - t0) * 1000
    RESULTS.append({"name": name, "ok": ok, "detail": info, "ms": round(ms, 1)})
    print(f"{'✅' if ok else '❌'} {name} — {info} ({ms:.0f}ms)", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:4180")
    ap.add_argument("--chrome", default=CHROME)
    ap.add_argument("--screenshot-dir", default="workbench/.run/frontend-smoke")
    ap.add_argument("--report", default="workbench/.run/frontend-smoke-report.json")
    args = ap.parse_args()
    shots = Path(args.screenshot_dir)
    shots.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=args.chrome, headless=True, args=["--no-sandbox", "--disable-gpu"]
        )
        pg = browser.new_page(viewport={"width": 1680, "height": 1000})
        errors: list[str] = []
        pg.on("pageerror", lambda e: errors.append(str(e)[:200]))
        CTX["pg"] = pg
        CTX["shots"] = shots

        def snap(name: str) -> None:
            pg.screenshot(path=str(shots / f"{name}.png"), full_page=False)

        def main_text() -> str:
            return pg.locator(".main-area").inner_text()

        pg.goto(args.base_url, wait_until="domcontentloaded", timeout=30000)
        pg.wait_for_timeout(2500)

        # 1. 侧边栏
        def f_sidebar() -> str:
            txt = pg.locator(".sidebar-nav").inner_text()
            need("💡 灵感中心" in txt and "🔥 热点与观点" in txt, "导航缺少灵感中心/热点与观点")
            need("IdeasPool" not in txt and "想法池" not in txt, "残留旧 IdeasPool 独立入口")
            return "侧边栏仅保留灵感中心 + 热点与观点，无旧 IdeasPool 入口"

        case("1. 侧边栏旧入口已移除", f_sidebar)
        snap("01-dashboard")

        # 打开 EventHub
        pg.get_by_role("button", name="🔥 热点与观点").click()
        pg.wait_for_timeout(3200)

        # 2. 六个热点 Tab 逐个真实点击
        tabs = ["热点事件 (10)", "今日日报 (13)", "精选快讯 (30)",
                "抖音热榜 (20)", "微博热搜 (20)", "视频号热点 (20)"]

        def f_tabs() -> str:
            seen = []
            for t in tabs:
                pg.get_by_role("button", name=t, exact=True).click()
                pg.wait_for_timeout(450)
                body = main_text()
                need("热点与观点" in body, f"{t} 切换后页面异常")
                seen.append(t.split(" (")[0])
            snap("02-eventhub-tabs")
            return "六个热点分类逐个点击正常：" + " / ".join(seen)

        case("2. EventHub 六个热点分类加载", f_tabs)

        # 3. 热点详情
        def f_detail() -> str:
            pg.get_by_role("button", name="热点事件 (10)", exact=True).click()
            pg.wait_for_timeout(600)
            title = "Google 发布 Gemini Helium，接替 Hydrogen"
            pg.get_by_text(title, exact=False).first.click()
            pg.wait_for_timeout(1800)
            body = main_text()
            need("讨论源" in body or "信源" in body, "热点详情未展示讨论源")
            need("📊 加入选题评估" in body, "缺少「加入选题评估」按钮")
            snap("03-hot-detail")
            return f"热点「{title[:16]}…」详情、讨论源与入评估按钮正常（未点击提交）"

        case("3. 热点详情展示", f_detail)

        # 4. 选题评估 Tab
        def f_eval_tab() -> str:
            pg.get_by_role("button", name="📊 选题评估").click()
            pg.wait_for_timeout(1600)
            body = main_text()
            for k in ("待评估", "高价值机会", "已批准待沉淀", "历史归档",
                      "🤖 外部 Agent 评估包 / 导入", "手动建评估", "按覆盖率排序"):
                need(k in body, f"选题评估 Tab 缺少 {k}")
            need("0 / 23" in body, "统计卡未显示 0 个活跃 / 23 条归档")
            snap("04-evaluation-tab")
            return "第七 Tab 正常：统计卡 0/23、筛选器、Agent 入口、排序控件齐全"

        case("4. 选题评估 Tab 正常显示", f_eval_tab)

        # 5. 历史归档列表 + 详情 + 来源追溯
        def f_archive() -> str:
            pg.get_by_role("button", name="历史归档 (23)").click()
            pg.wait_for_timeout(1600)
            body = main_text()
            need(body.count("历史四维") >= 20, f"归档列表条目不足：{body.count('历史四维')}")
            need("原样保留旧版四维评分" in body or "不伪造六维评分" in body,
                 "归档详情缺少「不伪造六维评分」说明")
            need("评分追溯记录" in body and "legacy_archive" in body,
                 "归档详情缺少审计/来源追溯记录")
            need("旧版总分" in body, "归档详情缺少旧四维评分卡")
            snap("05-archive-detail")
            return "23 条归档可见；详情保留旧四维评分 + 明确不伪造六维，评分追溯记录 (1) 完整"

        case("5. 历史归档、来源追溯与审计记录", f_archive)

        # 6. 六维评分卡 / 待补充（正式库无 V2 数据，验证 API 契约 + 前端空态）
        def f_sixdim() -> str:
            import urllib.request
            with urllib.request.urlopen(
                f"{args.base_url}/api/evaluations?source_type=legacy_ideas_md&limit=1", timeout=20
            ) as resp:
                item = json.load(resp)["items"][0]
            eid = item["evaluation_id"]
            with urllib.request.urlopen(f"{args.base_url}/api/evaluations/{eid}", timeout=20) as resp:
                detail = json.load(resp)
            ev = detail["evaluation"]
            bd = ev.get("score_breakdown") or {}
            if bd:
                unknown = [k for k, v in bd.items() if v.get("status") == "unknown"]
                need(all(v.get("pending_label") == "待补充" for v in
                         [bd[k] for k in unknown]), "未知维度缺少待补充标记")
                return f"六维 breakdown 就绪，{len(unknown)} 个未知维度标记待补充"
            need(item["score_version"] == "legacy_v1_4dim", "归档 score_version 异常")
            need(ev.get("ai_score") is None and ev.get("final_score") is None,
                 "归档被伪造六维分")
            return ("正式库仅 legacy 归档、无 V2 六维记录（设计如此）；"
                    "归档 breakdown 为空且 ai/final 均为 NULL，六维卡需新评估后才会出现")

        case("6. 六维评分卡与待补充契约", f_sixdim)

        # 7. 写操作按钮可用性（只检查存在与可点击，不提交）
        def f_write_controls() -> str:
            body = main_text()
            for label in ("按新版六维重新评估", "✅ 批准", "放弃", "🚀 转入灵感中心"):
                need(label in body, f"详情面板缺少 {label}")
            need(pg.get_by_role("button", name="✅ 批准").is_enabled(), "批准按钮不可点击")
            need(pg.get_by_role("button", name="🚀 转入灵感中心").is_enabled(),
                 "沉淀按钮不可点击")
            return "人工调整/批准/沉淀/重评控件存在且可交互（未提交写操作）"

        case("7. 人工调整与批准/沉淀控件", f_write_controls)

        # 8. 外部 Agent 面板（只读打开 + 导出内容检查）
        def f_agent_panel() -> str:
            pg.get_by_role("button", name="🤖 外部 Agent 评估包 / 导入").click()
            pg.wait_for_timeout(1800)
            body = pg.locator("body").inner_text()
            need("外部 Agent 深度评估" in body and "零付费 API" in body,
                 "外部 Agent 面板未打开")
            need("复制 Prompt Pack" in body and "校验并导入 JSON" in body,
                 "导出/导入控件缺失")
            snap("06-agent-panel")
            import urllib.request
            with urllib.request.urlopen(
                f"{args.base_url}/api/evaluations/prompt-pack?limit=1", timeout=20
            ) as resp:
                pack = json.load(resp)
            need("unknown" in pack.get("prompt_markdown", ""), "Prompt Pack 缺 unknown 规则")
            need(pack.get("schema_version") == "topic_eval_import_v1", "schema_version 异常")
            # 关闭面板：点击「关闭」（不触发任何写入）
            pg.get_by_role("button", name="关闭", exact=True).click()
            pg.wait_for_timeout(500)
            need(pg.get_by_role("button", name="关闭", exact=True).count() == 0,
                 "面板未关闭，遮罩会拦截后续点击")
            return "外部 Agent 面板可打开/关闭；Prompt Pack 导出（GET 只读）含 unknown 规则与 JSON Schema"

        case("8. 外部 Agent 评估包 / 导入面板", f_agent_panel)

        # 9. 灵感中心候选选题（只读浏览）
        def f_inspiration() -> str:
            pg.get_by_role("button", name="💡 灵感中心").click()
            pg.wait_for_timeout(2200)
            body = main_text()
            need("灵感" in body or "候选选题" in body, "灵感中心页面异常")
            snap("07-inspiration")
            return "灵感中心页面正常加载"

        case("9. 灵感中心页面", f_inspiration)

        # 10. 控制台错误
        def f_console() -> str:
            need(not errors, f"页面 JS 报错：{errors[:3]}")
            return "无 JS 运行时错误"

        case("10. 前端控制台", f_console)

        browser.close()

    passed = sum(1 for r in RESULTS if r["ok"])
    failed = len(RESULTS) - passed
    print(f"\n{'=' * 62}\n总计 {len(RESULTS)} 项：✅ {passed} 通过 · ❌ {failed} 失败")
    if failed:
        for r in RESULTS:
            if not r["ok"]:
                print(f"  ❌ {r['name']}: {r['detail']}")
    report = {"base_url": args.base_url, "passed": passed, "failed": failed,
              "total": len(RESULTS), "results": RESULTS}
    rp = Path(args.report)
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"报告：{rp} · 截图：{shots}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
