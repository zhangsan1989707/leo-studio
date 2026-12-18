"""Exact 5-dimension platform baseline calculator for Leo Studio 2.0 (S1.4).

Strictly computes baselines per:
    (platform, asset_type, length_bucket, obs_window, time_window_days)

Rules:
- Never mixes platforms, asset_types, length_buckets, or obs_windows.
- Distinguishes NULL from real 0: NULL metrics are excluded from percentiles/means;
  real 0 values are included.
- Flags cold-start buckets (`sample_size < 10`) explicitly so downstream engines
  never over-trust tiny samples.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..db import GrowthDB
from ..repo import MetricsRepo


@dataclass(frozen=True)
class BaselineBucketResult:
    baseline_id: str
    platform: str
    asset_type: str
    length_bucket: str
    obs_window: str
    time_window_days: int
    as_of_date: str
    sample_size: int
    is_cold_start: bool
    p50_primary_metric: Optional[float]
    p75_primary_metric: Optional[float]
    p90_primary_metric: Optional[float]
    p50_new_followers: Optional[float]
    mean_completion_rate: Optional[float]


@dataclass
class BaselineComputationReport:
    as_of_date: str
    time_window_days_list: List[int]
    buckets_written: int = 0
    cold_start_buckets: int = 0
    buckets: List[BaselineBucketResult] = field(default_factory=list)


def _percentile(sorted_vals: List[float], pct: float) -> Optional[float]:
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 4)
    pos = (len(sorted_vals) - 1) * pct
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    val = sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * frac
    return round(val, 4)


def _mean(vals: List[float]) -> Optional[float]:
    if not vals:
        return None
    return round(sum(vals) / len(vals), 6)


def _parse_date_prefix(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        return datetime.strptime(str(ts).strip()[:10], "%Y-%m-%d")
    except ValueError:
        return None


def compute_platform_baselines(
    db: GrowthDB,
    *,
    as_of_date: str,
    time_window_days_list: Sequence[int] = (14, 30),
    cold_start_threshold: int = 10,
) -> BaselineComputationReport:
    """Compute and upsert exact 5-dimension platform baselines into platform_baselines."""
    ref_dt = datetime.strptime(as_of_date, "%Y-%m-%d")
    metrics_repo = MetricsRepo(db)
    report = BaselineComputationReport(
        as_of_date=as_of_date,
        time_window_days_list=list(time_window_days_list),
    )

    # Fetch latest snapshot per (pub_id, obs_window) joined with publication & local length_bucket
    with db.read_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                p.pub_id,
                p.platform,
                p.asset_type,
                COALESCE(NULLIF(c.length_bucket, 'unknown'), p.length_bucket) AS effective_length_bucket,
                p.published_at,
                s.obs_window,
                s.captured_at,
                s.snapshot_id,
                s.views,
                s.reads,
                s.new_followers,
                s.completion_rate
            FROM content_publications p
            JOIN publication_metrics_snapshots s
              ON p.pub_id = s.pub_id
            LEFT JOIN contents c
              ON p.content_id = c.content_id
            WHERE p.publish_status = 'published'
            ORDER BY s.captured_at DESC, s.snapshot_id DESC
            """
        ).fetchall()

    # Deduplicate to latest snapshot per (pub_id, obs_window)
    latest_per_pub_window: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for row in rows:
        key = (row["pub_id"], row["obs_window"])
        if key not in latest_per_pub_window:
            latest_per_pub_window[key] = dict(row)

    for window_days in time_window_days_list:
        cutoff_dt = ref_dt - timedelta(days=int(window_days))
        grouped: Dict[Tuple[str, str, str, str], List[Dict[str, Any]]] = {}

        for rec in latest_per_pub_window.values():
            pub_dt = _parse_date_prefix(rec["published_at"])
            if pub_dt is None:
                continue
            if pub_dt < cutoff_dt or pub_dt > ref_dt + timedelta(days=1):
                continue
            dim_key = (
                rec["platform"],
                rec["asset_type"],
                rec["effective_length_bucket"],
                rec["obs_window"],
            )
            grouped.setdefault(dim_key, []).append(rec)

        for (platform, asset_type, length_bucket, obs_window), items in sorted(grouped.items()):
            primary_col = "views" if asset_type in ("short_video", "long_video") else "reads"
            primary_vals = sorted(
                float(it[primary_col]) for it in items if it[primary_col] is not None
            )
            if not primary_vals:
                continue

            nf_vals = sorted(
                float(it["new_followers"]) for it in items if it["new_followers"] is not None
            )
            comp_vals = [
                float(it["completion_rate"]) for it in items if it["completion_rate"] is not None
            ]

            sample_size = len(primary_vals)
            is_cold = sample_size < cold_start_threshold
            baseline_id = (
                f"bl:{platform}:{asset_type}:{length_bucket}:{obs_window}:{window_days}d:{as_of_date}"
            )

            p50 = _percentile(primary_vals, 0.50)
            p75 = _percentile(primary_vals, 0.75)
            p90 = _percentile(primary_vals, 0.90)
            p50_nf = _percentile(nf_vals, 0.50)
            mean_comp = _mean(comp_vals)

            metrics_repo.upsert_platform_baseline(
                baseline_id=baseline_id,
                platform=platform,
                asset_type=asset_type,
                length_bucket=length_bucket,
                obs_window=obs_window,
                time_window_days=int(window_days),
                as_of_date=as_of_date,
                sample_size=sample_size,
                p50_primary_metric=p50,
                p75_primary_metric=p75,
                p90_primary_metric=p90,
                p50_new_followers=p50_nf,
                mean_completion_rate=mean_comp,
            )

            bucket_res = BaselineBucketResult(
                baseline_id=baseline_id,
                platform=platform,
                asset_type=asset_type,
                length_bucket=length_bucket,
                obs_window=obs_window,
                time_window_days=int(window_days),
                as_of_date=as_of_date,
                sample_size=sample_size,
                is_cold_start=is_cold,
                p50_primary_metric=p50,
                p75_primary_metric=p75,
                p90_primary_metric=p90,
                p50_new_followers=p50_nf,
                mean_completion_rate=mean_comp,
            )
            report.buckets.append(bucket_res)
            report.buckets_written += 1
            if is_cold:
                report.cold_start_buckets += 1

    return report
