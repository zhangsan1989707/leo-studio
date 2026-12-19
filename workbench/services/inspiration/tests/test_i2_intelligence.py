"""Tests for Inspiration Hub I2 lean business-value AI analysis engine."""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from aiohttp import web
from aiohttp.test_utils import AioHTTPTestCase

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
WORKBENCH_DIR = REPO_ROOT / "workbench"
for p in (str(REPO_ROOT), str(WORKBENCH_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from workbench.services.inspiration.db import InspirationDB, apply_inspiration_migrations
from workbench.services.inspiration.repo.analysis import InspirationAnalysisRepo
from workbench.services.inspiration.repo.assets import InspirationAssetRepo
from workbench.services.inspiration.services.intelligence import (
    MockRuleAnalyzer,
    ProviderResult,
    analyze_asset,
    analyze_pending,
    export_batch_markdown_report,
    export_prompt_pack,
    import_external_analyses,
    resolve_gemini_model,
)
from workbench.services.inspiration.services.scanner import scan_inbox
from routes.inspiration import (
    INSPIRATION_DB_KEY,
    INSPIRATION_INBOX_DIR_KEY,
    setup_inspiration_routes,
)


def _age_file(path: Path, seconds_ago: float = 10.0) -> None:
    ts = time.time() - seconds_ago
    os.utime(path, (ts, ts))


class _BadSchemaProvider:
    provider_name = "bad_mock"
    model_name = "bad-v1"
    model_tier = "offline_rule"
    is_mock = True

    def analyze(self, *, prompt: str) -> ProviderResult:
        return ProviderResult(
            raw_text='{"value_assessment": {"verdict": "INVALID", "score": 2.0}}',
            provider=self.provider_name,
            model_name=self.model_name,
            model_tier=self.model_tier,
            is_mock=True,
        )


class TestInspirationHubI2(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="insp_i2_test_")
        self.root = Path(self._tmp.name)
        self.inbox = self.root / "inbox"
        self.inbox.mkdir()
        self.db_path = self.root / "data" / "inspiration" / "inspiration.sqlite3"
        self.db = InspirationDB(self.db_path)
        apply_inspiration_migrations(self.db)

        self.doc = self.inbox / "快速让公众号10万+的4个技巧.md"
        self.doc.write_text("# 快速让公众号10万+的4个技巧\n\n第一招：标题反差与痛点前置。\n", encoding="utf-8")
        _age_file(self.doc)
        scan_inbox(self.db, self.inbox, trigger_source="test")
        self.asset_id = InspirationAssetRepo(self.db).list_assets()["items"][0]["asset_id"]

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_01_configurable_gemini_models(self) -> None:
        with mock.patch.dict(
            os.environ,
            {
                "INSPIRATION_GEMINI_FLASH_MODEL": "custom-flash-model",
                "INSPIRATION_GEMINI_PRO_MODEL": "custom-pro-model",
            },
        ):
            self.assertEqual(resolve_gemini_model("flash"), "custom-flash-model")
            self.assertEqual(resolve_gemini_model("pro"), "custom-pro-model")
            self.assertEqual(resolve_gemini_model("flash", "explicit-override"), "explicit-override")

    def test_02_mock_labeled_honestly_and_schema_retry_preserves_history(self) -> None:
        # Bad schema fails cleanly, records invalid_schema run, increments retry_count
        with self.assertRaises(ValueError):
            analyze_asset(self.db, self.asset_id, provider=_BadSchemaProvider())

        asset_after_fail = InspirationAssetRepo(self.db).get_asset_detail(self.asset_id)["asset"]
        self.assertEqual(asset_after_fail["retry_count"], 1)
        self.assertEqual(asset_after_fail["ingest_status"], "extracted")

        # Retry with MockRuleAnalyzer succeeds and explicitly marks is_mock=1
        res = analyze_asset(self.db, self.asset_id, provider=MockRuleAnalyzer())
        self.assertTrue(res["is_mock"])
        self.assertEqual(res["provider"], "mock_rule")

        analysis = InspirationAnalysisRepo(self.db).get_asset_analysis(self.asset_id)
        assert analysis is not None
        self.assertEqual(len(analysis["runs"]), 2)
        statuses = {r["status"] for r in analysis["runs"]}
        self.assertEqual(statuses, {"invalid_schema", "succeeded"})
        self.assertTrue(all(i["origin_type"] == "mock_rule" for i in analysis["insights"]))

        # Human revision survives force_rerun
        with self.db.write_tx() as conn:
            InspirationAnalysisRepo(self.db).insert_insight(
                conn,
                insight_id="insg_human_keep",
                asset_id=self.asset_id,
                run_id=None,
                origin_type="human_revised",
                insight_kind="growth_opportunity",
                target_platform="wechat_mp",
                title="人工精修选题",
                body="不能被重跑覆盖",
            )

        analyze_asset(self.db, self.asset_id, provider=MockRuleAnalyzer(), force_rerun=True)
        after = InspirationAnalysisRepo(self.db).get_asset_analysis(self.asset_id)
        assert after is not None
        self.assertEqual(len(after["runs"]), 3)
        self.assertTrue(any(i["insight_id"] == "insg_human_keep" for i in after["insights"]))

        md = export_batch_markdown_report(self.db)
        self.assertIn("MOCK", md)
        self.assertIn("快速让公众号10万+的4个技巧.md", md)

    def test_03_analyze_pending_skips_already_analyzed(self) -> None:
        r1 = analyze_pending(self.db, provider=MockRuleAnalyzer())
        self.assertEqual(r1["succeeded"], 1)
        r2 = analyze_pending(self.db, provider=MockRuleAnalyzer())
        self.assertEqual(r2["total_targeted"], 0)

    def test_04_export_prompt_pack_and_idempotent_partial_import(self) -> None:
        pack = export_prompt_pack(self.db, limit=10, pack_id="pack_test_001")
        self.assertEqual(pack["batch_id"], "pack_test_001")
        self.assertEqual(pack["count"], 1)
        self.assertIn(self.asset_id, pack["markdown"])
        self.assertIn("insp_i2_business_v1", pack["markdown"])

        valid_analysis = {
            "schema_version": "insp_i2_business_v1",
            "summary": "高价值公众号方法论，可直接拆解成实操爆文。",
            "value_assessment": {
                "verdict": "WORTH_PRODUCING",
                "score": 0.91,
                "why": "直击涨粉痛点且可立即落地。",
            },
            "growth_opportunities": [
                {
                    "target_platform": "wechat_mp",
                    "topic_title": "同样写AI，为什么别人10万+你只有100阅读",
                    "expected_value": "涨粉",
                    "reason": "标题反差与痛点强。",
                }
            ],
            "viral_angles": [
                {
                    "target_platform": "wechat_mp",
                    "pain_point": "写得认真但没流量",
                    "conflict": "专业干货 vs 无人打开",
                    "emotion": "焦虑与好奇",
                    "title_ideas": ["标题A", "标题B"],
                    "opening_hook": "你缺的不是文笔，是前3秒的钩子。",
                }
            ],
            "reusable_assets": [
                {
                    "kind": "methodology",
                    "name": "反差标题法",
                    "content": "痛点 + 数字化反差 + 明确收益",
                }
            ],
            "action_recommendation": {
                "action": "produce_now",
                "reason": "可当天转化为选题。",
                "next_step": "套用到明天早间公众号选题。",
            },
            "risk_note": "发布前核验文中第三方案例数据。",
        }

        batch_payload = {
            "batch_id": "pack_test_001",
            "model_name": "gemini-desktop",
            "results": [
                {"asset_id": self.asset_id, "analysis": valid_analysis},
                {"asset_id": self.asset_id, "analysis": {"bad": True}},
                {"asset_id": "ins_unknown", "analysis": valid_analysis},
            ],
        }
        imp1 = import_external_analyses(self.db, batch_payload)
        self.assertEqual(imp1["status"], "partial")
        self.assertEqual(imp1["imported_count"], 1)
        self.assertEqual(imp1["failed_count"], 2)
        self.assertEqual(imp1["imported"][0]["provider"], "external_agent")
        self.assertEqual(imp1["imported"][0]["model_name"], "gemini-desktop")
        self.assertFalse(imp1["imported"][0]["is_mock"])

        # Re-importing exact same valid entry skips duplicate idempotently
        imp2 = import_external_analyses(
            self.db,
            {"batch_id": "pack_test_001", "model_name": "gemini-desktop", "results": [{"asset_id": self.asset_id, "analysis": valid_analysis}]},
        )
        self.assertEqual(imp2["status"], "succeeded")
        self.assertEqual(imp2["imported_count"], 0)
        self.assertEqual(imp2["skipped_duplicate_count"], 1)

        # Raw JSON retained in analysis runs
        detail = InspirationAnalysisRepo(self.db).get_asset_analysis(self.asset_id)
        assert detail is not None
        ok_run = [r for r in detail["runs"] if r["status"] == "succeeded"][0]
        self.assertEqual(ok_run["provider"], "external_agent")
        self.assertEqual(ok_run["is_mock"], 0)
        self.assertIn("同样写AI", ok_run["raw_output_json"])


class TestInspirationHubI2API(AioHTTPTestCase):
    async def get_application(self) -> web.Application:
        self._tmp = tempfile.TemporaryDirectory(prefix="insp_i2_api_")
        self.root = Path(self._tmp.name)
        self.inbox = self.root / "inbox"
        self.inbox.mkdir()
        f = self.inbox / "note.md"
        f.write_text("# 测试笔记\n核心方法：先做验证。\n", encoding="utf-8")
        _age_file(f)
        self.db_path = self.root / "data" / "inspiration" / "inspiration.sqlite3"
        self.db = InspirationDB(self.db_path)

        app = web.Application()
        app[INSPIRATION_DB_KEY] = self.db
        app[INSPIRATION_INBOX_DIR_KEY] = self.inbox
        setup_inspiration_routes(app)
        return app

    async def tearDownAsync(self) -> None:
        await super().tearDownAsync()
        self._tmp.cleanup()

    async def test_api_analyze_and_uninitialized_guard(self) -> None:
        r0 = await self.client.post("/api/inspiration/assets/ins_fake/analyze", json={"provider": "mock"})
        self.assertEqual(r0.status, 409)
        self.assertFalse(self.db_path.exists())

        apply_inspiration_migrations(self.db)
        scan_inbox(self.db, self.inbox, trigger_source="test")
        aid = InspirationAssetRepo(self.db).list_assets()["items"][0]["asset_id"]

        r_an = await self.client.post(f"/api/inspiration/assets/{aid}/analyze", json={"provider": "mock"})
        self.assertEqual(r_an.status, 200)
        d_an = await r_an.json()
        self.assertTrue(d_an["ok"])
        self.assertTrue(d_an["result"]["is_mock"])

        r_get = await self.client.get(f"/api/inspiration/assets/{aid}/analysis")
        self.assertEqual(r_get.status, 200)
        d_get = await r_get.json()
        self.assertEqual(len(d_get["runs"]), 1)
        self.assertGreaterEqual(len(d_get["insights"]), 1)

        # Export prompt pack API & import API
        r_pack = await self.client.get("/api/inspiration/prompt-pack?include_analyzed=1")
        self.assertEqual(r_pack.status, 200)
        d_pack = await r_pack.json()
        self.assertEqual(d_pack["count"], 1)
        self.assertIn(aid, d_pack["markdown"])

        r_imp = await self.client.post(
            "/api/inspiration/analysis/import",
            json={
                "batch_id": d_pack["batch_id"],
                "model_name": "claude-web",
                "results": [
                    {
                        "asset_id": aid,
                        "analysis": {
                            "summary": "测试外部导入分析",
                            "value_assessment": {"verdict": "REFERENCE_ONLY", "score": 0.7, "why": "测试"},
                            "growth_opportunities": [],
                            "viral_angles": [],
                            "reusable_assets": [],
                            "action_recommendation": {"action": "adapt_later", "reason": "测试", "next_step": "待用"},
                            "risk_note": "",
                        },
                    }
                ],
            },
        )
        self.assertEqual(r_imp.status, 200)
        d_imp = await r_imp.json()
        self.assertEqual(d_imp["import"]["imported_count"], 1)
        self.assertEqual(d_imp["import"]["imported"][0]["provider"], "external_agent")


if __name__ == "__main__":
    unittest.main()
