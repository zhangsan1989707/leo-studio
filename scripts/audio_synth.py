#!/usr/bin/env python3
"""
免版权转场与交互音效合成器（纯 numpy + scipy 程序化生成，100% 原创无版权风险）
- 音效: whoosh 转场、hit 重击、pop 弹出、ding 提示
（BGM 音乐库已由 scripts/bgm_library.py 接管）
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


def whoosh(out: str) -> None:
    """向量化扫频转场音效：双频段包络交叉淡变，替代低效逐采样循环。"""
    rng = np.random.default_rng(1)
    n = int(0.55 * SR)
    t = np.arange(n) / SR
    x = rng.standard_normal(n)
    low = sosfilt(butter(2, 420 / (SR / 2), btype="low", output="sos"), x)
    mid = sosfilt(butter(2, [350 / (SR / 2), 3600 / (SR / 2)], btype="band", output="sos"), x)
    sweep = np.sin(np.pi * t / t[-1]) ** 2
    y = (low * (1.0 - sweep) + mid * sweep) * sweep
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.8
    pan = np.linspace(-1.0, 1.0, n)
    sf.write(out, np.stack([y * (1 - pan) / 2 + y * 0.3, y * (1 + pan) / 2 + y * 0.3], axis=1), SR)


def hit(out: str) -> None:
    rng = np.random.default_rng(2)
    n = int(0.9 * SR)
    t = np.arange(n) / SR
    f = 38 + 90 * np.exp(-t * 18)
    boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 4.5)
    noise = rng.standard_normal(n) * np.exp(-t * 40) * 0.5
    y = np.tanh((boom + noise) * 1.8)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.9
    sf.write(out, np.stack([y, y], axis=1), SR)


def pop(out: str) -> None:
    n = int(0.16 * SR)
    t = np.arange(n) / SR
    f = 900 * np.exp(-t * 18) + 300
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.002, 0.05)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.8
    sf.write(out, np.stack([y, y], axis=1), SR)


def ding(out: str) -> None:
    n = int(1.0 * SR)
    t = np.arange(n) / SR
    y = sum(
        a * np.sin(2 * np.pi * 1318.5 * m * t) * np.exp(-t * d)
        for a, m, d in [(1, 1, 4), (0.5, 2.0, 6), (0.25, 3.01, 9)]
    )
    y = y * np.minimum(1.0, t / 0.003)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.6
    sf.write(out, np.stack([y, y], axis=1), SR)


def cannon(out: str) -> None:
    """重炮轰击/火炮轰鸣音效：初瞬态冲击 + 炮口冲击波 + 超低频隆隆地表共振。"""
    rng = np.random.default_rng(101)
    n = int(1.5 * SR)
    t = np.arange(n) / SR
    # 超低频下潜音调包络 (150Hz -> 25Hz)
    f = 24 + 126 * np.exp(-t * 14)
    boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.6)
    # 火药破片高频初爆
    noise = rng.standard_normal(n) * np.exp(-t * 25) * 0.8
    # 远山/战场回荡低频气浪
    rumble = rng.standard_normal(n) * np.exp(-t * 2.2) * 0.35
    low_sos = butter(2, 240 / (SR / 2), btype="low", output="sos")
    rumble_filt = sosfilt(low_sos, rumble)
    y = np.tanh((boom * 1.6 + noise * 0.85 + rumble_filt * 1.3) * 1.8)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.95
    sf.write(out, np.stack([y, y], axis=1), SR)


def explosion(out: str) -> None:
    """剧烈爆炸音效：猛烈破片冲击 + 饱和冲击波衰减。"""
    rng = np.random.default_rng(102)
    n = int(1.6 * SR)
    t = np.arange(n) / SR
    f = 30 + 180 * np.exp(-t * 16)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 3.2)
    blast = rng.standard_normal(n) * np.exp(-t * 8)
    blast_sos = butter(2, 450 / (SR / 2), btype="low", output="sos")
    blast_filt = sosfilt(blast_sos, blast)
    y = np.tanh((sub * 1.4 + blast_filt * 1.8) * 1.7)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.92
    sf.write(out, np.stack([y, y], axis=1), SR)


def drum(out: str) -> None:
    """古代战鼓/行军擂鼓：厚重牛皮鼓面共鸣与低频振荡。"""
    n = int(1.2 * SR)
    t = np.arange(n) / SR
    # 鼓膜基频与谐波
    f0 = 58
    y = (
        1.0 * np.sin(2 * np.pi * f0 * t) * np.exp(-t * 3.5)
        + 0.5 * np.sin(2 * np.pi * f0 * 2.1 * t) * np.exp(-t * 5.0)
        + 0.25 * np.sin(2 * np.pi * f0 * 3.2 * t) * np.exp(-t * 7.0)
    )
    # 击槌敲击瞬态
    rng = np.random.default_rng(103)
    strike = rng.standard_normal(n) * np.exp(-t * 80) * 0.3
    y = np.tanh((y + strike) * 1.6)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.88
    sf.write(out, np.stack([y, y], axis=1), SR)


def sword(out: str) -> None:
    """兵刃相交/金属清脆鸣响：刀剑拼杀的高频金铁交击。"""
    n = int(0.8 * SR)
    t = np.arange(n) / SR
    # 金属高频谐波集群
    y = (
        1.0 * np.sin(2 * np.pi * 2780 * t) * np.exp(-t * 6)
        + 0.7 * np.sin(2 * np.pi * 3420 * t) * np.exp(-t * 8)
        + 0.4 * np.sin(2 * np.pi * 4850 * t) * np.exp(-t * 12)
        + 0.2 * np.sin(2 * np.pi * 1220 * t) * np.exp(-t * 4)
    )
    # 刮擦击打瞬态
    rng = np.random.default_rng(104)
    scrape = rng.standard_normal(n) * np.exp(-t * 120) * 0.4
    y = np.tanh((y * 0.8 + scrape) * 1.5)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.8
    sf.write(out, np.stack([y, y], axis=1), SR)


def ensure_sfx(sfx_dir: Path, force: bool = False) -> None:
    sfx_dir.mkdir(parents=True, exist_ok=True)
    for name, fn in [
        ("whoosh", whoosh),
        ("hit", hit),
        ("pop", pop),
        ("ding", ding),
        ("cannon", cannon),
        ("explosion", explosion),
        ("drum", drum),
        ("sword", sword),
    ]:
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
