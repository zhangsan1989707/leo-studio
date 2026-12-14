#!/opt/homebrew/bin/python3.13
"""NO.06: whale-fall-100-years — 鲸落：一头鲸如何养活深海100年."""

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

SLUG = "whale-fall-100-years"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG

BEATS = [
    {
        "id": "b01",
        "chapter": "海洋生态 · 01",
        "headline": "一头鲸落入深海，能养活生命一百年",
        "narration": "深海两千米以下，终年没有一丝阳光，荒凉得像外星荒漠。但每当一头巨鲸沉落海底，一场持续百年的生命奇迹就会开启。",
        "sub": "两千米以下终年漆黑的深海荒漠\n一头巨鲸沉落，开启长达百年的生态绿洲",
        "highlight": "长达百年",
    },
    {
        "id": "b02",
        "chapter": "第一阶段 · 02",
        "headline": "0 到 2 年：移动清道夫的盛宴",
        "narration": "最初的一两年，盲鳗、睡鲨和深海螃蟹循着气味聚集而来，分食巨鲸九成以上的软组织，把荒芜的海底变成热闹的绿洲。",
        "sub": "0–2 年 · 移动清道夫阶段\n盲鳗与深海鱼分食软组织，点亮海底",
        "highlight": "移动清道夫",
    },
    {
        "id": "b03",
        "chapter": "第二三阶段 · 03",
        "headline": "5 到 50 年：骨骼滋养化能生态",
        "narration": "软组织散尽后，多毛类与食骨蠕虫接力进驻；接下来的几十年，厌氧细菌分解鲸骨脂质，释放硫化氢，撑起一整套无需阳光的食物链。",
        "sub": "5–50 年 · 化能自养阶段\n分解鲸骨脂质，撑起无需阳光的食物链",
        "highlight": "无需阳光的食物链",
    },
    {
        "id": "b04",
        "chapter": "第四阶段 · 04",
        "headline": "50 到 100 年：化作深海礁岩",
        "narration": "当最后一丝养分耗尽，矿化后的巨大骨架化作深海礁岩，继续为珊瑚、海葵和无数微小生命提供长达百年的庇护所。",
        "sub": "50–100 年 · 礁岩阶段\n矿化骨骼成为深海生命长久的庇护所",
        "highlight": "长久的庇护所",
    },
    {
        "id": "b05",
        "chapter": "一鲸落万物生 · 05",
        "headline": "它把一生，还给了整片大海",
        "narration": "海洋学家统计，一头鲸落至少能供养四十三类、超过一万两千个深海生物个体。巨鲸生于大海，最后又把自己完整地还给了大海。",
        "sub": "一头鲸落可滋养 43 类、超 12,000 个生命\n生于大海，最后把自己温柔地还给大海",
        "highlight": "12,000 个生命",
    },
    {
        "id": "b06",
        "chapter": "温柔余温 · 06",
        "headline": "善良离开后，依然在照亮后来人",
        "narration": "人世间很多温柔的人也一样。他们留下的善意、鼓励和托举，不会随着告别消失，而会在很久很久以后，继续照亮后来人的路。",
        "sub": "温柔的人留下的善意与托举\n会在很久以后，继续照亮后来人的路",
        "highlight": "照亮后来人的路",
    },
]


def draw_whale_silhouette(d: ImageDraw.ImageDraw, cx: float, cy: float, scale: float, col: tuple):
    pts = [
        (cx - 170 * scale, cy + 5 * scale),
        (cx - 115 * scale, cy - 42 * scale),
        (cx + 25 * scale, cy - 38 * scale),
        (cx + 125 * scale, cy - 12 * scale),
        (cx + 185 * scale, cy - 44 * scale),
        (cx + 165 * scale, cy + 2 * scale),
        (cx + 190 * scale, cy + 38 * scale),
        (cx + 120 * scale, cy + 12 * scale),
        (cx + 15 * scale, cy + 32 * scale),
        (cx - 120 * scale, cy + 36 * scale),
    ]
    d.polygon(pts, fill=col, outline=(*INK, 220))


def render_stage(canvas: Image.Image, bid: str, bt: float, bdur: float, t_abs: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    cx = W * 0.5
    p = clamp(bt / max(bdur, 0.1))

    if bid == "b01":
        # Depth ruler + descending whale
        for i, depth in enumerate(("0 m · 阳光层", "500 m · 暮光层", "2000 m · 深海荒漠")):
            yy = 385 + i * 265
            d.line((130, yy, W - 130, yy), fill=(*RULE, 200), width=2)
            d.text((130, yy + 10), depth, font=font("zh", 22), fill=(*SLATE, 225))
        wy = 460 + ease_out(p) * 440
        draw_whale_silhouette(d, cx + 40, wy, 1.15, (*EARTH_BLUE, 225))
        d.rounded_rectangle((130, 1085, W - 130, 1185), radius=10, fill=(242, 234, 218, 240), outline=(*RULE, 220), width=2)
        t = "一头巨鲸沉落深海 · 生态循环正式开启"
        d.text((cx - d.textlength(t, font=font("zh", 28)) * 0.5, 1118), t, font=font("zh", 28), fill=(*INK, 245))

    elif bid in ("b02", "b03", "b04"):
        # 4-stage timeline bar + glowing seabed whale ecosystem
        stages = [
            ("0–2年", "移动清道夫", 0),
            ("2–5年", "机会主义者", 1),
            ("5–50年", "化能自养", 2),
            ("50–100年", "深海礁岩", 3),
        ]
        active_idx = 0 if bid == "b02" else (2 if bid == "b03" else 3)
        for i, (yr, name, _) in enumerate(stages):
            bx = 120 + i * 215
            is_on = i <= active_idx
            col = AMBER if i == active_idx else (TEAL if is_on else RULE)
            d.rounded_rectangle((bx, 355, bx + 195, 455), radius=10, fill=(*col, 230 if is_on else 130))
            d.text((bx + 18, 370), yr, font=font("zh", 24), fill=(252, 248, 242, 255) if is_on else (*SLATE, 200))
            d.text((bx + 18, 408), name, font=font("zh", 22), fill=(252, 248, 242, 240) if is_on else (*SLATE, 180))

        # Seabed line
        d.line((115, 960, W - 115, 960), fill=(*INK, 210), width=3)
        whale_col = (*EARTH_BLUE, 210) if bid == "b02" else ((*SLATE, 195) if bid == "b03" else (*AMBER, 205))
        draw_whale_silhouette(d, cx, 885, 1.35, whale_col)
        # Rising golden/teal life dots around the whale
        n_dots = 14 if bid == "b02" else (26 if bid == "b03" else 34)
        for k in range(n_dots):
            ang = k * 2.399 + t_abs * 0.4
            rr = 75 + (k % 5) * 42
            dx = cx + math.cos(ang) * rr * 1.4
            dy = 835 - abs(math.sin(ang)) * rr * 1.15
            cc = TEAL if k % 2 == 0 else AMBER
            d.ellipse((dx - 6, dy - 6, dx + 6, dy + 6), fill=(*cc, 220))

        d.rounded_rectangle((130, 1085, W - 130, 1185), radius=10, fill=(242, 234, 218, 240), outline=(*RULE, 220), width=2)
        notes = {
            "b02": "90% 软组织滋养深海鱼类与甲壳动物",
            "b03": "硫化氢化能合成：无需阳光的独立生态圈",
            "b04": "矿化骨架化身礁岩，庇护生命长达百年",
        }
        nt = notes[bid]
        d.text((cx - d.textlength(nt, font=font("zh", 28)) * 0.5, 1118), nt, font=font("zh", 28), fill=(*INK, 245))

    elif bid == "b05":
        # Big Impact KPI Plate
        kpis = [
            ("100 年", "单次鲸落生态延续周期", AMBER),
            ("43 类+", "已记录依赖鲸落生存的物种", TEAL),
            ("12,490+", "单头鲸落供养的生物个体数", CINNABAR),
        ]
        for i, (num, desc, col) in enumerate(kpis):
            by = 365 + i * 250
            d.rounded_rectangle((130, by, W - 130, by + 200), radius=14, fill=(242, 234, 218, 245), outline=(*col, 210), width=3)
            d.text((175, by + 34), num, font=font("zh", 64), fill=(*col, 250))
            d.text((175, by + 124), desc, font=font("zh", 26), fill=(*INK, 235))

    else:
        # Warm Whale Fall Closing + Red Seal
        draw_whale_silhouette(d, cx, 610, 1.35, (*AMBER, 215))
        t1 = "一鲸落，万物生"
        d.text((cx - d.textlength(t1, font=font("zh", 44)) * 0.5, 760), t1, font=font("zh", 44), fill=(*INK, 250))
        t2 = "留下的善意，会在很久以后继续发光"
        d.text((cx - d.textlength(t2, font=font("zh", 28)) * 0.5, 840), t2, font=font("zh", 28), fill=(*SLATE, 235))
        sx0, sy0 = cx + 240, 1055
        d.rounded_rectangle((sx0, sy0, sx0 + 96, sy0 + 96), radius=10, outline=(*CINNABAR, 230), width=4)
        d.text((sx0 + 18, sy0 + 14), "鲸落", font=font("zh", 30), fill=(*CINNABAR, 230))
        d.text((sx0 + 18, sy0 + 50), "生生", font=font("zh", 30), fill=(*CINNABAR, 230))


def draw_cover_art(im67: Image.Image):
    d = ImageDraw.Draw(im67, "RGBA")
    draw_whale_silhouette(d, 540, 705, 1.85, (*EARTH_BLUE, 230))
    for k in range(18):
        ang = k * 2.1
        px = 540 + math.cos(ang) * (160 + (k % 3) * 75)
        py = 650 - abs(math.sin(ang)) * 165
        d.ellipse((px - 7, py - 7, px + 7, py + 7), fill=(*(AMBER if k % 2 == 0 else TEAL), 235))
    t = "1 头鲸 · 43 类物种 · 滋养深海 100 年"
    d.text((540 - d.textlength(t, font=font("zh", 30)) * 0.5, 935), t, font=font("zh", 30), fill=(*CINNABAR, 245))


def main():
    render_atlas_episode(
        slug=SLUG,
        ep_dir=EP_DIR,
        out_dir=OUT_DIR,
        bgm_filename="bio_genesis.mp3",
        masthead_left="科学图鉴 · 海洋生态",
        masthead_right="NO.06 · 百年鲸落",
        source_footer="数据来源：Smith & Baco (2003) 海洋学深海鲸落生态演替研究",
        science_beat_ids={"b01", "b02", "b03", "b04", "b05"},
        beats=BEATS,
        stage_fn=render_stage,
        cover_draw_fn=draw_cover_art,
        cover_badge="科学图鉴 · 海洋生态",
        cover_l1="一头鲸落入深海",
        cover_l2="养活生命一百年",
        cover_sub="一鲸落万物生 · 温柔的善意会照亮很久",
        short_title="一头鲸落入深海养活一百年",
        douyin_title="海洋学最温柔的奇迹：一头鲸沉入深海，分4个阶段养活12000个生命整整百年",
        desc_body=(
            "两千米以下终年漆黑的深海荒漠，每当一头巨鲸沉落，一场持续百年的生命奇迹就会开启：\n"
            "0–2 年移动清道夫分食软组织 → 5–50 年化能细菌分解鲸骨脂质、撑起无需阳光的食物链 → 50–100 年矿化骨架化作深海礁岩，至少滋养 43 类、超过 12,000 个深海生命。\n\n"
            "一鲸落，万物生。人世间很多温柔的人也一样，他们留下的善意与托举，会在很久以后继续照亮后来人的路。\n\n"
            "👍 被大自然的温柔治愈了，点个「推荐」\n"
            "👉 转给那个曾温暖过你的温柔之人\n"
            "💬 你生命里有没有遇到过一位「温暖了你很久」的人？"
        ),
        tags=["鲸落", "海洋科普", "自然奇迹", "科学图鉴", "治愈"],
        pinned_comment="💬 读完「一鲸落，万物生」，你脑海里浮现出的第一个画面是什么？",
        followup_comment="💡 真正的高贵从不是索取，而是离开之后，依然留下一片生机勃勃的海。",
        seed=202606,
    )


if __name__ == "__main__":
    main()
