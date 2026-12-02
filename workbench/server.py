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
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
WORKBENCH_DIR = Path(__file__).resolve().parent
DIST_DIR = WORKBENCH_DIR / "dist"
EPISODES_DIR = ROOT_DIR / "episodes"
OUT_DIR = ROOT_DIR / "out"
PUBLIC_DIR = ROOT_DIR / "public"
BGM_DIR = PUBLIC_DIR / "bgm"
IDEAS_FILE = EPISODES_DIR / "IDEAS.md"
META_FILE = EPISODES_DIR / "workspace_meta.json"

# 让 scripts/pipeline.py 与 trend_scout.py 可直接导入复用
sys.path.insert(0, str(ROOT_DIR / "scripts"))
import pipeline as kp  # noqa: E402
import trend_scout  # noqa: E402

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
    {"id": "video", "label": "动态视频 (video)", "desc": "全屏/画中画动态奇观镜头（高留存主力）"},
    {"id": "stickman", "label": "火柴人小剧场 (stickman)", "desc": "声画同步动作+气泡+道具（高留存主力）"},
    {"id": "diagram", "label": "高级 MG 架构对比 (diagram)", "desc": "Motion Canvas 风格毛玻璃节点+SVG能量光流（取代火柴人）"},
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

_META_LOCK = threading.Lock()
_TASK_LOCK = threading.Lock()


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _load_workspace_meta() -> dict[str, Any]:
    with _META_LOCK:
        if not META_FILE.exists():
            return {"version": 1, "episodes": {}, "customIdeas": []}
        try:
            data = json.loads(META_FILE.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return {"version": 1, "episodes": {}, "customIdeas": []}
            data.setdefault("version", 1)
            data.setdefault("episodes", {})
            data.setdefault("customIdeas", [])
            return data
        except Exception:
            return {"version": 1, "episodes": {}, "customIdeas": []}


def _save_workspace_meta(data: dict[str, Any]) -> None:
    with _META_LOCK:
        _atomic_write_json(META_FILE, data)


PUBLISHED_ROOT = OUT_DIR / "已发布"
ARCHIVED_ROOT = OUT_DIR / "归档"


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


def _resolve_out_dir(slug: str) -> tuple[Path, bool, bool, str]:
    """
    统一解析剧集输出目录，兼容 4 种状态：
    1. out/<slug>（待发布活跃目录）
    2. out/已发布/<slug>-已发布（标准已发布归档目录）
    3. out/<slug>-已发布（外层散落旧目录）
    4. out/归档/<slug>*（废弃/撞题归档目录）
    返回 (resolved_dir, is_published_dir, has_duplicate_dirs, bucket)
    bucket: 'pending' | 'published' | 'archived'
    """
    std_dir = OUT_DIR / slug
    nested_pub_dir = PUBLISHED_ROOT / f"{slug}-已发布"
    nested_pub_plain = PUBLISHED_ROOT / slug
    flat_pub_dir = OUT_DIR / f"{slug}-已发布"

    arch_match: Path | None = None
    if ARCHIVED_ROOT.is_dir():
        for cand in sorted(ARCHIVED_ROOT.iterdir()):
            if cand.is_dir() and (cand.name == slug or cand.name.startswith(f"{slug}-")):
                arch_match = cand
                break

    pub_candidates = [d for d in (nested_pub_dir, nested_pub_plain, flat_pub_dir) if d.is_dir()]
    std_exists = std_dir.is_dir()

    if std_exists and pub_candidates:
        pub_dir = pub_candidates[0]
        std_final = std_dir / f"{slug}_final.mp4"
        pub_final = pub_dir / f"{slug}_final.mp4"
        std_m = std_final.stat().st_mtime if std_final.exists() else std_dir.stat().st_mtime
        pub_m = pub_final.stat().st_mtime if pub_final.exists() else pub_dir.stat().st_mtime
        if std_m >= pub_m:
            return std_dir, True, True, "published"
        return pub_dir, True, True, "published"
    if pub_candidates:
        return pub_candidates[0], True, len(pub_candidates) > 1, "published"
    if arch_match is not None:
        return arch_match, False, False, "archived"
    return std_dir, False, False, "pending"


def _build_structured_publish_copy(ep: dict[str, Any]) -> dict[str, Any]:
    """构造前端一键复制所需的单平台结构化标题、正文、标签与置顶首评（严格无方案 B）。"""
    title = str(ep.get("title") or "").strip()
    topic = str(ep.get("topic") or title).strip()
    short_title = kp._truncate_text(str(ep.get("shortTitle") or title).strip(), 16)
    douyin_title = kp._truncate_text(title, 30)
    tags = kp._infer_tags(ep)[:5]
    tags_line = " ".join(f"#{t}" for t in tags)
    pin_question = str(ep.get("pinQuestion") or "").strip()
    if not pin_question:
        for sc in reversed(ep.get("scenes") or []):
            q = str((sc.get("visual") or {}).get("question") or "").strip()
            if q:
                pin_question = q
                break
    track = ep.get("contentTrack") or kp._detect_content_track(ep)
    primary_platform, target_platforms = _infer_platform_routing(track)
    douyin_desc = f"{topic}\n\n{tags_line}".strip()
    wechat_desc = f"{title}\n{topic}\n\n👍 涨知识了点个「推荐」，让更多朋友看到！\n💬 {pin_question}\n\n{tags_line}".strip()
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


def _organize_out_directories() -> dict[str, Any]:
    """一键整理 out/ 目录：将散落在外层的 *-已发布 移入 out/已发布/，误放的 *-待发布 移回 out/<slug>。"""
    PUBLISHED_ROOT.mkdir(parents=True, exist_ok=True)
    ARCHIVED_ROOT.mkdir(parents=True, exist_ok=True)
    moved: list[dict[str, str]] = []
    skipped: list[str] = []

    for d in sorted(OUT_DIR.iterdir()):
        if not d.is_dir() or d.name in ("已发布", "归档"):
            continue
        if d.name.endswith("-已发布"):
            target = PUBLISHED_ROOT / d.name
            if not target.exists():
                shutil.move(str(d), str(target))
                moved.append({"from": f"out/{d.name}", "to": f"out/已发布/{target.name}"})
            else:
                skipped.append(f"out/{d.name}（目标已存在）")
        elif d.name.endswith("-归档") or d.name.endswith("-撞题归档"):
            target = ARCHIVED_ROOT / d.name
            if not target.exists():
                shutil.move(str(d), str(target))
                moved.append({"from": f"out/{d.name}", "to": f"out/归档/{target.name}"})
            else:
                skipped.append(f"out/{d.name}（目标已存在）")

    for d in sorted(PUBLISHED_ROOT.iterdir()):
        if not d.is_dir():
            continue
        if d.name.endswith("-待发布"):
            clean_slug = d.name[:-4]
            target = OUT_DIR / clean_slug
            if not target.exists():
                shutil.move(str(d), str(target))
                moved.append({"from": f"out/已发布/{d.name}", "to": f"out/{target.name}"})
            else:
                skipped.append(f"out/已发布/{d.name}（目标已存在）")

    return {"moved": moved, "skipped": skipped, "movedCount": len(moved)}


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
            prompt = str(vc.get("placeholderPrompt") or "").strip()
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


def _get_render_info(slug: str, script_path: Path) -> tuple[dict[str, Any], bool, str]:
    out_dir, is_legacy_pub, has_dup, out_bucket = _resolve_out_dir(slug)
    final_mp4 = out_dir / f"{slug}_final.mp4"
    dry_mp4 = out_dir / f"{slug}_dry.mp4"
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
    }
    return info, is_legacy_pub, out_bucket


def _summarize_episode(script_path: Path, ws_meta: dict[str, Any]) -> dict[str, Any]:
    slug = script_path.parent.name
    try:
        ep = json.loads(script_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "slug": slug,
            "dirSlug": slug,
            "title": f"[JSON 解析失败] {slug}",
            "shortTitle": "",
            "topic": str(exc),
            "theme": "dark_yellow",
            "bgm": "tech_pulse",
            "bgmVolume": 0.24,
            "voice": "zh-CN-YunxiNeural",
            "rate": "+20%",
            "contentTrack": "ai_frontier",
            "contentFormat": "short",
            "primaryPlatform": "douyin",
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

    errs, warns = kp.validate_script(script_path)
    val_status = "error" if errs else ("warn" if warns else "ok")
    total_chars, est_sec = _estimate_duration_sec(ep)
    assets = _scan_episode_assets(slug, ep)
    track = ep.get("contentTrack") or kp._detect_content_track(ep)
    primary_platform, target_platforms = _infer_platform_routing(track)
    render_info, is_legacy_pub, _ = _get_render_info(slug, script_path)
    meta = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), is_legacy_pub, target_platforms)

    return {
        "slug": ep.get("slug") or slug,
        "dirSlug": slug,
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

@dataclass
class TaskRecord:
    id: str
    kind: str  # render | swap-bgm | batch-render | studio
    slug: str
    label: str
    cmd: list[str]
    status: str = "running"  # running | done | error | cancelled
    startedAt: int = field(default_factory=lambda: int(time.time() * 1000))
    finishedAt: int | None = None
    exitCode: int | None = None
    logs: list[str] = field(default_factory=list)
    proc: subprocess.Popen | None = field(default=None, repr=False)

    def to_dict(self, since: int = 0) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "slug": self.slug,
            "label": self.label,
            "status": self.status,
            "startedAt": self.startedAt,
            "finishedAt": self.finishedAt,
            "exitCode": self.exitCode,
            "totalLogs": len(self.logs),
            "logs": self.logs[since:],
        }


TASKS: dict[str, TaskRecord] = {}
TASK_ORDER: list[str] = []


def _has_running_heavy_task() -> TaskRecord | None:
    with _TASK_LOCK:
        for tid in reversed(TASK_ORDER):
            t = TASKS[tid]
            if t.status == "running" and t.kind in ("render", "batch-render"):
                return t
    return None


def _start_task(kind: str, slug: str, label: str, cmd: list[str]) -> TaskRecord:
    if kind in ("render", "batch-render"):
        running = _has_running_heavy_task()
        if running:
            raise RuntimeError(f"当前已有渲染任务正在执行：{running.label}，请等待完成或先取消。")

    tid = uuid.uuid4().hex[:10]
    rec = TaskRecord(id=tid, kind=kind, slug=slug, label=label, cmd=cmd)
    with _TASK_LOCK:
        TASKS[tid] = rec
        TASK_ORDER.append(tid)
        if len(TASK_ORDER) > 30:
            old = TASK_ORDER.pop(0)
            if TASKS[old].status != "running":
                TASKS.pop(old, None)

    def _runner() -> None:
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        try:
            rec.logs.append(f"$ {' '.join(cmd)}")
            proc = subprocess.Popen(
                cmd,
                cwd=str(ROOT_DIR),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                env=env,
                start_new_session=True,
            )
            rec.proc = proc
            assert proc.stdout is not None
            for line in proc.stdout:
                rec.logs.append(line.rstrip("\n"))
                if len(rec.logs) > 2000:
                    rec.logs = rec.logs[-1500:]
            rc = proc.wait()
            rec.exitCode = rc
            if rec.status == "running":
                rec.status = "done" if rc == 0 else "error"
        except Exception as exc:
            rec.logs.append(f"❌ 执行异常: {exc}")
            rec.status = "error"
            rec.exitCode = -1
        finally:
            rec.finishedAt = int(time.time() * 1000)

    threading.Thread(target=_runner, daemon=True).start()
    return rec


def _cancel_task(tid: str) -> bool:
    with _TASK_LOCK:
        rec = TASKS.get(tid)
        if not rec or rec.status != "running":
            return False
        rec.status = "cancelled"
        rec.logs.append("🛑 用户已手动取消任务")
        proc = rec.proc
    if proc and proc.poll() is None:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except Exception:
            try:
                proc.terminate()
            except Exception:
                pass
    return True


def _build_starter_script(slug: str, title: str, topic: str, content_track: str, content_format: str, short_title: str) -> dict[str, Any]:
    st = short_title.strip() if short_title else title[:14]
    return {
        "slug": slug,
        "title": title,
        "shortTitle": st,
        "coverTitle": [title[:6] or "核心悬念", title[6:13] or "反常识真相", "99%的人想错了"],
        "topic": topic or f"一分钟讲透 {title} 的底层原理",
        "tags": ["硬核科普", "涨知识", "科学原理", "冷知识"],
        "pinQuestion": f"如果是你遇到「{st}」，你会怎么选？评论区聊聊！",
        "contentTrack": content_track or "extreme_science",
        "contentFormat": content_format or "short",
        "accountName": "AI风向标",
        "accountTag": "AI TRENDS",
        "theme": "dark_yellow",
        "voice": "zh-CN-YunxiNeural",
        "rate": "+21%",
        "bgm": "suspense_reveal",
        "bgmVolume": 0.28,
        "fps": 30,
        "width": 1080,
        "height": 1920,
        "scenes": [
            {
                "id": "scene-1-video-hook",
                "type": "video",
                "narration": f"你绝对想不到！关于{st}，其实99%的人都被常识骗了，真实结果比你想象的离奇十倍！",
                "visual": {
                    "kicker": "反常识真相",
                    "emphasis": ["99%的人", "真实结果"],
                    "redWords": ["被常识骗了", "离奇十倍"],
                    "video": {
                        "src": f"episodes/{slug}/clips/clip1_hook.mp4",
                        "placeholderPrompt": f"Veo 3 Fast 9:16 镜头 #1：围绕「{title}」的高冲击开场奇观画面，电影级光影，竖屏构图",
                        "layout": "fullscreen",
                        "badge": "⚡ 高能开场",
                        "muted": True,
                    },
                    "lines": [
                        {"text": "99%的人都想错了！", "tone": "yellow", "at": "99%的人"},
                        {"text": "真实结果离奇十倍", "tone": "red", "at": "离奇十倍"},
                    ],
                },
            },
            {
                "id": "scene-2-stickman-myth",
                "type": "stickman",
                "narration": "很多人第一反应以为结果很简单，但真正决定走向的，其实是藏在背后的物理机制。",
                "visual": {
                    "kicker": "打脸误区",
                    "title": "为什么直觉会骗你？",
                    "titleAt": "第一反应",
                    "emphasis": ["物理机制"],
                    "redWords": ["第一反应"],
                    "stickman": {
                        "hostLabel": "科普君",
                        "guestLabel": "好奇路人",
                        "stageTag": "真相拆解",
                        "beats": [
                            {
                                "at": "很多人",
                                "speaker": "guest",
                                "pose": "think",
                                "face": "think",
                                "bubble": "这事不是一眼就能猜到结果吗？",
                                "prop": "card",
                                "propEmoji": "🤔",
                                "propTitle": "常见直觉误区",
                                "propText": "把日常经验直接套用到极端条件",
                            },
                            {
                                "at": "物理机制",
                                "speaker": "host",
                                "pose": "point",
                                "face": "smug",
                                "bubble": "错！极端条件下的底层规律完全反着来！",
                                "prop": "lightbulb",
                                "propEmoji": "💡",
                                "propTitle": "核心底层原理",
                                "propText": "在这里补充最硬核的一句话解释",
                            },
                        ],
                    },
                },
            },
            {
                "id": "scene-3-bignumber",
                "type": "bignumber",
                "narration": "真实数据一出来更吓人，差距直接拉开了整整 100 倍，完全超出人类感官极限。",
                "visual": {
                    "kicker": "硬核数据",
                    "emphasis": ["100 倍"],
                    "redWords": ["感官极限"],
                    "number": {"value": 100, "suffix": "x", "label": "核心量化指标对比", "at": "100 倍"},
                    "caption": {"text": "请替换为本选题的真实爆点数据", "at": "感官极限"},
                },
            },
            {
                "id": "scene-4-outro",
                "type": "outro",
                "narration": "如果给你一次亲身体验的机会，你敢不敢试？转给胆子最大的朋友测测！",
                "visual": {
                    "kicker": "互动投票",
                    "question": "给你一次亲身体验的机会，你敢不敢试？",
                    "cta": "转给朋友测测 · 关注 AI风向标",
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
            script_paths = sorted(EPISODES_DIR.glob("*/script.json"))
            episodes = [_summarize_episode(sp, ws_meta) for sp in script_paths]
            existing_slugs = {e["dirSlug"] for e in episodes}
            ideas = _parse_ideas(existing_slugs, ws_meta)
            with _TASK_LOCK:
                tasks = [TASKS[tid].to_dict(since=max(0, len(TASKS[tid].logs) - 5)) for tid in reversed(TASK_ORDER)]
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
            sp = EPISODES_DIR / slug / "script.json"
            if not sp.is_file():
                self._send_error_json(f"找不到剧集 {slug}", 404)
                return
            ws_meta = _load_workspace_meta()
            summary = _summarize_episode(sp, ws_meta)
            script_data = json.loads(sp.read_text(encoding="utf-8"))
            out_dir, _, _, _ = _resolve_out_dir(slug)
            pub_file = out_dir / "douyin_publish_info.txt"
            pub_text = pub_file.read_text(encoding="utf-8") if pub_file.is_file() else ""

            scene_timings: dict[str, float] = {}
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
                "publishCopy": _build_structured_publish_copy(script_data),
                "sceneTimings": scene_timings,
            })
            return

        if path == "/api/tasks":
            with _TASK_LOCK:
                tasks = [TASKS[tid].to_dict(since=max(0, len(TASKS[tid].logs) - 20)) for tid in reversed(TASK_ORDER)]
            self._send_json({"tasks": tasks})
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
            sp = EPISODES_DIR / slug / "script.json"
            if not sp.is_file():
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
                ws_meta = _load_workspace_meta()
                sp_meta = EPISODES_DIR / slug / "script.json"
                ep_track = "ai_frontier"
                if sp_meta.is_file():
                    try:
                        ep_obj = json.loads(sp_meta.read_text(encoding="utf-8"))
                        ep_track = ep_obj.get("contentTrack") or kp._detect_content_track(ep_obj)
                    except Exception:
                        pass
                _, target_platforms = _infer_platform_routing(ep_track)
                _, is_legacy_pub, _, _ = _resolve_out_dir(slug)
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
                _save_workspace_meta(ws_meta)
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

        # 实时预检草稿 script.json（无需先保存）
        m_val = re.fullmatch(r"/api/episodes/([a-zA-Z0-9_-]+)/validate", path)
        if m_val:
            slug = m_val.group(1)
            try:
                body = self._read_json_body()
                script_data = body.get("script") if isinstance(body, dict) and "script" in body else body
                with tempfile.TemporaryDirectory() as td:
                    tmp_ep_dir = Path(td) / slug
                    tmp_ep_dir.mkdir(parents=True, exist_ok=True)
                    tmp_sp = tmp_ep_dir / "script.json"
                    tmp_sp.write_text(json.dumps(script_data, ensure_ascii=False, indent=2), encoding="utf-8")
                    errs, warns = kp.validate_script(tmp_sp)
                status = "error" if errs else ("warn" if warns else "ok")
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
            sp = EPISODES_DIR / slug / "script.json"
            if not sp.is_file():
                self._send_error_json("剧集不存在", 404)
                return
            try:
                body = self._read_json_body()
                ep = json.loads(sp.read_text(encoding="utf-8"))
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
            sp = EPISODES_DIR / slug / "script.json"
            if not sp.is_file():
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
            sp = EPISODES_DIR / slug / "script.json"
            if not sp.is_file():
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
            sp = EPISODES_DIR / slug / "script.json"
            if not sp.is_file():
                self._send_error_json("剧集不存在", 404)
                return
            try:
                ep = json.loads(sp.read_text(encoding="utf-8"))
                out_dir, _, _, _ = _resolve_out_dir(slug)
                out_dir.mkdir(parents=True, exist_ok=True)
                pub_path = kp.write_douyin_publish_info(ep, out_dir)
                text = pub_path.read_text(encoding="utf-8")
                self._send_json({
                    "ok": True,
                    "publishInfoText": text,
                    "publishCopy": _build_structured_publish_copy(ep),
                    "outDirName": out_dir.name,
                })
            except Exception as exc:
                self._send_error_json(f"生成发布文案失败: {exc}", 500)
            return

        # 启动单期渲染任务
        if path == "/api/tasks/render":
            try:
                body = self._read_json_body()
                slug = str(body.get("slug") or "").strip()
                sp = EPISODES_DIR / slug / "script.json"
                if not sp.is_file():
                    self._send_error_json(f"找不到剧集 {slug}", 404)
                    return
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

        # 3秒极速单独重渲封面
        if path == "/api/tasks/cover":
            try:
                body = self._read_json_body()
                slug = str(body.get("slug") or "").strip()
                sp = EPISODES_DIR / slug / "script.json"
                if not sp.is_file():
                    self._send_error_json(f"找不到剧集 {slug}", 404)
                    return
                out_dir, _, _, _ = _resolve_out_dir(slug)
                out_dir.mkdir(parents=True, exist_ok=True)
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
