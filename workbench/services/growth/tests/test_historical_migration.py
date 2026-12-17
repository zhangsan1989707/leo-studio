"""Unit tests for historical data cleaning & idempotent migration (S1.3)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from workbench.services.growth.db import GrowthDB
from workbench.services.growth.migrations import MigrationRunner
from workbench.services.growth.services import (
    LocalAsset,
    match_publication_to_local,
    migrate_historical_data,
    normalize_title,
)


class TestHistoricalMigration(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="growth_test_hist_")
        self.root = Path(self._tmpdir.name)
        self.db_path = self.root / "test_growth.sqlite3"
        self.db = GrowthDB(self.db_path)
        MigrationRunner(self.db).apply_all()

        # Create mock local assets (including _archived and _legacy)
        (self.root / "episodes" / "ep-top").mkdir(parents=True)
        (self.root / "episodes" / "ep-top" / "script.json").write_text(
            json.dumps({"title": "为什么你总觉得朋友比你受欢迎？", "durationSec": 45}, ensure_ascii=False),
            encoding="utf-8",
        )
        (self.root / "episodes" / "_archived" / "ep-old").mkdir(parents=True)
        (self.root / "episodes" / "_archived" / "ep-old" / "script.json").write_text(
            json.dumps({"title": "万星神器让AI自动整理桌面文件", "durationSec": 55}, ensure_ascii=False),
            encoding="utf-8",
        )
        (self.root / "articles" / "_legacy" / "2026-08").mkdir(parents=True)
        (self.root / "articles" / "_legacy" / "2026-08" / "old.md").write_text(
            "# 账单砍半！Gemini 4免费12小时缓存实测（附配置）\n正文内容...",
            encoding="utf-8",
        )

        # Create mock 2-day snapshots (12-16 and 12-17)
        snap_dir = self.root / "out" / "analytics" / "snapshots"
        snap_dir.mkdir(parents=True)
        (snap_dir / "2026-12-16.json").write_text(
            json.dumps({
                "updatedAt": "2026-12-16 21:00:00",
                "liveCache": {
                    "douyin": {
                        "account": {"followers": 178, "source": "douyin_creator_browser", "awemeCount": 2},
                        "items": [
                            {
                                "id": "dy_1",
                                "externalId": "1",
                                "title": "万星神器让AI自动整理桌面文件",
                                "publishedAt": "2026-12-15 10:00",
                                "updatedAt": "2026-12-16 21:00:00",
                                "views": 1000,
                                "likes": 0,
                                "followersGain": 0,
                                "completionRate": 12.5,
                            },
                            {
                                # Shares "万星神器" 4-gram ONLY -> must NOT false-match ep-old!
                                "id": "dy_2",
                                "externalId": "2",
                                "title": "6.1万星神器！完全不同的开源数据库项目",
                                "publishedAt": "2026-12-15 11:00",
                                "updatedAt": "2026-12-16 21:00:00",
                                "views": 500,
                                "likes": 10,
                                "followersGain": None,
                                "completionRate": 8.0,
                            },
                        ],
                    },
                    "wechat_channels": {
                        "account": {"followers": 117, "totalPublished": 2},
                        "items": [
                            {
                                "id": "wx_keep",
                                "externalId": "keep",
                                "title": "为什么你总觉得朋友比你受欢迎？",
                                "publishedAt": "2026-12-16 12:00",
                                "updatedAt": "2026-12-16 21:00:00",
                                "views": 200,
                                "likes": 5,
                            },
                            {
                                "id": "wx_gone",
                                "externalId": "gone",
                                "title": "早期开源视频",
                                "publishedAt": "2026-07-01 12:00",
                                "updatedAt": "2026-12-16 21:00:00",
                                "views": 300,
                                "likes": 0,
                            },
                        ],
                    },
                    "wechat_mp": {
                        "account": {"followers": 352, "followersGain": 0, "yesterdayViews": 202},
                        "items": [
                            {
                                "id": "mp_1",
                                "externalId": "m1",
                                "title": "账单砍半！Gemini 4免费12小时缓存实测（附配置）",
                                "publishedAt": "2026-12-16 20:00",
                                "updatedAt": "2026-12-16 21:00:00",
                                "views": 112,
                                "likes": 0,
                            }
                        ],
                    },
                },
            }, ensure_ascii=False),
            encoding="utf-8",
        )
        (snap_dir / "2026-12-17.json").write_text(
            json.dumps({
                "updatedAt": "2026-12-17 12:00:00",
                "liveCache": {
                    "wechat_channels": {
                        "account": {"followers": 117, "totalPublished": 1},
                        "items": [
                            {
                                "id": "wx_keep",
                                "externalId": "keep",
                                "title": "为什么你总觉得朋友比你受欢迎？",
                                "publishedAt": "2026-12-16 12:00",
                                "updatedAt": "2026-12-17 12:00:00",
                                "views": 280,
                                "likes": 8,
                            }
                        ],
                    }
                },
            }, ensure_ascii=False),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_no_4gram_false_match_and_idempotent_migration(self) -> None:
        rep1 = migrate_historical_data(self.db, self.root)
        self.assertEqual(rep1.local_assets_scanned, 3)
        self.assertEqual(rep1.metric_snapshots_inserted, 6)
        self.assertEqual(rep1.metric_snapshots_skipped, 0)
        self.assertEqual(rep1.metric_snapshots_failed, 0)
        self.assertEqual(rep1.unresolved_wechat_channels_diff_ids, ["wx_gone"])

        with self.db.read_conn() as conn:
            # dy_1 matched archived ep-old; dy_2 did NOT false-match on "万星神器"
            dy1 = conn.execute("SELECT content_id, match_confidence FROM content_publications WHERE pub_id='dy_1'").fetchone()
            dy2 = conn.execute("SELECT content_id, match_confidence FROM content_publications WHERE pub_id='dy_2'").fetchone()
            mp1 = conn.execute("SELECT content_id, match_confidence FROM content_publications WHERE pub_id='mp_1'").fetchone()
            wx_gone = conn.execute("SELECT publish_status FROM content_publications WHERE pub_id='wx_gone'").fetchone()

            self.assertEqual(dy1["content_id"], "ep_arch:ep-old")
            self.assertEqual(dy1["match_confidence"], "exact")
            self.assertIsNone(dy2["content_id"])
            self.assertEqual(dy2["match_confidence"], "unmatched")
            self.assertEqual(mp1["match_confidence"], "exact")
            self.assertEqual(wx_gone["publish_status"], "unknown")

            # Verify percentage normalization & NULL vs 0
            s_dy1 = conn.execute(
                "SELECT views, reads, likes, new_followers, completion_rate FROM publication_metrics_snapshots WHERE pub_id='dy_1'"
            ).fetchone()
            self.assertEqual(s_dy1["views"], 1000)
            self.assertIsNone(s_dy1["reads"])
            self.assertEqual(s_dy1["likes"], 0)
            self.assertEqual(s_dy1["new_followers"], 0)
            self.assertAlmostEqual(s_dy1["completion_rate"], 0.125, places=6)

            s_dy2 = conn.execute(
                "SELECT new_followers FROM publication_metrics_snapshots WHERE pub_id='dy_2'"
            ).fetchone()
            self.assertIsNone(s_dy2["new_followers"])

            # Verify douyin fan index 178 is NOT stored as total_followers
            acct_dy = conn.execute(
                "SELECT total_followers FROM account_daily_snapshots WHERE platform='douyin' AND snapshot_date='2026-12-16'"
            ).fetchone()
            self.assertIsNone(acct_dy["total_followers"])

        # Re-run must be 100% idempotent (0 inserted, 6 skipped, 0 failed)
        rep2 = migrate_historical_data(self.db, self.root)
        self.assertEqual(rep2.metric_snapshots_inserted, 0)
        self.assertEqual(rep2.metric_snapshots_skipped, 6)
        self.assertEqual(rep2.metric_snapshots_failed, 0)


if __name__ == "__main__":
    unittest.main()
