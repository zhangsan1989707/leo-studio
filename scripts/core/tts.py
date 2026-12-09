"""Concurrent Edge-TTS word-boundary synthesis, polyphone restoration, and BGM/SFX asset prep."""

import asyncio
import difflib
import json
import math
import random
import re
import subprocess
import sys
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

    print(f"\n🎙️ [Step 1/4] 正在为剧集《{episode.get('title')}》并发合成逐词时间轴配音...")

    ep_tts_overrides = episode.get("ttsOverrides") if isinstance(episode.get("ttsOverrides"), dict) else {}
    scenes = episode.get("scenes", [])

    # Prepare per-scene metadata & cache check before concurrent synthesis
    scene_jobs: list[dict] = []
    for idx, scene in enumerate(scenes):
        scene_id = scene.get("id") or f"scene-{idx + 1}"
        scene["id"] = scene_id
        narration = scene["narration"].strip()
        scene_overrides = dict(ep_tts_overrides)
        if isinstance(scene.get("ttsOverrides"), dict):
            scene_overrides.update(scene["ttsOverrides"])
        tts_text, applied_polyphones, tts_spans = _build_tts_text_and_spans(narration, scene_overrides)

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
        cached_words: list[dict] | None = None
        if not need_synth:
            cached = json.loads(words_path.read_text(encoding="utf-8"))
            if (
                cached.get("narration") != narration
                or cached.get("ttsText", cached.get("narration")) != tts_text
                or cached.get("rate") != rate
                or cached.get("voice", "zh-CN-YunxiNeural") != voice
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
        sem = asyncio.Semaphore(3)

        async def _process_job(job: dict) -> tuple[list[dict], float, list[str]]:
            logs: list[str] = []
            scene_id = job["scene_id"]
            mp3_path = job["mp3_path"]
            words_path = job["words_path"]
            narration = job["narration"]
            tts_text = job["tts_text"]

            if job["need_synth"]:
                if job["applied_polyphones"]:
                    pairs_str = " / ".join(f"{src}→{dst}" for src, dst in job["applied_polyphones"])
                    logs.append(f"  🔤 [{scene_id}] 多音字纠音: {pairs_str}（字幕自动还原原字）")
                engine_used = "edge-tts"
                words = []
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
                            "voice": voice,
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

        # 紧缩分镜尾音留白：首镜 0.18s 快速切入正片，中段 0.22s 保持高密度节奏，片尾 0.12s 干净收束
        tail_pad = 0.18 if idx == 0 else (0.12 if scene.get("type") == "outro" else 0.22)
        scene_sec = audio_sec + tail_pad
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
    """FFmpeg 母带处理：人声侧链闪避混音 + 抖音 -16 LUFS 响度标准化。"""
    if bgm_abs is not None and bgm_abs.exists():
        fc = (
            f"[0:a]asplit=2[vo_main][vo_sc];"
            f"[1:a]aloop=loop=-1:size=2e+09,volume={bgm_vol}[bgm_loop];"
            f"[bgm_loop][vo_sc]sidechaincompress=threshold=0.03:ratio=4:attack=15:release=220[bgm_duck];"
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

