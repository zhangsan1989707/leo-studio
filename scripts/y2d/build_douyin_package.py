#!/usr/bin/env python3
"""
抖音 + 微信视频号双平台爆款交付物打包渲染引擎（对齐 leo-studio 标准）：
输出至 output/<slug>/：
  1. <slug>_cover.jpeg       — 1080x1920 3层强视觉爆款封面图
  2. <slug>_dry.mp4          — 干声母版（1080x1920 @30fps, H.264 CRF18）
  3. <slug>_final.mp4        — 含悬疑 BGM 侧链闪避 + -16 LUFS 抖音母带终版
  4. douyin_publish_info.txt — 双平台完整发布包（含 5 秒防呆自检 / 抖音标题 / 视频号短标题 / 置顶首评）
  5. preview_hook.jpg / preview_mid.jpg / preview_outro.jpg — 3 张质检截图

用法:
  python3 src/build_douyin_package.py --script scripts_json/ancient_night_douyin.json
"""

import argparse
import json
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from render_explainer import (
    BOTTOM_BAR_H,
    FPS,
    HEIGHT,
    ROOT_DIR,
    STAGE_H,
    STAGE_Y,
    TOP_BAR_H,
    WIDTH,
    crop_stage_frame,
    draw_outlined_text,
    find_chinese_font,
    fit_title_font,
    get_audio_duration,
    prepare_stage_image,
    wrap_chinese_text,
)

OUTPUT_DIR = ROOT_DIR / "output"


def draw_rounded_box(draw: ImageDraw.ImageDraw, xy, radius: int, fill, outline=None, width: int = 0) -> None:
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def build_cover_image(data: dict, font_path: str, out_jpeg: Path) -> None:
    """生成极简强冲击「亮黄标题党」1080x1920 抖音/视频号高点击封面图。"""
    cov = data["cover"]
    bg_path = ROOT_DIR / cov["bg_image"]
    src = Image.open(bg_path).convert("RGB")
    scale = max(WIDTH / src.width, HEIGHT / src.height)
    nw, nh = int(src.width * scale), int(src.height * scale)
    bg = src.resize((nw, nh), Image.Resampling.LANCZOS)
    bg = bg.crop(((nw - WIDTH) // 2, (nh - HEIGHT) // 2, (nw + WIDTH) // 2, (nh + HEIGHT) // 2))
    bg = bg.filter(ImageFilter.GaussianBlur(radius=3))

    # 深色压暗高对比背景，让亮黄超大字一眼炸出屏幕
    arr = np.array(bg, dtype=np.float32)
    y_grad = np.linspace(0.46, 0.28, HEIGHT)[:, None, None]
    arr = np.clip(arr * y_grad, 0, 255).astype(np.uint8)
    canvas = Image.fromarray(arr).convert("RGBA")
    d = ImageDraw.Draw(canvas)

    # 居中两行超大高饱和亮黄标题党主字（#FFE600 + 14px 粗黑描边 + 重投影）
    f1 = fit_title_font(font_path, cov["line1"], WIDTH - 80, start_size=164, min_size=108)
    f2 = fit_title_font(font_path, cov["line2"], WIDTH - 70, start_size=164, min_size=108)

    draw_outlined_text(d, (WIDTH // 2, 760), cov["line1"], f1, fill="#FFE600", stroke_fill="#000000", stroke_width=14, shadow=True)
    draw_outlined_text(d, (WIDTH // 2, 975), cov["line2"], f2, fill="#FFE600", stroke_fill="#000000", stroke_width=14, shadow=True)

    # 底部极简红底震撼冲击条（单行粗亮黄/白字，一眼抓眼球）
    pill_text = cov["pill"]
    pill_font = fit_title_font(font_path, pill_text, WIDTH - 170, start_size=70, min_size=46)
    py0, py1 = 1145, 1285
    draw_rounded_box(d, (54, py0, WIDTH - 54, py1), radius=34, fill=(224, 24, 24, 248), outline=(255, 230, 0, 255), width=6)
    draw_outlined_text(d, (WIDTH // 2, (py0 + py1) // 2), pill_text, pill_font, fill="#FFFFFF", stroke_fill="#000000", stroke_width=5)

    canvas.convert("RGB").save(out_jpeg, quality=95)
    print(f"[OK] 亮黄标题党 9:16 爆款封面已生成: {out_jpeg}")


def render_hook_overlay(font_path: str, hook_cfg: dict) -> Image.Image:
    """预渲染第 0 帧三层视觉冲击钩子透明叠加层（1080x1220 舞台尺寸）。"""
    layer = Image.new("RGBA", (WIDTH, STAGE_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    # 半透明暗角护底，让三层大字在白底插画上依然爆裂醒目
    d.rectangle((0, 0, WIDTH, 340), fill=(8, 12, 22, 205))
    d.rectangle((0, STAGE_H - 210, WIDTH, STAGE_H), fill=(8, 12, 22, 210))

    # 第一层：顶部白底半透明/黑金胶囊铺垫
    k_font = ImageFont.truetype(font_path, 38)
    kicker = hook_cfg["kicker"]
    kw = d.textbbox((0, 0), kicker, font=k_font)[2]
    kx0 = (WIDTH - kw) // 2 - 36
    kx1 = (WIDTH + kw) // 2 + 36
    draw_rounded_box(d, (kx0, 34, kx1, 102), radius=34, fill=(255, 255, 255, 235))
    d.text((WIDTH // 2, 68), kicker, font=k_font, fill="#111111", anchor="mm")

    # 第二层：超大金黄发光主钩子（100px+）
    h_font = fit_title_font(font_path, hook_cfg["headline"], WIDTH - 80, start_size=102, min_size=68)
    draw_outlined_text(
        d, (WIDTH // 2, 212), hook_cfg["headline"], h_font,
        fill="#FFD000", stroke_fill="#000000", stroke_width=10, shadow=True,
    )

    # 第三层：底部红底白字悬念冲击条
    b_font = fit_title_font(font_path, hook_cfg["badge"], WIDTH - 140, start_size=48, min_size=34)
    draw_rounded_box(d, (46, STAGE_H - 160, WIDTH - 46, STAGE_H - 42), radius=26, fill=(214, 34, 34, 245))
    d.text((WIDTH // 2, STAGE_H - 101), hook_cfg["badge"], font=b_font, fill="#FFFFFF", anchor="mm")
    return layer


def render_outro_overlay(font_path: str) -> Image.Image:
    """片尾 5 秒高互动社交货币卡片。"""
    layer = Image.new("RGBA", (WIDTH, STAGE_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    draw_rounded_box(d, (72, 360, WIDTH - 72, 860), radius=42, fill=(10, 16, 30, 220), outline=(255, 208, 0, 235), width=5)

    f_big = ImageFont.truetype(font_path, 64)
    f_sub = ImageFont.truetype(font_path, 46)
    draw_outlined_text(d, (WIDTH // 2, 485), "你凌晨两点醒过吗？", f_big, fill="#FFD000", stroke_fill="#000000", stroke_width=6)
    draw_rounded_box(d, (165, 585, WIDTH - 165, 675), radius=44, fill=(214, 34, 34, 245))
    d.text((WIDTH // 2, 630), "评论区扣 1 · 看看有多少同款", font=f_sub, fill="#FFFFFF", anchor="mm")
    d.text((WIDTH // 2, 765), "转给总失眠的朋友看真相 →", font=f_sub, fill="#FFE680", anchor="mm")
    return layer


def write_douyin_publish_info(data: dict, out_dir: Path, slug: str) -> None:
    pub = data["publish"]
    tags_str = " ".join(pub["hashtags"])
    highlights = "\n".join(f"• {h}" for h in pub["highlights"])
    short_title = pub["short_title"]
    cover_rel = f"output/{slug}/{slug}_cover.jpeg"

    txt = f"""============================================================
零、发布前 5 秒防呆自检（对齐 leo-studio 实测红线）
============================================================
[ ] 标题已粘贴完整且无漏字/错字（严禁只贴 #标签 不写正文！）
[ ] 话题标签纯净：无英文 slug、无跨垂类 #AI、无 #作品由ai生成
[ ] 封面已手动上传 {cover_rel}（绝不用系统自动截帧）
[ ] 发布后 1 分钟内，把文末「置顶首评」发到评论区并置顶

============================================================
一、抖音创作者中心（Douyin）发布配置  [赛道: {pub['track']}]
============================================================

【1. 作品标题（严格 ≤30 字，直接填第一栏，重前 3 秒钩子与搜索词）】
方案A（痛点直击，{len(pub['douyin_title_a'])}字）：{pub['douyin_title_a']}
方案B（古籍反转，{len(pub['douyin_title_b'])}字）：{pub['douyin_title_b']}

【2. 作品简介 + 话题标签（直接整段复制到「添加作品简介」）】
{pub['desc']}

核心看点：
{highlights}

{tags_str}

【3. 抖音发布页避坑勾选】
• 设置封面：上传 {cover_rel}（居中裁切 3:4 竖封面，三行大字完全落在安全区内）
• 官方活动：优先勾选「知识科普 / 冷知识 / 历史人文」垂直流量活动
• 自主声明：若平台要求 AI 辅助声明，仅在平台「自主声明」处勾选，切勿在正文/话题打 #作品由ai生成（实测 2s 跳出率 >60%）

============================================================
二、微信视频号（WeChat Channels）发布配置  [重停留 + 社交转发]
============================================================

【1. 短标题（严格 6~16 字，直接填「短标题」栏，绝不报错）】
{short_title}（共{len(short_title)}字）

【2. 视频描述 + #话题（直接整段复制到「视频描述」，含社交转发钩子）】
{pub['douyin_title_a']}
{pub['desc']}

核心要点：
{highlights}

{pub['share_hook']}
💬 {pub['pin_question']}

{tags_str}

【3. 微信视频号发布页避坑勾选】
• 声明原创：务必勾选底部「声明原创」，开启原创标记与流量加权
• 位置：建议清空具体城市（跨地域科普不局限同城流量池）
• 添加到合集：归入「反常识人类史 / 睡眠冷知识」合集，提升连看率

============================================================
三、双平台通用置顶首评互动话术（发布后 1 分钟内自评并置顶）
============================================================
💬 {pub['pin_question']}
"""
    out_txt = out_dir / "douyin_publish_info.txt"
    out_txt.write_text(txt, encoding="utf-8")
    print(f"[OK] 双平台发布包已生成: {out_txt}")


def mix_bgm_master(dry_mp4: Path, bgm_path: Path, bgm_volume: float, final_mp4: Path, duration: float) -> None:
    """将干声母版与悬疑 BGM 进行人声侧链闪避混音，输出 -16 LUFS 抖音标准终版。"""
    fade_start = max(0.5, duration - 1.8)
    filter_complex = (
        f"[0:a]asplit=2[vo][vo_sc];"
        f"[1:a]volume={bgm_volume:.2f},afade=t=in:st=0:d=0.6,afade=t=out:st={fade_start:.2f}:d=1.6[bgm];"
        f"[bgm][vo_sc]sidechaincompress=threshold=0.03:ratio=5:attack=15:release=250[bgm_duck];"
        f"[vo][bgm_duck]amix=inputs=2:duration=first:normalize=0,"
        f"loudnorm=I=-16:TP=-1.5:LRA=11[outa]"
    )
    cmd = [
        "ffmpeg", "-y",
        "-i", str(dry_mp4),
        "-stream_loop", "-1", "-i", str(bgm_path),
        "-filter_complex", filter_complex,
        "-map", "0:v:0", "-map", "[outa]",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        str(final_mp4),
    ]
    subprocess.run(cmd, check=True)
    print(f"[OK] 含 BGM 侧链闪避终版已输出 (-16 LUFS): {final_mp4}")


def build_package(script_path: Path) -> None:
    data = json.loads(script_path.read_text(encoding="utf-8"))
    ep_id = data["episode_id"]
    slug = data.get("slug", ep_id)
    speed = float(data.get("speed", 1.14))

    out_dir = OUTPUT_DIR / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    font_path = find_chinese_font()

    # 1. 生成爆款封面图
    build_cover_image(data, font_path, out_dir / f"{slug}_cover.jpeg")

    # 2. 生成双平台发布文案包
    write_douyin_publish_info(data, out_dir, slug)

    # 3. 渲染干声母版 (_dry.mp4)
    audio_rel = data.get("source", {}).get("audio_path") or f"input_audio/{ep_id}_zh.wav"
    audio_path = ROOT_DIR / audio_rel
    if not audio_path.exists():
        raise FileNotFoundError(f"找不到音频: {audio_path}")

    segments = [
        {**s, "start": s["start"] / speed, "end": s["end"] / speed}
        for s in data["segments"]
    ]
    duration = max(get_audio_duration(audio_path) / speed, max(s["end"] for s in segments) + 0.25)
    total_frames = int(math.ceil(duration * FPS))

    top_title = data.get("top_title", data["title"])
    title_color = data.get("title_color", "#FFD000")
    title_font = fit_title_font(font_path, top_title, max_width=WIDTH - 90, start_size=96, min_size=56)
    sub_font = ImageFont.truetype(font_path, 58)

    prepared_imgs = {s["id"]: prepare_stage_image(ROOT_DIR / s["image"]) for s in segments}
    hook_overlay = render_hook_overlay(font_path, data["hook_card"])
    outro_overlay = render_outro_overlay(font_path)

    header_bar = Image.new("RGB", (WIDTH, TOP_BAR_H), (0, 0, 0))
    hd = ImageDraw.Draw(header_bar)
    draw_outlined_text(
        hd, (WIDTH // 2, 185), top_title, title_font,
        fill=title_color, stroke_fill="#FFFFFF", stroke_width=8, shadow=True,
    )

    sub_bars = {}
    sub_color = data["characters"]["narrator"].get("subtitle_color", "#FFE600")
    for seg in segments:
        bar = Image.new("RGB", (WIDTH, BOTTOM_BAR_H), (0, 0, 0))
        sd = ImageDraw.Draw(bar)
        lines = wrap_chinese_text(seg["text"], sub_font, max_width=WIDTH - 144, draw=sd)
        line_h = 78
        start_y = 95 if len(lines) <= 2 else 65
        for i, line in enumerate(lines[:3]):
            draw_outlined_text(
                sd, (WIDTH // 2, start_y + i * line_h), line, sub_font,
                fill=sub_color, stroke_fill="#000000", stroke_width=6,
            )
        sub_bars[seg["id"]] = bar
    empty_sub = Image.new("RGB", (WIDTH, BOTTOM_BAR_H), (0, 0, 0))

    dry_mp4 = out_dir / f"{slug}_dry.mp4"
    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-",
        "-i", str(audio_path),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-af", f"atempo={speed:.3f},loudnorm=I=-16:TP=-1.5:LRA=11",
        "-shortest", "-movflags", "+faststart",
        str(dry_mp4),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    preview_map = {
        15: out_dir / "preview_hook.jpg",
        int(total_frames * 0.45): out_dir / "preview_mid.jpg",
        max(16, total_frames - 45): out_dir / "preview_outro.jpg",
    }

    seg_idx = 0
    for fi in range(total_frames):
        t = fi / FPS
        while seg_idx + 1 < len(segments) and t >= segments[seg_idx + 1]["start"]:
            seg_idx += 1
        seg = segments[seg_idx]
        seg_dur = max(0.01, seg["end"] - seg["start"])
        elapsed = max(0.0, t - seg["start"])
        progress = min(1.0, elapsed / seg_dur)

        frame = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
        frame.paste(header_bar, (0, 0))

        stage = crop_stage_frame(prepared_imgs[seg["id"]], progress, elapsed, seg.get("motion", "zoom_in"))
        if seg.get("type") == "hook":
            stage_rgba = stage.convert("RGBA")
            stage_rgba.alpha_composite(hook_overlay)
            stage = stage_rgba.convert("RGB")
        elif seg.get("type") == "outro":
            stage_rgba = stage.convert("RGBA")
            stage_rgba.alpha_composite(outro_overlay)
            stage = stage_rgba.convert("RGB")

        frame.paste(stage, (0, STAGE_Y))

        # 底部金色进度条
        prog_w = int(WIDTH * (fi / max(1, total_frames - 1)))
        if prog_w > 0:
            fd = ImageDraw.Draw(frame)
            fd.rectangle([0, STAGE_Y + STAGE_H - 6, WIDTH, STAGE_Y + STAGE_H], fill=(35, 35, 35))
            fd.rectangle([0, STAGE_Y + STAGE_H - 6, prog_w, STAGE_Y + STAGE_H], fill=(255, 208, 0))

        frame.paste(sub_bars[seg["id"]] if t <= seg["end"] + 0.2 else empty_sub, (0, STAGE_Y + STAGE_H))

        if fi in preview_map:
            frame.save(preview_map[fi], quality=92)
        proc.stdin.write(frame.tobytes())

    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("干声母版渲染失败")
    print(f"[OK] 干声母版已生成: {dry_mp4} ({duration:.2f}s)")

    # 4. 混入 BGM 侧链闪避并输出终版 (_final.mp4)
    bgm_path = Path(data["bgm"])
    final_mp4 = out_dir / f"{slug}_final.mp4"
    mix_bgm_master(dry_mp4, bgm_path, float(data.get("bgm_volume", 0.20)), final_mp4, duration)


def main() -> None:
    parser = argparse.ArgumentParser(description="生成抖音 + 微信视频号双平台爆款交付包")
    parser.add_argument("--script", required=True, type=Path)
    args = parser.parse_args()
    build_package(args.script)


if __name__ == "__main__":
    main()
