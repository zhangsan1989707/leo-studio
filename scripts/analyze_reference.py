#!/usr/bin/env python3
"""抖音 / 微信视频号参考视频下载与 ffmpeg/ffprobe 自动切镜、逐帧抽帧工具。

由工作台后台任务（workbench/services/tasks.py）调用，也可命令行独立执行：
  python3 scripts/analyze_reference.py download --input "<抖音或微信视频号分享链接/文案>"
  python3 scripts/analyze_reference.py analyze --ref-id <ref_id> --scene-threshold 0.3 --sample-fps 1.0
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
WORKBENCH_DIR = ROOT_DIR / "workbench"
for p in (str(WORKBENCH_DIR), str(ROOT_DIR / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from services.douyin_parser import (  # noqa: E402
    CookieExpiredError,
    DouyinParserError,
    VerifyCheckError,
    download_binary,
    fetch_aweme_detail,
    resolve_aweme_id,
)
from services.references import (  # noqa: E402
    REFERENCES_DIR,
    get_ref_dir,
    is_wechat_channels_url,
    load_cookie_config,
    resolve_wx_downloader,
)

MAX_KEYFRAMES = 120
MAX_CUTS = 80


def _resolve_bin(name: str) -> str:
    for cand in (f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}", shutil.which(name)):
        if cand and Path(cand).exists():
            return str(cand)
    raise RuntimeError(f"未找到系统命令 {name}，请先安装（brew install ffmpeg）")


def _parse_fps(raw: str) -> float:
    if not raw or raw in ("0/0", "0"):
        return 30.0
    if "/" in raw:
        a, b = raw.split("/", 1)
        try:
            den = float(b)
            return round(float(a) / den, 4) if den else 30.0
        except ValueError:
            return 30.0
    try:
        return round(float(raw), 4)
    except ValueError:
        return 30.0


def probe_video(video_path: Path) -> dict[str, Any]:
    ffprobe = _resolve_bin("ffprobe")
    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    info = json.loads(proc.stdout or "{}")
    streams = info.get("streams") or []
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})
    fmt = info.get("format") or {}

    fps = _parse_fps(v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate") or "30/1")
    if fps <= 0 or fps > 240:
        fps = 30.0
    duration_sec = float(fmt.get("duration") or v_stream.get("duration") or 0.0)
    nb_frames_raw = v_stream.get("nb_frames")
    if nb_frames_raw and str(nb_frames_raw).isdigit():
        frame_count = int(nb_frames_raw)
    else:
        frame_count = max(1, int(round(duration_sec * fps)))

    return {
        "durationSec": round(duration_sec, 3),
        "fps": fps,
        "width": int(v_stream.get("width") or 0),
        "height": int(v_stream.get("height") or 0),
        "frameCount": frame_count,
        "videoCodec": str(v_stream.get("codec_name") or ""),
        "audioCodec": str(a_stream.get("codec_name") or ""),
        "bitRate": int(fmt.get("bit_rate") or 0),
    }


def _clean_dir(d: Path) -> None:
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True, exist_ok=True)


def build_propagation_mechanism_template(
    probe: dict[str, Any],
    cuts: list[dict[str, Any]],
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """构建 11 维传播机制拆解模板（Phase 3：客观切镜节奏自动填充，叙事/心理字段留 null 待人工或 LLM 复盘）。"""
    duration = float((probe or {}).get("durationSec") or 0.0)
    cut_count = len(cuts or [])
    avg_shot_sec = round(duration / cut_count, 2) if (duration > 0 and cut_count > 0) else None
    first_cut_sec = (
        round(float(cuts[1]["timeSec"]), 2)
        if len(cuts or []) >= 2 and cuts[1].get("timeSec") is not None
        else None
    )
    meta_obj = meta or {}
    return {
        "schemaVersion": 1,
        "observedMechanics": {
            "durationSec": round(duration, 2) if duration > 0 else None,
            "cutCount": cut_count,
            "avgShotSec": avg_shot_sec,
            "firstCutSec": first_cut_sec,
            "sourcePlatform": meta_obj.get("source") or None,
        },
        "dimensions": {
            "1_targetAudience": None,
            "2_stopScrollHook0to3s": None,
            "3_coreCuriosityGap": None,
            "4_emotionalArc": None,
            "5_cognitiveReversal": None,
            "6_proofAndCredibility": None,
            "7_pacingAndRetentionBeats": None,
            "8_visualMetaphorOrSpectacle": None,
            "9_socialCurrencyAndShareTrigger": None,
            "10_commentOrFollowLoop": None,
            "11_transferableFormulaForLeohang": None,
        },
    }


def run_analyze(ref_id: str, scene_threshold: float = 0.3, sample_fps: float = 1.0) -> None:
    ref_dir = get_ref_dir(ref_id)
    video_path = ref_dir / "video.mp4"
    if not video_path.is_file():
        raise FileNotFoundError(f"找不到视频文件：{video_path}")

    ffmpeg = _resolve_bin("ffmpeg")
    print(f"🔎 [1/4] 读取视频元数据（ffprobe）: {ref_id}", flush=True)
    probe = probe_video(video_path)
    fps = probe["fps"]
    duration = probe["durationSec"]
    print(
        f"   分辨率 {probe['width']}x{probe['height']} · {fps:.2f} fps · 时长 {duration:.2f}s · 总计约 {probe['frameCount']} 帧",
        flush=True,
    )

    # 若尚无封面图，自动截取第 0.2s 作为封面
    cover_path = ref_dir / "cover.jpg"
    if not cover_path.is_file():
        print("🖼️  [2/4] 自动截取首帧封面...", flush=True)
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-ss",
                str(min(0.2, max(0.0, duration * 0.05))),
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-q:v",
                "3",
                str(cover_path),
            ],
            capture_output=True,
            check=False,
        )
    else:
        print("🖼️  [2/4] 已有封面图，跳过首帧截取", flush=True)

    # 场景切点检测
    threshold = max(0.08, min(0.85, float(scene_threshold)))
    cuts_dir = ref_dir / "cuts"
    _clean_dir(cuts_dir)
    print(f"✂️  [3/4] 场景切点检测（scene>{threshold:.2f}）...", flush=True)

    # 始终保留 0.0s 开场帧 + 所有 gt(scene, threshold) 切点帧
    vf_cuts = f"select='eq(n,0)+gt(scene,{threshold:.3f})',scale=360:-2,showinfo"
    proc_cuts = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-i",
            str(video_path),
            "-vf",
            vf_cuts,
            "-vsync",
            "vfr",
            "-frames:v",
            str(MAX_CUTS),
            "-q:v",
            "4",
            str(cuts_dir / "cut_%04d.jpg"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    pts_times = [
        float(m.group(1))
        for m in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", proc_cuts.stderr or "")
    ]
    cut_files = sorted(cuts_dir.glob("cut_*.jpg"))
    cuts: list[dict[str, Any]] = []
    for idx, fpath in enumerate(cut_files):
        t_sec = round(pts_times[idx], 3) if idx < len(pts_times) else 0.0
        cuts.append({
            "index": idx + 1,
            "timeSec": t_sec,
            "frame": int(round(t_sec * fps)),
            "file": f"cuts/{fpath.name}",
        })
    print(f"   识别到 {len(cuts)} 个镜头切点（含开场第 1 帧）", flush=True)

    # 定频关键帧抽帧（按视频时长自动限制总帧数 <= MAX_KEYFRAMES）
    effective_fps = max(0.2, min(4.0, float(sample_fps)))
    if duration > 0 and duration * effective_fps > MAX_KEYFRAMES:
        effective_fps = round(MAX_KEYFRAMES / duration, 3)
    frames_dir = ref_dir / "frames"
    _clean_dir(frames_dir)
    print(f"🎞️  [4/4] 定频抽帧（{effective_fps:.2f} fps，上限 {MAX_KEYFRAMES} 帧）...", flush=True)
    proc_frames = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-i",
            str(video_path),
            "-vf",
            f"fps={effective_fps},scale=320:-2,showinfo",
            "-frames:v",
            str(MAX_KEYFRAMES),
            "-q:v",
            "5",
            str(frames_dir / "frame_%04d.jpg"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    frame_pts = [
        float(m.group(1))
        for m in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", proc_frames.stderr or "")
    ]
    frame_files = sorted(frames_dir.glob("frame_*.jpg"))
    frames: list[dict[str, Any]] = []
    for idx, fpath in enumerate(frame_files):
        t_sec = round(frame_pts[idx], 3) if idx < len(frame_pts) else round(idx / effective_fps, 3)
        frames.append({
            "index": idx + 1,
            "timeSec": t_sec,
            "frame": int(round(t_sec * fps)),
            "file": f"frames/{fpath.name}",
        })
    print(f"   生成 {len(frames)} 张时间轴关键帧缩略图", flush=True)

    meta_path = ref_dir / "meta.json"
    meta_existing = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {"id": ref_id}

    analysis_payload = {
        "refId": ref_id,
        "probe": probe,
        "sceneThreshold": threshold,
        "sampleFps": effective_fps,
        "cuts": cuts,
        "frames": frames,
        "propagationMechanism": build_propagation_mechanism_template(probe, cuts, meta_existing),
        "analyzedAt": int(time.time() * 1000),
    }
    (ref_dir / "analysis.json").write_text(
        json.dumps(analysis_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # 回写 meta.json 关键指标
    meta = dict(meta_existing)
    meta.update({
        "durationSec": probe["durationSec"],
        "fps": probe["fps"],
        "width": probe["width"],
        "height": probe["height"],
        "frameCount": probe["frameCount"],
        "sceneThreshold": threshold,
        "sampleFps": effective_fps,
    })
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ 逐帧拆解准备完成：{ref_id}", flush=True)


WECHAT_DOWNLOAD_DIR = ROOT_DIR / "public" / "复刻视频下载"
_WX_SPH_URL_RE = re.compile(r"https?://weixin\.qq\.com/sph/([A-Za-z0-9_-]+)", re.I)
_WX_PREVIEW_URL_RE = re.compile(r"/sph\?[^\s\"'<>]*\bid=([A-Za-z0-9_-]+)", re.I)


def is_wechat_channels_input(raw_input: str) -> bool:
    return is_wechat_channels_url(raw_input)


def run_download_wechat_channels(raw_input: str, scene_threshold: float = 0.3, sample_fps: float = 1.0) -> None:
    text = raw_input or ""
    m = _WX_SPH_URL_RE.search(text) or _WX_PREVIEW_URL_RE.search(text)
    if not m:
        raise RuntimeError("未识别到微信视频号链接（支持 https://weixin.qq.com/sph/xxxxx 或预览页链接）")
    short_id = m.group(1)
    share_url = f"https://weixin.qq.com/sph/{short_id}"
    wx_bin = resolve_wx_downloader()
    if not wx_bin:
        raise RuntimeError(
            "未找到本机 wx-downloader 命令。请先在终端执行 `uv tool install wx-downloader && wx-downloader login`。"
        )

    WECHAT_DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    before_files = {p.resolve(): p.stat().st_mtime for p in WECHAT_DOWNLOAD_DIR.glob("*.mp4")}

    print(f"🔗 [1/3] 识别微信视频号短链：{share_url}", flush=True)
    print("⬇️  [2/3] 调用本机 wx-downloader 下载到 public/复刻视频下载/ ...", flush=True)
    env = os.environ.copy()
    extra_path = f"{Path.home() / '.local' / 'bin'}:/opt/homebrew/bin:/usr/local/bin"
    env["PATH"] = f"{extra_path}:{env.get('PATH', '')}"
    cmd = [
        wx_bin,
        "download",
        share_url,
        "--output",
        str(WECHAT_DOWNLOAD_DIR),
        "--quality",
        "h264",
        "--no-login",
    ]
    proc = subprocess.Popen(
        cmd,
        cwd=str(WECHAT_DOWNLOAD_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env=env,
    )
    saved_path: Path | None = None
    assert proc.stdout is not None
    for line in proc.stdout:
        cleaned = line.rstrip("\n")
        if cleaned:
            print(f"   {cleaned}", flush=True)
        sm = re.search(r"(?:已保存|已存在|已跳过)[^/]*?(/.+?\.mp4)\s*$", cleaned)
        if sm:
            cand = Path(sm.group(1).strip())
            if cand.is_file():
                saved_path = cand
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(
            f"wx-downloader 执行失败（exit={rc}）。如提示登录失效，请点击右上角「📱 视频号扫码登录」。"
        )

    if saved_path is None or not saved_path.is_file():
        after_mp4s = sorted(WECHAT_DOWNLOAD_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        changed = [p for p in after_mp4s if before_files.get(p.resolve(), 0) < p.stat().st_mtime]
        if changed:
            saved_path = changed[0]
    if saved_path is None or not saved_path.is_file():
        raise RuntimeError(
            "wx-downloader 未产出新文件（可能该视频已存在于 public/复刻视频下载/ 且被跳过），请直接拖入已有 MP4 或删除旧文件后重试。"
        )

    ref_id = f"wx_{short_id}"
    ref_dir = REFERENCES_DIR / ref_id
    ref_dir.mkdir(parents=True, exist_ok=True)
    target_video = ref_dir / "video.mp4"
    shutil.copy2(saved_path, target_video)
    size_mb = target_video.stat().st_size / (1024 * 1024)
    print(f"📦 [3/3] 已归档原片 ({size_mb:.2f} MB) -> {saved_path.name}", flush=True)

    title = saved_path.stem
    title = re.sub(r"-[0-9a-f]{8,}$", "", title).replace("_", " ").strip()[:80] or f"视频号_{short_id}"
    meta_payload = {
        "id": ref_id,
        "awemeId": short_id,
        "title": title,
        "desc": "",
        "source": "wechat_channels",
        "sourceUrl": share_url,
        "savedPath": str(saved_path),
        "authorNickname": "",
        "musicTitle": "",
        "hashtags": [],
        "stats": {},
        "createdAt": int(time.time() * 1000),
    }
    (ref_dir / "meta.json").write_text(json.dumps(meta_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    run_analyze(ref_id, scene_threshold=scene_threshold, sample_fps=sample_fps)


def run_download(raw_input: str, scene_threshold: float = 0.3, sample_fps: float = 1.0) -> None:
    if is_wechat_channels_input(raw_input):
        run_download_wechat_channels(raw_input, scene_threshold=scene_threshold, sample_fps=sample_fps)
        return

    cfg = load_cookie_config()
    cookie = cfg.get("cookie") or ""
    ua = cfg.get("userAgent") or ""
    if not cookie:
        print("⚠️  尚未配置抖音 Cookie，尝试匿名请求（若失败请在右上角「Cookie 设置」中导入或粘贴）", flush=True)

    print("🔗 [1/3] 解析抖音分享链接...", flush=True)
    aweme_id, resolved_url = resolve_aweme_id(raw_input)
    print(f"   识别作品 ID：{aweme_id} ({resolved_url})", flush=True)

    print("📡 [2/3] 生成 a_bogus 签名并获取无水印直链...", flush=True)
    detail = fetch_aweme_detail(aweme_id, cookie=cookie, user_agent=ua)
    print(
        f"   标题：{detail['title']} · 作者：{detail['authorNickname'] or '未知'} · 时长：{detail['durationSec']:.1f}s",
        flush=True,
    )

    ref_id = f"dy_{aweme_id}"
    ref_dir = REFERENCES_DIR / ref_id
    ref_dir.mkdir(parents=True, exist_ok=True)

    print("⬇️  [3/3] 下载无水印视频与封面...", flush=True)
    last_pct = -1

    def _progress(written: int, total: int) -> None:
        nonlocal last_pct
        if total > 0:
            pct = int(written * 100 / total)
            if pct >= last_pct + 20 or pct == 100:
                last_pct = pct
                print(f"   下载进度：{pct}% ({written / (1024 * 1024):.1f} / {total / (1024 * 1024):.1f} MB)", flush=True)

    size_bytes = download_binary(detail["downloadUrls"], ref_dir / "video.mp4", user_agent=ua, on_progress=_progress)
    print(f"   视频下载完成：{size_bytes / (1024 * 1024):.2f} MB -> out/_references/{ref_id}/video.mp4", flush=True)

    if detail.get("coverUrl"):
        try:
            download_binary(detail["coverUrl"], ref_dir / "cover.jpg", user_agent=ua, timeout=20)
            print("   封面下载完成 -> cover.jpg", flush=True)
        except Exception as exc:
            print(f"   封面下载跳过（将由首帧自动截取）: {exc}", flush=True)

    meta_payload = {
        "id": ref_id,
        "awemeId": aweme_id,
        "title": detail["title"],
        "desc": detail["desc"],
        "source": "douyin",
        "sourceUrl": resolved_url,
        "authorNickname": detail["authorNickname"],
        "authorUid": detail["authorUid"],
        "authorUniqueId": detail["authorUniqueId"],
        "musicTitle": detail["musicTitle"],
        "musicUrl": detail["musicUrl"],
        "hashtags": detail["hashtags"],
        "stats": detail["stats"],
        "durationSec": detail["durationSec"],
        "createdAt": int(time.time() * 1000),
    }
    (ref_dir / "meta.json").write_text(json.dumps(meta_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    run_analyze(ref_id, scene_threshold=scene_threshold, sample_fps=sample_fps)


def main() -> int:
    parser = argparse.ArgumentParser(description="抖音参考视频下载与逐帧切镜分析")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_dl = sub.add_parser("download", help="下载抖音视频并自动切镜抽帧")
    p_dl.add_argument("--input", required=True, help="抖音分享文案、短链或作品 ID")
    p_dl.add_argument("--scene-threshold", type=float, default=0.3)
    p_dl.add_argument("--sample-fps", type=float, default=1.0)

    p_an = sub.add_parser("analyze", help="对已入库视频执行切镜与逐帧抽帧")
    p_an.add_argument("--ref-id", required=True)
    p_an.add_argument("--scene-threshold", type=float, default=0.3)
    p_an.add_argument("--sample-fps", type=float, default=1.0)

    args = parser.parse_args()
    try:
        if args.cmd == "download":
            run_download(args.input, scene_threshold=args.scene_threshold, sample_fps=args.sample_fps)
        elif args.cmd == "analyze":
            run_analyze(args.ref_id, scene_threshold=args.scene_threshold, sample_fps=args.sample_fps)
        return 0
    except (CookieExpiredError, VerifyCheckError, DouyinParserError) as exc:
        print(f"❌ {exc}", flush=True)
        return 2
    except Exception as exc:
        print(f"❌ 执行失败: {exc}", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
