"""参考视频（抖音下载 + 本地上传）存储、Cookie 配置与逐帧拆解数据服务。"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
from pathlib import Path
from typing import Any

from routes.common import OUT_DIR, ROOT_DIR, Y2D_PYTHON
from services import events as ev
from services.douyin_parser import test_cookie_validity, validate_cookie_format
from services.tasks import TaskRecord, find_running_task, start_task

REFERENCES_DIR = OUT_DIR / "_references"
COOKIE_CONFIG_PATH = ROOT_DIR / "config" / "douyin_ref_cookie.json"
LEGACY_DOUYIN_SETTINGS = Path("/Users/USER/Desktop/GitHub仓库/douyin/douyin/config/settings.json")
ANALYZE_SCRIPT = ROOT_DIR / "scripts" / "analyze_reference.py"
QR_LOGIN_SCRIPT = ROOT_DIR / "scripts" / "douyin_qr_login.py"

REF_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{2,80}$")


def _read_json(path: Path, default: Any = None) -> Any:
    try:
        if not path.is_file():
            return default
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def is_valid_ref_id(ref_id: str) -> bool:
    return bool(REF_ID_RE.fullmatch(ref_id or ""))


def get_ref_dir(ref_id: str) -> Path:
    if not is_valid_ref_id(ref_id):
        raise ValueError(f"非法的参考视频 ID: {ref_id}")
    return REFERENCES_DIR / ref_id


# ---------- Cookie 管理（不向前端返回明文 Cookie） ----------

def load_cookie_config() -> dict[str, Any]:
    data = _read_json(COOKIE_CONFIG_PATH, {})
    if not isinstance(data, dict):
        data = {}
    return {
        "cookie": str(data.get("cookie") or "").strip(),
        "userAgent": str(data.get("userAgent") or "").strip(),
        "updatedAt": int(data.get("updatedAt") or 0),
        "source": str(data.get("source") or ""),
    }


def save_cookie_config(cookie: str, user_agent: str = "", source: str = "manual") -> dict[str, Any]:
    cleaned = (cookie or "").strip()
    ua = (user_agent or "").strip()
    now_ms = int(time.time() * 1000)
    payload = {
        "cookie": cleaned,
        "userAgent": ua,
        "updatedAt": now_ms,
        "source": source,
    }
    _write_json(COOKIE_CONFIG_PATH, payload)
    try:
        COOKIE_CONFIG_PATH.chmod(0o600)
    except OSError:
        pass
    return get_cookie_status(verify=False)


def _safe_is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def import_legacy_cookie() -> dict[str, Any]:
    if not _safe_is_file(LEGACY_DOUYIN_SETTINGS):
        raise FileNotFoundError(f"未找到或无权访问旧项目配置文件：{LEGACY_DOUYIN_SETTINGS}")
    data = _read_json(LEGACY_DOUYIN_SETTINGS, {})
    if not isinstance(data, dict):
        raise ValueError("旧项目配置文件格式无效")
    cookie = str(data.get("cookie") or "").strip()
    ua = str(data.get("userAgent") or data.get("user_agent") or "").strip()
    if not cookie:
        raise ValueError("旧项目配置中未填写 Cookie")
    return save_cookie_config(cookie, ua, source="legacy_douyin_repo")


def get_cookie_status(*, verify: bool = False) -> dict[str, Any]:
    cfg = load_cookie_config()
    cookie = cfg["cookie"]
    fmt_ok, flags = validate_cookie_format(cookie)
    legacy_available = False
    if _safe_is_file(LEGACY_DOUYIN_SETTINGS):
        legacy_data = _read_json(LEGACY_DOUYIN_SETTINGS, {})
        legacy_available = bool(isinstance(legacy_data, dict) and str(legacy_data.get("cookie") or "").strip())

    result: dict[str, Any] = {
        "configured": bool(cookie),
        "formatValid": fmt_ok,
        "hasSessionId": flags["hasSessionId"],
        "hasTtwid": flags["hasTtwid"],
        "cookieLength": len(cookie),
        "hasUserAgent": bool(cfg["userAgent"]),
        "updatedAt": cfg["updatedAt"],
        "source": cfg["source"],
        "legacyAvailable": legacy_available,
        "qrLoginReady": QR_LOGIN_SCRIPT.is_file(),
    }
    if verify:
        if not cookie:
            result["liveValid"] = False
            result["liveMessage"] = "尚未配置 Cookie"
        else:
            ok, msg = test_cookie_validity(cookie)
            result["liveValid"] = ok
            result["liveMessage"] = msg
    return result


# ---------- 参考视频列表 / 详情 / 拆解笔记 ----------

def _media_url(ref_id: str, rel: str, mtime: int = 0) -> str:
    base = f"/media/references/{urllib.parse.quote(ref_id)}/{urllib.parse.quote(rel, safe='/')}"
    return f"{base}?v={mtime}" if mtime else base


def _default_breakdown() -> dict[str, Any]:
    return {
        "summary": "",
        "hookNote": "",
        "pacingNote": "",
        "shots": [],
        "updatedAt": 0,
    }


def _build_summary(ref_dir: Path) -> dict[str, Any] | None:
    if not ref_dir.is_dir():
        return None
    ref_id = ref_dir.name
    meta = _read_json(ref_dir / "meta.json", {}) or {}
    analysis = _read_json(ref_dir / "analysis.json", {}) or {}
    breakdown = _read_json(ref_dir / "breakdown.json", {}) or {}

    video_path = ref_dir / "video.mp4"
    cover_path = ref_dir / "cover.jpg"
    video_mtime = int(video_path.stat().st_mtime) if video_path.is_file() else 0
    cover_mtime = int(cover_path.stat().st_mtime) if cover_path.is_file() else 0

    probe = analysis.get("probe") if isinstance(analysis.get("probe"), dict) else {}
    cuts = analysis.get("cuts") if isinstance(analysis.get("cuts"), list) else []
    frames = analysis.get("frames") if isinstance(analysis.get("frames"), list) else []
    shots = breakdown.get("shots") if isinstance(breakdown.get("shots"), list) else []

    return {
        "id": ref_id,
        "title": str(meta.get("title") or ref_id),
        "desc": str(meta.get("desc") or ""),
        "source": str(meta.get("source") or "upload"),
        "sourceUrl": str(meta.get("sourceUrl") or ""),
        "awemeId": str(meta.get("awemeId") or ""),
        "authorNickname": str(meta.get("authorNickname") or ""),
        "musicTitle": str(meta.get("musicTitle") or ""),
        "hashtags": meta.get("hashtags") if isinstance(meta.get("hashtags"), list) else [],
        "stats": meta.get("stats") if isinstance(meta.get("stats"), dict) else {},
        "durationSec": float(probe.get("durationSec") or meta.get("durationSec") or 0.0),
        "fps": float(probe.get("fps") or meta.get("fps") or 30.0),
        "width": int(probe.get("width") or meta.get("width") or 0),
        "height": int(probe.get("height") or meta.get("height") or 0),
        "frameCount": int(probe.get("frameCount") or meta.get("frameCount") or 0),
        "sizeBytes": video_path.stat().st_size if video_path.is_file() else 0,
        "hasVideo": video_path.is_file(),
        "videoUrl": _media_url(ref_id, "video.mp4", video_mtime) if video_path.is_file() else None,
        "coverUrl": _media_url(ref_id, "cover.jpg", cover_mtime) if cover_path.is_file() else None,
        "cutsCount": len(cuts),
        "framesCount": len(frames),
        "shotsCount": len(shots),
        "sceneThreshold": float(analysis.get("sceneThreshold") or meta.get("sceneThreshold") or 0.3),
        "sampleFps": float(analysis.get("sampleFps") or meta.get("sampleFps") or 1.0),
        "createdAt": int(meta.get("createdAt") or (video_mtime * 1000 if video_mtime else 0)),
        "analyzedAt": int(analysis.get("analyzedAt") or 0),
    }


def list_references() -> list[dict[str, Any]]:
    if not REFERENCES_DIR.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for child in REFERENCES_DIR.iterdir():
        if not child.is_dir() or child.name.startswith("."):
            continue
        summary = _build_summary(child)
        if summary:
            items.append(summary)
    items.sort(key=lambda x: (x.get("createdAt") or 0, x.get("id") or ""), reverse=True)
    return items


def get_reference_detail(ref_id: str) -> dict[str, Any] | None:
    ref_dir = get_ref_dir(ref_id)
    summary = _build_summary(ref_dir)
    if not summary:
        return None
    analysis = _read_json(ref_dir / "analysis.json", {}) or {}
    breakdown = _read_json(ref_dir / "breakdown.json", None) or _default_breakdown()
    analyzed_ver = int(analysis.get("analyzedAt") or 0)

    def _attach_urls(items: Any) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if not isinstance(items, list):
            return out
        for it in items:
            if not isinstance(it, dict):
                continue
            rel = str(it.get("file") or "")
            out.append({
                **it,
                "url": _media_url(ref_id, rel, analyzed_ver) if rel else None,
            })
        return out

    return {
        "summary": summary,
        "probe": analysis.get("probe") if isinstance(analysis.get("probe"), dict) else {},
        "cuts": _attach_urls(analysis.get("cuts")),
        "frames": _attach_urls(analysis.get("frames")),
        "breakdown": {
            **_default_breakdown(),
            **(breakdown if isinstance(breakdown, dict) else {}),
        },
        "dirPath": str(ref_dir),
    }


def save_breakdown(ref_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    ref_dir = get_ref_dir(ref_id)
    if not ref_dir.is_dir():
        raise FileNotFoundError(f"找不到参考视频 {ref_id}")
    shots_in = payload.get("shots")
    shots: list[dict[str, Any]] = []
    if isinstance(shots_in, list):
        for idx, s in enumerate(shots_in):
            if not isinstance(s, dict):
                continue
            shots.append({
                "id": str(s.get("id") or f"shot_{idx + 1}"),
                "startSec": round(float(s.get("startSec") or 0.0), 3),
                "endSec": round(float(s.get("endSec") or 0.0), 3) if s.get("endSec") not in (None, "") else None,
                "frame": int(s.get("frame") or 0),
                "shotType": str(s.get("shotType") or "").strip(),
                "visual": str(s.get("visual") or "").strip(),
                "camera": str(s.get("camera") or "").strip(),
                "text": str(s.get("text") or "").strip(),
                "audio": str(s.get("audio") or "").strip(),
                "note": str(s.get("note") or "").strip(),
            })
    shots.sort(key=lambda x: x["startSec"])
    data = {
        "summary": str(payload.get("summary") or "").strip(),
        "hookNote": str(payload.get("hookNote") or "").strip(),
        "pacingNote": str(payload.get("pacingNote") or "").strip(),
        "shots": shots,
        "updatedAt": int(time.time() * 1000),
    }
    _write_json(ref_dir / "breakdown.json", data)
    ev.emit("reference.updated", {"id": ref_id})
    return data


def delete_reference(ref_id: str) -> bool:
    ref_dir = get_ref_dir(ref_id)
    if not ref_dir.is_dir():
        return False
    shutil.rmtree(ref_dir)
    ev.emit("reference.updated", {"id": ref_id, "deleted": True})
    return True


def create_uploaded_reference(filename: str) -> tuple[str, Path]:
    stem = Path(filename or "video").stem
    slug_part = re.sub(r"[^a-zA-Z0-9_-]+", "_", stem).strip("_")[:24] or "local"
    ref_id = f"local_{int(time.time())}_{slug_part}"
    ref_dir = get_ref_dir(ref_id)
    ref_dir.mkdir(parents=True, exist_ok=True)
    _write_json(
        ref_dir / "meta.json",
        {
            "id": ref_id,
            "title": stem[:80] or ref_id,
            "desc": "",
            "source": "upload",
            "sourceUrl": "",
            "createdAt": int(time.time() * 1000),
        },
    )
    return ref_id, ref_dir / "video.mp4"


# ---------- 后台任务启动 ----------

def is_wechat_channels_url(raw_input: str) -> bool:
    return bool(re.search(r"/sph(?:/|\?)", raw_input or "", re.I))


def launch_douyin_download_task(
    url_or_text: str,
    *,
    scene_threshold: float = 0.3,
    sample_fps: float = 1.0,
) -> TaskRecord:
    is_wx = is_wechat_channels_url(url_or_text)
    cmd = [
        Y2D_PYTHON,
        str(ANALYZE_SCRIPT),
        "download",
        "--input",
        url_or_text,
        "--scene-threshold",
        str(scene_threshold),
        "--sample-fps",
        str(sample_fps),
    ]

    def _on_done(rec: TaskRecord) -> None:
        ev.emit("reference.updated", {"taskId": rec.id, "status": rec.status})

    return start_task(
        kind="ref-download",
        slug="reference",
        label="下载微信视频号参考视频并逐帧切镜" if is_wx else "下载抖音参考视频并逐帧切镜",
        cmd=cmd,
        on_complete=_on_done,
    )


def launch_analyze_task(
    ref_id: str,
    *,
    scene_threshold: float = 0.3,
    sample_fps: float = 1.0,
) -> TaskRecord:
    ref_dir = get_ref_dir(ref_id)
    if not (ref_dir / "video.mp4").is_file():
        raise FileNotFoundError(f"参考视频文件不存在: {ref_id}")
    cmd = [
        Y2D_PYTHON,
        str(ANALYZE_SCRIPT),
        "analyze",
        "--ref-id",
        ref_id,
        "--scene-threshold",
        str(scene_threshold),
        "--sample-fps",
        str(sample_fps),
    ]

    def _on_done(rec: TaskRecord) -> None:
        ev.emit("reference.updated", {"id": ref_id, "taskId": rec.id, "status": rec.status})

    return start_task(
        kind="ref-analyze",
        slug=ref_id,
        label=f"逐帧切镜分析 · {ref_id}",
        cmd=cmd,
        on_complete=_on_done,
    )


def launch_cookie_login_task(timeout_sec: int = 180) -> TaskRecord:
    if not QR_LOGIN_SCRIPT.is_file():
        raise FileNotFoundError(f"尚未创建本机扫码脚本：{QR_LOGIN_SCRIPT}")
    running = find_running_task("ref-cookie-login")
    if running:
        raise RuntimeError("已有抖音扫码登录窗口正在运行，请先完成扫码或取消当前任务")
    cmd = [
        Y2D_PYTHON,
        str(QR_LOGIN_SCRIPT),
        "--timeout",
        str(max(30, min(600, int(timeout_sec)))),
    ]

    def _on_done(rec: TaskRecord) -> None:
        ev.emit("reference.updated", {"cookieLogin": True, "taskId": rec.id, "status": rec.status})

    return start_task(
        kind="ref-cookie-login",
        slug="douyin-cookie",
        label="抖音扫码自动获取 Cookie",
        cmd=cmd,
        on_complete=_on_done,
    )


# ---------- 微信视频号 (wx-downloader) 登录态检测与扫码登录 ----------

def resolve_wx_downloader() -> str | None:
    env_bin = os.environ.get("WX_DOWNLOADER_BIN", "").strip()
    candidates = [
        env_bin,
        str(Path.home() / ".local" / "bin" / "wx-downloader"),
        "/opt/homebrew/bin/wx-downloader",
        "/usr/local/bin/wx-downloader",
        "/opt/homebrew/Frameworks/Python.framework/Versions/3.13/bin/wx-downloader",
        shutil.which("wx-downloader") or "",
    ]
    for cand in candidates:
        if cand and Path(cand).is_file():
            return cand
    return None


def get_wx_downloader_status() -> dict[str, Any]:
    wx_bin = resolve_wx_downloader()
    if not wx_bin:
        return {
            "installed": False,
            "cliPath": None,
            "loggedIn": False,
            "statusText": "未安装 wx-downloader（终端执行 uv tool install wx-downloader）",
            "rawOutput": "",
        }
    env = os.environ.copy()
    extra_path = f"{Path.home() / '.local' / 'bin'}:/opt/homebrew/bin:/usr/local/bin"
    env["PATH"] = f"{extra_path}:{env.get('PATH', '')}"
    try:
        proc = subprocess.run(
            [wx_bin, "status"],
            capture_output=True,
            text=True,
            timeout=8,
            env=env,
        )
        raw = "\n".join(s for s in ((proc.stdout or "").strip(), (proc.stderr or "").strip()) if s).strip()
        low = raw.lower()
        has_negative = any(
            k in low
            for k in (
                "未登录",
                "未找到凭据",
                "未保存",
                "不存在",
                "需要登录",
                "未授权",
                "已过期",
                "无效",
                "无凭据",
                "暂无",
                "missing",
                "not logged",
                "expired",
                "logged_in: false",
                "\"logged_in\": false",
            )
        )
        has_positive = any(
            k in low
            for k in (
                "已登录",
                "已保存凭据",
                "已保存登录",
                "登录有效",
                "有效",
                "logged in",
                "authenticated",
                "logged_in: true",
                "\"logged_in\": true",
            )
        )
        logged_in = proc.returncode == 0 and has_positive and not has_negative
        first_line = next((ln.strip() for ln in raw.splitlines() if ln.strip()), "")
        status_text = first_line[:120] if first_line else ("微信视频号已登录" if logged_in else "微信视频号未登录")
        return {
            "installed": True,
            "cliPath": wx_bin,
            "loggedIn": logged_in,
            "statusText": status_text,
            "rawOutput": raw[:1000],
        }
    except Exception as exc:
        return {
            "installed": True,
            "cliPath": wx_bin,
            "loggedIn": False,
            "statusText": f"检测失败: {exc}",
            "rawOutput": "",
        }


def launch_wx_downloader_login_task() -> TaskRecord:
    wx_bin = resolve_wx_downloader()
    if not wx_bin:
        raise FileNotFoundError("未安装 wx-downloader，请先在终端执行 `uv tool install wx-downloader`")
    if find_running_task("wx-login"):
        raise RuntimeError("已有视频号扫码登录窗口正在运行，请先完成扫码或取消当前任务")

    def _on_done(rec: TaskRecord) -> None:
        ev.emit("reference.updated", {"taskId": rec.id, "status": rec.status, "wxLogin": True})

    return start_task(
        kind="wx-login",
        slug="wx-downloader",
        label="微信视频号 (元宝) 扫码登录",
        cmd=[wx_bin, "login"],
        on_complete=_on_done,
    )
