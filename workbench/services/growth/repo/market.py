"""Repository for market research, user needs, opportunities, tracks, and sub-topics."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Optional

from .base import BaseRepository, require_valid_platform, utc_now_iso


class MarketRepo(BaseRepository):
    """Manages market_signals, user_needs, content_opportunities, tracks, and sub_topics."""

    def upsert_track(
        self,
        *,
        track_id: str,
        name: str,
        description: Optional[str] = None,
        lifecycle_stage: str = "discovery",
    ) -> Dict[str, Any]:
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO tracks (track_id, name, description, lifecycle_stage, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(track_id) DO UPDATE SET
                    name = excluded.name,
                    description = excluded.description,
                    lifecycle_stage = excluded.lifecycle_stage,
                    updated_at = excluded.updated_at
                """,
                (track_id, name, description, lifecycle_stage, now, now),
            )
            row = conn.execute("SELECT * FROM tracks WHERE track_id = ?", (track_id,)).fetchone()
            return dict(row)

    def upsert_track_platform_state(
        self,
        *,
        track_id: str,
        platform: str,
        state: str = "untested",
        sample_publications: int = 0,
        win_rate: Optional[float] = None,
        last_evaluated_at: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        require_valid_platform(platform)
        ts = last_evaluated_at or utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO track_platform_states (
                    track_id, platform, state, sample_publications, win_rate, last_evaluated_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(track_id, platform) DO UPDATE SET
                    state = excluded.state,
                    sample_publications = excluded.sample_publications,
                    win_rate = excluded.win_rate,
                    last_evaluated_at = excluded.last_evaluated_at,
                    notes = excluded.notes
                """,
                (track_id, platform, state, sample_publications, win_rate, ts, notes),
            )
            row = conn.execute(
                "SELECT * FROM track_platform_states WHERE track_id = ? AND platform = ?",
                (track_id, platform),
            ).fetchone()
            return dict(row)

    def upsert_sub_topic(
        self,
        *,
        sub_topic_id: str,
        track_id: str,
        name: str,
        description: Optional[str] = None,
        status: str = "active",
    ) -> Dict[str, Any]:
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO sub_topics (sub_topic_id, track_id, name, description, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(sub_topic_id) DO UPDATE SET
                    name = excluded.name,
                    description = excluded.description,
                    status = excluded.status,
                    updated_at = excluded.updated_at
                """,
                (sub_topic_id, track_id, name, description, status, now, now),
            )
            row = conn.execute(
                "SELECT * FROM sub_topics WHERE sub_topic_id = ?",
                (sub_topic_id,),
            ).fetchone()
            return dict(row)

    def insert_market_signal(
        self,
        *,
        signal_id: str,
        source_type: str,
        source_name: str,
        title: str,
        observed_at: Optional[str] = None,
        source_url: Optional[str] = None,
        platform_hint: Optional[str] = None,
        summary: Optional[str] = None,
        signal_strength: Optional[float] = None,
        quality_score: Optional[float] = None,
        dedup_hash: Optional[str] = None,
        ingestion_batch_id: Optional[str] = None,
        raw_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        require_valid_platform(platform_hint, allow_none=True)
        ts = observed_at or utc_now_iso()
        dhash = dedup_hash or hashlib.sha256(
            f"{source_type}|{source_name}|{source_url or ''}|{title}".encode("utf-8")
        ).hexdigest()
        raw_json = json.dumps(raw_payload, sort_keys=True, ensure_ascii=False) if raw_payload is not None else None
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO market_signals (
                    signal_id, source_type, source_name, source_url, platform_hint,
                    title, summary, signal_strength, quality_score, dedup_hash,
                    observed_at, ingestion_batch_id, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    signal_id,
                    source_type,
                    source_name,
                    source_url,
                    platform_hint,
                    title,
                    summary,
                    signal_strength,
                    quality_score,
                    dhash,
                    ts,
                    ingestion_batch_id,
                    raw_json,
                ),
            )
            row = conn.execute(
                "SELECT * FROM market_signals WHERE signal_id = ?",
                (signal_id,),
            ).fetchone()
            return dict(row)

    def upsert_user_need(
        self,
        *,
        need_id: str,
        title: str,
        intent_type: str,
        description: Optional[str] = None,
        pain_level: Optional[float] = None,
        status: str = "active",
    ) -> Dict[str, Any]:
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO user_needs (
                    need_id, title, description, pain_level, intent_type, status, first_seen_at, last_seen_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(need_id) DO UPDATE SET
                    title = excluded.title,
                    description = excluded.description,
                    pain_level = excluded.pain_level,
                    intent_type = excluded.intent_type,
                    status = excluded.status,
                    last_seen_at = excluded.last_seen_at
                """,
                (need_id, title, description, pain_level, intent_type, status, now, now),
            )
            row = conn.execute("SELECT * FROM user_needs WHERE need_id = ?", (need_id,)).fetchone()
            return dict(row)

    def link_need_signal(self, *, need_id: str, signal_id: str, relevance_score: float = 1.0) -> None:
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO user_need_signals (need_id, signal_id, relevance_score, linked_at)
                VALUES (?, ?, ?, ?)
                """,
                (need_id, signal_id, relevance_score, utc_now_iso()),
            )

    def upsert_opportunity(
        self,
        *,
        opportunity_id: str,
        title: str,
        need_id: Optional[str] = None,
        target_platform: Optional[str] = None,
        angle_summary: Optional[str] = None,
        demand_score: Optional[float] = None,
        competition_score: Optional[float] = None,
        overall_score: Optional[float] = None,
        status: str = "candidate",
        expires_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        require_valid_platform(target_platform, allow_none=True)
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO content_opportunities (
                    opportunity_id, title, need_id, target_platform, angle_summary,
                    demand_score, competition_score, overall_score, status, expires_at,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(opportunity_id) DO UPDATE SET
                    title = excluded.title,
                    need_id = excluded.need_id,
                    target_platform = excluded.target_platform,
                    angle_summary = excluded.angle_summary,
                    demand_score = excluded.demand_score,
                    competition_score = excluded.competition_score,
                    overall_score = excluded.overall_score,
                    status = excluded.status,
                    expires_at = excluded.expires_at,
                    updated_at = excluded.updated_at
                """,
                (
                    opportunity_id,
                    title,
                    need_id,
                    target_platform,
                    angle_summary,
                    demand_score,
                    competition_score,
                    overall_score,
                    status,
                    expires_at,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM content_opportunities WHERE opportunity_id = ?",
                (opportunity_id,),
            ).fetchone()
            return dict(row)

    def link_track_opportunity(
        self, *, track_id: str, opportunity_id: str, fit_score: Optional[float] = None
    ) -> None:
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO track_opportunities (track_id, opportunity_id, fit_score, linked_at)
                VALUES (?, ?, ?, ?)
                """,
                (track_id, opportunity_id, fit_score, utc_now_iso()),
            )
