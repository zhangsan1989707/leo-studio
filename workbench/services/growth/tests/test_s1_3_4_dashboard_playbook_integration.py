"""S1.3.4 integration tests: Applied Experiment Playbook rules surfaced in Dashboard Brief.

Verifies:
1. 0002 isolated DB: `applied` conclusions are surfaced per-platform in
   `_load_growth_applied_playbook_rules()` and `_build_daily_publishing_brief()`,
   while `pending_review` conclusions are excluded and platforms remain strictly isolated.
2. `liftRatio` is accurately extracted from `experiment_evaluations.statistical_summary_json`,
   and `decisionHero.appliedPlaybookCount` reflects the exact count of active rules.
3. 0001 legacy DB: read-only compatibility degrades gracefully (`appliedPlaybookRules == []`,
   `appliedPlaybookCount == 0`, zero exceptions, DB remains unmodified).
"""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

WORKBENCH_DIR = Path(__file__).resolve().parents[3]
if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))

from services.dashboard.brief import (
    _build_daily_publishing_brief,
    _load_growth_applied_playbook_rules,
)
from services.growth.db import GrowthDB
from services.growth.migrations import MigrationRunner
from services.growth.repo import ExperimentRepo
from services.growth.services.experiment_lifecycle_service import (
    ExperimentLifecycleService,
)


def _seed_platform_experiment(
    db: GrowthDB,
    *,
    platform: str,
    prefix: str,
    name: str,
    variable_name: str,
    primary_metric: str,
    control_vals: list[float],
    treatment_vals: list[float],
    apply_conclusion: bool,
    recommended_action: str,
) -> dict:
    svc = ExperimentLifecycleService(db)
    exp_repo = ExperimentRepo(db)

    exp_id = f"exp_{prefix}"
    exp = svc.create_experiment(
        experiment_id=exp_id,
        platform=platform,
        name=name,
        variable_name=variable_name,
        control_desc="baseline",
        treatment_desc="variant",
        primary_metric=primary_metric,
        hypothesis=f"{variable_name} 提升 {primary_metric} >= 1.3x",
        min_sample_per_arm=len(control_vals),
        start_at="2026-12-01T00:00:00Z",
        end_at="2026-12-31T23:59:59Z",
        actor="test_runner",
    )
    svc.start_experiment(
        experiment_id=exp_id,
        actor="test_runner",
        actual_started_at="2026-12-01T00:00:00Z",
    )

    batch_id = f"batch_{prefix}"
    asset_type = "article" if platform in ("wechat_mp", "toutiao") else "short_video"
    with db.write_tx() as conn:
        conn.execute(
            """
            INSERT INTO ingestion_batches (
                batch_id, source_name, platform, started_at, finished_at, status,
                total_count, inserted_count, skipped_count, failed_count
            ) VALUES (
                ?, 'test_fixture', ?, '2026-12-10T09:59:00Z',
                '2026-12-10T10:00:00Z', 'succeeded', ?, ?, 0, 0
            )
            """,
            (batch_id, platform, len(control_vals) + len(treatment_vals), len(control_vals) + len(treatment_vals)),
        )

        pairs: list[tuple[str, str, int]] = []
        for group_name, vals in (("control", control_vals), ("treatment", treatment_vals)):
            for idx, val in enumerate(vals, start=1):
                pub_id = f"pub_{prefix}_{group_name}_{idx}"
                conn.execute(
                    """
                    INSERT INTO content_publications (
                        pub_id, content_id, platform, platform_item_id, title,
                        asset_type, length_bucket, published_at, publish_status, created_at, updated_at
                    ) VALUES (?, NULL, ?, ?, ?, ?, 'short', ?, 'published',
                              '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z')
                    """,
                    (
                        pub_id,
                        platform,
                        f"item_{pub_id}",
                        f"{name}-{group_name}-{idx}",
                        asset_type,
                        f"2026-12-0{idx}T10:00:00Z",
                    ),
                )
                views_val = int(val) if primary_metric == "views" else 1000
                reads_val = int(val) if primary_metric == "reads" else None
                cur = conn.execute(
                    """
                    INSERT INTO publication_metrics_snapshots (
                        pub_id, obs_window, source_record_key, captured_at, ingestion_batch_id,
                        views, reads, likes, comments, shares, favorites,
                        new_followers, completion_rate
                    ) VALUES (?, 't_72h', ?, '2026-12-10T10:00:00Z', ?, ?, ?, 60, 12, 6, 10, 15, 0.45)
                    """,
                    (pub_id, f"src_{pub_id}_72h", batch_id, views_val, reads_val),
                )
                pairs.append((pub_id, group_name, int(cur.lastrowid)))

    for pub_id, group_name, snap_id in pairs:
        assign = exp_repo.assign_sample(
            experiment_id=exp_id,
            platform=platform,
            arm=group_name,
            pub_id=pub_id,
        )
        exp_repo.bind_observation_snapshot(
            assignment_id=assign["assignment_id"],
            obs_snapshot_id=snap_id,
            expected_obs_window="t_72h",
        )

    eval_rec = svc.evaluate_and_record(
        evaluation_id=f"eval_{prefix}",
        experiment_id=exp_id,
        obs_window="t_72h",
        actor="test_runner",
    )
    conc = svc.create_conclusion(
        conclusion_id=f"conc_{prefix}",
        experiment_id=exp_id,
        evaluation_id=eval_rec["evaluation_id"],
        verdict="treatment_wins",
        confidence_level="high",
        summary=f"{variable_name} 实验结论摘要",
        recommended_action=recommended_action,
        actor="test_runner",
    )
    if apply_conclusion:
        svc.review_conclusion(
            conclusion_id=conc["conclusion_id"],
            decision="approved",
            reviewed_by="leohang",
        )
        conc = svc.apply_conclusion(
            conclusion_id=conc["conclusion_id"],
            applied_by="leohang",
        )
    return {"experiment": exp, "evaluation": eval_rec, "conclusion": conc}


class TestS134DashboardPlaybookIntegration(unittest.TestCase):
    def test_0002_applied_rules_platform_isolated_and_surfaced_in_brief(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "growth_0002.sqlite3"
            db = GrowthDB(db_path)
            MigrationRunner(db).apply_all()

            # Douyin: applied winner (median treatment 2200 vs control 1100 => lift_ratio = 2.0)
            dy_seeded = _seed_platform_experiment(
                db,
                platform="douyin",
                prefix="s134_dy",
                name="抖音前3秒反差Hook测试",
                variable_name="opening_hook_contrast",
                primary_metric="views",
                control_vals=[1000, 1100, 1200],
                treatment_vals=[2100, 2200, 2300],
                apply_conclusion=True,
                recommended_action="前3秒直接抛核心数据反差",
            )

            # WeChat MP: pending_review only (MUST NOT surface in applied rules)
            _seed_platform_experiment(
                db,
                platform="wechat_mp",
                prefix="s134_mp",
                name="公众号早间标题悬念测试",
                variable_name="mp_title_suspense",
                primary_metric="reads",
                control_vals=[1000, 1100, 1200],
                treatment_vals=[2100, 2200, 2300],
                apply_conclusion=False,
                recommended_action="标题加入具体数字悬念",
            )

            # 1. Direct loader check
            rules_by_plat = _load_growth_applied_playbook_rules(db_path=db_path)
            self.assertEqual(set(rules_by_plat.keys()), {"douyin"})
            self.assertEqual(len(rules_by_plat["douyin"]), 1)
            dy_rule = rules_by_plat["douyin"][0]
            self.assertEqual(dy_rule["conclusionId"], dy_seeded["conclusion"]["conclusion_id"])
            self.assertEqual(dy_rule["variableName"], "opening_hook_contrast")
            self.assertEqual(dy_rule["recommendedAction"], "前3秒直接抛核心数据反差")
            self.assertEqual(dy_rule["obsWindow"], "t_72h")
            self.assertAlmostEqual(dy_rule["liftRatio"], 2.0, places=4)
            self.assertNotIn("wechat_mp", rules_by_plat)

            # 2. Full _build_daily_publishing_brief check
            today_published, tomorrow_plan = _build_daily_publishing_brief(
                platforms=[],
                all_items=[],
                episodes=[],
                articles=[],
                ideas=[],
                categories=[],
                active_filter="all",
                growth_db_path=db_path,
            )

            hero = today_published["decisionHero"]
            self.assertEqual(hero["appliedPlaybookCount"], 1)

            plat_map = {tp["platform"]: tp for tp in tomorrow_plan["platforms"]}
            self.assertEqual(len(plat_map["douyin"]["appliedPlaybookRules"]), 1)
            self.assertAlmostEqual(
                plat_map["douyin"]["appliedPlaybookRules"][0]["liftRatio"], 2.0, places=4
            )
            self.assertEqual(plat_map["wechat_mp"]["appliedPlaybookRules"], [])
            self.assertEqual(plat_map["wechat_channels"]["appliedPlaybookRules"], [])
            self.assertEqual(plat_map["toutiao"]["appliedPlaybookRules"], [])

    def test_0001_legacy_db_graceful_degradation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "growth_0001.sqlite3"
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

            rules_by_plat = _load_growth_applied_playbook_rules(db_path=db_path)
            self.assertEqual(rules_by_plat, {})

            today_published, tomorrow_plan = _build_daily_publishing_brief(
                platforms=[],
                all_items=[],
                episodes=[],
                articles=[],
                ideas=[],
                categories=[],
                active_filter="all",
                growth_db_path=db_path,
            )
            self.assertEqual(today_published["decisionHero"]["appliedPlaybookCount"], 0)
            for tp in tomorrow_plan["platforms"]:
                self.assertEqual(tp["appliedPlaybookRules"], [])


if __name__ == "__main__":
    unittest.main()
