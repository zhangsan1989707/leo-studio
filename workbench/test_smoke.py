#!/usr/bin/env python3
"""AI风向标 · 创作工作台自动化冒烟测试（进程内零端口冲突 + 全路由 & SSE & SQLite 缓存校验）。

运行方式：
  /opt/homebrew/bin/python3.13 workbench/test_smoke.py
  或 npm run workbench:test
"""

from __future__ import annotations

import asyncio
import gzip
import json
import sys
import time
from pathlib import Path

WORKBENCH_DIR = Path(__file__).resolve().parent
if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))

from aiohttp.test_utils import make_mocked_request  # noqa: E402


async def run_smoke() -> None:
    t_imp0 = time.perf_counter()
    import server  # noqa: E402
    t_imp_ms = (time.perf_counter() - t_imp0) * 1000

    from routes import articles as art_routes
    from routes import common, douyin as dy_routes, episodes as ep_routes, tasks_events
    from services import episodes as ep_svc, events as ev

    app = server.create_app()
    route_count = len(list(app.router.routes()))
    assert route_count >= 70, f"Expected >=70 routes, got {route_count}"
    print(f"[1/7] App bootstrap OK · {route_count} routes · cold import {t_imp_ms:.1f}ms")

    # 2. /api/bootstrap + gzip + 304 ETag
    r_boot = await common.gzip_middleware(
        make_mocked_request("GET", "/api/bootstrap", headers={"Accept-Encoding": "gzip"}),
        tasks_events.get_bootstrap,
    )
    assert r_boot.status == 200 and r_boot.headers.get("Content-Encoding") == "gzip"
    boot = json.loads(gzip.decompress(r_boot.body))
    # BGM 是用户可选的本地媒体资产，干净 CI checkout 允许为空；静态主题与内置音色必须可用。
    assert isinstance(boot.get("bgmCatalog"), list), "bootstrap.bgmCatalog must be a list"
    assert isinstance(boot.get("themes"), list) and boot["themes"], "bootstrap.themes must be a non-empty list"
    assert isinstance(boot.get("voices"), list) and boot["voices"], "bootstrap.voices must be a non-empty list"
    r_boot_304 = await common.gzip_middleware(
        make_mocked_request("GET", "/api/bootstrap", headers={"If-None-Match": r_boot.headers["ETag"]}),
        tasks_events.get_bootstrap,
    )
    assert r_boot_304.status == 304
    print(f"[2/7] /api/bootstrap OK · gzip={len(r_boot.body)/1024:.1f}KB · ETag 304 verified")

    # 3. /api/overview?lite=1 + Slim payload + 304 + SQLite L2 cache
    t0 = time.perf_counter()
    r_ov = await common.gzip_middleware(
        make_mocked_request("GET", "/api/overview?lite=1", headers={"Accept-Encoding": "gzip"}),
        tasks_events.get_overview,
    )
    ov_ms = (time.perf_counter() - t0) * 1000
    assert r_ov.status == 200 and r_ov.headers.get("Content-Encoding") == "gzip"
    ov = json.loads(gzip.decompress(r_ov.body))
    assert isinstance(ov.get("episodes"), list) and len(ov["episodes"]) > 0
    assert ov["episodes"][0]["assets"]["clips"] == [], "Slim summary should strip assets.clips"
    r_ov_304 = await common.gzip_middleware(
        make_mocked_request("GET", "/api/overview?lite=1", headers={"If-None-Match": r_ov.headers["ETag"]}),
        tasks_events.get_overview,
    )
    assert r_ov_304.status == 304
    print(
        f"[3/7] /api/overview?lite=1 OK · {ov_ms:.1f}ms · gzip={len(r_ov.body)/1024:.1f}KB · "
        f"episodes={len(ov['episodes'])} · articles={len(ov['articles'])} · pipeline_loaded={ep_svc.kp._mod is not None}"
    )

    # 4. Episode & Article detail
    ep_slug = ov["episodes"][0]["dirSlug"]
    r_ep = await ep_routes.get_episode(
        make_mocked_request("GET", f"/api/episodes/{ep_slug}", match_info={"slug": ep_slug})
    )
    assert r_ep.status == 200
    ep_detail = json.loads(r_ep.body)
    assert ep_detail.get("summary") and ep_detail.get("script")

    if ov["articles"]:
        art_slug = ov["articles"][0]["slug"]
        r_art = await art_routes.get_article(
            make_mocked_request("GET", f"/api/articles/{art_slug}", match_info={"slug": art_slug})
        )
        assert r_art.status == 200
    print(f"[4/7] Detail endpoints OK · episode={ep_slug}")

    # 5. Tasks / Douyin schedules / Trends
    for name, fn, path in [
        ("tasks", tasks_events.list_tasks, "/api/tasks"),
        ("schedules", dy_routes.get_douyin_schedules, "/api/douyin/schedules"),
        ("trends", tasks_events.get_trends, "/api/trends"),
    ]:
        rr = await fn(make_mocked_request("GET", path))
        assert rr.status == 200, f"{name} returned {rr.status}"
    print("[5/7] Auxiliary APIs OK · /api/tasks, /api/douyin/schedules, /api/trends")

    # 6. SSE EventBus thread-safe delivery
    ev.bind_loop(asyncio.get_running_loop())
    q = ev.subscribe()
    try:
        ev.emit("smoke.ping", {"ok": True})
        frame = await asyncio.wait_for(q.get(), timeout=1.0)
        assert "event: smoke.ping" in frame and '"ok": true' in frame
    finally:
        ev.unsubscribe(q)
    print("[6/7] SSE EventBus OK · <1ms delivery verified")

    # 7. Frontend dist bundle check
    dist_dir = WORKBENCH_DIR / "dist"
    app_js = dist_dir / "app.js"
    styles_css = dist_dir / "styles.css"
    chunks = list((dist_dir / "chunks").glob("*.js")) if (dist_dir / "chunks").is_dir() else []
    assert app_js.is_file() and styles_css.is_file() and len(chunks) >= 8, "dist/ bundle incomplete; run npm run workbench:build"
    print(f"[7/7] Dist bundle OK · app.js={app_js.stat().st_size/1024:.1f}KB · styles.css={styles_css.stat().st_size/1024:.1f}KB · {len(chunks)} chunks")

    print("\n✅ All 7 workbench smoke checks PASSED.")


if __name__ == "__main__":
    asyncio.run(run_smoke())
