#!/usr/bin/env python3
"""
Step 2.5: 对接本地 VoiceStudio (voicestudio-zh) OpenAI 兼容接口进行中文多角色配音，
自动拼接完整中文音轨，并将精确的句级时间轴回写至分镜 JSON。

配置读取自 config/settings.json（支持环境变量 VOICESTUDIO_BASE_URL / VOICESTUDIO_VOICE 覆盖）。

用法:
  python3 src/tts_voicestudio.py health
  python3 src/tts_voicestudio.py voices
  python3 src/tts_voicestudio.py synth --script scripts_json/ep01.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from common.config import INPUT_DIR, ROOT_DIR, get_voicestudio_config
from common.media import FFMPEG_BIN, get_audio_duration, make_silence_wav, normalize_wav

_VS_CFG = get_voicestudio_config()
DEFAULT_BASE_URL = _VS_CFG["base_url"]
DEFAULT_MODEL = _VS_CFG["default_model"]
DEFAULT_VOICE = _VS_CFG["default_voice"]
VOICESTUDIO_REPO = _VS_CFG["repo_hint"]


def check_health(base_url: str) -> bool:
    root_url = base_url.rstrip("/")
    if root_url.endswith("/v1"):
        root_url = root_url[:-3]
    health_url = f"{root_url}/health"
    try:
        with urllib.request.urlopen(health_url, timeout=5) as resp:
            return resp.status == 200
    except Exception:
        return False


def ensure_backend_running(base_url: str) -> None:
    if not check_health(base_url):
        hint = f'\n  cd "{VOICESTUDIO_REPO}" && uv run python backend/main.py' if VOICESTUDIO_REPO else ""
        raise RuntimeError(
            f"未检测到运行中的 VoiceStudio 本地后端 ({base_url})。\n"
            f"请先启动 VoiceStudio 桌面端或本地后端服务后再重试（可通过环境变量 VOICESTUDIO_BASE_URL 指定地址）。{hint}"
        )


def list_voices(base_url: str) -> None:
    ensure_backend_running(base_url)
    url = f"{base_url.rstrip('/')}/audio/voices"
    with urllib.request.urlopen(url, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    print(json.dumps(data, ensure_ascii=False, indent=2))


def synthesize_line(base_url: str, model: str, voice: str, text: str, out_wav: Path) -> None:
    url = f"{base_url.rstrip('/')}/audio/speech"
    payload = json.dumps(
        {
            "model": model,
            "voice": voice,
            "input": text,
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
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            out_wav.write_bytes(resp.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"VoiceStudio 配音接口报错 ({e.code}): {detail}") from e


def synth_storyboard(script_path: Path, base_url_override: str | None = None) -> None:
    data = json.loads(script_path.read_text(encoding="utf-8"))
    tts_cfg = data.get("tts", {})
    base_url = base_url_override or tts_cfg.get("base_url", DEFAULT_BASE_URL)
    model = tts_cfg.get("model", DEFAULT_MODEL)
    gap_sec = float(tts_cfg.get("gap_seconds", 0.15))

    ensure_backend_running(base_url)

    ep_id = data["episode_id"]
    characters = data.get("characters", {})
    segments = data.get("segments", [])
    if not segments:
        raise ValueError("分镜 JSON 中没有 segments 台词数据。")

    clip_dir = INPUT_DIR / f"{ep_id}_tts"
    clip_dir.mkdir(parents=True, exist_ok=True)

    silence_wav = clip_dir / "_gap.wav"
    if gap_sec > 0:
        make_silence_wav(silence_wav, gap_sec)

    concat_list_path = clip_dir / "concat.txt"
    concat_entries: list[str] = []
    cursor = 0.0

    for idx, seg in enumerate(segments):
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        speaker = seg.get("speaker", "main")
        voice = characters.get(speaker, {}).get("voice", DEFAULT_VOICE)

        raw_wav = clip_dir / f"seg_{idx:03d}_raw.wav"
        norm_wav = clip_dir / f"seg_{idx:03d}.wav"
        print(f"[{idx + 1}/{len(segments)}] 配音 ({speaker} / voice={voice}): {text}")
        synthesize_line(base_url, model, voice, text, raw_wav)
        normalize_wav(raw_wav, norm_wav)

        dur = get_audio_duration(norm_wav)
        seg["start"] = round(cursor, 2)
        seg["end"] = round(cursor + dur, 2)
        cursor += dur

        concat_entries.append(f"file '{norm_wav.resolve()}'")
        if gap_sec > 0 and idx < len(segments) - 1:
            concat_entries.append(f"file '{silence_wav.resolve()}'")
            cursor += gap_sec

    concat_list_path.write_text("\n".join(concat_entries) + "\n", encoding="utf-8")
    final_wav = INPUT_DIR / f"{ep_id}_zh.wav"
    cmd = [
        FFMPEG_BIN,
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_list_path),
        "-acodec",
        "pcm_s16le",
        "-ar",
        "44100",
        "-ac",
        "2",
        str(final_wav),
    ]
    subprocess.run(cmd, capture_output=True, check=True)

    data.setdefault("source", {})["audio_path"] = str(final_wav.relative_to(ROOT_DIR))
    script_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[OK] 中文配音总轨已生成: {final_wav} (总时长 {cursor:.2f}s)")
    print(f"[OK] 已自动回写句级时间轴至: {script_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="VoiceStudio (voicestudio-zh) 中文配音集成工具")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help=f"VoiceStudio API 地址，默认 {DEFAULT_BASE_URL}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("health", help="检查本地 VoiceStudio 后端是否运行")
    sub.add_parser("voices", help="列出 VoiceStudio 中所有可用的克隆/内置音色")

    p_synth = sub.add_parser("synth", help="按分镜 JSON 逐句生成中文配音并自动对齐时间轴")
    p_synth.add_argument("--script", required=True, type=Path, help="分镜 JSON 文件路径")

    args = parser.parse_args()
    if args.cmd == "health":
        if check_health(args.base_url):
            print(f"[OK] VoiceStudio 后端运行正常: {args.base_url}")
        else:
            print(f"[OFFLINE] 未检测到 VoiceStudio 后端 ({args.base_url})")
    elif args.cmd == "voices":
        list_voices(args.base_url)
    elif args.cmd == "synth":
        synth_storyboard(args.script, base_url_override=args.base_url)


if __name__ == "__main__":
    main()
