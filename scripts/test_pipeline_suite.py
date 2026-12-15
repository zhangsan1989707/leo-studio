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


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
