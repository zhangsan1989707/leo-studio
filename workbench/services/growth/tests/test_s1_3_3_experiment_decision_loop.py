"""End-to-end tests for S1.3.3 Experiment-to-Decision & Playbook closed loop.

Runs strictly against isolated temporary SQLite databases (both 0002 migrated and 0001 legacy)
using real aiohttp router resolution without binding TCP sockets, and never touches
`data/growth.sqlite3` or `config/winning_weights.json`.
"""

from __future__ import annotations

import asyncio
import json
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
from services.growth.repo import DecisionRepo
from services.growth.services.publish_decision_engine import generate_daily_publish_decision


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
        match_info=dict(match_info),
        app=app,
    )
    resp = await match_info.handler(req)
    body = json.loads(resp.body.decode("utf-8")) if resp.body else {}
    return resp.status, body


def _seed_douyin_samples(db: GrowthDB) -> dict[str, list[tuple[str, int]]]:
    ctrl = [
        ("pub_s133_c1", "对照样本1", 1000),
        ("pub_s133_c2", "对照样本2", 1100),
        ("pub_s133_c3", "对照样本3", 1200),
    ]
    treat = [
        ("pub_s133_t1", "实验样本1", 2100),
        ("pub_s133_t2", "实验样本2", 2200),
        ("pub_s133_t3", "实验样本3", 2300),
    ]
    out: dict[str, list[tuple[str, int]]] = {"control": [], "treatment": []}
    with db.write_tx() as conn:
        conn.execute(
            """
            INSERT INTO ingestion_batches (
                batch_id, source_name, platform, started_at, finished_at, status,
                total_count, inserted_count, skipped_count, failed_count
            ) VALUES (
                'batch_s133_test', 'test_fixture', 'douyin', '2026-12-10T09:59:00Z',
                '2026-12-10T10:00:00Z', 'succeeded', 6, 6, 0, 0
            )
            """
        )
        for group_key, rows in (("control", ctrl), ("treatment", treat)):
            for idx, (pub_id, title, views) in enumerate(rows, start=1):
                conn.execute(
                    """
                    INSERT INTO content_publications (
                        pub_id, content_id, platform, platform_item_id, title,
                        asset_type, length_bucket, published_at, publish_status, created_at, updated_at
                    ) VALUES (?, NULL, 'douyin', ?, ?, 'short_video', 'short', ?, 'published',
                              '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z')
                    """,
                    (pub_id, f"item_{pub_id}", title, f"2026-12-0{idx}T10:00:00Z"),
                )
                cur = conn.execute(
                    """
                    INSERT INTO publication_metrics_snapshots (
                        pub_id, obs_window, source_record_key, captured_at, ingestion_batch_id,
                        views, reads, likes, comments, shares, favorites,
                        new_followers, completion_rate
                    ) VALUES (?, 't_72h', ?, '2026-12-10T10:00:00Z', 'batch_s133_test', ?, NULL, 60, 12, 6, 10, 15, 0.45)
                    """,
                    (pub_id, f"src_{pub_id}_72h", views),
                )
                out[group_key].append((pub_id, int(cur.lastrowid)))
    return out


class TestS133ExperimentDecisionLoop(unittest.TestCase):
    def test_experiment_conclusion_feeds_decision_snapshot_and_playbook(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                db = GrowthDB(tmp_path / "growth_0002.sqlite3")
                MigrationRunner(db).apply_all()
                seeded = _seed_douyin_samples(db)
                app = _make_app(db, tmp_path)

                # 1. Create and start experiment on douyin (deterministic actual_started_at before 2026-12-10 snapshots)
                st, body = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments",
                    {
                        "name": "抖音数据反差钩子实验",
                        "platform": "douyin",
                        "variable_name": "opening_hook",
                        "primary_metric": "views",
                        "hypothesis": "数据反差开场提升播放量 >= 1.3x",
                        "min_sample_per_arm": 3,
                        "status": "draft",
                        "start_at": "2026-12-01T00:00:00Z",
                        "end_at": "2026-12-31T23:59:59Z",
                        "actor": "leo",
                    },
                )
                self.assertEqual(st, 201)
                exp_id = body["experiment"]["experiment_id"]

                st, _ = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/experiments/{exp_id}/transition",
                    {"action": "start", "actor": "leo", "actual_started_at": "2026-12-01T00:00:00Z"},
                )
                self.assertEqual(st, 200)

                # 2. Assign 3 control + 3 treatment samples
                for arm in ("control", "treatment"):
                    for pub_id, snap_id in seeded[arm]:
                        st, _ = await _dispatch(
                            app,
                            "POST",
                            f"/api/growth/experiments/{exp_id}/samples",
                            {
                                "arm": arm,
                                "pub_id": pub_id,
                                "obs_snapshot_id": snap_id,
                                "expected_obs_window": "t_72h",
                                "actor": "leo",
                            },
                        )
                        self.assertEqual(st, 201)

                # 3. Formal evaluation (win_ratio=1.3) -> 2200 vs 1100 (lift_ratio = 2.0)
                st, eval_body = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/experiments/{exp_id}/evaluate",
                    {
                        "obs_window": "t_72h",
                        "is_interim": False,
                        "win_ratio": 1.3,
                        "actor": "leo",
                    },
                )
                self.assertEqual(st, 201)
                eval_id = eval_body["evaluation"]["evaluation_id"]

                # 4. Create conclusion -> initially appears in playbook.pending_review
                st, conc_body = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/experiments/{exp_id}/conclusions",
                    {
                        "evaluation_id": eval_id,
                        "verdict": "treatment_wins",
                        "confidence_level": "high",
                        "summary": "数据反差开场播放中位数翻倍（2200 vs 1100）",
                        "recommended_action": "抖音短视频默认启用前3秒数据反差钩子",
                        "actor": "leo",
                    },
                )
                self.assertEqual(st, 201)
                conc_id = conc_body["conclusion"]["conclusion_id"]

                st, pb_pending = await _dispatch(app, "GET", "/api/growth/experiments/playbook?platform=douyin")
                self.assertEqual(st, 200)
                self.assertTrue(pb_pending["lifecycle_ready"])
                self.assertEqual(len(pb_pending["pending_review"]), 1)
                self.assertEqual(len(pb_pending["applied_rules"]), 0)
                self.assertEqual(pb_pending["pending_review"][0]["lift_ratio"], 2.0)

                # 5. Approve and Apply conclusion
                st, _ = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/conclusions/{conc_id}/adoption",
                    {"action": "review", "decision": "approved", "actor": "reviewer_leo"},
                )
                self.assertEqual(st, 200)

                st, _ = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/conclusions/{conc_id}/adoption",
                    {"action": "apply", "actor": "applier_leo"},
                )
                self.assertEqual(st, 200)

                # 6. Playbook & Overview reflect applied conclusion
                st, pb_applied = await _dispatch(app, "GET", "/api/growth/experiments/playbook?platform=douyin")
                self.assertEqual(st, 200)
                self.assertEqual(len(pb_applied["applied_rules"]), 1)
                self.assertEqual(pb_applied["status_counts"]["applied"], 1)
                rule = pb_applied["applied_rules"][0]
                self.assertEqual(rule["conclusion_id"], conc_id)
                self.assertEqual(rule["lift_ratio"], 2.0)
                self.assertEqual(rule["control_valid_n"], 3)
                self.assertEqual(rule["treatment_valid_n"], 3)

                st, ov = await _dispatch(app, "GET", "/api/growth/overview?platform=douyin")
                self.assertEqual(st, 200)
                self.assertTrue(ov["lifecycle_ready"])
                self.assertEqual(ov["playbook_summary"]["applied_count"], 1)
                self.assertEqual(ov["playbook_summary"]["pending_review_count"], 0)
                self.assertEqual(ov["platforms"][0]["applied_conclusions"], 1)

                # 7. Generate daily publish decision and verify immutable experiment_state snapshot
                outcome = generate_daily_publish_decision(
                    db,
                    decision_id="dec_s133_dy_20261218",
                    decision_date="2026-12-18",
                    platform="douyin",
                )
                self.assertIn("Active applied experiment playbook rule(s): 1.", outcome.rationale_summary)
                exp_sha = outcome.input_snapshot_hashes["experiment_state"]

                decision_repo = DecisionRepo(db)
                verify = decision_repo.verify_input_snapshot(exp_sha, strict=True)
                self.assertTrue(verify.ok)

                st, snap = await _dispatch(app, "GET", f"/api/growth/snapshots/{exp_sha}")
                self.assertEqual(st, 200)
                self.assertTrue(snap["verification"]["ok"])
                payload = snap["payload"]
                self.assertTrue(payload["lifecycle_ready"])
                self.assertEqual(len(payload["running_experiments"]), 1)
                arm_prog = payload["running_experiments"][0]["arm_progress"]
                self.assertEqual(arm_prog["control"]["observed_valid_pubs"], 3)
                self.assertEqual(arm_prog["treatment"]["observed_valid_pubs"], 3)
                self.assertEqual(arm_prog["control_deficit"], 0)
                self.assertEqual(arm_prog["treatment_deficit"], 0)
                self.assertEqual(len(payload["applied_conclusions"]), 1)
                self.assertEqual(payload["applied_conclusions"][0]["conclusion_id"], conc_id)
                self.assertEqual(payload["applied_conclusions"][0]["lift_ratio"], 2.0)
                self.assertEqual(payload["pending_review_conclusions"], [])

        asyncio.run(_run())

    def test_graceful_0001_playbook_and_decision_compatibility(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                db = GrowthDB(tmp_path / "growth_0001.sqlite3")
                sql_0001 = (
                    WORKBENCH_DIR / "services" / "growth" / "migrations" / "sql" / "0001_initial_growth_schema.sql"
                ).read_text(encoding="utf-8")
                with db.write_tx() as conn:
                    conn.executescript(sql_0001)
                app = _make_app(db, tmp_path)

                st, pb = await _dispatch(app, "GET", "/api/growth/experiments/playbook")
                self.assertEqual(st, 200)
                self.assertFalse(pb["lifecycle_ready"])
                self.assertEqual(pb["applied_rules"], [])
                self.assertEqual(pb["items"], [])

                st, ov = await _dispatch(app, "GET", "/api/growth/overview")
                self.assertEqual(st, 200)
                self.assertFalse(ov["lifecycle_ready"])
                self.assertEqual(ov["playbook_summary"]["applied_count"], 0)

                outcome = generate_daily_publish_decision(
                    db,
                    decision_id="dec_s133_0001_20261218",
                    decision_date="2026-12-18",
                    platform="douyin",
                )
                self.assertNotIn("Active applied experiment playbook rule", outcome.rationale_summary)
                exp_sha = outcome.input_snapshot_hashes["experiment_state"]
                st, snap = await _dispatch(app, "GET", f"/api/growth/snapshots/{exp_sha}")
                self.assertEqual(st, 200)
                self.assertFalse(snap["payload"]["lifecycle_ready"])
                self.assertEqual(snap["payload"]["applied_conclusions"], [])

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
