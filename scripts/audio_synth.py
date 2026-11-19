#!/usr/bin/env python3
"""
免版权音频合成器（纯 numpy 程序化生成，100% 原创，无任何版权风险）
- bgm(duration): 110 BPM 科技感律动（底鼓 + 闭镲 + 低音 + 和弦铺底 + 侧链压缩）
- 音效: whoosh 转场、hit 重击、pop 弹出、ding 提示
"""
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 44100


def _env(n, a=0.005, r=0.2):
    t = np.arange(n) / SR
    e = np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / max(r, 1e-4))
    return e


def _lp(x, alpha):
    """一阶低通"""
    y = np.zeros_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc += alpha * (x[i] - acc)
        y[i] = acc
    return y


def note(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def kick():
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    f = 45 + 110 * np.exp(-t * 28)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.exp(-t * 9) * 1.0


def hat(rng):
    n = int(0.06 * SR)
    x = rng.standard_normal(n)
    x = x - _lp(x, 0.35)  # 高通
    return x * _env(n, 0.001, 0.018) * 0.22


def bgm(duration, out):
    rng = np.random.default_rng(7)
    bpm = 110
    beat = 60 / bpm
    total = int((duration + 2) * SR)
    mix = np.zeros(total)
    side = np.ones(total)
    # 和弦进行 Am - F - C - G（每小节 4 拍）
    prog = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]]
    bass_root = [45, 41, 48, 43]
    k = kick()
    nbeats = int(duration / beat) + 4
    for b in range(nbeats):
        s = int(b * beat * SR)
        if s >= total:
            break
        # 底鼓
        e = min(total, s + len(k))
        mix[s:e] += k[: e - s] * 0.9
        # 侧链包络
        dn = int(0.25 * SR)
        de = min(total, s + dn)
        side[s:de] = np.minimum(side[s:de], 0.35 + 0.65 * np.linspace(0, 1, de - s) ** 0.6)
        # 闭镲（8 分音符，反拍更响）
        for half in (0, 0.5):
            hs = int((b + half) * beat * SR)
            h = hat(rng) * (1.3 if half else 0.7)
            he = min(total, hs + len(h))
            if hs < total:
                mix[hs:he] += h[: he - hs]
        # 低音（8 分音符律动）
        bar = (b // 4) % 4
        for half in (0, 0.5):
            bs = int((b + half) * beat * SR)
            bn = int(beat * 0.45 * SR)
            if bs >= total:
                continue
            t = np.arange(bn) / SR
            f = note(bass_root[bar] + (12 if half else 0) - 12)
            w = np.sign(np.sin(2 * np.pi * f * t)) * 0.5 + np.sin(2 * np.pi * f * t) * 0.5
            w = _lp(w * _env(bn, 0.004, 0.12), 0.08)
            be = min(total, bs + bn)
            mix[bs:be] += w[: be - bs] * 0.55
    # 和弦铺底（每小节）
    bar_len = 4 * beat
    nbars = int(duration / bar_len) + 2
    for i in range(nbars):
        s = int(i * bar_len * SR)
        n = int(bar_len * SR)
        if s >= total:
            break
        t = np.arange(n) / SR
        chord = prog[i % 4]
        pad = sum(np.sin(2 * np.pi * note(m) * t) + 0.3 * np.sin(2 * np.pi * note(m) * 2.005 * t) for m in chord)
        pad *= np.minimum(1, t / 0.3) * np.minimum(1, (bar_len - t) / 0.3)
        e = min(total, s + n)
        mix[s:e] += pad[: e - s] * 0.07
    # 侧链只作用于非鼓部分的近似：整体轻度 ducking
    mix *= 0.6 + 0.4 * side
    # 首尾淡入淡出
    fade = int(1.5 * SR)
    mix[:fade] *= np.linspace(0, 1, fade)
    mix[-fade:] *= np.linspace(1, 0, fade)
    mix = mix / (np.max(np.abs(mix)) + 1e-9) * 0.85
    sf.write(out, np.stack([mix, mix], axis=1), SR)


def whoosh(out):
    rng = np.random.default_rng(1)
    n = int(0.55 * SR)
    t = np.arange(n) / SR
    x = rng.standard_normal(n)
    y = np.zeros(n)
    acc = 0.0
    for i in range(n):
        a = 0.02 + 0.5 * np.sin(np.pi * i / n) ** 2  # 截止频率先升后降
        acc += a * (x[i] - acc)
        y[i] = acc
    y *= np.sin(np.pi * t / t[-1]) ** 2
    y = y / np.max(np.abs(y)) * 0.8
    pan = np.linspace(-1, 1, n)
    sf.write(out, np.stack([y * (1 - pan) / 2 + y * 0.3, y * (1 + pan) / 2 + y * 0.3], axis=1), SR)


def hit(out):
    rng = np.random.default_rng(2)
    n = int(0.9 * SR)
    t = np.arange(n) / SR
    f = 38 + 90 * np.exp(-t * 18)
    boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 4.5)
    noise = rng.standard_normal(n) * np.exp(-t * 40) * 0.5
    y = np.tanh((boom + noise) * 1.8)
    y = y / np.max(np.abs(y)) * 0.9
    sf.write(out, np.stack([y, y], axis=1), SR)


def pop(out):
    n = int(0.16 * SR)
    t = np.arange(n) / SR
    f = 900 * np.exp(-t * 18) + 300
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.002, 0.05)
    y = y / np.max(np.abs(y)) * 0.8
    sf.write(out, np.stack([y, y], axis=1), SR)


def ding(out):
    n = int(1.0 * SR)
    t = np.arange(n) / SR
    y = sum(a * np.sin(2 * np.pi * 1318.5 * m * t) * np.exp(-t * d) for a, m, d in [(1, 1, 4), (0.5, 2.0, 6), (0.25, 3.01, 9)])
    y = y * np.minimum(1, t / 0.003)
    y = y / np.max(np.abs(y)) * 0.6
    sf.write(out, np.stack([y, y], axis=1), SR)


def ensure_sfx(sfx_dir: Path):
    sfx_dir.mkdir(parents=True, exist_ok=True)
    for name, fn in [("whoosh", whoosh), ("hit", hit), ("pop", pop), ("ding", ding)]:
        p = sfx_dir / f"{name}.wav"
        if not p.exists():
            fn(str(p))


if __name__ == "__main__":
    # 用法: python3 audio_synth.py bgm 60 out.wav
    if sys.argv[1] == "bgm":
        bgm(float(sys.argv[2]), sys.argv[3])
    elif sys.argv[1] == "sfx":
        ensure_sfx(Path(sys.argv[2]))
