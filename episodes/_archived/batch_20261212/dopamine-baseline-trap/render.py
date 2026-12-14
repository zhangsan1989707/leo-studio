#!/opt/homebrew/bin/python3.13
"""NO.03: dopamine-baseline-trap — 为什么越刷手机越觉得空虚 (Dopamine Homeostasis)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _atlas_vertical_lib import (
    AMBER,
    CINNABAR,
    EARTH_BLUE,
    INK,
    PLATE,
    ROOT,
    RULE,
    SLATE,
    TEAL,
    W,
    clamp,
    ease_io,
    ease_out,
    font,
    render_atlas_episode,
)

SLUG = "dopamine-baseline-trap"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG

BEATS = [
    {
        "id": "b01",
        "chapter": "大脑奖赏 · 01",
        "headline": "为什么越刷手机，反而越空虚",
        "narration": "你有没有过这种体验：本来只想躺着刷十分钟短视频放松，结果一刷两小时，放下手机那一刻，心里却比没刷之前更空虚？",
        "sub": "本来只想刷十分钟放松一下\n放下手机却比没刷之前更空虚",
        "highlight": "更空虚",
    },
    {
        "id": "b02",
        "chapter": "多巴胺基线 · 02",
        "headline": "快乐不是直线，而是一架天平",
        "narration": "斯坦福成瘾医学专家安娜伦布克指出：大脑里的快乐与痛苦，共用同一架天平。任何瞬间拉高多巴胺的刺激，都会触发反向代偿。",
        "sub": "大脑里的快乐与痛苦共用同一架天平\n瞬间飙升的刺激，必然触发反向代偿",
        "highlight": "反向代偿",
    },
    {
        "id": "b03",
        "chapter": "基线跌落 · 03",
        "headline": "冲得越猛，跌得比基线更低",
        "narration": "高频刷屏让多巴胺瞬间飙到百分之一百八，但刺激一停，它不会回到平稳线，而是狠狠跌到基线以下，只剩百分之六十二。",
        "sub": "刺激一停，多巴胺不会回到平稳线\n而是狠狠跌穿基线，带来强烈空虚感",
        "highlight": "狠狠跌穿基线",
    },
    {
        "id": "b04",
        "chapter": "阈值麻木 · 04",
        "headline": "廉价多巴胺，透支了明天的快乐",
        "narration": "久而久之，你对读书、散步、做饭这些慢节奏的快乐彻底失去耐心，必须靠更强的刺激才能勉强回到正常情绪。",
        "sub": "廉价刺激透支了大脑的快乐阈值\n让你对读书与散步渐渐失去耐心",
        "highlight": "透支了大脑的快乐阈值",
    },
    {
        "id": "b05",
        "chapter": "温和修复 · 05",
        "headline": "把感知力找回来的真正方法",
        "narration": "想让天平重新稳住，不需要用意志力死扛，只需要每天留出三十分钟离线时间：散步、晒太阳、读几页纸质书。",
        "sub": "每天留出三十分钟离线时间\n散步、晒太阳、读几页纸质书",
        "highlight": "三十分钟离线时间",
    },
    {
        "id": "b06",
        "chapter": "找回生活 · 06",
        "headline": "慢一点，快乐才会重新长出来",
        "narration": "真正的放松不是被信息流灌满，而是让大脑安静下来。今晚睡前半小时，试着把手机放远一点吧。",
        "sub": "真正的放松，是让大脑安静下来\n今晚睡前半小时，把手机放远一点吧",
        "highlight": "把手机放远一点吧",
    },
]


def draw_dopamine_chart(canvas: Image.Image, prog: float, mode: str = "crash"):
    d = ImageDraw.Draw(canvas, "RGBA")
    x0, y0, x1, y1 = 150, 410, W - 130, 1020
    base_y = 735
    d.line((x0, y1, x1, y1), fill=(*INK, 200), width=2)
    d.line((x0, y1, x0, y0), fill=(*INK, 200), width=2)
    # Dashed baseline 100%
    for xx in range(x0, x1, 20):
        d.line((xx, base_y, min(xx + 10, x1), base_y), fill=(*SLATE, 180), width=2)
    d.text((x0 + 10, base_y - 34), "正常多巴胺基线 (100%)", font=font("zh", 22), fill=(*SLATE, 230))
    d.text((x0 - 16, y0 - 38), "愉悦度", font=font("zh", 22), fill=(*SLATE, 220))

    steps = max(2, int(90 * clamp(prog)))
    pts = []
    for i in range(steps):
        u = i / 89.0
        px = x0 + (x1 - x0) * u
        if mode == "crash":
            # Sharp spike then deep crash below baseline
            val = 0.0
            if u < 0.35:
                val = math.sin((u / 0.35) * math.pi) * 265
            else:
                v2 = (u - 0.35) / 0.65
                val = -195 * math.sin(min(1.0, v2 * 1.4) * math.pi * 0.5) * math.exp(-0.55 * v2)
            py = base_y - val
        else:
            # Gentle steady lift above baseline (slow dopamine)
            py = base_y + 110 * math.exp(-4.0 * u) - 115 * (1.0 - math.exp(-3.0 * u))
        pts.append((px, py))

    col = CINNABAR if mode == "crash" else TEAL
    d.line(pts, fill=(*col, 245), width=6)
    ex, ey = pts[-1]
    d.ellipse((ex - 9, ey - 9, ex + 9, ey + 9), fill=(*col, 255))


def render_stage(canvas: Image.Image, bid: str, bt: float, bdur: float, t_abs: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    cx = W * 0.5
    p = clamp(bt / max(bdur, 0.1))

    if bid == "b01":
        draw_dopamine_chart(canvas, 0.25 + 0.75 * ease_out(p), mode="crash")
        d.rounded_rectangle((140, 1085, W - 140, 1185), radius=10, fill=(242, 234, 218, 240), outline=(*RULE, 220), width=2)
        t = "刷屏高峰后，大脑会出现明显的「情绪赤字」"
        d.text((cx - d.textlength(t, font=font("zh", 28)) * 0.5, 1118), t, font=font("zh", 28), fill=(*INK, 245))

    elif bid == "b02":
        # Pleasure-Pain Balance Seesaw
        tilt = math.sin(p * math.pi * 1.5) * 16.0
        rad = math.radians(tilt)
        cy = 720
        # Fulcrum triangle
        d.polygon([(cx, cy + 10), (cx - 42, cy + 95), (cx + 42, cy + 95)], fill=(*INK, 230))
        dx, dy = math.cos(rad) * 290, math.sin(rad) * 290
        d.line((cx - dx, cy - dy, cx + dx, cy + dy), fill=(*INK, 245), width=10)
        # Left weight (Pleasure) & Right weight (Pain)
        d.rounded_rectangle((cx - dx - 85, cy - dy - 86, cx - dx + 85, cy - dy - 10), radius=12, fill=(*AMBER, 235))
        d.text((cx - dx - 54, cy - dy - 64), "即时快感", font=font("zh", 28), fill=(252, 248, 242, 255))
        d.rounded_rectangle((cx + dx - 85, cy + dy - 86, cx + dx + 85, cy + dy - 10), radius=12, fill=(*CINNABAR, 235))
        d.text((cx + dx - 54, cy + dy - 64), "空虚代偿", font=font("zh", 28), fill=(252, 248, 242, 255))
        t = "多巴胺天平：快感压下多少，代偿就会弹回多少"
        d.text((cx - d.textlength(t, font=font("zh", 28)) * 0.5, 1060), t, font=font("zh", 28), fill=(*SLATE, 235))

    elif bid in ("b03", "b04"):
        draw_dopamine_chart(canvas, 1.0, mode="crash")
        # Peak & Trough callouts
        d.rounded_rectangle((220, 445, 470, 515), radius=8, fill=(*AMBER, 235))
        d.text((246, 464), "瞬间飙升 +180%", font=font("zh", 26), fill=(252, 248, 242, 255))
        d.rounded_rectangle((610, 895, 895, 965), radius=8, fill=(*CINNABAR, 235))
        d.text((634, 914), "跌穿基线 → 62%", font=font("zh", 26), fill=(252, 248, 242, 255))
        d.rounded_rectangle((140, 1085, W - 140, 1185), radius=10, fill=(242, 234, 218, 240), outline=(*CINNABAR, 180), width=2)
        t = "越刷越空虚，是因为你掉进了基线以下的低谷"
        d.text((cx - d.textlength(t, font=font("zh", 28)) * 0.5, 1118), t, font=font("zh", 28), fill=(*CINNABAR, 245))

    elif bid == "b05":
        draw_dopamine_chart(canvas, ease_out(p), mode="recover")
        d.rounded_rectangle((140, 1085, W - 140, 1185), radius=10, fill=(242, 234, 218, 240), outline=(*TEAL, 200), width=2)
        t = "散步 · 晒太阳 · 纸质阅读 → 基线稳步回升"
        d.text((cx - d.textlength(t, font=font("zh", 28)) * 0.5, 1118), t, font=font("zh", 28), fill=(*TEAL, 245))

    else:
        # Calm offline journal closing
        d.ellipse((cx - 120, 560 - 120, cx + 120, 560 + 120), fill=(248, 234, 200, 245), outline=(*AMBER, 220), width=3)
        d.text((cx - 66, 540), "30 分钟", font=font("zh", 38), fill=(*INK, 245))
        t1 = "把安静还给大脑，快乐才会长回来"
        d.text((cx - d.textlength(t1, font=font("zh", 34)) * 0.5, 775), t1, font=font("zh", 34), fill=(*INK, 245))
        sx0, sy0 = cx + 240, 1055
        d.rounded_rectangle((sx0, sy0, sx0 + 96, sy0 + 96), radius=10, outline=(*CINNABAR, 230), width=4)
        d.text((sx0 + 18, sy0 + 14), "离线", font=font("zh", 30), fill=(*CINNABAR, 230))
        d.text((sx0 + 18, sy0 + 50), "回甘", font=font("zh", 30), fill=(*CINNABAR, 230))


def draw_cover_art(im67: Image.Image):
    d = ImageDraw.Draw(im67, "RGBA")
    x0, x1, by = 150, 930, 720
    for xx in range(x0, x1, 20):
        d.line((xx, by, min(xx + 10, x1), by), fill=(*SLATE, 180), width=3)
    pts = []
    for i in range(80):
        u = i / 79.0
        px = x0 + (x1 - x0) * u
        val = math.sin((u / 0.35) * math.pi) * 200 if u < 0.35 else -165 * math.sin(min(1.0, ((u - 0.35) / 0.65) * 1.4) * math.pi * 0.5)
        pts.append((px, by - val))
    d.line(pts, fill=(*CINNABAR, 245), width=8)
    d.text((235, 480), "刷屏高峰 +180%", font=font("zh", 28), fill=(*AMBER, 245))
    d.text((610, 880), "跌穿基线 62%", font=font("zh", 28), fill=(*CINNABAR, 245))


def main():
    render_atlas_episode(
        slug=SLUG,
        ep_dir=EP_DIR,
        out_dir=OUT_DIR,
        bgm_filename="future_minimal.mp3",
        masthead_left="科学图鉴 · 行为神经",
        masthead_right="NO.03 · 多巴胺基线",
        source_footer="数据来源：Anna Lembke (Stanford)《多巴胺国度》愉悦-痛苦天平机制",
        science_beat_ids={"b01", "b02", "b03", "b04", "b05"},
        beats=BEATS,
        stage_fn=render_stage,
        cover_draw_fn=draw_cover_art,
        cover_badge="科学图鉴 · 行为神经",
        cover_l1="为什么越刷手机",
        cover_l2="反而越觉得空虚",
        cover_sub="多巴胺跌穿基线 · 廉价刺激透支了快乐",
        short_title="为什么越刷手机越觉得空虚",
        douyin_title="斯坦福神经科学：刷完手机更空虚不是自律差，是多巴胺跌穿了基线",
        desc_body=(
            "本来只想刷十分钟放松一下，结果一刷两小时，放下手机却比没刷之前更空虚？\n\n"
            "斯坦福成瘾医学专家安娜·伦布克指出：大脑里的快乐与痛苦共用同一架天平。高频刷屏把多巴胺瞬间推高后，刺激一停，多巴胺不会回到正常线，而是狠狠跌穿基线，制造出强烈的空虚感与疲惫感。\n\n"
            "想把感知力找回来，每天只需留出 30 分钟离线时间：散步、晒太阳、读几页纸质书。今晚睡前半小时，试着把手机放远一点吧。\n\n"
            "👍 决定今晚早点放下手机，点个「推荐」\n"
            "👉 转给那个总说“刷手机越刷越累”的朋友\n"
            "💬 你每天屏幕使用时间大概几小时？评论区报个数"
        ),
        tags=["多巴胺", "脑科学", "戒手机", "科学图鉴", "自我提升"],
        pinned_comment="💬 敢不敢看一眼今天的「屏幕使用时间」？评论区报个数互相监督。",
        followup_comment="💡 真正的休息不是把大脑塞满信息流，而是允许自己安静放空二十分钟。",
        seed=202603,
    )


if __name__ == "__main__":
    main()
