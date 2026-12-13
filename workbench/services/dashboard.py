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

WORKBENCH_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = WORKBENCH_DIR.parent
for p in (str(WORKBENCH_DIR), str(ROOT_DIR / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from services.articles import list_all_articles  # noqa: E402
from services.douyin_cli import _resolve_douyin_cli, _run_douyin_cli_json  # noqa: E402
from services.douyin_scheduler import list_schedules  # noqa: E402
from services.episodes import _parse_ideas, list_all_episodes  # noqa: E402
from services.storage import OUT_DIR, atomic_write_json, load_workspace_meta  # noqa: E402

ANALYTICS_DIR = OUT_DIR / "analytics"
SNAPSHOTS_DIR = ANALYTICS_DIR / "snapshots"
REGISTRY_FILE = ANALYTICS_DIR / "dashboard_registry.json"
MANUAL_OVERRIDES_FILE = ANALYTICS_DIR / "dashboard_manual_items.json"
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
    if any(k in t for k in ("github", "开源", "神器", "平替", "免费", "工具", "cli", "部署")):
        return "开源工具"
    if any(k in t for k in ("深度", "英伟达", "openai", "claude", "财报", "算力", "资本", "大厂")):
        return "深度热点"
    if any(k in t for k in ("实测", "配置", "提示词", "prompt", "教程")):
        return "工具实测"
    if any(k in t for k in ("科普", "心理", "大脑", "宇宙", "为什么", "人体")):
        return "科普百科"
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
    for cp in reg.get("customPlatforms") or []:
        if not isinstance(cp, dict) or not cp.get("id"):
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


# ---------------------------------------------------------------------------
# Connectors: Douyin Open CLI / WeChat MP API / Local Workspace Merge
# ---------------------------------------------------------------------------

def _sync_douyin_live() -> dict[str, Any]:
    """只读拉取抖音开放平台 CLI 作品列表，绝不执行写操作。"""
    cli_bin = _resolve_douyin_cli()
    if not cli_bin:
        return {
            "ok": False,
            "status": "not_installed",
            "message": "未检测到 douyin-open-cli，当前展示本地剧集记录与历史快照",
            "items": [],
            "missingFields": ["views", "followersGain", "completionRate", "retentionCurve", "audience"],
        }

    collected: list[dict[str, Any]] = []
    max_time = 0
    remaining = 50
    try:
        while remaining > 0:
            batch = min(30, remaining)
            cmd = ["video", "list", "--count", str(batch)]
            if max_time > 0:
                cmd.extend(["--max-time", str(max_time)])
            rc, parsed, stderr = _run_douyin_cli_json(cmd, timeout=25)
            if rc != 0 or not parsed.get("ok"):
                err = parsed.get("error") if isinstance(parsed.get("error"), dict) else {}
                msg = err.get("message") or stderr or "抖音 CLI 返回失败（可能登录已过期，请重新扫码）"
                return {
                    "ok": False,
                    "status": "auth_required" if "auth" in msg.lower() or "login" in msg.lower() or "token" in msg.lower() else "error",
                    "message": msg,
                    "items": [],
                    "missingFields": ["views", "followersGain", "completionRate", "retentionCurve", "audience"],
                }
            inner = (parsed.get("data") or {}).get("data") or {}
            aweme_list = inner.get("AwemeList") or []
            if not aweme_list:
                break
            collected.extend(aweme_list)
            remaining -= len(aweme_list)
            has_more = bool(inner.get("HasMore"))
            cursor = int(inner.get("Cursor") or 0)
            if not has_more or cursor <= 0 or (max_time > 0 and cursor >= max_time):
                break
            max_time = cursor
    except Exception as exc:
        return {
            "ok": False,
            "status": "error",
            "message": f"调用 douyin-open-cli 异常: {exc}",
            "items": [],
            "missingFields": ["views", "followersGain", "completionRate", "retentionCurve", "audience"],
        }

    items: list[dict[str, Any]] = []
    for raw in collected:
        info = raw.get("ItemInfo") or {}
        base = info.get("BaseInfo") or {}
        stats = info.get("StatisticsInfo") or {}
        share = info.get("ShareInfo") or {}
        vid = str(base.get("Id") or "").strip()
        if not vid:
            continue
        desc = (base.get("Desc") or "").strip()
        title = (base.get("ItemTitle") or "").strip().replace("\n", " ")
        if not title:
            title = (desc.splitlines()[0] if desc else "")[:48] or f"抖音作品 {vid[-6:]}"
        create_ts = int(base.get("CreateTime") or 0)
        published_at = datetime.fromtimestamp(create_ts).strftime("%Y-%m-%d %H:%M") if create_ts > 0 else ""
        published_date = datetime.fromtimestamp(create_ts).strftime("%Y-%m-%d") if create_ts > 0 else ""
        cover_url = ""
        video_info = info.get("VideoInfo") or {}
        if isinstance(video_info, dict):
            cov = video_info.get("Cover") or video_info.get("OriginCover") or {}
            if isinstance(cov, dict):
                urls = cov.get("UrlList") or []
                if urls:
                    cover_url = str(urls[0])
            elif isinstance(cov, str):
                cover_url = cov

        items.append({
            "id": f"dy_{vid}",
            "externalId": vid,
            "platform": "douyin",
            "title": title,
            "desc": desc,
            "publishedAt": published_at,
            "publishedDate": published_date,
            "url": str(share.get("Url") or ""),
            "coverUrl": cover_url,
            "views": _safe_int(stats.get("PlayCount") or stats.get("PlayCountI64")),
            "likes": _safe_int(stats.get("DiggCountI64")),
            "collects": _safe_int(stats.get("CollectCount")),
            "comments": _safe_int(stats.get("CommentCountI64")),
            "shares": _safe_int(stats.get("ShareCountI64")),
            "followersGain": None,
            "completionRate": None,
            "fiveSecRate": None,
            "twoSecBounce": None,
            "source": "douyin_open_cli",
        })

    return {
        "ok": True,
        "status": "ok",
        "message": f"已通过 douyin-open-cli 实时拉取 {len(items)} 条抖音作品互动数据",
        "items": items,
        "missingFields": ["播放量(个人CLI未开放)", "涨粉数", "完播率/留存曲线", "观众画像"],
    }


def _http_json(url: str, body: dict[str, Any] | None = None, timeout: int = 10) -> dict[str, Any]:
    if body is not None:
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=raw, headers={"Content-Type": "application/json"}, method="POST")
    else:
        req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _sync_wechat_mp_live() -> dict[str, Any]:
    """只读尝试对接微信公众号官方数据统计 API（datacube），未认证账号则平滑降级并说明原因。"""
    try:
        from mp import pipeline as mp_pipe
        env, _ = mp_pipe.resolve_mp_env()
    except Exception as exc:
        return {
            "ok": False,
            "status": "error",
            "message": f"读取公众号配置失败: {exc}",
            "account": {},
            "items": [],
            "missingFields": ["官方 datacube 数据"],
        }

    appid = (env.get("WECHAT_APPID") or "").strip()
    secret = (env.get("WECHAT_SECRET") or "").strip()
    if not appid or not secret:
        return {
            "ok": False,
            "status": "not_configured",
            "message": "未配置 config/mp/.env 中的 WECHAT_APPID / WECHAT_SECRET，当前展示本地文章数据",
            "account": {},
            "items": [],
            "missingFields": ["粉丝统计", "官方图文每日阅读"],
        }

    try:
        tok_resp = _http_json(
            f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={appid}&secret={secret}",
            timeout=10,
        )
        token = tok_resp.get("access_token")
        if not token:
            errcode = tok_resp.get("errcode")
            errmsg = tok_resp.get("errmsg") or "获取 access_token 失败"
            return {
                "ok": False,
                "status": "auth_required",
                "message": f"微信接口返回 [{errcode}] {errmsg}（请检查 IP 白名单或密钥），当前展示本地文章数据",
                "account": {},
                "items": [],
                "missingFields": ["官方粉丝统计", "官方图文阅读"],
            }

        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
        account_stats: dict[str, Any] = {}
        api_notes: list[str] = []
        missing: list[str] = []

        # 1. 累计粉丝 & 昨日新增粉丝
        uc = _http_json(
            f"https://api.weixin.qq.com/datacube/getusercumulate?access_token={token}",
            {"begin_date": week_ago, "end_date": yesterday},
            timeout=10,
        )
        if uc.get("list"):
            latest_uc = uc["list"][-1]
            account_stats["totalFollowers"] = _safe_int(latest_uc.get("cumulate_user"))
        elif uc.get("errcode"):
            api_notes.append(f"粉丝接口[{uc.get('errcode')}]")
            missing.append("累计粉丝(接口未授权)")

        us = _http_json(
            f"https://api.weixin.qq.com/datacube/getusersummary?access_token={token}",
            {"begin_date": yesterday, "end_date": yesterday},
            timeout=10,
        )
        if us.get("list") is not None and not us.get("errcode"):
            new_u = sum(int(x.get("new_user") or 0) for x in us["list"])
            cancel_u = sum(int(x.get("cancel_user") or 0) for x in us["list"])
            account_stats["yesterdayFollowers"] = new_u - cancel_u
        elif us.get("errcode"):
            missing.append("昨日涨粉(接口未授权)")

        # 2. 图文每日阅读统计
        art_sum = _http_json(
            f"https://api.weixin.qq.com/datacube/getarticlesummary?access_token={token}",
            {"begin_date": yesterday, "end_date": yesterday},
            timeout=10,
        )
        live_items: list[dict[str, Any]] = []
        if art_sum.get("list"):
            for row in art_sum["list"]:
                mid = str(row.get("msgid") or row.get("title") or "").strip()
                if not mid:
                    continue
                live_items.append({
                    "id": f"mp_{mid}",
                    "externalId": mid,
                    "platform": "wechat_mp",
                    "title": str(row.get("title") or mid),
                    "publishedDate": str(row.get("ref_date") or yesterday),
                    "publishedAt": str(row.get("ref_date") or yesterday),
                    "views": _safe_int(row.get("int_page_read_count")),
                    "shares": _safe_int(row.get("share_count")),
                    "collects": _safe_int(row.get("add_to_fav_count")),
                    "likes": _safe_int(row.get("like_num")),
                    "source": "wechat_mp_api",
                })
        elif art_sum.get("errcode"):
            api_notes.append(f"图文接口[{art_sum.get('errcode')}]")
            missing.append("官方图文阅读(个人未认证号需手动导入或录入)")

        if api_notes and not live_items and not account_stats:
            return {
                "ok": False,
                "status": "limited",
                "message": f"已连上微信 token，但数据统计接口受限（{'、'.join(api_notes)}，个人订阅号未开通 datacube 权限），已融合本地公众号文章与流量主数据",
                "account": account_stats,
                "items": live_items,
                "missingFields": missing,
            }

        return {
            "ok": True,
            "status": "ok",
            "message": f"已同步公众号官方接口（{len(live_items)} 篇图文）并融合本地文章数据",
            "account": account_stats,
            "items": live_items,
            "missingFields": missing,
        }
    except urllib.error.URLError as exc:
        return {
            "ok": False,
            "status": "network_error",
            "message": f"连接微信 API 失败: {exc.reason}",
            "account": {},
            "items": [],
            "missingFields": ["官方接口数据"],
        }
    except Exception as exc:
        return {
            "ok": False,
            "status": "error",
            "message": f"同步公众号接口异常: {exc}",
            "account": {},
            "items": [],
            "missingFields": ["官方接口数据"],
        }


# ---------------------------------------------------------------------------
# Unified Item Assembly (Merges Live Sync + Local Workspace + Manual/Ingest)
# ---------------------------------------------------------------------------

def _match_episode_for_douyin(title: str, episodes: list[dict[str, Any]]) -> dict[str, Any] | None:
    t_low = re.sub(r"\s+", "", (title or "").lower())
    if not t_low:
        return None
    for ep in episodes:
        et = re.sub(r"\s+", "", str(ep.get("title") or "").lower())
        slug = str(ep.get("dirSlug") or "").lower()
        if not et:
            continue
        if et == t_low or (len(et) >= 6 and (et[:10] in t_low or t_low[:10] in et)):
            return ep
        if slug and len(slug) >= 4 and slug in t_low:
            return ep
    return None


def _collect_unified_items(
    ws_meta: dict[str, Any],
    episodes: list[dict[str, Any]],
    articles: list[dict[str, Any]],
    live_cache: dict[str, Any],
    manual_store: dict[str, dict[str, dict[str, Any]]],
) -> list[dict[str, Any]]:
    """合并三平台内置数据源 + 自定义平台导入数据为统一结构。"""
    unified: dict[tuple[str, str], dict[str, Any]] = {}

    def _upsert(platform: str, item_id: str, patch: dict[str, Any]) -> None:
        key = (platform, item_id)
        cur = unified.get(key)
        if cur is None:
            cur = {
                "id": item_id,
                "platform": platform,
                "title": "",
                "slug": "",
                "linkType": "",
                "category": "其他",
                "publishedAt": "",
                "publishedDate": "",
                "coverUrl": None,
                "url": "",
                "views": None,
                "likes": None,
                "collects": None,
                "comments": None,
                "shares": None,
                "followersGain": None,
                "completionRate": None,
                "fiveSecRate": None,
                "twoSecBounce": None,
                "avgWatchSec": None,
                "coverCtr": None,
                "revenueYuan": None,
                "rpm": None,
                "recommend48h": None,
                "search7d": None,
                "trafficSources": [],
                "retentionCurve": [],
                "audience": {},
                "notes": "",
                "source": "local",
            }
            unified[key] = cur
        for k, v in patch.items():
            if v is not None and v != "" and v != []:
                cur[k] = v

    # 1. Local episodes -> Douyin & WeChat Channels
    matched_ep_slugs_for_dy: set[str] = set()
    dy_live_items = (live_cache.get("douyin") or {}).get("items") or []
    for raw in dy_live_items:
        ep = _match_episode_for_douyin(raw.get("title", ""), episodes)
        item_id = str(raw.get("id") or "")
        patch = dict(raw)
        if ep:
            matched_ep_slugs_for_dy.add(ep["dirSlug"])
            dm = ((ep.get("meta") or {}).get("metrics") or {}).get("douyin") or {}
            patch["slug"] = ep["dirSlug"]
            patch["linkType"] = "episode"
            patch["category"] = _normalize_category(ep.get("contentTrack"), raw.get("title", ""), ep.get("pipeline", ""))
            if (ep.get("render") or {}).get("coverUrl"):
                patch["coverUrl"] = ep["render"]["coverUrl"]
            if dm.get("views") is not None and patch.get("views") is None:
                patch["views"] = _safe_int(dm.get("views"))
            if dm.get("completionRate") is not None:
                patch["completionRate"] = _safe_num(dm.get("completionRate"))
            if dm.get("fiveSecRate") is not None:
                patch["fiveSecRate"] = _safe_num(dm.get("fiveSecRate"))
            if dm.get("twoSecBounce") is not None:
                patch["twoSecBounce"] = _safe_num(dm.get("twoSecBounce"))
            if dm.get("likes") is not None and patch.get("likes") is None:
                patch["likes"] = _safe_int(dm.get("likes"))
            if dm.get("shares") is not None and patch.get("shares") is None:
                patch["shares"] = _safe_int(dm.get("shares"))
            if dm.get("comments") is not None and patch.get("comments") is None:
                patch["comments"] = _safe_int(dm.get("comments"))
        else:
            patch["category"] = _normalize_category("", raw.get("title", ""))
        _upsert("douyin", item_id, patch)

    for ep in episodes:
        slug = ep["dirSlug"]
        meta = ep.get("meta") or {}
        plats = meta.get("platforms") or {}
        metrics = meta.get("metrics") or {}
        cover_url = (ep.get("render") or {}).get("coverUrl")
        cat = _normalize_category(ep.get("contentTrack"), ep.get("title", ""), ep.get("pipeline", ""))

        # Douyin local fallback for published or recorded episodes not in live CLI list
        dm = metrics.get("douyin") or {}
        dp = plats.get("douyin") or {}
        has_dy_data = any(dm.get(k) is not None for k in ("views", "likes", "comments", "shares", "completionRate"))
        if slug not in matched_ep_slugs_for_dy and (dp.get("published") or has_dy_data):
            pub_at = str(dp.get("publishedAt") or "")
            if not pub_at and (ep.get("render") or {}).get("finalMtime"):
                pub_at = _ts_to_str(ep["render"]["finalMtime"])
            _upsert("douyin", f"ep_{slug}", {
                "title": ep.get("title") or slug,
                "slug": slug,
                "linkType": "episode",
                "category": cat,
                "publishedAt": pub_at,
                "publishedDate": pub_at[:10] if len(pub_at) >= 10 else "",
                "coverUrl": cover_url,
                "url": str(dp.get("url") or ""),
                "views": _safe_int(dm.get("views")),
                "likes": _safe_int(dm.get("likes")),
                "comments": _safe_int(dm.get("comments")),
                "shares": _safe_int(dm.get("shares")),
                "completionRate": _safe_num(dm.get("completionRate")),
                "fiveSecRate": _safe_num(dm.get("fiveSecRate")),
                "twoSecBounce": _safe_num(dm.get("twoSecBounce")),
                "source": "workspace_local",
            })

        # WeChat Channels
        wm = metrics.get("wechat") or {}
        wp = plats.get("wechat") or {}
        has_wx_data = any(wm.get(k) is not None for k in ("views", "likes", "comments", "shares", "completionRate"))
        is_wx_primary = ep.get("primaryPlatform") == "wechat" or "wechat" in (ep.get("targetPlatforms") or [])
        if wp.get("published") or has_wx_data or (is_wx_primary and (ep.get("render") or {}).get("outBucket") == "published"):
            pub_at = str(wp.get("publishedAt") or "")
            if not pub_at and (ep.get("render") or {}).get("finalMtime"):
                pub_at = _ts_to_str(ep["render"]["finalMtime"])
            _upsert("wechat_channels", f"wx_{slug}", {
                "title": ep.get("title") or slug,
                "slug": slug,
                "linkType": "episode",
                "category": cat,
                "publishedAt": pub_at,
                "publishedDate": pub_at[:10] if len(pub_at) >= 10 else "",
                "coverUrl": cover_url,
                "url": str(wp.get("url") or ""),
                "views": _safe_int(wm.get("views")),
                "likes": _safe_int(wm.get("likes")),
                "comments": _safe_int(wm.get("comments")),
                "shares": _safe_int(wm.get("shares")),
                "completionRate": _safe_num(wm.get("completionRate")),
                "fiveSecRate": _safe_num(wm.get("fiveSecRate")),
                "twoSecBounce": _safe_num(wm.get("twoSecBounce")),
                "source": "workspace_local",
            })

    # 2. Local WeChat Official Account articles + live API merge
    for art in articles:
        slug = art["slug"]
        am = ((art.get("meta") or {}).get("metrics") or {})
        pub_at = str((art.get("meta") or {}).get("publishedAtBjt") or art.get("scheduleDateBjt") or "")
        views = _safe_int(am.get("views7d") if am.get("views7d") is not None else am.get("views48h"))
        _upsert("wechat_mp", f"mp_{slug}", {
            "title": art.get("title") or slug,
            "slug": slug,
            "linkType": "article",
            "category": _normalize_category(art.get("track"), art.get("title", "")),
            "publishedAt": pub_at,
            "publishedDate": pub_at[:10] if len(pub_at) >= 10 else "",
            "coverUrl": (art.get("build") or {}).get("coverUrl"),
            "url": str(art.get("sourceUrl") or ""),
            "views": views,
            "shares": _safe_int(am.get("shares48h")),
            "collects": _safe_int(am.get("collects48h")),
            "recommend48h": _safe_int(am.get("recommend48h")),
            "search7d": _safe_int(am.get("search7d")),
            "revenueYuan": _safe_num(am.get("revenueYuan")),
            "rpm": _safe_num(am.get("rpm")),
            "source": "workspace_local",
        })

    for raw in (live_cache.get("wechat_mp") or {}).get("items") or []:
        _upsert("wechat_mp", str(raw["id"]), raw)

    # 3. Manual / Ingested items (can enrich built-in items OR populate custom platforms)
    for plat_id, items_map in (manual_store or {}).items():
        if not isinstance(items_map, dict):
            continue
        for item_id, rec in items_map.items():
            if not isinstance(rec, dict):
                continue
            patch = dict(rec)
            patch["platform"] = plat_id
            patch["id"] = item_id
            if patch.get("category"):
                patch["category"] = _normalize_category(patch["category"], str(patch.get("title") or ""))
            _upsert(plat_id, item_id, patch)

    return list(unified.values())


# ---------------------------------------------------------------------------
# Metrics, Ranking & Auto-Diagnosis
# ---------------------------------------------------------------------------

def _enrich_and_diagnose(items: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, dict[str, float | None]]]:
    """计算每千播放涨粉、互动总分、全账号中位数、排名与单条诊断结论。"""
    # Compute derived metrics per item
    for it in items:
        views = _safe_num(it.get("views"))
        followers = _safe_num(it.get("followersGain"))
        likes = _safe_int(it.get("likes")) or 0
        collects = _safe_int(it.get("collects")) or 0
        comments = _safe_int(it.get("comments")) or 0
        shares = _safe_int(it.get("shares")) or 0

        has_any_inter = any(it.get(k) is not None for k in ("likes", "collects", "comments", "shares"))
        interactions = (likes + collects + comments + shares) if has_any_inter else None
        weighted = round(likes * 1.0 + collects * 2.5 + comments * 3.0 + shares * 3.5, 1) if has_any_inter else None

        fpk: float | None = None
        if views is not None and views > 0 and followers is not None:
            fpk = round((followers / views) * 1000.0, 2)

        eng_rate: float | None = None
        if views is not None and views > 0 and interactions is not None:
            eng_rate = round((interactions / views) * 100.0, 2)

        it["interactions"] = interactions
        it["weightedScore"] = weighted
        it["followersPer1kViews"] = fpk
        it["engagementRate"] = eng_rate
        it["categoryColor"] = CATEGORY_COLORS.get(it.get("category") or "其他", "#94a3b8")

    # Compute per-platform medians
    by_plat: dict[str, list[dict[str, Any]]] = {}
    for it in items:
        by_plat.setdefault(it["platform"], []).append(it)

    medians: dict[str, dict[str, float | None]] = {}
    for plat_id, plist in by_plat.items():
        medians[plat_id] = {
            "views": _median_or_none([x["views"] for x in plist]),
            "followersPer1kViews": _median_or_none([x["followersPer1kViews"] for x in plist]),
            "engagementRate": _median_or_none([x["engagementRate"] for x in plist]),
            "weightedScore": _median_or_none([x["weightedScore"] for x in plist]),
            "completionRate": _median_or_none([x["completionRate"] for x in plist]),
            "rpm": _median_or_none([x["rpm"] for x in plist]),
        }

        # Rank items within platform
        def _assign_rank(field: str, rank_key: str) -> None:
            valid = [x for x in plist if x.get(field) is not None]
            valid.sort(key=lambda x: float(x[field]), reverse=True)
            total_v = len(valid)
            for idx, x in enumerate(valid, 1):
                x.setdefault("ranks", {})[rank_key] = {"rank": idx, "total": total_v}

        _assign_rank("views", "views")
        _assign_rank("followersPer1kViews", "followersPer1kViews")
        _assign_rank("weightedScore", "weightedScore")
        _assign_rank("completionRate", "completionRate")
        _assign_rank("rpm", "rpm")

        med = medians[plat_id]
        for x in plist:
            x["diagnosis"] = _diagnose_item(x, med, len(plist))

    # Sort default: publishedDate desc, then weightedScore desc
    items.sort(
        key=lambda x: (
            str(x.get("publishedAt") or ""),
            float(x.get("followersPer1kViews") if x.get("followersPer1kViews") is not None else -1),
            float(x.get("weightedScore") if x.get("weightedScore") is not None else -1),
        ),
        reverse=True,
    )
    return items, medians


def _diagnose_item(item: dict[str, Any], med: dict[str, float | None], sample_size: int) -> dict[str, str]:
    """严格基于实测数字 vs 账号中位数生成一句话结论/亮点/问题/下一步建议。"""
    views = item.get("views")
    fpk = item.get("followersPer1kViews")
    ws = item.get("weightedScore")
    comp = item.get("completionRate")
    bounce = item.get("twoSecBounce")
    comments = item.get("comments")
    collects = item.get("collects")
    likes = item.get("likes")
    rpm = item.get("rpm")

    has_metrics = any(v is not None for v in (views, ws, comp, rpm))
    if not has_metrics:
        return {
            "conclusion": "尚未采集到有效播放或互动数据，暂无法判断。",
            "highlight": "等待同步或手动补录播放、涨粉、完播等核心指标。",
            "issue": "当前缺少实测指标，无法与账号中位数对比。",
            "nextStep": "点击「补录指标」或执行「一键同步」后再查看诊断。",
        }

    if sample_size < 3:
        return {
            "conclusion": "当前平台样本不足 3 条，暂无法建立账号中位数基准。",
            "highlight": f"已记录基础数据（播放 {views if views is not None else '--'} / 互动分 {ws if ws is not None else '--'}）。",
            "issue": "样本量偏少，暂不输出横向强弱结论。",
            "nextStep": "继续积累至 3 条以上作品数据后自动激活中位数对比。",
        }

    # Build grounded conclusion
    if fpk is not None and med.get("followersPer1kViews") is not None:
        m_fpk = med["followersPer1kViews"]
        if fpk >= m_fpk * 1.2:
            conclusion = f"涨粉效率跑赢大盘：每千播放涨粉 {fpk}（账号中位数 {m_fpk}）。"
        elif fpk <= m_fpk * 0.7:
            conclusion = f"涨粉转化偏弱：每千播放涨粉 {fpk}，低于账号中位数 {m_fpk}。"
        else:
            conclusion = f"表现处于账号常规区间：每千播放涨粉 {fpk}（中位数 {m_fpk}）。"
    elif rpm is not None and med.get("rpm") is not None:
        m_rpm = med["rpm"]
        if rpm >= m_rpm * 1.15:
            conclusion = f"高变现效率文章：RPM ¥{rpm}/千读（中位数 ¥{m_rpm}）。"
        else:
            conclusion = f"公众号阅读 {views if views is not None else '--'}，RPM ¥{rpm}/千读（中位数 ¥{m_rpm}）。"
    elif ws is not None and med.get("weightedScore") is not None:
        m_ws = med["weightedScore"]
        if ws >= m_ws * 1.3:
            conclusion = f"高互动表现：综合互动分 {ws}（账号中位数 {m_ws}）。"
        elif ws <= m_ws * 0.6:
            conclusion = f"互动偏冷：综合互动分 {ws}，低于账号中位数 {m_ws}。"
        else:
            conclusion = f"互动平稳：综合互动分 {ws}（账号中位数 {m_ws}）。"
    else:
        conclusion = f"已记录播放/阅读 {views if views is not None else '--'}，建议补齐涨粉与完播率以做深度诊断。"

    # Highlight
    highlights = []
    if fpk is not None and med.get("followersPer1kViews") is not None and fpk >= med["followersPer1kViews"]:
        highlights.append(f"每千播放涨粉 {fpk} 高于或持平中位数 {med['followersPer1kViews']}")
    if comp is not None and med.get("completionRate") is not None and comp >= med["completionRate"]:
        highlights.append(f"完播率 {comp}% 优于中位数 {med['completionRate']}%")
    if collects is not None and likes is not None and likes > 0 and collects / likes >= 0.4:
        highlights.append(f"收藏 {collects} / 点赞 {likes}，干货收藏比高达 {round(collects / likes, 2)}")
    if rpm is not None and rpm >= 6:
        highlights.append(f"流量主 RPM 达 ¥{rpm}/千读")
    highlight = "；".join(highlights) if highlights else f"基础数据已入库（互动分 {ws if ws is not None else '--'}，播放 {views if views is not None else '--'}）。"

    # Issue
    issues = []
    if bounce is not None and bounce > 30:
        issues.append(f"2秒跳出率 {bounce}% 偏高（红线 ≤30%）")
    if comments == 0 and ((likes or 0) >= 3 or (collects or 0) >= 2):
        issues.append(f"有赞/藏（赞 {likes or 0}、藏 {collects or 0}）但 0 评论，缺少互动撬动")
    if fpk is not None and med.get("followersPer1kViews") is not None and fpk < med["followersPer1kViews"] * 0.8:
        issues.append(f"每千播放涨粉 {fpk} 低于中位数 {med['followersPer1kViews']}")
    if views is None:
        issues.append("未采集到播放/阅读量，暂无法计算每千播放涨粉与互动率")
    issue = "；".join(issues) if issues else "暂无明显短板，核心指标接近或高于账号中位数。"

    # Next step
    if comments == 0 and ((likes or 0) >= 3 or (collects or 0) >= 2):
        next_step = "立即补发一条二选一提问置顶首评，拉动评论区互动触发二次推流。"
    elif bounce is not None and bounce > 30:
        next_step = "同题材下一期优化前 2 秒首帧画面与直给结论钩子，压低 2 秒跳出率。"
    elif fpk is not None and med.get("followersPer1kViews") is not None and fpk >= med["followersPer1kViews"] * 1.2:
        next_step = f"同分类「{item.get('category', '其他')}」具备高涨粉潜力，可围绕该选题做系列化延展。"
    elif views is None:
        next_step = "从创作者后台补录播放量与涨粉数，解锁每千播放涨粉排名。"
    else:
        next_step = "持续跟踪 48h/7d 长尾走势，对照同类高分作品复用标题与封面结构。"

    return {
        "conclusion": conclusion,
        "highlight": highlight,
        "issue": issue,
        "nextStep": next_step,
    }


# ---------------------------------------------------------------------------
# Sync, Snapshot Writing & Universal Ingest
# ---------------------------------------------------------------------------

def _summarize_platform_totals(items: list[dict[str, Any]], platform_id: str, extra_account: dict[str, Any] | None = None) -> dict[str, Any]:
    plist = [x for x in items if x["platform"] == platform_id]
    views = sum(int(x["views"]) for x in plist if x.get("views") is not None)
    has_views = any(x.get("views") is not None for x in plist)
    followers = sum(int(x["followersGain"]) for x in plist if x.get("followersGain") is not None)
    has_followers = any(x.get("followersGain") is not None for x in plist)
    likes = sum(int(x["likes"]) for x in plist if x.get("likes") is not None)
    collects = sum(int(x["collects"]) for x in plist if x.get("collects") is not None)
    comments = sum(int(x["comments"]) for x in plist if x.get("comments") is not None)
    shares = sum(int(x["shares"]) for x in plist if x.get("shares") is not None)
    interactions = likes + collects + comments + shares
    revenue = round(sum(float(x["revenueYuan"]) for x in plist if x.get("revenueYuan") is not None), 2)
    return {
        "count": len(plist),
        "views": views if has_views else None,
        "followersGain": followers if has_followers else None,
        "likes": likes,
        "collects": collects,
        "comments": comments,
        "shares": shares,
        "interactions": interactions,
        "revenueYuan": revenue if any(x.get("revenueYuan") is not None for x in plist) else None,
        "account": extra_account or {},
    }


def sync_platforms(target_platforms: list[str] | None = None) -> dict[str, Any]:
    """执行只读多平台同步并写入当日快照（out/analytics/snapshots/YYYY-MM-DD.json）。"""
    all_plats = list_platforms()
    all_ids = [p["id"] for p in all_plats]
    targets = [p for p in (target_platforms or all_ids) if p in all_ids]
    now = _now_str()
    today = _today_str()

    # Load previous live cache if present
    today_snap = load_snapshot(today) or {}
    live_cache = dict(today_snap.get("liveCache") or {})
    sync_results: dict[str, Any] = {}

    if "douyin" in targets:
        dy_res = _sync_douyin_live()
        sync_results["douyin"] = {
            "lastSyncAt": now,
            "status": dy_res["status"],
            "message": dy_res["message"],
            "missingFields": dy_res.get("missingFields") or [],
            "fetchedCount": len(dy_res.get("items") or []),
        }
        if dy_res["ok"]:
            live_cache["douyin"] = {"items": dy_res["items"], "syncedAt": now}

    if "wechat_mp" in targets:
        mp_res = _sync_wechat_mp_live()
        sync_results["wechat_mp"] = {
            "lastSyncAt": now,
            "status": mp_res["status"],
            "message": mp_res["message"],
            "missingFields": mp_res.get("missingFields") or [],
            "fetchedCount": len(mp_res.get("items") or []),
        }
        if mp_res.get("items") or mp_res.get("account"):
            live_cache["wechat_mp"] = {
                "items": mp_res.get("items") or [],
                "account": mp_res.get("account") or {},
                "syncedAt": now,
            }

    if "wechat_channels" in targets:
        sync_results["wechat_channels"] = {
            "lastSyncAt": now,
            "status": "ok",
            "message": "已汇总本地视频号剧集与导入快照（视频号无公开个人数据 API，支持粘贴/接口推送）",
            "missingFields": ["官方自动拉取(需粘贴导入或脚本推送)"],
            "fetchedCount": 0,
        }

    for pid in targets:
        if pid not in ("douyin", "wechat_mp", "wechat_channels"):
            sync_results[pid] = {
                "lastSyncAt": now,
                "status": "ok",
                "message": "已刷新自定义平台快照数据",
                "missingFields": [],
                "fetchedCount": 0,
            }

    # Assemble unified items and write today's snapshot
    ws_meta = load_workspace_meta()
    episodes = list_all_episodes(ws_meta, slim=True)
    articles = list_all_articles(ws_meta)

    with _DASH_LOCK:
        reg = _load_registry_unlocked()
        reg.setdefault("syncStatus", {}).update(sync_results)
        _save_registry_unlocked(reg)
        manual_store = _load_manual_store_unlocked()

    items = _collect_unified_items(ws_meta, episodes, articles, live_cache, manual_store)
    platform_totals: dict[str, Any] = {}
    for p in all_plats:
        pid = p["id"]
        extra_acc = (live_cache.get(pid) or {}).get("account") or {}
        platform_totals[pid] = _summarize_platform_totals(items, pid, extra_acc)

    snapshot = {
        "date": today,
        "updatedAt": now,
        "platformTotals": platform_totals,
        "liveCache": live_cache,
        "itemCount": len(items),
    }
    with _DASH_LOCK:
        _save_snapshot_unlocked(today, snapshot)

    return {
        "ok": True,
        "date": today,
        "updatedAt": now,
        "syncResults": sync_results,
        "itemCount": len(items),
    }


def ingest_items(platform_id: str, rows: list[dict[str, Any]], snapshot_date: str | None = None) -> dict[str, Any]:
    """通用数据接入入口：支持视频号、抖音、公众号及任意自定义平台批量导入或外部脚本推送。"""
    all_ids = {p["id"] for p in list_platforms()}
    if platform_id not in all_ids:
        raise ValueError(f"未知平台 {platform_id}，请先注册该平台")
    if not rows:
        raise ValueError("导入数据不能为空")

    now = _now_str()
    date_str = snapshot_date if (snapshot_date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", snapshot_date)) else _today_str()
    ingested = 0

    with _DASH_LOCK:
        manual_store = _load_manual_store_unlocked()
        plat_bucket = manual_store.setdefault(platform_id, {})
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            title = str(row.get("title") or "").strip()
            raw_id = str(row.get("id") or row.get("externalId") or row.get("slug") or "").strip()
            if not raw_id and not title:
                continue
            item_id = raw_id or f"{platform_id}_{abs(hash(title)) % 100000000}_{idx}"
            cur = dict(plat_bucket.get(item_id) or {})
            cur["id"] = item_id
            cur["platform"] = platform_id
            if title:
                cur["title"] = title
            for str_k in ("slug", "category", "publishedAt", "publishedDate", "coverUrl", "url", "notes"):
                if row.get(str_k) not in (None, ""):
                    cur[str_k] = str(row[str_k]).strip()
            if cur.get("publishedAt") and not cur.get("publishedDate"):
                cur["publishedDate"] = cur["publishedAt"][:10]
            for int_k in ("views", "likes", "collects", "comments", "shares", "followersGain", "recommend48h", "search7d"):
                if row.get(int_k) not in (None, ""):
                    v = _safe_int(row[int_k])
                    if v is not None:
                        cur[int_k] = v
            for flt_k in ("completionRate", "fiveSecRate", "twoSecBounce", "avgWatchSec", "coverCtr", "revenueYuan", "rpm"):
                if row.get(flt_k) not in (None, ""):
                    v = _safe_num(row[flt_k])
                    if v is not None:
                        cur[flt_k] = v
            if isinstance(row.get("trafficSources"), list):
                cur["trafficSources"] = row["trafficSources"]
            if isinstance(row.get("retentionCurve"), list):
                cur["retentionCurve"] = row["retentionCurve"]
            if isinstance(row.get("audience"), dict):
                cur["audience"] = row["audience"]
            cur["source"] = str(row.get("source") or "ingest")
            cur["updatedAt"] = now
            plat_bucket[item_id] = cur
            ingested += 1

        _save_manual_store_unlocked(manual_store)
        reg = _load_registry_unlocked()
        reg.setdefault("syncStatus", {})[platform_id] = {
            "lastSyncAt": now,
            "status": "ok",
            "message": f"最近导入/推送 {ingested} 条数据（快照 {date_str}）",
            "missingFields": [],
            "fetchedCount": ingested,
        }
        _save_registry_unlocked(reg)

    # Refresh snapshot totals for date_str
    ws_meta = load_workspace_meta()
    episodes = list_all_episodes(ws_meta, slim=True)
    articles = list_all_articles(ws_meta)
    cur_snap = load_snapshot(date_str) or {}
    live_cache = cur_snap.get("liveCache") or {}
    items = _collect_unified_items(ws_meta, episodes, articles, live_cache, manual_store)
    platform_totals = {
        p["id"]: _summarize_platform_totals(items, p["id"], (live_cache.get(p["id"]) or {}).get("account") or {})
        for p in list_platforms()
    }
    with _DASH_LOCK:
        _save_snapshot_unlocked(date_str, {
            "date": date_str,
            "updatedAt": now,
            "platformTotals": platform_totals,
            "liveCache": live_cache,
            "itemCount": len(items),
        })

    return {"ok": True, "platform": platform_id, "ingestedCount": ingested, "snapshotDate": date_str}


def update_single_item(platform_id: str, item_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    row = dict(patch)
    row["id"] = item_id
    row["source"] = "manual_edit"
    return ingest_items(platform_id, [row])


# ---------------------------------------------------------------------------
# Daily Publishing Brief: Today Published & Tomorrow Recommended
# ---------------------------------------------------------------------------

_WEEKDAYS_CN = "一二三四五六日"


def _load_winning_weights() -> dict[str, Any]:
    if WINNING_WEIGHTS_FILE.is_file():
        try:
            data = json.loads(WINNING_WEIGHTS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"track_bonus": {}, "boost_keywords": {}, "penalty_keywords": {}}


def _bjt_date_from_str(dt_str: str, *, assume_bjt: bool = False) -> str:
    """将本地时间戳或 BJT 日期字符串统一解析为 YYYY-MM-DD（北京时间）。"""
    s = (dt_str or "").strip()
    if not s:
        return ""
    if assume_bjt:
        return s[:10] if len(s) >= 10 and s[4] == "-" else ""
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            dt = datetime.strptime(s[:19], fmt)
            local_tz = datetime.now().astimezone().tzinfo
            return dt.replace(tzinfo=local_tz).astimezone(BJT_TZ).strftime("%Y-%m-%d")
        except ValueError:
            continue
    try:
        dt_iso = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt_iso.tzinfo is None:
            dt_iso = dt_iso.replace(tzinfo=datetime.now().astimezone().tzinfo)
        return dt_iso.astimezone(BJT_TZ).strftime("%Y-%m-%d")
    except ValueError:
        pass
    return s[:10] if len(s) >= 10 and s[4] == "-" else ""


def _bjt_date_from_ts(ts: Any) -> str:
    n = _safe_num(ts)
    if n is None or n <= 0:
        return ""
    if n > 1e11:
        n = n / 1000.0
    try:
        return datetime.fromtimestamp(n, tz=BJT_TZ).strftime("%Y-%m-%d")
    except (OverflowError, OSError, ValueError):
        return ""


def _score_text_weights(text: str, track: str, weights: dict[str, Any]) -> tuple[float, list[str]]:
    """按 config/winning_weights.json 给标题/主题/赛道打分并返回命中词。"""
    low = (text or "").lower()
    score = 0.0
    hits: list[str] = []
    t_bonus = (weights.get("track_bonus") or {}).get(track)
    if isinstance(t_bonus, (int, float)):
        score += float(t_bonus)
        if t_bonus > 0:
            hits.append(f"赛道加权 +{int(t_bonus)}")
    for kw, w in (weights.get("boost_keywords") or {}).items():
        if kw and kw.lower() in low and isinstance(w, (int, float)):
            score += float(w)
            hits.append(f"命中「{kw}」+{int(w)}")
    for kw, w in (weights.get("penalty_keywords") or {}).items():
        if kw and kw.lower() in low and isinstance(w, (int, float)):
            score += float(w)
            hits.append(f"降权词「{kw}」{int(w)}")
    return score, hits


def _build_daily_publishing_brief(
    *,
    platforms: list[dict[str, Any]],
    all_items: list[dict[str, Any]],
    episodes: list[dict[str, Any]],
    articles: list[dict[str, Any]],
    ideas: list[dict[str, Any]],
    categories: list[dict[str, Any]],
    active_filter: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """生成首页核心模块：「今天发了什么」与「明天发什么」（严格基于工作区实测数据与北京时间排期）。"""
    now_bjt = datetime.now(BJT_TZ)
    tomorrow_bjt_dt = now_bjt + timedelta(days=1)
    today_bjt = now_bjt.strftime("%Y-%m-%d")
    tomorrow_bjt = tomorrow_bjt_dt.strftime("%Y-%m-%d")
    today_local = datetime.now().strftime("%Y-%m-%d")
    weights = _load_winning_weights()
    plat_lookup = {p["id"]: p for p in platforms}
    cat_lookup = {c["name"]: c for c in categories}
    ep_by_slug = {e["dirSlug"]: e for e in episodes}
    schedules = list_schedules()

    # ---------------- 1. 今天发了什么 (todayPublished) ----------------
    today_items: list[dict[str, Any]] = []
    seen_today: set[tuple[str, str]] = set()

    def _add_today(rec: dict[str, Any]) -> None:
        key = (rec["platform"], rec.get("slug") or rec["id"])
        if key in seen_today:
            return
        seen_today.add(key)
        today_items.append(rec)

    # 1a. 公众号：今日已发布或已推草稿箱（严格按北京时间）
    mp_meta = plat_lookup.get("wechat_mp", {"shortName": "公众号", "color": "#f5c518"})
    for art in articles:
        am = art.get("meta") or {}
        status = str(am.get("status") or "draft")
        pub_bjt = _bjt_date_from_str(str(am.get("publishedAtBjt") or ""), assume_bjt=True)
        push_bjt = _bjt_date_from_str(str(am.get("pushedAtBjt") or ""), assume_bjt=True)
        sched_bjt = str(art.get("scheduleDateBjt") or "").strip()
        is_pub_today = (status == "published" and (pub_bjt == today_bjt or sched_bjt == today_bjt))
        is_push_today = (status == "draft_pushed" and (sched_bjt == today_bjt or (not sched_bjt and push_bjt == today_bjt)))
        if is_pub_today or is_push_today:
            cat = _normalize_category(art.get("track"), art.get("title", ""))
            m = am.get("metrics") or {}
            views = _safe_int(m.get("views7d") if m.get("views7d") is not None else m.get("views48h"))
            _add_today({
                "platform": "wechat_mp",
                "platformName": mp_meta["shortName"],
                "platformColor": mp_meta["color"],
                "id": f"mp_{art['slug']}",
                "slug": art["slug"],
                "linkType": "article",
                "title": art.get("title") or art["slug"],
                "category": cat,
                "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                "publishedAt": str(am.get("publishedAtBjt") or am.get("pushedAtBjt") or f"{today_bjt} {art.get('scheduleSlotBjt') or ''}").strip(),
                "status": "published" if is_pub_today else "draft_pushed",
                "statusLabel": "已发布" if is_pub_today else "已推草稿箱",
                "coverUrl": (art.get("build") or {}).get("coverUrl"),
                "views": views,
                "likes": None,
                "interactions": None,
            })

    # 1b. 统一作品列表中今日发布的条目（抖音 / 视频号 / 自定义平台）
    for it in all_items:
        pid = it["platform"]
        if pid == "wechat_mp":
            continue
        pub_at = str(it.get("publishedAt") or it.get("publishedDate") or "")
        if not pub_at:
            continue
        bjt_d = _bjt_date_from_str(pub_at, assume_bjt=False)
        raw_d = pub_at[:10]
        if bjt_d == today_bjt or (raw_d == today_bjt and len(pub_at) <= 10) or (raw_d == today_local and today_local == today_bjt):
            pm = plat_lookup.get(pid, {"shortName": pid, "color": "#94a3b8"})
            _add_today({
                "platform": pid,
                "platformName": pm["shortName"],
                "platformColor": pm["color"],
                "id": it["id"],
                "slug": it.get("slug") or "",
                "linkType": it.get("linkType") or "",
                "title": it.get("title") or it["id"],
                "category": it.get("category") or "其他",
                "categoryColor": it.get("categoryColor") or "#94a3b8",
                "publishedAt": pub_at,
                "status": "published",
                "statusLabel": "已发布",
                "coverUrl": it.get("coverUrl"),
                "views": it.get("views"),
                "likes": it.get("likes"),
                "interactions": it.get("interactions"),
            })

    # 1c. 抖音定时队列中今天待触发/已触发的任务
    dy_meta = plat_lookup.get("douyin", {"shortName": "抖音", "color": "#5ac8fa"})
    for job in schedules:
        st = str(job.get("status") or "")
        if st not in ("scheduled", "triggered"):
            continue
        job_bjt = _bjt_date_from_ts(job.get("scheduledTs")) or _bjt_date_from_str(str(job.get("scheduledAt") or ""))
        if job_bjt != today_bjt:
            continue
        slug = str(job.get("slug") or "")
        ep = ep_by_slug.get(slug)
        title = (ep.get("title") if ep else None) or slug or "抖音定时任务"
        cat = _normalize_category(ep.get("contentTrack") if ep else "", title, ep.get("pipeline", "") if ep else "")
        _add_today({
            "platform": "douyin",
            "platformName": dy_meta["shortName"],
            "platformColor": dy_meta["color"],
            "id": f"sched_{job.get('id')}",
            "slug": slug,
            "linkType": "episode" if ep else "",
            "title": title,
            "category": cat,
            "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
            "publishedAt": str(job.get("scheduledAt") or ""),
            "status": "published" if st == "triggered" else "scheduled",
            "statusLabel": "定时已发" if st == "triggered" else "今日定时待发",
            "coverUrl": (ep.get("render") or {}).get("coverUrl") if ep else None,
            "views": None,
            "likes": None,
            "interactions": None,
        })

    scoped_today_items = today_items if active_filter == "all" else [x for x in today_items if x["platform"] == active_filter]

    platform_summary: list[dict[str, Any]] = []
    for p in platforms:
        pid = p["id"]
        if active_filter != "all" and pid != active_filter:
            continue
        p_items = [x for x in today_items if x["platform"] == pid]
        pub_cnt = sum(1 for x in p_items if x["status"] == "published")
        draft_cnt = sum(1 for x in p_items if x["status"] == "draft_pushed")
        sched_cnt = sum(1 for x in p_items if x["status"] == "scheduled")
        if pub_cnt > 0:
            st_code = "done"
            st_label = f"已发 {pub_cnt} 条" + (f" · 定时 {sched_cnt}" if sched_cnt else "")
        elif draft_cnt > 0:
            st_code = "scheduled"
            st_label = f"今日草稿待发 {draft_cnt} 篇"
        elif sched_cnt > 0:
            st_code = "scheduled"
            st_label = f"今日定时 {sched_cnt} 条"
        else:
            st_code = "empty"
            st_label = "今日未发"
        platform_summary.append({
            "platform": pid,
            "name": p["shortName"],
            "color": p["color"],
            "count": len(p_items),
            "status": st_code,
            "statusLabel": st_label,
        })

    today_published = {
        "dateBjt": today_bjt,
        "dateLabel": f"{today_bjt}（北京时间 · 周{_WEEKDAYS_CN[now_bjt.weekday()]}）",
        "totalCount": len(scoped_today_items),
        "platformSummary": platform_summary,
        "items": scoped_today_items,
    }

    # ---------------- 2. 明天发什么 (tomorrowPlan) ----------------
    unused_ideas = [i for i in ideas if not i.get("hasEpisode")]
    tomorrow_platforms: list[dict[str, Any]] = []

    def _cat_bonus_and_reason(cat_name: str) -> tuple[float, str]:
        cs = cat_lookup.get(cat_name)
        if not cs:
            return 0.0, ""
        if cs.get("followersPer1kViews") is not None:
            return min(15.0, float(cs["followersPer1kViews"]) * 0.5), f"「{cat_name}」类目每千播放涨粉 {cs['followersPer1kViews']}"
        if cs.get("avgWeightedScore"):
            return min(12.0, float(cs["avgWeightedScore"]) * 0.15), f"「{cat_name}」类目均互动分 {cs['avgWeightedScore']}（{cs['count']}条）"
        return 0.0, ""

    # 2a. 抖音明日推荐
    if active_filter in ("all", "douyin"):
        dy_cands: list[dict[str, Any]] = []
        scheduled_dy_slugs: set[str] = set()
        for job in schedules:
            if job.get("status") != "scheduled":
                continue
            job_bjt = _bjt_date_from_ts(job.get("scheduledTs")) or _bjt_date_from_str(str(job.get("scheduledAt") or ""))
            if job_bjt != tomorrow_bjt:
                continue
            slug = str(job.get("slug") or "")
            ep = ep_by_slug.get(slug)
            scheduled_dy_slugs.add(slug)
            title = (ep.get("title") if ep else None) or slug
            cat = _normalize_category(ep.get("contentTrack") if ep else "", title, ep.get("pipeline", "") if ep else "")
            dy_cands.append({
                "kind": "episode",
                "slug": slug,
                "title": title,
                "category": cat,
                "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                "coverUrl": (ep.get("render") or {}).get("coverUrl") if ep else None,
                "readiness": "scheduled",
                "readinessLabel": "已排期定时",
                "score": 1000.0,
                "reasons": [f"已在抖音定时队列排期（{job.get('scheduledAt') or tomorrow_bjt}）", "到点将自动执行投稿，建议提前核对封面与首评"],
                "actionType": "open_episode_publish",
                "actionLabel": "查看排期",
                "scheduledAt": str(job.get("scheduledAt") or ""),
            })

        ready_dy_count = 0
        for ep in episodes:
            slug = ep["dirSlug"]
            if slug in scheduled_dy_slugs:
                continue
            render = ep.get("render") or {}
            meta = ep.get("meta") or {}
            dp = (meta.get("platforms") or {}).get("douyin") or {}
            if dp.get("published") or render.get("outBucket") in ("published", "archived"):
                continue
            is_dy = ep.get("primaryPlatform") == "douyin" or "douyin" in (ep.get("targetPlatforms") or [])
            if not is_dy:
                continue
            has_final = bool(render.get("hasFinal"))
            has_cover = bool(render.get("hasCover"))
            if has_final:
                ready_dy_count += 1
            title = ep.get("title") or slug
            track = str(ep.get("contentTrack") or "")
            cat = _normalize_category(track, title, ep.get("pipeline", ""))
            sc = 120.0 if has_final else 40.0
            reasons: list[str] = []
            if has_final:
                dur = render.get("actualDurationSec")
                reasons.append("成片已渲染就绪" + (f"（{round(float(dur))}s）" if dur else "") + (" + 封面齐全" if has_cover else "，缺封面"))
            else:
                reasons.append("脚本已建档，尚未渲染成片")
            if has_cover:
                sc += 15.0
            if ep.get("primaryPlatform") == "douyin":
                sc += 20.0
            w_sc, w_hits = _score_text_weights(f"{title} {ep.get('topic') or ''} {' '.join(ep.get('tags') or [])}", track, weights)
            sc += w_sc
            if w_hits:
                reasons.append("；".join(w_hits[:2]))
            c_sc, c_reason = _cat_bonus_and_reason(cat)
            sc += c_sc
            if c_reason:
                reasons.append(c_reason)
            if (ep.get("validation") or {}).get("status") == "ok":
                sc += 8.0
            dy_cands.append({
                "kind": "episode",
                "slug": slug,
                "title": title,
                "category": cat,
                "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                "coverUrl": render.get("coverUrl"),
                "readiness": "ready" if has_final else "needs_render",
                "readinessLabel": "成片就绪·可直接发" if has_final else "脚本待渲染",
                "score": round(sc, 1),
                "reasons": reasons[:3],
                "actionType": "open_episode_publish" if has_final else "open_episode_script",
                "actionLabel": "去发布" if has_final else "去渲染",
                "scheduledAt": "",
            })

        if len(dy_cands) < 3:
            for idea in unused_ideas:
                if len(dy_cands) >= 3:
                    break
                title = idea.get("title") or ""
                cat = _normalize_category(idea.get("mainType"), title)
                is_ai_tool = (idea.get("mainType") == "ai_tools" or cat == "开源工具")
                w_sc, w_hits = _score_text_weights(f"{title} {idea.get('topic') or ''}", str(idea.get("mainType") or ""), weights)
                sc = (25.0 if is_ai_tool else 12.0) + (8.0 if idea.get("priority") == "S" else 0.0) + w_sc
                reasons = [f"选题库优先级 {idea.get('priority') or 'S'}，尚未制作"]
                if w_hits:
                    reasons.append("；".join(w_hits[:2]))
                elif idea.get("logic"):
                    reasons.append(str(idea["logic"])[:46])
                dy_cands.append({
                    "kind": "idea",
                    "slug": idea.get("slug") or "",
                    "title": title,
                    "category": cat,
                    "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                    "coverUrl": None,
                    "readiness": "idea",
                    "readinessLabel": "选题待制作",
                    "score": round(sc, 1),
                    "reasons": reasons[:3],
                    "actionType": "create_episode",
                    "actionLabel": "一键新建",
                    "scheduledAt": "",
                })

        dy_cands.sort(key=lambda x: x["score"], reverse=True)
        tomorrow_platforms.append({
            "platform": "douyin",
            "name": dy_meta["shortName"],
            "fullName": "抖音开放平台",
            "color": dy_meta["color"],
            "recommendedWindow": "12:30–13:20 / 19:00–21:00 BJT",
            "strategyHint": "优先开源工具/实操短视频（48–56s），按成片就绪度 + 爆款权重排序",
            "primary": dy_cands[0] if dy_cands else None,
            "backups": dy_cands[1:3],
            "pendingReadyCount": ready_dy_count,
            "warning": "" if (ready_dy_count > 0 or scheduled_dy_slugs) else "当前抖音待发队列无已渲染成片，建议今晚先渲染或新建一条",
        })

    # 2b. 视频号明日推荐
    if active_filter in ("all", "wechat_channels"):
        wx_meta = plat_lookup.get("wechat_channels", {"shortName": "视频号", "color": "#34c78a"})
        wx_cands: list[dict[str, Any]] = []
        ready_wx_count = 0
        for ep in episodes:
            slug = ep["dirSlug"]
            render = ep.get("render") or {}
            meta = ep.get("meta") or {}
            wp = (meta.get("platforms") or {}).get("wechat") or {}
            if wp.get("published") or render.get("outBucket") in ("published", "archived"):
                continue
            is_wx = ep.get("primaryPlatform") == "wechat" or "wechat" in (ep.get("targetPlatforms") or [])
            if not is_wx:
                continue
            has_final = bool(render.get("hasFinal"))
            has_cover = bool(render.get("hasCover"))
            if has_final:
                ready_wx_count += 1
            title = ep.get("title") or slug
            track = str(ep.get("contentTrack") or "")
            cat = _normalize_category(track, title, ep.get("pipeline", ""))
            sc = 120.0 if has_final else 40.0
            reasons = []
            if has_final:
                dur = render.get("actualDurationSec")
                reasons.append("成片已渲染就绪" + (f"（{round(float(dur))}s）" if dur else "") + (" + 封面齐全" if has_cover else "，缺封面"))
            else:
                reasons.append("脚本已建档，尚未渲染成片")
            if has_cover:
                sc += 15.0
            if ep.get("primaryPlatform") == "wechat":
                sc += 25.0
                reasons.append("主发平台为视频号")
            if track in ("extreme_science", "ai_frontier", "cinematic_essay", "science"):
                sc += 12.0
            c_sc, c_reason = _cat_bonus_and_reason(cat)
            sc += c_sc
            if c_reason:
                reasons.append(c_reason)
            if (ep.get("validation") or {}).get("status") == "ok":
                sc += 8.0
            wx_cands.append({
                "kind": "episode",
                "slug": slug,
                "title": title,
                "category": cat,
                "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                "coverUrl": render.get("coverUrl"),
                "readiness": "ready" if has_final else "needs_render",
                "readinessLabel": "成片就绪·可直接发" if has_final else "脚本待渲染",
                "score": round(sc, 1),
                "reasons": reasons[:3],
                "actionType": "open_episode_publish" if has_final else "open_episode_script",
                "actionLabel": "去发布" if has_final else "去渲染",
                "scheduledAt": "",
            })

        if len(wx_cands) < 3:
            for idea in unused_ideas:
                if len(wx_cands) >= 3:
                    break
                title = idea.get("title") or ""
                cat = _normalize_category(idea.get("mainType"), title)
                is_sci = idea.get("mainType") != "ai_tools"
                sc = (25.0 if is_sci else 14.0) + (8.0 if idea.get("priority") == "S" else 0.0)
                reasons = [f"选题库优先级 {idea.get('priority') or 'S'}，适合视频号首发"]
                if idea.get("logic"):
                    reasons.append(str(idea["logic"])[:46])
                wx_cands.append({
                    "kind": "idea",
                    "slug": idea.get("slug") or "",
                    "title": title,
                    "category": cat,
                    "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                    "coverUrl": None,
                    "readiness": "idea",
                    "readinessLabel": "选题待制作",
                    "score": round(sc, 1),
                    "reasons": reasons[:3],
                    "actionType": "create_episode",
                    "actionLabel": "一键新建",
                    "scheduledAt": "",
                })

        wx_cands.sort(key=lambda x: x["score"], reverse=True)
        tomorrow_platforms.append({
            "platform": "wechat_channels",
            "name": wx_meta["shortName"],
            "fullName": "微信视频号",
            "color": wx_meta["color"],
            "recommendedWindow": "12:00–12:30 / 21:00–22:00 BJT",
            "strategyHint": "优先科普/热点/情感视觉类主发成片，兼顾封面完备度与类目历史效率",
            "primary": wx_cands[0] if wx_cands else None,
            "backups": wx_cands[1:3],
            "pendingReadyCount": ready_wx_count,
            "warning": "" if ready_wx_count > 0 else "当前视频号待发队列无已渲染成片，建议提前准备素材并渲染",
        })

    # 2c. 公众号明日推荐（严格日更 1 篇 BJT + 75/25 赛道平衡）
    if active_filter in ("all", "wechat_mp"):
        recent_pub_arts = [
            a for a in articles if (a.get("meta") or {}).get("status") == "published"
        ]
        recent_pub_arts.sort(
            key=lambda a: str((a.get("meta") or {}).get("publishedAtBjt") or a.get("scheduleDateBjt") or ""),
            reverse=True,
        )
        sample_pub = recent_pub_arts[:8]
        bigtech_cnt = sum(1 for a in sample_pub if a.get("track") == "bigtech_capital")
        tools_cnt = sum(1 for a in sample_pub if a.get("track") == "ai_tools_config")
        total_sample = bigtech_cnt + tools_cnt
        if total_sample >= 3 and (tools_cnt / total_sample) < 0.25:
            needed_track = "ai_tools_config"
            mix_hint = f"近 {total_sample} 篇已发文章中工具实测占 {round(tools_cnt / total_sample * 100)}%（目标 25%），优先补发工具实测"
        elif total_sample >= 3 and (bigtech_cnt / total_sample) < 0.70:
            needed_track = "bigtech_capital"
            mix_hint = f"近 {total_sample} 篇已发文章中深度热点占 {round(bigtech_cnt / total_sample * 100)}%（目标 75%），优先补发深度热点"
        else:
            needed_track = "bigtech_capital"
            mix_hint = "保持 75% 深度热点 + 25% 工具实测配比，严格日更 1 篇（北京时间）"

        mp_cands: list[dict[str, Any]] = []
        tomorrow_scheduled_count = 0
        ready_mp_count = 0
        for art in articles:
            am = art.get("meta") or {}
            st = str(am.get("status") or "draft")
            if st in ("published", "archived"):
                continue
            sched_bjt = str(art.get("scheduleDateBjt") or "").strip()
            build = art.get("build") or {}
            has_html = bool(build.get("hasHtml"))
            has_cover = bool(build.get("hasCover"))
            is_pushed = (st == "draft_pushed")
            if is_pushed or has_html:
                ready_mp_count += 1

            is_sched_tomorrow = (sched_bjt == tomorrow_bjt)
            is_sched_today = (sched_bjt == today_bjt)
            if is_sched_tomorrow:
                tomorrow_scheduled_count += 1

            track = str(art.get("track") or "bigtech_capital")
            cat = _normalize_category(track, art.get("title", ""))
            sc = 0.0
            reasons = []
            if is_sched_tomorrow:
                sc += 200.0
                slot = art.get("scheduleSlotBjt") or "20:30"
                reasons.append(f"已排期明日北京时间 {tomorrow_bjt} {slot}")
            elif is_sched_today:
                sc -= 60.0
                reasons.append(f"排期为今日（{today_bjt}），如今日已发请勿重复群发")

            if is_pushed:
                sc += 130.0
                readiness = "scheduled" if is_sched_tomorrow else "ready"
                readiness_label = "已推草稿箱·待群发"
                reasons.append("已推送到微信草稿箱，后台可直接定时/群发")
            elif has_html:
                sc += 100.0
                readiness = "scheduled" if is_sched_tomorrow else "ready"
                readiness_label = "HTML就绪·待推草稿"
                reasons.append("排版 HTML 已生成" + (" + 封面齐全" if has_cover else "，缺封面"))
            else:
                sc += 40.0
                readiness = "needs_build"
                readiness_label = "草稿待排版"
                reasons.append("正文草稿待编译排版（build_html）")

            if has_cover:
                sc += 12.0
            tier = str(art.get("tier") or "")
            if tier == "A":
                sc += 15.0
                reasons.append("A 级核心选题")
            elif tier == "B":
                sc += 8.0
            if track == needed_track:
                sc += 15.0
                reasons.append("契合 75/25 赛道平衡配比")
            art_score = _safe_num(art.get("score"))
            if art_score and art_score > 0:
                sc += min(20.0, art_score / 5.0)

            mp_cands.append({
                "kind": "article",
                "slug": art["slug"],
                "title": art.get("title") or art["slug"],
                "category": cat,
                "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                "coverUrl": build.get("coverUrl"),
                "readiness": readiness,
                "readinessLabel": readiness_label,
                "score": round(sc, 1),
                "reasons": reasons[:3],
                "actionType": "open_article_publish" if (is_pushed or has_html) else "open_article_edit",
                "actionLabel": "去推送/群发" if (is_pushed or has_html) else "去编辑排版",
                "scheduledAt": f"{sched_bjt} {art.get('scheduleSlotBjt') or ''}".strip() if sched_bjt else "",
            })

        mp_cands.sort(key=lambda x: x["score"], reverse=True)
        mp_warning = ""
        if tomorrow_scheduled_count > 1:
            mp_warning = f"明日（{tomorrow_bjt}）排期冲突：共有 {tomorrow_scheduled_count} 篇文章同日排期，公众号严格日更 1 篇，请错开排期"
        elif ready_mp_count == 0:
            mp_warning = "当前无已排版或已推草稿箱的待发文章，建议今晚先完成 1 篇排版"

        tomorrow_platforms.append({
            "platform": "wechat_mp",
            "name": mp_meta["shortName"],
            "fullName": "微信公众号（我用AI做事）",
            "color": mp_meta["color"],
            "recommendedWindow": "20:30 或 07:45 BJT（严格 1 篇/日）",
            "strategyHint": mix_hint,
            "primary": mp_cands[0] if mp_cands else None,
            "backups": mp_cands[1:3],
            "pendingReadyCount": ready_mp_count,
            "warning": mp_warning,
        })

    tomorrow_plan = {
        "dateBjt": tomorrow_bjt,
        "dateLabel": f"{tomorrow_bjt}（北京时间 · 周{_WEEKDAYS_CN[tomorrow_bjt_dt.weekday()]}）",
        "platforms": tomorrow_platforms,
    }
    return today_published, tomorrow_plan


# ---------------------------------------------------------------------------
# Full Dashboard Read Payload Builder
# ---------------------------------------------------------------------------

def build_dashboard_payload(platform_filter: str = "all") -> dict[str, Any]:
    platforms = list_platforms()
    plat_ids = [p["id"] for p in platforms]
    active_filter = platform_filter if platform_filter in plat_ids else "all"

    snap_dates = list_snapshot_dates()
    latest_snap = load_snapshot(snap_dates[-1]) if snap_dates else {}
    prev_snap = load_snapshot(snap_dates[-2]) if len(snap_dates) >= 2 else None
    live_cache = (latest_snap or {}).get("liveCache") or {}

    ws_meta = load_workspace_meta()
    episodes = list_all_episodes(ws_meta, slim=True)
    articles = list_all_articles(ws_meta)
    existing_slugs = {e["dirSlug"] for e in episodes}
    ideas = _parse_ideas(existing_slugs, ws_meta)

    with _DASH_LOCK:
        manual_store = _load_manual_store_unlocked()

    all_items = _collect_unified_items(ws_meta, episodes, articles, live_cache, manual_store)
    all_items, medians = _enrich_and_diagnose(all_items)

    # Platform overview cards (always across all platforms)
    platform_cards: list[dict[str, Any]] = []
    for p in platforms:
        pid = p["id"]
        tot = _summarize_platform_totals(all_items, pid, (live_cache.get(pid) or {}).get("account") or {})
        prev_tot = ((prev_snap or {}).get("platformTotals") or {}).get(pid) if prev_snap else None
        delta_views = (tot["views"] - prev_tot["views"]) if (tot["views"] is not None and prev_tot and prev_tot.get("views") is not None) else None
        delta_followers = (tot["followersGain"] - prev_tot["followersGain"]) if (tot["followersGain"] is not None and prev_tot and prev_tot.get("followersGain") is not None) else None
        delta_interactions = (tot["interactions"] - prev_tot["interactions"]) if (prev_tot and prev_tot.get("interactions") is not None) else None
        platform_cards.append({
            **p,
            "stats": {
                **tot,
                "deltaViews": delta_views,
                "deltaFollowers": delta_followers,
                "deltaInteractions": delta_interactions,
                "medianFollowersPer1k": (medians.get(pid) or {}).get("followersPer1kViews"),
                "medianCompletionRate": (medians.get(pid) or {}).get("completionRate"),
                "medianRpm": (medians.get(pid) or {}).get("rpm"),
            },
        })

    # Filtered items for active tab
    scoped_items = all_items if active_filter == "all" else [x for x in all_items if x["platform"] == active_filter]

    # Aggregated KPIs for active scope
    scoped_views_vals = [int(x["views"]) for x in scoped_items if x.get("views") is not None]
    total_views = sum(scoped_views_vals) if scoped_views_vals else None
    scoped_fol_vals = [int(x["followersGain"]) for x in scoped_items if x.get("followersGain") is not None]
    total_followers = sum(scoped_fol_vals) if scoped_fol_vals else None
    total_interactions = sum(int(x["interactions"]) for x in scoped_items if x.get("interactions") is not None)
    total_revenue = round(sum(float(x["revenueYuan"]) for x in scoped_items if x.get("revenueYuan") is not None), 2)
    has_revenue = any(x.get("revenueYuan") is not None for x in scoped_items)

    # Yesterday deltas from snapshot diff
    delta_views: int | None = None
    delta_followers: int | None = None
    delta_interactions: int | None = None
    if prev_snap:
        target_pids = plat_ids if active_filter == "all" else [active_filter]
        dv_acc, df_acc, di_acc = 0, 0, 0
        dv_ok = df_ok = di_ok = False
        for card in platform_cards:
            if card["id"] not in target_pids:
                continue
            st = card["stats"]
            if st["deltaViews"] is not None:
                dv_acc += st["deltaViews"]
                dv_ok = True
            if st["deltaFollowers"] is not None:
                df_acc += st["deltaFollowers"]
                df_ok = True
            if st["deltaInteractions"] is not None:
                di_acc += st["deltaInteractions"]
                di_ok = True
        delta_views = dv_acc if dv_ok else None
        delta_followers = df_acc if df_ok else None
        delta_interactions = di_acc if di_ok else None

    overall_fpk = round((total_followers / total_views) * 1000.0, 2) if (total_views and total_views > 0 and total_followers is not None) else None
    median_fpk = _median_or_none([x["followersPer1kViews"] for x in scoped_items])
    median_comp = _median_or_none([x["completionRate"] for x in scoped_items])
    median_rpm = _median_or_none([x["rpm"] for x in scoped_items])

    # Category breakdown
    cat_map: dict[str, list[dict[str, Any]]] = {}
    for x in scoped_items:
        cat_map.setdefault(x.get("category") or "其他", []).append(x)
    categories = []
    for cname, clist in cat_map.items():
        c_views = sum(int(x["views"]) for x in clist if x.get("views") is not None)
        c_has_views = any(x.get("views") is not None for x in clist)
        c_fol = sum(int(x["followersGain"]) for x in clist if x.get("followersGain") is not None)
        c_has_fol = any(x.get("followersGain") is not None for x in clist)
        c_inter = sum(int(x["interactions"]) for x in clist if x.get("interactions") is not None)
        c_fpk = round((c_fol / c_views) * 1000.0, 2) if (c_has_views and c_views > 0 and c_has_fol) else None
        c_avg_ws = round(sum(float(x["weightedScore"] or 0) for x in clist) / len(clist), 1) if clist else 0.0
        categories.append({
            "name": cname,
            "color": CATEGORY_COLORS.get(cname, "#94a3b8"),
            "count": len(clist),
            "views": c_views if c_has_views else None,
            "followersGain": c_fol if c_has_fol else None,
            "interactions": c_inter,
            "followersPer1kViews": c_fpk,
            "avgWeightedScore": c_avg_ws,
            "medianCompletionRate": _median_or_none([x["completionRate"] for x in clist]),
        })
    categories.sort(
        key=lambda c: (
            c["followersPer1kViews"] if c["followersPer1kViews"] is not None else -1,
            c["avgWeightedScore"],
            c["count"],
        ),
        reverse=True,
    )

    # Daily trend series from snapshots (last 30 days)
    daily_trend: list[dict[str, Any]] = []
    prev_v = prev_f = prev_i = None
    for d in snap_dates[-30:]:
        sn = load_snapshot(d)
        if not sn:
            continue
        pt = sn.get("platformTotals") or {}
        target_pids = plat_ids if active_filter == "all" else [active_filter]
        v_sum, f_sum, i_sum = 0, 0, 0
        v_ok = f_ok = False
        for pid in target_pids:
            row = pt.get(pid) or {}
            if row.get("views") is not None:
                v_sum += int(row["views"])
                v_ok = True
            if row.get("followersGain") is not None:
                f_sum += int(row["followersGain"])
                f_ok = True
            i_sum += int(row.get("interactions") or 0)
        cur_v = v_sum if v_ok else None
        cur_f = f_sum if f_ok else None
        daily_trend.append({
            "date": d,
            "views": cur_v,
            "deltaViews": (cur_v - prev_v) if (cur_v is not None and prev_v is not None) else None,
            "followersGain": cur_f,
            "deltaFollowers": (cur_f - prev_f) if (cur_f is not None and prev_f is not None) else None,
            "interactions": i_sum,
            "deltaInteractions": (i_sum - prev_i) if prev_i is not None else None,
        })
        prev_v, prev_f, prev_i = cur_v, cur_f, i_sum

    # Today's summary (<= 3 concise data-grounded sentences)
    summary_lines: list[str] = []
    scope_label = "全平台" if active_filter == "all" else next((p["name"] for p in platforms if p["id"] == active_filter), active_filter)
    summary_lines.append(
        f"{scope_label}当前共追踪 {len(scoped_items)} 条作品，"
        f"累计播放/阅读 {f'{total_views:,}' if total_views is not None else '待补录'}，"
        f"累计互动 {total_interactions:,}"
        + (f"，累计涨粉 {total_followers:,}（每千播放涨粉 {overall_fpk}）。" if total_followers is not None and overall_fpk is not None else "。")
    )
    if prev_snap:
        parts = []
        if delta_views is not None:
            parts.append(f"播放/阅读 {'+' if delta_views >= 0 else ''}{delta_views:,}")
        if delta_followers is not None:
            parts.append(f"涨粉 {'+' if delta_followers >= 0 else ''}{delta_followers:,}")
        if delta_interactions is not None:
            parts.append(f"互动 {'+' if delta_interactions >= 0 else ''}{delta_interactions:,}")
        if parts:
            summary_lines.append(f"对比上一份快照（{snap_dates[-2]}），日增：{'，'.join(parts)}。")
    else:
        summary_lines.append("当前仅有单日基准数据，明天再次同步后将自动计算「昨日新增播放与涨粉」。")

    if categories:
        top_cat = categories[0]
        if top_cat["followersPer1kViews"] is not None:
            summary_lines.append(f"当前效率最高分类为「{top_cat['name']}」（{top_cat['count']} 条，每千播放涨粉 {top_cat['followersPer1kViews']}）。")
        else:
            summary_lines.append(f"当前互动均值最高分类为「{top_cat['name']}」（{top_cat['count']} 条，平均互动分 {top_cat['avgWeightedScore']}）。")

    # Today's topic suggestions (3-4 items grounded in IDEAS + top categories)
    top_cat_name = categories[0]["name"] if categories else "开源工具"
    unused_ideas = [i for i in ideas if not i.get("hasEpisode")]
    topic_suggestions: list[dict[str, Any]] = []
    for idea in unused_ideas[:4]:
        cat_name = _normalize_category(idea.get("mainType"), idea.get("title", ""))
        cat_stat = next((c for c in categories if c["name"] == cat_name), None)
        if cat_stat and cat_stat.get("followersPer1kViews") is not None:
            evidence = f"「{cat_name}」类目每千播放涨粉 {cat_stat['followersPer1kViews']}（共 {cat_stat['count']} 条）"
        elif cat_stat:
            evidence = f"「{cat_name}」类目均互动分 {cat_stat['avgWeightedScore']}（共 {cat_stat['count']} 条）"
        else:
            evidence = f"选题库优先级 {idea.get('priority') or 'S'}，尚未制作"
        topic_suggestions.append({
            "slug": idea.get("slug") or "",
            "title": idea.get("title") or "",
            "category": cat_name,
            "categoryColor": CATEGORY_COLORS.get(cat_name, "#94a3b8"),
            "why": (idea.get("logic") or idea.get("topic") or "贴合近期高互动赛道，适合快速制作验证")[:80],
            "evidence": evidence,
            "priority": idea.get("priority") or "S",
        })
    if not topic_suggestions:
        topic_suggestions.append({
            "slug": "",
            "title": f"围绕「{top_cat_name}」延展一期 50 秒强结果对比视频",
            "category": top_cat_name,
            "categoryColor": CATEGORY_COLORS.get(top_cat_name, "#94a3b8"),
            "why": "当前选题库待做条目已清空，建议从表现最好的分类继续复利。",
            "evidence": f"「{top_cat_name}」当前排名分类效率第一",
            "priority": "S",
        })

    # Actionable alerts (max 5)
    alerts: list[dict[str, Any]] = []
    zero_comment_high = [
        x for x in scoped_items
        if x.get("comments") == 0 and ((x.get("likes") or 0) >= 5 or (x.get("collects") or 0) >= 2)
    ]
    if zero_comment_high:
        top_z = zero_comment_high[0]
        alerts.append({
            "level": "warn",
            "title": f"{len(zero_comment_high)} 条高潜作品目前 0 评论",
            "detail": f"例如《{top_z['title'][:24]}》（赞 {top_z.get('likes') or 0} / 藏 {top_z.get('collects') or 0}），建议立即补发置顶引导首评。",
            "itemId": top_z["id"],
            "platform": top_z["platform"],
        })

    high_bounce = [x for x in scoped_items if x.get("twoSecBounce") is not None and float(x["twoSecBounce"]) > 30]
    if high_bounce:
        hb = high_bounce[0]
        alerts.append({
            "level": "err",
            "title": f"{len(high_bounce)} 条作品 2 秒跳出率超过 30% 红线",
            "detail": f"《{hb['title'][:24]}》2 秒跳出率 {hb['twoSecBounce']}%，下期需优化前 2 秒首帧钩子。",
            "itemId": hb["id"],
            "platform": hb["platform"],
        })

    for card in platform_cards:
        st = card["sync"]
        if st.get("status") in ("auth_required", "not_installed", "error", "limited"):
            alerts.append({
                "level": "warn" if st.get("status") == "limited" else "err",
                "title": f"{card['name']}同步提醒",
                "detail": st.get("message") or "请检查平台授权或连接配置",
                "platform": card["id"],
            })

    if not snap_dates:
        alerts.append({
            "level": "info",
            "title": "尚未生成首份每日快照",
            "detail": "点击右上角「一键同步数据」立即保存今日快照，次日起自动计算昨日新增播放与涨粉。",
        })

    missing_views_count = sum(1 for x in scoped_items if x.get("views") is None)
    if missing_views_count > 0 and len(alerts) < 5:
        alerts.append({
            "level": "info",
            "title": f"{missing_views_count} 条作品缺少播放/阅读量",
            "detail": "可通过「录入/导入快照」粘贴创作者后台表格，补齐后自动计算每千播放涨粉。",
        })

    today_published, tomorrow_plan = _build_daily_publishing_brief(
        platforms=platforms,
        all_items=all_items,
        episodes=episodes,
        articles=articles,
        ideas=ideas,
        categories=categories,
        active_filter=active_filter,
    )

    return {
        "generatedAt": _now_str(),
        "activePlatform": active_filter,
        "snapshotDates": snap_dates[-30:],
        "latestSnapshotDate": snap_dates[-1] if snap_dates else "",
        "prevSnapshotDate": snap_dates[-2] if len(snap_dates) >= 2 else "",
        "platforms": platform_cards,
        "todayPublished": today_published,
        "tomorrowPlan": tomorrow_plan,
        "summaryLines": summary_lines[:3],
        "kpis": {
            "totalItems": len(scoped_items),
            "totalViews": total_views,
            "deltaViews": delta_views,
            "totalFollowers": total_followers,
            "deltaFollowers": delta_followers,
            "totalInteractions": total_interactions,
            "deltaInteractions": delta_interactions,
            "followersPer1kViews": overall_fpk,
            "medianFollowersPer1k": median_fpk,
            "medianCompletionRate": median_comp,
            "medianRpm": median_rpm,
            "totalRevenueYuan": total_revenue if has_revenue else None,
        },
        "medians": medians,
        "recentItems": scoped_items[:4],
        "topicSuggestions": topic_suggestions[:4],
        "alerts": alerts[:5],
        "categories": categories,
        "dailyTrend": daily_trend,
        "items": scoped_items,
    }


_AUTO_SYNC_STARTED = False


def start_dashboard_auto_sync_loop(on_synced: Any = None, target_hour: int = 9) -> None:
    """内置每日定时只读快照守护线程：工作台运行时每天到达 target_hour（默认 09:00）自动生成当日快照。"""
    global _AUTO_SYNC_STARTED
    with _DASH_LOCK:
        if _AUTO_SYNC_STARTED:
            return
        _AUTO_SYNC_STARTED = True

    def _loop() -> None:
        while True:
            try:
                now = datetime.now()
                today = now.strftime("%Y-%m-%d")
                if now.hour >= target_hour and not (SNAPSHOTS_DIR / f"{today}.json").is_file():
                    res = sync_platforms()
                    if callable(on_synced):
                        on_synced(res)
            except Exception:
                pass
            time.sleep(300)

    t = threading.Thread(target=_loop, name="dashboard-daily-sync", daemon=True)
    t.start()

