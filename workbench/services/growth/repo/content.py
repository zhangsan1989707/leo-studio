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

    def _has_override_columns(self, conn: Any) -> bool:
        cols = {
            r[1]
            for r in conn.execute("PRAGMA table_info(content_platform_targets)").fetchall()
        }
        return {"plan_source", "override_action", "override_reason", "confirmed_at", "confirmed_by"}.issubset(cols)

    def upsert_platform_target(
        self,
        *,
        content_id: str,
        platform: str,
        planned_publish_date: Optional[str] = None,
        priority_score: Optional[float] = None,
        target_status: str = "planned",
        decision_id: Optional[str] = None,
        plan_source: str = "system",
        override_action: Optional[str] = None,
        override_reason: Optional[str] = None,
        confirmed_at: Optional[str] = None,
        confirmed_by: Optional[str] = None,
        protect_manual: bool = True,
    ) -> Dict[str, Any]:
        require_valid_platform(platform)
        if plan_source not in ("system", "manual"):
            raise ValueError(f"Invalid plan_source: {plan_source!r}")
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            has_ext = self._has_override_columns(conn)
            existing = conn.execute(
                "SELECT * FROM content_platform_targets WHERE content_id = ? AND platform = ?",
                (content_id, platform),
            ).fetchone()
            if existing is not None:
                ex = dict(existing)
                # Never overwrite an already published record via recommendation/plan upsert
                if ex.get("target_status") == "published" and target_status != "published":
                    return ex
                # Never allow system auto-recommendation to overwrite a manually confirmed target
                if (
                    protect_manual
                    and has_ext
                    and plan_source == "system"
                    and ex.get("plan_source") == "manual"
                    and ex.get("target_status") in ("planned", "queued")
                ):
                    return ex

            if has_ext:
                conn.execute(
                    """
                    INSERT INTO content_platform_targets (
                        content_id, platform, planned_publish_date, priority_score,
                        target_status, decision_id, plan_source, override_action,
                        override_reason, confirmed_at, confirmed_by, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(content_id, platform) DO UPDATE SET
                        planned_publish_date = excluded.planned_publish_date,
                        priority_score = excluded.priority_score,
                        target_status = excluded.target_status,
                        decision_id = excluded.decision_id,
                        plan_source = excluded.plan_source,
                        override_action = excluded.override_action,
                        override_reason = excluded.override_reason,
                        confirmed_at = excluded.confirmed_at,
                        confirmed_by = excluded.confirmed_by,
                        updated_at = excluded.updated_at
                    """,
                    (
                        content_id,
                        platform,
                        planned_publish_date,
                        priority_score,
                        target_status,
                        decision_id,
                        plan_source,
                        override_action,
                        override_reason,
                        confirmed_at,
                        confirmed_by,
                        now,
                        now,
                    ),
                )
            else:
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

    def list_platform_targets(
        self,
        *,
        platform: Optional[str] = None,
        planned_date: Optional[str] = None,
        statuses: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []
        if platform:
            require_valid_platform(platform)
            clauses.append("t.platform = ?")
            params.append(platform)
        if planned_date:
            clauses.append("t.planned_publish_date = ?")
            params.append(planned_date)
        if statuses:
            ph = ",".join("?" for _ in statuses)
            clauses.append(f"t.target_status IN ({ph})")
            params.extend(statuses)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.db.read_conn() as conn:
            has_ext = self._has_override_columns(conn)
            order_sql = (
                "ORDER BY CASE WHEN t.plan_source = 'manual' THEN 0 ELSE 1 END, "
                "COALESCE(t.priority_score, 0) DESC, t.target_id ASC"
                if has_ext
                else "ORDER BY COALESCE(t.priority_score, 0) DESC, t.target_id ASC"
            )
            rows = conn.execute(
                f"""
                SELECT t.*, c.local_slug, c.title AS content_title, c.asset_type, c.status AS content_status
                FROM content_platform_targets t
                JOIN contents c ON c.content_id = t.content_id
                {where}
                {order_sql}
                """,
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def record_manual_plan_action(
        self,
        *,
        platform: str,
        content_id: str,
        title: str,
        action: str,
        target_date: str,
        local_slug: Optional[str] = None,
        asset_type: str = "short_video",
        length_bucket: str = "short",
        defer_to_date: Optional[str] = None,
        replace_content_id: Optional[str] = None,
        priority_score: Optional[float] = None,
        reason: Optional[str] = None,
        actor: str = "workbench_user",
        decision_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Persist a manual tomorrow-plan decision (adopt/defer/expedite/replace/unconfirm).

        Guarantees:
        - Never sets target_status='published' (only real publish events update published state).
        - Never modifies confirmed plans on other dates or platforms.
        - Idempotent on repeated calls for the same (content_id, platform, action, target_date).
        """
        require_valid_platform(platform)
        clean_action = (action or "").strip().lower()
        allowed = ("adopt", "defer", "expedite", "replace", "skip", "unconfirm")
        if clean_action not in allowed:
            raise ValueError(f"Unsupported manual plan action '{action}'; allowed: {list(allowed)}")
        if asset_type not in ("short_video", "long_video", "article", "image_post"):
            asset_type = "article" if platform in ("wechat_mp", "toutiao") else "short_video"
        if length_bucket not in ("short", "medium", "long", "unknown"):
            length_bucket = "short"

        now = utc_now_iso()
        with self.db.write_tx() as conn:
            has_ext = self._has_override_columns(conn)
            c_row = conn.execute(
                "SELECT content_id, local_slug, status FROM contents WHERE content_id = ?",
                (content_id,),
            ).fetchone()
            if c_row is None and local_slug:
                c_row = conn.execute(
                    "SELECT content_id, local_slug, status FROM contents WHERE local_slug = ?",
                    (local_slug,),
                ).fetchone()
                if c_row is not None:
                    content_id = str(c_row["content_id"])
            if c_row is None:
                conn.execute(
                    """
                    INSERT INTO contents (
                        content_id, local_slug, title, asset_type, length_bucket,
                        status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 'ready', ?, ?)
                    """,
                    (content_id, local_slug, title or content_id, asset_type, length_bucket, now, now),
                )

            existing = conn.execute(
                "SELECT * FROM content_platform_targets WHERE content_id = ? AND platform = ?",
                (content_id, platform),
            ).fetchone()
            if existing is not None and existing["target_status"] == "published":
                raise ValueError(
                    f"Content '{content_id}' is already published on '{platform}' and cannot be modified by plan override."
                )

            if clean_action == "adopt":
                new_date = target_date
                new_status = "queued"
                new_priority = priority_score if priority_score is not None else 92.0
                new_source = "manual"
                new_confirmed_at = now
                new_confirmed_by = actor
            elif clean_action == "expedite":
                new_date = target_date
                new_status = "queued"
                new_priority = priority_score if priority_score is not None else 99.0
                new_source = "manual"
                new_confirmed_at = now
                new_confirmed_by = actor
            elif clean_action == "defer":
                new_date = defer_to_date or target_date
                new_status = "planned"
                new_priority = priority_score if priority_score is not None else 60.0
                new_source = "manual"
                new_confirmed_at = now
                new_confirmed_by = actor
            elif clean_action == "skip":
                new_date = target_date
                new_status = "skipped"
                new_priority = priority_score if priority_score is not None else 10.0
                new_source = "manual"
                new_confirmed_at = now
                new_confirmed_by = actor
            elif clean_action == "replace":
                new_date = target_date
                new_status = "queued"
                new_priority = priority_score if priority_score is not None else 96.0
                new_source = "manual"
                new_confirmed_at = now
                new_confirmed_by = actor
                if replace_content_id and replace_content_id != content_id:
                    rep_row = conn.execute(
                        "SELECT * FROM content_platform_targets WHERE content_id = ? AND platform = ?",
                        (replace_content_id, platform),
                    ).fetchone()
                    if rep_row is not None and rep_row["target_status"] != "published":
                        if has_ext:
                            conn.execute(
                                """
                                UPDATE content_platform_targets
                                SET target_status = 'skipped',
                                    plan_source = 'manual',
                                    override_action = 'skip',
                                    override_reason = ?,
                                    confirmed_at = ?,
                                    confirmed_by = ?,
                                    updated_at = ?
                                WHERE content_id = ? AND platform = ?
                                """,
                                (
                                    f"Replaced by {content_id} ({reason or 'manual replace'})",
                                    now,
                                    actor,
                                    now,
                                    replace_content_id,
                                    platform,
                                ),
                            )
                        else:
                            conn.execute(
                                "UPDATE content_platform_targets SET target_status = 'skipped', updated_at = ? WHERE content_id = ? AND platform = ?",
                                (now, replace_content_id, platform),
                            )
            else:  # unconfirm
                new_date = target_date
                new_status = "planned"
                new_priority = priority_score if priority_score is not None else 80.0
                new_source = "system"
                new_confirmed_at = None
                new_confirmed_by = None

            new_priority = max(0.0, min(100.0, float(new_priority)))
            if has_ext:
                conn.execute(
                    """
                    INSERT INTO content_platform_targets (
                        content_id, platform, planned_publish_date, priority_score,
                        target_status, decision_id, plan_source, override_action,
                        override_reason, confirmed_at, confirmed_by, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(content_id, platform) DO UPDATE SET
                        planned_publish_date = excluded.planned_publish_date,
                        priority_score = excluded.priority_score,
                        target_status = excluded.target_status,
                        decision_id = COALESCE(excluded.decision_id, content_platform_targets.decision_id),
                        plan_source = excluded.plan_source,
                        override_action = excluded.override_action,
                        override_reason = excluded.override_reason,
                        confirmed_at = excluded.confirmed_at,
                        confirmed_by = excluded.confirmed_by,
                        updated_at = excluded.updated_at
                    """,
                    (
                        content_id,
                        platform,
                        new_date,
                        new_priority,
                        new_status,
                        decision_id,
                        new_source,
                        None if clean_action == "unconfirm" else clean_action,
                        reason,
                        new_confirmed_at,
                        new_confirmed_by,
                        now,
                        now,
                    ),
                )
            else:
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
                        decision_id = COALESCE(excluded.decision_id, content_platform_targets.decision_id),
                        updated_at = excluded.updated_at
                    """,
                    (content_id, platform, new_date, new_priority, new_status, decision_id, now, now),
                )
            out = conn.execute(
                "SELECT * FROM content_platform_targets WHERE content_id = ? AND platform = ?",
                (content_id, platform),
            ).fetchone()
            return dict(out)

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
