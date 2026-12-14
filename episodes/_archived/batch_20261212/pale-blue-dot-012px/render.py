#!/opt/homebrew/bin/python3.13
"""NO.10: pale-blue-dot-012px — 64亿公里外回眸：地球只有0.12像素 (Voyager 1, 1990)."""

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

SLUG = "pale-blue-dot-012px"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG

BEATS = [
    {
        "id": "b01",
        "chapter": "航天史诗 · 01",
        "headline": "人类拍过最远的一张地球照片",
        "narration": "1990年2月14日，飞离地球六十四亿公里的旅行者一号，在关闭相机前最后一次掉转镜头，回望了一眼家园。",
        "sub": "1990 年 · 距离地球 64 亿公里\n旅行者一号关机前，最后一次回望家园",
        "highlight": "64 亿公里",
    },
    {
        "id": "b02",
        "chapter": "0.12 像素 · 02",
        "headline": "整个地球，只占 0.12 个像素点",
        "narration": "照片传回地球那一刻，所有科学家都沉默了。在漆黑的宇宙与一缕微弱阳光中，整个地球小到只占零点一二个像素。",
        "sub": "在一缕微弱的太阳光束里\n整个地球，只占不到 0.12 个像素点",
        "highlight": "0.12 个像素点",
    },
    {
        "id": "b03",
        "chapter": "暗淡蓝点 · 03",
        "headline": "人类全部历史，都挤在这粒尘埃里",
        "narration": "天文学家卡尔萨根说：你爱过的所有人、所有的骄傲与痛苦、帝王将相与平凡你我，全都生存在这粒悬浮在阳光里的微尘上。",
        "sub": "你爱过的所有人、所有的骄傲与痛苦\n全都发生在这粒悬浮在阳光里的微尘上",
        "highlight": "悬浮在阳光里的微尘",
    },
    {
        "id": "b04",
        "chapter": "缩小烦恼 · 04",
        "headline": "把镜头拉远，天大的焦虑突然变小了",
        "narration": "刚才让你喘不过气的失误、一次冷眼、一场争吵，放回这六十四亿公里外的镜头里，甚至连一粒尘埃的影子都看不见。",
        "sub": "此刻让你喘不过气的失误与内耗\n放回 64 亿公里外，不过是一阵极小的风",
        "highlight": "一阵极小的风",
    },
    {
        "id": "b05",
        "chapter": "唯一家园 · 05",
        "headline": "宇宙很大，但值得珍惜的都在这里",
        "narration": "镜头拉远不是为了说人生毫无意义，恰恰相反——茫茫宇宙里，这是我们唯一拥有的家，也是我们彼此相遇的唯一坐标。",
        "sub": "茫茫宇宙里，这是我们唯一拥有的家\n也是你我能够彼此相遇的唯一坐标",
        "highlight": "唯一坐标",
    },
    {
        "id": "b06",
        "chapter": "温柔相待 · 06",
        "headline": "善待自己，也善待这粒蓝点上的人",
        "narration": "别再为不值得的小事反复折磨自己了。今夜抬头看看天空，对自己温柔一点，也对身边的人温柔一点。",
        "sub": "别再为小事反复折磨自己\n对这粒蓝点上的自己和身边人，温柔一点",
        "highlight": "温柔一点",
    },
]


def render_stage(canvas: Image.Image, bid: str, bt: float, bdur: float, t_abs: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    cx, cy = W * 0.5, 735.0
    p = clamp(bt / max(bdur, 0.1))

    if bid == "b01":
        # Voyager 1 distance scale from Earth -> 6.4 billion km
        d.line((150, cy, W - 150, cy), fill=(*INK, 200), width=3)
        d.ellipse((150 - 24, cy - 24, 150 + 24, cy + 24), fill=(*EARTH_BLUE, 245), outline=(*INK, 220), width=2)
        d.text((126, cy + 36), "地球", font=font("zh", 24), fill=(*EARTH_BLUE, 245))
        vx = 190 + ease_out(p) * (W - 350)
        d.polygon([(vx, cy - 16), (vx + 26, cy), (vx, cy + 16)], fill=(*AMBER, 250), outline=(*INK, 220))
        dist = int(64 * ease_out(p))
        d.rounded_rectangle((150, 445, W - 150, 560), radius=12, fill=(242, 234, 218, 245), outline=(*RULE, 220), width=2)
        t = f"旅行者 1 号 · 飞行距离：{dist} 亿公里"
        d.text((cx - d.textlength(t, font=font("zh", 34)) * 0.5, 482), t, font=font("zh", 34), fill=(*CINNABAR, 245))

    elif bid in ("b02", "b03", "b04"):
        # Iconic Archival Dark Window inside the Cream Museum Plate: Sunbeam + 0.12px Pale Blue Dot!
        x0, y0, x1, y1 = 130, 360, W - 130, 1020
        d.rounded_rectangle((x0, y0, x1, y1), radius=14, fill=(14, 20, 28, 250), outline=(*INK, 235), width=3)
        # Diagonal subtle sunbeam band
        d.polygon([(x0 + 420, y0), (x0 + 540, y0), (x0 + 440, y1), (x0 + 320, y1)], fill=(232, 198, 134, 48))
        # The tiny Pale Blue Dot suspended inside the sunbeam!
        dx, dy = x0 + 430, 690
        d.ellipse((dx - 6, dy - 6, dx + 6, dy + 6), fill=(116, 196, 246, 255))
        # Precision crosshair & callout arrow
        r_ring = 36 + math.sin(t_abs * 3.0) * 4
        d.ellipse((dx - r_ring, dy - r_ring, dx + r_ring, dy + r_ring), outline=(*AMBER, 215), width=2)
        d.line((dx + 38, dy - 26, dx + 130, dy - 95), fill=(*AMBER, 220), width=2)
        d.text((dx + 140, dy - 122), "地球 · 0.12 像素", font=font("zh", 26), fill=(248, 226, 168, 250))
        d.text((dx + 140, dy - 84), "Voyager 1 · 1990.02.14", font=font("en", 18), fill=(192, 212, 224, 215))

        d.rounded_rectangle((130, 1085, W - 130, 1185), radius=10, fill=(242, 234, 218, 240), outline=(*RULE, 220), width=2)
        lbl = "你爱过的一切与所有烦恼，全都在这一粒微尘里" if bid != "b04" else "放回 64 亿公里外，眼前的焦虑小如尘埃"
        d.text((cx - d.textlength(lbl, font=font("zh", 28)) * 0.5, 1118), lbl, font=font("zh", 28), fill=(*INK, 245))

    else:
        # Warm Blue Dot + Golden Halo + Red Seal
        d.ellipse((cx - 120, 560 - 120, cx + 120, 560 + 120), outline=(*AMBER, 180), width=3)
        d.ellipse((cx - 32, 560 - 32, cx + 32, 560 + 32), fill=(*EARTH_BLUE, 245), outline=(*INK, 210), width=2)
        t1 = "这是我们唯一的家，也是唯一的坐标"
        d.text((cx - d.textlength(t1, font=font("zh", 34)) * 0.5, 765), t1, font=font("zh", 34), fill=(*INK, 245))
        t2 = "善待自己，也善待这粒蓝点上的人"
        d.text((cx - d.textlength(t2, font=font("zh", 28)) * 0.5, 840), t2, font=font("zh", 28), fill=(*SLATE, 235))
        if bid == "b06":
            sx0, sy0 = cx + 240, 1055
            d.rounded_rectangle((sx0, sy0, sx0 + 96, sy0 + 96), radius=10, outline=(*CINNABAR, 230), width=4)
            d.text((sx0 + 18, sy0 + 14), "蓝点", font=font("zh", 30), fill=(*CINNABAR, 230))
            d.text((sx0 + 18, sy0 + 50), "珍重", font=font("zh", 30), fill=(*CINNABAR, 230))


def draw_cover_art(im67: Image.Image):
    d = ImageDraw.Draw(im67, "RGBA")
    d.rounded_rectangle((124, 460, 956, 910), radius=14, fill=(14, 20, 28, 250))
    d.polygon([(490, 460), (600, 460), (500, 910), (390, 910)], fill=(232, 198, 134, 52))
    dx, dy = 495, 685
    d.ellipse((dx - 7, dy - 7, dx + 7, dy + 7), fill=(116, 196, 246, 255))
    d.ellipse((dx - 44, dy - 44, dx + 44, dy + 44), outline=(*AMBER, 225), width=3)
    d.line((dx + 44, dy - 26, dx + 135, dy - 85), fill=(*AMBER, 225), width=3)
    d.text((dx + 145, dy - 108), "整个地球", font=font("zh", 34), fill=(248, 226, 168, 255))
    d.text((dx + 145, dy - 64), "0.12 像素", font=font("zh", 28), fill=(154, 208, 238, 240))
    t = "1990 旅行者1号 · 64 亿公里外回眸地球"
    d.text((540 - d.textlength(t, font=font("zh", 28)) * 0.5, 950), t, font=font("zh", 28), fill=(*CINNABAR, 245))


def main():
    render_atlas_episode(
        slug=SLUG,
        ep_dir=EP_DIR,
        out_dir=OUT_DIR,
        bgm_filename="neon_horizon.mp3",
        masthead_left="科学图鉴 · 航天史诗",
        masthead_right="NO.10 · 暗淡蓝点",
        source_footer="档案来源：NASA / JPL 旅行者1号（1990.02.14）《暗淡蓝点》",
        science_beat_ids={"b01", "b02", "b03"},
        beats=BEATS,
        stage_fn=render_stage,
        cover_draw_fn=draw_cover_art,
        cover_badge="科学图鉴 · 航天史诗",
        cover_l1="64亿公里外回眸",
        cover_l2="地球只有0.12像素",
        cover_sub="放回宇宙尺度 · 眼前的焦虑不过一阵小风",
        short_title="地球在宇宙中只有0.12像素",
        douyin_title="1990年旅行者1号64亿公里外回望地球：0.12个像素，装下人类全部爱恨",
        desc_body=(
            "1990 年 2 月 14 日，飞离地球 64 亿公里的旅行者 1 号，在关闭相机前最后一次掉转镜头回望家园——在漆黑宇宙与一缕微弱阳光里，整个地球只占 0.12 个像素。\n\n"
            "卡尔·萨根说：你爱过的所有人、所有的骄傲与痛苦，全都发生在这粒悬浮在阳光里的微尘上。\n"
            "此刻让你喘不过气的烦恼，放回 64 亿公里外，不过是一阵极小的风。对这粒蓝点上的自己和身边人，温柔一点吧。\n\n"
            "👍 看完心里突然松了一口气，点个「推荐」\n"
            "👉 转给那个最近陷入焦虑的朋友\n"
            "💬 看完这张 0.12 像素的地球，你此刻最大的感受是什么？"
        ),
        tags=["暗淡蓝点", "天文科普", "治愈焦虑", "科学图鉴", "宇宙浪漫"],
        pinned_comment="💬 每次觉得烦恼天大时，看看这粒 0.12 像素的蓝点，好像很多事就释怀了。",
        followup_comment="💡 宇宙大到不可思议，但值得我们珍惜的所有温暖，都在这粒小小的蓝色光点上。",
        seed=202610,
    )


if __name__ == "__main__":
    main()
