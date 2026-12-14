#!/opt/homebrew/bin/python3.13
"""NO.04: earth-magnetic-shield — 地球磁场：看不见的六万公里护盾."""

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

SLUG = "earth-magnetic-shield"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG

BEATS = [
    {
        "id": "b01",
        "chapter": "行星物理 · 01",
        "headline": "太阳风每秒 400 公里吹向地球",
        "narration": "此刻，来自太阳的高能带电粒子正以每秒四百公里的速度，呼啸着扑向地球，足以在漫长岁月里剥光一颗行星的大气。",
        "sub": "太阳高能粒子以每秒 400 公里扑向地球\n足以剥光一颗行星的大气与海洋",
        "highlight": "每秒 400 公里",
    },
    {
        "id": "b02",
        "chapter": "地核发电 · 02",
        "headline": "地下三千公里，旋转着液态铁核",
        "narration": "火星就是这样失去大气的。而地球脚下三千公里深处，炙热的液态铁镍外核正在昼夜不停地对流旋转。",
        "sub": "地球深处 3000 公里，液态铁核昼夜旋转\n像一台永不停歇的行星发电机",
        "highlight": "液态铁核",
    },
    {
        "id": "b03",
        "chapter": "六万公里防线 · 03",
        "headline": "在太空撑起 65,000 公里磁层盾",
        "narration": "它向太空撑起了一座高达六万五千公里的无形磁层。太阳风暴撞上磁顶层的那一刻，被迫沿着弧线绕道滑开。",
        "sub": "它在太空撑起 65,000 公里无形磁层\n把致命太阳风暴沿着弧线悄然偏转",
        "highlight": "65,000 公里",
    },
    {
        "id": "b04",
        "chapter": "极光浪漫 · 04",
        "headline": "极光，其实是磁场挡枪的痕迹",
        "narration": "只有极少数粒子顺着磁力线滑进南北极高层大气，与氧氮分子碰撞发光——那就是人类仰望了千年的极光。",
        "sub": "极少数粒子顺磁力线滑入两极发光\n极光，其实是地球替我们挡枪的痕迹",
        "highlight": "挡枪的痕迹",
    },
    {
        "id": "b05",
        "chapter": "无声守护 · 05",
        "headline": "真正护住你的，往往没有声音",
        "narration": "我们每天呼吸空气、晒着太阳，却听不见地核的轰鸣，也看不见六万公里外那场永不停歇的偏转。",
        "sub": "真正护住你的力量往往没有声音\n直到夜空亮起极光，你才看见它的存在",
        "highlight": "没有声音",
    },
    {
        "id": "b06",
        "chapter": "温柔致敬 · 06",
        "headline": "那些不动声色的爱，也在发光",
        "narration": "生活里那些不善言辞的守护也一样，它们不喧哗，却替你挡下了大半风暴。记得回头看看，那些一直在你身后的光。",
        "sub": "不善言辞的守护，替你挡下大半风暴\n记得回头看看，一直在你身后的光",
        "highlight": "一直在你身后的光",
    },
]


def draw_magnetosphere(canvas: Image.Image, t_abs: float, show_wind: bool = True, show_aurora: bool = False):
    d = ImageDraw.Draw(canvas, "RGBA")
    ex, ey = 610.0, 745.0
    # Bow shock / Magnetopause curve (65,000 km on sunward left side)
    d.arc((ex - 360, ey - 310, ex + 420, ey + 310), start=110, end=250, fill=(*TEAL, 220), width=5)
    d.arc((ex - 300, ey - 250, ex + 340, ey + 250), start=110, end=250, fill=(*TEAL, 130), width=2)

    # Dipole magnetic field loops
    for rx, ry in ((145, 165), (215, 230)):
        d.ellipse((ex - rx, ey - ry, ex + rx, ey + ry), outline=(*AMBER, 165), width=2)

    # Solar wind particles coming from left & deflecting gently around bow shock (strictly inside plate)
    if show_wind:
        for i in range(7):
            wy = 525 + i * 72
            u = ((t_abs * 0.42 + i * 0.14) % 1.0)
            wx = 125 + u * 210
            dy_def = 0.0
            if wx > 230:
                sign = -1 if wy < ey else 1
                dy_def = sign * min(72.0, ((wx - 230) ** 1.12) * 0.32)
            py0 = max(455.0, min(995.0, wy + dy_def * 0.45))
            py1 = max(455.0, min(995.0, wy + dy_def))
            d.line((wx - 28, py0, wx, py1), fill=(*CINNABAR, 215), width=4)
            d.ellipse((wx - 5, py1 - 5, wx + 5, py1 + 5), fill=(*CINNABAR, 245))

    # Earth sphere
    er = 74
    d.ellipse((ex - er, ey - er, ex + er, ey + er), fill=(*EARTH_BLUE, 245), outline=(*INK, 230), width=3)
    # Molten iron core cutaway
    d.ellipse((ex - 30, ey - 30, ex + 30, ey + 30), fill=(*CINNABAR, 230), outline=(*AMBER, 245), width=2)
    d.text((ex - 26, ey + er + 36), "地球", font=font("zh", 26), fill=(*INK, 240))

    if show_aurora:
        # Glowing teal/gold polar aurora arcs at North & South poles
        for sy in (ey - er - 16, ey + er + 14):
            d.arc((ex - 52, sy - 14, ex + 52, sy + 14), start=180 if sy < ey else 0, end=360 if sy < ey else 180, fill=(*TEAL, 245), width=7)
            d.arc((ex - 42, sy - 9, ex + 42, sy + 9), start=180 if sy < ey else 0, end=360 if sy < ey else 180, fill=(*AMBER, 235), width=4)


def render_stage(canvas: Image.Image, bid: str, bt: float, bdur: float, t_abs: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    cx = W * 0.5
    p = clamp(bt / max(bdur, 0.1))

    if bid in ("b01", "b02", "b03", "b04"):
        draw_magnetosphere(canvas, t_abs, show_wind=True, show_aurora=(bid == "b04"))
        d.rounded_rectangle((110, 336, 480, 442), radius=10, fill=(242, 234, 218, 240), outline=(*RULE, 220), width=2)
        if bid == "b01":
            d.text((134, 354), "太阳风速度：400 km/s", font=font("zh", 26), fill=(*CINNABAR, 245))
            d.text((134, 394), "高能带电粒子持续冲击", font=font("zh", 22), fill=(*SLATE, 235))
        elif bid == "b02":
            d.text((134, 354), "液态铁镍外核 · 3000 km", font=font("zh", 26), fill=(*AMBER, 245))
            d.text((134, 394), "地核发电机效应持续运转", font=font("zh", 22), fill=(*SLATE, 235))
        elif bid == "b03":
            d.text((134, 354), "地球磁顶层 ≈ 65,000 km", font=font("zh", 26), fill=(*TEAL, 245))
            d.text((134, 394), "无声偏转绝大部分太阳风暴", font=font("zh", 22), fill=(*SLATE, 235))
        else:
            d.text((134, 354), "南北极极光 · 磁场印记", font=font("zh", 26), fill=(*TEAL, 245))
            d.text((134, 394), "挡下风暴时绽放的温柔微光", font=font("zh", 22), fill=(*SLATE, 235))

        d.rounded_rectangle((130, 1085, W - 130, 1185), radius=10, fill=(242, 234, 218, 240), outline=(*RULE, 220), width=2)
        lbl = "火星因失去全球磁场，大气被太阳风剥离" if bid == "b02" else "地球磁层：人类赖以生存的无形护盾"
        d.text((cx - d.textlength(lbl, font=font("zh", 28)) * 0.5, 1118), lbl, font=font("zh", 28), fill=(*INK, 245))

    else:
        # b05 & b06: Minimalist Aurora Ribbon + Quiet Shield Emblem + Red Seal
        for k in range(3):
            pts = [(160 + i * 12, 540 + k * 28 + math.sin(i * 0.18 + t_abs * 1.5 + k) * 36) for i in range(64)]
            col = TEAL if k != 1 else AMBER
            d.line(pts, fill=(*col, 210), width=8 - k * 2)
        t1 = "真正护住你的力量，往往没有声音"
        d.text((cx - d.textlength(t1, font=font("zh", 36)) * 0.5, 760), t1, font=font("zh", 36), fill=(*INK, 245))
        t2 = "直到极光亮起，你才看见它的存在"
        d.text((cx - d.textlength(t2, font=font("zh", 28)) * 0.5, 835), t2, font=font("zh", 28), fill=(*SLATE, 235))
        if bid == "b06":
            sx0, sy0 = cx + 240, 1055
            d.rounded_rectangle((sx0, sy0, sx0 + 96, sy0 + 96), radius=10, outline=(*CINNABAR, 230), width=4)
            d.text((sx0 + 18, sy0 + 14), "无声", font=font("zh", 30), fill=(*CINNABAR, 230))
            d.text((sx0 + 18, sy0 + 50), "长明", font=font("zh", 30), fill=(*CINNABAR, 230))


def draw_cover_art(im67: Image.Image):
    draw_magnetosphere(im67, 1.8, show_wind=True, show_aurora=True)


def main():
    render_atlas_episode(
        slug=SLUG,
        ep_dir=EP_DIR,
        out_dir=OUT_DIR,
        bgm_filename="math_beauty.mp3",
        masthead_left="科学图鉴 · 行星物理",
        masthead_right="NO.04 · 地球磁层",
        source_footer="数据来源：NASA Heliophysics · 地球磁层与太阳风偏转观测",
        science_beat_ids={"b01", "b02", "b03", "b04"},
        beats=BEATS,
        stage_fn=render_stage,
        cover_draw_fn=draw_cover_art,
        cover_badge="科学图鉴 · 行星物理",
        cover_l1="极光其实是地球",
        cover_l2="替你挡枪的痕迹",
        cover_sub="65,000公里无形磁层 · 无声偏转太阳风暴",
        short_title="极光其实是地球挡枪的痕迹",
        douyin_title="65000公里无形护盾：太阳风每秒400公里来袭，极光是地球挡枪的痕迹",
        desc_body=(
            "此刻，太阳高能粒子正以每秒 400 公里的速度扑向地球——火星就是这样被剥光了大气。\n\n"
            "而地球脚下 3000 公里深处，液态铁镍外核昼夜旋转，在太空撑起一座高达 65,000 公里的无形磁层，把致命太阳风暴沿弧线悄然偏转；只有极少数粒子滑入两极高层大气发光，化作人类仰望千年的极光。\n\n"
            "真正护住你的力量往往没有声音，直到夜空亮起极光，你才看见它的存在。\n\n"
            "👍 被宇宙的温柔震撼到了，点个「推荐」\n"
            "👉 转给那个一直不善言辞却默默护着你的人\n"
            "💬 你亲眼见过极光吗？最想和谁一起去看一次？"
        ),
        tags=["天文科普", "极光", "地球磁场", "科学图鉴", "宇宙浪漫"],
        pinned_comment="💬 知道极光是「地球挡枪的痕迹」后，是不是觉得它更浪漫了？",
        followup_comment="💡 很多沉默的爱就像地球磁场，平时听不见声音，却替你挡下了大半风暴。",
        seed=202604,
    )


if __name__ == "__main__":
    main()
