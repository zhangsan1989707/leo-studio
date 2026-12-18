"""Unified experiment observation snapshot eligibility & binding validator (S1.3.5.1).

Single source of truth shared across:
- `closed_loop.py` (auto-bind & `ready_to_evaluate` sample counting)
- `routes/growth.py` (HTTP manual sample binding)
- `experiment_engine.py` (formal & interim `evaluate_experiment()` sample verification)

Enforces all 6 unified eligibility rules:
1. Publication exists and belongs to `pub_id`.
2. Publication `platform` matches experiment `platform`, and `primary_metric` passes
   platform whitelist policy (unless `allow_legacy_non_whitelisted=True` on a
   `migrated_from_version='0001'` diagnostic experiment).
3. Snapshot matches target `obs_window`.
4. Unique UTC-latest snapshot ranked by `(utc_dt, snapshot_id)` — NEVER SQLite raw
   text ordering; fail-closed if any sibling snapshot has unparseable `captured_at`.
5. UTC-latest snapshot's `primary_metric` is non-NULL / computable (NO fallback to
   older non-NULL snapshots).
6. `captured_at >= effective_start_at` in UTC (`actual_started_at` preferred,
   `start_at` fallback; fail-closed if missing or malformed).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .experiment_lifecycle_service import (
    PlatformMetricPolicyError,
    validate_platform_primary_metric,
)

LEGACY_DIAGNOSTIC_RAW_COLUMNS = frozenset({
    "views",
    "reads",
    "likes",
    "comments",
    "shares",
    "favorites",
    "new_followers",
    "completion_rate",
    "avg_watch_sec",
    "ctr",
})

_FORMAL_RAW_METRIC_COLUMNS = frozenset({
    "views",
    "reads",
    "completion_rate",
    "new_followers",
})


def _row_get(row: Any, key: str, default: Any = None) -> Any:
    if isinstance(row, dict):
        return row.get(key, default)
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return default


def parse_iso_utc(raw: Optional[str]) -> Optional[datetime]:
    """Parse an ISO-8601 timestamp string into a UTC-aware datetime, or None if invalid."""
    if not raw or not str(raw).strip():
        return None
    text = str(raw).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def resolve_effective_start_utc(exp: Any) -> tuple[Optional[datetime], str]:
    """Resolve experiment effective start time (`actual_started_at` preferred, `start_at` fallback).

    Fail-closed: if `actual_started_at` is present and malformed, do NOT fall back to `start_at`.
    """
    raw_actual = str(_row_get(exp, "actual_started_at") or "").strip()
    raw_fallback = str(_row_get(exp, "start_at") or "").strip()
    raw_effective = raw_actual if raw_actual else raw_fallback
    return parse_iso_utc(raw_effective), raw_effective


def extract_primary_metric_value(
    snap_row: Any,
    primary_metric: str,
    *,
    allow_legacy_raw_column: bool = False,
) -> Optional[float]:
    """Evaluate raw or derived `primary_metric` strictly without zero-filling NULLs."""
    if primary_metric in _FORMAL_RAW_METRIC_COLUMNS:
        val = _row_get(snap_row, primary_metric)
        return float(val) if val is not None else None
    if primary_metric == "video_engagement_rate":
        views = _row_get(snap_row, "views")
        likes = _row_get(snap_row, "likes")
        comments = _row_get(snap_row, "comments")
        shares = _row_get(snap_row, "shares")
        favorites = _row_get(snap_row, "favorites")
        if any(v is None for v in (views, likes, comments, shares, favorites)) or float(views) <= 0:
            return None
        return float(likes + comments + shares + favorites) / float(views)
    if primary_metric == "article_engagement_rate":
        reads = _row_get(snap_row, "reads")
        likes = _row_get(snap_row, "likes")
        comments = _row_get(snap_row, "comments")
        shares = _row_get(snap_row, "shares")
        if any(v is None for v in (reads, likes, comments, shares)) or float(reads) <= 0:
            return None
        return float(likes + comments + shares) / float(reads)
    if allow_legacy_raw_column and primary_metric in LEGACY_DIAGNOSTIC_RAW_COLUMNS:
        val = _row_get(snap_row, primary_metric)
        return float(val) if val is not None else None
    return None


def resolve_eligible_experiment_snapshot(
    conn: Any,
    *,
    exp: Any,
    pub_id: str,
    obs_window: str,
    allow_legacy_non_whitelisted: bool = False,
) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Select the single UTC-latest eligible observation snapshot for `(exp, pub_id, obs_window)`.

    Returns `(eligible_snapshot_dict, None)` on success, or `(None, rejection_reason)` on failure.
    """
    exp_plat = str(_row_get(exp, "platform") or "").strip()
    primary_metric = str(_row_get(exp, "primary_metric") or "").strip()
    migrated_from = _row_get(exp, "migrated_from_version")
    win = str(obs_window or "").strip()
    clean_pub = str(pub_id or "").strip()

    if not clean_pub:
        return None, "pub_id is required"
    if not win:
        return None, "obs_window is required"

    is_legacy_diagnostic = False
    try:
        validate_platform_primary_metric(exp_plat, primary_metric)
    except PlatformMetricPolicyError as exc:
        if (
            allow_legacy_non_whitelisted
            and migrated_from == "0001"
            and primary_metric in LEGACY_DIAGNOSTIC_RAW_COLUMNS
        ):
            is_legacy_diagnostic = True
        else:
            return None, f"invalid platform/primary_metric policy: {exc}"

    pub_row = conn.execute(
        "SELECT pub_id, platform FROM content_publications WHERE pub_id = ?",
        (clean_pub,),
    ).fetchone()
    if pub_row is None:
        return None, f"publication not found: {clean_pub}"
    if str(pub_row["platform"]) != exp_plat:
        return (
            None,
            f"publication '{clean_pub}' platform '{pub_row['platform']}' does not match experiment platform '{exp_plat}'",
        )

    effective_start_dt, raw_effective_start = resolve_effective_start_utc(exp)
    if effective_start_dt is None:
        return (
            None,
            "experiment effective start time (actual_started_at / start_at) is missing or malformed (fail-closed)",
        )

    snap_rows = conn.execute(
        """
        SELECT snapshot_id, pub_id, obs_window, captured_at,
               views, reads, likes, comments, shares, favorites,
               new_followers, completion_rate, avg_watch_sec, ctr
        FROM publication_metrics_snapshots
        WHERE pub_id = ?
          AND obs_window = ?
        """,
        (clean_pub, win),
    ).fetchall()
    if not snap_rows:
        return None, f"no observation snapshot found for pub_id='{clean_pub}' in obs_window='{win}'"

    parsed_snaps: List[tuple[datetime, Any]] = []
    for sr in snap_rows:
        sr_dt = parse_iso_utc(sr["captured_at"])
        if sr_dt is None:
            return (
                None,
                f"malformed captured_at '{sr['captured_at']}' on snapshot {sr['snapshot_id']} for pub_id='{clean_pub}' (fail-closed)",
            )
        parsed_snaps.append((sr_dt, sr))

    latest_dt, latest_row = max(
        parsed_snaps,
        key=lambda item: (item[0], int(item[1]["snapshot_id"])),
    )
    latest_id = int(latest_row["snapshot_id"])
    metric_val = extract_primary_metric_value(
        latest_row,
        primary_metric,
        allow_legacy_raw_column=is_legacy_diagnostic,
    )
    if metric_val is None:
        return (
            None,
            f"UTC-latest snapshot {latest_id} has NULL/invalid primary_metric '{primary_metric}' (no fallback to older snapshots)",
        )
    if latest_dt < effective_start_dt:
        return (
            None,
            f"UTC-latest snapshot {latest_id} captured_at ({latest_row['captured_at']}) precedes experiment start time ({raw_effective_start})",
        )

    return (
        {
            "snapshot_id": latest_id,
            "pub_id": str(latest_row["pub_id"]),
            "obs_window": str(latest_row["obs_window"]),
            "captured_at": str(latest_row["captured_at"]),
            "captured_utc": latest_dt,
            "metric_value": metric_val,
        },
        None,
    )


def validate_experiment_snapshot_for_binding(
    conn: Any,
    *,
    exp: Any,
    pub_id: str,
    obs_snapshot_id: int,
    expected_obs_window: Optional[str] = None,
    allow_legacy_non_whitelisted: bool = False,
) -> Dict[str, Any]:
    """Validate that a specific `obs_snapshot_id` satisfies all unified experiment eligibility rules.

    Raises `ValueError` on any violation (ownership, platform, window, non-latest UTC snapshot,
    latest-NULL no-fallback, malformed timestamp, or pre-start `captured_at`).
    """
    clean_pub = str(pub_id or "").strip()
    if not clean_pub:
        raise ValueError("绑定观测快照时必须提供 pub_id")
    if isinstance(obs_snapshot_id, bool) or not isinstance(obs_snapshot_id, int):
        raise ValueError("obs_snapshot_id 必须为整数")

    snap_meta = conn.execute(
        """
        SELECT snapshot_id, pub_id, obs_window, captured_at
        FROM publication_metrics_snapshots
        WHERE snapshot_id = ?
        """,
        (obs_snapshot_id,),
    ).fetchone()
    if snap_meta is None:
        raise ValueError(f"Observation snapshot not found: {obs_snapshot_id}")
    if str(snap_meta["pub_id"]) != clean_pub:
        raise ValueError(
            f"Observation snapshot {obs_snapshot_id} belongs to pub_id '{snap_meta['pub_id']}', not '{clean_pub}'"
        )

    snap_window = str(snap_meta["obs_window"])
    clean_expected_win = (expected_obs_window or "").strip() or None
    if clean_expected_win is not None and snap_window != clean_expected_win:
        raise ValueError(
            f"Observation snapshot {obs_snapshot_id} has obs_window '{snap_window}', expected '{clean_expected_win}'"
        )

    eligible, reason = resolve_eligible_experiment_snapshot(
        conn,
        exp=exp,
        pub_id=clean_pub,
        obs_window=snap_window,
        allow_legacy_non_whitelisted=allow_legacy_non_whitelisted,
    )
    if eligible is None:
        raise ValueError(
            f"Snapshot {obs_snapshot_id} is not eligible for experiment '{_row_get(exp, 'experiment_id')}': {reason}"
        )
    if int(eligible["snapshot_id"]) != obs_snapshot_id:
        raise ValueError(
            f"Snapshot {obs_snapshot_id} is not the UTC-latest snapshot for pub_id='{clean_pub}' "
            f"in obs_window='{snap_window}' (latest eligible snapshot is {eligible['snapshot_id']})"
        )
    return eligible
