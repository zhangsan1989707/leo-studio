#!/opt/homebrew/bin/python3.13
"""
Fetches 12 curated viral Douyin/WeChat Channels royalty-free BGM tracks from Incompetech (Kevin MacLeod, CC-BY 4.0)
directly into public/bgm/, consolidates existing local piano/dark tracks, verifies all with ffprobe,
updates public/bgm/catalog.json, and writes public/bgm/LICENSE_CREDITS.md.
Never overwrites existing files.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List

ROOT = Path("/Users/USER/project/kepu-video")
BGM_DIR = ROOT / "public" / "bgm"
CATALOG_PATH = BGM_DIR / "catalog.json"
FFPROBE = "/opt/homebrew/bin/ffprobe"

BASE_MP3_URL = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/"
PIECES_JSON_URL = "https://incompetech.com/music/royalty-free/pieces.json"

# 12 iconic viral tracks covering all 4 Douyin / WeChat Channels content tracks
CURATED_INCOMPETECH: List[Dict] = [
    {
        "id": "hot_psych_touching_piano",
        "title": "Touching Moments Two - Higher",
        "filename": "Touching Moments Two - Higher.mp3",
        "label": "热门治愈钢琴弦乐 · 人性心理 (78 BPM)",
        "bpm": 78,
        "best_for": "视频号人性心理、人生感悟、情感治愈、30岁共鸣（热门情感向）",
    },
    {
        "id": "hot_psych_heartbreaking",
        "title": "Heartbreaking",
        "filename": "Heartbreaking.mp3",
        "label": "热门走心独白钢琴 · 情绪共鸣 (72 BPM)",
        "bpm": 72,
        "best_for": "视频号深夜独白、遗憾与成长、走心故事、高转发情绪短片",
    },
    {
        "id": "hot_psych_fluidscape",
        "title": "Fluidscape",
        "filename": "Fluidscape.mp3",
        "label": "热门空灵冥想氛围 · 深度思考 (70 BPM)",
        "bpm": 70,
        "best_for": "认知觉醒、时间哲学、冥想解压、不抢口播的轻柔铺底",
    },
    {
        "id": "hot_psych_study_relax",
        "title": "Study and Relax",
        "filename": "Study and Relax.mp3",
        "label": "热门温暖轻治愈 Lo-fi · 日常陪伴 (84 BPM)",
        "bpm": 84,
        "best_for": "心理科普、习惯养成、费曼学习法、富兰克林自律清单",
    },
    {
        "id": "hot_sci_sneaky_snitch",
        "title": "Sneaky Snitch",
        "filename": "Sneaky Snitch.mp3",
        "label": "全网爆款悬疑揭秘 · Sneaky Snitch (120 BPM)",
        "bpm": 120,
        "best_for": "抖音/视频号最火科普揭秘、拆穿套路、避坑指南、反常识真相",
    },
    {
        "id": "hot_sci_investigations",
        "title": "Investigations",
        "filename": "Investigations.mp3",
        "label": "热门侦探科普揭秘 · Investigations (94 BPM)",
        "bpm": 94,
        "best_for": "好奇科普、冷知识探秘、生活陷阱排查（如千兆宽带/扫码点餐）",
    },
    {
        "id": "hot_sci_scheming_weasel",
        "title": "Scheming Weasel (faster version)",
        "filename": "Scheming Weasel (faster version).mp3",
        "label": "热门反套路轻快节奏 · Scheming Weasel (132 BPM)",
        "bpm": 132,
        "best_for": "吐槽商家套路、快节奏辟谣、反转科普",
    },
    {
        "id": "hot_sci_cipher_tech",
        "title": "Cipher",
        "filename": "Cipher.mp3",
        "label": "热门科技洗脑节奏 · Cipher (150 BPM)",
        "bpm": 150,
        "best_for": "AI前沿技术、硬核科普、工具演示、抖音高完播卡点",
    },
    {
        "id": "hot_tool_monkeys_fun",
        "title": "Monkeys Spinning Monkeys",
        "filename": "Monkeys Spinning Monkeys.mp3",
        "label": "抖音百万级轻松神曲 · Monkeys Spinning (136 BPM)",
        "bpm": 136,
        "best_for": "AI工具趣味测评、轻松吐槽、反差搞笑开场",
    },
    {
        "id": "hot_tool_lobby_chill",
        "title": "Lobby Time",
        "filename": "Lobby Time.mp3",
        "label": "热门高级轻爵士 · 工具演示不抢人声 (104 BPM)",
        "bpm": 104,
        "best_for": "AI效率工具实测、软件对比、桌面录屏解说、专业质感",
    },
    {
        "id": "hot_news_impact_moderato",
        "title": "Impact Moderato",
        "filename": "Impact Moderato.mp3",
        "label": "热门震撼大事件 · Impact Moderato (90 BPM)",
        "bpm": 90,
        "best_for": "科技突发大事件、重大突破、史诗级行业震动",
    },
    {
        "id": "hot_news_volatile_tension",
        "title": "Volatile Reaction",
        "filename": "Volatile Reaction.mp3",
        "label": "热门紧迫悬疑预警 · Volatile Reaction (116 BPM)",
        "bpm": 116,
        "best_for": "健康预警、暗黑认知、危机提醒、突发快讯红黑警报风",
    },
]

LOCAL_EXTRA_TRACKS: List[Dict] = [
    {
        "id": "dark_choir_808",
        "src": BGM_DIR / "dark_choir_808.mp3",
        "label": "暗黑圣咏重低音 808 (92 BPM)",
        "bpm": 92,
        "best_for": "暗黑认知短片、人性博弈、无口播纯视觉压迫感爆款",
    },
    {
        "id": "tension_drop_15s",
        "src": BGM_DIR / "tension_drop_15s.mp3",
        "label": "15秒蓄力白闪反转重低音 (94 BPM)",
        "bpm": 94,
        "best_for": "暗黑认知反转剧（0–14.5s蓄力 → 15.0s炸裂Drop）",
    },
    {
        "id": "epic_curve_soar",
        "src": BGM_DIR / "epic_curve_soar.mp3",
        "label": "史诗曲线情绪攀升 (88 BPM)",
        "bpm": 88,
        "best_for": "自我认知曲线、成长顿悟、治愈反转长弧线短片",
    },
    {
        "id": "healing_piano_4000w",
        "src": ROOT / "episodes" / "life-4000-weeks" / "bgm_healing_piano.mp3",
        "label": "原创治愈钢琴 · 四千周同款 (74 BPM)",
        "bpm": 74,
        "best_for": "视频号人性心理、时间可视化、暗夜暖金视觉散文",
    },
    {
        "id": "lighthouse_piano",
        "src": ROOT / "episodes" / "lighthouse-dark-interval" / "bgm_lighthouse_piano.mp3",
        "label": "原创深夜灯塔钢琴 · 孤独治愈 (72 BPM)",
        "bpm": 72,
        "best_for": "视觉散文、深夜哲思、治愈独白",
    },
    {
        "id": "obsidian_ambient_30yo",
        "src": ROOT / "episodes" / "life-weeks-original" / "bgm_original_obsidian.mp3",
        "label": "原创黑曜石温暖弦乐和声 (76 BPM)",
        "bpm": 76,
        "best_for": "30岁人生账本、理性克制型心理/认知深度视频",
    },
]


def probe_mp3(path: Path) -> float | None:
    try:
        out = subprocess.check_output(
            [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            stderr=subprocess.DEVNULL,
        ).decode().strip()
        dur = float(out)
        return dur if dur > 5.0 else None
    except Exception:
        return None


def download_file(url: str, dest: Path) -> bool:
    try:
        res = subprocess.run(
            ["curl", "-fsSL", "--connect-timeout", "10", "--max-time", "25", "-A", "Mozilla/5.0", "-o", str(dest), url],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=30,
        )
        if res.returncode != 0 or not dest.exists() or dest.stat().st_size < 50_000:
            dest.unlink(missing_ok=True)
            return False
        return True
    except Exception as exc:
        dest.unlink(missing_ok=True)
        print(f"  [ERR] {url}: {exc}")
        return False


def main() -> None:
    BGM_DIR.mkdir(parents=True, exist_ok=True)
    existing_catalog: List[Dict] = json.loads(CATALOG_PATH.read_text(encoding="utf-8")) if CATALOG_PATH.exists() else []
    by_id = {item["id"]: item for item in existing_catalog}

    # Optional: load official pieces.json to confirm exact filenames
    filename_map = {}
    try:
        req = urllib.request.Request(PIECES_JSON_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            pieces = json.loads(resp.read().decode("utf-8"))
        for p in pieces:
            if p.get("title") and p.get("filename"):
                filename_map[p["title"].lower()] = p["filename"]
        print(f"[index] Loaded {len(filename_map)} tracks from incompetech pieces.json", flush=True)
    except Exception as exc:
        print(f"[index] pieces.json skipped ({exc}), using curated filenames", flush=True)

    downloaded = []
    failed = []
    credits = [
        "# BGM 版权与署名说明（`public/bgm/`）",
        "",
        "以下 `hot_*.mp3` 曲目来自 Kevin MacLeod (incompetech.com)，采用 **Creative Commons: By Attribution 4.0 (CC-BY 4.0)** 协议，可免费合法用于抖音与微信视频号商用/原创内容；如需规范署名，可在视频简介或片尾附注对应行：",
        "",
    ]

    for item in CURATED_INCOMPETECH:
        tid = item["id"]
        dest = BGM_DIR / f"{tid}.mp3"
        fname = filename_map.get(item["title"].lower(), item["filename"])
        url = BASE_MP3_URL + urllib.parse.quote(fname)

        if dest.exists() and (dur := probe_mp3(dest)) is not None:
            print(f"  [SKIP] {dest.name} already exists ({dur:.1f}s)", flush=True)
        else:
            print(f"  [GET]  {tid}.mp3 <- {fname} ...", flush=True)
            ok = download_file(url, dest)
            dur = probe_mp3(dest) if ok else None
            if not ok or dur is None:
                dest.unlink(missing_ok=True)
                failed.append((tid, fname))
                continue
            print(f"         OK ({dur:.1f}s, {dest.stat().st_size // 1024} KB)", flush=True)

        downloaded.append((tid, item["title"], dur))
        by_id[tid] = {
            "id": tid,
            "file": f"bgm/{tid}.mp3",
            "label": item["label"],
            "bpm": item["bpm"],
            "best_for": item["best_for"],
            "license": "CC-BY 4.0 (Kevin MacLeod / incompetech.com)",
        }
        credits.append(
            f'- `{tid}.mp3` — "{item["title"]}" Kevin MacLeod (incompetech.com) Licensed under Creative Commons: By Attribution 4.0 License http://creativecommons.org/licenses/by/4.0/'
        )

    # Consolidate local extra tracks into public/bgm/ & catalog.json
    local_added = 0
    for loc in LOCAL_EXTRA_TRACKS:
        tid = loc["id"]
        src = loc["src"]
        dest = BGM_DIR / f"{tid}.mp3"
        if src.exists():
            if not dest.exists():
                shutil.copy2(src, dest)
            if probe_mp3(dest) is not None:
                by_id[tid] = {
                    "id": tid,
                    "file": f"bgm/{tid}.mp3",
                    "label": loc["label"],
                    "bpm": loc["bpm"],
                    "best_for": loc["best_for"],
                    "license": "100% 原创本地合成（免版权）",
                }
                local_added += 1

    # Save updated catalog.json & LICENSE_CREDITS.md
    new_catalog = list(by_id.values())
    CATALOG_PATH.write_text(json.dumps(new_catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    (BGM_DIR / "LICENSE_CREDITS.md").write_text("\n".join(credits) + "\n", encoding="utf-8")

    print(f"\n[SUMMARY] downloaded={len(downloaded)}/{len(CURATED_INCOMPETECH)}, local_registered={local_added}, failed={len(failed)}, total_catalog={len(new_catalog)}")
    if failed:
        print("Failed:", failed)


if __name__ == "__main__":
    main()
