#!/usr/bin/env python3
"""
「一鱼两吃」抖音 9:16 高潮精华竖屏切片工具：
从任意 16:9 科普长片截取 45~60 秒高潮片段，自动封装为 1080x1920 竖屏引流短切：
- 顶部区域 (0~460px)：顶部红底胶囊标签 + 两行亮黄粗黑描边钩子大字
- 中间主画面 (460~1068px)：1080x608 无裁切 16:9 原片（含内置字幕）+ 底部金色进度条
- 底部引导区 (1068~1920px)：偏上放置「完整版看主页合集」引流卡，避开抖音底部 UI 与右侧按钮

用法:
  python3 src/clip_highlight.py \
    --video output/life_peak_full_zh/life_peak_full_zh_final.mp4 \
    --start 325 --end 385 \
    --tag "硬核脑科学 · 高能切片" \
    --line1 "为什么47岁最难熬?!" \
    --line2 "连黑猩猩都逃不过U型低谷" \
    --cta "完整 8 分钟深度解析 → 点主页看合集"
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from common.config import load_settings
from common.media import FFMPEG_BIN
from common.typography import draw_outlined_text, find_chinese_font, fit_title_font
from douyin_compliance import scan_text_detailed

CW, CH = 1080, 1920
VID_W, VID_H = 1080, 608
VID_Y = 500


def build_vertical_overlay(
    font_path: str,
    tag: str,
    line1: str,
    line2: str,
    cta: str,
    watermark: str,
    out_png: Path,
) -> None:
    """生成 1080x1920 竖屏包装底板（中间 VID_Y~VID_Y+VID_H 留出主视频窗口）。"""
    canvas = Image.new("RGB", (CW, CH), (16, 14, 26))
    d = ImageDraw.Draw(canvas)

    # 顶部细红黄胶囊标签
    if tag:
        f_tag = fit_title_font(font_path, tag, 760, start_size=40, min_size=28)
        d.rounded_rectangle((CW // 2 - 310, 96, CW // 2 + 310, 168), radius=36, fill=(224, 24, 24), outline=(255, 230, 0), width=4)
        d.text((CW // 2, 132), tag, font=f_tag, fill="#FFFFFF", anchor="mm")

    # 两行超大亮黄钩子标题
    f1 = fit_title_font(font_path, line1, CW - 90, start_size=94, min_size=58)
    f2 = fit_title_font(font_path, line2, CW - 90, start_size=86, min_size=54)
    draw_outlined_text(d, (CW // 2, 268), line1, f1, fill="#FFE600", stroke_fill="#000000", stroke_width=10, shadow=True)
    draw_outlined_text(d, (CW // 2, 392), line2, f2, fill="#FFFFFF", stroke_fill="#000000", stroke_width=9, shadow=True)

    # 视频上下细金装饰边框线
    d.rectangle((0, VID_Y - 4, CW, VID_Y), fill=(255, 230, 0))
    d.rectangle((0, VID_Y + VID_H, CW, VID_Y + VID_H + 4), fill=(255, 230, 0))

    # 底部偏上引流转化卡（严格避开抖音底部 380px 文案与右侧交互按钮）
    if cta:
        f_cta = fit_title_font(font_path, cta, CW - 200, start_size=42, min_size=30)
        d.rounded_rectangle((70, VID_Y + VID_H + 92, CW - 70, VID_Y + VID_H + 188), radius=48, fill=(28, 32, 48), outline=(255, 230, 0), width=4)
        d.text((CW // 2, VID_Y + VID_H + 140), cta, font=f_cta, fill="#FFE600", anchor="mm")

    if watermark:
        f_wm = fit_title_font(font_path, watermark, 600, start_size=30, min_size=22)
        d.text((CW // 2, VID_Y + VID_H + 255), watermark, font=f_wm, fill=(170, 178, 198), anchor="mm")

    canvas.save(out_png)


def clip_highlight(
    video_path: Path,
    start: float,
    end: float,
    line1: str,
    line2: str,
    tag: str = "",
    cta: str = "完整深度解析 → 点主页看合集",
    out_mp4: Path | None = None,
    force: bool = False,
) -> Path:
    if not video_path.exists():
        raise FileNotFoundError(f"找不到源视频: {video_path}")
    if end <= start:
        raise ValueError("end 必须大于 start")

    # 合规校验切片文案
    for label, txt in (("tag", tag), ("line1", line1), ("line2", line2), ("cta", cta)):
        b_hits, _ = scan_text_detailed(txt)
        if b_hits and not force:
            raise SystemExit(f"[ABORT] 切片文案 {label} 命中合规红线词: {', '.join(b_hits)}（加 --force 可跳过）")

    settings = load_settings()
    brand_cfg = settings.get("branding", {})
    tag = tag or f"{brand_cfg.get('series_tag', '硬核科普')} · 高能切片"
    wm = brand_cfg.get("watermark", "")

    dur = end - start
    target = out_mp4 or video_path.with_name(f"{video_path.stem}_clip_{int(start)}_{int(end)}_9x16.mp4")
    overlay_png = target.with_name(target.stem + "_bg.png")

    font_path = find_chinese_font()
    build_vertical_overlay(font_path, tag, line1, line2, cta, wm, overlay_png)

    # 合成 9:16 竖屏：底板 + 居中 1080x608 视频 + 底部实时金色进度条
    fc = (
        f"[1:v]scale={VID_W}:{VID_H}:force_original_aspect_ratio=decrease,"
        f"pad={VID_W}:{VID_H}:(ow-iw)/2:(oh-ih)/2[fg];"
        f"[0:v][fg]overlay=0:{VID_Y}[comp];"
        f"[comp]drawbox=x=0:y={VID_Y + VID_H - 6}:w='iw*t/{dur:.3f}':h=6:color=0xFFE600@1.0:t=fill[vout]"
    )
    subprocess.run(
        [
            FFMPEG_BIN, "-y",
            "-loop", "1", "-t", f"{dur:.3f}", "-i", str(overlay_png),
            "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(video_path),
            "-filter_complex", fc,
            "-map", "[vout]", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-r", "30", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart",
            str(target),
        ],
        capture_output=True,
        check=True,
    )
    overlay_png.unlink(missing_ok=True)
    print(f"[OK] 9:16 抖音高潮引流切片已生成 ({dur:.1f}s): {target}")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="从 16:9 科普长片一键生成 9:16 抖音高潮引流短切")
    parser.add_argument("--video", required=True, type=Path, help="源 16:9 视频路径")
    parser.add_argument("--start", required=True, type=float, help="开始时间（秒）")
    parser.add_argument("--end", required=True, type=float, help="结束时间（秒）")
    parser.add_argument("--line1", required=True, help="顶部亮黄大字第一行（≤12字）")
    parser.add_argument("--line2", required=True, help="顶部白色大字第二行（≤14字）")
    parser.add_argument("--tag", default="", help="顶部红底胶囊标签")
    parser.add_argument("--cta", default="完整深度解析 → 点主页看合集", help="底部引流引导语")
    parser.add_argument("--out", type=Path, default=None, help="输出 MP4 路径")
    parser.add_argument("--force", action="store_true", help="忽略合规红线阻断")
    args = parser.parse_args()
    clip_highlight(
        args.video,
        start=args.start,
        end=args.end,
        line1=args.line1,
        line2=args.line2,
        tag=args.tag,
        cta=args.cta,
        out_mp4=args.out,
        force=args.force,
    )


if __name__ == "__main__":
    main()
