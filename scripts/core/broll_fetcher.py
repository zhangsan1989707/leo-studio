#!/opt/homebrew/bin/python3.13
"""
Official Wikimedia Commons Video API B-roll fetcher & 1080x1920 H.264 normalizer for leo-studio.
Downloads free-license (CC0/CC-BY/Public Domain) scientific, medical, and lifestyle video clips
and normalizes them into crisp 1080x1920 30fps silent B-roll clips under public/episodes/<slug>/videos/.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "public"
WIKI_HEADERS = {
    "User-Agent": "KepuVideoEditorialBot/2.0 (https://commons.wikimedia.org; educational editorial use)"
}


def search_wikimedia_videos(query: str, limit: int = 6) -> list[dict]:
    """Query official Wikimedia Commons API for real video clips (WebM/MP4/OGV)."""
    params = urllib.parse.urlencode({
        "action": "query",
        "generator": "search",
        "gsrsearch": f"{query} filetype:video",
        "gsrnamespace": "6",
        "gsrlimit": "12",
        "prop": "imageinfo",
        "iiprop": "url|size|mime|duration",
        "format": "json",
    })
    url = f"https://commons.wikimedia.org/w/api.php?{params}"
    try:
        req = urllib.request.Request(url, headers=WIKI_HEADERS)
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        pages = data.get("query", {}).get("pages", {})
        results: list[dict] = []
        for p in sorted(pages.values(), key=lambda x: x.get("index", 99)):
            ii = (p.get("imageinfo") or [{}])[0]
            mime = str(ii.get("mime") or "")
            sz = int(ii.get("size") or 0)
            dur = float(ii.get("duration") or 0)
            u = str(ii.get("url") or "")
            title = str(p.get("title") or "")
            if any(k in mime for k in ("webm", "mp4", "ogg")) and 120_000 < sz < 55_000_000 and dur >= 3.5:
                results.append({"title": title, "url": u, "duration": dur, "size": sz})
            if len(results) >= limit:
                break
        return results
    except Exception as e:
        print(f"  [Wiki API err] {query}: {e}", flush=True)
        return []


def has_black_or_flat_frames(mp4_path: Path, sample_times: tuple[float, ...] = (1.0, 4.0, 7.5)) -> tuple[bool, str]:
    """Check sampled frames via FFmpeg + Pillow; reject black, near-black, or flat single-color clips."""
    if not mp4_path.is_file() or mp4_path.stat().st_size < 100_000:
        return True, "file_too_small"
    bad_count = 0
    checked = 0
    with tempfile.TemporaryDirectory() as tmpd:
        for idx, t in enumerate(sample_times):
            frame_png = Path(tmpd) / f"f_{idx}.png"
            r = subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-ss", str(t), "-i", str(mp4_path), "-frames:v", "1", str(frame_png)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20,
            )
            if r.returncode != 0 or not frame_png.is_file():
                continue
            checked += 1
            with Image.open(frame_png) as im:
                st = ImageStat.Stat(im.convert("L"))
                mean, std = st.mean[0], st.stddev[0]
            if mean < 12.0 or std < 8.0:
                bad_count += 1
    if checked == 0:
        return True, "probe_failed"
    if bad_count >= max(1, (checked + 1) // 2):
        return True, f"dark_or_flat({bad_count}/{checked})"
    return False, "ok"


def download_and_normalize(url: str, dst: Path, max_sec: float = 10.0) -> bool:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_file() and dst.stat().st_size > 150_000:
        print(f"  [SKIP exists] {dst.relative_to(ROOT)}", flush=True)
        return True
    tmp = dst.with_suffix(".raw_dl")
    try:
        req = urllib.request.Request(url, headers=WIKI_HEADERS)
        with urllib.request.urlopen(req, timeout=45) as resp:
            tmp.write_bytes(resp.read())
        # Probe duration to skip black intro if long video
        start_ss = "0"
        try:
            pr = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(tmp)],
                capture_output=True, text=True, timeout=10,
            )
            dur = float(pr.stdout.strip() or "0")
            if dur > 25:
                start_ss = "5"
        except Exception:
            pass

        cmd = [
            "ffmpeg", "-y", "-ss", start_ss, "-i", str(tmp),
            "-t", str(max_sec),
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,eq=contrast=1.08:saturation=1.12,format=yuv420p",
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-movflags", "+faststart",
            str(dst),
        ]
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        tmp.unlink(missing_ok=True)
        if res.returncode == 0 and dst.is_file() and dst.stat().st_size > 120_000:
            is_bad, reason = has_black_or_flat_frames(dst)
            if is_bad:
                dst.unlink(missing_ok=True)
                print(f"  [REJECT {reason}] {dst.name} (from {url})", flush=True)
                return False
            mb = dst.stat().st_size / (1024 * 1024)
            print(f"  [B-ROLL OK] {dst.relative_to(ROOT)} ({mb:.1f} MB)", flush=True)
            return True
    except Exception as e:
        tmp.unlink(missing_ok=True)
        print(f"  [DL FAIL] {dst.name}: {e}", flush=True)
    return False


def generate_broll_from_images(slug: str, image_paths: list[Path], target_count: int = 4, duration_sec: float = 10.0) -> list[str]:
    """Generate 1080x1920 30fps Ken-Burns zoompan B-roll MP4 clips from local real photos (4 varied motions)."""
    valid_imgs = [p for p in image_paths if p.is_file()]
    if not valid_imgs:
        raise FileNotFoundError("未找到可用本地图片用于生成 Ken-Burns B-roll")
    out_dir = PUBLIC / "episodes" / slug / "videos"
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = int(round(duration_sec * 30))
    motions = [
        f"zoompan=z='min(zoom+0.0006,1.18)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30",
        f"zoompan=z='1.12':x='(iw-iw/zoom)*on/{frames}':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30",
        f"zoompan=z='max(1.18-0.0006*on,1.02)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30",
        f"zoompan=z='1.12':x='(iw-iw/zoom)*(1-on/{frames})':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30",
    ]
    saved_rels: list[str] = []
    with tempfile.TemporaryDirectory() as tmpd:
        for idx in range(target_count):
            src_img = valid_imgs[idx % len(valid_imgs)]
            # Convert via Pillow first to avoid WebP-disguised-as-JPG decoder issues
            clean_png = Path(tmpd) / f"src_{idx:02d}.png"
            with Image.open(src_img) as im:
                rgb = im.convert("RGB")
                sc = max(1440 / rgb.width, 2560 / rgb.height)
                rgb = rgb.resize((max(1440, int(rgb.width * sc)), max(2560, int(rgb.height * sc))), Image.Resampling.LANCZOS)
                x0 = (rgb.width - 1440) // 2
                y0 = (rgb.height - 2560) // 2
                rgb.crop((x0, y0, x0 + 1440, y0 + 2560)).save(clean_png)
            dst = out_dir / f"broll-{idx + 1:02d}.mp4"
            vf = f"{motions[idx % len(motions)]},eq=contrast=1.06:saturation=1.10,format=yuv420p"
            cmd = [
                "ffmpeg", "-y", "-loop", "1", "-i", str(clean_png),
                "-vf", vf, "-t", str(duration_sec),
                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                "-movflags", "+faststart", str(dst),
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            saved_rels.append(f"episodes/{slug}/videos/{dst.name}")
            print(f"  [KEN-BURNS OK] {dst.relative_to(ROOT)} <- {src_img.name}", flush=True)
    return saved_rels


def fetch_episode_broll(slug: str, queries: list[str], target_count: int = 4) -> list[str]:
    print(f"\n=== Fetching {target_count} real B-roll videos for {slug} ===", flush=True)
    out_dir = PUBLIC / "episodes" / slug / "videos"
    out_dir.mkdir(parents=True, exist_ok=True)
    seen_urls: set[str] = set()
    candidates: list[dict] = []
    for q in queries:
        for item in search_wikimedia_videos(q, limit=4):
            if item["url"] not in seen_urls:
                seen_urls.add(item["url"])
                candidates.append(item)

    print(f"  Found {len(candidates)} candidate Wikimedia videos", flush=True)
    saved_rels: list[str] = []
    for item in candidates:
        if len(saved_rels) >= target_count:
            break
        dst = out_dir / f"broll-{len(saved_rels) + 1:02d}.mp4"
        if download_and_normalize(item["url"], dst):
            saved_rels.append(f"episodes/{slug}/videos/{dst.name}")
    print(f"  => Ready: {len(saved_rels)}/{target_count} clips for {slug}", flush=True)
    return saved_rels


GENERIC_AI_TOOLS_BROLL_QUERIES = {"computer", "coding", "technology", "server", "typing", "office"}


def infer_queries_from_script(script_path: Path, allow_generic_fallback: bool = False) -> tuple[str, list[str]]:
    """Read slug and brollQueries from script.json.

    For `ai_tools`, refuses silent fallback to generic computer/typing B-roll unless
    `allow_generic_fallback=True`, preventing off-topic stock footage in the first 7 seconds.
    """
    data = json.loads(script_path.read_text(encoding="utf-8"))
    slug = str(data.get("slug") or script_path.parent.name)
    explicit = data.get("brollQueries")
    if isinstance(explicit, list):
        cleaned = [str(q).strip() for q in explicit if str(q).strip()]
        if cleaned:
            return slug, cleaned
    track = str(data.get("contentTrack") or "")
    if track == "extreme_science":
        return slug, ["microscope", "laboratory", "science", "cells", "brain", "space"]
    if track == "ai_tools":
        if not allow_generic_fallback:
            raise ValueError(
                f"[{slug}] ai_tools 剧集缺少主题专属 brollQueries：禁止静默回退到通用 computer/typing 素材（极易推高前 2s 跳出率）。"
                "请在 script.json 中显式提供与具体软件/硬件强相关的英文 brollQueries，或改用 --from-images 传入官方实机截图/录屏，"
                "或在命令行显式传入 --queries / --allow-generic-fallback。"
            )
        return slug, ["computer", "coding", "technology", "server", "typing", "office"]
    if track == "ai_frontier":
        return slug, ["robot", "server", "circuit", "data center", "technology", "city night"]
    return slug, ["city", "coffee", "people", "street night", "office", "nature"]


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Fetch & normalize CC-licensed 1080x1920 30fps B-roll MP4 clips from Wikimedia Commons."
    )
    parser.add_argument("target", nargs="?", help="Episode slug or path to episodes/<slug>/script.json")
    parser.add_argument("--slug", default=None, help="Episode slug (optional if target is given)")
    parser.add_argument(
        "--queries",
        default=None,
        help="Comma-separated 1-2 word English Wikimedia search queries (e.g. 'heart,cardiac,ECG,hospital')",
    )
    parser.add_argument("--count", type=int, default=4, help="Number of B-roll clips to fetch (default: 4)")
    parser.add_argument(
        "--from-images",
        nargs="+",
        default=None,
        help="Local news/topic image paths to turn into 4 Ken-Burns zoompan B-roll MP4 clips (recommended for breaking news)",
    )
    parser.add_argument(
        "--allow-generic-fallback",
        action="store_true",
        help="Explicitly allow generic computer/typing B-roll fallback when ai_tools script.json omits brollQueries",
    )
    args = parser.parse_args()

    slug = args.slug
    queries: list[str] = []
    if args.queries:
        queries = [q.strip() for q in args.queries.split(",") if q.strip()]

    allow_fallback = bool(args.allow_generic_fallback or queries or args.from_images)

    if args.target:
        p = Path(args.target)
        if p.is_file() and p.suffix == ".json":
            inferred_slug, inferred_queries = infer_queries_from_script(p, allow_generic_fallback=allow_fallback)
            slug = slug or inferred_slug
            if not queries:
                queries = inferred_queries
        else:
            slug = slug or args.target
            sp = ROOT / "episodes" / slug / "script.json"
            if not queries and sp.is_file():
                _, queries = infer_queries_from_script(sp, allow_generic_fallback=allow_fallback)

    if not slug:
        parser.error("Provide an episode slug or path to script.json (e.g. `broll_fetcher.py my-slug --queries 'coffee,cafe,street'`)")

    if args.from_images:
        imgs = [Path(x) for x in args.from_images]
        generate_broll_from_images(slug, imgs, target_count=args.count)
        return

    if not queries:
        queries = ["technology", "science", "city", "laboratory"]

    saved = fetch_episode_broll(slug, queries, target_count=args.count)
    if len(saved) < args.count:
        print(f"  ⚠️ Only {len(saved)}/{args.count} clips fetched. Try broader 1-2 word English --queries.", flush=True)


if __name__ == "__main__":
    main()
