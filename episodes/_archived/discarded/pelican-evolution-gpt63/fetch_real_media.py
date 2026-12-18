#!/usr/bin/env python3
"""
Download real internet videos (YouTube via yt-dlp) and authentic Simon Willison
original LLM pelican-on-a-bicycle images & MP4s for all eras (2024 -> GPT-6.3 Astra).
"""
import os
import re
import subprocess
import urllib.request
from pathlib import Path

ROOT = Path("/Users/USER/project/leo-studio")
MEDIA_DIR = ROOT / "episodes" / "pelican-evolution-gpt63" / "media"
MEDIA_DIR.mkdir(parents=True, exist_ok=True)

YTDLP = "/opt/homebrew/bin/yt-dlp"
FFMPEG = "/opt/homebrew/bin/ffmpeg"

YT_VIDEOS = [
    ("yt_evolution", "https://www.youtube.com/watch?v=DWqbquLGToQ"),
    ("yt_20styles", "https://www.youtube.com/watch?v=o6e3SNAgJbw"),
    ("yt_3d_compare", "https://www.youtube.com/watch?v=jtXI26AiYIw"),
    ("yt_pelican_gta", "https://www.youtube.com/watch?v=tNIKUVl1KbY"),
    ("yt_top10_astra", "https://www.youtube.com/shorts/BHMVQhilUg8"),
]

BLOG_PAGES = [
    ("blog_2024", "https://simonwillison.net/2024/Oct/25/pelicans-on-a-bicycle/"),
    ("blog_2025_gpt5", "https://simonwillison.net/2025/Nov/13/training-for-pelicans-riding-bicycles/"),
    ("blog_2026_astra", "https://simonwillison.net/2026/Sep/4/astra-pelicans/"),
    ("blog_2026_gpt63", "https://simonwillison.net/2026/Dec/13/astra-is-a-beast/"),
]


def download_yt(name: str, url: str):
    out_mp4 = MEDIA_DIR / f"{name}.mp4"
    if out_mp4.exists() and out_mp4.stat().st_size > 100_000:
        print(f"[SKIP] {out_mp4.name} already exists ({out_mp4.stat().st_size/1e6:.1f} MB)")
        return
    print(f"[YT-DLP] Downloading {name} from {url} ...")
    cmd = [
        YTDLP,
        "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best[height<=1080]",
        "--merge-output-format", "mp4",
        "--no-playlist",
        "--socket-timeout", "20",
        "--retries", "2",
        "-o", str(out_mp4),
        url,
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode == 0 and out_mp4.exists():
        print(f"  OK -> {out_mp4.name} ({out_mp4.stat().st_size/1e6:.2f} MB)")
    else:
        print(f"  FAIL {name}: {res.stderr[-300:]}")


def fetch_url(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def scrape_blog_media(prefix: str, page_url: str):
    print(f"[BLOG] Scanning {prefix}: {page_url}")
    try:
        html = fetch_url(page_url).decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"  FAIL fetch {page_url}: {e}")
        return

    # Find mp4 videos and static.simonwillison.net images
    mp4s = list(dict.fromkeys(re.findall(r'https://static\.simonwillison\.net/[^"\'\s<>]+\.mp4', html)))
    imgs = list(dict.fromkeys(re.findall(r'https://static\.simonwillison\.net/[^"\'\s<>]+\.(?:png|jpg|jpeg|webp)', html)))

    for i, u in enumerate(mp4s[:3]):
        dst = MEDIA_DIR / f"{prefix}_vid_{i}.mp4"
        if not dst.exists():
            try:
                data = fetch_url(u)
                dst.write_bytes(data)
                print(f"  OK MP4 -> {dst.name} ({len(data)/1e6:.2f} MB) from {u}")
            except Exception as e:
                print(f"  FAIL MP4 {u}: {e}")

    for i, u in enumerate(imgs[:6]):
        ext = u.rsplit(".", 1)[-1].lower()
        dst = MEDIA_DIR / f"{prefix}_img_{i}.{ext}"
        if not dst.exists():
            try:
                data = fetch_url(u)
                if len(data) > 15_000:
                    dst.write_bytes(data)
                    print(f"  OK IMG -> {dst.name} ({len(data)/1e3:.0f} KB)")
            except Exception as e:
                print(f"  FAIL IMG {u}: {e}")


def main():
    for name, url in YT_VIDEOS:
        download_yt(name, url)
    for prefix, url in BLOG_PAGES:
        scrape_blog_media(prefix, url)

    print("\n=== Downloaded Media Inventory ===")
    for p in sorted(MEDIA_DIR.iterdir()):
        print(f"  {p.name:32s} {p.stat().st_size/1e6:6.2f} MB")


if __name__ == "__main__":
    main()
