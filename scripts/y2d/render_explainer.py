#!/usr/bin/env python3
"""
火柴人科普短视频（9:16 抖音竖屏）渲染引擎。
严格遵循 PROJECT_RULES.md 抖音安全区布局：
- 顶部纯黑遮幅 (0~320px): 居中爆款中文钩子大标题（白描边+黑投影）
- 中间主画面区 (320~1540px, 1080x1220): 手绘火柴人插画 + 自动边缘背景延展 + 轻微推拉/微震动效 + 底部进度条
- 底部纯黑遮幅 (1540~1920px): 亮黄粗黑描边中文字幕（偏上居中避开抖音底部 UI）

用法:
  python3 src/render_explainer.py --script scripts_json/ep04_ancient_night.json
"""

import argparse
import json
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT_DIR / "output"
FONTS_DIR = ROOT_DIR / "assets" / "fonts"


def ep_output_dir(ep_id: str) -> Path:
    """返回单个作品的输出目录 output/<ep>/，并确保其存在。"""
    ep_dir = OUTPUT_DIR / ep_id
    ep_dir.mkdir(parents=True, exist_ok=True)
    return ep_dir

WIDTH, HEIGHT = 1080, 1920
TOP_BAR_H = 320
BOTTOM_BAR_H = 380
STAGE_Y = TOP_BAR_H
STAGE_H = HEIGHT - TOP_BAR_H - BOTTOM_BAR_H  # 1220
FPS = 30


def find_chinese_font() -> str:
    candidates = []
    if FONTS_DIR.exists():
        for ext in ("*.ttf", "*.otf", "*.ttc"):
            candidates.extend(sorted(FONTS_DIR.glob(ext)))
    mac_fallbacks = [
        Path("/System/Library/Fonts/STHeiti Medium.ttc"),
        Path("/System/Library/Fonts/Hiragino Sans GB.ttc"),
        Path("/System/Library/Fonts/STHeiti Light.ttc"),
    ]
    candidates.extend(mac_fallbacks)
    for path in candidates:
        if path.exists():
            return str(path)
    raise FileNotFoundError("未找到可用的中文字体")


def fit_title_font(font_path: str, text: str, max_width: int, start_size: int = 100, min_size: int = 56) -> ImageFont.FreeTypeFont:
    dummy = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    for size in range(start_size, min_size - 1, -4):
        font = ImageFont.truetype(font_path, size)
        bbox = dummy.textbbox((0, 0), text, font=font, stroke_width=8)
        if bbox[2] - bbox[0] <= max_width:
            return font
    return ImageFont.truetype(font_path, min_size)


def draw_outlined_text(
    draw: ImageDraw.ImageDraw,
    pos: tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: str,
    stroke_fill: str,
    stroke_width: int,
    shadow: bool = False,
    anchor: str = "mm",
) -> None:
    x, y = pos
    if shadow:
        draw.text(
            (x + 6, y + 6),
            text,
            font=font,
            fill="#000000",
            stroke_width=stroke_width,
            stroke_fill="#000000",
            anchor=anchor,
        )
    draw.text(
        (x, y),
        text,
        font=font,
        fill=fill,
        stroke_width=stroke_width,
        stroke_fill=stroke_fill,
        anchor=anchor,
    )


def wrap_chinese_text(text: str, font: ImageFont.FreeTypeFont, max_width: int, draw: ImageDraw.ImageDraw) -> list[str]:
    """均衡中文换行：避免出现单字孤行，优先按全角标点断句。"""
    if draw.textbbox((0, 0), text, font=font, stroke_width=6)[2] <= max_width:
        return [text]

    # 尝试 2 行均衡切分（优先在标点处切）
    best_split = None
    mid = len(text) // 2
    for idx in range(1, len(text)):
        if text[idx - 1] in "，。？！：；、":
            a, b = text[:idx], text[idx:]
            wa = draw.textbbox((0, 0), a, font=font, stroke_width=6)[2]
            wb = draw.textbbox((0, 0), b, font=font, stroke_width=6)[2]
            if wa <= max_width and wb <= max_width and len(b) >= 4:
                if best_split is None or abs(idx - mid) < abs(best_split - mid):
                    best_split = idx
    if best_split is not None:
        return [text[:best_split], text[best_split:]]

    # 否则按字数均衡分配到 2~3 行，杜绝 1~2 字孤行
    total_w = draw.textbbox((0, 0), text, font=font, stroke_width=6)[2]
    num_lines = max(2, math.ceil(total_w / (max_width * 0.92)))
    target_chars = math.ceil(len(text) / num_lines)
    lines, current = [], ""
    for ch in text:
        candidate = current + ch
        w = draw.textbbox((0, 0), candidate, font=font, stroke_width=6)[2]
        if (w > max_width or len(current) >= target_chars) and current:
            lines.append(current)
            current = ch
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def detect_row_bg_color(rgb: Image.Image, y: int) -> tuple[int, int, int]:
    w = rgb.width
    xs = [int(w * f) for f in (0.05, 0.2, 0.5, 0.8, 0.95)]
    arr = np.array([rgb.getpixel((x, y)) for x in xs])
    med = np.median(arr, axis=0).astype(int)
    return (int(med[0]), int(med[1]), int(med[2]))


def prepare_stage_image(img_path: Path) -> Image.Image:
    """将插画无裁切适配到 1160x1310 画布，顶部与底部分别延展各自边缘颜色实现无缝融合。"""
    src = Image.open(img_path).convert("RGB")
    top_col = detect_row_bg_color(src, min(6, src.height - 1))
    bot_col = detect_row_bg_color(src, max(0, src.height - 7))
    pad_w, pad_h = 1160, 1310
    canvas = Image.new("RGB", (pad_w, pad_h), top_col)
    cd = ImageDraw.Draw(canvas)
    cd.rectangle([0, pad_h // 2, pad_w, pad_h], fill=bot_col)

    scale = min(1140 / src.width, 1260 / src.height)
    new_w = int(round(src.width * scale))
    new_h = int(round(src.height * scale))
    resized = src.resize((new_w, new_h), Image.Resampling.LANCZOS)
    ox = (pad_w - new_w) // 2
    oy = (pad_h - new_h) // 2
    canvas.paste(resized, (ox, oy))
    return canvas


def crop_stage_frame(base_img: Image.Image, progress: float, elapsed: float, motion: str) -> Image.Image:
    """根据动效类型从 1160x1310 预渲染图裁切 1080x1220 舞台帧。"""
    bw, bh = base_img.size
    scale = 1.0
    dx, dy = 0.0, 0.0

    if motion == "zoom_in":
        scale = 1.0 + 0.045 * progress
    elif motion == "zoom_out":
        scale = 1.045 - 0.045 * progress
    elif motion == "pan_right":
        scale = 1.03
        dx = -16.0 + 32.0 * progress
    elif motion == "shake_subtle":
        scale = 1.03
        if elapsed < 0.35:
            decay = 1.0 - (elapsed / 0.35)
            dx = math.sin(elapsed * 55.0) * 14.0 * decay
            dy = math.cos(elapsed * 48.0) * 10.0 * decay

    crop_w = WIDTH / scale
    crop_h = STAGE_H / scale
    cx = bw / 2.0 + dx
    cy = bh / 2.0 + dy

    left = max(0.0, min(bw - crop_w, cx - crop_w / 2.0))
    top = max(0.0, min(bh - crop_h, cy - crop_h / 2.0))
    cropped = base_img.crop((left, top, left + crop_w, top + crop_h))
    return cropped.resize((WIDTH, STAGE_H), Image.Resampling.BILINEAR)


def get_audio_duration(audio_path: Path) -> float:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(proc.stdout.strip())


def write_publish_txt(data: dict, out_txt: Path) -> None:
    pub = data.get("publish", {})
    src = data.get("source_video", {})
    tags = " ".join(pub.get("hashtags", []))
    lines = [
        f"【抖音标题】\n{pub.get('douyin_title', data.get('title', ''))}\n",
        f"【正文文案】\n{pub.get('douyin_desc', '')}\n",
        f"【推荐话题】\n{tags}\n",
        f"【灵感来源】\n{src.get('author', '')} - {src.get('title', '')} ({src.get('url', '')})\n",
    ]
    out_txt.write_text("\n".join(lines), encoding="utf-8")


def render_video(script_path: Path, speed: float = 1.0) -> Path:
    data = json.loads(script_path.read_text(encoding="utf-8"))
    ep_id = data["episode_id"]
    audio_rel = data.get("audio_path") or data.get("audio") or f"input_audio/{ep_id}_zh.wav"
    audio_path = ROOT_DIR / audio_rel
    if not audio_path.exists():
        raise FileNotFoundError(f"找不到音频文件: {audio_path}")

    segments = [
        {**s, "start": s["start"] / speed, "end": s["end"] / speed}
        for s in data["segments"]
    ]
    duration = max(get_audio_duration(audio_path) / speed, max(s["end"] for s in segments) + 0.25)
    total_frames = int(math.ceil(duration * FPS))

    font_path = find_chinese_font()
    title_text = data.get("title", "")
    title_color = data.get("title_color", "#FFD000")
    watermark = (data.get("watermark") or "").strip()
    title_font = fit_title_font(font_path, title_text, max_width=WIDTH - 100, start_size=102, min_size=58)
    sub_font = ImageFont.truetype(font_path, 58)
    wm_font = ImageFont.truetype(font_path, 30)

    # 预加载所有分镜图片
    prepared_imgs: dict[int, Image.Image] = {}
    for seg in segments:
        img_path = ROOT_DIR / seg["image"]
        if not img_path.exists():
            raise FileNotFoundError(f"缺少分镜图片: {img_path}")
        prepared_imgs[seg["id"]] = prepare_stage_image(img_path)

    # 预渲染静态顶栏（含大标题与可选水印）
    header_bar = Image.new("RGB", (WIDTH, TOP_BAR_H), (0, 0, 0))
    hd = ImageDraw.Draw(header_bar)
    if watermark:
        hd.text((40, 36), watermark, font=wm_font, fill=(180, 180, 180))
    if title_text:
        draw_outlined_text(
            hd,
            (WIDTH // 2, 185),
            title_text,
            title_font,
            fill=title_color,
            stroke_fill="#FFFFFF",
            stroke_width=8,
            shadow=True,
            anchor="mm",
        )

    # 预渲染每句字幕底栏（避免逐帧重排文字）
    sub_bars: dict[int, Image.Image] = {}
    sub_color = data.get("characters", {}).get("narrator", {}).get("subtitle_color", "#FFE600")
    for seg in segments:
        bar = Image.new("RGB", (WIDTH, BOTTOM_BAR_H), (0, 0, 0))
        sd = ImageDraw.Draw(bar)
        lines = wrap_chinese_text(seg["text"], sub_font, max_width=WIDTH - 144, draw=sd)
        line_h = 78
        start_y = 95 if len(lines) <= 2 else 65
        for i, line in enumerate(lines[:3]):
            draw_outlined_text(
                sd,
                (WIDTH // 2, start_y + i * line_h),
                line,
                sub_font,
                fill=sub_color,
                stroke_fill="#000000",
                stroke_width=6,
                shadow=False,
                anchor="mm",
            )
        sub_bars[seg["id"]] = bar
    empty_sub_bar = Image.new("RGB", (WIDTH, BOTTOM_BAR_H), (0, 0, 0))

    ep_output_dir(ep_id)
    out_mp4 = ep_output_dir(ep_id) / f"{ep_id}.mp4"

    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{WIDTH}x{HEIGHT}",
        "-r", str(FPS),
        "-i", "-",
        "-i", str(audio_path),
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-af", f"atempo={speed:.3f},loudnorm=I=-14:TP=-1.5:LRA=11" if abs(speed - 1.0) > 1e-3 else "loudnorm=I=-14:TP=-1.5:LRA=11",
        "-shortest",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    preview_indices = {
        int(total_frames * 0.015): ep_output_dir(ep_id) / f"{ep_id}_preview_01.jpg",
        int(total_frames * 0.45): ep_output_dir(ep_id) / f"{ep_id}_preview_02.jpg",
        int(total_frames * 0.90): ep_output_dir(ep_id) / f"{ep_id}_preview_03.jpg",
    }

    seg_idx = 0
    for frame_i in range(total_frames):
        t = frame_i / FPS
        while seg_idx + 1 < len(segments) and t >= segments[seg_idx + 1]["start"]:
            seg_idx += 1
        seg = segments[seg_idx]

        seg_dur = max(0.01, seg["end"] - seg["start"])
        elapsed = max(0.0, t - seg["start"])
        progress = min(1.0, elapsed / seg_dur)

        frame = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
        frame.paste(header_bar, (0, 0))

        stage = crop_stage_frame(prepared_imgs[seg["id"]], progress, elapsed, seg.get("motion", "zoom_in"))
        frame.paste(stage, (0, STAGE_Y))

        # 舞台底部纤细金色进度条
        prog_w = int(WIDTH * (frame_i / max(1, total_frames - 1)))
        if prog_w > 0:
            fd = ImageDraw.Draw(frame)
            fd.rectangle([0, STAGE_Y + STAGE_H - 6, WIDTH, STAGE_Y + STAGE_H], fill=(35, 35, 35))
            fd.rectangle([0, STAGE_Y + STAGE_H - 6, prog_w, STAGE_Y + STAGE_H], fill=(255, 208, 0))

        # 仅在台词发声窗口及短暂延续内显示字幕
        if t <= seg["end"] + 0.25:
            frame.paste(sub_bars[seg["id"]], (0, STAGE_Y + STAGE_H))
        else:
            frame.paste(empty_sub_bar, (0, STAGE_Y + STAGE_H))

        if frame_i in preview_indices:
            frame.save(preview_indices[frame_i], quality=90)

        proc.stdin.write(frame.tobytes())

    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"FFmpeg 渲染失败，退出码: {ret}")

    pub_txt = ep_output_dir(ep_id) / f"{ep_id}_publish.txt"
    write_publish_txt(data, pub_txt)
    print(f"[OK] 视频已渲染完成: {out_mp4} ({duration:.2f}s, {total_frames} frames)")
    print(f"[OK] 抖音发布文案已生成: {pub_txt}")
    return out_mp4


def main() -> None:
    parser = argparse.ArgumentParser(description="渲染 9:16 抖音火柴人科普短视频")
    parser.add_argument("--script", required=True, help="分镜 JSON 路径")
    parser.add_argument("--speed", type=float, default=1.0, help="无变调语速倍率（如 1.08）")
    args = parser.parse_args()
    render_video(Path(args.script), speed=args.speed)


if __name__ == "__main__":
    main()
