#!/opt/homebrew/bin/python3.13
"""Batch-generate WeChat Channels 4:3 share covers (1440x1080) as cover_shipinhao_4x3.png.

For each rendered WeChat Channels episode missing cover_shipinhao_4x3.png,
picks the cleanest existing Chinese cover (preferring 6:7 -> 3:4 -> 16:9 -> 9:16),
fits it inside 1440x1080 without cropping or stretching any text, and seamlessly
extends the surrounding background gradient using row/column edge sampling +
soft feathering.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
OUT_DIR = ROOT_DIR / "out"
TARGET_W, TARGET_H = 1440, 1080


def _pick_source_cover(out_dir: Path, slug: str) -> Path | None:
    """Pick the cleanest source cover in priority order."""
    priority = [
        "cover_shipinhao_6x7.png",
        "cover_shipinhao_3x4.png",
        "cover_3x4.png",
        "cover.png",
        "cover-rework-20261212.png",
        f"{slug}_cover_landscape.jpeg",
        f"{slug}_cover_landscape.jpg",
        "cover_16x9.png",
        f"{slug}_cover.jpeg",
        f"{slug}_cover.jpg",
    ]
    for name in priority:
        p = out_dir / name
        if not p.is_file():
            continue
        # For landscape episodes where cover.png is 1280x720 with English subtitles
        # while cover_shipinhao_6x7.png is pure Chinese, cover_shipinhao_6x7.png wins above.
        try:
            with Image.open(p) as im:
                w, h = im.size
            if w >= 600 and h >= 600:
                return p
        except Exception:
            continue
    return None


def _make_seamless_4x3(src_path: Path, out_path: Path) -> tuple[int, int, str]:
    with Image.open(src_path) as im:
        im = im.convert("RGB")
        sw, sh = im.size

    src_ratio = sw / sh
    target_ratio = TARGET_W / TARGET_H  # 1.3333

    # Already ~4:3: high-quality resize directly
    if abs(src_ratio - target_ratio) < 0.03:
        out = im.resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)
        out.save(out_path, "PNG", optimize=True)
        return sw, sh, "direct_resize"

    if src_ratio < target_ratio:
        # Taller than 4:3 (e.g. 6:7, 3:4, 9:16): fit height to 1080, extend left & right seamlessly
        new_h = TARGET_H
        new_w = int(round(sw * (new_h / sh)))
        fg = im.resize((new_w, new_h), Image.Resampling.LANCZOS)
        arr = np.asarray(fg, dtype=np.float32)

        # Sample outer 14px strips on left and right for per-row background color
        strip = min(14, max(4, new_w // 40))
        left_col = np.median(arr[:, :strip, :], axis=1)   # (H, 3)
        right_col = np.median(arr[:, -strip:, :], axis=1)  # (H, 3)

        # Smooth vertically to eliminate any isolated stars/dots on edge
        bg = np.zeros((TARGET_H, TARGET_W, 3), dtype=np.float32)
        pad_left = (TARGET_W - new_w) // 2
        pad_right = TARGET_W - new_w - pad_left

        # Fill left side with left_col, right side with right_col, center interpolated
        if pad_left > 0:
            bg[:, :pad_left, :] = left_col[:, None, :]
        if pad_right > 0:
            bg[:, pad_left + new_w :, :] = right_col[:, None, :]
        # Fill center strip as linear blend between left_col and right_col
        t = np.linspace(0.0, 1.0, new_w, dtype=np.float32)[None, :, None]
        bg[:, pad_left : pad_left + new_w, :] = (
            left_col[:, None, :] * (1.0 - t) + right_col[:, None, :] * t
        )

        # Gentle blur on background so row transitions are silky smooth
        bg_img = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), "RGB")
        bg_img = bg_img.filter(ImageFilter.GaussianBlur(radius=18))

        # Soft-feather only the outer 20px on left/right of foreground
        feather = min(20, max(8, new_w // 45))
        mask = np.full((new_h, new_w), 255.0, dtype=np.float32)
        ramp = np.linspace(0.0, 255.0, feather, dtype=np.float32)
        mask[:, :feather] = ramp[None, :]
        mask[:, -feather:] = ramp[::-1][None, :]
        mask_img = Image.fromarray(mask.astype(np.uint8), "L")

        bg_img.paste(fg, (pad_left, 0), mask_img)
        bg_img.save(out_path, "PNG", optimize=True)
        return sw, sh, f"extend_lr({new_w}x{new_h})"
    else:
        # Wider than 4:3 (e.g. 16:9): fit width to 1440, extend top & bottom seamlessly
        new_w = TARGET_W
        new_h = int(round(sh * (new_w / sw)))
        fg = im.resize((new_w, new_h), Image.Resampling.LANCZOS)
        arr = np.asarray(fg, dtype=np.float32)

        strip = min(14, max(4, new_h // 40))
        top_row = np.median(arr[:strip, :, :], axis=0)     # (W, 3)
        bot_row = np.median(arr[-strip:, :, :], axis=0)    # (W, 3)

        bg = np.zeros((TARGET_H, TARGET_W, 3), dtype=np.float32)
        pad_top = (TARGET_H - new_h) // 2
        pad_bot = TARGET_H - new_h - pad_top

        if pad_top > 0:
            bg[:pad_top, :, :] = top_row[None, :, :]
        if pad_bot > 0:
            bg[pad_top + new_h :, :, :] = bot_row[None, :, :]
        t = np.linspace(0.0, 1.0, new_h, dtype=np.float32)[:, None, None]
        bg[pad_top : pad_top + new_h, :, :] = (
            top_row[None, :, :] * (1.0 - t) + bot_row[None, :, :] * t
        )

        bg_img = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), "RGB")
        bg_img = bg_img.filter(ImageFilter.GaussianBlur(radius=18))

        feather = min(20, max(8, new_h // 45))
        mask = np.full((new_h, new_w), 255.0, dtype=np.float32)
        ramp = np.linspace(0.0, 255.0, feather, dtype=np.float32)
        mask[:feather, :] = ramp[:, None]
        mask[-feather:, :] = ramp[::-1][:, None]
        mask_img = Image.fromarray(mask.astype(np.uint8), "L")

        bg_img.paste(fg, (0, pad_top), mask_img)
        bg_img.save(out_path, "PNG", optimize=True)
        return sw, sh, f"extend_tb({new_w}x{new_h})"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Overwrite existing cover_shipinhao_4x3.png")
    args = parser.parse_args()

    sys.path.insert(0, str(ROOT_DIR))
    from workbench.services.episodes import list_all_episodes

    meta_path = ROOT_DIR / "workbench" / "workspace_meta.json"
    ws_meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    eps = list_all_episodes(ws_meta)
    wx = [e for e in eps if e.get("primaryPlatform") == "wechat"]

    created = 0
    skipped_existing = 0
    skipped_no_video = 0
    failed = []

    for e in wx:
        slug = e["slug"]
        dir_slug = e.get("dirSlug") or slug
        od = OUT_DIR / dir_slug
        if not od.is_dir():
            skipped_no_video += 1
            continue
        mp4s = [f for f in os.listdir(od) if f.endswith(".mp4") and "demo" not in f and "bgm" not in f]
        if not mp4s:
            skipped_no_video += 1
            continue

        out_path = od / "cover_shipinhao_4x3.png"
        if out_path.is_file() and not args.force:
            skipped_existing += 1
            print(f"[SKIP] {slug:32s} already has cover_shipinhao_4x3.png")
            continue

        src = _pick_source_cover(od, slug)
        if not src:
            failed.append((slug, "no source cover found"))
            print(f"[FAIL] {slug:32s} no source cover found")
            continue

        try:
            sw, sh, mode = _make_seamless_4x3(src, out_path)
            created += 1
            print(f"[OK]   {slug:32s} {src.name} ({sw}x{sh}) -> cover_shipinhao_4x3.png ({mode})")
        except Exception as exc:
            failed.append((slug, str(exc)))
            print(f"[FAIL] {slug:32s} {exc}")

    print(f"\nDone: created={created}, skipped_existing={skipped_existing}, skipped_no_video={skipped_no_video}, failed={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
