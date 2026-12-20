"""S1.5 Tomorrow Plan Decision Engine — decoupled date decisions, platform-level
publish status, real video inventory (video_production_tasks + orphan out/),
enriched hot-topic freshness/matching, and 4-platform manual overrides.

Strictly read-only on Inspiration DB, episodes/, articles/, and out/.
Writes ONLY via GrowthDB ContentRepo when explicit manual actions are invoked.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

ROOT_DIR = Path(__file__).resolve().parents[3]
DEFAULT_GROWTH_DB_PATH = ROOT_DIR / "data" / "growth.sqlite3"
DEFAULT_INSPIRATION_DB_PATH = ROOT_DIR / "data" / "inspiration" / "inspiration.sqlite3"
DEFAULT_AIHOT_CACHE_DIR = ROOT_DIR / "episodes" / ".aihot_cache"

BJT_TZ = timezone(timedelta(hours=8))

ALL_PLATFORMS: Tuple[str, ...] = ("douyin", "wechat_channels", "wechat_mp", "toutiao")

PLATFORM_META: Dict[str, Dict[str, str]] = {
    "douyin": {"name": "抖音", "fullName": "抖音 · 短视频", "color": "#fe2c55"},
    "wechat_channels": {"name": "视频号", "fullName": "微信视频号", "color": "#07c160"},
    "wechat_mp": {"name": "公众号", "fullName": "微信公众号", "color": "#10aeff"},
    "toutiao": {"name": "头条号", "fullName": "今日头条", "color": "#f85959"},
}

# Unified Candidate Classification (S1.5 Spec)
CANDIDATE_STATE_LABELS: Dict[str, str] = {
    "ready": "可直接发布",
    "needs_asset": "待补齐素材",
    "needs_production": "待制作",
    "needs_review": "待人工审核",
    "stale": "待更新",
    "unavailable": "暂不可发",
}

FRESHNESS_LABELS: Dict[str, str] = {
    "fresh": "新鲜热点",
    "fermenting": "持续发酵",
    "fading": "热度退潮",
    "expired": "已过期",
    "unverified": "来源/时效待核实",
}

_EXPERIMENT_DIR_RE = re.compile(
    r"(^|_)(s\d+.*_pair|pair|test|exp|ab|tmp|debug|sandbox)(_|$)",
    re.IGNORECASE,
)
_PAIR_FILE_RE = re.compile(r"-(A|B)\.mp4$", re.IGNORECASE)
_EN_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9._+-]{1,}", re.IGNORECASE)
_ZH_CHUNK_RE = re.compile(r"[\u4e00-\u9fff]{2,}")

_HOT_PLATFORM_HINTS: Dict[str, Tuple[str, ...]] = {
    "douyin": (
        "ai", "开源", "神器", "工具", "免费", "平替", "手机", "视频", "模型",
        "openai", "claude", "gemini", "deepseek", "gpt", "apple", "华为", "小米",
    ),
    "wechat_channels": (
        "科普", "科学", "宇宙", "物理", "心理", "历史", "大脑", "自然", "研究",
        "生物", "ai", "大模型", "claude", "gemini", "openai", "deepseek", "医学",
    ),
    "wechat_mp": (
        "openai", "anthropic", "claude", "google", "gemini", "deepseek", "meta",
        "nvidia", "apple", "微软", "开源", "融资", "发布", "财报", "基准", "研究", "模型",
    ),
    "toutiao": (
        "ai", "openai", "claude", "google", "gemini", "deepseek", "apple", "特斯拉",
        "华为", "小米", "科技", "裁员", "辞职", "价格", "免费", "手机", "汽车",
    ),
}


def _now_bjt(now_bjt: Optional[datetime] = None) -> datetime:
    if now_bjt is None:
        return datetime.now(BJT_TZ)
    if now_bjt.tzinfo is None:
        return now_bjt.replace(tzinfo=BJT_TZ)
    return now_bjt.astimezone(BJT_TZ)


def _parse_iso_dt(raw: Any) -> Optional[datetime]:
    s = str(raw or "").strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=BJT_TZ)
        return dt.astimezone(BJT_TZ)
    except Exception:
        return None


def _norm_slug(raw: Any) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff_-]+", "", str(raw or "").strip().lower())


def _tokenize_title(text: str) -> Set[str]:
    s = str(text or "").strip().lower()
    if not s:
        return set()
    tokens: Set[str] = set()
    for m in _EN_TOKEN_RE.findall(s):
        if len(m) >= 2:
            tokens.add(m)
    for chunk in _ZH_CHUNK_RE.findall(s):
        if len(chunk) <= 2:
            tokens.add(chunk)
        else:
            for i in range(len(chunk) - 1):
                tokens.add(chunk[i : i + 2])
    return tokens


def _jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if inter == 0:
        return 0.0
    return inter / float(len(a | b))


# ── S1.5.1: Exact-Date Growth OS Decisions (Zero Silent Fallback) ────────────

def load_exact_date_decisions(
    target_date_bjt: str,
    *,
    growth_db_path: Optional[Path] = None,
) -> Dict[str, Dict[str, Any]]:
    """Query daily_publish_decisions STRICTLY for `target_date_bjt`.

    Never falls back to MAX(decision_date) / yesterday. Missing platforms are
    explicitly returned with `decisionExists=False`, `decisionAction='not_generated'`.
    """
    db_path = Path(growth_db_path) if growth_db_path else DEFAULT_GROWTH_DB_PATH
    out: Dict[str, Dict[str, Any]] = {}
    for plat in ALL_PLATFORMS:
        out[plat] = {
            "platform": plat,
            "decisionExists": False,
            "decisionDate": None,
            "requestedDate": target_date_bjt,
            "decisionId": None,
            "recommendedCount": None,
            "decisionAction": "not_generated",
            "decisionStatus": "missing",
            "rationaleSummary": f"尚未生成 {target_date_bjt} 决策",
            "hardMax": 2 if plat == "wechat_mp" else 1,
            "globalDailyMax": 4,
            "decisionSource": "missing",
        }

    if not db_path.is_file():
        return out

    conn: Optional[sqlite3.Connection] = None
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT decision_id, decision_date, platform, recommended_count,
                   decision_action, rationale_summary, resource_constraints_json, status
            FROM daily_publish_decisions
            WHERE decision_date = ?
            """,
            (target_date_bjt,),
        ).fetchall()
        for r in rows:
            plat = str(r["platform"])
            if plat not in out:
                continue
            hard_max = out[plat]["hardMax"]
            global_max = 4
            try:
                rc = json.loads(r["resource_constraints_json"] or "{}")
                if isinstance(rc, dict):
                    global_max = int(rc.get("global_daily_max") or 4)
                    p_cfg = (rc.get("platforms") or {}).get(plat) or {}
                    if "hard_max" in p_cfg:
                        hard_max = int(p_cfg["hard_max"])
            except Exception:
                pass
            out[plat] = {
                "platform": plat,
                "decisionExists": True,
                "decisionDate": str(r["decision_date"]),
                "requestedDate": target_date_bjt,
                "decisionId": str(r["decision_id"]),
                "recommendedCount": int(r["recommended_count"]),
                "decisionAction": str(r["decision_action"]),
                "decisionStatus": str(r["status"]),
                "rationaleSummary": str(r["rationale_summary"] or ""),
                "hardMax": hard_max,
                "globalDailyMax": global_max,
                "decisionSource": "growth_os_exact",
            }
    except Exception:
        pass
    finally:
        if conn is not None:
            conn.close()
    return out


# ── S1.5.1: Platform-Level Episode Publish Status & Candidate Classification ─

def classify_episode_for_platform(ep: Dict[str, Any], platform: str) -> Dict[str, Any]:
    """Classify an episode for a specific video platform (`douyin` or `wechat_channels`).

    Key S1.5.1 fixes:
    - Uses per-platform `meta.platforms.<key>.published`, NEVER blocking cross-platform
      solely because `render.outBucket == 'published'`.
    - `render.status == 'stale'` is classified as `stale` (never `ready`).
    - `render.outBucket == 'archived'` is NOT treated as published; unpublished valid MP4
      is classified as `needs_review` with archive note context.
    """
    ep_key = "douyin" if platform == "douyin" else "wechat"
    meta = ep.get("meta") or {}
    plats_meta = meta.get("platforms") or {}
    plat_obj = plats_meta.get(ep_key) or {}
    plat_pub = bool(plat_obj.get("published"))
    plat_sched = bool(plat_obj.get("scheduled"))
    plat_sched_at = str(plat_obj.get("scheduledAt") or "").strip()
    other_key = "wechat" if ep_key == "douyin" else "douyin"
    other_pub = bool((plats_meta.get(other_key) or {}).get("published"))

    render = ep.get("render") or {}
    has_final = bool(render.get("hasFinal"))
    has_cover = bool(render.get("hasCover") or render.get("coverUrl"))
    render_status = str(render.get("status") or "none").lower()
    out_bucket = str(render.get("outBucket") or "pending").lower()
    notes = str(meta.get("notes") or "").strip()

    targets = ep.get("targetPlatforms") or []
    primary = ep.get("primaryPlatform") or ""
    targeted = (primary == ep_key) or (ep_key in targets)

    if plat_pub:
        return {
            "candidateState": "unavailable",
            "candidateStateLabel": CANDIDATE_STATE_LABELS["unavailable"],
            "eligibleForReady": False,
            "reason": f"已在{PLATFORM_META[platform]['name']}发布",
            "crossPlatformEligible": False,
        }

    if not targeted:
        # Cross-platform reuse candidate: unpublished here, targeted elsewhere
        if has_final and render_status == "ready" and out_bucket != "archived":
            return {
                "candidateState": "needs_review",
                "candidateStateLabel": CANDIDATE_STATE_LABELS["needs_review"],
                "eligibleForReady": False,
                "reason": f"主目标平台非{PLATFORM_META[platform]['name']}（已发另一平台={other_pub}），跨平台复用需确认",
                "crossPlatformEligible": True,
            }
        return {
            "candidateState": "unavailable",
            "candidateStateLabel": CANDIDATE_STATE_LABELS["unavailable"],
            "eligibleForReady": False,
            "reason": f"未配置目标平台 {PLATFORM_META[platform]['name']}",
            "crossPlatformEligible": False,
        }

    if not has_final:
        return {
            "candidateState": "needs_production",
            "candidateStateLabel": CANDIDATE_STATE_LABELS["needs_production"],
            "eligibleForReady": False,
            "reason": "尚未渲染最终成片 MP4",
            "crossPlatformEligible": False,
        }

    if render_status == "stale":
        return {
            "candidateState": "stale",
            "candidateStateLabel": CANDIDATE_STATE_LABELS["stale"],
            "eligibleForReady": False,
            "reason": "脚本已更新但成片未重渲（stale），需检查或重新渲染",
            "crossPlatformEligible": False,
        }

    if out_bucket == "archived":
        note_hint = f"（归档说明：{notes[:36]}）" if notes else "（已归档，需人工确认是否启用）"
        return {
            "candidateState": "needs_review",
            "candidateStateLabel": CANDIDATE_STATE_LABELS["needs_review"],
            "eligibleForReady": False,
            "reason": f"本平台未发布但位于归档目录{note_hint}",
            "crossPlatformEligible": False,
        }

    if not has_cover:
        return {
            "candidateState": "needs_asset",
            "candidateStateLabel": CANDIDATE_STATE_LABELS["needs_asset"],
            "eligibleForReady": False,
            "reason": "成片已就绪但缺少封面图",
            "crossPlatformEligible": False,
        }

    if plat_sched:
        return {
            "candidateState": "ready",
            "candidateStateLabel": "已定时",
            "eligibleForReady": True,
            "reason": f"已在{PLATFORM_META[platform]['name']}定时（{plat_sched_at or '定时时间待核实'}）",
            "crossPlatformEligible": other_pub,
        }

    cross_note = f"（另一平台已发，本平台未发，可跨平台发布）" if other_pub else ""
    return {
        "candidateState": "ready",
        "candidateStateLabel": CANDIDATE_STATE_LABELS["ready"],
        "eligibleForReady": True,
        "reason": f"成片与封面均就绪，未在{PLATFORM_META[platform]['name']}发布{cross_note}",
        "crossPlatformEligible": other_pub,
    }


# ── S1.5.2: Video Production Tasks, Orphan out/ Scan & Adopted Topics ────────

def _pick_best_mp4(mp4_files: List[Path], slug: str) -> Tuple[Optional[Path], int]:
    """Select the single best effective MP4 version from a directory."""
    if not mp4_files:
        return None, 0

    def _rank(p: Path) -> Tuple[int, float]:
        name = p.name.lower()
        stem = p.stem.lower()
        # Penalize dry / music_only / raw / temp renders
        if any(bad in name for bad in ("music_only", "_dry", ".tmp", "preview", "mute", "nosound")):
            pri = 1
        elif "voiced" in name or "final" in name:
            pri = 5
        elif stem == slug.lower() or name == "video.mp4":
            pri = 4
        else:
            pri = 3
        try:
            mtime = p.stat().st_mtime
        except OSError:
            mtime = 0.0
        return (pri, mtime)

    ranked = sorted(mp4_files, key=_rank, reverse=True)
    return ranked[0], len(mp4_files)


def _find_cover_in_dir(directory: Path) -> Optional[Path]:
    if not directory.is_dir():
        return None
    for pat in ("cover.png", "cover.jpg", "cover.jpeg", "cover-landscape.png", "cover*.png", "cover*.jpg"):
        matches = sorted(directory.glob(pat))
        if matches:
            return matches[0]
    return None


def _rel_media_url(path: Optional[Path], root_dir: Path) -> Optional[str]:
    if path is None:
        return None
    try:
        rel = path.resolve().relative_to((root_dir / "out").resolve())
        return f"/media/out/{rel.as_posix()}"
    except Exception:
        return None


def load_video_production_candidates(
    *,
    inspiration_db_path: Optional[Path] = None,
    root_dir: Optional[Path] = None,
    existing_episode_slugs: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    """Load video_production_tasks from inspiration.sqlite3 (strictly read-only)."""
    db_path = Path(inspiration_db_path) if inspiration_db_path else DEFAULT_INSPIRATION_DB_PATH
    base_root = Path(root_dir) if root_dir else ROOT_DIR
    seen_ep = {_norm_slug(s) for s in (existing_episode_slugs or set())}

    if not db_path.is_file():
        return []

    items: List[Dict[str, Any]] = []
    conn: Optional[sqlite3.Connection] = None
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='video_production_tasks'"
        ).fetchone()
        if not has_tbl:
            return []

        rows = conn.execute(
            """
            SELECT task_id, slug, title, engine_type, target_platform, source_type,
                   source_ref_id, production_status, technical_qc_status,
                   content_quality_status, publishing_status, latest_run_id,
                   latest_delivery_dir, run_count, updated_at
            FROM video_production_tasks
            ORDER BY updated_at DESC
            """
        ).fetchall()

        for r in rows:
            slug = str(r["slug"] or "").strip()
            norm = _norm_slug(slug)
            if norm and norm in seen_ep:
                # Deduplicate against episodes
                continue

            prod_st = str(r["production_status"] or "").lower()
            qc_st = str(r["technical_qc_status"] or "").lower()
            pub_st = str(r["publishing_status"] or "").lower()
            raw_plat = str(r["target_platform"] or "").strip().lower()
            target_plats: List[str]
            if raw_plat in ("douyin", "wechat_channels"):
                target_plats = [raw_plat]
            elif raw_plat == "all":
                target_plats = ["wechat_channels", "douyin"]
            else:
                target_plats = []

            delivery_rel = str(r["latest_delivery_dir"] or "").strip()
            delivery_dir = (base_root / delivery_rel) if delivery_rel else (base_root / "out" / slug)
            mp4s = list(delivery_dir.glob("*.mp4")) if delivery_dir.is_dir() else []
            if not mp4s and (base_root / "out" / slug).is_dir():
                mp4s = list((base_root / "out" / slug).glob("*.mp4"))
            best_mp4, version_cnt = _pick_best_mp4(mp4s, slug)
            cover_path = _find_cover_in_dir(delivery_dir) or _find_cover_in_dir(base_root / "out" / slug)

            if pub_st == "published":
                state = "unavailable"
                reason = "视频生产任务已标记发布"
            elif qc_st == "failed" or prod_st in ("failed", "cancelled"):
                state = "unavailable"
                reason = f"技术质检失败或任务终止（prod={prod_st}, qc={qc_st}）"
            elif prod_st in ("queued", "running"):
                state = "needs_production"
                reason = f"视频生产任务排队/渲染中（{prod_st}）"
            elif prod_st == "completed" and qc_st == "passed" and pub_st == "unpublished":
                if not best_mp4:
                    state = "needs_asset"
                    reason = "任务已完成但交付目录未找到 MP4 文件"
                elif not target_plats:
                    state = "needs_review"
                    reason = "成片已通过技术 QC，但缺少目标平台信息"
                elif not cover_path:
                    state = "needs_asset"
                    reason = "成片已通过技术 QC，但缺少封面图（cover.png）"
                else:
                    state = "ready"
                    reason = f"视频生产任务已完成且技术 QC 通过（{r['engine_type']} · run {r['run_count'] or 1}）"
            else:
                state = "needs_review"
                reason = f"状态待确认（prod={prod_st}, qc={qc_st}, pub={pub_st}）"

            items.append({
                "source": "video_production_task",
                "taskId": str(r["task_id"]),
                "contentId": f"vpt_{slug or r['task_id']}",
                "slug": slug,
                "title": str(r["title"] or slug),
                "engineType": str(r["engine_type"] or ""),
                "targetPlatforms": target_plats,
                "productionStatus": prod_st,
                "technicalQcStatus": qc_st,
                "contentQualityStatus": str(r["content_quality_status"] or "unreviewed"),
                "publishingStatus": pub_st,
                "deliveryDir": delivery_rel or (f"out/{slug}" if slug else ""),
                "videoPath": str(best_mp4.relative_to(base_root)) if best_mp4 and best_mp4.is_relative_to(base_root) else (str(best_mp4) if best_mp4 else ""),
                "versionCount": version_cnt,
                "hasCover": cover_path is not None,
                "coverUrl": _rel_media_url(cover_path, base_root),
                "candidateState": state,
                "candidateStateLabel": CANDIDATE_STATE_LABELS[state],
                "reason": reason,
                "updatedAt": str(r["updated_at"] or ""),
            })
    except Exception:
        pass
    finally:
        if conn is not None:
            conn.close()
    return items


def scan_orphan_out_videos(
    *,
    root_dir: Optional[Path] = None,
    known_slugs: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    """Scan `out/` for unregistered MP4 directories without touching files.

    Applies strict S1.5.2 classification:
    - Experiment/AB pair/test dirs -> `unavailable` (never in formal ready pool).
    - Deduplicates against `known_slugs` (episodes + video_production_tasks).
    - Picks single best version when multiple MP4s exist.
    """
    base_root = Path(root_dir) if root_dir else ROOT_DIR
    out_dir = base_root / "out"
    known = {_norm_slug(s) for s in (known_slugs or set())}
    if not out_dir.is_dir():
        return []

    results: List[Dict[str, Any]] = []
    for entry in sorted(out_dir.iterdir()):
        if not entry.is_dir():
            continue
        dir_name = entry.name
        if dir_name.startswith(".") or dir_name in ("归档", "已发布", "archive", "published", "tmp"):
            continue
        norm = _norm_slug(dir_name)
        if norm in known:
            continue

        mp4s = sorted(entry.glob("*.mp4"))
        if not mp4s:
            continue

        is_exp_name = bool(_EXPERIMENT_DIR_RE.search(dir_name))
        has_pair_mp4s = any(_PAIR_FILE_RE.search(p.name) for p in mp4s)
        is_experiment = is_exp_name or has_pair_mp4s

        best_mp4, version_cnt = _pick_best_mp4(mp4s, dir_name)
        cover_path = _find_cover_in_dir(entry)

        # Detect platform hints from publish_info files or manifest
        detected_platforms: List[str] = []
        if (entry / "douyin_publish_info.txt").is_file():
            detected_platforms.append("douyin")
        if (entry / "wechat_publish_info.txt").is_file():
            detected_platforms.append("wechat_channels")

        qc_status = "unknown"
        qc_file = entry / "qc_report.json"
        if qc_file.is_file():
            try:
                qc_data = json.loads(qc_file.read_text(encoding="utf-8"))
                qc_status = str(qc_data.get("status") or "unknown").lower()
            except Exception:
                pass

        if is_experiment:
            state = "unavailable"
            reason = "实验组/对照组或测试产物，默认不进入正式发布推荐"
        elif qc_status == "failed":
            state = "unavailable"
            reason = "技术 QC 未通过，不可作为可发布内容"
        elif not detected_platforms:
            state = "needs_review"
            reason = f"本地未注册成片（共 {version_cnt} 个版本），缺少目标平台信息，待人工识别"
        elif not cover_path:
            state = "needs_asset"
            reason = f"本地成片已就绪（{best_mp4.name if best_mp4 else ''}），但缺少封面图"
        elif qc_status == "passed":
            state = "ready"
            reason = f"本地正式成片且技术 QC 通过（精选 {best_mp4.name if best_mp4 else ''}）"
        else:
            state = "needs_review"
            reason = f"本地未注册成片（精选 {best_mp4.name if best_mp4 else ''}，共 {version_cnt} 版），缺 QC 记录，待人工核对"

        results.append({
            "source": "orphan_out",
            "contentId": f"orphan_{dir_name}",
            "slug": dir_name,
            "title": dir_name,
            "isExperiment": is_experiment,
            "targetPlatforms": detected_platforms,
            "videoPath": str(best_mp4.relative_to(base_root)) if best_mp4 and best_mp4.is_relative_to(base_root) else "",
            "selectedFile": best_mp4.name if best_mp4 else "",
            "versionCount": version_cnt,
            "hasCover": cover_path is not None,
            "coverUrl": _rel_media_url(cover_path, base_root),
            "technicalQcStatus": qc_status,
            "candidateState": state,
            "candidateStateLabel": CANDIDATE_STATE_LABELS[state],
            "reason": reason,
        })
    return results


def load_adopted_inspiration_topics(
    *,
    inspiration_db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Read adopted topics from `inspiration_topics` into Layer 3 reserve (`needs_production`)."""
    db_path = Path(inspiration_db_path) if inspiration_db_path else DEFAULT_INSPIRATION_DB_PATH
    if not db_path.is_file():
        return []

    topics: List[Dict[str, Any]] = []
    conn: Optional[sqlite3.Connection] = None
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='inspiration_topics'"
        ).fetchone()
        if not has_tbl:
            return []
        rows = conn.execute(
            """
            SELECT topic_id, insight_id, asset_id, title, summary, target_platform,
                   angle, expected_value, rationale, review_status, reviewed_at, updated_at
            FROM inspiration_topics
            WHERE review_status = 'adopted'
            ORDER BY updated_at DESC
            LIMIT 30
            """
        ).fetchall()
        for r in rows:
            raw_plat = str(r["target_platform"] or "").strip().lower()
            plats = [raw_plat] if raw_plat in ALL_PLATFORMS else []
            topics.append({
                "source": "inspiration_topic",
                "topicId": str(r["topic_id"]),
                "contentId": f"topic_{r['topic_id']}",
                "slug": str(r["topic_id"]),
                "title": str(r["title"] or ""),
                "summary": str(r["summary"] or r["angle"] or "")[:120],
                "targetPlatforms": plats,
                "candidateState": "needs_production",
                "candidateStateLabel": CANDIDATE_STATE_LABELS["needs_production"],
                "reason": str(r["rationale"] or "已采纳的灵感选题，尚无成片，待进入制作"),
                "updatedAt": str(r["updated_at"] or ""),
            })
    except Exception:
        pass
    finally:
        if conn is not None:
            conn.close()
    return topics


# ── S1.5.3: Enriched Hot Topics (Freshness, Source, Dedup, Cross-Platform) ───

def classify_hot_freshness(
    *,
    published_at: Optional[datetime],
    latest_at: Optional[datetime],
    cache_age_hours: Optional[float],
    source_count: int,
    signal_count: int,
    has_source_name: bool,
    now_bjt: datetime,
) -> Tuple[str, str, bool]:
    """Return `(freshnessState, freshnessLabel, highConfidenceBreaking)`.

    Never blindly deletes >48h items if `latestAt` shows active fermentation.
    Items missing source & timestamps are marked `unverified` and never high-confidence.
    """
    if not has_source_name and published_at is None and latest_at is None:
        return "unverified", FRESHNESS_LABELS["unverified"], False

    if cache_age_hours is not None and cache_age_hours > 72.0:
        return "expired", f"{FRESHNESS_LABELS['expired']}（缓存超72h）", False

    ref_latest = latest_at or published_at
    if ref_latest is None:
        return "unverified", FRESHNESS_LABELS["unverified"], False

    latest_age_h = max(0.0, (now_bjt - ref_latest).total_seconds() / 3600.0)
    pub_age_h = (
        max(0.0, (now_bjt - published_at).total_seconds() / 3600.0)
        if published_at is not None
        else latest_age_h
    )

    if latest_age_h > 96.0:
        return "expired", FRESHNESS_LABELS["expired"], False

    # Fermenting: started >24h ago, but still updated recently or multi-source active within 72h
    if pub_age_h > 24.0 and (
        latest_age_h <= 36.0
        or (latest_age_h <= 72.0 and (source_count >= 3 or signal_count >= 3))
    ):
        return "fermenting", FRESHNESS_LABELS["fermenting"], has_source_name

    # Fresh: updated within 24h (or 48h with >=2 sources)
    if latest_age_h <= 24.0 or (latest_age_h <= 48.0 and source_count >= 2):
        return "fresh", FRESHNESS_LABELS["fresh"], has_source_name

    # Fading: 48h–96h window
    if latest_age_h <= 96.0:
        return "fading", FRESHNESS_LABELS["fading"], False

    return "expired", FRESHNESS_LABELS["expired"], False


def _infer_hot_target_platforms(title: str, summary: str, source_tag: str) -> List[str]:
    text = f"{title} {summary}".lower()
    scored: List[Tuple[int, str]] = []
    for plat, kws in _HOT_PLATFORM_HINTS.items():
        hits = sum(1 for kw in kws if kw in text)
        if source_tag == "douyin_hot" and plat == "douyin":
            hits += 2
        if hits > 0:
            scored.append((hits, plat))
    scored.sort(reverse=True)
    if not scored:
        return ["wechat_mp", "toutiao"]
    return [p for _, p in scored[:3]]


def load_enriched_hot_topics(
    *,
    cache_dir: Optional[Path] = None,
    now_bjt: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Load, enrich, classify freshness, and near-duplicate-merge realtime hot topics."""
    cdir = Path(cache_dir) if cache_dir else DEFAULT_AIHOT_CACHE_DIR
    now = _now_bjt(now_bjt)
    raw_items: List[Dict[str, Any]] = []
    cache_health: Dict[str, Any] = {"filesChecked": 0, "staleFiles": [], "latestCacheAgeHours": None}

    if not cdir.is_dir():
        return {"items": [], "cacheHealth": cache_health}

    def _read_cache_file(fname: str) -> Tuple[Optional[Any], Optional[float], str]:
        fp = cdir / fname
        if not fp.is_file():
            return None, None, ""
        cache_health["filesChecked"] += 1
        try:
            mtime = datetime.fromtimestamp(fp.stat().st_mtime, BJT_TZ)
            age_h = max(0.0, (now - mtime).total_seconds() / 3600.0)
            payload = json.loads(fp.read_text(encoding="utf-8"))
            fetched_at_str = str(payload.get("fetchedAt") or "") if isinstance(payload, dict) else ""
            f_dt = _parse_iso_dt(fetched_at_str)
            if f_dt is not None:
                age_h = max(0.0, (now - f_dt).total_seconds() / 3600.0)
            if cache_health["latestCacheAgeHours"] is None or age_h < cache_health["latestCacheAgeHours"]:
                cache_health["latestCacheAgeHours"] = round(age_h, 1)
            if age_h > 48.0:
                cache_health["staleFiles"].append({"file": fname, "ageHours": round(age_h, 1)})
            return payload, age_h, fetched_at_str or mtime.isoformat()
        except Exception:
            return None, None, ""

    # 1. hot_topics.json
    ht_payload, ht_age, ht_fetched = _read_cache_file("hot_topics.json")
    if isinstance(ht_payload, dict):
        inner = ht_payload.get("data") if isinstance(ht_payload.get("data"), dict) else ht_payload
        for it in (inner.get("items") or []):
            if not isinstance(it, dict):
                continue
            title = str(it.get("title") or "").strip()
            if not title:
                continue
            src_obj = it.get("source") if isinstance(it.get("source"), dict) else {}
            src_names = [str(x).strip() for x in (it.get("sourceNames") or []) if str(x).strip()]
            primary_src = str(src_obj.get("name") or (src_names[0] if src_names else "")).strip()
            if primary_src and primary_src not in src_names:
                src_names.insert(0, primary_src)
            links = it.get("links") if isinstance(it.get("links"), dict) else {}
            orig_url = str(links.get("original") or links.get("story") or links.get("aihot") or "").strip()
            latest_raw = str(it.get("latestAt") or "").strip()
            pub_raw = str(it.get("publishedAt") or it.get("firstReportAt") or latest_raw).strip()
            raw_items.append({
                "id": str(it.get("id") or it.get("storyPublicId") or title[:24]),
                "title": title,
                "summary": str(it.get("summary") or "")[:120],
                "sourceTag": "hot_topics",
                "sourceName": primary_src,
                "sourceNames": src_names,
                "sourceCount": int(it.get("sourceCount") or len(src_names) or 1),
                "signalCount": int(it.get("signalCount") or 1),
                "originalUrl": orig_url,
                "publishedAt": pub_raw,
                "latestAt": latest_raw or pub_raw,
                "cacheFetchedAt": ht_fetched,
                "cacheAgeHours": round(ht_age, 1) if ht_age is not None else None,
            })

    # 2. selected_items.json
    si_payload, si_age, si_fetched = _read_cache_file("selected_items.json")
    if isinstance(si_payload, dict):
        inner = si_payload.get("data") if isinstance(si_payload.get("data"), dict) else si_payload
        for it in (inner.get("items") or []):
            if not isinstance(it, dict):
                continue
            title = str(it.get("title") or "").strip()
            if not title:
                continue
            src_obj = it.get("source") if isinstance(it.get("source"), dict) else {}
            primary_src = str(src_obj.get("name") or "").strip()
            links = it.get("links") if isinstance(it.get("links"), dict) else {}
            orig_url = str(links.get("original") or links.get("aihot") or links.get("story") or "").strip()
            pub_raw = str(it.get("publishedAt") or "").strip()
            disc_raw = str(it.get("discoveredAt") or pub_raw).strip()
            raw_items.append({
                "id": str(it.get("id") or title[:24]),
                "title": title,
                "summary": str(it.get("summary") or "")[:120],
                "sourceTag": "selected_items",
                "sourceName": primary_src,
                "sourceNames": [primary_src] if primary_src else [],
                "sourceCount": 1,
                "signalCount": 1,
                "originalUrl": orig_url,
                "publishedAt": pub_raw,
                "latestAt": disc_raw or pub_raw,
                "cacheFetchedAt": si_fetched,
                "cacheAgeHours": round(si_age, 1) if si_age is not None else None,
            })

    # 3. douyin_hot_raw.json (strictly marked unverified when missing source/time)
    dy_payload, dy_age, dy_fetched = _read_cache_file("douyin_hot_raw.json")
    if isinstance(dy_payload, dict):
        inner = dy_payload.get("data") if isinstance(dy_payload.get("data"), dict) else dy_payload
        for it in (inner.get("word_list") or [])[:15]:
            if not isinstance(it, dict):
                continue
            word = str(it.get("word") or "").strip()
            if not word:
                continue
            raw_items.append({
                "id": f"dyhot_{word[:20]}",
                "title": word,
                "summary": f"抖音热榜词条（热度 {it.get('hot_value') or '--'}）",
                "sourceTag": "douyin_hot",
                "sourceName": "",  # raw word list lacks authoritative article source
                "sourceNames": [],
                "sourceCount": 0,
                "signalCount": 1,
                "originalUrl": "",
                "publishedAt": "",
                "latestAt": "",
                "cacheFetchedAt": dy_fetched,
                "cacheAgeHours": round(dy_age, 1) if dy_age is not None else None,
            })

    # Near-duplicate event deduplication across files
    merged: List[Dict[str, Any]] = []
    merged_tokens: List[Set[str]] = []
    for item in raw_items:
        toks = _tokenize_title(item["title"])
        matched_idx: Optional[int] = None
        for idx, existing in enumerate(merged):
            if existing["title"].lower() == item["title"].lower():
                matched_idx = idx
                break
            if _jaccard(toks, merged_tokens[idx]) >= 0.55:
                matched_idx = idx
                break
        if matched_idx is not None:
            ex = merged[matched_idx]
            for sn in item["sourceNames"]:
                if sn and sn not in ex["sourceNames"]:
                    ex["sourceNames"].append(sn)
            if not ex["sourceName"] and item["sourceName"]:
                ex["sourceName"] = item["sourceName"]
            if not ex["originalUrl"] and item["originalUrl"]:
                ex["originalUrl"] = item["originalUrl"]
            if not ex["summary"] and item["summary"]:
                ex["summary"] = item["summary"]
            ex["sourceCount"] = max(ex["sourceCount"], item["sourceCount"], len(ex["sourceNames"]))
            ex["signalCount"] = ex["signalCount"] + item["signalCount"]
            # Keep the most recent latestAt and earliest publishedAt
            ex_l = _parse_iso_dt(ex["latestAt"])
            it_l = _parse_iso_dt(item["latestAt"])
            if it_l and (ex_l is None or it_l > ex_l):
                ex["latestAt"] = item["latestAt"]
            ex_p = _parse_iso_dt(ex["publishedAt"])
            it_p = _parse_iso_dt(item["publishedAt"])
            if it_p and (ex_p is None or it_p < ex_p):
                ex["publishedAt"] = item["publishedAt"]
            ex["mergedCount"] = ex.get("mergedCount", 1) + 1
            merged_tokens[matched_idx] |= toks
        else:
            item["mergedCount"] = 1
            merged.append(item)
            merged_tokens.append(toks)

    # Enrich freshness + target platforms
    enriched: List[Dict[str, Any]] = []
    for item, toks in zip(merged, merged_tokens):
        pub_dt = _parse_iso_dt(item["publishedAt"])
        lat_dt = _parse_iso_dt(item["latestAt"])
        has_src = bool(item["sourceName"] or item["sourceNames"])
        f_state, f_label, high_conf = classify_hot_freshness(
            published_at=pub_dt,
            latest_at=lat_dt,
            cache_age_hours=item.get("cacheAgeHours"),
            source_count=int(item.get("sourceCount") or 0),
            signal_count=int(item.get("signalCount") or 0),
            has_source_name=has_src,
            now_bjt=now,
        )
        t_plats = _infer_hot_target_platforms(item["title"], item["summary"], item["sourceTag"])
        enriched.append({
            **item,
            "freshnessState": f_state,
            "freshnessLabel": f_label,
            "highConfidenceBreaking": high_conf,
            "targetPlatforms": t_plats,
            "_tokens": sorted(toks),
        })

    # Rank: fresh > fermenting > fading > unverified > expired
    order_rank = {"fresh": 4, "fermenting": 3, "fading": 2, "unverified": 1, "expired": 0}
    enriched.sort(
        key=lambda x: (
            order_rank.get(x["freshnessState"], 0),
            1 if x["highConfidenceBreaking"] else 0,
            int(x.get("sourceCount") or 0),
            int(x.get("signalCount") or 0),
        ),
        reverse=True,
    )
    return {"items": enriched, "cacheHealth": cache_health}


def match_hot_topics_to_inventory(
    hot_items: List[Dict[str, Any]],
    ready_inventory: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Match hot topics to local ready inventory and distinguish expedite vs produce_new."""
    inv_tokens: List[Tuple[Dict[str, Any], Set[str]]] = [
        (inv, _tokenize_title(f"{inv.get('title', '')} {inv.get('slug', '')}"))
        for inv in ready_inventory
        if inv.get("candidateState") == "ready"
    ]
    opportunities: List[Dict[str, Any]] = []
    for h in hot_items:
        h_toks = set(h.get("_tokens") or _tokenize_title(h.get("title", "")))
        best_match: Optional[Dict[str, Any]] = None
        best_sim = 0.0
        for inv, i_toks in inv_tokens:
            overlap = len(h_toks & i_toks)
            sim = _jaccard(h_toks, i_toks)
            if (overlap >= 2 and sim >= 0.14) or sim >= 0.25:
                if sim > best_sim:
                    best_sim = sim
                    best_match = inv

        f_state = h["freshnessState"]
        if best_match is not None:
            match_type = "expedite_existing"
            match_label = "已有成片 · 建议插队"
            cand_state = "stale" if f_state == "expired" else "ready"
            action_hint = f"本地已有《{best_match.get('title', '')[:24]}》，建议直接插队发布"
        else:
            match_type = "produce_new"
            match_label = "尚无成片 · 建议制作"
            cand_state = "stale" if f_state == "expired" else "needs_production"
            action_hint = (
                "热点已过期，不建议作为突发新闻制作"
                if f_state == "expired"
                else "本地暂无对应成片，建议交给外部 Agent 制作"
            )

        clean_h = {k: v for k, v in h.items() if k != "_tokens"}
        opportunities.append({
            **clean_h,
            "matchType": match_type,
            "matchLabel": match_label,
            "candidateState": cand_state,
            "candidateStateLabel": CANDIDATE_STATE_LABELS[cand_state],
            "actionHint": action_hint,
            "matchedAsset": {
                "contentId": best_match.get("contentId"),
                "slug": best_match.get("slug"),
                "title": best_match.get("title"),
                "platform": best_match.get("platform"),
                "source": best_match.get("source"),
            }
            if best_match
            else None,
        })
    return opportunities


# ── S1.5.4: Read Manual Plan Overrides from content_platform_targets ─────────

def load_manual_plan_targets(
    target_date_bjt: str,
    *,
    growth_db_path: Optional[Path] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """Load confirmed/planned targets across all 4 platforms for `target_date_bjt`."""
    db_path = Path(growth_db_path) if growth_db_path else DEFAULT_GROWTH_DB_PATH
    by_plat: Dict[str, List[Dict[str, Any]]] = {p: [] for p in ALL_PLATFORMS}
    if not db_path.is_file():
        return by_plat

    conn: Optional[sqlite3.Connection] = None
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        cols = {r[1] for r in conn.execute("PRAGMA table_info(content_platform_targets)").fetchall()}
        has_ext = {"plan_source", "override_action", "override_reason", "confirmed_at", "confirmed_by"}.issubset(cols)
        order_sql = (
            "ORDER BY CASE WHEN t.plan_source = 'manual' THEN 0 ELSE 1 END, "
            "COALESCE(t.priority_score, 0) DESC, t.target_id ASC"
            if has_ext
            else "ORDER BY COALESCE(t.priority_score, 0) DESC, t.target_id ASC"
        )
        rows = conn.execute(
            f"""
            SELECT t.*, c.local_slug, c.title AS content_title, c.asset_type
            FROM content_platform_targets t
            JOIN contents c ON c.content_id = t.content_id
            WHERE t.planned_publish_date = ?
              AND t.target_status IN ('planned', 'queued', 'skipped')
            {order_sql}
            """,
            (target_date_bjt,),
        ).fetchall()
        for r in rows:
            d = dict(r)
            plat = str(d.get("platform") or "")
            if plat not in by_plat:
                continue
            by_plat[plat].append({
                "targetId": d.get("target_id"),
                "contentId": str(d.get("content_id") or ""),
                "slug": str(d.get("local_slug") or ""),
                "title": str(d.get("content_title") or ""),
                "platform": plat,
                "plannedDate": str(d.get("planned_publish_date") or ""),
                "priorityScore": float(d.get("priority_score") or 0.0),
                "targetStatus": str(d.get("target_status") or "planned"),
                "planSource": str(d.get("plan_source") or "system") if has_ext else "system",
                "overrideAction": d.get("override_action") if has_ext else None,
                "overrideReason": d.get("override_reason") if has_ext else None,
                "confirmedAt": d.get("confirmed_at") if has_ext else None,
                "confirmedBy": d.get("confirmed_by") if has_ext else None,
            })
    except Exception:
        pass
    finally:
        if conn is not None:
            conn.close()
    return by_plat


# ── Unified Three-Layer Tomorrow Plan Builder ────────────────────────────────

def build_s15_tomorrow_intelligence(
    *,
    today_bjt: str,
    tomorrow_bjt: str,
    episodes: List[Dict[str, Any]],
    articles: List[Dict[str, Any]],
    toutiao_articles: List[Dict[str, Any]],
    existing_platform_plans: List[Dict[str, Any]],
    growth_db_path: Optional[Path] = None,
    inspiration_db_path: Optional[Path] = None,
    cache_dir: Optional[Path] = None,
    root_dir: Optional[Path] = None,
    now_bjt: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Build the S1.5 three-layer tomorrow decision intelligence payload."""
    today_decisions = load_exact_date_decisions(today_bjt, growth_db_path=growth_db_path)
    tomorrow_decisions = load_exact_date_decisions(tomorrow_bjt, growth_db_path=growth_db_path)
    manual_targets_by_plat = load_manual_plan_targets(tomorrow_bjt, growth_db_path=growth_db_path)

    ep_slugs: Set[str] = {str(ep.get("slug") or ep.get("dirSlug") or "") for ep in episodes}
    vpt_items = load_video_production_candidates(
        inspiration_db_path=inspiration_db_path,
        root_dir=root_dir,
        existing_episode_slugs=ep_slugs,
    )
    known_video_slugs = ep_slugs | {it["slug"] for it in vpt_items if it.get("slug")}
    orphan_items = scan_orphan_out_videos(root_dir=root_dir, known_slugs=known_video_slugs)
    adopted_topics = load_adopted_inspiration_topics(inspiration_db_path=inspiration_db_path)

    # Layer 1 (ready to publish) & Layer 3 (reserve / pending)
    ready_inventory: List[Dict[str, Any]] = []
    reserve_items: List[Dict[str, Any]] = []
    stale_count = 0
    cross_platform_unlocked = 0

    # 1a. Episodes classified per video platform
    for ep in episodes:
        slug = str(ep.get("slug") or ep.get("dirSlug") or "")
        title = str(ep.get("title") or slug)
        render = ep.get("render") or {}
        cover_url = render.get("coverUrl")
        for plat in ("douyin", "wechat_channels"):
            cls = classify_episode_for_platform(ep, plat)
            if cls["crossPlatformEligible"] and cls["eligibleForReady"]:
                cross_platform_unlocked += 1
            entry = {
                "contentId": f"ep_{slug}",
                "slug": slug,
                "title": title,
                "platform": plat,
                "platformName": PLATFORM_META[plat]["name"],
                "platformColor": PLATFORM_META[plat]["color"],
                "kind": "episode",
                "source": "episodes",
                "coverUrl": cover_url,
                "candidateState": cls["candidateState"],
                "candidateStateLabel": cls["candidateStateLabel"],
                "reason": cls["reason"],
                "actionType": "open_episode_publish" if cls["candidateState"] == "ready" else "open_episode_script",
                "actionLabel": "去发布" if cls["candidateState"] == "ready" else "检查剧集",
            }
            if cls["candidateState"] == "ready":
                ready_inventory.append(entry)
            elif cls["candidateState"] == "stale":
                stale_count += 1
                reserve_items.append(entry)
            elif cls["candidateState"] in ("needs_asset", "needs_review"):
                # Only surface targeted or cross-platform actionable items in reserve
                if cls["candidateState"] == "needs_asset" or "归档" in cls["reason"]:
                    reserve_items.append(entry)

    # 1b. Video production tasks (S1.5.2)
    for vt in vpt_items:
        plats = vt.get("targetPlatforms") or ["wechat_channels"]
        for plat in plats:
            if plat not in ("douyin", "wechat_channels"):
                continue
            entry = {
                "contentId": vt["contentId"],
                "slug": vt["slug"],
                "title": vt["title"],
                "platform": plat,
                "platformName": PLATFORM_META[plat]["name"],
                "platformColor": PLATFORM_META[plat]["color"],
                "kind": "video_task",
                "source": "video_production_task",
                "coverUrl": vt.get("coverUrl"),
                "videoPath": vt.get("videoPath"),
                "engineType": vt.get("engineType"),
                "technicalQcStatus": vt.get("technicalQcStatus"),
                "candidateState": vt["candidateState"],
                "candidateStateLabel": vt["candidateStateLabel"],
                "reason": vt["reason"],
                "actionType": "open_video_task",
                "actionLabel": "查看交付成片",
            }
            if vt["candidateState"] == "ready":
                ready_inventory.append(entry)
            elif vt["candidateState"] in ("needs_asset", "needs_production", "needs_review"):
                reserve_items.append(entry)

    # 1c. Orphan out/ formal videos (experiment files excluded from ready & reserve!)
    exp_excluded = 0
    for orp in orphan_items:
        if orp.get("isExperiment"):
            exp_excluded += 1
            continue
        plats = orp.get("targetPlatforms") or ["wechat_channels"]
        plat = plats[0] if plats[0] in ("douyin", "wechat_channels") else "wechat_channels"
        entry = {
            "contentId": orp["contentId"],
            "slug": orp["slug"],
            "title": orp["title"],
            "platform": plat,
            "platformName": PLATFORM_META[plat]["name"],
            "platformColor": PLATFORM_META[plat]["color"],
            "kind": "orphan_video",
            "source": "orphan_out",
            "coverUrl": orp.get("coverUrl"),
            "videoPath": orp.get("videoPath"),
            "versionCount": orp.get("versionCount"),
            "candidateState": orp["candidateState"],
            "candidateStateLabel": orp["candidateStateLabel"],
            "reason": orp["reason"],
            "actionType": "open_orphan_video",
            "actionLabel": "核对本地成片",
        }
        if orp["candidateState"] == "ready":
            ready_inventory.append(entry)
        elif orp["candidateState"] in ("needs_asset", "needs_review"):
            reserve_items.append(entry)

    # 1d. WeChat MP articles & Toutiao articles
    for art in articles:
        am = art.get("meta") or {}
        st = str(am.get("status") or "draft")
        if st in ("published", "archived"):
            continue
        build = art.get("build") or {}
        slug = str(art.get("slug") or "")
        title = str(art.get("title") or slug)
        has_html = bool(build.get("hasHtml"))
        has_cover = bool(build.get("hasCover") or build.get("coverUrl"))
        scheduled_at = str(am.get("scheduledAtBjt") or "").strip()
        if st == "scheduled":
            c_state = "ready"
            reason = f"已在公众号定时（{scheduled_at or '定时时间待核实'}）"
        elif st == "draft_pushed" or (has_html and has_cover):
            c_state = "ready"
            reason = "已推草稿箱/排版与封面就绪，可直接群发"
        elif has_html and not has_cover:
            c_state = "needs_asset"
            reason = "HTML 已生成但缺少封面图"
        else:
            c_state = "needs_production"
            reason = "公众号草稿尚未完成排版构建"
        entry = {
            "contentId": f"mp_{slug}",
            "slug": slug,
            "title": title,
            "platform": "wechat_mp",
            "platformName": PLATFORM_META["wechat_mp"]["name"],
            "platformColor": PLATFORM_META["wechat_mp"]["color"],
            "kind": "article",
            "source": "articles",
            "coverUrl": build.get("coverUrl"),
            "candidateState": c_state,
            "candidateStateLabel": "已定时" if st == "scheduled" else CANDIDATE_STATE_LABELS[c_state],
            "reason": reason,
            "actionType": "open_article_publish" if c_state == "ready" else "open_article_edit",
            "actionLabel": "去群发" if c_state == "ready" else "去编辑",
        }
        if c_state == "ready":
            ready_inventory.append(entry)
        else:
            reserve_items.append(entry)

    for tt in toutiao_articles:
        tm = tt.get("meta") or {}
        st = str(tm.get("status") or "draft")
        if st in ("published", "archived"):
            continue
        slug = str(tt.get("slug") or "")
        title = str(tt.get("title") or slug)
        has_bundle = bool(tt.get("hasBundle"))
        scheduled_at = str(tm.get("scheduledAtBjt") or "").strip()
        c_state = "ready" if (has_bundle or st == "scheduled") else "needs_asset"
        if st == "scheduled":
            tt_reason = f"已在头条定时（{scheduled_at or '定时时间待核实'}）"
        else:
            tt_reason = "头条发布包已就绪" if has_bundle else "缺少头条发布包或封面"
        entry = {
            "contentId": f"tt_{slug}",
            "slug": slug,
            "title": title,
            "platform": "toutiao",
            "platformName": PLATFORM_META["toutiao"]["name"],
            "platformColor": PLATFORM_META["toutiao"]["color"],
            "kind": "toutiao",
            "source": "toutiao_articles",
            "coverUrl": tt.get("coverUrl"),
            "candidateState": c_state,
            "candidateStateLabel": "已定时" if st == "scheduled" else CANDIDATE_STATE_LABELS[c_state],
            "reason": tt_reason,
            "actionType": "open_toutiao",
            "actionLabel": "去头条工作台",
        }
        if c_state == "ready":
            ready_inventory.append(entry)
        else:
            reserve_items.append(entry)

    # 1e. Adopted inspiration topics -> strictly Layer 3 reserve (`needs_production`)
    for tp in adopted_topics:
        plat = tp["targetPlatforms"][0] if tp.get("targetPlatforms") else "wechat_channels"
        reserve_items.append({
            "contentId": tp["contentId"],
            "slug": tp["slug"],
            "title": tp["title"],
            "platform": plat,
            "platformName": PLATFORM_META.get(plat, PLATFORM_META["wechat_channels"])["name"],
            "platformColor": PLATFORM_META.get(plat, PLATFORM_META["wechat_channels"])["color"],
            "kind": "inspiration_topic",
            "source": "inspiration_topic",
            "coverUrl": None,
            "candidateState": "needs_production",
            "candidateStateLabel": CANDIDATE_STATE_LABELS["needs_production"],
            "reason": tp["reason"],
            "actionType": "create_episode",
            "actionLabel": "去制作",
        })

    # Layer 1 assembly: merge manual confirmed targets (never overwritten!) + system top ready picks
    plan_by_plat = {p.get("platform"): p for p in existing_platform_plans}
    recommended_publish: List[Dict[str, Any]] = []
    ready_by_plat: Dict[str, List[Dict[str, Any]]] = {p: [] for p in ALL_PLATFORMS}
    for inv in ready_inventory:
        ready_by_plat.setdefault(inv["platform"], []).append(inv)

    for plat in ALL_PLATFORMS:
        t_dec = tomorrow_decisions[plat]
        manual_rows = manual_targets_by_plat.get(plat) or []
        skipped_ids = {m["contentId"] for m in manual_rows if m["targetStatus"] == "skipped"}
        skipped_slugs = {m["slug"] for m in manual_rows if m["targetStatus"] == "skipped" and m["slug"]}
        seen_ids: Set[str] = set()

        # First: manually confirmed / expedited targets for tomorrow (strictly preserved)
        for m in manual_rows:
            if m["targetStatus"] not in ("planned", "queued"):
                continue
            if m["planSource"] != "manual":
                continue
            # Try to enrich from ready_inventory
            matched_inv = next(
                (
                    inv
                    for inv in ready_by_plat.get(plat, [])
                    if inv["contentId"] == m["contentId"]
                    or (m["slug"] and inv["slug"] == m["slug"])
                ),
                None,
            )
            seen_ids.add(m["contentId"])
            if matched_inv:
                seen_ids.add(matched_inv["contentId"])
            recommended_publish.append({
                "contentId": m["contentId"],
                "slug": (matched_inv or {}).get("slug") or m["slug"],
                "title": (matched_inv or {}).get("title") or m["title"] or m["contentId"],
                "platform": plat,
                "platformName": PLATFORM_META[plat]["name"],
                "platformColor": PLATFORM_META[plat]["color"],
                "kind": (matched_inv or {}).get("kind") or "episode",
                "source": (matched_inv or {}).get("source") or "content_platform_targets",
                "coverUrl": (matched_inv or {}).get("coverUrl"),
                "candidateState": (matched_inv or {}).get("candidateState") or "ready",
                "candidateStateLabel": (matched_inv or {}).get("candidateStateLabel") or CANDIDATE_STATE_LABELS["ready"],
                "planSource": "manual",
                "overrideAction": m.get("overrideAction") or "adopt",
                "overrideReason": m.get("overrideReason") or "",
                "confirmedAt": m.get("confirmedAt"),
                "confirmedBy": m.get("confirmedBy"),
                "priorityScore": m.get("priorityScore"),
                "decisionDate": t_dec["decisionDate"],
                "decisionExists": t_dec["decisionExists"],
                "reason": m.get("overrideReason") or (
                    "人工插队确认明日发布" if m.get("overrideAction") == "expedite" else "人工已确认明日发布（不受自动推荐覆盖）"
                ),
                "actionType": (matched_inv or {}).get("actionType") or "open_episode_publish",
                "actionLabel": (matched_inv or {}).get("actionLabel") or "去发布",
            })

        # Second: system recommendations (up to tomorrow's recommended_count or 1 ready preview if decision not yet generated)
        rec_limit = t_dec["recommendedCount"] if t_dec["decisionExists"] else 1
        if rec_limit is None:
            rec_limit = 1
        # Prioritize video_production_tasks completed items + existing primary from brief.py
        plat_ready = [
            inv
            for inv in ready_by_plat.get(plat, [])
            if inv["contentId"] not in seen_ids
            and inv["contentId"] not in skipped_ids
            and inv["slug"] not in skipped_slugs
        ]
        # Keep brief.py primary first if it's truly ready (not stale!)
        brief_primary_slug = str(((plan_by_plat.get(plat) or {}).get("primary") or {}).get("slug") or "")
        plat_ready.sort(
            key=lambda x: (
                2 if x["slug"] and x["slug"] == brief_primary_slug else (1 if x["source"] == "video_production_task" else 0)
            ),
            reverse=True,
        )

        # If tomorrow decision is explicitly hold_zero, do not auto-push system items into Layer 1
        if t_dec["decisionExists"] and t_dec["decisionAction"] == "hold_zero":
            continue

        remaining_slots = max(0, rec_limit - sum(1 for r in recommended_publish if r["platform"] == plat))
        # Always surface newly discovered ready video_production_tasks (e.g. ruyao-tianqing, luck-engineering)
        for inv in plat_ready[: max(remaining_slots, 2 if plat == "wechat_channels" and any(x["source"] == "video_production_task" for x in plat_ready) else remaining_slots)]:
            recommended_publish.append({
                **inv,
                "planSource": "system",
                "overrideAction": None,
                "overrideReason": "",
                "confirmedAt": None,
                "confirmedBy": None,
                "priorityScore": 85.0,
                "decisionDate": t_dec["decisionDate"],
                "decisionExists": t_dec["decisionExists"],
            })
            seen_ids.add(inv["contentId"])

    # Layer 2: Hot topic opportunities (S1.5.3)
    hot_bundle = load_enriched_hot_topics(cache_dir=cache_dir, now_bjt=now_bjt)
    hot_opportunities = match_hot_topics_to_inventory(hot_bundle["items"], ready_inventory)

    missing_tomorrow_count = sum(1 for p in ALL_PLATFORMS if not tomorrow_decisions[p]["decisionExists"])
    missing_today_count = sum(1 for p in ALL_PLATFORMS if not today_decisions[p]["decisionExists"])

    return {
        "todayDateBjt": today_bjt,
        "tomorrowDateBjt": tomorrow_bjt,
        "todayDecisions": today_decisions,
        "tomorrowDecisions": tomorrow_decisions,
        "todayDecisionMissingCount": missing_today_count,
        "tomorrowDecisionMissingCount": missing_tomorrow_count,
        "tomorrowDecisionStatusLabel": (
            f"尚未生成明日决策（{tomorrow_bjt}）"
            if missing_tomorrow_count == len(ALL_PLATFORMS)
            else (f"部分平台尚未生成明日决策（缺 {missing_tomorrow_count} 个）" if missing_tomorrow_count > 0 else f"已生成明日决策（{tomorrow_bjt}）")
        ),
        "layers": {
            "recommendedPublish": recommended_publish,
            "hotOpportunities": hot_opportunities[:20],
            "contentReserve": reserve_items[:30],
        },
        "hotCacheHealth": hot_bundle["cacheHealth"],
        "inventoryAuditSummary": {
            "readyTotal": len(ready_inventory),
            "readyByPlatform": {p: len(ready_by_plat.get(p, [])) for p in ALL_PLATFORMS},
            "videoProductionTasksTotal": len(vpt_items),
            "videoProductionTasksReady": sum(1 for x in vpt_items if x["candidateState"] == "ready"),
            "orphanOutTotal": len(orphan_items),
            "orphanOutExperimentExcluded": exp_excluded,
            "adoptedTopicsReserve": len(adopted_topics),
            "staleVideosFlagged": stale_count,
            "crossPlatformUnlocked": cross_platform_unlocked,
        },
    }
