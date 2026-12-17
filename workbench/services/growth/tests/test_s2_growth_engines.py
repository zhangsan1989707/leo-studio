"""Unit tests for Stage 2 growth decision engines (signals, tracks, experiments, dynamic publishing)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from workbench.services.growth.db import GrowthDB
from workbench.services.growth.migrations import MigrationRunner
from workbench.services.growth.repo import (
    ContentRepo,
    DecisionRepo,
    ExperimentRepo,
    IngestionBatchRepo,
    MarketRepo,
    MetricsRepo,
)
from workbench.services.growth.services import (
    evaluate_experiment,
    evaluate_track_platform_state,
    generate_daily_publish_decision,
    ingest_local_x_scan_markdown,
    ingest_market_signals,
    promote_signals_to_opportunity,
)


class TestStage2GrowthEngines(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="growth_test_s2_")
        self.root = Path(self._tmpdir.name)
        self.db = GrowthDB(self.root / "test_growth.sqlite3")
        MigrationRunner(self.db).apply_all()

        self.batches = IngestionBatchRepo(self.db)
        self.contents = ContentRepo(self.db)
        self.metrics = MetricsRepo(self.db)
        self.market = MarketRepo(self.db)
        self.experiments = ExperimentRepo(self.db)
        self.decisions = DecisionRepo(self.db)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_market_signal_quality_gate_dedup_and_promotion(self) -> None:
        signals = [
            {"title": "High quality signal A", "source_type": "x_scan", "quality_score": 0.85, "signal_strength": 0.8},
            {"title": "Low quality noise", "source_type": "x_scan", "quality_score": 0.20, "signal_strength": 0.1},
            {"title": "High quality signal A", "source_type": "x_scan", "quality_score": 0.85, "signal_strength": 0.8},
        ]
        rep = ingest_market_signals(self.db, signals, batch_id="b_sig_1", source_name="test_scan", min_quality_score=0.4)
        self.assertEqual(rep.total_count, 3)
        self.assertEqual(rep.inserted_count, 1)
        self.assertEqual(rep.skipped_count, 2)
        self.assertEqual(rep.skipped_low_quality, 1)
        self.assertEqual(rep.skipped_duplicate, 1)
        self.assertEqual(rep.failed_count, 0)

        # Parse & ingest markdown x-scan report
        md_file = self.root / "2026-12-17.md"
        md_file.write_text(
            "# Daily Scan\n\n## 1. AI 本地化工作流提效 3 倍\n详细观察内容超过六十个字符用于质量打分检验 https://example.com/post1\n",
            encoding="utf-8",
        )
        md_rep = ingest_local_x_scan_markdown(self.db, md_file)
        self.assertEqual(md_rep.inserted_count, 1)

        with self.db.read_conn() as conn:
            sig_ids = [r[0] for r in conn.execute("SELECT signal_id FROM market_signals").fetchall()]

        opp = promote_signals_to_opportunity(
            self.db,
            need_id="need_1",
            need_title="降低 AI 工具成本",
            intent_type="solve_problem",
            signal_ids=sig_ids,
            opportunity_id="opp_1",
            opportunity_title="本地免费替代方案实测",
            demand_score=85.0,
            competition_score=30.0,
            target_platform="douyin",
            track_id="trk_ai_tools",
            track_name="AI 效率工具",
        )
        # 0.65 * 85 + 0.35 * (100 - 30) = 55.25 + 24.5 = 79.75
        self.assertAlmostEqual(opp["overall_score"], 79.75, places=2)

    def test_track_discovery_per_platform_state_isolation(self) -> None:
        self.batches.start_batch(batch_id="b_trk", source_name="seed")
        self.market.upsert_track(track_id="trk_math", name="反常识数学")

        # Set Douyin exact 5-dim baseline: p50=500, p75=800
        self.metrics.upsert_platform_baseline(
            baseline_id="bl_dy_math",
            platform="douyin",
            asset_type="short_video",
            length_bucket="unknown",
            obs_window="t_14d",
            time_window_days=30,
            as_of_date="2026-12-17",
            sample_size=20,
            p50_primary_metric=500.0,
            p75_primary_metric=800.0,
        )

        # Seed 6 publications on Douyin where 4 beat p75=800 -> win_rate = 4/6 = 0.6667 -> 'promising'
        for idx, views in enumerate([900, 1200, 1500, 1100, 400, 300], start=1):
            cid = f"cnt_m_{idx}"
            pid = f"pub_dy_m_{idx}"
            self.contents.upsert_content(
                content_id=cid,
                title=f"Math Ep {idx}",
                asset_type="short_video",
                length_bucket="unknown",
                track_id="trk_math",
            )
            self.contents.upsert_publication(
                pub_id=pid,
                content_id=cid,
                platform="douyin",
                platform_item_id=pid,
                title=f"Math Ep {idx}",
                asset_type="short_video",
                length_bucket="unknown",
                published_at=f"2026-12-1{idx} 10:00",
                match_confidence="exact",
                ingestion_batch_id="b_trk",
            )
            self.metrics.insert_publication_snapshot(
                pub_id=pid,
                obs_window="t_14d",
                source_record_key=f"k_{idx}",
                ingestion_batch_id="b_trk",
                views=views,
            )

        dy_eval = evaluate_track_platform_state(
            self.db,
            track_id="trk_math",
            platform="douyin",
            as_of_date="2026-12-17",
        )
        self.assertEqual(dy_eval.state, "promising")
        self.assertEqual(dy_eval.sample_publications, 6)
        self.assertAlmostEqual(dy_eval.win_rate or 0.0, 4 / 6, places=4)
        self.assertEqual(dy_eval.baseline_mode, "exact_5dim")

        # Same track on wechat_channels has 0 publications -> strictly 'untested' (no cross-platform leakage!)
        wc_eval = evaluate_track_platform_state(
            self.db,
            track_id="trk_math",
            platform="wechat_channels",
            as_of_date="2026-12-17",
        )
        self.assertEqual(wc_eval.state, "untested")
        self.assertEqual(wc_eval.sample_publications, 0)

    def test_experiment_engine_sample_gate_and_win_verdict(self) -> None:
        self.batches.start_batch(batch_id="b_exp2", source_name="seed")
        self.experiments.create_experiment(
            experiment_id="exp_hook_v2",
            name="Hook A/B",
            hypothesis="Question hook lifts views >= 1.3x",
            platform="douyin",
            variable_name="hook",
            control_desc="Statement",
            treatment_desc="Question",
            primary_metric="views",
            start_at="2026-12-10T00:00:00Z",
            end_at="2026-12-30T00:00:00Z",
            status="running",
            min_sample_per_arm=2,
        )

        # Enroll 2 per arm but only observe 1 control -> must be insufficient_sample
        for arm, views_list in (("control", [500, 600]), ("treatment", [1000, 1200])):
            for i, v in enumerate(views_list, start=1):
                pid = f"pub_e_{arm}_{i}"
                self.contents.upsert_publication(
                    pub_id=pid,
                    platform="douyin",
                    platform_item_id=pid,
                    title=pid,
                    asset_type="short_video",
                    length_bucket="short",
                    published_at="2026-12-15 10:00",
                    ingestion_batch_id="b_exp2",
                )
                snap = self.metrics.insert_publication_snapshot(
                    pub_id=pid,
                    obs_window="t_24h",
                    source_record_key=f"sk_{pid}",
                    ingestion_batch_id="b_exp2",
                    views=v,
                )
                asgn = self.experiments.assign_sample(
                    experiment_id="exp_hook_v2",
                    platform="douyin",
                    arm=arm,
                    pub_id=pid,
                    assignment_status="published",
                )
                # Leave control #2 unobserved first
                if not (arm == "control" and i == 2):
                    self.experiments.bind_observation_snapshot(
                        assignment_id=asgn["assignment_id"],
                        obs_snapshot_id=snap["snapshot_id"],
                    )
                else:
                    self._pending_asgn_id = asgn["assignment_id"]
                    self._pending_snap_id = snap["snapshot_id"]

        res_insufficient = evaluate_experiment(self.db, experiment_id="exp_hook_v2")
        self.assertEqual(res_insufficient.verdict, "insufficient_sample")

        # Observe control #2 -> control median=550, treatment median=1100 -> 2.0x -> win!
        self.experiments.bind_observation_snapshot(
            assignment_id=self._pending_asgn_id,
            obs_snapshot_id=self._pending_snap_id,
        )
        res_win = evaluate_experiment(self.db, experiment_id="exp_hook_v2")
        self.assertEqual(res_win.verdict, "win")
        self.assertEqual(res_win.control_median, 550.0)
        self.assertEqual(res_win.treatment_median, 1100.0)
        self.assertEqual(res_win.lift_ratio, 2.0)

    def test_dynamic_publish_decision_hold_zero_scale_up_and_immutable_audit(self) -> None:
        archive_dir = self.root / "decision_archives"

        # 1. Zero qualified opportunities + missing config -> degrades safely & recommends 0 (hold_zero)
        zero_out = generate_daily_publish_decision(
            self.db,
            decision_id="dec_zero_dy",
            decision_date="2026-12-17",
            platform="douyin",
            resource_constraints=None,
            archive_dir=archive_dir,
        )
        self.assertEqual(zero_out.recommended_count, 0)
        self.assertEqual(zero_out.decision_action, "hold_zero")
        self.assertTrue(zero_out.degraded_config)
        self.assertEqual(len(zero_out.input_snapshot_hashes), 5)

        # Verify all 5 snapshots + archive files pass SHA-256 verification
        for sha in zero_out.input_snapshot_hashes.values():
            v = self.decisions.verify_input_snapshot(sha, strict=True)
            self.assertTrue(v.ok)
            self.assertEqual(v.archive_status, "ok")

        # 2. Add 2 high-conviction opportunities (>= 80) on wechat_mp with hard_max=2 -> scale_up to 2
        self.market.upsert_opportunity(
            opportunity_id="opp_hi_1",
            title="High Value Opp 1",
            target_platform="wechat_mp",
            overall_score=86.0,
            status="approved",
        )
        self.market.upsert_opportunity(
            opportunity_id="opp_hi_2",
            title="High Value Opp 2",
            target_platform="wechat_mp",
            overall_score=82.0,
            status="approved",
        )
        custom_rc = {
            "schema_version": "1.0",
            "global_daily_max": 4,
            "allow_zero_publish": True,
            "platforms": {
                "wechat_mp": {"soft_target_min": 0, "hard_max": 2, "enabled": True},
            },
        }
        up_out = generate_daily_publish_decision(
            self.db,
            decision_id="dec_up_mp",
            decision_date="2026-12-17",
            platform="wechat_mp",
            resource_constraints=custom_rc,
            archive_dir=archive_dir,
        )
        self.assertEqual(up_out.recommended_count, 2)
        self.assertEqual(up_out.decision_action, "scale_up")

        # Mutate opportunity later -> historical decision inputs must still reconstruct original state!
        self.market.upsert_opportunity(
            opportunity_id="opp_hi_1",
            title="Mutated Title Later",
            target_platform="wechat_mp",
            overall_score=10.0,
            status="expired",
        )
        reconstructed = self.decisions.reconstruct_decision_inputs("dec_up_mp")
        sig_slice = [r for r in reconstructed if r["input_type"] == "market_signal_set"][0]
        orig_titles = [o["title"] for o in sig_slice["payload"]["opportunities"]]
        self.assertIn("High Value Opp 1", orig_titles)


if __name__ == "__main__":
    unittest.main()
