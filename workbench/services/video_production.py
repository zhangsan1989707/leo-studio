"""S1.4.1 Video Production MVP service: unified task tracking, technical QC, and versioned delivery packs.

Design invariants:
- Reuses existing `episodes/<slug>/render.py` / Remotion / docu scripts without rewriting engines.
- Stores metadata in isolated `data/inspiration/inspiration.sqlite3` (zero writes to `data/growth.sqlite3`).
- Strictly separates 4 status axes:
    production_status | technical_qc_status | content_quality_status | publishing_status
- Every execution/archive writes to a new versioned directory `out/<slug>/deliveries/run_XXXX/`
  and never deletes or overwrites raw sources or previous historical deliveries.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from workbench.services.inspiration.constants import DEFAULT_INSPIRATION_DB_PATH, REPO_ROOT
    from workbench.services.inspiration.db import InspirationDB, apply_inspiration_migrations
except ModuleNotFoundError:
    from services.inspiration.constants import DEFAULT_INSPIRATION_DB_PATH, REPO_ROOT
    from services.inspiration.db import InspirationDB, apply_inspiration_migrations

FFPROBE_BIN = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
PYTHON_BIN = "/opt/homebrew/bin/python3.13"

ENGINE_TYPES = frozenset({"cinematic_v3", "remotion", "docu", "custom_script"})
TARGET_PLATFORMS = frozenset({"wechat_channels", "douyin", "wechat_mp", "all"})
SOURCE_TYPES = frozenset({"inspiration_asset", "article", "episode", "manual"})
CONTENT_QUALITY_STATUSES = frozenset({"unreviewed", "needs_optimization", "acceptable", "flagship"})
PUBLISHING_STATUSES = frozenset({"unpublished", "scheduled", "published", "archived"})

_SLUG_RE = re.compile(r"^[a-zA-Z0-9](?:[a-zA-Z0-9_-]{0,78}[a-zA-Z0-9])?$")
_ACTIVE_TASK_LOCK = threading.Lock()
_ACTIVE_TASK_IDS: set[str] = set()

# Artifacts copied (never moved) from out/<slug>/ into versioned delivery pack
_DELIVERY_PATTERNS = (
    "{slug}.mp4",
    "{slug}_final.mp4",
    "{slug}_music_only.mp4",
    "cover.png",
    "cover_shipinhao_3x4.png",
    "cover_shipinhao_4x3.png",
    "cover_shipinhao_6x7.png",
    "cover_1x1_preview.png",
    "cover.json",
    "push.txt",
    "douyin_publish_info.txt",
    "wechat_publish_info.txt",
    "timeline_v3.json",
    "timeline.json",
    "qc_grid_3x3.png",
    "qc_contact_sheet.jpg",
    "ORIGINALITY.md",
    "*.srt",
    "*.vtt",
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def get_video_tasks_db(db_path: Optional[Path] = None) -> InspirationDB:
    return InspirationDB(db_path or DEFAULT_INSPIRATION_DB_PATH)


def _validate_slug(slug: str) -> str:
    clean = str(slug or "").strip()
    if not _SLUG_RE.fullmatch(clean):
        raise ValueError(f"非法 slug: {slug!r}（仅允许字母、数字、下划线、短横线）")
    return clean


def _find_primary_video(d: Path, slug: str) -> Optional[Path]:
    for name in (f"{slug}.mp4", f"{slug}_final.mp4"):
        cand = d / name
        if cand.is_file():
            return cand
    mp4s = sorted(p for p in d.glob("*.mp4") if "music_only" not in p.name)
    return mp4s[0] if mp4s else None


def _probe_video(video_path: Path) -> Dict[str, Any]:
    """Run real ffprobe verification on a video file."""
    try:
        proc = subprocess.run(
            [
                FFPROBE_BIN,
                "-v", "error",
                "-print_format", "json",
                "-show_format",
                "-show_streams",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except Exception as exc:
        return {"ok": False, "error": f"ffprobe invoke failed: {type(exc).__name__}: {exc}"}

    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or "ffprobe returned non-zero").strip()[:400]}

    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        return {"ok": False, "error": f"ffprobe JSON parse error: {exc}"}

    streams = data.get("streams") or []
    fmt = data.get("format") or {}
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v_stream is None:
        return {"ok": False, "error": "No video stream found"}

    # Parse fps safely (e.g. "30/1")
    fps_raw = str(v_stream.get("r_frame_rate") or "0/1")
    fps = 0.0
    if "/" in fps_raw:
        num, den = fps_raw.split("/", 1)
        try:
            fps = round(float(num) / float(den), 2) if float(den) > 0 else 0.0
        except ValueError:
            fps = 0.0
    else:
        try:
            fps = round(float(fps_raw), 2)
        except ValueError:
            fps = 0.0

    duration_sec = 0.0
    try:
        duration_sec = round(float(fmt.get("duration") or v_stream.get("duration") or 0.0), 3)
    except (TypeError, ValueError):
        duration_sec = 0.0

    size_bytes = int(fmt.get("size") or video_path.stat().st_size)

    return {
        "ok": True,
        "file_name": video_path.name,
        "size_bytes": size_bytes,
        "size_mb": round(size_bytes / (1024 * 1024), 2),
        "duration_sec": duration_sec,
        "video_codec": v_stream.get("codec_name"),
        "width": int(v_stream.get("width") or 0),
        "height": int(v_stream.get("height") or 0),
        "fps": fps,
        "has_audio": a_stream is not None,
        "audio_codec": a_stream.get("codec_name") if a_stream else None,
        "audio_sample_rate": a_stream.get("sample_rate") if a_stream else None,
        "audio_channels": a_stream.get("channels") if a_stream else None,
    }


def run_technical_qc(delivery_dir: Path, slug: str, *, require_music_only: bool = False) -> Dict[str, Any]:
    """Run automated technical QC over a delivery directory and save `qc_report.json`."""
    checks: List[Dict[str, Any]] = []
    errors: List[str] = []
    warnings: List[str] = []

    video_path = _find_primary_video(delivery_dir, slug)
    probe: Dict[str, Any] = {}
    if video_path is None:
        errors.append("缺少主视频成片 (.mp4)")
        checks.append({"name": "primary_video_exists", "status": "failed", "detail": "No .mp4 found"})
    else:
        probe = _probe_video(video_path)
        if not probe.get("ok"):
            errors.append(f"视频无法解码: {probe.get('error')}")
            checks.append({"name": "video_decodable", "status": "failed", "detail": probe.get("error")})
        else:
            checks.append({
                "name": "video_decodable",
                "status": "passed",
                "detail": f"{probe['video_codec']} {probe['width']}x{probe['height']} @ {probe['fps']}fps, {probe['duration_sec']}s, {probe['size_mb']}MB",
            })
            if probe["duration_sec"] < 5.0:
                errors.append(f"视频时长过短 ({probe['duration_sec']}s < 5s)")
                checks.append({"name": "duration_check", "status": "failed", "detail": f"{probe['duration_sec']}s"})
            else:
                checks.append({"name": "duration_check", "status": "passed", "detail": f"{probe['duration_sec']}s"})

            if probe["width"] <= 0 or probe["height"] <= 0:
                errors.append("视频分辨率异常")
            if not probe.get("has_audio"):
                errors.append("缺少音轨 (audio stream missing)")
                checks.append({"name": "audio_stream", "status": "failed", "detail": "No audio stream"})
            else:
                checks.append({
                    "name": "audio_stream",
                    "status": "passed",
                    "detail": f"{probe.get('audio_codec')} {probe.get('audio_sample_rate')}Hz {probe.get('audio_channels')}ch",
                })

    # Required supporting artifacts
    cover_files = [n for n in ("cover.png", "cover_shipinhao_3x4.png", "cover_shipinhao_4x3.png") if (delivery_dir / n).is_file()]
    if cover_files:
        checks.append({"name": "cover_exists", "status": "passed", "detail": ", ".join(cover_files)})
    else:
        errors.append("缺少封面图 (cover.png / cover_shipinhao_3x4.png)")
        checks.append({"name": "cover_exists", "status": "failed", "detail": "Missing"})

    copy_files = [n for n in ("push.txt", "douyin_publish_info.txt", "wechat_publish_info.txt") if (delivery_dir / n).is_file()]
    if copy_files:
        checks.append({"name": "publish_copy_exists", "status": "passed", "detail": ", ".join(copy_files)})
    else:
        errors.append("缺少发布文案 (push.txt / *_publish_info.txt)")
        checks.append({"name": "publish_copy_exists", "status": "failed", "detail": "Missing"})

    music_only = delivery_dir / f"{slug}_music_only.mp4"
    if music_only.is_file():
        checks.append({"name": "music_only_variant", "status": "passed", "detail": music_only.name})
    elif require_music_only:
        warnings.append("未找到纯音乐版视频")
        checks.append({"name": "music_only_variant", "status": "warning", "detail": "Missing"})

    sub_files = [p.name for p in delivery_dir.iterdir() if p.is_file() and p.name in ("timeline_v3.json", "timeline.json") or p.suffix in (".srt", ".vtt")]
    if sub_files:
        checks.append({"name": "subtitle_or_timeline", "status": "passed", "detail": ", ".join(sorted(sub_files))})
    else:
        warnings.append("未找到字幕或时间轴文件 (.srt/.vtt/timeline*.json)")
        checks.append({"name": "subtitle_or_timeline", "status": "warning", "detail": "Missing"})

    qc_sheet = [n for n in ("qc_grid_3x3.png", "qc_contact_sheet.jpg") if (delivery_dir / n).is_file()]
    if qc_sheet:
        checks.append({"name": "qc_contact_sheet", "status": "passed", "detail": ", ".join(qc_sheet)})
    else:
        warnings.append("未找到抽帧拼图 (qc_grid_3x3.png)")
        checks.append({"name": "qc_contact_sheet", "status": "warning", "detail": "Missing"})

    if errors:
        qc_status = "failed"
    elif warnings:
        qc_status = "warning"
    else:
        qc_status = "passed"

    report = {
        "schema_version": "video_tech_qc_v1",
        "slug": slug,
        "checked_at": _utc_now_iso(),
        "status": qc_status,
        "video_probe": probe,
        "checks": checks,
        "errors": errors,
        "warnings": warnings,
    }
    delivery_dir.mkdir(parents=True, exist_ok=True)
    (delivery_dir / "qc_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def _copy_outputs_to_delivery(src_out_dir: Path, delivery_dir: Path, slug: str) -> List[Dict[str, Any]]:
    """Copy (never move/delete) available artifacts from src_out_dir into versioned delivery_dir."""
    delivery_dir.mkdir(parents=True, exist_ok=True)
    copied: List[Path] = []
    seen_names: set[str] = set()

    if src_out_dir.is_dir():
        for pat in _DELIVERY_PATTERNS:
            rendered = pat.format(slug=slug)
            matches = list(src_out_dir.glob(rendered)) if "*" in rendered else [src_out_dir / rendered]
            for m in matches:
                if m.is_file() and m.name not in seen_names:
                    dst = delivery_dir / m.name
                    shutil.copy2(m, dst)
                    seen_names.add(m.name)
                    copied.append(dst)

    manifest_files: List[Dict[str, Any]] = []
    for p in sorted(copied, key=lambda x: x.name):
        manifest_files.append({
            "name": p.name,
            "size_bytes": p.stat().st_size,
            "kind": _classify_artifact(p.name),
        })
    return manifest_files


def _classify_artifact(name: str) -> str:
    low = name.lower()
    if low.endswith(".mp4"):
        return "music_only_video" if "music_only" in low else "primary_video"
    if "qc_grid" in low or "contact_sheet" in low:
        return "qc_sheet"
    if low.endswith((".png", ".jpg", ".jpeg", ".webp")):
        return "cover"
    if low.endswith((".srt", ".vtt")) or "timeline" in low:
        return "subtitle_timeline"
    if low in ("push.txt", "douyin_publish_info.txt", "wechat_publish_info.txt"):
        return "publish_copy"
    if low.endswith(".json"):
        return "metadata"
    return "document"


def _write_manifest(delivery_dir: Path, task: Dict[str, Any], run_id: str, attempt_num: int, files: List[Dict[str, Any]], qc_status: str) -> Dict[str, Any]:
    manifest = {
        "schema_version": "video_delivery_manifest_v1",
        "task_id": task["task_id"],
        "run_id": run_id,
        "attempt_num": attempt_num,
        "slug": task["slug"],
        "title": task["title"],
        "engine_type": task["engine_type"],
        "target_platform": task["target_platform"],
        "source": {
            "source_type": task.get("source_type"),
            "source_ref_id": task.get("source_ref_id"),
            "source_article_slug": task.get("source_article_slug"),
            "script_rel_path": task.get("script_rel_path"),
        },
        "technical_qc_status": qc_status,
        "created_at": _utc_now_iso(),
        "files": files,
    }
    (delivery_dir / "delivery_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def _resolve_script_rel_path(slug: str, repo_root: Path) -> Optional[str]:
    for cand in (
        f"episodes/{slug}/render.py",
        f"episodes/{slug}/script.json",
    ):
        if (repo_root / cand).is_file():
            return cand
    return None


def create_video_task(
    db: InspirationDB,
    *,
    slug: str,
    title: str,
    engine_type: str = "cinematic_v3",
    target_platform: str = "wechat_channels",
    source_type: str = "manual",
    source_ref_id: Optional[str] = None,
    source_article_slug: Optional[str] = None,
    topic_id: Optional[str] = None,
    script_rel_path: Optional[str] = None,
    config: Optional[Dict[str, Any]] = None,
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    clean_slug = _validate_slug(slug)
    clean_title = str(title or "").strip() or clean_slug
    if engine_type not in ENGINE_TYPES:
        raise ValueError(f"Invalid engine_type: {engine_type}")
    if target_platform not in TARGET_PLATFORMS:
        raise ValueError(f"Invalid target_platform: {target_platform}")
    if source_type not in SOURCE_TYPES:
        raise ValueError(f"Invalid source_type: {source_type}")

    root = Path(repo_root or REPO_ROOT).resolve()
    resolved_script = script_rel_path or _resolve_script_rel_path(clean_slug, root)
    task_id = f"vpt_{clean_slug}_{uuid.uuid4().hex[:6]}"
    now_iso = _utc_now_iso()

    with db.write_tx() as conn:
        existing = conn.execute("SELECT * FROM video_production_tasks WHERE slug = ?", (clean_slug,)).fetchone()
        if existing is not None:
            return dict(existing)

        # Backward-compatible INSERT: the `topic_id` column only exists after
        # migration 0004 (S1.4.5). A 0003-only DB (existing S1.4.1 create path)
        # must keep working without the migration applied.
        cols = [r[1] for r in conn.execute("PRAGMA table_info(video_production_tasks)").fetchall()]
        has_topic_id = "topic_id" in cols
        if has_topic_id:
            conn.execute(
                """
                INSERT INTO video_production_tasks (
                    task_id, slug, title, engine_type, target_platform,
                    source_type, source_ref_id, source_article_slug, topic_id, script_rel_path,
                    config_json, production_status, technical_qc_status,
                    content_quality_status, publishing_status,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', 'pending', 'unreviewed', 'unpublished', ?, ?)
                """,
                (
                    task_id,
                    clean_slug,
                    clean_title[:200],
                    engine_type,
                    target_platform,
                    source_type,
                    (source_ref_id or "").strip() or None,
                    (source_article_slug or "").strip() or None,
                    (topic_id or "").strip() or None,
                    resolved_script,
                    json.dumps(config or {}, ensure_ascii=False, sort_keys=True),
                    now_iso,
                    now_iso,
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO video_production_tasks (
                    task_id, slug, title, engine_type, target_platform,
                    source_type, source_ref_id, source_article_slug, script_rel_path,
                    config_json, production_status, technical_qc_status,
                    content_quality_status, publishing_status,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', 'pending', 'unreviewed', 'unpublished', ?, ?)
                """,
                (
                    task_id,
                    clean_slug,
                    clean_title[:200],
                    engine_type,
                    target_platform,
                    source_type,
                    (source_ref_id or "").strip() or None,
                    (source_article_slug or "").strip() or None,
                    resolved_script,
                    json.dumps(config or {}, ensure_ascii=False, sort_keys=True),
                    now_iso,
                    now_iso,
                ),
            )
        row = conn.execute("SELECT * FROM video_production_tasks WHERE task_id = ?", (task_id,)).fetchone()
        return dict(row)


def _prepare_next_run(db: InspirationDB, task_id: str, trigger_mode: str, command: Optional[List[str]], repo_root: Path) -> Tuple[Dict[str, Any], str, int, Path]:
    now_iso = _utc_now_iso()
    with db.write_tx() as conn:
        task_row = conn.execute("SELECT * FROM video_production_tasks WHERE task_id = ?", (task_id,)).fetchone()
        if task_row is None:
            raise KeyError(f"Task not found: {task_id}")
        task = dict(task_row)
        max_attempt = int(
            conn.execute("SELECT COALESCE(MAX(attempt_num), 0) FROM video_production_runs WHERE task_id = ?", (task_id,)).fetchone()[0]
        )
        attempt_num = max_attempt + 1
        run_id = f"vpr_{task['slug']}_r{attempt_num:04d}_{uuid.uuid4().hex[:4]}"
        rel_delivery = f"out/{task['slug']}/deliveries/run_{attempt_num:04d}"
        delivery_dir = (repo_root / rel_delivery).resolve()

        conn.execute(
            """
            INSERT INTO video_production_runs (
                run_id, task_id, attempt_num, trigger_mode, production_status,
                technical_qc_status, delivery_dir, command_json, started_at
            ) VALUES (?, ?, ?, ?, 'running', 'pending', ?, ?, ?)
            """,
            (run_id, task_id, attempt_num, trigger_mode, rel_delivery, json.dumps(command) if command else None, now_iso),
        )
        conn.execute(
            """
            UPDATE video_production_tasks
            SET production_status = 'running',
                run_count = ?,
                latest_run_id = ?,
                last_error = NULL,
                updated_at = ?
            WHERE task_id = ?
            """,
            (attempt_num, run_id, now_iso, task_id),
        )
    return task, run_id, attempt_num, delivery_dir


def archive_existing_output(
    db: InspirationDB,
    task_id: str,
    *,
    repo_root: Optional[Path] = None,
    src_out_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Package existing `out/<slug>/` outputs into a new versioned delivery directory and run real QC."""
    root = Path(repo_root or REPO_ROOT).resolve()
    task, run_id, attempt_num, delivery_dir = _prepare_next_run(db, task_id, "archive_existing", None, root)
    slug = str(task["slug"])
    source_dir = Path(src_out_dir).resolve() if src_out_dir else (root / "out" / slug)

    try:
        files = _copy_outputs_to_delivery(source_dir, delivery_dir, slug)
        qc = run_technical_qc(delivery_dir, slug, require_music_only=False)
        files.append({"name": "qc_report.json", "size_bytes": (delivery_dir / "qc_report.json").stat().st_size, "kind": "metadata"})
        manifest = _write_manifest(delivery_dir, task, run_id, attempt_num, files, qc["status"])
        # Production completion is decoupled from QC status (missing cover/audio fails QC, not archive run)
        prod_status = "completed"
        rel_delivery = f"out/{slug}/deliveries/run_{attempt_num:04d}"
        now_iso = _utc_now_iso()

        with db.write_tx() as conn:
            conn.execute(
                """
                UPDATE video_production_runs
                SET production_status = ?, technical_qc_status = ?, exit_code = 0,
                    qc_report_json = ?, manifest_json = ?, finished_at = ?
                WHERE run_id = ?
                """,
                (
                    prod_status,
                    qc["status"],
                    json.dumps(qc, ensure_ascii=False),
                    json.dumps(manifest, ensure_ascii=False),
                    now_iso,
                    run_id,
                ),
            )
            conn.execute(
                """
                UPDATE video_production_tasks
                SET production_status = ?, technical_qc_status = ?,
                    latest_delivery_dir = ?, last_error = NULL, updated_at = ?
                WHERE task_id = ?
                """,
                (prod_status, qc["status"], rel_delivery, now_iso, task_id),
            )
        return {"ok": True, "task_id": task_id, "run_id": run_id, "attempt_num": attempt_num, "delivery_dir": rel_delivery, "qc": qc, "manifest": manifest}
    except Exception as exc:
        now_iso = _utc_now_iso()
        err = f"{type(exc).__name__}: {exc}"
        with db.write_tx() as conn:
            conn.execute(
                "UPDATE video_production_runs SET production_status = 'failed', technical_qc_status = 'failed', error_summary = ?, finished_at = ? WHERE run_id = ?",
                (err[:500], now_iso, run_id),
            )
            conn.execute(
                "UPDATE video_production_tasks SET production_status = 'failed', technical_qc_status = 'failed', last_error = ?, updated_at = ? WHERE task_id = ?",
                (err[:500], now_iso, task_id),
            )
        raise


def execute_production_task(
    db: InspirationDB,
    task_id: str,
    *,
    repo_root: Optional[Path] = None,
    timeout_sec: int = 360,
) -> Dict[str, Any]:
    """Execute the task's existing render script into a NEW versioned delivery dir and run technical QC."""
    root = Path(repo_root or REPO_ROOT).resolve()
    with _ACTIVE_TASK_LOCK:
        if task_id in _ACTIVE_TASK_IDS:
            raise RuntimeError(f"Task {task_id} is already running")
        _ACTIVE_TASK_IDS.add(task_id)

    try:
        with db.read_conn() as conn:
            row = conn.execute("SELECT * FROM video_production_tasks WHERE task_id = ?", (task_id,)).fetchone()
        if row is None:
            raise KeyError(f"Task not found: {task_id}")
        slug = str(row["slug"])
        engine_type = str(row["engine_type"])
        script_rel = str(row["script_rel_path"] or _resolve_script_rel_path(slug, root) or "")
        script_abs = (root / script_rel).resolve()
        if not script_rel or not script_abs.is_file() or not script_abs.is_relative_to(root):
            raise FileNotFoundError(f"Render script not found for {slug}: {script_rel}")

        if engine_type in ("cinematic_v3", "custom_script") and script_rel.endswith(".py"):
            cmd = [PYTHON_BIN, str(script_abs)]
        elif engine_type == "remotion" and script_rel.endswith(".json"):
            cmd = [PYTHON_BIN, str(root / "scripts" / "pipeline.py"), "render", str(script_abs)]
        else:
            cmd = [PYTHON_BIN, str(script_abs)]

        task, run_id, attempt_num, delivery_dir = _prepare_next_run(db, task_id, "render", cmd, root)
        rel_delivery = f"out/{slug}/deliveries/run_{attempt_num:04d}"

        try:
            proc = subprocess.run(
                cmd,
                cwd=str(root),
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
            log_tail = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[-3000:]
            if proc.returncode != 0:
                now_iso = _utc_now_iso()
                err_msg = f"Render exited with code {proc.returncode}"
                with db.write_tx() as conn:
                    conn.execute(
                        "UPDATE video_production_runs SET production_status = 'failed', technical_qc_status = 'failed', exit_code = ?, error_summary = ?, log_tail = ?, finished_at = ? WHERE run_id = ?",
                        (proc.returncode, err_msg, log_tail, now_iso, run_id),
                    )
                    conn.execute(
                        "UPDATE video_production_tasks SET production_status = 'failed', last_error = ?, updated_at = ? WHERE task_id = ?",
                        (f"{err_msg}: {log_tail[-240:]}", now_iso, task_id),
                    )
                return {"ok": False, "task_id": task_id, "run_id": run_id, "exit_code": proc.returncode, "error": err_msg, "log_tail": log_tail}

            files = _copy_outputs_to_delivery(root / "out" / slug, delivery_dir, slug)
            qc = run_technical_qc(delivery_dir, slug, require_music_only=False)
            files.append({"name": "qc_report.json", "size_bytes": (delivery_dir / "qc_report.json").stat().st_size, "kind": "metadata"})
            manifest = _write_manifest(delivery_dir, task, run_id, attempt_num, files, qc["status"])
            now_iso = _utc_now_iso()
            with db.write_tx() as conn:
                conn.execute(
                    """
                    UPDATE video_production_runs
                    SET production_status = 'completed', technical_qc_status = ?, exit_code = 0,
                        qc_report_json = ?, manifest_json = ?, log_tail = ?, finished_at = ?
                    WHERE run_id = ?
                    """,
                    (
                        qc["status"],
                        json.dumps(qc, ensure_ascii=False),
                        json.dumps(manifest, ensure_ascii=False),
                        log_tail,
                        now_iso,
                        run_id,
                    ),
                )
                conn.execute(
                    """
                    UPDATE video_production_tasks
                    SET production_status = 'completed', technical_qc_status = ?,
                        latest_delivery_dir = ?, last_error = NULL, updated_at = ?
                    WHERE task_id = ?
                    """,
                    (qc["status"], rel_delivery, now_iso, task_id),
                )
            return {"ok": True, "task_id": task_id, "run_id": run_id, "attempt_num": attempt_num, "delivery_dir": rel_delivery, "qc": qc, "manifest": manifest}
        except Exception as exc:
            now_iso = _utc_now_iso()
            err_msg = f"{type(exc).__name__}: {exc}"
            with db.write_tx() as conn:
                conn.execute(
                    "UPDATE video_production_runs SET production_status = 'failed', technical_qc_status = 'failed', error_summary = ?, finished_at = ? WHERE run_id = ?",
                    (err_msg[:500], now_iso, run_id),
                )
                conn.execute(
                    "UPDATE video_production_tasks SET production_status = 'failed', last_error = ?, updated_at = ? WHERE task_id = ?",
                    (err_msg[:500], now_iso, task_id),
                )
            return {"ok": False, "task_id": task_id, "run_id": run_id, "error": err_msg}
    finally:
        with _ACTIVE_TASK_LOCK:
            _ACTIVE_TASK_IDS.discard(task_id)


def update_content_quality(
    db: InspirationDB,
    task_id: str,
    *,
    status: str,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    """Update subjective content quality status independently (never alters production_status)."""
    st = str(status or "").strip().lower()
    if st not in CONTENT_QUALITY_STATUSES:
        raise ValueError(f"Invalid content_quality_status: {status}")
    now_iso = _utc_now_iso()
    with db.write_tx() as conn:
        row = conn.execute("SELECT task_id FROM video_production_tasks WHERE task_id = ?", (task_id,)).fetchone()
        if row is None:
            raise KeyError(f"Task not found: {task_id}")
        conn.execute(
            "UPDATE video_production_tasks SET content_quality_status = ?, content_quality_notes = ?, updated_at = ? WHERE task_id = ?",
            (st, (notes or "").strip() or None, now_iso, task_id),
        )
        return dict(conn.execute("SELECT * FROM video_production_tasks WHERE task_id = ?", (task_id,)).fetchone())


def update_publishing_status(db: InspirationDB, task_id: str, *, status: str) -> Dict[str, Any]:
    st = str(status or "").strip().lower()
    if st not in PUBLISHING_STATUSES:
        raise ValueError(f"Invalid publishing_status: {status}")
    now_iso = _utc_now_iso()
    with db.write_tx() as conn:
        row = conn.execute("SELECT task_id FROM video_production_tasks WHERE task_id = ?", (task_id,)).fetchone()
        if row is None:
            raise KeyError(f"Task not found: {task_id}")
        conn.execute(
            "UPDATE video_production_tasks SET publishing_status = ?, updated_at = ? WHERE task_id = ?",
            (st, now_iso, task_id),
        )
        return dict(conn.execute("SELECT * FROM video_production_tasks WHERE task_id = ?", (task_id,)).fetchone())


def list_video_tasks(db: InspirationDB) -> Dict[str, Any]:
    if not db.db_path.is_file():
        return {"initialized": False, "summary": {"total": 0, "completed": 0, "qc_passed": 0, "needs_optimization": 0}, "items": []}
    with db.read_conn() as conn:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='video_production_tasks'"
        ).fetchone()
        if not has_tbl:
            return {"initialized": False, "summary": {"total": 0, "completed": 0, "qc_passed": 0, "needs_optimization": 0}, "items": []}
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM video_production_tasks ORDER BY updated_at DESC, created_at DESC"
            ).fetchall()
        ]
        summary = {
            "total": len(rows),
            "completed": sum(1 for r in rows if r["production_status"] == "completed"),
            "qc_passed": sum(1 for r in rows if r["technical_qc_status"] == "passed"),
            "needs_optimization": sum(1 for r in rows if r["content_quality_status"] == "needs_optimization"),
        }
        return {"initialized": True, "summary": summary, "items": rows}


def get_video_task_detail(db: InspirationDB, task_id: str) -> Optional[Dict[str, Any]]:
    if not db.db_path.is_file():
        return None
    with db.read_conn() as conn:
        task_row = conn.execute("SELECT * FROM video_production_tasks WHERE task_id = ?", (task_id,)).fetchone()
        if task_row is None:
            return None
        runs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM video_production_runs WHERE task_id = ? ORDER BY attempt_num DESC",
                (task_id,),
            ).fetchall()
        ]
    for run in runs:
        run["qc_report"] = json.loads(run["qc_report_json"]) if run.get("qc_report_json") else None
        run["manifest"] = json.loads(run["manifest_json"]) if run.get("manifest_json") else None
    return {
        "task": dict(task_row),
        "runs": runs,
    }


def apply_video_task_migrations(db: Optional[InspirationDB] = None) -> List[str]:
    target = db or get_video_tasks_db()
    return apply_inspiration_migrations(target)
