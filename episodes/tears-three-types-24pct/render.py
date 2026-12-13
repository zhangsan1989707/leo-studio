#!/opt/homebrew/bin/python3.13
"""
100% Original Visual Science Essay (Upgraded v2: True 3D Shaded Translucent Teardrops Opening + Clean Finale)
Slug: tears-three-types-24pct
Title: 为什么哭完真的会轻松？情绪眼泪的蛋白质多出 24%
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

SLUG = "tears-three-types-24pct"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG
DUR = 54.0

CAPTIONS = [
    (0.0, 5.2, "为什么痛快哭一场真的会轻松？情绪眼泪的蛋白质多出 24%", ["蛋白质多出 24%"], "切洋葱流的泪和委屈时流的泪，在化学成分上根本不是同一种水"),
    (5.2, 14.5, "人类其实拥有三种眼泪：润眼的基础泪、排异的反射泪，以及情绪泪", ["三种眼泪", "情绪泪"], "前两种只负责保护眼球，唯有第三种，是人类情感独有的生理出口"),
    (14.5, 24.0, "1981 年生物化学家弗雷发现：情绪泪比反射泪多出约 24% 蛋白质", ["多出约 24% 蛋白质"], "里面携带着与压力相关的荷尔蒙，以及天然舒缓镇痛物质"),
    (24.0, 32.8, "在偏振光显微镜下风干结晶，三种眼泪甚至会长出完全不同的纹理", ["完全不同的纹理"], "喜极而泣、悲伤、洋葱刺激——每一滴泪都有独一无二的微观雪花"),
    (32.8, 38.8, "可长大以后，我们学会了在深夜的车里多坐十分钟，死死忍住不哭", ["多坐十分钟", "死死忍住"], "总怕一掉眼泪，就显得自己不够体面、不够坚强"),
    (38.8, 46.4, "其实，流泪从来不是失控的证据", ["不是失控的证据"], "那是身体在你快撑不住时，主动替你卸载超载压力的温柔机制"),
    (46.4, 54.0, "想哭的时候，就安心哭一场。你只是心还柔软，并非软弱。", ["心还柔软", "并非软弱"], "眼泪会替你带走一部分重量，天亮后，一切都会轻一点"),
]

RNG = np.random.default_rng(2026121203)
STARS = [(int(RNG.integers(30, W - 30)), int(RNG.integers(140, 440)), float(RNG.uniform(0.3, 1.0)), float(RNG.uniform(0, 6.28))) for _ in range(48)]

_DROP_CACHE: dict[tuple[int, tuple[int, int, int]], Image.Image] = {}


def make_3d_teardrop(radius: int, base_rgb: tuple[int, int, int]) -> Image.Image:
    """True 3D ray-shaded translucent glass/liquid teardrop with Fresnel rim, curved specular & caustic core."""
    key = (radius, base_rgb)
    if key in _DROP_CACHE:
        return _DROP_CACHE[key]
    rw, rh = int(radius * 2.3), int(radius * 3.1)
    ys, xs = np.mgrid[0:rh, 0:rw].astype(np.float32)
    # Normalized drop coords: y in [-1.5, 1.0] (tip at top -1.35, belly at +0.35)
    ux = (xs - rw * 0.5) / float(radius)
    uy = (ys - rh * 0.58) / float(radius)

    # Smooth teardrop radial profile: narrow cone top smoothly blending into spherical bottom
    t_top = np.clip((uy + 1.38) / 1.72, 0.0, 1.0)
    max_r = np.where(
        uy < 0.34,
        np.sin(np.clip(t_top, 0.0, 1.0) * math.pi * 0.5) ** 1.38 * 0.96,
        np.sqrt(np.clip(1.0 - ((uy - 0.34) / 0.72) ** 2, 0.0, 1.0)) * 0.96,
    )
    inside = (uy >= -1.38) & (uy <= 1.06) & (np.abs(ux) < max_r)
    safe_r = np.maximum(max_r, 1e-4)
    nx = np.clip(ux / safe_r, -1.0, 1.0)
    ny = np.clip((uy - 0.12) / 1.25, -1.0, 1.0) * 0.65
    nz = np.sqrt(np.clip(1.0 - nx * nx - ny * ny * 0.55, 0.02, 1.0))
    nlen = np.sqrt(nx * nx + ny * ny + nz * nz + 1e-6)
    nx, ny, nz = nx / nlen, ny / nlen, nz / nlen

    # Key light from upper-left + caustic bounce from bottom + crisp Fresnel rim
    ndotl = np.clip(nx * (-0.48) + ny * (-0.56) + nz * 0.68, 0.0, 1.0)
    caustic = np.clip(nx * 0.15 + ny * 0.78 + nz * 0.45, 0.0, 1.0) ** 2.4
    fresnel = (1.0 - np.clip(nz, 0.0, 1.0)) ** 2.2
    spec = np.clip(nx * (-0.32) + ny * (-0.42) + nz * 0.85, 0.0, 1.0) ** 42.0

    b = np.array(base_rgb, dtype=np.float32)
    rgb = (
        b * (0.28 + 0.65 * ndotl[..., None] + 0.72 * caustic[..., None])
        + (b * 0.65 + 95.0) * (fresnel[..., None] * 0.85)
        + np.array([255.0, 250.0, 238.0], dtype=np.float32) * (spec[..., None] * 0.95)
    )
    # Soft antialiased edge
    dist_edge = max_r - np.abs(ux)
    edge_a = np.clip(dist_edge * radius * 0.65, 0.0, 1.0)
    alpha = np.where(inside, edge_a * (0.68 + 0.32 * fresnel + 0.25 * spec), 0.0)

    rgba = np.zeros((rh, rw, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    img = Image.fromarray(rgba, mode="RGBA")
    _DROP_CACHE[key] = img
    return img


def paste_3d_drop(canvas: Image.Image, cx: float, cy: float, radius: int, col: tuple[int, int, int]) -> None:
    sp = make_3d_teardrop(radius, col)
    sw, sh = sp.size
    canvas.alpha_composite(sp, (int(cx - sw * 0.5), int(cy - sh * 0.56)))


def draw_crystal(d: ImageDraw.ImageDraw, cx: float, cy: float, radius: float, arms: int, branches: int, rot: float, col, alpha: int):
    for a_idx in range(arms):
        ang = rot + a_idx * (2.0 * math.pi / arms)
        ex = cx + math.cos(ang) * radius
        ey = cy + math.sin(ang) * radius
        d.line((cx, cy, ex, ey), fill=(*col, alpha), width=3)
        for b in range(1, branches + 1):
            frac = b / (branches + 0.6)
            bx = lerp(cx, ex, frac)
            by = lerp(cy, ey, frac)
            blen = radius * (0.36 - frac * 0.14)
            for side in (-1, 1):
                bang = ang + side * 0.62
                d.line((bx, by, bx + math.cos(bang) * blen, by + math.sin(bang) * blen), fill=(*col, int(alpha * 0.85)), width=2)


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
        # 0-5.2s UNIQUE OPENING: 3 Floating 3D Translucent Glass/Liquid Teardrops in Dark Studio (Zero Boxes!)
        p = ease_out(clamp(t / 2.2))
        # Subtle glow aura behind the golden 3rd teardrop
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov, "RGBA")
        od.ellipse((810, 215, 1110, 515), fill=(245, 188, 92, int(68 * p)))
        canvas.alpha_composite(ov.filter(ImageFilter.GaussianBlur(radius=28)))

        # 3 true 3D teardrops floating gently
        bob1 = math.sin(t * 2.0) * 6
        bob2 = math.sin(t * 2.0 + 1.8) * 6
        bob3 = math.sin(t * 2.0 + 3.4) * 7
        paste_3d_drop(canvas, 320, 378 + bob1, 56, (120, 152, 195))
        paste_3d_drop(canvas, 640, 378 + bob2, 56, (72, 188, 196))
        paste_3d_drop(canvas, 960, 366 + bob3, 70, (242, 182, 76))
        d = ImageDraw.Draw(canvas, "RGBA")

        # Orbiting golden protein particles around the 3rd emotional tear
        for k in range(12):
            a = k * (2 * math.pi / 12) + t * 0.9
            rx = 104 + math.sin(t * 2.5 + k) * 6
            px = 960 + math.cos(a) * rx
            py = 366 + bob3 + math.sin(a) * rx * 0.78
            d.ellipse((px - 4, py - 4, px + 4, py + 4), fill=(*(GOLD if k % 2 == 0 else WARM_SUB), int(230 * p)))

        # Crisp floating labels below each 3D teardrop (no cards/boxes)
        for cx, title, sub, col in [
            (320, "基础泪", "98% 纯水润眼", SILVER),
            (640, "反射泪", "切洋葱冲异物", TEAL),
            (960, "情绪泪", "蛋白质多出 +24%", GOLD),
        ]:
            d.text((cx - d.textlength(title, font=font("zh", 30)) * 0.5, 498), title, font=font("zh", 30), fill=(*col, 248))
            d.text((cx - d.textlength(sub, font=font("zh", 20)) * 0.5, 542), sub, font=font("zh", 20), fill=(*(WARM_SUB if col == GOLD else SILVER), 225))

        # Coral floating +24% highlight pill above emotional tear
        btxt = "蛋白 +24%"
        d.rounded_rectangle((1032, 232, 1172, 274), radius=21, fill=(*CORAL, int(235 * p)))
        d.text((1102 - d.textlength(btxt, font=font("zh", 21)) * 0.5, 241), btxt, font=font("zh", 21), fill=(*WHITE, int(255 * p)))

    elif t < 14.5:
        cards = [
            ("基础泪", "24 小时润滑角膜", "保护眼球 · 每日约 1–2 ml", (120, 152, 195), SILVER, 240),
            ("反射泪", "遇到风沙洋葱触发", "快速冲刷异物 · 含水量最高", (72, 188, 196), TEAL, 640),
            ("情绪泪", "悲伤感动喜悦触发", "人类情感独有 · 高蛋白荷尔蒙", (242, 182, 76), GOLD, 1040),
        ]
        p = ease_out((t - 5.2) / 3.5)
        for idx, (title, sub1, sub2, dcol, col, cx) in enumerate(cards):
            a = int(245 * clamp(p * 1.4 - idx * 0.25))
            if a <= 10:
                continue
            d.rounded_rectangle((cx - 170, 210, cx + 170, 580), radius=16, fill=(12, 20, 34, int(a * 0.9)), outline=(*col, int(a * 0.85)), width=2)
            paste_3d_drop(canvas, cx, 326, 44, dcol)
            d = ImageDraw.Draw(canvas, "RGBA")
            d.text((cx - d.textlength(title, font=font("zh", 30)) * 0.5, 425), title, font=font("zh", 30), fill=(*col, a))
            d.text((cx - d.textlength(sub1, font=font("zh", 20)) * 0.5, 476), sub1, font=font("zh", 20), fill=(*WHITE, int(a * 0.92)))
            d.text((cx - d.textlength(sub2, font=font("zh", 17)) * 0.5, 518), sub2, font=font("zh", 17), fill=(*SILVER, int(a * 0.82)))

    elif t < 24.0:
        p = ease_out((t - 14.5) / 4.2)
        d.rounded_rectangle((175, 195, W - 175, 575), radius=16, fill=(10, 18, 30, 220), outline=(72, 92, 126, 150), width=2)
        h_ref = max(12, int(210 * p))
        d.rounded_rectangle((330, 490 - h_ref, 490, 490), radius=10, fill=(*SILVER, 205))
        d.text((410 - d.textlength("反射泪（基准）", font=font("zh", 22)) * 0.5, 506), "反射泪（基准）", font=font("zh", 22), fill=(*SILVER, 235))
        d.text((410 - d.textlength("100%", font=font("zh", 28)) * 0.5, 490 - h_ref - 40), "100%", font=font("zh", 28), fill=(*SILVER, 240))

        h_emo = max(12, int(260 * p))
        d.rounded_rectangle((590, 490 - h_emo, 750, 490), radius=10, fill=(*GOLD, 235))
        d.text((670 - d.textlength("情绪泪", font=font("zh", 22)) * 0.5, 506), "情绪泪", font=font("zh", 22), fill=(*GOLD, 250))
        val_txt = f"+{int(24 * p)}%"
        d.text((670 - d.textlength(val_txt, font=font("zh", 32)) * 0.5, 490 - h_emo - 44), val_txt, font=font("zh", 32), fill=(*GOLD, 255))

        notes = [
            ("蛋白浓度高约 24%", GOLD),
            ("携带促肾上腺皮质激素", TEAL),
            ("含天然镇痛亮氨酸脑啡肽", WARM_SUB),
        ]
        for idx, (nt, col) in enumerate(notes):
            ny = 250 + idx * 78
            d.rounded_rectangle((805, ny, 1075, ny + 56), radius=10, fill=(18, 28, 44, 225), outline=(*col, 195), width=2)
            d.text((940 - d.textlength(nt, font=font("zh", 20)) * 0.5, ny + 15), nt, font=font("zh", 20), fill=(*col, 245))

        src = "研究出处：美国生物化学家 William H. Frey II (1981) 情绪眼泪成分实验"
        d.text(((W - d.textlength(src, font=font("zh", 17))) * 0.5, 608), src, font=font("zh", 17), fill=(*SILVER, 210))

    elif t < 32.8:
        p = ease_out((t - 24.0) / 3.8)
        specs = [
            (280, "基础泪结晶", 4, 2, SILVER, 0.25),
            (640, "洋葱反射泪", 6, 2, TEAL, -0.35),
            (1000, "情绪泪结晶", 8, 4, GOLD, 0.45),
        ]
        for cx, lbl, arms, brs, col, spd in specs:
            d.ellipse((cx - 125, 245, cx + 125, 495), fill=(8, 14, 24, 230), outline=(*col, 185), width=2)
            draw_crystal(d, cx, 370, 94 * p, arms, brs, t * spd, col, int(245 * p))
            d.text((cx - d.textlength(lbl, font=font("zh", 24)) * 0.5, 522), lbl, font=font("zh", 24), fill=(*col, 245))
        cap = "偏振光显微镜示意 · 情绪不同，眼泪盐结晶的微观形态各不相同"
        d.text(((W - d.textlength(cap, font=font("zh", 18))) * 0.5, 595), cap, font=font("zh", 18), fill=(*SILVER, 210))

    elif t < 38.8:
        p = clamp((t - 32.8) / 5.5)
        bar_w = 760
        x0 = (W - bar_w) * 0.5
        d.rounded_rectangle((x0, 325, x0 + bar_w, 395), radius=14, fill=(14, 20, 34, 230), outline=(*CORAL, 200), width=2)
        fill_w = int(bar_w * lerp(0.68, 0.96, p))
        d.rounded_rectangle((x0 + 4, 329, x0 + fill_w - 4, 391), radius=10, fill=(*CORAL, 225))
        pct = int(lerp(68, 96, p))
        d.text((W * 0.5 - d.textlength(f"情绪压力值：{pct}%（强忍克制中）", font=font("zh", 28)) * 0.5, 260), f"情绪压力值：{pct}%（强忍克制中）", font=font("zh", 28), fill=(*CORAL, 250))
        sub = "停在楼下多坐的十分钟 · 不敢发出声音的崩溃"
        d.text((W * 0.5 - d.textlength(sub, font=font("zh", 22)) * 0.5, 442), sub, font=font("zh", 22), fill=(*SILVER, 220))

    else:
        # 38.8-54.0s: Golden Dawn — 3D luminous golden droplet falling into calm water with ripples strictly above text
        hor_col = lerp_rgb((56, 82, 118), (242, 188, 114), warm_mix)
        d.line((0, horizon_y, W, horizon_y), fill=(*hor_col, 145), width=2)

        cycle = (t - 38.8) % 3.2
        cx = W * 0.5
        if cycle < 1.1:
            dy = lerp(248, horizon_y + 10, ease_io(cycle / 1.1))
            paste_3d_drop(canvas, cx, dy, 22, (248, 198, 96))
            d = ImageDraw.Draw(canvas, "RGBA")

        # Confined concentric ripples strictly between y=486 and y=552 (never crossing closing text at y=582!)
        for k in range(4):
            rc = ((t - 38.8) + k * 0.8) % 3.2
            rp = rc / 3.2
            rx = lerp(26, 330, ease_out(rp))
            ry = min(32.0, rx * 0.11)
            ra = int(195 * (1.0 - rp) * warm_mix)
            if ra > 8:
                d.ellipse((cx - rx, horizon_y + 26 - ry, cx + rx, horizon_y + 26 + ry), outline=(*GOLD, ra), width=2)

        rel = ease_out((t - 38.8) / 5.0)
        d.text((W * 0.5 - d.textlength("压力释放中 · 副交感神经接管", font=font("zh", 22)) * 0.5, 182), "压力释放中 · 副交感神经接管", font=font("zh", 22), fill=(*WARM_SUB, int(235 * rel)))

        if t >= 46.4:
            a_end = int(245 * ease_out((t - 46.4) / 1.2))
            q = "哭不是软弱，是身体在温柔地保护你"
            d.text(((W - d.textlength(q, font=font("zh", 28))) * 0.5, 582), q, font=font("zh", 28), fill=(*GOLD, a_end))
            src = "科学依据：Frey (1981) 情绪眼泪生物化学研究 · 泪液偏振显微观察"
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
        badge_text="生命科普",
        title_16x9=("情绪眼泪多出 24% 蛋白", "哭不是软弱是自救"),
        title_3x4=("情绪眼泪多24%蛋白", "哭是身体在自救"),
        bottom_pill="科学背书：流泪是卸载超载压力的生理机制",
        short_title="为什么情绪眼泪蛋白质多24%",
        desc_body=(
            "为什么痛快哭一场后，心里真的会轻松很多？\n\n"
            "1981 年生物化学家威廉·弗雷研究发现：人类有基础泪、反射泪和情绪泪三种眼泪。和切洋葱流的反射泪不同，委屈或感动时流下的情绪泪，蛋白质浓度高出约 24%，还携带压力相关荷尔蒙与天然镇痛物质。\n\n"
            "成年人总习惯在深夜的车里多坐十分钟，死死忍住不哭。可流泪从来不是软弱，那是身体在替你卸载超载的压力。\n\n"
            "👍 允许自己偶尔脆弱，点个「推荐」\n"
            "👉 转给那个一直强撑着的朋友\n"
            "💬 你上一次痛痛快快哭一场，是什么时候？"
        ),
        tags=["人体科普", "心理学", "情绪价值", "治愈系", "冷知识"],
        pinned_comment="💬 你上一次忍不住掉眼泪，是因为委屈，还是因为突然被温柔到了？",
        followup_comment="💡 偏振光显微镜下，不同情绪流出的眼泪风干后盐结晶图案也各不相同，每一滴泪都是独一无二的。",
        originality_md=(
            "# 原创性与去同质化说明（tears-three-types-24pct v2）\n\n"
            "- **科学依据**：William H. Frey II (1981) 情绪眼泪生物化学实验（情绪泪蛋白质浓度较反射泪高约 24%，含应激相关蛋白及亮氨酸脑啡肽等成分）。\n"
            "- **原创重构 v2**：\n"
            "  1. 独立设计「三颗真 3D 透明玻璃质感泪滴悬浮特写」差异化开场（法线漫反射 + 菲涅尔边缘光 + 高光折射），零套模板对比框。\n"
            "  2. 片尾水面同心涟漪严格收束在文字安全区上方，零文字遮挡。\n"
            "  3. 本地实时合成独立调性（key_shift=+3, 70 BPM）治愈钢琴原声配乐。\n"
        ),
        bgm_key_shift=3,
        bgm_tempo_bpm=70.0,
    )
    shutil.copy2(OUT_DIR / "cover_16x9.png", OUT_DIR / "cover.png")
    print(f"DONE_V2: {out_mp4}")


if __name__ == "__main__":
    main()
