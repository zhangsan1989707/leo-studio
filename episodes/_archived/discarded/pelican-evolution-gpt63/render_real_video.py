#!/usr/bin/env python3
"""
V2 Real-Footage 9:16 Vertical (1080x1920 @ 30fps) Beat-Synced Renderer
for '鹈鹕骑车动画大模型演变史！GPT-6.3 Astra登顶'.

Replaces all procedural pelicans with 100% REAL internet videos & authentic LLM outputs:
- 2024: Real AWS Nova, Llama 3.3, DeepSeek V3 original SVG screenshots (Simon Willison)
- 2025: Real DeepSeek-R1, Claude 3.7 Sonnet (double-bike), GPT-5 original renders
- 2026: Real Claude Fable 5.1 HTML animation MP4 + 12-Model Bilibili comparison MP4 + GPT-6 Astra grid
- 2026.12 GPT-6.3 Astra: Real GPT-6.3 107KB-code cosmic pelican MP4 + Simon Willison's real C++ engine
  6,000-miles pelican MP4 + C++ 4-panel breakdown MP4 + Blender 3D MP4!
"""
import json
import math
import os
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path("/Users/USER/project/leo-studio")
EP_SLUG = "pelican-evolution-gpt63"
TIMELINE_PATH = ROOT / "src" / "pelican" / "timeline.json"
MEDIA_DIR = ROOT / "episodes" / EP_SLUG / "media"
CACHE_DIR = MEDIA_DIR / "_frame_cache"
OUT_DIR = ROOT / "out" / EP_SLUG
OUT_DIR.mkdir(parents=True, exist_ok=True)

FFMPEG = "/opt/homebrew/bin/ffmpeg"
FONT_DISPLAY = str(ROOT / "scripts/cover/fonts/YouSheBiaoTiHei.ttf")
FONT_HEAVY = str(ROOT / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf")
FONT_MONO = "/System/Library/Fonts/Menlo.ttc"
if not os.path.exists(FONT_MONO):
    FONT_MONO = FONT_HEAVY

W, H = 1080, 1920
FPS = 30

with open(TIMELINE_PATH, "r", encoding="utf-8") as f:
    TL = json.load(f)

BEAT_FRAMES = TL["beatFrames"]
ENERGY_CURVE = TL["energyCurve"]
SCENES = TL["scenes"]
TOTAL_FRAMES = TL["totalDurationInFrames"]

_FONTS = {}
_IMG_CACHE = {}
_CLIP_FRAMES: dict[str, list[Path]] = {}
_BG_BASE = None


def get_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    key = (path, size)
    if key not in _FONTS:
        _FONTS[key] = ImageFont.truetype(path, size)
    return _FONTS[key]


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def ease_out_back(t: float) -> float:
    t = clamp(t, 0.0, 1.0)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def ease_out_cubic(t: float) -> float:
    t = clamp(t, 0.0, 1.0)
    return 1.0 - (1.0 - t) ** 3


def get_beat_pulse(global_frame: int) -> tuple[float, float]:
    dist = 999
    for b in BEAT_FRAMES:
        d = global_frame - b
        if 0 <= d < dist:
            dist = d
        if b > global_frame:
            break
    pulse = math.exp(-dist * 0.36) if dist <= 10 else 0.0
    energy = ENERGY_CURVE[min(global_frame, len(ENERGY_CURVE) - 1)] if ENERGY_CURVE else 0.5
    return pulse, energy


def draw_centered_text(draw, cx, y, text, font, fill, stroke_width=0, stroke_fill=(0, 0, 0)):
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
    tw = bbox[2] - bbox[0]
    draw.text((cx - tw / 2, y), text, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=stroke_fill)


def draw_rounded_box(draw, box, radius, fill=None, outline=None, width=2):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


# =============================================================================
# PRE-EXTRACT REAL INTERNET VIDEO CLIPS AT 30FPS FOR FAST ZERO-LAG COMPOSITING
# =============================================================================

CLIP_SPECS = {
    # (filename, start_sec, duration_sec, target_w)
    "gpt63_cosmic_a": ("bili_gpt63_astra.f100026.mp4", 7.0, 14.0, 980),
    "gpt63_cosmic_b": ("bili_gpt63_astra.f100026.mp4", 35.0, 16.0, 980),
    "gpt63_slop_pelican": ("blog_2026_gpt63_vid_0.mp4", 11.2, 8.5, 720),
    "gpt63_cpp_breakdown": ("blog_2026_gpt63_vid_1.mp4", 7.5, 9.0, 980),
    "gpt63_blender_3d": ("blog_2026_gpt63_vid_2.mp4", 1.5, 8.0, 980),
    "fable51_html": ("simon_fable51_0.mp4", 2.0, 14.0, 960),
    "bili_12grid": ("bili_12models_compare.f30080.mp4", 62.0, 12.0, 960),
    "bili_coastal_2026": ("bili_12models_compare.f30080.mp4", 284.0, 12.0, 960),
    "bili_why_svg": ("bili_why_pelican.f30080.mp4", 15.0, 12.0, 960),
}


def prepare_clip_caches():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for clip_id, (fname, ss, dur, tw) in CLIP_SPECS.items():
        cdir = CACHE_DIR / clip_id
        existing = sorted(cdir.glob("f_*.jpg")) if cdir.exists() else []
        if len(existing) >= int(dur * FPS * 0.8):
            _CLIP_FRAMES[clip_id] = existing
            continue
        if cdir.exists():
            shutil.rmtree(cdir)
        cdir.mkdir(parents=True, exist_ok=True)
        src = MEDIA_DIR / fname
        cmd = [
            FFMPEG, "-y",
            "-ss", f"{ss:.2f}",
            "-t", f"{dur:.2f}",
            "-i", str(src),
            "-vf", f"fps={FPS},scale={tw}:-2:flags=lanczos",
            "-q:v", "3",
            str(cdir / "f_%04d.jpg"),
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        frames = sorted(cdir.glob("f_%04d.jpg"[:2] + "*.jpg"))
        _CLIP_FRAMES[clip_id] = frames
        print(f"  Cached clip [{clip_id:20s}]: {len(frames)} frames from {fname} @{ss}s")


def get_static_img(fname: str) -> Image.Image:
    if fname not in _IMG_CACHE:
        p = MEDIA_DIR / fname
        _IMG_CACHE[fname] = Image.open(p).convert("RGB")
    return _IMG_CACHE[fname]


def get_clip_frame(clip_id: str, idx: int) -> Image.Image:
    frames = _CLIP_FRAMES[clip_id]
    p = frames[idx % len(frames)]
    return Image.open(p).convert("RGB")


def paste_media_rounded(
    base: Image.Image,
    src_im: Image.Image,
    box,
    radius: int = 24,
    mode: str = "cover",
    zoom: float = 1.0,
    bg_color=(10, 14, 28),
):
    """Paste a real photo/video frame cleanly into a rounded box with cover or contain + optional zoom."""
    x0, y0, x1, y1 = int(box[0]), int(box[1]), int(box[2]), int(box[3])
    bw, bh = max(1, x1 - x0), max(1, y1 - y0)

    if mode == "cover":
        # Resize to fill box with zoom
        sw, sh = src_im.size
        scale = max(bw / sw, bh / sh) * zoom
        nw, nh = max(bw, int(sw * scale)), max(bh, int(sh * scale))
        resized = src_im.resize((nw, nh), Image.Resampling.BILINEAR)
        left = (nw - bw) // 2
        top = (nh - bh) // 2
        cropped = resized.crop((left, top, left + bw, top + bh))
    else:
        # Contain inside box with clean background (great for white-bg SVG screenshots!)
        sw, sh = src_im.size
        scale = min(bw / sw, bh / sh) * zoom
        nw, nh = max(1, int(sw * scale)), max(1, int(sh * scale))
        resized = src_im.resize((nw, nh), Image.Resampling.BILINEAR)
        cropped = Image.new("RGB", (bw, bh), bg_color)
        cropped.paste(resized, ((bw - nw) // 2, (bh - nh) // 2))

    mask = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, bw, bh], radius=radius, fill=255)
    base.paste(cropped, (x0, y0), mask)


# =============================================================================
# UI CHROME: TOP TIMELINE, TITLES, EQUALIZER, KINETIC SUBTITLES
# =============================================================================

def draw_equalizer(draw, y_bottom, frame, energy, beat_pulse, color=(0, 240, 255)):
    bars = 28
    bar_w, gap = 12, 10
    total_w = bars * bar_w + (bars - 1) * gap
    x_start = (W - total_w) / 2
    for i in range(bars):
        wave = abs(math.sin(frame * 0.25 + i * 0.6))
        bh = max(8, min(56, (10 + wave * 34) * (0.55 + energy * 0.75 + beat_pulse * 0.65)))
        x = x_start + i * (bar_w + gap)
        col = (255, 214, 10, 230) if i % 4 == 0 else (*color, int(150 + beat_pulse * 100))
        draw.rounded_rectangle([x, y_bottom - bh, x + bar_w, y_bottom], radius=5, fill=col)


def draw_top_bar(draw, active_step: int, era: str, beat_pulse: float):
    f_era = get_font(FONT_HEAVY, 26)
    f_tag = get_font(FONT_MONO, 22)
    draw_rounded_box(draw, [54, 114, 430, 168], 27, fill=(10, 24, 52, 220), outline=(0, 240, 255, int(160 + beat_pulse * 95)), width=2)
    draw.text((80, 126), era, font=f_era, fill=(255, 214, 10, 255))
    draw.text((772, 128), "PELICAN BENCHMARK", font=f_tag, fill=(148, 163, 184, 220))

    milestones = ["2024 抽象", "2025 推理", "2026 动画", "6.3 登顶"]
    seg_w = (W - 108 - 30) / 4
    f_ms = get_font(FONT_HEAVY, 22)
    for i, m in enumerate(milestones):
        sx0 = 54 + i * (seg_w + 10)
        sx1 = sx0 + seg_w
        if i == active_step:
            bar_col, txt_col = (255, 214, 10, 255), (255, 214, 10, 255)
        elif i < active_step:
            bar_col, txt_col = (56, 189, 248, 255), (226, 232, 240, 230)
        else:
            bar_col, txt_col = (255, 255, 255, 45), (148, 163, 184, 130)
        draw.rounded_rectangle([sx0, 186, sx1, 194], radius=4, fill=bar_col)
        draw_centered_text(draw, (sx0 + sx1) / 2, 202, m, f_ms, txt_col)


def draw_scene_title(draw, title: str, subtag: str, local_frame: int, accent=(0, 240, 255)):
    t = ease_out_cubic(local_frame / 14.0)
    dy = int((1.0 - t) * 32)
    alpha = int(255 * t)
    f_sub = get_font(FONT_HEAVY, 23)
    title_size = 68
    f_title = get_font(FONT_DISPLAY, title_size)
    while draw.textlength(title, font=f_title) > W - 116 and title_size > 40:
        title_size -= 2
        f_title = get_font(FONT_DISPLAY, title_size)
    draw_centered_text(draw, W / 2, 250 + dy, subtag, f_sub, (*accent, alpha))
    draw_centered_text(draw, W / 2, 290 + dy, title, f_title, (255, 255, 255, alpha), stroke_width=3, stroke_fill=(5, 8, 22, alpha))


def draw_highlighted_caption(draw, text: str, highlights: list[str], local_frame: int):
    font = get_font(FONT_HEAVY, 42)
    max_w = W - 190
    escaped = [re.escape(h) for h in sorted(highlights, key=len, reverse=True) if h]
    parts = re.split(f"({'|'.join(escaped)})", text) if escaped else [text]
    hl_set = set(highlights)

    chars = [(ch, p in hl_set) for p in parts for ch in p]
    lines, cur_line, cur_w = [], [], 0
    for ch, is_hl in chars:
        cw = draw.textlength(ch, font=font)
        if cur_w + cw > max_w and cur_line:
            lines.append(cur_line)
            cur_line, cur_w = [(ch, is_hl)], cw
        else:
            cur_line.append((ch, is_hl))
            cur_w += cw
    if cur_line:
        lines.append(cur_line)

    line_h = 56
    box_h = len(lines) * line_h + 36
    y_bot = 1690
    y_top = y_bot - box_h
    draw_rounded_box(draw, [52, y_top, W - 86, y_bot], 22, fill=(5, 9, 22, 225), outline=(56, 189, 248, 130), width=2)

    cx = (52 + W - 86) / 2
    for li, line in enumerate(lines):
        full_str = "".join(c for c, _ in line)
        lw = draw.textlength(full_str, font=font)
        x = cx - lw / 2
        y = y_top + 18 + li * line_h
        for ch, is_hl in line:
            col = (255, 214, 10, 255) if is_hl else (248, 250, 252, 255)
            draw.text((x, y), ch, font=font, fill=col, stroke_width=2, stroke_fill=(0, 0, 0, 230))
            x += draw.textlength(ch, font=font)


def get_bg_base() -> Image.Image:
    global _BG_BASE
    if _BG_BASE is None:
        yy, xx = np.mgrid[0:H, 0:W]
        dx = (xx - W * 0.5) / (W * 0.65)
        dy = (yy - H * 0.28) / (H * 0.55)
        d = np.clip(np.sqrt(dx * dx + dy * dy), 0, 1)
        r = (18 * (1 - d) + 3 * d).astype(np.uint8)
        g = (30 * (1 - d) + 5 * d).astype(np.uint8)
        b = (64 * (1 - d) + 14 * d).astype(np.uint8)
        a = np.full((H, W), 255, dtype=np.uint8)
        _BG_BASE = Image.fromarray(np.dstack([r, g, b, a]), mode="RGBA")
    return _BG_BASE.copy()


def draw_source_pill(draw, box, label: str, accent=(255, 214, 10)):
    x0, y0, x1, y1 = box
    font = get_font(FONT_HEAVY, 24)
    tw = draw.textlength(label, font=font)
    pw = int(tw + 34)
    draw_rounded_box(draw, [x1 - pw - 16, y1 - 54, x1 - 16, y1 - 14], 12, fill=(2, 6, 23, 225), outline=(*accent, 255), width=2)
    draw.text((x1 - pw + 1, y1 - 46), label, font=font, fill=(*accent, 255))


# =============================================================================
# MASTER FRAME RENDERER (100% REAL INTERNET FOOTAGE!)
# =============================================================================

def render_frame_rgb(global_frame: int) -> bytes:
    img = get_bg_base()
    draw = ImageDraw.Draw(img, "RGBA")
    beat_pulse, energy = get_beat_pulse(global_frame)

    if beat_pulse > 0.05:
        rad = int(340 + beat_pulse * 120)
        draw.ellipse([W // 2 - rad, 780 - rad, W // 2 + rad, 780 + rad], fill=(0, 240, 255, int(26 * beat_pulse)))

    sc = SCENES[-1]
    for s in SCENES:
        if s["startFrame"] <= global_frame < s["startFrame"] + s["durationInFrames"]:
            sc = s
            break
    lf = global_frame - sc["startFrame"]
    progress = lf / max(1, sc["durationInFrames"])
    sid = sc["id"]

    # ---- SCENE 0: HOOK (Fast 4-era REAL footage beat montage!) ----
    if sid == "hook":
        phase = (lf // 42) % 4
        draw_top_bar(draw, phase, "2024 → 2026.12 · 史诗演变", beat_pulse)

        draw_rounded_box(draw, [315, 258, 765, 314], 14, fill=(255, 214, 10, 255))
        draw_centered_text(draw, W / 2, 268, "GPT-6.3 ASTRA 登顶", get_font(FONT_HEAVY, 32), (5, 8, 22, 255))
        draw_centered_text(draw, W / 2, 340, "鹈鹕骑车动画", get_font(FONT_DISPLAY, 98), (255, 255, 255, 255), stroke_width=4, stroke_fill=(5, 8, 22, 255))
        draw_centered_text(draw, W / 2, 452, "大模型演变史", get_font(FONT_DISPLAY, 98), (0, 240, 255, 255), stroke_width=4, stroke_fill=(5, 8, 22, 255))

        pad = int(beat_pulse * 9)
        sbox = (54 - pad, 595 - pad, W - 54 + pad, 1215 + pad)
        zoom = 1.02 + beat_pulse * 0.04
        if phase == 0:
            paste_media_rounded(img, get_static_img("simon2025_pel_03.jpeg"), sbox, 28, mode="contain", zoom=1.0, bg_color=(12, 16, 30))
            lbl = "2024 · Llama 3.3 实测原图"
        elif phase == 1:
            paste_media_rounded(img, get_static_img("blog_2025_gpt5_img_0.png"), sbox, 28, mode="contain", zoom=1.04, bg_color=(255, 255, 255))
            lbl = "2025 · GPT-5 首次蹬踏板"
        elif phase == 2:
            paste_media_rounded(img, get_clip_frame("fable51_html", lf), sbox, 28, mode="cover", zoom=zoom)
            lbl = "2026 · HTML 动态动画"
        else:
            paste_media_rounded(img, get_clip_frame("gpt63_cosmic_b", lf), sbox, 28, mode="cover", zoom=zoom)
            lbl = "2026.12 · GPT-6.3 Astra 实录"

        draw_rounded_box(draw, sbox, 28, outline=(0, 240, 255, int(190 + beat_pulse * 65)), width=4)
        draw_source_pill(draw, sbox, lbl, accent=(255, 214, 10))
        draw_equalizer(draw, 1300, global_frame, energy, beat_pulse)

    # ---- SCENE 1: 2024.10 ORIGIN (Real SVG Explainer Video + 3 Challenge Cards) ----
    elif sid == "origin_2024":
        draw_top_bar(draw, 0, sc["era"], beat_pulse)
        draw_scene_title(draw, sc["title"], sc["subtitleTag"], lf)

        # Real SVG geometry explainer video clip!
        vbox = (54, 412, W - 54, 772)
        paste_media_rounded(img, get_clip_frame("bili_why_svg", lf), vbox, 24, mode="cover", zoom=1.02)
        draw_rounded_box(draw, vbox, 24, outline=(56, 189, 248, 200), width=3)
        draw_source_pill(draw, vbox, "Simon Willison · 2024.10 SVG 盲写测试", accent=(56, 189, 248))

        cards = [
            ("01", "盲写 SVG 坐标", "纯文本模型看不见画面，全凭脑内空间计算"),
            ("02", "自行车几何地狱", "双轮、三角车架、链条、车把极易错位"),
            ("03", "跨物种反物理", "长喙大喉囊的巨鸟怎么稳稳踩上踏板？"),
        ]
        for idx, (num, title, desc) in enumerate(cards):
            t = ease_out_back((lf - 35 - idx * 45) / 18.0)
            if t <= 0.01:
                continue
            cy0 = 804 + idx * 188
            dx = int((1.0 - t) * -90)
            draw_rounded_box(draw, [54 + dx, cy0, W - 54 + dx, cy0 + 164], 22, fill=(15, 23, 42, 238), outline=(255, 214, 10, 155), width=2)
            draw_rounded_box(draw, [80 + dx, cy0 + 38, 168 + dx, cy0 + 126], 16, fill=(255, 214, 10, 255))
            draw_centered_text(draw, 124 + dx, cy0 + 54, num, get_font(FONT_DISPLAY, 46), (5, 8, 22, 255))
            draw.text((196 + dx, cy0 + 32), title, font=get_font(FONT_HEAVY, 36), fill=(255, 214, 10, 255))
            draw.text((196 + dx, cy0 + 88), desc, font=get_font(FONT_HEAVY, 25), fill=(203, 213, 225, 240))

    # ---- SCENE 2: 2024 PICASSO 2x2 (100% REAL 2024 LLM outputs + live 12-model grid!) ----
    elif sid == "era_2024_picasso":
        draw_top_bar(draw, 0, sc["era"], beat_pulse)
        draw_scene_title(draw, sc["title"], sc["subtitleTag"], lf, accent=(248, 113, 113))

        items = [
            ("img", "simon2025_pel_02.jpeg", "AWS Nova", "抽象几何块", 8),
            ("img", "simon2025_pel_03.jpeg", "Llama 3.3", "车轮离家出走", 60),
            ("img", "simon2025_pel_04.jpeg", "DeepSeek V3", "鸟车初现雏形", 120),
            ("clip", "bili_12grid", "12大模型同屏", "早期翻车合集", 175),
        ]
        cw, ch = 472, 430
        for idx, (kind, ref, name, roast, delay) in enumerate(items):
            t = ease_out_back((lf - delay) / 16.0)
            if t <= 0.01:
                continue
            col_i, row_i = idx % 2, idx // 2
            bx0 = 52 + col_i * (cw + 32)
            by0 = 425 + row_i * (ch + 30)
            draw_rounded_box(draw, [bx0, by0, bx0 + cw, by0 + ch], 24, fill=(15, 23, 42, 245), outline=(248, 113, 113, 170), width=2)
            ibox = (bx0 + 14, by0 + 14, bx0 + cw - 14, by0 + 340)
            if kind == "img":
                paste_media_rounded(img, get_static_img(ref), ibox, 16, mode="cover", zoom=1.03 + beat_pulse * 0.02)
            else:
                paste_media_rounded(img, get_clip_frame(ref, lf), ibox, 16, mode="cover", zoom=1.02)
            draw.text((bx0 + 20, by0 + 362), name, font=get_font(FONT_HEAVY, 27), fill=(255, 255, 255, 255))
            draw_rounded_box(draw, [bx0 + cw - 208, by0 + 356, bx0 + cw - 14, by0 + 404], 12, fill=(239, 68, 68, 65), outline=(248, 113, 113, 240), width=2)
            draw_centered_text(draw, bx0 + cw - 111, by0 + 366, roast, get_font(FONT_HEAVY, 22), (252, 165, 165, 255))

    # ---- SCENE 3: 2025 REASONING (REAL DeepSeek-R1 -> Claude 3.7 Double-Bike -> GPT-5!) ----
    elif sid == "era_2025_reasoning":
        if progress < 0.30:
            stage_img, bgc = "simon2025_pel_05.jpeg", (15, 23, 42)
            badge, desc, col = "2025.01 · DeepSeek-R1 实测原图", "开源推理觉醒 · 车架首次清晰成形，鸟还站在旁边", (56, 189, 248)
        elif progress < 0.56:
            stage_img, bgc = "simon2025_pel_07.jpeg", (15, 23, 42)
            badge, desc, col = "2025.02 · Claude 3.7 Sonnet 原图", "脑洞叠出“大小双车”强行解决体型比例难题", (192, 132, 252)
        else:
            stage_img, bgc = "blog_2025_gpt5_img_0.png", (255, 255, 255)
            badge, desc, col = "2025.08 · GPT-5 里程碑原图", "链条车架齐全 · 鹈鹕第一次真正踩上踏板开蹬！", (250, 204, 21)

        draw_top_bar(draw, 1, sc["era"], beat_pulse)
        draw_scene_title(draw, sc["title"], sc["subtitleTag"], lf, accent=col)

        sbox = (54, 425, W - 54, 1040)
        kb_zoom = 1.0 + 0.06 * ((lf % 180) / 180.0) + beat_pulse * 0.02
        paste_media_rounded(img, get_static_img(stage_img), sbox, 26, mode="contain", zoom=kb_zoom, bg_color=bgc)
        draw_rounded_box(draw, sbox, 26, outline=(*col, 235), width=4)
        draw_source_pill(draw, sbox, "Simon Willison 实测原图", accent=col)

        draw_rounded_box(draw, [54, 1072, W - 54, 1236], 24, fill=(15, 23, 42, 240), outline=(*col, 235), width=3)
        draw.text((86, 1098), badge, font=get_font(FONT_HEAVY, 35), fill=(*col, 255))
        draw.text((86, 1158), desc, font=get_font(FONT_HEAVY, 27), fill=(226, 232, 240, 245))

        if progress > 0.74:
            draw_rounded_box(draw, [54, 1264, W - 54, 1344], 20, fill=(88, 28, 135, 185), outline=(192, 132, 252, 245), width=2)
            draw.text((86, 1286), "2025.10 社区开卷 POV-Ray 3D 光追 · Opus 4.5 / GPT-5.2", font=get_font(FONT_HEAVY, 27), fill=(255, 255, 255, 255))

    # ---- SCENE 4: 2026 ANIMATED HTML & RIVALS (REAL Fable 5.1 & Coastal Commuter MP4!) ----
    elif sid == "era_2026_animation":
        draw_top_bar(draw, 2, sc["era"], beat_pulse)
        draw_scene_title(draw, sc["title"], sc["subtitleTag"], lf, accent=(56, 189, 248))

        vbox = (54, 418, W - 54, 988)
        if progress < 0.48:
            paste_media_rounded(img, get_clip_frame("fable51_html", lf), vbox, 26, mode="cover", zoom=1.02 + beat_pulse * 0.02)
            vlbl = "2026 实录 · Claude Fable 5.1 动态 HTML"
        elif progress < 0.78:
            paste_media_rounded(img, get_clip_frame("bili_coastal_2026", lf), vbox, 26, mode="cover", zoom=1.02)
            vlbl = "2026 实录 · 12大主流模型动态骑行"
        else:
            paste_media_rounded(img, get_static_img("blog_2026_astra_img_0.jpg"), vbox, 26, mode="contain", zoom=1.04, bg_color=(255, 255, 255))
            vlbl = "2026.09 · GPT-6 Astra 推理档位实测网格"

        draw_rounded_box(draw, vbox, 26, outline=(56, 189, 248, 225), width=3)
        draw_source_pill(draw, vbox, vlbl, accent=(56, 189, 248))

        rivals = [
            ("GPT-6 Astra (Max)", 94, "双腿稳跨车架 · Low档<$0.10", (255, 214, 10)),
            ("Claude Opus 5.5", 89, "精致构图与结构稳健", (192, 132, 252)),
            ("DeepSeek-V4.1-Flash", 86, "真正流畅上路骑行", (56, 189, 248)),
            ("Gemini 4 Neon", 85, "多帧动画与色彩出众", (52, 211, 153)),
        ]
        for idx, (name, score, note, col) in enumerate(rivals):
            t = ease_out_cubic((lf - 40 - idx * 26) / 22.0)
            ry = 1018 + idx * 96
            draw_rounded_box(draw, [54, ry, W - 54, ry + 82], 18, fill=(15, 23, 42, 235), outline=(*col, 135), width=2)
            draw.text((78, ry + 14), name, font=get_font(FONT_MONO, 24), fill=(255, 255, 255, 255))
            draw.text((W - 445, ry + 14), note, font=get_font(FONT_HEAVY, 23), fill=(*col, 255))
            bx0, bx1 = 78, W - 78
            draw.rounded_rectangle([bx0, ry + 56, bx1, ry + 68], radius=6, fill=(255, 255, 255, 32))
            fill_w = int((bx1 - bx0) * (score / 100.0) * t)
            if fill_w > 6:
                draw.rounded_rectangle([bx0, ry + 56, bx0 + fill_w, ry + 68], radius=6, fill=(*col, 255))

    # ---- SCENE 5: 2026.12.11 GPT-6.3 ASTRA PART 1 (REAL 107KB Code Cosmic Pelican MP4!) ----
    elif sid == "era_2026_gpt63_part1":
        draw_top_bar(draw, 3, sc["era"], beat_pulse)
        draw_scene_title(draw, sc["title"], sc["subtitleTag"], lf, accent=(255, 214, 10))

        pad = int(beat_pulse * 8)
        sbox = (54 - pad, 420 - pad, W - 54 + pad, 1025 + pad)
        if progress < 0.50:
            paste_media_rounded(img, get_clip_frame("gpt63_cosmic_a", lf), sbox, 28, mode="cover", zoom=1.04 + beat_pulse * 0.03)
            lbl = "GPT-6.3 Astra 实录 · 107KB纯代码动画"
        else:
            paste_media_rounded(img, get_clip_frame("gpt63_cosmic_b", lf), sbox, 28, mode="cover", zoom=1.04 + beat_pulse * 0.03)
            lbl = "GPT-6.3 Astra 实录 · 穿越星海与极光"

        bcol = (255, 214, 10, 255) if beat_pulse > 0.35 else (0, 240, 255, 235)
        draw_rounded_box(draw, sbox, 28, outline=bcol, width=4)
        draw_source_pill(draw, sbox, lbl, accent=(255, 214, 10))

        stats = [("24 小时", "持续深度推理"), ("原生音视频", "非字幕直读理解"), ("WebDev #1", "LMArena 登顶")]
        sw = (W - 108 - 36) / 3
        for idx, (k, v) in enumerate(stats):
            t = ease_out_back((lf - 30 - idx * 20) / 16.0)
            if t <= 0.01:
                continue
            sx0 = 54 + idx * (sw + 18)
            draw_rounded_box(draw, [sx0, 1066, sx0 + sw, 1216], 22, fill=(15, 23, 42, 235), outline=(255, 214, 10, 165), width=2)
            draw_centered_text(draw, sx0 + sw / 2, 1094, k, get_font(FONT_HEAVY, 34), (255, 214, 10, 255))
            draw_centered_text(draw, sx0 + sw / 2, 1154, v, get_font(FONT_HEAVY, 23), (203, 213, 225, 240))

        draw_equalizer(draw, 1308, global_frame, energy, beat_pulse, color=(255, 214, 10))

    # ---- SCENE 6: 2026.12 GPT-6.3 ASTRA PART 2 (REAL Blender + C++ 6000-Miles + Breakdown MP4s!) ----
    elif sid == "era_2026_gpt63_part2":
        draw_top_bar(draw, 3, sc["era"], beat_pulse)
        draw_scene_title(draw, sc["title"], sc["subtitleTag"], lf, accent=(0, 240, 255))

        vbox = (54, 412, W - 54, 756)
        if progress < 0.34:
            paste_media_rounded(img, get_clip_frame("gpt63_blender_3d", lf), vbox, 24, mode="cover", zoom=1.03)
            vlbl = "实录 · GPT-6.3 驱动 Blender 3D 动画"
        elif progress < 0.70:
            paste_media_rounded(img, get_clip_frame("gpt63_slop_pelican", lf), vbox, 24, mode="cover", zoom=1.02 + beat_pulse * 0.02)
            vlbl = "实录 · Simon 1635行 C++ 引擎鹈鹕动画"
        else:
            paste_media_rounded(img, get_clip_frame("gpt63_cpp_breakdown", lf), vbox, 24, mode="cover", zoom=1.02)
            vlbl = "实录 · C++ 分层抠图与形变引擎拆解"

        draw_rounded_box(draw, vbox, 24, outline=(0, 240, 255, 225), width=3)
        draw_source_pill(draw, vbox, vlbl, accent=(0, 240, 255))

        feats = [
            ("BLENDER 5.2 CYCLES · 全3D渲染", "77次工具调用 · 252帧 1080p 海滨动画", "Codex 单次运行 61.6 分钟，build.py 全自动生成羽毛与链条", (56, 189, 248), 10),
            ("SIMON WILLISON 实测 · 代码造视频", "手搓 1,635 行 C++ 定制动画引擎", "tears.h 流体 + cycling.h 腿部形变 + 660 行 Python 作曲配音", (255, 214, 10), 175),
            ("THREE.JS · 浏览器开放世界", "一句话跑出「鹈鹕版 GTA」", "48 辆车同屏穿梭、昼夜切换与触控操作，浏览器直接开玩！", (244, 114, 182), 360),
        ]
        for idx, (tag, title, detail, col, delay) in enumerate(feats):
            t = ease_out_back((lf - delay) / 18.0)
            if t <= 0.01:
                continue
            fy = 784 + idx * 198
            dy = int((1.0 - t) * 45)
            draw_rounded_box(draw, [54, fy + dy, W - 54, fy + 178 + dy], 24, fill=(9, 14, 32, 242), outline=(*col, 235), width=3)
            draw.text((84, fy + 20 + dy), tag, font=get_font(FONT_HEAVY, 22), fill=(*col, 255))
            draw.text((84, fy + 58 + dy), title, font=get_font(FONT_HEAVY, 34), fill=(255, 255, 255, 255))
            draw.text((84, fy + 114 + dy), detail, font=get_font(FONT_HEAVY, 24), fill=(203, 213, 225, 240))

    # ---- SCENE 7: OUTRO (2x2 REAL Full-History Side-by-Side Comparison!) ----
    else:
        draw_top_bar(draw, 3, sc["era"], beat_pulse)
        draw_scene_title(draw, sc["title"], sc["subtitleTag"], lf, accent=(255, 214, 10))

        cw, ch = 472, 340
        grid_items = [
            ("2024 · Llama 3 抽象碎片", (248, 113, 113)),
            ("2025 · GPT-5 矢量蹬车", (56, 189, 248)),
            ("2026 · Fable 5.1 动态HTML", (52, 211, 153)),
            ("GPT-6.3 · 代码造世界", (255, 214, 10)),
        ]
        for idx, (label, col) in enumerate(grid_items):
            col_i, row_i = idx % 2, idx // 2
            bx0 = 52 + col_i * (cw + 32)
            by0 = 425 + row_i * (ch + 24)
            draw_rounded_box(draw, [bx0, by0, bx0 + cw, by0 + ch], 22, fill=(11, 17, 32, 245), outline=(*col, 235), width=3)
            ibox = (bx0 + 12, by0 + 12, bx0 + cw - 12, by0 + 278)
            if idx == 0:
                paste_media_rounded(img, get_static_img("simon2025_pel_03.jpeg"), ibox, 14, mode="cover", zoom=1.05)
            elif idx == 1:
                paste_media_rounded(img, get_static_img("blog_2025_gpt5_img_0.png"), ibox, 14, mode="contain", zoom=1.02, bg_color=(255, 255, 255))
            elif idx == 2:
                paste_media_rounded(img, get_clip_frame("fable51_html", lf), ibox, 14, mode="cover", zoom=1.04)
            else:
                paste_media_rounded(img, get_clip_frame("gpt63_cosmic_b", lf), ibox, 14, mode="cover", zoom=1.06)
            draw_centered_text(draw, bx0 + cw / 2, by0 + 292, label, get_font(FONT_HEAVY, 26), (*col, 255))

        pad = int(beat_pulse * 8)
        draw_rounded_box(draw, [64 - pad, 1175 - pad, W - 64 + pad, 1265 + pad], 45, fill=(255, 214, 10, 255))
        draw_centered_text(draw, W / 2, 1200, "评论区聊聊：下一代 AI 还能怎么玩？ · 关注我", get_font(FONT_HEAVY, 32), (5, 8, 22, 255))

    # ---- KINETIC SUBTITLES ----
    for cap in sc["captions"]:
        if cap["startFrame"] <= lf < cap["endFrame"]:
            draw_highlighted_caption(draw, cap["text"], sc["highlights"], lf - cap["startFrame"])
            break

    # ---- TRANSITION FLASH ----
    if lf < 7:
        flash_a = int(145 * (1.0 - lf / 7.0))
        draw.rectangle([0, 0, W, H], fill=(255, 255, 255, flash_a))

    # ---- BOTTOM PROGRESS BAR ----
    draw.rounded_rectangle([54, H - 46, W - 54, H - 38], radius=4, fill=(255, 255, 255, 40))
    pw = int((W - 108) * (global_frame / max(1, TOTAL_FRAMES)))
    if pw > 4:
        draw.rounded_rectangle([54, H - 46, 54 + pw, H - 38], radius=4, fill=(0, 240, 255, 255))

    return img.convert("RGB").tobytes()


# =============================================================================
# 3:4 DOUYIN COVER WITH REAL FOOTAGE (1080x1440)
# =============================================================================

def render_cover():
    cw, ch = 1080, 1440
    yy, xx = np.mgrid[0:ch, 0:cw]
    dx = (xx - cw * 0.5) / (cw * 0.65)
    dy = (yy - ch * 0.35) / (ch * 0.55)
    d = np.clip(np.sqrt(dx * dx + dy * dy), 0, 1)
    r = (30 * (1 - d) + 5 * d).astype(np.uint8)
    g = (24 * (1 - d) + 8 * d).astype(np.uint8)
    b = (74 * (1 - d) + 22 * d).astype(np.uint8)
    img = Image.fromarray(np.dstack([r, g, b, np.full((ch, cw), 255, dtype=np.uint8)]), mode="RGBA")
    draw = ImageDraw.Draw(img, "RGBA")

    draw_rounded_box(draw, [54, 58, 490, 126], 16, fill=(255, 214, 10, 255))
    draw_centered_text(draw, 272, 74, "2024 → 2026.12 实录对比", get_font(FONT_HEAVY, 32), (5, 8, 22, 255))
    draw.text((710, 74), "GPT-6.3 ASTRA", font=get_font(FONT_MONO, 34), fill=(0, 240, 255, 255))

    draw_centered_text(draw, cw / 2, 168, "鹈鹕骑车演变史", get_font(FONT_DISPLAY, 122), (255, 255, 255, 255), stroke_width=6, stroke_fill=(2, 6, 23, 255))
    draw_centered_text(draw, cw / 2, 314, "GPT-6.3 登顶！", get_font(FONT_DISPLAY, 118), (255, 214, 10, 255), stroke_width=6, stroke_fill=(2, 6, 23, 255))

    box_l = (54, 490, 524, 1190)
    box_r = (556, 490, 1026, 1190)
    # Left: Real 2024 abstract pelican (Llama 3.3 405B canvas cropped cleanly without slide header)
    l_src = get_static_img("simon2025_pel_03.jpeg")
    l_sw, l_sh = l_src.size
    l_crop = l_src.crop((0, int(l_sh * 0.40), int(l_sw * 0.46), l_sh))
    paste_media_rounded(img, l_crop, box_l, 26, mode="contain", zoom=0.96, bg_color=(255, 255, 255))

    # Right: Real GPT-6.3 Astra cosmic pelican framed dead-center on the bird & bike
    r_src = get_clip_frame("gpt63_cosmic_b", 220)
    r_sw, r_sh = r_src.size
    r_crop = r_src.crop((int(r_sw * 0.08), 0, int(r_sw * 0.62), r_sh))
    paste_media_rounded(img, r_crop, box_r, 26, mode="cover", zoom=1.02)

    draw_rounded_box(draw, box_l, 26, outline=(248, 113, 113, 255), width=5)
    draw_rounded_box(draw, box_r, 26, outline=(255, 214, 10, 255), width=5)

    draw_rounded_box(draw, [76, 1106, 376, 1166], 12, fill=(239, 68, 68, 245))
    draw_centered_text(draw, 226, 1118, "2024 · 抽象翻车", get_font(FONT_HEAVY, 30), (255, 255, 255, 255))
    draw_rounded_box(draw, [578, 1106, 940, 1166], 12, fill=(255, 214, 10, 255))
    draw_centered_text(draw, 759, 1118, "GPT-6.3 · 纯代码封神", get_font(FONT_HEAVY, 30), (5, 8, 22, 255))

    draw_rounded_box(draw, [54, 1244, cw - 54, 1368], 22, fill=(15, 23, 42, 240), outline=(0, 240, 255, 190), width=3)
    draw.text((92, 1286), "1635行C++引擎", font=get_font(FONT_HEAVY, 34), fill=(248, 250, 252, 255))
    draw.text((426, 1286), "Blender 252帧", font=get_font(FONT_HEAVY, 34), fill=(255, 214, 10, 255))
    draw.text((764, 1286), "鹈鹕版GTA", font=get_font(FONT_HEAVY, 34), fill=(0, 240, 255, 255))

    out_cover = OUT_DIR / "cover.png"
    img.convert("RGB").save(out_cover, "PNG")
    print(f"Saved real-footage cover -> {out_cover}")


# =============================================================================
# MASTER AUDIO MIXER (SAME VERIFIED DOUYIN BGM + 8 EDGE-TTS + 17 SFX)
# =============================================================================

def decode_stereo_48k(path: Path, max_sec: float | None = None) -> np.ndarray:
    cmd = [FFMPEG, "-y", "-i", str(path)]
    if max_sec is not None:
        cmd += ["-t", str(max_sec)]
    cmd += ["-ac", "2", "-ar", "48000", "-f", "f32le", "-"]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
    return np.frombuffer(p.stdout, dtype=np.float32).reshape(-1, 2)


def mix_audio() -> Path:
    sr = 48000
    total_sec = TOTAL_FRAMES / FPS
    n_samples = int(math.ceil(total_sec * sr))
    mix = np.zeros((n_samples, 2), dtype=np.float32)

    bgm_path = ROOT / "public" / TL["bgmFile"]
    bgm = decode_stereo_48k(bgm_path, max_sec=total_sec + 1.0)
    if len(bgm) < n_samples:
        bgm = np.tile(bgm, (int(math.ceil(n_samples / len(bgm))), 1))
    bgm = bgm[:n_samples].copy()

    duck = np.full(n_samples, 0.30, dtype=np.float32)
    for sc in SCENES:
        s0 = int(((sc["startFrame"] + sc["voStartFrame"]) / FPS) * sr)
        s1 = int(((sc["startFrame"] + sc["voStartFrame"] + sc["voDurationFrames"]) / FPS) * sr)
        duck[max(0, s0) : min(n_samples, s1)] = 0.13
    k_len = int(0.22 * sr)
    duck = np.convolve(duck, np.ones(k_len, dtype=np.float32) / k_len, mode="same")
    fo = int(1.8 * sr)
    duck[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)
    mix += bgm * duck[:, None]

    for sc in SCENES:
        vo = decode_stereo_48k(ROOT / "public" / sc["audioFile"])
        start_s = int(((sc["startFrame"] + sc["voStartFrame"]) / FPS) * sr)
        end_s = min(n_samples, start_s + len(vo))
        if end_s > start_s:
            mix[start_s:end_s] += vo[: end_s - start_s] * 1.12

    for sc in SCENES:
        for sfx in sc["sfx"]:
            sfx_path = ROOT / "public" / sfx["file"]
            if not sfx_path.exists():
                continue
            arr = decode_stereo_48k(sfx_path)
            start_s = int(((sc["startFrame"] + sfx["frame"]) / FPS) * sr)
            end_s = min(n_samples, start_s + len(arr))
            if end_s > start_s:
                mix[start_s:end_s] += arr[: end_s - start_s] * float(sfx["volume"]) * 0.72

    peak = float(np.max(np.abs(mix)))
    if peak > 0.96:
        mix *= 0.96 / peak

    wav_path = OUT_DIR / "mixed_audio.wav"
    pcm16 = (np.clip(mix, -1.0, 1.0) * 32767.0).astype(np.int16)
    subprocess.run([FFMPEG, "-y", "-f", "s16le", "-ar", str(sr), "-ac", "2", "-i", "-", str(wav_path)],
                   input=pcm16.tobytes(), stderr=subprocess.DEVNULL, check=True)
    return wav_path


def main():
    t0 = time.time()
    print("Step 1: Extracting real internet video clip frames...")
    prepare_clip_caches()
    print(f"Step 2: Rendering real-footage cover ({time.time()-t0:.1f}s)...")
    render_cover()
    print(f"Step 3: Mixing Douyin BGM + Voiceovers + SFX ({time.time()-t0:.1f}s)...")
    wav_path = mix_audio()

    out_mp4 = OUT_DIR / "video.mp4"
    ffmpeg_cmd = [
        FFMPEG, "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
        "-i", str(wav_path),
        "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest",
        str(out_mp4),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    workers = min(8, os.cpu_count() or 4)
    print(f"Step 4: Compositing {TOTAL_FRAMES} frames ({TOTAL_FRAMES/FPS:.2f}s) with {workers} threads...")
    batch_size = 64
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for start in range(0, TOTAL_FRAMES, batch_size):
            end = min(TOTAL_FRAMES, start + batch_size)
            frames = list(ex.map(render_frame_rgb, range(start, end)))
            for raw in frames:
                proc.stdin.write(raw)
            if start % 512 == 0 or end == TOTAL_FRAMES:
                print(f"  Progress: {end}/{TOTAL_FRAMES} ({100.0*end/TOTAL_FRAMES:.1f}%) | elapsed={time.time()-t0:.1f}s", flush=True)

    proc.stdin.close()
    err = proc.stderr.read().decode(errors="ignore")
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg failed (rc={rc}):\n{err[-1500:]}")
    wav_path.unlink(missing_ok=True)
    size_mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"\nDONE! Rendered real-footage {out_mp4} ({size_mb:.2f} MB) in {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
