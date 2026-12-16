#!/usr/bin/env python3
"""
Generate Edge-TTS voiceovers (~120s total), phrase subtitle cues, and Douyin BGM beat grid
for the 2-minute 'Pelican Riding a Bicycle LLM Evolution (GPT-6.3 Astra)' video.
"""
import asyncio
import json
import re
import shutil
import subprocess
from pathlib import Path

import edge_tts
import numpy as np

ROOT = Path("/Users/USER/project/leo-studio")
EP_SLUG = "pelican-evolution-gpt63"
PUB_DIR = ROOT / "public" / "episodes" / EP_SLUG
PUB_DIR.mkdir(parents=True, exist_ok=True)

BGM_SRC = ROOT / "public" / "douyin_bgm" / "[抖音]_013_Timeisbroken宿命感Phonk(chihiro版).m4a"
BGM_DST = PUB_DIR / "bgm.m4a"

VOICE = "zh-CN-YunxiNeural"
RATE = "+18%"
FPS = 30

# ~490 Chinese chars at +18% speed ≈ 115–125 seconds (spot-on 2 minutes!)
SCENES = [
    {
        "id": "hook",
        "era": "2024 → 2026.12",
        "title": "鹈鹕骑车大模型演变史",
        "subtitle_tag": "GPT-6.3 ASTRA 登顶",
        "pad_before_sec": 0.35,
        "pad_after_sec": 0.45,
        "sfx": [
            {"file": "sfx/subdrop.wav", "offset_sec": 0.0, "volume": 0.72},
            {"file": "sfx/hit.wav", "offset_sec": 2.2, "volume": 0.55},
        ],
        "narration": "一只骑自行车的鹈鹕，凭什么成了全球AI大模型最魔性的试金石？从两年前连车轮都画不圆，到刚刚GPT-6.3 Astra手搓C++动画引擎登顶，两分钟看懂这场疯狂进化史！",
        "highlights": ["鹈鹕", "试金石", "GPT-6.3 Astra", "C++动画引擎", "登顶"],
    },
    {
        "id": "origin_2024",
        "era": "2024.10 · 起源",
        "title": "荒诞提示词的诞生",
        "subtitle_tag": "SIMON WILLISON BENCHMARK",
        "pad_before_sec": 0.25,
        "pad_after_sec": 0.4,
        "sfx": [
            {"file": "sfx/whoosh.wav", "offset_sec": 0.0, "volume": 0.55},
            {"file": "sfx/tick.wav", "offset_sec": 3.0, "volume": 0.45},
        ],
        "narration": "2024年10月，开发者Simon Willison抛出经典一问：用纯代码SVG，画一只骑自行车的鹈鹕。这题堪称地狱级：模型看不见画面只能盲写坐标，自行车几何极难画对，长喙大肚的鹈鹕更是天生反物理。",
        "highlights": ["2024年10月", "Simon Willison", "SVG", "盲写坐标", "反物理"],
    },
    {
        "id": "era_2024_picasso",
        "era": "2024 · 抽象时代",
        "title": "全员毕加索名场面",
        "subtitle_tag": "GPT-4o / CLAUDE 3.5 / GEMINI 1.5",
        "pad_before_sec": 0.25,
        "pad_after_sec": 0.4,
        "sfx": [
            {"file": "sfx/swoosh.wav", "offset_sec": 0.0, "volume": 0.5},
            {"file": "sfx/pop.wav", "offset_sec": 3.2, "volume": 0.5},
            {"file": "sfx/pop.wav", "offset_sec": 6.4, "volume": 0.5},
        ],
        "narration": "第一代选手集体翻车！GPT-4o画出漂浮椭圆，车轮离家出走；Claude 3.5注释写得头头是道，画面却是鸟车分离；Gemini 1.5和Llama 3直接抽象成现代艺术。",
        "highlights": ["集体翻车", "GPT-4o", "Claude 3.5", "鸟车分离", "现代艺术"],
    },
    {
        "id": "era_2025_reasoning",
        "era": "2025 · 推理觉醒",
        "title": "从画得像到真正开蹬",
        "subtitle_tag": "DEEPSEEK-R1 / CLAUDE 3.7 / GPT-5",
        "pad_before_sec": 0.25,
        "pad_after_sec": 0.4,
        "sfx": [
            {"file": "sfx/whoosh.wav", "offset_sec": 0.0, "volume": 0.55},
            {"file": "sfx/ding.wav", "offset_sec": 4.8, "volume": 0.5},
            {"file": "sfx/hit.wav", "offset_sec": 9.8, "volume": 0.55},
        ],
        "narration": "2025年推理模型爆发，画风突变！一月DeepSeek-R1首次画出清晰车架；Claude 3.7脑洞大开叠出大小双车；直到GPT-5登场，链条车架齐全，鹈鹕第一次真正踩上踏板！十月社区更卷起了POV-Ray 3D光线追踪。",
        "highlights": ["2025年", "DeepSeek-R1", "Claude 3.7", "GPT-5", "踩上踏板", "3D光线追踪"],
    },
    {
        "id": "era_2026_animation",
        "era": "2026 · 动画内卷",
        "title": "静态SVG升级动态HTML",
        "subtitle_tag": "GPT-6 ASTRA & 群雄逐鹿",
        "pad_before_sec": 0.25,
        "pad_after_sec": 0.4,
        "sfx": [
            {"file": "sfx/swoosh.wav", "offset_sec": 0.0, "volume": 0.55},
            {"file": "sfx/chime.wav", "offset_sec": 6.0, "volume": 0.45},
        ],
        "narration": "2026年鹈鹕杯全面升级为单文件HTML动态动画！九月GPT-6 Astra低档位不到十美分就碾压前代，满血版首次让双腿稳跨车架。同期DeepSeek V4.1、Claude Opus 5.5和Gemini 4同台竞技，卷起了流畅骑行与物理细节。",
        "highlights": ["2026年", "HTML动态动画", "GPT-6 Astra", "不到十美分", "DeepSeek V4.1", "Claude Opus 5.5"],
    },
    {
        "id": "era_2026_gpt63_part1",
        "era": "2026.12.11 · 终极登顶",
        "title": "GPT-6.3 ASTRA 降维打击",
        "subtitle_tag": "24H 持续推理 · 原生音视频 · WEBDEV #1",
        "pad_before_sec": 0.35,
        "pad_after_sec": 0.35,
        "sfx": [
            {"file": "sfx/riser.wav", "offset_sec": 0.0, "volume": 0.62},
            {"file": "sfx/explosion.wav", "offset_sec": 1.3, "volume": 0.68},
        ],
        "narration": "直到12月11日，OpenAI祭出GPT-6.3 Astra，支持24小时持续推理与原生音视频，登顶LMArena前端榜！有人让它一口气画出汉画像石到赛博霓虹的20种艺术史风格，还有人38分钟跑出穿越时空的鹈鹕大片。",
        "highlights": ["12月11日", "GPT-6.3 Astra", "24小时持续推理", "20种", "穿越时空"],
    },
    {
        "id": "era_2026_gpt63_part2",
        "era": "2026.12 · 代码造世界",
        "title": "C++引擎 · BLENDER 3D · 鹈鹕GTA",
        "subtitle_tag": "FROM TEXT PREDICTOR TO CREATOR",
        "pad_before_sec": 0.25,
        "pad_after_sec": 0.4,
        "sfx": [
            {"file": "sfx/hit.wav", "offset_sec": 0.0, "volume": 0.6},
            {"file": "sfx/pop.wav", "offset_sec": 5.2, "volume": 0.5},
            {"file": "sfx/pop.wav", "offset_sec": 10.5, "volume": 0.5},
        ],
        "narration": "更震撼的是硬核实测：Codex单次调用77次工具，驱动Blender 5.2渲染出252帧全3D羽毛与链条海滨动画；Simon实测它直接手搓1635行C++动画引擎加660行Python自动配乐，硬用代码造出30秒动画！甚至还能用Three.js跑出48辆车穿梭的鹈鹕版GTA！",
        "highlights": ["77次工具", "Blender 5.2", "252帧", "1635行C++", "660行Python", "鹈鹕版GTA", "48辆车"],
    },
    {
        "id": "outro",
        "era": "2024 → 2026 · 终章",
        "title": "一只鹈鹕丈量AI狂飙",
        "subtitle_tag": "关注我 · 看懂AI前沿",
        "pad_before_sec": 0.3,
        "pad_after_sec": 1.0,
        "sfx": [
            {"file": "sfx/subdrop.wav", "offset_sec": 0.0, "volume": 0.6},
            {"file": "sfx/chime.wav", "offset_sec": 3.5, "volume": 0.5},
        ],
        "narration": "短短两年，从抽象SVG到自写C++引擎、驾驭3D开放世界，一只骑车鹈鹕丈量了AI从文字接龙到全栈造物主的狂飙。下一代大模型还能整出什么新活？评论区聊聊，关注我，第一时间看懂AI前沿！",
        "highlights": ["短短两年", "全栈造物主", "评论区", "关注我"],
    },
]

TTS_FIXES = [
    ("重跑", "崇跑"),
    ("重来", "崇来"),
    ("一行", "一航"),
    ("长喙", "长汇"),
]


def tts_clean(text: str) -> str:
    out = text
    for a, b in TTS_FIXES:
        out = out.replace(a, b)
    return out


def split_clauses(text: str):
    raw = re.split(r"([，。！？；：])", text)
    clauses = []
    buf = ""
    for part in raw:
        if part in "，。！？；：":
            buf += part
            if len(buf.strip()) >= 8:
                clauses.append(buf.strip())
                buf = ""
        else:
            buf += part
    if buf.strip():
        if clauses and len(buf.strip()) < 6:
            clauses[-1] += buf.strip()
        else:
            clauses.append(buf.strip())
    return [re.sub(r"[，。；：]$", "", c) for c in clauses if c.strip()]


def probe_duration(path: Path) -> float:
    cmd = [
        "/opt/homebrew/bin/ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    return float(subprocess.check_output(cmd).decode().strip())


def detect_beats(audio_path: Path, max_sec: float = 140.0):
    cmd = [
        "/opt/homebrew/bin/ffmpeg",
        "-i", str(audio_path),
        "-t", str(max_sec),
        "-ac", "1",
        "-ar", "22050",
        "-af", "lowpass=f=180",
        "-f", "f32le",
        "-",
    ]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
    y = np.frombuffer(p.stdout, dtype=np.float32)
    sr = 22050
    hop = int(sr / FPS)
    n_frames = len(y) // hop
    env = np.array([float(np.sqrt(np.mean(y[i * hop : (i + 1) * hop] ** 2))) for i in range(n_frames)])
    env_max = float(np.max(env)) if len(env) else 1.0
    env_norm = env / (env_max + 1e-6)
    flux = np.maximum(0.0, np.diff(env_norm, prepend=env_norm[0]))
    threshold = float(np.percentile(flux, 82))
    beats = []
    last_b = -12
    for f in range(1, n_frames - 1):
        if f - last_b >= 11 and flux[f] > threshold and flux[f] >= flux[f - 1] and flux[f] >= flux[f + 1]:
            beats.append(int(f))
            last_b = f
    energy_curve = [round(float(v), 3) for v in env_norm]
    return beats, energy_curve


async def main():
    if not BGM_DST.exists():
        shutil.copy2(BGM_SRC, BGM_DST)

    timeline_scenes = []
    cursor_frame = 0

    for idx, sc in enumerate(SCENES):
        mp3_name = f"vo_{idx:02d}_{sc['id']}.mp3"
        mp3_path = PUB_DIR / mp3_name
        spoken = tts_clean(sc["narration"])
        communicate = edge_tts.Communicate(spoken, VOICE, rate=RATE)
        await communicate.save(str(mp3_path))
        vo_dur = probe_duration(mp3_path)

        pad_before_f = int(round(sc["pad_before_sec"] * FPS))
        pad_after_f = int(round(sc["pad_after_sec"] * FPS))
        vo_frames = int(round(vo_dur * FPS))
        total_f = pad_before_f + vo_frames + pad_after_f

        clauses = split_clauses(sc["narration"])
        weights = [max(len(c), 4) for c in clauses]
        w_sum = sum(weights)
        cues = []
        c_cursor = pad_before_f
        for ci, (clause, w) in enumerate(zip(clauses, weights)):
            dur_f = int(round(vo_frames * (w / w_sum)))
            if ci == len(clauses) - 1:
                end_f = pad_before_f + vo_frames
            else:
                end_f = min(pad_before_f + vo_frames, c_cursor + max(15, dur_f))
            cues.append({
                "text": clause,
                "startFrame": c_cursor,
                "endFrame": end_f,
            })
            c_cursor = end_f

        sfx_cues = [
            {
                "file": s["file"],
                "frame": int(round(s["offset_sec"] * FPS)),
                "volume": s["volume"],
            }
            for s in sc["sfx"]
        ]

        timeline_scenes.append({
            "id": sc["id"],
            "era": sc["era"],
            "title": sc["title"],
            "subtitleTag": sc["subtitle_tag"],
            "audioFile": f"episodes/{EP_SLUG}/{mp3_name}",
            "voStartFrame": pad_before_f,
            "voDurationFrames": vo_frames,
            "startFrame": cursor_frame,
            "durationInFrames": total_f,
            "highlights": sc["highlights"],
            "captions": cues,
            "sfx": sfx_cues,
        })
        print(f"Scene {idx} [{sc['id']}]: vo={vo_dur:.2f}s | total={total_f/FPS:.2f}s ({total_f}f) | captions={len(cues)}")
        cursor_frame += total_f

    total_sec = cursor_frame / FPS
    print(f"\nTotal video duration: {total_sec:.2f}s ({cursor_frame} frames @ {FPS}fps)")

    beats, energy_curve = detect_beats(BGM_DST, max_sec=total_sec + 5.0)
    print(f"Detected {len(beats)} beat peaks in Douyin BGM!")

    timeline = {
        "slug": EP_SLUG,
        "fps": FPS,
        "width": 1080,
        "height": 1920,
        "totalDurationInFrames": cursor_frame,
        "totalDurationSec": round(total_sec, 2),
        "bgmFile": f"episodes/{EP_SLUG}/bgm.m4a",
        "bgmName": BGM_SRC.name,
        "beatFrames": beats,
        "energyCurve": energy_curve[: cursor_frame + 30],
        "scenes": timeline_scenes,
    }

    out_json = ROOT / "src" / "pelican" / "timeline.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(timeline, f, ensure_ascii=False, indent=2)
    print(f"Saved timeline -> {out_json}")


if __name__ == "__main__":
    asyncio.run(main())
