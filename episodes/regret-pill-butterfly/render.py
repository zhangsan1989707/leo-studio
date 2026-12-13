#!/opt/homebrew/bin/python3.13
"""
100% Original Visual Science Essay (Upgraded v2: 3D Cosmic Light-Beam Bifurcation Opening + Clean Finale)
Slug: regret-pill-butterfly
Title: 如果真有「后悔药」，改掉那次错误你会更幸福吗？
Format: 1280x720 (16:9), 30fps, 54.0s, H.264/AAC (-14 LUFS)
"""

from __future__ import annotations

import math
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _cinematic_essay_lib import (
    BG_DAWN,
    BG_NIGHT,
    CORAL,
    FPS,
    GOLD,
    H,
    ROOT,
    SILVER,
    TEAL,
    W,
    WARM_SUB,
    WHITE,
    clamp,
    draw_pure_zh_captions,
    ease_io,
    ease_out,
    font,
    lerp,
    lerp_rgb,
    render_cinematic_essay,
)

SLUG = "regret-pill-butterfly"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG
DUR = 54.0

CAPTIONS = [
    (0.0, 5.2, "如果真有一颗「后悔药」，改掉那次错误你会更幸福吗？", ["后悔药", "更幸福吗"], "混沌力学与心理学给出的答案，和大多数人的直觉截然相反"),
    (5.2, 15.0, "1961 年气象学家洛伦兹发现：初始值仅差 0.000127，两条轨迹彻底分叉", ["0.000127", "彻底分叉"], "这就是著名的「蝴蝶效应」——微小改动会改写整条后续命运"),
    (15.0, 24.0, "一旦你伸手抹掉十年前的弯路，顺着它发生的一切也会跟着熄灭", ["跟着熄灭"], "包括后来遇见的人、意外的转机，以及好不容易长大的自己"),
    (24.0, 32.8, "康奈尔大学追踪研究更扎心：短期后悔做错的事，长期七成五后悔没做的事", ["七成五后悔没做的事"], "时间越久，人越容易原谅犯过的错，却放不下当初的怯懦"),
    (32.8, 38.8, "可我们还是常常困在「要是当初……」的沙漏里，反复消耗今天", ["要是当初"], "一边责怪昨天的自己，一边又错过了眼前的路口"),
    (38.8, 46.4, "其实，世上从来没有能改写过去的药", ["没有能改写过去的药"], "但每一步走过的弯路，都把你稳稳带到了此刻能重新选择的今天"),
    (46.4, 54.0, "现在就去做那件怕以后后悔的事——今天，就是最好的后悔药。", ["最好的后悔药"], "和过去的自己握手言和，把遗憾留在昨天，把勇气留给现在"),
]

RNG = np.random.default_rng(2026121204)
STARS = [(int(RNG.integers(30, W - 30)), int(RNG.integers(140, 440)), float(RNG.uniform(0.3, 1.0)), float(RNG.uniform(0, 6.28))) for _ in range(56)]


def draw_clean_horizon_ripples(d: ImageDraw.ImageDraw, t: float, horizon_y: int, warm_mix: float) -> None:
    hor_col = lerp_rgb((56, 82, 118), (242, 188, 114), warm_mix)
    d.line((0, horizon_y, W, horizon_y), fill=(*hor_col, 145), width=2)
    for k in range(4):
        ry = horizon_y + 16 + k * 14
        rw = 210 + k * 65
        sh = math.sin(t * 1.6 + k * 0.9) * 18
        alpha = int((65 - k * 12) * (0.4 + 0.6 * warm_mix))
        d.line((W * 0.5 - rw * 0.5 + sh, ry, W * 0.5 + rw * 0.5 + sh, ry), fill=(*GOLD, alpha), width=2)


def render_frame(frame_idx: int, with_captions: bool = True) -> Image.Image:
    t = frame_idx / FPS
    warm_mix = ease_io((t - 38.4) / 3.4) if t > 38.4 else 0.0
    bg_arr = (BG_NIGHT * (1.0 - warm_mix) + BG_DAWN * warm_mix).astype(np.uint8)
    canvas = Image.fromarray(bg_arr, mode="RGB").convert("RGBA")
    d = ImageDraw.Draw(canvas, "RGBA")
    horizon_y = int(H * 0.68)

    if 1.0 - warm_mix * 0.85 > 0.05:
        for sx, sy, br, ph in STARS:
            tw = 0.55 + 0.45 * math.sin(t * 2.0 + ph)
            d.ellipse((sx - 1, sy - 1, sx + 1, sy + 1), fill=(215, 228, 248, int(155 * br * tw * (1.0 - warm_mix * 0.85))))

    if warm_mix > 0.01:
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow, "RGBA")
        sun_y = horizon_y - int(22 * warm_mix)
        for r, af in [(350, 0.16), (225, 0.24), (125, 0.36), (58, 0.52)]:
            gd.ellipse((W * 0.5 - r, sun_y - r * 0.62, W * 0.5 + r, sun_y + r * 0.62), fill=(245, 186, 102, int(255 * warm_mix * af)))
        canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(radius=18)))
        d = ImageDraw.Draw(canvas, "RGBA")

    if t < 5.2:
        # 0-5.2s UNIQUE OPENING: Deep-Space Volumetric Light-Beam Splitting Through a 3D Glowing Time Prism
        p = ease_out(clamp(t / 3.8))
        nx, ny = 470, 395

        # Volumetric bloom layer for dual cosmic light trails
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov, "RGBA")
        # Incoming white-gold timeline beam from left
        od.line((90, ny, nx, ny), fill=(225, 236, 255, 210), width=10)
        # Upper branch: cool cyan-coral "重来轨迹"
        up_pts = [(nx + u * 660 * p, ny - (u ** 1.35) * 165 * p + math.sin(u * 6 + t * 2) * 8) for u in np.linspace(0, 1, 45)]
        # Lower branch: radiant golden "此刻轨迹"
        dn_pts = [(nx + u * 660 * p, ny + (u ** 1.25) * 135 * p + math.cos(u * 5 + t * 2) * 8) for u in np.linspace(0, 1, 45)]
        if len(up_pts) >= 2:
            od.line(up_pts, fill=(*CORAL, 195), width=10)
            od.line(dn_pts, fill=(*GOLD, 225), width=12)
        # Prism core aura
        od.ellipse((nx - 72, ny - 72, nx + 72, ny + 72), fill=(*GOLD, 95))
        canvas.alpha_composite(ov.filter(ImageFilter.GaussianBlur(radius=10)))
        d = ImageDraw.Draw(canvas, "RGBA")

        # Sharp inner core lines
        d.line((90, ny, nx, ny), fill=(*WHITE, 240), width=3)
        if len(up_pts) >= 2:
            d.line(up_pts, fill=(255, 195, 185, 235), width=3)
            d.line(dn_pts, fill=(255, 244, 200, 250), width=4)
            ux, uy = up_pts[-1]
            dx, dy = dn_pts[-1]
            d.ellipse((ux - 7, uy - 7, ux + 7, uy + 7), fill=(*CORAL, 250))
            d.ellipse((dx - 9, dy - 9, dx + 9, dy + 9), fill=(255, 246, 208, 255))

        # 3D faceted diamond time-prism at nexus
        prism_outer = [(nx, ny - 44), (nx + 36, ny), (nx, ny + 44), (nx - 36, ny)]
        prism_left = [(nx, ny - 44), (nx, ny + 44), (nx - 36, ny)]
        prism_right = [(nx, ny - 44), (nx + 36, ny), (nx, ny + 44)]
        d.polygon(prism_left, fill=(32, 48, 76, 235))
        d.polygon(prism_right, fill=(215, 168, 92, 235))
        d.polygon(prism_outer, outline=(255, 240, 195, 250), width=2)

        # Clean floating spatial annotations (no boxes!)
        d.text((155, ny - 36), "十年前的路口", font=font("zh", 22), fill=(*SILVER, 225))
        d.text((nx - 54, ny + 58), "吃下后悔药？", font=font("zh", 20), fill=(*GOLD, 245))
        if p > 0.5:
            a_lbl = int(240 * clamp((p - 0.5) / 0.4))
            d.text((875, 212), "改掉错误 · 后续轨迹彻底重置", font=font("zh", 22), fill=(*CORAL, a_lbl))
            d.text((875, 558), "保留弯路 · 才拼出此刻的你", font=font("zh", 22), fill=(*GOLD, a_lbl))

    elif t < 15.0:
        p = ease_io((t - 5.2) / 7.8)
        x0, y0, x1, y1 = 185, 210, W - 185, 520
        d.rounded_rectangle((x0 - 25, y0 - 18, x1 + 25, y1 + 88), radius=16, fill=(10, 16, 28, 220), outline=(72, 92, 126, 150), width=2)
        mid_y = (y0 + y1) * 0.5
        pts_a, pts_b = [], []
        for i in range(160):
            u = i / 159.0
            if u > p:
                break
            px = x0 + u * (x1 - x0)
            base = math.sin(u * 13.0) * 52
            div = (max(0.0, u - 0.24) ** 1.75) * 185
            ya = mid_y + base - div * math.cos(u * 16.0)
            yb = mid_y + base + div * math.sin(u * 14.0 + 0.6)
            pts_a.append((px, clamp(ya, y0 + 12, y1 - 12)))
            pts_b.append((px, clamp(yb, y0 + 12, y1 - 12)))
        if len(pts_a) >= 2:
            d.line(pts_a, fill=(*TEAL, 235), width=4)
            d.line(pts_b, fill=(*GOLD, 240), width=4)
        d.text((x0 + 18, y0 + 6), "轨迹 A：初始值 0.506127", font=font("zh", 20), fill=(*TEAL, 245))
        d.text((x0 + 18, y0 + 36), "轨迹 B：初始值 0.506000（仅差 0.000127）", font=font("zh", 20), fill=(*GOLD, 245))
        src = "1961 爱德华·洛伦兹气象模型 · 微小改写引发彻底分叉"
        d.text(((W - d.textlength(src, font=font("zh", 18))) * 0.5, y1 + 30), src, font=font("zh", 18), fill=(*SILVER, 220))

    elif t < 24.0:
        p = clamp((t - 15.0) / 7.5)
        nodes = [
            (230, 380, "十年前那次弯路", 0.0),
            (460, 290, "换了座城市", 0.22),
            (460, 470, "绕路学了新技能", 0.28),
            (725, 245, "遇见重要的人", 0.48),
            (725, 385, "结识挚友", 0.55),
            (725, 505, "意外的转机", 0.62),
            (1015, 370, "此刻的你", 0.78),
        ]
        edges = [(0, 1), (0, 2), (1, 3), (1, 4), (2, 4), (2, 5), (3, 6), (4, 6), (5, 6)]
        for i, j in edges:
            fade_off = clamp((p - nodes[j][3]) / 0.16)
            col = lerp_rgb(GOLD, (56, 68, 86), fade_off)
            d.line((nodes[i][0], nodes[i][1], nodes[j][0], nodes[j][1]), fill=(*col, int(225 - 140 * fade_off)), width=3)
        for idx, (nx, ny, lbl, th) in enumerate(nodes):
            fade_off = clamp((p - th) / 0.16)
            col = CORAL if idx == 0 else lerp_rgb(GOLD, (68, 78, 96), fade_off)
            r = 16 if idx in (0, 6) else 12
            d.ellipse((nx - r, ny - r, nx + r, ny + r), fill=(*col, int(245 - 120 * fade_off)), outline=(*WHITE, int(190 - 120 * fade_off)), width=2)
            d.text((nx - d.textlength(lbl, font=font("zh", 20)) * 0.5, ny + 22), lbl, font=font("zh", 20), fill=(*col, int(245 - 120 * fade_off)))

        warn = "抹掉那个遗憾节点，顺着它发生的美好也会一并消失"
        d.text(((W - d.textlength(warn, font=font("zh", 22))) * 0.5, 596), warn, font=font("zh", 22), fill=(*CORAL, 240))

    elif t < 32.8:
        p = ease_out((t - 24.0) / 4.2)
        d.rounded_rectangle((175, 200, W - 175, 575), radius=16, fill=(10, 18, 30, 220), outline=(72, 92, 126, 150), width=2)
        d.text((230, 248), "短期内（几天到几周）", font=font("zh", 24), fill=(*SILVER, 240))
        if p > 0.04:
            d.rounded_rectangle((230, 294, 230 + max(16, int(430 * p)), 344), radius=8, fill=(*CORAL, 220))
            x_s2 = 230 + max(16, int(430 * p)) + 8
            x_e2 = max(x_s2 + 12, 230 + int(820 * p))
            d.rounded_rectangle((x_s2, 294, x_e2, 344), radius=8, fill=(*SILVER, 150))
            d.text((246, 306), "更后悔「做错的事」53%", font=font("zh", 20), fill=(*WHITE, 250))

        d.text((230, 396), "拉长到数年后（长期回望）", font=font("zh", 24), fill=(*GOLD, 250))
        if p > 0.04:
            d.rounded_rectangle((230, 442, 230 + max(16, int(205 * p)), 492), radius=8, fill=(*SILVER, 140))
            x_l2 = 230 + max(16, int(205 * p)) + 8
            x_le2 = max(x_l2 + 12, 230 + int(820 * p))
            d.rounded_rectangle((x_l2, 442, x_le2, 492), radius=8, fill=(*GOLD, 240))
            d.text((x_l2 + 20, 454), "高达 75% 后悔「当时没敢去做的事」", font=font("zh", 22), fill=(18, 22, 30, 255))

        src = "心理学出处：康奈尔大学 Gilovich & Medvec (1995)《心理学评论》遗憾追踪研究"
        d.text(((W - d.textlength(src, font=font("zh", 17))) * 0.5, 608), src, font=font("zh", 17), fill=(*SILVER, 210))

    elif t < 38.8:
        cx, cy = W * 0.5, 375
        for k in range(3):
            r = 85 + k * 42
            ang = t * (1.2 - k * 0.3) * (1 if k % 2 == 0 else -1)
            d.arc((cx - r, cy - r, cx + r, cy + r), start=math.degrees(ang), end=math.degrees(ang) + 210, fill=(*(CORAL if k == 0 else SILVER), 180 - k * 35), width=3)
        txt = "要是当初……"
        d.text((cx - d.textlength(txt, font=font("zh", 36)) * 0.5, cy - 20), txt, font=font("zh", 36), fill=(*CORAL, 245))
        sub = "反复回放无法改写的昨天，只会悄悄偷走今天"
        d.text((cx - d.textlength(sub, font=font("zh", 22)) * 0.5, 565), sub, font=font("zh", 22), fill=(*SILVER, 225))

    else:
        # 38.8-54.0s: Golden Dawn — Clean Ripples Above Text + Converging Golden Beam Forward
        draw_clean_horizon_ripples(d, t, horizon_y, warm_mix)

        cx, cy = W * 0.5, 380
        for offset, col in [(-95, SILVER), (-35, WARM_SUB), (45, WARM_SUB), (105, SILVER)]:
            pts = [(160 + i * 24, cy + offset * (1.0 - (i / 20.0) ** 1.3) + math.sin(i * 0.6 + offset) * 14 * (1.0 - i / 20.0)) for i in range(21)]
            d.line(pts, fill=(*col, int(145 * warm_mix + 45)), width=3)
        fwd_len = lerp(40, 440, ease_out((t - 38.8) / 4.5))
        d.line((cx, cy, cx + fwd_len, cy - 42 * (fwd_len / 440)), fill=(*GOLD, 250), width=6)
        d.ellipse((cx - 16, cy - 16, cx + 16, cy + 16), fill=(255, 242, 198, 255), outline=(*GOLD, 255), width=3)
        d.text((cx - d.textlength("今天", font=font("zh", 24)) * 0.5, cy + 28), "今天", font=font("zh", 24), fill=(*GOLD, 255))

        if t >= 46.4:
            a_end = int(245 * ease_out((t - 46.4) / 1.2))
            q = "现在去做那件怕后悔的事，就是最好的后悔药"
            d.text(((W - d.textlength(q, font=font("zh", 28))) * 0.5, 582), q, font=font("zh", 28), fill=(*GOLD, a_end))
            src = "科学依据：洛伦兹混沌模型 (1961) · Gilovich & Medvec (1995) 遗憾心理学"
            d.text(((W - d.textlength(src, font=font("zh", 16))) * 0.5, 636), src, font=font("zh", 16), fill=(*WARM_SUB, int(a_end * 0.85)))

    if with_captions:
        draw_pure_zh_captions(d, CAPTIONS, t, warm_mix)

    if t < 0.45 or t > DUR - 1.0:
        fade = clamp(t / 0.45) if t < 0.45 else clamp((DUR - t) / 1.0)
        canvas.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * (1.0 - fade)))))

    return canvas.convert("RGB")


def main() -> None:
    out_mp4 = render_cinematic_essay(
        slug=SLUG,
        ep_dir=EP_DIR,
        out_dir=OUT_DIR,
        duration=DUR,
        render_frame_fn=render_frame,
        hero_time_s=45.0,
        badge_text="心理科普",
        title_16x9=("如果真有后悔药", "改掉错误会更幸福吗"),
        title_3x4=("如果真有后悔药", "你会吃下去吗"),
        bottom_pill="75% 长期遗憾来自没敢做 · 今天就是后悔药",
        short_title="如果真有后悔药你会吃吗",
        desc_body=(
            "如果真有一颗后悔药，能让你回到过去改掉一次错误，你会吃吗？\n\n"
            "1961 年洛伦兹的混沌模型早就揭示：哪怕初始值只改了 0.000127，两条人生轨迹也会彻底分叉——抹掉那个遗憾的同时，后来遇见的人与此刻的你，也会跟着消失。\n\n"
            "而康奈尔大学追踪研究发现：拉长到数年后，高达 75% 的遗憾都不是「做错了」，而是「当时没敢去做」。今天出发，就是最好的后悔药。\n\n"
            "👍 愿意和过去的自己和解，点个「推荐」\n"
            "👉 转给那个偶尔还会纠结「要是当初」的朋友\n"
            "💬 如果真有后悔药，你会选择吃，还是不吃？"
        ),
        tags=["蝴蝶效应", "心理科普", "后悔药", "人生感悟", "治愈系"],
        pinned_comment="💬 评论区选一个：如果真有后悔药，你会【A. 吃，重来一次】还是【B. 不吃，珍惜现在】？",
        followup_comment="💡 心理学家 Gilovich 指出，人很容易为「做错的事」找到合理化解释，却很难对「从未尝试过的事」释怀。",
        originality_md=(
            "# 原创性与去同质化说明（regret-pill-butterfly v2）\n\n"
            "- **科学依据**：Edward Lorenz (1961) 气象混沌蝴蝶效应（`0.506127` vs `0.506`）；Thomas Gilovich & Victoria Medvec (1995), *Psychological Review* 长期遗憾追踪研究。\n"
            "- **原创重构 v2**：\n"
            "  1. 独立设计「深空 3D 菱形时间棱镜 + 双轨体积光束分叉」差异化开场，零套模板对比框。\n"
            "  2. 片尾水面波纹严格收束在安全区上方，零文字遮挡。\n"
            "  3. 本地实时合成独立调性（key_shift=-4, 76 BPM）治愈钢琴原声配乐。\n"
        ),
        bgm_key_shift=-4,
        bgm_tempo_bpm=76.0,
    )
    shutil.copy2(OUT_DIR / "cover_16x9.png", OUT_DIR / "cover.png")
    print(f"DONE_V2: {out_mp4}")


if __name__ == "__main__":
    main()
