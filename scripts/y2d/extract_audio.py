#!/usr/bin/env python3
"""
Step 1: 从 YouTube/TikTok 链接或本地视频提取高质量音频，并保存原作者元数据。
用法:
  python3 src/extract_audio.py --url "https://www.youtube.com/shorts/xxxx" --ep ep01
  python3 src/extract_audio.py --local input_audio/raw.mp4 --author "原作者名" --ep ep01
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
INPUT_DIR = ROOT_DIR / "input_audio"


def _yt_dlp_bin() -> str:
    venv_bin = Path(sys.executable).with_name("yt-dlp")
    return str(venv_bin) if venv_bin.exists() else "yt-dlp"


def _js_runtime_args() -> list[str]:
    if shutil.which("deno"):
        return []
    for rt in ("node", "bun"):
        path = shutil.which(rt)
        if path:
            return ["--js-runtimes", f"{rt}:{path}"]
    return []


def extract_from_url(
    url: str,
    ep_id: str,
    cookies: str | None = None,
    cookies_from_browser: str | None = None,
) -> dict:
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    yt_dlp = _yt_dlp_bin()
    base_args = ["--no-playlist", *_js_runtime_args()]
    if cookies:
        base_args.extend(["--cookies", cookies])
    elif cookies_from_browser:
        base_args.extend(["--cookies-from-browser", cookies_from_browser])

    # 1. 获取原视频元数据
    meta_cmd = [yt_dlp, "--dump-single-json", *base_args, url]
    meta_proc = subprocess.run(meta_cmd, capture_output=True, text=True)
    if meta_proc.returncode != 0:
        raise RuntimeError(f"yt-dlp 获取元数据失败:\n{meta_proc.stderr.strip()}")
    info = json.loads(meta_proc.stdout)

    # 2. 提取高质量 WAV 音频（供 Whisper 与合成使用）
    out_template = str(INPUT_DIR / f"{ep_id}.%(ext)s")
    dl_cmd = [
        yt_dlp,
        *base_args,
        "-x",
        "--audio-format",
        "wav",
        "--audio-quality",
        "0",
        "-o",
        out_template,
        url,
    ]
    subprocess.run(dl_cmd, check=True)

    audio_path = INPUT_DIR / f"{ep_id}.wav"
    metadata = {
        "episode_id": ep_id,
        "title": info.get("title", ""),
        "author": info.get("uploader") or info.get("channel") or "Unknown",
        "url": info.get("webpage_url", url),
        "duration": info.get("duration"),
        "audio_path": str(audio_path.relative_to(ROOT_DIR)),
    }
    meta_file = INPUT_DIR / f"{ep_id}_meta.json"
    meta_file.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] 音频已保存: {audio_path}")
    print(f"[OK] 元数据已保存: {meta_file}")
    return metadata


def extract_from_local(local_path: str, ep_id: str, author: str, title: str, url: str) -> dict:
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    src = Path(local_path)
    if not src.exists():
        raise FileNotFoundError(f"找不到本地文件: {src}")

    audio_path = INPUT_DIR / f"{ep_id}.wav"
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(src),
        "-vn",
        "-acodec",
        "pcm_s16le",
        "-ar",
        "44100",
        "-ac",
        "2",
        str(audio_path),
    ]
    subprocess.run(cmd, check=True)

    metadata = {
        "episode_id": ep_id,
        "title": title or src.stem,
        "author": author or "Unknown",
        "url": url or "",
        "audio_path": str(audio_path.relative_to(ROOT_DIR)),
    }
    meta_file = INPUT_DIR / f"{ep_id}_meta.json"
    meta_file.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] 音频已提取: {audio_path}")
    print(f"[OK] 元数据已保存: {meta_file}")
    return metadata


def main():
    parser = argparse.ArgumentParser(description="提取原视频音频与作者元数据")
    parser.add_argument("--ep", required=True, help="剧集编号，例如 ep01")
    parser.add_argument("--url", help="YouTube / TikTok 原视频链接")
    parser.add_argument("--local", help="本地视频或音频文件路径")
    parser.add_argument("--author", default="Unknown", help="本地文件对应的原作者名称")
    parser.add_argument("--title", default="", help="本地文件对应的原标题")
    parser.add_argument("--cookies", help="yt-dlp cookies.txt 文件路径")
    parser.add_argument("--cookies-from-browser", help="从本地浏览器读取 cookies（如 chrome / safari / edge）")
    args = parser.parse_args()

    if args.url:
        extract_from_url(args.url, args.ep, cookies=args.cookies, cookies_from_browser=args.cookies_from_browser)
    elif args.local:
        extract_from_local(args.local, args.ep, args.author, args.title, "")
    else:
        parser.error("请至少提供 --url 或 --local 参数之一。")


if __name__ == "__main__":
    main()
