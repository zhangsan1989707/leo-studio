#!/usr/bin/env python3
"""Standalone daily Growth OS 2.0 tick CLI (Stage 4).

Idempotently syncs dashboard snapshots, refreshes exact 5-dimension platform baselines,
ingests latest local `public/x-scan/*.md` signals, optionally generates daily dynamic
publish decisions across all 4 platforms, and optionally creates a verified online backup.

Usage:
  /opt/homebrew/bin/python3.13 scripts/growth_daily_tick.py --date 2026-12-17
  /opt/homebrew/bin/python3.13 scripts/growth_daily_tick.py --date 2026-12-17 --decisions --backup
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workbench.services.growth.db import GrowthDB  # noqa: E402
from workbench.services.growth.services.closed_loop import (  # noqa: E402
    run_daily_decisions_all_platforms,
    sync_and_refresh_growth_state,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Leo Studio 2.0 Growth OS daily sync & decision tick")
    parser.add_argument(
        "--date",
        default=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        help="Target date (YYYY-MM-DD, default: today UTC)",
    )
    parser.add_argument(
        "--db",
        default=str(REPO_ROOT / "data" / "growth.sqlite3"),
        help="Path to growth SQLite database",
    )
    parser.add_argument(
        "--decisions",
        action="store_true",
        help="Also generate dynamic publish decisions across all 4 platforms for --date",
    )
    parser.add_argument(
        "--backup",
        action="store_true",
        help="Also create a verified online SQLite backup under data/backups/",
    )
    parser.add_argument(
        "--backup-id",
        default=None,
        help="Optional explicit backup_id (used only with --backup)",
    )
    args = parser.parse_args()

    db = GrowthDB(Path(args.db))
    backup_root = REPO_ROOT / "data" / "backups"
    backup_id = args.backup_id or (
        f"daily_tick_{args.date.replace('-', '')}_{datetime.now(timezone.utc).strftime('%H%M%S')}"
        if args.backup
        else None
    )

    sync_out = sync_and_refresh_growth_state(
        db,
        repo_root=REPO_ROOT,
        as_of_date=args.date,
        backup_root=backup_root if args.backup else None,
        create_backup_id=backup_id,
    )

    decisions_out = None
    if args.decisions:
        decisions_out = run_daily_decisions_all_platforms(
            db,
            decision_date=args.date,
        )

    print(
        json.dumps(
            {
                "ok": True,
                "date": args.date,
                "sync": sync_out,
                "decisions": decisions_out,
            },
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
