"""全平台（抖音 / 微信视频号 / 微信公众号）定时发布生命周期防回归测试。"""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[4]
WORKBENCH_DIR = ROOT_DIR / "workbench"
for p in (str(ROOT_DIR), str(WORKBENCH_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from routes.articles import apply_article_meta_patch
from routes.episodes import apply_episode_platform_patch
from services.dashboard.brief import _build_daily_publishing_brief
from services.dashboard.sync import (
    _collect_unified_items,
    reconcile_articles_scheduled_from_live,
    reconcile_episodes_scheduled_from_live,
)
from services.dashboard.tomorrow_planner import classify_episode_for_platform

BJT = timezone(timedelta(hours=8))

PLATFORMS = [
    {"id": "douyin", "shortName": "抖音", "color": "#5ac8fa"},
    {"id": "wechat_channels", "shortName": "视频号", "color": "#34c78a"},
    {"id": "wechat_mp", "shortName": "公众号", "color": "#f5c518"},
    {"id": "toutiao", "shortName": "头条", "color": "#ef4444"},
]


def _make_episode(
    slug: str,
    title: str,
    *,
    dy_plat: dict | None = None,
    wx_plat: dict | None = None,
    primary: str = "wechat",
) -> dict:
    return {
        "dirSlug": slug,
        "slug": slug,
        "title": title,
        "contentTrack": "extreme_science",
        "pipeline": "docu",
        "primaryPlatform": primary,
        "targetPlatforms": ["douyin", "wechat"],
        "render": {
            "status": "ready",
            "hasFinal": True,
            "hasCover": True,
            "coverUrl": f"/media/{slug}/cover.png",
            "outBucket": "pending",
            "finalMtime": 0,
        },
        "meta": {
            "platforms": {
                "douyin": dy_plat or {"published": False, "publishedAt": "", "scheduled": False, "scheduledAt": "", "url": ""},
                "wechat": wx_plat or {"published": False, "publishedAt": "", "scheduled": False, "scheduledAt": "", "url": ""},
            },
            "metrics": {"douyin": {}, "wechat": {}},
            "notes": "",
        },
    }


def _make_article(
    slug: str,
    title: str,
    *,
    status: str = "draft",
    scheduled_at_bjt: str = "",
    published_at_bjt: str = "",
) -> dict:
    return {
        "slug": slug,
        "title": title,
        "track": "bigtech_capital",
        "tier": "A",
        "scheduleDateBjt": "",
        "scheduleSlotBjt": "",
        "build": {"hasHtml": True, "hasCover": True, "coverUrl": f"/media/{slug}/cover.png"},
        "meta": {
            "status": status,
            "draftMediaId": "m1",
            "pushedAtBjt": "",
            "scheduledAtBjt": scheduled_at_bjt,
            "publishedAtBjt": published_at_bjt,
            "metrics": {},
        },
    }


class TestAllPlatformsScheduledLifecycle(unittest.TestCase):
    def setUp(self) -> None:
        self.now_bjt = datetime.now(BJT)
        self.today = self.now_bjt.strftime("%Y-%m-%d")
        self.tomorrow = (self.now_bjt + timedelta(days=1)).strftime("%Y-%m-%d")
        self.past_today = (self.now_bjt - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")

    def _run_brief(self, *, episodes=None, articles=None, all_items=None):
        with (
            patch("services.dashboard.brief.list_schedules", return_value=[]),
            patch("services.dashboard.brief.load_workspace_meta", return_value={}),
            patch("services.dashboard.brief.list_toutiao_articles_for_dashboard", return_value=[]),
            patch(
                "services.dashboard.brief._load_growth_daily_decisions",
                return_value={
                    pid: {
                        "decisionId": f"d_{pid}",
                        "decisionDate": self.today,
                        "recommendedCount": 1,
                        "decisionAction": "publish",
                        "decisionStatus": "proposed",
                        "rationaleSummary": "",
                        "hardMax": 1,
                        "softTargetMin": 0,
                        "globalDailyMax": 4,
                        "allowZeroPublish": True,
                        "enabled": True,
                        "decisionSource": "growth_os",
                    }
                    for pid in ("douyin", "wechat_channels", "wechat_mp", "toutiao")
                },
            ),
            patch(
                "services.dashboard.brief._load_growth_opportunities_summary",
                return_value={"qualifiedCount": 0, "topTitles": [], "topScoreByPlatform": {}, "dataStatus": "ok", "errorMessage": ""},
            ),
            patch("services.dashboard.brief._load_growth_applied_playbook_rules", return_value={}),
            patch("services.dashboard.brief._load_growth_ready_to_evaluate_experiments", return_value=[]),
            patch("services.dashboard.brief.build_s15_tomorrow_intelligence", return_value={
                "todayDateBjt": self.today,
                "tomorrowDateBjt": self.tomorrow,
                "todayDecisions": {},
                "tomorrowDecisions": {},
                "todayDecisionMissingCount": 0,
                "tomorrowDecisionMissingCount": 0,
                "tomorrowDecisionStatusLabel": "",
                "layers": {"recommendedPublish": [], "hotOpportunities": [], "contentReserve": []},
                "hotCacheHealth": {},
                "inventoryAuditSummary": {"readyByPlatform": {}},
            }),
        ):
            return _build_daily_publishing_brief(
                platforms=PLATFORMS,
                all_items=all_items or [],
                episodes=episodes or [],
                articles=articles or [],
                ideas=[],
                categories=[],
                active_filter="all",
            )

    def test_today_scheduled_does_not_count_as_published_on_all_three_platforms(self) -> None:
        """今天定时（即使预定时间已过）但无线上发布记录：三平台均不计入今日实发。"""
        ep = _make_episode(
            "ep-today-sched",
            "为什么多修一条路反而更堵车",
            dy_plat={"published": False, "publishedAt": "", "scheduled": True, "scheduledAt": self.past_today, "url": ""},
            wx_plat={"published": False, "publishedAt": "", "scheduled": True, "scheduledAt": self.past_today, "url": ""},
        )
        art = _make_article("mp-today-sched", "大厂架构突发反转", status="scheduled", scheduled_at_bjt=f"{self.past_today} BJT")

        today_pub, _ = self._run_brief(episodes=[ep], articles=[art])
        by_plat = {p["platform"]: p for p in today_pub["platformSummary"]}

        for pid in ("douyin", "wechat_channels", "wechat_mp"):
            self.assertEqual(by_plat[pid]["publishedTodayCount"], 0, msg=f"{pid} 不应将定时计入实发")
            self.assertEqual(by_plat[pid]["scheduledTodayCount"], 1, msg=f"{pid} 应展示今日定时待发 1")
            self.assertNotEqual(by_plat[pid]["status"], "over_cap")

    def test_tomorrow_or_unverified_scheduled_excluded_from_today(self) -> None:
        """明天定时或未填精确时间的定时：不计入今日动态与今日实发。"""
        ep_tmr = _make_episode(
            "ep-tmr",
            "明日视频号定时",
            wx_plat={"published": False, "publishedAt": "", "scheduled": True, "scheduledAt": f"{self.tomorrow} 10:30", "url": ""},
        )
        ep_blank = _make_episode(
            "ep-blank",
            "时间待核实视频号定时",
            wx_plat={"published": False, "publishedAt": "", "scheduled": True, "scheduledAt": "", "url": ""},
        )
        art_tmr = _make_article("mp-tmr", "明日公众号定时", status="scheduled", scheduled_at_bjt=f"{self.tomorrow} 08:30 BJT")

        today_pub, _ = self._run_brief(episodes=[ep_tmr, ep_blank], articles=[art_tmr])
        by_plat = {p["platform"]: p for p in today_pub["platformSummary"]}
        self.assertEqual(by_plat["wechat_channels"]["publishedTodayCount"], 0)
        self.assertEqual(by_plat["wechat_channels"]["scheduledTodayCount"], 0)
        self.assertEqual(by_plat["wechat_mp"]["publishedTodayCount"], 0)
        self.assertEqual(by_plat["wechat_mp"]["scheduledTodayCount"], 0)

    def test_scheduled_never_leaks_into_unified_published_items(self) -> None:
        """scheduled 状态的剧集与公众号文章，在无实测数据与无线上记录时绝不混入统一已发大盘。"""
        ep = _make_episode(
            "ep-sched-only",
            "仅定时未发视频",
            dy_plat={"published": False, "publishedAt": "", "scheduled": True, "scheduledAt": f"{self.today} 20:00", "url": ""},
            wx_plat={"published": False, "publishedAt": "", "scheduled": True, "scheduledAt": f"{self.today} 20:00", "url": ""},
        )
        art = _make_article("mp-sched-only", "仅定时未发图文", status="scheduled", scheduled_at_bjt=f"{self.today} 20:00 BJT")
        items = _collect_unified_items({}, [ep], [art], {}, {})
        self.assertEqual(items, [])

    def test_online_sync_promotes_scheduled_idempotently(self) -> None:
        """只有线上真实发布记录才会将 scheduled 转正为 published，且重复同步幂等。"""
        ep = _make_episode(
            "002-braess-paradox",
            "为什么多修一条路，反而更堵车？",
            wx_plat={"published": False, "publishedAt": "", "scheduled": True, "scheduledAt": "", "url": ""},
        )
        art = _make_article("mp-demo", "突发！DeepSeek八连冠", status="scheduled", scheduled_at_bjt=f"{self.today} 08:30 BJT")

        ws_meta = {
            "episodes": {
                "002-braess-paradox": {
                    "platforms": {
                        "douyin": {"published": False, "publishedAt": "", "scheduled": False, "scheduledAt": "", "url": ""},
                        "wechat": {"published": False, "publishedAt": "", "scheduled": True, "scheduledAt": "", "url": ""},
                    }
                }
            },
            "articles": {
                "mp-demo": {"status": "scheduled", "scheduledAtBjt": f"{self.today} 08:30 BJT", "publishedAtBjt": ""}
            },
        }

        # 线上仍为定时/未发布状态 -> 绝不转正
        unpub_wx = [{"title": "为什么多修一条路，反而更堵车？", "publishedAt": f"{self.today} 10:30", "statusDesc": "定时待发"}]
        self.assertEqual(reconcile_episodes_scheduled_from_live(ws_meta, [ep], "wechat_channels", unpub_wx), [])
        self.assertTrue(ws_meta["episodes"]["002-braess-paradox"]["platforms"]["wechat"]["scheduled"])
        self.assertFalse(ws_meta["episodes"]["002-braess-paradox"]["platforms"]["wechat"]["published"])

        # 线上确认真实发布 -> 首次转正
        live_wx = [{"title": "为什么多修一条路，反而更堵车？", "publishedAt": self.past_today, "url": ""}]
        promoted_ep = reconcile_episodes_scheduled_from_live(ws_meta, [ep], "wechat_channels", live_wx)
        self.assertEqual(len(promoted_ep), 1)
        wx_after = ws_meta["episodes"]["002-braess-paradox"]["platforms"]["wechat"]
        self.assertTrue(wx_after["published"])
        self.assertFalse(wx_after["scheduled"])
        self.assertEqual(wx_after["scheduledAt"], "")
        self.assertEqual(wx_after["publishedAt"], self.past_today)

        # 重复同步 -> 幂等无重复转正
        self.assertEqual(reconcile_episodes_scheduled_from_live(ws_meta, [ep], "wechat_channels", live_wx), [])

        # 公众号线上确认真实发布 -> 首次转正，重复同步幂等
        live_mp = [{"title": "突发！DeepSeek八连冠", "publishedAt": self.past_today}]
        promoted_mp = reconcile_articles_scheduled_from_live(ws_meta, [art], live_mp)
        self.assertEqual(len(promoted_mp), 1)
        self.assertEqual(ws_meta["articles"]["mp-demo"]["status"], "published")
        self.assertEqual(ws_meta["articles"]["mp-demo"]["scheduledAtBjt"], "")
        self.assertEqual(reconcile_articles_scheduled_from_live(ws_meta, [art], live_mp), [])

    def test_route_patch_helpers_enforce_mutual_exclusion_and_cancel(self) -> None:
        """路由补丁函数确保 scheduled 与 published 互斥，取消定时自动清空定时时间。"""
        plat = {"published": True, "publishedAt": "2026-12-19", "scheduled": False, "scheduledAt": "", "url": ""}
        apply_episode_platform_patch(plat, {"scheduled": True, "scheduledAt": "2026-12-20 10:30"})
        self.assertFalse(plat["published"])
        self.assertEqual(plat["publishedAt"], "")
        self.assertTrue(plat["scheduled"])
        self.assertEqual(plat["scheduledAt"], "2026-12-20 10:30")

        apply_episode_platform_patch(plat, {"scheduled": False})
        self.assertFalse(plat["scheduled"])
        self.assertEqual(plat["scheduledAt"], "")

        art_cur = {"status": "published", "publishedAtBjt": "2026-12-19", "scheduledAtBjt": ""}
        apply_article_meta_patch(art_cur, {"status": "scheduled", "scheduledAtBjt": "2026-12-20 08:30 BJT"})
        self.assertEqual(art_cur["status"], "scheduled")
        self.assertEqual(art_cur["publishedAtBjt"], "")
        self.assertEqual(art_cur["scheduledAtBjt"], "2026-12-20 08:30 BJT")

        apply_article_meta_patch(art_cur, {"status": "draft_pushed"})
        self.assertEqual(art_cur["status"], "draft_pushed")
        self.assertEqual(art_cur["scheduledAtBjt"], "")

    def test_tomorrow_planner_labels_scheduled_episode(self) -> None:
        ep = _make_episode(
            "002-braess-paradox",
            "为什么多修一条路，反而更堵车？",
            wx_plat={"published": False, "publishedAt": "", "scheduled": True, "scheduledAt": "", "url": ""},
        )
        cls = classify_episode_for_platform(ep, "wechat_channels")
        self.assertEqual(cls["candidateState"], "ready")
        self.assertEqual(cls["candidateStateLabel"], "已定时")
        self.assertIn("定时", cls["reason"])


if __name__ == "__main__":
    unittest.main()
