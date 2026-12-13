#!/opt/homebrew/bin/python3.13
"""
Shared Production Engine for Style:
「星轨几何诗」(geo-poetry / Celestial Geometry)
Spec: 1280x720 (16:9), 30fps, 30.0s, H.264/AAC (-14 LUFS), Pure Chinese bottom captions,
minimalist constellation backdrop, one-shot mathematical evolution + 2D->3D dimensional leap.
"""

from __future__ import annotations

import math
import subprocess
import wave
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
W, H = 1280, 720
FPS = 30

FONT_ZH_PATH = str(ROOT / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf")
FONT_COVER_PATH = str(ROOT / "scripts/cover/fonts/YouSheBiaoTiHei.ttf")

GOLD = (247, 185, 85)
WARM_ORANGE = (255, 146, 84)
WHITE = (244, 247, 252)
SILVER = (168, 188, 214)
CYAN = (96, 214, 232)
CORAL = (246, 114, 128)
ROSE = (238, 126, 168)

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
_ORB_CACHE: dict[tuple[int, tuple[int, int, int]], Image.Image] = {}
_SPHERE_CACHE: dict[tuple[int, tuple[int, int, int]], Image.Image] = {}


def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key not in _FONT_CACHE:
        path = FONT_COVER_PATH if kind == "cover" else FONT_ZH_PATH
        _FONT_CACHE[key] = ImageFont.truetype(path, size)
    return _FONT_CACHE[key]


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * clamp(t)


def lerp_rgb(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = clamp(t)
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def ease_io(t: float) -> float:
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def ease_out(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


# ---------------------------------------------------------------------------
# 1. Celestial Constellation Backdrop (Subtle Deep-Space Vignette + Outer Constellations)
# ---------------------------------------------------------------------------
def make_celestial_backdrop(seed: int = 20261213) -> Image.Image:
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    dx = (xs - W * 0.5) / (W * 0.55)
    dy = (ys - H * 0.46) / (H * 0.62)
    r = np.clip(np.sqrt(dx * dx + dy * dy), 0.0, 1.3)
    # Deep sapphire center -> obsidian edges
    c_in = np.array([11.0, 21.0, 38.0], dtype=np.float32)
    c_out = np.array([4.0, 7.0, 15.0], dtype=np.float32)
    t = np.clip(r, 0.0, 1.0)[..., None]
    arr = (c_in * (1.0 - t) + c_out * t).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB").convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")

    rng = np.random.default_rng(seed)
    # Delicate outer-margin constellations (never crowding the center geometry)
    constellation_anchors = [
        (115, 130), (1140, 145), (140, 520), (1135, 515),
        (260, 95), (1010, 105),
    ]
    for ax, ay in constellation_anchors:
        pts = [(ax + float(rng.uniform(-75, 75)), ay + float(rng.uniform(-55, 55))) for _ in range(5)]
        for i in range(len(pts) - 1):
            d.line((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]), fill=(125, 155, 200, 32), width=1)
        for px, py in pts:
            d.ellipse((px - 2, py - 2, px + 2, py + 2), fill=(195, 218, 250, 75))

    # Fine background dust stars
    for _ in range(72):
        sx = int(rng.integers(18, W - 18))
        sy = int(rng.integers(18, H - 18))
        a = int(rng.integers(25, 95))
        d.ellipse((sx - 1, sy - 1, sx + 1, sy + 1), fill=(210, 226, 250, a))
    return img


# ---------------------------------------------------------------------------
# 2. True 3D Projection & Volumetric Light/Sphere Sprites
# ---------------------------------------------------------------------------
def project_3d(
    x: float,
    y: float,
    z: float,
    yaw_rad: float = 0.0,
    pitch_rad: float = 0.0,
    cx: float = W * 0.5,
    cy: float = H * 0.45,
    cam_dist: float = 780.0,
    fov: float = 760.0,
) -> tuple[float, float, float]:
    """Rotate (x, y, z) by yaw/pitch and perspective-project to 2D screen + depth scale."""
    cyw, syw = math.cos(yaw_rad), math.sin(yaw_rad)
    cph, sph = math.cos(pitch_rad), math.sin(pitch_rad)
    # Yaw around Y
    x1 = x * cyw + z * syw
    z1 = -x * syw + z * cyw
    # Pitch around X
    y2 = y * cph - z1 * sph
    z2 = y * sph + z1 * cph
    scale = fov / max(120.0, cam_dist + z2)
    return cx + x1 * scale, cy + y2 * scale, scale


def make_glow_orb(radius: int, rgb: tuple[int, int, int]) -> Image.Image:
    key = (radius, rgb)
    if key in _ORB_CACHE:
        return _ORB_CACHE[key]
    pad = max(14, int(radius * 2.2))
    sz = radius * 2 + pad * 2
    c = sz * 0.5
    ys, xs = np.mgrid[0:sz, 0:sz].astype(np.float32)
    d = np.sqrt((xs - c) ** 2 + (ys - c) ** 2) / max(1.0, float(radius))
    halo = np.exp(-d * d * 0.55)
    core = np.exp(-d * d * 3.8)
    col = np.array(rgb, dtype=np.float32)
    white = np.array([255.0, 252.0, 245.0], dtype=np.float32)
    out_rgb = col * (1.0 - core[..., None] * 0.72) + white * (core[..., None] * 0.72)
    alpha = np.clip(halo * 0.92 + core * 0.65, 0.0, 1.0)
    rgba = np.zeros((sz, sz, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(out_rgb, 0, 255).astype(np.uint8)
    rgba[..., 3] = (alpha * 255.0).astype(np.uint8)
    img = Image.fromarray(rgba, mode="RGBA")
    _ORB_CACHE[key] = img
    return img


def make_3d_matte_sphere(radius: int, rgb: tuple[int, int, int]) -> Image.Image:
    key = (radius, rgb)
    if key in _SPHERE_CACHE:
        return _SPHERE_CACHE[key]
    sz = radius * 2 + 6
    c = sz * 0.5
    ys, xs = np.mgrid[0:sz, 0:sz].astype(np.float32)
    nx = (xs - c) / max(1.0, float(radius))
    ny = (ys - c) / max(1.0, float(radius))
    r2 = nx * nx + ny * ny
    inside = r2 <= 1.0
    nz = np.sqrt(np.clip(1.0 - r2, 0.0, 1.0))

    ndotl = np.clip(nx * (-0.45) + ny * (-0.52) + nz * 0.72, 0.0, 1.0)
    fresnel = (1.0 - nz) ** 2.4
    spec = np.clip(nx * (-0.28) + ny * (-0.36) + nz * 0.89, 0.0, 1.0) ** 32.0
    base = np.array(rgb, dtype=np.float32)
    out_rgb = (
        base * (0.28 + 0.88 * ndotl[..., None])
        + (base * 0.55 + 90.0) * (fresnel[..., None] * 0.55)
        + np.array([255.0, 248.0, 232.0], dtype=np.float32) * (spec[..., None] * 0.65)
    )
    edge_a = np.clip((1.0 - np.sqrt(np.clip(r2, 0.0, 4.0))) * radius * 1.4, 0.0, 1.0)
    rgba = np.zeros((sz, sz, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(out_rgb, 0, 255).astype(np.uint8)
    rgba[..., 3] = np.where(inside, (edge_a * 255.0).astype(np.uint8), 0)
    img = Image.fromarray(rgba, mode="RGBA")
    _SPHERE_CACHE[key] = img
    return img


def paste_centered(canvas: Image.Image, sprite: Image.Image, x: float, y: float) -> None:
    sw, sh = sprite.size
    canvas.alpha_composite(sprite, (int(x - sw * 0.5), int(y - sh * 0.5)))


# ---------------------------------------------------------------------------
# 3. Minimalist Bottom-Centered Pure-Chinese Captions & Subtle Math Tag
# ---------------------------------------------------------------------------
def draw_geo_poetry_caption(
    d: ImageDraw.ImageDraw,
    captions: list[tuple[float, float, str, list[str]]],
    t: float,
    y: int = 626,
) -> None:
    for t0, t1, text, highlights in captions:
        if t0 <= t < t1:
            a = int(255 * min(clamp((t - t0) / 0.30), clamp((t1 - t) / 0.25)))
            sz = 38 if len(text) <= 18 else 34
            f = font("zh", sz)
            runs: list[tuple[str, bool]] = []
            i = 0
            while i < len(text):
                matched = None
                for h in highlights:
                    if h and text.startswith(h, i):
                        matched = h
                        break
                if matched:
                    runs.append((matched, True))
                    i += len(matched)
                else:
                    if runs and not runs[-1][1]:
                        runs[-1] = (runs[-1][0] + text[i], False)
                    else:
                        runs.append((text[i], False))
                    i += 1
            total_w = sum(d.textlength(seg, font=f) for seg, _ in runs)
            x = (W - total_w) * 0.5
            for seg, is_hi in runs:
                col = (*GOLD, a) if is_hi else (*WHITE, a)
                d.text((x + 2, y + 2), seg, font=f, fill=(0, 0, 0, int(a * 0.7)))
                d.text((x, y), seg, font=f, fill=col)
                x += d.textlength(seg, font=f)
            break


def draw_subtle_math_tag(d: ImageDraw.ImageDraw, label: str, alpha: float) -> None:
    a = int(175 * clamp(alpha))
    if a <= 4:
        return
    d.text((44, 34), label, font=font("zh", 20), fill=(*SILVER, a))


# ---------------------------------------------------------------------------
# 4. Celestial Minimalist Piano + Crystal Pad Synthesizer (-14 LUFS, 30s)
# ---------------------------------------------------------------------------
def synth_celestial_bgm(
    wav_path: Path,
    mp3_path: Path,
    duration: float = 30.0,
    key_shift: int = 0,
    tempo_bpm: float = 82.0,
) -> None:
    sr = 44100
    n_samples = int((duration + 0.5) * sr)
    buf_l = np.zeros(n_samples, dtype=np.float64)
    buf_r = np.zeros(n_samples, dtype=np.float64)

    def m2hz(m: float) -> float:
        return 440.0 * (2.0 ** (((m + key_shift) - 69.0) / 12.0))

    def add_chime(start_s: float, midi: float, dur_s: float, vel: float = 0.20, pan: float = 0.0):
        i0 = int(start_s * sr)
        length = int(min(dur_s + 2.2, duration + 0.4 - start_s) * sr)
        if i0 >= n_samples or length <= 10:
            return
        i1 = min(n_samples, i0 + length)
        t = np.arange(i1 - i0, dtype=np.float64) / sr
        f0 = m2hz(midi)
        env = (1.0 - np.exp(-t / 0.008)) * np.exp(-t / (1.5 + 0.35 * clamp((76 - midi) / 24.0)))
        sig = (
            1.00 * np.sin(2.0 * math.pi * f0 * t)
            + 0.35 * np.sin(2.0 * math.pi * 2.0 * f0 * t) * np.exp(-t / 0.9)
            + 0.14 * np.sin(2.0 * math.pi * 3.0 * f0 * t) * np.exp(-t / 0.45)
        ) * env * vel
        buf_l[i0:i1] += sig * math.cos((pan + 1.0) * math.pi * 0.25)
        buf_r[i0:i1] += sig * math.sin((pan + 1.0) * math.pi * 0.25)

    def add_pad(start_s: float, midis: list[int], dur_s: float, vel: float = 0.048):
        i0 = int(start_s * sr)
        i1 = min(n_samples, int((start_s + dur_s) * sr))
        if i0 >= i1:
            return
        t = np.arange(i1 - i0, dtype=np.float64) / sr
        env = np.minimum(1.0, t / 1.1) * np.minimum(1.0, np.maximum(0.0, (dur_s - t) / 1.4))
        pl = np.zeros_like(t)
        pr = np.zeros_like(t)
        for idx, m in enumerate(midis):
            f = m2hz(m)
            det = 1.0 + (idx - 1) * 0.0016
            pl += np.sin(2.0 * math.pi * f * t) * 0.6
            pr += np.sin(2.0 * math.pi * f * det * t) * 0.6
        buf_l[i0:i1] += pl * env * vel
        buf_r[i0:i1] += pr * env * vel

    beat = 60.0 / tempo_bpm
    # 10 bars -> ~29.3s at 82 BPM; lift into radiant major shimmer at bar 6 (~17.5s, 2D->3D leap!)
    progression = [
        (45, [57, 60, 64], [(0.0, 72, 0.18), (1.5, 76, 0.17), (3.0, 72, 0.15)]),
        (41, [53, 57, 60], [(0.0, 69, 0.18), (2.0, 72, 0.17), (3.0, 74, 0.16)]),
        (48, [55, 60, 64], [(0.0, 76, 0.19), (1.5, 74, 0.16), (3.0, 72, 0.16)]),
        (43, [55, 59, 62], [(0.0, 71, 0.18), (2.0, 74, 0.17)]),
        (45, [57, 60, 64], [(0.0, 76, 0.20), (1.5, 79, 0.19), (3.0, 76, 0.17)]),
        (41, [53, 57, 64], [(0.0, 74, 0.20), (2.0, 72, 0.18), (3.0, 69, 0.17)]),
        # Bar 6+: 2D->3D dimensional lift!
        (48, [60, 64, 67, 72], [(0.0, 79, 0.24), (1.5, 81, 0.22), (3.0, 79, 0.20)]),
        (43, [59, 62, 67, 71], [(0.0, 76, 0.22), (2.0, 74, 0.19), (3.0, 72, 0.18)]),
        (41, [57, 60, 65, 69], [(0.0, 74, 0.22), (1.5, 76, 0.21), (3.0, 72, 0.19)]),
        (48, [60, 64, 67, 72], [(0.0, 76, 0.21), (2.0, 72, 0.18)]),
        (48, [60, 64, 67], [(0.0, 72, 0.16)]),
    ]
    for b_idx, (bass, chord, mel) in enumerate(progression):
        t0 = b_idx * 4.0 * beat
        if t0 >= duration:
            break
        lift = b_idx >= 6
        add_pad(t0, [bass + 12] + chord[:3], 4.2 * beat, vel=0.068 if lift else 0.036)
        add_chime(t0, bass, 3.6 * beat, vel=0.22 if lift else 0.18, pan=-0.22)
        for k, m in enumerate(chord[:3]):
            add_chime(t0 + (0.5 + k * 0.5) * beat, m, 2.2 * beat, vel=0.11, pan=-0.12 + k * 0.12)
        for boff, m, vel in mel:
            add_chime(t0 + boff * beat, m, 2.4 * beat, vel=vel, pan=0.20)

    rev_l, rev_r = buf_l.copy(), buf_r.copy()
    for dms, g in [(47, 0.24), (97, 0.18), (173, 0.12), (263, 0.08)]:
        ds = int(dms * sr / 1000.0)
        rev_l[ds:] += buf_r[:-ds] * g
        rev_r[ds:] += buf_l[:-ds] * g

    t_all = np.arange(n_samples) / sr
    fade = np.minimum(1.0, t_all / 0.9) * np.minimum(1.0, np.maximum(0.0, (duration - t_all) / 1.8))
    rev_l *= fade
    rev_r *= fade
    peak = max(np.max(np.abs(rev_l)), np.max(np.abs(rev_r)), 1e-6)
    pcm = np.clip(np.stack([rev_l / peak * 0.84, rev_r / peak * 0.84], axis=1) * 32767.0, -32768, 32767).astype(np.int16)
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    subprocess.run(
        [
            "/opt/homebrew/bin/ffmpeg", "-y", "-v", "error", "-i", str(wav_path),
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-t", f"{duration:.2f}",
            "-c:a", "libmp3lame", "-b:a", "192k", str(mp3_path),
        ],
        check=True,
    )


# ---------------------------------------------------------------------------
# 5. Seamless Covers + Publish Docs + End-to-End Pipeline
# ---------------------------------------------------------------------------
def _apply_vignette(img: Image.Image, top_h: int, top_a: int, bot_h: int = 0, bot_a: int = 0) -> Image.Image:
    w, h = img.size
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov, "RGBA")
    for y in range(top_h):
        a = int(top_a * ((1.0 - y / max(top_h, 1)) ** 1.6))
        od.line((0, y, w, y), fill=(4, 7, 15, a))
    for y in range(h - bot_h, h):
        a = int(bot_a * (((y - (h - bot_h)) / max(bot_h, 1)) ** 1.6))
        od.line((0, y, w, y), fill=(4, 7, 15, a))
    out = img.convert("RGBA")
    out.alpha_composite(ov)
    return out


def render_geo_poetry_episode(
    slug: str,
    ep_dir: Path,
    out_dir: Path,
    duration: float,
    render_frame_fn: Callable[[int, bool], Image.Image],
    hero_time_s: float,
    badge_text: str,
    title_16x9: tuple[str, str],
    title_3x4: tuple[str, str],
    bottom_pill: str,
    short_title: str,
    desc_body: str,
    tags: list[str],
    pinned_comment: str,
    followup_comment: str,
    originality_md: str,
    bgm_key_shift: int = 0,
    bgm_tempo_bpm: float = 82.0,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    wav_path = ep_dir / f"bgm_{slug}.wav"
    mp3_path = ep_dir / f"bgm_{slug}.mp3"
    synth_celestial_bgm(wav_path, mp3_path, duration=duration, key_shift=bgm_key_shift, tempo_bpm=bgm_tempo_bpm)

    out_mp4 = out_dir / f"{slug}.mp4"
    n_frames = int(duration * FPS)
    cmd = [
        "/opt/homebrew/bin/ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-i", str(mp3_path),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for idx in range(n_frames):
        proc.stdin.write(render_frame_fn(idx, True).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg failed for {slug}")

    # Clean hero frame (no bottom captions) for seamless covers
    hero = render_frame_fn(int(hero_time_s * FPS), False)

    # 16:9 cover
    c16 = _apply_vignette(hero, top_h=270, top_a=205)
    d = ImageDraw.Draw(c16, "RGBA")
    for txt, fnt, col, yy in [
        (title_16x9[0], font("cover", 80), WHITE, 46),
        (title_16x9[1], font("cover", 92), GOLD, 138),
    ]:
        tw = d.textlength(txt, font=fnt)
        d.text(((W - tw) * 0.5 + 3, yy + 4), txt, font=fnt, fill=(0, 0, 0, 175))
        d.text(((W - tw) * 0.5, yy), txt, font=fnt, fill=(*col, 255))
    c16.convert("RGB").save(out_dir / "cover_16x9.png")
    c16.convert("RGB").save(out_dir / "cover.png")

    # 3:4 & 6:7 WeChat Channels covers
    cw, ch = 1080, 1440
    scale = (cw * 1.04) / W
    rw, rh = int(W * scale), int(H * scale)
    bg = hero.resize((rw, rh), Image.Resampling.LANCZOS).convert("RGBA")
    # Feather top & bottom of hero so it melts seamlessly into deep-space canvas
    bg_mask = Image.new("L", (rw, rh), 255)
    md = ImageDraw.Draw(bg_mask)
    for y_m in range(90):
        v = int(255 * (y_m / 90.0))
        md.line((0, y_m, rw, y_m), fill=v)
        md.line((0, rh - 1 - y_m, rw, rh - 1 - y_m), fill=v)
    bg.putalpha(bg_mask)
    c34 = Image.new("RGBA", (cw, ch), (5, 9, 18, 255))
    x0 = (rw - cw) // 2
    c34.alpha_composite(bg.crop((x0, 0, x0 + cw, rh)), (0, 500))
    c34 = _apply_vignette(c34, top_h=560, top_a=185, bot_h=300, bot_a=195)
    d = ImageDraw.Draw(c34, "RGBA")

    d.rounded_rectangle((68, 178, 286, 236), radius=29, fill=(*GOLD, 240))
    d.text((177 - d.textlength(badge_text, font=font("zh", 28)) * 0.5, 191), badge_text, font=font("zh", 28), fill=(12, 18, 28, 255))

    def _fit_cover_font(text: str, max_w: float = cw - 110, start_sz: int = 144) -> ImageFont.FreeTypeFont:
        for sz in range(start_sz, 84, -4):
            f_try = font("cover", sz)
            if d.textlength(text, font=f_try) <= max_w:
                return f_try
        return font("cover", 84)

    for ln, col, yy in [(title_3x4[0], WHITE, 268), (title_3x4[1], GOLD, 422)]:
        fm = _fit_cover_font(ln)
        tw = d.textlength(ln, font=fm)
        d.text(((cw - tw) * 0.5 + 4, yy + 6), ln, font=fm, fill=(0, 0, 0, 185))
        d.text(((cw - tw) * 0.5, yy), ln, font=fm, fill=(*col, 255))

    fs = font("zh", 40)
    sw = d.textlength(bottom_pill, font=fs)
    d.rounded_rectangle(((cw - sw) * 0.5 - 36, 1175, (cw + sw) * 0.5 + 36, 1245), radius=35, fill=(10, 16, 28, 225), outline=(*GOLD, 210), width=3)
    d.text(((cw - sw) * 0.5, 1189), bottom_pill, font=fs, fill=(*GOLD, 255))
    c34.convert("RGB").save(out_dir / "cover_shipinhao_3x4.png")
    c34.crop((0, 90, 1080, 1350)).convert("RGB").save(out_dir / "cover_shipinhao_6x7.png")

    tag_str = "".join(f"#{t} " for t in tags)
    push_txt = (
        "========================================\n"
        "微信视频号发布文案（星轨几何诗 · geo-poetry）\n"
        "========================================\n\n"
        f"【短标题】（{len(short_title)}字 · 零标点）\n"
        f"{short_title}\n\n"
        "【视频描述】（可直接全选复制）\n"
        f"{desc_body.strip()}\n\n"
        f"{tag_str}\n\n"
        "========================================\n"
        "【置顶首评】（发布后 1 分钟内自评置顶）\n"
        f"{pinned_comment.strip()}\n\n"
        "【5 分钟补刀神评】\n"
        f"{followup_comment.strip()}\n"
    )
    (out_dir / "push.txt").write_text(push_txt, encoding="utf-8")
    (out_dir / "ORIGINALITY.md").write_text(originality_md, encoding="utf-8")
    return out_mp4
