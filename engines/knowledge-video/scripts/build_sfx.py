#!/opt/homebrew/bin/python3.13
"""
知识短视频引擎 · 通用帧级纯音效（Pure-SFX Foley）合成与无损封装脚本
====================================================================
核心规范（已固化进 engines/knowledge-video 生产流）：
1. 零 BGM、零配音：只输出帧级对齐的立体声物理拟音 / 碰撞 / 打击 / 转场音效轨，
   供创作者上传抖音、视频号时自由叠加平台曲库 BGM。
2. 三层自动拟音架构：
   - Layer A（通用节拍层）：读取 episodes/<id>/script.json + timing.json，自动为每个
     beat 切换、数字/统计读数、emphasis 金句冲击生成清晰触感音效（任何新期零配置即可生效）。
   - Layer B（分集物理碰撞层）：支持读取 episodes/<id>/sfx.json 自定义事件，并内置
     001–005 各期专属的画面物体碰撞/打击/流动/锁死声效编排（220–260+ 个声音事件）。
   - Layer C（母带动态控制）：总线轻度软限幅 + RMS 响度校准（目标 RMS -16.5 dBFS，
     Peak -1.0 dBFS），确保手机外放和叠加 30% 平台 BGM 后，每一个碰撞与打击依然清晰有质感。
3. 交付唯一成片：支持从 <id>_raw.mp4 封装或直接原地升级 <id>.mp4 音轨，封装完毕自动
   清理 _raw.mp4 与 _sfx_tmp.wav，并通过 ffprobe 校验双流完整。

用法：
  /opt/homebrew/bin/python3.13 scripts/build_sfx.py 002-braess-paradox
  /opt/homebrew/bin/python3.13 scripts/build_sfx.py 002 003 004 005
"""

from __future__ import annotations

import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

SR = 44100
REPO_ROOT = Path("/Users/USER/project/leo-studio")
SFX_DIR = REPO_ROOT / "public" / "sfx"
ENG_DIR = REPO_ROOT / "engines" / "knowledge-video"
EPISODES_DIR = ENG_DIR / "episodes"
OUT_DIR = ENG_DIR / "out"

TARGET_RMS_DB = -16.5
TARGET_PEAK_DB = -1.0


def resolve_ep_id(arg: str) -> str:
    if (EPISODES_DIR / arg).is_dir():
        return arg
    prefix = arg.zfill(3) if arg.isdigit() else arg
    for p in sorted(EPISODES_DIR.iterdir()):
        if p.is_dir() and (p.name == arg or p.name.startswith(prefix + "-")):
            return p.name
    raise FileNotFoundError(f"找不到分集目录: {arg}")


def load_sfx(name: str) -> np.ndarray:
    path = SFX_DIR / f"{name}.wav"
    if not path.exists():
        raise FileNotFoundError(f"缺少音效素材: {path}")
    data, sr = sf.read(path, dtype="float64", always_2d=True)
    if data.shape[1] == 1:
        data = np.repeat(data, 2, axis=1)
    if sr != SR:
        n_out = int(round(len(data) * SR / sr))
        data = signal.resample(data, n_out, axis=0)
    # 单个素材峰值归一化，避免不同素材原始音量悬殊
    pk = float(np.max(np.abs(data)))
    if pk > 1e-6:
        data = data / pk * 0.90
    return data


def pan_stereo(audio: np.ndarray, pan: float = 0.0) -> np.ndarray:
    pan = float(np.clip(pan, -1.0, 1.0))
    angle = (pan + 1.0) * math.pi / 4.0
    gl, gr = math.cos(angle), math.sin(angle)
    if audio.ndim == 1:
        return np.column_stack([audio * gl, audio * gr])
    out = audio.copy()
    out[:, 0] *= gl * math.sqrt(2.0) * 0.72 + 0.28
    out[:, 1] *= gr * math.sqrt(2.0) * 0.72 + 0.28
    return out


def pitch_shift(audio: np.ndarray, semitones: float) -> np.ndarray:
    if abs(semitones) < 1e-4:
        return audio
    ratio = 2.0 ** (semitones / 12.0)
    n_out = max(16, int(round(len(audio) / ratio)))
    return signal.resample(audio, n_out, axis=0)


def place(buf: np.ndarray, clip: np.ndarray, t_sec: float, gain: float = 1.0, pan: float = 0.0) -> None:
    if t_sec < 0:
        return
    start = int(round(t_sec * SR))
    if start >= len(buf):
        return
    st = pan_stereo(clip, pan) * gain
    end = min(len(buf), start + len(st))
    buf[start:end] += st[: end - start]


# ---------------------------------------------------------------------------
# 程序化高质感物理拟音库（碰撞 / 金属 / 机械 / 纸张 / 玻璃 / 扫频）
# ---------------------------------------------------------------------------
def synth_paper_flip(seed: int = 1, dur: float = 0.38) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    noise = rng.standard_normal(n)
    crisp = signal.sosfilt(signal.butter(3, [1800, 7200], "bandpass", fs=SR, output="sos"), noise)
    body = signal.sosfilt(signal.butter(2, [240, 950], "bandpass", fs=SR, output="sos"), noise)
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.3 * np.exp(-t * 4.2)
    snap = np.exp(-((t - dur * 0.58) / 0.020) ** 2)
    sig = crisp * (env * 0.65 + snap * 0.85) + body * env * 0.50
    return sig / (np.max(np.abs(sig)) + 1e-9) * 0.90


def synth_stamp_thud(seed: int = 2, dur: float = 0.28) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    freq = 52.0 + 110.0 * np.exp(-t * 45.0)
    thump = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 16.0)
    click = signal.sosfilt(signal.butter(3, [800, 3400], "bandpass", fs=SR, output="sos"), rng.standard_normal(n)) * np.exp(-t * 60.0)
    sig = thump * 0.95 + click * 0.85
    return sig / (np.max(np.abs(sig)) + 1e-9) * 0.94


def synth_glass_pluck(freq: float = 880.0, dur: float = 0.24) -> np.ndarray:
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    env = (1.0 - np.exp(-t * 360.0)) * np.exp(-t * 15.0)
    sig = (
        np.sin(2 * np.pi * freq * t) * 0.65
        + np.sin(2 * np.pi * freq * 2.0 * t) * 0.25 * np.exp(-t * 24.0)
        + np.sin(2 * np.pi * freq * 3.01 * t) * 0.14 * np.exp(-t * 38.0)
    ) * env
    return sig / (np.max(np.abs(sig)) + 1e-9) * 0.88


def synth_line_snap(f0: float = 340.0, f1: float = 960.0, dur: float = 0.15) -> np.ndarray:
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    f = f0 + (f1 - f0) * (t / dur) ** 1.4
    glide = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * t / dur) * 0.55
    lock_t = dur * 0.80
    lock = np.sin(2 * np.pi * f1 * 1.5 * (t - lock_t)) * np.exp(-((t - lock_t) / 0.011) ** 2) * 0.85
    sig = glide + lock
    return sig / (np.max(np.abs(sig)) + 1e-9) * 0.86


def synth_bar_sweep(dur: float = 1.2, f0: float = 190.0, f1: float = 580.0, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    u = t / dur
    eased = 1.0 - (1.0 - u) ** 2.1
    phase = 2 * np.pi * np.cumsum(f0 + (f1 - f0) * eased) / SR
    tone = (np.sin(phase) * 0.65 + np.sin(phase * 2.0) * 0.25) * np.sin(np.pi * u) ** 0.7
    air = signal.sosfilt(signal.butter(2, [600, 3200], "bandpass", fs=SR, output="sos"), rng.standard_normal(n)) * np.sin(np.pi * u) * 0.30
    sig = tone + air
    return sig / (np.max(np.abs(sig)) + 1e-9) * 0.78


def synth_metal_hit(seed: int = 3, dur: float = 0.24) -> np.ndarray:
    """金属撞击/装甲锁死/弹着点碰撞声。"""
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    clang = (
        np.sin(2 * np.pi * 1120 * t) * 0.45
        + np.sin(2 * np.pi * 1840 * t) * 0.38
        + np.sin(2 * np.pi * 2890 * t) * 0.26
    ) * np.exp(-t * 24.0)
    impact = np.sin(2 * np.pi * (68 + 140 * np.exp(-t * 48)) * t) * np.exp(-t * 22.0) * 0.85
    grit = signal.sosfilt(signal.butter(3, [1400, 6200], "bandpass", fs=SR, output="sos"), rng.standard_normal(n)) * np.exp(-t * 50.0) * 0.65
    sig = clang + impact + grit
    return sig / (np.max(np.abs(sig)) + 1e-9) * 0.94


def synth_mech_click(seed: int = 19, freq: float = 2200.0) -> np.ndarray:
    """清脆的机械微动开关 / 数据翻页卡嗒声。"""
    rng = np.random.default_rng(seed)
    dur = 0.045
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    ping = np.sin(2 * np.pi * freq * t) * np.exp(-t * 140.0) * 0.65
    snap = signal.sosfilt(signal.butter(3, [1500, 6800], "bandpass", fs=SR, output="sos"), rng.standard_normal(n)) * np.exp(-t * 180.0) * 0.85
    sig = ping + snap
    return sig / (np.max(np.abs(sig)) + 1e-9) * 0.85


def synth_car_pass(dur: float = 0.42, pan_dir: float = 1.0, seed: int = 41) -> np.ndarray:
    """立体声车流呼啸掠过声（左右声像扫过）。"""
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    u = t / dur
    noise = rng.standard_normal(n)
    whoosh = signal.sosfilt(signal.butter(2, [350, 2400], "bandpass", fs=SR, output="sos"), noise)
    hum = np.sin(2 * np.pi * np.cumsum(160 - 70 * u) / SR) * 0.35
    env = np.sin(np.pi * u) ** 1.3
    mono = (whoosh * 0.72 + hum) * env
    mono = mono / (np.max(np.abs(mono)) + 1e-9) * 0.82
    pan_curve = pan_dir * (2.0 * u - 1.0) * 0.8
    angle = (pan_curve + 1.0) * math.pi / 4.0
    return np.column_stack([mono * np.cos(angle), mono * np.sin(angle)])


def synth_morph_sweep(dur: float = 1.5, seed: int = 11) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    u = t / dur
    noise = rng.standard_normal(n)
    w_l = signal.sosfilt(signal.butter(2, [280, 1200], "bandpass", fs=SR, output="sos"), noise) * (1.0 - u * 0.5)
    w_h = signal.sosfilt(signal.butter(2, [1400, 5200], "bandpass", fs=SR, output="sos"), noise) * (u ** 1.1)
    env = np.sin(np.pi * u) ** 0.85
    chord = (
        np.sin(2 * np.pi * np.cumsum(261.63 * (1 + 0.5 * u)) / SR)
        + 0.55 * np.sin(2 * np.pi * np.cumsum(392.0 * (1 + 0.33 * u)) / SR)
    ) * env * 0.38
    sig = (w_l * 0.5 + w_h * 0.4) * env + chord
    st = np.column_stack([sig * (0.65 + 0.35 * np.cos(np.pi * u)), sig * (0.65 - 0.35 * np.cos(np.pi * u))])
    return st / (np.max(np.abs(st)) + 1e-9) * 0.82


def master_level(buf: np.ndarray) -> np.ndarray:
    """
    面向手机外放与平台 BGM 叠加的纯音效母带处理：
    1. 温和总线动态压缩（软限幅），把小音量碰撞/点击抬到清晰可听区间，防止单个大鼓压死全场。
    2. 按 RMS 校准到 TARGET_RMS_DB，再安全限幅在 TARGET_PEAK_DB 以内。
    """
    if float(np.max(np.abs(buf))) < 1e-9:
        return buf

    # 先归一化峰值到 1.0，再做温和软压缩抬升细节动态
    x = buf / (float(np.max(np.abs(buf))) + 1e-12)
    x = np.tanh(x * 2.4) / np.tanh(2.4)

    # 按有效发声段（>-45 dBFS）计算感知响度，避免静音段拉偏增益
    energy = np.mean(x ** 2, axis=1)
    active = energy > (10.0 ** (-45.0 / 10.0))
    if np.any(active):
        active_rms = float(np.sqrt(np.mean(energy[active])))
    else:
        active_rms = float(np.sqrt(np.mean(energy)))

    target_rms = 10.0 ** (TARGET_RMS_DB / 20.0)
    gain = min(target_rms / (active_rms + 1e-12), 2.8)
    x = x * gain

    # 最终防削波砖墙软限幅（-1.0 dBFS）
    peak_lim = 10.0 ** (TARGET_PEAK_DB / 20.0)
    pk = float(np.max(np.abs(x)))
    if pk > peak_lim:
        x = peak_lim * np.tanh(x / peak_lim * 1.15) / np.tanh(1.15)
        x = np.clip(x, -peak_lim, peak_lim)

    # 极短头尾防爆音淡入淡出
    fi, fo = int(0.025 * SR), int(0.22 * SR)
    x[:fi] *= np.linspace(0, 1, fi)[:, None]
    x[-fo:] *= np.linspace(1, 0, fo)[:, None]
    return x


def build_episode_sfx(ep_arg: str) -> None:
    ep_id = resolve_ep_id(ep_arg)
    ep_dir = EPISODES_DIR / ep_id
    out_dir = OUT_DIR / ep_id
    out_dir.mkdir(parents=True, exist_ok=True)

    script = json.loads((ep_dir / "script.json").read_text(encoding="utf-8"))
    timing = json.loads((ep_dir / "timing.json").read_text(encoding="utf-8"))
    total_sec = float(timing["totalSec"])
    beats_list = timing["beats"]
    beats = {b["id"]: b for b in beats_list}
    script_by_id = {b["id"]: b for b in script["beats"]}

    def at(bid: str, frac: float = 0.0) -> float:
        b = beats[bid]
        return float(b["startSec"]) + float(b["durationSec"]) * frac

    def dur_of(bid: str) -> float:
        return float(beats[bid]["durationSec"])

    sfx_names = [
        "whoosh", "swoosh", "hit", "subdrop", "pop", "tick",
        "ding", "chime", "riser", "drum", "cannon", "sword", "explosion",
    ]
    sfx = {k: load_sfx(k) for k in sfx_names}
    master = np.zeros((int(round(total_sec * SR)), 2), dtype=np.float64)
    cues = 0

    def add(clip: np.ndarray, t_sec: float, gain: float, pan: float = 0.0) -> None:
        nonlocal cues
        place(master, clip, t_sec, gain=gain, pan=pan)
        cues += 1

    # =========================================================================
    # LAYER A：通用全片节拍与文字/数据触感层（任何新分集零配置自动生效）
    # =========================================================================
    for idx, b in enumerate(beats_list):
        bid = b["id"]
        t0 = float(b["startSec"])
        dur = float(b["durationSec"])
        sb = script_by_id.get(bid, {})
        lines_text = "".join(sb.get("lines", []))
        is_emph = bool(sb.get("emphasis", False))
        pan_alt = -0.22 if idx % 2 == 0 else 0.22

        # 1) 每个 beat 切入的清脆微动/翻页触感（杜绝任何一段干哑无声）
        if idx == 0:
            add(sfx["swoosh"], t0 + 0.02, 0.58)
            add(synth_glass_pluck(587.33, 0.26), t0 + 0.16, 0.52, pan=-0.35)
        elif is_emph:
            add(sfx["riser"], max(0.0, t0 - 0.52), 0.52)
            add(sfx["hit"], t0 + 0.01, 0.82)
            add(sfx["drum"], t0 + 0.01, 0.55)
            add(sfx["subdrop"], t0 + 0.02, 0.56)
            add(sfx["chime"], t0 + 0.05, 0.48)
        else:
            if idx % 3 == 0:
                add(sfx["swoosh"], t0, 0.36, pan=pan_alt)
                add(synth_mech_click(100 + idx, 2100 + (idx % 5) * 180), t0 + 0.04, 0.44, pan=pan_alt)
            else:
                add(synth_mech_click(200 + idx, 1850 + (idx % 6) * 200), t0 + 0.02, 0.42, pan=pan_alt)
                add(pitch_shift(sfx["pop"], (idx % 5) - 2.0), t0 + 0.05, 0.36, pan=-pan_alt)

        # 2) 包含关键数字/百分比/年份的 beat：补一组机械计数跳动 + 锁定提示音
        nums = re.findall(r"\d+(?:\.\d+)?%?", lines_text)
        if nums and not is_emph and dur >= 2.0:
            n_ticks = min(4, max(2, len(nums) + 1))
            for k in range(n_ticks):
                add(
                    pitch_shift(sfx["tick"], -1.0 + k * 1.4),
                    t0 + dur * (0.22 + k * 0.11),
                    0.34,
                    pan=-0.28 + k * 0.18,
                )
            add(synth_glass_pluck(740.0 + (idx % 4) * 110.0, 0.18), t0 + dur * 0.62, 0.38, pan=pan_alt)

        # 3) 多行字幕第二行出现时补一个轻脆跟拍点击，增强阅读节奏感
        if len(sb.get("lines", [])) >= 2 and dur >= 2.4:
            add(synth_mech_click(500 + idx, 2500), t0 + dur * 0.48, 0.30, pan=-pan_alt)

    # 结尾最后一个 beat 收束余韵
    last_id = beats_list[-1]["id"]
    add(sfx["chime"], at(last_id, 0.05), 0.72)
    add(sfx["subdrop"], at(last_id, 0.03), 0.50)

    # =========================================================================
    # LAYER B1：可选外部声明式 episodes/<id>/sfx.json（供未来新期扩展）
    # =========================================================================
    custom_sfx_path = ep_dir / "sfx.json"
    if custom_sfx_path.exists():
        custom_cues = json.loads(custom_sfx_path.read_text(encoding="utf-8"))
        for item in custom_cues:
            sound = item.get("sound", "hit")
            if sound in sfx:
                t_c = at(item["beat"], float(item.get("frac", 0.0))) + float(item.get("offsetSec", 0.0))
                clip = pitch_shift(sfx[sound], float(item.get("semitones", 0.0)))
                add(clip, t_c, float(item.get("gain", 0.65)), pan=float(item.get("pan", 0.0)))

    # =========================================================================
    # LAYER B2：各期画面物理碰撞 / 打击 / 运动专属拟音编排
    # =========================================================================
    if ep_id == "002-braess-paradox":
        # 1968 文献翻页盖章 + 1990 纽约 42 街落闸封路
        add(sfx["whoosh"], at("b05", 0.0), 0.62)
        add(synth_paper_flip(5), at("b05", 0.07), 0.78, pan=-0.15)
        add(synth_stamp_thud(6), at("b05", 0.14), 0.88, pan=-0.35)
        add(synth_stamp_thud(8), at("b08", 0.10), 0.85, pan=-0.35)
        add(sfx["drum"], at("b09", 0.12), 0.78)
        add(synth_metal_hit(9), at("b09", 0.14), 0.86)  # 42 街落闸金属撞击
        add(synth_car_pass(0.45, 1.0, 91), at("b10", 0.18), 0.60)

        # b11-b16：4 节点路网逐个弹出 + 道路拉线锁死 + 上下双线车流穿梭
        add(sfx["whoosh"], at("b11", 0.0), 0.64)
        for i, pan in enumerate([-0.6, -0.15, 0.15, 0.6]):
            add(pitch_shift(sfx["pop"], i * 2.0), at("b11", 0.08 + i * 0.11), 0.66, pan=pan)
            add(synth_stamp_thud(110 + i, 0.14), at("b11", 0.09 + i * 0.11), 0.45, pan=pan)
        for k, pan in enumerate([-0.45, 0.45, -0.45, 0.45]):
            add(synth_line_snap(320 + k * 55, 860 + k * 60, 0.16), at("b12", 0.08 + k * 0.18), 0.64, pan=pan)
        # 车流在上下双线均匀穿梭（立体声掠过）
        for k in range(5):
            add(synth_car_pass(0.34, 1.0 if k % 2 == 0 else -1.0, 140 + k), at("b14", 0.10 + k * 0.17), 0.48)
        for k in range(8):
            add(pitch_shift(sfx["tick"], k * 0.9), at("b15", 0.08 + k * 0.10), 0.44, pan=-0.45 if k % 2 == 0 else 0.45)

        # b17-b18：新修 0 分钟高架捷径凌空架设 + 钢铁合龙重击
        add(synth_bar_sweep(dur_of("b17") * 0.62, 210, 720, 17), at("b17", 0.06), 0.72)
        add(sfx["sword"], at("b17", 0.64), 0.72)
        add(synth_metal_hit(18), at("b17", 0.70), 0.90)
        add(sfx["drum"], at("b17", 0.70), 0.76)

        # b19-b20：第一辆金车切入捷径疾驰，立省 25 分钟
        add(synth_car_pass(0.48, 1.0, 19), at("b19", 0.08), 0.72)
        add(synth_glass_pluck(880, 0.22), at("b19", 0.38), 0.60, pan=-0.2)
        add(synth_glass_pluck(1174.66, 0.24), at("b19", 0.68), 0.64, pan=0.35)

        # b21-b23：4000 辆车全员疯狂涌入捷径 -> 堵死飙红 80 分钟碰撞冲击！
        add(synth_morph_sweep(dur_of("b21") * 0.78, 21), at("b21", 0.06), 0.76)
        for k in range(4):
            add(synth_car_pass(0.30, 1.0, 210 + k), at("b21", 0.12 + k * 0.19), 0.56)
        for k in range(10):
            add(pitch_shift(sfx["tick"], -3.0 + k * 1.1), at("b22", 0.05 + k * 0.09), 0.48, pan=-0.5 + k * 0.11)
        add(sfx["cannon"], at("b23", 0.02), 0.82)
        add(synth_metal_hit(23), at("b23", 0.03), 0.74)

        # b24-b28：试图绕回老路被 85 分钟弹回撞击 + 纳什均衡锁死
        add(synth_metal_hit(25), at("b25", 0.16), 0.84, pan=0.4)
        add(sfx["drum"], at("b25", 0.16), 0.64, pan=0.4)
        add(synth_metal_hit(27), at("b27", 0.22), 0.76, pan=-0.3)

        # b29-b34：首尔清溪川拆除 6 车道高架爆破 + 城市提速 + 三大领域卡片
        add(synth_stamp_thud(29), at("b29", 0.10), 0.88, pan=-0.35)
        add(synth_paper_flip(30), at("b30", 0.06), 0.78)
        add(sfx["explosion"], at("b31", 0.12), 0.68)  # 拆除高架低频爆破
        add(sfx["drum"], at("b31", 0.14), 0.72)
        add(synth_bar_sweep(dur_of("b32") * 0.68, 200, 620, 32), at("b32", 0.05), 0.72)
        for i, pan in enumerate([-0.55, 0.0, 0.55]):
            add(pitch_shift(sfx["pop"], i * 2.5), at("b33", 0.10 + i * 0.16), 0.68, pan=pan)
            add(synth_glass_pluck(660 + i * 165, 0.20), at("b33", 0.12 + i * 0.16), 0.54, pan=pan)

    elif ep_id == "003-survivorship-bias":
        # 1943 瓦尔德档案 + 4 部位柱状图拉升锁定
        add(sfx["whoosh"], at("b05", 0.0), 0.62)
        add(synth_paper_flip(5), at("b05", 0.08), 0.80)
        add(synth_stamp_thud(6), at("b05", 0.14), 0.88, pan=-0.35)
        add(synth_bar_sweep(dur_of("b08") * 0.60, 180, 440, 8), at("b08", 0.10), 0.68)
        add(synth_metal_hit(81, 0.16), at("b08", 0.72), 0.64)
        add(synth_bar_sweep(dur_of("b09") * 0.60, 210, 490, 9), at("b09", 0.08), 0.66)
        add(synth_metal_hit(91, 0.16), at("b09", 0.70), 0.64)

        # b13-b18：200 架轰炸机起飞 + 36 发立体声金属弹孔高速打击机体！
        add(sfx["whoosh"], at("b13", 0.0), 0.66)
        add(synth_metal_hit(13), at("b13", 0.18), 0.76)
        rng_b = np.random.default_rng(1943)
        span14 = dur_of("b14") * 0.88
        for i in range(36):
            t_h = at("b14", 0.04) + (i / 35.0) * span14
            pan_h = float(rng_b.uniform(-0.78, 0.78))
            semi = float(rng_b.uniform(-4.0, 5.5))
            add(pitch_shift(synth_metal_hit(100 + i, 0.15), semi), t_h, 0.54, pan=pan_h)
            if i % 6 == 0:
                add(sfx["drum"], t_h, 0.42, pan=pan_h * 0.5)
        # b15-b16 继续零星弹着点余音
        for i in range(6):
            add(pitch_shift(synth_metal_hit(200 + i, 0.14), -1.5 + i), at("b15", 0.12 + i * 0.13), 0.46, pan=-0.5 + i * 0.2)
        # b17-b18：坠毁机被红叉抹除（重击 + 擦除扫频 + 炮击坠落）
        add(sfx["explosion"], at("b17", 0.10), 0.64)
        add(sfx["whoosh"], at("b18", 0.02), 0.74)
        add(sfx["cannon"], at("b18", 0.06), 0.78)
        add(synth_metal_hit(18), at("b18", 0.08), 0.80)

        # b21-b23：幽灵坠毁层显影 + 双发引擎厚重装甲板左右合拢锁死！
        add(sfx["sword"], at("b21", 0.04), 0.74)
        add(synth_metal_hit(221), at("b22", 0.14), 0.88, pan=-0.50)
        add(sfx["drum"], at("b22", 0.15), 0.72, pan=-0.50)
        add(synth_metal_hit(222), at("b22", 0.44), 0.88, pan=0.50)
        add(sfx["drum"], at("b22", 0.45), 0.72, pan=0.50)
        add(sfx["cannon"], at("b23", 0.02), 0.76)

        # b25-b34：现代三大误区卡片弹出 + 冰山水下分母低频重击
        for idx, (bid, pan) in enumerate([("b26", -0.55), ("b28", 0.0), ("b30", 0.55)]):
            add(pitch_shift(sfx["pop"], idx * 2.0), at(bid, 0.08), 0.68, pan=pan)
            add(synth_stamp_thud(260 + idx, 0.18), at(bid, 0.10), 0.62, pan=pan)
        add(sfx["whoosh"], at("b32", 0.04), 0.66)
        add(sfx["cannon"], at("b33", 0.02), 0.76)

    elif ep_id == "004-waiting-paradox":
        # 1966 费勒文献 + 时间轴拉扯
        add(sfx["whoosh"], at("b05", 0.0), 0.62)
        add(synth_paper_flip(5), at("b05", 0.08), 0.78)
        add(synth_stamp_thud(6), at("b05", 0.14), 0.88, pan=-0.35)
        add(synth_morph_sweep(dur_of("b09") * 0.72, 9), at("b09", 0.05), 0.74)
        add(sfx["drum"], at("b09", 0.74), 0.72)

        # b11：60 分钟均匀时间尺 6 辆公交准点落锤（左到右立体声）
        for i in range(6):
            pan_i = -0.65 + i * 0.26
            add(pitch_shift(sfx["tick"], i * 1.2), at("b11", 0.08 + i * 0.11), 0.58, pan=pan_i)
            add(synth_glass_pluck(523.25 * (1 + i * 0.08), 0.18), at("b11", 0.09 + i * 0.11), 0.52, pan=pan_i)

        # b13：刻度剧烈滑动变形为 2/18 分钟交替（拉伸扫频 + 撞击锁死）
        add(synth_morph_sweep(dur_of("b13") * 0.76, 13), at("b13", 0.06), 0.82)
        add(synth_metal_hit(13), at("b13", 0.80), 0.78)
        add(sfx["drum"], at("b13", 0.80), 0.68)

        # b16：40 位随机乘客如雨滴密集撞击时间轴！
        rng_w = np.random.default_rng(2018)
        span16 = dur_of("b16") * 0.88
        notes_w = [523.25, 587.33, 659.25, 783.99, 880.0, 1046.5]
        for i in range(36):
            t_d = at("b16", 0.04) + (i / 35.0) * span16
            pan_d = float(rng_w.uniform(-0.78, 0.78))
            add(synth_glass_pluck(notes_w[i % len(notes_w)], 0.15), t_d, 0.46, pan=pan_d)
            if i % 2 == 0:
                add(pitch_shift(sfx["pop"], float(rng_w.uniform(-2.5, 5.5))), t_d, 0.42, pan=pan_d)

        # b20-b24：泊松随机 10 分钟翻倍柱状飙升 + 公式揭晓
        add(synth_bar_sweep(dur_of("b20") * 0.52, 220, 640, 20), at("b20", 0.02), 0.72, pan=0.4)
        add(sfx["drum"], at("b20", 0.54), 0.74, pan=0.4)
        for i, pan in enumerate([-0.55, 0.0, 0.55]):
            add(pitch_shift(sfx["pop"], i * 2.0), at("b23", 0.08 + i * 0.15), 0.66, pan=pan)
            add(synth_line_snap(360 + i * 100, 920 + i * 120, 0.15), at("b23", 0.10 + i * 0.15), 0.56, pan=pan)

        # b26-b34：公交串车追尾重叠碰撞 + 西雅图 GPS 档案 + 日常场景
        add(synth_car_pass(0.42, 1.0, 27), at("b27", 0.14), 0.62)
        add(synth_car_pass(0.36, 1.0, 28), at("b28", 0.12), 0.68)
        add(sfx["cannon"], at("b29", 0.03), 0.80)  # 两辆公交首尾重叠串车撞击
        add(synth_metal_hit(29), at("b29", 0.04), 0.76)
        add(synth_paper_flip(30), at("b30", 0.07), 0.78)
        add(synth_stamp_thud(31), at("b30", 0.13), 0.86, pan=-0.35)
        add(sfx["pop"], at("b31", 0.10), 0.64, pan=-0.35)
        add(pitch_shift(sfx["pop"], 3.0), at("b31", 0.24), 0.64, pan=0.35)

    elif ep_id == "005-birthday-paradox":
        # 1939 冯·米塞斯文献 + 2014 世界杯 32 支球队 16 个金色 MATCH 连续火花点亮
        add(sfx["whoosh"], at("b05", 0.0), 0.62)
        add(synth_paper_flip(5), at("b05", 0.08), 0.80)
        add(synth_stamp_thud(6), at("b05", 0.14), 0.88, pan=-0.35)
        add(synth_stamp_thud(7), at("b07", 0.12), 0.85, pan=-0.35)
        for i in range(16):
            t_m = at("b09", 0.04) + i * (dur_of("b09") * 0.64 / 16.0)
            pan_m = -0.72 + (i % 8) * 0.20
            add(synth_glass_pluck(523.25 * (1.0 + i * 0.05), 0.17), t_m, 0.50, pan=pan_m)
            if i % 3 == 0:
                add(pitch_shift(sfx["pop"], i * 0.4), t_m, 0.38, pan=pan_m)
        add(sfx["drum"], at("b09", 0.72), 0.78)
        add(sfx["ding"], at("b09", 0.74), 0.68)

        # b11-b16：23 人圆环逐点点亮 + 22 条射线 + 253 条全配对星网爆发碰撞！
        for i in range(12):
            ang = i / 12.0 * 2 * math.pi
            add(pitch_shift(sfx["pop"], -2 + i * 0.5), at("b11", 0.08 + i * 0.065), 0.46, pan=math.sin(ang) * 0.65)
        for i in range(5):
            add(synth_line_snap(300 + i * 70, 880 + i * 80, 0.14), at("b12", 0.08 + i * 0.14), 0.58, pan=-0.5 + i * 0.25)
        span15 = dur_of("b15") * 0.88
        for i in range(38):
            u = i / 37.0
            add(
                pitch_shift(sfx["tick"], -2.0 + u * 11.0),
                at("b15", 0.04) + u * span15,
                0.42 + 0.18 * math.sin(math.pi * u),
                pan=math.sin(u * math.pi * 4.0) * 0.72,
            )
            if i % 7 == 0:
                add(synth_line_snap(420 + i * 18, 1080 + i * 20, 0.12), at("b15", 0.04) + u * span15, 0.44, pan=math.cos(u * math.pi * 4.0) * 0.6)
        add(sfx["sword"], at("b16", 0.01), 0.78)  # 金色同日碰撞线闪裂！
        add(sfx["cannon"], at("b16", 0.02), 0.74)

        # b21-b26：概率 S 曲线凌空拉升 + 23/50/70 关键刻度清脆锁死
        add(sfx["whoosh"], at("b21", 0.03), 0.62)
        add(synth_bar_sweep(dur_of("b22") * 0.82, 200, 740, 22), at("b22", 0.04), 0.76)
        add(synth_glass_pluck(880, 0.24), at("b23", 0.14), 0.66)
        add(synth_metal_hit(24, 0.16), at("b24", 0.04), 0.64)
        add(synth_glass_pluck(1174.66, 0.24), at("b25", 0.14), 0.68)

        # b27-b34：密码学生日攻击哈希撞库 + 256 位密钥机械锁升级
        add(sfx["whoosh"], at("b27", 0.0), 0.64)
        for k in range(6):
            add(synth_mech_click(280 + k, 2000 + k * 220), at("b28", 0.10 + k * 0.11), 0.48, pan=-0.5 + k * 0.2)
        add(sfx["cannon"], at("b29", 0.14), 0.80)
        add(synth_metal_hit(29), at("b29", 0.15), 0.88)  # 哈希碰撞撞击
        add(sfx["sword"], at("b30", 0.02), 0.72)
        add(synth_metal_hit(321), at("b32", 0.12), 0.78, pan=-0.3)  # 密钥升级锁死
        add(synth_metal_hit(322), at("b32", 0.28), 0.82, pan=0.3)

    # 通用 StepList (b35-b38) 阶梯上行弹入强化
    if "b35" in beats and "b38" in beats:
        for idx, (bid, semi, freq) in enumerate([("b36", 0.0, 587.33), ("b37", 2.0, 659.25), ("b38", 4.0, 783.99)]):
            if bid in beats:
                add(pitch_shift(sfx["pop"], semi), at(bid, 0.08), 0.66)
                add(synth_glass_pluck(freq, 0.24), at(bid, 0.10), 0.56)

    # 母带动态与响度校准
    master = master_level(master)

    raw_video = out_dir / f"{ep_id}_raw.mp4"
    final_mp4 = out_dir / f"{ep_id}.mp4"
    tmp_wav = out_dir / f"{ep_id}_sfx_tmp.wav"
    tmp_mp4 = out_dir / f"{ep_id}_mux_tmp.mp4"

    if raw_video.exists():
        src_video = raw_video
    elif final_mp4.exists():
        src_video = final_mp4
    else:
        raise FileNotFoundError(f"未找到视频源文件: {raw_video} 或 {final_mp4}")

    sf.write(tmp_wav, master, SR, subtype="PCM_16")
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", str(src_video),
            "-i", str(tmp_wav),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
            "-movflags", "+faststart", "-shortest",
            str(tmp_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    tmp_mp4.replace(final_mp4)
    raw_video.unlink(missing_ok=True)
    tmp_wav.unlink(missing_ok=True)

    # ffprobe 双流强校验（严禁无音轨交付）
    probe = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=codec_type,codec_name,channels,duration",
            "-of", "compact=p=0",
            str(final_mp4),
        ],
        text=True,
    ).strip()
    if "codec_type=audio" not in probe or "codec_type=video" not in probe:
        raise RuntimeError(f"成片双流校验失败 ({final_mp4}):\n{probe}")

    rms_db = 20.0 * math.log10(float(np.sqrt(np.mean(master ** 2))) + 1e-12)
    peak_db = 20.0 * math.log10(float(np.max(np.abs(master))) + 1e-12)
    print(f"[{ep_id}] SFX OK | Cues={cues} | Peak={peak_db:.2f}dB | RMS={rms_db:.2f}dB | Size={final_mp4.stat().st_size/1e6:.2f}MB")


if __name__ == "__main__":
    targets = sys.argv[1:]
    if not targets:
        print("用法: python3 scripts/build_sfx.py <ep_id> [<ep_id2> ...]")
        sys.exit(1)
    for ep in targets:
        build_episode_sfx(ep)
