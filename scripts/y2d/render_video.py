#!/usr/bin/env python3
"""
Step 4: 严格遵循 PROJECT_RULES.md 渲染 1080x1920 抖音中文纸片人短视频成片，
同步生成抖音发布文案 output/<ep>/<ep>_publish.txt，并导出 3 张关键帧截图供质检。

用法:
  python3 src/render_video.py --script scripts_json/ep01.json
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

# 画幅常量（见 PROJECT_RULES.md，适配抖音 9:16 竖屏）
WIDTH, HEIGHT = 1080, 1920
TOP_BAR_H = 320
BOTTOM_BAR_H = 380
STAGE_Y = TOP_BAR_H
STAGE_H = HEIGHT - TOP_BAR_H - BOTTOM_BAR_H  # 1220
FPS = 30


def find_chinese_font() -> str:
    """优先从 assets/fonts/ 加载免费商用中文字体，否则回退到 macOS 系统自带中文字体。"""
    candidates = []
    if FONTS_DIR.exists():
        for ext in ("*.ttf", "*.otf", "*.ttc"):
            candidates.extend(sorted(FONTS_DIR.glob(ext)))

    mac_fallbacks = [
        Path("/System/Library/Fonts/STHeiti Medium.ttc"),
        Path("/System/Library/Fonts/Hiragino Sans GB.ttc"),
        Path("/System/Library/Fonts/STHeiti Light.ttc"),
        Path("/System/Library/Fonts/Supplemental/Songti.ttc"),
    ]
    candidates.extend(mac_fallbacks)
    for path in candidates:
        if path.exists():
            return str(path)
    raise FileNotFoundError("未找到可用的中文字体，请将思源黑体/站酷酷黑/得意黑等字体放入 assets/fonts/")


def fit_title_font(font_path: str, text: str, max_width: int, start_size: int = 98, min_size: int = 56) -> ImageFont.FreeTypeFont:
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
    lines, current = [], ""
    for ch in text:
        candidate = current + ch
        bbox = draw.textbbox((0, 0), candidate, font=font, stroke_width=6)
        if bbox[2] - bbox[0] > max_width and current:
            lines.append(current)
            current = ch
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines[:3]


def load_resized_rgba(rel_path: str, max_w: int, max_h: int) -> Image.Image | None:
    full = ROOT_DIR / rel_path
    if not full.exists():
        return None
    img = Image.open(full).convert("RGBA")
    img.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
    return img


def generate_douyin_copy(data: dict, ep_id: str) -> Path:
    source = data.get("source", {})
    author = source.get("author", "")
    url = source.get("url", "")
    hook = data.get("hook_title", {}).get("text", "")
    tags = data.get("douyin_tags") or ["#搞笑动画", "#沙雕日常", "#反转", "#纸片人动画"]
    tag_str = " ".join(tags)

    lines = [
        "【抖音发布标题 / 正文】",
        f"{hook}，看到最后直接笑喷！😂 {tag_str}",
        "",
        "【封面大字建议】",
        hook,
        "",
        "【素材与灵感归档（可按需附在评论区或简介）】",
    ]
    if author:
        lines.append(f"灵感来源：{author}")
    if url:
        lines.append(f"参考链接：{url}")
    lines.append("配音：本地 VoiceStudio 中文合成")

    out_txt = ep_output_dir(ep_id) / f"{ep_id}_publish.txt"
    out_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_txt


def export_preview_frames(video_path: Path, ep_id: str, duration: float) -> list[Path]:
    timestamps = {
        "cover_1s": min(1.0, max(0.1, duration * 0.1)),
        "climax_mid": max(0.2, duration * 0.5),
        "ending": max(0.3, duration - 0.5),
    }
    saved = []
    for label, ts in timestamps.items():
        img_out = ep_output_dir(ep_id) / f"{ep_id}_preview_{label}.png"
        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            f"{ts:.2f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            str(img_out),
        ]
        subprocess.run(cmd, capture_output=True, check=True)
        saved.append(img_out)
    return saved


def render(script_path: Path) -> None:
    from moviepy import AudioFileClip, VideoClip

    data = json.loads(script_path.read_text(encoding="utf-8"))
    ep_id = data["episode_id"]
    audio_path = ROOT_DIR / data["source"]["audio_path"]
    if not audio_path.exists():
        raise FileNotFoundError(
            f"找不到中文配音文件: {audio_path}\n"
            f"请先运行: python3 src/tts_voicestudio.py synth --script {script_path}"
        )

    ep_output_dir(ep_id)
    font_path = find_chinese_font()
    hook_text = data.get("hook_title", {}).get("text", "")
    hook_color = data.get("hook_title", {}).get("color", "#9B30FF")
    title_font = fit_title_font(font_path, hook_text, max_width=WIDTH - 96) if hook_text else ImageFont.truetype(font_path, 96)
    sub_font = ImageFont.truetype(font_path, 60)
    wm_font = ImageFont.truetype(font_path, 26)

    # 预加载背景（铺满 1080x1220 主画面区）
    bg_path = ROOT_DIR / data.get("background", "")
    if bg_path.exists():
        bg_img = Image.open(bg_path).convert("RGBA").resize((WIDTH, STAGE_H), Image.Resampling.LANCZOS)
    else:
        bg_img = Image.new("RGBA", (WIDTH, STAGE_H), (242, 242, 242, 255))

    # 预加载角色贴图
    characters = data.get("characters", {})
    sprite_cache: dict[tuple[str, str], Image.Image] = {}
    for cid, cfg in characters.items():
        for emo, rel in cfg.get("sprites", {}).items():
            img = load_resized_rgba(rel, 540, 780)
            if img is not None:
                sprite_cache[(cid, emo)] = img

    segments = data.get("segments", [])
    watermark_text = (data.get("watermark") or "").strip()

    audio_clip = AudioFileClip(str(audio_path))
    duration = audio_clip.duration

    pos_x_map = {"left": int(WIDTH * 0.28), "center": int(WIDTH * 0.50), "right": int(WIDTH * 0.72)}

    def make_frame(t: float) -> np.ndarray:
        canvas = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 255))

        # 当前时间对应的台词分镜
        active_seg = None
        for seg in segments:
            if seg["start"] <= t <= seg["end"]:
                active_seg = seg
                break

        # 震动计算：出现反转/吐槽或震惊/流汗/愤怒时，前 0.3s 触发画面微震动
        shake_x, shake_y = 0, 0
        if active_seg:
            trigger_shake = bool(active_seg.get("shake")) or active_seg.get("emotion") in ("shock", "sweat", "angry")
            elapsed = t - active_seg["start"]
            if trigger_shake and 0.0 <= elapsed <= 0.3:
                shake_x = int(math.sin(elapsed * 90.0) * 14)
                shake_y = int(math.cos(elapsed * 110.0) * 10)

        # 绘制中间主画面区
        stage = Image.new("RGBA", (WIDTH, STAGE_H), (0, 0, 0, 255))
        stage.paste(bg_img, (shake_x, shake_y))

        speaker = active_seg["speaker"] if active_seg else None
        active_emo = active_seg.get("emotion", "normal") if active_seg else "normal"

        for cid, cfg in characters.items():
            is_speaking = cid == speaker
            emo = active_emo if is_speaking else "normal"
            sprite = sprite_cache.get((cid, emo)) or sprite_cache.get((cid, "normal"))
            if sprite is None:
                continue

            if is_speaking:
                # 说话角色放大 105% + 轻微弹跳关键帧
                scale = 1.05 + 0.01 * math.sin(t * 14.0)
                new_size = (int(sprite.width * scale), int(sprite.height * scale))
                draw_sprite = sprite.resize(new_size, Image.Resampling.LANCZOS)
                bounce_y = int(abs(math.sin(t * 10.0)) * -12)
            else:
                draw_sprite = sprite
                bounce_y = 0

            cx = pos_x_map.get(cfg.get("position", "center"), WIDTH // 2) + shake_x
            cy = STAGE_H - draw_sprite.height // 2 - 40 + bounce_y + shake_y
            stage.alpha_composite(draw_sprite, (cx - draw_sprite.width // 2, cy - draw_sprite.height // 2))

            # 若有装饰贴纸特效（流汗水滴/感叹号等），叠加在说话角色右上角
            if is_speaking and active_seg and active_seg.get("effect"):
                eff_img = load_resized_rgba(active_seg["effect"], 160, 160)
                if eff_img:
                    ex = cx + draw_sprite.width // 4
                    ey = cy - draw_sprite.height // 2 + 20
                    stage.alpha_composite(eff_img, (ex, ey))

        canvas.alpha_composite(stage, (0, STAGE_Y))
        draw = ImageDraw.Draw(canvas)

        # 左上角可选半透明中文水印
        if watermark_text:
            draw.text((28, 22), watermark_text, font=wm_font, fill=(255, 255, 255, 160))

        # 顶部中文钩子大标题（纯黑遮幅居中，8px 白色描边 + 黑色投影）
        if hook_text:
            draw_outlined_text(
                draw,
                (WIDTH // 2, TOP_BAR_H // 2 + 18),
                hook_text,
                font=title_font,
                fill=hook_color,
                stroke_fill="#FFFFFF",
                stroke_width=8,
                shadow=True,
                anchor="mm",
            )

        # 底部中文台词字幕（偏上居中，避开抖音底部标题/进度条；黄/白字 + 6px 黑色描边）
        if active_seg and active_seg.get("text"):
            sub_color = characters.get(speaker, {}).get("subtitle_color", "#FFE600")
            lines = wrap_chinese_text(active_seg["text"], sub_font, WIDTH - 140, draw)
            line_h = 78
            # 在 380px 底部黑边中偏上布局（距黑边顶部约 60px 起）以避开抖音底部 UI
            start_y = STAGE_Y + STAGE_H + 60 + line_h // 2
            for idx, line in enumerate(lines):
                draw_outlined_text(
                    draw,
                    (WIDTH // 2, start_y + idx * line_h),
                    line,
                    font=sub_font,
                    fill=sub_color,
                    stroke_fill="#000000",
                    stroke_width=6,
                    shadow=False,
                    anchor="mm",
                )

        return np.array(canvas.convert("RGB"))

    video = VideoClip(make_frame, duration=duration).with_audio(audio_clip)
    out_mp4 = ep_output_dir(ep_id) / f"{ep_id}_final.mp4"
    video.write_videofile(
        str(out_mp4),
        fps=FPS,
        codec="libx264",
        audio_codec="aac",
        preset="medium",
        threads=4,
    )

    publish_file = generate_douyin_copy(data, ep_id)
    previews = export_preview_frames(out_mp4, ep_id, duration)
    print(f"[OK] 抖音成片已输出: {out_mp4}")
    print(f"[OK] 抖音发布文案已输出: {publish_file}")
    print(f"[OK] 质检截图已输出: {[str(p) for p in previews]}")


def main():
    parser = argparse.ArgumentParser(description="渲染 1080x1920 抖音中文短视频成片")
    parser.add_argument("--script", required=True, type=Path, help="分镜 JSON 文件路径")
    args = parser.parse_args()
    render(args.script)


if __name__ == "__main__":
    main()
