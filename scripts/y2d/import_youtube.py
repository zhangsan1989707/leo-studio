#!/usr/bin/env python3
"""
从 YouTube 链接一键导入剧集到 leo-studio (y2d 产线)：
1. 用 yt-dlp 获取元数据并下载 1080p 原视频 + 英文字幕到 .cache/y2d/downloads/<video_id>/
2. 解析 SRT/VTT 字幕并合并成自然分段（8~14 秒一段）
3. 生成 episodes/<ep>/dub_script.json 初始脚本（保留英文原文与时间戳，等待翻译润色后即可渲染）
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

Y2D_DIR = Path(__file__).resolve().parent
if str(Y2D_DIR) not in sys.path:
    sys.path.insert(0, str(Y2D_DIR))

from common.config import CONFIG_DIR, DOWNLOADS_DIR, SCRIPTS_DIR, get_voicestudio_config  # noqa: E402


def _yt_dlp_bin() -> str:
    for cand in (str(Path(sys.executable).with_name("yt-dlp")), "/opt/homebrew/bin/yt-dlp", "yt-dlp"):
        if cand == "yt-dlp" or Path(cand).exists():
            return cand
    return "yt-dlp"


def _js_runtime_args() -> list[str]:
    if shutil.which("deno"):
        return []
    for rt in ("node", "bun"):
        p = shutil.which(rt)
        if p:
            return ["--js-runtimes", f"{rt}:{p}"]
    return []


def _parse_ts(ts: str) -> float:
    ts = ts.strip().replace(",", ".")
    parts = ts.split(":")
    if len(parts) == 3:
        h, m, s = parts
        return int(h) * 3600 + int(m) * 60 + float(s)
    if len(parts) == 2:
        m, s = parts
        return int(m) * 60 + float(s)
    return float(parts[0])


def _clean_sub_text(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw)
    txt = html.unescape(txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def parse_subtitle_file(sub_path: Path) -> list[dict]:
    """解析 SRT 或 VTT 为去重后的 [{start, end, text}] 列表，并合并成 8~14 秒自然句段。"""
    text = sub_path.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()
    raw_cues: list[dict] = []
    time_re = re.compile(r"(\d{1,2}:?\d{2}:\d{2}[.,]\d{3})\s*-->\s*(\d{1,2}:?\d{2}:\d{2}[.,]\d{3})")

    i = 0
    while i < len(lines):
        m = time_re.search(lines[i])
        if m:
            st = _parse_ts(m.group(1))
            ed = _parse_ts(m.group(2))
            i += 1
            buf = []
            while i < len(lines) and lines[i].strip() != "":
                buf.append(lines[i])
                i += 1
            cleaned = _clean_sub_text(" ".join(buf))
            if cleaned and (not raw_cues or cleaned != raw_cues[-1]["text"]):
                # 去除 YouTube 自动字幕滚动重复前缀
                if raw_cues and cleaned.startswith(raw_cues[-1]["text"]):
                    cleaned = cleaned[len(raw_cues[-1]["text"]):].strip()
                if cleaned:
                    raw_cues.append({"start": round(st, 2), "end": round(ed, 2), "text": cleaned})
        else:
            i += 1

    # 合并短碎字幕为 8~14 秒的配音段
    merged: list[dict] = []
    for cue in raw_cues:
        if not merged:
            merged.append(dict(cue))
            continue
        prev = merged[-1]
        dur = cue["end"] - prev["start"]
        ends_sentence = prev["text"].endswith((".", "!", "?", "。", "！", "？"))
        if dur <= 13.5 and not (ends_sentence and (prev["end"] - prev["start"]) >= 7.0):
            prev["end"] = cue["end"]
            prev["text"] = f"{prev['text']} {cue['text']}".strip()
        else:
            merged.append(dict(cue))

    segments = []
    for idx, seg in enumerate(merged, start=1):
        segments.append({
            "id": idx,
            "start": seg["start"],
            "end": max(seg["end"], round(seg["start"] + 1.5, 2)),
            "text": seg["text"],
            "sub": seg["text"],
        })
    return segments


def import_youtube(url: str, ep_id: str, custom_title: str = "") -> Path:
    yt_dlp = _yt_dlp_bin()
    base_args = ["--no-playlist", *_js_runtime_args()]
    cookies_file = CONFIG_DIR / "cookies.txt"
    if cookies_file.is_file() and cookies_file.stat().st_size > 20:
        base_args.extend(["--cookies", str(cookies_file)])

    print(f"[1/4] 获取视频元数据: {url}", flush=True)
    meta_proc = subprocess.run(
        [yt_dlp, "--dump-single-json", *base_args, url],
        capture_output=True,
        text=True,
    )
    if meta_proc.returncode != 0:
        raise RuntimeError(f"yt-dlp 获取元数据失败:\n{meta_proc.stderr.strip()}")
    info = json.loads(meta_proc.stdout)
    vid_id = info.get("id") or ep_id
    orig_title = str(info.get("title") or ep_id).strip()
    author = str(info.get("uploader") or info.get("channel") or "Unknown").strip()
    webpage_url = str(info.get("webpage_url") or url).strip()
    duration = float(info.get("duration") or 0.0)

    dl_dir = DOWNLOADS_DIR / vid_id
    dl_dir.mkdir(parents=True, exist_ok=True)
    (dl_dir / "video.info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")

    video_mp4 = dl_dir / "video.mp4"
    if not video_mp4.is_file():
        print(f"[2/4] 下载 1080p 原视频与英文字幕 -> .cache/y2d/downloads/{vid_id}/", flush=True)
        dl_cmd = [
            yt_dlp,
            *base_args,
            "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
            "--merge-output-format", "mp4",
            "--write-sub", "--write-auto-sub",
            "--sub-lang", "en,en-US,en-orig",
            "--convert-subs", "srt",
            "-o", str(dl_dir / "video.%(ext)s"),
            url,
        ]
        subprocess.run(dl_cmd, check=True)
    else:
        print(f"[2/4] 复用已缓存视频: {video_mp4}", flush=True)

    # 查找英文字幕文件
    sub_candidates = (
        list(dl_dir.glob("video.en*.srt"))
        + list(dl_dir.glob("video.en*.vtt"))
        + list(dl_dir.glob("*.srt"))
        + list(dl_dir.glob("*.vtt"))
    )
    segments: list[dict] = []
    if sub_candidates:
        print(f"[3/4] 解析字幕分段: {sub_candidates[0].name}", flush=True)
        segments = parse_subtitle_file(sub_candidates[0])
    else:
        print("[3/4] 未检测到英文字幕，生成占位分段（后续可补跑 Whisper 或手动分段）", flush=True)
        segments = [{
            "id": 1,
            "start": 0.0,
            "end": round(min(12.0, duration or 12.0), 2),
            "text": "（请补充该段中文旁白配音文案）",
            "sub": "（请补充该段中文字幕）",
        }]

    vs_cfg = get_voicestudio_config()
    ep_dir = SCRIPTS_DIR / ep_id
    ep_dir.mkdir(parents=True, exist_ok=True)
    dub_path = ep_dir / "dub_script.json"
    if dub_path.exists():
        raise FileExistsError(f"剧集脚本已存在: {dub_path}")

    final_title = custom_title.strip() or f"[待翻译] {orig_title[:24]}"
    clean_short = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff ]+", " ", final_title)
    clean_short = re.sub(r"\s+", " ", clean_short).strip()[:16]
    if len(clean_short) < 6:
        clean_short = "海外高分科普复刻"

    cover_dir = dl_dir / "cover_candidates"
    main_art_rel = f"downloads/{vid_id}/cover_candidates/main_art.png"
    main_art_file = cover_dir / "main_art.png"
    if video_mp4.is_file() and not main_art_file.is_file():
        cover_dir.mkdir(parents=True, exist_ok=True)
        seek_sec = round(min(10.0, max(1.0, duration * 0.2)), 2) if duration > 0 else 5.0
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-loglevel",
                    "error",
                    "-ss",
                    str(seek_sec),
                    "-i",
                    str(video_mp4),
                    "-frames:v",
                    "1",
                    str(main_art_file),
                ],
                check=False,
            )
        except Exception:
            pass

    dub_data = {
        "episode_id": ep_id,
        "title": final_title,
        "raw_video": f"downloads/{vid_id}/video.mp4",
        "source_video": {
            "title": orig_title,
            "author": author,
            "url": webpage_url,
        },
        "tts": {
            "base_url": vs_cfg["base_url"],
            "model": vs_cfg["default_model"],
            "voice": vs_cfg["default_voice"],
        },
        "cold_open": {
            "text": final_title,
        },
        "outro": {
            "text": "你对这个现象怎么看？评论区聊聊，点赞转发给朋友！",
        },
        "segments": segments,
        "package": {
            "cover": {
                "main_art": main_art_rel,
                "line1": clean_short[:10] or "海外高分科普",
                "line2": "海外高分科普中文复刻",
                "pill": "硬核科普 · 颠覆认知真相",
            },
            "chapters": [],
            "publish": {
                "track": "science",
                "douyin_titles": [
                    {"style": "主标题", "text": final_title[:30]},
                ],
                "wechat_short_titles": [
                    {"style": "短标题", "text": clean_short},
                ],
                "highlights": [final_title],
                "hashtags": ["#硬核科普", "#冷知识", "#海外科普"],
                "douyin_desc": final_title,
                "wechat_desc": f"{final_title}\n\n👉 转发给身边的朋友一起涨知识！",
                "pin_comment": "你对这个实验有什么看法？评论区聊聊！",
            },
        },
    }
    dub_path.write_text(json.dumps(dub_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[4/4] 已生成海外复刻脚本 ({len(segments)} 段): {dub_path}", flush=True)
    return dub_path


def main() -> None:
    parser = argparse.ArgumentParser(description="从 YouTube 链接导入剧集到 leo-studio (y2d)")
    parser.add_argument("--url", required=True, help="YouTube 视频链接")
    parser.add_argument("--ep", required=True, help="剧集 slug，例如 sleep_myth_full_zh")
    parser.add_argument("--title", default="", help="可选中文标题")
    args = parser.parse_args()
    import_youtube(args.url, args.ep, args.title)


if __name__ == "__main__":
    main()
