"""S1.3.1 Formal Experiment Lifecycle & Pre-Migration Environment Gate Test Suite.

All tests run strictly against independent temporary databases (including a
self-contained `0001` migration fixture). Never touches or modifies the
production database or config files.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from typing import Any, Callable, Optional

from workbench.services.growth.db import GrowthDB, PreflightRejectedError
from workbench.services.growth.migrations import (
    MigrationRunner,
    MigrationSpec,
    preflight_check_migration_env,
)
from workbench.services.growth.repo import ContentRepo, ExperimentRepo, IngestionBatchRepo
from workbench.services.growth.services import (
    ExperimentLifecycleService,
    GrowthBackupManager,
    PlatformMetricPolicyError,
    validate_platform_primary_metric,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
SQL_DIR = REPO_ROOT / "workbench" / "services" / "growth" / "migrations" / "sql"
SQL_0001_PATH = SQL_DIR / "0001_initial_growth_schema.sql"
SQL_0002_PATH = SQL_DIR / "0002_experiment_lifecycle.sql"


class _MutatingConnGrowthDB(GrowthDB):
    """Test subclass that mutates the connection opened for migration execution."""

    def __init__(
        self,
        db_path: Path,
        *,
        on_open: Optional[Callable[[sqlite3.Connection, int], None]] = None,
    ) -> None:
        super().__init__(db_path)
        self._on_open = on_open
        self.open_count = 0

    def _open_connection(self, *, enable_wal: bool = True) -> sqlite3.Connection:
        self.open_count += 1
        conn = super()._open_connection(enable_wal=enable_wal)
        if self._on_open is not None:
            self._on_open(conn, self.open_count)
        return conn


class TestExperimentLifecycleS131(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="s131_test_")
        self.tmp = Path(self._tmpdir.name)
        self.db_path = self.tmp / "growth_test.sqlite3"
        self.db = GrowthDB(self.db_path)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def _seed_window_samples(
        self,
        *,
        experiment_id: str,
        platform: str,
        obs_window: str,
        metric_col: str,
        control_vals: list[float],
        treatment_vals: list[float],
        batch_id: str,
        pub_prefix: str,
        assign_samples: bool = True,
    ) -> None:
        from workbench.services.growth.repo import MetricsRepo

        batches = IngestionBatchRepo(self.db)
        contents = ContentRepo(self.db)
        metrics = MetricsRepo(self.db)
        repo = ExperimentRepo(self.db)
        with self.db.read_conn() as conn:
            has_batch = conn.execute(
                "SELECT 1 FROM ingestion_batches WHERE batch_id = ?", (batch_id,)
            ).fetchone()
        if has_batch is None:
            batches.start_batch(batch_id=batch_id, source_name="test")
        asset_type = "article" if platform in ("wechat_mp", "toutiao") else "short_video"
        length_bucket = "unknown" if asset_type == "article" else "short"
        for arm, vals in (("control", control_vals), ("treatment", treatment_vals)):
            for idx, val in enumerate(vals, start=1):
                pid = f"{pub_prefix}_{arm}_{idx}"
                contents.upsert_publication(
                    pub_id=pid,
                    platform=platform,
                    platform_item_id=pid,
                    title=pid,
                    asset_type=asset_type,
                    length_bucket=length_bucket,
                    published_at="2026-12-03 10:00",
                    ingestion_batch_id=batch_id,
                )
                snap_kwargs: dict[str, Any] = {metric_col: val}
                if metric_col == "completion_rate":
                    snap_kwargs["views"] = 1000
                snap = metrics.insert_publication_snapshot(
                    pub_id=pid,
                    obs_window=obs_window,
                    source_record_key=f"k_{obs_window}_{pid}",
                    ingestion_batch_id=batch_id,
                    **snap_kwargs,
                )
                if assign_samples:
                    asgn = repo.assign_sample(
                        experiment_id=experiment_id,
                        platform=platform,
                        arm=arm,
                        pub_id=pid,
                        assignment_status="published",
                    )
                    repo.bind_observation_snapshot(
                        assignment_id=asgn["assignment_id"],
                        obs_snapshot_id=snap["snapshot_id"],
                        expected_obs_window=obs_window,
                    )

    # ------------------------------------------------------------------
    # 1-3. Migration Normal, Idempotency & Atomic Rollback
    # ------------------------------------------------------------------
    def test_01_migration_normal_idempotent_and_atomic_rollback(self) -> None:
        runner = MigrationRunner(self.db)
        self.assertEqual(runner.apply_all(), ["0001", "0002", "0003"])
        self.assertEqual(runner.apply_all(), [])

        with self.db.read_conn() as conn:
            ic = [r[0] for r in conn.execute("PRAGMA integrity_check;").fetchall()]
            fkc = conn.execute("PRAGMA foreign_key_check;").fetchall()
        self.assertEqual(ic, ["ok"])
        self.assertEqual(fkc, [])

        # Atomic rollback on faulty 0002 (start from 0001-only DB)
        rb_path = self.tmp / "rb_test.sqlite3"
        rb_db = GrowthDB(rb_path)
        sql_0001_dir = self.tmp / "sql_0001_only"
        sql_0001_dir.mkdir()
        shutil.copy2(SQL_0001_PATH, sql_0001_dir / "0001_initial_growth_schema.sql")
        self.assertEqual(MigrationRunner(rb_db, sql_dir=sql_0001_dir).apply_all(), ["0001"])

        faulty_0002 = MigrationSpec(
            version="0002",
            name="faulty_experiment_lifecycle",
            sql=SQL_0002_PATH.read_text(encoding="utf-8") + "\nSELECT * FROM __nonexistent_rollback_tbl__;\n",
            execution_mode="atomic",
        )
        with self.assertRaises(sqlite3.OperationalError):
            MigrationRunner(rb_db, sql_dir=sql_0001_dir).apply_all(extra_migrations=[faulty_0002])

        with rb_db.read_conn() as conn:
            migs = [r["version"] for r in conn.execute("SELECT version FROM schema_migrations;").fetchall()]
            has_conc = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='experiment_conclusions';"
            ).fetchone()
            ic_rb = [r[0] for r in conn.execute("PRAGMA integrity_check;").fetchall()]
        self.assertEqual(migs, ["0001"])
        self.assertIsNone(has_conc)
        self.assertEqual(ic_rb, ["ok"])

    # ------------------------------------------------------------------
    # 4-7. Preflight Gates: JSON, SQLite Version, foreign_keys, legacy_alter_table
    # ------------------------------------------------------------------
    def test_02_preflight_gates_and_zero_pragma_mutation(self) -> None:
        with self.db.read_conn() as conn:
            res = preflight_check_migration_env(conn)
            self.assertEqual(res["foreign_keys"], 1)
            self.assertEqual(res["legacy_alter_table"], 0)
            self.assertEqual(res["json_probe"], '{"probe":1}')
            self.assertFalse(res["in_transaction_during_check"])

            # JSON unavailable even when SQLite version is modern (never infer from version alone)
            with self.assertRaises(PreflightRejectedError) as ctx_json:
                preflight_check_migration_env(
                    conn,
                    sqlite_version_info=(3, 54, 1),
                    json_probe_sql="SELECT __no_such_json_fn__('probe', 1);",
                )
            self.assertEqual(ctx_json.exception.reason, "JSON_FUNCTION_UNAVAILABLE")

            # SQLite version < 3.26.0
            with self.assertRaises(PreflightRejectedError) as ctx_ver:
                preflight_check_migration_env(conn, sqlite_version_info=(3, 25, 3))
            self.assertEqual(ctx_ver.exception.reason, "SQLITE_VERSION_TOO_OLD")

        # foreign_keys=0 rejected without mutating PRAGMA
        raw_fk = sqlite3.connect(str(self.db_path))
        try:
            raw_fk.execute("PRAGMA foreign_keys = OFF;")
            with self.assertRaises(PreflightRejectedError) as ctx_fk:
                preflight_check_migration_env(raw_fk)
            self.assertEqual(ctx_fk.exception.reason, "FOREIGN_KEYS_DISABLED")
            self.assertEqual(raw_fk.execute("PRAGMA foreign_keys;").fetchone()[0], 0)
        finally:
            raw_fk.close()

        # legacy_alter_table=1 rejected without mutating PRAGMA
        raw_lat = sqlite3.connect(str(self.db_path))
        try:
            raw_lat.execute("PRAGMA foreign_keys = ON;")
            raw_lat.execute("PRAGMA legacy_alter_table = ON;")
            with self.assertRaises(PreflightRejectedError) as ctx_lat:
                preflight_check_migration_env(raw_lat)
            self.assertEqual(ctx_lat.exception.reason, "LEGACY_ALTER_TABLE_ENABLED")
            self.assertEqual(raw_lat.execute("PRAGMA legacy_alter_table;").fetchone()[0], 1)
        finally:
            raw_lat.close()

    # ------------------------------------------------------------------
    # 8-9. Connection Consistency, Mismatch Rejection & Retry Re-check
    # ------------------------------------------------------------------
    def test_03_preflight_same_connection_mismatch_and_retry_recheck(self) -> None:
        # 8a. Same connection verified & preflight runs before BEGIN IMMEDIATE
        seen: list[tuple[int, bool]] = []

        def tracing_gate(conn: sqlite3.Connection) -> dict:
            res = preflight_check_migration_env(conn)
            seen.append((id(conn), conn.in_transaction))
            return res

        with self.db.write_tx(pre_begin_check=tracing_gate) as tx_conn:
            self.assertEqual(len(seen), 1)
            self.assertEqual(seen[0][0], id(tx_conn))
            self.assertFalse(seen[0][1])  # before BEGIN IMMEDIATE
            self.assertTrue(tx_conn.in_transaction)  # inside tx

        # 8b. External connection passes, but actual migration connection has foreign_keys=0 -> rejected
        mismatch_path = self.tmp / "mismatch_fk.sqlite3"
        # First apply 0001 cleanly
        sql_0001_dir = self.tmp / "sql_0001_m"
        sql_0001_dir.mkdir()
        shutil.copy2(SQL_0001_PATH, sql_0001_dir / "0001_initial_growth_schema.sql")
        MigrationRunner(GrowthDB(mismatch_path), sql_dir=sql_0001_dir).apply_all()

        fk_after_reject: list[int] = []

        def check_and_record(conn: sqlite3.Connection) -> dict:
            try:
                return preflight_check_migration_env(conn)
            except PreflightRejectedError:
                fk_after_reject.append(conn.execute("PRAGMA foreign_keys;").fetchone()[0])
                raise

        # open 1: external read_conn (OK); open 2: bootstrap write_tx; open 3: read 0001; open 4: read 0002; open 5: 0002 write_tx (FK=OFF)
        bad_db = _MutatingConnGrowthDB(
            mismatch_path,
            on_open=lambda c, n: c.execute("PRAGMA foreign_keys = OFF;") if n == 5 else None,
        )
        with bad_db.read_conn() as ext_conn:
            preflight_check_migration_env(ext_conn)  # external check passes

        with self.assertRaises(PreflightRejectedError) as ctx_mm:
            MigrationRunner(bad_db, preflight_check=check_and_record).apply_all()
        self.assertEqual(ctx_mm.exception.reason, "FOREIGN_KEYS_DISABLED")
        self.assertEqual(fk_after_reject, [0])

        # 9. Lock retry re-runs preflight on the newly created retry connection
        retry_path = self.tmp / "retry_gate.sqlite3"
        retry_db = GrowthDB(retry_path, max_retries=2, retry_base_delay_sec=0.001, retry_max_delay_sec=0.002)
        MigrationRunner(retry_db).apply_all()

        # Simulate transient busy error on attempt 0, then attempt 1 fails preflight (foreign_keys=OFF)
        call_count = 0

        def gate_then_fail_on_retry(conn: sqlite3.Connection) -> dict:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                preflight_check_migration_env(conn)
                raise sqlite3.OperationalError("database is locked")
            conn.execute("PRAGMA foreign_keys = OFF;")
            return preflight_check_migration_env(conn)

        with self.assertRaises(PreflightRejectedError) as ctx_retry:
            with retry_db.write_tx(pre_begin_check=gate_then_fail_on_retry):
                pass
        self.assertEqual(call_count, 2)
        self.assertEqual(ctx_retry.exception.reason, "FOREIGN_KEYS_DISABLED")

    # ------------------------------------------------------------------
    # 10-14. Full Lifecycle, Actor Separation, Atomic Rollback, History & Tamper Guards
    # ------------------------------------------------------------------
    def test_04_service_and_sql_actor_separation_immutability_and_tx_rollback(self) -> None:
        MigrationRunner(self.db).apply_all()
        svc = ExperimentLifecycleService(self.db)
        repo = ExperimentRepo(self.db)

        # Platform metric whitelist & Toutiao restriction
        spec_dy = validate_platform_primary_metric("douyin", "video_engagement_rate")
        self.assertEqual(spec_dy.category, "engagement")
        spec_mp = validate_platform_primary_metric("wechat_mp", "article_engagement_rate")
        self.assertEqual(spec_mp.category, "engagement")
        with self.assertRaises(PlatformMetricPolicyError):
            validate_platform_primary_metric("wechat_mp", "views")
        with self.assertRaises(PlatformMetricPolicyError):
            validate_platform_primary_metric("toutiao", "views")

        # Create -> Start -> Complete -> Evaluate -> Conclusion -> Review -> Apply -> Supersede
        exp = svc.create_experiment(
            experiment_id="exp_s131_1",
            name="Douyin Hook Test",
            hypothesis="Question hook improves completion",
            platform="douyin",
            variable_name="hook_style",
            control_desc="Statement",
            treatment_desc="Question",
            primary_metric="completion_rate",
            start_at="2026-12-01T00:00:00Z",
            end_at="2026-12-10T00:00:00Z",
            actor="creator_leo",
        )
        self.assertEqual(exp["status"], "draft")
        self.assertIsNone(exp["migrated_from_version"])

        svc.start_experiment(experiment_id="exp_s131_1", actor="creator_leo", actual_started_at="2026-12-01T01:00:00Z")
        # Seed real window snapshots matching t_24h (3/arm: 0.28 vs 0.35), t_72h & t_7d (6/arm: 0.30 vs 0.40)
        self._seed_window_samples(
            experiment_id="exp_s131_1",
            platform="douyin",
            obs_window="t_72h",
            metric_col="completion_rate",
            control_vals=[0.25, 0.28, 0.30, 0.30, 0.32, 0.35],
            treatment_vals=[0.35, 0.38, 0.40, 0.40, 0.42, 0.45],
            batch_id="b_s131_eval",
            pub_prefix="pub_s131_1",
            assign_samples=True,
        )
        self._seed_window_samples(
            experiment_id="exp_s131_1",
            platform="douyin",
            obs_window="t_24h",
            metric_col="completion_rate",
            control_vals=[0.26, 0.28, 0.30],
            treatment_vals=[0.33, 0.35, 0.37],
            batch_id="b_s131_eval",
            pub_prefix="pub_s131_1",
            assign_samples=False,
        )
        self._seed_window_samples(
            experiment_id="exp_s131_1",
            platform="douyin",
            obs_window="t_7d",
            metric_col="completion_rate",
            control_vals=[0.25, 0.28, 0.30, 0.30, 0.32, 0.35],
            treatment_vals=[0.35, 0.38, 0.40, 0.40, 0.42, 0.45],
            batch_id="b_s131_eval",
            pub_prefix="pub_s131_1",
            assign_samples=False,
        )
        svc.complete_experiment(experiment_id="exp_s131_1", actor="creator_leo", actual_ended_at="2026-12-10T01:00:00Z")

        def _rebind_exp_window(exp_id: str, win: str) -> None:
            with self.db.read_conn() as conn:
                rows = conn.execute(
                    """
                    SELECT ea.assignment_id, s.snapshot_id
                    FROM experiment_assignments ea
                    JOIN publication_metrics_snapshots s
                      ON s.pub_id = ea.pub_id AND s.obs_window = ?
                    WHERE ea.experiment_id = ?
                    """,
                    (win, exp_id),
                ).fetchall()
            for r in rows:
                repo.bind_observation_snapshot(
                    assignment_id=int(r["assignment_id"]),
                    obs_snapshot_id=int(r["snapshot_id"]),
                    expected_obs_window=win,
                )

        # Interim evaluation allowed; only one final evaluation (is_interim=0) allowed
        _rebind_exp_window("exp_s131_1", "t_24h")
        svc.record_evaluation(
            evaluation_id="eval_interim_1",
            experiment_id="exp_s131_1",
            obs_window="t_24h",
            control_valid_n=3,
            treatment_valid_n=3,
            primary_metric_name="completion_rate",
            control_metric_value=0.28,
            treatment_metric_value=0.35,
            relative_lift=0.25,
            statistical_summary={"verdict": "insufficient_sample", "interim": True},
            actor="analyst_bot",
            is_interim=True,
        )
        _rebind_exp_window("exp_s131_1", "t_72h")
        svc.record_evaluation(
            evaluation_id="eval_final_1",
            experiment_id="exp_s131_1",
            obs_window="t_72h",
            control_valid_n=6,
            treatment_valid_n=6,
            primary_metric_name="completion_rate",
            control_metric_value=0.30,
            treatment_metric_value=0.40,
            relative_lift=0.3333,
            statistical_summary={"verdict": "win", "p_value": 0.02},
            actor="analyst_bot",
            is_interim=False,
        )
        _rebind_exp_window("exp_s131_1", "t_7d")
        with self.assertRaises(sqlite3.IntegrityError):
            svc.record_evaluation(
                evaluation_id="eval_final_dup",
                experiment_id="exp_s131_1",
                obs_window="t_7d",
                control_valid_n=6,
                treatment_valid_n=6,
                primary_metric_name="completion_rate",
                control_metric_value=0.30,
                treatment_metric_value=0.40,
                relative_lift=0.3333,
                statistical_summary={"verdict": "win", "p_value": 0.02},
                actor="analyst_bot",
                is_interim=False,
            )

        conc = svc.create_conclusion(
            conclusion_id="conc_s131_1",
            experiment_id="exp_s131_1",
            evaluation_id="eval_final_1",
            verdict="treatment_wins",
            confidence_level="high",
            summary="Completion +33.3%",
            recommended_action="Adopt question hook",
            actor="analyst_bot",
        )
        self.assertEqual(conc["adoption_status"], "pending_review")

        # Mid-transaction rollback: adoption update + DB trigger event roll back together
        with self.assertRaises(RuntimeError):
            with self.db.write_tx() as conn:
                conn.execute(
                    """
                    UPDATE experiment_conclusions
                    SET adoption_status='approved', reviewed_by='rollback_actor',
                        reviewed_at='2026-12-11T00:00:00Z', updated_at='2026-12-11T00:00:00Z'
                    WHERE conclusion_id='conc_s131_1'
                    """
                )
                raise RuntimeError("Simulated crash after adoption update")

        self.assertEqual(repo.get_conclusion("conc_s131_1")["adoption_status"], "pending_review")  # type: ignore[index]
        self.assertFalse(any(e["event_type"] == "adoption_reviewed" for e in svc.list_events("exp_s131_1")))

        # Service layer normal calls: separated declared actors & ZERO duplicate adoption events
        svc.review_conclusion(
            conclusion_id="conc_s131_1",
            decision="approved",
            reviewed_by="alice_reviewer",
            reviewed_at="2026-12-12T01:00:00Z",
        )
        svc.apply_conclusion(
            conclusion_id="conc_s131_1",
            applied_by="bob_applier",
            applied_at="2026-12-12T02:00:00Z",
        )
        svc.supersede_conclusion(
            conclusion_id="conc_s131_1",
            superseded_by="carol_superseder",
            superseded_at="2026-12-13T01:00:00Z",
        )

        adoption_events = [
            e for e in svc.list_events("exp_s131_1") if e["event_type"].startswith("adoption_")
        ]
        self.assertEqual(len(adoption_events), 3)
        self.assertEqual(
            [(e["event_type"], e["actor"]) for e in adoption_events],
            [
                ("adoption_reviewed", "alice_reviewer"),
                ("adoption_applied", "bob_applier"),
                ("adoption_superseded", "carol_superseder"),
            ],
        )
        for ev in adoption_events:
            pl = json.loads(ev["payload_json"])
            self.assertEqual(pl["source"], "db_trigger")
            self.assertEqual(pl["actor_identity_type"], "declared_unauthenticated")

        # Manual insertion of adoption_* events forbidden
        with self.assertRaises(ValueError):
            repo.append_event(
                experiment_id="exp_s131_1",
                event_type="adoption_applied",
                actor="dup",
                payload={},
            )

        # Approval / application / supersede fields immutable once set
        for bad_sql in [
            "UPDATE experiment_conclusions SET reviewed_by='evil' WHERE conclusion_id='conc_s131_1'",
            "UPDATE experiment_conclusions SET applied_by='evil' WHERE conclusion_id='conc_s131_1'",
            "UPDATE experiment_conclusions SET superseded_by='evil' WHERE conclusion_id='conc_s131_1'",
            "UPDATE experiment_conclusions SET adoption_status='approved' WHERE conclusion_id='conc_s131_1'",
        ]:
            with self.assertRaises(sqlite3.IntegrityError):
                with self.db.write_tx() as conn:
                    conn.execute(bad_sql)

        # experiment_events is append-only
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.write_tx() as conn:
                conn.execute("DELETE FROM experiment_events WHERE experiment_id='exp_s131_1'")

        # Excluded content_id cannot re-enroll in same experiment, and content deletion is RESTRICTed
        batches = IngestionBatchRepo(self.db)
        contents = ContentRepo(self.db)
        batches.start_batch(batch_id="b_s131", source_name="test")
        contents.upsert_content(
            content_id="cnt_s131_1",
            title="Test Video",
            asset_type="short_video",
            length_bucket="short",
        )
        asgn = repo.assign_sample(
            experiment_id="exp_s131_1",
            platform="douyin",
            arm="control",
            content_id="cnt_s131_1",
            assignment_status="enrolled",
        )
        svc.exclude_sample(
            assignment_id=asgn["assignment_id"],
            exclusion_reason="Off-topic edit",
            actor="creator_leo",
        )
        with self.assertRaises(sqlite3.IntegrityError):
            repo.assign_sample(
                experiment_id="exp_s131_1",
                platform="douyin",
                arm="treatment",
                content_id="cnt_s131_1",
                assignment_status="enrolled",
            )
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.write_tx() as conn:
                conn.execute("DELETE FROM contents WHERE content_id='cnt_s131_1'")

    def test_05_historical_0001_semantics_and_migrated_flag_protection(self) -> None:
        # Start from 0001-only DB with historical running/stopped experiments & excluded assignment
        sql_0001_dir = self.tmp / "sql_hist_0001"
        sql_0001_dir.mkdir()
        shutil.copy2(SQL_0001_PATH, sql_0001_dir / "0001_initial_growth_schema.sql")
        self.assertEqual(MigrationRunner(self.db, sql_dir=sql_0001_dir).apply_all(), ["0001"])

        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO experiments (
                    experiment_id, name, hypothesis, platform, variable_name,
                    control_desc, treatment_desc, primary_metric, status,
                    start_at, end_at, min_sample_per_arm, created_at, updated_at
                ) VALUES (
                    'exp_hist_0001', 'Legacy Stopped', 'H', 'douyin', 'hook',
                    'A', 'B', 'views', 'stopped',
                    '2026-11-01T00:00:00Z', '2026-11-10T00:00:00Z',
                    5, '2026-11-01T00:00:00Z', '2026-11-05T00:00:00Z'
                )
                """
            )
            conn.execute(
                """
                INSERT INTO experiment_assignments (
                    experiment_id, platform, arm, assignment_status, assigned_at
                ) VALUES ('exp_hist_0001', 'douyin', 'control', 'excluded', '2026-11-02T00:00:00Z')
                """
            )

        # Apply 0002
        self.assertEqual(MigrationRunner(self.db).apply_all(), ["0002", "0003"])

        # Historical rows keep NULL timestamps/reasons (never fabricated) and migrated_from_version='0001'
        with self.db.read_conn() as conn:
            exp = dict(conn.execute("SELECT * FROM experiments WHERE experiment_id='exp_hist_0001'").fetchone())
            asgn = dict(conn.execute("SELECT * FROM experiment_assignments WHERE experiment_id='exp_hist_0001'").fetchone())
        self.assertEqual(exp["migrated_from_version"], "0001")
        self.assertIsNone(exp["actual_started_at"])
        self.assertIsNone(exp["actual_ended_at"])
        self.assertIsNone(exp["stop_reason"])
        self.assertEqual(asgn["migrated_from_version"], "0001")
        self.assertIsNone(asgn["excluded_at"])
        self.assertIsNone(asgn["exclusion_reason"])

        # Bypass attempts on migrated_from_version must all be blocked
        for bypass_sql in [
            """
            INSERT INTO experiments (
                experiment_id, name, hypothesis, platform, variable_name,
                control_desc, treatment_desc, primary_metric, status,
                start_at, end_at, min_sample_per_arm, migrated_from_version, created_at, updated_at
            ) VALUES (
                'exp_bypass', 'Bypass', 'H', 'douyin', 'hook', 'A', 'B', 'views', 'stopped',
                '2026-12-01T00:00:00Z', '2026-12-10T00:00:00Z', 5, '0001',
                '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z'
            )
            """,
            "UPDATE experiments SET migrated_from_version = NULL WHERE experiment_id = 'exp_hist_0001'",
            "UPDATE experiment_assignments SET migrated_from_version = NULL WHERE experiment_id = 'exp_hist_0001'",
        ]:
            with self.assertRaises(sqlite3.IntegrityError):
                with self.db.write_tx() as conn:
                    conn.execute(bypass_sql)

    # ------------------------------------------------------------------
    # 15. Independent 0001 Fixture: Backup/Restore, 0002 Migration, Rollback, Integrity, Indexes & Triggers
    # ------------------------------------------------------------------
    def test_06_isolated_0001_fixture_migration_rollback_fk_indexes_triggers_and_backup_restore(self) -> None:
        from workbench.services.growth.repo import MetricsRepo

        # Build an independent 0001-only temporary database fixture (never depends on production DB)
        sql_0001_dir = self.tmp / "sql_0001_fixture"
        sql_0001_dir.mkdir()
        shutil.copy2(SQL_0001_PATH, sql_0001_dir / "0001_initial_growth_schema.sql")

        fixture_db_path = self.tmp / "fixture_0001_growth.sqlite3"
        fixture_db = GrowthDB(fixture_db_path)
        self.assertEqual(MigrationRunner(fixture_db, sql_dir=sql_0001_dir).apply_all(), ["0001"])

        # Seed representative 0001 rows across core tables with valid FK relationships
        batches = IngestionBatchRepo(fixture_db)
        contents = ContentRepo(fixture_db)
        metrics = MetricsRepo(fixture_db)
        batches.start_batch(batch_id="b_fix_0001", source_name="fixture_seed")
        contents.upsert_content(
            content_id="cnt_fix_1",
            title="Fixture Video 1",
            asset_type="short_video",
            length_bucket="short",
        )
        contents.upsert_publication(
            pub_id="pub_fix_1",
            content_id="cnt_fix_1",
            platform="douyin",
            platform_item_id="dy_fix_1",
            title="Fixture Video 1",
            asset_type="short_video",
            length_bucket="short",
            published_at="2026-11-20 10:00",
            ingestion_batch_id="b_fix_0001",
        )
        snap = metrics.insert_publication_snapshot(
            pub_id="pub_fix_1",
            obs_window="t_72h",
            source_record_key="k_fix_pub_1_t72h",
            ingestion_batch_id="b_fix_0001",
            views=1250,
            completion_rate=0.31,
            captured_at="2026-11-23T10:00:00Z",
        )
        with fixture_db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO experiments (
                    experiment_id, name, hypothesis, platform, variable_name,
                    control_desc, treatment_desc, primary_metric, status,
                    start_at, end_at, min_sample_per_arm, created_at, updated_at
                ) VALUES (
                    'exp_fix_0001', 'Fixture 0001 Exp', 'Hook improves views', 'douyin', 'hook_style',
                    'Old hook', 'Result-first hook', 'views', 'running',
                    '2026-11-18T00:00:00Z', '2026-11-30T00:00:00Z',
                    5, '2026-11-18T00:00:00Z', '2026-11-20T00:00:00Z'
                )
                """
            )
            conn.execute(
                """
                INSERT INTO experiment_assignments (
                    experiment_id, platform, arm, content_id, pub_id,
                    obs_snapshot_id, assignment_status, assigned_at
                ) VALUES (
                    'exp_fix_0001', 'douyin', 'control', 'cnt_fix_1', 'pub_fix_1',
                    ?, 'observed_valid', '2026-11-20T10:00:00Z'
                )
                """,
                (snap["snapshot_id"],),
            )

        tracked_tables = (
            "ingestion_batches",
            "contents",
            "content_publications",
            "publication_metrics_snapshots",
            "experiments",
            "experiment_assignments",
        )

        def _row_counts(db_obj: GrowthDB) -> dict[str, int]:
            with db_obj.read_conn() as c:
                return {t: int(c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]) for t in tracked_tables}

        orig_counts = _row_counts(fixture_db)
        self.assertEqual(orig_counts["contents"], 1)
        self.assertEqual(orig_counts["content_publications"], 1)
        self.assertEqual(orig_counts["publication_metrics_snapshots"], 1)
        self.assertEqual(orig_counts["experiments"], 1)
        self.assertEqual(orig_counts["experiment_assignments"], 1)

        # Snapshot original 0001 indexes and triggers before 0002
        with fixture_db.read_conn() as conn:
            orig_indexes = {
                (r["name"], r["tbl_name"])
                for r in conn.execute(
                    "SELECT name, tbl_name FROM sqlite_master WHERE type='index' AND sql IS NOT NULL"
                ).fetchall()
            }
            orig_triggers = {
                (r["name"], r["tbl_name"], r["sql"])
                for r in conn.execute(
                    "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='trigger'"
                ).fetchall()
            }

        # S1.2.4 Backup & Restore drill before migration
        backup_root = self.tmp / "backups"
        mgr = GrowthBackupManager(backup_root)
        manifest = mgr.create_backup(fixture_db)
        bdir = backup_root / manifest.backup_id
        mgr.verify_backup(bdir)
        restored_path = self.tmp / "restored_before_0002.sqlite3"
        mgr.restore_backup(bdir, restored_path)
        restored_db = GrowthDB(restored_path)
        with restored_db.read_conn() as rconn:
            self.assertEqual([r[0] for r in rconn.execute("PRAGMA integrity_check;").fetchall()], ["ok"])
            self.assertEqual(rconn.execute("PRAGMA foreign_key_check;").fetchall(), [])
        self.assertEqual(_row_counts(restored_db), orig_counts)

        # Atomic failure rollback check on an isolated copy of the seeded 0001 fixture
        rb_copy_path = self.tmp / "fixture_0001_rollback.sqlite3"
        shutil.copy2(fixture_db_path, rb_copy_path)
        rb_db = GrowthDB(rb_copy_path)
        with rb_db.read_conn() as rb_conn:
            rb_schema_before = {
                (r["type"], r["name"], r["tbl_name"], r["sql"])
                for r in rb_conn.execute(
                    "SELECT type, name, tbl_name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
                ).fetchall()
            }
        faulty_0002 = MigrationSpec(
            version="0002",
            name="faulty_0002_rollback_check",
            sql=SQL_0002_PATH.read_text(encoding="utf-8") + "\nSELECT * FROM __nonexistent_s137_rollback_tbl__;\n",
            execution_mode="atomic",
        )
        with self.assertRaises(sqlite3.OperationalError):
            MigrationRunner(rb_db, sql_dir=sql_0001_dir).apply_all(extra_migrations=[faulty_0002])
        with rb_db.read_conn() as rb_conn:
            rb_schema_after = {
                (r["type"], r["name"], r["tbl_name"], r["sql"])
                for r in rb_conn.execute(
                    "SELECT type, name, tbl_name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
                ).fetchall()
            }
            self.assertEqual(rb_schema_after, rb_schema_before)
            self.assertEqual(
                [r["version"] for r in rb_conn.execute("SELECT version FROM schema_migrations;").fetchall()],
                ["0001"],
            )
            self.assertIsNone(
                rb_conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='experiment_conclusions';"
                ).fetchone()
            )
            self.assertEqual([r[0] for r in rb_conn.execute("PRAGMA integrity_check;").fetchall()], ["ok"])
            self.assertEqual(rb_conn.execute("PRAGMA foreign_key_check;").fetchall(), [])
        self.assertEqual(_row_counts(rb_db), orig_counts)

        # Run real 0002 migration + idempotency on the seeded 0001 fixture
        runner = MigrationRunner(fixture_db)
        self.assertEqual(runner.apply_all(), ["0002", "0003"])
        self.assertEqual(runner.apply_all(), [])

        with fixture_db.read_conn() as conn:
            self.assertEqual([r[0] for r in conn.execute("PRAGMA integrity_check;").fetchall()], ["ok"])
            self.assertEqual(conn.execute("PRAGMA foreign_key_check;").fetchall(), [])

            exp_row = conn.execute(
                "SELECT migrated_from_version FROM experiments WHERE experiment_id = 'exp_fix_0001'"
            ).fetchone()
            asgn_row = conn.execute(
                "SELECT migrated_from_version, obs_snapshot_id FROM experiment_assignments WHERE experiment_id = 'exp_fix_0001'"
            ).fetchone()
            self.assertEqual(exp_row["migrated_from_version"], "0001")
            self.assertEqual(asgn_row["migrated_from_version"], "0001")
            self.assertEqual(asgn_row["obs_snapshot_id"], snap["snapshot_id"])

            post_indexes = {
                (r["name"], r["tbl_name"])
                for r in conn.execute(
                    "SELECT name, tbl_name FROM sqlite_master WHERE type='index' AND sql IS NOT NULL"
                ).fetchall()
            }
            post_triggers = {
                (r["name"], r["tbl_name"], r["sql"])
                for r in conn.execute(
                    "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='trigger'"
                ).fetchall()
            }

        # Data counts, all original 0001 indexes/triggers, and new 0002 indexes/triggers must all hold
        self.assertEqual(_row_counts(fixture_db), orig_counts)
        self.assertTrue(orig_indexes.issubset(post_indexes))
        self.assertTrue(orig_triggers.issubset(post_triggers))
        self.assertIn(("uq_experiment_assignments_exp_content", "experiment_assignments"), post_indexes)
        self.assertIn(("uq_experiment_evaluations_single_final", "experiment_evaluations"), post_indexes)
        self.assertGreater(len(post_triggers), len(orig_triggers))

    # ------------------------------------------------------------------
    # 16. Platform Metric Whitelist, Service Enforcement, NULL Preservation & Historical Compatibility
    # ------------------------------------------------------------------
    def test_07_platform_metric_whitelist_enforcement_null_and_historical_compat(self) -> None:
        # Start from 0001-only DB to verify historical readability & soft-archived content visibility
        sql_0001_dir = self.tmp / "sql_compat_0001"
        sql_0001_dir.mkdir()
        shutil.copy2(SQL_0001_PATH, sql_0001_dir / "0001_initial_growth_schema.sql")
        self.assertEqual(MigrationRunner(self.db, sql_dir=sql_0001_dir).apply_all(), ["0001"])

        with self.db.write_tx() as conn:
            # Legacy 0001 experiments using metrics no longer in the formal whitelist
            conn.execute(
                """
                INSERT INTO experiments (
                    experiment_id, name, hypothesis, platform, variable_name,
                    control_desc, treatment_desc, primary_metric, status,
                    start_at, end_at, min_sample_per_arm, created_at, updated_at
                ) VALUES (
                    'exp_legacy_wc_comp', 'Legacy WC Completion', 'H', 'wechat_channels', 'hook',
                    'A', 'B', 'completion_rate', 'completed',
                    '2026-10-01T00:00:00Z', '2026-10-10T00:00:00Z',
                    5, '2026-10-01T00:00:00Z', '2026-10-10T00:00:00Z'
                )
                """
            )
            conn.execute(
                """
                INSERT INTO experiments (
                    experiment_id, name, hypothesis, platform, variable_name,
                    control_desc, treatment_desc, primary_metric, status,
                    start_at, end_at, min_sample_per_arm, created_at, updated_at
                ) VALUES (
                    'exp_legacy_mp_foll', 'Legacy MP Followers', 'H', 'wechat_mp', 'title',
                    'A', 'B', 'new_followers', 'completed',
                    '2026-10-01T00:00:00Z', '2026-10-10T00:00:00Z',
                    5, '2026-10-01T00:00:00Z', '2026-10-10T00:00:00Z'
                )
                """
            )
            # Soft-archived content item must remain queryable after 0002
            conn.execute(
                """
                INSERT INTO contents (
                    content_id, title, asset_type, length_bucket, status, created_at, updated_at
                ) VALUES (
                    'cnt_archived_0001', 'Archived Legacy Video', 'short_video', 'short',
                    'archived', '2026-10-01T00:00:00Z', '2026-10-05T00:00:00Z'
                )
                """
            )

        # Upgrade to 0002
        self.assertEqual(MigrationRunner(self.db).apply_all(), ["0002", "0003"])
        svc = ExperimentLifecycleService(self.db)
        contents = ContentRepo(self.db)

        # 1) Per-platform create_experiment() rejection matrix
        rejected_cases = [
            ("douyin", ["revenue", "rpm", "reads", "article_engagement_rate"]),
            ("wechat_channels", ["completion_rate", "new_followers", "reads", "revenue"]),
            ("wechat_mp", ["new_followers", "views", "completion_rate", "video_engagement_rate", "revenue"]),
            ("toutiao", ["views", "reads", "new_followers", "video_engagement_rate", "article_engagement_rate"]),
        ]
        for platform, bad_metrics in rejected_cases:
            for idx, metric in enumerate(bad_metrics):
                with self.assertRaises(PlatformMetricPolicyError, msg=f"{platform}/{metric} must be rejected"):
                    svc.create_experiment(
                        experiment_id=f"exp_bad_{platform}_{idx}",
                        name="Bad Metric",
                        hypothesis="H",
                        platform=platform,
                        variable_name="v",
                        control_desc="A",
                        treatment_desc="B",
                        primary_metric=metric,
                        start_at="2026-12-01T00:00:00Z",
                        end_at="2026-12-10T00:00:00Z",
                        actor="tester",
                    )

        # 2) Allowed per-platform create_experiment() matrix
        allowed_cases = [
            ("douyin", ["views", "completion_rate", "video_engagement_rate", "new_followers"]),
            ("wechat_channels", ["views", "video_engagement_rate"]),
            ("wechat_mp", ["reads", "article_engagement_rate"]),
        ]
        for platform, ok_metrics in allowed_cases:
            for idx, metric in enumerate(ok_metrics):
                exp = svc.create_experiment(
                    experiment_id=f"exp_ok_{platform}_{idx}",
                    name=f"OK {platform} {metric}",
                    hypothesis="H",
                    platform=platform,
                    variable_name="v",
                    control_desc="A",
                    treatment_desc="B",
                    primary_metric=metric,
                    start_at="2026-12-01T00:00:00Z",
                    end_at="2026-12-10T00:00:00Z",
                    actor="tester",
                )
                self.assertEqual(exp["primary_metric"], metric)

        # 3) record_evaluation() enforces whitelist AND exact match with experiment.primary_metric
        svc.start_experiment(experiment_id="exp_ok_douyin_0", actor="tester")
        svc.complete_experiment(experiment_id="exp_ok_douyin_0", actor="tester")
        # Mismatched metric (completion_rate != views) must fail
        with self.assertRaises(PlatformMetricPolicyError):
            svc.record_evaluation(
                evaluation_id="eval_mismatch_1",
                experiment_id="exp_ok_douyin_0",
                obs_window="t_72h",
                control_valid_n=5,
                treatment_valid_n=5,
                primary_metric_name="completion_rate",
                control_metric_value=0.3,
                treatment_metric_value=0.4,
                relative_lift=0.33,
                statistical_summary={},
                actor="tester",
                is_interim=False,
            )

        # 4) NULL metric values must remain None (never zero-filled)
        ev_null = svc.record_evaluation(
            evaluation_id="eval_null_preserve",
            experiment_id="exp_ok_douyin_0",
            obs_window="t_24h",
            control_valid_n=0,
            treatment_valid_n=0,
            primary_metric_name="views",
            control_metric_value=None,
            treatment_metric_value=None,
            relative_lift=None,
            statistical_summary={"verdict": "insufficient_sample"},
            actor="tester",
            is_interim=True,
        )
        self.assertIsNone(ev_null["control_metric_value"])
        self.assertIsNone(ev_null["treatment_metric_value"])
        self.assertIsNone(ev_null["relative_lift"])
        evals = svc.list_evaluations("exp_ok_douyin_0")
        self.assertEqual(len(evals), 1)
        self.assertIsNone(evals[0]["control_metric_value"])
        self.assertIsNone(evals[0]["treatment_metric_value"])
        self.assertIsNone(evals[0]["relative_lift"])

        # 5) Historical 0001 experiments remain readable, but cannot receive new evaluations for disallowed metrics
        leg_wc = svc.get_experiment("exp_legacy_wc_comp")
        leg_mp = svc.get_experiment("exp_legacy_mp_foll")
        self.assertIsNotNone(leg_wc)
        self.assertIsNotNone(leg_mp)
        self.assertEqual(leg_wc["migrated_from_version"], "0001")  # type: ignore[index]
        self.assertEqual(leg_wc["primary_metric"], "completion_rate")  # type: ignore[index]
        self.assertEqual(leg_mp["primary_metric"], "new_followers")  # type: ignore[index]
        with self.assertRaises(PlatformMetricPolicyError):
            svc.record_evaluation(
                evaluation_id="eval_legacy_wc_reject",
                experiment_id="exp_legacy_wc_comp",
                obs_window="t_72h",
                control_valid_n=5,
                treatment_valid_n=5,
                primary_metric_name="completion_rate",
                control_metric_value=0.2,
                treatment_metric_value=0.3,
                relative_lift=0.5,
                statistical_summary={},
                actor="tester",
                is_interim=False,
            )

        # 6) Soft-archived content remains queryable after 0002
        archived = contents.get_content("cnt_archived_0001")
        self.assertIsNotNone(archived)
        self.assertEqual(archived["status"], "archived")  # type: ignore[index]

    # ------------------------------------------------------------------
    # 17. Unified Whitelist Across Legacy Entrypoints (closed_loop, experiment_engine) & API Layer
    # ------------------------------------------------------------------
    def test_08_unified_policy_across_legacy_entrypoints_and_api(self) -> None:
        import asyncio
        import sys
        from aiohttp import web
        from aiohttp.test_utils import make_mocked_request

        from workbench.services.growth.repo import MetricsRepo
        from workbench.services.growth.services import (
            create_controlled_experiment,
            evaluate_experiment,
        )

        # Start from 0001-only DB with a legacy non-whitelisted experiment
        sql_0001_dir = self.tmp / "sql_unified_0001"
        sql_0001_dir.mkdir()
        shutil.copy2(SQL_0001_PATH, sql_0001_dir / "0001_initial_growth_schema.sql")
        self.assertEqual(MigrationRunner(self.db, sql_dir=sql_0001_dir).apply_all(), ["0001"])

        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO experiments (
                    experiment_id, name, hypothesis, platform, variable_name,
                    control_desc, treatment_desc, primary_metric, status,
                    start_at, end_at, min_sample_per_arm, created_at, updated_at
                ) VALUES (
                    'exp_legacy_eval_wc', 'Legacy WC Completion', 'H', 'wechat_channels', 'hook',
                    'A', 'B', 'completion_rate', 'running',
                    '2026-10-01T00:00:00Z', '2026-10-10T00:00:00Z',
                    2, '2026-10-01T00:00:00Z', '2026-10-10T00:00:00Z'
                )
                """
            )
        self.assertEqual(MigrationRunner(self.db).apply_all(), ["0002", "0003"])

        # 1) Legacy create_controlled_experiment() enforces exact 4-metric Douyin whitelist
        for ok_m in ("views", "completion_rate", "video_engagement_rate", "new_followers"):
            created = create_controlled_experiment(
                self.db,
                name=f"Legacy Entry Douyin {ok_m}",
                platform="douyin",
                variable_name=f"hook_{ok_m}",
                primary_metric=ok_m,
                min_sample_per_arm=5,
            )
            self.assertEqual(created["primary_metric"], ok_m)
            self.assertEqual(created["status"], "running")

        for bad_m in ("revenue", "rpm", "reads", "article_engagement_rate"):
            with self.assertRaises(PlatformMetricPolicyError):
                create_controlled_experiment(
                    self.db,
                    name=f"Legacy Entry Bad Douyin {bad_m}",
                    platform="douyin",
                    variable_name="hook",
                    primary_metric=bad_m,
                    min_sample_per_arm=5,
                )

        # 2) Legacy create_controlled_experiment() rejects ALL Toutiao formal experiments
        for tt_m in ("views", "reads", "new_followers", "article_engagement_rate"):
            with self.assertRaises(PlatformMetricPolicyError):
                create_controlled_experiment(
                    self.db,
                    name=f"Legacy Entry Toutiao {tt_m}",
                    platform="toutiao",
                    variable_name="title",
                    primary_metric=tt_m,
                    min_sample_per_arm=5,
                )

        # 3) Legacy evaluate_experiment() on historical 0001 non-whitelisted experiment:
        #    rejected by default, allowed ONLY with explicit allow_legacy_non_whitelisted=True
        with self.assertRaises(PlatformMetricPolicyError):
            evaluate_experiment(self.db, experiment_id="exp_legacy_eval_wc")

        diag = evaluate_experiment(
            self.db,
            experiment_id="exp_legacy_eval_wc",
            allow_legacy_non_whitelisted=True,
        )
        self.assertTrue(diag.note.startswith("[legacy_0001_diagnostic_only]"))
        self.assertEqual(diag.verdict, "insufficient_sample")

        # Non-legacy experiment bypassing Service via direct Repo insert must STILL be rejected
        # by evaluate_experiment() even if allow_legacy_non_whitelisted=True
        repo = ExperimentRepo(self.db)
        repo.create_experiment(
            experiment_id="exp_bypass_new_wc",
            name="Bypassed WC",
            hypothesis="H",
            platform="wechat_channels",
            variable_name="hook",
            control_desc="A",
            treatment_desc="B",
            primary_metric="completion_rate",
            start_at="2026-12-01T00:00:00Z",
            end_at="2026-12-10T00:00:00Z",
            status="running",
            min_sample_per_arm=2,
        )
        with self.assertRaises(PlatformMetricPolicyError):
            evaluate_experiment(
                self.db,
                experiment_id="exp_bypass_new_wc",
                allow_legacy_non_whitelisted=True,
            )

        # 4) Formal derived metric evaluation (wechat_mp article_engagement_rate with favorites=NULL)
        mp_exp = create_controlled_experiment(
            self.db,
            name="MP Article Engagement",
            platform="wechat_mp",
            variable_name="cover",
            primary_metric="article_engagement_rate",
            min_sample_per_arm=3,
        )
        batches = IngestionBatchRepo(self.db)
        contents = ContentRepo(self.db)
        metrics = MetricsRepo(self.db)
        batches.start_batch(batch_id="b_mp_eng", source_name="test")
        for arm, likes_list in (("control", [10, 12, 14]), ("treatment", [30, 32, 34])):
            for i, lk in enumerate(likes_list, start=1):
                pid = f"pub_mp_{arm}_{i}"
                contents.upsert_publication(
                    pub_id=pid,
                    platform="wechat_mp",
                    platform_item_id=pid,
                    title=pid,
                    asset_type="article",
                    length_bucket="unknown",
                    published_at="2026-12-15 10:00",
                    ingestion_batch_id="b_mp_eng",
                )
                # favorites is intentionally None (real wechat_mp coverage is 0/477);
                # comments=0 represents real zero comments (distinct from comments=None missing)
                snap = metrics.insert_publication_snapshot(
                    pub_id=pid,
                    obs_window="t_72h",
                    source_record_key=f"k_{pid}",
                    ingestion_batch_id="b_mp_eng",
                    reads=100,
                    likes=lk,
                    comments=0 if i == 1 else 2,
                    shares=4,
                    favorites=None,
                )
                asgn = repo.assign_sample(
                    experiment_id=mp_exp["experiment_id"],
                    platform="wechat_mp",
                    arm=arm,
                    pub_id=pid,
                    assignment_status="published",
                )
                repo.bind_observation_snapshot(
                    assignment_id=asgn["assignment_id"],
                    obs_snapshot_id=snap["snapshot_id"],
                )
        mp_res = evaluate_experiment(self.db, experiment_id=mp_exp["experiment_id"])
        self.assertEqual(mp_res.verdict, "win")
        self.assertIsNotNone(mp_res.control_median)
        self.assertIsNotNone(mp_res.treatment_median)

        # 5) API layer POST /api/growth/experiments enforces unified whitelist (400 on violation, 201 on valid)
        wb_dir = str(REPO_ROOT / "workbench")
        if wb_dir not in sys.path:
            sys.path.insert(0, wb_dir)
        from routes import growth as growth_routes  # noqa: E402

        def _json_req(payload: dict, app: web.Application):
            raw = json.dumps(payload).encode("utf-8")

            class _Reader:
                def __init__(self) -> None:
                    self._done = False

                def at_eof(self) -> bool:
                    return self._done

                async def readany(self) -> bytes:
                    if self._done:
                        return b""
                    self._done = True
                    return raw

                async def read(self) -> bytes:
                    return await self.readany()

            return make_mocked_request(
                "POST",
                "/api/growth/experiments",
                headers={"Content-Type": "application/json"},
                payload=_Reader(),
                app=app,
            )

        async def _check_api() -> None:
            app = web.Application()
            app[growth_routes.GROWTH_DB_KEY] = self.db
            growth_routes.setup_growth_routes(app)

            for plat, bad_m in [
                ("douyin", "revenue"),
                ("wechat_channels", "completion_rate"),
                ("wechat_mp", "new_followers"),
                ("toutiao", "views"),
            ]:
                resp = await growth_routes.post_api_growth_create_experiment(
                    _json_req(
                        {
                            "name": f"API Reject {plat} {bad_m}",
                            "platform": plat,
                            "variable_name": "hook",
                            "primary_metric": bad_m,
                            "min_sample_per_arm": 5,
                        },
                        app,
                    )
                )
                self.assertEqual(resp.status, 400, msg=f"API must reject {plat}/{bad_m}")

            resp_ok = await growth_routes.post_api_growth_create_experiment(
                _json_req(
                    {
                        "name": "API Accept Douyin Completion",
                        "platform": "douyin",
                        "variable_name": "api_hook_style",
                        "primary_metric": "completion_rate",
                        "min_sample_per_arm": 5,
                    },
                    app,
                )
            )
            self.assertEqual(resp_ok.status, 201)
            body = json.loads(resp_ok.body)
            self.assertEqual(body["experiment"]["primary_metric"], "completion_rate")
            events = ExperimentLifecycleService(self.db).list_events(body["experiment"]["experiment_id"])
            self.assertEqual([e["event_type"] for e in events], ["experiment_created", "experiment_started"])

        asyncio.run(_check_api())

    # ------------------------------------------------------------------
    # 18. P1/P2 Regressions: metric_valid_count Gate, Atomic Audit TX, Strict NULL & DB Status Trigger
    # ------------------------------------------------------------------
    def test_09_p1_metric_valid_count_atomic_audit_strict_null_and_status_trigger(self) -> None:
        from workbench.services.growth.repo import MetricsRepo
        from workbench.services.growth.services import evaluate_experiment

        MigrationRunner(self.db).apply_all()
        svc = ExperimentLifecycleService(self.db)
        repo = ExperimentRepo(self.db)
        batches = IngestionBatchRepo(self.db)
        contents = ContentRepo(self.db)
        metrics = MetricsRepo(self.db)
        batches.start_batch(batch_id="b_p1_reg", source_name="test")

        # 1) P1: observed_valid_count >= min_sample_per_arm, but metric_valid_count < min_sample_per_arm
        #    -> MUST return verdict='insufficient_sample' (NULL samples never count toward metric_valid_count)
        svc.create_experiment(
            experiment_id="exp_p1_null_gate",
            name="Douyin Completion NULL Gate",
            hypothesis="H",
            platform="douyin",
            variable_name="hook_null_gate",
            control_desc="A",
            treatment_desc="B",
            primary_metric="completion_rate",
            start_at="2026-12-01T00:00:00Z",
            end_at="2026-12-10T00:00:00Z",
            actor="tester",
            min_sample_per_arm=4,
        )
        svc.start_experiment(experiment_id="exp_p1_null_gate", actor="tester")

        # 5 observed_valid per arm, but 2 per arm have completion_rate=None -> metric_valid_count=3 < 4
        for arm, comp_vals in (
            ("control", [0.20, 0.22, 0.24, None, None]),
            ("treatment", [0.50, 0.52, 0.54, None, None]),
        ):
            for idx, cv in enumerate(comp_vals, start=1):
                pid = f"pub_nullgate_{arm}_{idx}"
                contents.upsert_publication(
                    pub_id=pid,
                    platform="douyin",
                    platform_item_id=pid,
                    title=pid,
                    asset_type="short_video",
                    length_bucket="short",
                    published_at="2026-12-03 10:00",
                    ingestion_batch_id="b_p1_reg",
                )
                snap = metrics.insert_publication_snapshot(
                    pub_id=pid,
                    obs_window="t_72h",
                    source_record_key=f"k_{pid}",
                    ingestion_batch_id="b_p1_reg",
                    views=1000,
                    completion_rate=cv,
                )
                asgn = repo.assign_sample(
                    experiment_id="exp_p1_null_gate",
                    platform="douyin",
                    arm=arm,
                    pub_id=pid,
                    assignment_status="published",
                )
                repo.bind_observation_snapshot(
                    assignment_id=asgn["assignment_id"],
                    obs_snapshot_id=snap["snapshot_id"],
                )

        res_null_gate = evaluate_experiment(self.db, experiment_id="exp_p1_null_gate")
        self.assertEqual(res_null_gate.verdict, "insufficient_sample")
        self.assertEqual(res_null_gate.sample_counts["control"]["valid_observed_count"], 5)
        self.assertEqual(res_null_gate.sample_counts["treatment"]["valid_observed_count"], 5)
        self.assertEqual(res_null_gate.sample_counts["control"]["metric_valid_count"], 3)
        self.assertEqual(res_null_gate.sample_counts["treatment"]["metric_valid_count"], 3)

        # 2) P1: wechat_mp article_engagement_rate strict NULL policy (comments=None EXCLUDED, never zero-filled)
        svc.create_experiment(
            experiment_id="exp_p1_mp_strict",
            name="MP Strict NULL",
            hypothesis="H",
            platform="wechat_mp",
            variable_name="title_strict",
            control_desc="A",
            treatment_desc="B",
            primary_metric="article_engagement_rate",
            start_at="2026-12-01T00:00:00Z",
            end_at="2026-12-10T00:00:00Z",
            actor="tester",
            min_sample_per_arm=3,
        )
        svc.start_experiment(experiment_id="exp_p1_mp_strict", actor="tester")
        # 3 observed_valid per arm, but 1 control has comments=None -> control metric_valid_count=2 < 3
        for arm, rows_spec in (
            ("control", [(10, 0, 2), (12, 0, 2), (14, None, 2)]),
            ("treatment", [(30, 0, 4), (32, 1, 4), (34, 2, 4)]),
        ):
            for idx, (lk, cm, sh) in enumerate(rows_spec, start=1):
                pid = f"pub_mpstrict_{arm}_{idx}"
                contents.upsert_publication(
                    pub_id=pid,
                    platform="wechat_mp",
                    platform_item_id=pid,
                    title=pid,
                    asset_type="article",
                    length_bucket="unknown",
                    published_at="2026-12-03 10:00",
                    ingestion_batch_id="b_p1_reg",
                )
                snap = metrics.insert_publication_snapshot(
                    pub_id=pid,
                    obs_window="t_72h",
                    source_record_key=f"k_{pid}",
                    ingestion_batch_id="b_p1_reg",
                    reads=100,
                    likes=lk,
                    comments=cm,
                    shares=sh,
                    favorites=None,
                )
                asgn = repo.assign_sample(
                    experiment_id="exp_p1_mp_strict",
                    platform="wechat_mp",
                    arm=arm,
                    pub_id=pid,
                    assignment_status="published",
                )
                repo.bind_observation_snapshot(
                    assignment_id=asgn["assignment_id"],
                    obs_snapshot_id=snap["snapshot_id"],
                )
        res_mp_strict = evaluate_experiment(self.db, experiment_id="exp_p1_mp_strict")
        self.assertEqual(res_mp_strict.verdict, "insufficient_sample")
        self.assertEqual(res_mp_strict.sample_counts["control"]["valid_observed_count"], 3)
        self.assertEqual(res_mp_strict.sample_counts["control"]["metric_valid_count"], 2)
        self.assertEqual(res_mp_strict.sample_counts["treatment"]["metric_valid_count"], 3)

        # 3) P1: Single-transaction atomicity — business write MUST roll back if audit event fails
        # 3a. create_experiment rollback when actor is invalid (append_event raises ValueError)
        with self.assertRaises(ValueError):
            svc.create_experiment(
                experiment_id="exp_atomic_rb_create",
                name="Should Rollback",
                hypothesis="H",
                platform="douyin",
                variable_name="rb_var",
                control_desc="A",
                treatment_desc="B",
                primary_metric="views",
                start_at="2026-12-01T00:00:00Z",
                end_at="2026-12-10T00:00:00Z",
                actor="   ",
            )
        self.assertIsNone(svc.get_experiment("exp_atomic_rb_create"))

        # 3b. start / stop / exclude / record_evaluation / create_conclusion rollback on simulated audit failure
        svc.create_experiment(
            experiment_id="exp_atomic_rb_ops",
            name="Atomic Ops",
            hypothesis="H",
            platform="douyin",
            variable_name="rb_ops",
            control_desc="A",
            treatment_desc="B",
            primary_metric="views",
            start_at="2026-12-01T00:00:00Z",
            end_at="2026-12-10T00:00:00Z",
            actor="creator",
        )
        orig_append = svc.repo.append_event

        def _boom(*args: Any, **kwargs: Any) -> Dict[str, Any]:
            raise RuntimeError("Simulated audit write crash")

        try:
            svc.repo.append_event = _boom  # type: ignore[method-assign]
            with self.assertRaises(RuntimeError):
                svc.start_experiment(experiment_id="exp_atomic_rb_ops", actor="creator")
            self.assertEqual(svc.get_experiment("exp_atomic_rb_ops")["status"], "draft")  # type: ignore[index]

            with self.assertRaises(RuntimeError):
                svc.stop_experiment(experiment_id="exp_atomic_rb_ops", stop_reason="test", actor="creator")
            self.assertEqual(svc.get_experiment("exp_atomic_rb_ops")["status"], "draft")  # type: ignore[index]
        finally:
            svc.repo.append_event = orig_append  # type: ignore[method-assign]

        # Advance cleanly, then test exclude_sample, record_evaluation, create_conclusion atomic rollback
        svc.start_experiment(experiment_id="exp_atomic_rb_ops", actor="creator")
        self._seed_window_samples(
            experiment_id="exp_atomic_rb_ops",
            platform="douyin",
            obs_window="t_72h",
            metric_col="views",
            control_vals=[80, 90, 100, 110, 120],
            treatment_vals=[180, 190, 200, 210, 220],
            batch_id="b_p1_reg",
            pub_prefix="pub_rb_ops",
            assign_samples=True,
        )
        contents.upsert_content(
            content_id="cnt_rb_1",
            title="RB Content",
            asset_type="short_video",
            length_bucket="short",
        )
        asgn_rb = repo.assign_sample(
            experiment_id="exp_atomic_rb_ops",
            platform="douyin",
            arm="control",
            content_id="cnt_rb_1",
            assignment_status="enrolled",
        )
        try:
            svc.repo.append_event = _boom  # type: ignore[method-assign]
            with self.assertRaises(RuntimeError):
                svc.exclude_sample(
                    assignment_id=asgn_rb["assignment_id"],
                    exclusion_reason="bad",
                    actor="creator",
                )
            with self.db.read_conn() as conn:
                st = conn.execute(
                    "SELECT assignment_status FROM experiment_assignments WHERE assignment_id = ?",
                    (asgn_rb["assignment_id"],),
                ).fetchone()[0]
            self.assertEqual(st, "enrolled")

            with self.assertRaises(RuntimeError):
                svc.record_evaluation(
                    evaluation_id="eval_rb_1",
                    experiment_id="exp_atomic_rb_ops",
                    obs_window="t_72h",
                    control_valid_n=5,
                    treatment_valid_n=5,
                    primary_metric_name="views",
                    control_metric_value=100.0,
                    treatment_metric_value=200.0,
                    relative_lift=1.0,
                    statistical_summary={"verdict": "win"},
                    actor="creator",
                )
            self.assertEqual(svc.list_evaluations("exp_atomic_rb_ops"), [])
        finally:
            svc.repo.append_event = orig_append  # type: ignore[method-assign]

        svc.complete_experiment(experiment_id="exp_atomic_rb_ops", actor="creator")
        svc.record_evaluation(
            evaluation_id="eval_rb_ok",
            experiment_id="exp_atomic_rb_ops",
            obs_window="t_72h",
            control_valid_n=5,
            treatment_valid_n=5,
            primary_metric_name="views",
            control_metric_value=100.0,
            treatment_metric_value=200.0,
            relative_lift=1.0,
            statistical_summary={"verdict": "win"},
            actor="creator",
        )
        try:
            svc.repo.append_event = _boom  # type: ignore[method-assign]
            with self.assertRaises(RuntimeError):
                svc.create_conclusion(
                    conclusion_id="conc_rb_1",
                    experiment_id="exp_atomic_rb_ops",
                    evaluation_id="eval_rb_ok",
                    verdict="treatment_wins",
                    confidence_level="high",
                    summary="S",
                    recommended_action="A",
                    actor="creator",
                )
            self.assertIsNone(repo.get_conclusion("conc_rb_1"))
        finally:
            svc.repo.append_event = orig_append  # type: ignore[method-assign]

        # 4) P2: DB-level experiments.status state machine trigger blocks illegal direct-SQL transitions
        svc.create_experiment(
            experiment_id="exp_db_sm_draft",
            name="DB State Machine Draft",
            hypothesis="H",
            platform="douyin",
            variable_name="sm_var",
            control_desc="A",
            treatment_desc="B",
            primary_metric="views",
            start_at="2026-12-01T00:00:00Z",
            end_at="2026-12-10T00:00:00Z",
            actor="creator",
        )
        # draft -> completed is forbidden even via direct SQL
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.write_tx() as conn:
                conn.execute(
                    """
                    UPDATE experiments
                    SET status = 'completed', actual_ended_at = '2026-12-10T00:00:00Z'
                    WHERE experiment_id = 'exp_db_sm_draft'
                    """
                )
        # completed -> running / draft / stopped are forbidden via direct SQL
        for bad_target in ("running", "draft", "stopped"):
            with self.assertRaises(sqlite3.IntegrityError):
                with self.db.write_tx() as conn:
                    conn.execute(
                        """
                        UPDATE experiments
                        SET status = ?, stop_reason = 'illegal'
                        WHERE experiment_id = 'exp_atomic_rb_ops'
                        """,
                        (bad_target,),
                    )
        # completed -> invalidated (with stop_reason) IS allowed, then invalidated -> anything is forbidden
        with self.db.write_tx() as conn:
            conn.execute(
                """
                UPDATE experiments
                SET status = 'invalidated', stop_reason = 'post-hoc data issue'
                WHERE experiment_id = 'exp_atomic_rb_ops'
                """
            )
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.write_tx() as conn:
                conn.execute(
                    "UPDATE experiments SET status = 'completed' WHERE experiment_id = 'exp_atomic_rb_ops'"
                )

    # ------------------------------------------------------------------
    # 19. Round-3 P1 Regressions: Cross-Platform Sample Guard, Cross-Experiment Conclusion Guard,
    #     and complete_experiment / invalidate_experiment Atomic Audit Rollback
    # ------------------------------------------------------------------
    def test_10_cross_platform_sample_cross_exp_conclusion_and_complete_invalidate_rollback(self) -> None:
        MigrationRunner(self.db).apply_all()
        svc = ExperimentLifecycleService(self.db)
        repo = ExperimentRepo(self.db)
        batches = IngestionBatchRepo(self.db)
        contents = ContentRepo(self.db)
        batches.start_batch(batch_id="b_r3", source_name="test")

        # Seed two experiments on different platforms (Douyin & WeChat MP)
        svc.create_experiment(
            experiment_id="exp_r3_dy",
            name="Douyin Hook R3",
            hypothesis="H",
            platform="douyin",
            variable_name="hook_r3",
            control_desc="A",
            treatment_desc="B",
            primary_metric="views",
            start_at="2026-12-01T00:00:00Z",
            end_at="2026-12-10T00:00:00Z",
            actor="creator",
        )
        svc.start_experiment(experiment_id="exp_r3_dy", actor="creator")

        svc.create_experiment(
            experiment_id="exp_r3_mp",
            name="WeChat MP Title R3",
            hypothesis="H",
            platform="wechat_mp",
            variable_name="title_r3",
            control_desc="A",
            treatment_desc="B",
            primary_metric="reads",
            start_at="2026-12-01T00:00:00Z",
            end_at="2026-12-10T00:00:00Z",
            actor="creator",
        )
        svc.start_experiment(experiment_id="exp_r3_mp", actor="creator")

        # Seed a valid wechat_mp publication and a valid douyin publication
        contents.upsert_publication(
            pub_id="pub_r3_mp_1",
            platform="wechat_mp",
            platform_item_id="pub_r3_mp_1",
            title="MP Article",
            asset_type="article",
            length_bucket="unknown",
            published_at="2026-12-03 10:00",
            ingestion_batch_id="b_r3",
        )
        contents.upsert_publication(
            pub_id="pub_r3_dy_1",
            platform="douyin",
            platform_item_id="pub_r3_dy_1",
            title="DY Video",
            asset_type="short_video",
            length_bucket="short",
            published_at="2026-12-03 10:00",
            ingestion_batch_id="b_r3",
        )

        # 1a) P1 Cross-platform sample via Repo.assign_sample() MUST be rejected with zero writes
        with self.assertRaises(ValueError):
            repo.assign_sample(
                experiment_id="exp_r3_dy",
                platform="wechat_mp",
                arm="control",
                pub_id="pub_r3_mp_1",
                assignment_status="published",
            )
        with self.db.read_conn() as conn:
            cnt = conn.execute(
                "SELECT COUNT(*) FROM experiment_assignments WHERE experiment_id = 'exp_r3_dy'"
            ).fetchone()[0]
        self.assertEqual(cnt, 0)

        # 1b) P1 Cross-platform sample via direct SQL INSERT MUST be blocked by DB trigger
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.write_tx() as conn:
                conn.execute(
                    """
                    INSERT INTO experiment_assignments (
                        experiment_id, platform, arm, pub_id, assignment_status, assigned_at
                    ) VALUES (
                        'exp_r3_dy', 'wechat_mp', 'control', 'pub_r3_mp_1', 'published', '2026-12-04T00:00:00Z'
                    )
                    """
                )
        # Also block direct SQL INSERT where assignment.platform matches experiment.platform
        # but pub_id belongs to another platform
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.write_tx() as conn:
                conn.execute(
                    """
                    INSERT INTO experiment_assignments (
                        experiment_id, platform, arm, pub_id, assignment_status, assigned_at
                    ) VALUES (
                        'exp_r3_dy', 'douyin', 'control', 'pub_r3_mp_1', 'published', '2026-12-04T00:00:00Z'
                    )
                    """
                )

        # Valid same-platform sample succeeds, and direct SQL UPDATE to cross-platform MUST be blocked
        good_asgn = repo.assign_sample(
            experiment_id="exp_r3_dy",
            platform="douyin",
            arm="control",
            pub_id="pub_r3_dy_1",
            assignment_status="published",
        )
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.write_tx() as conn:
                conn.execute(
                    """
                    UPDATE experiment_assignments
                    SET platform = 'wechat_mp', pub_id = 'pub_r3_mp_1'
                    WHERE assignment_id = ?
                    """,
                    (good_asgn["assignment_id"],),
                )

        # 2) P1 Cross-experiment evaluation_id on create_conclusion() MUST be blocked at Service, Repo & DB
        # Seed real t_72h snapshots for exp_r3_dy (control includes pub_r3_dy_1 + 4 more -> median 500; treatment 5 -> median 800)
        from workbench.services.growth.repo import MetricsRepo as _MetricsRepoR3
        s_r3_dy_1 = _MetricsRepoR3(self.db).insert_publication_snapshot(
            pub_id="pub_r3_dy_1",
            obs_window="t_72h",
            source_record_key="k_t72h_pub_r3_dy_1",
            ingestion_batch_id="b_r3",
            views=500,
        )
        repo.bind_observation_snapshot(
            assignment_id=good_asgn["assignment_id"],
            obs_snapshot_id=s_r3_dy_1["snapshot_id"],
            expected_obs_window="t_72h",
        )
        self._seed_window_samples(
            experiment_id="exp_r3_dy",
            platform="douyin",
            obs_window="t_72h",
            metric_col="views",
            control_vals=[480, 490, 510, 520],
            treatment_vals=[780, 790, 800, 810, 820],
            batch_id="b_r3",
            pub_prefix="pub_r3_dy_eval",
            assign_samples=True,
        )
        self._seed_window_samples(
            experiment_id="exp_r3_mp",
            platform="wechat_mp",
            obs_window="t_72h",
            metric_col="reads",
            control_vals=[280, 290, 300, 310, 320],
            treatment_vals=[430, 440, 450, 460, 470],
            batch_id="b_r3",
            pub_prefix="pub_r3_mp_eval",
            assign_samples=True,
        )
        svc.record_evaluation(
            evaluation_id="eval_r3_dy_final",
            experiment_id="exp_r3_dy",
            obs_window="t_72h",
            control_valid_n=5,
            treatment_valid_n=5,
            primary_metric_name="views",
            control_metric_value=500.0,
            treatment_metric_value=800.0,
            relative_lift=0.60,
            statistical_summary={"verdict": "win", "p_value": 0.01},
            actor="analyst",
            is_interim=False,
        )
        svc.record_evaluation(
            evaluation_id="eval_r3_mp_final",
            experiment_id="exp_r3_mp",
            obs_window="t_72h",
            control_valid_n=5,
            treatment_valid_n=5,
            primary_metric_name="reads",
            control_metric_value=300.0,
            treatment_metric_value=450.0,
            relative_lift=0.50,
            statistical_summary={"verdict": "win", "p_value": 0.02},
            actor="analyst",
            is_interim=False,
        )

        # Service attempt: conclusion for exp_r3_dy referencing exp_r3_mp's evaluation
        ev_count_before = len(svc.list_events("exp_r3_dy"))
        with self.assertRaises(ValueError):
            svc.create_conclusion(
                conclusion_id="conc_cross_exp_svc",
                experiment_id="exp_r3_dy",
                evaluation_id="eval_r3_mp_final",
                verdict="treatment_wins",
                confidence_level="high",
                summary="Wrong eval",
                recommended_action="None",
                actor="analyst",
            )
        self.assertIsNone(repo.get_conclusion("conc_cross_exp_svc"))
        self.assertEqual(len(svc.list_events("exp_r3_dy")), ev_count_before)

        # Direct Repo attempt
        with self.assertRaises(ValueError):
            repo.create_conclusion(
                conclusion_id="conc_cross_exp_repo",
                experiment_id="exp_r3_dy",
                evaluation_id="eval_r3_mp_final",
                verdict="treatment_wins",
                confidence_level="high",
                summary="Wrong eval",
                recommended_action="None",
            )
        self.assertIsNone(repo.get_conclusion("conc_cross_exp_repo"))

        # Direct SQL INSERT bypassing Repo/Service MUST be blocked by composite FK
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.write_tx() as conn:
                conn.execute(
                    """
                    INSERT INTO experiment_conclusions (
                        conclusion_id, experiment_id, evaluation_id,
                        verdict, confidence_level, summary, recommended_action,
                        adoption_status, created_at, updated_at
                    ) VALUES (
                        'conc_cross_exp_sql', 'exp_r3_dy', 'eval_r3_mp_final',
                        'treatment_wins', 'high', 'S', 'A',
                        'pending_review', '2026-12-10T00:00:00Z', '2026-12-10T00:00:00Z'
                    )
                    """
                )

        # Normal same-experiment conclusion creation + review + apply still works cleanly
        good_conc = svc.create_conclusion(
            conclusion_id="conc_r3_dy_ok",
            experiment_id="exp_r3_dy",
            evaluation_id="eval_r3_dy_final",
            verdict="treatment_wins",
            confidence_level="high",
            summary="Matched eval",
            recommended_action="Adopt",
            actor="analyst",
        )
        self.assertEqual(good_conc["adoption_status"], "pending_review")
        svc.review_conclusion(conclusion_id="conc_r3_dy_ok", decision="approved", reviewed_by="reviewer_a")
        svc.apply_conclusion(conclusion_id="conc_r3_dy_ok", applied_by="applier_b")
        self.assertEqual(repo.get_conclusion("conc_r3_dy_ok")["adoption_status"], "applied")  # type: ignore[index]

        # 3) Atomic audit failure rollback for complete_experiment() and invalidate_experiment()
        orig_append = svc.repo.append_event

        def _boom(*args: Any, **kwargs: Any) -> Dict[str, Any]:
            raise RuntimeError("Simulated audit write crash")

        try:
            svc.repo.append_event = _boom  # type: ignore[method-assign]
            # complete_experiment rollback
            with self.assertRaises(RuntimeError):
                svc.complete_experiment(experiment_id="exp_r3_dy", actor="creator")
            exp_after_comp = svc.get_experiment("exp_r3_dy")
            self.assertEqual(exp_after_comp["status"], "running")  # type: ignore[index]
            self.assertIsNone(exp_after_comp["actual_ended_at"])  # type: ignore[index]

            # invalidate_experiment rollback (verify status, stop_reason, actual_ended_at, and zero partial events)
            inv_ev_before = len(svc.list_events("exp_r3_mp"))
            with self.assertRaises(RuntimeError):
                svc.invalidate_experiment(
                    experiment_id="exp_r3_mp",
                    stop_reason="Data anomaly",
                    actor="creator",
                )
            exp_after_inv = svc.get_experiment("exp_r3_mp")
            self.assertEqual(exp_after_inv["status"], "running")  # type: ignore[index]
            self.assertIsNone(exp_after_inv["stop_reason"])  # type: ignore[index]
            self.assertIsNone(exp_after_inv["actual_ended_at"])  # type: ignore[index]
            self.assertEqual(len(svc.list_events("exp_r3_mp")), inv_ev_before)
        finally:
            svc.repo.append_event = orig_append  # type: ignore[method-assign]

    # ------------------------------------------------------------------
    # 20. Round-4 P1 Regressions: obs_window Consistency, Multi-Window Support,
    #     Mixed-Window Rejection & Immutable experiments.platform / content_publications.platform
    # ------------------------------------------------------------------
    def test_11_obs_window_enforcement_multi_window_and_immutable_platform(self) -> None:
        from workbench.services.growth.repo import MetricsRepo
        from workbench.services.growth.services import evaluate_experiment

        MigrationRunner(self.db).apply_all()
        svc = ExperimentLifecycleService(self.db)
        repo = ExperimentRepo(self.db)
        batches = IngestionBatchRepo(self.db)
        contents = ContentRepo(self.db)
        metrics = MetricsRepo(self.db)
        batches.start_batch(batch_id="b_r4", source_name="test")

        # Create & start Douyin experiment (min_sample_per_arm=3)
        svc.create_experiment(
            experiment_id="exp_r4_win",
            name="Douyin Window Integrity",
            hypothesis="H",
            platform="douyin",
            variable_name="hook_r4",
            control_desc="A",
            treatment_desc="B",
            primary_metric="views",
            start_at="2026-12-01T00:00:00Z",
            end_at="2026-12-10T00:00:00Z",
            actor="creator",
            min_sample_per_arm=3,
        )
        svc.start_experiment(experiment_id="exp_r4_win", actor="creator")

        # Seed 3 publications per arm with ONLY t_6h snapshots initially
        asgn_ids: dict[str, int] = {}
        snap_6h_ids: dict[str, int] = {}
        for arm, vals_6h in (("control", [100, 110, 120]), ("treatment", [250, 260, 270])):
            for i, v in enumerate(vals_6h, start=1):
                pid = f"pub_r4_{arm}_{i}"
                contents.upsert_publication(
                    pub_id=pid,
                    platform="douyin",
                    platform_item_id=pid,
                    title=pid,
                    asset_type="short_video",
                    length_bucket="short",
                    published_at="2026-12-03 10:00",
                    ingestion_batch_id="b_r4",
                )
                s6 = metrics.insert_publication_snapshot(
                    pub_id=pid,
                    obs_window="t_6h",
                    source_record_key=f"k6_{pid}",
                    ingestion_batch_id="b_r4",
                    views=v,
                )
                asgn = repo.assign_sample(
                    experiment_id="exp_r4_win",
                    platform="douyin",
                    arm=arm,
                    pub_id=pid,
                    assignment_status="published",
                )
                asgn_ids[pid] = asgn["assignment_id"]
                snap_6h_ids[pid] = s6["snapshot_id"]

                # bind_observation_snapshot with expected_obs_window='t_72h' MUST reject t_6h snapshot
                with self.assertRaises(ValueError):
                    repo.bind_observation_snapshot(
                        assignment_id=asgn["assignment_id"],
                        obs_snapshot_id=s6["snapshot_id"],
                        expected_obs_window="t_72h",
                    )
                # Binding as t_6h succeeds
                repo.bind_observation_snapshot(
                    assignment_id=asgn["assignment_id"],
                    obs_snapshot_id=s6["snapshot_id"],
                    expected_obs_window="t_6h",
                )

        # 1) t_6h snapshots CANNOT be used for t_72h evaluation or recorded as t_72h evaluation
        res_72_empty = evaluate_experiment(self.db, experiment_id="exp_r4_win", obs_window="t_72h")
        self.assertEqual(res_72_empty.verdict, "insufficient_sample")
        self.assertEqual(res_72_empty.obs_window, "t_72h")
        self.assertEqual(res_72_empty.sample_counts["control"]["metric_valid_count"], 0)
        self.assertEqual(res_72_empty.sample_counts["treatment"]["metric_valid_count"], 0)

        ev_before_bad = len(svc.list_events("exp_r4_win"))
        with self.assertRaises(ValueError):
            svc.record_evaluation(
                evaluation_id="eval_r4_fake_72h",
                experiment_id="exp_r4_win",
                obs_window="t_72h",
                control_valid_n=3,
                treatment_valid_n=3,
                primary_metric_name="views",
                control_metric_value=110.0,
                treatment_metric_value=260.0,
                relative_lift=1.36,
                statistical_summary={},
                actor="analyst",
                is_interim=False,
            )
        with self.assertRaises(ValueError):
            svc.evaluate_and_record(
                evaluation_id="eval_r4_fake_72h_auto",
                experiment_id="exp_r4_win",
                obs_window="t_72h",
                actor="analyst",
                is_interim=False,
            )
        # Zero evaluation rows & zero audit events created on mismatch
        self.assertEqual(svc.list_evaluations("exp_r4_win"), [])
        self.assertEqual(len(svc.list_events("exp_r4_win")), ev_before_bad)

        # 2) Mixed-window check: add t_72h snapshots to ONLY 2 of 3 per arm, bind them ->
        #    a) obs_window=None rejects mixed bound windows (t_6h + t_72h)
        #    b) obs_window='t_72h' counts only 2 per arm (< 3) -> insufficient_sample
        #    c) record_evaluation claiming 3 per arm for t_72h is rejected with zero writes
        for arm, vals_72 in (("control", [500, 520]), ("treatment", [900, 920])):
            for i, v in enumerate(vals_72, start=1):
                pid = f"pub_r4_{arm}_{i}"
                s72 = metrics.insert_publication_snapshot(
                    pub_id=pid,
                    obs_window="t_72h",
                    source_record_key=f"k72_{pid}",
                    ingestion_batch_id="b_r4",
                    views=v,
                )
                repo.bind_observation_snapshot(
                    assignment_id=asgn_ids[pid],
                    obs_snapshot_id=s72["snapshot_id"],
                    expected_obs_window="t_72h",
                )

        with self.assertRaises(ValueError):
            evaluate_experiment(self.db, experiment_id="exp_r4_win")  # mixed t_6h & t_72h bound

        res_72_partial = evaluate_experiment(self.db, experiment_id="exp_r4_win", obs_window="t_72h")
        self.assertEqual(res_72_partial.verdict, "insufficient_sample")
        self.assertEqual(res_72_partial.sample_counts["control"]["metric_valid_count"], 2)
        self.assertEqual(res_72_partial.sample_counts["treatment"]["metric_valid_count"], 2)

        with self.assertRaises(ValueError):
            svc.record_evaluation(
                evaluation_id="eval_r4_mixed_72h",
                experiment_id="exp_r4_win",
                obs_window="t_72h",
                control_valid_n=3,
                treatment_valid_n=3,
                primary_metric_name="views",
                control_metric_value=510.0,
                treatment_metric_value=910.0,
                relative_lift=0.78,
                statistical_summary={},
                actor="analyst",
                is_interim=False,
            )
        self.assertEqual(svc.list_evaluations("exp_r4_win"), [])
        self.assertEqual(len(svc.list_events("exp_r4_win")), ev_before_bad)

        # 3) Multi-window support: complete 3rd t_72h snapshot AND add t_7d snapshots for all 3 per arm
        #    without overwriting historical t_6h or t_72h snapshots!
        for arm, v72_3 in (("control", 540), ("treatment", 940)):
            pid = f"pub_r4_{arm}_3"
            s72_3 = metrics.insert_publication_snapshot(
                pub_id=pid,
                obs_window="t_72h",
                source_record_key=f"k72_{pid}",
                ingestion_batch_id="b_r4",
                views=v72_3,
            )
            repo.bind_observation_snapshot(
                assignment_id=asgn_ids[pid],
                obs_snapshot_id=s72_3["snapshot_id"],
                expected_obs_window="t_72h",
            )

        snap_7d_ids: dict[str, int] = {}
        for arm, vals_7d in (("control", [1000, 1100, 1200]), ("treatment", [2000, 2200, 2400])):
            for i, v in enumerate(vals_7d, start=1):
                pid = f"pub_r4_{arm}_{i}"
                s7d = metrics.insert_publication_snapshot(
                    pub_id=pid,
                    obs_window="t_7d",
                    source_record_key=f"k7d_{pid}",
                    ingestion_batch_id="b_r4",
                    views=v,
                )
                snap_7d_ids[pid] = s7d["snapshot_id"]

        # t_72h evaluation uses ONLY bound t_72h snapshots (medians 520 vs 920)
        ev_72 = svc.evaluate_and_record(
            evaluation_id="eval_r4_72h_interim",
            experiment_id="exp_r4_win",
            obs_window="t_72h",
            actor="analyst",
            is_interim=True,
        )
        self.assertEqual(ev_72["obs_window"], "t_72h")
        self.assertEqual(ev_72["control_metric_value"], 520.0)
        self.assertEqual(ev_72["treatment_metric_value"], 920.0)

        # Explicitly bind t_7d snapshots before t_7d evaluation (no implicit cross-window substitution)
        for pid, s7d_id in snap_7d_ids.items():
            repo.bind_observation_snapshot(
                assignment_id=asgn_ids[pid],
                obs_snapshot_id=s7d_id,
                expected_obs_window="t_7d",
            )

        # t_7d evaluation uses ONLY bound t_7d snapshots (medians 1100 vs 2200)
        ev_7d = svc.evaluate_and_record(
            evaluation_id="eval_r4_7d_final",
            experiment_id="exp_r4_win",
            obs_window="t_7d",
            actor="analyst",
            is_interim=False,
        )
        self.assertEqual(ev_7d["obs_window"], "t_7d")
        self.assertEqual(ev_7d["control_metric_value"], 1100.0)
        self.assertEqual(ev_7d["treatment_metric_value"], 2200.0)

        # 4) P1: Direct SQL UPDATE experiments.platform & content_publications.platform MUST be blocked
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.write_tx() as conn:
                conn.execute(
                    "UPDATE experiments SET platform = 'wechat_channels' WHERE experiment_id = 'exp_r4_win'"
                )
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.write_tx() as conn:
                conn.execute(
                    "UPDATE content_publications SET platform = 'wechat_channels' WHERE pub_id = 'pub_r4_control_1'"
                )
        # Verify zero cross-platform drift after rejected attempts
        with self.db.read_conn() as conn:
            mismatches = conn.execute(
                """
                SELECT COUNT(*)
                FROM experiment_assignments ea
                JOIN experiments e ON ea.experiment_id = e.experiment_id
                JOIN content_publications p ON ea.pub_id = p.pub_id
                WHERE ea.experiment_id = 'exp_r4_win'
                  AND (ea.platform != e.platform OR ea.platform != p.platform)
                """
            ).fetchone()[0]
        self.assertEqual(mismatches, 0)

    # ------------------------------------------------------------------
    # 21. Round-5 P1/P2 Regressions: Forged Evaluation Rejection, Latest-Snapshot NULL
    #     Non-Fallback Semantics & Single-Transaction Evaluation/Write Consistency
    # ------------------------------------------------------------------
    def test_12_round5_evaluation_integrity_null_latest_and_tx_consistency(self) -> None:
        import threading
        from workbench.services.growth.repo import MetricsRepo
        from workbench.services.growth.services import evaluate_experiment

        MigrationRunner(self.db).apply_all()
        svc = ExperimentLifecycleService(self.db)
        repo = ExperimentRepo(self.db)
        batches = IngestionBatchRepo(self.db)
        contents = ContentRepo(self.db)
        metrics = MetricsRepo(self.db)
        batches.start_batch(batch_id="b_r5", source_name="test")

        # ================================================================
        # P1-A: Block forged counts, medians, relative_lift, and verdict in record_evaluation()
        # ================================================================
        svc.create_experiment(
            experiment_id="exp_r5_integrity",
            name="Douyin Eval Integrity",
            hypothesis="H",
            platform="douyin",
            variable_name="hook_r5",
            control_desc="A",
            treatment_desc="B",
            primary_metric="views",
            start_at="2026-12-01T00:00:00Z",
            end_at="2026-12-10T00:00:00Z",
            actor="creator",
            min_sample_per_arm=3,
        )
        svc.start_experiment(experiment_id="exp_r5_integrity", actor="creator")
        # Actual t_72h: control=[500, 520, 540] (med=520.0), treatment=[900, 920, 940] (med=920.0)
        # relative_lift = round((920-520)/520, 4) = 0.7692, verdict='win'
        self._seed_window_samples(
            experiment_id="exp_r5_integrity",
            platform="douyin",
            obs_window="t_72h",
            metric_col="views",
            control_vals=[500, 520, 540],
            treatment_vals=[900, 920, 940],
            batch_id="b_r5",
            pub_prefix="pub_r5_int",
            assign_samples=True,
        )

        ev_before = len(svc.list_events("exp_r5_integrity"))
        forged_cases = [
            # Under-reported sample counts (1 vs actual 3)
            ("forged_under_n", 1, 1, 520.0, 920.0, 0.7692, {"verdict": "win"}),
            # Over-reported sample counts (4 vs actual 3)
            ("forged_over_n", 4, 3, 520.0, 920.0, 0.7692, {"verdict": "win"}),
            # Forged control median (100.0 vs actual 520.0)
            ("forged_ctrl_med", 3, 3, 100.0, 920.0, 0.7692, {"verdict": "win"}),
            # Forged treatment median (950.0 vs actual 920.0)
            ("forged_treat_med", 3, 3, 520.0, 950.0, 0.7692, {"verdict": "win"}),
            # Forged relative_lift (4.0 vs actual 0.7692)
            ("forged_lift", 3, 3, 520.0, 920.0, 4.0, {"verdict": "win"}),
            # Forged verdict ('loss' vs actual 'win')
            ("forged_verdict", 3, 3, 520.0, 920.0, 0.7692, {"verdict": "loss"}),
        ]
        for eval_id, cn, tn, cm, tm, rl, summary in forged_cases:
            with self.assertRaises(ValueError, msg=f"{eval_id} must be rejected"):
                svc.record_evaluation(
                    evaluation_id=eval_id,
                    experiment_id="exp_r5_integrity",
                    obs_window="t_72h",
                    control_valid_n=cn,
                    treatment_valid_n=tn,
                    primary_metric_name="views",
                    control_metric_value=cm,
                    treatment_metric_value=tm,
                    relative_lift=rl,
                    statistical_summary=summary,
                    actor="analyst",
                    is_interim=False,
                )
        # All forged attempts must leave ZERO evaluation rows and ZERO audit events
        self.assertEqual(svc.list_evaluations("exp_r5_integrity"), [])
        self.assertEqual(len(svc.list_events("exp_r5_integrity")), ev_before)

        # Exact truthful values succeed
        ev_ok = svc.record_evaluation(
            evaluation_id="eval_r5_truthful",
            experiment_id="exp_r5_integrity",
            obs_window="t_72h",
            control_valid_n=3,
            treatment_valid_n=3,
            primary_metric_name="views",
            control_metric_value=520.0,
            treatment_metric_value=920.0,
            relative_lift=0.7692,
            statistical_summary={"verdict": "win"},
            actor="analyst",
            is_interim=False,
        )
        self.assertEqual(ev_ok["control_valid_n"], 3)
        self.assertEqual(ev_ok["control_metric_value"], 520.0)
        self.assertEqual(ev_ok["treatment_metric_value"], 920.0)
        self.assertEqual(ev_ok["relative_lift"], 0.7692)
        self.assertEqual(len(svc.list_events("exp_r5_integrity")), ev_before + 1)

        # ================================================================
        # P1-B: Latest-snapshot NULL must NOT fall back to older non-NULL snapshot
        # ================================================================
        svc.create_experiment(
            experiment_id="exp_r5_latest_null",
            name="Latest Snapshot NULL Semantics",
            hypothesis="H",
            platform="douyin",
            variable_name="hook_r5_null",
            control_desc="A",
            treatment_desc="B",
            primary_metric="views",
            start_at="2026-12-01T00:00:00Z",
            end_at="2026-12-10T00:00:00Z",
            actor="creator",
            min_sample_per_arm=2,
        )
        svc.start_experiment(
            experiment_id="exp_r5_latest_null",
            actor="creator",
            actual_started_at="2026-12-01T00:00:00Z",
        )

        # Control arm:
        #   pub_c1: old t_72h=1000 (10:00), new t_72h=NULL (12:00) -> MUST be EXCLUDED (no fallback to 1000!)
        #   pub_c2: old t_72h=NULL (10:00), new t_72h=800  (12:00) -> MUST use 800
        #   pub_c3: old t_72h=600  (10:00), new t_72h=750  (12:00) -> MUST use latest 750
        # Treatment arm:
        #   pub_t1: t_72h=1500 (10:00)
        #   pub_t2: t_72h=1700 (10:00)
        # Also add independent t_7d snapshots for pub_c1 (2000), pub_c2 (2200), pub_t1 (4000), pub_t2 (4400)
        pub_specs = [
            ("control", "pub_r5_c1", [("t_72h", 1000, "2026-12-05T10:00:00Z"), ("t_72h", None, "2026-12-05T12:00:00Z"), ("t_7d", 2000, "2026-12-10T10:00:00Z")]),
            ("control", "pub_r5_c2", [("t_72h", None, "2026-12-05T10:00:00Z"), ("t_72h", 800, "2026-12-05T12:00:00Z"), ("t_7d", 2200, "2026-12-10T10:00:00Z")]),
            ("control", "pub_r5_c3", [("t_72h", 600, "2026-12-05T10:00:00Z"), ("t_72h", 750, "2026-12-05T12:00:00Z")]),
            ("treatment", "pub_r5_t1", [("t_72h", 1500, "2026-12-05T10:00:00Z"), ("t_7d", 4000, "2026-12-10T10:00:00Z")]),
            ("treatment", "pub_r5_t2", [("t_72h", 1700, "2026-12-05T10:00:00Z"), ("t_7d", 4400, "2026-12-10T10:00:00Z")]),
        ]
        r5_asgn_ids: dict[str, int] = {}
        r5_latest_snap: dict[tuple[str, str], int] = {}
        for arm, pid, snaps in pub_specs:
            contents.upsert_publication(
                pub_id=pid,
                platform="douyin",
                platform_item_id=pid,
                title=pid,
                asset_type="short_video",
                length_bucket="short",
                published_at="2026-12-03 10:00",
                ingestion_batch_id="b_r5",
            )
            asgn = repo.assign_sample(
                experiment_id="exp_r5_latest_null",
                platform="douyin",
                arm=arm,
                pub_id=pid,
                assignment_status="published",
            )
            r5_asgn_ids[pid] = int(asgn["assignment_id"])
            for s_idx, (win, views_val, cap_at) in enumerate(snaps, start=1):
                s_row = metrics.insert_publication_snapshot(
                    pub_id=pid,
                    obs_window=win,
                    source_record_key=f"k_{pid}_{win}_{s_idx}",
                    ingestion_batch_id="b_r5",
                    views=views_val,
                    captured_at=cap_at,
                )
                r5_latest_snap[(pid, win)] = int(s_row["snapshot_id"])

        def _bind_r5_window(win: str) -> None:
            for pid, aid in r5_asgn_ids.items():
                if (pid, win) in r5_latest_snap:
                    repo.bind_observation_snapshot(
                        assignment_id=aid,
                        obs_snapshot_id=r5_latest_snap[(pid, win)],
                        expected_obs_window=win,
                    )

        _bind_r5_window("t_72h")
        res_72 = evaluate_experiment(self.db, experiment_id="exp_r5_latest_null", obs_window="t_72h")
        # Control must have ONLY pub_c2 (800) and pub_c3 (750) -> count=2, median=775.0 (NOT 800.0 from fallback to 1000!)
        self.assertEqual(res_72.sample_counts["control"]["metric_valid_count"], 2)
        self.assertEqual(res_72.sample_counts["treatment"]["metric_valid_count"], 2)
        self.assertEqual(res_72.control_median, 775.0)
        self.assertEqual(res_72.treatment_median, 1600.0)
        self.assertEqual(res_72.verdict, "win")

        # t_7d remains completely independent once explicitly bound: pub_c1 (2000) & pub_c2 (2200) -> median 2100.0 vs 4200.0
        _bind_r5_window("t_7d")
        res_7d = evaluate_experiment(self.db, experiment_id="exp_r5_latest_null", obs_window="t_7d")
        self.assertEqual(res_7d.sample_counts["control"]["metric_valid_count"], 2)
        self.assertEqual(res_7d.control_median, 2100.0)
        self.assertEqual(res_7d.treatment_median, 4200.0)

        # Rebind t_72h before concurrent-writer single-transaction consistency test
        _bind_r5_window("t_72h")

        # ================================================================
        # P2: Single-transaction consistency in evaluate_and_record()
        #     Concurrent writer attempting to inject a newer snapshot mid-call
        #     is serialized by BEGIN IMMEDIATE, so persisted row matches the
        #     exact transaction snapshot used for computation.
        # ================================================================
        entered_eval_persist = threading.Event()
        allow_persist_finish = threading.Event()
        concurrent_writer_done = threading.Event()
        writer_errors: list[BaseException] = []
        concurrent_snap_id: list[int] = []

        orig_repo_record = svc.repo.record_evaluation

        def _paused_record_eval(*args: Any, **kwargs: Any) -> Dict[str, Any]:
            entered_eval_persist.set()
            allow_persist_finish.wait(timeout=2.0)
            return orig_repo_record(*args, **kwargs)

        def _concurrent_writer() -> None:
            try:
                entered_eval_persist.wait(timeout=2.0)
                # Attempt to insert a drastically different t_72h snapshot for pub_r5_t2
                new_s = metrics.insert_publication_snapshot(
                    pub_id="pub_r5_t2",
                    obs_window="t_72h",
                    source_record_key="k_pub_r5_t2_t72h_concurrent",
                    ingestion_batch_id="b_r5",
                    views=99999,
                    captured_at="2026-12-05T15:00:00Z",
                )
                concurrent_snap_id.append(int(new_s["snapshot_id"]))
            except BaseException as exc:  # pragma: no cover
                writer_errors.append(exc)
            finally:
                concurrent_writer_done.set()

        writer_thread = threading.Thread(target=_concurrent_writer, daemon=True)
        writer_thread.start()
        try:
            svc.repo.record_evaluation = _paused_record_eval  # type: ignore[method-assign]
            # Schedule release shortly after writer blocks on SQLite write lock
            timer = threading.Timer(0.15, allow_persist_finish.set)
            timer.start()
            ev_atomic = svc.evaluate_and_record(
                evaluation_id="eval_r5_atomic_tx",
                experiment_id="exp_r5_latest_null",
                obs_window="t_72h",
                actor="analyst",
                is_interim=True,
            )
            timer.join()
        finally:
            svc.repo.record_evaluation = orig_repo_record  # type: ignore[method-assign]

        writer_thread.join(timeout=3.0)
        self.assertEqual(writer_errors, [])
        self.assertTrue(concurrent_writer_done.is_set())
        # Persisted evaluation MUST reflect the pre-concurrent-write snapshot (1600.0, NOT (1500+99999)/2)
        self.assertEqual(ev_atomic["control_metric_value"], 775.0)
        self.assertEqual(ev_atomic["treatment_metric_value"], 1600.0)
        # Before rebinding to the new 99999 snapshot, stale bound pub_r5_t2 is excluded (treatment_valid=1)
        res_stale = evaluate_experiment(self.db, experiment_id="exp_r5_latest_null", obs_window="t_72h")
        self.assertEqual(res_stale.sample_counts["treatment"]["metric_valid_count"], 1)
        # After explicit rebinding to the newly committed 99999 snapshot, evaluation sees 50749.5
        repo.bind_observation_snapshot(
            assignment_id=r5_asgn_ids["pub_r5_t2"],
            obs_snapshot_id=concurrent_snap_id[0],
            expected_obs_window="t_72h",
        )
        res_after = evaluate_experiment(self.db, experiment_id="exp_r5_latest_null", obs_window="t_72h")
        self.assertEqual(res_after.treatment_median, 50749.5)
        # Rebind t_7d before the t_7d atomic rollback check below
        _bind_r5_window("t_7d")

        # Audit failure inside evaluate_and_record rolls back evaluation + event atomically
        orig_append = svc.repo.append_event
        ev_cnt_before_rb = len(svc.list_evaluations("exp_r5_latest_null"))
        try:
            svc.repo.append_event = lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("boom"))  # type: ignore[method-assign]
            with self.assertRaises(RuntimeError):
                svc.evaluate_and_record(
                    evaluation_id="eval_r5_atomic_rb",
                    experiment_id="exp_r5_latest_null",
                    obs_window="t_7d",
                    actor="analyst",
                    is_interim=False,
                )
            self.assertEqual(len(svc.list_evaluations("exp_r5_latest_null")), ev_cnt_before_rb)
        finally:
            svc.repo.append_event = orig_append  # type: ignore[method-assign]

    # ------------------------------------------------------------------
    # 22. Round-6 P1/P2 Regressions: statistical_summary Trust Closure &
    #     win_ratio Boundary Validation / Formal Decision Threshold Policy
    # ------------------------------------------------------------------
    def test_13_round6_statistical_summary_trust_and_win_ratio_bounds(self) -> None:
        from workbench.services.growth.services.experiment_engine import (  # noqa: PLC0415
            FORMAL_WIN_RATIO,
            evaluate_experiment,
        )

        MigrationRunner(self.db).apply_all()
        svc = ExperimentLifecycleService(self.db)

        svc.create_experiment(
            experiment_id="exp_r6_trust",
            name="Douyin Summary Trust & Win Ratio",
            hypothesis="H",
            platform="douyin",
            variable_name="hook_r6",
            control_desc="A",
            treatment_desc="B",
            primary_metric="views",
            start_at="2026-12-01T00:00:00Z",
            end_at="2026-12-10T00:00:00Z",
            actor="creator",
            min_sample_per_arm=3,
        )
        svc.start_experiment(experiment_id="exp_r6_trust", actor="creator")
        # Actual t_72h: control=[500, 520, 540] (med=520.0), treatment=[900, 920, 940] (med=920.0)
        # lift_ratio = round(920/520, 4) = 1.7692, relative_lift = 0.7692, verdict = 'win'
        self._seed_window_samples(
            experiment_id="exp_r6_trust",
            platform="douyin",
            obs_window="t_72h",
            metric_col="views",
            control_vals=[500, 520, 540],
            treatment_vals=[900, 920, 940],
            batch_id="b_r6",
            pub_prefix="pub_r6",
            assign_samples=True,
        )
        actual = evaluate_experiment(self.db, experiment_id="exp_r6_trust", obs_window="t_72h")
        self.assertEqual(actual.verdict, "win")
        self.assertEqual(actual.lift_ratio, 1.7692)
        self.assertEqual(actual.relative_lift, 0.7692)

        ev_before = len(svc.list_events("exp_r6_trust"))

        # 1-9) Forged/incomplete statistical_summary payloads MUST ALL be rejected with ZERO writes/events
        forged_summaries: list[tuple[str, Any]] = [
            # 1. Forged lift_ratio
            ("forged_lift_ratio", {"verdict": "win", "lift_ratio": 9.99}),
            # 2. Forged relative_lift
            ("forged_relative_lift", {"verdict": "win", "relative_lift": 5.0}),
            # 3. Forged sample_counts
            (
                "forged_sample_counts",
                {
                    "verdict": "win",
                    "sample_counts": {
                        "control": {"metric_valid_count": 99},
                        "treatment": {"metric_valid_count": 99},
                    },
                },
            ),
            # 4. Forged obs_window
            ("forged_obs_window", {"verdict": "win", "obs_window": "t_7d"}),
            # 5. Forged note
            ("forged_note", {"verdict": "win", "note": "manually forged note"}),
            # 6. Missing verdict
            ("missing_verdict", {"p_value": 0.01}),
            # 7. verdict=None
            ("none_verdict", {"verdict": None}),
            # 8. Forged verdict
            ("forged_verdict", {"verdict": "loss"}),
            # 9. Correct verdict paired with forged system fields (lift_ratio + obs_window + win_ratio)
            (
                "correct_verdict_forged_fields",
                {
                    "verdict": "win",
                    "lift_ratio": 2.5,
                    "obs_window": "t_24h",
                    "win_ratio": 1.05,
                },
            ),
            # 9b. Tiny sub-1e-9 win_ratio drift inside statistical_summary must also be rejected
            ("forged_summary_win_ratio_tiny_plus", {"verdict": "win", "win_ratio": 1.3000000005}),
            ("forged_summary_win_ratio_tiny_minus", {"verdict": "win", "win_ratio": 1.2999999995}),
        ]
        for eval_id, bad_summary in forged_summaries:
            with self.assertRaises(ValueError, msg=f"{eval_id} must be rejected"):
                svc.record_evaluation(
                    evaluation_id=eval_id,
                    experiment_id="exp_r6_trust",
                    obs_window="t_72h",
                    control_valid_n=3,
                    treatment_valid_n=3,
                    primary_metric_name="views",
                    control_metric_value=520.0,
                    treatment_metric_value=920.0,
                    relative_lift=0.7692,
                    statistical_summary=bad_summary,
                    actor="analyst",
                    is_interim=False,
                )
        self.assertEqual(svc.list_evaluations("exp_r6_trust"), [])
        self.assertEqual(len(svc.list_events("exp_r6_trust")), ev_before)

        # 10a) Invalid win_ratio values rejected across evaluate_experiment / record_evaluation / evaluate_and_record
        invalid_win_ratios: list[Any] = [
            0,
            0.0,
            -1.3,
            0.5,
            1,
            1.0,
            float("nan"),
            float("inf"),
            float("-inf"),
            10**400,
            -(10**400),
            True,
            False,
        ]
        for idx, bad_wr in enumerate(invalid_win_ratios):
            with self.assertRaises(ValueError, msg=f"evaluate_experiment must reject win_ratio={bad_wr!r}"):
                evaluate_experiment(
                    self.db,
                    experiment_id="exp_r6_trust",
                    obs_window="t_72h",
                    win_ratio=bad_wr,
                )
            with self.assertRaises(ValueError, msg=f"record_evaluation must reject win_ratio={bad_wr!r}"):
                svc.record_evaluation(
                    evaluation_id=f"eval_bad_wr_{idx}",
                    experiment_id="exp_r6_trust",
                    obs_window="t_72h",
                    control_valid_n=3,
                    treatment_valid_n=3,
                    primary_metric_name="views",
                    control_metric_value=520.0,
                    treatment_metric_value=920.0,
                    relative_lift=0.7692,
                    statistical_summary={"verdict": "win"},
                    actor="analyst",
                    is_interim=True,
                    win_ratio=bad_wr,
                )
            with self.assertRaises(ValueError, msg=f"evaluate_and_record must reject win_ratio={bad_wr!r}"):
                svc.evaluate_and_record(
                    evaluation_id=f"eval_auto_bad_wr_{idx}",
                    experiment_id="exp_r6_trust",
                    obs_window="t_72h",
                    actor="analyst",
                    is_interim=True,
                    win_ratio=bad_wr,
                )

        # 10b) Formal (is_interim=False) evaluation rejects ANY caller win_ratio != FORMAL_WIN_RATIO (zero tolerance)
        for override_wr in (1.01, 1.2999999995, 1.3000000005, 1.5, 2.0):
            with self.assertRaises(ValueError, msg=f"formal record_evaluation must reject win_ratio={override_wr}"):
                svc.record_evaluation(
                    evaluation_id=f"eval_formal_override_{override_wr}",
                    experiment_id="exp_r6_trust",
                    obs_window="t_72h",
                    control_valid_n=3,
                    treatment_valid_n=3,
                    primary_metric_name="views",
                    control_metric_value=520.0,
                    treatment_metric_value=920.0,
                    relative_lift=0.7692,
                    statistical_summary={"verdict": "win"},
                    actor="analyst",
                    is_interim=False,
                    win_ratio=override_wr,
                )
            with self.assertRaises(ValueError, msg=f"formal evaluate_and_record must reject win_ratio={override_wr}"):
                svc.evaluate_and_record(
                    evaluation_id=f"eval_auto_formal_override_{override_wr}",
                    experiment_id="exp_r6_trust",
                    obs_window="t_72h",
                    actor="analyst",
                    is_interim=False,
                    win_ratio=override_wr,
                )

        # Still ZERO evaluation rows and ZERO audit events after all invalid attempts
        self.assertEqual(svc.list_evaluations("exp_r6_trust"), [])
        self.assertEqual(len(svc.list_events("exp_r6_trust")), ev_before)

        # Valid interim evaluation with custom valid win_ratio > 1.0 succeeds and persists canonical summary
        ev_interim = svc.evaluate_and_record(
            evaluation_id="eval_r6_interim_custom_wr",
            experiment_id="exp_r6_trust",
            obs_window="t_72h",
            actor="analyst",
            is_interim=True,
            win_ratio=2.0,  # 1.7692 < 2.0 -> inconclusive under stricter interim threshold
            caller_metadata={"sensitivity_check": "strict_2x"},
        )
        interim_summary = json.loads(ev_interim["statistical_summary_json"])
        self.assertEqual(interim_summary["verdict"], "inconclusive")
        self.assertEqual(interim_summary["win_ratio"], 2.0)
        self.assertEqual(interim_summary["lift_ratio"], 1.7692)
        self.assertEqual(interim_summary["relative_lift"], 0.7692)
        self.assertEqual(interim_summary["obs_window"], "t_72h")
        self.assertEqual(interim_summary["sample_counts"], actual.sample_counts)
        self.assertEqual(interim_summary["caller_metadata"], {"sensitivity_check": "strict_2x"})

        # Valid formal record_evaluation persists canonical engine-built summary & isolates extra caller keys
        ev_final = svc.record_evaluation(
            evaluation_id="eval_r6_final_canonical",
            experiment_id="exp_r6_trust",
            obs_window="t_72h",
            control_valid_n=3,
            treatment_valid_n=3,
            primary_metric_name="views",
            control_metric_value=520.0,
            treatment_metric_value=920.0,
            relative_lift=0.7692,
            statistical_summary={"verdict": "win", "reviewer_tag": "round6_ok"},
            actor="analyst",
            is_interim=False,
        )
        persisted_summary = json.loads(ev_final["statistical_summary_json"])
        self.assertEqual(persisted_summary["verdict"], actual.verdict)
        self.assertEqual(persisted_summary["lift_ratio"], actual.lift_ratio)
        self.assertEqual(persisted_summary["relative_lift"], actual.relative_lift)
        self.assertEqual(persisted_summary["obs_window"], "t_72h")
        self.assertEqual(persisted_summary["sample_counts"], actual.sample_counts)
        self.assertEqual(persisted_summary["note"], actual.note)
        self.assertEqual(persisted_summary["win_ratio"], FORMAL_WIN_RATIO)
        # Non-system caller metadata is isolated under caller_metadata, never at top level
        self.assertNotIn("reviewer_tag", persisted_summary)
        self.assertEqual(persisted_summary["caller_metadata"], {"reviewer_tag": "round6_ok"})
        self.assertEqual(len(svc.list_events("exp_r6_trust")), ev_before + 2)


if __name__ == "__main__":
    unittest.main()
