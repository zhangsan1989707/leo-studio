#!/usr/bin/env python3
"""
youtube2douyin 一键端到端流水线编排入口：
串联 compliance -> dub -> package -> clip -> qc 全流程，并支持分阶段执行与临时文件清理。

常用用法:
  # 1. 合规与字数质检
  python3 src/pipeline.py check --script scripts_json/life_peak_full_zh.json

  # 2. 一键全流程（质检 -> 配音合成主片 -> 封面/Cold Open/BGM 终版/发布文案 -> 终检）
  python3 src/pipeline.py run --script scripts_json/life_peak_full_zh.json --clean-temp

  # 3. 仅重新生成封面或发布文案
  python3 src/pipeline.py package --script scripts_json/life_peak_full_zh.json --covers-only

  # 4. 一鱼两吃：从 16:9 终版一键截取 45~60s 抖音 9:16 高潮引流短切
  python3 src/pipeline.py clip --video output/life_peak_full_zh/life_peak_full_zh_final.mp4 \
    --start 325 --end 385 --line1 "为什么47岁最难熬?!" --line2 "连黑猩猩都逃不过U型低谷"

  # 5. 清理指定作品的中间大文件
  python3 src/pipeline.py clean --ep life_peak_full_zh
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from clip_highlight import clip_highlight
from common.config import INPUT_DIR, OUTPUT_DIR
from douyin_compliance import check_json_detailed, check_text_file, print_report
from dub_full_video import run_dub
from package_full_zh import run_package


def clean_intermediates(ep_id: str, include_tts_cache: bool = False) -> None:
    """清理大体积中间产物（保留最终 _final.mp4、封面、字幕、发布文案）。"""
    out_dir = OUTPUT_DIR / ep_id
    removed = []

    dry_mp4 = out_dir / f"{ep_id}_dry.mp4"
    if dry_mp4.exists():
        dry_mp4.unlink()
        removed.append(str(dry_mp4))

    for pattern in ("_tmp_*.mp4", "_tmp_*.txt"):
        for p in out_dir.glob(pattern):
            p.unlink(missing_ok=True)
            removed.append(str(p))

    tts_dir = INPUT_DIR / f"{ep_id}_tts"
    if tts_dir.exists():
        if include_tts_cache:
            shutil.rmtree(tts_dir)
            removed.append(str(tts_dir))
        else:
            for p in tts_dir.iterdir():
                if not p.name.endswith("_raw.wav"):
                    if p.is_file():
                        p.unlink(missing_ok=True)
                        removed.append(str(p))

    print(f"[CLEAN] 已清理 {ep_id} 共 {len(removed)} 个中间文件/目录。")


def cmd_check(args: argparse.Namespace) -> None:
    findings = check_json_detailed(args.script)
    n_block, n_warn = print_report(findings, args.script)
    data = json.loads(args.script.read_text(encoding="utf-8"))
    pub_txt = OUTPUT_DIR / data["episode_id"] / "douyin_publish_info.txt"
    if pub_txt.exists():
        pf = check_text_file(pub_txt)
        pb, pw = print_report(pf, pub_txt)
        n_block += pb
        n_warn += pw
    if n_block > 0 or (args.strict_warn and n_warn > 0):
        sys.exit(1)


def cmd_dub(args: argparse.Namespace) -> None:
    run_dub(args.script, force=args.force, standalone_loudnorm=args.standalone_loudnorm)


def cmd_package(args: argparse.Namespace) -> None:
    run_package(
        args.script,
        covers_only=args.covers_only,
        publish_only=args.publish_only,
        force=args.force,
        use_zoompan=not args.no_zoompan,
        fast_copy=args.fast_copy,
        bgm_override=args.bgm,
    )


def cmd_run(args: argparse.Namespace) -> None:
    data = json.loads(args.script.read_text(encoding="utf-8"))
    ep_id = data["episode_id"]

    if not args.skip_dub:
        run_dub(args.script, force=args.force, standalone_loudnorm=False)

    run_package(
        args.script,
        covers_only=False,
        publish_only=False,
        force=args.force,
        use_zoompan=not args.no_zoompan,
        fast_copy=args.fast_copy,
        bgm_override=args.bgm,
    )

    if args.clean_temp:
        clean_intermediates(ep_id, include_tts_cache=False)

    print(f"[PIPELINE DONE] {ep_id} 全流程交付物已就绪: {OUTPUT_DIR / ep_id}")


def cmd_clip(args: argparse.Namespace) -> None:
    clip_highlight(
        args.video,
        start=args.start,
        end=args.end,
        line1=args.line1,
        line2=args.line2,
        tag=args.tag,
        cta=args.cta,
        out_mp4=args.out,
        force=args.force,
    )


def cmd_clean(args: argparse.Namespace) -> None:
    clean_intermediates(args.ep, include_tts_cache=args.all_tts)


def main() -> None:
    parser = argparse.ArgumentParser(description="youtube2douyin 一键端到端流水线编排工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_check = sub.add_parser("check", help="执行脚本与发布文案的合规与字数质检")
    p_check.add_argument("--script", required=True, type=Path)
    p_check.add_argument("--strict-warn", action="store_true")
    p_check.set_defaults(func=cmd_check)

    p_dub = sub.add_parser("dub", help="仅执行中文配音与 1080p 主片压制")
    p_dub.add_argument("--script", required=True, type=Path)
    p_dub.add_argument("--force", action="store_true")
    p_dub.add_argument("--standalone-loudnorm", action="store_true")
    p_dub.set_defaults(func=cmd_dub)

    p_pkg = sub.add_parser("package", help="仅执行四尺寸封面、Cold Open/Outro 拼接、BGM 混音与发布包生成")
    p_pkg.add_argument("--script", required=True, type=Path)
    p_pkg.add_argument("--covers-only", action="store_true")
    p_pkg.add_argument("--publish-only", action="store_true")
    p_pkg.add_argument("--no-zoompan", action="store_true")
    p_pkg.add_argument("--fast-copy", action="store_true")
    p_pkg.add_argument("--bgm", default=None)
    p_pkg.add_argument("--force", action="store_true")
    p_pkg.set_defaults(func=cmd_package)

    p_run = sub.add_parser("run", help="端到端执行：质检 -> 配音主片 -> 封面与终版打包 -> 可选清理中间产物")
    p_run.add_argument("--script", required=True, type=Path)
    p_run.add_argument("--skip-dub", action="store_true", help="跳过主片配音，直接复用已有主片打包")
    p_run.add_argument("--no-zoompan", action="store_true")
    p_run.add_argument("--fast-copy", action="store_true")
    p_run.add_argument("--bgm", default=None)
    p_run.add_argument("--force", action="store_true")
    p_run.add_argument("--clean-temp", action="store_true", help="完成后自动清理 _dry.mp4 与非 raw 中间 WAV")
    p_run.set_defaults(func=cmd_run)

    p_clip = sub.add_parser("clip", help="从 16:9 长片一键生成 9:16 抖音高潮引流短切")
    p_clip.add_argument("--video", required=True, type=Path)
    p_clip.add_argument("--start", required=True, type=float)
    p_clip.add_argument("--end", required=True, type=float)
    p_clip.add_argument("--line1", required=True)
    p_clip.add_argument("--line2", required=True)
    p_clip.add_argument("--tag", default="")
    p_clip.add_argument("--cta", default="完整深度解析 → 点主页看合集")
    p_clip.add_argument("--out", type=Path, default=None)
    p_clip.add_argument("--force", action="store_true")
    p_clip.set_defaults(func=cmd_clip)

    p_clean = sub.add_parser("clean", help="清理指定作品的中间大文件")
    p_clean.add_argument("--ep", required=True, help="剧集 ID（如 life_peak_full_zh）")
    p_clean.add_argument("--all-tts", action="store_true", help="同时删除 VoiceStudio *_raw.wav 缓存")
    p_clean.set_defaults(func=cmd_clean)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
