#!/opt/homebrew/bin/python3.13
"""NO.09: bridge-expansion-joint — 为什么大桥必须留一道缝 (Thermal Expansion Physics)."""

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

SLUG = "bridge-expansion-joint"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG

BEATS = [
    {
        "id": "b01",
        "chapter": "工程力学 · 01",
        "headline": "为什么几千吨大桥，偏要故意留道缝",
        "narration": "每次开车经过跨江大桥，车轮碾过那几道锯齿状的铁缝，都会发出咯噔一声。你有没有想过，为什么耗资亿万的大桥偏要故意断开？",
        "sub": "车轮驶过大桥总能听见「咯噔」一声\n为什么耗资亿万的大桥偏要故意留道缝？",
        "highlight": "故意留道缝",
    },
    {
        "id": "b02",
        "chapter": "热胀冷缩 · 02",
        "headline": "1000 米钢桥，冬夏相差近半米",
        "narration": "物理学里有一个铁律叫热胀冷缩。一座一千米长的钢结构大桥，在冬夏四十度温差下，整座桥身会实实在在伸长将近四十八厘米。",
        "sub": "1,000 米钢桥在 40℃ 温差下\n整座桥身会热胀冷缩将近 48 厘米",
        "highlight": "48 厘米",
    },
    {
        "id": "b03",
        "chapter": "致命应力 · 03",
        "headline": "如果不留缝，钢铁也会被自己撑断",
        "narration": "如果当初为了看着严丝合缝，把桥面彻底焊死，夏天升温产生的巨大热应力无处释放，足以把坚硬的钢筋混凝土当场拱裂崩断。",
        "sub": "如果把桥面彻底焊死、不留丝毫空隙\n升温应力足以把钢铁大桥当场撑裂",
        "highlight": "当场撑裂",
    },
    {
        "id": "b04",
        "chapter": "留白智慧 · 04",
        "headline": "正是这道空隙，护住了整座桥百年稳固",
        "narration": "所以工程师特意设计了伸缩缝：天冷时悄悄张开，天热时温柔合拢。看似不完美的缺口，恰恰是整座大桥能承受百年风雨的秘诀。",
        "sub": "天冷张开、天热合拢的「伸缩缝」\n看似是缺口，却是百年稳固的真正秘诀",
        "highlight": "百年稳固",
    },
    {
        "id": "b05",
        "chapter": "生活隐喻 · 05",
        "headline": "严丝合缝的日程和关系，最容易崩断",
        "narration": "生活和亲密关系其实也一样。把日程排得密不透风，把伴侣抓得严丝合缝，只要情绪一升温，一点点摩擦就能让人彻底崩溃。",
        "sub": "把日程排得密不透风、把关系抓得太紧\n情绪稍微升温，就容易在紧绷中崩断",
        "highlight": "在紧绷中崩断",
    },
    {
        "id": "b06",
        "chapter": "留白呼吸 · 06",
        "headline": "给生活留一道伸缩缝，才能走得更远",
        "narration": "允许计划有松动，允许彼此有独处的空间。给人生留一道呼吸的伸缩缝，再烈的风雨，你也稳稳扛得住。",
        "sub": "允许计划有松动，允许彼此有独处空间\n留一道呼吸的伸缩缝，才能走得更稳更远",
        "highlight": "呼吸的伸缩缝",
    },
]


def draw_bridge_joint(d: ImageDraw.ImageDraw, gap_px: float, temp_c: int, buckle: float = 0.0, cy: int = 720, pier_bottom: int = 980):
    # Bridge piers
    for px in (240, W - 240):
        d.rectangle((px - 36, cy + 40, px + 36, pier_bottom), fill=(*SLATE, 210), outline=(*INK, 220), width=2)

    if buckle > 0.05:
        # Buckling welded bridge!
        pts = [
            (130, cy), (380, cy), (540, cy - 85 * buckle), (700, cy), (W - 130, cy)
        ]
        d.line(pts, fill=(*CINNABAR, 245), width=28)
        d.text((540 - 115, cy - 150), "热应力无处释放 · 拱裂！", font=font("zh", 28), fill=(*CINNABAR, 250))
    else:
        half_g = gap_px * 0.5
        # Left & right decks with interlocking comb teeth
        d.rectangle((120, cy - 28, 540 - half_g, cy + 36), fill=(*INK, 225))
        d.rectangle((540 + half_g, cy - 28, W - 120, cy + 36), fill=(*INK, 225))
        for k in range(3):
            ty = cy - 18 + k * 20
            d.rectangle((540 - half_g - 6, ty, 540 - half_g + 16, ty + 10), fill=(*AMBER, 245))
            d.rectangle((540 + half_g - 16, ty + 6, 540 + half_g + 6, ty + 16), fill=(*TEAL, 245))

        # Gap caliper
        d.line((540 - half_g, cy - 72, 540 + half_g, cy - 72), fill=(*CINNABAR, 235), width=3)
        lbl = f"伸缩缝：{int(gap_px * 0.6)} cm · 温度 {temp_c}℃"
        d.text((540 - d.textlength(lbl, font=font("zh", 26)) * 0.5, cy - 115), lbl, font=font("zh", 26), fill=(*(CINNABAR if temp_c > 25 else EARTH_BLUE), 245))


def render_stage(canvas: Image.Image, bid: str, bt: float, bdur: float, t_abs: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    cx = W * 0.5
    p = clamp(bt / max(bdur, 0.1))

    if bid == "b01":
        draw_bridge_joint(d, 58, 18)
        d.rounded_rectangle((130, 1085, W - 130, 1185), radius=10, fill=(242, 234, 218, 240), outline=(*RULE, 220), width=2)
        t = "跨江大桥每段之间，都特意留有「伸缩缝」"
        d.text((cx - d.textlength(t, font=font("zh", 28)) * 0.5, 1118), t, font=font("zh", 28), fill=(*INK, 245))

    elif bid == "b02":
        temp = int(-5 + 45 * ease_io(p))
        gap = 86 - 58 * ease_io(p)
        draw_bridge_joint(d, gap, temp)
        d.rounded_rectangle((170, 365, W - 170, 470), radius=12, fill=(242, 234, 218, 245), outline=(*AMBER, 220), width=2)
        eq = "ΔL = α · L · ΔT ≈ 48 cm（1000m 钢桥 · 40℃ 温差）"
        d.text((cx - d.textlength(eq, font=font("zh", 24)) * 0.5, 402), eq, font=font("zh", 24), fill=(*INK, 245))

    elif bid == "b03":
        draw_bridge_joint(d, 0, 42, buckle=ease_out(p))
        d.rounded_rectangle((130, 1085, W - 130, 1185), radius=10, fill=(242, 234, 218, 240), outline=(*CINNABAR, 200), width=2)
        t = "严丝合缝焊死 → 升温热应力直接撑断桥体"
        d.text((cx - d.textlength(t, font=font("zh", 28)) * 0.5, 1118), t, font=font("zh", 28), fill=(*CINNABAR, 245))

    elif bid == "b04":
        wave = 0.5 + 0.5 * math.sin(t_abs * 1.8)
        draw_bridge_joint(d, 28 + 56 * wave, int(35 - 35 * wave))
        d.rounded_rectangle((130, 1085, W - 130, 1185), radius=10, fill=(242, 234, 218, 240), outline=(*TEAL, 200), width=2)
        t = "随四季自由伸缩 · 一道缝撑起百年安稳"
        d.text((cx - d.textlength(t, font=font("zh", 28)) * 0.5, 1118), t, font=font("zh", 28), fill=(*TEAL, 245))

    else:
        # b05 & b06: Breathing space emblem + Red Seal
        gap = 12 if bid == "b05" else 76
        d.rounded_rectangle((cx - 240 - gap * 0.5, 510, cx - gap * 0.5, 650), radius=14, fill=(*EARTH_BLUE, 215))
        d.rounded_rectangle((cx + gap * 0.5, 510, cx + 240 + gap * 0.5, 650), radius=14, fill=(*AMBER, 215))
        t1 = "留一道呼吸的空隙，反而走得更稳"
        d.text((cx - d.textlength(t1, font=font("zh", 36)) * 0.5, 765), t1, font=font("zh", 36), fill=(*INK, 245))
        t2 = "给日程留余地，给关系留空间"
        d.text((cx - d.textlength(t2, font=font("zh", 28)) * 0.5, 840), t2, font=font("zh", 28), fill=(*SLATE, 235))
        if bid == "b06":
            sx0, sy0 = cx + 240, 1055
            d.rounded_rectangle((sx0, sy0, sx0 + 96, sy0 + 96), radius=10, outline=(*CINNABAR, 230), width=4)
            d.text((sx0 + 18, sy0 + 14), "留白", font=font("zh", 30), fill=(*CINNABAR, 230))
            d.text((sx0 + 18, sy0 + 50), "致远", font=font("zh", 30), fill=(*CINNABAR, 230))


def draw_cover_art(im67: Image.Image):
    d = ImageDraw.Draw(im67, "RGBA")
    draw_bridge_joint(d, 72, 22, cy=680, pier_bottom=910)
    t = "1,000 米钢桥冬夏伸长 48 cm · 没留缝会撑断"
    d.text((540 - d.textlength(t, font=font("zh", 28)) * 0.5, 950), t, font=font("zh", 28), fill=(*CINNABAR, 245))


def main():
    render_atlas_episode(
        slug=SLUG,
        ep_dir=EP_DIR,
        out_dir=OUT_DIR,
        bgm_filename="quantum_leap.mp3",
        masthead_left="科学图鉴 · 工程力学",
        masthead_right="NO.09 · 桥梁伸缩缝",
        source_footer="物理公式：线膨胀定律 ΔL = α·L·ΔT（钢材 α ≈ 1.2×10⁻⁵ /℃）",
        science_beat_ids={"b01", "b02", "b03", "b04"},
        beats=BEATS,
        stage_fn=render_stage,
        cover_draw_fn=draw_cover_art,
        cover_badge="科学图鉴 · 工程力学",
        cover_l1="为什么几千吨大桥",
        cover_l2="偏要故意留道缝",
        cover_sub="严丝合缝反而会崩断 · 留白才能走得更久",
        short_title="为什么大桥偏要故意留道缝",
        douyin_title="工程力学里的生活智慧：1000米钢桥热胀冷缩48厘米，没留缝反而会撑断",
        desc_body=(
            "开车驶过大桥总能听见「咯噔」一声——为什么耗资亿万的钢铁大桥，偏要故意断开留出一道伸缩缝？\n\n"
            "因为按线膨胀定律计算，一座 1,000 米长的钢桥在冬夏 40℃ 温差下，桥身会实实在在伸长近 48 厘米。如果彻底焊死不留空隙，热应力足以把整座大桥当场撑裂。\n\n"
            "关系和人生也一样：把日程排得密不透风、把彼此抓得严丝合缝，最容易在紧绷中崩断。留一道呼吸的伸缩缝，反而能走得更稳更远。\n\n"
            "👍 认同「留白才能走得更久」，点个「推荐」\n"
            "👉 转给那个最近把自己绷得太紧的朋友\n"
            "💬 你平时会怎么给自己留一点「喘气空间」？"
        ),
        tags=["物理科普", "工程奇迹", "人生感悟", "科学图鉴", "松弛感"],
        pinned_comment="💬 你觉得关系里最舒服的距离，是不是也像大桥的「伸缩缝」？",
        followup_comment="💡 看似不完美的缺口，恰恰是承受百年风雨的秘密。",
        seed=202609,
    )


if __name__ == "__main__":
    main()
