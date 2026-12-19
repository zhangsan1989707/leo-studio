"""统一选题评分与 S / A / B / C / D 分级引擎。

四维 100 分制（每维 0–25 分）：
- heat: 时效热度 / 媒体信号 / 紧迫性
- fit: 账号赛道与目标平台匹配度（结合 config/winning_weights.json）
- hook: 标题钩子、数字冲击力与爆款结构
- execution: 制作可行性 / 成片就绪度 / 排期就绪度

分级阈值：
- S >= 85（必做爆款）
- A >= 72（优先制作）
- B >= 58（可做备选）
- C >= 42（谨慎观察）
- D <  42（建议放弃）
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
WINNING_WEIGHTS_FILE = ROOT_DIR / "config" / "winning_weights.json"

GRADE_LABELS: dict[str, str] = {
    "S": "必做爆款",
    "A": "优先制作",
    "B": "可做备选",
    "C": "谨慎观察",
    "D": "建议放弃",
}

GRADE_FLOOR: dict[str, int] = {
    "S": 88,
    "A": 76,
    "B": 62,
    "C": 46,
    "D": 30,
}

_CRISIS_WORDS = (
    "死线", "倒计时", "叫停", "警报", "卡死", "失控", "封杀", "突发",
    "暴跌", "暴涨", "认栽", "连夜", "紧急", "崩盘", "登顶", "超越", "翻倍",
)
_TOOL_HOOK_WORDS = (
    "万星", "开源", "神器", "平替", "免费", "白嫖", "一键", "本地",
    "接管", "复刻", "github", "mcp", "agent", "cli", "实测",
)
_SCIENCE_HOOK_WORDS = (
    "为什么", "灯塔", "大脑", "宇宙", "自然", "nature", "science",
    "首次", "突破", "反转", "真相", "居然", "从不", "偏要",
)
_BIGTECH_WORDS = (
    "openai", "gpt", "claude", "anthropic", "google", "谷歌", "英伟达",
    "nvidia", "deepseek", "马斯克", "黄仁勋", "苹果", "微软", "meta",
    "特斯拉", "字节", "阿里", "腾讯", "华为", "量子", "芯片", "算力",
)
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?(?:\s*(?:万|亿|倍|%|k|K|M|B|小时|分钟|秒|天|年|美元|元|星))?")


def _load_weights() -> dict[str, Any]:
    if WINNING_WEIGHTS_FILE.is_file():
        try:
            data = json.loads(WINNING_WEIGHTS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"track_bonus": {}, "boost_keywords": {}, "penalty_keywords": {}}


def _clamp(val: float, lo: int = 0, hi: int = 25) -> int:
    return max(lo, min(hi, int(round(val))))


def grade_from_score(total: float) -> tuple[str, str]:
    t = int(round(total))
    if t >= 85:
        return "S", GRADE_LABELS["S"]
    if t >= 72:
        return "A", GRADE_LABELS["A"]
    if t >= 58:
        return "B", GRADE_LABELS["B"]
    if t >= 42:
        return "C", GRADE_LABELS["C"]
    return "D", GRADE_LABELS["D"]


def score_topic_candidate(
    *,
    title: str = "",
    summary: str = "",
    track: str = "",
    platform: str = "",
    timeliness: str = "",
    potential: str = "",
    numbers: str = "",
    logic: str = "",
    readiness: str = "",
    source_count: int = 0,
    raw_score: float | None = None,
    already_covered: bool = False,
    manual_grade: str = "",
    extra_reasons: list[str] | None = None,
    weights: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """计算统一 0–100 分与四维拆解，返回标准 scoreCard 结构。"""
    w = weights if isinstance(weights, dict) else _load_weights()
    full_text = f"{title} {summary} {numbers} {logic}".lower()
    reasons: list[str] = []

    # 1. heat (0-25): 时效性、信号源数量、热榜/突发信号
    heat = 12.0
    tl = (timeliness or "").lower()
    if any(k in tl for k in ("🔥", "爆", "热点", "首发", "48h", "实时", "突发", "必做", "紧迫")):
        heat += 9.0
        reasons.append("强时效/实时热点窗口")
    elif any(k in tl for k in ("常青", "长尾", "随时", "稳定", "自建")):
        heat += 4.0
    if source_count >= 5:
        heat += 10.0
        reasons.append(f"{source_count} 路信源交叉验证")
    elif source_count >= 2:
        heat += 6.0
    if any(k in full_text for k in _BIGTECH_WORDS):
        heat += 4.0
    if raw_score is not None and raw_score > 0:
        # 兼容外部 0–100 原始分（如 trend_scout / 公众号分数）
        if raw_score <= 100:
            heat = max(heat, min(25.0, raw_score * 0.25))
        elif raw_score >= 150:
            heat += 5.0
    heat_i = _clamp(heat, 0, 25)

    # 2. fit (0-25): 账号赛道 + winning_weights 命中度
    fit = 13.0
    tr = (track or "").strip().lower()
    t_bonus = (w.get("track_bonus") or {}).get(tr)
    if isinstance(t_bonus, (int, float)):
        fit += float(t_bonus) * 0.45
    if tr in ("ai_tools", "开源工具", "bigtech_capital", "深度热点", "cinematic_essay", "情感视觉"):
        fit += 5.0
    elif tr in ("extreme_science", "科普百科", "ai_frontier", "ai_tools_config", "工具实测"):
        fit += 3.5

    boost_hits: list[str] = []
    for kw, kw_w in (w.get("boost_keywords") or {}).items():
        if kw and kw.lower() in full_text and isinstance(kw_w, (int, float)):
            fit += min(4.0, float(kw_w) * 0.25)
            boost_hits.append(kw)
    if boost_hits:
        reasons.append(f"命中高转化词「{'/'.join(boost_hits[:2])}」")

    pen_hits: list[str] = []
    for kw, kw_w in (w.get("penalty_keywords") or {}).items():
        if kw and kw.lower() in full_text and isinstance(kw_w, (int, float)):
            fit += float(kw_w) * 0.35
            pen_hits.append(kw)
    if pen_hits:
        reasons.append(f"含降权词「{pen_hits[0]}」")

    if platform == "douyin" and any(k in full_text for k in _TOOL_HOOK_WORDS):
        fit += 4.0
    elif platform == "wechat_mp" and any(k in full_text for k in _CRISIS_WORDS):
        fit += 4.0
    elif platform == "wechat_channels" and any(k in full_text for k in _SCIENCE_HOOK_WORDS):
        fit += 4.0
    fit_i = _clamp(fit, 0, 25)

    # 3. hook (0-25): 爆款潜力星级 + 数字冲击 + 情绪/反差钩子
    hook = 11.0
    star_cnt = (potential or "").count("⭐") + (potential or "").count("★")
    if star_cnt >= 5:
        hook += 9.0
    elif star_cnt == 4:
        hook += 6.0
    elif star_cnt == 3:
        hook += 3.0
    if numbers or _NUMBER_RE.search(title or ""):
        hook += 4.0
        reasons.append("具备具体数字/对比锚点")
    if any(k in full_text for k in _CRISIS_WORDS) or any(k in full_text for k in _TOOL_HOOK_WORDS):
        hook += 4.0
    if "?" in (title or "") or "？" in (title or "") or "为什么" in (title or ""):
        hook += 2.0
    if logic and len(logic) >= 12:
        hook += 2.0
    hook_i = _clamp(hook, 0, 25)

    # 4. execution (0-25): 制作就绪度 / 可落地性 / 去重
    execution = 15.0
    rd = (readiness or "").strip().lower()
    if rd == "scheduled":
        execution = 25.0
        reasons.append("已排期定时，直接执行")
    elif rd == "ready":
        execution = 23.0
        reasons.append("成片/排版已就绪")
    elif rd in ("needs_render", "needs_build"):
        execution = 17.0
    elif rd == "idea":
        execution = 14.0
    if already_covered:
        execution = max(4.0, execution - 10.0)
        reasons.append("工作区已有同主题内容")
    execution_i = _clamp(execution, 0, 25)

    total = heat_i + fit_i + hook_i + execution_i
    grade, label = grade_from_score(total)

    mg = (manual_grade or "").strip().upper()
    manual_override = False
    if mg in GRADE_LABELS:
        # 尊重用户显式人工定级（如新建自定义选题时手动选定 S/A/B/C/D）
        manual_override = True
        grade = mg
        label = GRADE_LABELS[mg]
        floor = GRADE_FLOOR[mg]
        if grade == "S" and total < 85:
            total = floor
        elif grade == "A" and not (72 <= total < 85):
            total = floor
        elif grade == "B" and not (58 <= total < 72):
            total = floor
        elif grade == "C" and not (42 <= total < 58):
            total = floor
        elif grade == "D" and total >= 42:
            total = floor

    merged_reasons: list[str] = []
    for r in (extra_reasons or []) + reasons:
        rs = str(r or "").strip()
        if rs and rs not in merged_reasons:
            merged_reasons.append(rs)

    return {
        "total": int(max(0, min(100, total))),
        "grade": grade,
        "label": label,
        "dimensions": {
            "heat": heat_i,
            "fit": fit_i,
            "hook": hook_i,
            "execution": execution_i,
        },
        "reasons": merged_reasons[:3],
        "manualOverride": manual_override,
    }


def score_idea(idea: dict[str, Any], weights: dict[str, Any] | None = None) -> dict[str, Any]:
    """为灵感库条目生成标准 scoreCard。"""
    raw_prio = str(idea.get("priority") or "").strip().upper()
    is_custom = idea.get("source") == "custom"
    # 自定义选题且明确选了 S/A/B/C/D 时作为 manual_grade 生效；IDEAS.md 的 S/C 仅作为热度提示
    manual_grade = raw_prio if (is_custom and raw_prio in GRADE_LABELS) else ""
    timeliness = str(idea.get("timeliness") or "")
    if not is_custom and raw_prio == "S" and "🔥" not in timeliness:
        timeliness = f"🔥 {timeliness}"
    return score_topic_candidate(
        title=str(idea.get("title") or ""),
        summary=str(idea.get("topic") or ""),
        track=str(idea.get("mainType") or ""),
        timeliness=timeliness,
        potential=str(idea.get("potential") or ""),
        numbers=str(idea.get("numbers") or ""),
        logic=str(idea.get("logic") or ""),
        readiness="idea",
        already_covered=bool(idea.get("hasEpisode")),
        manual_grade=manual_grade,
        weights=weights,
    )


def attach_candidate_score_card(cand: dict[str, Any] | None, platform: str = "") -> dict[str, Any] | None:
    """为明日/今日排期候选卡片附加 scoreCard（就地更新并返回）。"""
    if not isinstance(cand, dict):
        return cand
    if isinstance(cand.get("scoreCard"), dict):
        return cand
    cand["scoreCard"] = score_topic_candidate(
        title=str(cand.get("title") or ""),
        summary=str(cand.get("tip") or ""),
        track=str(cand.get("category") or ""),
        platform=platform,
        timeliness="🔥 实时" if "实时" in str(cand.get("readinessLabel") or "") else "",
        readiness=str(cand.get("readiness") or ""),
        raw_score=float(cand["score"]) if isinstance(cand.get("score"), (int, float)) else None,
        extra_reasons=[str(r) for r in (cand.get("reasons") or [])[:2]],
    )
    return cand


def score_topic_suggestion(item: dict[str, Any]) -> dict[str, Any]:
    """为看板「今日选题建议」条目生成 scoreCard。"""
    title = str(item.get("title") or "")
    is_hot = "🔥" in title or "实时" in str(item.get("evidence") or "")
    return score_topic_candidate(
        title=title,
        summary=str(item.get("why") or ""),
        track=str(item.get("category") or ""),
        platform=str(item.get("targetPlatform") or ""),
        timeliness="🔥 实时热点" if is_hot else "常青",
        potential="⭐⭐⭐⭐⭐" if str(item.get("priority") or "").upper() == "S" else "⭐⭐⭐⭐",
        readiness="idea",
        extra_reasons=[str(item.get("evidence") or "")] if item.get("evidence") else [],
    )


def enrich_trends_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """为热点雷达列表批量注入 scoreCard 并按评分降序。"""
    if not isinstance(payload, dict):
        return payload
    items = payload.get("items")
    if not isinstance(items, list):
        return payload
    weights = _load_weights()
    for it in items:
        if not isinstance(it, dict):
            continue
        raw_sc = it.get("score")
        raw_num = float(raw_sc) if isinstance(raw_sc, (int, float)) else None
        tier = str(it.get("tier") or "").strip().upper()
        is_realtime = tier in ("REALTIME", "S", "A")
        if tier == "S" or (is_realtime and raw_num is not None and raw_num >= 80):
            pot = "⭐⭐⭐⭐⭐"
        elif is_realtime or (raw_num is not None and raw_num >= 65):
            pot = "⭐⭐⭐⭐"
        else:
            pot = "⭐⭐⭐"
        it["scoreCard"] = score_topic_candidate(
            title=str(it.get("title") or ""),
            summary=str(it.get("summary") or it.get("heat") or ""),
            track=str(it.get("track") or ""),
            timeliness="🔥 实时热点" if is_realtime else "热点平台",
            potential=pot,
            raw_score=raw_num,
            already_covered=bool(it.get("alreadyCovered")),
            weights=weights,
        )
    return payload


def _safe_int(val: Any) -> int:
    if isinstance(val, bool):
        return 0
    if isinstance(val, (int, float)):
        return int(val)
    s = str(val or "").strip()
    if not s:
        return 0
    m = re.search(r"\d+", s)
    return int(m.group(0)) if m else 0


def enrich_event_hub_payload(hub: dict[str, Any]) -> dict[str, Any]:
    """为事件中心（hotTopics / selectedItems / douyinHot / weiboHot / wechatChannelsHot）批量注入 scoreCard。"""
    if not isinstance(hub, dict):
        return hub
    weights = _load_weights()

    for key, default_timeliness in (
        ("hotTopics", "🔥 实时热榜"),
        ("selectedItems", "🔥 精选快讯"),
        ("douyinHot", "🔥 抖音热榜"),
        ("weiboHot", "🔥 微博热搜"),
        ("wechatChannelsHot", "🔥 视频号热点"),
    ):
        arr = hub.get(key)
        if not isinstance(arr, list):
            continue
        for it in arr:
            if not isinstance(it, dict):
                continue
            title = str(it.get("title") or it.get("word") or it.get("name") or "")
            summary = str(it.get("summary") or it.get("reason") or it.get("desc") or "")
            src_cnt = _safe_int(it.get("sourceCount") or it.get("signalCount") or it.get("hotValue") or 0)
            norm_src = min(10, src_cnt) if src_cnt < 100 else 6
            plat_hint = "douyin" if key == "douyinHot" else ("wechat_channels" if key == "wechatChannelsHot" else "")
            it["scoreCard"] = score_topic_candidate(
                title=title,
                summary=summary,
                track=str(it.get("category") or it.get("track") or ""),
                platform=plat_hint,
                timeliness=default_timeliness,
                source_count=norm_src,
                raw_score=float(it["score"]) if isinstance(it.get("score"), (int, float)) else None,
                weights=weights,
            )
    return hub


# ============================================================================
# V2 六维选题评估模型（支持 known / unknown、覆盖率、置信度、账号维度）
# ============================================================================

EVALUATION_WEIGHTS_FILE = ROOT_DIR / "config" / "evaluation_weights.json"
SIX_DIM_KEYS: tuple[str, ...] = (
    "heat",
    "follower_growth",
    "monetization",
    "differentiation",
    "timeliness",
    "feasibility",
)

_DEFAULT_EVAL_WEIGHTS: dict[str, Any] = {
    "version": "v2_6dim_known_unknown",
    "total_max_score": 100,
    "dimensions": {
        "heat": {"label": "热度潜力", "weight": 20, "description": "事件关注度、跨平台讨论量与传播趋势"},
        "follower_growth": {"label": "涨粉潜力", "weight": 25, "description": "是否契合目标账号受众痛点，易于引发关注与收藏"},
        "monetization": {"label": "变现潜力", "weight": 20, "description": "是否具备商业转化、工具/服务承接或高客单受众价值"},
        "differentiation": {"label": "内容差异化", "weight": 15, "description": "是否能给出独特观点、反共识视角或实操切入角度"},
        "timeliness": {"label": "时效性", "weight": 10, "description": "是否处于讨论窗口期、值得立即跟进发布"},
        "feasibility": {"label": "制作可行性", "weight": 10, "description": "是否具备可靠事实来源、实测条件或可视化素材"},
    },
    "thresholds": {
        "high_potential_score": 78,
        "min_coverage_for_high_confidence": 0.85,
        "min_coverage_for_medium_confidence": 0.55,
    },
    "account_defaults": {
        "account_positioning": "route_a_personal_geek",
        "content_track": "ai_tools_practice",
        "target_platform": "wechat_channels",
    },
}

_MONETIZATION_STRONG_WORDS = (
    "变现", "赚钱", "商业", "副业", "客单", "接单", "外包", "付费", "订阅",
    "工作流", "自动化", "提效", "降本", "教程", "模板", "工具", "插件",
    "agent", "mcp", "claude", "cursor", "openclaw", "codex", "api", "saas", "出海",
)
_FEASIBILITY_STRONG_WORDS = (
    "开源", "github", "实测", "对比", "教程", "步骤", "报告", "数据",
    "论文", "发布", "更新", "演示", "demo", "代码", "文档", "案例",
)
_DIFF_STRONG_WORDS = (
    "真相", "反转", "误区", "底层", "拆解", "实测", "坑", "为什么",
    "对比", "复盘", "被低估", "别再", "其实", "本质", "第一性",
)


def load_evaluation_weights() -> dict[str, Any]:
    """读取六维评估权重配置（config/evaluation_weights.json），缺失时回退内置默认值。"""
    if EVALUATION_WEIGHTS_FILE.is_file():
        try:
            data = json.loads(EVALUATION_WEIGHTS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("dimensions"), dict):
                return data
        except Exception:
            pass
    return json.loads(json.dumps(_DEFAULT_EVAL_WEIGHTS))


def recalculate_6dim_from_breakdown(
    breakdown: dict[str, dict[str, Any]],
    weights_cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """根据六维 breakdown 重新计算有效总分、覆盖率与置信度。

    规则：
    - 仅 status == 'known' 且 score 非空的维度参与有效权重分母。
    - 未知维度不计入分母，不伪造 0 分或占位分，统一标记 pending_label='待补充'。
    - total_score = round((known_score_sum / effective_weight) * 100, 1)，若全部未知则为 None。
    """
    cfg = weights_cfg if isinstance(weights_cfg, dict) else load_evaluation_weights()
    dims_cfg = cfg.get("dimensions") or _DEFAULT_EVAL_WEIGHTS["dimensions"]
    thresholds = cfg.get("thresholds") or _DEFAULT_EVAL_WEIGHTS["thresholds"]

    normalized: dict[str, dict[str, Any]] = {}
    total_max_weight = 0.0
    effective_weight = 0.0
    known_score_sum = 0.0
    known_dim_count = 0
    missing_dims: list[str] = []

    for key in SIX_DIM_KEYS:
        meta = dims_cfg.get(key) or _DEFAULT_EVAL_WEIGHTS["dimensions"][key]
        max_w = float(meta.get("weight", 10))
        label = str(meta.get("label") or key)
        total_max_weight += max_w

        raw = breakdown.get(key) if isinstance(breakdown, dict) else None
        raw = raw if isinstance(raw, dict) else {}
        raw_status = str(raw.get("status") or "unknown").strip().lower()
        raw_score = raw.get("score")

        if raw_status == "known" and isinstance(raw_score, (int, float)) and not isinstance(raw_score, bool):
            clamped = round(max(0.0, min(max_w, float(raw_score))), 1)
            effective_weight += max_w
            known_score_sum += clamped
            known_dim_count += 1
            normalized[key] = {
                "key": key,
                "label": label,
                "max_weight": max_w,
                "status": "known",
                "score": clamped,
                "evidence": str(raw.get("evidence") or "").strip() or "已评估",
                "source": str(raw.get("source") or "local_rule").strip(),
                "origin": str(raw.get("origin") or "rule").strip(),
                "pending_label": None,
            }
        else:
            missing_dims.append(label)
            normalized[key] = {
                "key": key,
                "label": label,
                "max_weight": max_w,
                "status": "unknown",
                "score": None,
                "evidence": str(raw.get("evidence") or "").strip() or "证据不足，待补充",
                "source": str(raw.get("source") or "local_rule").strip(),
                "origin": str(raw.get("origin") or "rule").strip(),
                "pending_label": "待补充",
            }

    coverage_ratio = round(effective_weight / total_max_weight, 4) if total_max_weight > 0 else 0.0
    if effective_weight > 0:
        final_score: float | None = round(max(0.0, min(100.0, (known_score_sum / effective_weight) * 100.0)), 1)
    else:
        final_score = None

    hi_cov = float(thresholds.get("min_coverage_for_high_confidence", 0.85))
    mid_cov = float(thresholds.get("min_coverage_for_medium_confidence", 0.55))
    if coverage_ratio >= hi_cov and known_dim_count >= 5:
        confidence_level = "high"
    elif coverage_ratio >= mid_cov and known_dim_count >= 3:
        confidence_level = "medium"
    else:
        confidence_level = "low"

    return {
        "score": final_score,
        "raw_known_score": round(known_score_sum, 1),
        "effective_weight": round(effective_weight, 1),
        "total_max_weight": round(total_max_weight, 1),
        "coverage_ratio": coverage_ratio,
        "known_dim_count": known_dim_count,
        "confidence_level": confidence_level,
        "missing_dimensions": missing_dims,
        "breakdown": normalized,
        "score_version": str(cfg.get("version") or "v2_6dim_known_unknown"),
    }


def evaluate_topic_6dim(
    *,
    title: str,
    summary: str = "",
    source_platform: str = "",
    source_url: str = "",
    heat_text: str = "",
    source_type: str = "event_hub",
    account_positioning: str = "",
    content_track: str = "",
    target_platform: str = "",
    recommended_angles: list[str] | None = None,
    weights_cfg: dict[str, Any] | None = None,
    winning_weights: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """零付费 API 本地规则六维初评引擎。

    核心原则：
    - 账号定位/赛道/目标平台参与涨粉与变现判断，而非只看热点本身热度。
    - 缺少可靠信号或证据的维度诚实标记为 status='unknown'（待补充），绝不伪造分数。
    """
    cfg = weights_cfg if isinstance(weights_cfg, dict) else load_evaluation_weights()
    dims_cfg = cfg.get("dimensions") or _DEFAULT_EVAL_WEIGHTS["dimensions"]
    defaults = cfg.get("account_defaults") or _DEFAULT_EVAL_WEIGHTS["account_defaults"]
    ww = winning_weights if isinstance(winning_weights, dict) else _load_weights()

    acc_pos = (account_positioning or defaults.get("account_positioning") or "route_a_personal_geek").strip()
    track = (content_track or defaults.get("content_track") or "ai_tools_practice").strip()
    platform = (target_platform or defaults.get("target_platform") or "wechat_channels").strip()

    full_text = f"{title} {summary} {heat_text}".lower()
    angles = [str(a).strip() for a in (recommended_angles or []) if str(a).strip()]
    breakdown: dict[str, dict[str, Any]] = {}

    # 1. heat (20): 需要有热榜/平台/热度文本/大厂关键词信号，否则标 unknown
    heat_max = float(dims_cfg["heat"]["weight"])
    has_heat_signal = bool(
        heat_text.strip()
        or source_platform.strip()
        or source_type == "event_hub"
        or any(k in full_text for k in _BIGTECH_WORDS)
    )
    if has_heat_signal:
        h_val = heat_max * 0.52
        ev_parts: list[str] = []
        if heat_text.strip():
            h_val += heat_max * 0.22
            ev_parts.append(f"平台热度信号：{heat_text.strip()[:24]}")
        elif source_platform.strip():
            h_val += heat_max * 0.14
            ev_parts.append(f"来源平台：{source_platform.strip()}")
        if any(k in full_text for k in _BIGTECH_WORDS):
            h_val += heat_max * 0.15
            ev_parts.append("涉及头部科技/AI主体")
        if any(k in full_text for k in _CRISIS_WORDS):
            h_val += heat_max * 0.10
            ev_parts.append("含强情绪/突发传播词")
        breakdown["heat"] = {
            "status": "known",
            "score": round(min(heat_max, h_val), 1),
            "evidence": "；".join(ev_parts) or "来自热点信号池",
            "source": "local_rule",
            "origin": "rule",
        }
    else:
        breakdown["heat"] = {
            "status": "unknown",
            "score": None,
            "evidence": "无热榜或外部传播数据，待补充",
            "source": "local_rule",
            "origin": "rule",
        }

    # 2. follower_growth (25): 结合账号定位、目标平台与 winning_weights 历史词
    fg_max = float(dims_cfg["follower_growth"]["weight"])
    boost_hits = [
        kw for kw in (ww.get("boost_keywords") or {}).keys()
        if kw and kw.lower() in full_text
    ]
    pen_hits = [
        kw for kw in (ww.get("penalty_keywords") or {}).keys()
        if kw and kw.lower() in full_text
    ]
    tool_hit = any(k in full_text for k in _TOOL_HOOK_WORDS)
    sci_hit = any(k in full_text for k in _SCIENCE_HOOK_WORDS)
    crisis_hit = any(k in full_text for k in _CRISIS_WORDS)

    if len(title.strip()) >= 4:
        fg_val = fg_max * 0.50
        ev_parts = [f"按账号({acc_pos})/平台({platform})估算"]
        if boost_hits:
            fg_val += min(fg_max * 0.28, len(boost_hits) * fg_max * 0.14)
            ev_parts.append(f"命中历史高涨粉词「{'/'.join(boost_hits[:2])}」")
        if tool_hit and (track in ("ai_tools_practice", "coding_agent") or acc_pos == "route_a_personal_geek"):
            fg_val += fg_max * 0.16
            ev_parts.append("契合个人极客/AI工具实操受众")
        if platform == "wechat_mp" and crisis_hit:
            fg_val += fg_max * 0.12
            ev_parts.append("契合公众号深度冲突/危机视角")
        elif platform in ("wechat_channels", "douyin") and (tool_hit or sci_hit):
            fg_val += fg_max * 0.10
            ev_parts.append("具备短视频前3秒痛点/反差钩子")
        if pen_hits:
            fg_val -= fg_max * 0.18
            ev_parts.append(f"命中降权词「{pen_hits[0]}」")
        breakdown["follower_growth"] = {
            "status": "known",
            "score": round(max(0.0, min(fg_max, fg_val)), 1),
            "evidence": "；".join(ev_parts),
            "source": "local_rule:winning_weights",
            "origin": "rule",
        }
    else:
        breakdown["follower_growth"] = {
            "status": "unknown",
            "score": None,
            "evidence": "标题信息不足，无法估算目标账号涨粉潜力，待补充",
            "source": "local_rule",
            "origin": "rule",
        }

    # 3. monetization (20): 严格要求存在商业/工具/服务/变现证据，否则标 unknown（绝不硬猜）
    mon_max = float(dims_cfg["monetization"]["weight"])
    mon_hits = [w for w in _MONETIZATION_STRONG_WORDS if w in full_text]
    if mon_hits or track == "monetization_case":
        m_val = mon_max * 0.48 + min(mon_max * 0.36, len(mon_hits) * mon_max * 0.12)
        if track == "monetization_case":
            m_val += mon_max * 0.12
        ev_text = (
            f"命中商业/工具转化信号「{'/'.join(mon_hits[:3])}」，适配{acc_pos}"
            if mon_hits
            else f"归属变现拆解赛道({track})"
        )
        breakdown["monetization"] = {
            "status": "known",
            "score": round(min(mon_max, m_val), 1),
            "evidence": ev_text,
            "source": "local_rule",
            "origin": "rule",
        }
    else:
        breakdown["monetization"] = {
            "status": "unknown",
            "score": None,
            "evidence": "缺少商业转化或产品承接依据，待人工/外部 Agent 补充",
            "source": "local_rule",
            "origin": "rule",
        }

    # 4. differentiation (15): 有明确观点/切入角度/摘要对比信号才判 known，否则 unknown
    diff_max = float(dims_cfg["differentiation"]["weight"])
    diff_hits = [w for w in _DIFF_STRONG_WORDS if w in full_text]
    if angles or diff_hits or len(summary.strip()) >= 30:
        d_val = diff_max * 0.48
        ev_parts = []
        if angles:
            d_val += diff_max * 0.24
            ev_parts.append(f"已有 {len(angles)} 条切入角度")
        if diff_hits:
            d_val += diff_max * 0.18
            ev_parts.append(f"含差异化表达锚点「{diff_hits[0]}」")
        if len(summary.strip()) >= 30:
            d_val += diff_max * 0.08
            ev_parts.append("背景信息较完整，可提炼独立观点")
        breakdown["differentiation"] = {
            "status": "known",
            "score": round(min(diff_max, d_val), 1),
            "evidence": "；".join(ev_parts),
            "source": "local_rule",
            "origin": "rule",
        }
    else:
        breakdown["differentiation"] = {
            "status": "unknown",
            "score": None,
            "evidence": "尚未形成明确切入角度或反共识观点，待补充",
            "source": "local_rule",
            "origin": "rule",
        }

    # 5. timeliness (10): 事件中心来源或含时效关键词时判 known
    tl_max = float(dims_cfg["timeliness"]["weight"])
    if source_type == "event_hub" or heat_text.strip() or any(k in full_text for k in _CRISIS_WORDS):
        t_val = tl_max * 0.65
        ev = "热点池实时信号，处于短期传播窗口"
        if any(k in full_text for k in _CRISIS_WORDS):
            t_val = min(tl_max, t_val + tl_max * 0.25)
            ev = "突发/强时效事件，建议 24-48h 内跟进"
        breakdown["timeliness"] = {
            "status": "known",
            "score": round(t_val, 1),
            "evidence": ev,
            "source": "local_rule",
            "origin": "rule",
        }
    else:
        breakdown["timeliness"] = {
            "status": "unknown",
            "score": None,
            "evidence": "未提供明确发布窗口或时效信号，待补充",
            "source": "local_rule",
            "origin": "rule",
        }

    # 6. feasibility (10): 有来源链接、摘要或实测素材线索时判 known
    fe_max = float(dims_cfg["feasibility"]["weight"])
    fe_hits = [w for w in _FEASIBILITY_STRONG_WORDS if w in full_text]
    if source_url.strip() or fe_hits or len(summary.strip()) >= 20:
        f_val = fe_max * 0.55
        ev_parts = []
        if source_url.strip():
            f_val += fe_max * 0.20
            ev_parts.append("有原始信源链接可核验")
        if fe_hits:
            f_val += fe_max * 0.20
            ev_parts.append(f"具备实测/事实锚点「{fe_hits[0]}」")
        if len(summary.strip()) >= 20 and not ev_parts:
            f_val += fe_max * 0.15
            ev_parts.append("已有背景摘要支持快速成稿")
        breakdown["feasibility"] = {
            "status": "known",
            "score": round(min(fe_max, f_val), 1),
            "evidence": "；".join(ev_parts),
            "source": "local_rule",
            "origin": "rule",
        }
    else:
        breakdown["feasibility"] = {
            "status": "unknown",
            "score": None,
            "evidence": "缺少事实信源链接与素材依据，制作可行性待补充",
            "source": "local_rule",
            "origin": "rule",
        }

    result = recalculate_6dim_from_breakdown(breakdown, weights_cfg=cfg)
    result["account_positioning"] = acc_pos
    result["content_track"] = track
    result["target_platform"] = platform
    return result
