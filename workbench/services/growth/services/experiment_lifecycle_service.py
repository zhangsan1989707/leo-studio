"""S1.3.1 Formal Experiment Lifecycle Service & Platform Metric Whitelist.

Key guarantees:
- Platform-specific primary_metric whitelist strictly aligned with verified snapshot
  and pub_id-deduplicated coverage audit:
  * douyin: views, completion_rate, video_engagement_rate, new_followers
  * wechat_channels: views, video_engagement_rate (no confirmed per-item completion_rate/new_followers)
  * wechat_mp: reads, article_engagement_rate (no confirmed per-item new_followers;
    comments=NULL means uncollected/unavailable while real zero comments are stored as 0,
    so article_engagement_rate strictly excludes NULL likes/comments/shares and never zero-fills)
  * toutiao: restricted from formal primary-metric experiments (insufficient snapshot coverage)
- Never conflates traffic metrics (views/reads) with follower or revenue metrics.
- Never zero-fills missing (NULL) metric values.
- Single-transaction atomicity: every lifecycle business write and its corresponding
  `experiment_events` audit record execute inside the SAME `GrowthDB.write_tx()`.
- Enforces whitelist on BOTH `create_experiment()` and `record_evaluation()`, while
  keeping historical experiments fully readable via `get_experiment()` / `list_evaluations()`.
- Conclusion adoption transitions (review / apply / supersede) update `experiment_conclusions`
  only; immutable `experiment_events` (`adoption_reviewed`, `adoption_applied`,
  `adoption_superseded`) are emitted atomically by SQLite DB triggers with
  `source='db_trigger'` and `actor_identity_type='declared_unauthenticated'`,
  eliminating duplicate audit events.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from ..db import GrowthDB
from ..repo.experiment import ExperimentRepo


class PlatformMetricPolicyError(ValueError):
    """Raised when a platform/metric combination violates S1.3.1 primary metric whitelist policy."""


@dataclass(frozen=True)
class MetricSpec:
    name: str
    category: str  # 'traffic' | 'engagement' | 'follower' | 'revenue'
    formula: str
    min_coverage_threshold: float
    applicable_scope: str
    null_handling: str = "exclude_null_never_zero_fill"


PLATFORM_PRIMARY_METRIC_WHITELIST: Dict[str, Dict[str, MetricSpec]] = {
    "douyin": {
        "views": MetricSpec(
            name="views",
            category="traffic",
            formula="views (raw snapshot count)",
            min_coverage_threshold=0.80,
            applicable_scope="formal_primary_traffic_only",
        ),
        "completion_rate": MetricSpec(
            name="completion_rate",
            category="engagement",
            formula="completion_rate (0.0..1.0)",
            min_coverage_threshold=0.60,
            applicable_scope="formal_primary_video_retention",
        ),
        "video_engagement_rate": MetricSpec(
            name="video_engagement_rate",
            category="engagement",
            formula="(likes + comments + shares + favorites) / views WHERE views > 0 AND likes/comments/shares/favorites IS NOT NULL",
            min_coverage_threshold=0.80,
            applicable_scope="formal_primary_video_engagement",
        ),
        "new_followers": MetricSpec(
            name="new_followers",
            category="follower",
            formula="new_followers (raw snapshot count)",
            min_coverage_threshold=0.60,
            applicable_scope="formal_primary_follower_growth",
        ),
    },
    "wechat_channels": {
        "views": MetricSpec(
            name="views",
            category="traffic",
            formula="views (raw snapshot count)",
            min_coverage_threshold=0.80,
            applicable_scope="formal_primary_traffic_only",
        ),
        "video_engagement_rate": MetricSpec(
            name="video_engagement_rate",
            category="engagement",
            formula="(likes + comments + shares + favorites) / views WHERE views > 0 AND likes/comments/shares/favorites IS NOT NULL",
            min_coverage_threshold=0.80,
            applicable_scope="formal_primary_video_engagement",
        ),
    },
    "wechat_mp": {
        "reads": MetricSpec(
            name="reads",
            category="traffic",
            formula="reads (raw snapshot count)",
            min_coverage_threshold=0.80,
            applicable_scope="formal_primary_traffic_only",
        ),
        "article_engagement_rate": MetricSpec(
            name="article_engagement_rate",
            category="engagement",
            formula="(likes + comments + shares) / reads WHERE reads > 0 AND likes IS NOT NULL AND comments IS NOT NULL AND shares IS NOT NULL",
            min_coverage_threshold=0.80,
            applicable_scope="formal_primary_article_engagement",
        ),
    },
    # Toutiao is restricted from formal primary-metric experiments until snapshot coverage matures.
    "toutiao": {},
}


def validate_platform_primary_metric(platform: str, primary_metric: str) -> MetricSpec:
    """Validate that `primary_metric` is formally permitted on `platform`."""
    if platform not in PLATFORM_PRIMARY_METRIC_WHITELIST:
        raise PlatformMetricPolicyError(f"Unsupported platform: {platform!r}")
    allowed = PLATFORM_PRIMARY_METRIC_WHITELIST[platform]
    if not allowed:
        raise PlatformMetricPolicyError(
            f"Platform '{platform}' is currently restricted from formal primary-metric experiments "
            "due to insufficient snapshot coverage (exploratory tracking only)."
        )
    spec = allowed.get(primary_metric)
    if spec is None:
        raise PlatformMetricPolicyError(
            f"Metric '{primary_metric}' is not in the formal primary_metric whitelist for platform "
            f"'{platform}'. Allowed: {sorted(allowed.keys())}"
        )
    return spec


class ExperimentLifecycleService:
    """Service layer orchestrating S1.3.1 formal experiment lifecycle operations atomically."""

    def __init__(self, db: GrowthDB) -> None:
        self.db = db
        self.repo = ExperimentRepo(db)

    def get_experiment(self, experiment_id: str) -> Optional[Dict[str, Any]]:
        """Read an experiment record (including historical 0001 rows) without applying current write-time whitelist."""
        return self.repo.get_experiment(experiment_id)

    def list_evaluations(self, experiment_id: str) -> List[Dict[str, Any]]:
        """Read evaluation history for an experiment."""
        return self.repo.list_evaluations(experiment_id)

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
        actor: str,
        min_sample_per_arm: int = 5,
        secondary_metrics: Optional[Sequence[str]] = None,
        guardrail_metrics: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        spec = validate_platform_primary_metric(platform, primary_metric)
        with self.db.write_tx() as conn:
            exp = self.repo.create_experiment(
                experiment_id=experiment_id,
                name=name,
                hypothesis=hypothesis,
                platform=platform,
                variable_name=variable_name,
                control_desc=control_desc,
                treatment_desc=treatment_desc,
                primary_metric=primary_metric,
                start_at=start_at,
                end_at=end_at,
                status="draft",
                min_sample_per_arm=min_sample_per_arm,
                secondary_metrics=secondary_metrics,
                guardrail_metrics=guardrail_metrics,
                conn=conn,
            )
            self.repo.append_event(
                experiment_id=experiment_id,
                event_type="experiment_created",
                actor=actor,
                payload={
                    "platform": platform,
                    "primary_metric": primary_metric,
                    "metric_category": spec.category,
                    "metric_formula": spec.formula,
                },
                conn=conn,
            )
            return exp

    def start_experiment(
        self,
        *,
        experiment_id: str,
        actor: str,
        actual_started_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self.db.write_tx() as conn:
            exp = self.repo.start_experiment(
                experiment_id,
                actual_started_at=actual_started_at,
                conn=conn,
            )
            self.repo.append_event(
                experiment_id=experiment_id,
                event_type="experiment_started",
                actor=actor,
                payload={"actual_started_at": exp["actual_started_at"]},
                created_at=exp["actual_started_at"],
                conn=conn,
            )
            return exp

    def complete_experiment(
        self,
        *,
        experiment_id: str,
        actor: str,
        actual_ended_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self.db.write_tx() as conn:
            exp = self.repo.complete_experiment(
                experiment_id,
                actual_ended_at=actual_ended_at,
                conn=conn,
            )
            self.repo.append_event(
                experiment_id=experiment_id,
                event_type="experiment_completed",
                actor=actor,
                payload={"actual_ended_at": exp["actual_ended_at"]},
                created_at=exp["actual_ended_at"],
                conn=conn,
            )
            return exp

    def stop_experiment(
        self,
        *,
        experiment_id: str,
        stop_reason: str,
        actor: str,
        actual_ended_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self.db.write_tx() as conn:
            exp = self.repo.stop_experiment(
                experiment_id,
                stop_reason=stop_reason,
                actual_ended_at=actual_ended_at,
                conn=conn,
            )
            self.repo.append_event(
                experiment_id=experiment_id,
                event_type="experiment_stopped",
                actor=actor,
                payload={"actual_ended_at": exp["actual_ended_at"], "stop_reason": exp["stop_reason"]},
                created_at=exp["actual_ended_at"],
                conn=conn,
            )
            return exp

    def invalidate_experiment(
        self,
        *,
        experiment_id: str,
        stop_reason: str,
        actor: str,
        actual_ended_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self.db.write_tx() as conn:
            exp = self.repo.invalidate_experiment(
                experiment_id,
                stop_reason=stop_reason,
                actual_ended_at=actual_ended_at,
                conn=conn,
            )
            self.repo.append_event(
                experiment_id=experiment_id,
                event_type="experiment_invalidated",
                actor=actor,
                payload={"actual_ended_at": exp["actual_ended_at"], "stop_reason": exp["stop_reason"]},
                created_at=exp["actual_ended_at"],
                conn=conn,
            )
            return exp

    def exclude_sample(
        self,
        *,
        assignment_id: int,
        exclusion_reason: str,
        actor: str,
        excluded_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self.db.write_tx() as conn:
            asgn = self.repo.exclude_sample(
                assignment_id=assignment_id,
                exclusion_reason=exclusion_reason,
                excluded_at=excluded_at,
                conn=conn,
            )
            self.repo.append_event(
                experiment_id=asgn["experiment_id"],
                event_type="sample_excluded",
                actor=actor,
                payload={
                    "assignment_id": assignment_id,
                    "exclusion_reason": asgn["exclusion_reason"],
                },
                created_at=asgn["excluded_at"],
                conn=conn,
            )
            return asgn

    _SYSTEM_SUMMARY_KEYS = frozenset({
        "verdict",
        "lift_ratio",
        "relative_lift",
        "obs_window",
        "sample_counts",
        "note",
        "win_ratio",
    })

    @staticmethod
    def _values_match(claimed: Optional[float], actual: Optional[float], *, tol: float = 1e-4) -> bool:
        """Compare caller-supplied rounded 4-decimal metric values against engine outputs.

        Tolerance (`1e-4`) applies ONLY to caller input validation on 4-decimal engine outputs
        (medians, lift_ratio, relative_lift); persisted rows always store exact engine outputs.
        Decision threshold `win_ratio` uses exact equality (zero tolerance).
        """
        if claimed is None and actual is None:
            return True
        if claimed is None or actual is None:
            return False
        if isinstance(claimed, bool) or not isinstance(claimed, (int, float)):
            return False
        try:
            claimed_f = float(claimed)
        except OverflowError:
            return False
        if not math.isfinite(claimed_f):
            return False
        return abs(claimed_f - float(actual)) <= tol

    @classmethod
    def _build_canonical_statistical_summary(
        cls,
        actual: Any,
        *,
        obs_window: str,
        win_ratio: float,
        caller_metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Construct the authoritative statistical_summary strictly from engine outputs.

        Any optional non-system metadata supplied by the caller is isolated under
        `caller_metadata` and can never override engine-computed fields.
        """
        summary: Dict[str, Any] = {
            "verdict": actual.verdict,
            "lift_ratio": actual.lift_ratio,
            "relative_lift": actual.relative_lift,
            "obs_window": obs_window,
            "sample_counts": actual.sample_counts,
            "note": actual.note,
            "win_ratio": win_ratio,
        }
        if caller_metadata:
            summary["caller_metadata"] = dict(caller_metadata)
        return summary

    @classmethod
    def _validate_and_canonicalize_summary(
        cls,
        claimed_summary: Any,
        actual: Any,
        *,
        experiment_id: str,
        obs_window: str,
        win_ratio: float,
    ) -> Dict[str, Any]:
        """Validate caller statistical_summary against engine outputs and return canonical summary.

        - `claimed_summary` must be a dict containing a non-None `verdict` matching `actual.verdict`.
        - Every protected system field present in `claimed_summary` (`lift_ratio`, `relative_lift`,
          `obs_window`, `sample_counts`, `note`, `win_ratio`) must match the engine output exactly.
        - Returns a freshly constructed canonical summary with all system fields sourced strictly
          from `actual`; non-system keys are isolated under `caller_metadata`.
        """
        if not isinstance(claimed_summary, dict):
            raise ValueError(
                f"Evaluation statistical_summary for '{experiment_id}' must be a dict, got {type(claimed_summary).__name__}."
            )
        if "verdict" not in claimed_summary or claimed_summary["verdict"] is None:
            raise ValueError(
                f"Evaluation statistical_summary for '{experiment_id}' (obs_window='{obs_window}') "
                f"must explicitly include non-None 'verdict' matching engine verdict {actual.verdict!r}."
            )
        if claimed_summary["verdict"] != actual.verdict:
            raise ValueError(
                f"Evaluation verdict mismatch for '{experiment_id}' (obs_window='{obs_window}'): "
                f"claimed={claimed_summary['verdict']!r} != actual={actual.verdict!r}."
            )
        if "lift_ratio" in claimed_summary and not cls._values_match(
            claimed_summary["lift_ratio"], actual.lift_ratio
        ):
            raise ValueError(
                f"Evaluation statistical_summary.lift_ratio mismatch for '{experiment_id}': "
                f"claimed={claimed_summary['lift_ratio']!r} != actual={actual.lift_ratio!r}."
            )
        if "relative_lift" in claimed_summary and not cls._values_match(
            claimed_summary["relative_lift"], actual.relative_lift
        ):
            raise ValueError(
                f"Evaluation statistical_summary.relative_lift mismatch for '{experiment_id}': "
                f"claimed={claimed_summary['relative_lift']!r} != actual={actual.relative_lift!r}."
            )
        if "obs_window" in claimed_summary and claimed_summary["obs_window"] != obs_window:
            raise ValueError(
                f"Evaluation statistical_summary.obs_window mismatch for '{experiment_id}': "
                f"claimed={claimed_summary['obs_window']!r} != actual={obs_window!r}."
            )
        if "sample_counts" in claimed_summary and claimed_summary["sample_counts"] != actual.sample_counts:
            raise ValueError(
                f"Evaluation statistical_summary.sample_counts mismatch for '{experiment_id}': "
                f"claimed={claimed_summary['sample_counts']!r} != actual={actual.sample_counts!r}."
            )
        if "note" in claimed_summary and claimed_summary["note"] != actual.note:
            raise ValueError(
                f"Evaluation statistical_summary.note mismatch for '{experiment_id}': "
                f"claimed={claimed_summary['note']!r} != actual={actual.note!r}."
            )
        if "win_ratio" in claimed_summary:
            raw_wr = claimed_summary["win_ratio"]
            if isinstance(raw_wr, bool) or not isinstance(raw_wr, (int, float)):
                raise ValueError(
                    f"Evaluation statistical_summary.win_ratio mismatch for '{experiment_id}': "
                    f"claimed={raw_wr!r} != actual={win_ratio!r}."
                )
            try:
                claimed_wr = float(raw_wr)
            except OverflowError as exc:
                raise ValueError(
                    f"Evaluation statistical_summary.win_ratio mismatch for '{experiment_id}': "
                    f"claimed={raw_wr!r} != actual={win_ratio!r}."
                ) from exc
            if not math.isfinite(claimed_wr) or claimed_wr != win_ratio:
                raise ValueError(
                    f"Evaluation statistical_summary.win_ratio mismatch for '{experiment_id}': "
                    f"claimed={raw_wr!r} != actual={win_ratio!r}."
                )

        extra_meta = {
            k: v
            for k, v in claimed_summary.items()
            if k not in cls._SYSTEM_SUMMARY_KEYS and k != "caller_metadata"
        }
        if "caller_metadata" in claimed_summary:
            if not isinstance(claimed_summary["caller_metadata"], dict):
                raise ValueError("statistical_summary.caller_metadata must be a dict if provided.")
            for mk, mv in claimed_summary["caller_metadata"].items():
                extra_meta.setdefault(mk, mv)

        return cls._build_canonical_statistical_summary(
            actual,
            obs_window=obs_window,
            win_ratio=win_ratio,
            caller_metadata=extra_meta or None,
        )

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
        actor: str,
        is_interim: bool = False,
        win_ratio: float = 1.3,
        decision_snapshot_sha256: Optional[str] = None,
        evaluated_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Persist an evaluation strictly verified against live DB snapshots inside ONE write_tx().

        Caller-supplied counts, medians, relative_lift, and statistical_summary are NEVER trusted
        blindly: inside the same `BEGIN IMMEDIATE` transaction, `evaluate_experiment(..., conn=conn)`
        is recomputed for `(experiment_id, obs_window)`, every statistical column and summary system
        field is verified against engine output, and the persisted `statistical_summary_json` is
        constructed canonically by the Service from engine outputs (never raw caller JSON).
        Formal (`is_interim=False`) evaluations must use the authoritative `FORMAL_WIN_RATIO` rule.
        """
        from .experiment_engine import (
            FORMAL_WIN_RATIO,
            VALID_OBS_WINDOWS,
            evaluate_experiment,
            validate_win_ratio,
        )

        validated_win_ratio = validate_win_ratio(win_ratio)
        if not is_interim and validated_win_ratio != FORMAL_WIN_RATIO:
            raise ValueError(
                f"Formal (non-interim) evaluation must use authoritative FORMAL_WIN_RATIO={FORMAL_WIN_RATIO}, "
                f"got win_ratio={validated_win_ratio}."
            )
        if obs_window not in VALID_OBS_WINDOWS:
            raise ValueError(f"Invalid obs_window '{obs_window}'; allowed: {sorted(VALID_OBS_WINDOWS)}")

        with self.db.write_tx() as conn:
            exp = self.repo.get_experiment(experiment_id, conn=conn)
            if exp is None:
                raise KeyError(f"Experiment not found: {experiment_id}")
            # Enforce platform metric whitelist and primary_metric consistency on evaluation writes
            spec = validate_platform_primary_metric(str(exp["platform"]), primary_metric_name)
            if primary_metric_name != exp["primary_metric"]:
                raise PlatformMetricPolicyError(
                    f"Evaluation primary_metric_name '{primary_metric_name}' does not match "
                    f"experiment '{experiment_id}' primary_metric '{exp['primary_metric']}'"
                )

            actual = evaluate_experiment(
                self.db,
                experiment_id=experiment_id,
                obs_window=obs_window,
                win_ratio=validated_win_ratio,
                conn=conn,
            )
            actual_ctrl_n = actual.sample_counts["control"]["metric_valid_count"]
            actual_treat_n = actual.sample_counts["treatment"]["metric_valid_count"]

            if control_valid_n != actual_ctrl_n or treatment_valid_n != actual_treat_n:
                raise ValueError(
                    f"Evaluation sample count mismatch for experiment '{experiment_id}' "
                    f"(obs_window='{obs_window}'): claimed (control={control_valid_n}, "
                    f"treatment={treatment_valid_n}) != actual (control={actual_ctrl_n}, "
                    f"treatment={actual_treat_n})."
                )
            if not self._values_match(control_metric_value, actual.control_median):
                raise ValueError(
                    f"Evaluation control_metric_value mismatch for '{experiment_id}' "
                    f"(obs_window='{obs_window}'): claimed={control_metric_value} != actual={actual.control_median}."
                )
            if not self._values_match(treatment_metric_value, actual.treatment_median):
                raise ValueError(
                    f"Evaluation treatment_metric_value mismatch for '{experiment_id}' "
                    f"(obs_window='{obs_window}'): claimed={treatment_metric_value} != actual={actual.treatment_median}."
                )
            if not self._values_match(relative_lift, actual.relative_lift):
                raise ValueError(
                    f"Evaluation relative_lift mismatch for '{experiment_id}' "
                    f"(obs_window='{obs_window}'): claimed={relative_lift} != actual={actual.relative_lift}."
                )

            canonical_summary = self._validate_and_canonicalize_summary(
                statistical_summary,
                actual,
                experiment_id=experiment_id,
                obs_window=obs_window,
                win_ratio=validated_win_ratio,
            )

            if not is_interim and actual.verdict == "insufficient_sample":
                raise ValueError(
                    f"Cannot record formal final evaluation for '{experiment_id}' in obs_window='{obs_window}': "
                    f"{actual.note}"
                )

            ev = self.repo.record_evaluation(
                evaluation_id=evaluation_id,
                experiment_id=experiment_id,
                obs_window=obs_window,
                control_valid_n=actual_ctrl_n,
                treatment_valid_n=actual_treat_n,
                primary_metric_name=actual.primary_metric,
                control_metric_value=actual.control_median,
                treatment_metric_value=actual.treatment_median,
                relative_lift=actual.relative_lift,
                statistical_summary=canonical_summary,
                is_interim=is_interim,
                decision_snapshot_sha256=decision_snapshot_sha256,
                evaluated_at=evaluated_at,
                conn=conn,
            )
            self.repo.append_event(
                experiment_id=experiment_id,
                event_type="evaluation_recorded",
                actor=actor,
                payload={
                    "evaluation_id": evaluation_id,
                    "is_interim": bool(ev["is_interim"]),
                    "obs_window": obs_window,
                    "primary_metric_name": actual.primary_metric,
                    "metric_category": spec.category,
                    "verdict": actual.verdict,
                    "win_ratio": validated_win_ratio,
                },
                created_at=ev["evaluated_at"],
                conn=conn,
            )
            return ev

    def evaluate_and_record(
        self,
        *,
        evaluation_id: str,
        experiment_id: str,
        obs_window: str,
        actor: str,
        is_interim: bool = False,
        win_ratio: float = 1.3,
        caller_metadata: Optional[Dict[str, Any]] = None,
        decision_snapshot_sha256: Optional[str] = None,
        evaluated_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Compute experiment metrics strictly within `obs_window` and persist evaluation + audit
        atomically inside ONE `BEGIN IMMEDIATE` SQLite transaction snapshot."""
        from .experiment_engine import (
            FORMAL_WIN_RATIO,
            VALID_OBS_WINDOWS,
            evaluate_experiment,
            validate_win_ratio,
        )

        validated_win_ratio = validate_win_ratio(win_ratio)
        if not is_interim and validated_win_ratio != FORMAL_WIN_RATIO:
            raise ValueError(
                f"Formal (non-interim) evaluation must use authoritative FORMAL_WIN_RATIO={FORMAL_WIN_RATIO}, "
                f"got win_ratio={validated_win_ratio}."
            )
        if obs_window not in VALID_OBS_WINDOWS:
            raise ValueError(f"Invalid obs_window '{obs_window}'; allowed: {sorted(VALID_OBS_WINDOWS)}")
        if caller_metadata is not None and not isinstance(caller_metadata, dict):
            raise ValueError("caller_metadata must be a dict if provided.")

        with self.db.write_tx() as conn:
            exp = self.repo.get_experiment(experiment_id, conn=conn)
            if exp is None:
                raise KeyError(f"Experiment not found: {experiment_id}")
            spec = validate_platform_primary_metric(str(exp["platform"]), str(exp["primary_metric"]))

            res = evaluate_experiment(
                self.db,
                experiment_id=experiment_id,
                obs_window=obs_window,
                win_ratio=validated_win_ratio,
                conn=conn,
            )
            ctrl_n = res.sample_counts["control"]["metric_valid_count"]
            treat_n = res.sample_counts["treatment"]["metric_valid_count"]
            if not is_interim and res.verdict == "insufficient_sample":
                raise ValueError(
                    f"Cannot record formal final evaluation for '{experiment_id}' in obs_window='{obs_window}': "
                    f"{res.note}"
                )

            canonical_summary = self._build_canonical_statistical_summary(
                res,
                obs_window=obs_window,
                win_ratio=validated_win_ratio,
                caller_metadata=caller_metadata,
            )
            ev = self.repo.record_evaluation(
                evaluation_id=evaluation_id,
                experiment_id=experiment_id,
                obs_window=obs_window,
                control_valid_n=ctrl_n,
                treatment_valid_n=treat_n,
                primary_metric_name=res.primary_metric,
                control_metric_value=res.control_median,
                treatment_metric_value=res.treatment_median,
                relative_lift=res.relative_lift,
                statistical_summary=canonical_summary,
                is_interim=is_interim,
                decision_snapshot_sha256=decision_snapshot_sha256,
                evaluated_at=evaluated_at,
                conn=conn,
            )
            self.repo.append_event(
                experiment_id=experiment_id,
                event_type="evaluation_recorded",
                actor=actor,
                payload={
                    "evaluation_id": evaluation_id,
                    "is_interim": bool(ev["is_interim"]),
                    "obs_window": obs_window,
                    "primary_metric_name": res.primary_metric,
                    "metric_category": spec.category,
                    "verdict": res.verdict,
                    "win_ratio": validated_win_ratio,
                },
                created_at=ev["evaluated_at"],
                conn=conn,
            )
            return ev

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
        actor: str,
        created_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self.db.write_tx() as conn:
            conc = self.repo.create_conclusion(
                conclusion_id=conclusion_id,
                experiment_id=experiment_id,
                evaluation_id=evaluation_id,
                verdict=verdict,
                confidence_level=confidence_level,
                summary=summary,
                recommended_action=recommended_action,
                created_at=created_at,
                conn=conn,
            )
            self.repo.append_event(
                experiment_id=experiment_id,
                event_type="conclusion_created",
                actor=actor,
                payload={
                    "conclusion_id": conclusion_id,
                    "evaluation_id": evaluation_id,
                    "verdict": verdict,
                },
                created_at=conc["created_at"],
                conn=conn,
            )
            return conc

    # Adoption state transitions: delegate event emission strictly to DB triggers (zero duplicates)
    def review_conclusion(
        self,
        *,
        conclusion_id: str,
        decision: str,
        reviewed_by: str,
        reviewed_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self.repo.review_conclusion(
            conclusion_id=conclusion_id,
            decision=decision,
            reviewed_by=reviewed_by,
            reviewed_at=reviewed_at,
        )

    def apply_conclusion(
        self,
        *,
        conclusion_id: str,
        applied_by: str,
        applied_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self.repo.apply_conclusion(
            conclusion_id=conclusion_id,
            applied_by=applied_by,
            applied_at=applied_at,
        )

    def supersede_conclusion(
        self,
        *,
        conclusion_id: str,
        superseded_by: str,
        superseded_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self.repo.supersede_conclusion(
            conclusion_id=conclusion_id,
            superseded_by=superseded_by,
            superseded_at=superseded_at,
        )

    def list_events(self, experiment_id: str) -> List[Dict[str, Any]]:
        return self.repo.list_events(experiment_id)
