"""S1.3.6 Dashboard 待评估实验提醒与准入一致性专项测试。

覆盖核心场景：
1. 0002 口径一致性：达标运行中实验同时出现在 `_load_growth_ready_to_evaluate_experiments`、
   `_build_daily_publishing_brief` 的 `decisionHero` 与 `auto_bind_experiment_snapshots()` 中。
2. 非法绑定排除（fail-closed）：早于实验启动时间的快照、非 UTC 最新快照、以及 UTC 最新快照主指标为 NULL
   均不得计入有效样本，不得回退旧快照。
3. 正式评估移除：完成正式评估（`is_interim=False`）后自动从待评估列表移除；中期评估（`is_interim=True`）不移除。
4. 平台隔离：`active_filter` 严格隔离不同平台的待评估实验。
5. 0001 兼容库与缺失库静默降级返回 `[]` 且不写库。
"""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path
from typing import Optional

from workbench.services.dashboard.brief import (
    _build_daily_publishing_brief,
    _load_growth_ready_to_evaluate_experiments,
)
from workbench.services.growth.db import GrowthDB
from workbench.services.growth.migrations import MigrationRunner
from workbench.services.growth.repo import ExperimentRepo
from workbench.services.growth.services.closed_loop import auto_bind_experiment_snapshots
from workbench.services.growth.services.experiment_lifecycle_service import (
    ExperimentLifecycleService,
)

SQL_0001 = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "sql"
    / "0001_initial_growth_schema.sql"
)


class TestS136DashboardReadyToEvaluate(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_path = self.tmp_dir / "growth_0002.sqlite3"
        self.db = GrowthDB(self.db_path)
        MigrationRunner(self.db).apply_all()
        self.svc = ExperimentLifecycleService(self.db)
        self.repo = ExperimentRepo(self.db)
        self._batch_seeded = False
        self._snap_seq = 0

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _ensure_batch(self, conn: sqlite3.Connection) -> None:
        if self._batch_seeded:
            return
        conn.execute(
            """
            INSERT OR IGNORE INTO ingestion_batches (
                batch_id, source_name, platform, started_at, finished_at, status,
                total_count, inserted_count, skipped_count, failed_count
            ) VALUES (
                'batch_s136', 'test', 'douyin', '2026-12-10T00:00:00Z',
                '2026-12-18T12:00:00Z', 'succeeded', 30, 30, 0, 0
            )
            """
        )
        self._batch_seeded = True

    def _seed_pub_and_snap(
        self,
        conn: sqlite3.Connection,
        *,
        pub_id: str,
        platform: str,
        captured_at: str,
        views: Optional[int],
        obs_window: str = "t_72h",
    ) -> int:
        self._ensure_batch(conn)
        self._snap_seq += 1
        conn.execute(
            """
            INSERT OR IGNORE INTO content_publications (
                pub_id, content_id, platform, platform_item_id, title,
                asset_type, length_bucket, published_at, publish_status, created_at, updated_at
            ) VALUES (?, NULL, ?, ?, ?, 'short_video', 'short', '2026-12-15T00:00:00Z',
                      'published', '2026-12-15T00:00:00Z', '2026-12-15T00:00:00Z')
            """,
            (pub_id, platform, f"item_{pub_id}", f"Title {pub_id}"),
        )
        cur = conn.execute(
            """
            INSERT INTO publication_metrics_snapshots (
                pub_id, obs_window, source_record_key, captured_at, ingestion_batch_id,
                views, reads, likes, comments, shares, favorites, new_followers, completion_rate
            ) VALUES (?, ?, ?, ?, 'batch_s136', ?, NULL, 40, 8, 4, 6, 10, 0.4)
            """,
            (pub_id, obs_window, f"src_{pub_id}_{self._snap_seq}", captured_at, views),
        )
        return int(cur.lastrowid)

    def _seed_qualified_experiment(
        self,
        exp_id: str,
        name: str,
        platform: str = "douyin",
        min_sample: int = 3,
        variable_name: str = "前3秒钩子",
    ) -> str:
        self.svc.create_experiment(
            experiment_id=exp_id,
            platform=platform,
            name=name,
            variable_name=variable_name,
            control_desc="旧钩子",
            treatment_desc="新钩子",
            primary_metric="views",
            hypothesis="新钩子提升播放量 >= 1.3x",
            min_sample_per_arm=min_sample,
            start_at="2026-12-15T00:00:00Z",
            end_at="2026-12-31T23:59:59Z",
            actor="test_s136",
        )
        self.svc.start_experiment(
            experiment_id=exp_id,
            actor="test_s136",
            actual_started_at="2026-12-15T00:00:00Z",
        )
        with self.db.write_tx() as conn:
            ctrl_snaps = [
                (
                    f"{exp_id}_c{i}",
                    self._seed_pub_and_snap(
                        conn,
                        pub_id=f"{exp_id}_c{i}",
                        platform=platform,
                        captured_at="2026-12-16T08:00:00Z",
                        views=1000 + i * 100,
                    ),
                )
                for i in range(min_sample)
            ]
            trt_snaps = [
                (
                    f"{exp_id}_t{i}",
                    self._seed_pub_and_snap(
                        conn,
                        pub_id=f"{exp_id}_t{i}",
                        platform=platform,
                        captured_at="2026-12-16T08:00:00Z",
                        views=1600 + i * 100,
                    ),
                )
                for i in range(min_sample)
            ]
        for pub_id, snap_id in ctrl_snaps:
            asgn = self.repo.assign_sample(
                experiment_id=exp_id,
                platform=platform,
                arm="control",
                pub_id=pub_id,
                assignment_status="published",
            )
            self.repo.bind_observation_snapshot(
                assignment_id=int(asgn["assignment_id"]),
                obs_snapshot_id=snap_id,
                expected_obs_window="t_72h",
            )
        for pub_id, snap_id in trt_snaps:
            asgn = self.repo.assign_sample(
                experiment_id=exp_id,
                platform=platform,
                arm="treatment",
                pub_id=pub_id,
                assignment_status="published",
            )
            self.repo.bind_observation_snapshot(
                assignment_id=int(asgn["assignment_id"]),
                obs_snapshot_id=snap_id,
                expected_obs_window="t_72h",
            )
        return exp_id

    def test_0002_parity_and_brief_decision_hero(self) -> None:
        exp_id = self._seed_qualified_experiment("exp_s136_dy", "抖音3秒钩子对比", platform="douyin", min_sample=3)

        auto_res = auto_bind_experiment_snapshots(self.db, obs_window="t_72h", actor="test_s136")
        auto_ready_ids = [x["experiment_id"] for x in auto_res["ready_to_evaluate"]]
        self.assertEqual(auto_ready_ids, [exp_id])

        dash_ready = _load_growth_ready_to_evaluate_experiments(
            db_path=self.db_path,
            obs_window="t_72h",
            active_filter="all",
        )
        self.assertEqual(len(dash_ready), 1)
        item = dash_ready[0]
        self.assertEqual(item["experimentId"], exp_id)
        self.assertEqual(item["platform"], "douyin")
        self.assertEqual(item["platformName"], "抖音")
        self.assertEqual(item["controlValidN"], 3)
        self.assertEqual(item["treatmentValidN"], 3)
        self.assertEqual(item["minSamplePerArm"], 3)

        platforms = [
            {"id": "douyin", "shortName": "抖音", "color": "#5ac8fa"},
            {"id": "wechat_channels", "shortName": "视频号", "color": "#34c78a"},
        ]
        today_pub, _ = _build_daily_publishing_brief(
            platforms=platforms,
            all_items=[],
            episodes=[],
            articles=[],
            ideas=[],
            categories=[],
            active_filter="all",
            growth_db_path=self.db_path,
        )
        hero = today_pub["decisionHero"]
        self.assertEqual(hero["readyToEvaluateCount"], 1)
        self.assertEqual(hero["readyToEvaluateExperiments"][0]["experimentId"], exp_id)
        self.assertIn("待正式评估", hero["systemSummary"])

    def test_ineligible_bindings_are_excluded_fail_closed(self) -> None:
        # 场景 A：UTC 更晚但主指标为 NULL 的快照到来 -> 禁止回退旧快照，有效样本数降至 < min_sample
        exp_id = self._seed_qualified_experiment("exp_s136_null", "最新NULL排除测试", platform="douyin", min_sample=3, variable_name="var_null")
        with self.db.write_tx() as conn:
            self._seed_pub_and_snap(
                conn,
                pub_id=f"{exp_id}_t0",
                platform="douyin",
                captured_at="2026-12-17T08:00:00Z",
                views=None,
            )
        self.assertEqual(_load_growth_ready_to_evaluate_experiments(db_path=self.db_path), [])

        # 场景 B：绑定了早于实验启动时间的历史快照 -> fail-closed 排除
        exp_id2 = self._seed_qualified_experiment("exp_s136_prestart", "历史早于启动时间测试", platform="douyin", min_sample=3, variable_name="var_prestart")
        with self.db.write_tx() as conn:
            old_snap = self._seed_pub_and_snap(
                conn,
                pub_id=f"{exp_id2}_c0",
                platform="douyin",
                captured_at="2026-12-14T23:59:59Z",
                views=999,
            )
            conn.execute(
                "UPDATE experiment_assignments SET obs_snapshot_id = ? WHERE experiment_id = ? AND pub_id = ?",
                (old_snap, exp_id2, f"{exp_id2}_c0"),
            )
            conn.execute(
                "DELETE FROM publication_metrics_snapshots WHERE pub_id = ? AND snapshot_id != ?",
                (f"{exp_id2}_c0", old_snap),
            )
        self.assertEqual(_load_growth_ready_to_evaluate_experiments(db_path=self.db_path), [])

        # 场景 C：绑定了非 UTC 最新快照（+08:00 10:00 == 02:00Z，已有 03:00Z 新快照） -> fail-closed 排除
        exp_id3 = self._seed_qualified_experiment("exp_s136_stale", "非UTC最新快照排除测试", platform="douyin", min_sample=3, variable_name="var_stale")
        with self.db.write_tx() as conn:
            self._seed_pub_and_snap(
                conn,
                pub_id=f"{exp_id3}_c0",
                platform="douyin",
                captured_at="2026-12-16T09:00:00Z",
                views=1234,
            )
        self.assertEqual(_load_growth_ready_to_evaluate_experiments(db_path=self.db_path), [])

    def test_formal_evaluation_removes_from_ready_list_but_interim_keeps_it(self) -> None:
        exp_id = self._seed_qualified_experiment("exp_s136_eval", "正式评估移除测试", platform="douyin", min_sample=3)

        # 中期评估（is_interim=True）后仍应保留在待正式评估列表中
        self.svc.evaluate_and_record(
            evaluation_id="eval_s136_interim",
            experiment_id=exp_id,
            obs_window="t_72h",
            is_interim=True,
            actor="test_s136",
        )
        still_ready = _load_growth_ready_to_evaluate_experiments(db_path=self.db_path)
        self.assertEqual([x["experimentId"] for x in still_ready], [exp_id])

        # 正式评估（is_interim=False）后自动移除
        self.svc.evaluate_and_record(
            evaluation_id="eval_s136_formal",
            experiment_id=exp_id,
            obs_window="t_72h",
            is_interim=False,
            actor="test_s136",
        )
        after_formal = _load_growth_ready_to_evaluate_experiments(db_path=self.db_path)
        self.assertEqual(after_formal, [])

    def test_active_filter_platform_isolation(self) -> None:
        dy_exp = self._seed_qualified_experiment("exp_s136_p_dy", "抖音实验", platform="douyin", min_sample=3)
        wx_exp = self._seed_qualified_experiment("exp_s136_p_wx", "视频号实验", platform="wechat_channels", min_sample=3)

        all_ready = _load_growth_ready_to_evaluate_experiments(db_path=self.db_path, active_filter="all")
        self.assertEqual({x["experimentId"] for x in all_ready}, {dy_exp, wx_exp})

        dy_only = _load_growth_ready_to_evaluate_experiments(db_path=self.db_path, active_filter="douyin")
        self.assertEqual([x["experimentId"] for x in dy_only], [dy_exp])

        wx_only = _load_growth_ready_to_evaluate_experiments(db_path=self.db_path, active_filter="wechat_channels")
        self.assertEqual([x["experimentId"] for x in wx_only], [wx_exp])

    def test_legacy_0001_and_missing_db_graceful_degradation(self) -> None:
        # 缺失库
        missing_path = self.tmp_dir / "does_not_exist.sqlite3"
        self.assertEqual(_load_growth_ready_to_evaluate_experiments(db_path=missing_path), [])
        self.assertFalse(missing_path.exists())

        # 0001 兼容库（无 experiment_evaluations 表）
        legacy_db = self.tmp_dir / "growth_0001.sqlite3"
        conn = sqlite3.connect(str(legacy_db))
        conn.executescript(SQL_0001.read_text(encoding="utf-8"))
        conn.commit()
        conn.close()
        mtime_before = legacy_db.stat().st_mtime_ns
        self.assertEqual(_load_growth_ready_to_evaluate_experiments(db_path=legacy_db), [])
        self.assertEqual(legacy_db.stat().st_mtime_ns, mtime_before)


if __name__ == "__main__":
    unittest.main()
