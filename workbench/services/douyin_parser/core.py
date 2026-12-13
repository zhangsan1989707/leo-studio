"""内置精简抖音单作品解析与下载核心（基于本机 Node.js 签名 + requests）。"""

from __future__ import annotations

import os
import random
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote, unquote, urlparse

import requests

PARSER_DIR = Path(__file__).resolve().parent
SIGNER_JS = PARSER_DIR / "signer.mjs"

DOUYIN_BASE = "https://www.douyin.com"
AWEME_DETAIL_URI = "/aweme/v1/web/aweme/detail/"
CHECK_LOGIN_URL = "https://sso.douyin.com/check_login/"

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/132.0.0.0 Safari/537.36"
)

BASE_PARAMS = {
    "device_platform": "webapp",
    "aid": "6383",
    "channel": "channel_pc_web",
}

DEFAULT_HEADERS = {
    "accept": "application/json, text/plain, */*",
    "accept-language": "zh-CN,zh;q=0.9",
    "priority": "u=1, i",
    "sec-ch-ua": '"Not A(Brand";v="8", "Chromium";v="132", "Google Chrome";v="132"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
    "User-Agent": DEFAULT_UA,
    "referer": f"{DOUYIN_BASE}/",
}

MS_TOKEN_CHARS = "ABCDEFGHIGKLMNOPQRSTUVWXYZabcdefghigklmnopqrstuvwxyz0123456789="
VIDEO_MAX_TYPE = 66
VIDEO_SPECIAL_TYPES = {69, 107}
IMAGE_TYPE = 68
LIVE_TYPE = 101


class DouyinParserError(RuntimeError):
    """抖音解析基础异常。"""


class CookieExpiredError(DouyinParserError):
    """Cookie 无效或已过期。"""


class VerifyCheckError(DouyinParserError):
    """触发抖音人机验证码。"""


def _resolve_node_bin() -> str:
    for cand in (
        os.environ.get("NODE_BIN"),
        "/opt/homebrew/bin/node",
        "/usr/local/bin/node",
        shutil.which("node"),
    ):
        if cand and Path(cand).exists():
            return str(cand)
    raise DouyinParserError("未找到本机 node 可执行文件，无法生成抖音签名")


def cookies_str_to_dict(cookie_str: str) -> dict[str, str]:
    if not cookie_str or not cookie_str.strip():
        return {}
    result: dict[str, str] = {}
    for part in cookie_str.strip().replace("; ", ";").split(";"):
        part = part.strip()
        if not part or part == "douyin.com" or "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip()
        v = v.strip().rstrip(";")
        if k and v:
            result[k] = v
    return result


def validate_cookie_format(cookie_str: str) -> tuple[bool, dict[str, bool]]:
    lower = (cookie_str or "").lower()
    has_session = "sessionid" in lower
    has_ttwid = "ttwid" in lower
    has_kv = "=" in (cookie_str or "")
    ok = bool((cookie_str or "").strip() and has_kv and (has_session or has_ttwid))
    return ok, {"hasSessionId": has_session, "hasTtwid": has_ttwid}


def test_cookie_validity(cookie_str: str, timeout: int = 10) -> tuple[bool, str]:
    ok, _ = validate_cookie_format(cookie_str)
    if not ok:
        return False, "Cookie 缺少必要字段（需包含 sessionid 或 ttwid）"
    cookie_dict = cookies_str_to_dict(cookie_str)
    try:
        resp = requests.get(
            CHECK_LOGIN_URL,
            cookies=cookie_dict,
            headers={"User-Agent": DEFAULT_UA, "referer": f"{DOUYIN_BASE}/"},
            timeout=timeout,
        )
        if resp.status_code != 200:
            return False, f"校验接口返回 HTTP {resp.status_code}"
        data = resp.json()
        if data.get("has_login") is True:
            return True, "Cookie 有效（已登录状态）"
        return False, "Cookie 未处于登录态，建议重新从浏览器复制"
    except Exception as exc:
        return False, f"联网校验失败: {exc}"


def _has_verify_check(obj: Any) -> bool:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "verify_check" or v == "verify_check" or _has_verify_check(v):
                return True
    elif isinstance(obj, list):
        return any(_has_verify_check(item) for item in obj)
    elif isinstance(obj, str):
        return obj == "verify_check"
    return False


def sanitize_title(text: str | None, max_len: int = 80) -> str:
    if not text or not isinstance(text, str):
        return "无标题"
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return "无标题"
    return cleaned[:max_len]


def extract_url_from_text(text: str) -> str:
    """从整段抖音分享文案中提取干净 URL 或数字 ID。"""
    raw = (text or "").strip()
    if not raw:
        return ""
    m_short = re.search(r"https?://v\.douyin\.com/[A-Za-z0-9]+/?", raw)
    if m_short:
        return m_short.group(0)
    m_any = re.search(r"https?://\S+", raw)
    if m_any:
        return m_any.group(0).rstrip(".,，。!！)）]】")
    return raw


def resolve_aweme_id(raw_input: str, timeout: int = 12) -> tuple[str, str]:
    """解析输入（分享文案/短链/作品页URL/数字ID），返回 (aweme_id, resolved_url)。"""
    extracted = extract_url_from_text(raw_input)
    if not extracted:
        raise DouyinParserError("请输入抖音分享链接、分享文案或作品 ID")
    if extracted.isdigit():
        return extracted, f"{DOUYIN_BASE}/video/{extracted}"

    parsed = urlparse(extracted)
    host = (parsed.hostname or "").lower()
    if not host:
        raise DouyinParserError(f"无法识别的链接格式：{extracted}")

    final_url = extracted
    if host in ("v.douyin.com", "www.iesdouyin.com", "iesdouyin.com") or "v.douyin.com" in host:
        try:
            r = requests.get(
                extracted,
                headers={"User-Agent": DEFAULT_UA},
                allow_redirects=True,
                timeout=timeout,
                stream=True,
            )
            final_url = r.url or extracted
            r.close()
        except Exception as exc:
            raise DouyinParserError(f"短链跳转解析失败: {exc}") from exc

    p_final = urlparse(final_url)
    path_parts = [seg for seg in unquote(p_final.path).strip("/").split("/") if seg]
    for idx, seg in enumerate(path_parts):
        if seg in ("video", "note", "slides") and idx + 1 < len(path_parts) and path_parts[idx + 1].isdigit():
            aid = path_parts[idx + 1]
            return aid, f"{DOUYIN_BASE}/video/{aid}"

    m_modal = re.search(r"modal_id=(\d{15,22})", final_url)
    if m_modal:
        aid = m_modal.group(1)
        return aid, f"{DOUYIN_BASE}/video/{aid}"

    for seg in reversed(path_parts):
        if seg.isdigit() and len(seg) >= 15:
            return seg, f"{DOUYIN_BASE}/video/{seg}"

    raise DouyinParserError(f"未能从链接中提取到作品 ID：{final_url}")


def sign_a_bogus(params: dict[str, Any], user_agent: str, method: str = "sign_datail") -> str:
    query = "&".join(f"{k}={quote(str(v))}" for k, v in params.items())
    node_bin = _resolve_node_bin()
    proc = subprocess.run(
        [node_bin, str(SIGNER_JS), method, query, user_agent],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        err = (proc.stderr or "").strip() or f"exit={proc.returncode}"
        raise DouyinParserError(f"生成抖音 a_bogus 签名失败: {err}")
    return proc.stdout.strip()


def _build_headers(user_agent: str = "") -> tuple[dict[str, str], dict[str, str]]:
    headers = DEFAULT_HEADERS.copy()
    extra_params: dict[str, str] = {}
    if user_agent and " Chrome/" in user_agent:
        try:
            ver = user_agent.split(" Chrome/")[1].split(" ")[0]
            major = ver.split(".")[0]
            headers["User-Agent"] = user_agent
            headers["sec-ch-ua"] = (
                f'"Chromium";v="{major}", "Not(A:Brand";v="24", "Google Chrome";v="{major}"'
            )
            extra_params["browser_version"] = ver
            extra_params["engine_version"] = ver
        except Exception:
            headers["User-Agent"] = user_agent
    elif user_agent:
        headers["User-Agent"] = user_agent
    return headers, extra_params


def fetch_aweme_detail(
    aweme_id: str,
    *,
    cookie: str = "",
    user_agent: str = "",
    timeout: int = 20,
) -> dict[str, Any]:
    """调用抖音网页端作品详情接口并返回标准化元数据与无水印下载地址。"""
    cookie_dict = cookies_str_to_dict(cookie)
    headers, extra_params = _build_headers(user_agent)

    params: dict[str, Any] = {"aweme_id": aweme_id}
    params.update(BASE_PARAMS)
    params.update(extra_params)

    ms_token = cookie_dict.get("msToken") or "".join(random.choice(MS_TOKEN_CHARS) for _ in range(120))
    params["msToken"] = ms_token
    params["a_bogus"] = sign_a_bogus(params, headers["User-Agent"], method="sign_datail")

    url = f"{DOUYIN_BASE}{AWEME_DETAIL_URI}"
    try:
        resp = requests.get(
            url,
            params=params,
            headers=headers,
            cookies=cookie_dict,
            timeout=(10, timeout),
        )
    except Exception as exc:
        raise DouyinParserError(f"请求抖音详情接口失败: {exc}") from exc

    if resp.status_code != 200:
        raise DouyinParserError(f"抖音接口返回异常 HTTP {resp.status_code}")

    if not resp.text.strip():
        raise CookieExpiredError("抖音返回空响应，Cookie 可能已失效或未配置，请更新 Cookie 后重试")

    try:
        payload = resp.json()
    except Exception as exc:
        raise DouyinParserError(f"抖音响应 JSON 解析失败: {exc}") from exc

    if _has_verify_check(payload):
        raise VerifyCheckError("触发抖音人机验证，请先在浏览器打开抖音完成滑块验证并刷新 Cookie")

    if payload.get("status_code", 0) != 0:
        msg = payload.get("status_msg") or f"status_code={payload.get('status_code')}"
        raise DouyinParserError(f"抖音接口返回错误: {msg}")

    detail = payload.get("aweme_detail") or {}
    if not detail:
        raise CookieExpiredError("未获取到作品详情，作品可能已删除或当前 Cookie 已失效")

    return parse_aweme_detail(detail)


def parse_aweme_detail(item: dict[str, Any]) -> dict[str, Any]:
    """从原始 aweme_detail 提取无水印视频直链、封面、BGM、作者及互动数据。"""
    aweme_type = item.get("aweme_type", item.get("awemeType", 4))
    video_info = item.get("video") or {}

    if aweme_type == LIVE_TYPE:
        raise DouyinParserError("暂不支持直播间链接，请提供短视频作品链接")
    if aweme_type == IMAGE_TYPE:
        raise DouyinParserError("该链接为图文作品，逐帧分析仅支持短视频作品")
    if not (aweme_type <= VIDEO_MAX_TYPE or aweme_type in VIDEO_SPECIAL_TYPES):
        raise DouyinParserError(f"暂不支持的作品类型（aweme_type={aweme_type}）")

    download_urls: list[str] = []
    play_addr = video_info.get("play_addr") or {}
    if isinstance(play_addr.get("url_list"), list) and play_addr["url_list"]:
        download_urls.extend([u for u in reversed(play_addr["url_list"]) if isinstance(u, str) and u.startswith("http")])

    dl_obj = item.get("download") or {}
    dl_list = dl_obj.get("urlList") or dl_obj.get("url_list") or []
    for u in reversed(dl_list):
        if isinstance(u, str) and u.startswith("http"):
            clean_u = u.replace("watermark=1", "watermark=0")
            if clean_u not in download_urls:
                download_urls.append(clean_u)

    if not download_urls:
        raise DouyinParserError("作品详情中未找到可用的视频直链")

    cover_url = ""
    cover_obj = video_info.get("cover") or video_info.get("origin_cover") or {}
    if isinstance(cover_obj, dict) and cover_obj.get("url_list"):
        cover_url = cover_obj["url_list"][-1]
    elif video_info.get("dynamicCover"):
        dc = str(video_info["dynamicCover"])
        cover_url = dc if dc.startswith("http") else f"https:{dc}"

    author = item.get("author") or item.get("authorInfo") or {}
    music = item.get("music") or {}
    stats = item.get("statistics") or item.get("stats") or {}
    text_extra = item.get("text_extra") or item.get("textExtra") or []
    hashtags = [
        str(t.get("hashtag_name") or t.get("hashtagName") or "").strip()
        for t in text_extra
        if isinstance(t, dict) and (t.get("hashtag_name") or t.get("hashtagName"))
    ]

    duration_ms = int(item.get("duration") or video_info.get("duration") or 0)
    play_url = music.get("play_url") or music.get("playUrl") or {}
    music_url = play_url.get("uri") if isinstance(play_url, dict) else ""

    return {
        "awemeId": str(item.get("aweme_id") or item.get("awemeId") or ""),
        "title": sanitize_title(item.get("desc")),
        "desc": str(item.get("desc") or "").strip(),
        "createTime": int(item.get("create_time") or item.get("createTime") or 0),
        "durationMs": duration_ms,
        "durationSec": round(duration_ms / 1000.0, 3) if duration_ms else 0.0,
        "downloadUrls": download_urls,
        "downloadUrl": download_urls[0],
        "coverUrl": cover_url,
        "authorNickname": str(author.get("nickname") or ""),
        "authorUid": str(author.get("sec_uid") or author.get("secUid") or ""),
        "authorUniqueId": str(author.get("unique_id") or author.get("uniqueId") or ""),
        "musicTitle": sanitize_title(music.get("title"), max_len=60) if music.get("title") else "",
        "musicUrl": str(music_url or ""),
        "hashtags": hashtags,
        "stats": {
            "diggCount": int(stats.get("digg_count") or stats.get("diggCount") or 0),
            "commentCount": int(stats.get("comment_count") or stats.get("commentCount") or 0),
            "shareCount": int(stats.get("share_count") or stats.get("shareCount") or 0),
            "collectCount": int(stats.get("collect_count") or stats.get("collectCount") or 0),
        },
    }


def download_binary(
    urls: list[str] | str,
    dest: Path,
    *,
    user_agent: str = DEFAULT_UA,
    timeout: int = 60,
    on_progress: Callable[[int, int], None] | None = None,
) -> int:
    """按候选直链依次流式下载到目标文件（原子替换），返回写入字节数。"""
    cand_urls = [urls] if isinstance(urls, str) else [u for u in urls if u]
    if not cand_urls:
        raise DouyinParserError("下载地址为空")

    dest.parent.mkdir(parents=True, exist_ok=True)
    headers = {
        "User-Agent": user_agent or DEFAULT_UA,
        "Referer": f"{DOUYIN_BASE}/",
    }
    last_err: Exception | None = None
    for url in cand_urls:
        fd, tmp_name = tempfile.mkstemp(prefix=".dl_", dir=str(dest.parent))
        written = 0
        try:
            with requests.get(url, headers=headers, stream=True, timeout=(15, timeout)) as resp:
                resp.raise_for_status()
                total = int(resp.headers.get("Content-Length") or 0)
                with os.fdopen(fd, "wb") as out_f:
                    for chunk in resp.iter_content(chunk_size=131072):
                        if not chunk:
                            continue
                        out_f.write(chunk)
                        written += len(chunk)
                        if on_progress:
                            on_progress(written, total)
            if written < 1024:
                raise DouyinParserError(f"下载文件体积过小（{written}B），直链可能已失效")
            os.replace(tmp_name, dest)
            return written
        except Exception as exc:
            last_err = exc
            if os.path.exists(tmp_name):
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
    raise DouyinParserError(f"所有直链均下载失败: {last_err}")
