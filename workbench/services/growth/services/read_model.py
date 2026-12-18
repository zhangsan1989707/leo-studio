"""Read-only Growth OS 2.0 query projections for Workbench API & UI (Stage 3).

Strict guarantees:
- 100% read-only (`db.read_conn()`): never mutates `data/growth.sqlite3`,
  never modifies legacy production JSON files or scripts.
- Strict platform isolation on all platform-scoped queries.
- Live SHA-256 verification of immutable `decision_input_snapshots` on demand.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from ..constants import PLATFORM_SET
from ..db import GrowthDB
from ..repo import DecisionRepo, ExperimentRepo
from .backup_restore import GrowthBackupManager
from .calibration_audit import run_clean_calibration_audit
from .experiment_engine import FORMAL_WIN_RATIO, VALID_OBS_WINDOWS
from .experiment_lifecycle_service import PLATFORM_PRIMARY_METRIC_WHITELIST

PLATFORMS_ORDER = ("douyin", "wechat_channels", "wechat_mp", "toutiao")

PLATFORM_LABELS = {
    "douyin": "抖音",
    "wechat_channels": "视频号",
    "wechat_mp": "公众号",
    "toutiao": "头条号",
}

_LIFECYCLE_REQUIRED_TABLES = (
    "experiment_evaluations",
    "experiment_conclusions",
    "experiment_events",
)


def _has_experiment_lifecycle_tables(conn: Any) -> bool:
    """Return True iff S1.3.1 (0002) experiment lifecycle tables exist in the DB."""
    rows = conn.execute(
        """
        SELECT name FROM sqlite_master
        WHERE type = 'table'
          AND name IN ('experiment_evaluations', 'experiment_conclusions', 'experiment_events')
        """
    ).fetchall()
    found = {str(r["name"]) for r in rows}
    return all(tbl in found for tbl in _LIFECYCLE_REQUIRED_TABLES)


def _safe_json_loads(raw: Optional[str], default: Any = None) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def get_growth_experiment_metric_policy() -> Dict[str, Any]:
    """Return S1.3.1 platform primary-metric whitelist and formal evaluation parameters."""
    platforms_payload: Dict[str, Any] = {}
    for plat in PLATFORMS_ORDER:
        specs = PLATFORM_PRIMARY_METRIC_WHITELIST.get(plat, {})
        platforms_payload[plat] = {
            "label": PLATFORM_LABELS.get(plat, plat),
            "restricted": len(specs) == 0,
            "metrics": [
                {
                    "name": spec.name,
                    "category": spec.category,
                    "formula": spec.formula,
                    "min_coverage_threshold": spec.min_coverage_threshold,
                    "applicable_scope": spec.applicable_scope,
                    "null_handling": spec.null_handling,
                }
                for spec in specs.values()
            ],
        }
    return {
        "formal_win_ratio": FORMAL_WIN_RATIO,
        "valid_obs_windows": sorted(VALID_OBS_WINDOWS),
        "platforms": platforms_payload,
    }


def _normalize_platform_filter(platform: Optional[str]) -> Optional[str]:
    if not platform or platform == "all":
        return None
    p = platform.strip().lower()
    if p not in PLATFORM_SET:
        raise ValueError(f"Invalid platform: {platform}")
    return p


def _latest_backup_summary(backup_root: Optional[Union[str, Path]]) -> Optional[Dict[str, Any]]:
    if not backup_root:
        return None
    broot = Path(backup_root)
    if not broot.is_dir():
        return None
    mgr = GrowthBackupManager(broot)
    backups = mgr.list_backups()
    if not backups:
        return None
    latest = sorted(backups, key=lambda b: b.created_at, reverse=True)[0]
    return {
        "backup_id": latest.backup_id,
        "created_at": latest.created_at,
        "sha256_prefix": latest.sha256[:16],
        "byte_size": latest.byte_size,
        "schema_version": latest.schema_version,
        "integrity_check": latest.integrity_check,
    }


def get_growth_overview(
    db: GrowthDB,
    *,
    platform: Optional[str] = None,
    backup_root: Optional[Union[str, Path]] = None,
) -> Dict[str, Any]:
    """Return high-level Growth OS health, counts, and per-platform summary cards."""
    plat_filter = _normalize_platform_filter(platform)
    if not db.db_path.is_file():
        return {
            "db_ready": False,
            "db_path_name": db.db_path.name,
            "schema_version": None,
            "counts": {},
            "latest_backup": _latest_backup_summary(backup_root),
            "platforms": [],
        }

    with db.read_conn() as conn:
        schema_row = conn.execute(
            "SELECT version, applied_at FROM schema_migrations WHERE status = 'applied' ORDER BY version DESC LIMIT 1"
        ).fetchone()
        schema_version = str(schema_row["version"]) if schema_row else None
        schema_applied_at = str(schema_row["applied_at"]) if schema_row else None

        count_tables = (
            "contents",
            "content_publications",
            "publication_metrics_snapshots",
            "account_daily_snapshots",
            "platform_baselines",
            "market_signals",
            "content_opportunities",
            "tracks",
            "track_platform_states",
            "experiments",
            "daily_publish_decisions",
            "decision_inputs",
            "decision_input_snapshots",
            "ingestion_batches",
        )
        counts: Dict[str, int] = {}
        for tbl in count_tables:
            counts[tbl] = int(conn.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0])

        lifecycle_ready = _has_experiment_lifecycle_tables(conn)
        playbook_summary = {
            "applied_count": 0,
            "pending_review_count": 0,
            "approved_unapplied_count": 0,
        }
        if lifecycle_ready:
            if plat_filter:
                pb_rows = conn.execute(
                    """
                    SELECT c.adoption_status, COUNT(*) AS cnt
                    FROM experiment_conclusions c
                    JOIN experiments e ON e.experiment_id = c.experiment_id
                    WHERE e.platform = ?
                    GROUP BY c.adoption_status
                    """,
                    (plat_filter,),
                ).fetchall()
            else:
                pb_rows = conn.execute(
                    """
                    SELECT adoption_status, COUNT(*) AS cnt
                    FROM experiment_conclusions
                    GROUP BY adoption_status
                    """
                ).fetchall()
            pb_map = {str(r["adoption_status"]): int(r["cnt"] or 0) for r in pb_rows}
            playbook_summary = {
                "applied_count": pb_map.get("applied", 0),
                "pending_review_count": pb_map.get("pending_review", 0),
                "approved_unapplied_count": pb_map.get("approved", 0),
            }

        target_platforms = (plat_filter,) if plat_filter else PLATFORMS_ORDER
        platform_cards: List[Dict[str, Any]] = []
        for p in target_platforms:
            pub_row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_pubs,
                    SUM(CASE WHEN content_id IS NOT NULL THEN 1 ELSE 0 END) AS matched_pubs,
                    SUM(CASE WHEN content_id IS NULL THEN 1 ELSE 0 END) AS unmatched_pubs
                FROM content_publications
                WHERE platform = ?
                """,
                (p,),
            ).fetchone()
            total_pubs = int(pub_row["total_pubs"] or 0)
            matched_pubs = int(pub_row["matched_pubs"] or 0)
            unmatched_pubs = int(pub_row["unmatched_pubs"] or 0)

            bl_row = conn.execute(
                """
                SELECT
                    COUNT(*) AS bucket_count,
                    MAX(as_of_date) AS latest_as_of_date,
                    MAX(sample_size) AS max_sample_size
                FROM platform_baselines
                WHERE platform = ?
                """,
                (p,),
            ).fetchone()

            dec_row = conn.execute(
                """
                SELECT decision_id, decision_date, recommended_count, decision_action,
                       rationale_summary, status, created_at
                FROM daily_publish_decisions
                WHERE platform = ?
                ORDER BY decision_date DESC, created_at DESC
                LIMIT 1
                """,
                (p,),
            ).fetchone()

            track_active = int(
                conn.execute(
                    """
                    SELECT COUNT(*) FROM track_platform_states
                    WHERE platform = ? AND state IN ('testing', 'validated', 'scaling')
                    """,
                    (p,),
                ).fetchone()[0]
            )
            exp_running = int(
                conn.execute(
                    "SELECT COUNT(*) FROM experiments WHERE platform = ? AND status = 'running'",
                    (p,),
                ).fetchone()[0]
            )
            applied_conc = 0
            pending_conc = 0
            if lifecycle_ready:
                conc_rows = conn.execute(
                    """
                    SELECT c.adoption_status, COUNT(*) AS cnt
                    FROM experiment_conclusions c
                    JOIN experiments e ON e.experiment_id = c.experiment_id
                    WHERE e.platform = ?
                      AND c.adoption_status IN ('applied', 'pending_review')
                    GROUP BY c.adoption_status
                    """,
                    (p,),
                ).fetchall()
                conc_map = {str(r["adoption_status"]): int(r["cnt"] or 0) for r in conc_rows}
                applied_conc = conc_map.get("applied", 0)
                pending_conc = conc_map.get("pending_review", 0)

            platform_cards.append(
                {
                    "platform": p,
                    "label": PLATFORM_LABELS.get(p, p),
                    "total_publications": total_pubs,
                    "matched_publications": matched_pubs,
                    "unmatched_publications": unmatched_pubs,
                    "match_rate": round((matched_pubs / total_pubs) * 100, 1) if total_pubs > 0 else 0.0,
                    "baseline_buckets": int(bl_row["bucket_count"] or 0),
                    "latest_baseline_date": bl_row["latest_as_of_date"],
                    "max_baseline_sample_size": int(bl_row["max_sample_size"] or 0),
                    "active_tracks": track_active,
                    "running_experiments": exp_running,
                    "applied_conclusions": applied_conc,
                    "pending_review_conclusions": pending_conc,
                    "latest_decision": dict(dec_row) if dec_row else None,
                }
            )

    return {
        "db_ready": True,
        "db_path_name": db.db_path.name,
        "schema_version": schema_version,
        "schema_applied_at": schema_applied_at,
        "lifecycle_ready": lifecycle_ready,
        "playbook_summary": playbook_summary,
        "counts": counts,
        "latest_backup": _latest_backup_summary(backup_root),
        "platforms": platform_cards,
    }


def get_growth_decisions(
    db: GrowthDB,
    *,
    platform: Optional[str] = None,
    limit: int = 20,
    verify_snapshots: bool = True,
) -> Dict[str, Any]:
    """Return recent daily publish decisions with linked immutable input snapshots."""
    plat_filter = _normalize_platform_filter(platform)
    safe_limit = max(1, min(int(limit), 100))
    if not db.db_path.is_file():
        return {"decisions": [], "total": 0}

    decision_repo = DecisionRepo(db)
    with db.read_conn() as conn:
        if plat_filter:
            rows = conn.execute(
                """
                SELECT decision_id, decision_date, platform, recommended_count,
                       decision_action, rationale_summary, status, created_at, updated_at
                FROM daily_publish_decisions
                WHERE platform = ?
                ORDER BY decision_date DESC, created_at DESC
                LIMIT ?
                """,
                (plat_filter, safe_limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT decision_id, decision_date, platform, recommended_count,
                       decision_action, rationale_summary, status, created_at, updated_at
                FROM daily_publish_decisions
                ORDER BY decision_date DESC, created_at DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()

        decisions: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["platform_label"] = PLATFORM_LABELS.get(item["platform"], item["platform"])
            input_rows = conn.execute(
                """
                SELECT di.input_type, di.input_ref_id, di.snapshot_sha256,
                       s.byte_size, s.created_at AS snapshot_created_at
                FROM decision_inputs di
                JOIN decision_input_snapshots s ON s.snapshot_sha256 = di.snapshot_sha256
                WHERE di.decision_id = ?
                ORDER BY di.input_type ASC
                """,
                (item["decision_id"],),
            ).fetchall()

            inputs: List[Dict[str, Any]] = []
            all_verified = True
            for ir in input_rows:
                entry = dict(ir)
                entry["sha256_prefix"] = entry["snapshot_sha256"][:16]
                if verify_snapshots:
                    v = decision_repo.verify_input_snapshot(entry["snapshot_sha256"], strict=True)
                    entry["verified"] = bool(v.ok)
                    entry["verify_detail"] = v.detail
                    if not v.ok:
                        all_verified = False
                else:
                    entry["verified"] = None
                inputs.append(entry)

            item["inputs"] = inputs
            item["all_snapshots_verified"] = all_verified if (verify_snapshots and inputs) else None
            decisions.append(item)

    return {"decisions": decisions, "total": len(decisions)}


def get_decision_snapshot_detail(
    db: GrowthDB,
    *,
    snapshot_sha256: str,
) -> Optional[Dict[str, Any]]:
    """Fetch an immutable decision input snapshot payload and verify its SHA-256."""
    if not db.db_path.is_file():
        return None
    sha = snapshot_sha256.strip().lower()
    if len(sha) != 64:
        raise ValueError("Invalid snapshot_sha256 length")

    decision_repo = DecisionRepo(db)
    with db.read_conn() as conn:
        row = conn.execute(
            """
            SELECT snapshot_sha256, payload_type, canonical_json, byte_size, archive_path, created_at
            FROM decision_input_snapshots
            WHERE snapshot_sha256 = ?
            """,
            (sha,),
        ).fetchone()
    if row is None:
        return None

    v = decision_repo.verify_input_snapshot(sha, strict=True)
    parsed_payload: Any
    try:
        parsed_payload = json.loads(row["canonical_json"])
    except Exception:
        parsed_payload = row["canonical_json"]

    return {
        "snapshot_sha256": row["snapshot_sha256"],
        "payload_type": row["payload_type"],
        "byte_size": int(row["byte_size"]),
        "archive_path": row["archive_path"],
        "created_at": row["created_at"],
        "verification": asdict(v),
        "payload": parsed_payload,
    }


def get_growth_baselines(
    db: GrowthDB,
    *,
    platform: Optional[str] = None,
    limit: int = 100,
) -> Dict[str, Any]:
    """Return exact 5-dimension platform baselines."""
    plat_filter = _normalize_platform_filter(platform)
    safe_limit = max(1, min(int(limit), 200))
    if not db.db_path.is_file():
        return {"baselines": [], "total": 0}

    with db.read_conn() as conn:
        if plat_filter:
            rows = conn.execute(
                """
                SELECT baseline_id, platform, asset_type, length_bucket, obs_window,
                       time_window_days, as_of_date, sample_size,
                       p50_primary_metric, p75_primary_metric, p90_primary_metric,
                       p50_new_followers, mean_completion_rate, computed_at
                FROM platform_baselines
                WHERE platform = ?
                ORDER BY as_of_date DESC, sample_size DESC, time_window_days DESC
                LIMIT ?
                """,
                (plat_filter, safe_limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT baseline_id, platform, asset_type, length_bucket, obs_window,
                       time_window_days, as_of_date, sample_size,
                       p50_primary_metric, p75_primary_metric, p90_primary_metric,
                       p50_new_followers, mean_completion_rate, computed_at
                FROM platform_baselines
                ORDER BY platform ASC, as_of_date DESC, sample_size DESC, time_window_days DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()

    baselines = []
    for r in rows:
        item = dict(r)
        item["platform_label"] = PLATFORM_LABELS.get(item["platform"], item["platform"])
        item["is_cold_start"] = int(item["sample_size"] or 0) < 10
        baselines.append(item)
    return {"baselines": baselines, "total": len(baselines)}


def get_growth_signals_and_opportunities(
    db: GrowthDB,
    *,
    platform: Optional[str] = None,
    limit: int = 50,
) -> Dict[str, Any]:
    """Return recent market signals and promoted content opportunities."""
    plat_filter = _normalize_platform_filter(platform)
    safe_limit = max(1, min(int(limit), 150))
    if not db.db_path.is_file():
        return {"signals": [], "opportunities": [], "signal_total": 0, "opportunity_total": 0}

    with db.read_conn() as conn:
        if plat_filter:
            sig_rows = conn.execute(
                """
                SELECT signal_id, source_type, source_name, source_url, platform_hint,
                       title, summary, signal_strength, quality_score, observed_at, ingestion_batch_id
                FROM market_signals
                WHERE platform_hint = ? OR platform_hint IS NULL
                ORDER BY observed_at DESC, quality_score DESC, signal_strength DESC
                LIMIT ?
                """,
                (plat_filter, safe_limit),
            ).fetchall()
            opp_rows = conn.execute(
                """
                SELECT opportunity_id, title, target_platform, angle_summary,
                       demand_score, competition_score, overall_score, status, expires_at, created_at
                FROM content_opportunities
                WHERE target_platform = ? OR target_platform IS NULL
                ORDER BY COALESCE(overall_score, 0) DESC, created_at DESC
                LIMIT ?
                """,
                (plat_filter, safe_limit),
            ).fetchall()
        else:
            sig_rows = conn.execute(
                """
                SELECT signal_id, source_type, source_name, source_url, platform_hint,
                       title, summary, signal_strength, quality_score, observed_at, ingestion_batch_id
                FROM market_signals
                ORDER BY observed_at DESC, quality_score DESC, signal_strength DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
            opp_rows = conn.execute(
                """
                SELECT opportunity_id, title, target_platform, angle_summary,
                       demand_score, competition_score, overall_score, status, expires_at, created_at
                FROM content_opportunities
                ORDER BY COALESCE(overall_score, 0) DESC, created_at DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()

    signals = [dict(r) for r in sig_rows]
    opportunities = [dict(r) for r in opp_rows]
    return {
        "signals": signals,
        "opportunities": opportunities,
        "signal_total": len(signals),
        "opportunity_total": len(opportunities),
    }


def get_growth_tracks_and_experiments(
    db: GrowthDB,
    *,
    platform: Optional[str] = None,
) -> Dict[str, Any]:
    """Return per-platform track lifecycle states and controlled experiments."""
    plat_filter = _normalize_platform_filter(platform)
    policy = get_growth_experiment_metric_policy()
    if not db.db_path.is_file():
        return {
            "tracks": [],
            "experiments": [],
            "lifecycle_ready": False,
            "metric_policy": policy,
        }

    with db.read_conn() as conn:
        lifecycle_ready = _has_experiment_lifecycle_tables(conn)
        if plat_filter:
            track_rows = conn.execute(
                """
                SELECT tps.track_id, t.name AS track_name, t.lifecycle_stage,
                       tps.platform, tps.state, tps.sample_publications,
                       tps.win_rate, tps.last_evaluated_at, tps.notes
                FROM track_platform_states tps
                JOIN tracks t ON t.track_id = tps.track_id
                WHERE tps.platform = ?
                ORDER BY tps.last_evaluated_at DESC, tps.track_id ASC
                """,
                (plat_filter,),
            ).fetchall()
            exp_rows = conn.execute(
                """
                SELECT *
                FROM experiments
                WHERE platform = ?
                ORDER BY created_at DESC
                """,
                (plat_filter,),
            ).fetchall()
        else:
            track_rows = conn.execute(
                """
                SELECT tps.track_id, t.name AS track_name, t.lifecycle_stage,
                       tps.platform, tps.state, tps.sample_publications,
                       tps.win_rate, tps.last_evaluated_at, tps.notes
                FROM track_platform_states tps
                JOIN tracks t ON t.track_id = tps.track_id
                ORDER BY tps.platform ASC, tps.last_evaluated_at DESC, tps.track_id ASC
                """
            ).fetchall()
            exp_rows = conn.execute(
                """
                SELECT *
                FROM experiments
                ORDER BY created_at DESC
                """
            ).fetchall()

        tracks = []
        for r in track_rows:
            item = dict(r)
            item["platform_label"] = PLATFORM_LABELS.get(item["platform"], item["platform"])
            tracks.append(item)

        experiments = []
        for r in exp_rows:
            item = dict(r)
            item["platform_label"] = PLATFORM_LABELS.get(item["platform"], item["platform"])
            arm_counts = conn.execute(
                """
                SELECT arm, COUNT(DISTINCT pub_id) AS unique_pubs
                FROM experiment_assignments
                WHERE experiment_id = ? AND pub_id IS NOT NULL AND assignment_status != 'excluded'
                GROUP BY arm
                """,
                (item["experiment_id"],),
            ).fetchall()
            item["arm_samples"] = {str(a["arm"]): int(a["unique_pubs"]) for a in arm_counts}
            experiments.append(item)

    return {
        "tracks": tracks,
        "experiments": experiments,
        "lifecycle_ready": lifecycle_ready,
        "metric_policy": policy,
    }


def get_growth_experiment_detail(
    db: GrowthDB,
    *,
    experiment_id: str,
) -> Optional[Dict[str, Any]]:
    """Return full S1.3.2 experiment lifecycle detail (gracefully supports 0001 and 0002 schemas)."""
    if not db.db_path.is_file():
        return None

    exp_repo = ExperimentRepo(db)
    with db.read_conn() as conn:
        row = conn.execute(
            "SELECT * FROM experiments WHERE experiment_id = ?",
            (experiment_id,),
        ).fetchone()
        if row is None:
            return None

        lifecycle_ready = _has_experiment_lifecycle_tables(conn)
        exp = dict(row)
        exp["platform_label"] = PLATFORM_LABELS.get(exp["platform"], exp["platform"])
        exp["secondary_metrics"] = _safe_json_loads(exp.get("secondary_metrics_json"), [])
        exp["guardrail_metrics"] = _safe_json_loads(exp.get("guardrail_metrics_json"), [])

        asgn_rows = conn.execute(
            """
            SELECT ea.*,
                   cp.title AS publication_title,
                   cp.published_at AS publication_published_at,
                   cp.platform_item_id AS platform_item_id,
                   s.obs_window AS bound_obs_window,
                   s.captured_at AS bound_snapshot_captured_at,
                   s.views AS snap_views,
                   s.reads AS snap_reads,
                   s.completion_rate AS snap_completion_rate,
                   s.new_followers AS snap_new_followers
            FROM experiment_assignments ea
            LEFT JOIN content_publications cp ON cp.pub_id = ea.pub_id
            LEFT JOIN publication_metrics_snapshots s ON s.snapshot_id = ea.obs_snapshot_id
            WHERE ea.experiment_id = ?
            ORDER BY ea.assignment_id DESC
            """,
            (experiment_id,),
        ).fetchall()
        assignments = [dict(r) for r in asgn_rows]

        sample_counts = exp_repo.get_sample_counts(experiment_id, conn=conn)

        evaluations: List[Dict[str, Any]] = []
        conclusions: List[Dict[str, Any]] = []
        events: List[Dict[str, Any]] = []
        if lifecycle_ready:
            eval_rows = conn.execute(
                """
                SELECT * FROM experiment_evaluations
                WHERE experiment_id = ?
                ORDER BY evaluated_at DESC, evaluation_id DESC
                """,
                (experiment_id,),
            ).fetchall()
            for er in eval_rows:
                item = dict(er)
                item["is_interim"] = bool(item.get("is_interim"))
                item["statistical_summary"] = _safe_json_loads(item.get("statistical_summary_json"), {})
                evaluations.append(item)

            conc_rows = conn.execute(
                """
                SELECT * FROM experiment_conclusions
                WHERE experiment_id = ?
                ORDER BY created_at DESC, conclusion_id DESC
                """,
                (experiment_id,),
            ).fetchall()
            conclusions = [dict(cr) for cr in conc_rows]

            event_rows = conn.execute(
                """
                SELECT * FROM experiment_events
                WHERE experiment_id = ?
                ORDER BY event_id DESC
                """,
                (experiment_id,),
            ).fetchall()
            for evr in event_rows:
                item = dict(evr)
                item["payload"] = _safe_json_loads(item.get("payload_json"), {})
                events.append(item)

        elig_rows = conn.execute(
            """
            SELECT cp.pub_id,
                   cp.content_id,
                   cp.platform,
                   cp.title,
                   cp.published_at,
                   (SELECT COUNT(*)
                    FROM publication_metrics_snapshots s
                    WHERE s.pub_id = cp.pub_id) AS snapshot_count,
                   (SELECT s.snapshot_id
                    FROM publication_metrics_snapshots s
                    WHERE s.pub_id = cp.pub_id
                    ORDER BY s.captured_at DESC, s.snapshot_id DESC
                    LIMIT 1) AS latest_snapshot_id,
                   (SELECT s.obs_window
                    FROM publication_metrics_snapshots s
                    WHERE s.pub_id = cp.pub_id
                    ORDER BY s.captured_at DESC, s.snapshot_id DESC
                    LIMIT 1) AS latest_obs_window
            FROM content_publications cp
            WHERE cp.platform = ?
              AND NOT EXISTS (
                  SELECT 1 FROM experiment_assignments ea
                  WHERE ea.experiment_id = ? AND ea.pub_id = cp.pub_id
              )
            ORDER BY cp.published_at DESC, cp.pub_id DESC
            LIMIT 40
            """,
            (exp["platform"], experiment_id),
        ).fetchall()
        eligible_publications = [dict(r) for r in elig_rows]

    return {
        "experiment": exp,
        "lifecycle_ready": lifecycle_ready,
        "metric_policy": get_growth_experiment_metric_policy(),
        "sample_counts": sample_counts,
        "assignments": assignments,
        "evaluations": evaluations,
        "conclusions": conclusions,
        "events": events,
        "eligible_publications": eligible_publications,
    }


def get_growth_experiment_playbook(
    db: GrowthDB,
    *,
    platform: Optional[str] = None,
    adoption_status: Optional[str] = None,
    limit: int = 100,
) -> Dict[str, Any]:
    """Return cross-experiment playbook of applied rules, pending reviews, and conclusion history."""
    plat_filter = _normalize_platform_filter(platform)
    safe_limit = max(1, min(int(limit), 200))
    status_filter = (adoption_status or "").strip().lower() or None
    valid_statuses = ("pending_review", "approved", "applied", "rejected", "superseded")
    if status_filter and status_filter not in valid_statuses:
        raise ValueError(f"Invalid adoption_status '{adoption_status}'; allowed: {list(valid_statuses)}")

    empty_counts = {s: 0 for s in valid_statuses}
    if not db.db_path.is_file():
        return {
            "lifecycle_ready": False,
            "applied_rules": [],
            "pending_review": [],
            "approved_unapplied": [],
            "items": [],
            "status_counts": empty_counts,
        }

    with db.read_conn() as conn:
        if not _has_experiment_lifecycle_tables(conn):
            return {
                "lifecycle_ready": False,
                "applied_rules": [],
                "pending_review": [],
                "approved_unapplied": [],
                "items": [],
                "status_counts": empty_counts,
            }

        where_clauses: List[str] = []
        params: List[Any] = []
        if plat_filter:
            where_clauses.append("e.platform = ?")
            params.append(plat_filter)
        if status_filter:
            where_clauses.append("c.adoption_status = ?")
            params.append(status_filter)

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        rows = conn.execute(
            f"""
            SELECT c.*,
                   e.name AS experiment_name,
                   e.platform AS platform,
                   e.variable_name AS variable_name,
                   e.primary_metric AS primary_metric,
                   e.control_desc AS control_desc,
                   e.treatment_desc AS treatment_desc,
                   e.status AS experiment_status,
                   ev.obs_window AS obs_window,
                   ev.control_valid_n AS control_valid_n,
                   ev.treatment_valid_n AS treatment_valid_n,
                   ev.control_metric_value AS control_metric_value,
                   ev.treatment_metric_value AS treatment_metric_value,
                   ev.relative_lift AS relative_lift,
                   ev.statistical_summary_json AS statistical_summary_json,
                   ev.evaluated_at AS evaluated_at
            FROM experiment_conclusions c
            JOIN experiments e ON e.experiment_id = c.experiment_id
            LEFT JOIN experiment_evaluations ev ON ev.evaluation_id = c.evaluation_id
            {where_sql}
            ORDER BY
                CASE c.adoption_status
                    WHEN 'applied' THEN 1
                    WHEN 'approved' THEN 2
                    WHEN 'pending_review' THEN 3
                    WHEN 'rejected' THEN 4
                    ELSE 5
                END,
                COALESCE(c.applied_at, c.reviewed_at, c.created_at) DESC,
                c.conclusion_id DESC
            LIMIT ?
            """,
            (*params, safe_limit),
        ).fetchall()

        count_where = "WHERE e.platform = ?" if plat_filter else ""
        count_params = (plat_filter,) if plat_filter else ()
        count_rows = conn.execute(
            f"""
            SELECT c.adoption_status, COUNT(*) AS cnt
            FROM experiment_conclusions c
            JOIN experiments e ON e.experiment_id = c.experiment_id
            {count_where}
            GROUP BY c.adoption_status
            """,
            count_params,
        ).fetchall()

    status_counts = dict(empty_counts)
    for cr in count_rows:
        st = str(cr["adoption_status"])
        if st in status_counts:
            status_counts[st] = int(cr["cnt"] or 0)

    items: List[Dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        raw_summary = item.pop("statistical_summary_json", None)
        summary_obj = _safe_json_loads(raw_summary, {})
        item["lift_ratio"] = summary_obj.get("lift_ratio") if isinstance(summary_obj, dict) else None
        item["platform_label"] = PLATFORM_LABELS.get(item["platform"], item["platform"])
        items.append(item)

    return {
        "lifecycle_ready": True,
        "applied_rules": [i for i in items if i["adoption_status"] == "applied"],
        "pending_review": [i for i in items if i["adoption_status"] == "pending_review"],
        "approved_unapplied": [i for i in items if i["adoption_status"] == "approved"],
        "items": items,
        "status_counts": status_counts,
    }


def get_growth_calibration_summary(
    db: GrowthDB,
    *,
    repo_root: Union[str, Path],
) -> Dict[str, Any]:
    """Run clean exact-matched viral_scorer Spearman calibration audit (read-only)."""
    if not db.db_path.is_file():
        return {"db_ready": False, "platforms": []}
    report = run_clean_calibration_audit(db, Path(repo_root))
    return {
        "db_ready": True,
        "report": asdict(report),
    }
