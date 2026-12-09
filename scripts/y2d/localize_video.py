#!/usr/bin/env python3
"""
将下载的海外短视频原片（保留原动画画面）本地化为中文抖音版：
1. 支持微软 Edge Neural TTS (`edge-tts`) 与本地 VoiceStudio (`voicestudio`) 双引擎；
2. 自动裁剪每句配音首尾静音，并在超出原画面口型时间窗时自动轻微变速对齐（atempo），杜绝延迟与串台；
3. 用中文标题牌遮盖原视频英文标题框；
4. 在底部安全区叠加中文粗描边字幕；
5. 输出 output/<ep>/<ep>_final.mp4、发布文案与 3 张质检截图。
"""

import argparse
import asyncio
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from render_video import (
    draw_outlined_text,
    ep_output_dir,
    export_preview_frames,
    find_chinese_font,
    wrap_chinese_text,
)
from tts_voicestudio import DEFAULT_VOICE, ensure_backend_running, get_audio_duration, normalize_wav, synthesize_line

ROOT_DIR = Path(__file__).resolve().parent.parent
INPUT_DIR = ROOT_DIR / "input_audio"
OUTPUT_DIR = ROOT_DIR / "output"


async def _edge_tts_to_mp3(text: str, voice: str, rate: str, pitch: str, out_mp3: Path) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await communicate.save(str(out_mp3))


def synthesize_edge_line(text: str, voice: str, rate: str, pitch: str, out_wav: Path) -> None:
    tmp_mp3 = out_wav.with_suffix(".mp3")
    asyncio.run(_edge_tts_to_mp3(text, voice, rate, pitch, tmp_mp3))
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(tmp_mp3),
            "-ar",
            "44100",
            "-ac",
            "1",
            "-acodec",
            "pcm_s16le",
            str(out_wav),
        ],
        capture_output=True,
        check=True,
    )
    tmp_mp3.unlink(missing_ok=True)


def trim_and_fit_audio(src_wav: Path, dst_wav: Path, max_duration: float) -> float:
    """去除首尾静音，若时长仍超出画面窗口，则使用 atempo 轻微加速贴合窗口，防止口型延迟。"""
    trimmed = src_wav.with_name(src_wav.stem + "_trim.wav")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(src_wav),
            "-af",
            "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_silence=0.03:start_threshold=-45dB,areverse",
            "-ar",
            "44100",
            "-ac",
            "1",
            "-acodec",
            "pcm_s16le",
            str(trimmed),
        ],
        capture_output=True,
        check=True,
    )
    dur = get_audio_duration(trimmed)
    if dur <= 0.05:
        # 极端情况回退原音频
        trimmed = src_wav
        dur = get_audio_duration(trimmed)

    if max_duration > 0.3 and dur > max_duration:
        tempo = min(1.40, max(1.0, dur / max_duration))
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(trimmed),
                "-af",
                f"atempo={tempo:.3f}",
                "-ar",
                "44100",
                "-ac",
                "1",
                "-acodec",
                "pcm_s16le",
                str(dst_wav),
            ],
            capture_output=True,
            check=True,
        )
    else:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(trimmed),
                "-ar",
                "44100",
                "-ac",
                "1",
                "-acodec",
                "pcm_s16le",
                str(dst_wav),
            ],
            capture_output=True,
            check=True,
        )
    return get_audio_duration(dst_wav)


def build_dubbed_audio(data: dict, total_duration: float) -> tuple[Path, list[dict]]:
    ep_id = data["episode_id"]
    tts_cfg = data.get("tts", {})
    engine = tts_cfg.get("engine", "edge-tts")
    base_url = tts_cfg.get("base_url", "http://localhost:3900/v1")
    model = tts_cfg.get("model", "tts-1")

    if engine == "voicestudio":
        ensure_backend_running(base_url)

    clip_dir = INPUT_DIR / f"{ep_id}_dub_tts"
    clip_dir.mkdir(parents=True, exist_ok=True)
    characters = data.get("characters", {})
    segments = data.get("segments", [])

    # 先生成静音底轨
    silence_bed = clip_dir / "_bed.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=stereo",
            "-t",
            f"{total_duration:.3f}",
            "-acodec",
            "pcm_s16le",
            str(silence_bed),
        ],
        capture_output=True,
        check=True,
    )

    inputs = ["-i", str(silence_bed)]
    filter_parts = []
    mix_labels = ["[0:a]"]
    updated_segments = []

    for idx, seg in enumerate(segments):
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        speaker = seg.get("speaker", "kid")
        char_cfg = characters.get(speaker, {})
        voice = char_cfg.get("voice", "zh-CN-YunxiNeural" if engine == "edge-tts" else DEFAULT_VOICE)
        rate = char_cfg.get("rate", "+0%")
        pitch = char_cfg.get("pitch", "+0Hz")

        raw_wav = clip_dir / f"seg_{idx:03d}_raw.wav"
        fit_wav = clip_dir / f"seg_{idx:03d}_fit.wav"

        start_s = float(seg["start"])
        end_s = float(seg["end"])
        slot_dur = max(0.4, end_s - start_s)

        print(f"[{idx + 1}/{len(segments)}] {engine} 配音 ({speaker} / {voice}) [{start_s:.2f}s-{end_s:.2f}s]: {text}")
        if engine == "edge-tts":
            synthesize_edge_line(text, voice, rate, pitch, raw_wav)
        else:
            synthesize_line(base_url, model, voice, text, raw_wav)
            normalize_wav(raw_wav, raw_wav)

        actual_dur = trim_and_fit_audio(raw_wav, fit_wav, max_duration=slot_dur)
        delay_ms = int(round(start_s * 1000))
        inputs.extend(["-i", str(fit_wav)])
        in_idx = len(mix_labels)
        filter_parts.append(f"[{in_idx}:a]adelay={delay_ms}|{delay_ms},volume=1.35[a{in_idx}]")
        mix_labels.append(f"[a{in_idx}]")

        seg_copy = dict(seg)
        seg_copy["end"] = round(min(end_s + 0.15, start_s + actual_dur + 0.1), 2)
        updated_segments.append(seg_copy)

    out_wav = INPUT_DIR / f"{ep_id}_zh_dub.wav"
    filter_str = ";".join(filter_parts) + f";{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0[outa]"
    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", filter_str, "-map", "[outa]", "-acodec", "pcm_s16le", str(out_wav)]
    subprocess.run(cmd, capture_output=True, check=True)
    return out_wav, updated_segments


def render_localized(script_path: Path) -> None:
    from moviepy import AudioFileClip, VideoFileClip

    data = json.loads(script_path.read_text(encoding="utf-8"))
    ep_id = data["episode_id"]
    raw_video_path = ROOT_DIR / data["raw_video"]
    if not raw_video_path.exists():
        raise FileNotFoundError(f"找不到原视频: {raw_video_path}")

    raw_clip = VideoFileClip(str(raw_video_path))
    duration = raw_clip.duration
    w, h = raw_clip.size

    dub_wav, segments = build_dubbed_audio(data, duration)
    audio_clip = AudioFileClip(str(dub_wav))

    font_path = find_chinese_font()
    title_cfg = data.get("title_overlay", {})
    title_lines = title_cfg.get("text_lines", [])
    box = title_cfg.get("box", [155, 252, 925, 558])
    bg_color = title_cfg.get("bg_color", "#FFFFFF")
    text_color = title_cfg.get("text_color", "#111111")

    title_font = ImageFont.truetype(font_path, 74)
    sub_font = ImageFont.truetype(font_path, 58)
    characters = data.get("characters", {})

    def process_frame(get_frame, t: float) -> np.ndarray:
        frame = get_frame(t)
        canvas = Image.fromarray(frame).convert("RGBA")
        draw = ImageDraw.Draw(canvas)

        # 1. 覆盖英文标题框并绘制中文标题
        if title_lines:
            x1, y1, x2, y2 = box
            draw.rectangle([x1, y1, x2, y2], fill=bg_color)
            cx = (x1 + x2) // 2
            line_h = 88
            start_y = y1 + ((y2 - y1) - len(title_lines) * line_h) // 2 + line_h // 2
            for i, line in enumerate(title_lines):
                draw.text((cx, start_y + i * line_h), line, font=title_font, fill=text_color, anchor="mm")

        # 2. 叠加底部中文字幕（避开抖音底部 UI）
        active_seg = None
        for seg in segments:
            if seg["start"] <= t <= seg["end"]:
                active_seg = seg
                break

        if active_seg and active_seg.get("text"):
            sub_color = characters.get(active_seg.get("speaker", ""), {}).get("subtitle_color", "#FFE600")
            lines = wrap_chinese_text(active_seg["text"], sub_font, w - 160, draw)
            line_h = 74
            start_y = int(h * 0.78)
            for idx, line in enumerate(lines):
                draw_outlined_text(
                    draw,
                    (w // 2, start_y + idx * line_h),
                    line,
                    font=sub_font,
                    fill=sub_color,
                    stroke_fill="#000000",
                    stroke_width=6,
                    shadow=False,
                    anchor="mm",
                )

        return np.array(canvas.convert("RGB"))

    ep_output_dir(ep_id)
    out_mp4 = ep_output_dir(ep_id) / f"{ep_id}_final.mp4"
    localized_clip = raw_clip.transform(process_frame).with_audio(audio_clip)
    localized_clip.write_videofile(
        str(out_mp4),
        fps=raw_clip.fps or 24,
        codec="libx264",
        audio_codec="aac",
        preset="medium",
        threads=4,
    )

    # 生成抖音发布文案
    tags = " ".join(data.get("douyin_tags", ["#搞笑动画", "#沙雕日常"]))
    headline = " ".join(title_lines)
    pub_txt = ep_output_dir(ep_id) / f"{ep_id}_publish.txt"
    pub_txt.write_text(
        f"【抖音发布标题 / 正文】\n"
        f"{headline}，太真实了哈哈哈哈！😂 {tags}\n\n"
        f"【参考来源】\n"
        f"{data.get('source', {}).get('url', '')}\n",
        encoding="utf-8",
    )

    previews = export_preview_frames(out_mp4, ep_id, duration)
    print(f"[OK] 中文抖音版成片已输出: {out_mp4}")
    print(f"[OK] 发布文案已输出: {pub_txt}")
    print(f"[OK] 质检截图已输出: {[str(p) for p in previews]}")


def main():
    parser = argparse.ArgumentParser(description="将下载的海外短视频原片本地化为中文抖音版")
    parser.add_argument("--script", required=True, type=Path, help="本地化配置 JSON 路径")
    args = parser.parse_args()
    render_localized(args.script)


if __name__ == "__main__":
    main()
