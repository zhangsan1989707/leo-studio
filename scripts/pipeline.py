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
    """Resolve reusable BGM from public/bgm/ (auto-build library if missing or incomplete)."""
    if not BGM_DIR.exists() or len(list(BGM_DIR.glob("*.mp3"))) < len(bgm_library.TRACKS):
        bgm_library.build_library()

    all_tracks = sorted(list(BGM_DIR.glob("*.mp3")) + list(BGM_DIR.glob("*.wav")))
    if not all_tracks:
        bgm_library.build_library(force=True)
        all_tracks = sorted(list(BGM_DIR.glob("*.mp3")) + list(BGM_DIR.glob("*.wav")))

    if bgm_name is None or bgm_name.strip().lower() in ("", "random", "auto"):
        chosen = random.choice(all_tracks)
        print(f"  🎲 已随机抽取背景音乐: {chosen.name}")
        return f"bgm/{chosen.name}"

    name = bgm_name.strip()
    # Allow passing "bgm/foo.mp3", "foo.mp3", or "foo"
    if name.startswith("bgm/"):
        name = name[4:]
    candidates = [BGM_DIR / name, BGM_DIR / f"{name}.mp3", BGM_DIR / f"{name}.wav"]
    for cand in candidates:
        if cand.exists():
            return f"bgm/{cand.name}"

    fallback = random.choice(all_tracks)
    print(f"  ⚠️ 未找到指定 BGM「{bgm_name}」，自动随机回退至 {fallback.name}")
    return f"bgm/{fallback.name}"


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


def synthesize_episode_assets(
    script_path: Path, force_tts: bool = False, bgm_override: str | None = None
) -> tuple[dict, Path]:
    with open(script_path, "r", encoding="utf-8") as f:
        episode = json.load(f)

    slug = episode.get("slug") or script_path.parent.name
    episode["slug"] = slug
    fps = int(episode.get("fps", 30))
    voice = episode.get("voice", "zh-CN-YunxiNeural")
    rate = episode.get("rate", "+18%")

    public_ep_dir = PUBLIC_DIR / "episodes" / slug
    public_ep_dir.mkdir(parents=True, exist_ok=True)

    # Ensure procedural sound effects (whoosh, hit, pop, ding)
    sfx_dir = PUBLIC_DIR / "sfx"
    audio_synth.ensure_sfx(sfx_dir)
    episode["sfx"] = {
        "whoosh": "sfx/whoosh.wav",
        "hit": "sfx/hit.wav",
        "pop": "sfx/pop.wav",
        "ding": "sfx/ding.wav",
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
            if cached.get("narration") != narration or cached.get("rate") != rate:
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
                    {"narration": narration, "rate": rate, "words": words},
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

    bgm_choice = bgm_override or episode.get("bgm") or "random"
    bgm_rel = resolve_bgm_file(bgm_choice)
    print(f"\n🎵 [Step 2/4] 已挂载可复用免版权音乐库曲目: {bgm_rel} (音量: {episode.get('bgmVolume', 0.26)})")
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


def render_video_and_cover(episode: dict) -> Path:
    slug = episode["slug"]
    ep_out_dir = OUT_DIR / slug
    ep_out_dir.mkdir(parents=True, exist_ok=True)

    props_file = ep_out_dir / "input_props.json"
    with open(props_file, "w", encoding="utf-8") as f:
        json.dump({"episode": episode}, f, ensure_ascii=False, indent=2)

    raw_video_path = ep_out_dir / f"{slug}_raw.mp4"
    final_video_path = ep_out_dir / f"{slug}_final.mp4"
    cover_path = ep_out_dir / f"{slug}_cover.jpeg"

    browser_exec = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    browser_args = (
        [f"--browser-executable={browser_exec}"] if Path(browser_exec).exists() else []
    )

    print(f"\n🖼️ [Step 3/4] 正在渲染抖音黑底黄字高点击率 9:16 封面图...")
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

    print(f"\n🎬 [Step 3.5/4] 正在通过 Remotion 渲染 9:16 竖屏高清动画视频 (1080x1920)...")
    run_cmd(
        [
            "npx",
            "remotion",
            "render",
            "src/index.ts",
            "KepuVideo",
            str(raw_video_path),
            f"--props={props_file}",
            "--codec=h264",
            "--crf=18",
            *browser_args,
        ]
    )

    print(f"\n🎚️ [Step 4/4] 正在使用 FFmpeg 进行响度标准化 (Loudnorm -16 LUFS) 与成片封装...")
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(raw_video_path),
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
            str(final_video_path),
        ]
    )

    if raw_video_path.exists():
        raw_video_path.unlink()

    douyin_txt = ep_out_dir / "douyin_publish_info.txt"
    checklist = []
    for s in episode.get("scenes", []):
        for item in s.get("visual", {}).get("checklist", []):
            checklist.append(item.get("text", ""))

    copy_text = f"""【抖音发布标题】
{episode.get('title')} {episode.get('topic', '')}

【推荐抖音话题标签】
#AI风向标 #硬核科普 #AI #人工智能 #{slug.replace('-', '')} #科技前沿 #涨知识

【视频简介 / 置顶评论引导】
{episode.get('topic', episode.get('title'))}
核心要点：
{chr(10).join('• ' + t for t in checklist) if checklist else '• 60秒看懂底层科技真相'}
👇 评论区聊聊你的看法！
"""
    douyin_txt.write_text(copy_text, encoding="utf-8")

    print("\n" + "=" * 65)
    print("🎉 v2 成片制作完成！")
    print(f"📹 9:16 竖屏成片: {final_video_path}")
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

    prompt = f"""你是一位百万粉抖音硬核科技科普短视频编导（账号名：AI风向标）。
请围绕主题：「{topic}」，编写一期 45~65 秒的 9:16 竖屏科普视频分镜脚本 JSON（v2 黑底黄字爆款规范）。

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
    2-second FFmpeg audio remix: blend a reusable public/bgm/ track under an existing MP4
    with voice-aware sidechain ducking and loudnorm mastering, without re-rendering video frames.
    """
    bgm_rel = resolve_bgm_file(bgm_name)
    bgm_abs = PUBLIC_DIR / bgm_rel
    out_path = video_path.with_name(f"{video_path.stem}_bgm.mp4")

    # Sidechain ducking: when narrator speaks, BGM gently ducks so voice stays crystal clear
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
            str(video_path),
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
            str(out_path),
        ]
    )
    out_path.replace(video_path)
    print(f"🎉 已为 {video_path.name} 极速混入背景音乐 [{bgm_rel}]（带人声侧链闪避）！")
    return video_path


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

    topic_p = sub.add_parser("topic", help="输入科普主题，调用 Gemini API 自动生成分镜并渲染成片")
    topic_p.add_argument("topic", type=str, help="科普主题名称")
    topic_p.add_argument("--slug", type=str, default=None, help="英文目录标识")
    topic_p.add_argument(
        "--bgm",
        type=str,
        default=None,
        help="指定 public/bgm/ 下的曲目名，填 random 或省略则随机抽取",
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

    args = parser.parse_args()

    if args.command == "render":
        script_path = Path(args.script).resolve()
        episode, _ = synthesize_episode_assets(
            script_path, force_tts=args.force_tts, bgm_override=args.bgm
        )
        render_video_and_cover(episode)
    elif args.command == "topic":
        slug = args.slug or f"ep-{abs(hash(args.topic)) % 100000}"
        script_path = generate_script_via_gemini(args.topic, slug)
        episode, _ = synthesize_episode_assets(
            script_path, force_tts=True, bgm_override=args.bgm
        )
        render_video_and_cover(episode)
    elif args.command == "swap-bgm":
        swap_bgm_fast(Path(args.video).resolve(), args.bgm, bgm_vol=args.volume)


if __name__ == "__main__":
    main()
