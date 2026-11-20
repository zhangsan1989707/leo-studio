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


def ensure_sfx(sfx_dir: Path, force: bool = False) -> None:
    sfx_dir.mkdir(parents=True, exist_ok=True)
    for name, fn in [("whoosh", whoosh), ("hit", hit), ("pop", pop), ("ding", ding)]:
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
