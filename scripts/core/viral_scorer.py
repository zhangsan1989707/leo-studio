"""6-Dimension Viral Tension, Hook, Resonance, Immersion, Beat-Sync & Fact-Check Engine."""

from __future__ import annotations

import copy
import re
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    import bgm_library
except Exception:
    bgm_library = None  # type: ignore[assignment]

_THROAT_CLEARING_RE = re.compile(
    r"^(?:大家好|哈喽|嗨|欢迎来到|今天我们|今天来聊|本期视频|这期视频|接下来我们|下面我们)"
)
_HOOK_CONTRAST_WORDS = (
    "但", "其实", "真相", "以为", "搞反", "骗了", "别再", "千万别", "居然", "竟然",
    "凭什么", "为什么", "免费", "替代", "秒杀", "直接", "干掉", "疯了", "飙破", "万星",
)
_TWIST_MARKERS = (
    "但是", "然而", "其实", "真相是", "结果", "没想到", "反过来", "恰恰相反",
    "更狠的是", "最关键的是", "问题在于", "可现实是", "反转", "背后", "真正", "打破",
)
_RESONANCE_TRIGGERS = (
    "打工人", "普通人", "熬夜", "手机", "加班", "每天", "花钱", "订阅", "免费", "省下",
    "焦虑", "内耗", "拖延", "效率", "赚钱", "工资", "老板", "同事", "爸妈", "孩子",
    "你是不是", "是不是也", "谁懂", "太真实", "踩坑", "防走丢", "收藏",
)
_SECOND_PERSON_RE = re.compile(r"你|你的|当你|试想|想象一下|有没有发现|别急着|先问自己")
_SENSORY_WORDS = (
    "瞬间", "秒开", "砸", "炸", "撕开", "拉满", "一刀切", "直击", "眼前", "画面",
    "心跳", "窒息", "清醒", "痛点", "卡顿", "弹窗", "烧钱", "白嫖", "丝滑", "裸奔",
)
_NUM_CLAIM_RE = re.compile(
    r"(?<!\d)(\d+(?:\.\d+)?)\s*(%|％|倍|万星|k星|K星|万|亿|千|元|美元|美金|块|年|天|小时|分钟|秒|次|个|px|GB|TB|MB|ms|fps)(?![A-Za-z0-9])"
)
_STUDY_CLAIM_RE = re.compile(
    r"(研究表明|实验发现|数据显示|最新报告|哈佛|斯坦福|MIT|Nature|Science|官方实测|权威统计|全球第一|100%|百分百|零误差|史无前例)"
)
_PLACEHOLDER_RE = re.compile(r"(TODO|TBD|请替换|待补充|待填写|XX%|\[(?:待|TODO|TBD|填入|替换|XX)[^\]]*\])", re.IGNORECASE)
_CLAUSE_SPLIT_RE = re.compile(r"[，。！？、；：,.!?;:\n]+")

_TRACK_BEST_BGM: dict[str, list[str]] = {
    "ai_tools": ["cyber_drive", "daily_hack", "tech_pulse", "agent_swarm", "hot_tool_lobby_chill"],
    "ai_frontier": ["silicon_storm", "cyber_drive", "tech_pulse", "epic_breakthrough", "neural_flow"],
    "extreme_science": ["suspense_reveal", "hot_sci_investigations", "future_minimal", "cosmic_voyage"],
    "history_deep": ["epic_breakthrough", "capital_game", "victory_march", "suspense_reveal"],
}


def _clean_len(s: str) -> int:
    return len(re.sub(r"\s+", "", s or ""))


def _iter_display_strings(obj: Any, *, skip_keys: set[str] | None = None) -> list[str]:
    """Collect visible string values from a visual dict while skipping editor-only hint fields."""
    out: list[str] = []
    skip = skip_keys or {"placeholderPrompt", "src", "bgImage", "uiImage", "afterImage", "beforeImage", "fallbackImage", "fallbackImages"}
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, list):
        for item in obj:
            out.extend(_iter_display_strings(item, skip_keys=skip))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k in skip:
                continue
            out.extend(_iter_display_strings(v, skip_keys=skip))
    return out


def _extract_visual_numbers(visual: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract numeric values displayed on screen in a scene's visual config."""
    out: list[dict[str, Any]] = []
    if not isinstance(visual, dict):
        return out
    for key in ("number", "stat"):
        obj = visual.get(key)
        if isinstance(obj, dict) and isinstance(obj.get("value"), (int, float)):
            out.append({
                "field": f"visual.{key}",
                "value": float(obj["value"]),
                "raw": f"{obj.get('prefix', '')}{obj['value']}{obj.get('suffix', '')}",
                "label": str(obj.get("label") or ""),
            })
    for i, bar in enumerate(visual.get("bars") or []):
        if isinstance(bar, dict) and isinstance(bar.get("value"), (int, float)):
            out.append({
                "field": f"visual.bars[{i}]",
                "value": float(bar["value"]),
                "raw": str(bar.get("display") or f"{bar['value']}{bar.get('suffix', '')}"),
                "label": str(bar.get("label") or ""),
            })
    collage = visual.get("collage")
    if isinstance(collage, dict):
        for i, item in enumerate(collage.get("items") or []):
            if isinstance(item, dict) and item.get("stat"):
                m = re.search(r"(\d+(?:\.\d+)?)", str(item["stat"]))
                if m:
                    out.append({
                        "field": f"visual.collage.items[{i}].stat",
                        "value": float(m.group(1)),
                        "raw": str(item["stat"]),
                        "label": str(item.get("title") or ""),
                    })
    showcase = visual.get("showcase")
    if isinstance(showcase, dict) and showcase.get("stars"):
        m = re.search(r"(\d+(?:\.\d+)?)", str(showcase["stars"]))
        if m:
            out.append({
                "field": "visual.showcase.stars",
                "value": float(m.group(1)),
                "raw": str(showcase["stars"]),
                "label": str(showcase.get("name") or ""),
            })
    return out


def _numbers_close(a: float, b: float) -> bool:
    if a == b:
        return True
    if b == 0:
        return abs(a) < 1e-6
    return abs(a - b) / max(abs(a), abs(b)) <= 0.02


def _grade(score: int) -> str:
    if score >= 88:
        return "S"
    if score >= 76:
        return "A"
    if score >= 62:
        return "B"
    return "C"


def score_episode_script(ep: dict[str, Any]) -> dict[str, Any]:
    """
    Evaluate an episode script across 6 viral & factual dimensions (0-100 each):
      1. hook (吸引力 / 黄金3秒)
      2. tension (张力 / 冲突反转弧线)
      3. resonance (共鸣力 / 身份共性与互动转发)
      4. immersion (代入感 / 第二人称与节奏密度)
      5. beatSync (音乐卡点 / 声画协同)
      6. dataAccuracy (数据准确性 / 事实核验与音画一致)
    """
    scenes = [s for s in (ep.get("scenes") or []) if isinstance(s, dict)]
    if not scenes:
        return {
            "overall": 0,
            "grade": "C",
            "dimensions": {
                k: {"score": 0, "label": lbl, "highlights": [], "issues": ["脚本缺少 scenes 分镜"]}
                for k, lbl in [
                    ("hook", "吸引力"),
                    ("tension", "张力"),
                    ("resonance", "共鸣力"),
                    ("immersion", "代入感"),
                    ("beatSync", "音乐卡点"),
                    ("dataAccuracy", "数据准确性"),
                ]
            },
            "factAudit": {"claims": [], "mismatches": [], "sourcesCount": 0, "verifiedCount": 0, "placeholders": []},
            "suggestions": [{"priority": "high", "dimension": "hook", "text": "请先添加至少 4 个分镜并补全口播内容"}],
        }

    narrations = [str(s.get("narration") or "").strip() for s in scenes]
    full_text = " ".join(narrations)
    title = str(ep.get("title") or "").strip()
    cover_lines = [str(x).strip() for x in (ep.get("coverTitle") or []) if str(x).strip()]
    pin_q = str(ep.get("pinQuestion") or "").strip()
    track = str(ep.get("contentTrack") or "ai_tools").strip().lower()
    is_silent = all(not n for n in narrations)

    suggestions: list[dict[str, str]] = []

    # ------------------------------------------------------------------
    # 1. 吸引力 (Hook / 0-3s 黄金钩子)
    # ------------------------------------------------------------------
    hook_score = 45
    hook_hl: list[str] = []
    hook_issues: list[str] = []
    first_nar = narrations[0] if narrations else ""
    first_vis = scenes[0].get("visual") if isinstance(scenes[0].get("visual"), dict) else {}

    if is_silent:
        hook_score = 72
        hook_hl.append("纯视觉开场模式，依赖首帧构图与大字冲击")
    else:
        if _THROAT_CLEARING_RE.search(first_nar):
            hook_score -= 22
            hook_issues.append("首句含「大家好/今天聊聊」式慢热寒暄，极易拉高 2 秒跳出率")
            suggestions.append({"priority": "high", "dimension": "hook", "text": "删掉首镜寒暄开场，前 15 字直接抛反常识结论或具体痛点数字"})
        else:
            hook_score += 12
            hook_hl.append("零寒暄直切核心主题")

        first_clause = _CLAUSE_SPLIT_RE.split(first_nar)[0] if first_nar else ""
        if 6 <= len(first_clause) <= 18:
            hook_score += 10
            hook_hl.append(f"首句短促有力（{len(first_clause)} 字）")
        elif len(first_clause) > 22:
            hook_score -= 8
            hook_issues.append(f"首句过长（{len(first_clause)} 字），前 3 秒信息释放偏慢")

        contrast_hits = [w for w in _HOOK_CONTRAST_WORDS if w in first_nar[:36]]
        if contrast_hits:
            hook_score += min(18, 8 + len(contrast_hits) * 5)
            hook_hl.append(f"黄金 3 秒命中强钩子词：{', '.join(contrast_hits[:3])}")
        else:
            hook_issues.append("前 3 秒缺少反差/数字/痛点触发词")
            suggestions.append({"priority": "high", "dimension": "hook", "text": "首镜加入明确数字或反差词（如「每年省下」「99%的人搞反了」「免费替代」）"})

        if _NUM_CLAIM_RE.search(first_nar[:40]) or "?" in first_nar[:40] or "？" in first_nar[:40]:
            hook_score += 10
            hook_hl.append("开场包含硬数字或悬念提问")

    if scenes[0].get("type") in ("video", "hook", "beforeafter", "psych", "dramastage"):
        hook_score += 8
    if cover_lines and sum(len(x.replace(" ", "")) for x in cover_lines[:2]) <= 12:
        hook_score += 7
        hook_hl.append("封面大字 ≤12 字，手机端 0.3 秒可读")
    else:
        hook_issues.append("封面大字偏长或缺失，建议精简为 2 行 ≤12 字")

    hook_score = max(0, min(100, hook_score))

    # ------------------------------------------------------------------
    # 2. 张力 (Tension / 冲突反转与视听起伏)
    # ------------------------------------------------------------------
    tension_score = 42
    tension_hl: list[str] = []
    tension_issues: list[str] = []

    twist_hits = [w for w in _TWIST_MARKERS if w in full_text]
    if len(twist_hits) >= 3:
        tension_score += 22
        tension_hl.append(f"中段反转推进充分（命中 {len(twist_hits)} 处转折词）")
    elif len(twist_hits) >= 1:
        tension_score += 12
        tension_hl.append(f"包含 {len(twist_hits)} 处情绪/逻辑转折")
    elif not is_silent:
        tension_issues.append("缺少中段反转/递进钩子（如「但是」「更狠的是」「真相是」），容易中段掉留存")
        suggestions.append({"priority": "high", "dimension": "tension", "text": "在第 2~4 镜之间加入「认知反转」或「更狠的是」二次钩子，拉高 15 秒留存"})

    scene_types = [str(s.get("type") or "") for s in scenes]
    unique_types = len(set(scene_types))
    consecutive_same = sum(1 for i in range(1, len(scene_types)) if scene_types[i] == scene_types[i - 1])
    if unique_types >= min(4, len(scenes)):
        tension_score += 12
        tension_hl.append(f"视觉句式丰富（{unique_types} 种分镜模板交替）")
    if consecutive_same >= 2:
        tension_score -= 10
        tension_issues.append(f"存在 {consecutive_same} 处连续重复分镜类型，视觉节奏偏平")

    sfx_count = 0
    impact_count = 0
    for sc in scenes:
        cues = (sc.get("visual") or {}).get("sfxCues") or []
        sfx_count += len(cues)
        for c in cues:
            if isinstance(c, dict) and (c.get("shake") or c.get("flash") or c.get("kind") in ("hit", "cannon", "explosion", "drum")):
                impact_count += 1
    if sfx_count >= 5:
        tension_score += 14
        tension_hl.append(f"配置 {sfx_count} 处词同步音效（含 {impact_count} 处重击/震动）")
    elif sfx_count >= 3:
        tension_score += 8
    else:
        tension_issues.append(f"词同步音效仅 {sfx_count} 处（建议 5~6 处，关键数字/反转叠加 shake/flash）")
        suggestions.append({"priority": "medium", "dimension": "tension", "text": "点击「一键优化」自动为钩子/反转/数据镜补齐 sfxCues 与张力层级"})

    has_tension_arc = any(sc.get("tensionLevel") for sc in scenes)
    has_pause = any(int(sc.get("prePauseFrames") or 0) > 0 for sc in scenes)
    if has_tension_arc:
        tension_score += 6
        tension_hl.append("已标注分镜情绪张力曲线 (tensionLevel)")
    if has_pause:
        tension_score += 6
        tension_hl.append("反转镜前已设置呼吸停顿 (prePauseFrames)")
    elif len(scenes) >= 4:
        tension_issues.append("未在反转/高潮镜前设置 prePauseFrames 呼吸停顿（0.2s 留白可显著放大反转张力）")

    tension_score = max(0, min(100, tension_score))

    # ------------------------------------------------------------------
    # 3. 共鸣力 (Resonance / 身份共性、实用价值与评论转发欲)
    # ------------------------------------------------------------------
    res_score = 40
    res_hl: list[str] = []
    res_issues: list[str] = []

    res_hits = [w for w in _RESONANCE_TRIGGERS if w in full_text or w in title]
    if len(res_hits) >= 3:
        res_score += 24
        res_hl.append(f"强生活/身份共鸣锚点：{', '.join(res_hits[:4])}")
    elif len(res_hits) >= 1:
        res_score += 14
        res_hl.append(f"包含场景共鸣词：{', '.join(res_hits[:3])}")
    else:
        res_issues.append("缺少贴近普通人日常痛点/身份认同的场景词（容易显得像冷冰冰的百科）")
        suggestions.append({"priority": "medium", "dimension": "resonance", "text": "把抽象概念绑定到具体生活场景（如打工人/省钱/熬夜/手机效率）增强转发欲"})

    outro_q = next(
        (str((s.get("visual") or {}).get("question") or "").strip() for s in reversed(scenes) if (s.get("visual") or {}).get("question")),
        "",
    )
    eff_q = pin_q or outro_q
    if eff_q:
        if any(k in eff_q for k in ("扣1", "扣 1", "还是", "选A", "选 A", "哪一个", "哪款", "敢不敢", "测一测", "评论区打")):
            res_score += 20
            res_hl.append("置顶/片尾采用高转化二选一或站队提问")
        elif any(w in eff_q for w in ("你怎么看", "你觉得呢")):
            res_score += 6
            res_issues.append("互动提问为弱开放式（「你怎么看」），评论转化率偏低")
            suggestions.append({"priority": "high", "dimension": "resonance", "text": "将「你怎么看」改为低门槛二选一/具体场景提问（如「A 还是 B，你更站哪一边？」）"})
        else:
            res_score += 13
            res_hl.append("已配置评论区互动提问")
    else:
        res_issues.append("缺少 pinQuestion 与片尾提问")

    has_engage = any(isinstance((s.get("visual") or {}).get("engagePrompt"), dict) for s in scenes)
    if has_engage:
        res_score += 16
        res_hl.append("正片已配置 visual.engagePrompt 互动/收藏胶囊")
    else:
        res_issues.append("未配置 visual.engagePrompt 视觉互动胶囊（错失收藏/评论拉升点）")

    res_score = max(0, min(100, res_score))

    # ------------------------------------------------------------------
    # 4. 代入感 (Immersion / 第二人称视角、短句节奏与画面密度)
    # ------------------------------------------------------------------
    imm_score = 42
    imm_hl: list[str] = []
    imm_issues: list[str] = []

    if is_silent:
        imm_score = 76
        imm_hl.append("纯视觉沉浸模式")
    else:
        you_count = len(_SECOND_PERSON_RE.findall(full_text))
        if you_count >= 5:
            imm_score += 20
            imm_hl.append(f"强第二人称对话代入（全片出现 {you_count} 次「你/当你」）")
        elif you_count >= 2:
            imm_score += 12
            imm_hl.append(f"具备第二人称代入（{you_count} 次）")
        else:
            imm_issues.append("第二人称「你」出现过少，偏旁观说明书口吻，代入感不足")
            suggestions.append({"priority": "medium", "dimension": "immersion", "text": "多用「你有没有发现」「试想一下」「帮你省下」等第二人称拉近距离"})

        clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(full_text) if len(c.strip()) >= 2]
        avg_clause = sum(len(c) for c in clauses) / max(1, len(clauses))
        if avg_clause <= 13.5:
            imm_score += 16
            imm_hl.append(f"口播短句极佳（平均 {avg_clause:.1f} 字/分句，适合短视频语感）")
        elif avg_clause <= 17.0:
            imm_score += 9
        else:
            imm_score -= 6
            imm_issues.append(f"平均分句偏长（{avg_clause:.1f} 字/句），建议拆短为 ≤14 字口语短句")

        sensory_hits = [w for w in _SENSORY_WORDS if w in full_text]
        if sensory_hits:
            imm_score += min(12, 4 + len(sensory_hits) * 3)
            imm_hl.append(f"画面感强动词：{', '.join(sensory_hits[:3])}")

    # Visual cue/emphasis density
    cue_total = 0
    for sc in scenes:
        v = sc.get("visual") or {}
        cue_total += len(v.get("emphasis") or []) + len(v.get("redWords") or []) + len(v.get("sfxCues") or [])
    if cue_total >= len(scenes) * 2:
        imm_score += 12
        imm_hl.append(f"字幕高亮与音画锚点密集（共 {cue_total} 处）")
    else:
        imm_issues.append("关键词高亮 (emphasis/redWords) 偏少，画面视觉抓手不足")

    imm_score = max(0, min(100, imm_score))

    # ------------------------------------------------------------------
    # 5. 音乐卡点 (Beat-Sync / BGM 情绪契合与节拍对齐)
    # ------------------------------------------------------------------
    beat_score = 50
    beat_hl: list[str] = []
    beat_issues: list[str] = []

    raw_bgm_orig = str(ep.get("bgm") or "").strip()
    raw_bgm = raw_bgm_orig.removeprefix("bgm/").removesuffix(".mp3")
    preferred_bgms = _TRACK_BEST_BGM.get(track, ["tech_pulse", "suspense_reveal"])
    track_spec = bgm_library.TRACK_MAP.get(raw_bgm) if bgm_library else None
    is_douyin_bgm = raw_bgm_orig.lower().startswith(("douyin:", "douyin_bgm/"))

    if raw_bgm and raw_bgm not in ("random", "auto"):
        if is_douyin_bgm:
            beat_issues.append(f"BGM「{raw_bgm_orig}」指向已停用的抖音 BGM 文件夹，请改用 public/bgm/ 纯音乐（推荐 {preferred_bgms[0]}）")
            suggestions.append({"priority": "medium", "dimension": "beatSync", "text": f"已停用 public/douyin_bgm/，请将 bgm 改为 {preferred_bgms[0]} 或 auto"})
        else:
            beat_score += 14
            if raw_bgm in preferred_bgms:
                beat_score += 14
                beat_hl.append(f"BGM「{raw_bgm}」与赛道 {track} 节奏/情绪高度契合（public/bgm/ 纯音乐曲库）")
            elif track_spec:
                beat_score += 10
                beat_hl.append(f"已指定纯音乐曲库 BGM：{track_spec.get('label', raw_bgm)}")
    else:
        beat_score += 10
        beat_hl.append("自动模式将从 public/bgm/ 纯音乐曲库按赛道智能匹配伴奏并自动对齐真实节拍")
        suggestions.append({"priority": "low", "dimension": "beatSync", "text": f"如需锁定固定纯音乐，可为 {track} 赛道指定 {preferred_bgms[0]}"})

    beat_sync_enabled = ep.get("beatSync", True) is not False
    if beat_sync_enabled:
        beat_score += 12
        beat_hl.append("已启用 BGM 节拍卡点对齐 (beatSync)")
    else:
        beat_issues.append("beatSync 已关闭，转场将不会自动对齐 BGM 节拍")

    if sfx_count >= 4:
        beat_score += 10
        beat_hl.append("音效重击点充足，听觉卡点清晰")
    else:
        beat_issues.append("建议至少配置 4 处 sfxCues 配合 BGM 节拍制造听觉爆点")

    # Check old typo bug: sfx instead of kind in sfxCues
    broken_sfx = sum(
        1
        for sc in scenes
        for c in ((sc.get("visual") or {}).get("sfxCues") or [])
        if isinstance(c, dict) and not c.get("kind") and c.get("sfx")
    )
    if broken_sfx > 0:
        beat_score -= 15
        beat_issues.append(f"发现 {broken_sfx} 处 sfxCues 错写成 sfx 字段（应为 kind），渲染时音效会静默失效！")
        suggestions.append({"priority": "high", "dimension": "beatSync", "text": "立即点击「一键优化」自动修复 sfxCues 中 sfx→kind 字段错误"})

    beat_score = max(0, min(100, beat_score))

    # ------------------------------------------------------------------
    # 6. 数据准确性 (Data Accuracy / 事实核验与音画一致)
    # ------------------------------------------------------------------
    acc_score = 78
    acc_hl: list[str] = []
    acc_issues: list[str] = []

    claims: list[dict[str, Any]] = []
    mismatches: list[dict[str, Any]] = []
    placeholders: list[dict[str, str]] = []

    sources = [s for s in (ep.get("sources") or []) if s]
    fact_checks = [f for f in (ep.get("factChecks") or []) if isinstance(f, dict)]
    verified_count = sum(1 for f in fact_checks if f.get("verified") is True)

    for idx, sc in enumerate(scenes):
        sid = str(sc.get("id") or f"scene-{idx + 1}")
        nar = str(sc.get("narration") or "")
        vis = sc.get("visual") or {}
        visible_text = " ".join([nar, *_iter_display_strings(vis)])

        for ph in _PLACEHOLDER_RE.findall(visible_text):
            placeholders.append({"sceneId": sid, "token": str(ph)})

        nar_nums: list[tuple[float, str]] = []
        for m in _NUM_CLAIM_RE.finditer(nar):
            val = float(m.group(1))
            unit = m.group(2)
            raw = m.group(0)
            nar_nums.append((val, raw))
            claims.append({
                "sceneId": sid,
                "kind": "number",
                "claim": raw,
                "context": nar[max(0, m.start() - 12): min(len(nar), m.end() + 14)],
                "hasSource": len(sources) > 0 or verified_count > 0,
            })

        for sm in _STUDY_CLAIM_RE.finditer(nar):
            claims.append({
                "sceneId": sid,
                "kind": "authority",
                "claim": sm.group(0),
                "context": nar[max(0, sm.start() - 10): min(len(nar), sm.end() + 18)],
                "hasSource": len(sources) > 0 or verified_count > 0,
            })

        vis_nums = _extract_visual_numbers(vis)
        if vis_nums and nar_nums:
            for vn in vis_nums:
                # Check if visual value appears in narration (exact or scaled by 10000 for 万 / 1000 for k)
                matched = any(
                    _numbers_close(vn["value"], nv)
                    or _numbers_close(vn["value"], nv * 10000)
                    or _numbers_close(vn["value"] * 10000, nv)
                    or _numbers_close(vn["value"], nv * 1000)
                    or _numbers_close(vn["value"] * 1000, nv)
                    for nv, _ in nar_nums
                )
                if not matched:
                    mismatches.append({
                        "sceneId": sid,
                        "field": vn["field"],
                        "visualValue": vn["raw"],
                        "narrationNumbers": [r for _, r in nar_nums],
                        "message": f"[{sid}] 画面数字 {vn['raw']} 与本镜口播数字 ({', '.join(r for _, r in nar_nums)}) 不一致",
                    })

    if placeholders:
        acc_score -= min(35, len(placeholders) * 15)
        acc_issues.append(f"检测到 {len(placeholders)} 处未替换占位符（如 {placeholders[0]['token']}）")
        suggestions.append({"priority": "high", "dimension": "dataAccuracy", "text": f"替换分镜 {placeholders[0]['sceneId']} 中的占位符「{placeholders[0]['token']}」为真实核验数据"})

    if mismatches:
        acc_score -= min(35, len(mismatches) * 18)
        for mm in mismatches[:3]:
            acc_issues.append(mm["message"])
        suggestions.append({"priority": "high", "dimension": "dataAccuracy", "text": f"修正 {len(mismatches)} 处「口播数字 vs 画面数字」不一致，防止评论区打假"})
    elif claims:
        acc_score += 10
        acc_hl.append("口播数字与画面可视化数据完全一致")

    authority_claims = [c for c in claims if c["kind"] == "authority"]
    if claims and len(sources) == 0 and verified_count == 0:
        penalty = 20 if authority_claims else 10
        acc_score -= penalty
        acc_issues.append(f"全片包含 {len(claims)} 处数据/权威陈述，但尚未登记 sources 信源链接")
        suggestions.append({"priority": "medium", "dimension": "dataAccuracy", "text": "在脚本 sources[] 中补充一手信源 URL（GitHub / 论文 / 财报），确保数据零幻觉"})
    elif sources or verified_count > 0:
        acc_score += 14
        acc_hl.append(f"已挂载 {len(sources)} 条一手信源 / {verified_count} 项已核验事实")
    else:
        acc_hl.append("无未核验高危数字陈述")

    acc_score = max(0, min(100, acc_score))

    overall = round(
        hook_score * 0.22
        + tension_score * 0.20
        + res_score * 0.16
        + imm_score * 0.14
        + beat_score * 0.12
        + acc_score * 0.16
    )

    # Sort suggestions by priority
    prio_rank = {"high": 0, "medium": 1, "low": 2}
    suggestions.sort(key=lambda x: prio_rank.get(x.get("priority", "low"), 9))

    return {
        "overall": overall,
        "grade": _grade(overall),
        "dimensions": {
            "hook": {"score": hook_score, "label": "吸引力", "highlights": hook_hl, "issues": hook_issues},
            "tension": {"score": tension_score, "label": "张力", "highlights": tension_hl, "issues": tension_issues},
            "resonance": {"score": res_score, "label": "共鸣力", "highlights": res_hl, "issues": res_issues},
            "immersion": {"score": imm_score, "label": "代入感", "highlights": imm_hl, "issues": imm_issues},
            "beatSync": {"score": beat_score, "label": "音乐卡点", "highlights": beat_hl, "issues": beat_issues},
            "dataAccuracy": {"score": acc_score, "label": "数据准确性", "highlights": acc_hl, "issues": acc_issues},
        },
        "factAudit": {
            "claims": claims[:25],
            "mismatches": mismatches,
            "sourcesCount": len(sources),
            "verifiedCount": verified_count,
            "placeholders": placeholders[:10],
        },
        "suggestions": suggestions[:8],
    }


def _pick_anchor_word(narration: str, preferred_words: tuple[str, ...]) -> str | None:
    if not narration:
        return None
    for w in preferred_words:
        if w in narration:
            return w
    m = _NUM_CLAIM_RE.search(narration)
    if m:
        return m.group(0)
    clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(narration) if len(c.strip()) >= 2]
    if clauses:
        return clauses[0][:4]
    return None


def auto_optimize_script(ep: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """
    Non-destructive 1-click mechanical upgrade for an episode script:
    - Fixes sfxCues `sfx` -> `kind` typo bug
    - Enables `beatSync: true` and assigns optimal mood-matched BGM if unset/random
    - Assigns dynamic `tensionLevel` arc across scenes
    - Injects word-matched `sfxCues` (with shake/flash on peak scenes) so total >= 5
    - Adds strategic `prePauseFrames: 7` breathing pause before reversal/climax scene
    - Adds `engagePrompt` on penultimate scene if missing
    - Sanitizes WeChat Channels `shortTitle` punctuation
    - Ensures `sources` array exists when numeric claims are present
    """
    out = copy.deepcopy(ep)
    changes: list[str] = []
    scenes = [s for s in (out.get("scenes") or []) if isinstance(s, dict)]
    if not scenes:
        return out, changes

    track = str(out.get("contentTrack") or "ai_tools").strip().lower()

    # 1. Enable beatSync + optimal BGM
    if out.get("beatSync") is not True:
        out["beatSync"] = True
        changes.append("已开启 BGM 节拍卡点自动对齐 (beatSync: true)")

    raw_bgm = str(out.get("bgm") or "").strip().lower()
    if not raw_bgm or raw_bgm in ("random", "auto"):
        best_bgm = _TRACK_BEST_BGM.get(track, ["tech_pulse"])[0]
        out["bgm"] = best_bgm
        changes.append(f"已为 {track} 赛道锁定高契合度 BGM：{best_bgm}")

    # 2. Sanitize WeChat Channels shortTitle
    st = str(out.get("shortTitle") or "").strip()
    if st:
        cleaned_st = re.sub(r"[，,！!。.;；、]", " ", st)
        cleaned_st = re.sub(r"\s+", " ", cleaned_st).strip()
        if cleaned_st != st:
            out["shortTitle"] = cleaned_st[:16]
            changes.append(f"已清理 shortTitle 违规标点：{out['shortTitle']}")

    # 3. Assign tensionLevel arc & fix broken sfxCues (`sfx` -> `kind`)
    n = len(scenes)
    fixed_sfx_keys = 0
    added_sfx = 0
    for idx, sc in enumerate(scenes):
        vis = sc.setdefault("visual", {})
        if not isinstance(vis, dict):
            continue
        stype = str(sc.get("type") or "")
        nar = str(sc.get("narration") or "").strip()

        # Assign tensionLevel if absent
        if not sc.get("tensionLevel"):
            if idx == 0:
                sc["tensionLevel"] = "peak"
            elif stype == "outro" or idx == n - 1:
                sc["tensionLevel"] = "release"
            elif idx == n - 2 or stype in ("bignumber", "bars", "beforeafter", "dramastage"):
                sc["tensionLevel"] = "peak"
            else:
                sc["tensionLevel"] = "build"

        # Fix sfx -> kind bug
        cues = vis.get("sfxCues")
        if isinstance(cues, list):
            for c in cues:
                if isinstance(c, dict) and not c.get("kind") and c.get("sfx"):
                    c["kind"] = c.pop("sfx")
                    fixed_sfx_keys += 1
        else:
            cues = []
            vis["sfxCues"] = cues

        # Inject missing sfxCue for key beats
        if len(cues) == 0 and nar:
            if idx == 0:
                anchor = _pick_anchor_word(nar, _HOOK_CONTRAST_WORDS)
                if anchor:
                    cues.append({"kind": "hit", "at": anchor, "volume": 0.7, "shake": True})
                    added_sfx += 1
            elif stype == "outro":
                anchor = _pick_anchor_word(nar, ("关注", "评论", "留言", "转发"))
                if anchor:
                    cues.append({"kind": "ding", "at": anchor, "volume": 0.55})
                    added_sfx += 1
            elif stype in ("bignumber", "bars", "beforeafter", "versus"):
                anchor = _pick_anchor_word(nar, _TWIST_MARKERS + _HOOK_CONTRAST_WORDS)
                if anchor:
                    cues.append({"kind": "hit", "at": anchor, "volume": 0.68, "shake": True, "flash": stype == "bignumber"})
                    added_sfx += 1
            else:
                anchor = _pick_anchor_word(nar, _TWIST_MARKERS)
                if anchor:
                    cues.append({"kind": "pop", "at": anchor, "volume": 0.58})
                    added_sfx += 1

    if fixed_sfx_keys > 0:
        changes.append(f"已修复 {fixed_sfx_keys} 处 sfxCues 错写字段 (sfx → kind)")
    if added_sfx > 0:
        changes.append(f"已按口播锚点自动注入 {added_sfx} 处词同步音效与震动反馈")
    if any(sc.get("tensionLevel") for sc in scenes) and not any(
        s.get("tensionLevel") for s in (ep.get("scenes") or []) if isinstance(s, dict)
    ):
        changes.append("已为全片分镜配置情绪张力曲线 (peak → build → peak → release)")

    # 4. Strategic prePauseFrames on reversal/climax scene (idx 2 or n-2)
    if n >= 4 and not any(int(sc.get("prePauseFrames") or 0) > 0 for sc in scenes):
        climax_idx = max(1, n - 2)
        if str(scenes[climax_idx].get("narration") or "").strip():
            scenes[climax_idx]["prePauseFrames"] = 7
            changes.append(f"已在高潮/反转镜 [{scenes[climax_idx].get('id')}] 前加入 7 帧 (0.23s) 蓄力呼吸停顿")

    # 5. Ensure engagePrompt exists on penultimate scene
    has_engage = any(isinstance((s.get("visual") or {}).get("engagePrompt"), dict) for s in scenes)
    if not has_engage and n >= 3:
        target_sc = scenes[n - 2] if scenes[-1].get("type") == "outro" else scenes[-1]
        t_vis = target_sc.setdefault("visual", {})
        t_nar = str(target_sc.get("narration") or "")
        anchor = _pick_anchor_word(t_nar, ("收藏", "评论", "开源", "免费", "转发", "记住"))
        t_vis["engagePrompt"] = {
            "text": "⭐ 先收藏防走丢 · 评论区扣 1 领开源地址 👇" if track == "ai_tools" else "⭐ 先收藏防走丢 · 转发给身边朋友看看 👇",
            **({"at": anchor} if anchor else {}),
            "icon": "💬",
            "tone": "yellow",
        }
        changes.append(f"已在 [{target_sc.get('id')}] 自动挂载 visual.engagePrompt 互动收藏胶囊")

    # 6. Ensure sources[] field is scaffolded if numeric claims exist
    if "sources" not in out:
        all_nar = " ".join(str(s.get("narration") or "") for s in scenes)
        if _NUM_CLAIM_RE.search(all_nar) or _STUDY_CLAIM_RE.search(all_nar):
            out["sources"] = []
            changes.append("已初始化 sources[] 信源核验字段，请补充一手数据链接")

    return out, changes


# ======================================================================
# Phase 3: 发后真实表现评分与发前预测标定（严格解耦 pre-publish vs post-publish）
# ======================================================================

def _safe_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
        return f if f == f else None  # guard NaN
    except (TypeError, ValueError):
        return None


def score_post_publish_performance(
    item: dict[str, Any],
    platform_baseline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Score a published item strictly from real post-publish platform metrics.
    Never fabricates missing fields: absent metrics stay None.

    Args:
      item: published work dict (e.g. from dashboard snapshots / growth_baseline.json)
            with keys like views/reads, likes, shares, collects, comments, completionRate, twoSecBounce.
      platform_baseline: dict with platform `medianViews` (or `median_views`), optional `p75Views`.
    """
    baseline = platform_baseline or {}
    median_views = _safe_float(
        baseline.get("medianViews")
        or baseline.get("median_views")
        or baseline.get("median")
    )
    views = _safe_float(
        item.get("views")
        if item.get("views") is not None
        else (item.get("reads") if item.get("reads") is not None else item.get("playCount"))
    )
    likes = _safe_float(item.get("likes"))
    shares = _safe_float(item.get("shares"))
    collects = _safe_float(item.get("collects") if item.get("collects") is not None else item.get("favorites"))
    comments = _safe_float(item.get("comments"))
    completion_rate = _safe_float(item.get("completionRate"))
    two_sec_bounce = _safe_float(item.get("twoSecBounce"))

    views_ratio: float | None = None
    if views is not None and median_views is not None and median_views > 0:
        views_ratio = round(views / median_views, 3)

    share_rate = round(shares / views, 5) if (shares is not None and views and views > 0) else None
    collect_rate = round(collects / views, 5) if (collects is not None and views and views > 0) else None
    like_rate = round(likes / views, 5) if (likes is not None and views and views > 0) else None
    comment_rate = round(comments / views, 5) if (comments is not None and views and views > 0) else None

    if views_ratio is None:
        hit_tier = "unscored"
    elif views_ratio >= 10.0:
        hit_tier = "mega_hit"
    elif views_ratio >= 5.0:
        hit_tier = "hit"
    elif views_ratio >= 1.5:
        hit_tier = "above_median"
    elif views_ratio >= 0.7:
        hit_tier = "normal"
    else:
        hit_tier = "underperform"

    # Compute transparent 0-100 postScore strictly from available signals
    post_score: int | None = None
    if views_ratio is not None:
        if views_ratio <= 1.0:
            reach_pts = 30.0 * views_ratio
        elif views_ratio <= 5.0:
            reach_pts = 30.0 + 25.0 * ((views_ratio - 1.0) / 4.0)
        else:
            reach_pts = min(60.0, 55.0 + 5.0 * min(1.0, (views_ratio - 5.0) / 5.0))

        sub_scores: list[float] = []
        if share_rate is not None:
            sub_scores.append(min(1.0, share_rate / 0.02))
        if collect_rate is not None:
            sub_scores.append(min(1.0, collect_rate / 0.03))
        if like_rate is not None:
            sub_scores.append(min(1.0, like_rate / 0.04))
        if completion_rate is not None:
            norm_cr = completion_rate / 100.0 if completion_rate > 1.0 else completion_rate
            sub_scores.append(min(1.0, max(0.0, norm_cr / 0.35)))
        if two_sec_bounce is not None:
            norm_b = two_sec_bounce / 100.0 if two_sec_bounce > 1.0 else two_sec_bounce
            sub_scores.append(min(1.0, max(0.0, (0.65 - norm_b) / 0.35)))

        engage_pts = (sum(sub_scores) / len(sub_scores)) * 40.0 if sub_scores else (reach_pts / 60.0) * 40.0
        post_score = max(0, min(100, int(round(reach_pts + engage_pts))))

    return {
        "postScore": post_score,
        "hitTier": hit_tier,
        "isHit": bool(views_ratio is not None and views_ratio >= 5.0),
        "views": views,
        "platformMedian": median_views,
        "viewsRatioToMedian": views_ratio,
        "rates": {
            "shareRate": share_rate,
            "collectRate": collect_rate,
            "likeRate": like_rate,
            "commentRate": comment_rate,
            "completionRate": completion_rate,
            "twoSecBounce": two_sec_bounce,
        },
    }


def _average_ranks(values: list[float]) -> list[float]:
    n = len(values)
    order = sorted(range(n), key=lambda i: values[i])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg_rank
        i = j + 1
    return ranks


def evaluate_prediction_accuracy(
    pairs: list[tuple[float, float]] | list[dict[str, Any]],
    *,
    min_sample_size: int = 5,
) -> dict[str, Any]:
    """
    Evaluate Spearman rank correlation between pre-publish predicted scores
    and real post-publish outcomes (views or postScore).
    Flags n < min_sample_size as `insufficient_sample`.
    """
    clean: list[tuple[float, float]] = []
    for p in pairs:
        if isinstance(p, dict):
            x = _safe_float(p.get("predicted"))
            y = _safe_float(p.get("actual"))
        else:
            x = _safe_float(p[0]) if len(p) >= 2 else None
            y = _safe_float(p[1]) if len(p) >= 2 else None
        if x is not None and y is not None:
            clean.append((x, y))

    n = len(clean)
    if n < min_sample_size:
        return {
            "sampleSize": n,
            "minSampleSize": min_sample_size,
            "spearmanRho": None,
            "status": "insufficient_sample",
            "note": f"样本不足（n={n} < {min_sample_size}），暂不标定权重",
        }

    xs = [c[0] for c in clean]
    ys = [c[1] for c in clean]
    rx = _average_ranks(xs)
    ry = _average_ranks(ys)
    mx = sum(rx) / n
    my = sum(ry) / n
    cov = sum((rx[i] - mx) * (ry[i] - my) for i in range(n))
    vx = sum((rx[i] - mx) ** 2 for i in range(n))
    vy = sum((ry[i] - my) ** 2 for i in range(n))
    if vx <= 0 or vy <= 0:
        rho = 0.0
    else:
        rho = round(cov / ((vx * vy) ** 0.5), 4)

    if rho >= 0.30:
        status = "effective"
    elif rho >= 0.15:
        status = "weak"
    else:
        status = "ineffective"

    return {
        "sampleSize": n,
        "minSampleSize": min_sample_size,
        "spearmanRho": rho,
        "status": status,
        "note": f"Spearman ρ={rho:.3f} (n={n}) -> {status}",
    }
