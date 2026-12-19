"""Read-only content inspection, MIME sniffing, empty-skeleton detection, and I1 extraction.

Supports:
- Extracting directly from an already-read bounded byte buffer (zero double open, TOCTOU-safe)
- Markdown / TXT / JSON / HTML basic text & metadata extraction (pure stdlib)
- Image basic metadata extraction via Pillow from BytesIO
- PDF / DOCX magic-byte verification (deep text extraction deferred to I2)
Never modifies any source file on disk.
"""

from __future__ import annotations

import io
import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..constants import (
    EXT_TO_EXPECTED_MIME,
    MAX_EXTRACT_TEXT_BYTES,
)

_URL_RE = re.compile(r"https?://[^\s\)\]>\"']+")
_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


@dataclass(frozen=True)
class ExtractedPayload:
    extractor_name: str
    extractor_version: str
    extracted_text: str
    char_count: int
    title_hint: Optional[str]
    metadata: Dict[str, Any] = field(default_factory=dict)


class _TextHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: List[str] = []
        self.text_parts: List[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:  # type: ignore[override]
        t = tag.lower()
        if t in ("script", "style", "noscript"):
            self._skip_depth += 1
        elif t == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript") and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        cleaned = data.strip()
        if not cleaned:
            return
        if self._in_title:
            self.title_parts.append(cleaned)
        self.text_parts.append(cleaned)


def _decode_text_safe(raw: bytes) -> Tuple[str, str]:
    """Decode bytes safely without raising on legacy encodings."""
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8-replace"


def _is_semantic_empty_json(obj: Any) -> bool:
    """Return True if a parsed JSON value contains only empty strings/lists/dicts/nulls."""
    if obj is None:
        return True
    if isinstance(obj, (bool, int, float)):
        return False
    if isinstance(obj, str):
        return len(obj.strip()) == 0
    if isinstance(obj, list):
        return all(_is_semantic_empty_json(item) for item in obj)
    if isinstance(obj, dict):
        return all(_is_semantic_empty_json(val) for val in obj.values())
    return False


def sniff_mime_from_header(header: bytes, file_ext: str) -> str:
    """Sniff MIME type using file magic bytes first, then text heuristics."""
    if not header:
        return "application/x-empty"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if header.startswith(b"GIF87a") or header.startswith(b"GIF89a"):
        return "image/gif"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "image/webp"
    if header.startswith(b"%PDF-"):
        return "application/pdf"
    if header.startswith(b"PK\x03\x04"):
        if file_ext == "docx":
            return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        return "application/zip"

    sample = header[:2048]
    if b"\x00" in sample:
        return "application/octet-stream"

    text_head, _ = _decode_text_safe(sample)
    stripped = text_head.lstrip()
    low = stripped[:256].lower()

    if stripped.startswith(("{", "[")):
        return "application/json"
    if low.startswith(("<!doctype html", "<html", "<head", "<body")):
        return "text/html"
    if low.startswith("<?xml") or low.startswith("<!doctype plist"):
        return "application/xml"
    if file_ext in ("md", "markdown"):
        return "text/markdown"
    return "text/plain"


def sniff_mime_and_verify(file_ext: str, header: bytes) -> Tuple[str, bool]:
    """Return (detected_mime, mime_verified) checking magic/content vs extension allowlist."""
    detected = sniff_mime_from_header(header, file_ext)
    if detected == "application/x-empty":
        return detected, True
    expected = EXT_TO_EXPECTED_MIME.get(file_ext, ())
    if not expected:
        return detected, False
    return detected, detected in expected


def detect_empty_content(
    *,
    file_size_bytes: int,
    file_ext: str,
    sample_bytes: bytes,
) -> Tuple[bool, Optional[str]]:
    """Detect 0-byte, whitespace-only, or semantically empty JSON skeleton files."""
    if file_size_bytes == 0:
        return True, "zero_byte"

    if file_ext in ("png", "jpg", "jpeg", "webp", "gif", "pdf", "docx"):
        return False, None

    if file_size_bytes <= 65536 and sample_bytes:
        text, _ = _decode_text_safe(sample_bytes)
        stripped = text.strip()
        if not stripped:
            return True, "whitespace_only"
        if stripped.startswith(("{", "[")):
            try:
                parsed = json.loads(stripped)
                if _is_semantic_empty_json(parsed):
                    return True, "empty_json_skeleton"
            except json.JSONDecodeError:
                pass
    return False, None


def _derive_title_from_stem(file_name: str) -> str:
    stem = Path(file_name).stem.strip()
    return (stem or file_name)[:160]


def _extract_markdown_or_text_bytes(
    file_name: str,
    file_ext: str,
    raw: bytes,
    total_size_bytes: int,
) -> ExtractedPayload:
    text, enc = _decode_text_safe(raw)
    headings: List[Dict[str, Any]] = []
    first_h1: Optional[str] = None
    for line in text.splitlines():
        m = _MD_HEADING_RE.match(line.strip())
        if m:
            level = len(m.group(1))
            htext = m.group(2).strip().strip("*`")
            if htext:
                headings.append({"level": level, "text": htext[:120]})
                if first_h1 is None and level == 1:
                    first_h1 = htext[:160]
    urls = list(dict.fromkeys(_URL_RE.findall(text)))[:50]
    title_hint = first_h1 or (headings[0]["text"][:160] if headings else _derive_title_from_stem(file_name))
    extractor_name = "markdown_text" if file_ext in ("md", "markdown") else "plain_text"
    truncated = total_size_bytes > MAX_EXTRACT_TEXT_BYTES or len(raw) < total_size_bytes
    return ExtractedPayload(
        extractor_name=extractor_name,
        extractor_version="1.1",
        extracted_text=text,
        char_count=len(text),
        title_hint=title_hint,
        metadata={
            "encoding": enc,
            "line_count": len(text.splitlines()),
            "heading_count": len(headings),
            "headings": headings[:30],
            "url_count": len(urls),
            "urls": urls[:20],
            "truncated": truncated,
            "source_bytes": total_size_bytes,
            "extracted_bytes": len(raw),
        },
    )


def _extract_json_bytes(
    file_name: str,
    raw: bytes,
    total_size_bytes: int,
) -> ExtractedPayload:
    text, enc = _decode_text_safe(raw)
    truncated = total_size_bytes > MAX_EXTRACT_TEXT_BYTES or len(raw) < total_size_bytes
    meta: Dict[str, Any] = {
        "encoding": enc,
        "truncated": truncated,
        "source_bytes": total_size_bytes,
        "extracted_bytes": len(raw),
    }
    title_hint = _derive_title_from_stem(file_name)
    try:
        parsed = json.loads(text)
        meta["valid_json"] = True
        meta["json_type"] = type(parsed).__name__
        if isinstance(parsed, dict):
            meta["keys"] = list(parsed.keys())[:30]
            for k in ("title", "name", "subject"):
                v = parsed.get(k)
                if isinstance(v, str) and v.strip():
                    title_hint = v.strip()[:160]
                    break
        elif isinstance(parsed, list):
            meta["item_count"] = len(parsed)
    except json.JSONDecodeError as exc:
        meta["valid_json"] = False
        meta["json_error"] = str(exc)
    return ExtractedPayload(
        extractor_name="json_text",
        extractor_version="1.1",
        extracted_text=text,
        char_count=len(text),
        title_hint=title_hint,
        metadata=meta,
    )


def _extract_html_bytes(
    file_name: str,
    raw: bytes,
    total_size_bytes: int,
) -> ExtractedPayload:
    raw_html, enc = _decode_text_safe(raw)
    parser = _TextHTMLParser()
    parser.feed(raw_html)
    plain = "\n".join(parser.text_parts)
    html_title = " ".join(parser.title_parts).strip()[:160] or None
    urls = list(dict.fromkeys(_URL_RE.findall(raw_html)))[:50]
    truncated = total_size_bytes > MAX_EXTRACT_TEXT_BYTES or len(raw) < total_size_bytes
    return ExtractedPayload(
        extractor_name="html_text",
        extractor_version="1.1",
        extracted_text=plain,
        char_count=len(plain),
        title_hint=html_title or _derive_title_from_stem(file_name),
        metadata={
            "encoding": enc,
            "has_html_title": html_title is not None,
            "url_count": len(urls),
            "urls": urls[:20],
            "truncated": truncated,
            "source_bytes": total_size_bytes,
            "extracted_bytes": len(raw),
        },
    )


def _extract_image_meta_bytes(file_name: str, raw: bytes, total_size_bytes: int) -> ExtractedPayload:
    meta: Dict[str, Any] = {"source_bytes": total_size_bytes, "truncated": len(raw) < total_size_bytes}
    try:
        from PIL import Image

        with Image.open(io.BytesIO(raw)) as img:
            width, height = img.size
            meta["format"] = img.format
            meta["mode"] = img.mode
            meta["width"] = int(width)
            meta["height"] = int(height)
            try:
                exif = img.getexif()
                meta["has_exif"] = bool(exif and len(exif) > 0)
            except Exception:
                meta["has_exif"] = False
        summary_text = f"[image] {meta.get('format') or 'UNKNOWN'} {meta['width']}x{meta['height']} mode={meta['mode']}"
    except Exception as exc:
        meta["pillow_error"] = f"{type(exc).__name__}: {exc}"
        summary_text = f"[image] metadata extraction fallback: {meta['pillow_error']}"
    return ExtractedPayload(
        extractor_name="image_meta",
        extractor_version="1.1",
        extracted_text=summary_text,
        char_count=len(summary_text),
        title_hint=_derive_title_from_stem(file_name),
        metadata=meta,
    )


def _extract_binary_stub(file_name: str, file_type: str, total_size_bytes: int) -> ExtractedPayload:
    return ExtractedPayload(
        extractor_name=f"{file_type}_stub",
        extractor_version="1.1",
        extracted_text="",
        char_count=0,
        title_hint=_derive_title_from_stem(file_name),
        metadata={"note": "Deep extraction deferred to I2", "source_bytes": total_size_bytes},
    )


def extract_from_bytes(
    *,
    file_name: str,
    file_type: str,
    file_ext: str,
    raw_bytes: bytes,
    total_size_bytes: int,
) -> ExtractedPayload:
    """Extract I1 text or basic metadata from an already-opened, bounded byte buffer."""
    if file_type in ("markdown", "text", "url_bookmark"):
        return _extract_markdown_or_text_bytes(file_name, file_ext, raw_bytes, total_size_bytes)
    if file_type == "json":
        return _extract_json_bytes(file_name, raw_bytes, total_size_bytes)
    if file_type == "html":
        return _extract_html_bytes(file_name, raw_bytes, total_size_bytes)
    if file_type == "image":
        return _extract_image_meta_bytes(file_name, raw_bytes, total_size_bytes)
    return _extract_binary_stub(file_name, file_type, total_size_bytes)


def extract_file_payload(path: Path, file_type: str, file_ext: str) -> ExtractedPayload:
    """Compatibility wrapper reading strictly up to MAX_EXTRACT_TEXT_BYTES."""
    with path.open("rb") as f:
        raw = f.read(MAX_EXTRACT_TEXT_BYTES)
    total_size = int(path.stat().st_size)
    return extract_from_bytes(
        file_name=path.name,
        file_type=file_type,
        file_ext=file_ext,
        raw_bytes=raw,
        total_size_bytes=total_size,
    )
