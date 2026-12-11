"""公共路由工具：统一 JSON/错误响应、gzip 中间件、ETag/304、流式原子上传、Finder 打开与安全路径。"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from aiohttp import web

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
WORKBENCH_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = WORKBENCH_DIR / "dist"
EPISODES_DIR = ROOT_DIR / "episodes"
OUT_DIR = ROOT_DIR / "out"
PUBLIC_DIR = ROOT_DIR / "public"
BGM_DIR = PUBLIC_DIR / "bgm"
Y2D_PYTHON = "/opt/homebrew/bin/python3.13" if Path("/opt/homebrew/bin/python3.13").exists() else os.environ.get("WORKBENCH_PYTHON", "python3")


def json_ok(payload: Any, status: int = 200, etag: str | None = None, cache_control: str = "no-store") -> web.Response:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    headers = {"Cache-Control": cache_control}
    if etag:
        headers["ETag"] = etag
    return web.Response(body=body, status=status, content_type="application/json", charset="utf-8", headers=headers)


def json_err(message: str, status: int = 400) -> web.Response:
    return json_ok({"error": message}, status=status)


def json_with_etag(request: web.Request, payload: Any, cache_control: str = "no-cache") -> web.Response:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    etag = f'"{hashlib.md5(body).hexdigest()}"'
    if request.headers.get("If-None-Match") == etag:
        return web.Response(status=304, headers={"ETag": etag, "Cache-Control": cache_control})
    return web.Response(
        body=body,
        status=200,
        content_type="application/json",
        charset="utf-8",
        headers={"ETag": etag, "Cache-Control": cache_control},
    )


async def read_json_body(request: web.Request) -> dict[str, Any]:
    if not request.can_read_body:
        return {}
    raw = await request.read()
    if not raw:
        return {}
    data = json.loads(raw.decode("utf-8"))
    return data if isinstance(data, dict) else {"value": data}


def safe_under(root: Path, rel_path: str) -> Path | None:
    try:
        candidate = (root / rel_path).resolve()
        root_resolved = root.resolve()
        if candidate == root_resolved or root_resolved in candidate.parents:
            return candidate
        return None
    except Exception:
        return None


def serve_media_file(target: Path | None, *, no_cache: bool = False) -> web.StreamResponse:
    if not target or not target.is_file():
        raise web.HTTPNotFound(text="Not Found")
    headers = {"Cache-Control": "no-cache" if no_cache else "public, max-age=3600"}
    return web.FileResponse(path=target, headers=headers)


async def save_uploaded_stream(
    request: web.Request,
    dest: Path,
    *,
    max_bytes: int = 300 * 1024 * 1024,
    prefix: str = ".upload_",
) -> int:
    """将 HTTP 请求体以 64KB 块流式原子写入目标文件，统一替代 3 处重复上传代码。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=prefix, dir=str(dest.parent))
    written = 0
    try:
        with os.fdopen(fd, "wb") as out_f:
            async for chunk in request.content.iter_chunked(65536):
                written += len(chunk)
                if written > max_bytes:
                    raise ValueError(f"文件大小超过上限（最大 {max_bytes // (1024 * 1024)}MB）")
                out_f.write(chunk)
        if written <= 0:
            raise ValueError("上传文件内容为空")
        os.replace(tmp_name, dest)
        return written
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def open_in_finder(target: Path) -> web.Response:
    try:
        subprocess.Popen(["open", str(target)])
        return json_ok({"ok": True, "path": str(target)})
    except Exception as exc:
        return json_err(f"打开目录失败: {exc}", 500)


@web.middleware
async def gzip_middleware(request: web.Request, handler: Any) -> web.StreamResponse:
    """对 >1KB 的 JSON/JS/CSS/HTML 响应自动 gzip 压缩，跳过 SSE 流和二进制媒体。"""
    resp = await handler(request)
    if (
        not isinstance(resp, web.Response)
        or resp.status in (204, 304)
        or resp.headers.get("Content-Encoding")
        or "gzip" not in request.headers.get("Accept-Encoding", "")
    ):
        return resp
    ctype = (resp.content_type or "").lower()
    if not any(t in ctype for t in ("json", "javascript", "text/", "svg")):
        return resp
    body = resp.body
    if not body or len(body) < 1024:
        return resp
    compressed = gzip.compress(body, compresslevel=5)
    resp.body = compressed
    resp.headers["Content-Encoding"] = "gzip"
    resp.headers["Vary"] = "Accept-Encoding"
    return resp
