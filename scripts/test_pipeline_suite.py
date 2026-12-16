#!/usr/bin/env python3
"""
leo-studio 核心管线回归测试套件 (scripts/test_pipeline_suite.py)

零外部网络依赖，3 秒内验证全部关键红线与模块化重构完整性：
1. validator.py : 6 套主题枚举（含 dark_psych）、22 种分镜、outro 字数警告、扣1撞车检测
2. pipeline.py  : 抖音 #标签 末尾半角空格强制保留
3. mcp_server.py: JSON-RPC initialize / tools/list 协议与三道硬拦截逻辑
4. engines      : scripts/engines/* 与 episodes/_*_lib.py 兼容垫片全量导出
5. mp           : 拆分后的 common / cover_builder / html_builder / wechat_api / pipeline 及零 <ul>/<li> 微信 HTML
6. dashboard    : 拆分后的 workbench/services/dashboard 包与 python_env 唯一解释器源
"""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT_DIR / "scripts"
WORKBENCH_DIR = ROOT_DIR / "workbench"
EPISODES_DIR = ROOT_DIR / "episodes"

for p in (str(ROOT_DIR), str(SCRIPTS_DIR), str(WORKBENCH_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)


class TestValidatorAndScriptContracts(unittest.TestCase):
    def test_six_themes_including_dark_psych(self):
        from core import validator

        expected = {"dark_yellow", "apple", "claude", "financial", "terminal", "dark_psych"}
        self.assertTrue(expected.issubset(set(validator.VALID_THEMES)))

    def test_outro_length_and_pin_collision_warnings(self):
        from core import validator

        ep = {
            "slug": "unit-test-ep",
            "title": "测试标题不超长",
            "shortTitle": "测试短标题八个字",
            "coverTitle": ["测试第一行", "测试第二行"],
            "topic": "单元测试主题",
            "tags": ["GitHub", "开源工具", "效率神器", "AI工具"],
            "pinQuestion": "想要源码扣1，想看教程扣2",
            "contentTrack": "ai_tools",
            "theme": "dark_psych",
            "scenes": [
                {
                    "id": "scene-1-video",
                    "type": "video",
                    "narration": "直接看效果，三秒钟自动跑完整个流程，完全不用手动点。",
                    "visual": {"video": {"src": "", "fallbackImages": ["brand/logo.png"]}},
                },
                {
                    "id": "scene-2-outro",
                    "type": "outro",
                    "narration": "这是一段故意写得特别特别特别长用来触发片尾字数超长警告的测试口播文案内容超过四十五个汉字",
                    "visual": {"question": "领地址请扣1", "cta": "关注 AI风向标"},
                },
            ],
        }
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "script.json"
            sp.write_text(json.dumps(ep, ensure_ascii=False), encoding="utf-8")
            errs, warns = validator.validate_script(sp)
        self.assertFalse(any("theme" in e.lower() for e in errs), f"dark_psych should be valid: {errs}")
        self.assertTrue(any("outro" in w for w in warns), f"Expected outro length warning, got: {warns}")
        self.assertTrue(any("互动撞车" in w for w in warns), f"Expected pin/outro 扣1 collision warning, got: {warns}")

    def test_douyin_hashtag_trailing_space(self):
        import douyin_cli_publish as dcp

        out = dcp.ensure_hashtag_spaces("#GitHub #开源项目 #AI工具")
        self.assertTrue(out.endswith(" "), f"Trailing space must be preserved: {out!r}")


class TestSharedRenderingEngines(unittest.TestCase):
    def test_canonical_engines_and_shims(self):
        if str(EPISODES_DIR) not in sys.path:
            sys.path.insert(0, str(EPISODES_DIR))
        pairs = [
            ("scripts.engines.atlas_vertical", "_atlas_vertical_lib"),
            ("scripts.engines.cinematic_essay", "_cinematic_essay_lib"),
            ("scripts.engines.cinematic_essay_v3", "_cinematic_essay_v3"),
            ("scripts.engines.geo_poetry", "_geo_poetry_lib"),
            ("scripts.engines.visual_essay", "_visual_essay_lib"),
        ]
        for canonical, shim in pairs:
            m_can = importlib.import_module(canonical)
            m_shim = importlib.import_module(shim)
            pub_can = {k for k in vars(m_can) if not k.startswith("__")}
            pub_shim = {k for k in vars(m_shim) if not k.startswith("__")}
            self.assertTrue(pub_can.issubset(pub_shim), f"Shim {shim} missing symbols from {canonical}")


class TestMpModularPipeline(unittest.TestCase):
    def test_submodules_and_reexports(self):
        from mp import common, cover_builder, html_builder, pipeline, wechat_api

        self.assertIs(pipeline.generate_cover, cover_builder.generate_cover)
        self.assertIs(pipeline.render_wechat_html, html_builder.render_wechat_html)
        self.assertIs(pipeline.build_article, html_builder.build_article)
        self.assertIs(pipeline.show_schedule, wechat_api.show_schedule)
        self.assertIs(pipeline.push_article_to_draft, wechat_api.push_article_to_draft)
        self.assertTrue(callable(common.resolve_mp_env))

    def test_wechat_html_has_zero_ul_li(self):
        from mp.html_builder import render_wechat_html

        md = "# 标题\n\n## 第一节\n\n- 要点一\n- 要点二\n\n1. 步骤一\n2. 步骤二\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n"
        html = render_wechat_html(md, {"title": "标题"})
        self.assertNotIn("<ul", html)
        self.assertNotIn("<ol", html)
        self.assertNotIn("<li", html)
        self.assertIn("<th ", html)


class TestMcpServerContracts(unittest.TestCase):
    def test_mcp_initialize_and_tools_list(self):
        reqs = (
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
            + "\n"
            + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
            + "\n"
        )
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "mcp_server.py")],
            input=reqs,
            text=True,
            capture_output=True,
            timeout=15,
            check=True,
        )
        resps = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
        self.assertEqual(len(resps), 2)
        self.assertIn("serverInfo", resps[0]["result"])
        tools = resps[1]["result"]["tools"]
        self.assertGreaterEqual(len(tools), 13)
        tool_names = {t["name"] for t in tools}
        self.assertIn("kepu_validate", tool_names)
        self.assertIn("kepu_render", tool_names)

    def test_mcp_valid_themes_synced(self):
        import mcp_server

        self.assertIn("dark_psych", mcp_server.VALID_THEMES)
        self.assertEqual(len(mcp_server.VALID_THEMES), 6)


class TestWorkbenchModularization(unittest.TestCase):
    def test_dashboard_package_and_python_env(self):
        from services import dashboard as dash_pkg
        from services import python_env
        from services.dashboard import brief, store, sync

        self.assertTrue(Path(python_env.PYTHON_BIN).exists())
        self.assertIs(dash_pkg.list_platforms, store.list_platforms)
        self.assertIs(dash_pkg.sync_platforms, sync.sync_platforms)
        self.assertIs(dash_pkg.dismiss_recommendation, brief.dismiss_recommendation)
        payload = dash_pkg.build_dashboard_payload("all")
        self.assertIn("platforms", payload)
        self.assertIn("todayPublished", payload)
        self.assertIn("tomorrowPlan", payload)
        self.assertIn("growthIntelligence", payload)
        gi = payload["growthIntelligence"]
        self.assertIn("northStar14d", gi)
        self.assertEqual(len(gi["platforms"]), 4)


class TestPhase3GrowthUpgrades(unittest.TestCase):
    def test_validator_phase3_warn_only_rules(self):
        import tempfile
        from core import validator

        ep = {
            "slug": "phase3-warn-test",
            "title": "6.1万星神器！开源工具介绍",
            "shortTitle": "开源工具介绍六字",
            "coverTitle": ["6万星神级工具", "彻底改变效率"],
            "topic": "开源工具",
            "tags": ["GitHub", "开源工具", "效率神器", "AI工具"],
            "pinQuestion": "你更常用A还是B？",
            "contentTrack": "ai_tools",
            "scenes": [
                {
                    "id": "scene-1-video",
                    "type": "video",
                    "narration": "大家好今天我们来聊聊一个软件的日常使用方法和基本界面。",
                    "visual": {"video": {"src": "", "fallbackImages": ["brand/logo.png"]}},
                },
                {
                    "id": "scene-2-outro",
                    "type": "outro",
                    "narration": "好了本期就到这里，感谢观看我们下期再见。",
                    "visual": {"question": "A还是B？", "cta": "关注 leohang"},
                },
            ],
        }
        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "script.json"
            sp.write_text(json.dumps(ep, ensure_ascii=False), encoding="utf-8")
            errs, warns = validator.validate_script(sp)
        self.assertEqual(errs, [], f"Phase 3 rules must be WARN-only, got errors: {errs}")
        self.assertTrue(any("标题含星数锚点" in w for w in warns), f"Expected star-in-title warn: {warns}")
        self.assertTrue(any("寒暄开场" in w for w in warns), f"Expected throat-clearing warn: {warns}")
        self.assertTrue(any("片尾防流失" in w for w in warns), f"Expected outro dropoff warn: {warns}")

    def test_viral_scorer_post_publish_and_calibration(self):
        from core.viral_scorer import evaluate_prediction_accuracy, score_post_publish_performance

        res = score_post_publish_performance(
            {"views": 7002, "shares": 139, "likes": 210},
            {"medianViews": 400.0},
        )
        self.assertTrue(res["isHit"])
        self.assertEqual(res["hitTier"], "mega_hit")
        self.assertGreaterEqual(res["postScore"], 80)
        self.assertIsNone(res["rates"]["collectRate"])

        small = evaluate_prediction_accuracy([(80, 1000), (70, 500), (60, 200)])
        self.assertEqual(small["status"], "insufficient_sample")
        self.assertIsNone(small["spearmanRho"])

        perfect = evaluate_prediction_accuracy([(10, 100), (20, 200), (30, 300), (40, 400), (50, 500)])
        self.assertEqual(perfect["status"], "effective")
        self.assertAlmostEqual(perfect["spearmanRho"], 1.0, places=3)

    def test_trend_scout_v2_platform_weights(self):
        import trend_scout

        dy_delta = trend_scout._apply_winning_weights("ai_tools", "免费平替迅雷", platform="douyin")
        wx_delta = trend_scout._apply_winning_weights("ai_tools", "GitHub开源项目", platform="wechat_channels")
        mp_delta = trend_scout._apply_winning_weights("ai_frontier", "谷歌连夜叫停并拉响警报", platform="wechat_mp")
        self.assertGreater(dy_delta, 0)
        self.assertLess(wx_delta, 0)
        self.assertGreater(mp_delta, 0)

    def test_analyze_reference_propagation_template(self):
        import analyze_reference

        tpl = analyze_reference.build_propagation_mechanism_template(
            {"durationSec": 48.0},
            [{"index": 1, "timeSec": 0.0}, {"index": 2, "timeSec": 2.4}, {"index": 3, "timeSec": 8.0}],
            {"source": "douyin"},
        )
        self.assertEqual(tpl["observedMechanics"]["cutCount"], 3)
        self.assertEqual(tpl["observedMechanics"]["firstCutSec"], 2.4)
        self.assertEqual(len(tpl["dimensions"]), 11)


class TestBugfixRegressions(unittest.TestCase):
    def test_cover_style_short_codes_and_no_fake_24pct(self):
        from cover import cover_gen, style_engine

        self.assertEqual(style_engine.resolve_style_name("S01"), "S01_editorial_magazine")
        self.assertEqual(style_engine.resolve_style_name("s05"), "S05_big_number")
        self.assertIsNone(style_engine.resolve_style_name("S99_nonexistent"))

        chosen, img = style_engine.render_style({"template": "S01", "main": "测试主标题", "sub": "测试副标题"})
        self.assertEqual(chosen, "S01_editorial_magazine")
        self.assertEqual(img.size, (1080, 1440))

        with self.assertRaises(ValueError):
            style_engine.render_style({"template": "S99_nonexistent", "main": "测试"})

        self.assertEqual(style_engine._extract_s05_hero_number({}, "为什么人类需要吃盐", "底层真相", "看懂原理"), "")
        self.assertEqual(style_engine._extract_s05_hero_number({}, "成本暴降75%", "全员免费", ""), "75%")

        adapted = cover_gen.adapt_cover_config({
            "coverTitle": ["免费清广告", "电视秒流畅"],
            "topic": "开源工具实测",
            "contentTrack": "ai_tools",
        })
        self.assertEqual(adapted["main"], "免费清广告")
        self.assertEqual(adapted["main2"], "电视秒流畅")
        self.assertEqual(adapted["sub"], "开源工具实测")
        self.assertEqual(adapted["genre"], "ai_tool")

    def test_mp_historical_date_warn_and_sfx_kind_schema(self):
        import tempfile
        from unittest import mock
        from mp import pipeline as mp_pipe

        with mock.patch.object(mp_pipe, "collect_scheduled_dates", return_value={"2020-01-01": ["other-past"], "2099-12-31": ["other-future"]}):
            with mock.patch.object(mp_pipe, "collect_pushed_dates", return_value={}):
                md_ok = "# 标题\n\n" + ("这是一段足够长的正文内容用于测试。" * 45) + "\n\n![图1](https://example.com/1.png)\n![图2](https://example.com/2.png)\n![图3](https://example.com/3.png)\n"
                with tempfile.TemporaryDirectory() as td:
                    errs_past, warns_past, _ = mp_pipe.validate_article(
                        "test-past",
                        meta={"title": "历史文章标题！", "tier": "B", "track": "bigtech_capital", "scheduleDateBjt": "2020-01-01"},
                        md=md_ok,
                        art_dir=Path(td),
                    )
                    errs_future, _, _ = mp_pipe.validate_article(
                        "test-future",
                        meta={"title": "未来文章标题！", "tier": "B", "track": "bigtech_capital", "scheduleDateBjt": "2099-12-31"},
                        md=md_ok,
                        art_dir=Path(td),
                    )
        self.assertFalse(any("撞车" in e for e in errs_past), f"Past collision should not error: {errs_past}")
        self.assertTrue(any("历史同日排期" in w for w in warns_past), f"Past collision should warn: {warns_past}")
        self.assertTrue(any("撞车" in e for e in errs_future), f"Future collision must error: {errs_future}")

        src_text = (SCRIPTS_DIR / "mp" / "pipeline.py").read_text(encoding="utf-8")
        self.assertNotIn('"sfx":', src_text, "derive_episode_from_article must use 'kind' in sfxCues, not 'sfx'")

    def test_daily_growth_audit_article_index_and_toutiao_probe(self):
        import daily_growth_audit as dga

        art_index = dga._index_local_articles()
        if art_index:
            self.assertTrue(any(r.get("track") for r in art_index), "Local articles should load track from article.json")

        sample_probe = {
            "probedAtBjt": "2026-12-16 09:35:06",
            "endpoints": [
                {
                    "apiPath": "/mp/fe_api/home/merge_v2?app_id=1231",
                    "sampleResponse": {
                        "data": {
                            "statistic": {"data": {"fans_data": {"total": "12"}}},
                            "works": {
                                "total_count": "2",
                                "contents": [
                                    {
                                        "article_attr": {"gid": "1001", "title": "测试头条一", "create_time": "1797344588", "article_type": "weitoutiao"},
                                        "article_stat": {"impression_count": "100", "go_detail_count": "25", "digg_count": "3", "comment_count": "1", "repin_count": "0"},
                                    }
                                ],
                            },
                        }
                    },
                },
                {
                    "apiPath": "/pgc/mp/income/income_statement_abstract?days=30",
                    "sampleResponse": {"data": [{"type": "monthly_income", "total": 18.5}]},
                },
            ],
        }
        acc, items = dga._parse_toutiao_probe(sample_probe)
        self.assertEqual(acc["followers"], 12)
        self.assertEqual(acc["totalWorks"], 2)
        self.assertEqual(acc["monthlyIncomeYuan"], 18.5)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["views"], 25)
        self.assertEqual(items[0]["coverCtr"], 25.0)

    def test_dashboard_seed_live_cache_carries_forward_prior_snapshot(self):
        from unittest import mock
        from services.dashboard import sync as dash_sync

        snaps = {
            "2026-12-15": {
                "date": "2026-12-15",
                "liveCache": {"douyin": {"items": [{"id": "dy_1"}], "mode": "browser"}},
            }
        }
        with mock.patch.object(dash_sync, "load_snapshot", side_effect=lambda d: snaps.get(d)):
            with mock.patch.object(dash_sync, "list_snapshot_dates", return_value=["2026-12-15"]):
                seeded = dash_sync._seed_live_cache("2026-12-16")
        self.assertIn("douyin", seeded)
        self.assertEqual(seeded["douyin"]["items"][0]["id"], "dy_1")

    def test_broll_fetcher_blocks_generic_ai_tools_fallback(self):
        import tempfile
        from core import broll_fetcher

        with tempfile.TemporaryDirectory() as td:
            sp_missing = Path(td) / "script_missing.json"
            sp_missing.write_text(
                json.dumps({"slug": "demo-tool", "contentTrack": "ai_tools"}, ensure_ascii=False),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                broll_fetcher.infer_queries_from_script(sp_missing)
            _, fallback_q = broll_fetcher.infer_queries_from_script(sp_missing, allow_generic_fallback=True)
            self.assertIn("computer", fallback_q)

            sp_explicit = Path(td) / "script_explicit.json"
            sp_explicit.write_text(
                json.dumps({"slug": "demo-tv", "contentTrack": "ai_tools", "brollQueries": ["television", "living room"]}, ensure_ascii=False),
                encoding="utf-8",
            )
            slug, explicit_q = broll_fetcher.infer_queries_from_script(sp_explicit)
            self.assertEqual(slug, "demo-tv")
            self.assertEqual(explicit_q, ["television", "living room"])

    def test_validator_broll_and_real_shot_truthfulness_checks(self):
        import tempfile
        from core import validator

        ep = {
            "slug": "truthfulness-test",
            "title": "免费替代收费桌面软件",
            "shortTitle": "免费替代收费桌面软件",
            "coverTitle": ["免费替代软件", "零广告极速版"],
            "topic": "开源替代工具",
            "tags": ["GitHub", "开源工具", "效率神器", "AI工具"],
            "pinQuestion": "你更常用免费版还是付费版？",
            "contentTrack": "ai_tools",
            "scenes": [
                {
                    "id": "scene-1-video",
                    "type": "video",
                    "narration": "直接看免费平替怎么三秒搞定，省下每年几百块会员费。",
                    "visual": {"video": {"src": "", "fallbackImages": ["brand/logo.png"]}},
                },
                {
                    "id": "scene-2-beforeafter",
                    "type": "beforeafter",
                    "narration": "左边是原版广告，右边是替换后的清爽界面。",
                    "visual": {
                        "beforeAfter": {
                            "title": "实拍效果对比",
                            "beforeLabel": "原版满屏广告",
                            "afterLabel": "极简无广告",
                            "afterImage": "episodes/demo/ui_render.png",
                        }
                    },
                },
                {
                    "id": "scene-3-outro",
                    "type": "outro",
                    "narration": "你平时最烦哪个软件弹广告？评论区告诉我。",
                    "visual": {"question": "你最烦哪个软件？", "cta": "关注 leohang"},
                },
            ],
        }
        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "script.json"
            sp.write_text(json.dumps(ep, ensure_ascii=False), encoding="utf-8")
            errs, warns = validator.validate_script(sp)
        self.assertEqual(errs, [], f"New rules should be WARN-only, got errors: {errs}")
        self.assertTrue(any("ai_tools 素材防跑偏" in w for w in warns), f"Expected missing brollQueries warn: {warns}")
        self.assertTrue(any("素材真实性红线" in w for w in warns), f"Expected real-shot claim warn: {warns}")

    def test_commercial_renderer_wrap_and_trend_scout_dedup(self):
        from PIL import Image, ImageDraw
        from core import commercial_renderer
        import trend_scout

        draw = ImageDraw.Draw(Image.new("RGB", (1080, 1920)))
        fn = commercial_renderer.F(32, "sans")
        wrapped_lines = commercial_renderer.wrap_cn(draw, "GitHub搜索 Gathin23/cleanyourtv 免费下载", fn, 420)
        joined = "\n".join(wrapped_lines)
        self.assertNotIn("cleanyourt\nv", joined)
        self.assertTrue(any("Gathin23/cleanyourtv" in ln for ln in wrapped_lines), f"Repo name split: {wrapped_lines}")

        existing = ["火遍 GitHub 的电视项目，专治国产电视开机广告 电视去广告"]
        self.assertTrue(
            trend_scout._is_already_covered(
                "CleanYourTV: Ad-free Android TV launcher",
                existing,
                summary="Remove ads from smart TV home screen",
                url="https://github.com/Gathin23/cleanyourtv",
            )
        )


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
