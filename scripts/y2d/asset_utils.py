#!/usr/bin/env python3
"""
Step 3: 素材校验、纯色背景抠图与边缘透明留白裁切工具。
用法:
  python3 src/asset_utils.py check scripts_json/ep01.json
  python3 src/asset_utils.py clean assets/characters/normal/boy.png --tolerance 25
"""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parent.parent
MAX_IRASUTOYA_ASSETS = 20


def check_storyboard_assets(script_path: Path) -> None:
    data = json.loads(script_path.read_text(encoding="utf-8"))
    referenced: set[str] = set()

    bg = data.get("background")
    if bg:
        referenced.add(bg)

    for char_cfg in data.get("characters", {}).values():
        for sprite in char_cfg.get("sprites", {}).values():
            if sprite:
                referenced.add(sprite)

    for seg in data.get("segments", []):
        eff = seg.get("effect")
        if eff:
            referenced.add(eff)

    missing = [p for p in sorted(referenced) if not (ROOT_DIR / p).exists()]
    print(f"[INFO] 分镜引用素材总数: {len(referenced)} / {MAX_IRASUTOYA_ASSETS}")
    if len(referenced) > MAX_IRASUTOYA_ASSETS:
        print(f"[WARN] 素材数超过 {MAX_IRASUTOYA_ASSETS} 个上限，请精简以符合 Irasutoya 免费商用规则！")

    if missing:
        print("[MISSING] 以下素材缺失，需要补充或下载:")
        for p in missing:
            print(f"  - {p}")
    else:
        print("[OK] 所有素材文件均已就绪！")


def remove_solid_bg_and_crop(image_path: Path, tolerance: int = 25, out_path: Path | None = None) -> Path:
    """去除纯色背景（自动采样左上角像素颜色）并裁切多余透明留白。"""
    img = Image.open(image_path).convert("RGBA")
    arr = np.array(img)

    # 若原图四个角已经透明，仅做透明边缘裁切；否则按左上角颜色抠图
    corners_alpha = [arr[0, 0, 3], arr[0, -1, 3], arr[-1, 0, 3], arr[-1, -1, 3]]
    if min(corners_alpha) > 200:
        bg_rgb = arr[0, 0, :3].astype(np.int16)
        diff = np.abs(arr[:, :, :3].astype(np.int16) - bg_rgb).max(axis=2)
        mask = diff <= tolerance
        arr[mask, 3] = 0

    cleaned = Image.fromarray(arr, mode="RGBA")
    bbox = cleaned.getbbox()
    if bbox:
        cleaned = cleaned.crop(bbox)

    target = out_path or image_path.with_suffix(".png")
    cleaned.save(target, format="PNG")
    print(f"[OK] 已处理透明底并裁切留白: {target} ({cleaned.size[0]}x{cleaned.size[1]})")
    return target


def main():
    parser = argparse.ArgumentParser(description="素材合规检查与抠图裁切工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_check = sub.add_parser("check", help="检查分镜 JSON 所需素材是否齐全及数量是否 <= 20")
    p_check.add_argument("script", type=Path, help="分镜 JSON 路径")

    p_clean = sub.add_parser("clean", help="对图片执行纯色背景抠图并裁切透明留白")
    p_clean.add_argument("image", type=Path, help="待处理图片路径")
    p_clean.add_argument("--tolerance", type=int, default=25, help="纯色容差 (0~255)，默认 25")
    p_clean.add_argument("--out", type=Path, default=None, help="输出 PNG 路径（默认覆盖为同名 .png）")

    args = parser.parse_args()
    if args.cmd == "check":
        check_storyboard_assets(args.script)
    elif args.cmd == "clean":
        remove_solid_bg_and_crop(args.image, tolerance=args.tolerance, out_path=args.out)


if __name__ == "__main__":
    main()
