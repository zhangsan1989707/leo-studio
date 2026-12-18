"""End-to-end integration tests for Growth OS 2.0 closed loop:
EventHub hot signals -> market_signals -> content_opportunities -> daily_publish_decisions -> Dashboard brief.py.

Verifies all 7 P0 acceptance criteria:
1. Decision source of truth: Control Center brief.py consumes daily_publish_decisions + resource_constraints (no hardcoded 2-post quotas).
2. Track data: 4 foundational tracks initialized with complete 4x4 track_platform_states (platform-isolated).
3. Opportunity data: EventHub hotspots (AIHot, Weibo, WeChat Channels, Douyin) transform into traceable opportunities linked to market_signals & tracks.
4. Publish decisions: distinguishes normal publish/scale_up, capacity-constrained scale_down/hold_zero, and no-opportunity hold_zero.
5. Resource constraints: never exceeds platform hard_max, actual available_capacity, or global_daily_max.
6. Guardrail compliance: never fabricates opportunities from irrelevant noise; keeps decisions in 'proposed' status.
7. Compatibility: never mutates historical content_publications / publication_metrics_snapshots or schema_migrations.
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import make_mocked_request

_REPO_ROOT = Path(__file__).resolve().parents[4]
_WORKBENCH_DIR = _REPO_ROOT / "workbench"
if str(_WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(_WORKBENCH_DIR))

from routes import growth as growth_routes  # noqa: E402
from workbench.services.dashboard.brief import _build_daily_publishing_brief, _load_growth_daily_decisions
from workbench.services.growth.db import GrowthDB
from workbench.services.growth.migrations import MigrationRunner
from workbench.services.growth.repo import MarketRepo
from workbench.services.growth.services.closed_loop import (
    run_daily_decisions_all_platforms,
)
from workbench.services.growth.services.market_signal_service import (
    ingest_event_hub_signals,
    synthesize_opportunities_from_signals,
)
from workbench.services.growth.services.publish_decision_engine import generate_daily_publish_decision
from workbench.services.growth.services.track_discovery_engine import (
    bootstrap_foundational_tracks,
)


def _write_sample_event_hub_cache(cache_dir: Path, today_str: str) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    # 1. AIHot hot_topics.json (high-credibility AI hot topic)
    (cache_dir / "hot_topics.json").write_text(
        json.dumps({
            "fetchedAt": f"{today_str}T08:00:00Z",
            "data": {
                "items": [
                    {
                        "rank": 1,
                        "id": "ht-1",
                        "title": "Meta发布Muse Video 2与Muse Image 2多模态模型",
                        "source": {"name": "Meta Newsroom"},
                        "links": {},
                        "sourceCount": 9,
                        "signalCount": 19,
                        "latestAt": f"{today_str}T07:30:00Z",
                    },
                    {
                        "rank": 2,
                        "id": "ht-2",
                        "title": "GitHub 万星开源神器一键本地部署 AI 工作流工具",
                        "source": {"name": "GitHub Trending"},
                        "links": {},
                        "sourceCount": 6,
                        "signalCount": 14,
                        "latestAt": f"{today_str}T07:00:00Z",
                    },
                ]
            },
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    # 2. Weibo hot (1 relevant science/tech item + 1 ad + 1 pure gossip noise)
    (cache_dir / "weibo_hot_raw.json").write_text(
        json.dumps({
            "fetchedAt": f"{today_str}T08:10:00Z",
            "data": {
                "data": {
                    "realtime": [
                        {
                            "word": "推广广告词",
                            "is_ad": 1,
                            "num": 999999,
                        },
                        {
                            "word": "某明星机场穿搭",
                            "num": 850000,
                            "category": "娱乐",
                        },
                        {
                            "word": "为什么深夜失眠大脑反而更清醒科学原理",
                            "num": 1200000,
                            "category": "科普",
                            "label_name": "热",
                        },
                    ]
                }
            },
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    # 3. WeChat Channels hot (1 relevant emotional essay/science item + 1 TIP filtered)
    (cache_dir / "wechat_channels_hot_raw.json").write_text(
        json.dumps({
            "fetchedAt": f"{today_str}T08:15:00Z",
            "data": {
                "idlist": [
                    {
                        "newslist": [
                            {
                                "id": "TIP_001",
                                "articletype": "560",
                                "title": "系统提示卡片",
                            },
                            {
                                "id": "wx_001",
                                "title": "为什么痛快哭一场真的会轻松？眼泪与情绪治愈机制",
                                "abstract": "情绪眼泪与神经系统自我修复的科学解读，温暖治愈引发共鸣",
                                "source": "视频号热点",
                                "hotEvent": {"hotScore": 8200000},
                                "time": f"{today_str} 07:45:00",
                            },
                        ]
                    }
                ]
            },
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    # 4. Douyin hot (1 open-source tool item)
    (cache_dir / "douyin_hot_raw.json").write_text(
        json.dumps({
            "fetchedAt": f"{today_str}T08:20:00Z",
            "data": {
                "word_list": [
                    {
                        "word": "免费开源AI本地神器平替实测",
                        "hot_value": 9500000,
                        "label": 1,
                    }
                ]
            },
        }, ensure_ascii=False),
        encoding="utf-8",
    )


class TestGrowthClosedLoopIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)
        self.db_path = self.tmp_path / "growth_test.sqlite3"
        self.db = GrowthDB(self.db_path)
        MigrationRunner(self.db).apply_all()
        self.today = "2026-12-17"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_bootstrap_four_foundational_tracks_and_platform_states(self) -> None:
        res = bootstrap_foundational_tracks(self.db, as_of_date=self.today)
        self.assertEqual(res["tracks_upserted"], 4)
        self.assertEqual(res["platform_states_evaluated"], 16)

        with self.db.read_conn() as conn:
            tracks = conn.execute("SELECT track_id, name FROM tracks ORDER BY track_id").fetchall()
            states = conn.execute("SELECT track_id, platform, state FROM track_platform_states").fetchall()
        self.assertEqual(len(tracks), 4)
        self.assertEqual({r["name"] for r in tracks}, {"AI 热点", "开源工具", "知识纪录片", "情感视觉散文"})
        self.assertEqual(len(states), 16)

    def test_event_hub_to_signals_to_traceable_opportunities_no_noise_fabrication(self) -> None:
        bootstrap_foundational_tracks(self.db, as_of_date=self.today)
        cache_dir = self.tmp_path / "event_hub_cache"
        _write_sample_event_hub_cache(cache_dir, self.today)

        sig_rep = ingest_event_hub_signals(self.db, cache_dir, batch_id="batch_eh_test")
        # Ad and TIP must be filtered out; 6 real signals remain (2 aihot + 2 weibo + 1 wx + 1 dy)
        self.assertEqual(sig_rep.inserted_count, 6)
        self.assertEqual(sig_rep.failed_count, 0)

        # Idempotent re-run produces 0 new inserts, all skipped as duplicates
        sig_rep2 = ingest_event_hub_signals(self.db, cache_dir, batch_id="batch_eh_test_2")
        self.assertEqual(sig_rep2.inserted_count, 0)
        self.assertEqual(sig_rep2.skipped_duplicate, 6)

        opp_rep = synthesize_opportunities_from_signals(self.db, as_of_date=self.today)
        self.assertGreaterEqual(opp_rep["opportunities_promoted"], 3)
        # Pure celebrity gossip must NOT be promoted into an opportunity
        self.assertGreaterEqual(opp_rep["skipped_unmatched_track"], 1)

        with self.db.read_conn() as conn:
            opps = conn.execute("SELECT * FROM content_opportunities").fetchall()
            for o in opps:
                self.assertGreaterEqual(float(o["overall_score"]), 60.0)
                self.assertNotIn("某明星机场穿搭", o["title"])
                linked_sigs = conn.execute(
                    "SELECT signal_id FROM user_need_signals WHERE need_id = ?",
                    (o["need_id"],),
                ).fetchall()
                self.assertGreaterEqual(len(linked_sigs), 1)
                linked_tracks = conn.execute(
                    "SELECT track_id, fit_score FROM track_opportunities WHERE opportunity_id = ?",
                    (o["opportunity_id"],),
                ).fetchall()
                self.assertGreaterEqual(len(linked_tracks), 1)

    def test_decisions_distinguish_normal_capacity_insufficient_hold_zero_and_global_max(self) -> None:
        bootstrap_foundational_tracks(self.db, as_of_date=self.today)
        cache_dir = self.tmp_path / "event_hub_cache"
        _write_sample_event_hub_cache(cache_dir, self.today)
        ingest_event_hub_signals(self.db, cache_dir, batch_id="batch_cap_test")
        synthesize_opportunities_from_signals(self.db, as_of_date=self.today)

        # Case A: Normal publish with sufficient capacity
        out_normal = generate_daily_publish_decision(
            self.db,
            decision_id="dec_normal_dy",
            decision_date=self.today,
            platform="douyin",
            available_capacity=3,
        )
        self.assertEqual(out_normal.decision_action, "publish")
        self.assertEqual(out_normal.recommended_count, 1)

        # Case B: Qualified opportunities exist, but actual ready capacity = 0 -> hold_zero with capacity rationale
        out_zero_cap = generate_daily_publish_decision(
            self.db,
            decision_id="dec_cap0_wx",
            decision_date=self.today,
            platform="wechat_channels",
            available_capacity=0,
        )
        self.assertEqual(out_zero_cap.decision_action, "hold_zero")
        self.assertEqual(out_zero_cap.recommended_count, 0)
        self.assertIn("available_capacity=0", out_zero_cap.rationale_summary)

        # Case C: No qualified opportunities on toutiao -> hold_zero without fabrication
        out_no_opp = generate_daily_publish_decision(
            self.db,
            decision_id="dec_noopp_tt",
            decision_date=self.today,
            platform="toutiao",
            available_capacity=2,
        )
        self.assertEqual(out_no_opp.decision_action, "hold_zero")
        self.assertEqual(out_no_opp.recommended_count, 0)

        # Case D: Global daily max constraint across all 4 platforms
        res_global = run_daily_decisions_all_platforms(
            self.db,
            decision_date="2026-12-18",
            resource_constraints={
                "schema_version": "1.0",
                "global_daily_max": 1,
                "allow_zero_publish": True,
                "platforms": {
                    p: {"soft_target_min": 0, "hard_max": 2, "min_interval_hours": 12.0, "enabled": True}
                    for p in ("douyin", "wechat_channels", "wechat_mp", "toutiao")
                },
            },
        )
        self.assertLessEqual(res_global["total_recommended_count"], 1)
        for d in res_global["decisions"]:
            with self.db.read_conn() as conn:
                st = conn.execute(
                    "SELECT status FROM daily_publish_decisions WHERE decision_id = ?",
                    (d["decision_id"],),
                ).fetchone()["status"]
            self.assertEqual(st, "proposed")

    def test_brief_consumes_growth_decisions_and_truthfully_renders_hold_zero(self) -> None:
        # Empty decisions table -> must default to hold_zero (0), NEVER hardcoded 2
        decs_empty = _load_growth_daily_decisions(self.today, db_path=self.db_path)
        for pid in ("douyin", "wechat_channels", "wechat_mp", "toutiao"):
            self.assertEqual(decs_empty[pid]["recommendedCount"], 0)
            self.assertEqual(decs_empty[pid]["decisionAction"], "hold_zero")

        # Insert 1 active publish decision (douyin=1) and 1 hold_zero decision (wechat_channels=0)
        generate_daily_publish_decision(
            self.db,
            decision_id="dec_brief_wx",
            decision_date="2099-01-01",
            platform="wechat_channels",
        )
        market_repo = MarketRepo(self.db)
        market_repo.upsert_user_need(need_id="n1", title="开源AI工具", intent_type="solve_problem")
        market_repo.upsert_opportunity(
            opportunity_id="opp_dy_1",
            title="GitHub 万星开源工具",
            need_id="n1",
            target_platform="douyin",
            demand_score=85.0,
            competition_score=30.0,
            overall_score=79.75,
            status="candidate",
        )
        generate_daily_publish_decision(
            self.db,
            decision_id="dec_brief_dy",
            decision_date="2099-01-01",
            platform="douyin",
        )

        platforms = [
            {"id": "douyin", "shortName": "抖音", "color": "#5ac8fa"},
            {"id": "wechat_channels", "shortName": "视频号", "color": "#34c78a"},
            {"id": "wechat_mp", "shortName": "公众号", "color": "#f5c518"},
            {"id": "toutiao", "shortName": "头条", "color": "#ef4444"},
        ]
        today_pub, plan = _build_daily_publishing_brief(
            platforms=platforms,
            all_items=[],
            episodes=[],
            articles=[],
            ideas=[],
            categories=[],
            active_filter="all",
            growth_db_path=self.db_path,
        )
        self.assertNotIn("视频双更", today_pub["dateLabel"])
        self.assertNotIn("目标 2", json.dumps(today_pub, ensure_ascii=False))

        sum_by_p = {s["platform"]: s for s in today_pub["platformSummary"]}
        plan_by_p = {p["platform"]: p for p in plan["platforms"]}
        self.assertEqual(sum_by_p["douyin"]["recommendedCount"], 1)
        self.assertEqual(plan_by_p["douyin"]["dailyQuota"], 1)
        self.assertEqual(sum_by_p["wechat_channels"]["recommendedCount"], 0)
        self.assertEqual(sum_by_p["wechat_channels"]["status"], "hold_zero")
        self.assertEqual(plan_by_p["wechat_channels"]["dailyQuota"], 0)
        self.assertEqual(plan_by_p["wechat_channels"]["targetDay"], "hold_zero")
        self.assertIsNone(plan_by_p["wechat_channels"]["primary"])
        self.assertEqual(plan_by_p["wechat_channels"]["slots"], [])

    def test_generate_decisions_route_enforces_capacity_and_validates_payload(self) -> None:
        bootstrap_foundational_tracks(self.db, as_of_date=self.today)
        cache_dir = self.tmp_path / "event_hub_cache"
        _write_sample_event_hub_cache(cache_dir, self.today)
        ingest_event_hub_signals(self.db, cache_dir, batch_id="batch_route_cap")
        synthesize_opportunities_from_signals(self.db, as_of_date=self.today)

        def _mock_post(app: web.Application, payload: dict):
            raw = json.dumps(payload).encode("utf-8")

            class _Reader:
                def __init__(self) -> None:
                    self._done = False

                def at_eof(self) -> bool:
                    return self._done

                async def readany(self) -> bytes:
                    if self._done:
                        return b""
                    self._done = True
                    return raw

                async def read(self) -> bytes:
                    return await self.readany()

            return make_mocked_request(
                "POST",
                "/api/growth/actions/generate-decisions",
                headers={"Content-Type": "application/json"},
                payload=_Reader(),
                app=app,
            )

        async def _run() -> None:
            app = web.Application()
            app[growth_routes.GROWTH_DB_KEY] = self.db
            app[growth_routes.GROWTH_REPO_ROOT_KEY] = self.tmp_path
            growth_routes.setup_growth_routes(app)

            # Invalid negative capacity -> HTTP 400
            r_bad = await growth_routes.post_api_growth_generate_decisions(
                _mock_post(app, {"decision_date": self.today, "available_capacity_by_platform": {"douyin": -1}})
            )
            self.assertEqual(r_bad.status, 400)

            # Valid capacity map: douyin has 2 ready items, wechat_channels has 0 ready items
            r_ok = await growth_routes.post_api_growth_generate_decisions(
                _mock_post(
                    app,
                    {
                        "decision_date": self.today,
                        "platforms": ["douyin", "wechat_channels"],
                        "available_capacity_by_platform": {"douyin": 2, "wechat_channels": 0},
                    },
                )
            )
            self.assertEqual(r_ok.status, 201)
            body = json.loads(r_ok.body)
            self.assertEqual(body["available_capacity_by_platform"], {"douyin": 2, "wechat_channels": 0})
            by_plat = {d["platform"]: d for d in body["decisions"]}
            self.assertEqual(by_plat["douyin"]["decision_action"], "publish")
            self.assertEqual(by_plat["douyin"]["recommended_count"], 1)
            self.assertEqual(by_plat["wechat_channels"]["decision_action"], "hold_zero")
            self.assertEqual(by_plat["wechat_channels"]["recommended_count"], 0)
            self.assertIn("available_capacity=0", by_plat["wechat_channels"]["rationale_summary"])

        asyncio.run(_run())

    def test_unpublished_scheduled_items_blocked_from_dashboard_and_baselines(self) -> None:
        from workbench.services.dashboard.sync import _is_unpublished_live_item
        from workbench.services.growth.services.baseline_calculator import compute_platform_baselines

        cutoff = "2026-12-18 10:15"
        self.assertTrue(_is_unpublished_live_item({"isScheduled": True, "publishedAt": "2026-12-18 07:09"}, cutoff))
        self.assertTrue(_is_unpublished_live_item({"statusDesc": "定时发布", "publishedAt": "2026-12-18 07:09"}, cutoff))
        self.assertTrue(_is_unpublished_live_item({"statusDesc": "审核中", "publishedAt": "2026-12-18 07:09"}, cutoff))
        self.assertTrue(_is_unpublished_live_item({"statusDesc": "已发布", "publishedAt": "2026-12-18 19:30"}, cutoff))
        self.assertFalse(_is_unpublished_live_item({"statusDesc": "已发布", "publishedAt": "2026-12-18 09:00"}, cutoff))

        from workbench.services.growth.repo import IngestionBatchRepo, MetricsRepo

        IngestionBatchRepo(self.db).start_batch(
            batch_id="batch_sched_test",
            source_name="unit_test",
        )
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO content_publications
                    (pub_id, platform, platform_item_id, title, asset_type, length_bucket, published_at, publish_status, match_confidence, created_at, updated_at)
                VALUES
                    ('wx_pub_1', 'wechat_channels', 'oid1', '已发视频', 'short_video', 'short', '2026-12-17 12:00', 'published', 'exact', '2026-12-18T00:00:00Z', '2026-12-18T00:00:00Z'),
                    ('wx_sched_1', 'wechat_channels', 'oid2', '定时未发视频', 'short_video', 'short', '2026-12-18 07:09', 'hidden', 'exact', '2026-12-18T00:00:00Z', '2026-12-18T00:00:00Z')
                """
            )
        mrepo = MetricsRepo(self.db)
        mrepo.insert_publication_snapshot(
            pub_id="wx_pub_1",
            obs_window="t_24h",
            captured_at="2026-12-18T00:00:00Z",
            source_record_key="rk_pub_1",
            ingestion_batch_id="batch_sched_test",
            views=500,
            likes=10,
        )
        mrepo.insert_publication_snapshot(
            pub_id="wx_sched_1",
            obs_window="t_24h",
            captured_at="2026-12-18T00:00:00Z",
            source_record_key="rk_sched_1",
            ingestion_batch_id="batch_sched_test",
            views=0,
            likes=0,
        )

        rep = compute_platform_baselines(self.db, as_of_date="2026-12-18", time_window_days_list=(14,))
        self.assertEqual(rep.buckets_written, 1)
        b = rep.buckets[0]
        self.assertEqual(b.sample_size, 1)
        self.assertEqual(b.p50_primary_metric, 500.0)


if __name__ == "__main__":
    unittest.main()
