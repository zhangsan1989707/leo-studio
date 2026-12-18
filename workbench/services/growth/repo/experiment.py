"""Repository for S1.3.1 formal experiment lifecycle tables:
- experiments
- experiment_assignments
- experiment_evaluations
- experiment_conclusions
- experiment_events (append-only audit log)
"""

from __future__ import annotations

import contextlib
import json
import sqlite3
from typing import Any, Dict, List, Optional, Sequence

from .base import BaseRepository, require_valid_platform, utc_now_iso


class ExperimentConflictError(ValueError):
    """Raised when two running experiments overlap in time on the same platform & variable."""


class ExperimentStateError(ValueError):
    """Raised when an experiment or conclusion state transition violates lifecycle rules."""


def _require_non_empty(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


class ExperimentRepo(BaseRepository):
    """Manages controlled content experiments, samples, evaluations, conclusions, and audit events."""

    def _write_scope(self, conn: Optional[sqlite3.Connection]):
        return contextlib.nullcontext(conn) if conn is not None else self.db.write_tx()

    def _read_scope(self, conn: Optional[sqlite3.Connection]):
        return contextlib.nullcontext(conn) if conn is not None else self.db.read_conn()

    # ------------------------------------------------------------------
    # Experiments
    # ------------------------------------------------------------------
    def create_experiment(
        self,
        *,
        experiment_id: str,
        name: str,
        hypothesis: str,
        platform: str,
        variable_name: str,
        control_desc: str,
        treatment_desc: str,
        primary_metric: str,
        start_at: str,
        end_at: str,
        status: str = "draft",
        min_sample_per_arm: int = 5,
        secondary_metrics: Optional[Sequence[str]] = None,
        guardrail_metrics: Optional[Sequence[str]] = None,
        actual_started_at: Optional[str] = None,
        actual_ended_at: Optional[str] = None,
        stop_reason: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Dict[str, Any]:
        require_valid_platform(platform)
        if end_at <= start_at:
            raise ValueError(f"end_at ({end_at}) must be strictly greater than start_at ({start_at})")
        now = utc_now_iso()
        resolved_started_at = actual_started_at
        if status == "running" and resolved_started_at is None:
            resolved_started_at = now
        sec_json = (
            json.dumps(list(secondary_metrics), ensure_ascii=False)
            if secondary_metrics is not None
            else None
        )
        guard_json = (
            json.dumps(list(guardrail_metrics), ensure_ascii=False)
            if guardrail_metrics is not None
            else None
        )
        with self._write_scope(conn) as tx_conn:
            if status == "running":
                self._check_running_overlap(
                    tx_conn,
                    platform=platform,
                    variable_name=variable_name,
                    start_at=start_at,
                    end_at=end_at,
                    exclude_experiment_id=experiment_id,
                )
            tx_conn.execute(
                """
                INSERT INTO experiments (
                    experiment_id, name, hypothesis, platform, variable_name,
                    control_desc, treatment_desc, primary_metric,
                    secondary_metrics_json, guardrail_metrics_json,
                    status, start_at, end_at,
                    actual_started_at, actual_ended_at, stop_reason,
                    min_sample_per_arm, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    experiment_id,
                    name,
                    hypothesis,
                    platform,
                    variable_name,
                    control_desc,
                    treatment_desc,
                    primary_metric,
                    sec_json,
                    guard_json,
                    status,
                    start_at,
                    end_at,
                    resolved_started_at,
                    actual_ended_at,
                    stop_reason,
                    min_sample_per_arm,
                    now,
                    now,
                ),
            )
            row = tx_conn.execute(
                "SELECT * FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            return dict(row)

    def get_experiment(
        self,
        experiment_id: str,
        *,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Optional[Dict[str, Any]]:
        with self._read_scope(conn) as rd_conn:
            row = rd_conn.execute(
                "SELECT * FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            return dict(row) if row is not None else None

    def start_experiment(
        self,
        experiment_id: str,
        *,
        actual_started_at: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Dict[str, Any]:
        """Transition a draft experiment to 'running', checking overlap against running experiments."""
        now = actual_started_at or utc_now_iso()
        with self._write_scope(conn) as tx_conn:
            exp = tx_conn.execute(
                "SELECT * FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            if exp is None:
                raise KeyError(f"Experiment not found: {experiment_id}")
            if exp["status"] != "draft":
                raise ExperimentStateError(
                    f"Cannot start experiment '{experiment_id}' from status '{exp['status']}' (expected 'draft')"
                )
            self._check_running_overlap(
                tx_conn,
                platform=exp["platform"],
                variable_name=exp["variable_name"],
                start_at=exp["start_at"],
                end_at=exp["end_at"],
                exclude_experiment_id=experiment_id,
            )
            tx_conn.execute(
                """
                UPDATE experiments
                SET status = 'running',
                    actual_started_at = COALESCE(actual_started_at, ?),
                    updated_at = ?
                WHERE experiment_id = ?
                """,
                (now, now, experiment_id),
            )
            row = tx_conn.execute(
                "SELECT * FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            return dict(row)

    def complete_experiment(
        self,
        experiment_id: str,
        *,
        actual_ended_at: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Dict[str, Any]:
        """Transition a running experiment to 'completed'."""
        now = actual_ended_at or utc_now_iso()
        with self._write_scope(conn) as tx_conn:
            exp = tx_conn.execute(
                "SELECT * FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            if exp is None:
                raise KeyError(f"Experiment not found: {experiment_id}")
            if exp["status"] != "running":
                raise ExperimentStateError(
                    f"Cannot complete experiment '{experiment_id}' from status '{exp['status']}'"
                )
            tx_conn.execute(
                """
                UPDATE experiments
                SET status = 'completed',
                    actual_ended_at = ?,
                    updated_at = ?
                WHERE experiment_id = ?
                """,
                (now, now, experiment_id),
            )
            row = tx_conn.execute(
                "SELECT * FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            return dict(row)

    def stop_experiment(
        self,
        experiment_id: str,
        *,
        stop_reason: str,
        actual_ended_at: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Dict[str, Any]:
        """Stop a draft/running experiment early with a required non-empty stop_reason."""
        reason = _require_non_empty(stop_reason, "stop_reason")
        now = actual_ended_at or utc_now_iso()
        with self._write_scope(conn) as tx_conn:
            exp = tx_conn.execute(
                "SELECT * FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            if exp is None:
                raise KeyError(f"Experiment not found: {experiment_id}")
            if exp["status"] not in ("draft", "running"):
                raise ExperimentStateError(
                    f"Cannot stop experiment '{experiment_id}' from status '{exp['status']}'"
                )
            tx_conn.execute(
                """
                UPDATE experiments
                SET status = 'stopped',
                    actual_ended_at = ?,
                    stop_reason = ?,
                    updated_at = ?
                WHERE experiment_id = ?
                """,
                (now, reason, now, experiment_id),
            )
            row = tx_conn.execute(
                "SELECT * FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            return dict(row)

    def invalidate_experiment(
        self,
        experiment_id: str,
        *,
        stop_reason: str,
        actual_ended_at: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Dict[str, Any]:
        """Invalidate a draft/running/completed/stopped experiment with a required stop_reason."""
        reason = _require_non_empty(stop_reason, "stop_reason")
        now = actual_ended_at or utc_now_iso()
        with self._write_scope(conn) as tx_conn:
            exp = tx_conn.execute(
                "SELECT * FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            if exp is None:
                raise KeyError(f"Experiment not found: {experiment_id}")
            if exp["status"] == "invalidated":
                raise ExperimentStateError(f"Experiment '{experiment_id}' is already invalidated")
            tx_conn.execute(
                """
                UPDATE experiments
                SET status = 'invalidated',
                    actual_ended_at = COALESCE(actual_ended_at, ?),
                    stop_reason = ?,
                    updated_at = ?
                WHERE experiment_id = ?
                """,
                (now, reason, now, experiment_id),
            )
            row = tx_conn.execute(
                "SELECT * FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            return dict(row)

    @staticmethod
    def _check_running_overlap(
        conn: Any,
        *,
        platform: str,
        variable_name: str,
        start_at: str,
        end_at: str,
        exclude_experiment_id: Optional[str] = None,
    ) -> None:
        """Conflict detection applies ONLY to running experiments with overlapping time windows."""
        conflicts = conn.execute(
            """
            SELECT experiment_id, start_at, end_at
            FROM experiments
            WHERE status = 'running'
              AND platform = ?
              AND variable_name = ?
              AND start_at < ?
              AND end_at > ?
              AND (? IS NULL OR experiment_id != ?)
            """,
            (platform, variable_name, end_at, start_at, exclude_experiment_id, exclude_experiment_id),
        ).fetchall()
        if conflicts:
            ids = [r["experiment_id"] for r in conflicts]
            raise ExperimentConflictError(
                f"Overlapping running experiment(s) on platform='{platform}', "
                f"variable='{variable_name}': {ids}"
            )

    # ------------------------------------------------------------------
    # Sample Assignments
    # ------------------------------------------------------------------
    def assign_sample(
        self,
        *,
        experiment_id: str,
        platform: str,
        arm: str,
        content_id: Optional[str] = None,
        pub_id: Optional[str] = None,
        assignment_status: str = "enrolled",
        obs_snapshot_id: Optional[int] = None,
        published_at: Optional[str] = None,
        observed_at: Optional[str] = None,
        notes: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Dict[str, Any]:
        """Enroll or record a publication sample in an experiment."""
        require_valid_platform(platform)
        now = utc_now_iso()
        with self._write_scope(conn) as tx_conn:
            exp = tx_conn.execute(
                "SELECT platform FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            if exp is None:
                raise KeyError(f"Experiment not found: {experiment_id}")
            if exp["platform"] != platform:
                raise ValueError(
                    f"Assignment platform '{platform}' does not match experiment "
                    f"'{experiment_id}' platform '{exp['platform']}'"
                )
            if pub_id is not None:
                pub = tx_conn.execute(
                    "SELECT platform FROM content_publications WHERE pub_id = ?",
                    (pub_id,),
                ).fetchone()
                if pub is None:
                    raise ValueError(f"Publication not found: {pub_id}")
                if pub["platform"] != platform:
                    raise ValueError(
                        f"Publication '{pub_id}' platform '{pub['platform']}' != assignment platform '{platform}'"
                    )
            if obs_snapshot_id is not None and pub_id is not None:
                snap = tx_conn.execute(
                    "SELECT pub_id FROM publication_metrics_snapshots WHERE snapshot_id = ?",
                    (obs_snapshot_id,),
                ).fetchone()
                if snap is None:
                    raise ValueError(f"Snapshot not found: {obs_snapshot_id}")
                if snap["pub_id"] != pub_id:
                    raise ValueError(
                        f"Snapshot {obs_snapshot_id} belongs to pub_id '{snap['pub_id']}', not '{pub_id}'"
                    )
            cur = tx_conn.execute(
                """
                INSERT INTO experiment_assignments (
                    experiment_id, platform, arm, content_id, pub_id,
                    assignment_status, obs_snapshot_id, assigned_at,
                    published_at, observed_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    experiment_id,
                    platform,
                    arm,
                    content_id,
                    pub_id,
                    assignment_status,
                    obs_snapshot_id,
                    now,
                    published_at,
                    observed_at,
                    notes,
                ),
            )
            row = tx_conn.execute(
                "SELECT * FROM experiment_assignments WHERE assignment_id = ?",
                (cur.lastrowid,),
            ).fetchone()
            return dict(row)

    def bind_observation_snapshot(
        self,
        *,
        assignment_id: int,
        obs_snapshot_id: int,
        observed_at: Optional[str] = None,
        expected_obs_window: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Dict[str, Any]:
        """Bind or update the evaluation observation snapshot for an existing publication assignment."""
        ts = observed_at or utc_now_iso()
        with self._write_scope(conn) as tx_conn:
            asgn = tx_conn.execute(
                "SELECT pub_id, assignment_status FROM experiment_assignments WHERE assignment_id = ?",
                (assignment_id,),
            ).fetchone()
            if asgn is None:
                raise KeyError(f"Assignment not found: {assignment_id}")
            if asgn["assignment_status"] == "excluded":
                raise ExperimentStateError(f"Assignment {assignment_id} is excluded and cannot be observed")
            if asgn["pub_id"] is None:
                raise ValueError("Cannot mark assignment observed_valid without a bound pub_id")
            snap = tx_conn.execute(
                "SELECT pub_id, obs_window FROM publication_metrics_snapshots WHERE snapshot_id = ?",
                (obs_snapshot_id,),
            ).fetchone()
            if snap is None or snap["pub_id"] != asgn["pub_id"]:
                raise ValueError(
                    f"Snapshot {obs_snapshot_id} does not belong to pub_id '{asgn['pub_id']}'"
                )
            if expected_obs_window is not None and snap["obs_window"] != expected_obs_window:
                raise ValueError(
                    f"Snapshot {obs_snapshot_id} obs_window '{snap['obs_window']}' "
                    f"does not match expected_obs_window '{expected_obs_window}'"
                )
            tx_conn.execute(
                """
                UPDATE experiment_assignments
                SET obs_snapshot_id = ?,
                    assignment_status = 'observed_valid',
                    observed_at = ?
                WHERE assignment_id = ?
                """,
                (obs_snapshot_id, ts, assignment_id),
            )
            row = tx_conn.execute(
                "SELECT * FROM experiment_assignments WHERE assignment_id = ?",
                (assignment_id,),
            ).fetchone()
            return dict(row)

    def exclude_sample(
        self,
        *,
        assignment_id: int,
        exclusion_reason: str,
        excluded_at: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Dict[str, Any]:
        """Exclude a sample assignment with required timestamp and reason (prevents content re-enrollment)."""
        reason = _require_non_empty(exclusion_reason, "exclusion_reason")
        ts = excluded_at or utc_now_iso()
        with self._write_scope(conn) as tx_conn:
            asgn = tx_conn.execute(
                "SELECT assignment_status FROM experiment_assignments WHERE assignment_id = ?",
                (assignment_id,),
            ).fetchone()
            if asgn is None:
                raise KeyError(f"Assignment not found: {assignment_id}")
            if asgn["assignment_status"] == "excluded":
                raise ExperimentStateError(f"Assignment {assignment_id} is already excluded")
            tx_conn.execute(
                """
                UPDATE experiment_assignments
                SET assignment_status = 'excluded',
                    excluded_at = ?,
                    exclusion_reason = ?
                WHERE assignment_id = ?
                """,
                (ts, reason, assignment_id),
            )
            row = tx_conn.execute(
                "SELECT * FROM experiment_assignments WHERE assignment_id = ?",
                (assignment_id,),
            ).fetchone()
            return dict(row)

    def get_sample_counts(
        self,
        experiment_id: str,
        *,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Dict[str, Dict[str, int]]:
        """Return strictly separated enrolled, published, and valid_observed counts per arm."""
        with self._read_scope(conn) as rd_conn:
            rows = rd_conn.execute(
                """
                SELECT
                    arm,
                    SUM(CASE WHEN assignment_status IN ('enrolled', 'published', 'observed_valid') THEN 1 ELSE 0 END) AS enrolled_count,
                    COUNT(DISTINCT CASE WHEN pub_id IS NOT NULL AND assignment_status IN ('published', 'observed_valid') THEN pub_id END) AS published_count,
                    COUNT(DISTINCT CASE WHEN pub_id IS NOT NULL AND obs_snapshot_id IS NOT NULL AND assignment_status = 'observed_valid' THEN pub_id END) AS valid_observed_count
                FROM experiment_assignments
                WHERE experiment_id = ?
                GROUP BY arm
                """,
                (experiment_id,),
            ).fetchall()
            result: Dict[str, Dict[str, int]] = {
                "control": {"enrolled_count": 0, "published_count": 0, "valid_observed_count": 0},
                "treatment": {"enrolled_count": 0, "published_count": 0, "valid_observed_count": 0},
            }
            for row in rows:
                result[row["arm"]] = {
                    "enrolled_count": int(row["enrolled_count"] or 0),
                    "published_count": int(row["published_count"] or 0),
                    "valid_observed_count": int(row["valid_observed_count"] or 0),
                }
            return result

    # ------------------------------------------------------------------
    # Evaluations
    # ------------------------------------------------------------------
    def record_evaluation(
        self,
        *,
        evaluation_id: str,
        experiment_id: str,
        obs_window: str,
        control_valid_n: int,
        treatment_valid_n: int,
        primary_metric_name: str,
        control_metric_value: Optional[float],
        treatment_metric_value: Optional[float],
        relative_lift: Optional[float],
        statistical_summary: Dict[str, Any],
        is_interim: bool = False,
        decision_snapshot_sha256: Optional[str] = None,
        evaluated_at: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Dict[str, Any]:
        ts = evaluated_at or utc_now_iso()
        summary_json = json.dumps(statistical_summary, sort_keys=True, ensure_ascii=False)
        with self._write_scope(conn) as tx_conn:
            tx_conn.execute(
                """
                INSERT INTO experiment_evaluations (
                    evaluation_id, experiment_id, is_interim, obs_window,
                    control_valid_n, treatment_valid_n, primary_metric_name,
                    control_metric_value, treatment_metric_value, relative_lift,
                    statistical_summary_json, decision_snapshot_sha256, evaluated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    evaluation_id,
                    experiment_id,
                    1 if is_interim else 0,
                    obs_window,
                    control_valid_n,
                    treatment_valid_n,
                    primary_metric_name,
                    control_metric_value,
                    treatment_metric_value,
                    relative_lift,
                    summary_json,
                    decision_snapshot_sha256,
                    ts,
                ),
            )
            row = tx_conn.execute(
                "SELECT * FROM experiment_evaluations WHERE evaluation_id = ?",
                (evaluation_id,),
            ).fetchone()
            return dict(row)

    def list_evaluations(self, experiment_id: str) -> List[Dict[str, Any]]:
        with self.db.read_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM experiment_evaluations WHERE experiment_id = ? ORDER BY evaluated_at DESC",
                (experiment_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Conclusions & Approval State Machine
    # Note: adoption_* audit events are written atomically by DB triggers
    # inside the same write_tx(); Repo/Service NEVER insert duplicate
    # adoption_* rows into experiment_events.
    # ------------------------------------------------------------------
    def create_conclusion(
        self,
        *,
        conclusion_id: str,
        experiment_id: str,
        evaluation_id: str,
        verdict: str,
        confidence_level: str,
        summary: str,
        recommended_action: str,
        created_at: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Dict[str, Any]:
        ts = created_at or utc_now_iso()
        with self._write_scope(conn) as tx_conn:
            ev = tx_conn.execute(
                "SELECT experiment_id FROM experiment_evaluations WHERE evaluation_id = ?",
                (evaluation_id,),
            ).fetchone()
            if ev is None:
                raise KeyError(f"Evaluation not found: {evaluation_id}")
            if ev["experiment_id"] != experiment_id:
                raise ValueError(
                    f"Evaluation '{evaluation_id}' belongs to experiment '{ev['experiment_id']}', "
                    f"not '{experiment_id}'"
                )
            tx_conn.execute(
                """
                INSERT INTO experiment_conclusions (
                    conclusion_id, experiment_id, evaluation_id,
                    verdict, confidence_level, summary, recommended_action,
                    adoption_status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending_review', ?, ?)
                """,
                (
                    conclusion_id,
                    experiment_id,
                    evaluation_id,
                    verdict,
                    confidence_level,
                    summary,
                    recommended_action,
                    ts,
                    ts,
                ),
            )
            row = tx_conn.execute(
                "SELECT * FROM experiment_conclusions WHERE conclusion_id = ?",
                (conclusion_id,),
            ).fetchone()
            return dict(row)

    def get_conclusion(self, conclusion_id: str) -> Optional[Dict[str, Any]]:
        with self.db.read_conn() as conn:
            row = conn.execute(
                "SELECT * FROM experiment_conclusions WHERE conclusion_id = ?",
                (conclusion_id,),
            ).fetchone()
            return dict(row) if row is not None else None

    def review_conclusion(
        self,
        *,
        conclusion_id: str,
        decision: str,
        reviewed_by: str,
        reviewed_at: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Dict[str, Any]:
        """Approve or reject a pending_review conclusion. DB trigger emits adoption_reviewed atomically."""
        if decision not in ("approved", "rejected"):
            raise ValueError(f"decision must be 'approved' or 'rejected', got {decision!r}")
        actor = _require_non_empty(reviewed_by, "reviewed_by")
        ts = reviewed_at or utc_now_iso()
        with self._write_scope(conn) as tx_conn:
            cur = tx_conn.execute(
                """
                UPDATE experiment_conclusions
                SET adoption_status = ?,
                    reviewed_by = ?,
                    reviewed_at = ?,
                    updated_at = ?
                WHERE conclusion_id = ?
                """,
                (decision, actor, ts, ts, conclusion_id),
            )
            if cur.rowcount == 0:
                raise KeyError(f"Conclusion not found: {conclusion_id}")
            row = tx_conn.execute(
                "SELECT * FROM experiment_conclusions WHERE conclusion_id = ?",
                (conclusion_id,),
            ).fetchone()
            return dict(row)

    def apply_conclusion(
        self,
        *,
        conclusion_id: str,
        applied_by: str,
        applied_at: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Dict[str, Any]:
        """Mark an approved conclusion as applied with independent applied_by. DB trigger emits adoption_applied."""
        actor = _require_non_empty(applied_by, "applied_by")
        ts = applied_at or utc_now_iso()
        with self._write_scope(conn) as tx_conn:
            cur = tx_conn.execute(
                """
                UPDATE experiment_conclusions
                SET adoption_status = 'applied',
                    applied_by = ?,
                    applied_at = ?,
                    updated_at = ?
                WHERE conclusion_id = ?
                """,
                (actor, ts, ts, conclusion_id),
            )
            if cur.rowcount == 0:
                raise KeyError(f"Conclusion not found: {conclusion_id}")
            row = tx_conn.execute(
                "SELECT * FROM experiment_conclusions WHERE conclusion_id = ?",
                (conclusion_id,),
            ).fetchone()
            return dict(row)

    def supersede_conclusion(
        self,
        *,
        conclusion_id: str,
        superseded_by: str,
        superseded_at: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Dict[str, Any]:
        """Supersede a conclusion with independent superseded_by. DB trigger emits adoption_superseded."""
        actor = _require_non_empty(superseded_by, "superseded_by")
        ts = superseded_at or utc_now_iso()
        with self._write_scope(conn) as tx_conn:
            cur = tx_conn.execute(
                """
                UPDATE experiment_conclusions
                SET adoption_status = 'superseded',
                    superseded_by = ?,
                    superseded_at = ?,
                    updated_at = ?
                WHERE conclusion_id = ?
                """,
                (actor, ts, ts, conclusion_id),
            )
            if cur.rowcount == 0:
                raise KeyError(f"Conclusion not found: {conclusion_id}")
            row = tx_conn.execute(
                "SELECT * FROM experiment_conclusions WHERE conclusion_id = ?",
                (conclusion_id,),
            ).fetchone()
            return dict(row)

    # ------------------------------------------------------------------
    # Audit Events (Append-only)
    # ------------------------------------------------------------------
    def append_event(
        self,
        *,
        experiment_id: str,
        event_type: str,
        actor: str,
        payload: Dict[str, Any],
        created_at: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> Dict[str, Any]:
        """Append a non-adoption lifecycle audit event (adoption_* events are reserved for DB triggers)."""
        if event_type in ("adoption_reviewed", "adoption_applied", "adoption_superseded"):
            raise ValueError(
                f"Event type '{event_type}' is emitted automatically by DB triggers; "
                "manual insertion is forbidden to prevent duplicate audit events."
            )
        clean_actor = _require_non_empty(actor, "actor")
        ts = created_at or utc_now_iso()
        enriched = dict(payload)
        enriched.setdefault("declared_actor", clean_actor)
        enriched.setdefault("actor_identity_type", "declared_unauthenticated")
        enriched.setdefault("source", "service_layer")
        with self._write_scope(conn) as tx_conn:
            cur = tx_conn.execute(
                """
                INSERT INTO experiment_events (
                    experiment_id, event_type, actor, payload_json, created_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    experiment_id,
                    event_type,
                    clean_actor,
                    json.dumps(enriched, sort_keys=True, ensure_ascii=False),
                    ts,
                ),
            )
            row = tx_conn.execute(
                "SELECT * FROM experiment_events WHERE event_id = ?",
                (cur.lastrowid,),
            ).fetchone()
            return dict(row)

    def list_events(self, experiment_id: str) -> List[Dict[str, Any]]:
        with self.db.read_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM experiment_events WHERE experiment_id = ? ORDER BY event_id ASC",
                (experiment_id,),
            ).fetchall()
            return [dict(r) for r in rows]
