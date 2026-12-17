"""SQLite Online Backup, SHA-256 Manifest, and Verified Restore Service (S1.2.3).

Design guarantees:
- Uses SQLite Online Backup API (`sqlite3.Connection.backup`) so live WAL
  databases are copied consistently without WAL frame corruption.
- Stages every backup in a temporary directory and runs SHA-256 + `PRAGMA integrity_check`
  before atomically publishing to the final backup directory.
- Never overwrites an existing valid backup if a new backup fails or targets an existing ID.
- Pre-restore verification validates `manifest.json`, file existence, size, and SHA-256.
- Restores to a staging file first, verifies `PRAGMA integrity_check` + `PRAGMA foreign_key_check`,
  atomically promotes to the target path (cleaning stale target `-wal`/`-shm` sidecars),
  and runs a final post-restore `PRAGMA integrity_check` on the promoted target.
"""

from __future__ import annotations

import hashlib
import json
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
        """Verify a backup and restore it cleanly to target_db_path with post-restore integrity_check."""
        manifest = self.verify_backup(backup_dir)
        source_file = Path(backup_dir).resolve() / manifest.backup_filename
        target_path = Path(target_db_path).resolve()

        if target_path.exists() and not overwrite:
            raise RestoreError(
                f"Target database already exists and overwrite=False: {target_path}"
            )

        target_path.parent.mkdir(parents=True, exist_ok=True)
        staged_target = target_path.parent / f".restore_tmp_{uuid.uuid4().hex[:8]}_{target_path.name}"

        try:
            shutil.copy2(source_file, staged_target)

            # Verify staged copy before touching target_path
            _, staged_integrity, _, staged_fk_errors = _collect_db_metadata(staged_target)
            if staged_integrity != "ok":
                raise RestoreError(f"Staged restore failed PRAGMA integrity_check: {staged_integrity}")
            if staged_fk_errors > 0:
                raise RestoreError(f"Staged restore failed PRAGMA foreign_key_check: {staged_fk_errors}")

            # Clean stale WAL/SHM sidecars if replacing an existing target
            for suffix in ("-wal", "-shm"):
                sidecar = Path(str(target_path) + suffix)
                if sidecar.exists():
                    sidecar.unlink()

            staged_target.replace(target_path)

            # Post-restore verification on the final target path
            _, final_integrity, _, final_fk_errors = _collect_db_metadata(target_path)
            if final_integrity != "ok":
                raise RestoreError(f"Post-restore PRAGMA integrity_check failed: {final_integrity}")
            if final_fk_errors > 0:
                raise RestoreError(f"Post-restore PRAGMA foreign_key_check failed: {final_fk_errors}")

            return manifest
        except BaseException:
            if staged_target.exists():
                staged_target.unlink()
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
