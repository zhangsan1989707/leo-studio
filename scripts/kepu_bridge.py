#!/usr/bin/env python3
"""kepu-video → DSH 面板 桥接 CLI。

被 DSH 宿主插件 `~/dsh-bundles/kepu-mcp/index.js` 以子进程方式调用，
输出单条 JSON 到 stdout。与 `scripts/mcp_server.py` 共用同一套服务层，
不复制业务逻辑。

用法：
  kepu_bridge.py --action overview
  kepu_bridge.py --action episode --slug yawning-contagion
  kepu_bridge.py --action health
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
WORKBENCH_DIR = ROOT_DIR / "workbench"
for _p in (str(WORKBENCH_DIR), str(ROOT_DIR / "scripts"), str(ROOT_DIR / "scripts" / "core")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

EPISODES_DIR = ROOT_DIR / "episodes"
OUT_DIR = ROOT_DIR / "out"


def _storage():
    from services import storage

    return storage


def _episodes():
    from services import episodes

    return episodes


def _dashboard():
    from services import dashboard

    return dashboard


def action_health(_args: argparse.Namespace) -> dict[str, Any]:
    checks = {
        "projectRoot": str(ROOT_DIR),
        "episodesDir": EPISODES_DIR.is_dir(),
        "workbenchServices": (WORKBENCH_DIR / "services" / "episodes.py").is_file(),
        "trendsCache": (EPISODES_DIR / ".trends_cache.json").is_file(),
        "outDir": OUT_DIR.is_dir(),
    }
    return {"ok": all(v for k, v in checks.items() if isinstance(v, bool)), "checks": checks}


def action_overview(args: argparse.Namespace) -> dict[str, Any]:
    limit = max(1, min(int(args.limit or 24), 200))
    ws_meta = _storage().load_workspace_meta()
    items = _episodes().list_all_episodes(ws_meta, slim=True)

    def _pub(x: dict[str, Any]) -> bool:
        meta = (x.get("meta") or {}).get("platforms") or {}
        return any((v or {}).get("published") for v in meta.values())

    rows = []
    for x in items:
        render = x.get("render") or {}
        val = x.get("validation") or {}
        rows.append(
            {
                "slug": x.get("slug"),
                "title": x.get("title"),
                "pipeline": x.get("pipeline"),
                "track": x.get("contentTrack"),
                "format": x.get("contentFormat"),
                "theme": x.get("theme"),
                "sceneCount": x.get("sceneCount") or 0,
                "estDurationSec": x.get("estDurationSec") or 0,
                "validation": val.get("status"),
                "errorCount": val.get("errorCount") or 0,
                "warnCount": val.get("warnCount") or 0,
                "hasFinal": bool(render.get("hasFinal")),
                "bucket": render.get("outBucket") or "",
                "published": _pub(x),
            }
        )

    # 排序：有错在前 → 未出片在前 → 时长降序
    rows.sort(
        key=lambda r: (
            0 if r["errorCount"] else 1,
            0 if not r["hasFinal"] else 1,
            -(r["estDurationSec"] or 0),
        )
    )

    stats = {
        "total": len(rows),
        "withErrors": sum(1 for r in rows if r["errorCount"]),
        "withWarnings": sum(1 for r in rows if r["warnCount"]),
        "rendered": sum(1 for r in rows if r["hasFinal"]),
        "published": sum(1 for r in rows if r["published"]),
        "pending": sum(1 for r in rows if not r["hasFinal"]),
    }

    trends: dict[str, Any] = {"cached": False, "items": [], "staleHours": None}
    cache = EPISODES_DIR / ".trends_cache.json"
    if cache.is_file():
        try:
            d = json.loads(cache.read_text(encoding="utf-8"))
            its = [i for i in (d.get("items") or []) if not i.get("alreadyCovered")]
            its.sort(key=lambda i: i.get("score") or 0, reverse=True)
            trends = {
                "cached": True,
                "staleHours": round((time.time() - float(d.get("fetchedAtTs") or 0)) / 3600, 1),
                "items": [
                    {
                        "title": i.get("title"),
                        "track": i.get("track"),
                        "score": i.get("score"),
                        "suggestedSlug": i.get("suggestedSlug"),
                        "sourceName": i.get("sourceName"),
                        "url": i.get("url"),
                    }
                    for i in its[:6]
                ],
            }
        except Exception as exc:  # noqa: BLE001
            trends = {"cached": False, "items": [], "error": str(exc)}

    dashboard: dict[str, Any] = {"platformTotals": {}}
    try:
        d = _dashboard()
        dates = d.list_snapshot_dates()
        if dates:
            snap = d.load_snapshot(dates[-1]) or {}
            totals = snap.get("platformTotals") or {}
            dashboard = {
                "date": dates[-1],
                "updatedAt": snap.get("updatedAt"),
                "platformTotals": {
                    k: {
                        "count": (v or {}).get("count"),
                        "views": (v or {}).get("views"),
                        "likes": (v or {}).get("likes"),
                        "followersGain": (v or {}).get("followersGain"),
                        "followers": ((v or {}).get("account") or {}).get("followers"),
                        "nickname": ((v or {}).get("account") or {}).get("nickname"),
                    }
                    for k, v in totals.items()
                },
            }
    except Exception as exc:  # noqa: BLE001
        dashboard = {"platformTotals": {}, "error": str(exc)}

    return {
        "stats": stats,
        "episodes": rows[:limit],
        "totalReturned": min(limit, len(rows)),
        "trends": trends,
        "dashboard": dashboard,
        "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def action_episode(args: argparse.Namespace) -> dict[str, Any]:
    slug = (args.slug or "").strip()
    if not slug:
        raise SystemExit("缺少 --slug")
    d = EPISODES_DIR / slug
    path = None
    for name in ("script.json", "dub_script.json"):
        p = d / name
        if p.is_file():
            path = p
            break
    if path is None:
        raise SystemExit(f"找不到剧集 {slug}")
    ep = json.loads(path.read_text(encoding="utf-8"))
    scenes = [s for s in (ep.get("scenes") or []) if isinstance(s, dict)]

    from core import validator

    errs, warns = validator.validate_script(path)

    timings: dict[str, float] = {}
    tl = d / "timeline.json"
    if tl.is_file():
        try:
            tld = json.loads(tl.read_text(encoding="utf-8"))
            fps = tld.get("fps") or ep.get("fps") or 30
            for sc in tld.get("scenes") or []:
                if sc.get("id") and sc.get("durationInFrames"):
                    timings[sc["id"]] = round(sc["durationInFrames"] / fps, 2)
        except Exception:  # noqa: BLE001
            pass

    return {
        "slug": slug,
        "title": ep.get("title"),
        "shortTitle": ep.get("shortTitle"),
        "track": ep.get("contentTrack"),
        "theme": ep.get("theme"),
        "tags": ep.get("tags") or [],
        "pinQuestion": ep.get("pinQuestion"),
        "narrationChars": sum(len(str(s.get("narration") or "")) for s in scenes),
        "scenes": [
            {
                "id": s.get("id"),
                "type": s.get("type"),
                "chars": len(str(s.get("narration") or "")),
                "sec": timings.get(str(s.get("id") or ""), None),
                "narration": str(s.get("narration") or "")[:120],
            }
            for s in scenes
        ],
        "errors": errs,
        "warnings": warns,
    }


ACTIONS = {"health": action_health, "overview": action_overview, "episode": action_episode}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--action", required=True, choices=sorted(ACTIONS))
    p.add_argument("--slug", default="")
    p.add_argument("--limit", type=int, default=24)
    args = p.parse_args()
    try:
        out = ACTIONS[args.action](args)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        json.dump({"error": f"{type(exc).__name__}: {exc}"}, sys.stdout, ensure_ascii=False)
        sys.stdout.write("\n")
        raise SystemExit(1) from exc
    json.dump(out, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
