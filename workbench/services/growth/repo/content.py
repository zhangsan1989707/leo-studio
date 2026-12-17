"""Repository for contents, content_platform_targets, and content_publications."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from .base import BaseRepository, require_valid_platform, utc_now_iso


class ContentRepo(BaseRepository):
    """Manages local contents, V2.1 platform targets, and decoupled online publications."""

    def upsert_content(
        self,
        *,
        content_id: str,
        title: str,
        asset_type: str,
        length_bucket: str,
        local_slug: Optional[str] = None,
        track_id: Optional[str] = None,
        sub_topic_id: Optional[str] = None,
        status: str = "draft",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        now = utc_now_iso()
        meta_json = json.dumps(metadata, sort_keys=True, ensure_ascii=False) if metadata is not None else None
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO contents (
                    content_id, local_slug, title, asset_type, length_bucket,
                    track_id, sub_topic_id, status, created_at, updated_at, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(content_id) DO UPDATE SET
                    local_slug = excluded.local_slug,
                    title = excluded.title,
                    asset_type = excluded.asset_type,
                    length_bucket = excluded.length_bucket,
                    track_id = excluded.track_id,
                    sub_topic_id = excluded.sub_topic_id,
                    status = excluded.status,
                    updated_at = excluded.updated_at,
                    metadata_json = excluded.metadata_json
                """,
                (
                    content_id,
                    local_slug,
                    title,
                    asset_type,
                    length_bucket,
                    track_id,
                    sub_topic_id,
                    status,
                    now,
                    now,
                    meta_json,
                ),
            )
        return self.get_content(content_id)  # type: ignore[return-value]

    def get_content(self, content_id: str) -> Optional[Dict[str, Any]]:
        with self.db.read_conn() as conn:
            row = conn.execute(
                "SELECT * FROM contents WHERE content_id = ?",
                (content_id,),
            ).fetchone()
            return dict(row) if row is not None else None

    def upsert_platform_target(
        self,
        *,
        content_id: str,
        platform: str,
        planned_publish_date: Optional[str] = None,
        priority_score: Optional[float] = None,
        target_status: str = "planned",
        decision_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        require_valid_platform(platform)
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO content_platform_targets (
                    content_id, platform, planned_publish_date, priority_score,
                    target_status, decision_id, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(content_id, platform) DO UPDATE SET
                    planned_publish_date = excluded.planned_publish_date,
                    priority_score = excluded.priority_score,
                    target_status = excluded.target_status,
                    decision_id = excluded.decision_id,
                    updated_at = excluded.updated_at
                """,
                (
                    content_id,
                    platform,
                    planned_publish_date,
                    priority_score,
                    target_status,
                    decision_id,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM content_platform_targets WHERE content_id = ? AND platform = ?",
                (content_id, platform),
            ).fetchone()
            return dict(row)

    def upsert_publication(
        self,
        *,
        pub_id: str,
        platform: str,
        platform_item_id: str,
        title: str,
        asset_type: str,
        length_bucket: str,
        published_at: str,
        content_id: Optional[str] = None,
        publish_status: str = "published",
        match_confidence: str = "unmatched",
        ingestion_batch_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        require_valid_platform(platform)
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO content_publications (
                    pub_id, content_id, platform, platform_item_id, title,
                    asset_type, length_bucket, published_at, publish_status,
                    match_confidence, ingestion_batch_id, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(pub_id) DO UPDATE SET
                    content_id = excluded.content_id,
                    title = excluded.title,
                    asset_type = excluded.asset_type,
                    length_bucket = excluded.length_bucket,
                    published_at = excluded.published_at,
                    publish_status = excluded.publish_status,
                    match_confidence = excluded.match_confidence,
                    ingestion_batch_id = excluded.ingestion_batch_id,
                    updated_at = excluded.updated_at
                """,
                (
                    pub_id,
                    content_id,
                    platform,
                    platform_item_id,
                    title,
                    asset_type,
                    length_bucket,
                    published_at,
                    publish_status,
                    match_confidence,
                    ingestion_batch_id,
                    now,
                    now,
                ),
            )
        return self.get_publication(pub_id)  # type: ignore[return-value]

    def get_publication(self, pub_id: str) -> Optional[Dict[str, Any]]:
        with self.db.read_conn() as conn:
            row = conn.execute(
                "SELECT * FROM content_publications WHERE pub_id = ?",
                (pub_id,),
            ).fetchone()
            return dict(row) if row is not None else None

    def list_publications_by_content(self, content_id: str) -> List[Dict[str, Any]]:
        with self.db.read_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM content_publications WHERE content_id = ? ORDER BY published_at ASC",
                (content_id,),
            ).fetchall()
            return [dict(r) for r in rows]
