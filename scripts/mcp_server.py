#!/usr/bin/env python3
"""leo-studio MCP Server —— 把创作工作台的业务层暴露成 DeepSeek Harness 可调用的工具。

设计原则
--------
1. **不重写业务**：全部能力直接 import `workbench.services.*` 与 `scripts/core/*`，
   与 aiohttp 工作台共用同一套真相源（script.json / workspace_meta.json / timeline.json）。
2. **不依赖工作台在跑**：只走进程内服务层，不请求 http://127.0.0.1:4180。
3. **有界输出**：列表默认截断，详情只回摘要 + 可继续取的分页游标。
4. **异步任务自带表**：渲染是长任务，本进程维护 TaskRecord 表 + 日志文件，
   通过 kepu_task_status 轮询增量日志。

传输：stdio，JSON-RPC 2.0（MCP 2024-11-05 协议子集）。
启动：/opt/homebrew/bin/python3.13 scripts/mcp_server.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

ROOT_DIR = Path(__file__).resolve().parent.parent
WORKBENCH_DIR = ROOT_DIR / "workbench"
for _p in (str(WORKBENCH_DIR), str(ROOT_DIR / "scripts"), str(ROOT_DIR / "scripts" / "core")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

PYTHON = os.environ.get("KEPU_PYTHON", "/opt/homebrew/bin/python3.13")
EPISODES_DIR = ROOT_DIR / "episodes"
TASK_DIR = WORKBENCH_DIR / ".run" / "mcp-tasks"
TASK_DIR.mkdir(parents=True, exist_ok=True)

SERVER_INFO = {"name": "leo-studio", "version": "0.1.0"}
PROTOCOL_VERSION = "2024-11-05"

# 合法枚举（以 validator.py / types.ts 的真实实现为准，不信文档）
VALID_THEMES = ("dark_yellow", "apple", "claude", "financial", "terminal", "dark_psych")
VALID_TRACKS = ("extreme_science", "ai_frontier", "ai_tools", "history_deep")


# ---------------------------------------------------------------- 惰性导入
def _svc_episodes():
    from services import episodes as m

    return m


def _svc_storage():
    from services import storage as m

    return m


def _svc_dashboard():
    from services import dashboard as m

    return m


def _viral_scorer():
    import viral_scorer as m

    return m


def _validator():
    from core import validator as m

    return m


def _publish_info():
    from core import publish_info as m

    return m


# ---------------------------------------------------------------- 工具函数
def _slug_dir(slug: str) -> Path:
    return EPISODES_DIR / slug


def _script_path(slug: str) -> Path | None:
    """按 remotion / y2d 双协议定位脚本。"""
    d = _slug_dir(slug)
    for name in ("script.json", "dub_script.json"):
        p = d / name
        if p.is_file():
            return p
    return None


def _read_script(slug: str) -> dict[str, Any]:
    p = _script_path(slug)
    if p is None:
        raise ValueError(f"找不到剧集 {slug}（无 script.json / dub_script.json）")
    return json.loads(p.read_text(encoding="utf-8"))


def _atomic_write(path: Path, data: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _script_kind(ep: dict[str, Any]) -> str:
    """区分结构化分镜 / 散文式 / y2d 三类真实协议。"""
    if "dubScript" in ep or "segments" in ep:
        return "y2d"
    scenes = ep.get("scenes") or []
    if scenes and all(isinstance(s, dict) and s.get("type") for s in scenes):
        return "structured"
    if scenes:
        return "partial"
    return "essay"


def _norm_text(s: str) -> str:
    return "".join(ch for ch in str(s) if not ch.isspace()).lower()


def _cue_audit(ep: dict[str, Any]) -> list[dict[str, Any]]:
    """逐镜检查 at/emphasis/redWords 是否能在 narration 里匹配到（AGENTS.md §6 铁律）。"""
    issues: list[dict[str, Any]] = []
    for idx, sc in enumerate(ep.get("scenes") or []):
        if not isinstance(sc, dict):
            continue
        narration = _norm_text(sc.get("narration") or "")
        if not narration:
            continue
        vis = sc.get("visual") or {}
        for field in ("emphasis", "redWords"):
            for kw in vis.get(field) or []:
                if isinstance(kw, str) and _norm_text(kw) not in narration:
                    issues.append(
                        {
                            "scene": sc.get("id") or f"scenes[{idx}]",
                            "field": field,
                            "keyword": kw,
                            "why": "narration 中匹配不到，音画同步会回退默认帧",
                        }
                    )
        # at 字段递归扫（bars/nodes/events 等）
        def _walk(node: Any, path: str) -> None:
            if isinstance(node, dict):
                at = node.get("at")
                if isinstance(at, str) and at and _norm_text(at) not in narration:
                    issues.append(
                        {
                            "scene": sc.get("id") or f"scenes[{idx}]",
                            "field": f"{path}.at",
                            "keyword": at,
                            "why": "at 关键词不在 narration 中",
                        }
                    )
                for k, v in node.items():
                    if k != "at":
                        _walk(v, f"{path}.{k}")
            elif isinstance(node, list):
                for i, v in enumerate(node):
                    _walk(v, f"{path}[{i}]")

        _walk(vis, "visual")
    return issues


def _platform_rules_audit(ep: dict[str, Any]) -> list[dict[str, Any]]:
    """AGENTS.md §7 双平台铁律的机械可检部分。"""
    out: list[dict[str, Any]] = []
    title = str(ep.get("title") or "")
    short = str(ep.get("shortTitle") or "")
    cover = ep.get("coverTitle") or []
    tags = [str(t) for t in (ep.get("tags") or [])]
    scenes = [s for s in (ep.get("scenes") or []) if isinstance(s, dict)]
    track = str(ep.get("contentTrack") or "")

    if len(title) > 20:
        out.append({"rule": "title≤20字", "level": "warn", "detail": f"当前 {len(title)} 字"})
    if short and not (6 <= len(short) <= 16):
        out.append({"rule": "shortTitle 6~16字", "level": "error", "detail": f"当前 {len(short)} 字"})
    if not short:
        out.append({"rule": "shortTitle 必填(视频号)", "level": "warn", "detail": "未填"})
    if len(cover) >= 2:
        total = sum(len(str(x)) for x in cover[:2])
        if total > 12:
            out.append(
                {"rule": "coverTitle 前2行≤12字", "level": "warn", "detail": f"当前 {total} 字，大字会折行"}
            )
    if track == "ai_tools" and tags and tags[0] != "GitHub":
        out.append({"rule": "ai_tools tags[0] 必须为 GitHub", "level": "error", "detail": f"当前 {tags[0]!r}"})
    if any(t.isascii() and t and t == t.lower() for t in tags):
        out.append({"rule": "tags 禁英文 slug", "level": "warn", "detail": str(tags)})
    if not (4 <= len(tags) <= 5):
        out.append({"rule": "tags 4~5 个", "level": "warn", "detail": f"当前 {len(tags)} 个"})

    if scenes:
        first = scenes[0]
        narr = str(first.get("narration") or "")
        head8 = narr[:8]
        if track == "ai_tools":
            import re

            if re.search(r"[A-Za-z]{3,}", head8):
                out.append(
                    {
                        "rule": "首镜前8字禁英文黑话",
                        "level": "warn",
                        "detail": f"首镜开头 {head8!r}",
                    }
                )
        outro = next((s for s in scenes if s.get("type") == "outro"), None)
        if outro is not None:
            n = len(str(outro.get("narration") or ""))
            if n > 40:
                out.append({"rule": "outro ≤35~40字", "level": "warn", "detail": f"当前 {n} 字"})
        if ep.get("contentFormat") == "short":
            total_chars = sum(len(str(s.get("narration") or "")) for s in scenes)
            if not (240 <= total_chars <= 330):
                out.append(
                    {
                        "rule": "short 口播 265~310字(48~56s)",
                        "level": "warn",
                        "detail": f"当前 {total_chars} 字",
                    }
                )
    return out


def _resolve_out(slug: str):
    return _svc_storage().resolve_out_dir(slug)


def _final_mp4(slug: str) -> Path | None:
    out_dir, _, _, _ = _resolve_out(slug)
    for name in (f"{slug}_final.mp4", f"{slug}-final.mp4"):
        p = out_dir / name
        if p.is_file():
            return p
    hits = sorted(out_dir.glob("*_final.mp4"))
    return hits[0] if hits else None


# ---------------------------------------------------------------- 任务表
class Task:
    __slots__ = ("id", "kind", "slug", "label", "cmd", "status", "started", "finished",
                 "exit_code", "log_path", "proc")

    def __init__(self, kind: str, slug: str, label: str, cmd: list[str]):
        self.id = uuid.uuid4().hex[:10]
        self.kind = kind
        self.slug = slug
        self.label = label
        self.cmd = cmd
        self.status = "running"
        self.started = int(time.time() * 1000)
        self.finished: int | None = None
        self.exit_code: int | None = None
        self.log_path = TASK_DIR / f"{self.id}.log"
        self.proc: subprocess.Popen | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "taskId": self.id,
            "kind": self.kind,
            "slug": self.slug,
            "label": self.label,
            "status": self.status,
            "startedAt": self.started,
            "finishedAt": self.finished,
            "exitCode": self.exit_code,
            "logPath": str(self.log_path),
        }


TASKS: dict[str, Task] = {}
TASK_LOCK = threading.Lock()


def _run_task(task: Task) -> None:
    try:
        with task.log_path.open("w", encoding="utf-8") as fh:
            fh.write(f"$ {' '.join(task.cmd)}\n")
            fh.flush()
            task.proc = subprocess.Popen(
                task.cmd,
                cwd=str(ROOT_DIR),
                stdout=fh,
                stderr=subprocess.STDOUT,
                text=True,
            )
            code = task.proc.wait()
        with TASK_LOCK:
            task.exit_code = code
            task.status = "done" if code == 0 else "error"
            task.finished = int(time.time() * 1000)
    except Exception as exc:  # noqa: BLE001
        with TASK_LOCK:
            task.status = "error"
            task.finished = int(time.time() * 1000)
        try:
            with task.log_path.open("a", encoding="utf-8") as fh:
                fh.write(f"\n[launch failed] {exc}\n")
        except OSError:
            pass


def _start_task(kind: str, slug: str, label: str, cmd: list[str]) -> Task:
    task = Task(kind, slug, label, cmd)
    with TASK_LOCK:
        # 同类重任务互斥：与 workbench/services/tasks.py 的 FIFO 语义对齐
        busy = any(t.kind in ("render", "batch-render") and t.status == "running"
                   for t in TASKS.values()) and kind in ("render", "batch-render")
        if busy:
            task.status = "rejected"
            task.exit_code = -1
            task.finished = int(time.time() * 1000)
            task.log_path.write_text("已有渲染任务在跑，请先用 kepu_task_status 等待其结束\n", encoding="utf-8")
            TASKS[task.id] = task
            return task
        TASKS[task.id] = task
    threading.Thread(target=_run_task, args=(task,), daemon=True).start()
    return task


def _task_log(task: Task, since: int = 0) -> tuple[str, int]:
    try:
        raw = task.log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "", 0
    if since > 0:
        raw = raw[since:]
    return raw[-8000:], len(raw)


# ---------------------------------------------------------------- 工具实现
def tool_list_episodes(args: dict[str, Any]) -> dict[str, Any]:
    limit = max(1, min(int(args.get("limit") or 40), 200))
    pipeline = args.get("pipeline")
    published = args.get("published")
    ws_meta = _svc_storage().load_workspace_meta()
    items = _svc_episodes().list_all_episodes(ws_meta, slim=True)
    if pipeline:
        items = [x for x in items if x.get("pipeline") == pipeline]
    if published is not None:
        def _pub(x: dict[str, Any]) -> bool:
            m = (x.get("meta") or {}).get("platforms") or {}
            return any((v or {}).get("published") for v in m.values())

        items = [x for x in items if _pub(x) is bool(published)]
    total = len(items)
    page = items[:limit]
    return {
        "total": total,
        "returned": len(page),
        "truncated": total > limit,
        "episodes": [
            {
                "slug": x.get("slug"),
                "pipeline": x.get("pipeline"),
                "title": x.get("title"),
                "track": x.get("contentTrack"),
                "format": x.get("contentFormat"),
                "theme": x.get("theme"),
                "sceneCount": x.get("sceneCount"),
                "estDurationSec": x.get("estDurationSec"),
                "validation": (x.get("validation") or {}).get("status"),
                "hasFinal": (x.get("render") or {}).get("hasFinal"),
                "outBucket": (x.get("render") or {}).get("outBucket"),
            }
            for x in page
        ],
    }


def tool_get_episode(args: dict[str, Any]) -> dict[str, Any]:
    slug = str(args.get("slug") or "").strip()
    if not slug:
        raise ValueError("slug 必填")
    ep = _read_script(slug)
    kind = _script_kind(ep)
    out_dir, is_pub, dup, bucket = _resolve_out(slug)
    fps = int(ep.get("fps") or 30)
    timings: dict[str, float] = {}
    tl = _slug_dir(slug) / "timeline.json"
    if tl.is_file():
        try:
            tld = json.loads(tl.read_text(encoding="utf-8"))
            for sc in tld.get("scenes") or []:
                if sc.get("id") and sc.get("durationInFrames"):
                    timings[sc["id"]] = round(sc["durationInFrames"] / (tld.get("fps") or fps), 2)
        except Exception:  # noqa: BLE001
            pass
    scenes = [s for s in (ep.get("scenes") or []) if isinstance(s, dict)]
    final = _final_mp4(slug)
    return {
        "slug": slug,
        "scriptKind": kind,
        "title": ep.get("title"),
        "shortTitle": ep.get("shortTitle"),
        "track": ep.get("contentTrack"),
        "format": ep.get("contentFormat"),
        "theme": ep.get("theme"),
        "tags": ep.get("tags"),
        "pinQuestion": ep.get("pinQuestion"),
        "sceneCount": len(scenes),
        "sceneTypes": [s.get("type") for s in scenes],
        "sceneTimingsSec": timings,
        "narrationChars": sum(len(str(s.get("narration") or "")) for s in scenes),
        "out": {
            "dir": str(out_dir),
            "bucket": bucket,
            "isPublished": is_pub,
            "duplicateDirs": dup,
            "finalMp4": str(final) if final else None,
        },
        "script": ep,
    }


def tool_validate(args: dict[str, Any]) -> dict[str, Any]:
    slug = str(args.get("slug") or "").strip()
    path_arg = str(args.get("path") or "").strip()
    strict = bool(args.get("strict"))
    if path_arg:
        target = Path(path_arg)
        if not target.is_absolute():
            target = ROOT_DIR / path_arg
        targets = [target]
    elif slug:
        p = _script_path(slug)
        if p is None:
            raise ValueError(f"找不到剧集 {slug}")
        targets = [p]
    else:
        targets = sorted(EPISODES_DIR.glob("*/script.json"))
    v = _validator()
    reports = []
    for t in targets:
        errs, warns = v.validate_script(t)
        reports.append(
            {
                "script": str(t.relative_to(ROOT_DIR)) if t.is_relative_to(ROOT_DIR) else str(t),
                "errors": errs,
                "warnings": warns,
                "ok": not errs and (not strict or not warns),
            }
        )
    return {
        "checked": len(reports),
        "failed": sum(1 for r in reports if not r["ok"]),
        "reports": reports[:20],
        "truncated": len(reports) > 20,
    }


def tool_audit(args: dict[str, Any]) -> dict[str, Any]:
    slug = str(args.get("slug") or "").strip()
    if not slug:
        raise ValueError("slug 必填")
    ep = _read_script(slug)
    scorer = _viral_scorer()
    report = scorer.score_episode_script(ep)
    return {
        "slug": slug,
        "scriptKind": _script_kind(ep),
        "score": report,
        "cueIssues": _cue_audit(ep),
        "platformRules": _platform_rules_audit(ep),
    }


def tool_publish_info(args: dict[str, Any]) -> dict[str, Any]:
    slug = str(args.get("slug") or "").strip()
    if not slug:
        raise ValueError("slug 必填")
    ep = _read_script(slug)
    tags = [str(t) for t in (ep.get("tags") or [])]
    # AGENTS.md §13.3：每个 #标签 后必须保留半角空格，且不得 strip
    tag_line = "".join(f"#{t} " for t in tags)
    pi = _publish_info()
    out_dir, _, _, _ = _resolve_out(slug)
    text = ""
    try:
        p = pi.write_douyin_publish_info(ep, out_dir) if out_dir.is_dir() else None
        if p and Path(p).is_file():
            text = Path(p).read_text(encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        text = f"[生成失败] {exc}"
    return {
        "slug": slug,
        "title": ep.get("title"),
        "shortTitle": ep.get("shortTitle"),
        "tagsLine": tag_line,
        "tagsTrailingSpaceOk": tag_line.endswith(" ") if tag_line else False,
        "pinQuestion": ep.get("pinQuestion"),
        "publishInfoText": text,
        "publishInfoPath": str(out_dir / "douyin_publish_info.txt"),
    }


def tool_dashboard(args: dict[str, Any]) -> dict[str, Any]:
    d = _svc_dashboard()
    dates = d.list_snapshot_dates()
    want = str(args.get("date") or "").strip()
    date = want if want in dates else (dates[-1] if dates else "")
    snap = d.load_snapshot(date) if date else None
    return {
        "dates": dates[-10:],
        "date": date,
        "snapshot": snap,
    }


def tool_trends(args: dict[str, Any]) -> dict[str, Any]:
    cache = EPISODES_DIR / ".trends_cache.json"
    if not cache.is_file():
        return {"cached": False, "hint": "运行 npm run pipeline -- scout 生成", "items": []}
    data = json.loads(cache.read_text(encoding="utf-8"))
    items = data.get("items") or []
    track = str(args.get("track") or "").strip()
    if track and track != "all":
        items = [i for i in items if i.get("track") == track]
    only_fresh = bool(args.get("uncovered"))
    if only_fresh:
        items = [i for i in items if not i.get("alreadyCovered")]
    items = sorted(items, key=lambda i: i.get("score") or 0, reverse=True)
    limit = max(1, min(int(args.get("limit") or 15), 60))
    return {
        "cached": True,
        "fetchedAtLocal": data.get("fetchedAtLocal"),
        "staleHours": round((time.time() - float(data.get("fetchedAtTs") or 0)) / 3600, 1),
        "total": len(items),
        "items": [
            {
                "title": i.get("title"),
                "track": i.get("track"),
                "format": i.get("format"),
                "score": i.get("score"),
                "suggestedSlug": i.get("suggestedSlug"),
                "sourceName": i.get("sourceName"),
                "publishedAt": i.get("publishedAt"),
                "url": i.get("url"),
                "alreadyCovered": i.get("alreadyCovered"),
            }
            for i in items[:limit]
        ],
    }


def tool_create_episode(args: dict[str, Any]) -> dict[str, Any]:
    slug = str(args.get("slug") or "").strip().lower()
    if not slug or not all(c.isalnum() or c == "-" for c in slug):
        raise ValueError("slug 只能包含小写字母/数字/连字符")
    track = str(args.get("track") or "extreme_science")
    if track not in VALID_TRACKS:
        raise ValueError(f"track 必须是 {VALID_TRACKS} 之一")
    ep_dir = _slug_dir(slug)
    if ep_dir.exists() and _script_path(slug) is not None:
        raise ValueError(f"剧集 {slug} 已存在")
    ep_dir.mkdir(parents=True, exist_ok=True)
    title = str(args.get("title") or slug)
    starter = {
        "slug": slug,
        "title": title,
        "shortTitle": str(args.get("shortTitle") or ""),
        "coverTitle": ["", ""],
        "topic": str(args.get("topic") or ""),
        "tags": [],
        "pinQuestion": "",
        "contentTrack": track,
        "contentFormat": str(args.get("format") or "short"),
        "accountName": "AI风向标",
        "accountTag": "AI TRENDS",
        "theme": str(args.get("theme") or "dark_yellow"),
        "voice": "zh-CN-YunxiNeural",
        "rate": "+21%",
        "bgm": "tech_pulse",
        "bgmVolume": 0.2,
        "fps": 30,
        "width": 1080,
        "height": 1920,
        "scenes": [],
    }
    if starter["theme"] not in VALID_THEMES:
        raise ValueError(f"theme 必须是 {VALID_THEMES} 之一")
    _atomic_write(ep_dir / "script.json", starter)
    return {
        "ok": True,
        "slug": slug,
        "scriptPath": str(ep_dir / "script.json"),
        "next": "用 kepu_save_script 写入 scenes[]，再 kepu_validate 校验",
    }


def tool_save_script(args: dict[str, Any]) -> dict[str, Any]:
    slug = str(args.get("slug") or "").strip()
    if not slug:
        raise ValueError("slug 必填")
    raw = args.get("script")
    if isinstance(raw, str):
        script = json.loads(raw)
    elif isinstance(raw, dict):
        script = raw
    else:
        raise ValueError("script 必须是 JSON 对象或字符串")
    if not isinstance(script, dict):
        raise ValueError("script 必须是 JSON 对象")
    p = _script_path(slug)
    if p is None:
        p = _slug_dir(slug) / "script.json"
        p.parent.mkdir(parents=True, exist_ok=True)
    # slug 漂移防护
    if script.get("slug") and script["slug"] != slug:
        raise ValueError(f"script.slug={script['slug']!r} 与目录 {slug} 不一致")
    script["slug"] = slug
    _atomic_write(p, script)
    errs, warns = _validator().validate_script(p)
    return {
        "ok": True,
        "path": str(p),
        "scriptKind": _script_kind(script),
        "errors": errs,
        "warnings": warns,
        "platformRules": _platform_rules_audit(script),
        "cueIssues": _cue_audit(script),
    }


def tool_fetch_broll(args: dict[str, Any]) -> dict[str, Any]:
    slug = str(args.get("slug") or "").strip()
    if not slug:
        raise ValueError("slug 必填")
    if _script_path(slug) is None:
        raise ValueError(f"找不到剧集 {slug}")
    count = max(1, min(int(args.get("count") or 4), 8))
    cmd = [PYTHON, str(ROOT_DIR / "scripts" / "pipeline.py"), "broll", str(_script_path(slug)),
           "--count", str(count)]
    queries = args.get("queries")
    if queries:
        cmd += ["--queries", ",".join(queries) if isinstance(queries, list) else str(queries)]
    task = _start_task("broll", slug, f"拉取实拍 B-roll · {slug}", cmd)
    return {"taskId": task.id, "status": task.status, "hint": "用 kepu_task_status 轮询"}


def tool_render(args: dict[str, Any]) -> dict[str, Any]:
    slug = str(args.get("slug") or "").strip()
    if not slug:
        raise ValueError("slug 必填")
    p = _script_path(slug)
    if p is None:
        raise ValueError(f"找不到剧集 {slug}")
    if p.name == "dub_script.json":
        raise ValueError("y2d 剧集请用 scripts/y2d/pipeline.py run，不走 Remotion 渲染")
    ep = _read_script(slug)
    kind = _script_kind(ep)
    if kind in ("essay", "partial") and not args.get("force"):
        raise ValueError(
            f"{slug} 的 script.json 是 {kind} 型（scenes 为空或非结构化），"
            "Remotion 渲染会产出空白卡。请先补齐 scenes[]，或传 force=true 强行渲染。"
        )
    commercial = bool(args.get("commercial"))
    if commercial:
        allowed = {"video", "media", "collage", "outro"}
        bad = sorted({str(s.get("type")) for s in (ep.get("scenes") or [])
                      if isinstance(s, dict) and s.get("type") not in allowed})
        if bad:
            raise ValueError(
                f"commercial 渲染器只支持 {sorted(allowed)}，检测到不支持的分镜 {bad}。"
                "AGENTS.md §13.7：这些分镜会渲染成空白卡片。"
            )
    cmd = [PYTHON, str(ROOT_DIR / "scripts" / "pipeline.py"), "render", str(p)]
    if commercial:
        cmd.append("--commercial")
    if args.get("force_tts"):
        cmd.append("--force-tts")
    if args.get("keep_dry"):
        cmd.append("--keep-dry")
    if args.get("bgm"):
        cmd += ["--bgm", str(args["bgm"])]
    if args.get("theme"):
        th = str(args["theme"])
        if th not in VALID_THEMES:
            raise ValueError(f"theme 必须是 {VALID_THEMES} 之一")
        cmd += ["--theme", th]
    if args.get("no_qc"):
        cmd.append("--no-qc")
    task = _start_task("render", slug, f"渲染成片 · {slug}", cmd)
    return {"taskId": task.id, "status": task.status, "scriptKind": kind,
            "hint": "用 kepu_task_status 轮询，完成后产物在 out/<slug>/"}


def tool_task_status(args: dict[str, Any]) -> dict[str, Any]:
    tid = str(args.get("taskId") or "").strip()
    since = int(args.get("since") or 0)
    with TASK_LOCK:
        task = TASKS.get(tid)
    if task is None:
        return {"found": False, "taskId": tid,
                "hint": "任务表是本进程内存态，MCP 重启后丢失；历史日志在 workbench/.run/mcp-tasks/"}
    log, total = _task_log(task, since)
    d = task.to_dict()
    d.update({"found": True, "logTail": log, "logOffset": total})
    if task.status == "done" and task.kind == "render":
        final = _final_mp4(task.slug)
        d["finalMp4"] = str(final) if final else None
    return d


def tool_list_tasks(args: dict[str, Any]) -> dict[str, Any]:
    with TASK_LOCK:
        items = [t.to_dict() for t in TASKS.values()]
    items.sort(key=lambda x: x["startedAt"], reverse=True)
    return {"count": len(items), "tasks": items[:30]}


# ---------------------------------------------------------------- 工具注册表
TOOLS: dict[str, dict[str, Any]] = {
    "kepu_list_episodes": {
        "fn": tool_list_episodes,
        "description": "列出剧集（slug/标题/赛道/时长/校验状态/是否已出片）。可按 pipeline(remotion|y2d) 与 published 过滤。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "最多返回条数，默认 40，上限 200"},
                "pipeline": {"type": "string", "enum": ["remotion", "y2d"]},
                "published": {"type": "boolean", "description": "true=只看已发布，false=只看未发布"},
            },
        },
    },
    "kepu_get_episode": {
        "fn": tool_get_episode,
        "description": "读取单个剧集的完整 script.json、帧级分镜时长、输出目录状态。scriptKind 区分 structured/essay/y2d 三种真实协议。",
        "inputSchema": {
            "type": "object",
            "properties": {"slug": {"type": "string"}},
            "required": ["slug"],
        },
    },
    "kepu_validate": {
        "fn": tool_validate,
        "description": "跑 scripts/core/validator.py 的静态预检。不传参数则全量校验所有 episodes/*/script.json。strict=true 时 warning 也算失败。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string"},
                "path": {"type": "string", "description": "直接指定 script.json 路径"},
                "strict": {"type": "boolean"},
            },
        },
    },
    "kepu_audit": {
        "fn": tool_audit,
        "description": "6 维爆款诊断（吸引力/张力/共鸣/代入感/卡点/数据准确性）+ 音画同步 at 关键词失配检查 + AGENTS.md §7 双平台铁律机械检查。",
        "inputSchema": {
            "type": "object",
            "properties": {"slug": {"type": "string"}},
            "required": ["slug"],
        },
    },
    "kepu_publish_info": {
        "fn": tool_publish_info,
        "description": "生成/回读双平台发布文案（out/<slug>/douyin_publish_info.txt），并校验 #标签 末尾半角空格是否保留（AGENTS.md §13.3）。",
        "inputSchema": {
            "type": "object",
            "properties": {"slug": {"type": "string"}},
            "required": ["slug"],
        },
    },
    "kepu_dashboard": {
        "fn": tool_dashboard,
        "description": "读三平台数据看板快照（抖音/视频号/公众号 播放、完播、2s跳出、涨粉与中位数诊断）。",
        "inputSchema": {
            "type": "object",
            "properties": {"date": {"type": "string", "description": "YYYY-MM-DD，缺省取最新"}},
        },
    },
    "kepu_trends": {
        "fn": tool_trends,
        "description": "读热点雷达缓存（episodes/.trends_cache.json）。uncovered=true 只看未拍过的。会回报缓存陈旧小时数。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "track": {"type": "string", "enum": ["all", "ai_tools", "ai_frontier", "extreme_science", "history_deep"]},
                "uncovered": {"type": "boolean"},
                "limit": {"type": "integer"},
            },
        },
    },
    "kepu_create_episode": {
        "fn": tool_create_episode,
        "description": "新建剧集目录并写入 starter script.json（scenes 为空，需随后 kepu_save_script 填充）。track/theme 会按真实枚举校验。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string"},
                "title": {"type": "string"},
                "shortTitle": {"type": "string"},
                "topic": {"type": "string"},
                "track": {"type": "string", "enum": list(VALID_TRACKS)},
                "format": {"type": "string", "enum": ["short", "deep"]},
                "theme": {"type": "string", "enum": list(VALID_THEMES)},
            },
            "required": ["slug", "title"],
        },
    },
    "kepu_save_script": {
        "fn": tool_save_script,
        "description": "原子写入 script.json 并立即返回校验结果 + 平台铁律 + 音画同步问题。slug 必须与目录一致。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string"},
                "script": {"type": "object", "description": "完整 script.json 对象"},
            },
            "required": ["slug", "script"],
        },
    },
    "kepu_fetch_broll": {
        "fn": tool_fetch_broll,
        "description": "从 Wikimedia Commons 拉取并转码 1080x1920 30fps 实拍 B-roll。检索词用 1~2 个英文高频短词。返回 taskId。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string"},
                "queries": {"type": "array", "items": {"type": "string"}},
                "count": {"type": "integer", "description": "默认 4，上限 8"},
            },
            "required": ["slug"],
        },
    },
    "kepu_render": {
        "fn": tool_render,
        "description": "启动渲染（异步，返回 taskId）。commercial=true 走商业级 B-roll 渲染器，会先拦截不支持的 4 类以外分镜。essay 型 script 默认拒绝，需 force=true。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string"},
                "commercial": {"type": "boolean"},
                "force_tts": {"type": "boolean"},
                "keep_dry": {"type": "boolean"},
                "no_qc": {"type": "boolean"},
                "bgm": {"type": "string"},
                "theme": {"type": "string", "enum": list(VALID_THEMES)},
                "force": {"type": "boolean"},
            },
            "required": ["slug"],
        },
    },
    "kepu_task_status": {
        "fn": tool_task_status,
        "description": "轮询任务状态与增量日志。since=上次返回的 logOffset 可只取新增部分。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "taskId": {"type": "string"},
                "since": {"type": "integer"},
            },
            "required": ["taskId"],
        },
    },
    "kepu_list_tasks": {
        "fn": tool_list_tasks,
        "description": "列出本进程启动过的所有渲染/B-roll 任务。",
        "inputSchema": {"type": "object", "properties": {}},
    },
}


# ---------------------------------------------------------------- JSON-RPC
def _ok(msg_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _err(msg_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def _handle(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "initialize":
        return _ok(msg_id, {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
        })
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "ping":
        return _ok(msg_id, {})
    if method == "tools/list":
        return _ok(msg_id, {
            "tools": [
                {"name": name, "description": spec["description"], "inputSchema": spec["inputSchema"]}
                for name, spec in TOOLS.items()
            ]
        })
    if method == "tools/call":
        name = params.get("name")
        spec = TOOLS.get(name or "")
        if spec is None:
            return _err(msg_id, -32602, f"未知工具 {name!r}")
        try:
            value = spec["fn"](params.get("arguments") or {})
            return _ok(msg_id, {
                "content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False, indent=1)}],
                "isError": False,
            })
        except Exception as exc:  # noqa: BLE001
            return _ok(msg_id, {
                "content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}],
                "isError": True,
            })
    if msg_id is None:
        return None
    return _err(msg_id, -32601, f"未实现的方法 {method!r}")


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            sys.stdout.write(json.dumps(_err(None, -32700, "JSON 解析失败")) + "\n")
            sys.stdout.flush()
            continue
        resp = _handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
