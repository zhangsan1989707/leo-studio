"""头条号发布生命周期（scheduled 状态）、长文/微头条配额拆分与线上同步转正回归测试。

覆盖 7 个防回归场景：
1. 今天定时、尚未到点 -> 不计实发
2. 明天定时 -> 不计今天实发
3. 微头条已发布 -> 不占长文配额（保留动态展示与阅读/互动数据）
4. 长文已发布 -> 占用 1 篇
5. 长文定时后真正发布 -> 同步后才计入实发（定时时间已过但无线上记录绝不自动转正）
6. 重复同步 -> 幂等，不重复计数
7. 定时文章取消 -> 清除 scheduledAtBjt，不再显示为有效定时
"""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
WORKBENCH_DIR = REPO_ROOT / "workbench"
if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))

from workbench.routes.toutiao import apply_toutiao_meta_patch
from workbench.services.dashboard import brief as brief_mod
from workbench.services.dashboard import sync as sync_mod
from workbench.services.dashboard.store import BJT_TZ


def _mock_platforms() -> list[dict[str, Any]]:
    return [
        {"id": "toutiao", "name": "头条号", "shortName": "头条", "color": "#ef4444"},
    ]


def _mock_decisions(today_bjt: str) -> dict[str, dict[str, Any]]:
    return {
        "toutiao": {
            "decisionId": "dec_tt_test",
            "decisionDate": today_bjt,
            "recommendedCount": 1,
            "decisionAction": "publish",
            "decisionStatus": "approved",
            "rationaleSummary": "测试用头条决策：每日长文上限 1 篇",
            "hardMax": 1,
            "softTargetMin": 0,
            "globalDailyMax": 4,
            "allowZeroPublish": True,
            "enabled": True,
            "decisionSource": "growth_os",
        }
    }


def _make_tt_article(
    slug: str,
    title: str,
    *,
    status: str = "draft",
    content_type: str = "article",
    scheduled_at_bjt: str = "",
    published_at_bjt: str = "",
    platform_item_id: str = "",
    schedule_date_bjt: str = "",
    schedule_slot_bjt: str = "",
) -> dict[str, Any]:
    return {
        "slug": slug,
        "title": title,
        "track": "ai_consumer_hardware",
        "tier": "S",
        "score": 96,
        "scheduleDateBjt": schedule_date_bjt,
        "scheduleSlotBjt": schedule_slot_bjt,
        "hasBundle": True,
        "coverUrl": None,
        "meta": {
            "status": status,
            "contentType": content_type,
            "claimOriginal": True,
            "claimExclusive": True,
            "aiDisclosed": False,
            "activityName": "",
            "seriesTag": "",
            "scheduledAtBjt": scheduled_at_bjt,
            "publishedAtBjt": published_at_bjt,
            "platformItemId": platform_item_id,
            "boostPackUsed": 0,
            "notes": "",
            "metrics": {},
        },
    }


class TestToutiaoLifecycleAndQuota(unittest.TestCase):
    def setUp(self) -> None:
        self.fixed_now_bjt = datetime(2026, 12, 19, 14, 0, tzinfo=BJT_TZ)
        self.today_bjt = "2026-12-19"
        self.tomorrow_bjt = "2026-12-20"

    def _run_brief(
        self,
        *,
        tt_articles: list[dict[str, Any]],
        tt_live_items: list[dict[str, Any]] | None = None,
        ws_meta: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        ws_meta_obj = ws_meta if ws_meta is not None else {"toutiao": {}, "dismissedRecommendations": []}
        live_cache = {
            "toutiao": {
                "items": tt_live_items or [],
                "account": {},
                "syncedAt": "2026-12-19 14:00",
                "mode": "browser",
            }
        }
        with patch.object(sync_mod, "list_toutiao_articles_for_dashboard", return_value=tt_articles):
            all_items = sync_mod._collect_unified_items(ws_meta_obj, [], [], live_cache, {})

        class _FixedDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                if tz is not None:
                    return self_now.astimezone(tz)
                return self_now.replace(tzinfo=None)

        self_now = self.fixed_now_bjt
        with (
            patch.object(brief_mod, "datetime", _FixedDateTime),
            patch.object(brief_mod, "list_schedules", return_value=[]),
            patch.object(brief_mod, "load_workspace_meta", return_value=ws_meta_obj),
            patch.object(brief_mod, "list_toutiao_articles_for_dashboard", return_value=tt_articles),
            patch.object(brief_mod, "_load_growth_daily_decisions", return_value=_mock_decisions(self.today_bjt)),
            patch.object(
                brief_mod,
                "_load_growth_opportunities_summary",
                return_value={"qualifiedCount": 0, "topTitles": [], "topScoreByPlatform": {}, "dataStatus": "ok", "errorMessage": ""},
            ),
            patch.object(brief_mod, "_load_growth_applied_playbook_rules", return_value={}),
            patch.object(brief_mod, "_load_growth_ready_to_evaluate_experiments", return_value=[]),
            patch.object(
                brief_mod,
                "build_s15_tomorrow_intelligence",
                return_value={
                    "todayDateBjt": self.today_bjt,
                    "tomorrowDateBjt": self.tomorrow_bjt,
                    "todayDecisions": {},
                    "tomorrowDecisions": {},
                    "todayDecisionMissingCount": 0,
                    "tomorrowDecisionMissingCount": 0,
                    "tomorrowDecisionStatusLabel": "",
                    "layers": {},
                    "hotCacheHealth": {},
                    "inventoryAuditSummary": {},
                },
            ),
        ):
            return brief_mod._build_daily_publishing_brief(
                platforms=_mock_platforms(),
                all_items=all_items,
                episodes=[],
                articles=[],
                ideas=[],
                categories=[],
                active_filter="toutiao",
            )

    def _tt_summary(self, today_pub: dict[str, Any]) -> dict[str, Any]:
        for row in today_pub["platformSummary"]:
            if row["platform"] == "toutiao":
                return row
        self.fail("platformSummary missing toutiao")

    # 场景 1：今天定时、尚未到点 -> 不计实发
    def test_01_scheduled_today_not_yet_due_does_not_count_as_published(self) -> None:
        art = _make_tt_article(
            "tt-today-sched",
            "买新机竟装二手内存？明年或超5000万部，买手机盯紧3点",
            status="scheduled",
            scheduled_at_bjt="2026-12-19 20:30 BJT",
            published_at_bjt="",
        )
        today_pub, _ = self._run_brief(tt_articles=[art], tt_live_items=[])
        ps = self._tt_summary(today_pub)
        self.assertEqual(ps["publishedTodayCount"], 0)
        self.assertEqual(ps["scheduledTodayCount"], 1)
        self.assertEqual(ps["status"], "draft_pending")
        self.assertNotEqual(ps["status"], "over_cap")
        self.assertEqual(len(today_pub["items"]), 1)
        self.assertEqual(today_pub["items"][0]["status"], "scheduled")
        self.assertEqual(today_pub["items"][0]["statusLabel"], "今日定时待发")

    # 场景 2：明天定时 -> 不计今天实发
    def test_02_scheduled_tomorrow_does_not_count_today(self) -> None:
        art = _make_tt_article(
            "new-phone-recycled-memory-2027",
            "买新机竟装二手内存？明年或超5000万部，买手机盯紧3点",
            status="scheduled",
            scheduled_at_bjt="2026-12-20 12:30 BJT",
            published_at_bjt="",
            schedule_date_bjt="2026-12-20",
            schedule_slot_bjt="12:30",
        )
        today_pub, _ = self._run_brief(tt_articles=[art], tt_live_items=[])
        ps = self._tt_summary(today_pub)
        self.assertEqual(ps["publishedTodayCount"], 0)
        self.assertEqual(ps["scheduledTodayCount"], 0)
        self.assertEqual(ps["status"], "pending")
        self.assertEqual(today_pub["items"], [])

    # 场景 3：微头条已发布 -> 不占长文配额，仍正常展示在今日发布动态且保留阅读/互动数据
    def test_03_weitoutiao_published_does_not_occupy_article_quota(self) -> None:
        wtt_live = {
            "id": "tt_gid_1884932938850375",
            "externalId": "1884932938850375",
            "platform": "toutiao",
            "title": "谷歌下手真快，才过了一个多月，就把上一代日常模型 Gemini Hydrogen 直接换掉了。",
            "contentType": "weitoutiao",
            "typeDesc": "微头条",
            "statusDesc": "已发布",
            "isGeneratedFromArticle": False,
            "publishedAt": "2026-12-19 00:42",
            "publishedDate": "2026-12-19",
            "views": 198,
            "impressions": 2011,
            "likes": 5,
            "interactions": 7,
            "source": "toutiao_creator_browser",
        }
        today_pub, _ = self._run_brief(tt_articles=[], tt_live_items=[wtt_live])
        ps = self._tt_summary(today_pub)
        self.assertEqual(ps["publishedTodayCount"], 0)
        self.assertEqual(ps["status"], "pending")
        self.assertEqual(len(today_pub["items"]), 1)
        item = today_pub["items"][0]
        self.assertEqual(item["contentType"], "weitoutiao")
        self.assertFalse(item["countsTowardQuota"])
        self.assertEqual(item["statusLabel"], "微头条 · 已发布")
        self.assertEqual(item["views"], 198)
        self.assertEqual(item["likes"], 5)

    # 场景 4：长文已发布 -> 占用 1 篇（即使同日另发微头条也不超上限）
    def test_04_long_article_published_occupies_one_quota_slot(self) -> None:
        wtt_live = {
            "id": "tt_gid_wtt1",
            "externalId": "wtt1",
            "platform": "toutiao",
            "title": "今日微头条快评",
            "contentType": "weitoutiao",
            "typeDesc": "微头条",
            "statusDesc": "已发布",
            "publishedAt": "2026-12-19 00:42",
            "publishedDate": "2026-12-19",
            "views": 198,
            "source": "toutiao_creator_browser",
        }
        art_live = {
            "id": "tt_gid_art1",
            "externalId": "art1",
            "platform": "toutiao",
            "title": "买新机竟装二手内存？明年或超5000万部，买手机盯紧3点",
            "contentType": "article",
            "typeDesc": "文章",
            "statusDesc": "已发布",
            "publishedAt": "2026-12-19 12:30",
            "publishedDate": "2026-12-19",
            "views": 860,
            "source": "toutiao_creator_browser",
        }
        art_local = _make_tt_article(
            "new-phone-recycled-memory-2027",
            "买新机竟装二手内存？明年或超5000万部，买手机盯紧3点",
            status="published",
            published_at_bjt="2026-12-19 12:30 BJT",
            platform_item_id="art1",
        )
        today_pub, _ = self._run_brief(tt_articles=[art_local], tt_live_items=[wtt_live, art_live])
        ps = self._tt_summary(today_pub)
        self.assertEqual(ps["publishedTodayCount"], 1)
        self.assertEqual(ps["status"], "done")
        self.assertEqual(len(today_pub["items"]), 2)

    # 场景 5：长文定时后真正发布 -> 同步后才计入实发；定时时间已过但无线上记录绝不自动转正
    def test_05_scheduled_article_promotes_only_after_online_sync_confirms(self) -> None:
        slug = "new-phone-recycled-memory-2027"
        title = "买新机竟装二手内存？明年或超5000万部，买手机盯紧3点"
        # 定时时间 2026-12-19 12:30 已早于当前时间 14:00，但线上 live 仅有微头条、没有该长文
        ws_meta: dict[str, Any] = {
            "toutiao": {
                slug: {
                    "status": "scheduled",
                    "contentType": "article",
                    "scheduledAtBjt": "2026-12-19 12:30 BJT",
                    "publishedAtBjt": "",
                    "notes": "保留原备注",
                }
            }
        }
        art = _make_tt_article(
            slug,
            title,
            status="scheduled",
            scheduled_at_bjt="2026-12-19 12:30 BJT",
            published_at_bjt="",
        )
        wtt_only = [
            {
                "id": "tt_gid_wtt2",
                "externalId": "wtt2",
                "platform": "toutiao",
                "title": title,  # 即使微头条标题撞车，也不得误转正长文
                "contentType": "weitoutiao",
                "typeDesc": "微头条",
                "statusDesc": "已发布",
                "publishedAt": "2026-12-19 12:35",
                "publishedDate": "2026-12-19",
                "source": "toutiao_creator_browser",
            }
        ]
        # 5a. 定时时间已过但线上无真实长文发布记录 -> 绝不转正、不计实发
        promoted_before = sync_mod.reconcile_toutiao_scheduled_from_live(
            ws_meta, [art], wtt_only, now_bjt_cutoff="2026-12-19 14:15"
        )
        self.assertEqual(promoted_before, [])
        self.assertEqual(ws_meta["toutiao"][slug]["status"], "scheduled")
        self.assertEqual(ws_meta["toutiao"][slug]["publishedAtBjt"], "")

        today_pub_before, _ = self._run_brief(tt_articles=[art], tt_live_items=wtt_only, ws_meta=ws_meta)
        self.assertEqual(self._tt_summary(today_pub_before)["publishedTodayCount"], 0)

        # 5b. 头条线上出现真实已发布长文记录 -> 同步核销自动转正并写入真实发布时间与平台 ID
        live_after = wtt_only + [
            {
                "id": "tt_gid_999001",
                "externalId": "999001",
                "platform": "toutiao",
                "title": title,
                "contentType": "article",
                "typeDesc": "文章",
                "statusDesc": "已发布",
                "publishedAt": "2026-12-19 12:31",
                "publishedDate": "2026-12-19",
                "views": 512,
                "source": "toutiao_creator_browser",
            }
        ]
        promoted_after = sync_mod.reconcile_toutiao_scheduled_from_live(
            ws_meta, [art], live_after, now_bjt_cutoff="2026-12-19 14:15"
        )
        self.assertEqual(len(promoted_after), 1)
        self.assertEqual(ws_meta["toutiao"][slug]["status"], "published")
        self.assertEqual(ws_meta["toutiao"][slug]["publishedAtBjt"], "2026-12-19 12:31 BJT")
        self.assertEqual(ws_meta["toutiao"][slug]["platformItemId"], "999001")
        self.assertEqual(ws_meta["toutiao"][slug]["notes"], "保留原备注")

        art_synced = _make_tt_article(
            slug,
            title,
            status="published",
            scheduled_at_bjt="2026-12-19 12:30 BJT",
            published_at_bjt="2026-12-19 12:31 BJT",
            platform_item_id="999001",
        )
        today_pub_after, _ = self._run_brief(tt_articles=[art_synced], tt_live_items=live_after, ws_meta=ws_meta)
        ps_after = self._tt_summary(today_pub_after)
        self.assertEqual(ps_after["publishedTodayCount"], 1)
        self.assertEqual(ps_after["status"], "done")

    # 场景 6：重复同步 -> 幂等，不重复计数
    def test_06_repeated_sync_is_idempotent_no_double_counting(self) -> None:
        slug = "new-phone-recycled-memory-2027"
        title = "买新机竟装二手内存？明年或超5000万部，买手机盯紧3点"
        ws_meta: dict[str, Any] = {
            "toutiao": {
                slug: {
                    "status": "scheduled",
                    "contentType": "article",
                    "scheduledAtBjt": "2026-12-19 12:30 BJT",
                    "publishedAtBjt": "",
                }
            }
        }
        art = _make_tt_article(slug, title, status="scheduled", scheduled_at_bjt="2026-12-19 12:30 BJT")
        live_items = [
            {
                "id": "tt_gid_999001",
                "externalId": "999001",
                "platform": "toutiao",
                "title": title,
                "contentType": "article",
                "typeDesc": "文章",
                "statusDesc": "已发布",
                "publishedAt": "2026-12-19 12:31",
                "publishedDate": "2026-12-19",
                "views": 640,
                "source": "toutiao_creator_browser",
            }
        ]
        first = sync_mod.reconcile_toutiao_scheduled_from_live(ws_meta, [art], live_items, now_bjt_cutoff="2026-12-19 14:15")
        self.assertEqual(len(first), 1)
        # 第二次重复同步：不再产生变更
        art_after = _make_tt_article(
            slug,
            title,
            status=ws_meta["toutiao"][slug]["status"],
            scheduled_at_bjt=ws_meta["toutiao"][slug]["scheduledAtBjt"],
            published_at_bjt=ws_meta["toutiao"][slug]["publishedAtBjt"],
            platform_item_id=ws_meta["toutiao"][slug]["platformItemId"],
        )
        second = sync_mod.reconcile_toutiao_scheduled_from_live(ws_meta, [art_after], live_items, now_bjt_cutoff="2026-12-19 14:15")
        self.assertEqual(second, [])

        today_pub, _ = self._run_brief(tt_articles=[art_after], tt_live_items=live_items, ws_meta=ws_meta)
        ps = self._tt_summary(today_pub)
        self.assertEqual(ps["publishedTodayCount"], 1)
        self.assertEqual(len(today_pub["items"]), 1)

    # 场景 7：定时文章取消 -> 清除定时时间，不再显示为有效定时
    def test_07_cancelled_scheduled_article_no_longer_active_scheduled(self) -> None:
        cur = {
            "status": "scheduled",
            "contentType": "article",
            "scheduledAtBjt": "2026-12-19 20:30 BJT",
            "publishedAtBjt": "",
            "notes": "",
        }
        updated = apply_toutiao_meta_patch(cur, {"status": "exported"})
        self.assertEqual(updated["status"], "exported")
        self.assertEqual(updated["scheduledAtBjt"], "")
        self.assertEqual(updated["publishedAtBjt"], "")

        art = _make_tt_article(
            "tt-cancelled",
            "已取消定时的测试长文",
            status=updated["status"],
            scheduled_at_bjt=updated["scheduledAtBjt"],
            published_at_bjt=updated["publishedAtBjt"],
        )
        today_pub, _ = self._run_brief(tt_articles=[art], tt_live_items=[])
        ps = self._tt_summary(today_pub)
        self.assertEqual(ps["publishedTodayCount"], 0)
        self.assertEqual(ps["scheduledTodayCount"], 0)
        self.assertEqual(today_pub["items"], [])

    # 额外验证：从误标 published 切回 scheduled 时清除错误 publishedAtBjt
    def test_08_revert_published_to_scheduled_clears_published_at(self) -> None:
        cur = {
            "status": "published",
            "contentType": "article",
            "publishedAtBjt": "2026-12-19 20:36 BJT",
            "scheduledAtBjt": "",
        }
        updated = apply_toutiao_meta_patch(cur, {"status": "scheduled", "scheduledAtBjt": "2026-12-20 12:30 BJT"})
        self.assertEqual(updated["status"], "scheduled")
        self.assertEqual(updated["scheduledAtBjt"], "2026-12-20 12:30 BJT")
        self.assertEqual(updated["publishedAtBjt"], "")


if __name__ == "__main__":
    unittest.main()
