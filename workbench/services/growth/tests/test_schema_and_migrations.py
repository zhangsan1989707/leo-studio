"""Tests 1, 2, 3, 18: Schema initialization, versioned migration, idempotency, and failed rollback."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from workbench.services.growth.db import GrowthDB
from workbench.services.growth.migrations import (
    MigrationChecksumMismatchError,
    MigrationRunner,
    MigrationSpec,
)

EXPECTED_CORE_19_TABLES = {
    "schema_migrations",
    "ingestion_batches",
    "contents",
    "content_publications",
    "publication_metrics_snapshots",
    "account_daily_snapshots",
    "platform_baselines",
    "market_signals",
    "user_needs",
    "user_need_signals",
    "content_opportunities",
    "tracks",
    "track_opportunities",
    "track_platform_states",
    "sub_topics",
    "experiments",
    "experiment_assignments",
    "daily_publish_decisions",
    "decision_inputs",
}

EXPECTED_V21_SUPPLEMENTAL_TABLES = {
    "decision_input_snapshots",
    "content_platform_targets",
}

EXPECTED_S131_EXPERIMENT_LIFECYCLE_TABLES = {
    "experiment_evaluations",
    "experiment_conclusions",
    "experiment_events",
}


class TestSchemaAndMigrations(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="growth_test_mig_")
        self.db_path = Path(self._tmpdir.name) / "test_growth.sqlite3"
        self.db = GrowthDB(self.db_path)
        self.runner = MigrationRunner(self.db)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_01_schema_initialization_creates_all_24_tables(self) -> None:
        applied = self.runner.apply_all()
        self.assertEqual(applied, ["0001", "0002", "0003"])

        with self.db.read_conn() as conn:
            tables = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
            }
            triggers = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='trigger'"
                ).fetchall()
            }
            journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            fk_enabled = conn.execute("PRAGMA foreign_keys;").fetchone()[0]

        expected_all = (
            EXPECTED_CORE_19_TABLES
            | EXPECTED_V21_SUPPLEMENTAL_TABLES
            | EXPECTED_S131_EXPERIMENT_LIFECYCLE_TABLES
        )
        self.assertEqual(tables, expected_all)
        self.assertIn("trg_decision_input_snapshots_no_update", triggers)
        self.assertIn("trg_decision_input_snapshots_no_delete", triggers)
        self.assertIn("trg_experiment_conclusions_audit_reviewed", triggers)
        self.assertIn("trg_experiment_conclusions_audit_applied", triggers)
        self.assertIn("trg_experiment_conclusions_audit_superseded", triggers)
        self.assertEqual(journal_mode.lower(), "wal")
        self.assertEqual(fk_enabled, 1)

    def test_02_schema_version_migration_upgrade(self) -> None:
        self.assertEqual(self.runner.apply_all(), ["0001", "0002", "0003"])

        extra_v4 = MigrationSpec(
            version="0004",
            name="add_test_audit_note_table",
            sql="""
            CREATE TABLE test_audit_notes (
                note_id INTEGER PRIMARY KEY AUTOINCREMENT,
                note_text TEXT NOT NULL
            );
            INSERT INTO test_audit_notes (note_text) VALUES ('upgraded_to_0004');
            """,
            execution_mode="atomic",
        )
        applied_v4 = self.runner.apply_all(extra_migrations=[extra_v4])
        self.assertEqual(applied_v4, ["0004"])

        records = self.runner.get_applied_migrations()
        self.assertEqual([r.version for r in records], ["0001", "0002", "0003", "0004"])
        self.assertTrue(all(r.status == "applied" for r in records))

        with self.db.read_conn() as conn:
            val = conn.execute("SELECT note_text FROM test_audit_notes").fetchone()[0]
            self.assertEqual(val, "upgraded_to_0004")

    def test_03_repeated_migration_idempotency_and_checksum_guard(self) -> None:
        self.assertEqual(self.runner.apply_all(), ["0001", "0002", "0003"])
        # Re-running apply_all must be a clean no-op
        self.assertEqual(self.runner.apply_all(), [])
        records = self.runner.get_applied_migrations()
        self.assertEqual([r.version for r in records], ["0001", "0002", "0003"])

        # Tampering with an already-applied migration checksum must fail loudly
        tampered = MigrationSpec(
            version="0001",
            name="initial_growth_schema",
            sql="-- tampered sql",
            execution_mode="atomic",
        )
        with self.assertRaises(MigrationChecksumMismatchError):
            with self.db.migration_lock():
                self.runner._apply_single_under_migration_lock(tampered)

    def test_18_failed_migration_atomic_rollback(self) -> None:
        self.assertEqual(self.runner.apply_all(), ["0001", "0002", "0003"])

        broken_v4 = MigrationSpec(
            version="0004",
            name="broken_atomic_migration",
            sql="""
            CREATE TABLE should_be_rolled_back (
                id INTEGER PRIMARY KEY,
                val TEXT NOT NULL
            );
            INSERT INTO should_be_rolled_back (id, val) VALUES (1, 'partial');
            INSERT INTO non_existent_table_boom (x) VALUES (1);
            """,
            execution_mode="atomic",
        )

        with self.assertRaises(sqlite3.OperationalError):
            self.runner.apply_all(extra_migrations=[broken_v4])

        # Verify complete transactional DDL rollback: table must NOT exist and 0004 must NOT be applied
        with self.db.read_conn() as conn:
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='should_be_rolled_back'"
            ).fetchone()
            self.assertIsNone(exists)

        records = self.runner.get_applied_migrations()
        self.assertEqual([r.version for r in records], ["0001", "0002", "0003"])


if __name__ == "__main__":
    unittest.main()
