"""
抖音 CLI 本地定时发布队列与投稿命令构造器
- 持久化至 episodes/douyin_schedules.json，重启工作台后自动恢复未到期任务
- 后台守护线程每 5 秒轮询一次，到点自动调用 douyin_cli_publish.py 执行上传与投稿
"""

from __future__ import annotations

import json
import threading
import tempfile
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .storage import EPISODES_DIR, ROOT_DIR, atomic_write_json

SCHEDULES_FILE = EPISODES_DIR / "douyin_schedules.json"
_SCHED_LOCK = threading.Lock()
_SCHED_THREAD_STARTED = False


def _cleanup_stale_publish_tmp(tmp_dir: Path, max_age_sec: int = 86400) -> None:
    """清理超过 24 小时的旧投稿临时文本文件，防止 /tmp 目录长期堆积。"""
    now = time.time()
    try:
        for p in tmp_dir.iterdir():
            if p.is_file() and (now - p.stat().st_mtime) > max_age_sec:
                p.unlink(missing_ok=True)
    except Exception:
        pass


def build_douyin_publish_cmd(
    *,
    python_bin: str,
    slug: str,
    final_mp4: Path,
    text: str,
    cover_path: Path | None = None,
    cover_tsp: float | None = None,
    private_status: int = 0,
    comment_text: str = "",
    auto_archive: bool = True,
    dry_run: bool = False,
) -> list[str]:
    """构造 douyin_cli_publish.py 命令行参数，并将文案/首评写入 UTF-8 临时文件。"""
    tmp_dir = Path(tempfile.gettempdir()) / "kepu_douyin_publish"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    _cleanup_stale_publish_tmp(tmp_dir)
    stamp = uuid.uuid4().hex[:8]
    text_file = tmp_dir / f"{slug}_{stamp}_text.txt"
    text_file.write_text(text, encoding="utf-8")

    cmd = [
        python_bin,
        str(ROOT_DIR / "scripts" / "douyin_cli_publish.py"),
        "--slug", slug,
        "--video", str(final_mp4),
        "--text-file", str(text_file),
        "--private-status", str(private_status),
    ]
    if cover_path and cover_path.is_file():
        cmd.extend(["--cover", str(cover_path)])
    elif cover_tsp is not None:
        cmd.extend(["--cover-tsp", str(cover_tsp)])
    if comment_text:
        comment_file = tmp_dir / f"{slug}_{stamp}_comment.txt"
        comment_file.write_text(comment_text, encoding="utf-8")
        cmd.extend(["--comment-file", str(comment_file)])
    if auto_archive:
        cmd.append("--auto-archive")
    if dry_run:
        cmd.append("--dry-run")
    return cmd


def _load_schedules_unlocked() -> list[dict[str, Any]]:
    if not SCHEDULES_FILE.is_file():
        return []
    try:
        data = json.loads(SCHEDULES_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("schedules"), list):
            return data["schedules"]
    except Exception:
        pass
    return []


def _save_schedules_unlocked(items: list[dict[str, Any]]) -> None:
    atomic_write_json(SCHEDULES_FILE, {"version": 1, "schedules": items})


def list_schedules(slug: str | None = None) -> list[dict[str, Any]]:
    with _SCHED_LOCK:
        items = _load_schedules_unlocked()
    if slug:
        items = [x for x in items if x.get("slug") == slug]
    # 待执行优先按时间升序，已结束按创建时间倒序
    pending = sorted(
        [x for x in items if x.get("status") == "scheduled"],
        key=lambda x: float(x.get("scheduledTs") or 0),
    )
    others = sorted(
        [x for x in items if x.get("status") != "scheduled"],
        key=lambda x: float(x.get("scheduledTs") or 0),
        reverse=True,
    )[:20]
    return pending + others


def add_schedule(
    *,
    slug: str,
    scheduled_at: str,
    scheduled_ts: float,
    payload: dict[str, Any],
) -> dict[str, Any]:
    job = {
        "id": uuid.uuid4().hex[:10],
        "slug": slug,
        "scheduledAt": scheduled_at,
        "scheduledTs": scheduled_ts,
        "status": "scheduled",
        "createdAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "taskId": "",
        "error": "",
        "payload": payload,
    }
    with _SCHED_LOCK:
        items = _load_schedules_unlocked()
        items.append(job)
        _save_schedules_unlocked(items)
    return job


def cancel_schedule(job_id: str) -> bool:
    with _SCHED_LOCK:
        items = _load_schedules_unlocked()
        changed = False
        for item in items:
            if item.get("id") == job_id and item.get("status") == "scheduled":
                item["status"] = "cancelled"
                changed = True
                break
        if changed:
            _save_schedules_unlocked(items)
        return changed


def start_scheduler_loop(trigger_fn: Callable[[dict[str, Any]], str]) -> None:
    """启动后台守护线程，每 5 秒检查到点的定时投稿任务。"""
    global _SCHED_THREAD_STARTED
    with _SCHED_LOCK:
        if _SCHED_THREAD_STARTED:
            return
        _SCHED_THREAD_STARTED = True
        items = _load_schedules_unlocked()
        recovered = False
        for item in items:
            if item.get("status") == "triggering":
                item["status"] = "failed"
                item["error"] = "服务重启中断触发，请重新排期"
                recovered = True
        if recovered:
            _save_schedules_unlocked(items)

    def _loop() -> None:
        while True:
            try:
                now_ts = time.time()
                due_jobs: list[dict[str, Any]] = []
                with _SCHED_LOCK:
                    items = _load_schedules_unlocked()
                    for item in items:
                        if item.get("status") == "scheduled" and float(item.get("scheduledTs") or 0) <= now_ts:
                            item["status"] = "triggering"
                            due_jobs.append(dict(item))
                    if due_jobs:
                        _save_schedules_unlocked(items)

                for job in due_jobs:
                    job_id = str(job.get("id") or "")
                    try:
                        task_id = trigger_fn(job)
                        with _SCHED_LOCK:
                            items = _load_schedules_unlocked()
                            for item in items:
                                if item.get("id") == job_id:
                                    item["status"] = "triggered"
                                    item["taskId"] = task_id
                                    item["triggeredAt"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                    break
                            _save_schedules_unlocked(items)
                    except Exception as exc:
                        with _SCHED_LOCK:
                            items = _load_schedules_unlocked()
                            for item in items:
                                if item.get("id") == job_id:
                                    item["status"] = "failed"
                                    item["error"] = str(exc)
                                    break
                            _save_schedules_unlocked(items)
            except Exception:
                pass
            time.sleep(5)

    t = threading.Thread(target=_loop, name="douyin-scheduler", daemon=True)
    t.start()
