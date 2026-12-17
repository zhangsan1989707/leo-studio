"""工作台后台任务管理器：支持单调递增日志游标、FIFO 重渲染队列与退出清理。"""

from __future__ import annotations

import atexit
import os
import signal
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from services import events as _events

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
_TASK_LOCK = threading.Lock()


@dataclass
class TaskRecord:
    id: str
    kind: str  # render | swap-bgm | batch-render | studio | cover | fetch-assets | import | y2d-clip | clean
    slug: str
    label: str
    cmd: list[str]
    status: str = "running"  # queued | running | done | error | cancelled
    startedAt: int = field(default_factory=lambda: int(time.time() * 1000))
    finishedAt: int | None = None
    exitCode: int | None = None
    logs: list[str] = field(default_factory=list)
    baseOffset: int = 0
    proc: subprocess.Popen | None = field(default=None, repr=False)
    on_complete: Callable[[TaskRecord], None] | None = field(default=None, repr=False)

    @property
    def total_logs(self) -> int:
        return self.baseOffset + len(self.logs)

    def append_log_unlocked(self, line: str) -> int:
        self.logs.append(line)
        if len(self.logs) > 2000:
            drop = len(self.logs) - 1500
            self.logs = self.logs[drop:]
            self.baseOffset += drop
        return self.total_logs

    def to_dict(self, since: int = 0) -> dict[str, Any]:
        rel_idx = max(0, since - self.baseOffset)
        return {
            "id": self.id,
            "kind": self.kind,
            "slug": self.slug,
            "label": self.label,
            "status": self.status,
            "startedAt": self.startedAt,
            "finishedAt": self.finishedAt,
            "exitCode": self.exitCode,
            "totalLogs": self.total_logs,
            "logs": self.logs[rel_idx:],
        }


TASKS: dict[str, TaskRecord] = {}
TASK_ORDER: list[str] = []
HEAVY_QUEUE: list[str] = []


def _has_running_heavy_task_unlocked() -> TaskRecord | None:
    for tid in reversed(TASK_ORDER):
        t = TASKS.get(tid)
        if t and t.status == "running" and t.kind in ("render", "batch-render"):
            return t
    return None


def cleanup_running_tasks() -> None:
    """工作台退出时终止所有仍在运行的后台子进程，避免留下孤儿进程。"""
    with _TASK_LOCK:
        procs = [t.proc for t in TASKS.values() if t.proc is not None and t.proc.poll() is None]
    for proc in procs:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except Exception:
            try:
                proc.terminate()
            except Exception:
                pass


atexit.register(cleanup_running_tasks)


def _drain_heavy_queue() -> None:
    """当前重渲染任务结束后，自动拉起 FIFO 队列中的下一个排队任务。"""
    next_rec: TaskRecord | None = None
    with _TASK_LOCK:
        if _has_running_heavy_task_unlocked() is not None:
            return
        while HEAVY_QUEUE:
            tid = HEAVY_QUEUE.pop(0)
            cand = TASKS.get(tid)
            if cand and cand.status == "queued":
                cand.status = "running"
                cand.startedAt = int(time.time() * 1000)
                cand.append_log_unlocked("🚀 队列轮到本任务，开始执行...")
                next_rec = cand
                break
    if next_rec is not None:
        _launch_task_thread(next_rec)


def _emit_task_state(rec: TaskRecord, tail: int = 5) -> None:
    _events.emit("task.update", rec.to_dict(since=max(0, rec.total_logs - tail)))


def _launch_task_thread(rec: TaskRecord) -> None:
    def _runner() -> None:
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["PATH"] = f"/opt/homebrew/bin:/usr/local/bin:{env.get('PATH', '')}"
        try:
            with _TASK_LOCK:
                cmd_line = f"$ {' '.join(rec.cmd)}"
                total = rec.append_log_unlocked(cmd_line)
            _events.emit("task.log", {"id": rec.id, "lines": [cmd_line], "totalLogs": total})
            proc = subprocess.Popen(
                rec.cmd,
                cwd=str(ROOT_DIR),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                env=env,
                start_new_session=True,
            )
            with _TASK_LOCK:
                rec.proc = proc
            assert proc.stdout is not None
            for line in proc.stdout:
                cleaned = line.rstrip("\n")
                with _TASK_LOCK:
                    total = rec.append_log_unlocked(cleaned)
                _events.emit("task.log", {"id": rec.id, "lines": [cleaned], "totalLogs": total})
            rc = proc.wait()
            with _TASK_LOCK:
                rec.exitCode = rc
                if rec.status == "running":
                    rec.status = "done" if rc == 0 else "error"
        except Exception as exc:
            err_line = f"❌ 执行异常: {exc}"
            with _TASK_LOCK:
                total = rec.append_log_unlocked(err_line)
                rec.status = "error"
                rec.exitCode = -1
            _events.emit("task.log", {"id": rec.id, "lines": [err_line], "totalLogs": total})
        finally:
            with _TASK_LOCK:
                rec.finishedAt = int(time.time() * 1000)
                cb = rec.on_complete
                snap = rec.to_dict(since=max(0, rec.total_logs - 5))
            if cb is not None:
                try:
                    cb(rec)
                except Exception as exc:
                    print(f"[tasks] on_complete 回调异常 ({rec.kind}/{rec.slug}): {exc}", file=sys.stderr)
            _events.emit("task.update", snap)
            _events.next_rev()
            if rec.kind in ("render", "batch-render"):
                _drain_heavy_queue()

    threading.Thread(target=_runner, daemon=True).start()


def start_task(
    kind: str,
    slug: str,
    label: str,
    cmd: list[str],
    on_complete: Callable[[TaskRecord], None] | None = None,
) -> TaskRecord:
    tid = uuid.uuid4().hex[:10]
    should_queue = False
    with _TASK_LOCK:
        if kind in ("render", "batch-render") and _has_running_heavy_task_unlocked() is not None:
            should_queue = True
        rec = TaskRecord(
            id=tid,
            kind=kind,
            slug=slug,
            label=label,
            cmd=cmd,
            status="queued" if should_queue else "running",
            on_complete=on_complete,
        )
        TASKS[tid] = rec
        TASK_ORDER.append(tid)
        if should_queue:
            HEAVY_QUEUE.append(tid)
            rec.append_log_unlocked(f"⏳ 已加入渲染队列（当前排第 {len(HEAVY_QUEUE)} 位），前序任务完成后将自动启动...")
        if len(TASK_ORDER) > 40:
            old = TASK_ORDER.pop(0)
            if TASKS.get(old) and TASKS[old].status not in ("running", "queued"):
                TASKS.pop(old, None)
        snap = rec.to_dict(since=0)

    _events.emit("task.update", snap)
    if not should_queue:
        _launch_task_thread(rec)
    return rec


def cancel_task(tid: str) -> bool:
    was_heavy = False
    with _TASK_LOCK:
        rec = TASKS.get(tid)
        if not rec or rec.status not in ("running", "queued"):
            return False
        was_queued = rec.status == "queued"
        was_heavy = rec.kind in ("render", "batch-render")
        rec.status = "cancelled"
        rec.finishedAt = int(time.time() * 1000)
        rec.append_log_unlocked("🛑 用户已手动取消任务")
        if tid in HEAVY_QUEUE:
            HEAVY_QUEUE.remove(tid)
        proc = rec.proc
        snap = rec.to_dict(since=max(0, rec.total_logs - 5))
    if not was_queued and proc and proc.poll() is None:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except Exception:
            try:
                proc.terminate()
            except Exception:
                pass
    _events.emit("task.update", snap)
    if was_heavy:
        _drain_heavy_queue()
    return True


def list_recent_tasks(tail_logs: int = 20) -> list[dict[str, Any]]:
    with _TASK_LOCK:
        return [
            TASKS[tid].to_dict(since=max(0, TASKS[tid].total_logs - tail_logs))
            for tid in reversed(TASK_ORDER)
            if tid in TASKS
        ]


def get_task_snapshot(tid: str, since: int = 0) -> dict[str, Any] | None:
    with _TASK_LOCK:
        rec = TASKS.get(tid)
        if not rec:
            return None
        return rec.to_dict(since=since)


def find_running_task(kind: str) -> dict[str, Any] | None:
    with _TASK_LOCK:
        for tid in reversed(TASK_ORDER):
            rec = TASKS.get(tid)
            if rec and rec.kind == kind and rec.status == "running":
                return rec.to_dict()
    return None
