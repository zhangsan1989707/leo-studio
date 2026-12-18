"""Stage 3 tests: Read-only Growth OS read_model projections & Workbench API routes."""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import make_mocked_request

REPO_ROOT = Path(__file__).resolve().parents[4]
WORKBENCH_DIR = REPO_ROOT / "workbench"
if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))

from routes import growth as growth_routes  # noqa: E402
from workbench.services.growth.db import GrowthDB  # noqa: E402
from workbench.services.growth.migrations import MigrationRunner  # noqa: E402
from workbench.services.growth.services import (  # noqa: E402
    generate_daily_publish_decision,
    get_decision_snapshot_detail,
    get_growth_baselines,
    get_growth_decisions,
    get_growth_overview,
    get_growth_signals_and_opportunities,
    get_growth_tracks_and_experiments,
    ingest_market_signals,
)


class TestStage3WorkbenchAPI(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="growth_s3_test_")
        self.tmp_path = Path(self._tmpdir.name)
        self.db_path = self.tmp_path / "growth.sqlite3"
        self.db = GrowthDB(self.db_path)
        MigrationRunner(self.db).apply_all()

        # Seed minimal signals + 1 hold_zero decision with 5 immutable snapshots
        ingest_market_signals(
            self.db,
            batch_id="batch_s3_seed",
            source_name="unit_test_feed",
            signals=[
                {
                    "source_type": "x_scan_markdown",
                    "title": "AI Agent Workflow Deep Dive",
                    "summary": "High quality signal for Stage 3 read-model verification.",
                    "source_url": None,
                    "signal_strength": 0.85,
                    "quality_score": 0.92,
                    "observed_at": "2026-12-17T08:00:00Z",
                }
            ],
        )
        self.decision = generate_daily_publish_decision(
            self.db,
            decision_id="dec_s3_douyin_01",
            decision_date="2026-12-17",
            platform="douyin",
        )

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_read_model_projections_and_snapshot_verification(self) -> None:
        ov = get_growth_overview(self.db, platform="all")
        self.assertTrue(ov["db_ready"])
        self.assertEqual(ov["schema_version"], "0002")
        self.assertEqual(ov["counts"]["market_signals"], 1)
        self.assertEqual(ov["counts"]["daily_publish_decisions"], 1)
        self.assertEqual(len(ov["platforms"]), 4)

        dec_res = get_growth_decisions(self.db, platform="douyin", limit=10, verify_snapshots=True)
        self.assertEqual(dec_res["total"], 1)
        d0 = dec_res["decisions"][0]
        self.assertEqual(d0["decision_action"], "hold_zero")
        self.assertEqual(d0["recommended_count"], 0)
        self.assertTrue(d0["all_snapshots_verified"])
        self.assertEqual(len(d0["inputs"]), 5)

        first_sha = d0["inputs"][0]["snapshot_sha256"]
        snap = get_decision_snapshot_detail(self.db, snapshot_sha256=first_sha)
        self.assertIsNotNone(snap)
        self.assertTrue(snap["verification"]["ok"])

        sig_res = get_growth_signals_and_opportunities(self.db, platform="all")
        self.assertEqual(sig_res["signal_total"], 1)

        bl_res = get_growth_baselines(self.db, platform="douyin")
        self.assertEqual(bl_res["total"], 0)

        te_res = get_growth_tracks_and_experiments(self.db, platform="douyin")
        self.assertEqual(te_res["tracks"], [])
        self.assertEqual(te_res["experiments"], [])

    def test_workbench_growth_aiohttp_routes_end_to_end(self) -> None:
        async def _run() -> None:
            app = web.Application()
            app[growth_routes.GROWTH_DB_KEY] = self.db
            app[growth_routes.GROWTH_BACKUP_ROOT_KEY] = self.tmp_path / "backups"
            app[growth_routes.GROWTH_REPO_ROOT_KEY] = REPO_ROOT
            growth_routes.setup_growth_routes(app)

            # 1. /api/growth/overview
            req_ov = make_mocked_request("GET", "/api/growth/overview?platform=all", app=app)
            resp_ov = await growth_routes.get_api_growth_overview(req_ov)
            self.assertEqual(resp_ov.status, 200)
            body_ov = json.loads(resp_ov.body)
            self.assertTrue(body_ov["db_ready"])
            self.assertEqual(body_ov["counts"]["daily_publish_decisions"], 1)

            # 2. Invalid platform returns 400
            req_bad = make_mocked_request("GET", "/api/growth/overview?platform=unknown_plat", app=app)
            resp_bad = await growth_routes.get_api_growth_overview(req_bad)
            self.assertEqual(resp_bad.status, 400)

            # 3. /api/growth/decisions + /api/growth/snapshots/{sha256}
            req_dec = make_mocked_request("GET", "/api/growth/decisions?platform=douyin&verify=1", app=app)
            resp_dec = await growth_routes.get_api_growth_decisions(req_dec)
            self.assertEqual(resp_dec.status, 200)
            body_dec = json.loads(resp_dec.body)
            self.assertEqual(body_dec["total"], 1)
            sha = body_dec["decisions"][0]["inputs"][0]["snapshot_sha256"]

            req_snap = make_mocked_request(
                "GET",
                f"/api/growth/snapshots/{sha}",
                match_info={"snapshot_sha256": sha},
                app=app,
            )
            resp_snap = await growth_routes.get_api_growth_snapshot(req_snap)
            self.assertEqual(resp_snap.status, 200)
            body_snap = json.loads(resp_snap.body)
            self.assertTrue(body_snap["verification"]["ok"])

            # 4. /api/growth/baselines, /api/growth/signals, /api/growth/tracks-experiments
            for handler, path in (
                (growth_routes.get_api_growth_baselines, "/api/growth/baselines?platform=all"),
                (growth_routes.get_api_growth_signals, "/api/growth/signals?limit=20"),
                (growth_routes.get_api_growth_tracks_experiments, "/api/growth/tracks-experiments"),
            ):
                rr = await handler(make_mocked_request("GET", path, app=app))
                self.assertEqual(rr.status, 200)

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
