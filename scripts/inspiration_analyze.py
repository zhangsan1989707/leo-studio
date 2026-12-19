#!/usr/bin/env python3
"""Standalone CLI for Leo Studio Inspiration Hub I2.

Default workflow (zero paid API required):
  1. Export pending assets as a task pack for Gemini Desktop/Web, Claude, Antigravity, etc.:
     /opt/homebrew/bin/python3.13 scripts/inspiration_analyze.py --db /tmp/insp.sqlite3 --export-prompt-pack /tmp/pack.md
  2. Import external agent JSON results (idempotent, partial success, raw JSON retained):
     /opt/homebrew/bin/python3.13 scripts/inspiration_analyze.py --db /tmp/insp.sqlite3 --import-json /tmp/results.json --export-md /tmp/report.md

Optional direct API / offline mock modes are also supported via `--provider gemini|mock`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workbench.services.inspiration.constants import DEFAULT_INSPIRATION_DB_PATH  # noqa: E402
from workbench.services.inspiration.db import (  # noqa: E402
    InspirationDB,
    apply_inspiration_migrations,
)
from workbench.services.inspiration.services.intelligence import (  # noqa: E402
    GeminiAnalyzer,
    MockRuleAnalyzer,
    analyze_asset,
    analyze_pending,
    export_batch_markdown_report,
    export_prompt_pack,
    import_external_analyses,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Leo Studio Inspiration Hub I2 analyzer & external-agent handoff CLI")
    parser.add_argument("--db", default=str(DEFAULT_INSPIRATION_DB_PATH), help="Path to Inspiration SQLite DB")
    parser.add_argument("--export-prompt-pack", default=None, help="Export pending assets into a Markdown prompt pack")
    parser.add_argument("--import-json", default=None, help="Validate and import external-agent analysis JSON file")
    parser.add_argument("--batch-id", default=None, help="Optional batch/pack ID override")
    parser.add_argument("--include-analyzed", action="store_true", help="Include already-analyzed assets in prompt pack")
    parser.add_argument("--provider", choices=("gemini", "mock"), default="gemini", help="Direct provider mode")
    parser.add_argument("--tier", choices=("flash", "pro"), default="flash", help="Gemini model tier")
    parser.add_argument("--model", default=None, help="Model name label (for --import-json or --provider gemini)")
    parser.add_argument("--asset-id", default=None, help="Analyze a single asset_id")
    parser.add_argument("--limit", type=int, default=20, help="Max assets to target")
    parser.add_argument("--force", action="store_true", help="Re-analyze / force re-import duplicates")
    parser.add_argument("--apply-migrations", action="store_true", help="Apply pending Inspiration Hub migrations first")
    parser.add_argument("--export-md", default=None, help="Write Markdown review report to path")
    args = parser.parse_args()

    db_path = Path(args.db).resolve()
    if not db_path.is_file():
        print(json.dumps({"ok": False, "error": "Inspiration database does not exist."}, ensure_ascii=False))
        return 2

    db = InspirationDB(db_path)
    if args.apply_migrations:
        apply_inspiration_migrations(db)

    # Mode 1: Export external-agent prompt pack
    if args.export_prompt_pack:
        pack = export_prompt_pack(
            db,
            limit=args.limit,
            include_analyzed=args.include_analyzed,
            pack_id=args.batch_id,
        )
        out_path = Path(args.export_prompt_pack).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(pack["markdown"], encoding="utf-8")
        print(
            json.dumps(
                {
                    "ok": True,
                    "mode": "export_prompt_pack",
                    "batch_id": pack["batch_id"],
                    "count": pack["count"],
                    "output_path": str(out_path),
                    "rel_paths": pack["rel_paths"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    # Mode 2: Import external-agent JSON results
    if args.import_json:
        json_path = Path(args.import_json).resolve()
        if not json_path.is_file():
            print(json.dumps({"ok": False, "error": f"JSON file not found: {json_path}"}, ensure_ascii=False))
            return 2
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        res = import_external_analyses(
            db,
            payload,
            batch_id=args.batch_id,
            default_model_name=args.model or "external-agent",
            force_rerun=args.force,
        )
        out = {"ok": res["status"] != "failed", "mode": "import_json", "import": res}
        if args.export_md:
            md_path = Path(args.export_md).resolve()
            md_path.parent.mkdir(parents=True, exist_ok=True)
            md_path.write_text(export_batch_markdown_report(db), encoding="utf-8")
            out["export_md"] = str(md_path)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if out["ok"] else 1

    # Mode 3: Direct provider (gemini API / offline mock)
    provider = (
        MockRuleAnalyzer()
        if args.provider == "mock"
        else GeminiAnalyzer(tier=args.tier, model_name=args.model)
    )
    if args.asset_id:
        res = analyze_asset(db, args.asset_id, provider=provider, force_rerun=args.force)
        out = {"ok": True, "result": res}
    else:
        res = analyze_pending(db, provider=provider, limit=args.limit, force_rerun=args.force)
        out = {"ok": res["failed"] == 0, "batch": res}

    if args.export_md:
        md_path = Path(args.export_md).resolve()
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(export_batch_markdown_report(db), encoding="utf-8")
        out["export_md"] = str(md_path)

    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
