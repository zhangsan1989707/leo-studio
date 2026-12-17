"""Stage 4 Controlled Write Operations & Closed-Loop Orchestration for Growth OS 2.0.

Guarantees:
- Every write executes inside `GrowthDB.write_tx()` with full validation and platform isolation.
- Immutable `decision_input_snapshots` are never mutated (enforced by SQLite triggers).
- Zero modification to existing production rendering, cover, audio, or publishing pipelines.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union

from ..constants import PLATFORM_SET
from ..db import GrowthDB
from ..repo import ExperimentRepo
from .backup_restore import GrowthBackupManager
from .market_signal_service import (
    ingest_local_x_scan_markdown,
    promote_signals_to_opportunity,
)
from .publish_decision_engine import generate_daily_publish_decision
from .sync_bridge import sync_snapshots_and_refresh_baselines

PLATFORMS_ALL = ("douyin", "wechat_channels", "wechat_mp", "toutiao")
VALID_DECISION_STATUSES = frozenset({"proposed", "approved", "rejected", "executed"})
VALID_OPPORTUNITY_STATUSES = frozenset({"candidate", "approved", "rejected", "expired"})
VALID_INTENT_TYPES = frozenset({"solve_problem", "learn_skill", "curiosity", "emotion", "decision", "other"})


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sync_and_refresh_growth_state(
    db: GrowthDB,
    *,
    repo_root: Union[str, Path],
    as_of_date: Optional[str] = None,
    x_scan_dir: Optional[Union[str, Path]] = None,
    backup_root: Optional[Union[str, Path]] = None,
    create_backup_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Idempotently sync dashboard snapshots, refresh 5-dim baselines, and ingest latest x-scan."""
    root = Path(repo_root).resolve()
    sync_res = sync_snapshots_and_refresh_baselines(db, root, as_of_date=as_of_date)

    scan_dir = Path(x_scan_dir).resolve() if x_scan_dir is not None else (root / "public" / "x-scan")
    x_scan_reports: List[Dict[str, Any]] = []
    if scan_dir.is_dir():
        md_files = sorted(scan_dir.glob("*.md"))
        # Ingest latest report (or date-matched report if specified)
        target_files = [f for f in md_files if as_of_date and f.stem == as_of_date]
        if not target_files and md_files:
            target_files = [md_files[-1]]
        for mf in target_files:
            rep = ingest_local_x_scan_markdown(db, mf)
            x_scan_reports.append(
                {
                    "file": mf.name,
                    "batch_id": rep.batch_id,
                    "total_count": rep.total_count,
                    "inserted_count": rep.inserted_count,
                    "skipped_duplicate": rep.skipped_duplicate,
                    "skipped_low_quality": rep.skipped_low_quality,
                    "failed_count": rep.failed_count,
                }
            )

    backup_info: Optional[Dict[str, Any]] = None
    if backup_root is not None and create_backup_id:
        mgr = GrowthBackupManager(backup_root)
        manifest = mgr.create_backup(db, backup_id=create_backup_id)
        backup_info = {
            "backup_id": manifest.backup_id,
            "sha256": manifest.sha256,
            "byte_size": manifest.byte_size,
            "integrity_check": manifest.integrity_check,
        }

    return {
        "as_of_date": sync_res.as_of_date,
        "migration": {
            "contents_scanned": sync_res.migration.local_assets_scanned,
            "publications_upserted": sync_res.migration.publications_upserted,
            "snapshots_inserted": sync_res.migration.metric_snapshots_inserted,
            "snapshots_skipped": sync_res.migration.metric_snapshots_skipped,
        },
        "baselines": {
            "buckets_computed": sync_res.baselines.buckets_written,
            "cold_start_buckets": sync_res.baselines.cold_start_buckets,
        },
        "x_scan": x_scan_reports,
        "backup": backup_info,
    }


def run_daily_decisions_all_platforms(
    db: GrowthDB,
    *,
    decision_date: str,
    platforms: Optional[Sequence[str]] = None,
    resource_constraints: Optional[Dict[str, Any]] = None,
    min_opportunity_score: float = 60.0,
    scale_up_opportunity_score: float = 80.0,
    archive_dir: Optional[Union[str, Path]] = None,
) -> Dict[str, Any]:
    """Generate dynamic publish decisions with immutable SHA-256 input snapshots for requested platforms."""
    target_platforms = list(platforms) if platforms else list(PLATFORMS_ALL)
    for p in target_platforms:
        if p not in PLATFORM_SET:
            raise ValueError(f"Invalid platform: {p}")

    ts_tag = datetime.now(timezone.utc).strftime("%H%M%S")
    date_compact = decision_date.replace("-", "")
    outcomes: List[Dict[str, Any]] = []
    skipped_existing = 0

    for p in target_platforms:
        with db.read_conn() as conn:
            existing = conn.execute(
                """
                SELECT decision_id, decision_date, platform, recommended_count,
                       decision_action, rationale_summary, status
                FROM daily_publish_decisions
                WHERE decision_date = ? AND platform = ?
                """,
                (decision_date, p),
            ).fetchone()
        if existing is not None:
            item = dict(existing)
            item["skipped_existing"] = True
            outcomes.append(item)
            skipped_existing += 1
            continue

        dec_id = f"dec_{date_compact}_{p}_{ts_tag}_{uuid.uuid4().hex[:4]}"
        out = generate_daily_publish_decision(
            db,
            decision_id=dec_id,
            decision_date=decision_date,
            platform=p,
            resource_constraints=resource_constraints,
            min_opportunity_score=min_opportunity_score,
            scale_up_opportunity_score=scale_up_opportunity_score,
            archive_dir=archive_dir,
        )
        item = asdict(out)
        item["skipped_existing"] = False
        outcomes.append(item)

    return {
        "decision_date": decision_date,
        "generated_count": len(outcomes) - skipped_existing,
        "skipped_existing_count": skipped_existing,
        "decisions": outcomes,
    }


def update_decision_status(
    db: GrowthDB,
    *,
    decision_id: str,
    status: str,
) -> Dict[str, Any]:
    """Human-in-the-loop sign-off on a daily publish decision (immutable snapshots remain untouched)."""
    st = status.strip().lower()
    if st not in VALID_DECISION_STATUSES:
        raise ValueError(f"Invalid decision status '{status}'; allowed: {sorted(VALID_DECISION_STATUSES)}")

    now = _utc_now_iso()
    with db.write_tx() as conn:
        row = conn.execute(
            "SELECT decision_id, status FROM daily_publish_decisions WHERE decision_id = ?",
            (decision_id,),
        ).fetchone()
        if row is None:
            raise KeyError(f"Decision not found: {decision_id}")
        conn.execute(
            "UPDATE daily_publish_decisions SET status = ?, updated_at = ? WHERE decision_id = ?",
            (st, now, decision_id),
        )
        updated = dict(
            conn.execute(
                """
                SELECT decision_id, decision_date, platform, recommended_count,
                       decision_action, rationale_summary, status, created_at, updated_at
                FROM daily_publish_decisions
                WHERE decision_id = ?
                """,
                (decision_id,),
            ).fetchone()
        )
    return updated


def promote_signal_action(
    db: GrowthDB,
    *,
    signal_ids: Sequence[str],
    title: str,
    target_platform: Optional[str] = None,
    angle_summary: Optional[str] = None,
    demand_score: float = 75.0,
    competition_score: float = 40.0,
    intent_type: str = "curiosity",
    expires_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Promote one or more market_signals into a user_need + content_opportunity."""
    clean_title = title.strip()
    if not clean_title:
        raise ValueError("title is required")
    clean_ids = [str(s).strip() for s in signal_ids if str(s).strip()]
    if not clean_ids:
        raise ValueError("At least one signal_id is required")

    plat = target_platform.strip().lower() if target_platform and target_platform.strip() else None
    if plat == "all":
        plat = None
    if plat is not None and plat not in PLATFORM_SET:
        raise ValueError(f"Invalid target_platform: {target_platform}")

    d_score = float(demand_score)
    c_score = float(competition_score)
    if not (0.0 <= d_score <= 100.0) or not (0.0 <= c_score <= 100.0):
        raise ValueError("demand_score and competition_score must be within [0, 100]")

    itype = intent_type.strip().lower() if intent_type else "curiosity"
    if itype not in VALID_INTENT_TYPES:
        itype = "other"

    # Verify signals exist before promoting
    with db.read_conn() as conn:
        placeholders = ",".join("?" for _ in clean_ids)
        found = {
            r["signal_id"]
            for r in conn.execute(
                f"SELECT signal_id FROM market_signals WHERE signal_id IN ({placeholders})",
                clean_ids,
            ).fetchall()
        }
    missing = [sid for sid in clean_ids if sid not in found]
    if missing:
        raise KeyError(f"Unknown signal_id(s): {', '.join(missing)}")

    uid = uuid.uuid4().hex[:8]
    return promote_signals_to_opportunity(
        db,
        need_id=f"need_{uid}",
        need_title=clean_title,
        intent_type=itype,
        signal_ids=clean_ids,
        opportunity_id=f"opp_{uid}",
        opportunity_title=clean_title,
        demand_score=d_score,
        competition_score=c_score,
        target_platform=plat,
        angle_summary=(angle_summary or "").strip() or None,
        status="candidate",
        expires_at=(expires_at or "").strip() or None,
    )


def update_opportunity_status(
    db: GrowthDB,
    *,
    opportunity_id: str,
    status: str,
) -> Dict[str, Any]:
    """Update status of a content_opportunity (`candidate`/`approved`/`rejected`/`expired`)."""
    st = status.strip().lower()
    if st not in VALID_OPPORTUNITY_STATUSES:
        raise ValueError(f"Invalid opportunity status '{status}'; allowed: {sorted(VALID_OPPORTUNITY_STATUSES)}")

    now = _utc_now_iso()
    with db.write_tx() as conn:
        row = conn.execute(
            "SELECT opportunity_id FROM content_opportunities WHERE opportunity_id = ?",
            (opportunity_id,),
        ).fetchone()
        if row is None:
            raise KeyError(f"Opportunity not found: {opportunity_id}")
        conn.execute(
            "UPDATE content_opportunities SET status = ?, updated_at = ? WHERE opportunity_id = ?",
            (st, now, opportunity_id),
        )
        updated = dict(
            conn.execute(
                """
                SELECT opportunity_id, title, target_platform, angle_summary,
                       demand_score, competition_score, overall_score, status, expires_at, created_at, updated_at
                FROM content_opportunities
                WHERE opportunity_id = ?
                """,
                (opportunity_id,),
            ).fetchone()
        )
    return updated


def create_controlled_experiment(
    db: GrowthDB,
    *,
    name: str,
    platform: str,
    variable_name: str,
    primary_metric: str = "views",
    hypothesis: Optional[str] = None,
    control_desc: Optional[str] = None,
    treatment_desc: Optional[str] = None,
    start_at: Optional[str] = None,
    end_at: Optional[str] = None,
    min_sample_per_arm: int = 5,
    status: str = "running",
) -> Dict[str, Any]:
    """Create a strictly platform-isolated controlled content experiment."""
    clean_name = name.strip()
    clean_var = variable_name.strip()
    plat = platform.strip().lower()
    if not clean_name:
        raise ValueError("Experiment name is required")
    if not clean_var:
        raise ValueError("variable_name is required")
    if plat not in PLATFORM_SET:
        raise ValueError(f"Invalid platform: {platform}")

    min_n = int(min_sample_per_arm)
    if min_n < 3:
        raise ValueError("min_sample_per_arm must be >= 3 to prevent underpowered conclusions")

    now_dt = datetime.now(timezone.utc)
    s_at = (start_at or "").strip() or now_dt.strftime("%Y-%m-%dT00:00:00Z")
    if (end_at or "").strip():
        e_at = end_at.strip()
    else:
        from datetime import timedelta
        e_at = (now_dt + timedelta(days=14)).strftime("%Y-%m-%dT23:59:59Z")
    if e_at < s_at:
        raise ValueError("end_at must be >= start_at")

    exp_id = f"exp_{plat}_{now_dt.strftime('%Y%m%d')}_{uuid.uuid4().hex[:6]}"
    exp_repo = ExperimentRepo(db)
    p_metric = (primary_metric or "views").strip()
    return exp_repo.create_experiment(
        experiment_id=exp_id,
        name=clean_name,
        hypothesis=(hypothesis or "").strip() or f"Test {clean_var} impact on {p_metric}",
        platform=plat,
        variable_name=clean_var,
        control_desc=(control_desc or "").strip() or "Baseline (Control)",
        treatment_desc=(treatment_desc or "").strip() or "Variant (Treatment)",
        primary_metric=p_metric,
        status=status,
        start_at=s_at,
        end_at=e_at,
        min_sample_per_arm=min_n,
    )
