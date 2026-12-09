"""WeChat Official Account (mp) background task launcher and credential status service."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
WORKBENCH_DIR = Path(__file__).resolve().parent.parent

if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))
if str(ROOT_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "scripts"))

from mp import pipeline as mp_pipe  # noqa: E402
from services.articles import invalidate_article_cache  # noqa: E402
from services.episodes import _invalidate_summary_cache  # noqa: E402
from services.tasks import TaskRecord, start_task  # noqa: E402

MP_PYTHON = "/opt/homebrew/bin/python3.13" if Path("/opt/homebrew/bin/python3.13").exists() else sys.executable
MP_ENTRY = str(ROOT_DIR / "scripts" / "mp" / "pipeline.py")


def get_mp_status() -> dict[str, Any]:
    env, src = mp_pipe.resolve_mp_env()
    has_creds = bool(env.get("WECHAT_APPID") and env.get("WECHAT_SECRET"))
    return {
        "configured": has_creds,
        "envSource": str(src) if src else None,
        "mirrorDir": env.get("OBSIDIAN_MIRROR_DIR") or "",
    }


def launch_mp_build(slug: str, also_cover: bool = False) -> TaskRecord:
    cmd = [MP_PYTHON, MP_ENTRY, "build", slug]
    if also_cover:
        cmd.append("--cover")
    return start_task(
        "mp-build",
        slug,
        f"构建公众号 HTML · {slug}",
        cmd,
        on_complete=lambda _r, s=slug: invalidate_article_cache(s),
    )


def launch_mp_cover(slug: str) -> TaskRecord:
    cmd = [MP_PYTHON, MP_ENTRY, "cover", slug]
    return start_task(
        "mp-cover",
        slug,
        f"合成公众号双封面 · {slug}",
        cmd,
        on_complete=lambda _r, s=slug: invalidate_article_cache(s),
    )


def launch_mp_push(slug: str, dry_run: bool = False, force: bool = False) -> TaskRecord:
    cmd = [MP_PYTHON, MP_ENTRY, "push", slug]
    if dry_run:
        cmd.append("--dry-run")
    if force:
        cmd.append("--force")
    label = f"{'预演' if dry_run else '推送'}微信草稿箱 · {slug}"
    return start_task(
        "mp-push",
        slug,
        label,
        cmd,
        on_complete=lambda _r, s=slug: invalidate_article_cache(s),
    )


def launch_derive_from_episode(ep_slug: str, target_slug: str = "") -> TaskRecord:
    cmd = [MP_PYTHON, MP_ENTRY, "derive", "--from-episode", ep_slug]
    if target_slug:
        cmd.extend(["--slug", target_slug])
    return start_task(
        "mp-derive",
        target_slug or ep_slug,
        f"视频派生公众号 · {ep_slug}",
        cmd,
        on_complete=lambda _r: invalidate_article_cache(),
    )


def launch_derive_from_article(art_slug: str, target_slug: str = "") -> TaskRecord:
    cmd = [MP_PYTHON, MP_ENTRY, "derive", "--from-article", art_slug]
    if target_slug:
        cmd.extend(["--slug", target_slug])
    return start_task(
        "mp-derive",
        target_slug or art_slug,
        f"公众号派生视频 · {art_slug}",
        cmd,
        on_complete=lambda _r: (_invalidate_summary_cache(), invalidate_article_cache(art_slug)),
    )
