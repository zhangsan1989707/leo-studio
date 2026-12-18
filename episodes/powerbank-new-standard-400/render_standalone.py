#!/opt/homebrew/bin/python3.13
"""Standalone high-craft 1080x1920 30fps renderer for powerbank-new-standard-400.
Reads episodes/powerbank-new-standard-400/timeline.json, renders damped-spring
motion graphics + word-synced highlighted captions via Pillow/NumPy -> FFmpeg,
mixes Edge-TTS voiceover + synced SFX + ducked BGM at -16 LUFS.
"""
import json
import math
import os
import subprocess
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/leo-studio")
SLUG = "powerbank-new-standard-400"
TIMELINE_PATH = ROOT / "episodes" / SLUG / "timeline.json"
OUT_DIR = ROOT / "out" / SLUG
OUT_DIR.mkdir(parents=True, exist_ok=True)
FINAL_MP4 = OUT_DIR / f"{SLUG}_final.mp4"

W, H = 1080, 1920
FPS = 30

# Commercial-free fonts in repo + macOS PingFang fallback for clean body text
FONT_HEAD = str(ROOT / "scripts/cover/fonts/YouSheBiaoTiHei.ttf")
FONT_HEAVY = str(ROOT / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf")
FONT_REG_CANDIDATES = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    FONT_HEAVY,
]
FONT_REG = next((p for p in FONT_REG_CANDIDATES if os.path.exists(p)), FONT_HEAVY)

_FONT_CACHE = {}


def get_font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key not in _FONT_CACHE:
        path = FONT_HEAD if kind == "head" else (FONT_HEAVY if kind == "heavy" else FONT_REG)
        if kind == "reg" and path.endswith(".ttc"):
            try:
                _FONT_CACHE[key] = ImageFont.truetype(path, size, index=2)  # PingFang SC Semibold/Medium
            except Exception:
                _FONT_CACHE[key] = ImageFont.truetype(path, size)
        else:
            _FONT_CACHE[key] = ImageFont.truetype(path, size)
    return _FONT_CACHE[key]


# Palette (dark_yellow / 现象背面)
BG_DARK = (10, 12, 18)
YELLOW = (255, 212, 0)
AMBER = (251, 191, 36)
RED = (255, 59, 48)
CYAN = (56, 189, 248)
GREEN = (52, 211, 153)
WHITE = (248, 250, 252)
MUTED = (180, 190, 208)


def ease_out_back(t: float) -> float:
    t = max(0.0, min(1.0, t))
    c1 = 1.45
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def spring_progress(frame: int, start_frame: int, dur: int = 12) -> float:
    if frame < start_frame:
        return 0.0
    return ease_out_back((frame - start_frame) / max(1, dur))


def find_keyword_frame(scene: dict, keyword: str, default_frame: int = 10) -> int:
    pre = int(scene.get("prePauseFrames") or 0)
    words = scene.get("words") or []
    if not keyword or not words:
        return default_frame
    # Direct match or concatenated match across adjacent word tokens
    for i, w in enumerate(words):
        if keyword in w["text"]:
            return pre + int(round(w["startMs"] / 1000.0 * FPS))
    acc = ""
    starts = []
    for w in words:
        starts.append((len(acc), w["startMs"]))
        acc += w["text"]
    idx = acc.find(keyword)
    if idx >= 0:
        for pos, ms in reversed(starts):
            if pos <= idx:
                return pre + int(round(ms / 1000.0 * FPS))
    return default_frame


def load_cover_bg(rel_path: str) -> Image.Image:
    full = ROOT / "public" / rel_path
    im = Image.open(full).convert("RGB")
    # Pre-scale slightly larger than 1080x1920 for smooth Ken Burns pan/zoom
    tw, th = int(W * 1.18), int(H * 1.18)
    sc = max(tw / im.width, th / im.height)
    nw, nh = max(tw, int(im.width * sc)), max(th, int(im.height * sc))
    im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    x0 = (nw - tw) // 2
    y0 = (nh - th) // 2
    return im.crop((x0, y0, x0 + tw, y0 + th))


def ken_burns_bg(src_large: Image.Image, prog: float, zoom_in: bool = True, dark_alpha: int = 175) -> Image.Image:
    sw, sh = src_large.size
    if zoom_in:
        scale = 1.0 + 0.08 * prog
    else:
        scale = 1.08 - 0.08 * prog
    crop_w = int(W / scale * 1.10)
    crop_h = int(H / scale * 1.10)
    crop_w = min(sw, max(W, crop_w))
    crop_h = min(sh, max(H, crop_h))
    cx = sw // 2 + int(18 * math.sin(prog * math.pi))
    cy = sh // 2 - int(14 * prog)
    x0 = max(0, min(sw - crop_w, cx - crop_w // 2))
    y0 = max(0, min(sh - crop_h, cy - crop_h // 2))
    frame = src_large.crop((x0, y0, x0 + crop_w, y0 + crop_h)).resize((W, H), Image.Resampling.BILINEAR).convert("RGBA")
    # Dark moody overlay + stronger bottom vignette for captions
    ov = Image.new("RGBA", (W, H), (8, 10, 16, dark_alpha))
    frame.alpha_composite(ov)
    return frame


def make_vignette_mask() -> Image.Image:
    strip = Image.new("L", (1, H), 0)
    px = strip.load()
    for y in range(H):
        if y < 280:
            a = int(170 * (1.0 - y / 280.0))
        elif y > 1380:
            t = (y - 1380) / (H - 1380)
            a = int(225 * (t ** 1.15))
        else:
            a = 0
        px[0, y] = a
    ov = Image.new("RGBA", (W, H), (6, 8, 14, 0))
    ov.putalpha(strip.resize((W, H), Image.Resampling.BILINEAR))
    return ov


VIGNETTE = make_vignette_mask()


def draw_progress_bar(canvas: Image.Image, steps: list[str], active_idx: int):
    draw = ImageDraw.Draw(canvas)
    y = 104
    margin_x = 56
    gap = 14
    n = len(steps)
    pill_w = (W - margin_x * 2 - gap * (n - 1)) // n
    pill_h = 54
    f = get_font("heavy", 24)
    for i, label in enumerate(steps):
        x0 = margin_x + i * (pill_w + gap)
        x1 = x0 + pill_w
        is_active = (i == active_idx)
        is_done = (i < active_idx)
        if is_active:
            fill = (255, 212, 0, 235)
            border = (255, 240, 150, 255)
            tcolor = (12, 14, 20, 255)
        elif is_done:
            fill = (34, 42, 58, 215)
            border = (255, 212, 0, 140)
            tcolor = (255, 224, 102, 235)
        else:
            fill = (18, 22, 32, 185)
            border = (120, 130, 150, 95)
            tcolor = (175, 185, 202, 210)
        draw.rounded_rectangle([x0, y, x1, y + pill_h], radius=27, fill=fill, outline=border, width=2)
        bb = draw.textbbox((0, 0), label, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        draw.text((x0 + (pill_w - tw) // 2 - bb[0], y + (pill_h - th) // 2 - bb[1]), label, font=f, fill=tcolor)


def draw_kicker(canvas: Image.Image, text: str, y: int = 196):
    draw = ImageDraw.Draw(canvas)
    f = get_font("heavy", 30)
    bb = draw.textbbox((0, 0), text, font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    px, py = 28, 12
    bw, bh = tw + px * 2, th + py * 2
    x0 = (W - bw) // 2
    draw.rounded_rectangle([x0, y, x0 + bw, y + bh], radius=bh // 2, fill=(18, 22, 34, 220), outline=(255, 212, 0, 190), width=2)
    draw.text((x0 + px - bb[0], y + py - bb[1]), text, font=f, fill=(*YELLOW, 255))


def draw_center_text(draw: ImageDraw.ImageDraw, y: int, text: str, font, fill, stroke_w: int = 0):
    draw.text((W // 2, y), text, font=font, fill=fill, anchor="ma", stroke_width=stroke_w, stroke_fill=(0, 0, 0, 255))


def build_caption_chunks(scene: dict, max_chars: int = 14) -> list[dict]:
    """Group word timings into crisp 8-14 char readable subtitle phrases."""
    pre = int(scene.get("prePauseFrames") or 0)
    words = scene.get("words") or []
    if not words:
        return []
    chunks = []
    cur_words = []
    cur_len = 0
    for idx, w in enumerate(words):
        txt = w["text"]
        gap_ms = (w["startMs"] - words[idx - 1]["endMs"]) if idx > 0 else 0
        if cur_words and (cur_len + len(txt) > max_chars or gap_ms > 240):
            chunks.append({
                "text": "".join(x["text"] for x in cur_words),
                "startFrame": pre + int(round(cur_words[0]["startMs"] / 1000.0 * FPS)),
                "endFrame": pre + int(round(cur_words[-1]["endMs"] / 1000.0 * FPS)) + 4,
            })
            cur_words = []
            cur_len = 0
        cur_words.append(w)
        cur_len += len(txt)
    if cur_words:
        chunks.append({
            "text": "".join(x["text"] for x in cur_words),
            "startFrame": pre + int(round(cur_words[0]["startMs"] / 1000.0 * FPS)),
            "endFrame": pre + int(round(cur_words[-1]["endMs"] / 1000.0 * FPS)) + 8,
        })
    return chunks


def draw_caption(canvas: Image.Image, chunks: list[dict], local_frame: int, emphasis: list[str], red_words: list[str]):
    active = None
    for c in chunks:
        if c["startFrame"] <= local_frame <= c["endFrame"]:
            active = c
            break
    if not active:
        return
    text = active["text"]
    # Tokenize by red_words and emphasis for keyword highlighting
    highlights = []
    for rw in sorted(red_words, key=len, reverse=True):
        if rw:
            highlights.append((rw, "red"))
    for ew in sorted(emphasis, key=len, reverse=True):
        if ew and ew not in red_words:
            highlights.append((ew, "yellow"))

    spans = []
    i = 0
    n = len(text)
    while i < n:
        matched = False
        for kw, kind in highlights:
            if text.startswith(kw, i):
                spans.append((kw, kind))
                i += len(kw)
                matched = True
                break
        if not matched:
            if spans and spans[-1][1] == "normal":
                spans[-1] = (spans[-1][0] + text[i], "normal")
            else:
                spans.append((text[i], "normal"))
            i += 1

    draw = ImageDraw.Draw(canvas)
    f_norm = get_font("heavy", 54)
    f_hi = get_font("heavy", 62)

    # Measure total width
    widths = []
    total_w = 0
    for seg, kind in spans:
        f = f_hi if kind != "normal" else f_norm
        bb = draw.textbbox((0, 0), seg, font=f, stroke_width=6)
        w = bb[2] - bb[0]
        widths.append((seg, kind, f, w, bb))
        total_w += w

    # Scale down slightly if wider than safe zone
    if total_w > 940:
        f_norm = get_font("heavy", 44)
        f_hi = get_font("heavy", 50)
        widths = []
        total_w = 0
        for seg, kind in spans:
            f = f_hi if kind != "normal" else f_norm
            bb = draw.textbbox((0, 0), seg, font=f, stroke_width=5)
            w = bb[2] - bb[0]
            widths.append((seg, kind, f, w, bb))
            total_w += w

    base_y = 1585
    # Subtle dark translucent backing pill
    pad_x, pad_y = 32, 18
    bx0 = (W - total_w) // 2 - pad_x
    bx1 = (W + total_w) // 2 + pad_x
    draw.rounded_rectangle([bx0, base_y - 44 - pad_y, bx1, base_y + 42 + pad_y], radius=24, fill=(8, 10, 16, 178))

    cur_x = (W - total_w) // 2
    for seg, kind, f, w, bb in widths:
        color = RED if kind == "red" else (YELLOW if kind == "yellow" else WHITE)
        y_off = -4 if kind != "normal" else 0
        draw.text((cur_x, base_y + y_off), seg, font=f, fill=(*color, 255), anchor="lm", stroke_width=6, stroke_fill=(0, 0, 0, 255))
        cur_x += w


def draw_engage_pill(canvas: Image.Image, text: str, prog: float, y: int = 1415):
    if prog <= 0.02:
        return
    draw = ImageDraw.Draw(canvas)
    f = get_font("heavy", 32)
    bb = draw.textbbox((0, 0), text, font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    bw = min(960, tw + 64)
    bh = th + 32
    x0 = (W - bw) // 2
    dy = int((1.0 - min(1.0, prog)) * 32)
    alpha = int(235 * min(1.0, prog))
    draw.rounded_rectangle([x0, y + dy, x0 + bw, y + dy + bh], radius=bh // 2, fill=(255, 212, 0, alpha), outline=(255, 245, 180, alpha), width=3)
    draw.text((W // 2, y + dy + bh // 2), text, font=f, fill=(14, 16, 22, alpha), anchor="mm")


def render_scene_1(canvas: Image.Image, lf: int, dur: int, scene: dict, imgs: dict):
    """0-6.4s: 反差钩子 — 热搜 400 元充电宝 + 手举旧款 3C 充电宝"""
    prog = lf / max(1, dur)
    # Crossfade slight hint of tech shot in last 25%
    bg = ken_burns_bg(imgs["hook"], prog, zoom_in=True, dark_alpha=115)
    canvas.paste(bg, (0, 0))
    canvas.alpha_composite(VIGNETTE)
    draw_progress_bar(canvas, ["400元反差", "成本涨25%", "年抛时间轴", "旧款结论"], 0)

    draw = ImageDraw.Draw(canvas)
    # Top breaking hot-search card (mimics hot search screenshot vibe)
    p_hot = spring_progress(lf, 0, 14)
    if p_hot > 0.01:
        dy = int((1.0 - min(1.0, p_hot)) * -40)
        card_box = [78, 220 + dy, W - 78, 396 + dy]
        draw.rounded_rectangle(card_box, radius=26, fill=(18, 20, 28, 232), outline=(255, 59, 48, 220), width=3)
        # Red HOT badge
        draw.rounded_rectangle([108, 250 + dy, 218, 304 + dy], radius=12, fill=(230, 34, 46, 255))
        draw.text((163, 277 + dy), "热搜", font=get_font("heavy", 30), fill=(255, 255, 255, 255), anchor="mm")
        draw.text((240, 277 + dy), "#新国标充电宝卖到400元#", font=get_font("heavy", 38), fill=(*WHITE, 255), anchor="lm")
        draw.text((110, 346 + dy), "热度 986万 · 去年才换的3C充电宝又要淘汰？", font=get_font("reg", 28), fill=(*MUTED, 255), anchor="lm")

    # Contrast price shock badges synced to keywords
    f_3c = find_keyword_frame(scene, "3C充电宝", 45)
    f_400 = find_keyword_frame(scene, "400块", 132)

    p1 = spring_progress(lf, max(12, f_3c - 10), 12)
    p2 = spring_progress(lf, max(f_3c + 12, f_400 - 8), 14)

    # Left old 3C badge
    if p1 > 0.01:
        dy = int((1.0 - min(1.0, p1)) * 40)
        draw.rounded_rectangle([76, 1135 + dy, 495, 1345 + dy], radius=28, fill=(22, 28, 42, 230), outline=(148, 163, 184, 180), width=3)
        draw.text((285, 1188 + dy), "去年刚换 · 3C旧款", font=get_font("heavy", 30), fill=(*MUTED, 255), anchor="mm")
        draw.text((285, 1270 + dy), "¥100+", font=get_font("head", 96), fill=(*WHITE, 255), anchor="mm")

    # Arrow + Right 400 RMB shock badge
    if p2 > 0.01:
        dy = int((1.0 - min(1.0, p2)) * 45)
        draw.text((540, 1240 + dy), "→", font=get_font("heavy", 64), fill=(*YELLOW, 255), anchor="mm")
        draw.rounded_rectangle([585, 1135 + dy, 1004, 1345 + dy], radius=28, fill=(58, 16, 22, 238), outline=(255, 59, 48, 255), width=4)
        draw.text((795, 1188 + dy), "今年新国标", font=get_font("heavy", 30), fill=(254, 202, 202, 255), anchor="mm")
        draw.text((795, 1270 + dy), "¥400?", font=get_font("head", 104), fill=(*YELLOW, 255), anchor="mm")


def render_scene_2(canvas: Image.Image, lf: int, dur: int, scene: dict, imgs: dict):
    """6.4-21.1s: 拆解成本涨 10%–25% — 四大新国标硬核标签依次弹出"""
    prog = lf / max(1, dur)
    bg = ken_burns_bg(imgs["tech"], prog, zoom_in=True, dark_alpha=195)
    canvas.paste(bg, (0, 0))
    canvas.alpha_composite(VIGNETTE)
    draw_progress_bar(canvas, ["400元反差", "成本涨25%", "年抛时间轴", "旧款结论"], 1)
    draw_kicker(canvas, "拆解涨价真相 · 不是商家瞎涨价", y=194)

    draw = ImageDraw.Draw(canvas)
    # Big header stat card
    p_head = spring_progress(lf, 4, 14)
    dy_h = int((1.0 - min(1.0, p_head)) * 28)
    draw_center_text(draw, 278 + dy_h, "单台成本上涨 10%–25%", get_font("head", 82), (*YELLOW, 255), stroke_w=5)
    draw_center_text(draw, 376 + dy_h, "新国标安全门槛全面拉高", get_font("heavy", 34), (*MUTED, 255))

    # Animated cost bar
    bar_x0, bar_x1, bar_y = 110, W - 110, 442
    bar_prog = ease_out_cubic(min(1.0, lf / 45.0))
    draw.rounded_rectangle([bar_x0, bar_y, bar_x1, bar_y + 24], radius=12, fill=(32, 38, 52, 220))
    fill_x1 = bar_x0 + int((bar_x1 - bar_x0) * (0.25 + 0.55 * bar_prog))
    draw.rounded_rectangle([bar_x0, bar_y, fill_x1, bar_y + 24], radius=12, fill=(*YELLOW, 255))

    # 4 vertical flow cards synced to exact speech cues
    nodes = [
        ("01", "电芯针刺不炸", "扛住钢针穿刺测试，不起火、不爆燃", "针刺不起火", YELLOW),
        ("02", "智能温控监测", "机身加装智能温控预警，防过充热失控", "智能温控预警", CYAN),
        ("03", "外壳阻燃拉高", "高阻燃材料外壳，阻断异常高温蔓延", "外壳阻燃", RED),
        ("04", "专属溯源编码", "每个充电宝自带「唯一身份证」全链路溯源", "唯一身份证溯源", GREEN),
    ]
    start_y = 515
    card_h = 196
    gap = 28

    for idx, (num, title, desc, kw, accent) in enumerate(nodes):
        f_cue = find_keyword_frame(scene, kw, 90 + idx * 75)
        cy = start_y + idx * (card_h + gap)
        lit = lf >= max(18, f_cue - 10)
        p = spring_progress(lf, max(18, f_cue - 10), 14) if lit else 0.0
        if not lit:
            p_slot = ease_out_cubic(min(1.0, (lf - idx * 3) / 14.0)) if lf >= idx * 3 else 0.0
            if p_slot <= 0.01:
                continue
            ga = int(145 * p_slot)
            draw.rounded_rectangle([84, cy, W - 84, cy + card_h], radius=26, fill=(14, 18, 28, ga), outline=(90, 102, 126, int(115 * p_slot)), width=2)
            draw.rounded_rectangle([114, cy + 44, 198, cy + 128], radius=22, fill=(38, 46, 64, ga))
            draw.text((156, cy + 86), num, font=get_font("head", 48), fill=(155, 168, 190, ga), anchor="mm")
            draw.text((228, cy + 46), title, font=get_font("heavy", 46), fill=(180, 190, 210, ga))
            draw.text((228, cy + 114), desc, font=get_font("reg", 30), fill=(135, 146, 168, ga))
            continue

        dx = int((1.0 - min(1.0, p)) * 36)
        alpha = int(246 * min(1.0, p))

        if idx > 0:
            draw.line([(146, cy - gap), (146, cy)], fill=(*accent, int(210 * min(1.0, p))), width=5)

        draw.rounded_rectangle([84 + dx, cy, W - 84 + dx, cy + card_h], radius=26, fill=(20, 25, 38, alpha), outline=(*accent, int(235 * min(1.0, p))), width=4)
        draw.rounded_rectangle([114 + dx, cy + 44, 198 + dx, cy + 128], radius=22, fill=(*accent, alpha))
        draw.text((156 + dx, cy + 86), num, font=get_font("head", 48), fill=(12, 14, 20, alpha), anchor="mm")
        draw.text((228 + dx, cy + 46), title, font=get_font("heavy", 46), fill=(*WHITE, alpha))
        draw.text((228 + dx, cy + 114), desc, font=get_font("reg", 30), fill=(*MUTED, alpha))


def render_scene_3(canvas: Image.Image, lf: int, dur: int, scene: dict, imgs: dict):
    """21.1-33.9s: 为什么大家炸锅 — 2025.06 — 2026.12 — 2027.04+ 极简横向时间轴"""
    prog = lf / max(1, dur)
    bg = ken_burns_bg(imgs["hook"], prog, zoom_in=False, dark_alpha=205)
    canvas.paste(bg, (0, 0))
    canvas.alpha_composite(VIGNETTE)
    draw_progress_bar(canvas, ["400元反差", "成本涨25%", "年抛时间轴", "旧款结论"], 2)
    draw_kicker(canvas, "为什么大家炸锅 · 极简时间轴", y=194)

    draw = ImageDraw.Draw(canvas)
    p_t = spring_progress(lf, 4, 14)
    dy_t = int((1.0 - min(1.0, p_t)) * 30)
    draw_center_text(draw, 286 + dy_t, "怕的不是贵几十块", get_font("heavy", 54), (*WHITE, 255))
    draw_center_text(draw, 368 + dy_t, "是充电宝变成「年抛」", get_font("head", 84), (*RED, 255), stroke_w=5)

    # Horizontal timeline bar: 2025.06 — 2026.12 — 2027.04
    f_m1 = find_keyword_frame(scene, "2025年6月", 125)
    f_m2 = find_keyword_frame(scene, "征求意见稿", 235)
    f_m3 = find_keyword_frame(scene, "同时看", 300)

    milestones = [
        ("2025.06", "没 3C\n不让登机", "大批旧款被迫集中换新", 190, f_m1, CYAN),
        ("2026.12", "民航局发\n征求意见稿", "12月24日截止反馈，正式时间未定", 540, f_m2, YELLOW),
        ("2027.04", "或同时看\n3C + 新国标", "高频换标引发「年抛」焦虑", 890, f_m3, RED),
    ]

    line_y = 670
    # Base track
    draw.rounded_rectangle([140, line_y - 6, W - 140, line_y + 6], radius=6, fill=(48, 56, 74, 220))

    # Animated progress beam along horizontal timeline
    if lf >= f_m3:
        beam_t = 0.5 + 0.5 * ease_out_cubic(min(1.0, (lf - f_m3) / 18.0))
    elif lf >= f_m2:
        beam_t = 0.5 * ease_out_cubic(min(1.0, (lf - f_m2) / 18.0))
    else:
        beam_t = 0.08 * ease_out_cubic(min(1.0, lf / max(1, f_m1)))
    beam_x1 = 190 + int((890 - 190) * beam_t)
    draw.rounded_rectangle([190, line_y - 6, beam_x1, line_y + 6], radius=6, fill=(*YELLOW, 255))

    # Draw 3 horizontal nodes
    active_card = None
    for idx, (yr, short_lbl, detail, cx, f_cue, accent) in enumerate(milestones):
        lit = lf >= max(15, f_cue - 8)
        p_n = spring_progress(lf, max(15, f_cue - 8), 12) if lit else 0.0
        if lit:
            active_card = (yr, short_lbl.replace("\n", " "), detail, accent, p_n)
        r = 28 if lit else 18
        if lit:
            draw.ellipse([cx - r - 12, line_y - r - 12, cx + r + 12, line_y + r + 12], fill=(*accent, 65))
        draw.ellipse([cx - r, line_y - r, cx + r, line_y + r], fill=(*accent, 255) if lit else (70, 80, 100, 220), outline=(*WHITE, 255), width=4 if lit else 2)
        # Year above
        draw.text((cx, line_y - 84), yr, font=get_font("head", 54 if lit else 44), fill=(*accent, 255) if lit else (*MUTED, 190), anchor="mm")
        # Short label below
        lines = short_lbl.split("\n")
        for li, ltxt in enumerate(lines):
            draw.text((cx, line_y + 72 + li * 42), ltxt, font=get_font("heavy", 32), fill=(*WHITE, 255) if lit else (*MUTED, 175), anchor="mm")

    # Active milestone focus card below horizontal timeline
    if active_card:
        yr, title, detail, accent, p_c = active_card
        dy = int((1.0 - min(1.0, p_c)) * 28)
        draw.rounded_rectangle([84, 930 + dy, W - 84, 1210 + dy], radius=30, fill=(20, 24, 36, 238), outline=(*accent, 230), width=4)
        draw.rounded_rectangle([120, 966 + dy, 320, 1024 + dy], radius=16, fill=(*accent, 255))
        draw.text((220, 995 + dy), f"节点 · {yr}", font=get_font("heavy", 30), fill=(12, 14, 20, 255), anchor="mm")
        draw.text((120, 1054 + dy), title, font=get_font("heavy", 48), fill=(*WHITE, 255))
        draw.text((120, 1126 + dy), detail, font=get_font("reg", 32), fill=(*MUTED, 255))

    # Engage prompt at "年抛"
    f_eng = find_keyword_frame(scene, "年抛", 105)
    if lf >= f_eng:
        draw_engage_pill(canvas, "收藏这条时间轴 · 转给常出差的家人", spring_progress(lf, f_eng, 14), y=1320)


def render_scene_4(canvas: Image.Image, lf: int, dur: int, scene: dict, imgs: dict):
    """33.9-46.2s: 给结论 — 家里旧款别扔 / 刚需认准主流 3C"""
    prog = lf / max(1, dur)
    bg = ken_burns_bg(imgs["verdict"], prog, zoom_in=True, dark_alpha=185)
    canvas.paste(bg, (0, 0))
    canvas.alpha_composite(VIGNETTE)
    draw_progress_bar(canvas, ["400元反差", "成本涨25%", "年抛时间轴", "旧款结论"], 3)
    draw_kicker(canvas, "一锤定音 · 实用结论", y=194)

    draw = ImageDraw.Draw(canvas)
    # Huge headline: 家里旧款别扔 / 刚需认准主流 3C
    p_h = spring_progress(lf, 6, 14)
    dy = int((1.0 - min(1.0, p_h)) * 30)
    draw_center_text(draw, 276 + dy, "家里旧款别扔", get_font("head", 112), (*YELLOW, 255), stroke_w=6)
    draw_center_text(draw, 404 + dy, "刚需认准主流 3C", get_font("heavy", 54), (*WHITE, 255), stroke_w=4)

    # Framed crisp 16:9 image card in center
    img_raw = imgs["verdict_raw"]
    iw, ih = 912, 513
    sc = 1.0 + 0.06 * prog
    crop_w, crop_h = int(img_raw.width / sc), int(img_raw.height / sc)
    x0 = (img_raw.width - crop_w) // 2
    y0 = (img_raw.height - crop_h) // 2
    framed = img_raw.crop((x0, y0, x0 + crop_w, y0 + crop_h)).resize((iw, ih), Image.Resampling.BILINEAR)
    # Rounded mask
    mask = Image.new("L", (iw, ih), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, iw, ih], radius=30, fill=255)
    card_x, card_y = (W - iw) // 2, 505
    canvas.paste(framed, (card_x, card_y), mask)
    draw.rounded_rectangle([card_x, card_y, card_x + iw, card_y + ih], radius=30, outline=(255, 212, 0, 210), width=4)

    # 3 reassuring fact pills below image
    f_1224 = find_keyword_frame(scene, "12月24号", 165)
    f_trans = find_keyword_frame(scene, "过渡期", 300)
    facts = [
        ("12月24日", "意见反馈才截止", max(20, f_1224 - 8), CYAN),
        ("尚未定档", "正式执行时间未定", max(40, f_1224 + 45), YELLOW),
        ("合理过渡期", "合规3C安心继续用", max(60, f_trans - 10), GREEN),
    ]
    fw, fh, fgap = 286, 178, 26
    fx_start = (W - (fw * 3 + fgap * 2)) // 2
    fy = 1068
    for idx, (big, sub, f_cue, accent) in enumerate(facts):
        p_f = spring_progress(lf, f_cue, 12)
        if p_f <= 0.01:
            continue
        fx = fx_start + idx * (fw + fgap)
        fdy = int((1.0 - min(1.0, p_f)) * 28)
        draw.rounded_rectangle([fx, fy + fdy, fx + fw, fy + fh + fdy], radius=24, fill=(18, 22, 34, 235), outline=(*accent, 210), width=3)
        draw.text((fx + fw // 2, fy + 64 + fdy), big, font=get_font("heavy", 42), fill=(*accent, 255), anchor="mm")
        draw.text((fx + fw // 2, fy + 126 + fdy), sub, font=get_font("reg", 26), fill=(*WHITE, 255), anchor="mm")

    if lf >= f_trans:
        draw_engage_pill(canvas, "点个「推荐」提醒身边人 · 旧3C别急扔", spring_progress(lf, f_trans, 14), y=1320)


def render_scene_5(canvas: Image.Image, lf: int, dur: int, scene: dict, imgs: dict):
    """46.2-53.8s: 一图带走总结卡 + 评论区对年份互动 + 极简「关注我」"""
    prog = lf / max(1, dur)
    bg = ken_burns_bg(imgs["hook"], prog, zoom_in=False, dark_alpha=215)
    canvas.paste(bg, (0, 0))
    canvas.alpha_composite(VIGNETTE)

    draw = ImageDraw.Draw(canvas)
    # Summary card ("一图带走")
    p_card = spring_progress(lf, 0, 14)
    dy = int((1.0 - min(1.0, p_card)) * 32)
    draw.rounded_rectangle([76, 195 + dy, W - 76, 980 + dy], radius=34, fill=(16, 20, 30, 242), outline=(255, 212, 0, 225), width=4)
    draw_center_text(draw, 242 + dy, "一图带走 · 充电宝新国标真相", get_font("head", 64), (*YELLOW, 255))
    draw.line([(124, 336 + dy), (W - 124, 336 + dy)], fill=(255, 212, 0, 95), width=2)

    rows = [
        ("成本涨 10%–25%", "电芯针刺 + 智能温控 + 高阻燃 + 唯一溯源码", YELLOW),
        ("不是立刻作废", "12月24日意见截止，正式执行时间未定且有过渡期", CYAN),
        ("家里旧款别扔", "有合规 3C 标识继续安心用，刚需认准主流 3C", GREEN),
    ]
    for idx, (lbl, desc, accent) in enumerate(rows):
        ry = 384 + idx * 190 + dy
        draw.rounded_rectangle([118, ry, 134, ry + 132], radius=8, fill=(*accent, 255))
        draw.text((164, ry + 8), lbl, font=get_font("heavy", 44), fill=(*accent, 255))
        draw.text((164, ry + 72), desc, font=get_font("reg", 30), fill=(*WHITE, 245))

    # Interactive closing question
    p_q = spring_progress(lf, 24, 14)
    if p_q > 0.01:
        qdy = int((1.0 - min(1.0, p_q)) * 24)
        draw.rounded_rectangle([76, 1045 + qdy, W - 76, 1245 + qdy], radius=28, fill=(28, 34, 48, 235), outline=(255, 212, 0, 180), width=3)
        draw_center_text(draw, 1084 + qdy, "你包里那个充电宝，是什么时候买的？", get_font("heavy", 42), (*WHITE, 255))
        draw_center_text(draw, 1158 + qdy, "评论区对一下年份 👇", get_font("heavy", 40), (*YELLOW, 255))

    # Minimalist CTA: ONLY "关注我" (strictly zero personal logo per STYLE_GUIDE.md)
    p_cta = spring_progress(lf, 68, 14)
    if p_cta > 0.01:
        pulse = 1.0 + 0.03 * math.sin(lf * 0.25)
        bw, bh = int(340 * pulse), int(96 * pulse)
        bx0, by0 = (W - bw) // 2, 1315
        draw.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=bh // 2, fill=(*YELLOW, 255))
        draw.text((W // 2, by0 + bh // 2), "关注我", font=get_font("heavy", 46), fill=(12, 14, 20, 255), anchor="mm")


def mix_audio(tl: dict, out_wav: Path):
    """Mix all 5 Edge-TTS scene MP3s + synced SFX + ducked BGM -> -16 LUFS."""
    total_sec = tl["totalDurationInFrames"] / FPS
    inputs = []
    filter_parts = []
    mix_labels = []
    idx = 0

    # 1. Voiceover tracks
    for sc in tl["scenes"]:
        audio_rel = sc.get("audioFile")
        if not audio_rel:
            continue
        p = ROOT / "public" / audio_rel
        delay_ms = int(round((sc["startFrame"] + int(sc.get("prePauseFrames") or 0)) / FPS * 1000))
        inputs.extend(["-i", str(p)])
        filter_parts.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={delay_ms}|{delay_ms},volume=1.18[v{idx}]")
        mix_labels.append(f"[v{idx}]")
        idx += 1

    # 2. Synced SFX cues
    sfx_map = tl.get("sfx") or {}
    for sc in tl["scenes"]:
        for cue in (sc.get("visual") or {}).get("sfxCues") or []:
            kind = cue.get("kind")
            rel = sfx_map.get(kind)
            if not rel:
                continue
            p = ROOT / "public" / rel
            if not p.exists():
                continue
            lf = find_keyword_frame(sc, cue.get("at", ""), 10)
            delay_ms = int(round((sc["startFrame"] + lf) / FPS * 1000))
            vol = float(cue.get("volume") or 0.5) * 0.55
            inputs.extend(["-i", str(p)])
            filter_parts.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={delay_ms}|{delay_ms},volume={vol:.3f}[s{idx}]")
            mix_labels.append(f"[s{idx}]")
            idx += 1

    # 3. BGM (ducked gently under speech, smooth fade-in / fade-out)
    bgm_rel = tl.get("bgmFile") or "bgm/daily_hack.mp3"
    bgm_path = ROOT / "public" / bgm_rel
    if bgm_path.exists():
        inputs.extend(["-stream_loop", "-1", "-i", str(bgm_path)])
        fade_out_start = max(0.0, total_sec - 2.6)
        filter_parts.append(
            f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total_sec:.3f},"
            f"afade=t=in:st=0:d=0.45,afade=t=out:st={fade_out_start:.3f}:d=2.6,volume=0.11[bgm]"
        )
        mix_labels.append("[bgm]")
        idx += 1

    n_mix = len(mix_labels)
    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={n_mix}:duration=longest:normalize=0,"
        f"atrim=0:{total_sec:.3f},loudnorm=I=-16:TP=-1.5:LRA=11[outa]"
    )
    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", "[outa]",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(out_wav),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def main():
    tl = json.loads(TIMELINE_PATH.read_text(encoding="utf-8"))
    total_frames = int(tl["totalDurationInFrames"])
    scenes = tl["scenes"]

    print(f"🎬 Rendering {SLUG}: {W}x{H} @ {FPS}fps, {total_frames} frames ({total_frames/FPS:.2f}s)")
    imgs = {
        "hook": load_cover_bg(f"episodes/{SLUG}/images/hook-powerbank.jpg"),
        "tech": load_cover_bg(f"episodes/{SLUG}/images/powerbank-tech.jpg"),
        "verdict": load_cover_bg(f"episodes/{SLUG}/images/verdict-keep.jpg"),
        "verdict_raw": Image.open(ROOT / "public" / f"episodes/{SLUG}/images/verdict-keep.jpg").convert("RGB"),
    }

    # Precompute caption chunks per scene
    scene_chunks = [build_caption_chunks(sc) for sc in scenes]

    # Step 1: Mix audio
    tmp_wav = OUT_DIR / f"_{SLUG}_mix.wav"
    print("🔊 Mixing Edge-TTS + SFX + BGM (-16 LUFS)...")
    mix_audio(tl, tmp_wav)

    # Step 2: Stream RGB frames directly into FFmpeg H.264 encoder
    ff_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-i", str(tmp_wav),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart",
        "-shortest",
        str(FINAL_MP4),
    ]
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    renderers = [render_scene_1, render_scene_2, render_scene_3, render_scene_4, render_scene_5]
    canvas = Image.new("RGBA", (W, H), (*BG_DARK, 255))

    for f in range(total_frames):
        # Locate active scene
        s_idx = len(scenes) - 1
        for i, sc in enumerate(scenes):
            if sc["startFrame"] <= f < sc["startFrame"] + sc["durationInFrames"]:
                s_idx = i
                break
        sc = scenes[s_idx]
        lf = f - sc["startFrame"]
        dur = sc["durationInFrames"]

        renderers[s_idx](canvas, lf, dur, sc, imgs)
        vis = sc.get("visual") or {}
        draw_caption(canvas, scene_chunks[s_idx], lf, vis.get("emphasis") or [], vis.get("redWords") or [])

        # Smooth 6-frame cross-fade dip at scene boundaries
        if lf < 5 and s_idx > 0:
            a = int(160 * (1.0 - lf / 5.0))
            canvas.alpha_composite(Image.new("RGBA", (W, H), (8, 10, 16, a)))

        rgb = canvas.convert("RGB")
        proc.stdin.write(rgb.tobytes())
        if f % 300 == 0 or f == total_frames - 1:
            print(f"  rendered {f + 1}/{total_frames} frames ({(f + 1) * 100 // total_frames}%)", flush=True)

    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="ignore")
    ret = proc.wait()
    if tmp_wav.exists():
        tmp_wav.unlink()
    if ret != 0:
        print("FFmpeg error:", err[-1500:], file=sys.stderr)
        sys.exit(ret)
    print(f"✅ Final video saved: {FINAL_MP4} ({FINAL_MP4.stat().st_size / 1024 / 1024:.2f} MB)")


if __name__ == "__main__":
    main()
