#!/opt/homebrew/bin/python3.13
"""
100% Original Visual Science Essay (Upgraded v2: 3D Shaded Kintsugi Vessel Opening + Clean Finale)
Slug: wound-healing-cells
Title: 伤口从来不是「时间」治好的，是数亿细胞拼命长好的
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

SLUG = "wound-healing-cells"
EP_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out" / SLUG
DUR = 54.0

CAPTIONS = [
    (0.0, 5.2, "伤口从来不是「时间」治好的，而是数亿细胞拼命长好的", ["不是「时间」", "数亿细胞"], "总听人说时间会治愈一切，可真相里，时间其实什么也没做"),
    (5.2, 13.8, "第一阶段：受伤后几分钟，血小板编织纤维网死死堵住缺口", ["血小板", "纤维网"], "紧接着白细胞赶到战场，昼夜清理细菌和坏死碎片"),
    (13.8, 23.0, "第二阶段：成纤维细胞进场，一寸寸织出崭新的胶原支架", ["成纤维细胞", "胶原支架"], "新的毛细血管悄悄向中心延伸，为伤口重新输送氧气和养分"),
    (23.0, 32.8, "第三阶段：胶原纤维反复重塑，强度一点点恢复到原来的八成", ["恢复到原来的八成"], "那道浅浅的疤痕，不是软弱的烙印，是你把自己修好的勋章"),
    (32.8, 38.8, "可每当我们撑过低谷，大家总轻飘飘地说一句「时间冲淡了」", ["时间冲淡了"], "好像那些失眠的夜、咽下的委屈和咬牙硬撑，都成了钟表的功劳"),
    (38.8, 46.4, "其实，时间只是静静从你身边流过", ["时间只是静静流过"], "真正把你拉出泥潭的，是每一次自我清理、重新长出新肉的你自己"),
    (46.4, 54.0, "疤痕还在，但你已经长好了。谢谢那个没放弃的自己。", ["你已经长好了", "没放弃的自己"], "把功劳还给自己——你比想象中更有修复力"),
]

RNG = np.random.default_rng(2026121202)
STARS = [(int(RNG.integers(30, W - 30)), int(RNG.integers(140, 440)), float(RNG.uniform(0.3, 1.0)), float(RNG.uniform(0, 6.28))) for _ in range(48)]
CELLS = [(float(RNG.uniform(240, 1040)), float(RNG.uniform(200, 500)), float(RNG.uniform(4, 9)), float(RNG.uniform(0, 6.28))) for _ in range(42)]

_SPHERE_CACHE: dict[tuple[int, str], Image.Image] = {}


def make_3d_shaded_sphere(radius: int, theme: str = "obsidian") -> Image.Image:
    """True 3D normal-shaded sphere with PBR matte diffuse, specular sheen & warm-gold Fresnel rim."""
    key = (radius, theme)
    if key in _SPHERE_CACHE:
        return _SPHERE_CACHE[key]
    size = radius * 2 + 8
    c = size * 0.5
    ys, xs = np.mgrid[0:size, 0:size].astype(np.float32)
    nx = (xs - c) / radius
    ny = (ys - c) / radius
    r2 = nx * nx + ny * ny
    inside = r2 <= 1.0
    nz = np.sqrt(np.clip(1.0 - r2, 0.0, 1.0))

    # 3-point studio lighting
    lx, ly, lz = -0.45, -0.52, 0.72
    ndotl = np.clip(nx * lx + ny * ly + nz * lz, 0.0, 1.0)
    fresnel = (1.0 - nz) ** 2.6
    # Half-vector specular
    hx, hy, hz = -0.25, -0.32, 0.91
    spec = np.clip(nx * hx + ny * hy + nz * hz, 0.0, 1.0) ** 28.0

    if theme == "warm_obsidian":
        base = np.array([28.0, 22.0, 22.0], dtype=np.float32)
        rim = np.array([250.0, 198.0, 108.0], dtype=np.float32)
    else:
        base = np.array([20.0, 30.0, 48.0], dtype=np.float32)
        rim = np.array([150.0, 200.0, 240.0], dtype=np.float32)

    rgb = (
        base * (0.45 + 1.15 * ndotl[..., None])
        + rim * (fresnel[..., None] * 0.85)
        + np.array([255.0, 236.0, 200.0], dtype=np.float32) * (spec[..., None] * 0.32)
    )
    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    # Soft antialiased edge
    edge_a = np.clip((1.0 - np.sqrt(np.clip(r2, 0, 4))) * radius * 1.4, 0.0, 1.0)
    rgba[..., 3] = np.where(inside, (edge_a * 255).astype(np.uint8), 0)
    img = Image.fromarray(rgba, mode="RGBA")
    _SPHERE_CACHE[key] = img
    return img


def draw_kintsugi_vessel(canvas: Image.Image, cx: float, cy: float, radius: int, crack_gold: float, theme: str, t: float) -> None:
    sp = make_3d_shaded_sphere(radius, theme=theme)
    sw, sh = sp.size
    canvas.alpha_composite(sp, (int(cx - sw * 0.5), int(cy - sh * 0.5)))

    # Glowing volumetric fracture seam across the 3D sphere
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov, "RGBA")
    s = radius / 118.0
    crack_main = [
        (cx - 56 * s, cy - 88 * s),
        (cx - 18 * s, cy - 28 * s),
        (cx + 14 * s, cy + 8 * s),
        (cx - 22 * s, cy + 56 * s),
        (cx + 38 * s, cy + 92 * s),
    ]
    crack_branch = [(cx - 18 * s, cy - 28 * s), (cx + 76 * s, cy - 42 * s)]
    seam_col = lerp_rgb(CORAL, (255, 224, 132), crack_gold)
    pulse = 0.82 + 0.18 * math.sin(t * 3.8)
    od.line(crack_main, fill=(*seam_col, int(235 * pulse)), width=max(4, int(10 * s)))
    od.line(crack_branch, fill=(*seam_col, int(215 * pulse)), width=max(3, int(7 * s)))
    canvas.alpha_composite(ov.filter(ImageFilter.GaussianBlur(radius=7)))

    d = ImageDraw.Draw(canvas, "RGBA")
    d.line(crack_main, fill=(255, 245, 208, 250), width=max(2, int(4 * s)))
    d.line(crack_branch, fill=(255, 236, 182, 235), width=max(2, int(3 * s)))


def draw_clean_horizon_ripples(d: ImageDraw.ImageDraw, t: float, horizon_y: int, warm_mix: float) -> None:
    hor_col = lerp_rgb((56, 82, 118), (242, 188, 114), warm_mix)
    d.line((0, horizon_y, W, horizon_y), fill=(*hor_col, 145), width=2)
    for k in range(4):
        ry = horizon_y + 16 + k * 14
        rw = 210 + k * 65
        sh = math.sin(t * 1.6 + k * 0.9) * 18
        alpha = int((65 - k * 12) * (0.4 + 0.6 * warm_mix))
        d.line((W * 0.5 - rw * 0.5 + sh, ry, W * 0.5 + rw * 0.5 + sh, ry), fill=(*GOLD, alpha), width=2)


def draw_tissue_cut(d: ImageDraw.ImageDraw, close_ratio: float, stage: str, t: float):
    y_top, y_bot = 290, 520
    gap = lerp(175, 14, close_ratio)
    cx = W * 0.5
    left_pts = [(160, y_top), (cx - gap, y_top), (cx - gap * 0.55, y_bot), (160, y_bot)]
    right_pts = [(cx + gap, y_top), (W - 160, y_top), (W - 160, y_bot), (cx + gap * 0.55, y_bot)]
    d.polygon(left_pts, fill=(28, 44, 68, 225), outline=(88, 122, 162, 190))
    d.polygon(right_pts, fill=(28, 44, 68, 225), outline=(88, 122, 162, 190))
    d.line((160, y_top, cx - gap, y_top), fill=(*SILVER, 220), width=5)
    d.line((cx + gap, y_top, W - 160, y_top), fill=(*SILVER, 220), width=5)

    if stage == "clot":
        for k in range(11):
            y = lerp(y_top + 22, y_bot - 18, k / 10.0)
            lx = lerp(cx - gap, cx - gap * 0.55, k / 10.0)
            rx = lerp(cx + gap, cx + gap * 0.55, k / 10.0)
            d.line((lx, y, rx, y + math.sin(t * 3 + k) * 6), fill=(*CORAL, 175), width=2)
        for k in range(14):
            px = cx + math.sin(t * 1.4 + k * 1.7) * (gap * 0.65)
            py = y_top + 30 + ((k * 37) % 170)
            col = TEAL if k % 3 == 0 else CORAL
            r = 8 if k % 3 == 0 else 5
            d.ellipse((px - r, py - r, px + r, py + r), fill=(*col, 235))
    elif stage == "rebuild":
        for k in range(12):
            u = k / 11.0
            y = lerp(y_top + 18, y_bot - 18, u)
            lx = lerp(cx - gap, cx - gap * 0.55, u)
            rx = lerp(cx + gap, cx + gap * 0.55, u)
            d.line((lx, y, rx, y), fill=(*GOLD, 210), width=3)
            if k < 11:
                ny = lerp(y_top + 18, y_bot - 18, (k + 1) / 11.0)
                d.line((lx, y, rx, ny), fill=(*GOLD, 115), width=2)
        for side in (-1, 1):
            bx = cx + side * (gap + 90)
            tx = cx + side * (gap * 0.35)
            d.line((bx, 465, (bx + tx) * 0.5, 420, tx, 385), fill=(*CORAL, 225), width=4)
    elif stage == "remodel":
        seam_pts = [(cx + math.sin(k * 0.7) * 5, lerp(y_top, y_bot, k / 14.0)) for k in range(15)]
        d.line(seam_pts, fill=(*GOLD, 245), width=6)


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
        # 0-5.2s UNIQUE OPENING: Full-Canvas 3D Fractured Sphere Macro + Swarming Luminous Healing Cells
        p = ease_io(clamp(t / 4.8))
        draw_kintsugi_vessel(canvas, W * 0.5, 388, radius=146, crack_gold=p, theme="obsidian", t=t)
        d = ImageDraw.Draw(canvas, "RGBA")
        # Orbiting microscopic healing cells streaming inward toward the fracture
        for k in range(28):
            ang = k * (2 * math.pi / 28) + t * (0.45 + (k % 3) * 0.18)
            dist = lerp(310, 115, ((t * 0.32 + k * 0.13) % 1.0))
            px = W * 0.5 + math.cos(ang) * dist
            py = 388 + math.sin(ang) * dist * 0.72
            col = GOLD if k % 2 == 0 else TEAL
            r = 5 if k % 3 == 0 else 3
            d.ellipse((px - r, py - r, px + r, py + r), fill=(*col, 220))

        # Minimal floating callout tags (no boxy split cards!)
        lbl_l = "钟表参与度：0%"
        lbl_r = "细胞主动重建：100%"
        d.text((155, 374), lbl_l, font=font("zh", 24), fill=(*SILVER, 210))
        d.line((345, 388, 455, 388), fill=(*SILVER, 115), width=2)
        d.line((825, 388, 925, 388), fill=(*GOLD, 165), width=2)
        d.text((942, 374), lbl_r, font=font("zh", 24), fill=(*GOLD, 250))

        sub_b = "从止血、清理到胶原重塑 · 全是数亿细胞昼夜接力"
        d.text(((W - d.textlength(sub_b, font=font("zh", 22))) * 0.5, 594), sub_b, font=font("zh", 22), fill=(*WARM_SUB, 235))

    elif t < 13.8:
        p = ease_io((t - 5.2) / 7.5)
        draw_tissue_cut(d, lerp(0.0, 0.25, p), "clot", t)
        d.rounded_rectangle((220, 565, W - 220, 642), radius=12, fill=(10, 18, 30, 225), outline=(*CORAL, 180), width=2)
        d.text((255, 590), "阶段 1–2：止血与炎症清理", font=font("zh", 24), fill=(*CORAL, 245))
        lbl_r = "血小板结网止血 · 白细胞清除异物"
        d.text((W - 255 - d.textlength(lbl_r, font=font("zh", 22)), 592), lbl_r, font=font("zh", 22), fill=(*SILVER, 235))

    elif t < 23.0:
        p = ease_io((t - 13.8) / 8.0)
        draw_tissue_cut(d, lerp(0.25, 0.78, p), "rebuild", t)
        d.rounded_rectangle((220, 565, W - 220, 642), radius=12, fill=(10, 18, 30, 225), outline=(*GOLD, 195), width=2)
        d.text((255, 590), "阶段 3：增生与胶原重建", font=font("zh", 24), fill=(*GOLD, 250))
        lbl_r = f"新生胶原支架进度：{int(lerp(18, 92, p))}%"
        d.text((W - 255 - d.textlength(lbl_r, font=font("zh", 22)), 592), lbl_r, font=font("zh", 22), fill=(*WARM_SUB, 240))

    elif t < 32.8:
        p = ease_io((t - 23.0) / 7.5)
        draw_tissue_cut(d, lerp(0.78, 0.98, p), "remodel", t)
        strength = lerp(35.0, 80.0, p)
        d.rounded_rectangle((220, 565, W - 220, 642), radius=12, fill=(10, 18, 30, 225), outline=(*TEAL, 195), width=2)
        d.text((255, 590), "阶段 4：长期重塑与强化", font=font("zh", 24), fill=(*TEAL, 245))
        lbl_r = f"组织抗张强度回升至约 {strength:.0f}%"
        d.text((W - 255 - d.textlength(lbl_r, font=font("zh", 22)), 592), lbl_r, font=font("zh", 22), fill=(*GOLD, 250))

    elif t < 38.8:
        x0, y0, x1, y1 = 190, 250, W - 190, 515
        d.rounded_rectangle((x0, y0, x1, y1), radius=16, fill=(10, 16, 28, 220), outline=(*CORAL, 185), width=2)
        pts = []
        for i in range(180):
            u = i / 179.0
            px = x0 + 28 + u * (x1 - x0 - 56)
            wave_v = math.sin(u * 26.0 - t * 6.0) * (18 + 26 * math.sin(u * math.pi))
            py = (y0 + y1) * 0.5 + wave_v
            pts.append((px, py))
        d.line(pts, fill=(*CORAL, 235), width=3)
        msg = "那些彻夜未眠与咬牙硬撑，不该只归功于「时间」"
        d.text(((W - d.textlength(msg, font=font("zh", 26))) * 0.5, 558), msg, font=font("zh", 26), fill=(*CORAL, 245))

    else:
        # 38.8-54.0s: Golden Kintsugi Dawn — 3D Shaded Warm Obsidian Vessel + Clean Ripples Above Text
        draw_clean_horizon_ripples(d, t, horizon_y, warm_mix)
        draw_kintsugi_vessel(canvas, W * 0.5, 362, radius=118, crack_gold=1.0, theme="warm_obsidian", t=t)
        d = ImageDraw.Draw(canvas, "RGBA")

        for idx, (px, py, rad, ph) in enumerate(CELLS[:24]):
            ny = py - ((t - 38.8) * (18 + (idx % 5) * 6)) % 280
            if 150 < ny < horizon_y - 12:
                d.ellipse((px - 3, ny - 3, px + 3, ny + 3), fill=(*GOLD, int(195 * warm_mix)))

        if t >= 46.4:
            a_end = int(245 * ease_out((t - 46.4) / 1.2))
            q = "不是时间治好了你，是你自己一点点长好了"
            d.text(((W - d.textlength(q, font=font("zh", 28))) * 0.5, 582), q, font=font("zh", 28), fill=(*GOLD, a_end))
            src = "生理学依据：人类皮肤创伤愈合四阶段（止血 · 炎症 · 增生 · 重塑）"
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
        title_16x9=("伤口不是时间治好的", "是你自己长好的"),
        title_3x4=("伤口不是时间治好", "是你自己长好的"),
        bottom_pill="数亿细胞昼夜重建 · 疤痕是修好自己的勋章",
        short_title="伤口不是时间治好的是自己长好",
        desc_body=(
            "总听人说「时间会治愈一切」，可在生理学里，时间其实什么也没做。\n\n"
            "从皮肤裂开的那一刻起，是你的血小板几分钟内结网止血、白细胞昼夜清理坏死碎片、成纤维细胞一寸寸织出新的胶原支架，最后花上数月把抗张强度重塑回原来的八成。\n\n"
            "心里的低谷也一样——不是时间冲淡了什么，是每一个失眠夜里咬牙硬撑、默默修补自己的你。\n\n"
            "👍 谢谢那个没放弃的自己，点个「推荐」\n"
            "👉 转给那个刚刚扛过一段艰难日子的朋友\n"
            "💬 回头看，哪一段最难熬的日子是你自己硬扛过来的？"
        ),
        tags=["人体奥秘", "科普治愈", "自我肯定", "心理学", "人生感悟"],
        pinned_comment="💬 给自己说一句迟到的辛苦了：哪一段低谷，是你靠自己硬撑过来的？",
        followup_comment="💡 金缮工艺用金粉修补裂痕，你的身体用胶原蛋白重塑伤疤——裂痕从来不是瑕疵。",
        originality_md=(
            "# 原创性与去同质化说明（wound-healing-cells v2）\n\n"
            "- **科学依据**：经典皮肤创伤愈合四阶段生理机制（止血、炎症、增生、重塑，成熟瘢痕抗张强度约恢复至原皮肤 80%）。\n"
            "- **原创重构 v2**：\n"
            "  1. 独立设计「3D 法线光照黑曜石球体裂痕 + 发光微距细胞汇聚修补」差异化开场，彻底告别套模板卡片。\n"
            "  2. 片尾升级真 3D 光照金缮球体与体积光晕，水面波纹严格收束在安全区上方，零文字遮挡。\n"
            "  3. 本地实时合成独立调性（key_shift=-2, 72 BPM）治愈钢琴配乐。\n"
        ),
        bgm_key_shift=-2,
        bgm_tempo_bpm=72.0,
    )
    shutil.copy2(OUT_DIR / "cover_16x9.png", OUT_DIR / "cover.png")
    print(f"DONE_V2: {out_mp4}")


if __name__ == "__main__":
    main()
