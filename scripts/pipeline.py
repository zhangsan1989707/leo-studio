#!/usr/bin/env python3
"""
科普短视频全自动流水线 v2 (AI/Gemini + Edge-TTS 逐词时间轴 + Remotion 动效引擎 + 110BPM 合成器 + FFmpeg)

用法:
1. 渲染分镜脚本 (0 成本免 Key):
   python3 scripts/pipeline.py render episodes/deepseek-moe/script.json

2. 独立 CLI 一键从主题生成脚本并渲染成片 (需设置免费额度 GEMINI_API_KEY):
   GEMINI_API_KEY="你的Key" python3 scripts/pipeline.py topic "为什么量子计算机能瞬间破解传统密码？"
"""

import argparse
import asyncio
import difflib
import hashlib
import json
import math
import os
import random
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

import edge_tts

ROOT_DIR = Path(__file__).resolve().parent.parent
PUBLIC_DIR = ROOT_DIR / "public"
OUT_DIR = ROOT_DIR / "out"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audio_synth  # noqa: E402
import bgm_library  # noqa: E402

BGM_DIR = PUBLIC_DIR / "bgm"


def resolve_bgm_file(bgm_name: str | None) -> str:
    """Resolve reusable BGM from public/bgm/ (lazy-build single track when specified)."""
    BGM_DIR.mkdir(parents=True, exist_ok=True)

    # 1. 指定具体曲目：优先直接命中或按需懒生成单首，避免全量构建 24 首
    if bgm_name is not None and bgm_name.strip().lower() not in ("", "random", "auto"):
        name = bgm_name.strip()
        if name.startswith("bgm/"):
            name = name[4:]
        for cand in (BGM_DIR / name, BGM_DIR / f"{name}.mp3", BGM_DIR / f"{name}.wav"):
            if cand.exists() and cand.stat().st_size > 0:
                return f"bgm/{cand.name}"
        stem = Path(name).stem
        built = bgm_library.ensure_track(stem)
        if built is not None:
            return f"bgm/{built.name}"

    # 2. 随机 / 自动模式，或指定曲目不存在时回退：确保本地至少有可用曲目
    all_tracks = sorted(list(BGM_DIR.glob("*.mp3")) + list(BGM_DIR.glob("*.wav")))
    if not all_tracks:
        bgm_library.build_library()
        all_tracks = sorted(list(BGM_DIR.glob("*.mp3")) + list(BGM_DIR.glob("*.wav")))

    chosen = random.choice(all_tracks)
    if bgm_name is None or bgm_name.strip().lower() in ("", "random", "auto"):
        print(f"  🎲 已随机抽取背景音乐: {chosen.name}")
    else:
        print(f"  ⚠️ 未找到指定 BGM「{bgm_name}」，自动随机回退至 {chosen.name}")
    return f"bgm/{chosen.name}"


def run_cmd(cmd: list[str], cwd: Path = ROOT_DIR) -> None:
    print(f"▶ Running: {' '.join(cmd)}")
    subprocess.run(cmd, cwd=str(cwd), check=True)


def probe_duration(audio_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


# 中文配音多音字自动纠音映射表（Edge-TTS 会转义 SSML 标签，故采用“同音等长汉字替读 + 字幕还原原字”方案）
# 规则按最长词优先匹配；同字映射（如 "一行人": "一行人"）用于保护特定语境下的正确读音，防止误伤。
POLYPHONE_TTS_MAP: dict[str, str] = {
    # —— 例外保护（保持原读音）——
    "一行人": "一行人",
    "重装步兵": "重装步兵",
    "重装骑兵": "重装骑兵",
    # —— 行 (háng vs xíng) ——
    "一行": "一航",
    "两行": "两航",
    "三行": "三航",
    "几行": "几航",
    "多行": "多航",
    "单行": "单航",
    "每行": "每航",
    "首行": "首航",
    "末行": "末航",
    "换行": "换航",
    "命令行": "命令航",
    "代码行": "代码航",
    # —— 重 (chóng vs zhòng) ——
    "重跑": "崇跑",
    "重渲": "崇渲",
    "重绘": "崇绘",
    "重载": "崇载",
    "重来": "崇来",
    "重试": "崇试",
    "重写": "崇写",
    "重做": "崇做",
    "重连": "崇连",
    "重训": "崇训",
    "重排": "崇排",
    "重装系统": "崇装系统",
    # —— 调 (tiáo vs diào) ——
    "调教": "条教",
    "调参": "条参",
    "调优": "条优",
    "调完": "条完",
    "调好": "条好",
}


def _build_tts_text_and_spans(
    narration: str, overrides: dict[str, str] | None = None
) -> tuple[str, list[tuple[str, str]], list[tuple[int, int, str]]]:
    """
    将口播原文中的高频多音字或自定义 ttsOverrides 替换为目标发音文本，
    同时返回生效替换对列表与 (tts_start, tts_end, orig_substr) 字符区间映射。
    """
    merged = dict(POLYPHONE_TTS_MAP)
    if isinstance(overrides, dict):
        for k, v in overrides.items():
            ks = str(k).strip()
            vs = str(v).strip()
            if ks and vs:
                merged[ks] = vs

    if not merged:
        return narration, [], []

    keys = sorted(merged.keys(), key=len, reverse=True)
    pattern = re.compile("|".join(re.escape(k) for k in keys))
    applied: list[tuple[str, str]] = []
    seen_pairs: set[tuple[str, str]] = set()
    spans: list[tuple[int, int, str]] = []
    tts_parts: list[str] = []
    tts_len = 0
    last_orig = 0

    for match in pattern.finditer(narration):
        prefix = narration[last_orig : match.start()]
        if prefix:
            tts_parts.append(prefix)
            tts_len += len(prefix)
        src = match.group(0)
        dst = merged[src]
        if dst != src:
            spans.append((tts_len, tts_len + len(dst), src))
            if (src, dst) not in seen_pairs:
                seen_pairs.add((src, dst))
                applied.append((src, dst))
        tts_parts.append(dst)
        tts_len += len(dst)
        last_orig = match.end()

    tail = narration[last_orig:]
    if tail:
        tts_parts.append(tail)

    return "".join(tts_parts), applied, spans


def prepare_tts_text(
    narration: str, overrides: dict[str, str] | None = None
) -> tuple[str, list[tuple[str, str]]]:
    """
    将口播原文中的高频多音字替换为同音同调汉字用于 TTS 合成，同时返回实际生效的替换列表。
    支持通过 script.json 顶层或单镜 ttsOverrides 字段追加/覆盖自定义纠音词典。
    """
    tts_text, applied, _ = _build_tts_text_and_spans(narration, overrides)
    return tts_text, applied


def _infer_diff_spans(narration: str, tts_text: str) -> list[tuple[int, int, str]]:
    """当未显式传入替换 spans 时，基于 SequenceMatcher 推导 (tts_start, tts_end, orig_substr)。"""
    raw_ops = difflib.SequenceMatcher(None, narration, tts_text, autojunk=False).get_opcodes()
    # 将被单个 ASCII 字母/数字隔开的碎片 diff（如 "GPT-4o" vs "G P T 4 o"）合并为连续区间
    merged_ops: list[tuple[str, int, int, int, int]] = []
    idx = 0
    while idx < len(raw_ops):
        tag, i1, i2, j1, j2 = raw_ops[idx]
        if tag == "equal":
            idx += 1
            continue
        while (
            idx + 2 < len(raw_ops)
            and raw_ops[idx + 1][0] == "equal"
            and raw_ops[idx + 2][0] != "equal"
            and (raw_ops[idx + 1][2] - raw_ops[idx + 1][1]) == 1
            and narration[raw_ops[idx + 1][1] : raw_ops[idx + 1][2]].isascii()
            and narration[raw_ops[idx + 1][1] : raw_ops[idx + 1][2]].isalnum()
        ):
            i2 = raw_ops[idx + 2][2]
            j2 = raw_ops[idx + 2][4]
            idx += 2
        merged_ops.append(("replace", i1, i2, j1, j2))
        idx += 1

    return [(j1, j2, narration[i1:i2]) for _, i1, i2, j1, j2 in merged_ops]


def restore_display_words(
    words: list[dict],
    narration: str,
    tts_text: str,
    spans: list[tuple[int, int, str]] | None = None,
    overrides: dict[str, str] | None = None,
) -> list[dict]:
    """
    将 Edge-TTS 返回的逐词 WordBoundary 文本无损还原为口播原文（确保字幕与 at 关键词仍显示原文）。
    - 当替换均为等长文本时走快速等长路径；
    - 当存在不等长 ttsOverrides 替换时，基于 (tts_start, tts_end, orig_substr) 区间映射将
      每个词在 tts_text 中的 [start_idx, end_idx] 精确映射回 narration 对应原文（含跨 token 拆分）。
    """
    if not words or narration == tts_text:
        return words

    if len(narration) == len(tts_text):
        tts_lower = tts_text.lower()
        pos = 0
        restored: list[dict] = []
        for w in words:
            tok = str(w.get("text", ""))
            if not tok:
                restored.append(w)
                continue
            idx = tts_text.find(tok, pos)
            if idx == -1:
                idx = tts_lower.find(tok.lower(), pos)
            if idx != -1 and idx - pos <= 32:
                orig_tok = narration[idx : idx + len(tok)]
                pos = idx + len(tok)
                restored.append({**w, "text": orig_tok})
            else:
                restored.append(w)
        return restored

    if spans is None:
        cand_tts, _, cand_spans = _build_tts_text_and_spans(narration, overrides)
        spans = cand_spans if cand_tts == tts_text else _infer_diff_spans(narration, tts_text)

    if not spans:
        return words

    sorted_spans = sorted(spans, key=lambda s: (s[0], s[1]))
    span_cursors = [0] * len(sorted_spans)
    tts_lower = tts_text.lower()
    pos = 0
    restored_unequal: list[dict] = []
    pending_start_ms: int | None = None
    last_span_idx: int | None = None

    for w in words:
        tok = str(w.get("text", ""))
        if not tok:
            restored_unequal.append(w)
            continue
        idx = tts_text.find(tok, pos)
        if idx == -1:
            idx = tts_lower.find(tok.lower(), pos)
        if idx == -1 or idx - pos > 32:
            if pending_start_ms is not None:
                restored_unequal.append({**w, "startMs": min(int(w.get("startMs", 0)), pending_start_ms)})
                pending_start_ms = None
            else:
                restored_unequal.append(w)
            last_span_idx = None
            continue

        gap_start = pos
        w_start = idx
        w_end = idx + len(tok)
        pos = w_end

        out_parts: list[str] = []
        # 捕获落在前词与当前词之间的零宽删除或空白替换（如被删掉的连字符）
        for sp_i, (sp_s, sp_e, orig_sub) in enumerate(sorted_spans):
            if span_cursors[sp_i] >= len(orig_sub):
                continue
            if gap_start <= sp_s and sp_e <= w_start and (sp_s == sp_e or not tts_text[sp_s:sp_e].strip()):
                out_parts.append(orig_sub[span_cursors[sp_i] :])
                span_cursors[sp_i] = len(orig_sub)

        cur = w_start
        touched_span_idx: int | None = None

        for sp_i, (sp_s, sp_e, orig_sub) in enumerate(sorted_spans):
            if sp_e <= cur:
                continue
            if sp_s >= w_end:
                break
            if sp_s > cur:
                out_parts.append(tts_text[cur:sp_s])
                cur = sp_s

            ov_s = max(cur, sp_s)
            ov_e = min(w_end, sp_e)
            if ov_e > ov_s:
                touched_span_idx = sp_i
                o_start = span_cursors[sp_i]
                sp_len = sp_e - sp_s
                if ov_e >= sp_e or not tts_text[ov_e:sp_e].strip():
                    o_end = len(orig_sub)
                else:
                    o_end = max(o_start, min(len(orig_sub), round(((ov_e - sp_s) / sp_len) * len(orig_sub))))
                out_parts.append(orig_sub[o_start:o_end])
                span_cursors[sp_i] = o_end
                cur = ov_e

        if cur < w_end:
            out_parts.append(tts_text[cur:w_end])

        mapped_text = "".join(out_parts)
        if not mapped_text:
            # 当多个 TTS token 对应更短的原词（如 "人工智能" -> "AI"）时，合并时间区间避免生成空词
            if restored_unequal and touched_span_idx is not None and last_span_idx == touched_span_idx:
                prev = restored_unequal[-1]
                prev["endMs"] = max(int(prev.get("endMs", 0)), int(w.get("endMs", 0)))
            elif pending_start_ms is None:
                pending_start_ms = int(w.get("startMs", 0))
            last_span_idx = touched_span_idx
            continue

        new_w = {**w, "text": mapped_text}
        if pending_start_ms is not None:
            new_w["startMs"] = min(int(new_w.get("startMs", 0)), pending_start_ms)
            pending_start_ms = None
        restored_unequal.append(new_w)
        last_span_idx = touched_span_idx

    return restored_unequal


async def tts_with_word_boundaries(
    text: str, voice: str, rate: str, mp3_path: Path
) -> list[dict]:
    """
    Use edge_tts.Communicate with boundary='WordBoundary' to get exact millisecond
    word timestamps for karaoke captions & word-synced animation triggers (useCue).
    """
    comm = edge_tts.Communicate(text, voice=voice, rate=rate, boundary="WordBoundary")
    words: list[dict] = []
    with open(mp3_path, "wb") as audio_file:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start_ms = int(round(chunk["offset"] / 10000))
                dur_ms = int(round(chunk["duration"] / 10000))
                words.append(
                    {
                        "text": chunk["text"],
                        "startMs": start_ms,
                        "endMs": start_ms + max(40, dur_ms),
                    }
                )
    return words


def fallback_words_from_text(text: str, duration_sec: float) -> list[dict]:
    """Fallback proportional word timings if offline TTS is used."""
    tokens = re.findall(r"[A-Za-z0-9.%+-]+|[\u4e00-\u9fa5]{1,2}", text)
    if not tokens:
        return [{"text": text, "startMs": 0, "endMs": int(duration_sec * 1000)}]
    total_chars = sum(len(t) for t in tokens)
    eff_ms = int(max(400, (duration_sec - 0.15) * 1000))
    cur = 0
    out = []
    for t in tokens:
        span = max(50, int(eff_ms * (len(t) / max(1, total_chars))))
        out.append({"text": t, "startMs": cur, "endMs": cur + span})
        cur += span
    return out


VALID_THEMES = ("dark_yellow", "apple", "claude", "financial", "terminal")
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


_COMPLIANCE_RULES_CACHE: dict | None = None
_DEFAULT_WX_ALLOWED_SYMBOLS = "《》“”‘’\"\"''：:+＋？?%％℃ "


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
    if track == "ai_tools" and title_str:
        head_title = title_str[:8].lower()
        if "万星" not in head_title and "k星" not in head_title and "千星" not in head_title:
            warnings.append(
                "[ai_tools 锚点] 标题前 5~8 字建议带「X万星」权威锚点（实测可稳定 5s 完播率在 39%~50%）"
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

    bgm = ep.get("bgm")
    if bgm and str(bgm).strip().lower() not in ("random", "auto"):
        stem = Path(str(bgm).strip().removeprefix("bgm/")).stem
        if stem not in bgm_library.TRACK_MAP and not (BGM_DIR / f"{stem}.mp3").exists():
            warnings.append(f"指定 bgm={bgm!r} 不在内置 24 首曲库中，渲染时将随机回退")

    scenes = ep.get("scenes")
    if not isinstance(scenes, list) or len(scenes) == 0:
        errors.append("缺少 scenes 数组或分镜为空")
        return errors, warnings

    if not (4 <= len(scenes) <= 10):
        warnings.append(f"当前共 {len(scenes)} 个分镜（建议 6~8 个）")

    seen_ids: set[str] = set()
    total_chars = 0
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

        narration = str(sc.get("narration", "")).strip()
        if not narration:
            errors.append(f"[{sid}] narration 为空")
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

        # 素材图片分辨率预检：标记最大边 < 1080px 的低清图，避免 1080p 渲染发糊
        img_srcs: list[str] = []
        if isinstance(visual.get("media"), dict) and visual["media"].get("src"):
            img_srcs.append(str(visual["media"]["src"]))
        if isinstance(visual.get("video"), dict):
            if visual["video"].get("fallbackImage"):
                img_srcs.append(str(visual["video"]["fallbackImage"]))
            for fi in visual["video"].get("fallbackImages") or []:
                if fi:
                    img_srcs.append(str(fi))
        if visual.get("bgImage"):
            img_srcs.append(str(visual["bgImage"]))
        if img_srcs:
            try:
                from PIL import Image as _PILImage
            except Exception:
                _PILImage = None
            if _PILImage is not None:
                for rel_img in img_srcs:
                    if rel_img.startswith(("http://", "https://", "TODO")):
                        continue
                    abs_img = PUBLIC_DIR / rel_img
                    if abs_img.is_file() and abs_img.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                        try:
                            with _PILImage.open(abs_img) as _im:
                                iw, ih = _im.size
                            if max(iw, ih) < 1080:
                                warnings.append(
                                    f"[{sid}] 图片分辨率偏低 ({iw}x{ih}): {rel_img}（建议 ≥1080px，避免抖音压缩后发糊）"
                                )
                        except Exception:
                            pass
        if stype == "stickman" and not (
            isinstance(visual.get("stickman"), dict) and visual["stickman"].get("beats")
        ):
            errors.append(f"[{sid}] stickman 分镜缺少 visual.stickman.beats")
        elif stype == "diagram" and not (
            isinstance(visual.get("diagram"), dict) and visual["diagram"].get("lanes")
        ):
            errors.append(f"[{sid}] diagram 分镜缺少 visual.diagram.lanes")
        elif stype == "collage" and not (
            isinstance(visual.get("collage"), dict)
            and visual["collage"].get("headline")
            and visual["collage"].get("items")
        ):
            errors.append(f"[{sid}] collage 分镜缺少 visual.collage.headline 或 items")

        nar_norm = _norm_text(narration)
        if nar_norm:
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
            for i, sc in enumerate(visual.get("sfxCues") or []):
                if isinstance(sc, dict) and sc.get("at"):
                    at_pairs.append((f"sfxCues[{i}].at", str(sc["at"])))
            if isinstance(visual.get("engagePrompt"), dict) and visual["engagePrompt"].get("at"):
                at_pairs.append(("engagePrompt.at", str(visual["engagePrompt"]["at"])))

            for field, val in at_pairs:
                if _norm_text(val) not in nar_norm:
                    warnings.append(f"[{sid}] {field}={val!r} 未在 narration 中匹配到（将回退默认帧）")

            for kw_field in ("emphasis", "redWords"):
                for kw in visual.get(kw_field) or []:
                    if _norm_text(str(kw)) not in nar_norm:
                        warnings.append(f"[{sid}] {kw_field}={kw!r} 未在 narration 中匹配到（字幕不会高亮）")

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

    # 首镜前 8 字禁英文黑话 + 口播红线词扫描 + 互动指令撞车 + sfxCues 节奏检查
    if scenes and isinstance(scenes[0], dict):
        first_nar = str(scenes[0].get("narration") or "").strip()
        if track == "ai_tools" and first_nar:
            head_8 = _norm_text(first_nar)[:8]
            en_jargon = [w for w in re.findall(r"[a-z]{3,}", head_8) if w not in ("app",)]
            if en_jargon:
                warnings.append(
                    f"[2s跳出红线] 首镜前 8 字含英文技术词 {', '.join(en_jargon)}（建议用「刚刚飙破X万星+中文痛点结果」开场）"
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
    if not has_engage_prompt:
        warnings.append("全片未配置 visual.engagePrompt 视觉互动胶囊（建议在第 5 镜或片尾叠加站队/领地址提示，拉升收藏与评论率）")

    total_sfx_cues = sum(len((s.get("visual") or {}).get("sfxCues") or []) for s in scenes if isinstance(s, dict))
    is_deep_fmt = str(ep.get("contentFormat") or "").strip().lower() == "deep" or track == "history_deep"
    if not is_deep_fmt and total_sfx_cues < 3:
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
            if s.get("type") in ("video", "media", "stickman", "diagram", "collage", "showcase", "beforeafter")
            or bool((s.get("visual") or {}).get("bgImage"))
        )
        coverage = rich_visual_count / len(body_scenes)
        if coverage < 0.75:
            warnings.append(
                f"视觉密度偏低：{rich_visual_count}/{len(body_scenes)} 个正片分镜有图片/视频/底图"
                "（建议 ≥75%，为 timeline/versus/quote/flow 等分镜补充 visual.bgImage 消除留白感）"
            )

    if total_chars > 0:
        rate_str = str(ep.get("rate") or "+18%")
        rate_match = re.search(r"([+-]?\d+)", rate_str)
        rate_pct = int(rate_match.group(1)) if rate_match else 18
        cps = 4.65 * (1.0 + rate_pct / 100.0)
        est_sec = total_chars / max(3.5, cps)
        if is_deep_fmt:
            if est_sec < 60 or est_sec > 210:
                warnings.append(f"深度中视频口播 {total_chars} 字，预估 {est_sec:.0f}s（建议 80~190s）")
        else:
            if est_sec < 35:
                warnings.append(f"全片口播 {total_chars} 字，预估 {est_sec:.0f}s（偏短，建议 48~62s）")
            elif est_sec > 68:
                warnings.append(
                    f"全片口播 {total_chars} 字，预估 {est_sec:.0f}s（超过 65s 爆款黄金区；历史数据 50~60s 完播率是 80s+ 的 3~4 倍；若确需做深度长片可设 contentFormat=\"deep\"）"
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


def synthesize_episode_assets(
    script_path: Path,
    force_tts: bool = False,
    bgm_override: str | None = None,
    theme_override: str | None = None,
) -> tuple[dict, Path]:
    errors, warnings = validate_script(script_path)
    for w in warnings:
        print(f"  ⚠️ [预检告警] {w}")
    if errors:
        for e in errors:
            print(f"  ❌ [预检错误] {e}")
        sys.exit(1)

    with open(script_path, "r", encoding="utf-8") as f:
        episode = json.load(f)

    slug = episode.get("slug") or script_path.parent.name
    episode["slug"] = slug
    fps = int(episode.get("fps", 30))
    voice = episode.get("voice", "zh-CN-YunxiNeural")
    rate = episode.get("rate", "+18%")

    public_ep_dir = PUBLIC_DIR / "episodes" / slug
    public_ep_dir.mkdir(parents=True, exist_ok=True)

    # Ensure procedural sound effects (whoosh, hit, pop, ding, cannon, explosion, drum, sword)
    sfx_dir = PUBLIC_DIR / "sfx"
    audio_synth.ensure_sfx(sfx_dir)
    episode["sfx"] = {
        "whoosh": "sfx/whoosh.wav",
        "hit": "sfx/hit.wav",
        "pop": "sfx/pop.wav",
        "ding": "sfx/ding.wav",
        "cannon": "sfx/cannon.wav",
        "explosion": "sfx/explosion.wav",
        "drum": "sfx/drum.wav",
        "sword": "sfx/sword.wav",
    }

    total_frames = 0
    total_seconds = 0.0

    print(f"\n🎙️ [Step 1/4] 正在为剧集《{episode.get('title')}》合成逐词时间轴配音...")

    ep_tts_overrides = episode.get("ttsOverrides") if isinstance(episode.get("ttsOverrides"), dict) else {}

    for idx, scene in enumerate(episode.get("scenes", [])):
        scene_id = scene.get("id") or f"scene-{idx + 1}"
        scene["id"] = scene_id
        narration = scene["narration"].strip()
        scene_overrides = dict(ep_tts_overrides)
        if isinstance(scene.get("ttsOverrides"), dict):
            scene_overrides.update(scene["ttsOverrides"])
        tts_text, applied_polyphones, tts_spans = _build_tts_text_and_spans(narration, scene_overrides)

        # 若为本地视频分镜且未显式指定 sourceDurationSec，自动探测原片时长供 <Loop> 精确循环
        if scene.get("type") == "video":
            vis_obj = scene.get("visual")
            vid_cfg = vis_obj.get("video") if isinstance(vis_obj, dict) else None
            if isinstance(vid_cfg, dict) and vid_cfg.get("sourceDurationSec") is None:
                vid_src = str(vid_cfg.get("src") or "").strip()
                if vid_src and not vid_src.startswith(("http://", "https://", "TODO")):
                    vid_abs = PUBLIC_DIR / vid_src.lstrip("/")
                    if vid_abs.is_file():
                        try:
                            vid_dur = probe_duration(vid_abs)
                            if vid_dur > 0:
                                vid_cfg["sourceDurationSec"] = round(vid_dur, 3)
                        except Exception as exc:
                            print(f"  ⚠️ [{scene_id}] 探测视频时长失败 ({vid_src}): {exc}")

        mp3_path = public_ep_dir / f"{scene_id}.mp3"
        words_path = public_ep_dir / f"{scene_id}.words.json"

        need_synth = (
            force_tts
            or not mp3_path.exists()
            or mp3_path.stat().st_size == 0
            or not words_path.exists()
        )
        if not need_synth:
            cached = json.loads(words_path.read_text(encoding="utf-8"))
            if (
                cached.get("narration") != narration
                or cached.get("ttsText", cached.get("narration")) != tts_text
                or cached.get("rate") != rate
                or cached.get("voice", "zh-CN-YunxiNeural") != voice
            ):
                need_synth = True

        if need_synth:
            if applied_polyphones:
                pairs_str = " / ".join(f"{src}→{dst}" for src, dst in applied_polyphones)
                print(f"  🔤 [{scene_id}] 多音字纠音: {pairs_str}（字幕自动还原原字）")
            try:
                words = asyncio.run(
                    tts_with_word_boundaries(tts_text, voice, rate, mp3_path)
                )
            except Exception as e:
                print(f"  ⚠️ edge-tts 在线合成异常 ({e})，切换至 macOS 本机离线语音引擎...")
                aiff_path = public_ep_dir / f"{scene_id}.aiff"
                run_cmd(["say", "-v", "Tingting", "-r", "225", "-o", str(aiff_path), tts_text])
                run_cmd(
                    [
                        "ffmpeg",
                        "-y",
                        "-i",
                        str(aiff_path),
                        "-c:a",
                        "libmp3lame",
                        "-q:a",
                        "2",
                        str(mp3_path),
                    ]
                )
                if aiff_path.exists():
                    aiff_path.unlink()
                words = []

            audio_sec = probe_duration(mp3_path)
            if not words:
                words = fallback_words_from_text(narration, audio_sec)
            else:
                words = restore_display_words(
                    words,
                    narration,
                    tts_text,
                    spans=tts_spans,
                    overrides=scene_overrides,
                )

            words_path.write_text(
                json.dumps(
                    {
                        "narration": narration,
                        "ttsText": tts_text,
                        "voice": voice,
                        "rate": rate,
                        "words": words,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        else:
            words = json.loads(words_path.read_text(encoding="utf-8"))["words"]
            print(f"  ⚡ [{scene_id}] 复用已缓存逐词配音 ({len(words)} words)")

        audio_sec = probe_duration(mp3_path)
        # 紧缩分镜尾音留白：首镜 0.18s 快速切入正片，中段 0.22s 保持高密度节奏，片尾 0.25s 干净收束
        tail_pad = 0.18 if idx == 0 else (0.12 if scene.get("type") == "outro" else 0.22)
        scene_sec = audio_sec + tail_pad
        scene_frames = max(45, int(math.ceil(scene_sec * fps)))

        scene["audioFile"] = f"episodes/{slug}/{mp3_path.name}"
        scene["durationInSeconds"] = round(scene_sec, 3)
        scene["durationInFrames"] = scene_frames
        scene["startFrame"] = total_frames
        scene["words"] = words

        total_frames += scene_frames
        total_seconds += scene_sec
        print(
            f"  ✓ [{scene_id}] 时长: {audio_sec:.2f}s | 词数: {len(words)} | 帧数: {scene_frames}f"
        )

    resolved_theme = resolve_theme(theme_override, episode)
    episode["theme"] = resolved_theme
    bgm_choice = bgm_override or episode.get("bgm") or "random"
    bgm_rel = resolve_bgm_file(bgm_choice)
    print(f"\n🎨 [Step 2/4] 视觉主题风格: [{resolved_theme}] | 挂载音乐库: {bgm_rel} (音量: {episode.get('bgmVolume', 0.26)})")
    episode["bgmFile"] = bgm_rel
    episode.setdefault("bgmVolume", 0.26)
    episode["totalDurationInFrames"] = total_frames

    timeline_path = script_path.parent / "timeline.json"
    with open(timeline_path, "w", encoding="utf-8") as f:
        json.dump(episode, f, ensure_ascii=False, indent=2)

    print(
        f"  ✓ 已生成逐词时间轴配置: {timeline_path} (总帧数: {total_frames}, 总时长: {total_frames / fps:.2f}s)"
    )
    return episode, timeline_path


def mix_bgm_and_master(
    src_video: Path, bgm_abs: Path | None, out_video: Path, bgm_vol: float = 0.26
) -> None:
    """
    FFmpeg 母带处理：若提供 BGM 则使用人声侧链闪避（sidechain ducking）混音，
    并统一执行抖音 -16 LUFS 响度标准化。
    """
    if bgm_abs is not None and bgm_abs.exists():
        filter_complex = (
            f"[0:a]asplit=2[vo_main][vo_sc];"
            f"[1:a]aloop=loop=-1:size=2e+09,volume={bgm_vol}[bgm_loop];"
            f"[bgm_loop][vo_sc]sidechaincompress=threshold=0.03:ratio=4:attack=15:release=220[bgm_duck];"
            f"[vo_main][bgm_duck]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            f"loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
        )
        run_cmd(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(src_video),
                "-i",
                str(bgm_abs),
                "-filter_complex",
                filter_complex,
                "-map",
                "0:v:0",
                "-map",
                "[aout]",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(out_video),
            ]
        )
    else:
        run_cmd(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(src_video),
                "-c:v",
                "copy",
                "-af",
                "loudnorm=I=-16:TP=-1.5:LRA=11",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(out_video),
            ]
        )


def _truncate_text(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[:limit].rstrip("，。！？、；：|｜ ")


def _infer_tags(episode: dict) -> list[str]:
    """优先使用 script.json 中的 tags（自动清洗英文 slug / 劝退标签 / 跨垂类污染）；否则按赛道自动匹配精准中文标签。"""
    track = _detect_content_track(episode)
    slug_val = str(episode.get("slug", ""))

    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in episode.get("tags") or []:
        t = re.sub(r"\s+", "", str(raw).lstrip("#"))
        tl = t.lower()
        if not t or tl in seen:
            continue
        if _is_slug_like_tag(t, slug_val):
            continue
        if any(bad in tl for bad in _BAD_TAG_KEYWORDS):
            continue
        if track not in ("ai_frontier", "ai_tools") and tl in ("ai", "人工智能"):
            continue
        seen.add(tl)
        cleaned.append(t)

    if cleaned:
        return cleaned

    if track == "history_deep":
        return ["历史科普", "中国历史", "古代战役", "硬核历史", "涨知识"]
    if track == "ai_tools":
        return ["GitHub", "开源项目", "AI工具", "效率神器", "人工智能"]
    if track == "ai_frontier":
        return ["硬核科普", "人工智能", "科技前沿", "大模型", "涨知识"]
    return ["硬核科普", "冷知识", "涨知识", "万物皆可科普", "科普一下"]


def write_douyin_publish_info(episode: dict, ep_out_dir: Path) -> Path:
    """生成同时适配「抖音创作者中心」与「微信视频号」的差异化发布配置、合规标题、净化标签与视频章节。"""
    title = str(episode.get("title", "")).strip()
    topic = str(episode.get("topic", title)).strip()
    fps = int(episode.get("fps") or 30)
    track = _detect_content_track(episode)

    # 微信视频号短标题严格限制 6~16 字（剔除不支持标点并折叠多余空格）
    raw_short = str(episode.get("shortTitle") or title).strip()
    clean_short = re.sub(r"[！!，,。、？?：:；;\"'“”‘’（）()【】\[\]]", " ", raw_short)
    clean_short = re.sub(r"\s+", " ", clean_short).strip()
    wechat_short = _truncate_text(clean_short, 16)

    # 抖音作品标题严格限制 ≤30 字（仅生成唯一主标题，彻底移除容易误选的方案 B 营销后缀标题）
    if len(title) >= 16:
        douyin_title = _truncate_text(title, 30)
    else:
        douyin_title = _truncate_text(f"{title}：{topic.split('：')[-1]}" if "：" in topic else title, 30)
        if len(douyin_title) < 16 and topic != title:
            douyin_title = _truncate_text(f"{title}｜{topic}", 30)

    tags = _infer_tags(episode)
    douyin_tags_str = "".join(f"#{t} " for t in tags[:5])
    wechat_tags_str = "".join(f"#{t} " for t in tags[:5])

    collection_map = {
        "history_deep": "硬核历史复盘",
        "ai_tools": "GitHub开源AI神器",
        "ai_frontier": "AI前沿硬核拆解",
        "extreme_science": "极端物理与冷知识奇观",
    }
    share_hook_map = {
        "history_deep": "转给喜欢读历史的朋友，看看这场仗有多反常识！",
        "ai_tools": "先点赞收藏防走丢，转给天天加班的同事用上这个免费开源神器！",
        "ai_frontier": "转发给关心 AI 趋势的朋友，1分钟跟上最新进展！",
        "extreme_science": "转给身边好奇心爆棚的朋友，考考他知不知道这个冷知识！",
    }
    default_question_map = {
        "history_deep": f"如果换作你是指挥官，面对「{wechat_short}」这一局你会怎么打？",
        "ai_tools": f"这个开源神器你最想拿来自动化什么软件？需要 GitHub 项目地址的评论区打【开源】！",
        "ai_frontier": f"关于「{wechat_short}」，你觉得是里程碑还是新风险？选一边聊聊！",
        "extreme_science": f"你以前是不是也被电影骗了？关于「{wechat_short}」你最意外哪一点？",
    }

    checklist: list[str] = []
    questions: list[str] = []
    chapters: list[str] = []
    scene_highlights: list[str] = []
    for s in episode.get("scenes", []):
        vis = s.get("visual", {})
        for item in vis.get("checklist", []):
            if item.get("text"):
                checklist.append(str(item["text"]))
        if vis.get("question"):
            questions.append(str(vis["question"]))
        label = str(vis.get("title") or vis.get("kicker") or "").strip()
        if label and s.get("type") != "outro":
            scene_highlights.append(label)
        if "startFrame" in s:
            sec = int(round(s["startFrame"] / max(1, fps)))
            m, r = divmod(sec, 60)
            ch_label = label or str(s.get("id", "")).strip()
            if ch_label:
                chapters.append(f"{m:02d}:{r:02d} {ch_label}")

    explicit_pin = str(episode.get("pinQuestion") or "").strip()
    pin_question = explicit_pin or (questions[-1] if questions else default_question_map[track])

    bullet_items = checklist[:4] if checklist else scene_highlights[:3]
    bullets = "\n".join(f"• {t}" for t in bullet_items) if bullet_items else f"• {title}"
    chapters_block = "\n".join(chapters) if chapters else "（渲染生成 timeline.json 后自动提取精确时间戳）"

    platform_advice_map = {
        "ai_tools": "📱 抖音主力（近1~3个月GitHub新星，高收藏/涨粉）；微信视频号仅大众通用款可同步，纯极客小工具勿发视频号",
        "extreme_science": "💬 微信视频号主力（30–50岁高完播/高转发）；抖音仅强奇观短爆款可发",
        "ai_frontier": "📱💬 双平台通吃（顶流AI大事件，抖音重前3秒、视频号重反转传播）",
        "history_deep": "⚠️ 仅限独立历史号或视频号长片（严禁发往抖音科技主号）",
    }

    copy_text = f"""============================================================
零、发布前 5 秒防呆自检（双平台后台复盘红线）
============================================================
[ ] 平台匹配：{platform_advice_map[track]}
[ ] 发布时间护栏：抖音主攻 12:30–13:30（避开早 7 点！）；视频号严禁短时间连发，同平台每日最多 1~2 条且间隔 ≥8 小时
[ ] 标题直接复制下方唯一主标题（前 5 字带「X万星」锚点，确保无漏字/错字）
[ ] 话题标签纯净：#GitHub 放首位、无英文 slug、无跨垂类 #AI（非 AI 题）、无 #作品由ai生成
[ ] 封面已手动上传 out/{episode.get('slug', '')}/{episode.get('slug', '')}_cover.jpeg
[ ] 抖音务必填入「视频章节」（实测安装/开源地址章节占 55%+ 点击，助推搜索流量）
[ ] 发布后 1 分钟内发置顶首评（扣1/二选一），视频号立刻自点「推荐(👍)」并转 1~2 个活跃群撬动「朋友♡」池

============================================================
一、抖音创作者中心（Douyin）发布配置  [赛道: {track}]
============================================================

【1. 作品标题（≤30 字，直接复制使用）】
{douyin_title}（{len(douyin_title)}字）

【2. 作品简介 + 话题标签（直接整段复制到「添加作品简介」）】
{topic}

核心看点：
{bullets}

{douyin_tags_str}

【3. 扩展信息 → 视频章节（>60s 视频务必填入，提升搜索流量与完播）】
{chapters_block}

【4. 抖音发布页避坑勾选】
• 设置封面：上传 out/{episode.get('slug', '')}/{episode.get('slug', '')}_cover.jpeg（居中裁切 3:4 竖封面，绝不用系统自动截帧）
• 官方活动：优先勾选垂直知识/科普活动蹭流量池
• 自主声明：若含 AI 生成镜头，在平台「自主声明」处按规勾选即可；切勿在正文/话题里打 #作品由ai生成 #ai生成视频（实测 2s 跳出率 >60%）

============================================================
二、微信视频号（WeChat Channels）发布配置  [重推荐(赞) + 社交转发]
============================================================

【1. 短标题（严格 6~16 字，直接填「短标题」栏，绝不报错）】
{wechat_short}（共{len(wechat_short)}字）

【2. 视频描述 + #话题（直接整段复制到「视频描述」，含推荐与社交转发钩子）】
{title}
{topic}

核心要点：
{bullets}

👍 涨知识了点个「推荐」，让更多朋友看到！
👉 {share_hook_map[track]}
💬 {pin_question}

{wechat_tags_str}

【3. 微信视频号发布页避坑勾选】
• 声明原创：务必勾选底部「声明原创」，开启原创标记与分成
• 位置：建议清空具体城市（跨地域科普不局限同城池）
• 添加到合集：归入「{collection_map[track]}」合集，提升连看率
• 冷启动破冰：发布后第一时间分享至 1~2 个活跃微信群或朋友圈并自点「推荐」，撬动“朋友在看”二阶流量

============================================================
三、双平台破零互动组合拳（解决 0.03% 评论率死穴）
============================================================
1️⃣ 置顶首评（发布 1 分钟内发并置顶）：
💬 {pin_question}（选边/扣数字，看看评论区哪派人最多！）

2️⃣ 补刀神评（发布 5 分钟后发第二条，激发路人反驳或共鸣）：
💡 补充一个更离谱的细节：其实很多人第一反应都猜反了，你刚才第 3 秒猜对了吗？
"""
    douyin_txt = ep_out_dir / "douyin_publish_info.txt"
    douyin_txt.write_text(copy_text, encoding="utf-8")
    return douyin_txt


def render_video_and_cover(episode: dict, aspect: str = "vertical") -> Path:
    slug = episode["slug"]
    ep_out_dir = OUT_DIR / slug
    ep_out_dir.mkdir(parents=True, exist_ok=True)

    # 渲染成片时移除 Remotion 侧 BGM，仅输出人声+SFX 干声视频；
    # BGM 统一在 Step 4 由 FFmpeg 侧链闪避混入，同时保留 _dry.mp4 以支持 2 秒真正无损换 BGM。
    render_episode = {**episode, "bgmFile": None}
    props_file = ep_out_dir / "input_props.json"
    with open(props_file, "w", encoding="utf-8") as f:
        json.dump({"episode": render_episode}, f, ensure_ascii=False, indent=2)

    browser_exec = os.environ.get(
        "REMOTION_BROWSER_EXECUTABLE",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    )
    browser_args = (
        [f"--browser-executable={browser_exec}"] if Path(browser_exec).exists() else []
    )

    bgm_rel = episode.get("bgmFile")
    bgm_abs = (PUBLIC_DIR / bgm_rel) if bgm_rel else None
    bgm_vol = float(episode.get("bgmVolume", 0.26))

    targets: list[tuple[str, str, str, str, str]] = []
    if aspect in ("vertical", "both"):
        targets.append(("9:16 竖屏 (1080x1920)", "KepuCover", "KepuVideo", "", "_cover.jpeg"))
    if aspect in ("landscape", "both"):
        targets.append(
            (
                "16:9 横屏 (1920x1080)",
                "KepuCoverLandscape",
                "KepuVideoLandscape",
                "_landscape",
                "_cover_landscape.jpeg",
            )
        )

    last_final = ep_out_dir / f"{slug}_final.mp4"
    outputs_summary: list[str] = []

    for label, cover_comp, video_comp, suffix, cover_suffix in targets:
        dry_video_path = ep_out_dir / f"{slug}{suffix}_dry.mp4"
        final_video_path = ep_out_dir / f"{slug}{suffix}_final.mp4"
        cover_path = ep_out_dir / f"{slug}{cover_suffix}"

        print(f"\n🖼️ [Step 3/4] 正在渲染 {label} 封面图 (主题: {episode.get('theme', 'dark_yellow')})...")
        run_cmd(
            [
                "npx",
                "remotion",
                "still",
                "src/index.ts",
                cover_comp,
                str(cover_path),
                f"--props={props_file}",
                "--image-format=jpeg",
                "--jpeg-quality=95",
                *browser_args,
            ]
        )

        print(f"\n🎬 [Step 3.5/4] 正在通过 Remotion 渲染 {label} 高清动画视频 (PNG无损帧 + BT.709 yuv420p + CRF16)...")
        run_cmd(
            [
                "npx",
                "remotion",
                "render",
                "src/index.ts",
                video_comp,
                str(dry_video_path),
                f"--props={props_file}",
                "--codec=h264",
                "--image-format=png",
                "--pixel-format=yuv420p",
                "--color-space=bt709",
                "--crf=16",
                "--concurrency=3",
                "--timeout=120000",
                *browser_args,
            ]
        )

        print(
            f"\n🎚️ [Step 4/4] 正在使用 FFmpeg 对 {label} 执行侧链闪避混音 [{bgm_rel or '无BGM'}] + 响度标准化 (-16 LUFS)..."
        )
        mix_bgm_and_master(dry_video_path, bgm_abs, final_video_path, bgm_vol=bgm_vol)
        last_final = final_video_path
        outputs_summary.append(f"📹 {label} 成片: {final_video_path}")
        outputs_summary.append(f"🖼️ {label} 封面: {cover_path}")

    douyin_txt = write_douyin_publish_info(episode, ep_out_dir)

    print("\n" + "=" * 65)
    print("🎉 v2 成片制作完成！")
    for line in outputs_summary:
        print(line)
    print(f"📝 抖音文案标签: {douyin_txt}")
    print("=" * 65 + "\n")
    return last_final


def generate_script_via_gemini(topic: str, slug: str) -> Path:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print(
            "❌ 未检测到 GEMINI_API_KEY 环境变量。\n"
            "💡 直接在 Antigravity 对话里告诉 AI 你的选题即可 0 成本全自动生成并渲染！"
        )
        sys.exit(1)

    example_path = ROOT_DIR / "episodes" / "deepseek-moe" / "script.json"
    example_json = (
        example_path.read_text(encoding="utf-8") if example_path.exists() else "{}"
    )

    theme_guide = "\n".join(
        [
            "- dark_yellow: 经典黑底黄字高对比（通用硬核 AI / 科技爆款科普）",
            "- apple: Apple 极简发布会白（硬件、芯片、光刻、机器人、产品设计）",
            "- claude: Claude 暖米人文风（思维、哲学、伦理、教育、历史、职场）",
            "- financial: 华尔街黑金财经风（市值、融资、财报、商业格局、巨头博弈）",
            "- terminal: 极客矩阵终端绿（网络安全、黑客漏洞、内核、代码、开源）",
        ]
    )
    bgm_guide = "\n".join(
        f"- {spec['id']}: {spec['label']} — {spec['best_for']}"
        for spec in bgm_library.TRACKS
    )

    prompt = f"""你是一位同时运营抖音 + 微信视频号的百万粉硬核科普短视频编导（账号名：AI风向标）。
请围绕主题：「{topic}」，编写一期 **48~60 秒** 的 9:16 竖屏科普视频分镜脚本 JSON（全片口播严格控制在 270~340 字，语速默认 `+20%`）。

请根据选题气质从以下 5 套视觉主题中择一填入顶层 `theme` 字段：
{theme_guide}

请从以下 24 首免版权音乐库中择一填入顶层 `bgm` 字段：
{bgm_guide}

严格约束（基于双平台真实完播与互动数据沉淀）：
1. 5~7 个分镜，优先使用高留存可视化分镜：`video` / `stickman` / `hook` / `versus` / `flow` / `bignumber` / `bars` / `analogy` / `timeline` / `media` / `outro`。
2. 黄金前 15 字法则：默认信息流观众未看过封面，第 1 镜口播前 15 字内必须直接抛出完整核心反常识结论或极端后果，首镜总字数 ≤55 字。
3. 极短片尾铁律：`outro` 分镜配音严格 ≤35 字（4~6 秒），一句反问或社交转发钩子干脆收尾，绝不写 10 秒以上的冗长复读总结！
4. 双平台运营与高点击率封面字段必填：
   - `coverTitle`: **严格 2 行极简震惊体/标题党大字**（每行 4~7 字、两行总计 ≤12 字！第 1 行纯白抛出反常场景，第 2 行明黄砸出震惊结果/强悬念，例：`["不穿宇航服", "15秒就晕死！"]`、`["待满45分钟", "直接疯掉？！"]`）
   - `shortTitle`: 微信视频号短标题（严格 6~16 字）
   - `tags`: 4~5 个精准中文垂直标签（严禁英文 slug、严禁非 AI 题混入 `#AI`、严禁 `#作品由ai生成`）
   - `pinQuestion`: 高争议/二选一置顶首评提问
5. 所有 `at` / `titleAt` / `emphasis` / `redWords` 的关键词必须能在对应分镜的 `narration` 中逐字匹配到。

严格参照以下 JSON 结构和字段规范（直接输出合法 JSON）：
{example_json}
"""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        result = json.loads(resp.read().decode("utf-8"))

    raw_text = result["candidates"][0]["content"]["parts"][0]["text"].strip()
    raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
    raw_text = re.sub(r"\s*```$", "", raw_text)
    script_data = json.loads(raw_text)
    script_data["slug"] = slug

    ep_dir = ROOT_DIR / "episodes" / slug
    ep_dir.mkdir(parents=True, exist_ok=True)
    script_path = ep_dir / "script.json"
    with open(script_path, "w", encoding="utf-8") as f:
        json.dump(script_data, f, ensure_ascii=False, indent=2)
    return script_path


def swap_bgm_fast(video_path: Path, bgm_name: str, bgm_vol: float = 0.24) -> Path:
    """
    2-second FFmpeg audio remix: replace BGM from the paired *_dry.mp4 stem (avoiding double-BGM layering)
    with voice-aware sidechain ducking and -16 LUFS loudnorm mastering, without re-rendering video frames.
    """
    bgm_rel = resolve_bgm_file(bgm_name)
    bgm_abs = PUBLIC_DIR / bgm_rel

    # 优先使用同目录下的干声母版 (*_dry.mp4)，实现真正无损替换而非叠加两首 BGM
    src_video = video_path
    if video_path.stem.endswith("_final"):
        dry_candidate = video_path.with_name(f"{video_path.stem[:-6]}_dry.mp4")
        if dry_candidate.exists():
            src_video = dry_candidate
            print(f"  🎙️ 检测到干声母版 {dry_candidate.name}，将执行真正无损 BGM 替换（无旧 BGM 叠播）")
        else:
            print(
                f"  ⚠️ 未找到干声母版 {dry_candidate.name}，将直接向 {video_path.name} 混入新 BGM"
                "（若原视频已含 BGM 可能会叠播；建议重新 render 一次生成干声母版）"
            )

    tmp_out = video_path.with_name(f"{video_path.stem}_bgm_tmp.mp4")
    mix_bgm_and_master(src_video, bgm_abs, tmp_out, bgm_vol=bgm_vol)
    tmp_out.replace(video_path)
    print(f"🎉 已为 {video_path.name} 极速替换/混入背景音乐 [{bgm_rel}]（带人声侧链闪避）！")
    return video_path


def batch_render_episodes(
    script_paths: list[Path],
    force: bool = False,
    force_tts: bool = False,
    bgm_override: str | None = None,
    theme_override: str | None = None,
) -> None:
    """批量增量渲染多期剧集：自动跳过成片与封面均已最新且未过期的剧集。"""
    rendered, skipped, failed = 0, 0, 0
    for sp in script_paths:
        rel = sp.relative_to(ROOT_DIR) if sp.is_relative_to(ROOT_DIR) else sp
        try:
            ep_meta = json.loads(sp.read_text(encoding="utf-8"))
            slug = ep_meta.get("slug") or sp.parent.name
        except Exception as exc:
            print(f"❌ [{rel}] 读取失败，跳过: {exc}")
            failed += 1
            continue

        ep_out_dir = OUT_DIR / slug
        final_mp4 = ep_out_dir / f"{slug}_final.mp4"
        cover_jpeg = ep_out_dir / f"{slug}_cover.jpeg"
        script_mtime = sp.stat().st_mtime

        can_skip = (
            not force
            and not force_tts
            and bgm_override is None
            and theme_override is None
        )
        if can_skip:
            archived_hit: Path | None = None
            slug_pat = re.compile(rf"^{re.escape(slug)}(?:-(?:已发布|归档|撞题归档.*))?$")
            if (OUT_DIR / f"{slug}-已发布").is_dir():
                archived_hit = OUT_DIR / f"{slug}-已发布"
            else:
                for bucket in (OUT_DIR / "已发布", OUT_DIR / "归档"):
                    if not bucket.is_dir():
                        continue
                    for cand in bucket.iterdir():
                        if cand.is_dir() and slug_pat.match(cand.name):
                            archived_hit = cand
                            break
                    if archived_hit is not None:
                        break
            if archived_hit is not None:
                rel_arch = archived_hit.relative_to(ROOT_DIR) if archived_hit.is_relative_to(ROOT_DIR) else archived_hit
                print(f"⚡ 跳过已发布/归档剧集: {rel} -> {rel_arch}")
                skipped += 1
                continue

        up_to_date = (
            can_skip
            and final_mp4.exists()
            and final_mp4.stat().st_size > 0
            and cover_jpeg.exists()
            and cover_jpeg.stat().st_size > 0
            and final_mp4.stat().st_mtime >= script_mtime
            and cover_jpeg.stat().st_mtime >= script_mtime
        )
        if up_to_date:
            print(f"⚡ 跳过已最新剧集: {rel} -> {final_mp4.name}")
            skipped += 1
            continue

        errs, warns = validate_script(sp)
        for w in warns:
            print(f"  ⚠️ [{slug}] {w}")
        if errs:
            for e in errs:
                print(f"  ❌ [{slug}] {e}")
            failed += 1
            continue

        try:
            episode, _ = synthesize_episode_assets(
                sp,
                force_tts=force_tts,
                bgm_override=bgm_override,
                theme_override=theme_override,
            )
            render_video_and_cover(episode)
            rendered += 1
        except Exception as exc:
            print(f"❌ [{slug}] 渲染失败: {exc}")
            failed += 1

    print(
        f"\n📦 批量出片汇总：成功渲染 {rendered} 期 | 增量跳过 {skipped} 期 | 失败 {failed} 期"
    )
    if failed > 0:
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="AI 科技科普短视频自动化流水线 v2")
    sub = parser.add_subparsers(dest="command", required=True)

    render_p = sub.add_parser("render", help="根据分镜 script.json 合成逐词配音、挂载音乐库并渲染 9:16 视频")
    render_p.add_argument("script", type=str, help="分镜脚本路径")
    render_p.add_argument("--force-tts", action="store_true", help="强制重新合成配音")
    render_p.add_argument(
        "--bgm",
        type=str,
        default=None,
        help="指定 public/bgm/ 下的曲目名，填 random 或省略则随机抽取",
    )
    render_p.add_argument(
        "--theme",
        type=str,
        default=None,
        choices=["auto", *VALID_THEMES],
        help="视觉风格: dark_yellow / apple / claude / financial / terminal / auto",
    )
    render_p.add_argument(
        "--aspect",
        type=str,
        default="vertical",
        choices=["vertical", "landscape", "both"],
        help="输出画幅: vertical (9:16) / landscape (16:9) / both (横竖屏双出)",
    )

    topic_p = sub.add_parser("topic", help="输入科普主题，调用 Gemini API 自动生成分镜并渲染成片")
    topic_p.add_argument("topic", type=str, help="科普主题名称")
    topic_p.add_argument("--slug", type=str, default=None, help="英文目录标识")
    topic_p.add_argument(
        "--bgm",
        type=str,
        default=None,
        help="指定 public/bgm/ 下的曲目名，填 random 或省略则随机抽取",
    )
    topic_p.add_argument(
        "--theme",
        type=str,
        default=None,
        choices=["auto", *VALID_THEMES],
        help="视觉风格: dark_yellow / apple / claude / financial / terminal / auto",
    )

    swap_p = sub.add_parser("swap-bgm", help="2秒极速为已有视频替换/混入 public/bgm/ 中的背景音乐")
    swap_p.add_argument("video", type=str, help="已有成片 MP4 路径")
    swap_p.add_argument(
        "bgm",
        type=str,
        nargs="?",
        default="random",
        help="曲目名，如 tech_pulse / suspense_reveal / random（默认随机抽取）",
    )
    swap_p.add_argument("--volume", type=float, default=0.24, help="BGM 混音音量 (默认 0.24)")

    val_p = sub.add_parser("validate", help="静态预检分镜 script.json 的结构合法性与音画同步匹配度")
    val_p.add_argument(
        "scripts",
        nargs="*",
        help="要检查的 script.json 路径（省略则检查 episodes/*/script.json）",
    )
    val_p.add_argument("--strict", action="store_true", help="将告警也视为失败（非零退出码）")

    pub_p = sub.add_parser("publish-info", help="0.1秒重新生成双平台（抖音+微信视频号）发布文案，无需重渲染视频")
    pub_p.add_argument("script", type=str, help="分镜 script.json 或 timeline.json 路径")

    cov_p = sub.add_parser("cover", help="3秒极速单独重渲染 9:16 封面图，不重渲染视频正片")
    cov_p.add_argument("scripts", nargs="+", help="一个或多个 script.json 路径")
    cov_p.add_argument("--out", type=str, default=None, help="可选自定义输出目录（若改了 out/<slug> 目录名，会自动识别 out/<slug>-已发布）")

    batch_p = sub.add_parser("batch-render", help="批量增量渲染多期剧集（自动跳过已是最新产物的剧集）")
    batch_p.add_argument(
        "scripts",
        nargs="*",
        help="要渲染的 script.json 路径（省略则扫描 episodes/*/script.json）",
    )
    batch_p.add_argument("--force", action="store_true", help="忽略增量时间戳，强制全部重渲染画面")
    batch_p.add_argument("--force-tts", action="store_true", help="强制重新合成配音并重渲染")
    batch_p.add_argument("--bgm", type=str, default=None, help="统一覆盖指定 BGM 曲目名")
    batch_p.add_argument(
        "--theme",
        type=str,
        default=None,
        choices=["auto", *VALID_THEMES],
        help="统一覆盖视觉风格: dark_yellow / apple / claude / financial / terminal / auto",
    )

    scout_p = sub.add_parser("scout", help="热点雷达：优先抓取互联网实时热点 + 国内外热门平台科普题材")
    scout_p.add_argument("--tier", choices=["all", "realtime", "platform"], default="all", help="按优先级分层过滤")
    scout_p.add_argument(
        "--track",
        choices=["all", "tools", "github", "ai", "science", "history", "ai_tools", "ai_frontier", "extreme_science", "history_deep"],
        default="all",
        help="按赛道过滤",
    )
    scout_p.add_argument("--region", choices=["all", "cn", "global"], default="all", help="按国内外区域过滤")
    scout_p.add_argument("--limit", type=int, default=20, help="终端展示条数上限（默认 20）")
    scout_p.add_argument("--no-cache", action="store_true", help="忽略本地缓存强制刷新")
    scout_p.add_argument("--json", action="store_true", help="以 JSON 格式输出")

    da_p = sub.add_parser("douyin-analyze", help="抖音作品互动体检与 0 评论抢救清单")
    da_p.add_argument("--count", type=int, default=30, help="拉取最近作品条数（默认 30）")
    da_p.add_argument("--limit", type=int, default=15, help="排行榜展示条数（默认 15）")
    da_p.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    da_p.add_argument("--no-save", action="store_true", help="不写入 out/analytics/ 报告文件")

    df_p = sub.add_parser("douyin-favorites", help="抖音收藏夹爆款逐字稿与钩子拆解")
    df_p.add_argument("--count", type=int, default=10, help="拉取收藏作品条数（默认 10）")
    df_p.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    df_p.add_argument("--no-save", action="store_true", help="不写入 out/analytics/ 报告文件")

    args = parser.parse_args()

    if args.command == "validate":
        targets = (
            [Path(p).resolve() for p in args.scripts]
            if args.scripts
            else sorted((ROOT_DIR / "episodes").glob("*/script.json"))
        )
        if not targets:
            print("⚠️ 未找到任何 script.json")
            sys.exit(1)
        total_err = 0
        total_warn = 0
        for sp in targets:
            errs, warns = validate_script(sp)
            total_err += len(errs)
            total_warn += len(warns)
            rel = sp.relative_to(ROOT_DIR) if sp.is_relative_to(ROOT_DIR) else sp
            status = "❌" if errs else ("⚠️" if warns else "✅")
            print(f"{status} {rel} (errors={len(errs)}, warnings={len(warns)})")
            for e in errs:
                print(f"    ❌ {e}")
            for w in warns:
                print(f"    ⚠️ {w}")
        if total_err > 0 or (args.strict and total_warn > 0):
            sys.exit(1)
    elif args.command == "render":
        script_path = Path(args.script).resolve()
        episode, _ = synthesize_episode_assets(
            script_path,
            force_tts=args.force_tts,
            bgm_override=args.bgm,
            theme_override=args.theme,
        )
        render_video_and_cover(episode, aspect=args.aspect)
    elif args.command == "topic":
        slug = args.slug or f"ep-{hashlib.sha256(args.topic.encode('utf-8')).hexdigest()[:8]}"
        script_path = generate_script_via_gemini(args.topic, slug)
        episode, _ = synthesize_episode_assets(
            script_path,
            force_tts=True,
            bgm_override=args.bgm,
            theme_override=args.theme,
        )
        render_video_and_cover(episode)
    elif args.command == "swap-bgm":
        swap_bgm_fast(Path(args.video).resolve(), args.bgm, bgm_vol=args.volume)
    elif args.command == "publish-info":
        sp = Path(args.script).resolve()
        if sp.name == "timeline.json" and (sp.parent / "script.json").is_file():
            script_src = sp.parent / "script.json"
            tl = sp
        else:
            script_src = sp
            tl = sp.parent / "timeline.json"
        ep_data = json.loads(script_src.read_text(encoding="utf-8"))
        if tl.is_file() and tl != script_src:
            tl_data = json.loads(tl.read_text(encoding="utf-8"))
            for top_key in ("totalDurationSec", "totalDurationInFrames", "durationInFrames"):
                if top_key in tl_data:
                    ep_data[top_key] = tl_data[top_key]
            tl_scenes = tl_data.get("scenes") or []
            tl_by_id = {
                str(sc.get("id")): sc
                for sc in tl_scenes
                if isinstance(sc, dict) and sc.get("id")
            }
            for idx, sc in enumerate(ep_data.get("scenes") or []):
                if not isinstance(sc, dict):
                    continue
                sid = str(sc.get("id") or "")
                tl_sc = tl_by_id.get(sid) if sid else None
                if tl_sc is None and not sid and idx < len(tl_scenes) and isinstance(tl_scenes[idx], dict):
                    tl_sc = tl_scenes[idx]
                if isinstance(tl_sc, dict):
                    for sc_key in ("durationInFrames", "startFrame", "durationInSeconds"):
                        if sc_key in tl_sc:
                            sc[sc_key] = tl_sc[sc_key]
        slug = ep_data.get("slug") or script_src.parent.name
        ep_data["slug"] = slug
        ep_out_dir = OUT_DIR / slug
        ep_out_dir.mkdir(parents=True, exist_ok=True)
        out_txt = write_douyin_publish_info(ep_data, ep_out_dir)
        print(f"📝 已重新生成双平台发布文案: {out_txt}")
    elif args.command == "cover":
        browser_exec = os.environ.get(
            "REMOTION_BROWSER_EXECUTABLE",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        )
        browser_args = [f"--browser-executable={browser_exec}"] if Path(browser_exec).exists() else []
        for raw_sp in args.scripts:
            sp = Path(raw_sp).resolve()
            ep_data = json.loads(sp.read_text(encoding="utf-8"))
            slug = ep_data.get("slug") or sp.parent.name
            ep_data["slug"] = slug
            if args.out:
                ep_out_dir = Path(args.out).resolve()
            elif not (OUT_DIR / slug).exists() and (OUT_DIR / f"{slug}-已发布").exists():
                ep_out_dir = OUT_DIR / f"{slug}-已发布"
            else:
                ep_out_dir = OUT_DIR / slug
            ep_out_dir.mkdir(parents=True, exist_ok=True)
            props_file = ep_out_dir / "input_props.json"
            props_file.write_text(json.dumps({"episode": ep_data}, ensure_ascii=False, indent=2), encoding="utf-8")
            cover_path = ep_out_dir / f"{slug}_cover.jpeg"
            print(f"🖼️ 正在极速渲染封面: {slug} -> {cover_path}")
            run_cmd([
                "npx", "remotion", "still", "src/index.ts", "KepuCover",
                str(cover_path), f"--props={props_file}", "--image-format=jpeg", "--jpeg-quality=95", *browser_args,
            ])
    elif args.command == "batch-render":
        targets = (
            [Path(p).resolve() for p in args.scripts]
            if args.scripts
            else sorted((ROOT_DIR / "episodes").glob("*/script.json"))
        )
        if not targets:
            print("⚠️ 未找到任何 script.json")
            sys.exit(1)
        batch_render_episodes(
            targets,
            force=args.force,
            force_tts=args.force_tts,
            bgm_override=args.bgm,
            theme_override=args.theme,
        )
    elif args.command == "scout":
        import trend_scout

        result = trend_scout.scout_trends(
            tier_filter=args.tier,
            track_filter=args.track,
            region_filter=args.region,
            use_cache=not args.no_cache,
        )
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            trend_scout.print_pretty_report(result, limit=args.limit)
    elif args.command == "douyin-analyze":
        import douyin_analytics

        rep = douyin_analytics.analyze_own_videos(
            count=args.count,
            limit=args.limit,
            save=not args.no_save,
        )
        if args.json:
            print(json.dumps(rep, ensure_ascii=False, indent=2))
        else:
            douyin_analytics._print_analyze_console(rep)
    elif args.command == "douyin-favorites":
        import douyin_analytics

        rep = douyin_analytics.breakdown_favorites(
            count=args.count,
            save=not args.no_save,
        )
        if args.json:
            print(json.dumps(rep, ensure_ascii=False, indent=2))
        else:
            douyin_analytics._print_favorites_console(rep)


if __name__ == "__main__":
    main()
