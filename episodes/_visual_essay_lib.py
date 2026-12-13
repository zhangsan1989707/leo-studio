#!/opt/homebrew/bin/python3.13
"""
Shared brand visual primitives & WeChat Channels publishing kit generator
for the "Nocturnal Slate & Lantern Gold" visual science essay series.
"""

from __future__ import annotations

import math
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
BGM_MASTER = ROOT / "episodes" / "life-4000-weeks" / "bgm_healing_piano.mp3"
FONT_ZH_PATH = ROOT / "scripts" / "cover" / "fonts" / "AlibabaPuHuiTi-Heavy.ttf"
FONT_EN_ITALIC_PATH = Path("/System/Library/Fonts/Supplemental/Georgia Italic.ttf")

WIDTH = 1280
HEIGHT = 720
FPS = 30

_FONT_CACHE: dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}


def get_font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key not in _FONT_CACHE:
        path = FONT_EN_ITALIC_PATH if (kind == "en_italic" and FONT_EN_ITALIC_PATH.exists()) else FONT_ZH_PATH
        _FONT_CACHE[key] = ImageFont.truetype(str(path), size)
    return _FONT_CACHE[key]


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def ease_io(t: float) -> float:
    t = clamp(t)
    return 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2


def ease_out(t: float) -> float:
    t = clamp(t)
    return 1 - pow(1 - t, 3)


def smooth(frame: float, a: float, b: float, out_a: float = 0.0, out_b: float = 1.0) -> float:
    if b <= a:
        return out_b
    return out_a + (out_b - out_a) * ease_io((frame - a) / (b - a))


def smooth_out(frame: float, a: float, b: float, out_a: float = 0.0, out_b: float = 1.0) -> float:
    if b <= a:
        return out_b
    return out_a + (out_b - out_a) * ease_out((frame - a) / (b - a))


def hash2d(ix: float, iz: float) -> float:
    v = math.sin(ix * 127.1 + iz * 311.7) * 43758.5453123
    return v - math.floor(v)


def make_nocturnal_bg(w: int = WIDTH, h: int = HEIGHT, star_count: int = 80, seed: float = 1.0) -> Image.Image:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = (xx - w * 0.5) / (w * 0.68)
    dy = (yy - h * 0.45) / (h * 0.68)
    dist = np.clip(np.sqrt(dx * dx + dy * dy), 0.0, 1.0)
    r = 12 * (1 - dist) + 4 * dist
    g = 24 * (1 - dist) + 9 * dist
    b = 36 * (1 - dist) + 16 * dist
    arr = np.stack([r, g, b], axis=-1).astype(np.uint8)
    for i in range(star_count):
        sx = int(hash2d(i + seed * 17, 3.1) * (w - 2)) + 1
        sy = int(hash2d(i + seed * 17, 8.7) * (h - 2)) + 1
        br = int(95 + 115 * hash2d(i + seed * 17, 6.2))
        arr[sy, sx] = [int(br * 0.85), br, min(255, int(br * 1.12))]
    return Image.fromarray(arr, mode="RGB").convert("RGBA")


def draw_lonely_black_figure(
    canvas: Image.Image,
    x: float,
    y: float,
    scale: float = 1.0,
    opacity: float = 1.0,
    rim_color: Tuple[int, int, int] = (145, 205, 228),
    rim_strength: float = 0.78,
    halo_color: Tuple[int, int, int] = (245, 198, 92),
    halo_intensity: float = 0.55,
    shadow_stretch: float = 1.0,
    phase: float = 0.0,
) -> None:
    """Brand signature: solitary ink-black overcoat silhouette with backlit rim-light & cast shadow."""
    if opacity <= 0.01:
        return
    w = max(24, int(220 * scale))
    h = max(32, int(260 * scale))
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cx = w * 0.5
    foot_y = h - 52 * scale
    breathe = math.sin(phase) * 1.1 * scale

    if halo_intensity > 0.01:
        halo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        hd = ImageDraw.Draw(halo, "RGBA")
        hd.ellipse(
            (cx - 58 * scale, foot_y - 16 * scale, cx + 58 * scale, foot_y + 18 * scale),
            fill=(halo_color[0], halo_color[1], halo_color[2], int(145 * halo_intensity * opacity)),
        )
        halo = halo.filter(ImageFilter.GaussianBlur(radius=max(2, 10 * scale)))
        layer.alpha_composite(halo)

    if shadow_stretch > 0.05:
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh, "RGBA")
        sh_len = (24.0 + 18.0 * shadow_stretch) * scale
        sd.polygon(
            [
                (cx - 11 * scale, foot_y - 2 * scale),
                (cx + 11 * scale, foot_y - 2 * scale),
                (cx + 24 * scale, foot_y + sh_len),
                (cx - 24 * scale, foot_y + sh_len),
            ],
            fill=(3, 5, 10, int(145 * opacity)),
        )
        sh = sh.filter(ImageFilter.GaussianBlur(radius=max(1.5, 4 * scale)))
        layer.alpha_composite(sh)

    sil = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(sil, "RGBA")
    ink = (9, 12, 18, int(255 * opacity))

    d.rounded_rectangle(
        (cx - 9.5 * scale, foot_y - 46 * scale + breathe, cx - 2.0 * scale, foot_y + breathe),
        radius=max(1, 3.5 * scale), fill=ink,
    )
    d.rounded_rectangle(
        (cx + 2.0 * scale, foot_y - 46 * scale + breathe, cx + 9.5 * scale, foot_y + breathe),
        radius=max(1, 3.5 * scale), fill=ink,
    )
    d.polygon([
        (cx - 14.5 * scale, foot_y - 98 * scale + breathe),
        (cx + 14.5 * scale, foot_y - 98 * scale + breathe),
        (cx + 19.5 * scale, foot_y - 68 * scale + breathe),
        (cx + 21.0 * scale, foot_y - 34 * scale + breathe),
        (cx - 21.0 * scale, foot_y - 34 * scale + breathe),
        (cx - 19.5 * scale, foot_y - 68 * scale + breathe),
    ], fill=ink)
    d.ellipse((cx - 17 * scale, foot_y - 103 * scale + breathe, cx + 17 * scale, foot_y - 84 * scale + breathe), fill=ink)
    d.rectangle((cx - 4.5 * scale, foot_y - 110 * scale + breathe, cx + 4.5 * scale, foot_y - 98 * scale + breathe), fill=ink)
    hr_x, hr_y = 13.0 * scale, 14.5 * scale
    hy_c = foot_y - 121.5 * scale + breathe
    d.ellipse((cx - hr_x, hy_c - hr_y, cx + hr_x, hy_c + hr_y), fill=ink)

    if rim_strength > 0.02:
        alpha_ch = sil.split()[3]
        rim_blur = alpha_ch.filter(ImageFilter.MaxFilter(size=3))
        rim_layer = Image.new("RGBA", (w, h), (rim_color[0], rim_color[1], rim_color[2], 0))
        rim_alpha = np.array(rim_blur, dtype=np.float32) * (0.85 * rim_strength)
        rim_layer.putalpha(Image.fromarray(np.clip(rim_alpha, 0, 255).astype(np.uint8), mode="L"))
        rim_glow = rim_layer.filter(ImageFilter.GaussianBlur(radius=max(1.2, 2.4 * scale)))
        layer.alpha_composite(rim_glow, (0, int(-1.2 * scale)))
        layer.alpha_composite(rim_layer, (0, int(-0.8 * scale)))

    layer.alpha_composite(sil)
    canvas.alpha_composite(layer, (int(x - w * 0.5), int(y - foot_y)))


def draw_stacked_caption(
    canvas: Image.Image,
    lines: List[Tuple[List[Tuple[str, bool]], str]],
    opacity: float,
    y_offset: float = 0.0,
    top_y: Optional[float] = None,
) -> None:
    if opacity <= 0.01:
        return
    d = ImageDraw.Draw(canvas, "RGBA")
    is_two = len(lines) == 2
    cur_y = (top_y if top_y is not None else (38.0 if is_two else 50.0)) + y_offset

    for segments, en_text in lines:
        total_chars = sum(len(t) for t, _ in segments)
        fsize = 50 if is_two else (40 if total_chars > 18 else 46)
        f_zh = get_font("zh", fsize)
        f_en = get_font("en_italic", 19 if is_two else 18)

        seg_ws = [d.textlength(t, font=f_zh) for t, _ in segments]
        cur_x = WIDTH * 0.5 - sum(seg_ws) * 0.5
        for (txt, is_gold), sw in zip(segments, seg_ws):
            fill_c = (248, 202, 88, int(255 * opacity)) if is_gold else (244, 248, 250, int(255 * opacity))
            d.text((cur_x, cur_y + 4), txt, font=f_zh, fill=(4, 8, 14, int(210 * opacity)))
            d.text(
                (cur_x, cur_y), txt, font=f_zh, fill=fill_c,
                stroke_width=3, stroke_fill=(6, 12, 18, int(245 * opacity)),
            )
            cur_x += sw
        cur_y += fsize + 5
        ew = d.textlength(en_text, font=f_en)
        d.text((WIDTH * 0.5 - ew * 0.5, cur_y + 2), en_text, font=f_en, fill=(4, 8, 14, int(205 * opacity)))
        d.text((WIDTH * 0.5 - ew * 0.5, cur_y), en_text, font=f_en, fill=(214, 230, 240, int(228 * opacity)))
        cur_y += 28


def draw_ref_footer(canvas: Image.Image, zh_ref: str, en_ref: str = "", show_illustrative: bool = False) -> None:
    d = ImageDraw.Draw(canvas, "RGBA")
    fz, fe = get_font("zh", 12), get_font("en_italic", 11)
    if zh_ref:
        bw = max(d.textlength(zh_ref, font=fz), d.textlength(en_ref, font=fe) if en_ref else 0) + 22
        h = 38 if en_ref else 24
        d.rounded_rectangle((22, HEIGHT - 12 - h, 22 + bw, HEIGHT - 12), radius=6, fill=(8, 16, 24, 180))
        d.text((32, HEIGHT - 12 - h + 5), zh_ref, font=fz, fill=(208, 226, 236, 215))
        if en_ref:
            d.text((32, HEIGHT - 12 - h + 21), en_ref, font=fe, fill=(160, 186, 200, 185))
    if show_illustrative:
        lbl = "数据可视化示意 · illustrative"
        lw = d.textlength(lbl, font=fz)
        d.rounded_rectangle((WIDTH - lw - 40, HEIGHT - 38, WIDTH - 20, HEIGHT - 12), radius=6, fill=(12, 22, 32, 185))
        d.text((WIDTH - lw - 30, HEIGHT - 32), lbl, font=fz, fill=(192, 214, 226, 198))


def draw_mist_tag(
    canvas: Image.Image,
    x: float,
    y: float,
    zh: str,
    en: str,
    opacity: float,
    compact: bool = True,
) -> None:
    if opacity <= 0.01:
        return
    d = ImageDraw.Draw(canvas, "RGBA")
    f_z = get_font("zh", 22 if compact else 26)
    f_e = get_font("en_italic", 13 if compact else 14)
    wz, we = d.textlength(zh, font=f_z), d.textlength(en, font=f_e)
    bw = max(wz, we) + (30 if compact else 40)
    bh = 54 if compact else 64
    x0, y0 = x - bw * 0.5, y - bh * 0.5
    d.rounded_rectangle(
        (x0, y0, x0 + bw, y0 + bh), radius=10,
        fill=(11, 20, 30, int(224 * opacity)),
        outline=(118, 164, 186, int(145 * opacity)), width=1,
    )
    d.text((x - wz * 0.5, y0 + 7), zh, font=f_z, fill=(238, 246, 250, int(255 * opacity)))
    d.text((x - we * 0.5, y0 + (34 if compact else 40)), en, font=f_e, fill=(176, 204, 218, int(210 * opacity)))


def get_caption_from_schedule(frame: int, schedule: list):
    for idx, (s, e, lines) in enumerate(schedule):
        if s <= frame < e:
            local = frame - s
            dur = e - s
            fi = smooth_out(local, 0, 10, 0.0, 1.0)
            fo = 1.0 if idx == len(schedule) - 1 else smooth(local, dur - 10, dur, 1.0, 0.0)
            return lines, min(fi, fo), smooth_out(local, 0, 11, 7.0, 0.0)
    return None


def encode_video_with_bgm(out_mp4: Path, duration_sec: float, render_fn) -> None:
    total_frames = int(round(duration_sec * FPS))
    t0 = time.time()
    fade_out_start = max(0.0, duration_sec - 2.5)
    cmd = [
        "/opt/homebrew/bin/ffmpeg",
        "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{WIDTH}x{HEIGHT}",
        "-pix_fmt", "rgb24",
        "-r", str(FPS),
        "-i", "-",
        "-i", str(BGM_MASTER),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-t", f"{duration_sec:.2f}",
        "-af", f"afade=t=out:st={fade_out_start:.2f}:d=2.5,loudnorm=I=-14:TP=-2.0:LRA=9",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-crf", "18",
        "-preset", "fast",
        "-movflags", "+faststart",
        "-c:a", "aac",
        "-b:a", "192k",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    for f in range(total_frames):
        img = render_fn(f)
        proc.stdin.write(img.tobytes())
        if (f + 1) % 150 == 0 or f == total_frames - 1:
            print(f"[{out_mp4.stem}] frame {f + 1}/{total_frames} ({time.time() - t0:.1f}s)", flush=True)
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    rc = proc.wait()
    if rc != 0:
        print(err[-2000:], file=sys.stderr)
        raise RuntimeError(f"ffmpeg failed ({rc})")
    print(f"[{out_mp4.stem}] saved {out_mp4} ({out_mp4.stat().st_size} bytes) in {time.time() - t0:.1f}s", flush=True)


def write_publish_kit(
    out_dir: Path,
    slug: str,
    duration_sec: float,
    short_title: str,
    douyin_title: str,
    desc_body: str,
    tags: List[str],
    pinned_comment: str,
    followup_comment: str,
    collection_name: str = "时间刻度与认知科普",
) -> None:
    tag_line = "".join(f"#{t} " for t in tags)  # trailing half-width space on EVERY tag including last
    push_txt = f"""============================================================
微信视频号（WeChat Channels）一键发布包 · {slug}
============================================================

【一、文件清单（均已就绪）】
• 成片视频：out/{slug}/{slug}.mp4（1280×720 横屏 · 30fps · {duration_sec:.1f}s · -14.0 LUFS）
• 视频号封面（6:7 推荐流主力）：out/{slug}/cover_shipinhao_6x7.png（1080×1260）
• 横屏封面（16:9 备用/分享卡片）：out/{slug}/cover.png（1280×720）

------------------------------------------------------------
【二、短标题（严格 6~16 字，无非法标点，直接复制填入）】
{short_title}

------------------------------------------------------------
【三、视频描述 + #话题（直接整段复制，末标签已保留半角空格）】
{desc_body}

{tag_line}

------------------------------------------------------------
【四、视频号发布页操作清单】
[ ] 发布时间：优先 21:00–22:00（夜间情绪共鸣高完播）或 12:00–12:30
[ ] 封面上传：手动上传 out/{slug}/cover_shipinhao_6x7.png（横屏卡片可配 cover.png）
[ ] 声明原创：务必勾选底部「声明原创」（全代码原创视觉 + 原创钢琴配乐）
[ ] 位置信息：清空具体城市，面向全国泛情感与科普池分发
[ ] 添加合集：归入「{collection_name}」合集
[ ] 冷启动破冰：发布后 1 分钟内发置顶首评 + 立刻自点「推荐(👍)」并转发 1~2 个活跃微信群

------------------------------------------------------------
【五、发布后评论区破冰话术】
1️⃣ 置顶首评（发布 1 分钟内发并置顶）：
{pinned_comment}

2️⃣ 补刀神评（发布 5 分钟后发）：
{followup_comment}
"""
    (out_dir / "push.txt").write_text(push_txt, encoding="utf-8")

    douyin_txt = f"""============================================================
零、发布前 5 秒防呆自检（双平台后台复盘红线）
============================================================
[ ] 平台匹配：💬 微信视频号主力（30–50岁高共鸣/高转发）；抖音同步分发可走高完播治愈科普池
[ ] 发布时间护栏：视频号主攻 21:00–22:00 或 12:00–12:30（同平台每日最多 1~2 条且间隔 ≥8 小时）
[ ] 标题直接复制下方唯一主标题，确保无漏字/错字
[ ] 话题标签纯净：无英文 slug、无跨垂类 #AI、无 #作品由ai生成，每个标签后保留半角空格
[ ] 封面已手动上传（视频号用 cover_shipinhao_6x7.png，横屏卡片用 cover.png）
[ ] 发布后 1 分钟内发置顶首评，视频号立刻自点「推荐(👍)」并转 1~2 个活跃群撬动「朋友♡」池

============================================================
一、微信视频号（WeChat Channels）发布配置  [主力平台]
============================================================

【1. 短标题（严格 6~16 字，直接填「短标题」栏）】
{short_title}（共{len(short_title)}字）

【2. 视频描述 + #话题（直接整段复制到「视频描述」）】
{desc_body}

{tag_line}

============================================================
二、抖音创作者中心（Douyin）发布配置  [辅助同步]
============================================================

【1. 作品标题（≤30 字，直接复制使用）】
{douyin_title}（{len(douyin_title)}字）

【2. 作品简介 + 话题标签（直接整段复制到「添加作品简介」）】
{desc_body}

{tag_line}

============================================================
三、双平台破零互动组合拳
============================================================
1️⃣ 置顶首评（发布 1 分钟内发并置顶）：
{pinned_comment}

2️⃣ 补刀神评（发布 5 分钟后发）：
{followup_comment}
"""
    (out_dir / "douyin_publish_info.txt").write_text(douyin_txt, encoding="utf-8")
    print(f"[{slug}] wrote push.txt & douyin_publish_info.txt", flush=True)
