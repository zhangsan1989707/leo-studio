"""Versioned SQLite schema migration runner with atomic rollback & idempotency.

Execution mode semantics:
- atomic: Default for all DDL / schema changes. Every SQL statement runs inside
  a single `migration_lock -> write_lock -> BEGIN IMMEDIATE ... COMMIT` transaction.
  Because Python's `conn.executescript()` issues an implicit COMMIT before running,
  this runner splits SQL statements safely (preserving `CREATE TRIGGER ... BEGIN ... END;`
  blocks) and runs each statement via `conn.execute()`, guaranteeing true SQLite
  transactional DDL rollback on any failure.
- batch-resume: Reserved strictly for future large data backfill migrations that
  process records in bounded chunks with explicit resumable checkpoints. Must never
  silently drop rows; records `in_progress` / `failed` state with progress notes.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, List, Optional, Sequence

from ..db import GrowthDB


class MigrationError(RuntimeError):
    """Base error raised during schema migration."""


class MigrationChecksumMismatchError(MigrationError):
    """Raised when an already-applied migration's SQL checksum was altered."""


@dataclass(frozen=True)
class MigrationSpec:
    version: str
    name: str
    sql: str
    execution_mode: str = "atomic"
    batch_handler: Optional[Callable[[GrowthDB], str]] = None

    @property
    def checksum_sha256(self) -> str:
        return hashlib.sha256(self.sql.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class MigrationRecord:
    version: str
    name: str
    checksum_sha256: str
    execution_mode: str
    status: str
    applied_at: str
    duration_ms: int
    notes: Optional[str]


_DEFAULT_SQL_DIR = Path(__file__).resolve().parent / "sql"
_MIGRATION_FILE_RE = re.compile(r"^(\d{4})_([a-zA-Z0-9_\-]+)\.sql$")

_BOOTSTRAP_MIGRATIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    checksum_sha256 TEXT NOT NULL CHECK(length(checksum_sha256) = 64),
    execution_mode TEXT NOT NULL CHECK(execution_mode IN ('atomic', 'batch-resume')),
    status TEXT NOT NULL CHECK(status IN ('applied', 'failed', 'in_progress')),
    applied_at TEXT NOT NULL,
    duration_ms INTEGER NOT NULL DEFAULT 0 CHECK(duration_ms >= 0),
    notes TEXT
);
"""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def split_sql_statements(sql: str) -> List[str]:
    """Split a SQL script into executable statements without breaking triggers or string literals.

    Handles:
    - Single-line comments (`-- ...`)
    - Block comments (`/* ... */`)
    - Single/double-quoted literals with escaped quotes
    - `CREATE [TEMP|TEMPORARY] TRIGGER ... BEGIN ... END;` blocks containing internal semicolons
    """
    statements: List[str] = []
    buf: List[str] = []
    i = 0
    n = len(sql)
    in_single = False
    in_double = False
    in_line_comment = False
    in_block_comment = False
    in_trigger_body = False

    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""

        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
                buf.append(ch)
            i += 1
            continue

        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
            else:
                i += 1
            continue

        if in_single:
            buf.append(ch)
            if ch == "'" and nxt == "'":
                buf.append(nxt)
                i += 2
                continue
            if ch == "'":
                in_single = False
            i += 1
            continue

        if in_double:
            buf.append(ch)
            if ch == '"' and nxt == '"':
                buf.append(nxt)
                i += 2
                continue
            if ch == '"':
                in_double = False
            i += 1
            continue

        # Start comments outside quotes
        if ch == "-" and nxt == "-":
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue

        # Start quotes
        if ch == "'":
            in_single = True
            buf.append(ch)
            i += 1
            continue
        if ch == '"':
            in_double = True
            buf.append(ch)
            i += 1
            continue

        buf.append(ch)

        # Detect entry into CREATE TRIGGER ... BEGIN
        if not in_trigger_body and ch in (" ", "\n", "\t", "\r", ";"):
            current_upper = "".join(buf).upper()
            if "CREATE" in current_upper and "TRIGGER" in current_upper:
                if re.search(r"\bBEGIN\b\s*$", current_upper):
                    in_trigger_body = True

        if ch == ";":
            candidate = "".join(buf).strip()
            if in_trigger_body:
                # Check if statement ends with END;
                if re.search(r"\bEND\s*;\s*$", candidate, flags=re.IGNORECASE):
                    in_trigger_body = False
                    if candidate and candidate != ";":
                        statements.append(candidate)
                    buf = []
            else:
                if candidate and candidate != ";":
                    statements.append(candidate)
                buf = []

        i += 1

    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)

    return statements


class MigrationRunner:
    """Manages ordered, idempotent, transactional schema migrations."""

    def __init__(
        self,
        db: GrowthDB,
        sql_dir: Optional[Path] = None,
    ) -> None:
        self.db = db
        self.sql_dir = Path(sql_dir) if sql_dir is not None else _DEFAULT_SQL_DIR

    def discover_sql_migrations(self) -> List[MigrationSpec]:
        if not self.sql_dir.exists():
            return []
        specs: List[MigrationSpec] = []
        for path in sorted(self.sql_dir.iterdir()):
            if not path.is_file():
                continue
            match = _MIGRATION_FILE_RE.match(path.name)
            if not match:
                continue
            version, name = match.group(1), match.group(2)
            sql = path.read_text(encoding="utf-8")
            specs.append(MigrationSpec(version=version, name=name, sql=sql, execution_mode="atomic"))
        return specs

    def get_applied_migrations(self) -> List[MigrationRecord]:
        with self.db.read_conn() as conn:
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
            ).fetchone()
            if not exists:
                return []
            rows = conn.execute(
                """
                SELECT version, name, checksum_sha256, execution_mode, status,
                       applied_at, duration_ms, notes
                FROM schema_migrations
                ORDER BY version ASC
                """
            ).fetchall()
            return [MigrationRecord(**dict(row)) for row in rows]

    def apply_all(self, extra_migrations: Sequence[MigrationSpec] = ()) -> List[str]:
        """Apply all pending migrations in ascending version order.

        Returns list of newly applied migration version strings.
        """
        specs = self.discover_sql_migrations()
        specs.extend(extra_migrations)
        specs.sort(key=lambda s: s.version)

        # Validate no duplicate version numbers in migration plan
        seen: set[str] = set()
        for spec in specs:
            if spec.version in seen:
                raise MigrationError(f"Duplicate migration version detected: {spec.version}")
            seen.add(spec.version)

        applied_now: List[str] = []

        # Acquire migration_lock once for the entire migration sequence
        with self.db.migration_lock():
            # Ensure schema_migrations exists before reading applied versions
            with self.db.write_tx() as conn:
                conn.execute(_BOOTSTRAP_MIGRATIONS_TABLE_SQL)

            for spec in specs:
                if self._apply_single_under_migration_lock(spec):
                    applied_now.append(spec.version)

        return applied_now

    def _apply_single_under_migration_lock(self, spec: MigrationSpec) -> bool:
        if spec.execution_mode not in ("atomic", "batch-resume"):
            raise MigrationError(f"Unsupported execution_mode: {spec.execution_mode}")

        with self.db.read_conn() as conn:
            existing = conn.execute(
                "SELECT version, checksum_sha256, status FROM schema_migrations WHERE version = ?",
                (spec.version,),
            ).fetchone()

        if existing is not None and existing["status"] == "applied":
            if existing["checksum_sha256"] != spec.checksum_sha256:
                raise MigrationChecksumMismatchError(
                    f"Migration {spec.version} ({spec.name}) checksum mismatch: "
                    f"db={existing['checksum_sha256']} vs current={spec.checksum_sha256}"
                )
            return False

        if spec.execution_mode == "atomic":
            return self._apply_atomic(spec)
        return self._apply_batch_resume(spec)

    def _apply_atomic(self, spec: MigrationSpec) -> bool:
        start_ns = time.perf_counter_ns()
        statements = split_sql_statements(spec.sql)
        with self.db.write_tx() as conn:
            for stmt in statements:
                conn.execute(stmt)
            duration_ms = max(0, (time.perf_counter_ns() - start_ns) // 1_000_000)
            conn.execute(
                """
                INSERT INTO schema_migrations (
                    version, name, checksum_sha256, execution_mode, status,
                    applied_at, duration_ms, notes
                ) VALUES (?, ?, ?, 'atomic', 'applied', ?, ?, ?)
                ON CONFLICT(version) DO UPDATE SET
                    name = excluded.name,
                    checksum_sha256 = excluded.checksum_sha256,
                    execution_mode = 'atomic',
                    status = 'applied',
                    applied_at = excluded.applied_at,
                    duration_ms = excluded.duration_ms,
                    notes = excluded.notes
                """,
                (
                    spec.version,
                    spec.name,
                    spec.checksum_sha256,
                    _utc_now_iso(),
                    duration_ms,
                    f"Applied {len(statements)} SQL statements atomically",
                ),
            )
        return True

    def _apply_batch_resume(self, spec: MigrationSpec) -> bool:
        if spec.batch_handler is None:
            raise MigrationError(
                f"batch-resume migration {spec.version} requires a batch_handler callable"
            )
        start_ns = time.perf_counter_ns()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO schema_migrations (
                    version, name, checksum_sha256, execution_mode, status,
                    applied_at, duration_ms, notes
                ) VALUES (?, ?, ?, 'batch-resume', 'in_progress', ?, 0, 'Started batch-resume migration')
                ON CONFLICT(version) DO UPDATE SET
                    status = 'in_progress',
                    applied_at = excluded.applied_at,
                    notes = 'Resumed batch-resume migration'
                """,
                (spec.version, spec.name, spec.checksum_sha256, _utc_now_iso()),
            )

        try:
            summary_note = spec.batch_handler(self.db)
        except BaseException as exc:
            duration_ms = max(0, (time.perf_counter_ns() - start_ns) // 1_000_000)
            with self.db.write_tx() as conn:
                conn.execute(
                    """
                    UPDATE schema_migrations
                    SET status = 'failed', duration_ms = ?, notes = ?
                    WHERE version = ?
                    """,
                    (duration_ms, f"Failed: {type(exc).__name__}: {exc}", spec.version),
                )
            raise

        duration_ms = max(0, (time.perf_counter_ns() - start_ns) // 1_000_000)
        with self.db.write_tx() as conn:
            conn.execute(
                """
                UPDATE schema_migrations
                SET status = 'applied', applied_at = ?, duration_ms = ?, notes = ?
                WHERE version = ?
                """,
                (_utc_now_iso(), duration_ms, summary_note or "Completed batch-resume migration", spec.version),
            )
        return True
