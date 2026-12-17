"""Repository for ingestion_batches with strict accounting invariants."""

from __future__ import annotations

from typing import Any, Dict, Optional

from .base import BaseRepository, require_valid_platform, utc_now_iso


class IngestionBatchRepo(BaseRepository):
    """Manages ingestion_batches lifecycle and enforces count consistency."""

    def start_batch(
        self,
        *,
        batch_id: str,
        source_name: str,
        platform: Optional[str] = None,
        source_cursor: Optional[str] = None,
        started_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        require_valid_platform(platform, allow_none=True)
        ts = started_at or utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO ingestion_batches (
                    batch_id, source_name, platform, started_at, status,
                    total_count, inserted_count, skipped_count, failed_count, source_cursor
                ) VALUES (?, ?, ?, ?, 'running', 0, 0, 0, 0, ?)
                """,
                (batch_id, source_name, platform, ts, source_cursor),
            )
        return self.get_batch(batch_id)  # type: ignore[return-value]

    def finish_batch(
        self,
        *,
        batch_id: str,
        status: str,
        total_count: int,
        inserted_count: int,
        skipped_count: int,
        failed_count: int,
        error_summary: Optional[str] = None,
        finished_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        if total_count != inserted_count + skipped_count + failed_count:
            raise ValueError(
                f"Batch count mismatch: total_count ({total_count}) != "
                f"inserted ({inserted_count}) + skipped ({skipped_count}) + failed ({failed_count})"
            )
        ts = finished_at or utc_now_iso()
        with self.db.write_tx() as conn:
            cur = conn.execute(
                """
                UPDATE ingestion_batches
                SET status = ?,
                    finished_at = ?,
                    total_count = ?,
                    inserted_count = ?,
                    skipped_count = ?,
                    failed_count = ?,
                    error_summary = ?
                WHERE batch_id = ?
                """,
                (
                    status,
                    ts,
                    total_count,
                    inserted_count,
                    skipped_count,
                    failed_count,
                    error_summary,
                    batch_id,
                ),
            )
            if cur.rowcount == 0:
                raise KeyError(f"ingestion_batch not found: {batch_id}")
        return self.get_batch(batch_id)  # type: ignore[return-value]

    def get_batch(self, batch_id: str) -> Optional[Dict[str, Any]]:
        with self.db.read_conn() as conn:
            row = conn.execute(
                "SELECT * FROM ingestion_batches WHERE batch_id = ?",
                (batch_id,),
            ).fetchone()
            return dict(row) if row is not None else None
