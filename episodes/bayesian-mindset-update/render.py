#!/opt/homebrew/bin/python3.13
"""NO.05: bayesian-mindset-update — 贝叶斯定理：高手为什么敢改主意."""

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

SLUG = "bayesian-mindset-update"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG

BEATS = [
    {
        "id": "b01",
        "chapter": "认知数学 · 01",
        "headline": "为什么越聪明的人，越敢改主意",
        "narration": "很多人觉得，推翻自己之前的判断很丢脸。但在概率论里，最顶尖的决策大脑，恰恰最擅长随时推翻自己。",
        "sub": "很多人觉得推翻旧判断很丢脸\n但顶尖决策大脑，恰恰最擅长随时更新",
        "highlight": "随时更新",
    },
    {
        "id": "b02",
        "chapter": "贝叶斯定理 · 02",
        "headline": "1763 年，一条改变世界的公式",
        "narration": "1763年发表的贝叶斯定理，只讲了一件极其朴素的事：你一开始的判断叫先验概率，它只是一份随时等待修改的草稿。",
        "sub": "1763 年贝叶斯定理的核心极其朴素\n最初的判断，只是一份待修改的草稿",
        "highlight": "待修改的草稿",
    },
    {
        "id": "b03",
        "chapter": "动态收敛 · 03",
        "headline": "每多一条新证据，曲线就更准一步",
        "narration": "每当你收集到一条新证据，就不带情绪地更新一次概率分布。证据越多，模糊宽平的曲线就会不断收窄，精准逼近真相。",
        "sub": "每多一条新证据，就更新一次分布\n模糊的曲线不断收窄，精准逼近真相",
        "highlight": "精准逼近真相",
    },
    {
        "id": "b04",
        "chapter": "认知陷阱 · 04",
        "headline": "固执不是坚定，是拒绝接收新数据",
        "narration": "反过来，死守着十年前的旧观念不放，在算法里相当于把学习率锁死为零——哪怕世界变了，模型也永远停在原地。",
        "sub": "死守旧观念，等于把学习率锁死为零\n世界早已改变，判断却永远停在原地",
        "highlight": "学习率锁死为零",
    },
    {
        "id": "b05",
        "chapter": "思维升级 · 05",
        "headline": "改变想法，不是打脸而是迭代",
        "narration": "所以当你发现昨天的自己想错了，别急着羞愧。那不是立场动摇，而是你刚刚用新证据，把自己升级到了新版本。",
        "sub": "发现昨天想错了，不必急着羞愧\n那不是摇摆，而是你升级到了新版本",
        "highlight": "升级到了新版本",
    },
    {
        "id": "b06",
        "chapter": "终身校准 · 06",
        "headline": "带着草稿出发，在路上校准方向",
        "narration": "人生从来没有一锤定音的标准答案。允许自己随时修正，敢于承认我看错了，你就会越走越清醒。",
        "sub": "允许自己随时修正，敢于承认看错了\n带着草稿出发，在路上校准方向",
        "highlight": "在路上校准方向",
    },
]


def draw_gaussian(d: ImageDraw.ImageDraw, x0: int, x1: int, y_base: int, mu: float, sigma: float, height: float, color: tuple, width: int = 5):
    pts = []
    for i in range(90):
        u = i / 89.0
        px = x0 + (x1 - x0) * u
        val = math.exp(-0.5 * ((u - mu) / sigma) ** 2)
        py = y_base - val * height
        pts.append((px, py))
    d.line(pts, fill=color, width=width)


def render_stage(canvas: Image.Image, bid: str, bt: float, bdur: float, t_abs: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    cx = W * 0.5
    p = clamp(bt / max(bdur, 0.1))
    x0, x1, y_base = 150, W - 150, 960

    if bid in ("b01", "b02", "b03"):
        # Axes
        d.line((x0, y_base, x1, y_base), fill=(*INK, 210), width=2)
        d.line((x0, y_base, x0, 440), fill=(*INK, 210), width=2)
        d.text((x0 + 10, 425), "概率密度 P(H|E)", font=font("zh", 22), fill=(*SLATE, 220))

        # Wide Prior Curve
        draw_gaussian(d, x0, x1, y_base, 0.36, 0.22, 180, (*SLATE, 155), width=3)
        d.text((x0 + 85, 745), "先验判断（草稿）", font=font("zh", 22), fill=(*SLATE, 225))

        if bid == "b02":
            # Formula card
            d.rounded_rectangle((190, 355, W - 190, 470), radius=12, fill=(242, 234, 218, 245), outline=(*AMBER, 220), width=2)
            f_eq = "P(H|E) = P(E|H) · P(H) / P(E)"
            d.text((cx - d.textlength(f_eq, font=font("en", 36)) * 0.5, 392), f_eq, font=font("en", 36), fill=(*INK, 250))

        if bid in ("b01", "b03"):
            ev_n = int(1 + ease_out(p) * 5) if bid == "b03" else 3
            mu = 0.36 + (0.68 - 0.36) * (ev_n / 5.0)
            sig = 0.22 - 0.145 * (ev_n / 5.0)
            ht = 180 + 250 * (ev_n / 5.0)
            draw_gaussian(d, x0, x1, y_base, mu, sig, ht, (*CINNABAR, 245), width=6)
            # Evidence dots on x-axis
            for i in range(ev_n):
                ex = x0 + (x1 - x0) * (0.62 + (i - 2) * 0.03)
                d.ellipse((ex - 7, y_base - 7, ex + 7, y_base + 7), fill=(*AMBER, 250), outline=(*INK, 220), width=2)
            d.text((x0 + (x1 - x0) * mu - 85, y_base - ht - 42), f"后验更新（{ev_n} 条新证据）", font=font("zh", 24), fill=(*CINNABAR, 245))

        d.rounded_rectangle((130, 1085, W - 130, 1185), radius=10, fill=(242, 234, 218, 240), outline=(*RULE, 220), width=2)
        t = "新证据持续输入 → 认知曲线向真相精准收敛"
        d.text((cx - d.textlength(t, font=font("zh", 28)) * 0.5, 1118), t, font=font("zh", 28), fill=(*INK, 245))

    elif bid == "b04":
        # Comparison cards: Frozen Model vs Bayesian Mind
        cards = [
            (400, "固执偏见（学习率 = 0）", "拒绝新数据 · 永远停在十年前的旧坐标", CINNABAR),
            (740, "贝叶斯思维（持续校准）", "吸纳新证据 · 每一轮迭代都离真相更近", TEAL),
        ]
        for cy, title, desc, col in cards:
            d.rounded_rectangle((120, cy, W - 120, cy + 230), radius=14, fill=(242, 234, 218, 245), outline=(*col, 220), width=3)
            d.text((160, cy + 48), title, font=font("zh", 34), fill=(*col, 245))
            d.text((160, cy + 124), desc, font=font("zh", 26), fill=(*INK, 235))

    else:
        # b05 & b06: Clean upward version steps + Red Seal
        steps = [("v1.0", "旧草稿"), ("v2.0", "新证据"), ("v3.0", "更清醒")]
        for i, (ver, lbl) in enumerate(steps):
            bx = 220 + i * 320
            by = 680 - i * 80
            col = SLATE if i < 2 else AMBER
            d.ellipse((bx - 64, by - 64, bx + 64, by + 64), fill=(*col, 235), outline=(*INK, 220), width=3)
            d.text((bx - d.textlength(ver, font=font("zh", 30)) * 0.5, by - 26), ver, font=font("zh", 30), fill=(252, 248, 242, 255))
            d.text((bx - d.textlength(lbl, font=font("zh", 22)) * 0.5, by + 12), lbl, font=font("zh", 22), fill=(252, 248, 242, 235))
            if i < 2:
                d.line((bx + 72, by - 18, bx + 248, by - 62), fill=(*INK, 190), width=4)
        t1 = "敢于承认看错了，才是真正的认知升级"
        d.text((cx - d.textlength(t1, font=font("zh", 34)) * 0.5, 860), t1, font=font("zh", 34), fill=(*INK, 245))
        if bid == "b06":
            sx0, sy0 = cx + 240, 1055
            d.rounded_rectangle((sx0, sy0, sx0 + 96, sy0 + 96), radius=10, outline=(*CINNABAR, 230), width=4)
            d.text((sx0 + 18, sy0 + 14), "校准", font=font("zh", 30), fill=(*CINNABAR, 230))
            d.text((sx0 + 18, sy0 + 50), "更新", font=font("zh", 30), fill=(*CINNABAR, 230))


def draw_cover_art(im67: Image.Image):
    d = ImageDraw.Draw(im67, "RGBA")
    x0, x1, yb = 150, 930, 880
    d.line((x0, yb, x1, yb), fill=(*INK, 220), width=3)
    draw_gaussian(d, x0, x1, yb, 0.34, 0.21, 180, (*SLATE, 165), width=4)
    draw_gaussian(d, x0, x1, yb, 0.68, 0.085, 360, (*CINNABAR, 245), width=8)
    d.text((225, 650), "旧判断（宽平）", font=font("zh", 26), fill=(*SLATE, 235))
    d.text((545, 480), "新证据收敛（精准）", font=font("zh", 28), fill=(*CINNABAR, 245))
    t = "P(H|E) · 带着草稿出发，在路上校准方向"
    d.text((540 - d.textlength(t, font=font("zh", 28)) * 0.5, 930), t, font=font("zh", 28), fill=(*INK, 240))


def main():
    render_atlas_episode(
        slug=SLUG,
        ep_dir=EP_DIR,
        out_dir=OUT_DIR,
        bgm_filename="neural_flow.mp3",
        masthead_left="科学图鉴 · 认知数学",
        masthead_right="NO.05 · 贝叶斯更新",
        source_footer="理论来源：Thomas Bayes (1763) 贝叶斯概率更新定理",
        science_beat_ids={"b01", "b02", "b03", "b04"},
        beats=BEATS,
        stage_fn=render_stage,
        cover_draw_fn=draw_cover_art,
        cover_badge="科学图鉴 · 认知数学",
        cover_l1="贝叶斯定理揭秘",
        cover_l2="高手为什么敢改主意",
        cover_sub="推翻旧判断不是打脸 · 是升级到新版本",
        short_title="高手为什么敢随时改主意",
        douyin_title="1763年贝叶斯定理：推翻昨天的自己不是打脸，而是用新证据升级大脑",
        desc_body=(
            "很多人觉得推翻自己之前的判断很丢脸；但在概率论里，最顶尖的决策大脑，恰恰最擅长随时推翻自己。\n\n"
            "1763 年发表的贝叶斯定理只讲了一件事：你最初的想法叫「先验概率」，它只是一份等待修改的草稿；每多一条新证据，就不带情绪地更新一次分布，让模糊的曲线不断收窄、逼近真相。\n\n"
            "发现昨天想错了不必羞愧——那不是立场摇摆，而是你刚刚把自己升级到了新版本。\n\n"
            "👍 认同「带着草稿出发，在路上校准」，点个「推荐」\n"
            "👉 转给那个总害怕自己做错决定的朋友\n"
            "💬 你最近一次「推翻自己旧想法」是因为什么事？"
        ),
        tags=["贝叶斯思维", "认知升级", "数学科普", "科学图鉴", "成长"],
        pinned_comment="💬 你有没有过推翻自己多年旧观念、反而豁然开朗的经历？",
        followup_comment="💡 固执不是坚定，而是把学习率锁死为零；真正的高手，随时欢迎新证据打脸。",
        seed=202605,
    )


if __name__ == "__main__":
    main()
