#!/usr/bin/env python3
"""
通用数据驱动全平台升级封装流水线（替代所有历史 upgrade_*_package.py）：
1. 生成全平台四尺寸亮黄高点击封面（优化视觉居中与干净主图构图，杜绝英文与违禁词）；
2. Cold Open / Outro 使用主视觉柔焦暗化背景（与正片画风自然衔接）、去掉冗余长字幕，默认带轻微 zoompan 推镜；
3. 支持平滑 xfade 交叉淡化转场（默认 0.35s 消除黑到白硬切闪烁）或 --fast-copy 无损拼接；
4. 仅在最终母带阶段执行单次 -16 LUFS 侧链闪避 BGM 混音，并显式锁定 -ar 44100 消除 96kHz 过采样；
5. 自动生成全平台发布文案包并执行合规与字数终检。

用法:
  python3 src/package_full_zh.py --script scripts_json/life_peak_full_zh.json
  python3 src/package_full_zh.py --script scripts_json/life_peak_full_zh.json --covers-only
  python3 src/package_full_zh.py --script scripts_json/life_peak_full_zh.json --publish-only
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from common.config import (
    INPUT_DIR,
    OUTPUT_DIR,
    load_settings,
    resolve_bgm_path,
    resolve_project_path,
)
from common.media import FFMPEG_BIN, fmt_mmss, get_audio_duration, normalize_wav
from common.typography import (
    dark_bg,
    draw_outlined_text,
    find_chinese_font,
    fit_rect_cover,
    fit_title_font,
)
from douyin_compliance import check_json_detailed, check_text_file, print_report
from tts_voicestudio import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    DEFAULT_VOICE,
    ensure_backend_running,
    synthesize_line,
)

W, H, FPS = 1920, 1080, 30


def soft_art_bg(img_path: Path, w: int, h: int, brightness: float = 0.24) -> Image.Image:
    """使用主视觉原画做高斯模糊+柔和压暗衬底，与正片画风自然衔接，消除死黑割裂感。"""
    src = Image.open(img_path).convert("RGB")
    scale = max(w / src.width, h / src.height)
    nw, nh = int(src.width * scale), int(src.height * scale)
    bg = src.resize((nw, nh), Image.Resampling.LANCZOS)
    bg = bg.crop(((nw - w) // 2, (nh - h) // 2, (nw + w) // 2, (nh + h) // 2))
    bg = bg.filter(ImageFilter.GaussianBlur(radius=18))
    arr = np.clip(np.array(bg, dtype=np.float32) * brightness, 14, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB").convert("RGBA")


def build_cover_9x16(cov: dict[str, Any], font_path: str, out_path: Path) -> None:
    cw, ch = 1080, 1920
    main_art_path = resolve_project_path(cov["main_art"])
    canvas = soft_art_bg(main_art_path, cw, ch, brightness=0.20)
    d = ImageDraw.Draw(canvas)

    # 视觉重心下移居中，消除底部过大留空，同时避开抖音顶部/底部 UI
    art = fit_rect_cover(main_art_path, 880, 580, radius=32)
    ax, ay = (cw - 880) // 2, 240
    d.rounded_rectangle((ax - 12, ay - 12, ax + 892, ay + 592), radius=38, fill=(255, 230, 0, 255))
    canvas.paste(art, (ax, ay), art)

    line1, line2 = cov["line1"], cov["line2"]
    f_h1 = fit_title_font(font_path, line1, cw - 80, start_size=140, min_size=92)
    f_h2 = fit_title_font(font_path, line2, cw - 80, start_size=122, min_size=84)
    draw_outlined_text(d, (cw // 2, 1020), line1, f_h1, fill="#FFE600", stroke_fill="#000000", stroke_width=16, shadow=True)
    draw_outlined_text(d, (cw // 2, 1215), line2, f_h2, fill="#FFE600", stroke_fill="#000000", stroke_width=16, shadow=True)

    pill_txt = cov["pill"]
    f_pill = fit_title_font(font_path, pill_txt, cw - 160, start_size=56, min_size=38)
    d.rounded_rectangle((60, 1375, cw - 60, 1520), radius=34, fill=(224, 24, 24, 250), outline=(255, 230, 0, 255), width=7)
    draw_outlined_text(d, (cw // 2, 1448), pill_txt, f_pill, fill="#FFFFFF", stroke_fill="#000000", stroke_width=6)

    canvas.convert("RGB").save(out_path, quality=95)
    print(f"[OK] 抖音/视频号 9:16 亮黄封面已生成: {out_path}")


def build_cover_3x4(cov: dict[str, Any], font_path: str, out_path: Path) -> None:
    cw, ch = 1080, 1440
    main_art_path = resolve_project_path(cov["main_art"])
    canvas = soft_art_bg(main_art_path, cw, ch, brightness=0.20)
    d = ImageDraw.Draw(canvas)

    art_w, art_h = 860, 550
    art = fit_rect_cover(main_art_path, art_w, art_h, radius=32)
    ax, ay = (cw - art_w) // 2, 82
    d.rounded_rectangle((ax - 10, ay - 10, ax + art_w + 10, ay + art_h + 10), radius=38, fill=(255, 230, 0, 255))
    canvas.paste(art, (ax, ay), art)

    badge = cov.get("badge_3x4", "硬核科普")
    f_badge = fit_title_font(font_path, badge, 300, start_size=40, min_size=28)
    d.rounded_rectangle((ax + 22, ay + 22, ax + 356, ay + 90), radius=18, fill=(224, 24, 24, 248), outline=(255, 230, 0, 255), width=4)
    draw_outlined_text(d, (ax + 189, ay + 56), badge, f_badge, fill="#FFE600", stroke_fill="#000000", stroke_width=4)

    line1, line2 = cov["line1"], cov["line2"]
    f_h1 = fit_title_font(font_path, line1, cw - 80, start_size=136, min_size=88)
    f_h2 = fit_title_font(font_path, line2, cw - 80, start_size=118, min_size=80)
    draw_outlined_text(d, (cw // 2, 815), line1, f_h1, fill="#FFE600", stroke_fill="#000000", stroke_width=15, shadow=True)
    draw_outlined_text(d, (cw // 2, 1005), line2, f_h2, fill="#FFE600", stroke_fill="#000000", stroke_width=15, shadow=True)

    pill_txt = cov.get("pill_3x4", cov["pill"])
    f_pill = fit_title_font(font_path, pill_txt, cw - 160, start_size=54, min_size=38)
    d.rounded_rectangle((64, 1175, cw - 64, 1305), radius=32, fill=(224, 24, 24, 250), outline=(255, 230, 0, 255), width=7)
    draw_outlined_text(d, (cw // 2, 1240), pill_txt, f_pill, fill="#FFFFFF", stroke_fill="#000000", stroke_width=6)

    canvas.convert("RGB").save(out_path, quality=95)
    print(f"[OK] 视频号 3:4 亮黄封面已生成: {out_path}")


def build_bilibili_16x9(cov: dict[str, Any], font_path: str, out_path: Path) -> None:
    main_art_path = resolve_project_path(cov["main_art"])
    canvas = soft_art_bg(main_art_path, W, H, brightness=0.20)
    d = ImageDraw.Draw(canvas)

    # 干净单主图大卡（去掉左下角重叠副图，避免遮挡主体）
    card_w, card_h = 700, 830
    main_card = fit_rect_cover(main_art_path, card_w, card_h)
    cx0, cy0 = 64, 125
    d.rounded_rectangle((cx0 - 10, cy0 - 10, cx0 + card_w + 10, cy0 + card_h + 10), radius=36, fill=(255, 230, 0, 255))
    canvas.paste(main_card, (cx0, cy0), main_card)

    badge = cov.get("badge_16x9", cov.get("badge_3x4", "深度科普"))
    f_badge = fit_title_font(font_path, badge, 300, start_size=44, min_size=30)
    d.rounded_rectangle((cx0 + 24, cy0 + 24, cx0 + 356, cy0 + 100), radius=20, fill=(224, 24, 24, 248), outline=(255, 230, 0, 255), width=4)
    draw_outlined_text(d, (cx0 + 190, cy0 + 62), badge, f_badge, fill="#FFE600", stroke_fill="#000000", stroke_width=5)

    rx = 1350
    kicker = cov.get("kicker_16x9", "硬核科普 · 颠覆认知")
    f_kick = fit_title_font(font_path, kicker, 730, start_size=44, min_size=32)
    d.rounded_rectangle((rx - 390, 125, rx + 390, 215), radius=24, fill=(255, 230, 0, 255), outline=(0, 0, 0, 255), width=6)
    d.text((rx, 170), kicker, font=f_kick, fill="#111111", anchor="mm")

    line1, line2 = cov["line1"], cov["line2"]
    f_h1 = fit_title_font(font_path, line1, 1040, start_size=144, min_size=96)
    f_h2 = fit_title_font(font_path, line2, 1040, start_size=128, min_size=88)
    draw_outlined_text(d, (rx, 390), line1, f_h1, fill="#FFE600", stroke_fill="#000000", stroke_width=16, shadow=True)
    draw_outlined_text(d, (rx, 595), line2, f_h2, fill="#FFE600", stroke_fill="#000000", stroke_width=16, shadow=True)

    pill_txt = cov.get("pill_3x4", cov["pill"])
    f_pill = fit_title_font(font_path, pill_txt, 900, start_size=56, min_size=38)
    d.rounded_rectangle((rx - 495, 765, rx + 445, 905), radius=34, fill=(224, 24, 24, 250), outline=(255, 230, 0, 255), width=7)
    draw_outlined_text(d, (rx - 25, 835), pill_txt, f_pill, fill="#FFFFFF", stroke_fill="#000000", stroke_width=6)

    canvas.convert("RGB").save(out_path, quality=95)
    print(f"[OK] B站 16:9 亮黄封面已生成: {out_path}")


def build_bilibili_4x3(cov: dict[str, Any], font_path: str, out_path: Path) -> None:
    cw, ch = 1600, 1200
    main_art_path = resolve_project_path(cov["main_art"])
    canvas = soft_art_bg(main_art_path, cw, ch, brightness=0.20)
    d = ImageDraw.Draw(canvas)

    card_w, card_h = 690, 470
    cy0 = 52
    l_card = fit_rect_cover(main_art_path, card_w, card_h)
    r_art = cov.get("alt_art") or cov.get("sub_art") or cov["main_art"]
    r_card = fit_rect_cover(resolve_project_path(r_art), card_w, card_h)

    lx0 = 78
    d.rounded_rectangle((lx0 - 8, cy0 - 8, lx0 + card_w + 8, cy0 + card_h + 8), radius=28, fill=(255, 230, 0, 255))
    canvas.paste(l_card, (lx0, cy0), l_card)

    rx0 = cw - 78 - card_w
    d.rounded_rectangle((rx0 - 8, cy0 - 8, rx0 + card_w + 8, cy0 + card_h + 8), radius=28, fill=(224, 24, 24, 255))
    canvas.paste(r_card, (rx0, cy0), r_card)

    tag_txt = cov.get("tag_4x3", cov.get("badge_16x9", "深度科普"))
    f_tag = fit_title_font(font_path, tag_txt, 580, start_size=44, min_size=30)
    d.rounded_rectangle((cw // 2 - 310, 28, cw // 2 + 310, 108), radius=40, fill=(255, 230, 0, 255), outline=(0, 0, 0, 255), width=6)
    d.text((cw // 2, 68), tag_txt, font=f_tag, fill="#111111", anchor="mm")

    line1, line2 = cov["line1"], cov["line2"]
    f_h1 = fit_title_font(font_path, line1, cw - 100, start_size=150, min_size=98)
    f_h2 = fit_title_font(font_path, line2, cw - 100, start_size=132, min_size=88)
    draw_outlined_text(d, (cw // 2, 665), line1, f_h1, fill="#FFE600", stroke_fill="#000000", stroke_width=16, shadow=True)
    draw_outlined_text(d, (cw // 2, 865), line2, f_h2, fill="#FFE600", stroke_fill="#000000", stroke_width=16, shadow=True)

    pill_txt = cov.get("pill_3x4", cov["pill"])
    f_pill = fit_title_font(font_path, pill_txt, cw - 300, start_size=58, min_size=40)
    d.rounded_rectangle((170, 995, cw - 210, 1125), radius=34, fill=(224, 24, 24, 250), outline=(255, 230, 0, 255), width=7)
    draw_outlined_text(d, ((170 + cw - 210) // 2, 1060), pill_txt, f_pill, fill="#FFFFFF", stroke_fill="#000000", stroke_width=6)

    canvas.convert("RGB").save(out_path, quality=95)
    print(f"[OK] B站 4:3 亮黄封面已生成: {out_path}")


def build_cold_open_frame(card: dict[str, Any], cov: dict[str, Any], font_path: str, out_jpg: Path) -> None:
    """清爽片头钩子卡片：柔焦主图衬底 + 精简两行大字 + 核心看点条（去掉底部冗余长字幕）。"""
    art_path = resolve_project_path(card.get("art") or cov["main_art"])
    canvas = soft_art_bg(art_path, W, H, brightness=0.26)
    d = ImageDraw.Draw(canvas)

    art = fit_rect_cover(art_path, 580, 560, radius=30)
    ax, ay = 130, 260
    d.rounded_rectangle((ax - 12, ay - 12, ax + 592, ay + 572), radius=36, fill=(255, 255, 255, 255), outline=(255, 230, 0, 255), width=6)
    canvas.paste(art, (ax, ay), art)

    rx = 1295
    kicker = card.get("kicker", cov.get("kicker_16x9", "硬核科普 · 颠覆认知"))
    f_kick = fit_title_font(font_path, kicker, 670, start_size=40, min_size=28)
    d.rounded_rectangle((rx - 360, 270, rx + 360, 344), radius=37, fill=(255, 255, 255, 242))
    d.text((rx, 307), kicker, font=f_kick, fill="#111111", anchor="mm")

    line1 = card.get("line1", cov["line1"])
    line2 = card.get("line2", cov["line2"])
    f_m1 = fit_title_font(font_path, line1, 880, start_size=102, min_size=68)
    f_m2 = fit_title_font(font_path, line2, 880, start_size=102, min_size=68)
    draw_outlined_text(d, (rx, 480), line1, f_m1, fill="#FFE600", stroke_fill="#000000", stroke_width=12, shadow=True)
    draw_outlined_text(d, (rx, 615), line2, f_m2, fill="#FFE600", stroke_fill="#000000", stroke_width=12, shadow=True)

    badge_text = card.get("badge", cov["pill"])
    f_badge = fit_title_font(font_path, badge_text, 840, start_size=42, min_size=28)
    d.rounded_rectangle((rx - 460, 725, rx + 460, 825), radius=28, fill=(224, 24, 24, 248), outline=(255, 230, 0, 255), width=5)
    d.text((rx, 775), badge_text, font=f_badge, fill="#FFFFFF", anchor="mm")

    canvas.convert("RGB").save(out_jpg, quality=94)


def build_outro_frame(card: dict[str, Any], cov: dict[str, Any], font_path: str, out_jpg: Path) -> None:
    """清爽片尾互动卡：柔焦原画衬底 + 强互动提问 + 追更钩子（去掉底部重复长字幕）。"""
    art_path = resolve_project_path(cov["main_art"])
    canvas = soft_art_bg(art_path, W, H, brightness=0.22)
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle((220, 195, W - 220, 885), radius=46, fill=(14, 18, 30, 230), outline=(255, 230, 0, 255), width=6)

    brand_cfg = load_settings().get("branding", {})
    headline = card.get("headline", "你怎么看？评论区聊聊！")
    cta = card.get("cta", "评论区写下你的选择")
    share_hint = card.get("share_hint", "转发给身边的朋友一起涨知识 →")
    follow_cta = card.get("follow_cta") or brand_cfg.get("next_episode_cta", "关注我，下期继续拆解反常识真相")

    f_big = fit_title_font(font_path, headline, 1340, start_size=74, min_size=50)
    f_mid = fit_title_font(font_path, cta, 960, start_size=48, min_size=34)
    f_share = fit_title_font(font_path, share_hint, 1280, start_size=44, min_size=32)
    f_follow = fit_title_font(font_path, follow_cta, 1280, start_size=38, min_size=28)

    draw_outlined_text(d, (W // 2, 345), headline, f_big, fill="#FFE600", stroke_fill="#000000", stroke_width=7)
    d.rounded_rectangle((420, 465, W - 420, 565), radius=50, fill=(224, 24, 24, 248))
    d.text((W // 2, 515), cta, font=f_mid, fill="#FFFFFF", anchor="mm")
    d.text((W // 2, 665), share_hint, font=f_share, fill="#FFE680", anchor="mm")
    d.text((W // 2, 775), follow_cta, font=f_follow, fill="#D8E2F2", anchor="mm")

    canvas.convert("RGB").save(out_jpg, quality=94)


def make_card_clip(
    img_jpg: Path,
    wav_path: Path,
    out_mp4: Path,
    speed: float = 1.06,
    use_zoompan: bool = True,
    fade_in: float = 0.0,
    fade_out: float = 0.0,
) -> float:
    dur = get_audio_duration(wav_path) / speed + 0.35
    total_frames = max(1, int(round(dur * FPS)))

    if use_zoompan:
        cmd = [FFMPEG_BIN, "-y", "-i", str(img_jpg), "-i", str(wav_path)]
    else:
        cmd = [FFMPEG_BIN, "-y", "-loop", "1", "-t", f"{dur:.3f}", "-i", str(img_jpg), "-i", str(wav_path)]
    v_filters: list[str] = []
    if use_zoompan:
        v_filters.append(
            f"zoompan=z='1+0.025*on/{total_frames}':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={total_frames}:s={W}x{H}:fps={FPS}"
        )
    if fade_in > 0:
        v_filters.append(f"fade=t=in:st=0:d={fade_in:.2f}")
    if fade_out > 0:
        v_filters.append(f"fade=t=out:st={max(0.1, dur - fade_out):.2f}:d={fade_out:.2f}")
    if v_filters:
        cmd.extend(["-vf", ",".join(v_filters)])

    a_filters = [f"atempo={speed:.3f}", "apad=pad_dur=0.35"]
    if fade_in > 0:
        a_filters.append(f"afade=t=in:st=0:d={fade_in:.2f}")
    if fade_out > 0:
        a_filters.append(f"afade=t=out:st={max(0.1, dur - fade_out):.2f}:d={fade_out:.2f}")

    cmd.extend(
        [
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-r", str(FPS), "-video_track_timescale", "15360", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "192k",
            "-af", ",".join(a_filters),
            "-shortest", str(out_mp4),
        ]
    )
    subprocess.run(cmd, capture_output=True, check=True)
    return get_audio_duration(out_mp4)


def concat_dry_video(
    hook_mp4: Path,
    main_mp4: Path,
    outro_mp4: Path,
    dry_mp4: Path,
    out_dir: Path,
    xfade_dur: float = 0.35,
    fast_copy: bool = False,
) -> None:
    """支持平滑 xfade 交叉淡化转场（消除黑到白硬切闪烁）或 fast_copy 无损快速拼接。"""
    if not fast_copy and xfade_dur > 0:
        d_hook = get_audio_duration(hook_mp4)
        d_main = get_audio_duration(main_mp4)
        off1 = max(0.2, d_hook - xfade_dur)
        off2 = max(off1 + 0.5, d_hook + d_main - 2 * xfade_dur)
        fc = (
            f"[0:v]fps={FPS},settb=AVTB,format=yuv420p[v0];"
            f"[1:v]fps={FPS},settb=AVTB,format=yuv420p[v1];"
            f"[2:v]fps={FPS},settb=AVTB,format=yuv420p[v2];"
            f"[v0][v1]xfade=transition=fade:duration={xfade_dur:.2f}:offset={off1:.3f}[v01];"
            f"[v01][v2]xfade=transition=fade:duration={xfade_dur:.2f}:offset={off2:.3f},format=yuv420p[vout];"
            f"[0:a][1:a]acrossfade=d={xfade_dur:.2f}[a01];"
            f"[a01][2:a]acrossfade=d={xfade_dur:.2f}[aout]"
        )
        subprocess.run(
            [
                FFMPEG_BIN, "-y",
                "-i", str(hook_mp4), "-i", str(main_mp4), "-i", str(outro_mp4),
                "-filter_complex", fc,
                "-map", "[vout]", "-map", "[aout]",
                "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-r", str(FPS), "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "192k",
                "-movflags", "+faststart", str(dry_mp4),
            ],
            capture_output=True,
            check=True,
        )
        print(f"[OK] 已使用 {xfade_dur:.2f}s 平滑淡入淡出转场生成干声母版: {dry_mp4}")
        return

    concat_txt = out_dir / "_tmp_concat.txt"
    concat_txt.write_text(
        f"file '{hook_mp4.resolve()}'\nfile '{main_mp4.resolve()}'\nfile '{outro_mp4.resolve()}'\n",
        encoding="utf-8",
    )
    expected_dur = get_audio_duration(hook_mp4) + get_audio_duration(main_mp4) + get_audio_duration(outro_mp4)
    need_reencode = False
    try:
        subprocess.run(
            [
                FFMPEG_BIN, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
                "-c:v", "copy", "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "192k",
                "-movflags", "+faststart", str(dry_mp4),
            ],
            capture_output=True,
            check=True,
        )
        actual_dur = get_audio_duration(dry_mp4)
        if abs(actual_dur - expected_dur) > 2.5:
            print(f"[INFO] 检测到无损拼接时间基不一致 ({actual_dur:.1f}s vs 预期 {expected_dur:.1f}s)，自动回退统一时间基重编码...")
            need_reencode = True
        else:
            print(f"[OK] 已使用无损拼接 (-c:v copy) 生成干声母版: {dry_mp4} ({actual_dur:.2f}s)")
    except subprocess.CalledProcessError:
        need_reencode = True
    if need_reencode:
        fc = (
            f"[0:v]fps={FPS},scale={W}:{H},setsar=1,format=yuv420p[v0];"
            f"[1:v]fps={FPS},scale={W}:{H},setsar=1,format=yuv420p[v1];"
            f"[2:v]fps={FPS},scale={W}:{H},setsar=1,format=yuv420p[v2];"
            f"[0:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a0];"
            f"[1:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a1];"
            f"[2:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a2];"
            f"[v0][a0][v1][a1][v2][a2]concat=n=3:v=1:a=1[vout][aout]"
        )
        subprocess.run(
            [
                FFMPEG_BIN, "-y",
                "-i", str(hook_mp4), "-i", str(main_mp4), "-i", str(outro_mp4),
                "-filter_complex", fc,
                "-map", "[vout]", "-map", "[aout]",
                "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-r", str(FPS),
                "-video_track_timescale", "15360", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "192k",
                "-movflags", "+faststart", str(dry_mp4),
            ],
            capture_output=True,
            check=True,
        )
        print(f"[OK] 已使用 concat 滤镜统一时间基生成干声母版: {dry_mp4} ({get_audio_duration(dry_mp4):.2f}s)")
    concat_txt.unlink(missing_ok=True)


def write_publish_info(ep_id: str, pkg: dict[str, Any], hook_dur: float, out_txt: Path) -> None:
    pub = pkg["publish"]
    chapters = pkg.get("chapters", [])
    chap_lines = []
    for ch in chapters:
        ts = float(ch["offset"]) if ch.get("absolute") else hook_dur + float(ch["offset"])
        chap_lines.append(f"{fmt_mmss(ts)} {ch['title']}")
    chap_str = "\n".join(chap_lines)

    dy_titles = []
    for idx, item in enumerate(pub.get("douyin_titles", [])):
        label = chr(ord("A") + idx)
        style = item.get("style", "推荐") if isinstance(item, dict) else "推荐"
        text = item["text"] if isinstance(item, dict) else str(item)
        dy_titles.append(f"方案{label}（{style}，{len(text)}字）：{text}")

    wx_titles = []
    for idx, item in enumerate(pub.get("wechat_short_titles", [])):
        label = chr(ord("A") + idx)
        style = item.get("style", "推荐") if isinstance(item, dict) else "推荐"
        text = item["text"] if isinstance(item, dict) else str(item)
        wx_titles.append(f"方案{label}（{style}，{len(text)}字）：{text}")

    highlights = "\n".join(f"• {h}" for h in pub.get("highlights", []))
    tags_str = " ".join(pub.get("hashtags", []))
    track = pub.get("track", "science")

    txt = f"""============================================================
零、发布前 5 秒防呆自检（对齐全平台审核红线）
============================================================
[ ] 标题已粘贴完整且无漏字/错字（严禁只贴 #标签 不写正文！）
[ ] 话题标签纯净：无英文 slug、无跨垂类 #AI、无 #作品由ai生成
[ ] 按平台上传对应亮黄封面：
    • 抖音竖流：{ep_id}_cover_9x16.jpeg
    • 微信视频号推荐流/主页（首选 3:4）：{ep_id}_cover_3x4.jpeg
    • B站 16:9 / 微信群横屏卡片：{ep_id}_bilibili_16x9.jpeg
    • B站 4:3 封面位：{ep_id}_bilibili_4x3.jpeg
[ ] >60s 深度中视频务必在抖音「扩展信息 → 视频章节」粘贴下方 {len(chapters)} 段时间戳
[ ] 发布后 1 分钟内，把文末「置顶首评」发到评论区并置顶

============================================================
一、抖音创作者中心 / B站 标题与简介配置  [赛道: {track}]
============================================================

【1. 作品标题（严格 ≤30 字，重前 3 秒钩子与搜索词）】
{chr(10).join(dy_titles)}

【2. 作品简介 + 话题标签（直接整段复制）】
{pub['douyin_desc']}

核心看点：
{highlights}

{tags_str}

【3. 扩展信息 → 视频章节（抖音中视频 / B站分P章节直接粘贴）】
{chap_str}

============================================================
二、微信视频号（WeChat Channels）发布配置  [重停留 + 社交转发]
============================================================

【1. 短标题（严格 6~16 字，无逗号/感叹号，逗号用空格代替，直接填「短标题」栏）】
{chr(10).join(wx_titles)}

【2. 视频描述 + #话题（直接整段复制）】
{pub['wechat_desc']}

{tags_str}

============================================================
三、全平台通用置顶首评互动话术（发布后 1 分钟内自评并置顶）
============================================================
{pub['pin_comment']}
"""
    out_txt.write_text(txt, encoding="utf-8")
    print(f"[OK] 全平台发布包已生成: {out_txt}")


def run_package(
    script_path: Path,
    covers_only: bool = False,
    publish_only: bool = False,
    force: bool = False,
    use_zoompan: bool = True,
    fast_copy: bool = False,
    bgm_override: str | None = None,
) -> Path:
    findings = check_json_detailed(script_path)
    n_block, _ = print_report(findings, script_path)
    if n_block > 0 and not force:
        raise SystemExit(
            f"[ABORT] {script_path.name} 存在 {n_block} 处红线/字数违规，已阻断打包（追加 --force 可跳过）。"
        )

    data = json.loads(script_path.read_text(encoding="utf-8"))
    if "package" not in data:
        raise KeyError(
            f"{script_path} 缺少 `package` 配置段。请参照 scripts_json/life_peak_full_zh.json 补充 cover/chapters/publish 字段。"
        )

    ep_id = data["episode_id"]
    pkg = data["package"]
    cov = pkg["cover"]
    out_dir = OUTPUT_DIR / ep_id
    out_dir.mkdir(parents=True, exist_ok=True)
    font_path = find_chinese_font()

    if not publish_only:
        build_cover_9x16(cov, font_path, out_dir / f"{ep_id}_cover_9x16.jpeg")
        build_cover_3x4(cov, font_path, out_dir / f"{ep_id}_cover_3x4.jpeg")
        build_bilibili_16x9(cov, font_path, out_dir / f"{ep_id}_bilibili_16x9.jpeg")
        build_bilibili_4x3(cov, font_path, out_dir / f"{ep_id}_bilibili_4x3.jpeg")

    if covers_only:
        return out_dir

    pub_txt = out_dir / "douyin_publish_info.txt"
    if publish_only:
        write_publish_info(ep_id, pkg, hook_dur=float(pkg.get("estimated_hook_dur", 8.0)), out_txt=pub_txt)
        pub_findings = check_text_file(pub_txt)
        pub_block, _ = print_report(pub_findings, pub_txt)
        if pub_block > 0 and not force:
            raise SystemExit(f"[ABORT] 发布文案包合规终检未通过: {pub_txt}")
        return pub_txt

    main_mp4 = out_dir / f"{ep_id}.mp4"
    if not main_mp4.exists():
        raise FileNotFoundError(f"找不到主片 {main_mp4}，请先运行 dub_full_video.py。")

    tts_cfg = data.get("tts", {})
    base_url = tts_cfg.get("base_url", DEFAULT_BASE_URL)
    model = tts_cfg.get("model", DEFAULT_MODEL)
    voice = tts_cfg.get("voice", DEFAULT_VOICE)

    tts_dir = INPUT_DIR / f"{ep_id}_tts"
    tts_dir.mkdir(parents=True, exist_ok=True)
    hook_raw, hook_wav = tts_dir / "cold_open_raw.wav", tts_dir / "cold_open.wav"
    outro_raw, outro_wav = tts_dir / "outro_raw.wav", tts_dir / "outro.wav"

    if not hook_wav.exists() or not outro_wav.exists():
        ensure_backend_running(base_url)
    if not hook_wav.exists():
        synthesize_line(base_url, model, voice, data["cold_open"]["text"], hook_raw)
        normalize_wav(hook_raw, hook_wav)
    if not outro_wav.exists():
        synthesize_line(base_url, model, voice, data["outro"]["text"], outro_raw)
        normalize_wav(outro_raw, outro_wav)

    hook_jpg = out_dir / "preview_cold_open.jpg"
    outro_jpg = out_dir / "preview_outro_16x9.jpg"
    build_cold_open_frame(pkg.get("cold_open_card", {}), cov, font_path, hook_jpg)
    build_outro_frame(pkg.get("outro_card", {}), cov, font_path, outro_jpg)

    settings = load_settings()
    audio_cfg = settings.get("audio", {})
    vid_cfg = settings.get("video", {})
    fade_dur = float(vid_cfg.get("xfade_duration", 0.35))

    hook_mp4 = out_dir / "_tmp_hook.mp4"
    outro_mp4 = out_dir / "_tmp_outro.mp4"
    hook_dur = make_card_clip(
        hook_jpg, hook_wav, hook_mp4,
        speed=float(pkg.get("hook_speed", 1.06)), use_zoompan=use_zoompan,
        fade_in=0.25, fade_out=fade_dur,
    )
    outro_dur = make_card_clip(
        outro_jpg, outro_wav, outro_mp4,
        speed=float(pkg.get("outro_speed", 1.05)), use_zoompan=use_zoompan,
        fade_in=fade_dur, fade_out=0.35,
    )
    print(f"[OK] Cold Open ({hook_dur:.2f}s) & Outro ({outro_dur:.2f}s) 已生成（含平滑淡入淡出）")

    dry_mp4 = out_dir / f"{ep_id}_dry.mp4"
    concat_dry_video(hook_mp4, main_mp4, outro_mp4, dry_mp4, out_dir, xfade_dur=0.0, fast_copy=True)
    total_dur = get_audio_duration(dry_mp4)

    bgm_path = resolve_bgm_path(bgm_override or pkg.get("bgm"))
    if bgm_path is None:
        raise FileNotFoundError(
            "找不到可用的 BGM 文件。请将 BGM 放入 assets/bgm/ 或通过 --bgm / 环境变量 Y2D_BGM_PATH 指定。"
        )
    bgm_vol = float(pkg.get("bgm_volume", audio_cfg.get("bgm_volume", 0.14)))
    master_lufs = audio_cfg.get("master_lufs", -16)
    master_tp = audio_cfg.get("master_tp", -1.5)
    master_lra = audio_cfg.get("master_lra", 11)
    sample_rate = int(audio_cfg.get("sample_rate", 44100))

    final_mp4 = out_dir / f"{ep_id}_final.mp4"
    fade_st = max(1.0, total_dur - 2.5)
    fc = (
        f"[0:a]asplit=2[vo][vo_sc];"
        f"[1:a]volume={bgm_vol:.2f},afade=t=in:st=0:d=0.8,afade=t=out:st={fade_st:.2f}:d=2.2[bgm];"
        f"[bgm][vo_sc]sidechaincompress=threshold=0.03:ratio=5:attack=15:release=280[bgm_duck];"
        f"[vo][bgm_duck]amix=inputs=2:duration=first:normalize=0,"
        f"loudnorm=I={master_lufs}:TP={master_tp}:LRA={master_lra}[outa]"
    )
    subprocess.run(
        [
            FFMPEG_BIN, "-y", "-i", str(dry_mp4),
            "-stream_loop", "-1", "-i", str(bgm_path),
            "-filter_complex", fc, "-map", "0:v:0", "-map", "[outa]",
            "-c:v", "copy", "-c:a", "aac", "-ar", str(sample_rate), "-ac", "2", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart", str(final_mp4),
        ],
        capture_output=True,
        check=True,
    )
    print(f"[OK] 含 BGM 终版已输出 ({master_lufs} LUFS, {sample_rate}Hz, BGM={bgm_path.name}): {final_mp4}")

    for tmp in (hook_mp4, outro_mp4):
        tmp.unlink(missing_ok=True)

    write_publish_info(ep_id, pkg, hook_dur, pub_txt)
    pub_findings = check_text_file(pub_txt)
    pub_block, _ = print_report(pub_findings, pub_txt)
    if pub_block > 0 and not force:
        raise SystemExit(f"[ABORT] 发布文案包合规终检未通过: {pub_txt}")

    return final_mp4


def main() -> None:
    parser = argparse.ArgumentParser(description="通用数据驱动全平台升级封装流水线")
    parser.add_argument("--script", required=True, type=Path, help="含 package 配置段的脚本 JSON")
    parser.add_argument("--covers-only", action="store_true", help="仅生成四尺寸封面图")
    parser.add_argument("--publish-only", action="store_true", help="仅生成并校验全平台发布文案包")
    parser.add_argument("--no-zoompan", action="store_true", help="关闭 Cold Open / Outro 轻微推镜动效")
    parser.add_argument("--fast-copy", action="store_true", help="使用 -c:v copy 无损快速拼接（跳过 xfade 交叉淡化）")
    parser.add_argument("--bgm", default=None, help="自定义 BGM 文件路径（相对项目根目录或绝对路径）")
    parser.add_argument("--force", action="store_true", help="忽略合规与字数红线阻断")
    args = parser.parse_args()
    run_package(
        args.script,
        covers_only=args.covers_only,
        publish_only=args.publish_only,
        force=args.force,
        use_zoompan=not args.no_zoompan,
        fast_copy=args.fast_copy,
        bgm_override=args.bgm,
    )


if __name__ == "__main__":
    main()
