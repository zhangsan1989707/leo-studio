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
