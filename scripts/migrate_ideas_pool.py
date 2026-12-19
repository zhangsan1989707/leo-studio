#!/usr/bin/env python3
"""旧版 IdeasPool（episodes/IDEAS.md + workspace_meta.json customIdeas）安全归档迁移脚本。

支持三种模式：
  python scripts/migrate_ideas_pool.py --dry-run   # 仅预演，不写入数据库
  python scripts/migrate_ideas_pool.py --apply     # 正式执行（幂等，可安全重复运行）
  python scripts/migrate_ideas_pool.py --verify    # 核验迁移结果与数据库完整性

原则：
- 保留旧版四维评分（legacy_score_card_json），绝不伪造六维评分（ai_score / final_score 保持 NULL）。
- 不删除、不修改 episodes/IDEAS.md 与 episodes/workspace_meta.json。
- 不触碰 data/growth.sqlite3 或现有 inspiration_topics。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
WORKBENCH_DIR = ROOT_DIR / "workbench"
if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))

from services.episodes import _parse_ideas, list_all_episodes  # noqa: E402
from services.storage import load_workspace_meta  # noqa: E402
from workbench.services.inspiration.db import (  # noqa: E402
    InspirationDB,
    apply_inspiration_migrations,
)
from workbench.services.inspiration.repo.evaluations import TopicEvaluationRepo  # noqa: E402


def _collect_legacy_items() -> List[Dict[str, Any]]:
    ws_meta = load_workspace_meta()
    episodes = list_all_episodes(ws_meta)
    existing_slugs = {str(ep.get("slug") or "") for ep in episodes}
    ideas = _parse_ideas(existing_slugs, ws_meta)

    records: List[Dict[str, Any]] = []
    for idx, idea in enumerate(ideas, start=1):
        source = str(idea.get("source") or "ideas_md").strip()
        raw_id = str(idea.get("id") or "").strip()
        title = str(idea.get("title") or "").strip()
        if not title:
            continue
        if raw_id:
            source_id = f"{source}:{raw_id}"
        else:
            digest = hashlib.sha256(f"{source}|{title}|{idx}".encode("utf-8")).hexdigest()[:12]
            source_id = f"{source}:{digest}"

        summary_parts = [
            str(idea.get("topic") or "").strip(),
            f"核心逻辑：{idea['logic']}" if str(idea.get("logic") or "").strip() else "",
            f"数字锚点：{idea['numbers']}" if str(idea.get("numbers") or "").strip() else "",
            f"原状态：{idea.get('status') or 'todo'} | 原优先级：{idea.get('priority') or '-'}",
        ]
        summary = " | ".join(p for p in summary_parts if p)

        records.append(
            {
                "source_type": "legacy_ideas_md",
                "source_id": source_id,
                "title": title,
                "summary": summary,
                "source_platform": "IDEAS.md" if source != "custom" else "workspace_meta.customIdeas",
                "content_track": str(idea.get("mainType") or "general").strip() or "general",
                "target_platform": "wechat_channels",
                "legacy_score_card": idea.get("scoreCard") or {},
                "raw_source": source,
                "priority": str(idea.get("priority") or ""),
                "status": str(idea.get("status") or ""),
            }
        )
    return records


def run_dry_run(db: InspirationDB) -> Dict[str, Any]:
    items = _collect_legacy_items()
    existing_ids = set()
    table_exists = False
    with db.read_conn() as conn:
        table_exists = (
            conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='topic_evaluations'"
            ).fetchone()
            is not None
        )
        if table_exists:
            existing_ids = {
                str(r["source_id"])
                for r in conn.execute(
                    "SELECT source_id FROM topic_evaluations WHERE source_type = 'legacy_ideas_md'"
                ).fetchall()
            }

    would_create = [it for it in items if it["source_id"] not in existing_ids]
    would_skip = [it for it in items if it["source_id"] in existing_ids]
    return {
        "mode": "dry-run",
        "table_exists": table_exists,
        "total_legacy_items": len(items),
        "from_ideas_md": sum(1 for it in items if it["raw_source"] != "custom"),
        "from_custom_ideas": sum(1 for it in items if it["raw_source"] == "custom"),
        "would_create": len(would_create),
        "would_skip_existing": len(would_skip),
        "sample_titles": [it["title"] for it in would_create[:5]],
    }


def run_apply(db: InspirationDB) -> Dict[str, Any]:
    applied = apply_inspiration_migrations(db)
    items = _collect_legacy_items()
    repo = TopicEvaluationRepo(db)

    created = 0
    skipped = 0
    for it in items:
        res = repo.archive_legacy_item(
            source_type=it["source_type"],
            source_id=it["source_id"],
            title=it["title"],
            summary=it["summary"],
            source_platform=it["source_platform"],
            legacy_score_card=it["legacy_score_card"],
            target_platform=it["target_platform"],
            content_track=it["content_track"],
        )
        if res["created"]:
            created += 1
        else:
            skipped += 1

    return {
        "mode": "apply",
        "migrations_applied": applied,
        "total_legacy_items": len(items),
        "created": created,
        "skipped_existing": skipped,
    }


def run_verify(db: InspirationDB) -> Dict[str, Any]:
    items = _collect_legacy_items()
    expected_ids = {it["source_id"] for it in items}
    errors: List[str] = []

    with db.read_conn() as conn:
        integrity = [tuple(r) for r in conn.execute("PRAGMA integrity_check").fetchall()]
        if integrity != [("ok",)]:
            errors.append(f"PRAGMA integrity_check failed: {integrity}")

        rows = conn.execute(
            """
            SELECT evaluation_id, source_id, title, score_version, evaluation_status,
                   ai_score, final_score, legacy_score_card_json
            FROM topic_evaluations
            WHERE source_type = 'legacy_ideas_md'
            """
        ).fetchall()

        rev_count = int(
            conn.execute(
                "SELECT COUNT(*) FROM topic_evaluation_revisions WHERE revision_type = 'legacy_archive'"
            ).fetchone()[0]
        )

    found_ids = {str(r["source_id"]) for r in rows}
    missing = sorted(expected_ids - found_ids)
    if missing:
        errors.append(f"缺少 {len(missing)} 条历史选题：{missing[:5]}")

    fake_6dim = [
        str(r["source_id"])
        for r in rows
        if r["ai_score"] is not None or r["final_score"] is not None
    ]
    if fake_6dim:
        errors.append(f"检测到历史归档被伪造六维分数：{fake_6dim[:5]}")

    bad_version = [
        str(r["source_id"])
        for r in rows
        if str(r["score_version"]) != "legacy_v1_4dim"
    ]
    if bad_version:
        errors.append(f"score_version 不为 legacy_v1_4dim：{bad_version[:5]}")

    missing_legacy_card = []
    for r in rows:
        try:
            card = json.loads(str(r["legacy_score_card_json"] or "{}"))
            if not isinstance(card, dict) or "total" not in card:
                missing_legacy_card.append(str(r["source_id"]))
        except Exception:
            missing_legacy_card.append(str(r["source_id"]))
    if missing_legacy_card:
        errors.append(f"缺失原始四维 scoreCard：{missing_legacy_card[:5]}")

    return {
        "mode": "verify",
        "ok": len(errors) == 0,
        "expected_count": len(expected_ids),
        "archived_count": len(rows),
        "legacy_archive_revisions": rev_count,
        "integrity_check": integrity,
        "errors": errors,
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="旧版 IdeasPool 历史选题归档迁移脚本")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="仅预演，不写入数据库")
    group.add_argument("--apply", action="store_true", help="正式执行归档迁移（幂等）")
    group.add_argument("--verify", action="store_true", help="核验归档结果与数据库完整性")
    parser.add_argument("--db-path", type=str, default=None, help="可选：指定 inspiration.sqlite3 路径")
    args = parser.parse_args(argv)

    db = InspirationDB(Path(args.db_path)) if args.db_path else InspirationDB()

    if args.dry_run:
        res = run_dry_run(db)
    elif args.apply:
        res = run_apply(db)
    else:
        res = run_verify(db)

    print(json.dumps(res, ensure_ascii=False, indent=2))
    if args.verify and not res.get("ok"):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
