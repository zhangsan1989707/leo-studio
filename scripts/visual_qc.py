#!/usr/bin/env python3
"""2-second contact sheet generator and automated 5-point visual QC for rendered videos."""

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

    return {
        "duration_sec": duration_sec,
        "width": width,
        "height": height,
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


def build_contact_sheet(video_path: Path, output_path: Path, interval: float) -> tuple[bool, int]:
    font_file = find_font_file()
    base_vf = (
        f"fps=1/{interval},"
        "scale=360:640:force_original_aspect_ratio=decrease,"
        "pad=360:640:(ow-iw)/2:(oh-ih)/2:color=black"
    )

    drawtext_vf = None
    if font_file:
        escaped_font = font_file.replace("\\", "\\\\").replace(":", "\\:")
        drawtext_vf = (
            f"{base_vf},"
            f"drawtext=fontfile='{escaped_font}':"
            "text='%{pts\\:gmtime\\:0\\:%M\\\\\\:%S}':"
            "x=12:y=12:fontsize=26:fontcolor=0xFFE600:"
            "box=1:boxcolor=black@0.75:boxborderw=8"
        )
    else:
        drawtext_vf = (
            f"{base_vf},"
            "drawtext="
            "text='%{pts\\:gmtime\\:0\\:%M\\\\\\:%S}':"
            "x=12:y=12:fontsize=26:fontcolor=0xFFE600:"
            "box=1:boxcolor=black@0.75:boxborderw=8"
        )

    with tempfile.TemporaryDirectory(prefix="visual_qc_") as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        frame_pattern = str(tmp_dir / "tile_%04d.png")

        used_drawtext = False
        if drawtext_vf:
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

        if not used_drawtext:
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

        return used_drawtext, len(frames)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate 2s contact sheet and run automated 5-point visual QC."
    )
    parser.add_argument("video_path", type=Path, help="Path to rendered MP4 video")
    parser.add_argument("--cover", type=Path, default=None, help="Optional cover image path")
    parser.add_argument(
        "--interval",
        type=float,
        default=2.0,
        help="Sampling interval in seconds for contact sheet (default: 2.0)",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON report to stdout")
    args = parser.parse_args()

    video_path = args.video_path.resolve()
    if not video_path.is_file():
        raise SystemExit(f"Error: video file not found: {video_path}")
    if args.interval <= 0:
        raise SystemExit("Error: --interval must be > 0")

    out_dir = video_path.parent
    contact_sheet_path = out_dir / "qc_contact_sheet.jpg"
    report_path = out_dir / "qc_report.json"

    meta = probe_video(video_path)
    black_segments = detect_black_segments(video_path)
    freeze_segments = detect_freeze_segments(video_path, meta["duration_sec"])
    drawtext_used, tile_count = build_contact_sheet(video_path, contact_sheet_path, args.interval)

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
    )

    report = {
        "video_path": str(video_path),
        "contact_sheet": str(contact_sheet_path),
        "tile_count": tile_count,
        "interval_sec": args.interval,
        "timestamp_overlay": drawtext_used,
        **meta,
        "resolution_valid": resolution_valid,
        "black_segments": black_segments,
        "freeze_segments": freeze_segments,
        "passed": passed,
    }
    if args.cover is not None:
        report["cover"] = probe_cover(args.cover.resolve())

    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        res_badge = "PASS" if resolution_valid else "WARN"
        size_badge = "PASS" if meta["under_50mib"] else "WARN"
        black_badge = "PASS" if not black_segments else "WARN"
        freeze_badge = "PASS" if not freeze_segments else "WARN"
        overall_badge = "PASS" if passed else "WARN"

        print(f"=== Visual QC Report [{overall_badge}] ===")
        print(f"Video         : {video_path}")
        print(f"Resolution    : [{res_badge}] {meta['width']}x{meta['height']} @ {meta['fps']} fps ({meta['duration_sec']}s)")
        print(f"File Size     : [{size_badge}] {meta['size_mb']:.2f} MiB (under 50 MiB: {meta['under_50mib']})")
        print(f"Black Frames  : [{black_badge}] {len(black_segments)} segment(s)")
        if black_segments:
            for seg in black_segments:
                print(f"                - {seg['start']}s -> {seg['end']}s ({seg['duration']}s)")
        print(f"Freeze Frames : [{freeze_badge}] {len(freeze_segments)} segment(s) (>4.0s)")
        if freeze_segments:
            for seg in freeze_segments:
                print(f"                - {seg['start']}s -> {seg['end']}s ({seg['duration']}s)")
        if "cover" in report:
            c = report["cover"]
            if c.get("exists"):
                print(f"Cover         : [PASS] {c['width']}x{c['height']} ({c['size_bytes']} bytes)")
            else:
                print(f"Cover         : [WARN] Missing ({c['path']})")
        print(f"Contact Sheet : {contact_sheet_path} ({tile_count} tiles @ {args.interval}s, timestamps={drawtext_used})")
        print(f"JSON Report   : {report_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
