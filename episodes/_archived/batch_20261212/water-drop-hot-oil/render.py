#!/opt/homebrew/bin/python3.13
"""NO.11: water-drop-hot-oil — 为什么水滴落进油锅会瞬间炸开."""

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
    ease_out,
    font,
    render_atlas_episode,
)

SLUG = "water-drop-hot-oil"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG

BEATS = [
    {
        "id": "b01",
        "chapter": "厨房物理 · 01",
        "headline": "一滴冷水，为什么能让热油锅瞬间炸开",
        "narration": "同样是一滴冷水，落进水杯里悄无声息，可一旦滴进滚烫的油锅，瞬间就会劈里啪啦剧烈炸开。背后其实是两个残酷的物理数字。",
        "sub": "一滴冷水落进水杯悄无声息\n滴进热油锅，却会瞬间剧烈炸开",
        "highlight": "瞬间剧烈炸开",
    },
    {
        "id": "b02",
        "chapter": "密度与沸点 · 02",
        "headline": "水比油重，直接沉进 180℃ 锅底",
        "narration": "第一，水的密度大于食用油，水滴一落进去就会迅速沉底；第二，热油温度通常超过一百八十度，远高于水一百度就会沸腾的临界点。",
        "sub": "水密度大于油，迅速沉入 180℃+ 锅底\n瞬间远超水 100℃ 的沸腾临界点",
        "highlight": "180℃+ 锅底",
    },
    {
        "id": "b03",
        "chapter": "1600 倍膨胀 · 03",
        "headline": "千分之一秒汽化，体积暴涨 1600 倍",
        "narration": "沉底的水滴在千分之一秒内瞬间汽化，体积骤然膨胀一千六百倍，像一枚微型炸弹一样冲破油层，把滚烫的油花四处掀翻。",
        "sub": "沉底水滴瞬间汽化，体积暴涨 1,600 倍\n冲破油层，把滚烫油花四处掀翻",
        "highlight": "暴涨 1,600 倍",
    },
    {
        "id": "b04",
        "chapter": "情绪隐喻 · 04",
        "headline": "人的情绪炸裂，从来不是因为那滴水",
        "narration": "成年人的情绪崩溃其实一模一样。外人只看见你因为一句小话、一件小事突然发火，却没看见那之前，你的情绪油锅早就默默烧到了两百度。",
        "sub": "外人只看见你因为一件小事突然发火\n却没看见你的油锅早就默默烧到了临界点",
        "highlight": "烧到了临界点",
    },
    {
        "id": "b05",
        "chapter": "提前降温 · 05",
        "headline": "别等滚烫到极限，才怪自己脾气差",
        "narration": "压抑越久、隐忍越多，油温就越高。真正成熟的自我保护，不是强忍着不炸，而是在锅还没滚烫之前，就及时关小火、替自己降降温。",
        "sub": "真正成熟的自我保护，不是强忍到爆炸\n而是在滚烫之前，及时替自己关小火降温",
        "highlight": "及时替自己关小火",
    },
    {
        "id": "b06",
        "chapter": "温柔关照 · 06",
        "headline": "感觉快撑不住时，允许自己先歇一会儿",
        "narration": "如果你最近一点小事就想发火或想哭，别责怪自己太脆弱——那只是身体在提醒你，该给自己降降温、好好歇一会儿了。",
        "sub": "最近一点小事就想发火或落泪，别自责\n那是身体提醒你：该给自己降降温了",
        "highlight": "该给自己降降温了",
    },
]


def render_stage(canvas: Image.Image, bid: str, bt: float, bdur: float, t_abs: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    cx = W * 0.5
    p = clamp(bt / max(bdur, 0.1))

    if bid in ("b01", "b02", "b03"):
        # Cross-section of a hot oil pan (180°C)
        px0, py0, px1, py1 = 190, 560, W - 190, 960
        # Oil layer
        d.rounded_rectangle((px0, py0 + 80, px1, py1), radius=24, fill=(242, 198, 92, 175))
        # Pan outline
        d.line((px0, py0, px0, py1 - 24), fill=(*INK, 235), width=6)
        d.line((px1, py0, px1, py1 - 24), fill=(*INK, 235), width=6)
        d.line((px0, py1, px1, py1), fill=(*INK, 235), width=6)

        d.text((px0 + 26, py0 + 102), "热油层：180℃+（密度 0.9）", font=font("zh", 24), fill=(*CINNABAR, 240))

        if bid == "b01":
            # Dropping water droplet
            dy = 410 + ease_out(p) * 260
            d.ellipse((cx - 18, dy - 22, cx + 18, dy + 22), fill=(*EARTH_BLUE, 245), outline=(*INK, 210), width=2)
            d.text((cx + 32, dy - 14), "冷水滴（100℃沸点）", font=font("zh", 24), fill=(*EARTH_BLUE, 245))
        elif bid == "b02":
            # Sinking to bottom of pan
            dy = 660 + ease_out(p) * 255
            d.ellipse((cx - 18, dy - 18, cx + 18, dy + 18), fill=(*EARTH_BLUE, 245), outline=(*INK, 210), width=2)
            d.text((cx + 30, dy - 14), "密度 1.0 > 0.9 · 迅速沉底", font=font("zh", 24), fill=(*EARTH_BLUE, 245))
        else:
            # 1600x steam explosion burst!
            r_exp = 30 + ease_out(p) * 210
            d.ellipse((cx - r_exp, 900 - r_exp, cx + r_exp, 900 + r_exp), outline=(*CINNABAR, 235), width=6)
            for k in range(10):
                ang = -math.pi * (0.15 + 0.7 * (k / 9.0))
                sx = cx + math.cos(ang) * (90 + 220 * ease_out(p))
                sy = 820 + math.sin(ang) * (120 + 280 * ease_out(p))
                d.ellipse((sx - 10, sy - 10, sx + 10, sy + 10), fill=(*CINNABAR, 235))
            d.rounded_rectangle((220, 365, W - 220, 465), radius=12, fill=(*CINNABAR, 235))
            t_ex = "瞬间汽化 · 体积暴涨 1,600 倍！"
            d.text((cx - d.textlength(t_ex, font=font("zh", 34)) * 0.5, 394), t_ex, font=font("zh", 34), fill=(252, 248, 242, 255))

        d.rounded_rectangle((130, 1085, W - 130, 1185), radius=10, fill=(242, 234, 218, 240), outline=(*RULE, 220), width=2)
        t = "不是水滴威力大，而是油锅早已滚烫到 180℃+"
        d.text((cx - d.textlength(t, font=font("zh", 28)) * 0.5, 1118), t, font=font("zh", 28), fill=(*INK, 245))

    else:
        # Emotional Thermometer Gauge cooling down from 180°C (b04) -> calm 37°C (b05/b06)
        cool = 0.0 if bid == "b04" else ease_out(p)
        temp_now = int(185 - 148 * cool)
        bar_h = int(420 * (temp_now / 200.0))
        bx = cx - 45
        d.rounded_rectangle((bx, 420, bx + 90, 860), radius=45, fill=(235, 226, 212, 245), outline=(*INK, 220), width=3)
        col = CINNABAR if temp_now > 100 else TEAL
        d.rounded_rectangle((bx + 12, 850 - bar_h, bx + 78, 850), radius=33, fill=(*col, 235))
        t_tmp = f"当前情绪温度：{temp_now}℃"
        d.text((cx - d.textlength(t_tmp, font=font("zh", 36)) * 0.5, 900), t_tmp, font=font("zh", 36), fill=(*col, 245))
        t2 = "在滚烫到临界点之前，先替自己关小火"
        d.text((cx - d.textlength(t2, font=font("zh", 28)) * 0.5, 965), t2, font=font("zh", 28), fill=(*SLATE, 235))
        if bid == "b06":
            sx0, sy0 = cx + 240, 1055
            d.rounded_rectangle((sx0, sy0, sx0 + 96, sy0 + 96), radius=10, outline=(*CINNABAR, 230), width=4)
            d.text((sx0 + 18, sy0 + 14), "降温", font=font("zh", 30), fill=(*CINNABAR, 230))
            d.text((sx0 + 18, sy0 + 50), "歇息", font=font("zh", 30), fill=(*CINNABAR, 230))


def draw_cover_art(im67: Image.Image):
    d = ImageDraw.Draw(im67, "RGBA")
    px0, py0, px1, py1 = 210, 580, 870, 880
    d.rounded_rectangle((px0, py0 + 60, px1, py1), radius=20, fill=(242, 198, 92, 185))
    d.line((px0, py0, px0, py1), fill=(*INK, 235), width=6)
    d.line((px1, py0, px1, py1), fill=(*INK, 235), width=6)
    d.line((px0, py1, px1, py1), fill=(*INK, 235), width=6)
    # Splash dots
    for k in range(8):
        ang = -math.pi * (0.18 + 0.64 * (k / 7.0))
        sx = 540 + math.cos(ang) * 210
        sy = 710 + math.sin(ang) * 210
        d.ellipse((sx - 11, sy - 11, sx + 11, sy + 11), fill=(*CINNABAR, 240))
    d.ellipse((540 - 24, 780 - 24, 540 + 24, 780 + 24), fill=(*EARTH_BLUE, 245))
    t = "瞬间汽化膨胀 1,600 倍 · 热油早已滚烫"
    d.text((540 - d.textlength(t, font=font("zh", 28)) * 0.5, 935), t, font=font("zh", 28), fill=(*CINNABAR, 245))


def main():
    render_atlas_episode(
        slug=SLUG,
        ep_dir=EP_DIR,
        out_dir=OUT_DIR,
        bgm_filename="suspense_reveal.mp3",
        masthead_left="科学图鉴 · 热力学",
        masthead_right="NO.11 · 沸点临界",
        source_footer="物理原理：水的汽化膨胀比（100℃ 液态水→水蒸气约 1600 倍体积膨胀）",
        science_beat_ids={"b01", "b02", "b03"},
        beats=BEATS,
        stage_fn=render_stage,
        cover_draw_fn=draw_cover_art,
        cover_badge="科学图鉴 · 热力学",
        cover_l1="一滴水落进油锅",
        cover_l2="为什么会瞬间炸开",
        cover_sub="情绪炸裂不是因为小事 · 是你早就滚烫了",
        short_title="为什么水滴进油锅会炸开",
        douyin_title="热力学里的情绪真相：水滴进180℃油锅暴涨1600倍，成年人崩溃从不是因为小事",
        desc_body=(
            "同样一滴冷水，落进水杯悄无声息，滴进热油锅却瞬间炸开——因为水比油重会迅速沉底，而 180℃+ 的热油远超水 100℃ 的沸点，水滴在千分之一秒内汽化膨胀 1,600 倍，瞬间掀翻油花。\n\n"
            "成年人的情绪崩溃其实一模一样：外人只看见你因为一件小事突然发火，却没看见那之前，你的情绪油锅早就默默烧到了临界点。\n\n"
            "别责怪自己脾气差，感觉快撑不住时，记得先替自己关小火、好好降降温。\n\n"
            "👍 今天记得先照顾好自己的情绪，点个「推荐」\n"
            "👉 转给那个最近压力大到快绷不住的朋友\n"
            "💬 你上次因为一件「微不足道的小事」突然绷不住，是什么时候？"
        ),
        tags=["物理科普", "情绪管理", "成年人崩溃", "科学图鉴", "治愈"],
        pinned_comment="💬 很多时候我们不是因为那件小事难过，只是前面忍得太久了。今天记得给自己降降温。",
        followup_comment="💡 真正成熟的自我保护，不是硬撑着不炸，而是在滚烫之前就学会停下来喘口气。",
        seed=202611,
    )


if __name__ == "__main__":
    main()
