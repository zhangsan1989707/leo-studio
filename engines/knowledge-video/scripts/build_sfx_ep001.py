#!/opt/homebrew/bin/python3.13
"""
第 001 期《为什么你总觉得朋友比你受欢迎？》纯音效轨道生成与封装脚本（无 BGM、无配音）。
读取 timing.json 的逐句精确时间戳与 Remotion 画面动效相位，
结合 public/sfx/ 现有无版权素材与程序化拟音（翻纸、盖章、节点碰撞、连线锁定、进度条充能、曲线绘制、磁吸变形等），
输出帧级对齐的纯音效立体声轨，并无损封装至 MP4。
"""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from typing import Callable

import numpy as np
import soundfile as sf
from scipy import signal

SR = 44100
REPO_ROOT = Path("/Users/USER/project/leo-studio")
SFX_DIR = REPO_ROOT / "public" / "sfx"
EP_DIR = REPO_ROOT / "engines" / "knowledge-video" / "episodes" / "001-friendship-paradox"
OUT_DIR = REPO_ROOT / "engines" / "knowledge-video" / "out" / "001-friendship-paradox"

TIMING_PATH = EP_DIR / "timing.json"
VIDEO_IN = OUT_DIR / "001-friendship-paradox.mp4"
WAV_OUT = OUT_DIR / "001-friendship-paradox_纯音效.wav"
VIDEO_OUT = OUT_DIR / "001-friendship-paradox_纯音效版.mp4"


# ---------------------------------------------------------------------------
# 基础音频工具
# ---------------------------------------------------------------------------
def load_sfx(name: str) -> np.ndarray:
    """加载 public/sfx/ 中的立体声 WAV，统一采样率为 44100Hz float64 (N, 2)。"""
    data, sr = sf.read(SFX_DIR / f"{name}.wav", dtype="float64", always_2d=True)
    if data.shape[1] == 1:
        data = np.repeat(data, 2, axis=1)
    if sr != SR:
        n_out = int(round(len(data) * SR / sr))
        data = signal.resample(data, n_out, axis=0)
    return data


def pan_stereo(mono_or_stereo: np.ndarray, pan: float = 0.0) -> np.ndarray:
    """等功率声像定位：pan in [-1.0 (极左), +1.0 (极右)]。"""
    pan = float(np.clip(pan, -1.0, 1.0))
    angle = (pan + 1.0) * math.pi / 4.0
    gl, gr = math.cos(angle), math.sin(angle)
    if mono_or_stereo.ndim == 1:
        return np.column_stack([mono_or_stereo * gl, mono_or_stereo * gr])
    # 立体声素材做温和偏向
    out = mono_or_stereo.copy()
    out[:, 0] *= gl * math.sqrt(2.0) * 0.7 + 0.3
    out[:, 1] *= gr * math.sqrt(2.0) * 0.7 + 0.3
    return out


def pitch_shift_resample(audio: np.ndarray, semitones: float) -> np.ndarray:
    """通过重采样微调音高（同时微调时长，适合短促打击/拟音变化）。"""
    if abs(semitones) < 1e-4:
        return audio
    ratio = 2.0 ** (semitones / 12.0)
    n_out = max(16, int(round(len(audio) / ratio)))
    return signal.resample(audio, n_out, axis=0)


def place(buf: np.ndarray, clip: np.ndarray, t_sec: float, gain: float = 1.0, pan: float = 0.0) -> None:
    """将音效片段混入主立体声缓冲区的精确时间点。"""
    if t_sec < 0:
        return
    start = int(round(t_sec * SR))
    if start >= len(buf):
        return
    st = pan_stereo(clip, pan) * gain
    end = min(len(buf), start + len(st))
    buf[start:end] += st[: end - start]


# ---------------------------------------------------------------------------
# 程序化纪录片拟音合成（100% 确定性、零版权风险）
# ---------------------------------------------------------------------------
def synth_paper_flip(seed: int = 1, dur: float = 0.42) -> np.ndarray:
    """档案文献翻页/滑入拟音：高频纸张摩擦 + 中频柔和空气推力。"""
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    noise = rng.standard_normal(n)
    # 纸张纤维摩擦带通 (1.6kHz - 6.5kHz)
    sos_hi = signal.butter(3, [1600, 6500], btype="bandpass", fs=SR, output="sos")
    crisp = signal.sosfilt(sos_hi, noise)
    # 纸张挥动低中频空气感 (220Hz - 900Hz)
    sos_mid = signal.butter(2, [220, 900], btype="bandpass", fs=SR, output="sos")
    body = signal.sosfilt(sos_mid, noise)
    env1 = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.4 * np.exp(-t * 4.5)
    # 纸页落定瞬态微响
    snap_t = dur * 0.62
    snap_env = np.exp(-((t - snap_t) / 0.022) ** 2)
    sig = crisp * (env1 * 0.55 + snap_env * 0.65) + body * env1 * 0.45
    sig /= np.max(np.abs(sig)) + 1e-9
    return sig * 0.85


def synth_stamp_thud(seed: int = 2, dur: float = 0.28) -> np.ndarray:
    """年份印章落地盖印声：厚实木柄撞击 + 干脆油墨压纸瞬态。"""
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    # 135Hz -> 48Hz 瞬时低频冲击
    freq = 48.0 + 95.0 * np.exp(-t * 42.0)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    thump = np.sin(phase) * np.exp(-t * 18.0)
    # 木质/桌面清脆敲击瞬态 (700-2800Hz)
    click_noise = rng.standard_normal(n)
    sos = signal.butter(3, [700, 2800], btype="bandpass", fs=SR, output="sos")
    click = signal.sosfilt(sos, click_noise) * np.exp(-t * 65.0)
    sig = thump * 0.9 + click * 0.75
    sig /= np.max(np.abs(sig)) + 1e-9
    return sig * 0.92


def synth_glass_pluck(freq: float = 880.0, dur: float = 0.24) -> np.ndarray:
    """清脆玻璃/星点碰撞音：适合节点出现、星群闪烁、连线端点锁定。"""
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    env = (1.0 - np.exp(-t * 320.0)) * np.exp(-t * 16.0)
    sig = (
        np.sin(2 * np.pi * freq * t) * 0.68
        + np.sin(2 * np.pi * freq * 2.0 * t) * 0.22 * np.exp(-t * 25.0)
        + np.sin(2 * np.pi * freq * 3.01 * t) * 0.10 * np.exp(-t * 40.0)
    ) * env
    sig /= np.max(np.abs(sig)) + 1e-9
    return sig * 0.8


def synth_line_snap(freq_start: float = 340.0, freq_end: float = 920.0, dur: float = 0.16) -> np.ndarray:
    """连线拉出并磁吸锁定的声效：短促上滑气流 + 末尾清脆锁扣声。"""
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    f = freq_start + (freq_end - freq_start) * (t / dur) ** 1.5
    phase = 2 * np.pi * np.cumsum(f) / SR
    glide = np.sin(phase) * np.sin(np.pi * t / dur) * 0.55
    # 末尾锁定清脆瞬态
    lock_t = dur * 0.82
    lock = np.sin(2 * np.pi * freq_end * 1.5 * (t - lock_t)) * np.exp(-((t - lock_t) / 0.012) ** 2) * 0.7
    sig = glide + lock
    sig /= np.max(np.abs(sig)) + 1e-9
    return sig * 0.78


def synth_bar_sweep(dur: float = 1.4, f0: float = 180.0, f1: float = 540.0, seed: int = 7) -> np.ndarray:
    """柱状图/进度条充能推进声：平滑上升音调 + 空气推力。"""
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    u = t / dur
    # 缓出曲线贴合 Remotion easeOut
    eased = 1.0 - (1.0 - u) ** 2.2
    freq = f0 + (f1 - f0) * eased
    phase = 2 * np.pi * np.cumsum(freq) / SR
    tone = (np.sin(phase) * 0.6 + np.sin(phase * 2.0) * 0.2) * np.sin(np.pi * u) ** 0.7
    # 柔和过滤噪声模拟推拉摩擦
    noise = rng.standard_normal(n)
    sos = signal.butter(2, [500, 2600], btype="bandpass", fs=SR, output="sos")
    air = signal.sosfilt(sos, noise) * np.sin(np.pi * u) * 0.22
    sig = tone + air
    sig /= np.max(np.abs(sig)) + 1e-9
    return sig * 0.65


def synth_morph_shimmer(dur: float = 2.2, seed: int = 11) -> np.ndarray:
    """80 个节点变形为均匀圆环的磁吸空间流动声 + 末尾归位锁止。"""
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    u = t / dur
    # 滤波风声扫频感
    noise = rng.standard_normal(n)
    sos_low = signal.butter(2, [280, 1200], btype="bandpass", fs=SR, output="sos")
    sos_hi = signal.butter(2, [1400, 4800], btype="bandpass", fs=SR, output="sos")
    wind_l = signal.sosfilt(sos_low, noise) * (1.0 - u * 0.6)
    wind_h = signal.sosfilt(sos_hi, noise) * (u ** 1.1)
    env = np.sin(np.pi * u) ** 0.85
    # 柔和和声扫频 (C4 -> G4 -> C5)
    f1 = 261.63 * (1.0 + 0.5 * u)
    f2 = 392.00 * (1.0 + 0.33 * u)
    chord = (np.sin(2 * np.pi * np.cumsum(f1) / SR) + 0.6 * np.sin(2 * np.pi * np.cumsum(f2) / SR)) * env * 0.35
    sig = (wind_l * 0.45 + wind_h * 0.35) * env + chord
    # 左右立体声微相位移动
    pan_l = 0.65 + 0.35 * np.cos(np.pi * u)
    pan_r = 0.65 - 0.35 * np.cos(np.pi * u)
    st = np.column_stack([sig * pan_l, sig * pan_r])
    st /= np.max(np.abs(st)) + 1e-9
    return st * 0.72


def synth_curve_glide(dur: float = 2.8, seed: int = 19) -> np.ndarray:
    """哈佛流感双 S 曲线绘制声：双声部平滑上扬轨迹 + 轻微纸笔沙沙质感。"""
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    u = t / dur
    # S 型频率映射，对应两条 Sigmoid 曲线
    s1 = 1.0 / (1.0 + np.exp(-(u - 0.42) * 8.5))
    s2 = 1.0 / (1.0 + np.exp(-(u - 0.58) * 8.5))
    f_gold = 330.0 + 330.0 * s1
    f_blue = 246.94 + 246.94 * s2
    env = np.sin(np.pi * u) ** 0.65
    g_wave = np.sin(2 * np.pi * np.cumsum(f_gold) / SR) * env * 0.45
    b_wave = np.sin(2 * np.pi * np.cumsum(f_blue) / SR) * env * 0.35
    # 纸笔绘制微粒摩擦
    noise = rng.standard_normal(n)
    sos = signal.butter(3, [2200, 5800], btype="bandpass", fs=SR, output="sos")
    chalk = signal.sosfilt(sos, noise) * env * 0.16
    st = np.column_stack([g_wave * 0.75 + b_wave * 0.35 + chalk, g_wave * 0.35 + b_wave * 0.75 + chalk])
    st /= np.max(np.abs(st)) + 1e-9
    return st * 0.62


def synth_sonar_pulse(freq: float = 523.25, dur: float = 0.36) -> np.ndarray:
    """中心枢纽“被重复计算 4 次”的雷达/计数脉冲声。"""
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    env = (1.0 - np.exp(-t * 180.0)) * np.exp(-t * 9.5)
    ping = (np.sin(2 * np.pi * freq * t) * 0.7 + np.sin(2 * np.pi * freq * 2.0 * t) * 0.25) * env
    sub = np.sin(2 * np.pi * 110.0 * t) * np.exp(-t * 28.0) * 0.45
    sig = ping + sub
    sig /= np.max(np.abs(sig)) + 1e-9
    return sig * 0.85


# ---------------------------------------------------------------------------
# 主编排逻辑：逐句对齐 Ep001.tsx / Model.tsx / Stages.tsx
# ---------------------------------------------------------------------------
def main() -> None:
    timing = json.loads(TIMING_PATH.read_text(encoding="utf-8"))
    total_sec = float(timing["totalSec"])
    beats = {b["id"]: b for b in timing["beats"]}

    def at(bid: str, frac: float = 0.0) -> float:
        b = beats[bid]
        return float(b["startSec"]) + float(b["durationSec"]) * frac

    def dur_of(bid: str) -> float:
        return float(beats[bid]["durationSec"])

    # 加载本地无版权音效库
    sfx = {
        name: load_sfx(name)
        for name in ["whoosh", "swoosh", "hit", "subdrop", "pop", "tick", "ding", "chime", "riser"]
    }

    # 生成主立体声缓冲区
    n_total = int(round(total_sec * SR))
    master = np.zeros((n_total, 2), dtype=np.float64)
    cue_log: list[tuple[float, str]] = []

    def add(clip: np.ndarray, t_sec: float, gain: float, label: str, pan: float = 0.0) -> None:
        place(master, clip, t_sec, gain=gain, pan=pan)
        cue_log.append((t_sec, label))

    # =========================================================================
    # 1. 开篇月夜星群 (b01 - b03)
    # =========================================================================
    add(sfx["swoosh"], at("b01", 0.02), 0.38, "b01 开篇画面浮现气流")
    add(synth_glass_pluck(587.33, 0.32), at("b01", 0.14), 0.42, "b01 左侧孤星点亮", pan=-0.55)
    # 右侧星群 5 颗主星轻盈点亮
    for i, freq in enumerate([659.25, 783.99, 880.0, 987.77, 1174.66]):
        add(synth_glass_pluck(freq, 0.24), at("b01", 0.26) + i * 0.085, 0.24, f"b01 星群节点 {i+1}", pan=0.25 + i * 0.1)
    add(sfx["tick"], at("b02", 0.0), 0.30, "b02 字幕切换轻点")
    add(sfx["ding"], at("b03", 0.08), 0.42, "b03 高亮词「它大概率是真的」提示")
    add(sfx["riser"], at("b04", 0.0) - 0.62, 0.48, "b04 片名卡前蓄力上扬")

    # =========================================================================
    # 2. 片名卡「友谊悖论」 (b04)
    # =========================================================================
    add(sfx["hit"], at("b04", 0.0), 0.78, "b04 片名卡重击落地")
    add(sfx["subdrop"], at("b04", 0.0), 0.62, "b04 片名卡低频下潜")
    add(sfx["chime"], at("b04", 0.04), 0.52, "b04 片名卡晶莹和弦")

    # =========================================================================
    # 3. 1991 费尔德文献 + 146 名中学女生统计 + 双向悬念 (b05 - b12)
    # =========================================================================
    add(sfx["whoosh"], at("b05", 0.0), 0.50, "b05 切入1991历史文献场景")
    add(synth_paper_flip(seed=5), at("b05", 0.08), 0.72, "b05 PaperDoc 文献纸页滑入", pan=-0.1)
    add(synth_stamp_thud(seed=6), at("b05", 0.12), 0.85, "b05 Stamp 1991 印章盖印", pan=-0.35)
    add(sfx["tick"], at("b06", 0.0), 0.30, "b06 文献阅读节拍")
    add(sfx["ding"], at("b07", 0.15), 0.38, "b07 高亮「更多朋友」", pan=0.1)

    # b08: 文献淡出，146 人柱状图入场
    add(sfx["swoosh"], at("b08", 0.05), 0.52, "b08 文献收起 / 柱状图浮现")
    add(sfx["pop"], at("b08", 0.22), 0.48, "b08 柱状图框架落位")

    # b09: 80 人柱状条生长 (p("b09", 0.05, 0.65))
    b09_grow_dur = dur_of("b09") * 0.60
    add(synth_bar_sweep(b09_grow_dur, 175.0, 440.0, seed=9), at("b09", 0.05), 0.58, "b09 80人柱状条增长推进")
    for k in range(5):
        add(pitch_shift_resample(sfx["tick"], k * 1.2), at("b09", 0.10 + k * 0.10), 0.28, f"b09 柱条刻度 {k+1}")
    add(sfx["hit"], at("b09", 0.65), 0.55, "b09 80人柱条定格撞击")

    # b10: 41 人 & 25 人两条柱状条生长 (p("b10", 0.05, 0.65))
    b10_grow_dur = dur_of("b10") * 0.58
    add(synth_bar_sweep(b10_grow_dur, 210.0, 390.0, seed=10), at("b10", 0.05), 0.48, "b10 41人/25人柱状条增长")
    add(sfx["pop"], at("b10", 0.55), 0.45, "b10 41人定格", pan=-0.15)
    add(pitch_shift_resample(sfx["pop"], -2.0), at("b10", 0.66), 0.42, "b10 25人定格", pan=0.15)

    # b11: 双向关系图「你 ⇄ 朋友」
    add(sfx["swoosh"], at("b11", 0.04), 0.48, "b11 切入双向关系图")
    add(synth_glass_pluck(440.0, 0.26), at("b11", 0.14), 0.62, "b11 左侧「你」节点落位", pan=-0.48)
    add(synth_glass_pluck(554.37, 0.26), at("b11", 0.28), 0.62, "b11 右侧「朋友」节点落位", pan=0.48)
    add(synth_line_snap(320.0, 740.0, 0.22), at("b11", 0.40), 0.55, "b11 双向虚线连接锁定")

    # b12 (emphasis): 悬念反问
    add(sfx["hit"], at("b12", 0.02), 0.62, "b12 悬念反转轻重击")
    add(sfx["ding"], at("b12", 0.08), 0.45, "b12 问号悬念余韵")

    # =========================================================================
    # 4. 5 人派对模型 PartyStage (b13 - b20)
    # =========================================================================
    add(sfx["whoosh"], at("b13", 0.0), 0.55, "b13 切入 5 人派对模型")
    # 5 个节点依次弹出碰撞落位（中心社牛 + 四角 4 人）
    party_nodes = [
        (0.06, 0.0, 0.0, 0.65, "中心社牛节点落位"),
        (0.15, -0.45, 3.0, 0.52, "左上节点落位"),
        (0.22, 0.45, 5.0, 0.52, "右上节点落位"),
        (0.29, -0.45, 7.0, 0.52, "左下节点落位"),
        (0.36, 0.45, 9.0, 0.52, "右下节点落位"),
    ]
    for frac, pan, semi, gain, desc in party_nodes:
        add(pitch_shift_resample(sfx["pop"], semi), at("b13", frac), gain, f"b13 {desc}", pan=pan)

    # b14: 4 条连线从中心射出并锁定到 4 个外圈节点 (p("b14", 0, 0.5))
    for i, pan in enumerate([-0.42, 0.42, -0.42, 0.42]):
        t_line = at("b14", 0.04 + i * 0.095)
        add(synth_line_snap(300.0 + i * 45, 780.0 + i * 60, 0.18), t_line, 0.54, f"b14 好友连线 {i+1} 锁定", pan=pan)

    # b15: 左侧读数 1.6 出现
    add(sfx["swoosh"], at("b15", 0.02), 0.42, "b15 左侧读数滑入", pan=-0.6)
    add(sfx["tick"], at("b15", 0.14), 0.50, "b15 1.6 数值定格", pan=-0.6)

    # b16: 4 颗金色光点飞向中心碰撞计数 (p("b16", 0.1, 0.8))
    for k in range(6):
        t_dot = at("b16", 0.14 + k * 0.11)
        pan_dot = -0.35 if k % 2 == 0 else 0.35
        add(synth_glass_pluck(880.0 + (k % 4) * 110.0, 0.18), t_dot, 0.42, f"b16 光点飞向中心碰撞 {k+1}", pan=pan_dot * 0.4)
        add(sfx["tick"], t_dot + 0.02, 0.25, f"b16 中心触碰滴答 {k+1}", pan=0.0)

    # b17: 4 个外圈节点翻转为蓝色「不如朋友」(p("b17", 0.1, 0.6))
    for i, pan in enumerate([-0.45, 0.45, -0.45, 0.45]):
        t_flip = at("b17", 0.12 + i * 0.11)
        add(pitch_shift_resample(sfx["pop"], -2.0 - i * 1.5), t_flip, 0.56, f"b17 外圈节点 {i+1} 变蓝翻转", pan=pan)
        add(synth_glass_pluck(523.25 - i * 35, 0.20), t_flip + 0.015, 0.34, f"b17 节点 {i+1} 状态提示", pan=pan)

    # b18 (emphasis): 右侧读数 80% 落地
    add(sfx["riser"], at("b18", 0.0) - 0.55, 0.45, "b18 80% 揭晓前蓄力")
    add(sfx["hit"], at("b18", 0.02), 0.78, "b18 80% 重击落地", pan=0.35)
    add(sfx["subdrop"], at("b18", 0.02), 0.58, "b18 80% 低频冲击")

    # b19: 中心社牛「被重复计算 4 次」——4 次节奏清晰的雷达/脉冲计数
    for i, freq in enumerate([440.0, 493.88, 554.37, 659.25]):
        add(synth_sonar_pulse(freq, 0.38), at("b19", 0.12 + i * 0.18), 0.62, f"b19 社牛被重复计算第 {i+1} 次")

    # b20: 左侧朋友端平均跃升至 2.5
    add(sfx["swoosh"], at("b20", 0.02), 0.45, "b20 朋友端均值滑入", pan=-0.55)
    add(sfx["ding"], at("b20", 0.14), 0.58, "b20 2.5 金色数值高亮", pan=-0.55)
    add(sfx["pop"], at("b20", 0.14), 0.48, "b20 2.5 落位弹性点", pan=-0.55)

    # =========================================================================
    # 5. 80 人偏好连接社交网络 + 均匀环网对照 NetworkStage (b21 - b29)
    # =========================================================================
    add(sfx["whoosh"], at("b21", 0.0), 0.60, "b21 切入 80 人社交星图")
    # 80 节点如星尘雨般密集弹出（20 个声像错落的轻脆颗粒音）
    rng_net = np.random.default_rng(21)
    pentatonic = [523.25, 587.33, 659.25, 783.99, 880.0, 1046.5, 1174.66]
    for i in range(20):
        t_p = at("b21", 0.03) + i * 0.062
        pan_p = float(rng_net.uniform(-0.75, 0.75))
        freq_p = pentatonic[i % len(pentatonic)] * float(rng_net.uniform(0.98, 1.02))
        add(synth_glass_pluck(freq_p, 0.16), t_p, 0.24 + 0.008 * i, f"b21 星图节点涌现 {i+1}", pan=pan_p)
        if i % 3 == 0:
            add(pitch_shift_resample(sfx["pop"], float(rng_net.uniform(-2, 6))), t_p, 0.22, f"b21 节点弹性 {i+1}", pan=pan_p)

    # b22: 158 条边高速织网 (lin("b22", 0.05, 0.92))
    b22_span = dur_of("b22") * 0.85
    n_ticks = 26
    for i in range(n_ticks):
        u = i / (n_ticks - 1)
        t_e = at("b22", 0.05) + u * b22_span
        pan_e = math.sin(u * math.pi * 3.0) * 0.65
        add(pitch_shift_resample(sfx["tick"], -2.0 + u * 8.0), t_e, 0.24 + 0.14 * math.sin(math.pi * u), f"b22 158边织网 {i+1}", pan=pan_e)
    add(sfx["swoosh"], at("b22", 0.88), 0.45, "b22 织网完成收束")

    # b23: 人均朋友数 3.95
    add(sfx["swoosh"], at("b23", 0.02), 0.40, "b23 左侧均值面板滑入", pan=-0.6)
    add(sfx["tick"], at("b23", 0.14), 0.48, "b23 3.95 读数落位", pan=-0.6)

    # b24: 朋友端均值 7.86
    add(sfx["pop"], at("b24", 0.08), 0.55, "b24 7.86 跃升弹出", pan=-0.55)
    add(sfx["ding"], at("b24", 0.10), 0.56, "b24 7.86 金色高亮", pan=-0.55)

    # b25 (emphasis): 67 蓝节点 + 13 金枢纽点亮，84% 落地
    add(sfx["riser"], at("b25", 0.0) - 0.58, 0.50, "b25 84% 揭晓前蓄力")
    add(sfx["hit"], at("b25", 0.02), 0.82, "b25 84% 重击落地")
    add(sfx["subdrop"], at("b25", 0.02), 0.65, "b25 84% 低频下潜")
    add(sfx["chime"], at("b25", 0.08), 0.42, "b25 蓝金分化瞬间闪烁", pan=0.25)

    # b26: 头部 5 个枢纽亮起金色脉冲光环（最高 30 个朋友）
    for i, freq in enumerate([587.33, 659.25, 783.99, 880.0, 1046.5]):
        pan_h = -0.5 + i * 0.25
        add(synth_sonar_pulse(freq, 0.34), at("b26", 0.08 + i * 0.12), 0.46, f"b26 超级枢纽 {i+1} 光环脉冲", pan=pan_h)

    # b27: 80 个节点磁吸变形为均匀 4-正则圆环 (p("b27", 0.2, 0.95))
    morph_dur = dur_of("b27") * 0.75
    add(synth_morph_shimmer(morph_dur, seed=27), at("b27", 0.20), 0.78, "b27 80节点磁吸变形为圆环")
    for i in range(8):
        add(pitch_shift_resample(sfx["tick"], i * 1.0), at("b27", 0.26 + i * 0.08), 0.22, f"b27 节点归位微响 {i+1}", pan=math.cos(i) * 0.5)
    add(synth_stamp_thud(seed=28), at("b27", 0.94), 0.58, "b27 圆环完全锁定归位")

    # b28: 方差 = 0, PARADOX = 0%
    add(sfx["ding"], at("b28", 0.08), 0.52, "b28 方差等于0 清澈提示")
    add(sfx["tick"], at("b28", 0.10), 0.42, "b28 0% 标签定格")

    # b29 (emphasis): 费尔德恒等式公式卡片揭晓
    add(sfx["riser"], at("b29", 0.0) - 0.62, 0.52, "b29 公式揭晓前蓄力")
    add(sfx["hit"], at("b29", 0.02), 0.82, "b29 费尔德公式卡片重击入场")
    add(sfx["subdrop"], at("b29", 0.02), 0.60, "b29 公式卡片低频托底")
    add(sfx["chime"], at("b29", 0.06), 0.65, "b29 公式卡片金色和弦")

    # =========================================================================
    # 6. 2011 Facebook 7.21 亿用户尺度 (b30 - b33)
    # =========================================================================
    add(sfx["whoosh"], at("b30", 0.0), 0.54, "b30 切入 2011 Facebook 研究")
    add(synth_paper_flip(seed=30), at("b30", 0.08), 0.72, "b30 Facebook 论文纸页滑入", pan=0.1)
    add(synth_stamp_thud(seed=31), at("b30", 0.12), 0.85, "b30 Stamp 2011 印章盖印", pan=-0.35)
    add(sfx["tick"], at("b31", 0.0), 0.30, "b31 687亿好友关系节拍")

    # b32 (emphasis): 92.7% 超长进度条充能推进并重击定格 (p("b32", 0.1, 0.75))
    add(sfx["swoosh"], at("b32", 0.02), 0.50, "b32 文献收起 / 92.7% 面板浮现")
    b32_grow_dur = dur_of("b32") * 0.65
    add(synth_bar_sweep(b32_grow_dur, 165.0, 560.0, seed=32), at("b32", 0.10), 0.65, "b32 92.7% 进度条充能推进")
    for k in range(8):
        add(pitch_shift_resample(sfx["tick"], k * 1.1), at("b32", 0.12 + k * 0.075), 0.28, f"b32 百分比滚动 {k+1}")
    add(sfx["hit"], at("b32", 0.75), 0.82, "b32 92.7% 满格撞击定格")
    add(sfx["subdrop"], at("b32", 0.75), 0.62, "b32 92.7% 低频震撼")

    # b33: 83.6% 中位数进度条充能定格 (p("b33", 0.1, 0.75))
    b33_grow_dur = dur_of("b33") * 0.64
    add(synth_bar_sweep(b33_grow_dur, 190.0, 470.0, seed=33), at("b33", 0.10), 0.55, "b33 83.6% 中位数条推进")
    for k in range(6):
        add(pitch_shift_resample(sfx["tick"], k * 0.9), at("b33", 0.14 + k * 0.095), 0.24, f"b33 中位数滚动 {k+1}")
    add(sfx["pop"], at("b33", 0.75), 0.62, "b33 83.6% 落位碰撞")
    add(sfx["ding"], at("b33", 0.76), 0.45, "b33 83.6% 亮显")

    # =========================================================================
    # 7. 2010 哈佛流感传感器研究 (b34 - b39)
    # =========================================================================
    add(sfx["whoosh"], at("b34", 0.0), 0.54, "b34 切入 2010 哈佛流感研究")
    add(synth_paper_flip(seed=34), at("b34", 0.08), 0.72, "b34 哈佛论文纸页滑入", pan=-0.1)
    add(synth_stamp_thud(seed=35), at("b34", 0.12), 0.85, "b34 Stamp 2010 印章盖印", pan=-0.35)

    # b35: 文献淡出，坐标系绘制
    add(sfx["swoosh"], at("b35", 0.05), 0.48, "b35 文献收起 / 坐标系展开")
    add(synth_line_snap(260.0, 520.0, 0.16), at("b35", 0.18), 0.46, "b35 纵轴绘制", pan=-0.45)
    add(synth_line_snap(260.0, 580.0, 0.18), at("b35", 0.30), 0.46, "b35 横轴绘制", pan=0.25)

    # b36: 双 S 型感染曲线同步绘出 (p("b36", 0.05, 0.85))
    b36_draw_dur = dur_of("b36") * 0.80
    add(synth_curve_glide(b36_draw_dur, seed=36), at("b36", 0.05), 0.72, "b36 朋友组与随机组双S曲线绘制")
    add(synth_glass_pluck(659.25, 0.22), at("b36", 0.85), 0.42, "b36 曲线终点定格")

    # b37 (emphasis): 提前 13.9 天预警标牌撞击弹出 (p("b37", 0.05, 0.5))
    add(sfx["hit"], at("b37", 0.05), 0.76, "b37 提前13.9天标牌重击弹出")
    add(sfx["pop"], at("b37", 0.08), 0.55, "b37 金色节点锁点", pan=-0.15)
    add(pitch_shift_resample(sfx["pop"], 3.0), at("b37", 0.14), 0.55, "b37 蓝色节点锁点", pan=0.15)
    add(sfx["ding"], at("b37", 0.18), 0.60, "b37 预警提示音")

    add(sfx["tick"], at("b38", 0.0), 0.30, "b38 阐释节拍")
    add(sfx["tick"], at("b39", 0.0), 0.30, "b39 阐释节拍")

    # =========================================================================
    # 8. 三条现实启发清单 StepList (b40 - b43)
    # =========================================================================
    add(sfx["whoosh"], at("b40", 0.0), 0.52, "b40 切入总结清单")
    add(sfx["pop"], at("b40", 0.10), 0.50, "b40 清单标题弹出")
    for idx, (bid, semi, freq) in enumerate([("b41", 0.0, 587.33), ("b42", 2.0, 659.25), ("b43", 4.0, 783.99)], start=1):
        add(sfx["swoosh"], at(bid, 0.0), 0.42, f"{bid} 第{idx}条清单滑入")
        add(pitch_shift_resample(sfx["pop"], semi), at(bid, 0.08), 0.58, f"{bid} 第{idx}条碰撞落位")
        add(synth_glass_pluck(freq, 0.28), at(bid, 0.10), 0.44, f"{bid} 第{idx}条清脆提示")

    # =========================================================================
    # 9. 结尾星空连结与落版 (b44 - b45)
    # =========================================================================
    add(sfx["whoosh"], at("b44", 0.0), 0.48, "b44 回到月夜星空")
    # 5 条金色星线从中心向四周温柔连结 (p("b44", 0.1, 0.9))
    end_notes = [523.25, 659.25, 783.99, 987.77, 1046.5]
    end_pans = [-0.45, 0.45, -0.35, 0.35, 0.0]
    for i, (freq, pan) in enumerate(zip(end_notes, end_pans)):
        t_c = at("b44", 0.12 + i * 0.14)
        add(synth_glass_pluck(freq, 0.38), t_c, 0.48, f"b44 金色星线连结 {i+1}", pan=pan)

    # b45 (emphasis): 落版金句「屏幕另一头的人，也在羡慕你。」
    add(sfx["chime"], at("b45", 0.04), 0.72, "b45 落版温暖和弦余韵")
    add(sfx["subdrop"], at("b45", 0.02), 0.40, "b45 落版温和低频收束")

    # =========================================================================
    # 母带轻度软限幅，保留清晰瞬态与平台叠 BGM 的干净余量 (-1.5 dBFS)
    # =========================================================================
    # 轻微平滑软限幅 (tanh) 防止叠加偶发削波
    peak_raw = float(np.max(np.abs(master)))
    if peak_raw > 0:
        master = np.tanh(master * 1.15) / np.tanh(1.15)
        target_peak = 10.0 ** (-1.5 / 20.0)  # ~0.841
        master = master * (target_peak / (float(np.max(np.abs(master))) + 1e-12))

    # 开头 30ms / 结尾 250ms 防爆音淡入淡出
    fade_in = int(0.03 * SR)
    fade_out = int(0.25 * SR)
    master[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
    master[-fade_out:] *= np.linspace(1, 0, fade_out)[:, None]

    WAV_OUT.parent.mkdir(parents=True, exist_ok=True)
    sf.write(WAV_OUT, master, SR, subtype="PCM_16")

    # 使用 ffmpeg 无损复用原视频画面 + AAC 192k 立体声纯音效轨
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(VIDEO_IN),
        "-i",
        str(WAV_OUT),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "44100",
        "-movflags",
        "+faststart",
        "-shortest",
        str(VIDEO_OUT),
    ]
    subprocess.run(cmd, check=True)

    rms = float(np.sqrt(np.mean(master**2)))
    rms_db = 20.0 * math.log10(rms + 1e-12)
    peak_db = 20.0 * math.log10(float(np.max(np.abs(master))) + 1e-12)
    print(f"Done! Cues placed: {len(cue_log)}")
    print(f"WAV:   {WAV_OUT} ({WAV_OUT.stat().st_size / 1e6:.2f} MB)")
    print(f"MP4:   {VIDEO_OUT} ({VIDEO_OUT.stat().st_size / 1e6:.2f} MB)")
    print(f"Audio: Peak={peak_db:.2f} dBFS, RMS={rms_db:.2f} dBFS, Duration={total_sec:.3f}s")


if __name__ == "__main__":
    main()
