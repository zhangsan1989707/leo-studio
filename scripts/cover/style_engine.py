#!/opt/homebrew/bin/python3.13
"""leo-studio 20-Style Viral Cover Engine (S01-S20) with Topic-Aware Anti-Repeat Randomizer.

All 20 styles use 100% free commercial fonts bundled in scripts/cover/fonts/:
  - YouSheBiaoTiHei.ttf (优设标题黑)
  - AlibabaPuHuiTi-Heavy.ttf (阿里巴巴普惠体 3.0 Heavy)
  - SmileySans.ttf (得意黑)

Supports native 3:4 (1080x1440), 6:7 (1080x1260), and seamless 4:3 (1440x1080) export.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any, Callable

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

COVER_DIR = Path(__file__).resolve().parent
ROOT_DIR = COVER_DIR.parent.parent
FONTS_DIR = COVER_DIR / "fonts"
HISTORY_FILE = COVER_DIR / ".recent_styles.json"

FONT_HEAD = str(FONTS_DIR / "YouSheBiaoTiHei.ttf")
FONT_BODY = str(FONTS_DIR / "AlibabaPuHuiTi-Heavy.ttf")
FONT_SMILEY = str(FONTS_DIR / "SmileySans.ttf")

W, H = 1080, 1440


def F(size: int, kind: str = "head") -> ImageFont.FreeTypeFont:
    path = {"head": FONT_HEAD, "body": FONT_BODY, "smiley": FONT_SMILEY}[kind]
    return ImageFont.truetype(path, max(12, int(size)))


def fit_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    start_sz: int,
    kind: str,
    max_w: int,
    min_sz: int = 24,
    stroke: int = 0,
) -> ImageFont.FreeTypeFont:
    if not text:
        return F(start_sz, kind)
    sz = start_sz
    while sz > min_sz:
        fn = F(sz, kind)
        bb = draw.textbbox((0, 0), text, font=fn, stroke_width=stroke)
        if (bb[2] - bb[0]) <= max_w:
            return fn
        sz -= 4
    return F(min_sz, kind)


def _resolve_img_path(path_str: str | None) -> Path | None:
    if not path_str:
        return None
    p = Path(path_str)
    if p.is_file():
        return p
    rp = ROOT_DIR / path_str
    if rp.is_file():
        return rp
    return None


def load_cover_crop(
    path_str: str | None,
    tw: int,
    th: int,
    fx: float = 0.5,
    fy: float = 0.4,
    fallback_rgb: tuple[int, int, int] = (24, 30, 44),
) -> Image.Image:
    p = _resolve_img_path(path_str)
    if not p:
        # Procedural dark studio gradient fallback so missing images never crash
        im = Image.new("RGB", (tw, th), fallback_rgb)
        rgba = im.convert("RGBA")
        rgba.alpha_composite(radial_glow((tw, th), (tw // 2, th // 2), max(tw, th) // 2, (96, 130, 190), 85))
        return rgba.convert("RGB")
    im = Image.open(p).convert("RGB")
    iw, ih = im.size
    sc = max(tw / iw, th / ih)
    nw, nh = max(1, int(iw * sc)), max(1, int(ih * sc))
    im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    x0 = max(0, min(nw - tw, int((nw - tw) * fx)))
    y0 = max(0, min(nh - th, int((nh - th) * fy)))
    return im.crop((x0, y0, x0 + tw, y0 + th))


def v_grad_rgba(size, y0: int, y1: int, rgb, a0: int, a1: int) -> Image.Image:
    w, h = size
    arr = np.zeros((h, 1), dtype=np.uint8)
    span = max(1, y1 - y0)
    for y in range(h):
        if y <= y0:
            a = a0
        elif y >= y1:
            a = a1
        else:
            t = (y - y0) / span
            a = int(a0 + (a1 - a0) * t)
        arr[y, 0] = max(0, min(255, a))
    mask = Image.fromarray(arr, "L").resize((w, h), Image.Resampling.BILINEAR)
    ov = Image.new("RGBA", (w, h), (*rgb, 0))
    ov.putalpha(mask)
    return ov


def radial_glow(size, center, radius: int, rgb, peak_alpha: int) -> Image.Image:
    w, h = size
    g = ImageChops.invert(Image.radial_gradient("L"))
    g = g.point(lambda v: int(((v / 255.0) ** 1.7) * peak_alpha))
    d = max(2, radius * 2)
    patch = Image.new("RGBA", (d, d), (*rgb, 255))
    patch.putalpha(g.resize((d, d), Image.Resampling.BILINEAR))
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    layer.paste(patch, (center[0] - radius, center[1] - radius))
    return layer


def rounded_image(im: Image.Image, radius: int) -> Image.Image:
    im = im.convert("RGBA")
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.width, im.height], radius=radius, fill=255)
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


def paste_with_shadow(
    canvas: Image.Image,
    fg_rgba: Image.Image,
    pos: tuple[int, int],
    blur: int = 24,
    offset=(0, 16),
    alpha: int = 90,
):
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sh_alpha = fg_rgba.split()[3].point(lambda v: int(v * (alpha / 255.0)))
    sh_fill = Image.new("RGBA", fg_rgba.size, (10, 14, 24, 255))
    sh_fill.putalpha(sh_alpha)
    sh.paste(sh_fill, (pos[0] + offset[0], pos[1] + offset[1]))
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    canvas.alpha_composite(sh)
    canvas.alpha_composite(fg_rgba, pos)


def draw_shadow_text(
    canvas: Image.Image,
    pos,
    text: str,
    font,
    fill,
    anchor="la",
    stroke_w=0,
    stroke_fill=(0, 0, 0, 255),
    blur=12,
    offset=(0, 6),
    sh_alpha=170,
):
    if not text:
        return
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.text(
        (pos[0] + offset[0], pos[1] + offset[1]),
        text,
        font=font,
        fill=(0, 0, 0, sh_alpha),
        anchor=anchor,
        stroke_width=stroke_w,
        stroke_fill=(0, 0, 0, sh_alpha),
    )
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    canvas.alpha_composite(sh)
    d = ImageDraw.Draw(canvas)
    d.text(pos, text, font=font, fill=fill, anchor=anchor, stroke_width=stroke_w, stroke_fill=stroke_fill)


def _split_two_lines(cfg: dict[str, Any]) -> tuple[str, str]:
    m1 = str(cfg.get("main") or "").strip()
    m2 = str(cfg.get("main2") or "").strip()
    if m2:
        return m1, m2
    if "\n" in m1:
        parts = [x.strip() for x in m1.split("\n") if x.strip()]
        return parts[0], (parts[1] if len(parts) > 1 else "")
    if len(m1) >= 8:
        mid = len(m1) // 2
        return m1[:mid], m1[mid:]
    return m1, str(cfg.get("sub") or "").strip()


# ---------------------------------------------------------------------------
# 20 Parameterized Style Renderers (all output 1080x1440 RGB)
# ---------------------------------------------------------------------------

def render_s01_editorial(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    badge = str(cfg.get("badge") or "深度人物 · 经典观察").strip()
    issue = str(cfg.get("issue") or "NO. 01").strip()
    kicker = str(cfg.get("kicker") or cfg.get("highlight") or "值得反复回看的一期").strip()
    sub = str(cfg.get("sub") or cfg.get("summary") or "建议收藏慢慢看").strip()

    photo = load_cover_crop(cfg.get("screenshot"), W, H, float(cfg.get("focus_x", 0.5)), float(cfg.get("focus_y", 0.28)), (26, 22, 18))
    photo = ImageEnhance.Contrast(photo).enhance(1.12)
    photo = ImageEnhance.Color(photo).enhance(0.84)
    base = photo.convert("RGBA")
    base.alpha_composite(v_grad_rgba((W, H), 0, 260, (8, 8, 12), 175, 0))
    base.alpha_composite(v_grad_rgba((W, H), 640, 1220, (8, 8, 12), 0, 248))

    d = ImageDraw.Draw(base)
    gold = (229, 193, 120, 255)
    ivory = (248, 246, 240, 255)
    d.line([(68, 122), (W - 68, 122)], fill=(229, 193, 120, 160), width=2)
    d.text((68, 72), badge, font=fit_font(d, badge, 34, "body", 680, 24), fill=gold)
    d.text((W - 68, 72), issue, font=F(34, "body"), fill=(255, 255, 255, 200), anchor="ra")

    d.rectangle([68, 825, 190, 833], fill=gold)
    d.text((68, 855), kicker, font=fit_font(d, kicker, 42, "body", W - 136, 26), fill=gold)
    f1 = fit_font(d, l1, 148, "head", W - 136, 72)
    f2 = fit_font(d, l2, 148, "head", W - 136, 72)
    draw_shadow_text(base, (68, 922), l1, f1, ivory, anchor="la", blur=16, sh_alpha=190)
    draw_shadow_text(base, (68, 1086), l2, f2, gold, anchor="la", blur=16, sh_alpha=190)

    d = ImageDraw.Draw(base)
    d.line([(68, 1278), (W - 68, 1278)], fill=(255, 255, 255, 70), width=2)
    d.text((68, 1304), sub, font=fit_font(d, sub, 34, "body", W - 136, 24), fill=(215, 215, 222, 235))
    return base.convert("RGB")


def render_s02_cream_note(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    badge = str(cfg.get("badge") or "干货笔记 · 亲测好用").strip()
    tags = cfg.get("tags") or ["核心真相", "通俗易懂", "建议收藏"]

    base = Image.new("RGBA", (W, H), (250, 246, 238, 255))
    d = ImageDraw.Draw(base)
    for x in range(48, W, 48):
        d.line([(x, 0), (x, H)], fill=(235, 229, 216, 150), width=1)
    for y in range(48, H, 48):
        d.line([(0, y), (W, y)], fill=(235, 229, 216, 150), width=1)

    bf = fit_font(d, badge, 30, "body", 440, 22)
    bw = d.textbbox((0, 0), badge, font=bf)[2] + 64
    d.rounded_rectangle([72, 108, 72 + bw, 172], radius=32, fill=(26, 28, 34, 255))
    d.text((72 + bw // 2, 140), badge, font=bf, fill=(255, 230, 80, 255), anchor="mm")

    f1 = fit_font(d, l1, 124, "head", W - 152, 64)
    f2 = fit_font(d, l2, 112, "head", W - 152, 60)
    w1 = d.textbbox((0, 0), l1, font=f1)[2]
    w2 = d.textbbox((0, 0), l2, font=f2)[2]
    if l1:
        d.rounded_rectangle([68, 290, min(W - 68, 84 + w1), 374], radius=14, fill=(255, 232, 82, 235))
    if l2:
        d.rounded_rectangle([68, 454, min(W - 68, 84 + w2), 532], radius=14, fill=(167, 243, 208, 235))

    d.text((76, 214), l1, font=f1, fill=(22, 24, 30, 255))
    if l2:
        d.text((76, 380), l2, font=f2, fill=(22, 24, 30, 255))

    card = Image.new("RGBA", (936, 560), (255, 255, 255, 255))
    shot = load_cover_crop(cfg.get("screenshot"), 900, 524, float(cfg.get("focus_x", 0.5)), float(cfg.get("focus_y", 0.45)), (40, 52, 74))
    card.paste(rounded_image(shot, 22), (18, 18))
    paste_with_shadow(base, rounded_image(card, 32), (72, 596), blur=28, offset=(0, 18), alpha=55)

    d = ImageDraw.Draw(base)
    pal = [
        ((254, 243, 199, 255), (180, 83, 9, 255)),
        ((209, 250, 229, 255), (6, 95, 70, 255)),
        ((224, 231, 255, 255), (55, 48, 163, 255)),
    ]
    px = 72
    for idx, label in enumerate(tags[:3]):
        bg, fg = pal[idx % 3]
        pw = 290
        d.rounded_rectangle([px, 1218, px + pw, 1300], radius=41, fill=bg, outline=(22, 24, 30, 40), width=2)
        d.text((px + pw // 2, 1259), str(label), font=fit_font(d, str(label), 38, "body", pw - 32, 24), fill=fg, anchor="mm")
        px += pw + 33
    return base.convert("RGB")


def render_s03_breaking(cfg: dict[str, Any]) -> Image.Image:
    if cfg.get("highlight") and not cfg.get("main2") and "\n" not in str(cfg.get("main") or ""):
        l1 = str(cfg.get("main") or "").strip()
        l2 = str(cfg.get("highlight") or "").strip()
    else:
        l1, l2 = _split_two_lines(cfg)
    top_bar = str(cfg.get("top_bar") or cfg.get("badge") or "突发快讯  |  最新进展深度追踪").strip()
    highlight = str(cfg.get("highlight") or l2 or "核心规则彻底改写").strip()
    summary = str(cfg.get("summary") or cfg.get("sub") or "60 秒看懂来龙去脉 · 核心数据全梳理").strip()

    base = Image.new("RGBA", (W, H), (10, 10, 14, 255))
    photo = load_cover_crop(cfg.get("screenshot"), W, 820, float(cfg.get("focus_x", 0.5)), float(cfg.get("focus_y", 0.35)), (30, 18, 22))
    photo = ImageEnhance.Contrast(photo).enhance(1.15).convert("RGBA")
    photo.alpha_composite(v_grad_rgba((W, 820), 560, 820, (10, 10, 14), 0, 255))
    base.paste(photo, (0, 112))

    d = ImageDraw.Draw(base)
    d.rectangle([0, 0, W, 102], fill=(205, 18, 46, 255))
    d.rectangle([0, 102, W, 112], fill=(250, 204, 21, 255))
    d.text((W // 2, 51), top_bar, font=fit_font(d, top_bar, 36, "body", W - 80, 24), fill=(255, 255, 255, 255), anchor="mm")

    f1 = fit_font(d, l1, 144, "head", W - 96, 68, stroke=8)
    draw_shadow_text(base, (W // 2, 835), l1, f1, (255, 255, 255, 255), anchor="ma", stroke_w=8)

    d = ImageDraw.Draw(base)
    f2 = fit_font(d, highlight, 90, "body", W - 160, 44)
    tw = d.textbbox((0, 0), highlight, font=f2)[2]
    bx0 = (W - (tw + 84)) // 2
    d.rounded_rectangle([bx0, 1030, bx0 + tw + 84, 1176], radius=20, fill=(215, 22, 52, 255))
    draw_shadow_text(base, (W // 2, 1103), highlight, f2, (254, 240, 138, 255), anchor="mm", stroke_w=4, blur=6, offset=(0, 3))

    d = ImageDraw.Draw(base)
    d.text((W // 2, 1265), summary, font=fit_font(d, summary, 35, "body", W - 88, 22), fill=(226, 232, 240, 255), anchor="mm")
    return base.convert("RGB")


def render_s04_diagonal_vs(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    ll = str(cfg.get("left_label") or "直觉以为").strip()
    lt = str(cfg.get("left_tag") or "看起来更快").strip()
    rl = str(cfg.get("right_label") or "真实结果").strip()
    rt = str(cfg.get("right_tag") or "弯道反而先到").strip()
    cta = str(cfg.get("cta") or cfg.get("badge") or "硬核实测 · 建议先收藏").strip()

    base = Image.new("RGBA", (W, H), (10, 12, 18, 255))
    d = ImageDraw.Draw(base)
    d.polygon([(0, 0), (650, 0), (430, H), (0, H)], fill=(8, 48, 62, 255))
    d.polygon([(650, 0), (W, 0), (W, H), (430, H)], fill=(82, 20, 22, 255))
    base.alpha_composite(radial_glow((W, H), (220, 420), 420, (0, 229, 212), 80))
    base.alpha_composite(radial_glow((W, H), (860, 420), 420, (255, 92, 48), 85))

    l_img = load_cover_crop(cfg.get("left_screenshot") or cfg.get("screenshot"), 430, 420, 0.35, 0.5, (14, 62, 74))
    r_img = load_cover_crop(cfg.get("right_screenshot") or cfg.get("screenshot"), 430, 420, 0.65, 0.5, (92, 28, 26))
    paste_with_shadow(base, rounded_image(l_img, 24), (56, 330), blur=22, alpha=130)
    paste_with_shadow(base, rounded_image(r_img, 24), (594, 330), blur=22, alpha=130)

    d = ImageDraw.Draw(base)
    d.line([(650, 0), (430, H)], fill=(255, 255, 255, 240), width=10)
    cx, cy = 540, 540
    d.ellipse([cx - 92, cy - 92, cx + 92, cy + 92], fill=(235, 38, 48, 255), outline=(255, 255, 255, 255), width=10)
    d.text((cx, cy - 4), "VS", font=F(96, "head"), fill=(255, 255, 255, 255), anchor="mm")

    draw_shadow_text(base, (270, 120), ll, fit_font(d, ll, 90, "head", 420, 48, 6), (0, 245, 220, 255), anchor="ma", stroke_w=6)
    draw_shadow_text(base, (270, 228), lt, fit_font(d, lt, 40, "body", 420, 24), (255, 255, 255, 255), anchor="ma")
    draw_shadow_text(base, (810, 120), rl, fit_font(d, rl, 90, "head", 420, 48, 6), (255, 200, 90, 255), anchor="ma", stroke_w=6)
    draw_shadow_text(base, (810, 228), rt, fit_font(d, rt, 40, "body", 420, 24), (255, 220, 210, 255), anchor="ma")

    base.alpha_composite(v_grad_rgba((W, H), 760, 1040, (8, 10, 16), 0, 242))
    d = ImageDraw.Draw(base)
    draw_shadow_text(base, (W // 2, 920), l1, fit_font(d, l1, 124, "head", W - 110, 62, 8), (255, 220, 40, 255), anchor="ma", stroke_w=8)
    draw_shadow_text(base, (W // 2, 1085), l2 or str(cfg.get("sub") or ""), fit_font(d, l2 or str(cfg.get("sub") or ""), 54, "body", W - 120, 28, 4), (255, 255, 255, 255), anchor="ma", stroke_w=4)

    d = ImageDraw.Draw(base)
    d.rounded_rectangle([240, 1215, 840, 1308], radius=46, fill=(255, 220, 40, 255))
    d.text((W // 2, 1261), cta, font=fit_font(d, cta, 42, "body", 540, 26), fill=(14, 14, 18, 255), anchor="mm")
    return base.convert("RGB")


def _extract_s05_hero_number(cfg: dict[str, Any], l1: str, l2: str, sub: str) -> str:
    """Resolve explicit hero number or extract a real figure from copy; never fabricate a placeholder."""
    for key in ("hero_number", "star", "metric1_value"):
        val = str(cfg.get(key) or "").strip()
        if val:
            return val
    import re
    for txt in (l1, l2, sub):
        m = re.search(r"\d+(?:\.\d+)?\s*(?:%|×|倍|万星|万|亿|元|秒|天|年|小时|GB|TB|k|K|M|\+)", txt or "")
        if m:
            return m.group(0).replace(" ", "")
    return ""


def render_s05_big_number(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    badge = str(cfg.get("badge") or "好奇科普 · 数据").strip()
    sub = str(cfg.get("sub") or cfg.get("summary") or "60 秒看懂反常识底层机制").strip()
    hero_num = _extract_s05_hero_number(cfg, l1, l2, sub)

    base = Image.new("RGBA", (W, H), (8, 14, 28, 255))
    d = ImageDraw.Draw(base)
    for x in range(0, W, 60):
        d.line([(x, 0), (x, H)], fill=(38, 65, 110, 55), width=1)
    for y in range(0, H, 60):
        d.line([(0, y), (W, y)], fill=(38, 65, 110, 55), width=1)

    base.alpha_composite(radial_glow((W, H), (540, 480), 520, (14, 165, 233), 120))
    base.alpha_composite(radial_glow((W, H), (820, 260), 320, (99, 102, 241), 85))

    pill_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pill_ov)
    bf = fit_font(pd, badge, 32, "body", 440, 22)
    bw = pd.textbbox((0, 0), badge, font=bf)[2] + 64
    pd.rounded_rectangle([68, 104, 68 + bw, 168], radius=32, fill=(14, 165, 233, 55), outline=(56, 189, 248, 220), width=3)
    pd.text((68 + bw // 2, 136), badge, font=bf, fill=(125, 211, 252, 255), anchor="mm")
    base.alpha_composite(pill_ov)

    d = ImageDraw.Draw(base)
    if hero_num:
        fn_num = fit_font(d, hero_num, 310, "head", W - 120, 120)
        draw_shadow_text(base, (W // 2, 198), hero_num, fn_num, (56, 189, 248, 255), anchor="ma", blur=30, offset=(0, 12), sh_alpha=150)
        shot_y, shot_h = 565, 390
        l1_y, l2_y = 1005, 1148
    else:
        shot_y, shot_h = 240, 620
        l1_y, l2_y = 930, 1086

    shot = load_cover_crop(cfg.get("screenshot"), 944, shot_h, float(cfg.get("focus_x", 0.5)), float(cfg.get("focus_y", 0.5)), (16, 36, 62))
    shot = ImageEnhance.Contrast(shot).enhance(1.14)
    paste_with_shadow(base, rounded_image(shot, 28), (68, shot_y), blur=26, alpha=150)

    d = ImageDraw.Draw(base)
    draw_shadow_text(base, (W // 2, l1_y), l1, fit_font(d, l1, 118, "head", W - 110, 56, 6), (255, 255, 255, 255), anchor="ma", stroke_w=6)
    draw_shadow_text(base, (W // 2, l2_y), l2, fit_font(d, l2, 98, "head", W - 110, 52, 6), (255, 216, 48, 255), anchor="ma", stroke_w=6)
    d = ImageDraw.Draw(base)
    d.text((W // 2, 1300), sub, font=fit_font(d, sub, 36, "body", W - 100, 22), fill=(186, 210, 236, 240), anchor="mm")
    return base.convert("RGB")


def render_s06_apple_bento(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    badge = str(cfg.get("badge") or "GITHUB TRENDING · 今日必看").strip()
    m1_k = str(cfg.get("metric1_label") or "核心亮点").strip()
    m1_v = str(cfg.get("metric1_value") or cfg.get("hero_number") or "0 元免费").strip()
    m1_s = str(cfg.get("metric1_sub") or "永久开源无广告").strip()
    m2_k = str(cfg.get("metric2_label") or "适用场景").strip()
    m2_v = str(cfg.get("metric2_value") or "全端可用").strip()
    m2_s = str(cfg.get("metric2_sub") or "Mac / Win / 手机").strip()

    base = Image.new("RGBA", (W, H), (242, 244, 248, 255))
    d = ImageDraw.Draw(base)
    d.text((72, 112), badge, font=fit_font(d, badge, 30, "body", W - 144, 20), fill=(99, 110, 128, 255))
    d.text((72, 174), l1, font=fit_font(d, l1, 130, "head", W - 144, 62), fill=(18, 22, 30, 255))
    d.text((72, 326), l2, font=fit_font(d, l2, 130, "head", W - 144, 62), fill=(0, 113, 227, 255))

    hero_card = Image.new("RGBA", (936, 510), (255, 255, 255, 255))
    shot = load_cover_crop(cfg.get("screenshot"), 904, 478, float(cfg.get("focus_x", 0.5)), float(cfg.get("focus_y", 0.5)), (32, 40, 56))
    hero_card.paste(rounded_image(shot, 24), (16, 16))
    paste_with_shadow(base, rounded_image(hero_card, 34), (72, 504), blur=26, offset=(0, 14), alpha=42)

    tile_l = Image.new("RGBA", (452, 260), (255, 255, 255, 255))
    dl = ImageDraw.Draw(tile_l)
    dl.text((38, 36), m1_k, font=F(32, "body"), fill=(110, 118, 134, 255))
    dl.text((38, 92), m1_v, font=fit_font(dl, m1_v, 82, "head", 380, 44), fill=(18, 22, 30, 255))
    dl.text((38, 198), m1_s, font=fit_font(dl, m1_s, 30, "body", 380, 22), fill=(0, 113, 227, 255))
    paste_with_shadow(base, rounded_image(tile_l, 32), (72, 1048), blur=22, offset=(0, 12), alpha=36)

    tile_r = Image.new("RGBA", (452, 260), (18, 22, 32, 255))
    dr = ImageDraw.Draw(tile_r)
    dr.text((38, 36), m2_k, font=F(32, "body"), fill=(148, 163, 184, 255))
    dr.text((38, 92), m2_v, font=fit_font(dr, m2_v, 76, "head", 380, 42), fill=(255, 255, 255, 255))
    dr.text((38, 198), m2_s, font=fit_font(dr, m2_s, 30, "body", 380, 22), fill=(56, 189, 248, 255))
    paste_with_shadow(base, rounded_image(tile_r, 32), (556, 1048), blur=22, offset=(0, 12), alpha=50)
    return base.convert("RGB")


def render_s07_cinematic(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    badge = str(cfg.get("badge") or "·  深 夜 情 绪 观 察  ·").strip()
    sub = str(cfg.get("sub") or cfg.get("summary") or "安静看完这 50 秒").strip()

    base = Image.new("RGBA", (W, H), (6, 7, 10, 255))
    photo = load_cover_crop(cfg.get("screenshot"), W, 680, float(cfg.get("focus_x", 0.5)), float(cfg.get("focus_y", 0.45)), (22, 18, 14))
    photo = ImageEnhance.Contrast(photo).enhance(1.12).convert("RGBA")
    photo.alpha_composite(v_grad_rgba((W, 680), 0, 120, (6, 7, 10), 235, 0))
    photo.alpha_composite(v_grad_rgba((W, 680), 520, 680, (6, 7, 10), 0, 245))
    base.paste(photo, (0, 270))
    base.alpha_composite(radial_glow((W, H), (540, 1060), 420, (217, 165, 76), 46))

    d = ImageDraw.Draw(base)
    warm_gold = (240, 206, 138, 255)
    soft_white = (242, 240, 236, 255)
    d.text((W // 2, 145), badge, font=fit_font(d, badge, 34, "body", W - 120, 24), fill=(180, 166, 140, 220), anchor="mm")
    d.line([(360, 198), (720, 198)], fill=(217, 165, 76, 110), width=2)

    draw_shadow_text(base, (W // 2, 955), l1, fit_font(d, l1, 114, "head", W - 110, 56), soft_white, anchor="ma", blur=14)
    draw_shadow_text(base, (W // 2, 1098), l2, fit_font(d, l2, 114, "head", W - 110, 56), warm_gold, anchor="ma", blur=14)
    d = ImageDraw.Draw(base)
    d.text((W // 2, 1272), sub, font=fit_font(d, sub, 38, "body", W - 110, 24), fill=(195, 192, 188, 230), anchor="mm")
    return base.convert("RGB")


def render_s08_acid_cyber(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    badge = str(cfg.get("badge") or "AI 黑科技 · 亲测封神").strip()
    sub = str(cfg.get("sub") or cfg.get("summary") or "开源免费 · 看完直接上手").strip()

    base = Image.new("RGBA", (W, H), (14, 15, 18, 255))
    acid = (204, 255, 0, 255)
    hot_pink = (255, 45, 120, 255)
    d = ImageDraw.Draw(base)
    for i in range(-200, 1400, 44):
        d.line([(i, 0), (i + 120, 120)], fill=(204, 255, 0, 28), width=14)

    sticker = Image.new("RGBA", (440, 110), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sticker)
    sd.rounded_rectangle([10, 10, 430, 100], radius=16, fill=acid, outline=(0, 0, 0, 255), width=5)
    sd.text((220, 55), badge, font=fit_font(sd, badge, 36, "body", 380, 22), fill=(12, 12, 14, 255), anchor="mm")
    base.alpha_composite(sticker.rotate(3.5, resample=Image.Resampling.BICUBIC, expand=True), (62, 104))

    draw_shadow_text(base, (72, 244), l1, fit_font(d, l1, 160, "smiley", W - 144, 72, 6), (255, 255, 255, 255), anchor="la", stroke_w=6)
    draw_shadow_text(base, (72, 418), l2, fit_font(d, l2, 152, "smiley", W - 144, 68, 6), acid, anchor="la", stroke_w=6)

    win_box = [72, 610, 1008, 1170]
    d = ImageDraw.Draw(base)
    d.rounded_rectangle([win_box[0] + 16, win_box[1] + 16, win_box[2] + 16, win_box[3] + 16], radius=24, fill=acid)
    d.rounded_rectangle(win_box, radius=24, fill=(24, 26, 32, 255), outline=(255, 255, 255, 255), width=5)
    for idx, col in enumerate([(255, 95, 86, 255), (255, 189, 46, 255), (39, 201, 63, 255)]):
        d.ellipse([104 + idx * 38, 636, 126 + idx * 38, 658], fill=col)
    d.line([(72, 682), (1008, 682)], fill=(255, 255, 255, 80), width=2)

    shot = load_cover_crop(cfg.get("screenshot"), 904, 456, float(cfg.get("focus_x", 0.5)), float(cfg.get("focus_y", 0.45)), (28, 34, 46))
    card = rounded_image(shot, 14)
    base.paste(card, (88, 698), card)

    d = ImageDraw.Draw(base)
    d.rounded_rectangle([72, 1234, 1008, 1326], radius=18, fill=hot_pink)
    d.text((W // 2, 1280), sub, font=fit_font(d, sub, 40, "body", 880, 24), fill=(255, 255, 255, 255), anchor="mm")
    return base.convert("RGB")


def render_s09_newspaper(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    badge = str(cfg.get("badge") or "深 度 档 案  ·  反 常 识 真 相").strip()
    stamp_txt = str(cfg.get("stamp") or "真相揭秘").strip()
    lead = str(cfg.get("highlight") or cfg.get("sub") or "你以为的直觉，其实正在骗你").strip()
    summary = str(cfg.get("summary") or "60 秒讲透底层逻辑 · 看完彻底清醒").strip()

    paper = (242, 234, 217, 255)
    ink = (26, 24, 22, 255)
    crimson = (186, 28, 34, 255)
    base = Image.new("RGBA", (W, H), paper)
    rng = np.random.default_rng(42)
    noise = rng.integers(-8, 9, (H, W, 1), dtype=np.int16)
    arr = np.asarray(base, dtype=np.int16)
    arr[:, :, :3] = np.clip(arr[:, :, :3] + noise, 0, 255)
    base = Image.fromarray(arr.astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(base)

    d.rectangle([64, 96, W - 64, 106], fill=ink)
    d.line([(64, 114), (W - 64, 114)], fill=ink, width=3)
    d.text((W // 2, 152), badge, font=fit_font(d, badge, 40, "body", W - 160, 24), fill=ink, anchor="mm")
    d.line([(64, 192), (W - 64, 192)], fill=ink, width=3)
    d.rectangle([64, 200, W - 64, 206], fill=ink)

    d.text((W // 2, 240), l1, font=fit_font(d, l1, 112, "head", W - 136, 58), fill=ink, anchor="ma")
    d.text((W // 2, 376), l2, font=fit_font(d, l2, 112, "head", W - 136, 58), fill=crimson, anchor="ma")

    photo = load_cover_crop(cfg.get("screenshot"), 940, 540, float(cfg.get("focus_x", 0.5)), float(cfg.get("focus_y", 0.45)), (60, 54, 46))
    photo = ImageEnhance.Color(photo).enhance(0.68)
    photo = ImageEnhance.Contrast(photo).enhance(1.18)
    d.rectangle([64, 526, W - 64, 1078], fill=ink)
    base.paste(photo, (70, 532))

    stamp = Image.new("RGBA", (300, 120), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stamp)
    sd.rounded_rectangle([8, 8, 292, 112], radius=14, outline=crimson, width=8)
    sd.rounded_rectangle([18, 18, 282, 102], radius=8, outline=crimson, width=3)
    sd.text((150, 60), stamp_txt, font=fit_font(sd, stamp_txt, 54, "head", 240, 30), fill=crimson, anchor="mm")
    base.alpha_composite(stamp.rotate(-14, resample=Image.Resampling.BICUBIC, expand=True), (690, 935))

    d = ImageDraw.Draw(base)
    d.line([(64, 1126), (W - 64, 1126)], fill=ink, width=4)
    d.text((64, 1158), lead, font=fit_font(d, lead, 42, "body", W - 128, 24), fill=ink)
    d.text((64, 1232), summary, font=fit_font(d, summary, 36, "body", W - 128, 22), fill=(95, 86, 74, 255))
    d.rectangle([64, 1320, W - 64, 1330], fill=ink)
    return base.convert("RGB")


def render_s10_aurora_checklist(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    badge = str(cfg.get("badge") or "避坑清单 · 建议收藏").strip()
    cta = str(cfg.get("cta") or cfg.get("sub") or "建议点赞收藏 · 随时翻看").strip()
    raw_items = cfg.get("items") or cfg.get("checklist") or [
        ("核心要点一", "拆解最容易踩坑的误区"),
        ("核心要点二", "底层机制一目了然"),
        ("核心要点三", "看完就能直接落地"),
    ]
    norm_items = []
    for it in raw_items[:3]:
        if isinstance(it, (list, tuple)) and len(it) >= 2:
            norm_items.append((str(it[0]), str(it[1])))
        else:
            norm_items.append((str(it), "实测有效 · 一看就懂"))

    base = Image.new("RGBA", (W, H), (14, 18, 36, 255))
    base.alpha_composite(radial_glow((W, H), (220, 220), 620, (56, 189, 248), 140))
    base.alpha_composite(radial_glow((W, H), (880, 380), 580, (168, 85, 247), 130))
    base.alpha_composite(radial_glow((W, H), (540, 1220), 600, (16, 185, 129), 110))

    pill_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pill_ov)
    bf = fit_font(pd, badge, 32, "body", 440, 22)
    bw = pd.textbbox((0, 0), badge, font=bf)[2] + 64
    pd.rounded_rectangle([72, 102, 72 + bw, 168], radius=33, fill=(18, 24, 46, 185), outline=(103, 232, 249, 220), width=3)
    pd.text((72 + bw // 2, 135), badge, font=bf, fill=(165, 243, 252, 255), anchor="mm")
    base.alpha_composite(pill_ov)

    d = ImageDraw.Draw(base)
    draw_shadow_text(base, (72, 206), l1, fit_font(d, l1, 132, "head", W - 144, 62), (255, 255, 255, 255), anchor="la", blur=16)
    draw_shadow_text(base, (72, 362), l2, fit_font(d, l2, 132, "head", W - 144, 62), (103, 232, 249, 255), anchor="la", blur=16)

    card = Image.new("RGBA", (936, 650), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle([0, 0, 935, 649], radius=36, fill=(18, 24, 46, 185), outline=(255, 255, 255, 72), width=3)
    accents = [(56, 189, 248, 255), (192, 132, 252, 255), (52, 211, 153, 255)]
    for idx, (title, desc) in enumerate(norm_items):
        y = 58 + idx * 195
        cd.rounded_rectangle([42, y + 6, 148, y + 112], radius=26, fill=accents[idx % 3])
        cd.text((95, y + 59), f"0{idx + 1}", font=F(56, "head"), fill=(10, 14, 24, 255), anchor="mm")
        cd.text((184, y + 6), title, font=fit_font(cd, title, 54, "body", 710, 30), fill=(255, 255, 255, 255))
        cd.text((184, y + 78), desc, font=fit_font(cd, desc, 34, "body", 710, 22), fill=(190, 204, 224, 235))
        if idx < 2:
            cd.line([(42, y + 156), (894, y + 156)], fill=(255, 255, 255, 34), width=2)
    paste_with_shadow(base, rounded_image(card, 36), (72, 545), blur=28, alpha=110)

    d = ImageDraw.Draw(base)
    d.rounded_rectangle([72, 1244, 1008, 1334], radius=45, fill=(255, 255, 255, 245))
    d.text((W // 2, 1289), cta, font=fit_font(d, cta, 42, "body", 880, 24), fill=(14, 18, 36, 255), anchor="mm")
    return base.convert("RGB")


def render_s11_big_char_poster(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    badge = str(cfg.get("badge") or "说 句 大 实 话  ·  建 议 存 下 来").strip()
    l3 = str(cfg.get("hero_number") or cfg.get("kicker") or "90% 的人").strip()
    l4 = str(cfg.get("highlight") or "其实都想反了").strip()
    sub = str(cfg.get("sub") or cfg.get("summary") or "不是你不够努力，是底层逻辑没看清").strip()
    cta = str(cfg.get("cta") or "60 秒彻底看懂底层逻辑").strip()

    base = Image.new("RGBA", (W, H), (252, 252, 250, 255))
    d = ImageDraw.Draw(base)
    ink = (18, 20, 24, 255)
    red = (225, 29, 45, 255)
    yellow = (255, 224, 52, 255)

    d.rectangle([42, 72, W - 42, H - 72], outline=ink, width=8)
    d.rectangle([42, 72, W - 42, 178], fill=ink)
    d.text((W // 2, 125), badge, font=fit_font(d, badge, 42, "body", W - 140, 24), fill=yellow, anchor="mm")

    d.text((W // 2, 250), l1, font=fit_font(d, l1, 144, "head", W - 140, 66), fill=ink, anchor="ma")
    d.rounded_rectangle([88, 438, W - 88, 622], radius=20, fill=red)
    d.text((W // 2, 530), l2, font=fit_font(d, l2, 118, "head", W - 210, 58), fill=(255, 255, 255, 255), anchor="mm")

    d.text((W // 2, 690), l3, font=fit_font(d, l3, 148, "head", W - 140, 68), fill=red, anchor="ma")
    d.text((W // 2, 875), l4, font=fit_font(d, l4, 122, "head", W - 140, 60), fill=ink, anchor="ma")
    d.rounded_rectangle([150, 1020, W - 150, 1044], radius=12, fill=yellow)

    d.line([(90, 1105), (W - 90, 1105)], fill=(210, 212, 218, 255), width=3)
    d.text((W // 2, 1170), sub, font=fit_font(d, sub, 38, "body", W - 140, 24), fill=(55, 60, 72, 255), anchor="mm")
    d.rounded_rectangle([220, 1235, W - 220, 1320], radius=42, fill=ink)
    d.text((W // 2, 1277), cta, font=fit_font(d, cta, 38, "body", 580, 24), fill=(255, 255, 255, 255), anchor="mm")
    return base.convert("RGB")


def render_s12_ios_notes(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    badge = str(cfg.get("badge") or "今天 20:30  ·  私藏干货清单").strip()
    cta = str(cfg.get("cta") or cfg.get("sub") or "亲测有效 · 零门槛上手 · 建议点赞收藏").strip()
    rows = cfg.get("checklist") or [
        "第一步：先停掉低效假忙",
        "第二步：抓住唯一关键杠杆",
        "第三步：用 5 分钟建立正反馈",
        "完整拆解在视频里，建议收藏",
    ]

    base = Image.new("RGBA", (W, H), (255, 254, 249, 255))
    d = ImageDraw.Draw(base)
    ios_gold = (224, 165, 16, 255)
    ink = (28, 28, 30, 255)
    muted = (142, 142, 147, 255)

    d.text((76, 86), "‹  备忘录", font=F(44, "body"), fill=ios_gold)
    d.text((W - 76, 86), "完成", font=F(42, "body"), fill=ios_gold, anchor="ra")
    d.line([(0, 164), (W, 164)], fill=(232, 230, 224, 255), width=2)
    d.text((W // 2, 206), badge, font=fit_font(d, badge, 30, "body", W - 160, 22), fill=muted, anchor="mm")

    f1 = fit_font(d, l1, 118, "head", W - 152, 60)
    w1 = d.textbbox((0, 0), l1, font=f1)[2]
    d.rounded_rectangle([72, 344, min(W - 72, 84 + w1), 412], radius=12, fill=(255, 236, 138, 235))
    d.text((76, 266), l1, font=f1, fill=ink)
    d.text((76, 418), l2, font=fit_font(d, l2, 96, "head", W - 152, 52), fill=(210, 38, 48, 255))
    d.line([(76, 560), (W - 76, 560)], fill=(235, 232, 224, 255), width=3)

    y = 610
    for idx, txt in enumerate(rows[:4]):
        checked = idx < len(rows[:4]) - 1
        if checked:
            d.ellipse([76, y + 6, 132, y + 62], fill=ios_gold)
            d.line([(92, y + 35), (103, y + 47), (120, y + 23)], fill=(255, 255, 255, 255), width=6)
        else:
            d.ellipse([76, y + 6, 132, y + 62], outline=ios_gold, width=5)
        d.text((160, y + 4), str(txt), font=fit_font(d, str(txt), 46, "body", W - 236, 26), fill=ink if checked else (210, 38, 48, 255))
        y += 148

    d.line([(0, 1245), (W, 1245)], fill=(232, 230, 224, 255), width=2)
    d.rounded_rectangle([76, 1278, W - 76, 1358], radius=20, fill=(248, 244, 232, 255))
    d.text((W // 2, 1318), cta, font=fit_font(d, cta, 36, "body", W - 180, 22), fill=(115, 92, 24, 255), anchor="mm")
    return base.convert("RGB")


def _make_torn_card(photo: Image.Image, border: int = 24) -> Image.Image:
    pw, ph = photo.size
    cw, ch = pw + border * 2, ph + border * 2
    card = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    rng = np.random.default_rng(7)
    pts = []
    for x in range(0, cw + 1, 18):
        pts.append((x, int(rng.integers(2, 12))))
    for y in range(0, ch + 1, 18):
        pts.append((cw - int(rng.integers(2, 12)), y))
    for x in range(cw, -1, -18):
        pts.append((x, ch - int(rng.integers(2, 12))))
    for y in range(ch, -1, -18):
        pts.append((int(rng.integers(2, 12)), y))
    d.polygon(pts, fill=(252, 250, 245, 255))
    card.paste(photo, (border, border))
    return card


def render_s13_torn_paper(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    badge = str(cfg.get("badge") or "冷知识手账 · 必看").strip()
    sub = str(cfg.get("sub") or "背后的科学原理太惊艳了").strip()
    summary = str(cfg.get("summary") or "60 秒带你彻底看懂").strip()

    base = Image.new("RGBA", (W, H), (222, 206, 184, 255))
    rng = np.random.default_rng(13)
    noise = rng.integers(-9, 10, (H, W, 1), dtype=np.int16)
    arr = np.asarray(base, dtype=np.int16)
    arr[:, :, :3] = np.clip(arr[:, :, :3] + noise, 0, 255)
    base = Image.fromarray(arr.astype(np.uint8), "RGBA")

    photo = load_cover_crop(cfg.get("screenshot"), 860, 560, float(cfg.get("focus_x", 0.5)), float(cfg.get("focus_y", 0.45)), (48, 42, 36))
    torn = _make_torn_card(photo, border=26).rotate(-2.2, resample=Image.Resampling.BICUBIC, expand=True)
    paste_with_shadow(base, torn, (76, 480), blur=22, offset=(10, 16), alpha=75)

    tape = Image.new("RGBA", (220, 64), (245, 232, 178, 185))
    base.alpha_composite(tape.rotate(24, resample=Image.Resampling.BICUBIC, expand=True), (52, 468))
    base.alpha_composite(tape.rotate(-22, resample=Image.Resampling.BICUBIC, expand=True), (790, 448))

    note = Image.new("RGBA", (420, 96), (0, 0, 0, 0))
    nd = ImageDraw.Draw(note)
    nd.rectangle([0, 0, 420, 96], fill=(255, 224, 72, 255))
    nd.text((210, 48), badge, font=fit_font(nd, badge, 40, "body", 380, 24), fill=(28, 24, 20, 255), anchor="mm")
    paste_with_shadow(base, note.rotate(2.2, resample=Image.Resampling.BICUBIC, expand=True), (68, 92), blur=12, offset=(4, 8), alpha=55)

    d = ImageDraw.Draw(base)
    draw_shadow_text(base, (72, 215), l1, fit_font(d, l1, 122, "head", W - 144, 60), (28, 24, 20, 255), anchor="la", blur=6, offset=(0, 3), sh_alpha=50)
    draw_shadow_text(base, (72, 352), l2, fit_font(d, l2, 122, "head", W - 144, 60), (204, 34, 42, 255), anchor="la", blur=6, offset=(0, 3), sh_alpha=50)

    strip = Image.new("RGBA", (940, 180), (0, 0, 0, 0))
    sd = ImageDraw.Draw(strip)
    sd.rounded_rectangle([0, 0, 940, 180], radius=14, fill=(252, 250, 245, 255))
    sd.text((470, 62), sub, font=fit_font(sd, sub, 52, "body", 880, 26), fill=(28, 24, 20, 255), anchor="mm")
    sd.text((470, 130), summary, font=fit_font(sd, summary, 34, "body", 880, 22), fill=(180, 52, 42, 255), anchor="mm")
    paste_with_shadow(base, strip, (70, 1148), blur=18, offset=(0, 10), alpha=60)
    return base.convert("RGB")


def render_s14_red_yellow_viral(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    highlight = str(cfg.get("highlight") or cfg.get("sub") or "1 分钟听懂核心底层真相").strip()
    summary = str(cfg.get("summary") or "强烈建议转发给身边需要的朋友").strip()

    base = Image.new("RGBA", (W, H), (148, 14, 24, 255))
    base.alpha_composite(radial_glow((W, H), (540, 740), 680, (238, 42, 48), 210))
    base.alpha_composite(v_grad_rgba((W, H), 0, 320, (70, 6, 12), 140, 0))
    base.alpha_composite(v_grad_rgba((W, H), 960, 1440, (48, 4, 10), 0, 210))

    d = ImageDraw.Draw(base)
    draw_shadow_text(base, (W // 2, 86), l1, fit_font(d, l1, 142, "head", W - 110, 64, 10), (255, 232, 48, 255), anchor="ma", stroke_w=10, blur=16)
    draw_shadow_text(base, (W // 2, 252), l2, fit_font(d, l2, 120, "head", W - 110, 58, 8), (255, 255, 255, 255), anchor="ma", stroke_w=8, blur=14)

    d = ImageDraw.Draw(base)
    cx, cy, rad = 540, 740, 316
    d.ellipse([cx - rad - 16, cy - rad - 16, cx + rad + 16, cy + rad + 16], fill=(255, 224, 48, 255))
    photo = load_cover_crop(cfg.get("screenshot"), rad * 2, rad * 2, float(cfg.get("focus_x", 0.5)), float(cfg.get("focus_y", 0.35)), (40, 18, 18))
    photo = ImageEnhance.Contrast(photo).enhance(1.12)
    mask = Image.new("L", (rad * 2, rad * 2), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, rad * 2, rad * 2], fill=255)
    base.paste(photo, (cx - rad, cy - rad), mask)

    d = ImageDraw.Draw(base)
    d.rounded_rectangle([72, 1112, W - 72, 1246], radius=24, fill=(255, 224, 48, 255))
    d.text((W // 2, 1179), highlight, font=fit_font(d, highlight, 64, "body", W - 180, 30), fill=(22, 16, 14, 255), anchor="mm")
    d.text((W // 2, 1314), summary, font=fit_font(d, summary, 38, "body", W - 120, 22), fill=(255, 236, 220, 240), anchor="mm")
    return base.convert("RGB")


def render_s15_mac_terminal(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    cmd = str(cfg.get("cmd") or "$ open-tool --start --free").strip()
    status = str(cfg.get("sub") or "[OK] 已开源 · 0 会员费 · 支持 Mac / Win").strip()
    t1 = str(cfg.get("metric1_value") or "免费开源神器").strip()
    t2 = str(cfg.get("metric2_value") or "本地离线 · 隐私安全").strip()

    base = Image.new("RGBA", (W, H), (9, 13, 18, 255))
    base.alpha_composite(radial_glow((W, H), (540, 420), 560, (16, 185, 129), 65))
    green = (52, 211, 153, 255)
    cyan = (56, 189, 248, 255)
    d = ImageDraw.Draw(base)

    d.rounded_rectangle([56, 86, W - 56, H - 86], radius=28, fill=(14, 19, 26, 255), outline=(52, 211, 153, 140), width=3)
    d.rounded_rectangle([56, 86, W - 56, 162], radius=28, fill=(24, 31, 42, 255))
    d.rectangle([56, 134, W - 56, 162], fill=(24, 31, 42, 255))
    for i, c in enumerate([(255, 95, 86, 255), (255, 189, 46, 255), (39, 201, 63, 255)]):
        d.ellipse([94 + i * 40, 112, 118 + i * 40, 136], fill=c)
    d.text((W // 2, 124), "ai-trends-cli  —  zsh  —  80×24", font=F(28, "body"), fill=(148, 163, 184, 255), anchor="mm")

    d.text((96, 208), cmd, font=fit_font(d, cmd, 34, "body", 888, 22), fill=green)
    d.text((96, 260), status, font=fit_font(d, status, 32, "body", 888, 20), fill=(148, 163, 184, 255))

    draw_shadow_text(base, (96, 336), l1, fit_font(d, l1, 144, "head", 888, 64), (255, 255, 255, 255), anchor="la", blur=14)
    draw_shadow_text(base, (96, 502), l2, fit_font(d, l2, 132, "head", 888, 60), green, anchor="la", blur=18)

    shot = load_cover_crop(cfg.get("screenshot"), 888, 430, float(cfg.get("focus_x", 0.5)), float(cfg.get("focus_y", 0.5)), (18, 28, 38))
    card = rounded_image(shot, 18)
    base.paste(card, (96, 686), card)

    d = ImageDraw.Draw(base)
    d.rounded_rectangle([96, 1160, 520, 1280], radius=18, fill=(22, 34, 44, 255), outline=(52, 211, 153, 150), width=2)
    d.text((308, 1220), t1, font=fit_font(d, t1, 40, "body", 390, 24), fill=green, anchor="mm")
    d.rounded_rectangle([552, 1160, 984, 1280], radius=18, fill=(22, 34, 44, 255), outline=(56, 189, 248, 150), width=2)
    d.text((768, 1220), t2, font=fit_font(d, t2, 40, "body", 390, 24), fill=cyan, anchor="mm")
    return base.convert("RGB")


def render_s16_polaroid(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    badge = str(cfg.get("badge") or "生 活 观 察 胶 片  ·  情 感 治 愈").strip()
    sub = str(cfg.get("sub") or cfg.get("summary") or "安静看完这 50 秒 · 愿你被温柔照亮").strip()

    base = Image.new("RGBA", (W, H), (36, 46, 44, 255))
    base.alpha_composite(radial_glow((W, H), (540, 540), 620, (82, 112, 100), 110))
    d = ImageDraw.Draw(base)
    d.text((W // 2, 110), badge, font=fit_font(d, badge, 32, "body", W - 120, 22), fill=(214, 224, 216, 220), anchor="mm")

    pol = Image.new("RGBA", (880, 1020), (252, 250, 246, 255))
    photo = load_cover_crop(cfg.get("screenshot"), 800, 720, float(cfg.get("focus_x", 0.5)), float(cfg.get("focus_y", 0.45)), (44, 52, 50))
    photo = ImageEnhance.Contrast(photo).enhance(1.08)
    pol.paste(photo, (40, 42))
    pd = ImageDraw.Draw(pol)
    pd.text((440, 822), l1, font=fit_font(pd, l1, 74, "smiley", 800, 40), fill=(30, 34, 36, 255), anchor="mm")
    pd.text((440, 920), l2, font=fit_font(pd, l2, 56, "smiley", 800, 34), fill=(142, 86, 62, 255), anchor="mm")

    pol_rot = pol.rotate(-2.4, resample=Image.Resampling.BICUBIC, expand=True)
    paste_with_shadow(base, pol_rot, (78, 170), blur=28, offset=(8, 18), alpha=110)

    d = ImageDraw.Draw(base)
    d.text((W // 2, 1318), sub, font=fit_font(d, sub, 36, "body", W - 120, 22), fill=(224, 232, 226, 230), anchor="mm")
    return base.convert("RGB")


def render_s17_popup_warning(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    kicker = str(cfg.get("kicker") or "千万别踩这个坑！").strip()
    badge = str(cfg.get("badge") or "系统重要提醒").strip()
    sub = str(cfg.get("sub") or "90% 的人都不知道这个真相").strip()
    summary = str(cfg.get("summary") or "60 秒看懂避坑关键 · 建议先收藏").strip()
    cta = str(cfg.get("cta") or "立刻查看 →").strip()

    bg = load_cover_crop(cfg.get("screenshot"), W, H, 0.5, 0.5, (28, 22, 24))
    bg = bg.filter(ImageFilter.GaussianBlur(18))
    bg = ImageEnhance.Brightness(bg).enhance(0.35)
    base = bg.convert("RGBA")
    base.alpha_composite(radial_glow((W, H), (540, 680), 540, (239, 68, 68), 80))

    d = ImageDraw.Draw(base)
    draw_shadow_text(base, (W // 2, 148), kicker, fit_font(d, kicker, 102, "head", W - 120, 56, 6), (255, 224, 60, 255), anchor="ma", stroke_w=6)

    card = Image.new("RGBA", (920, 760), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle([0, 0, 919, 759], radius=44, fill=(252, 252, 254, 248))
    cd.ellipse([396, 54, 524, 182], fill=(254, 226, 226, 255))
    cd.text((460, 118), "!", font=F(92, "head"), fill=(220, 38, 38, 255), anchor="mm")

    cd.text((460, 222), badge, font=fit_font(cd, badge, 44, "body", 800, 26), fill=(100, 116, 139, 255), anchor="ma")
    cd.text((460, 302), l1, font=fit_font(cd, l1, 94, "head", 820, 50), fill=(18, 22, 30, 255), anchor="ma")
    cd.text((460, 422), l2, font=fit_font(cd, l2, 94, "head", 820, 50), fill=(220, 38, 38, 255), anchor="ma")
    cd.text((460, 550), sub, font=fit_font(cd, sub, 38, "body", 820, 24), fill=(71, 85, 105, 255), anchor="ma")

    cd.line([(0, 624), (920, 624)], fill=(226, 232, 240, 255), width=3)
    cd.line([(460, 624), (460, 760)], fill=(226, 232, 240, 255), width=3)
    cd.text((230, 692), "先收藏", font=F(46, "body"), fill=(100, 116, 139, 255), anchor="mm")
    cd.text((690, 692), cta, font=fit_font(cd, cta, 46, "body", 400, 28), fill=(220, 38, 38, 255), anchor="mm")

    paste_with_shadow(base, card, (80, 332), blur=36, offset=(0, 22), alpha=150)

    d = ImageDraw.Draw(base)
    d.text((W // 2, 1218), summary, font=fit_font(d, summary, 40, "body", W - 120, 24), fill=(240, 244, 248, 240), anchor="mm")
    return base.convert("RGB")


def render_s18_video_frame(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    badge = str(cfg.get("badge") or "深度科普 · 视觉剧场").strip()
    tags = cfg.get("tags") or ["反常识真相", "科学拆解", "60 秒看懂"]
    sub = str(cfg.get("sub") or cfg.get("summary") or "高清视觉演示 · 建议点赞收藏").strip()

    base = Image.new("RGBA", (W, H), (14, 18, 30, 255))
    base.alpha_composite(radial_glow((W, H), (540, 720), 660, (37, 99, 235), 95))
    gold = (242, 204, 112, 255)
    d = ImageDraw.Draw(base)
    d.rectangle([48, 68, W - 48, H - 68], outline=(242, 204, 112, 90), width=2)

    bf = fit_font(d, badge, 34, "body", 540, 24)
    bw = d.textbbox((0, 0), badge, font=bf)[2] + 72
    d.rounded_rectangle([(W - bw) // 2, 104, (W + bw) // 2, 162], radius=29, fill=gold)
    d.text((W // 2, 133), badge, font=bf, fill=(16, 20, 32, 255), anchor="mm")

    draw_shadow_text(base, (W // 2, 198), l1, fit_font(d, l1, 112, "head", W - 130, 56, 5), (255, 255, 255, 255), anchor="ma", stroke_w=5)
    draw_shadow_text(base, (W // 2, 336), l2, fit_font(d, l2, 96, "head", W - 130, 50, 4), gold, anchor="ma", stroke_w=4)

    frame_w, frame_h = 940, 528
    shot = load_cover_crop(cfg.get("screenshot"), frame_w, frame_h, float(cfg.get("focus_x", 0.5)), float(cfg.get("focus_y", 0.5)), (24, 32, 52))
    d = ImageDraw.Draw(base)
    fx0, fy0 = (W - frame_w) // 2, 488
    d.rounded_rectangle([fx0 - 8, fy0 - 8, fx0 + frame_w + 8, fy0 + frame_h + 8], radius=28, fill=gold)
    base.paste(rounded_image(shot, 22), (fx0, fy0), rounded_image(shot, 22))

    d = ImageDraw.Draw(base)
    tx = 72
    for t in tags[:3]:
        tw = 290
        d.rounded_rectangle([tx, 1076, tx + tw, 1152], radius=38, fill=(26, 34, 54, 255), outline=(242, 204, 112, 165), width=2)
        d.text((tx + tw // 2, 1114), str(t), font=fit_font(d, str(t), 36, "body", tw - 28, 22), fill=(245, 245, 248, 255), anchor="mm")
        tx += tw + 33
    d.text((W // 2, 1246), sub, font=fit_font(d, sub, 34, "body", W - 130, 22), fill=(180, 192, 214, 225), anchor="mm")
    return base.convert("RGB")


def render_s19_book_quote(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    l3 = str(cfg.get("highlight") or "").strip()
    badge = str(cfg.get("badge") or "认知觉醒 · 金句").strip()
    sub = str(cfg.get("sub") or "有些温柔和答案，藏在最安静的细节里").strip()
    summary = str(cfg.get("summary") or "读懂人心底层规律 · 转发给在意的人").strip()

    base = Image.new("RGBA", (W, H), (247, 244, 237, 255))
    ink = (32, 30, 28, 255)
    accent = (168, 42, 36, 255)
    d = ImageDraw.Draw(base)

    d.line([(96, 110), (96, H - 110)], fill=(224, 218, 206, 255), width=3)
    bf = fit_font(d, badge, 32, "body", 440, 22)
    bw = d.textbbox((0, 0), badge, font=bf)[2] + 56
    d.rounded_rectangle([140, 126, 140 + bw, 186], radius=8, fill=accent)
    d.text((140 + bw // 2, 156), badge, font=bf, fill=(250, 248, 244, 255), anchor="mm")
    d.text((130, 215), "“", font=F(260, "head"), fill=(225, 218, 205, 255))

    max_tw = W - 210
    if l3:
        d.text((146, 440), l1, font=fit_font(d, l1, 108, "head", max_tw, 56), fill=ink)
        d.text((146, 588), l2, font=fit_font(d, l2, 108, "head", max_tw, 56), fill=ink)
        d.text((146, 736), l3, font=fit_font(d, l3, 120, "head", max_tw, 60), fill=accent)
        div_y = 932
    else:
        d.text((146, 470), l1, font=fit_font(d, l1, 116, "head", max_tw, 60), fill=ink)
        d.text((146, 636), l2, font=fit_font(d, l2, 124, "head", max_tw, 62), fill=accent)
        div_y = 856

    d.rectangle([146, div_y, 286, div_y + 8], fill=ink)
    # Wrap sub nicely into 2 lines if long
    if len(sub) > 16:
        mid = len(sub) // 2
        d.text((146, div_y + 52), sub[:mid], font=fit_font(d, sub[:mid], 42, "body", max_tw, 26), fill=(86, 82, 76, 255))
        d.text((146, div_y + 116), sub[mid:], font=fit_font(d, sub[mid:], 42, "body", max_tw, 26), fill=(86, 82, 76, 255))
    else:
        d.text((146, div_y + 62), sub, font=fit_font(d, sub, 44, "body", max_tw, 26), fill=(86, 82, 76, 255))

    d.line([(146, 1218), (W - 96, 1218)], fill=(216, 210, 198, 255), width=2)
    d.text((146, 1254), summary, font=fit_font(d, summary, 34, "body", max_tw, 22), fill=(138, 132, 122, 255))
    return base.convert("RGB")


def render_s20_quad_grid(cfg: dict[str, Any]) -> Image.Image:
    l1, l2 = _split_two_lines(cfg)
    quad = list(cfg.get("quad_shots") or [])
    default_shot = cfg.get("screenshot")
    while len(quad) < 4:
        quad.append((f"0{len(quad)+1} 核心亮点", default_shot))

    base = Image.new("RGBA", (W, H), (14, 16, 22, 255))
    cw, ch = 486, 650
    positions = [(40, 48), (554, 48), (40, 742), (554, 742)]
    for (label, path), (x, y) in zip(quad[:4], positions):
        im = load_cover_crop(path, cw, ch, 0.5, 0.45, (28, 34, 46))
        im = ImageEnhance.Brightness(im).enhance(0.86)
        card = rounded_image(im, 28)
        base.paste(card, (x, y), card)
        bd = ImageDraw.Draw(base)
        by = y + 20 if y < 500 else y + ch - 82
        bd.rounded_rectangle([x + 20, by, x + 236, by + 60], radius=16, fill=(14, 16, 22, 230), outline=(255, 220, 48, 255), width=3)
        bd.text((x + 128, by + 30), str(label), font=fit_font(bd, str(label), 34, "body", 196, 20), fill=(255, 220, 48, 255), anchor="mm")

    banner = Image.new("RGBA", (980, 320), (0, 0, 0, 0))
    bd = ImageDraw.Draw(banner)
    bd.rounded_rectangle([0, 0, 979, 319], radius=34, fill=(14, 16, 24, 242), outline=(255, 220, 48, 255), width=6)
    bd.text((490, 96), l1, font=fit_font(bd, l1, 108, "head", 900, 54), fill=(255, 255, 255, 255), anchor="mm")
    bd.text((490, 222), l2, font=fit_font(bd, l2, 106, "head", 900, 54), fill=(255, 220, 48, 255), anchor="mm")
    paste_with_shadow(base, banner, (50, 560), blur=30, offset=(0, 14), alpha=180)
    return base.convert("RGB")


STYLE_REGISTRY: dict[str, Callable[[dict[str, Any]], Image.Image]] = {
    "S01_editorial_magazine": render_s01_editorial,
    "S02_cream_note": render_s02_cream_note,
    "S03_breaking_alert": render_s03_breaking,
    "S04_diagonal_vs": render_s04_diagonal_vs,
    "S05_big_number": render_s05_big_number,
    "S06_apple_bento": render_s06_apple_bento,
    "S07_cinematic": render_s07_cinematic,
    "S08_acid_cyber": render_s08_acid_cyber,
    "S09_newspaper": render_s09_newspaper,
    "S10_aurora_checklist": render_s10_aurora_checklist,
    "S11_big_char_poster": render_s11_big_char_poster,
    "S12_ios_notes": render_s12_ios_notes,
    "S13_torn_paper": render_s13_torn_paper,
    "S14_red_yellow_viral": render_s14_red_yellow_viral,
    "S15_mac_terminal": render_s15_mac_terminal,
    "S16_polaroid": render_s16_polaroid,
    "S17_popup_warning": render_s17_popup_warning,
    "S18_video_frame": render_s18_video_frame,
    "S19_book_quote": render_s19_book_quote,
    "S20_quad_grid": render_s20_quad_grid,
}

# Genre -> compatible high-CTR cover style pool
GENRE_STYLE_POOLS: dict[str, list[str]] = {
    "ai_tool": ["S06_apple_bento", "S02_cream_note", "S08_acid_cyber", "S15_mac_terminal", "S12_ios_notes"],
    "science": ["S05_big_number", "S18_video_frame", "S09_newspaper", "S13_torn_paper", "S02_cream_note"],
    "math_geo": ["S05_big_number", "S18_video_frame", "S04_diagonal_vs", "S09_newspaper"],
    "psych": ["S11_big_char_poster", "S07_cinematic", "S19_book_quote", "S17_popup_warning", "S09_newspaper"],
    "emotion": ["S07_cinematic", "S16_polaroid", "S19_book_quote", "S01_editorial_magazine", "S13_torn_paper"],
    "news": ["S03_breaking_alert", "S09_newspaper", "S14_red_yellow_viral"],
    "bio": ["S01_editorial_magazine", "S14_red_yellow_viral", "S19_book_quote", "S11_big_char_poster"],
    "vs": ["S04_diagonal_vs", "S11_big_char_poster", "S17_popup_warning", "S05_big_number"],
    "list": ["S10_aurora_checklist", "S12_ios_notes", "S20_quad_grid", "S02_cream_note", "S17_popup_warning"],
}


def pick_style_for_genre(genre: str = "science", seed: int | None = None, avoid_recent: int = 4) -> str:
    """Pick a random style from the genre's pool while avoiding the last N used styles."""
    pool = GENRE_STYLE_POOLS.get(genre, list(STYLE_REGISTRY.keys()))
    recent: list[str] = []
    if HISTORY_FILE.is_file():
        try:
            recent = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            recent = []
    blocked = set(recent[-avoid_recent:]) if avoid_recent > 0 else set()
    candidates = [s for s in pool if s not in blocked] or pool
    rng = random.Random(seed) if seed is not None else random
    chosen = rng.choice(candidates)
    recent.append(chosen)
    try:
        HISTORY_FILE.write_text(json.dumps(recent[-20:], ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    return chosen


def convert_3x4_to_6x7(img_3x4: Image.Image) -> Image.Image:
    """Convert 1080x1440 (3:4) cover cleanly to 1080x1260 (6:7) without cropping text."""
    # Gentle vertical fit with edge-sampled top/bottom or clean center resize (keeps 100% text safe)
    # Since 6:7 is 1080x1260, scaling 3:4 height to 1260 gives 945x1260, then seamlessly extend L/R!
    new_h = 1260
    new_w = int(round(img_3x4.width * (new_h / img_3x4.height)))  # 945
    fg = img_3x4.resize((new_w, new_h), Image.Resampling.LANCZOS)
    arr = np.asarray(fg, dtype=np.float32)
    strip = 12
    left_col = np.median(arr[:, :strip, :], axis=1)
    right_col = np.median(arr[:, -strip:, :], axis=1)
    bg = np.zeros((1260, 1080, 3), dtype=np.float32)
    pad_l = (1080 - new_w) // 2
    bg[:, :pad_l, :] = left_col[:, None, :]
    bg[:, pad_l + new_w :, :] = right_col[:, None, :]
    t = np.linspace(0.0, 1.0, new_w, dtype=np.float32)[None, :, None]
    bg[:, pad_l : pad_l + new_w, :] = left_col[:, None, :] * (1.0 - t) + right_col[:, None, :] * t
    bg_img = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), "RGB").filter(ImageFilter.GaussianBlur(14))
    feather = 14
    mask = np.full((new_h, new_w), 255.0, dtype=np.float32)
    ramp = np.linspace(0.0, 255.0, feather, dtype=np.float32)
    mask[:, :feather] = ramp[None, :]
    mask[:, -feather:] = ramp[::-1][None, :]
    bg_img.paste(fg, (pad_l, 0), Image.fromarray(mask.astype(np.uint8), "L"))
    return bg_img


def convert_3x4_to_4x3(img_3x4: Image.Image) -> Image.Image:
    """Convert 1080x1440 (3:4) cover cleanly to 1440x1080 (4:3) WeChat Channels share card."""
    new_h = 1080
    new_w = int(round(img_3x4.width * (new_h / img_3x4.height)))  # 810
    fg = img_3x4.resize((new_w, new_h), Image.Resampling.LANCZOS)
    arr = np.asarray(fg, dtype=np.float32)
    strip = 12
    left_col = np.median(arr[:, :strip, :], axis=1)
    right_col = np.median(arr[:, -strip:, :], axis=1)
    bg = np.zeros((1080, 1440, 3), dtype=np.float32)
    pad_l = (1440 - new_w) // 2
    bg[:, :pad_l, :] = left_col[:, None, :]
    bg[:, pad_l + new_w :, :] = right_col[:, None, :]
    t = np.linspace(0.0, 1.0, new_w, dtype=np.float32)[None, :, None]
    bg[:, pad_l : pad_l + new_w, :] = left_col[:, None, :] * (1.0 - t) + right_col[:, None, :] * t
    bg_img = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), "RGB").filter(ImageFilter.GaussianBlur(18))
    feather = 18
    mask = np.full((new_h, new_w), 255.0, dtype=np.float32)
    ramp = np.linspace(0.0, 255.0, feather, dtype=np.float32)
    mask[:, :feather] = ramp[None, :]
    mask[:, -feather:] = ramp[::-1][None, :]
    bg_img.paste(fg, (pad_l, 0), Image.fromarray(mask.astype(np.uint8), "L"))
    return bg_img


def resolve_style_name(template: str) -> str | None:
    """Resolve full style key or short prefix (e.g. 'S01' / 's01') to STYLE_REGISTRY key."""
    raw = (template or "").strip()
    if not raw:
        return None
    if raw in STYLE_REGISTRY:
        return raw
    upper = raw.upper()
    for key in STYLE_REGISTRY:
        if key.upper() == upper or key.upper().startswith(f"{upper}_"):
            return key
    return None


def render_style(cfg: dict[str, Any]) -> tuple[str, Image.Image]:
    """Render a cover by explicit style ID (full name or S01..S20) or `template: 'auto'` + `genre`."""
    tpl = str(cfg.get("template") or "auto").strip()
    if not tpl or tpl.lower() == "auto":
        genre = str(cfg.get("genre") or "science").strip()
        chosen = pick_style_for_genre(genre=genre, seed=cfg.get("seed"))
    else:
        chosen = resolve_style_name(tpl)
        if chosen is None:
            raise ValueError(
                f"Unknown cover template {tpl!r}. Use 'auto', 'S01'..'S20', or one of: "
                + ", ".join(STYLE_REGISTRY.keys())
            )
    img = STYLE_REGISTRY[chosen](cfg)
    return chosen, img
