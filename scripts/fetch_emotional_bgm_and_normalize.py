#!/opt/homebrew/bin/python3.13
"""
1. Loudness-normalizes all public/bgm/hot_*.mp3 tracks to -14 LUFS (Douyin/WeChat Channels standard).
2. Downloads 5 deeply emotional Piano + Strings + Cello tracks (CC-BY 4.0) into public/bgm/emo_*.mp3,
   masters them to -14 LUFS, verifies with ffprobe, and updates catalog.json + LICENSE_CREDITS.md.
"""

from __future__ import annotations

import json
import os
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List

ROOT = Path("/Users/USER/project/kepu-video")
BGM_DIR = ROOT / "public" / "bgm"
CATALOG_PATH = BGM_DIR / "catalog.json"
CREDITS_PATH = BGM_DIR / "LICENSE_CREDITS.md"
FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"

BASE_MP3_URL = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/"
PIECES_JSON_URL = "https://incompetech.com/music/royalty-free/pieces.json"

EMOTIONAL_TRACKS: List[Dict] = [
    {
        "id": "emo_bittersweet_strings",
        "title": "Bittersweet",
        "filename": "Bittersweet.mp3",
        "label": "浓烈催泪弦乐钢琴 · 孤夜宿命感 (74 BPM)",
        "bpm": 74,
        "best_for": "视频号深情独白、深夜孤独感、遗憾与释怀（高浓情感）",
    },
    {
        "id": "emo_sad_trio_cello",
        "title": "Sad Trio",
        "filename": "Sad Trio.mp3",
        "label": "大提琴小提琴钢琴三重奏 · 极强共情 (68 BPM)",
        "bpm": 68,
        "best_for": "人性心理痛点、人生转折、走心情感故事、高转发泪点",
    },
    {
        "id": "emo_lasting_hope",
        "title": "Lasting Hope",
        "filename": "Lasting Hope.mp3",
        "label": "孤独黑夜到微光希望 · 钢琴渐强 (72 BPM)",
        "bpm": 72,
        "best_for": "低谷治愈、暗夜暖金视觉散文、先抑后扬的情绪弧线",
    },
    {
        "id": "emo_winter_reflections",
        "title": "Winter Reflections",
        "filename": "Winter Reflections.mp3",
        "label": "冬夜独行钢琴弦乐 · 温柔克制 (76 BPM)",
        "bpm": 76,
        "best_for": "30岁人生感悟、深夜思考、治愈系心理科普",
    },
    {
        "id": "emo_touching_circle",
        "title": "Touching Moments Five - Circle",
        "filename": "Touching Moments Five - Circle.mp3",
        "label": "层层递进深情配乐 · 情绪爆发 (80 BPM)",
        "bpm": 80,
        "best_for": "成长逆袭、亲情友情共鸣、结尾金句情绪拉满",
    },
]


def probe_mp3(path: Path) -> float | None:
    try:
        out = subprocess.check_output(
            [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            stderr=subprocess.DEVNULL,
        ).decode().strip()
        dur = float(out)
        return dur if dur > 5.0 else None
    except Exception:
        return None


def loudnorm_inplace(path: Path) -> bool:
    """Normalizes MP3 to -14 LUFS (standard full Douyin/WeChat loudness)."""
    tmp = path.with_name(f"{path.stem}.norm_tmp.mp3")
    try:
        subprocess.run(
            [
                FFMPEG, "-y", "-loglevel", "error",
                "-i", str(path),
                "-af", "loudnorm=I=-14:TP=-1.2:LRA=8",
                "-c:a", "libmp3lame", "-b:a", "192k",
                str(tmp),
            ],
            check=True,
            timeout=60,
        )
        if tmp.exists() and tmp.stat().st_size > 50_000:
            os.replace(tmp, path)
            return True
    except Exception as exc:
        print(f"  [NORM ERR] {path.name}: {exc}")
    finally:
        tmp.unlink(missing_ok=True)
    return False


def download_file(url: str, dest: Path) -> bool:
    try:
        res = subprocess.run(
            ["curl", "-fsSL", "--connect-timeout", "10", "--max-time", "30", "-A", "Mozilla/5.0", "-o", str(dest), url],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=35,
        )
        if res.returncode != 0 or not dest.exists() or dest.stat().st_size < 50_000:
            dest.unlink(missing_ok=True)
            return False
        return True
    except Exception as exc:
        dest.unlink(missing_ok=True)
        print(f"  [DL ERR] {url}: {exc}")
        return False


def main() -> None:
    # 1. Normalize all existing hot_*.mp3 to -14 LUFS
    norm_ok = 0
    for p in sorted(BGM_DIR.glob("hot_*.mp3")):
        if loudnorm_inplace(p):
            norm_ok += 1
            print(f"  [NORM -14 LUFS] {p.name}", flush=True)

    # 2. Fetch pieces.json for exact filenames
    filename_map = {}
    try:
        req = urllib.request.Request(PIECES_JSON_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            pieces = json.loads(resp.read().decode("utf-8"))
        for piece in pieces:
            if piece.get("title") and piece.get("filename"):
                filename_map[piece["title"].lower()] = piece["filename"]
    except Exception:
        pass

    catalog: List[Dict] = json.loads(CATALOG_PATH.read_text(encoding="utf-8")) if CATALOG_PATH.exists() else []
    by_id = {x["id"]: x for x in catalog}
    credits_lines = CREDITS_PATH.read_text(encoding="utf-8").splitlines() if CREDITS_PATH.exists() else []

    emo_ok = []
    emo_fail = []
    for item in EMOTIONAL_TRACKS:
        tid = item["id"]
        dest = BGM_DIR / f"{tid}.mp3"
        fname = filename_map.get(item["title"].lower(), item["filename"])
        url = BASE_MP3_URL + urllib.parse.quote(fname)
        print(f"  [GET] {dest.name} <- {fname} ...", flush=True)
        if not dest.exists() or probe_mp3(dest) is None:
            if not download_file(url, dest):
                emo_fail.append((tid, fname))
                continue
        loudnorm_inplace(dest)
        dur = probe_mp3(dest)
        if dur is None:
            dest.unlink(missing_ok=True)
            emo_fail.append((tid, fname))
            continue
        print(f"        OK -14 LUFS ({dur:.1f}s, {dest.stat().st_size // 1024} KB)", flush=True)
        emo_ok.append((tid, item["title"], dur))
        by_id[tid] = {
            "id": tid,
            "file": f"bgm/{tid}.mp3",
            "label": item["label"],
            "bpm": item["bpm"],
            "best_for": item["best_for"],
            "license": "CC-BY 4.0 (Kevin MacLeod / incompetech.com)",
        }
        credit_line = f'- `{tid}.mp3` — "{item["title"]}" Kevin MacLeod (incompetech.com) Licensed under Creative Commons: By Attribution 4.0 License http://creativecommons.org/licenses/by/4.0/'
        if credit_line not in credits_lines:
            credits_lines.append(credit_line)

    CATALOG_PATH.write_text(json.dumps(list(by_id.values()), ensure_ascii=False, indent=2), encoding="utf-8")
    CREDITS_PATH.write_text("\n".join(credits_lines) + "\n", encoding="utf-8")
    print(f"\n[DONE] normalized_hot={norm_ok}, emotional_added={len(emo_ok)}/{len(EMOTIONAL_TRACKS)}, failed={len(emo_fail)}, total_catalog={len(by_id)}")
    if emo_fail:
        print("Failed:", emo_fail)


if __name__ == "__main__":
    main()
