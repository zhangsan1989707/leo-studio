"""Tests 12, 13, 14, 15: Decision snapshots (SHA-256, immutability, archive) and experiment sample constraints."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from workbench.services.growth.db import GrowthDB
from workbench.services.growth.migrations import MigrationRunner
from workbench.services.growth.repo import (
    ContentRepo,
    DecisionRepo,
    ExperimentConflictError,
    ExperimentRepo,
    IngestionBatchRepo,
    MetricsRepo,
    SnapshotIntegrityError,
    canonicalize_json_payload,
)
from workbench.services.growth.schemas import DEFAULT_RESOURCE_CONSTRAINTS


class TestDecisionsAndExperiments(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="growth_test_dec_exp_")
        self.tmp_root = Path(self._tmpdir.name)
        self.db_path = self.tmp_root / "test_growth.sqlite3"
        self.archive_dir = self.tmp_root / "snapshot_archives"
        self.db = GrowthDB(self.db_path)
        MigrationRunner(self.db).apply_all()

        self.batches = IngestionBatchRepo(self.db)
        self.contents = ContentRepo(self.db)
        self.metrics = MetricsRepo(self.db)
        self.decisions = DecisionRepo(self.db)
        self.experiments = ExperimentRepo(self.db)

        self.batches.start_batch(batch_id="b_exp", source_name="test_sync")

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_12_decision_snapshot_canonical_json_sha256_and_archive(self) -> None:
        payload_a = {"b": 2, "a": "中文测试", "nested": {"y": True, "x": 1}}
        payload_b = {"nested": {"x": 1, "y": True}, "a": "中文测试", "b": 2}

        canon_a, raw_a, sha_a = canonicalize_json_payload(payload_a)
        canon_b, raw_b, sha_b = canonicalize_json_payload(payload_b)

        expected_str = json.dumps(payload_a, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        expected_sha = hashlib.sha256(expected_str.encode("utf-8")).hexdigest()

        self.assertEqual(canon_a, expected_str)
        self.assertEqual(canon_a, canon_b)
        self.assertEqual(raw_a, raw_b)
        self.assertEqual(sha_a, expected_sha)
        self.assertEqual(sha_b, expected_sha)
        self.assertIn("中文测试", canon_a)  # ensure_ascii=False verified

        # Save decision + input snapshot with external archive
        self.decisions.create_daily_decision(
            decision_id="dec_20261217_dy",
            decision_date="2026-12-17",
            platform="douyin",
            recommended_count=0,
            decision_action="hold_zero",
            rationale_summary="No high-confidence opportunity today",
            resource_constraints=DEFAULT_RESOURCE_CONSTRAINTS,
        )
        di = self.decisions.attach_decision_input(
            decision_id="dec_20261217_dy",
            input_type="config_version",
            input_ref_id="cfg_v1",
            payload=payload_a,
            archive_dir=self.archive_dir,
        )
        self.assertEqual(di["snapshot_sha256"], expected_sha)

        # Verify DB + archive OK
        ok_res = self.decisions.verify_input_snapshot(expected_sha, strict=True)
        self.assertTrue(ok_res.ok)
        self.assertEqual(ok_res.archive_status, "ok")

        # Reconstruct exact historical input
        reconstructed = self.decisions.reconstruct_decision_inputs("dec_20261217_dy")
        self.assertEqual(len(reconstructed), 1)
        self.assertEqual(reconstructed[0]["payload"], payload_a)

        # Tamper with archive file -> must report archive_hash_mismatch and raise in strict mode
        archive_file = Path(ok_res.archive_path)  # type: ignore[arg-type]
        archive_file.write_text('{"tampered":true}', encoding="utf-8")
        mismatch_res = self.decisions.verify_input_snapshot(expected_sha, strict=False)
        self.assertFalse(mismatch_res.ok)
        self.assertEqual(mismatch_res.archive_status, "archive_hash_mismatch")
        with self.assertRaises(SnapshotIntegrityError):
            self.decisions.verify_input_snapshot(expected_sha, strict=True)

        # Delete archive file -> must report archive_missing and raise in strict mode
        archive_file.unlink()
        missing_res = self.decisions.verify_input_snapshot(expected_sha, strict=False)
        self.assertFalse(missing_res.ok)
        self.assertEqual(missing_res.archive_status, "archive_missing")
        with self.assertRaises(SnapshotIntegrityError):
            self.decisions.verify_input_snapshot(expected_sha, strict=True)

    def test_13_decision_snapshot_immutable_triggers(self) -> None:
        snap = self.decisions.save_input_snapshot(
            payload_type="platform_baseline",
            payload={"platform": "douyin", "p50_views": 2000},
        )
        sha = snap["snapshot_sha256"]

        # Direct UPDATE must be aborted by BEFORE UPDATE trigger
        with self.assertRaises(sqlite3.IntegrityError) as ctx_upd:
            with self.db.write_tx() as conn:
                conn.execute(
                    "UPDATE decision_input_snapshots SET canonical_json = '{}' WHERE snapshot_sha256 = ?",
                    (sha,),
                )
        self.assertIn("immutable", str(ctx_upd.exception).lower())

        # Direct DELETE must be aborted by BEFORE DELETE trigger
        with self.assertRaises(sqlite3.IntegrityError) as ctx_del:
            with self.db.write_tx() as conn:
                conn.execute(
                    "DELETE FROM decision_input_snapshots WHERE snapshot_sha256 = ?",
                    (sha,),
                )
        self.assertIn("immutable", str(ctx_del.exception).lower())

    def test_14_experiment_sample_dedup_and_status_separation(self) -> None:
        self.experiments.create_experiment(
            experiment_id="exp_hook_dy",
            name="Hook Style Test",
            hypothesis="Question hook increases 24h views",
            platform="douyin",
            variable_name="hook_style",
            control_desc="Statement hook",
            treatment_desc="Question hook",
            primary_metric="views",
            start_at="2026-12-17T00:00:00Z",
            end_at="2026-12-24T00:00:00Z",
            status="running",
        )
        self.contents.upsert_publication(
            pub_id="pub_dy_exp1",
            platform="douyin",
            platform_item_id="dy_exp_1",
            title="Exp Video 1",
            asset_type="short_video",
            length_bucket="short",
            published_at="2026-12-18T10:00:00Z",
            ingestion_batch_id="b_exp",
        )

        # Enrolled-only item (not yet published)
        self.experiments.assign_sample(
            experiment_id="exp_hook_dy",
            platform="douyin",
            arm="control",
            assignment_status="enrolled",
        )
        # Published item
        a_pub = self.experiments.assign_sample(
            experiment_id="exp_hook_dy",
            platform="douyin",
            arm="treatment",
            pub_id="pub_dy_exp1",
            assignment_status="published",
            published_at="2026-12-18T10:00:00Z",
        )

        # Duplicate pub_id in same experiment & platform must fail!
        with self.assertRaises(sqlite3.IntegrityError):
            self.experiments.assign_sample(
                experiment_id="exp_hook_dy",
                platform="douyin",
                arm="treatment",
                pub_id="pub_dy_exp1",
                assignment_status="published",
            )

        # Multiple metric snapshots for the same pub_id do NOT create extra experiment samples
        s1 = self.metrics.insert_publication_snapshot(
            pub_id="pub_dy_exp1",
            obs_window="t_6h",
            source_record_key="k1",
            ingestion_batch_id="b_exp",
            views=500,
        )
        s2 = self.metrics.insert_publication_snapshot(
            pub_id="pub_dy_exp1",
            obs_window="t_24h",
            source_record_key="k2",
            ingestion_batch_id="b_exp",
            views=1800,
        )
        self.experiments.bind_observation_snapshot(
            assignment_id=a_pub["assignment_id"],
            obs_snapshot_id=s1["snapshot_id"],
        )
        self.experiments.bind_observation_snapshot(
            assignment_id=a_pub["assignment_id"],
            obs_snapshot_id=s2["snapshot_id"],
        )

        counts = self.experiments.get_sample_counts("exp_hook_dy")
        # control: 1 enrolled, 0 published, 0 valid_observed
        self.assertEqual(counts["control"], {"enrolled_count": 1, "published_count": 0, "valid_observed_count": 0})
        # treatment: 1 enrolled, 1 published, 1 valid_observed (NOT 2 despite 2 metric snapshots!)
        self.assertEqual(counts["treatment"], {"enrolled_count": 1, "published_count": 1, "valid_observed_count": 1})

    def test_15_cross_platform_experiment_independence_and_overlap_rules(self) -> None:
        # Same content published to both douyin and wechat_channels
        self.contents.upsert_content(
            content_id="cnt_multi_1",
            title="Multi-Platform Episode",
            asset_type="short_video",
            length_bucket="short",
        )
        self.contents.upsert_publication(
            pub_id="pub_dy_m1",
            content_id="cnt_multi_1",
            platform="douyin",
            platform_item_id="dy_m1",
            title="Multi-Platform Episode",
            asset_type="short_video",
            length_bucket="short",
            published_at="2026-12-18T09:00:00Z",
            ingestion_batch_id="b_exp",
        )
        self.contents.upsert_publication(
            pub_id="pub_wc_m1",
            content_id="cnt_multi_1",
            platform="wechat_channels",
            platform_item_id="wc_m1",
            title="Multi-Platform Episode",
            asset_type="short_video",
            length_bucket="short",
            published_at="2026-12-18T09:05:00Z",
            ingestion_batch_id="b_exp",
        )

        # Running experiment on douyin (Dec 17 - Dec 24)
        self.experiments.create_experiment(
            experiment_id="exp_dy_1",
            name="DY Cover Test",
            hypothesis="High contrast cover wins",
            platform="douyin",
            variable_name="cover_style",
            control_desc="A",
            treatment_desc="B",
            primary_metric="views",
            start_at="2026-12-17T00:00:00Z",
            end_at="2026-12-24T00:00:00Z",
            status="running",
        )

        # Overlapping running experiment on DIFFERENT platform (wechat_channels) -> ALLOWED!
        self.experiments.create_experiment(
            experiment_id="exp_wc_1",
            name="WC Cover Test",
            hypothesis="High contrast cover wins on WC",
            platform="wechat_channels",
            variable_name="cover_style",
            control_desc="A",
            treatment_desc="B",
            primary_metric="views",
            start_at="2026-12-17T00:00:00Z",
            end_at="2026-12-24T00:00:00Z",
            status="running",
        )

        # Non-overlapping running experiment on SAME platform & variable (Dec 25 - Dec 31) -> ALLOWED!
        self.experiments.create_experiment(
            experiment_id="exp_dy_2_non_overlap",
            name="DY Cover Test Next Week",
            hypothesis="Follow-up test",
            platform="douyin",
            variable_name="cover_style",
            control_desc="A",
            treatment_desc="C",
            primary_metric="views",
            start_at="2026-12-25T00:00:00Z",
            end_at="2026-12-31T00:00:00Z",
            status="running",
        )

        # Overlapping running experiment on SAME platform & variable (Dec 20 - Dec 26) -> CONFLICT!
        with self.assertRaises(ExperimentConflictError):
            self.experiments.create_experiment(
                experiment_id="exp_dy_conflict",
                name="Conflicting DY Cover Test",
                hypothesis="Conflicts with exp_dy_1",
                platform="douyin",
                variable_name="cover_style",
                control_desc="A",
                treatment_desc="D",
                primary_metric="views",
                start_at="2026-12-20T00:00:00Z",
                end_at="2026-12-26T00:00:00Z",
                status="running",
            )

        # Assign cross-platform publications independently
        self.experiments.assign_sample(
            experiment_id="exp_dy_1",
            platform="douyin",
            arm="treatment",
            content_id="cnt_multi_1",
            pub_id="pub_dy_m1",
            assignment_status="published",
        )
        self.experiments.assign_sample(
            experiment_id="exp_wc_1",
            platform="wechat_channels",
            arm="treatment",
            content_id="cnt_multi_1",
            pub_id="pub_wc_m1",
            assignment_status="published",
        )
        self.assertEqual(self.experiments.get_sample_counts("exp_dy_1")["treatment"]["published_count"], 1)
        self.assertEqual(self.experiments.get_sample_counts("exp_wc_1")["treatment"]["published_count"], 1)


if __name__ == "__main__":
    unittest.main()
