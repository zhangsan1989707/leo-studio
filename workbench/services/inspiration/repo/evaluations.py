"""Repository & service layer for EventHub Topic Evaluations (`topic_evaluations`).

Responsibilities:
- Manage lightweight topic evaluations from EventHub, manual creation, or legacy IDEAS.md archives.
- Enforce 6-dimension known/unknown scoring with coverage_ratio & confidence_level.
- Preserve AI/rule baseline (`ai_score`, `ai_breakdown_json`) alongside human overrides
  (`final_score`, `score_breakdown_json`, `reviewer_adjustments_json`).
- Record every scoring/import/adjustment/status/promotion event in append-only
  `topic_evaluation_revisions`.
- Export zero-paid-API Prompt Packs for external Agents (Gemini / Claude / Antigravity)
  and validate/import structured JSON analyses with full provenance.
- Idempotently promote approved evaluations into Inspiration Hub (`inspiration_assets` ->
  `inspiration_insights` -> `inspiration_topics`), keeping `inspiration_topics` as the
  sole candidate-topic master table.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

try:
    from workbench.services.scoring import (
        SIX_DIM_KEYS,
        evaluate_topic_6dim,
        load_evaluation_weights,
        recalculate_6dim_from_breakdown,
    )
except ModuleNotFoundError:
    from services.scoring import (
        SIX_DIM_KEYS,
        evaluate_topic_6dim,
        load_evaluation_weights,
        recalculate_6dim_from_breakdown,
    )

from ..db import InspirationDB
from .assets import utc_now_iso
from .topics import TopicRepo

VALID_SOURCE_TYPES = ("event_hub", "manual", "legacy_ideas_md", "inspiration_topic")
VALID_EVAL_STATUSES = ("pending", "pending_review", "approved", "promoted", "discarded", "archived")
IMPORT_SCHEMA_VERSION = "topic_eval_import_v1"
PROMPT_PACK_VERSION = "topic_eval_prompt_v1"


def _loads_json(raw: Any, fallback: Any) -> Any:
    if raw is None or raw == "":
        return fallback
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(str(raw))
    except (json.JSONDecodeError, TypeError):
        return fallback


def _dumps_json(val: Any) -> Optional[str]:
    if val is None:
        return None
    return json.dumps(val, ensure_ascii=False)


class TopicEvaluationRepo:
    def __init__(self, db: InspirationDB) -> None:
        self.db = db

    def _table_exists(self, conn) -> bool:
        return (
            conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='topic_evaluations'"
            ).fetchone()
            is not None
        )

    def _hydrate_row(self, row: Any) -> Dict[str, Any]:
        d = dict(row)
        d["score_breakdown"] = _loads_json(d.pop("score_breakdown_json", None), {})
        d["ai_breakdown"] = _loads_json(d.pop("ai_breakdown_json", None), {})
        d["score_evidence"] = _loads_json(d.pop("score_evidence_json", None), {})
        d["recommended_angles"] = _loads_json(d.pop("recommended_angles_json", None), [])
        d["reviewer_adjustments"] = _loads_json(d.pop("reviewer_adjustments_json", None), {})
        d["legacy_score_card"] = _loads_json(d.pop("legacy_score_card_json", None), None)
        return d

    def _append_revision(
        self,
        conn,
        *,
        evaluation_id: str,
        revision_type: str,
        actor: str,
        score_version: str,
        score_value: Optional[float],
        coverage_ratio: Optional[float],
        confidence_level: Optional[str],
        breakdown: Any,
        provider: Optional[str] = None,
        model_name: Optional[str] = None,
        note: Optional[str] = None,
        created_at: Optional[str] = None,
    ) -> str:
        rev_id = f"rev_{uuid.uuid4().hex[:12]}"
        ts = created_at or utc_now_iso()
        conn.execute(
            """
            INSERT INTO topic_evaluation_revisions (
                revision_id, evaluation_id, revision_type, actor,
                provider, model_name, score_version, score_value,
                coverage_ratio, confidence_level, breakdown_json, note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rev_id,
                evaluation_id,
                revision_type,
                actor.strip() or "system",
                provider,
                model_name,
                score_version,
                score_value,
                coverage_ratio,
                confidence_level,
                _dumps_json(breakdown),
                note,
                ts,
            ),
        )
        return rev_id

    # ── Reads ─────────────────────────────────────────────────────────────

    def list_evaluations(
        self,
        *,
        status: Optional[str] = None,
        source_type: Optional[str] = None,
        target_platform: Optional[str] = None,
        account_positioning: Optional[str] = None,
        high_potential_only: bool = False,
        search: Optional[str] = None,
        sort_by: str = "score",
        limit: int = 100,
        offset: int = 0,
    ) -> Dict[str, Any]:
        weights_cfg = load_evaluation_weights()
        high_threshold = float(
            (weights_cfg.get("thresholds") or {}).get("high_potential_score", 78)
        )
        lim = max(1, min(300, int(limit)))
        off = max(0, int(offset))

        with self.db.read_conn() as conn:
            if not self._table_exists(conn):
                return {
                    "items": [],
                    "total": 0,
                    "summary": {
                        "pending": 0,
                        "pending_review": 0,
                        "high_potential": 0,
                        "approved": 0,
                        "promoted": 0,
                        "discarded": 0,
                        "archived": 0,
                        "this_week": 0,
                    },
                    "weights_config": weights_cfg,
                    "needs_migration": True,
                }

            week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
            summary_row = conn.execute(
                """
                SELECT
                    SUM(CASE WHEN evaluation_status = 'pending' THEN 1 ELSE 0 END) AS pending,
                    SUM(CASE WHEN evaluation_status = 'pending_review' THEN 1 ELSE 0 END) AS pending_review,
                    SUM(CASE WHEN evaluation_status IN ('pending', 'pending_review', 'approved')
                              AND final_score IS NOT NULL AND final_score >= ? THEN 1 ELSE 0 END) AS high_potential,
                    SUM(CASE WHEN evaluation_status = 'approved' THEN 1 ELSE 0 END) AS approved,
                    SUM(CASE WHEN evaluation_status = 'promoted' THEN 1 ELSE 0 END) AS promoted,
                    SUM(CASE WHEN evaluation_status = 'discarded' THEN 1 ELSE 0 END) AS discarded,
                    SUM(CASE WHEN evaluation_status = 'archived' THEN 1 ELSE 0 END) AS archived,
                    SUM(CASE WHEN evaluation_status != 'archived' AND created_at >= ? THEN 1 ELSE 0 END) AS this_week
                FROM topic_evaluations
                """,
                (high_threshold, week_ago),
            ).fetchone()
            summary = {k: int(summary_row[k] or 0) for k in summary_row.keys()}

            clauses: List[str] = []
            params: List[Any] = []
            if status and status != "all":
                if status == "high_potential":
                    clauses.append(
                        "e.evaluation_status IN ('pending', 'pending_review', 'approved') AND e.final_score IS NOT NULL AND e.final_score >= ?"
                    )
                    params.append(high_threshold)
                elif status == "active":
                    clauses.append("e.evaluation_status NOT IN ('archived', 'discarded')")
                else:
                    clauses.append("e.evaluation_status = ?")
                    params.append(status.strip())
            if source_type:
                clauses.append("e.source_type = ?")
                params.append(source_type.strip())
            if target_platform:
                clauses.append("e.target_platform = ?")
                params.append(target_platform.strip())
            if account_positioning:
                clauses.append("e.account_positioning = ?")
                params.append(account_positioning.strip())
            if high_potential_only:
                clauses.append("e.final_score IS NOT NULL AND e.final_score >= ?")
                params.append(high_threshold)
            if search and search.strip():
                kw = f"%{search.strip()}%"
                clauses.append("(e.title LIKE ? OR COALESCE(e.summary, '') LIKE ? OR COALESCE(e.source_platform, '') LIKE ?)")
                params.extend([kw, kw, kw])

            where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            total = int(
                conn.execute(f"SELECT COUNT(*) FROM topic_evaluations e {where}", params).fetchone()[0]
            )

            if sort_by == "updated":
                order_sql = "ORDER BY e.updated_at DESC, e.evaluation_id ASC"
            elif sort_by == "coverage":
                order_sql = "ORDER BY e.coverage_ratio DESC, COALESCE(e.final_score, -1) DESC, e.updated_at DESC"
            else:
                order_sql = (
                    "ORDER BY CASE e.evaluation_status "
                    "WHEN 'approved' THEN 0 WHEN 'pending_review' THEN 1 WHEN 'pending' THEN 2 "
                    "WHEN 'promoted' THEN 3 WHEN 'discarded' THEN 4 ELSE 5 END, "
                    "COALESCE(e.final_score, -1) DESC, e.updated_at DESC"
                )

            rows = conn.execute(
                f"""
                SELECT e.*,
                       t.review_status AS linked_topic_status,
                       t.title AS linked_topic_title,
                       (SELECT COUNT(*) FROM video_production_tasks v WHERE v.topic_id = e.topic_id) AS linked_video_task_count
                FROM topic_evaluations e
                LEFT JOIN inspiration_topics t ON t.topic_id = e.topic_id
                {where}
                {order_sql}
                LIMIT ? OFFSET ?
                """,
                [*params, lim, off],
            ).fetchall()

            return {
                "items": [self._hydrate_row(r) for r in rows],
                "total": total,
                "limit": lim,
                "offset": off,
                "summary": summary,
                "weights_config": weights_cfg,
                "needs_migration": False,
            }

    def get_evaluation(self, evaluation_id: str) -> Optional[Dict[str, Any]]:
        with self.db.read_conn() as conn:
            if not self._table_exists(conn):
                return None
            row = conn.execute(
                """
                SELECT e.*,
                       t.review_status AS linked_topic_status,
                       t.title AS linked_topic_title,
                       (SELECT COUNT(*) FROM video_production_tasks v WHERE v.topic_id = e.topic_id) AS linked_video_task_count
                FROM topic_evaluations e
                LEFT JOIN inspiration_topics t ON t.topic_id = e.topic_id
                WHERE e.evaluation_id = ?
                """,
                (evaluation_id,),
            ).fetchone()
            if row is None:
                return None
            ev = self._hydrate_row(row)
            revs = [
                {
                    **dict(r),
                    "breakdown": _loads_json(r["breakdown_json"], None),
                }
                for r in conn.execute(
                    """
                    SELECT * FROM topic_evaluation_revisions
                    WHERE evaluation_id = ?
                    ORDER BY created_at DESC, rowid DESC
                    """,
                    (evaluation_id,),
                ).fetchall()
            ]
            for rev in revs:
                rev.pop("breakdown_json", None)

            linked_topic = None
            if ev.get("topic_id"):
                t_row = conn.execute(
                    "SELECT * FROM inspiration_topics WHERE topic_id = ?",
                    (ev["topic_id"],),
                ).fetchone()
                if t_row is not None:
                    linked_topic = dict(t_row)

            return {
                "evaluation": ev,
                "revisions": revs,
                "linked_topic": linked_topic,
                "weights_config": load_evaluation_weights(),
            }

    # ── Create / Re-evaluate / Human Adjust / Status ──────────────────────

    def create_or_get_evaluation(
        self,
        *,
        title: str,
        source_type: str = "event_hub",
        source_id: Optional[str] = None,
        summary: str = "",
        source_platform: str = "",
        source_url: str = "",
        heat_text: str = "",
        account_positioning: str = "",
        content_track: str = "",
        target_platform: str = "",
        recommended_angles: Optional[List[str]] = None,
        actor: str = "local_rule",
    ) -> Dict[str, Any]:
        clean_title = str(title or "").strip()
        if not clean_title:
            raise ValueError("title 不能为空")
        st = (source_type or "event_hub").strip()
        if st not in VALID_SOURCE_TYPES:
            raise ValueError(f"不支持的 source_type: {st}")

        if source_id and str(source_id).strip():
            sid = str(source_id).strip()
        else:
            digest = hashlib.sha256(
                f"{st}|{source_platform}|{source_url}|{clean_title}".encode("utf-8")
            ).hexdigest()[:16]
            sid = f"{st}_{digest}"

        with self.db.read_conn() as conn:
            existing = conn.execute(
                "SELECT evaluation_id FROM topic_evaluations WHERE source_type = ? AND source_id = ?",
                (st, sid),
            ).fetchone()
            if existing is not None:
                detail = self.get_evaluation(str(existing["evaluation_id"]))
                return {"created": False, "evaluation": detail["evaluation"] if detail else None}

        scored = evaluate_topic_6dim(
            title=clean_title,
            summary=summary,
            source_platform=source_platform,
            source_url=source_url,
            heat_text=heat_text,
            source_type=st,
            account_positioning=account_positioning,
            content_track=content_track,
            target_platform=target_platform,
            recommended_angles=recommended_angles,
        )

        eval_id = f"eval_{uuid.uuid4().hex[:10]}"
        ts = utc_now_iso()
        angles = [str(a).strip() for a in (recommended_angles or []) if str(a).strip()]
        evidence_summary = {
            k: v.get("evidence") for k, v in scored["breakdown"].items()
        }

        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO topic_evaluations (
                    evaluation_id, source_type, source_id, topic_id,
                    title, summary, source_platform, source_url, heat_text,
                    account_positioning, content_track, target_platform,
                    ai_score, final_score, score_breakdown_json, ai_breakdown_json,
                    score_evidence_json, coverage_ratio, known_dim_count, confidence_level,
                    score_version, evaluation_status, recommended_angles_json,
                    reviewer_adjustments_json, reviewer_note,
                    agent_provider, agent_model, legacy_score_card_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, '{}', NULL, 'local_rule', 'rule_v2', NULL, ?, ?)
                """,
                (
                    eval_id,
                    st,
                    sid,
                    clean_title,
                    str(summary or "").strip() or None,
                    str(source_platform or "").strip() or None,
                    str(source_url or "").strip() or None,
                    str(heat_text or "").strip() or None,
                    scored["account_positioning"],
                    scored["content_track"],
                    scored["target_platform"],
                    scored["score"],
                    scored["score"],
                    _dumps_json(scored["breakdown"]),
                    _dumps_json(scored["breakdown"]),
                    _dumps_json(evidence_summary),
                    scored["coverage_ratio"],
                    scored["known_dim_count"],
                    scored["confidence_level"],
                    scored["score_version"],
                    _dumps_json(angles),
                    ts,
                    ts,
                ),
            )
            self._append_revision(
                conn,
                evaluation_id=eval_id,
                revision_type="rule_eval",
                actor=actor,
                provider="local_rule",
                model_name="rule_v2",
                score_version=scored["score_version"],
                score_value=scored["score"],
                coverage_ratio=scored["coverage_ratio"],
                confidence_level=scored["confidence_level"],
                breakdown=scored["breakdown"],
                note="创建选题评估并完成本地规则六维初评",
                created_at=ts,
            )

        detail = self.get_evaluation(eval_id)
        return {"created": True, "evaluation": detail["evaluation"] if detail else None}

    def reevaluate(
        self,
        evaluation_id: str,
        *,
        account_positioning: Optional[str] = None,
        content_track: Optional[str] = None,
        target_platform: Optional[str] = None,
        reset_human: bool = False,
        actor: str = "local_rule",
    ) -> Dict[str, Any]:
        detail = self.get_evaluation(evaluation_id)
        if detail is None:
            raise KeyError(evaluation_id)
        ev = detail["evaluation"]

        acc_pos = (account_positioning or ev.get("account_positioning") or "").strip()
        track = (content_track or ev.get("content_track") or "").strip()
        platform = (target_platform or ev.get("target_platform") or "").strip()

        scored = evaluate_topic_6dim(
            title=str(ev.get("title") or ""),
            summary=str(ev.get("summary") or ""),
            source_platform=str(ev.get("source_platform") or ""),
            source_url=str(ev.get("source_url") or ""),
            heat_text=str(ev.get("heat_text") or ""),
            source_type=str(ev.get("source_type") or "event_hub"),
            account_positioning=acc_pos,
            content_track=track,
            target_platform=platform,
            recommended_angles=ev.get("recommended_angles") or [],
        )

        merged_breakdown = json.loads(json.dumps(scored["breakdown"]))
        human_adj = ev.get("reviewer_adjustments") or {}
        if not reset_human and isinstance(human_adj, dict) and human_adj:
            current_bd = ev.get("score_breakdown") or {}
            for dim_key in SIX_DIM_KEYS:
                if dim_key in human_adj and isinstance(current_bd.get(dim_key), dict):
                    merged_breakdown[dim_key] = current_bd[dim_key]
        else:
            human_adj = {}

        final_calc = recalculate_6dim_from_breakdown(merged_breakdown)
        ts = utc_now_iso()
        evidence_summary = {
            k: v.get("evidence") for k, v in final_calc["breakdown"].items()
        }

        with self.db.write_tx() as conn:
            conn.execute(
                """
                UPDATE topic_evaluations
                SET account_positioning = ?,
                    content_track = ?,
                    target_platform = ?,
                    ai_score = ?,
                    ai_breakdown_json = ?,
                    final_score = ?,
                    score_breakdown_json = ?,
                    score_evidence_json = ?,
                    coverage_ratio = ?,
                    known_dim_count = ?,
                    confidence_level = ?,
                    score_version = ?,
                    reviewer_adjustments_json = ?,
                    agent_provider = 'local_rule',
                    agent_model = 'rule_v2',
                    updated_at = ?
                WHERE evaluation_id = ?
                """,
                (
                    scored["account_positioning"],
                    scored["content_track"],
                    scored["target_platform"],
                    scored["score"],
                    _dumps_json(scored["breakdown"]),
                    final_calc["score"],
                    _dumps_json(final_calc["breakdown"]),
                    _dumps_json(evidence_summary),
                    final_calc["coverage_ratio"],
                    final_calc["known_dim_count"],
                    final_calc["confidence_level"],
                    final_calc["score_version"],
                    _dumps_json(human_adj),
                    ts,
                    evaluation_id,
                ),
            )
            self._append_revision(
                conn,
                evaluation_id=evaluation_id,
                revision_type="rule_eval",
                actor=actor,
                provider="local_rule",
                model_name="rule_v2",
                score_version=final_calc["score_version"],
                score_value=final_calc["score"],
                coverage_ratio=final_calc["coverage_ratio"],
                confidence_level=final_calc["confidence_level"],
                breakdown=final_calc["breakdown"],
                note="重新执行本地规则六维评估" + ("（重置人工调整）" if reset_human else "（保留人工调整维度）"),
                created_at=ts,
            )

        updated = self.get_evaluation(evaluation_id)
        return updated["evaluation"]

    def adjust_evaluation(
        self,
        evaluation_id: str,
        *,
        dimensions: Optional[Dict[str, Dict[str, Any]]] = None,
        reviewer_note: Optional[str] = None,
        account_positioning: Optional[str] = None,
        content_track: Optional[str] = None,
        target_platform: Optional[str] = None,
        recommended_angles: Optional[List[str]] = None,
        actor: str = "human",
    ) -> Dict[str, Any]:
        """人工调整六维评分、known/unknown 状态、依据或账号维度。

        不覆盖 ai_score 与 ai_breakdown_json，所有修改记录在 reviewer_adjustments 与 revision 中。
        """
        detail = self.get_evaluation(evaluation_id)
        if detail is None:
            raise KeyError(evaluation_id)
        ev = detail["evaluation"]

        weights_cfg = load_evaluation_weights()
        current_bd = dict(ev.get("score_breakdown") or {})
        adjustments = dict(ev.get("reviewer_adjustments") or {})
        ts = utc_now_iso()

        if isinstance(dimensions, dict):
            for key, patch in dimensions.items():
                if key not in SIX_DIM_KEYS or not isinstance(patch, dict):
                    continue
                prev = current_bd.get(key) or {}
                new_status = str(patch.get("status") or prev.get("status") or "unknown").strip().lower()
                if new_status not in ("known", "unknown"):
                    raise ValueError(f"维度 {key} 的 status 必须为 known 或 unknown")
                new_score = patch.get("score") if new_status == "known" else None
                new_evidence = (
                    str(patch.get("evidence")).strip()
                    if patch.get("evidence") is not None
                    else str(prev.get("evidence") or "")
                )
                current_bd[key] = {
                    **prev,
                    "status": new_status,
                    "score": new_score,
                    "evidence": new_evidence or ("人工确认" if new_status == "known" else "证据不足，待补充"),
                    "source": f"human:{actor}",
                    "origin": "human",
                }
                adjustments[key] = {
                    "previous_status": prev.get("status"),
                    "previous_score": prev.get("score"),
                    "new_status": new_status,
                    "new_score": new_score,
                    "adjusted_by": actor,
                    "adjusted_at": ts,
                }

        calc = recalculate_6dim_from_breakdown(current_bd, weights_cfg=weights_cfg)
        acc_pos = (account_positioning or ev.get("account_positioning") or "route_a_personal_geek").strip()
        track = (content_track or ev.get("content_track") or "ai_tools_practice").strip()
        platform = (target_platform or ev.get("target_platform") or "wechat_channels").strip()
        angles = (
            [str(a).strip() for a in recommended_angles if str(a).strip()]
            if recommended_angles is not None
            else (ev.get("recommended_angles") or [])
        )
        note_val = reviewer_note if reviewer_note is not None else ev.get("reviewer_note")
        new_status_val = ev.get("evaluation_status")
        if new_status_val == "pending":
            new_status_val = "pending_review"

        evidence_summary = {k: v.get("evidence") for k, v in calc["breakdown"].items()}

        with self.db.write_tx() as conn:
            conn.execute(
                """
                UPDATE topic_evaluations
                SET account_positioning = ?,
                    content_track = ?,
                    target_platform = ?,
                    final_score = ?,
                    score_breakdown_json = ?,
                    score_evidence_json = ?,
                    coverage_ratio = ?,
                    known_dim_count = ?,
                    confidence_level = ?,
                    score_version = ?,
                    evaluation_status = ?,
                    recommended_angles_json = ?,
                    reviewer_adjustments_json = ?,
                    reviewer_note = ?,
                    updated_at = ?
                WHERE evaluation_id = ?
                """,
                (
                    acc_pos,
                    track,
                    platform,
                    calc["score"],
                    _dumps_json(calc["breakdown"]),
                    _dumps_json(evidence_summary),
                    calc["coverage_ratio"],
                    calc["known_dim_count"],
                    calc["confidence_level"],
                    calc["score_version"],
                    new_status_val,
                    _dumps_json(angles),
                    _dumps_json(adjustments),
                    note_val,
                    ts,
                    evaluation_id,
                ),
            )
            self._append_revision(
                conn,
                evaluation_id=evaluation_id,
                revision_type="human_adjust",
                actor=actor,
                score_version=calc["score_version"],
                score_value=calc["score"],
                coverage_ratio=calc["coverage_ratio"],
                confidence_level=calc["confidence_level"],
                breakdown=calc["breakdown"],
                note=str(reviewer_note or "人工调整评分/切入角度"),
                created_at=ts,
            )

        updated = self.get_evaluation(evaluation_id)
        return updated["evaluation"]

    def update_status(
        self,
        evaluation_id: str,
        evaluation_status: str,
        *,
        note: Optional[str] = None,
        actor: str = "human",
    ) -> Dict[str, Any]:
        st = str(evaluation_status or "").strip()
        if st not in VALID_EVAL_STATUSES:
            raise ValueError(f"无效的 evaluation_status: {st}")
        detail = self.get_evaluation(evaluation_id)
        if detail is None:
            raise KeyError(evaluation_id)
        ev = detail["evaluation"]
        ts = utc_now_iso()

        with self.db.write_tx() as conn:
            conn.execute(
                """
                UPDATE topic_evaluations
                SET evaluation_status = ?,
                    reviewer_note = COALESCE(?, reviewer_note),
                    updated_at = ?
                WHERE evaluation_id = ?
                """,
                (st, note, ts, evaluation_id),
            )
            self._append_revision(
                conn,
                evaluation_id=evaluation_id,
                revision_type="status_change",
                actor=actor,
                score_version=str(ev.get("score_version") or "v2_6dim_known_unknown"),
                score_value=ev.get("final_score"),
                coverage_ratio=ev.get("coverage_ratio"),
                confidence_level=ev.get("confidence_level"),
                breakdown=ev.get("score_breakdown"),
                note=note or f"状态变更：{ev.get('evaluation_status')} -> {st}",
                created_at=ts,
            )

        updated = self.get_evaluation(evaluation_id)
        return updated["evaluation"]

    # ── External Agent Prompt Pack & Import (Zero Paid API) ───────────────

    def export_prompt_pack(
        self,
        *,
        evaluation_ids: Optional[List[str]] = None,
        status_filter: str = "pending",
        limit: int = 15,
    ) -> Dict[str, Any]:
        """导出零付费 API 外部 Agent 评估 Prompt Pack（适用于 Gemini / Claude / Antigravity）。"""
        weights_cfg = load_evaluation_weights()
        items: List[Dict[str, Any]] = []

        if evaluation_ids:
            for eid in evaluation_ids[:limit]:
                detail = self.get_evaluation(str(eid).strip())
                if detail and detail.get("evaluation"):
                    items.append(detail["evaluation"])
        else:
            res = self.list_evaluations(
                status=status_filter if status_filter else "pending",
                limit=limit,
            )
            items = res["items"]

        compact_items = [
            {
                "evaluation_id": it["evaluation_id"],
                "title": it["title"],
                "summary": it.get("summary") or "",
                "source_platform": it.get("source_platform") or "",
                "source_url": it.get("source_url") or "",
                "heat_text": it.get("heat_text") or "",
                "account_positioning": it.get("account_positioning"),
                "content_track": it.get("content_track"),
                "target_platform": it.get("target_platform"),
                "current_rule_breakdown": it.get("score_breakdown") or {},
            }
            for it in items
        ]

        rubric_lines = []
        for k in SIX_DIM_KEYS:
            d = weights_cfg["dimensions"][k]
            rubric_lines.append(f"- `{k}` ({d['label']}, 满分 {d['weight']}): {d['description']}")

        prompt_text = (
            "你是 Leo Studio 的内容选题评估助手。请结合每条选题的「账号定位」「内容赛道」「目标平台」"
            "进行六维评估，而不要只看热点本身的热度。\n\n"
            "### 严格规则\n"
            "1. 仅输出合法 JSON（不要输出解释性闲聊）。\n"
            "2. 如果某个维度缺乏足够证据（例如变现路径不清晰或缺少实测条件），**必须**将该维度标记为 "
            "`\"status\": \"unknown\", \"score\": null`，并在 `evidence` 说明缺少什么证据，严禁瞎猜或填 0。\n"
            "3. 为每条选题给出 1-3 个可直接开拍/成稿的差异化切入角度 (`recommended_angles`)。\n\n"
            "### 六维评分标准\n"
            + "\n".join(rubric_lines)
            + "\n\n### 输出 JSON Schema\n"
            "```json\n"
            + json.dumps(
                {
                    "schema_version": IMPORT_SCHEMA_VERSION,
                    "agent_provider": "gemini",
                    "agent_model": "gemini-2.5-pro",
                    "items": [
                        {
                            "evaluation_id": "eval_xxxxxxxxxx",
                            "recommended_angles": ["角度1：实测对比", "角度2：反共识拆解"],
                            "dimensions": {
                                "heat": {"status": "known", "score": 16, "evidence": "跨平台高讨论度"},
                                "follower_growth": {"status": "known", "score": 21, "evidence": "契合极客受众痛点"},
                                "monetization": {"status": "unknown", "score": None, "evidence": "暂无明确转化产品"},
                                "differentiation": {"status": "known", "score": 12, "evidence": "可从个人实战角度切入"},
                                "timeliness": {"status": "known", "score": 8, "evidence": "48小时窗口期"},
                                "feasibility": {"status": "known", "score": 8, "evidence": "有公开信源可实测"},
                            },
                        }
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n```\n\n### 待评估选题列表\n```json\n"
            + json.dumps(compact_items, ensure_ascii=False, indent=2)
            + "\n```"
        )

        return {
            "prompt_version": PROMPT_PACK_VERSION,
            "schema_version": IMPORT_SCHEMA_VERSION,
            "count": len(compact_items),
            "items": compact_items,
            "prompt_markdown": prompt_text,
        }

    def import_external_analyses(
        self,
        payload: Dict[str, Any],
        *,
        actor: str = "external_agent_import",
    ) -> Dict[str, Any]:
        """校验并导入外部 Agent（Gemini / Claude / Antigravity 等）生成的 JSON 评估结果。"""
        if not isinstance(payload, dict):
            raise ValueError("导入数据必须为 JSON 对象")

        schema_ver = str(payload.get("schema_version") or IMPORT_SCHEMA_VERSION).strip()
        if schema_ver != IMPORT_SCHEMA_VERSION:
            raise ValueError(f"不支持的 schema_version: {schema_ver}（期望 {IMPORT_SCHEMA_VERSION}）")

        provider = str(payload.get("agent_provider") or "").strip()
        model_name = str(payload.get("agent_model") or "").strip()
        if not provider:
            raise ValueError("缺少必填字段 agent_provider（如 gemini / claude / antigravity）")
        if not model_name:
            raise ValueError("缺少必填字段 agent_model")

        raw_items = payload.get("items")
        if not isinstance(raw_items, list) or not raw_items:
            raise ValueError("items 必须为非空数组")

        weights_cfg = load_evaluation_weights()
        dims_cfg = weights_cfg["dimensions"]
        imported: List[str] = []
        skipped: List[Dict[str, str]] = []
        ts = utc_now_iso()

        for idx, item in enumerate(raw_items):
            if not isinstance(item, dict):
                skipped.append({"index": str(idx), "reason": "条目不是对象"})
                continue
            eval_id = str(item.get("evaluation_id") or "").strip()
            if not eval_id:
                skipped.append({"index": str(idx), "reason": "缺少 evaluation_id"})
                continue
            detail = self.get_evaluation(eval_id)
            if detail is None:
                skipped.append({"evaluation_id": eval_id, "reason": "未找到对应的评估记录"})
                continue
            ev = detail["evaluation"]

            raw_dims = item.get("dimensions")
            if not isinstance(raw_dims, dict):
                skipped.append({"evaluation_id": eval_id, "reason": "缺少 dimensions 对象"})
                continue

            ai_bd_input: Dict[str, Dict[str, Any]] = {}
            for key in SIX_DIM_KEYS:
                d_in = raw_dims.get(key)
                if not isinstance(d_in, dict):
                    ai_bd_input[key] = {
                        "status": "unknown",
                        "score": None,
                        "evidence": "外部 Agent 未提供该维度，待补充",
                        "source": f"external_agent:{provider}",
                        "origin": "ai",
                    }
                    continue
                d_status = str(d_in.get("status") or "unknown").strip().lower()
                if d_status not in ("known", "unknown"):
                    d_status = "unknown"
                max_w = float(dims_cfg[key]["weight"])
                d_score = d_in.get("score")
                if d_status == "known" and isinstance(d_score, (int, float)) and not isinstance(d_score, bool):
                    if d_score < 0 or d_score > max_w:
                        raise ValueError(f"{eval_id}.{key} 分数 {d_score} 超出范围 [0, {max_w}]")
                    val_score: Optional[float] = round(float(d_score), 1)
                else:
                    d_status = "unknown"
                    val_score = None
                ai_bd_input[key] = {
                    "status": d_status,
                    "score": val_score,
                    "evidence": str(d_in.get("evidence") or "").strip() or (
                        f"由 {provider}/{model_name} 评估" if d_status == "known" else "证据不足，待补充"
                    ),
                    "source": f"external_agent:{provider}",
                    "origin": "ai",
                }

            ai_calc = recalculate_6dim_from_breakdown(ai_bd_input, weights_cfg=weights_cfg)

            # 保留人工已调整维度，避免外部导入覆盖人工覆盖项
            human_adj = ev.get("reviewer_adjustments") or {}
            merged_bd = json.loads(json.dumps(ai_calc["breakdown"]))
            current_bd = ev.get("score_breakdown") or {}
            if isinstance(human_adj, dict) and human_adj:
                for key in SIX_DIM_KEYS:
                    if key in human_adj and isinstance(current_bd.get(key), dict):
                        merged_bd[key] = current_bd[key]
            final_calc = recalculate_6dim_from_breakdown(merged_bd, weights_cfg=weights_cfg)

            angles_in = item.get("recommended_angles")
            angles = (
                [str(a).strip() for a in angles_in if str(a).strip()]
                if isinstance(angles_in, list)
                else (ev.get("recommended_angles") or [])
            )

            next_status = ev.get("evaluation_status")
            if next_status == "pending":
                next_status = "pending_review"

            evidence_summary = {k: v.get("evidence") for k, v in final_calc["breakdown"].items()}

            with self.db.write_tx() as conn:
                conn.execute(
                    """
                    UPDATE topic_evaluations
                    SET ai_score = ?,
                        ai_breakdown_json = ?,
                        final_score = ?,
                        score_breakdown_json = ?,
                        score_evidence_json = ?,
                        coverage_ratio = ?,
                        known_dim_count = ?,
                        confidence_level = ?,
                        score_version = ?,
                        evaluation_status = ?,
                        recommended_angles_json = ?,
                        agent_provider = ?,
                        agent_model = ?,
                        updated_at = ?
                    WHERE evaluation_id = ?
                    """,
                    (
                        ai_calc["score"],
                        _dumps_json(ai_calc["breakdown"]),
                        final_calc["score"],
                        _dumps_json(final_calc["breakdown"]),
                        _dumps_json(evidence_summary),
                        final_calc["coverage_ratio"],
                        final_calc["known_dim_count"],
                        final_calc["confidence_level"],
                        final_calc["score_version"],
                        next_status,
                        _dumps_json(angles),
                        provider,
                        model_name,
                        ts,
                        eval_id,
                    ),
                )
                self._append_revision(
                    conn,
                    evaluation_id=eval_id,
                    revision_type="external_agent_import",
                    actor=actor,
                    provider=provider,
                    model_name=model_name,
                    score_version=final_calc["score_version"],
                    score_value=ai_calc["score"],
                    coverage_ratio=ai_calc["coverage_ratio"],
                    confidence_level=ai_calc["confidence_level"],
                    breakdown=ai_calc["breakdown"],
                    note=f"导入外部 Agent 分析（{provider}/{model_name}，schema={schema_ver}）",
                    created_at=ts,
                )
            imported.append(eval_id)

        return {
            "imported_count": len(imported),
            "imported_ids": imported,
            "skipped_count": len(skipped),
            "skipped": skipped,
            "provider": provider,
            "model_name": model_name,
            "schema_version": schema_ver,
        }

    # ── Promotion Bridge to Inspiration Hub (Idempotent) ──────────────────

    def promote_to_inspiration_topic(
        self,
        evaluation_id: str,
        *,
        actor: str = "human",
    ) -> Dict[str, Any]:
        """将已评估选题幂等沉淀为灵感中心候选选题（inspiration_topics）。

        严格遵守 inspiration_topics 的 NOT NULL 外键约束：
        topic_evaluations -> inspiration_assets (virtual web_clip/personal_note)
                          -> inspiration_insights (growth_opportunity)
                          -> inspiration_topics (TopicRepo.create_topic_from_insight)
        """
        detail = self.get_evaluation(evaluation_id)
        if detail is None:
            raise KeyError(evaluation_id)
        ev = detail["evaluation"]

        # 幂等检查：若已关联有效的 inspiration_topics，直接返回
        if ev.get("topic_id"):
            topic_repo = TopicRepo(self.db)
            existing_topic = topic_repo.get_topic(str(ev["topic_id"]))
            if existing_topic is not None:
                return {
                    "created": False,
                    "evaluation": ev,
                    "topic": existing_topic["topic"],
                }

        ts = utc_now_iso()
        canonical = f"event_hub_eval|{evaluation_id}|{ev['title']}|{ev.get('source_url') or ''}"
        sha256 = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        rel_path = f"event_hub/{evaluation_id}.md"
        file_name = f"{evaluation_id}.md"
        file_type = "url_bookmark" if ev.get("source_url") else "markdown"
        asset_source_type = "web_clip" if ev.get("source_type") == "event_hub" else "personal_note"

        angles = ev.get("recommended_angles") or []
        angles_text = "；".join(angles[:3]) if angles else ""
        score_text = (
            f"六维评估 {ev['final_score']} 分（覆盖率 {int(round(ev['coverage_ratio'] * 100))}% · 置信度 {ev['confidence_level']}）"
            if ev.get("final_score") is not None
            else "待补充完整六维评分"
        )
        body_parts = [
            str(ev.get("summary") or "").strip(),
            f"评估结论：{score_text}",
            f"账号定位：{ev.get('account_positioning')} | 赛道：{ev.get('content_track')} | 目标平台：{ev.get('target_platform')}",
        ]
        if angles_text:
            body_parts.append(f"推荐切入角度：{angles_text}")
        if ev.get("source_url"):
            body_parts.append(f"原始信源：{ev['source_url']}")
        insight_body = "\n".join(p for p in body_parts if p)

        with self.db.write_tx() as conn:
            # 1. 创建或复用 inspiration_assets
            existing_asset = conn.execute(
                "SELECT asset_id FROM inspiration_assets WHERE file_sha256 = ? AND is_empty_content = 0",
                (sha256,),
            ).fetchone()
            if existing_asset is not None:
                asset_id = str(existing_asset["asset_id"])
            else:
                asset_id = f"ast_{uuid.uuid4().hex[:10]}"
                conn.execute(
                    """
                    INSERT INTO inspiration_assets (
                        asset_id, rel_path, file_name, file_ext, file_type,
                        detected_mime, mime_verified, source_type,
                        file_sha256, file_size_bytes, file_mtime_ns,
                        is_empty_content, is_file_present, version_num,
                        primary_category, title, summary, quality_score,
                        ingest_status, review_status,
                        collected_at, analyzed_at, reviewed_at, reviewed_by,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, '.md', ?, 'text/markdown', 0, ?, ?, ?, 0, 0, 0, 1, 'content_topic', ?, ?, ?, 'analyzed', 'adopted', ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        asset_id,
                        rel_path,
                        file_name,
                        file_type,
                        asset_source_type,
                        sha256,
                        len(insight_body.encode("utf-8")),
                        str(ev["title"]),
                        str(ev.get("summary") or score_text)[:500],
                        round(float(ev["final_score"]) / 100.0, 3) if ev.get("final_score") is not None else None,
                        ts,
                        ts,
                        ts,
                        actor,
                        ts,
                        ts,
                    ),
                )

            # 2. 创建 inspiration_insights (growth_opportunity)
            insight_id = f"ins_{uuid.uuid4().hex[:10]}"
            priority = "high" if (ev.get("final_score") is not None and float(ev["final_score"]) >= 78) else "normal"
            insight_payload = {
                "evaluation_id": evaluation_id,
                "source_type": ev.get("source_type"),
                "source_platform": ev.get("source_platform"),
                "source_url": ev.get("source_url"),
                "account_positioning": ev.get("account_positioning"),
                "content_track": ev.get("content_track"),
                "target_platform": ev.get("target_platform"),
                "final_score": ev.get("final_score"),
                "coverage_ratio": ev.get("coverage_ratio"),
                "confidence_level": ev.get("confidence_level"),
                "recommended_angles": angles,
                "expected_value": score_text,
                "reason": ev.get("reviewer_note") or score_text,
            }
            conn.execute(
                """
                INSERT INTO inspiration_insights (
                    insight_id, asset_id, run_id, origin_type,
                    insight_kind, target_platform, title, body,
                    payload_json, action_priority, status, created_at, updated_at
                ) VALUES (?, ?, NULL, 'human_created', 'growth_opportunity', ?, ?, ?, ?, ?, 'active', ?, ?)
                """,
                (
                    insight_id,
                    asset_id,
                    str(ev.get("target_platform") or "wechat_channels"),
                    str(ev["title"]),
                    insight_body,
                    _dumps_json(insight_payload),
                    priority,
                    ts,
                    ts,
                ),
            )

        # 3. 通过官方 TopicRepo 创建候选选题并补充角度/依据
        topic_repo = TopicRepo(self.db)
        topic = topic_repo.create_topic_from_insight(insight_id)
        if topic is None:
            raise RuntimeError(f"无法从 insight {insight_id} 创建 inspiration_topics")

        patch_fields: Dict[str, Any] = {}
        if angles_text:
            patch_fields["angle"] = angles_text
        if ev.get("source_url") or ev.get("heat_text"):
            ev_parts = [p for p in (ev.get("heat_text"), ev.get("source_url")) if p]
            patch_fields["evidence"] = " | ".join(ev_parts)
        if patch_fields:
            topic = topic_repo.update_topic(str(topic["topic_id"]), patch_fields)

        # 4. 回写 topic_id 与 promoted 状态并追加审计日志
        with self.db.write_tx() as conn:
            conn.execute(
                """
                UPDATE topic_evaluations
                SET topic_id = ?,
                    evaluation_status = 'promoted',
                    updated_at = ?
                WHERE evaluation_id = ?
                """,
                (str(topic["topic_id"]), ts, evaluation_id),
            )
            self._append_revision(
                conn,
                evaluation_id=evaluation_id,
                revision_type="promoted",
                actor=actor,
                score_version=str(ev.get("score_version") or "v2_6dim_known_unknown"),
                score_value=ev.get("final_score"),
                coverage_ratio=ev.get("coverage_ratio"),
                confidence_level=ev.get("confidence_level"),
                breakdown=ev.get("score_breakdown"),
                note=f"沉淀至灵感中心候选选题 {topic['topic_id']}",
                created_at=ts,
            )

        updated = self.get_evaluation(evaluation_id)
        return {
            "created": True,
            "evaluation": updated["evaluation"],
            "topic": topic,
        }

    # ── Legacy Archival (No Fake 6-Dim Conversion) ────────────────────────

    def archive_legacy_item(
        self,
        *,
        source_type: str,
        source_id: str,
        title: str,
        summary: str,
        source_platform: str,
        legacy_score_card: Dict[str, Any],
        target_platform: str = "wechat_channels",
        content_track: str = "general",
        actor: str = "migrate_ideas_pool",
    ) -> Dict[str, Any]:
        """归档旧版 IdeasPool 选题，原样保留四维评分，不伪造六维评分。幂等。"""
        with self.db.read_conn() as conn:
            existing = conn.execute(
                "SELECT evaluation_id FROM topic_evaluations WHERE source_type = ? AND source_id = ?",
                (source_type, source_id),
            ).fetchone()
            if existing is not None:
                return {"created": False, "evaluation_id": str(existing["evaluation_id"])}

        eval_id = f"eval_{uuid.uuid4().hex[:10]}"
        ts = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO topic_evaluations (
                    evaluation_id, source_type, source_id, topic_id,
                    title, summary, source_platform, source_url, heat_text,
                    account_positioning, content_track, target_platform,
                    ai_score, final_score, score_breakdown_json, ai_breakdown_json,
                    score_evidence_json, coverage_ratio, known_dim_count, confidence_level,
                    score_version, evaluation_status, recommended_angles_json,
                    reviewer_adjustments_json, reviewer_note,
                    agent_provider, agent_model, legacy_score_card_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, NULL, ?, ?, ?, NULL, NULL, 'route_a_personal_geek', ?, ?, NULL, NULL, '{}', '{}', '{}', 0.0, 0, 'low', 'legacy_v1_4dim', 'archived', '[]', '{}', '历史灵感评分库归档（保留原四维评分，不伪造六维分）', 'legacy_scoring_v1', '4dim_rule', ?, ?, ?)
                """,
                (
                    eval_id,
                    source_type,
                    source_id,
                    title.strip(),
                    summary.strip() or None,
                    source_platform.strip() or "IDEAS.md",
                    content_track.strip() or "general",
                    target_platform.strip() or "wechat_channels",
                    _dumps_json(legacy_score_card),
                    ts,
                    ts,
                ),
            )
            self._append_revision(
                conn,
                evaluation_id=eval_id,
                revision_type="legacy_archive",
                actor=actor,
                provider="legacy_scoring_v1",
                model_name="4dim_rule",
                score_version="legacy_v1_4dim",
                score_value=legacy_score_card.get("total") if isinstance(legacy_score_card, dict) else None,
                coverage_ratio=0.0,
                confidence_level="low",
                breakdown=legacy_score_card,
                note="归档旧版 IdeasPool 历史选题（原样保留四维评分）",
                created_at=ts,
            )

        return {"created": True, "evaluation_id": eval_id}
