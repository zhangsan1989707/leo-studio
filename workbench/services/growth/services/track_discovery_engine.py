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


# ---------------------------------------------------------------------------
# Foundational 4-Track Bootstrap & Classification (Growth OS 2.0 Upstream)
# ---------------------------------------------------------------------------

FOUNDATIONAL_TRACKS = (
    {
        "track_id": "track_ai_hot",
        "name": "AI 热点",
        "description": "AI 大模型、科技巨头动态、前沿突破与产业深度热点",
        "lifecycle_stage": "testing",
        "preferred_platforms": ("wechat_mp", "toutiao", "wechat_channels", "douyin"),
        "legacy_aliases": ("ai_frontier", "bigtech_capital", "深度热点", "ai热点"),
        "keywords": (
            "ai", "openai", "gpt", "claude", "anthropic", "gemini", "deepmind",
            "deepseek", "meta", "英伟达", "nvidia", "黄仁勋", "马斯克", "微软",
            "谷歌", "google", "苹果", "apple", "芯片", "算力", "大模型", "模型",
            "智能体", "agent", "机器人", "量子", "电荒", "科技", "发布会", "融资",
            "ftc", "muse", "lyria", "sora", "grok", "llama", "qwen", "千问",
        ),
    },
    {
        "track_id": "track_open_source_tools",
        "name": "开源工具",
        "description": "GitHub 万星开源项目、AI 效率神器、本地部署与实用工具实测",
        "lifecycle_stage": "testing",
        "preferred_platforms": ("douyin", "toutiao", "wechat_mp", "wechat_channels"),
        "legacy_aliases": ("ai_tools", "ai_tools_config", "model_review", "开源工具", "工具实测"),
        "keywords": (
            "开源", "github", "万星", "神器", "平替", "免费", "本地部署", "本地",
            "一键", "mcp", "cli", "sdk", "插件", "工具", "工作流", "自动化",
            "隐私", "白嫖", "代码", "编程", "cursor", "codex", "ollama", "vllm",
            "api", "框架", "脚本", "效率", "ppt", "复刻", "接管", "skydive",
        ),
    },
    {
        "track_id": "track_knowledge_docu",
        "name": "知识纪录片",
        "description": "深度科普、自然与科学机制、硬核知识纪录片与反常识解析",
        "lifecycle_stage": "testing",
        "preferred_platforms": ("wechat_channels", "douyin", "toutiao"),
        "legacy_aliases": ("extreme_science", "history_deep", "docu", "科普百科", "知识纪录片"),
        "keywords": (
            "为什么", "原理", "机制", "科学", "自然", "nature", "science", "人体",
            "大脑", "细胞", "睡眠", "宇宙", "黑洞", "月球", "地球", "演化", "物理",
            "数学", "几何", "实验", "诺贝尔", "中科院", "纪录片", "科普", "真相",
            "反常识", "历史", "帝国", "建筑", "大桥", "小行星", "25号宇宙", "黄金角",
        ),
    },
    {
        "track_id": "track_emotional_essay",
        "name": "情感视觉散文",
        "description": "暗夜暖金视觉散文、生活具象隐喻、治愈系成长与情绪共鸣",
        "lifecycle_stage": "testing",
        "preferred_platforms": ("wechat_channels", "douyin"),
        "legacy_aliases": ("cinematic_essay", "geo_poetry", "情感视觉", "视觉散文"),
        "keywords": (
            "灯塔", "眼泪", "痛快哭", "父母", "想你", "深夜", "夜路", "安静",
            "治愈", "孤独", "失眠", "半夜", "后悔药", "伤口", "逆风", "扎根",
            "成长", "人生", "情绪", "散文", "慢慢", "走远", "放过", "重启",
            "温暖", "陪伴", "告别", "心安", "松弛", "内耗", "微光", "静音",
        ),
    },
)

FOUNDATIONAL_TRACK_BY_ID = {t["track_id"]: t for t in FOUNDATIONAL_TRACKS}


def classify_text_to_track(
    title: str,
    summary: str = "",
    raw_track: str = "",
) -> Optional[tuple[str, float]]:
    """Match a title/summary/legacy-track to one of the 4 foundational tracks.

    Returns `(track_id, fit_score)` in `[0.55, 0.95]` or `None` if no track matches.
    """
    low_raw = (raw_track or "").strip().lower()
    if low_raw:
        for t in FOUNDATIONAL_TRACKS:
            if low_raw == t["track_id"] or low_raw in t["legacy_aliases"]:
                return (t["track_id"], 0.90)

    text = f"{title or ''} {summary or ''}".lower().strip()
    if not text:
        return None

    best_id: Optional[str] = None
    best_hits = 0
    best_score = 0.0
    for t in FOUNDATIONAL_TRACKS:
        hits = 0
        for kw in t["keywords"]:
            if kw in text:
                hits += 1
        if hits > 0:
            bonus = 0.15 if (t["track_id"] == "track_open_source_tools" and hits >= 2) else 0.0
            score = hits + bonus
            if score > best_score:
                best_score = score
                best_hits = hits
                best_id = t["track_id"]

    if best_id is None:
        return None
    fit_score = round(min(0.95, 0.58 + 0.10 * min(best_hits, 4)), 3)
    return (best_id, fit_score)


def _derive_track_lifecycle(states: List[str]) -> str:
    if any(s == "core" for s in states):
        return "scaling"
    if any(s in ("promising", "exploring") for s in states):
        return "testing"
    if all(s == "paused" for s in states):
        return "paused"
    return "discovery"


def bootstrap_foundational_tracks(
    db: GrowthDB,
    *,
    as_of_date: str,
    backfill_contents: bool = True,
    time_window_days: int = 30,
) -> dict:
    """Initialize the 4 foundational tracks and evaluate real per-platform states.

    - Never mutates `content_publications` or `publication_metrics_snapshots`.
    - Only backfills `contents.track_id` when currently NULL and cleanly matched.
    - Evaluates all 4 tracks x 4 platforms strictly against platform-isolated baselines.
    """
    market_repo = MarketRepo(db)

    for t in FOUNDATIONAL_TRACKS:
        market_repo.upsert_track(
            track_id=t["track_id"],
            name=t["name"],
            description=t["description"],
            lifecycle_stage=t["lifecycle_stage"],
        )

    contents_assigned = 0
    if backfill_contents:
        with db.write_tx() as conn:
            rows = conn.execute(
                """
                SELECT content_id, title, asset_type
                FROM contents
                WHERE track_id IS NULL OR TRIM(track_id) = ''
                """
            ).fetchall()
            for r in rows:
                matched = classify_text_to_track(str(r["title"] or ""))
                if matched is not None:
                    tid, _ = matched
                    conn.execute(
                        "UPDATE contents SET track_id = ? WHERE content_id = ?",
                        (tid, r["content_id"]),
                    )
                    contents_assigned += 1

    all_platforms = ("douyin", "wechat_channels", "wechat_mp", "toutiao")
    evaluations: List[dict] = []
    for t in FOUNDATIONAL_TRACKS:
        tid = t["track_id"]
        plat_states: List[str] = []
        for plat in all_platforms:
            ev = evaluate_track_platform_state(
                db,
                track_id=tid,
                platform=plat,
                as_of_date=as_of_date,
                time_window_days=time_window_days,
            )
            plat_states.append(ev.state)
            evaluations.append({
                "track_id": tid,
                "track_name": t["name"],
                "platform": plat,
                "state": ev.state,
                "sample_publications": ev.sample_publications,
                "win_rate": ev.win_rate,
                "baseline_mode": ev.baseline_mode,
            })
        market_repo.upsert_track(
            track_id=tid,
            name=t["name"],
            description=t["description"],
            lifecycle_stage=_derive_track_lifecycle(plat_states),
        )

    return {
        "as_of_date": as_of_date,
        "tracks_upserted": len(FOUNDATIONAL_TRACKS),
        "contents_assigned": contents_assigned,
        "platform_states_evaluated": len(evaluations),
        "evaluations": evaluations,
    }
