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
    "outro",
)
_NORM_RE = re.compile(r"[\s，。！？、；：,.!?;:“”\"'‘’（）()《》【】\-—…·]")


def _norm_text(s: str) -> str:
    return _NORM_RE.sub("", s).lower()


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
            elif chars > 95:
                warnings.append(f"[{sid}] 配音偏长 ({chars} 字)，单镜可能超过 15 秒")

        visual = sc.get("visual")
        if not isinstance(visual, dict):
            errors.append(f"[{sid}] 缺少 visual 对象")
            continue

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
        elif stype == "stickman" and not (
            isinstance(visual.get("stickman"), dict) and visual["stickman"].get("beats")
        ):
            errors.append(f"[{sid}] stickman 分镜缺少 visual.stickman.beats")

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
            for i, sc in enumerate(visual.get("sfxCues") or []):
                if isinstance(sc, dict) and sc.get("at"):
                    at_pairs.append((f"sfxCues[{i}].at", str(sc["at"])))

            for field, val in at_pairs:
                if _norm_text(val) not in nar_norm:
                    warnings.append(f"[{sid}] {field}={val!r} 未在 narration 中匹配到（将回退默认帧）")

            for kw_field in ("emphasis", "redWords"):
                for kw in visual.get(kw_field) or []:
                    if _norm_text(str(kw)) not in nar_norm:
                        warnings.append(f"[{sid}] {kw_field}={kw!r} 未在 narration 中匹配到（字幕不会高亮）")

    if total_chars > 0:
        est_sec = total_chars / 5.5  # +18% 语速下约 5.5 字/秒
        if est_sec < 30 or est_sec > 240:
            warnings.append(f"全片口播 {total_chars} 字，预估时长 {est_sec:.0f}s（建议 45~240s）")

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

    for idx, scene in enumerate(episode.get("scenes", [])):
        scene_id = scene.get("id") or f"scene-{idx + 1}"
        scene["id"] = scene_id
        narration = scene["narration"].strip()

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
                or cached.get("rate") != rate
                or cached.get("voice", "zh-CN-YunxiNeural") != voice
            ):
                need_synth = True

        if need_synth:
            try:
                words = asyncio.run(
                    tts_with_word_boundaries(narration, voice, rate, mp3_path)
                )
            except Exception as e:
                print(f"  ⚠️ edge-tts 在线合成异常 ({e})，切换至 macOS 本机离线语音引擎...")
                aiff_path = public_ep_dir / f"{scene_id}.aiff"
                run_cmd(["say", "-v", "Tingting", "-r", "225", "-o", str(aiff_path), narration])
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

            words_path.write_text(
                json.dumps(
                    {"narration": narration, "voice": voice, "rate": rate, "words": words},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        else:
            words = json.loads(words_path.read_text(encoding="utf-8"))["words"]
            print(f"  ⚡ [{scene_id}] 复用已缓存逐词配音 ({len(words)} words)")

        audio_sec = probe_duration(mp3_path)
        scene_sec = audio_sec + 0.32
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
    """优先使用 script.json 中的 tags；否则按主题语义自动匹配垂直标签，避免跨垂类污染。"""
    custom_tags = [str(t).lstrip("#").strip() for t in (episode.get("tags") or []) if str(t).strip()]
    if custom_tags:
        return custom_tags

    blob = " ".join(
        [
            str(episode.get("title", "")),
            str(episode.get("topic", "")),
            str(episode.get("accountTag", "")),
        ]
    )
    if any(k in blob for k in ("历史", "战役", "史记", "秦", "汉", "唐", "宋", "明", "清", "二战", "抗美援朝", "古代")):
        return ["历史科普", "中国历史", "古代战役", "硬核历史", "涨知识"]
    if any(k in blob for k in ("AI", "人工智能", "算力", "芯片", "模型", "GPU", "CUDA", "量子")):
        return ["硬核科普", "人工智能", "科技前沿", "涨知识", "底层逻辑"]
    return ["硬核科普", "涨知识", "冷知识", "科普一下", "万物皆可科普"]


def write_douyin_publish_info(episode: dict, ep_out_dir: Path) -> Path:
    """生成同时适配「抖音创作者中心」与「微信视频号」的发布文案、字数校验标题、精准标签与视频章节。"""
    title = str(episode.get("title", "")).strip()
    topic = str(episode.get("topic", title)).strip()
    fps = int(episode.get("fps") or 30)

    # 微信视频号短标题严格限制 6~16 字
    raw_short = str(episode.get("shortTitle") or title).strip()
    wechat_short = _truncate_text(raw_short, 16)

    # 抖音作品标题严格限制 ≤30 字
    douyin_title_a = _truncate_text(f"{title}：{topic.split('：')[-1]}" if "：" in topic else title, 30)
    if len(douyin_title_a) < 16 and topic != title:
        douyin_title_a = _truncate_text(f"{title}｜{topic}", 30)
    douyin_title_b = _truncate_text(f"{title}，翻开正史才看懂真相！", 30)

    tags = _infer_tags(episode)
    douyin_tags_str = " ".join(f"#{t}" for t in tags[:6])
    wechat_tags_str = " ".join(f"#{t}" for t in tags[:5])

    checklist: list[str] = []
    questions: list[str] = []
    chapters: list[str] = []
    for s in episode.get("scenes", []):
        vis = s.get("visual", {})
        for item in vis.get("checklist", []):
            if item.get("text"):
                checklist.append(str(item["text"]))
        if vis.get("question"):
            questions.append(str(vis["question"]))
        if "startFrame" in s:
            sec = int(round(s["startFrame"] / max(1, fps)))
            m, r = divmod(sec, 60)
            label = str(vis.get("title") or vis.get("kicker") or s.get("id", "")).strip()
            if label:
                chapters.append(f"{m:02d}:{r:02d} {label}")

    pin_question = questions[-1] if questions else f"关于「{title}」，你怎么看？"
    bullets = "\n".join(f"• {t}" for t in checklist) if checklist else f"• {topic}"
    chapters_block = "\n".join(chapters) if chapters else "（渲染生成 timeline.json 后自动提取精确时间戳）"

    copy_text = f"""============================================================
一、抖音创作者中心（Douyin）发布配置
============================================================

【1. 作品标题（严格 ≤30 字，直接填第一栏）】
方案A（推荐，{len(douyin_title_a)}字）：{douyin_title_a}
方案B（悬念，{len(douyin_title_b)}字）：{douyin_title_b}

【2. 作品简介 + 话题标签（直接整段复制到「添加作品简介」）】
{topic}

核心看点：
{bullets}

{douyin_tags_str}

【3. 扩展信息 → 视频章节（按时间戳逐条填入，提升中视频搜索与完播）】
{chapters_block}

【4. 发布页避坑勾选】
• 设置封面：上传 out/{episode.get('slug', '')}/{episode.get('slug', '')}_cover.jpeg（居中裁切 3:4 竖封面，不要用系统自动截帧）
• 官方活动：优先勾选知识/科普类活动（如「Vibe知识大赏」等）蹭流量池
• 自主声明：若含 AI 插画或 Veo/Flow 生成镜头，建议勾选「AI辅助生成/内容由AI生成」避免误判限流

============================================================
二、微信视频号（WeChat Channels）发布配置
============================================================

【1. 短标题（严格 6~16 字，直接填「短标题」栏，绝不报错）】
{wechat_short}（共{len(wechat_short)}字）

【2. 视频描述 + #话题（直接整段复制到「视频描述」）】
{title}
{topic}

核心要点：
{bullets}

💬 {pin_question}

{wechat_tags_str}

【3. 发布页避坑勾选】
• 声明原创：务必勾选底部「声明原创」，开启原创标记与广告分成
• 位置：建议清空具体城市（跨地域历史/科普内容不局限同城池）
• 添加到合集：建议新建/归入「硬核历史科普」合集，提升连看率

============================================================
三、双平台通用置顶首评互动话术
============================================================
💬 {pin_question} 评论区聊聊你的看法！
"""
    douyin_txt = ep_out_dir / "douyin_publish_info.txt"
    douyin_txt.write_text(copy_text, encoding="utf-8")
    return douyin_txt


def render_video_and_cover(episode: dict) -> Path:
    slug = episode["slug"]
    ep_out_dir = OUT_DIR / slug
    ep_out_dir.mkdir(parents=True, exist_ok=True)

    # 渲染成片时移除 Remotion 侧 BGM，仅输出人声+SFX 干声视频；
    # BGM 统一在 Step 4 由 FFmpeg 侧链闪避混入，同时保留 _dry.mp4 以支持 2 秒真正无损换 BGM。
    render_episode = {**episode, "bgmFile": None}
    props_file = ep_out_dir / "input_props.json"
    with open(props_file, "w", encoding="utf-8") as f:
        json.dump({"episode": render_episode}, f, ensure_ascii=False, indent=2)

    dry_video_path = ep_out_dir / f"{slug}_dry.mp4"
    final_video_path = ep_out_dir / f"{slug}_final.mp4"
    cover_path = ep_out_dir / f"{slug}_cover.jpeg"

    browser_exec = os.environ.get(
        "REMOTION_BROWSER_EXECUTABLE",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    )
    browser_args = (
        [f"--browser-executable={browser_exec}"] if Path(browser_exec).exists() else []
    )

    print(f"\n🖼️ [Step 3/4] 正在渲染抖音 9:16 封面图 (主题: {episode.get('theme', 'dark_yellow')})...")
    run_cmd(
        [
            "npx",
            "remotion",
            "still",
            "src/index.ts",
            "KepuCover",
            str(cover_path),
            f"--props={props_file}",
            "--image-format=jpeg",
            *browser_args,
        ]
    )

    print(f"\n🎬 [Step 3.5/4] 正在通过 Remotion 渲染 9:16 竖屏高清动画视频（干声轨 1080x1920）...")
    run_cmd(
        [
            "npx",
            "remotion",
            "render",
            "src/index.ts",
            "KepuVideo",
            str(dry_video_path),
            f"--props={props_file}",
            "--codec=h264",
            "--crf=18",
            "--timeout=60000",
            *browser_args,
        ]
    )

    bgm_rel = episode.get("bgmFile")
    bgm_abs = (PUBLIC_DIR / bgm_rel) if bgm_rel else None
    bgm_vol = float(episode.get("bgmVolume", 0.26))

    print(
        f"\n🎚️ [Step 4/4] 正在使用 FFmpeg 进行侧链闪避混音 [{bgm_rel or '无BGM'}] + 响度标准化 (-16 LUFS)..."
    )
    mix_bgm_and_master(dry_video_path, bgm_abs, final_video_path, bgm_vol=bgm_vol)

    douyin_txt = write_douyin_publish_info(episode, ep_out_dir)

    print("\n" + "=" * 65)
    print("🎉 v2 成片制作完成！")
    print(f"📹 9:16 竖屏成片: {final_video_path}")
    print(f"🎙️ 干声母版(换BGM用): {dry_video_path}")
    print(f"🖼️ 9:16 抖音封面: {cover_path}")
    print(f"📝 抖音文案标签: {douyin_txt}")
    print("=" * 65 + "\n")
    return final_video_path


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

    prompt = f"""你是一位百万粉抖音硬核科技科普短视频编导（账号名：AI风向标）。
请围绕主题：「{topic}」，编写一期 45~65 秒的 9:16 竖屏科普视频分镜脚本 JSON。

请根据选题气质从以下 5 套视觉主题中择一填入顶层 `theme` 字段：
{theme_guide}

请从以下 24 首免版权音乐库中择一填入顶层 `bgm` 字段：
{bgm_guide}

严格约束：
1. 6~8 个分镜，使用内置 `type`：hook / versus / flow / bignumber / bars / analogy / code / timeline / quote / media / outro。
2. 黄金前 15 字法则：默认信息流观众未看过封面，`scene-1-hook` 口播前 15 字内必须直接抛出完整核心反常识结论或悬念（可轮换「反常识直甩 / 极端后果前置 / 认知反转 / 痛点直戳」，不要机械重复「你敢信吗」）。
3. 所有 `at` / `titleAt` / `emphasis` / `redWords` 的关键词必须能在对应分镜的 `narration` 中逐字匹配到。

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

        up_to_date = (
            not force
            and not force_tts
            and bgm_override is None
            and theme_override is None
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
        render_video_and_cover(episode)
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


if __name__ == "__main__":
    main()
