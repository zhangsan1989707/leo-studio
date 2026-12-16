#!/usr/bin/env python3
"""Safe disk cleanup & cold-archive tool for leo-studio.

Dry-run by default; pass --apply to actually delete matched files,
or --archive-cold <dir> to move out/已发布 and out/归档 out of the repo.
"""

from __future__ import annotations

import argparse
import shutil
from dataclasses import dataclass
from pathlib import Path

ONE_MIB = 1024 * 1024


@dataclass
class Candidate:
    category: str
    path: Path
    size_bytes: int


def format_size(size_bytes: int) -> str:
    if size_bytes >= 1024**3:
        return f"{size_bytes / (1024**3):.2f} GiB"
    return f"{size_bytes / ONE_MIB:.2f} MiB"


def find_candidates(root: Path, include_cache: bool) -> list[Candidate]:
    candidates: list[Candidate] = []
    out_dir = root / "out"
    published_dir = out_dir / "已发布"

    if out_dir.exists():
        for dry_path in sorted(out_dir.rglob("*_dry.mp4")):
            if not dry_path.is_file():
                continue
            stem = dry_path.name[: -len("_dry.mp4")]
            final_path = dry_path.with_name(f"{stem}_final.mp4")
            if final_path.is_file() and final_path.stat().st_size > ONE_MIB:
                candidates.append(Candidate("redundant_dry_mp4", dry_path, dry_path.stat().st_size))

    if published_dir.exists():
        for props_path in sorted(published_dir.rglob("input_props.json")):
            if props_path.is_file():
                candidates.append(Candidate("published_input_props", props_path, props_path.stat().st_size))

    public_tmp = root / "public" / "tmp"
    if public_tmp.is_dir():
        for f in sorted(public_tmp.rglob("*")):
            if f.is_file():
                candidates.append(Candidate("public_tmp", f, f.stat().st_size))

    if include_cache:
        for cache_sub in (
            root / ".cache" / "y2d" / "downloads",
            root / ".cache" / "y2d" / "input_audio",
        ):
            if not cache_sub.exists():
                continue
            for f in sorted(cache_sub.rglob("*")):
                if f.is_file():
                    candidates.append(Candidate("y2d_cache", f, f.stat().st_size))

    return candidates


def archive_cold_outputs(root: Path, target_dir: Path, apply: bool) -> int:
    """Move out/已发布 and out/归档 into an external cold archive directory."""
    buckets = [root / "out" / "已发布", root / "out" / "归档"]
    total = 0
    for b in buckets:
        if not b.is_dir():
            continue
        sz = sum(f.stat().st_size for f in b.rglob("*") if f.is_file())
        total += sz
        dst = target_dir / b.name
        if apply:
            target_dir.mkdir(parents=True, exist_ok=True)
            dst.mkdir(parents=True, exist_ok=True)
            moved = 0
            for item in sorted(b.iterdir()):
                dest_item = dst / item.name
                if dest_item.exists():
                    continue
                shutil.move(str(item), str(dest_item))
                moved += 1
            print(f"  [MOVED] {b.relative_to(root)} -> {dst} ({moved} items, {format_size(sz)})")
        else:
            print(f"  [WOULD MOVE] {b.relative_to(root)} -> {dst} ({format_size(sz)})")
    print(f"Cold archive total: {format_size(total)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Safely clean redundant *_dry.mp4, public/tmp, published input_props.json, and cold-archive out/."
    )
    parser.add_argument("--apply", action="store_true", help="Actually delete/move files (default is dry-run).")
    parser.add_argument("--include-cache", action="store_true", help="Also clean .cache/y2d/downloads & input_audio.")
    parser.add_argument("--archive-cold", type=str, default=None, help="Move out/已发布 & out/归档 to external directory.")
    args = parser.parse_args()

    root = Path.cwd()
    if args.archive_cold:
        return archive_cold_outputs(root, Path(args.archive_cold).expanduser().resolve(), apply=args.apply)

    candidates = find_candidates(root, include_cache=args.include_cache)
    mode = "APPLY" if args.apply else "DRY-RUN"
    print(f"[{mode}] Scanning {root} (include_cache={args.include_cache})")

    if not candidates:
        print("No reclaimable files found.")
        return 0

    by_category: dict[str, list[Candidate]] = {}
    for item in candidates:
        by_category.setdefault(item.category, []).append(item)

    category_labels = {
        "redundant_dry_mp4": "Redundant *_dry.mp4 (with >1 MiB *_final.mp4)",
        "published_input_props": "Temporary input_props.json in out/已发布/",
        "public_tmp": "Leftover temporary media in public/tmp/",
        "y2d_cache": "y2d cache files (.cache/y2d/downloads & input_audio)",
    }

    total_bytes = deleted_bytes = deleted_count = failed_count = 0
    for cat, items in by_category.items():
        cat_bytes = sum(c.size_bytes for c in items)
        total_bytes += cat_bytes
        print(f"\n== {category_labels.get(cat, cat)} ({len(items)} files, {format_size(cat_bytes)}) ==")
        for c in items:
            rel = c.path.relative_to(root)
            if args.apply:
                try:
                    c.path.unlink()
                    deleted_bytes += c.size_bytes
                    deleted_count += 1
                    print(f"  [DELETED] {rel} ({format_size(c.size_bytes)})")
                except OSError as exc:
                    failed_count += 1
                    print(f"  [ERROR]   {rel}: {exc}")
            else:
                print(f"  [WOULD DELETE] {rel} ({format_size(c.size_bytes)})")

    print("\n--- Summary ---")
    print(f"Matched files : {len(candidates)}")
    print(f"Total size    : {format_size(total_bytes)} ({total_bytes / (1024**3):.3f} GiB)")
    if args.apply:
        print(f"Deleted files : {deleted_count} ({format_size(deleted_bytes)} freed)")
        return 1 if failed_count else 0
    print("Dry-run only: no files were deleted. Re-run with --apply to delete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
