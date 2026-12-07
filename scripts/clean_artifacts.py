#!/usr/bin/env python3
"""Safe disk cleanup tool for rendered dry masters, published temp props, and y2d caches.

Dry-run by default; pass --apply to actually delete matched files.
"""

from __future__ import annotations

import argparse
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
                candidates.append(
                    Candidate(
                        category="redundant_dry_mp4",
                        path=dry_path,
                        size_bytes=dry_path.stat().st_size,
                    )
                )

    if published_dir.exists():
        for props_path in sorted(published_dir.rglob("input_props.json")):
            if props_path.is_file():
                candidates.append(
                    Candidate(
                        category="published_input_props",
                        path=props_path,
                        size_bytes=props_path.stat().st_size,
                    )
                )

    if include_cache:
        for cache_sub in (
            root / ".cache" / "y2d" / "downloads",
            root / ".cache" / "y2d" / "input_audio",
        ):
            if not cache_sub.exists():
                continue
            for f in sorted(cache_sub.rglob("*")):
                if f.is_file():
                    candidates.append(
                        Candidate(
                            category="y2d_cache",
                            path=f,
                            size_bytes=f.stat().st_size,
                        )
                    )

    return candidates


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Safely clean redundant *_dry.mp4, published input_props.json, and optional y2d cache."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually delete files (default is dry-run).",
    )
    parser.add_argument(
        "--include-cache",
        action="store_true",
        help="Also clean files under .cache/y2d/downloads and .cache/y2d/input_audio.",
    )
    args = parser.parse_args()

    root = Path.cwd()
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
        "y2d_cache": "y2d cache files (.cache/y2d/downloads & input_audio)",
    }

    total_bytes = 0
    deleted_bytes = 0
    deleted_count = 0
    failed_count = 0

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
        if failed_count:
            print(f"Failed files  : {failed_count}")
            return 1
    else:
        print("Dry-run only: no files were deleted. Re-run with --apply to delete.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
