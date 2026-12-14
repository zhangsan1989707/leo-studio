#!/opt/homebrew/bin/python3.13
"""Generate 10 additional viral short-video cover styles (S11-S20, 1080x1440, 3:4)."""

from __future__ import annotations

import math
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


# S11: 抖音大字报·白底黑红暴击风
def style_11_big_char_poster() -> Image.Image:
    base = Image.new("RGBA", (W, H), (252, 252, 250, 255))
    d = ImageDraw.Draw(base)
    ink = (18, 20, 24, 255)
    red = (225, 29, 45, 255)
    yellow = (255, 224, 52, 255)

    d.rectangle([42, 72, W - 42, H - 72], outline=ink, width=8)
    d.rectangle([42, 72, W - 42, 178], fill=ink)
    d.text((W // 2, 125), "说 句 大 实 话  ·  建 议 存 下 来", font=F(42, "body"), fill=yellow, anchor="mm")

    d.text((W // 2, 250), "为什么越努力", font=F(146, "head"), fill=ink, anchor="ma")
    d.rounded_rectangle([88, 438, W - 88, 622], radius=20, fill=red)
    d.text((W // 2, 530), "越容易陷入内耗？", font=F(120, "head"), fill=(255, 255, 255, 255), anchor="mm")

    d.text((W // 2, 690), "90% 的人", font=F(156, "head"), fill=red, anchor="ma")
    d.text((W // 2, 875), "其实输在第一步", font=F(126, "head"), fill=ink, anchor="ma")
    d.rounded_rectangle([150, 1020, W - 150, 1044], radius=12, fill=yellow)

    d.line([(90, 1105), (W - 90, 1105)], fill=(210, 212, 218, 255), width=3)
    d.text((W // 2, 1170), "不是你不够自律，是大脑的奖励机制被影响了", font=F(38, "body"), fill=(55, 60, 72, 255), anchor="mm")
    d.rounded_rectangle([240, 1235, W - 240, 1320], radius=42, fill=ink)
    d.text((W // 2, 1277), "60 秒彻底看懂底层逻辑", font=F(38, "body"), fill=(255, 255, 255, 255), anchor="mm")
    return base.convert("RGB")


# S12: 苹果备忘录·原生干货风
def style_12_ios_notes() -> Image.Image:
    base = Image.new("RGBA", (W, H), (255, 254, 249, 255))
    d = ImageDraw.Draw(base)
    ios_gold = (224, 165, 16, 255)
    ink = (28, 28, 30, 255)
    muted = (142, 142, 147, 255)

    d.text((76, 86), "‹  备忘录", font=F(44, "body"), fill=ios_gold)
    d.text((W - 76, 86), "完成", font=F(42, "body"), fill=ios_gold, anchor="ra")
    d.line([(0, 164), (W, 164)], fill=(232, 230, 224, 255), width=2)
    d.text((W // 2, 206), "今天 20:30  ·  私藏效率清单", font=F(30, "body"), fill=muted, anchor="mm")

    d.rounded_rectangle([72, 344, 910, 412], radius=12, fill=(255, 236, 138, 235))
    d.text((76, 266), "普通人用 AI 提效", font=F(118, "head"), fill=ink)
    d.text((76, 418), "最实用的 4 个免费工具", font=F(96, "head"), fill=(210, 38, 48, 255))
    d.line([(76, 560), (W - 76, 560)], fill=(235, 232, 224, 255), width=3)

    rows = [
        (True, "写方案 / 做 PPT：开源一键生成"),
        (True, "语音转文字：本地免费不限时长"),
        (True, "自动操作网页：AI 替你填表抓数"),
        (False, "全套免费地址放结尾，记得领"),
    ]
    y = 610
    for checked, txt in rows:
        if checked:
            d.ellipse([76, y + 6, 132, y + 62], fill=ios_gold)
            d.line([(92, y + 35), (103, y + 47), (120, y + 23)], fill=(255, 255, 255, 255), width=6)
        else:
            d.ellipse([76, y + 6, 132, y + 62], outline=ios_gold, width=5)
        d.text((160, y + 4), txt, font=F(48, "body"), fill=ink if checked else (210, 38, 48, 255))
        y += 148

    d.line([(0, 1245), (W, 1245)], fill=(232, 230, 224, 255), width=2)
    d.rounded_rectangle([76, 1278, W - 76, 1358], radius=20, fill=(248, 244, 232, 255))
    d.text((W // 2, 1318), "亲测全免费 · 零门槛上手 · 建议点赞收藏", font=F(36, "body"), fill=(115, 92, 24, 255), anchor="mm")
    return base.convert("RGB")


# S13: 撕纸拼贴·胶带手账风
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


def style_13_torn_paper() -> Image.Image:
    base = Image.new("RGBA", (W, H), (222, 206, 184, 255))
    rng = np.random.default_rng(13)
    noise = rng.integers(-9, 10, (H, W, 1), dtype=np.int16)
    arr = np.asarray(base, dtype=np.int16)
    arr[:, :, :3] = np.clip(arr[:, :, :3] + noise, 0, 255)
    base = Image.fromarray(arr.astype(np.uint8), "RGBA")

    photo = load_cover_crop("public/episodes/cold-shower-dopamine/images/calm_focus.jpg", 860, 560, fx=0.5, fy=0.4)
    torn = _make_torn_card(photo, border=26).rotate(-2.2, resample=Image.Resampling.BICUBIC, expand=True)
    paste_with_shadow(base, torn, (76, 480), blur=22, offset=(10, 16), alpha=75)

    tape = Image.new("RGBA", (220, 64), (245, 232, 178, 185))
    base.alpha_composite(tape.rotate(24, resample=Image.Resampling.BICUBIC, expand=True), (52, 468))
    base.alpha_composite(tape.rotate(-22, resample=Image.Resampling.BICUBIC, expand=True), (790, 448))

    note = Image.new("RGBA", (420, 96), (0, 0, 0, 0))
    nd = ImageDraw.Draw(note)
    nd.rectangle([0, 0, 420, 96], fill=(255, 224, 72, 255))
    nd.text((210, 48), "冷知识手账 · 必看", font=F(40, "body"), fill=(28, 24, 20, 255), anchor="mm")
    paste_with_shadow(base, note.rotate(2.2, resample=Image.Resampling.BICUBIC, expand=True), (68, 92), blur=12, offset=(4, 8), alpha=55)

    draw_shadow_text(base, (72, 215), "大脑最怕你做", F(124, "head"), (28, 24, 20, 255), anchor="la", blur=6, offset=(0, 3), sh_alpha=50)
    draw_shadow_text(base, (72, 352), "这 3 件小事！", F(124, "head"), (204, 34, 42, 255), anchor="la", blur=6, offset=(0, 3), sh_alpha=50)

    strip = Image.new("RGBA", (940, 180), (0, 0, 0, 0))
    sd = ImageDraw.Draw(strip)
    sd.rounded_rectangle([0, 0, 940, 180], radius=14, fill=(252, 250, 245, 255))
    sd.text((470, 62), "越刷手机越累的真正原因", font=F(56, "body"), fill=(28, 24, 20, 255), anchor="mm")
    sd.text((470, 130), "看完立刻找回深度专注力", font=F(36, "body"), fill=(180, 52, 42, 255), anchor="mm")
    paste_with_shadow(base, strip, (70, 1148), blur=18, offset=(0, 10), alpha=60)
    return base.convert("RGB")


# S14: 红黄吸睛·抖音爆款大字人像风
def style_14_red_yellow_viral() -> Image.Image:
    base = Image.new("RGBA", (W, H), (148, 14, 24, 255))
    base.alpha_composite(radial_glow((W, H), (540, 740), 680, (238, 42, 48), 210))
    base.alpha_composite(v_grad_rgba((W, H), 0, 320, (70, 6, 12), 140, 0))
    base.alpha_composite(v_grad_rgba((W, H), 960, 1440, (48, 4, 10), 0, 210))

    draw_shadow_text(base, (W // 2, 86), "别再盲目努力", F(144, "head"), (255, 232, 48, 255), anchor="ma", stroke_w=10, blur=16)
    draw_shadow_text(base, (W // 2, 252), "高手都在用这招", F(122, "head"), (255, 255, 255, 255), anchor="ma", stroke_w=8, blur=14)

    d = ImageDraw.Draw(base)
    cx, cy, rad = 540, 740, 316
    d.ellipse([cx - rad - 16, cy - rad - 16, cx + rad + 16, cy + rad + 16], fill=(255, 224, 48, 255))
    photo = load_cover_crop("public/episodes/steve-jobs-8-quotes/images/jobs_headshot_2010.jpg", rad * 2, rad * 2, fx=0.5, fy=0.25)
    photo = ImageEnhance.Contrast(photo).enhance(1.12)
    mask = Image.new("L", (rad * 2, rad * 2), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, rad * 2, rad * 2], fill=255)
    base.paste(photo, (cx - rad, cy - rad), mask)

    d = ImageDraw.Draw(base)
    d.rounded_rectangle([72, 1112, W - 72, 1246], radius=24, fill=(255, 224, 48, 255))
    d.text((W // 2, 1179), "1 分钟听懂顶级思维模型", font=F(68, "body"), fill=(22, 16, 14, 255), anchor="mm")
    d.text((W // 2, 1314), "强烈建议转发给身边正在迷茫的朋友", font=F(38, "body"), fill=(255, 236, 220, 240), anchor="mm")
    return base.convert("RGB")


# S15: 极客终端·命令行代码风
def style_15_mac_terminal() -> Image.Image:
    base = Image.new("RGBA", (W, H), (9, 13, 18, 255))
    base.alpha_composite(radial_glow((W, H), (540, 420), 560, (16, 185, 129), 65))
    green = (52, 211, 153, 255)
    cyan = (56, 189, 248, 255)
    d = ImageDraw.Draw(base)

    win = [56, 86, W - 56, H - 86]
    d.rounded_rectangle(win, radius=28, fill=(14, 19, 26, 255), outline=(52, 211, 153, 140), width=3)
    d.rounded_rectangle([56, 86, W - 56, 162], radius=28, fill=(24, 31, 42, 255))
    d.rectangle([56, 134, W - 56, 162], fill=(24, 31, 42, 255))
    for i, c in enumerate([(255, 95, 86, 255), (255, 189, 46, 255), (39, 201, 63, 255)]):
        d.ellipse([94 + i * 40, 112, 118 + i * 40, 136], fill=c)
    d.text((W // 2, 124), "open-tool-cli  —  zsh  —  80×24", font=F(28, "body"), fill=(148, 163, 184, 255), anchor="mm")

    d.text((96, 208), "$ start-ai-workflow --local --free", font=F(34, "body"), fill=green)
    d.text((96, 260), "[OK] 已开源  ·  0 会员费  ·  支持 Mac / Win", font=F(32, "body"), fill=(148, 163, 184, 255))

    draw_shadow_text(base, (96, 336), "一行命令", F(148, "head"), (255, 255, 255, 255), anchor="la", blur=14)
    draw_shadow_text(base, (96, 502), "替代万元软件", F(136, "head"), green, anchor="la", blur=18)

    shot = load_cover_crop("public/episodes/screenpipe-pc-memory/images/hero_dark.png", 888, 430, fx=0.5, fy=0.5)
    card = rounded_image(shot, 18)
    base.paste(card, (96, 686), card)

    d = ImageDraw.Draw(base)
    d.rounded_rectangle([96, 1160, 520, 1280], radius=18, fill=(22, 34, 44, 255), outline=(52, 211, 153, 150), width=2)
    d.text((308, 1220), "★ 35.8K 开源星标", font=F(42, "body"), fill=green, anchor="mm")
    d.rounded_rectangle([552, 1160, 984, 1280], radius=18, fill=(22, 34, 44, 255), outline=(56, 189, 248, 150), width=2)
    d.text((768, 1220), "本地离线 · 隐私安全", font=F(40, "body"), fill=cyan, anchor="mm")
    return base.convert("RGB")


# S16: 宝丽来拍立得·故事感相纸风
def style_16_polaroid() -> Image.Image:
    base = Image.new("RGBA", (W, H), (36, 46, 44, 255))
    base.alpha_composite(radial_glow((W, H), (540, 540), 620, (82, 112, 100), 110))
    d = ImageDraw.Draw(base)
    d.text((W // 2, 110), "生 活 观 察 胶 片  ·  VOL. 16", font=F(32, "body"), fill=(214, 224, 216, 220), anchor="mm")

    pol = Image.new("RGBA", (880, 1020), (252, 250, 246, 255))
    photo = load_cover_crop("public/episodes/midnight-wakeup-trap/images/room_quiet.jpg", 800, 720, fx=0.5, fy=0.45)
    photo = ImageEnhance.Color(photo).enhance(0.88)
    photo = ImageEnhance.Contrast(photo).enhance(1.08)
    pol.paste(photo, (40, 42))
    pd = ImageDraw.Draw(pol)
    pd.text((440, 822), "成年人最顶级的自律", font=F(74, "smiley"), fill=(30, 34, 36, 255), anchor="mm")
    pd.text((440, 920), "是学会放过消耗你的人", font=F(56, "smiley"), fill=(142, 86, 62, 255), anchor="mm")

    pol_rot = pol.rotate(-2.4, resample=Image.Resampling.BICUBIC, expand=True)
    paste_with_shadow(base, pol_rot, (78, 170), blur=28, offset=(8, 18), alpha=110)

    d = ImageDraw.Draw(base)
    d.text((W // 2, 1318), "安静看完这 50 秒 · 愿你今晚睡个好觉", font=F(36, "body"), fill=(224, 232, 226, 230), anchor="mm")
    return base.convert("RGB")


# S17: 系统弹窗·强提醒避坑风
def style_17_popup_warning() -> Image.Image:
    bg = load_cover_crop("public/episodes/appflowy-notion-alt/images/arch_bg.jpg", W, H, fx=0.5, fy=0.5)
    bg = bg.filter(ImageFilter.GaussianBlur(18))
    bg = ImageEnhance.Brightness(bg).enhance(0.35)
    base = bg.convert("RGBA")
    base.alpha_composite(radial_glow((W, H), (540, 680), 540, (239, 68, 68), 80))

    draw_shadow_text(base, (W // 2, 148), "千万别踩这个坑！", F(104, "head"), (255, 224, 60, 255), anchor="ma", stroke_w=6)

    card = Image.new("RGBA", (920, 760), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle([0, 0, 919, 759], radius=44, fill=(252, 252, 254, 248))

    cd.ellipse([396, 54, 524, 182], fill=(254, 226, 226, 255))
    cd.text((460, 118), "!", font=F(92, "head"), fill=(220, 38, 38, 255), anchor="mm")

    cd.text((460, 222), "系统重要提醒", font=F(44, "body"), fill=(100, 116, 139, 255), anchor="ma")
    cd.text((460, 302), "手机这 3 个开关", font=F(96, "head"), fill=(18, 22, 30, 255), anchor="ma")
    cd.text((460, 422), "不关隐私全漏", font=F(96, "head"), fill=(220, 38, 38, 255), anchor="ma")
    cd.text((460, 550), "90% 的人都不知道默认是开着的", font=F(38, "body"), fill=(71, 85, 105, 255), anchor="ma")

    cd.line([(0, 624), (920, 624)], fill=(226, 232, 240, 255), width=3)
    cd.line([(460, 624), (460, 760)], fill=(226, 232, 240, 255), width=3)
    cd.text((230, 692), "先收藏", font=F(46, "body"), fill=(100, 116, 139, 255), anchor="mm")
    cd.text((690, 692), "立刻关闭 →", font=F(46, "body"), fill=(220, 38, 38, 255), anchor="mm")

    paste_with_shadow(base, card, (80, 332), blur=36, offset=(0, 22), alpha=150)

    d = ImageDraw.Draw(base)
    d.text((W // 2, 1218), "30 秒手把手教你关掉 · 建议转给家人", font=F(40, "body"), fill=(240, 244, 248, 240), anchor="mm")
    return base.convert("RGB")


# S18: 视频号画框·横屏嵌竖屏剧场风
def style_18_video_frame() -> Image.Image:
    base = Image.new("RGBA", (W, H), (14, 18, 30, 255))
    base.alpha_composite(radial_glow((W, H), (540, 720), 660, (37, 99, 235), 95))
    gold = (242, 204, 112, 255)
    d = ImageDraw.Draw(base)

    d.rectangle([48, 68, W - 48, H - 68], outline=(242, 204, 112, 90), width=2)
    d.rounded_rectangle([350, 104, 730, 162], radius=29, fill=(242, 204, 112, 255))
    d.text((W // 2, 133), "深度科普 · 视觉剧场", font=F(34, "body"), fill=(16, 20, 32, 255), anchor="mm")
    draw_shadow_text(base, (W // 2, 198), "一滴眼泪放大千倍", F(114, "head"), (255, 255, 255, 255), anchor="ma", stroke_w=5)
    draw_shadow_text(base, (W // 2, 336), "三种情绪完全不同", F(96, "head"), gold, anchor="ma", stroke_w=4)

    frame_w, frame_h = 940, 528
    shot = load_cover_crop("public/episodes/cold-shower-dopamine/images/water_cold.jpg", frame_w, frame_h, fx=0.5, fy=0.5)
    d = ImageDraw.Draw(base)
    fx0, fy0 = (W - frame_w) // 2, 488
    d.rounded_rectangle([fx0 - 8, fy0 - 8, fx0 + frame_w + 8, fy0 + frame_h + 8], radius=28, fill=gold)
    base.paste(rounded_image(shot, 22), (fx0, fy0), rounded_image(shot, 22))

    d = ImageDraw.Draw(base)
    tags = ["显微镜实拍", "反常识真相", "60 秒看懂"]
    tx = 72
    for t in tags:
        bw = 290
        d.rounded_rectangle([tx, 1076, tx + bw, 1152], radius=38, fill=(26, 34, 54, 255), outline=(242, 204, 112, 165), width=2)
        d.text((tx + bw // 2, 1114), t, font=F(36, "body"), fill=(245, 245, 248, 255), anchor="mm")
        tx += bw + 33
    d.text((W // 2, 1246), "横屏大片专属竖版封面 · 主页排版极度整齐", font=F(34, "body"), fill=(180, 192, 214, 225), anchor="mm")
    return base.convert("RGB")


# S19: 书页金句·留白高级感风
def style_19_book_quote() -> Image.Image:
    base = Image.new("RGBA", (W, H), (247, 244, 237, 255))
    ink = (32, 30, 28, 255)
    accent = (168, 42, 36, 255)
    d = ImageDraw.Draw(base)

    d.line([(96, 110), (96, H - 110)], fill=(224, 218, 206, 255), width=3)
    d.rounded_rectangle([140, 126, 376, 186], radius=8, fill=accent)
    d.text((258, 156), "认知觉醒 · 金句", font=F(32, "body"), fill=(250, 248, 244, 255), anchor="mm")
    d.text((130, 215), "“", font=F(260, "head"), fill=(225, 218, 205, 255))

    d.text((146, 440), "真正拉开差距的", font=F(108, "head"), fill=ink)
    d.text((146, 588), "从来不是智商", font=F(108, "head"), fill=ink)
    d.text((146, 736), "而是情绪稳定", font=F(122, "head"), fill=accent)

    d.rectangle([146, 932, 286, 940], fill=ink)
    d.text((146, 982), "心理学研究：情绪内耗消耗的精力", font=F(42, "body"), fill=(86, 82, 76, 255))
    d.text((146, 1048), "比高强度脑力劳动还要高出 3 倍", font=F(42, "body"), fill=(86, 82, 76, 255))

    d.line([(146, 1218), (W - 96, 1218)], fill=(216, 210, 198, 255), width=2)
    d.text((146, 1254), "读懂人性底层规律  ·  转发给在意的人", font=F(34, "body"), fill=(138, 132, 122, 255))
    return base.convert("RGB")


# S20: 四宫格对比·多图盘点风
def style_20_quad_grid() -> Image.Image:
    base = Image.new("RGBA", (W, H), (14, 16, 22, 255))
    shots = [
        ("01 免费音乐", "public/episodes/mymusic-player/images/ui-player.png"),
        ("02 开源笔记", "public/episodes/appflowy-notion-alt/images/ui_demo.jpg"),
        ("03 AI 剪辑", "public/episodes/hypit-viral-cloner/images/hypit_demo.png"),
        ("04 电脑记忆", "public/episodes/screenpipe-pc-memory/images/hero_dark.png"),
    ]
    cw, ch = 486, 650
    positions = [(40, 48), (554, 48), (40, 742), (554, 742)]
    for (label, path), (x, y) in zip(shots, positions):
        im = load_cover_crop(path, cw, ch, fx=0.5, fy=0.4)
        im = ImageEnhance.Brightness(im).enhance(0.86)
        card = rounded_image(im, 28)
        base.paste(card, (x, y), card)
        bd = ImageDraw.Draw(base)
        by = y + 20 if y < 500 else y + ch - 82
        bd.rounded_rectangle([x + 20, by, x + 236, by + 60], radius=16, fill=(14, 16, 22, 230), outline=(255, 220, 48, 255), width=3)
        bd.text((x + 128, by + 30), label, font=F(34, "body"), fill=(255, 220, 48, 255), anchor="mm")

    banner = Image.new("RGBA", (980, 320), (0, 0, 0, 0))
    bd = ImageDraw.Draw(banner)
    bd.rounded_rectangle([0, 0, 979, 319], radius=34, fill=(14, 16, 24, 242), outline=(255, 220, 48, 255), width=6)
    bd.text((490, 96), "一口气扒 4 个", font=F(108, "head"), fill=(255, 255, 255, 255), anchor="mm")
    bd.text((490, 222), "永久免费开源神器", font=F(106, "head"), fill=(255, 220, 48, 255), anchor="mm")
    paste_with_shadow(base, banner, (50, 560), blur=30, offset=(0, 14), alpha=180)
    return base.convert("RGB")


EXTRA_STYLES = [
    ("S11_big_char_poster", "11 抖音大字报·白底暴击", "观点输出 / 认知痛点 / 避坑", style_11_big_char_poster),
    ("S12_ios_notes", "12 苹果备忘录·原生干货", "工具清单 / 教程 / 效率攻略", style_12_ios_notes),
    ("S13_torn_paper", "13 撕纸拼贴·胶带手账", "冷知识科普 / PLOG / 深度拆解", style_13_torn_paper),
    ("S14_red_yellow_viral", "14 红黄吸睛·爆款大字人像", "商业人物 / 思维模型 / 流量口播", style_14_red_yellow_viral),
    ("S15_mac_terminal", "15 极客终端·命令行代码", "GitHub开源 / AI神器 / 程序员", style_15_mac_terminal),
    ("S16_polaroid", "16 宝丽来拍立得·故事感", "情感治愈 / 生活观察 / 心理独白", style_16_polaroid),
    ("S17_popup_warning", "17 系统弹窗·强提醒避坑", "避坑提醒 / 隐私安全 / 90%不知道", style_17_popup_warning),
    ("S18_video_frame", "18 视频号画框·横嵌竖剧场", "横屏科普大片 / 视觉散文 / 主页统一", style_18_video_frame),
    ("S19_book_quote", "19 书页金句·留白高级感", "深度认知 / 心理学 / 哲学金句", style_19_book_quote),
    ("S20_quad_grid", "20 四宫格矩阵·多图盘点", "多工具合集 / 案例对比 / 盘点", style_20_quad_grid),
]


def build_contact_sheet(items, out_path: Path, title_text: str, cols: int = 5, thumb_w: int = 480, thumb_h: int = 640):
    rows = math.ceil(len(items) / cols)
    pad = 36
    label_h = 96
    header_h = 110
    sheet_w = pad + cols * (thumb_w + pad)
    sheet_h = header_h + pad + rows * (thumb_h + label_h + pad)

    sheet = Image.new("RGB", (sheet_w, sheet_h), (18, 20, 26))
    d = ImageDraw.Draw(sheet)
    d.text((pad, 34), title_text, font=F(44, "body"), fill=(255, 255, 255))

    for idx, (slug, title, genres, img) in enumerate(items):
        r, c = divmod(idx, cols)
        x = pad + c * (thumb_w + pad)
        y = header_h + pad + r * (thumb_h + label_h + pad)
        th = img.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        d.rounded_rectangle([x - 3, y - 3, x + thumb_w + 3, y + thumb_h + 3], radius=16, outline=(70, 78, 96), width=3)
        sheet.paste(th, (x, y))
        d.text((x, y + thumb_h + 14), title, font=F(30, "body"), fill=(255, 224, 96))
        d.text((x, y + thumb_h + 56), f"适配：{genres}", font=F(22, "body"), fill=(180, 190, 206))

    sheet.save(out_path, "PNG", optimize=True)


def main():
    rendered = []
    for slug, title, genres, fn in EXTRA_STYLES:
        img = fn()
        p = OUT_DIR / f"{slug}.png"
        img.save(p, "PNG", optimize=True)
        rendered.append((slug, title, genres, img))
        print("OK", p.name)

    build_contact_sheet(
        rendered[:5],
        OUT_DIR / "gallery_part3_S11_S15.png",
        "视频封面风格库（补充 11-15）· 全网热门高点击版型",
    )
    build_contact_sheet(
        rendered[5:],
        OUT_DIR / "gallery_part4_S16_S20.png",
        "视频封面风格库（补充 16-20）· 全网热门高点击版型",
    )
    print("DONE extra gallery S11-S20 generated in", OUT_DIR)


if __name__ == "__main__":
    main()
