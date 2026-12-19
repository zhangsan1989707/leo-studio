"""S1.4.1 Video Production MVP unit and API tests."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import AioHTTPTestCase

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
WORKBENCH_DIR = REPO_ROOT / "workbench"
for p in (str(REPO_ROOT), str(WORKBENCH_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from workbench.services.inspiration.db import InspirationDB, apply_inspiration_migrations
from workbench.services.video_production import (
    archive_existing_output,
    create_video_task,
    get_video_task_detail,
    list_video_tasks,
    update_content_quality,
    update_publishing_status,
)
from routes.video_production import (
    VIDEO_TASKS_DB_KEY,
    VIDEO_TASKS_ROOT_KEY,
    setup_video_production_routes,
)


def _make_tiny_valid_mp4(path: Path) -> None:
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-f", "lavfi", "-i", "color=c=black:s=360x480:d=6:r=15",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
            "-shortest", "-c:v", "libx264", "-c:a", "aac",
            str(path),
        ],
        check=True,
        timeout=20,
    )


class TestS141VideoProductionCore(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="vpt_s141_")
        self.root = Path(self._tmp.name)
        self.db_path = self.root / "data" / "inspiration" / "inspiration.sqlite3"
        self.db = InspirationDB(self.db_path)
        apply_inspiration_migrations(self.db)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_01_create_archive_versioned_delivery_and_status_separation(self) -> None:
        slug = "demo-video"
        src_out = self.root / "out" / slug
        src_out.mkdir(parents=True)
        _make_tiny_valid_mp4(src_out / f"{slug}.mp4")
        (src_out / "cover_shipinhao_3x4.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
        (src_out / "push.txt").write_text("demo copy", encoding="utf-8")
        (src_out / "timeline_v3.json").write_text("{}", encoding="utf-8")
        (src_out / "qc_grid_3x3.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")

        task = create_video_task(
            self.db,
            slug=slug,
            title="Demo Video",
            engine_type="cinematic_v3",
            target_platform="wechat_channels",
            source_type="inspiration_asset",
            source_ref_id="ins_demo123",
            source_article_slug="demo-article",
            repo_root=self.root,
        )
        tid = task["task_id"]

        # First archive -> run_0001 passed
        r1 = archive_existing_output(self.db, tid, repo_root=self.root, src_out_dir=src_out)
        self.assertEqual(r1["qc"]["status"], "passed")
        self.assertTrue((self.root / r1["delivery_dir"] / "qc_report.json").is_file())
        self.assertTrue((self.root / r1["delivery_dir"] / "delivery_manifest.json").is_file())

        # Remove cover and re-archive -> run_0002 has failed QC while run_0001 stays intact!
        (src_out / "cover_shipinhao_3x4.png").unlink()
        r2 = archive_existing_output(self.db, tid, repo_root=self.root, src_out_dir=src_out)
        self.assertEqual(r2["qc"]["status"], "failed")
        self.assertEqual(r2["attempt_num"], 2)
        self.assertTrue((self.root / r1["delivery_dir"] / "cover_shipinhao_3x4.png").is_file())

        # Content quality update does NOT change production_status
        updated = update_content_quality(self.db, tid, status="needs_optimization", notes="前3秒待加强")
        self.assertEqual(updated["production_status"], "completed")
        self.assertEqual(updated["content_quality_status"], "needs_optimization")

        pub = update_publishing_status(self.db, tid, status="scheduled")
        self.assertEqual(pub["publishing_status"], "scheduled")

        detail = get_video_task_detail(self.db, tid)
        assert detail is not None
        self.assertEqual(len(detail["runs"]), 2)
        self.assertEqual(list_video_tasks(self.db)["summary"]["needs_optimization"], 1)


class TestS141VideoProductionAPI(AioHTTPTestCase):
    async def get_application(self) -> web.Application:
        self._tmp = tempfile.TemporaryDirectory(prefix="vpt_api_")
        self.root = Path(self._tmp.name)
        self.db_path = self.root / "data" / "inspiration" / "inspiration.sqlite3"
        self.db = InspirationDB(self.db_path)
        apply_inspiration_migrations(self.db)

        app = web.Application()
        app[VIDEO_TASKS_DB_KEY] = self.db
        app[VIDEO_TASKS_ROOT_KEY] = self.root
        setup_video_production_routes(app)
        return app

    async def tearDownAsync(self) -> None:
        await super().tearDownAsync()
        self._tmp.cleanup()

    async def test_api_crud_qc_and_traversal_guard(self) -> None:
        src_out = self.root / "out" / "api-demo"
        src_out.mkdir(parents=True)
        _make_tiny_valid_mp4(src_out / "api-demo.mp4")
        (src_out / "cover.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
        (src_out / "push.txt").write_text("copy", encoding="utf-8")

        r_create = await self.client.post(
            "/api/video-tasks",
            json={
                "slug": "api-demo",
                "title": "API Demo",
                "source_type": "article",
                "source_ref_id": "api-demo",
            },
        )
        self.assertEqual(r_create.status, 201)
        tid = (await r_create.json())["task"]["task_id"]

        r_qc = await self.client.post(f"/api/video-tasks/{tid}/qc")
        self.assertEqual(r_qc.status, 200)
        run_id = (await r_qc.json())["run_id"]

        r_q = await self.client.put(
            f"/api/video-tasks/{tid}/quality",
            json={"status": "needs_optimization", "notes": "MVP 验证样本"},
        )
        self.assertEqual(r_q.status, 200)

        r_det = await self.client.get(f"/api/video-tasks/{tid}")
        self.assertEqual(r_det.status, 200)
        det = await r_det.json()
        self.assertEqual(det["task"]["production_status"], "completed")
        self.assertEqual(det["task"]["content_quality_status"], "needs_optimization")

        r_art = await self.client.get(f"/api/video-tasks/{tid}/runs/{run_id}/artifact/push.txt")
        self.assertEqual(r_art.status, 200)
        self.assertEqual(await r_art.text(), "copy")

        r_bad = await self.client.get(f"/api/video-tasks/{tid}/runs/{run_id}/artifact/../../secret.txt")
        self.assertIn(r_bad.status, (403, 404))


if __name__ == "__main__":
    unittest.main()
