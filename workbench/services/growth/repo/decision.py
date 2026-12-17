"""Repository for daily_publish_decisions, decision_inputs, and immutable decision_input_snapshots."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from ..schemas.resource_constraints import validate_resource_constraints
from .base import BaseRepository, require_valid_platform, utc_now_iso


class SnapshotIntegrityError(RuntimeError):
    """Raised when a decision_input_snapshot fails hash or archive verification."""


@dataclass(frozen=True)
class SnapshotVerificationResult:
    snapshot_sha256: str
    db_hash_valid: bool
    archive_path: Optional[str]
    archive_status: str  # 'no_archive' | 'ok' | 'archive_missing' | 'archive_hash_mismatch'
    ok: bool
    detail: str


def canonicalize_json_payload(payload: Any) -> Tuple[str, bytes, str]:
    """Serialize payload using V2.1 canonical JSON spec and compute UTF-8 SHA-256.

    Spec:
      json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
      SHA-256 over final stored UTF-8 raw bytes.
    """
    canonical_str = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    raw_bytes = canonical_str.encode("utf-8")
    digest = hashlib.sha256(raw_bytes).hexdigest()
    return canonical_str, raw_bytes, digest


class DecisionRepo(BaseRepository):
    """Manages publish decisions and content-addressed immutable input snapshots."""

    def save_input_snapshot(
        self,
        *,
        payload_type: str,
        payload: Any,
        archive_dir: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """Store an immutable content-addressed snapshot (deduplicated by SHA-256).

        If archive_dir is provided, writes the exact UTF-8 canonical JSON bytes to
        `<archive_dir>/<sha256>.json` atomically without overwriting an existing valid archive.
        """
        canonical_str, raw_bytes, sha256_hex = canonicalize_json_payload(payload)
        archive_path_str: Optional[str] = None

        if archive_dir is not None:
            adir = Path(archive_dir).resolve()
            adir.mkdir(parents=True, exist_ok=True)
            target_file = adir / f"{sha256_hex}.json"
            if target_file.exists():
                existing_hash = hashlib.sha256(target_file.read_bytes()).hexdigest()
                if existing_hash != sha256_hex:
                    raise SnapshotIntegrityError(
                        f"Existing archive file {target_file} hash mismatch: "
                        f"expected {sha256_hex}, got {existing_hash}"
                    )
            else:
                tmp_file = adir / f".tmp_{sha256_hex}.json"
                tmp_file.write_bytes(raw_bytes)
                tmp_file.replace(target_file)
            archive_path_str = str(target_file)

        now = utc_now_iso()
        with self.db.write_tx() as conn:
            existing = conn.execute(
                "SELECT * FROM decision_input_snapshots WHERE snapshot_sha256 = ?",
                (sha256_hex,),
            ).fetchone()
            if existing is not None:
                return dict(existing)

            conn.execute(
                """
                INSERT INTO decision_input_snapshots (
                    snapshot_sha256, payload_type, canonical_json, byte_size, archive_path, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    sha256_hex,
                    payload_type,
                    canonical_str,
                    len(raw_bytes),
                    archive_path_str,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM decision_input_snapshots WHERE snapshot_sha256 = ?",
                (sha256_hex,),
            ).fetchone()
            return dict(row)

    def verify_input_snapshot(
        self,
        snapshot_sha256: str,
        *,
        strict: bool = False,
    ) -> SnapshotVerificationResult:
        """Verify both DB canonical_json UTF-8 SHA-256 and external archive_path (if configured).

        Archive failure policy:
        - Never silently ignore or auto-overwrite missing/corrupted archive files.
        - Returns explicit archive_status ('archive_missing' or 'archive_hash_mismatch') with ok=False.
        - When strict=True, raises SnapshotIntegrityError on any failure.
        """
        with self.db.read_conn() as conn:
            row = conn.execute(
                "SELECT * FROM decision_input_snapshots WHERE snapshot_sha256 = ?",
                (snapshot_sha256,),
            ).fetchone()
        if row is None:
            raise KeyError(f"decision_input_snapshot not found: {snapshot_sha256}")

        db_bytes = row["canonical_json"].encode("utf-8")
        db_actual_hash = hashlib.sha256(db_bytes).hexdigest()
        db_hash_valid = db_actual_hash == snapshot_sha256

        archive_path = row["archive_path"]
        if not archive_path:
            archive_status = "no_archive"
            detail = "DB snapshot hash verified" if db_hash_valid else "DB canonical_json hash mismatch"
            ok = db_hash_valid
        else:
            p = Path(archive_path)
            if not p.exists():
                archive_status = "archive_missing"
                detail = f"Archive file missing: {archive_path}"
                ok = False
            else:
                file_hash = hashlib.sha256(p.read_bytes()).hexdigest()
                if file_hash != snapshot_sha256:
                    archive_status = "archive_hash_mismatch"
                    detail = (
                        f"Archive file hash mismatch at {archive_path}: "
                        f"expected {snapshot_sha256}, got {file_hash}"
                    )
                    ok = False
                else:
                    archive_status = "ok"
                    detail = (
                        "DB and archive hashes verified"
                        if db_hash_valid
                        else "DB hash mismatch despite valid archive"
                    )
                    ok = db_hash_valid

        result = SnapshotVerificationResult(
            snapshot_sha256=snapshot_sha256,
            db_hash_valid=db_hash_valid,
            archive_path=archive_path,
            archive_status=archive_status,
            ok=ok,
            detail=detail,
        )
        if strict and not result.ok:
            raise SnapshotIntegrityError(result.detail)
        return result

    def create_daily_decision(
        self,
        *,
        decision_id: str,
        decision_date: str,
        platform: str,
        recommended_count: int,
        decision_action: str,
        rationale_summary: str,
        resource_constraints: Dict[str, Any],
        status: str = "proposed",
    ) -> Dict[str, Any]:
        require_valid_platform(platform)
        if recommended_count < 0:
            raise ValueError("recommended_count must be >= 0")
        validate_resource_constraints(resource_constraints)
        constraints_str, _, _ = canonicalize_json_payload(resource_constraints)
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO daily_publish_decisions (
                    decision_id, decision_date, platform, recommended_count,
                    decision_action, rationale_summary, resource_constraints_json,
                    status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    decision_id,
                    decision_date,
                    platform,
                    recommended_count,
                    decision_action,
                    rationale_summary,
                    constraints_str,
                    status,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM daily_publish_decisions WHERE decision_id = ?",
                (decision_id,),
            ).fetchone()
            return dict(row)

    def attach_decision_input(
        self,
        *,
        decision_id: str,
        input_type: str,
        input_ref_id: str,
        payload: Any,
        archive_dir: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """Atomically save an immutable snapshot and link it to a decision."""
        snap = self.save_input_snapshot(
            payload_type=input_type,
            payload=payload,
            archive_dir=archive_dir,
        )
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            cur = conn.execute(
                """
                INSERT INTO decision_inputs (
                    decision_id, input_type, input_ref_id, snapshot_sha256, created_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (decision_id, input_type, input_ref_id, snap["snapshot_sha256"], now),
            )
            row = conn.execute(
                "SELECT * FROM decision_inputs WHERE decision_input_id = ?",
                (cur.lastrowid,),
            ).fetchone()
            return dict(row)

    def reconstruct_decision_inputs(self, decision_id: str) -> List[Dict[str, Any]]:
        """Reconstruct exact historical inputs used when a decision was made."""
        with self.db.read_conn() as conn:
            rows = conn.execute(
                """
                SELECT
                    di.decision_input_id,
                    di.decision_id,
                    di.input_type,
                    di.input_ref_id,
                    di.snapshot_sha256,
                    dis.canonical_json,
                    dis.archive_path,
                    dis.created_at AS snapshot_created_at
                FROM decision_inputs di
                JOIN decision_input_snapshots dis
                  ON di.snapshot_sha256 = dis.snapshot_sha256
                WHERE di.decision_id = ?
                ORDER BY di.decision_input_id ASC
                """,
                (decision_id,),
            ).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                d = dict(r)
                d["payload"] = json.loads(d["canonical_json"])
                out.append(d)
            return out
