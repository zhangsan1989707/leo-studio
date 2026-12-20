"""多平台数据看板聚合、每日快照持久化与可扩展平台连接器服务。

支持内置三平台（抖音开放平台 CLI、微信公众号 API/本地、微信视频号本地/导入）以及任意自定义扩展平台（小红书、B站、YouTube 等）。
严格遵守只读原则：同步过程绝不发布、修改或删除任何平台内容，读不到的字段保持 null 并明确汇报。
"""

from __future__ import annotations

import json
import math
import re
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

WORKBENCH_DIR = Path(__file__).resolve().parent.parent.parent
ROOT_DIR = WORKBENCH_DIR.parent
for p in (str(WORKBENCH_DIR), str(ROOT_DIR / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from services.articles import list_all_articles  # noqa: E402
from services.douyin_cli import _resolve_douyin_cli, _run_douyin_cli_json  # noqa: E402
from services.douyin_scheduler import list_schedules  # noqa: E402
from services.episodes import _parse_ideas, list_all_episodes  # noqa: E402
from services.storage import OUT_DIR, atomic_write_json, load_workspace_meta, update_workspace_meta  # noqa: E402

ANALYTICS_DIR = OUT_DIR / "analytics"
SNAPSHOTS_DIR = ANALYTICS_DIR / "snapshots"
REGISTRY_FILE = ANALYTICS_DIR / "dashboard_registry.json"
MANUAL_OVERRIDES_FILE = ANALYTICS_DIR / "dashboard_manual_items.json"
MANUAL_ACCOUNT_FILE = ANALYTICS_DIR / "dashboard_manual_account.json"  # 账号级手动数据: {platform_id: {followers, followersGain, indexValue, updatedAt, notes, source}}
WINNING_WEIGHTS_FILE = ROOT_DIR / "config" / "winning_weights.json"
BJT_TZ = timezone(timedelta(hours=8))

_DASH_LOCK = threading.Lock()

BUILTIN_PLATFORMS: list[dict[str, Any]] = [
    {
        "id": "douyin",
        "name": "抖音开放平台",
        "shortName": "抖音",
        "kind": "video",
        "color": "#5ac8fa",
        "builtin": True,
        "connector": "douyin_open_cli",
        "description": "通过 douyin-open-cli 只读拉取作品互动数据，并融合本地剧集封面与完播指标",
    },
    {
        "id": "wechat_channels",
        "name": "微信视频号",
        "shortName": "视频号",
        "kind": "video",
        "color": "#34c78a",
        "builtin": True,
        "connector": "local_and_ingest",
        "description": "汇总本地视频号剧集复盘数据，支持批量粘贴或外部脚本推送每日快照",
    },
    {
        "id": "wechat_mp",
        "name": "微信公众号",
        "shortName": "公众号",
        "kind": "article",
        "color": "#f5c518",
        "builtin": True,
        "connector": "wechat_mp_api",
        "description": "对接公众号官方数据接口（认证号）并融合本地流量主 RPM、阅读与转发数据",
    },
    {
        "id": "toutiao",
        "name": "头条号",
        "shortName": "头条",
        "kind": "article",
        "color": "#ef4444",
        "builtin": True,
        "connector": "toutiao_local_and_browser",
        "description": "汇总独立头条号（Leohang）文章、点击率、阅读与收益数据，与公众号物理隔离",
    },
]

CATEGORY_COLORS: dict[str, str] = {
    "开源工具": "#5ac8fa",
    "科普百科": "#34c78a",
    "深度热点": "#f5c518",
    "工具实测": "#a59bf0",
    "情感视觉": "#fb7185",
    "海外复刻": "#f97316",
    "其他": "#94a3b8",
}

TRACK_TO_CATEGORY: dict[str, str] = {
    "ai_tools": "开源工具",
    "ai_frontier": "开源工具",
    "extreme_science": "科普百科",
    "science": "科普百科",
    "history_deep": "科普百科",
    "bigtech_capital": "深度热点",
    "ai_tools_config": "工具实测",
    "model_review": "工具实测",
    "cinematic_essay": "情感视觉",
    "emotional": "情感视觉",
    "y2d": "海外复刻",
}


def _today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _ts_to_str(ts: Any) -> str:
    n = _safe_num(ts)
    if n is None or n <= 0:
        return ""
    if n > 1e11:
        n = n / 1000.0
    try:
        return datetime.fromtimestamp(n).strftime("%Y-%m-%d %H:%M")
    except (OverflowError, OSError, ValueError):
        return ""


def _safe_num(val: Any) -> float | None:
    if val is None or val == "":
        return None
    if isinstance(val, bool):
        return None
    try:
        n = float(val)
        return None if (math.isnan(n) or math.isinf(n)) else n
    except (TypeError, ValueError):
        return None


def _safe_int(val: Any) -> int | None:
    n = _safe_num(val)
    return int(round(n)) if n is not None else None


def _median_or_none(vals: list[float | int | None]) -> float | None:
    clean = [float(v) for v in vals if isinstance(v, (int, float)) and not math.isnan(float(v))]
    if not clean:
        return None
    return round(float(statistics.median(clean)), 2)


def _normalize_category(raw: str | None, title: str = "", pipeline: str = "") -> str:
    s = (raw or "").strip()
    if s in CATEGORY_COLORS:
        return s
    if s.lower() in TRACK_TO_CATEGORY:
        return TRACK_TO_CATEGORY[s.lower()]
    if pipeline == "y2d":
        return "海外复刻"
    t = f"{s} {title}".lower()
    if any(k in t for k in ("github", "开源", "神器", "平替", "免费", "工具", "cli", "部署", "万星", "mcp")):
        return "开源工具"
    if any(
        k in t
        for k in (
            "深度", "英伟达", "openai", "claude", "财报", "算力", "资本", "大厂",
            "谷歌", "google", "美国", "警报", "危机", "叫停", "芯片", "马斯克",
            "苹果", "特斯拉", "机器人", "deepseek", "gpt", "量子", "电荒", "rsa",
            "公安部", "巨头", "市值", "黄仁勋", "王兴兴", "裁员", "meta", "微软",
            "字节", "阿里", "腾讯", "华为", "封杀", "死线", "倒计时", "突发", "认栽",
        )
    ):
        return "深度热点"
    if any(k in t for k in ("实测", "配置", "提示词", "prompt", "教程", "指南", "工作流")):
        return "工具实测"
    if any(k in t for k in ("科普", "心理", "大脑", "宇宙", "为什么", "人体", "效应", "自然杂志", "小行星", "灯塔", "超市", "收银")):
        return "科普百科"
    if any(k in t for k in ("治愈", "散文", "星轨", "几何诗")):
        return "情感视觉"
    return "其他"


def _load_registry_unlocked() -> dict[str, Any]:
    default_sync: dict[str, Any] = {}
    if REGISTRY_FILE.is_file():
        try:
            data = json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("customPlatforms", [])
                data.setdefault("syncStatus", {})
                return data
        except Exception:
            pass
    return {"version": 1, "customPlatforms": [], "syncStatus": default_sync}


def _save_registry_unlocked(reg: dict[str, Any]) -> None:
    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)
    atomic_write_json(REGISTRY_FILE, reg)


def _load_manual_store_unlocked() -> dict[str, dict[str, dict[str, Any]]]:
    """按 platform_id -> item_id 保存外部导入或手动补录的作品数据。"""
    if MANUAL_OVERRIDES_FILE.is_file():
        try:
            data = json.loads(MANUAL_OVERRIDES_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def _save_manual_store_unlocked(store: dict[str, dict[str, dict[str, Any]]]) -> None:
    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)
    atomic_write_json(MANUAL_OVERRIDES_FILE, store)


def _load_manual_account_unlocked() -> dict[str, dict[str, Any]]:
    """账号级手动数据（总粉丝/涨粉/抖音指数），平台 API 读不到时由复盘补录。

    文件 out/analytics/dashboard_manual_account.json，格式：
    {"wechat_mp": {"followers": 350, "followersGain": null, "indexValue": null,
                   "updatedAt": "2026-12-13 22:30", "notes": "...", "source": "manual_review"}}
    """
    if MANUAL_ACCOUNT_FILE.is_file():
        try:
            data = json.loads(MANUAL_ACCOUNT_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k): v for k, v in data.items() if isinstance(v, dict)}
        except Exception:
            pass
    return {}


def _ts_cmp_key(ts: Any) -> str:
    """将 'YYYY-MM-DD HH:MM' 或 'YYYY-MM-DD HH:MM:SS' 规范化为可字典序比较的 19 位时间戳。"""
    s = str(ts or "").strip()
    if len(s) == 10:
        return s + " 00:00:00"
    if len(s) == 16:
        return s + ":00"
    return s[:19]


def _merged_account(live_account: dict[str, Any] | None, manual_account: dict[str, Any] | None) -> dict[str, Any]:
    """合并账号级数据：时间更新的一方优先，缺失字段由另一方补齐（避免过期手动数据覆盖新鲜实时同步）。"""
    live = dict(live_account or {})
    manual = dict(manual_account or {})
    if not manual:
        return live
    if not live:
        merged = dict(manual)
        merged["manual"] = True
        return merged

    live_ts = _ts_cmp_key(live.get("updatedAt"))
    manual_ts = _ts_cmp_key(manual.get("updatedAt"))
    live_is_newer = bool(live_ts) and (not manual_ts or live_ts >= manual_ts)

    if live_is_newer:
        merged = dict(live)
        for int_k in ("followers", "followersGain", "indexValue"):
            if merged.get(int_k) is None:
                v = _safe_int(manual.get(int_k))
                if v is not None:
                    merged[int_k] = v
        merged["manual"] = False
        return merged

    merged = dict(live)
    for int_k in ("followers", "followersGain", "indexValue"):
        v = _safe_int(manual.get(int_k))
        if v is not None:
            merged[int_k] = v
    for str_k in ("updatedAt", "notes", "source"):
        if manual.get(str_k):
            merged[str_k] = str(manual[str_k])
    merged["manual"] = True
    return merged


def list_platforms() -> list[dict[str, Any]]:
    with _DASH_LOCK:
        reg = _load_registry_unlocked()
    sync_map = reg.get("syncStatus") or {}
    out: list[dict[str, Any]] = []
    for p in BUILTIN_PLATFORMS:
        item = dict(p)
        item["sync"] = sync_map.get(p["id"]) or {
            "lastSyncAt": "",
            "status": "idle",
            "message": "尚未执行实时同步，当前展示本地与历史快照数据",
            "missingFields": [],
        }
        out.append(item)
    builtin_ids = {p["id"] for p in BUILTIN_PLATFORMS}
    for cp in reg.get("customPlatforms") or []:
        if not isinstance(cp, dict) or not cp.get("id") or str(cp["id"]) in builtin_ids:
            continue
        item = {
            "id": str(cp["id"]),
            "name": str(cp.get("name") or cp["id"]),
            "shortName": str(cp.get("shortName") or cp.get("name") or cp["id"])[:6],
            "kind": str(cp.get("kind") or "video"),
            "color": str(cp.get("color") or "#a59bf0"),
            "builtin": False,
            "connector": str(cp.get("connector") or "custom_ingest"),
            "description": str(cp.get("description") or "自定义接入平台（支持 API 推送与批量粘贴导入）"),
            "sync": sync_map.get(str(cp["id"])) or {
                "lastSyncAt": "",
                "status": "idle",
                "message": "等待通过 API 或批量粘贴导入数据",
                "missingFields": [],
            },
        }
        out.append(item)
    return out


def register_custom_platform(payload: dict[str, Any]) -> dict[str, Any]:
    raw_id = str(payload.get("id") or "").strip().lower()
    pid = re.sub(r"[^a-z0-9_-]+", "_", raw_id).strip("_")
    name = str(payload.get("name") or "").strip()
    if not pid or not name:
        raise ValueError("平台 ID 和名称不能为空")
    builtin_ids = {p["id"] for p in BUILTIN_PLATFORMS}
    if pid in builtin_ids:
        raise ValueError(f"平台 ID {pid} 为内置平台，无需重复注册")
    kind = str(payload.get("kind") or "video").strip().lower()
    if kind not in ("video", "article", "mixed"):
        kind = "video"
    color = str(payload.get("color") or "#a59bf0").strip()
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        color = "#a59bf0"
    entry = {
        "id": pid,
        "name": name,
        "shortName": str(payload.get("shortName") or name)[:6],
        "kind": kind,
        "color": color,
        "builtin": False,
        "connector": "custom_ingest",
        "description": str(payload.get("description") or f"{name} 自定义数据接入通道").strip(),
        "createdAt": _now_str(),
    }
    with _DASH_LOCK:
        reg = _load_registry_unlocked()
        customs = [c for c in (reg.get("customPlatforms") or []) if c.get("id") != pid]
        customs.append(entry)
        reg["customPlatforms"] = customs
        _save_registry_unlocked(reg)
    return entry


def delete_custom_platform(platform_id: str) -> bool:
    builtin_ids = {p["id"] for p in BUILTIN_PLATFORMS}
    if platform_id in builtin_ids:
        raise ValueError("内置平台不可删除")
    with _DASH_LOCK:
        reg = _load_registry_unlocked()
        before = len(reg.get("customPlatforms") or [])
        reg["customPlatforms"] = [c for c in (reg.get("customPlatforms") or []) if c.get("id") != platform_id]
        if len(reg["customPlatforms"]) != before:
            _save_registry_unlocked(reg)
            return True
    return False


# ---------------------------------------------------------------------------
# Snapshots (daily JSON under out/analytics/snapshots/YYYY-MM-DD.json)
# ---------------------------------------------------------------------------

def list_snapshot_dates() -> list[str]:
    if not SNAPSHOTS_DIR.is_dir():
        return []
    dates = []
    for p in sorted(SNAPSHOTS_DIR.glob("*.json")):
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem):
            dates.append(p.stem)
    return dates


def load_snapshot(date_str: str) -> dict[str, Any] | None:
    p = SNAPSHOTS_DIR / f"{date_str}.json"
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _save_snapshot_unlocked(date_str: str, snapshot: dict[str, Any]) -> None:
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    atomic_write_json(SNAPSHOTS_DIR / f"{date_str}.json", snapshot)


def list_toutiao_articles_for_dashboard(ws_meta: dict[str, Any]) -> list[dict[str, Any]]:
    """扫描独立头条目录 toutiao_articles/ 与 out/toutiao/，与公众号 articles/ 保持物理隔离。"""
    tt_dir = ROOT_DIR / "toutiao_articles"
    tt_out_dir = OUT_DIR / "toutiao"
    tt_meta_map = ws_meta.get("toutiao") if isinstance(ws_meta.get("toutiao"), dict) else {}
    if not tt_dir.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for d in sorted(tt_dir.iterdir()):
        if not d.is_dir() or d.name.startswith("."):
            continue
        cfg_path = d / "article.json"
        if not cfg_path.is_file():
            continue
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
        if not isinstance(cfg, dict):
            cfg = {}
        slug = d.name
        meta = tt_meta_map.get(slug) if isinstance(tt_meta_map.get(slug), dict) else {}
        out_slug_dir = tt_out_dir / slug
        cover_path = out_slug_dir / "cover_16x9.png"
        bundle_path = out_slug_dir / "publish_bundle.json"
        cover_url = (
            f"/media/out-toutiao/{slug}/cover_16x9.png?v={int(cover_path.stat().st_mtime)}"
            if cover_path.is_file()
            else None
        )
        out.append({
            "slug": slug,
            "title": str(cfg.get("title") or slug),
            "digest": str(cfg.get("digest") or ""),
            "track": str(cfg.get("track") or "bigtech_capital"),
            "tier": str(cfg.get("tier") or "A"),
            "scheduleDateBjt": str(cfg.get("scheduleDateBjt") or "").strip(),
            "scheduleSlotBjt": str(cfg.get("scheduleSlotBjt") or "").strip(),
            "hasBundle": bundle_path.is_file(),
            "coverUrl": cover_url,
            "mtime": cfg_path.stat().st_mtime,
            "meta": {
                "status": str(meta.get("status") or "draft"),
                "contentType": str(meta.get("contentType") or "article"),
                "claimOriginal": bool(meta.get("claimOriginal", True)),
                "claimExclusive": bool(meta.get("claimExclusive", True)),
                "scheduledAtBjt": str(meta.get("scheduledAtBjt") or "").strip(),
                "publishedAtBjt": str(meta.get("publishedAtBjt") or "").strip(),
                "platformItemId": str(meta.get("platformItemId") or "").strip(),
                "activityName": str(meta.get("activityName") or "").strip(),
                "seriesTag": str(meta.get("seriesTag") or "").strip(),
                "metrics": meta.get("metrics") if isinstance(meta.get("metrics"), dict) else {},
            },
        })
    out.sort(key=lambda x: x.get("mtime") or 0, reverse=True)
    return out

