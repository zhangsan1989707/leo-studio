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
        self.assertEqual(manifest.schema_version, "0002")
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

    def test_18_restore_basic_and_overwrite_false_guard(self) -> None:
        """S1.2.4: 新路径恢复、默认 overwrite=False 拒覆保护，以及显式 overwrite=True 覆盖恢复。"""
        manifest = self.manager.create_backup(self.db, backup_id="safe_v1")
        backup_dir = self.backup_root / "safe_v1"

        target_path = (self.tmp_root / "live_target.sqlite3").resolve()
        restored_m = self.manager.restore_backup(backup_dir, target_path, overwrite=False)
        self.assertEqual(restored_m.sha256, manifest.sha256)
        self.assertTrue(target_path.exists())

        # 在目标库写入新数据，验证 overwrite=False 不会触碰目标库
        target_db = GrowthDB(target_path)
        MarketRepo(target_db).upsert_track(track_id="trk_only_in_target", name="Only In Target")

        with self.assertRaises(RestoreError) as ctx:
            self.manager.restore_backup(backup_dir, target_path)
        self.assertIn("overwrite=False", str(ctx.exception))
        with target_db.read_conn() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_only_in_target'").fetchone()
            )

        # 显式 overwrite=True 覆盖恢复，目标库回到备份状态且无残留临时文件
        self.manager.restore_backup(backup_dir, target_path, overwrite=True)
        with target_db.read_conn() as conn:
            self.assertIsNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_only_in_target'").fetchone()
            )
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_bk'").fetchone()
            )
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".pre_restore_")], [])
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".restore_tmp_")], [])

    def test_19_restore_emergency_and_staging_failures(self) -> None:
        """S1.2.4: 应急副本校验失败与暂存校验失败均中止恢复，原库完整且清理临时文件。"""
        from workbench.services.growth.services import backup_restore as br_mod

        self.manager.create_backup(self.db, backup_id="safe_v1")
        backup_dir = self.backup_root / "safe_v1"

        target_path = (self.tmp_root / "target_pre_replace.sqlite3").resolve()
        self.manager.restore_backup(backup_dir, target_path, overwrite=False)
        target_db = GrowthDB(target_path)
        MarketRepo(target_db).upsert_track(track_id="trk_orig_only", name="Orig Only")

        orig_collect = br_mod._collect_db_metadata

        # 1. 应急副本完整性校验失败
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
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_orig_only'").fetchone()
            )
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".pre_restore_")], [])
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".restore_tmp_")], [])

        # 2. 暂存文件完整性校验失败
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
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_orig_only'").fetchone()
            )
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".pre_restore_")], [])
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".restore_tmp_")], [])

    def test_20_restore_atomic_replace_and_post_verify_rollback(self) -> None:
        """S1.2.4: 原子替换异常与替换后终验失败均通过独立暂存文件安全回滚，原库数据完好。"""
        from workbench.services.growth.services import backup_restore as br_mod

        self.manager.create_backup(self.db, backup_id="safe_v1")
        backup_dir = self.backup_root / "safe_v1"

        target_path = (self.tmp_root / "target_rollback.sqlite3").resolve()
        self.manager.restore_backup(backup_dir, target_path, overwrite=False)
        target_db = GrowthDB(target_path)
        MarketRepo(target_db).upsert_track(track_id="trk_rb_orig", name="Rollback Original")

        # 1. 原子替换失败 -> 安全回滚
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
            self.assertIn("phase=atomic_replace", str(ctx.exception))
            self.assertIn("safely rolled back", str(ctx.exception))

        with target_db.read_conn() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_rb_orig'").fetchone()
            )
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".pre_restore_")], [])
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".rollback_tmp_")], [])

        # 2. 替换后终验失败 -> 通过独立 .rollback_tmp_ 安全回滚
        orig_collect = br_mod._collect_db_metadata
        post_calls = {"n": 0}

        def _fail_post_restore_once(path: Path):
            if path == target_path and post_calls["n"] == 0:
                post_calls["n"] += 1
                return ("0001", "post_restore_corrupt", {}, 0)
            return orig_collect(path)

        with mock.patch.object(br_mod, "_collect_db_metadata", side_effect=_fail_post_restore_once):
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, target_path, overwrite=True)
            self.assertIn("phase=post_restore_verify", str(ctx.exception))
            self.assertIn("safely rolled back", str(ctx.exception))

        with target_db.read_conn() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_rb_orig'").fetchone()
            )
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".pre_restore_")], [])
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".rollback_tmp_")], [])

    def test_21_restore_sidecar_cleanup_failure_and_rollback_exceptions(self) -> None:
        """S1.2.4: sidecar 清理失败触发回滚；回滚阶段再次异常时禁止继续清理并完整保留现场与可独立打开的应急副本。"""
        from workbench.services.growth.services import backup_restore as br_mod

        self.manager.create_backup(self.db, backup_id="safe_v1")
        backup_dir = self.backup_root / "safe_v1"

        # A. 恢复阶段 sidecar_cleanup 失败 -> 回滚阶段清理成功，原库安全回滚
        target_a = (self.tmp_root / "target_sidecar_rb_ok.sqlite3").resolve()
        self.manager.restore_backup(backup_dir, target_a, overwrite=False)
        db_a = GrowthDB(target_a)
        MarketRepo(db_a).upsert_track(track_id="trk_sidecar_a", name="Sidecar A")

        real_cleanup = br_mod._cleanup_wal_sidecars
        cleanup_calls = {"n": 0}

        def _fail_first_cleanup(db_path: Path) -> None:
            cleanup_calls["n"] += 1
            if cleanup_calls["n"] == 1:
                raise OSError("Simulated sidecar unlink failure during restore")
            real_cleanup(db_path)

        with mock.patch.object(br_mod, "_cleanup_wal_sidecars", side_effect=_fail_first_cleanup):
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, target_a, overwrite=True)
            self.assertIn("phase=sidecar_cleanup", str(ctx.exception))
            self.assertIn("safely rolled back", str(ctx.exception))

        with db_a.read_conn() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_sidecar_a'").fetchone()
            )

        # B. 恢复阶段与回滚阶段 sidecar_cleanup 均失败 -> 停止一切清理，完整保留目标库/sidecar/应急副本/暂存文件
        scene_b = (self.tmp_root / "scene_sidecar_double_fail").resolve()
        scene_b.mkdir()
        target_b = scene_b / "target_b.sqlite3"
        self.manager.restore_backup(backup_dir, target_b, overwrite=False)
        MarketRepo(GrowthDB(target_b)).upsert_track(track_id="trk_preserve_b", name="Preserve B")

        def _always_fail_cleanup(db_path: Path) -> None:
            # 模拟残留 sidecar 无法删除
            Path(str(db_path) + "-wal").write_bytes(b"stale-wal-evidence")
            Path(str(db_path) + "-shm").write_bytes(b"stale-shm-evidence")
            raise OSError("Simulated persistent sidecar unlink failure")

        with mock.patch.object(br_mod, "_cleanup_wal_sidecars", side_effect=_always_fail_cleanup):
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, target_b, overwrite=True)
            msg = str(ctx.exception)
            self.assertIn("phase=sidecar_cleanup", msg)
            self.assertIn("phase=rollback_sidecar_cleanup", msg)
            self.assertIn("emergency_backup=", msg)
            self.assertIn("target_wal=", msg)
            self.assertIn("target_shm=", msg)

        em_files_b = [p for p in scene_b.iterdir() if p.name.startswith(".pre_restore_")]
        self.assertEqual(len(em_files_b), 1)
        self.assertTrue(target_b.exists())
        self.assertTrue(Path(str(target_b) + "-wal").exists())
        self.assertTrue(Path(str(target_b) + "-shm").exists())

        # 验证应急副本可独立打开、通过 integrity_check 和 foreign_key_check，且含原库数据
        _, em_int, _, em_fk = br_mod._collect_db_metadata(em_files_b[0])
        self.assertEqual(em_int, "ok")
        self.assertEqual(em_fk, 0)
        with GrowthDB(em_files_b[0]).read_conn() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_preserve_b'").fetchone()
            )

        # C. 终验失败 + 回滚暂存校验失败 -> 完整保留目标库、应急副本、回滚暂存文件，报错明确指出阶段与路径
        scene_c = (self.tmp_root / "scene_rollback_stage_fail").resolve()
        scene_c.mkdir()
        target_c = scene_c / "target_c.sqlite3"
        self.manager.restore_backup(backup_dir, target_c, overwrite=False)
        MarketRepo(GrowthDB(target_c)).upsert_track(track_id="trk_preserve_c", name="Preserve C")

        orig_collect = br_mod._collect_db_metadata

        def _fail_post_and_rb_stage(path: Path):
            if path == target_c:
                return ("0001", "post_restore_corrupt", {}, 0)
            if path.name.startswith(".rollback_tmp_"):
                return ("0001", "rollback_staged_corrupt", {}, 0)
            return orig_collect(path)

        with mock.patch.object(br_mod, "_collect_db_metadata", side_effect=_fail_post_and_rb_stage):
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, target_c, overwrite=True)
            msg = str(ctx.exception)
            self.assertIn("phase=post_restore_verify", msg)
            self.assertIn("phase=rollback_stage_verify", msg)
            self.assertIn("emergency_backup=", msg)
            self.assertIn("rollback_staged=", msg)

        em_files_c = [p for p in scene_c.iterdir() if p.name.startswith(".pre_restore_")]
        rb_files_c = [p for p in scene_c.iterdir() if p.name.startswith(".rollback_tmp_")]
        self.assertEqual(len(em_files_c), 1)
        self.assertEqual(len(rb_files_c), 1)
        _, em_int_c, _, em_fk_c = br_mod._collect_db_metadata(em_files_c[0])
        self.assertEqual(em_int_c, "ok")
        self.assertEqual(em_fk_c, 0)
        with GrowthDB(em_files_c[0]).read_conn() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_preserve_c'").fetchone()
            )

    def test_22_restore_wal_active_connections_and_connection_closure(self) -> None:
        """S1.2.4: 活跃写/读连接拒覆、空0字节WAL放行、非空WAL触发回滚且不盲删、_collect_db_metadata 正常/异常均关闭连接。"""
        import sqlite3

        from workbench.services.growth.services import backup_restore as br_mod

        self.manager.create_backup(self.db, backup_id="safe_v1")
        backup_dir = self.backup_root / "safe_v1"

        target_path = (self.tmp_root / "target_wal.sqlite3").resolve()
        self.manager.restore_backup(backup_dir, target_path, overwrite=False)
        target_db = GrowthDB(target_path)
        MarketRepo(target_db).upsert_track(track_id="trk_wal_orig", name="WAL Original")

        # 1. 外部未遵循 GrowthDB 锁协议的写事务 -> 拒绝覆盖
        ext_writer = sqlite3.connect(str(target_path), isolation_level=None)
        try:
            ext_writer.execute("BEGIN IMMEDIATE;")
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, target_path, overwrite=True)
            self.assertIn("active SQLite writer", str(ctx.exception))
        finally:
            if ext_writer.in_transaction:
                ext_writer.execute("ROLLBACK;")
            ext_writer.close()

        # 2. 外部只读事务钉住 WAL 帧 -> 拒绝覆盖，且不盲删非空 WAL
        ext_reader = sqlite3.connect(str(target_path), isolation_level=None)
        try:
            ext_reader.execute("BEGIN;")
            ext_reader.execute("SELECT COUNT(*) FROM tracks;").fetchone()
            MarketRepo(target_db).upsert_track(track_id="trk_wal_pinned", name="WAL Pinned")
            wal_file = Path(str(target_path) + "-wal")
            self.assertTrue(wal_file.exists() and wal_file.stat().st_size > 0)
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, target_path, overwrite=True)
            self.assertTrue(
                "WAL checkpoint" in str(ctx.exception) or "WAL sidecar" in str(ctx.exception),
                msg=f"Unexpected error: {ctx.exception}",
            )
            self.assertTrue(wal_file.exists() and wal_file.stat().st_size > 0)
        finally:
            if ext_reader.in_transaction:
                ext_reader.execute("ROLLBACK;")
            ext_reader.close()

        # 3. 0 字节空 WAL 文件不应被误判为失败
        empty_wal_db = self.tmp_root / "empty_wal_check.sqlite3"
        empty_wal_db.write_bytes(b"placeholder")
        empty_wal = Path(str(empty_wal_db) + "-wal")
        empty_wal.write_bytes(b"")
        br_mod._verify_no_unexpected_nonempty_wal(empty_wal_db, phase="unit_test")
        self.assertTrue(empty_wal.exists())

        # 4. 终验阶段若关闭连接后出现非空 WAL -> 触发安全回滚，且检测函数本身不盲删 sidecar
        wal_injected = {"done": False}
        orig_collect = br_mod._collect_db_metadata

        def _inject_nonempty_wal_after_post_collect(path: Path):
            result = orig_collect(path)
            if path == target_path and not wal_injected["done"]:
                wal_injected["done"] = True
                Path(str(target_path) + "-wal").write_bytes(b"unexpected-nonempty-wal-bytes")
            return result

        with mock.patch.object(
            br_mod, "_collect_db_metadata", side_effect=_inject_nonempty_wal_after_post_collect
        ):
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, target_path, overwrite=True)
            self.assertIn("Unexpected non-empty WAL sidecar", str(ctx.exception))
            self.assertIn("safely rolled back", str(ctx.exception))

        with target_db.read_conn() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_wal_pinned'").fetchone()
            )

        # 5. 验证 _collect_db_metadata() 在正常路径与异常路径均关闭连接
        closed_flags: list[bool] = []
        real_connect = sqlite3.connect

        class _TrackedConn:
            def __init__(self, inner: sqlite3.Connection) -> None:
                self._inner = inner
                self.closed = False

            def execute(self, *args, **kwargs):
                return self._inner.execute(*args, **kwargs)

            def close(self) -> None:
                self.closed = True
                closed_flags.append(True)
                self._inner.close()

        def _tracked_connect(*args, **kwargs):
            return _TrackedConn(real_connect(*args, **kwargs))

        with mock.patch.object(br_mod.sqlite3, "connect", side_effect=_tracked_connect):
            _, integrity, _, fk = br_mod._collect_db_metadata(target_path)
            self.assertEqual(integrity, "ok")
            self.assertEqual(fk, 0)
        self.assertEqual(len(closed_flags), 1)

        class _FailingConn(_TrackedConn):
            def execute(self, *args, **kwargs):
                raise sqlite3.OperationalError("Simulated pragma failure")

        def _failing_connect(*args, **kwargs):
            return _FailingConn(real_connect(*args, **kwargs))

        with mock.patch.object(br_mod.sqlite3, "connect", side_effect=_failing_connect):
            with self.assertRaises(sqlite3.OperationalError):
                br_mod._collect_db_metadata(target_path)
        self.assertEqual(len(closed_flags), 2)

        # 6. 释放所有外部连接后正常覆盖恢复，完成后无非空 WAL
        self.manager.restore_backup(backup_dir, target_path, overwrite=True)
        final_wal = Path(str(target_path) + "-wal")
        self.assertTrue((not final_wal.exists()) or final_wal.stat().st_size == 0)

    def test_23_restore_concurrent_write_lock_mutual_exclusion(self) -> None:
        """S1.2.4: 包装 write_lock 验证恢复线程真正进入锁竞争后被 write_tx() 阻塞，释放后才拿到锁并完成覆盖。"""
        import contextlib
        import threading

        from workbench.services.growth.services import backup_restore as br_mod

        self.manager.create_backup(self.db, backup_id="safe_v1")
        backup_dir = self.backup_root / "safe_v1"

        target_path = (self.tmp_root / "target_lock.sqlite3").resolve()
        self.manager.restore_backup(backup_dir, target_path, overwrite=False)
        target_db = GrowthDB(target_path)

        tx_entered = threading.Event()
        release_tx = threading.Event()
        restore_waiting_write_lock = threading.Event()
        restore_acquired_write_lock = threading.Event()
        restore_finished = threading.Event()
        events: list[str] = []
        errors: list[BaseException] = []

        def _hold_write_tx() -> None:
            try:
                with target_db.write_tx() as conn:
                    events.append("write_start")
                    conn.execute(
                        "INSERT INTO tracks (track_id, name, created_at, updated_at) "
                        "VALUES ('trk_during_lock', 'During Lock', '2026-12-17T00:00:00Z', '2026-12-17T00:00:00Z')"
                    )
                    tx_entered.set()
                    self.assertTrue(release_tx.wait(timeout=5.0))
                    events.append("write_commit")
            except BaseException as exc:
                errors.append(exc)
                tx_entered.set()

        orig_write_lock = br_mod.GrowthDB.write_lock

        @contextlib.contextmanager
        def _instrumented_write_lock(db_self):
            events.append("restore_waiting_write_lock")
            restore_waiting_write_lock.set()
            with orig_write_lock(db_self):
                events.append("restore_acquired_write_lock")
                restore_acquired_write_lock.set()
                yield

        def _run_restore() -> None:
            try:
                self.manager.restore_backup(backup_dir, target_path, overwrite=True)
                events.append("restore_done")
            except BaseException as exc:
                errors.append(exc)
            finally:
                restore_finished.set()

        writer_thread = threading.Thread(target=_hold_write_tx)
        restore_thread = threading.Thread(target=_run_restore)
        writer_thread.start()
        try:
            self.assertTrue(tx_entered.wait(timeout=5.0))
            with mock.patch.object(br_mod.GrowthDB, "write_lock", new=_instrumented_write_lock):
                restore_thread.start()
                # 严格等待恢复线程真正进入 write_lock() 获取路径，而非仅启动线程
                self.assertTrue(restore_waiting_write_lock.wait(timeout=5.0))
                # 在 write_tx 未释放锁前，恢复线程既不能拿到 write_lock，也不能完成恢复
                self.assertFalse(restore_acquired_write_lock.wait(timeout=0.15))
                self.assertFalse(restore_finished.wait(timeout=0.05))
                release_tx.set()
                self.assertTrue(restore_acquired_write_lock.wait(timeout=5.0))
                self.assertTrue(restore_finished.wait(timeout=5.0))
        finally:
            release_tx.set()
            writer_thread.join(timeout=5.0)
            if restore_thread.is_alive():
                restore_thread.join(timeout=5.0)

        self.assertEqual(errors, [])
        self.assertEqual(
            events,
            [
                "write_start",
                "restore_waiting_write_lock",
                "write_commit",
                "restore_acquired_write_lock",
                "restore_done",
            ],
        )
        with target_db.read_conn() as conn:
            self.assertIsNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_during_lock'").fetchone()
            )
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_bk'").fetchone()
            )
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".pre_restore_")], [])
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".restore_tmp_")], [])

    def test_24_fresh_restore_post_verify_failure_cleanup_and_preserve(self) -> None:
        """S1.2.4: 新路径首次恢复终验失败时移除未通过终验的目标库与 sidecar；清理失败时保现场并明确报错。"""
        from workbench.services.growth.services import backup_restore as br_mod

        self.manager.create_backup(self.db, backup_id="safe_v1")
        backup_dir = self.backup_root / "safe_v1"
        orig_collect = br_mod._collect_db_metadata

        # A. 新路径首次恢复终验失败 -> 移除新建目标库与 sidecar，明确告知无原库可回滚
        fresh_target_a = (self.tmp_root / "fresh_fail_clean.sqlite3").resolve()
        self.assertFalse(fresh_target_a.exists())

        def _fail_fresh_post_verify_a(path: Path):
            if path == fresh_target_a:
                Path(str(fresh_target_a) + "-wal").write_bytes(b"fresh-unverified-wal")
                return ("0001", "fresh_post_corrupt", {}, 0)
            return orig_collect(path)

        with mock.patch.object(br_mod, "_collect_db_metadata", side_effect=_fail_fresh_post_verify_a):
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, fresh_target_a, overwrite=False)
            msg = str(ctx.exception)
            self.assertIn("Fresh restore failed", msg)
            self.assertIn("phase=post_restore_verify", msg)
            self.assertIn("no prior database existed to roll back", msg)
            self.assertIn("were removed", msg)

        self.assertFalse(fresh_target_a.exists())
        self.assertFalse(Path(str(fresh_target_a) + "-wal").exists())
        self.assertFalse(Path(str(fresh_target_a) + "-shm").exists())
        self.assertEqual([p for p in self.tmp_root.iterdir() if p.name.startswith(".restore_tmp_")], [])

        # B. 新路径首次恢复终验失败且清理 sidecar 再次异常 -> 保留现场并明确报告路径
        scene_b = (self.tmp_root / "fresh_fail_preserve").resolve()
        scene_b.mkdir()
        fresh_target_b = scene_b / "fresh_target_b.sqlite3"
        self.assertFalse(fresh_target_b.exists())

        def _fail_fresh_post_verify_b(path: Path):
            if path == fresh_target_b:
                return ("0001", "fresh_post_corrupt_b", {}, 0)
            return orig_collect(path)

        real_cleanup = br_mod._cleanup_wal_sidecars
        cleanup_calls = {"n": 0}

        def _fail_second_cleanup(db_path: Path) -> None:
            cleanup_calls["n"] += 1
            if cleanup_calls["n"] == 1:
                real_cleanup(db_path)
                return
            Path(str(db_path) + "-wal").write_bytes(b"stuck-fresh-wal")
            Path(str(db_path) + "-shm").write_bytes(b"stuck-fresh-shm")
            raise OSError("Simulated fresh target sidecar cleanup failure")

        with (
            mock.patch.object(br_mod, "_collect_db_metadata", side_effect=_fail_fresh_post_verify_b),
            mock.patch.object(br_mod, "_cleanup_wal_sidecars", side_effect=_fail_second_cleanup),
        ):
            with self.assertRaises(RestoreError) as ctx:
                self.manager.restore_backup(backup_dir, fresh_target_b, overwrite=False)
            msg = str(ctx.exception)
            self.assertIn("Fresh restore failed", msg)
            self.assertIn("phase=post_restore_verify", msg)
            self.assertIn("cleanup of newly created unverified target failed", msg)
            self.assertIn("no prior database existed to roll back", msg)
            self.assertIn("target_wal=", msg)
            self.assertIn("target_shm=", msg)

        self.assertTrue(Path(str(fresh_target_b) + "-wal").exists())
        self.assertTrue(Path(str(fresh_target_b) + "-shm").exists())


if __name__ == "__main__":
    unittest.main()
