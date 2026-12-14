#!/usr/bin/env python3
"""
抖音收藏音乐库 (public/douyin_bgm/) 音频特征分析与智能打标工具。

功能：
  - 使用 FFmpeg + NumPy/SciPy 并发提取每首音频的实测 BPM、RMS 能量、人声概率估计
  - 自动划分节奏档位 (calm / medium / high)、时长档位 (short / standard / long) 与口播安全标记 (narration_safe)
  - 保留用户手工维护的 favorite 字段与备注，回写 public/douyin_bgm/catalog.json 与 README.md

用法：
  /opt/homebrew/bin/python3.13 scripts/douyin_bgm_indexer.py
  /opt/homebrew/bin/python3.13 scripts/douyin_bgm_indexer.py --workers 10
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np
from scipy import signal

ROOT_DIR = Path(__file__).resolve().parent.parent
DOUYIN_BGM_DIR = ROOT_DIR / "public" / "douyin_bgm"
CATALOG_PATH = DOUYIN_BGM_DIR / "catalog.json"
README_PATH = DOUYIN_BGM_DIR / "README.md"

SR = 22050

INSTRUMENTAL_HINTS = (
    "纯音乐", "伴奏", "bgm", "piano", "钢琴", "instrumental", "器乐",
    "配乐", "电音", "卡点", "lofi", "ambient", "ost", "交响", "吉他",
    "小提琴", "古筝", "笛子", "唢呐", "节奏", "鼓点", "dj", "phonk",
    "synth", "beats", "beat", "type beat", "燃向",
)
VOCAL_HINTS = (
    "清唱", "翻唱", "live", "现场", "演唱", "人声", "合唱", "说唱",
    "rap", "完整版", "女声", "男声", "戏腔", "独唱",
)


def decode_mono_pcm(audio_path: Path, duration: float) -> np.ndarray:
    """Decode up to 36s of mono 22050Hz float32 PCM from the representative middle section."""
    start_sec = 0.0
    if duration > 25:
        start_sec = min(10.0, duration * 0.18)
    cmd = [
        "ffmpeg",
        "-v", "error",
        "-ss", f"{start_sec:.2f}",
        "-t", "36",
        "-i", str(audio_path),
        "-f", "f32le",
        "-ac", "1",
        "-ar", str(SR),
        "-",
    ]
    raw = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
    if not raw:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(raw, dtype=np.float32)


def estimate_bpm(y: np.ndarray) -> float:
    """Estimate BPM in [70, 165] using log-spectral-flux onset autocorrelation."""
    if y.size < SR * 3:
        return 112.0

    nperseg = 1024
    noverlap = 512
    hop = nperseg - noverlap
    _, _, Zxx = signal.stft(y, fs=SR, nperseg=nperseg, noverlap=noverlap, boundary=None)
    mag = np.log1p(10.0 * np.abs(Zxx))
    flux = np.maximum(0.0, np.diff(mag, axis=1)).mean(axis=0)
    if flux.size < 32:
        return 112.0

    flux = flux - np.mean(flux)
    std = float(np.std(flux))
    if std < 1e-6:
        return 100.0
    flux = flux / std

    # FFT-based autocorrelation
    n = 1 << (2 * flux.size - 1).bit_length()
    spec = np.fft.rfft(flux, n=n)
    ac = np.fft.irfft(spec * np.conj(spec), n=n)[: flux.size]
    if ac[0] <= 0:
        return 112.0
    ac = ac / ac[0]

    fps_env = SR / hop  # ~43.066 frames/sec
    min_bpm, max_bpm = 70.0, 165.0
    min_lag = max(1, int(math.floor(fps_env * 60.0 / max_bpm)))
    max_lag = min(ac.size - 1, int(math.ceil(fps_env * 60.0 / min_bpm)))
    if max_lag <= min_lag:
        return 112.0

    # Mild perceptual prior centered around 112 BPM to avoid octave-double/half confusion
    lags = np.arange(min_lag, max_lag + 1)
    bpms = 60.0 * fps_env / lags
    prior = np.exp(-0.5 * ((np.log2(bpms / 112.0)) / 0.55) ** 2)
    scores = ac[lags] * (0.75 + 0.25 * prior)

    best_idx = int(np.argmax(scores))
    best_bpm = float(bpms[best_idx])
    return round(best_bpm, 1)


def analyze_vocal_and_energy(y: np.ndarray, title: str, author: str) -> dict[str, Any]:
    """Estimate RMS energy (dBFS) and whether the track likely has prominent vocals."""
    if y.size < SR:
        return {
            "energy_db": -20.0,
            "vocal_score": 0.5,
            "vocal_type": "vocal_likely",
            "narration_safe": False,
        }

    rms = float(np.sqrt(np.mean(y * y)) + 1e-9)
    energy_db = round(20.0 * math.log10(rms), 1)

    # STFT power spectrum
    nperseg = 1024
    noverlap = 512
    freqs, _, Zxx = signal.stft(y, fs=SR, nperseg=nperseg, noverlap=noverlap, boundary=None)
    power = np.abs(Zxx) ** 2
    total_power = float(np.sum(power)) + 1e-12

    # Mid-band (300-3400 Hz) vocal formant energy ratio
    vocal_mask = (freqs >= 300.0) & (freqs <= 3400.0)
    low_mask = (freqs >= 40.0) & (freqs < 250.0)
    vocal_power = power[vocal_mask, :]
    vocal_ratio = float(np.sum(vocal_power)) / total_power
    low_ratio = float(np.sum(power[low_mask, :])) / total_power

    # Spectral flatness in vocal band (pure electronic/noise is flatter; singing voice is harmonic/peaky)
    vp_mean = np.mean(vocal_power, axis=0) + 1e-12
    vp_geo = np.exp(np.mean(np.log(vocal_power + 1e-12), axis=0))
    flatness = float(np.mean(vp_geo / vp_mean))

    # Temporal syllable-rate modulation (3-8 Hz) of vocal band energy
    env = np.sqrt(np.mean(vocal_power, axis=0))
    env = env - np.mean(env)
    env_std = float(np.std(env))
    if env_std > 1e-7 and env.size > 32:
        env_norm = env / env_std
        fps_env = SR / 512.0
        mod_freqs = np.fft.rfftfreq(env_norm.size, d=1.0 / fps_env)
        mod_pow = np.abs(np.fft.rfft(env_norm)) ** 2
        syllable_mask = (mod_freqs >= 2.5) & (mod_freqs <= 7.5)
        syllable_ratio = float(np.sum(mod_pow[syllable_mask])) / (float(np.sum(mod_pow)) + 1e-12)
    else:
        syllable_ratio = 0.0

    # Heuristic score in [0, 1]: higher => more likely prominent vocals
    score = 0.0
    score += min(0.45, max(0.0, (vocal_ratio - 0.28) * 0.9))
    score += min(0.30, max(0.0, (syllable_ratio - 0.14) * 1.4))
    score += min(0.15, max(0.0, (0.28 - flatness) * 0.6))
    score -= min(0.20, max(0.0, (low_ratio - 0.35) * 0.6))

    text_l = f"{title} {author}".lower()
    if any(k in text_l for k in INSTRUMENTAL_HINTS):
        score -= 0.25
    if any(k in text_l for k in VOCAL_HINTS):
        score += 0.20

    score = round(max(0.0, min(1.0, score)), 3)
    narration_safe = score < 0.44
    vocal_type = "instrumental_likely" if narration_safe else "vocal_likely"
    return {
        "energy_db": energy_db,
        "vocal_score": score,
        "vocal_type": vocal_type,
        "narration_safe": narration_safe,
    }


def classify_tempo(bpm: float) -> str:
    if bpm < 96.0:
        return "calm"
    if bpm <= 116.0:
        return "medium"
    return "high"


def classify_duration(sec: float) -> str:
    if sec < 35:
        return "short"
    if sec <= 120:
        return "standard"
    return "long"


def analyze_track(track: dict[str, Any]) -> dict[str, Any]:
    out = dict(track)
    out.setdefault("favorite", False)
    fname = track.get("filename") or ""
    fpath = DOUYIN_BGM_DIR / fname
    if not fname or not fpath.is_file():
        out.update({
            "bpm": 112.0,
            "tempo_tier": "medium",
            "duration_tier": classify_duration(float(track.get("duration") or 0)),
            "energy_db": -20.0,
            "vocal_score": 0.5,
            "vocal_type": "vocal_likely",
            "narration_safe": False,
        })
        return out

    try:
        y = decode_mono_pcm(fpath, float(track.get("duration") or 0))
        bpm = estimate_bpm(y)
        ve = analyze_vocal_and_energy(y, str(track.get("title") or ""), str(track.get("author") or ""))
    except Exception:
        bpm = 112.0
        ve = {
            "energy_db": -20.0,
            "vocal_score": 0.5,
            "vocal_type": "vocal_likely",
            "narration_safe": False,
        }

    out["bpm"] = bpm
    out["tempo_tier"] = classify_tempo(bpm)
    out["duration_tier"] = classify_duration(float(track.get("duration") or 0))
    out.update(ve)
    return out


def fmt_dur(sec: int) -> str:
    sec = int(sec or 0)
    return f"{sec // 60:02d}:{sec % 60:02d}"


def write_readme(catalog: dict[str, Any]) -> None:
    tracks = catalog["tracks"]
    safe_cnt = sum(1 for t in tracks if t.get("narration_safe"))
    high_cnt = sum(1 for t in tracks if t.get("tempo_tier") == "high")
    med_cnt = sum(1 for t in tracks if t.get("tempo_tier") == "medium")
    calm_cnt = sum(1 for t in tracks if t.get("tempo_tier") == "calm")
    fav_cnt = sum(1 for t in tracks if t.get("favorite"))

    lines = [
        "# 抖音收藏音乐库（抖音下载 BGM 备注清单）",
        "",
        f"- 来源：抖音个人主页收藏音乐（账号：{catalog.get('account', 'AI 风向标')}）",
        f"- 下载时间：{catalog.get('downloaded_at', '')} | 索引更新时间：{catalog.get('indexed_at', '')}",
        f"- 曲库总计：{catalog.get('succeeded', len(tracks))} 首（{catalog.get('total_size_mb', 0)} MB）",
        f"- 自动打标分布：口播安全/偏伴奏 {safe_cnt} 首 · 带人声/MV向 {len(tracks) - safe_cnt} 首 · 高燃(>116 BPM) {high_cnt} 首 · 中速(96-116) {med_cnt} 首 · 慢速氛围(<96) {calm_cnt} 首 · 精选标记 {fav_cnt} 首",
        "",
        "## 流水线调用方式",
        "",
        "- 在 `script.json` 中设置 `\"bgm\": \"douyin:003\"` 可直接调用第 003 首（支持 mp3/m4a 与自动 BPM 卡点）",
        "- 按池子自动抽取：`douyin:safe`（口播安全随机）、`douyin:high`（高燃口播安全）、`douyin:medium`（中速口播安全）、`douyin:calm`（氛围口播安全）、`douyin:fav`（精选池）、`douyin:random`（全库随机）",
        "- 成片 2 秒极速换歌：`npm run pipeline -- swap-bgm out/<slug>/<slug>_final.mp4 douyin:003 --volume 0.20`",
        "",
        "| 序号 | BPM | 节奏 | 口播安全 | 时长 | 格式 | 文件名 | 歌名 | 作者 |",
        "| ---: | ---: | :---: | :---: | :---: | :---: | :--- | :--- | :--- |",
    ]
    for r in tracks:
        safe_str = "✅ 伴奏向" if r.get("narration_safe") else "🎤 人声向"
        tier_map = {"high": "🔥 高燃", "medium": "⚡ 中速", "calm": "🌙 氛围"}
        tier_str = tier_map.get(r.get("tempo_tier", "medium"), "⚡ 中速")
        title_esc = (r.get("title") or "").replace("|", "\\|")
        author_esc = (r.get("author") or "").replace("|", "\\|")
        fname_esc = (r.get("filename") or "").replace("|", "\\|")
        lines.append(
            f"| {r['index']:03d} | {r.get('bpm', 112.0):.1f} | {tier_str} | {safe_str} | {fmt_dur(r.get('duration', 0))} | {r.get('format', '')} | {fname_esc} | {title_esc} | {author_esc} |"
        )
    README_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="抖音收藏音乐库 BPM 与人声特征自动打标")
    parser.add_argument("--workers", type=int, default=10, help="并发分析线程数（默认 10）")
    args = parser.parse_args()

    if not CATALOG_PATH.is_file():
        raise SystemExit(f"未找到 {CATALOG_PATH}，请先下载抖音收藏音乐。")

    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    tracks = catalog.get("tracks") or []
    total = len(tracks)
    print(f"🎵 开始分析 {total} 首抖音收藏音乐（workers={args.workers}）...", flush=True)
    t0 = time.time()

    analyzed: list[dict[str, Any]] = []
    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = [pool.submit(analyze_track, t) for t in tracks]
        for fut in concurrent.futures.as_completed(futs):
            analyzed.append(fut.result())
            done += 1
            if done % 100 == 0 or done == total:
                print(f"  进度: {done}/{total} ({time.time() - t0:.1f}s)", flush=True)

    analyzed.sort(key=lambda x: x["index"])
    catalog["tracks"] = analyzed
    catalog["indexed_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    catalog["summary"] = {
        "narration_safe": sum(1 for t in analyzed if t.get("narration_safe")),
        "vocal_likely": sum(1 for t in analyzed if not t.get("narration_safe")),
        "tempo_high": sum(1 for t in analyzed if t.get("tempo_tier") == "high"),
        "tempo_medium": sum(1 for t in analyzed if t.get("tempo_tier") == "medium"),
        "tempo_calm": sum(1 for t in analyzed if t.get("tempo_tier") == "calm"),
        "favorites": sum(1 for t in analyzed if t.get("favorite")),
    }
    CATALOG_PATH.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_readme(catalog)

    s = catalog["summary"]
    print(
        f"✅ 索引完成 ({time.time() - t0:.1f}s): 口播安全={s['narration_safe']}, 人声向={s['vocal_likely']} | "
        f"高燃={s['tempo_high']}, 中速={s['tempo_medium']}, 氛围={s['tempo_calm']}",
        flush=True,
    )


if __name__ == "__main__":
    main()
