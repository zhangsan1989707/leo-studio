"""Tests 4, 5, 6, 7, 8, 9: Transactions, rollback (Exception & BaseException), lock ordering, threads, processes, busy_timeout."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from workbench.services.growth.db import GrowthDB, LockOrderViolationError
from workbench.services.growth.migrations import MigrationRunner
from workbench.services.growth.repo import MarketRepo


class _SimulatedCancelBaseException(BaseException):
    """Custom BaseException (not subclassing Exception) to test KeyboardInterrupt/SystemExit paths."""


_SUBPROCESS_WORKER_CODE = """
import sys
from workbench.services.growth.db import GrowthDB
from workbench.services.growth.repo import MarketRepo

db_path, worker_id, count = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
db = GrowthDB(db_path, busy_timeout_ms=5000, max_retries=5)
repo = MarketRepo(db)
for i in range(count):
    repo.upsert_track(
        track_id=f"mp_w{worker_id}_t{i}",
        name=f"MP Track W{worker_id}-{i}",
        lifecycle_stage="discovery",
    )
"""


class TestTransactionsAndConcurrency(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="growth_test_tx_")
        self.db_path = Path(self._tmpdir.name) / "test_growth.sqlite3"
        self.db = GrowthDB(self.db_path, busy_timeout_ms=5000)
        MigrationRunner(self.db).apply_all()

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_04_write_tx_commit_success(self) -> None:
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO tracks (track_id, name, lifecycle_stage, created_at, updated_at)
                VALUES ('trk_ok', 'Track Commit OK', 'discovery', '2026-12-17T00:00:00Z', '2026-12-17T00:00:00Z')
                """
            )
        with self.db.read_conn() as conn:
            row = conn.execute("SELECT name FROM tracks WHERE track_id = 'trk_ok'").fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["name"], "Track Commit OK")

    def test_05_write_tx_standard_exception_rollback(self) -> None:
        with self.assertRaises(RuntimeError):
            with self.db.write_tx() as conn:
                conn.execute(
                    """
                    INSERT INTO tracks (track_id, name, lifecycle_stage, created_at, updated_at)
                    VALUES ('trk_err', 'Should Rollback', 'discovery', '2026-12-17T00:00:00Z', '2026-12-17T00:00:00Z')
                    """
                )
                raise RuntimeError("Simulated business error")

        with self.db.read_conn() as conn:
            row = conn.execute("SELECT * FROM tracks WHERE track_id = 'trk_err'").fetchone()
            self.assertIsNone(row)

        # Ensure locks were cleanly released and subsequent writes succeed
        MarketRepo(self.db).upsert_track(track_id="trk_after_err", name="After Error")
        with self.db.read_conn() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_after_err'").fetchone()
            )

    def test_06_write_tx_base_exception_rollback_and_cleanup(self) -> None:
        with self.assertRaises(_SimulatedCancelBaseException):
            with self.db.write_tx() as conn:
                conn.execute(
                    """
                    INSERT INTO tracks (track_id, name, lifecycle_stage, created_at, updated_at)
                    VALUES ('trk_base_exc', 'Should Rollback BaseExc', 'discovery', '2026-12-17T00:00:00Z', '2026-12-17T00:00:00Z')
                    """
                )
                raise _SimulatedCancelBaseException("Simulated KeyboardInterrupt")

        with self.db.read_conn() as conn:
            row = conn.execute("SELECT * FROM tracks WHERE track_id = 'trk_base_exc'").fetchone()
            self.assertIsNone(row)

        # Verify lock order violation guard (write_lock -> migration_lock must fail)
        with self.db.write_lock():
            with self.assertRaises(LockOrderViolationError):
                with self.db.migration_lock():
                    pass

        # Subsequent write_tx must still work (no leaked flock or RLock)
        MarketRepo(self.db).upsert_track(track_id="trk_after_base", name="After BaseException")
        with self.db.read_conn() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'trk_after_base'").fetchone()
            )

    def test_07_multithreaded_concurrent_writes(self) -> None:
        num_threads = 6
        writes_per_thread = 15
        errors: list[BaseException] = []
        repo = MarketRepo(self.db)

        def worker(tid: int) -> None:
            try:
                for i in range(writes_per_thread):
                    repo.upsert_track(
                        track_id=f"mt_t{tid}_i{i}",
                        name=f"MT Track {tid}-{i}",
                        lifecycle_stage="testing",
                    )
            except BaseException as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(t,)) for t in range(num_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(errors, [])
        with self.db.read_conn() as conn:
            count = conn.execute("SELECT COUNT(*) FROM tracks WHERE track_id LIKE 'mt_%'").fetchone()[0]
            self.assertEqual(count, num_threads * writes_per_thread)

    def test_08_multiprocess_concurrent_writes(self) -> None:
        num_procs = 4
        writes_per_proc = 12
        repo_root = str(Path(__file__).resolve().parents[4])
        env = dict(os.environ)
        env["PYTHONPATH"] = repo_root

        procs = [
            subprocess.Popen(
                [sys.executable, "-c", _SUBPROCESS_WORKER_CODE, str(self.db_path), str(wid), str(writes_per_proc)],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for wid in range(num_procs)
        ]

        failures: list[str] = []
        for idx, proc in enumerate(procs):
            _, stderr = proc.communicate(timeout=30)
            if proc.returncode != 0:
                failures.append(f"worker {idx} rc={proc.returncode}: {stderr}")

        self.assertEqual(failures, [])
        with self.db.read_conn() as conn:
            count = conn.execute("SELECT COUNT(*) FROM tracks WHERE track_id LIKE 'mp_%'").fetchone()[0]
            self.assertEqual(count, num_procs * writes_per_proc)

    def test_09_sqlite_busy_timeout_wait_and_timeout(self) -> None:
        # 1) Verify PRAGMA busy_timeout is applied on GrowthDB connections
        db_short = GrowthDB(self.db_path, busy_timeout_ms=150, max_retries=0)
        with db_short.read_conn() as conn:
            configured = conn.execute("PRAGMA busy_timeout;").fetchone()[0]
            self.assertEqual(configured, 150)

        # 2) Simulate an external SQLite writer holding BEGIN IMMEDIATE without using GrowthDB's flock.
        #    Case A: short busy_timeout (150ms, 0 retries) must fail with OperationalError after waiting.
        ext_conn = sqlite3.connect(str(self.db_path), isolation_level=None)
        try:
            ext_conn.execute("BEGIN IMMEDIATE;")
            t0 = time.monotonic()
            with self.assertRaises(sqlite3.OperationalError):
                with db_short.write_tx() as conn:
                    conn.execute(
                        "INSERT INTO tracks (track_id, name, created_at, updated_at) "
                        "VALUES ('busy_fail', 'Busy Fail', '2026-12-17T00:00:00Z', '2026-12-17T00:00:00Z')"
                    )
            elapsed_ms = (time.monotonic() - t0) * 1000.0
            self.assertGreaterEqual(elapsed_ms, 80.0)
        finally:
            if ext_conn.in_transaction:
                ext_conn.execute("ROLLBACK;")
            ext_conn.close()

        #    Case B: external writer thread holds BEGIN IMMEDIATE for 150ms then releases;
        #    GrowthDB with busy_timeout=1500ms waits and succeeds cleanly.
        lock_acquired = threading.Event()
        holder_errors: list[BaseException] = []

        def hold_and_release() -> None:
            conn2 = sqlite3.connect(str(self.db_path), isolation_level=None)
            try:
                conn2.execute("BEGIN IMMEDIATE;")
                lock_acquired.set()
                time.sleep(0.15)
                conn2.execute("ROLLBACK;")
            except BaseException as exc:
                holder_errors.append(exc)
                lock_acquired.set()
            finally:
                conn2.close()

        holder = threading.Thread(target=hold_and_release)
        holder.start()
        try:
            self.assertTrue(lock_acquired.wait(timeout=5.0))
            db_patient = GrowthDB(self.db_path, busy_timeout_ms=1500, max_retries=2)
            MarketRepo(db_patient).upsert_track(track_id="busy_ok", name="Busy Wait OK")
        finally:
            holder.join()

        self.assertEqual(holder_errors, [])
        with self.db.read_conn() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM tracks WHERE track_id = 'busy_ok'").fetchone()
            )


if __name__ == "__main__":
    unittest.main()
