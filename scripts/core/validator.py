"""Script validation, content track detection, compliance checks, and theme resolution."""

import json
import re
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
PUBLIC_DIR = ROOT_DIR / "public"
BGM_DIR = PUBLIC_DIR / "bgm"
SCRIPTS_DIR = ROOT_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import bgm_library  # noqa: E402
from .douyin_bgm import is_douyin_bgm_spec, validate_douyin_bgm_spec

VALID_THEMES = (
    "dark_yellow",
    "apple",
    "claude",
    "financial",
    "terminal",
    "dark_psych",
    "cinematic_essay",
    "geo_poetry",
)
VALID_SCENE_TYPES = (
    "hook",
    "versus",
    "flow",
    "bignumber",
    "bars",
    "analogy",
    "code",
    "timeline",
    "quote",
    "media",
    "video",
    "stickman",
    "diagram",
    "collage",
    "riemann",
    "showcase",
    "beforeafter",
    "psych",
    "curve",
    "hexmap",
    "dramastage",
    "outro",
)
_NORM_RE = re.compile(r"[\s，。！？、；：,.!?;:“”\"'‘’（）()《》【】\-—…·]")
_BAD_TAG_KEYWORDS = ("作品由ai生成", "ai生成视频", "ai视频生成实测")
_AI_KEYWORDS = (
    "ai",
    "人工智能",
    "大模型",
    "算力",
    "芯片",
    "gpu",
    "cuda",
    "deepseek",
    "claude",
    "openai",
    "gemini",
    "gpt",
    "llm",
    "moe",
    "量子",
    "脑机",
    "内核",
    "英伟达",
    "黄仁勋",
    "anthropic",
)
_HISTORY_KEYWORDS = (
    "历史",
    "战役",
    "史记",
    "秦军",
    "项羽",
    "巨鹿",
    "三国",
    "汉朝",
    "唐朝",
    "宋朝",
    "明朝",
    "清朝",
    "二战",
    "抗美援朝",
    "古代",
    "正史",
)
_AI_TOOLS_KEYWORDS = (
    "github",
    "开源",
    "神器",
    "star",
    "cli",
    "mcp",
    "skill",
    "skills",
    "插件",
    "工具",
    "部署",
    "本地运行",
    "效率",
)

_COMPLIANCE_RULES_CACHE: dict | None = None
_DEFAULT_WX_ALLOWED_SYMBOLS = "《》“”‘’\"\"''：:+＋？?%％℃ "
_GENERIC_AI_TOOLS_BROLL = {"computer", "coding", "technology", "server", "typing", "office"}
_REAL_SHOT_CLAIM_RE = re.compile(r"(?:实拍效果|真实拍摄|实机实拍|现场实拍|实拍图|实拍画面|实拍)")
_RENDERED_ASSET_HINTS = ("render", "mockup", "concept", "illust", "synthetic", "diagram", "card", "poster", "cover", "after", "ui")


def _collect_visual_display_texts(visual: dict) -> list[str]:
    """Collect visible on-screen text labels from a scene's visual object."""
    texts: list[str] = []
    for k in ("title", "subtitle", "tag", "badge", "heading", "label"):
        if isinstance(visual.get(k), str) and visual[k].strip():
            texts.append(visual[k].strip())
    for k in ("caption", "summaryCard", "verdict", "quote", "media"):
        obj = visual.get(k)
        if isinstance(obj, dict):
            for sk in ("text", "caption", "title", "label"):
                if isinstance(obj.get(sk), str) and obj[sk].strip():
                    texts.append(obj[sk].strip())
    if isinstance(visual.get("beforeAfter"), dict):
        ba = visual["beforeAfter"]
        for sk in ("title", "beforeLabel", "afterLabel", "subtitle"):
            if isinstance(ba.get(sk), str) and ba[sk].strip():
                texts.append(ba[sk].strip())
    if isinstance(visual.get("showcase"), dict):
        sc = visual["showcase"]
        for sk in ("name", "tagline", "badge"):
            if isinstance(sc.get(sk), str) and sc[sk].strip():
                texts.append(sc[sk].strip())
    if isinstance(visual.get("collage"), dict) and isinstance(visual["collage"].get("headline"), str):
        texts.append(visual["collage"]["headline"].strip())
    for line in visual.get("lines") or []:
        if isinstance(line, dict) and isinstance(line.get("text"), str) and line["text"].strip():
            texts.append(line["text"].strip())
        elif isinstance(line, str) and line.strip():
            texts.append(line.strip())
    return texts


def _norm_text(s: str) -> str:
    return _NORM_RE.sub("", s).lower()


def _detect_content_track(episode: dict) -> str:
    """识别剧集内容赛道：ai_tools / ai_frontier / history_deep / extreme_science。"""
    explicit = str(episode.get("contentTrack", "")).strip().lower()
    if explicit in ("ai_tools", "ai_frontier", "history_deep", "extreme_science"):
        return explicit

    blob = " ".join(
        [
            str(episode.get("slug", "")),
            str(episode.get("title", "")),
            str(episode.get("topic", "")),
        ]
    ).lower()
    if any(k in blob for k in _HISTORY_KEYWORDS):
        return "history_deep"
    if any(k in blob for k in _AI_TOOLS_KEYWORDS):
        return "ai_tools"
    if any(k in blob for k in _AI_KEYWORDS):
        return "ai_frontier"
    return "extreme_science"


def _is_slug_like_tag(tag: str, slug: str = "") -> bool:
    """检测纯英文无空格的 slug 拼贴标签（如 #spacewithoutsuit），防止污染推荐标签。"""
    t = tag.lstrip("#").strip().lower()
    if not t:
        return True
    if slug and t == slug.replace("-", "").lower():
        return True
    # 纯小写字母且长度 >= 10（正常品牌词如 DeepSeek / Claude / OpenAI 较短或含大写）
    return bool(re.fullmatch(r"[a-z]{10,}", t))


def _load_shared_compliance_rules() -> dict:
    """复用 config/y2d/compliance_rules.json，让 Remotion 与 y2d 共享高危红线词与视频号短标题符号规则。"""
    global _COMPLIANCE_RULES_CACHE
    if _COMPLIANCE_RULES_CACHE is not None:
        return _COMPLIANCE_RULES_CACHE
    rules_path = ROOT_DIR / "config" / "y2d" / "compliance_rules.json"
    if rules_path.is_file():
        try:
            _COMPLIANCE_RULES_CACHE = json.loads(rules_path.read_text(encoding="utf-8"))
            return _COMPLIANCE_RULES_CACHE
        except Exception:
            pass
    _COMPLIANCE_RULES_CACHE = {}
    return _COMPLIANCE_RULES_CACHE


def _find_invalid_wechat_short_title_chars(text: str) -> list[str]:
    rules = _load_shared_compliance_rules()
    allowed = set(
        rules.get("limits", {}).get("wechat_short_title_allowed_symbols", _DEFAULT_WX_ALLOWED_SYMBOLS)
    )
    bad: list[str] = []
    for ch in text:
        if ("\u4e00" <= ch <= "\u9fff") or (ch.isascii() and ch.isalnum()) or ch in allowed:
            continue
        if ch not in bad:
            bad.append(ch)
    return bad


def _scan_compliance_block_words(text: str) -> list[str]:
    if not text:
        return []
    rules = _load_shared_compliance_rules()
    hits: list[str] = []
    for pair in rules.get("block") or []:
        if isinstance(pair, list) and pair:
            bad = str(pair[0])
            # 忽略短英文代词 TA，避免误报常见英文单词（如 DATA / START / STAGE）
            if bad == "TA":
                continue
            if bad and bad in text and bad not in hits:
                hits.append(bad)
    return hits


def _collect_cue_at_pairs(visual: dict) -> list[tuple[str, str]]:
    """Collect all (field_path, at_text) pairs in a scene's visual config."""
    at_pairs: list[tuple[str, str]] = []
    if visual.get("titleAt"):
        at_pairs.append(("titleAt", str(visual["titleAt"])))
    if isinstance(visual.get("sticker"), dict) and visual["sticker"].get("at"):
        at_pairs.append(("sticker.at", str(visual["sticker"]["at"])))
    if isinstance(visual.get("stat"), dict) and visual["stat"].get("at"):
        at_pairs.append(("stat.at", str(visual["stat"]["at"])))
    for i, line in enumerate(visual.get("lines") or []):
        if isinstance(line, dict) and line.get("at"):
            at_pairs.append((f"lines[{i}].at", str(line["at"])))
    for side in ("left", "right"):
        side_obj = visual.get(side)
        if isinstance(side_obj, dict):
            if side_obj.get("at"):
                at_pairs.append((f"{side}.at", str(side_obj["at"])))
            for i, pt in enumerate(side_obj.get("points") or []):
                if isinstance(pt, dict) and pt.get("at"):
                    at_pairs.append((f"{side}.points[{i}].at", str(pt["at"])))
    if isinstance(visual.get("verdict"), dict) and visual["verdict"].get("at"):
        at_pairs.append(("verdict.at", str(visual["verdict"]["at"])))
    for i, node in enumerate(visual.get("nodes") or []):
        if isinstance(node, dict) and node.get("at"):
            at_pairs.append((f"nodes[{i}].at", str(node["at"])))
    if isinstance(visual.get("number"), dict) and visual["number"].get("at"):
        at_pairs.append(("number.at", str(visual["number"]["at"])))
    if isinstance(visual.get("caption"), dict) and visual["caption"].get("at"):
        at_pairs.append(("caption.at", str(visual["caption"]["at"])))
    for i, bar in enumerate(visual.get("bars") or []):
        if isinstance(bar, dict) and bar.get("at"):
            at_pairs.append((f"bars[{i}].at", str(bar["at"])))
    for k in ("from", "to", "explain"):
        obj = visual.get(k)
        if isinstance(obj, dict) and obj.get("at"):
            at_pairs.append((f"{k}.at", str(obj["at"])))
    for i, ck in enumerate(visual.get("checklist") or []):
        if isinstance(ck, dict) and ck.get("at"):
            at_pairs.append((f"checklist[{i}].at", str(ck["at"])))
    for i, ev in enumerate(visual.get("events") or []):
        if isinstance(ev, dict) and ev.get("at"):
            at_pairs.append((f"events[{i}].at", str(ev["at"])))
    for k in ("quote", "media"):
        obj = visual.get(k)
        if isinstance(obj, dict) and obj.get("at"):
            at_pairs.append((f"{k}.at", str(obj["at"])))
    if isinstance(visual.get("stickman"), dict):
        for i, bt in enumerate(visual["stickman"].get("beats") or []):
            if isinstance(bt, dict) and bt.get("at"):
                at_pairs.append((f"stickman.beats[{i}].at", str(bt["at"])))
    if isinstance(visual.get("diagram"), dict):
        for i, ln in enumerate(visual["diagram"].get("lanes") or []):
            if isinstance(ln, dict) and ln.get("at"):
                at_pairs.append((f"diagram.lanes[{i}].at", str(ln["at"])))
        if isinstance(visual["diagram"].get("summary"), dict) and visual["diagram"]["summary"].get("at"):
            at_pairs.append(("diagram.summary.at", str(visual["diagram"]["summary"]["at"])))
    if isinstance(visual.get("collage"), dict):
        for i, it in enumerate(visual["collage"].get("items") or []):
            if isinstance(it, dict) and it.get("at"):
                at_pairs.append((f"collage.items[{i}].at", str(it["at"])))
        if isinstance(visual["collage"].get("stamp"), dict) and visual["collage"]["stamp"].get("at"):
            at_pairs.append(("collage.stamp.at", str(visual["collage"]["stamp"]["at"])))
        if isinstance(visual["collage"].get("summary"), dict) and visual["collage"]["summary"].get("at"):
            at_pairs.append(("collage.summary.at", str(visual["collage"]["summary"]["at"])))
    if isinstance(visual.get("showcase"), dict):
        for i, hl in enumerate(visual["showcase"].get("highlights") or []):
            if isinstance(hl, dict) and hl.get("at"):
                at_pairs.append((f"showcase.highlights[{i}].at", str(hl["at"])))
        if visual["showcase"].get("conAt"):
            at_pairs.append(("showcase.conAt", str(visual["showcase"]["conAt"])))
        if isinstance(visual["showcase"].get("danmaku"), dict) and visual["showcase"]["danmaku"].get("at"):
            at_pairs.append(("showcase.danmaku.at", str(visual["showcase"]["danmaku"]["at"])))
    if isinstance(visual.get("beforeAfter"), dict) and visual["beforeAfter"].get("revealAt"):
        at_pairs.append(("beforeAfter.revealAt", str(visual["beforeAfter"]["revealAt"])))
    if isinstance(visual.get("psych"), dict):
        for i, bt in enumerate(visual["psych"].get("beats") or []):
            if isinstance(bt, dict) and bt.get("at"):
                at_pairs.append((f"psych.beats[{i}].at", str(bt["at"])))
        if isinstance(visual["psych"].get("summary"), dict) and visual["psych"]["summary"].get("at"):
            at_pairs.append(("psych.summary.at", str(visual["psych"]["summary"]["at"])))
    if isinstance(visual.get("curve"), dict):
        for i, stg in enumerate(visual["curve"].get("stages") or []):
            if isinstance(stg, dict) and stg.get("at"):
                at_pairs.append((f"curve.stages[{i}].at", str(stg["at"])))
        if isinstance(visual["curve"].get("summary"), dict) and visual["curve"]["summary"].get("at"):
            at_pairs.append(("curve.summary.at", str(visual["curve"]["summary"]["at"])))
    if isinstance(visual.get("hexmap"), dict):
        for i, nd in enumerate(visual["hexmap"].get("nodes") or []):
            if isinstance(nd, dict) and nd.get("at"):
                at_pairs.append((f"hexmap.nodes[{i}].at", str(nd["at"])))
        if isinstance(visual["hexmap"].get("summary"), dict) and visual["hexmap"]["summary"].get("at"):
            at_pairs.append(("hexmap.summary.at", str(visual["hexmap"]["summary"]["at"])))
    if isinstance(visual.get("dramastage"), dict):
        for i, bt in enumerate(visual["dramastage"].get("beats") or []):
            if isinstance(bt, dict) and bt.get("at"):
                at_pairs.append((f"dramastage.beats[{i}].at", str(bt["at"])))
        if isinstance(visual["dramastage"].get("summary"), dict) and visual["dramastage"]["summary"].get("at"):
            at_pairs.append(("dramastage.summary.at", str(visual["dramastage"]["summary"]["at"])))
    if isinstance(visual.get("summaryCard"), dict) and visual["summaryCard"].get("at"):
        at_pairs.append(("summaryCard.at", str(visual["summaryCard"]["at"])))
    for i, sc in enumerate(visual.get("sfxCues") or []):
        if isinstance(sc, dict) and sc.get("at"):
            at_pairs.append((f"sfxCues[{i}].at", str(sc["at"])))
    if isinstance(visual.get("engagePrompt"), dict) and visual["engagePrompt"].get("at"):
        at_pairs.append(("engagePrompt.at", str(visual["engagePrompt"]["at"])))
    return at_pairs


def validate_script(script_path: Path) -> tuple[list[str], list[str]]:
    """
    Static preflight validation for script.json:
    returns (errors, warnings). Errors block rendering; warnings highlight sync/pacing risks.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not script_path.exists():
        return [f"脚本文件不存在: {script_path}"], warnings

    try:
        ep = json.loads(script_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"JSON 解析失败: {exc}"], warnings

    if not isinstance(ep, dict):
        return ["顶层必须是 JSON 对象"], warnings

    if not str(ep.get("title", "")).strip():
        errors.append("缺少顶层字段 title")

    cover_lines = [str(x).strip() for x in (ep.get("coverTitle") or []) if str(x).strip()]
    if cover_lines:
        if len(cover_lines) > 2:
            warnings.append(
                f"coverTitle 当前有 {len(cover_lines)} 行（封面仅展示前 2 行，建议精简为 2 行极简标题党，总字数 ≤12 字）"
            )
        cover_chars = sum(len(x.replace(" ", "")) for x in cover_lines[:2])
        if cover_chars > 14:
            warnings.append(
                f"coverTitle 前两行共 {cover_chars} 字偏长（高点击率封面建议 2 行总计 ≤12 字、单行 ≤7 字，强悬念/震惊体）"
            )

    track = _detect_content_track(ep)
    slug_val = str(ep.get("slug") or script_path.parent.name)

    title_str = str(ep.get("title", "")).strip()
    _star_re = re.compile(r"(\d+(?:\.\d+)?)\s*(?:万星|k星|千星|stars?)", re.IGNORECASE)
    if track == "ai_tools":
        if title_str and _star_re.search(title_str):
            warnings.append(
                "[ai_tools 开头规范] 标题含星数锚点（实测近14天「万星」标题中位跌至477；按 STYLE_GUIDE 请把收益/平替/痛点放标题，星数移至 35~45s 边界段口播轻背书）"
            )
        cover_blob = " ".join(cover_lines)
        if cover_blob and _star_re.search(cover_blob):
            warnings.append(
                "[ai_tools 封面规范] coverTitle 主大字含星数（建议改成痛点/免费平替结果；≥5万星仅可放封面角落小字背书）"
            )

    short_title = str(ep.get("shortTitle") or "").strip()
    if not short_title:
        warnings.append("缺少 shortTitle（微信视频号必填 6~16 字短标题，未填将自动截断 title）")
    else:
        if not (6 <= len(short_title) <= 16):
            warnings.append(f"shortTitle 长度为 {len(short_title)} 字（微信视频号严格要求 6~16 字）")
        bad_wx_chars = _find_invalid_wechat_short_title_chars(short_title)
        if bad_wx_chars:
            warnings.append(
                f"[视频号符号红线] shortTitle 含不支持符号 {''.join(bad_wx_chars)}（逗号/感叹号请用空格代替，避免发布页报错）"
            )

    raw_tags = ep.get("tags") or []
    if not raw_tags:
        warnings.append("未显式设置 tags（建议填 4~5 个精准中文垂直标签，避免跨垂类推流污染）")
    else:
        first_tag = str(raw_tags[0]).lstrip("#").strip().lower()
        if track == "ai_tools" and first_tag != "github":
            warnings.append(
                f"[ai_tools 标签锁] tags[0] 当前为 #{raw_tags[0]}，开源神器赛道建议将 #GitHub 锁定为首位标签"
            )
        for t in raw_tags:
            ts = str(t).lstrip("#").strip()
            tl = ts.lower()
            if _is_slug_like_tag(ts, slug_val):
                warnings.append(f"tags 含英文 slug 污染标签 #{ts}（请删除，会扰乱平台人群建模）")
            if any(bad in tl for bad in _BAD_TAG_KEYWORDS):
                warnings.append(f"tags 含劝退型标签 #{ts}（历史数据表明此类标签 2s 跳出率 >60%，请移至平台自主声明勾选）")
            if track not in ("ai_frontier", "ai_tools") and tl in ("ai", "人工智能"):
                warnings.append(f"非 AI 赛道（{track}）混入跨垂类标签 #{ts}，会导致抖音/视频号推流人群错配")

    # 共享合规红线词检查（标题 + 封面大字 + 短标题）
    for loc_label, text_val in [
        ("title", title_str),
        ("shortTitle", short_title),
        ("coverTitle", " ".join(cover_lines)),
    ]:
        hits = _scan_compliance_block_words(text_val)
        if hits:
            warnings.append(f"[合规红线] {loc_label} 命中高危词: {', '.join(hits)}（建议脱敏替换防机审限流）")

    theme = ep.get("theme")
    if theme is not None and str(theme).strip().lower() not in ("", "auto", *VALID_THEMES):
        errors.append(f"未知 theme={theme!r}（可选: auto / {', '.join(VALID_THEMES)}）")

    if "progressSteps" in ep and ep.get("progressSteps") is not None:
        ps = ep.get("progressSteps")
        if not isinstance(ps, list) or not all(isinstance(x, str) for x in ps):
            errors.append("progressSteps 必须是字符串数组")

    if "minimalChannelsMode" in ep and ep.get("minimalChannelsMode") is not None:
        if not isinstance(ep.get("minimalChannelsMode"), bool):
            errors.append("minimalChannelsMode 必须是布尔值")

    bgm = ep.get("bgm")
    if bgm and str(bgm).strip().lower() not in ("random", "auto"):
        bgm_str = str(bgm).strip()
        if is_douyin_bgm_spec(bgm_str):
            ok_dy, dy_warn = validate_douyin_bgm_spec(bgm_str)
            if not ok_dy and dy_warn:
                warnings.append(dy_warn)
        else:
            stem = Path(bgm_str.removeprefix("bgm/")).stem
            if stem not in bgm_library.TRACK_MAP and not (BGM_DIR / f"{stem}.mp3").exists():
                warnings.append(f"指定 bgm={bgm!r} 不在内置 {len(bgm_library.TRACK_MAP)} 首曲库中，渲染时将随机回退")

    scenes = ep.get("scenes")
    if ep.get("standaloneRendered") is True and (not isinstance(scenes, list) or len(scenes) == 0):
        return errors, warnings
    if not isinstance(scenes, list) or len(scenes) == 0:
        errors.append("缺少 scenes 数组或分镜为空")
        return errors, warnings

    is_psych_fmt = (
        str(ep.get("theme") or "").strip().lower() == "dark_psych"
        or any(isinstance(s, dict) and s.get("type") == "psych" for s in scenes)
    )
    min_scenes = 3 if is_psych_fmt else 4
    if not (min_scenes <= len(scenes) <= 10):
        warnings.append(f"当前共 {len(scenes)} 个分镜（建议 {'3~6' if is_psych_fmt else '6~8'} 个）")

    seen_ids: set[str] = set()
    total_chars = 0
    silent_scene_count = 0
    total_silent_sec = 0.0
    has_question = bool(str(ep.get("pinQuestion") or "").strip())

    for idx, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            errors.append(f"scenes[{idx}] 必须是对象")
            continue

        sid = str(sc.get("id") or f"scene-{idx + 1}")
        if sid in seen_ids:
            errors.append(f"[{sid}] 分镜 id 重复")
        seen_ids.add(sid)

        stype = sc.get("type")
        if stype not in VALID_SCENE_TYPES:
            errors.append(f"[{sid}] 未知分镜类型 type={stype!r}")

        if "prePauseFrames" in sc and sc.get("prePauseFrames") is not None:
            ppf = sc.get("prePauseFrames")
            if not isinstance(ppf, int) or isinstance(ppf, bool) or ppf < 0:
                errors.append(f"[{sid}] prePauseFrames 必须是非负整数")

        dur_sec_raw = sc.get("durationSec")
        has_valid_dur_sec = (
            isinstance(dur_sec_raw, (int, float))
            and not isinstance(dur_sec_raw, bool)
            and float(dur_sec_raw) > 0
        )
        if "durationSec" in sc and dur_sec_raw is not None and not has_valid_dur_sec:
            errors.append(f"[{sid}] durationSec 必须是大于 0 的数字")

        narration = str(sc.get("narration") or "").strip()
        if not narration:
            if has_valid_dur_sec:
                silent_scene_count += 1
                total_silent_sec += float(dur_sec_raw)
            else:
                errors.append(f"[{sid}] narration 为空且未设置有效的 durationSec (> 0)")
        else:
            chars = len(_norm_text(narration))
            total_chars += chars
            if chars < 12:
                warnings.append(f"[{sid}] 配音过短 ({chars} 字)")
            elif stype == "outro" and chars > 45:
                warnings.append(
                    f"[{sid}] 片尾 outro 配音偏长 ({chars} 字，约 {chars / 5.8:.1f}s)；数据表明片尾过长会大幅拉低抖音完播率，建议压缩至 15~35 字（2~5s 极速收口）"
                )
            elif idx == 0 and chars > 68:
                warnings.append(f"[{sid}] 首镜配音偏长 ({chars} 字)，建议 ≤60 字以加快进入正片节奏")
            elif chars > 95:
                warnings.append(f"[{sid}] 配音偏长 ({chars} 字)，单镜可能超过 15 秒")

            # 留存曲线铁律（实测 00:14–00:16 集体低谷）：前 2 镜（前 20 秒）严禁插「先点赞收藏/关注我」打断干货节奏
            if idx in (0, 1) and any(cta in narration for cta in ("先点赞", "点赞收藏", "关注我", "点个关注")):
                warnings.append(
                    f"[{sid}] 前 20 秒内出现「先点赞收藏/关注」引导：抖音留存曲线实测 00:14–16 极易因此出现流失低谷，建议移至后半段或 outro，第 2 镜直接展示真实界面/实证结果"
                )

        visual = sc.get("visual")
        if not isinstance(visual, dict):
            errors.append(f"[{sid}] 缺少 visual 对象")
            continue

        if str(visual.get("question") or "").strip():
            has_question = True

        if stype == "bignumber" and not isinstance(visual.get("number"), dict):
            errors.append(f"[{sid}] bignumber 分镜缺少 visual.number")
        elif stype == "bars" and not visual.get("bars"):
            errors.append(f"[{sid}] bars 分镜缺少 visual.bars")
        elif stype == "flow" and not visual.get("nodes"):
            errors.append(f"[{sid}] flow 分镜缺少 visual.nodes")
        elif stype == "code" and not visual.get("code"):
            errors.append(f"[{sid}] code 分镜缺少 visual.code")
        elif stype == "timeline" and not visual.get("events"):
            errors.append(f"[{sid}] timeline 分镜缺少 visual.events")
        elif stype == "quote" and not (
            isinstance(visual.get("quote"), dict) and visual["quote"].get("text")
        ):
            errors.append(f"[{sid}] quote 分镜缺少 visual.quote.text")
        elif stype == "media" and not (
            isinstance(visual.get("media"), dict) and visual["media"].get("src")
        ):
            errors.append(f"[{sid}] media 分镜缺少 visual.media.src")
        elif stype == "video" and not isinstance(visual.get("video"), dict):
            errors.append(f"[{sid}] video 分镜缺少 visual.video 对象")
        elif stype == "showcase" and not (
            isinstance(visual.get("showcase"), dict)
            and visual["showcase"].get("name")
            and visual["showcase"].get("uiImage")
        ):
            errors.append(f"[{sid}] showcase 分镜缺少 visual.showcase.name 或 uiImage")
        elif stype == "beforeafter" and not (
            isinstance(visual.get("beforeAfter"), dict)
            and visual["beforeAfter"].get("title")
            and visual["beforeAfter"].get("beforeLabel")
            and visual["beforeAfter"].get("afterImage")
            and visual["beforeAfter"].get("afterLabel")
        ):
            errors.append(f"[{sid}] beforeafter 分镜缺少 visual.beforeAfter 必填字段")

        # 素材图片存在性与分辨率预检：标记缺失图与最大边 < 1080px 的低清图
        img_srcs: list[str] = []
        if isinstance(visual.get("media"), dict) and visual["media"].get("src"):
            img_srcs.append(str(visual["media"]["src"]))
        if isinstance(visual.get("video"), dict):
            if visual["video"].get("fallbackImage"):
                img_srcs.append(str(visual["video"]["fallbackImage"]))
            for fi in visual["video"].get("fallbackImages") or []:
                if fi:
                    img_srcs.append(str(fi))
        if isinstance(visual.get("collage"), dict):
            for ci in visual["collage"].get("items") or []:
                if isinstance(ci, dict) and ci.get("src"):
                    img_srcs.append(str(ci["src"]))
        if isinstance(visual.get("showcase"), dict) and visual["showcase"].get("uiImage"):
            img_srcs.append(str(visual["showcase"]["uiImage"]))
        if isinstance(visual.get("beforeAfter"), dict) and visual["beforeAfter"].get("afterImage"):
            img_srcs.append(str(visual["beforeAfter"]["afterImage"]))
        if visual.get("bgImage"):
            img_srcs.append(str(visual["bgImage"]))
        if img_srcs:
            try:
                from PIL import Image as _PILImage
            except Exception:
                _PILImage = None
            seen_imgs: set[str] = set()
            has_asset_source = isinstance(ep.get("assetSource"), dict)
            for rel_img in img_srcs:
                if rel_img in seen_imgs or rel_img.startswith(("http://", "https://", "TODO")):
                    continue
                seen_imgs.add(rel_img)
                if Path(rel_img).suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
                    continue
                abs_img = PUBLIC_DIR / rel_img
                root_img = ROOT_DIR / rel_img
                if not abs_img.is_file():
                    if root_img.is_file():
                        warnings.append(
                            f"[{sid}] 图片仅存在于项目根目录 {rel_img}，尚未同步到 public/{rel_img}（渲染前需确保 Step 0 同步）"
                        )
                        abs_img = root_img
                    elif not has_asset_source:
                        warnings.append(f"[{sid}] 引用的本地图片缺失: public/{rel_img}")
                        continue
                    else:
                        continue
                if _PILImage is not None and abs_img.is_file():
                    try:
                        with _PILImage.open(abs_img) as _im:
                            iw, ih = _im.size
                        if max(iw, ih) < 1080:
                            warnings.append(
                                f"[{sid}] 图片分辨率偏低 ({iw}x{ih}): {rel_img}（建议 ≥1080px，避免抖音压缩后发糊）"
                            )
                    except Exception:
                        pass

        # 素材真实性校验：画面标注「实拍/实拍效果」但未使用真实录屏/实拍视频时告警
        vis_texts = _collect_visual_display_texts(visual)
        if vis_texts:
            vis_blob = " ".join(vis_texts)
            claim_match = _REAL_SHOT_CLAIM_RE.search(vis_blob)
            if claim_match:
                video_src = str((visual.get("video") or {}).get("src") or "").strip().lower()
                has_real_demo_video = (
                    bool(video_src)
                    and Path(video_src).suffix in {".mp4", ".mov", ".webm"}
                    and not Path(video_src).name.startswith("broll-")
                )
                looks_rendered_img = any(
                    any(h in Path(src).stem.lower() for h in _RENDERED_ASSET_HINTS)
                    for src in img_srcs
                )
                if not has_real_demo_video or looks_rendered_img:
                    warnings.append(
                        f"[{sid}] [素材真实性红线] 画面文案标注了「{claim_match.group(0)}」，但当前分镜未使用真实录屏/实拍视频"
                        "（仅引用渲染图/概念图/静态图），极易被观众挑刺，请改为「效果示意 / 界面预览 / 模拟对比」或替换为实机录屏"
                    )

        if stype == "stickman" and not (
            isinstance(visual.get("stickman"), dict) and visual["stickman"].get("beats")
        ):
            errors.append(f"[{sid}] stickman 分镜缺少 visual.stickman.beats")
        elif stype == "diagram":
            diag = visual.get("diagram")
            if not (isinstance(diag, dict) and diag.get("lanes")):
                errors.append(f"[{sid}] diagram 分镜缺少 visual.diagram.lanes")
            else:
                if "summary" in diag and not isinstance(diag.get("summary"), dict):
                    errors.append(f"[{sid}] visual.diagram.summary 必须是对象 {{text, at?, tone?}}（严禁传纯字符串，避免触发 String.prototype.at）")
                for li, ln in enumerate(diag.get("lanes") or []):
                    if isinstance(ln, dict):
                        for ni, nd in enumerate(ln.get("nodes") or []):
                            if isinstance(nd, dict) and not nd.get("label"):
                                errors.append(f"[{sid}] visual.diagram.lanes[{li}].nodes[{ni}] 缺少 label 字段")
        elif stype == "collage" and not (
            isinstance(visual.get("collage"), dict)
            and visual["collage"].get("headline")
            and visual["collage"].get("items")
        ):
            errors.append(f"[{sid}] collage 分镜缺少 visual.collage.headline 或 items")
        elif stype == "psych":
            psych = visual.get("psych")
            if not (
                isinstance(psych, dict)
                and str(psych.get("metaphor") or "").strip()
                and str(psych.get("headline") or "").strip()
            ):
                errors.append(f"[{sid}] psych 分镜缺少 visual.psych.metaphor 或 headline")
            elif "beats" in psych and psych.get("beats") is not None and not isinstance(psych.get("beats"), list):
                errors.append(f"[{sid}] visual.psych.beats 必须是数组")
        elif stype == "curve":
            curve = visual.get("curve")
            if not (isinstance(curve, dict) and isinstance(curve.get("stages"), list) and len(curve["stages"]) > 0):
                errors.append(f"[{sid}] curve 分镜缺少 visual.curve.stages")
        elif stype == "hexmap":
            hexmap = visual.get("hexmap")
            if not (isinstance(hexmap, dict) and isinstance(hexmap.get("nodes"), list) and len(hexmap["nodes"]) > 0):
                errors.append(f"[{sid}] hexmap 分镜缺少 visual.hexmap.nodes")
        elif stype == "dramastage":
            ds = visual.get("dramastage")
            if not (isinstance(ds, dict) and isinstance(ds.get("beats"), list) and len(ds["beats"]) > 0):
                errors.append(f"[{sid}] dramastage 分镜缺少 visual.dramastage.beats")

        if "summaryCard" in visual and visual.get("summaryCard") is not None and not isinstance(visual.get("summaryCard"), dict):
            errors.append(f"[{sid}] visual.summaryCard 必须是对象")

        nar_norm = _norm_text(narration)
        if nar_norm:
            for field, val in _collect_cue_at_pairs(visual):
                if _norm_text(val) not in nar_norm:
                    warnings.append(f"[{sid}] {field}={val!r} 未在 narration 中匹配到（将回退默认帧）")

            for kw_field in ("emphasis", "redWords"):
                for kw in visual.get(kw_field) or []:
                    if _norm_text(str(kw)) not in nar_norm:
                        warnings.append(f"[{sid}] {kw_field}={kw!r} 未在 narration 中匹配到（字幕不会高亮）")

    # ai_tools 素材防跑偏：使用自动 B-roll 时必须提供主题专属 brollQueries
    if track == "ai_tools":
        uses_auto_broll = any(
            isinstance(s, dict)
            and s.get("type") == "video"
            and (
                not str(((s.get("visual") or {}).get("video") or {}).get("src") or "").strip()
                or Path(str(((s.get("visual") or {}).get("video") or {}).get("src") or "")).name.startswith("broll-")
            )
            for s in scenes
        )
        raw_broll_q = [str(q).strip() for q in (ep.get("brollQueries") or []) if str(q).strip()]
        if uses_auto_broll and not raw_broll_q:
            warnings.append(
                "[ai_tools 素材防跑偏] 未配置主题专属 brollQueries：broll_fetcher 将拒绝回退到通用电脑/敲键盘素材，"
                "请补充与具体软件/硬件强相关的英文 brollQueries，或改用官方实机录屏/界面图"
            )
        elif raw_broll_q and all(q.lower() in _GENERIC_AI_TOOLS_BROLL for q in raw_broll_q):
            warnings.append(
                f"[ai_tools 素材防跑偏] brollQueries={raw_broll_q} 全为通用电脑/办公词，易拉出与主题无关的老素材，请替换为具体产品/场景词"
            )

    # 互动破流质检：拦截弱互动提问 & 鼓励在正片/片尾配置 visual.engagePrompt 弹幕胶囊
    pin_q = str(ep.get("pinQuestion") or "").strip()
    outro_q = next(
        (str((s.get("visual") or {}).get("question") or "").strip() for s in reversed(scenes) if (s.get("visual") or {}).get("question")),
        "",
    )
    eff_q = pin_q or outro_q
    if not has_question:
        warnings.append("未设置 pinQuestion 或 outro.question（当前赞/评率是破万流最大短板，务必设计二选一/扣1扣2提问）")
    elif any(weak in eff_q for weak in ("你怎么看", "你觉得呢", "聊聊你的看法")):
        warnings.append(
            f"互动提问偏弱（{eff_q!r}）：开放式提问转化极低（实测评论率 <0.05%），建议改为「A还是B二选一 / 干过扣1没干过扣2 / 考考朋友」句式"
        )

    # 首镜前 8 字禁英文黑话 + Phase 3 钩子/寒暄/封面一致/片尾防流失质检（全部为 WARN，不阻断渲染）
    if scenes and isinstance(scenes[0], dict):
        first_nar = str(scenes[0].get("narration") or "").strip()
        if first_nar:
            if re.match(r"^(?:大家好|哈喽|嗨|欢迎来到|今天我们|今天来聊|本期视频|这期视频|接下来我们)", first_nar):
                warnings.append(
                    "[黄金2秒] 首镜含「大家好/今天我们来聊」式寒暄开场，极易推高 2s 跳出率（请删掉寒暄，直接抛反常识结论、痛点省钱或具象问题）"
                )
            if track == "ai_tools":
                if _star_re.search(first_nar[:24]):
                    warnings.append(
                        "[ai_tools 开头规范] 首镜前 24 字以星数开场（按 STYLE_GUIDE 请先打痛点/结果/平替，星数移至 35~45s 边界段）"
                    )
                head_8 = _norm_text(first_nar)[:8]
                en_jargon = [w for w in re.findall(r"[a-z]{3,}", head_8) if w not in ("app",)]
                if en_jargon:
                    warnings.append(
                        f"[2s跳出红线] 首镜前 8 字含英文技术词 {', '.join(en_jargon)}（建议用中文痛点/免费平替/反常识结果开场）"
                    )
            hook_head = first_nar[:28]
            has_hook_cue = (
                bool(re.search(r"\d", hook_head))
                or ("?" in hook_head or "？" in hook_head)
                or any(
                    kw in hook_head
                    for kw in (
                        "为什么", "其实", "真相", "别再", "千万别", "免费", "平替", "替代",
                        "以为", "搞反", "居然", "竟然", "连夜", "紧急", "警报", "突然", "如果",
                        "看好了", "直接", "秒杀", "干掉", "省下",
                    )
                )
            )
            if not has_hook_cue:
                warnings.append(
                    "[黄金2秒] 首镜前 28 字未检测到明显钩子要素（反差/提问/具体数字/痛点），建议参考 config/growth/hook_library.json 强化前 2 秒停划张力"
                )
            if cover_lines:
                cover_norm = _norm_text(" ".join(cover_lines[:2]))
                nar_norm_first = _norm_text(first_nar)
                cover_tokens = set(re.findall(r"[\u4e00-\u9fff]{2}|[a-z0-9]{3,}", cover_norm))
                if cover_tokens and not any(tok in nar_norm_first for tok in cover_tokens):
                    warnings.append(
                        "[封面首镜一致] coverTitle 与首镜口播无明显关键词重合（请确认封面承诺与前 3 秒承接一致，避免标题党高跳出）"
                    )

    for idx, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            continue
        if sc.get("type") == "outro" or idx == len(scenes) - 1:
            outro_nar = str(sc.get("narration") or "").strip()
            bad_outro = [w for w in ("感谢观看", "谢谢观看", "谢谢大家", "下期再见", "我们下期见", "拜拜") if w in outro_nar]
            if bad_outro:
                warnings.append(
                    f"[片尾防流失] 片尾含流失触发词 {', '.join(bad_outro)}（观众听到后立刻划走，请改为具体利益回钩或二选一互动收口）"
                )

    for idx, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            continue
        sid = str(sc.get("id") or f"scene-{idx + 1}")
        nar_hits = _scan_compliance_block_words(str(sc.get("narration") or ""))
        if nar_hits:
            warnings.append(f"[合规红线][{sid}] 口播命中高危词: {', '.join(nar_hits)}（建议脱敏替换）")

    if pin_q and outro_q and ("扣1" in pin_q.replace(" ", "") and "扣1" in outro_q.replace(" ", "")):
        warnings.append(
            "[互动撞车] pinQuestion 与 outro.question 同时要求「扣1」，建议拆分（站队扣1/2 vs 领地址打【开源】或软件名）"
        )

    has_engage_prompt = any(isinstance((s.get("visual") or {}).get("engagePrompt"), dict) for s in scenes)
    if not has_engage_prompt and not is_psych_fmt:
        warnings.append("全片未配置 visual.engagePrompt 视觉互动胶囊（建议在第 5 镜或片尾叠加站队/领地址提示，拉升收藏与评论率）")

    total_sfx_cues = sum(len((s.get("visual") or {}).get("sfxCues") or []) for s in scenes if isinstance(s, dict))
    is_deep_fmt = str(ep.get("contentFormat") or "").strip().lower() == "deep" or track == "history_deep"
    is_all_silent = silent_scene_count == len(scenes) and total_chars == 0
    if not is_deep_fmt and not is_psych_fmt and not is_all_silent and total_sfx_cues < 3:
        warnings.append(f"全片仅配置 {total_sfx_cues} 处 sfxCues 词同步音效（短爆款建议 5~6 处以增强视听节奏）")

    if track == "history_deep":
        warnings.append(
            "当前赛道为 history_deep：冷启期主号混发古代历史与科技/物理会打散算法人群标签（导致 5s 完播回落），建议聚焦「极端物理+顶流AI」，历史长片单独起号或低频投放"
        )

    # 视觉覆盖率与留白预检：非 outro 分镜至少 75% 应包含 video / media / stickman / bgImage
    body_scenes = [s for s in scenes if s.get("type") != "outro"]
    if body_scenes:
        rich_visual_count = sum(
            1
            for s in body_scenes
            if s.get("type") in ("video", "media", "stickman", "diagram", "collage", "showcase", "beforeafter", "psych", "curve", "hexmap", "dramastage")
            or bool((s.get("visual") or {}).get("bgImage"))
        )
        coverage = rich_visual_count / len(body_scenes)
        if coverage < 0.75:
            warnings.append(
                f"视觉密度偏低：{rich_visual_count}/{len(body_scenes)} 个正片分镜有图片/视频/底图"
                "（建议 ≥75%，为 timeline/versus/quote/flow 等分镜补充 visual.bgImage 消除留白感）"
            )

    if is_all_silent:
        est_sec = total_silent_sec
        if is_deep_fmt:
            if est_sec < 60 or est_sec > 210:
                warnings.append(f"无口播深度短片总时长 {est_sec:.1f}s（建议 80~190s）")
        elif is_psych_fmt:
            if est_sec < 20:
                warnings.append(f"无口播暗黑心理短片总时长 {est_sec:.1f}s 偏短（建议 25~55s）")
            elif est_sec > 65:
                warnings.append(f"无口播暗黑心理短片总时长 {est_sec:.1f}s 偏长（建议 25~55s）")
        else:
            if est_sec < 20:
                warnings.append(f"无口播纯视觉短片总时长 {est_sec:.1f}s 偏短（建议 25~60s）")
            elif est_sec > 75:
                warnings.append(f"无口播纯视觉短片总时长 {est_sec:.1f}s 偏长（建议 25~60s）")
    elif total_chars > 0:
        rate_str = str(ep.get("rate") or "+18%")
        rate_match = re.search(r"([+-]?\d+)", rate_str)
        rate_pct = int(rate_match.group(1)) if rate_match else 18
        cps = 4.65 * (1.0 + rate_pct / 100.0)
        est_sec = total_chars / max(3.5, cps)
        if is_deep_fmt:
            if est_sec < 60 or est_sec > 210:
                warnings.append(f"深度中视频口播 {total_chars} 字，预估 {est_sec:.0f}s（建议 80~190s）")
        elif is_psych_fmt:
            if est_sec < 25:
                warnings.append(f"极简心理短片口播 {total_chars} 字，预估 {est_sec:.0f}s（偏短，建议 28~40s）")
            elif est_sec > 55:
                warnings.append(f"极简心理短片口播 {total_chars} 字，预估 {est_sec:.0f}s（偏长，建议 28~40s）")
        else:
            if est_sec < 35:
                warnings.append(f"全片口播 {total_chars} 字，预估 {est_sec:.0f}s（偏短，建议 48~62s）")
            elif est_sec > 68:
                warnings.append(
                    f"全片口播 {total_chars} 字，预估 {est_sec:.0f}s（超过 65s 爆款黄金区；历史数据 50~60s 完播率是 80s+ 的 3~4 倍；若确需做深度长片可设 contentFormat=\"deep\"）"
                )

    # 数据一致性与音效字段快速质检（复用 viral_scorer 事实核验核心）
    try:
        from .viral_scorer import score_episode_script
        v_report = score_episode_script(ep)
        for mm in (v_report.get("factAudit") or {}).get("mismatches") or []:
            warnings.append(f"[数据核验] {mm['message']}")
        for idx, sc in enumerate(scenes):
            sid = str(sc.get("id") or f"scene-{idx + 1}")
            for ci, c in enumerate(((sc.get("visual") or {}).get("sfxCues") or [])):
                if isinstance(c, dict) and not c.get("kind") and c.get("sfx"):
                    warnings.append(f"[{sid}] sfxCues[{ci}] 使用了无效字段 sfx，应改为 kind（否则音效静默）")
    except Exception:
        pass

    # Vibe Motion 视觉物理与克制美学预检（仅在显式开启 vibeMotion 时生效）
    vm_raw = ep.get("vibeMotion")
    if vm_raw is not None and not isinstance(vm_raw, (bool, dict)):
        errors.append("vibeMotion 必须是布尔值或配置对象")
    else:
        vm_enabled = vm_raw is True or (isinstance(vm_raw, dict) and vm_raw.get("enabled", True) is not False)
        if vm_enabled:
            no_bombard = True if vm_raw is True else bool(vm_raw.get("noBombardFx", True))
            if total_sfx_cues > 6:
                warnings.append(
                    f"[Vibe Motion] 全片 sfxCues 共 {total_sfx_cues} 处偏密（建议 ≤6 处，避免无因果音效轰炸）"
                )
            bgm_vol = ep.get("bgmVolume")
            if isinstance(bgm_vol, (int, float)) and not isinstance(bgm_vol, bool) and bgm_vol > 0.16:
                warnings.append(
                    f"[Vibe Motion] bgmVolume={bgm_vol} 偏高（渲染期已自动闪避至 ≤0.10，建议脚本显式保持 ≤0.14）"
                )
            for idx, sc in enumerate(scenes):
                if not isinstance(sc, dict):
                    continue
                sid = str(sc.get("id") or f"scene-{idx + 1}")
                vis = sc.get("visual") or {}
                if no_bombard:
                    for ci, cue in enumerate(vis.get("sfxCues") or []):
                        if isinstance(cue, dict) and (cue.get("flash") or cue.get("shake")):
                            warnings.append(
                                f"[Vibe Motion][{sid}] sfxCues[{ci}] 配置了 flash/shake 轰炸特效（noBombardFx 已拦截，建议移除）"
                            )
                nar_len = len(_norm_text(str(sc.get("narration") or "")))
                cue_pairs = _collect_cue_at_pairs(vis)
                est_scene_sec = (
                    float(sc["durationSec"])
                    if isinstance(sc.get("durationSec"), (int, float)) and not isinstance(sc.get("durationSec"), bool)
                    else (nar_len / 5.2 if nar_len > 0 else 0.0)
                )
                if est_scene_sec >= 6.0 and len(cue_pairs) == 0:
                    warnings.append(
                        f"[Vibe Motion][{sid}] 预估时长 {est_scene_sec:.1f}s 且无任何 at 视觉节拍触发点（存在 4~6 秒静态死屏风险）"
                    )

    return errors, warnings


def resolve_theme(theme_name: str | None, episode: dict) -> str:
    """Resolve visual theme: explicit choice or auto-detect from episode topic."""
    t = (theme_name or episode.get("theme") or "auto").strip().lower()
    if t in VALID_THEMES:
        return t
    text = f"{episode.get('title', '')} {episode.get('topic', '')}".lower()
    if any(k in text for k in ("市值", "蒸发", "美金", "万亿", "财报", "估值", "融资", "泡沫", "闪辞", "商业", "权力")):
        return "financial"
    if any(k in text for k in ("苹果", "apple", "硬件", "手机", "芯片", "光刻", "发布", "设计", "机器人")):
        return "apple"
    if any(k in text for k in ("claude", "思考", "哲学", "伦理", "教育", "文化", "音乐", "历史", "书", "社会", "职场")):
        return "claude"
    if any(k in text for k in ("漏洞", "黑客", "内核", "安全", "代码", "linux", "终端", "开源", "逆向")):
        return "terminal"
    return "dark_yellow"
