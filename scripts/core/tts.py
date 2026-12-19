"""Concurrent Edge-TTS word-boundary synthesis, polyphone restoration, and BGM/SFX asset prep."""

import asyncio
import difflib
import json
import math
import os
import random
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import edge_tts

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
PUBLIC_DIR = ROOT_DIR / "public"
BGM_DIR = PUBLIC_DIR / "bgm"
SCRIPTS_DIR = ROOT_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import audio_synth  # noqa: E402
import bgm_library  # noqa: E402

from .douyin_bgm import is_douyin_bgm_spec, pick_douyin_bgm_for_episode, resolve_douyin_bgm
from .validator import resolve_theme, validate_script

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


_BGM_TRACK_POOLS: dict[str, list[str]] = {
    "ai_tools": [
        "cyber_drive",
        "daily_hack",
        "tech_pulse",
        "agent_swarm",
        "hot_tool_lobby_chill",
        "silicon_storm",
    ],
    "ai_frontier": [
        "silicon_storm",
        "cyber_drive",
        "tech_pulse",
        "epic_breakthrough",
        "hyper_growth",
        "neural_flow",
    ],
    "extreme_science": [
        "hot_sci_investigations",
        "suspense_reveal",
        "future_minimal",
        "neural_flow",
        "cosmic_voyage",
        "hot_sci_sneaky_snitch",
    ],
    "history_deep": [
        "epic_breakthrough",
        "capital_game",
        "victory_march",
        "suspense_reveal",
        "hot_news_impact_moderato",
    ],
}

_BGM_THEME_POOLS: dict[str, list[str]] = {
    "dark_psych": [
        "hot_psych_touching_piano",
        "obsidian_ambient_30yo",
        "healing_piano_4000w",
        "lighthouse_piano",
        "dark_choir_808",
    ],
    "financial": [
        "capital_game",
        "hot_news_volatile_tension",
        "hot_news_impact_moderato",
        "red_alert",
        "epic_breakthrough",
    ],
    "terminal": ["cyber_drive", "tech_pulse", "daily_hack", "silicon_storm"],
    "apple": ["future_minimal", "hot_tool_lobby_chill", "neural_flow", "daily_hack"],
    "claude": ["hot_tool_lobby_chill", "future_minimal", "math_beauty", "neural_flow"],
    "dark_yellow": ["cyber_drive", "daily_hack", "tech_pulse", "agent_swarm", "silicon_storm"],
}


def _pick_clean_instrumental_bgm(
    *,
    content_track: str | None = None,
    theme: str | None = None,
) -> Path:
    """Pick a clean instrumental track from public/bgm/ (never public/douyin_bgm/, never vocal_*)."""
    track_key = str(content_track or "").strip().lower()
    theme_key = str(theme or "").strip().lower()

    # 优先按赛道选纯音乐池，其次按视觉主题（dark_psych / financial 等特殊氛围优先匹配主题池）
    preferred_stems: list[str] = []
    if theme_key in ("dark_psych", "financial"):
        preferred_stems.extend(_BGM_THEME_POOLS.get(theme_key, []))
    if track_key in _BGM_TRACK_POOLS:
        preferred_stems.extend(_BGM_TRACK_POOLS[track_key])
    if theme_key in _BGM_THEME_POOLS:
        preferred_stems.extend(_BGM_THEME_POOLS[theme_key])

    # 去重并解析本地已有文件
    candidates: list[Path] = []
    seen: set[str] = set()
    for stem in preferred_stems:
        if stem in seen:
            continue
        seen.add(stem)
        for ext in (".mp3", ".wav", ".m4a"):
            p = BGM_DIR / f"{stem}{ext}"
            if p.exists() and p.stat().st_size > 0:
                candidates.append(p)
                break

    if not candidates and preferred_stems:
        built = bgm_library.ensure_track(preferred_stems[0])
        if built is not None:
            candidates.append(built)

    if candidates:
        return random.choice(candidates)

    # 兜底：从 public/bgm/ 全部纯音乐中选取（排除 vocal_* 人声演唱曲，避免与口播冲突）
    all_tracks = sorted(
        p
        for p in (list(BGM_DIR.glob("*.mp3")) + list(BGM_DIR.glob("*.wav")))
        if not p.name.lower().startswith("vocal_")
    )
    if not all_tracks:
        bgm_library.build_library()
        all_tracks = sorted(
            p
            for p in (list(BGM_DIR.glob("*.mp3")) + list(BGM_DIR.glob("*.wav")))
            if not p.name.lower().startswith("vocal_")
        )
    return random.choice(all_tracks)


def resolve_bgm_file(
    bgm_name: str | None,
    *,
    content_track: str | None = None,
    theme: str | None = None,
) -> str:
    """Resolve BGM strictly from clean instrumental library public/bgm/ (public/douyin_bgm/ is disabled)."""
    BGM_DIR.mkdir(parents=True, exist_ok=True)

    # 1. 指定具体曲目：支持显式指定的 douyin_bgm/ 或 douyin:<编号> 曲目，以及 public/bgm/ 内置曲库
    if bgm_name is not None and bgm_name.strip().lower() not in ("", "random", "auto"):
        name = bgm_name.strip()
        if is_douyin_bgm_spec(name):
            rel, _meta = resolve_douyin_bgm(name)
            if rel and (PUBLIC_DIR / rel).is_file():
                print(f"  🎵 已选用显式指定的抖音曲库 BGM: {Path(rel).name}")
                return rel
            chosen = _pick_clean_instrumental_bgm(content_track=content_track, theme=theme)
            print(
                f"  ⚠️ 未找到指定抖音曲库 BGM「{name}」，已自动回退至本地纯音乐曲库: {chosen.name}"
            )
            return f"bgm/{chosen.name}"
        if name.startswith("bgm/"):
            name = name[4:]
        for cand in (BGM_DIR / name, BGM_DIR / f"{name}.mp3", BGM_DIR / f"{name}.m4a", BGM_DIR / f"{name}.wav"):
            if cand.exists() and cand.stat().st_size > 0:
                print(f"  🎵 已选用本地纯音乐 BGM: {cand.name}")
                return f"bgm/{cand.name}"
        stem = Path(name).stem
        built = bgm_library.ensure_track(stem)
        if built is not None:
            print(f"  🎵 已按需生成本地纯音乐 BGM: {built.name}")
            return f"bgm/{built.name}"

    # 2. 默认/自动/随机模式（或指定曲目未命中时）：从 public/bgm/ 纯音乐曲库按赛道/主题智能匹配
    chosen = _pick_clean_instrumental_bgm(content_track=content_track, theme=theme)
    if bgm_name is None or bgm_name.strip().lower() in ("", "random", "auto"):
        print(f"  🎵 已从本地纯音乐曲库智能匹配 BGM: {chosen.name}")
    else:
        print(f"  ⚠️ 未找到指定 BGM「{bgm_name}」，已自动回退至本地纯音乐曲库: {chosen.name}")
    return f"bgm/{chosen.name}"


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
    """Proportional word timings with punctuation pause weighting (used for VoiceStudio / offline TTS)."""
    parts = re.findall(r"[A-Za-z0-9.%+-]+|[\u4e00-\u9fa5]{1,2}|[，,、；;：:。！？!?…—]", text)
    if not parts:
        return [{"text": text, "startMs": 0, "endMs": int(duration_sec * 1000)}]

    # 计算字词与标点停顿的相对权重：逗号/顿号约 0.65 字时长，句号/叹号/问号约 1.15 字时长
    weighted: list[tuple[str | None, float]] = []
    for p in parts:
        if p in "，,、；;：:":
            weighted.append((None, 0.65))
        elif p in "。！？!?…—":
            weighted.append((None, 1.15))
        else:
            w = float(len(p)) if re.search(r"[\u4e00-\u9fa5]", p) else max(0.8, len(p) * 0.55)
            weighted.append((p, w))

    total_weight = sum(w for _, w in weighted)
    if total_weight <= 0:
        return [{"text": text, "startMs": 0, "endMs": int(duration_sec * 1000)}]

    eff_ms = max(400.0, (duration_sec - 0.12) * 1000.0)
    cur = 0.0
    out: list[dict] = []
    for tok, w in weighted:
        span = eff_ms * (w / total_weight)
        if tok is not None:
            start_ms = int(round(cur))
            end_ms = int(round(cur + max(50.0, span)))
            out.append({"text": tok, "startMs": start_ms, "endMs": end_ms})
        cur += span
    return out or [{"text": text, "startMs": 0, "endMs": int(duration_sec * 1000)}]


def load_voicestudio_config() -> dict[str, str]:
    """Load local VoiceStudio (OpenAI-compatible /v1/audio/speech) settings from config/y2d/settings.json + env."""
    cfg: dict = {}
    settings_path = ROOT_DIR / "config" / "y2d" / "settings.json"
    if settings_path.is_file():
        try:
            cfg = json.loads(settings_path.read_text(encoding="utf-8")).get("voicestudio", {})
        except Exception:
            cfg = {}
    return {
        "base_url": os.environ.get("VOICESTUDIO_BASE_URL") or str(cfg.get("base_url") or "http://localhost:3900/v1"),
        "default_model": os.environ.get("VOICESTUDIO_MODEL") or str(cfg.get("default_model") or "omnivoice"),
        "default_voice": os.environ.get("VOICESTUDIO_VOICE") or str(cfg.get("default_voice") or "40f46a34"),
    }


def _parse_atempo(rate: str) -> float:
    """Convert Edge-TTS rate string (e.g. '+18%', '-5%', '1.15x', '0%') into an ffmpeg atempo factor."""
    s = str(rate or "").strip().lower()
    if not s:
        return 1.0
    m_pct = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)%", s)
    if m_pct:
        return max(0.5, min(2.0, 1.0 + float(m_pct.group(1)) / 100.0))
    m_mul = re.fullmatch(r"(\d+(?:\.\d+)?)x", s)
    if m_mul:
        return max(0.5, min(2.0, float(m_mul.group(1))))
    return 1.0


def _voicestudio_tts_sync(
    tts_text: str,
    vs_voice: str,
    rate: str,
    base_url: str,
    model: str,
    public_ep_dir: Path,
    scene_id: str,
    mp3_path: Path,
) -> None:
    """Synthesize speech via local VoiceStudio OpenAI-compatible API and transcode to MP3."""
    url = f"{base_url.rstrip('/')}/audio/speech"
    payload = json.dumps(
        {
            "model": model,
            "voice": vs_voice,
            "input": tts_text,
            "response_format": "wav",
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    wav_path = public_ep_dir / f"{scene_id}.vs.wav"
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            wav_path.write_bytes(resp.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"VoiceStudio 配音接口报错 ({e.code}): {detail}") from e
    except Exception as e:
        raise RuntimeError(
            f"无法连接本地 VoiceStudio ({base_url}): {e}\n"
            f"请先启动本地 VoiceStudio 服务（或检查 VOICESTUDIO_BASE_URL 配置）后再重试。"
        ) from e

    try:
        tempo = _parse_atempo(rate)
        cmd = ["ffmpeg", "-y", "-i", str(wav_path)]
        if abs(tempo - 1.0) >= 0.02:
            cmd.extend(["-af", f"atempo={tempo:.3f}"])
        cmd.extend(["-c:a", "libmp3lame", "-q:a", "2", str(mp3_path)])
        subprocess.run(cmd, cwd=str(ROOT_DIR), capture_output=True, check=True)
    finally:
        if wav_path.exists():
            wav_path.unlink(missing_ok=True)


def _offline_say_tts_sync(tts_text: str, public_ep_dir: Path, scene_id: str, mp3_path: Path) -> None:
    """Offline macOS `say` + ffmpeg MP3 fallback when Edge-TTS fails."""
    aiff_path = public_ep_dir / f"{scene_id}.aiff"
    subprocess.run(
        ["say", "-v", "Tingting", "-r", "225", "-o", str(aiff_path), tts_text],
        cwd=str(ROOT_DIR),
        check=True,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(aiff_path), "-c:a", "libmp3lame", "-q:a", "2", str(mp3_path)],
        cwd=str(ROOT_DIR),
        check=True,
    )
    if aiff_path.exists():
        aiff_path.unlink()


def synthesize_episode_assets(
    script_path: Path,
    force_tts: bool = False,
    bgm_override: str | None = None,
    theme_override: str | None = None,
    voice_override: str | None = None,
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
    voice = (voice_override or episode.get("voice") or "zh-CN-YunxiNeural").strip()
    rate = episode.get("rate", "+18%")

    vs_cfg = load_voicestudio_config()
    use_voicestudio = (
        voice.lower().startswith("voicestudio:")
        or str(episode.get("ttsEngine") or "").strip().lower() == "voicestudio"
    )
    vs_base_url = str(episode.get("ttsBaseUrl") or vs_cfg["base_url"])
    vs_model = str(episode.get("ttsModel") or vs_cfg["default_model"])
    if use_voicestudio:
        raw_vs_voice = voice.split(":", 1)[1].strip() if ":" in voice else voice
        vs_voice = vs_cfg["default_voice"] if (not raw_vs_voice or raw_vs_voice.lower() == "default") else raw_vs_voice
        effective_voice_key = f"voicestudio:{vs_voice}"
    else:
        vs_voice = ""
        effective_voice_key = voice

    public_ep_dir = PUBLIC_DIR / "episodes" / slug
    public_ep_dir.mkdir(parents=True, exist_ok=True)

    sfx_dir = PUBLIC_DIR / "sfx"
    audio_synth.ensure_sfx(sfx_dir)
    episode["sfx"] = {
        "whoosh": "sfx/whoosh.wav",
        "swoosh": "sfx/swoosh.wav",
        "hit": "sfx/hit.wav",
        "subdrop": "sfx/subdrop.wav",
        "pop": "sfx/pop.wav",
        "tick": "sfx/tick.wav",
        "ding": "sfx/ding.wav",
        "chime": "sfx/chime.wav",
        "riser": "sfx/riser.wav",
        "cannon": "sfx/cannon.wav",
        "explosion": "sfx/explosion.wav",
        "drum": "sfx/drum.wav",
        "sword": "sfx/sword.wav",
    }

    scenes = episode.get("scenes", [])
    all_silent = bool(scenes) and all(not str(s.get("narration") or "").strip() for s in scenes)
    if all_silent:
        print(f"\n🔇 [Step 1/4] 正在为纯视觉剧集《{episode.get('title')}》构建无口播时间轴...")
    else:
        engine_banner = (
            f"本地 VoiceStudio ({vs_model} / voice={vs_voice} / rate={rate})"
            if use_voicestudio
            else f"Edge-TTS ({voice} / rate={rate})"
        )
        print(f"\n🎙️ [Step 1/4] 正在为剧集《{episode.get('title')}》合成配音 [{engine_banner}]...")

    ep_tts_overrides = episode.get("ttsOverrides") if isinstance(episode.get("ttsOverrides"), dict) else {}

    # Prepare per-scene metadata & cache check before concurrent synthesis
    scene_jobs: list[dict] = []
    for idx, scene in enumerate(scenes):
        scene_id = scene.get("id") or f"scene-{idx + 1}"
        scene["id"] = scene_id
        narration = str(scene.get("narration") or "").strip()
        is_silent = not narration
        scene_overrides = dict(ep_tts_overrides)
        if isinstance(scene.get("ttsOverrides"), dict):
            scene_overrides.update(scene["ttsOverrides"])
        tts_text, applied_polyphones, tts_spans = (
            ("", [], []) if is_silent else _build_tts_text_and_spans(narration, scene_overrides)
        )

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

        cached_words: list[dict] | None = None
        if is_silent:
            need_synth = False
        else:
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
                    or cached.get("voice", "zh-CN-YunxiNeural") != effective_voice_key
                ):
                    need_synth = True
                else:
                    cached_words = cached["words"]

        scene_jobs.append(
            {
                "idx": idx,
                "scene": scene,
                "scene_id": scene_id,
                "narration": narration,
                "is_silent": is_silent,
                "scene_overrides": scene_overrides,
                "tts_text": tts_text,
                "applied_polyphones": applied_polyphones,
                "tts_spans": tts_spans,
                "mp3_path": mp3_path,
                "words_path": words_path,
                "need_synth": need_synth,
                "cached_words": cached_words,
            }
        )

    async def _run_concurrent_tts() -> list[tuple[list[dict], float, list[str]]]:
        # VoiceStudio 本地推理串行保护显存/内存，Edge-TTS 并发 3 路加速
        sem = asyncio.Semaphore(1 if use_voicestudio else 3)

        async def _process_job(job: dict) -> tuple[list[dict], float, list[str]]:
            logs: list[str] = []
            scene_id = job["scene_id"]
            if job["is_silent"]:
                duration_sec = float(job["scene"].get("durationSec") or 5.0)
                logs.append(f"  ⚡ [{scene_id}] 无口播纯视觉分镜 (时长: {duration_sec:.2f}s)")
                return [], duration_sec, logs

            mp3_path = job["mp3_path"]
            words_path = job["words_path"]
            narration = job["narration"]
            tts_text = job["tts_text"]

            if job["need_synth"]:
                if job["applied_polyphones"]:
                    pairs_str = " / ".join(f"{src}→{dst}" for src, dst in job["applied_polyphones"])
                    logs.append(f"  🔤 [{scene_id}] 多音字纠音: {pairs_str}（字幕自动还原原字）")
                words = []
                if use_voicestudio:
                    engine_used = f"voicestudio:{vs_model}"
                    async with sem:
                        await asyncio.to_thread(
                            _voicestudio_tts_sync,
                            tts_text,
                            vs_voice,
                            rate,
                            vs_base_url,
                            vs_model,
                            public_ep_dir,
                            scene_id,
                            mp3_path,
                        )
                else:
                    engine_used = "edge-tts"
                    last_err: Exception | None = None
                    async with sem:
                        for attempt in range(1, 4):
                            try:
                                words = await tts_with_word_boundaries(tts_text, voice, rate, mp3_path)
                                if mp3_path.exists() and mp3_path.stat().st_size > 0:
                                    last_err = None
                                    break
                            except Exception as e:
                                last_err = e
                                if attempt < 3:
                                    await asyncio.sleep(0.8 * attempt)
                        if last_err is not None:
                            engine_used = "offline_say"
                            logs.append(f"  ⚠️ edge-tts 在线合成重试 3 次均异常 ({last_err})，切换至 macOS 本机离线语音引擎...")
                            await asyncio.to_thread(_offline_say_tts_sync, tts_text, public_ep_dir, scene_id, mp3_path)
                            words = []

                audio_sec = await asyncio.to_thread(probe_duration, mp3_path)
                if not words:
                    words = fallback_words_from_text(narration, audio_sec)
                else:
                    words = restore_display_words(
                        words,
                        narration,
                        tts_text,
                        spans=job["tts_spans"],
                        overrides=job["scene_overrides"],
                    )
                words_path.write_text(
                    json.dumps(
                        {
                            "narration": narration,
                            "ttsText": tts_text,
                            "voice": effective_voice_key,
                            "rate": rate,
                            "engine": engine_used,
                            "words": words,
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
            else:
                words = job["cached_words"] or []
                logs.append(f"  ⚡ [{scene_id}] 复用已缓存逐词配音 ({len(words)} words)")
                audio_sec = await asyncio.to_thread(probe_duration, mp3_path)

            return words, audio_sec, logs

        return await asyncio.gather(*(_process_job(job) for job in scene_jobs))

    results = asyncio.run(_run_concurrent_tts())

    total_frames = 0
    for job, (words, audio_sec, logs) in zip(scene_jobs, results):
        for line in logs:
            print(line)
        idx = job["idx"]
        scene = job["scene"]
        scene_id = job["scene_id"]
        mp3_path = job["mp3_path"]

        pre_pause_frames = max(0, int(scene.get("prePauseFrames") or 0))
        if job["is_silent"]:
            # 无口播纯视觉分镜：tail_pad 为 0，确保 15.0s Drop 等卡点帧级精准
            scene_sec = audio_sec + (pre_pause_frames / fps)
            scene_frames = max(30, int(math.ceil(scene_sec * fps)))
            scene.pop("audioFile", None)
            scene["durationInSeconds"] = round(scene_sec, 3)
            scene["durationInFrames"] = scene_frames
            scene["startFrame"] = total_frames
            scene["words"] = []

            total_frames += scene_frames
            print(f"  ✓ [{scene_id}] 无口播纯视觉 | 时长: {audio_sec:.2f}s | 帧数: {scene_frames}f")
        else:
            # 紧缩分镜尾音留白：首镜 0.18s 快速切入正片，中段 0.22s 保持高密度节奏，带总结卡的片尾多留 0.65s 方便截图收藏
            has_summary_card = bool((scene.get("visual") or {}).get("summaryCard"))
            tail_pad = 0.18 if idx == 0 else ((0.65 if has_summary_card else 0.12) if scene.get("type") == "outro" else 0.22)
            scene_sec = audio_sec + tail_pad + (pre_pause_frames / fps)
            scene_frames = max(45, int(math.ceil(scene_sec * fps)))

            scene["audioFile"] = f"episodes/{slug}/{mp3_path.name}"
            scene["durationInSeconds"] = round(scene_sec, 3)
            scene["durationInFrames"] = scene_frames
            scene["startFrame"] = total_frames
            scene["words"] = words

            total_frames += scene_frames
            print(f"  ✓ [{scene_id}] 时长: {audio_sec:.2f}s | 词数: {len(words)} | 帧数: {scene_frames}f")

    resolved_theme = resolve_theme(theme_override, episode)
    episode["theme"] = resolved_theme
    bgm_choice = bgm_override or episode.get("bgm") or "auto"
    bgm_rel = resolve_bgm_file(bgm_choice, content_track=episode.get("contentTrack"), theme=resolved_theme)
    print(f"\n🎨 [Step 2/4] 视觉主题风格: [{resolved_theme}] | 挂载音乐库: {bgm_rel} (音量: {episode.get('bgmVolume', 0.26)})")
    episode["bgmFile"] = bgm_rel
    episode.setdefault("bgmVolume", 0.26)
    episode["totalDurationInFrames"] = total_frames

    # BGM 真实音频节拍网格分析与分镜卡点对齐（默认开启，可通过 script.json beatSync: false 关闭）
    from .beat_sync import apply_beat_sync_to_episode
    episode = apply_beat_sync_to_episode(episode, bgm_rel, fps=fps)
    total_frames = int(episode.get("totalDurationInFrames") or total_frames)
    beat_grid = episode.get("beatGrid") or {}
    snapped = beat_grid.get("snappedTransitions") or []
    if beat_grid.get("enabled") and snapped:
        mode_lbl = "真实起音分析" if beat_grid.get("analyzed") else "BPM网格"
        trim_lbl = f"，裁切前导静音 {beat_grid.get('bgmStartSec')}s" if beat_grid.get("bgmStartSec", 0) > 0 else ""
        print(
            f"  🥁 [Beat-Sync/{mode_lbl}] 已对齐 {len(snapped)} 处分镜切点至 {beat_grid.get('bpm')} BPM 节拍"
            f"（每拍 {beat_grid.get('beatIntervalFrames')}f，相位偏移 {beat_grid.get('beatOffsetFrames', 0)}f{trim_lbl}）"
        )

    timeline_path = script_path.parent / "timeline.json"
    with open(timeline_path, "w", encoding="utf-8") as f:
        json.dump(episode, f, ensure_ascii=False, indent=2)

    print(
        f"  ✓ 已生成逐词时间轴配置: {timeline_path} (总帧数: {total_frames}, 总时长: {total_frames / fps:.2f}s)"
    )
    return episode, timeline_path


def _has_audible_audio(video_path: Path) -> bool:
    """Probe whether video_path has an audio stream whose max_volume >= -85 dB."""
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "csv=p=0",
            str(video_path),
        ],
        capture_output=True,
        text=True,
    )
    if probe.returncode != 0 or not probe.stdout.strip():
        return False

    vd = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-v",
            "info",
            "-i",
            str(video_path),
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    )
    m = re.search(r"max_volume:\s*(-inf|[+-]?\d+(?:\.\d+)?)\s*dB", vd.stderr)
    if not m:
        return False
    val = m.group(1).strip().lower()
    if val == "-inf":
        return False
    return float(val) >= -85.0


def mix_bgm_and_master(
    src_video: Path,
    bgm_abs: Path | None,
    out_video: Path,
    bgm_vol: float = 0.26,
    bgm_start_sec: float = 0.0,
    bgm_rms_db: float | None = None,
) -> None:
    """FFmpeg 母带处理：前导静音裁切 + 抖音曲库响度均衡补偿 + 人声侧链闪避混音 + -16 LUFS 母带。"""
    if bgm_abs is not None and bgm_abs.exists():
        start_trim = f"atrim=start={bgm_start_sec:.3f},asetpts=PTS-STARTPTS," if bgm_start_sec > 0.02 else ""
        # 针对抖音曲库不同曲目响度差异大(-3dB~-24dB)的问题，自动对齐到 -13.5 dBFS 基准再乘以 bgm_vol
        gain_mul = 1.0
        if isinstance(bgm_rms_db, (int, float)):
            delta_db = max(-9.0, min(8.0, -13.5 - float(bgm_rms_db)))
            gain_mul = 10.0 ** (delta_db / 20.0)
        eff_vol = round(max(0.05, min(0.95, float(bgm_vol) * gain_mul)), 4)

        if not _has_audible_audio(src_video):
            video_dur = probe_duration(src_video)
            fade_st = max(0.0, video_dur - 1.2)
            fc = (
                f"[1:a]{start_trim}aloop=loop=-1:size=2e+09,atrim=0:{video_dur:.3f},"
                f"afade=t=in:st=0:d=0.06,afade=t=out:st={fade_st:.3f}:d=1.2,"
                f"loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
            )
            cmd = [
                "ffmpeg", "-y", "-i", str(src_video), "-i", str(bgm_abs),
                "-filter_complex", fc, "-map", "0:v:0", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out_video),
            ]
        else:
            video_dur = probe_duration(src_video)
            fade_st = max(0.0, video_dur - 1.0)
            fc = (
                f"[0:a]highpass=f=75,equalizer=f=3200:t=q:w=1.2:g=1.8,asplit=2[vo_main][vo_sc];"
                f"[1:a]{start_trim}aloop=loop=-1:size=2e+09,atrim=0:{video_dur:.3f},volume={eff_vol},"
                f"afade=t=in:st=0:d=0.06,afade=t=out:st={fade_st:.3f}:d=1.0[bgm_loop];"
                f"[bgm_loop][vo_sc]sidechaincompress=threshold=0.02:ratio=4.8:attack=10:release=180[bgm_duck];"
                f"[vo_main][bgm_duck]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
                f"loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
            )
            cmd = [
                "ffmpeg", "-y", "-i", str(src_video), "-i", str(bgm_abs),
                "-filter_complex", fc, "-map", "0:v:0", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_video),
            ]
    else:
        cmd = [
            "ffmpeg", "-y", "-i", str(src_video), "-c:v", "copy",
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", str(out_video),
        ]
    print(f"▶ Running: {' '.join(cmd)}")
    subprocess.run(cmd, cwd=str(ROOT_DIR), check=True)

