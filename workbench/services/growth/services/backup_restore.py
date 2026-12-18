"""SQLite Online Backup, SHA-256 Manifest, and Verified Restore Service (S1.2.3 / S1.2.4).

Design guarantees & operational constraints:
- Uses SQLite Online Backup API (`sqlite3.Connection.backup`) so live WAL
  databases are copied consistently without WAL frame corruption.
- Stages every backup in a temporary directory and runs SHA-256 + `PRAGMA integrity_check`
  before atomically publishing to the final backup directory.
- Never overwrites an existing valid backup if a new backup fails or targets an existing ID.
- Pre-restore verification validates `manifest.json`, file existence, size, SHA-256,
  `PRAGMA integrity_check`, and `PRAGMA foreign_key_check`.
- Overwrite restore acquires `migration_lock -> write_lock` on the target DB's GrowthDB
  coordinator, checks SQLite writer lock + `PRAGMA wal_checkpoint(TRUNCATE)` `(busy, log, checkpointed)`
  results, creates and verifies an emergency backup of the original DB, stages & verifies
  the replacement in the target directory, atomically replaces the DB, cleans stale sidecars
  only AFTER replacement, and runs post-restore integrity + foreign-key verification.
- On replace or post-restore failure, rollback copies the emergency backup into an independent
  rollback staging file (never directly consuming the emergency backup), verifies it, and
  atomically restores it. If rollback fails, ALL files (target, emergency backup, staging files,
  sidecars) are preserved untouched for manual recovery.
- IMPORTANT LIMITATION: `fcntl.flock` is an advisory lock for processes following the GrowthDB
  protocol, and in SQLite WAL mode `BEGIN IMMEDIATE` / `BEGIN EXCLUSIVE` cannot prove that zero
  external read connections exist. Therefore, this tool does NOT claim arbitrary live online
  overwrite safety; production overwrite restores MUST still be performed offline with active
  services stopped.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Union

from ..db import GrowthDB


class BackupError(RuntimeError):
    """Raised when an online backup fails."""


class RestoreError(RuntimeError):
    """Raised when backup verification or restore fails."""


@dataclass(frozen=True)
class BackupManifest:
    backup_id: str
    created_at: str
    source_db_name: str
    backup_filename: str
    sha256: str
    byte_size: int
    schema_version: Optional[str]
    integrity_check: str
    table_counts: Dict[str, int]


@dataclass(frozen=True)
class RecoveryDrillReport:
    backup_id: str
    backup_dir: str
    restored_db_path: str
    sha256: str
    integrity_check: str
    foreign_key_errors: int
    table_count_match: bool
    source_table_counts: Dict[str, int]
    restored_table_counts: Dict[str, int]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _fsync_file(path: Path) -> None:
    fd = os.open(str(path), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _atomic_replace(src: Path, dst: Path) -> None:
    """Atomically replace dst with src (isolated helper for deterministic fault-injection testing)."""
    src.replace(dst)


def _cleanup_wal_sidecars(db_path: Path) -> None:
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(db_path) + suffix)
        if sidecar.exists():
            sidecar.unlink()


def _verify_no_unexpected_nonempty_wal(db_path: Path, *, phase: str) -> None:
    """Ensure no unexpected non-empty WAL sidecar exists after verification connections close.

    An absent or 0-byte WAL file is permitted. A non-empty WAL file (> 0 bytes) indicates
    uncheckpointed frames or unexpected external activity and fails safely without deleting
    the sidecar.
    """
    wal_sidecar = Path(str(db_path) + "-wal")
    if wal_sidecar.exists():
        wal_size = wal_sidecar.stat().st_size
        if wal_size > 0:
            raise RestoreError(
                f"Unexpected non-empty WAL sidecar detected during {phase} for {db_path}: "
                f"{wal_sidecar} ({wal_size} bytes). Sidecar was preserved untouched."
            )


def _format_preserved_artifacts(
    target_path: Path,
    emergency_backup: Optional[Path],
    staged_target: Optional[Path],
    rollback_staged: Optional[Path],
) -> str:
    wal_path = Path(str(target_path) + "-wal")
    shm_path = Path(str(target_path) + "-shm")
    wal_size = wal_path.stat().st_size if wal_path.exists() else 0
    items = [
        f"target={target_path} (exists={target_path.exists()})",
        f"target_wal={wal_path} (exists={wal_path.exists()}, size={wal_size})",
        f"target_shm={shm_path} (exists={shm_path.exists()})",
        f"emergency_backup={emergency_backup} (exists={emergency_backup.exists() if emergency_backup is not None else False})",
        f"staged_restore={staged_target} (exists={staged_target.exists() if staged_target is not None else False})",
        f"rollback_staged={rollback_staged} (exists={rollback_staged.exists() if rollback_staged is not None else False})",
    ]
    return ", ".join(items)


def _prepare_target_for_overwrite(target_path: Path) -> None:
    """Verify no external SQLite writer/WAL reader pins the target DB and checkpoint WAL cleanly.

    Note on SQLite WAL locking semantics:
    - GrowthDB's `migration_lock -> write_lock` coordinates processes using GrowthDB.
    - For external connections that bypassed GrowthDB, `BEGIN IMMEDIATE` detects active
      SQLite writers, and `PRAGMA wal_checkpoint(TRUNCATE)` inspects `(busy, log, checkpointed)`
      to detect active readers/writers holding WAL frames. In WAL mode, neither `BEGIN IMMEDIATE`
      nor `BEGIN EXCLUSIVE` can guarantee zero external readers exist after connection close;
      production overwrite restores must therefore still be performed offline.
    """
    conn: Optional[sqlite3.Connection] = None
    try:
        conn = sqlite3.connect(str(target_path), timeout=0.1, isolation_level=None)
        conn.execute("PRAGMA busy_timeout = 100;")
        try:
            conn.execute("BEGIN IMMEDIATE;")
            conn.execute("ROLLBACK;")
        except sqlite3.OperationalError as exc:
            raise RestoreError(
                f"Cannot safely overwrite target database {target_path}: active SQLite writer "
                f"detected outside GrowthDB lock protocol ({exc}). Stop all processes accessing "
                "the database and retry offline."
            ) from exc

        ckpt = conn.execute("PRAGMA wal_checkpoint(TRUNCATE);").fetchone()
        if ckpt is None or len(ckpt) < 3:
            raise RestoreError(
                f"Cannot safely overwrite target database {target_path}: unexpected "
                f"PRAGMA wal_checkpoint(TRUNCATE) result: {ckpt!r}"
            )
        busy, log_frames, checkpointed_frames = int(ckpt[0]), int(ckpt[1]), int(ckpt[2])
        if busy != 0:
            raise RestoreError(
                f"Cannot safely overwrite target database {target_path}: WAL checkpoint blocked "
                f"by active connection (busy={busy}, log={log_frames}, "
                f"checkpointed={checkpointed_frames}). Stop all processes accessing the database "
                "and retry offline."
            )
        if log_frames > 0 and checkpointed_frames < log_frames:
            raise RestoreError(
                f"Cannot safely overwrite target database {target_path}: incomplete WAL checkpoint "
                f"(busy={busy}, log={log_frames}, checkpointed={checkpointed_frames}). "
                "Refusing to overwrite."
            )
    except RestoreError:
        raise
    except sqlite3.Error as exc:
        raise RestoreError(
            f"Cannot safely prepare target database {target_path} for overwrite: {exc}"
        ) from exc
    finally:
        if conn is not None:
            if conn.in_transaction:
                try:
                    conn.execute("ROLLBACK;")
                except sqlite3.Error:
                    pass
            conn.close()

    wal_sidecar = Path(str(target_path) + "-wal")
    if wal_sidecar.exists() and wal_sidecar.stat().st_size > 0:
        raise RestoreError(
            f"Cannot safely overwrite target database {target_path}: WAL sidecar {wal_sidecar} "
            f"still has {wal_sidecar.stat().st_size} bytes after TRUNCATE checkpoint, indicating "
            "an active connection. Refusing to overwrite."
        )


def _collect_db_metadata(db_path: Path) -> tuple[Optional[str], str, Dict[str, int], int]:
    """Run PRAGMA integrity_check, PRAGMA foreign_key_check, schema version, and row counts."""
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        integrity_rows = conn.execute("PRAGMA integrity_check;").fetchall()
        integrity_values = [r[0] for r in integrity_rows]
        integrity_result = "ok" if integrity_values == ["ok"] else "; ".join(integrity_values)

        fk_errors = len(conn.execute("PRAGMA foreign_key_check;").fetchall())

        tables = [
            r[0]
            for r in conn.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
                ORDER BY name ASC
                """
            ).fetchall()
        ]
        table_counts: Dict[str, int] = {}
        for tbl in tables:
            cnt = conn.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0]
            table_counts[tbl] = int(cnt)

        schema_version: Optional[str] = None
        if "schema_migrations" in table_counts:
            row = conn.execute(
                "SELECT version FROM schema_migrations WHERE status = 'applied' ORDER BY version DESC LIMIT 1"
            ).fetchone()
            if row is not None:
                schema_version = str(row[0])

        return schema_version, integrity_result, table_counts, fk_errors
    finally:
        conn.close()


class GrowthBackupManager:
    """Handles verified online backups, manifest checks, restores, and recovery drills."""

    def __init__(self, backup_root: Union[str, Path]) -> None:
        self.backup_root = Path(backup_root).resolve()

    def create_backup(
        self,
        db: GrowthDB,
        *,
        backup_id: Optional[str] = None,
        pages_per_step: int = 100,
    ) -> BackupManifest:
        """Create a verified online SQLite backup without risking existing valid backups."""
        if not db.db_path.exists():
            raise BackupError(f"Source database does not exist: {db.db_path}")

        self.backup_root.mkdir(parents=True, exist_ok=True)
        ts_slug = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        bid = backup_id or f"backup_{ts_slug}_{uuid.uuid4().hex[:8]}"

        final_dir = self.backup_root / bid
        if final_dir.exists():
            raise BackupError(
                f"Backup directory already exists (refusing to overwrite existing backup): {final_dir}"
            )

        staging_dir = self.backup_root / f".tmp_{bid}_{uuid.uuid4().hex[:6]}"
        staging_dir.mkdir(parents=True, exist_ok=False)
        backup_filename = "growth.sqlite3"
        staged_db_path = staging_dir / backup_filename

        try:
            # Perform SQLite Online Backup API copy from a read connection
            with db.read_conn() as src_conn:
                dst_conn = sqlite3.connect(str(staged_db_path))
                try:
                    src_conn.backup(dst_conn, pages=pages_per_step)
                finally:
                    dst_conn.close()

            # Verify staged backup integrity before writing manifest or publishing
            schema_version, integrity_result, table_counts, fk_errors = _collect_db_metadata(
                staged_db_path
            )
            if integrity_result != "ok":
                raise BackupError(f"Staged backup failed PRAGMA integrity_check: {integrity_result}")
            if fk_errors > 0:
                raise BackupError(f"Staged backup failed PRAGMA foreign_key_check: {fk_errors} errors")

            digest = _sha256_file(staged_db_path)
            byte_size = staged_db_path.stat().st_size

            manifest = BackupManifest(
                backup_id=bid,
                created_at=_utc_now_iso(),
                source_db_name=db.db_path.name,
                backup_filename=backup_filename,
                sha256=digest,
                byte_size=byte_size,
                schema_version=schema_version,
                integrity_check=integrity_result,
                table_counts=table_counts,
            )

            manifest_path = staging_dir / "manifest.json"
            manifest_path.write_text(
                json.dumps(asdict(manifest), sort_keys=True, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

            # Atomic publish: only now does the backup become visible under backup_root
            staging_dir.rename(final_dir)
            return manifest
        except BaseException:
            # Clean up failed staging dir; existing valid backups under backup_root are untouched
            shutil.rmtree(staging_dir, ignore_errors=True)
            raise

    def verify_backup(self, backup_dir: Union[str, Path]) -> BackupManifest:
        """Verify manifest.json, file size, SHA-256, and SQLite integrity of a backup directory."""
        bdir = Path(backup_dir).resolve()
        manifest_path = bdir / "manifest.json"
        if not manifest_path.exists():
            raise RestoreError(f"Missing manifest.json in backup directory: {bdir}")

        try:
            raw = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest = BackupManifest(**raw)
        except Exception as exc:
            raise RestoreError(f"Corrupted manifest.json in {bdir}: {exc}") from exc

        db_file = bdir / manifest.backup_filename
        if not db_file.exists():
            raise RestoreError(f"Missing backup database file: {db_file}")

        actual_size = db_file.stat().st_size
        if actual_size != manifest.byte_size:
            raise RestoreError(
                f"Backup size mismatch for {db_file}: expected {manifest.byte_size}, got {actual_size}"
            )

        actual_sha256 = _sha256_file(db_file)
        if actual_sha256 != manifest.sha256:
            raise RestoreError(
                f"Backup SHA-256 mismatch for {db_file}: expected {manifest.sha256}, got {actual_sha256}"
            )

        _, integrity_result, _, fk_errors = _collect_db_metadata(db_file)
        if integrity_result != "ok":
            raise RestoreError(f"Backup failed PRAGMA integrity_check: {integrity_result}")
        if fk_errors > 0:
            raise RestoreError(f"Backup failed PRAGMA foreign_key_check: {fk_errors} errors")

        return manifest

    def restore_backup(
        self,
        backup_dir: Union[str, Path],
        target_db_path: Union[str, Path],
        *,
        overwrite: bool = False,
    ) -> BackupManifest:
        """Verify a backup and restore it cleanly under GrowthDB locks with rollback protection.

        Operational constraint: production overwrite restores must still be performed offline
        with active services stopped; advisory flock + WAL checkpoint checks cannot prevent
        arbitrary external processes from opening the file during the replace window.
        """
        # 1. Pre-restore verification of backup manifest, size, SHA-256, integrity & foreign keys
        manifest = self.verify_backup(backup_dir)
        source_file = Path(backup_dir).resolve() / manifest.backup_filename
        target_path = Path(target_db_path).resolve()

        # 2. Enforce default overwrite=False gate before creating directories or locks
        if target_path.exists() and not overwrite:
            raise RestoreError(
                f"Target database already exists and overwrite=False: {target_path}"
            )

        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_db = GrowthDB(target_path)

        # 3. Acquire target DB locks in strict order: migration_lock -> write_lock
        with target_db.migration_lock():
            with target_db.write_lock():
                target_existed = target_path.exists()
                if target_existed and not overwrite:
                    raise RestoreError(
                        f"Target database already exists and overwrite=False: {target_path}"
                    )

                emergency_backup: Optional[Path] = None
                staged_target = (
                    target_path.parent / f".restore_tmp_{uuid.uuid4().hex[:8]}_{target_path.name}"
                )
                replace_attempted = False
                preserve_scene_on_rollback_failure = False
                restore_phase = "init"

                try:
                    # 4. If overwriting an existing DB, check external locks & checkpoint WAL
                    if target_existed:
                        restore_phase = "prepare_target"
                        _prepare_target_for_overwrite(target_path)

                        # 5. Create and verify emergency backup of original DB before touching target
                        restore_phase = "emergency_backup"
                        emergency_backup = (
                            target_path.parent
                            / f".pre_restore_{uuid.uuid4().hex[:8]}_{target_path.name}"
                        )
                        shutil.copy2(target_path, emergency_backup)
                        _fsync_file(emergency_backup)
                        _, em_integrity, _, em_fk_errors = _collect_db_metadata(emergency_backup)
                        if em_integrity != "ok":
                            raise RestoreError(
                                f"Emergency backup of original DB failed PRAGMA integrity_check: "
                                f"{em_integrity}"
                            )
                        if em_fk_errors > 0:
                            raise RestoreError(
                                f"Emergency backup of original DB failed PRAGMA foreign_key_check: "
                                f"{em_fk_errors} errors"
                            )

                    # 6. Stage backup in target directory, fsync, and verify before replacing
                    restore_phase = "staging"
                    shutil.copy2(source_file, staged_target)
                    _fsync_file(staged_target)
                    _, staged_integrity, _, staged_fk_errors = _collect_db_metadata(staged_target)
                    if staged_integrity != "ok":
                        raise RestoreError(
                            f"Staged restore failed PRAGMA integrity_check: {staged_integrity}"
                        )
                    if staged_fk_errors > 0:
                        raise RestoreError(
                            f"Staged restore failed PRAGMA foreign_key_check: {staged_fk_errors}"
                        )

                    # 7. Atomically replace target DB; clean stale WAL/SHM only AFTER replacement
                    restore_phase = "atomic_replace"
                    replace_attempted = True
                    _atomic_replace(staged_target, target_path)
                    restore_phase = "sidecar_cleanup"
                    _cleanup_wal_sidecars(target_path)

                    # 8. Post-restore verification on the final target path (after connection close)
                    restore_phase = "post_restore_verify"
                    _, final_integrity, _, final_fk_errors = _collect_db_metadata(target_path)
                    if final_integrity != "ok":
                        raise RestoreError(
                            f"Post-restore PRAGMA integrity_check failed: {final_integrity}"
                        )
                    if final_fk_errors > 0:
                        raise RestoreError(
                            f"Post-restore PRAGMA foreign_key_check failed: {final_fk_errors}"
                        )
                    _verify_no_unexpected_nonempty_wal(target_path, phase="post_restore_verify")

                    # 10. Clean up emergency backup ONLY after final verification succeeds
                    if emergency_backup is not None and emergency_backup.exists():
                        emergency_backup.unlink()
                    return manifest

                except BaseException as restore_exc:
                    # 9. Rollback using an independent staging copy (never consume emergency_backup)
                    if replace_attempted and emergency_backup is not None and emergency_backup.exists():
                        rollback_staged = (
                            target_path.parent
                            / f".rollback_tmp_{uuid.uuid4().hex[:8]}_{target_path.name}"
                        )
                        rollback_phase = "rollback_copy"
                        try:
                            shutil.copy2(emergency_backup, rollback_staged)
                            _fsync_file(rollback_staged)
                            rollback_phase = "rollback_stage_verify"
                            _, rb_stg_int, _, rb_stg_fk = _collect_db_metadata(rollback_staged)
                            if rb_stg_int != "ok" or rb_stg_fk > 0:
                                raise RestoreError(
                                    f"Rollback staging verification failed: "
                                    f"integrity={rb_stg_int}, fk_errors={rb_stg_fk}"
                                )
                            rollback_phase = "rollback_replace"
                            _atomic_replace(rollback_staged, target_path)
                            rollback_phase = "rollback_sidecar_cleanup"
                            _cleanup_wal_sidecars(target_path)
                            rollback_phase = "post_rollback_verify"
                            _, rb_fin_int, _, rb_fin_fk = _collect_db_metadata(target_path)
                            if rb_fin_int != "ok" or rb_fin_fk > 0:
                                raise RestoreError(
                                    f"Post-rollback verification failed: "
                                    f"integrity={rb_fin_int}, fk_errors={rb_fin_fk}"
                                )
                            _verify_no_unexpected_nonempty_wal(
                                target_path, phase="post_rollback_verify"
                            )
                        except BaseException as rb_exc:
                            preserve_scene_on_rollback_failure = True
                            preserved = _format_preserved_artifacts(
                                target_path, emergency_backup, staged_target, rollback_staged
                            )
                            raise RestoreError(
                                f"Restore failed at phase={restore_phase} ({restore_exc}) AND "
                                f"rollback failed at phase={rollback_phase} ({rb_exc}). "
                                "All recovery artifacts have been preserved untouched for manual "
                                f"intervention: {preserved}"
                            ) from restore_exc
                        else:
                            # Rollback verified clean: remove temp & emergency files, report error
                            if staged_target.exists():
                                staged_target.unlink()
                            if emergency_backup.exists():
                                emergency_backup.unlink()
                            raise RestoreError(
                                f"Restore failed at phase={restore_phase} ({restore_exc}); "
                                f"original database was safely rolled back and verified at {target_path}."
                            ) from restore_exc
                    elif replace_attempted and not target_existed:
                        # Fresh restore (no prior DB to roll back): cleanly remove the unverified
                        # newly created target DB and sidecars; if cleanup fails, preserve scene
                        # and report all artifact paths explicitly.
                        try:
                            if target_path.exists():
                                target_path.unlink()
                            _cleanup_wal_sidecars(target_path)
                            if staged_target.exists():
                                staged_target.unlink()
                        except BaseException as cleanup_exc:
                            preserve_scene_on_rollback_failure = True
                            preserved = _format_preserved_artifacts(
                                target_path, None, staged_target, None
                            )
                            raise RestoreError(
                                f"Fresh restore failed at phase={restore_phase} ({restore_exc}) "
                                f"AND cleanup of newly created unverified target failed "
                                f"({cleanup_exc}); no prior database existed to roll back. "
                                f"Remaining artifacts were preserved for manual inspection: {preserved}"
                            ) from restore_exc
                        raise RestoreError(
                            f"Fresh restore failed at phase={restore_phase} ({restore_exc}); "
                            "no prior database existed to roll back, so the newly created "
                            f"unverified target database and sidecars at {target_path} were removed."
                        ) from restore_exc

                    if not preserve_scene_on_rollback_failure:
                        if staged_target.exists():
                            staged_target.unlink()
                        if not replace_attempted and emergency_backup is not None and emergency_backup.exists():
                            emergency_backup.unlink()
                    raise

    def list_backups(self) -> List[BackupManifest]:
        if not self.backup_root.exists():
            return []
        manifests: List[BackupManifest] = []
        for entry in sorted(self.backup_root.iterdir()):
            if not entry.is_dir() or entry.name.startswith(".tmp_"):
                continue
            manifest_path = entry / "manifest.json"
            if manifest_path.exists():
                raw = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifests.append(BackupManifest(**raw))
        return manifests

    def run_recovery_drill(
        self,
        db: GrowthDB,
        *,
        drill_work_dir: Optional[Union[str, Path]] = None,
    ) -> RecoveryDrillReport:
        """Execute an end-to-end backup -> isolated temp restore -> integrity & row-count parity drill."""
        manifest = self.create_backup(db)
        backup_dir = self.backup_root / manifest.backup_id

        if drill_work_dir is not None:
            work_root = Path(drill_work_dir).resolve()
            work_root.mkdir(parents=True, exist_ok=True)
            restored_path = work_root / f"restored_{manifest.backup_id}.sqlite3"
            self.restore_backup(backup_dir, restored_path, overwrite=True)
            _, integrity_result, restored_counts, fk_errors = _collect_db_metadata(restored_path)
            return RecoveryDrillReport(
                backup_id=manifest.backup_id,
                backup_dir=str(backup_dir),
                restored_db_path=str(restored_path),
                sha256=manifest.sha256,
                integrity_check=integrity_result,
                foreign_key_errors=fk_errors,
                table_count_match=(restored_counts == manifest.table_counts),
                source_table_counts=manifest.table_counts,
                restored_table_counts=restored_counts,
            )

        with tempfile.TemporaryDirectory(prefix="growth_recovery_drill_") as tmpdir:
            restored_path = Path(tmpdir) / f"restored_{manifest.backup_id}.sqlite3"
            self.restore_backup(backup_dir, restored_path, overwrite=True)
            _, integrity_result, restored_counts, fk_errors = _collect_db_metadata(restored_path)
            return RecoveryDrillReport(
                backup_id=manifest.backup_id,
                backup_dir=str(backup_dir),
                restored_db_path=str(restored_path),
                sha256=manifest.sha256,
                integrity_check=integrity_result,
                foreign_key_errors=fk_errors,
                table_count_match=(restored_counts == manifest.table_counts),
                source_table_counts=manifest.table_counts,
                restored_table_counts=restored_counts,
            )
