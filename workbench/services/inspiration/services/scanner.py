"""Strictly read-only, race-safe, symlink-safe inbox scanner for Inspiration Hub I1.

Round 2 security & correctness invariants:
- Fail-closed `O_NOFOLLOW` open: if the platform lacks `os.O_NOFOLLOW`, scanning refuses to run.
- Single file descriptor (`fd`) performs `fstat`, regular-file check, size cap, streaming SHA-256,
  MIME/empty sampling, and bounded extraction buffer capture with post-read `fstat` race verification.
- Single-flight non-blocking mutex prevents concurrent scans from colliding on aliases.
- Version chain semantics: `source_alias_rel_path` records originating path; `version_num` advances
  per `source_alias_rel_path` lineage; `supersedes_asset_id` points to the previous asset on that path;
  reverting to an already-existing non-empty SHA-256 re-links to that asset without duplicating rows.
- `skipped_reasons` always records inbox-relative paths.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import sqlite3
import stat
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union

from ..constants import (
    ALLOWED_EXTENSIONS,
    DEFAULT_DEBOUNCE_SEC,
    EXT_TO_FILE_TYPE,
    HASH_CHUNK_BYTES,
    MAX_EXTRACT_TEXT_BYTES,
    MAX_FILE_BYTES,
    SKIP_FILENAMES,
    SKIP_SUFFIXES,
    TRIGGER_SOURCE_SET,
)
from ..db import InspirationDB
from ..repo.assets import InspirationAssetRepo, utc_now_iso
from .extractor import detect_empty_content, extract_from_bytes, sniff_mime_and_verify

_SCAN_LOCK = threading.Lock()


class ScanInProgressError(RuntimeError):
    """Raised when another scan is already running in this process."""


@dataclass
class ScanReport:
    scan_run_id: str
    root_dir: str
    trigger_source: str
    status: str = "succeeded"
    scanned_files: int = 0
    new_assets: int = 0
    new_versions: int = 0
    duplicate_files: int = 0
    skipped_empty: int = 0
    skipped_files: int = 0
    missing_marked: int = 0
    restored_count: int = 0
    error_count: int = 0
    skipped_reasons: List[Dict[str, str]] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    def to_dict(self, *, include_root_dir: bool = True) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "scan_run_id": self.scan_run_id,
            "trigger_source": self.trigger_source,
            "status": self.status,
            "scanned_files": self.scanned_files,
            "new_assets": self.new_assets,
            "new_versions": self.new_versions,
            "duplicate_files": self.duplicate_files,
            "skipped_empty": self.skipped_empty,
            "skipped_files": self.skipped_files,
            "missing_marked": self.missing_marked,
            "restored_count": self.restored_count,
            "error_count": self.error_count,
            "skipped_reasons": self.skipped_reasons[:50],
            "errors": self.errors[:20],
        }
        if include_root_dir:
            payload["root_dir"] = self.root_dir
        return payload


def _stat_sig(st: Any) -> Tuple[int, int, int]:
    return (int(st.st_size), int(st.st_mtime_ns), int(getattr(st, "st_ino", 0)))


def _is_safe_rel_path(rel_path: str) -> bool:
    if not rel_path or rel_path.startswith(("/", "\\")):
        return False
    parts = Path(rel_path).parts
    return all(p not in ("", ".", "..") for p in parts)


def _require_o_nofollow_flag() -> int:
    """Fail-closed requirement: refuse scanning on platforms without O_NOFOLLOW."""
    flag = getattr(os, "O_NOFOLLOW", None)
    if flag is None or flag == 0:
        raise RuntimeError("Platform does not support os.O_NOFOLLOW; refusing unsafe inbox scan")
    return int(flag)


def _safe_read_file_single_fd(
    path: Path,
    *,
    expected_stat: Any,
    max_file_bytes: int,
    max_extract_bytes: int = MAX_EXTRACT_TEXT_BYTES,
    max_sample_bytes: int = 65536,
) -> Tuple[Optional[Tuple[str, bytes, bytes, bytes, int, int]], Optional[str]]:
    """Open `path` with `O_RDONLY | O_NOFOLLOW`, verify via `fstat`, and single-pass read.

    Returns `(result_tuple, skip_reason)`. If `skip_reason` is not None, the caller skips safely.
    `result_tuple` = `(sha256_hex, header_4k, sample_64k, extract_buf, file_size_bytes, file_mtime_ns)`.
    """
    o_nofollow = _require_o_nofollow_flag()
    flags = os.O_RDONLY | o_nofollow
    if hasattr(os, "O_CLOEXEC"):
        flags |= os.O_CLOEXEC

    try:
        fd = os.open(str(path), flags)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            return None, "symlink_blocked"
        raise

    try:
        fd_stat_before = os.fstat(fd)
        if not stat.S_ISREG(fd_stat_before.st_mode):
            return None, "not_regular_file"
        if _stat_sig(fd_stat_before) != _stat_sig(expected_stat):
            return None, "file_changed_before_open"
        if int(fd_stat_before.st_size) > max_file_bytes:
            return None, f"exceeds_max_size:{fd_stat_before.st_size}"

        h = hashlib.sha256()
        sample = bytearray()
        extract_buf = bytearray()
        total_read = 0

        with os.fdopen(fd, "rb", closefd=False) as f:
            while True:
                chunk = f.read(HASH_CHUNK_BYTES)
                if not chunk:
                    break
                total_read += len(chunk)
                if total_read > max_file_bytes:
                    return None, f"exceeds_max_size_during_read:{total_read}"
                h.update(chunk)
                if len(sample) < max_sample_bytes:
                    need_s = max_sample_bytes - len(sample)
                    sample.extend(chunk[:need_s])
                if len(extract_buf) < max_extract_bytes:
                    need_e = max_extract_bytes - len(extract_buf)
                    extract_buf.extend(chunk[:need_e])

        fd_stat_after = os.fstat(fd)
        if _stat_sig(fd_stat_before) != _stat_sig(fd_stat_after):
            return None, "file_changed_during_read"
        if total_read != int(fd_stat_before.st_size):
            return None, "file_size_changed_during_read"

        sample_bytes = bytes(sample)
        return (
            h.hexdigest(),
            sample_bytes[:4096],
            sample_bytes,
            bytes(extract_buf),
            int(fd_stat_before.st_size),
            int(fd_stat_before.st_mtime_ns),
        ), None
    finally:
        os.close(fd)


def _infer_source_type(rel_path: str, file_type: str) -> str:
    low = rel_path.lower()
    if file_type == "image":
        return "screenshot"
    if "prompt" in low or "handoff" in low or "agent" in low:
        return "other_agent"
    if file_type == "url_bookmark" or file_type == "html":
        return "web_clip"
    return "inbox_file"


def _infer_baseline_category(file_name: str, file_type: str) -> str:
    low = file_name.lower()
    if "prompt" in low:
        return "prompt_asset"
    if "handoff" in low:
        return "agent_collab"
    if "生产包" in file_name:
        return "production_pack"
    if "扫描" in file_name or "x_post" in low:
        return "market_signal"
    if "工作流" in file_name:
        return "workflow_method"
    if "10万+" in file_name or "发布法" in file_name or "技巧" in file_name:
        return "growth_strategy"
    if file_type == "image":
        return "visual_reference"
    return "unclassified"


def _iter_safe_files(
    inbox_root: Path,
    report: ScanReport,
) -> List[Tuple[str, Path]]:
    """Walk inbox_root without following symlinks, collecting safe candidate files."""
    resolved_root = inbox_root.resolve()
    candidates: List[Tuple[str, Path]] = []

    stack: List[Path] = [inbox_root]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                sorted_entries = sorted(entries, key=lambda e: e.name)
        except OSError as exc:
            report.error_count += 1
            report.errors.append(f"scandir failed: {type(exc).__name__}")
            continue

        for entry in sorted_entries:
            entry_path = Path(entry.path)
            rel_path = os.path.relpath(entry_path, inbox_root).replace(os.sep, "/")
            name = entry.name

            if name in SKIP_FILENAMES or name.startswith("."):
                report.skipped_files += 1
                report.skipped_reasons.append({"path": rel_path, "reason": "hidden_or_system"})
                continue

            try:
                if entry.is_symlink():
                    report.skipped_files += 1
                    report.skipped_reasons.append({"path": rel_path, "reason": "symlink_blocked"})
                    continue
                is_dir = entry.is_dir(follow_symlinks=False)
                is_file = entry.is_file(follow_symlinks=False)
            except OSError as exc:
                report.error_count += 1
                report.errors.append(f"{rel_path}: inspect failed: {type(exc).__name__}")
                continue

            if not _is_safe_rel_path(rel_path):
                report.skipped_files += 1
                report.skipped_reasons.append({"path": rel_path, "reason": "unsafe_rel_path"})
                continue

            try:
                resolved_entry = entry_path.resolve(strict=False)
                if not resolved_entry.is_relative_to(resolved_root):
                    report.skipped_files += 1
                    report.skipped_reasons.append({"path": rel_path, "reason": "escaped_inbox_root"})
                    continue
            except OSError:
                report.skipped_files += 1
                report.skipped_reasons.append({"path": rel_path, "reason": "resolve_failed"})
                continue

            if is_dir:
                stack.append(entry_path)
            elif is_file:
                candidates.append((rel_path, entry_path))

    candidates.sort(key=lambda pair: pair[0])
    return candidates


def _save_extracted_content(
    conn: sqlite3.Connection,
    *,
    asset_id: str,
    file_sha256: str,
    payload_extractor_name: str,
    payload_extractor_version: str,
    extracted_text: str,
    char_count: int,
    metadata: Dict[str, Any],
    now_iso: str,
) -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO inspiration_asset_contents (
            asset_id, file_sha256, extractor_name, extractor_version,
            extracted_text, char_count, metadata_json, extracted_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            asset_id,
            file_sha256,
            payload_extractor_name,
            payload_extractor_version,
            extracted_text,
            char_count,
            json.dumps(metadata, sort_keys=True, ensure_ascii=False),
            now_iso,
        ),
    )


def _next_version_num_for_path(conn: sqlite3.Connection, source_alias_rel_path: str) -> int:
    row = conn.execute(
        "SELECT COALESCE(MAX(version_num), 0) FROM inspiration_assets WHERE source_alias_rel_path = ?",
        (source_alias_rel_path,),
    ).fetchone()
    return int(row[0]) + 1 if row else 1


def scan_inbox(
    db: InspirationDB,
    inbox_dir: Union[str, Path],
    *,
    trigger_source: str = "manual_api",
    debounce_sec: float = DEFAULT_DEBOUNCE_SEC,
    max_file_bytes: int = MAX_FILE_BYTES,
    now_epoch: Optional[float] = None,
    actor: str = "scanner",
    dry_run: bool = False,
) -> ScanReport:
    """Incrementally scan `inbox_dir` into `db` with single-flight protection and fail-closed safety."""
    if trigger_source not in TRIGGER_SOURCE_SET:
        raise ValueError(f"Invalid trigger_source: {trigger_source}")

    # Fail-closed check before acquiring scan run
    _require_o_nofollow_flag()

    if not _SCAN_LOCK.acquire(blocking=False):
        raise ScanInProgressError("Another inspiration scan is already in progress")

    try:
        return _scan_inbox_locked(
            db,
            inbox_dir,
            trigger_source=trigger_source,
            debounce_sec=debounce_sec,
            max_file_bytes=max_file_bytes,
            now_epoch=now_epoch,
            actor=actor,
            dry_run=dry_run,
        )
    finally:
        _SCAN_LOCK.release()


def _scan_inbox_locked(
    db: InspirationDB,
    inbox_dir: Union[str, Path],
    *,
    trigger_source: str,
    debounce_sec: float,
    max_file_bytes: int,
    now_epoch: Optional[float],
    actor: str,
    dry_run: bool,
) -> ScanReport:
    inbox_root = Path(inbox_dir).resolve()
    if not inbox_root.is_dir():
        raise FileNotFoundError(f"Inbox directory not found: {inbox_root}")

    scan_run_id = f"scan_{utc_now_iso().replace('-', '').replace(':', '')}_{uuid.uuid4().hex[:6]}"
    report = ScanReport(
        scan_run_id=scan_run_id,
        root_dir=str(inbox_root),
        trigger_source=trigger_source,
    )
    repo = InspirationAssetRepo(db)
    ref_epoch = time.time() if now_epoch is None else float(now_epoch)

    if not dry_run:
        repo.create_scan_run(
            scan_run_id=scan_run_id,
            root_dir=str(inbox_root),
            trigger_source=trigger_source,
        )

    try:
        candidates = _iter_safe_files(inbox_root, report)
        observed_rel_paths: Set[str] = set()
        affected_asset_ids: Set[str] = set()

        existing_aliases: Dict[str, Dict[str, Any]] = {}
        if not dry_run:
            with db.read_conn() as conn:
                for r in conn.execute(
                    """
                    SELECT al.alias_id, al.asset_id, al.rel_path, al.file_sha256,
                           al.file_size_bytes, al.file_mtime_ns, al.is_primary, al.is_present,
                           a.is_empty_content, a.version_num
                    FROM inspiration_asset_aliases al
                    JOIN inspiration_assets a ON a.asset_id = al.asset_id
                    """
                ).fetchall():
                    existing_aliases[str(r["rel_path"])] = dict(r)

        for rel_path, full_path in candidates:
            observed_rel_paths.add(rel_path)
            low_name = full_path.name.lower()
            if any(low_name.endswith(sfx) for sfx in SKIP_SUFFIXES):
                report.skipped_files += 1
                report.skipped_reasons.append({"path": rel_path, "reason": "temp_suffix"})
                continue

            ext = full_path.suffix.lstrip(".").lower()
            if ext not in ALLOWED_EXTENSIONS:
                report.skipped_files += 1
                report.skipped_reasons.append({"path": rel_path, "reason": f"unsupported_ext:{ext or 'none'}"})
                continue

            try:
                st_before = os.lstat(full_path)
            except OSError as exc:
                report.error_count += 1
                report.errors.append(f"{rel_path}: lstat failed: {type(exc).__name__}")
                continue

            if stat.S_ISLNK(st_before.st_mode):
                report.skipped_files += 1
                report.skipped_reasons.append({"path": rel_path, "reason": "symlink_blocked"})
                continue

            if not stat.S_ISREG(st_before.st_mode):
                report.skipped_files += 1
                report.skipped_reasons.append({"path": rel_path, "reason": "not_regular_file"})
                continue

            if int(st_before.st_size) > max_file_bytes:
                report.skipped_files += 1
                report.skipped_reasons.append({"path": rel_path, "reason": f"exceeds_max_size:{st_before.st_size}"})
                continue

            age_sec = ref_epoch - (float(st_before.st_mtime_ns) / 1_000_000_000.0)
            if debounce_sec > 0 and age_sec < debounce_sec:
                report.skipped_files += 1
                report.skipped_reasons.append({"path": rel_path, "reason": f"debounce_active:{age_sec:.2f}s"})
                continue

            report.scanned_files += 1

            # Fast path: unchanged alias already registered
            existing_alias = existing_aliases.get(rel_path)
            if (
                not dry_run
                and existing_alias is not None
                and int(existing_alias["file_size_bytes"]) == int(st_before.st_size)
                and int(existing_alias["file_mtime_ns"]) == int(st_before.st_mtime_ns)
            ):
                if int(existing_alias["is_present"]) == 0:
                    now_iso = utc_now_iso()
                    with db.write_tx() as conn:
                        conn.execute(
                            "UPDATE inspiration_asset_aliases SET is_present = 1, last_seen_at = ? WHERE alias_id = ?",
                            (now_iso, existing_alias["alias_id"]),
                        )
                    affected_asset_ids.add(str(existing_alias["asset_id"]))
                continue

            # Single-fd O_NOFOLLOW read for hash + MIME sniff + empty check + extraction
            try:
                read_result, skip_reason = _safe_read_file_single_fd(
                    full_path,
                    expected_stat=st_before,
                    max_file_bytes=max_file_bytes,
                )
            except OSError as exc:
                report.error_count += 1
                report.errors.append(f"{rel_path}: safe_read failed: {type(exc).__name__}")
                continue

            if skip_reason is not None or read_result is None:
                report.skipped_files += 1
                report.skipped_reasons.append({"path": rel_path, "reason": skip_reason or "skipped"})
                continue

            sha256_hex, header_bytes, sample_bytes, extract_buf, fsize, fmtime_ns = read_result
            file_type = EXT_TO_FILE_TYPE[ext]
            detected_mime, mime_verified = sniff_mime_and_verify(ext, header_bytes)
            is_empty, empty_reason = detect_empty_content(
                file_size_bytes=fsize,
                file_ext=ext,
                sample_bytes=sample_bytes,
            )

            if dry_run:
                if is_empty:
                    report.skipped_empty += 1
                else:
                    report.new_assets += 1
                continue

            now_iso = utc_now_iso()
            extracted = None
            extract_err: Optional[str] = None
            if not is_empty:
                try:
                    extracted = extract_from_bytes(
                        file_name=full_path.name,
                        file_type=file_type,
                        file_ext=ext,
                        raw_bytes=extract_buf,
                        total_size_bytes=fsize,
                    )
                except Exception as exc:
                    extract_err = f"{type(exc).__name__}: {exc}"

            try:
                with db.write_tx() as conn:
                    cur_alias = conn.execute(
                        """
                        SELECT al.alias_id, al.asset_id, al.file_sha256, al.is_present,
                               a.version_num, a.is_empty_content
                        FROM inspiration_asset_aliases al
                        JOIN inspiration_assets a ON a.asset_id = al.asset_id
                        WHERE al.rel_path = ?
                        """,
                        (rel_path,),
                    ).fetchone()

                    # Case A: Same path & identical content hash
                    if cur_alias is not None and str(cur_alias["file_sha256"]) == sha256_hex:
                        conn.execute(
                            """
                            UPDATE inspiration_asset_aliases
                            SET file_size_bytes = ?, file_mtime_ns = ?, is_present = 1, last_seen_at = ?
                            WHERE alias_id = ?
                            """,
                            (fsize, fmtime_ns, now_iso, cur_alias["alias_id"]),
                        )
                        affected_asset_ids.add(str(cur_alias["asset_id"]))
                        continue

                    # Case B: Same path, content hash changed -> version evolution on this path lineage
                    supersedes_id: Optional[str] = None
                    if cur_alias is not None:
                        old_asset_id = str(cur_alias["asset_id"])
                        supersedes_id = old_asset_id
                        conn.execute(
                            "DELETE FROM inspiration_asset_aliases WHERE alias_id = ?",
                            (cur_alias["alias_id"],),
                        )
                        affected_asset_ids.add(old_asset_id)

                    # Case C: Non-empty file whose SHA-256 already exists -> link/revert to existing asset
                    if not is_empty:
                        dup_asset = conn.execute(
                            "SELECT asset_id FROM inspiration_assets WHERE file_sha256 = ? AND is_empty_content = 0",
                            (sha256_hex,),
                        ).fetchone()
                        if dup_asset is not None:
                            dup_id = str(dup_asset["asset_id"])
                            conn.execute(
                                """
                                INSERT INTO inspiration_asset_aliases (
                                    asset_id, rel_path, file_sha256, file_size_bytes, file_mtime_ns,
                                    is_primary, is_present, first_seen_at, last_seen_at
                                ) VALUES (?, ?, ?, ?, ?, 0, 1, ?, ?)
                                """,
                                (dup_id, rel_path, sha256_hex, fsize, fmtime_ns, now_iso, now_iso),
                            )
                            repo.append_event(
                                asset_id=dup_id,
                                event_type="asset_duplicate_linked",
                                actor=actor,
                                payload={
                                    "rel_path": rel_path,
                                    "file_sha256": sha256_hex,
                                    "scan_run_id": scan_run_id,
                                    "replaced_asset_id": supersedes_id,
                                    "reverted_to_existing": supersedes_id is not None,
                                },
                                created_at=now_iso,
                                conn=conn,
                            )
                            affected_asset_ids.add(dup_id)
                            report.duplicate_files += 1
                            continue

                    # Case D: Empty file (0-byte or empty JSON skeleton) -> independent row by rel_path
                    if is_empty:
                        existing_empty = conn.execute(
                            "SELECT asset_id FROM inspiration_assets WHERE rel_path = ? AND is_empty_content = 1",
                            (rel_path,),
                        ).fetchone()
                        if existing_empty is not None:
                            emp_id = str(existing_empty["asset_id"])
                            conn.execute(
                                """
                                INSERT OR REPLACE INTO inspiration_asset_aliases (
                                    asset_id, rel_path, file_sha256, file_size_bytes, file_mtime_ns,
                                    is_primary, is_present, first_seen_at, last_seen_at
                                ) VALUES (?, ?, ?, ?, ?, 1, 1, ?, ?)
                                """,
                                (emp_id, rel_path, sha256_hex, fsize, fmtime_ns, now_iso, now_iso),
                            )
                            affected_asset_ids.add(emp_id)
                            report.skipped_empty += 1
                            continue

                    # Case E: Insert brand new asset row (or new version row scoped to source_alias_rel_path)
                    asset_id = f"ins_{uuid.uuid4().hex[:12]}"
                    version_num = _next_version_num_for_path(conn, rel_path)
                    title = (
                        (extracted.title_hint if extracted and extracted.title_hint else None)
                        or full_path.stem.strip()
                        or full_path.name
                    )[:160]
                    if is_empty:
                        ingest_status = "skipped_empty"
                        review_status = "unready"
                        last_err = None
                    elif extract_err is not None:
                        ingest_status = "failed"
                        review_status = "unready"
                        last_err = extract_err
                    else:
                        ingest_status = "extracted"
                        review_status = "pending_review"
                        last_err = None

                    conn.execute(
                        """
                        INSERT INTO inspiration_assets (
                            asset_id, rel_path, file_name, file_ext, file_type,
                            detected_mime, mime_verified, source_type,
                            file_sha256, file_size_bytes, file_mtime_ns,
                            is_empty_content, empty_reason, is_file_present,
                            source_alias_rel_path, supersedes_asset_id, version_num,
                            primary_category, title, summary,
                            ingest_status, review_status, last_error,
                            first_seen_scan_id, last_seen_scan_id,
                            collected_at, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            asset_id,
                            rel_path,
                            full_path.name,
                            ext,
                            file_type,
                            detected_mime,
                            1 if mime_verified else 0,
                            _infer_source_type(rel_path, file_type),
                            sha256_hex,
                            fsize,
                            fmtime_ns,
                            1 if is_empty else 0,
                            empty_reason,
                            rel_path,
                            supersedes_id,
                            version_num,
                            _infer_baseline_category(full_path.name, file_type),
                            title,
                            None,
                            ingest_status,
                            review_status,
                            last_err,
                            scan_run_id,
                            scan_run_id,
                            now_iso,
                            now_iso,
                            now_iso,
                        ),
                    )
                    conn.execute(
                        """
                        INSERT INTO inspiration_asset_aliases (
                            asset_id, rel_path, file_sha256, file_size_bytes, file_mtime_ns,
                            is_primary, is_present, first_seen_at, last_seen_at
                        ) VALUES (?, ?, ?, ?, ?, 1, 1, ?, ?)
                        """,
                        (asset_id, rel_path, sha256_hex, fsize, fmtime_ns, now_iso, now_iso),
                    )

                    if is_empty:
                        repo.append_event(
                            asset_id=asset_id,
                            event_type="asset_skipped_empty",
                            actor=actor,
                            payload={
                                "rel_path": rel_path,
                                "empty_reason": empty_reason,
                                "file_sha256": sha256_hex,
                                "scan_run_id": scan_run_id,
                            },
                            created_at=now_iso,
                            conn=conn,
                        )
                        report.skipped_empty += 1
                    else:
                        ev_type = "asset_version_created" if supersedes_id else "asset_discovered"
                        repo.append_event(
                            asset_id=asset_id,
                            event_type=ev_type,
                            actor=actor,
                            payload={
                                "rel_path": rel_path,
                                "source_alias_rel_path": rel_path,
                                "file_sha256": sha256_hex,
                                "file_type": file_type,
                                "detected_mime": detected_mime,
                                "mime_verified": mime_verified,
                                "supersedes_asset_id": supersedes_id,
                                "version_num": version_num,
                                "scan_run_id": scan_run_id,
                            },
                            created_at=now_iso,
                            conn=conn,
                        )
                        if extracted is not None:
                            _save_extracted_content(
                                conn,
                                asset_id=asset_id,
                                file_sha256=sha256_hex,
                                payload_extractor_name=extracted.extractor_name,
                                payload_extractor_version=extracted.extractor_version,
                                extracted_text=extracted.extracted_text,
                                char_count=extracted.char_count,
                                metadata={
                                    **extracted.metadata,
                                    "detected_mime": detected_mime,
                                    "mime_verified": mime_verified,
                                },
                                now_iso=now_iso,
                            )
                            repo.append_event(
                                asset_id=asset_id,
                                event_type="content_extracted",
                                actor=actor,
                                payload={
                                    "extractor": extracted.extractor_name,
                                    "char_count": extracted.char_count,
                                    "truncated": bool(extracted.metadata.get("truncated", False)),
                                    "scan_run_id": scan_run_id,
                                },
                                created_at=now_iso,
                                conn=conn,
                            )
                        elif extract_err is not None:
                            repo.append_event(
                                asset_id=asset_id,
                                event_type="extraction_failed",
                                actor=actor,
                                payload={"error": extract_err, "scan_run_id": scan_run_id},
                                created_at=now_iso,
                                conn=conn,
                            )
                            report.error_count += 1
                            report.errors.append(f"{rel_path}: extract failed")

                        if supersedes_id:
                            report.new_versions += 1
                        else:
                            report.new_assets += 1

            except sqlite3.IntegrityError:
                report.error_count += 1
                report.errors.append(f"{rel_path}: integrity_error")
            except Exception as exc:
                report.error_count += 1
                report.errors.append(f"{rel_path}: unexpected_error:{type(exc).__name__}")

        if not dry_run:
            now_iso = utc_now_iso()
            with db.write_tx() as conn:
                present_rows = conn.execute(
                    "SELECT alias_id, asset_id, rel_path FROM inspiration_asset_aliases WHERE is_present = 1"
                ).fetchall()
                for row in present_rows:
                    rpath = str(row["rel_path"])
                    if rpath not in observed_rel_paths:
                        conn.execute(
                            "UPDATE inspiration_asset_aliases SET is_present = 0 WHERE alias_id = ?",
                            (row["alias_id"],),
                        )
                        affected_asset_ids.add(str(row["asset_id"]))

                for aid in sorted(affected_asset_ids):
                    res = repo.reconcile_asset_presence(
                        conn,
                        asset_id=aid,
                        scan_run_id=scan_run_id,
                        actor=actor,
                        now_iso=now_iso,
                    )
                    if res["became_missing"]:
                        report.missing_marked += 1
                    if res["became_restored"]:
                        report.restored_count += 1

        if report.error_count > 0:
            has_ok = (report.new_assets + report.new_versions + report.duplicate_files + report.skipped_empty) > 0
            report.status = "partial" if has_ok else "failed"
        else:
            report.status = "succeeded"
    except BaseException as exc:
        report.status = "failed"
        report.error_count += 1
        report.errors.append(f"scan_aborted:{type(exc).__name__}")
        if not dry_run:
            repo.finish_scan_run(
                scan_run_id=scan_run_id,
                status="failed",
                scanned_files=report.scanned_files,
                new_assets=report.new_assets,
                new_versions=report.new_versions,
                duplicate_files=report.duplicate_files,
                skipped_empty=report.skipped_empty,
                skipped_files=report.skipped_files,
                missing_marked=report.missing_marked,
                restored_count=report.restored_count,
                error_count=report.error_count,
                error_summary="; ".join(report.errors[:3]),
            )
        raise

    if not dry_run:
        repo.finish_scan_run(
            scan_run_id=scan_run_id,
            status=report.status,
            scanned_files=report.scanned_files,
            new_assets=report.new_assets,
            new_versions=report.new_versions,
            duplicate_files=report.duplicate_files,
            skipped_empty=report.skipped_empty,
            skipped_files=report.skipped_files,
            missing_marked=report.missing_marked,
            restored_count=report.restored_count,
            error_count=report.error_count,
            error_summary="; ".join(report.errors[:3]) if report.errors else None,
        )

    return report
