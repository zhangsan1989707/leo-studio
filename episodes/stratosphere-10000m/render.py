#!/opt/homebrew/bin/python3.13
"""NO.07: stratosphere-10000m — 为什么飞机要飞在一万米平流层."""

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

SLUG = "stratosphere-10000m"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG

BEATS = [
    {
        "id": "b01",
        "chapter": "航空物理 · 01",
        "headline": "为什么民航客机都要爬到一万米",
        "narration": "每次坐飞机起飞，最颠簸、最让人抓紧扶手的，永远是刚穿过厚重云层的那几分钟。为什么客机非要拼命爬到一万米高空？",
        "sub": "起飞穿云时总是剧烈颠簸\n为什么客机一定要爬升到一万米高空？",
        "highlight": "一万米高空",
    },
    {
        "id": "b02",
        "chapter": "对流层风暴 · 02",
        "headline": "地面到 10 公里：气流翻滚的对流层",
        "narration": "因为地面到一万米属于对流层，这里集中了地球几乎所有的雷暴、积雨云和剧烈垂直气流，空气稠密，飞得越低越颠簸。",
        "sub": "0–10 km 对流层集中了雷暴与垂直气流\n空气稠密，飞得越低阻力越大、越颠簸",
        "highlight": "雷暴与垂直气流",
    },
    {
        "id": "b03",
        "chapter": "平流层秘境 · 03",
        "headline": "跨过 10 公里：空气稀薄到只剩三成",
        "narration": "可一旦冲破云顶进入平流层，神奇的事发生了：气流瞬间转为水平稳流，空气密度降到地面的三分之一，飞行阻力骤降，油耗省下近一半。",
        "sub": "进入平流层后空气密度降至约 30%\n气流转为水平稳流，阻力与油耗骤降",
        "highlight": "空气密度降至约 30%",
    },
    {
        "id": "b04",
        "chapter": "穿云之后 · 04",
        "headline": "地面暴雨倾盆，云上永远晴空万里",
        "narration": "哪怕地面正在狂风暴雨，只要爬升到一万米以上，舷窗外永远是湛蓝的晴空和耀眼的阳光，安静得像另一个世界。",
        "sub": "哪怕地面正在狂风暴雨\n一万米以上的舷窗外，永远晴空万里",
        "highlight": "永远晴空万里",
    },
    {
        "id": "b05",
        "chapter": "人生高度 · 05",
        "headline": "很多颠簸，只是因为还在穿云层",
        "narration": "人的成长其实也遵循同样的空气动力学。当你觉得四周全是摩擦、阻力、质疑和颠簸时，往往是因为你正处在拼命爬升的对流层。",
        "sub": "四周全是阻力、质疑与颠簸时\n往往是因为你正处在爬升的对流层",
        "highlight": "爬升的对流层",
    },
    {
        "id": "b06",
        "chapter": "穿越云顶 · 06",
        "headline": "稳住姿态，再往上走一程就安静了",
        "narration": "别在颠簸最剧烈的时候放弃爬升。稳住机翼，穿过这层厚云，属于你的平流层就在上面等着你。",
        "sub": "稳住姿态，穿过这层厚重的云\n属于你的平流层，就在上面安静等着你",
        "highlight": "属于你的平流层",
    },
]


def draw_plane(d: ImageDraw.ImageDraw, cx: float, cy: float, angle_deg: float = 0.0, col: tuple = INK):
    rad = math.radians(angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def r(x, y):
        return (cx + x * ca - y * sa, cy + x * sa + y * ca)

    # Sleek editorial silhouette
    d.polygon([r(46, 0), r(-36, -9), r(-44, 0), r(-36, 9)], fill=col)
    d.polygon([r(10, 0), r(-12, -38), r(-22, -38), r(-8, 0)], fill=col)
    d.polygon([r(10, 0), r(-12, 38), r(-22, 38), r(-8, 0)], fill=col)
    d.polygon([r(-28, 0), r(-42, -16), r(-46, -16), r(-38, 0)], fill=col)


def render_stage(canvas: Image.Image, bid: str, bt: float, bdur: float, t_abs: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    cx = W * 0.5
    p = clamp(bt / max(bdur, 0.1))

    if bid in ("b01", "b02", "b03", "b04"):
        # Atmospheric cross-section: Stratosphere (top) vs Troposphere (bottom)
        split_y = 665
        # Stratosphere calm zone
        d.rectangle((92, 330, W - 92, split_y), fill=(228, 240, 246, 200))
        # Troposphere turbulent zone
        d.rectangle((92, split_y, W - 92, 1045), fill=(238, 228, 214, 200))
        d.line((92, split_y, W - 92, split_y), fill=(*TEAL, 235), width=3)

        d.text((116, 352), "平流层（10–12 km）· 水平稳流 · 密度 ≈ 30%", font=font("zh", 24), fill=(*TEAL, 245))
        d.text((116, split_y + 18), "对流层（0–10 km）· 雷暴云团 · 强垂直湍流", font=font("zh", 24), fill=(*CINNABAR, 235))

        # Horizontal laminar flow lines in stratosphere
        for i in range(4):
            yy = 430 + i * 52
            d.line((130, yy, W - 130, yy), fill=(*TEAL, 95), width=2)
        # Turbulent squiggly lines in troposphere
        for i in range(3):
            yy = 765 + i * 85
            pts = [(130 + k * 14, yy + math.sin(k * 0.7 + t_abs * 5 + i) * 18) for k in range(58)]
            d.line(pts, fill=(*CINNABAR, 115), width=3)

        # Plane climbing from troposphere into stratosphere
        if bid == "b01":
            px, py, ang = 280 + p * 260, 880 - p * 160 + math.sin(t_abs * 14) * 8, -22
        elif bid == "b02":
            px, py, ang = 420 + p * 180, 825 + math.sin(t_abs * 16) * 12, -12
        elif bid == "b03":
            px, py, ang = 220 + ease_io(p) * 580, 740 - ease_io(p) * 235, -18 * (1 - p)
        else:
            px, py, ang = 240 + p * 560, 495, 0
            # Golden sun in stratosphere
            d.ellipse((W - 220, 385, W - 140, 465), fill=(*AMBER, 235))
        draw_plane(d, px, py, ang, (*INK, 245))

        d.rounded_rectangle((130, 1085, W - 130, 1185), radius=10, fill=(242, 234, 218, 240), outline=(*RULE, 220), width=2)
        alt = 3200 if bid == "b02" else (int(6500 + 4000 * p) if bid == "b03" else (10800 if bid == "b04" else int(2500 + 3500 * p)))
        t = f"当前巡航高度：{alt:,} 米 · {'平流层平稳巡航' if alt >= 10000 else '穿越对流层湍流'}"
        d.text((cx - d.textlength(t, font=font("zh", 28)) * 0.5, 1118), t, font=font("zh", 28), fill=(*(TEAL if alt >= 10000 else CINNABAR), 245))

    else:
        # b05 & b06: Clean golden horizon above cloud band + Red Seal
        d.ellipse((cx - 85, 480 - 85, cx + 85, 480 + 85), fill=(248, 228, 178, 245), outline=(*AMBER, 220), width=3)
        draw_plane(d, cx, 480, 0, (*INK, 245))
        d.line((130, 625, W - 130, 625), fill=(*AMBER, 220), width=4)
        t1 = "穿过云层之后，天空突然安静了"
        d.text((cx - d.textlength(t1, font=font("zh", 36)) * 0.5, 745), t1, font=font("zh", 36), fill=(*INK, 245))
        t2 = "别在最颠簸的爬升期，交出你的高度"
        d.text((cx - d.textlength(t2, font=font("zh", 28)) * 0.5, 825), t2, font=font("zh", 28), fill=(*SLATE, 235))
        if bid == "b06":
            sx0, sy0 = cx + 240, 1055
            d.rounded_rectangle((sx0, sy0, sx0 + 96, sy0 + 96), radius=10, outline=(*CINNABAR, 230), width=4)
            d.text((sx0 + 18, sy0 + 14), "穿云", font=font("zh", 30), fill=(*CINNABAR, 230))
            d.text((sx0 + 18, sy0 + 50), "见晴", font=font("zh", 30), fill=(*CINNABAR, 230))


def draw_cover_art(im67: Image.Image):
    d = ImageDraw.Draw(im67, "RGBA")
    d.rectangle((102, 440, 978, 705), fill=(228, 240, 246, 210))
    d.rectangle((102, 705, 978, 930), fill=(238, 228, 214, 210))
    d.line((102, 705, 978, 705), fill=(*TEAL, 240), width=4)
    d.text((130, 465), "10,000 米平流层 · 晴空稳流", font=font("zh", 28), fill=(*TEAL, 245))
    d.text((130, 735), "0–10,000 米对流层 · 雷暴颠簸", font=font("zh", 28), fill=(*CINNABAR, 235))
    draw_plane(d, 560, 580, -8, (*INK, 250))
    t = "穿过云顶，阻力骤降 · 天空瞬间安静"
    d.text((540 - d.textlength(t, font=font("zh", 28)) * 0.5, 955), t, font=font("zh", 28), fill=(*INK, 245))


def main():
    render_atlas_episode(
        slug=SLUG,
        ep_dir=EP_DIR,
        out_dir=OUT_DIR,
        bgm_filename="epic_breakthrough.mp3",
        masthead_left="科学图鉴 · 航空物理",
        masthead_right="NO.07 · 万米平流层",
        source_footer="物理原理：标准大气层结（ISA）对流层与平流层空气动力学",
        science_beat_ids={"b01", "b02", "b03", "b04"},
        beats=BEATS,
        stage_fn=render_stage,
        cover_draw_fn=draw_cover_art,
        cover_badge="科学图鉴 · 航空物理",
        cover_l1="为什么飞机都要",
        cover_l2="爬到一万米高空",
        cover_sub="很多颠簸 · 只是因为你还在穿云层",
        short_title="为什么飞机非要飞在一万米",
        douyin_title="航空物理告诉你：为什么起飞最颠簸？冲过10000米平流层，天空突然安静了",
        desc_body=(
            "每次起飞穿云时总是剧烈颠簸，为什么民航客机一定要拼命爬升到一万米高空？\n\n"
            "因为 0–10 公里对流层集中了几乎所有雷暴与垂直乱流，空气稠密阻力极大；一旦冲破云顶进入平流层，空气密度降到地面的 30%，气流瞬间转为水平稳流，油耗骤降，舷窗外永远是晴空万里。\n\n"
            "当你觉得四周全是摩擦与颠簸，往往是因为你正处在拼命爬升的对流层。稳住姿态，再往上走一程，属于你的平流层就在上面。\n\n"
            "👍 正在努力穿云爬升的你，点个「推荐」\n"
            "👉 转给那个最近身处低谷、感觉很颠簸的朋友\n"
            "💬 你现在正处在「穿云颠簸期」还是「平稳巡航期」？"
        ),
        tags=["航空科普", "物理", "成长感悟", "科学图鉴", "励志"],
        pinned_comment="💬 正在经历颠簸爬升期的朋友，评论区留一句「稳住高度」，互相打个气。",
        followup_comment="💡 地面暴雨倾盆的时候，一万米之上其实一直在出太阳。",
        seed=202607,
    )


if __name__ == "__main__":
    main()
