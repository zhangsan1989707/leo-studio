#!/opt/homebrew/bin/python3.13
"""
Shared editorial primitives for the 100% Original 9:16 Vertical "Warm Archival Paper Science Atlas" series.
Every episode uses:
- 1080x1920 30fps vertical WeChat Channels native format
- Warm archival paper (#F5EFE4) x Prussian Ink (#182634) x Cinnabar Red (#C84B31) x Amber Gold (#CA8A22)
- Real Chinese narrator voiceover (Edge-TTS zh-CN-YunxiNeural) + UNIQUE BGM per episode with sidechain ducking
- Strict UI safe zones (subtitles at y=1285..1485, safely above WeChat Channels' 380px bottom overlay)
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, List

import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
FONT_ZH = ROOT / "scripts" / "cover" / "fonts" / "AlibabaPuHuiTi-Heavy.ttf"
FONT_EN = Path("/System/Library/Fonts/Supplemental/Georgia.ttf")

W, H, FPS = 1080, 1920, 30
TEMPO = 1.25
VOICE = "zh-CN-YunxiNeural"
RATE = "+4%"

# Warm Archival Paper Palette
PAPER = (245, 239, 228)
PLATE = (251, 248, 241)
RULE = (212, 200, 180)
INK = (24, 38, 52)
SLATE = (78, 104, 118)
CINNABAR = (200, 75, 49)
AMBER = (202, 138, 34)
TEAL = (48, 126, 134)
EARTH_BLUE = (54, 118, 168)

_FC: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    k = (kind, size)
    if k not in _FC:
        p = FONT_EN if (kind == "en" and FONT_EN.exists()) else FONT_ZH
        _FC[k] = ImageFont.truetype(str(p), size)
    return _FC[k]


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def ease_out(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_io(t: float) -> float:
    t = clamp(t)
    return 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2


def make_paper_bg(w: int = W, h: int = H, seed: int = 2026) -> Image.Image:
    rng = np.random.default_rng(seed)
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[:, :, 0] = PAPER[0]
    base[:, :, 1] = PAPER[1]
    base[:, :, 2] = PAPER[2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = (xx - w * 0.5) / (w * 0.65)
    dy = (yy - h * 0.45) / (h * 0.65)
    vig = np.clip(dx * dx + dy * dy, 0.0, 1.0) * 11.0
    grain = rng.normal(0.0, 2.2, size=(h, w, 1)).astype(np.float32)
    arr = np.clip(base - vig[:, :, None] + grain, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB").convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle((28, 28, w - 28, h - 28), outline=(*RULE, 200), width=2)
    d.rectangle((38, 38, w - 38, h - 38), outline=(*RULE, 110), width=1)
    return img


def draw_editorial_header(
    canvas: Image.Image,
    masthead_left: str,
    masthead_right: str,
    chapter: str,
    headline: str,
    beat_t: float,
) -> None:
    d = ImageDraw.Draw(canvas, "RGBA")
    f_m = font("zh", 24)
    d.text((68, 72), masthead_left, font=f_m, fill=(*SLATE, 235))
    d.text((W - 68 - d.textlength(masthead_right, font=f_m), 72), masthead_right, font=f_m, fill=(*SLATE, 210))
    d.line((68, 114, W - 68, 114), fill=(*INK, 200), width=2)

    op = ease_out(beat_t / 0.32)
    f_ch = font("zh", 24)
    cw = d.textlength(chapter, font=f_ch) + 34
    d.rounded_rectangle((68, 138, 68 + cw, 180), radius=6, fill=(*CINNABAR, int(235 * op)))
    d.text((85, 144), chapter, font=f_ch, fill=(252, 248, 242, int(255 * op)))

    f_hd = font("zh", 52 if len(headline) <= 13 else (46 if len(headline) <= 16 else 42))
    dy = (1.0 - op) * 14.0
    d.text((68, 200 + dy), headline, font=f_hd, fill=(*INK, int(255 * op)))


def draw_stage_frame(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas, "RGBA")
    d.rounded_rectangle((68, 298, W - 68, 1240), radius=16, fill=(*PLATE, 250), outline=(*RULE, 230), width=2)


def draw_subtitle_card(canvas: Image.Image, sub: str, highlight: str, beat_t: float) -> None:
    d = ImageDraw.Draw(canvas, "RGBA")
    op = ease_out(beat_t / 0.25)
    x0, y0, x1, y1 = 68, 1285, W - 68, 1485
    d.rounded_rectangle((x0, y0, x1, y1), radius=14, fill=(*PLATE, int(245 * op)), outline=(*RULE, int(220 * op)), width=2)
    d.rounded_rectangle((x0 + 18, y0 + 26, x0 + 28, y1 - 26), radius=5, fill=(*CINNABAR, int(235 * op)))

    lines = sub.split("\n")
    max_len = max(len(ln) for ln in lines)
    f_s = font("zh", 42 if max_len <= 18 else 38)
    cur_y = y0 + (46 if len(lines) == 2 else 74)
    for ln in lines:
        if highlight and highlight in ln:
            parts = ln.split(highlight)
            cx = x0 + 54
            for idx, p in enumerate(parts):
                if p:
                    d.text((cx, cur_y), p, font=f_s, fill=(*INK, int(255 * op)))
                    cx += d.textlength(p, font=f_s)
                if idx < len(parts) - 1:
                    d.text((cx, cur_y), highlight, font=f_s, fill=(*CINNABAR, int(255 * op)))
                    cx += d.textlength(highlight, font=f_s)
        else:
            d.text((x0 + 54, cur_y), ln, font=f_s, fill=(*INK, int(255 * op)))
        cur_y += 62


def probe_dur(p: Path) -> float:
    out = subprocess.check_output(
        ["/opt/homebrew/bin/ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(p)],
        text=True,
    ).strip()
    return float(out)


async def ensure_vo_timeline(ep_dir: Path, beats: List[dict]) -> dict:
    vo_dir = ep_dir / "vo_clips"
    vo_dir.mkdir(parents=True, exist_ok=True)
    tl_path = ep_dir / "vo_timeline.json"
    if tl_path.exists():
        data = json.loads(tl_path.read_text(encoding="utf-8"))
        if len(data.get("beats", [])) == len(beats) and all(Path(b["audio"]).exists() for b in data["beats"]):
            return data

    out_beats = []
    cur = 0.25
    for idx, b in enumerate(beats):
        mp3 = vo_dir / f"{b['id']}.mp3"
        if not mp3.exists() or mp3.stat().st_size == 0:
            comm = edge_tts.Communicate(b["narration"], voice=VOICE, rate=RATE)
            await comm.save(str(mp3))
        raw_dur = probe_dur(mp3)
        dur_scaled = raw_dur / TEMPO
        is_last = idx == len(beats) - 1
        pad = 1.15 if is_last else (0.38 if idx >= len(beats) - 3 else 0.24)
        out_beats.append({
            **b,
            "audio": str(mp3),
            "audio_dur": round(raw_dur, 3),
            "start_sec": round(cur, 3),
            "end_sec": round(cur + dur_scaled + pad, 3),
            "dur": round(dur_scaled + pad, 3),
        })
        cur += dur_scaled + pad
    res = {"total_sec": round(cur, 2), "beats": out_beats}
    tl_path.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return res


def build_mixed_audio(ep_dir: Path, beats: List[dict], total_sec: float, bgm_path: Path) -> Path:
    vo_full = ep_dir / "vo_full.wav"
    mixed = ep_dir / "mixed_audio.m4a"
    inputs, fparts, labels = [], [], []
    for idx, b in enumerate(beats):
        inputs.extend(["-i", b["audio"]])
        delay_ms = int(round(b["start_sec"] * 1000))
        fparts.append(f"[{idx}:a]atempo={TEMPO:.3f},adelay={delay_ms}|{delay_ms}[a{idx}]")
        labels.append(f"[a{idx}]")
    fparts.append(f"{''.join(labels)}amix=inputs={len(beats)}:duration=longest:dropout_transition=0:normalize=0,apad=whole_dur={total_sec:.3f}[vo]")
    subprocess.run(
        ["/opt/homebrew/bin/ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fparts), "-map", "[vo]", "-ar", "48000", "-ac", "2", str(vo_full)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    fade_st = max(0.0, total_sec - 2.2)
    fc = (
        f"[0:a]asplit=2[vo_main][vo_sc];"
        f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{total_sec:.3f},volume=0.28,afade=t=out:st={fade_st:.3f}:d=2.2[bgm];"
        f"[bgm][vo_sc]sidechaincompress=threshold=0.025:ratio=4.5:attack=15:release=260[bgm_duck];"
        f"[vo_main][bgm_duck]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
        f"loudnorm=I=-14:TP=-2.0:LRA=9[aout]"
    )
    subprocess.run(
        ["/opt/homebrew/bin/ffmpeg", "-y", "-i", str(vo_full), "-i", str(bgm_path), "-filter_complex", fc, "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", str(mixed)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return mixed


def render_atlas_episode(
    slug: str,
    ep_dir: Path,
    out_dir: Path,
    bgm_filename: str,
    masthead_left: str,
    masthead_right: str,
    source_footer: str,
    science_beat_ids: set[str],
    beats: List[dict],
    stage_fn: Callable[[Image.Image, str, float, float, float], None],
    cover_draw_fn: Callable[[Image.Image], None],
    cover_badge: str,
    cover_l1: str,
    cover_l2: str,
    cover_sub: str,
    short_title: str,
    douyin_title: str,
    desc_body: str,
    tags: List[str],
    pinned_comment: str,
    followup_comment: str,
    seed: int = 2026,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    tl = asyncio.run(ensure_vo_timeline(ep_dir, beats))
    total_sec = float(tl["total_sec"])
    tl_beats = tl["beats"]
    total_frames = int(round(total_sec * FPS))

    # 1. Dual Covers (6:7 WeChat primary + 9:16 vertical)
    cw, ch = 1080, 1260
    im67 = make_paper_bg(cw, ch, seed=seed)
    d = ImageDraw.Draw(im67, "RGBA")
    f_b = font("zh", 28)
    bw = d.textlength(cover_badge, font=f_b) + 38
    d.rounded_rectangle((64, 58, 64 + bw, 110), radius=8, fill=(*INK, 240))
    d.text((83, 68), cover_badge, font=f_b, fill=(250, 246, 238, 255))

    f_l1 = font("zh", 74 if len(cover_l1) <= 8 else 64)
    f_l2 = font("zh", 104 if len(cover_l2) <= 7 else 92)
    d.text((cw * 0.5 - d.textlength(cover_l1, font=f_l1) * 0.5, 158), cover_l1, font=f_l1, fill=(*INK, 255))
    d.text((cw * 0.5 - d.textlength(cover_l2, font=f_l2) * 0.5, 266), cover_l2, font=f_l2, fill=(*CINNABAR, 255))

    d.rounded_rectangle((84, 420, cw - 84, 1020), radius=18, fill=(*PLATE, 250), outline=(*RULE, 235), width=3)
    cover_draw_fn(im67)

    f_sub = font("zh", 40 if len(cover_sub) <= 17 else 36)
    sw = d.textlength(cover_sub, font=f_sub) + 54
    d.rounded_rectangle((cw * 0.5 - sw * 0.5, 1086, cw * 0.5 + sw * 0.5, 1164), radius=14, fill=(*INK, 245))
    d.text((cw * 0.5 - d.textlength(cover_sub, font=f_sub) * 0.5, 1102), cover_sub, font=f_sub, fill=(248, 228, 176, 255))
    im67.convert("RGB").save(out_dir / "cover_shipinhao_6x7.png", format="PNG", optimize=True)

    im916 = make_paper_bg(W, H, seed=seed)
    im916.alpha_composite(im67, (0, 280))
    im916.convert("RGB").save(out_dir / "cover.png", format="PNG", optimize=True)

    # 2. Mixed Audio (VO + Unique BGM with sidechain ducking)
    bgm_path = ROOT / "public" / "bgm" / bgm_filename
    mixed_audio = build_mixed_audio(ep_dir, tl_beats, total_sec, bgm_path)

    # 3. Render Video
    bg_base = make_paper_bg(W, H, seed=seed)
    out_mp4 = out_dir / f"{slug}.mp4"
    t0 = time.time()
    cmd = [
        "/opt/homebrew/bin/ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
        "-i", str(mixed_audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-preset", "fast", "-movflags", "+faststart",
        "-c:a", "copy", "-shortest", str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    for f in range(total_frames):
        t = f / FPS
        active = tl_beats[-1]
        for b in tl_beats:
            if b["start_sec"] <= t < b["end_sec"]:
                active = b
                break
        bt = max(0.0, t - active["start_sec"])
        canvas = bg_base.copy()
        draw_editorial_header(canvas, masthead_left, masthead_right, active["chapter"], active["headline"], bt)
        draw_stage_frame(canvas)
        stage_fn(canvas, active["id"], bt, active["dur"], t)
        draw_subtitle_card(canvas, active["sub"], active["highlight"], bt)
        if active["id"] in science_beat_ids:
            d2 = ImageDraw.Draw(canvas, "RGBA")
            d2.text((68, 1510), source_footer, font=font("zh", 20), fill=(*SLATE, 195))
        proc.stdin.write(canvas.convert("RGB").tobytes())
        if (f + 1) % 300 == 0 or f == total_frames - 1:
            print(f"[{slug}] frame {f + 1}/{total_frames} ({time.time() - t0:.1f}s)", flush=True)
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    rc = proc.wait()
    if rc != 0:
        print(err[-2000:], file=sys.stderr)
        raise RuntimeError(f"ffmpeg failed ({rc})")
    print(f"[{slug}] saved {out_mp4} ({out_mp4.stat().st_size} bytes) in {time.time() - t0:.1f}s", flush=True)

    # 4. Publish Kit (push.txt + douyin_publish_info.txt)
    tag_line = "".join(f"#{t} " for t in tags)
    push_txt = f"""============================================================
微信视频号（WeChat Channels）100% 原创发布包 · {slug}
============================================================

【一、文件清单（均已就绪）】
• 成片视频：out/{slug}/{slug}.mp4（1080×1920 竖屏 · 30fps · {total_sec:.1f}s · -14.0 LUFS · 中文旁白 + 独立配乐 {bgm_filename}）
• 视频号封面（6:7 推荐流主力）：out/{slug}/cover_shipinhao_6x7.png（1080×1260 宣纸杂志风）
• 竖屏封面（9:16 备用/主页）：out/{slug}/cover.png（1080×1920）

------------------------------------------------------------
【二、短标题（严格 6~16 字，无非法标点，直接复制填入）】
{short_title}

------------------------------------------------------------
【三、视频描述 + #话题（直接整段复制，末标签已保留半角空格）】
{desc_body}

{tag_line}

------------------------------------------------------------
【四、原创度与过审自检（本条可放心勾选「声明原创」）】
[✓] 100% 独立原创选题与脚本（零竞品复用）
[✓] 9:16 竖屏宣纸暖米杂志风 + 真人感中文旁白 + 独立曲目 {bgm_filename} 侧链闪避
[✓] 字幕与图板严格避开视频号底部 380px UI 遮挡区
[ ] 发布时间：优先 21:00–22:00 或 12:00–12:30，勾选「声明原创」，清空位置信息

------------------------------------------------------------
【五、发布后评论区破冰话术】
1️⃣ 置顶首评（发布 1 分钟内发并置顶）：
{pinned_comment}

2️⃣ 补刀神评（发布 5 分钟后发）：
{followup_comment}
"""
    (out_dir / "push.txt").write_text(push_txt, encoding="utf-8")

    dy_txt = f"""============================================================
一、微信视频号（WeChat Channels）发布配置 [主力平台 · 可声明原创]
============================================================
【短标题】{short_title}（{len(short_title)}字）
【视频描述 + 话题】
{desc_body}

{tag_line}

============================================================
二、抖音创作者中心（Douyin）发布配置 [同步分发]
============================================================
【作品标题】{douyin_title}（{len(douyin_title)}字）
【作品简介 + 话题】
{desc_body}

{tag_line}
"""
    (out_dir / "douyin_publish_info.txt").write_text(dy_txt, encoding="utf-8")
