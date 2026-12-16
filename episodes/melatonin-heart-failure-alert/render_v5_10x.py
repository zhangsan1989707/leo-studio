#!/opt/homebrew/bin/python3.13
"""
v5 10x High-Contrast Cinema Engine — Melatonin Heart Failure Alert (微信视频号「现象背面」)
-----------------------------------------------------------------------------------------
Built specifically to 10x WeChat Channels views by fixing every retention bottleneck:
1. Frame 0 ZERO fade-in + instant real cinema Sub-Drop/Hit SFX + warm-to-crimson visual shock
2. Real sampled WAV cinema SFX (subdrop, hit, cannon, drum, riser, whoosh, swoosh, tick, chime)
3. Dual-BGM extreme emotional contrast:
   Act 1-2 (0s -> Pivot): hot_news_volatile_tension.mp3 (pulsing investigative thriller)
   Pivot: 0.42s ABSOLUTE SILENCE DROP + riser.wav + 0.12s white-gold Flash Cut
   Act 3 (Pivot -> End): epic_curve_soar.mp3 (+5dB soaring warm medical clarity)
4. Multi-pace dynamic Edge-TTS voiceover (urgent +14% hook -> dramatic pause -> grounded +5% close)
5. 8 rapid high-contrast micro-shots (3-5s each) blending real HD vertical B-roll + live 3D-glow ECG
   waveform + animated 90% counter + 3.5x comparison bars + punch-in zoom + impact camera shake.
"""

from __future__ import annotations

import asyncio
import json
import math
import subprocess
import sys
import wave
from dataclasses import dataclass
from pathlib import Path

import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/leo-studio")
SLUG = "melatonin-heart-failure-alert"
EP_DIR = Path(__file__).resolve().parent
PUB_DIR = ROOT / "public" / "episodes" / SLUG
OUT_DIR = ROOT / "out" / SLUG
SFX_DIR = ROOT / "public" / "sfx"
BGM_DIR = ROOT / "public" / "bgm"

FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"
FONT_ZH = str(ROOT / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf")
FONT_TITLE = str(ROOT / "scripts/cover/fonts/YouSheBiaoTiHei.ttf")

W, H = 1080, 1440
FPS = 30
SR = 44100

# High-Contrast Cinema Palette
OBSIDIAN = (8, 10, 16)
CRIMSON = (238, 48, 62)
CRIMSON_DARK = (120, 14, 24)
GOLD = (250, 204, 88)
AMBER = (245, 148, 52)
CYAN = (64, 218, 224)
EMERALD = (52, 211, 153)
WHITE = (248, 250, 252)
SILVER = (182, 196, 218)

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
_BLOOM_CACHE: dict[tuple[int, tuple[int, int, int], int], Image.Image] = {}


def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key not in _FONT_CACHE:
        path = FONT_TITLE if kind == "title" else FONT_ZH
        _FONT_CACHE[key] = ImageFont.truetype(path, size)
    return _FONT_CACHE[key]


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * clamp(t)


def ease_out(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_out_back(t: float) -> float:
    t = clamp(t)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def draw_bloom(
    canvas: Image.Image, cx: float, cy: float, radius: int, color: tuple[int, int, int], alpha: int
) -> None:
    if alpha <= 4 or radius <= 6:
        return
    rq = max(12, (int(radius) // 8) * 8)
    aq = max(6, (int(alpha) // 8) * 8)
    key = (rq, color, aq)
    sp = _BLOOM_CACHE.get(key)
    if sp is None:
        sz = rq * 2 + 8
        c = sz // 2
        yy, xx = np.ogrid[:sz, :sz]
        dist = np.sqrt((xx - c) ** 2 + (yy - c) ** 2) / float(rq)
        falloff = np.clip(1.0 - dist, 0.0, 1.0) ** 2.1
        arr = np.zeros((sz, sz, 4), dtype=np.uint8)
        arr[:, :, 0] = color[0]
        arr[:, :, 1] = color[1]
        arr[:, :, 2] = color[2]
        arr[:, :, 3] = np.clip(falloff * aq, 0, 255).astype(np.uint8)
        sp = Image.fromarray(arr, mode="RGBA")
        if len(_BLOOM_CACHE) > 128:
            _BLOOM_CACHE.clear()
        _BLOOM_CACHE[key] = sp
    canvas.alpha_composite(sp, (int(cx - sp.width // 2), int(cy - sp.height // 2)))


# ---------------------------------------------------------------------------
# Beat Spec & High-Impact Audio Engine (Real WAV SFX + Dual BGM + Silence Drop)
# ---------------------------------------------------------------------------
@dataclass
class Beat:
    id: str
    voice_text: str
    rate: str
    pitch: str
    caption_lines: list[str]
    highlights: list[str]
    highlight_color: tuple[int, int, int]
    pause_after: float
    sfx_cues: list[tuple[str, float, float]]  # (sfx_name, offset_sec_from_t0, gain)
    shake_at: list[float]                     # offset_sec_from_t0 for impact camera shake
    pre_silence_sec: float = 0.0              # dramatic silence drop BEFORE beat starts


@dataclass
class TimedBeat:
    spec: Beat
    t0: float
    speech_start: float
    speech_end: float
    t1: float


BEATS = [
    Beat(
        id="b01_hook",
        voice_text="把褪黑素当糖吃？你以为纯天然零副作用，心脏可能正在亮红灯！",
        rate="+15%",
        pitch="-2Hz",
        caption_lines=["把褪黑素当糖吃？", "心脏可能正在亮红灯"],
        highlights=["当糖吃", "亮红灯"],
        highlight_color=CRIMSON,
        pause_after=0.14,
        sfx_cues=[("subdrop", 0.00, 0.95), ("hit", 1.85, 0.95), ("tick", 2.40, 0.55)],
        shake_at=[0.00, 1.85],
    ),
    Beat(
        id="b02_aha",
        voice_text="美国心脏协会重磅公布：追踪十三万失眠成年人整整五年，结果触目惊心。",
        rate="+12%",
        pitch="-1Hz",
        caption_lines=["美国心脏协会重磅预警", "追踪13万人整整5年"],
        highlights=["13万人", "5年"],
        highlight_color=GOLD,
        pause_after=0.14,
        sfx_cues=[("whoosh", 0.00, 0.72), ("drum", 1.15, 0.75)],
        shake_at=[1.15],
    ),
    Beat(
        id="b03_90pct",
        voice_text="连续服用褪黑素超过一年的人，心衰风险竟然高出大约百分之九十！",
        rate="+11%",
        pitch="-1Hz",
        caption_lines=["连续服用超过一年", "心衰风险高出约90%"],
        highlights=["超过一年", "90%"],
        highlight_color=CRIMSON,
        pause_after=0.18,
        sfx_cues=[("swoosh", 0.00, 0.65), ("cannon", 2.10, 0.95), ("tick", 2.75, 0.50)],
        shake_at=[2.10],
    ),
    Beat(
        id="b04_35x",
        voice_text="更刺眼的是住院率：长期服用组百分之十九，对照组只有六点六，直接暴涨三点五倍！",
        rate="+12%",
        pitch="-1Hz",
        caption_lines=["心衰住院率对比", "直接暴涨近 3.5 倍"],
        highlights=["3.5 倍"],
        highlight_color=CRIMSON,
        pause_after=0.16,
        sfx_cues=[("whoosh", 0.00, 0.68), ("hit", 1.35, 0.80), ("drum", 3.55, 0.95)],
        shake_at=[3.55],
    ),
    Beat(
        id="b05_2x",
        voice_text="五年全因离世风险也几乎翻倍。哪怕隔九十天开过两次处方，风险依然高出八成。",
        rate="+11%",
        pitch="-2Hz",
        caption_lines=["五年全因风险几乎翻倍", "绝非毫无代价的助眠糖"],
        highlights=["几乎翻倍", "助眠糖"],
        highlight_color=GOLD,
        pause_after=0.10,
        sfx_cues=[("swoosh", 0.00, 0.62), ("tick", 1.20, 0.55), ("tick", 1.75, 0.60), ("tick", 2.30, 0.68)],
        shake_at=[0.80],
    ),
    Beat(
        id="b06_pivot",
        voice_text="先别急着扔药瓶！科学家强调：这是观察性研究，强相关不等于直接因果。",
        rate="+7%",
        pitch="-3Hz",
        caption_lines=["先别急着扔药瓶", "强相关不等于直接因果"],
        highlights=["不等于直接因果"],
        highlight_color=CYAN,
        pause_after=0.22,
        sfx_cues=[("subdrop", 0.00, 1.00), ("chime", 0.15, 0.65)],
        shake_at=[0.00],
        pre_silence_sec=0.45,  # 0.45s ABSOLUTE SILENCE DROP + RISER right before pivot!
    ),
    Beat(
        id="b07_truth",
        voice_text="真正拖垮心脏的，很可能是长期重度失眠本身。短期倒时差可用，但绝不能常年自己乱吃。",
        rate="+6%",
        pitch="-3Hz",
        caption_lines=["短期倒时差相对安全", "长期失眠切勿当糖乱吃"],
        highlights=["相对安全", "切勿当糖乱吃"],
        highlight_color=GOLD,
        pause_after=0.20,
        sfx_cues=[("whoosh", 0.00, 0.55), ("ding", 2.25, 0.65)],
        shake_at=[],
    ),
    Beat(
        id="b08_cta",
        voice_text="别让错误的助眠方式伤了心。转发提醒身边常熬夜的家人朋友，评论区聊聊你吃过吗？",
        rate="+5%",
        pitch="-4Hz",
        caption_lines=["转发提醒爱熬夜的家人", "你或身边人吃过褪黑素吗？"],
        highlights=["转发提醒", "吃过褪黑素吗"],
        highlight_color=GOLD,
        pause_after=2.60,
        sfx_cues=[("chime", 0.05, 0.72)],
        shake_at=[],
    ),
]


def _load_mono(path: Path) -> np.ndarray:
    raw = subprocess.check_output(
        [FFMPEG, "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    )
    return np.frombuffer(raw, dtype=np.float32).copy()


def _load_stereo_slice(path: Path, start_s: float, dur_s: float) -> np.ndarray:
    raw = subprocess.check_output(
        [
            FFMPEG, "-v", "error",
            "-ss", f"{start_s:.2f}",
            "-stream_loop", "-1",
            "-i", str(path),
            "-t", f"{dur_s:.2f}",
            "-ac", "2", "-ar", str(SR), "-f", "f32le", "-",
        ]
    )
    arr = np.frombuffer(raw, dtype=np.float32).copy()
    n = len(arr) // 2
    return arr[: n * 2].reshape(n, 2)


async def _gen_tts_all(cache_dir: Path) -> None:
    for b in BEATS:
        mp3_p = cache_dir / f"{b.id}.mp3"
        if not mp3_p.exists() or mp3_p.stat().st_size < 1000:
            comm = edge_tts.Communicate(
                text=b.voice_text, voice="zh-CN-YunyangNeural", rate=b.rate, pitch=b.pitch
            )
            await comm.save(str(mp3_p))


def build_audio_master(cache_dir: Path, out_mp3: Path) -> tuple[list[TimedBeat], float, float]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    asyncio.run(_gen_tts_all(cache_dir))

    timed: list[TimedBeat] = []
    beat_waves: list[tuple[float, np.ndarray]] = []
    cur = 0.06  # Frame 0 immediate impact!
    pivot_t = 22.0

    for b in BEATS:
        mp3_p = cache_dir / f"{b.id}.mp3"
        wav_p = cache_dir / f"{b.id}.wav"
        subprocess.run(
            [
                FFMPEG, "-y", "-v", "error", "-i", str(mp3_p),
                "-af", "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-40dB,areverse,silenceremove=start_periods=1:start_silence=0.05:start_threshold=-40dB,areverse",
                "-ac", "1", "-ar", str(SR), str(wav_p),
            ],
            check=True,
        )
        w = _load_mono(wav_p)
        rms = float(np.sqrt(np.mean(w ** 2) + 1e-9))
        if rms > 1e-4:
            w = np.clip(w * (0.165 / rms), -0.94, 0.94)
        dur = len(w) / float(SR)

        if b.pre_silence_sec > 0.0:
            cur += b.pre_silence_sec
            pivot_t = cur
        t0 = cur
        speech_start = t0 + (0.08 if b.pre_silence_sec > 0 else 0.0)
        speech_end = speech_start + dur
        t1 = speech_end + b.pause_after
        timed.append(TimedBeat(spec=b, t0=t0, speech_start=speech_start, speech_end=speech_end, t1=t1))
        beat_waves.append((speech_start, w))
        cur = t1

    total_dur = cur
    n_samples = int(math.ceil(total_dur * SR))
    t_axis = np.arange(n_samples, dtype=np.float32) / float(SR)

    # 1. Voice bus + tight 90ms sidechain envelope
    voice_bus = np.zeros(n_samples, dtype=np.float32)
    speech_mask = np.zeros(n_samples, dtype=np.float32)
    for sp_t0, w in beat_waves:
        i0 = int(sp_t0 * SR)
        i1 = min(n_samples, i0 + len(w))
        if i1 > i0:
            voice_bus[i0:i1] += w[: i1 - i0]
            speech_mask[i0:i1] = 1.0
    win = int(0.09 * SR)
    smooth_sp = np.convolve(speech_mask, np.ones(win, dtype=np.float32) / float(win), mode="same")

    # 2. Dual-BGM Extreme Contrast:
    #    Act 1-2: hot_news_volatile_tension.mp3 (0s -> pivot_t - 0.45s)
    #    Silence Drop: [pivot_t - 0.45s, pivot_t] (ZERO BGM!)
    #    Act 3: epic_curve_soar.mp3 (pivot_t -> end, soaring warm release!)
    bgm_bus = np.zeros((n_samples, 2), dtype=np.float32)
    sil_start = max(0.0, pivot_t - 0.45)

    # Part A: Tension thriller BGM
    t_a_end = int(sil_start * SR)
    bgm_a = _load_stereo_slice(BGM_DIR / "hot_news_volatile_tension.mp3", 12.0, sil_start + 0.5)
    bgm_a = bgm_a[:t_a_end]
    rms_a = float(np.sqrt(np.mean(bgm_a ** 2) + 1e-9))
    if rms_a > 1e-4:
        bgm_a *= 0.145 / rms_a
    # Crisp 0.08s cut into silence
    cut_n = min(int(0.08 * SR), len(bgm_a))
    if cut_n > 0:
        bgm_a[-cut_n:] *= np.linspace(1.0, 0.0, cut_n, dtype=np.float32)[:, None]
    env_a = (0.50 * (1.0 - smooth_sp[:t_a_end]) + 0.21 * smooth_sp[:t_a_end])[:, None]
    bgm_bus[:t_a_end] = bgm_a * env_a

    # Part B: Soaring warm epic BGM after silence drop!
    i_piv = int(pivot_t * SR)
    dur_b = max(1.0, total_dur - pivot_t + 0.5)
    bgm_b = _load_stereo_slice(BGM_DIR / "epic_curve_soar.mp3", 14.0, dur_b)
    n_b = n_samples - i_piv
    bgm_b = bgm_b[:n_b]
    rms_b = float(np.sqrt(np.mean(bgm_b ** 2) + 1e-9))
    if rms_b > 1e-4:
        bgm_b *= 0.155 / rms_b
    # Instant punch bloom on pivot (+38% in first 2.5s!)
    dt_b = np.arange(n_b, dtype=np.float32) / float(SR)
    bloom = 1.18 + 0.28 * np.clip(1.0 - dt_b / 2.8, 0.0, 1.0)
    atk_b = np.clip(dt_b / 0.04, 0.0, 1.0)
    env_b = (0.56 * (1.0 - smooth_sp[i_piv:]) + 0.24 * smooth_sp[i_piv:]) * bloom * atk_b
    bgm_bus[i_piv:] = bgm_b * env_b[:, None]

    # 3. Real sampled cinema WAV SFX bus + pre-pivot Riser!
    sfx_cache: dict[str, np.ndarray] = {}
    sfx_bus = np.zeros(n_samples, dtype=np.float32)

    def _add_sfx(name: str, at_sec: float, gain: float) -> None:
        p = SFX_DIR / f"{name}.wav"
        if not p.exists():
            return
        if name not in sfx_cache:
            arr = _load_mono(p)
            pk = max(float(np.max(np.abs(arr))), 1e-5)
            sfx_cache[name] = arr / pk
        arr = sfx_cache[name]
        i0 = max(0, int(at_sec * SR))
        i1 = min(n_samples, i0 + len(arr))
        if i1 > i0:
            sfx_bus[i0:i1] += arr[: i1 - i0] * gain * 0.42

    for tb in timed:
        for s_name, s_off, s_gain in tb.spec.sfx_cues:
            _add_sfx(s_name, tb.t0 + s_off, s_gain)

    # Pre-pivot riser leading cleanly into the silence drop -> subdrop explosion!
    _add_sfx("riser", max(0.0, pivot_t - 0.70), 0.92)

    # 4. Mix & Master to -14 LUFS
    fade_out = np.minimum(1.0, np.maximum(0.0, (total_dur - t_axis) / 1.4))
    mix = np.zeros((n_samples, 2), dtype=np.float32)
    mix[:, 0] = (voice_bus * 1.10 + bgm_bus[:, 0] + sfx_bus) * fade_out
    mix[:, 1] = (voice_bus * 1.10 + bgm_bus[:, 1] + sfx_bus) * fade_out

    tmp_wav = cache_dir / "v5_raw.wav"
    pk = max(float(np.max(np.abs(mix))), 1e-5)
    pcm = np.clip((mix / pk) * 0.90 * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(tmp_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error", "-i", str(tmp_wav),
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=8",
            "-t", f"{total_dur:.2f}",
            "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3),
        ],
        check=True,
    )
    return timed, total_dur, pivot_t


# ---------------------------------------------------------------------------
# Fast Real HD B-Roll & Photo Loader (Pre-cached at 540x720 for ultra-fast 30fps render)
# ---------------------------------------------------------------------------
class MediaBank:
    def __init__(self) -> None:
        self.clips: dict[str, list[Image.Image]] = {}
        self.photos: dict[str, Image.Image] = {}
        bw, bh = 540, 720
        for name in ("broll-01.mp4", "broll-02.mp4", "broll-03.mp4", "broll-04.mp4"):
            p = PUB_DIR / "videos" / name
            # Decode at 15fps (smooth & halves RAM) center-cropped to 3:4
            raw = subprocess.check_output(
                [
                    FFMPEG, "-v", "error", "-i", str(p),
                    "-vf", f"fps=15,crop=in_w:in_w*4/3,scale={bw}:{bh}",
                    "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
                ]
            )
            fsz = bw * bh * 3
            n = len(raw) // fsz
            self.clips[name] = [
                Image.frombytes("RGB", (bw, bh), raw[i * fsz : (i + 1) * fsz]) for i in range(n)
            ]
        for name in ("hero-melatonin-pills.jpg", "heart-monitor.jpg", "insomnia-night.jpg"):
            im = Image.open(PUB_DIR / "images" / name).convert("RGB")
            # Cover-crop to 3:4 (1080x1440)
            iw, ih = im.size
            target_r = W / float(H)
            if iw / float(ih) > target_r:
                nw = int(ih * target_r)
                x0 = (iw - nw) // 2
                im = im.crop((x0, 0, x0 + nw, ih))
            else:
                nh = int(iw / target_r)
                y0 = (ih - nh) // 2
                im = im.crop((0, y0, iw, y0 + nh))
            self.photos[name] = im.resize((W, H), Image.Resampling.LANCZOS)

    def get_clip_frame(self, name: str, local_t: float, zoom: float = 1.0) -> Image.Image:
        frames = self.clips[name]
        idx = int(local_t * 15.0) % len(frames)
        im = frames[idx]
        if zoom > 1.002:
            cw, ch = im.width / zoom, im.height / zoom
            x0, y0 = (im.width - cw) * 0.5, (im.height - ch) * 0.5
            im = im.crop((x0, y0, x0 + cw, y0 + ch))
        return im.resize((W, H), Image.Resampling.BILINEAR)

    def get_photo_frame(self, name: str, zoom: float = 1.0) -> Image.Image:
        im = self.photos[name]
        if zoom <= 1.002:
            return im.copy()
        cw, ch = W / zoom, H / zoom
        x0, y0 = (W - cw) * 0.5, (H - ch) * 0.5
        return im.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.Resampling.BILINEAR)


def grade_frame(
    im: Image.Image,
    tint_rgb: tuple[int, int, int],
    tint_alpha: float,
    darkness: float = 0.52,
    contrast: float = 1.22,
) -> Image.Image:
    """Cinema high-contrast color grade + dramatic dark vignette for crisp foreground legibility."""
    arr = np.asarray(im, dtype=np.float32)
    # Contrast boost around midpoint
    arr = np.clip((arr - 128.0) * contrast + 128.0, 0.0, 255.0)
    # Darken + tint wash
    tint = np.array(tint_rgb, dtype=np.float32)[None, None, :]
    arr = arr * (1.0 - darkness) * (1.0 - tint_alpha) + tint * tint_alpha
    # Top & bottom vignette so captions & data cards pop with cinema depth
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None, None]
    vig = 1.0 - 0.62 * np.clip((0.34 - ys) / 0.34, 0.0, 1.0) ** 1.5 - 0.72 * np.clip((ys - 0.68) / 0.32, 0.0, 1.0) ** 1.4
    arr = np.clip(arr * vig, 0.0, 255.0).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB").convert("RGBA")


# ---------------------------------------------------------------------------
# Procedural High-Impact Motion Overlays (ECG, Animated Counters, Contrast Bars)
# ---------------------------------------------------------------------------
def ecg_value(phase: float) -> float:
    """Realistic P-QRS-T cardiac waveform in [0, 1) phase."""
    p = phase % 1.0
    if 0.10 <= p < 0.18:
        return 0.16 * math.sin((p - 0.10) / 0.08 * math.pi)
    if 0.24 <= p < 0.27:
        return -0.22 * math.sin((p - 0.24) / 0.03 * math.pi)
    if 0.27 <= p < 0.32:
        return 1.00 * math.sin((p - 0.27) / 0.05 * math.pi)
    if 0.32 <= p < 0.36:
        return -0.35 * math.sin((p - 0.32) / 0.04 * math.pi)
    if 0.45 <= p < 0.60:
        return 0.26 * math.sin((p - 0.45) / 0.15 * math.pi)
    return 0.0


def draw_ecg_wave(
    canvas: Image.Image,
    d: ImageDraw.ImageDraw,
    y_center: float,
    t: float,
    color: tuple[int, int, int],
    amp: float = 95.0,
    bpm: float = 112.0,
    alpha: int = 235,
) -> None:
    """Glowing sweeping cinema ECG trace with bright leading scanner dot."""
    pts: list[tuple[float, float]] = []
    cycles_across = 2.6
    speed = bpm / 60.0
    for x in range(40, W - 40, 6):
        u = (x - 40) / float(W - 80)
        val = ecg_value(u * cycles_across - t * speed * 0.55)
        pts.append((float(x), y_center - val * amp))
    # Outer soft glow + crisp inner trace
    d.line(pts, fill=(*color, int(alpha * 0.32)), width=12, joint="curve")
    d.line(pts, fill=(*color, alpha), width=4, joint="curve")
    d.line(pts, fill=(255, 240, 240, int(alpha * 0.75)), width=2, joint="curve")
    # Sweeping scanner head
    scan_u = (t * 0.55) % 1.0
    sx = 40 + scan_u * (W - 80)
    sy = y_center - ecg_value(scan_u * cycles_across - t * speed * 0.55) * amp
    draw_bloom(canvas, sx, sy, 48, color, int(alpha * 0.85))


def draw_outlined_text(
    d: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    f: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
    stroke_w: int = 5,
    stroke_col: tuple[int, int, int, int] = (6, 8, 14, 235),
) -> None:
    d.text(xy, text, font=f, fill=fill, stroke_width=stroke_w, stroke_fill=stroke_col)


def draw_kinetic_caption(
    canvas: Image.Image, timed: list[TimedBeat], t: float
) -> None:
    """High-impact centered kinetic headline with pop-in scale feel & colored keyword glow."""
    for tb in timed:
        if tb.t0 - 0.04 <= t < tb.t1 + 0.03:
            raw_in = clamp((t - (tb.t0 - 0.04)) / 0.16)
            pop = ease_out_back(raw_in)
            fade_out = clamp((tb.t1 - t) / 0.14)
            alpha = int(255 * min(ease_out(raw_in), fade_out))
            if alpha <= 6:
                return

            lines = tb.spec.caption_lines
            max_len = max(len(ln) for ln in lines)
            sz = 64 if max_len <= 10 else (56 if max_len <= 13 else 48)
            f = font("zh", sz)
            line_h = int(sz * 1.36)
            slide_y = int((1.0 - pop) * 26.0)
            top_y = 200 + slide_y

            d = ImageDraw.Draw(canvas, "RGBA")
            hi_col = tb.spec.highlight_color

            for idx, line in enumerate(lines):
                runs: list[tuple[str, bool]] = []
                i = 0
                while i < len(line):
                    matched = None
                    for h in tb.spec.highlights:
                        if h and line.startswith(h, i):
                            matched = h
                            break
                    if matched:
                        runs.append((matched, True))
                        i += len(matched)
                    else:
                        if runs and not runs[-1][1]:
                            runs[-1] = (runs[-1][0] + line[i], False)
                        else:
                            runs.append((line[i], False))
                        i += 1

                tot_w = sum(d.textlength(seg, font=f) for seg, _ in runs)
                x = (W - tot_w) * 0.5
                y = top_y + idx * line_h
                for seg, is_hi in runs:
                    sw = d.textlength(seg, font=f)
                    if is_hi:
                        draw_bloom(canvas, x + sw * 0.5, y + sz * 0.5, int(max(55, sw * 0.45)), hi_col, int(alpha * 0.48))
                        d = ImageDraw.Draw(canvas, "RGBA")
                    col = (*hi_col, alpha) if is_hi else (*WHITE, alpha)
                    draw_outlined_text(d, (x, y), seg, f, col, stroke_w=6, stroke_col=(4, 6, 12, int(alpha * 0.92)))
                    x += sw
            return


def draw_top_badge_and_progress(
    d: ImageDraw.ImageDraw, t: float, duration: float, pivot_t: float
) -> None:
    is_alert = t < pivot_t
    badge = "心脏警报 · AHA 13万人追踪" if is_alert else "科学真相 · 理性护心指南"
    accent = CRIMSON if is_alert else CYAN
    fb = font("zh", 26)
    bw = d.textlength(badge, font=fb)
    bx0, by0 = (W - bw) * 0.5 - 30, 108
    bx1, by1 = (W + bw) * 0.5 + 30, 158
    d.rounded_rectangle(
        (bx0, by0, bx1, by1),
        radius=25,
        fill=(18, 10, 16, 205) if is_alert else (10, 22, 32, 205),
        outline=(*accent, 225),
        width=2,
    )
    # Pulsing live status dot
    dot_a = int(160 + 95 * math.sin(t * (9.0 if is_alert else 3.5)))
    d.ellipse((bx0 + 16, by0 + 17, bx0 + 30, by0 + 31), fill=(*accent, dot_a))
    d.text((bx0 + 38, by0 + 10), badge, font=fb, fill=(*WHITE, 240))

    # Crisp bottom progress bar strictly above WeChat HUD (y=1158)
    px0, px1, py = 100, W - 100, 1158
    d.line((px0, py, px1, py), fill=(120, 130, 150, 75), width=4)
    prog = clamp(t / max(duration, 1e-3))
    bar_col = CRIMSON if is_alert else GOLD
    d.line((px0, py, px0 + (px1 - px0) * prog, py), fill=(*bar_col, 235), width=5)


def compute_shake_offset(timed: list[TimedBeat], t: float) -> tuple[int, int]:
    """Sharp decaying camera shake on impact SFX cues."""
    mag = 0.0
    for tb in timed:
        for s_off in tb.spec.shake_at:
            dt = t - (tb.t0 + s_off)
            if 0.0 <= dt < 0.28:
                mag = max(mag, 14.0 * math.exp(-dt * 12.0))
    if mag < 0.8:
        return (0, 0)
    dx = int(math.sin(t * 95.0) * mag)
    dy = int(math.cos(t * 118.0) * mag * 0.7)
    return (dx, dy)


def build_contact_sheet(mp4_path: Path, out_png: Path, duration: float) -> None:
    ts_list = [duration * f for f in (0.01, 0.08, 0.19, 0.30, 0.44, 0.56, 0.68, 0.82, 0.94)]
    tw, th = 360, 480
    sheet = Image.new("RGB", (tw * 3, th * 3), (8, 10, 14))
    sd = ImageDraw.Draw(sheet)
    for idx, ts in enumerate(ts_list):
        raw = subprocess.check_output(
            [
                FFMPEG, "-v", "error", "-ss", f"{ts:.2f}", "-i", str(mp4_path),
                "-frames:v", "1", "-vf", f"scale={tw}:{th}",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
            ]
        )
        tile = Image.frombytes("RGB", (tw, th), raw)
        gx, gy = (idx % 3) * tw, (idx // 3) * th
        sheet.paste(tile, (gx, gy))
        sd.rectangle((gx + 8, gy + 8, gx + 108, gy + 38), fill=(0, 0, 0))
        sd.text((gx + 16, gy + 12), f"{ts:04.1f}s", font=font("zh", 20), fill=GOLD)
    sheet.save(out_png)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache_dir = EP_DIR / "_audio_cache_v5"
    master_mp3 = cache_dir / "v5_master.mp3"

    print("[1/3] Synthesizing multi-pace voiceover + dual-BGM + real WAV cinema SFX...")
    timed, duration, pivot_t = build_audio_master(cache_dir, master_mp3)
    print(f"      Audio ready: duration={duration:.2f}s, silence-drop pivot={pivot_t:.2f}s")
    for tb in timed:
        print(f"      {tb.spec.id:12s}: {tb.t0:5.2f}s -> {tb.t1:5.2f}s | {' / '.join(tb.spec.caption_lines)}")

    print("[2/3] Loading real HD vertical B-roll & photos into fast memory bank...")
    media = MediaBank()

    out_mp4 = OUT_DIR / f"{SLUG}_v5_10x.mp4"
    n_frames = int(math.ceil(duration * FPS))
    print(f"[3/3] Rendering {n_frames} frames (1080x1440 @ 30fps) -> {out_mp4.name} ...")

    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-i", str(master_mp3),
        "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-maxrate", "6M", "-bufsize", "12M",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    for idx in range(n_frames):
        t = idx / float(FPS)
        # Identify active beat
        b_idx = 0
        for i, tb in enumerate(timed):
            if t >= tb.t0:
                b_idx = i
        tb = timed[b_idx]
        lt = max(0.0, t - tb.t0)
        bp = clamp(lt / max(tb.t1 - tb.t0, 0.1))

        # --- SHOT-BY-SHOT HIGH-CONTRAST VISUAL STAGE ---
        if b_idx == 0:
            # Beat 1: Warm amber trap (0..1.85s) -> HARD CRIMSON SHOCK at 1.85s!
            is_shock = lt >= 1.85
            zoom = 1.0 + 0.14 * ease_out(clamp(lt / 0.40)) + (0.08 * ease_out(clamp((lt - 1.85) / 0.25)) if is_shock else 0.0)
            raw_im = media.get_clip_frame("broll-01.mp4", lt, zoom=zoom)
            if not is_shock:
                canvas = grade_frame(raw_im, (42, 26, 10), 0.34, darkness=0.38, contrast=1.18)
            else:
                canvas = grade_frame(raw_im, (110, 12, 20), 0.48, darkness=0.45, contrast=1.32)
            d = ImageDraw.Draw(canvas, "RGBA")
            if is_shock:
                draw_ecg_wave(canvas, d, 845.0, t, CRIMSON, amp=115.0, bpm=132.0, alpha=240)
                # Red alarm border pulse
                pa = int(110 + 90 * abs(math.sin(t * 10.0)))
                d = ImageDraw.Draw(canvas, "RGBA")
                d.rectangle((10, 10, W - 10, H - 10), outline=(*CRIMSON, pa), width=10)

        elif b_idx == 1:
            # Beat 2: Real broll-02 + pulsing crimson sonar rings + 130,000 stamp
            zoom = 1.04 + 0.10 * bp
            raw_im = media.get_clip_frame("broll-02.mp4", lt, zoom=zoom)
            canvas = grade_frame(raw_im, (95, 14, 24), 0.46, darkness=0.48, contrast=1.28)
            cx, cy = W * 0.5, 760.0
            for k in range(3):
                rp = (t * 0.9 + k * 0.33) % 1.0
                rr = 80 + rp * 340
                ra = int(195 * (1.0 - rp))
                d = ImageDraw.Draw(canvas, "RGBA")
                d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(*CRIMSON, ra), width=4)
            draw_bloom(canvas, cx, cy, 170, CRIMSON, 110)
            d = ImageDraw.Draw(canvas, "RGBA")
            if lt >= 0.85:
                sp = ease_out_back(clamp((lt - 0.85) / 0.25))
                f_big = font("title", int(138 * clamp(sp, 0.5, 1.15)))
                txt = "130,000+"
                tw = d.textlength(txt, font=f_big)
                draw_outlined_text(d, ((W - tw) * 0.5, 675), txt, f_big, (*GOLD, 250), stroke_w=8)
                f_sub = font("zh", 34)
                st = "慢性失眠成年人 · 5 年临床追踪"
                draw_outlined_text(d, ((W - d.textlength(st, font=f_sub)) * 0.5, 835), st, f_sub, (*WHITE, 235), stroke_w=4)

        elif b_idx == 2:
            # Beat 3: GIANT ANIMATED +90% SHOCK COUNTER + Live ECG
            zoom = 1.02 + 0.14 * ease_out(bp)
            raw_im = media.get_photo_frame("heart-monitor.jpg", zoom=zoom)
            canvas = grade_frame(raw_im, (115, 10, 18), 0.54, darkness=0.52, contrast=1.30)
            d = ImageDraw.Draw(canvas, "RGBA")
            draw_ecg_wave(canvas, d, 920.0, t, CRIMSON, amp=110.0, bpm=140.0, alpha=230)
            # Giant counter racing up to 90% right at 2.10s cannon hit!
            cnt_p = ease_out(clamp(lt / 2.10))
            val = int(round(90 * cnt_p))
            hit_pop = 1.0 + 0.12 * math.exp(-max(0.0, lt - 2.10) * 6.0) if lt >= 2.10 else 1.0
            cx, cy = W * 0.5, 640.0
            draw_bloom(canvas, cx, cy, int(280 * hit_pop), CRIMSON, 145)
            d = ImageDraw.Draw(canvas, "RGBA")
            f_num = font("title", int(220 * hit_pop))
            num_s = f"+{val}%"
            nw = d.textlength(num_s, font=f_num)
            draw_outlined_text(d, ((W - nw) * 0.5, 515), num_s, f_num, (*CRIMSON, 255), stroke_w=10)
            f_lbl = font("zh", 36)
            lbl = "连续服用褪黑素满 1 年 · 心衰风险增幅"
            draw_outlined_text(d, ((W - d.textlength(lbl, font=f_lbl)) * 0.5, 765), lbl, f_lbl, (*GOLD, 245), stroke_w=5)

        elif b_idx == 3:
            # Beat 4: EXTREME CONTRAST BARS — 6.6% vs 19.0% (3.5x!)
            zoom = 1.0 + 0.10 * bp
            raw_im = media.get_clip_frame("broll-03.mp4", lt, zoom=zoom)
            canvas = grade_frame(raw_im, (60, 12, 22), 0.52, darkness=0.58, contrast=1.25)
            d = ImageDraw.Draw(canvas, "RGBA")
            base_y = 975.0
            rise_a = ease_out(clamp((lt - 0.20) / 0.85))
            rise_b = ease_out(clamp((lt - 1.15) / 1.05))
            h_ctrl = 145.0 * rise_a
            h_mel = 420.0 * rise_b

            # Left bar: Control group 6.6%
            lx = 310
            d.rounded_rectangle((lx - 105, base_y - h_ctrl, lx + 105, base_y), radius=16, fill=(32, 68, 98, 225), outline=(*CYAN, 235), width=3)
            f_v = font("title", 54)
            f_t = font("zh", 30)
            if rise_a > 0.2:
                draw_outlined_text(d, (lx - d.textlength("6.6%", font=f_v) * 0.5, base_y - h_ctrl - 72), "6.6%", f_v, (*CYAN, 250), stroke_w=5)
                draw_outlined_text(d, (lx - d.textlength("未长服对照组", font=f_t) * 0.5, base_y + 22), "未长服对照组", f_t, (*SILVER, 240), stroke_w=4)

            # Right bar: Long-term melatonin 19.0% (blazing crimson)
            rx = 770
            draw_bloom(canvas, rx, base_y - h_mel * 0.5, 220, CRIMSON, int(135 * rise_b))
            d = ImageDraw.Draw(canvas, "RGBA")
            d.rounded_rectangle((rx - 105, base_y - h_mel, rx + 105, base_y), radius=16, fill=(165, 22, 34, 240), outline=(*CRIMSON, 255), width=4)
            if rise_b > 0.2:
                draw_outlined_text(d, (rx - d.textlength("19.0%", font=f_v) * 0.5, base_y - h_mel - 72), "19.0%", f_v, (*CRIMSON, 255), stroke_w=5)
                draw_outlined_text(d, (rx - d.textlength("长期褪黑素组", font=f_t) * 0.5, base_y + 22), "长期褪黑素组", f_t, (*GOLD, 250), stroke_w=4)

            # Impact stamp 3.5x at 3.55s drum hit
            if lt >= 3.30:
                sp = ease_out_back(clamp((lt - 3.30) / 0.22))
                fs = font("title", int(112 * clamp(sp, 0.5, 1.15)))
                st = "3.5×"
                sx = 540 - d.textlength(st, font=fs) * 0.5
                draw_bloom(canvas, 540, 620, 160, GOLD, 150)
                d = ImageDraw.Draw(canvas, "RGBA")
                draw_outlined_text(d, (sx, 545), st, fs, (*GOLD, 255), stroke_w=8)

        elif b_idx == 4:
            # Beat 5: Dual risk warning cards + accelerating ECG into Silence Drop!
            zoom = 1.04 + 0.12 * bp
            raw_im = media.get_photo_frame("insomnia-night.jpg", zoom=zoom)
            canvas = grade_frame(raw_im, (85, 16, 26), 0.52, darkness=0.56, contrast=1.26)
            d = ImageDraw.Draw(canvas, "RGBA")
            draw_ecg_wave(canvas, d, 955.0, t, AMBER, amp=85.0, bpm=155.0, alpha=215)
            cards = [
                ("5年全因风险", "7.8% vs 4.3%", "几乎翻倍", CRIMSON, 470),
                ("间隔90天开2次处方", "心衰风险仍高", "+82%", GOLD, 675),
            ]
            for i_c, (k_t, sub_t, big_t, col, cy) in enumerate(cards):
                cp = ease_out(clamp((lt - i_c * 1.10) / 0.35))
                if cp > 0.02:
                    a = int(245 * cp)
                    y_off = int((1.0 - cp) * 35)
                    d.rounded_rectangle(
                        (95, cy + y_off, W - 95, cy + 165 + y_off),
                        radius=22,
                        fill=(20, 14, 24, int(a * 0.88)),
                        outline=(*col, a),
                        width=3,
                    )
                    fk, fs, fb = font("zh", 34), font("zh", 28), font("title", 64)
                    d.text((135, cy + 28 + y_off), k_t, font=fk, fill=(*WHITE, a))
                    d.text((135, cy + 88 + y_off), sub_t, font=fs, fill=(*SILVER, a))
                    bw = d.textlength(big_t, font=fb)
                    draw_outlined_text(d, (W - 135 - bw, cy + 44 + y_off), big_t, fb, (*col, a), stroke_w=5)

        elif b_idx == 5:
            # Beat 6: THE BIG REVERSAL! Warm Sapphire-Teal Medical Clarity + Real broll-04
            zoom = 1.0 + 0.10 * bp
            raw_im = media.get_clip_frame("broll-04.mp4", lt, zoom=zoom)
            canvas = grade_frame(raw_im, (14, 52, 68), 0.45, darkness=0.46, contrast=1.22)
            draw_bloom(canvas, W * 0.5, 700, 260, CYAN, 105)
            d = ImageDraw.Draw(canvas, "RGBA")
            # Crisp central medical clarity card
            cp = ease_out_back(clamp(lt / 0.30))
            d.rounded_rectangle(
                (110, 560, W - 110, 865),
                radius=28,
                fill=(10, 24, 36, 215),
                outline=(*CYAN, 235),
                width=3,
            )
            f1 = font("zh", 48)
            f2 = font("zh", 32)
            t1 = "强相关  不等于  直接因果"
            draw_outlined_text(d, ((W - d.textlength(t1, font=f1)) * 0.5, 618), t1, f1, (*CYAN, 255), stroke_w=5)
            t2 = "AHA 会议初步观察性研究"
            d.text(((W - d.textlength(t2, font=f2)) * 0.5, 712), t2, font=f2, fill=(*GOLD, 240))
            t3 = "尚未证实褪黑素直接导致心衰"
            d.text(((W - d.textlength(t3, font=f2)) * 0.5, 772), t3, font=f2, fill=(*WHITE, 230))

        elif b_idx == 6:
            # Beat 7: Clear Green vs Red Actionable Contrast Card
            zoom = 1.02 + 0.10 * bp
            raw_im = media.get_clip_frame("broll-04.mp4", lt + 4.5, zoom=zoom)
            canvas = grade_frame(raw_im, (22, 42, 52), 0.44, darkness=0.50, contrast=1.20)
            d = ImageDraw.Draw(canvas, "RGBA")
            # Two high-contrast side-by-side decision boxes
            boxes = [
                (90, 520, "短期倒时差", "遵医嘱短期用", "相对安全", EMERALD, 0.15),
                (555, 990, "长期重度失眠", "自行当糖常年吃", "高危隐患", CRIMSON, 1.35),
            ]
            for x0, x1, title_b, sub_b, tag_b, col, delay in boxes:
                cp = ease_out(clamp((lt - delay) / 0.32))
                if cp > 0.02:
                    a = int(248 * cp)
                    y_off = int((1.0 - cp) * 28)
                    d.rounded_rectangle(
                        (x0, 520 + y_off, x1, 885 + y_off),
                        radius=26,
                        fill=(12, 20, 30, int(a * 0.90)),
                        outline=(*col, a),
                        width=4,
                    )
                    cx_b = (x0 + x1) * 0.5
                    ft, fs, fg = font("zh", 40), font("zh", 28), font("zh", 36)
                    draw_outlined_text(d, (cx_b - d.textlength(title_b, font=ft) * 0.5, 585 + y_off), title_b, ft, (*WHITE, a), stroke_w=4)
                    d.text((cx_b - d.textlength(sub_b, font=fs) * 0.5, 668 + y_off), sub_b, font=fs, fill=(*SILVER, a))
                    d.rounded_rectangle((cx_b - 115, 745 + y_off, cx_b + 115, 818 + y_off), radius=20, fill=(*col, int(a * 0.25)), outline=(*col, a), width=2)
                    draw_outlined_text(d, (cx_b - d.textlength(tag_b, font=fg) * 0.5, 758 + y_off), tag_b, fg, (*col, a), stroke_w=3)

        else:
            # Beat 8: Warm Golden Dawn Finale + High-Share Interactive Card (strictly above HUD)
            zoom = 1.0 + 0.08 * bp
            raw_im = media.get_photo_frame("hero-melatonin-pills.jpg", zoom=zoom)
            canvas = grade_frame(raw_im, (62, 42, 16), 0.46, darkness=0.48, contrast=1.18)
            draw_bloom(canvas, W * 0.5, 660, 320, AMBER, 115)
            d = ImageDraw.Draw(canvas, "RGBA")
            # 3-bullet high-value summary card
            d.rounded_rectangle((88, 505, W - 88, 795), radius=26, fill=(14, 18, 28, 222), outline=(*GOLD, 230), width=3)
            items = [
                ("01", "长服超1年：心衰风险高约90%、住院高3.5倍", CRIMSON),
                ("02", "属观察性研究：强相关未定因果，莫盲目恐慌", CYAN),
                ("03", "长期失眠先查病因，切忌把褪黑素当糖常吃", EMERALD),
            ]
            f_num, f_it = font("zh", 28), font("zh", 31)
            for k, (num_k, txt_k, col_k) in enumerate(items):
                yk = 548 + k * 80
                d.rounded_rectangle((118, yk - 4, 184, yk + 42), radius=10, fill=(22, 26, 38, 230), outline=(*col_k, 240), width=3)
                nw = d.textlength(num_k, font=f_num)
                d.text((151 - nw * 0.5, yk + 4), num_k, font=f_num, fill=(*col_k, 255))
                d.text((202, yk + 4), txt_k, font=f_it, fill=(*WHITE, 245))

            # Share & Comment CTA pill (y=835..1065, zero HUD overlap!)
            d.rounded_rectangle((88, 835, W - 88, 1065), radius=26, fill=(24, 18, 12, 232), outline=(*GOLD, 245), width=3)
            f_q1, f_q2, f_q3 = font("zh", 26), font("zh", 38), font("zh", 26)
            l1 = "评论区留一句 · 顺手转发给家人"
            l2 = "你或身边人吃过褪黑素吗？效果如何？"
            l3 = "点个「推荐」  ·  关注「现象背面」"
            d.text(((W - d.textlength(l1, font=f_q1)) * 0.5, 862), l1, font=f_q1, fill=(*GOLD, 240))
            draw_outlined_text(d, ((W - d.textlength(l2, font=f_q2)) * 0.5, 916), l2, f_q2, (*WHITE, 255), stroke_w=4)
            d.text(((W - d.textlength(l3, font=f_q3)) * 0.5, 998), l3, font=f_q3, fill=(*CYAN, 235))

        # --- WHITE-GOLD FLASH CUT AT PIVOT (0.14s) & BEAT 1 SHOCK (0.10s) ---
        flash = 0.0
        dt_piv = t - pivot_t
        if -0.02 <= dt_piv < 0.16:
            flash = max(flash, 0.88 * (1.0 - abs(dt_piv) / 0.16))
        dt_b1 = t - (timed[0].t0 + 1.85)
        if 0.0 <= dt_b1 < 0.12:
            flash = max(flash, 0.55 * (1.0 - dt_b1 / 0.12))

        # --- COMPOSITE TOP BADGE, PROGRESS BAR, AND KINETIC CAPTIONS ---
        d_ui = ImageDraw.Draw(canvas, "RGBA")
        draw_top_badge_and_progress(d_ui, t, duration, pivot_t)
        draw_kinetic_caption(canvas, timed, t)

        rgb = canvas.convert("RGB")
        if flash > 0.02:
            arr = np.asarray(rgb, dtype=np.float32)
            fl_col = np.array([255.0, 245.0, 220.0] if dt_piv > -0.05 else [255.0, 80.0, 90.0], dtype=np.float32)
            arr = np.clip(arr * (1.0 - flash) + fl_col * flash, 0, 255).astype(np.uint8)
            rgb = Image.fromarray(arr, mode="RGB")

        # Impact camera shake
        sx, sy = compute_shake_offset(timed, t)
        if sx != 0 or sy != 0:
            shifted = Image.new("RGB", (W, H), (8, 10, 16))
            shifted.paste(rgb, (sx, sy))
            rgb = shifted

        # Gentle fade-out only at very end (ZERO fade-in at Frame 0!)
        if duration - t < 0.65:
            fade = clamp((duration - t) / 0.65)
            rgb = Image.fromarray((np.asarray(rgb, dtype=np.float32) * fade).astype(np.uint8), mode="RGB")

        proc.stdin.write(rgb.tobytes())

    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("FFmpeg render failed")

    # Build 3x3 visual QC contact sheet
    qc_png = OUT_DIR / "qc_grid_v5_10x.png"
    build_contact_sheet(out_mp4, qc_png, duration)

    # Write updated WeChat Channels push_v5_10x.txt (pure 现象背面, zero AI风向标/Douyin residue)
    push_v5 = (
        "========================================\n"
        "微信视频号 10x 爆款发布包（v5 强反差电影版 · 现象背面）\n"
        "========================================\n\n"
        "【建议发布时间】\n"
        "明天 09:30–10:00（或 19:00–19:30，避开 12:00 午间红海）\n\n"
        "【短标题】（13字 · 零标点，直接填短标题栏）\n"
        "长期吃褪黑素心衰风险高九成\n\n"
        "【视频描述 + 话题标签】（全选复制）\n"
        "把褪黑素当糖吃？美国心脏协会 13 万人 5 年追踪拉响警报！\n"
        "• 连续服用褪黑素超过 1 年的人群，心衰风险高出约 90%\n"
        "• 心衰住院率 19.0% vs 对照组 6.6%，暴涨近 3.5 倍，5 年全因风险几乎翻倍\n"
        "• 科学家特别提醒：该研究属观察性初步发现，强相关 ≠ 直接因果，严重失眠本身也在伤害心脏\n\n"
        "短期倒时差相对安全，但长期失眠切忌自己当糖常年吃，一定要先找医生查清病因。\n\n"
        "👉 转发提醒身边爱熬夜、常吃褪黑素的家人朋友\n"
        "💬 你或家人吃过褪黑素吗？评论区说说你的感受\n\n"
        "#健康科普 #睡眠健康 #褪黑素 #硬核科普 #失眠 \n\n"
        "========================================\n"
        "【T+1 分钟置顶首评】（发布后立刻自评并置顶）\n"
        "💬 实话实说，你平时睡不着靠什么？\n"
        "1. 吃过褪黑素，感觉有用\n"
        "2. 吃过但没用，或者第二天更困\n"
        "3. 从来不吃，硬扛到天亮\n"
        "评论区打个数字，顺手转发提醒身边爱熬夜的朋友！\n\n"
        "【成片与封面文件】\n"
        f"主推成片（v5 强反差音画 3:4 版）：{out_mp4.name}\n"
        "视频号 3:4 封面：cover_shipinhao_3x4.png\n"
        "视频号 6:7 封面：cover_shipinhao_6x7.png\n"
    )
    (OUT_DIR / "push_v5_10x.txt").write_text(push_v5, encoding="utf-8")
    print(f"DONE! Video: {out_mp4} ({out_mp4.stat().st_size // 1024}KB) | QC: {qc_png}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
