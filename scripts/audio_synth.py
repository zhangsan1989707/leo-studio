#!/usr/bin/env python3
"""
免版权动效与交互音效合成器（纯 numpy + scipy 程序化生成，100% 原创无版权风险）
- 经典音效 (8): whoosh 转场、hit 重击、pop 弹出、ding 提示、cannon 炮击、explosion 爆炸、drum 战鼓、sword 兵刃
- 现代 MG 动效音效 (5): swoosh 丝滑空气扫频、tick 清脆刻度点击、chime 玻璃和弦提示、subdrop 低音下潜、riser 蓄力上扬
（BGM 音乐库已由 scripts/bgm_library.py 与 public/douyin_bgm/ 接管）
"""
import sys
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt
import soundfile as sf

SR = 44100


def _env(n: int, a: float = 0.005, r: float = 0.2) -> np.ndarray:
    t = np.arange(n) / SR
    return np.minimum(1.0, t / max(a, 1e-4)) * np.exp(-t / max(r, 1e-4))


def _soft_fade_ends(y: np.ndarray, fade_in_ms: float = 2.0, fade_out_ms: float = 12.0) -> np.ndarray:
    n = y.shape[0]
    fi = min(n // 4, max(1, int(SR * fade_in_ms / 1000.0)))
    fo = min(n // 3, max(1, int(SR * fade_out_ms / 1000.0)))
    out = y.copy()
    in_ramp = np.linspace(0.0, 1.0, fi)
    out_ramp = np.linspace(1.0, 0.0, fo)
    if out.ndim == 2:
        out[:fi] *= in_ramp[:, None]
        out[-fo:] *= out_ramp[:, None]
    else:
        out[:fi] *= in_ramp
        out[-fo:] *= out_ramp
    return out


def _stereo_pan(mono: np.ndarray, pan_curve: np.ndarray, width: float = 0.72) -> np.ndarray:
    """Equal-power-like smooth stereo panning (-1..1)."""
    p = np.clip(pan_curve, -1.0, 1.0) * width
    angle = (p + 1.0) * (np.pi / 4.0)
    left = mono * np.cos(angle)
    right = mono * np.sin(angle)
    return np.stack([left, right], axis=1)


def _pink_noise(rng: np.random.Generator, n: int) -> np.ndarray:
    """Generate smooth pink-ish noise via 1/f spectral shaping."""
    white = rng.standard_normal(n)
    spec = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n, d=1.0 / SR)
    scale = 1.0 / np.maximum(freqs, 25.0) ** 0.55
    pink = np.fft.irfft(spec * scale, n=n)
    return pink / (np.max(np.abs(pink)) + 1e-9)


def whoosh(out: str) -> None:
    """升级版扫频转场：丝滑粉红噪声 + 低频空气推动感，无刺耳白噪毛刺。"""
    rng = np.random.default_rng(11)
    n = int(0.46 * SR)
    t = np.arange(n) / SR
    norm_t = t / t[-1]
    x = _pink_noise(rng, n)
    low = sosfilt(butter(3, [70 / (SR / 2), 480 / (SR / 2)], btype="band", output="sos"), x)
    mid = sosfilt(butter(3, [420 / (SR / 2), 2900 / (SR / 2)], btype="band", output="sos"), x)
    air = sosfilt(butter(2, [2200 / (SR / 2), 6200 / (SR / 2)], btype="band", output="sos"), x)
    # 偏前峰包络（峰值约在 42% 处，与画面切镜更跟手）
    peak_env = np.sin(np.pi * (norm_t ** 0.78)) ** 1.85
    sub_body = np.sin(2 * np.pi * np.cumsum(95 - 45 * norm_t) / SR) * peak_env * 0.22
    y = (low * (1.0 - 0.45 * peak_env) + mid * peak_env * 1.15 + air * (peak_env ** 2) * 0.32) * peak_env + sub_body
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.78
    stereo = _stereo_pan(y, np.linspace(-0.85, 0.85, n), width=0.68)
    sf.write(out, _soft_fade_ends(stereo, 4.0, 22.0), SR)


def swoosh(out: str) -> None:
    """现代 MG 丝滑空气扫频（克制柔和，极适合 Vibe Motion 卡片滑入与轻转场）。"""
    rng = np.random.default_rng(201)
    n = int(0.32 * SR)
    t = np.arange(n) / SR
    norm_t = t / t[-1]
    x = _pink_noise(rng, n)
    band1 = sosfilt(butter(3, [180 / (SR / 2), 1400 / (SR / 2)], btype="band", output="sos"), x)
    band2 = sosfilt(butter(3, [900 / (SR / 2), 3400 / (SR / 2)], btype="band", output="sos"), x)
    env = np.sin(np.pi * (norm_t ** 0.82)) ** 2.1
    y = (band1 * (1.0 - 0.5 * norm_t) + band2 * norm_t * 0.85) * env
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.68
    stereo = _stereo_pan(y, np.linspace(-0.6, 0.6, n), width=0.55)
    sf.write(out, _soft_fade_ends(stereo, 5.0, 24.0), SR)


def hit(out: str) -> None:
    """升级版电影级重击：干净 52Hz 胸腔冲击 + 紧致瞬态击打，不糊底不炸耳。"""
    rng = np.random.default_rng(12)
    n = int(0.78 * SR)
    t = np.arange(n) / SR
    f = 42.0 + 115.0 * np.exp(-t * 24.0)
    boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 5.2)
    # 紧致木质/皮膜中低频瞬态
    punch = np.sin(2 * np.pi * 165.0 * t) * np.exp(-t * 36.0) * 0.45
    raw_n = rng.standard_normal(n) * np.exp(-t * 48.0)
    click = sosfilt(butter(2, [300 / (SR / 2), 4500 / (SR / 2)], btype="band", output="sos"), raw_n) * 0.55
    y = np.tanh((boom * 1.15 + punch + click) * 1.55)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.88
    stereo = np.stack([y, y], axis=1)
    sf.write(out, _soft_fade_ends(stereo, 1.5, 30.0), SR)


def subdrop(out: str) -> None:
    """电影级 808 低音下潜（96Hz -> 32Hz 丝滑俯冲，适合高潮转折/核心大数字落屏）。"""
    n = int(0.95 * SR)
    t = np.arange(n) / SR
    f = 32.0 + 66.0 * np.exp(-t * 5.2)
    phase = 2 * np.pi * np.cumsum(f) / SR
    sub = np.sin(phase) + 0.18 * np.sin(2.0 * phase) * np.exp(-t * 6.0)
    env = np.minimum(1.0, t / 0.008) * np.exp(-t * 2.9)
    y = np.tanh(sub * env * 1.35)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.85
    stereo = np.stack([y, y], axis=1)
    sf.write(out, _soft_fade_ends(stereo, 2.0, 45.0), SR)


def pop(out: str) -> None:
    """升级版现代 UI 气泡弹出：清脆上挑再轻落，干净利落。"""
    n = int(0.14 * SR)
    t = np.arange(n) / SR
    # 轻微上挑音高 (360Hz -> 820Hz -> 540Hz)，比单调下坠更有灵动弹出感
    f = 360.0 + 520.0 * np.sin(np.minimum(np.pi * 0.72, t * 48.0))
    body = np.sin(2 * np.pi * np.cumsum(f) / SR)
    harm = 0.22 * np.sin(2 * np.pi * np.cumsum(f * 2.0) / SR) * np.exp(-t * 42.0)
    y = (body + harm) * _env(n, 0.0025, 0.036)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.78
    stereo = np.stack([y, y], axis=1)
    sf.write(out, _soft_fade_ends(stereo, 1.0, 12.0), SR)


def tick(out: str) -> None:
    """极短清脆刻度点击（55ms，适合数据滚动、列表逐项点亮、时间轴节点）。"""
    rng = np.random.default_rng(202)
    n = int(0.055 * SR)
    t = np.arange(n) / SR
    # 1.9kHz + 3.8kHz 短促谐振 + 极轻机械敲击
    tone = (
        np.sin(2 * np.pi * 1850.0 * t) * np.exp(-t * 95.0)
        + 0.45 * np.sin(2 * np.pi * 3720.0 * t) * np.exp(-t * 140.0)
    )
    n_burst = sosfilt(
        butter(2, [1200 / (SR / 2), 5500 / (SR / 2)], btype="band", output="sos"),
        rng.standard_normal(n) * np.exp(-t * 180.0),
    )
    y = (tone + n_burst * 0.35) * np.minimum(1.0, t / 0.0012)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.72
    stereo = np.stack([y, y], axis=1)
    sf.write(out, _soft_fade_ends(stereo, 0.5, 8.0), SR)


def ding(out: str) -> None:
    """升级版清透提示音：E6 晶莹泛音列，柔和不刺耳。"""
    n = int(0.85 * SR)
    t = np.arange(n) / SR
    y = sum(
        a * np.sin(2 * np.pi * 1318.5 * m * t) * np.exp(-t * d)
        for a, m, d in [(1.0, 1.0, 4.6), (0.42, 2.0, 7.2), (0.18, 3.005, 11.0)]
    )
    y = y * np.minimum(1.0, t / 0.003)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.62
    stereo = np.stack([y, y * 0.98], axis=1)
    sf.write(out, _soft_fade_ends(stereo, 2.0, 35.0), SR)


def chime(out: str) -> None:
    """现代玻璃和弦提示音（C5-G5-D6 错峰 25ms 轻拨，适合洞察揭晓/金句/片尾收藏）。"""
    n = int(1.05 * SR)
    t = np.arange(n) / SR
    notes = [(523.25, 0.0, 1.0), (783.99, 0.028, 0.75), (1174.66, 0.056, 0.55)]
    left = np.zeros(n)
    right = np.zeros(n)
    for idx, (freq, delay, amp) in enumerate(notes):
        dt = np.maximum(0.0, t - delay)
        active = (t >= delay).astype(np.float64)
        tone = (
            np.sin(2 * np.pi * freq * dt) * np.exp(-dt * 4.2)
            + 0.25 * np.sin(2 * np.pi * freq * 2.0 * dt) * np.exp(-dt * 8.0)
        ) * np.minimum(1.0, dt / 0.004) * active * amp
        pan = -0.35 + idx * 0.35
        st = _stereo_pan(tone, np.full(n, pan), width=0.55)
        left += st[:, 0]
        right += st[:, 1]
    stereo = np.stack([left, right], axis=1)
    stereo = stereo / (np.max(np.abs(stereo)) + 1e-9) * 0.65
    sf.write(out, _soft_fade_ends(stereo, 2.0, 40.0), SR)


def riser(out: str) -> None:
    """0.72s 蓄力上扬扫频（适合反转前 0.5~0.7s 预埋，把情绪自然推向切镜或重击点）。"""
    rng = np.random.default_rng(203)
    n = int(0.72 * SR)
    t = np.arange(n) / SR
    u = t / t[-1]
    x = _pink_noise(rng, n)
    low_band = sosfilt(butter(3, [200 / (SR / 2), 900 / (SR / 2)], btype="band", output="sos"), x)
    hi_band = sosfilt(butter(3, [1200 / (SR / 2), 5200 / (SR / 2)], btype="band", output="sos"), x)
    f_sweep = 160.0 * (4.2 ** (u ** 1.4))
    tonal = np.sin(2 * np.pi * np.cumsum(f_sweep) / SR) * 0.22
    swell = (u ** 2.1) * np.minimum(1.0, (1.0 - u) / 0.035)
    y = ((low_band * (1.0 - u) + hi_band * (u ** 1.3)) * 1.1 + tonal) * swell
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.72
    stereo = _stereo_pan(y, np.sin(u * np.pi * 1.5) * 0.45, width=0.55)
    sf.write(out, _soft_fade_ends(stereo, 8.0, 12.0), SR)


def cannon(out: str) -> None:
    """重炮轰击/火炮轰鸣音效：初瞬态冲击 + 炮口冲击波 + 超低频隆隆地表共振。"""
    rng = np.random.default_rng(101)
    n = int(1.4 * SR)
    t = np.arange(n) / SR
    f = 24 + 126 * np.exp(-t * 14)
    boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.8)
    noise = rng.standard_normal(n) * np.exp(-t * 26) * 0.75
    rumble = rng.standard_normal(n) * np.exp(-t * 2.4) * 0.35
    rumble_filt = sosfilt(butter(2, 240 / (SR / 2), btype="low", output="sos"), rumble)
    y = np.tanh((boom * 1.55 + noise * 0.8 + rumble_filt * 1.25) * 1.7)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.92
    sf.write(out, _soft_fade_ends(np.stack([y, y], axis=1), 1.5, 45.0), SR)


def explosion(out: str) -> None:
    """剧烈爆炸音效：猛烈破片冲击 + 饱和冲击波衰减。"""
    rng = np.random.default_rng(102)
    n = int(1.5 * SR)
    t = np.arange(n) / SR
    f = 30 + 180 * np.exp(-t * 16)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 3.4)
    blast = rng.standard_normal(n) * np.exp(-t * 8.5)
    blast_filt = sosfilt(butter(2, 460 / (SR / 2), btype="low", output="sos"), blast)
    y = np.tanh((sub * 1.35 + blast_filt * 1.75) * 1.65)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.90
    sf.write(out, _soft_fade_ends(np.stack([y, y], axis=1), 1.5, 45.0), SR)


def drum(out: str) -> None:
    """古代战鼓/行军擂鼓：厚重牛皮鼓面共鸣与低频振荡。"""
    n = int(1.1 * SR)
    t = np.arange(n) / SR
    f0 = 58.0
    y = (
        1.0 * np.sin(2 * np.pi * f0 * t) * np.exp(-t * 3.8)
        + 0.48 * np.sin(2 * np.pi * f0 * 2.1 * t) * np.exp(-t * 5.2)
        + 0.22 * np.sin(2 * np.pi * f0 * 3.2 * t) * np.exp(-t * 7.5)
    )
    rng = np.random.default_rng(103)
    strike = rng.standard_normal(n) * np.exp(-t * 82) * 0.3
    y = np.tanh((y + strike) * 1.55)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.86
    sf.write(out, _soft_fade_ends(np.stack([y, y], axis=1), 1.5, 35.0), SR)


def sword(out: str) -> None:
    """兵刃相交/金属清脆鸣响：刀剑拼杀的高频金铁交击。"""
    n = int(0.75 * SR)
    t = np.arange(n) / SR
    y = (
        1.0 * np.sin(2 * np.pi * 2780 * t) * np.exp(-t * 6.5)
        + 0.65 * np.sin(2 * np.pi * 3420 * t) * np.exp(-t * 8.5)
        + 0.38 * np.sin(2 * np.pi * 4850 * t) * np.exp(-t * 13.0)
        + 0.2 * np.sin(2 * np.pi * 1220 * t) * np.exp(-t * 4.5)
    )
    rng = np.random.default_rng(104)
    scrape = rng.standard_normal(n) * np.exp(-t * 120) * 0.38
    y = np.tanh((y * 0.8 + scrape) * 1.45)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.78
    sf.write(out, _soft_fade_ends(np.stack([y, y], axis=1), 1.0, 28.0), SR)


ALL_SFX_GENERATORS = [
    ("whoosh", whoosh),
    ("swoosh", swoosh),
    ("hit", hit),
    ("subdrop", subdrop),
    ("pop", pop),
    ("tick", tick),
    ("ding", ding),
    ("chime", chime),
    ("riser", riser),
    ("cannon", cannon),
    ("explosion", explosion),
    ("drum", drum),
    ("sword", sword),
]


def ensure_sfx(sfx_dir: Path, force: bool = False) -> None:
    sfx_dir.mkdir(parents=True, exist_ok=True)
    for name, fn in ALL_SFX_GENERATORS:
        p = sfx_dir / f"{name}.wav"
        if force or not p.exists():
            fn(str(p))


if __name__ == "__main__":
    # 用法: python3 audio_synth.py sfx public/sfx [--force]
    if len(sys.argv) >= 3 and sys.argv[1] == "sfx":
        ensure_sfx(Path(sys.argv[2]), force="--force" in sys.argv[3:])
    else:
        print("用法: python3 scripts/audio_synth.py sfx public/sfx [--force]")
        sys.exit(1)
