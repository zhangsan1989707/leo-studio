"""Unified SQLite + WAL database manager with dual-layer concurrency control.

Lock ordering invariant (strictly enforced):
    migration_lock -> write_lock -> BEGIN IMMEDIATE

Concurrency notes:
- Process-internal mutual exclusion uses threading.RLock.
- Cross-process mutual exclusion uses fcntl.flock on local lock files alongside
  the SQLite database. fcntl.flock is intended for local POSIX filesystems
  (e.g., macOS APFS, Linux ext4) supported by Leo Studio; do not assume identical
  advisory-locking semantics across arbitrary network filesystems (NFS/SMB).
- Business modules must access SQLite exclusively through GrowthDB / Repository.
"""

from __future__ import annotations

import contextlib
import fcntl
import os
import random
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Callable, Iterator, Optional, Union

from .constants import (
    DEFAULT_BUSY_TIMEOUT_MS,
    DEFAULT_MAX_RETRIES,
    DEFAULT_RETRY_BASE_DELAY_SEC,
    DEFAULT_RETRY_MAX_DELAY_SEC,
    MIGRATION_LOCK_FILENAME,
    WRITE_LOCK_FILENAME,
)


class GrowthDBError(RuntimeError):
    """Base error for GrowthDB infrastructure."""


class LockOrderViolationError(GrowthDBError):
    """Raised when locks are acquired out of order (must be migration -> write -> BEGIN IMMEDIATE)."""


class NestedTransactionError(GrowthDBError):
    """Raised when the same thread attempts a nested write_tx() on the same database path."""


class PreflightRejectedError(GrowthDBError):
    """Raised when a pre-BEGIN environment gate check fails on the target connection."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        self.detail = detail
        super().__init__(f"PREFLIGHT_REJECTED reason={reason}: {detail}")


class _ProcessAndThreadLock:
    """Re-entrant lock combining in-process threading.RLock and cross-process fcntl.flock."""

    def __init__(self, lock_path: Path) -> None:
        self._lock_path = lock_path
        self._rlock = threading.RLock()
        self._depth = 0
        self._fd: Optional[int] = None

    @property
    def lock_path(self) -> Path:
        return self._lock_path

    def acquire(self) -> None:
        self._rlock.acquire()
        try:
            if self._depth == 0:
                self._lock_path.parent.mkdir(parents=True, exist_ok=True)
                fd = os.open(str(self._lock_path), os.O_CREAT | os.O_RDWR, 0o600)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX)
                except BaseException:
                    os.close(fd)
                    raise
                self._fd = fd
            self._depth += 1
        except BaseException:
            self._rlock.release()
            raise

    def release(self) -> None:
        try:
            if self._depth <= 0:
                raise GrowthDBError(f"Lock {self._lock_path.name} released without matching acquire")
            self._depth -= 1
            if self._depth == 0 and self._fd is not None:
                fd = self._fd
                self._fd = None
                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                finally:
                    os.close(fd)
        finally:
            self._rlock.release()

    @contextlib.contextmanager
    def hold(self) -> Iterator[None]:
        self.acquire()
        try:
            yield
        finally:
            self.release()


def _is_retryable_sqlite_error(exc: sqlite3.OperationalError) -> bool:
    msg = str(exc).lower()
    return (
        "database is locked" in msg
        or "database table is locked" in msg
        or "database schema is locked" in msg
        or "busy" in msg
    )


class GrowthDB:
    """Single entry point for SQLite connections, locks, and transactions."""

    # Class-level registry ensures multiple GrowthDB instances pointing to the
    # same path in one process share the same RLock + flock coordinator.
    _registry_guard = threading.Lock()
    _lock_registry: dict[str, tuple[_ProcessAndThreadLock, _ProcessAndThreadLock]] = {}
    # Thread-local set of canonical db_path strings currently inside write_tx().
    # Prevents same-thread nested write transactions (both same-instance and
    # different-instance on the same DB path) without cross-path false positives.
    _active_write_tx_tls = threading.local()

    def __init__(
        self,
        db_path: Union[str, Path],
        *,
        busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        retry_base_delay_sec: float = DEFAULT_RETRY_BASE_DELAY_SEC,
        retry_max_delay_sec: float = DEFAULT_RETRY_MAX_DELAY_SEC,
    ) -> None:
        if busy_timeout_ms < 0:
            raise ValueError("busy_timeout_ms must be >= 0")
        if max_retries < 0:
            raise ValueError("max_retries must be >= 0")

        self.db_path = Path(db_path).resolve()
        self.busy_timeout_ms = busy_timeout_ms
        self.max_retries = max_retries
        self.retry_base_delay_sec = retry_base_delay_sec
        self.retry_max_delay_sec = retry_max_delay_sec

        self._tls = threading.local()
        self._migration_lock, self._write_lock = self._get_or_create_locks(self.db_path)

    @classmethod
    def _get_or_create_locks(
        cls, resolved_db_path: Path
    ) -> tuple[_ProcessAndThreadLock, _ProcessAndThreadLock]:
        lock_dir = resolved_db_path.parent
        key = str(lock_dir)
        with cls._registry_guard:
            pair = cls._lock_registry.get(key)
            if pair is None:
                mig_lock = _ProcessAndThreadLock(lock_dir / MIGRATION_LOCK_FILENAME)
                wrt_lock = _ProcessAndThreadLock(lock_dir / WRITE_LOCK_FILENAME)
                pair = (mig_lock, wrt_lock)
                cls._lock_registry[key] = pair
            return pair

    def _thread_depth(self, attr: str) -> int:
        return int(getattr(self._tls, attr, 0))

    def _inc_thread_depth(self, attr: str, delta: int) -> None:
        setattr(self._tls, attr, self._thread_depth(attr) + delta)

    @classmethod
    def _active_write_tx_paths(cls) -> set[str]:
        paths = getattr(cls._active_write_tx_tls, "paths", None)
        if paths is None:
            paths = set()
            cls._active_write_tx_tls.paths = paths
        return paths

    @contextlib.contextmanager
    def migration_lock(self) -> Iterator[None]:
        """Acquire migration lock (highest priority in lock hierarchy)."""
        if self._thread_depth("write_depth") > 0:
            raise LockOrderViolationError(
                "Lock order violation: cannot acquire migration_lock while holding write_lock. "
                "Required order: migration_lock -> write_lock -> BEGIN IMMEDIATE."
            )
        with self._migration_lock.hold():
            self._inc_thread_depth("migration_depth", 1)
            try:
                yield
            finally:
                self._inc_thread_depth("migration_depth", -1)

    @contextlib.contextmanager
    def write_lock(self) -> Iterator[None]:
        """Acquire write lock (second level in lock hierarchy)."""
        with self._write_lock.hold():
            self._inc_thread_depth("write_depth", 1)
            try:
                yield
            finally:
                self._inc_thread_depth("write_depth", -1)

    def _open_connection(self, *, enable_wal: bool = True) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        # isolation_level=None disables implicit sqlite3 transactions so we control
        # BEGIN IMMEDIATE / COMMIT / ROLLBACK deterministically.
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=self.busy_timeout_ms / 1000.0,
            isolation_level=None,
            check_same_thread=True,
        )
        conn.row_factory = sqlite3.Row
        try:
            conn.execute(f"PRAGMA busy_timeout = {self.busy_timeout_ms};")
            conn.execute("PRAGMA foreign_keys = ON;")
            if enable_wal:
                conn.execute("PRAGMA journal_mode = WAL;")
                conn.execute("PRAGMA synchronous = NORMAL;")
        except BaseException:
            conn.close()
            raise
        return conn

    def _sleep_backoff(self, attempt: int) -> None:
        delay = min(
            self.retry_max_delay_sec,
            self.retry_base_delay_sec * (2 ** attempt),
        )
        jitter = random.uniform(0.0, delay * 0.25)
        time.sleep(delay + jitter)

    @contextlib.contextmanager
    def read_conn(self) -> Iterator[sqlite3.Connection]:
        """Open a short-lived read connection with WAL, foreign_keys, and busy_timeout."""
        conn = self._open_connection(enable_wal=True)
        try:
            yield conn
        finally:
            conn.close()

    @contextlib.contextmanager
    def write_tx(
        self,
        *,
        pre_begin_check: Optional[Callable[[sqlite3.Connection], Any]] = None,
    ) -> Iterator[sqlite3.Connection]:
        """Execute a serialized write transaction: write_lock -> [pre_begin_check] -> BEGIN IMMEDIATE -> COMMIT/ROLLBACK.

        Guarantees:
        - Rejects same-thread nested write_tx() on the same canonical DB path immediately
          with NestedTransactionError (prevents self-deadlock / busy_timeout wait).
        - Acquires in-process RLock + cross-process fcntl.flock before opening transaction.
        - If `pre_begin_check` is provided, runs it on the exact transaction connection
          AFTER `_open_connection()` and BEFORE `BEGIN IMMEDIATE` inside the retry loop,
          re-running on every newly created retry connection. `PreflightRejectedError` is
          never retried and closes the connection immediately without mutating PRAGMAs.
        - Uses BEGIN IMMEDIATE with bounded exponential-backoff retries on transient SQLite lock errors.
        - Rolls back on ANY BaseException (including KeyboardInterrupt / SystemExit).
        - Reliably cleans up thread-local transaction state, closes the SQLite connection,
          and releases all locks before propagating exceptions.
        """
        canonical_path = str(self.db_path)
        active_paths = self._active_write_tx_paths()
        if canonical_path in active_paths:
            raise NestedTransactionError(
                f"Nested write_tx() detected on the same thread for database {canonical_path}. "
                "Same-thread nested write transactions are not supported."
            )

        with self.write_lock():
            active_paths.add(canonical_path)
            conn: Optional[sqlite3.Connection] = None
            try:
                # Acquire connection, run optional pre_begin_check, and BEGIN IMMEDIATE with bounded retries
                for attempt in range(self.max_retries + 1):
                    conn = self._open_connection(enable_wal=True)
                    try:
                        if pre_begin_check is not None:
                            pre_begin_check(conn)
                        conn.execute("BEGIN IMMEDIATE;")
                        break
                    except PreflightRejectedError:
                        conn.close()
                        conn = None
                        raise
                    except sqlite3.OperationalError as exc:
                        conn.close()
                        conn = None
                        if _is_retryable_sqlite_error(exc) and attempt < self.max_retries:
                            self._sleep_backoff(attempt)
                            continue
                        raise

                assert conn is not None
                try:
                    yield conn
                except BaseException:
                    if conn.in_transaction:
                        try:
                            conn.execute("ROLLBACK;")
                        except sqlite3.Error:
                            pass
                    raise
                else:
                    if conn.in_transaction:
                        conn.execute("COMMIT;")
            finally:
                active_paths.discard(canonical_path)
                if conn is not None:
                    if conn.in_transaction:
                        try:
                            conn.execute("ROLLBACK;")
                        except sqlite3.Error:
                            pass
                    conn.close()

    @contextlib.contextmanager
    def migration_tx(self) -> Iterator[sqlite3.Connection]:
        """Execute a migration transaction obeying migration_lock -> write_lock -> BEGIN IMMEDIATE."""
        with self.migration_lock():
            with self.write_tx() as conn:
                yield conn
