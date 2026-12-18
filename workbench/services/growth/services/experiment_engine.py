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
from .experiment_lifecycle_service import (
    PlatformMetricPolicyError,
    validate_platform_primary_metric,
)

# Read-only legacy diagnostic raw columns (ONLY usable when migrated_from_version='0001'
# AND caller explicitly sets allow_legacy_non_whitelisted=True).
_LEGACY_DIAGNOSTIC_RAW_COLUMNS = frozenset({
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
})

# SQL value expressions & non-NULL predicates for formal S1.3.1 whitelisted metrics.
# Missing (NULL) values are strictly excluded and never zero-filled.
_FORMAL_METRIC_SQL: Dict[str, tuple[str, str]] = {
    "views": ("s.views", "s.views IS NOT NULL"),
    "reads": ("s.reads", "s.reads IS NOT NULL"),
    "completion_rate": ("s.completion_rate", "s.completion_rate IS NOT NULL"),
    "new_followers": ("s.new_followers", "s.new_followers IS NOT NULL"),
    "video_engagement_rate": (
        "(s.likes + s.comments + s.shares + s.favorites) * 1.0 / s.views",
        "s.views IS NOT NULL AND s.views > 0 AND s.likes IS NOT NULL AND s.comments IS NOT NULL AND s.shares IS NOT NULL AND s.favorites IS NOT NULL",
    ),
    "article_engagement_rate": (
        "(s.likes + s.comments + s.shares) * 1.0 / s.reads",
        "s.reads IS NOT NULL AND s.reads > 0 AND s.likes IS NOT NULL AND s.comments IS NOT NULL AND s.shares IS NOT NULL",
    ),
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
    allow_legacy_non_whitelisted: bool = False,
) -> ExperimentEvaluationResult:
    """Evaluate an experiment strictly on distinct pub_id rows with assignment_status='observed_valid'.

    Enforces the unified S1.3.1 platform primary metric whitelist and gates minimum sample size
    strictly on `metric_valid_count` (observed_valid samples with non-NULL primary metric values),
    never on raw `observed_valid` count alone. Historical `0001` experiments
    (`migrated_from_version = '0001'`) with metrics no longer in the formal whitelist are rejected
    by default, and may only be evaluated for read-only diagnostics when `allow_legacy_non_whitelisted=True`.
    """
    exp_repo = ExperimentRepo(db)
    with db.read_conn() as conn:
        exp = conn.execute(
            "SELECT * FROM experiments WHERE experiment_id = ?",
            (experiment_id,),
        ).fetchone()
        if exp is None:
            raise KeyError(f"Experiment not found: {experiment_id}")

        platform = str(exp["platform"])
        metric_col = str(exp["primary_metric"])
        migrated_from = exp["migrated_from_version"] if "migrated_from_version" in exp.keys() else None
        is_legacy_diagnostic = False

        try:
            validate_platform_primary_metric(platform, metric_col)
            metric_expr, non_null_pred = _FORMAL_METRIC_SQL[metric_col]
        except PlatformMetricPolicyError:
            if (
                allow_legacy_non_whitelisted
                and migrated_from == "0001"
                and metric_col in _LEGACY_DIAGNOSTIC_RAW_COLUMNS
            ):
                is_legacy_diagnostic = True
                metric_expr = f"s.{metric_col}"
                non_null_pred = f"s.{metric_col} IS NOT NULL"
            else:
                raise

        rows = conn.execute(
            f"""
            SELECT ea.arm, {metric_expr} AS metric_val
            FROM experiment_assignments ea
            JOIN publication_metrics_snapshots s
              ON ea.obs_snapshot_id = s.snapshot_id
            WHERE ea.experiment_id = ?
              AND ea.assignment_status = 'observed_valid'
              AND ea.pub_id IS NOT NULL
              AND ea.obs_snapshot_id IS NOT NULL
              AND ({non_null_pred})
            """,
            (experiment_id,),
        ).fetchall()

    counts = exp_repo.get_sample_counts(experiment_id)
    arm_vals: Dict[str, List[float]] = {"control": [], "treatment": []}
    for r in rows:
        arm_vals[r["arm"]].append(float(r["metric_val"]))

    counts["control"]["metric_valid_count"] = len(arm_vals["control"])
    counts["treatment"]["metric_valid_count"] = len(arm_vals["treatment"])

    ctrl_med = round(statistics.median(arm_vals["control"]), 4) if arm_vals["control"] else None
    treat_med = round(statistics.median(arm_vals["treatment"]), 4) if arm_vals["treatment"] else None
    min_n = int(exp["min_sample_per_arm"])

    ctrl_obs_valid = counts["control"]["valid_observed_count"]
    treat_obs_valid = counts["treatment"]["valid_observed_count"]
    ctrl_metric_valid = counts["control"]["metric_valid_count"]
    treat_metric_valid = counts["treatment"]["metric_valid_count"]

    lift_ratio: Optional[float] = None
    if ctrl_med is not None and treat_med is not None and ctrl_med > 0:
        lift_ratio = round(treat_med / ctrl_med, 4)

    if ctrl_metric_valid < min_n or treat_metric_valid < min_n or ctrl_med is None or treat_med is None:
        verdict = "insufficient_sample"
        note = (
            f"Valid metric samples insufficient for '{metric_col}': "
            f"control metric_valid={ctrl_metric_valid} (observed_valid={ctrl_obs_valid}), "
            f"treatment metric_valid={treat_metric_valid} (observed_valid={treat_obs_valid}, "
            f"required >= {min_n} per arm)"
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

    if is_legacy_diagnostic:
        note = f"[legacy_0001_diagnostic_only] {note}"

    return ExperimentEvaluationResult(
        experiment_id=experiment_id,
        platform=platform,
        primary_metric=metric_col,
        min_sample_per_arm=min_n,
        sample_counts=counts,
        control_median=ctrl_med,
        treatment_median=treat_med,
        lift_ratio=lift_ratio,
        verdict=verdict,
        note=note,
    )
