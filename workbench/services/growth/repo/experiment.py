"""Repository for experiments and experiment_assignments with strict sample-unit rules."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .base import BaseRepository, require_valid_platform, utc_now_iso


class ExperimentConflictError(ValueError):
    """Raised when two running experiments overlap in time on the same platform & variable."""


class ExperimentRepo(BaseRepository):
    """Manages controlled content experiments and independent pub_id sample accounting."""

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
    ) -> Dict[str, Any]:
        require_valid_platform(platform)
        if end_at <= start_at:
            raise ValueError(f"end_at ({end_at}) must be strictly greater than start_at ({start_at})")
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            if status == "running":
                self._check_running_overlap(
                    conn,
                    platform=platform,
                    variable_name=variable_name,
                    start_at=start_at,
                    end_at=end_at,
                    exclude_experiment_id=experiment_id,
                )
            conn.execute(
                """
                INSERT INTO experiments (
                    experiment_id, name, hypothesis, platform, variable_name,
                    control_desc, treatment_desc, primary_metric, status,
                    start_at, end_at, min_sample_per_arm, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    status,
                    start_at,
                    end_at,
                    min_sample_per_arm,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            return dict(row)

    def start_experiment(self, experiment_id: str) -> Dict[str, Any]:
        """Transition an experiment to 'running', checking overlap ONLY against other running experiments."""
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            exp = conn.execute(
                "SELECT * FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            if exp is None:
                raise KeyError(f"Experiment not found: {experiment_id}")
            self._check_running_overlap(
                conn,
                platform=exp["platform"],
                variable_name=exp["variable_name"],
                start_at=exp["start_at"],
                end_at=exp["end_at"],
                exclude_experiment_id=experiment_id,
            )
            conn.execute(
                "UPDATE experiments SET status = 'running', updated_at = ? WHERE experiment_id = ?",
                (now, experiment_id),
            )
            row = conn.execute(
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
    ) -> Dict[str, Any]:
        """Enroll or record a publication sample in an experiment.

        - Enforces DB-level uniqueness on (experiment_id, platform, pub_id) when pub_id IS NOT NULL.
        - Validates that pub_id's platform matches the assignment platform when pub_id is provided.
        """
        require_valid_platform(platform)
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            if pub_id is not None:
                pub = conn.execute(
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
                snap = conn.execute(
                    "SELECT pub_id FROM publication_metrics_snapshots WHERE snapshot_id = ?",
                    (obs_snapshot_id,),
                ).fetchone()
                if snap is None:
                    raise ValueError(f"Snapshot not found: {obs_snapshot_id}")
                if snap["pub_id"] != pub_id:
                    raise ValueError(
                        f"Snapshot {obs_snapshot_id} belongs to pub_id '{snap['pub_id']}', not '{pub_id}'"
                    )
            cur = conn.execute(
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
            row = conn.execute(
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
    ) -> Dict[str, Any]:
        """Bind or update the evaluation observation snapshot for an existing publication assignment.

        Updating the evaluation snapshot never creates a duplicate sample row.
        """
        ts = observed_at or utc_now_iso()
        with self.db.write_tx() as conn:
            asgn = conn.execute(
                "SELECT pub_id FROM experiment_assignments WHERE assignment_id = ?",
                (assignment_id,),
            ).fetchone()
            if asgn is None:
                raise KeyError(f"Assignment not found: {assignment_id}")
            if asgn["pub_id"] is None:
                raise ValueError("Cannot mark assignment observed_valid without a bound pub_id")
            snap = conn.execute(
                "SELECT pub_id FROM publication_metrics_snapshots WHERE snapshot_id = ?",
                (obs_snapshot_id,),
            ).fetchone()
            if snap is None or snap["pub_id"] != asgn["pub_id"]:
                raise ValueError(
                    f"Snapshot {obs_snapshot_id} does not belong to pub_id '{asgn['pub_id']}'"
                )
            conn.execute(
                """
                UPDATE experiment_assignments
                SET obs_snapshot_id = ?,
                    assignment_status = 'observed_valid',
                    observed_at = ?
                WHERE assignment_id = ?
                """,
                (obs_snapshot_id, ts, assignment_id),
            )
            row = conn.execute(
                "SELECT * FROM experiment_assignments WHERE assignment_id = ?",
                (assignment_id,),
            ).fetchone()
            return dict(row)

    def get_sample_counts(self, experiment_id: str) -> Dict[str, Dict[str, int]]:
        """Return strictly separated enrolled, published, and valid_observed counts per arm.

        - enrolled_count: all non-excluded assignments (enrolled + published + observed_valid)
        - published_count: distinct pub_id with status in ('published', 'observed_valid')
        - valid_observed_count: distinct pub_id with status = 'observed_valid' and obs_snapshot_id IS NOT NULL
        """
        with self.db.read_conn() as conn:
            rows = conn.execute(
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
