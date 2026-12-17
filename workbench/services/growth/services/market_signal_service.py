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


# ---------------------------------------------------------------------------
# EventHub Hot Signals Ingestion & Opportunity Synthesis (Growth OS Upstream)
# ---------------------------------------------------------------------------

def _iso_from_any(raw_ts: Any, fallback_iso: str) -> str:
    s = str(raw_ts or "").strip()
    if not s:
        return fallback_iso
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        if "T" in s:
            return s if s.endswith("Z") or "+" in s[10:] else (s + "Z")
        if " " in s:
            return s.replace(" ", "T") + "Z"
        return f"{s[:10]}T00:00:00Z"
    return fallback_iso


def _freshness_factor(observed_at: str, as_of_date: str) -> float:
    from datetime import datetime as _dt

    try:
        obs_d = _dt.strptime(observed_at[:10], "%Y-%m-%d")
        ref_d = _dt.strptime(as_of_date[:10], "%Y-%m-%d")
        age_days = max(0, (ref_d - obs_d).days)
        if age_days <= 1:
            return 1.0
        if age_days <= 3:
            return 0.90
        if age_days <= 7:
            return 0.78
        return 0.60
    except Exception:
        return 0.85


def parse_event_hub_cache(
    cache_dir: Path,
    *,
    max_per_source: int = 15,
) -> List[Dict[str, Any]]:
    """Parse real hotspot signals from EventHub local caches (`episodes/.aihot_cache/`)."""
    import json
    from datetime import datetime as _dt, timezone as _tz

    now_iso = _dt.now(_tz.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    out: List[Dict[str, Any]] = []

    def _load_json(path: Path) -> Optional[Dict[str, Any]]:
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    # 1. hot_topics.json
    ht = _load_json(cache_dir / "hot_topics.json")
    if ht:
        fetched_at = _iso_from_any(ht.get("fetchedAt"), now_iso)
        items = (ht.get("data") or {}).get("items") or ht.get("items") or []
        for idx, raw in enumerate(items[:max_per_source]):
            if not isinstance(raw, dict):
                continue
            title = str(raw.get("title") or "").strip()
            if not title:
                continue
            src_cnt = int(raw.get("sourceCount") or 1)
            sig_cnt = int(raw.get("signalCount") or 1)
            links = raw.get("links") or {}
            src_url = links.get("original") or links.get("aihot") or None
            src_obj = raw.get("source") or {}
            src_name = str(src_obj.get("name") or "aihot_hot_topics").strip()
            strength = round(min(1.0, 0.55 + min(src_cnt, 10) * 0.03 + min(sig_cnt, 20) * 0.008), 3)
            quality = round(min(1.0, 0.62 + (0.18 if src_cnt >= 3 else 0.08) + (0.12 if src_url else 0.0)), 3)
            out.append({
                "source_type": "event_hub_aihot",
                "source_name": f"aihot:{src_name}",
                "source_url": src_url,
                "platform_hint": None,
                "title": title[:180],
                "summary": f"多源热点追踪（{src_cnt} 家信源 / {sig_cnt} 条信号，排名 #{raw.get('rank') or (idx + 1)}）",
                "signal_strength": strength,
                "quality_score": quality,
                "observed_at": _iso_from_any(raw.get("latestAt"), fetched_at),
            })

    # 2. selected_items.json
    sel = _load_json(cache_dir / "selected_items.json")
    if sel:
        fetched_at = _iso_from_any(sel.get("fetchedAt"), now_iso)
        items = (sel.get("data") or {}).get("items") or sel.get("items") or []
        for raw in items[:max_per_source]:
            if not isinstance(raw, dict):
                continue
            title = str(raw.get("title") or "").strip()
            if not title:
                continue
            summary = str(raw.get("summary") or raw.get("reason") or "").strip()
            links = raw.get("links") or {}
            src_url = links.get("original") or links.get("aihot") or None
            src_obj = raw.get("source") or {}
            src_name = str(src_obj.get("name") or "aihot_selected").strip()
            raw_sc = float(raw.get("score") or 0.7)
            norm_sc = raw_sc / 100.0 if raw_sc > 1.0 else raw_sc
            strength = round(max(0.45, min(0.95, norm_sc)), 3)
            quality = round(min(1.0, 0.58 + (0.18 if len(summary) >= 30 else 0.05) + (0.14 if src_url else 0.0)), 3)
            out.append({
                "source_type": "event_hub_selected",
                "source_name": f"aihot_selected:{src_name}",
                "source_url": src_url,
                "platform_hint": None,
                "title": title[:180],
                "summary": summary[:400] if summary else None,
                "signal_strength": strength,
                "quality_score": quality,
                "observed_at": _iso_from_any(raw.get("publishedAt"), fetched_at),
            })

    # 3. weibo_hot_raw.json
    wb = _load_json(cache_dir / "weibo_hot_raw.json")
    if wb:
        fetched_at = _iso_from_any(wb.get("fetchedAt"), now_iso)
        realtime = ((wb.get("data") or {}).get("data") or {}).get("realtime") or []
        wb_added = 0
        for raw in realtime:
            if wb_added >= max_per_source:
                break
            if not isinstance(raw, dict):
                continue
            if raw.get("is_ad") or raw.get("ad_channel") or raw.get("promotion"):
                continue
            title = str(raw.get("note") or raw.get("word") or "").strip()
            if not title:
                continue
            hot_num = float(raw.get("num") or raw.get("raw_hot") or 0)
            cat = str(raw.get("category") or "").strip()
            label = str(raw.get("label_name") or raw.get("icon_desc") or "").strip()
            strength = round(min(0.95, 0.45 + min(hot_num, 2_000_000.0) / 4_000_000.0), 3)
            quality = round(min(0.88, 0.48 + (0.12 if hot_num >= 300_000 else 0.04) + (0.10 if cat else 0.0)), 3)
            summary_parts = [p for p in (f"微博热搜 {int(hot_num):,}" if hot_num > 0 else "微博热搜", cat, label) if p]
            out.append({
                "source_type": "event_hub_weibo",
                "source_name": "weibo_hot",
                "source_url": f"https://s.weibo.com/weibo?q={title}",
                "platform_hint": None,
                "title": title[:180],
                "summary": " · ".join(summary_parts),
                "signal_strength": strength,
                "quality_score": quality,
                "observed_at": fetched_at,
            })
            wb_added += 1

    # 4. wechat_channels_hot_raw.json
    wx = _load_json(cache_dir / "wechat_channels_hot_raw.json")
    if wx:
        fetched_at = _iso_from_any(wx.get("fetchedAt"), now_iso)
        idlist = (wx.get("data") or {}).get("idlist") or []
        newslist = (idlist[0].get("newslist") or []) if (isinstance(idlist, list) and idlist and isinstance(idlist[0], dict)) else []
        wx_added = 0
        for raw in newslist:
            if wx_added >= max_per_source:
                break
            if not isinstance(raw, dict):
                continue
            if str(raw.get("articletype") or "") == "560" or str(raw.get("id") or "").startswith("TIP"):
                continue
            title = str(raw.get("title") or "").strip()
            if not title:
                continue
            hot_ev = raw.get("hotEvent") or {}
            hot_score = float(hot_ev.get("hotScore") or raw.get("readCount") or 0)
            abstract = str(raw.get("abstract") or raw.get("nlpContent") or "").strip()
            src_name = str(raw.get("source") or "wechat_channels_hot").strip()
            src_url = raw.get("url") or raw.get("surl") or None
            strength = round(min(0.95, 0.50 + min(hot_score, 10_000_000.0) / 22_000_000.0), 3)
            quality = round(min(0.92, 0.55 + (0.15 if len(abstract) >= 20 else 0.04) + (0.12 if src_url else 0.0)), 3)
            out.append({
                "source_type": "event_hub_wechat_channels",
                "source_name": f"wechat_channels:{src_name}",
                "source_url": src_url,
                "platform_hint": "wechat_channels",
                "title": title[:180],
                "summary": abstract[:400] if abstract else f"微信视频号热点（热度 {int(hot_score):,}）",
                "signal_strength": strength,
                "quality_score": quality,
                "observed_at": _iso_from_any(raw.get("time"), fetched_at),
            })
            wx_added += 1

    # 5. douyin_hot_raw.json
    dy = _load_json(cache_dir / "douyin_hot_raw.json")
    if dy:
        fetched_at = _iso_from_any(dy.get("fetchedAt"), now_iso)
        word_list = (dy.get("data") or {}).get("word_list") or []
        dy_added = 0
        for raw in word_list:
            if dy_added >= max_per_source:
                break
            if not isinstance(raw, dict):
                continue
            title = str(raw.get("word") or "").strip()
            if not title:
                continue
            hot_val = float(raw.get("hot_value") or 0)
            strength = round(min(0.95, 0.48 + min(hot_val, 12_000_000.0) / 25_000_000.0), 3)
            quality = round(min(0.85, 0.48 + (0.14 if hot_val >= 5_000_000 else 0.05)), 3)
            out.append({
                "source_type": "event_hub_douyin",
                "source_name": "douyin_hot",
                "source_url": f"https://www.douyin.com/search/{title}",
                "platform_hint": "douyin",
                "title": title[:180],
                "summary": f"抖音热榜（热度 {int(hot_val):,}）" if hot_val > 0 else "抖音热榜",
                "signal_strength": strength,
                "quality_score": quality,
                "observed_at": fetched_at,
            })
            dy_added += 1

    return out


def ingest_event_hub_signals(
    db: GrowthDB,
    cache_dir: Path,
    *,
    batch_id: Optional[str] = None,
    min_quality_score: float = 0.4,
    max_per_source: int = 15,
) -> SignalIngestionReport:
    """Ingest EventHub cached hot signals (AIHot, Weibo, WeChat Channels, Douyin) into market_signals."""
    from datetime import datetime as _dt, timezone as _tz

    signals = parse_event_hub_cache(cache_dir, max_per_source=max_per_source)
    resolved_batch_id = batch_id or f"sig_eventhub_{_dt.now(_tz.utc).strftime('%Y%m%d_%H%M%S')}"
    return ingest_market_signals(
        db,
        signals,
        batch_id=resolved_batch_id,
        source_name="event_hub_cache",
        min_quality_score=min_quality_score,
    )


def synthesize_opportunities_from_signals(
    db: GrowthDB,
    *,
    as_of_date: str,
    lookback_days: int = 7,
    min_signal_quality: float = 0.55,
    min_opportunity_score: float = 60.0,
    max_opportunities_per_platform: int = 3,
) -> Dict[str, Any]:
    """Transform verified market_signals into traceable content_opportunities linked to tracks."""
    from datetime import datetime as _dt, timedelta as _td
    from .track_discovery_engine import FOUNDATIONAL_TRACK_BY_ID, classify_text_to_track

    ref_dt = _dt.strptime(as_of_date[:10], "%Y-%m-%d")
    cutoff_str = (ref_dt - _td(days=lookback_days)).strftime("%Y-%m-%d")
    expires_at = (ref_dt + _td(days=3)).strftime("%Y-%m-%dT23:59:59Z")

    with db.read_conn() as conn:
        signals = [
            dict(r)
            for r in conn.execute(
                """
                SELECT signal_id, source_type, source_name, source_url, platform_hint,
                       title, summary, signal_strength, quality_score, dedup_hash, observed_at
                FROM market_signals
                WHERE COALESCE(quality_score, 0) >= ?
                  AND substr(observed_at, 1, 10) >= ?
                ORDER BY COALESCE(quality_score, 0) DESC, COALESCE(signal_strength, 0) DESC, signal_id ASC
                """,
                (min_signal_quality, cutoff_str),
            ).fetchall()
        ]
        existing_tracks = {
            r["track_id"]: r["name"]
            for r in conn.execute("SELECT track_id, name FROM tracks").fetchall()
        }

    candidates_by_platform: Dict[str, List[Dict[str, Any]]] = {
        "douyin": [],
        "wechat_channels": [],
        "wechat_mp": [],
        "toutiao": [],
    }
    skipped_unmatched_track = 0
    skipped_below_threshold = 0

    for sig in signals:
        title = str(sig.get("title") or "").strip()
        summary = str(sig.get("summary") or "").strip()
        matched = classify_text_to_track(title, summary)
        if matched is None:
            skipped_unmatched_track += 1
            continue
        track_id, fit_score = matched
        track_cfg = FOUNDATIONAL_TRACK_BY_ID.get(track_id) or {}
        track_name = existing_tracks.get(track_id) or track_cfg.get("name") or track_id
        preferred = tuple(track_cfg.get("preferred_platforms") or ("wechat_mp",))

        hint = sig.get("platform_hint")
        if hint in PLATFORM_SET and hint in preferred:
            target_platform = str(hint)
        else:
            if track_id == "track_ai_hot":
                src_type = str(sig.get("source_type") or "")
                if src_type == "event_hub_selected":
                    target_platform = "toutiao"
                elif src_type in ("event_hub_wechat_channels", "event_hub_weibo"):
                    target_platform = "wechat_channels"
                else:
                    target_platform = "wechat_mp"
            else:
                target_platform = preferred[0]

        strength = float(sig.get("signal_strength") or 0.5)
        quality = float(sig.get("quality_score") or 0.5)
        fresh = _freshness_factor(str(sig.get("observed_at") or as_of_date), as_of_date)

        demand_score = round(min(96.0, max(35.0, (strength * 55.0 + quality * 35.0 + fit_score * 15.0) * fresh)), 2)
        src_type = str(sig.get("source_type") or "")
        if src_type in ("event_hub_weibo", "event_hub_douyin"):
            base_comp = 58.0
        elif src_type == "event_hub_wechat_channels":
            base_comp = 50.0
        else:
            base_comp = 40.0
        competition_score = round(min(90.0, max(20.0, base_comp + (strength - 0.6) * 25.0)), 2)
        overall_score = round(0.65 * demand_score + 0.35 * (100.0 - competition_score), 2)

        if overall_score < min_opportunity_score:
            skipped_below_threshold += 1
            continue

        candidates_by_platform[target_platform].append({
            "signal": sig,
            "track_id": track_id,
            "track_name": track_name,
            "fit_score": fit_score,
            "target_platform": target_platform,
            "demand_score": demand_score,
            "competition_score": competition_score,
            "overall_score": overall_score,
        })

    promoted: List[Dict[str, Any]] = []
    by_platform_counts: Dict[str, int] = {}
    for plat, cands in candidates_by_platform.items():
        cands.sort(key=lambda x: (x["overall_score"], x["fit_score"]), reverse=True)
        selected = cands[:max_opportunities_per_platform]
        by_platform_counts[plat] = len(selected)
        for item in selected:
            sig = item["signal"]
            d_hash = str(sig.get("dedup_hash") or hashlib.sha256(sig["title"].encode("utf-8")).hexdigest())
            need_id = f"need_{d_hash[:12]}"
            opp_id = f"opp_{plat}_{d_hash[:12]}"
            intent = "solve_problem" if item["track_id"] == "track_open_source_tools" else (
                "emotion" if item["track_id"] == "track_emotional_essay" else "curiosity"
            )
            angle = (
                f"[{item['track_name']}] 来源 {sig['source_name']} · "
                f"拟合度 {item['fit_score']:.2f} · {str(sig.get('summary') or '')[:160]}"
            ).strip()
            opp = promote_signals_to_opportunity(
                db,
                need_id=need_id,
                need_title=sig["title"][:160],
                intent_type=intent,
                signal_ids=[sig["signal_id"]],
                opportunity_id=opp_id,
                opportunity_title=sig["title"][:160],
                demand_score=item["demand_score"],
                competition_score=item["competition_score"],
                target_platform=plat,
                angle_summary=angle,
                track_id=item["track_id"],
                track_name=item["track_name"],
                fit_score=item["fit_score"],
                status="candidate",
                expires_at=expires_at,
            )
            promoted.append(opp)

    return {
        "as_of_date": as_of_date,
        "signals_evaluated": len(signals),
        "opportunities_promoted": len(promoted),
        "skipped_unmatched_track": skipped_unmatched_track,
        "skipped_below_threshold": skipped_below_threshold,
        "by_platform": by_platform_counts,
    }
