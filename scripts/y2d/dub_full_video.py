#!/usr/bin/env python3
"""
16:9 海外科普长视频完整中文复刻流水线（支持断点续跑）：
1. 默认执行抖音合规红线强拦截（--force 可显式跳过）；
2. 使用 VoiceStudio 固定克隆音色逐段合成中文配音；
3. 自动裁剪首尾静音并无变调变速对齐 (atempo)；
4. 分批混音输出无损干声总轨（避免超长视频 amix 句柄瓶颈，避免中间阶段重复 loudnorm）；
5. 自动按语义标点拆分为手机友好单行（≤18字）ASS/SRT 中文字幕：
   - 关键数字/年龄/百分比自动亮黄高亮 + 轻微弹跳动效
   - 自动渲染左上角常驻章节胶囊 + 顶部金色动态进度条 + 可选账号水印
6. 输出标准参数 1920x1080@30fps 成片，并导出 3 张质检截图。

用法:
  python3 src/dub_full_video.py --script scripts_json/life_peak_full_zh.json
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from common.config import INPUT_DIR, OUTPUT_DIR, ROOT_DIR, load_settings
from common.media import (
    FFMPEG_BIN,
    fmt_ass_time,
    fmt_srt_time,
    get_audio_duration,
    mix_segments_batched,
    normalize_wav,
    trim_and_fit,
)
from douyin_compliance import check_json_detailed, print_report
from tts_voicestudio import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    DEFAULT_VOICE,
    ensure_backend_running,
    synthesize_line,
)

# 匹配需要亮黄弹跳强调的关键数字（如 19 岁、47.2 岁、5 万人、508 只、94%、2015 年、-24.9 分贝）
HIGHLIGHT_NUM_RE = re.compile(
    r"(-?\d+(?:\.\d+)?\s*(?:岁|万人|万|亿|年|小时|分钟|秒|分贝|%|只|个|次|倍|天|个月|到\s*\d+\s*岁|~\s*\d+\s*岁))"
)


def split_sub_chunks(text: str, max_chars: int = 18) -> list[str]:
    """按自然标点拆分为手机端舒适单行字幕块（默认 ≤18 字，避免生硬断句与超长行）。"""
    parts = [p.strip() for p in re.split(r"(?<=[。！？；：，—])", text) if p.strip()]
    chunks: list[str] = []
    buf = ""
    for p in parts:
        # 单个分句过长时按字数均衡切分
        if len(p) > max_chars + 4:
            if buf:
                chunks.append(buf)
                buf = ""
            mid = len(p) // 2
            chunks.append(p[:mid])
            chunks.append(p[mid:])
            continue
        if buf and len(buf) + len(p) > max_chars:
            chunks.append(buf)
            buf = p
        else:
            buf += p
    if buf:
        chunks.append(buf)
    if len(chunks) >= 2 and len(chunks[-1]) <= 4 and len(chunks[-2]) + len(chunks[-1]) <= max_chars + 3:
        chunks[-2] += chunks[-1]
        chunks.pop()
    return chunks or [text]


def highlight_ass_numbers(text: str) -> str:
    """对关键数字/年龄注入亮黄高亮与 180ms 轻微放大回弹 ASS 动效。"""
    return HIGHLIGHT_NUM_RE.sub(
        r"{\\c&H00E6FF&\\fscx112\\fscy112\\t(0,180,\\fscx100\\fscy100)}\1{\\r}",
        text,
    )


def _build_chapter_and_progress_events(
    data: dict[str, Any],
    total_duration: float,
    watermark: str,
) -> list[str]:
    events: list[str] = []

    # 1. 顶部 5px 细金色进度条（按每 2 秒推进，平滑轻量）
    step = 2.0
    t = 0.0
    while t < total_duration:
        nxt = min(total_duration, t + step)
        w = max(4, int(round(1920 * (nxt / max(1.0, total_duration)))))
        # 底部灰轨 + 金色进度条（ASS 矢量绘图 \p1）
        events.append(
            f"Dialogue: 1,{fmt_ass_time(t)},{fmt_ass_time(nxt)},ProgressBar,,0,0,0,,"
            f"{{\\an7\\pos(0,0)\\1c&H00D0FF&\\bord0\\shad0\\p1}}m 0 0 l {w} 0 l {w} 5 l 0 5{{\\p0}}\n"
        )
        t = nxt

    # 2. 左上角常驻章节胶囊（过滤掉 absolute 片头章节，仅取正片章节）
    raw_chapters = data.get("package", {}).get("chapters", [])
    main_chapters = [ch for ch in raw_chapters if not ch.get("absolute")]
    if main_chapters:
        total_ch = len(main_chapters)
        for idx, ch in enumerate(main_chapters):
            st = float(ch["offset"])
            ed = float(main_chapters[idx + 1]["offset"]) if idx + 1 < total_ch else total_duration
            if ed <= st:
                continue
            title = ch["title"].split("：", 1)[0][:18]
            label = f" {idx + 1}/{total_ch}  {title} "
            events.append(
                f"Dialogue: 2,{fmt_ass_time(st)},{fmt_ass_time(ed)},ChapterBadge,,0,0,0,,"
                f"{{\\fad(200,200)}}{label}\n"
            )

    # 3. 右上角可选极简半透明账号水印
    if watermark:
        events.append(
            f"Dialogue: 2,{fmt_ass_time(0.0)},{fmt_ass_time(total_duration)},Watermark,,0,0,0,,"
            f"{watermark}\n"
        )

    return events


def write_subtitles(
    timed_segs: list[dict],
    ass_path: Path,
    srt_path: Path,
    data: dict[str, Any] | None = None,
    total_duration: float = 0.0,
) -> None:
    settings = load_settings()
    vid_cfg = settings.get("video", {})
    brand_cfg = settings.get("branding", {})
    font_name = vid_cfg.get("ass_font_name", "PingFang SC")
    font_size = int(vid_cfg.get("ass_font_size", 56))
    max_chars = int(vid_cfg.get("subtitle_max_chars", 18))

    ass_header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},&H00FFFFFF,&H000000FF,&H00000000,&H88000000,1,0,0,0,100,100,1,0,1,4.5,2,2,90,90,48,1
Style: ChapterBadge,{font_name},30,&H0000E6FF,&H000000FF,&H9914101E,&H9914101E,1,0,0,0,100,100,1,0,3,10,0,7,32,32,22,1
Style: Watermark,{font_name},26,&H78FFFFFF,&H000000FF,&H60000000,&H00000000,1,0,0,0,100,100,1,0,1,2,0,9,32,32,22,1
Style: ProgressBar,{font_name},20,&H0000D0FF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ass_lines = [ass_header]
    srt_lines = []
    srt_idx = 1

    if data and total_duration > 0:
        wm = (data.get("watermark") or brand_cfg.get("watermark") or "").strip()
        ass_lines.extend(_build_chapter_and_progress_events(data, total_duration, wm))

    for seg in timed_segs:
        sub_text = (seg.get("sub") or seg["text"]).strip()
        chunks = split_sub_chunks(sub_text, max_chars=max_chars)
        total_chars = max(1, sum(len(c) for c in chunks))
        t0 = seg["start"]
        dur = max(0.3, seg["actual_end"] - t0)
        cur = t0
        for ci, chunk in enumerate(chunks):
            c_dur = dur * (len(chunk) / total_chars)
            nxt = seg["actual_end"] if ci == len(chunks) - 1 else cur + c_dur
            clean_chunk = chunk.rstrip("，。；：")
            styled_chunk = highlight_ass_numbers(clean_chunk)
            ass_lines.append(f"Dialogue: 0,{fmt_ass_time(cur)},{fmt_ass_time(nxt)},Default,,0,0,0,,{styled_chunk}\n")
            srt_lines.append(f"{srt_idx}\n{fmt_srt_time(cur)} --> {fmt_srt_time(nxt)}\n{clean_chunk}\n\n")
            srt_idx += 1
            cur = nxt

    ass_path.write_text("".join(ass_lines), encoding="utf-8")
    srt_path.write_text("".join(srt_lines), encoding="utf-8")


def run_dub(script_path: Path, force: bool = False, standalone_loudnorm: bool = False) -> Path:
    findings = check_json_detailed(script_path)
    n_block, _ = print_report(findings, script_path)
    if n_block > 0 and not force:
        raise SystemExit(
            f"[ABORT] {script_path.name} 存在 {n_block} 处合规红线违规，已阻断配音合成。"
            f"请先运行 `python3 src/douyin_compliance.py sanitize {script_path}` 或追加 --force 跳过。"
        )

    settings = load_settings()
    audio_cfg = settings.get("audio", {})
    video_cfg = settings.get("video", {})
    fps = int(video_cfg.get("fps", 30))
    crf = str(video_cfg.get("crf", 19))
    preset = str(video_cfg.get("preset", "medium"))
    batch_size = int(audio_cfg.get("amix_batch_size", 35))

    data = json.loads(script_path.read_text(encoding="utf-8"))
    ep_id = data["episode_id"]
    raw_video = ROOT_DIR / data["raw_video"]
    if not raw_video.exists():
        raise FileNotFoundError(f"找不到原视频: {raw_video}")

    tts_cfg = data.get("tts", {})
    base_url = tts_cfg.get("base_url", DEFAULT_BASE_URL)
    model = tts_cfg.get("model", DEFAULT_MODEL)
    voice = tts_cfg.get("voice", DEFAULT_VOICE)

    total_duration = get_audio_duration(raw_video)
    clip_dir = INPUT_DIR / f"{ep_id}_tts"
    clip_dir.mkdir(parents=True, exist_ok=True)
    out_dir = OUTPUT_DIR / ep_id
    out_dir.mkdir(parents=True, exist_ok=True)

    segments = data["segments"]
    need_tts = any(
        not (clip_dir / f"seg_{idx:03d}_raw.wav").exists()
        or (clip_dir / f"seg_{idx:03d}_raw.wav").stat().st_size < 4000
        for idx in range(len(segments))
    )
    if need_tts:
        ensure_backend_running(base_url)
    timed_segs = []
    fit_files: list[tuple[float, Path]] = []

    for idx, seg in enumerate(segments):
        raw_wav = clip_dir / f"seg_{idx:03d}_raw.wav"
        norm_wav = clip_dir / f"seg_{idx:03d}_norm.wav"
        fit_wav = clip_dir / f"seg_{idx:03d}_fit.wav"
        start_s = float(seg["start"])
        next_start = float(segments[idx + 1]["start"]) if idx + 1 < len(segments) else total_duration
        max_slot = max(0.5, min(float(seg["end"]) + 0.25, next_start - 0.10) - start_s)

        if not raw_wav.exists() or raw_wav.stat().st_size < 4000:
            print(f"[{idx + 1}/{len(segments)}] VoiceStudio ({voice}) [{start_s:.1f}s]: {seg['text'][:34]}...", flush=True)
            synthesize_line(base_url, model, voice, seg["text"], raw_wav)
        else:
            print(f"[{idx + 1}/{len(segments)}] 复用缓存: {raw_wav.name}", flush=True)

        normalize_wav(raw_wav, norm_wav)
        actual_dur = trim_and_fit(norm_wav, fit_wav, max_slot)
        fit_files.append((start_s, fit_wav))
        timed_segs.append({**seg, "actual_end": round(start_s + actual_dur, 3)})

    print(f"[MIX] 正在分批混音合成完整中文干声音轨（共 {len(fit_files)} 段，每批 {batch_size} 段）...", flush=True)
    dub_wav = INPUT_DIR / f"{ep_id}_dub.wav"
    ln_filter = (
        f"loudnorm=I={audio_cfg.get('master_lufs', -16)}:TP={audio_cfg.get('master_tp', -1.5)}:LRA={audio_cfg.get('master_lra', 11)}"
        if standalone_loudnorm
        else None
    )
    mix_segments_batched(fit_files, total_duration, dub_wav, clip_dir, batch_size=batch_size, loudnorm_filter=ln_filter)
    print(f"[OK] 完整中文配音总轨已生成: {dub_wav}", flush=True)

    ass_path = out_dir / f"{ep_id}.ass"
    srt_path = out_dir / f"{ep_id}.srt"
    write_subtitles(timed_segs, ass_path, srt_path, data=data, total_duration=total_duration)
    print(f"[OK] 增强版中文字幕（数字高亮 + 章节胶囊 + 顶部进度条）已生成: {ass_path}", flush=True)

    out_mp4 = out_dir / f"{ep_id}.mp4"
    escaped_ass = str(ass_path.resolve()).replace("\\", "\\\\").replace(":", "\\:")
    fonts_dir = (ROOT_DIR / "assets" / "fonts").resolve()
    escaped_fonts = str(fonts_dir).replace("\\", "\\\\").replace(":", "\\:")
    vf = (
        f"scale=1920:1080:force_original_aspect_ratio=decrease,"
        f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2,"
        f"subtitles='{escaped_ass}':fontsdir='{escaped_fonts}'"
    )
    print("[MUX] 正在将中文配音与硬字幕合成到 1080p@30fps 标准主片...", flush=True)
    subprocess.run(
        [
            FFMPEG_BIN,
            "-y",
            "-i",
            str(raw_video),
            "-i",
            str(dub_wav),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-vf",
            vf,
            "-r",
            str(fps),
            "-video_track_timescale",
            "15360",
            "-c:v",
            "libx264",
            "-preset",
            preset,
            "-crf",
            crf,
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ],
        check=True,
    )

    for idx, frac in enumerate((0.08, 0.48, 0.88), start=1):
        ts = max(1, int(total_duration * frac))
        snap = out_dir / f"preview_{idx:02d}.jpg"
        subprocess.run(
            [FFMPEG_BIN, "-y", "-ss", str(ts), "-i", str(out_mp4), "-frames:v", "1", "-q:v", "3", str(snap)],
            capture_output=True,
            check=True,
        )

    print(f"[DONE] 完整中文复刻主片已输出: {out_mp4}", flush=True)
    return out_mp4


def main() -> None:
    parser = argparse.ArgumentParser(description="完整复刻海外 16:9 科普视频为中文版")
    parser.add_argument("--script", required=True, type=Path, help="完整中文配音脚本 JSON")
    parser.add_argument("--force", action="store_true", help="忽略合规红线阻断强行继续")
    parser.add_argument("--standalone-loudnorm", action="store_true", help="独立输出时在干声阶段直接执行响度标准化")
    args = parser.parse_args()
    run_dub(args.script, force=args.force, standalone_loudnorm=args.standalone_loudnorm)


if __name__ == "__main__":
    main()
