"""Stage 4 tests: Controlled write operations, human sign-off, and closed-loop Workbench routes."""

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
from workbench.services.growth.repo import DecisionRepo  # noqa: E402
from workbench.services.growth.services import (  # noqa: E402
    create_controlled_experiment,
    ingest_market_signals,
    promote_signal_action,
    run_daily_decisions_all_platforms,
    update_decision_status,
    update_opportunity_status,
)


def _json_request(method: str, path: str, payload: dict, *, app: web.Application, match_info: dict | None = None):
    raw = json.dumps(payload).encode("utf-8")

    class _BodyReader:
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
        method,
        path,
        headers={"Content-Type": "application/json"},
        payload=_BodyReader(),
        match_info=match_info or {},
        app=app,
    )


class TestStage4ClosedLoop(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="growth_s4_test_")
        self.tmp_path = Path(self._tmpdir.name)
        self.db = GrowthDB(self.tmp_path / "growth.sqlite3")
        MigrationRunner(self.db).apply_all()

        ingest_market_signals(
            self.db,
            batch_id="batch_s4_seed",
            source_name="unit_test_s4",
            signals=[
                {
                    "signal_id": "sig_s4_001",
                    "source_type": "x_scan_markdown",
                    "title": "Claude Code Local Agent Benchmark",
                    "summary": "Verified benchmark showing 3x speed gain.",
                    "source_url": None,
                    "signal_strength": 0.9,
                    "quality_score": 0.95,
                    "observed_at": "2026-12-17T08:00:00Z",
                }
            ],
        )

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_promote_signal_flips_decision_from_hold_zero_to_publish_and_signoff(self) -> None:
        # 1. Before promotion -> hold_zero
        res0 = run_daily_decisions_all_platforms(
            self.db, decision_date="2026-12-17", platforms=["douyin"]
        )
        d0 = res0["decisions"][0]
        self.assertEqual(d0["decision_action"], "hold_zero")
        self.assertEqual(d0["recommended_count"], 0)

        # 2. Promote signal -> opportunity (overall = 0.65*85 + 0.35*(100-20) = 83.25)
        opp = promote_signal_action(
            self.db,
            signal_ids=["sig_s4_001"],
            title="Claude Code 实测提效 3 倍工作流",
            target_platform="douyin",
            demand_score=85.0,
            competition_score=20.0,
        )
        self.assertEqual(opp["status"], "candidate")
        self.assertGreaterEqual(opp["overall_score"], 80.0)

        # Approve opportunity
        opp_approved = update_opportunity_status(
            self.db, opportunity_id=opp["opportunity_id"], status="approved"
        )
        self.assertEqual(opp_approved["status"], "approved")

        # 2b. Re-running 2026-12-17 is idempotent (skips existing decision)
        res0_again = run_daily_decisions_all_platforms(
            self.db, decision_date="2026-12-17", platforms=["douyin"]
        )
        self.assertEqual(res0_again["generated_count"], 0)
        self.assertEqual(res0_again["skipped_existing_count"], 1)

        # 3. After promotion -> next day decision flips from hold_zero to publish (recommended_count=1)
        res1 = run_daily_decisions_all_platforms(
            self.db, decision_date="2026-12-18", platforms=["douyin"]
        )
        d1 = res1["decisions"][0]
        self.assertEqual(d1["decision_action"], "publish")
        self.assertEqual(d1["recommended_count"], 1)

        # 4. Human sign-off does not tamper with immutable input snapshots
        signed = update_decision_status(self.db, decision_id=d1["decision_id"], status="approved")
        self.assertEqual(signed["status"], "approved")
        dec_repo = DecisionRepo(self.db)
        for sha in d1["input_snapshot_hashes"].values():
            self.assertTrue(dec_repo.verify_input_snapshot(sha, strict=True).ok)

    def test_create_experiment_validation_and_routes(self) -> None:
        # Underpowered min_sample_per_arm < 3 rejected
        with self.assertRaises(ValueError):
            create_controlled_experiment(
                self.db,
                name="Too Small",
                platform="douyin",
                variable_name="hook",
                min_sample_per_arm=2,
            )

        async def _run() -> None:
            app = web.Application()
            app[growth_routes.GROWTH_DB_KEY] = self.db
            app[growth_routes.GROWTH_BACKUP_ROOT_KEY] = self.tmp_path / "backups"
            app[growth_routes.GROWTH_REPO_ROOT_KEY] = REPO_ROOT
            growth_routes.setup_growth_routes(app)

            # POST /api/growth/opportunities/promote
            r_prom = await growth_routes.post_api_growth_promote_opportunity(
                _json_request(
                    "POST",
                    "/api/growth/opportunities/promote",
                    {
                        "signal_ids": ["sig_s4_001"],
                        "title": "API 晋升测试机会",
                        "target_platform": "wechat_mp",
                        "demand_score": 82,
                        "competition_score": 30,
                    },
                    app=app,
                )
            )
            self.assertEqual(r_prom.status, 201)
            opp_id = json.loads(r_prom.body)["opportunity"]["opportunity_id"]

            # PUT /api/growth/opportunities/{id}/status
            r_ost = await growth_routes.put_api_growth_opportunity_status(
                _json_request(
                    "PUT",
                    f"/api/growth/opportunities/{opp_id}/status",
                    {"status": "approved"},
                    app=app,
                    match_info={"opportunity_id": opp_id},
                )
            )
            self.assertEqual(r_ost.status, 200)
            self.assertEqual(json.loads(r_ost.body)["opportunity"]["status"], "approved")

            # POST /api/growth/actions/generate-decisions
            r_gen = await growth_routes.post_api_growth_generate_decisions(
                _json_request(
                    "POST",
                    "/api/growth/actions/generate-decisions",
                    {"decision_date": "2026-12-17", "platforms": ["wechat_mp"]},
                    app=app,
                )
            )
            self.assertEqual(r_gen.status, 201)
            gen_body = json.loads(r_gen.body)
            self.assertEqual(gen_body["decisions"][0]["decision_action"], "publish")
            dec_id = gen_body["decisions"][0]["decision_id"]

            # PUT /api/growth/decisions/{id}/status
            r_dst = await growth_routes.put_api_growth_decision_status(
                _json_request(
                    "PUT",
                    f"/api/growth/decisions/{dec_id}/status",
                    {"status": "executed"},
                    app=app,
                    match_info={"decision_id": dec_id},
                )
            )
            self.assertEqual(r_dst.status, 200)
            self.assertEqual(json.loads(r_dst.body)["decision"]["status"], "executed")

            # POST /api/growth/experiments
            r_exp = await growth_routes.post_api_growth_create_experiment(
                _json_request(
                    "POST",
                    "/api/growth/experiments",
                    {
                        "name": "公众号标题数字对比测试",
                        "platform": "wechat_mp",
                        "variable_name": "headline_numbers",
                        "primary_metric": "reads",
                        "min_sample_per_arm": 5,
                    },
                    app=app,
                )
            )
            self.assertEqual(r_exp.status, 201)
            self.assertEqual(json.loads(r_exp.body)["experiment"]["platform"], "wechat_mp")

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
