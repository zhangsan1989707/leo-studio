"""S1.3.5 integration tests: Auto-bind experiment observation snapshots & ready-to-evaluate alerts.

Verifies:
1. 0002 isolated DB: `POST /api/growth/experiments/auto-bind` binds latest non-NULL `t_72h`
   metric snapshots to active `enrolled` assignments, skips NULL-only snapshots, appends
   immutable `snapshot_auto_bound` audit events, and surfaces `ready_to_evaluate` once
   both arms reach `min_sample_per_arm`.
2. Idempotency: re-running auto-bind returns `bound_count == 0`; once formally evaluated,
   the experiment leaves `ready_to_evaluate`.
3. 0001 legacy DB: `auto_bind_experiment_snapshots()` degrades gracefully (`lifecycle_ready=False`,
   `bound_count=0`, `ready_to_evaluate=[]`), and HTTP endpoint returns `409`.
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
                svc.start_experiment(experiment_id=exp["experiment_id"], actor="test_runner")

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

                # Audit trail check
                events = svc.list_events("exp_s135_dy")
                auto_bound_events = [e for e in events if e["event_type"] == "snapshot_auto_bound"]
                self.assertEqual(len(auto_bound_events), 4)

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

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
