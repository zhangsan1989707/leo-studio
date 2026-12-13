#!/opt/homebrew/bin/python3.13
"""
Standalone Three.js + GSAP 0-5s 3D Hook Renderer for 「暗夜暖金·纯中文视觉散文」
- 100% offline: serves local node_modules/three + node_modules/gsap via Playwright route interception (no open ports)
- Deterministic frame-by-frame WebGL capture
- Composites pure-Chinese top captions (matching _cinematic_essay_lib.py) + optional center metric
- Outputs 1280x720 30fps H.264 MP4

Usage:
  /opt/homebrew/bin/python3.13 scripts/hooks3d/render_hook_3d.py \
    --preset prism \
    --title "为什么越努力，心里越空虚？" \
    --highlights "越努力,越空虚" \
    --sub "三分钟看懂大脑的「多巴胺陷阱」" \
    --out out/hook_prism_demo.mp4
"""

from __future__ import annotations

import argparse
import io
import mimetypes
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Route, sync_playwright

ROOT = Path("/Users/USER/project/kepu-video")
if str(ROOT / "episodes") not in sys.path:
    sys.path.insert(0, str(ROOT / "episodes"))

from _cinematic_essay_lib import (  # noqa: E402
    FPS,
    GOLD,
    H,
    SILVER,
    W,
    WHITE,
    clamp,
    draw_highlighted_zh,
    font,
)

PRESETS = ("prism", "fractured_sphere", "teardrops", "progress_halo")
VIRTUAL_ORIGIN = "http://kepu.local"


def _serve_local_route(route: Route) -> None:
    url = route.request.url
    rel = url[len(VIRTUAL_ORIGIN):].lstrip("/") if url.startswith(VIRTUAL_ORIGIN) else ""
    rel = rel.split("?", 1)[0]
    target = (ROOT / rel).resolve()
    if not str(target).startswith(str(ROOT.resolve())) or not target.is_file():
        route.fulfill(status=404, body=b"Not Found")
        return
    ctype, _ = mimetypes.guess_type(str(target))
    if target.suffix == ".js" or target.suffix == ".mjs":
        ctype = "application/javascript"
    elif target.suffix == ".html":
        ctype = "text/html; charset=utf-8"
    route.fulfill(status=200, content_type=ctype or "application/octet-stream", body=target.read_bytes())


def _composite_zh_overlay(
    img: Image.Image,
    t: float,
    duration: float,
    title: str,
    highlights: list[str],
    sub: str,
    center_metric: str = "",
    center_label: str = "",
    preset: str = "prism",
    percent: float = 87.0,
) -> Image.Image:
    out = img.convert("RGBA")
    d = ImageDraw.Draw(out, "RGBA")

    fade_in = clamp(t / 0.45)
    fade_out = clamp((duration - t) / 0.35)
    alpha = int(255 * min(fade_in, fade_out))

    if title:
        sz = 44 if len(title) <= 18 else (38 if len(title) <= 25 else 34)
        draw_highlighted_zh(d, title, highlights, 44, size=sz, alpha=alpha)
    if sub:
        fs = font("zh", 21)
        sw = d.textlength(sub, font=fs)
        d.text(((W - sw) * 0.5 + 1, 102), sub, font=fs, fill=(0, 0, 0, int(alpha * 0.5)))
        d.text(((W - sw) * 0.5, 101), sub, font=fs, fill=(*SILVER, int(alpha * 0.92)))

    if preset == "progress_halo" or center_metric:
        eased = 1.0 - (1.0 - clamp((t - 0.2) / 2.4)) ** 4
        display_val = center_metric if center_metric else f"{int(round(percent * eased))}%"
        fm = font("zh", 94)
        vw = d.textlength(display_val, font=fm)
        cx, cy = W * 0.5, 342
        d.text((cx - vw * 0.5 + 3, cy + 4), display_val, font=fm, fill=(0, 0, 0, int(alpha * 0.65)))
        d.text((cx - vw * 0.5, cy), display_val, font=fm, fill=(*GOLD, alpha))
        if center_label:
            fl = font("zh", 26)
            lw = d.textlength(center_label, font=fl)
            d.text((cx - lw * 0.5 + 1, cy + 106), center_label, font=fl, fill=(0, 0, 0, int(alpha * 0.55)))
            d.text((cx - lw * 0.5, cy + 105), center_label, font=fl, fill=(*WHITE, int(alpha * 0.92)))

    return out.convert("RGB")


def render_3d_hook_mp4(
    out_mp4: Path,
    preset: str = "prism",
    duration: float = 5.0,
    title: str = "",
    highlights: list[str] | None = None,
    sub: str = "",
    percent: float = 87.0,
    center_metric: str = "",
    center_label: str = "",
    seed: int = 101,
) -> Path:
    if preset not in PRESETS:
        raise ValueError(f"Unknown preset '{preset}', expected one of {PRESETS}")

    out_mp4 = Path(out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    n_frames = int(round(duration * FPS))
    hi_list = highlights or []

    ffmpeg_cmd = [
        "/opt/homebrew/bin/ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-s",
        f"{W}x{H}",
        "-pix_fmt",
        "rgb24",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]

    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    try:
        with sync_playwright() as p:
            chrome_candidates = [
                Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                Path("/Applications/Chromium.app/Contents/MacOS/Chromium"),
            ]
            exe_path = next((str(c) for c in chrome_candidates if c.exists()), None)
            launch_kwargs: dict[str, object] = {
                "headless": True,
                "args": [
                    "--use-gl=angle",
                    "--enable-webgl",
                    "--ignore-gpu-blocklist",
                ],
            }
            if exe_path:
                launch_kwargs["executable_path"] = exe_path
            browser = p.chromium.launch(**launch_kwargs)
            page = browser.new_page(viewport={"width": W, "height": H})
            page.route(f"{VIRTUAL_ORIGIN}/**", _serve_local_route)
            page.goto(f"{VIRTUAL_ORIGIN}/scripts/hooks3d/hook_stage.html", wait_until="networkidle")
            page.evaluate(
                "cfg => window.initHook(cfg)",
                {"preset": preset, "percent": percent, "seed": seed},
            )

            for idx in range(n_frames):
                t_sec = idx / float(FPS)
                page.evaluate("t => window.seekFrame(t)", t_sec)
                png_bytes = page.screenshot(type="png")
                frame_img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
                if frame_img.size != (W, H):
                    frame_img = frame_img.resize((W, H), Image.Resampling.LANCZOS)
                final_img = _composite_zh_overlay(
                    frame_img,
                    t=t_sec,
                    duration=duration,
                    title=title,
                    highlights=hi_list,
                    sub=sub,
                    center_metric=center_metric,
                    center_label=center_label,
                    preset=preset,
                    percent=percent,
                )
                proc.stdin.write(final_img.tobytes())

            browser.close()
    finally:
        proc.stdin.close()

    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg encoding failed for {out_mp4}")

    return out_mp4


def main() -> None:
    parser = argparse.ArgumentParser(description="Render 0-5s Three.js + GSAP 3D hook MP4 (1280x720 30fps)")
    parser.add_argument("--preset", choices=PRESETS, default="prism")
    parser.add_argument("--duration", type=float, default=5.0)
    parser.add_argument("--title", type=str, default="")
    parser.add_argument("--highlights", type=str, default="", help="Comma-separated golden highlight keywords")
    parser.add_argument("--sub", type=str, default="")
    parser.add_argument("--percent", type=float, default=87.0)
    parser.add_argument("--center-metric", type=str, default="")
    parser.add_argument("--center-label", type=str, default="")
    parser.add_argument("--seed", type=int, default=101)
    parser.add_argument("--out", type=str, required=True)
    args = parser.parse_args()

    hi = [s.strip() for s in args.highlights.split(",") if s.strip()]
    out_path = render_3d_hook_mp4(
        out_mp4=Path(args.out),
        preset=args.preset,
        duration=args.duration,
        title=args.title,
        highlights=hi,
        sub=args.sub,
        percent=args.percent,
        center_metric=args.center_metric,
        center_label=args.center_label,
        seed=args.seed,
    )
    print(f"Rendered 3D hook: {out_path}")


if __name__ == "__main__":
    main()
