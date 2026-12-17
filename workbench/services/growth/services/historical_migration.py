"""Historical data cleaning & idempotent migration into Growth Data Warehouse (S1.3).

Strict data-quality rules (from S1.1 audit):
1. Scan ALL local asset directories, including `episodes/_archived/` and `articles/_legacy/`.
2. Conservative strict matching ONLY (normalized exact match or unique >= 10-char containment).
   ZERO 4-gram fuzzy matching — prevents the 21% false-match pollution found in S1.1.
3. Unmatched online works keep `content_id = NULL` and `match_confidence = 'unmatched'`.
4. Strict NULL vs real 0 preservation across all platform metrics.
5. Percentage normalization: Douyin `completionRate` and Toutiao `coverCtr` are stored
   as percentages (0..100) in legacy snapshots and normalized to [0.0, 1.0].
6. Douyin account `followers=178` from `douyin_creator_browser` is a fan index rather than
   verified real followers; `account_daily_snapshots.total_followers` is stored as NULL
   for that source to avoid corrupting net-follower calculations.
7. WeChat Channels 2026-12-16 -> 2026-12-17 disappeared works (10 items) retain their
   publications and 2026-12-16 snapshots intact with `publish_status = 'unknown'`
   (`unresolved_snapshot_diff`) — never fabricated as `'deleted'`.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..constants import PLATFORM_SET
from ..db import GrowthDB
from ..repo import ContentRepo, IngestionBatchRepo, MetricsRepo


@dataclass(frozen=True)
class LocalAsset:
    content_id: str
    local_slug: str
    title: str
    norm_title: str
    asset_type: str
    length_bucket: str
    domain: str  # 'episode' | 'wechat_mp' | 'toutiao'
    status: str
    source_path: str
    archived: bool


@dataclass
class HistoricalMigrationReport:
    local_assets_scanned: int = 0
    local_assets_upserted: int = 0
    snapshots_processed: int = 0
    batches_executed: int = 0
    publications_upserted: int = 0
    publications_matched_exact: int = 0
    publications_unmatched: int = 0
    metric_snapshots_inserted: int = 0
    metric_snapshots_skipped: int = 0
    metric_snapshots_failed: int = 0
    account_snapshots_upserted: int = 0
    unresolved_wechat_channels_diff_ids: List[str] = field(default_factory=list)
    platform_match_summary: Dict[str, Dict[str, int]] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)


_NON_WORD_RE = re.compile(r"[^\w\u4e00-\u9fff]+")
_HASHTAG_RE = re.compile(r"#\S+")


def normalize_title(title: str) -> str:
    """Normalize a title conservatively for exact / >=10-char containment matching."""
    if not title:
        return ""
    cleaned = _HASHTAG_RE.sub("", title)
    cleaned = _NON_WORD_RE.sub("", cleaned).lower().strip()
    return cleaned


def _infer_video_length_bucket(script_data: Dict[str, Any]) -> str:
    dur = script_data.get("durationSec") or script_data.get("duration_sec") or script_data.get("targetDurationSec")
    if isinstance(dur, (int, float)) and dur > 0:
        if dur <= 60:
            return "short"
        if dur <= 180:
            return "medium"
        return "long"
    return "unknown"


def _infer_article_length_bucket(text_len: int) -> str:
    if text_len <= 0:
        return "unknown"
    if text_len < 1500:
        return "short"
    if text_len <= 3000:
        return "medium"
    return "long"


def _extract_markdown_h1(md_path: Path) -> Optional[str]:
    try:
        for line in md_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            stripped = line.strip()
            if stripped.startswith("# "):
                return stripped[2:].strip()
    except OSError:
        return None
    return None


def scan_local_assets(repo_root: Path) -> List[LocalAsset]:
    """Scan episodes (including _archived), articles (including _legacy), and toutiao_articles."""
    assets: List[LocalAsset] = []
    seen_ids: set[str] = set()

    def _add(asset: LocalAsset) -> None:
        if asset.content_id in seen_ids or not asset.title.strip():
            return
        seen_ids.add(asset.content_id)
        assets.append(asset)

    # 1. Episodes: top-level + _archived
    episodes_dir = repo_root / "episodes"
    if episodes_dir.exists():
        for script_path in sorted(episodes_dir.glob("*/script.json")):
            slug = script_path.parent.name
            if slug.startswith("_"):
                continue
            try:
                data = json.loads(script_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            title = str(data.get("title") or data.get("hookTitle") or slug).strip()
            _add(
                LocalAsset(
                    content_id=f"ep:{slug}",
                    local_slug=f"episodes/{slug}",
                    title=title,
                    norm_title=normalize_title(title),
                    asset_type="short_video",
                    length_bucket=_infer_video_length_bucket(data),
                    domain="episode",
                    status="ready",
                    source_path=str(script_path.relative_to(repo_root)),
                    archived=False,
                )
            )

        archived_dir = episodes_dir / "_archived"
        if archived_dir.exists():
            for script_path in sorted(archived_dir.rglob("script.json")):
                rel_slug = str(script_path.parent.relative_to(archived_dir))
                try:
                    data = json.loads(script_path.read_text(encoding="utf-8"))
                except Exception:
                    continue
                title = str(data.get("title") or data.get("hookTitle") or script_path.parent.name).strip()
                _add(
                    LocalAsset(
                        content_id=f"ep_arch:{rel_slug}",
                        local_slug=f"episodes/_archived/{rel_slug}",
                        title=title,
                        norm_title=normalize_title(title),
                        asset_type="short_video",
                        length_bucket=_infer_video_length_bucket(data),
                        domain="episode",
                        status="archived",
                        source_path=str(script_path.relative_to(repo_root)),
                        archived=True,
                    )
                )

    # 2. WeChat MP Articles: top-level article.json + _legacy article.json + _legacy/**/*.md
    articles_dir = repo_root / "articles"
    if articles_dir.exists():
        for art_json in sorted(articles_dir.glob("*/article.json")):
            slug = art_json.parent.name
            if slug.startswith("_"):
                continue
            try:
                data = json.loads(art_json.read_text(encoding="utf-8"))
            except Exception:
                continue
            title = str(data.get("title") or slug).strip()
            md_file = art_json.parent / "article.md"
            text_len = len(md_file.read_text(encoding="utf-8", errors="ignore")) if md_file.exists() else 0
            _add(
                LocalAsset(
                    content_id=f"mp:{slug}",
                    local_slug=f"articles/{slug}",
                    title=title,
                    norm_title=normalize_title(title),
                    asset_type="article",
                    length_bucket=_infer_article_length_bucket(text_len),
                    domain="wechat_mp",
                    status="ready",
                    source_path=str(art_json.relative_to(repo_root)),
                    archived=False,
                )
            )

        legacy_dir = articles_dir / "_legacy"
        if legacy_dir.exists():
            legacy_json_dirs: set[Path] = set()
            for art_json in sorted(legacy_dir.rglob("article.json")):
                legacy_json_dirs.add(art_json.parent)
                rel_slug = str(art_json.parent.relative_to(articles_dir))
                try:
                    data = json.loads(art_json.read_text(encoding="utf-8"))
                except Exception:
                    continue
                title = str(data.get("title") or art_json.parent.name).strip()
                _add(
                    LocalAsset(
                        content_id=f"mp_legacy:{rel_slug}",
                        local_slug=f"articles/{rel_slug}",
                        title=title,
                        norm_title=normalize_title(title),
                        asset_type="article",
                        length_bucket="unknown",
                        domain="wechat_mp",
                        status="archived",
                        source_path=str(art_json.relative_to(repo_root)),
                        archived=True,
                    )
                )

            for md_path in sorted(legacy_dir.rglob("*.md")):
                if md_path.parent in legacy_json_dirs:
                    continue
                h1 = _extract_markdown_h1(md_path)
                if not h1:
                    continue
                rel_slug = str(md_path.relative_to(articles_dir))
                text_len = len(md_path.read_text(encoding="utf-8", errors="ignore"))
                _add(
                    LocalAsset(
                        content_id=f"mp_legacy_md:{rel_slug}",
                        local_slug=f"articles/{rel_slug}",
                        title=h1,
                        norm_title=normalize_title(h1),
                        asset_type="article",
                        length_bucket=_infer_article_length_bucket(text_len),
                        domain="wechat_mp",
                        status="archived",
                        source_path=str(md_path.relative_to(repo_root)),
                        archived=True,
                    )
                )

    # 3. Toutiao Articles: toutiao_articles/*/article.json
    tt_dir = repo_root / "toutiao_articles"
    if tt_dir.exists():
        for art_json in sorted(tt_dir.glob("*/article.json")):
            slug = art_json.parent.name
            try:
                data = json.loads(art_json.read_text(encoding="utf-8"))
            except Exception:
                continue
            title = str(data.get("title") or slug).strip()
            md_file = art_json.parent / "article.md"
            text_len = len(md_file.read_text(encoding="utf-8", errors="ignore")) if md_file.exists() else 0
            _add(
                LocalAsset(
                    content_id=f"tt:{slug}",
                    local_slug=f"toutiao_articles/{slug}",
                    title=title,
                    norm_title=normalize_title(title),
                    asset_type="article",
                    length_bucket=_infer_article_length_bucket(text_len),
                    domain="toutiao",
                    status="ready",
                    source_path=str(art_json.relative_to(repo_root)),
                    archived=False,
                )
            )

    return assets


def match_publication_to_local(
    platform: str,
    title: str,
    local_assets: List[LocalAsset],
) -> Tuple[Optional[str], str]:
    """Conservative strict matcher. ZERO 4-gram fuzzy matching.

    Returns `(content_id, match_confidence)` where match_confidence is `'exact'` or `'unmatched'`.
    """
    norm_pub = normalize_title(title)
    if len(norm_pub) < 4:
        return None, "unmatched"

    if platform in ("douyin", "wechat_channels"):
        allowed_domains = {"episode"}
    elif platform == "wechat_mp":
        allowed_domains = {"wechat_mp"}
    elif platform == "toutiao":
        allowed_domains = {"toutiao", "wechat_mp"}
    else:
        return None, "unmatched"

    candidates = [a for a in local_assets if a.domain in allowed_domains and len(a.norm_title) >= 4]

    # Pass 1: exact normalized title match (prefer non-archived if exact duplicate exists)
    exact_hits = [a for a in candidates if a.norm_title == norm_pub]
    if len(exact_hits) == 1:
        return exact_hits[0].content_id, "exact"
    if len(exact_hits) > 1:
        non_arch = [a for a in exact_hits if not a.archived]
        if len(non_arch) == 1:
            return non_arch[0].content_id, "exact"
        return None, "unmatched"

    # Pass 2: strict >= 10-char containment match, ONLY when unique
    contain_hits = [
        a
        for a in candidates
        if min(len(a.norm_title), len(norm_pub)) >= 10
        and (a.norm_title in norm_pub or norm_pub in a.norm_title)
    ]
    if len(contain_hits) == 1:
        return contain_hits[0].content_id, "exact"

    return None, "unmatched"


def _parse_datetime(raw_ts: Optional[str]) -> Optional[datetime]:
    if not raw_ts or not isinstance(raw_ts, str):
        return None
    s = raw_ts.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _compute_obs_window(published_at: Optional[str], captured_at: Optional[str]) -> str:
    pub_dt = _parse_datetime(published_at)
    cap_dt = _parse_datetime(captured_at)
    if pub_dt is None or cap_dt is None:
        return "latest"
    hours = (cap_dt - pub_dt).total_seconds() / 3600.0
    if hours < 0:
        return "latest"
    if hours <= 12:
        return "t_6h"
    if hours <= 36:
        return "t_24h"
    if hours <= 96:
        return "t_72h"
    if hours <= 24 * 10:
        return "t_7d"
    if hours <= 24 * 20:
        return "t_14d"
    if hours <= 24 * 45:
        return "t_30d"
    return "latest"


def _normalize_rate_pct(raw_val: Any) -> Optional[float]:
    """Normalize percentage values (0..100) from legacy snapshots into [0.0, 1.0]."""
    if raw_val is None or isinstance(raw_val, bool):
        return None
    try:
        v = float(raw_val)
    except (TypeError, ValueError):
        return None
    if v < 0:
        return None
    normalized = v / 100.0
    if normalized > 1.0:
        return None
    return round(normalized, 6)


def _opt_nonneg_int(raw_val: Any) -> Optional[int]:
    if raw_val is None or isinstance(raw_val, bool):
        return None
    try:
        v = int(raw_val)
    except (TypeError, ValueError):
        return None
    return v if v >= 0 else None


def _opt_nonneg_float(raw_val: Any) -> Optional[float]:
    if raw_val is None or isinstance(raw_val, bool):
        return None
    try:
        v = float(raw_val)
    except (TypeError, ValueError):
        return None
    return v if v >= 0.0 else None


def _infer_pub_asset_type(platform: str, item: Dict[str, Any]) -> str:
    if platform in ("douyin", "wechat_channels"):
        return "short_video"
    if platform == "wechat_mp":
        return "article"
    if platform == "toutiao":
        ct = str(item.get("contentType") or "").lower()
        if "video" in ct:
            return "short_video"
        return "article"
    return "article"


def migrate_historical_data(
    db: GrowthDB,
    repo_root: Path,
    *,
    snapshots_dir: Optional[Path] = None,
) -> HistoricalMigrationReport:
    """Clean and idempotently migrate local assets and historical snapshots into GrowthDB."""
    root = Path(repo_root).resolve()
    sdir = Path(snapshots_dir).resolve() if snapshots_dir is not None else (root / "out" / "analytics" / "snapshots")

    report = HistoricalMigrationReport()
    batch_repo = IngestionBatchRepo(db)
    content_repo = ContentRepo(db)
    metrics_repo = MetricsRepo(db)

    # Step 1: Scan and upsert all local assets (including _archived and _legacy)
    local_assets = scan_local_assets(root)
    report.local_assets_scanned = len(local_assets)
    for asset in local_assets:
        content_repo.upsert_content(
            content_id=asset.content_id,
            local_slug=asset.local_slug,
            title=asset.title,
            asset_type=asset.asset_type,
            length_bucket=asset.length_bucket,
            status=asset.status,
            metadata={"source_path": asset.source_path, "archived": asset.archived, "domain": asset.domain},
        )
        report.local_assets_upserted += 1

    if not sdir.exists():
        return report

    snapshot_files = sorted(sdir.glob("*.json"))
    wechat_channels_ids_by_date: Dict[str, set[str]] = {}
    seen_pub_matches: Dict[str, Tuple[str, Optional[str], str]] = {}

    # Step 2: Import snapshots chronologically
    for snap_file in snapshot_files:
        snapshot_date = snap_file.stem  # e.g. '2026-12-17'
        payload = json.loads(snap_file.read_text(encoding="utf-8"))
        file_updated_at = str(payload.get("updatedAt") or f"{snapshot_date} 00:00:00")
        live_cache = payload.get("liveCache") or {}
        report.snapshots_processed += 1

        for platform, blob in sorted(live_cache.items()):
            if platform not in PLATFORM_SET or not isinstance(blob, dict):
                continue

            items = blob.get("items") or []
            account = blob.get("account") or {}
            batch_id = f"hist_{snapshot_date}_{platform}"

            if batch_repo.get_batch(batch_id) is None:
                batch_repo.start_batch(
                    batch_id=batch_id,
                    source_name=f"historical_snapshot:{snap_file.name}",
                    platform=platform,
                    source_cursor=snapshot_date,
                )
            report.batches_executed += 1

            inserted = 0
            skipped = 0
            failed = 0

            if platform == "wechat_channels":
                wechat_channels_ids_by_date[snapshot_date] = set()

            for item in items:
                try:
                    pub_id = str(item.get("id") or "").strip()
                    if not pub_id:
                        failed += 1
                        report.errors.append(f"{snap_file.name}/{platform}: missing item id")
                        continue

                    if platform == "wechat_channels":
                        wechat_channels_ids_by_date[snapshot_date].add(pub_id)

                    title = str(item.get("title") or pub_id).strip()
                    platform_item_id = str(item.get("externalId") or pub_id).strip()
                    published_at = str(item.get("publishedAt") or item.get("publishedDate") or snapshot_date).strip()
                    item_updated_at = str(item.get("updatedAt") or file_updated_at).strip()
                    asset_type = _infer_pub_asset_type(platform, item)

                    content_id, match_confidence = match_publication_to_local(platform, title, local_assets)
                    seen_pub_matches[pub_id] = (platform, content_id, match_confidence)

                    content_repo.upsert_publication(
                        pub_id=pub_id,
                        content_id=content_id,
                        platform=platform,
                        platform_item_id=platform_item_id,
                        title=title,
                        asset_type=asset_type,
                        length_bucket="unknown",
                        published_at=published_at,
                        publish_status="published",
                        match_confidence=match_confidence,
                        ingestion_batch_id=batch_id,
                    )
                    report.publications_upserted += 1

                    obs_window = _compute_obs_window(published_at, item_updated_at)
                    source_record_key = f"snapshot:{snapshot_date}:{item_updated_at}"

                    # Preserve NULL vs real 0; map views vs reads by asset_type
                    raw_views_val = _opt_nonneg_int(item.get("views"))
                    if asset_type in ("short_video", "long_video"):
                        views_val = raw_views_val
                        reads_val = None
                    else:
                        views_val = None
                        reads_val = raw_views_val

                    try:
                        metrics_repo.insert_publication_snapshot(
                            pub_id=pub_id,
                            obs_window=obs_window,
                            source_record_key=source_record_key,
                            ingestion_batch_id=batch_id,
                            captured_at=item_updated_at,
                            views=views_val,
                            reads=reads_val,
                            likes=_opt_nonneg_int(item.get("likes")),
                            comments=_opt_nonneg_int(item.get("comments")),
                            shares=_opt_nonneg_int(item.get("shares")),
                            favorites=_opt_nonneg_int(item.get("collects")),
                            new_followers=_opt_nonneg_int(item.get("followersGain")),
                            net_followers=None,
                            completion_rate=_normalize_rate_pct(item.get("completionRate")),
                            avg_watch_sec=_opt_nonneg_float(item.get("avgWatchSec")),
                            ctr=_normalize_rate_pct(item.get("coverCtr")),
                            raw_payload=item,
                        )
                        inserted += 1
                    except sqlite3.IntegrityError:
                        # Idempotent re-run: duplicate (pub_id, obs_window, source_record_key)
                        skipped += 1
                except Exception as exc:
                    failed += 1
                    report.errors.append(f"{snap_file.name}/{platform}/{item.get('id')}: {exc}")

            total = inserted + skipped + failed
            status = "succeeded" if failed == 0 else ("partial" if inserted > 0 or skipped > 0 else "failed")
            batch_repo.finish_batch(
                batch_id=batch_id,
                status=status,
                total_count=total,
                inserted_count=inserted,
                skipped_count=skipped,
                failed_count=failed,
                error_summary="; ".join(report.errors[-3:]) if failed > 0 else None,
            )
            report.metric_snapshots_inserted += inserted
            report.metric_snapshots_skipped += skipped
            report.metric_snapshots_failed += failed

            # Account daily snapshot (strictly isolate douyin fan index from real followers)
            if account:
                acct_source = str(account.get("source") or "")
                if platform == "douyin" and acct_source == "douyin_creator_browser":
                    # S1.1 verified 178 is fan index, not real follower count (157) -> store NULL
                    total_followers = None
                else:
                    total_followers = _opt_nonneg_int(account.get("followers"))

                metrics_repo.upsert_account_daily_snapshot(
                    platform=platform,
                    snapshot_date=snapshot_date,
                    ingestion_batch_id=batch_id,
                    captured_at=str(account.get("updatedAt") or file_updated_at),
                    total_followers=total_followers,
                    new_followers=_opt_nonneg_int(account.get("followersGain")),
                    unfollows=None,
                    net_followers=None,
                    total_views=_opt_nonneg_int(account.get("totalReadPlay")) if platform == "toutiao" else None,
                    total_reads=_opt_nonneg_int(account.get("yesterdayViews")) if platform == "wechat_mp" else None,
                    published_count=_opt_nonneg_int(account.get("totalPublished") or account.get("awemeCount")),
                )
                report.account_snapshots_upserted += 1

    # Step 3: Preserve unresolved WeChat Channels 12-16 -> 12-17 disappeared items as publish_status='unknown'
    if "2026-12-16" in wechat_channels_ids_by_date and "2026-12-17" in wechat_channels_ids_by_date:
        disappeared = sorted(
            wechat_channels_ids_by_date["2026-12-16"] - wechat_channels_ids_by_date["2026-12-17"]
        )
        report.unresolved_wechat_channels_diff_ids = disappeared
        if disappeared:
            with db.write_tx() as conn:
                for pub_id in disappeared:
                    conn.execute(
                        "UPDATE content_publications SET publish_status = 'unknown' WHERE pub_id = ?",
                        (pub_id,),
                    )

    # Step 4: Summarize per-platform strict match statistics
    summary: Dict[str, Dict[str, int]] = {}
    for _, (plat, cid, conf) in seen_pub_matches.items():
        bucket = summary.setdefault(plat, {"total": 0, "exact": 0, "unmatched": 0})
        bucket["total"] += 1
        if cid is not None and conf == "exact":
            bucket["exact"] += 1
            report.publications_matched_exact += 1
        else:
            bucket["unmatched"] += 1
            report.publications_unmatched += 1
    report.platform_match_summary = summary

    return report
