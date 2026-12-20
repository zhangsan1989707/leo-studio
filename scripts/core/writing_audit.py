#!/usr/bin/env python3
"""
Leo Studio 共享人性化写作审查引擎 (scripts/core/writing_audit.py)

设计边界（轻量化策略层）：
- 纯本地静态规则与结构化质量评估，不调用任何付费 LLM API，不写数据库。
- 公共去 AI 味、防编造经历、事实信源底线共享；公众号 (wechat) 与今日头条 (toutiao) 平台人格独立。
- 支持 config/writing_strategy.json 中 enabled 总开关一键关闭，关闭后调用方无痛回退原有逻辑。
- 原则：以真实读者阅读体验、原创判断和信息增量为核心，绝不为了压低不可靠的 AI 检测率牺牲质量。
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_STRATEGY_PATH = ROOT_DIR / "config" / "writing_strategy.json"

FALLBACK_AI_CLICHE_WORDS = [
    "综上所述",
    "值得注意的是",
    "本质上",
    "这意味着",
    "总而言之",
    "不言而喻",
    "不可否认",
    "显而易见",
    "归根结底",
]


def load_writing_strategy(config_path: Path | None = None) -> dict[str, Any]:
    """读取共享写作策略配置；若文件缺失或损坏则安全降级为禁用态，不阻断生产链路。"""
    path = config_path or DEFAULT_STRATEGY_PATH
    if not path.is_file():
        return {"enabled": False, "version": "fallback", "common": {}, "platforms": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"enabled": False, "version": "fallback", "common": {}, "platforms": {}}
        return data
    except Exception:
        return {"enabled": False, "version": "fallback", "common": {}, "platforms": {}}


def is_strategy_enabled(strategy: dict[str, Any] | None = None) -> bool:
    cfg = strategy if strategy is not None else load_writing_strategy()
    return bool(cfg.get("enabled", False))


def get_ai_cliche_words(strategy: dict[str, Any] | None = None) -> list[str]:
    cfg = strategy if strategy is not None else load_writing_strategy()
    words = (cfg.get("common") or {}).get("ai_cliche_words")
    if isinstance(words, list) and words:
        return [str(w) for w in words if str(w).strip()]
    return list(FALLBACK_AI_CLICHE_WORDS)


def resolve_writing_profile(
    platform: str,
    meta: dict[str, Any] | None = None,
    strategy: dict[str, Any] | None = None,
) -> str:
    """解析文章使用的写作策略画像（优先读取 article.json 的 writingProfile，否则回退平台默认画像）。"""
    if isinstance(meta, dict):
        explicit = str(meta.get("writingProfile") or "").strip()
        if explicit:
            return explicit
    cfg = strategy if strategy is not None else load_writing_strategy()
    plat_key = _normalize_platform(platform)
    plat_cfg = (cfg.get("platforms") or {}).get(plat_key) or {}
    default_id = str(plat_cfg.get("profile_id") or "").strip()
    if default_id:
        return default_id
    return "wechat_deep_v1" if plat_key == "wechat" else "toutiao_news_v1"


def _normalize_platform(platform: str) -> str:
    p = str(platform or "").strip().lower()
    if p in ("wechat", "wechat_mp", "mp", "weixin"):
        return "wechat"
    if p in ("toutiao", "tt"):
        return "toutiao"
    raise ValueError(f"不支持的写作审查平台：{platform}（仅支持 wechat / toutiao）")


def _strip_code_blocks(md: str) -> str:
    return re.sub(r"```[\s\S]*?```", "", md)


def _strip_markdown_inline(text: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"`[^`]*`", "", text)
    text = re.sub(r"[#>*_~]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _extract_prose_paragraphs(md: str) -> list[str]:
    no_code = _strip_code_blocks(md)
    paras: list[str] = []
    for raw in re.split(r"\n\s*\n", no_code):
        s = raw.strip()
        if not s or s == "---":
            continue
        if s.startswith(("#", "!", "|", ">")):
            continue
        if re.match(r"^([-*]|\d+[.、])\s+", s):
            continue
        clean = _strip_markdown_inline(s)
        if clean:
            paras.append(clean)
    return paras


def _needs_factual_source(
    meta: dict[str, Any],
    prose_text: str,
    common_cfg: dict[str, Any],
) -> tuple[bool, list[str]]:
    """按文章类型与事实声明密度判断是否需要信源锚点，避免对纯观点/随笔机械报错。"""
    signals = common_cfg.get("factual_claim_signals") or {}
    reasons: list[str] = []

    if bool(meta.get("hasRealPersonOrEvent", False)):
        reasons.append("hasRealPersonOrEvent=true")

    track = str(meta.get("track") or "").strip().lower()
    factual_tracks = {str(t).strip().lower() for t in (signals.get("factual_tracks") or [])}
    if track and track in factual_tracks:
        reasons.append(f"track={track}")

    body_hits = 0
    for pat in signals.get("body_patterns") or []:
        try:
            body_hits += len(re.findall(str(pat), prose_text))
        except re.error:
            continue
    min_hits = int(signals.get("min_body_hits", 3))
    if body_hits >= min_hits:
        reasons.append(f"正文含{body_hits}处数据/官方事实声明")

    return bool(reasons), reasons


def _grade_from_score(score: int, has_errors: bool) -> str:
    if has_errors:
        return "C"
    if score >= 90:
        return "S"
    if score >= 80:
        return "A"
    if score >= 68:
        return "B"
    return "C"


def audit_writing(
    platform: str,
    title: str,
    body_md: str,
    meta: dict[str, Any] | None = None,
    strategy: dict[str, Any] | None = None,
    has_sources_file: bool = False,
) -> dict[str, Any]:
    """
    执行共享 + 平台独立的人性化写作审查。

    返回字段：
    - enabled: bool（为 False 时调用方应回退原有逻辑）
    - platform / profile / strategyVersion
    - errors: list[str]（硬门槛问题）
    - warnings: list[str]（温和提醒，避免静态规则误伤好文章）
    - deductions: int（累计扣分，便于头条/公众号复用）
    - score: int | None（0-100 写作自然度与适配健康分）
    - grade: str | None（S/A/B/C）
    - breakdown / metrics: 结构化分项与指标
    """
    plat_key = _normalize_platform(platform)
    cfg = strategy if strategy is not None else load_writing_strategy()
    meta_dict = meta if isinstance(meta, dict) else {}
    profile_id = resolve_writing_profile(plat_key, meta_dict, cfg)
    version = str(cfg.get("version") or "1.0.0")

    if not is_strategy_enabled(cfg):
        return {
            "enabled": False,
            "platform": plat_key,
            "profile": profile_id,
            "strategyVersion": version,
            "errors": [],
            "warnings": [],
            "deductions": 0,
            "score": None,
            "grade": None,
            "breakdown": {},
            "metrics": {},
        }

    common_cfg = cfg.get("common") or {}
    plat_cfg = (cfg.get("platforms") or {}).get(plat_key) or {}
    checks = plat_cfg.get("checks") or {}
    deduct_cfg = plat_cfg.get("deductions") or {}

    errors: list[str] = []
    warnings: list[str] = []
    deductions = 0
    natural_deduct = 0
    pacing_deduct = 0
    fact_deduct = 0

    prose_md = _strip_code_blocks(body_md or "")
    paragraphs = _extract_prose_paragraphs(body_md or "")
    prose_text = "\n".join(paragraphs)

    # 1. 首段通稿腔检查
    pr_opening_hit = False
    if checks.get("pr_opening", True) and paragraphs:
        first_para = paragraphs[0]
        for pat in common_cfg.get("pr_opening_patterns") or []:
            if re.search(str(pat), first_para):
                pr_opening_hit = True
                break
        if pr_opening_hit:
            d = int(deduct_cfg.get("pr_opening", 6))
            deductions += d
            natural_deduct += d
            if plat_key == "toutiao":
                warnings.append("首段疑似「近日/日前/随着AI发展」式通稿开头，建议改为直给事实或真人聊天口吻")
            else:
                warnings.append("首段疑似「近日/随着……发展」式新闻通稿开头，建议改从具体冲突、数字或真实问题切入")

    # 2. AI 套话与机械转折检查（带 min_hits 阈值防误伤）
    ai_cfg = plat_cfg.get("ai_flavor") or {}
    ai_hits_desc: list[str] = []
    ai_hit_count = 0

    for item in common_cfg.get("ai_flavor_patterns") or []:
        pat = str(item.get("pattern") or "")
        label = str(item.get("label") or "AI 腔表达")
        min_hits = int(item.get("min_hits", 1))
        if not pat:
            continue
        found = re.findall(pat, prose_md)
        if len(found) >= min_hits:
            sample_raw = found[0]
            sample = sample_raw if isinstance(sample_raw, str) else sample_raw[0]
            ai_hits_desc.append(f"{label}「{str(sample)[:14]}」×{len(found)}")
            ai_hit_count += len(found)

    # 兼容公众号原有词表中未被 pattern 覆盖的词汇（如 本质上/这意味着/不言而喻/归根结底）
    extra_word_hits: dict[str, int] = {}
    for w in get_ai_cliche_words(cfg):
        if w in ("值得注意的是", "总而言之", "综上所述", "显而易见"):
            continue  # 已由 formal_transition 统计，避免重复计次
        c = prose_md.count(w)
        if c > 0:
            extra_word_hits[w] = c
            ai_hit_count += c
    if extra_word_hits:
        extra_str = "、".join(f"{k}×{v}" for k, v in extra_word_hits.items())
        ai_hits_desc.append(f"高频过渡词({extra_str})")

    mech_hits: list[str] = []
    if checks.get("mechanical_transitions", True):
        for mset in common_cfg.get("mechanical_transition_sets") or []:
            tokens = [str(t) for t in (mset.get("tokens") or []) if str(t)]
            if tokens and all(tok in prose_md for tok in tokens):
                label = str(mset.get("label") or "/".join(tokens))
                mech_hits.append(label)
                ai_hits_desc.append(label)
                ai_hit_count += 1

    warn_min_hits = int(ai_cfg.get("warn_min_hits", 1))
    if ai_hit_count >= warn_min_hits and ai_hits_desc:
        per_hit = int(ai_cfg.get("per_hit_deduction", 4))
        max_ded = int(ai_cfg.get("max_deduction", 16))
        d = min(max_ded, per_hit * len(ai_hits_desc))
        deductions += d
        natural_deduct += d
        if plat_key == "toutiao":
            warnings.append(
                f"去AI味提醒：命中 {len(ai_hits_desc)} 类典型AI腔（{'、'.join(ai_hits_desc[:4])}），建议改成口语大白话"
            )
        else:
            warnings.append(
                f"去AI味提醒：检测到 {len(ai_hits_desc)} 类模板化表达（{'、'.join(ai_hits_desc[:4])}），建议替换为自然过渡与具体判断"
            )

    # 3. 段落长度节奏检查（双平台独立阈值，防误伤公众号深度长段）
    pace_cfg = plat_cfg.get("paragraph_pacing") or {}
    max_para_chars = int(pace_cfg.get("max_chars", 260 if plat_key == "wechat" else 160))
    warn_min_long = int(pace_cfg.get("warn_min_long_paragraphs", 3 if plat_key == "wechat" else 1))
    long_paras = [p for p in paragraphs if len(p) > max_para_chars]
    if len(long_paras) >= warn_min_long:
        d = int(pace_cfg.get("deduction", 5))
        deductions += d
        pacing_deduct += d
        if plat_key == "toutiao":
            warnings.append(f"有 {len(long_paras)} 个自然段超过 {max_para_chars} 字，建议拆成 2–3 句短段，手机刷起来更轻松")
        else:
            warnings.append(f"有 {len(long_paras)} 个自然段超过 {max_para_chars} 字，建议适当拆分以改善手机端阅读呼吸感")

    # 4. 加粗密度检查（双平台独立阈值：公众号 ≤18，头条 ≤8）
    bold_cfg = plat_cfg.get("bold_density") or {}
    max_bold = int(bold_cfg.get("max_spans", 18 if plat_key == "wechat" else 8))
    bold_spans = re.findall(r"\*\*[^*\n]+\*\*", prose_md)
    if len(bold_spans) > max_bold:
        d = int(bold_cfg.get("deduction", 4))
        deductions += d
        pacing_deduct += d
        warnings.append(
            f"正文加粗达 {len(bold_spans)} 处（AI 排版味偏重），建议精简到 ≤{max_bold} 处，只加粗最关键数字或结论"
        )

    # 5. 结尾强行升华/套话检查
    closing_hit = False
    if checks.get("closing_cliche", True) and prose_text:
        tail = prose_text[-260:]
        for pat in common_cfg.get("closing_cliche_patterns") or []:
            m = re.search(str(pat), tail)
            if m:
                closing_hit = True
                d = int(deduct_cfg.get("closing_cliche", 4))
                deductions += d
                natural_deduct += d
                warnings.append(f"结尾命中套路化收束语「{m.group(0)}」，建议用具体判断或自然留白收尾")
                break

    # 6. 疑似编造个人经历/采访重点核查（允许 firstHandVerified=true 显式声明真实一手经历）
    fabricated_hits: list[str] = []
    first_hand_verified = bool(meta_dict.get("firstHandVerified", False))
    if checks.get("fabricated_experience", True) and not first_hand_verified:
        for item in common_cfg.get("fabricated_experience_patterns") or []:
            pat = str(item.get("pattern") or "")
            label = str(item.get("label") or "疑似编造个人经历")
            if not pat:
                continue
            for m in re.finditer(pat, prose_md):
                snippet = m.group(0).strip()
                fabricated_hits.append(f"{label}「{snippet[:18]}」")
        if fabricated_hits:
            d = int(deduct_cfg.get("fabricated_experience", 15))
            deductions += d
            fact_deduct += d
            warnings.append(
                f"【真实性重点提醒】检测到疑似虚构个人经历/采访表述（{'、'.join(fabricated_hits[:3])}）。"
                "严禁为增加真人感编造经历或对话；若确为作者本人真实一手经历，请在 article.json 标记 firstHandVerified: true"
            )

    # 7. 事实优先的信源锚点检查（按文章类型与事实声明密度判断，不对纯观点文机械报错）
    requires_source, fact_reasons = _needs_factual_source(meta_dict, prose_text, common_cfg)
    has_source_url = bool(str(meta_dict.get("sourceUrl") or "").strip())
    has_source_anchor = has_source_url or bool(has_sources_file)
    if checks.get("factual_source_anchor", True) and requires_source and not has_source_anchor:
        d = int(deduct_cfg.get("missing_source_when_factual", 4))
        deductions += d
        fact_deduct += d
        reason_hint = "、".join(fact_reasons[:2])
        warnings.append(
            f"article.json 未填写 sourceUrl 一手信源链接（触发依据：{reason_hint}），建议补齐以便核验事实"
        )

    score = max(0, min(100, 100 - deductions))
    grade = _grade_from_score(score, bool(errors))

    return {
        "enabled": True,
        "platform": plat_key,
        "profile": profile_id,
        "strategyVersion": version,
        "errors": errors,
        "warnings": warnings,
        "deductions": deductions,
        "score": score,
        "grade": grade,
        "breakdown": {
            "naturalExpression": max(0, 45 - natural_deduct),
            "pacingAndFormat": max(0, 25 - pacing_deduct),
            "factAndAuthenticity": max(0, 30 - fact_deduct),
        },
        "metrics": {
            "aiFlavorHits": ai_hit_count,
            "aiFlavorDetails": ai_hits_desc,
            "mechanicalTransitions": mech_hits,
            "prOpeningHit": pr_opening_hit,
            "closingClicheHit": closing_hit,
            "longParagraphCount": len(long_paras),
            "maxParagraphChars": max_para_chars,
            "boldCount": len(bold_spans),
            "maxBoldSpans": max_bold,
            "fabricatedExperienceHits": fabricated_hits,
            "firstHandVerified": first_hand_verified,
            "requiresSourceUrl": requires_source,
            "factualReasons": fact_reasons,
            "hasSourceAnchor": has_source_anchor,
        },
    }


def _cli_main() -> int:
    parser = argparse.ArgumentParser(description="Leo Studio 共享人性化写作审查 CLI")
    parser.add_argument("article_path", help="article.md 路径或包含 article.json/article.md 的文章目录")
    parser.add_argument(
        "--platform",
        choices=["wechat", "toutiao", "both"],
        default="both",
        help="审查平台策略（默认 both，可同时对比公众号与头条标准）",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="以 JSON 格式输出")
    args = parser.parse_args()

    target = Path(args.article_path).resolve()
    if target.is_dir():
        art_dir = target
        md_path = art_dir / "article.md"
        meta_path = art_dir / "article.json"
    else:
        md_path = target
        art_dir = target.parent
        meta_path = art_dir / "article.json"

    md_text = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    title = str(meta.get("title") or md_path.stem).strip()
    src_file = art_dir / "sources.md"
    has_sources = src_file.is_file() and bool(src_file.read_text(encoding="utf-8").strip())

    platforms = ["wechat", "toutiao"] if args.platform == "both" else [args.platform]
    results = {
        p: audit_writing(p, title=title, body_md=md_text, meta=meta, has_sources_file=has_sources)
        for p in platforms
    }

    if args.as_json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0

    for p, res in results.items():
        print(f"=== [{p}] profile={res['profile']} enabled={res['enabled']} score={res['score']}/{res['grade']} ===")
        for e in res["errors"]:
            print(f"  ERROR: {e}")
        for w in res["warnings"]:
            print(f"  WARN:  {w}")
        if not res["errors"] and not res["warnings"]:
            print("  ✅ 无告警")
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli_main())
