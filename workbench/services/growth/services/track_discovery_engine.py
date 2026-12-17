"""Per-platform track discovery and lifecycle state machine (Stage 2).

No preset long-term track: every track is evaluated independently per platform
against that platform's own baselines (never mixing platforms).
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional

from ..constants import PLATFORM_SET
from ..db import GrowthDB
from ..repo import MarketRepo, MetricsRepo


@dataclass(frozen=True)
class TrackPlatformEvaluation:
    track_id: str
    platform: str
    state: str
    sample_publications: int
    win_rate: Optional[float]
    benchmark_p50: Optional[float]
    benchmark_p75: Optional[float]
    baseline_mode: str  # 'exact_5dim' | 'platform_fallback' | 'insufficient_baseline'
    notes: str


def _determine_state(sample_n: int, win_rate: Optional[float]) -> str:
    if sample_n == 0 or win_rate is None:
        return "untested"
    if sample_n < 5:
        return "exploring"
    if sample_n >= 10 and win_rate >= 0.45:
        return "core"
    if win_rate >= 0.30:
        return "promising"
    if sample_n >= 8 and win_rate == 0.0:
        return "paused"
    if win_rate < 0.15:
        return "fatigued"
    return "exploring"


def evaluate_track_platform_state(
    db: GrowthDB,
    *,
    track_id: str,
    platform: str,
    as_of_date: str,
    time_window_days: int = 30,
    asset_type: Optional[str] = None,
    length_bucket: str = "unknown",
    obs_window: str = "t_14d",
) -> TrackPlatformEvaluation:
    """Evaluate a track's state on a single platform and persist to track_platform_states."""
    if platform not in PLATFORM_SET:
        raise ValueError(f"Invalid platform: {platform}")

    resolved_asset_type = asset_type or (
        "short_video" if platform in ("douyin", "wechat_channels") else "article"
    )
    primary_col = "views" if resolved_asset_type in ("short_video", "long_video") else "reads"

    ref_dt = datetime.strptime(as_of_date, "%Y-%m-%d")
    cutoff_str = (ref_dt - timedelta(days=time_window_days)).strftime("%Y-%m-%d")

    metrics_repo = MetricsRepo(db)
    market_repo = MarketRepo(db)

    # 1. Exact 5-dimension baseline lookup (strictly same platform)
    bl = metrics_repo.get_exact_platform_baseline(
        platform=platform,
        asset_type=resolved_asset_type,
        length_bucket=length_bucket,
        obs_window=obs_window,
        time_window_days=time_window_days,
        as_of_date=as_of_date,
    )
    baseline_mode = "exact_5dim"
    bench_p50: Optional[float] = bl["p50_primary_metric"] if bl is not None else None
    bench_p75: Optional[float] = bl["p75_primary_metric"] if bl is not None else None

    # 2. Fetch track's publications on THIS platform only (exact-matched contents with track_id)
    with db.read_conn() as conn:
        pub_rows = conn.execute(
            f"""
            SELECT
                p.pub_id,
                (
                    SELECT s.{primary_col}
                    FROM publication_metrics_snapshots s
                    WHERE s.pub_id = p.pub_id AND s.{primary_col} IS NOT NULL
                    ORDER BY s.captured_at DESC, s.snapshot_id DESC
                    LIMIT 1
                ) AS primary_val
            FROM content_publications p
            JOIN contents c ON p.content_id = c.content_id
            WHERE p.platform = ?
              AND c.track_id = ?
              AND substr(p.published_at, 1, 10) >= ?
            """,
            (platform, track_id, cutoff_str),
        ).fetchall()

        # If exact 5-dim baseline doesn't exist yet, compute same-platform fallback median (never cross-platform!)
        if bench_p50 is None:
            plat_vals = [
                float(r[0])
                for r in conn.execute(
                    f"""
                    SELECT (
                        SELECT s.{primary_col}
                        FROM publication_metrics_snapshots s
                        WHERE s.pub_id = p.pub_id AND s.{primary_col} IS NOT NULL
                        ORDER BY s.captured_at DESC, s.snapshot_id DESC
                        LIMIT 1
                    ) AS val
                    FROM content_publications p
                    WHERE p.platform = ?
                      AND substr(p.published_at, 1, 10) >= ?
                    """,
                    (platform, cutoff_str),
                ).fetchall()
                if r[0] is not None
            ]
            if plat_vals:
                baseline_mode = "platform_fallback"
                bench_p50 = round(statistics.median(plat_vals), 4)
                plat_sorted = sorted(plat_vals)
                bench_p75 = round(plat_sorted[int(round((len(plat_sorted) - 1) * 0.75))], 4)
            else:
                baseline_mode = "insufficient_baseline"

    vals: List[float] = [float(r["primary_val"]) for r in pub_rows if r["primary_val"] is not None]
    sample_n = len(vals)

    win_rate: Optional[float] = None
    if sample_n > 0 and (bench_p75 is not None or bench_p50 is not None):
        threshold = bench_p75 if (bench_p75 is not None and bench_p75 > 0) else (
            (bench_p50 * 1.3) if (bench_p50 is not None and bench_p50 > 0) else 0.0
        )
        wins = sum(1 for v in vals if v >= threshold and v > 0)
        win_rate = round(wins / sample_n, 4)

    new_state = _determine_state(sample_n, win_rate)
    notes = (
        f"window={time_window_days}d, n={sample_n}, win_rate={win_rate}, "
        f"baseline_mode={baseline_mode}, p50={bench_p50}, p75={bench_p75}"
    )

    market_repo.upsert_track_platform_state(
        track_id=track_id,
        platform=platform,
        state=new_state,
        sample_publications=sample_n,
        win_rate=win_rate,
        notes=notes,
    )

    return TrackPlatformEvaluation(
        track_id=track_id,
        platform=platform,
        state=new_state,
        sample_publications=sample_n,
        win_rate=win_rate,
        benchmark_p50=bench_p50,
        benchmark_p75=bench_p75,
        baseline_mode=baseline_mode,
        notes=notes,
    )
