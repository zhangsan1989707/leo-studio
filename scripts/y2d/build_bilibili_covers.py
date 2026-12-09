#!/usr/bin/env python3
"""
Bilibili (B站) 专属高点击封面生成器：同时输出 16:9 (1920x1080) 与 4:3 (1600x1200)。
遵循 B站推荐流规范：
1. 画面主体清晰露出（不把火柴人主角压在模糊字底下），形成「左图右字 (16:9)」与「上图下字 (4:3)」强视觉焦点；
2. 超大号高饱和亮黄标题党主字 (#FFE600 + 15px 粗黑外描边 + 重黑投影)，在 B站手机端双列小图里一眼炸出；
3. 严格避开 B站右下角视频时长角标遮挡区。
"""

import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from render_explainer import draw_outlined_text, find_chinese_font, fit_title_font

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_FULL = ROOT_DIR / "output" / "ancient_night_full_zh"
OUT_PUB = ROOT_DIR / "output" / "ancient_night_publish"


def make_starry_bg(w: int, h: int) -> Image.Image:
    """深邃午夜蓝黑渐变底 + 星点氛围。"""
    y = np.linspace(0, 1, h)[:, None]
    x = np.linspace(0, 1, w)[None, :]
    r = (12 + 10 * (1 - y) + 6 * x).astype(np.uint8)
    g = (18 + 16 * (1 - y) + 4 * x).astype(np.uint8)
    b = (36 + 28 * (1 - y)).astype(np.uint8)
    arr = np.stack([np.broadcast_to(r, (h, w)), np.broadcast_to(g, (h, w)), np.broadcast_to(b, (h, w))], axis=-1)
    img = Image.fromarray(arr, mode="RGB").convert("RGBA")
    return img


def build_bilibili_16x9(font_path: str, out_path: Path) -> None:
    """1920x1080 (16:9) B站横版封面：左高清火柴人剧情卡 + 右巨型亮黄标题党（避开右下角时长角标）。"""
    W, H = 1920, 1080
    canvas = make_starry_bg(W, H)

    # 背景暗化星云衬底
    bg_art = Image.open(ROOT_DIR / "assets" / "ep04_slides" / "shot_22.png").convert("RGB").resize((W, H))
    bg_art = bg_art.filter(ImageFilter.GaussianBlur(radius=4))
    bg_arr = (np.array(bg_art, dtype=np.float32) * 0.28).astype(np.uint8)
    canvas = Image.fromarray(bg_arr).convert("RGBA")
    d = ImageDraw.Draw(canvas)

    # 左侧：高清半夜醒来火柴人主视觉卡（带亮黄描边外框 + 凌晨 02:00 警报角标）
    shot15 = Image.open(ROOT_DIR / "assets" / "ep04_slides" / "shot_15.png").convert("RGBA")
    card_w, card_h = 690, 820
    shot_crop = shot15.resize((card_h, card_h), Image.Resampling.LANCZOS).crop((65, 0, 65 + card_w, card_h))
    cx0, cy0 = 64, 130
    d.rounded_rectangle((cx0 - 10, cy0 - 10, cx0 + card_w + 10, cy0 + card_h + 10), radius=36, fill=(255, 230, 0, 255))
    canvas.paste(shot_crop, (cx0, cy0))

    # 左卡叠加「红叉睡觉」小副卡在左下角，制造强烈反差
    shot12 = Image.open(ROOT_DIR / "assets" / "ep04_slides" / "shot_12.png").convert("RGBA").resize((250, 250), Image.Resampling.LANCZOS)
    sx0, sy0 = cx0 + 24, cy0 + card_h - 274
    d.rounded_rectangle((sx0 - 6, sy0 - 6, sx0 + 256, sy0 + 256), radius=24, fill=(224, 24, 24, 255))
    canvas.paste(shot12, (sx0, sy0))

    # 左卡顶部醒目时间贴纸
    f_clock = ImageFont.truetype(font_path, 46)
    d.rounded_rectangle((cx0 + 24, cy0 + 24, cx0 + 310, cy0 + 102), radius=20, fill=(224, 24, 24, 248), outline=(255, 230, 0, 255), width=4)
    draw_outlined_text(d, (cx0 + 167, cy0 + 63), "凌晨 02:00", f_clock, fill="#FFE600", stroke_fill="#000000", stroke_width=5)

    # 右侧主视觉文字区（中心 X = 1340，底部留出右下角时长角标安全区）
    rx = 1345

    # 1. 顶部黄黑警示标签
    f_kicker = ImageFont.truetype(font_path, 48)
    d.rounded_rectangle((rx - 390, 125, rx + 390, 215), radius=24, fill=(255, 230, 0, 255), outline=(0, 0, 0, 255), width=6)
    d.text((rx, 170), "500份古籍曝光 · 颠覆认知", font=f_kicker, fill="#111111", anchor="mm")

    # 2. 两行巨型亮黄标题党大字（#FFE600 + 16px 粗黑描边 + 重投影）
    f_h1 = fit_title_font(font_path, "半夜醒=没病?!", 1040, start_size=154, min_size=108)
    f_h2 = fit_title_font(font_path, "古人晚上太离谱", 1040, start_size=142, min_size=100)
    draw_outlined_text(d, (rx, 385), "半夜醒=没病?!", f_h1, fill="#FFE600", stroke_fill="#000000", stroke_width=16, shadow=True)
    draw_outlined_text(d, (rx, 595), "古人晚上太离谱", f_h2, fill="#FFE600", stroke_fill="#000000", stroke_width=16, shadow=True)

    # 3. 红底黄边震撼爆点条（靠中左收尾，右下角留出 B站时长角标安全区）
    f_pill = fit_title_font(font_path, "人类根本不该连睡8小时！", 920, start_size=70, min_size=48)
    d.rounded_rectangle((rx - 495, 765, rx + 445, 905), radius=34, fill=(224, 24, 24, 250), outline=(255, 230, 0, 255), width=7)
    draw_outlined_text(d, (rx - 25, 835), "人类根本不该连睡8小时！", f_pill, fill="#FFFFFF", stroke_fill="#000000", stroke_width=6)

    canvas.convert("RGB").save(out_path, quality=95)
    print(f"[OK] B站 16:9 封面已生成 (1920x1080): {out_path}")


def build_bilibili_4x3(font_path: str, out_path: Path) -> None:
    """1600x1200 (4:3) B站标准 4:3 封面：上双图剧情冲击 + 下巨型亮黄标题党。"""
    W, H = 1600, 1200
    bg_art = Image.open(ROOT_DIR / "assets" / "ep04_slides" / "shot_22.png").convert("RGB").resize((W, H))
    bg_art = bg_art.filter(ImageFilter.GaussianBlur(radius=4))
    bg_arr = (np.array(bg_art, dtype=np.float32) * 0.26).astype(np.uint8)
    canvas = Image.fromarray(bg_arr).convert("RGBA")
    d = ImageDraw.Draw(canvas)

    # 上半部分：左右双卡并列（左：半夜醒来思考梦境 shot_15；右：红叉连睡8小时 shot_12）
    card_w, card_h = 690, 470
    cy0 = 52

    # 左图
    s15 = Image.open(ROOT_DIR / "assets" / "ep04_slides" / "shot_15.png").convert("RGBA")
    s15_c = s15.resize((card_w, card_w), Image.Resampling.LANCZOS).crop((0, 75, card_w, 75 + card_h))
    lx0 = 78
    d.rounded_rectangle((lx0 - 8, cy0 - 8, lx0 + card_w + 8, cy0 + card_h + 8), radius=28, fill=(255, 230, 0, 255))
    canvas.paste(s15_c, (lx0, cy0))

    # 右图
    s12 = Image.open(ROOT_DIR / "assets" / "ep04_slides" / "shot_12.png").convert("RGBA")
    s12_c = s12.resize((card_w, card_w), Image.Resampling.LANCZOS).crop((0, 110, card_w, 110 + card_h))
    rx0 = W - 78 - card_w
    d.rounded_rectangle((rx0 - 8, cy0 - 8, rx0 + card_w + 8, cy0 + card_h + 8), radius=28, fill=(224, 24, 24, 255))
    canvas.paste(s12_c, (rx0, cy0))

    # 顶部中间黄底黑字爆点角标横跨双图
    f_tag = ImageFont.truetype(font_path, 44)
    d.rounded_rectangle((W // 2 - 310, 28, W // 2 + 310, 108), radius=40, fill=(255, 230, 0, 255), outline=(0, 0, 0, 255), width=6)
    d.text((W // 2, 68), "30万年睡眠真相曝光", font=f_tag, fill="#111111", anchor="mm")

    # 下半部分：两行巨型亮黄标题党主字 + 底部红底黄边冲击条
    f_h1 = fit_title_font(font_path, "半夜醒来=没病?!", W - 100, start_size=162, min_size=110)
    f_h2 = fit_title_font(font_path, "古人半夜干的事太离谱", W - 100, start_size=138, min_size=96)
    draw_outlined_text(d, (W // 2, 665), "半夜醒来=没病?!", f_h1, fill="#FFE600", stroke_fill="#000000", stroke_width=16, shadow=True)
    draw_outlined_text(d, (W // 2, 865), "古人半夜干的事太离谱", f_h2, fill="#FFE600", stroke_fill="#000000", stroke_width=16, shadow=True)

    # 底部红底黄边震撼条（右侧留出余量防右下角角标遮挡）
    f_pill = fit_title_font(font_path, "人类根本不该连睡8小时！", W - 320, start_size=68, min_size=48)
    d.rounded_rectangle((170, 995, W - 210, 1125), radius=34, fill=(224, 24, 24, 250), outline=(255, 230, 0, 255), width=7)
    draw_outlined_text(d, ((170 + W - 210) // 2, 1060), "人类根本不该连睡8小时！", f_pill, fill="#FFFFFF", stroke_fill="#000000", stroke_width=6)

    canvas.convert("RGB").save(out_path, quality=95)
    print(f"[OK] B站 4:3 封面已生成 (1600x1200): {out_path}")


def main() -> None:
    font_path = find_chinese_font()
    OUT_FULL.mkdir(parents=True, exist_ok=True)
    OUT_PUB.mkdir(parents=True, exist_ok=True)

    c16 = OUT_FULL / "ancient_night_full_zh_bilibili_16x9.jpeg"
    c43 = OUT_FULL / "ancient_night_full_zh_bilibili_4x3.jpeg"
    build_bilibili_16x9(font_path, c16)
    build_bilibili_4x3(font_path, c43)

    # 同步复制到 short 目录方便统一取用
    shutil.copy2(c16, OUT_PUB / "ancient_night_publish_bilibili_16x9.jpeg")
    shutil.copy2(c43, OUT_PUB / "ancient_night_publish_bilibili_4x3.jpeg")


if __name__ == "__main__":
    main()
