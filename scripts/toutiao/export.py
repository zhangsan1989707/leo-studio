#!/usr/bin/env python3
"""Export a leo-studio WeChat MP article into a Toutiao (头条号) publish bundle.

Usage:
    /opt/homebrew/bin/python3.13 scripts/toutiao/export.py <slug>
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
TOUTIAO_ARTICLES_DIR = ROOT_DIR / "toutiao_articles"
ARTICLES_DIR = ROOT_DIR / "articles"
OUT_TOUTIAO_DIR = ROOT_DIR / "out" / "toutiao"
BJT_TZ = timezone(timedelta(hours=8))

# 合规红线检测词表（对应 config/toutiao/PROJECT_RULES.md）
DIVERSION_PATTERNS: list[tuple[str, str]] = [
    (r"(加我?微信|私信我|扫码关注|长按二维码|关注公众号|回复关键词|后台回复|私聊领取|加群|微信群|V我|vx[:：\s]*[a-zA-Z0-9_-]+)", "疑似站外导流/公众号口吻"),
    (r"(点击.{0,4}阅读原文|点个?在看|设为星标|转发到朋友圈)", "微信生态专属话术（需清除）"),
]

FINANCE_ADVICE_PATTERNS: list[tuple[str, str]] = [
    (r"(建议买入|强烈推荐买入|抄底.{0,6}股|目标价|稳赚不赔|必涨|翻倍牛股|满仓干|明天涨停|荐股)", "无财经资质红线：疑似股票买卖/投资指导"),
]

MEDICAL_ADVICE_PATTERNS: list[tuple[str, str]] = [
    (r"(根治|包治百病|疗效百分百|代替药物|停药|处方药推荐)", "无健康资质红线：疑似医疗/用药指导"),
]

ABSOLUTE_WORD_PATTERNS: list[tuple[str, str]] = [
    (r"(全网最强|史上第一|绝对碾压|100%有效|稳赚|永久免费无限制)", "绝对化/夸大用词提醒"),
]

GEEK_JARGON_WORDS = ["kubernetes", "k8s", "graphql", "orm", "微服务", "sdk"]

WECHAT_LINE_STRIP_RE = re.compile(
    r"(点击.{0,6}阅读原文|回复关键词【.*?】|关注.{0,6}公众号|点个?.?在看|设为星标|顺手转给.{0,12}群|长按.{0,8}二维码)"
)


def _now_bjt_str() -> str:
    return datetime.now(BJT_TZ).strftime("%Y-%m-%d %H:%M:%S BJT")


def _strip_markdown_syntax(text: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"`{1,3}[^`]*`{1,3}", "", text)
    text = re.sub(r"[#>*_~]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _count_cn_words(md: str) -> int:
    clean = _strip_markdown_syntax(md)
    cn = len(re.findall(r"[\u4e00-\u9fff]", clean))
    en = len(re.findall(r"[A-Za-z0-9]+", clean))
    return cn + en


def _clean_markdown_for_toutiao(
    md: str, title: str, slug: str, custom_comment_hook: str = ""
) -> tuple[str, list[str], str]:
    """Strip WeChat-specific phrasing & produce Toutiao-clean Markdown + plain text."""
    lines = md.splitlines()
    cleaned_lines: list[str] = []
    images: list[str] = []

    # Remove leading H1 if it duplicates article title
    first_non_empty_seen = False
    for raw in lines:
        line = raw
        if not first_non_empty_seen and line.strip():
            first_non_empty_seen = True
            if line.lstrip().startswith("# "):
                continue

        # Collect image references
        for m in re.finditer(r"!\[([^\]]*)\]\(([^)]+)\)", line):
            img_path = m.group(2).strip()
            if img_path not in images:
                images.append(img_path)

        # Drop lines that are purely WeChat CTA / diversion
        if WECHAT_LINE_STRIP_RE.search(line):
            continue

        # Clean inline WeChat CTA fragments if any remain
        cleaned_lines.append(line)

    body_md = "\n".join(cleaned_lines).strip()
    body_md = re.sub(r"\n{3,}", "\n\n", body_md)

    comment_hook = custom_comment_hook.strip() or _build_comment_hook(title, body_md)
    footer_md = (
        f"\n\n---\n\n"
        f"**你怎么看？**\n\n"
        f"{comment_hook}\n\n"
        f"*Leohang · AI 实战科普*"
    )
    final_md = body_md + footer_md

    # Plain copy-friendly text with explicit image markers
    plain_lines: list[str] = []
    for line in final_md.splitlines():
        if line.strip() == "---":
            continue
        img_match = re.match(r"^\s*!\[([^\]]*)\]\(([^)]+)\)\s*$", line)
        if img_match:
            alt = img_match.group(1).strip() or Path(img_match.group(2)).name
            plain_lines.append(f"【插入配图：{img_match.group(2).strip()}（{alt}）】")
            continue
        # Remove heading hashes & bold markers for clean rich-text paste
        l = re.sub(r"^#{1,6}\s+", "", line)
        l = re.sub(r"\*\*([^*]+)\*\*", r"\1", l)
        l = re.sub(r"\*([^*]+)\*", r"\1", l)
        plain_lines.append(l)
    plain_text = re.sub(r"\n{3,}", "\n\n", "\n".join(plain_lines)).strip()

    return final_md, images, plain_text


def _build_comment_hook(title: str, body_md: str) -> str:
    combined = f"{title} {body_md[:400]}"
    if any(k in combined for k in ("开源", "闭源", "开放权重", "开源协议")):
        return "你觉得国产大模型接下来该继续押注开源生态，还是转向闭源商业化？评论区聊聊你的判断。"
    if any(k in combined for k in ("智能体", "Agent", "操控电脑", "桌面", "语音操控", "Skydive")):
        return "如果 AI 可以直接接管你的电脑屏幕和鼠标帮你干活，你会放心让它操作哪些软件，哪些绝不放权？欢迎在评论区聊聊。"
    if any(k in combined for k in ("苹果", "iPhone", "iOS", "国行", "升级", "存储")):
        return "你的手机目前还剩多少可用空间？这波端侧 AI 更新，你打算先尝鲜还是继续观望？评论区说说你的机型和体验。"
    if any(k in combined for k in ("裁员", "岗位", "职场", "打工人", "工资", "效率")):
        return "你现在日常工作里已经把 AI 用成主力工具了吗？最想让它帮你省掉哪块重复活，评论区聊聊。"
    if any(k in combined for k in ("算力", "芯片", "英伟达", "电力", "数据中心", "巨头")):
        return "这波 AI 算力与硬件投入，你觉得是长期真刚需还是阶段性过热？欢迎在评论区留下你的看法。"
    return "看完这篇实测拆解，你觉得这项技术对普通人的日常工作真的实用吗？欢迎在评论区聊聊你的真实想法。"


def _generate_alt_titles(title: str, digest: str) -> list[str]:
    base = title.strip()
    alts: list[str] = []
    if base:
        alts.append(base)
    # Conflict / takeaway variant
    short_core = re.split(r"[！!？?：:，,]", base)[0].strip()
    if short_core and len(short_core) >= 6:
        v2 = f"{short_core}背后：普通人和开发者最该看清的3个变化"
        if len(v2) <= 30 and v2 not in alts:
            alts.append(v2)
        v3 = f"实话实说：{short_core}，到底谁赚了、谁慌了？"
        if len(v3) <= 30 and v3 not in alts:
            alts.append(v3)
    if len(alts) < 2 and digest:
        d_short = digest[:26].rstrip("，。；： ")
        alts.append(f"{d_short}，普通人怎么应对？")
    return alts[:3]


def _build_weitoutiao_note(title: str, digest: str, body_md: str, images: list[str], comment_hook: str) -> str:
    """Derive a 150-300 char micro-toutiao / 优质笔记观点 draft for daily tasks."""
    # Extract up to 3 H2/H3 headings as bullet points
    headings = [
        re.sub(r"^[一二三四五六七八九十0-9]+[.、\s]*", "", m.group(1).strip())
        for m in re.finditer(r"^#{2,3}\s+(.+)$", body_md, flags=re.MULTILINE)
    ]
    headings = [h for h in headings if h and "怎么看" not in h][:3]

    lead = digest.strip() if digest.strip() else title.strip()
    parts = [f"{title.strip()}", "", lead]
    if headings:
        parts.append("")
        parts.append("核心看这 3 点：")
        for idx, h in enumerate(headings, 1):
            parts.append(f"{idx}、{h}")
    parts.append("")
    parts.append(comment_hook)
    parts.append("")
    parts.append("#AI人工智能 #科技前沿 #职场效率")
    if images:
        rec_imgs = ", ".join(images[:3])
        parts.append(f"\n[建议配图 1-3 张（满足优质笔记观点要求）：{rec_imgs}]")
    return "\n".join(parts).strip()


def _audit_compliance(title: str, body_md: str, word_count: int) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    full_text = f"{title}\n{body_md}"

    for pat, label in DIVERSION_PATTERNS:
        hits = re.findall(pat, full_text, flags=re.IGNORECASE)
        if hits:
            errors.append(f"{label}（命中：{', '.join(sorted(set(hits))[:3])}）")

    for pat, label in FINANCE_ADVICE_PATTERNS:
        hits = re.findall(pat, full_text, flags=re.IGNORECASE)
        if hits:
            errors.append(f"{label}（命中：{', '.join(sorted(set(hits))[:3])}）")

    for pat, label in MEDICAL_ADVICE_PATTERNS:
        hits = re.findall(pat, full_text, flags=re.IGNORECASE)
        if hits:
            errors.append(f"{label}（命中：{', '.join(sorted(set(hits))[:3])}）")

    for pat, label in ABSOLUTE_WORD_PATTERNS:
        hits = re.findall(pat, full_text, flags=re.IGNORECASE)
        if hits:
            warnings.append(f"{label}（命中：{', '.join(sorted(set(hits))[:3])}）")

    jargon_hits = [w for w in GEEK_JARGON_WORDS if re.search(rf"\b{re.escape(w)}\b", full_text, flags=re.IGNORECASE)]
    if jargon_hits:
        warnings.append(f"含偏极客术语（{', '.join(jargon_hits[:4])}），建议头条版补充大白话解释以保完读率")

    if word_count < 100:
        errors.append(f"正文字数仅 {word_count} 字，不满足头条首发最低 100 字要求")
    elif word_count < 800:
        warnings.append(f"正文字数 {word_count} 字，长文章建议 ≥1000 字更容易拿到深度图文推荐")

    if len(title.strip()) > 30:
        warnings.append(f"标题 {len(title.strip())} 字，头条信息流建议 ≤30 字以免截断")

    status = "error" if errors else ("warn" if warnings else "ok")
    return {
        "status": status,
        "errors": errors,
        "warnings": warnings,
        "eligibleForExclusive": len(errors) == 0 and word_count >= 100,
    }


def _load_cover_font(kind: str, size: int) -> Any:
    """Load WeChat MP editorial cover fonts (AlibabaPuHuiTi-Heavy / SmileySans / Hiragino)."""
    from PIL import ImageFont  # type: ignore

    candidates: list[tuple[Path, int]] = []
    if kind == "news_heavy":
        candidates = [
            (ROOT_DIR / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf", 0),
            (Path("/System/Library/Fonts/Hiragino Sans GB.ttc"), 2),
            (Path("/System/Library/Fonts/PingFang.ttc"), 0),
        ]
    elif kind == "display":
        candidates = [
            (ROOT_DIR / "public/y2d/fonts/SmileySans-Oblique.ttf", 0),
            (ROOT_DIR / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf", 0),
            (Path("/System/Library/Fonts/Hiragino Sans GB.ttc"), 2),
        ]
    elif kind == "sans_bold":
        candidates = [
            (Path("/System/Library/Fonts/Hiragino Sans GB.ttc"), 2),
            (ROOT_DIR / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf", 0),
            (Path("/System/Library/Fonts/PingFang.ttc"), 0),
        ]
    else:
        candidates = [
            (Path("/System/Library/Fonts/Hiragino Sans GB.ttc"), 0),
            (Path("/System/Library/Fonts/PingFang.ttc"), 0),
        ]

    for font_path, idx in candidates:
        if font_path.is_file():
            try:
                return ImageFont.truetype(str(font_path), size=size, index=idx)
            except Exception:
                try:
                    return ImageFont.truetype(str(font_path), size=size)
                except Exception:
                    continue
    return ImageFont.load_default()


def _fit_cover_font(draw: Any, text: str, kind: str, max_w: int, start_size: int, min_size: int = 32) -> Any:
    size = start_size
    while size >= min_size:
        font = _load_cover_font(kind, size)
        bbox = draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_w:
            return font
        size -= 4
    return _load_cover_font(kind, min_size)


def _render_reuters_editorial_16x9(
    src_path: Path, cover_cfg: dict[str, Any], title: str, dest: Path
) -> str:
    """Reuse WeChat MP's proven reuters_editorial style natively at 1280x720 (16:9)."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageOps  # type: ignore

    W, H = 1280, 720
    focus_x = float(cover_cfg.get("focusX", 0.72))
    focus_y = float(cover_cfg.get("focusY", 0.45))

    with Image.open(src_path) as raw:
        bg = ImageOps.fit(
            raw.convert("RGB"),
            (W, H),
            method=Image.Resampling.LANCZOS,
            centering=(focus_x, focus_y),
        )
    bg = ImageEnhance.Contrast(bg).enhance(1.10)
    bg = ImageEnhance.Brightness(bg).enhance(0.90)
    bg = ImageEnhance.Color(bg).enhance(1.06)
    canvas = bg.convert("RGBA")

    # Left dark-slate directional gradient for high-contrast editorial typography
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    grad_w = int(W * 0.82)
    for x in range(grad_w):
        t = 1.0 - (x / float(grad_w))
        alpha = int(244 * (t ** 1.15))
        odraw.line([(x, 0), (x, H)], fill=(11, 15, 25, alpha))
    canvas = Image.alpha_composite(canvas, overlay)

    # Seamless bottom vignette on its own layer for footer legibility
    vig = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    vdraw = ImageDraw.Draw(vig)
    vig_top = int(H * 0.72)
    for y in range(vig_top, H):
        t = (y - vig_top) / float(H - vig_top)
        alpha = int(145 * (t ** 1.4))
        vdraw.line([(0, y), (W, y)], fill=(8, 12, 22, alpha))
    # Top-left editorial red bar
    vdraw.rectangle([0, 0, 480, 10], fill=(239, 68, 68, 255))
    canvas = Image.alpha_composite(canvas, vig)
    draw = ImageDraw.Draw(canvas)

    px = 68
    badge = str(cover_cfg.get("badge") or "深度拆解 · AI 实战科普").strip()
    h1 = str(cover_cfg.get("h1") or title[:10]).strip()
    h2 = str(cover_cfg.get("h2") or "").strip()
    h2_color = str(cover_cfg.get("h2Color") or "#FBBF24").strip()
    sub = str(cover_cfg.get("sub") or "").strip()
    brand = str(cover_cfg.get("brand") or "Leohang · AI 实战科普").strip()

    # Kicker row
    ky = 78
    draw.rectangle([px, ky, px + 8, ky + 36], fill=(239, 68, 68, 255))
    f_badge = _fit_cover_font(draw, badge, "news_heavy", 820, 28, 20)
    draw.text((px + 22, ky + 2), badge, font=f_badge, fill="#FCA5A5")

    # H1 (white heavy headline with crisp shadow)
    y_cur = 150
    f_h1 = _fit_cover_font(draw, h1, "news_heavy", 900, 104, 58)
    draw.text((px + 4, y_cur + 5), h1, font=f_h1, fill=(0, 0, 0, 215))
    draw.text((px, y_cur), h1, font=f_h1, fill="#FFFFFF")
    b1 = draw.textbbox((px, y_cur), h1, font=f_h1)
    y_cur = b1[3] + 24

    # H2 (gold heavy headline with crisp shadow)
    if h2:
        f_h2 = _fit_cover_font(draw, h2, "news_heavy", 920, 110, 62)
        draw.text((px + 4, y_cur + 5), h2, font=f_h2, fill=(0, 0, 0, 225))
        draw.text((px, y_cur), h2, font=f_h2, fill=h2_color)
        b2 = draw.textbbox((px, y_cur), h2, font=f_h2)
        y_cur = b2[3] + 34
    else:
        y_cur += 20

    # Short red divider
    draw.rectangle([px, y_cur, px + 100, y_cur + 6], fill=(239, 68, 68, 255))
    y_cur += 28

    # Subtitle
    if sub:
        f_sub = _fit_cover_font(draw, sub, "sans_bold", 900, 34, 24)
        draw.text((px + 2, y_cur + 3), sub, font=f_sub, fill=(0, 0, 0, 185))
        draw.text((px, y_cur), sub, font=f_sub, fill="#E2E8F0")

    # Brand footer (Toutiao isolated brand)
    f_brand = _load_cover_font("sans_reg", 24)
    draw.text((px, H - 58), brand, font=f_brand, fill="#94A3B8")

    canvas.convert("RGB").save(dest, format="PNG", optimize=True)
    return str(dest)


def _render_canva_blue_white_16x9(
    src_path: Path, cover_cfg: dict[str, Any], title: str, dest: Path
) -> str:
    """Reuse WeChat MP's canva_minimal_blue_white style natively at 1280x720 (16:9)."""
    from PIL import Image, ImageDraw, ImageFilter, ImageOps  # type: ignore

    W, H = 1280, 720
    canvas = Image.new("RGBA", (W, H), (244, 248, 255, 255))
    draw = ImageDraw.Draw(canvas)
    for x in range(W):
        t = x / float(W)
        r = int(244 - 24 * t)
        g = int(248 - 13 * t)
        b = 255
        draw.line([(x, 0), (x, H)], fill=(r, g, b, 255))

    # Soft decorative translucent circles
    deco = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(deco)
    dd.ellipse([W - 360, -140, W + 120, 340], fill=(59, 130, 246, 26))
    dd.ellipse([-120, H - 220, 240, H + 140], fill=(96, 165, 250, 24))
    canvas = Image.alpha_composite(canvas, deco)

    # Right white-bordered rounded drop-shadow photo card
    card_x, card_y, card_w, card_h = 720, 92, 496, 536
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle(
        [card_x + 8, card_y + 14, card_x + card_w + 8, card_y + card_h + 14],
        radius=26,
        fill=(15, 23, 42, 45),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))
    canvas = Image.alpha_composite(canvas, shadow)

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle(
        [card_x, card_y, card_x + card_w, card_y + card_h],
        radius=24,
        fill=(255, 255, 255, 255),
    )
    pad = 12
    inner_w, inner_h = card_w - pad * 2, card_h - pad * 2
    with Image.open(src_path) as raw:
        photo = ImageOps.fit(raw.convert("RGB"), (inner_w, inner_h), method=Image.Resampling.LANCZOS)
    mask = Image.new("L", (inner_w, inner_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, inner_w, inner_h], radius=16, fill=255)
    canvas.paste(photo, (card_x + pad, card_y + pad), mask)

    px = 64
    badge = str(cover_cfg.get("badge") or "AI 实战拆解").strip()
    h1 = str(cover_cfg.get("h1") or title[:10]).strip()
    h2 = str(cover_cfg.get("h2") or "").strip()
    sub = str(cover_cfg.get("sub") or "").strip()
    brand = str(cover_cfg.get("brand") or "Leohang · AI 实战科普").strip()

    f_badge = _load_cover_font("sans_bold", 24)
    bb = draw.textbbox((0, 0), badge, font=f_badge)
    bw = bb[2] - bb[0]
    draw.rounded_rectangle([px, 96, px + bw + 36, 144], radius=24, fill=(37, 99, 235, 255))
    draw.text((px + 18, 108), badge, font=f_badge, fill="#FFFFFF")

    y_cur = 186
    f_h1 = _fit_cover_font(draw, h1, "display", 620, 88, 52)
    draw.text((px, y_cur), h1, font=f_h1, fill="#0F172A")
    y_cur = draw.textbbox((px, y_cur), h1, font=f_h1)[3] + 22

    if h2:
        f_h2 = _fit_cover_font(draw, h2, "display", 620, 92, 54)
        draw.text((px, y_cur), h2, font=f_h2, fill="#2563EB")
        y_cur = draw.textbbox((px, y_cur), h2, font=f_h2)[3] + 34

    if sub:
        f_sub = _fit_cover_font(draw, sub, "sans_bold", 620, 30, 22)
        draw.text((px, y_cur), sub, font=f_sub, fill="#475569")

    f_brand = _load_cover_font("sans_reg", 22)
    draw.text((px, H - 62), brand, font=f_brand, fill="#64748B")

    canvas.convert("RGB").save(dest, format="PNG", optimize=True)
    return str(dest)


def _build_cover_16x9(slug: str, art_dir: Path, art_data: dict[str, Any], out_dir: Path) -> str | None:
    """Create a 1280x720 (16:9) Toutiao cover reusing WeChat MP editorial cover styles."""
    cover_cfg = art_data.get("cover") or {}
    candidates: list[Path] = []
    cover_bg = str(cover_cfg.get("bgImage") or "").strip()
    if cover_bg:
        candidates.append(art_dir / cover_bg)
    assets_dir = art_dir / "assets"
    if assets_dir.is_dir():
        for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp"):
            for p in sorted(assets_dir.glob(ext)):
                candidates.append(p)

    src_path = next((p for p in candidates if p.is_file()), None)
    if not src_path:
        return None

    dest = out_dir / "cover_16x9.png"
    layout = str(cover_cfg.get("layout") or "").strip().lower()
    has_headline = bool(str(cover_cfg.get("h1") or "").strip())
    title = str(art_data.get("title") or slug).strip()

    try:
        if has_headline and layout in ("reuters_editorial", "news_red_gold_headline", "bigtech_editorial"):
            return _render_reuters_editorial_16x9(src_path, cover_cfg, title, dest)
        if has_headline and layout in ("canva_minimal_blue_white", "canva_blue_white"):
            return _render_canva_blue_white_16x9(src_path, cover_cfg, title, dest)

        from PIL import Image  # type: ignore

        with Image.open(src_path) as im:
            im = im.convert("RGB")
            w, h = im.size
            target_ratio = 16.0 / 9.0
            cur_ratio = w / float(h)
            if cur_ratio > target_ratio:
                new_w = int(round(h * target_ratio))
                left = max(0, (w - new_w) // 2)
                im = im.crop((left, 0, left + new_w, h))
            else:
                new_h = int(round(w / target_ratio))
                top = max(0, int((h - new_h) * 0.25))
                im = im.crop((0, top, w, top + new_h))
            im = im.resize((1280, 720), Image.Resampling.LANCZOS)
            im.save(dest, format="PNG", optimize=True)
        return str(dest)
    except Exception:
        return None


def _inline_md_to_html(text: str) -> str:
    import html as _html

    esc = _html.escape(text)
    esc = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
    esc = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", esc)
    esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
    return esc


def _parse_md_blocks(md: str) -> list[dict[str, Any]]:
    """Parse clean Toutiao markdown into structured blocks (headings, paragraphs, lists, tables, images)."""
    blocks: list[dict[str, Any]] = []
    lines = md.splitlines()
    i = 0
    n = len(lines)
    while i < n:
        raw = lines[i].rstrip()
        stripped = raw.strip()
        if not stripped or stripped == "---":
            i += 1
            continue
        # Image line
        img_m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", stripped)
        if img_m:
            blocks.append({"type": "image", "alt": img_m.group(1).strip(), "src": img_m.group(2).strip()})
            i += 1
            continue
        # Heading
        h_m = re.match(r"^(#{1,3})\s+(.+)$", stripped)
        if h_m:
            blocks.append({"type": "heading", "level": len(h_m.group(1)), "text": h_m.group(2).strip()})
            i += 1
            continue
        # Markdown table
        if stripped.startswith("|") and i + 1 < n and re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip()):
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows: list[list[str]] = []
            while i < n and lines[i].strip().startswith("|"):
                row_cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                rows.append(row_cells)
                i += 1
            blocks.append({"type": "table", "headers": headers, "rows": rows})
            continue
        # Unordered list
        if re.match(r"^[-*]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^[-*]\s+", lines[i].strip()):
                items.append(re.sub(r"^[-*]\s+", "", lines[i].strip()))
                i += 1
            blocks.append({"type": "ul", "items": items})
            continue
        # Ordered list
        if re.match(r"^\d+[.、]\s*", stripped):
            items = []
            while i < n and re.match(r"^\d+[.、]\s*", lines[i].strip()):
                items.append(re.sub(r"^\d+[.、]\s*", "", lines[i].strip()))
                i += 1
            blocks.append({"type": "ol", "items": items})
            continue
        # Paragraph
        para_lines = [stripped]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt == "---"
                or nxt.startswith("#")
                or nxt.startswith("|")
                or re.match(r"^[-*]\s+", nxt)
                or re.match(r"^\d+[.、]\s*", nxt)
                or re.match(r"^!\[", nxt)
            ):
                break
            para_lines.append(nxt)
            i += 1
        blocks.append({"type": "p", "text": " ".join(para_lines)})
    return blocks


def _render_clean_toutiao_html(blocks: list[dict[str, Any]]) -> str:
    """Render ultra-clean semantic HTML (zero bg/font colors) for direct rich-text paste into mp.toutiao.com."""
    out: list[str] = []
    for b in blocks:
        t = b["type"]
        if t == "heading":
            lvl = min(max(int(b["level"]), 2), 3)
            out.append(f"<h{lvl}>{_inline_md_to_html(b['text'])}</h{lvl}>")
        elif t == "p":
            out.append(f"<p>{_inline_md_to_html(b['text'])}</p>")
        elif t == "ul":
            lis = "".join(f"<li>{_inline_md_to_html(it)}</li>" for it in b["items"])
            out.append(f"<ul>{lis}</ul>")
        elif t == "ol":
            lis = "".join(f"<li>{_inline_md_to_html(it)}</li>" for it in b["items"])
            out.append(f"<ol>{lis}</ol>")
        elif t == "table":
            ths = "".join(f"<th>{_inline_md_to_html(c)}</th>" for c in b["headers"])
            trs = ""
            for r in b["rows"]:
                tds = "".join(f"<td>{_inline_md_to_html(c)}</td>" for c in r)
                trs += f"<tr>{tds}</tr>"
            out.append(f"<table><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table>")
        elif t == "image":
            out.append(f"<p>【插入配图：{b['src']}】</p>")
    return "\n".join(out)


def _add_formatted_runs(para: Any, text: str) -> None:
    """Split inline **bold** segments into native python-docx bold runs."""
    parts = re.split(r"(\*\*[^*]+\*\*)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            run = para.add_run(part[2:-2])
            run.bold = True
        else:
            clean = re.sub(r"^\*([^*]+)\*$", r"\1", part)
            para.add_run(clean)


def _build_toutiao_docx(blocks: list[dict[str, Any]], art_dir: Path, dest: Path) -> str | None:
    """Build a clean native .docx file ready for Toutiao's '文档导入' (headings, bold, lists, tables, images)."""
    try:
        from docx import Document  # type: ignore
        from docx.shared import Inches  # type: ignore
    except Exception:
        return None

    doc = Document()
    for b in blocks:
        t = b["type"]
        if t == "heading":
            lvl = min(max(int(b["level"]), 1), 3)
            doc.add_heading(re.sub(r"\*\*([^*]+)\*\*", r"\1", b["text"]), level=lvl)
        elif t == "p":
            p = doc.add_paragraph()
            _add_formatted_runs(p, b["text"])
        elif t == "ul":
            for it in b["items"]:
                p = doc.add_paragraph(style="List Bullet")
                _add_formatted_runs(p, it)
        elif t == "ol":
            for it in b["items"]:
                p = doc.add_paragraph(style="List Number")
                _add_formatted_runs(p, it)
        elif t == "table":
            headers = b["headers"]
            rows = b["rows"]
            cols = max(len(headers), max((len(r) for r in rows), default=0))
            if cols > 0:
                tbl = doc.add_table(rows=1 + len(rows), cols=cols)
                for ci, h_text in enumerate(headers[:cols]):
                    cell_p = tbl.rows[0].cells[ci].paragraphs[0]
                    run = cell_p.add_run(re.sub(r"\*\*([^*]+)\*\*", r"\1", h_text))
                    run.bold = True
                for ri, r in enumerate(rows, start=1):
                    for ci, cell_text in enumerate(r[:cols]):
                        cell_p = tbl.rows[ri].cells[ci].paragraphs[0]
                        _add_formatted_runs(cell_p, cell_text)
        elif t == "image":
            img_path = (art_dir / b["src"]).resolve()
            if img_path.is_file():
                try:
                    doc.add_picture(str(img_path), width=Inches(5.8))
                except Exception:
                    doc.add_paragraph(f"【插入配图：{b['src']}】")
            else:
                doc.add_paragraph(f"【插入配图：{b['src']}】")
    doc.save(str(dest))
    return str(dest)


def export_toutiao_bundle(slug: str) -> dict[str, Any]:
    art_dir = TOUTIAO_ARTICLES_DIR / slug
    if not (art_dir / "article.json").is_file() and (ARTICLES_DIR / slug / "article.json").is_file():
        art_dir = ARTICLES_DIR / slug
    art_json_path = art_dir / "article.json"
    md_path = art_dir / "article.md"

    if not art_json_path.is_file():
        raise FileNotFoundError(f"找不到头条文章配置文件：{art_json_path}")

    art_data = json.loads(art_json_path.read_text(encoding="utf-8"))
    raw_md = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
    title = str(art_data.get("title") or slug).strip()
    digest = str(art_data.get("digest") or "").strip()
    custom_comment_hook = str(art_data.get("commentHook") or "").strip()

    out_dir = OUT_TOUTIAO_DIR / slug
    out_dir.mkdir(parents=True, exist_ok=True)

    final_md, images, plain_text = _clean_markdown_for_toutiao(
        raw_md, title, slug, custom_comment_hook=custom_comment_hook
    )
    blocks = _parse_md_blocks(final_md)
    article_html = _render_clean_toutiao_html(blocks)
    docx_dest = out_dir / "article_toutiao.docx"
    docx_path = _build_toutiao_docx(blocks, art_dir, docx_dest)

    word_count = _count_cn_words(final_md)
    comment_hook = custom_comment_hook or _build_comment_hook(title, raw_md)
    alt_titles = _generate_alt_titles(title, digest)
    weitoutiao_text = _build_weitoutiao_note(title, digest, final_md, images, comment_hook)
    compliance = _audit_compliance(title, final_md, word_count)
    cover_path = _build_cover_16x9(slug, art_dir, art_data, out_dir)

    (out_dir / "article_toutiao.md").write_text(final_md, encoding="utf-8")
    (out_dir / "article_toutiao.txt").write_text(plain_text, encoding="utf-8")
    (out_dir / "article_toutiao.html").write_text(article_html, encoding="utf-8")
    (out_dir / "weitoutiao_note.txt").write_text(weitoutiao_text, encoding="utf-8")

    exported_at = _now_bjt_str()
    bundle: dict[str, Any] = {
        "slug": slug,
        "exportedAtBjt": exported_at,
        "title": title,
        "altTitles": alt_titles,
        "digest": digest,
        "wordCount": word_count,
        "imageCount": len(images),
        "images": images,
        "hasCover16x9": bool(cover_path),
        "cover16x9Path": cover_path or "",
        "cover16x9Url": f"/media/out-toutiao/{slug}/cover_16x9.png" if cover_path else None,
        "hasDocx": bool(docx_path),
        "docxPath": docx_path or "",
        "docxUrl": f"/media/out-toutiao/{slug}/article_toutiao.docx" if docx_path else None,
        "commentHook": comment_hook,
        "compliance": compliance,
        "articleMarkdown": final_md,
        "articlePlain": plain_text,
        "articleHtml": article_html,
        "weitoutiaoText": weitoutiao_text,
        "outDir": str(out_dir),
    }
    (out_dir / "publish_bundle.json").write_text(
        json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return bundle


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1].strip() in ("-h", "--help"):
        print("Usage: python3 scripts/toutiao/export.py <slug>")
        return 0 if (len(sys.argv) >= 2 and sys.argv[1].strip() in ("-h", "--help")) else 1
    slug = sys.argv[1].strip()
    bundle = export_toutiao_bundle(slug)
    comp = bundle["compliance"]
    print(f"✅ 头条发布包已导出：out/toutiao/{slug}/")
    print(f"   Word 导入文档：{'article_toutiao.docx (可直接点头条「文档导入」)' if bundle['hasDocx'] else '未生成'}")
    print(f"   标题：{bundle['title']}")
    print(f"   字数：{bundle['wordCount']} 字 | 配图：{bundle['imageCount']} 张 | 16:9 封面：{'已生成' if bundle['hasCover16x9'] else '未找到底图'}")
    print(f"   合规状态：{comp['status']}（{len(comp['errors'])} 阻断 / {len(comp['warnings'])} 提醒）")
    for e in comp["errors"]:
        print(f"   ❌ {e}")
    for w in comp["warnings"]:
        print(f"   ⚠️ {w}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
