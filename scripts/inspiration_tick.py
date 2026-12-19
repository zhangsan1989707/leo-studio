#!/usr/bin/env python3
"""Standalone CLI for Leo Studio Inspiration Hub I1 (read-only inbox scanner).

Database initialization is strictly explicit via `--init`.
Normal scans refuse to run against an uninitialized database (unless `--dry-run`).

Usage:
  /opt/homebrew/bin/python3.13 scripts/inspiration_tick.py --db /tmp/insp.sqlite3 --init
  /opt/homebrew/bin/python3.13 scripts/inspiration_tick.py --inbox /path/to/inbox --dry-run
  /opt/homebrew/bin/python3.13 scripts/inspiration_tick.py --inbox /path/to/inbox --db /tmp/insp.sqlite3
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workbench.services.inspiration.constants import (  # noqa: E402
    DEFAULT_DEBOUNCE_SEC,
    DEFAULT_INBOX_DIR,
    DEFAULT_INSPIRATION_DB_PATH,
    MAX_FILE_BYTES,
)
from workbench.services.inspiration.db import (  # noqa: E402
    InspirationDB,
    apply_inspiration_migrations,
)
from workbench.services.inspiration.repo.assets import InspirationAssetRepo  # noqa: E402
from workbench.services.inspiration.services.scanner import ScanInProgressError, scan_inbox  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Leo Studio Inspiration Hub I1 read-only inbox scanner")
    parser.add_argument(
        "--inbox",
        default=str(DEFAULT_INBOX_DIR),
        help="Path to read-only inbox directory",
    )
    parser.add_argument(
        "--db",
        default=str(DEFAULT_INSPIRATION_DB_PATH),
        help="Path to Inspiration Hub SQLite database (default: data/inspiration/inspiration.sqlite3)",
    )
    parser.add_argument(
        "--init",
        action="store_true",
        help="Explicitly initialize/migrate the target SQLite database before optional scan",
    )
    parser.add_argument(
        "--init-only",
        action="store_true",
        help="Explicitly initialize/migrate the target SQLite database and exit without scanning",
    )
    parser.add_argument(
        "--debounce",
        type=float,
        default=DEFAULT_DEBOUNCE_SEC,
        help="Write debounce window in seconds (default: 2.0)",
    )
    parser.add_argument(
        "--max-bytes",
        type=int,
        default=MAX_FILE_BYTES,
        help="Maximum single file size in bytes (default: 52428800 / 50MB)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect inbox files without creating or writing any database",
    )
    args = parser.parse_args()

    inbox_path = Path(args.inbox).resolve()
    db_path = Path(args.db).resolve()
    db = InspirationDB(db_path)

    if args.dry_run:
        report = scan_inbox(
            db,
            inbox_path,
            trigger_source="cli",
            debounce_sec=args.debounce,
            max_file_bytes=args.max_bytes,
            dry_run=True,
        )
        print(json.dumps({"ok": True, "dry_run": True, "scan": report.to_dict()}, ensure_ascii=False, indent=2))
        return 0

    applied = []
    if args.init or args.init_only:
        applied = apply_inspiration_migrations(db)
        if args.init_only:
            print(
                json.dumps(
                    {"ok": True, "initialized": True, "db_path": str(db_path), "migrations_applied": applied},
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0

    if not db_path.is_file():
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": "Inspiration database is not initialized. Run with --init or --init-only explicitly.",
                    "db_path": str(db_path),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2

    try:
        report = scan_inbox(
            db,
            inbox_path,
            trigger_source="cli",
            debounce_sec=args.debounce,
            max_file_bytes=args.max_bytes,
            dry_run=False,
        )
    except ScanInProgressError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 3

    overview = InspirationAssetRepo(db).get_overview()
    print(
        json.dumps(
            {
                "ok": report.status != "failed",
                "dry_run": False,
                "migrations_applied": applied,
                "scan": report.to_dict(),
                "overview": overview,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if report.status != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
