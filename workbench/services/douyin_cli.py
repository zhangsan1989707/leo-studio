"""Douyin official CLI binary discovery, JSON runner, and publish/schedule job launchers."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
WORKBENCH_DIR = Path(__file__).resolve().parent.parent
if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))

from services.episodes import (  # noqa: E402
    _build_structured_publish_copy,
    _find_episode_script,
    _invalidate_summary_cache,
    _resolve_remotion_cover,
    _resolve_y2d_covers,
)
from services.douyin_scheduler import build_douyin_publish_cmd as _build_douyin_publish_cmd  # noqa: E402
from services.storage import (  # noqa: E402
    load_workspace_meta as _load_workspace_meta,
    resolve_out_dir as _resolve_out_dir,
    update_workspace_meta as _update_workspace_meta,
)
from services.tasks import TaskRecord, start_task as _start_task  # noqa: E402

Y2D_PYTHON = "/opt/homebrew/bin/python3.13" if Path("/opt/homebrew/bin/python3.13").exists() else sys.executable


def _resolve_douyin_cli() -> str | None:
    env_bin = os.environ.get("DOUYIN_OPEN_CLI_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return env_bin
    home_bin = Path.home() / ".local" / "bin" / "douyin-open-cli"
    if home_bin.is_file():
        return str(home_bin)
    return shutil.which("douyin-open-cli")


def _run_douyin_cli_json(args: list[str], timeout: int = 30) -> tuple[int, dict[str, Any], str]:
    cli_bin = _resolve_douyin_cli()
    if not cli_bin:
        return 127, {}, "未安装 douyin-open-cli（请先运行官方安装脚本至 ~/.local/bin/douyin-open-cli）"
    proc = subprocess.run([cli_bin, *args], capture_output=True, text=True, timeout=timeout)
    raw = (proc.stdout or "").strip()
    parsed: dict[str, Any] = {}
    if raw:
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            for line in reversed(raw.splitlines()):
                line = line.strip()
                if line.startswith("{") and line.endswith("}"):
                    try:
                        parsed = json.loads(line)
                        break
                    except Exception:
                        pass
    return proc.returncode, parsed, (proc.stderr or "").strip()


# _organize_out_directories 由 services.storage 导入



def _launch_douyin_publish_job(slug: str, pipeline: str, body: dict[str, Any], scheduled: bool = False) -> TaskRecord:
    out_dir, _, _, _ = _resolve_out_dir(slug)
    final_mp4 = out_dir / f"{slug}_final.mp4"
    if not final_mp4.is_file() and pipeline == "y2d" and out_dir.is_dir():
        cands = sorted(out_dir.glob("*_final.mp4")) or sorted(out_dir.glob("*.mp4"))
        if cands:
            final_mp4 = cands[0]
    if not final_mp4.is_file():
        raise FileNotFoundError("未找到已渲染成片 _final.mp4，请先渲染成片")

    text = str(body.get("text") or "")
    if not text.strip():
        raise ValueError("投稿文案不能为空")
    if len(text) > 1000:
        raise ValueError(f"投稿文案共 {len(text)} 字，超出抖音 1000 字上限")

    use_cover = bool(body.get("useCover", True))
    cover_name = str(body.get("coverName") or "").strip()
    cover_path: Path | None = None
    if use_cover:
        if cover_name:
            cand = (out_dir / Path(cover_name).name).resolve()
            if cand.is_relative_to(out_dir.resolve()) and cand.is_file():
                cover_path = cand
        if cover_path is None:
            if pipeline == "y2d":
                c_primary, _ = _resolve_y2d_covers(out_dir, slug)
                custom_cov = _resolve_remotion_cover(out_dir, slug)
                if custom_cov.is_file() and (c_primary is None or custom_cov.stat().st_mtime_ns >= c_primary.stat().st_mtime_ns):
                    cover_path = custom_cov
                else:
                    cover_path = c_primary
            else:
                cand_cov = _resolve_remotion_cover(out_dir, slug)
                if cand_cov.is_file():
                    cover_path = cand_cov

    cover_tsp_raw = body.get("coverTsp")
    cover_tsp: float | None = None
    if not use_cover and cover_tsp_raw is not None and str(cover_tsp_raw).strip() != "":
        cover_tsp = max(0.0, float(cover_tsp_raw))

    private_status = int(body.get("privateStatus", 0))
    if private_status not in (0, 1, 2):
        private_status = 0
    comment_text = str(body.get("comment") or body.get("commentText") or "").strip()
    auto_archive = bool(body.get("autoArchive", True))
    dry_run = bool(body.get("dryRun", False))

    cmd = _build_douyin_publish_cmd(
        python_bin=Y2D_PYTHON,
        slug=slug,
        final_mp4=final_mp4,
        text=text,
        cover_path=cover_path,
        cover_tsp=cover_tsp,
        private_status=private_status,
        comment_text=comment_text,
        auto_archive=auto_archive,
        dry_run=dry_run,
    )
    prefix = "定时抖音CLI投稿" if scheduled else ("抖音CLI预演" if dry_run else "抖音CLI投稿")
    return _start_task("douyin-publish", slug, f"{prefix} · {slug}", cmd)


def _trigger_scheduled_douyin_job(job: dict[str, Any]) -> str:
    slug = str(job.get("slug") or "").strip()
    sp, pipeline = _find_episode_script(slug)
    if not sp:
        raise FileNotFoundError(f"找不到剧集 {slug}")
    rec = _launch_douyin_publish_job(slug, pipeline, job.get("payload") or {}, scheduled=True)
    return rec.id


