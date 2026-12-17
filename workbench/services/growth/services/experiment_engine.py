"""Controlled content experiment evaluation engine (Stage 2).

Strictly evaluates experiments using `experiment_assignments` with `pub_id` as the
independent sample unit, distinguishing enrolled / published / valid_observed counts.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from typing import Dict, List, Optional

from ..db import GrowthDB
from ..repo import ExperimentRepo

_ALLOWED_PRIMARY_METRICS = {
    "views",
    "reads",
    "likes",
    "comments",
    "shares",
    "favorites",
    "new_followers",
    "completion_rate",
    "avg_watch_sec",
    "ctr",
}


@dataclass(frozen=True)
class ExperimentEvaluationResult:
    experiment_id: str
    platform: str
    primary_metric: str
    min_sample_per_arm: int
    sample_counts: Dict[str, Dict[str, int]]
    control_median: Optional[float]
    treatment_median: Optional[float]
    lift_ratio: Optional[float]
    verdict: str  # 'insufficient_sample' | 'win' | 'loss' | 'inconclusive'
    note: str


def evaluate_experiment(
    db: GrowthDB,
    *,
    experiment_id: str,
    win_ratio: float = 1.3,
) -> ExperimentEvaluationResult:
    """Evaluate an experiment strictly on distinct pub_id rows with assignment_status='observed_valid'."""
    exp_repo = ExperimentRepo(db)
    with db.read_conn() as conn:
        exp = conn.execute(
            "SELECT * FROM experiments WHERE experiment_id = ?",
            (experiment_id,),
        ).fetchone()
        if exp is None:
            raise KeyError(f"Experiment not found: {experiment_id}")

        metric_col = str(exp["primary_metric"])
        if metric_col not in _ALLOWED_PRIMARY_METRICS:
            raise ValueError(
                f"Unsupported primary_metric '{metric_col}'; allowed: {sorted(_ALLOWED_PRIMARY_METRICS)}"
            )

        rows = conn.execute(
            f"""
            SELECT ea.arm, s.{metric_col} AS metric_val
            FROM experiment_assignments ea
            JOIN publication_metrics_snapshots s
              ON ea.obs_snapshot_id = s.snapshot_id
            WHERE ea.experiment_id = ?
              AND ea.assignment_status = 'observed_valid'
              AND ea.pub_id IS NOT NULL
              AND ea.obs_snapshot_id IS NOT NULL
              AND s.{metric_col} IS NOT NULL
            """,
            (experiment_id,),
        ).fetchall()

    counts = exp_repo.get_sample_counts(experiment_id)
    arm_vals: Dict[str, List[float]] = {"control": [], "treatment": []}
    for r in rows:
        arm_vals[r["arm"]].append(float(r["metric_val"]))

    ctrl_med = round(statistics.median(arm_vals["control"]), 4) if arm_vals["control"] else None
    treat_med = round(statistics.median(arm_vals["treatment"]), 4) if arm_vals["treatment"] else None
    min_n = int(exp["min_sample_per_arm"])

    ctrl_valid = counts["control"]["valid_observed_count"]
    treat_valid = counts["treatment"]["valid_observed_count"]

    lift_ratio: Optional[float] = None
    if ctrl_med is not None and treat_med is not None and ctrl_med > 0:
        lift_ratio = round(treat_med / ctrl_med, 4)

    if ctrl_valid < min_n or treat_valid < min_n or ctrl_med is None or treat_med is None:
        verdict = "insufficient_sample"
        note = (
            f"Valid observed samples insufficient: control={ctrl_valid}, "
            f"treatment={treat_valid} (required >= {min_n} per arm)"
        )
    elif lift_ratio is not None and lift_ratio >= win_ratio:
        verdict = "win"
        note = f"Treatment beats control: {treat_med} vs {ctrl_med} ({lift_ratio}x >= {win_ratio}x)"
    elif lift_ratio is not None and lift_ratio <= round(1.0 / win_ratio, 4):
        verdict = "loss"
        note = f"Treatment underperforms control: {treat_med} vs {ctrl_med} ({lift_ratio}x)"
    else:
        verdict = "inconclusive"
        note = f"No decisive lift: treatment={treat_med} vs control={ctrl_med} (ratio={lift_ratio})"

    return ExperimentEvaluationResult(
        experiment_id=experiment_id,
        platform=str(exp["platform"]),
        primary_metric=metric_col,
        min_sample_per_arm=min_n,
        sample_counts=counts,
        control_median=ctrl_med,
        treatment_median=treat_med,
        lift_ratio=lift_ratio,
        verdict=verdict,
        note=note,
    )
