#!/usr/bin/env python3
"""Batch-ingest AI-generated vocal MP4 tracks from public/bgm/ into:
1. Loudness-normalized (-14 LUFS, 192k) MP3 in public/bgm/
2. public/bgm/catalog.json (non-destructive append/update by id)
3. out/qishui-release/<stem>/ (44.1kHz 16-bit WAV master, .lrc, .txt, 30s peak clip)

Usage:
  /opt/homebrew/bin/python3.13 scripts/ingest_ai_vocal_bgm.py \
    --input "public/bgm/新歌.mp4" \
    --id vocal_epic_science_zh \
    --label "原创中文人声燃向科普 · 新歌 (120 BPM)" \
    --bpm 120 \
    --best-for "硬核科普、科技突破、高燃叙事"
"""

import argparse
import json
import os
import re
import subprocess
import wave
import struct
import math
from pathlib import Path

FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"
REPO_ROOT = Path("/Users/USER/project/kepu-video")
BGM_DIR = REPO_ROOT / "public" / "bgm"
CATALOG_PATH = BGM_DIR / "catalog.json"
QISHUI_ROOT = REPO_ROOT / "out" / "qishui-release"


def run(cmd):
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\n{res.stderr}")
    return res.stdout


def extract_subtitles(mp4_path: Path, lrc_path: Path, txt_path: Path, title: str, artist: str = "AI 风向标"):
    srt_tmp = lrc_path.with_suffix(".srt")
    res = subprocess.run(
        [FFMPEG, "-y", "-i", str(mp4_path), "-map", "0:s:0", str(srt_tmp)],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0 or not srt_tmp.exists():
        return False

    raw = srt_tmp.read_text(encoding="utf-8", errors="ignore")
    srt_tmp.unlink(missing_ok=True)
    blocks = [b.strip() for b in re.split(r"\n\s*\n", raw.strip()) if b.strip()]
    lrc_lines = [f"[ti:{title}]", f"[ar:{artist}]", f"[al:{title}]", ""]
    txt_lines = [f"作词：{artist}", f"作曲：{artist}", ""]

    time_re = re.compile(r"(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->")
    vocal_blocks = []
    for blk in blocks:
        lines = [l.strip() for l in blk.splitlines() if l.strip()]
        if len(lines) < 3:
            continue
        m = time_re.search(lines[1])
        if not m:
            continue
        hh, mm, ss, ms = map(int, m.groups())
        total_min = hh * 60 + mm
        cs = ms // 10
        cleaned_lines = []
        for cl in lines[2:]:
            t = re.sub(r"<[^>]+>", "", cl)
            t = re.sub(r"[♪♫（）()\[\]【】]", "", t)
            t = re.sub(r"\.\.\.+", "", t)
            t = re.sub(r"\s+", " ", t).strip()
            if t:
                cleaned_lines.append(t)
        if cleaned_lines:
            vocal_blocks.append((total_min, ss, cs, cleaned_lines))

    n = len(vocal_blocks)
    prev_text = None
    for idx, (total_min, ss, cs, clines) in enumerate(vocal_blocks):
        if idx == 0:
            active = clines[0]
        elif idx == n - 1:
            active = clines[-1]
        elif len(clines) >= 3:
            active = clines[1]
        else:
            active = clines[1] if (len(clines) == 2 and clines[0] == prev_text) else clines[0]
        prev_text = active
        lrc_lines.append(f"[{total_min:02d}:{ss:02d}.{cs:02d}]{active}")
        txt_lines.append(active)

    lrc_path.write_text("\n".join(lrc_lines) + "\n", encoding="utf-8")
    txt_path.write_text("\n".join(txt_lines) + "\n", encoding="utf-8")
    return True


def find_peak_30s(wav_path: Path) -> int:
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        nframes = wf.getnframes()
        total_sec = int(nframes / sr)
        if total_sec <= 32:
            return 0
        sec_rms = []
        chunk = sr * ch
        for _ in range(total_sec):
            data = wf.readframes(sr)
            samples = struct.unpack(f"<{len(data)//2}h", data)
            if not samples:
                sec_rms.append(0.0)
                continue
            rms = math.sqrt(sum(s * s for s in samples) / len(samples)) / 32768.0
            sec_rms.append(rms)
    best_start, best_val = 0, -1.0
    for start in range(0, max(1, len(sec_rms) - 30)):
        val = sum(sec_rms[start : start + 30]) / 30.0
        if val > best_val:
            best_val = val
            best_start = start
    return best_start


def ingest(mp4_path: Path, track_id: str, label: str, bpm: int, best_for: str, artist: str = "AI 风向标"):
    title = mp4_path.stem
    mp3_out = BGM_DIR / f"{track_id}.mp3"
    rel_dir = QISHUI_ROOT / title
    rel_dir.mkdir(parents=True, exist_ok=True)
    wav_out = rel_dir / f"{title}_汽水投稿母带_44k16bit.wav"

    # 1. -14 LUFS normalized WAV master (44.1kHz, 16-bit stereo)
    run([
        FFMPEG, "-y", "-i", str(mp4_path),
        "-vn", "-af", "loudnorm=I=-14:TP=-1.2:LRA=8",
        "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le",
        str(wav_out),
    ])

    # 2. -14 LUFS 192k MP3 for public/bgm/
    run([
        FFMPEG, "-y", "-i", str(wav_out),
        "-c:a", "libmp3lame", "-b:a", "192k",
        str(mp3_out),
    ])

    # 3. 30s chorus/peak clip
    peak_start = find_peak_30s(wav_out)
    m1, s1 = divmod(peak_start, 60)
    m2, s2 = divmod(peak_start + 30, 60)
    clip_out = rel_dir / f"{title}_副歌高潮片段_{m1:02d}m{s1:02d}s-{m2:02d}m{s2:02d}s.mp3"
    run([
        FFMPEG, "-y", "-ss", str(peak_start), "-t", "30",
        "-i", str(wav_out), "-c:a", "libmp3lame", "-b:a", "192k",
        str(clip_out),
    ])

    # 4. Lyrics if embedded
    has_lrc = extract_subtitles(
        mp4_path,
        rel_dir / f"{title}_同步歌词.lrc",
        rel_dir / f"{title}_纯文本歌词.txt",
        title=title,
        artist=artist,
    )

    # 5. Register in catalog.json
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    entry = {
        "id": track_id,
        "file": f"bgm/{track_id}.mp3",
        "label": label,
        "bpm": bpm,
        "best_for": best_for,
        "license": "AI 原创生成（非独家自用/免版权）",
    }
    replaced = False
    for i, item in enumerate(catalog):
        if item.get("id") == track_id:
            catalog[i] = entry
            replaced = True
            break
    if not replaced:
        catalog.append(entry)
    CATALOG_PATH.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({
        "id": track_id,
        "mp3": str(mp3_out),
        "wav": str(wav_out),
        "clip": str(clip_out),
        "peak_window": f"{m1:02d}:{s1:02d}-{m2:02d}:{s2:02d}",
        "has_lyrics": has_lrc,
        "catalog_total": len(catalog),
    }, ensure_ascii=False, indent=2))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--bpm", type=int, default=100)
    p.add_argument("--best-for", required=True)
    p.add_argument("--artist", default="AI 风向标")
    args = p.parse_args()
    ingest(Path(args.input), args.id, args.label, args.bpm, args.best_for, args.artist)


if __name__ == "__main__":
    main()
