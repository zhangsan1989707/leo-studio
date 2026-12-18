"""S1.3.5 integration tests: Auto-bind experiment observation snapshots & ready-to-evaluate alerts.

Verifies:
1. 0002 isolated DB: `POST /api/growth/experiments/auto-bind` binds latest non-NULL `t_72h`
   metric snapshots to active `enrolled` assignments, skips NULL-only snapshots, appends
   immutable `snapshot_auto_bound` audit events, and surfaces `ready_to_evaluate` once
   both arms reach `min_sample_per_arm`.
2. Strict latest-snapshot NULL semantics: if a publication has an older valid `t_72h`
   snapshot AND a newer `t_72h` snapshot whose primary metric is NULL, auto-bind MUST
   skip it and MUST NOT fall back to the older snapshot.
3. Pre-experiment historical snapshot guard: snapshots with `captured_at` earlier than
   the experiment's effective start time (`actual_started_at` / `start_at`) MUST NOT be bound.
4. Transaction atomicity, audit immutability (`UPDATE`/`DELETE` forbidden), idempotency,
   cross-experiment isolation, and formal-evaluation removal from `ready_to_evaluate`.
5. 0001 legacy DB: `auto_bind_experiment_snapshots()` degrades gracefully (`lifecycle_ready=False`,
   `bound_count=0`, `ready_to_evaluate=[]`, zero writes), and HTTP endpoint returns `409`.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Optional

from aiohttp import web
from aiohttp.test_utils import make_mocked_request

WORKBENCH_DIR = Path(__file__).resolve().parents[3]
if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))

from routes.growth import (
    GROWTH_DB_KEY,
    GROWTH_REPO_ROOT_KEY,
    setup_growth_routes,
)
from services.growth.db import GrowthDB
from services.growth.migrations import MigrationRunner
from services.growth.repo import ExperimentRepo
from services.growth.services.closed_loop import auto_bind_experiment_snapshots
from services.growth.services.experiment_lifecycle_service import (
    ExperimentLifecycleService,
)


def _make_app(db: GrowthDB, repo_root: Path) -> web.Application:
    app = web.Application()
    app[GROWTH_DB_KEY] = db
    app[GROWTH_REPO_ROOT_KEY] = repo_root
    setup_growth_routes(app)
    return app


class _BytesPayload:
    def __init__(self, raw: bytes) -> None:
        self._raw = raw
        self._done = False

    def at_eof(self) -> bool:
        return self._done

    async def readany(self) -> bytes:
        if self._done:
            return b""
        self._done = True
        return self._raw

    async def read(self) -> bytes:
        return await self.readany()


async def _dispatch(
    app: web.Application,
    method: str,
    path: str,
    payload: Optional[dict[str, Any]] = None,
) -> tuple[int, dict[str, Any]]:
    raw = json.dumps(payload).encode("utf-8") if payload is not None else b""
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    probe_req = make_mocked_request(method, path, headers=headers, payload=_BytesPayload(raw), app=app)
    match_info = await app.router.resolve(probe_req)
    if match_info.http_exception is not None:
        raise match_info.http_exception
    req = make_mocked_request(
        method,
        path,
        headers=headers,
        payload=_BytesPayload(raw),
        match_info=match_info,
        app=app,
    )
    resp = await match_info.handler(req)
    return resp.status, json.loads(resp.text)


class TestS135ExperimentAutoBind(unittest.TestCase):
    def test_0002_auto_bind_idempotency_null_skip_and_ready_to_evaluate(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                db = GrowthDB(tmp_path / "growth_0002.sqlite3")
                MigrationRunner(db).apply_all()
                svc = ExperimentLifecycleService(db)
                repo = ExperimentRepo(db)

                exp = svc.create_experiment(
                    experiment_id="exp_s135_dy",
                    platform="douyin",
                    name="抖音自动回填实验",
                    variable_name="hook_pacing",
                    control_desc="baseline",
                    treatment_desc="fast_hook",
                    primary_metric="views",
                    hypothesis="fast_hook lifts views >= 1.3x",
                    min_sample_per_arm=2,
                    start_at="2026-12-01T00:00:00Z",
                    end_at="2026-12-31T23:59:59Z",
                    actor="test_runner",
                )
                svc.start_experiment(
                    experiment_id=exp["experiment_id"],
                    actor="test_runner",
                    actual_started_at="2026-12-01T00:00:00Z",
                )

                with db.write_tx() as conn:
                    conn.execute(
                        """
                        INSERT INTO ingestion_batches (
                            batch_id, source_name, platform, started_at, finished_at, status,
                            total_count, inserted_count, skipped_count, failed_count
                        ) VALUES (
                            'batch_s135', 'test', 'douyin', '2026-12-10T09:59:00Z',
                            '2026-12-10T10:00:00Z', 'succeeded', 5, 5, 0, 0
                        )
                        """
                    )
                    samples = [
                        ("pub_s135_c1", "control", 1000),
                        ("pub_s135_c2", "control", 1100),
                        ("pub_s135_t1", "treatment", 2000),
                        ("pub_s135_t2", "treatment", 2200),
                        ("pub_s135_t3_null", "treatment", None),
                    ]
                    for idx, (pub_id, arm, views) in enumerate(samples, start=1):
                        conn.execute(
                            """
                            INSERT INTO content_publications (
                                pub_id, content_id, platform, platform_item_id, title,
                                asset_type, length_bucket, published_at, publish_status, created_at, updated_at
                            ) VALUES (?, NULL, 'douyin', ?, ?, 'short_video', 'short', ?, 'published',
                                      '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z')
                            """,
                            (pub_id, f"item_{pub_id}", f"title_{pub_id}", f"2026-12-0{idx}T10:00:00Z"),
                        )
                        conn.execute(
                            """
                            INSERT INTO publication_metrics_snapshots (
                                pub_id, obs_window, source_record_key, captured_at, ingestion_batch_id,
                                views, reads, likes, comments, shares, favorites, new_followers, completion_rate
                            ) VALUES (?, 't_72h', ?, '2026-12-10T10:00:00Z', 'batch_s135', ?, NULL, 50, 10, 5, 8, 12, 0.4)
                            """,
                            (pub_id, f"src_{pub_id}_72h", views),
                        )

                for pub_id, arm in (
                    ("pub_s135_c1", "control"),
                    ("pub_s135_c2", "control"),
                    ("pub_s135_t1", "treatment"),
                    ("pub_s135_t2", "treatment"),
                    ("pub_s135_t3_null", "treatment"),
                ):
                    repo.assign_sample(
                        experiment_id=exp["experiment_id"],
                        platform="douyin",
                        arm=arm,
                        pub_id=pub_id,
                    )

                app = _make_app(db, tmp_path)

                # 1. First auto-bind: binds 4 valid snapshots, skips 1 NULL-metric snapshot
                st, body = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments/auto-bind",
                    {"obs_window": "t_72h", "actor": "leo"},
                )
                self.assertEqual(st, 200, body)
                self.assertTrue(body["lifecycle_ready"])
                self.assertEqual(body["bound_count"], 4)
                self.assertEqual(body["skipped_count"], 1)
                self.assertEqual(len(body["ready_to_evaluate"]), 1)
                ready = body["ready_to_evaluate"][0]
                self.assertEqual(ready["experiment_id"], "exp_s135_dy")
                self.assertEqual(ready["control_valid_n"], 2)
                self.assertEqual(ready["treatment_valid_n"], 2)

                # Audit trail check + append-only immutability
                events = svc.list_events("exp_s135_dy")
                auto_bound_events = [e for e in events if e["event_type"] == "snapshot_auto_bound"]
                self.assertEqual(len(auto_bound_events), 4)
                ev_id = auto_bound_events[0]["event_id"]
                with self.assertRaises(sqlite3.IntegrityError):
                    with db.write_tx() as conn:
                        conn.execute(
                            "UPDATE experiment_events SET actor = 'tampered' WHERE event_id = ?",
                            (ev_id,),
                        )
                with self.assertRaises(sqlite3.IntegrityError):
                    with db.write_tx() as conn:
                        conn.execute(
                            "DELETE FROM experiment_events WHERE event_id = ?",
                            (ev_id,),
                        )

                # 2. Second auto-bind: idempotent (0 newly bound, still 1 ready_to_evaluate)
                st2, body2 = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments/auto-bind",
                    {"obs_window": "t_72h", "actor": "leo"},
                )
                self.assertEqual(st2, 200, body2)
                self.assertEqual(body2["bound_count"], 0)
                self.assertEqual(len(body2["ready_to_evaluate"]), 1)

                # 3. After formal evaluation, experiment leaves ready_to_evaluate
                svc.evaluate_and_record(
                    evaluation_id="eval_s135_1",
                    experiment_id="exp_s135_dy",
                    obs_window="t_72h",
                    actor="leo",
                )
                st3, body3 = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments/auto-bind",
                    {"obs_window": "t_72h", "actor": "leo"},
                )
                self.assertEqual(st3, 200, body3)
                self.assertEqual(body3["ready_to_evaluate"], [])

        asyncio.run(_run())

    def test_0002_latest_null_no_fallback_and_pre_start_snapshot_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db = GrowthDB(tmp_path / "growth_0002_edge.sqlite3")
            MigrationRunner(db).apply_all()
            svc = ExperimentLifecycleService(db)
            repo = ExperimentRepo(db)

            # Experiment 1 starts on 2026-12-05T00:00:00Z
            exp1 = svc.create_experiment(
                experiment_id="exp_s135_edge_1",
                platform="douyin",
                name="最新NULL禁止回退与时间边界实验",
                variable_name="cover_style",
                control_desc="old_cover",
                treatment_desc="new_cover",
                primary_metric="views",
                hypothesis="new_cover lifts views >= 1.3x",
                min_sample_per_arm=1,
                start_at="2026-12-05T00:00:00Z",
                end_at="2026-12-31T23:59:59Z",
                actor="test_runner",
            )
            svc.start_experiment(
                experiment_id=exp1["experiment_id"],
                actor="test_runner",
                actual_started_at="2026-12-05T00:00:00Z",
            )

            # Experiment 2 on wechat_mp to verify cross-experiment / cross-platform isolation
            exp2 = svc.create_experiment(
                experiment_id="exp_s135_edge_2",
                platform="wechat_mp",
                name="公众号对照隔离实验",
                variable_name="mp_headline",
                control_desc="plain",
                treatment_desc="question",
                primary_metric="reads",
                hypothesis="question lifts reads >= 1.3x",
                min_sample_per_arm=1,
                start_at="2026-12-05T00:00:00Z",
                end_at="2026-12-31T23:59:59Z",
                actor="test_runner",
            )
            svc.start_experiment(
                experiment_id=exp2["experiment_id"],
                actor="test_runner",
                actual_started_at="2026-12-05T00:00:00Z",
            )

            with db.write_tx() as conn:
                conn.execute(
                    """
                    INSERT INTO ingestion_batches (
                        batch_id, source_name, platform, started_at, finished_at, status,
                        total_count, inserted_count, skipped_count, failed_count
                    ) VALUES (
                        'batch_s135_edge', 'test', 'douyin', '2026-12-10T09:59:00Z',
                        '2026-12-10T10:00:00Z', 'succeeded', 4, 4, 0, 0
                    )
                    """
                )
                for pub_id, plat, atype in (
                    ("pub_latest_null", "douyin", "short_video"),
                    ("pub_pre_start", "douyin", "short_video"),
                    ("pub_valid_ctrl", "douyin", "short_video"),
                    ("pub_mp_only", "wechat_mp", "article"),
                ):
                    conn.execute(
                        """
                        INSERT INTO content_publications (
                            pub_id, content_id, platform, platform_item_id, title,
                            asset_type, length_bucket, published_at, publish_status, created_at, updated_at
                        ) VALUES (?, NULL, ?, ?, ?, ?, 'short', '2026-12-06T10:00:00Z', 'published',
                                  '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z')
                        """,
                        (pub_id, plat, f"item_{pub_id}", f"title_{pub_id}", atype),
                    )

                # Case A: pub_latest_null has older valid snapshot (12-10, views=1500) AND newer NULL snapshot (12-11, views=NULL)
                conn.execute(
                    """
                    INSERT INTO publication_metrics_snapshots (
                        pub_id, obs_window, source_record_key, captured_at, ingestion_batch_id,
                        views, reads, likes, comments, shares, favorites, new_followers, completion_rate
                    ) VALUES ('pub_latest_null', 't_72h', 'src_old_valid', '2026-12-10T10:00:00Z', 'batch_s135_edge',
                              1500, NULL, 50, 10, 5, 8, 12, 0.4)
                    """
                )
                conn.execute(
                    """
                    INSERT INTO publication_metrics_snapshots (
                        pub_id, obs_window, source_record_key, captured_at, ingestion_batch_id,
                        views, reads, likes, comments, shares, favorites, new_followers, completion_rate
                    ) VALUES ('pub_latest_null', 't_72h', 'src_new_null', '2026-12-11T10:00:00Z', 'batch_s135_edge',
                              NULL, NULL, 50, 10, 5, 8, 12, 0.4)
                    """
                )

                # Case B: pub_pre_start has valid snapshot captured BEFORE experiment actual_started_at (12-04 < 12-05)
                conn.execute(
                    """
                    INSERT INTO publication_metrics_snapshots (
                        pub_id, obs_window, source_record_key, captured_at, ingestion_batch_id,
                        views, reads, likes, comments, shares, favorites, new_followers, completion_rate
                    ) VALUES ('pub_pre_start', 't_72h', 'src_pre_start', '2026-12-04T23:59:59Z', 'batch_s135_edge',
                              3000, NULL, 80, 12, 9, 10, 20, 0.5)
                    """
                )

                # Case C: pub_valid_ctrl has valid post-start snapshot
                conn.execute(
                    """
                    INSERT INTO publication_metrics_snapshots (
                        pub_id, obs_window, source_record_key, captured_at, ingestion_batch_id,
                        views, reads, likes, comments, shares, favorites, new_followers, completion_rate
                    ) VALUES ('pub_valid_ctrl', 't_72h', 'src_valid_ctrl', '2026-12-10T10:00:00Z', 'batch_s135_edge',
                              1200, NULL, 40, 8, 4, 6, 10, 0.35)
                    """
                )

                # Case D: wechat_mp sample for exp2
                conn.execute(
                    """
                    INSERT INTO publication_metrics_snapshots (
                        pub_id, obs_window, source_record_key, captured_at, ingestion_batch_id,
                        views, reads, likes, comments, shares, favorites, new_followers, completion_rate
                    ) VALUES ('pub_mp_only', 't_72h', 'src_mp_only', '2026-12-10T10:00:00Z', 'batch_s135_edge',
                              NULL, 2500, 30, 5, 12, 15, 18, NULL)
                    """
                )

            a_null = repo.assign_sample(
                experiment_id="exp_s135_edge_1",
                platform="douyin",
                arm="treatment",
                pub_id="pub_latest_null",
            )
            a_pre = repo.assign_sample(
                experiment_id="exp_s135_edge_1",
                platform="douyin",
                arm="treatment",
                pub_id="pub_pre_start",
            )
            a_valid = repo.assign_sample(
                experiment_id="exp_s135_edge_1",
                platform="douyin",
                arm="control",
                pub_id="pub_valid_ctrl",
            )
            repo.assign_sample(
                experiment_id="exp_s135_edge_2",
                platform="wechat_mp",
                arm="control",
                pub_id="pub_mp_only",
            )

            # Filter to douyin only: must NOT touch exp_s135_edge_2 (wechat_mp)
            res = auto_bind_experiment_snapshots(db, obs_window="t_72h", platform="douyin", actor="reviewer")
            self.assertTrue(res["lifecycle_ready"])
            self.assertEqual(res["bound_count"], 1)
            self.assertEqual(res["skipped_count"], 2)
            self.assertEqual(res["bound_items"][0]["pub_id"], "pub_valid_ctrl")
            # exp_s135_edge_1 has control=1, treatment=0 -> MUST NOT be ready_to_evaluate
            self.assertEqual(res["ready_to_evaluate"], [])

            with db.read_conn() as conn:
                rows = {
                    int(r["assignment_id"]): dict(r)
                    for r in conn.execute(
                        "SELECT assignment_id, assignment_status, obs_snapshot_id FROM experiment_assignments"
                    ).fetchall()
                }
            # Latest NULL snapshot was NOT bound to older valid snapshot
            self.assertEqual(rows[a_null["assignment_id"]]["assignment_status"], "enrolled")
            self.assertIsNone(rows[a_null["assignment_id"]]["obs_snapshot_id"])
            # Pre-start historical snapshot was NOT bound
            self.assertEqual(rows[a_pre["assignment_id"]]["assignment_status"], "enrolled")
            self.assertIsNone(rows[a_pre["assignment_id"]]["obs_snapshot_id"])
            # Valid post-start snapshot WAS bound
            self.assertEqual(rows[a_valid["assignment_id"]]["assignment_status"], "observed_valid")
            self.assertIsNotNone(rows[a_valid["assignment_id"]]["obs_snapshot_id"])

    def test_0002_start_time_fail_closed_timezone_and_malformed_captured_at(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db = GrowthDB(tmp_path / "growth_0002_time_bounds.sqlite3")
            MigrationRunner(db).apply_all()
            svc = ExperimentLifecycleService(db)
            repo = ExperimentRepo(db)

            # Exp 1: both actual_started_at and start_at empty -> MUST fail-closed (skip)
            svc.create_experiment(
                experiment_id="exp_time_empty",
                platform="douyin",
                name="开始时间均为空实验",
                variable_name="var_empty",
                control_desc="c",
                treatment_desc="t",
                primary_metric="views",
                hypothesis="h",
                min_sample_per_arm=1,
                start_at="2026-12-05T00:00:00Z",
                end_at="2026-12-31T23:59:59Z",
                actor="test_runner",
            )
            svc.start_experiment(
                experiment_id="exp_time_empty",
                actor="test_runner",
                actual_started_at="2026-12-05T00:00:00Z",
            )
            with db.write_tx() as conn:
                conn.execute(
                    "UPDATE experiments SET start_at = '', actual_started_at = NULL WHERE experiment_id = 'exp_time_empty'"
                )

            # Exp 2: preferred actual_started_at malformed (even though start_at is valid) -> MUST fail-closed (skip)
            svc.create_experiment(
                experiment_id="exp_time_malformed",
                platform="douyin",
                name="开始时间格式非法实验",
                variable_name="var_malformed",
                control_desc="c",
                treatment_desc="t",
                primary_metric="views",
                hypothesis="h",
                min_sample_per_arm=1,
                start_at="2026-12-05T00:00:00Z",
                end_at="2026-12-31T23:59:59Z",
                actor="test_runner",
            )
            svc.start_experiment(
                experiment_id="exp_time_malformed",
                actor="test_runner",
                actual_started_at="not-a-valid-timestamp",
            )

            # Exp 3: start time in +08:00 (2026-12-05T08:00:00+08:00 == 2026-12-05T00:00:00Z)
            svc.create_experiment(
                experiment_id="exp_time_tz",
                platform="douyin",
                name="跨时区与相等边界及非法采集时间实验",
                variable_name="var_tz",
                control_desc="c",
                treatment_desc="t",
                primary_metric="views",
                hypothesis="h",
                min_sample_per_arm=1,
                start_at="2026-12-05T08:00:00+08:00",
                end_at="2026-12-31T23:59:59Z",
                actor="test_runner",
            )
            svc.start_experiment(
                experiment_id="exp_time_tz",
                actor="test_runner",
                actual_started_at="2026-12-05T08:00:00+08:00",
            )

            with db.write_tx() as conn:
                conn.execute(
                    """
                    INSERT INTO ingestion_batches (
                        batch_id, source_name, platform, started_at, finished_at, status,
                        total_count, inserted_count, skipped_count, failed_count
                    ) VALUES (
                        'batch_time_bounds', 'test', 'douyin', '2026-12-10T09:59:00Z',
                        '2026-12-10T10:00:00Z', 'succeeded', 6, 6, 0, 0
                    )
                    """
                )
                pubs = [
                    ("pub_tb_empty", "2026-12-10T10:00:00Z"),
                    ("pub_tb_malformed_start", "2026-12-10T10:00:00Z"),
                    ("pub_tb_tz_before", "2026-12-04T23:59:59Z"),          # 1s before 08:00+08:00 -> skip
                    ("pub_tb_tz_equal", "2026-12-05T00:00:00Z"),           # exact equal in UTC -> bind (>=)
                    ("pub_tb_tz_after", "2026-12-05T08:00:01+08:00"),      # 1s after -> bind
                    ("pub_tb_bad_captured", "invalid-captured-timestamp"), # malformed captured_at -> skip without abort
                ]
                for pub_id, cap_at in pubs:
                    conn.execute(
                        """
                        INSERT INTO content_publications (
                            pub_id, content_id, platform, platform_item_id, title,
                            asset_type, length_bucket, published_at, publish_status, created_at, updated_at
                        ) VALUES (?, NULL, 'douyin', ?, ?, 'short_video', 'short', '2026-12-05T00:00:00Z', 'published',
                                  '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z')
                        """,
                        (pub_id, f"item_{pub_id}", f"title_{pub_id}"),
                    )
                    conn.execute(
                        """
                        INSERT INTO publication_metrics_snapshots (
                            pub_id, obs_window, source_record_key, captured_at, ingestion_batch_id,
                            views, reads, likes, comments, shares, favorites, new_followers, completion_rate
                        ) VALUES (?, 't_72h', ?, ?, 'batch_time_bounds',
                                  1800, NULL, 40, 8, 4, 6, 10, 0.4)
                        """,
                        (pub_id, f"src_{pub_id}", cap_at),
                    )

            a_empty = repo.assign_sample(experiment_id="exp_time_empty", platform="douyin", arm="control", pub_id="pub_tb_empty")
            a_mal_start = repo.assign_sample(experiment_id="exp_time_malformed", platform="douyin", arm="control", pub_id="pub_tb_malformed_start")
            a_before = repo.assign_sample(experiment_id="exp_time_tz", platform="douyin", arm="control", pub_id="pub_tb_tz_before")
            a_equal = repo.assign_sample(experiment_id="exp_time_tz", platform="douyin", arm="control", pub_id="pub_tb_tz_equal")
            a_after = repo.assign_sample(experiment_id="exp_time_tz", platform="douyin", arm="treatment", pub_id="pub_tb_tz_after")
            a_bad_cap = repo.assign_sample(experiment_id="exp_time_tz", platform="douyin", arm="treatment", pub_id="pub_tb_bad_captured")

            res = auto_bind_experiment_snapshots(db, obs_window="t_72h", platform="douyin", actor="reviewer")
            self.assertTrue(res["lifecycle_ready"])
            # Only pub_tb_tz_equal and pub_tb_tz_after should be bound; other 4 skipped safely without error
            self.assertEqual(res["bound_count"], 2)
            self.assertEqual(res["skipped_count"], 4)
            bound_pubs = {item["pub_id"] for item in res["bound_items"]}
            self.assertEqual(bound_pubs, {"pub_tb_tz_equal", "pub_tb_tz_after"})
            # exp_time_tz has control=1 (equal) and treatment=1 (after) -> ready_to_evaluate
            self.assertEqual([r["experiment_id"] for r in res["ready_to_evaluate"]], ["exp_time_tz"])

            with db.read_conn() as conn:
                rows = {
                    int(r["assignment_id"]): dict(r)
                    for r in conn.execute(
                        "SELECT assignment_id, assignment_status, obs_snapshot_id FROM experiment_assignments"
                    ).fetchall()
                }
            for skipped_a in (a_empty, a_mal_start, a_before, a_bad_cap):
                self.assertEqual(rows[skipped_a["assignment_id"]]["assignment_status"], "enrolled")
                self.assertIsNone(rows[skipped_a["assignment_id"]]["obs_snapshot_id"])
            for bound_a in (a_equal, a_after):
                self.assertEqual(rows[bound_a["assignment_id"]]["assignment_status"], "observed_valid")
                self.assertIsNotNone(rows[bound_a["assignment_id"]]["obs_snapshot_id"])

    def test_0002_utc_latest_snapshot_ranking_mixed_timezones_tie_null_and_malformed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db = GrowthDB(tmp_path / "growth_0002_utc_rank.sqlite3")
            MigrationRunner(db).apply_all()
            svc = ExperimentLifecycleService(db)
            repo = ExperimentRepo(db)

            svc.create_experiment(
                experiment_id="exp_utc_rank",
                platform="douyin",
                name="跨时区UTC最新快照排序验证实验",
                variable_name="var_utc_rank",
                control_desc="c",
                treatment_desc="t",
                primary_metric="views",
                hypothesis="h",
                min_sample_per_arm=1,
                start_at="2026-12-18T00:00:00Z",
                end_at="2026-12-31T23:59:59Z",
                actor="test_runner",
            )
            svc.start_experiment(
                experiment_id="exp_utc_rank",
                actor="test_runner",
                actual_started_at="2026-12-18T00:00:00Z",
            )

            snap_ids: dict[str, int] = {}
            with db.write_tx() as conn:
                conn.execute(
                    """
                    INSERT INTO ingestion_batches (
                        batch_id, source_name, platform, started_at, finished_at, status,
                        total_count, inserted_count, skipped_count, failed_count
                    ) VALUES (
                        'batch_utc_rank', 'test', 'douyin', '2026-12-18T00:00:00Z',
                        '2026-12-18T05:00:00Z', 'succeeded', 4, 4, 0, 0
                    )
                    """
                )
                for pub_id in (
                    "pub_utc_mixed",
                    "pub_utc_tie",
                    "pub_utc_latest_null",
                    "pub_utc_corrupt_sibling",
                ):
                    conn.execute(
                        """
                        INSERT INTO content_publications (
                            pub_id, content_id, platform, platform_item_id, title,
                            asset_type, length_bucket, published_at, publish_status, created_at, updated_at
                        ) VALUES (?, NULL, 'douyin', ?, ?, 'short_video', 'short', '2026-12-18T00:00:00Z', 'published',
                                  '2026-12-18T00:00:00Z', '2026-12-18T00:00:00Z')
                        """,
                        (pub_id, f"item_{pub_id}", f"title_{pub_id}"),
                    )

                def _ins_snap(key: str, pub_id: str, cap_at: str, views: Optional[int]) -> int:
                    cur = conn.execute(
                        """
                        INSERT INTO publication_metrics_snapshots (
                            pub_id, obs_window, source_record_key, captured_at, ingestion_batch_id,
                            views, reads, likes, comments, shares, favorites, new_followers, completion_rate
                        ) VALUES (?, 't_72h', ?, ?, 'batch_utc_rank',
                                  ?, NULL, 40, 8, 4, 6, 10, 0.4)
                        """,
                        (pub_id, key, cap_at, views),
                    )
                    snap_ids[key] = int(cur.lastrowid)
                    return snap_ids[key]

                # 1. Mixed timezone: +08:00 (02:00Z) vs 03:00Z -> MUST pick 03:00Z (not text-larger 10:00+08:00)
                _ins_snap("mixed_02z_plus8", "pub_utc_mixed", "2026-12-18T10:00:00+08:00", 1000)
                _ins_snap("mixed_03z", "pub_utc_mixed", "2026-12-18T03:00:00Z", 2500)

                # 2. Same UTC instant: 11:00+08:00 (03:00Z) vs 03:00Z -> MUST deterministically pick higher snapshot_id
                _ins_snap("tie_first", "pub_utc_tie", "2026-12-18T11:00:00+08:00", 1200)
                _ins_snap("tie_second", "pub_utc_tie", "2026-12-18T03:00:00Z", 2800)

                # 3. UTC-latest is NULL (03:00Z), older is non-NULL (10:00+08:00 == 02:00Z) -> MUST skip, NO fallback
                _ins_snap("null_older_valid", "pub_utc_latest_null", "2026-12-18T10:00:00+08:00", 1900)
                _ins_snap("null_newer_null", "pub_utc_latest_null", "2026-12-18T03:00:00Z", None)

                # 4. Sibling snapshot has malformed captured_at -> fail-closed skip without aborting batch
                _ins_snap("corrupt_valid", "pub_utc_corrupt_sibling", "2026-12-18T02:00:00Z", 1500)
                _ins_snap("corrupt_bad_ts", "pub_utc_corrupt_sibling", "bad-timestamp-format", 2000)

            a_mixed = repo.assign_sample(experiment_id="exp_utc_rank", platform="douyin", arm="control", pub_id="pub_utc_mixed")
            a_tie = repo.assign_sample(experiment_id="exp_utc_rank", platform="douyin", arm="treatment", pub_id="pub_utc_tie")
            a_null = repo.assign_sample(experiment_id="exp_utc_rank", platform="douyin", arm="control", pub_id="pub_utc_latest_null")
            a_corrupt = repo.assign_sample(experiment_id="exp_utc_rank", platform="douyin", arm="treatment", pub_id="pub_utc_corrupt_sibling")

            res = auto_bind_experiment_snapshots(db, obs_window="t_72h", platform="douyin", actor="reviewer")
            self.assertTrue(res["lifecycle_ready"])
            self.assertEqual(res["bound_count"], 2)
            self.assertEqual(res["skipped_count"], 2)

            with db.read_conn() as conn:
                rows = {
                    int(r["assignment_id"]): dict(r)
                    for r in conn.execute(
                        "SELECT assignment_id, assignment_status, obs_snapshot_id FROM experiment_assignments"
                    ).fetchall()
                }
            # 1. Mixed timezone bound to 03:00Z (not 10:00+08:00)
            self.assertEqual(rows[a_mixed["assignment_id"]]["obs_snapshot_id"], snap_ids["mixed_03z"])
            # 2. Same UTC instant bound deterministically to higher snapshot_id
            self.assertEqual(rows[a_tie["assignment_id"]]["obs_snapshot_id"], snap_ids["tie_second"])
            # 3. UTC-latest NULL skipped, no fallback to 10:00+08:00
            self.assertEqual(rows[a_null["assignment_id"]]["assignment_status"], "enrolled")
            self.assertIsNone(rows[a_null["assignment_id"]]["obs_snapshot_id"])
            # 4. Malformed sibling skipped safely, did not abort other samples
            self.assertEqual(rows[a_corrupt["assignment_id"]]["assignment_status"], "enrolled")
            self.assertIsNone(rows[a_corrupt["assignment_id"]]["obs_snapshot_id"])

    def test_0001_legacy_db_graceful_and_http_409(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                db_path = tmp_path / "growth_0001.sqlite3"
                sql_0001 = (
                    Path(__file__).resolve().parents[1]
                    / "migrations"
                    / "sql"
                    / "0001_initial_growth_schema.sql"
                ).read_text(encoding="utf-8")
                conn = sqlite3.connect(str(db_path))
                conn.executescript(sql_0001)
                conn.commit()
                conn.close()

                before_tables = set()
                conn_ro = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
                before_tables = {
                    r[0] for r in conn_ro.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                }
                conn_ro.close()

                db = GrowthDB(db_path)
                res = auto_bind_experiment_snapshots(db, obs_window="t_72h")
                self.assertFalse(res["lifecycle_ready"])
                self.assertEqual(res["bound_count"], 0)
                self.assertEqual(res["ready_to_evaluate"], [])

                app = _make_app(db, tmp_path)
                st, body = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments/auto-bind",
                    {"obs_window": "t_72h"},
                )
                self.assertEqual(st, 409, body)

                conn_ro2 = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
                after_tables = {
                    r[0] for r in conn_ro2.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                }
                conn_ro2.close()
                self.assertEqual(before_tables, after_tables)

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
