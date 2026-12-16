#!/usr/bin/env python3
"""科普短视频全自动流水线 v3 (Edge-TTS 并发时间轴 + Remotion Fast Renderer + FFmpeg 母带)."""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
PUBLIC_DIR = ROOT_DIR / "public"
OUT_DIR = ROOT_DIR / "out"
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

# Re-export core symbols for workbench/server.py and downstream callers
from core.assets import ensure_episode_assets  # noqa: E402, F401
from core.publish_info import (  # noqa: E402, F401
    _infer_tags,
    _truncate_text,
    merge_timeline_for_publish_info,
    write_douyin_publish_info,
)
from core.tts import (  # noqa: E402, F401
    POLYPHONE_TTS_MAP,
    fallback_words_from_text,
    mix_bgm_and_master,
    prepare_tts_text,
    probe_duration,
    resolve_bgm_file,
    restore_display_words,
    synthesize_episode_assets,
)
from core.validator import (  # noqa: E402, F401
    VALID_SCENE_TYPES,
    VALID_THEMES,
    _detect_content_track,
    resolve_theme,
    validate_script,
)
from core.viral_scorer import auto_optimize_script, score_episode_script  # noqa: E402, F401
from core.templates import TEMPLATE_CATALOG, build_script_from_template  # noqa: E402, F401


def run_cmd(cmd: list[str], cwd: Path = ROOT_DIR) -> None:
    print(f"▶ Running: {' '.join(cmd)}")
    subprocess.run(cmd, cwd=str(cwd), check=True)


def _browser_args() -> list[str]:
    exe = os.environ.get("REMOTION_BROWSER_EXECUTABLE", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    try:
        return [f"--browser-executable={exe}"] if exe and Path(exe).exists() else []
    except PermissionError:
        return []


def render_video_and_cover(
    episode: dict, aspect: str = "vertical", keep_dry: bool = False, skip_qc: bool = False
) -> Path:
    slug = episode["slug"]
    ep_out_dir = OUT_DIR / slug
    ep_out_dir.mkdir(parents=True, exist_ok=True)
    props_file = ep_out_dir / "input_props.json"
    props_file.write_text(json.dumps({"episode": {**episode, "bgmFile": None}}, ensure_ascii=False, indent=2), encoding="utf-8")

    bgm_rel = episode.get("bgmFile")
    bgm_abs = (PUBLIC_DIR / bgm_rel) if bgm_rel else None
    bgm_vol = float(episode.get("bgmVolume", 0.26))
    fast_script, qc_script, browser_args = ROOT_DIR / "scripts" / "render_fast.mjs", ROOT_DIR / "scripts" / "visual_qc.py", _browser_args()

    targets: list[tuple[str, str, str, str, str]] = []
    if aspect in ("vertical", "both"):
        targets.append(("9:16 竖屏 (1080x1920)", "KepuCover", "KepuVideo", "", "_cover.jpeg"))
    if aspect in ("landscape", "both"):
        targets.append(("16:9 横屏 (1920x1080)", "KepuCoverLandscape", "KepuVideoLandscape", "_landscape", "_cover_landscape.jpeg"))

    last_final = ep_out_dir / f"{slug}_final.mp4"
    outputs_summary: list[str] = []
    for label, cover_comp, video_comp, suffix, cover_suffix in targets:
        dry_path = ep_out_dir / f"{slug}{suffix}_dry.mp4"
        final_path = ep_out_dir / f"{slug}{suffix}_final.mp4"
        cover_path = ep_out_dir / f"{slug}{cover_suffix}"
        if fast_script.exists():
            print(f"\n🚀 [Step 3/4] render_fast.mjs 加速渲染 {label} (主题: {episode.get('theme', 'dark_yellow')})...")
            run_cmd(["node", str(fast_script), "--props", str(props_file), "--cover-comp", cover_comp, "--video-comp", video_comp, "--cover-out", str(cover_path), "--video-out", str(dry_path)])
            if suffix == "" and aspect == "vertical":
                land_cov = ep_out_dir / f"{slug}_cover_landscape.jpeg"
                run_cmd(["node", str(fast_script), "--props", str(props_file), "--cover-comp", "KepuCoverLandscape", "--cover-out", str(land_cov)])
                outputs_summary.append(f"🖼️ 16:9 横封面: {land_cov}")
        else:
            print(f"\n🖼️ [Step 3/4] Remotion 渲染 {label} 封面与视频 (主题: {episode.get('theme', 'dark_yellow')})...")
            run_cmd(["npx", "remotion", "still", "src/index.ts", cover_comp, str(cover_path), f"--props={props_file}", "--image-format=jpeg", "--jpeg-quality=95", *browser_args])
            run_cmd(["npx", "remotion", "render", "src/index.ts", video_comp, str(dry_path), f"--props={props_file}", "--codec=h264", "--image-format=png", "--pixel-format=yuv420p", "--color-space=bt709", "--crf=16", "--concurrency=3", "--timeout=120000", *browser_args])

        bg_meta = episode.get("beatGrid") or {}
        print(f"\n🎚️ [Step 4/4] FFmpeg 侧链闪避混音 [{bgm_rel or '无BGM'}] + -16 LUFS 母带...")
        mix_bgm_and_master(
            dry_path,
            bgm_abs,
            final_path,
            bgm_vol=bgm_vol,
            bgm_start_sec=float(bg_meta.get("bgmStartSec") or 0.0),
            bgm_rms_db=bg_meta.get("rmsDb"),
        )
        if not keep_dry and final_path.exists() and final_path.stat().st_size > 100 * 1024:
            dry_path.unlink(missing_ok=True)
        if not skip_qc and qc_script.exists():
            run_cmd([sys.executable, str(qc_script), str(final_path), "--cover", str(cover_path)])
        last_final = final_path
        outputs_summary.extend([f"📹 {label} 成片: {final_path}", f"🖼️ {label} 封面: {cover_path}"])

    douyin_txt = write_douyin_publish_info(episode, ep_out_dir)
    print("\n" + "=" * 65 + "\n🎉 成片制作完成！\n" + "\n".join(outputs_summary) + f"\n📝 抖音文案标签: {douyin_txt}\n" + "=" * 65 + "\n")
    return last_final


def swap_bgm_fast(video_path: Path, bgm_name: str, bgm_vol: float = 0.24) -> Path:
    """2-second FFmpeg audio remix from paired *_dry.mp4 stem with phase-trimmed & loudness-matched BGM."""
    from core.beat_sync import compute_beat_grid

    bgm_rel = resolve_bgm_file(bgm_name)
    bg_meta = compute_beat_grid(bgm_rel, total_frames=1800, fps=30)
    src_video = video_path
    if video_path.stem.endswith("_final"):
        dry = video_path.with_name(f"{video_path.stem[:-6]}_dry.mp4")
        if dry.exists():
            src_video = dry
            print(f"  🎙️ 检测到干声母版 {dry.name}，将执行无损 BGM 替换")
        else:
            print(f"  ⚠️ 未找到干声母版 {dry.name}，直接向 {video_path.name} 混入新 BGM")
    tmp_out = video_path.with_name(f"{video_path.stem}_bgm_tmp.mp4")
    mix_bgm_and_master(
        src_video,
        PUBLIC_DIR / bgm_rel,
        tmp_out,
        bgm_vol=bgm_vol,
        bgm_start_sec=float(bg_meta.get("bgmStartSec") or 0.0),
        bgm_rms_db=bg_meta.get("rmsDb"),
    )
    tmp_out.replace(video_path)
    print(f"🎉 已为 {video_path.name} 极速替换/混入背景音乐 [{bgm_rel}]！")
    return video_path


def _find_archived_dir(slug: str) -> Path | None:
    if (OUT_DIR / f"{slug}-已发布").is_dir():
        return OUT_DIR / f"{slug}-已发布"
    pat = re.compile(rf"^{re.escape(slug)}(?:-(?:已发布|归档|撞题归档.*))?$")
    for bucket in (OUT_DIR / "已发布", OUT_DIR / "归档"):
        if bucket.is_dir():
            hit = next((c for c in bucket.iterdir() if c.is_dir() and pat.match(c.name)), None)
            if hit is not None:
                return hit
    return None


def batch_render_episodes(
    script_paths: list[Path],
    force: bool = False,
    force_tts: bool = False,
    bgm_override: str | None = None,
    theme_override: str | None = None,
    voice_override: str | None = None,
    keep_dry: bool = False,
    skip_qc: bool = False,
) -> None:
    """批量增量渲染多期剧集：Step 0 自动补图 + 单进程常驻 Chrome 批量渲染 + 混音母带。"""
    rendered = skipped = failed = 0
    prepared: list[dict] = []
    for sp in script_paths:
        rel = sp.relative_to(ROOT_DIR) if sp.is_relative_to(ROOT_DIR) else sp
        try:
            slug = json.loads(sp.read_text(encoding="utf-8")).get("slug") or sp.parent.name
        except Exception as exc:
            print(f"❌ [{rel}] 读取失败，跳过: {exc}")
            failed += 1
            continue
        ep_out = OUT_DIR / slug
        mp4, cov = ep_out / f"{slug}_final.mp4", ep_out / f"{slug}_cover.jpeg"
        if not force and not force_tts and bgm_override is None and theme_override is None and voice_override is None:
            if (arch := _find_archived_dir(slug)) is not None:
                print(f"⚡ 跳过已发布/归档剧集: {rel} -> {arch.name}")
                skipped += 1
                continue
            mtime = sp.stat().st_mtime
            if mp4.exists() and mp4.stat().st_size > 0 and cov.exists() and cov.stat().st_size > 0 and mp4.stat().st_mtime >= mtime and cov.stat().st_mtime >= mtime:
                print(f"⚡ 跳过已最新剧集: {rel} -> {mp4.name}")
                skipped += 1
                continue
        try:
            ensure_episode_assets(sp)
        except Exception as exc:
            print(f"  ⚠️ [{slug}] Step 0 自动拉图异常（继续校验）: {exc}")
        errs, warns = validate_script(sp)
        for w in warns:
            print(f"  ⚠️ [{slug}] {w}")
        if errs:
            for e in errs:
                print(f"  ❌ [{slug}] {e}")
            failed += 1
            continue
        try:
            ep, _ = synthesize_episode_assets(sp, force_tts=force_tts, bgm_override=bgm_override, theme_override=theme_override, voice_override=voice_override)
            ep_out.mkdir(parents=True, exist_ok=True)
            props_file = ep_out / "input_props.json"
            props_file.write_text(json.dumps({"episode": {**ep, "bgmFile": None}}, ensure_ascii=False, indent=2), encoding="utf-8")
            prepared.append({
                "slug": slug,
                "episode": ep,
                "ep_out": ep_out,
                "props": str(props_file),
                "coverComp": "KepuCover",
                "videoComp": "KepuVideo",
                "coverOut": str(cov),
                "videoOut": str(ep_out / f"{slug}_dry.mp4"),
                "finalOut": mp4,
            })
        except Exception as exc:
            print(f"❌ [{slug}] 配音合成失败: {exc}")
            failed += 1

    fast_script = ROOT_DIR / "scripts" / "render_fast.mjs"
    qc_script = ROOT_DIR / "scripts" / "visual_qc.py"
    if prepared and fast_script.exists():
        cache_dir = ROOT_DIR / ".cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = cache_dir / "render_batch_manifest.json"
        manifest_jobs = [
            {k: item[k] for k in ("slug", "props", "coverComp", "videoComp", "coverOut", "videoOut")}
            for item in prepared
        ]
        manifest_path.write_text(json.dumps(manifest_jobs, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n🚀 [Batch Render] 单进程常驻 Chrome 批量渲染 {len(manifest_jobs)} 期剧集...")
        try:
            run_cmd(["node", str(fast_script), "--batch", str(manifest_path)])
        except Exception as exc:
            print(f"❌ 批量 Remotion 渲染中断: {exc}")
            failed += len(prepared)
            prepared = []
        for item in prepared:
            slug, ep, ep_out = item["slug"], item["episode"], item["ep_out"]
            dry_path, final_path, cover_path = Path(item["videoOut"]), item["finalOut"], Path(item["coverOut"])
            try:
                bgm_rel = ep.get("bgmFile")
                bgm_abs = (PUBLIC_DIR / bgm_rel) if bgm_rel else None
                bg_meta = ep.get("beatGrid") or {}
                mix_bgm_and_master(
                    dry_path,
                    bgm_abs,
                    final_path,
                    bgm_vol=float(ep.get("bgmVolume", 0.26)),
                    bgm_start_sec=float(bg_meta.get("bgmStartSec") or 0.0),
                    bgm_rms_db=bg_meta.get("rmsDb"),
                )
                if not keep_dry and final_path.exists() and final_path.stat().st_size > 100 * 1024:
                    dry_path.unlink(missing_ok=True)
                if not skip_qc and qc_script.exists():
                    run_cmd([sys.executable, str(qc_script), str(final_path), "--cover", str(cover_path)])
                write_douyin_publish_info(ep, ep_out)
                rendered += 1
            except Exception as exc:
                print(f"❌ [{slug}] 混音/收尾失败: {exc}")
                failed += 1
    else:
        for item in prepared:
            try:
                render_video_and_cover(item["episode"], keep_dry=keep_dry, skip_qc=skip_qc)
                rendered += 1
            except Exception as exc:
                print(f"❌ [{item['slug']}] 渲染失败: {exc}")
                failed += 1
    print(f"\n📦 批量出片汇总：成功渲染 {rendered} 期 | 增量跳过 {skipped} 期 | 失败 {failed} 期")
    if failed > 0:
        sys.exit(1)


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="AI 科技科普短视频自动化流水线 v3")
    sub = p.add_subparsers(dest="command", required=True)
    for name, h in (("render", "合成配音并渲染视频"), ("batch-render", "批量增量渲染多期剧集")):
        sp = sub.add_parser(name, help=h)
        sp.add_argument("script" if name == "render" else "scripts", **({} if name == "render" else {"nargs": "*"}))
        if name == "render":
            sp.add_argument("--aspect", default="vertical", choices=["vertical", "landscape", "both"])
            sp.add_argument("--commercial", action="store_true", help="启用商业级动态B-roll渲染器（实拍视频4.2s切镜+卡拉OK高亮字幕+SFX震动）")
        else:
            sp.add_argument("--force", action="store_true")
        sp.add_argument("--force-tts", action="store_true")
        sp.add_argument("--bgm", default=None)
        sp.add_argument("--theme", default=None, choices=["auto", *VALID_THEMES])
        sp.add_argument("--voice", default=None, help="覆盖音色，如 voicestudio:default 或 voicestudio:<音色ID>")
        sp.add_argument("--keep-dry", action="store_true", help="保留 *_dry.mp4 干声母版")
        sp.add_argument("--no-qc", action="store_true", help="跳过视觉质检接触表生成")
    br = sub.add_parser("broll", help="为指定剧集拉取并转码 1080x1920 30fps 免版权实拍 B-roll 视频")
    br.add_argument("target", type=str, help="剧集 slug 或 episodes/<slug>/script.json 路径")
    br.add_argument("--queries", default=None, help="逗号分隔的1-2词英文检索词，如 'heart,cardiac,ECG,hospital'")
    br.add_argument("--count", type=int, default=4, help="拉取片段数量（默认 4 段）")
    tp = sub.add_parser("topic", help="（已迁移至对话内 0 成本生成 script.json）")
    tp.add_argument("topic", type=str)
    tp.add_argument("--slug", default=None)
    tp.add_argument("--bgm", default=None)
    tp.add_argument("--theme", default=None, choices=["auto", *VALID_THEMES])
    sw = sub.add_parser("swap-bgm", help="2秒极速替换背景音乐")
    sw.add_argument("video", type=str)
    sw.add_argument("bgm", nargs="?", default="random")
    sw.add_argument("--volume", type=float, default=0.24)
    va = sub.add_parser("validate", help="静态预检分镜 script.json")
    va.add_argument("scripts", nargs="*")
    va.add_argument("--strict", action="store_true")
    au = sub.add_parser("audit", help="6维爆款张力/吸引力/共鸣力/代入感/卡点/数据核验诊断")
    au.add_argument("script", type=str, help="script.json 路径或剧集 slug")
    au.add_argument("--optimize", action="store_true", help="一键自动优化机械项（张力层级/音效卡点/beatSync/短标题）并写回")
    au.add_argument("--json", action="store_true")
    sub.add_parser("publish-info", help="0.1秒重建双平台发布文案").add_argument("script", type=str)
    cv = sub.add_parser("cover", help="极速单独重渲染 9:16 封面图")
    cv.add_argument("scripts", nargs="+")
    cv.add_argument("--out", default=None)
    sc = sub.add_parser("scout", help="热点雷达选题抓取")
    sc.add_argument("--tier", choices=["all", "realtime", "platform"], default="all")
    sc.add_argument("--track", choices=["all", "tools", "github", "ai", "science", "history", "ai_tools", "ai_frontier", "extreme_science", "history_deep"], default="all")
    sc.add_argument("--region", choices=["all", "cn", "global"], default="all")
    sc.add_argument("--limit", type=int, default=20)
    sc.add_argument("--no-cache", action="store_true")
    sc.add_argument("--json", action="store_true")
    for name, h, dflt in (("douyin-analyze", "抖音作品互动体检", 30), ("douyin-favorites", "抖音收藏夹爆款拆解", 10)):
        dp = sub.add_parser(name, help=h)
        dp.add_argument("--count", type=int, default=dflt)
        if name == "douyin-analyze":
            dp.add_argument("--limit", type=int, default=15)
        dp.add_argument("--json", action="store_true")
        dp.add_argument("--no-save", action="store_true")
    return p


def main() -> None:
    args = _build_parser().parse_args()
    if args.command == "validate":
        targets = [Path(p).resolve() for p in args.scripts] if args.scripts else sorted((ROOT_DIR / "episodes").glob("*/script.json"))
        if not targets:
            sys.exit("⚠️ 未找到任何 script.json")
        total_err = total_warn = 0
        for sp in targets:
            errs, warns = validate_script(sp)
            total_err += len(errs)
            total_warn += len(warns)
            rel = sp.relative_to(ROOT_DIR) if sp.is_relative_to(ROOT_DIR) else sp
            print(f"{'❌' if errs else ('⚠️' if warns else '✅')} {rel} (errors={len(errs)}, warnings={len(warns)})")
            for msg in [*(f"    ❌ {e}" for e in errs), *(f"    ⚠️ {w}" for w in warns)]:
                print(msg)
        if total_err > 0 or (args.strict and total_warn > 0):
            sys.exit(1)
    elif args.command == "audit":
        raw = Path(args.script)
        sp = raw.resolve() if raw.is_file() else (ROOT_DIR / "episodes" / args.script / "script.json")
        if not sp.is_file():
            sys.exit(f"❌ 找不到脚本: {sp}")
        ep_data = json.loads(sp.read_text(encoding="utf-8"))
        changes: list[str] = []
        if args.optimize:
            ep_data, changes = auto_optimize_script(ep_data)
            sp.write_text(json.dumps(ep_data, ensure_ascii=False, indent=2), encoding="utf-8")
        report = score_episode_script(ep_data)
        if args.json:
            print(json.dumps({"report": report, "changes": changes}, ensure_ascii=False, indent=2))
        else:
            if changes:
                print("✨ 已自动应用优化:")
                for c in changes:
                    print(f"  • {c}")
            print(f"\n🎯 6维爆款诊断总分: {report['overall']}/100 (等级 {report['grade']})")
            for dim in report["dimensions"].values():
                bar = "█" * (dim["score"] // 10) + "░" * (10 - dim["score"] // 10)
                print(f"  {dim['label']:<6} [{bar}] {dim['score']:>3}/100")
                for iss in dim["issues"][:2]:
                    print(f"      ⚠️ {iss}")
            fa = report["factAudit"]
            print(f"\n🔍 数据核验: 抽取陈述 {len(fa['claims'])} 条 | 音画冲突 {len(fa['mismatches'])} 处 | 已登记信源 {fa['sourcesCount']} 条")
            if report["suggestions"]:
                print("\n💡 优先优化建议:")
                for s in report["suggestions"][:5]:
                    print(f"  [{s['priority'].upper()}] {s['text']}")
    elif args.command == "broll":
        from core.broll_fetcher import fetch_episode_broll, infer_queries_from_script
        p = Path(args.target)
        explicit_queries = [q.strip() for q in args.queries.split(",") if q.strip()] if args.queries else []
        if p.is_file() and p.suffix == ".json":
            slug, inferred = infer_queries_from_script(p, allow_generic_fallback=bool(explicit_queries))
        else:
            slug = args.target
            sp = ROOT_DIR / "episodes" / slug / "script.json"
            _, inferred = (
                infer_queries_from_script(sp, allow_generic_fallback=bool(explicit_queries))
                if sp.is_file()
                else (slug, ["technology", "science", "city", "laboratory"])
            )
        queries = explicit_queries or inferred
        fetch_episode_broll(slug, queries, target_count=args.count)
    elif args.command == "render":
        sp = Path(args.script).resolve()
        ensure_episode_assets(sp)
        ep, _ = synthesize_episode_assets(sp, force_tts=args.force_tts, bgm_override=args.bgm, theme_override=args.theme, voice_override=args.voice)
        if getattr(args, "commercial", False):
            from core.broll_fetcher import fetch_episode_broll, infer_queries_from_script
            from core.commercial_renderer import render_commercial_episode
            slug = ep["slug"]
            vid_dir = PUBLIC_DIR / "episodes" / slug / "videos"
            if not (vid_dir.is_dir() and list(vid_dir.glob("broll-*.mp4"))):
                _, queries = infer_queries_from_script(sp)
                fetch_episode_broll(slug, queries, target_count=4)
            render_commercial_episode(slug)
        else:
            render_video_and_cover(ep, aspect=args.aspect, keep_dry=args.keep_dry, skip_qc=args.no_qc)
    elif args.command == "topic":
        sys.exit("💡 topic 命令已升级为对话内 AI 0 成本生成 episodes/<slug>/script.json，再用 `pipeline.py render` 出片。")
    elif args.command == "swap-bgm":
        swap_bgm_fast(Path(args.video).resolve(), args.bgm, bgm_vol=args.volume)
    elif args.command == "publish-info":
        ep_data, slug = merge_timeline_for_publish_info(Path(args.script).resolve())
        ep_out = OUT_DIR / slug
        ep_out.mkdir(parents=True, exist_ok=True)
        print(f"📝 已重新生成双平台发布文案: {write_douyin_publish_info(ep_data, ep_out)}")
    elif args.command == "cover":
        fast_script, browser_args = ROOT_DIR / "scripts" / "render_fast.mjs", _browser_args()
        for raw_sp in args.scripts:
            sp = Path(raw_sp).resolve()
            ep_data = json.loads(sp.read_text(encoding="utf-8"))
            slug = ep_data.get("slug") or sp.parent.name
            ep_data["slug"] = slug
            ep_out = Path(args.out).resolve() if args.out else (OUT_DIR / f"{slug}-已发布" if not (OUT_DIR / slug).exists() and (OUT_DIR / f"{slug}-已发布").exists() else OUT_DIR / slug)
            ep_out.mkdir(parents=True, exist_ok=True)
            props = ep_out / "input_props.json"
            props.write_text(json.dumps({"episode": ep_data}, ensure_ascii=False, indent=2), encoding="utf-8")
            cov = ep_out / f"{slug}_cover.jpeg"
            print(f"🖼️ 正在极速渲染封面: {slug} -> {cov}")
            cmd = ["node", str(fast_script), "--props", str(props), "--cover-comp", "KepuCover", "--cover-out", str(cov), "--cover-only"] if fast_script.exists() else ["npx", "remotion", "still", "src/index.ts", "KepuCover", str(cov), f"--props={props}", "--image-format=jpeg", "--jpeg-quality=95", *browser_args]
            run_cmd(cmd)
    elif args.command == "batch-render":
        targets = [Path(p).resolve() for p in args.scripts] if args.scripts else sorted((ROOT_DIR / "episodes").glob("*/script.json"))
        if not targets:
            sys.exit("⚠️ 未找到任何 script.json")
        batch_render_episodes(targets, force=args.force, force_tts=args.force_tts, bgm_override=args.bgm, theme_override=args.theme, voice_override=args.voice, keep_dry=args.keep_dry, skip_qc=args.no_qc)
    elif args.command == "scout":
        import trend_scout
        res = trend_scout.scout_trends(tier_filter=args.tier, track_filter=args.track, region_filter=args.region, use_cache=not args.no_cache)
        print(json.dumps(res, ensure_ascii=False, indent=2)) if args.json else trend_scout.print_pretty_report(res, limit=args.limit)
    elif args.command in ("douyin-analyze", "douyin-favorites"):
        import douyin_analytics
        rep = douyin_analytics.analyze_own_videos(count=args.count, limit=args.limit, save=not args.no_save) if args.command == "douyin-analyze" else douyin_analytics.breakdown_favorites(count=args.count, save=not args.no_save)
        if args.json:
            print(json.dumps(rep, ensure_ascii=False, indent=2))
        elif args.command == "douyin-analyze":
            douyin_analytics._print_analyze_console(rep)
        else:
            douyin_analytics._print_favorites_console(rep)


if __name__ == "__main__":
    main()
