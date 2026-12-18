"""Controlled content experiment evaluation engine (Stage 2).

Strictly evaluates experiments using `experiment_assignments` with `pub_id` as the
independent sample unit, distinguishing enrolled / published / valid_observed counts.
"""

from __future__ import annotations

import contextlib
import math
import sqlite3
import statistics
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from ..db import GrowthDB
from ..repo import ExperimentRepo
from .experiment_lifecycle_service import (
    PlatformMetricPolicyError,
    validate_platform_primary_metric,
)
from .snapshot_eligibility import (
    validate_experiment_snapshot_for_binding,
)

# Authoritative formal decision threshold for S1.3.1 experiment verdicts.
# Formal (non-interim) evaluations must use this threshold rather than arbitrary caller overrides.
FORMAL_WIN_RATIO: float = 1.3


def validate_win_ratio(win_ratio: Any) -> float:
    """Validate that win_ratio is a finite number strictly greater than 1.0."""
    if isinstance(win_ratio, bool) or not isinstance(win_ratio, (int, float)):
        raise ValueError(f"Invalid win_ratio {win_ratio!r}: must be a finite number > 1.0")
    try:
        val = float(win_ratio)
    except OverflowError as exc:
        raise ValueError(f"Invalid win_ratio {win_ratio!r}: must be a finite number > 1.0") from exc
    if not math.isfinite(val) or val <= 1.0:
        raise ValueError(f"Invalid win_ratio {win_ratio!r}: must be a finite number > 1.0")
    return val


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


VALID_OBS_WINDOWS = frozenset({"t_6h", "t_24h", "t_72h", "t_7d", "t_14d", "t_30d", "latest"})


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
    obs_window: Optional[str] = None
    relative_lift: Optional[float] = None


def evaluate_experiment(
    db: GrowthDB,
    *,
    experiment_id: str,
    obs_window: Optional[str] = None,
    win_ratio: float = FORMAL_WIN_RATIO,
    allow_legacy_non_whitelisted: bool = False,
    conn: Optional[sqlite3.Connection] = None,
) -> ExperimentEvaluationResult:
    """Evaluate an experiment strictly on bound `obs_snapshot_id` rows with unified eligibility.

    - Only `observed_valid` assignments with a non-NULL `obs_snapshot_id` that passes
      `validate_experiment_snapshot_for_binding()` are included in formal statistics.
    - Unbound samples (`obs_snapshot_id IS NULL`) and samples bound to a different `obs_window`
      are strictly excluded; `evaluate_experiment()` NEVER implicitly resolves or substitutes
      unbound snapshots.
    - When `obs_window` is None, rejects mixed bound `obs_window` values across samples and
      validates every bound `obs_snapshot_id` against the single resolved window.
    - When `conn` is supplied (e.g. inside `GrowthDB.write_tx()`), all reads execute on that exact
      SQLite connection/transaction snapshot so evaluation and persistence see the same sample set.
    - Gates minimum sample size strictly on `metric_valid_count` (eligible non-NULL primary metric values).
    """
    win_ratio = validate_win_ratio(win_ratio)
    if obs_window is not None and obs_window not in VALID_OBS_WINDOWS:
        raise ValueError(f"Invalid obs_window '{obs_window}'; allowed: {sorted(VALID_OBS_WINDOWS)}")

    exp_repo = ExperimentRepo(db)
    scope = contextlib.nullcontext(conn) if conn is not None else db.read_conn()
    with scope as rd_conn:
        exp = rd_conn.execute(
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

        resolved_window: Optional[str] = obs_window
        arm_vals: Dict[str, List[float]] = {"control": [], "treatment": []}
        if obs_window is not None:
            asgn_rows = rd_conn.execute(
                """
                SELECT ea.arm, ea.pub_id, ea.obs_snapshot_id
                FROM experiment_assignments ea
                JOIN publication_metrics_snapshots s_bound
                  ON ea.obs_snapshot_id = s_bound.snapshot_id
                WHERE ea.experiment_id = ?
                  AND ea.assignment_status = 'observed_valid'
                  AND ea.pub_id IS NOT NULL
                  AND ea.obs_snapshot_id IS NOT NULL
                  AND s_bound.obs_window = ?
                ORDER BY ea.assignment_id ASC
                """,
                (experiment_id, obs_window),
            ).fetchall()
            for ar in asgn_rows:
                arm_key = str(ar["arm"])
                if arm_key not in arm_vals:
                    continue
                try:
                    eligible = validate_experiment_snapshot_for_binding(
                        rd_conn,
                        exp=exp,
                        pub_id=str(ar["pub_id"]),
                        obs_snapshot_id=int(ar["obs_snapshot_id"]),
                        expected_obs_window=obs_window,
                        allow_legacy_non_whitelisted=is_legacy_diagnostic,
                    )
                except ValueError:
                    continue
                arm_vals[arm_key].append(float(eligible["metric_value"]))
        else:
            bound_windows = [
                r["obs_window"]
                for r in rd_conn.execute(
                    """
                    SELECT DISTINCT s.obs_window
                    FROM experiment_assignments ea
                    JOIN publication_metrics_snapshots s
                      ON ea.obs_snapshot_id = s.snapshot_id
                    WHERE ea.experiment_id = ?
                      AND ea.assignment_status = 'observed_valid'
                      AND ea.pub_id IS NOT NULL
                      AND ea.obs_snapshot_id IS NOT NULL
                    """,
                    (experiment_id,),
                ).fetchall()
            ]
            if len(bound_windows) > 1:
                raise ValueError(
                    f"Mixed obs_window snapshots {sorted(bound_windows)} detected in experiment "
                    f"'{experiment_id}'; specify obs_window explicitly to prevent cross-window contamination."
                )
            resolved_window = bound_windows[0] if len(bound_windows) == 1 else None
            bound_rows = rd_conn.execute(
                """
                SELECT ea.arm, ea.pub_id, ea.obs_snapshot_id
                FROM experiment_assignments ea
                WHERE ea.experiment_id = ?
                  AND ea.assignment_status = 'observed_valid'
                  AND ea.pub_id IS NOT NULL
                  AND ea.obs_snapshot_id IS NOT NULL
                ORDER BY ea.assignment_id ASC
                """,
                (experiment_id,),
            ).fetchall()
            for br in bound_rows:
                arm_key = str(br["arm"])
                if arm_key not in arm_vals:
                    continue
                try:
                    eligible = validate_experiment_snapshot_for_binding(
                        rd_conn,
                        exp=exp,
                        pub_id=str(br["pub_id"]),
                        obs_snapshot_id=int(br["obs_snapshot_id"]),
                        expected_obs_window=resolved_window,
                        allow_legacy_non_whitelisted=is_legacy_diagnostic,
                    )
                except ValueError:
                    continue
                arm_vals[arm_key].append(float(eligible["metric_value"]))

        counts = exp_repo.get_sample_counts(experiment_id, conn=rd_conn)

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
    relative_lift: Optional[float] = None
    if ctrl_med is not None and treat_med is not None and ctrl_med > 0:
        lift_ratio = round(treat_med / ctrl_med, 4)
        relative_lift = round((treat_med - ctrl_med) / ctrl_med, 4)

    win_label = f" (obs_window={resolved_window})" if resolved_window else ""
    if ctrl_metric_valid < min_n or treat_metric_valid < min_n or ctrl_med is None or treat_med is None:
        verdict = "insufficient_sample"
        note = (
            f"Valid metric samples insufficient for '{metric_col}'{win_label}: "
            f"control metric_valid={ctrl_metric_valid} (observed_valid={ctrl_obs_valid}), "
            f"treatment metric_valid={treat_metric_valid} (observed_valid={treat_obs_valid}, "
            f"required >= {min_n} per arm)"
        )
    elif lift_ratio is not None and lift_ratio >= win_ratio:
        verdict = "win"
        note = f"Treatment beats control{win_label}: {treat_med} vs {ctrl_med} ({lift_ratio}x >= {win_ratio}x)"
    elif lift_ratio is not None and lift_ratio <= round(1.0 / win_ratio, 4):
        verdict = "loss"
        note = f"Treatment underperforms control{win_label}: {treat_med} vs {ctrl_med} ({lift_ratio}x)"
    else:
        verdict = "inconclusive"
        note = f"No decisive lift{win_label}: treatment={treat_med} vs control={ctrl_med} (ratio={lift_ratio})"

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
        obs_window=resolved_window,
        relative_lift=relative_lift,
    )
