#!/usr/bin/env python3
"""
Step 2: 使用 faster-whisper（优先）或 openai-whisper 对参考视频音频进行转写，
输出精确到句级时间戳的分镜草稿 JSON 到 scripts_json/<ep>.json（支持自动检测原语言，便于后续改写为中文段子并配音）。

用法:
  python3 src/transcribe_whisper.py --ep ep01 --model medium
  python3 src/transcribe_whisper.py --ep ep01 --language zh
"""

import argparse
import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
INPUT_DIR = ROOT_DIR / "input_audio"
SCRIPTS_DIR = ROOT_DIR / "scripts_json"


def transcribe_audio(audio_path: Path, model_name: str = "medium", language: str | None = None) -> list[dict]:
    # 优先使用 faster-whisper，若未安装则回退至 openai-whisper
    try:
        from faster_whisper import WhisperModel

        print(f"[INFO] 使用 faster-whisper (model={model_name}, lang={language or 'auto'}) 转写中...")
        model = WhisperModel(model_name, device="auto", compute_type="int8")
        segments_iter, info = model.transcribe(str(audio_path), language=language, vad_filter=True)
        print(f"[INFO] 检测到语言: {info.language} (概率 {info.language_probability:.2f})")
        return [
            {
                "start": round(seg.start, 2),
                "end": round(seg.end, 2),
                "speaker": "main",
                "original_text": seg.text.strip(),
                "text": seg.text.strip() if (language == "zh" or info.language == "zh") else "",
                "emotion": "normal",
                "shake": False,
                "effect": None,
            }
            for seg in segments_iter
            if seg.text.strip()
        ]
    except Exception as exc:
        import whisper

        print(f"[INFO] faster-whisper 不可用 ({exc})，回退使用 openai-whisper (model={model_name}, lang={language or 'auto'})...")
        model = whisper.load_model(model_name)
        kwargs = {"language": language} if language else {}
        result = model.transcribe(str(audio_path), **kwargs)
        detected = result.get("language", language or "unknown")
        print(f"[INFO] 检测到语言: {detected}")
        return [
            {
                "start": round(float(seg["start"]), 2),
                "end": round(float(seg["end"]), 2),
                "speaker": "main",
                "original_text": seg["text"].strip(),
                "text": seg["text"].strip() if detected == "zh" else "",
                "emotion": "normal",
                "shake": False,
                "effect": None,
            }
            for seg in result.get("segments", [])
            if seg.get("text", "").strip()
        ]


def main():
    parser = argparse.ArgumentParser(description="Whisper 语音识别并生成中文抖音分镜草稿")
    parser.add_argument("--ep", required=True, help="剧集编号，例如 ep01")
    parser.add_argument("--audio", help="音频路径（默认读取 input_audio/<ep>.wav）")
    parser.add_argument("--model", default="medium", help="Whisper 模型规格: tiny/base/small/medium/large-v3")
    parser.add_argument("--language", default=None, help="原音频语言代码（如 zh/ja/en），默认自动检测")
    args = parser.parse_args()

    audio_path = Path(args.audio) if args.audio else INPUT_DIR / f"{args.ep}.wav"
    if not audio_path.exists():
        raise FileNotFoundError(f"找不到音频文件: {audio_path}")

    meta_file = INPUT_DIR / f"{args.ep}_meta.json"
    source_meta = (
        json.loads(meta_file.read_text(encoding="utf-8"))
        if meta_file.exists()
        else {
            "title": args.ep,
            "author": "原作者名",
            "url": "",
            "audio_path": str(audio_path.relative_to(ROOT_DIR)),
        }
    )

    segments = transcribe_audio(audio_path, model_name=args.model, language=args.language)

    storyboard = {
        "episode_id": args.ep,
        "watermark": f"创意来源：{source_meta.get('author', '原作者名')}",
        "source": {
            "title": source_meta.get("title", ""),
            "author": source_meta.get("author", "原作者名"),
            "url": source_meta.get("url", ""),
            "audio_path": source_meta.get("audio_path", str(audio_path.relative_to(ROOT_DIR))),
        },
        "hook_title": {
            "text": "请填写12字以内中文标题",
            "color": "#9B30FF",
        },
        "douyin_tags": ["#搞笑动画", "#沙雕日常", "#反转", "#纸片人动画"],
        "background": "assets/backgrounds/room.png",
        "tts": {
            "base_url": "http://localhost:3900/v1",
            "model": "tts-1",
            "gap_seconds": 0.15,
        },
        "characters": {
            "main": {
                "display_name": "主角",
                "position": "left",
                "subtitle_color": "#FFE600",
                "voice": "alloy",
                "sprites": {
                    "normal": "assets/characters/normal/main_normal.png",
                    "angry": "assets/characters/angry/main_angry.png",
                    "sweat": "assets/characters/sweat/main_sweat.png",
                    "shock": "assets/characters/shock/main_shock.png",
                },
            }
        },
        "segments": segments,
    }

    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    out_file = SCRIPTS_DIR / f"{args.ep}.json"
    out_file.write_text(json.dumps(storyboard, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] 共识别 {len(segments)} 句台词，分镜草稿已输出至: {out_file}")


if __name__ == "__main__":
    main()
