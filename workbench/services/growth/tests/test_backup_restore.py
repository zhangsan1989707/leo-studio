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

    def test_18_restore_safety_protocol_overwrite_wal_rollback_and_locking(self) -> None:
        """S1.2.4 P0: 覆盖恢复安全协议全场景（拒覆、应急副本、暂存/替换/终验异常、回滚成功/失败保现场、WAL、双锁互斥）。"""
        import sqlite3
        import threading
        import time

        from workbench.services.growth.services import backup_restore as br_mod

        manifest = self.manager.create_backup(self.db, backup_id="safe_v1")
        backup_dir = self.backup_root / "safe_v1"

        # 1. 正常恢复到全新目标路径
        target_path = (self.tmp_root / "live_target.sqlite3").resolve()
        restored_m = self.manager.restore_backup(backup_dir, target_path, overwrite=False)
        self.assertEqual(restored_m.sha256, manifest.sha256)
        self.assertTrue(target_path.exists())

        # 2. 默认 overwrite=False 拒绝覆盖已存在目标库
        with self.assertRaises(RestoreError):
            self.manager.restore_backup(backup_dir, target_path)

        # 在目标库写入一条新数据，形成与 backup_dir (safe_v1) 不同的原库状态，同时产生 WAL/SHM
        target_db = GrowthDB(target_path)
        MarketRepo(target_db).upsert_track(track_id="trk_only_in_target", name="Only In Target")

        # 3. 应急副本完整性校验失败 -> 中止恢复，原库完整不受影响
        orig_collect = br_mod._collect_db_metadata

        def _fail_emergency(path: Path):
            if path.name.startswith(".pre_restore_"):
                return ("0001", "corrupted_emergency", {}, 0)
            return orig_collect(path)

        with mock.patch.object(br_mod, "_collect_db_metadata", side_effect=_fail_emergency):
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, target_path, overwrite=True)
            self.assertIn("Emergency backup", str(ctx.exception))
        with target_db.read_conn() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_only_in_target'").fetchone()
            )
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".pre_restore_")], [])

        # 4. 暂存阶段异常 -> 原库完好，临时文件已清理
        def _fail_staged(path: Path):
            if path.name.startswith(".restore_tmp_"):
                return ("0001", "staged_corrupt", {}, 0)
            return orig_collect(path)

        with mock.patch.object(br_mod, "_collect_db_metadata", side_effect=_fail_staged):
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, target_path, overwrite=True)
            self.assertIn("Staged restore", str(ctx.exception))
        with target_db.read_conn() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_only_in_target'").fetchone()
            )
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".restore_tmp_")], [])

        # 5. 原子替换异常 -> 触发通过独立暂存文件的安全回滚，原库完好
        real_replace = br_mod._atomic_replace
        replace_calls = {"n": 0}

        def _fail_first_replace(src: Path, dst: Path) -> None:
            replace_calls["n"] += 1
            if replace_calls["n"] == 1:
                raise OSError("Simulated atomic replace failure")
            real_replace(src, dst)

        with mock.patch.object(br_mod, "_atomic_replace", side_effect=_fail_first_replace):
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, target_path, overwrite=True)
            self.assertIn("safely rolled back", str(ctx.exception))
        with target_db.read_conn() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_only_in_target'").fetchone()
            )
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".pre_restore_")], [])

        # 6. 替换后终验失败 -> 回滚成功（使用独立 .rollback_tmp_，不直接消耗应急副本）
        post_calls = {"n": 0}

        def _fail_post_restore_once(path: Path):
            if path == target_path and post_calls["n"] == 0:
                post_calls["n"] += 1
                return ("0001", "post_restore_corrupt", {}, 0)
            return orig_collect(path)

        with mock.patch.object(br_mod, "_collect_db_metadata", side_effect=_fail_post_restore_once):
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, target_path, overwrite=True)
            self.assertIn("safely rolled back", str(ctx.exception))
        with target_db.read_conn() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_only_in_target'").fetchone()
            )
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".rollback_tmp_")], [])

        # 7. 回滚也失败 -> 严禁继续清理，完整保留目标库、应急副本及现场，报错列出路径
        preserve_dir = (self.tmp_root / "preserve_scene").resolve()
        preserve_dir.mkdir()
        preserve_target = preserve_dir / "preserve_target.sqlite3"
        self.manager.restore_backup(backup_dir, preserve_target, overwrite=False)
        MarketRepo(GrowthDB(preserve_target)).upsert_track(track_id="trk_preserve", name="Preserve Me")

        def _fail_restore_and_rollback(path: Path):
            if path == preserve_target:
                return ("0001", "post_restore_corrupt", {}, 0)
            if path.name.startswith(".rollback_tmp_"):
                return ("0001", "rollback_staged_corrupt", {}, 0)
            return orig_collect(path)

        with mock.patch.object(br_mod, "_collect_db_metadata", side_effect=_fail_restore_and_rollback):
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, preserve_target, overwrite=True)
            msg = str(ctx.exception)
            self.assertIn("rollback failed", msg)
            self.assertIn("emergency_backup=", msg)
        em_files = [p for p in preserve_dir.iterdir() if p.name.startswith(".pre_restore_")]
        rb_files = [p for p in preserve_dir.iterdir() if p.name.startswith(".rollback_tmp_")]
        self.assertEqual(len(em_files), 1)
        self.assertEqual(len(rb_files), 1)
        # 应急副本本身未被消耗且仍可读出原库数据
        em_db = GrowthDB(em_files[0])
        with em_db.read_conn() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_preserve'").fetchone()
            )

        # 8. WAL/SHM 活跃外部连接拒绝覆盖：外部未遵循 GrowthDB 锁协议的连接持有写事务/WAL 时拒绝覆盖
        ext_conn = sqlite3.connect(str(target_path), isolation_level=None)
        try:
            ext_conn.execute("BEGIN IMMEDIATE;")
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, target_path, overwrite=True)
            self.assertIn("active SQLite writer", str(ctx.exception))
        finally:
            if ext_conn.in_transaction:
                ext_conn.execute("ROLLBACK;")
            ext_conn.close()

        # 外部活跃只读事务钉住 WAL 帧（PRAGMA wal_checkpoint(TRUNCATE) 返回 busy=1）时也必须拒绝覆盖
        reader_conn = sqlite3.connect(str(target_path), isolation_level=None)
        try:
            reader_conn.execute("BEGIN;")
            reader_conn.execute("SELECT COUNT(*) FROM tracks;").fetchone()
            MarketRepo(target_db).upsert_track(track_id="trk_wal_pinned", name="WAL Pinned")
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, target_path, overwrite=True)
            self.assertTrue(
                "WAL checkpoint" in str(ctx.exception) or "WAL sidecar" in str(ctx.exception),
                msg=f"Unexpected error: {ctx.exception}",
            )
        finally:
            if reader_conn.in_transaction:
                reader_conn.execute("ROLLBACK;")
            reader_conn.close()

        # 9. 并发写入与恢复双锁互斥：GrowthDB.write_tx() 持有 write_lock 期间，restore_backup 必须等待其提交后再安全覆盖
        events: list[str] = []
        tx_entered = threading.Event()
        errors: list[BaseException] = []

        def _hold_write_tx() -> None:
            try:
                with target_db.write_tx() as conn:
                    events.append("write_start")
                    tx_entered.set()
                    conn.execute(
                        "INSERT INTO tracks (track_id, name, created_at, updated_at) "
                        "VALUES ('trk_before_restore', 'Before Restore', '2026-12-17T00:00:00Z', '2026-12-17T00:00:00Z')"
                    )
                    time.sleep(0.15)
                    events.append("write_commit")
            except BaseException as exc:
                errors.append(exc)
                tx_entered.set()

        t = threading.Thread(target=_hold_write_tx)
        t.start()
        try:
            self.assertTrue(tx_entered.wait(timeout=5.0))
            self.manager.restore_backup(backup_dir, target_path, overwrite=True)
            events.append("restore_done")
        finally:
            t.join()

        self.assertEqual(errors, [])
        self.assertEqual(events, ["write_start", "write_commit", "restore_done"])
        with target_db.read_conn() as conn:
            self.assertIsNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_only_in_target'").fetchone()
            )
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_bk'").fetchone()
            )
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".pre_restore_")], [])
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".restore_tmp_")], [])


if __name__ == "__main__":
    unittest.main()
