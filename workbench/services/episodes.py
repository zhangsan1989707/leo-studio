"""Episode discovery, metadata merging, asset scanning, caching, ideas, BGM catalog, and starter script builder."""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
WORKBENCH_DIR = Path(__file__).resolve().parent.parent
EPISODES_DIR = ROOT_DIR / "episodes"
OUT_DIR = ROOT_DIR / "out"
PUBLIC_DIR = ROOT_DIR / "public"
BGM_DIR = PUBLIC_DIR / "bgm"
IDEAS_FILE = EPISODES_DIR / "IDEAS.md"

if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))
if str(ROOT_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "scripts"))


class _LazyPipeline:
    """精确按路径懒加载 scripts/pipeline.py，避免启动时同步加载 numpy/edge_tts 且不受 sys.path 污染。"""
    _mod: Any = None

    def __getattr__(self, name: str) -> Any:
        if self._mod is None:
            import importlib.util
            p = ROOT_DIR / "scripts" / "pipeline.py"
            spec = importlib.util.spec_from_file_location("_kepu_root_pipeline", p)
            assert spec and spec.loader
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            self._mod = mod
        return getattr(self._mod, name)


kp = _LazyPipeline()
from services.storage import (  # noqa: E402
    ARCHIVED_ROOT,
    PUBLISHED_ROOT,
    resolve_out_dir as _resolve_out_dir,
)

Y2D_DIR = ROOT_DIR / "scripts" / "y2d"
if str(Y2D_DIR) not in sys.path:
    sys.path.insert(0, str(Y2D_DIR))
try:
    import douyin_compliance as y2d_compliance  # noqa: E402
except Exception:
    y2d_compliance = None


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
    {"id": "voicestudio:default", "name": "🎙️ 本地 VoiceStudio (默认克隆音色)"},
]


def get_available_voices() -> list[dict[str, str]]:
    """返回内置 Edge-TTS 音色 + 动态探测本地 VoiceStudio 克隆音色（0.4s 超时防卡顿）。"""
    voices = list(VOICES_INFO)
    seen = {v["id"] for v in voices}
    try:
        from core.tts import load_voicestudio_config
        vs_cfg = load_voicestudio_config()
        url = f"{vs_cfg['base_url'].rstrip('/')}/audio/voices"
        with urllib.request.urlopen(url, timeout=0.4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        raw_list = data.get("voices") if isinstance(data, dict) else (data if isinstance(data, list) else [])
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            if item.get("type") == "openai_alias":
                continue
            vid = str(item.get("id") or item.get("voice_id") or item.get("name") or "").strip()
            vname = str(item.get("name") or item.get("title") or vid).strip()
            if not vid:
                continue
            full_id = f"voicestudio:{vid}"
            if full_id not in seen:
                seen.add(full_id)
                voices.append({"id": full_id, "name": f"🎙️ 本地克隆 · {vname} ({vid})"})
    except Exception:
        pass
    return voices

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


def _first_y2d_title(items: Any) -> str:
    if isinstance(items, list) and items:
        first = items[0]
        if isinstance(first, dict):
            return str(first.get("text") or "").strip()
        return str(first or "").strip()
    if isinstance(items, str):
        return items.strip()
    return ""


def _build_structured_publish_copy(ep: dict[str, Any], pipeline: str = "remotion") -> dict[str, Any]:
    """构造前端一键复制所需的单平台结构化标题、正文、标签与置顶首评（严格无方案 B）。"""
    if pipeline == "y2d":
        pkg = ep.get("package") if isinstance(ep.get("package"), dict) else {}
        pub = pkg.get("publish") if isinstance(pkg.get("publish"), dict) else {}
        title = str(ep.get("title") or "").strip()
        raw_short = (
            _first_y2d_title(pub.get("wechat_short_titles"))
            or str(pkg.get("short_title") or pkg.get("wechat_short_title") or title).strip()
        )
        short_title = kp._truncate_text(raw_short, 16)
        raw_dy = (
            _first_y2d_title(pub.get("douyin_titles"))
            or str(pkg.get("douyin_title") or title).strip()
        )
        douyin_title = kp._truncate_text(raw_dy, 30)
        raw_tags = pub.get("hashtags") or pkg.get("tags") or ["硬核科普", "冷知识", "海外科普"]
        tags = [str(t).lstrip("#").strip() for t in raw_tags if str(t).strip()][:5]
        tags_line = "".join(f"#{t} " for t in tags)
        pin_question = str(pub.get("pin_comment") or pkg.get("pin_comment") or (ep.get("outro") or {}).get("text") or "").strip()
        dy_desc_raw = str(pub.get("douyin_desc") or pkg.get("description") or (ep.get("cold_open") or {}).get("text") or title).strip()
        wx_desc_raw = str(pub.get("wechat_desc") or "").strip()
        douyin_desc = f"{dy_desc_raw}\n\n{tags_line}" if tags_line else dy_desc_raw
        if wx_desc_raw:
            wechat_desc = f"{wx_desc_raw}\n\n{tags_line}" if tags_line else wx_desc_raw
        else:
            wechat_desc = f"{title}\n{dy_desc_raw}\n\n👍 涨知识了点个「推荐」，让更多朋友看到！\n💬 {pin_question}\n\n{tags_line}"
        return {
            "primaryPlatform": "wechat",
            "targetPlatforms": ["douyin", "wechat"],
            "douyinTitle": douyin_title,
            "douyinDesc": douyin_desc,
            "wechatShortTitle": short_title,
            "wechatDesc": wechat_desc,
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


def _resolve_remotion_cover(out_dir: Path, slug: str) -> Path:
    """解析封面文件路径：兼容自定义 png/webp/jpg/jpeg 封面与默认 _cover.jpeg，优先返回最新修改的封面。"""
    candidates = [
        out_dir / f"{slug}_cover_custom.png",
        out_dir / f"{slug}_cover_custom.webp",
        out_dir / f"{slug}_cover_custom.jpg",
        out_dir / f"{slug}_cover_custom.jpeg",
        out_dir / f"{slug}_cover.jpeg",
    ]
    existing = [p for p in candidates if p.is_file()]
    if existing:
        return max(existing, key=lambda p: p.stat().st_mtime_ns)
    return out_dir / f"{slug}_cover.jpeg"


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
        custom_cov = _resolve_remotion_cover(out_dir, slug)
        if custom_cov.is_file():
            extra_covers.insert(0, {
                "label": "自定义封面",
                "name": custom_cov.name,
                "url": f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(custom_cov.name)}?v={int(custom_cov.stat().st_mtime)}",
            })
            if cover_jpg is None or custom_cov.stat().st_mtime_ns >= cover_jpg.stat().st_mtime_ns:
                cover_jpg = custom_cov
        if cover_jpg is None:
            cover_jpg = out_dir / f"{slug}_cover.jpeg"
    else:
        cover_jpg = _resolve_remotion_cover(out_dir, slug)
        landscape_cov = out_dir / f"{slug}_cover_landscape.jpeg"
        if cover_jpg.is_file():
            extra_covers.append({
                "label": "9:16 竖屏封面",
                "name": cover_jpg.name,
                "url": f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(cover_jpg.name)}?v={int(cover_jpg.stat().st_mtime)}",
            })
        if landscape_cov.is_file():
            extra_covers.append({
                "label": "16:9 横屏封面",
                "name": landscape_cov.name,
                "url": f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(landscape_cov.name)}?v={int(landscape_cov.stat().st_mtime)}",
            })
    landscape_mp4 = out_dir / f"{slug}_landscape_final.mp4"
    has_landscape_final = landscape_mp4.is_file()
    landscape_mtime = landscape_mp4.stat().st_mtime if has_landscape_final else 0.0
    landscape_size_mb = round(landscape_mp4.stat().st_size / (1024 * 1024), 2) if has_landscape_final else 0.0
    landscape_cov_file = out_dir / f"{slug}_cover_landscape.jpeg"
    has_landscape_cover = landscape_cov_file.is_file()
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
        "landscapeSizeMb": landscape_size_mb,
        "hasLandscapeFinal": has_landscape_final,
        "hasLandscapeCover": has_landscape_cover,
        "finalMtime": int(final_mtime * 1000) if final_mtime else None,
        "scriptMtime": int(script_mtime * 1000) if script_mtime else None,
        "actualDurationSec": actual_duration,
        "isLegacyPublishedDir": is_legacy_pub,
        "hasDuplicateOutDirs": has_dup,
        "finalUrl": f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(final_mp4.name)}?v={int(final_mtime)}" if has_final else None,
        "landscapeFinalUrl": f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(landscape_mp4.name)}?v={int(landscape_mtime)}" if has_landscape_final else None,
        "coverUrl": f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(cover_jpg.name)}?v={int(cover_jpg.stat().st_mtime)}" if cover_jpg.is_file() else None,
        "landscapeCoverUrl": f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(landscape_cov_file.name)}?v={int(landscape_cov_file.stat().st_mtime)}" if has_landscape_cover else None,
        "extraCovers": extra_covers,
    }
    return info, is_legacy_pub, out_bucket


from services import cache_db as _cache_db  # noqa: E402

_SUMMARY_CACHE_LOCK = threading.Lock()
_SUMMARY_CACHE: dict[str, tuple[tuple[Any, ...], dict[str, Any]]] = {}


def _invalidate_summary_cache(slug: str | None = None) -> None:
    with _SUMMARY_CACHE_LOCK:
        if not slug:
            _SUMMARY_CACHE.clear()
        else:
            for k in [k for k in _SUMMARY_CACHE if f"/{slug}/" in k]:
                _SUMMARY_CACHE.pop(k, None)
    _cache_db.invalidate(slug)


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
    final_path = out_dir / f"{slug}_final.mp4"
    cover_path = _resolve_remotion_cover(out_dir, slug)
    try:
        final_mtime = final_path.stat().st_mtime_ns if final_path.is_file() else 0
    except OSError:
        final_mtime = 0
    try:
        cover_mtime = cover_path.stat().st_mtime_ns if cover_path.is_file() else 0
    except OSError:
        cover_mtime = 0
    meta_json = json.dumps(ws_meta.get("episodes", {}).get(slug) or {}, sort_keys=True, ensure_ascii=False)
    return (str(script_path), sp_mtime, tl_mtime, str(out_dir), out_mtime, final_mtime, cover_mtime, is_pub, has_dup, bucket, meta_json)


def _summarize_episode_cached(script_path: Path, ws_meta: dict[str, Any]) -> dict[str, Any]:
    """L1 内存 + L2 SQLite 持久化双级 mtime 缓存：重启后首屏直接命中，零 pipeline/numpy 加载。"""
    key = _episode_cache_key(script_path, ws_meta)
    cache_id = str(script_path)
    with _SUMMARY_CACHE_LOCK:
        hit = _SUMMARY_CACHE.get(cache_id)
        if hit is not None and hit[0] == key:
            return hit[1]
    key_str = json.dumps(key, ensure_ascii=False, separators=(",", ":"))
    disk_hit = _cache_db.get_cached(cache_id, key_str)
    if disk_hit is not None:
        with _SUMMARY_CACHE_LOCK:
            _SUMMARY_CACHE[cache_id] = (key, disk_hit)
        return disk_hit
    summary = _summarize_episode(script_path, ws_meta)
    with _SUMMARY_CACHE_LOCK:
        _SUMMARY_CACHE[cache_id] = (key, summary)
    _cache_db.put_cached(cache_id, key_str, summary)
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
        pkg = ep.get("package") if isinstance(ep.get("package"), dict) else {}
        pub = pkg.get("publish") if isinstance(pkg.get("publish"), dict) else {}
        src_vid = ep.get("source_video") or {}
        src_author = str(src_vid.get("author") or "").strip()
        src_title = str(src_vid.get("title") or "").strip()
        topic_str = (
            f"海外复刻 · {src_author}《{src_title}》"
            if src_title
            else str(pub.get("douyin_desc") or pkg.get("description") or (ep.get("cold_open") or {}).get("text") or "")
        )
        render_info, is_legacy_pub, _ = _get_render_info(slug, script_path, pipeline="y2d")
        if render_info.get("actualDurationSec") is None and est_sec > 0:
            render_info["actualDurationSec"] = est_sec
        target_platforms = ["douyin", "wechat"]
        meta = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), is_legacy_pub, target_platforms)
        y2d_title = (
            str(ep.get("title") or "").strip()
            or _first_y2d_title(pub.get("douyin_titles"))
            or str(pkg.get("douyin_title") or "").strip()
            or slug
        )
        y2d_short_title = (
            _first_y2d_title(pub.get("wechat_short_titles"))
            or str(pkg.get("short_title") or pkg.get("wechat_short_title") or "")
        )
        y2d_tags = [str(t).lstrip("#").strip() for t in (pub.get("hashtags") or pkg.get("tags") or []) if str(t).strip()]
        y2d_pin = str(pub.get("pin_comment") or pkg.get("pin_comment") or (ep.get("outro") or {}).get("text") or "")
        return {
            "slug": ep.get("episode_id") or slug,
            "dirSlug": slug,
            "pipeline": "y2d",
            "title": y2d_title,
            "shortTitle": y2d_short_title,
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
            "tags": y2d_tags,
            "pinQuestion": y2d_pin,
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
# 列表瘦身与统一枚举
# ============================================================


def slim_episode_summary(summary: dict[str, Any]) -> dict[str, Any]:
    """裁剪总览列表不需要的巨型明细（123KB+ assets 槽位列表与完整报错文本），保留看板/复盘所需全部字段。"""
    assets = summary.get("assets") or {}
    val = summary.get("validation") or {}
    total_clips = int(assets.get("totalClips", assets.get("total", 0)) or 0)
    missing_clips = int(assets.get("missingClips", assets.get("missing", 0)) or 0)
    ready_clips = max(0, total_clips - missing_clips)
    return {
        **summary,
        "assets": {
            "totalClips": total_clips,
            "missingClips": missing_clips,
            "clips": [],
            "total": total_clips,
            "ready": ready_clips,
            "missing": missing_clips,
        },
        "validation": {
            "status": val.get("status", "ok"),
            "errors": [],
            "warnings": [],
            "errorCount": len(val.get("errors") or []),
            "warnCount": len(val.get("warnings") or []),
        },
    }


def list_all_episodes(ws_meta: dict[str, Any], *, slim: bool = True) -> list[dict[str, Any]]:
    script_paths = sorted(
        list(EPISODES_DIR.glob("*/script.json")) + list(EPISODES_DIR.glob("*/dub_script.json")),
        key=lambda p: p.parent.name,
    )
    items = [_summarize_episode_cached(sp, ws_meta) for sp in script_paths]
    return [slim_episode_summary(x) for x in items] if slim else items


