#!/usr/bin/env python3
"""
Leo Studio 共享人性化写作审查单元测试与双端集成测试 (scripts/test_writing_audit.py)
"""

from __future__ import annotations

import copy
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from core.writing_audit import (  # noqa: E402
    audit_writing,
    load_writing_strategy,
    resolve_writing_profile,
)
from mp import pipeline as mp_pipeline  # noqa: E402
from toutiao import export as tt_export  # noqa: E402


class TestWritingAuditCore(unittest.TestCase):
    def setUp(self) -> None:
        self.strategy = load_writing_strategy()
        self.assertTrue(self.strategy.get("enabled"))

    def test_01_wechat_good_article_no_false_positive(self) -> None:
        """好文章防误伤：1次自然「不是…而是…」、单段210字深度分析、12处加粗、纯观点文无sourceUrl 均不误报。"""
        para_210 = "很多人把大模型降价理解成单纯的价格战，但从云厂商账本看，这背后牵动的是推理集群利用率与开发者生态粘性。过去一年里，真正卡住企业落地的从来不是模型能不能写出漂亮段落，而是调用成本和延迟稳定性在真实业务高峰期能不能扛住。一旦头部厂商把百万 Token 推理价压到盈亏平衡点附近，中小模型公司最先失去的其实是试错窗口期。"
        bolds = " ".join(f"**关键点{i}**" for i in range(1, 13))
        md = f"""# 为什么今年 AI 工具开始拼稳定而不是拼参数

{para_210}

{bolds}

如果你也在日常工作里长期用模型写方案，最明显的体感往往不是参数变大，而是工具链变顺手了。

你怎么看今年 AI 工具的分水岭？评论区扣 1 选稳定优先，扣 2 选新能力优先。
"""
        meta = {
            "title": "为什么今年 AI 工具开始拼稳定而不是拼参数",
            "track": "opinion_essay",
            "hasRealPersonOrEvent": False,
            "writingProfile": "wechat_deep_v1",
        }
        res = audit_writing("wechat", meta["title"], md, meta=meta, strategy=self.strategy)
        self.assertTrue(res["enabled"])
        self.assertEqual(res["profile"], "wechat_deep_v1")
        self.assertEqual(res["warnings"], [], f"不应误伤好文章，但得到告警: {res['warnings']}")
        self.assertEqual(res["score"], 100)
        self.assertEqual(res["grade"], "S")

    def test_02_wechat_deep_checks_trigger(self) -> None:
        """公众号深度检查生效：通稿开头、AI套话、机械排比、虚构经历、事实文缺sourceUrl 全部命中。"""
        md = """# 某大厂突发架构调整

近日，随着人工智能技术的飞速发展，消息一出圈子直接炸了。

首先，值得注意的是，这不仅改变了行业格局，更彻底改写了游戏规则。其次，昨天我专程去了一趟这家公司，我有个前同事偷偷告诉我，内部已经砍掉 40% 算力预算，涉及 12 亿美元支出，官方公告下周就会发。最后，总而言之，让我们拭目以待。
"""
        meta = {
            "title": "某大厂突发架构调整",
            "track": "bigtech_capital",
            "hasRealPersonOrEvent": True,
        }
        res = audit_writing("wechat", meta["title"], md, meta=meta, strategy=self.strategy)
        joined = "\n".join(res["warnings"])
        self.assertIn("通稿开头", joined)
        self.assertIn("去AI味提醒", joined)
        self.assertIn("真实性重点提醒", joined)
        self.assertIn("sourceUrl", joined)
        self.assertIn("套路化收束语", joined)
        self.assertLess(res["score"], 75)

    def test_03_fabricated_experience_allows_verified_first_hand(self) -> None:
        """真实一手经历显式标记 firstHandVerified=true 时不误报。"""
        md = "昨天我专程去了一趟发布会现场，记录了三组实测延迟数据。"
        res_unverified = audit_writing("toutiao", "现场实测", md, meta={"sourceUrl": "https://example.com"})
        self.assertTrue(any("真实性重点提醒" in w for w in res_unverified["warnings"]))

        res_verified = audit_writing(
            "toutiao",
            "现场实测",
            md,
            meta={"sourceUrl": "https://example.com", "firstHandVerified": True},
        )
        self.assertFalse(any("真实性重点提醒" in w for w in res_verified["warnings"]))

    def test_04_same_article_cross_platform_divergence(self) -> None:
        """同一篇文章按公众号与头条两套独立策略审查，产出差异化结果。"""
        para_200 = "这是一段两百字左右的深度分析段落，用来测试公众号与今日头条在段落长度与排版密度上的策略隔离效果。公众号读者习惯在早间深度阅读完整论点，两百字自然段配合小标题并不会造成压迫感；但头条信息流用户在碎片时间刷手机时，超过一百六十字的大段文字会显著抬高跳出率。因此系统必须保持公共去AI味底线共享，同时让两个平台的节奏阈值彼此独立。"
        bolds = " ".join(f"**重点{i}**" for i in range(1, 13))  # 12处加粗：公众号<=18通过，头条>8提醒
        md = f"{para_200}\n\n{bolds}\n\n结尾给出一句直接判断。"
        meta = {"track": "opinion_essay", "hasRealPersonOrEvent": False}

        wc_res = audit_writing("wechat", "同一篇测试文", md, meta=meta, strategy=self.strategy)
        tt_res = audit_writing("toutiao", "同一篇测试文", md, meta=meta, strategy=self.strategy)

        self.assertEqual(wc_res["profile"], "wechat_deep_v1")
        self.assertEqual(tt_res["profile"], "toutiao_news_v1")
        self.assertEqual(wc_res["warnings"], [])
        self.assertTrue(any("超过 160 字" in w for w in tt_res["warnings"]))
        self.assertTrue(any("正文加粗达 12 处" in w for w in tt_res["warnings"]))
        self.assertGreater(wc_res["score"], tt_res["score"])

    def test_05_writing_profile_resolution_and_override(self) -> None:
        """article.json 支持记录并覆盖 writingProfile。"""
        self.assertEqual(resolve_writing_profile("wechat", {}), "wechat_deep_v1")
        self.assertEqual(resolve_writing_profile("toutiao", {}), "toutiao_news_v1")
        self.assertEqual(
            resolve_writing_profile("wechat", {"writingProfile": "wechat_deep_v2_exp"}),
            "wechat_deep_v2_exp",
        )


class TestPipelineIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self.enabled_cfg = load_writing_strategy()
        self.disabled_cfg = copy.deepcopy(self.enabled_cfg)
        self.disabled_cfg["enabled"] = False

    def test_06_mp_pipeline_enabled_vs_disabled_fallback(self) -> None:
        """公众号管线集成：开启时启用深度检查；关闭总开关后无缝回退原有 9 词逻辑。"""
        with tempfile.TemporaryDirectory() as tmp:
            art_dir = Path(tmp)
            meta = {
                "title": "突发！某巨头深夜改写算力账本",
                "kind": "article",
                "tier": "A",
                "track": "bigtech_capital",
                "template": "modern_minimal",
                "scheduleDateBjt": "2026-12-28",
                "hasRealPersonOrEvent": False,
                "writingProfile": "wechat_deep_v1",
                "cover": {"bgUrl": "https://example.com/bg.jpg"},
            }
            # 含 PR 开头 + 虚构经历 + 1 个旧词「本质上」，验证开关差异
            body = (
                "近日，随着AI算力成本飙升，昨天我专程去了一趟机房现场。\n\n"
                + ("这是一段具体的行业成本拆解内容，围绕电力、机柜与推理账单展开。" * 45)
                + "\n\n本质上这件事还没结束。\n\n| 方案 | 成本 |\n| --- | --- |\n| A | 10元 |\n\n"
                + "![图1](https://example.com/1.png)\n![图2](https://example.com/2.png)\n![图3](https://example.com/3.png)\n\n"
                + "你站哪边？评论区扣 1 或扣 2。"
            )

            errs_on, warns_on, stats_on = mp_pipeline.validate_article(
                "unit-test-mp", meta=meta, md=body, art_dir=art_dir, writing_strategy=self.enabled_cfg
            )
            self.assertEqual(errs_on, [])
            self.assertTrue(stats_on["writingAuditEnabled"])
            self.assertEqual(stats_on["writingProfile"], "wechat_deep_v1")
            self.assertIsInstance(stats_on["writingScore"], int)
            self.assertTrue(any("真实性重点提醒" in w for w in warns_on))
            self.assertTrue(any("通稿开头" in w for w in warns_on))

            errs_off, warns_off, stats_off = mp_pipeline.validate_article(
                "unit-test-mp", meta=meta, md=body, art_dir=art_dir, writing_strategy=self.disabled_cfg
            )
            self.assertEqual(errs_off, [])
            self.assertFalse(stats_off["writingAuditEnabled"])
            self.assertIsNone(stats_off["writingScore"])
            # 回退旧逻辑：命中「本质上×1」，不会触发新增的虚构经历/通稿开头告警
            self.assertTrue(any("检测到少量 AI 味表达" in w for w in warns_off))
            self.assertFalse(any("真实性重点提醒" in w for w in warns_off))
            # 兼容旧版 stats 所有关键字段
            for key in ("wordCount", "imageCount", "missingImages", "aiFlavorHits", "dateCollisions"):
                self.assertIn(key, stats_off)
                self.assertIn(key, stats_on)

    def test_07_toutiao_pipeline_compat_and_toggle(self) -> None:
        """头条管线集成：保留原有评分/分级兼容，关闭总开关后原有逻辑正常工作。"""
        good_body = "\n\n".join([
            "今天直接聊一件事：实测 30 分钟后，新版离线模型在普通笔记本上的速度确实快了一截。",
            "先说价格和门槛。下载包 4.2GB，16GB 内存机器就能跑，每分钟大约输出 1800 字，日常整理会议纪要够用。",
            "再看短板。碰到复杂表格和多轮长代码时，还是会偶尔漏字段，不能直接拿去顶替主力开发工具。",
            "我的建议很直接：如果你只是写周报、理资料，先用免费本地版省订阅费；重度编码任务继续留给云端主力。",
        ] * 6)
        art_data = {
            "title": "实测4.2GB本地模型：16G笔记本能跑多快？",
            "track": "model_review",
            "sourceUrl": "https://example.com/release",
            "commentHook": "你平时会在本地跑小模型，还是直接全用云端？评论区聊聊。",
            "writingProfile": "toutiao_news_v1",
            "photos": [
                {"localName": f"0{i}.jpg", "url": f"https://example.com/{i}.jpg"}
                for i in range(1, 5)
            ],
        }
        img_audit = {
            "count": 4,
            "details": [{"src": f"assets/0{i}.jpg", "exists": True, "width": 1200, "height": 800, "hOverW": 0.67} for i in range(1, 5)],
            "missing": [],
            "lowRes": [],
            "extremeVertical": [],
            "coverOk": True,
            "coverSize": "1280x720",
        }
        wc = tt_export._count_cn_words(good_body)

        comp_on = tt_export._audit_compliance(
            art_data["title"], good_body, wc, art_data, img_audit, "toutiao_closeup", writing_strategy=self.enabled_cfg
        )
        comp_off = tt_export._audit_compliance(
            art_data["title"], good_body, wc, art_data, img_audit, "toutiao_closeup", writing_strategy=self.disabled_cfg
        )

        # 验证原有字段 100% 保留且分数/分级兼容
        for key in ("status", "qualityScore", "qualityGrade", "errors", "warnings", "eligibleForExclusive"):
            self.assertIn(key, comp_on)
            self.assertIn(key, comp_off)

        self.assertEqual(comp_on["qualityScore"], 100)
        self.assertEqual(comp_on["qualityGrade"], "S")
        self.assertEqual(comp_on["writingProfile"], "toutiao_news_v1")
        self.assertTrue(comp_on["writingAuditEnabled"])

        self.assertEqual(comp_off["qualityScore"], 100)
        self.assertEqual(comp_off["qualityGrade"], "S")
        self.assertFalse(comp_off["writingAuditEnabled"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
