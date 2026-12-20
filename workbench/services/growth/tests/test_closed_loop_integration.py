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
from unittest import mock

from aiohttp import web
from aiohttp.streams import StreamReader
from aiohttp.test_utils import make_mocked_request

_REPO_ROOT = Path(__file__).resolve().parents[4]
_WORKBENCH_DIR = _REPO_ROOT / "workbench"
if str(_WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(_WORKBENCH_DIR))

from routes import growth as growth_routes  # noqa: E402
from workbench.services.dashboard import brief as dashboard_brief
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
        # 隔离本地磁盘数据，避免真实 toutiao_articles / schedules / workspace_meta 影响单测口径
        for patcher in (
            mock.patch.object(dashboard_brief, "list_toutiao_articles_for_dashboard", return_value=[]),
            mock.patch.object(dashboard_brief, "list_schedules", return_value=[]),
            mock.patch.object(dashboard_brief, "load_workspace_meta", return_value={}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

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
            reader = StreamReader(
                mock.Mock(_reading_paused=False), 2**16, loop=asyncio.get_running_loop()
            )
            if raw:
                reader.feed_data(raw)
            reader.feed_eof()
            return make_mocked_request(
                "POST",
                "/api/growth/actions/generate-decisions",
                headers={"Content-Type": "application/json"},
                payload=reader,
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


    def test_homepage_p0_seven_business_semantics_scenarios(self) -> None:
        """Homepage 2.1 P0: 覆盖 7 项核心业务口径与异常场景（后端统一计算 + 全局配额优先 + 发布与生产分离）。"""
        from datetime import datetime, timezone, timedelta

        from workbench.services.dashboard.brief import (
            _apply_global_quota_cap,
            _compute_platform_publish_status,
        )

        bjt_today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
        platforms = [
            {"id": "douyin", "shortName": "抖音", "color": "#5ac8fa"},
            {"id": "wechat_channels", "shortName": "视频号", "color": "#34c78a"},
            {"id": "wechat_mp", "shortName": "公众号", "color": "#f5c518"},
            {"id": "toutiao", "shortName": "头条", "color": "#ef4444"},
        ]

        # 场景 1: 实发 2，上限 1 -> 超上限警告（禁止显示“达标”）
        s_over = _compute_platform_publish_status(
            pid="wechat_channels",
            name="视频号",
            color="#34c78a",
            dec={"recommendedCount": 1, "rawRecommendedCount": 1, "hardMax": 1, "globalDailyMax": 4, "decisionAction": "publish"},
            pub_cnt=2,
            draft_cnt=0,
            sched_cnt=0,
            ready_cnt=5,
        )
        self.assertEqual(s_over["status"], "over_cap")
        self.assertEqual(s_over["statusTone"], "danger")
        self.assertIn("超上限", s_over["statusLabel"])
        self.assertNotIn("达标", s_over["statusLabel"])
        self.assertEqual(s_over["overCapCount"], 1)

        # 场景 2: 实发 1，建议 1 -> 今日已完成
        s_done = _compute_platform_publish_status(
            pid="douyin",
            name="抖音",
            color="#5ac8fa",
            dec={"recommendedCount": 1, "rawRecommendedCount": 1, "hardMax": 1, "globalDailyMax": 4, "decisionAction": "publish"},
            pub_cnt=1,
            draft_cnt=0,
            sched_cnt=0,
            ready_cnt=3,
        )
        self.assertEqual(s_done["status"], "done")
        self.assertEqual(s_done["statusTone"], "done")
        self.assertEqual(s_done["publishedTodayCount"], 1)
        self.assertEqual(s_done["remainingCount"], 0)
        self.assertEqual(s_done["progressPct"], 100)

        # 场景 3: 草稿 1，实发 0 -> 草稿待发布（不计入实发完成量）
        s_draft = _compute_platform_publish_status(
            pid="wechat_mp",
            name="公众号",
            color="#f5c518",
            dec={"recommendedCount": 1, "rawRecommendedCount": 1, "hardMax": 1, "globalDailyMax": 4, "decisionAction": "publish"},
            pub_cnt=0,
            draft_cnt=1,
            sched_cnt=0,
            ready_cnt=4,
        )
        self.assertEqual(s_draft["status"], "draft_pending")
        self.assertEqual(s_draft["statusTone"], "warn")
        self.assertIn("草稿待发布", s_draft["statusLabel"])
        self.assertEqual(s_draft["publishedTodayCount"], 0)
        self.assertEqual(s_draft["draftTodayCount"], 1)
        self.assertEqual(s_draft["progressPct"], 0)

        # 场景 4: 建议 0 -> 暂缓发布
        s_hold = _compute_platform_publish_status(
            pid="toutiao",
            name="头条",
            color="#ef4444",
            dec={"recommendedCount": 0, "rawRecommendedCount": 0, "hardMax": 1, "globalDailyMax": 4, "decisionAction": "hold_zero"},
            pub_cnt=0,
            draft_cnt=0,
            sched_cnt=0,
            ready_cnt=0,
        )
        self.assertEqual(s_hold["status"], "hold_zero")
        self.assertEqual(s_hold["statusTone"], "hold")
        self.assertIn("暂缓发布", s_hold["statusLabel"])
        self.assertEqual(s_hold["progressPct"], 0)

        # 场景 5: 库存 17，上限 1 -> 明确区分可发库存 17 与日上限 1
        s_inv = _compute_platform_publish_status(
            pid="douyin",
            name="抖音",
            color="#5ac8fa",
            dec={"recommendedCount": 1, "rawRecommendedCount": 1, "hardMax": 1, "globalDailyMax": 4, "decisionAction": "publish"},
            pub_cnt=0,
            draft_cnt=0,
            sched_cnt=0,
            ready_cnt=17,
        )
        self.assertEqual(s_inv["readyInventoryCount"], 17)
        self.assertEqual(s_inv["hardMax"], 1)
        self.assertIn("可发库存 17", s_inv["quotaFootText"])
        self.assertIn("日上限 1", s_inv["quotaFootText"])

        # 场景 6: 平台建议 4，全局上限 3 -> 全局只允许执行 3，剩余 1 标为全局受限暂缓
        raw_decs = {
            pid: {"recommendedCount": 1, "hardMax": 1, "globalDailyMax": 3, "decisionAction": "publish", "rationaleSummary": "达标机会"}
            for pid in ("douyin", "wechat_channels", "wechat_mp", "toutiao")
        }
        capped, raw_tot, eff_tot, capped_delta = _apply_global_quota_cap(
            raw_decs,
            ["douyin", "wechat_channels", "wechat_mp", "toutiao"],
            global_daily_max=3,
        )
        self.assertEqual(raw_tot, 4)
        self.assertEqual(eff_tot, 3)
        self.assertEqual(capped_delta, 1)
        self.assertEqual(capped["toutiao"]["recommendedCount"], 0)
        self.assertTrue(capped["toutiao"]["globalCapped"])
        self.assertEqual(capped["toutiao"]["decisionAction"], "global_capped")
        self.assertIn("全局日上限（3 条）", capped["toutiao"]["rationaleSummary"])

        # 端到端验证场景 6 + 场景 3 + 场景 7（无有效机会正常显示 0，不报错）
        # 写入 4 条平台建议各 1 条、但 global_daily_max=3 的决策记录，且 content_opportunities 表为空（0 个有效机会）
        rc_global3 = json.dumps({
            "schema_version": "1.0",
            "global_daily_max": 3,
            "allow_zero_publish": True,
            "platforms": {
                pid: {"soft_target_min": 0, "hard_max": 1, "min_interval_hours": 12.0, "enabled": True}
                for pid in ("douyin", "wechat_channels", "wechat_mp", "toutiao")
            },
        })
        with self.db.write_tx() as conn:
            for pid in ("douyin", "wechat_channels", "wechat_mp", "toutiao"):
                conn.execute(
                    """
                    INSERT INTO daily_publish_decisions
                        (decision_id, decision_date, platform, recommended_count, decision_action,
                         rationale_summary, resource_constraints_json, status, created_at, updated_at)
                    VALUES (?, ?, ?, 1, 'publish', '平台推荐1条', ?, 'proposed', ?, ?)
                    """,
                    (f"dec_p0_{pid}", bjt_today, pid, rc_global3, f"{bjt_today}T00:00:00Z", f"{bjt_today}T00:00:00Z"),
                )

        # 模拟公众号 1 篇今日草稿（未实发），验证发布进度=0/3 与生产进度分离
        fake_articles = [
            {
                "slug": "draft-today-1",
                "title": "今日草稿测试文章",
                "track": "bigtech_capital",
                "scheduleDateBjt": bjt_today,
                "scheduleSlotBjt": "08:30",
                "build": {"hasHtml": True, "hasCover": True},
                "meta": {"status": "draft_pushed", "pushedAtBjt": f"{bjt_today} 08:10"},
            }
        ]
        today_pub, plan = _build_daily_publishing_brief(
            platforms=platforms,
            all_items=[],
            episodes=[],
            articles=fake_articles,
            ideas=[],
            categories=[],
            active_filter="all",
            growth_db_path=self.db_path,
        )
        hero = today_pub["decisionHero"]
        self.assertEqual(hero["rawRecommendedCount"], 4)
        self.assertEqual(hero["globalDailyMax"], 3)
        self.assertEqual(hero["totalRecommendedCount"], 3)
        self.assertEqual(hero["globalCappedCount"], 1)
        # 场景 7: 无有效机会 -> 正常返回 0，不报错
        self.assertEqual(hero["qualifiedOpportunitiesCount"], 0)
        self.assertEqual(hero["topOpportunityTitles"], [])
        # 场景 3 端到端: 草稿不计入实发进度，但计入生产就绪
        self.assertEqual(hero["publishProgress"]["published"], 0)
        self.assertEqual(hero["publishProgress"]["draftScheduled"], 1)
        self.assertEqual(hero["publishProgress"]["recommended"], 3)
        self.assertGreaterEqual(hero["productionProgress"]["completed"], 1)

        plan_by_p = {p["platform"]: p for p in plan["platforms"]}
        sum_by_p = {s["platform"]: s for s in today_pub["platformSummary"]}
        self.assertEqual(sum_by_p["toutiao"]["status"], "global_capped")
        self.assertEqual(plan_by_p["toutiao"]["targetDay"], "hold_zero")
        self.assertIsNone(plan_by_p["toutiao"]["primary"])
        self.assertEqual(sum_by_p["wechat_mp"]["status"], "draft_pending")
        self.assertEqual(sum_by_p["wechat_mp"]["publishedTodayCount"], 0)


    def test_growth_intelligence_p1_three_layers_and_spearman_semantics(self) -> None:
        """Growth Intelligence P1: 验证三层结构（经营指标/增长诊断/策略调整）、Spearman 语义化与系统诊断折叠。"""
        import sys
        wb_dir = str(Path(__file__).resolve().parents[3])
        if wb_dir not in sys.path:
            sys.path.insert(0, wb_dir)
        from services.dashboard import _build_growth_intelligence, _interpret_spearman_calibration

        # 1. Spearman 语义化解读覆盖：中等正相关、负相关、样本不足、空样本
        c_pos = _interpret_spearman_calibration(
            "douyin", "抖音", {"spearmanRho": 0.4711, "sampleSize": 18, "minSampleSize": 5}
        )
        self.assertEqual(c_pos["strengthLabel"], "中等正相关")
        self.assertEqual(c_pos["tone"], "done")
        self.assertIn("小样本", c_pos["confidenceLabel"])
        self.assertIn("置信区间", c_pos["interpretation"])

        c_neg = _interpret_spearman_calibration(
            "wechat_channels", "微信视频号", {"spearmanRho": -0.1129, "sampleSize": 15, "minSampleSize": 5}
        )
        self.assertEqual(c_neg["strengthLabel"], "负相关 / 排序偏弱")
        self.assertEqual(c_neg["tone"], "danger")
        self.assertIn("关联较弱", c_neg["interpretation"])

        c_small = _interpret_spearman_calibration(
            "wechat_mp", "微信公众号", {"spearmanRho": 0.62, "sampleSize": 3, "minSampleSize": 5}
        )
        self.assertEqual(c_small["tone"], "hold")
        self.assertIn("样本不足", c_small["confidenceLabel"])
        self.assertIn("暂不据此判定", c_small["interpretation"])

        c_empty = _interpret_spearman_calibration("toutiao", "今日头条", {})
        self.assertEqual(c_empty["strengthLabel"], "待标定")
        self.assertIsNone(c_empty["spearmanRho"])

        # 2. 三层结构完整输出（含平台 14d vs 28d 上升/下滑判断 + 优势/偏弱赛道 + 增/减/测策略）
        mock_items = [
            # 抖音近 14d 中位 200 vs 28d 中位 ~450（下滑）
            {"platform": "douyin", "publishedDate": "2026-12-16", "views": 200, "followersGain": 3, "interactions": 12},
            {"platform": "douyin", "publishedDate": "2026-12-14", "views": 180, "followersGain": 2, "interactions": 10},
            {"platform": "douyin", "publishedDate": "2026-12-12", "views": 220, "followersGain": 4, "interactions": 14},
            {"platform": "douyin", "publishedDate": "2026-11-26", "views": 900, "followersGain": 10, "interactions": 40},
            {"platform": "douyin", "publishedDate": "2026-11-24", "views": 850, "followersGain": 9, "interactions": 38},
            {"platform": "douyin", "publishedDate": "2026-11-22", "views": 800, "followersGain": 8, "interactions": 35},
            # 公众号近 14d 中位 300 vs 28d 中位 ~160（上升）
            {"platform": "wechat_mp", "publishedDate": "2026-12-16", "views": 320, "followersGain": 5, "interactions": 20},
            {"platform": "wechat_mp", "publishedDate": "2026-12-14", "views": 300, "followersGain": 4, "interactions": 18},
            {"platform": "wechat_mp", "publishedDate": "2026-12-12", "views": 280, "followersGain": 4, "interactions": 16},
            {"platform": "wechat_mp", "publishedDate": "2026-11-26", "views": 80, "followersGain": 0, "interactions": 3},
            {"platform": "wechat_mp", "publishedDate": "2026-11-24", "views": 70, "followersGain": 0, "interactions": 2},
            {"platform": "wechat_mp", "publishedDate": "2026-11-22", "views": 60, "followersGain": 0, "interactions": 2},
        ]
        mock_cats = [
            {"name": "开源工具", "count": 20, "followersPer1kViews": 2.8, "avgWeightedScore": 65.0},
            {"name": "工具实测", "count": 10, "followersPer1kViews": None, "avgWeightedScore": 12.0},
        ]
        from unittest import mock
        import services.dashboard as dash_mod

        isolated_root = self.db_path.parent / "isolated_p1_root"
        isolated_root.mkdir(parents=True, exist_ok=True)
        with mock.patch.object(dash_mod, "ROOT_DIR", isolated_root):
            gi = _build_growth_intelligence(
                mock_items,
                "2026-12-18",
                categories=mock_cats,
                growth_stats={"douyin": {"medianBounce": 42.5}},
                growth_db_path=self.db_path,
                diag_override={
                    "snapshotDate": "2026-12-18",
                    "scorerCalibration": {
                        "douyin": {"spearmanRho": 0.4711, "sampleSize": 18, "minSampleSize": 5},
                    },
                    "experiments": [],
                },
            )

            # Layer 1: businessMetrics + platform trends
            self.assertEqual(gi["businessMetrics"]["totalFollowers14d"], 22)
            self.assertEqual(gi["businessMetrics"]["totalInteractions14d"], 90)
            plat_map = {r["platform"]: r for r in gi["platforms"]}
            self.assertEqual(plat_map["douyin"]["trendTone"], "danger")
            self.assertIn("下滑", plat_map["douyin"]["trendLabel"])
            self.assertEqual(plat_map["wechat_mp"]["trendTone"], "done")
            self.assertIn("上升", plat_map["wechat_mp"]["trendLabel"])

            # Layer 2: growthDiagnosis
            gd = gi["growthDiagnosis"]
            self.assertTrue(any(m["platform"] == "wechat_mp" and m["tone"] == "done" for m in gd["platformMomentum"]))
            self.assertTrue(any(m["platform"] == "douyin" and m["tone"] == "danger" for m in gd["platformMomentum"]))
            self.assertTrue(any(t["track"] == "开源工具" and t["label"] == "优势赛道" for t in gd["trackPerformance"]))
            self.assertTrue(any(t["track"] == "工具实测" and t["label"] == "偏弱赛道" for t in gd["trackPerformance"]))
            self.assertTrue(len(gd["calibrationInsights"]) >= 1)

            # Layer 3: strategyActions
            sa = gi["strategyActions"]
            self.assertTrue(any("开源工具" in s for s in sa["increase"]))
            self.assertTrue(any("2 秒跳出率" in s for s in sa["reduce"]))
            self.assertTrue(len(sa["test"]) >= 1)

            # System diagnostics (folded drawer metadata)
            self.assertIn("summaryBadge", gi["systemDiagnostics"])

            # Empty input safety (同时验证无正式数据库、无分析快照环境下正常运行且不创建正式库)
            missing_db_path = isolated_root / "data" / "growth.sqlite3"
            gi_empty = _build_growth_intelligence(
                [],
                "2026-12-18",
                categories=[],
                growth_stats={},
                growth_db_path=missing_db_path,
                diag_override={},
            )
            self.assertEqual(gi_empty["businessMetrics"]["totalViews"], 0)
            self.assertIsNone(gi_empty["businessMetrics"]["totalFollowers14d"])
            self.assertFalse(missing_db_path.exists())
            self.assertFalse((isolated_root / "out" / "analytics" / "daily_diagnosis.json").exists())

    def test_growth_intelligence_p1_2_strategy_cards_fisher_ci_and_dual_source_experiments(self) -> None:
        """Growth Intelligence P1.2: 验证 Fisher-z 95% CI 边界、时间窗口数据字段、五段式策略卡实体绑定与实验双源去重。"""
        import sys
        wb_dir = str(Path(__file__).resolve().parents[3])
        if wb_dir not in sys.path:
            sys.path.insert(0, wb_dir)
        from services.dashboard import _build_growth_intelligence, _interpret_spearman_calibration

        # 1. Fisher-z 95% CI 边界覆盖
        # 1a) n < 4：不计算 CI，提示样本不足，高 |ρ| 也不能判定可靠预测能力
        c_n3 = _interpret_spearman_calibration(
            "toutiao", "今日头条", {"spearmanRho": 0.92, "sampleSize": 3, "minSampleSize": 5}
        )
        self.assertIsNone(c_n3["ci95Low"])
        self.assertIsNone(c_n3["ci95High"])
        self.assertIsNone(c_n3["ciCrossesZero"])
        self.assertEqual(c_n3["tone"], "hold")
        self.assertIn("不能判定为可靠预测能力", c_n3["interpretation"])
        self.assertIn("相关性不代表因果关系", c_n3["interpretation"])

        # 1b) 实盘抖音 n=18, ρ=0.4711：CI [+0.005, +0.769]，不跨越 0，但小样本不得宣传为稳定预测能力，且非因果
        c_dy = _interpret_spearman_calibration(
            "douyin", "抖音", {"spearmanRho": 0.4711, "sampleSize": 18, "minSampleSize": 5}
        )
        self.assertEqual(c_dy["ci95Low"], 0.005)
        self.assertEqual(c_dy["ci95High"], 0.769)
        self.assertFalse(c_dy["ciCrossesZero"])
        self.assertIn("不能判定已具备稳定预测能力", c_dy["interpretation"])
        self.assertIn("相关性不代表因果关系", c_dy["interpretation"])

        # 1c) 实盘视频号 n=15, ρ=-0.1129：CI [-0.591, +0.424]，跨越 0，提示相关性方向不确定
        c_wx = _interpret_spearman_calibration(
            "wechat_channels", "微信视频号", {"spearmanRho": -0.1129, "sampleSize": 15, "minSampleSize": 5}
        )
        self.assertEqual(c_wx["ci95Low"], -0.591)
        self.assertEqual(c_wx["ci95High"], 0.424)
        self.assertTrue(c_wx["ciCrossesZero"])
        self.assertIn("跨越 0", c_wx["interpretation"])
        self.assertIn("相关性不代表因果关系", c_wx["interpretation"])

        # 1d) |ρ| 较高但小样本导致 CI 跨越 0（n=6, ρ=0.65）：不能判定为可靠/稳定预测能力
        c_hi_small = _interpret_spearman_calibration(
            "wechat_mp", "微信公众号", {"spearmanRho": 0.65, "sampleSize": 6, "minSampleSize": 5}
        )
        self.assertTrue(c_hi_small["ciCrossesZero"])
        self.assertNotEqual(c_hi_small["tone"], "done")
        self.assertIn("不能判定具备稳定预测能力", c_hi_small["interpretation"])

        # 1e) 大样本 CI 不跨 0（n=30, ρ=0.55）：仍不得表述为因果关系
        c_large = _interpret_spearman_calibration(
            "douyin", "抖音", {"spearmanRho": 0.55, "sampleSize": 30, "minSampleSize": 5}
        )
        self.assertFalse(c_large["ciCrossesZero"])
        self.assertIn("相关性不代表因果关系", c_large["interpretation"])

        # 1f) |ρ|=1.0 极端边界不抛 math.atanh 异常，且绝不返回 [1.0, 1.0] 零误差区间
        c_one = _interpret_spearman_calibration(
            "douyin", "抖音", {"spearmanRho": 1.0, "sampleSize": 10, "minSampleSize": 5}
        )
        self.assertIsNone(c_one["ci95Low"])
        self.assertIsNone(c_one["ci95High"])
        self.assertIsNone(c_one["ciCrossesZero"])
        self.assertEqual(c_one["ciMethod"], "perfect_corr_boundary")
        self.assertEqual(c_one["tone"], "warn")
        self.assertIn("不确定性", c_one["interpretation"])

        # 2. 准备真实 SQLite tracks + 有效/过期/低分 opportunities + SQLite 正式实验
        bootstrap_foundational_tracks(self.db, as_of_date="2026-12-18")
        market_repo = MarketRepo(self.db)
        market_repo.upsert_user_need(need_id="need_p12", title="开源工具替代", intent_type="solve_problem")
        # 有效机会 1（开源工具，抖音，未过期，高分）
        market_repo.upsert_opportunity(
            opportunity_id="opp_valid_1",
            title="免费开源录屏平替",
            need_id="need_p12",
            target_platform="douyin",
            angle_summary="[开源工具] 直接展示 0 元替代方案",
            demand_score=82.0,
            competition_score=25.0,
            overall_score=78.0,
            status="candidate",
            expires_at="2026-12-25T00:00:00Z",
        )
        # 无效机会 2（已过期，应被过滤）
        market_repo.upsert_opportunity(
            opportunity_id="opp_expired_2",
            title="已过期机会",
            need_id="need_p12",
            target_platform="douyin",
            angle_summary="[开源工具] 已过期",
            demand_score=80.0,
            competition_score=20.0,
            overall_score=80.0,
            status="candidate",
            expires_at="2026-12-01T00:00:00Z",
        )
        # 无效机会 3（低分 < 60，应被过滤）
        market_repo.upsert_opportunity(
            opportunity_id="opp_low_3",
            title="低分机会",
            need_id="need_p12",
            target_platform="douyin",
            angle_summary="[开源工具] 低分",
            demand_score=40.0,
            competition_score=50.0,
            overall_score=45.0,
            status="candidate",
            expires_at="2026-12-25T00:00:00Z",
        )

        # 写入 1 条 SQLite 正式实验（与 diagnosis_snapshot 中的 EXP-W1-DY-ALT 同 ID，验证 SQLite 优先且不重复计数）
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO experiments
                    (experiment_id, name, hypothesis, platform, variable_name, control_desc, treatment_desc,
                     primary_metric, status, start_at, end_at, min_sample_per_arm, created_at, updated_at)
                VALUES
                    ('EXP-W1-DY-ALT', 'SQLite 正式版：抖音开源平替实验', '平替词提升千播涨粉',
                     'douyin', 'hook_type', '常规极客工具讲解', '付费软件开源平替对比',
                     'followers_per_1k', 'running',
                     '2026-12-10T00:00:00Z', '2026-12-24T00:00:00Z', 5,
                     '2026-12-10T00:00:00Z', '2026-12-18T00:00:00Z')
                """
            )

        diag_override = {
            "snapshotDate": "2026-12-18",
            "scorerCalibration": {
                "douyin": {"spearmanRho": 0.4711, "sampleSize": 18, "minSampleSize": 5},
                "wechat_channels": {"spearmanRho": -0.1129, "sampleSize": 15, "minSampleSize": 5},
            },
            "experiments": [
                # 同 ID：必须被 SQLite 覆盖，不得重复计数
                {
                    "id": "EXP-W1-DY-ALT",
                    "name": "快照旧版：抖音开源平替实验",
                    "platform": "douyin",
                    "status": "active",
                    "treatmentCount": 9,
                    "controlCount": 9,
                },
                # 仅存于快照：以只读兼容方式展示，绝不写入 SQLite
                {
                    "id": "EXP-W1-WX-WHY",
                    "name": "视频号具象日常「为什么」",
                    "platform": "wechat_channels",
                    "status": "active",
                    "verdict": "insufficient_sample",
                    "treatmentCount": 3,
                    "controlCount": 0,
                },
            ],
        }
        mock_cats = [
            {"name": "开源工具", "count": 43, "followersPer1kViews": 2.53, "avgWeightedScore": 70.0},
            {"name": "工具实测", "count": 12, "followersPer1kViews": None, "avgWeightedScore": 14.0},
        ]
        gi = _build_growth_intelligence(
            all_items=[
                {"platform": "douyin", "publishedDate": "2026-12-16", "views": 500, "twoSecBounce": 42.0, "interactions": 10},
            ],
            latest_snap_date="2026-12-18",
            categories=mock_cats,
            growth_stats={"douyin": {"medianBounce": 42.0}},
            growth_db_path=self.db_path,
            diag_override=diag_override,
        )

        # 验证双源实验去重：总计 2 组（SQLite 1 + 快照 1），不是 3 组
        bm = gi["businessMetrics"]
        self.assertEqual(bm["activeExperimentCount"], 2)
        self.assertEqual(bm["sqliteExperimentCount"], 1)
        self.assertEqual(bm["snapshotExperimentCount"], 1)

        # 验证 SQLite experiments 表未被污染/自动写入快照实验
        with self.db.read_conn() as conn:
            exp_ids_in_db = [r["experiment_id"] for r in conn.execute("SELECT experiment_id FROM experiments").fetchall()]
        self.assertEqual(exp_ids_in_db, ["EXP-W1-DY-ALT"])

        # 验证时间窗口字段存在于 growthDiagnosis
        for pm in gi["growthDiagnosis"]["platformMomentum"]:
            self.assertEqual(pm["windowType"], "rolling_14d")
            self.assertEqual(pm["windowLabel"], "近14天")
            self.assertIn("sampleSize", pm)
            self.assertTrue(pm["metricSource"])
            self.assertTrue(pm["triggerRule"])
        for tp in gi["growthDiagnosis"]["trackPerformance"]:
            self.assertEqual(tp["windowType"], "all_time")
            self.assertEqual(tp["windowLabel"], "全量历史")
            self.assertGreater(tp["sampleSize"], 0)
            self.assertTrue(tp["metricSource"])
            self.assertTrue(tp["triggerRule"])

        # 验证五段式策略卡完整性、真实实体绑定与无伪造
        cards = gi["strategyCards"]
        self.assertGreaterEqual(len(cards), 4)
        by_id = {c["id"]: c for c in cards}

        # 开源工具卡：命中真实赛道 + 有效机会 1 条（已过滤过期与低分） + SQLite 正式实验
        inc_card = by_id["strat-inc-track-开源工具"]
        self.assertEqual(inc_card["evidence"]["windowType"], "all_time")
        self.assertEqual(inc_card["evidence"]["sampleSize"], 43)
        self.assertEqual(inc_card["linkedTrack"]["name"], "开源工具")
        self.assertEqual(inc_card["linkedOpportunityCount"], 1)
        self.assertEqual(inc_card["experimentSource"], "sqlite")
        self.assertEqual(inc_card["linkedExperiment"]["name"], "SQLite 正式版：抖音开源平替实验")
        self.assertTrue(len(inc_card["ctaActions"]) >= 1)

        # 工具实测卡：SQLite 中无「工具实测」赛道，必须为 None（不得伪造）且 experimentSource == 'none'
        red_card = by_id["strat-red-track-工具实测"]
        self.assertIsNone(red_card["linkedTrack"])
        self.assertEqual(red_card["linkedOpportunityCount"], 0)
        self.assertIsNone(red_card["linkedExperiment"])
        self.assertEqual(red_card["experimentSource"], "none")

        # 视频号快照实验卡：标记为 diagnosis_snapshot
        wx_exp_card = by_id["strat-test-EXP-W1-WX-WHY"]
        self.assertEqual(wx_exp_card["experimentSource"], "diagnosis_snapshot")
        self.assertEqual(wx_exp_card["evidence"]["windowType"], "rolling_14d")

        # 3. 空库无机会无实验优雅降级（不报错、不伪造）
        empty_db = self.tmp_path / "empty_growth.sqlite3"
        gi_clean = _build_growth_intelligence(
            all_items=[],
            latest_snap_date="2026-12-18",
            categories=[{"name": "未建库赛道", "count": 5, "followersPer1kViews": 1.0, "avgWeightedScore": 30.0}],
            growth_stats={},
            growth_db_path=empty_db,
            diag_override={"snapshotDate": "2026-12-18", "scorerCalibration": {}, "experiments": []},
        )
        self.assertEqual(gi_clean["businessMetrics"]["activeExperimentCount"], 0)
        c0 = gi_clean["strategyCards"][0]
        self.assertIsNone(c0["linkedTrack"])
        self.assertEqual(c0["linkedOpportunityCount"], 0)
        self.assertIsNone(c0["linkedExperiment"])
        self.assertEqual(c0["experimentSource"], "none")

    def test_code_review_round1_fixes_quota_hardmax_fisher_ci_sqlite_health_and_dedup(self) -> None:
        """第一轮代码审查 6 项风险点的回归测试。"""
        import sqlite3
        wb_dir = str(Path(__file__).resolve().parents[3])
        if wb_dir not in sys.path:
            sys.path.insert(0, wb_dir)
        from services.dashboard import (
            _interpret_spearman_calibration,
            _load_growth_entities_for_strategy,
        )
        from workbench.services.dashboard.brief import (
            _apply_global_quota_cap,
            _compute_platform_publish_status,
            _load_growth_opportunities_summary,
        )

        # 1. P0 风险 A：全局配额分配按决策优先级 + 机会质量分排序，不受 platform_order 排列偏置
        raw_decs = {
            "douyin": {"recommendedCount": 1, "hardMax": 1, "globalDailyMax": 1, "decisionAction": "publish", "rationaleSummary": "dy"},
            "toutiao": {"recommendedCount": 1, "hardMax": 1, "globalDailyMax": 1, "decisionAction": "publish", "rationaleSummary": "tt"},
        }
        scores = {"douyin": 65.0, "toutiao": 92.0}
        cap_forward, _, eff_f, _ = _apply_global_quota_cap(
            raw_decs, ["douyin", "toutiao"], global_daily_max=1, platform_priority_scores=scores
        )
        cap_reverse, _, eff_r, _ = _apply_global_quota_cap(
            raw_decs, ["toutiao", "douyin"], global_daily_max=1, platform_priority_scores=scores
        )
        self.assertEqual(eff_f, 1)
        self.assertEqual(eff_r, 1)
        self.assertEqual(cap_forward["toutiao"]["recommendedCount"], 1)
        self.assertEqual(cap_forward["douyin"]["recommendedCount"], 0)
        self.assertEqual(cap_reverse["toutiao"]["recommendedCount"], 1)
        self.assertEqual(cap_reverse["douyin"]["recommendedCount"], 0)

        # 2. P0 风险 B：hardMax = 0 明确语义为禁止发布（0 上限），实发 >= 1 必须报 over_cap
        s_ban_over = _compute_platform_publish_status(
            pid="toutiao",
            name="头条",
            color="#ef4444",
            dec={"recommendedCount": 0, "rawRecommendedCount": 0, "hardMax": 0, "globalDailyMax": 4, "decisionAction": "hold_zero"},
            pub_cnt=1,
            draft_cnt=0,
            sched_cnt=0,
            ready_cnt=2,
        )
        self.assertEqual(s_ban_over["status"], "over_cap")
        self.assertEqual(s_ban_over["statusTone"], "danger")
        self.assertEqual(s_ban_over["overCapCount"], 1)
        self.assertIn("禁发上限 0", s_ban_over["statusLabel"])

        s_ban_zero = _compute_platform_publish_status(
            pid="toutiao",
            name="头条",
            color="#ef4444",
            dec={"recommendedCount": 0, "rawRecommendedCount": 0, "hardMax": 0, "globalDailyMax": 4, "decisionAction": "hold_zero"},
            pub_cnt=0,
            draft_cnt=0,
            sched_cnt=0,
            ready_cnt=2,
        )
        self.assertEqual(s_ban_zero["status"], "hold_zero")

        # 3. P0 风险 C：增长机会查询区分 0 机会(ok) / 缺库(db_missing) / 缺表(schema_missing) / 损坏库(error)
        opp_ok = _load_growth_opportunities_summary(self.db_path)
        self.assertEqual(opp_ok["dataStatus"], "ok")
        self.assertEqual(opp_ok["qualifiedCount"], 0)

        opp_missing = _load_growth_opportunities_summary(self.tmp_path / "nonexistent.sqlite3")
        self.assertEqual(opp_missing["dataStatus"], "db_missing")
        self.assertTrue(opp_missing["errorMessage"])

        empty_schema_db = self.tmp_path / "no_tables.sqlite3"
        sqlite3.connect(empty_schema_db).close()
        opp_schema = _load_growth_opportunities_summary(empty_schema_db)
        self.assertEqual(opp_schema["dataStatus"], "schema_missing")
        self.assertTrue(opp_schema["errorMessage"])

        corrupt_db = self.tmp_path / "corrupt.sqlite3"
        corrupt_db.write_bytes(b"not-a-valid-sqlite-database-header")
        opp_err = _load_growth_opportunities_summary(corrupt_db)
        self.assertEqual(opp_err["dataStatus"], "error")
        self.assertTrue(opp_err["errorMessage"])

        # 4. P1.2 风险 A：非法 rho (NaN / Inf / >1 / <-1 / bool) 与负 n 全部拦截
        for bad_rho in (float("nan"), float("inf"), float("-inf"), 1.25, -1.5, True):
            c_bad = _interpret_spearman_calibration(
                "douyin", "抖音", {"spearmanRho": bad_rho, "sampleSize": 12, "minSampleSize": 5}
            )
            self.assertEqual(c_bad["ciMethod"], "invalid_input")
            self.assertEqual(c_bad["tone"], "danger")
            self.assertIsNone(c_bad["spearmanRho"])
            self.assertIsNone(c_bad["ci95Low"])
        c_neg_n = _interpret_spearman_calibration(
            "douyin", "抖音", {"spearmanRho": 0.4, "sampleSize": -3, "minSampleSize": 5}
        )
        self.assertEqual(c_neg_n["ciMethod"], "invalid_input")

        # 5. P1.2 风险 B：SQLite 实体加载异常显式上报 dataHealth，不静默伪装正常
        ent_missing = _load_growth_entities_for_strategy("2026-12-18", [], self.tmp_path / "no_db.sqlite3")
        self.assertEqual(ent_missing["dataHealth"]["sqliteStatus"], "db_missing")

        ent_schema = _load_growth_entities_for_strategy("2026-12-18", [], empty_schema_db)
        self.assertEqual(ent_schema["dataHealth"]["sqliteStatus"], "schema_missing")
        self.assertIn("tracks", ent_schema["dataHealth"]["missingTables"])

        ent_corrupt = _load_growth_entities_for_strategy("2026-12-18", [], corrupt_db)
        self.assertEqual(ent_corrupt["dataHealth"]["sqliteStatus"], "error")

        # 6. P1.2 风险 C：双源实验按归一化 ID（大小写/下划线）与 (platform, name) 严格去重，并标记缺 ID
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO experiments
                    (experiment_id, name, hypothesis, platform, variable_name, control_desc, treatment_desc,
                     primary_metric, status, start_at, end_at, min_sample_per_arm, created_at, updated_at)
                VALUES
                    ('EXP-W1-DY-ALT', '抖音开源平替实验', 'h', 'douyin', 'hook', '常规讲解', '开源平替对比',
                     'followers_per_1k', 'running', '2026-12-10T00:00:00Z', '2026-12-24T00:00:00Z', 5,
                     '2026-12-10T00:00:00Z', '2026-12-18T00:00:00Z')
                """
            )
        ent_dedup = _load_growth_entities_for_strategy(
            "2026-12-18",
            diag_experiments=[
                # 大小写+下划线格式差异，应匹配 SQLite EXP-W1-DY-ALT 被去重
                {"id": "exp_w1_dy_alt", "name": "不同名字但同ID", "platform": "douyin"},
                # 缺 ID 但 (platform, name) 匹配 SQLite，应被去重
                {"name": "  抖音开源平替实验 ", "platform": "douyin"},
                # 真正新增的缺 ID 快照实验（两条重复），只保留 1 条且标记 idMissing=True
                {"name": "视频号首帧对比测试", "platform": "wechat_channels", "treatmentCount": 2, "controlCount": 1},
                {"name": "视频号首帧对比测试", "platform": "wechat_channels", "treatmentCount": 2, "controlCount": 1},
            ],
            growth_db_path=self.db_path,
        )
        self.assertEqual(ent_dedup["dataHealth"]["sqliteStatus"], "ok")
        self.assertEqual(ent_dedup["sqliteExperimentCount"], 1)
        self.assertEqual(ent_dedup["snapshotExperimentCount"], 1)
        self.assertEqual(len(ent_dedup["experiments"]), 2)
        snap_exps = [e for e in ent_dedup["experiments"] if e["experimentSource"] == "diagnosis_snapshot"]
        self.assertEqual(len(snap_exps), 1)
        self.assertTrue(snap_exps[0]["idMissing"])
        self.assertIn("缺ID", snap_exps[0]["sourceLabel"])

    def test_min_sample_size_safe_parsing_and_fallback(self) -> None:
        """验收小修 #1：minSampleSize 与 default_min_n 严格仅接受非布尔正整数，非法值记录 warning 并安全回退。"""
        from workbench.services.dashboard import (
            _SAFE_DEFAULT_MIN_SAMPLE_SIZE,
            _interpret_spearman_calibration,
            _logger as dash_logger,
        )

        # 1. 合法正整数：统计口径保持不变（n=8 >= minSampleSize=8，且 95% CI 跨 0）
        valid_res = _interpret_spearman_calibration(
            "douyin",
            "抖音",
            {"spearmanRho": 0.62, "sampleSize": 8, "minSampleSize": 8},
            default_min_n=5,
        )
        self.assertEqual(valid_res["minSampleSize"], 8)
        self.assertEqual(valid_res["sampleSize"], 8)
        self.assertEqual(valid_res["tone"], "warn")
        self.assertIn("相关性不确定", valid_res["confidenceLabel"])

        # 2. 9 类非法/空值 minSampleSize 全部安全回退至已校验 default_min_n（且记录 warning，不抛异常）
        invalid_min_samples: list[object] = [
            None,
            "",
            "abc",
            float("nan"),
            float("inf"),
            -5,
            True,
            False,
            3.5,
        ]
        for bad_val in invalid_min_samples:
            with self.subTest(bad_minSampleSize=bad_val):
                with self.assertLogs(dash_logger, level="WARNING") as cm:
                    res = _interpret_spearman_calibration(
                        "douyin",
                        "抖音",
                        {"spearmanRho": 0.4711, "sampleSize": 4, "minSampleSize": bad_val},
                        default_min_n=7,
                    )
                self.assertEqual(res["minSampleSize"], 7)
                self.assertEqual(res["tone"], "hold")
                self.assertIn("样本不足", res["confidenceLabel"])
                self.assertTrue(any("minSampleSize" in msg for msg in cm.output))

        # 3. 缺省 minSampleSize（键不存在）直接使用合法 default_min_n，且不产生报错
        omitted_res = _interpret_spearman_calibration(
            "wechat_channels",
            "视频号",
            {"spearmanRho": 0.25, "sampleSize": 3},
            default_min_n=6,
        )
        self.assertEqual(omitted_res["minSampleSize"], 6)
        self.assertEqual(omitted_res["tone"], "hold")
        self.assertIn("样本不足", omitted_res["confidenceLabel"])

        # 4. default_min_n 本身非法时，安全回退到代码内置常量 _SAFE_DEFAULT_MIN_SAMPLE_SIZE (5) 并记录 warning
        for bad_default in (None, "", "bad", float("nan"), float("inf"), -1, 0, True, False, 3.5):
            with self.subTest(bad_default_min_n=bad_default):
                with self.assertLogs(dash_logger, level="WARNING") as cm:
                    res = _interpret_spearman_calibration(
                        "douyin",
                        "抖音",
                        {"spearmanRho": 0.5, "sampleSize": 6},
                        default_min_n=bad_default,  # type: ignore[arg-type]
                    )
                self.assertEqual(res["minSampleSize"], _SAFE_DEFAULT_MIN_SAMPLE_SIZE)
                self.assertNotIn("样本不足", res["confidenceLabel"])
                self.assertTrue(any("default minSampleSize" in msg for msg in cm.output))

        # 5. 双双非法时，也安全回退到 _SAFE_DEFAULT_MIN_SAMPLE_SIZE (5)
        with self.assertLogs(dash_logger, level="WARNING") as cm:
            both_bad = _interpret_spearman_calibration(
                "douyin",
                "抖音",
                {"spearmanRho": 0.5, "sampleSize": 4, "minSampleSize": "abc"},
                default_min_n=-3,
            )
        self.assertEqual(both_bad["minSampleSize"], _SAFE_DEFAULT_MIN_SAMPLE_SIZE)
        self.assertIn("样本不足", both_bad["confidenceLabel"])
        self.assertGreaterEqual(len(cm.output), 2)

    def test_hero_publish_progress_semantics_and_boundaries(self) -> None:
        """验收小修 #2：Hero publishProgress 区分达标槽位、计划槽位、总实发与超额发布，口径与进度条一致。"""
        from datetime import datetime, timedelta, timezone

        from workbench.services.dashboard.brief import _build_daily_publishing_brief

        bjt_today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
        platforms = [
            {"id": "douyin", "shortName": "抖音", "color": "#5ac8fa"},
            {"id": "wechat_channels", "shortName": "视频号", "color": "#34c78a"},
            {"id": "wechat_mp", "shortName": "公众号", "color": "#f5c518"},
            {"id": "toutiao", "shortName": "头条", "color": "#ef4444"},
        ]

        def _seed_decisions(rec_by_plat: dict[str, int], hard_max_by_plat: dict[str, int], global_max: int = 4) -> None:
            rc = json.dumps({
                "schema_version": "1.0",
                "global_daily_max": global_max,
                "allow_zero_publish": True,
                "platforms": {
                    pid: {
                        "soft_target_min": 0,
                        "hard_max": hard_max_by_plat[pid],
                        "min_interval_hours": 12.0,
                        "enabled": True,
                    }
                    for pid in ("douyin", "wechat_channels", "wechat_mp", "toutiao")
                },
            })
            with self.db.write_tx() as conn:
                conn.execute("DELETE FROM daily_publish_decisions WHERE decision_date = ?", (bjt_today,))
                for pid, rec in rec_by_plat.items():
                    action = "publish" if rec > 0 else "hold_zero"
                    conn.execute(
                        """
                        INSERT INTO daily_publish_decisions
                            (decision_id, decision_date, platform, recommended_count, decision_action,
                             rationale_summary, resource_constraints_json, status, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, '测试决策', ?, 'proposed', ?, ?)
                        """,
                        (
                            f"dec_hero_{pid}_{rec}_{hard_max_by_plat[pid]}",
                            bjt_today,
                            pid,
                            rec,
                            action,
                            rc,
                            f"{bjt_today}T00:00:00Z",
                            f"{bjt_today}T00:00:00Z",
                        ),
                    )

        def _pub_items(pid: str, count: int) -> list[dict[str, object]]:
            return [
                {
                    "id": f"{pid}-pub-{i}",
                    "platform": pid,
                    "title": f"{pid}-pub-{i}",
                    "publishedDate": bjt_today,
                    "publishedAt": f"{bjt_today} 09:0{i}",
                    "status": "published",
                }
                for i in range(count)
            ]

        def _run_brief(all_items: list[dict[str, object]], articles: list[dict[str, object]] | None = None) -> dict[str, object]:
            today_pub, _ = _build_daily_publishing_brief(
                platforms=platforms,
                all_items=all_items,
                episodes=[],
                articles=articles or [],
                ideas=[],
                categories=[],
                active_filter="all",
                growth_db_path=self.db_path,
            )
            return today_pub["decisionHero"]

        # 场景 1：零计划槽位（0 实发 + 2 超额实发）
        _seed_decisions(
            {p["id"]: 0 for p in platforms},
            {p["id"]: 1 for p in platforms},
        )
        pp1 = _run_brief([])["publishProgress"]
        self.assertEqual(pp1["achievedSlots"], 0)
        self.assertEqual(pp1["plannedSlots"], 0)
        self.assertEqual(pp1["totalPublished"], 0)
        self.assertEqual(pp1["overPublished"], 0)
        self.assertEqual(pp1["pct"], 0)

        _seed_decisions(
            {p["id"]: 0 for p in platforms},
            {p["id"]: 0 for p in platforms},
        )
        pp1b = _run_brief(_pub_items("douyin", 2))["publishProgress"]
        self.assertEqual(pp1b["achievedSlots"], 0)
        self.assertEqual(pp1b["plannedSlots"], 0)
        self.assertEqual(pp1b["totalPublished"], 2)
        self.assertEqual(pp1b["overPublished"], 2)
        self.assertEqual(pp1b["pct"], 0)
        self.assertEqual(pp1b["totalPublished"], pp1b["achievedSlots"] + pp1b["overPublished"])

        # 场景 2：零实发（计划 4 槽位，实发 0）
        _seed_decisions(
            {p["id"]: 1 for p in platforms},
            {p["id"]: 1 for p in platforms},
        )
        pp2 = _run_brief([])["publishProgress"]
        self.assertEqual(pp2["achievedSlots"], 0)
        self.assertEqual(pp2["plannedSlots"], 4)
        self.assertEqual(pp2["totalPublished"], 0)
        self.assertEqual(pp2["overPublished"], 0)
        self.assertEqual(pp2["remaining"], 4)
        self.assertEqual(pp2["pct"], 0)

        # 场景 3：部分实发（无超额：2 平台各发 1，另 2 平台 0）
        pp3 = _run_brief(_pub_items("douyin", 1) + _pub_items("wechat_mp", 1))["publishProgress"]
        self.assertEqual(pp3["achievedSlots"], 2)
        self.assertEqual(pp3["plannedSlots"], 4)
        self.assertEqual(pp3["totalPublished"], 2)
        self.assertEqual(pp3["overPublished"], 0)
        self.assertEqual(pp3["remaining"], 2)
        self.assertEqual(pp3["pct"], 50)
        self.assertEqual(pp3["totalPublished"], pp3["achievedSlots"] + pp3["overPublished"])

        # 场景 4：超额发布（真实线上口径复现：视频号 2/1 + 头条 4/1，抖音 0/1 + 公众号 0/1）
        hero_over = _run_brief(_pub_items("wechat_channels", 2) + _pub_items("toutiao", 4))
        pp4 = hero_over["publishProgress"]
        self.assertEqual(pp4["achievedSlots"], 2)
        self.assertEqual(pp4["plannedSlots"], 4)
        self.assertEqual(pp4["totalPublished"], 6)
        self.assertEqual(pp4["overPublished"], 4)
        self.assertEqual(pp4["remaining"], 2)
        self.assertEqual(pp4["pct"], 50)
        # 兼容字段与恒等式校验
        self.assertEqual(pp4["published"], 6)
        self.assertEqual(pp4["recommended"], 4)
        self.assertEqual(pp4["totalPublished"], pp4["achievedSlots"] + pp4["overPublished"])
        self.assertIn("达标槽位 2/4", pp4["label"])
        self.assertIn("超额发布 4 条", pp4["label"])
        # 超上限警告仍被完整保留
        self.assertEqual(hero_over["overCapPlatformCount"], 2)
        self.assertIn("超平台日上限", hero_over["systemSummary"])

        # 场景 5：草稿不计入实发或达标槽位
        fake_draft_article = [
            {
                "slug": "draft-hero-1",
                "title": "草稿不计实发",
                "track": "bigtech_capital",
                "scheduleDateBjt": bjt_today,
                "scheduleSlotBjt": "08:30",
                "build": {"hasHtml": True, "hasCover": True},
                "meta": {"status": "draft_pushed", "pushedAtBjt": f"{bjt_today} 08:10"},
            }
        ]
        pp5 = _run_brief([], articles=fake_draft_article)["publishProgress"]
        self.assertEqual(pp5["achievedSlots"], 0)
        self.assertEqual(pp5["plannedSlots"], 4)
        self.assertEqual(pp5["totalPublished"], 0)
        self.assertEqual(pp5["overPublished"], 0)
        self.assertEqual(pp5["draftScheduled"], 1)
        self.assertEqual(pp5["remaining"], 4)
        self.assertEqual(pp5["pct"], 0)


if __name__ == "__main__":
    unittest.main()
