"""Lightweight market signal ingestion, quality gating, and opportunity promotion (Stage 2)."""

from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from ..constants import PLATFORM_SET
from ..db import GrowthDB
from ..repo import IngestionBatchRepo, MarketRepo


@dataclass
class SignalIngestionReport:
    batch_id: str
    total_count: int = 0
    inserted_count: int = 0
    skipped_count: int = 0
    failed_count: int = 0
    skipped_low_quality: int = 0
    skipped_duplicate: int = 0
    errors: List[str] = field(default_factory=list)


def ingest_market_signals(
    db: GrowthDB,
    signals: Sequence[Dict[str, Any]],
    *,
    batch_id: str,
    source_name: str,
    min_quality_score: float = 0.4,
) -> SignalIngestionReport:
    """Ingest market signals with quality filtering, dedup_hash idempotency, and batch accounting."""
    batch_repo = IngestionBatchRepo(db)
    market_repo = MarketRepo(db)
    report = SignalIngestionReport(batch_id=batch_id)

    if batch_repo.get_batch(batch_id) is None:
        batch_repo.start_batch(batch_id=batch_id, source_name=source_name)

    for idx, sig in enumerate(signals):
        try:
            title = str(sig.get("title") or "").strip()
            source_type = str(sig.get("source_type") or "manual").strip()
            sig_source = str(sig.get("source_name") or source_name).strip()
            if not title:
                report.failed_count += 1
                report.errors.append(f"item[{idx}]: empty title")
                continue

            q_score = sig.get("quality_score")
            if q_score is not None and float(q_score) < min_quality_score:
                report.skipped_count += 1
                report.skipped_low_quality += 1
                continue

            platform_hint = sig.get("platform_hint")
            if platform_hint is not None and platform_hint not in PLATFORM_SET:
                report.failed_count += 1
                report.errors.append(f"item[{idx}]: invalid platform_hint '{platform_hint}'")
                continue

            source_url = sig.get("source_url")
            dedup_hash = sig.get("dedup_hash") or hashlib.sha256(
                f"{source_type}|{sig_source}|{source_url or ''}|{title}".encode("utf-8")
            ).hexdigest()
            signal_id = str(sig.get("signal_id") or f"sig_{dedup_hash[:16]}")

            try:
                market_repo.insert_market_signal(
                    signal_id=signal_id,
                    source_type=source_type,
                    source_name=sig_source,
                    source_url=source_url,
                    platform_hint=platform_hint,
                    title=title,
                    summary=sig.get("summary"),
                    signal_strength=sig.get("signal_strength"),
                    quality_score=float(q_score) if q_score is not None else None,
                    dedup_hash=dedup_hash,
                    observed_at=sig.get("observed_at"),
                    ingestion_batch_id=batch_id,
                    raw_payload=sig,
                )
                report.inserted_count += 1
            except sqlite3.IntegrityError:
                report.skipped_count += 1
                report.skipped_duplicate += 1
        except Exception as exc:
            report.failed_count += 1
            report.errors.append(f"item[{idx}]: {exc}")

    report.total_count = report.inserted_count + report.skipped_count + report.failed_count
    status = (
        "succeeded"
        if report.failed_count == 0
        else ("partial" if (report.inserted_count > 0 or report.skipped_count > 0) else "failed")
    )
    batch_repo.finish_batch(
        batch_id=batch_id,
        status=status,
        total_count=report.total_count,
        inserted_count=report.inserted_count,
        skipped_count=report.skipped_count,
        failed_count=report.failed_count,
        error_summary="; ".join(report.errors[:3]) if report.errors else None,
    )
    return report


_HEADING_RE = re.compile(r"^#{2,3}\s+(?:\d+[\.\)]\s*)?(.+)$")
_URL_RE = re.compile(r"https?://[^\s\)\]>]+")


def parse_x_scan_markdown(md_path: Path) -> List[Dict[str, Any]]:
    """Parse structured hotspot items from a local `public/x-scan/YYYY-MM-DD.md` report."""
    text = md_path.read_text(encoding="utf-8", errors="ignore")
    date_stem = md_path.stem
    items: List[Dict[str, Any]] = []
    current_title: Optional[str] = None
    current_lines: List[str] = []

    def _flush() -> None:
        nonlocal current_title, current_lines
        if not current_title:
            return
        body = "\n".join(current_lines).strip()
        urls = _URL_RE.findall(body)
        # Heuristic quality score: higher when summary & external URL are present
        q = 0.55 + (0.20 if len(body) >= 60 else 0.0) + (0.20 if urls else 0.0)
        items.append({
            "source_type": "x_scan_markdown",
            "source_name": md_path.name,
            "source_url": urls[0] if urls else None,
            "title": current_title[:160],
            "summary": body[:400] if body else None,
            "signal_strength": 0.65,
            "quality_score": round(min(1.0, q), 2),
            "observed_at": f"{date_stem}T00:00:00Z",
        })
        current_title = None
        current_lines = []

    for line in text.splitlines():
        m = _HEADING_RE.match(line.strip())
        if m:
            _flush()
            candidate = m.group(1).strip().strip("*`")
            # Skip generic summary headers
            if len(candidate) >= 6 and not candidate.startswith(("总览", "摘要", "目录", "附录")):
                current_title = candidate
            continue
        if current_title is not None:
            current_lines.append(line)
    _flush()
    return items


def ingest_local_x_scan_markdown(
    db: GrowthDB,
    md_path: Path,
    *,
    min_quality_score: float = 0.4,
) -> SignalIngestionReport:
    """Parse and idempotently ingest a local x-scan markdown report into market_signals."""
    signals = parse_x_scan_markdown(md_path)
    return ingest_market_signals(
        db,
        signals,
        batch_id=f"sig_xscan_{md_path.stem}",
        source_name=f"x_scan:{md_path.name}",
        min_quality_score=min_quality_score,
    )


def promote_signals_to_opportunity(
    db: GrowthDB,
    *,
    need_id: str,
    need_title: str,
    intent_type: str,
    signal_ids: Sequence[str],
    opportunity_id: str,
    opportunity_title: str,
    demand_score: float,
    competition_score: float,
    target_platform: Optional[str] = None,
    angle_summary: Optional[str] = None,
    track_id: Optional[str] = None,
    track_name: Optional[str] = None,
    fit_score: Optional[float] = None,
    status: str = "candidate",
    expires_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Connect verified market_signals -> user_needs -> content_opportunities (-> optional track)."""
    market_repo = MarketRepo(db)
    market_repo.upsert_user_need(
        need_id=need_id,
        title=need_title,
        intent_type=intent_type,
        pain_level=round(max(0.0, min(1.0, demand_score / 100.0)), 3),
    )
    for sid in signal_ids:
        market_repo.link_need_signal(need_id=need_id, signal_id=sid, relevance_score=1.0)

    overall_score = round(0.65 * float(demand_score) + 0.35 * (100.0 - float(competition_score)), 2)
    opp = market_repo.upsert_opportunity(
        opportunity_id=opportunity_id,
        title=opportunity_title,
        need_id=need_id,
        target_platform=target_platform,
        angle_summary=angle_summary,
        demand_score=demand_score,
        competition_score=competition_score,
        overall_score=overall_score,
        status=status,
        expires_at=expires_at,
    )
    if track_id is not None:
        if track_name is not None:
            market_repo.upsert_track(track_id=track_id, name=track_name)
        market_repo.link_track_opportunity(
            track_id=track_id,
            opportunity_id=opportunity_id,
            fit_score=fit_score if fit_score is not None else 0.8,
        )
    return opp
