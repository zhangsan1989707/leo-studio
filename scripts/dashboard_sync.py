#!/usr/bin/env python3
"""多平台数据看板每日自动只读同步脚本。

用法：
  /opt/homebrew/bin/python3.13 scripts/dashboard_sync.py
  /opt/homebrew/bin/python3.13 scripts/dashboard_sync.py --platforms douyin wechat_mp
  npm run dashboard:sync

说明：
- 全程只读，绝不发布、修改或删除任何平台内容。
- 每次运行都会更新当日快照 out/analytics/snapshots/YYYY-MM-DD.json，并追加日志至 out/analytics/sync.log。
- 如遇抖音 24h 登录态过期或微信接口受限，仅记录原因并退出，不尝试绕过验证。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
WORKBENCH_DIR = ROOT_DIR / "workbench"
for p in (str(WORKBENCH_DIR), str(ROOT_DIR / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from services.dashboard import ANALYTICS_DIR, SNAPSHOTS_DIR, sync_platforms  # noqa: E402

LOG_FILE = ANALYTICS_DIR / "sync.log"


def _append_log(line: str) -> None:
    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line.rstrip() + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="多平台数据看板只读同步与每日快照")
    parser.add_argument(
        "--platforms",
        nargs="*",
        default=None,
        help="指定要同步的平台 ID（默认全部，如 douyin wechat_channels wechat_mp）",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式结果")
    args = parser.parse_args()

    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        res = sync_platforms(args.platforms)
    except Exception as exc:
        msg = f"[{ts}] ❌ 同步失败: {exc}"
        _append_log(msg)
        print(msg, file=sys.stderr)
        return 1

    snap_path = SNAPSHOTS_DIR / f"{res['date']}.json"
    summary_parts = []
    for pid, info in (res.get("syncResults") or {}).items():
        st = info.get("status", "unknown")
        summary_parts.append(f"{pid}={st}({info.get('fetchedCount', 0)})")
    log_line = f"[{ts}] ✅ snapshot={snap_path.name} items={res.get('itemCount', 0)} | {' '.join(summary_parts)}"
    _append_log(log_line)

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    print(f"📊 多平台数据看板同步完成（{res['updatedAt']}）")
    print(f"   快照文件: {snap_path}")
    print(f"   追踪作品: {res.get('itemCount', 0)} 条")
    for pid, info in (res.get("syncResults") or {}).items():
        st = info.get("status", "unknown")
        icon = "✅" if st == "ok" else ("⚠️" if st in ("limited", "idle") else "❌")
        print(f"   {icon} {pid}: [{st}] {info.get('message', '')}")
        missing = info.get("missingFields") or []
        if missing:
            print(f"      未读到字段（留空）: {'、'.join(missing)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
