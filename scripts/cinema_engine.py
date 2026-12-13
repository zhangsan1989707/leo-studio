#!/opt/homebrew/bin/python3.13
"""
Hybrid Cinema Engine for kepu-video Douyin Silent Emotional Videos (~75s).

Pipeline:
1. Reads `episodes/<slug>/storyboard.json` (6-8 cinema shots with camera moves,
   atmospheric style preset, and timed pure-Chinese subtitles).
2. Loads `public/episodes/<slug>/shots/shot_01.jpg` ... (supports .jpg/.jpeg/.png/.webp).
   If any shot is missing AND `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) is set in env
   or `.env`, automatically generates missing shots via `google.genai`.
3. Renders a smooth 1280x720 30fps silent H.264 MP4 (`-an`, `-movflags +faststart`)
   with subpixel Ken Burns camera motion (dolly_in, dolly_out, pan_left, pan_right,
   tilt_up, handheld), style-specific atmospheric overlays (film_grain, rain_bokeh,
   warm_dust, snow_drift, dusk_glow), crossfade transitions, letterbox bars, and
   crisp Douyin-safe Chinese subtitles.
4. Generates matching covers (`cover.png`, `cover_3x4.png`, `cover_16x9.png`,
   `cover_shipinhao_3x4.png`, `cover_shipinhao_6x7.png`, `cover_shipinhao_4x3.png`)
   from the hero shot and clears Workbench SQLite cache.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
OUT_ROOT = ROOT / "out"
PUBLIC_ROOT = ROOT / "public"
WORKBENCH_CACHE_DIR = ROOT / "workbench" / ".run"

W, H = 1280, 720
FPS = 30

FONT_CANDIDATES = [
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/Library/Fonts/Songti.ttc",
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


def load_env_key() -> str | None:
    for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        if os.environ.get(k):
            return os.environ[k].strip()
    env_file = ROOT / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k in ("GEMINI_API_KEY", "GOOGLE_API_KEY") and v:
                return v
    return None


def find_shot_file(shots_dir: Path, shot_id: str) -> Path | None:
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        p = shots_dir / f"{shot_id}{ext}"
        if p.is_file() and p.stat().st_size > 10_000:
            return p
    return None


def auto_generate_missing_shots(slug: str, shots: list[dict[str, Any]], shots_dir: Path) -> list[Path]:
    shots_dir.mkdir(parents=True, exist_ok=True)
    missing = [s for s in shots if find_shot_file(shots_dir, s["id"]) is None]
    if not missing:
        return [find_shot_file(shots_dir, s["id"]) for s in shots]  # type: ignore[misc]

    api_key = load_env_key()
    if not api_key:
        missing_names = [f"{s['id']}.jpg" for s in missing]
        raise FileNotFoundError(
            f"缺少分镜图片 ({len(missing)}/{len(shots)}): {', '.join(missing_names)}\n"
            f"请将图片放入: {shots_dir}\n"
            f"或在 {ROOT / '.env'} 中配置 GEMINI_API_KEY 后重新运行自动生图。"
        )

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    for s in missing:
        out_path = shots_dir / f"{s['id']}.jpg"
        print(f"  [GENAI] Generating {out_path.name}...", flush=True)
        resp = client.models.generate_images(
            model="imagen-3.0-generate-002",
            prompt=s["prompt"],
            config=types.GenerateImagesConfig(
                number_of_images=1,
                aspect_ratio="16:9",
                output_mime_type="image/jpeg",
            ),
        )
        img_bytes = resp.generated_images[0].image.image_bytes
        out_path.write_bytes(img_bytes)
        print(f"  [GENAI OK] {out_path.name} ({len(img_bytes) // 1024} KB)", flush=True)

    return [find_shot_file(shots_dir, s["id"]) for s in shots]  # type: ignore[misc]


def prepare_canvas_image(path: Path, target_w: int = 1600, target_h: int = 900) -> Image.Image:
    with Image.open(path) as im:
        rgb = im.convert("RGB")
        sc = max(target_w / rgb.width, target_h / rgb.height)
        nw = max(target_w, int(round(rgb.width * sc)))
        nh = max(target_h, int(round(rgb.height * sc)))
        rgb = rgb.resize((nw, nh), Image.Resampling.LANCZOS)
        x0 = (nw - target_w) // 2
        y0 = (nh - target_h) // 2
        return rgb.crop((x0, y0, x0 + target_w, y0 + target_h))


def ease_in_out(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def sample_camera_frame(src: Image.Image, progress: float, motion: str, t_sec: float) -> Image.Image:
    """Subpixel crop & resize for smooth 16:9 cinema camera movement."""
    sw, sh = src.size  # e.g., 1600 x 900
    e = ease_in_out(progress)

    # Default scale & center
    zoom = 1.08
    cx_norm = 0.5
    cy_norm = 0.5

    if motion == "dolly_in":
        zoom = 1.02 + 0.14 * e
    elif motion == "dolly_out":
        zoom = 1.16 - 0.14 * e
    elif motion == "pan_right":
        zoom = 1.14
        cx_norm = 0.44 + 0.12 * e
    elif motion == "pan_left":
        zoom = 1.14
        cx_norm = 0.56 - 0.12 * e
    elif motion == "tilt_up":
        zoom = 1.14
        cy_norm = 0.55 - 0.10 * e
    elif motion == "tilt_down":
        zoom = 1.14
        cy_norm = 0.45 + 0.10 * e
    elif motion == "handheld_push":
        zoom = 1.05 + 0.10 * e
        cx_norm = 0.5 + 0.008 * math.sin(t_sec * 1.1)
        cy_norm = 0.5 + 0.006 * math.cos(t_sec * 0.85)
    else:
        zoom = 1.04 + 0.10 * e

    crop_w = sw / zoom
    crop_h = sh / zoom
    x0 = max(0.0, min(sw - crop_w, cx_norm * sw - crop_w / 2.0))
    y0 = max(0.0, min(sh - crop_h, cy_norm * sh - crop_h / 2.0))
    return src.crop((x0, y0, x0 + crop_w, y0 + crop_h)).resize((W, H), Image.Resampling.BICUBIC)


def build_vignette_mask() -> np.ndarray:
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx - W / 2.0) / (W / 2.0)
    ny = (yy - H / 2.0) / (H / 2.0)
    r = np.sqrt(nx * nx + ny * ny)
    v = 1.0 - 0.32 * np.clip((r - 0.55) / 0.85, 0.0, 1.0) ** 1.8
    return v[:, :, None]


def apply_atmosphere(
    arr: np.ndarray,
    t_sec: float,
    atmosphere: str,
    vignette: np.ndarray,
    particles: list[tuple[float, float, float, float, float]],
) -> np.ndarray:
    out = arr.astype(np.float32) * vignette

    # Subtle animated particles (rain streaks / warm dust / snow / bokeh)
    if atmosphere in ("wong_rain", "rain_bokeh"):
        img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        for px, py, speed, length, alpha in particles:
            x = int((px * W - t_sec * speed * 14) % (W + 40)) - 20
            y = int((py * H + t_sec * speed * 210) % (H + 60)) - 30
            a = int(alpha * 70)
            draw.line([(x, y), (x - 2, y + int(length * 22))], fill=(185, 225, 220, a), width=1)
        out = np.asarray(Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB"), dtype=np.float32)

    elif atmosphere in ("warm_dust", "felt_cozy", "dusk_glow", "underground_gold"):
        img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        for px, py, speed, size, alpha in particles[:45]:
            x = int((px * W + math.sin(t_sec * 0.6 + px * 12) * 18) % W)
            y = int((py * H - t_sec * speed * 18) % H)
            r = max(1, int(size * 3.2))
            pulse = 0.55 + 0.45 * math.sin(t_sec * 1.8 + py * 10)
            a = int(alpha * pulse * 95)
            draw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 225, 165, a))
        out = np.asarray(Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB"), dtype=np.float32)

    elif atmosphere == "snow_drift":
        img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        for px, py, speed, size, alpha in particles[:60]:
            x = int((px * W + math.sin(t_sec * 0.9 + py * 8) * 24) % W)
            y = int((py * H + t_sec * speed * 55) % H)
            r = max(1, int(size * 2.6))
            a = int(alpha * 120)
            draw.ellipse([x - r, y - r, x + r, y + r], fill=(235, 245, 255, a))
        out = np.asarray(Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB"), dtype=np.float32)

    # Subtle 35mm film grain
    rng = np.random.default_rng(int(t_sec * FPS) + 42)
    grain_amp = 4.2 if atmosphere in ("wong_rain", "train_film") else 2.2
    grain = rng.normal(0.0, grain_amp, (H // 2, W // 2, 1)).astype(np.float32)
    grain = np.repeat(np.repeat(grain, 2, axis=0), 2, axis=1)
    out = np.clip(out + grain, 0, 255)

    # Subtle cinema letterbox bars (36px top & bottom)
    out[:36, :, :] = 0
    out[H - 36 :, :, :] = 0
    return out.astype(np.uint8)


def draw_subtitles(img: Image.Image, t_sec: float, captions: list[dict[str, Any]], font_main: ImageFont.FreeTypeFont, font_sub: ImageFont.FreeTypeFont) -> Image.Image:
    active = None
    for c in captions:
        if c["start"] <= t_sec <= c["end"]:
            active = c
            break
    if not active:
        return img

    fade = 0.45
    alpha = 1.0
    if t_sec - active["start"] < fade:
        alpha = max(0.0, (t_sec - active["start"]) / fade)
    elif active["end"] - t_sec < fade:
        alpha = max(0.0, (active["end"] - t_sec) / fade)

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Bottom gradient scrim for guaranteed readability
    scrim_h = 155
    for dy in range(scrim_h):
        a = int((dy / scrim_h) ** 1.4 * 145 * alpha)
        y = H - 36 - scrim_h + dy
        draw.line([(0, y), (W, y)], fill=(8, 10, 14, a))

    lines = active.get("lines") or [active.get("text", "")]
    is_title = bool(active.get("isTitle"))
    fnt = font_main if is_title else font_sub

    line_heights = []
    line_widths = []
    for ln in lines:
        bbox = draw.textbbox((0, 0), ln, font=fnt)
        line_widths.append(bbox[2] - bbox[0])
        line_heights.append(bbox[3] - bbox[1])

    gap = 14 if is_title else 12
    total_h = sum(line_heights) + gap * max(0, len(lines) - 1)
    base_y = (H // 2 - total_h // 2) if is_title else (H - 36 - 42 - total_h)

    y_cur = base_y
    text_a = int(248 * alpha)
    shadow_a = int(190 * alpha)
    for ln, lw, lh in zip(lines, line_widths, line_heights):
        x = (W - lw) // 2
        for dx, dy in ((0, 2), (2, 2), (-1, 1)):
            draw.text((x + dx, y_cur + dy), ln, font=fnt, fill=(0, 0, 0, shadow_a))
        color = (255, 240, 205, text_a) if is_title else (248, 246, 240, text_a)
        draw.text((x, y_cur), ln, font=fnt, fill=color)
        y_cur += lh + gap

    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def render_covers(hero_img_path: Path, out_dir: Path, title_lines: list[str], subtitle: str) -> None:
    specs = [
        ("cover.png", 1080, 1440),
        ("cover_3x4.png", 1080, 1440),
        ("cover_shipinhao_3x4.png", 1080, 1440),
        ("cover_shipinhao_6x7.png", 1080, 1260),
        ("cover_shipinhao_4x3.png", 1440, 1080),
        ("cover_16x9.png", 1280, 720),
    ]
    with Image.open(hero_img_path) as raw:
        rgb = raw.convert("RGB")
        for fname, cw, ch in specs:
            sc = max(cw / rgb.width, ch / rgb.height)
            im = rgb.resize((int(round(rgb.width * sc)), int(round(rgb.height * sc))), Image.Resampling.LANCZOS)
            x0 = (im.width - cw) // 2
            y0 = (im.height - ch) // 2
            im = im.crop((x0, y0, x0 + cw, y0 + ch))
            im = ImageEnhance.Contrast(im).enhance(1.06)

            overlay = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)

            # Bottom dark gradient for crisp cover typography
            grad_h = int(ch * 0.45)
            for dy in range(grad_h):
                a = int((dy / grad_h) ** 1.5 * 205)
                draw.line([(0, ch - grad_h + dy), (cw, ch - grad_h + dy)], fill=(6, 9, 14, a))

            title_size = max(44, int(cw * 0.068))
            sub_size = max(24, int(cw * 0.032))
            f_title = load_font(title_size)
            f_sub = load_font(sub_size)

            y_pos = int(ch * 0.66)
            for ln in title_lines:
                bb = draw.textbbox((0, 0), ln, font=f_title)
                lw, lh = bb[2] - bb[0], bb[3] - bb[1]
                x = (cw - lw) // 2
                draw.text((x + 3, y_pos + 3), ln, font=f_title, fill=(0, 0, 0, 210))
                draw.text((x, y_pos), ln, font=f_title, fill=(255, 243, 214, 252))
                y_pos += lh + int(title_size * 0.25)

            if subtitle:
                bb = draw.textbbox((0, 0), subtitle, font=f_sub)
                lw = bb[2] - bb[0]
                x = (cw - lw) // 2
                draw.text((x + 2, y_pos + 16), subtitle, font=f_sub, fill=(0, 0, 0, 190))
                draw.text((x, y_pos + 14), subtitle, font=f_sub, fill=(215, 224, 232, 235))

            final = Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB")
            final.save(out_dir / fname, quality=94)
            print(f"  [COVER OK] {fname} ({cw}x{ch})", flush=True)


def clear_workbench_cache() -> None:
    if not WORKBENCH_CACHE_DIR.is_dir():
        return
    for p in WORKBENCH_CACHE_DIR.glob("summary_cache.sqlite3*"):
        try:
            p.unlink()
        except Exception:
            pass


def render_episode(slug: str) -> None:
    ep_dir = ROOT / "episodes" / slug
    sb_path = ep_dir / "storyboard.json"
    if not sb_path.is_file():
        raise FileNotFoundError(f"未找到分镜配置: {sb_path}")

    sb = json.loads(sb_path.read_text(encoding="utf-8"))
    shots = sb["shots"]
    captions = sb["captions"]
    atmosphere = sb.get("atmosphere", "wong_rain")
    total_sec = float(sb.get("durationSec", sum(float(s["duration"]) for s in shots)))
    fade_sec = float(sb.get("transitionSec", 0.9))

    shots_dir = PUBLIC_ROOT / "episodes" / slug / "shots"
    shot_files = auto_generate_missing_shots(slug, shots, shots_dir)
    loaded_shots = [prepare_canvas_image(p) for p in shot_files]

    out_dir = OUT_ROOT / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    mp4_path = out_dir / f"{slug}.mp4"

    # Build shot timeline intervals
    timeline: list[dict[str, Any]] = []
    cur = 0.0
    for idx, s in enumerate(shots):
        dur = float(s["duration"])
        timeline.append({
            "idx": idx,
            "start": cur,
            "end": cur + dur,
            "dur": dur,
            "motion": s.get("motion", "dolly_in"),
        })
        cur += dur
    total_sec = cur
    total_frames = int(round(total_sec * FPS))

    rng = np.random.default_rng(12345)
    particles = [
        (float(rng.random()), float(rng.random()), float(0.6 + rng.random() * 0.9), float(0.5 + rng.random()), float(0.4 + rng.random() * 0.6))
        for _ in range(90)
    ]
    vignette = build_vignette_mask()
    font_main = load_font(46)
    font_sub = load_font(34)

    env = os.environ.copy()
    env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")

    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",
        "-an",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(mp4_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    assert proc.stdin is not None

    print(f"=== Rendering {slug}: {total_sec:.1f}s ({total_frames} frames, {len(shots)} shots, silent) ===", flush=True)
    for fi in range(total_frames):
        t = fi / FPS

        # Find active shot
        seg_i = len(timeline) - 1
        for i, seg in enumerate(timeline):
            if seg["start"] <= t < seg["end"]:
                seg_i = i
                break

        seg = timeline[seg_i]
        local_p = (t - seg["start"]) / max(0.001, seg["dur"])
        frame_img = sample_camera_frame(loaded_shots[seg_i], local_p, seg["motion"], t)

        # Smooth crossfade into next shot during the last `fade_sec`
        if seg_i + 1 < len(timeline) and (seg["end"] - t) < fade_sec:
            blend = 1.0 - (seg["end"] - t) / fade_sec
            blend = ease_in_out(blend)
            next_seg = timeline[seg_i + 1]
            next_img = sample_camera_frame(loaded_shots[seg_i + 1], 0.0, next_seg["motion"], t)
            frame_img = Image.blend(frame_img, next_img, blend)

        arr = apply_atmosphere(np.asarray(frame_img), t, atmosphere, vignette, particles)

        # Fade in from black (0-1.0s) and fade out to black (last 1.4s)
        if t < 1.0:
            arr = (arr.astype(np.float32) * (t / 1.0)).astype(np.uint8)
        elif total_sec - t < 1.4:
            arr = (arr.astype(np.float32) * max(0.0, (total_sec - t) / 1.4)).astype(np.uint8)

        final_img = draw_subtitles(Image.fromarray(arr), t, captions, font_main, font_sub)
        proc.stdin.write(final_img.tobytes())

        if (fi + 1) % (FPS * 10) == 0 or fi + 1 == total_frames:
            print(f"  progress: {fi + 1}/{total_frames} frames ({t:.1f}s)", flush=True)

    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"FFmpeg 渲染失败 (code {ret}):\n{err[-800:]}")

    hero_idx = int(sb.get("coverShotIndex", 0))
    render_covers(
        shot_files[hero_idx],
        out_dir,
        sb.get("coverTitleLines", [sb.get("title", slug)]),
        sb.get("coverSubtitle", ""),
    )
    clear_workbench_cache()
    mb = mp4_path.stat().st_size / (1024 * 1024)
    print(f"=== DONE: {mp4_path} ({mb:.2f} MB, {total_sec:.1f}s, silent) ===", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render a ~75s silent cinema-grade Douyin video from storyboard shots.")
    parser.add_argument("slug", help="Episode slug under episodes/<slug>/storyboard.json")
    args = parser.parse_args()
    render_episode(args.slug)


if __name__ == "__main__":
    main()
