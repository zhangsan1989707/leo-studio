"""Clean viral_scorer calibration re-audit using strictly matched GrowthDB records (S1.4).

Eliminates the 4-gram fuzzy matching pollution identified in S1.1 by scoring ONLY
publications with `match_confidence = 'exact'` and `content_id IS NOT NULL`.
Never modifies legacy `out/analytics/daily_diagnosis.json`.
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..db import GrowthDB


@dataclass(frozen=True)
class PlatformCalibrationResult:
    platform: str
    sample_size: int
    min_sample_size: int
    spearman_rho: Optional[float]
    status: str  # 'insufficient_sample' | 'effective' | 'weak' | 'ineffective'
    legacy_polluted_rho: Optional[float]
    legacy_polluted_n: Optional[int]
    delta_rho: Optional[float]
    note: str


@dataclass
class CalibrationAuditReport:
    results: Dict[str, PlatformCalibrationResult] = field(default_factory=dict)


def _rank_average_ties(values: List[float]) -> List[float]:
    n = len(values)
    indexed = sorted(enumerate(values), key=lambda x: x[1])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg_rank
        i = j + 1
    return ranks


def compute_spearman_rho(pairs: List[Tuple[float, float]]) -> Optional[float]:
    """Compute tie-adjusted Spearman rank correlation coefficient in pure Python."""
    n = len(pairs)
    if n < 2:
        return None
    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    rx = _rank_average_ties(xs)
    ry = _rank_average_ties(ys)

    mean_x = sum(rx) / n
    mean_y = sum(ry) / n
    num = sum((a - mean_x) * (b - mean_y) for a, b in zip(rx, ry))
    den_x = math.sqrt(sum((a - mean_x) ** 2 for a in rx))
    den_y = math.sqrt(sum((b - mean_y) ** 2 for b in ry))
    if den_x == 0.0 or den_y == 0.0:
        return None
    return round(num / (den_x * den_y), 4)


def _classify_calibration(rho: Optional[float], n: int, min_n: int) -> str:
    if n < min_n or rho is None:
        return "insufficient_sample"
    if rho >= 0.35:
        return "effective"
    if rho >= 0.15:
        return "weak"
    return "ineffective"


def _load_legacy_calibration(repo_root: Path) -> Dict[str, Dict[str, Any]]:
    diag_path = repo_root / "out" / "analytics" / "daily_diagnosis.json"
    if not diag_path.is_file():
        return {}
    try:
        data = json.loads(diag_path.read_text(encoding="utf-8"))
        return dict(data.get("scorerCalibration") or {})
    except Exception:
        return {}


def run_clean_calibration_audit(
    db: GrowthDB,
    repo_root: Path,
    *,
    min_sample_size: int = 5,
) -> CalibrationAuditReport:
    """Re-evaluate viral_scorer pre-publish prediction accuracy strictly on exact-matched samples."""
    root = Path(repo_root).resolve()
    import importlib.util

    scorer_path = root / "scripts" / "core" / "viral_scorer.py"
    spec = importlib.util.spec_from_file_location("_growth_viral_scorer", scorer_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load viral_scorer from {scorer_path}")
    scorer_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scorer_mod)
    score_episode_script = scorer_mod.score_episode_script

    legacy_cal = _load_legacy_calibration(root)
    report = CalibrationAuditReport()

    for platform in ("douyin", "wechat_channels"):
        with db.read_conn() as conn:
            rows = conn.execute(
                """
                SELECT
                    p.pub_id,
                    c.metadata_json,
                    (
                        SELECT s.views
                        FROM publication_metrics_snapshots s
                        WHERE s.pub_id = p.pub_id AND s.views IS NOT NULL
                        ORDER BY s.captured_at DESC, s.snapshot_id DESC
                        LIMIT 1
                    ) AS latest_views
                FROM content_publications p
                JOIN contents c
                  ON p.content_id = c.content_id
                WHERE p.platform = ?
                  AND p.match_confidence = 'exact'
                  AND p.content_id IS NOT NULL
                """,
                (platform,),
            ).fetchall()

        pairs: List[Tuple[float, float]] = []
        for row in rows:
            if row["latest_views"] is None or not row["metadata_json"]:
                continue
            try:
                meta = json.loads(row["metadata_json"])
                src_rel = meta.get("source_path")
                if not src_rel:
                    continue
                script_path = root / src_rel
                if not script_path.is_file():
                    continue
                script_data = json.loads(script_path.read_text(encoding="utf-8"))
                pre_score = score_episode_script(script_data).get("overall")
                if pre_score is not None:
                    pairs.append((float(pre_score), float(row["latest_views"])))
            except Exception:
                continue

        n = len(pairs)
        rho = compute_spearman_rho(pairs) if n >= min_sample_size else None
        status = _classify_calibration(rho, n, min_sample_size)

        leg = legacy_cal.get(platform) or {}
        leg_rho = leg.get("spearmanRho")
        leg_n = leg.get("sampleSize")
        delta = (
            round(rho - float(leg_rho), 4)
            if (rho is not None and leg_rho is not None)
            else None
        )

        note = (
            f"Clean exact-match Spearman ρ={rho} (n={n}) -> {status}"
            if rho is not None
            else f"Insufficient exact-match sample (n={n} < {min_sample_size})"
        )
        report.results[platform] = PlatformCalibrationResult(
            platform=platform,
            sample_size=n,
            min_sample_size=min_sample_size,
            spearman_rho=rho,
            status=status,
            legacy_polluted_rho=float(leg_rho) if leg_rho is not None else None,
            legacy_polluted_n=int(leg_n) if leg_n is not None else None,
            delta_rho=delta,
            note=note,
        )

    return report
