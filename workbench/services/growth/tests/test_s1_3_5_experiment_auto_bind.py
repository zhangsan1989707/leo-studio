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


    def test_0002_s1351_manual_bind_unified_guard_and_ready_to_evaluate_revalidation(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                db = GrowthDB(tmp_path / "growth_0002_s1351.sqlite3")
                MigrationRunner(db).apply_all()
                svc = ExperimentLifecycleService(db)
                repo = ExperimentRepo(db)

                svc.create_experiment(
                    experiment_id="exp_s1351_unified",
                    platform="douyin",
                    name="S1.3.5.1 统一手动与自动快照校验实验",
                    variable_name="var_s1351",
                    control_desc="c",
                    treatment_desc="t",
                    primary_metric="views",
                    hypothesis="h",
                    min_sample_per_arm=2,
                    start_at="2026-12-18T00:00:00Z",
                    end_at="2026-12-31T23:59:59Z",
                    actor="test_runner",
                )
                svc.start_experiment(
                    experiment_id="exp_s1351_unified",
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
                            'batch_s1351', 'test', 'douyin', '2026-12-17T00:00:00Z',
                            '2026-12-18T05:00:00Z', 'succeeded', 6, 6, 0, 0
                        )
                        """
                    )
                    for pub_id in (
                        "pub_m_prestart",
                        "pub_m_utc_pair",
                        "pub_m_latest_null",
                        "pub_m_published_auto",
                        "pub_m_valid_ctrl",
                        "pub_m_legacy_bypass",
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

                    def _ins(key: str, pub_id: str, cap_at: str, views: Optional[int]) -> int:
                        cur = conn.execute(
                            """
                            INSERT INTO publication_metrics_snapshots (
                                pub_id, obs_window, source_record_key, captured_at, ingestion_batch_id,
                                views, reads, likes, comments, shares, favorites, new_followers, completion_rate
                            ) VALUES (?, 't_72h', ?, ?, 'batch_s1351',
                                      ?, NULL, 40, 8, 4, 6, 10, 0.4)
                            """,
                            (pub_id, key, cap_at, views),
                        )
                        snap_ids[key] = int(cur.lastrowid)
                        return snap_ids[key]

                    # 1. Pre-start snapshot (2026-12-17 < 2026-12-18)
                    _ins("prestart", "pub_m_prestart", "2026-12-17T23:59:59Z", 1800)

                    # 2. Mixed timezone pair: +08:00 (02:00Z, older) vs 03:00Z (latest)
                    _ins("utc_older_plus8", "pub_m_utc_pair", "2026-12-18T10:00:00+08:00", 1100)
                    _ins("utc_latest_03z", "pub_m_utc_pair", "2026-12-18T03:00:00Z", 2200)

                    # 3. Latest is NULL (03:00Z), older is valid (02:00Z)
                    _ins("null_older_valid", "pub_m_latest_null", "2026-12-18T02:00:00Z", 1500)
                    _ins("null_newer_null", "pub_m_latest_null", "2026-12-18T03:00:00Z", None)

                    # 4. Valid snapshot for manually assigned 'published' sample (auto-bound later)
                    _ins("pub_auto_valid", "pub_m_published_auto", "2026-12-18T04:00:00Z", 2500)

                    # 5. Valid control sample
                    _ins("valid_ctrl", "pub_m_valid_ctrl", "2026-12-18T04:00:00Z", 1200)

                    # 6. Legacy/direct DB row pointing to a pre-start snapshot
                    _ins("legacy_prestart", "pub_m_legacy_bypass", "2026-12-17T12:00:00Z", 1300)

                app = _make_app(db, tmp_path)

                # Case 1: Manual bind pre-start snapshot -> 400 and zero partial row
                st, body = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments/exp_s1351_unified/samples",
                    {
                        "arm": "control",
                        "pub_id": "pub_m_prestart",
                        "obs_snapshot_id": snap_ids["prestart"],
                        "expected_obs_window": "t_72h",
                        "actor": "leo",
                    },
                )
                self.assertEqual(st, 400, body)

                # Case 2: Manual bind older UTC snapshot -> 400 and zero partial row
                st, body = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments/exp_s1351_unified/samples",
                    {
                        "arm": "treatment",
                        "pub_id": "pub_m_utc_pair",
                        "obs_snapshot_id": snap_ids["utc_older_plus8"],
                        "expected_obs_window": "t_72h",
                        "actor": "leo",
                    },
                )
                self.assertEqual(st, 400, body)

                # Case 3: Latest snapshot is NULL, manual bind older valid snapshot -> 400 and zero partial row
                st, body = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments/exp_s1351_unified/samples",
                    {
                        "arm": "treatment",
                        "pub_id": "pub_m_latest_null",
                        "obs_snapshot_id": snap_ids["null_older_valid"],
                        "expected_obs_window": "t_72h",
                        "actor": "leo",
                    },
                )
                self.assertEqual(st, 400, body)

                # Verify zero partial assignment rows were left behind by the 3 rejected requests
                with db.read_conn() as conn:
                    cnt = conn.execute(
                        "SELECT COUNT(*) FROM experiment_assignments WHERE experiment_id = 'exp_s1351_unified'"
                    ).fetchone()[0]
                self.assertEqual(cnt, 0)

                # Positive: Manual bind of UTC-latest valid snapshot -> 201
                st, body = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments/exp_s1351_unified/samples",
                    {
                        "arm": "treatment",
                        "pub_id": "pub_m_utc_pair",
                        "obs_snapshot_id": snap_ids["utc_latest_03z"],
                        "expected_obs_window": "t_72h",
                        "actor": "leo",
                    },
                )
                self.assertEqual(st, 201, body)

                # Positive: Manual bind of valid control sample -> 201
                st, body = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments/exp_s1351_unified/samples",
                    {
                        "arm": "control",
                        "pub_id": "pub_m_valid_ctrl",
                        "obs_snapshot_id": snap_ids["valid_ctrl"],
                        "expected_obs_window": "t_72h",
                        "actor": "leo",
                    },
                )
                self.assertEqual(st, 201, body)

                # Manual assign 'published' treatment sample WITHOUT obs_snapshot_id -> 201 (auto-bind should pick it up)
                st, body = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments/exp_s1351_unified/samples",
                    {
                        "arm": "treatment",
                        "pub_id": "pub_m_published_auto",
                        "actor": "leo",
                    },
                )
                self.assertEqual(st, 201, body)
                self.assertEqual(body["assignment"]["assignment_status"], "published")

                # Case 4: Directly bind an ineligible (pre-start) control snapshot in DB via low-level repo
                # Control now has 1 valid + 1 ineligible observed_valid (=2 raw rows); treatment will have 2 valid.
                # Because ready_to_evaluate MUST re-validate via unified rules, control_valid_n is only 1 (< min_n=2),
                # so experiment MUST NOT appear in ready_to_evaluate!
                with db.write_tx() as conn:
                    bad_asgn = repo.assign_sample(
                        experiment_id="exp_s1351_unified",
                        platform="douyin",
                        arm="control",
                        pub_id="pub_m_legacy_bypass",
                        assignment_status="published",
                        conn=conn,
                    )
                    repo.bind_observation_snapshot(
                        assignment_id=int(bad_asgn["assignment_id"]),
                        obs_snapshot_id=snap_ids["legacy_prestart"],
                        expected_obs_window="t_72h",
                        conn=conn,
                    )

                res = auto_bind_experiment_snapshots(db, obs_window="t_72h", platform="douyin", actor="reviewer")
                self.assertTrue(res["lifecycle_ready"])
                # pub_m_published_auto was auto-bound cleanly
                self.assertEqual(res["bound_count"], 1)
                self.assertEqual(res["bound_items"][0]["pub_id"], "pub_m_published_auto")
                # Ineligible pre-start control snapshot MUST NOT count toward ready_to_evaluate
                self.assertEqual(res["ready_to_evaluate"], [])

        asyncio.run(_run())

    def test_0002_s1351_formal_evaluation_unified_eligibility_and_ready_parity(self) -> None:
        from services.growth.services.experiment_engine import evaluate_experiment

        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                db = GrowthDB(tmp_path / "growth_0002_s1351_eval.sqlite3")
                MigrationRunner(db).apply_all()
                svc = ExperimentLifecycleService(db)
                repo = ExperimentRepo(db)
                app = _make_app(db, tmp_path)

                with db.write_tx() as conn:
                    conn.execute(
                        """
                        INSERT INTO ingestion_batches (
                            batch_id, source_name, platform, started_at, finished_at, status,
                            total_count, inserted_count, skipped_count, failed_count
                        ) VALUES (
                            'batch_eval_unified', 'test', 'douyin', '2026-12-17T00:00:00Z',
                            '2026-12-18T12:00:00Z', 'succeeded', 20, 20, 0, 0
                        )
                        """
                    )

                def _create_pub_and_snaps(
                    pub_id: str,
                    snaps: list[tuple[str, str, str, Optional[int]]],
                ) -> dict[str, int]:
                    ids: dict[str, int] = {}
                    with db.write_tx() as conn:
                        conn.execute(
                            """
                            INSERT INTO content_publications (
                                pub_id, content_id, platform, platform_item_id, title,
                                asset_type, length_bucket, published_at, publish_status, created_at, updated_at
                            ) VALUES (?, NULL, 'douyin', ?, ?, 'short_video', 'short',
                                      '2026-12-18T00:00:00Z', 'published',
                                      '2026-12-18T00:00:00Z', '2026-12-18T00:00:00Z')
                            """,
                            (pub_id, f"item_{pub_id}", f"title_{pub_id}"),
                        )
                        for key, win, cap_at, views in snaps:
                            cur = conn.execute(
                                """
                                INSERT INTO publication_metrics_snapshots (
                                    pub_id, obs_window, source_record_key, captured_at, ingestion_batch_id,
                                    views, reads, likes, comments, shares, favorites, new_followers, completion_rate
                                ) VALUES (?, ?, ?, ?, 'batch_eval_unified',
                                          ?, NULL, 40, 8, 4, 6, 10, 0.4)
                                """,
                                (pub_id, win, key, cap_at, views),
                            )
                            ids[key] = int(cur.lastrowid)
                    return ids

                # ================================================================
                # Exp A: Main eligibility matrix + ready_to_evaluate == evaluate_experiment parity
                # ================================================================
                svc.create_experiment(
                    experiment_id="exp_eval_matrix",
                    platform="douyin",
                    name="正式评估统一资格校验矩阵实验",
                    variable_name="var_eval_matrix",
                    control_desc="c",
                    treatment_desc="t",
                    primary_metric="views",
                    hypothesis="h",
                    min_sample_per_arm=2,
                    start_at="2026-12-18T00:00:00Z",
                    end_at="2026-12-31T23:59:59Z",
                    actor="test_runner",
                )
                svc.start_experiment(
                    experiment_id="exp_eval_matrix",
                    actor="test_runner",
                    actual_started_at="2026-12-18T00:00:00Z",
                )

                # Control arm:
                # 1) c_ok_1: valid post-start (views=1000)
                # 2) c_ok_2: mixed +08:00 (02:00Z, views=9999) vs 03:00Z (views=1200) -> UTC latest is 1200
                # 3) c_prestart: bound directly to pre-start snapshot (2026-12-17, views=50000) -> EXCLUDED
                # 4) c_stale_bound: bound to older snapshot (02:00Z, views=40000), newer (04:00Z, views=1100) arrived -> EXCLUDED
                # 5) c_latest_null: bound to older valid (02:00Z, views=30000), newer NULL (04:00Z) arrived -> EXCLUDED
                # 6) c_bad_sibling: valid (02:00Z, views=20000) + malformed sibling captured_at -> fail-closed EXCLUDED
                s_c1 = _create_pub_and_snaps(
                    "pub_ev_c1",
                    [("c1_v", "t_72h", "2026-12-18T03:00:00Z", 1000)],
                )
                s_c2 = _create_pub_and_snaps(
                    "pub_ev_c2",
                    [
                        ("c2_old_plus8", "t_72h", "2026-12-18T10:00:00+08:00", 9999),
                        ("c2_new_03z", "t_72h", "2026-12-18T03:00:00Z", 1200),
                    ],
                )
                s_c3 = _create_pub_and_snaps(
                    "pub_ev_c_prestart",
                    [("c3_pre", "t_72h", "2026-12-17T23:59:59Z", 50000)],
                )
                s_c4 = _create_pub_and_snaps(
                    "pub_ev_c_stale",
                    [
                        ("c4_old", "t_72h", "2026-12-18T02:00:00Z", 40000),
                        ("c4_new", "t_72h", "2026-12-18T04:00:00Z", 1100),
                    ],
                )
                s_c5 = _create_pub_and_snaps(
                    "pub_ev_c_null",
                    [
                        ("c5_old", "t_72h", "2026-12-18T02:00:00Z", 30000),
                        ("c5_null", "t_72h", "2026-12-18T04:00:00Z", None),
                    ],
                )
                s_c6 = _create_pub_and_snaps(
                    "pub_ev_c_bad_sib",
                    [
                        ("c6_ok", "t_72h", "2026-12-18T02:00:00Z", 20000),
                        ("c6_bad", "t_72h", "corrupt-captured-at", 21000),
                    ],
                )

                # Treatment arm:
                # 1) t_ok_1: valid (views=2000)
                # 2) t_ok_2: valid (views=2400)
                s_t1 = _create_pub_and_snaps(
                    "pub_ev_t1",
                    [("t1_v", "t_72h", "2026-12-18T03:00:00Z", 2000)],
                )
                s_t2 = _create_pub_and_snaps(
                    "pub_ev_t2",
                    [("t2_v", "t_72h", "2026-12-18T03:00:00Z", 2400)],
                )

                def _bind_raw(exp_id: str, arm: str, pub_id: str, snap_id: int) -> None:
                    a = repo.assign_sample(
                        experiment_id=exp_id,
                        platform="douyin",
                        arm=arm,
                        pub_id=pub_id,
                        assignment_status="published",
                    )
                    repo.bind_observation_snapshot(
                        assignment_id=int(a["assignment_id"]),
                        obs_snapshot_id=snap_id,
                        expected_obs_window="t_72h",
                    )

                _bind_raw("exp_eval_matrix", "control", "pub_ev_c1", s_c1["c1_v"])
                _bind_raw("exp_eval_matrix", "control", "pub_ev_c2", s_c2["c2_new_03z"])
                _bind_raw("exp_eval_matrix", "control", "pub_ev_c_prestart", s_c3["c3_pre"])
                _bind_raw("exp_eval_matrix", "control", "pub_ev_c_stale", s_c4["c4_old"])
                _bind_raw("exp_eval_matrix", "control", "pub_ev_c_null", s_c5["c5_old"])
                _bind_raw("exp_eval_matrix", "control", "pub_ev_c_bad_sib", s_c6["c6_ok"])
                _bind_raw("exp_eval_matrix", "treatment", "pub_ev_t1", s_t1["t1_v"])
                _bind_raw("exp_eval_matrix", "treatment", "pub_ev_t2", s_t2["t2_v"])

                # 1) Direct Python evaluate_experiment(obs_window="t_72h"):
                #    Only c1 (1000) & c2 (1200) survive in control -> median 1100.0, metric_valid_count=2
                #    Treatment: t1 (2000) & t2 (2400) -> median 2200.0, metric_valid_count=2
                res_win = evaluate_experiment(db, experiment_id="exp_eval_matrix", obs_window="t_72h")
                self.assertEqual(res_win.sample_counts["control"]["metric_valid_count"], 2)
                self.assertEqual(res_win.sample_counts["treatment"]["metric_valid_count"], 2)
                self.assertEqual(res_win.control_median, 1100.0)
                self.assertEqual(res_win.treatment_median, 2200.0)
                self.assertEqual(res_win.verdict, "win")

                # 2) Direct Python evaluate_experiment(obs_window=None):
                #    Must enforce IDENTICAL eligibility (reject pre-start, stale bound, latest-NULL, malformed sibling)
                res_none = evaluate_experiment(db, experiment_id="exp_eval_matrix", obs_window=None)
                self.assertEqual(res_none.sample_counts["control"]["metric_valid_count"], 2)
                self.assertEqual(res_none.sample_counts["treatment"]["metric_valid_count"], 2)
                self.assertEqual(res_none.control_median, 1100.0)
                self.assertEqual(res_none.treatment_median, 2200.0)
                self.assertEqual(res_none.verdict, "win")

                # 3) Parity check: ready_to_evaluate counts == evaluate_experiment() metric_valid_count
                ab = auto_bind_experiment_snapshots(db, obs_window="t_72h", platform="douyin", actor="reviewer")
                ready_list = [r for r in ab["ready_to_evaluate"] if r["experiment_id"] == "exp_eval_matrix"]
                self.assertEqual(len(ready_list), 1)
                self.assertEqual(ready_list[0]["control_valid_n"], res_win.sample_counts["control"]["metric_valid_count"])
                self.assertEqual(ready_list[0]["treatment_valid_n"], res_win.sample_counts["treatment"]["metric_valid_count"])

                # 4) HTTP POST /api/growth/experiments/{id}/evaluate matches Python evaluate_experiment()
                st_http, body_http = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments/exp_eval_matrix/evaluate",
                    {"obs_window": "t_72h", "is_interim": False, "actor": "leo"},
                )
                self.assertEqual(st_http, 201, body_http)
                ev_http = body_http["evaluation"]
                self.assertEqual(ev_http["control_valid_n"], res_win.sample_counts["control"]["metric_valid_count"])
                self.assertEqual(ev_http["treatment_valid_n"], res_win.sample_counts["treatment"]["metric_valid_count"])
                self.assertEqual(ev_http["control_metric_value"], res_win.control_median)
                self.assertEqual(ev_http["treatment_metric_value"], res_win.treatment_median)

                # ================================================================
                # Exp B: Unbound published sample (obs_snapshot_id IS NULL) MUST be excluded
                #        from formal evaluation even when eligible UTC-latest snapshots exist.
                #        Only after explicit auto_bind_experiment_snapshots() binds UTC latest
                #        (03:00Z over 10:00+08:00) can formal evaluation include them.
                # ================================================================
                svc.create_experiment(
                    experiment_id="exp_eval_mixed_tz",
                    platform="douyin",
                    name="未绑定拦截与混合时区显式绑定评估实验",
                    variable_name="var_eval_tz",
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
                    experiment_id="exp_eval_mixed_tz",
                    actor="test_runner",
                    actual_started_at="2026-12-18T00:00:00Z",
                )
                _create_pub_and_snaps(
                    "pub_tz_eval_c",
                    [
                        ("tz_c_plus8", "t_72h", "2026-12-18T10:00:00+08:00", 5000),
                        ("tz_c_03z", "t_72h", "2026-12-18T03:00:00Z", 1000),
                    ],
                )
                _create_pub_and_snaps(
                    "pub_tz_eval_t",
                    [
                        ("tz_t_plus8", "t_72h", "2026-12-18T10:00:00+08:00", 800),
                        ("tz_t_03z", "t_72h", "2026-12-18T03:00:00Z", 2000),
                    ],
                )
                repo.assign_sample(
                    experiment_id="exp_eval_mixed_tz",
                    platform="douyin",
                    arm="control",
                    pub_id="pub_tz_eval_c",
                    assignment_status="published",
                )
                repo.assign_sample(
                    experiment_id="exp_eval_mixed_tz",
                    platform="douyin",
                    arm="treatment",
                    pub_id="pub_tz_eval_t",
                    assignment_status="published",
                )
                # Before binding: published + obs_snapshot_id IS NULL MUST NOT enter formal evaluation
                res_unbound = evaluate_experiment(db, experiment_id="exp_eval_mixed_tz", obs_window="t_72h")
                self.assertEqual(res_unbound.sample_counts["control"]["metric_valid_count"], 0)
                self.assertEqual(res_unbound.sample_counts["treatment"]["metric_valid_count"], 0)
                self.assertEqual(res_unbound.verdict, "insufficient_sample")
                st_unbound, body_unbound = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments/exp_eval_mixed_tz/evaluate",
                    {"obs_window": "t_72h", "is_interim": False, "actor": "leo"},
                )
                self.assertEqual(st_unbound, 400, body_unbound)

                # Explicit auto-bind selects UTC-latest 03:00Z snapshots and surfaces ready_to_evaluate
                ab_tz = auto_bind_experiment_snapshots(db, obs_window="t_72h", platform="douyin", actor="reviewer")
                self.assertEqual(ab_tz["bound_count"], 2)
                ready_tz = [r for r in ab_tz["ready_to_evaluate"] if r["experiment_id"] == "exp_eval_mixed_tz"]
                self.assertEqual(len(ready_tz), 1)
                self.assertEqual(ready_tz[0]["control_valid_n"], 1)
                self.assertEqual(ready_tz[0]["treatment_valid_n"], 1)

                # After explicit binding: formal evaluation uses bound 03:00Z snapshots & matches ready_to_evaluate
                res_tz = evaluate_experiment(db, experiment_id="exp_eval_mixed_tz", obs_window="t_72h")
                self.assertEqual(res_tz.sample_counts["control"]["metric_valid_count"], ready_tz[0]["control_valid_n"])
                self.assertEqual(res_tz.sample_counts["treatment"]["metric_valid_count"], ready_tz[0]["treatment_valid_n"])
                self.assertEqual(res_tz.control_median, 1000.0)
                self.assertEqual(res_tz.treatment_median, 2000.0)
                self.assertEqual(res_tz.verdict, "win")

                # ================================================================
                # Exp C: Missing / malformed experiment start time -> all samples excluded
                #        -> verdict='insufficient_sample' and formal HTTP /evaluate returns 400
                # ================================================================
                svc.create_experiment(
                    experiment_id="exp_eval_bad_start",
                    platform="douyin",
                    name="非法开始时间无法产出正式评估实验",
                    variable_name="var_eval_bad_start",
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
                    experiment_id="exp_eval_bad_start",
                    actor="test_runner",
                    actual_started_at="invalid-start-timestamp",
                )
                s_bc = _create_pub_and_snaps("pub_bs_c", [("bs_c", "t_72h", "2026-12-18T03:00:00Z", 1000)])
                s_bt = _create_pub_and_snaps("pub_bs_t", [("bs_t", "t_72h", "2026-12-18T03:00:00Z", 2500)])
                _bind_raw("exp_eval_bad_start", "control", "pub_bs_c", s_bc["bs_c"])
                _bind_raw("exp_eval_bad_start", "treatment", "pub_bs_t", s_bt["bs_t"])

                res_bs_win = evaluate_experiment(db, experiment_id="exp_eval_bad_start", obs_window="t_72h")
                res_bs_none = evaluate_experiment(db, experiment_id="exp_eval_bad_start", obs_window=None)
                for r_bs in (res_bs_win, res_bs_none):
                    self.assertEqual(r_bs.sample_counts["control"]["metric_valid_count"], 0)
                    self.assertEqual(r_bs.sample_counts["treatment"]["metric_valid_count"], 0)
                    self.assertEqual(r_bs.verdict, "insufficient_sample")

                st_bad, body_bad = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments/exp_eval_bad_start/evaluate",
                    {"obs_window": "t_72h", "is_interim": False, "actor": "leo"},
                )
                self.assertEqual(st_bad, 400, body_bad)
                self.assertEqual(svc.list_evaluations("exp_eval_bad_start"), [])

                # Also verify empty start_at + NULL actual_started_at is fail-closed
                with db.write_tx() as conn:
                    conn.execute(
                        "UPDATE experiments SET start_at = '', actual_started_at = NULL WHERE experiment_id = 'exp_eval_bad_start'"
                    )
                res_empty = evaluate_experiment(db, experiment_id="exp_eval_bad_start", obs_window="t_72h")
                self.assertEqual(res_empty.sample_counts["control"]["metric_valid_count"], 0)
                self.assertEqual(res_empty.sample_counts["treatment"]["metric_valid_count"], 0)
                self.assertEqual(res_empty.verdict, "insufficient_sample")

                # ================================================================
                # Exp D: All samples ineligible (pre-start) -> formal evaluation blocked (400)
                # ================================================================
                svc.create_experiment(
                    experiment_id="exp_eval_all_ineligible",
                    platform="douyin",
                    name="全样本不合格阻断正式评估实验",
                    variable_name="var_eval_all_bad",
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
                    experiment_id="exp_eval_all_ineligible",
                    actor="test_runner",
                    actual_started_at="2026-12-18T00:00:00Z",
                )
                s_ic = _create_pub_and_snaps("pub_ai_c", [("ai_c", "t_72h", "2026-12-17T10:00:00Z", 1000)])
                s_it = _create_pub_and_snaps("pub_ai_t", [("ai_t", "t_72h", "2026-12-17T10:00:00Z", 3000)])
                _bind_raw("exp_eval_all_ineligible", "control", "pub_ai_c", s_ic["ai_c"])
                _bind_raw("exp_eval_all_ineligible", "treatment", "pub_ai_t", s_it["ai_t"])

                res_ai = evaluate_experiment(db, experiment_id="exp_eval_all_ineligible", obs_window="t_72h")
                self.assertEqual(res_ai.verdict, "insufficient_sample")
                self.assertEqual(res_ai.sample_counts["control"]["metric_valid_count"], 0)
                self.assertEqual(res_ai.sample_counts["treatment"]["metric_valid_count"], 0)

                st_ai, body_ai = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments/exp_eval_all_ineligible/evaluate",
                    {"obs_window": "t_72h", "is_interim": False, "actor": "leo"},
                )
                self.assertEqual(st_ai, 400, body_ai)
                self.assertEqual(svc.list_evaluations("exp_eval_all_ineligible"), [])

                # ================================================================
                # Exp E: Window mismatch — bound to t_24h while valid t_72h exists
                #        -> evaluate_experiment(obs_window="t_72h") MUST exclude them
                #        and MUST NOT re-resolve t_72h snapshots implicitly
                # ================================================================
                svc.create_experiment(
                    experiment_id="exp_eval_win_mismatch",
                    platform="douyin",
                    name="窗口不匹配禁止隐式解析评估实验",
                    variable_name="var_eval_win_mismatch",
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
                    experiment_id="exp_eval_win_mismatch",
                    actor="test_runner",
                    actual_started_at="2026-12-18T00:00:00Z",
                )
                s_wmc = _create_pub_and_snaps(
                    "pub_wm_c",
                    [
                        ("wm_c_24h", "t_24h", "2026-12-18T02:00:00Z", 900),
                        ("wm_c_72h", "t_72h", "2026-12-18T04:00:00Z", 1000),
                    ],
                )
                s_wmt = _create_pub_and_snaps(
                    "pub_wm_t",
                    [
                        ("wm_t_24h", "t_24h", "2026-12-18T02:00:00Z", 2100),
                        ("wm_t_72h", "t_72h", "2026-12-18T04:00:00Z", 2600),
                    ],
                )
                a_wmc = repo.assign_sample(
                    experiment_id="exp_eval_win_mismatch",
                    platform="douyin",
                    arm="control",
                    pub_id="pub_wm_c",
                    assignment_status="published",
                )
                repo.bind_observation_snapshot(
                    assignment_id=int(a_wmc["assignment_id"]),
                    obs_snapshot_id=s_wmc["wm_c_24h"],
                    expected_obs_window="t_24h",
                )
                a_wmt = repo.assign_sample(
                    experiment_id="exp_eval_win_mismatch",
                    platform="douyin",
                    arm="treatment",
                    pub_id="pub_wm_t",
                    assignment_status="published",
                )
                repo.bind_observation_snapshot(
                    assignment_id=int(a_wmt["assignment_id"]),
                    obs_snapshot_id=s_wmt["wm_t_24h"],
                    expected_obs_window="t_24h",
                )

                res_wm = evaluate_experiment(db, experiment_id="exp_eval_win_mismatch", obs_window="t_72h")
                self.assertEqual(res_wm.sample_counts["control"]["metric_valid_count"], 0)
                self.assertEqual(res_wm.sample_counts["treatment"]["metric_valid_count"], 0)
                self.assertEqual(res_wm.verdict, "insufficient_sample")

                st_wm, body_wm = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments/exp_eval_win_mismatch/evaluate",
                    {"obs_window": "t_72h", "is_interim": False, "actor": "leo"},
                )
                self.assertEqual(st_wm, 400, body_wm)
                self.assertEqual(svc.list_evaluations("exp_eval_win_mismatch"), [])

                ab_wm = auto_bind_experiment_snapshots(db, obs_window="t_72h", platform="douyin", actor="reviewer")
                ready_wm = [r for r in ab_wm["ready_to_evaluate"] if r["experiment_id"] == "exp_eval_win_mismatch"]
                self.assertEqual(ready_wm, [])

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
