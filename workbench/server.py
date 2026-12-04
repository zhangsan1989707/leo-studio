#!/usr/bin/env python3
"""
kepu-video 创作工作台本地后端服务
- 零第三方 Python 依赖（纯标准库 ThreadingHTTPServer + 直接复用 scripts/pipeline.py）
- 支持视频/音频 HTTP Range 分段流式播放（流畅拖拽进度条）
- 支持 script.json 原子写入与实时草稿预检
- 兼容识别现有 out/<slug>-已发布 目录，状态统一落盘 episodes/workspace_meta.json
- 支持后台渲染 / 2秒无损换BGM / 批量渲染 / Remotion Studio 任务管理与实时日志流
"""

from __future__ import annotations

import atexit
import json
import mimetypes
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

ROOT_DIR = Path(__file__).resolve().parent.parent
WORKBENCH_DIR = Path(__file__).resolve().parent
DIST_DIR = WORKBENCH_DIR / "dist"
EPISODES_DIR = ROOT_DIR / "episodes"
OUT_DIR = ROOT_DIR / "out"
PUBLIC_DIR = ROOT_DIR / "public"
BGM_DIR = PUBLIC_DIR / "bgm"
IDEAS_FILE = EPISODES_DIR / "IDEAS.md"
META_FILE = EPISODES_DIR / "workspace_meta.json"

# 让 workbench/services、scripts/pipeline.py 与 trend_scout.py 可直接导入复用
if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))
sys.path.insert(0, str(ROOT_DIR / "scripts"))
import pipeline as kp  # noqa: E402
import trend_scout  # noqa: E402
from services.storage import (  # noqa: E402
    ARCHIVED_ROOT,
    PUBLISHED_ROOT,
    _META_LOCK,
    atomic_write_json as _atomic_write_json,
    load_workspace_meta as _load_workspace_meta,
    organize_out_directories as _organize_out_directories,
    resolve_out_dir as _resolve_out_dir,
    save_workspace_meta as _save_workspace_meta,
    update_workspace_meta as _update_workspace_meta,
)
from services.tasks import (  # noqa: E402
    HEAVY_QUEUE,
    TASK_ORDER,
    TASKS,
    TaskRecord,
    _TASK_LOCK,
    cancel_task as _cancel_task,
    cleanup_running_tasks as _cleanup_running_tasks,
    start_task as _start_task,
)

# 让 scripts/y2d 合规质检模块可直接导入复用
Y2D_DIR = ROOT_DIR / "scripts" / "y2d"
if str(Y2D_DIR) not in sys.path:
    sys.path.insert(0, str(Y2D_DIR))
try:
    import douyin_compliance as y2d_compliance  # noqa: E402
except Exception:
    y2d_compliance = None

Y2D_PYTHON = "/opt/homebrew/bin/python3.13" if Path("/opt/homebrew/bin/python3.13").exists() else sys.executable


def _find_episode_script(slug: str) -> tuple[Path | None, str]:
    """定位剧集源脚本并识别产线类型：remotion (script.json) | y2d (dub_script.json)。"""
    sp = EPISODES_DIR / slug / "script.json"
    if sp.is_file():
        return sp, "remotion"
    dp = EPISODES_DIR / slug / "dub_script.json"
    if dp.is_file():
        return dp, "y2d"
    return None, ""

THEMES_INFO = [
    {"id": "dark_yellow", "name": "经典黑底黄字", "bg": "#0A0A0B", "accent": "#FFE600", "text": "#FFFFFF", "isLight": False},
    {"id": "apple", "name": "Apple 极简发布会风", "bg": "#F5F5F7", "accent": "#0071E3", "text": "#1D1D1F", "isLight": True},
    {"id": "claude", "name": "Claude 暖米人文风", "bg": "#F4EFE6", "accent": "#D97757", "text": "#191918", "isLight": True},
    {"id": "financial", "name": "华尔街财经黑金", "bg": "#0B0E14", "accent": "#E5B85B", "text": "#F5F1E8", "isLight": False},
    {"id": "terminal", "name": "极客终端绿", "bg": "#060D09", "accent": "#22FF88", "text": "#D9FFE8", "isLight": False},
]

VOICES_INFO = [
    {"id": "zh-CN-YunxiNeural", "name": "云希 (男声·热血科普默认)"},
    {"id": "zh-CN-YunjianNeural", "name": "云健 (男声·沉稳解说)"},
    {"id": "zh-CN-YunyangNeural", "name": "云扬 (男声·新闻播报)"},
    {"id": "zh-CN-XiaoxiaoNeural", "name": "晓晓 (女声·自然亲和)"},
    {"id": "zh-CN-XiaoyiNeural", "name": "晓伊 (女声·活泼明快)"},
]

SCENE_TYPES = [
    {"id": "video", "label": "动态视频 (video)", "desc": "全屏/画中画动态演示或电影运镜多图（高留存主力）"},
    {"id": "diagram", "label": "高级 MG 架构对比 (diagram)", "desc": "Motion Canvas 风格毛玻璃节点+SVG能量光流（科技/AI 优先）"},
    {"id": "collage", "label": "杂志拼贴 B-roll (collage)", "desc": "商业杂志风剪报拼贴+荧光笔划重点+红印章"},
    {"id": "stickman", "label": "火柴人小剧场 (stickman)", "desc": "声画同步动作+气泡+道具（生活科普备用）"},
    {"id": "hook", "label": "黄金3秒钩子 (hook)", "desc": "大字砸屏 + 数字冲击 + 贴纸"},
    {"id": "versus", "label": "双雄对比 (versus)", "desc": "新旧方案 / 左右 PK 对撞"},
    {"id": "flow", "label": "架构流程 (flow)", "desc": "原理节点依次点亮与连线生长"},
    {"id": "bignumber", "label": "巨型数字 (bignumber)", "desc": "环形仪表盘 + 数字滚动冲击"},
    {"id": "bars", "label": "柱状数据 (bars)", "desc": "硬核数据柱状对比"},
    {"id": "analogy", "label": "人话比喻 (analogy)", "desc": "A → B 抽象概念翻译"},
    {"id": "code", "label": "极客终端 (code)", "desc": "逐行打字机代码展示"},
    {"id": "timeline", "label": "技术时间轴 (timeline)", "desc": "年份与里程碑节点依次弹入"},
    {"id": "quote", "label": "大字金句 (quote)", "desc": "大佬原话 / 核心洞察卡片"},
    {"id": "media", "label": "图文展示 (media)", "desc": "截图 / AI 配图 + 动态推镜"},
    {"id": "riemann", "label": "数学可视化 (riemann)", "desc": "黎曼猜想专属数学动效"},
    {"id": "outro", "label": "极短收尾 (outro)", "desc": "≤35字收尾 + 强互动反问"},
]

ALLOWED_UPLOAD_EXTS = {".mp4", ".mov", ".webm", ".m4v", ".png", ".jpg", ".jpeg", ".webp", ".gif"}

# 元数据持久化、out/ 目录管理与后台任务队列已拆至 workbench/services/{storage,tasks}.py


def _infer_platform_routing(track: str) -> tuple[str, list[str]]:
    """
    按视频赛道自动分流目标发布平台：
    - ai_tools（开源项目）→ 抖音
    - extreme_science / history_deep（科普/历史）→ 微信视频号
    - ai_frontier（AI 前沿大事件）→ 抖音为主，双平台可选
    """
    t = (track or "").strip().lower()
    if t == "ai_tools":
        return "douyin", ["douyin"]
    if t in ("extreme_science", "history_deep"):
        return "wechat", ["wechat"]
    return "douyin", ["douyin", "wechat"]


def _default_episode_meta(legacy_published: bool = False, target_platforms: list[str] | None = None) -> dict[str, Any]:
    targets = target_platforms or ["douyin", "wechat"]
    return {
        "platforms": {
            "douyin": {"published": bool(legacy_published and "douyin" in targets), "publishedAt": "", "url": ""},
            "wechat": {"published": bool(legacy_published and "wechat" in targets), "publishedAt": "", "url": ""},
        },
        "checklist": {
            "titleChecked": False,
            "shortTitleChecked": False,
            "tagsClean": False,
            "aiDeclareChecked": False,
            "pinCommentReady": False,
        },
        "notes": "",
        "metrics": {
            "douyin": {
                "views": None,
                "completionRate": None,
                "fiveSecRate": None,
                "twoSecBounce": None,
                "likes": None,
                "shares": None,
                "comments": None,
            },
            "wechat": {
                "views": None,
                "completionRate": None,
                "fiveSecRate": None,
                "twoSecBounce": None,
                "likes": None,
                "shares": None,
                "comments": None,
            },
        },
        "legacyDetected": legacy_published,
    }


def _merge_episode_meta(
    stored: dict[str, Any] | None,
    legacy_published: bool,
    target_platforms: list[str] | None = None,
) -> dict[str, Any]:
    base = _default_episode_meta(legacy_published, target_platforms)
    if not isinstance(stored, dict):
        return base
    for plat in ("douyin", "wechat"):
        if isinstance(stored.get("platforms", {}).get(plat), dict):
            base["platforms"][plat].update(stored["platforms"][plat])
        if isinstance(stored.get("metrics", {}).get(plat), dict):
            base["metrics"][plat].update(stored["metrics"][plat])
    if isinstance(stored.get("checklist"), dict):
        base["checklist"].update(stored["checklist"])
    if isinstance(stored.get("notes"), str):
        base["notes"] = stored["notes"]
    base["legacyDetected"] = legacy_published
    return base


# _resolve_out_dir 由 services.storage 导入


def _build_structured_publish_copy(ep: dict[str, Any], pipeline: str = "remotion") -> dict[str, Any]:
    """构造前端一键复制所需的单平台结构化标题、正文、标签与置顶首评（严格无方案 B）。"""
    if pipeline == "y2d":
        pkg = ep.get("package") or {}
        title = str(ep.get("title") or "").strip()
        short_title = kp._truncate_text(str(pkg.get("short_title") or pkg.get("wechat_short_title") or title).strip(), 16)
        douyin_title = kp._truncate_text(str(pkg.get("douyin_title") or title).strip(), 30)
        raw_tags = pkg.get("tags") or ["硬核科普", "冷知识", "海外科普"]
        tags = [str(t).lstrip("#").strip() for t in raw_tags if str(t).strip()][:5]
        tags_line = "".join(f"#{t} " for t in tags)
        pin_question = str(pkg.get("pin_comment") or (ep.get("outro") or {}).get("text") or "").strip()
        desc = str(pkg.get("description") or (ep.get("cold_open") or {}).get("text") or title).strip()
        return {
            "primaryPlatform": "wechat",
            "targetPlatforms": ["douyin", "wechat"],
            "douyinTitle": douyin_title,
            "douyinDesc": f"{desc}\n\n{tags_line}" if tags_line else desc,
            "wechatShortTitle": short_title,
            "wechatDesc": f"{title}\n{desc}\n\n👍 涨知识了点个「推荐」，让更多朋友看到！\n💬 {pin_question}\n\n{tags_line}",
            "tags": tags,
            "tagsLine": tags_line,
            "pinQuestion": pin_question,
        }

    title = str(ep.get("title") or "").strip()
    topic = str(ep.get("topic") or title).strip()
    short_title = kp._truncate_text(str(ep.get("shortTitle") or title).strip(), 16)
    douyin_title = kp._truncate_text(title, 30)
    tags = kp._infer_tags(ep)[:5]
    tags_line = "".join(f"#{t} " for t in tags)
    pin_question = str(ep.get("pinQuestion") or "").strip()
    if not pin_question:
        for sc in reversed(ep.get("scenes") or []):
            q = str((sc.get("visual") or {}).get("question") or "").strip()
            if q:
                pin_question = q
                break
    track = ep.get("contentTrack") or kp._detect_content_track(ep)
    primary_platform, target_platforms = _infer_platform_routing(track)
    douyin_desc = f"{topic}\n\n{tags_line}" if tags_line else topic
    wechat_desc = f"{title}\n{topic}\n\n👍 涨知识了点个「推荐」，让更多朋友看到！\n💬 {pin_question}\n\n{tags_line}"
    return {
        "primaryPlatform": primary_platform,
        "targetPlatforms": target_platforms,
        "douyinTitle": douyin_title,
        "douyinDesc": douyin_desc,
        "wechatShortTitle": short_title,
        "wechatDesc": wechat_desc,
        "tags": tags,
        "tagsLine": tags_line,
        "pinQuestion": pin_question,
    }


_DOUYIN_QR_LOCK = threading.Lock()
_DOUYIN_QR_PATH: Path | None = None


def _resolve_douyin_cli() -> str | None:
    env_bin = os.environ.get("DOUYIN_OPEN_CLI_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return env_bin
    home_bin = Path.home() / ".local" / "bin" / "douyin-open-cli"
    if home_bin.is_file():
        return str(home_bin)
    return shutil.which("douyin-open-cli")


def _run_douyin_cli_json(args: list[str], timeout: int = 30) -> tuple[int, dict[str, Any], str]:
    cli_bin = _resolve_douyin_cli()
    if not cli_bin:
        return 127, {}, "未安装 douyin-open-cli（请先运行官方安装脚本至 ~/.local/bin/douyin-open-cli）"
    proc = subprocess.run([cli_bin, *args], capture_output=True, text=True, timeout=timeout)
    raw = (proc.stdout or "").strip()
    parsed: dict[str, Any] = {}
    if raw:
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            for line in reversed(raw.splitlines()):
                line = line.strip()
                if line.startswith("{") and line.endswith("}"):
                    try:
                        parsed = json.loads(line)
                        break
                    except Exception:
                        pass
    return proc.returncode, parsed, (proc.stderr or "").strip()


# _organize_out_directories 由 services.storage 导入


def _estimate_duration_sec(ep: dict[str, Any]) -> tuple[int, float]:
    scenes = ep.get("scenes") or []
    total_chars = 0
    for sc in scenes:
        if isinstance(sc, dict):
            nar = str(sc.get("narration") or "")
            total_chars += len(re.sub(r"\s+", "", nar))
    rate_str = str(ep.get("rate") or "+20%").strip()
    rate_pct = 20.0
    m = re.match(r"^([+-]?\d+(?:\.\d+)?)%$", rate_str)
    if m:
        rate_pct = float(m.group(1))
    # 基准中文配音约 4.35 字/秒，按语速缩放，每镜加约 0.35s 呼吸停顿
    chars_per_sec = max(2.5, 4.35 * (1.0 + rate_pct / 100.0))
    est_sec = round(total_chars / chars_per_sec + len(scenes) * 0.35, 1) if scenes else 0.0
    return total_chars, est_sec


def _scan_episode_assets(slug: str, ep: dict[str, Any]) -> dict[str, Any]:
    """扫描 video / media 分镜引用的素材文件状态"""
    clips: list[dict[str, Any]] = []
    for idx, sc in enumerate(ep.get("scenes") or []):
        if not isinstance(sc, dict):
            continue
        sid = str(sc.get("id") or f"scene-{idx + 1}")
        stype = str(sc.get("type") or "")
        vis = sc.get("visual") or {}
        if not isinstance(vis, dict):
            continue

        if stype == "video":
            vc = vis.get("video") or {}
            src = str(vc.get("src") or "").strip()
            fallback_imgs = [str(x).strip() for x in (vc.get("fallbackImages") or []) if str(x).strip()]
            prompt = str(vc.get("placeholderPrompt") or "").strip()
            if src or not fallback_imgs:
                is_todo = (not src) or src.upper().startswith("TODO")
                abs_path = (PUBLIC_DIR / src) if not is_todo else None
                exists = bool(abs_path and abs_path.is_file())
                size_mb = round(abs_path.stat().st_size / (1024 * 1024), 2) if exists and abs_path else 0.0
                clips.append({
                    "sceneId": sid,
                    "sceneIndex": idx,
                    "kind": "video",
                    "src": src,
                    "exists": exists,
                    "isTodo": is_todo,
                    "sizeMb": size_mb,
                    "prompt": prompt,
                    "badge": str(vc.get("badge") or ""),
                    "layout": str(vc.get("layout") or "fullscreen"),
                    "url": f"/media/public/{urllib.parse.quote(src)}" if exists else None,
                })
            for fidx, fsrc in enumerate(fallback_imgs):
                f_todo = fsrc.upper().startswith("TODO")
                f_abs = (PUBLIC_DIR / fsrc) if not f_todo else None
                f_exists = bool(f_abs and f_abs.is_file())
                f_size = round(f_abs.stat().st_size / (1024 * 1024), 2) if f_exists and f_abs else 0.0
                clips.append({
                    "sceneId": f"{sid}#img{fidx + 1}",
                    "sceneIndex": idx,
                    "kind": "media",
                    "src": fsrc,
                    "exists": f_exists,
                    "isTodo": f_todo,
                    "sizeMb": f_size,
                    "prompt": f"0-Flow 电影运镜图 #{fidx + 1}",
                    "badge": str(vc.get("badge") or ""),
                    "layout": str(vc.get("layout") or "fullscreen"),
                    "url": f"/media/public/{urllib.parse.quote(fsrc)}" if f_exists else None,
                })
        elif stype == "media":
            mc = vis.get("media") or {}
            src = str(mc.get("src") or "").strip()
            is_todo = (not src) or src.upper().startswith("TODO")
            abs_path = (PUBLIC_DIR / src) if not is_todo else None
            exists = bool(abs_path and abs_path.is_file())
            size_mb = round(abs_path.stat().st_size / (1024 * 1024), 2) if exists and abs_path else 0.0
            clips.append({
                "sceneId": sid,
                "sceneIndex": idx,
                "kind": "media",
                "src": src,
                "exists": exists,
                "isTodo": is_todo,
                "sizeMb": size_mb,
                "prompt": str(mc.get("caption") or ""),
                "badge": "",
                "layout": "framed",
                "url": f"/media/public/{urllib.parse.quote(src)}" if exists else None,
            })

    missing = sum(1 for c in clips if not c["exists"])
    return {"totalClips": len(clips), "missingClips": missing, "clips": clips}


def _resolve_y2d_covers(out_dir: Path, slug: str) -> tuple[Path | None, list[dict[str, str]]]:
    """扫描 y2d 产线的四尺寸封面（9:16、3:4、16:9、4:3），返回主封面与全部封面列表。"""
    specs = [
        ("9:16 抖音", [f"{slug}_cover_9x16.jpeg", f"{slug}_cover_9x16.jpg", "cover_9x16.jpeg", "cover_9x16.jpg"]),
        ("3:4 视频号", [f"{slug}_cover_3x4.jpeg", f"{slug}_cover_3x4.jpg", "cover_3x4.jpeg", "cover_3x4.jpg"]),
        ("16:9 B站横屏", [f"{slug}_bilibili_16x9.jpeg", f"{slug}_cover_16x9.jpeg", "cover_16x9.jpeg", "cover_16x9.jpg"]),
        ("4:3 B站方图", [f"{slug}_bilibili_4x3.jpeg", f"{slug}_cover_4x3.jpeg", "cover_4x3.jpeg", "cover_4x3.jpg"]),
    ]
    found: list[dict[str, str]] = []
    primary: Path | None = None
    if out_dir.is_dir():
        for label, names in specs:
            for nm in names:
                p = out_dir / nm
                if p.is_file():
                    if primary is None:
                        primary = p
                    found.append({
                        "label": label,
                        "name": p.name,
                        "url": f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(p.name)}?v={int(p.stat().st_mtime)}",
                    })
                    break
    return primary, found


def _get_render_info(slug: str, script_path: Path, pipeline: str = "remotion") -> tuple[dict[str, Any], bool, str]:
    out_dir, is_legacy_pub, has_dup, out_bucket = _resolve_out_dir(slug)
    final_mp4 = out_dir / f"{slug}_final.mp4"
    if not final_mp4.is_file() and pipeline == "y2d" and out_dir.is_dir():
        cands = sorted(out_dir.glob("*_final.mp4")) or sorted(out_dir.glob("*.mp4"))
        if cands:
            final_mp4 = cands[0]
    dry_mp4 = out_dir / f"{slug}_dry.mp4"
    extra_covers: list[dict[str, str]] = []
    if pipeline == "y2d":
        cover_jpg, extra_covers = _resolve_y2d_covers(out_dir, slug)
        if cover_jpg is None:
            cover_jpg = out_dir / f"{slug}_cover.jpeg"
    else:
        cover_jpg = out_dir / f"{slug}_cover.jpeg"
    pub_txt = out_dir / "douyin_publish_info.txt"
    timeline_json = EPISODES_DIR / slug / "timeline.json"

    script_mtime = script_path.stat().st_mtime if script_path.exists() else 0.0
    has_final = final_mp4.is_file()
    final_mtime = final_mp4.stat().st_mtime if has_final else 0.0
    final_size_mb = round(final_mp4.stat().st_size / (1024 * 1024), 2) if has_final else 0.0

    actual_duration: float | None = None
    if timeline_json.is_file():
        try:
            tl = json.loads(timeline_json.read_text(encoding="utf-8"))
            fps = tl.get("fps") or 30
            total_frames = sum(int(s.get("durationInFrames") or 0) for s in tl.get("scenes") or [])
            if total_frames > 0:
                actual_duration = round(total_frames / fps, 1)
        except Exception:
            pass

    if not has_final:
        status = "none"
    elif script_mtime > final_mtime + 2.0:
        status = "stale"
    else:
        status = "ready"

    rel_out = str(out_dir.relative_to(ROOT_DIR)) if out_dir.is_relative_to(ROOT_DIR) else out_dir.name
    info = {
        "status": status,
        "outDirName": out_dir.name,
        "outRelPath": rel_out,
        "outBucket": out_bucket,
        "hasFinal": has_final,
        "hasDry": dry_mp4.is_file(),
        "hasCover": cover_jpg.is_file(),
        "hasPublishInfo": pub_txt.is_file(),
        "finalSizeMb": final_size_mb,
        "finalMtime": int(final_mtime * 1000) if final_mtime else None,
        "scriptMtime": int(script_mtime * 1000) if script_mtime else None,
        "actualDurationSec": actual_duration,
        "isLegacyPublishedDir": is_legacy_pub,
        "hasDuplicateOutDirs": has_dup,
        "finalUrl": f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(final_mp4.name)}?v={int(final_mtime)}" if has_final else None,
        "coverUrl": f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(cover_jpg.name)}?v={int(cover_jpg.stat().st_mtime)}" if cover_jpg.is_file() else None,
        "extraCovers": extra_covers,
    }
    return info, is_legacy_pub, out_bucket


_SUMMARY_CACHE_LOCK = threading.Lock()
_SUMMARY_CACHE: dict[str, tuple[tuple[Any, ...], dict[str, Any]]] = {}


def _episode_cache_key(script_path: Path, ws_meta: dict[str, Any]) -> tuple[Any, ...]:
    slug = script_path.parent.name
    try:
        sp_mtime = script_path.stat().st_mtime_ns
    except OSError:
        sp_mtime = 0
    tl_path = EPISODES_DIR / slug / "timeline.json"
    try:
        tl_mtime = tl_path.stat().st_mtime_ns if tl_path.is_file() else 0
    except OSError:
        tl_mtime = 0
    out_dir, is_pub, has_dup, bucket = _resolve_out_dir(slug)
    try:
        out_mtime = out_dir.stat().st_mtime_ns if out_dir.is_dir() else 0
    except OSError:
        out_mtime = 0
    meta_json = json.dumps(ws_meta.get("episodes", {}).get(slug) or {}, sort_keys=True, ensure_ascii=False)
    return (str(script_path), sp_mtime, tl_mtime, str(out_dir), out_mtime, is_pub, has_dup, bucket, meta_json)


def _summarize_episode_cached(script_path: Path, ws_meta: dict[str, Any]) -> dict[str, Any]:
    """带 mtime 增量缓存的剧集摘要计算，避免 100+ 剧集每次刷新重复全量解析与校验。"""
    key = _episode_cache_key(script_path, ws_meta)
    cache_id = str(script_path)
    with _SUMMARY_CACHE_LOCK:
        hit = _SUMMARY_CACHE.get(cache_id)
        if hit is not None and hit[0] == key:
            return hit[1]
    summary = _summarize_episode(script_path, ws_meta)
    with _SUMMARY_CACHE_LOCK:
        _SUMMARY_CACHE[cache_id] = (key, summary)
    return summary


def _summarize_episode(script_path: Path, ws_meta: dict[str, Any]) -> dict[str, Any]:
    slug = script_path.parent.name
    pipeline = "y2d" if script_path.name == "dub_script.json" else "remotion"
    try:
        ep = json.loads(script_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "slug": slug,
            "dirSlug": slug,
            "pipeline": pipeline,
            "title": f"[JSON 解析失败] {slug}",
            "shortTitle": "",
            "topic": str(exc),
            "theme": "dark_yellow",
            "bgm": "tech_pulse",
            "bgmVolume": 0.24,
            "voice": "zh-CN-YunxiNeural",
            "rate": "+20%",
            "contentTrack": "overseas_dub" if pipeline == "y2d" else "ai_frontier",
            "contentFormat": "deep" if pipeline == "y2d" else "short",
            "primaryPlatform": "wechat" if pipeline == "y2d" else "douyin",
            "targetPlatforms": ["douyin", "wechat"],
            "tags": [],
            "pinQuestion": "",
            "sceneCount": 0,
            "totalChars": 0,
            "estDurationSec": 0.0,
            "validation": {"errors": [str(exc)], "warnings": [], "status": "error"},
            "assets": {"totalClips": 0, "missingClips": 0, "clips": []},
            "render": {"status": "none", "outBucket": "pending", "hasFinal": False, "hasDry": False, "hasCover": False},
            "meta": _default_episode_meta(False),
        }

    if pipeline == "y2d":
        errs: list[str] = []
        warns: list[str] = []
        if y2d_compliance is not None:
            try:
                findings = y2d_compliance.check_json_detailed(script_path)
                for f in findings:
                    loc = getattr(f, "location", None) or getattr(f, "field", "unknown")
                    detail = getattr(f, "message", None) or getattr(f, "match", "")
                    lvl = getattr(f, "level", None) or getattr(f, "severity", "warn")
                    msg = f"[{loc}] {detail}"
                    if lvl == "block":
                        errs.append(msg)
                    else:
                        warns.append(msg)
            except Exception as exc:
                warns.append(f"[y2d合规质检异常] {exc}")
        val_status = "error" if errs else ("warn" if warns else "ok")
        segs = ep.get("segments") or []
        total_chars = sum(len(re.sub(r"\s+", "", str(s.get("text") or ""))) for s in segs if isinstance(s, dict))
        est_sec = round(float(segs[-1].get("end") or 0.0), 1) if segs and isinstance(segs[-1], dict) else 0.0
        pkg = ep.get("package") or {}
        src_vid = ep.get("source_video") or {}
        src_author = str(src_vid.get("author") or "").strip()
        src_title = str(src_vid.get("title") or "").strip()
        topic_str = f"海外复刻 · {src_author}《{src_title}》" if src_title else str((ep.get("cold_open") or {}).get("text") or "")
        render_info, is_legacy_pub, _ = _get_render_info(slug, script_path, pipeline="y2d")
        if render_info.get("actualDurationSec") is None and est_sec > 0:
            render_info["actualDurationSec"] = est_sec
        target_platforms = ["douyin", "wechat"]
        meta = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), is_legacy_pub, target_platforms)
        return {
            "slug": ep.get("episode_id") or slug,
            "dirSlug": slug,
            "pipeline": "y2d",
            "title": ep.get("title") or slug,
            "shortTitle": str(pkg.get("short_title") or pkg.get("wechat_short_title") or ""),
            "topic": topic_str,
            "theme": "y2d_16x9",
            "bgm": str(pkg.get("bgm") or "suspense_reveal"),
            "bgmVolume": 0.14,
            "voice": str((ep.get("tts") or {}).get("voice") or "40f46a34"),
            "rate": "1.0x",
            "contentTrack": "overseas_dub",
            "contentFormat": "deep",
            "primaryPlatform": "wechat",
            "targetPlatforms": target_platforms,
            "tags": [str(t).lstrip("#") for t in (pkg.get("tags") or [])],
            "pinQuestion": str(pkg.get("pin_comment") or (ep.get("outro") or {}).get("text") or ""),
            "sceneCount": len(segs),
            "totalChars": total_chars,
            "estDurationSec": est_sec,
            "validation": {"errors": errs, "warnings": warns, "status": val_status},
            "assets": {"totalClips": 1 if ep.get("raw_video") else 0, "missingClips": 0, "clips": []},
            "render": render_info,
            "meta": meta,
        }

    errs, warns = kp.validate_script(script_path)
    val_status = "error" if errs else ("warn" if warns else "ok")
    total_chars, est_sec = _estimate_duration_sec(ep)
    assets = _scan_episode_assets(slug, ep)
    track = ep.get("contentTrack") or kp._detect_content_track(ep)
    primary_platform, target_platforms = _infer_platform_routing(track)
    render_info, is_legacy_pub, _ = _get_render_info(slug, script_path, pipeline="remotion")
    meta = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), is_legacy_pub, target_platforms)

    return {
        "slug": ep.get("slug") or slug,
        "dirSlug": slug,
        "pipeline": "remotion",
        "title": ep.get("title") or slug,
        "shortTitle": ep.get("shortTitle") or "",
        "topic": ep.get("topic") or "",
        "theme": ep.get("theme") or "dark_yellow",
        "bgm": ep.get("bgm") or "tech_pulse",
        "bgmVolume": ep.get("bgmVolume") if ep.get("bgmVolume") is not None else 0.24,
        "voice": ep.get("voice") or "zh-CN-YunxiNeural",
        "rate": ep.get("rate") or "+20%",
        "contentTrack": track,
        "contentFormat": ep.get("contentFormat") or "short",
        "primaryPlatform": primary_platform,
        "targetPlatforms": target_platforms,
        "tags": ep.get("tags") or [],
        "pinQuestion": ep.get("pinQuestion") or "",
        "sceneCount": len(ep.get("scenes") or []),
        "totalChars": total_chars,
        "estDurationSec": est_sec,
        "validation": {"errors": errs, "warnings": warns, "status": val_status},
        "assets": assets,
        "render": render_info,
        "meta": meta,
    }


def _parse_ideas(existing_slugs: set[str], ws_meta: dict[str, Any]) -> list[dict[str, Any]]:
    ideas: list[dict[str, Any]] = []
    if IDEAS_FILE.is_file():
        text = IDEAS_FILE.read_text(encoding="utf-8")
        # 1. 解析顶部表格
        table_pat = re.compile(
            r"^\|\s*([SC]\d+)\s*\|\s*`([^`]+)`\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|",
            re.MULTILINE,
        )
        # 2. 解析详细区块中的 topic / 爆点数字 / 建议分镜 / 爆款逻辑
        detail_map: dict[str, dict[str, str]] = {}
        sections = re.split(r"^###\s+", text, flags=re.MULTILINE)
        for sec in sections[1:]:
            slug_m = re.search(r"\*\*slug\*\*[：:]\s*`([^`]+)`", sec)
            if not slug_m:
                continue
            s = slug_m.group(1).strip()
            detail: dict[str, str] = {}
            for key, label in [
                ("topic", "topic"),
                ("numbers", "爆点数字"),
                ("scenesHint", "建议分镜"),
                ("logic", "爆款逻辑"),
                ("coverHint", "封面大字"),
            ]:
                m = re.search(rf"\*\*{label}\*\*[：:]\s*(.+)", sec)
                if m:
                    detail[key] = m.group(1).strip()
            detail_map[s] = detail

        for m in table_pat.finditer(text):
            code, slug, title, main_type, timeliness, stars = [g.strip() for g in m.groups()]
            d = detail_map.get(slug, {})
            ideas.append({
                "id": code,
                "slug": slug,
                "title": title,
                "mainType": main_type,
                "timeliness": timeliness,
                "potential": stars,
                "priority": "S" if code.startswith("S") else "C",
                "topic": d.get("topic", ""),
                "numbers": d.get("numbers", ""),
                "scenesHint": d.get("scenesHint", ""),
                "logic": d.get("logic", ""),
                "coverHint": d.get("coverHint", ""),
                "hasEpisode": slug in existing_slugs,
                "source": "IDEAS.md",
            })

    # 追加用户在工作台新建的自定义选题
    for ci in ws_meta.get("customIdeas") or []:
        if isinstance(ci, dict) and ci.get("slug"):
            ideas.append({
                "id": ci.get("id") or "NEW",
                "slug": ci["slug"],
                "title": ci.get("title") or ci["slug"],
                "mainType": ci.get("mainType") or "video",
                "timeliness": ci.get("timeliness") or "🆕 自建选题",
                "potential": ci.get("potential") or "⭐⭐⭐⭐⭐",
                "priority": ci.get("priority") or "S",
                "topic": ci.get("topic") or "",
                "numbers": ci.get("numbers") or "",
                "scenesHint": ci.get("scenesHint") or "",
                "logic": ci.get("logic") or "",
                "coverHint": ci.get("coverHint") or "",
                "hasEpisode": ci["slug"] in existing_slugs,
                "source": "custom",
            })
    return ideas


def _load_bgm_catalog() -> list[dict[str, Any]]:
    cat_file = BGM_DIR / "catalog.json"
    if cat_file.is_file():
        try:
            items = json.loads(cat_file.read_text(encoding="utf-8"))
            for it in items:
                fname = Path(it.get("file", f"{it['id']}.mp3")).name
                it["exists"] = (BGM_DIR / fname).is_file()
                it["url"] = f"/media/bgm/{urllib.parse.quote(fname)}"
            return items
        except Exception:
            pass
    return []


# ============================================================
# 后台任务管理器（渲染 / 换 BGM / 批量渲染 / Remotion Studio）
# ============================================================

# TaskRecord / TASKS / HEAVY_QUEUE / _start_task / _cancel_task 已拆至 services/tasks.py


def _build_starter_script(slug: str, title: str, topic: str, content_track: str, content_format: str, short_title: str) -> dict[str, Any]:
    track = (content_track or "ai_tools").strip().lower()
    is_ai_tools = track == "ai_tools"
    st = re.sub(r"[，,！!。.]", " ", (short_title.strip() if short_title else title[:14])).strip()[:16]
    if len(st) < 6:
        st = (st + " 硬核深度解析")[:14]
    cover_line1 = (title[:5] or ("X万星神器" if is_ai_tools else "核心悬念")).strip()
    cover_line2 = (title[5:11] or ("免费平替！" if is_ai_tools else "反常识真相")).strip()
    return {
        "slug": slug,
        "title": title,
        "shortTitle": st,
        "coverTitle": [cover_line1, cover_line2],
        "topic": topic or (f"免费开源神器，直接替代高价付费软件" if is_ai_tools else f"一分钟讲透 {title} 的底层原理"),
        "tags": ["GitHub", "开源项目", "AI工具", "效率神器", "免费软件"] if is_ai_tools else ["硬核科普", "涨知识", "科学原理", "冷知识"],
        "pinQuestion": "你最想用它替代哪款付费软件？直接打软件名或【开源】领地址！" if is_ai_tools else f"关于「{st}」，你选 A 还是 B？评论区扣 1 或 2！",
        "contentTrack": track,
        "contentFormat": content_format or "short",
        "accountName": "AI风向标",
        "accountTag": "AI TRENDS",
        "theme": "dark_yellow",
        "voice": "zh-CN-YunxiNeural",
        "rate": "+21%",
        "bgm": "tech_pulse" if is_ai_tools else "suspense_reveal",
        "bgmVolume": 0.24,
        "fps": 30,
        "width": 1080,
        "height": 1920,
        "scenes": [
            {
                "id": "scene-1-video-hook",
                "type": "video",
                "narration": (
                    f"刚刚飙破万星！这款完全免费的开源神器，直接把几百块一年的付费软件按在地上摩擦！"
                    if is_ai_tools
                    else f"你绝对想不到！关于{st}，其实九成人都被直觉骗了，真实结果完全反着来！"
                ),
                "visual": {
                    "kicker": "GitHub 爆火新星" if is_ai_tools else "反常识真相",
                    "emphasis": ["完全免费", "开源神器"] if is_ai_tools else ["九成人", "真实结果"],
                    "redWords": ["几百块一年"] if is_ai_tools else ["直觉骗了"],
                    "video": {
                        "src": f"episodes/{slug}/clips/demo_hook.mp4",
                        "fallbackImages": [],
                        "motion": "cinematic",
                        "placeholderPrompt": "方案A优先：放 GitHub 官方实机演示 MP4；方案B兜底：填入 fallbackImages[] 官方暗黑截图",
                        "layout": "fullscreen",
                        "badge": "⚡ 实机演示",
                        "muted": True,
                    },
                    "sfxCues": [{"at": "刚刚" if is_ai_tools else "想不到", "sfx": "hit"}],
                },
            },
            {
                "id": "scene-2-media-proof",
                "type": "media",
                "narration": "直接看官方真实界面，不用折腾复杂环境，本地一键就能跑起来，数据全程留在自己电脑里。",
                "visual": {
                    "kicker": "官方实测界面",
                    "emphasis": ["真实界面", "本地一键"],
                    "media": {
                        "src": f"episodes/{slug}/media/ui_main.png",
                        "caption": "替换为项目官方高清暗黑 UI 截图或权威实证图",
                    },
                    "sfxCues": [{"at": "一键", "sfx": "pop"}],
                },
            },
            {
                "id": "scene-3-diagram-arch",
                "type": "diagram",
                "narration": "它最狠的地方在于底层逻辑完全换了赛道，以前要花钱排队等云端，现在本地秒出结果。",
                "visual": {
                    "kicker": "底层对比",
                    "emphasis": ["底层逻辑", "本地秒出"],
                    "diagram": {
                        "stageTag": "新旧方案对比",
                        "lanes": [
                            {"label": "传统付费方案", "nodes": ["按月付费", "云端排队"], "tone": "muted"},
                            {"label": "开源新方案", "nodes": ["本地免费", "一键秒出"], "tone": "accent", "at": "本地秒出"},
                        ],
                        "summary": {"text": "零月费 · 本地隐私安全", "at": "本地秒出"},
                    },
                    "sfxCues": [{"at": "本地秒出", "sfx": "ding"}],
                },
            },
            {
                "id": "scene-4-bignumber",
                "type": "bignumber",
                "narration": "核心实测差距直接拉开十倍以上，而且代码完全开源免费，先收藏防走丢。",
                "visual": {
                    "kicker": "硬核实测",
                    "emphasis": ["十倍以上", "开源免费"],
                    "number": {"value": 10, "suffix": "x", "label": "核心效率 / 成本优势", "at": "十倍以上"},
                    "caption": {"text": "请替换为本选题真实量化数据", "at": "开源免费"},
                    "engagePrompt": {
                        "text": "⭐ 先收藏防走丢 · 评论区打【开源】领地址 👇" if is_ai_tools else "⭐ 先收藏防走丢 · 转发给朋友测测 👇",
                        "at": "先收藏",
                    },
                    "sfxCues": [{"at": "十倍以上", "sfx": "hit"}, {"at": "先收藏", "sfx": "pop"}],
                },
            },
            {
                "id": "scene-5-outro",
                "type": "outro",
                "narration": (
                    "你想拿它替代哪款付费工具？打【开源】领地址，关注 AI风向标，每天扒一个免费神器！"
                    if is_ai_tools
                    else "如果让你选，你选一还是二？关注 AI风向标，每天看透一个反常识真相！"
                ),
                "visual": {
                    "kicker": "互动投票",
                    "question": "你想用它替代哪款软件？评论区打【开源】领地址" if is_ai_tools else "你会选 1 还是 2？评论区聊聊",
                    "cta": "关注 AI风向标 · 每天扒 1 个免费开源神器" if is_ai_tools else "关注 AI风向标 · 每天一个硬核科普",
                    "sfxCues": [{"at": "关注", "sfx": "ding"}],
                },
            },
        ],
    }


# ============================================================
# HTTP Request Handler
# ============================================================

class WorkbenchHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        # 仅在需要时打印精简日志，避免轮询刷屏；兼容 log_error 传入 HTTPStatus 枚举参数
        if args and isinstance(args[0], str) and "/api/tasks" in args[0]:
            return
        sys.stderr.write(f"[workbench] {self.address_string()} - {format % args}\n")

    def _send_json(self, payload: Any, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_error_json(self, message: str, status: int = 400) -> None:
        self._send_json({"error": message}, status=status)

    def _read_json_body(self) -> Any:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _serve_file_with_range(self, file_path: Path, no_cache: bool = False) -> None:
        if not file_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return

        file_size = file_path.stat().st_size
        ctype, _ = mimetypes.guess_type(str(file_path))
        if not ctype:
            ctype = "application/octet-stream"

        range_header = self.headers.get("Range")
        start = 0
        end = file_size - 1
        status = HTTPStatus.OK

        if range_header and range_header.startswith("bytes="):
            try:
                spec = range_header[6:].split(",")[0].strip()
                s_str, e_str = spec.split("-")
                if s_str:
                    start = int(s_str)
                    end = int(e_str) if e_str else file_size - 1
                else:
                    suffix = int(e_str)
                    start = max(0, file_size - suffix)
                    end = file_size - 1
                if start > end or start >= file_size:
                    self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    self.send_header("Content-Range", f"bytes */{file_size}")
                    self.end_headers()
                    return
                end = min(end, file_size - 1)
                status = HTTPStatus.PARTIAL_CONTENT
            except Exception:
                start, end, status = 0, file_size - 1, HTTPStatus.OK

        chunk_len = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(chunk_len))
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
        if no_cache:
            self.send_header("Cache-Control", "no-cache")
        else:
            self.send_header("Cache-Control", "public, max-age=300")
        self.end_headers()

        try:
            with file_path.open("rb") as f:
                f.seek(start)
                remaining = chunk_len
                while remaining > 0:
                    buf = f.read(min(65536, remaining))
                    if not buf:
                        break
                    self.wfile.write(buf)
                    remaining -= len(buf)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _safe_under(self, base: Path, rel: str) -> Path | None:
        try:
            target = (base / rel).resolve()
            if target.is_relative_to(base.resolve()):
                return target
        except Exception:
            pass
        return None

    # ---------- GET ----------
    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        # 媒体流路由
        if path.startswith("/media/bgm/"):
            fname = urllib.parse.unquote(path[len("/media/bgm/"):])
            target = self._safe_under(BGM_DIR, fname)
            if not target:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            self._serve_file_with_range(target)
            return

        if path.startswith("/media/public/"):
            rel = urllib.parse.unquote(path[len("/media/public/"):])
            target = self._safe_under(PUBLIC_DIR, rel)
            if not target:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            self._serve_file_with_range(target, no_cache=True)
            return

        if path.startswith("/media/out/"):
            rest = urllib.parse.unquote(path[len("/media/out/"):])
            parts = rest.split("/", 1)
            if len(parts) != 2:
                self.send_error(HTTPStatus.BAD_REQUEST)
                return
            slug, fname = parts
            out_dir, _, _, _ = _resolve_out_dir(slug)
            target = self._safe_under(out_dir, fname)
            if not target:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            self._serve_file_with_range(target, no_cache=True)
            return

        # API 路由
        if path == "/api/overview":
            ws_meta = _load_workspace_meta()
            script_paths = sorted(
                list(EPISODES_DIR.glob("*/script.json")) + list(EPISODES_DIR.glob("*/dub_script.json")),
                key=lambda p: p.parent.name,
            )
            episodes = [_summarize_episode_cached(sp, ws_meta) for sp in script_paths]
            existing_slugs = {e["dirSlug"] for e in episodes}
            ideas = _parse_ideas(existing_slugs, ws_meta)
            with _TASK_LOCK:
                tasks = [TASKS[tid].to_dict(since=max(0, TASKS[tid].total_logs - 5)) for tid in reversed(TASK_ORDER)]
            self._send_json({
                "episodes": episodes,
                "ideas": ideas,
                "bgmCatalog": _load_bgm_catalog(),
                "themes": THEMES_INFO,
                "voices": VOICES_INFO,
                "sceneTypes": SCENE_TYPES,
                "tasks": tasks,
                "workspaceRoot": str(ROOT_DIR),
            })
            return

        m_ep = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)", path)
        if m_ep:
            slug = m_ep.group(1)
            sp, pipeline = _find_episode_script(slug)
            if not sp:
                self._send_error_json(f"找不到剧集 {slug}", 404)
                return
            ws_meta = _load_workspace_meta()
            summary = _summarize_episode(sp, ws_meta)
            script_data = json.loads(sp.read_text(encoding="utf-8"))
            out_dir, _, _, _ = _resolve_out_dir(slug)
            pub_file = out_dir / "douyin_publish_info.txt"
            pub_text = pub_file.read_text(encoding="utf-8") if pub_file.is_file() else ""

            scene_timings: dict[str, float] = {}
            if pipeline == "remotion":
                tl_file = EPISODES_DIR / slug / "timeline.json"
                if tl_file.is_file():
                    try:
                        tl = json.loads(tl_file.read_text(encoding="utf-8"))
                        fps = tl.get("fps") or 30
                        for sc in tl.get("scenes") or []:
                            if sc.get("id") and sc.get("durationInFrames"):
                                scene_timings[sc["id"]] = round(sc["durationInFrames"] / fps, 1)
                    except Exception:
                        pass

            self._send_json({
                "summary": summary,
                "script": script_data,
                "publishInfoText": pub_text,
                "publishCopy": _build_structured_publish_copy(script_data, pipeline=pipeline),
                "sceneTimings": scene_timings,
            })
            return

        if path == "/api/tasks":
            with _TASK_LOCK:
                tasks = [TASKS[tid].to_dict(since=max(0, TASKS[tid].total_logs - 20)) for tid in reversed(TASK_ORDER)]
            self._send_json({"tasks": tasks})
            return

        if path == "/api/douyin/auth/status":
            cli_bin = _resolve_douyin_cli()
            if not cli_bin:
                self._send_json({
                    "installed": False,
                    "cliPath": None,
                    "loggedIn": False,
                    "canPublish": False,
                    "credentialStatus": "not_installed",
                    "reauthorizationRequired": True,
                    "error": "未检测到 douyin-open-cli，请先安装",
                })
                return
            try:
                rc, parsed, stderr = _run_douyin_cli_json(["auth", "status"], timeout=20)
                data = parsed.get("data") if isinstance(parsed.get("data"), dict) else {}
                missing = data.get("missing_scopes") or []
                can_publish = bool(data.get("logged_in")) and ("video.create" not in missing)
                self._send_json({
                    "installed": True,
                    "cliPath": cli_bin,
                    "ok": bool(rc == 0 and parsed.get("ok")),
                    "loggedIn": bool(data.get("logged_in")),
                    "canPublish": can_publish,
                    "credentialStatus": str(data.get("credential_status") or "unknown"),
                    "openId": str(data.get("open_id") or ""),
                    "expiresAt": str(data.get("expires_at") or ""),
                    "missingScopes": missing,
                    "reauthorizationRequired": bool(data.get("reauthorization_required", not data.get("logged_in"))),
                    "error": stderr if rc != 0 else "",
                })
            except Exception as exc:
                self._send_error_json(f"查询抖音登录状态失败: {exc}", 500)
            return

        if path == "/api/douyin/auth/qr":
            with _DOUYIN_QR_LOCK:
                qr_path = _DOUYIN_QR_PATH
            if not qr_path or not qr_path.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "QR image not available")
                return
            self._serve_file_with_range(qr_path, no_cache=True)
            return

        if path == "/api/trends":
            cache_file = trend_scout.CACHE_PATH
            if cache_file.is_file():
                try:
                    cached = json.loads(cache_file.read_text(encoding="utf-8"))
                    cached["fromCache"] = True
                    self._send_json(cached)
                    return
                except Exception:
                    pass
            self._send_json({
                "fetchedAt": "",
                "fetchedAtLocal": "",
                "fetchedAtTs": 0,
                "fromCache": True,
                "totalCount": 0,
                "sources": [],
                "items": [],
            })
            return

        m_task = re.fullmatch(r"/api/tasks/([a-zA-Z0-9_-]+)", path)
        if m_task:
            tid = m_task.group(1)
            since = int((qs.get("since") or ["0"])[0])
            with _TASK_LOCK:
                rec = TASKS.get(tid)
                if not rec:
                    self._send_error_json("任务不存在", 404)
                    return
                payload = rec.to_dict(since=since)
            self._send_json(payload)
            return

        # 静态前端资源
        rel_asset = path.lstrip("/") or "index.html"
        asset_path = self._safe_under(DIST_DIR, rel_asset)
        if asset_path and asset_path.is_file():
            self._serve_file_with_range(asset_path, no_cache=(asset_path.suffix in (".html", ".js", ".css")))
            return
        index_html = DIST_DIR / "index.html"
        if index_html.is_file():
            self._serve_file_with_range(index_html, no_cache=True)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Frontend not built. Run npm run workbench.")

    # ---------- PUT ----------
    def do_PUT(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        m_script = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/script", path)
        if m_script:
            slug = m_script.group(1)
            sp, _ = _find_episode_script(slug)
            if not sp:
                self._send_error_json("剧集不存在", 404)
                return
            try:
                body = self._read_json_body()
                script_data = body.get("script") if isinstance(body, dict) and "script" in body else body
                if not isinstance(script_data, dict):
                    self._send_error_json("script 必须是 JSON 对象", 400)
                    return
                _atomic_write_json(sp, script_data)
                ws_meta = _load_workspace_meta()
                summary = _summarize_episode(sp, ws_meta)
                self._send_json({"ok": True, "summary": summary, "script": script_data})
            except Exception as exc:
                self._send_error_json(f"保存失败: {exc}", 400)
            return

        m_meta = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/meta", path)
        if m_meta:
            slug = m_meta.group(1)
            try:
                patch = self._read_json_body()
                sp_meta, pipeline_meta = _find_episode_script(slug)
                if pipeline_meta == "y2d":
                    target_platforms = ["douyin", "wechat"]
                else:
                    ep_track = "ai_frontier"
                    if sp_meta and sp_meta.is_file():
                        try:
                            ep_obj = json.loads(sp_meta.read_text(encoding="utf-8"))
                            ep_track = ep_obj.get("contentTrack") or kp._detect_content_track(ep_obj)
                        except Exception:
                            pass
                    _, target_platforms = _infer_platform_routing(ep_track)
                _, is_legacy_pub, _, _ = _resolve_out_dir(slug)

                def _mutate_meta(ws_meta: dict[str, Any]) -> dict[str, Any]:
                    current = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), is_legacy_pub, target_platforms)
                    if isinstance(patch.get("platforms"), dict):
                        for plat in ("douyin", "wechat"):
                            if isinstance(patch["platforms"].get(plat), dict):
                                current["platforms"][plat].update(patch["platforms"][plat])
                    if isinstance(patch.get("metrics"), dict):
                        for plat in ("douyin", "wechat"):
                            if isinstance(patch["metrics"].get(plat), dict):
                                current["metrics"][plat].update(patch["metrics"][plat])
                    if isinstance(patch.get("checklist"), dict):
                        current["checklist"].update(patch["checklist"])
                    if isinstance(patch.get("notes"), str):
                        current["notes"] = patch["notes"]
                    ws_meta.setdefault("episodes", {})[slug] = current
                    return current

                _, current = _update_workspace_meta(_mutate_meta)
                self._send_json({"ok": True, "meta": current})
            except Exception as exc:
                self._send_error_json(f"更新状态失败: {exc}", 400)
            return

        self._send_error_json("未知 PUT 路由", 404)

    # ---------- POST ----------
    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        # 新建剧集
        if path == "/api/episodes":
            try:
                body = self._read_json_body()
                slug = re.sub(r"[^a-z0-9-]", "-", str(body.get("slug") or "").strip().lower()).strip("-")
                if not slug or len(slug) < 2:
                    self._send_error_json("slug 需为至少 2 位的小写字母/数字/连字符", 400)
                    return
                ep_dir = EPISODES_DIR / slug
                sp = ep_dir / "script.json"
                if sp.exists():
                    self._send_error_json(f"剧集 {slug} 已存在", 409)
                    return
                title = str(body.get("title") or slug).strip()
                topic = str(body.get("topic") or "").strip()
                short_title = str(body.get("shortTitle") or "").strip()
                track = str(body.get("contentTrack") or "extreme_science").strip()
                fmt = str(body.get("contentFormat") or "short").strip()
                starter = _build_starter_script(slug, title, topic, track, fmt, short_title)
                _atomic_write_json(sp, starter)
                ws_meta = _load_workspace_meta()
                summary = _summarize_episode(sp, ws_meta)
                self._send_json({"ok": True, "slug": slug, "summary": summary}, status=201)
            except Exception as exc:
                self._send_error_json(f"创建剧集失败: {exc}", 400)
            return

        # 从 YouTube 链接导入海外复刻剧集 (y2d)
        if path == "/api/y2d/import":
            try:
                body = self._read_json_body()
                slug = re.sub(r"[^a-z0-9_-]", "_", str(body.get("slug") or "").strip().lower()).strip("_-")
                url = str(body.get("url") or "").strip()
                title = str(body.get("title") or "").strip()
                if not slug or len(slug) < 2:
                    self._send_error_json("slug 需为至少 2 位的字母/数字/下划线/连字符", 400)
                    return
                if not url.startswith(("http://", "https://")):
                    self._send_error_json("请输入有效的 YouTube 视频链接（以 http:// 或 https:// 开头）", 400)
                    return
                existing_sp, _ = _find_episode_script(slug)
                if existing_sp is not None:
                    self._send_error_json(f"剧集 {slug} 已存在", 409)
                    return
                cmd = [
                    Y2D_PYTHON,
                    str(ROOT_DIR / "scripts" / "y2d" / "import_youtube.py"),
                    "--url", url,
                    "--ep", slug,
                ]
                if title:
                    cmd.extend(["--title", title])
                rec = _start_task("import", slug, f"导入 YouTube 视频(y2d) · {slug}", cmd)
                self._send_json({"ok": True, "slug": slug, "task": rec.to_dict()}, status=202)
            except RuntimeError as exc:
                self._send_error_json(str(exc), 409)
            except Exception as exc:
                self._send_error_json(f"启动导入失败: {exc}", 400)
            return

        # 热点雷达：强制实时抓取全网热点 + 国内外平台科普题材
        if path == "/api/trends/refresh":
            try:
                body = self._read_json_body() if int(self.headers.get("Content-Length") or "0") > 0 else {}
                tier = str(body.get("tier") or "all")
                track = str(body.get("track") or "all")
                region = str(body.get("region") or "all")
                result = trend_scout.scout_trends(
                    tier_filter=tier,
                    track_filter=track,
                    region_filter=region,
                    use_cache=False,
                )
                self._send_json(result)
            except Exception as exc:
                self._send_error_json(f"抓取热点失败: {exc}", 500)
            return

        # 新建自定义选题
        if path == "/api/ideas":
            try:
                body = self._read_json_body()
                slug = re.sub(r"[^a-z0-9-]", "-", str(body.get("slug") or "").strip().lower()).strip("-")
                title = str(body.get("title") or "").strip()
                if not slug or not title:
                    self._send_error_json("slug 和标题为必填项", 400)
                    return
                ws_meta = _load_workspace_meta()
                custom = ws_meta.setdefault("customIdeas", [])
                custom.insert(0, {
                    "id": f"N{len(custom) + 1}",
                    "slug": slug,
                    "title": title,
                    "priority": body.get("priority") or "S",
                    "mainType": body.get("mainType") or "video",
                    "timeliness": body.get("timeliness") or "🆕 自建选题",
                    "potential": body.get("potential") or "⭐⭐⭐⭐⭐",
                    "topic": body.get("topic") or "",
                    "numbers": body.get("numbers") or "",
                    "logic": body.get("logic") or "",
                })
                _save_workspace_meta(ws_meta)
                self._send_json({"ok": True}, status=201)
            except Exception as exc:
                self._send_error_json(f"添加选题失败: {exc}", 400)
            return

        # 实时预检草稿 script.json / dub_script.json（无需先保存）
        m_val = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/validate", path)
        if m_val:
            slug = m_val.group(1)
            try:
                body = self._read_json_body()
                script_data = body.get("script") if isinstance(body, dict) and "script" in body else body
                _, detected_pipeline = _find_episode_script(slug)
                is_y2d = detected_pipeline == "y2d" or (isinstance(script_data, dict) and "segments" in script_data and "scenes" not in script_data)
                errs: list[str] = []
                warns: list[str] = []
                with tempfile.TemporaryDirectory() as td:
                    tmp_ep_dir = Path(td) / slug
                    tmp_ep_dir.mkdir(parents=True, exist_ok=True)
                    tmp_name = "dub_script.json" if is_y2d else "script.json"
                    tmp_sp = tmp_ep_dir / tmp_name
                    tmp_sp.write_text(json.dumps(script_data, ensure_ascii=False, indent=2), encoding="utf-8")
                    if is_y2d:
                        if y2d_compliance is not None:
                            for f in y2d_compliance.check_json_detailed(tmp_sp):
                                msg = f"[{f.location}] {f.message}"
                                if f.level == "block":
                                    errs.append(msg)
                                else:
                                    warns.append(msg)
                    else:
                        errs, warns = kp.validate_script(tmp_sp)
                status = "error" if errs else ("warn" if warns else "ok")
                if is_y2d:
                    segs = (script_data.get("segments") or []) if isinstance(script_data, dict) else []
                    total_chars = sum(len(re.sub(r"\s+", "", str(s.get("text") or ""))) for s in segs if isinstance(s, dict))
                    est_sec = round(float(segs[-1].get("end") or 0.0), 1) if segs and isinstance(segs[-1], dict) else 0.0
                else:
                    total_chars, est_sec = _estimate_duration_sec(script_data)
                self._send_json({
                    "validation": {"errors": errs, "warnings": warns, "status": status},
                    "totalChars": total_chars,
                    "estDurationSec": est_sec,
                })
            except Exception as exc:
                self._send_error_json(f"预检失败: {exc}", 400)
            return

        # 上传 Veo/Flow 视频片段或图文素材
        m_up = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/upload", path)
        if m_up:
            slug = m_up.group(1)
            sp = EPISODES_DIR / slug / "script.json"
            if not sp.is_file():
                self._send_error_json("剧集不存在", 404)
                return
            try:
                raw_name = urllib.parse.unquote((qs.get("filename") or ["clip.mp4"])[0])
                scene_id = (qs.get("sceneId") or [""])[0]
                kind = (qs.get("kind") or ["video"])[0]
                target_rel_param = urllib.parse.unquote((qs.get("targetRel") or [""])[0]).strip()

                ext = Path(raw_name).suffix.lower()
                if ext not in ALLOWED_UPLOAD_EXTS:
                    self._send_error_json(f"不支持的文件格式 {ext}（支持 mp4/mov/webm/png/jpg/webp/gif）", 400)
                    return

                # 如果指定了原 targetRel 且不是 TODO，直接覆盖归位到期望文件名；否则保存到 clips/ 或 media/
                if target_rel_param and not target_rel_param.upper().startswith("TODO"):
                    rel_path = target_rel_param
                else:
                    safe_stem = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(raw_name).stem).strip("_") or "asset"
                    sub_folder = "clips" if kind == "video" else "media"
                    rel_path = f"episodes/{slug}/{sub_folder}/{safe_stem}{ext}"

                dest = self._safe_under(PUBLIC_DIR, rel_path)
                if not dest:
                    self._send_error_json("非法的目标路径", 400)
                    return

                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0 or length > 300 * 1024 * 1024:
                    self._send_error_json("文件大小须在 1B ~ 300MB 之间", 400)
                    return

                dest.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp_name = tempfile.mkstemp(prefix=".upload_", dir=str(dest.parent))
                try:
                    with os.fdopen(fd, "wb") as out_f:
                        remaining = length
                        while remaining > 0:
                            chunk = self.rfile.read(min(65536, remaining))
                            if not chunk:
                                break
                            out_f.write(chunk)
                            remaining -= len(chunk)
                    os.replace(tmp_name, dest)
                except Exception:
                    if os.path.exists(tmp_name):
                        os.unlink(tmp_name)
                    raise

                # 若传了 sceneId，同步回写 script.json 中的 src（如果原 src 为空或 TODO）
                script_data = json.loads(sp.read_text(encoding="utf-8"))
                updated_script = False
                if scene_id:
                    for sc in script_data.get("scenes") or []:
                        if sc.get("id") == scene_id:
                            vis = sc.setdefault("visual", {})
                            if kind == "video":
                                vc = vis.setdefault("video", {})
                                if vc.get("src") != rel_path:
                                    vc["src"] = rel_path
                                    updated_script = True
                            elif kind == "media":
                                mc = vis.setdefault("media", {})
                                if mc.get("src") != rel_path:
                                    mc["src"] = rel_path
                                    updated_script = True
                            break
                    if updated_script:
                        _atomic_write_json(sp, script_data)

                assets = _scan_episode_assets(slug, script_data)
                self._send_json({
                    "ok": True,
                    "relPath": rel_path,
                    "updatedScript": updated_script,
                    "assets": assets,
                    "script": script_data,
                })
            except Exception as exc:
                self._send_error_json(f"上传失败: {exc}", 500)
            return

        # 一键整理 out/ 杂乱目录
        if path == "/api/workspace/organize":
            try:
                result = _organize_out_directories()
                self._send_json({"ok": True, **result})
            except Exception as exc:
                self._send_error_json(f"整理目录失败: {exc}", 500)
            return

        # 一键打开成片所在 Finder 目录
        m_open = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/open-folder", path)
        if m_open:
            slug = m_open.group(1)
            out_dir, _, _, _ = _resolve_out_dir(slug)
            target = out_dir if out_dir.is_dir() else OUT_DIR
            try:
                subprocess.Popen(["open", str(target)])
                self._send_json({"ok": True, "path": str(target)})
            except Exception as exc:
                self._send_error_json(f"打开目录失败: {exc}", 500)
            return

        # 一键标记已发布并归档进 out/已发布/<slug>-已发布
        m_mark_pub = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/publish", path)
        if m_mark_pub:
            slug = m_mark_pub.group(1)
            sp, pipeline = _find_episode_script(slug)
            if not sp:
                self._send_error_json("剧集不存在", 404)
                return
            try:
                body = self._read_json_body()
                ep = json.loads(sp.read_text(encoding="utf-8"))
                if pipeline == "y2d":
                    primary_platform, target_platforms = "wechat", ["douyin", "wechat"]
                else:
                    track = ep.get("contentTrack") or kp._detect_content_track(ep)
                    primary_platform, target_platforms = _infer_platform_routing(track)
                platform = str(body.get("platform") or primary_platform).strip().lower()
                move_dir = bool(body.get("moveDir", True))

                out_dir, _, _, _ = _resolve_out_dir(slug)
                moved_to: str | None = None
                if move_dir and out_dir.is_dir():
                    PUBLISHED_ROOT.mkdir(parents=True, exist_ok=True)
                    dest = PUBLISHED_ROOT / f"{slug}-已发布"
                    if out_dir.resolve() != dest.resolve():
                        if dest.exists():
                            for item in out_dir.iterdir():
                                dst_item = dest / item.name
                                if dst_item.exists():
                                    if dst_item.is_dir():
                                        shutil.rmtree(dst_item)
                                    else:
                                        dst_item.unlink()
                                shutil.move(str(item), str(dst_item))
                            shutil.rmtree(out_dir)
                        else:
                            shutil.move(str(out_dir), str(dest))
                        moved_to = f"out/已发布/{dest.name}"

                ws_meta = _load_workspace_meta()
                current = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), True, target_platforms)
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
                plats_to_mark = ["douyin", "wechat"] if platform == "all" else ([platform] if platform in ("douyin", "wechat") else [primary_platform])
                for p in plats_to_mark:
                    current["platforms"][p]["published"] = True
                    if not current["platforms"][p].get("publishedAt"):
                        current["platforms"][p]["publishedAt"] = now_str
                ws_meta.setdefault("episodes", {})[slug] = current
                _save_workspace_meta(ws_meta)
                summary = _summarize_episode(sp, ws_meta)
                self._send_json({"ok": True, "movedTo": moved_to, "summary": summary})
            except Exception as exc:
                self._send_error_json(f"标记已发布失败: {exc}", 500)
            return

        # 撤销已发布并移回 out/<slug>
        m_unpub = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/unpublish", path)
        if m_unpub:
            slug = m_unpub.group(1)
            sp, _ = _find_episode_script(slug)
            if not sp:
                self._send_error_json("剧集不存在", 404)
                return
            try:
                out_dir, _, _, _ = _resolve_out_dir(slug)
                moved_to: str | None = None
                dest = OUT_DIR / slug
                if out_dir.is_dir() and out_dir.resolve() != dest.resolve() and not dest.exists():
                    shutil.move(str(out_dir), str(dest))
                    moved_to = f"out/{slug}"

                ws_meta = _load_workspace_meta()
                current = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), False)
                for p in ("douyin", "wechat"):
                    current["platforms"][p]["published"] = False
                ws_meta.setdefault("episodes", {})[slug] = current
                _save_workspace_meta(ws_meta)
                summary = _summarize_episode(sp, ws_meta)
                self._send_json({"ok": True, "movedTo": moved_to, "summary": summary})
            except Exception as exc:
                self._send_error_json(f"撤销发布失败: {exc}", 500)
            return

        # 移入 out/归档/<slug>-归档
        m_arch = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/archive", path)
        if m_arch:
            slug = m_arch.group(1)
            sp, _ = _find_episode_script(slug)
            if not sp:
                self._send_error_json("剧集不存在", 404)
                return
            try:
                out_dir, _, _, _ = _resolve_out_dir(slug)
                moved_to: str | None = None
                if out_dir.is_dir():
                    ARCHIVED_ROOT.mkdir(parents=True, exist_ok=True)
                    dest = ARCHIVED_ROOT / f"{slug}-归档"
                    if out_dir.resolve() != dest.resolve() and not dest.exists():
                        shutil.move(str(out_dir), str(dest))
                        moved_to = f"out/归档/{dest.name}"
                ws_meta = _load_workspace_meta()
                summary = _summarize_episode(sp, ws_meta)
                self._send_json({"ok": True, "movedTo": moved_to, "summary": summary})
            except Exception as exc:
                self._send_error_json(f"归档失败: {exc}", 500)
            return

        # 0.1秒重建发布文案
        m_pub = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/publish-info", path)
        if m_pub:
            slug = m_pub.group(1)
            sp, pipeline = _find_episode_script(slug)
            if not sp:
                self._send_error_json("剧集不存在", 404)
                return
            try:
                ep = json.loads(sp.read_text(encoding="utf-8"))
                out_dir, _, _, _ = _resolve_out_dir(slug)
                out_dir.mkdir(parents=True, exist_ok=True)
                if pipeline == "y2d":
                    subprocess.run(
                        [Y2D_PYTHON, str(ROOT_DIR / "scripts" / "y2d" / "pipeline.py"), "package", "--script", str(sp), "--publish-only"],
                        check=True,
                        cwd=str(ROOT_DIR),
                    )
                    pub_path = out_dir / "douyin_publish_info.txt"
                    text = pub_path.read_text(encoding="utf-8") if pub_path.is_file() else ""
                else:
                    pub_path = kp.write_douyin_publish_info(ep, out_dir)
                    text = pub_path.read_text(encoding="utf-8")
                self._send_json({
                    "ok": True,
                    "publishInfoText": text,
                    "publishCopy": _build_structured_publish_copy(ep, pipeline=pipeline),
                    "outDirName": out_dir.name,
                })
            except Exception as exc:
                self._send_error_json(f"生成发布文案失败: {exc}", 500)
            return

        # 启动单期渲染任务（自动路由 remotion 与 y2d 两条产线）
        if path == "/api/tasks/render":
            try:
                body = self._read_json_body()
                slug = str(body.get("slug") or "").strip()
                sp, pipeline = _find_episode_script(slug)
                if not sp:
                    self._send_error_json(f"找不到剧集 {slug}", 404)
                    return
                if pipeline == "y2d":
                    y2d_entry = str(ROOT_DIR / "scripts" / "y2d" / "pipeline.py")
                    if body.get("checkOnly"):
                        cmd = [Y2D_PYTHON, y2d_entry, "check", "--script", str(sp)]
                        label = f"合规质检(y2d) · {slug}"
                    elif body.get("coversOnly"):
                        cmd = [Y2D_PYTHON, y2d_entry, "package", "--script", str(sp), "--covers-only"]
                        label = f"重出四尺寸封面(y2d) · {slug}"
                    else:
                        cmd = [Y2D_PYTHON, y2d_entry, "run", "--script", str(sp), "--clean-temp"]
                        label = f"海外复刻全流程(y2d) · {slug}"
                    rec = _start_task("render", slug, label, cmd)
                else:
                    cmd = [sys.executable, str(ROOT_DIR / "scripts" / "pipeline.py"), "render", str(sp)]
                    if body.get("forceTts"):
                        cmd.append("--force-tts")
                    if body.get("bgm"):
                        cmd.extend(["--bgm", str(body["bgm"])])
                    if body.get("theme"):
                        cmd.extend(["--theme", str(body["theme"])])
                    rec = _start_task("render", slug, f"渲染成片 · {slug}", cmd)
                self._send_json({"ok": True, "task": rec.to_dict()})
            except RuntimeError as exc:
                self._send_error_json(str(exc), 409)
            except Exception as exc:
                self._send_error_json(f"启动渲染失败: {exc}", 500)
            return

        # 3秒极速单独重渲封面（支持 remotion 单封面 与 y2d 四尺寸封面）
        if path == "/api/tasks/cover":
            try:
                body = self._read_json_body()
                slug = str(body.get("slug") or "").strip()
                sp, pipeline = _find_episode_script(slug)
                if not sp:
                    self._send_error_json(f"找不到剧集 {slug}", 404)
                    return
                out_dir, _, _, _ = _resolve_out_dir(slug)
                out_dir.mkdir(parents=True, exist_ok=True)
                if pipeline == "y2d":
                    cmd = [Y2D_PYTHON, str(ROOT_DIR / "scripts" / "y2d" / "pipeline.py"), "package", "--script", str(sp), "--covers-only"]
                    rec = _start_task("cover", slug, f"重出四尺寸封面(y2d) · {slug}", cmd)
                else:
                    cmd = [sys.executable, str(ROOT_DIR / "scripts" / "pipeline.py"), "cover", str(sp), "--out", str(out_dir)]
                    rec = _start_task("cover", slug, f"极速重渲封面 · {slug}", cmd)
                self._send_json({"ok": True, "task": rec.to_dict()})
            except Exception as exc:
                self._send_error_json(f"启动封面渲染失败: {exc}", 500)
            return

        # 2秒无损替换 BGM
        if path == "/api/tasks/swap-bgm":
            try:
                body = self._read_json_body()
                slug = str(body.get("slug") or "").strip()
                bgm = str(body.get("bgm") or "random").strip()
                volume = float(body.get("volume") if body.get("volume") is not None else 0.24)
                sync_script = bool(body.get("syncScript", True))

                out_dir, _, _, _ = _resolve_out_dir(slug)
                final_mp4 = out_dir / f"{slug}_final.mp4"
                if not final_mp4.is_file():
                    self._send_error_json(f"未找到成片 {final_mp4.name}，请先渲染一次视频", 404)
                    return

                if sync_script and bgm != "random":
                    sp = EPISODES_DIR / slug / "script.json"
                    if sp.is_file():
                        ep = json.loads(sp.read_text(encoding="utf-8"))
                        ep["bgm"] = bgm
                        ep["bgmVolume"] = volume
                        _atomic_write_json(sp, ep)

                cmd = [
                    sys.executable,
                    str(ROOT_DIR / "scripts" / "pipeline.py"),
                    "swap-bgm",
                    str(final_mp4),
                    bgm,
                    "--volume",
                    str(volume),
                ]
                rec = _start_task("swap-bgm", slug, f"极速换 BGM · {slug} → {bgm}", cmd)
                self._send_json({"ok": True, "task": rec.to_dict()})
            except Exception as exc:
                self._send_error_json(f"换 BGM 失败: {exc}", 500)
            return

        # 批量增量渲染
        if path == "/api/tasks/batch-render":
            try:
                body = self._read_json_body()
                cmd = [sys.executable, str(ROOT_DIR / "scripts" / "pipeline.py"), "batch-render"]
                slugs = body.get("slugs") or []
                for s in slugs:
                    sp = EPISODES_DIR / str(s) / "script.json"
                    if sp.is_file():
                        cmd.append(str(sp))
                if body.get("force"):
                    cmd.append("--force")
                if body.get("forceTts"):
                    cmd.append("--force-tts")
                label = f"批量渲染 ({len(slugs)} 期)" if slugs else "批量增量渲染全部剧集"
                rec = _start_task("batch-render", "batch", label, cmd)
                self._send_json({"ok": True, "task": rec.to_dict()})
            except RuntimeError as exc:
                self._send_error_json(str(exc), 409)
            except Exception as exc:
                self._send_error_json(f"启动批量渲染失败: {exc}", 500)
            return

        # 启动 Remotion Studio
        if path == "/api/tasks/studio":
            try:
                with _TASK_LOCK:
                    for tid in reversed(TASK_ORDER):
                        if TASKS[tid].kind == "studio" and TASKS[tid].status == "running":
                            self._send_json({"ok": True, "task": TASKS[tid].to_dict(), "url": "http://localhost:3000"})
                            return
                rec = _start_task("studio", "studio", "Remotion Studio 预览服务", ["npm", "run", "studio"])
                self._send_json({"ok": True, "task": rec.to_dict(), "url": "http://localhost:3000"})
            except Exception as exc:
                self._send_error_json(f"启动 Remotion Studio 失败: {exc}", 500)
            return

        # 一键稀疏克隆拉取 GitHub 仓库官方 Demo 视频与高清截图
        m_gh = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/fetch-github-assets", path)
        if m_gh:
            slug = m_gh.group(1)
            sp, _ = _find_episode_script(slug)
            if not sp:
                self._send_error_json(f"找不到剧集 {slug}", 404)
                return
            try:
                body = self._read_json_body()
                repo_url = str(body.get("repoUrl") or "").strip()
                if not re.match(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?$", repo_url):
                    self._send_error_json("请输入标准 GitHub 仓库地址，例如 https://github.com/owner/repo", 400)
                    return
                cmd = [
                    sys.executable,
                    str(ROOT_DIR / "scripts" / "fetch_github_assets.py"),
                    "--repo",
                    repo_url,
                    "--slug",
                    slug,
                ]
                rec = _start_task("fetch-assets", slug, f"拉取 GitHub 素材 · {slug}", cmd)
                self._send_json({"ok": True, "task": rec.to_dict()}, status=202)
            except Exception as exc:
                self._send_error_json(f"启动素材拉取失败: {exc}", 500)
            return

        # 批量导入复盘指标（供双平台复盘页粘贴表格/CSV 一键回填）
        if path == "/api/metrics/batch":
            try:
                body = self._read_json_body()
                platform = str(body.get("platform") or "douyin").strip().lower()
                if platform not in ("douyin", "wechat"):
                    self._send_error_json("platform 必须是 douyin 或 wechat", 400)
                    return
                rows = body.get("rows") or []
                if not isinstance(rows, list) or not rows:
                    self._send_error_json("rows 不能为空", 400)
                    return
                metric_fields = ("views", "completionRate", "fiveSecRate", "twoSecBounce", "likes", "shares", "comments")

                def _mutate_batch(ws_meta: dict[str, Any]) -> list[str]:
                    updated: list[str] = []
                    for row in rows:
                        if not isinstance(row, dict):
                            continue
                        slug = str(row.get("slug") or "").strip()
                        if not slug:
                            continue
                        sp, pipeline = _find_episode_script(slug)
                        if not sp:
                            continue
                        _, is_pub, _, _ = _resolve_out_dir(slug)
                        target_plats = ["douyin", "wechat"] if pipeline == "y2d" else [platform]
                        cur = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), is_pub, target_plats)
                        changed = False
                        for field_name in metric_fields:
                            val = row.get(field_name)
                            if val is not None and val != "":
                                try:
                                    cur["metrics"][platform][field_name] = float(val) if field_name in ("completionRate", "fiveSecRate", "twoSecBounce") else int(float(val))
                                    changed = True
                                except (TypeError, ValueError):
                                    pass
                        if changed:
                            ws_meta.setdefault("episodes", {})[slug] = cur
                            updated.append(slug)
                    return updated

                _, updated_slugs = _update_workspace_meta(_mutate_batch)
                self._send_json({"ok": True, "updatedCount": len(updated_slugs), "updatedSlugs": updated_slugs})
            except Exception as exc:
                self._send_error_json(f"批量导入复盘数据失败: {exc}", 400)
            return

        # y2d 一鱼两吃：从 16:9 终版截取 9:16 抖音高潮引流短切
        if path == "/api/tasks/y2d-clip":
            try:
                body = self._read_json_body()
                slug = str(body.get("slug") or "").strip()
                sp, pipeline = _find_episode_script(slug)
                if not sp or pipeline != "y2d":
                    self._send_error_json(f"剧集 {slug} 不是 y2d 海外复刻产线", 400)
                    return
                out_dir, _, _, _ = _resolve_out_dir(slug)
                final_mp4 = out_dir / f"{slug}_final.mp4"
                if not final_mp4.is_file() and out_dir.is_dir():
                    cands = sorted(out_dir.glob("*_final.mp4"))
                    if cands:
                        final_mp4 = cands[0]
                if not final_mp4.is_file():
                    self._send_error_json("未找到 16:9 终版成片，请先完成全流程渲染", 404)
                    return
                start_s = float(body.get("start"))
                end_s = float(body.get("end"))
                line1 = str(body.get("line1") or "").strip()
                line2 = str(body.get("line2") or "").strip()
                if end_s <= start_s or not line1 or not line2:
                    self._send_error_json("请填写有效的起止秒数（end > start）及两行竖屏钩子标题", 400)
                    return
                cmd = [
                    Y2D_PYTHON,
                    str(ROOT_DIR / "scripts" / "y2d" / "pipeline.py"),
                    "clip",
                    "--video", str(final_mp4),
                    "--start", str(start_s),
                    "--end", str(end_s),
                    "--line1", line1,
                    "--line2", line2,
                ]
                if body.get("tag"):
                    cmd.extend(["--tag", str(body["tag"]).strip()])
                if body.get("cta"):
                    cmd.extend(["--cta", str(body["cta"]).strip()])
                rec = _start_task("y2d-clip", slug, f"9:16 高潮短切(y2d) · {slug}", cmd)
                self._send_json({"ok": True, "task": rec.to_dict()}, status=202)
            except Exception as exc:
                self._send_error_json(f"启动 9:16 短切失败: {exc}", 400)
            return

        # 清理 y2d 中间大文件（保留成片、封面、字幕与发布文案）
        m_clean = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/clean-temp", path)
        if m_clean:
            slug = m_clean.group(1)
            sp, pipeline = _find_episode_script(slug)
            if not sp or pipeline != "y2d":
                self._send_error_json("当前清理入口仅用于 y2d 海外复刻剧集（Remotion 干声母版用于 2 秒换 BGM）", 400)
                return
            try:
                cmd = [Y2D_PYTHON, str(ROOT_DIR / "scripts" / "y2d" / "pipeline.py"), "clean", "--ep", slug]
                rec = _start_task("clean", slug, f"清理中间产物(y2d) · {slug}", cmd)
                self._send_json({"ok": True, "task": rec.to_dict()}, status=202)
            except Exception as exc:
                self._send_error_json(f"清理失败: {exc}", 500)
            return

        # 抖音 CLI 扫码登录：发起 / 完成 / 退出
        if path == "/api/douyin/auth/login-begin":
            try:
                body = self._read_json_body() if int(self.headers.get("Content-Length") or "0") > 0 else {}
                cli_args = ["auth", "login", "--begin"]
                if body.get("force"):
                    cli_args.append("--force")
                rc, parsed, stderr = _run_douyin_cli_json(cli_args, timeout=45)
                data = parsed.get("data") if isinstance(parsed.get("data"), dict) else {}
                qr_raw = str(data.get("qr_image_path") or "").strip()
                has_qr = False
                if qr_raw and Path(qr_raw).is_file():
                    with _DOUYIN_QR_LOCK:
                        global _DOUYIN_QR_PATH
                        _DOUYIN_QR_PATH = Path(qr_raw).resolve()
                    has_qr = True
                status_str = str(data.get("status") or ("success" if parsed.get("ok") else "error"))
                err_msg = ""
                if not parsed.get("ok"):
                    err_obj = parsed.get("error")
                    err_msg = err_obj.get("message", "") if isinstance(err_obj, dict) else (stderr or "发起扫码失败")
                self._send_json({
                    "ok": bool(rc == 0 and parsed.get("ok")),
                    "status": status_str,
                    "hasQr": has_qr,
                    "qrUrl": f"/api/douyin/auth/qr?v={int(time.time() * 1000)}" if has_qr else None,
                    "expiresAt": str(data.get("expires_at") or ""),
                    "verificationUrl": str(data.get("verification_url") or ""),
                    "retryAfterSeconds": int(data.get("retry_after_seconds") or 3),
                    "error": err_msg,
                })
            except Exception as exc:
                self._send_error_json(f"发起抖音扫码登录失败: {exc}", 500)
            return

        if path == "/api/douyin/auth/login-complete":
            try:
                rc, parsed, stderr = _run_douyin_cli_json(["auth", "login", "--complete"], timeout=45)
                data = parsed.get("data") if isinstance(parsed.get("data"), dict) else {}
                status_str = str(data.get("status") or ("success" if parsed.get("ok") else "error"))
                if status_str == "success":
                    with _DOUYIN_QR_LOCK:
                        _DOUYIN_QR_PATH = None
                err_obj = parsed.get("error")
                err_msg = err_obj.get("message", "") if isinstance(err_obj, dict) else (stderr if rc != 0 else "")
                self._send_json({
                    "ok": bool(rc == 0 and parsed.get("ok")),
                    "status": status_str,
                    "loggedIn": status_str == "success",
                    "error": err_msg,
                })
            except Exception as exc:
                self._send_error_json(f"核对抖音登录状态失败: {exc}", 500)
            return

        if path == "/api/douyin/auth/logout":
            try:
                rc, parsed, stderr = _run_douyin_cli_json(["auth", "logout"], timeout=20)
                with _DOUYIN_QR_LOCK:
                    _DOUYIN_QR_PATH = None
                self._send_json({"ok": bool(rc == 0 and parsed.get("ok")), "error": stderr if rc != 0 else ""})
            except Exception as exc:
                self._send_error_json(f"退出抖音登录失败: {exc}", 500)
            return

        # 通过 douyin-open-cli 上传并投稿当前剧集到抖音
        m_dy_pub = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/douyin-publish", path)
        if m_dy_pub:
            slug = m_dy_pub.group(1)
            sp, pipeline = _find_episode_script(slug)
            if not sp:
                self._send_error_json(f"找不到剧集 {slug}", 404)
                return
            try:
                body = self._read_json_body()
                out_dir, _, _, _ = _resolve_out_dir(slug)
                final_mp4 = out_dir / f"{slug}_final.mp4"
                if not final_mp4.is_file() and pipeline == "y2d" and out_dir.is_dir():
                    cands = sorted(out_dir.glob("*_final.mp4")) or sorted(out_dir.glob("*.mp4"))
                    if cands:
                        final_mp4 = cands[0]
                if not final_mp4.is_file():
                    self._send_error_json("未找到已渲染成片 _final.mp4，请先渲染成片", 404)
                    return

                text = str(body.get("text") or "")
                if not text.strip():
                    self._send_error_json("投稿文案不能为空", 400)
                    return
                if len(text) > 1000:
                    self._send_error_json(f"投稿文案共 {len(text)} 字，超出抖音 1000 字上限", 400)
                    return

                use_cover = bool(body.get("useCover", True))
                cover_path: Path | None = None
                if use_cover:
                    if pipeline == "y2d":
                        c_primary, _ = _resolve_y2d_covers(out_dir, slug)
                        cover_path = c_primary
                    else:
                        cand_cov = out_dir / f"{slug}_cover.jpeg"
                        if cand_cov.is_file():
                            cover_path = cand_cov

                private_status = int(body.get("privateStatus", 0))
                if private_status not in (0, 1, 2):
                    private_status = 0
                comment_text = str(body.get("comment") or "").strip()
                auto_archive = bool(body.get("autoArchive", True))
                dry_run = bool(body.get("dryRun", False))

                # 写入 UTF-8 临时文件避免命令行参数转义问题（保留 #标签 末尾空格）
                tmp_dir = Path(tempfile.gettempdir()) / "kepu_douyin_publish"
                tmp_dir.mkdir(parents=True, exist_ok=True)
                stamp = uuid.uuid4().hex[:8]
                text_file = tmp_dir / f"{slug}_{stamp}_text.txt"
                text_file.write_text(text, encoding="utf-8")

                cmd = [
                    Y2D_PYTHON,
                    str(ROOT_DIR / "scripts" / "douyin_cli_publish.py"),
                    "--slug", slug,
                    "--video", str(final_mp4),
                    "--text-file", str(text_file),
                    "--private-status", str(private_status),
                ]
                if cover_path and cover_path.is_file():
                    cmd.extend(["--cover", str(cover_path)])
                if comment_text:
                    comment_file = tmp_dir / f"{slug}_{stamp}_comment.txt"
                    comment_file.write_text(comment_text, encoding="utf-8")
                    cmd.extend(["--comment-file", str(comment_file)])
                if auto_archive:
                    cmd.append("--auto-archive")
                if dry_run:
                    cmd.append("--dry-run")

                label = f"{'抖音CLI预演' if dry_run else '抖音CLI投稿'} · {slug}"
                rec = _start_task("douyin-publish", slug, label, cmd)
                self._send_json({"ok": True, "task": rec.to_dict()}, status=202)
            except RuntimeError as exc:
                self._send_error_json(str(exc), 409)
            except Exception as exc:
                self._send_error_json(f"启动抖音 CLI 投稿失败: {exc}", 500)
            return

        # 取消任务
        m_cancel = re.fullmatch(r"/api/tasks/([a-zA-Z0-9_-]+)/cancel", path)
        if m_cancel:
            tid = m_cancel.group(1)
            ok = _cancel_task(tid)
            self._send_json({"ok": ok})
            return

        self._send_error_json("未知 POST 路由", 404)


def run_server() -> None:
    host = os.environ.get("WORKBENCH_HOST", "127.0.0.1")
    port = int(os.environ.get("WORKBENCH_PORT") or os.environ.get("PORT") or "4173")
    server = ThreadingHTTPServer((host, port), WorkbenchHandler)
    print(f"🚀 AI风向标 · 创作工作台已启动: http://{host}:{port}", flush=True)
    print(f"   工作区目录: {ROOT_DIR}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 创作工作台已停止", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()
