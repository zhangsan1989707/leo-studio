#!/opt/homebrew/bin/python3.13
"""
第 002–005 期纯音效轨道批量生成与无损封装脚本（零 BGM、零配音）。
针对每期的具体画面动效（车流/捷径锁死、二战轰炸机弹孔/装甲锁定、公交时间尺落点/串车、23人253对连线/概率曲线/生日攻击）
精确读取各自 timing.json，合成并混入帧级对齐的立体声拟音与碰撞打击音效，
最终输出每期唯一一个可直接上传抖音/视频号的纯音效版 MP4，并清理中间静音视频与临时 WAV。
"""

from __future__ import annotations

import json
import math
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


def load_sfx(name: str) -> np.ndarray:
    data, sr = sf.read(SFX_DIR / f"{name}.wav", dtype="float64", always_2d=True)
    if data.shape[1] == 1:
        data = np.repeat(data, 2, axis=1)
    if sr != SR:
        n_out = int(round(len(data) * SR / sr))
        data = signal.resample(data, n_out, axis=0)
    return data


def pan_stereo(audio: np.ndarray, pan: float = 0.0) -> np.ndarray:
    pan = float(np.clip(pan, -1.0, 1.0))
    angle = (pan + 1.0) * math.pi / 4.0
    gl, gr = math.cos(angle), math.sin(angle)
    if audio.ndim == 1:
        return np.column_stack([audio * gl, audio * gr])
    out = audio.copy()
    out[:, 0] *= gl * math.sqrt(2.0) * 0.7 + 0.3
    out[:, 1] *= gr * math.sqrt(2.0) * 0.7 + 0.3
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
# 程序化纪录片拟音库
# ---------------------------------------------------------------------------
def synth_paper_flip(seed: int = 1, dur: float = 0.42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    noise = rng.standard_normal(n)
    crisp = signal.sosfilt(signal.butter(3, [1600, 6500], "bandpass", fs=SR, output="sos"), noise)
    body = signal.sosfilt(signal.butter(2, [220, 900], "bandpass", fs=SR, output="sos"), noise)
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.4 * np.exp(-t * 4.5)
    snap = np.exp(-((t - dur * 0.62) / 0.022) ** 2)
    sig = crisp * (env * 0.55 + snap * 0.65) + body * env * 0.45
    return sig / (np.max(np.abs(sig)) + 1e-9) * 0.85


def synth_stamp_thud(seed: int = 2, dur: float = 0.28) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    freq = 48.0 + 95.0 * np.exp(-t * 42.0)
    thump = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 18.0)
    click = signal.sosfilt(signal.butter(3, [700, 2800], "bandpass", fs=SR, output="sos"), rng.standard_normal(n)) * np.exp(-t * 65.0)
    sig = thump * 0.9 + click * 0.75
    return sig / (np.max(np.abs(sig)) + 1e-9) * 0.92


def synth_glass_pluck(freq: float = 880.0, dur: float = 0.24) -> np.ndarray:
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    env = (1.0 - np.exp(-t * 320.0)) * np.exp(-t * 16.0)
    sig = (
        np.sin(2 * np.pi * freq * t) * 0.68
        + np.sin(2 * np.pi * freq * 2.0 * t) * 0.22 * np.exp(-t * 25.0)
        + np.sin(2 * np.pi * freq * 3.01 * t) * 0.10 * np.exp(-t * 40.0)
    ) * env
    return sig / (np.max(np.abs(sig)) + 1e-9) * 0.80


def synth_line_snap(f0: float = 340.0, f1: float = 920.0, dur: float = 0.16) -> np.ndarray:
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    f = f0 + (f1 - f0) * (t / dur) ** 1.5
    glide = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * t / dur) * 0.55
    lock_t = dur * 0.82
    lock = np.sin(2 * np.pi * f1 * 1.5 * (t - lock_t)) * np.exp(-((t - lock_t) / 0.012) ** 2) * 0.7
    sig = glide + lock
    return sig / (np.max(np.abs(sig)) + 1e-9) * 0.78


def synth_bar_sweep(dur: float = 1.4, f0: float = 180.0, f1: float = 540.0, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    u = t / dur
    eased = 1.0 - (1.0 - u) ** 2.2
    phase = 2 * np.pi * np.cumsum(f0 + (f1 - f0) * eased) / SR
    tone = (np.sin(phase) * 0.6 + np.sin(phase * 2.0) * 0.2) * np.sin(np.pi * u) ** 0.7
    air = signal.sosfilt(signal.butter(2, [500, 2600], "bandpass", fs=SR, output="sos"), rng.standard_normal(n)) * np.sin(np.pi * u) * 0.22
    sig = tone + air
    return sig / (np.max(np.abs(sig)) + 1e-9) * 0.65


def synth_metal_hit(seed: int = 3, dur: float = 0.22) -> np.ndarray:
    """金属弹孔/装甲撞击声（适合二战轰炸机弹着点与装甲锁定）。"""
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    clang = (
        np.sin(2 * np.pi * 1180 * t) * 0.45
        + np.sin(2 * np.pi * 1890 * t) * 0.35
        + np.sin(2 * np.pi * 2740 * t) * 0.20
    ) * np.exp(-t * 28.0)
    impact = np.sin(2 * np.pi * (62 + 120 * np.exp(-t * 50)) * t) * np.exp(-t * 24.0) * 0.75
    grit = signal.sosfilt(signal.butter(3, [1200, 5000], "bandpass", fs=SR, output="sos"), rng.standard_normal(n)) * np.exp(-t * 55.0) * 0.5
    sig = clang + impact + grit
    return sig / (np.max(np.abs(sig)) + 1e-9) * 0.88


def synth_morph_sweep(dur: float = 1.8, seed: int = 11) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    u = t / dur
    noise = rng.standard_normal(n)
    w_l = signal.sosfilt(signal.butter(2, [280, 1200], "bandpass", fs=SR, output="sos"), noise) * (1.0 - u * 0.55)
    w_h = signal.sosfilt(signal.butter(2, [1400, 4800], "bandpass", fs=SR, output="sos"), noise) * (u ** 1.1)
    env = np.sin(np.pi * u) ** 0.85
    chord = (np.sin(2 * np.pi * np.cumsum(261.63 * (1 + 0.5 * u)) / SR) + 0.55 * np.sin(2 * np.pi * np.cumsum(392.0 * (1 + 0.33 * u)) / SR)) * env * 0.35
    sig = (w_l * 0.45 + w_h * 0.35) * env + chord
    st = np.column_stack([sig * (0.65 + 0.35 * np.cos(np.pi * u)), sig * (0.65 - 0.35 * np.cos(np.pi * u))])
    return st / (np.max(np.abs(st)) + 1e-9) * 0.72


def build_episode_sfx(ep_id: str) -> None:
    ep_dir = ENG_DIR / "episodes" / ep_id
    out_dir = ENG_DIR / "out" / ep_id
    timing = json.loads((ep_dir / "timing.json").read_text(encoding="utf-8"))
    total_sec = float(timing["totalSec"])
    beats = {b["id"]: b for b in timing["beats"]}

    def at(bid: str, frac: float = 0.0) -> float:
        b = beats[bid]
        return float(b["startSec"]) + float(b["durationSec"]) * frac

    def dur_of(bid: str) -> float:
        return float(beats[bid]["durationSec"])

    sfx = {k: load_sfx(k) for k in ["whoosh", "swoosh", "hit", "subdrop", "pop", "tick", "ding", "chime", "riser"]}
    master = np.zeros((int(round(total_sec * SR)), 2), dtype=np.float64)
    cues = 0

    def add(clip: np.ndarray, t_sec: float, gain: float, pan: float = 0.0) -> None:
        nonlocal cues
        place(master, clip, t_sec, gain=gain, pan=pan)
        cues += 1

    # ---------------- 通用开篇 & 片名卡 & 结尾清单 ----------------
    add(sfx["swoosh"], at("b01", 0.02), 0.42)
    add(synth_glass_pluck(587.33, 0.28), at("b01", 0.18), 0.40, pan=-0.4)
    add(sfx["tick"], at("b02", 0.0), 0.32)
    add(sfx["ding"], at("b03", 0.10), 0.48)
    add(sfx["riser"], at("b04", 0.0) - 0.62, 0.50)
    add(sfx["hit"], at("b04", 0.0), 0.80)
    add(sfx["subdrop"], at("b04", 0.0), 0.62)
    add(sfx["chime"], at("b04", 0.04), 0.52)

    # 通用 StepList (b35-b38) & 结尾 (b39-b40)
    add(sfx["whoosh"], at("b35", 0.0), 0.54)
    add(sfx["pop"], at("b35", 0.10), 0.50)
    for idx, (bid, semi, freq) in enumerate([("b36", 0.0, 587.33), ("b37", 2.0, 659.25), ("b38", 4.0, 783.99)], start=1):
        add(sfx["swoosh"], at(bid, 0.0), 0.42)
        add(pitch_shift(sfx["pop"], semi), at(bid, 0.08), 0.58)
        add(synth_glass_pluck(freq, 0.26), at(bid, 0.10), 0.44)
    add(sfx["whoosh"], at("b39", 0.0), 0.46)
    for i, f in enumerate([523.25, 659.25, 783.99, 1046.5]):
        add(synth_glass_pluck(f, 0.34), at("b39", 0.14 + i * 0.16), 0.42, pan=-0.45 + i * 0.3)
    add(sfx["chime"], at("b40", 0.04), 0.72)
    add(sfx["subdrop"], at("b40", 0.02), 0.42)

    # ---------------- 各期专属画面拟音与碰撞打击 ----------------
    if ep_id == "002-braess-paradox":
        # 1968 文献 + 1990 纽约 42 街
        add(sfx["whoosh"], at("b05", 0.0), 0.52)
        add(synth_paper_flip(5), at("b05", 0.08), 0.72, pan=-0.1)
        add(synth_stamp_thud(6), at("b05", 0.12), 0.85, pan=-0.35)
        add(sfx["tick"], at("b06", 0.0), 0.32)
        add(sfx["ding"], at("b07", 0.12), 0.40)
        add(sfx["swoosh"], at("b08", 0.05), 0.50)
        add(synth_stamp_thud(8), at("b08", 0.12), 0.80, pan=-0.35)
        add(synth_metal_hit(9), at("b09", 0.14), 0.65)  # 42 街封闭落闸
        add(sfx["hit"], at("b10", 0.04), 0.74)
        add(sfx["ding"], at("b10", 0.10), 0.52)

        # 4 节点布雷斯路网模型 (b11-b28)
        add(sfx["whoosh"], at("b11", 0.0), 0.55)
        for i, pan in enumerate([-0.55, 0.0, 0.0, 0.55]):
            add(pitch_shift(sfx["pop"], i * 2.0), at("b11", 0.08 + i * 0.09), 0.52, pan=pan)
        add(synth_line_snap(320, 740, 0.18), at("b12", 0.08), 0.50, pan=-0.3)
        add(synth_line_snap(360, 820, 0.18), at("b12", 0.22), 0.50, pan=0.3)
        add(sfx["tick"], at("b13", 0.08), 0.45)
        add(sfx["tick"], at("b14", 0.08), 0.45)
        for k in range(6):
            add(pitch_shift(sfx["tick"], k * 0.8), at("b15", 0.10 + k * 0.12), 0.28, pan=-0.4 if k % 2 == 0 else 0.4)
        add(sfx["hit"], at("b16", 0.02), 0.74)
        add(sfx["ding"], at("b16", 0.06), 0.50)

        # b17-b18 捷径贯通
        add(synth_bar_sweep(dur_of("b17") * 0.65, 220, 680, 17), at("b17", 0.08), 0.62)
        add(synth_metal_hit(18), at("b17", 0.74), 0.72)  # 高架合龙碰撞
        add(sfx["ding"], at("b18", 0.10), 0.48)
        # b19-b20 首位金车飞驰 -> 40 分钟立省 25 分钟
        add(sfx["swoosh"], at("b19", 0.08), 0.55)
        add(synth_glass_pluck(880, 0.22), at("b19", 0.42), 0.50)
        add(synth_glass_pluck(1174.66, 0.22), at("b19", 0.74), 0.50)
        add(sfx["hit"], at("b20", 0.02), 0.76)
        add(sfx["chime"], at("b20", 0.06), 0.54)
        # b21-b23 全员涌入捷径 -> 飙红 80 分钟
        add(synth_morph_sweep(dur_of("b21") * 0.8, 21), at("b21", 0.10), 0.68)
        for k in range(8):
            add(pitch_shift(sfx["tick"], -3 + k * 1.0), at("b22", 0.06 + k * 0.10), 0.34)
        add(sfx["riser"], at("b23", 0.0) - 0.55, 0.50)
        add(sfx["hit"], at("b23", 0.02), 0.85)
        add(sfx["subdrop"], at("b23", 0.02), 0.68)
        # b24-b28 对比与纳什均衡锁死
        add(sfx["swoosh"], at("b24", 0.05), 0.45, pan=-0.5)
        add(sfx["pop"], at("b24", 0.18), 0.48, pan=-0.5)
        add(synth_metal_hit(25), at("b25", 0.18), 0.68, pan=0.35)  # 尝试绕回被弹回
        add(sfx["tick"], at("b26", 0.08), 0.40)
        add(sfx["riser"], at("b28", 0.0) - 0.55, 0.48)
        add(sfx["hit"], at("b28", 0.02), 0.82)
        add(sfx["chime"], at("b28", 0.06), 0.55)

        # b29-b34 首尔清溪川 + 多领域联动
        add(sfx["whoosh"], at("b29", 0.0), 0.54)
        add(synth_stamp_thud(29), at("b29", 0.12), 0.84, pan=-0.35)
        add(synth_paper_flip(30), at("b30", 0.06), 0.72)
        add(sfx["swoosh"], at("b31", 0.08), 0.50)
        add(synth_bar_sweep(dur_of("b32") * 0.65, 190, 540, 32), at("b32", 0.05), 0.62)
        add(sfx["hit"], at("b32", 0.70), 0.78)
        add(sfx["ding"], at("b32", 0.74), 0.52)
        for i, pan in enumerate([-0.5, 0.0, 0.5]):
            add(pitch_shift(sfx["pop"], i * 2.5), at("b33", 0.12 + i * 0.14), 0.54, pan=pan)
        add(sfx["tick"], at("b34", 0.08), 0.36)

    elif ep_id == "003-survivorship-bias":
        # 1943 瓦尔德档案与 4 部位柱状图
        add(sfx["whoosh"], at("b05", 0.0), 0.52)
        add(synth_paper_flip(5), at("b05", 0.08), 0.72)
        add(synth_stamp_thud(6), at("b05", 0.12), 0.86, pan=-0.35)
        add(sfx["tick"], at("b06", 0.0), 0.32)
        add(sfx["ding"], at("b07", 0.12), 0.40)
        add(sfx["swoosh"], at("b08", 0.06), 0.50)
        add(synth_bar_sweep(dur_of("b08") * 0.55, 180, 420, 8), at("b08", 0.15), 0.55)
        add(synth_bar_sweep(dur_of("b09") * 0.55, 200, 460, 9), at("b09", 0.08), 0.52)
        add(sfx["hit"], at("b10", 0.04), 0.76)
        add(sfx["ding"], at("b10", 0.10), 0.56)
        add(sfx["tick"], at("b11", 0.08), 0.38)
        add(sfx["hit"], at("b12", 0.02), 0.72)
        add(sfx["subdrop"], at("b12", 0.02), 0.52)

        # b13-b24 轰炸机 200 架次弹孔撞击模拟
        add(sfx["whoosh"], at("b13", 0.0), 0.56)
        add(synth_metal_hit(13), at("b13", 0.18), 0.62)
        # b14 密集炮火金属弹着点碰撞声（22 个错落立体声弹着点）
        rng_b = np.random.default_rng(1943)
        span14 = dur_of("b14") * 0.86
        for i in range(22):
            t_h = at("b14", 0.05) + (i / 21.0) * span14
            pan_h = float(rng_b.uniform(-0.7, 0.7))
            add(pitch_shift(synth_metal_hit(100 + i, 0.14), float(rng_b.uniform(-3, 5))), t_h, 0.32, pan=pan_h)
        add(sfx["tick"], at("b15", 0.0), 0.30)
        add(sfx["ding"], at("b16", 0.10), 0.46)
        add(sfx["subdrop"], at("b17", 0.08), 0.62)
        # b18 抹掉坠毁机 -> 清晰擦除扫频 + 撞击
        add(sfx["whoosh"], at("b18", 0.04), 0.65)
        add(sfx["hit"], at("b18", 0.08), 0.78)
        add(sfx["tick"], at("b19", 0.08), 0.36)
        add(sfx["ding"], at("b20", 0.10), 0.46)
        # b21 幽灵坠毁层显影
        add(sfx["riser"], at("b21", 0.0) - 0.55, 0.52)
        add(sfx["hit"], at("b21", 0.02), 0.84)
        add(sfx["subdrop"], at("b21", 0.02), 0.66)
        # b22-b23 双发引擎装甲盾金属锁死！
        add(synth_metal_hit(22), at("b22", 0.16), 0.72, pan=-0.35)
        add(synth_metal_hit(23), at("b22", 0.34), 0.72, pan=0.35)
        add(sfx["hit"], at("b23", 0.02), 0.82)
        add(sfx["chime"], at("b23", 0.08), 0.55)
        add(sfx["swoosh"], at("b24", 0.05), 0.48)
        add(sfx["ding"], at("b24", 0.16), 0.52)

        # b25-b34 现代三大场景 + 冰山分母
        add(sfx["whoosh"], at("b25", 0.0), 0.52)
        add(sfx["pop"], at("b26", 0.08), 0.56, pan=-0.5)
        add(sfx["hit"], at("b27", 0.02), 0.74)
        add(pitch_shift(sfx["pop"], 2.0), at("b28", 0.08), 0.56, pan=0.0)
        add(sfx["swoosh"], at("b29", 0.12), 0.42)
        add(pitch_shift(sfx["pop"], 4.0), at("b30", 0.08), 0.56, pan=0.5)
        add(sfx["hit"], at("b31", 0.02), 0.76)
        add(sfx["whoosh"], at("b32", 0.04), 0.54)
        add(sfx["hit"], at("b33", 0.02), 0.82)
        add(sfx["subdrop"], at("b33", 0.02), 0.60)
        add(sfx["tick"], at("b34", 0.08), 0.32)

    elif ep_id == "004-waiting-paradox":
        # 1966 费勒文献 + 时间轴拉扯
        add(sfx["whoosh"], at("b05", 0.0), 0.52)
        add(synth_paper_flip(5), at("b05", 0.08), 0.72)
        add(synth_stamp_thud(6), at("b05", 0.12), 0.85, pan=-0.35)
        add(sfx["tick"], at("b06", 0.0), 0.32)
        add(sfx["ding"], at("b07", 0.12), 0.40)
        add(sfx["swoosh"], at("b08", 0.06), 0.48)
        add(synth_morph_sweep(dur_of("b09") * 0.7, 9), at("b09", 0.05), 0.66)
        add(sfx["hit"], at("b09", 0.72), 0.72)

        # b10-b25 60分钟时间尺 + 40位乘客随机落点 + 公式
        add(sfx["whoosh"], at("b10", 0.0), 0.54)
        for i in range(6):
            add(pitch_shift(sfx["tick"], i * 1.0), at("b11", 0.08 + i * 0.09), 0.42, pan=-0.6 + i * 0.24)
        add(sfx["ding"], at("b12", 0.10), 0.50, pan=0.5)
        # b13 刻度滑动变形为 2/18 交替
        add(synth_morph_sweep(dur_of("b13") * 0.75, 13), at("b13", 0.08), 0.72)
        add(synth_stamp_thud(14), at("b13", 0.82), 0.60)
        add(sfx["tick"], at("b14", 0.08), 0.34)
        add(sfx["tick"], at("b15", 0.08), 0.34)
        # b16 40 颗随机乘客光点如雨滴般落到时间轴上碰撞
        rng_w = np.random.default_rng(2018)
        span16 = dur_of("b16") * 0.86
        notes_w = [523.25, 587.33, 659.25, 783.99, 880.0, 1046.5]
        for i in range(24):
            t_d = at("b16", 0.05) + (i / 23.0) * span16
            pan_d = float(rng_w.uniform(-0.75, 0.75))
            add(synth_glass_pluck(notes_w[i % len(notes_w)], 0.15), t_d, 0.28, pan=pan_d)
            if i % 3 == 0:
                add(pitch_shift(sfx["pop"], float(rng_w.uniform(-2, 5))), t_d, 0.24, pan=pan_d)
        add(sfx["ding"], at("b17", 0.12), 0.48)
        add(sfx["tick"], at("b18", 0.10), 0.40)
        add(sfx["hit"], at("b19", 0.02), 0.78)
        add(sfx["subdrop"], at("b19", 0.02), 0.58)
        add(synth_bar_sweep(dur_of("b20") * 0.45, 220, 560, 20), at("b20", 0.02), 0.56, pan=0.4)
        add(sfx["hit"], at("b20", 0.46), 0.78, pan=0.4)
        add(sfx["riser"], at("b22", 0.0) - 0.55, 0.50)
        add(sfx["hit"], at("b22", 0.02), 0.84)
        add(sfx["subdrop"], at("b22", 0.02), 0.64)
        for i, pan in enumerate([-0.5, 0.0, 0.5]):
            add(pitch_shift(sfx["pop"], i * 2.0), at("b23", 0.08 + i * 0.12), 0.50, pan=pan)
        add(sfx["riser"], at("b24", 0.0) - 0.50, 0.45)
        add(sfx["hit"], at("b24", 0.04), 0.78)
        add(sfx["chime"], at("b24", 0.08), 0.60)
        add(sfx["ding"], at("b25", 0.08), 0.54)

        # b26-b34 公交串车追尾碰撞 + 西雅图实测 + 日常卡片
        add(sfx["whoosh"], at("b26", 0.0), 0.52)
        add(sfx["tick"], at("b27", 0.10), 0.38)
        add(sfx["swoosh"], at("b28", 0.10), 0.50)
        add(sfx["hit"], at("b29", 0.04), 0.80)  # 两车串车重叠撞击
        add(sfx["subdrop"], at("b29", 0.04), 0.58)
        add(sfx["whoosh"], at("b30", 0.0), 0.52)
        add(synth_paper_flip(30), at("b30", 0.08), 0.70)
        add(synth_stamp_thud(31), at("b30", 0.12), 0.82, pan=-0.35)
        add(sfx["pop"], at("b31", 0.10), 0.52, pan=-0.35)
        add(pitch_shift(sfx["pop"], 3.0), at("b31", 0.22), 0.52, pan=0.35)
        add(sfx["ding"], at("b32", 0.10), 0.45, pan=-0.35)
        add(sfx["tick"], at("b33", 0.08), 0.34)
        add(sfx["hit"], at("b34", 0.02), 0.74, pan=0.35)

    elif ep_id == "005-birthday-paradox":
        # 1939 文献 + 2014 世界杯 32 队亮起 16 个 MATCH
        add(sfx["whoosh"], at("b05", 0.0), 0.52)
        add(synth_paper_flip(5), at("b05", 0.08), 0.72)
        add(synth_stamp_thud(6), at("b05", 0.12), 0.85, pan=-0.35)
        add(sfx["tick"], at("b06", 0.0), 0.32)
        add(sfx["whoosh"], at("b07", 0.0), 0.54)
        add(synth_stamp_thud(7), at("b07", 0.12), 0.82, pan=-0.35)
        add(sfx["pop"], at("b08", 0.08), 0.48)
        # b09: 16 个金色 MATCH 连续清脆点亮 + 落地重击
        for i in range(16):
            t_m = at("b09", 0.05) + i * (dur_of("b09") * 0.62 / 16.0)
            add(synth_glass_pluck(523.25 * (1.0 + i * 0.045), 0.16), t_m, 0.28, pan=-0.65 + (i % 8) * 0.18)
        add(sfx["hit"], at("b09", 0.72), 0.78)
        add(sfx["ding"], at("b10", 0.08), 0.45)

        # b11-b26 23人圆环 + 22 射线 vs 253 全配对星网 + 概率曲线
        add(sfx["whoosh"], at("b11", 0.0), 0.54)
        add(synth_line_snap(320, 720, 0.22), at("b12", 0.10), 0.52)
        add(sfx["tick"], at("b13", 0.10), 0.45, pan=-0.5)
        add(sfx["tick"], at("b14", 0.08), 0.38)
        # b15: 253 条细白连线爆发织网
        span15 = dur_of("b15") * 0.86
        for i in range(26):
            u = i / 25.0
            add(pitch_shift(sfx["tick"], -2.0 + u * 9.0), at("b15", 0.05) + u * span15, 0.26 + 0.12 * math.sin(math.pi * u), pan=math.sin(u * math.pi * 3) * 0.65)
        add(sfx["hit"], at("b16", 0.02), 0.82)
        add(sfx["subdrop"], at("b16", 0.02), 0.62)
        add(sfx["chime"], at("b16", 0.06), 0.50)  # 金色碰撞线闪亮
        add(sfx["tick"], at("b17", 0.08), 0.36)
        add(sfx["tick"], at("b18", 0.08), 0.36)
        add(sfx["tick"], at("b19", 0.08), 0.42)
        add(sfx["hit"], at("b20", 0.02), 0.82)
        add(sfx["ding"], at("b20", 0.06), 0.58)

        # b21-b26 概率 S 曲线拉升
        add(sfx["whoosh"], at("b21", 0.04), 0.52)
        add(synth_bar_sweep(dur_of("b22") * 0.80, 200, 680, 22), at("b22", 0.05), 0.65)
        add(synth_glass_pluck(880, 0.24), at("b23", 0.14), 0.50)
        add(sfx["hit"], at("b24", 0.02), 0.78)
        add(sfx["ding"], at("b24", 0.06), 0.52)
        add(synth_glass_pluck(1174.66, 0.24), at("b25", 0.14), 0.50)
        add(sfx["riser"], at("b26", 0.0) - 0.52, 0.48)
        add(sfx["hit"], at("b26", 0.02), 0.82)
        add(sfx["chime"], at("b26", 0.06), 0.60)

        # b27-b34 密码学生日攻击
        add(sfx["whoosh"], at("b27", 0.0), 0.54)
        add(sfx["tick"], at("b28", 0.08), 0.38)
        add(synth_metal_hit(29), at("b29", 0.16), 0.70)  # 哈希碰撞撞击
        add(sfx["hit"], at("b30", 0.02), 0.82)
        add(sfx["subdrop"], at("b30", 0.02), 0.62)
        add(sfx["pop"], at("b31", 0.10), 0.52)
        add(synth_metal_hit(32), at("b32", 0.14), 0.60)  # 密钥锁升级
        add(sfx["tick"], at("b33", 0.08), 0.34)
        add(sfx["hit"], at("b34", 0.02), 0.74)

    # 母带轻度软限幅，保留 -1.5 dBFS 干净峰值余量
    if float(np.max(np.abs(master))) > 0:
        master = np.tanh(master * 1.15) / np.tanh(1.15)
        target_peak = 10.0 ** (-1.5 / 20.0)
        master *= target_peak / (float(np.max(np.abs(master))) + 1e-12)

    fi, fo = int(0.03 * SR), int(0.25 * SR)
    master[:fi] *= np.linspace(0, 1, fi)[:, None]
    master[-fo:] *= np.linspace(1, 0, fo)[:, None]

    raw_video = out_dir / f"{ep_id}_raw.mp4"
    tmp_wav = out_dir / f"{ep_id}_sfx_tmp.wav"
    final_mp4 = out_dir / f"{ep_id}.mp4"

    sf.write(tmp_wav, master, SR, subtype="PCM_16")
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", str(raw_video),
            "-i", str(tmp_wav),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
            "-movflags", "+faststart", "-shortest",
            str(final_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    # 清理临时静音视频和 WAV，确保交付目录里每期只有一个最终纯音效 MP4
    raw_video.unlink(missing_ok=True)
    tmp_wav.unlink(missing_ok=True)

    rms_db = 20.0 * math.log10(float(np.sqrt(np.mean(master**2))) + 1e-12)
    peak_db = 20.0 * math.log10(float(np.max(np.abs(master))) + 1e-12)
    print(f"[{ep_id}] OK | Cues={cues} | Peak={peak_db:.2f}dB | RMS={rms_db:.2f}dB | Size={final_mp4.stat().st_size/1e6:.2f}MB | {final_mp4}")


if __name__ == "__main__":
    targets = sys.argv[1:] or [
        "002-braess-paradox",
        "003-survivorship-bias",
        "004-waiting-paradox",
        "005-birthday-paradox",
    ]
    for ep in targets:
        build_episode_sfx(ep)
