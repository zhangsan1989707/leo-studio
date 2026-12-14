#!/opt/homebrew/bin/python3.13
"""Generate 10 distinct viral short-video cover style samples (1080x1440, 3:4)
plus high-resolution comparison sheets for user review & selection.

All fonts are 100% free commercial fonts bundled in scripts/cover/fonts/:
  - YouSheBiaoTiHei.ttf (优设标题黑)
  - AlibabaPuHuiTi-Heavy.ttf (阿里巴巴普惠体 3.0 Heavy)
  - SmileySans.ttf (得意黑)
"""

from __future__ import annotations

import math
import os
from pathlib import Path
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
FONTS_DIR = ROOT / "scripts/cover/fonts"
OUT_DIR = ROOT / "scripts/cover/style_gallery"
OUT_DIR.mkdir(parents=True, exist_ok=True)

FONT_HEAD = str(FONTS_DIR / "YouSheBiaoTiHei.ttf")
FONT_BODY = str(FONTS_DIR / "AlibabaPuHuiTi-Heavy.ttf")
FONT_SMILEY = str(FONTS_DIR / "SmileySans.ttf")

W, H = 1080, 1440


def F(size: int, kind: str = "head") -> ImageFont.FreeTypeFont:
    path = {"head": FONT_HEAD, "body": FONT_BODY, "smiley": FONT_SMILEY}[kind]
    return ImageFont.truetype(path, size)


def fit_font(draw: ImageDraw.ImageDraw, text: str, start_sz: int, kind: str, max_w: int, min_sz: int = 28, stroke: int = 0):
    sz = start_sz
    while sz > min_sz:
        fn = F(sz, kind)
        bb = draw.textbbox((0, 0), text, font=fn, stroke_width=stroke)
        if bb[2] - bb[0] <= max_w:
            return fn
        sz -= 4
    return F(min_sz, kind)


def load_cover_crop(rel_path: str, tw: int, th: int, fx: float = 0.5, fy: float = 0.4) -> Image.Image:
    p = ROOT / rel_path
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
    d = radius * 2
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


def paste_with_shadow(canvas: Image.Image, fg_rgba: Image.Image, pos: tuple[int, int], blur: int = 24, offset=(0, 16), alpha: int = 90):
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sh_alpha = fg_rgba.split()[3].point(lambda v: int(v * (alpha / 255.0)))
    sh_fill = Image.new("RGBA", fg_rgba.size, (10, 14, 24, 255))
    sh_fill.putalpha(sh_alpha)
    sh.paste(sh_fill, (pos[0] + offset[0], pos[1] + offset[1]))
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    canvas.alpha_composite(sh)
    canvas.alpha_composite(fg_rgba, pos)


def draw_shadow_text(canvas: Image.Image, pos, text, font, fill, anchor="la", stroke_w=0, stroke_fill=(0, 0, 0, 255), blur=12, offset=(0, 6), sh_alpha=170):
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.text((pos[0] + offset[0], pos[1] + offset[1]), text, font=font, fill=(0, 0, 0, sh_alpha), anchor=anchor, stroke_width=stroke_w, stroke_fill=(0, 0, 0, sh_alpha))
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    canvas.alpha_composite(sh)
    d = ImageDraw.Draw(canvas)
    d.text(pos, text, font=font, fill=fill, anchor=anchor, stroke_width=stroke_w, stroke_fill=stroke_fill)


# ---------------------------------------------------------------------------
# S01: 杂志大刊·高定大片风 (Editorial Magazine)
# ---------------------------------------------------------------------------
def style_01_editorial() -> Image.Image:
    photo = load_cover_crop("public/episodes/steve-jobs-8-quotes/images/jobs_apple_keynote.jpg", W, H, fx=0.52, fy=0.22)
    photo = ImageEnhance.Contrast(photo).enhance(1.12)
    photo = ImageEnhance.Color(photo).enhance(0.82)
    base = photo.convert("RGBA")
    # Rich bottom dark editorial fade + slight top vignette
    base.alpha_composite(v_grad_rgba((W, H), 0, 250, (8, 8, 12), 155, 0))
    base.alpha_composite(v_grad_rgba((W, H), 640, 1220, (8, 8, 12), 0, 248))

    d = ImageDraw.Draw(base)
    gold = (229, 193, 120, 255)
    ivory = (248, 246, 240, 255)

    # Top editorial masthead
    d.line([(68, 120), (W - 68, 120)], fill=(229, 193, 120, 160), width=2)
    d.text((68, 72), "人物深度 · 经典原声", font=F(34, "body"), fill=gold)
    d.text((W - 68, 72), "NO. 08", font=F(34, "body"), fill=(255, 255, 255, 200), anchor="ra")

    # Left-aligned magazine headline block
    d.rectangle([68, 825, 190, 833], fill=gold)
    d.text((68, 855), "乔布斯生前最狠的 8 句话", font=F(42, "body"), fill=gold)
    draw_shadow_text(base, (68, 920), "别为别人", F(152, "head"), ivory, anchor="la", blur=16, sh_alpha=190)
    draw_shadow_text(base, (68, 1085), "活这一辈子", F(152, "head"), gold, anchor="la", blur=16, sh_alpha=190)

    d = ImageDraw.Draw(base)
    d.line([(68, 1278), (W - 68, 1278)], fill=(255, 255, 255, 70), width=2)
    d.text((68, 1304), "15 年后再听，依然字字扎心  ·  建议收藏反复看", font=F(34, "body"), fill=(215, 215, 222, 235))
    return base.convert("RGB")


# ---------------------------------------------------------------------------
# S02: 奶油手账·清透干货卡风 (Cream Highlighter Note)
# ---------------------------------------------------------------------------
def style_02_cream_note() -> Image.Image:
    base = Image.new("RGBA", (W, H), (250, 246, 238, 255))
    d = ImageDraw.Draw(base)
    # Subtle notebook dot/grid pattern
    for x in range(48, W, 48):
        d.line([(x, 0), (x, H)], fill=(235, 229, 216, 150), width=1)
    for y in range(48, H, 48):
        d.line([(0, y), (W, y)], fill=(235, 229, 216, 150), width=1)

    # Top pill tag
    d.rounded_rectangle([72, 110, 392, 174], radius=32, fill=(26, 28, 34, 255))
    d.text((232, 142), "效率神器 · 亲测好用", font=F(30, "body"), fill=(255, 230, 80, 255), anchor="mm")

    # Highlighter brush bars behind headline
    d.rounded_rectangle([68, 290, 920, 380], radius=14, fill=(255, 232, 82, 235))
    d.rounded_rectangle([68, 455, 760, 540], radius=14, fill=(167, 243, 208, 235))

    d.text((76, 212), "免费平替 Notion", font=F(124, "head"), fill=(22, 24, 30, 255))
    d.text((76, 378), "全开源还能本地存", font=F(112, "head"), fill=(22, 24, 30, 255))

    # Crisp product card with soft shadow
    card = Image.new("RGBA", (936, 560), (255, 255, 255, 255))
    shot = load_cover_crop("public/episodes/appflowy-notion-alt/images/ui_demo.jpg", 900, 524, fx=0.5, fy=0.35)
    card.paste(rounded_image(shot, 22), (18, 18))
    card = rounded_image(card, 32)
    paste_with_shadow(base, card, (72, 596), blur=28, offset=(0, 18), alpha=55)

    # Bottom 3 colorful pill takeaways
    d = ImageDraw.Draw(base)
    pills = [
        ("0 元白嫖", (254, 243, 199, 255), (180, 83, 9, 255)),
        ("离线可用", (209, 250, 229, 255), (6, 95, 70, 255)),
        ("跨端同步", (224, 231, 255, 255), (55, 48, 163, 255)),
    ]
    px = 72
    for label, bg, fg in pills:
        bw = 290
        d.rounded_rectangle([px, 1218, px + bw, 1300], radius=41, fill=bg, outline=(22, 24, 30, 40), width=2)
        d.text((px + bw // 2, 1259), label, font=F(38, "body"), fill=fg, anchor="mm")
        px += bw + 33
    return base.convert("RGB")


# ---------------------------------------------------------------------------
# S03: 突发红黑·硬核快讯风 (Breaking News Alert)
# ---------------------------------------------------------------------------
def style_03_breaking() -> Image.Image:
    base = Image.new("RGBA", (W, H), (10, 10, 14, 255))
    photo = load_cover_crop("public/episodes/huang-third-hearing-1dollar/images/hearing_reuters.jpg", W, 820, fx=0.5, fy=0.35)
    photo = ImageEnhance.Contrast(photo).enhance(1.16)
    photo = ImageEnhance.Color(photo).enhance(0.92).convert("RGBA")
    photo.alpha_composite(v_grad_rgba((W, 820), 560, 820, (10, 10, 14), 0, 255))
    base.paste(photo, (0, 112))

    d = ImageDraw.Draw(base)
    # Top breaking bar
    d.rectangle([0, 0, W, 102], fill=(205, 18, 46, 255))
    d.rectangle([0, 102, W, 112], fill=(250, 204, 21, 255))
    d.text((W // 2, 51), "突发快讯  |  10 天 3 场听证累计 15 小时", font=F(36, "body"), fill=(255, 255, 255, 255), anchor="mm")

    draw_shadow_text(base, (W // 2, 835), "老黄彻底认栽！", F(144, "head"), (255, 255, 255, 255), anchor="ma", stroke_w=8)

    d = ImageDraw.Draw(base)
    h2 = "英伟达改写芯片规则"
    f2 = F(94, "body")
    bb = d.textbbox((0, 0), h2, font=f2)
    tw = bb[2] - bb[0]
    bx0 = (W - (tw + 84)) // 2
    d.rounded_rectangle([bx0, 1030, bx0 + tw + 84, 1178], radius=20, fill=(215, 22, 52, 255))
    draw_shadow_text(base, (W // 2, 1104), h2, f2, (254, 240, 138, 255), anchor="mm", stroke_w=4, blur=6, offset=(0, 3))

    d = ImageDraw.Draw(base)
    d.text((W // 2, 1265), "年薪 1 美元 · 弃 1.89 亿股权 · 海外保留永久产权", font=F(35, "body"), fill=(226, 232, 240, 255), anchor="mm")
    return base.convert("RGB")


# ---------------------------------------------------------------------------
# S04: 斜切红蓝·极限对决风 (Diagonal Split VS)
# ---------------------------------------------------------------------------
def style_04_diagonal_vs() -> Image.Image:
    base = Image.new("RGBA", (W, H), (10, 12, 18, 255))
    # Left cyan-teal polygon & right flame-orange polygon
    d = ImageDraw.Draw(base)
    # Split line from (640, 0) to (440, 1440)
    d.polygon([(0, 0), (650, 0), (430, H), (0, H)], fill=(8, 48, 62, 255))
    d.polygon([(650, 0), (W, 0), (W, H), (430, H)], fill=(82, 20, 22, 255))

    base.alpha_composite(radial_glow((W, H), (220, 420), 420, (0, 229, 212), 80))
    base.alpha_composite(radial_glow((W, H), (860, 420), 420, (255, 92, 48), 85))

    # Two tilted/framed cards
    left_shot = load_cover_crop("public/episodes/mymusic-player/images/ui-player.png", 430, 420, fx=0.5, fy=0.4)
    right_shot = load_cover_crop("public/episodes/browser-use-ai-web/images/benchmark_dark.png", 430, 420, fx=0.5, fy=0.5)
    paste_with_shadow(base, rounded_image(left_shot, 24), (56, 330), blur=22, alpha=130)
    paste_with_shadow(base, rounded_image(right_shot, 24), (594, 330), blur=22, alpha=130)

    # Diagonal bright divider line
    d = ImageDraw.Draw(base)
    d.line([(650, 0), (430, H)], fill=(255, 255, 255, 240), width=10)

    # Center VS badge
    cx, cy = 540, 540
    d.ellipse([cx - 92, cy - 92, cx + 92, cy + 92], fill=(235, 38, 48, 255), outline=(255, 255, 255, 255), width=10)
    d.text((cx, cy - 4), "VS", font=F(96, "head"), fill=(255, 255, 255, 255), anchor="mm")

    # Top labels
    draw_shadow_text(base, (270, 120), "免费开源", F(92, "head"), (0, 245, 220, 255), anchor="ma", stroke_w=6)
    draw_shadow_text(base, (270, 228), "0 元无广告", F(42, "body"), (255, 255, 255, 255), anchor="ma")
    draw_shadow_text(base, (810, 120), "付费会员", F(92, "head"), (255, 200, 90, 255), anchor="ma", stroke_w=6)
    draw_shadow_text(base, (810, 228), "月付 30+", F(42, "body"), (255, 220, 210, 255), anchor="ma")

    # Bottom punch banner
    base.alpha_composite(v_grad_rgba((W, H), 760, 1040, (8, 10, 16), 0, 242))
    draw_shadow_text(base, (W // 2, 920), "实测吊打收费版", F(124, "head"), (255, 220, 40, 255), anchor="ma", stroke_w=8)
    draw_shadow_text(base, (W // 2, 1085), "同任务跑完，差距太离谱", F(56, "body"), (255, 255, 255, 255), anchor="ma", stroke_w=4)

    d = ImageDraw.Draw(base)
    d.rounded_rectangle([260, 1215, 820, 1308], radius=46, fill=(255, 220, 40, 255))
    d.text((W // 2, 1261), "硬核横评 · 建议先收藏", font=F(42, "body"), fill=(14, 14, 18, 255), anchor="mm")
    return base.convert("RGB")


# ---------------------------------------------------------------------------
# S05: 巨型数字·数据震撼风 (Giant Number Science)
# ---------------------------------------------------------------------------
def style_05_big_number() -> Image.Image:
    base = Image.new("RGBA", (W, H), (8, 14, 28, 255))
    # Subtle scientific grid
    d = ImageDraw.Draw(base)
    for x in range(0, W, 60):
        d.line([(x, 0), (x, H)], fill=(38, 65, 110, 55), width=1)
    for y in range(0, H, 60):
        d.line([(0, y), (W, y)], fill=(38, 65, 110, 55), width=1)

    base.alpha_composite(radial_glow((W, H), (540, 480), 520, (14, 165, 233), 120))
    base.alpha_composite(radial_glow((W, H), (820, 260), 320, (99, 102, 241), 85))

    # Top-left science badge
    d = ImageDraw.Draw(base)
    d.rounded_rectangle([68, 104, 340, 168], radius=32, fill=(14, 165, 233, 45), outline=(56, 189, 248, 220), width=3)
    d.text((204, 136), "好奇科普 · 数据", font=F(32, "body"), fill=(125, 211, 252, 255), anchor="mm")

    # Giant hero number
    draw_shadow_text(base, (W // 2, 195), "250%", F(320, "head"), (56, 189, 248, 255), anchor="ma", stroke_w=0, blur=30, offset=(0, 12), sh_alpha=150)

    # Embedded vivid visual strip
    shot = load_cover_crop("public/episodes/cold-shower-dopamine/images/water_cold.jpg", 944, 390, fx=0.5, fy=0.45)
    shot = ImageEnhance.Contrast(shot).enhance(1.15)
    card = rounded_image(shot, 28)
    paste_with_shadow(base, card, (68, 565), blur=26, alpha=150)

    # Highlighted conclusion
    draw_shadow_text(base, (W // 2, 1005), "冷水冲 2 分钟", F(118, "head"), (255, 255, 255, 255), anchor="ma", stroke_w=6)
    draw_shadow_text(base, (W // 2, 1150), "多巴胺暴涨 3 小时", F(96, "head"), (255, 216, 48, 255), anchor="ma", stroke_w=6)

    d = ImageDraw.Draw(base)
    d.text((W // 2, 1300), "比刷短视频更上头，且不透支大脑基线", font=F(36, "body"), fill=(186, 210, 236, 240), anchor="mm")
    return base.convert("RGB")


# ---------------------------------------------------------------------------
# S06: 极简白底·Bento 科技卡片风 (Apple Clean Bento)
# ---------------------------------------------------------------------------
def style_06_apple_bento() -> Image.Image:
    base = Image.new("RGBA", (W, H), (242, 244, 248, 255))
    d = ImageDraw.Draw(base)

    # Subtle top kicker
    d.text((72, 112), "GITHUB  TRENDING  ·  今日必看", font=F(30, "body"), fill=(99, 110, 128, 255))

    # Crisp black + Apple blue headline
    d.text((72, 174), "全平台免费", font=F(132, "head"), fill=(18, 22, 30, 255))
    d.text((72, 326), "开源音乐神器", font=F(132, "head"), fill=(0, 113, 227, 255))

    # Main Bento card (product UI)
    hero_card = Image.new("RGBA", (936, 510), (255, 255, 255, 255))
    shot = load_cover_crop("public/episodes/mymusic-player/images/showcase_devices.png", 904, 478, fx=0.5, fy=0.5)
    hero_card.paste(rounded_image(shot, 24), (16, 16))
    hero_card = rounded_image(hero_card, 34)
    paste_with_shadow(base, hero_card, (72, 504), blur=26, offset=(0, 14), alpha=42)

    # Bottom 2 Bento metric tiles
    tile_l = Image.new("RGBA", (452, 260), (255, 255, 255, 255))
    dl = ImageDraw.Draw(tile_l)
    dl.text((38, 36), "星标热度", font=F(32, "body"), fill=(110, 118, 134, 255))
    dl.text((38, 92), "48.2K+", font=F(86, "head"), fill=(18, 22, 30, 255))
    dl.text((38, 198), "永久免费无广告", font=F(32, "body"), fill=(0, 113, 227, 255))
    paste_with_shadow(base, rounded_image(tile_l, 32), (72, 1048), blur=22, offset=(0, 12), alpha=36)

    tile_r = Image.new("RGBA", (452, 260), (18, 22, 32, 255))
    dr = ImageDraw.Draw(tile_r)
    dr.text((38, 36), "支持平台", font=F(32, "body"), fill=(148, 163, 184, 255))
    dr.text((38, 92), "全端覆盖", font=F(76, "head"), fill=(255, 255, 255, 255))
    dr.text((38, 198), "Win / Mac / 手机 / TV", font=F(30, "body"), fill=(56, 189, 248, 255))
    paste_with_shadow(base, rounded_image(tile_r, 32), (556, 1048), blur=22, offset=(0, 12), alpha=50)
    return base.convert("RGB")


# ---------------------------------------------------------------------------
# S07: 电影宽银幕·暗夜情绪风 (Cinematic Letterbox)
# ---------------------------------------------------------------------------
def style_07_cinematic() -> Image.Image:
    base = Image.new("RGBA", (W, H), (6, 7, 10, 255))
    # Widescreen photo band in middle
    photo = load_cover_crop("public/episodes/midnight-wakeup-trap/images/sleep_hero.jpg", W, 680, fx=0.5, fy=0.45)
    photo = ImageEnhance.Contrast(photo).enhance(1.14)
    photo = ImageEnhance.Color(photo).enhance(0.88).convert("RGBA")
    # Soft top & bottom fade into black cinema bars
    photo.alpha_composite(v_grad_rgba((W, 680), 0, 120, (6, 7, 10), 235, 0))
    photo.alpha_composite(v_grad_rgba((W, 680), 520, 680, (6, 7, 10), 0, 245))
    base.paste(photo, (0, 270))

    # Subtle warm gold glow behind bottom title
    base.alpha_composite(radial_glow((W, H), (540, 1060), 420, (217, 165, 76), 46))

    d = ImageDraw.Draw(base)
    warm_gold = (240, 206, 138, 255)
    soft_white = (242, 240, 236, 255)

    # Top cinema bar minimal label
    d.text((W // 2, 145), "·  深 夜 心 理 观 察  ·", font=F(34, "body"), fill=(180, 166, 140, 220), anchor="mm")
    d.line([(360, 198), (720, 198)], fill=(217, 165, 76, 110), width=2)

    # Cinematic title in lower bar
    draw_shadow_text(base, (W // 2, 955), "为什么总在凌晨", F(116, "head"), soft_white, anchor="ma", blur=14)
    draw_shadow_text(base, (W // 2, 1098), "三点突然醒来？", F(116, "head"), warm_gold, anchor="ma", blur=14)

    d = ImageDraw.Draw(base)
    d.text((W // 2, 1272), "不是失眠，是大脑正在偷偷替你报警", font=F(38, "body"), fill=(195, 192, 188, 230), anchor="mm")
    return base.convert("RGB")


# ---------------------------------------------------------------------------
# S08: 酸性荧光·街头潮酷风 (Acid Cyber Sticker)
# ---------------------------------------------------------------------------
def style_08_acid_cyber() -> Image.Image:
    base = Image.new("RGBA", (W, H), (14, 15, 18, 255))
    acid = (204, 255, 0, 255)
    hot_pink = (255, 45, 120, 255)
    d = ImageDraw.Draw(base)

    # Subtle diagonal stripe top-right accent
    for i in range(-200, 1400, 44):
        d.line([(i, 0), (i + 120, 120)], fill=(204, 255, 0, 28), width=14)

    # Tilted neon sticker badge
    sticker = Image.new("RGBA", (420, 110), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sticker)
    sd.rounded_rectangle([10, 10, 410, 100], radius=16, fill=acid, outline=(0, 0, 0, 255), width=5)
    sd.text((210, 55), "AI 黑科技 · 亲测封神", font=F(36, "body"), fill=(12, 12, 14, 255), anchor="mm")
    sticker = sticker.rotate(3.5, resample=Image.Resampling.BICUBIC, expand=True)
    base.alpha_composite(sticker, (62, 108))

    # Big SmileySans headline
    draw_shadow_text(base, (72, 240), "电脑装上它", F(164, "smiley"), (255, 255, 255, 255), anchor="la", stroke_w=6)
    draw_shadow_text(base, (72, 415), "直接替你干活!", F(156, "smiley"), acid, anchor="la", stroke_w=6)

    # Retro bold-bordered app window frame
    win_box = [72, 610, 1008, 1170]
    d = ImageDraw.Draw(base)
    # Hard offset shadow
    d.rounded_rectangle([win_box[0] + 16, win_box[1] + 16, win_box[2] + 16, win_box[3] + 16], radius=24, fill=acid)
    d.rounded_rectangle(win_box, radius=24, fill=(24, 26, 32, 255), outline=(255, 255, 255, 255), width=5)
    # Window dots
    for idx, col in enumerate([(255, 95, 86, 255), (255, 189, 46, 255), (39, 201, 63, 255)]):
        d.ellipse([104 + idx * 38, 636, 126 + idx * 38, 658], fill=col)
    d.line([(72, 682), (1008, 682)], fill=(255, 255, 255, 80), width=2)

    shot = load_cover_crop("public/episodes/hypit-viral-cloner/images/hypit_demo.png", 904, 456, fx=0.5, fy=0.4)
    base.paste(rounded_image(shot, 14), (88, 698), rounded_image(shot, 14))

    # Bottom hot tag bar
    d = ImageDraw.Draw(base)
    d.rounded_rectangle([72, 1234, 1008, 1326], radius=18, fill=hot_pink)
    d.text((W // 2, 1280), "自动点网页 / 填表单 / 抓数据 · 开源免费", font=F(40, "body"), fill=(255, 255, 255, 255), anchor="mm")
    return base.convert("RGB")


# ---------------------------------------------------------------------------
# S09: 复古头版·深度揭秘风 (Vintage Newspaper Front Page)
# ---------------------------------------------------------------------------
def style_09_newspaper() -> Image.Image:
    paper = (242, 234, 217, 255)
    ink = (26, 24, 22, 255)
    crimson = (186, 28, 34, 255)
    base = Image.new("RGBA", (W, H), paper)

    # Subtle paper grain
    rng = np.random.default_rng(42)
    noise = rng.integers(-8, 9, (H, W, 1), dtype=np.int16)
    arr = np.asarray(base, dtype=np.int16)
    arr[:, :, :3] = np.clip(arr[:, :, :3] + noise, 0, 255)
    base = Image.fromarray(arr.astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(base)

    # Classic newspaper masthead
    d.rectangle([64, 96, W - 64, 106], fill=ink)
    d.line([(64, 114), (W - 64, 114)], fill=ink, width=3)
    d.text((W // 2, 152), "深 度 档 案  ·  反 常 识 真 相", font=F(40, "body"), fill=ink, anchor="mm")
    d.line([(64, 192), (W - 64, 192)], fill=ink, width=3)
    d.rectangle([64, 200, W - 64, 206], fill=ink)

    # Headline
    d.text((W // 2, 240), "千万别信这个常识", font=F(112, "head"), fill=ink, anchor="ma")
    d.text((W // 2, 376), "骗了整整两代人", font=F(112, "head"), fill=crimson, anchor="ma")

    # Framed high-contrast photo
    photo = load_cover_crop("public/episodes/cold-shower-dopamine/images/dopamine_hero.jpg", 940, 540, fx=0.5, fy=0.4)
    photo = ImageEnhance.Color(photo).enhance(0.55)
    photo = ImageEnhance.Contrast(photo).enhance(1.22)
    d.rectangle([64, 526, W - 64, 1078], fill=ink)
    base.paste(photo, (70, 532))

    # Tilted red stamp ("真相揭秘")
    stamp = Image.new("RGBA", (300, 120), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stamp)
    sd.rounded_rectangle([8, 8, 292, 112], radius=14, outline=crimson, width=8)
    sd.rounded_rectangle([18, 18, 282, 102], radius=8, outline=crimson, width=3)
    sd.text((150, 60), "真相揭秘", font=F(56, "head"), fill=crimson, anchor="mm")
    stamp = stamp.rotate(-14, resample=Image.Resampling.BICUBIC, expand=True)
    base.alpha_composite(stamp, (690, 935))

    # Bottom lead summary
    d = ImageDraw.Draw(base)
    d.line([(64, 1126), (W - 64, 1126)], fill=ink, width=4)
    d.text((64, 1158), "【核心反转】你以为的放松，其实正在消耗精力", font=F(42, "body"), fill=ink)
    d.text((64, 1232), "60 秒讲透底层逻辑 · 看完彻底清醒", font=F(36, "body"), fill=(95, 86, 74, 255))
    d.rectangle([64, 1320, W - 64, 1330], fill=ink)
    return base.convert("RGB")


# ---------------------------------------------------------------------------
# S10: 极光渐变·毛玻璃清单风 (Aurora Glass Checklist)
# ---------------------------------------------------------------------------
def style_10_aurora_checklist() -> Image.Image:
    base = Image.new("RGBA", (W, H), (14, 18, 36, 255))
    base.alpha_composite(radial_glow((W, H), (220, 220), 620, (56, 189, 248), 140))
    base.alpha_composite(radial_glow((W, H), (880, 380), 580, (168, 85, 247), 130))
    base.alpha_composite(radial_glow((W, H), (540, 1220), 600, (16, 185, 129), 110))

    pill_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pill_ov)
    pd.rounded_rectangle([72, 102, 424, 168], radius=33, fill=(18, 24, 46, 185), outline=(103, 232, 249, 220), width=3)
    pd.text((248, 135), "避坑清单 · 建议收藏", font=F(32, "body"), fill=(165, 243, 252, 255), anchor="mm")
    base.alpha_composite(pill_ov)

    draw_shadow_text(base, (72, 206), "AI 提效必装", F(136, "head"), (255, 255, 255, 255), anchor="la", blur=16)
    draw_shadow_text(base, (72, 362), "3 个免费神器", F(136, "head"), (103, 232, 249, 255), anchor="la", blur=16)

    # Frosted glass card
    card = Image.new("RGBA", (936, 650), (255, 255, 255, 22))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle([0, 0, 935, 649], radius=36, fill=(18, 24, 46, 175), outline=(255, 255, 255, 72), width=3)

    items = [
        ("01", "自动整理会议纪要", "离线转文字，0 会员费", (56, 189, 248, 255)),
        ("02", "一键替换付费 PPT", "输入大纲 30 秒出整套", (192, 132, 252, 255)),
        ("03", "全网去水印下载器", "无广告不限速，开源可用", (52, 211, 153, 255)),
    ]
    for idx, (num, title, desc, accent) in enumerate(items):
        y = 58 + idx * 195
        cd.rounded_rectangle([42, y + 6, 148, y + 112], radius=26, fill=accent)
        cd.text((95, y + 59), num, font=F(56, "head"), fill=(10, 14, 24, 255), anchor="mm")
        cd.text((184, y + 6), title, font=F(56, "body"), fill=(255, 255, 255, 255))
        cd.text((184, y + 78), desc, font=F(34, "body"), fill=(190, 204, 224, 235))
        if idx < 2:
            cd.line([(42, y + 156), (894, y + 156)], fill=(255, 255, 255, 34), width=2)

    paste_with_shadow(base, rounded_image(card, 36), (72, 545), blur=28, alpha=110)

    # Bottom CTA pill
    d = ImageDraw.Draw(base)
    d.rounded_rectangle([72, 1244, 1008, 1334], radius=45, fill=(255, 255, 255, 245))
    d.text((W // 2, 1289), "全开源免费 · 评论区领整理清单", font=F(42, "body"), fill=(14, 18, 36, 255), anchor="mm")
    return base.convert("RGB")


STYLES = [
    ("S01_editorial_magazine", "01 杂志大刊·高定大片", "人物金句 / 传记 / 商业深度", style_01_editorial),
    ("S02_cream_note", "02 奶油手账·荧光干货", "效率神器 / 干货盘点 / 学习", style_02_cream_note),
    ("S03_breaking_alert", "03 突发红黑·硬核快讯", "实时新闻 / 财经 / 行业大事件", style_03_breaking),
    ("S04_diagonal_vs", "04 斜切红蓝·极限对决", "工具横评 / 免费VS收费 / 辟谣", style_04_diagonal_vs),
    ("S05_big_number", "05 巨型数字·数据震撼", "好奇科普 / 数据揭秘 / 认知", style_05_big_number),
    ("S06_apple_bento", "06 极简白底·Bento卡片", "AI工具 / 开源神器 / 软件测评", style_06_apple_bento),
    ("S07_cinematic", "07 电影宽银幕·暗夜情绪", "人性心理 / 情感治愈 / 视觉散文", style_07_cinematic),
    ("S08_acid_cyber", "08 酸性荧光·街头潮酷", "AI黑科技 / 年轻向工具 / 外挂", style_08_acid_cyber),
    ("S09_newspaper", "09 复古头版·深度揭秘", "历史科普 / 商业内幕 / 反常识", style_09_newspaper),
    ("S10_aurora_checklist", "10 极光毛玻璃·清单痛点", "合集盘点 / N个技巧 / 避坑指南", style_10_aurora_checklist),
]


def build_contact_sheet(items, out_path: Path, cols: int = 5, thumb_w: int = 480, thumb_h: int = 640):
    rows = math.ceil(len(items) / cols)
    pad = 36
    label_h = 96
    header_h = 110
    sheet_w = pad + cols * (thumb_w + pad)
    sheet_h = header_h + pad + rows * (thumb_h + label_h + pad)

    sheet = Image.new("RGB", (sheet_w, sheet_h), (18, 20, 26))
    d = ImageDraw.Draw(sheet)
    d.text((pad, 34), "视频封面风格库 · 10 款热门版型样板（确认后接入按题材随机引擎）", font=F(44, "body"), fill=(255, 255, 255))

    for idx, (slug, title, genres, img) in enumerate(items):
        r, c = divmod(idx, cols)
        x = pad + c * (thumb_w + pad)
        y = header_h + pad + r * (thumb_h + label_h + pad)
        th = img.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        # Subtle white border
        d.rounded_rectangle([x - 3, y - 3, x + thumb_w + 3, y + thumb_h + 3], radius=16, outline=(70, 78, 96), width=3)
        sheet.paste(th, (x, y))
        d.text((x, y + thumb_h + 14), title, font=F(30, "body"), fill=(255, 224, 96))
        d.text((x, y + thumb_h + 56), f"适配：{genres}", font=F(22, "body"), fill=(180, 190, 206))

    sheet.save(out_path, "PNG", optimize=True)


def main():
    rendered = []
    for slug, title, genres, fn in STYLES:
        img = fn()
        p = OUT_DIR / f"{slug}.png"
        img.save(p, "PNG", optimize=True)
        rendered.append((slug, title, genres, img))
        print("OK", p.name)

    build_contact_sheet(rendered, OUT_DIR / "gallery_overview_10styles.png", cols=5, thumb_w=460, thumb_h=613)
    build_contact_sheet(rendered[:5], OUT_DIR / "gallery_part1_S01_S05.png", cols=5, thumb_w=480, thumb_h=640)
    build_contact_sheet(rendered[5:], OUT_DIR / "gallery_part2_S06_S10.png", cols=5, thumb_w=480, thumb_h=640)
    print("DONE gallery generated in", OUT_DIR)


if __name__ == "__main__":
    main()
