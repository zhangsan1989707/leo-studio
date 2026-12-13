#!/opt/homebrew/bin/python3.13
"""NO.02: sleep-synaptic-pruning — 睡觉时大脑在悄悄删草稿 (Tononi & Cirelli 2014 SHY)."""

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

SLUG = "sleep-synaptic-pruning"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG

BEATS = [
    {
        "id": "b01",
        "chapter": "神经科学 · 01",
        "headline": "为什么睡一觉，烦恼会轻一半",
        "narration": "你有没有发现，很多白天让你焦虑到崩溃的事，好好睡一觉之后，第二天醒来突然就没那么刺痛了？",
        "sub": "很多白天让你崩溃到窒息的事\n好好睡一觉，醒来突然没那么刺痛了",
        "highlight": "没那么刺痛了",
    },
    {
        "id": "b02",
        "chapter": "白昼过载 · 02",
        "headline": "清醒 16 小时，大脑存满噪音",
        "narration": "因为你醒着的每一小时，大脑神经元都在疯狂长出新的突触连接，把工作、委屈、杂念和情绪全部塞进内存。",
        "sub": "醒着的每小时，神经元都在狂长新突触\n把工作、委屈与杂念全部塞进内存",
        "highlight": "塞进内存",
    },
    {
        "id": "b03",
        "chapter": "突触稳态 · 03",
        "headline": "深度睡眠，自动修剪 20% 冗余",
        "narration": "神经科学家托诺尼提出过著名的突触稳态假说。当你进入深度睡眠，大脑会主动修剪掉白天约百分之二十的弱连接。",
        "sub": "神经科学「突触稳态假说」发现\n深度睡眠会主动修剪约 20% 冗余连接",
        "highlight": "修剪约 20%",
    },
    {
        "id": "b04",
        "chapter": "保留核心 · 04",
        "headline": "删掉情绪杂草，加粗重要记忆",
        "narration": "它像一位极度冷静的编辑：把无关紧要的焦虑草稿删掉，同时把真正重要的经验、技能和温暖记忆加粗留存。",
        "sub": "删掉无关紧要的焦虑草稿\n把真正重要的经验与温暖加粗留存",
        "highlight": "加粗留存",
    },
    {
        "id": "b05",
        "chapter": "熬夜代价 · 05",
        "headline": "熬夜不是赚时间，是跳过清理",
        "narration": "所以你熬夜刷手机时，以为自己在偷时间，其实只是强行跳过了大脑的夜间清理程序，让昨天的情绪垃圾一路堆到今天。",
        "sub": "熬夜不是在偷时间，而是跳过夜间清理\n让昨天的情绪垃圾一路堆到今天",
        "highlight": "跳过夜间清理",
    },
    {
        "id": "b06",
        "chapter": "温柔重启 · 06",
        "headline": "早点睡，把剩下的交给黑夜",
        "narration": "睡一觉从来不是逃避现实，而是让身体替你把心里多余的刺一根根拔掉。今晚别硬扛了，早点关灯睡觉吧。",
        "sub": "睡一觉不是逃避，是大脑在帮你拔刺\n今晚别硬扛了，早点关灯睡觉吧",
        "highlight": "早点关灯睡觉吧",
    },
]

# Precomputed deterministic synaptic graph
NODES = [
    (250 + (i % 5) * 145 + (35 if (i // 5) % 2 else 0), 420 + (i // 5) * 140)
    for i in range(20)
]
CORE_EDGES = [(1, 6), (6, 7), (7, 12), (12, 13), (13, 18), (2, 7), (7, 8), (8, 13), (5, 11), (11, 16)]
NOISE_EDGES = [
    (i, j) for i in range(20) for j in range(i + 1, 20)
    if (i, j) not in CORE_EDGES and abs(NODES[i][0] - NODES[j][0]) < 240 and abs(NODES[i][1] - NODES[j][1]) < 210
]


def draw_network(canvas: Image.Image, noise_ratio: float, core_strength: float, sweep_y: float = -1.0):
    d = ImageDraw.Draw(canvas, "RGBA")
    n_noise = int(len(NOISE_EDGES) * clamp(noise_ratio))
    for a, b in NOISE_EDGES[:n_noise]:
        x0, y0 = NODES[a]
        x1, y1 = NODES[b]
        if sweep_y > 0 and (y0 + y1) * 0.5 < sweep_y:
            continue
        d.line((x0, y0, x1, y1), fill=(*CINNABAR, 115), width=2)
    for a, b in CORE_EDGES:
        x0, y0 = NODES[a]
        x1, y1 = NODES[b]
        w = int(3 + 5 * core_strength)
        col = (*AMBER, 245) if core_strength > 0.4 else (*SLATE, 180)
        d.line((x0, y0, x1, y1), fill=col, width=w)
    for idx, (nx, ny) in enumerate(NODES):
        is_core = any(idx in e for e in CORE_EDGES)
        r = 12 if (is_core and core_strength > 0.4) else 8
        fc = (*AMBER, 250) if (is_core and core_strength > 0.4) else (*INK, 210)
        d.ellipse((nx - r, ny - r, nx + r, ny + r), fill=fc, outline=(*INK, 230), width=2)
    if sweep_y > 0:
        d.line((110, sweep_y, W - 110, sweep_y), fill=(*TEAL, 235), width=4)


def render_stage(canvas: Image.Image, bid: str, bt: float, bdur: float, t_abs: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    cx = W * 0.5
    p = clamp(bt / max(bdur, 0.1))

    if bid == "b01":
        draw_network(canvas, 0.85 - 0.55 * ease_out(p), 0.25 + 0.55 * ease_out(p))
        d.rounded_rectangle((130, 1085, W - 130, 1190), radius=10, fill=(242, 234, 218, 240), outline=(*RULE, 220), width=2)
        t1 = "深度睡眠 = 大脑的夜间「草稿清理」"
        d.text((cx - d.textlength(t1, font=font("zh", 30)) * 0.5, 1118), t1, font=font("zh", 30), fill=(*INK, 245))

    elif bid == "b02":
        draw_network(canvas, 0.35 + 0.65 * ease_out(p), 0.15)
        pct = int(40 + 60 * ease_out(p))
        d.rounded_rectangle((130, 1085, W - 130, 1190), radius=10, fill=(242, 234, 218, 240), outline=(*CINNABAR, 180), width=2)
        t1 = f"清醒 16 小时 · 突触负荷度：{pct}%"
        d.text((cx - d.textlength(t1, font=font("zh", 30)) * 0.5, 1118), t1, font=font("zh", 30), fill=(*CINNABAR, 245))

    elif bid == "b03":
        sweep = 360 + ease_io(p) * 650
        draw_network(canvas, 1.0, 0.35 + 0.45 * p, sweep_y=sweep)
        # Delta slow wave graphic at bottom
        pts = [(130 + i * 10, 1125 + math.sin(i * 0.28 + t_abs * 4.0) * 26) for i in range(82)]
        d.line(pts, fill=(*TEAL, 235), width=4)
        d.text((130, 1068), "NREM 深度慢波（0.5–4 Hz）· 正在修剪约 20% 弱连接", font=font("zh", 24), fill=(*TEAL, 240))

    elif bid == "b04":
        draw_network(canvas, 0.08, 1.0)
        d.rounded_rectangle((130, 1075, W - 130, 1195), radius=10, fill=(242, 234, 218, 245), outline=(*AMBER, 220), width=2)
        t1 = "噪声草稿已清空 · 核心金色记忆通路加粗"
        d.text((cx - d.textlength(t1, font=font("zh", 28)) * 0.5, 1118), t1, font=font("zh", 28), fill=(*AMBER, 250))

    elif bid == "b05":
        # Split comparison bar: 睡满7.5h vs 熬夜4h
        d.text((140, 385), "夜间突触清理完成度对比", font=font("zh", 32), fill=(*INK, 245))
        bars = [
            ("睡满 7.5 小时", 0.92, TEAL, "情绪与记忆完成重整"),
            ("熬夜至凌晨 2 点", 0.34, CINNABAR, "昨日焦虑直接带入次日"),
        ]
        for idx, (lbl, val, col, note) in enumerate(bars):
            by = 490 + idx * 240
            d.text((140, by), lbl, font=font("zh", 30), fill=(*INK, 240))
            d.rounded_rectangle((140, by + 50, W - 140, by + 112), radius=10, fill=(234, 226, 212, 240))
            bw = int((W - 280) * val * ease_out(p))
            if bw > 20:
                d.rounded_rectangle((140, by + 50, 140 + bw, by + 112), radius=10, fill=(*col, 235))
            d.text((140, by + 128), note, font=font("zh", 24), fill=(*col, 235))

    else:
        # Warm night moon + calm core network + red seal
        d.ellipse((cx - 145, 550 - 145, cx + 145, 550 + 145), fill=(248, 234, 200, 250), outline=(*AMBER, 220), width=3)
        d.ellipse((cx - 88, 520 - 115, cx + 145, 520 + 115), fill=(*PLATE, 255))
        t_m = "今晚把剩下的交给黑夜"
        d.text((cx - d.textlength(t_m, font=font("zh", 38)) * 0.5, 760), t_m, font=font("zh", 38), fill=(*INK, 245))
        t_s = "睡一觉，大脑会悄悄替你拔掉多余的刺"
        d.text((cx - d.textlength(t_s, font=font("zh", 28)) * 0.5, 835), t_s, font=font("zh", 28), fill=(*SLATE, 235))
        sx0, sy0 = cx + 240, 1055
        d.rounded_rectangle((sx0, sy0, sx0 + 96, sy0 + 96), radius=10, outline=(*CINNABAR, 230), width=4)
        d.text((sx0 + 18, sy0 + 14), "静眠", font=font("zh", 30), fill=(*CINNABAR, 230))
        d.text((sx0 + 18, sy0 + 50), "重启", font=font("zh", 30), fill=(*CINNABAR, 230))


def draw_cover_art(im67: Image.Image):
    d = ImageDraw.Draw(im67, "RGBA")
    # Stylized clean pruned golden neural web inside cover plate (y=420..1020)
    pts = [(260 + (i % 4) * 185, 525 + (i // 4) * 145) for i in range(12)]
    for i in range(12):
        for j in range(i + 1, 12):
            if abs(pts[i][0] - pts[j][0]) <= 200 and abs(pts[i][1] - pts[j][1]) <= 160:
                is_g = (i + j) % 3 == 0
                d.line((pts[i][0], pts[i][1], pts[j][0], pts[j][1]), fill=(*AMBER, 240) if is_g else (*RULE, 180), width=6 if is_g else 2)
    for i, (px, py) in enumerate(pts):
        is_g = i in (1, 2, 5, 6, 9, 10)
        r = 16 if is_g else 10
        d.ellipse((px - r, py - r, px + r, py + r), fill=(*AMBER, 250) if is_g else (*SLATE, 200), outline=(*INK, 230), width=2)
    t = "深度睡眠 · 自动修剪约 20% 冗余突触"
    d.text((540 - d.textlength(t, font=font("zh", 30)) * 0.5, 945), t, font=font("zh", 30), fill=(*CINNABAR, 245))


def main():
    render_atlas_episode(
        slug=SLUG,
        ep_dir=EP_DIR,
        out_dir=OUT_DIR,
        bgm_filename="deep_ocean.mp3",
        masthead_left="科学图鉴 · 神经科学",
        masthead_right="NO.02 · 睡眠修剪",
        source_footer="数据来源：Tononi & Cirelli, Neuron (2014) 突触稳态假说（SHY）",
        science_beat_ids={"b01", "b02", "b03", "b04", "b05"},
        beats=BEATS,
        stage_fn=render_stage,
        cover_draw_fn=draw_cover_art,
        cover_badge="科学图鉴 · 神经科学",
        cover_l1="睡觉时大脑在",
        cover_l2="悄悄删除草稿",
        cover_sub="睡一觉不是逃避 · 是大脑在帮你拔刺",
        short_title="睡觉时大脑在悄悄删草稿",
        douyin_title="神经科学告诉你：为什么睡一觉烦恼轻一半？深度睡眠会修剪20%冗余连接",
        desc_body=(
            "你有没有发现，很多白天让你焦虑到窒息的事，好好睡一觉，醒来突然就没那么刺痛了？\n\n"
            "神经科学家托诺尼提出的「突触稳态假说（SHY）」指出：清醒时大脑神经元不断长出新连接、塞满杂念与情绪；进入深度睡眠后，大脑会自动修剪掉白天约 20% 的弱连接，删掉情绪草稿，只把真正重要的记忆加粗留存。\n\n"
            "熬夜不是偷时间，只是跳过了大脑的夜间清理程序。今晚别硬扛了，早点关灯睡觉吧。\n\n"
            "👍 今晚准备早点睡的你，点个「推荐」\n"
            "👉 转给那个总爱熬夜内耗的朋友\n"
            "💬 你昨晚是几点放下手机睡觉的？评论区打卡"
        ),
        tags=["脑科学", "睡眠科普", "熬夜", "科学图鉴", "反内耗"],
        pinned_comment="💬 诚实打卡：你昨晚是几点真正闭眼睡着的？今晚打算几点睡？",
        followup_comment="💡 很多晚上想不通的死胡同，其实不是你不够聪明，只是大脑的内存太久没清理了。",
        seed=202602,
    )


if __name__ == "__main__":
    main()
