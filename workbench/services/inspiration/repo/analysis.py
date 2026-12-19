"""Repository for Inspiration Hub I2 analysis runs and actionable insights."""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Dict, List, Optional

from ..db import InspirationDB
from .assets import utc_now_iso


class InspirationAnalysisRepo:
    """Data access layer for `inspiration_analysis_runs` and `inspiration_insights`."""

    def __init__(self, db: InspirationDB) -> None:
        self.db = db

    def create_run(
        self,
        *,
        run_id: str,
        asset_id: str,
        file_sha256: str,
        provider: str,
        model_name: str,
        model_tier: Optional[str],
        is_mock: bool,
        prompt_version: str,
        schema_version: str,
        created_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        ts = created_at or utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO inspiration_analysis_runs (
                    run_id, asset_id, file_sha256, provider, model_name, model_tier,
                    is_mock, prompt_version, schema_version, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'running', ?)
                """,
                (
                    run_id,
                    asset_id,
                    file_sha256,
                    provider,
                    model_name,
                    model_tier,
                    1 if is_mock else 0,
                    prompt_version,
                    schema_version,
                    ts,
                ),
            )
            row = conn.execute(
                "SELECT * FROM inspiration_analysis_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            return dict(row)

    def finish_run_success(
        self,
        conn: sqlite3.Connection,
        *,
        run_id: str,
        value_verdict: str,
        value_score: float,
        action_recommendation: str,
        raw_output_json: str,
        parsed_json: str,
        latency_ms: int,
        finished_at: str,
    ) -> None:
        conn.execute(
            """
            UPDATE inspiration_analysis_runs
            SET status = 'succeeded',
                value_verdict = ?,
                value_score = ?,
                action_recommendation = ?,
                raw_output_json = ?,
                parsed_json = ?,
                latency_ms = ?,
                finished_at = ?
            WHERE run_id = ?
            """,
            (
                value_verdict,
                value_score,
                action_recommendation,
                raw_output_json,
                parsed_json,
                max(0, int(latency_ms)),
                finished_at,
                run_id,
            ),
        )

    def finish_run_failed(
        self,
        *,
        run_id: str,
        status: str,
        error_code: str,
        error_message: str,
        raw_output_json: Optional[str] = None,
        latency_ms: int = 0,
        finished_at: Optional[str] = None,
    ) -> None:
        ts = finished_at or utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                UPDATE inspiration_analysis_runs
                SET status = ?,
                    raw_output_json = ?,
                    latency_ms = ?,
                    error_code = ?,
                    error_message = ?,
                    finished_at = ?
                WHERE run_id = ?
                """,
                (status, raw_output_json, max(0, int(latency_ms)), error_code, error_message[:1000], ts, run_id),
            )

    def insert_insight(
        self,
        conn: sqlite3.Connection,
        *,
        insight_id: str,
        asset_id: str,
        run_id: Optional[str],
        origin_type: str,
        insight_kind: str,
        target_platform: Optional[str],
        title: str,
        body: str,
        payload: Optional[Dict[str, Any]] = None,
        action_priority: str = "normal",
        supersedes_insight_id: Optional[str] = None,
        now_iso: Optional[str] = None,
    ) -> None:
        ts = now_iso or utc_now_iso()
        conn.execute(
            """
            INSERT INTO inspiration_insights (
                insight_id, asset_id, run_id, origin_type, supersedes_insight_id,
                insight_kind, target_platform, title, body, payload_json,
                action_priority, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
            """,
            (
                insight_id,
                asset_id,
                run_id,
                origin_type,
                supersedes_insight_id,
                insight_kind,
                target_platform,
                title[:200],
                body[:4000],
                json.dumps(payload, ensure_ascii=False, sort_keys=True) if payload is not None else None,
                action_priority,
                ts,
                ts,
            ),
        )

    def get_asset_analysis(self, asset_id: str) -> Optional[Dict[str, Any]]:
        with self.db.read_conn() as conn:
            asset_row = conn.execute(
                "SELECT * FROM inspiration_assets WHERE asset_id = ?",
                (asset_id,),
            ).fetchone()
            if asset_row is None:
                return None
            runs = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM inspiration_analysis_runs WHERE asset_id = ? ORDER BY created_at DESC, rowid DESC",
                    (asset_id,),
                ).fetchall()
            ]
            insights = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT * FROM inspiration_insights
                    WHERE asset_id = ? AND status = 'active'
                    ORDER BY CASE action_priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END,
                             created_at DESC, rowid ASC
                    """,
                    (asset_id,),
                ).fetchall()
            ]
            latest_run = runs[0] if runs else None
            return {
                "asset": dict(asset_row),
                "latest_run": latest_run,
                "runs": runs,
                "insights": insights,
            }

    def list_analyzed_summary(self) -> List[Dict[str, Any]]:
        with self.db.read_conn() as conn:
            rows = conn.execute(
                """
                SELECT a.asset_id, a.rel_path, a.title, a.primary_category,
                       a.ingest_status, a.review_status, a.quality_score, a.latest_run_id,
                       r.provider, r.model_name, r.model_tier, r.is_mock,
                       r.value_verdict, r.value_score, r.action_recommendation,
                       r.parsed_json, r.latency_ms, r.created_at AS run_created_at
                FROM inspiration_assets a
                LEFT JOIN inspiration_analysis_runs r ON r.run_id = a.latest_run_id
                WHERE a.is_empty_content = 0
                ORDER BY COALESCE(r.value_score, 0) DESC, a.rel_path ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]
