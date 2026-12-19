"""S1.5 Tomorrow Plan Decision Engine — Isolated Unit & Integration Tests.

Strictly uses temporary SQLite databases and temporary directories (`tempfile.TemporaryDirectory`).
Never touches production `data/growth.sqlite3`, `data/inspiration/inspiration.sqlite3`,
`episodes/`, `articles/`, or `out/`.
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from workbench.services.dashboard.tomorrow_planner import (
    ALL_PLATFORMS,
    build_s15_tomorrow_intelligence,
    classify_episode_for_platform,
    load_adopted_inspiration_topics,
    load_enriched_hot_topics,
    load_exact_date_decisions,
    load_video_production_candidates,
    match_hot_topics_to_inventory,
    scan_orphan_out_videos,
)
from workbench.services.growth.db import GrowthDB
from workbench.services.growth.migrations.runner import MigrationRunner
from workbench.services.growth.repo.content import ContentRepo

BJT = timezone(timedelta(hours=8))


def _init_temp_growth_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "growth_test.sqlite3"
    db = GrowthDB(db_path)
    MigrationRunner(db).apply_all()
    return db_path


def _init_temp_inspiration_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "inspiration_test.sqlite3"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE video_production_tasks (
            task_id TEXT PRIMARY KEY,
            slug TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            engine_type TEXT NOT NULL,
            target_platform TEXT NOT NULL,
            source_type TEXT NOT NULL,
            source_ref_id TEXT,
            production_status TEXT NOT NULL,
            technical_qc_status TEXT NOT NULL,
            content_quality_status TEXT NOT NULL,
            publishing_status TEXT NOT NULL,
            latest_run_id TEXT,
            latest_delivery_dir TEXT,
            run_count INTEGER NOT NULL DEFAULT 1,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE inspiration_topics (
            topic_id TEXT PRIMARY KEY,
            insight_id TEXT,
            asset_id TEXT,
            title TEXT NOT NULL,
            summary TEXT,
            target_platform TEXT,
            angle TEXT,
            expected_value TEXT,
            rationale TEXT,
            review_status TEXT NOT NULL,
            reviewed_at TEXT,
            updated_at TEXT NOT NULL
        );
        """
    )
    conn.commit()
    conn.close()
    return db_path


class TestS15TomorrowPlanner(unittest.TestCase):
    # ── 1. Today / Tomorrow Decision Date Decoupling (S1.5.1) ────────────────

    def test_s15_1_exact_date_decision_decoupling(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            db_path = _init_temp_growth_db(tmp_path)
            conn = sqlite3.connect(str(db_path))
            for plat in ALL_PLATFORMS:
                conn.execute(
                    """
                    INSERT INTO daily_publish_decisions (
                        decision_id, decision_date, platform, recommended_count,
                        decision_action, rationale_summary, resource_constraints_json,
                        status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"dec_1218_{plat}", "2026-12-18", plat, 1,
                        "publish", "昨日决策", "{}", "proposed",
                        "2026-12-18T08:00:00Z", "2026-12-18T08:00:00Z",
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO daily_publish_decisions (
                        decision_id, decision_date, platform, recommended_count,
                        decision_action, rationale_summary, resource_constraints_json,
                        status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"dec_1219_{plat}", "2026-12-19", plat, 0,
                        "hold_zero", "今日零发观望", "{}", "proposed",
                        "2026-12-19T08:00:00Z", "2026-12-19T08:00:00Z",
                    ),
                )
            conn.commit()
            conn.close()

            today_dec = load_exact_date_decisions("2026-12-19", growth_db_path=db_path)
            tomorrow_dec = load_exact_date_decisions("2026-12-20", growth_db_path=db_path)

            for plat in ALL_PLATFORMS:
                self.assertTrue(today_dec[plat]["decisionExists"])
                self.assertEqual(today_dec[plat]["decisionDate"], "2026-12-19")
                self.assertEqual(today_dec[plat]["decisionAction"], "hold_zero")
                self.assertEqual(today_dec[plat]["recommendedCount"], 0)

            for plat in ALL_PLATFORMS:
                self.assertFalse(tomorrow_dec[plat]["decisionExists"])
                self.assertIsNone(tomorrow_dec[plat]["decisionDate"])
                self.assertEqual(tomorrow_dec[plat]["decisionAction"], "not_generated")
                self.assertIn("尚未生成", tomorrow_dec[plat]["rationaleSummary"])

            # Today hold_zero does NOT block tomorrow when tomorrow has its own decision
            conn = sqlite3.connect(str(db_path))
            conn.execute(
                """
                INSERT INTO daily_publish_decisions (
                    decision_id, decision_date, platform, recommended_count,
                    decision_action, rationale_summary, resource_constraints_json,
                    status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "dec_1220_wechat_channels", "2026-12-20", "wechat_channels", 1,
                    "publish", "明日正常发布", "{}", "proposed",
                    "2026-12-19T18:00:00Z", "2026-12-19T18:00:00Z",
                ),
            )
            conn.commit()
            conn.close()

            tomorrow_dec_after = load_exact_date_decisions("2026-12-20", growth_db_path=db_path)
            self.assertTrue(tomorrow_dec_after["wechat_channels"]["decisionExists"])
            self.assertEqual(tomorrow_dec_after["wechat_channels"]["recommendedCount"], 1)
            self.assertEqual(tomorrow_dec_after["wechat_channels"]["decisionAction"], "publish")
            self.assertFalse(tomorrow_dec_after["douyin"]["decisionExists"])

    # ── 2. Four-Platform Publish Status Isolation (S1.5.1) ───────────────────

    def test_s15_1_four_platform_publish_status_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            ep_dy_only = {
                "slug": "cross-plat-video",
                "title": "跨平台测试视频",
                "primaryPlatform": "douyin",
                "targetPlatforms": ["douyin", "wechat"],
                "render": {"status": "ready", "outBucket": "published", "hasFinal": True, "hasCover": True},
                "meta": {
                    "platforms": {
                        "douyin": {"published": True, "publishedAt": "2026-12-18"},
                        "wechat": {"published": False, "publishedAt": ""},
                    },
                    "notes": "",
                },
            }
            cls_dy = classify_episode_for_platform(ep_dy_only, "douyin")
            cls_wx = classify_episode_for_platform(ep_dy_only, "wechat_channels")
            self.assertEqual(cls_dy["candidateState"], "unavailable")
            self.assertEqual(cls_wx["candidateState"], "ready")
            self.assertTrue(cls_wx["eligibleForReady"])
            self.assertTrue(cls_wx["crossPlatformEligible"])

            ep_stale = {
                "slug": "stale-video",
                "title": "待重渲视频",
                "primaryPlatform": "wechat",
                "targetPlatforms": ["wechat"],
                "render": {"status": "stale", "outBucket": "pending", "hasFinal": True, "hasCover": True},
                "meta": {"platforms": {"douyin": {"published": False}, "wechat": {"published": False}}},
            }
            cls_stale = classify_episode_for_platform(ep_stale, "wechat_channels")
            self.assertEqual(cls_stale["candidateState"], "stale")
            self.assertFalse(cls_stale["eligibleForReady"])

            ep_arch = {
                "slug": "archived-video",
                "title": "归档待复核视频",
                "primaryPlatform": "douyin",
                "targetPlatforms": ["douyin"],
                "render": {"status": "ready", "outBucket": "archived", "hasFinal": True, "hasCover": True},
                "meta": {
                    "platforms": {"douyin": {"published": False}, "wechat": {"published": False}},
                    "notes": "旧版节奏偏慢",
                },
            }
            cls_arch = classify_episode_for_platform(ep_arch, "douyin")
            self.assertEqual(cls_arch["candidateState"], "needs_review")
            self.assertFalse(cls_arch["eligibleForReady"])
            self.assertIn("归档", cls_arch["reason"])

            ep_no_cover = {
                "slug": "no-cover-video",
                "title": "缺封面视频",
                "primaryPlatform": "douyin",
                "targetPlatforms": ["douyin"],
                "render": {"status": "ready", "outBucket": "pending", "hasFinal": True, "hasCover": False},
                "meta": {"platforms": {"douyin": {"published": False}, "wechat": {"published": False}}},
            }
            self.assertEqual(classify_episode_for_platform(ep_no_cover, "douyin")["candidateState"], "needs_asset")

            db_path = _init_temp_growth_db(tmp_path)
            intel = build_s15_tomorrow_intelligence(
                today_bjt="2026-12-19",
                tomorrow_bjt="2026-12-20",
                episodes=[ep_dy_only, ep_stale, ep_arch],
                articles=[
                    {
                        "slug": "mp-ready-art",
                        "title": "公众号可发文章",
                        "meta": {"status": "draft_pushed"},
                        "build": {"hasHtml": True, "hasCover": True},
                    },
                    {
                        "slug": "mp-pub-art",
                        "title": "公众号已发文章",
                        "meta": {"status": "published"},
                        "build": {"hasHtml": True, "hasCover": True},
                    },
                ],
                toutiao_articles=[
                    {
                        "slug": "tt-ready-art",
                        "title": "头条可发文章",
                        "meta": {"status": "exported"},
                        "hasBundle": True,
                    },
                ],
                existing_platform_plans=[],
                growth_db_path=db_path,
                inspiration_db_path=tmp_path / "none.sqlite3",
                cache_dir=tmp_path / "no_cache",
                root_dir=tmp_path,
            )
            rec = intel["layers"]["recommendedPublish"]
            rec_plats = {(r["platform"], r["slug"]) for r in rec}
            self.assertIn(("wechat_channels", "cross-plat-video"), rec_plats)
            self.assertNotIn(("douyin", "cross-plat-video"), rec_plats)
            self.assertIn(("wechat_mp", "mp-ready-art"), rec_plats)
            self.assertNotIn(("wechat_mp", "mp-pub-art"), rec_plats)
            self.assertIn(("toutiao", "tt-ready-art"), rec_plats)
            self.assertNotIn(("wechat_channels", "stale-video"), rec_plats)
            self.assertEqual(intel["inventoryAuditSummary"]["staleVideosFlagged"], 1)
            self.assertEqual(intel["inventoryAuditSummary"]["crossPlatformUnlocked"], 1)

    # ── 3. Video Production Tasks & Orphan out/ Recognition (S1.5.2) ─────────

    def test_s15_2_video_tasks_orphan_out_and_adopted_topics(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            insp_db = _init_temp_inspiration_db(tmp_path)
            out_dir = tmp_path / "out"

            (out_dir / "ruyao-tianqing").mkdir(parents=True)
            (out_dir / "ruyao-tianqing" / "ruyao-tianqing_voiced.mp4").write_bytes(b"mp4")
            (out_dir / "ruyao-tianqing" / "cover.png").write_bytes(b"png")

            (out_dir / "s140_pdf_pair").mkdir(parents=True)
            (out_dir / "s140_pdf_pair" / "pdf-A.mp4").write_bytes(b"a")
            (out_dir / "s140_pdf_pair" / "pdf-B.mp4").write_bytes(b"b")
            (out_dir / "s140_pdf_pair" / "cover.png").write_bytes(b"png")

            (out_dir / "life-is-a-network").mkdir(parents=True)
            (out_dir / "life-is-a-network" / "life-is-a-network_music_only.mp4").write_bytes(b"m")
            (out_dir / "life-is-a-network" / "life-is-a-network_voiced.mp4").write_bytes(b"v")
            (out_dir / "life-is-a-network" / "cover.png").write_bytes(b"png")
            (out_dir / "life-is-a-network" / "wechat_publish_info.txt").write_text("info", encoding="utf-8")
            (out_dir / "life-is-a-network" / "qc_report.json").write_text('{"status":"passed"}', encoding="utf-8")

            conn = sqlite3.connect(str(insp_db))
            conn.execute(
                """
                INSERT INTO video_production_tasks VALUES (
                    'vt_1', 'ruyao-tianqing', '汝窑天青色', 'cinematic_v3', 'wechat_channels',
                    'manual', NULL, 'completed', 'passed', 'acceptable', 'unpublished',
                    'run_1', 'out/ruyao-tianqing', 2, '2026-12-19T08:00:00Z'
                )
                """
            )
            conn.execute(
                """
                INSERT INTO video_production_tasks VALUES (
                    'vt_2', 'queued-ai-video', '排队AI视频', 'cinematic_v3', 'wechat_channels',
                    'inspiration_asset', NULL, 'queued', 'pending', 'unreviewed', 'unpublished',
                    NULL, NULL, 0, '2026-12-19T09:00:00Z'
                )
                """
            )
            conn.execute(
                """
                INSERT INTO inspiration_topics VALUES (
                    'top_1', 'ins_1', 'ast_1', '为什么量子计算还没普及', '科普选题',
                    'wechat_channels', '反常识对比', 'high', '已采纳等待制作',
                    'adopted', '2026-12-19T07:00:00Z', '2026-12-19T07:00:00Z'
                )
                """
            )
            conn.commit()
            conn.close()

            vpts = load_video_production_candidates(inspiration_db_path=insp_db, root_dir=tmp_path)
            by_slug = {x["slug"]: x for x in vpts}
            self.assertEqual(by_slug["ruyao-tianqing"]["candidateState"], "ready")
            self.assertEqual(by_slug["queued-ai-video"]["candidateState"], "needs_production")

            orphans = scan_orphan_out_videos(root_dir=tmp_path, known_slugs={"ruyao-tianqing"})
            o_by_slug = {x["slug"]: x for x in orphans}
            self.assertNotIn("ruyao-tianqing", o_by_slug)
            self.assertTrue(o_by_slug["s140_pdf_pair"]["isExperiment"])
            self.assertEqual(o_by_slug["s140_pdf_pair"]["candidateState"], "unavailable")
            self.assertEqual(o_by_slug["life-is-a-network"]["selectedFile"], "life-is-a-network_voiced.mp4")
            self.assertEqual(o_by_slug["life-is-a-network"]["versionCount"], 2)
            self.assertEqual(o_by_slug["life-is-a-network"]["candidateState"], "ready")

            topics = load_adopted_inspiration_topics(inspiration_db_path=insp_db)
            self.assertEqual(len(topics), 1)
            self.assertEqual(topics[0]["candidateState"], "needs_production")

            db_path = _init_temp_growth_db(tmp_path)
            intel = build_s15_tomorrow_intelligence(
                today_bjt="2026-12-19",
                tomorrow_bjt="2026-12-20",
                episodes=[],
                articles=[],
                toutiao_articles=[],
                existing_platform_plans=[],
                growth_db_path=db_path,
                inspiration_db_path=insp_db,
                cache_dir=tmp_path / "no_cache",
                root_dir=tmp_path,
            )
            rec_slugs = {x["slug"] for x in intel["layers"]["recommendedPublish"]}
            res_slugs = {x["slug"] for x in intel["layers"]["contentReserve"]}
            self.assertIn("ruyao-tianqing", rec_slugs)
            self.assertNotIn("s140_pdf_pair", rec_slugs)
            self.assertNotIn("s140_pdf_pair", res_slugs)
            self.assertNotIn("top_1", rec_slugs)
            self.assertIn("top_1", res_slugs)
            self.assertIn("queued-ai-video", res_slugs)
            self.assertEqual(intel["inventoryAuditSummary"]["orphanOutExperimentExcluded"], 1)

    # ── 4. Hot Topic Source, Freshness, Dedup & Matching (S1.5.3) ────────────

    def test_s15_3_hot_topic_freshness_dedup_and_matching(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            now = datetime(2026, 12, 19, 18, 0, 0, tzinfo=BJT)
            cache_dir = tmp_path / ".aihot_cache"
            cache_dir.mkdir(parents=True)

            (cache_dir / "hot_topics.json").write_text(
                json.dumps(
                    {
                        "fetchedAt": now.isoformat(),
                        "data": {
                            "items": [
                                {
                                    "id": "ht_1",
                                    "title": "OpenAI 发布全新开源音频模型 Whisper V4",
                                    "source": {"name": "TechCrunch"},
                                    "sourceNames": ["TechCrunch", "The Verge"],
                                    "sourceCount": 2,
                                    "signalCount": 3,
                                    "links": {"original": "/mock/source/whisper-v4"},
                                    "publishedAt": (now - timedelta(hours=8)).isoformat(),
                                    "latestAt": (now - timedelta(hours=2)).isoformat(),
                                },
                                {
                                    "id": "ht_2",
                                    "title": "Anthropic Claude 深度发酵争议持续升级",
                                    "source": {"name": "Reuters"},
                                    "sourceNames": ["Reuters", "Bloomberg", "FT"],
                                    "sourceCount": 3,
                                    "signalCount": 5,
                                    "links": {"original": "/mock/source/claude-ferment"},
                                    "publishedAt": (now - timedelta(hours=60)).isoformat(),
                                    "latestAt": (now - timedelta(hours=6)).isoformat(),
                                },
                                {
                                    "id": "ht_3",
                                    "title": "去年的老新闻已彻底过时",
                                    "source": {"name": "OldNews"},
                                    "sourceCount": 1,
                                    "signalCount": 1,
                                    "links": {"original": "/mock/source/old"},
                                    "publishedAt": (now - timedelta(hours=120)).isoformat(),
                                    "latestAt": (now - timedelta(hours=110)).isoformat(),
                                },
                            ]
                        },
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            (cache_dir / "selected_items.json").write_text(
                json.dumps(
                    {
                        "fetchedAt": now.isoformat(),
                        "data": {
                            "items": [
                                {
                                    "id": "si_dup",
                                    "title": "OpenAI 发布全新开源音频模型 Whisper V4 实测",
                                    "source": {"name": "机器之心"},
                                    "links": {"original": "/mock/source/jiqizhixin-whisper"},
                                    "publishedAt": (now - timedelta(hours=5)).isoformat(),
                                    "discoveredAt": (now - timedelta(hours=1)).isoformat(),
                                }
                            ]
                        },
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            (cache_dir / "douyin_hot_raw.json").write_text(
                json.dumps(
                    {
                        "fetchedAt": now.isoformat(),
                        "data": {"word_list": [{"word": "某无来源热词测试", "hot_value": 999999}]},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            bundle = load_enriched_hot_topics(cache_dir=cache_dir, now_bjt=now)
            items = bundle["items"]
            by_id = {x["id"]: x for x in items}

            self.assertNotIn("si_dup", by_id)
            self.assertEqual(by_id["ht_1"]["mergedCount"], 2)
            self.assertIn("机器之心", by_id["ht_1"]["sourceNames"])
            self.assertEqual(by_id["ht_1"]["originalUrl"], "/mock/source/whisper-v4")
            self.assertEqual(by_id["ht_1"]["freshnessState"], "fresh")
            self.assertTrue(by_id["ht_1"]["highConfidenceBreaking"])

            self.assertEqual(by_id["ht_2"]["freshnessState"], "fermenting")
            self.assertTrue(by_id["ht_2"]["highConfidenceBreaking"])

            self.assertEqual(by_id["ht_3"]["freshnessState"], "expired")
            self.assertFalse(by_id["ht_3"]["highConfidenceBreaking"])

            unv = next(x for x in items if x["sourceTag"] == "douyin_hot")
            self.assertEqual(unv["freshnessState"], "unverified")
            self.assertFalse(unv["highConfidenceBreaking"])

            ready_inv = [
                {
                    "contentId": "ep_whisper_v4",
                    "slug": "openai-whisper-v4",
                    "title": "OpenAI Whisper V4 开源音频模型本地实测",
                    "platform": "douyin",
                    "source": "episodes",
                    "candidateState": "ready",
                }
            ]
            opps = match_hot_topics_to_inventory(items, ready_inv)
            opp_by_id = {o["id"]: o for o in opps}
            self.assertEqual(opp_by_id["ht_1"]["matchType"], "expedite_existing")
            self.assertEqual(opp_by_id["ht_1"]["matchedAsset"]["slug"], "openai-whisper-v4")
            self.assertEqual(opp_by_id["ht_2"]["matchType"], "produce_new")

    # ── 5. Manual Override, Idempotency & Protection (S1.5.4) ────────────────

    def test_s15_4_manual_override_idempotency_and_protection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            db_path = _init_temp_growth_db(tmp_path)
            db = GrowthDB(db_path)
            repo = ContentRepo(db)

            for plat in ALL_PLATFORMS:
                cid = f"cid_{plat}_1"
                res1 = repo.record_manual_plan_action(
                    content_id=cid,
                    platform=plat,
                    title=f"测试内容-{plat}",
                    action="adopt",
                    target_date="2026-12-20",
                    local_slug=f"slug-{plat}",
                    asset_type="article" if plat in ("wechat_mp", "toutiao") else "short_video",
                    reason="人工确认首选",
                    actor="leohang",
                )
                self.assertEqual(res1["plan_source"], "manual")
                self.assertEqual(res1["override_action"], "adopt")
                self.assertEqual(res1["target_status"], "queued")
                self.assertIsNotNone(res1["confirmed_at"])

                res2 = repo.record_manual_plan_action(
                    content_id=cid,
                    platform=plat,
                    title=f"测试内容-{plat}",
                    action="adopt",
                    target_date="2026-12-20",
                    actor="leohang",
                )
                self.assertEqual(res2["target_id"], res1["target_id"])
                self.assertEqual(res2["plan_source"], "manual")

            # System auto-recommendation MUST NOT overwrite manual confirmation
            repo.upsert_platform_target(
                content_id="cid_douyin_1",
                platform="douyin",
                planned_publish_date="2026-12-25",
                priority_score=10.0,
                target_status="planned",
                plan_source="system",
            )
            rows_20 = repo.list_platform_targets(planned_date="2026-12-20", platform="douyin")
            self.assertEqual(len(rows_20), 1)
            self.assertEqual(rows_20[0]["plan_source"], "manual")
            self.assertEqual(rows_20[0]["planned_publish_date"], "2026-12-20")
            self.assertEqual(rows_20[0]["target_status"], "queued")

            # Modifying 2026-12-20 MUST NOT alter confirmed plans on 2026-12-21
            repo.record_manual_plan_action(
                content_id="cid_wechat_mp_other",
                platform="wechat_mp",
                title="后天公众号",
                action="expedite",
                target_date="2026-12-21",
                local_slug="mp-1221",
                asset_type="article",
            )
            repo.record_manual_plan_action(
                content_id="cid_wechat_mp_1",
                platform="wechat_mp",
                title="测试内容-wechat_mp",
                action="defer",
                target_date="2026-12-20",
                defer_to_date="2026-12-22",
            )
            rows_21 = repo.list_platform_targets(planned_date="2026-12-21", platform="wechat_mp")
            self.assertEqual(len(rows_21), 1)
            self.assertEqual(rows_21[0]["content_id"], "cid_wechat_mp_other")
            self.assertEqual(rows_21[0]["override_action"], "expedite")

            # Unconfirm resets plan_source back to system
            unc = repo.record_manual_plan_action(
                content_id="cid_toutiao_1",
                platform="toutiao",
                title="测试内容-toutiao",
                action="unconfirm",
                target_date="2026-12-20",
            )
            self.assertEqual(unc["plan_source"], "system")
            self.assertIsNone(unc["override_action"])

            # Already published target MUST NEVER be downgraded or overwritten
            repo.upsert_content(
                content_id="cid_pub_locked",
                asset_type="short_video",
                length_bucket="short",
                title="已发作品",
            )
            repo.upsert_platform_target(
                content_id="cid_pub_locked",
                platform="wechat_channels",
                planned_publish_date="2026-12-19",
                target_status="published",
            )
            with self.assertRaisesRegex(ValueError, "already published"):
                repo.record_manual_plan_action(
                    content_id="cid_pub_locked",
                    platform="wechat_channels",
                    title="已发作品",
                    action="defer",
                    target_date="2026-12-20",
                )

            all_20 = repo.list_platform_targets(planned_date="2026-12-20")
            self.assertTrue(all(r["target_status"] != "published" for r in all_20))


if __name__ == "__main__":
    unittest.main()
