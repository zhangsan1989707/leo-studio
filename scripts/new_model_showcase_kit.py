#!/opt/homebrew/bin/python3.13
"""
Reusable CLI Toolkit for New-Model 16:9 Beat-Synced Vibe Coding Showcase SOP.

Subcommands:
  parse-metas   Resolve landscape MP4 stream variants via fxtwitter from ego-lite X JSON
  download      4-worker HD stream-copy download + per-second visual richness scanner
  analyze-bgm   Detect exact BPM, energy curve, and millisecond-precise drop kick onsets
  synth-vo      Concurrent Edge-TTS (YunjianNeural) synthesis + polyphone fix + overlap check
"""
from __future__ import annotations

import argparse
import asyncio
import concurrent.futures
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
from scipy.signal import butter, filtfilt

POLYPHONE_FIXES = {
    "一行行": "一航航",
    "一行": "一航",
    "几行": "几航",
    "命令行": "命令航",
    "重跑": "崇跑",
    "重写": "崇写",
    "重渲": "崇渲",
}


def _parse_num(s: str) -> int:
    if not s:
        return 0
    m = re.search(r"([\d.,]+)\s*([万KkMm]?)", str(s))
    if not m:
        return 0
    val = float(m.group(1).replace(",", ""))
    u = m.group(2).lower()
    if u == "万":
        val *= 10_000
    elif u == "k":
        val *= 1_000
    elif u == "m":
        val *= 1_000_000
    return int(val)


def _fetch_fxtwitter(url: str) -> dict[str, Any] | None:
    m = re.search(r"x\.com/([^/]+)/status/(\d+)", url)
    if not m:
        return None
    u, tid = m.group(1), m.group(2)
    try:
        req = urllib.request.Request(
            f"https://api.fxtwitter.com/{u}/status/{tid}",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            d = json.loads(resp.read().decode())
        t = d.get("tweet", {})
        vids = (t.get("media") or {}).get("videos") or []
        author = (t.get("author") or {}).get("screen_name") or u
        text = (t.get("text") or "").replace("\n", " ")
        if not vids and t.get("quote"):
            q = t["quote"]
            vids = (q.get("media") or {}).get("videos") or []
            author = (q.get("author") or {}).get("screen_name") or author
            text = (q.get("text") or "").replace("\n", " ")
        if not vids:
            return None
        v = vids[0]
        w, h = int(v.get("width") or 0), int(v.get("height") or 0)
        variants = v.get("variants") or []
        mp4s = [
            vr for vr in variants
            if (vr.get("content_type") or "").startswith("video/mp4") and vr.get("url")
        ]
        # Choose fast HD sweet spot: >=1200px wide & <=3.5 Mbps (avoids X proxy timeouts)
        scored = []
        for vr in mp4s:
            rm = re.search(r"/(\d+)x(\d+)/", vr["url"])
            vw = int(rm.group(1)) if rm else 0
            br = int(vr.get("bitrate") or 0)
            scored.append((vw, br, vr["url"]))
        sweet = [s for s in scored if s[0] >= 1200 and s[1] <= 3_500_000]
        if sweet:
            sweet.sort(key=lambda x: (x[0], x[1]), reverse=True)
            fast_url = sweet[0][2]
        else:
            hd = [s for s in scored if s[0] >= 1200]
            if hd:
                hd.sort(key=lambda x: x[1])
                fast_url = hd[0][2]
            elif scored:
                scored.sort(key=lambda x: x[1], reverse=True)
                fast_url = scored[0][2]
            else:
                fast_url = v.get("url")
        return {
            "url": url,
            "author": author,
            "likes": int(t.get("likes") or 0),
            "views": int(t.get("views") or 0),
            "w": w,
            "h": h,
            "aspect": round(w / max(1, h), 2),
            "dur": round(float(v.get("duration") or 0), 1),
            "mp4": v.get("url"),
            "fast_hd_mp4": fast_url,
            "text": text[:160],
        }
    except Exception:
        return None


def cmd_parse_metas(args: argparse.Namespace) -> None:
    raw = json.loads(Path(args.input).read_text(encoding="utf-8"))
    ranked = sorted(
        raw,
        key=lambda d: (_parse_num(d.get("metrics", {}).get("like", "")), _parse_num(d.get("metrics", {}).get("views", ""))),
        reverse=True,
    )
    urls = list(dict.fromkeys([d["href"] for d in ranked[: args.top] if d.get("href")]))
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        metas = [m for m in ex.map(_fetch_fxtwitter, urls) if m and m["aspect"] >= args.min_aspect]
    metas.sort(key=lambda x: (x["likes"], x["views"]), reverse=True)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(metas, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(metas)} landscape video candidates -> {out}")
    for i, m in enumerate(metas):
        print(f"  {i:2d}. {m['w']:4d}x{m['h']:<4d} {m['dur']:5.1f}s L={m['likes']:6d} @{m['author']:16s} | {m['text'][:85]}")


def _scan_clip_visual_scores(path: Path) -> tuple[float, int, list[tuple[int, float]]]:
    out = subprocess.check_output(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(path)]
    )
    dur = float(json.loads(out)["format"]["duration"])
    raw = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(path), "-vf", "fps=1,scale=320:180", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    )
    n = len(raw) // (320 * 180 * 3)
    if n <= 0:
        return dur, 0, []
    frames = np.frombuffer(raw[: n * 320 * 180 * 3], dtype=np.uint8).reshape((n, 180, 320, 3))
    scores: list[tuple[int, float]] = []
    for i in range(n):
        f = frames[i].astype(np.float32)
        mean_luma, std_luma = float(f.mean()), float(f.std())
        gx = float(np.abs(np.diff(f, axis=1)).mean())
        gy = float(np.abs(np.diff(f, axis=0)).mean())
        motion = float(np.abs(f - frames[max(0, i - 1)].astype(np.float32)).mean()) if i > 0 else 0.0
        vis_ok = 1.0 if (18 <= mean_luma <= 235 and std_luma > 18) else 0.1
        scores.append((i, round(vis_ok * (gx + gy + 0.5 * std_luma + 0.6 * motion), 1)))
    best_s = max(scores[: max(1, len(scores) - 3)], key=lambda x: x[1])[0]
    return round(dur, 2), best_s, scores


def cmd_download(args: argparse.Namespace) -> None:
    picks = json.loads(Path(args.picks).read_text(encoding="utf-8"))
    raw_dir = Path(args.raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)

    # Remove corrupt/zero-byte leftovers
    for p in raw_dir.glob("*.mp4"):
        r = subprocess.run(["ffprobe", "-v", "quiet", "-show_format", str(p)], capture_output=True)
        if r.returncode != 0:
            p.unlink(missing_ok=True)

    def _dl(item: dict[str, Any]) -> dict[str, Any]:
        code = item["code"]
        out = raw_dir / f"{code}.mp4"
        if not (out.exists() and out.stat().st_size > 150_000):
            url = item.get("fast_hd_mp4") or item["mp4"]
            ss = float(item.get("ss", 2))
            dur = float(item.get("dur", 9))
            cmd = [
                "ffmpeg", "-y", "-loglevel", "error",
                "-ss", f"{ss:.2f}", "-i", url, "-t", f"{dur:.2f}",
                "-c", "copy", "-an", "-movflags", "+faststart", str(out),
            ]
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=160)
                if r.returncode != 0 or not out.exists() or out.stat().st_size < 80_000:
                    out.unlink(missing_ok=True)
                    print(f"FAIL {code}", flush=True)
                    return {**item, "ok": False}
            except subprocess.TimeoutExpired:
                out.unlink(missing_ok=True)
                print(f"TIMEOUT {code}", flush=True)
                return {**item, "ok": False}
        actual_dur, best_s, scores = _scan_clip_visual_scores(out)
        warn = " [LOW-VISUAL! RESLICE]" if (scores and max(s[1] for s in scores) < 20) else ""
        print(
            f"OK   {code:22s} {out.stat().st_size/1024/1024:5.2f}MB dur={actual_dur:5.2f}s best_ss={best_s}s{warn} | "
            + " ".join(f"{t}s:{sc:.0f}" for t, sc in scores[:9]),
            flush=True,
        )
        return {**item, "ok": True, "file": str(out), "actual_dur": actual_dur, "best_ss": best_s}

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for res in ex.map(_dl, picks):
            if res.get("ok"):
                results.append(res)
    (raw_dir / "manifest.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nDownloaded & scanned {len(results)}/{len(picks)} clips -> {raw_dir / 'manifest.json'}")


def cmd_analyze_bgm(args: argparse.Namespace) -> None:
    src = Path(args.audio).resolve()
    wav = src.with_suffix(".wav")
    if src.suffix.lower() != ".wav":
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", "22050", str(wav)], check=True)
    y, sr = sf.read(str(wav))
    if y.ndim > 1:
        y = y.mean(axis=1)
    dur = len(y) / sr
    b, a = butter(4, 150.0 / (sr / 2.0), btype="low")
    y_low = filtfilt(b, a, y)

    print(f"Track: {src.name} | Duration: {dur:.2f}s | sr={sr}")
    print("\n--- 2s ENERGY PROFILE (look for low-bass build -> sudden bass jump drops) ---")
    prev_low = 0.0
    drops: list[float] = []
    for t in range(0, int(dur), 2):
        s0, s1 = int(t * sr), min(len(y), int((t + 2) * sr))
        rms = float(np.sqrt(np.mean(y[s0:s1] ** 2)))
        low = float(np.sqrt(np.mean(y_low[s0:s1] ** 2)))
        flag = ""
        if low - prev_low > 0.14 and low > 0.20:
            flag = "  <-- DROP!"
            drops.append(float(t))
        print(f"{t:3d}s | RMS={rms:.3f} {'#'*int(rms*50):<24s} | BASS={low:.3f} {'*'*int(low*60)}{flag}")
        prev_low = low

    print("\n--- MILLISECOND-EXACT DROP KICK ONSETS ---")
    win = int(0.02 * sr)
    for dt in drops:
        s0, s1 = max(0, int((dt - 0.6) * sr)), min(len(y_low), int((dt + 0.6) * sr))
        env = np.convolve(np.abs(y_low[s0:s1]) ** 2, np.ones(win) / win, mode="same")
        peak_t = (s0 + int(np.argmax(np.diff(env, prepend=env[0])))) / sr
        print(f"  Around {dt:5.1f}s -> exact kick onset = {peak_t:8.4f}s")


def _fix_polyphones(text: str) -> str:
    for src in sorted(POLYPHONE_FIXES.keys(), key=len, reverse=True):
        text = text.replace(src, POLYPHONE_FIXES[src])
    return text


def cmd_synth_vo(args: argparse.Namespace) -> None:
    import edge_tts

    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    voice = spec.get("voice", "zh-CN-YunjianNeural")
    cues = spec["cues"]
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    async def _one(c: dict[str, Any]) -> tuple[str, float]:
        cid = c["id"]
        mp3 = out_dir / f"{cid}.mp3"
        wav = out_dir / f"{cid}.wav"
        rate = c.get("rate", "+18%")
        tts_text = _fix_polyphones(c.get("tts") or c["subtitle"])
        comm = edge_tts.Communicate(tts_text, voice=voice, rate=rate, pitch="+0Hz")
        await comm.save(str(mp3))
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3),
                "-af", "silenceremove=start_periods=1:start_silence=0.02:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_silence=0.02:start_threshold=-42dB,areverse",
                "-ar", "44100", "-ac", "2", str(wav),
            ],
            check=True,
        )
        dur = float(
            subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(wav)]
            ).decode().strip()
        )
        return cid, dur

    async def _run() -> None:
        results = await asyncio.gather(*[_one(c) for c in cues])
        dur_map = dict(results)
        out_meta = []
        prev_end = 0.0
        all_ok = True
        for c in cues:
            cid = c["id"]
            t0 = float(c["start"])
            max_d = float(c.get("maxDur", 99.0))
            d = dur_map[cid]
            gap = t0 - prev_end
            status = "OVERLAP!" if (prev_end > 0 and gap < 0.12) else ("OK" if d <= max_d else f"OVER(+{d - max_d:.2f}s)")
            if status != "OK":
                all_ok = False
            print(f"{cid} {t0:5.2f}s->{t0 + d:5.2f}s (dur={d:4.2f}s gap={gap:+.2f}s) [{status:12s}] | {c['subtitle']}")
            prev_end = t0 + d
            out_meta.append({
                "id": cid,
                "start": t0,
                "dur": round(d, 3),
                "end": round(t0 + d, 3),
                "subtitle": c["subtitle"],
                "wav": str(out_dir / f"{cid}.wav"),
            })
        out_json = out_dir / "vo_cues.json"
        out_json.write_text(json.dumps(out_meta, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nSaved {out_json} | ZERO_OVERLAP_AND_FIT = {all_ok}")
        if not all_ok:
            sys.exit(2)

    asyncio.run(_run())


def main() -> None:
    p = argparse.ArgumentParser(description="New-Model 16:9 Beat-Synced Vibe Coding Showcase Toolkit")
    sub = p.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("parse-metas", help="Resolve landscape MP4 URLs from ego-lite X JSON")
    p1.add_argument("input", help="Path to ego-lite scraped JSON")
    p1.add_argument("--out", required=True, help="Output metas JSON path")
    p1.add_argument("--top", type=int, default=45, help="Top N tweets by engagement to resolve")
    p1.add_argument("--min-aspect", type=float, default=1.35, help="Min landscape width/height ratio")
    p1.set_defaults(func=cmd_parse_metas)

    p2 = sub.add_parser("download", help="4-worker HD stream-copy download + visual richness scan")
    p2.add_argument("picks", help="JSON list of selected clips [{code, fast_hd_mp4, ss, dur, ...}]")
    p2.add_argument("--raw-dir", required=True, help="Output raw clips directory")
    p2.add_argument("--workers", type=int, default=4, help="Concurrent downloads (keep <=4 for X CDN)")
    p2.set_defaults(func=cmd_download)

    p3 = sub.add_parser("analyze-bgm", help="Detect energy profile and millisecond-exact drop kick onsets")
    p3.add_argument("audio", help="Path to MP3 or WAV track")
    p3.set_defaults(func=cmd_analyze_bgm)

    p4 = sub.add_parser("synth-vo", help="Synthesize Edge-TTS voiceover cues and verify zero overlap")
    p4.add_argument("spec", help="Voiceover spec JSON ({voice, cues:[...]})")
    p4.add_argument("--out-dir", required=True, help="Output directory for WAVs and vo_cues.json")
    p4.set_defaults(func=cmd_synth_vo)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
