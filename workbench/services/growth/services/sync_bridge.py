"""Idempotent incremental snapshot sync bridge into Growth Data Warehouse (S1.4).

Provides a clean, non-invasive entrypoint to ingest new daily snapshots from
`out/analytics/snapshots/` into `data/growth.sqlite3` and refresh exact 5-dimension
`platform_baselines`, without modifying any existing browser sync or publishing scripts.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from ..db import GrowthDB
from .baseline_calculator import BaselineComputationReport, compute_platform_baselines
from .historical_migration import HistoricalMigrationReport, migrate_historical_data


@dataclass
class IncrementalSyncResult:
    as_of_date: str
    migration: HistoricalMigrationReport
    baselines: BaselineComputationReport


def sync_snapshots_and_refresh_baselines(
    db: GrowthDB,
    repo_root: Path,
    *,
    snapshots_dir: Optional[Path] = None,
    as_of_date: Optional[str] = None,
) -> IncrementalSyncResult:
    """Idempotently ingest any new snapshot records and refresh 5-dim platform baselines."""
    root = Path(repo_root).resolve()
    sdir = Path(snapshots_dir).resolve() if snapshots_dir is not None else (root / "out" / "analytics" / "snapshots")

    mig_report = migrate_historical_data(db, root, snapshots_dir=sdir)

    if as_of_date is None:
        snap_files = sorted(sdir.glob("*.json")) if sdir.exists() else []
        if snap_files:
            resolved_date = snap_files[-1].stem
        else:
            from datetime import datetime, timezone
            resolved_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    else:
        resolved_date = as_of_date

    bl_report = compute_platform_baselines(db, as_of_date=resolved_date)
    return IncrementalSyncResult(
        as_of_date=resolved_date,
        migration=mig_report,
        baselines=bl_report,
    )
