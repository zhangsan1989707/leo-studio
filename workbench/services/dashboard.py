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

def _norm_match_text(text: str) -> str:
    s = re.sub(r"#\S+", "", text or "")
    return re.sub(r"[\s\W_]+", "", s.lower())


def _match_episode_for_douyin(title: str, episodes: list[dict[str, Any]]) -> dict[str, Any] | None:
    t_low = _norm_match_text(title)
    if not t_low:
        return None
    for ep in episodes:
        et = _norm_match_text(str(ep.get("title") or ""))
        slug = re.sub(r"[\s\W_]+", "", str(ep.get("dirSlug") or "").lower())
        if not et:
            continue
        if et == t_low or (len(et) >= 6 and len(t_low) >= 6 and (et[:10] in t_low or t_low[:10] in et)):
            return ep
        if slug and len(slug) >= 5 and slug in t_low:
            return ep
    return None


def _match_article_for_mp(title: str, articles: list[dict[str, Any]]) -> dict[str, Any] | None:
    t_low = _norm_match_text(title)
    if not t_low:
        return None
    for art in articles:
        at = _norm_match_text(str(art.get("title") or ""))
        if not at:
            continue
        if at == t_low or (len(at) >= 6 and len(t_low) >= 6 and (at[:10] in t_low or t_low[:10] in at)):
            return art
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

    def _upsert(platform: str, item_id: str, patch: dict[str, Any], *, fill_missing_only: bool = False) -> None:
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
                "updatedAt": "",
            }
            unified[key] = cur
        for k, v in patch.items():
            if v is None or v == "" or v == []:
                continue
            if fill_missing_only and cur.get(k) not in (None, "", []):
                continue
            cur[k] = v

    # 1. Local episodes -> Douyin & WeChat Channels
    matched_ep_slugs_for_dy: set[str] = set()
    dy_cache = live_cache.get("douyin") or {}
    dy_live_items = dy_cache.get("items") or []
    dy_is_full_browser = dy_cache.get("mode") == "browser" and bool(dy_live_items)
    for raw in dy_live_items:
        ep = _match_episode_for_douyin(raw.get("title", ""), episodes)
        item_id = str(raw.get("id") or "")
        patch = dict(raw)
        if not patch.get("updatedAt") and dy_cache.get("syncedAt"):
            patch["updatedAt"] = dy_cache["syncedAt"]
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
            if dm.get("completionRate") is not None and patch.get("completionRate") is None:
                patch["completionRate"] = _safe_num(dm.get("completionRate"))
            if dm.get("fiveSecRate") is not None and patch.get("fiveSecRate") is None:
                patch["fiveSecRate"] = _safe_num(dm.get("fiveSecRate"))
            if dm.get("twoSecBounce") is not None and patch.get("twoSecBounce") is None:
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

    matched_ep_slugs_for_wx: set[str] = set()
    wx_cache = live_cache.get("wechat_channels") or {}
    wx_live_items = wx_cache.get("items") or []
    wx_is_full_browser = wx_cache.get("mode") == "browser" and bool(wx_live_items)
    for raw in wx_live_items:
        ep = _match_episode_for_douyin(raw.get("title", ""), episodes)
        patch = dict(raw)
        if not patch.get("updatedAt") and wx_cache.get("syncedAt"):
            patch["updatedAt"] = wx_cache["syncedAt"]
        if ep and ep["dirSlug"] not in matched_ep_slugs_for_wx:
            matched_ep_slugs_for_wx.add(ep["dirSlug"])
            item_id = f"wx_{ep['dirSlug']}"
            patch["id"] = item_id
            patch["slug"] = ep["dirSlug"]
            patch["linkType"] = "episode"
            patch["category"] = _normalize_category(ep.get("contentTrack"), raw.get("title", ""), ep.get("pipeline", ""))
            if (ep.get("render") or {}).get("coverUrl"):
                patch["coverUrl"] = ep["render"]["coverUrl"]
        else:
            item_id = str(raw.get("id") or "")
            patch["category"] = _normalize_category(ep.get("contentTrack") if ep else "", raw.get("title", ""), ep.get("pipeline", "") if ep else "")
        _upsert("wechat_channels", item_id, patch)

    for ep in episodes:
        slug = ep["dirSlug"]
        meta = ep.get("meta") or {}
        plats = meta.get("platforms") or {}
        metrics = meta.get("metrics") or {}
        cover_url = (ep.get("render") or {}).get("coverUrl")
        cat = _normalize_category(ep.get("contentTrack"), ep.get("title", ""), ep.get("pipeline", ""))

        # Douyin local fallback: when full creator browser sync succeeded, only keep local fallback if it has recorded metrics
        dm = metrics.get("douyin") or {}
        dp = plats.get("douyin") or {}
        has_dy_data = any(dm.get(k) is not None for k in ("views", "likes", "comments", "shares", "completionRate"))
        allow_dy_fallback = has_dy_data if dy_is_full_browser else (bool(dp.get("published")) or has_dy_data)
        if slug not in matched_ep_slugs_for_dy and allow_dy_fallback:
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
        allow_wx_fallback = has_wx_data if wx_is_full_browser else (bool(wp.get("published")) or has_wx_data or (is_wx_primary and (ep.get("render") or {}).get("outBucket") == "published"))
        if slug not in matched_ep_slugs_for_wx and allow_wx_fallback:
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

    # 2. WeChat Official Account: live backend articles first (matched to local articles), then published local fallback
    mp_cache = live_cache.get("wechat_mp") or {}
    mp_live_items = mp_cache.get("items") or []
    matched_art_slugs: set[str] = set()
    for raw in mp_live_items:
        art = _match_article_for_mp(str(raw.get("title") or ""), articles)
        patch = dict(raw)
        if not patch.get("updatedAt") and mp_cache.get("syncedAt"):
            patch["updatedAt"] = mp_cache["syncedAt"]
        if art and art["slug"] not in matched_art_slugs:
            slug = art["slug"]
            matched_art_slugs.add(slug)
            item_id = f"mp_{slug}"
            am = ((art.get("meta") or {}).get("metrics") or {})
            patch["id"] = item_id
            patch["slug"] = slug
            patch["linkType"] = "article"
            patch["category"] = _normalize_category(art.get("track"), str(raw.get("title") or art.get("title") or ""))
            if (art.get("build") or {}).get("coverUrl"):
                patch["coverUrl"] = art["build"]["coverUrl"]
            for extra_k, src_k in (("revenueYuan", "revenueYuan"), ("rpm", "rpm"), ("search7d", "search7d"), ("collects", "collects48h")):
                if patch.get(extra_k) is None and am.get(src_k) is not None:
                    patch[extra_k] = _safe_num(am.get(src_k)) if extra_k in ("revenueYuan", "rpm") else _safe_int(am.get(src_k))
        else:
            item_id = str(raw.get("id") or "")
            patch["category"] = _normalize_category(art.get("track") if art else "", str(raw.get("title") or ""))
        _upsert("wechat_mp", item_id, patch)

    for art in articles:
        slug = art["slug"]
        if slug in matched_art_slugs:
            continue
        meta = art.get("meta") or {}
        am = meta.get("metrics") or {}
        art_status = str(meta.get("status") or "draft")
        views = _safe_int(am.get("views7d") if am.get("views7d") is not None else am.get("views48h"))
        has_mp_metrics = any(
            v is not None
            for v in (views, am.get("shares48h"), am.get("collects48h"), am.get("recommend48h"), am.get("revenueYuan"), am.get("rpm"))
        )
        # 未发布的本地草稿/未来排期不计入已发表数据大盘（保留在「明天发什么」排期视图中）
        if art_status != "published" and not has_mp_metrics:
            continue
        pub_at = str(meta.get("publishedAtBjt") or art.get("scheduleDateBjt") or "")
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

    # 3. Manual / Ingested items (never overwrite fresher live-synced metrics with stale manual entries)
    live_sources = {"douyin_creator_browser", "wechat_mp_browser", "wechat_channels_browser", "wechat_mp_api", "douyin_open_cli"}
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
            existing = unified.get((plat_id, item_id))
            fill_only = False
            if existing and existing.get("source") in live_sources:
                live_ts = _ts_cmp_key(existing.get("updatedAt"))
                manual_ts = _ts_cmp_key(rec.get("updatedAt"))
                if live_ts and (not manual_ts or live_ts >= manual_ts):
                    fill_only = True
            _upsert(plat_id, item_id, patch, fill_missing_only=fill_only)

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
    """按平台核心增长杠杆 + 账号实测中位数，生成一句话结论/亮点/问题/下一步建议。"""
    plat = str(item.get("platform") or "")
    cat = str(item.get("category") or "其他")
    views = item.get("views")
    fpk = item.get("followersPer1kViews")
    ws = item.get("weightedScore")
    comp = item.get("completionRate")
    bounce = item.get("twoSecBounce")
    comments = item.get("comments")
    collects = item.get("collects")
    likes = item.get("likes")
    shares = item.get("shares")
    rpm = item.get("rpm")

    share_rate = round((shares / views) * 100.0, 2) if (views and views > 0 and shares is not None) else None
    collect_like_ratio = round(collects / likes, 2) if (likes and likes > 0 and collects is not None) else None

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
            "highlight": f"已记录基础数据（播放/阅读 {views if views is not None else '--'} / 互动分 {ws if ws is not None else '--'}）。",
            "issue": "样本量偏少，暂不输出横向强弱结论。",
            "nextStep": "继续积累至 3 条以上作品数据后自动激活中位数对比。",
        }

    # ---- 平台专属诊断：抖音（每千播放涨粉 + 2s跳出率 + 干货收藏比 + 0评论） ----
    if plat == "douyin":
        m_fpk = med.get("followersPer1kViews")
        m_comp = med.get("completionRate")
        if fpk is not None and m_fpk is not None:
            if fpk >= max(3.0, m_fpk * 2.0):
                conclusion = f"抖音高转化爆款：每千播放涨粉 {fpk}（中位数 {m_fpk}），「{cat}」具备强吸粉能力。"
            elif fpk >= m_fpk * 1.2:
                conclusion = f"涨粉效率跑赢抖音大盘：每千播放涨粉 {fpk}（账号中位数 {m_fpk}）。"
            elif fpk <= m_fpk * 0.7:
                conclusion = f"涨粉转化偏弱：每千播放涨粉 {fpk}（中位数 {m_fpk}），需强化结尾关注钩子或换开源工具题材。"
            else:
                conclusion = f"抖音常规区间：每千播放涨粉 {fpk}（中位数 {m_fpk}）。"
        elif ws is not None and med.get("weightedScore") is not None:
            conclusion = f"抖音互动分 {ws}（中位数 {med['weightedScore']}），建议补齐涨粉与 2s 跳出率。"
        else:
            conclusion = f"抖音已记录播放 {views if views is not None else '--'}，待补齐涨粉指标。"

        highlights: list[str] = []
        if fpk is not None and m_fpk is not None and fpk >= m_fpk:
            highlights.append(f"每千播放涨粉 {fpk} 优于中位数 {m_fpk}")
        if bounce is not None and bounce <= 30:
            highlights.append(f"2秒跳出率仅 {bounce}%，成功压进 30% 突破红线")
        if collect_like_ratio is not None and collect_like_ratio >= 0.5:
            highlights.append(f"收藏 {collects}/点赞 {likes}（藏赞比 {collect_like_ratio}），干货实用价值高")
        if comp is not None and m_comp is not None and comp >= m_comp:
            highlights.append(f"完播率 {comp}% 高于中位数 {m_comp}%")
        highlight = "；".join(highlights) if highlights else f"基础数据已入库（播放 {views if views is not None else '--'}，互动分 {ws if ws is not None else '--'}）。"

        issues: list[str] = []
        if bounce is not None and bounce > 30:
            issues.append(f"2秒跳出率 {bounce}% 超过 30% 红线（前 2 秒未直出结果画面）")
        if comments == 0 and ((likes or 0) >= 5 or (collects or 0) >= 3):
            issues.append(f"高藏/高赞（赞 {likes or 0}、藏 {collects or 0}）但 0 评论，缺少评论区撬动")
        if cat == "科普百科" and fpk is not None and m_fpk is not None and fpk < m_fpk:
            issues.append("科普百科在抖音涨粉转化显著弱于开源工具，建议优先主发视频号")
        if fpk is not None and m_fpk is not None and fpk < m_fpk * 0.8 and not issues:
            issues.append(f"每千播放涨粉 {fpk} 低于中位数 {m_fpk}")
        issue = "；".join(issues) if issues else "暂无明显短板，核心指标接近或高于抖音账号中位数。"

        if comments == 0 and ((likes or 0) >= 5 or (collects or 0) >= 3):
            next_step = "立即补发置顶二选一提问首评（如「想要源码还是教程？扣1/2」），撬动评论区二次推流。"
        elif bounce is not None and bounce > 30:
            next_step = "同题材下期前 2 秒直接展示运行结果/神器界面，砍掉寒暄铺垫，把 2 秒跳出压到 ≤30%。"
        elif fpk is not None and m_fpk is not None and fpk >= max(3.0, m_fpk * 1.5):
            next_step = f"复用这条「{cat}」的开头钩子与结构，在 7 天内做同方向续集或合集延展。"
        else:
            next_step = "聚焦「开源工具/万星神器」主线，对比高藏赞比作品复用标题与首帧结构。"
        return {"conclusion": conclusion, "highlight": highlight, "issue": issue, "nextStep": next_step}

    # ---- 平台专属诊断：微信视频号（完播率 ≥15% + 转发率 ≥1.5% + 播放量） ----
    if plat == "wechat_channels":
        m_views = med.get("views")
        m_comp = med.get("completionRate")
        if views is not None and m_views is not None:
            if views >= max(1000, m_views * 1.8):
                conclusion = f"视频号破圈表现：播放 {views:,}（中位数 {int(m_views):,}）" + (f"，转发率 {share_rate}%" if share_rate is not None else "") + "。"
            elif comp is not None and comp >= 15:
                conclusion = f"视频号高完播优质片：完播率 {comp}%（播放 {views:,}），具备持续推流潜质。"
            elif comp is not None and comp < 8:
                conclusion = f"视频号完播偏低（{comp}%，播放 {views:,}），前 3 秒具象钩子不足。"
            else:
                conclusion = f"视频号常规表现：播放 {views:,}（中位数 {int(m_views):,}）。"
        else:
            conclusion = f"视频号互动分 {ws if ws is not None else '--'}，建议从视频号助手粘贴播放与完播数据。"

        highlights = []
        if comp is not None and comp >= 15:
            highlights.append(f"完播率高达 {comp}%（远超 15% 优质线）")
        elif comp is not None and m_comp is not None and comp >= m_comp:
            highlights.append(f"完播率 {comp}% 优于中位数 {m_comp}%")
        if share_rate is not None and share_rate >= 1.5:
            highlights.append(f"转发 {shares} 次，转发率达 {share_rate}%（强社交裂变）")
        if views is not None and m_views is not None and views >= m_views * 1.3:
            highlights.append(f"播放量 {views:,} 高于中位数 {int(m_views):,}")
        highlight = "；".join(highlights) if highlights else f"基础数据已入库（播放 {views if views is not None else '--'}，转发 {shares if shares is not None else '--'}）。"

        issues = []
        if comp is not None and comp < 8:
            issues.append(f"完播率仅 {comp}%，抽象概念/偏慢节奏容易在微信刷流中被划走")
        if views is not None and views >= 300 and (shares or 0) == 0:
            issues.append("播放过 300 但 0 转发，缺少能发给朋友/家人的社交谈资点")
        if views is None:
            issues.append("尚未导入视频号后台播放与完播数据")
        issue = "；".join(issues) if issues else "核心指标健康，保持具象生活提问或权威突发题材节奏。"

        if comp is not None and comp < 8:
            next_step = "下期改用「日常具象提问（如灯塔/超市）」或「权威期刊/顶级人物突发」切入，避免抽象概念说教。"
        elif share_rate is not None and share_rate >= 1.5:
            next_step = "高转发说明戳中微信社交谈资，顺势在 3–5 天内追更同系列具象问题。"
        elif views is None:
            next_step = "点击右上角「导入/录入快照」，粘贴视频号助手最新数据即可解锁完整诊断。"
        else:
            next_step = "在评论区补充一条反常识延伸提问，拉高视频号推荐权重与转发率。"
        return {"conclusion": conclusion, "highlight": highlight, "issue": issue, "nextStep": next_step}

    # ---- 平台专属诊断：微信公众号（阅读破圈 + 转发率 ≥2.5% + RPM） ----
    if plat == "wechat_mp":
        m_views = med.get("views")
        m_rpm = med.get("rpm")
        if views is not None and m_views is not None:
            if views >= 1000:
                conclusion = f"公众号破圈爆款：阅读 {views:,}（中位数 {int(m_views):,}）" + (f"，转发 {shares}（{share_rate}%）" if shares is not None and share_rate is not None else "") + "。"
            elif views >= max(100, m_views * 2.0):
                conclusion = f"公众号跑赢大盘：阅读 {views:,}（中位数 {int(m_views):,}），已触发一定推荐流。"
            elif views <= m_views * 0.7:
                conclusion = f"未进推荐流：阅读 {views:,}（中位数 {int(m_views):,}），大概率卡在标题打开率或首屏冲突感。"
            else:
                conclusion = f"公众号常规区间：阅读 {views:,}（中位数 {int(m_views):,}）。"
        elif rpm is not None and m_rpm is not None:
            conclusion = f"公众号 RPM ¥{rpm}/千读（中位数 ¥{m_rpm}）。"
        else:
            conclusion = f"已记录基础数据（互动分 {ws if ws is not None else '--'}）。"

        highlights = []
        if views is not None and views >= 1000:
            highlights.append(f"单篇阅读破千（{views:,}），成功撬动看一看/推荐流")
        if share_rate is not None and share_rate >= 2.5:
            highlights.append(f"转发 {shares} 次，转发率 {share_rate}%（显著高于常规图文）")
        if comments is not None and comments >= 5:
            highlights.append(f"留言 {comments} 条，评论区讨论度高")
        if rpm is not None and rpm >= 6:
            highlights.append(f"流量主 RPM 达 ¥{rpm}/千读")
        highlight = "；".join(highlights) if highlights else f"基础数据已入库（阅读 {views if views is not None else '--'}，转发 {shares if shares is not None else '--'}）。"

        issues = []
        if views is not None and m_views is not None and views < max(50, m_views * 0.8):
            issues.append(f"阅读 {views} 低于中位数 {int(m_views)}，标题缺少「巨头突发动作 + 危机升级」强钩子")
        if views is not None and views >= 40 and (shares or 0) == 0:
            issues.append("有基础阅读但 0 转发，缺少可供转发的结论金句或实操清单")
        if views is None:
            issues.append("尚未同步公众号阅读数据")
        issue = "；".join(issues) if issues else "核心指标健康，可对照爆款文章复用标题与前 3 拍结构。"

        if views is not None and views >= 1000:
            next_step = "爆款已验证！复用「巨头/国家突发动作 + 比XX更狠的危机」结构，7 天内跟进深度续篇。"
        elif share_rate is not None and share_rate >= 3.0 and cat in ("工具实测", "开源工具"):
            next_step = "高转发工具文适合沉淀合集与文末关键词引流，继续保持 25% 工具实测配比。"
        elif views is not None and m_views is not None and views < m_views:
            next_step = "下篇同方向文章强化标题危机感与具体数字，正文前 150 字直接抛冲突结论。"
        else:
            next_step = "持续观察 48h/7d 搜一搜长尾流量，在留言区置顶引导读者讨论。"
        return {"conclusion": conclusion, "highlight": highlight, "issue": issue, "nextStep": next_step}

    # ---- 通用/自定义平台 ----
    if fpk is not None and med.get("followersPer1kViews") is not None:
        m_fpk = med["followersPer1kViews"]
        conclusion = f"每千播放涨粉 {fpk}（平台中位数 {m_fpk}）。"
    elif ws is not None and med.get("weightedScore") is not None:
        conclusion = f"综合互动分 {ws}（平台中位数 {med['weightedScore']}）。"
    else:
        conclusion = f"已记录播放/阅读 {views if views is not None else '--'}。"
    return {
        "conclusion": conclusion,
        "highlight": f"基础数据已入库（播放/阅读 {views if views is not None else '--'}，互动分 {ws if ws is not None else '--'}）。",
        "issue": "暂无明显短板。" if views is not None else "缺少播放/阅读量数据。",
        "nextStep": "持续追踪 48h/7d 长尾走势，对照同类高分作品复盘。",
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

    # 优先通过 ego-browser 并行只读抓取三大创作者后台（拿到真实播放/阅读/完播/2s跳出/吸粉/总粉丝）
    browser_targets = [p for p in targets if p in ("douyin", "wechat_mp", "wechat_channels")]
    browser_results: dict[str, Any] = {}
    browser_err = ""
    if browser_targets:
        try:
            import browser_dashboard_sync as bds  # type: ignore
            b_res = bds.sync_via_ego_browser(browser_targets)
            if b_res.get("ok") and isinstance(b_res.get("results"), dict):
                browser_results = b_res["results"]
            else:
                browser_err = str(b_res.get("error") or "")
        except Exception as exc:
            browser_err = str(exc)

    if "douyin" in targets:
        dy_b = browser_results.get("douyin")
        if isinstance(dy_b, dict) and dy_b.get("ok"):
            sync_results["douyin"] = {
                "lastSyncAt": now,
                "status": dy_b.get("status") or "ok",
                "message": dy_b.get("message") or "",
                "missingFields": dy_b.get("missingFields") or [],
                "fetchedCount": len(dy_b.get("items") or []),
            }
            live_cache["douyin"] = {
                "items": dy_b.get("items") or [],
                "account": dy_b.get("account") or {},
                "syncedAt": now,
                "mode": "browser",
            }
        else:
            dy_res = _sync_douyin_live()
            fallback_note = ""
            if isinstance(dy_b, dict) and dy_b.get("message"):
                fallback_note = f"（创作者后台浏览器未同步：{dy_b['message']}，已回退至 CLI）"
            elif browser_err:
                fallback_note = f"（浏览器通道不可用，已回退至 CLI）"
            sync_results["douyin"] = {
                "lastSyncAt": now,
                "status": dy_res["status"],
                "message": f"{dy_res['message']}{fallback_note}",
                "missingFields": dy_res.get("missingFields") or [],
                "fetchedCount": len(dy_res.get("items") or []),
            }
            if dy_res["ok"]:
                live_cache["douyin"] = {"items": dy_res["items"], "syncedAt": now, "mode": "cli"}

    if "wechat_mp" in targets:
        mp_b = browser_results.get("wechat_mp")
        if isinstance(mp_b, dict) and mp_b.get("ok"):
            sync_results["wechat_mp"] = {
                "lastSyncAt": now,
                "status": mp_b.get("status") or "ok",
                "message": mp_b.get("message") or "",
                "missingFields": mp_b.get("missingFields") or [],
                "fetchedCount": len(mp_b.get("items") or []),
            }
            live_cache["wechat_mp"] = {
                "items": mp_b.get("items") or [],
                "account": mp_b.get("account") or {},
                "syncedAt": now,
                "mode": "browser",
            }
        else:
            mp_res = _sync_wechat_mp_live()
            msg = mp_res["message"]
            st = mp_res["status"]
            if st == "limited" and isinstance(mp_b, dict) and mp_b.get("status") == "auth_required":
                st = "auth_required"
                msg = f"{mp_b.get('message')}；同时官方 datacube API 报 48001（个人未认证号无权限）"
            sync_results["wechat_mp"] = {
                "lastSyncAt": now,
                "status": st,
                "message": msg,
                "missingFields": mp_res.get("missingFields") or [],
                "fetchedCount": len(mp_res.get("items") or []),
            }
            if mp_res.get("items") or mp_res.get("account"):
                live_cache["wechat_mp"] = {
                    "items": mp_res.get("items") or [],
                    "account": mp_res.get("account") or {},
                    "syncedAt": now,
                    "mode": "api",
                }

    if "wechat_channels" in targets:
        wx_b = browser_results.get("wechat_channels")
        if isinstance(wx_b, dict) and wx_b.get("ok"):
            sync_results["wechat_channels"] = {
                "lastSyncAt": now,
                "status": wx_b.get("status") or "ok",
                "message": wx_b.get("message") or "",
                "missingFields": wx_b.get("missingFields") or [],
                "fetchedCount": len(wx_b.get("items") or []),
            }
            live_cache["wechat_channels"] = {
                "items": wx_b.get("items") or [],
                "account": wx_b.get("account") or {},
                "syncedAt": now,
                "mode": "browser",
            }
        elif isinstance(wx_b, dict) and wx_b.get("status") == "auth_required":
            sync_results["wechat_channels"] = {
                "lastSyncAt": now,
                "status": "auth_required",
                "message": wx_b.get("message") or "视频号助手未登录，请扫码后再同步",
                "missingFields": wx_b.get("missingFields") or ["视频号实时数据(需扫码登录)"],
                "fetchedCount": 0,
            }
        else:
            with _DASH_LOCK:
                has_manual_wx = bool((_load_manual_store_unlocked().get("wechat_channels") or {}))
            sync_results["wechat_channels"] = {
                "lastSyncAt": now,
                "status": "local_only",
                "message": (
                    (wx_b.get("message") if isinstance(wx_b, dict) and wx_b.get("message") else "")
                    or ("仅展示历史手动补录快照，未连接视频号实时后台" if has_manual_wx else "仅汇总本地剧集数据，尚未同步视频号后台")
                ),
                "missingFields": ["视频号官方实时同步(请登录视频号助手或粘贴导入)"],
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
        manual_account = _load_manual_account_unlocked()

    items = _collect_unified_items(ws_meta, episodes, articles, live_cache, manual_store)
    platform_totals: dict[str, Any] = {}
    for p in all_plats:
        pid = p["id"]
        extra_acc = _merged_account((live_cache.get(pid) or {}).get("account") or {}, manual_account.get(pid))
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

    ws_meta = load_workspace_meta()
    episodes = list_all_episodes(ws_meta, slim=True)
    articles = list_all_articles(ws_meta)

    def _auto_match_id(title_str: str) -> tuple[str, str]:
        nt = re.sub(r"[\s\W_]+", "", (title_str or "").lower())
        if len(nt) < 4:
            return "", ""
        if platform_id in ("wechat_channels", "douyin"):
            for ep in episodes:
                et = re.sub(r"[\s\W_]+", "", str(ep.get("title") or "").lower())
                if et and (et == nt or (len(et) >= 6 and (et[:10] in nt or nt[:10] in et))):
                    prefix = "wx_" if platform_id == "wechat_channels" else "ep_"
                    return f"{prefix}{ep['dirSlug']}", ep["dirSlug"]
        elif platform_id == "wechat_mp":
            for art in articles:
                at = re.sub(r"[\s\W_]+", "", str(art.get("title") or "").lower())
                if at and (at == nt or (len(at) >= 6 and (at[:10] in nt or nt[:10] in at))):
                    return f"mp_{art['slug']}", art["slug"]
        return "", ""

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
            matched_id, matched_slug = ("", "") if raw_id else _auto_match_id(title)
            item_id = raw_id or matched_id or f"{platform_id}_{abs(hash(title)) % 100000000}_{idx}"
            cur = dict(plat_bucket.get(item_id) or {})
            cur["id"] = item_id
            cur["platform"] = platform_id
            if matched_slug and not cur.get("slug"):
                cur["slug"] = matched_slug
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
    with _DASH_LOCK:
        manual_account = _load_manual_account_unlocked()
    items = _collect_unified_items(ws_meta, episodes, articles, live_cache, manual_store)
    platform_totals = {
        p["id"]: _summarize_platform_totals(items, p["id"], _merged_account((live_cache.get(p["id"]) or {}).get("account") or {}, manual_account.get(p["id"])))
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


_MP_VIRAL_CRISIS_RE = re.compile(r"比.{1,16}(更狠|更糟|更可怕|更致命|更危险)")
_MP_CRISIS_KEYWORDS = (
    "死线", "倒计时", "叫停", "警报", "卡死", "失控", "点名", "封杀",
    "突发", "暴跌", "暴涨", "认栽", "连夜", "紧急", "崩盘", "彻底",
)
_MP_BIGTECH_ENTITIES = (
    "谷歌", "google", "openai", "英伟达", "黄仁勋", "美国", "微软", "苹果",
    "马斯克", "deepseek", "claude", "量子", "芯片", "算力", "电荒", "rsa",
    "特斯拉", "机器人", "meta", "华为", "字节", "阿里", "腾讯",
)
_DY_PROVEN_KEYWORDS = (
    "万星", "开源", "神器", "平替", "免费", "接管", "一键", "本地",
    "隐私", "盯盘", "ppt", "复刻", "github", "mcp", "agent", "白嫖",
)
_WX_SCENE_KEYWORDS = (
    "为什么", "灯塔", "超市", "大桥", "大脑", "睡眠", "人体", "收银",
    "电梯", "日常", "从不", "偏要", "深夜", "家里", "地铁", "飞机",
)
_WX_DISTILL_KEYWORDS = (
    "灯塔", "逆风", "起飞", "伤口", "细胞", "眼泪", "后悔药", "失眠",
    "半夜", "25号宇宙", "老鼠天堂", "安静房间", "月球", "最速降线", "黄金角",
    "扎根", "只剩最后", "静音", "夜路", "从不", "安静下来", "走远",
)
_WX_BREAK_KEYWORDS = (
    "自然", "nature", "science", "黄仁勋", "马斯克", "巴菲特", "伯克希尔",
    "英伟达", "谷歌", "openai", "claude", "anthropic", "meta", "苹果",
    "突破", "首次", "突发", "认栽", "小行星", "诺贝尔", "中科院", "反转", "发布",
)
_WX_ABSTRACT_PENALTY = ("旁观者效应", "煤气灯效应", "螃蟹效应", "心理学效应")

_AIHOT_CACHE_DIR = ROOT_DIR / "episodes" / ".aihot_cache"


def _load_realtime_hot_topics(limit: int = 12) -> list[dict[str, Any]]:
    """无阻塞读取本地实时热点缓存（episodes/.aihot_cache/hot_topics.json & selected_items.json）。"""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for fname, tag in (("hot_topics.json", "实时热榜"), ("selected_items.json", "精选快讯")):
        p = _AIHOT_CACHE_DIR / fname
        if not p.is_file():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            items = (data.get("items") or (data.get("data") or {}).get("items") or []) if isinstance(data, dict) else []
            if not isinstance(items, list):
                continue
            for raw in items:
                if not isinstance(raw, dict):
                    continue
                title = str(raw.get("title") or "").strip()
                if not title or title in seen:
                    continue
                seen.add(title)
                en_tokens = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9._-]{2,}", title)]
                cn_entities = [k for k in _MP_BIGTECH_ENTITIES + _WX_BREAK_KEYWORDS if k in title.lower()]
                out.append({
                    "title": title,
                    "tag": tag,
                    "sourceCount": int(raw.get("sourceCount") or raw.get("signalCount") or 1),
                    "keywords": list(dict.fromkeys(en_tokens + cn_entities)),
                    "summary": str(raw.get("summary") or raw.get("reason") or "").strip()[:80],
                })
                if len(out) >= limit:
                    return out
        except Exception:
            continue
    return out


def _compute_platform_growth_stats(all_items: list[dict[str, Any]]) -> dict[str, Any]:
    """从全平台实测作品实时提取三平台核心增长杠杆指标，供洞察卡片与推荐引擎动态引用。"""
    dy_items = [x for x in all_items if x.get("platform") == "douyin"]
    wx_items = [x for x in all_items if x.get("platform") == "wechat_channels"]
    mp_items = [x for x in all_items if x.get("platform") == "wechat_mp"]

    def _cat_fpk(items: list[dict[str, Any]], cat_name: str) -> tuple[int, int, int, float | None]:
        sub = [x for x in items if x.get("category") == cat_name]
        v = sum(int(x["views"]) for x in sub if x.get("views") is not None)
        f = sum(int(x["followersGain"]) for x in sub if x.get("followersGain") is not None)
        fpk = round((f / v) * 1000.0, 2) if v > 0 and any(x.get("followersGain") is not None for x in sub) else None
        return len(sub), v, f, fpk

    # Douyin
    dy_tot_fol = sum(int(x["followersGain"]) for x in dy_items if x.get("followersGain") is not None)
    dy_tool_n, dy_tool_v, dy_tool_f, dy_tool_fpk = _cat_fpk(dy_items, "开源工具")
    dy_sci_n, dy_sci_v, dy_sci_f, dy_sci_fpk = _cat_fpk(dy_items, "科普百科")
    dy_tool_fol_share = round((dy_tool_f / dy_tot_fol) * 100.0, 1) if dy_tot_fol > 0 else None
    dy_med_bounce = _median_or_none([x.get("twoSecBounce") for x in dy_items])
    dy_tool_likes = sum(int(x["likes"]) for x in dy_items if x.get("category") == "开源工具" and x.get("likes") is not None)
    dy_tool_collects = sum(int(x["collects"]) for x in dy_items if x.get("category") == "开源工具" and x.get("collects") is not None)
    dy_tool_cl_ratio = round(dy_tool_collects / dy_tool_likes, 2) if dy_tool_likes > 0 else None

    # WeChat Channels
    wx_views_items = [x for x in wx_items if x.get("views") is not None]
    wx_top = max(wx_views_items, key=lambda x: int(x["views"])) if wx_views_items else None
    wx_med_comp = _median_or_none([x.get("completionRate") for x in wx_items])
    wx_share_rates = [
        round((int(x["shares"]) / int(x["views"])) * 100.0, 2)
        for x in wx_items
        if x.get("views") and int(x["views"]) > 0 and x.get("shares") is not None
    ]
    wx_med_share = _median_or_none(wx_share_rates)
    wx_high_comp = [x for x in wx_items if x.get("completionRate") is not None and float(x["completionRate"]) >= 15.0]

    # WeChat MP
    mp_views_items = [x for x in mp_items if x.get("views") is not None]
    mp_tot_v = sum(int(x["views"]) for x in mp_views_items)
    mp_sorted_v = sorted(mp_views_items, key=lambda x: int(x["views"]), reverse=True)
    mp_top2_share = round((sum(int(x["views"]) for x in mp_sorted_v[:2]) / mp_tot_v) * 100.0, 1) if mp_tot_v > 0 and len(mp_sorted_v) >= 2 else None
    mp_deep = [x for x in mp_views_items if x.get("category") == "深度热点"]
    mp_tools = [x for x in mp_views_items if x.get("category") in ("工具实测", "开源工具")]
    mp_deep_med_v = _median_or_none([x.get("views") for x in mp_deep])
    mp_tools_med_v = _median_or_none([x.get("views") for x in mp_tools])
    mp_deep_v_sum = sum(int(x["views"]) for x in mp_deep)
    mp_deep_sh_sum = sum(int(x["shares"]) for x in mp_deep if x.get("shares") is not None)
    mp_tools_v_sum = sum(int(x["views"]) for x in mp_tools)
    mp_tools_sh_sum = sum(int(x["shares"]) for x in mp_tools if x.get("shares") is not None)
    mp_deep_sr = round((mp_deep_sh_sum / mp_deep_v_sum) * 100.0, 2) if mp_deep_v_sum > 0 else None
    mp_tools_sr = round((mp_tools_sh_sum / mp_tools_v_sum) * 100.0, 2) if mp_tools_v_sum > 0 else None

    return {
        "douyin": {
            "count": len(dy_items),
            "totalFollowersGain": dy_tot_fol,
            "toolCount": dy_tool_n,
            "toolFpk": dy_tool_fpk,
            "toolFolShare": dy_tool_fol_share,
            "toolCollectLikeRatio": dy_tool_cl_ratio,
            "sciCount": dy_sci_n,
            "sciFpk": dy_sci_fpk,
            "medianBounce": dy_med_bounce,
        },
        "wechat_channels": {
            "count": len(wx_items),
            "viewsCount": len(wx_views_items),
            "topTitle": (wx_top.get("title") or "")[:22] if wx_top else "",
            "topViews": int(wx_top["views"]) if wx_top else None,
            "medianComp": wx_med_comp,
            "medianShareRate": wx_med_share,
            "highCompCount": len(wx_high_comp),
        },
        "wechat_mp": {
            "count": len(mp_items),
            "viewsCount": len(mp_views_items),
            "top2Share": mp_top2_share,
            "deepCount": len(mp_deep),
            "deepMedViews": mp_deep_med_v,
            "deepShareRate": mp_deep_sr,
            "toolsCount": len(mp_tools),
            "toolsMedViews": mp_tools_med_v,
            "toolsShareRate": mp_tools_sr,
        },
    }


def _build_platform_insights(
    all_items: list[dict[str, Any]],
    platforms: list[dict[str, Any]],
    active_filter: str,
) -> list[dict[str, Any]]:
    """按三平台真实数据生成「平台增长杠杆」洞察卡，直接透明呈现看板建议背后的依据。"""
    gs = _compute_platform_growth_stats(all_items)
    plat_lookup = {p["id"]: p for p in platforms}
    insights: list[dict[str, Any]] = []

    # 1. Douyin
    if active_filter in ("all", "douyin"):
        dy = gs["douyin"]
        pm = plat_lookup.get("douyin", {"shortName": "抖音", "color": "#5ac8fa"})
        if dy["toolFpk"] is not None and dy["sciFpk"] is not None:
            ratio = round(dy["toolFpk"] / dy["sciFpk"], 1) if dy["sciFpk"] > 0 else None
            headline = f"开源工具贡献 {dy['toolFolShare']}% 涨粉，核心卡点在 2 秒跳出率"
            metric_tag = f"工具千粉 {dy['toolFpk']} vs 科普 {dy['sciFpk']}"
            finding = (
                f"开源工具（{dy['toolCount']}条）千粉 {dy['toolFpk']}，是科普百科（{dy['sciFpk']}）的 {ratio} 倍"
                + (f"，藏赞比达 {dy['toolCollectLikeRatio']}" if dy["toolCollectLikeRatio"] is not None else "")
                + (f"；当前中位 2 秒跳出率 {dy['medianBounce']}%（红线 ≤30%）。" if dy["medianBounce"] is not None else "。")
            )
        else:
            headline = "聚焦开源工具/万星神器，压低前 2 秒跳出率"
            metric_tag = f"共追踪 {dy['count']} 条"
            finding = "同步抖音创作者后台完整播放、涨粉与 2 秒跳出率后，将自动计算类目涨粉倍率。"
        insights.append({
            "platform": "douyin",
            "name": pm["shortName"],
            "color": pm["color"],
            "headline": headline,
            "metricTag": metric_tag,
            "finding": finding,
            "action": "推荐引擎已对抖音「开源工具/万星神器」重加权，对「科普百科」降权改推视频号；前 2 秒必出运行结果。",
        })

    # 2. WeChat Channels
    if active_filter in ("all", "wechat_channels"):
        wx = gs["wechat_channels"]
        pm = plat_lookup.get("wechat_channels", {"shortName": "视频号", "color": "#34c78a"})
        wx_winners = sorted(
            [x for x in all_items if x.get("platform") == "wechat_channels" and x.get("views") is not None and int(x["views"]) >= 1300],
            key=lambda x: int(x["views"]),
            reverse=True,
        )
        if wx["topViews"] is not None:
            headline = "「实时热点突发」冲高播 + 「蒸馏视觉散文」稳高赞高转发"
            metric_tag = f"破千爆款 {len(wx_winners)} 条 · 最高 {wx['topViews']:,}"
            top_refs = "、".join(f"《{(x.get('title') or '')[:12]}》{int(x['views']):,}" for x in wx_winners[:3])
            finding = (
                f"数据起量最好两类：{top_refs}；实时大人物/资本突发最容易冲 3k–7k 播，蒸馏视觉散文（如灯塔 3,505 播/22 转发/104 赞）互动与转化最稳。"
            )
        else:
            headline = "实时热点冲高播 + 爆款蒸馏稳互动，避开抽象概念说教"
            metric_tag = f"本地 {wx['count']} 条"
            finding = "从视频号助手粘贴最新播放、完播率与转发数据后，将自动校准高播与蒸馏模型。"
        insights.append({
            "platform": "wechat_channels",
            "name": pm["shortName"],
            "color": pm["color"],
            "headline": headline,
            "metricTag": metric_tag,
            "finding": finding,
            "action": "工作日双更（午 12:00 实时热点/大人物突发 + 晚 21:00 爆款蒸馏/视觉散文），周六/周日单更 1 条。",
        })

    # 3. WeChat MP
    if active_filter in ("all", "wechat_mp"):
        mp = gs["wechat_mp"]
        pm = plat_lookup.get("wechat_mp", {"shortName": "公众号", "color": "#f5c518"})
        if mp["deepMedViews"] is not None and mp["toolsMedViews"] is not None:
            mult = round(mp["deepMedViews"] / mp["toolsMedViews"], 1) if mp["toolsMedViews"] > 0 else None
            headline = "新闻资讯主攻破圈拉量，工作日 20:00 补发技术类提转发"
            metric_tag = f"新闻中位 {int(mp['deepMedViews'])}读 vs 技术 {int(mp['toolsMedViews'])}读"
            finding = (
                f"新闻资讯/深度热点中位阅读是技术工具类的 {mult} 倍"
                + (f"（头部 2 篇贡献 {mp['top2Share']}% 阅读）" if mp["top2Share"] is not None else "")
                + (f"；技术类转发率达 {mp['toolsShareRate']}%（高于新闻类 {mp['deepShareRate']}%），适合晚间 20:00 补发。" if mp["toolsShareRate"] is not None and mp["deepShareRate"] is not None else "。")
            )
        else:
            headline = "新闻资讯主攻早间破圈，工作日 20:00 补发技术类"
            metric_tag = f"共追踪 {mp['count']} 篇"
            finding = "同步公众号后台阅读与转发数据后，将自动校准早间新闻热点与晚间技术类表现。"
        insights.append({
            "platform": "wechat_mp",
            "name": pm["shortName"],
            "color": pm["color"],
            "headline": headline,
            "metricTag": metric_tag,
            "finding": finding,
            "action": "工作日双更（08:00–10:00 新闻资讯 + 20:00 技术实操），周六/周日单更 1 篇新闻资讯（三平台周末均单更）。",
        })

    return insights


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

    # 1a. 公众号：今日已发布或已推草稿箱（严格按北京时间，优先融合实时同步指标）
    mp_meta = plat_lookup.get("wechat_mp", {"shortName": "公众号", "color": "#f5c518"})
    mp_live_by_slug = {
        str(it.get("slug")): it
        for it in all_items
        if it.get("platform") == "wechat_mp" and it.get("slug")
    }
    for art in articles:
        am = art.get("meta") or {}
        status = str(am.get("status") or "draft")
        live_it = mp_live_by_slug.get(art["slug"])
        live_pub_bjt = _bjt_date_from_str(str((live_it or {}).get("publishedAt") or ""), assume_bjt=True)
        pub_bjt = _bjt_date_from_str(str(am.get("publishedAtBjt") or ""), assume_bjt=True)
        push_bjt = _bjt_date_from_str(str(am.get("pushedAtBjt") or ""), assume_bjt=True)
        sched_bjt = str(art.get("scheduleDateBjt") or "").strip()
        is_pub_today = (live_pub_bjt == today_bjt) or (status == "published" and (pub_bjt == today_bjt or sched_bjt == today_bjt))
        is_push_today = (not is_pub_today) and (status == "draft_pushed" and (sched_bjt == today_bjt or (not sched_bjt and push_bjt == today_bjt)))
        if is_pub_today or is_push_today:
            cat = _normalize_category(art.get("track"), art.get("title", ""))
            m = am.get("metrics") or {}
            views = (live_it or {}).get("views")
            if views is None:
                views = _safe_int(m.get("views7d") if m.get("views7d") is not None else m.get("views48h"))
            _add_today({
                "platform": "wechat_mp",
                "platformName": mp_meta["shortName"],
                "platformColor": mp_meta["color"],
                "id": f"mp_{art['slug']}",
                "slug": art["slug"],
                "linkType": "article",
                "title": (live_it or {}).get("title") or art.get("title") or art["slug"],
                "category": cat,
                "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                "publishedAt": str((live_it or {}).get("publishedAt") or am.get("publishedAtBjt") or am.get("pushedAtBjt") or f"{today_bjt} {art.get('scheduleSlotBjt') or ''}").strip(),
                "status": "published" if is_pub_today else "draft_pushed",
                "statusLabel": "已发布" if is_pub_today else "已推草稿箱",
                "coverUrl": (art.get("build") or {}).get("coverUrl") or (live_it or {}).get("coverUrl"),
                "views": views,
                "likes": (live_it or {}).get("likes"),
                "interactions": (live_it or {}).get("interactions"),
            })

    # 1b. 统一作品列表中今日发布的条目（全平台，含公众号未关联本地草稿的今日线上文章）
    for it in all_items:
        pid = it["platform"]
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

    # 统一三平台工作日/周末日更额度（北京时间）：周一至周五双更（2），周六周日单更（1）
    today_is_weekend = now_bjt.weekday() >= 5
    tomorrow_is_weekend = tomorrow_bjt_dt.weekday() >= 5
    today_quota = 1 if today_is_weekend else 2
    tomorrow_quota = 1 if tomorrow_is_weekend else 2

    platform_summary: list[dict[str, Any]] = []
    today_done_by_plat: dict[str, int] = {}
    for p in platforms:
        pid = p["id"]
        if active_filter != "all" and pid != active_filter:
            continue
        p_items = [x for x in today_items if x["platform"] == pid]
        pub_cnt = sum(1 for x in p_items if x["status"] == "published")
        draft_cnt = sum(1 for x in p_items if x["status"] == "draft_pushed")
        sched_cnt = sum(1 for x in p_items if x["status"] == "scheduled")
        unit = "篇" if pid == "wechat_mp" else "条"
        done_cnt = pub_cnt + draft_cnt + sched_cnt
        today_done_by_plat[pid] = done_cnt
        if done_cnt >= today_quota:
            st_code = "done" if pub_cnt >= today_quota else "scheduled"
            if pub_cnt >= today_quota:
                st_label = f"已发 {pub_cnt}/{today_quota}{unit}（达标）"
            elif pub_cnt > 0:
                st_label = f"已发 {pub_cnt} · 待发 {done_cnt - pub_cnt}（{done_cnt}/{today_quota}{unit}）"
            else:
                st_label = f"今日已排 {done_cnt}/{today_quota}{unit}"
        elif done_cnt > 0:
            st_code = "partial"
            st_label = f"已进 {done_cnt}/{today_quota}{unit} · 还差 {today_quota - done_cnt}{unit}"
        else:
            st_code = "empty"
            st_label = f"今日未发（目标 {today_quota}{unit}）"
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
        "dateLabel": f"{today_bjt}（北京时间 · 周{_WEEKDAYS_CN[now_bjt.weekday()]} · {'周末单更' if today_is_weekend else '工作日双更'}）",
        "totalCount": len(scoped_today_items),
        "platformSummary": platform_summary,
        "items": scoped_today_items,
    }

    # ---------------- 2. 今日未满额优先 / 已满额切明日 (tomorrowPlan) ----------------
    ws_meta_dismiss = load_workspace_meta()
    dismissed_recs = ws_meta_dismiss.get("dismissedRecommendations") or []
    if not isinstance(dismissed_recs, list):
        dismissed_recs = []

    def _is_dismissed(plat: str, slug: str = "", title: str = "") -> bool:
        s_norm = (slug or "").strip()
        t_norm = (title or "").strip()
        for d in dismissed_recs:
            if not isinstance(d, dict):
                continue
            dp = str(d.get("platform") or "").strip()
            if dp and dp != plat:
                continue
            ds = str(d.get("slug") or "").strip()
            dt = str(d.get("title") or "").strip()
            if s_norm and ds and s_norm == ds:
                return True
            if not s_norm and t_norm and dt and t_norm == dt:
                return True
            if t_norm and dt and not ds and t_norm == dt:
                return True
        return False

    def _dismissed_count(plat: str) -> int:
        return sum(1 for d in dismissed_recs if isinstance(d, dict) and str(d.get("platform") or "").strip() == plat)

    def _target_for_platform(pid: str) -> tuple[str, str, str, str, int, int, bool]:
        """返回 (targetDay, targetDate, targetDateLabel, primaryBadge, targetQuota, remainingSlots, isWeekend)。"""
        done_cnt = today_done_by_plat.get(pid, 0)
        if done_cnt < today_quota:
            rem = today_quota - done_cnt
            if today_is_weekend:
                lbl = f"今日 {today_bjt}（周{_WEEKDAYS_CN[now_bjt.weekday()]} · 周末单更）"
                badge = "今日首推"
            elif done_cnt == 0:
                lbl = f"今日 {today_bjt}（周{_WEEKDAYS_CN[now_bjt.weekday()]} · 双更 0/2）"
                badge = "今日首推"
            else:
                lbl = f"今日 {today_bjt}（周{_WEEKDAYS_CN[now_bjt.weekday()]} · 补第2条）"
                badge = "今日第2条"
            return ("today", today_bjt, lbl, badge, today_quota, rem, today_is_weekend)
        if tomorrow_is_weekend:
            lbl = f"明日 {tomorrow_bjt}（周{_WEEKDAYS_CN[tomorrow_bjt_dt.weekday()]} · 周末单更）"
            badge = "周末首推"
        else:
            lbl = f"明日 {tomorrow_bjt}（周{_WEEKDAYS_CN[tomorrow_bjt_dt.weekday()]} · 工作日双更）"
            badge = "明日首推"
        return ("tomorrow", tomorrow_bjt, lbl, badge, tomorrow_quota, tomorrow_quota, tomorrow_is_weekend)

    now_ts_sec = time.time()

    def _freshness_bonus(mtime_ms: Any) -> tuple[float, str]:
        """给近期新渲染成片加新鲜度权重，避免老旧未发库存永久霸占首推位。"""
        n = _safe_num(mtime_ms)
        if n is None or n <= 0:
            return 0.0, ""
        ts_sec = n / 1000.0 if n > 1e11 else n
        age_hours = max(0.0, (now_ts_sec - ts_sec) / 3600.0)
        if age_hours <= 24.0:
            return 22.0, "24h 内新成片（优先尝鲜）"
        if age_hours <= 72.0:
            return 14.0, "近 3 天新成片"
        if age_hours <= 168.0:
            return 6.0, ""
        if age_hours > 336.0:
            return -4.0, ""
        return 0.0, ""

    unused_ideas = [i for i in ideas if not i.get("hasEpisode")]
    tomorrow_platforms: list[dict[str, Any]] = []

    growth = _compute_platform_growth_stats(all_items)

    def _cat_bonus_and_reason(cat_name: str) -> tuple[float, str]:
        cs = cat_lookup.get(cat_name)
        if not cs:
            return 0.0, ""
        if cs.get("followersPer1kViews") is not None:
            return min(15.0, float(cs["followersPer1kViews"]) * 0.5), f"「{cat_name}」类目每千播放涨粉 {cs['followersPer1kViews']}"
        if cs.get("avgWeightedScore"):
            return min(12.0, float(cs["avgWeightedScore"]) * 0.15), f"「{cat_name}」类目均互动分 {cs['avgWeightedScore']}（{cs['count']}条）"
        return 0.0, ""

    # 2a. 抖音推荐（基于实测：开源工具贡献 >80% 涨粉，科普百科千粉极低；核心瓶颈为 2s 跳出率；工作日双更/周末单更）
    if active_filter in ("all", "douyin"):
        dy_target_day, dy_target_date, dy_target_label, dy_primary_badge, dy_quota, dy_rem, dy_is_wknd = _target_for_platform("douyin")
        dy_g = growth["douyin"]
        dy_bounce_tip = (
            f"发前核对前 2 秒直接出结果画面（账号中位 2s 跳出 {dy_g['medianBounce']}%），发后 5 分钟补置顶二选一首评"
            if dy_g.get("medianBounce") is not None and dy_g["medianBounce"] > 30
            else "前 2 秒直出神器运行结果，发后 5 分钟补置顶二选一首评拉动评论"
        )
        dy_cands: list[dict[str, Any]] = []
        scheduled_dy_slugs: set[str] = set()
        for job in schedules:
            if job.get("status") != "scheduled":
                continue
            job_bjt = _bjt_date_from_ts(job.get("scheduledTs")) or _bjt_date_from_str(str(job.get("scheduledAt") or ""))
            if job_bjt != dy_target_date:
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
                "reasons": [f"已在抖音定时队列排期（{job.get('scheduledAt') or dy_target_date}）", "到点将自动执行投稿，建议提前核对封面与首评"],
                "tip": dy_bounce_tip,
                "actionType": "open_episode_publish",
                "actionLabel": "查看排期",
                "scheduledAt": str(job.get("scheduledAt") or ""),
                "_mtime": float((ep.get("render") or {}).get("finalMtime") or 0) if ep else 0.0,
            })

        ready_dy_count = 0
        for ep in episodes:
            slug = ep["dirSlug"]
            if slug in scheduled_dy_slugs:
                continue
            if _is_dismissed("douyin", slug, ep.get("title") or ""):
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
            full_text = f"{title} {ep.get('topic') or ''} {' '.join(ep.get('tags') or [])}".lower()
            sc = 120.0 if has_final else 40.0
            reasons: list[str] = []
            if has_final:
                dur = render.get("actualDurationSec")
                dur_sec = float(dur) if dur else None
                reasons.append("成片已渲染就绪" + (f"（{round(dur_sec)}s）" if dur_sec else "") + (" + 封面齐全" if has_cover else "，缺封面"))
                if dur_sec and 45.0 <= dur_sec <= 65.0:
                    sc += 10.0
                f_sc, f_reason = _freshness_bonus(render.get("finalMtime"))
                sc += f_sc
                if f_reason:
                    reasons.append(f_reason)
            else:
                reasons.append("脚本已建档，尚未渲染成片")
            if has_cover:
                sc += 15.0
            if ep.get("primaryPlatform") == "douyin":
                sc += 20.0
            # 抖音实测类目分化：开源工具重加权，科普百科降权
            if cat == "开源工具":
                sc += 30.0
                if dy_g.get("toolFpk") is not None:
                    reasons.append(f"命中抖音主力涨粉赛道「开源工具」（千粉 {dy_g['toolFpk']}）")
            elif cat == "科普百科":
                sc -= 25.0
                if dy_g.get("sciFpk") is not None:
                    reasons.append(f"科普百科在抖音千粉仅 {dy_g['sciFpk']}，建议优先主发视频号")
            # 抖音高转化关键词加权
            dy_kw_hits = [k for k in _DY_PROVEN_KEYWORDS if k in full_text]
            if dy_kw_hits:
                sc += min(24.0, len(dy_kw_hits) * 12.0)
                reasons.append(f"命中高吸粉词「{'/'.join(dy_kw_hits[:2])}」")
            w_sc, w_hits = _score_text_weights(full_text, track, weights)
            sc += w_sc
            if w_hits and len(reasons) < 3:
                reasons.append("；".join(w_hits[:2]))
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
                "tip": dy_bounce_tip,
                "actionType": "open_episode_publish" if has_final else "open_episode_script",
                "actionLabel": "去发布" if has_final else "去渲染",
                "scheduledAt": "",
                "_mtime": float(render.get("finalMtime") or 0),
            })

        if len(dy_cands) < 3:
            scored_dy_ideas: list[tuple[float, dict[str, Any], str, list[str]]] = []
            for idea in unused_ideas:
                title = idea.get("title") or ""
                cat = _normalize_category(idea.get("mainType"), title)
                full_text = f"{title} {idea.get('topic') or ''}".lower()
                is_ai_tool = (idea.get("mainType") == "ai_tools" or cat == "开源工具")
                w_sc, w_hits = _score_text_weights(full_text, str(idea.get("mainType") or ""), weights)
                dy_kw_hits = [k for k in _DY_PROVEN_KEYWORDS if k in full_text]
                sc = (35.0 if is_ai_tool else (5.0 if cat != "科普百科" else -10.0)) + (8.0 if idea.get("priority") == "S" else 0.0) + min(20.0, len(dy_kw_hits) * 10.0) + w_sc
                reasons = [f"选题库优先级 {idea.get('priority') or 'S'}，尚未制作"]
                if dy_kw_hits:
                    reasons.append(f"命中抖音高吸粉词「{'/'.join(dy_kw_hits[:2])}」")
                elif w_hits:
                    reasons.append("；".join(w_hits[:2]))
                elif idea.get("logic"):
                    reasons.append(str(idea["logic"])[:46])
                scored_dy_ideas.append((sc, idea, cat, reasons))
            scored_dy_ideas.sort(key=lambda x: x[0], reverse=True)
            for sc, idea, cat, reasons in scored_dy_ideas:
                if len(dy_cands) >= 3:
                    break
                dy_cands.append({
                    "kind": "idea",
                    "slug": idea.get("slug") or "",
                    "title": idea.get("title") or "",
                    "category": cat,
                    "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                    "coverUrl": None,
                    "readiness": "idea",
                    "readinessLabel": "选题待制作",
                    "score": round(sc, 1),
                    "reasons": reasons[:3],
                    "tip": dy_bounce_tip,
                    "actionType": "create_episode",
                    "actionLabel": "一键新建",
                    "scheduledAt": "",
                    "_mtime": 0.0,
                })

        dy_cands.sort(key=lambda x: (x["score"], x.get("_mtime", 0.0)), reverse=True)
        for item in dy_cands:
            item.pop("_mtime", None)
        dy_hint = (
            f"重仓「开源工具/万星神器」（实测千粉 {dy_g['toolFpk']} vs 科普 {dy_g['sciFpk']}），优先 45–65s 新成片"
            if dy_g.get("toolFpk") is not None and dy_g.get("sciFpk") is not None
            else "优先开源工具/实操短视频（45–65s），按成片就绪度 + 新鲜度 + 高吸粉词排序"
        )
        tomorrow_platforms.append({
            "platform": "douyin",
            "name": dy_meta["shortName"],
            "fullName": "抖音开放平台",
            "color": dy_meta["color"],
            "targetDay": dy_target_day,
            "targetDateBjt": dy_target_date,
            "targetDateLabel": dy_target_label,
            "primaryBadge": dy_primary_badge,
            "dailyQuota": dy_quota,
            "isWeekendTarget": dy_is_wknd,
            "recommendedWindow": "12:30 或 19:30 BJT（周末单更）" if dy_is_wknd else "午 12:30 + 晚 19:30 BJT（工作日双更）",
            "strategyHint": dy_hint + (" · 周六/周日仅发 1 条" if dy_is_wknd else f" · 工作日双更（待补 {dy_rem} 条）"),
            "primary": dy_cands[0] if dy_cands else None,
            "backups": dy_cands[1:3],
            "pendingReadyCount": ready_dy_count,
            "dismissedCount": _dismissed_count("douyin"),
            "warning": "" if (ready_dy_count > 0 or scheduled_dy_slugs) else "当前抖音待发队列无已渲染成片，建议先渲染或新建一条开源工具视频",
        })

    # 2b. 视频号推荐：实时热点/大人物突发（冲高播）+ 爆款蒸馏/视觉散文（对标灯塔 3,505 播/22 转发/104 赞）；工作日双槽/周末单更
    if active_filter in ("all", "wechat_channels"):
        wx_target_day, wx_target_date, wx_target_label, wx_primary_badge, wx_quota, wx_rem, wx_is_wknd = _target_for_platform("wechat_channels")
        wx_meta = plat_lookup.get("wechat_channels", {"shortName": "视频号", "color": "#34c78a"})
        realtime_hots = _load_realtime_hot_topics(limit=10)
        hot_kw_pool: set[str] = set()
        for ht in realtime_hots:
            for kw in ht.get("keywords") or []:
                hot_kw_pool.add(kw.lower())

        wx_hot_tip = "紧扣实时热点/大人物冲突（对标巴菲特 7,001 / 黄仁勋 3,806 播），前 3 秒直接抛核心数字与反差，短标题 6–16 字纯中文"
        wx_distill_tip = "复用昨天《灯塔》(3,505播/22转/104赞) 蒸馏视觉散文节奏：暗夜暖金 + 具象隐喻，目标完播 ≥15%、转发 ≥1.5%"

        wx_hot_cands: list[dict[str, Any]] = []
        wx_distill_cands: list[dict[str, Any]] = []
        ready_wx_count = 0

        for ep in episodes:
            slug = ep["dirSlug"]
            if _is_dismissed("wechat_channels", slug, ep.get("title") or ""):
                continue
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
            theme = str(ep.get("theme") or "").lower()
            cat = _normalize_category(track, title, ep.get("pipeline", ""))
            full_text = f"{title} {ep.get('topic') or ''} {' '.join(ep.get('tags') or [])}".lower()

            is_distill_style = (
                theme in ("cinematic_essay", "geo_poetry")
                or track in ("cinematic_essay", "geo_poetry")
                or any(k in full_text for k in _WX_DISTILL_KEYWORDS)
            )
            matched_hot_kws = [k for k in hot_kw_pool if len(k) >= 2 and k in full_text]
            break_hits = [k for k in _WX_BREAK_KEYWORDS if k in full_text]
            scene_hits = [k for k in _WX_SCENE_KEYWORDS if k in full_text]

            sc = 115.0 if has_final else 35.0
            reasons: list[str] = []
            if has_final:
                dur = render.get("actualDurationSec")
                reasons.append("成片已渲染就绪" + (f"（{round(float(dur))}s）" if dur else "") + (" + 封面齐全" if has_cover else "，缺封面"))
                f_sc, f_reason = _freshness_bonus(render.get("finalMtime"))
                sc += f_sc
                if f_reason:
                    reasons.append(f_reason)
            else:
                reasons.append("脚本已建档，尚未渲染成片")
            if has_cover:
                sc += 15.0
            if ep.get("primaryPlatform") == "wechat":
                sc += 20.0
            if (ep.get("validation") or {}).get("status") == "ok":
                sc += 8.0

            if is_distill_style:
                if theme == "cinematic_essay" or track == "cinematic_essay":
                    sc += 42.0
                    reasons.append("命中「暗夜暖金·视觉散文」蒸馏爆款线（对标灯塔 3,505 播）")
                elif theme == "geo_poetry" or track == "geo_poetry":
                    sc += 34.0
                    reasons.append("命中「星轨几何诗」视觉蒸馏线（高完播/高赞）")
                else:
                    sc += 28.0
                    reasons.append("命中具象生活隐喻/反常识蒸馏模型（对标灯塔/半夜醒来 3k+ 播）")
                if scene_hits:
                    sc += 12.0
                wx_distill_cands.append({
                    "kind": "episode",
                    "slug": slug,
                    "title": title,
                    "category": "情感视觉" if theme in ("cinematic_essay", "geo_poetry") else cat,
                    "categoryColor": CATEGORY_COLORS.get("情感视觉" if theme in ("cinematic_essay", "geo_poetry") else cat, "#94a3b8"),
                    "coverUrl": render.get("coverUrl"),
                    "readiness": "ready" if has_final else "needs_render",
                    "readinessLabel": "成片就绪·可直接发" if has_final else "脚本待渲染",
                    "score": round(sc, 1),
                    "reasons": reasons[:3],
                    "tip": wx_distill_tip,
                    "actionType": "open_episode_publish" if has_final else "open_episode_script",
                    "actionLabel": "去发布" if has_final else "去渲染",
                    "scheduledAt": "",
                    "_mtime": float(render.get("finalMtime") or 0),
                })
            else:
                if matched_hot_kws:
                    sc += 38.0
                    reasons.append(f"命中当前实时热点词「{'/'.join(matched_hot_kws[:2])}」")
                if break_hits:
                    sc += 24.0
                    reasons.append("命中大人物/权威突发高播模型（对标 3k–7k 播）")
                if scene_hits:
                    sc += 12.0
                if not scene_hits and not matched_hot_kws and any(k in full_text for k in _WX_ABSTRACT_PENALTY):
                    sc -= 18.0
                    reasons.append("纯抽象心理学概念，实测完播偏低")
                wx_hot_cands.append({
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
                    "tip": wx_hot_tip,
                    "actionType": "open_episode_publish" if has_final else "open_episode_script",
                    "actionLabel": "去发布" if has_final else "去渲染",
                    "scheduledAt": "",
                    "_mtime": float(render.get("finalMtime") or 0),
                })

        realtime_idea_cands: list[dict[str, Any]] = []
        for idx, ht in enumerate(realtime_hots):
            ht_title = ht["title"]
            if _is_dismissed("wechat_channels", "", ht_title):
                continue
            if len(realtime_idea_cands) >= 3:
                break
            ht_cat = _normalize_category("", ht_title)
            realtime_idea_cands.append({
                "kind": "idea",
                "slug": "",
                "title": ht_title,
                "category": "深度热点" if ht_cat == "其他" else ht_cat,
                "categoryColor": CATEGORY_COLORS.get("深度热点" if ht_cat == "其他" else ht_cat, "#f5c518"),
                "coverUrl": None,
                "readiness": "idea",
                "readinessLabel": f"🔥 {ht['tag']}·现采",
                "score": round(155.0 - idx * 6.0 + min(15.0, ht["sourceCount"] * 2.0), 1),
                "reasons": [
                    f"实时热点（{ht['sourceCount']} 家媒体/信号源追踪），紧贴当下流量池",
                    "视频号历史最高播均为大人物/科技突发（巴菲特 7,001 / 黄仁勋 3,806 播）",
                ],
                "tip": wx_hot_tip,
                "actionType": "create_episode",
                "actionLabel": "一键现采制作",
                "scheduledAt": "",
                "_mtime": 0.0,
            })

        wx_hot_cands.sort(key=lambda x: (x["score"], x.get("_mtime", 0.0)), reverse=True)
        wx_distill_cands.sort(key=lambda x: (x["score"], x.get("_mtime", 0.0)), reverse=True)
        for lst in (wx_hot_cands, wx_distill_cands, realtime_idea_cands):
            for item in lst:
                item.pop("_mtime", None)

        best_hot_ep = wx_hot_cands[0] if wx_hot_cands else None
        hot_ep_matches_rt = bool(best_hot_ep and any("实时热点" in r for r in best_hot_ep.get("reasons") or []))
        hot_pick = best_hot_ep if hot_ep_matches_rt else (realtime_idea_cands[0] if realtime_idea_cands else best_hot_ep)
        distill_pick = wx_distill_cands[0] if wx_distill_cands else (wx_hot_cands[0] if wx_hot_cands else None)

        wx_today_items = [x for x in today_items if x["platform"] == "wechat_channels"]
        wx_today_cnt = len(wx_today_items)
        wx_slots: list[dict[str, Any]] = []
        if wx_is_wknd:
            wknd_pick = distill_pick or hot_pick
            wx_slots.append({
                "slotId": "wx_weekend",
                "slotLabel": "周末单更 · 爆款蒸馏 / 实时热点",
                "timeWindow": "12:00 或 21:00 BJT",
                "done": False,
                "candidate": wknd_pick,
                "emptyHint": "当前无待发视频号成片，建议按实时热点或灯塔同款视觉散文现做 1 条",
            })
            wx_primary = wknd_pick
            wx_backups = [c for c in (wx_distill_cands[1:3] + ([best_hot_ep] if best_hot_ep and best_hot_ep is not wknd_pick else [])) if c][:2]
            wx_hint = "周末（周六/周日）仅发 1 条：优先爆款蒸馏视觉散文（对标灯塔 3,505 播）或实时热点突发"
            wx_window = "12:00 或 21:00 BJT（周末单更）"
        else:
            slot1_done = (wx_target_day == "today" and wx_today_cnt >= 1)
            wx_slots.append({
                "slotId": "wx_realtime_hot",
                "slotLabel": "主推 · 实时热点 / 突发冲量",
                "timeWindow": "12:00 BJT",
                "done": slot1_done,
                "doneLabel": "今日午间第 1 条已发",
                "candidate": None if slot1_done else hot_pick,
                "emptyHint": "暂无匹配实时热点的现成成片，建议去「事件与观点」抓今天热点现做 1 条",
            })
            wx_slots.append({
                "slotId": "wx_distill_hit",
                "slotLabel": "次推 · 爆款蒸馏 / 视觉散文",
                "timeWindow": "21:00 BJT",
                "done": False,
                "candidate": distill_pick,
                "emptyHint": "暂无蒸馏视觉散文待发成片，建议复刻昨天《灯塔》同款暗夜暖金风格",
            })
            wx_primary = (None if slot1_done else hot_pick) or distill_pick
            used_titles = {c["title"] for c in (hot_pick, distill_pick) if c}
            wx_backups = [c for c in (wx_distill_cands + wx_hot_cands) if c["title"] not in used_titles][:2]
            wx_hint = "工作日双更：午 12:00 追实时热点冲高播（对标 3k–7k），晚 21:00 发爆款蒸馏/视觉散文（对标灯塔 3,505 播）"
            wx_window = "午 12:00 实时热点 + 晚 21:00 蒸馏（工作日双更）"

        tomorrow_platforms.append({
            "platform": "wechat_channels",
            "name": wx_meta["shortName"],
            "fullName": "微信视频号",
            "color": wx_meta["color"],
            "targetDay": wx_target_day,
            "targetDateBjt": wx_target_date,
            "targetDateLabel": wx_target_label,
            "primaryBadge": wx_primary_badge,
            "dailyQuota": wx_quota,
            "isWeekendTarget": wx_is_wknd,
            "recommendedWindow": wx_window,
            "strategyHint": wx_hint,
            "primary": wx_primary,
            "slots": wx_slots,
            "backups": wx_backups,
            "pendingReadyCount": ready_wx_count,
            "dismissedCount": _dismissed_count("wechat_channels"),
            "warning": "" if ready_wx_count > 0 else "当前视频号待发队列无已渲染成片，建议提前准备素材并渲染",
        })

    # 2c. 公众号推荐：以新闻资讯为主，工作日双更（08:00–10:00 新闻资讯 + 20:00 技术类），周六/周日单更 1 篇新闻资讯
    if active_filter in ("all", "wechat_mp"):
        mp_target_day, mp_target_date, mp_target_label, mp_primary_badge, mp_quota, mp_rem, mp_is_wknd = _target_for_platform("wechat_mp")
        mp_g = growth["wechat_mp"]

        # 判断今日已发/已推文章中，新闻资讯槽与技术类槽分别是否已完成
        mp_today_items = [x for x in today_items if x["platform"] == "wechat_mp"]
        mp_today_news_done = any(x.get("category") not in ("工具实测", "开源工具") for x in mp_today_items)
        mp_today_tech_done = any(x.get("category") in ("工具实测", "开源工具") for x in mp_today_items)

        news_cands: list[dict[str, Any]] = []
        tech_cands: list[dict[str, Any]] = []
        target_scheduled_count = 0
        ready_mp_count = 0
        for art in articles:
            am = art.get("meta") or {}
            st = str(am.get("status") or "draft")
            if st in ("published", "archived"):
                continue
            if _is_dismissed("wechat_mp", art.get("slug") or "", art.get("title") or ""):
                continue
            sched_bjt = str(art.get("scheduleDateBjt") or "").strip()
            build = art.get("build") or {}
            has_html = bool(build.get("hasHtml"))
            has_cover = bool(build.get("hasCover"))
            is_pushed = (st == "draft_pushed")
            if is_pushed or has_html:
                ready_mp_count += 1

            is_sched_target = (sched_bjt == mp_target_date)
            is_sched_today = (sched_bjt == today_bjt)
            if is_sched_target:
                target_scheduled_count += 1

            title = art.get("title") or art["slug"]
            title_low = title.lower()
            track = str(art.get("track") or "bigtech_capital")
            cat = _normalize_category(track, title)
            is_tech = (track in ("ai_tools_config", "model_review") or cat in ("工具实测", "开源工具"))

            sc = 0.0
            reasons = []
            if is_sched_target:
                sc += 180.0
                slot = art.get("scheduleSlotBjt") or ("20:00" if is_tech else "08:30")
                day_word = "今日" if mp_target_day == "today" else "明日"
                reasons.append(f"已排期{day_word}北京时间 {mp_target_date} {slot}")
            elif mp_target_day == "tomorrow" and is_sched_today:
                sc -= 60.0
                reasons.append(f"排期为今日（{today_bjt}），请勿跨日重复推送")

            if is_pushed:
                sc += 130.0
                readiness = "scheduled" if is_sched_target else "ready"
                readiness_label = "已推草稿箱·待群发"
                reasons.append("已推送到微信草稿箱，后台可直接定时/群发")
            elif has_html:
                sc += 100.0
                readiness = "scheduled" if is_sched_target else "ready"
                readiness_label = "HTML就绪·待推草稿"
                reasons.append("排版 HTML 已生成" + (" + 封面齐全" if has_cover else "，缺封面"))
            else:
                sc += 40.0
                readiness = "needs_build"
                readiness_label = "草稿待排版"
                reasons.append("正文草稿待编译排版（build_html）")

            has_crisis = bool(_MP_VIRAL_CRISIS_RE.search(title)) or any(k in title_low for k in _MP_CRISIS_KEYWORDS)
            has_bigtech = any(k in title_low for k in _MP_BIGTECH_ENTITIES)
            if not is_tech:
                sc += 25.0
                if has_crisis:
                    sc += 26.0
                    reasons.append("命中新闻资讯 4k–8k 爆款「危机升级」标题结构")
                if has_bigtech:
                    sc += 14.0
                    if not has_crisis:
                        reasons.append("命中大厂/行业突发热点，具备推荐流拉新潜力")
            else:
                if any(k in title_low for k in ("实测", "agent", "mcp", "开源", "配置", "指南", "选型", "工作流")):
                    sc += 16.0
                    reasons.append("契合晚间 20:00 技术实操槽位（高转发沉淀）")

            if has_cover:
                sc += 12.0
            tier = str(art.get("tier") or "")
            if tier == "A":
                sc += 15.0
                if len(reasons) < 3:
                    reasons.append("A 级核心选题")
            elif tier == "B":
                sc += 8.0
            art_score = _safe_num(art.get("score"))
            if art_score and art_score > 0:
                sc += min(20.0, art_score / 5.0)

            mp_tip = (
                f"固定晚间 20:00 BJT 推送，文末配实操清单/关键词回复，放大技术类 {mp_g.get('toolsShareRate') or 5.0}% 高转发优势"
                if is_tech
                else "优先早间 08:00–10:00 BJT 推送；核对「主体突发 + 危机升级」标题，前三段直抛冲突与数据"
            )
            cand = {
                "kind": "article",
                "slug": art["slug"],
                "title": title,
                "category": cat,
                "categoryColor": CATEGORY_COLORS.get(cat, "#94a3b8"),
                "coverUrl": build.get("coverUrl"),
                "readiness": readiness,
                "readinessLabel": readiness_label,
                "score": round(sc, 1),
                "reasons": reasons[:3],
                "tip": mp_tip,
                "actionType": "open_article_publish" if (is_pushed or has_html) else "open_article_edit",
                "actionLabel": "去推送/群发" if (is_pushed or has_html) else "去编辑排版",
                "scheduledAt": f"{sched_bjt} {art.get('scheduleSlotBjt') or ''}".strip() if sched_bjt else "",
            }
            if is_tech:
                tech_cands.append(cand)
            else:
                news_cands.append(cand)

        news_cands.sort(key=lambda x: x["score"], reverse=True)
        tech_cands.sort(key=lambda x: x["score"], reverse=True)

        mp_slots: list[dict[str, Any]] = []
        if mp_is_wknd:
            # 周六/周日仅发 1 篇，优先新闻资讯
            weekend_pick = news_cands[0] if news_cands else (tech_cands[0] if tech_cands else None)
            mp_slots.append({
                "slotId": "weekend_news",
                "slotLabel": "周末单更 · 新闻资讯",
                "timeWindow": "09:00–11:00 BJT",
                "done": False,
                "candidate": weekend_pick,
                "emptyHint": "当前无待发新闻资讯草稿，建议去「事件与观点」现采 1 篇突发热点",
            })
            mp_primary = weekend_pick
            mp_backups = (news_cands[1:3] + tech_cands[:1])[:2]
            mix_hint = "周末（周六/周日）仅发 1 篇，优先新闻资讯/突发热点拉推荐流"
            mp_window = "09:00–11:00 BJT（周末单更）"
        else:
            # 工作日双更：槽位1 早间新闻资讯 + 槽位2 晚 20:00 技术类
            news_done = (mp_target_day == "today" and mp_today_news_done)
            tech_done = (mp_target_day == "today" and mp_today_tech_done)
            news_pick = None if news_done else (news_cands[0] if news_cands else None)
            tech_pick = None if tech_done else (tech_cands[0] if tech_cands else None)
            mp_slots.append({
                "slotId": "morning_news",
                "slotLabel": "主推 · 新闻资讯",
                "timeWindow": "08:00–10:00 BJT",
                "done": news_done,
                "doneLabel": "今日新闻资讯已发/已推",
                "candidate": news_pick,
                "emptyHint": "暂无待发新闻资讯草稿，建议去「事件与观点」现采 1 篇大厂/行业突发热点（勿用技术文顶早间槽）",
            })
            mp_slots.append({
                "slotId": "evening_tech",
                "slotLabel": "次推 · 技术实操",
                "timeWindow": "20:00 BJT",
                "done": tech_done,
                "doneLabel": "今日 20:00 技术文已发/已推",
                "candidate": tech_pick,
                "emptyHint": "暂无待发技术/工具实测草稿，可从爆款选题库或开源工具线补 1 篇",
            })
            mp_primary = news_pick or tech_pick
            used_slugs = {c["slug"] for c in (news_pick, tech_pick) if c}
            mp_backups = [c for c in (news_cands + tech_cands) if c["slug"] not in used_slugs][:2]
            mix_hint = "工作日双更：早间 08:00–10:00 主发新闻资讯破圈，晚 20:00 补发 1 篇技术类提转发"
            mp_window = "08:00–10:00 新闻 + 20:00 技术（工作日双更）"

        mp_warning = ""
        if target_scheduled_count > mp_quota:
            day_word = "今日" if mp_target_day == "today" else "明日"
            mode_word = "周末单更 1 篇" if mp_is_wknd else "工作日双更 2 篇"
            mp_warning = f"{day_word}（{mp_target_date}）排期超额：同日排期 {target_scheduled_count} 篇，超出{mode_word}上限，请错开排期"
        elif ready_mp_count == 0:
            mp_warning = "当前无已排版或已推草稿箱的待发文章，建议先完成 1 篇新闻资讯排版"

        tomorrow_platforms.append({
            "platform": "wechat_mp",
            "name": mp_meta["shortName"],
            "fullName": "微信公众号（我用AI做事）",
            "color": mp_meta["color"],
            "targetDay": mp_target_day,
            "targetDateBjt": mp_target_date,
            "targetDateLabel": mp_target_label,
            "primaryBadge": mp_primary_badge,
            "dailyQuota": mp_quota,
            "isWeekendTarget": mp_is_wknd,
            "recommendedWindow": mp_window,
            "strategyHint": mix_hint,
            "primary": mp_primary,
            "slots": mp_slots,
            "backups": mp_backups,
            "pendingReadyCount": ready_mp_count,
            "dismissedCount": _dismissed_count("wechat_mp"),
            "warning": mp_warning,
        })

    has_today_rec = any(p.get("targetDay") == "today" for p in tomorrow_platforms)
    has_tomorrow_rec = any(p.get("targetDay") == "tomorrow" for p in tomorrow_platforms)
    if has_today_rec and has_tomorrow_rec:
        plan_title = "🚀 下一步发什么（今日未发优先 / 已发切明日）"
        plan_date_label = f"今日 {today_bjt}（周{_WEEKDAYS_CN[now_bjt.weekday()]}）· 明日 {tomorrow_bjt}（周{_WEEKDAYS_CN[tomorrow_bjt_dt.weekday()]}）"
    elif has_today_rec:
        plan_title = "🚀 今天发什么（按平台推荐）"
        plan_date_label = f"{today_bjt}（北京时间 · 周{_WEEKDAYS_CN[now_bjt.weekday()]}）"
    else:
        plan_title = "🚀 明天发什么（按平台推荐）"
        plan_date_label = f"{tomorrow_bjt}（北京时间 · 周{_WEEKDAYS_CN[tomorrow_bjt_dt.weekday()]}）"

    tomorrow_plan = {
        "sectionTitle": plan_title,
        "dateBjt": today_bjt if has_today_rec and not has_tomorrow_rec else tomorrow_bjt,
        "dateLabel": plan_date_label,
        "platforms": tomorrow_platforms,
    }
    return today_published, tomorrow_plan


def dismiss_recommendation(platform: str, kind: str = "", slug: str = "", title: str = "") -> dict[str, Any]:
    plat = (platform or "").strip()
    s_norm = (slug or "").strip()
    t_norm = (title or "").strip()
    if not plat or (not s_norm and not t_norm):
        raise ValueError("缺少 platform 或 slug/title")

    def _mut(ws_meta: dict[str, Any]) -> int:
        arr = ws_meta.setdefault("dismissedRecommendations", [])
        if not isinstance(arr, list):
            arr = []
            ws_meta["dismissedRecommendations"] = arr
        for item in arr:
            if not isinstance(item, dict):
                continue
            if str(item.get("platform") or "") != plat:
                continue
            if s_norm and str(item.get("slug") or "") == s_norm:
                return len(arr)
            if not s_norm and t_norm and str(item.get("title") or "") == t_norm:
                return len(arr)
        arr.append({
            "platform": plat,
            "kind": (kind or "").strip(),
            "slug": s_norm,
            "title": t_norm,
            "dismissedAt": datetime.now(BJT_TZ).strftime("%Y-%m-%d %H:%M BJT"),
        })
        return len(arr)

    _, total = update_workspace_meta(_mut)
    return {"ok": True, "dismissedTotal": total}


def restore_dismissed_recommendations(platform: str | None = None) -> dict[str, Any]:
    plat = (platform or "").strip()

    def _mut(ws_meta: dict[str, Any]) -> int:
        arr = ws_meta.get("dismissedRecommendations")
        if not isinstance(arr, list):
            ws_meta["dismissedRecommendations"] = []
            return 0
        if not plat:
            removed = len(arr)
            ws_meta["dismissedRecommendations"] = []
            return removed
        kept = [d for d in arr if not (isinstance(d, dict) and str(d.get("platform") or "").strip() == plat)]
        removed = len(arr) - len(kept)
        ws_meta["dismissedRecommendations"] = kept
        return removed

    _, removed = update_workspace_meta(_mut)
    return {"ok": True, "restoredCount": removed}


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
        manual_account = _load_manual_account_unlocked()

    all_items = _collect_unified_items(ws_meta, episodes, articles, live_cache, manual_store)
    all_items, medians = _enrich_and_diagnose(all_items)

    # Platform overview cards (always across all platforms)
    platform_cards: list[dict[str, Any]] = []
    for p in platforms:
        pid = p["id"]
        tot = _summarize_platform_totals(all_items, pid, _merged_account((live_cache.get(pid) or {}).get("account") or {}, manual_account.get(pid)))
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

    # Platform-specific growth insights (live computed from real data)
    growth_stats = _compute_platform_growth_stats(all_items)
    platform_insights = _build_platform_insights(all_items, platforms, active_filter)
    plat_meta_map = {p["id"]: p for p in platforms}

    # Today's topic suggestions (3-4 items: blend real-time hot topics + local ideas routed to best-fit platform)
    top_cat_name = categories[0]["name"] if categories else "开源工具"
    unused_ideas = [i for i in ideas if not i.get("hasEpisode")]
    scored_topics: list[tuple[float, dict[str, Any]]] = []
    for idx, ht in enumerate(_load_realtime_hot_topics(limit=3)):
        ht_title = ht["title"]
        ht_cat = _normalize_category("", ht_title)
        if ht_cat == "其他":
            ht_cat = "深度热点"
        t_plat = "wechat_channels" if (active_filter == "wechat_channels" or (active_filter == "all" and idx % 2 == 0)) else "wechat_mp"
        if active_filter == "douyin":
            t_plat = "douyin"
        pm = plat_meta_map.get(t_plat, {"shortName": t_plat, "color": "#94a3b8"})
        scored_topics.append((
            52.0 - idx * 4.0 + (30.0 if active_filter == t_plat else 0.0),
            {
                "slug": "",
                "title": f"🔥 {ht_title}",
                "category": ht_cat,
                "categoryColor": CATEGORY_COLORS.get(ht_cat, "#f5c518"),
                "targetPlatform": t_plat,
                "targetPlatformName": pm["shortName"],
                "targetPlatformColor": pm["color"],
                "why": ht.get("summary") or "实时热榜高关注事件，适合快速出片抢首波推荐流",
                "evidence": f"实时热点（{ht['sourceCount']} 路信号源）· 对标高播突发模型",
                "priority": "S",
            },
        ))
    for idea in unused_ideas:
        title = idea.get("title") or ""
        cat_name = _normalize_category(idea.get("mainType"), title)
        full_text = f"{title} {idea.get('topic') or ''} {idea.get('logic') or ''}".lower()
        if cat_name == "开源工具" or idea.get("mainType") == "ai_tools":
            t_plat = "douyin"
        elif cat_name in ("深度热点", "工具实测"):
            t_plat = "wechat_mp"
        else:
            t_plat = "wechat_channels"

        sc = 15.0 if idea.get("priority") == "S" else 5.0
        if active_filter != "all" and t_plat == active_filter:
            sc += 40.0
        if t_plat == "douyin":
            dy_hits = [k for k in _DY_PROVEN_KEYWORDS if k in full_text]
            sc += min(24.0, len(dy_hits) * 12.0) + 12.0
            dy_g = growth_stats["douyin"]
            evidence = (
                f"抖音「开源工具」实测千粉 {dy_g['toolFpk']}（贡献 {dy_g['toolFolShare']}% 涨粉）"
                if dy_g.get("toolFpk") is not None
                else "抖音开源工具类目转化效率最高"
            )
        elif t_plat == "wechat_mp":
            if _MP_VIRAL_CRISIS_RE.search(title) or any(k in full_text for k in _MP_CRISIS_KEYWORDS):
                sc += 22.0
            if any(k in full_text for k in _MP_BIGTECH_ENTITIES):
                sc += 12.0
            mp_g = growth_stats["wechat_mp"]
            evidence = (
                f"公众号深度热点中位 {int(mp_g['deepMedViews'])} 读，工具类转发率 {mp_g['toolsShareRate']}%"
                if mp_g.get("deepMedViews") is not None and mp_g.get("toolsShareRate") is not None
                else "契合公众号 75% 深度热点 + 25% 工具实测策略"
            )
        else:
            if any(k in full_text for k in _WX_SCENE_KEYWORDS):
                sc += 20.0
            if any(k in full_text for k in _WX_BREAK_KEYWORDS):
                sc += 16.0
            wx_g = growth_stats["wechat_channels"]
            evidence = (
                f"视频号具象提问/权威突发表现突出（最高 {wx_g['topViews']:,} 播）"
                if wx_g.get("topViews") is not None
                else "视频号具象提问与权威突发完播/转发更优"
            )
        pm = plat_meta_map.get(t_plat, {"shortName": t_plat, "color": "#94a3b8"})
        scored_topics.append((
            sc,
            {
                "slug": idea.get("slug") or "",
                "title": title,
                "category": cat_name,
                "categoryColor": CATEGORY_COLORS.get(cat_name, "#94a3b8"),
                "targetPlatform": t_plat,
                "targetPlatformName": pm["shortName"],
                "targetPlatformColor": pm["color"],
                "why": (idea.get("logic") or idea.get("topic") or "贴合该平台实测高增长模型，适合快速制作验证")[:80],
                "evidence": evidence,
                "priority": idea.get("priority") or "S",
            },
        ))
    scored_topics.sort(key=lambda x: x[0], reverse=True)
    topic_suggestions: list[dict[str, Any]] = [item for _, item in scored_topics[:4]]
    if not topic_suggestions:
        fb_plat = active_filter if active_filter != "all" else "douyin"
        pm = plat_meta_map.get(fb_plat, {"shortName": "抖音", "color": "#5ac8fa"})
        topic_suggestions.append({
            "slug": "",
            "title": f"围绕「{top_cat_name}」延展一期 50 秒强结果对比视频",
            "category": top_cat_name,
            "categoryColor": CATEGORY_COLORS.get(top_cat_name, "#94a3b8"),
            "targetPlatform": fb_plat,
            "targetPlatformName": pm["shortName"],
            "targetPlatformColor": pm["color"],
            "why": "当前选题库待做条目已清空，建议从表现最好的分类继续复利。",
            "evidence": f"「{top_cat_name}」当前排名分类效率第一",
            "priority": "S",
        })

    # Actionable alerts (max 5, prioritized by highest-leverage bottleneck)
    alerts: list[dict[str, Any]] = []
    high_bounce = sorted(
        [x for x in scoped_items if x.get("twoSecBounce") is not None and float(x["twoSecBounce"]) > 30],
        key=lambda x: float(x.get("views") or 0),
        reverse=True,
    )
    if high_bounce:
        hb = high_bounce[0]
        med_b = _median_or_none([x.get("twoSecBounce") for x in scoped_items])
        alerts.append({
            "level": "err",
            "title": f"{len(high_bounce)} 条作品 2 秒跳出率超 30% 红线" + (f"（中位 {med_b}%）" if med_b is not None else ""),
            "detail": f"例如《{hb['title'][:22]}》播放 {hb.get('views') or 0}、2 秒跳出 {hb['twoSecBounce']}%，下期前 2 秒直接出结果画面压跳出。",
            "itemId": hb["id"],
            "platform": hb["platform"],
        })

    zero_comment_high = sorted(
        [
            x for x in scoped_items
            if x.get("comments") == 0 and ((x.get("likes") or 0) >= 5 or (x.get("collects") or 0) >= 3)
        ],
        key=lambda x: int(x.get("collects") or 0) * 2 + int(x.get("likes") or 0),
        reverse=True,
    )
    if zero_comment_high:
        top_z = zero_comment_high[0]
        alerts.append({
            "level": "warn",
            "title": f"{len(zero_comment_high)} 条高藏/高赞作品目前 0 评论",
            "detail": f"最高潜《{top_z['title'][:22]}》（赞 {top_z.get('likes') or 0} / 藏 {top_z.get('collects') or 0}），立即补置顶二选一首评撬动二次推流。",
            "itemId": top_z["id"],
            "platform": top_z["platform"],
        })

    for card in platform_cards:
        if active_filter != "all" and card["id"] != active_filter:
            continue
        st = card["sync"]
        if st.get("status") in ("auth_required", "not_installed", "error", "limited"):
            alerts.append({
                "level": "warn" if st.get("status") == "limited" else "err",
                "title": f"{card['name']}同步提醒",
                "detail": st.get("message") or "请检查平台授权或连接配置",
                "platform": card["id"],
            })
        elif card["id"] == "wechat_channels" and st.get("status") == "local_only":
            alerts.append({
                "level": "warn",
                "title": "微信视频号当前为仅本地数据",
                "detail": "建议点击「导入/录入快照」粘贴视频号助手最新播放、完播与转发，保持推荐模型准确。",
                "platform": "wechat_channels",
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

    from services.scoring import attach_candidate_score_card, score_topic_suggestion
    for plat_plan in tomorrow_plan.get("platforms") or []:
        pid = str(plat_plan.get("platform") or "")
        attach_candidate_score_card(plat_plan.get("primary"), pid)
        for sl in plat_plan.get("slots") or []:
            if isinstance(sl, dict):
                attach_candidate_score_card(sl.get("candidate"), pid)
        for bk in plat_plan.get("backups") or []:
            attach_candidate_score_card(bk, pid)

    for ts_item in topic_suggestions:
        ts_item["scoreCard"] = score_topic_suggestion(ts_item)
    topic_suggestions.sort(key=lambda x: (x.get("scoreCard") or {}).get("total", 0), reverse=True)

    return {
        "generatedAt": _now_str(),
        "activePlatform": active_filter,
        "snapshotDates": snap_dates[-30:],
        "latestSnapshotDate": snap_dates[-1] if snap_dates else "",
        "prevSnapshotDate": snap_dates[-2] if len(snap_dates) >= 2 else "",
        "platforms": platform_cards,
        "platformInsights": platform_insights,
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

