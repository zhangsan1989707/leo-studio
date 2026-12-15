#!/opt/homebrew/bin/python3.13
"""Lightweight regression smoke test for leo-studio workbench & core pipeline."""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "workbench"))
sys.path.insert(0, str(ROOT / "scripts"))


def test_episode_resolvers() -> None:
    from services.episodes import _build_starter_script, _resolve_final_mp4, _resolve_remotion_cover

    with tempfile.TemporaryDirectory() as tmpd:
        d = Path(tmpd)
        old_cov = d / "demo_cover.jpeg"
        old_cov.write_bytes(b"old")
        time.sleep(0.02)
        new_cov = d / "cover.png"
        new_cov.write_bytes(b"new")
        assert _resolve_remotion_cover(d, "demo").name == "cover.png", "cover.png should win over older _cover.jpeg"

        standalone = d / "demo.mp4"
        standalone.write_bytes(b"mp4")
        assert _resolve_final_mp4(d, "demo").name == "demo.mp4", "standalone <slug>.mp4 should be resolved"

        final = d / "demo_final.mp4"
        final.write_bytes(b"final")
        assert _resolve_final_mp4(d, "demo").name == "demo_final.mp4", "<slug>_final.mp4 should take precedence"

    starter_ai = _build_starter_script("demo-ai", "开源测试工具", "测试主题", "ai_tools", "short", "开源测试工具")
    assert "万星" not in str(starter_ai), "starter script should not contain deprecated 万星 template"
    starter_sci = _build_starter_script("demo-sci", "科普测试", "测试主题", "extreme_science", "short", "科普测试")
    assert "扣 1 或 2" not in str(starter_sci), "starter script should not contain deprecated 扣 1 或 2"


def test_cache_db_escape() -> None:
    from services import cache_db

    orig_db = cache_db.DB_PATH
    orig_conn = cache_db._CONN
    try:
        with tempfile.TemporaryDirectory() as tmpd:
            cache_db.DB_PATH = Path(tmpd) / "test_cache.sqlite3"
            cache_db._CONN = None
            cache_db.put_cached("/root/episodes/life_peak/script.json", "k1", {"slug": "life_peak"})
            cache_db.put_cached("/root/episodes/lifeXpeak/script.json", "k2", {"slug": "lifeXpeak"})
            cache_db.invalidate("life_peak")
            assert cache_db.get_cached("/root/episodes/life_peak/script.json", "k1") is None
            assert cache_db.get_cached("/root/episodes/lifeXpeak/script.json", "k2") == {"slug": "lifeXpeak"}, (
                "underscore in slug must not act as SQLite LIKE wildcard"
            )
            if cache_db._CONN is not None:
                cache_db._CONN.close()
                cache_db._CONN = None
    finally:
        cache_db.DB_PATH = orig_db
        cache_db._CONN = orig_conn


def test_commercial_renderer_cards() -> None:
    from core.commercial_renderer import build_scene_card_layer

    ep = {"shortTitle": "测试短标题", "title": "测试主标题"}
    cases = [
        {"type": "bignumber", "visual": {"kicker": "数据", "number": {"value": "1", "suffix": "美元", "label": "核心数据"}}},
        {"type": "timeline", "visual": {"kicker": "时间线", "events": [{"year": "2026", "title": "关键节点"}]}},
        {"type": "diagram", "visual": {"kicker": "对比", "diagram": {"stageTag": "架构", "lanes": [{"label": "新方案", "nodes": ["A", "B"], "tone": "accent"}]}}},
        {"type": "versus", "visual": {"kicker": "PK", "left": {"title": "旧", "value": "慢"}, "right": {"title": "新", "value": "快"}}},
        {"type": "hook", "visual": {"kicker": "钩子", "lines": [{"text": "第一行", "tone": "yellow"}]}},
        {"type": "quote", "visual": {"kicker": "原话", "quote": "一句关键原话", "author": "测试"}},
        {"type": "flow", "narration": "通用兜底文案展示", "visual": {"kicker": "流程", "title": "兜底标题"}},
    ]
    for sc in cases:
        layer = build_scene_card_layer(sc, ep)
        # Ensure foreground card pixels exist in the main body region (y=220..1250), not just the top kicker pill
        body_crop = layer.crop((0, 220, 1080, 1250))
        alpha_extrema = body_crop.getchannel("A").getextrema()
        assert alpha_extrema[1] > 0, f"commercial_renderer rendered blank body for scene type: {sc['type']}"


def test_publish_info() -> None:
    from core.publish_info import write_douyin_publish_info

    with tempfile.TemporaryDirectory() as tmpd:
        out_dir = Path(tmpd)
        (out_dir / "cover.png").write_bytes(b"png")
        ep = {
            "slug": "science-demo",
            "title": "为什么午饭后容易犯困？真相和血糖有关",
            "shortTitle": "午饭后犯困真相",
            "topic": "一分钟讲清餐后嗜睡机制",
            "contentTrack": "extreme_science",
            "tags": ["硬核科普", "涨知识", "冷知识"],
            "scenes": [{"type": "outro", "visual": {"question": "你午饭后最容易几点犯困？"}}],
        }
        info_path = write_douyin_publish_info(ep, out_dir)
        txt = info_path.read_text(encoding="utf-8")
        assert "out/science-demo/cover.png" in txt, "publish_info should reference cover.png when present"
        assert "X万星" not in txt, "publish_info should not contain deprecated X万星 checklist"
        assert "#GitHub 放首位" not in txt, "non-ai_tools track should not require #GitHub 放首位"
        assert "#硬核科普 #涨知识 #冷知识 " in txt, "hashtags must keep trailing half-width space"


def test_broll_fetcher_api() -> None:
    from core.broll_fetcher import generate_broll_from_images, has_black_or_flat_frames

    assert callable(has_black_or_flat_frames)
    assert callable(generate_broll_from_images)
    is_bad, reason = has_black_or_flat_frames(Path("/nonexistent_file_12345.mp4"))
    assert is_bad and reason == "file_too_small"


def main() -> None:
    tests = [
        test_episode_resolvers,
        test_cache_db_escape,
        test_commercial_renderer_cards,
        test_publish_info,
        test_broll_fetcher_api,
    ]
    for fn in tests:
        fn()
        print(f"PASS {fn.__name__}")
    print(f"ALL {len(tests)} SMOKE TESTS PASSED")


if __name__ == "__main__":
    main()
