"""Unit tests for S1.4: 5-dimension baselines, Spearman calibration, and incremental sync bridge."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from workbench.services.growth.db import GrowthDB
from workbench.services.growth.migrations import MigrationRunner
from workbench.services.growth.repo import ContentRepo, IngestionBatchRepo, MetricsRepo
from workbench.services.growth.services import (
    compute_platform_baselines,
    compute_spearman_rho,
    sync_snapshots_and_refresh_baselines,
)


class TestS14BaselinesAndCalibration(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="growth_test_s14_")
        self.root = Path(self._tmpdir.name)
        self.db = GrowthDB(self.root / "test_growth.sqlite3")
        MigrationRunner(self.db).apply_all()

        self.batches = IngestionBatchRepo(self.db)
        self.contents = ContentRepo(self.db)
        self.metrics = MetricsRepo(self.db)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_5dim_baseline_calculation_and_null_vs_zero_accuracy(self) -> None:
        self.batches.start_batch(batch_id="b1", source_name="test")

        # 3 Douyin short_video publications within 14 days of 2026-12-17
        for idx, (views, nf, comp) in enumerate(
            [(100, 0, 0.10), (300, 2, 0.20), (500, None, None)], start=1
        ):
            pid = f"dy_{idx}"
            self.contents.upsert_publication(
                pub_id=pid,
                platform="douyin",
                platform_item_id=pid,
                title=f"DY Video {idx}",
                asset_type="short_video",
                length_bucket="short",
                published_at=f"2026-12-1{idx} 10:00",
                ingestion_batch_id="b1",
            )
            self.metrics.insert_publication_snapshot(
                pub_id=pid,
                obs_window="t_7d",
                source_record_key=f"k_{idx}",
                ingestion_batch_id="b1",
                captured_at="2026-12-17 12:00:00",
                views=views,
                reads=None,
                new_followers=nf,
                completion_rate=comp,
            )

        # 1 WeChat MP article -> must stay strictly isolated from Douyin
        self.contents.upsert_publication(
            pub_id="mp_1",
            platform="wechat_mp",
            platform_item_id="mp_1",
            title="MP Article 1",
            asset_type="article",
            length_bucket="medium",
            published_at="2026-12-15 09:00",
            ingestion_batch_id="b1",
        )
        self.metrics.insert_publication_snapshot(
            pub_id="mp_1",
            obs_window="t_72h",
            source_record_key="k_mp1",
            ingestion_batch_id="b1",
            captured_at="2026-12-17 12:00:00",
            views=None,
            reads=250,
            new_followers=None,
            completion_rate=None,
        )

        rep = compute_platform_baselines(self.db, as_of_date="2026-12-17", time_window_days_list=(14,))
        self.assertEqual(rep.buckets_written, 2)
        self.assertEqual(rep.cold_start_buckets, 2)

        dy_bl = self.metrics.get_exact_platform_baseline(
            platform="douyin",
            asset_type="short_video",
            length_bucket="short",
            obs_window="t_7d",
            time_window_days=14,
            as_of_date="2026-12-17",
        )
        self.assertIsNotNone(dy_bl)
        self.assertEqual(dy_bl["sample_size"], 3)
        self.assertEqual(dy_bl["p50_primary_metric"], 300.0)
        # new_followers non-NULL values are [0, 2] -> median = 1.0 (NOT diluted by NULL!)
        self.assertEqual(dy_bl["p50_new_followers"], 1.0)
        # completion_rate non-NULL values are [0.10, 0.20] -> mean = 0.15
        self.assertAlmostEqual(dy_bl["mean_completion_rate"], 0.15, places=6)

        mp_bl = self.metrics.get_exact_platform_baseline(
            platform="wechat_mp",
            asset_type="article",
            length_bucket="medium",
            obs_window="t_72h",
            time_window_days=14,
            as_of_date="2026-12-17",
        )
        self.assertIsNotNone(mp_bl)
        self.assertEqual(mp_bl["p50_primary_metric"], 250.0)
        self.assertIsNone(mp_bl["p50_new_followers"])

        # Cross-platform query must return None
        self.assertIsNone(
            self.metrics.get_exact_platform_baseline(
                platform="wechat_channels",
                asset_type="short_video",
                length_bucket="short",
                obs_window="t_7d",
                time_window_days=14,
            )
        )

    def test_spearman_rho_exact_monotonic_and_constant(self) -> None:
        self.assertEqual(compute_spearman_rho([(1, 10), (2, 20), (3, 30), (4, 40)]), 1.0)
        self.assertEqual(compute_spearman_rho([(1, 40), (2, 30), (3, 20), (4, 10)]), -1.0)
        self.assertIsNone(compute_spearman_rho([(5, 10), (5, 20), (5, 30)]))

    def test_incremental_sync_bridge_idempotency(self) -> None:
        snap_dir = self.root / "out" / "analytics" / "snapshots"
        snap_dir.mkdir(parents=True)
        (snap_dir / "2026-12-17.json").write_text(
            json.dumps({
                "updatedAt": "2026-12-17 12:00:00",
                "liveCache": {
                    "toutiao": {
                        "account": {"followers": 0, "totalPublished": 1},
                        "items": [
                            {
                                "id": "tt_1",
                                "externalId": "1",
                                "title": "测试头条文章",
                                "publishedAt": "2026-12-16 10:00",
                                "updatedAt": "2026-12-17 12:00:00",
                                "views": 88,
                                "likes": 1,
                                "coverCtr": 12.5,
                                "contentType": "article",
                            }
                        ],
                    }
                },
            }, ensure_ascii=False),
            encoding="utf-8",
        )

        res1 = sync_snapshots_and_refresh_baselines(self.db, self.root)
        self.assertEqual(res1.as_of_date, "2026-12-17")
        self.assertEqual(res1.migration.metric_snapshots_inserted, 1)
        self.assertGreaterEqual(res1.baselines.buckets_written, 1)

        res2 = sync_snapshots_and_refresh_baselines(self.db, self.root)
        self.assertEqual(res2.migration.metric_snapshots_inserted, 0)
        self.assertEqual(res2.migration.metric_snapshots_skipped, 1)


if __name__ == "__main__":
    unittest.main()
