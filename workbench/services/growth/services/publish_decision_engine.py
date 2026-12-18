"""Dynamic publishing cadence decision engine with immutable input snapshots (Stage 2).

Key guarantees:
- Allows zero publishing (`recommended_count = 0`, `decision_action = 'hold_zero'`)
  when opportunity quality or readiness does not justify posting.
- Validates `resource_constraints` and handles missing configs via explicit degradation.
- Persists EVERY decision input slice into `decision_input_snapshots` (canonical JSON +
  UTF-8 SHA-256 + optional external archive) and links via `decision_inputs`, ensuring
  100% reproducible historical decision audits.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from ..constants import PLATFORM_SET
from ..db import GrowthDB
from ..repo import DecisionRepo
from ..schemas import resolve_resource_constraints


@dataclass(frozen=True)
class DailyDecisionOutcome:
    decision_id: str
    decision_date: str
    platform: str
    recommended_count: int
    decision_action: str
    rationale_summary: str
    degraded_config: bool
    input_snapshot_hashes: Dict[str, str] = field(default_factory=dict)


def generate_daily_publish_decision(
    db: GrowthDB,
    *,
    decision_id: str,
    decision_date: str,
    platform: str,
    resource_constraints: Optional[Dict[str, Any]] = None,
    min_opportunity_score: float = 60.0,
    scale_up_opportunity_score: float = 80.0,
    available_capacity: Optional[int] = None,
    archive_dir: Optional[Union[str, Path]] = None,
) -> DailyDecisionOutcome:
    """Compute a dynamic daily publish recommendation and record immutable decision inputs."""
    if platform not in PLATFORM_SET:
        raise ValueError(f"Invalid platform: {platform}")
    if available_capacity is not None and int(available_capacity) < 0:
        raise ValueError(f"available_capacity must be >= 0, got {available_capacity}")

    resolved = resolve_resource_constraints(resource_constraints)
    constraints_cfg = resolved["constraints"]
    plat_cfg = constraints_cfg["platforms"][platform]
    enabled = bool(plat_cfg.get("enabled", True))
    soft_min = int(plat_cfg["soft_target_min"])
    hard_max = int(plat_cfg["hard_max"])
    allow_zero = bool(constraints_cfg.get("allow_zero_publish", True))

    # Gather live platform-scoped state from GrowthDB
    with db.read_conn() as conn:
        opportunities = [
            dict(r)
            for r in conn.execute(
                """
                SELECT opportunity_id, title, overall_score, demand_score, competition_score, status, expires_at
                FROM content_opportunities
                WHERE (target_platform = ? OR target_platform IS NULL)
                  AND status IN ('candidate', 'approved')
                  AND (expires_at IS NULL OR substr(expires_at, 1, 10) >= ?)
                ORDER BY COALESCE(overall_score, 0) DESC, opportunity_id ASC
                """,
                (platform, decision_date),
            ).fetchall()
        ]
        ready_targets = [
            dict(r)
            for r in conn.execute(
                """
                SELECT target_id, content_id, planned_publish_date, priority_score, target_status
                FROM content_platform_targets
                WHERE platform = ?
                  AND target_status IN ('planned', 'queued')
                ORDER BY COALESCE(priority_score, 0) DESC, target_id ASC
                """,
                (platform,),
            ).fetchall()
        ]
        track_states = [
            dict(r)
            for r in conn.execute(
                """
                SELECT track_id, state, sample_publications, win_rate, last_evaluated_at
                FROM track_platform_states
                WHERE platform = ?
                ORDER BY track_id ASC
                """,
                (platform,),
            ).fetchall()
        ]
        baselines = [
            dict(r)
            for r in conn.execute(
                """
                SELECT baseline_id, asset_type, length_bucket, obs_window, time_window_days,
                       as_of_date, sample_size, p50_primary_metric, p75_primary_metric
                FROM platform_baselines
                WHERE platform = ?
                ORDER BY as_of_date DESC, time_window_days DESC, sample_size DESC
                LIMIT 5
                """,
                (platform,),
            ).fetchall()
        ]
        running_experiments = [
            dict(r)
            for r in conn.execute(
                """
                SELECT experiment_id, name, variable_name, primary_metric, start_at, end_at, min_sample_per_arm
                FROM experiments
                WHERE platform = ?
                  AND status = 'running'
                  AND substr(start_at, 1, 10) <= ?
                  AND substr(end_at, 1, 10) >= ?
                ORDER BY experiment_id ASC
                """,
                (platform, decision_date, decision_date),
            ).fetchall()
        ]
        # Attach per-arm valid sample progress for each running experiment
        for exp in running_experiments:
            arm_rows = conn.execute(
                """
                SELECT arm,
                       COUNT(DISTINCT CASE WHEN pub_id IS NOT NULL AND assignment_status != 'excluded' THEN pub_id END) AS unique_pubs,
                       COUNT(DISTINCT CASE WHEN pub_id IS NOT NULL AND assignment_status = 'observed_valid' THEN pub_id END) AS observed_valid_pubs
                FROM experiment_assignments
                WHERE experiment_id = ?
                GROUP BY arm
                """,
                (exp["experiment_id"],),
            ).fetchall()
            arm_map = {
                str(a["arm"]): {
                    "unique_pubs": int(a["unique_pubs"] or 0),
                    "observed_valid_pubs": int(a["observed_valid_pubs"] or 0),
                }
                for a in arm_rows
            }
            min_n = int(exp.get("min_sample_per_arm") or 0)
            ctrl_n = arm_map.get("control", {}).get("observed_valid_pubs", 0)
            treat_n = arm_map.get("treatment", {}).get("observed_valid_pubs", 0)
            exp["arm_progress"] = {
                "control": arm_map.get("control", {"unique_pubs": 0, "observed_valid_pubs": 0}),
                "treatment": arm_map.get("treatment", {"unique_pubs": 0, "observed_valid_pubs": 0}),
                "control_deficit": max(0, min_n - ctrl_n),
                "treatment_deficit": max(0, min_n - treat_n),
            }

        # S1.3.3: Include proven applied experiment conclusions & pending-review queue if 0002 schema exists
        has_lifecycle_tables = (
            conn.execute(
                """
                SELECT COUNT(*) FROM sqlite_master
                WHERE type = 'table'
                  AND name IN ('experiment_conclusions', 'experiment_evaluations')
                """
            ).fetchone()[0]
            == 2
        )
        applied_conclusions: List[Dict[str, Any]] = []
        pending_review_conclusions: List[Dict[str, Any]] = []
        if has_lifecycle_tables:
            raw_applied = conn.execute(
                """
                SELECT c.conclusion_id, c.experiment_id, c.evaluation_id,
                       c.verdict, c.confidence_level, c.summary, c.recommended_action,
                       c.adoption_status, c.applied_at, c.applied_by,
                       e.name AS experiment_name, e.variable_name, e.primary_metric,
                       ev.obs_window, ev.relative_lift, ev.statistical_summary_json,
                       ev.control_valid_n, ev.treatment_valid_n
                FROM experiment_conclusions c
                JOIN experiments e ON e.experiment_id = c.experiment_id
                LEFT JOIN experiment_evaluations ev ON ev.evaluation_id = c.evaluation_id
                WHERE e.platform = ?
                  AND c.adoption_status = 'applied'
                ORDER BY c.applied_at DESC, c.conclusion_id ASC
                """,
                (platform,),
            ).fetchall()
            for r in raw_applied:
                item = dict(r)
                raw_summary = item.pop("statistical_summary_json", None)
                lift_ratio = None
                if raw_summary:
                    try:
                        import json as _json
                        lift_ratio = _json.loads(raw_summary).get("lift_ratio")
                    except Exception:
                        lift_ratio = None
                item["lift_ratio"] = lift_ratio
                applied_conclusions.append(item)
            pending_review_conclusions = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT c.conclusion_id, c.experiment_id, c.verdict, c.confidence_level,
                           c.summary, c.created_at, e.name AS experiment_name, e.variable_name
                    FROM experiment_conclusions c
                    JOIN experiments e ON e.experiment_id = c.experiment_id
                    WHERE e.platform = ?
                      AND c.adoption_status = 'pending_review'
                    ORDER BY c.created_at DESC, c.conclusion_id ASC
                    """,
                    (platform,),
                ).fetchall()
            ]

    qualified_opps = [
        o for o in opportunities if o.get("overall_score") is not None and float(o["overall_score"]) >= min_opportunity_score
    ]
    high_value_opps = [
        o for o in qualified_opps if float(o["overall_score"]) >= scale_up_opportunity_score
    ]
    supply_count = len(qualified_opps) + len(ready_targets)

    # Dynamic cadence decision rules
    if not enabled or hard_max == 0:
        rec_count = 0
        action = "hold_zero"
        rationale = f"Platform '{platform}' disabled or hard_max=0; holding at 0 publishes."
    elif supply_count == 0:
        if allow_zero or soft_min == 0:
            rec_count = 0
            action = "hold_zero"
            rationale = (
                f"No qualified opportunities (>= {min_opportunity_score}) or ready targets for '{platform}'; "
                "dynamic cadence recommends 0 publishes instead of low-quality filler."
            )
        else:
            rec_count = min(soft_min, hard_max)
            action = "scale_down"
            rationale = f"No qualified opportunities, constrained by allow_zero_publish=False; floored at {rec_count}."
    elif len(high_value_opps) >= 2 and hard_max >= 2:
        rec_count = min(len(high_value_opps), hard_max)
        action = "scale_up"
        rationale = (
            f"{len(high_value_opps)} high-conviction opportunities (>= {scale_up_opportunity_score}) "
            f"available on '{platform}'; scaling up to {rec_count} (hard_max={hard_max})."
        )
    elif running_experiments and len(qualified_opps) == 0 and len(ready_targets) > 0:
        rec_count = min(1, hard_max)
        action = "experiment_only"
        rationale = (
            f"{len(running_experiments)} running experiment(s) active on '{platform}' with "
            f"{len(ready_targets)} ready target(s); scheduling {rec_count} experiment publish."
        )
    else:
        rec_count = min(max(1, soft_min), supply_count, hard_max)
        action = "publish"
        rationale = (
            f"{len(qualified_opps)} qualified opportunities and {len(ready_targets)} ready targets "
            f"available on '{platform}'; recommending {rec_count} publish(es)."
        )

    # Capacity constraint check: never exceed actual ready capacity when provided
    if available_capacity is not None and rec_count > 0:
        cap = int(available_capacity)
        if cap == 0:
            orig_rec = rec_count
            rec_count = 0
            action = "hold_zero"
            rationale = (
                f"Capacity insufficient on '{platform}': {len(qualified_opps)} qualified opportunities "
                f"supported {orig_rec} publish(es), but available_capacity=0; holding at 0 until assets are ready."
            )
        elif rec_count > cap:
            orig_rec = rec_count
            rec_count = cap
            action = "scale_down"
            rationale = (
                f"Capacity constrained on '{platform}': scaled down from {orig_rec} to {rec_count} "
                f"(available_capacity={cap}, hard_max={hard_max})."
            )

    if applied_conclusions:
        rationale = (
            f"{rationale} Active applied experiment playbook rule(s): {len(applied_conclusions)}."
        )

    # Persist decision + immutable content-addressed input snapshots
    decision_repo = DecisionRepo(db)
    decision_repo.create_daily_decision(
        decision_id=decision_id,
        decision_date=decision_date,
        platform=platform,
        recommended_count=rec_count,
        decision_action=action,
        rationale_summary=rationale,
        resource_constraints=constraints_cfg,
        status="proposed",
    )

    input_slices = [
        ("resource_constraints", f"rc:{platform}:{decision_date}", {
            "resolved": resolved,
            "platform_effective": plat_cfg,
            "available_capacity": available_capacity,
            "min_opportunity_score": min_opportunity_score,
            "scale_up_opportunity_score": scale_up_opportunity_score,
        }),
        ("market_signal_set", f"opps:{platform}:{decision_date}", {
            "opportunities": opportunities,
            "ready_targets": ready_targets,
        }),
        ("track_state", f"tracks:{platform}:{decision_date}", {
            "track_platform_states": track_states,
        }),
        ("platform_baseline", f"baselines:{platform}:{decision_date}", {
            "baselines": baselines,
        }),
        ("experiment_state", f"exps:{platform}:{decision_date}", {
            "lifecycle_ready": has_lifecycle_tables,
            "running_experiments": running_experiments,
            "applied_conclusions": applied_conclusions,
            "pending_review_conclusions": pending_review_conclusions,
        }),
    ]

    snapshot_hashes: Dict[str, str] = {}
    for input_type, ref_id, payload in input_slices:
        di = decision_repo.attach_decision_input(
            decision_id=decision_id,
            input_type=input_type,
            input_ref_id=ref_id,
            payload=payload,
            archive_dir=archive_dir,
        )
        snapshot_hashes[input_type] = di["snapshot_sha256"]

    return DailyDecisionOutcome(
        decision_id=decision_id,
        decision_date=decision_date,
        platform=platform,
        recommended_count=rec_count,
        decision_action=action,
        rationale_summary=rationale,
        degraded_config=bool(resolved["degraded"]),
        input_snapshot_hashes=snapshot_hashes,
    )
