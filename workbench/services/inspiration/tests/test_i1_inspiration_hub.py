"""Comprehensive tests for Inspiration Hub I1 (schema, scanner, security, extractor, API)."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from aiohttp import web
from aiohttp.test_utils import AioHTTPTestCase
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
WORKBENCH_DIR = REPO_ROOT / "workbench"
for p in (str(REPO_ROOT), str(WORKBENCH_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from workbench.services.growth.migrations import (
    MigrationChecksumMismatchError,
    MigrationSpec,
)
from workbench.services.inspiration.constants import MAX_EXTRACT_TEXT_BYTES
from workbench.services.inspiration.db import (
    INSPIRATION_SQL_DIR,
    InspirationDB,
    apply_inspiration_migrations,
    create_inspiration_migration_runner,
)
from workbench.services.inspiration.repo.assets import InspirationAssetRepo
from workbench.services.inspiration.services.extractor import (
    detect_empty_content,
    sniff_mime_and_verify,
)
from workbench.services.inspiration.services.scanner import (
    ScanInProgressError,
    _SCAN_LOCK,
    scan_inbox,
)
from routes.inspiration import (
    INSPIRATION_DB_KEY,
    INSPIRATION_INBOX_DIR_KEY,
    setup_inspiration_routes,
)


def _age_file(path: Path, seconds_ago: float = 10.0) -> None:
    ts = time.time() - seconds_ago
    os.utime(path, (ts, ts))


def _snapshot_tree(root: Path) -> dict[str, tuple[int, int, str, str]]:
    snap: dict[str, tuple[int, int, str, str]] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and not p.is_symlink():
            st = p.stat()
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            snap[str(p.relative_to(root))] = (st.st_size, st.st_mtime_ns, oct(st.st_mode), h)
    return snap


class TestInspirationHubI1Core(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="insp_i1_test_")
        self.root = Path(self._tmp.name)
        self.inbox = self.root / "inbox"
        self.inbox.mkdir()
        self.db_path = self.root / "data" / "inspiration" / "inspiration.sqlite3"
        self.db = InspirationDB(self.db_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_01_migration_0001_only_idempotency_checksum_and_rollback(self) -> None:
        sql_files = sorted(p.name for p in INSPIRATION_SQL_DIR.glob("*.sql"))
        self.assertEqual(
            sql_files,
            [
                "0001_initial_inspiration_schema.sql",
                "0002_intelligence_runs_and_insights.sql",
                "0003_video_production_tasks.sql",
                "0004_topics.sql",
                "0005_topic_evaluations.sql",
            ],
        )

        applied = apply_inspiration_migrations(self.db)
        self.assertEqual(applied, ["0001", "0002", "0003", "0004", "0005"])
        # Re-running is idempotent
        self.assertEqual(apply_inspiration_migrations(self.db), [])

        with self.db.read_conn() as conn:
            tables = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
            }
            self.assertEqual(
                tables,
                {
                    "schema_migrations",
                    "inspiration_scan_runs",
                    "inspiration_assets",
                    "inspiration_asset_aliases",
                    "inspiration_asset_contents",
                    "inspiration_conversion_events",
                    "inspiration_analysis_runs",
                    "inspiration_insights",
                    "inspiration_topics",
                    "topic_evaluations",
                    "topic_evaluation_revisions",
                    "video_production_tasks",
                    "video_production_runs",
                },
            )

        # Checksum mismatch guard
        runner = create_inspiration_migration_runner(self.db)
        tampered = MigrationSpec(
            version="0001",
            name="initial_inspiration_schema",
            sql="SELECT 1;",
        )
        with self.assertRaises(MigrationChecksumMismatchError):
            runner._apply_single_under_migration_lock(tampered)

        # Failed atomic migration rollback
        bad = MigrationSpec(
            version="9999",
            name="bad_test",
            sql="CREATE TABLE should_rollback (id INT PRIMARY KEY); INVALID SQL SYNTAX;",
        )
        with self.assertRaises(sqlite3.OperationalError):
            runner.apply_all(extra_migrations=[bad])
        with self.db.read_conn() as conn:
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='should_rollback'"
            ).fetchone()
            self.assertIsNone(exists)

    def test_02_empty_files_and_empty_json_skeleton_no_collision(self) -> None:
        apply_inspiration_migrations(self.db)
        f1 = self.inbox / "empty_a.txt"
        f2 = self.inbox / "empty_b.txt"
        f3 = self.inbox / "skeleton.txt"
        f1.write_bytes(b"")
        f2.write_bytes(b"")
        f3.write_text('{\n  "article": "",\n  "tweet": "",\n  "links": []\n}', encoding="utf-8")
        for f in (f1, f2, f3):
            _age_file(f)

        rep = scan_inbox(self.db, self.inbox, trigger_source="test")
        self.assertEqual(rep.status, "succeeded")
        self.assertEqual(rep.skipped_empty, 3)
        self.assertEqual(rep.new_assets, 0)
        self.assertEqual(rep.error_count, 0)

        repo = InspirationAssetRepo(self.db)
        assets = repo.list_assets(ingest_status="skipped_empty")["items"]
        self.assertEqual(len(assets), 3)
        self.assertEqual({a["rel_path"] for a in assets}, {"empty_a.txt", "empty_b.txt", "skeleton.txt"})
        self.assertTrue(all(a["review_status"] == "unready" for a in assets))

        # Re-scan is idempotent
        rep2 = scan_inbox(self.db, self.inbox, trigger_source="test")
        self.assertEqual(rep2.error_count, 0)
        self.assertEqual(len(repo.list_assets()["items"]), 3)

    def test_03_nonempty_dedup_and_multi_path_aliases(self) -> None:
        apply_inspiration_migrations(self.db)
        content = "# 爆款方法论\n\n第一条：先做反差。\n"
        a = self.inbox / "note_a.md"
        b = self.inbox / "note_b.md"
        a.write_text(content, encoding="utf-8")
        b.write_text(content, encoding="utf-8")
        _age_file(a)
        _age_file(b)

        rep = scan_inbox(self.db, self.inbox, trigger_source="test")
        self.assertEqual(rep.new_assets, 1)
        self.assertEqual(rep.duplicate_files, 1)

        repo = InspirationAssetRepo(self.db)
        items = repo.list_assets()["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["alias_count"], 2)
        self.assertEqual(items[0]["present_alias_count"], 2)

        detail = repo.get_asset_detail(items[0]["asset_id"])
        assert detail is not None
        self.assertEqual(len(detail["aliases"]), 2)
        primaries = [al for al in detail["aliases"] if al["is_primary"] == 1]
        self.assertEqual(len(primaries), 1)

    def test_04_content_modification_creates_new_version_preserves_old(self) -> None:
        apply_inspiration_migrations(self.db)
        p = self.inbox / "方法论.md"
        p.write_text("# 方法论 V1\n原始内容\n", encoding="utf-8")
        _age_file(p)
        scan_inbox(self.db, self.inbox, trigger_source="test")

        repo = InspirationAssetRepo(self.db)
        v1 = repo.list_assets()["items"][0]
        v1_id = v1["asset_id"]
        v1_hash = v1["file_sha256"]

        # Simulate prior human review adoption on V1
        with self.db.write_tx() as conn:
            conn.execute(
                "UPDATE inspiration_assets SET review_status = 'adopted', reviewed_by = 'tester' WHERE asset_id = ?",
                (v1_id,),
            )

        # Modify file content -> V2
        p.write_text("# 方法论 V2\n全新升级内容，哈希必须不同。\n", encoding="utf-8")
        _age_file(p, seconds_ago=5.0)
        rep2 = scan_inbox(self.db, self.inbox, trigger_source="test")
        self.assertEqual(rep2.new_versions, 1)

        all_items = repo.list_assets()["items"]
        self.assertEqual(len(all_items), 2)
        by_id = {x["asset_id"]: x for x in all_items}
        self.assertEqual(by_id[v1_id]["file_sha256"], v1_hash)
        self.assertEqual(by_id[v1_id]["review_status"], "adopted")
        self.assertEqual(by_id[v1_id]["is_file_present"], 0)

        v2 = [x for x in all_items if x["asset_id"] != v1_id][0]
        self.assertEqual(v2["supersedes_asset_id"], v1_id)
        self.assertEqual(v2["version_num"], 2)
        # Must NOT inherit adopted review status!
        self.assertEqual(v2["review_status"], "pending_review")
        self.assertEqual(v2["is_file_present"], 1)

    def test_05_primary_missing_switches_to_alias_and_restore(self) -> None:
        apply_inspiration_migrations(self.db)
        body = "# 同内容双路径\n\n测试主路径切换。\n"
        a = self.inbox / "a_primary.md"
        b = self.inbox / "b_alias.md"
        a.write_text(body, encoding="utf-8")
        b.write_text(body, encoding="utf-8")
        _age_file(a)
        _age_file(b)
        scan_inbox(self.db, self.inbox, trigger_source="test")

        repo = InspirationAssetRepo(self.db)
        aid = repo.list_assets()["items"][0]["asset_id"]
        self.assertEqual(repo.get_asset_detail(aid)["asset"]["rel_path"], "a_primary.md")

        # Remove primary path only; alias remains
        a.unlink()
        rep = scan_inbox(self.db, self.inbox, trigger_source="test")
        self.assertEqual(rep.missing_marked, 0)
        detail = repo.get_asset_detail(aid)
        assert detail is not None
        self.assertEqual(detail["asset"]["is_file_present"], 1)
        self.assertEqual(detail["asset"]["rel_path"], "b_alias.md")
        ev_types = {e["event_type"] for e in detail["events"]}
        self.assertIn("asset_primary_switched", ev_types)

        # Remove remaining alias -> asset becomes missing
        b.unlink()
        rep2 = scan_inbox(self.db, self.inbox, trigger_source="test")
        self.assertEqual(rep2.missing_marked, 1)
        self.assertEqual(repo.get_asset_detail(aid)["asset"]["is_file_present"], 0)

        # Restore file -> asset restored
        b.write_text(body, encoding="utf-8")
        _age_file(b)
        rep3 = scan_inbox(self.db, self.inbox, trigger_source="test")
        self.assertEqual(rep3.restored_count, 1)
        self.assertEqual(repo.get_asset_detail(aid)["asset"]["is_file_present"], 1)

    def test_06_debounce_race_symlink_oversized_and_readonly(self) -> None:
        apply_inspiration_migrations(self.db)

        outside = self.root / "outside_secret.txt"
        outside.write_text("secret", encoding="utf-8")
        _age_file(outside)

        sym_file = self.inbox / "escape.txt"
        os.symlink(outside, sym_file)

        outside_dir = self.root / "outside_dir"
        outside_dir.mkdir()
        (outside_dir / "nested.md").write_text("# escaped", encoding="utf-8")
        sym_dir = self.inbox / "dir_escape"
        os.symlink(outside_dir, sym_dir)

        too_big = self.inbox / "big.txt"
        too_big.write_bytes(b"x" * 2048)
        _age_file(too_big)

        fresh = self.inbox / "writing_now.md"
        fresh.write_text("# 正在写入", encoding="utf-8")
        # keep mtime as now -> inside debounce window

        good = self.inbox / "valid.md"
        good.write_text("# 有效灵感\n\n内容完整。\n", encoding="utf-8")
        _age_file(good)

        snap_before = _snapshot_tree(self.inbox)
        rep = scan_inbox(
            self.db,
            self.inbox,
            trigger_source="test",
            debounce_sec=2.0,
            max_file_bytes=1024,
        )
        snap_after = _snapshot_tree(self.inbox)

        # Read-only invariant
        self.assertEqual(snap_before, snap_after)
        self.assertEqual(rep.new_assets, 1)
        reasons = {r["reason"].split(":")[0] for r in rep.skipped_reasons}
        self.assertIn("symlink_blocked", reasons)
        self.assertIn("exceeds_max_size", reasons)
        self.assertIn("debounce_active", reasons)

        # Simulate file mutation during read (race condition) via os.fstat
        from types import SimpleNamespace

        orig_fstat = os.fstat
        race_file = self.inbox / "race.md"
        race_payload = "# 竞争测试\n".encode("utf-8")
        race_file.write_bytes(race_payload)
        _age_file(race_file)

        race_calls = {"n": 0}

        def _race_fstat(fd):
            res = orig_fstat(fd)
            if res.st_size == len(race_payload):
                race_calls["n"] += 1
                # Call 1: fd_stat_before; Call 2: fd_stat_after (os.fdopen uses C fstat)
                if race_calls["n"] >= 2:
                    return SimpleNamespace(
                        st_mode=res.st_mode,
                        st_size=res.st_size + 10,
                        st_mtime_ns=res.st_mtime_ns + 1_000_000_000,
                        st_ino=res.st_ino,
                    )
            return res

        with mock.patch("workbench.services.inspiration.services.scanner.os.fstat", side_effect=_race_fstat):
            rep_race = scan_inbox(self.db, self.inbox, trigger_source="test", debounce_sec=0.0)
        race_reasons = [r["reason"] for r in rep_race.skipped_reasons if r["path"] == "race.md"]
        self.assertEqual(race_reasons, ["file_changed_during_read"])

        # Existing valid.md must NOT be marked missing even when race.md was skipped
        repo = InspirationAssetRepo(self.db)
        valid_item = [x for x in repo.list_assets()["items"] if x["rel_path"] == "valid.md"][0]
        self.assertEqual(valid_item["is_file_present"], 1)

    def test_07_extractors_mime_sniff_and_append_only_events(self) -> None:
        apply_inspiration_migrations(self.db)

        md = self.inbox / "doc.md"
        md.write_text("# 主标题\n\n参考 https://example.com/a\n", encoding="utf-8")
        js = self.inbox / "data.json"
        js.write_text(json.dumps({"title": "JSON标题", "items": [1, 2]}, ensure_ascii=False), encoding="utf-8")
        ht = self.inbox / "page.html"
        ht.write_text("<html><head><title>网页标题</title><script>var x=1;</script></head><body><p>正文内容</p></body></html>", encoding="utf-8")
        im = self.inbox / "shot.png"
        Image.new("RGB", (320, 240), color=(20, 30, 40)).save(im)
        fake_png = self.inbox / "fake.png"
        fake_png.write_text("not really a png", encoding="utf-8")

        for f in (md, js, ht, im, fake_png):
            _age_file(f)

        rep = scan_inbox(self.db, self.inbox, trigger_source="test")
        self.assertEqual(rep.new_assets, 5)
        self.assertEqual(rep.error_count, 0)

        repo = InspirationAssetRepo(self.db)
        items = {x["rel_path"]: x for x in repo.list_assets()["items"]}

        self.assertEqual(items["doc.md"]["title"], "主标题")
        self.assertEqual(items["data.json"]["title"], "JSON标题")
        self.assertEqual(items["page.html"]["title"], "网页标题")
        self.assertEqual(items["shot.png"]["mime_verified"], 1)
        self.assertEqual(items["shot.png"]["detected_mime"], "image/png")
        # Content mismatch caught by magic-byte verification
        self.assertEqual(items["fake.png"]["mime_verified"], 0)
        self.assertEqual(items["fake.png"]["detected_mime"], "text/plain")

        shot_detail = repo.get_asset_detail(items["shot.png"]["asset_id"])
        assert shot_detail is not None
        meta = json.loads(shot_detail["contents"][0]["metadata_json"])
        self.assertEqual(meta["width"], 320)
        self.assertEqual(meta["height"], 240)

        # Append-only trigger enforcement
        with self.db.write_tx() as conn:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("UPDATE inspiration_conversion_events SET actor = 'tamper'")
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("DELETE FROM inspiration_conversion_events")

        # Unit check MIME/empty helpers
        mime, ok = sniff_mime_and_verify("png", b"\x89PNG\r\n\x1a\nxxxx")
        self.assertEqual((mime, ok), ("image/png", True))
        empty, reason = detect_empty_content(file_size_bytes=0, file_ext="txt", sample_bytes=b"")
        self.assertEqual((empty, reason), (True, "zero_byte"))

    def test_08_repeated_scan_idempotency(self) -> None:
        apply_inspiration_migrations(self.db)
        p = self.inbox / "stable.md"
        p.write_text("# 幂等测试\n内容不变\n", encoding="utf-8")
        _age_file(p)

        r1 = scan_inbox(self.db, self.inbox, trigger_source="test")
        r2 = scan_inbox(self.db, self.inbox, trigger_source="test")
        self.assertEqual((r1.new_assets, r2.new_assets, r2.new_versions, r2.duplicate_files), (1, 0, 0, 0))

    def test_09_multistep_version_chain_fork_and_revert(self) -> None:
        apply_inspiration_migrations(self.db)
        p = self.inbox / "evolve.md"
        p.write_text("# Evolve V1\nfirst\n", encoding="utf-8")
        _age_file(p, seconds_ago=30.0)
        scan_inbox(self.db, self.inbox, trigger_source="test")

        repo = InspirationAssetRepo(self.db)
        v1 = repo.list_assets()["items"][0]
        v1_id = v1["asset_id"]

        # V1 -> V2
        p.write_text("# Evolve V2\nsecond\n", encoding="utf-8")
        _age_file(p, seconds_ago=20.0)
        scan_inbox(self.db, self.inbox, trigger_source="test")
        v2 = [x for x in repo.list_assets()["items"] if x["asset_id"] != v1_id][0]
        self.assertEqual(v2["supersedes_asset_id"], v1_id)
        self.assertEqual(v2["source_alias_rel_path"], "evolve.md")
        self.assertEqual(v2["version_num"], 2)

        # V2 -> V3
        p.write_text("# Evolve V3\nthird\n", encoding="utf-8")
        _age_file(p, seconds_ago=10.0)
        scan_inbox(self.db, self.inbox, trigger_source="test")
        v3 = [x for x in repo.list_assets()["items"] if x["asset_id"] not in (v1_id, v2["asset_id"])][0]
        self.assertEqual(v3["supersedes_asset_id"], v2["asset_id"])
        self.assertEqual(v3["source_alias_rel_path"], "evolve.md")
        self.assertEqual(v3["version_num"], 3)

        # Historical content revert back to V1 SHA-256 -> re-links V1, NO 4th asset row!
        p.write_text("# Evolve V1\nfirst\n", encoding="utf-8")
        _age_file(p, seconds_ago=5.0)
        rep_rev = scan_inbox(self.db, self.inbox, trigger_source="test")
        self.assertEqual(rep_rev.duplicate_files, 1)
        self.assertEqual(len(repo.list_assets()["items"]), 3)
        v1_det = repo.get_asset_detail(v1_id)
        assert v1_det is not None
        self.assertEqual(v1_det["asset"]["is_file_present"], 1)
        rev_events = [e for e in v1_det["events"] if e["event_type"] == "asset_duplicate_linked"]
        self.assertTrue(any(json.loads(e["payload_json"]).get("reverted_to_existing") is True for e in rev_events))

        # Dual-alias forked version test (clean new pair)
        a = self.inbox / "fork_a.md"
        b = self.inbox / "fork_b.md"
        base_txt = "# Fork Base\nshared\n"
        a.write_text(base_txt, encoding="utf-8")
        b.write_text(base_txt, encoding="utf-8")
        _age_file(a, seconds_ago=30.0)
        _age_file(b, seconds_ago=30.0)
        scan_inbox(self.db, self.inbox, trigger_source="test")
        base_asset = [x for x in repo.list_assets()["items"] if x["rel_path"] in ("fork_a.md", "fork_b.md")][0]

        a.write_text("# Fork A New\nunique a\n", encoding="utf-8")
        b.write_text("# Fork B New\nunique b\n", encoding="utf-8")
        _age_file(a, seconds_ago=10.0)
        _age_file(b, seconds_ago=10.0)
        scan_inbox(self.db, self.inbox, trigger_source="test")

        fork_items = [x for x in repo.list_assets()["items"] if x["supersedes_asset_id"] == base_asset["asset_id"]]
        self.assertEqual(len(fork_items), 2)
        by_rel = {x["source_alias_rel_path"]: x for x in fork_items}
        self.assertEqual(by_rel["fork_a.md"]["version_num"], 2)  # fork_a originated base_asset (v1) -> v2
        self.assertEqual(by_rel["fork_b.md"]["version_num"], 1)  # fork_b started its own path lineage (v1)
        self.assertNotEqual(by_rel["fork_a.md"]["asset_id"], by_rel["fork_b.md"]["asset_id"])
        self.assertEqual(by_rel["fork_a.md"]["supersedes_asset_id"], base_asset["asset_id"])
        self.assertEqual(by_rel["fork_b.md"]["supersedes_asset_id"], base_asset["asset_id"])

    def test_10_single_flight_and_lock_release_on_failure(self) -> None:
        apply_inspiration_migrations(self.db)
        # Hold lock manually -> concurrent scan raises ScanInProgressError
        self.assertTrue(_SCAN_LOCK.acquire(blocking=False))
        try:
            with self.assertRaises(ScanInProgressError):
                scan_inbox(self.db, self.inbox, trigger_source="test")
        finally:
            _SCAN_LOCK.release()

        # Failure inside scan (missing inbox dir) MUST release lock so next scan succeeds
        with self.assertRaises(FileNotFoundError):
            scan_inbox(self.db, self.root / "does_not_exist", trigger_source="test")
        rep = scan_inbox(self.db, self.inbox, trigger_source="test")
        self.assertEqual(rep.status, "succeeded")

    def test_11_o_nofollow_symlink_swap_fail_closed_and_truncation(self) -> None:
        apply_inspiration_migrations(self.db)
        import errno

        target_file = self.inbox / "swap_me.md"
        target_file.write_text("# 正常文件\n", encoding="utf-8")
        _age_file(target_file)

        # Simulate O_NOFOLLOW rejecting a symlink swap with ELOOP only on swap_me.md
        orig_open = os.open

        def _selective_eloop(path, flags, *args, **kwargs):
            if str(path).endswith("swap_me.md"):
                raise OSError(errno.ELOOP, "Too many levels of symbolic links")
            return orig_open(path, flags, *args, **kwargs)

        with mock.patch("workbench.services.inspiration.services.scanner.os.open", side_effect=_selective_eloop):
            rep_sym = scan_inbox(self.db, self.inbox, trigger_source="test")
        sym_reasons = [r["reason"] for r in rep_sym.skipped_reasons if r["path"] == "swap_me.md"]
        self.assertEqual(sym_reasons, ["symlink_blocked"])

        # Fail-closed when platform lacks O_NOFOLLOW
        with mock.patch("workbench.services.inspiration.services.scanner.os.O_NOFOLLOW", 0, create=True):
            with self.assertRaises(RuntimeError):
                scan_inbox(self.db, self.inbox, trigger_source="test")

        # Long text truncation marker (> MAX_EXTRACT_TEXT_BYTES)
        big_md = self.inbox / "huge.md"
        big_md.write_bytes(b"# Big MD\n" + (b"A" * (MAX_EXTRACT_TEXT_BYTES + 1024)))
        _age_file(big_md)

        # Hidden file in subdirectory keeps full relative path in skipped_reasons
        sub = self.inbox / "sub"
        sub.mkdir()
        (sub / ".hidden_note.md").write_text("hidden", encoding="utf-8")

        rep_big = scan_inbox(self.db, self.inbox, trigger_source="test")
        self.assertEqual(rep_big.new_assets, 2)
        hidden_paths = [r["path"] for r in rep_big.skipped_reasons if r["reason"] == "hidden_or_system"]
        self.assertIn("sub/.hidden_note.md", hidden_paths)

        repo = InspirationAssetRepo(self.db)
        huge_item = [x for x in repo.list_assets()["items"] if x["rel_path"] == "huge.md"][0]
        detail = repo.get_asset_detail(huge_item["asset_id"])
        assert detail is not None
        meta = json.loads(detail["contents"][0]["metadata_json"])
        self.assertTrue(meta["truncated"])
        self.assertEqual(meta["extracted_bytes"], MAX_EXTRACT_TEXT_BYTES)


class TestInspirationHubI1API(AioHTTPTestCase):
    async def get_application(self) -> web.Application:
        self._tmp = tempfile.TemporaryDirectory(prefix="insp_i1_api_")
        self.root = Path(self._tmp.name)
        self.inbox = self.root / "inbox"
        self.inbox.mkdir()
        (self.inbox / "hello.md").write_text("# API 测试标题\n你好世界\n", encoding="utf-8")
        _age_file(self.inbox / "hello.md")
        self.db_path = self.root / "data" / "inspiration" / "inspiration.sqlite3"
        self.db = InspirationDB(self.db_path)

        app = web.Application()
        app[INSPIRATION_DB_KEY] = self.db
        app[INSPIRATION_INBOX_DIR_KEY] = self.inbox
        setup_inspiration_routes(app)
        return app

    async def tearDownAsync(self) -> None:
        await super().tearDownAsync()
        self._tmp.cleanup()

    async def test_api_flow_and_uninitialized_safety(self) -> None:
        # GET before init must NOT create SQLite file
        r_ov0 = await self.client.get("/api/inspiration/overview")
        self.assertEqual(r_ov0.status, 200)
        d0 = await r_ov0.json()
        self.assertFalse(d0["initialized"])
        self.assertFalse(self.db_path.exists())

        # POST scan before explicit init MUST return 409 and NOT create DB file
        r_scan_uninit = await self.client.post("/api/inspiration/scan", json={"debounce_sec": 0})
        self.assertEqual(r_scan_uninit.status, 409)
        self.assertFalse(self.db_path.exists())

        # Explicit initialization (same operation CLI --init performs)
        apply_inspiration_migrations(self.db)

        # Trigger scan (must NOT leak root_dir absolute host path)
        r_scan = await self.client.post("/api/inspiration/scan", json={"debounce_sec": 0})
        self.assertEqual(r_scan.status, 200)
        scan_data = await r_scan.json()
        self.assertTrue(scan_data["ok"])
        self.assertEqual(scan_data["scan"]["new_assets"], 1)
        self.assertNotIn("root_dir", scan_data["scan"])
        self.assertNotIn(str(self.inbox), json.dumps(scan_data, ensure_ascii=False))

        # Concurrent scan single-flight returns 409
        self.assertTrue(_SCAN_LOCK.acquire(blocking=False))
        try:
            r_busy = await self.client.post("/api/inspiration/scan", json={"debounce_sec": 0})
            self.assertEqual(r_busy.status, 409)
        finally:
            _SCAN_LOCK.release()

        # List & overview
        r_list = await self.client.get("/api/inspiration/assets?ingest_status=extracted")
        self.assertEqual(r_list.status, 200)
        listing = await r_list.json()
        self.assertEqual(listing["total"], 1)
        aid = listing["items"][0]["asset_id"]

        # Detail
        r_det = await self.client.get(f"/api/inspiration/assets/{aid}")
        self.assertEqual(r_det.status, 200)
        det = await r_det.json()
        self.assertEqual(det["asset"]["title"], "API 测试标题")

        # Raw preview ok (streamed via dir_fd + O_NOFOLLOW with nosniff header)
        r_raw = await self.client.get(f"/api/inspiration/assets/{aid}/raw")
        self.assertEqual(r_raw.status, 200)
        self.assertEqual(r_raw.headers.get("X-Content-Type-Options"), "nosniff")
        raw_text = await r_raw.text()
        self.assertIn("你好世界", raw_text)

        # Simulate TOCTOU ELOOP during dir_fd/O_NOFOLLOW open -> 403
        import errno as _errno
        with mock.patch("routes.inspiration.os.open", side_effect=OSError(_errno.ELOOP, "Symlink loop")):
            r_eloop = await self.client.get(f"/api/inspiration/assets/{aid}/raw")
            self.assertEqual(r_eloop.status, 403)

        # Fail-closed when O_NOFOLLOW is unavailable -> 500
        with mock.patch("routes.inspiration.os.O_NOFOLLOW", 0, create=True):
            r_noflag = await self.client.get(f"/api/inspiration/assets/{aid}/raw")
            self.assertEqual(r_noflag.status, 500)

        # Ancestor directory symlink inside inbox pointing to another dir inside inbox -> 403
        real_sub = self.inbox / "real_sub"
        real_sub.mkdir()
        (real_sub / "inner.md").write_text("inner", encoding="utf-8")
        sym_parent = self.inbox / "sym_parent"
        os.symlink(real_sub, sym_parent)
        with self.db.write_tx() as conn:
            conn.execute("UPDATE inspiration_assets SET rel_path = 'sym_parent/inner.md' WHERE asset_id = ?", (aid,))
        r_sym_parent = await self.client.get(f"/api/inspiration/assets/{aid}/raw")
        self.assertEqual(r_sym_parent.status, 403)

        # Path traversal blocked via DB tamper simulation
        with self.db.write_tx() as conn:
            conn.execute("UPDATE inspiration_assets SET rel_path = '../secret.txt' WHERE asset_id = ?", (aid,))
        r_bad = await self.client.get(f"/api/inspiration/assets/{aid}/raw")
        self.assertEqual(r_bad.status, 403)

        # Scan runs endpoint (must redact root_dir)
        r_runs = await self.client.get("/api/inspiration/scan-runs")
        self.assertEqual(r_runs.status, 200)
        runs = await r_runs.json()
        self.assertEqual(len(runs["items"]), 1)
        self.assertNotIn("root_dir", runs["items"][0])


if __name__ == "__main__":
    unittest.main()
