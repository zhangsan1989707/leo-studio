"""Regression tests for EventHub Topic Evaluations (Migration 0005 + 6-dim scoring + API)."""

from __future__ import annotations

import asyncio
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

ROOT_DIR = Path(__file__).resolve().parents[4]
WORKBENCH_DIR = ROOT_DIR / "workbench"
for p in (str(ROOT_DIR), str(WORKBENCH_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from routes.evaluations import setup_evaluation_routes  # noqa: E402
from routes.inspiration import INSPIRATION_DB_KEY, INSPIRATION_ROOT_KEY, setup_inspiration_routes  # noqa: E402
from scripts.migrate_ideas_pool import run_apply, run_dry_run, run_verify  # noqa: E402
from workbench.services.inspiration.db import InspirationDB, apply_inspiration_migrations  # noqa: E402
from workbench.services.inspiration.repo.evaluations import (  # noqa: E402
    IMPORT_SCHEMA_VERSION,
    TopicEvaluationRepo,
)
from workbench.services.inspiration.repo.topics import TopicRepo  # noqa: E402
from workbench.services.scoring import (  # noqa: E402
    evaluate_topic_6dim,
    recalculate_6dim_from_breakdown,
)


class TestTopicEvaluations(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "inspiration_test.sqlite3"
        self.db = InspirationDB(self.db_path)
        apply_inspiration_migrations(self.db)
        self.repo = TopicEvaluationRepo(self.db)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_6dim_known_unknown_math_and_coverage(self) -> None:
        # 仅 3 维 known：heat(16/20) + follower_growth(20/25) + timeliness(8/10) = 44 / 55 = 80.0
        calc = recalculate_6dim_from_breakdown(
            {
                "heat": {"status": "known", "score": 16, "evidence": "热榜第一"},
                "follower_growth": {"status": "known", "score": 20, "evidence": "强痛点"},
                "monetization": {"status": "unknown", "score": None, "evidence": "暂无转化路径"},
                "differentiation": {"status": "unknown", "score": None},
                "timeliness": {"status": "known", "score": 8, "evidence": "24h窗口"},
                "feasibility": {"status": "unknown", "score": None},
            }
        )
        self.assertEqual(calc["effective_weight"], 55.0)
        self.assertEqual(calc["raw_known_score"], 44.0)
        self.assertEqual(calc["score"], 80.0)
        self.assertEqual(calc["known_dim_count"], 3)
        self.assertAlmostEqual(calc["coverage_ratio"], 0.55, places=3)
        self.assertEqual(calc["confidence_level"], "medium")
        self.assertEqual(calc["breakdown"]["monetization"]["pending_label"], "待补充")
        self.assertIsNone(calc["breakdown"]["monetization"]["score"])

        # 全 unknown 时绝不伪造 0 分
        all_unknown = recalculate_6dim_from_breakdown({})
        self.assertIsNone(all_unknown["score"])
        self.assertEqual(all_unknown["known_dim_count"], 0)
        self.assertEqual(all_unknown["coverage_ratio"], 0.0)
        self.assertEqual(all_unknown["confidence_level"], "low")

    def test_local_rule_marks_missing_monetization_as_unknown(self) -> None:
        res = evaluate_topic_6dim(
            title="太阳耀斑引发极光奇观",
            summary="",
            source_type="manual",
            account_positioning="route_a_personal_geek",
            content_track="general",
            target_platform="wechat_channels",
        )
        self.assertEqual(res["breakdown"]["monetization"]["status"], "unknown")
        self.assertIsNone(res["breakdown"]["monetization"]["score"])
        self.assertEqual(res["breakdown"]["monetization"]["pending_label"], "待补充")
        self.assertEqual(res["account_positioning"], "route_a_personal_geek")

    def test_full_chain_eval_import_adjust_approve_promote_idempotent(self) -> None:
        # 1. EventHub 热点加入评估（幂等）
        first = self.repo.create_or_get_evaluation(
            title="Claude Code 开源 Agent 工作流实测：1人顶3人效率翻倍",
            source_type="event_hub",
            source_id="hot-999",
            summary="深度实测开源 MCP + Agent 自动化提效方案，适合个人极客受众。",
            source_platform="AIHOT 热点聚合",
            source_url="https://example.com/claude-code-mcp",
            heat_text="#1 · 8信源",
            account_positioning="route_a_personal_geek",
            content_track="coding_agent",
            target_platform="wechat_channels",
            recommended_angles=["实测对比：零成本开源工作流"],
        )
        self.assertTrue(first["created"])
        second = self.repo.create_or_get_evaluation(
            title="Claude Code 开源 Agent 工作流实测：1人顶3人效率翻倍",
            source_type="event_hub",
            source_id="hot-999",
        )
        self.assertFalse(second["created"])
        eval_id = first["evaluation"]["evaluation_id"]

        # 2. 导出零付费 API Prompt Pack
        pack = self.repo.export_prompt_pack(evaluation_ids=[eval_id])
        self.assertEqual(pack["count"], 1)
        self.assertIn(IMPORT_SCHEMA_VERSION, pack["prompt_markdown"])

        # 3. 外部 Agent JSON 导入（保留来源与 unknown 维度）
        imp = self.repo.import_external_analyses(
            {
                "schema_version": IMPORT_SCHEMA_VERSION,
                "agent_provider": "gemini",
                "agent_model": "gemini-2.5-pro",
                "items": [
                    {
                        "evaluation_id": eval_id,
                        "recommended_angles": ["实测：30分钟搭建个人 Agent 助理", "拆解：为什么不该买付费套壳"],
                        "dimensions": {
                            "heat": {"status": "known", "score": 18, "evidence": "全网高热"},
                            "follower_growth": {"status": "known", "score": 22, "evidence": "极客刚需"},
                            "monetization": {"status": "unknown", "score": None, "evidence": "待确认转化钩子"},
                            "differentiation": {"status": "known", "score": 13, "evidence": "一线实测差异化"},
                            "timeliness": {"status": "known", "score": 9, "evidence": "窗口期"},
                            "feasibility": {"status": "known", "score": 9, "evidence": "本地可实测"},
                        },
                    }
                ],
            }
        )
        self.assertEqual(imp["imported_count"], 1)
        after_imp = self.repo.get_evaluation(eval_id)["evaluation"]
        self.assertEqual(after_imp["agent_provider"], "gemini")
        self.assertEqual(after_imp["known_dim_count"], 5)
        self.assertAlmostEqual(after_imp["coverage_ratio"], 0.8, places=3)
        self.assertEqual(after_imp["ai_score"], 88.8)
        self.assertEqual(after_imp["final_score"], 88.8)

        # 4. 人工调整变现维度为 known，验证 ai_score 不被覆盖
        adjusted = self.repo.adjust_evaluation(
            eval_id,
            dimensions={"monetization": {"status": "known", "score": 16, "evidence": "可承接自动化模板咨询"}},
            reviewer_note="人工补充变现依据",
        )
        self.assertEqual(adjusted["ai_score"], 88.8)
        self.assertEqual(adjusted["known_dim_count"], 6)
        self.assertEqual(adjusted["coverage_ratio"], 1.0)
        self.assertEqual(adjusted["confidence_level"], "high")
        self.assertEqual(adjusted["final_score"], 87.0)

        # 5. 批准并幂等沉淀至灵感中心 inspiration_topics
        approved = self.repo.update_status(eval_id, "approved", note="本周优先选题")
        self.assertEqual(approved["evaluation_status"], "approved")

        promoted1 = self.repo.promote_to_inspiration_topic(eval_id)
        self.assertTrue(promoted1["created"])
        topic_id = promoted1["topic"]["topic_id"]
        promoted2 = self.repo.promote_to_inspiration_topic(eval_id)
        self.assertFalse(promoted2["created"])
        self.assertEqual(promoted2["topic"]["topic_id"], topic_id)

        # 验证灵感中心候选选题存在且关联完整
        topic_detail = TopicRepo(self.db).get_topic(topic_id)
        self.assertIsNotNone(topic_detail)
        self.assertEqual(topic_detail["topic"]["title"], "Claude Code 开源 Agent 工作流实测：1人顶3人效率翻倍")

        # 验证 revision 表 append-only 触发器生效
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.write_tx() as conn:
                conn.execute("DELETE FROM topic_evaluation_revisions")

    def test_migration_script_dry_run_apply_verify(self) -> None:
        dry = run_dry_run(self.db)
        self.assertEqual(dry["total_legacy_items"], 23)
        self.assertEqual(dry["would_create"], 23)

        app1 = run_apply(self.db)
        self.assertEqual(app1["created"], 23)
        self.assertEqual(app1["skipped_existing"], 0)

        app2 = run_apply(self.db)
        self.assertEqual(app2["created"], 0)
        self.assertEqual(app2["skipped_existing"], 23)

        ver = run_verify(self.db)
        self.assertTrue(ver["ok"], msg=f"verify errors: {ver['errors']}")
        self.assertEqual(ver["archived_count"], 23)

    def test_http_routes_end_to_end(self) -> None:
        import json
        from aiohttp.test_utils import make_mocked_request
        from routes.evaluations import (
            get_evaluations,
            get_evaluations_prompt_pack,
            post_evaluation,
            post_evaluation_promote,
        )

        async def _run() -> None:
            app = web.Application()
            app[INSPIRATION_DB_KEY] = self.db
            app[INSPIRATION_ROOT_KEY] = ROOT_DIR

            async def _json_req(method: str, path: str, payload: dict | None = None, match_info: dict | None = None):
                from aiohttp.streams import StreamReader
                from unittest.mock import MagicMock

                stream = None
                headers = {}
                if payload is not None:
                    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                    stream = StreamReader(MagicMock(_reading_paused=False), limit=2**16, loop=asyncio.get_running_loop())
                    stream.feed_data(raw)
                    stream.feed_eof()
                    headers = {"Content-Type": "application/json", "Content-Length": str(len(raw))}
                return make_mocked_request(
                    method, path, app=app, match_info=match_info or {}, headers=headers, payload=stream
                )

            req_create = await _json_req(
                "POST",
                "/api/evaluations",
                {
                    "title": "DeepSeek R2 开源推理成本再降 80%",
                    "source_type": "event_hub",
                    "source_id": "http-test-1",
                    "source_platform": "AIHOT",
                    "heat_text": "#2",
                },
            )
            r_create = await post_evaluation(req_create)
            self.assertEqual(r_create.status, 201)
            body = json.loads(r_create.text)
            eval_id = body["evaluation"]["evaluation_id"]

            req_list = await _json_req("GET", "/api/evaluations?status=active")
            r_list = await get_evaluations(req_list)
            self.assertEqual(r_list.status, 200)
            list_body = json.loads(r_list.text)
            self.assertGreaterEqual(list_body["total"], 1)

            req_pack = await _json_req("GET", f"/api/evaluations/prompt-pack?ids={eval_id}")
            r_pack = await get_evaluations_prompt_pack(req_pack)
            self.assertEqual(r_pack.status, 200)
            pack_body = json.loads(r_pack.text)
            self.assertEqual(pack_body["count"], 1)

            req_promote = await _json_req(
                "POST",
                f"/api/evaluations/{eval_id}/promote",
                {},
                match_info={"evaluation_id": eval_id},
            )
            r_promote = await post_evaluation_promote(req_promote)
            self.assertEqual(r_promote.status, 201)
            prom_body = json.loads(r_promote.text)
            self.assertTrue(prom_body["ok"])
            self.assertEqual(prom_body["evaluation"]["evaluation_status"], "promoted")

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
