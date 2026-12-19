"""Repository for Inspiration Hub I1 tables (scan runs, assets, aliases, contents, events)."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from ..db import InspirationDB


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class InspirationAssetRepo:
    """Data access layer for Inspiration Hub I1."""

    def __init__(self, db: InspirationDB) -> None:
        self.db = db

    # ── Scan runs ──────────────────────────────────────────────────────────

    def create_scan_run(
        self,
        *,
        scan_run_id: str,
        root_dir: str,
        trigger_source: str,
        started_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        ts = started_at or utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO inspiration_scan_runs (
                    scan_run_id, root_dir, trigger_source, started_at, status
                ) VALUES (?, ?, ?, ?, 'running')
                """,
                (scan_run_id, root_dir, trigger_source, ts),
            )
            row = conn.execute(
                "SELECT * FROM inspiration_scan_runs WHERE scan_run_id = ?",
                (scan_run_id,),
            ).fetchone()
            return dict(row)

    def finish_scan_run(
        self,
        *,
        scan_run_id: str,
        status: str,
        scanned_files: int,
        new_assets: int,
        new_versions: int,
        duplicate_files: int,
        skipped_empty: int,
        skipped_files: int,
        missing_marked: int,
        restored_count: int,
        error_count: int,
        error_summary: Optional[str] = None,
        finished_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        ts = finished_at or utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                UPDATE inspiration_scan_runs
                SET finished_at = ?,
                    status = ?,
                    scanned_files = ?,
                    new_assets = ?,
                    new_versions = ?,
                    duplicate_files = ?,
                    skipped_empty = ?,
                    skipped_files = ?,
                    missing_marked = ?,
                    restored_count = ?,
                    error_count = ?,
                    error_summary = ?
                WHERE scan_run_id = ?
                """,
                (
                    ts,
                    status,
                    scanned_files,
                    new_assets,
                    new_versions,
                    duplicate_files,
                    skipped_empty,
                    skipped_files,
                    missing_marked,
                    restored_count,
                    error_count,
                    error_summary,
                    scan_run_id,
                ),
            )
            row = conn.execute(
                "SELECT * FROM inspiration_scan_runs WHERE scan_run_id = ?",
                (scan_run_id,),
            ).fetchone()
            return dict(row)

    def list_scan_runs(self, *, limit: int = 20) -> List[Dict[str, Any]]:
        with self.db.read_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM inspiration_scan_runs ORDER BY started_at DESC, rowid DESC LIMIT ?",
                (max(1, min(100, int(limit))),),
            ).fetchall()
            return [dict(r) for r in rows]

    # ── Events (append-only) ───────────────────────────────────────────────

    def append_event(
        self,
        *,
        asset_id: str,
        event_type: str,
        actor: str,
        payload: Dict[str, Any],
        insight_id: Optional[str] = None,
        target_type: Optional[str] = None,
        target_entity_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        created_at: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> int:
        ts = created_at or utc_now_iso()
        payload_json = json.dumps(payload, sort_keys=True, ensure_ascii=False)

        def _exec(c: sqlite3.Connection) -> int:
            cur = c.execute(
                """
                INSERT INTO inspiration_conversion_events (
                    asset_id, insight_id, event_type, target_type, target_entity_id,
                    idempotency_key, actor, payload_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    asset_id,
                    insight_id,
                    event_type,
                    target_type,
                    target_entity_id,
                    idempotency_key,
                    actor,
                    payload_json,
                    ts,
                ),
            )
            return int(cur.lastrowid or 0)

        if conn is not None:
            return _exec(conn)
        with self.db.write_tx() as tx_conn:
            return _exec(tx_conn)

    # ── Asset & Alias helpers (usable inside caller transaction) ───────────

    def reconcile_asset_presence(
        self,
        conn: sqlite3.Connection,
        *,
        asset_id: str,
        scan_run_id: str,
        actor: str,
        now_iso: str,
    ) -> Dict[str, Any]:
        """Recompute asset.is_file_present and primary path from ALL aliases."""
        asset = conn.execute(
            "SELECT asset_id, rel_path, file_name, is_file_present FROM inspiration_assets WHERE asset_id = ?",
            (asset_id,),
        ).fetchone()
        if asset is None:
            return {"present": False, "switched": False, "became_missing": False, "became_restored": False}

        present_aliases = conn.execute(
            """
            SELECT alias_id, rel_path, is_primary
            FROM inspiration_asset_aliases
            WHERE asset_id = ? AND is_present = 1
            ORDER BY is_primary DESC, first_seen_at ASC, alias_id ASC
            """,
            (asset_id,),
        ).fetchall()

        old_present = int(asset["is_file_present"]) == 1
        old_rel = str(asset["rel_path"])

        if present_aliases:
            new_primary = present_aliases[0]
            new_rel = str(new_primary["rel_path"])
            new_name = new_rel.rsplit("/", 1)[-1]
            switched = False

            if int(new_primary["is_primary"]) != 1 or new_rel != old_rel:
                conn.execute(
                    "UPDATE inspiration_asset_aliases SET is_primary = 0 WHERE asset_id = ?",
                    (asset_id,),
                )
                conn.execute(
                    "UPDATE inspiration_asset_aliases SET is_primary = 1 WHERE alias_id = ?",
                    (new_primary["alias_id"],),
                )
                if new_rel != old_rel:
                    switched = True

            conn.execute(
                """
                UPDATE inspiration_assets
                SET is_file_present = 1,
                    rel_path = ?,
                    file_name = ?,
                    last_seen_scan_id = ?,
                    updated_at = ?
                WHERE asset_id = ?
                """,
                (new_rel, new_name, scan_run_id, now_iso, asset_id),
            )

            if switched:
                self.append_event(
                    asset_id=asset_id,
                    event_type="asset_primary_switched",
                    actor=actor,
                    payload={"from_rel_path": old_rel, "to_rel_path": new_rel, "scan_run_id": scan_run_id},
                    created_at=now_iso,
                    conn=conn,
                )

            became_restored = not old_present
            if became_restored:
                self.append_event(
                    asset_id=asset_id,
                    event_type="asset_file_restored",
                    actor=actor,
                    payload={"rel_path": new_rel, "scan_run_id": scan_run_id},
                    created_at=now_iso,
                    conn=conn,
                )
            return {"present": True, "switched": switched, "became_missing": False, "became_restored": became_restored}

        # No present aliases remain
        conn.execute(
            """
            UPDATE inspiration_assets
            SET is_file_present = 0,
                updated_at = ?
            WHERE asset_id = ?
            """,
            (now_iso, asset_id),
        )
        became_missing = old_present
        if became_missing:
            self.append_event(
                asset_id=asset_id,
                event_type="asset_file_missing",
                actor=actor,
                payload={"last_primary_rel_path": old_rel, "scan_run_id": scan_run_id},
                created_at=now_iso,
                conn=conn,
            )
        return {"present": False, "switched": False, "became_missing": became_missing, "became_restored": False}

    # ── Read queries ───────────────────────────────────────────────────────

    def get_overview(self) -> Dict[str, Any]:
        with self.db.read_conn() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM inspiration_assets").fetchone()[0])
            present_count = int(
                conn.execute("SELECT COUNT(*) FROM inspiration_assets WHERE is_file_present = 1").fetchone()[0]
            )
            missing_count = total - present_count
            alias_count = int(conn.execute("SELECT COUNT(*) FROM inspiration_asset_aliases").fetchone()[0])
            by_ingest = {
                str(r["ingest_status"]): int(r["cnt"])
                for r in conn.execute(
                    "SELECT ingest_status, COUNT(*) AS cnt FROM inspiration_assets GROUP BY ingest_status"
                ).fetchall()
            }
            by_review = {
                str(r["review_status"]): int(r["cnt"])
                for r in conn.execute(
                    "SELECT review_status, COUNT(*) AS cnt FROM inspiration_assets GROUP BY review_status"
                ).fetchall()
            }
            by_file_type = {
                str(r["file_type"]): int(r["cnt"])
                for r in conn.execute(
                    "SELECT file_type, COUNT(*) AS cnt FROM inspiration_assets GROUP BY file_type"
                ).fetchall()
            }
            by_category = {
                str(r["primary_category"]): int(r["cnt"])
                for r in conn.execute(
                    "SELECT primary_category, COUNT(*) AS cnt FROM inspiration_assets GROUP BY primary_category"
                ).fetchall()
            }
            latest_scan_row = conn.execute(
                "SELECT * FROM inspiration_scan_runs ORDER BY started_at DESC, rowid DESC LIMIT 1"
            ).fetchone()
            return {
                "total_assets": total,
                "present_assets": present_count,
                "missing_assets": missing_count,
                "total_aliases": alias_count,
                "by_ingest_status": by_ingest,
                "by_review_status": by_review,
                "by_file_type": by_file_type,
                "by_category": by_category,
                "latest_scan": dict(latest_scan_row) if latest_scan_row else None,
            }

    def list_assets(
        self,
        *,
        ingest_status: Optional[str] = None,
        review_status: Optional[str] = None,
        file_type: Optional[str] = None,
        primary_category: Optional[str] = None,
        present_only: Optional[bool] = None,
        query: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Dict[str, Any]:
        clauses: List[str] = []
        params: List[Any] = []

        if ingest_status:
            clauses.append("a.ingest_status = ?")
            params.append(ingest_status.strip())
        if review_status:
            clauses.append("a.review_status = ?")
            params.append(review_status.strip())
        if file_type:
            clauses.append("a.file_type = ?")
            params.append(file_type.strip())
        if primary_category:
            clauses.append("a.primary_category = ?")
            params.append(primary_category.strip())
        if present_only is True:
            clauses.append("a.is_file_present = 1")
        elif present_only is False:
            clauses.append("a.is_file_present = 0")
        if query and query.strip():
            escaped = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            like = f"%{escaped}%"
            clauses.append("(a.title LIKE ? ESCAPE '\\' OR a.rel_path LIKE ? ESCAPE '\\' OR COALESCE(a.summary, '') LIKE ? ESCAPE '\\')")
            params.extend([like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        lim = max(1, min(200, int(limit)))
        off = max(0, int(offset))

        with self.db.read_conn() as conn:
            total = int(
                conn.execute(
                    f"SELECT COUNT(*) FROM inspiration_assets a {where_sql}",
                    params,
                ).fetchone()[0]
            )
            rows = conn.execute(
                f"""
                SELECT a.*,
                       (SELECT COUNT(*) FROM inspiration_asset_aliases al WHERE al.asset_id = a.asset_id) AS alias_count,
                       (SELECT COUNT(*) FROM inspiration_asset_aliases al WHERE al.asset_id = a.asset_id AND al.is_present = 1) AS present_alias_count
                FROM inspiration_assets a
                {where_sql}
                ORDER BY a.updated_at DESC, a.created_at DESC, a.asset_id ASC
                LIMIT ? OFFSET ?
                """,
                [*params, lim, off],
            ).fetchall()
            return {
                "total": total,
                "limit": lim,
                "offset": off,
                "items": [dict(r) for r in rows],
            }

    def get_asset_detail(self, asset_id: str) -> Optional[Dict[str, Any]]:
        with self.db.read_conn() as conn:
            row = conn.execute(
                "SELECT * FROM inspiration_assets WHERE asset_id = ?",
                (asset_id,),
            ).fetchone()
            if row is None:
                return None
            asset = dict(row)
            aliases = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT * FROM inspiration_asset_aliases
                    WHERE asset_id = ?
                    ORDER BY is_primary DESC, is_present DESC, first_seen_at ASC
                    """,
                    (asset_id,),
                ).fetchall()
            ]
            contents = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT * FROM inspiration_asset_contents
                    WHERE asset_id = ?
                    ORDER BY extracted_at DESC, content_id DESC
                    """,
                    (asset_id,),
                ).fetchall()
            ]
            events = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT * FROM inspiration_conversion_events
                    WHERE asset_id = ?
                    ORDER BY created_at DESC, event_id DESC
                    LIMIT 100
                    """,
                    (asset_id,),
                ).fetchall()
            ]
            superseded_by = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT asset_id, rel_path, file_sha256, version_num, ingest_status, review_status, created_at
                    FROM inspiration_assets
                    WHERE supersedes_asset_id = ?
                    ORDER BY version_num ASC, created_at ASC
                    """,
                    (asset_id,),
                ).fetchall()
            ]
            return {
                "asset": asset,
                "aliases": aliases,
                "contents": contents,
                "events": events,
                "superseded_by": superseded_by,
            }
