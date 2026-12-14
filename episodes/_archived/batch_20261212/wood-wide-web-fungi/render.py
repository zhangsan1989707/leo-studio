#!/opt/homebrew/bin/python3.13
"""NO.08: wood-wide-web-fungi — 森林地下的秘密互联网 (Suzanne Simard, Nature 1997)."""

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

SLUG = "wood-wide-web-fungi"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG

BEATS = [
    {
        "id": "b01",
        "chapter": "森林生态 · 01",
        "headline": "每棵树看起来都很孤单，地下却连成网",
        "narration": "走进一片安静的森林，你看到的是一棵棵彼此独立的树。可如果你把泥土掀开，会看见一张比互联网更古老的庞大网络。",
        "sub": "地上看起来是一棵棵彼此独立的树\n掀开泥土，却是一张古老的地下网络",
        "highlight": "古老的地下网络",
    },
    {
        "id": "b02",
        "chapter": "Nature 1997 · 02",
        "headline": "真菌菌丝，把整片森林连成一体",
        "narration": "生态学家苏珊西马德在《自然》杂志发表了震撼发现：超过九成陆地植物的根系，都被亿万条极细的真菌菌丝彼此相连。",
        "sub": "《Nature》研究发现：超 90% 森林根系\n被亿万条真菌菌丝连成「木维网」",
        "highlight": "木维网",
    },
    {
        "id": "b03",
        "chapter": "老树输血 · 03",
        "headline": "阴影里的幼苗，靠老母树地下供养",
        "narration": "当林下幼苗被树冠挡住、晒不到阳光时，高大的老母树会顺着地下菌丝，把多余的碳水养分精准输送到幼苗根部，帮它撑过黑暗。",
        "sub": "幼苗晒不到阳光时，高大的老母树\n会顺着菌丝向阴影里的它精准输送养分",
        "highlight": "精准输送养分",
    },
    {
        "id": "b04",
        "chapter": "互助预警 · 04",
        "headline": "一棵树遇险，整片林子都会收到警报",
        "narration": "一旦某棵树遭到虫害，它还会立刻通过菌根网络发出化学预警信号，让周围的邻居提前分泌防御物质，共同抵御危机。",
        "sub": "一棵树遭遇虫害，地下网络立刻传讯\n周围邻居提前启动防御，共同抵御危机",
        "highlight": "提前启动防御",
    },
    {
        "id": "b05",
        "chapter": "隐形联结 · 05",
        "headline": "森林能活千年，靠的从不是单打独斗",
        "narration": "我们总以为大自然只讲弱肉强食，可撑起整片原始森林生生不息的，恰恰是泥土之下不动声色的彼此托举。",
        "sub": "撑起原始森林生生不息的\n不是单打独斗，而是泥土下无声的托举",
        "highlight": "无声的托举",
    },
    {
        "id": "b06",
        "chapter": "彼此照应 · 06",
        "headline": "成年人看起来独行，其实都在互相输血",
        "narration": "城市里的我们看起来各自奔忙、互不打扰，但家人的一顿热饭、朋友的一句撑腰，都是暗中相连的根系。你从来不是孤身一人。",
        "sub": "家人的一顿热饭、朋友的一句撑腰\n都是暗中相连的根系，你从来不是孤身一人",
        "highlight": "从来不是孤身一人",
    },
]


def draw_forest_scene(d: ImageDraw.ImageDraw, t_abs: float, show_flow: bool = True, alert: bool = False):
    gy = 700
    d.line((96, gy, W - 96, gy), fill=(*INK, 220), width=3)
    d.rectangle((96, gy, W - 96, 1055), fill=(235, 225, 210, 215))

    # Mother tree (left-center) & small shaded seedling (right)
    mx, sx = 330, 745
    # Mother tree trunk + canopy
    d.rectangle((mx - 22, gy - 250, mx + 22, gy), fill=(118, 92, 74, 245))
    for ox, oy, rr in ((0, -290, 95), (-72, -255, 68), (74, -255, 68)):
        d.ellipse((mx + ox - rr, gy + oy - rr, mx + ox + rr, gy + oy + rr), fill=(*TEAL, 215))
    d.text((mx - 48, gy - 308), "老母树", font=font("zh", 28), fill=(252, 250, 245, 255))

    # Small seedling
    d.rectangle((sx - 8, gy - 95, sx + 8, gy), fill=(128, 102, 82, 245))
    d.ellipse((sx - 44, gy - 148, sx + 44, gy - 72), fill=(*AMBER, 215))
    d.text((sx - 56, gy - 195), "林下幼苗", font=font("zh", 26), fill=(*INK, 235))

    # Underground fungal hyphae network connecting roots
    for offset in (0, 55, 115, 175):
        pts = []
        for k in range(32):
            u = k / 31.0
            px = mx + (sx - mx) * u
            py = gy + 65 + offset + math.sin(u * math.pi) * 65 + math.sin(u * 10 + offset) * 10
            pts.append((px, py))
        col = CINNABAR if alert else AMBER
        d.line(pts, fill=(*col, 165), width=3)
        if show_flow:
            u_dot = ((t_abs * 0.38 + offset * 0.01) % 1.0)
            dx = mx + (sx - mx) * u_dot
            dy = gy + 65 + offset + math.sin(u_dot * math.pi) * 65 + math.sin(u_dot * 10 + offset) * 10
            d.ellipse((dx - 7, dy - 7, dx + 7, dy + 7), fill=(*col, 250))


def render_stage(canvas: Image.Image, bid: str, bt: float, bdur: float, t_abs: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    cx = W * 0.5
    if bid in ("b01", "b02", "b03", "b04", "b05"):
        draw_forest_scene(d, t_abs, show_flow=(bid in ("b02", "b03", "b04", "b05")), alert=(bid == "b04"))
        d.rounded_rectangle((130, 1085, W - 130, 1185), radius=10, fill=(242, 234, 218, 240), outline=(*RULE, 220), width=2)
        notes = {
            "b01": "地上看似孤立 · 地下万根相连",
            "b02": "Wood Wide Web：超 90% 树木共享真菌菌丝网络",
            "b03": "老母树顺着菌丝向阴影幼苗输送碳水养分",
            "b04": "虫害化学预警在地下秒级传递至整片林子",
            "b05": "原始森林的秘诀：泥土之下不动声色的托举",
        }
        nt = notes[bid]
        d.text((cx - d.textlength(nt, font=font("zh", 26)) * 0.5, 1118), nt, font=font("zh", 26), fill=(*INK, 245))
    else:
        # Warm connected roots closing + Red Seal
        for i in range(3):
            tx = 280 + i * 260
            d.ellipse((tx - 46, 520 - 46, tx + 46, 520 + 46), fill=(*(TEAL if i != 1 else AMBER), 230), outline=(*INK, 210), width=2)
            d.line((tx, 566, tx, 645), fill=(*INK, 210), width=4)
        d.arc((280, 580, 800, 760), start=0, end=180, fill=(*AMBER, 235), width=5)
        t1 = "你从来不是孤身一人"
        d.text((cx - d.textlength(t1, font=font("zh", 42)) * 0.5, 805), t1, font=font("zh", 42), fill=(*INK, 250))
        t2 = "暗中相连的根系，一直在替你输血"
        d.text((cx - d.textlength(t2, font=font("zh", 28)) * 0.5, 880), t2, font=font("zh", 28), fill=(*SLATE, 235))
        sx0, sy0 = cx + 240, 1055
        d.rounded_rectangle((sx0, sy0, sx0 + 96, sy0 + 96), radius=10, outline=(*CINNABAR, 230), width=4)
        d.text((sx0 + 18, sy0 + 14), "同根", font=font("zh", 30), fill=(*CINNABAR, 230))
        d.text((sx0 + 18, sy0 + 50), "相守", font=font("zh", 30), fill=(*CINNABAR, 230))


def draw_cover_art(im67: Image.Image):
    d = ImageDraw.Draw(im67, "RGBA")
    gy = 700
    d.line((110, gy, 970, gy), fill=(*INK, 230), width=3)
    d.rectangle((110, gy, 970, 930), fill=(235, 225, 210, 215))
    d.rectangle((320, 520, 354, gy), fill=(118, 92, 74, 245))
    d.ellipse((245, 445, 425, 585), fill=(*TEAL, 220))
    d.rectangle((735, 610, 751, gy), fill=(128, 102, 82, 245))
    d.ellipse((695, 550, 790, 630), fill=(*AMBER, 225))
    for off in (20, 70, 120):
        pts = [(337 + (743 - 337) * (k / 24.0), gy + 35 + off + math.sin((k / 24.0) * math.pi) * 55) for k in range(25)]
        d.line(pts, fill=(*AMBER, 225), width=4)
    t = "Nature 研究：超 90% 树木在地下互相输送养分"
    d.text((540 - d.textlength(t, font=font("zh", 28)) * 0.5, 955), t, font=font("zh", 28), fill=(*CINNABAR, 245))


def main():
    render_atlas_episode(
        slug=SLUG,
        ep_dir=EP_DIR,
        out_dir=OUT_DIR,
        bgm_filename="clean_energy.mp3",
        masthead_left="科学图鉴 · 森林生态",
        masthead_right="NO.08 · 木维网",
        source_footer="科学来源：Suzanne Simard et al., Nature (1997) 森林菌根网络研究",
        science_beat_ids={"b01", "b02", "b03", "b04", "b05"},
        beats=BEATS,
        stage_fn=render_stage,
        cover_draw_fn=draw_cover_art,
        cover_badge="科学图鉴 · 森林生态",
        cover_l1="森林地下的",
        cover_l2="秘密互联网",
        cover_sub="地上各自独立 · 地下亿万菌丝互相输血",
        short_title="森林地下的秘密互联网",
        douyin_title="Nature震撼发现：森林里没有孤单的树，老母树会顺着地下菌丝给幼苗输血",
        desc_body=(
            "走进森林，每棵树看起来都彼此独立；可《Nature》研究发现，超过 90% 的陆地植物根系都被亿万条真菌菌丝连成了一张「木维网」。\n\n"
            "当林下幼苗被树冠挡住、晒不到阳光时，高大的老母树会顺着地下菌丝精准输送碳水养分；一棵树遭遇虫害，周围邻居也会第一时间收到化学预警。\n\n"
            "城市里的成年人看起来各自奔忙，其实家人的一顿热饭、朋友的一句撑腰，都是暗中相连的根系。你从来不是孤身一人。\n\n"
            "👍 感谢生命里暗中托举过你的人，点个「推荐」\n"
            "👉 转给那个总在背后给你撑腰的朋友\n"
            "💬 谁是你人生森林里那棵「老母树」？"
        ),
        tags=["植物科普", "自然奇迹", "人际关系", "科学图鉴", "治愈"],
        pinned_comment="💬 谁曾在你晒不到阳光的低谷期，悄悄给你输送过养分？",
        followup_comment="💡 撑起原始森林千年不倒的，从来不是孤傲的巨木，而是泥土下看不见的守望相助。",
        seed=202608,
    )


if __name__ == "__main__":
    main()
