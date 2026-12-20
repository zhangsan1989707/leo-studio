#!/usr/bin/env python3
"""
leo-studio 公众号图文与贴图全自动管线 (scripts/mp/pipeline.py)

与 scripts/pipeline.py (Remotion)、scripts/y2d/pipeline.py (海外复刻) 三足鼎立：
- check   : 静态红线质检（标题/字数/内部词泄漏/AI味/配图密度/北京日历防撞车）
- cover   : 合成 1800x766 (2.35:1) 居中 1:1 安全区真实实拍封面 + 766x766 裁切预览图
- build   : 将 article.md 渲染为现代极简风微信合规 HTML（零 ul/li、内联浅灰 th、表格代码块）+ 可选 DOCX / Obsidian 镜像
- push    : 幂等推送微信公众号草稿箱（自动查重、上传封面与正文图、写入阅读原文与评论开关、回写 workspace_meta.json）
- derive  : 双向一题多吃派生（episode -> article / article -> episode）
- migrate : 将旧草稿目录一次性迁入标准 articles/<slug>/ 结构
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import mimetypes
import os
import re
import shutil
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
ARTICLES_DIR = ROOT_DIR / "articles"
EPISODES_DIR = ROOT_DIR / "episodes"
OUT_ARTICLES_DIR = ROOT_DIR / "out" / "articles"
PUBLIC_DIR = ROOT_DIR / "public"
SHARED_ASSETS_DIR = PUBLIC_DIR / "shared"
MP_ENV_PATH = ROOT_DIR / "config" / "mp" / ".env"
LEGACY_ENV_PATH = Path("/Users/USER/Desktop/My-Vault/07-文章/草稿/.env")
META_FILE = EPISODES_DIR / "workspace_meta.json"

BJT_TZ = timezone(timedelta(hours=8))
PST_TZ = timezone(timedelta(hours=-8))

WIKI_HEADERS = {
    "User-Agent": "WeChatArticleBot/2.0 (https://commons.wikimedia.org; educational editorial use)"
}

FORBIDDEN_LEAK_PATTERNS = [
    (r"资料来源[：:]", "正文中包含「资料来源：」，请移至 sources.md"),
    (r"发布前核验", "正文中包含「发布前核验」内部备注"),
    (r"内部备注", "正文中包含「内部备注」"),
    (r"/Users/[A-Za-z0-9_.-]+/", "正文中泄漏本地绝对路径"),
    (r"\bTODO\b", "正文中残留 TODO 占位符"),
]

_DEFAULT_AI_FLAVOR_WORDS = [
    "综上所述",
    "值得注意的是",
    "本质上",
    "这意味着",
    "总而言之",
    "不言而喻",
    "不可否认",
    "显而易见",
    "归根结底",
]


def _load_shared_ai_flavor_words() -> list[str]:
    scripts_dir = str(ROOT_DIR / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    try:
        from core.writing_audit import get_ai_cliche_words  # type: ignore

        return get_ai_cliche_words()
    except Exception:
        return list(_DEFAULT_AI_FLAVOR_WORDS)


AI_FLAVOR_WORDS = _load_shared_ai_flavor_words()

DEFAULT_COLLECTION_BY_TRACK = {
    "bigtech_capital": "#AI与硅谷算力深度",
    "ai_tools_config": "#Claude Code 实战",
}


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def load_env_file(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    try:
        if not path.is_file():
            return env
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return env
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def resolve_mp_env() -> tuple[dict[str, str], Path | None]:
    if MP_ENV_PATH.is_file():
        return load_env_file(MP_ENV_PATH), MP_ENV_PATH
    try:
        if LEGACY_ENV_PATH.is_file():
            return load_env_file(LEGACY_ENV_PATH), LEGACY_ENV_PATH
    except PermissionError:
        pass
    return {}, None


def load_article_bundle(slug: str) -> tuple[Path, dict[str, Any], str]:
    art_dir = ARTICLES_DIR / slug
    meta_path = art_dir / "article.json"
    md_path = art_dir / "article.md"
    if not meta_path.is_file():
        raise FileNotFoundError(f"找不到文章配置: {meta_path}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    md = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
    return art_dir, meta, md


def count_chinese_and_words(md: str) -> int:
    # 去掉 markdown 语法符号、图片链接与代码块围栏后统计阅读字数
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", md)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"```[a-zA-Z0-9_-]*", "", cleaned)
    cleaned = re.sub(r"[#>*`~|_\\-]+", " ", cleaned)
    cleaned = re.sub(r"\s+", "", cleaned)
    return len(cleaned)


def extract_md_images(md: str) -> list[str]:
    return [m.group(1).strip() for m in re.finditer(r"!\[[^\]]*\]\(([^)]+)\)", md)]


def resolve_image_path(art_dir: Path, rel_or_abs: str, topic_id: str = "") -> Path | None:
    if not rel_or_abs or rel_or_abs.startswith(("http://", "https://", "data:")):
        return None
    p = Path(rel_or_abs)
    if p.is_absolute() and p.is_file():
        return p
    cand = (art_dir / rel_or_abs).resolve()
    if cand.is_file():
        return cand
    cand2 = (art_dir / "assets" / rel_or_abs).resolve()
    if cand2.is_file():
        return cand2
    if topic_id:
        cand3 = (SHARED_ASSETS_DIR / topic_id / Path(rel_or_abs).name).resolve()
        if cand3.is_file():
            return cand3
    cand4 = (PUBLIC_DIR / rel_or_abs).resolve()
    if cand4.is_file():
        return cand4
    return None


def today_bjt_str() -> str:
    return datetime.now(BJT_TZ).strftime("%Y-%m-%d")


def _bjt_weekday_cn(date_str: str) -> str:
    try:
        wd = datetime.strptime(date_str, "%Y-%m-%d").weekday()
        return "周" + "一二三四五六日"[wd]
    except Exception:
        return ""


def collect_scheduled_dates(exclude_slug: str = "") -> dict[str, list[str]]:
    """收集所有未归档文章的北京日历排期（YYYY-MM-DD -> [slugs]），用于单日防撞车检测。"""
    archived_slugs: set[str] = set()
    if META_FILE.is_file():
        try:
            ws_meta = json.loads(META_FILE.read_text(encoding="utf-8"))
            articles_map = ws_meta.get("articles") if isinstance(ws_meta, dict) else {}
            if isinstance(articles_map, dict):
                for s, info in articles_map.items():
                    if isinstance(info, dict) and info.get("status") == "archived":
                        archived_slugs.add(s)
        except Exception:
            pass

    by_date: dict[str, list[str]] = {}
    if ARTICLES_DIR.is_dir():
        for aj in sorted(ARTICLES_DIR.glob("*/article.json")):
            s = aj.parent.name
            if s == exclude_slug or s in archived_slugs:
                continue
            try:
                data = json.loads(aj.read_text(encoding="utf-8"))
                if str(data.get("targetPlatform") or "wechat_mp") == "toutiao":
                    continue
                d = str(data.get("scheduleDateBjt") or "").strip()
                if d:
                    by_date.setdefault(d, []).append(s)
            except Exception:
                continue
    return by_date


def collect_pushed_dates(exclude_slug: str = "") -> dict[str, list[dict[str, str]]]:
    """从 workspace_meta.json 收集各北京自然日已推送草稿箱的记录，防止漏填 scheduleDateBjt 导致同日超发。"""
    by_date: dict[str, list[dict[str, str]]] = {}
    if not META_FILE.is_file():
        return by_date
    try:
        ws_meta = json.loads(META_FILE.read_text(encoding="utf-8"))
        articles_map = ws_meta.get("articles") if isinstance(ws_meta, dict) else {}
        if not isinstance(articles_map, dict):
            return by_date
        for s, info in articles_map.items():
            if s == exclude_slug or not isinstance(info, dict):
                continue
            pushed_at = str(info.get("pushedAtBjt") or "").strip()
            m = re.match(r"(\d{4}-\d{2}-\d{2})", pushed_at)
            if m:
                by_date.setdefault(m.group(1), []).append(
                    {"slug": s, "title": str(info.get("pushedTitle") or s), "pushedAtBjt": pushed_at}
                )
    except Exception:
        pass
    return by_date

