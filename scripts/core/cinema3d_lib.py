#!/opt/homebrew/bin/python3.13
"""
Shared 100% Local Zero-API 3D Spatial Cinematography + 3D SDF Character Library.
Used by all 75s silent Douyin emotional episodes in kepu-video.
"""
from __future__ import annotations

import math
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.core.character_3d import render_character_sprite

WORKBENCH_CACHE_DIR = ROOT / "workbench" / ".run"
W, H = 1280, 720
FPS = 30

FONT_CANDIDATES = [
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
]


def load_font(size: int) -> ImageFont.FreeTypeFont:
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# 3D Perspective Camera (+X right, +Y up, +Z forward)
# ---------------------------------------------------------------------------
class Camera3D:
    def __init__(self, eye: tuple[float, float, float], target: tuple[float, float, float], fov_deg: float = 55.0, up: tuple[float, float, float] = (0.0, 1.0, 0.0)):
        self.eye = np.array(eye, dtype=np.float64)
        self.target = np.array(target, dtype=np.float64)
        fwd = self.target - self.eye
        self.fwd = fwd / (np.linalg.norm(fwd) + 1e-9)
        right = np.cross(np.array(up, dtype=np.float64), self.fwd)
        self.right = right / (np.linalg.norm(right) + 1e-9)
        self.up = np.cross(self.fwd, self.right)
        self.f = (W * 0.5) / math.tan(math.radians(fov_deg) * 0.5)

    def project(self, pt: tuple[float, float, float] | np.ndarray) -> tuple[float, float, float] | None:
        v = np.asarray(pt, dtype=np.float64) - self.eye
        z = float(np.dot(v, self.fwd))
        if z <= 0.12:
            return None
        x = float(np.dot(v, self.right))
        y = float(np.dot(v, self.up))
        return W * 0.5 + (x / z) * self.f, H * 0.5 - (y / z) * self.f, z

    def project_poly(self, pts: list[tuple[float, float, float]]) -> tuple[list[tuple[float, float]], float] | None:
        out, zs = [], []
        for p in pts:
            pr = self.project(p)
            if pr is None:
                return None
            out.append((pr[0], pr[1]))
            zs.append(pr[2])
        return out, sum(zs) / len(zs)


def composite_layer(base: Image.Image, draw_fn: Callable[[ImageDraw.ImageDraw], None], blur_radius: int = 0) -> Image.Image:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(layer))
    if blur_radius > 0:
        layer = layer.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    return Image.alpha_composite(base, layer)


def draw_3d_box(
    cam: Camera3D,
    faces: list[tuple[float, list[tuple[float, float]], tuple[int, int, int, int], tuple[int, int, int, int] | None]],
    cx: float, cy: float, cz: float,
    sx: float, sy: float, sz: float,
    col_front: tuple[int, int, int, int],
    col_side: tuple[int, int, int, int],
    col_top: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] | None = None,
) -> None:
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    v = [
        (cx - hx, cy - hy, cz - hz), (cx + hx, cy - hy, cz - hz),
        (cx + hx, cy + hy, cz - hz), (cx - hx, cy + hy, cz - hz),
        (cx - hx, cy - hy, cz + hz), (cx + hx, cy - hy, cz + hz),
        (cx + hx, cy + hy, cz + hz), (cx - hx, cy + hy, cz + hz),
    ]
    for pts, col in (
        ([v[0], v[1], v[2], v[3]], col_front),
        ([v[4], v[5], v[6], v[7]], col_front),
        ([v[0], v[4], v[7], v[3]], col_side),
        ([v[1], v[5], v[6], v[2]], col_side),
        ([v[3], v[2], v[6], v[7]], col_top),
    ):
        pr = cam.project_poly(pts)
        if pr is not None:
            faces.append((pr[1], pr[0], col, outline))


# ---------------------------------------------------------------------------
# True 3D SDF Character Sprite Cache (Multi-Threaded Pre-Bake)
# ---------------------------------------------------------------------------
class SDFCharacterBank:
    def __init__(self) -> None:
        self._cache: dict[tuple[str, int, int, str, int, int], Image.Image] = {}

    def prebake(self, specs: list[tuple[str, int, int, str, int]]) -> None:
        """specs: list of (char_id, yaw, pitch, pose, n_buckets)."""
        jobs: list[tuple[str, int, int, str, int, int]] = []
        for ch, yaw, pitch, pose, nb in specs:
            for ph_i in range(nb):
                jobs.append((ch, yaw, pitch, pose, nb, ph_i))
        unique = list(dict.fromkeys(jobs))

        def _work(key: tuple[str, int, int, str, int, int]) -> tuple[tuple[str, int, int, str, int, int], Image.Image]:
            ch, yaw, pitch, pose, nb, ph_i = key
            sp = render_character_sprite(
                ch, width=250, height=330,
                yaw_deg=float(yaw), pitch_deg=float(pitch),
                pose=pose, expression="normal",
                phase=ph_i / float(nb), bg_theme="dark", supersample=1,
            )
            return key, sp

        workers = max(2, min(8, os.cpu_count() or 4))
        print(f"🎨 Pre-baking {len(unique)} true 3D SDF character sprites on {workers} threads...", flush=True)
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for k, sp in ex.map(_work, unique):
                self._cache[k] = sp

    def place(
        self,
        img: Image.Image,
        cam: Camera3D,
        px: float, py: float, pz: float,
        *,
        char_id: str = "B",
        height: float = 1.76,
        yaw: int = 0,
        pitch: int = 6,
        pose: str = "idle",
        phase: float = 0.0,
        n_buckets: int = 8,
        tint_rgb: tuple[float, float, float] = (1.0, 1.0, 1.0),
    ) -> Image.Image:
        p_foot = cam.project((px, py, pz))
        p_head = cam.project((px, py + height, pz))
        if p_foot is None or p_head is None:
            return img
        fx, fy, _ = p_foot
        _, hy, _ = p_head
        sh = abs(fy - hy)
        if sh < 14:
            return img

        target_h = max(20, int(round(sh * 1.28)))
        target_w = max(16, int(round(target_h * (250.0 / 330.0))))
        ph_i = int((phase % 1.0) * n_buckets) % n_buckets
        key = (char_id, yaw, pitch, pose, n_buckets, ph_i)
        if key not in self._cache:
            self._cache[key] = render_character_sprite(
                char_id, width=250, height=330,
                yaw_deg=float(yaw), pitch_deg=float(pitch),
                pose=pose, expression="normal",
                phase=ph_i / float(n_buckets), bg_theme="dark", supersample=1,
            )
        sp_res = self._cache[key].resize((target_w, target_h), Image.Resampling.LANCZOS)

        if tint_rgb != (1.0, 1.0, 1.0):
            arr = np.asarray(sp_res, dtype=np.float32)
            arr[..., 0] = np.clip(arr[..., 0] * tint_rgb[0], 0, 255)
            arr[..., 1] = np.clip(arr[..., 1] * tint_rgb[1], 0, 255)
            arr[..., 2] = np.clip(arr[..., 2] * tint_rgb[2], 0, 255)
            sp_res = Image.fromarray(arr.astype(np.uint8), mode="RGBA")

        def _sh(d: ImageDraw.ImageDraw) -> None:
            sw = sh * 0.34
            d.ellipse([fx - sw, fy - sh * 0.04, fx + sw * 1.1, fy + sh * 0.05], fill=(3, 5, 8, 150))
        img = composite_layer(img, _sh, blur_radius=max(2, int(sh * 0.025)))

        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        layer.paste(sp_res, (int(round(fx - target_w * 0.5)), int(round(fy - target_h * 0.88))), sp_res)
        return Image.alpha_composite(img, layer)


# ---------------------------------------------------------------------------
# Cinema Post-Processing, Subtitles, Covers & Full MP4 Pipeline
# ---------------------------------------------------------------------------
_YY, _XX = np.mgrid[0:H, 0:W].astype(np.float32)
_RR = np.sqrt(((_XX - W * 0.5) / (W * 0.5)) ** 2 + ((_YY - H * 0.5) / (H * 0.5)) ** 2)
_VIG_MASK = (1.0 - 0.33 * np.clip((_RR - 0.52) / 0.85, 0.0, 1.0) ** 1.75)[:, :, None]


def post_cinema(
    img: Image.Image,
    frame_idx: int,
    *,
    bloom_str: float = 0.62,
    grain_amp: float = 1.4,
    tilt_shift: bool = False,
    tilt_center: float = 0.52,
) -> Image.Image:
    rgb = img.convert("RGB")
    arr = np.asarray(rgb, dtype=np.float32)
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    mask = np.clip((lum - 165.0) / 90.0, 0.0, 1.0)[:, :, None]
    bright = Image.fromarray(np.clip(arr * mask, 0, 255).astype(np.uint8))
    glow = bright.filter(ImageFilter.GaussianBlur(radius=18))
    arr = np.clip(arr + np.asarray(glow, dtype=np.float32) * bloom_str, 0, 255)

    if tilt_shift:
        sharp_im = Image.fromarray(arr.astype(np.uint8))
        blur_im = sharp_im.filter(ImageFilter.GaussianBlur(radius=7))
        yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None, None]
        sm = np.exp(-((yy - tilt_center) / 0.25) ** 2)
        arr = arr * sm + np.asarray(blur_im, dtype=np.float32) * (1.0 - sm)

    arr *= _VIG_MASK
    rng = np.random.default_rng(frame_idx + 101)
    g = rng.normal(0.0, grain_amp, (H // 2, W // 2, 1)).astype(np.float32)
    arr = np.clip(arr + np.repeat(np.repeat(g, 2, axis=0), 2, axis=1), 0, 255)
    arr[:36, :, :] = 0
    arr[H - 36 :, :, :] = 0
    return Image.fromarray(arr.astype(np.uint8))


def draw_subtitles(img: Image.Image, t: float, captions: list[dict[str, Any]], f_title: ImageFont.FreeTypeFont, f_sub: ImageFont.FreeTypeFont) -> Image.Image:
    active = None
    for c in captions:
        if c["start"] <= t <= c["end"]:
            active = c
            break
    if not active:
        return img

    fade = 0.45
    alpha = 1.0
    if t - active["start"] < fade:
        alpha = max(0.0, (t - active["start"]) / fade)
    elif active["end"] - t < fade:
        alpha = max(0.0, (active["end"] - t) / fade)

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    scrim_h = 150
    for dy in range(scrim_h):
        a = int((dy / scrim_h) ** 1.4 * 145 * alpha)
        draw.line([(0, H - 36 - scrim_h + dy), (W, H - 36 - scrim_h + dy)], fill=(6, 9, 13, a))

    lines = active["lines"]
    is_title = bool(active.get("isTitle"))
    fnt = f_title if is_title else f_sub
    sizes = [draw.textbbox((0, 0), ln, font=fnt) for ln in lines]
    ws = [b[2] - b[0] for b in sizes]
    hs = [b[3] - b[1] for b in sizes]
    gap = 14 if is_title else 12
    total_h = sum(hs) + gap * max(0, len(lines) - 1)
    y_cur = (H // 2 - total_h // 2) if is_title else (H - 36 - 42 - total_h)

    ta, sa = int(248 * alpha), int(195 * alpha)
    color = (255, 240, 205, ta) if is_title else (248, 246, 240, ta)
    for ln, lw, lh in zip(lines, ws, hs):
        x = (W - lw) // 2
        for dx, dy in ((0, 2), (2, 2), (-1, 1)):
            draw.text((x + dx, y_cur + dy), ln, font=fnt, fill=(0, 0, 0, sa))
        draw.text((x, y_cur), ln, font=fnt, fill=color)
        y_cur += lh + gap

    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def render_covers(hero_rgb: Image.Image, out_dir: Path, title_lines: list[str], subtitle: str) -> None:
    specs = [
        ("cover.png", 1080, 1440),
        ("cover_3x4.png", 1080, 1440),
        ("cover_shipinhao_3x4.png", 1080, 1440),
        ("cover_shipinhao_6x7.png", 1080, 1260),
        ("cover_shipinhao_4x3.png", 1440, 1080),
        ("cover_16x9.png", 1280, 720),
    ]
    hero_clean = hero_rgb.crop((0, 36, hero_rgb.width, hero_rgb.height - 36))
    for fname, cw, ch in specs:
        sc = max(cw / hero_clean.width, ch / hero_clean.height)
        im = hero_clean.resize((int(round(hero_clean.width * sc)), int(round(hero_clean.height * sc))), Image.Resampling.LANCZOS)
        x0, y0 = (im.width - cw) // 2, (im.height - ch) // 2
        im = ImageEnhance.Contrast(im.crop((x0, y0, x0 + cw, y0 + ch))).enhance(1.06)

        ov = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        grad_h = int(ch * 0.48)
        for dy in range(grad_h):
            d.line([(0, ch - grad_h + dy), (cw, ch - grad_h + dy)], fill=(6, 9, 14, int((dy / grad_h) ** 1.5 * 215)))

        ts = max(44, int(min(cw, ch) * 0.086))
        ss = max(24, int(min(cw, ch) * 0.036))
        ft, fs = load_font(ts), load_font(ss)
        y_pos = int(ch * (0.55 if cw > ch else 0.64))
        for ln in title_lines:
            bb = d.textbbox((0, 0), ln, font=ft)
            lw, lh = bb[2] - bb[0], bb[3] - bb[1]
            x = (cw - lw) // 2
            d.text((x + 3, y_pos + 3), ln, font=ft, fill=(0, 0, 0, 215))
            d.text((x, y_pos), ln, font=ft, fill=(255, 242, 210, 252))
            y_pos += lh + int(ts * 0.24)
        bb = d.textbbox((0, 0), subtitle, font=fs)
        x = (cw - (bb[2] - bb[0])) // 2
        d.text((x + 2, y_pos + 16), subtitle, font=fs, fill=(0, 0, 0, 195))
        d.text((x, y_pos + 14), subtitle, font=fs, fill=(215, 226, 234, 238))
        Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB").save(out_dir / fname, quality=94)


def clear_workbench_cache() -> None:
    if WORKBENCH_CACHE_DIR.is_dir():
        for p in WORKBENCH_CACHE_DIR.glob("summary_cache.sqlite3*"):
            try:
                p.unlink()
            except Exception:
                pass


def render_5shot_episode(
    *,
    slug: str,
    shot_fns: list[Callable[[float, float], Image.Image]],
    captions: list[dict[str, Any]],
    cover_title_lines: list[str],
    cover_subtitle: str,
    hero_shot_idx: int = 2,
    shot_dur: float = 15.0,
    fade_sec: float = 0.85,
    bloom_str: float = 0.62,
    grain_amp: float = 1.4,
    tilt_shift_shots: set[int] | None = None,
) -> Path:
    out_dir = ROOT / "out" / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    mp4_path = out_dir / f"{slug}.mp4"

    total_sec = shot_dur * len(shot_fns)
    total_frames = int(round(total_sec * FPS))
    f_title = load_font(46)
    f_sub = load_font(34)
    ts_shots = tilt_shift_shots or set()

    env = os.environ.copy()
    env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-", "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(mp4_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    assert proc.stdin is not None

    print(f"=== Rendering {slug} ({total_sec:.1f}s, {len(shot_fns)} 3D shots, silent) ===", flush=True)
    hero_img: Image.Image | None = None
    hero_fi = int((hero_shot_idx * shot_dur + shot_dur * 0.48) * FPS)

    for fi in range(total_frames):
        t = fi / FPS
        idx = min(len(shot_fns) - 1, int(t // shot_dur))
        local_t = t - idx * shot_dur
        u = max(0.0, min(1.0, local_t / shot_dur))
        raw = shot_fns[idx](u, t)

        if idx + 1 < len(shot_fns) and (shot_dur - local_t) < fade_sec:
            blend = 1.0 - (shot_dur - local_t) / fade_sec
            blend = blend * blend * (3.0 - 2.0 * blend)
            nxt = shot_fns[idx + 1](0.0, t)
            raw = Image.blend(raw, nxt, blend)

        fin = post_cinema(raw, fi, bloom_str=bloom_str, grain_amp=grain_amp, tilt_shift=(idx in ts_shots))
        if fi == hero_fi:
            hero_img = fin.copy()

        if t < 1.0:
            fin = Image.fromarray((np.asarray(fin, dtype=np.float32) * t).astype(np.uint8))
        elif total_sec - t < 1.4:
            fin = Image.fromarray((np.asarray(fin, dtype=np.float32) * max(0.0, (total_sec - t) / 1.4)).astype(np.uint8))

        frame = draw_subtitles(fin, t, captions, f_title, f_sub)
        proc.stdin.write(frame.tobytes())
        if (fi + 1) % (FPS * 15) == 0:
            print(f"  [{slug}] {fi + 1}/{total_frames} frames ({(fi + 1) / FPS:.1f}s)", flush=True)

    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg error:\n{err[-600:]}")

    if hero_img is not None:
        render_covers(hero_img, out_dir, cover_title_lines, cover_subtitle)
    clear_workbench_cache()
    mb = mp4_path.stat().st_size / (1024 * 1024)
    print(f"=== DONE {slug}: {mp4_path} ({mb:.2f} MB, {total_sec:.1f}s, silent) ===", flush=True)
    return mp4_path
