"""Repository for publication_metrics_snapshots, account_daily_snapshots, and platform_baselines."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from ..constants import ASSET_TYPE_SET, LENGTH_BUCKET_SET, OBS_WINDOW_SET
from .base import BaseRepository, require_valid_platform, utc_now_iso


class MetricsRepo(BaseRepository):
    """Manages time-series snapshots and strict 5-dimension platform baselines."""

    def insert_publication_snapshot(
        self,
        *,
        pub_id: str,
        obs_window: str,
        source_record_key: str,
        ingestion_batch_id: str,
        captured_at: Optional[str] = None,
        views: Optional[int] = None,
        reads: Optional[int] = None,
        likes: Optional[int] = None,
        comments: Optional[int] = None,
        shares: Optional[int] = None,
        favorites: Optional[int] = None,
        new_followers: Optional[int] = None,
        net_followers: Optional[int] = None,
        completion_rate: Optional[float] = None,
        avg_watch_sec: Optional[float] = None,
        ctr: Optional[float] = None,
        raw_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Insert a publication metric snapshot preserving NULL vs real 0 distinction.

        Raises sqlite3.IntegrityError on duplicate (pub_id, obs_window, source_record_key).
        """
        if obs_window not in OBS_WINDOW_SET:
            raise ValueError(f"Invalid obs_window '{obs_window}'; allowed: {sorted(OBS_WINDOW_SET)}")
        ts = captured_at or utc_now_iso()
        raw_json = json.dumps(raw_payload, sort_keys=True, ensure_ascii=False) if raw_payload is not None else None
        with self.db.write_tx() as conn:
            cur = conn.execute(
                """
                INSERT INTO publication_metrics_snapshots (
                    pub_id, obs_window, source_record_key, captured_at, ingestion_batch_id,
                    views, reads, likes, comments, shares, favorites,
                    new_followers, net_followers, completion_rate, avg_watch_sec, ctr,
                    raw_payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pub_id,
                    obs_window,
                    source_record_key,
                    ts,
                    ingestion_batch_id,
                    views,
                    reads,
                    likes,
                    comments,
                    shares,
                    favorites,
                    new_followers,
                    net_followers,
                    completion_rate,
                    avg_watch_sec,
                    ctr,
                    raw_json,
                ),
            )
            snapshot_id = cur.lastrowid
            row = conn.execute(
                "SELECT * FROM publication_metrics_snapshots WHERE snapshot_id = ?",
                (snapshot_id,),
            ).fetchone()
            return dict(row)

    def list_publication_snapshots(self, pub_id: str) -> List[Dict[str, Any]]:
        with self.db.read_conn() as conn:
            rows = conn.execute(
                """
                SELECT * FROM publication_metrics_snapshots
                WHERE pub_id = ?
                ORDER BY captured_at ASC, snapshot_id ASC
                """,
                (pub_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def upsert_account_daily_snapshot(
        self,
        *,
        platform: str,
        snapshot_date: str,
        ingestion_batch_id: str,
        captured_at: Optional[str] = None,
        total_followers: Optional[int] = None,
        new_followers: Optional[int] = None,
        unfollows: Optional[int] = None,
        net_followers: Optional[int] = None,
        total_views: Optional[int] = None,
        total_reads: Optional[int] = None,
        published_count: Optional[int] = None,
    ) -> Dict[str, Any]:
        require_valid_platform(platform)
        ts = captured_at or utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO account_daily_snapshots (
                    platform, snapshot_date, total_followers, new_followers, unfollows,
                    net_followers, total_views, total_reads, published_count,
                    ingestion_batch_id, captured_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(platform, snapshot_date) DO UPDATE SET
                    total_followers = excluded.total_followers,
                    new_followers = excluded.new_followers,
                    unfollows = excluded.unfollows,
                    net_followers = excluded.net_followers,
                    total_views = excluded.total_views,
                    total_reads = excluded.total_reads,
                    published_count = excluded.published_count,
                    ingestion_batch_id = excluded.ingestion_batch_id,
                    captured_at = excluded.captured_at
                """,
                (
                    platform,
                    snapshot_date,
                    total_followers,
                    new_followers,
                    unfollows,
                    net_followers,
                    total_views,
                    total_reads,
                    published_count,
                    ingestion_batch_id,
                    ts,
                ),
            )
            row = conn.execute(
                "SELECT * FROM account_daily_snapshots WHERE platform = ? AND snapshot_date = ?",
                (platform, snapshot_date),
            ).fetchone()
            return dict(row)

    def upsert_platform_baseline(
        self,
        *,
        baseline_id: str,
        platform: str,
        asset_type: str,
        length_bucket: str,
        obs_window: str,
        time_window_days: int,
        as_of_date: str,
        sample_size: int,
        p50_primary_metric: Optional[float] = None,
        p75_primary_metric: Optional[float] = None,
        p90_primary_metric: Optional[float] = None,
        p50_new_followers: Optional[float] = None,
        mean_completion_rate: Optional[float] = None,
        computed_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        require_valid_platform(platform)
        if asset_type not in ASSET_TYPE_SET:
            raise ValueError(f"Invalid asset_type '{asset_type}'")
        if length_bucket not in LENGTH_BUCKET_SET:
            raise ValueError(f"Invalid length_bucket '{length_bucket}'")
        if obs_window not in OBS_WINDOW_SET:
            raise ValueError(f"Invalid obs_window '{obs_window}'")
        ts = computed_at or utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO platform_baselines (
                    baseline_id, platform, asset_type, length_bucket, obs_window,
                    time_window_days, as_of_date, sample_size,
                    p50_primary_metric, p75_primary_metric, p90_primary_metric,
                    p50_new_followers, mean_completion_rate, computed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(platform, asset_type, length_bucket, obs_window, time_window_days, as_of_date)
                DO UPDATE SET
                    baseline_id = excluded.baseline_id,
                    sample_size = excluded.sample_size,
                    p50_primary_metric = excluded.p50_primary_metric,
                    p75_primary_metric = excluded.p75_primary_metric,
                    p90_primary_metric = excluded.p90_primary_metric,
                    p50_new_followers = excluded.p50_new_followers,
                    mean_completion_rate = excluded.mean_completion_rate,
                    computed_at = excluded.computed_at
                """,
                (
                    baseline_id,
                    platform,
                    asset_type,
                    length_bucket,
                    obs_window,
                    time_window_days,
                    as_of_date,
                    sample_size,
                    p50_primary_metric,
                    p75_primary_metric,
                    p90_primary_metric,
                    p50_new_followers,
                    mean_completion_rate,
                    ts,
                ),
            )
            row = conn.execute(
                "SELECT * FROM platform_baselines WHERE baseline_id = ?",
                (baseline_id,),
            ).fetchone()
            return dict(row)

    def get_exact_platform_baseline(
        self,
        *,
        platform: str,
        asset_type: str,
        length_bucket: str,
        obs_window: str,
        time_window_days: int,
        as_of_date: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Exact 5-dimension baseline lookup. Never falls back across platforms."""
        require_valid_platform(platform)
        with self.db.read_conn() as conn:
            if as_of_date is not None:
                row = conn.execute(
                    """
                    SELECT * FROM platform_baselines
                    WHERE platform = ?
                      AND asset_type = ?
                      AND length_bucket = ?
                      AND obs_window = ?
                      AND time_window_days = ?
                      AND as_of_date <= ?
                    ORDER BY as_of_date DESC
                    LIMIT 1
                    """,
                    (platform, asset_type, length_bucket, obs_window, time_window_days, as_of_date),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT * FROM platform_baselines
                    WHERE platform = ?
                      AND asset_type = ?
                      AND length_bucket = ?
                      AND obs_window = ?
                      AND time_window_days = ?
                    ORDER BY as_of_date DESC
                    LIMIT 1
                    """,
                    (platform, asset_type, length_bucket, obs_window, time_window_days),
                ).fetchone()
            return dict(row) if row is not None else None
