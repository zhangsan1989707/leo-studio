#!/opt/homebrew/bin/python3.13
"""
Commercial-grade 1080x1920 30fps kinetic video renderer for leo-studio:
- Real moving B-roll video backgrounds (switching clips every ~4s so zero static dead air)
- Smooth ease-out spring entrance animations for titles, glassmorphic stat cards & callouts
- Exact word-by-word karaoke highlighted subtitles driven by timeline.json word timestamps
- Real SFX cue mixing (whoosh / hit / pop / ding) synced to spoken words + micro-punch on hit cues
- Cinematic flash-cut scene transitions + FFmpeg sidechain-ducked BGM & -16 LUFS mastering
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "public"
OUT = ROOT / "out"
sys.path.insert(0, str(ROOT / "scripts"))
from core.tts import mix_bgm_and_master
from core.publish_info import write_douyin_publish_info

HEAD_FONT = ROOT / "scripts/cover/fonts/YouSheBiaoTiHei.ttf"
BODY_FONT = ROOT / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf"
HIRAGINO = "/System/Library/Fonts/Hiragino Sans GB.ttc"

W, H, FPS = 1080, 1920, 30
_FONT_CACHE: dict[tuple[int, str], ImageFont.FreeTypeFont] = {}
EMOJI_RE = re.compile(r"[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f]")


def clean_txt(s: str) -> str:
    return EMOJI_RE.sub("", str(s or "")).strip()


def F(size: int, style: str = "body") -> ImageFont.FreeTypeFont:
    key = (size, style)
    if key not in _FONT_CACHE:
        if style == "head" and HEAD_FONT.is_file():
            _FONT_CACHE[key] = ImageFont.truetype(str(HEAD_FONT), size)
        elif style == "body" and BODY_FONT.is_file():
            _FONT_CACHE[key] = ImageFont.truetype(str(BODY_FONT), size)
        else:
            _FONT_CACHE[key] = ImageFont.truetype(HIRAGINO, size, index=2)
    return _FONT_CACHE[key]


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def wrap_cn(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    """中英混排智能折行：英文单词、数字及仓库路径（如 Gathin23/cleanyourtv）作为整体不从中间劈断。"""
    tokens = re.findall(r"[A-Za-z0-9_./:-]+|\s+|.", text)
    lines: list[str] = []
    cur = ""
    for tok in tokens:
        if tok.isspace() and not cur:
            continue
        cand = cur + tok
        if draw.textbbox((0, 0), cand, font=font)[2] <= max_w:
            cur = cand
            continue
        if cur.strip():
            lines.append(cur.rstrip())
            cur = ""
        tok_clean = tok.lstrip()
        if not tok_clean:
            continue
        if draw.textbbox((0, 0), tok_clean, font=font)[2] <= max_w:
            cur = tok_clean
            continue
        # 单个超长英文/路径 token：优先在 / 或 - 处拆分，极端情况才退回逐字符
        parts = re.split(r"(?<=[/-])", tok_clean)
        for part in parts:
            if not part:
                continue
            if draw.textbbox((0, 0), cur + part, font=font)[2] <= max_w:
                cur += part
            elif draw.textbbox((0, 0), part, font=font)[2] <= max_w:
                if cur.strip():
                    lines.append(cur.rstrip())
                cur = part
            else:
                for ch in part:
                    if draw.textbbox((0, 0), cur + ch, font=font)[2] <= max_w:
                        cur += ch
                    else:
                        if cur.strip():
                            lines.append(cur.rstrip())
                        cur = ch
    if cur.strip():
        lines.append(cur.rstrip())
    return lines


def load_card_img(rel_path: str, tw: int, th: int) -> Image.Image:
    p = PUBLIC / rel_path
    if not p.is_file():
        alt = ROOT / rel_path
        if alt.is_file():
            p = alt
        else:
            print(f"  ⚠️ [COMMERCIAL] 找不到图片素材: {rel_path}（public/ 与项目根目录均不存在）", flush=True)
            return Image.new("RGB", (tw, th), (24, 32, 48))
    im = Image.open(p).convert("RGB")
    sc = max(tw / im.width, th / im.height)
    im = im.resize((max(tw, int(im.width * sc)), max(th, int(im.height * sc))), Image.Resampling.LANCZOS)
    x0 = (im.width - tw) // 2
    y0 = (im.height - th) // 2
    return im.crop((x0, y0, x0 + tw, y0 + th))


class VideoClipReader:
    """Streams decoded 1080x1920 RGB24 frames from a real MP4 B-roll clip, looping seamlessly."""
    def __init__(self, path: Path):
        self.path = path
        self.proc: subprocess.Popen | None = None
        self.frame_bytes = W * H * 3
        self._start()

    def _start(self):
        self.close()
        cmd = [
            "ffmpeg", "-stream_loop", "-1", "-i", str(self.path),
            "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def read_frame(self) -> Image.Image:
        assert self.proc is not None and self.proc.stdout is not None
        raw = self.proc.stdout.read(self.frame_bytes)
        if len(raw) < self.frame_bytes:
            self._start()
            raw = self.proc.stdout.read(self.frame_bytes)
        if len(raw) < self.frame_bytes:
            return Image.new("RGB", (W, H), (14, 18, 28))
        return Image.frombytes("RGB", (W, H), raw)

    def close(self):
        if self.proc is not None:
            try:
                self.proc.kill()
                self.proc.wait(timeout=2)
            except Exception:
                pass
            self.proc = None


def _visual_len(s: str) -> float:
    """估算字幕视觉字数：中文/全角记 1.0，ASCII 字母数字记 0.55，避免英文词被误判超长。"""
    return sum(0.55 if ord(ch) < 128 else 1.0 for ch in s)


def _detect_punct_breaks(narration: str, words: list[dict]) -> set[int]:
    """将词级时间戳与原口播文本对齐，找出每个标点前的词索引，防止跨标点硬切导致丢字/反义。"""
    breaks: set[int] = set()
    if not narration or not words:
        return breaks
    puncts = set("，。！？；：、…,.!?;:")
    pos = 0
    n_len = len(narration)
    for idx, w in enumerate(words):
        wt = str(w.get("text") or "").strip()
        if not wt:
            continue
        found = narration.find(wt, pos)
        if found == -1:
            found = narration.lower().find(wt.lower(), pos)
        if found != -1:
            pos = found + len(wt)
            look = pos
            while look < n_len and narration[look].isspace():
                look += 1
            if look < n_len and narration[look] in puncts:
                breaks.add(idx)
    return breaks


def build_karaoke_chunks(scene: dict) -> list[dict]:
    """按标点边界与视觉宽度切分字幕，杜绝跨顿号/逗号截断（如把「零推荐瀑布流」切成「零｜推荐瀑布流」）。"""
    words = scene.get("words") or []
    if not words:
        return [{
            "start": 0.0,
            "end": float(scene["durationInSeconds"]),
            "words": [{"text": clean_txt(scene.get("narration", ""))[:14], "start": 0.0, "end": float(scene["durationInSeconds"])}],
        }]
    narration = str(scene.get("narration") or "")
    punct_breaks = _detect_punct_breaks(narration, words)
    chunks: list[dict] = []
    cur_words: list[dict] = []
    cur_len = 0.0
    for idx, w in enumerate(words):
        wt = str(w["text"])
        ws = w["startMs"] / 1000.0
        we = w["endMs"] / 1000.0
        wlen = _visual_len(wt)
        gap = (ws - cur_words[-1]["end"]) if cur_words else 0.0
        if cur_words and (cur_len + wlen > 12.5 or gap > 0.30):
            chunks.append({"start": cur_words[0]["start"], "end": cur_words[-1]["end"] + 0.16, "words": cur_words})
            cur_words = [{"text": wt, "start": ws, "end": we}]
            cur_len = wlen
        else:
            cur_words.append({"text": wt, "start": ws, "end": we})
            cur_len += wlen
        # 命中原句标点且当前行已有足够语义长度（>=4 字）时立即换行，绝不把下一短语首字粘到上一行末尾
        if idx in punct_breaks and cur_len >= 4.0:
            chunks.append({"start": cur_words[0]["start"], "end": cur_words[-1]["end"] + 0.16, "words": cur_words})
            cur_words = []
            cur_len = 0.0
    if cur_words:
        chunks.append({
            "start": cur_words[0]["start"],
            "end": max(cur_words[-1]["end"] + 0.25, float(scene["durationInSeconds"])),
            "words": cur_words,
        })
    elif chunks:
        chunks[-1]["end"] = max(chunks[-1]["end"], float(scene["durationInSeconds"]))
    return chunks


def find_cue_times_ms(scene: dict) -> list[tuple[int, str, float, bool]]:
    """Resolve sfxCues 'at' phrases to exact millisecond offsets within the scene."""
    vis = scene.get("visual") or {}
    cues = vis.get("sfxCues") or []
    words = scene.get("words") or []
    if not cues or not words:
        return []
    # Build concatenated word stream with startMs mapping
    full = ""
    char_ms: list[int] = []
    for w in words:
        wt = str(w["text"])
        ms = int(w["startMs"])
        for ch in wt:
            full += ch
            char_ms.append(ms)
    resolved = []
    for c in cues:
        kind = str(c.get("kind") or c.get("sfx") or "pop")
        at = str(c.get("at") or "")
        vol = float(c.get("volume", 0.5))
        shake = bool(c.get("shake", kind == "hit"))
        idx = full.find(at) if at else 0
        if idx < 0 and len(at) >= 2:
            idx = full.find(at[:2])
        ms = char_ms[idx] if 0 <= idx < len(char_ms) else 200
        resolved.append((ms, kind, vol, shake))
    return resolved


def build_vignette_mask() -> Image.Image:
    """Reusable subtle top/bottom dark vignette so moving B-roll stays rich while text pops."""
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for y in range(0, 520):
        a = int(205 * (1.0 - y / 520) ** 1.15)
        d.line([(0, y), (W, y)], fill=(6, 8, 14, a))
    for y in range(1140, H):
        a = int(235 * ((y - 1140) / (H - 1140)) ** 0.92)
        d.line([(0, y), (W, y)], fill=(6, 8, 14, a))
    return ov


def build_scene_card_layer(scene: dict, ep: dict) -> Image.Image:
    """Pre-render the translucent commercial HUD / glassmorphic content card for this scene."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    vis = scene.get("visual") or {}
    stype = scene.get("type", "media")
    kicker = clean_txt(vis.get("kicker") or ep.get("shortTitle") or "")

    # Top sleek broadcast kicker bar (y=124)
    if kicker:
        fk = F(30, "body")
        bb = d.textbbox((0, 0), kicker, font=fk)
        kw = min(W - 100, (bb[2] - bb[0]) + 54)
        x0 = (W - kw) // 2
        d.rounded_rectangle([x0, 124, x0 + kw, 184], radius=30, fill=(205, 18, 46, 228), outline=(250, 204, 21, 245), width=3)
        d.text((W // 2, 138), kicker, font=fk, fill=(255, 255, 255, 255), anchor="ma")

    if stype == "video":
        # Open full-bleed B-roll window in the middle! Keep title punchy at top (y=230) & badge low-mid (y=1240)
        lines_cfg = vis.get("lines") or []
        yc = 232
        for idx, lc in enumerate(lines_cfg[:2]):
            txt = clean_txt(lc.get("text") or "")
            col = (250, 204, 21, 255) if lc.get("tone") == "yellow" else (255, 255, 255, 255)
            fn = F(76 if idx == 0 else 68, "head")
            for wl in wrap_cn(d, txt, fn, W - 100)[:2]:
                d.text((W // 2 + 4, yc + 6), wl, font=fn, fill=(0, 0, 0, 210), anchor="ma", stroke_width=8, stroke_fill=(0, 0, 0, 255))
                d.text((W // 2, yc), wl, font=fn, fill=col, anchor="ma", stroke_width=8, stroke_fill=(0, 0, 0, 255))
                yc += 88
        badge = clean_txt((vis.get("video") or {}).get("badge") or "")
        if badge:
            fb = F(26, "sans")
            bb = d.textbbox((0, 0), badge, font=fb)
            bw = min(W - 110, (bb[2] - bb[0]) + 48)
            bx = (W - bw) // 2
            d.rounded_rectangle([bx, 1242, bx + bw, 1296], radius=27, fill=(10, 14, 24, 205), outline=(250, 204, 21, 215), width=2)
            d.text((W // 2, 1255), badge, font=fb, fill=(254, 240, 138, 255), anchor="ma")

    elif stype == "media":
        # Sleek lower-third / floating PiP card so live B-roll video shines in background!
        title = clean_txt(vis.get("title") or "")
        if title:
            ft = F(58, "head")
            yc = 224
            for wl in wrap_cn(d, title, ft, W - 96)[:2]:
                d.text((W // 2 + 3, yc + 5), wl, font=ft, fill=(0, 0, 0, 210), anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0, 255))
                d.text((W // 2, yc), wl, font=ft, fill=(250, 204, 21, 255), anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0, 255))
                yc += 72
        med = vis.get("media") or {}
        if med.get("src"):
            # Floating glass-framed PiP evidence window (leaving generous moving B-roll around it)
            card = load_card_img(med["src"], 840, 460).convert("RGBA")
            mk = Image.new("L", (840, 460), 0)
            ImageDraw.Draw(mk).rounded_rectangle([0, 0, 840, 460], radius=26, fill=255)
            card.putalpha(mk)
            d.rounded_rectangle([114, 434, 966, 906], radius=30, fill=(12, 16, 26, 200), outline=(250, 204, 21, 235), width=4)
            layer.paste(card, (120, 440), card)
        cap = clean_txt(med.get("caption") or "")
        exp = clean_txt((vis.get("explain") or {}).get("text") or "")
        if cap or exp:
            d.rounded_rectangle([76, 956, 1004, 1188], radius=22, fill=(10, 15, 28, 198), outline=(250, 204, 21, 180), width=2)
            d.rounded_rectangle([96, 980, 106, 1164], radius=5, fill=(250, 204, 21, 255))
            yc = 980
            if cap:
                for wl in wrap_cn(d, cap, F(30, "body"), 850)[:2]:
                    d.text((126, yc), wl, font=F(30, "body"), fill=(255, 255, 255, 255))
                    yc += 42
            if exp:
                yc += 8
                for wl in wrap_cn(d, "要点：" + exp, F(27, "sans"), 850)[:2]:
                    d.text((126, yc), wl, font=F(27, "sans"), fill=(254, 240, 138, 255))
                    yc += 38

    elif stype == "collage":
        col = vis.get("collage") or {}
        hl = clean_txt(col.get("headline") or "")
        if hl:
            ft = F(56, "head")
            yc = 224
            for wl in wrap_cn(d, hl, ft, W - 96)[:2]:
                d.text((W // 2 + 3, yc + 5), wl, font=ft, fill=(0, 0, 0, 210), anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0, 255))
                d.text((W // 2, yc), wl, font=ft, fill=(255, 255, 255, 255), anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0, 255))
                yc += 68
        items = col.get("items") or []
        for idx, it in enumerate(items[:2]):
            y0 = 420 + idx * 330
            d.rounded_rectangle([68, y0, 1012, y0 + 295], radius=24, fill=(12, 18, 32, 205), outline=(250, 204, 21, 215), width=3)
            has_img = bool(it.get("src"))
            if has_img:
                thumb = load_card_img(it["src"], 265, 240).convert("RGBA")
                mk = Image.new("L", (265, 240), 0)
                ImageDraw.Draw(mk).rounded_rectangle([0, 0, 265, 240], radius=18, fill=255)
                thumb.putalpha(mk)
                layer.paste(thumb, (92, y0 + 28), thumb)
            tx = 382 if has_img else 100
            tw_max = 590 if has_img else 872
            d.rounded_rectangle([tx, y0 + 28, tx + 343, y0 + 76], radius=12, fill=(220, 38, 38, 235))
            d.text((tx + 18, y0 + 38), clean_txt(it.get("tag") or "")[:16], font=F(25, "body"), fill=(255, 255, 255, 255))
            d.text((984, y0 + 28), clean_txt(it.get("stat") or ""), font=F(46, "head"), fill=(250, 204, 21, 255), anchor="ra")
            yt = y0 + 106
            for wl in wrap_cn(d, clean_txt(it.get("title") or ""), F(31, "sans"), tw_max)[:3]:
                d.text((tx + 2, yt), wl, font=F(31, "sans"), fill=(241, 245, 249, 255))
                yt += 44
        summ = clean_txt((col.get("summary") or {}).get("text") or "")
        if summ:
            d.rounded_rectangle([68, 1110, 1012, 1200], radius=18, fill=(205, 18, 46, 220), outline=(254, 240, 138, 235), width=3)
            d.text((W // 2, 1136), summ[:28], font=F(30, "body"), fill=(254, 240, 138, 255), anchor="ma")

    elif stype == "outro":
        d.text((W // 2, 232), "核心要点一屏记住", font=F(68, "head"), fill=(250, 204, 21, 255), anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0, 255))
        cl = vis.get("checklist") or []
        for idx, item in enumerate(cl[:3]):
            y0 = 355 + idx * 180
            d.rounded_rectangle([72, y0, 1008, y0 + 150], radius=22, fill=(12, 18, 32, 210), outline=(250, 204, 21, 205), width=3)
            d.ellipse([98, y0 + 42, 162, y0 + 106], fill=(250, 204, 21, 255))
            d.text((130, y0 + 52), str(idx + 1), font=F(36, "body"), fill=(15, 23, 42, 255), anchor="ma")
            yt = y0 + 34
            for wl in wrap_cn(d, clean_txt(item.get("text") or ""), F(32, "sans"), 790)[:2]:
                d.text((186, yt), wl, font=F(32, "sans"), fill=(248, 250, 252, 255))
                yt += 45
        q = clean_txt(vis.get("question") or "")
        if q:
            d.rounded_rectangle([72, 945, 1008, 1098], radius=22, fill=(124, 45, 18, 215), outline=(254, 240, 138, 230), width=3)
            yq = 972
            for wl in wrap_cn(d, "互动：" + q, F(32, "body"), 870)[:2]:
                d.text((W // 2, yq), wl, font=F(32, "body"), fill=(254, 240, 138, 255), anchor="ma")
                yq += 46
        cta = clean_txt(vis.get("cta") or "点个「推荐」 · 关注我")
        d.rounded_rectangle([180, 1142, 900, 1232], radius=45, fill=(220, 38, 38, 240), outline=(250, 204, 21, 255), width=4)
        d.text((W // 2, 1166), cta, font=F(38, "body"), fill=(255, 255, 255, 255), anchor="ma")

    elif stype == "bignumber":
        title = clean_txt(vis.get("title") or "")
        if title:
            ft = F(56, "head")
            yc = 232
            for wl in wrap_cn(d, title, ft, W - 96)[:2]:
                d.text((W // 2 + 3, yc + 5), wl, font=ft, fill=(0, 0, 0, 210), anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0, 255))
                d.text((W // 2, yc), wl, font=ft, fill=(255, 255, 255, 255), anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0, 255))
                yc += 68
        num_cfg = vis.get("number") or {}
        num_str = clean_txt(f"{num_cfg.get('prefix', '')}{num_cfg.get('value', '')}{num_cfg.get('suffix', '')}")
        num_label = clean_txt(num_cfg.get("label") or "")
        d.rounded_rectangle([90, 440, 990, 910], radius=32, fill=(10, 16, 30, 212), outline=(250, 204, 21, 240), width=4)
        if num_str:
            fnum = F(148 if len(num_str) <= 6 else 108, "head")
            d.text((W // 2 + 4, 520 + 6), num_str, font=fnum, fill=(0, 0, 0, 220), anchor="ma", stroke_width=8, stroke_fill=(0, 0, 0, 255))
            d.text((W // 2, 520), num_str, font=fnum, fill=(250, 204, 21, 255), anchor="ma", stroke_width=8, stroke_fill=(0, 0, 0, 255))
        if num_label:
            yl = 735
            for wl in wrap_cn(d, num_label, F(40, "body"), 820)[:2]:
                d.text((W // 2, yl), wl, font=F(40, "body"), fill=(248, 250, 252, 255), anchor="ma")
                yl += 54
        cap_obj = vis.get("caption")
        cap = clean_txt(cap_obj.get("text") if isinstance(cap_obj, dict) else (cap_obj or ""))
        if cap:
            d.rounded_rectangle([90, 960, 990, 1110], radius=22, fill=(12, 18, 32, 200), outline=(250, 204, 21, 180), width=2)
            yc = 990
            for wl in wrap_cn(d, cap, F(30, "sans"), 840)[:2]:
                d.text((W // 2, yc), wl, font=F(30, "sans"), fill=(254, 240, 138, 255), anchor="ma")
                yc += 44

    elif stype == "timeline":
        title = clean_txt(vis.get("title") or "")
        if title:
            ft = F(54, "head")
            d.text((W // 2, 226), title[:18], font=ft, fill=(250, 204, 21, 255), anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0, 255))
        events = vis.get("events") or vis.get("items") or vis.get("steps") or []
        d.rectangle([158, 360, 166, min(1190, 360 + max(1, len(events[:4])) * 200)], fill=(250, 204, 21, 210))
        for idx, ev_item in enumerate(events[:4]):
            y0 = 350 + idx * 205
            d.ellipse([136, y0 + 46, 188, y0 + 98], fill=(220, 38, 38, 245), outline=(250, 204, 21, 255), width=4)
            d.rounded_rectangle([216, y0, 1004, y0 + 175], radius=22, fill=(10, 16, 30, 210), outline=(250, 204, 21, 200), width=3)
            year_txt = clean_txt(ev_item.get("year") or ev_item.get("time") or ev_item.get("label") or f"阶段 {idx + 1}")
            desc_txt = clean_txt(ev_item.get("title") or ev_item.get("text") or ev_item.get("desc") or "")
            d.text((248, y0 + 22), year_txt[:22], font=F(32, "body"), fill=(250, 204, 21, 255))
            yt = y0 + 70
            for wl in wrap_cn(d, desc_txt, F(30, "sans"), 725)[:2]:
                d.text((248, yt), wl, font=F(30, "sans"), fill=(248, 250, 252, 255))
                yt += 42

    elif stype == "diagram":
        diag = vis.get("diagram") or {}
        stage_tag = clean_txt(diag.get("stageTag") or vis.get("title") or "")
        if stage_tag:
            d.text((W // 2, 230), stage_tag[:18], font=F(56, "head"), fill=(255, 255, 255, 255), anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0, 255))
        lanes = diag.get("lanes") or []
        for idx, lane in enumerate(lanes[:3]):
            y0 = 360 + idx * 245
            is_accent = str(lane.get("tone") or "") == "accent"
            border_col = (250, 204, 21, 240) if is_accent else (148, 163, 184, 190)
            fill_col = (18, 26, 46, 222) if is_accent else (10, 15, 26, 200)
            d.rounded_rectangle([72, y0, 1008, y0 + 210], radius=24, fill=fill_col, outline=border_col, width=3)
            lbl = clean_txt(lane.get("label") or f"方案 {idx + 1}")
            d.text((104, y0 + 24), lbl, font=F(34, "body"), fill=(250, 204, 21, 255) if is_accent else (203, 213, 225, 255))
            nodes = [clean_txt(n) for n in (lane.get("nodes") or []) if clean_txt(n)]
            nodes_str = "  →  ".join(nodes[:4])
            yn = y0 + 86
            for wl in wrap_cn(d, nodes_str, F(32, "sans"), 860)[:2]:
                d.text((104, yn), wl, font=F(32, "sans"), fill=(248, 250, 252, 255))
                yn += 46
        summ = clean_txt((diag.get("summary") or {}).get("text") or "")
        if summ:
            d.rounded_rectangle([72, 1110, 1008, 1200], radius=18, fill=(205, 18, 46, 225), outline=(254, 240, 138, 235), width=3)
            d.text((W // 2, 1136), summ[:28], font=F(30, "body"), fill=(254, 240, 138, 255), anchor="ma")

    elif stype == "versus":
        title = clean_txt(vis.get("title") or "核心对比")
        d.text((W // 2, 228), title[:18], font=F(58, "head"), fill=(250, 204, 21, 255), anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0, 255))
        left = vis.get("left") or {}
        right = vis.get("right") or {}
        sides = [
            (72, 512, left, (148, 163, 184, 210), (226, 232, 240, 255)),
            (568, 1008, right, (250, 204, 21, 245), (250, 204, 21, 255)),
        ]
        for x0, x1, side, bcol, hcol in sides:
            d.rounded_rectangle([x0, 380, x1, 1120], radius=26, fill=(10, 16, 30, 215), outline=bcol, width=4)
            stitle = clean_txt(side.get("title") or side.get("label") or "")
            sval = clean_txt(side.get("value") or side.get("stat") or "")
            yc = 420
            for wl in wrap_cn(d, stitle, F(38, "body"), (x1 - x0) - 48)[:2]:
                d.text(((x0 + x1) // 2, yc), wl, font=F(38, "body"), fill=hcol, anchor="ma")
                yc += 52
            if sval:
                d.text(((x0 + x1) // 2, yc + 20), sval[:12], font=F(64, "head"), fill=(255, 255, 255, 255), anchor="ma")
                yc += 100
            pts = side.get("points") or side.get("items") or ([side.get("desc")] if side.get("desc") else [])
            for pt in pts[:4]:
                pt_txt = clean_txt(pt.get("text") if isinstance(pt, dict) else pt)
                if not pt_txt:
                    continue
                for wl in wrap_cn(d, "• " + pt_txt, F(28, "sans"), (x1 - x0) - 52)[:2]:
                    d.text((x0 + 26, yc + 16), wl, font=F(28, "sans"), fill=(241, 245, 249, 255))
                    yc += 40
        d.ellipse([496, 706, 584, 794], fill=(220, 38, 38, 245), outline=(250, 204, 21, 255), width=4)
        d.text((540, 728), "VS", font=F(38, "head"), fill=(255, 255, 255, 255), anchor="ma")

    elif stype == "hook":
        lines_cfg = vis.get("lines") or []
        yc = 340
        if lines_cfg:
            for idx, lc in enumerate(lines_cfg[:3]):
                txt = clean_txt(lc.get("text") if isinstance(lc, dict) else lc)
                col = (250, 204, 21, 255) if (isinstance(lc, dict) and lc.get("tone") == "yellow") else (255, 255, 255, 255)
                fn = F(82 if idx == 0 else 70, "head")
                for wl in wrap_cn(d, txt, fn, W - 100)[:2]:
                    d.text((W // 2 + 4, yc + 6), wl, font=fn, fill=(0, 0, 0, 220), anchor="ma", stroke_width=8, stroke_fill=(0, 0, 0, 255))
                    d.text((W // 2, yc), wl, font=fn, fill=col, anchor="ma", stroke_width=8, stroke_fill=(0, 0, 0, 255))
                    yc += 96
        else:
            title = clean_txt(vis.get("title") or ep.get("title") or "")
            for wl in wrap_cn(d, title, F(76, "head"), W - 100)[:3]:
                d.text((W // 2, yc), wl, font=F(76, "head"), fill=(250, 204, 21, 255), anchor="ma", stroke_width=8, stroke_fill=(0, 0, 0, 255))
                yc += 92

    elif stype == "quote":
        quote_txt = clean_txt(vis.get("quote") or vis.get("text") or vis.get("title") or scene.get("narration") or "")
        author = clean_txt(vis.get("author") or vis.get("source") or "")
        d.rounded_rectangle([76, 400, 1004, 1020], radius=30, fill=(10, 16, 30, 215), outline=(250, 204, 21, 230), width=4)
        d.text((120, 426), "“", font=F(110, "head"), fill=(250, 204, 21, 240))
        yq = 530
        for wl in wrap_cn(d, quote_txt, F(44, "body"), 820)[:5]:
            d.text((W // 2, yq), wl, font=F(44, "body"), fill=(255, 255, 255, 255), anchor="ma")
            yq += 66
        if author:
            d.text((952, 942), f"—— {author}", font=F(32, "sans"), fill=(254, 240, 138, 255), anchor="ra")

    else:
        # Generic commercial glassmorphic fallback so no scene type (flow/bars/analogy/code/etc.) ever renders blank
        title = clean_txt(vis.get("title") or vis.get("kicker") or ep.get("shortTitle") or "")
        if title:
            yc = 240
            for wl in wrap_cn(d, title, F(60, "head"), W - 96)[:2]:
                d.text((W // 2 + 3, yc + 5), wl, font=F(60, "head"), fill=(0, 0, 0, 210), anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0, 255))
                d.text((W // 2, yc), wl, font=F(60, "head"), fill=(250, 204, 21, 255), anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0, 255))
                yc += 74
        body_text = clean_txt(
            (vis.get("explain") or {}).get("text")
            if isinstance(vis.get("explain"), dict)
            else (vis.get("summary") or scene.get("narration") or "")
        )
        if body_text:
            d.rounded_rectangle([76, 460, 1004, 1040], radius=28, fill=(10, 16, 30, 210), outline=(250, 204, 21, 210), width=3)
            d.rounded_rectangle([100, 496, 112, 1004], radius=6, fill=(250, 204, 21, 255))
            yb = 508
            for wl in wrap_cn(d, body_text, F(38, "sans"), 840)[:7]:
                d.text((138, yb), wl, font=F(38, "sans"), fill=(248, 250, 252, 255))
                yb += 62

    return layer


def build_voice_and_sfx_wav(ep: dict, out_wav: Path) -> None:
    """Concat scene MP3s (exact frame-locked duration) and overlay synced SFX cues from public/sfx/."""
    scenes = ep["scenes"]
    sfx_map = ep.get("sfx") or {}
    inputs: list[str] = []
    filters: list[str] = []

    # First N inputs: scene voiceovers
    for idx, sc in enumerate(scenes):
        af = PUBLIC / sc["audioFile"]
        dur = float(sc["durationInSeconds"])
        inputs.extend(["-i", str(af)])
        filters.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{dur:.4f}[v{idx}]")
    concat_in = "".join(f"[v{i}]" for i in range(len(scenes)))
    filters.append(f"{concat_in}concat=n={len(scenes)}:v=0:a=1[voice_all]")

    # Collect SFX cues across all scenes
    sfx_events: list[tuple[int, Path, float]] = []
    offset_ms = 0
    for sc in scenes:
        for ms, kind, vol, _ in find_cue_times_ms(sc):
            rel = sfx_map.get(kind) or f"sfx/{kind}.wav"
            p = PUBLIC / rel
            if p.is_file():
                sfx_events.append((offset_ms + ms, p, min(0.75, vol * 0.7)))
        offset_ms += int(round(float(sc["durationInSeconds"]) * 1000))

    if not sfx_events:
        cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters), "-map", "[voice_all]", "-c:a", "pcm_s16le", str(out_wav)]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return

    base_idx = len(scenes)
    mix_labels = ["[voice_all]"]
    for s_i, (t_ms, sfx_p, vol) in enumerate(sfx_events[:14]):
        in_idx = base_idx + s_i
        inputs.extend(["-i", str(sfx_p)])
        lbl = f"[sx{s_i}]"
        filters.append(f"[{in_idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume={vol:.2f},adelay={t_ms}|{t_ms}{lbl}")
        mix_labels.append(lbl)

    filters.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=2:normalize=0[aout]")
    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters), "-map", "[aout]", "-c:a", "pcm_s16le", str(out_wav)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def draw_karaoke_subtitle(frame: Image.Image, chunk: dict, sec: float, red_words: list[str]) -> None:
    """Draw dynamic word-by-word karaoke subtitle pill at y=1410."""
    words = chunk["words"]
    full_text = "".join(w["text"] for w in words)
    if not full_text:
        return
    d = ImageDraw.Draw(frame)
    fn = F(52, "body")
    bb_full = d.textbbox((0, 0), full_text, font=fn, stroke_width=6)
    total_w = bb_full[2] - bb_full[0]
    total_h = bb_full[3] - bb_full[1]

    # Translucent dark glass subtitle pill
    px, py = 28, 16
    sx0 = (W - total_w) // 2 - px
    sy0 = 1408
    d.rounded_rectangle([sx0, sy0, sx0 + total_w + px * 2, sy0 + total_h + py * 2], radius=22, fill=(8, 10, 18, 212), outline=(250, 204, 21, 95), width=2)

    # Render word by word with active highlight
    x_cur = (W - total_w) // 2
    y_txt = sy0 + py - bb_full[1]
    for w in words:
        wt = w["text"]
        is_active = w["start"] <= sec <= w["end"] + 0.08
        is_red = any(rw in wt or (len(wt) >= 2 and wt in rw) for rw in red_words if rw)
        if is_active:
            col = (255, 82, 82, 255) if is_red else (250, 204, 21, 255)
        else:
            col = (255, 165, 165, 255) if is_red else (248, 250, 252, 255)
        w_bb = d.textbbox((0, 0), wt, font=fn, stroke_width=6)
        w_adv = d.textlength(wt, font=fn)
        y_off = -4 if is_active else 0
        d.text((x_cur, y_txt + y_off), wt, font=fn, fill=col, stroke_width=6, stroke_fill=(0, 0, 0, 255))
        if is_active:
            d.rounded_rectangle([x_cur, sy0 + total_h + py + 4, x_cur + w_adv, sy0 + total_h + py + 10], radius=3, fill=col)
        x_cur += w_adv


def render_commercial_episode(slug: str) -> Path:
    tl_path = ROOT / "episodes" / slug / "timeline.json"
    ep = json.loads(tl_path.read_text(encoding="utf-8"))
    ep_out = OUT / slug
    ep_out.mkdir(parents=True, exist_ok=True)
    dry_mp4 = ep_out / f"{slug}_dry.mp4"
    final_mp4 = ep_out / f"{slug}_final.mp4"

    vid_dir = PUBLIC / "episodes" / slug / "videos"
    broll_paths = sorted(vid_dir.glob("broll-*.mp4")) if vid_dir.is_dir() else []
    if not broll_paths:
        raise FileNotFoundError(f"No B-roll videos found in {vid_dir}")

    # Also update script.json video.src with broll-01.mp4 for Remotion compatibility
    sp = ROOT / "episodes" / slug / "script.json"
    if sp.is_file():
        sdata = json.loads(sp.read_text(encoding="utf-8"))
        for sc in sdata.get("scenes") or []:
            if sc.get("type") == "video" and isinstance((sc.get("visual") or {}).get("video"), dict):
                sc["visual"]["video"]["src"] = f"episodes/{slug}/videos/{broll_paths[0].name}"
        sp.write_text(json.dumps(sdata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"\n🎬 [COMMERCIAL v2] {slug} ({ep['totalDurationInFrames']}f, {ep['totalDurationInFrames']/FPS:.1f}s, {len(broll_paths)} B-roll clips)...", flush=True)
    readers = [VideoClipReader(p) for p in broll_paths]
    vignette = build_vignette_mask()

    try:
        with tempfile.TemporaryDirectory() as tmpd:
            voice_sfx_wav = Path(tmpd) / "voice_sfx.wav"
            build_voice_and_sfx_wav(ep, voice_sfx_wav)

            cmd = [
                "ffmpeg", "-y",
                "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
                "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                "-i", str(voice_sfx_wav),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                "-c:a", "aac", "-b:a", "192k", "-shortest",
                str(dry_mp4),
            ]
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            assert proc.stdin is not None

            total_f = int(ep["totalDurationInFrames"])
            f_global = 0
            clip_switch_frames = int(FPS * 4.2)  # Switch B-roll angle every 4.2 seconds!

            for s_idx, sc in enumerate(ep["scenes"]):
                card_layer = build_scene_card_layer(sc, ep)
                chunks = build_karaoke_chunks(sc)
                red_words = (sc.get("visual") or {}).get("redWords") or []
                hit_frames = [int(ms * FPS / 1000) for ms, _, _, shake in find_cue_times_ms(sc) if shake]
                n_frames = int(sc["durationInFrames"])
                dim_factor = 0.78 if sc.get("type") == "video" else 0.62

                for fi in range(n_frames):
                    # Pick live B-roll video stream, cycling every ~4.2s across all available clips
                    clip_idx = (s_idx + (fi // clip_switch_frames)) % len(readers)
                    bg_frame = readers[clip_idx].read_frame()
                    bg_frame = ImageEnhance.Brightness(bg_frame).enhance(dim_factor).convert("RGBA")

                    # Apply subtle vignette
                    bg_frame.alpha_composite(vignette)

                    # Spring slide-in animation during first 12 frames (0.4s)
                    if fi < 12:
                        prog = ease_out_cubic(fi / 11.0)
                        y_shift = int((1.0 - prog) * 65)
                        shifted = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                        shifted.paste(card_layer, (0, y_shift))
                        # Fade alpha
                        r, g, b, a = shifted.split()
                        a = a.point(lambda v: int(v * prog))
                        shifted = Image.merge("RGBA", (r, g, b, a))
                        bg_frame.alpha_composite(shifted)
                    else:
                        bg_frame.alpha_composite(card_layer)

                    # Micro impact shake on SFX hit cues
                    for hf in hit_frames:
                        if 0 <= fi - hf < 5:
                            dx = int(math.sin((fi - hf) * 2.4) * 14)
                            dy = int(math.cos((fi - hf) * 2.4) * 10)
                            bg_frame = bg_frame.transform((W, H), Image.Transform.AFFINE, (1, 0, dx, 0, 1, dy))
                            break

                    # Dynamic word-by-word karaoke subtitle
                    sec = fi / FPS
                    for ch in chunks:
                        if ch["start"] <= sec <= ch["end"]:
                            draw_karaoke_subtitle(bg_frame, ch, sec, red_words)
                            break

                    # Crisp 4-frame flash-in on scene start (except very first frame)
                    if s_idx > 0 and fi < 4:
                        alpha_f = int(170 * (1.0 - fi / 4.0))
                        flash = Image.new("RGBA", (W, H), (10, 14, 24, alpha_f))
                        bg_frame.alpha_composite(flash)

                    # Top progress bar
                    d = ImageDraw.Draw(bg_frame)
                    pw = int(W * (f_global / max(1, total_f - 1)))
                    d.rectangle([0, 0, W, 8], fill=(24, 32, 48, 200))
                    d.rectangle([0, 0, pw, 8], fill=(250, 204, 21, 255))

                    proc.stdin.write(bg_frame.convert("RGB").tobytes())
                    f_global += 1

            proc.stdin.close()
            ret = proc.wait()
            if ret != 0:
                err = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
                raise RuntimeError(f"FFmpeg failed ({ret}): {err[-600:]}")
    finally:
        for r in readers:
            r.close()

    # Sidechain-ducked BGM + -16 LUFS mastering
    bgm_rel = ep.get("bgmFile")
    bgm_abs = (PUBLIC / bgm_rel) if bgm_rel else None
    bg_meta = ep.get("beatGrid") or {}
    mix_bgm_and_master(
        dry_mp4,
        bgm_abs,
        final_mp4,
        bgm_vol=float(ep.get("bgmVolume", 0.22)),
        bgm_start_sec=float(bg_meta.get("bgmStartSec") or 0.0),
        bgm_rms_db=bg_meta.get("rmsDb"),
    )
    if final_mp4.exists() and final_mp4.stat().st_size > 100_000:
        dry_mp4.unlink(missing_ok=True)

    # Refresh publish info (zero AI-MP cross-promo)
    info_path = write_douyin_publish_info(ep, ep_out)
    txt = info_path.read_text(encoding="utf-8")
    cleaned = [ln for ln in txt.splitlines() if not any(k in ln for k in ("我用AI做事", "公众号", "关注公众号"))]
    info_path.write_text("\n".join(cleaned) + "\n", encoding="utf-8")

    mb = final_mp4.stat().st_size / (1024 * 1024)
    print(f"  ✅ COMMERCIAL v2 DONE: {final_mp4.relative_to(ROOT)} ({mb:.1f} MB)", flush=True)
    return final_mp4


def main():
    slugs = sys.argv[1:] or [
        "cancer-sugar-overdrive",
        "refuse-qr-ordering-psychology",
        "melatonin-heart-failure-alert",
        "brain-memory-filter-amygdala",
    ]
    for s in slugs:
        render_commercial_episode(s)
    print("\n🎉 ALL COMMERCIAL v2 VIDEOS RENDERED & MASTERED!", flush=True)


if __name__ == "__main__":
    main()
