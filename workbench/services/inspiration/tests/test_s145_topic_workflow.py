"""S1.4.5 灵感 → 选题 → 视频生产闭环 · 端到端测试。

走真实 aiohttp route handler（`setup_inspiration_routes` + `setup_video_production_routes`），
用临时数据库与临时收件箱，完整复现「内容增长转化链路」：

    收件箱素材 → 扫描 → 外部 AI 分析导入 → 自动沉淀候选选题(pending_review)
    → 人工审核(编辑 / 通过 / 驳回) → 选题转视频生产任务(继承素材+洞察+选题追溯链)
    → 反向从视频任务查看选题与原始灵感

核心校验点：
  * 幂等：同 insight 不重复产生选题；重复点击不重复建视频任务。
  * 人工修改保护：人工编辑后的选题，AI 再次导入/生成不覆盖、不复写。
  * 状态机：pending_review / adopted / rejected；驳回的选题不能建任务。
  * 追溯链：video_production_tasks.topic_id ↔ inspiration_topics.insight_id ↔ inspiration_assets.asset_id。

全程临时数据，绝不触碰 `data/inspiration/inspiration.sqlite3` 正式库。
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import AioHTTPTestCase

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent.parent
WORKBENCH_DIR = REPO_ROOT / "workbench"
for p in (str(REPO_ROOT), str(WORKBENCH_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from workbench.services.inspiration.db import (  # noqa: E402
    InspirationDB,
    apply_inspiration_migrations,
)
from workbench.services.inspiration.repo.assets import InspirationAssetRepo  # noqa: E402
from routes.inspiration import (  # noqa: E402
    INSPIRATION_DB_KEY,
    INSPIRATION_INBOX_DIR_KEY,
    setup_inspiration_routes,
)
from routes.video_production import (  # noqa: E402
    VIDEO_TASKS_DB_KEY,
    VIDEO_TASKS_ROOT_KEY,
    setup_video_production_routes,
)


def _age_file(path: Path, seconds_ago: float = 10.0) -> None:
    ts = time.time() - seconds_ago
    os.utime(path, (ts, ts))


def _growth_analysis_obj(topic_title: str = "为什么你越努力越没流量：先验证再增长") -> dict:
    """返回一份含 growth_opportunity 的外部智能体分析结果。"""
    return {
        "summary": "该笔记提出先用验证驱动增长的方法，值得转成选题。",
        "value_assessment": {
            "verdict": "WORTH_PRODUCING",
            "score": 0.82,
            "why": "方法论可复用，受众有真实痛点",
        },
        "growth_opportunities": [
            {
                "target_platform": "wechat_channels",
                "topic_title": topic_title,
                "expected_value": "拉流量",
                "reason": "反常识结论易引发转发",
            }
        ],
        "viral_angles": [
            {
                "target_platform": "douyin",
                "pain_point": "努力发内容却没结果",
                "conflict": "勤奋 vs 无效勤奋",
                "emotion": "共鸣",
                "title_ideas": ["你缺的不是努力，是验证"],
                "opening_hook": "发 100 条视频不如先验证 1 个假设。",
            }
        ],
        "reusable_assets": [
            {
                "kind": "methodology",
                "name": "验证优先工作流",
                "content": "先提出可证伪假设，再最小成本验证。",
            }
        ],
        "action_recommendation": {
            "action": "produce_now",
            "reason": "主题强共鸣，制作成本低",
            "next_step": "本周立项视频号选题",
        },
        "risk_note": "",
    }


class TestS145TopicWorkflow(AioHTTPTestCase):
    async def get_application(self) -> web.Application:
        self._tmp = tempfile.TemporaryDirectory(prefix="insp_s145_e2e_")
        self.root = Path(self._tmp.name)
        self.inbox = self.root / "inbox"
        self.inbox.mkdir()
        note = self.inbox / "note.md"
        note.write_text("# AI 选题笔记\n核心方法：先做验证再做增长。\n", encoding="utf-8")
        _age_file(note)

        self.db_path = self.root / "data" / "inspiration" / "inspiration.sqlite3"
        self.db = InspirationDB(self.db_path)

        app = web.Application()
        app[INSPIRATION_DB_KEY] = self.db
        app[INSPIRATION_INBOX_DIR_KEY] = self.inbox
        # 选题转视频生产需要视频生产路由，复用同一临时库 + 临时根目录
        app[VIDEO_TASKS_DB_KEY] = self.db
        app[VIDEO_TASKS_ROOT_KEY] = self.root
        setup_inspiration_routes(app)
        setup_video_production_routes(app)
        return app

    async def tearDownAsync(self) -> None:
        await super().tearDownAsync()
        self._tmp.cleanup()

    async def _init_scan_import(self) -> tuple[str, str]:
        """初始化 + 扫描 + 导入 growth_opportunity 分析，返回 (asset_id, topic_id)。"""
        apply_inspiration_migrations(self.db)
        r_scan = await self.client.post("/api/inspiration/scan", json={"debounce_sec": 0})
        self.assertEqual(r_scan.status, 200, f"scan failed: {await r_scan.text()}")
        aid = InspirationAssetRepo(self.db).list_assets()["items"][0]["asset_id"]

        r_imp = await self.client.post(
            "/api/inspiration/analysis/import",
            json={
                "batch_id": "s145-test-batch",
                "model_name": "claude-web",
                "results": [{"asset_id": aid, "analysis": _growth_analysis_obj()}],
            },
        )
        self.assertEqual(r_imp.status, 200, f"import failed: {await r_imp.text()}")
        imp = (await r_imp.json())
        self.assertEqual(imp["import"]["imported_count"], 1)
        # 导入后自动沉淀候选选题
        self.assertEqual(imp["topics"]["created"], 1)

        r_topics = await self.client.get("/api/inspiration/topics")
        self.assertEqual(r_topics.status, 200)
        topics = (await r_topics.json())
        self.assertEqual(topics["total"], 1)
        topic_id = topics["items"][0]["topic_id"]
        return aid, topic_id

    async def test_full_closed_loop_topic_to_video(self) -> None:
        aid, topic_id = await self._init_scan_import()

        # 1. 候选选题列表（默认待审核）
        r_list = await self.client.get("/api/inspiration/topics?review_status=pending_review")
        self.assertEqual(r_list.status, 200)
        listing = (await r_list.json())
        self.assertEqual(listing["total"], 1)
        self.assertTrue(listing["initialized"])
        topic_row = listing["items"][0]
        self.assertEqual(topic_row["review_status"], "pending_review")
        self.assertEqual(topic_row["asset_id"], aid)

        # 2. 选题详情：含来源素材 + 洞察 + 空视频任务
        r_det = await self.client.get(f"/api/inspiration/topics/{topic_id}")
        self.assertEqual(r_det.status, 200)
        detail = (await r_det.json())
        self.assertEqual(detail["topic"]["topic_id"], topic_id)
        self.assertEqual(detail["asset"]["asset_id"], aid)
        self.assertIsNotNone(detail["insight"])
        self.assertEqual(detail["insight"]["insight_kind"], "growth_opportunity")
        self.assertEqual(detail["video_tasks"], [])

        # 3. 人工编辑选题（title / summary / angle / target_platform），且只读字段不可被覆盖
        r_put = await self.client.put(
            f"/api/inspiration/topics/{topic_id}",
            json={
                "title": "【人工定稿】验证优先，别再做无效勤奋",
                "summary": "先提出可证伪假设，再最小成本验证。",
                "angle": "反常识：努力≠有效",
                "target_platform": "douyin",
                "review_status": "adopted",  # 只读字段，应被忽略
                "agent_provider": "hacker",  # 只读字段，应被忽略
            },
        )
        self.assertEqual(r_put.status, 200)
        put = (await r_put.json())
        self.assertEqual(put["topic"]["title"], "【人工定稿】验证优先，别再做无效勤奋")
        self.assertEqual(put["topic"]["angle"], "反常识：努力≠有效")
        self.assertEqual(put["topic"]["target_platform"], "douyin")
        # 只读字段未被 PUT 覆盖
        self.assertEqual(put["topic"]["review_status"], "pending_review")
        self.assertNotEqual(put["topic"]["agent_provider"], "hacker")

        # 4. 待审核状态不可创建视频任务（仅 adopted 可建）
        r_pend = await self.client.post(f"/api/inspiration/topics/{topic_id}/create-video-task", json={})
        self.assertEqual(r_pend.status, 400)

        # 5. 驳回：记录审核人与时间，且驳回后仍不可建任务
        r_rej = await self.client.post(
            f"/api/inspiration/topics/{topic_id}/review",
            json={"status": "rejected", "reviewer": "leo"},
        )
        self.assertEqual(r_rej.status, 200)
        rej = (await r_rej.json())
        self.assertEqual(rej["topic"]["review_status"], "rejected")
        self.assertEqual(rej["topic"]["reviewed_by"], "leo")
        self.assertIsNotNone(rej["topic"]["reviewed_at"])

        r_rej_task = await self.client.post(f"/api/inspiration/topics/{topic_id}/create-video-task", json={})
        self.assertEqual(r_rej_task.status, 400)

        # 6. 通过审核
        r_adopt = await self.client.post(
            f"/api/inspiration/topics/{topic_id}/review",
            json={"status": "adopted", "reviewer": "leo"},
        )
        self.assertEqual(r_adopt.status, 200)
        self.assertEqual((await r_adopt.json())["topic"]["review_status"], "adopted")

        # 7. 选题转视频生产任务：继承素材、关联 topic_id、传递标题/角度/平台、记录来源
        r_create = await self.client.post(
            f"/api/inspiration/topics/{topic_id}/create-video-task",
            json={"engine_type": "cinematic_v3"},
        )
        self.assertEqual(r_create.status, 201, f"create failed: {await r_create.text()}")
        task = (await r_create.json())["task"]
        task_id = task["task_id"]
        self.assertEqual(task["topic_id"], topic_id)
        self.assertEqual(task["source_type"], "inspiration_asset")
        self.assertEqual(task["source_ref_id"], aid)
        self.assertEqual(task["title"], "【人工定稿】验证优先，别再做无效勤奋")
        self.assertEqual(task["target_platform"], "douyin")
        import json as _json

        cfg = _json.loads(task["config_json"])
        self.assertEqual(cfg["topic_id"], topic_id)
        self.assertEqual(cfg["asset_id"], aid)
        self.assertIsNotNone(cfg["insight_id"])

        # 8. 重复点击幂等：复用已存在任务，不产生重复
        r_create2 = await self.client.post(
            f"/api/inspiration/topics/{topic_id}/create-video-task",
            json={"engine_type": "cinematic_v3"},
        )
        self.assertEqual(r_create2.status, 201)
        task2 = (await r_create2.json())["task"]
        self.assertEqual(task2["task_id"], task_id)

        # 9. 选题详情反向看到关联生产任务
        r_det2 = await self.client.get(f"/api/inspiration/topics/{topic_id}")
        self.assertEqual(r_det2.status, 200)
        vt = (await r_det2.json())["video_tasks"]
        self.assertEqual(len(vt), 1)
        self.assertEqual(vt[0]["task_id"], task_id)

        # 10. 视频生产任务反向追溯选题与原始灵感
        r_vtask = await self.client.get(f"/api/video-tasks/{task_id}")
        self.assertEqual(r_vtask.status, 200)
        vtask = (await r_vtask.json())
        self.assertEqual(vtask["task"]["topic_id"], topic_id)
        self.assertEqual(vtask["task"]["source_ref_id"], aid)

    async def test_idempotency_and_human_edit_protection(self) -> None:
        aid, topic_id = await self._init_scan_import()

        # 人工编辑标题
        r_put = await self.client.put(
            f"/api/inspiration/topics/{topic_id}",
            json={"title": "【人工改】这是我的最终选题"},
        )
        self.assertEqual(r_put.status, 200)

        # 幂等：重复 generate 不再新建选题
        r_gen = await self.client.post("/api/inspiration/topics/generate", json={})
        self.assertEqual(r_gen.status, 200)
        gen = (await r_gen.json())
        self.assertEqual(gen["created"], 0)
        self.assertEqual(gen["skipped_existing"], 1)

        # 人工修改保护：generate 后标题仍为人工值
        r_det = await self.client.get(f"/api/inspiration/topics/{topic_id}")
        self.assertEqual((await r_det.json())["topic"]["title"], "【人工改】这是我的最终选题")

        # 重复导入同一分析（raw 哈希一致）→ 跳过，不产生新洞察、不产生新选题
        r_imp2 = await self.client.post(
            "/api/inspiration/analysis/import",
            json={
                "batch_id": "s145-test-batch",
                "model_name": "claude-web",
                "results": [{"asset_id": aid, "analysis": _growth_analysis_obj()}],
            },
        )
        self.assertEqual(r_imp2.status, 200)
        imp2 = (await r_imp2.json())
        self.assertEqual(imp2["import"]["skipped_duplicate_count"], 1)
        self.assertEqual(imp2["import"]["imported_count"], 0)

        # 选题总数仍为 1，且人工修改未被 AI 覆盖
        r_topics = await self.client.get("/api/inspiration/topics")
        self.assertEqual((await r_topics.json())["total"], 1)
        r_det2 = await self.client.get(f"/api/inspiration/topics/{topic_id}")
        self.assertEqual((await r_det2.json())["topic"]["title"], "【人工改】这是我的最终选题")

    async def test_uninitialized_safety(self) -> None:
        # 未初始化时，选题端点不创建数据库文件
        r_list = await self.client.get("/api/inspiration/topics")
        self.assertEqual(r_list.status, 200)
        self.assertFalse((await r_list.json())["initialized"])
        self.assertFalse(self.db_path.exists())

        r_gen = await self.client.post("/api/inspiration/topics/generate", json={})
        self.assertEqual(r_gen.status, 409)
        self.assertFalse(self.db_path.exists())

    async def test_review_invalid_status_400(self) -> None:
        _, topic_id = await self._init_scan_import()
        r = await self.client.post(
            f"/api/inspiration/topics/{topic_id}/review",
            json={"status": "not_a_status", "reviewer": "leo"},
        )
        self.assertEqual(r.status, 400)

    async def test_missing_0004_migration_signals_needs_migration(self) -> None:
        """若灵感库仅执行到 0003（缺少 inspiration_topics 表），必须显式返回 needs_migration=True 且 generate 返回 409。"""
        apply_inspiration_migrations(self.db)
        with self.db.write_tx() as conn:
            conn.execute("DROP TABLE inspiration_topics")

        r_list = await self.client.get("/api/inspiration/topics")
        self.assertEqual(r_list.status, 200)
        listing = await r_list.json()
        self.assertTrue(listing["initialized"])
        self.assertTrue(listing["needs_migration"])
        self.assertEqual(listing["items"], [])

        r_gen = await self.client.post("/api/inspiration/topics/generate", json={})
        self.assertEqual(r_gen.status, 409)
        gen = await r_gen.json()
        self.assertFalse(gen["ok"])
        self.assertTrue(gen["needs_migration"])

    async def test_video_task_slug_rejects_leading_or_trailing_hyphens(self) -> None:
        """收紧 slug 校验：禁止以连字符/下划线开头或结尾（防止中文文件名洗出 ---AI-10-------- 脏 slug）。"""
        apply_inspiration_migrations(self.db)
        for bad_slug in ("---AI-10--------", "-leading", "trailing-", "_bad_"):
            r = await self.client.post(
                "/api/video-tasks",
                json={"slug": bad_slug, "title": "测试标题"},
            )
            self.assertEqual(r.status, 400, f"Expected 400 for bad slug {bad_slug!r}")

        r_ok = await self.client.post(
            "/api/video-tasks",
            json={"slug": "ai-10-55a6fe", "title": "如何用 AI 10 倍速学会任何技能"},
        )
        self.assertEqual(r_ok.status, 201, f"Valid slug failed: {await r_ok.text()}")


if __name__ == "__main__":
    import unittest

    unittest.main()
