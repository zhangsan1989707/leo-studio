"""跨线程安全的 SSE (Server-Sent Events) 事件总线。

后台工作线程（渲染任务、定时发布）通过 `emit()` 广播事件，
主事件循环上的 aiohttp SSE 端点实时推送至所有已连接的浏览器客户端。
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from typing import Any

_LOCK = threading.Lock()
_LOOP: asyncio.AbstractEventLoop | None = None
_SUBSCRIBERS: set[asyncio.Queue[str]] = set()
_REV = 0


def bind_loop(loop: asyncio.AbstractEventLoop) -> None:
    global _LOOP
    with _LOCK:
        _LOOP = loop


def next_rev() -> int:
    global _REV
    with _LOCK:
        _REV += 1
        return _REV


def current_rev() -> int:
    with _LOCK:
        return _REV


def subscribe() -> asyncio.Queue[str]:
    q: asyncio.Queue[str] = asyncio.Queue(maxsize=256)
    with _LOCK:
        _SUBSCRIBERS.add(q)
    return q


def unsubscribe(q: asyncio.Queue[str]) -> None:
    with _LOCK:
        _SUBSCRIBERS.discard(q)


def emit(event_type: str, data: dict[str, Any]) -> None:
    """线程安全地向所有 SSE 客户端广播事件。"""
    payload = f"event: {event_type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
    with _LOCK:
        loop = _LOOP
        subs = list(_SUBSCRIBERS)
    if not loop or not subs or loop.is_closed():
        return

    def _deliver() -> None:
        for q in subs:
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                try:
                    q.get_nowait()
                    q.put_nowait(payload)
                except Exception:
                    pass

    try:
        loop.call_soon_threadsafe(_deliver)
    except RuntimeError:
        pass


def heartbeat_frame() -> str:
    return f": ping {int(time.time())}\n\n"
