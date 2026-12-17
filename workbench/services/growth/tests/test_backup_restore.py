"""Tests 16, 17: Online backup verification, failure isolation, and end-to-end recovery drill."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from workbench.services.growth.db import GrowthDB
from workbench.services.growth.migrations import MigrationRunner
from workbench.services.growth.repo import (
    ContentRepo,
    DecisionRepo,
    IngestionBatchRepo,
    MarketRepo,
    MetricsRepo,
)
from workbench.services.growth.schemas import DEFAULT_RESOURCE_CONSTRAINTS
from workbench.services.growth.services import (
    BackupError,
    GrowthBackupManager,
    RestoreError,
)


class TestBackupAndRestore(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="growth_test_backup_")
        self.tmp_root = Path(self._tmpdir.name)
        self.db_path = self.tmp_root / "source_growth.sqlite3"
        self.backup_root = self.tmp_root / "backups"
        self.db = GrowthDB(self.db_path)
        MigrationRunner(self.db).apply_all()
        self.manager = GrowthBackupManager(self.backup_root)

        # Populate representative data across core & supplemental tables
        IngestionBatchRepo(self.db).start_batch(batch_id="b_bk", source_name="backup_seed", platform="douyin")
        MarketRepo(self.db).upsert_track(track_id="trk_bk", name="Backup Test Track")
        ContentRepo(self.db).upsert_content(
            content_id="cnt_bk",
            title="Backup Seed Video",
            asset_type="short_video",
            length_bucket="short",
            track_id="trk_bk",
        )
        ContentRepo(self.db).upsert_publication(
            pub_id="pub_bk",
            content_id="cnt_bk",
            platform="douyin",
            platform_item_id="dy_bk_1",
            title="Backup Seed Video",
            asset_type="short_video",
            length_bucket="short",
            published_at="2026-12-17T09:00:00Z",
            ingestion_batch_id="b_bk",
        )
        MetricsRepo(self.db).insert_publication_snapshot(
            pub_id="pub_bk",
            obs_window="t_24h",
            source_record_key="bk_k1",
            ingestion_batch_id="b_bk",
            views=3456,
            reads=None,
            likes=0,
        )
        DecisionRepo(self.db).create_daily_decision(
            decision_id="dec_bk",
            decision_date="2026-12-17",
            platform="douyin",
            recommended_count=1,
            decision_action="publish",
            rationale_summary="Seed decision",
            resource_constraints=DEFAULT_RESOURCE_CONSTRAINTS,
        )
        DecisionRepo(self.db).attach_decision_input(
            decision_id="dec_bk",
            input_type="track_state",
            input_ref_id="trk_bk",
            payload={"track": "trk_bk", "state": "exploring"},
        )

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_16_backup_verification_and_no_overwrite_on_failure(self) -> None:
        manifest = self.manager.create_backup(self.db, backup_id="good_backup_v1")
        backup_dir = self.backup_root / "good_backup_v1"

        self.assertEqual(manifest.integrity_check, "ok")
        self.assertEqual(manifest.schema_version, "0001")
        self.assertEqual(len(manifest.sha256), 64)
        self.assertEqual(manifest.table_counts["tracks"], 1)
        self.assertEqual(manifest.table_counts["decision_input_snapshots"], 1)

        # Verify succeeds on intact backup
        verified = self.manager.verify_backup(backup_dir)
        self.assertEqual(verified.sha256, manifest.sha256)

        # Attempting to reuse an existing backup_id must fail without touching good_backup_v1
        with self.assertRaises(BackupError):
            self.manager.create_backup(self.db, backup_id="good_backup_v1")
        self.assertEqual(self.manager.verify_backup(backup_dir).sha256, manifest.sha256)

        # Simulated failure mid-backup must clean up staging dir and leave good_backup_v1 intact
        with mock.patch(
            "workbench.services.growth.services.backup_restore._collect_db_metadata",
            side_effect=RuntimeError("Simulated disk failure during backup"),
        ):
            with self.assertRaises(RuntimeError):
                self.manager.create_backup(self.db, backup_id="failed_backup_v2")

        self.assertFalse((self.backup_root / "failed_backup_v2").exists())
        leftover_tmps = [p for p in self.backup_root.iterdir() if p.name.startswith(".tmp_")]
        self.assertEqual(leftover_tmps, [])
        self.assertEqual(self.manager.verify_backup(backup_dir).sha256, manifest.sha256)

        # Corrupted backup file must be rejected by verify_backup & restore_backup
        corrupted_file = backup_dir / manifest.backup_filename
        original_bytes = corrupted_file.read_bytes()
        corrupted_file.write_bytes(original_bytes[:-16] + b"CORRUPTED_BYTES!")
        with self.assertRaises(RestoreError):
            self.manager.verify_backup(backup_dir)
        with self.assertRaises(RestoreError):
            self.manager.restore_backup(backup_dir, self.tmp_root / "should_not_exist.sqlite3")
        self.assertFalse((self.tmp_root / "should_not_exist.sqlite3").exists())

    def test_17_recovery_drill_end_to_end(self) -> None:
        drill_dir = self.tmp_root / "drill_env"
        report = self.manager.run_recovery_drill(self.db, drill_work_dir=drill_dir)

        self.assertEqual(report.integrity_check, "ok")
        self.assertEqual(report.foreign_key_errors, 0)
        self.assertTrue(report.table_count_match)
        self.assertEqual(report.restored_table_counts["publication_metrics_snapshots"], 1)
        self.assertEqual(report.restored_table_counts["decision_input_snapshots"], 1)

        # Open restored DB via GrowthDB and verify exact data & NULL-vs-0 fidelity
        restored_db = GrowthDB(report.restored_db_path)
        snaps = MetricsRepo(restored_db).list_publication_snapshots("pub_bk")
        self.assertEqual(len(snaps), 1)
        self.assertEqual(snaps[0]["views"], 3456)
        self.assertEqual(snaps[0]["likes"], 0)
        self.assertIsNone(snaps[0]["reads"])

        # Verify restored decision input snapshot can still be reconstructed
        inputs = DecisionRepo(restored_db).reconstruct_decision_inputs("dec_bk")
        self.assertEqual(len(inputs), 1)
        self.assertEqual(inputs[0]["payload"], {"track": "trk_bk", "state": "exploring"})


if __name__ == "__main__":
    unittest.main()
