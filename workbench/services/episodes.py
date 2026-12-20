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
DOUYIN_BGM_DIR = PUBLIC_DIR / "douyin_bgm"
BGM_AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".ogg", ".flac"}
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
    DOCU_EPISODES_DIR,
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


def _detect_pipeline_from_path(script_path: Path) -> str:
    if script_path.name == "dub_script.json":
        return "y2d"
    try:
        if script_path.resolve().is_relative_to(DOCU_EPISODES_DIR.resolve()):
            return "docu"
    except Exception:
        pass
    return "remotion"


def _find_episode_script(slug: str) -> tuple[Path | None, str]:
    """定位剧集源脚本并识别产线类型：remotion (script.json) | y2d (dub_script.json) | docu (engines/knowledge-video)。"""
    sp = EPISODES_DIR / slug / "script.json"
    if sp.is_file():
        return sp, "remotion"
    dp = EPISODES_DIR / slug / "dub_script.json"
    if dp.is_file():
        return dp, "y2d"
    docu_p = DOCU_EPISODES_DIR / slug / "script.json"
    if docu_p.is_file():
        return docu_p, "docu"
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
            "douyin": {
                "published": bool(legacy_published and "douyin" in targets),
                "publishedAt": "",
                "scheduled": False,
                "scheduledAt": "",
                "url": "",
            },
            "wechat": {
                "published": bool(legacy_published and "wechat" in targets),
                "publishedAt": "",
                "scheduled": False,
                "scheduledAt": "",
                "url": "",
            },
        },
        "checklist": {
            "titleChecked": False,
            "shortTitleChecked": False,
            "tagsClean": False,
            "aiDeclareChecked": False,
            "pinCommentReady": False,
        },
        "notes": "",
        "recommendation": None,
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


def _normalize_recommendation(raw: Any) -> dict[str, str] | None:
    if not isinstance(raw, dict):
        return None
    reason = str(raw.get("reason") or "").strip()
    benefit = str(raw.get("benefit") or "").strip()
    if not reason and not benefit:
        return None
    out: dict[str, str] = {
        "priority": str(raw.get("priority") or "A").strip().upper() or "A",
        "reason": reason,
        "benefit": benefit,
    }
    timing = str(raw.get("timing") or "").strip()
    if timing:
        out["timing"] = timing
    return out


def _merge_episode_meta(
    stored: dict[str, Any] | None,
    legacy_published: bool,
    target_platforms: list[str] | None = None,
    fallback_rec: Any = None,
) -> dict[str, Any]:
    base = _default_episode_meta(legacy_published, target_platforms)
    if isinstance(stored, dict):
        for plat in ("douyin", "wechat"):
            if isinstance(stored.get("platforms", {}).get(plat), dict):
                base["platforms"][plat].update(stored["platforms"][plat])
            if isinstance(stored.get("metrics", {}).get(plat), dict):
                base["metrics"][plat].update(stored["metrics"][plat])
        if isinstance(stored.get("checklist"), dict):
            base["checklist"].update(stored["checklist"])
        if isinstance(stored.get("notes"), str):
            base["notes"] = stored["notes"]
        rec = _normalize_recommendation(stored.get("recommendation"))
        if rec is not None:
            base["recommendation"] = rec
    if base["recommendation"] is None:
        base["recommendation"] = _normalize_recommendation(fallback_rec)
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


def _load_docu_publish_meta(out_dir: Path | None) -> dict[str, Any]:
    if not out_dir:
        return {}
    meta_path = out_dir / "publish_meta.json"
    if not meta_path.is_file():
        return {}
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _build_structured_publish_copy(
    ep: dict[str, Any],
    pipeline: str = "remotion",
    out_dir: Path | None = None,
) -> dict[str, Any]:
    """构造前端一键复制所需的单平台结构化标题、正文、标签与置顶首评（严格无方案 B）。"""
    if pipeline == "docu":
        pm = _load_docu_publish_meta(out_dir)
        raw_title = str(ep.get("title") or ep.get("id") or "").strip()
        douyin_title = str(pm.get("douyinTitle") or raw_title[:30]).strip()
        raw_short = str(pm.get("wechatShortTitle") or re.sub(r"[，,！!？?：:]", "", raw_title)[:15]).strip()
        tags = [str(t).lstrip("#").strip() for t in (pm.get("tags") or ["硬核科普", "思维模型", "反直觉"]) if str(t).strip()][:5]
        tags_line = str(pm.get("tagsLine") or "".join(f"#{t} " for t in tags))
        douyin_desc = str(pm.get("douyinDesc") or f"{raw_title}\n\n{tags_line}").strip()
        wechat_desc = str(pm.get("wechatDesc") or f"《{raw_title}》\n\n{tags_line}").strip()
        return {
            "primaryPlatform": "wechat",
            "targetPlatforms": ["wechat"],
            "douyinTitle": douyin_title,
            "douyinDesc": douyin_desc,
            "wechatShortTitle": raw_short,
            "wechatDesc": wechat_desc,
            "tags": tags,
            "tagsLine": tags_line,
            "pinQuestion": str(pm.get("pinnedComment") or "").strip(),
            "followupComment": str(pm.get("followupComment") or "").strip(),
            "chaptersText": str(pm.get("chaptersText") or "").strip(),
            "bgmTip": str(pm.get("bgmTip") or pm.get("bgmSuggestion") or "").strip(),
        }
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
    """解析封面文件路径：优先识别新版 cover.png / 视频号封面 / 自定义封面，兼容旧版 _cover.jpeg，返回最新修改的封面。"""
    candidates = [
        out_dir / "cover.png",
        out_dir / "cover_shipinhao_6x7.png",
        out_dir / "cover_shipinhao_3x4.png",
        out_dir / "cover_3x4.png",
        out_dir / "cover_9x16.png",
        out_dir / "cover.jpg",
        out_dir / "cover.jpeg",
        out_dir / f"{slug}_cover_custom.png",
        out_dir / f"{slug}_cover_custom.webp",
        out_dir / f"{slug}_cover_custom.jpg",
        out_dir / f"{slug}_cover_custom.jpeg",
        out_dir / f"{slug}_cover.jpeg",
    ]
    existing = [p for p in candidates if p.is_file()]
    if existing:
        return max(existing, key=lambda p: p.stat().st_mtime_ns)
    return out_dir / "cover.png"


def _resolve_final_mp4(out_dir: Path, slug: str, pipeline: str = "remotion") -> Path:
    """解析主成片路径：优先 <slug>_final.mp4，兼容独立成片 <slug>.mp4 与 y2d 输出。"""
    final_mp4 = out_dir / f"{slug}_final.mp4"
    if final_mp4.is_file():
        return final_mp4
    if out_dir.is_dir():
        alt_mp4 = out_dir / f"{slug}.mp4"
        if alt_mp4.is_file():
            return alt_mp4
        if pipeline == "y2d":
            cands = sorted(out_dir.glob("*_final.mp4")) or sorted(out_dir.glob("*.mp4"))
            if cands:
                return cands[0]
    return final_mp4


def _get_render_info(slug: str, script_path: Path, pipeline: str = "remotion") -> tuple[dict[str, Any], bool, str]:
    out_dir, is_legacy_pub, has_dup, out_bucket = _resolve_out_dir(slug)
    final_mp4 = _resolve_final_mp4(out_dir, slug, pipeline=pipeline)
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
        seen_names: set[str] = set()
        if cover_jpg.is_file():
            seen_names.add(cover_jpg.name)
            extra_covers.append({
                "label": "主封面",
                "name": cover_jpg.name,
                "url": f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(cover_jpg.name)}?v={int(cover_jpg.stat().st_mtime)}",
            })
        for lbl, cname in [
            ("4:3 横屏封面", "cover-landscape.png"),
            ("4:3 分享封面", "cover_shipinhao_4x3.png"),
            ("6:7 视频号封面", "cover_shipinhao_6x7.png"),
            ("3:4 竖屏封面", "cover_shipinhao_3x4.png"),
            ("16:9 横屏封面", "cover_16x9.png"),
        ]:
            cp = out_dir / cname
            if cp.is_file() and cp.name not in seen_names:
                seen_names.add(cp.name)
                extra_covers.append({
                    "label": lbl,
                    "name": cp.name,
                    "url": f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(cp.name)}?v={int(cp.stat().st_mtime)}",
                })
        if landscape_cov.is_file() and landscape_cov.name not in seen_names:
            seen_names.add(landscape_cov.name)
            extra_covers.append({
                "label": "16:9 横屏封面",
                "name": landscape_cov.name,
                "url": f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(landscape_cov.name)}?v={int(landscape_cov.stat().st_mtime)}",
            })
    landscape_mp4 = out_dir / f"{slug}_landscape_final.mp4"
    has_landscape_final = landscape_mp4.is_file()
    landscape_mtime = landscape_mp4.stat().st_mtime if has_landscape_final else 0.0
    landscape_size_mb = round(landscape_mp4.stat().st_size / (1024 * 1024), 2) if has_landscape_final else 0.0
    landscape_cov_file = out_dir / ("cover-landscape.png" if pipeline == "docu" else f"{slug}_cover_landscape.jpeg")
    has_landscape_cover = landscape_cov_file.is_file()
    pub_txt = out_dir / "douyin_publish_info.txt"
    timeline_json = EPISODES_DIR / slug / "timeline.json"
    timing_json = script_path.parent / "timing.json"

    script_mtime = script_path.stat().st_mtime if script_path.exists() else 0.0
    has_final = final_mp4.is_file()
    final_mtime = final_mp4.stat().st_mtime if has_final else 0.0
    final_size_mb = round(final_mp4.stat().st_size / (1024 * 1024), 2) if has_final else 0.0
    if pipeline == "docu" and has_final and not has_landscape_final:
        has_landscape_final = True
        landscape_mp4 = final_mp4
        landscape_mtime = final_mtime
        landscape_size_mb = final_size_mb

    review_sheets: list[dict[str, str]] = []
    if pipeline == "docu" and out_dir.is_dir():
        for rs in sorted(out_dir.glob("review-sheet-*.jpg")):
            review_sheets.append({
                "name": rs.name,
                "url": f"/media/out/{urllib.parse.quote(slug)}/{urllib.parse.quote(rs.name)}?v={int(rs.stat().st_mtime)}",
            })

    actual_duration: float | None = None
    if pipeline == "docu" and timing_json.is_file():
        try:
            tm = json.loads(timing_json.read_text(encoding="utf-8"))
            t_sec = tm.get("totalSec")
            if isinstance(t_sec, (int, float)) and t_sec > 0:
                actual_duration = round(float(t_sec), 1)
        except Exception:
            pass
    if actual_duration is None and timeline_json.is_file():
        try:
            tl = json.loads(timeline_json.read_text(encoding="utf-8"))
            fps = tl.get("fps") or 30
            total_frames = sum(int(s.get("durationInFrames") or 0) for s in tl.get("scenes") or [])
            if total_frames > 0:
                actual_duration = round(total_frames / fps, 1)
        except Exception:
            pass
    if actual_duration is None and script_path.is_file():
        try:
            ep_raw = json.loads(script_path.read_text(encoding="utf-8"))
            d_raw = ep_raw.get("durationSec")
            if isinstance(d_raw, (int, float)) and d_raw > 0:
                actual_duration = round(float(d_raw), 1)
        except Exception:
            pass
    if actual_duration is None and has_final:
        try:
            import shutil as _shutil
            import subprocess as _sp
            ffprobe_bin = _shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
            pr = _sp.run(
                [ffprobe_bin, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(final_mp4)],
                capture_output=True, text=True, timeout=5,
            )
            d_val = float((pr.stdout or "").strip() or 0)
            if d_val > 0:
                actual_duration = round(d_val, 1)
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
        "reviewSheets": review_sheets,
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
    pipeline = _detect_pipeline_from_path(script_path)
    try:
        sp_mtime = script_path.stat().st_mtime_ns
    except OSError:
        sp_mtime = 0
    tl_path = (script_path.parent / "timing.json") if pipeline == "docu" else (EPISODES_DIR / slug / "timeline.json")
    try:
        tl_mtime = tl_path.stat().st_mtime_ns if tl_path.is_file() else 0
    except OSError:
        tl_mtime = 0
    out_dir, is_pub, has_dup, bucket = _resolve_out_dir(slug)
    try:
        out_mtime = out_dir.stat().st_mtime_ns if out_dir.is_dir() else 0
    except OSError:
        out_mtime = 0
    final_path = _resolve_final_mp4(out_dir, slug, pipeline=pipeline)
    cover_path = _resolve_remotion_cover(out_dir, slug)
    pm_path = out_dir / "publish_meta.json"
    try:
        final_mtime = final_path.stat().st_mtime_ns if final_path.is_file() else 0
    except OSError:
        final_mtime = 0
    try:
        cover_mtime = cover_path.stat().st_mtime_ns if cover_path.is_file() else 0
    except OSError:
        cover_mtime = 0
    try:
        pm_mtime = pm_path.stat().st_mtime_ns if pm_path.is_file() else 0
    except OSError:
        pm_mtime = 0
    meta_json = json.dumps(ws_meta.get("episodes", {}).get(slug) or {}, sort_keys=True, ensure_ascii=False)
    return (str(script_path), sp_mtime, tl_mtime, str(out_dir), out_mtime, final_mtime, cover_mtime, pm_mtime, is_pub, has_dup, bucket, meta_json)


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
    pipeline = _detect_pipeline_from_path(script_path)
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
            "contentTrack": "knowledge_docu" if pipeline == "docu" else ("overseas_dub" if pipeline == "y2d" else "ai_frontier"),
            "contentFormat": "deep" if pipeline in ("y2d", "docu") else "short",
            "primaryPlatform": "wechat" if pipeline in ("y2d", "docu") else "douyin",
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

    if pipeline == "docu":
        beats = ep.get("beats") or []
        total_chars = sum(
            len(re.sub(r"[\s「」]+", "", "".join(b.get("lines") or [])))
            for b in beats if isinstance(b, dict)
        )
        est_sec = round(total_chars / 6.5 + len(beats) * 0.6, 1) if beats else 0.0
        timing_file = script_path.parent / "timing.json"
        notes_file = script_path.parent / "notes.md"
        errs: list[str] = []
        warns: list[str] = []
        if not beats:
            errs.append("script.json 缺少 beats 分镜数组")
        if not timing_file.is_file():
            warns.append("尚未生成 timing.json（请运行 npm run docu:timing）")
        if not notes_file.is_file():
            warns.append("缺少 notes.md 事实核查表")
        val_status = "error" if errs else ("warn" if warns else "ok")
        render_info, is_legacy_pub, _ = _get_render_info(slug, script_path, pipeline="docu")
        if render_info.get("actualDurationSec"):
            est_sec = float(render_info["actualDurationSec"])
        out_dir_docu, _, _, _ = _resolve_out_dir(slug)
        pm = _load_docu_publish_meta(out_dir_docu)
        target_platforms = ["wechat"]
        meta = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), is_legacy_pub, target_platforms, fallback_rec=ep.get("recommendation"))
        docu_title = str(ep.get("title") or slug).strip()
        docu_short = str(pm.get("wechatShortTitle") or re.sub(r"[，,！!？?：:]", "", docu_title)[:15]).strip()
        docu_tags = [str(t).lstrip("#").strip() for t in (pm.get("tags") or ["硬核科普", "反直觉"]) if str(t).strip()]
        docu_pin = str(pm.get("pinnedComment") or "").strip()
        style_id = str(ep.get("style") or "classic").strip()
        return {
            "slug": str(ep.get("id") or slug),
            "dirSlug": slug,
            "pipeline": "docu",
            "title": docu_title,
            "shortTitle": docu_short,
            "topic": f"16:9 横屏知识纪录片 · 风格 {style_id} · {len(beats)} beats",
            "theme": style_id,
            "bgm": "和乐府 - 千年之后",
            "bgmVolume": 0.25,
            "voice": str(ep.get("voice") or "zh-CN-YunxiNeural") + "（中文配音 + 帧级拟音）",
            "rate": f"{((ep.get('pace') or {}).get('charsPerSec') or 6.5)} 字/秒",
            "contentTrack": "knowledge_docu",
            "contentFormat": "deep",
            "primaryPlatform": "wechat",
            "targetPlatforms": target_platforms,
            "tags": docu_tags,
            "pinQuestion": docu_pin,
            "sceneCount": len(beats),
            "totalChars": total_chars,
            "estDurationSec": est_sec,
            "validation": {"errors": errs, "warnings": warns, "status": val_status},
            "assets": {"totalClips": 0, "missingClips": 0, "clips": []},
            "render": render_info,
            "meta": meta,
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
        meta = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), is_legacy_pub, target_platforms, fallback_rec=ep.get("recommendation"))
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
    meta = _merge_episode_meta(ws_meta.get("episodes", {}).get(slug), is_legacy_pub, target_platforms, fallback_rec=ep.get("recommendation"))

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

    from services.scoring import score_idea
    for item in ideas:
        item["scoreCard"] = score_idea(item)
    ideas.sort(key=lambda x: (bool(x.get("hasEpisode")), -(x.get("scoreCard") or {}).get("total", 0)))
    return ideas


def _format_duration_label(sec: int | float | None) -> str:
    if not sec or sec <= 0:
        return ""
    total = int(round(float(sec)))
    m, s = divmod(total, 60)
    return f"{m}:{s:02d}"


def _load_bgm_catalog() -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []

    # 1. 内置 BGM 曲库 (public/bgm/)
    seen_builtin_files: set[str] = set()
    cat_file = BGM_DIR / "catalog.json"
    if cat_file.is_file():
        try:
            items = json.loads(cat_file.read_text(encoding="utf-8"))
            if isinstance(items, list):
                for it in items:
                    if not isinstance(it, dict) or not it.get("id"):
                        continue
                    fname = Path(it.get("file", f"{it['id']}.mp3")).name
                    fpath = BGM_DIR / fname
                    exists = fpath.is_file()
                    seen_builtin_files.add(fname)
                    entry = dict(it)
                    entry["source"] = "bgm"
                    entry["exists"] = exists
                    entry["url"] = f"/media/bgm/{urllib.parse.quote(fname)}"
                    if exists:
                        try:
                            entry["sizeBytes"] = fpath.stat().st_size
                        except OSError:
                            pass
                    result.append(entry)
        except Exception:
            pass

    if BGM_DIR.is_dir():
        for p in sorted(BGM_DIR.iterdir(), key=lambda x: x.name):
            if not p.is_file() or p.name.startswith(".") or p.suffix.lower() not in BGM_AUDIO_EXTS:
                continue
            if p.name in seen_builtin_files:
                continue
            try:
                sz = p.stat().st_size
            except OSError:
                sz = 0
            result.append({
                "id": p.stem,
                "file": f"bgm/{p.name}",
                "label": p.stem,
                "bpm": 0,
                "best_for": "本地内置音频",
                "source": "bgm",
                "exists": True,
                "sizeBytes": sz,
                "url": f"/media/bgm/{urllib.parse.quote(p.name)}",
            })

    # 2. 抖音曲库 (public/douyin_bgm/)
    if DOUYIN_BGM_DIR.is_dir():
        disk_files: dict[str, Path] = {}
        for p in DOUYIN_BGM_DIR.iterdir():
            if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in BGM_AUDIO_EXTS:
                disk_files[p.name] = p

        catalog_tracks: list[dict[str, Any]] = []
        dy_cat_file = DOUYIN_BGM_DIR / "catalog.json"
        if dy_cat_file.is_file():
            try:
                raw = json.loads(dy_cat_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get("tracks"), list):
                    catalog_tracks = raw["tracks"]
            except Exception:
                pass

        catalog_fnames = {str(t.get("filename") or "") for t in catalog_tracks if isinstance(t, dict)}

        # 先列出用户手动放入 public/douyin_bgm/ 但不在 catalog.json 中的音频文件（置顶便于查找）
        for fname in sorted(f for f in disk_files if f not in catalog_fnames):
            fpath = disk_files[fname]
            try:
                sz = fpath.stat().st_size
            except OSError:
                sz = 0
            result.append({
                "id": f"douyin_bgm/{fname}",
                "file": f"douyin_bgm/{fname}",
                "label": fpath.stem,
                "bpm": 0,
                "best_for": "抖音曲库 · 自定义背景音乐",
                "source": "douyin_bgm",
                "exists": True,
                "sizeBytes": sz,
                "url": f"/media/public/douyin_bgm/{urllib.parse.quote(fname)}",
            })

        tempo_map = {"high": "快节奏", "medium": "中速", "calm": "舒缓"}
        seen_dy: set[str] = set()
        for t in catalog_tracks:
            if not isinstance(t, dict):
                continue
            fname = str(t.get("filename") or "").strip()
            if not fname or fname in seen_dy or fname not in disk_files:
                continue
            seen_dy.add(fname)
            fpath = disk_files[fname]
            title = str(t.get("title") or fpath.stem).strip()
            author = str(t.get("author") or "").strip()
            bpm_val = t.get("bpm")
            bpm = int(round(float(bpm_val))) if isinstance(bpm_val, (int, float)) and bpm_val > 0 else 0
            duration = int(t.get("duration") or 0)
            narration_safe = bool(t.get("narration_safe", False))
            vocal_type = str(t.get("vocal_type") or "")
            tempo_tier = str(t.get("tempo_tier") or "")
            parts: list[str] = []
            parts.append("纯音乐·可配解说" if narration_safe else ("含人声" if vocal_type == "vocal_likely" else "抖音热门配乐"))
            if tempo_tier in tempo_map:
                parts.append(tempo_map[tempo_tier])
            dur_lbl = _format_duration_label(duration)
            if dur_lbl:
                parts.append(dur_lbl)
            if author:
                parts.append(author)
            try:
                sz = int(t.get("size_bytes") or fpath.stat().st_size)
            except OSError:
                sz = 0
            result.append({
                "id": f"douyin_bgm/{fname}",
                "file": f"douyin_bgm/{fname}",
                "label": title,
                "author": author,
                "bpm": bpm,
                "duration": duration,
                "tempoTier": tempo_tier,
                "vocalType": vocal_type,
                "narrationSafe": narration_safe,
                "index": t.get("index"),
                "best_for": " · ".join(parts),
                "source": "douyin_bgm",
                "exists": True,
                "sizeBytes": sz,
                "url": f"/media/public/douyin_bgm/{urllib.parse.quote(fname)}",
            })

    return result


def delete_bgm_track(track_id: str) -> dict[str, Any]:
    """安全删除 public/bgm/ 或 public/douyin_bgm/ 下的音频文件，并同步更新对应 catalog.json。"""
    from services.storage import atomic_write_json

    tid = str(track_id or "").strip()
    if not tid:
        raise ValueError("缺少曲目 ID")

    # 1. 抖音曲库 (douyin_bgm/<filename>)
    if tid.startswith("douyin_bgm/"):
        rel_name = tid[len("douyin_bgm/"):]
        if not rel_name or "/" in rel_name or "\\" in rel_name or rel_name in (".", ".."):
            raise ValueError("非法的抖音曲库文件路径")
        base_dir = DOUYIN_BGM_DIR.resolve()
        target = (DOUYIN_BGM_DIR / rel_name).resolve()
        if not target.is_relative_to(base_dir) or target.suffix.lower() not in BGM_AUDIO_EXTS:
            raise ValueError("仅允许删除 public/douyin_bgm/ 下的音频文件")
        if not target.is_file():
            raise FileNotFoundError(f"音频文件不存在: {rel_name}")

        target.unlink()

        dy_cat_file = DOUYIN_BGM_DIR / "catalog.json"
        if dy_cat_file.is_file():
            try:
                raw = json.loads(dy_cat_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get("tracks"), list):
                    before = len(raw["tracks"])
                    kept = [t for t in raw["tracks"] if not (isinstance(t, dict) and t.get("filename") == target.name)]
                    if len(kept) != before:
                        raw["tracks"] = kept
                        raw["total"] = len(kept)
                        if "succeeded" in raw:
                            raw["succeeded"] = sum(1 for t in kept if isinstance(t, dict) and t.get("status") == "ok")
                        atomic_write_json(dy_cat_file, raw)
            except Exception:
                pass

        # 清理 core.douyin_bgm 内存缓存
        dy_mod = sys.modules.get("core.douyin_bgm") or sys.modules.get("scripts.core.douyin_bgm")
        if dy_mod is not None and hasattr(dy_mod, "_CATALOG_CACHE"):
            setattr(dy_mod, "_CATALOG_CACHE", None)

        return {"ok": True, "deletedId": tid, "deletedFile": f"douyin_bgm/{target.name}"}

    # 2. 内置 BGM 曲库 (public/bgm/)
    clean_id = tid[4:] if tid.startswith("bgm/") else tid
    if not clean_id or "/" in clean_id or "\\" in clean_id or clean_id in (".", ".."):
        raise ValueError("非法的内置曲目 ID")

    base_dir = BGM_DIR.resolve()
    cat_file = BGM_DIR / "catalog.json"
    cat_items: list[dict[str, Any]] = []
    matched_fname: str | None = None
    if cat_file.is_file():
        try:
            loaded = json.loads(cat_file.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                cat_items = loaded
                for it in cat_items:
                    if not isinstance(it, dict):
                        continue
                    fname = Path(it.get("file", f"{it.get('id', '')}.mp3")).name
                    if it.get("id") == clean_id or fname == clean_id:
                        matched_fname = fname
                        break
        except Exception:
            pass

    candidate_names = []
    if matched_fname:
        candidate_names.append(matched_fname)
    candidate_names.append(clean_id)
    for ext in (".mp3", ".m4a", ".wav", ".ogg", ".flac"):
        candidate_names.append(f"{clean_id}{ext}")

    target_file: Path | None = None
    for nm in candidate_names:
        cand = (BGM_DIR / nm).resolve()
        if cand.is_relative_to(base_dir) and cand.suffix.lower() in BGM_AUDIO_EXTS and cand.is_file():
            target_file = cand
            break

    if target_file is None and matched_fname is None:
        raise FileNotFoundError(f"未找到内置音频: {clean_id}")

    deleted_rel = f"bgm/{target_file.name}" if target_file else f"bgm/{matched_fname}"
    if target_file is not None:
        target_file.unlink()

    if cat_items:
        kept = [
            it for it in cat_items
            if not (
                isinstance(it, dict)
                and (
                    it.get("id") == clean_id
                    or Path(it.get("file", f"{it.get('id', '')}.mp3")).name in ({target_file.name} if target_file else {matched_fname})
                )
            )
        ]
        if len(kept) != len(cat_items):
            atomic_write_json(cat_file, kept)

    return {"ok": True, "deletedId": tid, "deletedFile": deleted_rel}


# ============================================================
# 后台任务管理器（渲染 / 换 BGM / 批量渲染 / Remotion Studio）
# ============================================================

# TaskRecord / TASKS / HEAVY_QUEUE / _start_task / _cancel_task 已拆至 services/tasks.py


def _build_starter_script(
    slug: str,
    title: str,
    topic: str,
    content_track: str,
    content_format: str,
    short_title: str,
    template_id: str = "",
) -> dict[str, Any]:
    track = (content_track or "ai_tools").strip().lower()
    fmt = (content_format or "short").strip().lower()
    chosen_tpl = (template_id or "").strip()
    if not chosen_tpl:
        if fmt == "deep":
            chosen_tpl = "data_story_deep"
        elif track == "ai_tools":
            chosen_tpl = "douyin_tool_viral"
        elif track == "ai_frontier":
            chosen_tpl = "myth_buster_versus"
        else:
            chosen_tpl = "channels_science_hook"
    return kp.build_script_from_template(
        chosen_tpl,
        slug=slug,
        title=title,
        topic=topic,
        short_title=short_title,
        content_track=track,
        content_format=fmt,
    )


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
    docu_paths = (
        [p for p in DOCU_EPISODES_DIR.glob("*/script.json") if not p.parent.name.startswith("000-")]
        if DOCU_EPISODES_DIR.is_dir()
        else []
    )
    script_paths = sorted(
        list(EPISODES_DIR.glob("*/script.json")) + list(EPISODES_DIR.glob("*/dub_script.json")) + docu_paths,
        key=lambda p: p.parent.name,
    )
    items = [_summarize_episode_cached(sp, ws_meta) for sp in script_paths]
    return [slim_episode_summary(x) for x in items] if slim else items


