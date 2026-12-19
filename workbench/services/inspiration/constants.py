"""Constants, enums, and security limits for Inspiration Hub I1."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, FrozenSet, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
DEFAULT_INBOX_DIR = REPO_ROOT / "inbox"
DEFAULT_INSPIRATION_DATA_DIR = REPO_ROOT / "data" / "inspiration"
DEFAULT_INSPIRATION_DB_PATH = DEFAULT_INSPIRATION_DATA_DIR / "inspiration.sqlite3"

# Security & scanner boundaries
MAX_FILE_BYTES: int = 50 * 1024 * 1024  # 50 MB
DEFAULT_DEBOUNCE_SEC: float = 2.0
HASH_CHUNK_BYTES: int = 1024 * 1024  # 1 MB streaming read
MAX_EXTRACT_TEXT_BYTES: int = 5 * 1024 * 1024  # 5 MB text extraction cap

SKIP_FILENAMES: FrozenSet[str] = frozenset({
    ".DS_Store",
    "Thumbs.db",
    "desktop.ini",
    "Icon\r",
})

SKIP_SUFFIXES: Tuple[str, ...] = (
    ".tmp",
    ".part",
    ".crdownload",
    ".swp",
    ".swo",
    ".bak",
    ".lock",
)

# Extension -> canonical file_type allowlist
EXT_TO_FILE_TYPE: Dict[str, str] = {
    "md": "markdown",
    "markdown": "markdown",
    "txt": "text",
    "json": "json",
    "html": "html",
    "htm": "html",
    "png": "image",
    "jpg": "image",
    "jpeg": "image",
    "webp": "image",
    "gif": "image",
    "pdf": "pdf",
    "docx": "docx",
    "url": "url_bookmark",
    "webloc": "url_bookmark",
}
ALLOWED_EXTENSIONS: FrozenSet[str] = frozenset(EXT_TO_FILE_TYPE.keys())

FILE_TYPES: Tuple[str, ...] = (
    "markdown",
    "text",
    "image",
    "pdf",
    "docx",
    "html",
    "json",
    "video",
    "url_bookmark",
    "other",
)
FILE_TYPE_SET: FrozenSet[str] = frozenset(FILE_TYPES)

SOURCE_TYPES: Tuple[str, ...] = (
    "inbox_file",
    "other_agent",
    "screenshot",
    "web_clip",
    "personal_note",
    "video_case",
    "manual_upload",
)
SOURCE_TYPE_SET: FrozenSet[str] = frozenset(SOURCE_TYPES)

PRIMARY_CATEGORIES: Tuple[str, ...] = (
    "unclassified",
    "market_signal",
    "content_topic",
    "workflow_method",
    "growth_strategy",
    "prompt_asset",
    "production_pack",
    "agent_collab",
    "visual_reference",
    "methodology",
    "other",
)
PRIMARY_CATEGORY_SET: FrozenSet[str] = frozenset(PRIMARY_CATEGORIES)

INGEST_STATUSES: Tuple[str, ...] = (
    "discovered",
    "extracted",
    "analyzing",
    "analyzed",
    "failed",
    "skipped_empty",
)
INGEST_STATUS_SET: FrozenSet[str] = frozenset(INGEST_STATUSES)

REVIEW_STATUSES: Tuple[str, ...] = (
    "unready",
    "pending_review",
    "adopted",
    "deferred",
    "rejected",
    "archived",
)
REVIEW_STATUS_SET: FrozenSet[str] = frozenset(REVIEW_STATUSES)

TRIGGER_SOURCES: Tuple[str, ...] = (
    "manual_api",
    "cli",
    "daemon_poll",
    "test",
)
TRIGGER_SOURCE_SET: FrozenSet[str] = frozenset(TRIGGER_SOURCES)

EMPTY_SHA256: str = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

EXT_TO_EXPECTED_MIME: Dict[str, Tuple[str, ...]] = {
    "md": ("text/markdown", "text/plain"),
    "markdown": ("text/markdown", "text/plain"),
    "txt": ("text/plain", "application/json"),
    "json": ("application/json", "text/plain"),
    "html": ("text/html", "text/plain"),
    "htm": ("text/html", "text/plain"),
    "png": ("image/png",),
    "jpg": ("image/jpeg",),
    "jpeg": ("image/jpeg",),
    "webp": ("image/webp",),
    "gif": ("image/gif",),
    "pdf": ("application/pdf",),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/zip"),
    "url": ("text/plain",),
    "webloc": ("application/xml", "text/xml", "text/plain"),
}
