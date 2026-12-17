"""Tests 10, 11 + 5-dim baseline isolation + ingestion_batches accounting + resource_constraints."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from workbench.services.growth.db import GrowthDB
from workbench.services.growth.migrations import MigrationRunner
from workbench.services.growth.repo import ContentRepo, IngestionBatchRepo, MetricsRepo
from workbench.services.growth.schemas import (
    ResourceConstraintValidationError,
    resolve_resource_constraints,
    validate_resource_constraints,
)


class TestMetricsBaselinesAndSchemas(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="growth_test_metrics_")
        self.db_path = Path(self._tmpdir.name) / "test_growth.sqlite3"
        self.db = GrowthDB(self.db_path)
        MigrationRunner(self.db).apply_all()
        self.batches = IngestionBatchRepo(self.db)
        self.contents = ContentRepo(self.db)
        self.metrics = MetricsRepo(self.db)

        self.batches.start_batch(batch_id="batch_1", source_name="douyin_sync", platform="douyin")
        self.contents.upsert_publication(
            pub_id="pub_dy_1",
            platform="douyin",
            platform_item_id="aweme_1001",
            title="Test Video",
            asset_type="short_video",
            length_bucket="short",
            published_at="2026-12-17T08:00:00Z",
            ingestion_batch_id="batch_1",
        )

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_10_snapshot_unique_key_enforcement(self) -> None:
        snap1 = self.metrics.insert_publication_snapshot(
            pub_id="pub_dy_1",
            obs_window="t_24h",
            source_record_key="api_20261218_0800",
            ingestion_batch_id="batch_1",
            views=1200,
        )
        self.assertIsNotNone(snap1["snapshot_id"])

        # Same (pub_id, obs_window, source_record_key) must raise IntegrityError
        with self.assertRaises(sqlite3.IntegrityError):
            self.metrics.insert_publication_snapshot(
                pub_id="pub_dy_1",
                obs_window="t_24h",
                source_record_key="api_20261218_0800",
                ingestion_batch_id="batch_1",
                views=1250,
            )

        # Different source_record_key or different obs_window must succeed
        snap2 = self.metrics.insert_publication_snapshot(
            pub_id="pub_dy_1",
            obs_window="t_24h",
            source_record_key="api_20261218_1200",
            ingestion_batch_id="batch_1",
            views=1350,
        )
        snap3 = self.metrics.insert_publication_snapshot(
            pub_id="pub_dy_1",
            obs_window="t_72h",
            source_record_key="api_20261220_0800",
            ingestion_batch_id="batch_1",
            views=2500,
        )
        self.assertNotEqual(snap1["snapshot_id"], snap2["snapshot_id"])
        self.assertNotEqual(snap2["snapshot_id"], snap3["snapshot_id"])

    def test_11_null_vs_real_zero_distinction(self) -> None:
        snap = self.metrics.insert_publication_snapshot(
            pub_id="pub_dy_1",
            obs_window="t_6h",
            source_record_key="zero_vs_null_key",
            ingestion_batch_id="batch_1",
            views=0,           # real zero observed
            likes=0,           # real zero observed
            reads=None,        # not applicable / not reported -> NULL
            completion_rate=0.0,  # real 0.0
            ctr=None,          # not reported -> NULL
        )
        self.assertEqual(snap["views"], 0)
        self.assertIsNotNone(snap["views"])
        self.assertEqual(snap["likes"], 0)
        self.assertIsNone(snap["reads"])
        self.assertEqual(snap["completion_rate"], 0.0)
        self.assertIsNone(snap["ctr"])

        # Verify SQL-level IS NULL vs = 0 distinction
        with self.db.read_conn() as conn:
            row = conn.execute(
                """
                SELECT
                    (views = 0) AS views_is_zero,
                    (views IS NULL) AS views_is_null,
                    (reads IS NULL) AS reads_is_null
                FROM publication_metrics_snapshots
                WHERE snapshot_id = ?
                """,
                (snap["snapshot_id"],),
            ).fetchone()
            self.assertEqual(row["views_is_zero"], 1)
            self.assertEqual(row["views_is_null"], 0)
            self.assertEqual(row["reads_is_null"], 1)

    def test_exact_5dim_platform_baseline_no_cross_platform_leakage(self) -> None:
        self.metrics.upsert_platform_baseline(
            baseline_id="bl_dy_sv_short_24h_30d",
            platform="douyin",
            asset_type="short_video",
            length_bucket="short",
            obs_window="t_24h",
            time_window_days=30,
            as_of_date="2026-12-17",
            sample_size=25,
            p50_primary_metric=1800.0,
        )

        # Exact 5-dim match succeeds
        hit = self.metrics.get_exact_platform_baseline(
            platform="douyin",
            asset_type="short_video",
            length_bucket="short",
            obs_window="t_24h",
            time_window_days=30,
        )
        self.assertIsNotNone(hit)
        self.assertEqual(hit["p50_primary_metric"], 1800.0)

        # Querying another platform (wechat_channels) must return None (never cross-platform mix)
        miss_platform = self.metrics.get_exact_platform_baseline(
            platform="wechat_channels",
            asset_type="short_video",
            length_bucket="short",
            obs_window="t_24h",
            time_window_days=30,
        )
        self.assertIsNone(miss_platform)

        # Querying different time_window_days must return None
        miss_window = self.metrics.get_exact_platform_baseline(
            platform="douyin",
            asset_type="short_video",
            length_bucket="short",
            obs_window="t_24h",
            time_window_days=14,
        )
        self.assertIsNone(miss_window)

    def test_ingestion_batch_accounting_invariant(self) -> None:
        # Valid finish: 10 = 7 + 2 + 1
        done = self.batches.finish_batch(
            batch_id="batch_1",
            status="partial",
            total_count=10,
            inserted_count=7,
            skipped_count=2,
            failed_count=1,
            error_summary="1 malformed row",
        )
        self.assertEqual(done["total_count"], 10)

        # Mismatching counts must fail in repo AND at SQLite CHECK constraint level
        with self.assertRaises(ValueError):
            self.batches.finish_batch(
                batch_id="batch_1",
                status="succeeded",
                total_count=10,
                inserted_count=8,
                skipped_count=2,
                failed_count=1,
            )

        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.write_tx() as conn:
                conn.execute(
                    """
                    UPDATE ingestion_batches
                    SET total_count = 99, inserted_count = 1, skipped_count = 0, failed_count = 0
                    WHERE batch_id = 'batch_1'
                    """
                )

    def test_resource_constraints_validation_and_degradation(self) -> None:
        valid = {
            "schema_version": "1.0",
            "global_daily_max": 3,
            "allow_zero_publish": True,
            "platforms": {
                "douyin": {"soft_target_min": 0, "hard_max": 2},
                "wechat_mp": {"soft_target_min": 0, "hard_max": 1},
            },
        }
        validate_resource_constraints(valid)

        # Invalid platform enum
        with self.assertRaises(ResourceConstraintValidationError):
            validate_resource_constraints({
                "schema_version": "1.0",
                "platforms": {"bilibili": {"soft_target_min": 0, "hard_max": 1}},
            })

        # Violates soft_target_min <= hard_max
        with self.assertRaises(ResourceConstraintValidationError):
            validate_resource_constraints({
                "schema_version": "1.0",
                "platforms": {"douyin": {"soft_target_min": 3, "hard_max": 1}},
            })

        # Missing config degrades safely to defaults allowing zero publishing
        fallback = resolve_resource_constraints(None)
        self.assertTrue(fallback["degraded"])
        self.assertEqual(fallback["degraded_reason"], "missing_config_fallback_to_defaults")
        self.assertEqual(fallback["constraints"]["platforms"]["douyin"]["soft_target_min"], 0)


if __name__ == "__main__":
    unittest.main()
