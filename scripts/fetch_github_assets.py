#!/usr/bin/env python3
"""
零 Google Flow 方案 A 自动化助手：
对目标 GitHub 仓库执行 shallow + sparse-checkout，精准拉取官方演示视频（MP4/GIF 转 30fps MP4）
与高清 UI 截图，自动归位到 public/episodes/<slug>/clips/ 与 public/episodes/<slug>/media/。
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
PUBLIC_DIR = ROOT_DIR / "public"

VIDEO_EXTS = {".mp4", ".mov", ".webm", ".m4v"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
GIF_EXTS = {".gif"}
SKIP_PATH_PARTS = ("node_modules", "vendor", "__pycache__", ".git", "test", "tests", "fixtures", "icons", "icon")
SKIP_NAME_HINTS = ("favicon", "badge", "shield", "sponsor", "avatar", "wechat", "alipay", "qrcode", "qr_")
PRIORITY_DIRS = ("demo", "docs", "media", "assets", "screenshots", "screenshot", "images", "img", "public", ".github")

GITHUB_URL_RE = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


def _score_path(rel: str) -> tuple[int, int]:
    low = rel.lower()
    ext = Path(low).suffix
    ext_score = 30 if ext in VIDEO_EXTS else (20 if ext in GIF_EXTS else 10)
    dir_score = 10 if any(f"/{d}/" in f"/{low}" for d in PRIORITY_DIRS) else 0
    demo_score = 15 if any(k in low for k in ("demo", "preview", "showcase", "hero", "dark", "ui", "screen")) else 0
    return (ext_score + dir_score + demo_score, -len(rel))


def _safe_filename(rel: str, used: set[str]) -> str:
    stem = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(rel).stem).strip("_") or "asset"
    ext = Path(rel).suffix.lower()
    cand = f"{stem}{ext}"
    idx = 2
    while cand.lower() in used:
        cand = f"{stem}_{idx}{ext}"
        idx += 1
    used.add(cand.lower())
    return cand


def _convert_gif_to_mp4(gif_path: Path, mp4_path: Path) -> bool:
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(gif_path),
        "-movflags",
        "+faststart",
        "-pix_fmt",
        "yuv420p",
        "-vf",
        "fps=30,scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-c:v",
        "libx264",
        "-crf",
        "20",
        str(mp4_path),
    ]
    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return res.returncode == 0 and mp4_path.is_file() and mp4_path.stat().st_size > 0


def fetch_github_assets(repo_url: str, slug: str, max_videos: int = 4, max_images: int = 8) -> dict[str, list[str]]:
    clean_url = repo_url.strip()
    m = GITHUB_URL_RE.match(clean_url)
    if not m:
        raise ValueError("仅支持标准 GitHub 仓库地址（格式：https://github.com/owner/repo）")
    owner, repo = m.group(1), m.group(2)
    clone_url = f"https://github.com/{owner}/{repo}.git"

    clips_dir = PUBLIC_DIR / "episodes" / slug / "clips"
    media_dir = PUBLIC_DIR / "episodes" / slug / "media"
    clips_dir.mkdir(parents=True, exist_ok=True)
    media_dir.mkdir(parents=True, exist_ok=True)

    saved_clips: list[str] = []
    saved_media: list[str] = []

    with tempfile.TemporaryDirectory(prefix="gh_assets_") as td:
        repo_dir = Path(td) / "repo"
        print(f"🔎 正在浅克隆仓库索引: {owner}/{repo} ...", flush=True)
        subprocess.run(
            ["git", "clone", "--depth", "1", "--filter=blob:none", "--no-checkout", clone_url, str(repo_dir)],
            check=True,
        )
        ls_out = subprocess.check_output(
            ["git", "-C", str(repo_dir), "ls-tree", "-r", "--name-only", "HEAD"],
            text=True,
        )
        candidates: list[str] = []
        for line in ls_out.splitlines():
            rel = line.strip()
            if not rel:
                continue
            low = rel.lower()
            ext = Path(low).suffix
            if ext not in VIDEO_EXTS and ext not in IMAGE_EXTS and ext not in GIF_EXTS:
                continue
            parts = set(Path(low).parts[:-1])
            if parts & set(SKIP_PATH_PARTS):
                continue
            name = Path(low).name
            if any(h in name for h in SKIP_NAME_HINTS):
                continue
            candidates.append(rel)

        if not candidates:
            print("⚠️ 仓库内未发现可直接拉取的 MP4 / GIF / 截图素材。", flush=True)
            return {"clips": [], "media": []}

        candidates.sort(key=_score_path, reverse=True)
        video_cands = [c for c in candidates if Path(c).suffix.lower() in VIDEO_EXTS | GIF_EXTS][: max_videos * 2]
        image_cands = [c for c in candidates if Path(c).suffix.lower() in IMAGE_EXTS][: max_images * 2]
        selected = list(dict.fromkeys(video_cands + image_cands))

        print(f"📦 命中 {len(candidates)} 个候选媒体文件，正在稀疏拉取前 {len(selected)} 个高清素材...", flush=True)
        subprocess.run(
            ["git", "-C", str(repo_dir), "sparse-checkout", "set", "--no-cone", *selected],
            check=True,
        )
        subprocess.run(["git", "-C", str(repo_dir), "checkout", "HEAD"], check=True)

        used_clips: set[str] = {p.name.lower() for p in clips_dir.iterdir() if p.is_file()}
        used_media: set[str] = {p.name.lower() for p in media_dir.iterdir() if p.is_file()}

        for rel in video_cands:
            if len(saved_clips) >= max_videos:
                break
            src_file = repo_dir / rel
            if not src_file.is_file():
                continue
            size_kb = src_file.stat().st_size / 1024
            ext = src_file.suffix.lower()
            if ext in GIF_EXTS:
                if size_kb < 120:
                    continue
                mp4_name = _safe_filename(Path(rel).with_suffix(".mp4").name, used_clips)
                dest = clips_dir / mp4_name
                print(f"🎞️ GIF 转 30fps MP4: {rel} ({size_kb:.0f}KB) -> {dest.name}", flush=True)
                if _convert_gif_to_mp4(src_file, dest):
                    saved_clips.append(f"episodes/{slug}/clips/{dest.name}")
            else:
                if size_kb < 80:
                    continue
                fname = _safe_filename(rel, used_clips)
                dest = clips_dir / fname
                shutil.copy2(src_file, dest)
                print(f"✅ 拉取视频: {rel} ({size_kb / 1024:.2f}MB) -> {dest.name}", flush=True)
                saved_clips.append(f"episodes/{slug}/clips/{dest.name}")

        for rel in image_cands:
            if len(saved_media) >= max_images:
                break
            src_file = repo_dir / rel
            if not src_file.is_file():
                continue
            size_kb = src_file.stat().st_size / 1024
            if size_kb < 35:
                continue
            fname = _safe_filename(rel, used_media)
            dest = media_dir / fname
            shutil.copy2(src_file, dest)
            print(f"🖼️ 拉取截图: {rel} ({size_kb:.0f}KB) -> {dest.name}", flush=True)
            saved_media.append(f"episodes/{slug}/media/{dest.name}")

    print(f"\n🎉 素材拉取完成：视频/动图 {len(saved_clips)} 个，高清截图 {len(saved_media)} 张", flush=True)
    for p in saved_clips + saved_media:
        print(f"   • public/{p}", flush=True)
    return {"clips": saved_clips, "media": saved_media}


def main() -> None:
    parser = argparse.ArgumentParser(description="稀疏克隆 GitHub 仓库官方 Demo 视频与高清截图")
    parser.add_argument("--repo", required=True, help="GitHub 仓库 URL，例如 https://github.com/owner/repo")
    parser.add_argument("--slug", required=True, help="目标剧集 slug")
    parser.add_argument("--max-videos", type=int, default=4)
    parser.add_argument("--max-images", type=int, default=8)
    args = parser.parse_args()
    try:
        fetch_github_assets(args.repo, args.slug, max_videos=args.max_videos, max_images=args.max_images)
    except Exception as exc:
        print(f"❌ 拉取失败: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
