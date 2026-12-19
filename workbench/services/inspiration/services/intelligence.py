"""Lean business-value-focused AI analysis engine for Inspiration Hub I2.

Design principles:
- Focus on traffic, followers, revenue, production efficiency, and reusable assets.
- Output ONLY candidate recommendations; never modify raw inbox files, auto-publish,
  or write directly into Growth OS formal tables.
- Configurable Gemini models via env vars (no hardcoded single-model lock-in).
- MockRuleAnalyzer is explicitly tagged `is_mock=True` and `provider='mock_rule'`.
- Preserves all historical runs and human_revised insights on rerun.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol, Tuple

from ..db import InspirationDB
from ..repo.analysis import InspirationAnalysisRepo
from ..repo.assets import InspirationAssetRepo, utc_now_iso

PROMPT_VERSION = "insp_i2_v1"
SCHEMA_VERSION = "insp_i2_business_v1"
MAX_PROMPT_CHARS = 24000

DEFAULT_GEMINI_FLASH_MODEL = os.environ.get("INSPIRATION_GEMINI_FLASH_MODEL", "gemini-2.5-flash")
DEFAULT_GEMINI_PRO_MODEL = os.environ.get("INSPIRATION_GEMINI_PRO_MODEL", "gemini-2.5-pro")

VALID_VERDICTS = frozenset({"WORTH_PRODUCING", "REFERENCE_ONLY", "LOW_VALUE"})
VALID_ACTIONS = frozenset({"produce_now", "adapt_later", "archive_reference"})
VALID_REUSABLE_KINDS = frozenset({"prompt", "methodology", "workflow"})

_SYSTEM_PROMPT = """你是 Leo Studio 个人 AI 内容工作室的首席增长策划与内容编辑。
你的目标不是写文件摘要，而是从这份灵感素材中榨取出能带来【流量、涨粉、变现、效率提升、可复用资产】的真实业务价值。

工作室业务背景：
- 微信公众号「我用AI做事」：聚焦 AI 热点危机/行业真相/普通人影响，冲破万读公域推荐。
- 微信视频号「现象背面」：3:4 竖屏电影视觉散文与反常识科普，重完播与转发。
- 抖音「leohang」：大众付费软件开源平替 + 强视觉实测工具，重前 2 秒钩子与收藏。
- 小说/长内容线 & 工程提效：沉淀可复用提示词、工作流与自动化 SOP。

要求：
1. 必须只输出合法 JSON，不要 markdown 代码块包裹，不要额外解释。
2. 严禁编造素材里不存在的精确数字；若原材含有未核实数据，请在 risk_note 中提醒发布前核验。
3. 字段结构必须严格如下：
{
  "schema_version": "insp_i2_business_v1",
  "summary": "2句以内直说这份材料对工作室的核心价值",
  "value_assessment": {
    "verdict": "WORTH_PRODUCING | REFERENCE_ONLY | LOW_VALUE",
    "score": 0.0,
    "why": "为什么值得或不值得投入时间"
  },
  "growth_opportunities": [
    {
      "target_platform": "wechat_mp | wechat_channels | douyin | novel | workflow | general",
      "topic_title": "具体选题标题（可直接立项）",
      "expected_value": "拉流量 / 涨粉 / 变现 / 提效",
      "reason": "为什么能打动目标受众"
    }
  ],
  "viral_angles": [
    {
      "target_platform": "wechat_mp | wechat_channels | douyin | general",
      "pain_point": "用户痛点",
      "conflict": "核心冲突或反差",
      "emotion": "触发的情绪（焦虑/好奇/爽感/共鸣/危机感等）",
      "title_ideas": ["标题1", "标题2"],
      "opening_hook": "前3秒或前2行开场钩子"
    }
  ],
  "reusable_assets": [
    {
      "kind": "prompt | methodology | workflow",
      "name": "资产名称",
      "content": "可直接复制复用的精炼内容"
    }
  ],
  "action_recommendation": {
    "action": "produce_now | adapt_later | archive_reference",
    "reason": "决策依据",
    "next_step": "今天/本周具体第一步动作"
  },
  "risk_note": "版权、事实核验或平台合规提醒（无则空字符串）"
}
"""


@dataclass(frozen=True)
class ProviderResult:
    raw_text: str
    provider: str
    model_name: str
    model_tier: str
    is_mock: bool


class AnalyzerProvider(Protocol):
    provider_name: str
    model_name: str
    model_tier: str
    is_mock: bool

    def analyze(self, *, prompt: str) -> ProviderResult: ...


def resolve_gemini_model(tier: str = "flash", model_name: Optional[str] = None) -> str:
    if model_name and model_name.strip():
        return model_name.strip()
    t = (tier or "flash").strip().lower()
    if t == "pro":
        return os.environ.get("INSPIRATION_GEMINI_PRO_MODEL", DEFAULT_GEMINI_PRO_MODEL)
    return os.environ.get("INSPIRATION_GEMINI_FLASH_MODEL", DEFAULT_GEMINI_FLASH_MODEL)


class GeminiAnalyzer:
    """Configurable Google Gemini provider using google-genai SDK."""

    def __init__(self, *, tier: str = "flash", model_name: Optional[str] = None) -> None:
        self.provider_name = "gemini"
        self.model_tier = "pro" if (tier or "").strip().lower() == "pro" else "flash"
        self.model_name = resolve_gemini_model(self.model_tier, model_name)
        self.is_mock = False

    def analyze(self, *, prompt: str) -> ProviderResult:
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not api_key:
            raise RuntimeError("Missing GEMINI_API_KEY or GOOGLE_API_KEY environment variable")

        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=self.model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=_SYSTEM_PROMPT,
                response_mime_type="application/json",
                temperature=0.3,
            ),
        )
        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            raise RuntimeError("Gemini returned empty text response")
        return ProviderResult(
            raw_text=raw_text,
            provider=self.provider_name,
            model_name=self.model_name,
            model_tier=self.model_tier,
            is_mock=False,
        )


class MockRuleAnalyzer:
    """Deterministic offline rule-based analyzer (NEVER disguised as real AI)."""

    def __init__(self) -> None:
        self.provider_name = "mock_rule"
        self.model_name = "offline-rule-v1"
        self.model_tier = "offline_rule"
        self.is_mock = True

    def analyze(self, *, prompt: str) -> ProviderResult:
        m_title = re.search(r"文件名：(.+)", prompt)
        fname = m_title.group(1).strip() if m_title else "未命名灵感"
        m_cat = re.search(r"初判分类：(.+)", prompt)
        cat = m_cat.group(1).strip() if m_cat else "unclassified"

        if cat in ("market_signal", "production_pack", "growth_strategy"):
            verdict, score, action = "WORTH_PRODUCING", 0.78, "produce_now"
        elif cat in ("workflow_method", "prompt_asset", "agent_collab"):
            verdict, score, action = "REFERENCE_ONLY", 0.72, "adapt_later"
        else:
            verdict, score, action = "REFERENCE_ONLY", 0.60, "adapt_later"

        payload = {
            "schema_version": SCHEMA_VERSION,
            "summary": f"[离线Mock规则结果] 灵感《{fname}》归类为 {cat}，需人工确认是否切入真实内容生产。",
            "value_assessment": {
                "verdict": verdict,
                "score": score,
                "why": "离线规则按文件名与初判分类生成，不代表真实 AI 语义判断。",
            },
            "growth_opportunities": [
                {
                    "target_platform": "wechat_mp" if cat in ("growth_strategy", "market_signal") else "workflow",
                    "topic_title": f"拆解：{fname}",
                    "expected_value": "提效" if cat in ("workflow_method", "prompt_asset") else "拉流量",
                    "reason": "离线占位建议（请使用 Gemini Provider 获取真实选题与切入角）。",
                }
            ],
            "viral_angles": [
                {
                    "target_platform": "general",
                    "pain_point": "信息过载导致灵感无法快速转化成作品",
                    "conflict": "收藏很多 vs 实际产出很少",
                    "emotion": "共鸣",
                    "title_ideas": [f"把《{fname}》变成今天就能发的选题"],
                    "opening_hook": "你存了几百条灵感，但真正跑出流量的有几条？",
                }
            ],
            "reusable_assets": [
                {
                    "kind": "prompt" if cat == "prompt_asset" else ("workflow" if cat == "workflow_method" else "methodology"),
                    "name": f"{fname}（离线占位）",
                    "content": "离线 Mock 模式不提取原文深层提示词，请运行 Gemini 模式。",
                }
            ],
            "action_recommendation": {
                "action": action,
                "reason": "离线规则建议，仅供流程测试。",
                "next_step": "切换为 --provider gemini 生成真实分析报告。",
            },
            "risk_note": "本结果为离线 MockRuleAnalyzer 生成，严禁冒充真实 AI 分析结论。",
        }
        return ProviderResult(
            raw_text=json.dumps(payload, ensure_ascii=False),
            provider=self.provider_name,
            model_name=self.model_name,
            model_tier=self.model_tier,
            is_mock=True,
        )


def _strip_json_fences(raw_text: str) -> str:
    txt = raw_text.strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.IGNORECASE)
        txt = re.sub(r"\s*```$", "", txt)
    return txt.strip()


def validate_and_normalize_analysis(raw_text: str) -> Dict[str, Any]:
    """Validate structured JSON analysis output and normalize fields strictly."""
    cleaned = _strip_json_fences(raw_text)
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("Analysis output must be a JSON object")

    va = data.get("value_assessment")
    if not isinstance(va, dict):
        raise ValueError("Missing value_assessment object")
    verdict = str(va.get("verdict") or "").strip().upper()
    if verdict not in VALID_VERDICTS:
        raise ValueError(f"Invalid value_assessment.verdict: {verdict}")
    score = float(va.get("score"))
    if not (0.0 <= score <= 1.0):
        raise ValueError(f"value_assessment.score out of [0,1]: {score}")

    ar = data.get("action_recommendation")
    if not isinstance(ar, dict):
        raise ValueError("Missing action_recommendation object")
    action = str(ar.get("action") or "").strip().lower()
    if action not in VALID_ACTIONS:
        raise ValueError(f"Invalid action_recommendation.action: {action}")

    summary = str(data.get("summary") or "").strip()
    if not summary:
        raise ValueError("Missing summary")

    opps = data.get("growth_opportunities") if isinstance(data.get("growth_opportunities"), list) else []
    angles = data.get("viral_angles") if isinstance(data.get("viral_angles"), list) else []
    reusables = data.get("reusable_assets") if isinstance(data.get("reusable_assets"), list) else []

    norm_reusables: List[Dict[str, Any]] = []
    for item in reusables:
        if not isinstance(item, dict):
            continue
        k = str(item.get("kind") or "methodology").strip().lower()
        if k not in VALID_REUSABLE_KINDS:
            k = "methodology"
        norm_reusables.append({
            "kind": k,
            "name": str(item.get("name") or "未命名资产").strip()[:160],
            "content": str(item.get("content") or "").strip()[:3000],
        })

    return {
        "schema_version": str(data.get("schema_version") or SCHEMA_VERSION),
        "summary": summary[:600],
        "value_assessment": {
            "verdict": verdict,
            "score": round(score, 3),
            "why": str(va.get("why") or "").strip()[:800],
        },
        "growth_opportunities": [o for o in opps if isinstance(o, dict)][:8],
        "viral_angles": [a for a in angles if isinstance(a, dict)][:6],
        "reusable_assets": norm_reusables[:10],
        "action_recommendation": {
            "action": action,
            "reason": str(ar.get("reason") or "").strip()[:800],
            "next_step": str(ar.get("next_step") or "").strip()[:500],
        },
        "risk_note": str(data.get("risk_note") or "").strip()[:500],
    }


def _build_analysis_prompt(asset: Dict[str, Any], extracted_text: str) -> str:
    truncated = len(extracted_text) > MAX_PROMPT_CHARS
    body = extracted_text[:MAX_PROMPT_CHARS]
    trunc_note = f"\n（提示：原文较长，已截取前 {MAX_PROMPT_CHARS} 字符）" if truncated else ""
    return (
        f"请分析以下灵感资产并按要求返回严格 JSON：\n"
        f"文件名：{asset.get('file_name')}\n"
        f"相对路径：{asset.get('rel_path')}\n"
        f"文件类型：{asset.get('file_type')}\n"
        f"初判分类：{asset.get('primary_category')}\n"
        f"标题：{asset.get('title')}\n"
        f"{trunc_note}\n"
        f"--- 原文内容开始 ---\n"
        f"{body}\n"
        f"--- 原文内容结束 ---\n"
    )


def analyze_asset(
    db: InspirationDB,
    asset_id: str,
    *,
    provider: AnalyzerProvider,
    force_rerun: bool = False,
    actor: str = "intelligence",
) -> Dict[str, Any]:
    """Analyze a single non-empty inspiration asset and persist immutable run + candidate insights."""
    asset_repo = InspirationAssetRepo(db)
    analysis_repo = InspirationAnalysisRepo(db)
    detail = asset_repo.get_asset_detail(asset_id)
    if detail is None:
        raise KeyError(f"Asset not found: {asset_id}")

    asset = detail["asset"]
    if int(asset.get("is_empty_content") or 0) == 1:
        raise ValueError(f"Cannot analyze empty asset: {asset_id}")

    if asset.get("ingest_status") == "analyzed" and asset.get("latest_run_id") and not force_rerun:
        return {"skipped": True, "reason": "already_analyzed", "asset_id": asset_id, "run_id": asset["latest_run_id"]}

    contents = detail.get("contents") or []
    extracted_text = str(contents[0].get("extracted_text") or "") if contents else ""
    if not extracted_text.strip():
        raise ValueError(f"Asset has no extracted text content yet: {asset_id}")

    run_id = f"run_{utc_now_iso().replace('-', '').replace(':', '')}_{uuid.uuid4().hex[:6]}"
    analysis_repo.create_run(
        run_id=run_id,
        asset_id=asset_id,
        file_sha256=str(asset["file_sha256"]),
        provider=provider.provider_name,
        model_name=provider.model_name,
        model_tier=provider.model_tier,
        is_mock=provider.is_mock,
        prompt_version=PROMPT_VERSION,
        schema_version=SCHEMA_VERSION,
    )
    asset_repo.append_event(
        asset_id=asset_id,
        event_type="analysis_started",
        actor=actor,
        payload={"run_id": run_id, "provider": provider.provider_name, "model_name": provider.model_name, "is_mock": provider.is_mock},
    )

    t0 = time.perf_counter()
    prompt = _build_analysis_prompt(asset, extracted_text)
    raw_text: Optional[str] = None
    try:
        res = provider.analyze(prompt=prompt)
        raw_text = res.raw_text
        parsed = validate_and_normalize_analysis(raw_text)
    except (json.JSONDecodeError, ValueError) as exc:
        latency_ms = int((time.perf_counter() - t0) * 1000)
        analysis_repo.finish_run_failed(
            run_id=run_id,
            status="invalid_schema",
            error_code="INVALID_SCHEMA",
            error_message=str(exc),
            raw_output_json=raw_text,
            latency_ms=latency_ms,
        )
        now_iso = utc_now_iso()
        with db.write_tx() as conn:
            conn.execute(
                "UPDATE inspiration_assets SET retry_count = retry_count + 1, last_error = ?, updated_at = ? WHERE asset_id = ?",
                (f"invalid_schema: {exc}"[:500], now_iso, asset_id),
            )
            asset_repo.append_event(
                asset_id=asset_id,
                event_type="analysis_failed",
                actor=actor,
                payload={"run_id": run_id, "error_code": "INVALID_SCHEMA", "error": str(exc)[:300]},
                created_at=now_iso,
                conn=conn,
            )
        raise
    except Exception as exc:
        latency_ms = int((time.perf_counter() - t0) * 1000)
        analysis_repo.finish_run_failed(
            run_id=run_id,
            status="failed",
            error_code=type(exc).__name__,
            error_message=str(exc),
            raw_output_json=raw_text,
            latency_ms=latency_ms,
        )
        now_iso = utc_now_iso()
        with db.write_tx() as conn:
            conn.execute(
                "UPDATE inspiration_assets SET retry_count = retry_count + 1, last_error = ?, updated_at = ? WHERE asset_id = ?",
                (f"{type(exc).__name__}: {exc}"[:500], now_iso, asset_id),
            )
            asset_repo.append_event(
                asset_id=asset_id,
                event_type="analysis_failed",
                actor=actor,
                payload={"run_id": run_id, "error_code": type(exc).__name__, "error": str(exc)[:300]},
                created_at=now_iso,
                conn=conn,
            )
        raise

    latency_ms = int((time.perf_counter() - t0) * 1000)
    now_iso = utc_now_iso()
    origin_type = "mock_rule" if res.is_mock else "ai_extracted"
    verdict = parsed["value_assessment"]["verdict"]
    score = parsed["value_assessment"]["score"]
    action = parsed["action_recommendation"]["action"]
    priority = "high" if action == "produce_now" else ("low" if action == "archive_reference" else "normal")

    with db.write_tx() as conn:
        analysis_repo.finish_run_success(
            conn,
            run_id=run_id,
            value_verdict=verdict,
            value_score=score,
            action_recommendation=action,
            raw_output_json=raw_text,
            parsed_json=json.dumps(parsed, ensure_ascii=False, sort_keys=True),
            latency_ms=latency_ms,
            finished_at=now_iso,
        )

        # Preserve human_revised / human_created insights untouched on rerun!
        for opp in parsed["growth_opportunities"]:
            analysis_repo.insert_insight(
                conn,
                insight_id=f"insg_{uuid.uuid4().hex[:10]}",
                asset_id=asset_id,
                run_id=run_id,
                origin_type=origin_type,
                insight_kind="growth_opportunity",
                target_platform=str(opp.get("target_platform") or "general"),
                title=str(opp.get("topic_title") or "未命名选题"),
                body=f"预期价值：{opp.get('expected_value', '')}\n理由：{opp.get('reason', '')}",
                payload=opp,
                action_priority=priority,
                now_iso=now_iso,
            )

        for ang in parsed["viral_angles"]:
            titles = " / ".join(str(t) for t in (ang.get("title_ideas") or [])[:3])
            analysis_repo.insert_insight(
                conn,
                insight_id=f"insg_{uuid.uuid4().hex[:10]}",
                asset_id=asset_id,
                run_id=run_id,
                origin_type=origin_type,
                insight_kind="viral_angle",
                target_platform=str(ang.get("target_platform") or "general"),
                title=titles or str(ang.get("conflict") or "爆款切入角度"),
                body=(
                    f"痛点：{ang.get('pain_point', '')}\n"
                    f"冲突：{ang.get('conflict', '')}\n"
                    f"情绪：{ang.get('emotion', '')}\n"
                    f"开场钩子：{ang.get('opening_hook', '')}"
                ),
                payload=ang,
                action_priority=priority,
                now_iso=now_iso,
            )

        for item in parsed["reusable_assets"]:
            analysis_repo.insert_insight(
                conn,
                insight_id=f"insg_{uuid.uuid4().hex[:10]}",
                asset_id=asset_id,
                run_id=run_id,
                origin_type=origin_type,
                insight_kind=str(item["kind"]),
                target_platform="workflow" if item["kind"] in ("prompt", "workflow") else "general",
                title=item["name"],
                body=item["content"],
                payload=item,
                action_priority="normal",
                now_iso=now_iso,
            )

        conn.execute(
            """
            UPDATE inspiration_assets
            SET ingest_status = 'analyzed',
                summary = ?,
                quality_score = ?,
                latest_run_id = ?,
                analyzed_at = ?,
                last_error = NULL,
                updated_at = ?
            WHERE asset_id = ?
            """,
            (parsed["summary"], score, run_id, now_iso, now_iso, asset_id),
        )
        asset_repo.append_event(
            asset_id=asset_id,
            event_type="analysis_succeeded",
            actor=actor,
            payload={
                "run_id": run_id,
                "provider": res.provider,
                "model_name": res.model_name,
                "is_mock": res.is_mock,
                "verdict": verdict,
                "score": score,
                "action": action,
                "latency_ms": latency_ms,
            },
            created_at=now_iso,
            conn=conn,
        )

    return {
        "skipped": False,
        "asset_id": asset_id,
        "rel_path": asset["rel_path"],
        "run_id": run_id,
        "provider": res.provider,
        "model_name": res.model_name,
        "is_mock": res.is_mock,
        "verdict": verdict,
        "score": score,
        "action": action,
        "latency_ms": latency_ms,
        "parsed": parsed,
    }


def analyze_pending(
    db: InspirationDB,
    *,
    provider: AnalyzerProvider,
    limit: int = 20,
    force_rerun: bool = False,
) -> Dict[str, Any]:
    """Analyze pending extracted non-empty assets in deterministic order."""
    with db.read_conn() as conn:
        if force_rerun:
            rows = conn.execute(
                """
                SELECT asset_id, rel_path FROM inspiration_assets
                WHERE is_empty_content = 0 AND ingest_status IN ('extracted', 'analyzed', 'failed')
                ORDER BY rel_path ASC LIMIT ?
                """,
                (max(1, min(100, int(limit))),),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT asset_id, rel_path FROM inspiration_assets
                WHERE is_empty_content = 0 AND ingest_status = 'extracted'
                ORDER BY rel_path ASC LIMIT ?
                """,
                (max(1, min(100, int(limit))),),
            ).fetchall()

    results: List[Dict[str, Any]] = []
    errors: List[Dict[str, str]] = []
    for r in rows:
        aid = str(r["asset_id"])
        try:
            res = analyze_asset(db, aid, provider=provider, force_rerun=force_rerun)
            results.append(res)
        except Exception as exc:
            errors.append({"asset_id": aid, "rel_path": str(r["rel_path"]), "error": f"{type(exc).__name__}: {exc}"})

    return {
        "total_targeted": len(rows),
        "succeeded": len([x for x in results if not x.get("skipped")]),
        "skipped": len([x for x in results if x.get("skipped")]),
        "failed": len(errors),
        "results": results,
        "errors": errors,
    }


def export_batch_markdown_report(db: InspirationDB) -> str:
    """Render a concise, decision-ready Markdown review report for analyzed inspirations."""
    repo = InspirationAnalysisRepo(db)
    rows = repo.list_analyzed_summary()
    lines: List[str] = [
        "# Leo Studio 灵感中心 I2 · 第一批真实灵感分析报告",
        "",
        f"> 生成时间：{utc_now_iso()} | 资产数：{len(rows)} | 仅作为候选建议，不自动修改原件或写入 Growth OS",
        "",
        "## 总览排序（按商业与增长价值分降序）",
        "",
        "| 文件 | 价值判断 | 评分 | 建议动作 | 模型 | 核心一句话价值 |",
        "| :--- | :--- | :---: | :--- | :--- | :--- |",
    ]
    for r in rows:
        parsed = json.loads(r["parsed_json"]) if r.get("parsed_json") else {}
        summary = (parsed.get("summary") or "未分析").replace("\n", " ").replace("|", "/")
        model_tag = f"{r.get('provider')}/{r.get('model_name')}" + (" (MOCK)" if r.get("is_mock") else "")
        score_str = f"{float(r['value_score']):.2f}" if r.get("value_score") is not None else "--"
        lines.append(
            f"| {r['rel_path']} | {r.get('value_verdict') or '--'} | {score_str} | {r.get('action_recommendation') or '--'} | {model_tag} | {summary[:90]} |"
        )

    lines.extend(["", "## 逐份详拆（可直接立项的选题 / 爆款切口 / 可复用资产）", ""])
    for r in rows:
        if not r.get("parsed_json"):
            continue
        parsed = json.loads(r["parsed_json"])
        va = parsed.get("value_assessment") or {}
        ar = parsed.get("action_recommendation") or {}
        lines.append(f"### {r['rel_path']}（{va.get('verdict')} · {float(va.get('score', 0)):.2f} · {ar.get('action')}）")
        lines.append(f"- 核心价值：{parsed.get('summary', '')}")
        lines.append(f"- 评估依据：{va.get('why', '')}")
        lines.append(f"- 下一步动作：{ar.get('next_step', '')}")

        opps = parsed.get("growth_opportunities") or []
        if opps:
            lines.append("- 增长选题机会：")
            for o in opps:
                lines.append(f"  - [{o.get('target_platform')}] {o.get('topic_title')}（{o.get('expected_value')}）：{o.get('reason')}")

        angles = parsed.get("viral_angles") or []
        if angles:
            lines.append("- 爆款切入角度：")
            for a in angles:
                titles = " / ".join(a.get("title_ideas") or [])
                lines.append(f"  - [{a.get('target_platform')}] 冲突：{a.get('conflict')} | 情绪：{a.get('emotion')} | 备选标题：{titles} | 开头钩子：{a.get('opening_hook')}")

        reusables = parsed.get("reusable_assets") or []
        if reusables:
            lines.append("- 可复用资产：")
            for u in reusables:
                content_one_line = str(u.get("content") or "").replace("\n", " ")[:180]
                lines.append(f"  - [{u.get('kind')}] {u.get('name')}：{content_one_line}")

        if parsed.get("risk_note"):
            lines.append(f"- 风险提示：{parsed['risk_note']}")
        lines.append("")

    return "\n".join(lines)


def _persist_parsed_analysis(
    db: InspirationDB,
    *,
    asset: Dict[str, Any],
    run_id: str,
    provider_name: str,
    model_name: str,
    model_tier: str,
    is_mock: bool,
    raw_text: str,
    parsed: Dict[str, Any],
    latency_ms: int,
    actor: str,
) -> Dict[str, Any]:
    asset_id = str(asset["asset_id"])
    asset_repo = InspirationAssetRepo(db)
    analysis_repo = InspirationAnalysisRepo(db)
    now_iso = utc_now_iso()
    origin_type = "mock_rule" if is_mock else "ai_extracted"
    verdict = parsed["value_assessment"]["verdict"]
    score = parsed["value_assessment"]["score"]
    action = parsed["action_recommendation"]["action"]
    priority = "high" if action == "produce_now" else ("low" if action == "archive_reference" else "normal")

    with db.write_tx() as conn:
        analysis_repo.finish_run_success(
            conn,
            run_id=run_id,
            value_verdict=verdict,
            value_score=score,
            action_recommendation=action,
            raw_output_json=raw_text,
            parsed_json=json.dumps(parsed, ensure_ascii=False, sort_keys=True),
            latency_ms=latency_ms,
            finished_at=now_iso,
        )

        for opp in parsed["growth_opportunities"]:
            analysis_repo.insert_insight(
                conn,
                insight_id=f"insg_{uuid.uuid4().hex[:10]}",
                asset_id=asset_id,
                run_id=run_id,
                origin_type=origin_type,
                insight_kind="growth_opportunity",
                target_platform=str(opp.get("target_platform") or "general"),
                title=str(opp.get("topic_title") or "未命名选题"),
                body=f"预期价值：{opp.get('expected_value', '')}\n理由：{opp.get('reason', '')}",
                payload=opp,
                action_priority=priority,
                now_iso=now_iso,
            )

        for ang in parsed["viral_angles"]:
            titles = " / ".join(str(t) for t in (ang.get("title_ideas") or [])[:3])
            analysis_repo.insert_insight(
                conn,
                insight_id=f"insg_{uuid.uuid4().hex[:10]}",
                asset_id=asset_id,
                run_id=run_id,
                origin_type=origin_type,
                insight_kind="viral_angle",
                target_platform=str(ang.get("target_platform") or "general"),
                title=titles or str(ang.get("conflict") or "爆款切入角度"),
                body=(
                    f"痛点：{ang.get('pain_point', '')}\n"
                    f"冲突：{ang.get('conflict', '')}\n"
                    f"情绪：{ang.get('emotion', '')}\n"
                    f"开场钩子：{ang.get('opening_hook', '')}"
                ),
                payload=ang,
                action_priority=priority,
                now_iso=now_iso,
            )

        for item in parsed["reusable_assets"]:
            analysis_repo.insert_insight(
                conn,
                insight_id=f"insg_{uuid.uuid4().hex[:10]}",
                asset_id=asset_id,
                run_id=run_id,
                origin_type=origin_type,
                insight_kind=str(item["kind"]),
                target_platform="workflow" if item["kind"] in ("prompt", "workflow") else "general",
                title=item["name"],
                body=item["content"],
                payload=item,
                action_priority="normal",
                now_iso=now_iso,
            )

        conn.execute(
            """
            UPDATE inspiration_assets
            SET ingest_status = 'analyzed',
                summary = ?,
                quality_score = ?,
                latest_run_id = ?,
                analyzed_at = ?,
                last_error = NULL,
                updated_at = ?
            WHERE asset_id = ?
            """,
            (parsed["summary"], score, run_id, now_iso, now_iso, asset_id),
        )
        asset_repo.append_event(
            asset_id=asset_id,
            event_type="analysis_succeeded",
            actor=actor,
            payload={
                "run_id": run_id,
                "provider": provider_name,
                "model_name": model_name,
                "is_mock": is_mock,
                "verdict": verdict,
                "score": score,
                "action": action,
                "latency_ms": latency_ms,
            },
            created_at=now_iso,
            conn=conn,
        )

    return {
        "skipped": False,
        "asset_id": asset_id,
        "rel_path": asset["rel_path"],
        "run_id": run_id,
        "provider": provider_name,
        "model_name": model_name,
        "is_mock": is_mock,
        "verdict": verdict,
        "score": score,
        "action": action,
        "latency_ms": latency_ms,
        "parsed": parsed,
    }


def export_prompt_pack(
    db: InspirationDB,
    *,
    limit: int = 20,
    include_analyzed: bool = False,
    pack_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Export pending extracted inspiration assets as a self-contained external-agent task pack."""
    resolved_pack_id = pack_id or f"pack_{utc_now_iso().replace('-', '').replace(':', '')}_{uuid.uuid4().hex[:6]}"
    with db.read_conn() as conn:
        if include_analyzed:
            rows = conn.execute(
                """
                SELECT asset_id, rel_path, file_name, file_type, primary_category, title, file_sha256, ingest_status
                FROM inspiration_assets
                WHERE is_empty_content = 0 AND ingest_status IN ('extracted', 'analyzed', 'failed')
                ORDER BY rel_path ASC LIMIT ?
                """,
                (max(1, min(100, int(limit))),),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT asset_id, rel_path, file_name, file_type, primary_category, title, file_sha256, ingest_status
                FROM inspiration_assets
                WHERE is_empty_content = 0 AND ingest_status = 'extracted'
                ORDER BY rel_path ASC LIMIT ?
                """,
                (max(1, min(100, int(limit))),),
            ).fetchall()

        items: List[Dict[str, Any]] = []
        for r in rows:
            c_row = conn.execute(
                """
                SELECT extracted_text FROM inspiration_asset_contents
                WHERE asset_id = ?
                ORDER BY extracted_at DESC, content_id DESC LIMIT 1
                """,
                (r["asset_id"],),
            ).fetchone()
            raw_text = str(c_row["extracted_text"] or "") if c_row else ""
            if not raw_text.strip():
                continue
            item = dict(r)
            item["truncated"] = len(raw_text) > MAX_PROMPT_CHARS
            item["extracted_text"] = raw_text[:MAX_PROMPT_CHARS]
            items.append(item)

    md_lines: List[str] = [
        f"# Leo Studio 灵感中心 · 外部智能体分析任务包（{resolved_pack_id}）",
        "",
        f"> 批次 ID：`{resolved_pack_id}` | 生成时间：{utc_now_iso()} | 待分析素材数：{len(items)}",
        "> 用法：将本文件直接上传/粘贴给 Gemini 客户端、网页版、Claude 或其他有额度的智能体。",
        "> 返回结果保存为 JSON 文件后，执行：",
        f"> `/opt/homebrew/bin/python3.13 scripts/inspiration_analyze.py --db <你的db路径> --import-json <结果.json> --batch-id {resolved_pack_id}`",
        "",
        "## 一、角色与分析要求",
        "",
        _SYSTEM_PROMPT.strip(),
        "",
        "## 二、批量返回 JSON 外层格式（严格遵守）",
        "",
        "请只返回一个 JSON 对象，结构如下（不要用伪造数据冒充分析；如某条内容不足，请在 `value_assessment.verdict` 标记 `LOW_VALUE` 或 `REFERENCE_ONLY`）：",
        "",
        "```json",
        "{",
        f'  "batch_id": "{resolved_pack_id}",',
        '  "model_name": "填写实际分析模型名，例如 gemini-2.5-pro / gemini-desktop / claude-sonnet",',
        '  "results": [',
        "    {",
        '      "asset_id": "原样复制下方对应素材的 asset_id",',
        '      "rel_path": "原样复制相对路径（便于核对）",',
        '      "analysis": { ...严格遵守上方 insp_i2_business_v1 五大业务字段... }',
        "    }",
        "  ]",
        "}",
        "```",
        "",
        "## 三、额外汇总输出要求（可直接附在 JSON 之后的 Markdown 里）",
        "",
        "分析完所有素材后，请同时帮我提炼：",
        "1. 最值得做的 10 个内容选题（按涨粉/流量/变现潜力排序）。",
        "2. 短视频（视频号/抖音）与公众号的不同切入角度。",
        "3. 可以直接复用的提示词与生产工作流。",
        "4. 暂时不值得投入的素材及原因。",
        "",
        "---",
        "",
        "## 四、待分析素材全文",
        "",
    ]

    for idx, it in enumerate(items, start=1):
        md_lines.extend([
            f"### 素材 {idx}/{len(items)}：{it['rel_path']}",
            f"- `asset_id`: `{it['asset_id']}`",
            f"- `file_type`: `{it['file_type']}` | `primary_category`: `{it['primary_category']}` | `sha256_prefix`: `{str(it['file_sha256'])[:12]}`",
            f"- `title`: {it['title']}",
        ])
        if it["truncated"]:
            md_lines.append(f"- （注：原文超过 {MAX_PROMPT_CHARS} 字符，已安全截取前 {MAX_PROMPT_CHARS} 字符）")
        md_lines.extend([
            "",
            "````text",
            it["extracted_text"],
            "````",
            "",
        ])

    return {
        "batch_id": resolved_pack_id,
        "count": len(items),
        "asset_ids": [it["asset_id"] for it in items],
        "rel_paths": [it["rel_path"] for it in items],
        "markdown": "\n".join(md_lines),
    }


def _normalize_import_envelope(
    payload: Any,
    *,
    batch_id: Optional[str],
    default_model_name: str,
) -> Tuple[str, str, List[Dict[str, Any]]]:
    if isinstance(payload, list):
        resolved_batch = batch_id or f"imp_{utc_now_iso().replace('-', '').replace(':', '')}_{uuid.uuid4().hex[:6]}"
        return resolved_batch, default_model_name, payload
    if isinstance(payload, dict):
        resolved_batch = str(batch_id or payload.get("batch_id") or "").strip() or f"imp_{utc_now_iso().replace('-', '').replace(':', '')}_{uuid.uuid4().hex[:6]}"
        resolved_model = str(payload.get("model_name") or default_model_name).strip() or default_model_name
        if isinstance(payload.get("results"), list):
            return resolved_batch, resolved_model, payload["results"]
        if payload.get("asset_id"):
            return resolved_batch, resolved_model, [payload]
    raise ValueError("Import JSON must be a list of results, an object with 'results' list, or a single result object")


def import_external_analyses(
    db: InspirationDB,
    payload: Any,
    *,
    batch_id: Optional[str] = None,
    default_model_name: str = "external-agent",
    force_rerun: bool = False,
    actor: str = "external_import",
) -> Dict[str, Any]:
    """Validate and idempotently import external-agent analysis JSON with partial-success accounting."""
    resolved_batch, default_model, items = _normalize_import_envelope(
        payload,
        batch_id=batch_id,
        default_model_name=default_model_name,
    )
    asset_repo = InspirationAssetRepo(db)
    analysis_repo = InspirationAnalysisRepo(db)

    imported: List[Dict[str, Any]] = []
    skipped_duplicates: List[Dict[str, Any]] = []
    failed: List[Dict[str, Any]] = []

    for idx, entry in enumerate(items):
        if not isinstance(entry, dict):
            failed.append({"index": idx, "asset_id": None, "error": "Entry must be a JSON object"})
            continue

        asset_id = str(entry.get("asset_id") or "").strip()
        if not asset_id:
            failed.append({"index": idx, "asset_id": None, "error": "Missing asset_id"})
            continue

        detail = asset_repo.get_asset_detail(asset_id)
        if detail is None:
            failed.append({"index": idx, "asset_id": asset_id, "error": "Unknown asset_id"})
            continue

        asset = detail["asset"]
        if int(asset.get("is_empty_content") or 0) == 1:
            failed.append({"index": idx, "asset_id": asset_id, "error": "Cannot import analysis for empty asset"})
            continue

        model_name = str(entry.get("model_name") or default_model).strip() or default_model
        raw_analysis_obj = entry.get("analysis") if "analysis" in entry else {
            k: v for k, v in entry.items() if k not in ("asset_id", "rel_path", "provider", "model_name", "batch_id")
        }
        raw_text = (
            raw_analysis_obj
            if isinstance(raw_analysis_obj, str)
            else json.dumps(raw_analysis_obj, ensure_ascii=False, sort_keys=True)
        )
        raw_sha = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()

        # Idempotent check: skip if exact same raw JSON was already imported for this asset+hash
        if not force_rerun:
            with db.read_conn() as conn:
                existing_runs = conn.execute(
                    """
                    SELECT run_id, raw_output_json FROM inspiration_analysis_runs
                    WHERE asset_id = ? AND file_sha256 = ? AND provider = 'external_agent' AND status = 'succeeded'
                    """,
                    (asset_id, str(asset["file_sha256"])),
                ).fetchall()
            matched_run = None
            for er in existing_runs:
                existing_raw = str(er["raw_output_json"] or "")
                if hashlib.sha256(existing_raw.encode("utf-8")).hexdigest() == raw_sha:
                    matched_run = str(er["run_id"])
                    break
            if matched_run is not None:
                skipped_duplicates.append({
                    "index": idx,
                    "asset_id": asset_id,
                    "rel_path": asset["rel_path"],
                    "run_id": matched_run,
                    "reason": "duplicate_import",
                })
                continue

        run_id = f"run_ext_{utc_now_iso().replace('-', '').replace(':', '')}_{uuid.uuid4().hex[:6]}"
        analysis_repo.create_run(
            run_id=run_id,
            asset_id=asset_id,
            file_sha256=str(asset["file_sha256"]),
            provider="external_agent",
            model_name=model_name,
            model_tier="external_agent",
            is_mock=False,
            prompt_version=PROMPT_VERSION,
            schema_version=SCHEMA_VERSION,
        )
        asset_repo.append_event(
            asset_id=asset_id,
            event_type="analysis_started",
            actor=actor,
            payload={
                "run_id": run_id,
                "batch_id": resolved_batch,
                "provider": "external_agent",
                "model_name": model_name,
                "is_mock": False,
            },
        )

        try:
            parsed = validate_and_normalize_analysis(raw_text)
        except (json.JSONDecodeError, ValueError) as exc:
            analysis_repo.finish_run_failed(
                run_id=run_id,
                status="invalid_schema",
                error_code="INVALID_SCHEMA",
                error_message=str(exc),
                raw_output_json=raw_text,
            )
            now_iso = utc_now_iso()
            with db.write_tx() as conn:
                conn.execute(
                    "UPDATE inspiration_assets SET retry_count = retry_count + 1, last_error = ?, updated_at = ? WHERE asset_id = ?",
                    (f"import_invalid_schema: {exc}"[:500], now_iso, asset_id),
                )
                asset_repo.append_event(
                    asset_id=asset_id,
                    event_type="analysis_failed",
                    actor=actor,
                    payload={"run_id": run_id, "batch_id": resolved_batch, "error_code": "INVALID_SCHEMA", "error": str(exc)[:300]},
                    created_at=now_iso,
                    conn=conn,
                )
            failed.append({"index": idx, "asset_id": asset_id, "run_id": run_id, "error": f"INVALID_SCHEMA: {exc}"})
            continue

        res = _persist_parsed_analysis(
            db,
            asset=asset,
            run_id=run_id,
            provider_name="external_agent",
            model_name=model_name,
            model_tier="external_agent",
            is_mock=False,
            raw_text=raw_text,
            parsed=parsed,
            latency_ms=0,
            actor=actor,
        )
        res["batch_id"] = resolved_batch
        imported.append(res)

    if failed and (imported or skipped_duplicates):
        status = "partial"
    elif failed:
        status = "failed"
    else:
        status = "succeeded"

    return {
        "batch_id": resolved_batch,
        "status": status,
        "total_items": len(items),
        "imported_count": len(imported),
        "skipped_duplicate_count": len(skipped_duplicates),
        "failed_count": len(failed),
        "imported": imported,
        "skipped_duplicates": skipped_duplicates,
        "failed": failed,
    }
