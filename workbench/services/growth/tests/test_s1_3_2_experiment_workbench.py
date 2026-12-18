"""End-to-end tests for S1.3.2 Experiment Lifecycle API & Workbench closed loop.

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
    """Resolve `method` + `path` through the real aiohttp router and execute its handler."""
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


def _seed_publications(db: GrowthDB) -> dict[str, list[tuple[str, int]]]:
    """Insert isolated test publications and t_72h snapshots for douyin and wechat_mp."""
    douyin_ctrl = [
        ("pub_dy_c1", "抖音对照组1", 1000),
        ("pub_dy_c2", "抖音对照组2", 1100),
        ("pub_dy_c3", "抖音对照组3", 1200),
        ("pub_dy_c4", "抖音对照组4(将被剔除)", 50000),
    ]
    douyin_treat = [
        ("pub_dy_t1", "抖音实验组1", 2000),
        ("pub_dy_t2", "抖音实验组2", 2200),
        ("pub_dy_t3", "抖音实验组3", 2400),
    ]
    mp_pubs = [
        ("pub_mp_1", "公众号文章1", 800),
    ]

    result: dict[str, list[tuple[str, int]]] = {"control": [], "treatment": [], "wechat_mp": []}
    with db.write_tx() as conn:
        conn.execute(
            """
            INSERT INTO ingestion_batches (
                batch_id, source_name, platform, started_at, finished_at, status,
                total_count, inserted_count, skipped_count, failed_count
            ) VALUES (
                'batch_s132_test', 'test_fixture', NULL, '2026-12-10T09:59:00Z',
                '2026-12-10T10:00:00Z', 'succeeded', 8, 8, 0, 0
            )
            """
        )
        for group_key, items, plat, asset_type in (
            ("control", douyin_ctrl, "douyin", "short_video"),
            ("treatment", douyin_treat, "douyin", "short_video"),
            ("wechat_mp", mp_pubs, "wechat_mp", "article"),
        ):
            for idx, (pub_id, title, metric_val) in enumerate(items, start=1):
                conn.execute(
                    """
                    INSERT INTO content_publications (
                        pub_id, content_id, platform, platform_item_id, title,
                        asset_type, length_bucket, published_at, publish_status, created_at, updated_at
                    ) VALUES (?, NULL, ?, ?, ?, ?, ?, ?, 'published', '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z')
                    """,
                    (
                        pub_id,
                        plat,
                        f"item_{pub_id}",
                        title,
                        asset_type,
                        "short" if asset_type == "short_video" else "medium",
                        f"2026-12-0{idx}T10:00:00Z",
                    ),
                )
                views = metric_val if asset_type == "short_video" else None
                reads = metric_val if asset_type == "article" else None
                cur = conn.execute(
                    """
                    INSERT INTO publication_metrics_snapshots (
                        pub_id, obs_window, source_record_key, captured_at, ingestion_batch_id,
                        views, reads, likes, comments, shares, favorites,
                        new_followers, completion_rate
                    ) VALUES (?, 't_72h', ?, '2026-12-10T10:00:00Z', 'batch_s132_test', ?, ?, 50, 10, 5, 8, 12, 0.42)
                    """,
                    (pub_id, f"src_{pub_id}_72h", views, reads),
                )
                result[group_key].append((pub_id, int(cur.lastrowid)))
    return result


class TestS132ExperimentWorkbenchAPI(unittest.TestCase):
    def test_full_experiment_lifecycle_via_http_api(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                db = GrowthDB(tmp_path / "growth_0002.sqlite3")
                MigrationRunner(db).apply_all()
                seeded = _seed_publications(db)
                app = _make_app(db, tmp_path)

                # 1. Metric policy endpoint (verifies static route takes precedence over /{experiment_id})
                status, policy = await _dispatch(app, "GET", "/api/growth/experiments/metric-policy")
                self.assertEqual(status, 200)
                self.assertEqual(policy["formal_win_ratio"], 1.3)
                self.assertIn("t_72h", policy["valid_obs_windows"])
                self.assertTrue(policy["platforms"]["toutiao"]["restricted"])
                dy_metrics = [m["name"] for m in policy["platforms"]["douyin"]["metrics"]]
                self.assertIn("video_engagement_rate", dy_metrics)
                mp_metrics = [m["name"] for m in policy["platforms"]["wechat_mp"]["metrics"]]
                self.assertIn("article_engagement_rate", mp_metrics)

                # 2. tracks-experiments reports lifecycle_ready=True & metric_policy
                status, te = await _dispatch(app, "GET", "/api/growth/tracks-experiments")
                self.assertEqual(status, 200)
                self.assertTrue(te["lifecycle_ready"])
                self.assertEqual(te["metric_policy"]["formal_win_ratio"], 1.3)

                # 3. Create experiment enforces whitelist (400 on violation)
                status, _ = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments",
                    {
                        "name": "非法视频号完播率实验",
                        "platform": "wechat_channels",
                        "variable_name": "hook",
                        "primary_metric": "completion_rate",
                    },
                )
                self.assertEqual(status, 400)

                status, _ = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments",
                    {
                        "name": "受限头条号实验",
                        "platform": "toutiao",
                        "variable_name": "title",
                        "primary_metric": "views",
                    },
                )
                self.assertEqual(status, 400)

                # 4. Create valid draft experiment on douyin
                status, body = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments",
                    {
                        "name": "抖音前3秒数据反差钩子实验",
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
                self.assertEqual(status, 201)
                exp = body["experiment"]
                exp_id = exp["experiment_id"]
                self.assertEqual(exp["status"], "draft")

                # 5. Transition draft -> running (deterministic actual_started_at before 2026-12-10 snapshots)
                status, body = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/experiments/{exp_id}/transition",
                    {"action": "start", "actor": "leo", "actual_started_at": "2026-12-01T00:00:00Z"},
                )
                self.assertEqual(status, 200)
                self.assertEqual(body["experiment"]["status"], "running")

                # 6. Detail endpoint lists only same-platform eligible publications
                status, detail = await _dispatch(app, "GET", f"/api/growth/experiments/{exp_id}")
                self.assertEqual(status, 200)
                self.assertTrue(detail["lifecycle_ready"])
                elig_ids = {p["pub_id"] for p in detail["eligible_publications"]}
                self.assertIn("pub_dy_c1", elig_ids)
                self.assertNotIn("pub_mp_1", elig_ids)

                # 7. Reject cross-platform sample assignment (400)
                mp_pub_id, mp_snap_id = seeded["wechat_mp"][0]
                status, _ = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/experiments/{exp_id}/samples",
                    {
                        "arm": "control",
                        "pub_id": mp_pub_id,
                        "obs_snapshot_id": mp_snap_id,
                        "actor": "leo",
                    },
                )
                self.assertEqual(status, 400)

                # 8. Assign 4 control + 3 treatment douyin samples
                ctrl_assignment_ids = []
                for pub_id, snap_id in seeded["control"]:
                    status, body = await _dispatch(
                        app,
                        "POST",
                        f"/api/growth/experiments/{exp_id}/samples",
                        {
                            "arm": "control",
                            "pub_id": pub_id,
                            "obs_snapshot_id": snap_id,
                            "expected_obs_window": "t_72h",
                            "actor": "leo",
                        },
                    )
                    self.assertEqual(status, 201)
                    ctrl_assignment_ids.append(body["assignment"]["assignment_id"])

                for pub_id, snap_id in seeded["treatment"]:
                    status, _ = await _dispatch(
                        app,
                        "POST",
                        f"/api/growth/experiments/{exp_id}/samples",
                        {
                            "arm": "treatment",
                            "pub_id": pub_id,
                            "obs_snapshot_id": snap_id,
                            "expected_obs_window": "t_72h",
                            "actor": "leo",
                        },
                    )
                    self.assertEqual(status, 201)

                # 9. Exclude 4th outlier control sample (requires non-empty reason)
                outlier_asgn_id = ctrl_assignment_ids[3]
                status, _ = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/experiments/{exp_id}/samples/{outlier_asgn_id}/exclude",
                    {"exclusion_reason": "   ", "actor": "leo"},
                )
                self.assertEqual(status, 400)

                status, body = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/experiments/{exp_id}/samples/{outlier_asgn_id}/exclude",
                    {"exclusion_reason": "外部热搜引流污染", "actor": "leo"},
                )
                self.assertEqual(status, 200)
                self.assertEqual(body["assignment"]["assignment_status"], "excluded")

                # 10. Interim evaluation with custom win_ratio=1.15 succeeds
                status, body = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/experiments/{exp_id}/evaluate",
                    {
                        "obs_window": "t_72h",
                        "is_interim": True,
                        "win_ratio": 1.15,
                        "actor": "leo",
                    },
                )
                self.assertEqual(status, 201)
                interim_eval = body["evaluation"]
                self.assertEqual(interim_eval["control_valid_n"], 3)
                self.assertEqual(interim_eval["treatment_valid_n"], 3)

                # 11. Formal evaluation with custom win_ratio != 1.3 rejected (400)
                status, _ = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/experiments/{exp_id}/evaluate",
                    {
                        "obs_window": "t_72h",
                        "is_interim": False,
                        "win_ratio": 1.15,
                        "actor": "leo",
                    },
                )
                self.assertEqual(status, 400)

                # 12. Formal evaluation with authoritative win_ratio=1.3 succeeds
                status, body = await _dispatch(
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
                self.assertEqual(status, 201)
                formal_eval = body["evaluation"]
                formal_eval_id = formal_eval["evaluation_id"]
                self.assertEqual(formal_eval["control_metric_value"], 1100.0)
                self.assertEqual(formal_eval["treatment_metric_value"], 2200.0)

                # 13. Duplicate formal evaluation rejected (409)
                status, _ = await _dispatch(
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
                self.assertEqual(status, 409)

                # 14. Create a second experiment to verify cross-experiment conclusion rejection
                status, body = await _dispatch(
                    app,
                    "POST",
                    "/api/growth/experiments",
                    {
                        "name": "第二个独立实验",
                        "platform": "wechat_mp",
                        "variable_name": "title_style",
                        "primary_metric": "reads",
                        "min_sample_per_arm": 3,
                        "status": "draft",
                        "actor": "leo",
                    },
                )
                self.assertEqual(status, 201)
                exp2_id = body["experiment"]["experiment_id"]

                status, _ = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/experiments/{exp2_id}/conclusions",
                    {
                        "evaluation_id": formal_eval_id,
                        "verdict": "treatment_wins",
                        "confidence_level": "high",
                        "summary": "跨实验引用必须失败",
                        "recommended_action": "不应写入",
                        "actor": "leo",
                    },
                )
                self.assertEqual(status, 400)

                # 15. Create conclusion on exp1 & run full adoption state machine
                status, body = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/experiments/{exp_id}/conclusions",
                    {
                        "evaluation_id": formal_eval_id,
                        "verdict": "treatment_wins",
                        "confidence_level": "high",
                        "summary": "数据反差开场使中位播放量翻倍（2200 vs 1100）",
                        "recommended_action": "将前3秒数据反差钩子纳入抖音标准模板",
                        "actor": "leo",
                    },
                )
                self.assertEqual(status, 201)
                conc_id = body["conclusion"]["conclusion_id"]

                status, body = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/conclusions/{conc_id}/adoption",
                    {"action": "review", "decision": "approved", "actor": "reviewer_a"},
                )
                self.assertEqual(status, 200)
                self.assertEqual(body["conclusion"]["adoption_status"], "approved")

                status, body = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/conclusions/{conc_id}/adoption",
                    {"action": "apply", "actor": "applier_b"},
                )
                self.assertEqual(status, 200)
                self.assertEqual(body["conclusion"]["adoption_status"], "applied")

                status, body = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/conclusions/{conc_id}/adoption",
                    {"action": "supersede", "actor": "superseder_c"},
                )
                self.assertEqual(status, 200)
                final_conc = body["conclusion"]
                self.assertEqual(final_conc["adoption_status"], "superseded")
                self.assertEqual(final_conc["reviewed_by"], "reviewer_a")
                self.assertEqual(final_conc["applied_by"], "applier_b")
                self.assertEqual(final_conc["superseded_by"], "superseder_c")

                # 16. Complete exp1; stop exp2 (requires stop_reason)
                status, body = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/experiments/{exp_id}/transition",
                    {"action": "complete", "actor": "leo"},
                )
                self.assertEqual(status, 200)
                self.assertEqual(body["experiment"]["status"], "completed")

                status, _ = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/experiments/{exp2_id}/transition",
                    {"action": "stop", "actor": "leo"},
                )
                self.assertEqual(status, 400)

                status, body = await _dispatch(
                    app,
                    "POST",
                    f"/api/growth/experiments/{exp2_id}/transition",
                    {"action": "stop", "stop_reason": "排期调整提前中止", "actor": "leo"},
                )
                self.assertEqual(status, 200)
                self.assertEqual(body["experiment"]["status"], "stopped")

                # 17. Verify audit trail contains exactly 3 db_trigger adoption events + lifecycle events
                status, final_detail = await _dispatch(app, "GET", f"/api/growth/experiments/{exp_id}")
                self.assertEqual(status, 200)
                adoption_events = [
                    e for e in final_detail["events"] if e["event_type"].startswith("adoption_")
                ]
                self.assertEqual(len(adoption_events), 3)
                for ae in adoption_events:
                    self.assertEqual(ae["payload"]["source"], "db_trigger")
                    self.assertEqual(ae["payload"]["actor_identity_type"], "declared_unauthenticated")
                event_types = {e["event_type"] for e in final_detail["events"]}
                self.assertTrue(
                    {
                        "experiment_created",
                        "experiment_started",
                        "sample_assigned",
                        "sample_excluded",
                        "evaluation_recorded",
                        "conclusion_created",
                        "adoption_reviewed",
                        "adoption_applied",
                        "adoption_superseded",
                        "experiment_completed",
                    }.issubset(event_types)
                )

        asyncio.run(_run())

    def test_graceful_0001_schema_compatibility(self) -> None:
        """Read endpoints return 200 (lifecycle_ready=False) and write endpoints return 409 on 0001 DB."""
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                db = GrowthDB(tmp_path / "growth_0001.sqlite3")
                sql_0001 = (
                    WORKBENCH_DIR / "services" / "growth" / "migrations" / "sql" / "0001_initial_growth_schema.sql"
                ).read_text(encoding="utf-8")
                with db.write_tx() as conn:
                    conn.executescript(sql_0001)
                    conn.execute(
                        """
                        INSERT INTO experiments (
                            experiment_id, name, hypothesis, platform, variable_name,
                            control_desc, treatment_desc, primary_metric, status,
                            start_at, end_at, min_sample_per_arm, created_at, updated_at
                        ) VALUES (
                            'exp_legacy_0001', '历史0001实验', '旧假设', 'douyin', 'hook',
                            '旧版', '新版', 'views', 'running',
                            '2026-12-01T00:00:00Z', '2026-12-15T00:00:00Z', 5,
                            '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z'
                        )
                        """
                    )

                app = _make_app(db, tmp_path)

                status, te = await _dispatch(app, "GET", "/api/growth/tracks-experiments")
                self.assertEqual(status, 200)
                self.assertFalse(te["lifecycle_ready"])
                self.assertEqual(len(te["experiments"]), 1)

                status, detail = await _dispatch(app, "GET", "/api/growth/experiments/exp_legacy_0001")
                self.assertEqual(status, 200)
                self.assertFalse(detail["lifecycle_ready"])
                self.assertEqual(detail["evaluations"], [])
                self.assertEqual(detail["conclusions"], [])
                self.assertEqual(detail["events"], [])

                # All lifecycle writes return 409 Conflict instead of 500
                for url, payload in (
                    (
                        "/api/growth/experiments",
                        {"name": "新实验", "platform": "douyin", "variable_name": "v", "primary_metric": "views"},
                    ),
                    (
                        "/api/growth/experiments/exp_legacy_0001/transition",
                        {"action": "complete", "actor": "leo"},
                    ),
                    (
                        "/api/growth/experiments/exp_legacy_0001/samples",
                        {"arm": "control", "actor": "leo"},
                    ),
                    (
                        "/api/growth/experiments/exp_legacy_0001/evaluate",
                        {"obs_window": "t_72h", "is_interim": True, "actor": "leo"},
                    ),
                    (
                        "/api/growth/experiments/exp_legacy_0001/conclusions",
                        {
                            "evaluation_id": "eval_x",
                            "verdict": "inconclusive",
                            "confidence_level": "low",
                            "summary": "s",
                            "recommended_action": "a",
                            "actor": "leo",
                        },
                    ),
                    (
                        "/api/growth/conclusions/conc_x/adoption",
                        {"action": "apply", "actor": "leo"},
                    ),
                ):
                    st, _ = await _dispatch(app, "POST", url, payload)
                    self.assertEqual(st, 409, f"Expected 409 for {url}, got {st}")

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
