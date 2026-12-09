"""FFmpeg / FFprobe 音视频公共工具（含分批混音、静音裁剪、时间格式化）。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def _resolve_bin(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for prefix in ("/opt/homebrew/bin", "/usr/local/bin"):
        cand = Path(prefix) / name
        if cand.exists():
            return str(cand)
    return name


FFMPEG_BIN = _resolve_bin("ffmpeg")
FFPROBE_BIN = _resolve_bin("ffprobe")


def get_audio_duration(audio_path: Path) -> float:
    cmd = [
        FFPROBE_BIN,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(proc.stdout.strip())


def make_silence_wav(out_wav: Path, duration: float, sample_rate: int = 44100, channels: str = "mono") -> None:
    cmd = [
        FFMPEG_BIN,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"anullsrc=r={sample_rate}:cl={channels}",
        "-t",
        f"{duration:.3f}",
        "-acodec",
        "pcm_s16le",
        str(out_wav),
    ]
    subprocess.run(cmd, capture_output=True, check=True)


def normalize_wav(src_wav: Path, dst_wav: Path, sample_rate: int = 44100) -> None:
    cmd = [
        FFMPEG_BIN,
        "-y",
        "-i",
        str(src_wav),
        "-ar",
        str(sample_rate),
        "-ac",
        "1",
        "-acodec",
        "pcm_s16le",
        str(dst_wav),
    ]
    subprocess.run(cmd, capture_output=True, check=True)


def trim_and_fit(src_wav: Path, dst_wav: Path, max_dur: float, max_tempo: float = 1.42) -> float:
    """去除首尾静音，若超出时间窗则用 atempo 无变调加速对齐。"""
    trimmed = src_wav.with_name(src_wav.stem + "_trim.wav")
    subprocess.run(
        [
            FFMPEG_BIN,
            "-y",
            "-i",
            str(src_wav),
            "-af",
            "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-45dB,"
            "areverse,silenceremove=start_periods=1:start_silence=0.03:start_threshold=-45dB,areverse",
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
    if dur <= 0.1:
        trimmed = src_wav
        dur = get_audio_duration(trimmed)

    af = []
    if max_dur > 0.4 and dur > max_dur:
        tempo = min(max_tempo, dur / max_dur)
        af.append(f"atempo={tempo:.4f}")
    cmd = [FFMPEG_BIN, "-y", "-i", str(trimmed)]
    if af:
        cmd.extend(["-af", ",".join(af)])
    cmd.extend(["-ar", "44100", "-ac", "1", "-acodec", "pcm_s16le", str(dst_wav)])
    subprocess.run(cmd, capture_output=True, check=True)
    return get_audio_duration(dst_wav)


def _mix_chunk(
    bed_wav: Path,
    items: list[tuple[float, Path]],
    out_wav: Path,
    work_dir: Path,
    tag: str,
    loudnorm_filter: str | None = None,
) -> None:
    inputs = ["-i", str(bed_wav)]
    filter_parts = []
    mix_labels = ["[0:a]"]
    for i, (start_s, wav_p) in enumerate(items, start=1):
        delay_ms = int(round(start_s * 1000))
        inputs.extend(["-i", str(wav_p)])
        filter_parts.append(f"[{i}:a]adelay={delay_ms}|{delay_ms}[a{i}]")
        mix_labels.append(f"[a{i}]")

    tail = f"amix=inputs={len(mix_labels)}:duration=first:normalize=0"
    if loudnorm_filter:
        tail += f",{loudnorm_filter}"
    filter_script = work_dir / f"_mix_{tag}.ffscript"
    filter_script.write_text(
        ";\n".join(filter_parts) + f";\n{''.join(mix_labels)}{tail}[outa]\n",
        encoding="utf-8",
    )
    subprocess.run(
        [
            FFMPEG_BIN,
            "-y",
            *inputs,
            "-filter_complex_script",
            str(filter_script),
            "-map",
            "[outa]",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-acodec",
            "pcm_s16le",
            str(out_wav),
        ],
        capture_output=True,
        check=True,
    )


def mix_segments_batched(
    fit_files: list[tuple[float, Path]],
    total_duration: float,
    out_wav: Path,
    work_dir: Path,
    batch_size: int = 35,
    loudnorm_filter: str | None = None,
) -> None:
    """分批混音合成完整音轨，避免长视频分段过多时 FFmpeg 文件句柄或内存溢出。"""
    bed_wav = work_dir / "_bed.wav"
    make_silence_wav(bed_wav, total_duration, sample_rate=44100, channels="stereo")

    if len(fit_files) <= batch_size:
        _mix_chunk(bed_wav, fit_files, out_wav, work_dir, "all", loudnorm_filter=loudnorm_filter)
        return

    batch_wavs: list[tuple[float, Path]] = []
    for bi in range(0, len(fit_files), batch_size):
        chunk = fit_files[bi : bi + batch_size]
        b_wav = work_dir / f"_batch_{bi // batch_size:02d}.wav"
        _mix_chunk(bed_wav, chunk, b_wav, work_dir, f"b{bi // batch_size:02d}", loudnorm_filter=None)
        batch_wavs.append((0.0, b_wav))

    _mix_chunk(bed_wav, batch_wavs, out_wav, work_dir, "final", loudnorm_filter=loudnorm_filter)


def fmt_mmss(sec: float) -> str:
    m = int(sec // 60)
    s = int(round(sec % 60))
    if s == 60:
        m += 1
        s = 0
    return f"{m:02d}:{s:02d}"


def fmt_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def fmt_srt_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    ms = int(round((sec - int(sec)) * 1000))
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
