#!/usr/bin/env python3
"""2-second contact sheet generator, static-shot detector, automated visual QC, and independent 7-dimension blind-review packet builder."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path

FIFTY_MIB = 52_428_800  # 50 * 1024 * 1024

FONT_CANDIDATES = [
    "/System/Library/Fonts/SFNSMono.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
]

BLIND_REVIEW_PASS_THRESHOLD = 7.5

BLIND_REVIEW_DIMENSIONS = [
    ("视觉层次与留白", "主体/辅助信息/留白主次分明，无双层白框套娃或元素拥挤打架"),
    ("文字排版与可读性", "字号层级清晰、对比度高、无截断/溢出/遮挡，字幕安全区干净"),
    ("动态节奏与镜头变化", "每 2~4 秒存在有效视觉推进，无连续 4~6 秒静态死屏或重复无效镜头"),
    ("色彩克制与焦点引导", "背景冷静克制，仅单一高饱和重点色引导视线，无廉价彩虹渐变与乱闪"),
    ("风格一致性与质感", "全片字体、配色、动效物理阻尼与视觉语言高度统一，无拼贴割裂感"),
    ("信息传达效率", "核心观点、数据或视觉隐喻一眼看懂，无冗余装饰干扰理解"),
    ("商业成片完成度", "无黑屏、冻帧、穿帮、低清发糊或半成品感，达到可直接发布水准"),
]


def run_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )


def parse_fraction(rate_str: str | None) -> float:
    if not rate_str or rate_str == "0/0":
        return 0.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            n = float(num)
            d = float(den)
            return round(n / d, 3) if d != 0 else 0.0
        except ValueError:
            return 0.0
    try:
        return round(float(rate_str), 3)
    except ValueError:
        return 0.0


def probe_video(video_path: Path) -> dict:
    proc = run_cmd(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(video_path),
        ]
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {video_path}: {proc.stderr.strip()}")

    data = json.loads(proc.stdout)
    streams = data.get("streams", [])
    fmt = data.get("format", {})

    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video_stream:
        raise RuntimeError(f"No video stream found in {video_path}")

    width = int(video_stream.get("width", 0))
    height = int(video_stream.get("height", 0))
    fps = parse_fraction(video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate"))

    duration_raw = fmt.get("duration") or video_stream.get("duration") or "0"
    try:
        duration_sec = round(float(duration_raw), 2)
    except ValueError:
        duration_sec = 0.0

    size_bytes = video_path.stat().st_size
    size_mb = round(size_bytes / (1024 * 1024), 2)

    if width > height * 1.15:
        orientation = "landscape"
    elif height > width * 1.15:
        orientation = "portrait"
    else:
        orientation = "square"

    return {
        "duration_sec": duration_sec,
        "width": width,
        "height": height,
        "orientation": orientation,
        "fps": fps,
        "size_bytes": size_bytes,
        "size_mb": size_mb,
        "under_50mib": size_bytes < FIFTY_MIB,
    }


def probe_cover(cover_path: Path) -> dict:
    if not cover_path.is_file():
        return {"path": str(cover_path), "exists": False}

    proc = run_cmd(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_streams",
            str(cover_path),
        ]
    )
    width = 0
    height = 0
    if proc.returncode == 0:
        data = json.loads(proc.stdout)
        stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
        if stream:
            width = int(stream.get("width", 0))
            height = int(stream.get("height", 0))

    return {
        "path": str(cover_path),
        "exists": True,
        "width": width,
        "height": height,
        "size_bytes": cover_path.stat().st_size,
    }


def detect_black_segments(video_path: Path) -> list[dict]:
    proc = run_cmd(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(video_path),
            "-vf",
            "blackdetect=d=0.4:pix_th=0.10",
            "-an",
            "-f",
            "null",
            "-",
        ]
    )
    pattern = re.compile(
        r"black_start:(?P<start>[0-9.]+)\s+black_end:(?P<end>[0-9.]+)\s+black_duration:(?P<dur>[0-9.]+)"
    )
    segments: list[dict] = []
    for match in pattern.finditer(proc.stderr):
        segments.append(
            {
                "start": round(float(match.group("start")), 2),
                "end": round(float(match.group("end")), 2),
                "duration": round(float(match.group("dur")), 2),
            }
        )
    return segments


def detect_freeze_segments(video_path: Path, duration_sec: float) -> list[dict]:
    proc = run_cmd(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(video_path),
            "-vf",
            "freezedetect=n=0.003:d=4.0",
            "-an",
            "-f",
            "null",
            "-",
        ]
    )
    start_re = re.compile(r"lavfi\.freezedetect\.freeze_start:\s*([0-9.]+)")
    dur_re = re.compile(r"lavfi\.freezedetect\.freeze_duration:\s*([0-9.]+)")
    end_re = re.compile(r"lavfi\.freezedetect\.freeze_end:\s*([0-9.]+)")

    segments: list[dict] = []
    current_start: float | None = None
    current_dur: float | None = None

    for line in proc.stderr.splitlines():
        m_start = start_re.search(line)
        if m_start:
            current_start = float(m_start.group(1))
            current_dur = None
            continue
        m_dur = dur_re.search(line)
        if m_dur:
            current_dur = float(m_dur.group(1))
            continue
        m_end = end_re.search(line)
        if m_end and current_start is not None:
            end_val = float(m_end.group(1))
            dur_val = current_dur if current_dur is not None else max(0.0, end_val - current_start)
            segments.append(
                {
                    "start": round(current_start, 2),
                    "end": round(end_val, 2),
                    "duration": round(dur_val, 2),
                }
            )
            current_start = None
            current_dur = None

    if current_start is not None:
        end_val = max(current_start, duration_sec)
        dur_val = current_dur if current_dur is not None else max(0.0, end_val - current_start)
        if dur_val >= 4.0:
            segments.append(
                {
                    "start": round(current_start, 2),
                    "end": round(end_val, 2),
                    "duration": round(dur_val, 2),
                }
            )

    return segments


def find_font_file() -> str | None:
    for candidate in FONT_CANDIDATES:
        if os.path.isfile(candidate):
            return candidate
    return None


def compute_tile_size(width: int, height: int) -> tuple[int, int]:
    """Auto-select crisp zero-letterbox tile dimensions matching video orientation."""
    if width <= 0 or height <= 0:
        return (360, 640)
    aspect = width / height
    if aspect >= 1.25:
        tile_w = 480
        tile_h = max(180, int(round(tile_w / aspect / 2) * 2))
        return (tile_w, tile_h)
    if aspect <= 0.8:
        tile_w = 360
        tile_h = max(360, int(round(tile_w / aspect / 2) * 2))
        return (tile_w, tile_h)
    return (400, 400)


def detect_static_shot_segments(
    frame_paths: list[Path],
    interval: float,
    mad_threshold: float = 4.5,
    min_static_sec: float = 4.0,
) -> list[dict]:
    """
    Detect 4-6s+ static/repetitive shot spans across consecutive sampled tiles.
    Crops out the top-left timestamp overlay box before computing pixel MAD (0..255).
    """
    if len(frame_paths) < 3:
        return []
    try:
        import numpy as np
        from PIL import Image
    except Exception:
        return []

    arrays = []
    for fp in frame_paths:
        with Image.open(fp) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            # Ignore top 16% band where timestamp badge sits
            crop_top = int(h * 0.16)
            body = rgb.crop((0, crop_top, w, h)).resize((160, 160), Image.Resampling.BILINEAR)
            arrays.append(np.asarray(body, dtype=np.float32))

    pair_mads: list[float] = []
    for i in range(len(arrays) - 1):
        mad = float(np.mean(np.abs(arrays[i + 1] - arrays[i])))
        pair_mads.append(mad)

    min_pairs = max(2, int(math.ceil(min_static_sec / max(0.1, interval))))
    segments: list[dict] = []
    run_start: int | None = None
    run_mads: list[float] = []

    for idx, mad in enumerate(pair_mads):
        if mad < mad_threshold:
            if run_start is None:
                run_start = idx
                run_mads = [mad]
            else:
                run_mads.append(mad)
        else:
            if run_start is not None and len(run_mads) >= min_pairs:
                start_sec = round(run_start * interval, 2)
                end_sec = round((run_start + len(run_mads)) * interval, 2)
                segments.append(
                    {
                        "start": start_sec,
                        "end": end_sec,
                        "duration": round(end_sec - start_sec, 2),
                        "avg_mad": round(sum(run_mads) / len(run_mads), 2),
                    }
                )
            run_start = None
            run_mads = []

    if run_start is not None and len(run_mads) >= min_pairs:
        start_sec = round(run_start * interval, 2)
        end_sec = round((run_start + len(run_mads)) * interval, 2)
        segments.append(
            {
                "start": start_sec,
                "end": end_sec,
                "duration": round(end_sec - start_sec, 2),
                "avg_mad": round(sum(run_mads) / len(run_mads), 2),
            }
        )

    return segments


def build_contact_sheet(
    video_path: Path,
    output_path: Path,
    interval: float,
    tile_w: int,
    tile_h: int,
    static_mad_threshold: float = 4.5,
) -> tuple[bool, int, list[dict]]:
    font_file = find_font_file()
    base_vf = (
        f"fps=1/{interval},"
        f"scale={tile_w}:{tile_h}:force_original_aspect_ratio=decrease,"
        f"pad={tile_w}:{tile_h}:(ow-iw)/2:(oh-ih)/2:color=black"
    )

    if font_file:
        escaped_font = font_file.replace("\\", "\\\\").replace(":", "\\:")
        drawtext_vf = (
            f"{base_vf},"
            f"drawtext=fontfile='{escaped_font}':"
            "text='%{pts\\:gmtime\\:0\\:%M\\\\\\:%S}':"
            "x=12:y=12:fontsize=24:fontcolor=0xFFE600:"
            "box=1:boxcolor=black@0.78:boxborderw=8"
        )
    else:
        drawtext_vf = (
            f"{base_vf},"
            "drawtext="
            "text='%{pts\\:gmtime\\:0\\:%M\\\\\\:%S}':"
            "x=12:y=12:fontsize=24:fontcolor=0xFFE600:"
            "box=1:boxcolor=black@0.78:boxborderw=8"
        )

    with tempfile.TemporaryDirectory(prefix="visual_qc_") as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        frame_pattern = str(tmp_dir / "tile_%04d.png")

        used_drawtext = False
        proc = run_cmd(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(video_path),
                "-vf",
                drawtext_vf,
                frame_pattern,
            ]
        )
        if proc.returncode == 0 and list(tmp_dir.glob("tile_*.png")):
            used_drawtext = True
        else:
            for old in tmp_dir.glob("tile_*.png"):
                old.unlink(missing_ok=True)
            proc = run_cmd(
                [
                    "ffmpeg",
                    "-y",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-i",
                    str(video_path),
                    "-vf",
                    base_vf,
                    frame_pattern,
                ]
            )
            if proc.returncode != 0:
                raise RuntimeError(f"Failed to extract contact sheet frames: {proc.stderr.strip()}")

        frames = sorted(tmp_dir.glob("tile_*.png"))
        if not frames:
            raise RuntimeError("No frames extracted for contact sheet.")

        static_segments = detect_static_shot_segments(
            frames,
            interval=interval,
            mad_threshold=static_mad_threshold,
            min_static_sec=4.0,
        )

        rows = max(1, math.ceil(len(frames) / 4))
        tile_proc = run_cmd(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                frame_pattern,
                "-vf",
                f"tile=4x{rows}:padding=4:margin=4:color=0x18181b",
                "-frames:v",
                "1",
                "-q:v",
                "3",
                str(output_path),
            ]
        )
        if tile_proc.returncode != 0:
            raise RuntimeError(f"Failed to tile contact sheet: {tile_proc.stderr.strip()}")

        return used_drawtext, len(frames), static_segments


def _summarize_script_timeline(script_path: Path | None) -> str:
    if not script_path or not script_path.is_file():
        return "- 未提供 script.json（纯视觉盲评模式）"
    try:
        ep = json.loads(script_path.read_text(encoding="utf-8"))
    except Exception:
        return f"- script.json 读取失败: {script_path}"

    lines = [
        f"- 标题：`{ep.get('title', '未命名')}` | 主题：`{ep.get('theme', 'auto')}` | Vibe Motion：`{bool(ep.get('vibeMotion'))}`"
    ]
    scenes = ep.get("scenes") or []
    for i, sc in enumerate(scenes, 1):
        if not isinstance(sc, dict):
            continue
        sid = sc.get("id", f"s{i}")
        stype = sc.get("type", "unknown")
        nar = str(sc.get("narration") or "").strip().replace("\n", " ")
        preview = nar[:42] + ("…" if len(nar) > 42 else "")
        lines.append(f"  {i}. `{sid}` (`{stype}`) — {preview or '[纯视觉/无口播]'}")
    return "\n".join(lines)


def write_blind_review_prompt(
    prompt_path: Path,
    report: dict,
    script_path: Path | None = None,
) -> None:
    black_txt = (
        ", ".join(f"{s['start']}s-{s['end']}s ({s['duration']}s)" for s in report["black_segments"])
        or "无"
    )
    freeze_txt = (
        ", ".join(f"{s['start']}s-{s['end']}s ({s['duration']}s)" for s in report["freeze_segments"])
        or "无"
    )
    static_txt = (
        ", ".join(
            f"{s['start']}s-{s['end']}s ({s['duration']}s, avg_mad={s['avg_mad']})"
            for s in report["static_shot_segments"]
        )
        or "无"
    )
    cover_line = (
        f"- 封面图：`{report['cover']['path']}` ({report['cover'].get('width', 0)}x{report['cover'].get('height', 0)})"
        if "cover" in report and report["cover"].get("exists")
        else "- 封面图：未提供"
    )

    rubric_lines = "\n".join(
        f"{idx}. **{name}**（0–10 分）：{desc}"
        for idx, (name, desc) in enumerate(BLIND_REVIEW_DIMENSIONS, 1)
    )

    script_summary = _summarize_script_timeline(script_path)

    content = f"""# 独立商业视频盲评任务单（2 秒接触表质检）

## 角色与盲评铁律
你是一名**独立的商业视频艺术总监**，完全不了解本片的制作过程、提示词或创作者意图。
你只能依据下方的 **2 秒采样接触表图片**、封面图与客观技术指标进行冷酷、独立的视觉与节奏盲评，严禁给“辛苦分”或脑补未呈现的画面。

## 待审素材
- 成片视频：`{report['video_path']}`
- 2 秒接触表（核心评审依据，请逐格检查）：`{report['contact_sheet']}`（共 {report['tile_count']} 格，步长 {report['interval_sec']}s，单格 {report['tile_size'][0]}x{report['tile_size'][1]}）
{cover_line}
- 机检 JSON 报告：`{report['report_path']}`

## 客观机检遥测
- 分辨率与帧率：{report['width']}x{report['height']} ({report['orientation']}) @ {report['fps']} fps，时长 {report['duration_sec']}s，体积 {report['size_mb']:.2f} MiB
- 黑屏异常段（≥0.4s）：{black_txt}
- 冻帧异常段（≥4.0s）：{freeze_txt}
- 疑似静态/重复镜头段（≥4.0s 连续低像素变化）：{static_txt}

## 分镜时间线参考（仅用于核对文画匹配，不代表豁免）
{script_summary}

## 7 维商业评分标尺（每维 0–10 分）
- **锚点定义**：`6.0 分 = 普通剪映模板 / 自媒体及格线` ｜ `8.0 分 = 专业广告公司商业交付水准` ｜ `9.0+ 分 = 国际设计奖 / 顶级发布会水准`
- **硬性驳回门禁**：**7 维均分 < {BLIND_REVIEW_PASS_THRESHOLD}**，或任意单维 < 6.0，或存在未修复黑屏/严重文字遮挡/穿帮，必须判定 `REJECT` 并打回重做。

{rubric_lines}

## 输出格式要求（严格输出 JSON + 3 条以内可执行修改指令）
```json
{{
  "scores": {{
    "视觉层次与留白": 0.0,
    "文字排版与可读性": 0.0,
    "动态节奏与镜头变化": 0.0,
    "色彩克制与焦点引导": 0.0,
    "风格一致性与质感": 0.0,
    "信息传达效率": 0.0,
    "商业成片完成度": 0.0
  }},
  "average": 0.0,
  "verdict": "PASS 或 REJECT",
  "blocking_issues": [
    "精确到时间戳（如 00:08–00:12）的具体视觉/节奏问题"
  ],
  "actionable_fixes": [
    "可直接执行的逐帧/组件级修改建议"
  ]
}}
```
"""
    prompt_path.write_text(content, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate 2s contact sheet, detect static shots, run visual QC, and build blind-review packet."
    )
    parser.add_argument("video_path", type=Path, help="Path to rendered MP4 video")
    parser.add_argument("--cover", type=Path, default=None, help="Optional cover image path")
    parser.add_argument("--script", type=Path, default=None, help="Optional script.json path for blind-review timeline context")
    parser.add_argument("--output-dir", type=Path, default=None, help="Optional output directory (default: video_path parent)")
    parser.add_argument(
        "--interval",
        type=float,
        default=2.0,
        help="Sampling interval in seconds for contact sheet (default: 2.0)",
    )
    parser.add_argument(
        "--static-threshold",
        type=float,
        default=4.5,
        help="Pixel MAD threshold (0..255) for consecutive 2s static-shot detection (default: 4.5)",
    )
    parser.add_argument(
        "--blind-review",
        action="store_true",
        help="Generate qc_blind_review_prompt.md with 7-dimension commercial rubric (<7.5 reject gate)",
    )
    parser.add_argument(
        "--strict-static",
        action="store_true",
        help="Fail overall passed gate if >=4s static/repetitive shot segments are detected",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON report to stdout")
    args = parser.parse_args()

    video_path = args.video_path.resolve()
    if not video_path.is_file():
        raise SystemExit(f"Error: video file not found: {video_path}")
    if args.interval <= 0:
        raise SystemExit("Error: --interval must be > 0")

    out_dir = args.output_dir.resolve() if args.output_dir else video_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    contact_sheet_path = out_dir / "qc_contact_sheet.jpg"
    report_path = out_dir / "qc_report.json"

    meta = probe_video(video_path)
    tile_w, tile_h = compute_tile_size(meta["width"], meta["height"])
    black_segments = detect_black_segments(video_path)
    freeze_segments = detect_freeze_segments(video_path, meta["duration_sec"])
    drawtext_used, tile_count, static_segments = build_contact_sheet(
        video_path,
        contact_sheet_path,
        args.interval,
        tile_w,
        tile_h,
        static_mad_threshold=args.static_threshold,
    )

    resolution_valid = (
        meta["width"] > 0
        and meta["height"] > 0
        and min(meta["width"], meta["height"]) >= 720
        and meta["width"] % 2 == 0
        and meta["height"] % 2 == 0
    )

    passed = bool(
        resolution_valid
        and meta["under_50mib"]
        and len(black_segments) == 0
        and len(freeze_segments) == 0
        and (not args.strict_static or len(static_segments) == 0)
    )

    report = {
        "video_path": str(video_path),
        "report_path": str(report_path),
        "contact_sheet": str(contact_sheet_path),
        "tile_size": [tile_w, tile_h],
        "tile_count": tile_count,
        "interval_sec": args.interval,
        "timestamp_overlay": drawtext_used,
        **meta,
        "resolution_valid": resolution_valid,
        "black_segments": black_segments,
        "freeze_segments": freeze_segments,
        "static_shot_segments": static_segments,
        "static_mad_threshold": args.static_threshold,
        "passed": passed,
    }
    if args.cover is not None:
        report["cover"] = probe_cover(args.cover.resolve())

    if args.blind_review:
        script_path = args.script.resolve() if args.script else None
        if script_path is None:
            sibling_script = video_path.parent / "script.json"
            if sibling_script.is_file():
                script_path = sibling_script
        prompt_path = out_dir / "qc_blind_review_prompt.md"
        write_blind_review_prompt(prompt_path, report, script_path=script_path)
        report["blind_review"] = {
            "prompt_path": str(prompt_path),
            "script_path": str(script_path) if script_path else None,
            "pass_threshold": BLIND_REVIEW_PASS_THRESHOLD,
            "rubric_dimensions": [name for name, _ in BLIND_REVIEW_DIMENSIONS],
            "static_shot_count": len(static_segments),
        }

    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        res_badge = "PASS" if resolution_valid else "WARN"
        size_badge = "PASS" if meta["under_50mib"] else "WARN"
        black_badge = "PASS" if not black_segments else "WARN"
        freeze_badge = "PASS" if not freeze_segments else "WARN"
        static_badge = "PASS" if not static_segments else "WARN"
        overall_badge = "PASS" if passed else "WARN"

        print(f"=== Visual QC Report [{overall_badge}] ===")
        print(f"Video         : {video_path}")
        print(
            f"Resolution    : [{res_badge}] {meta['width']}x{meta['height']} ({meta['orientation']}) @ {meta['fps']} fps ({meta['duration_sec']}s)"
        )
        print(f"File Size     : [{size_badge}] {meta['size_mb']:.2f} MiB (under 50 MiB: {meta['under_50mib']})")
        print(f"Black Frames  : [{black_badge}] {len(black_segments)} segment(s)")
        if black_segments:
            for seg in black_segments:
                print(f"                - {seg['start']}s -> {seg['end']}s ({seg['duration']}s)")
        print(f"Freeze Frames : [{freeze_badge}] {len(freeze_segments)} segment(s) (>=4.0s)")
        if freeze_segments:
            for seg in freeze_segments:
                print(f"                - {seg['start']}s -> {seg['end']}s ({seg['duration']}s)")
        print(f"Static Shots  : [{static_badge}] {len(static_segments)} segment(s) (>=4.0s, MAD<{args.static_threshold})")
        if static_segments:
            for seg in static_segments:
                print(
                    f"                - {seg['start']}s -> {seg['end']}s ({seg['duration']}s, avg_mad={seg['avg_mad']})"
                )
        if "cover" in report:
            c = report["cover"]
            if c.get("exists"):
                print(f"Cover         : [PASS] {c['width']}x{c['height']} ({c['size_bytes']} bytes)")
            else:
                print(f"Cover         : [WARN] Missing ({c['path']})")
        print(
            f"Contact Sheet : {contact_sheet_path} ({tile_count} tiles @ {args.interval}s, {tile_w}x{tile_h}, timestamps={drawtext_used})"
        )
        if "blind_review" in report:
            print(
                f"Blind Review  : {report['blind_review']['prompt_path']} (7-dim rubric, reject < {BLIND_REVIEW_PASS_THRESHOLD})"
            )
        print(f"JSON Report   : {report_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
