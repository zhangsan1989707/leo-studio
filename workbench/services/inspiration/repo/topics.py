"""Repository for S1.4.5 candidate topics (`inspiration_topics`).

Bridges AI insights (growth_opportunity) to a human-reviewable candidate topic
with an explicit review state machine (pending_review -> adopted / rejected).

Invariants enforced here:
- UNIQUE(insight_id): one insight converts to at most one topic (idempotent).
- Topic fields are snapshotted from the insight on first conversion and then
  become independently editable; nothing in this repo ever rewrites them from
  a later insight/import.
"""

from __future__ import annotations

import json
import uuid
from typing import Any, Dict, List, Optional

from ..db import InspirationDB
from .assets import utc_now_iso

VALID_REVIEW_STATUSES = ("pending_review", "adopted", "rejected")

# Fields that a human may edit after the topic is created.
EDITABLE_FIELDS = (
    "title",
    "summary",
    "target_platform",
    "target_audience",
    "angle",
    "expected_value",
    "rationale",
    "evidence",
)


class TopicRepo:
    def __init__(self, db: InspirationDB) -> None:
        self.db = db

    def _topics_table_exists(self, conn) -> bool:
        return conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='inspiration_topics'"
        ).fetchone() is not None

    # ── Conversion ───────────────────────────────────────────────────────

    def create_topic_from_insight(self, insight_id: str) -> Optional[Dict[str, Any]]:
        """Idempotently snapshot a growth_opportunity insight into a candidate topic.

        Returns the existing topic if one already exists for this insight (no
        duplicate creation), or None if the insight is missing / not a
        growth_opportunity.
        """
        ts = utc_now_iso()
        with self.db.write_tx() as conn:
            existing = conn.execute(
                "SELECT * FROM inspiration_topics WHERE insight_id = ?", (insight_id,)
            ).fetchone()
            if existing is not None:
                return dict(existing)

            insight = conn.execute(
                "SELECT * FROM inspiration_insights WHERE insight_id = ?", (insight_id,)
            ).fetchone()
            if insight is None:
                return None
            if str(insight["insight_kind"]) != "growth_opportunity":
                return None

            payload: Dict[str, Any] = {}
            if insight["payload_json"]:
                try:
                    payload = json.loads(str(insight["payload_json"]))
                except (json.JSONDecodeError, TypeError):
                    payload = {}

            agent_provider: Optional[str] = None
            agent_model: Optional[str] = None
            if insight["run_id"]:
                run = conn.execute(
                    "SELECT provider, model_name FROM inspiration_analysis_runs WHERE run_id = ?",
                    (str(insight["run_id"]),),
                ).fetchone()
                if run is not None:
                    agent_provider = str(run["provider"])
                    agent_model = str(run["model_name"])

            topic_id = f"top_{uuid.uuid4().hex[:10]}"
            conn.execute(
                """
                INSERT INTO inspiration_topics (
                    topic_id, insight_id, asset_id, title, summary,
                    target_platform, target_audience, angle, expected_value,
                    rationale, evidence, agent_provider, agent_model,
                    review_status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_review', ?, ?)
                """,
                (
                    topic_id,
                    insight_id,
                    str(insight["asset_id"]),
                    str(insight["title"] or "未命名选题").strip(),
                    str(insight["body"] or "").strip() or None,
                    str(insight["target_platform"] or payload.get("target_platform") or "").strip() or None,
                    None,  # target_audience — no AI source, filled by human
                    None,  # angle — filled by human (or derived later)
                    str(payload.get("expected_value") or "").strip() or None,
                    str(payload.get("reason") or "").strip() or None,
                    None,  # evidence — no AI source, filled by human
                    agent_provider,
                    agent_model,
                    ts,
                    ts,
                ),
            )
            row = conn.execute(
                "SELECT * FROM inspiration_topics WHERE topic_id = ?", (topic_id,)
            ).fetchone()
            return dict(row)

    def auto_generate_topics(self) -> Dict[str, Any]:
        """Scan active growth_opportunity insights and create missing topics.

        Returns `{created, skipped_existing, total_eligible, needs_migration}`. Idempotent.
        """
        with self.db.read_conn() as conn:
            if not self._topics_table_exists(conn):
                # Migration 0004 not yet applied — explicitly signal needs_migration.
                return {
                    "created": 0,
                    "skipped_existing": 0,
                    "total_eligible": 0,
                    "needs_migration": True,
                }
            eligible = [
                str(r["insight_id"])
                for r in conn.execute(
                    """
                    SELECT insight_id FROM inspiration_insights
                    WHERE insight_kind = 'growth_opportunity' AND status = 'active'
                    ORDER BY created_at ASC, rowid ASC
                    """
                ).fetchall()
            ]
            existing_ids = {
                str(r["insight_id"])
                for r in conn.execute("SELECT insight_id FROM inspiration_topics").fetchall()
            }
        created = 0
        skipped_existing = 0
        for insight_id in eligible:
            if insight_id in existing_ids:
                skipped_existing += 1
                continue
            topic = self.create_topic_from_insight(insight_id)
            if topic is not None:
                created += 1
                existing_ids.add(insight_id)
        return {
            "created": created,
            "skipped_existing": skipped_existing,
            "total_eligible": len(eligible),
            "needs_migration": False,
        }

    # ── Reads ─────────────────────────────────────────────────────────────

    def list_topics(
        self,
        *,
        review_status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Dict[str, Any]:
        clauses: List[str] = []
        params: List[Any] = []
        if review_status:
            clauses.append("t.review_status = ?")
            params.append(review_status.strip())
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        lim = max(1, min(200, int(limit)))
        off = max(0, int(offset))
        with self.db.read_conn() as conn:
            if not self._topics_table_exists(conn):
                # Migration 0004 not yet applied — explicitly signal needs_migration.
                return {"total": 0, "limit": lim, "offset": off, "items": [], "needs_migration": True}
            total = int(
                conn.execute(f"SELECT COUNT(*) FROM inspiration_topics t {where}", params).fetchone()[0]
            )
            rows = conn.execute(
                f"""
                SELECT t.*, a.file_name AS asset_file_name, a.primary_category AS asset_category
                FROM inspiration_topics t
                LEFT JOIN inspiration_assets a ON a.asset_id = t.asset_id
                {where}
                ORDER BY CASE t.review_status WHEN 'pending_review' THEN 0 WHEN 'adopted' THEN 1 ELSE 2 END,
                         t.updated_at DESC, t.topic_id ASC
                LIMIT ? OFFSET ?
                """,
                [*params, lim, off],
            ).fetchall()
            return {"total": total, "limit": lim, "offset": off, "items": [dict(r) for r in rows], "needs_migration": False}

    def get_topic(self, topic_id: str) -> Optional[Dict[str, Any]]:
        with self.db.read_conn() as conn:
            if not self._topics_table_exists(conn):
                return None
            row = conn.execute(
                "SELECT * FROM inspiration_topics WHERE topic_id = ?", (topic_id,)
            ).fetchone()
            if row is None:
                return None
            topic = dict(row)
            asset = conn.execute(
                "SELECT * FROM inspiration_assets WHERE asset_id = ?", (topic["asset_id"],)
            ).fetchone()
            insight = conn.execute(
                "SELECT * FROM inspiration_insights WHERE insight_id = ?", (topic["insight_id"],)
            ).fetchone()
            video_tasks = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT task_id, slug, title, engine_type, target_platform,
                           production_status, technical_qc_status, content_quality_status,
                           publishing_status, created_at
                    FROM video_production_tasks WHERE topic_id = ? ORDER BY created_at DESC
                    """,
                    (topic_id,),
                ).fetchall()
            ]
            return {
                "topic": topic,
                "asset": dict(asset) if asset else None,
                "insight": dict(insight) if insight else None,
                "video_tasks": video_tasks,
            }

    # ── Human review & edit ──────────────────────────────────────────────

    def update_topic(self, topic_id: str, patch: Dict[str, Any]) -> Dict[str, Any]:
        """Edit human-editable fields. Unknown/readonly fields are ignored."""
        ts = utc_now_iso()
        fields = {k: patch[k] for k in EDITABLE_FIELDS if k in patch}
        if not fields:
            # Nothing to change; return current row.
            with self.db.read_conn() as conn:
                row = conn.execute(
                    "SELECT * FROM inspiration_topics WHERE topic_id = ?", (topic_id,)
                ).fetchone()
                if row is None:
                    raise KeyError(topic_id)
                return dict(row)
        if "title" in fields and not str(fields.get("title") or "").strip():
            raise ValueError("title 不能为空")
        set_sql = ", ".join(f"{k} = ?" for k in fields)
        params = list(fields.values()) + [ts, topic_id]
        with self.db.write_tx() as conn:
            cur = conn.execute(
                f"UPDATE inspiration_topics SET {set_sql}, updated_at = ? WHERE topic_id = ?",
                params,
            )
            if cur.rowcount == 0:
                raise KeyError(topic_id)
            row = conn.execute(
                "SELECT * FROM inspiration_topics WHERE topic_id = ?", (topic_id,)
            ).fetchone()
            return dict(row)

    def review_topic(self, topic_id: str, status: str, reviewer: Optional[str]) -> Dict[str, Any]:
        if status not in VALID_REVIEW_STATUSES:
            raise ValueError(f"Invalid review_status: {status}")
        ts = utc_now_iso()
        with self.db.write_tx() as conn:
            cur = conn.execute(
                """
                UPDATE inspiration_topics
                SET review_status = ?, reviewed_by = ?, reviewed_at = ?, updated_at = ?
                WHERE topic_id = ?
                """,
                (status, (reviewer or "").strip() or None, ts, ts, topic_id),
            )
            if cur.rowcount == 0:
                raise KeyError(topic_id)
            row = conn.execute(
                "SELECT * FROM inspiration_topics WHERE topic_id = ?", (topic_id,)
            ).fetchone()
            return dict(row)
