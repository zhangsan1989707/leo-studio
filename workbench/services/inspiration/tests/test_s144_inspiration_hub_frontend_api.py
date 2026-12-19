"""S1.4.4 Inspiration Hub frontend integration — end-to-end API contract tests.

走真实 aiohttp route handler（`setup_inspiration_routes`），用临时数据库与临时收件箱，
完整复现前端「灵感中心」页面的调用闭环：

    收件箱素材 → 扫描(POST /scan) → 素材展示(GET /overview, /assets, /assets/{id})
    → 导出分析包(GET /prompt-pack) → 导入测试分析结果(POST /analysis/import)
    → 页面读取分析结果(GET /assets/{id}/analysis)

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


def _age_file(path: Path, seconds_ago: float = 10.0) -> None:
    ts = time.time() - seconds_ago
    os.utime(path, (ts, ts))


class TestS144InspirationFrontendE2E(AioHTTPTestCase):
    async def get_application(self) -> web.Application:
        self._tmp = tempfile.TemporaryDirectory(prefix="insp_s144_e2e_")
        self.root = Path(self._tmp.name)
        self.inbox = self.root / "inbox"
        self.inbox.mkdir()

        # 两个素材：一个正常 markdown（可提取文本），一个空文件（应被跳过为空内容）
        note = self.inbox / "note.md"
        note.write_text("# AI 选题笔记\n核心方法：先做验证再做增长。\n", encoding="utf-8")
        _age_file(note)
        empty = self.inbox / "empty.md"
        empty.write_text("", encoding="utf-8")
        _age_file(empty)

        self.db_path = self.root / "data" / "inspiration" / "inspiration.sqlite3"
        self.db = InspirationDB(self.db_path)

        app = web.Application()
        app[INSPIRATION_DB_KEY] = self.db
        app[INSPIRATION_INBOX_DIR_KEY] = self.inbox
        setup_inspiration_routes(app)
        return app

    async def tearDownAsync(self) -> None:
        await super().tearDownAsync()
        self._tmp.cleanup()

    async def _init_and_scan(self) -> str:
        """初始化数据库并扫描收件箱，返回非空素材 note.md 的 asset_id。

        注意：list_assets 默认按 updated_at/created_at/asset_id 排序，素材较多时
        items[0] 可能是空文件 empty.md，导致 raw 预览断言拿到空文本。这里显式定位
        note.md，避免顺序依赖导致的偶发失败。
        """
        apply_inspiration_migrations(self.db)
        r = await self.client.post("/api/inspiration/scan", json={})
        self.assertEqual(r.status, 200, f"scan failed: {await r.text()}")
        scan = (await r.json())["scan"]
        self.assertEqual(scan["status"], "succeeded")
        self.assertGreaterEqual(scan["new_assets"], 1)
        aid = next(
            a["asset_id"]
            for a in InspirationAssetRepo(self.db).list_assets()["items"]
            if a["rel_path"] == "note.md"
        )
        return aid

    async def test_full_e2e_scan_to_analysis(self) -> None:
        aid = await self._init_and_scan()

        # 1. 收件箱扫描结果已在上一步验证；再验证扫描历史端点
        r_runs = await self.client.get("/api/inspiration/scan-runs?limit=20")
        self.assertEqual(r_runs.status, 200)
        runs = (await r_runs.json())
        self.assertTrue(runs["initialized"])
        self.assertGreaterEqual(len(runs["items"]), 1)

        # 2. 总览端点
        r_ov = await self.client.get("/api/inspiration/overview")
        self.assertEqual(r_ov.status, 200)
        ov = await r_ov.json()
        self.assertTrue(ov["initialized"])
        self.assertGreaterEqual(ov["total_assets"], 1)
        self.assertIn("latest_scan", ov)

        # 3. 素材列表（无筛选）
        r_list = await self.client.get("/api/inspiration/assets?limit=50&offset=0")
        self.assertEqual(r_list.status, 200)
        listing = await r_list.json()
        self.assertTrue(listing["initialized"])
        self.assertGreaterEqual(listing["total"], 1)
        self.assertGreaterEqual(len(listing["items"]), 1)

        # 3b. 素材列表（关键词筛选）
        r_q = await self.client.get("/api/inspiration/assets?q=AI")
        self.assertEqual(r_q.status, 200)
        self.assertGreaterEqual((await r_q.json())["total"], 1)

        # 3c. 素材列表（file_type 筛选）
        r_ft = await self.client.get("/api/inspiration/assets?file_type=markdown")
        self.assertEqual(r_ft.status, 200)
        self.assertGreaterEqual((await r_ft.json())["total"], 1)

        # 4. 素材详情端点
        r_det = await self.client.get(f"/api/inspiration/assets/{aid}")
        self.assertEqual(r_det.status, 200)
        detail = await r_det.json()
        self.assertEqual(detail["asset"]["asset_id"], aid)

        # 5. 原始文件预览端点
        r_raw = await self.client.get(f"/api/inspiration/assets/{aid}/raw")
        self.assertEqual(r_raw.status, 200)
        self.assertEqual(r_raw.headers.get("X-Content-Type-Options"), "nosniff")
        raw_text = await r_raw.text()
        self.assertIn("AI 选题笔记", raw_text)

        # 6. 导出外部智能体任务包
        r_pack = await self.client.get("/api/inspiration/prompt-pack?limit=20")
        self.assertEqual(r_pack.status, 200)
        pack = await r_pack.json()
        self.assertGreaterEqual(pack["count"], 1)
        self.assertIn(aid, pack["asset_ids"])
        self.assertIn("资产", pack["markdown"])

        # 7. 导入测试分析结果（模拟外部智能体返回）
        analysis_obj = {
            "summary": "该笔记提出先用验证驱动增长的方法，值得转成选题。",
            "value_assessment": {
                "verdict": "WORTH_PRODUCING",
                "score": 0.82,
                "why": "方法论可复用，受众有真实痛点",
            },
            "growth_opportunities": [
                {
                    "target_platform": "wechat_channels",
                    "topic_title": "为什么你越努力越没流量：先验证再增长",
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
        r_imp = await self.client.post(
            "/api/inspiration/analysis/import",
            json={
                "batch_id": pack["batch_id"],
                "model_name": "claude-web",
                "results": [
                    {
                        "asset_id": aid,
                        "analysis": analysis_obj,
                    }
                ],
            },
        )
        self.assertEqual(r_imp.status, 200)
        imp = (await r_imp.json())
        self.assertEqual(imp["import"]["imported_count"], 1)
        self.assertEqual(imp["import"]["failed_count"], 0)
        self.assertEqual(imp["import"]["imported"][0]["provider"], "external_agent")

        # 8. 页面读取分析结果（选题沉淀展示依赖此端点）
        r_an = await self.client.get(f"/api/inspiration/assets/{aid}/analysis")
        self.assertEqual(r_an.status, 200)
        an = await r_an.json()
        self.assertIsNotNone(an["latest_run"])
        self.assertEqual(an["latest_run"]["value_verdict"], "WORTH_PRODUCING")
        kinds = {i["insight_kind"] for i in an["insights"]}
        self.assertIn("growth_opportunity", kinds)
        self.assertIn("viral_angle", kinds)

        # 9. 幂等：重复导入同一结果（raw JSON 哈希一致）应被跳过
        r_imp2 = await self.client.post(
            "/api/inspiration/analysis/import",
            json={
                "batch_id": pack["batch_id"],
                "model_name": "claude-web",
                "results": [
                    {
                        "asset_id": aid,
                        "analysis": analysis_obj,
                    }
                ],
            },
        )
        self.assertEqual(r_imp2.status, 200)
        imp2 = (await r_imp2.json())
        self.assertEqual(imp2["import"]["skipped_duplicate_count"], 1)
        self.assertEqual(imp2["import"]["imported_count"], 0)

    async def test_dry_run_does_not_write_db(self) -> None:
        # dry-run 扫描不应初始化数据库
        r = await self.client.post("/api/inspiration/scan", json={"dry_run": True})
        self.assertEqual(r.status, 200)
        body = await r.json()
        self.assertTrue(body["dry_run"])
        self.assertFalse(self.db_path.exists())

    async def test_scan_requires_initialized_db(self) -> None:
        # 未初始化数据库时，正式扫描应返回 409
        r = await self.client.post("/api/inspiration/scan", json={})
        self.assertEqual(r.status, 409)


if __name__ == "__main__":
    import unittest

    unittest.main()
