"""公众号 2.35:1 + 1:1 安全区封面合成与 Wikimedia 实拍图下载模块。"""

from __future__ import annotations

import os
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from .common import (
    OUT_ARTICLES_DIR,
    PUBLIC_DIR,
    ROOT_DIR,
    WIKI_HEADERS,
    load_article_bundle,
    resolve_image_path,
)

def download_wiki_photos(art_dir: Path, photos: list[dict[str, Any]]) -> list[str]:
    """按 article.json 中的 photos[] 自动从 Wikimedia Commons 下载无版权实拍图。"""
    assets_dir = art_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    downloaded: list[str] = []
    for item in photos:
        local_name = str(item.get("localName") or "").strip()
        wiki_file = str(item.get("wikiFile") or "").strip()
        if not local_name or not wiki_file:
            continue
        dst = assets_dir / local_name
        if dst.is_file() and dst.stat().st_size > 15_000:
            print(f"  [已有实拍图] {local_name}", flush=True)
            continue
        encoded = urllib.parse.quote(wiki_file, safe="(),'")
        url = f"https://commons.wikimedia.org/wiki/Special:FilePath/{encoded}?width=1400"
        print(f"  [下载无版权实拍图] {local_name} <- {wiki_file}", flush=True)
        req = urllib.request.Request(url, headers=WIKI_HEADERS)
        data = None
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    data = resp.read()
                break
            except Exception as exc:
                if attempt == 3:
                    raise
                print(f"    重试 ({attempt + 1}/3): {exc}", flush=True)
                time.sleep(2 * (attempt + 1))
        assert data is not None
        dst.write_bytes(data)
        try:
            from PIL import Image

            im = Image.open(dst).convert("RGB")
            if im.width > 1400:
                im.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
            im.save(dst, "JPEG", quality=90, optimize=True)
        except Exception:
            pass
        downloaded.append(local_name)
    return downloaded


def _load_font(size: int, bold: bool = True, style: str = "sans"):
    from PIL import ImageFont

    if style == "news_heavy":
        ali = ROOT_DIR / "scripts" / "cover" / "fonts" / "AlibabaPuHuiTi-Heavy.ttf"
        if ali.is_file():
            try:
                return ImageFont.truetype(str(ali), size)
            except Exception:
                pass
    elif style == "display":
        smiley = PUBLIC_DIR / "y2d" / "fonts" / "SmileySans-Oblique.ttf"
        if smiley.is_file():
            try:
                return ImageFont.truetype(str(smiley), size)
            except Exception:
                pass
    elif style == "serif":
        songti = "/System/Library/Fonts/Supplemental/Songti.ttc"
        if os.path.isfile(songti):
            try:
                return ImageFont.truetype(songti, size, index=0 if bold else 1)
            except Exception:
                pass

    candidates: list[tuple[str, int]] = (
        [
            ("/System/Library/Fonts/Hiragino Sans GB.ttc", 2),  # 冬青黑体简 W6（现代粗黑，优于旧 STHeiti）
            ("/System/Library/Fonts/PingFang.ttc", 0),
            ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
        ]
        if bold
        else [
            ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),  # 冬青黑体简 W3
            ("/System/Library/Fonts/PingFang.ttc", 0),
            ("/System/Library/Fonts/STHeiti Light.ttc", 0),
        ]
    )
    for fp, idx in candidates:
        if os.path.isfile(fp):
            try:
                return ImageFont.truetype(fp, size, index=idx)
            except Exception:
                try:
                    return ImageFont.truetype(fp, size)
                except Exception:
                    continue
    return ImageFont.load_default()


def _download_cover_url(url: str, dst: Path) -> Path | None:
    """自动下载官方发布主视觉图到本地 assets/（离线/沙盒时平滑回退）。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_file() and dst.stat().st_size > 15_000:
        return dst
    print(f"  [下载官方封面底图] {dst.name} <- {url}", flush=True)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        },
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
            dst.write_bytes(data)
            return dst
        except Exception as exc:
            if attempt == 2:
                print(f"  ⚠️ 下载官方封面底图失败，将回退使用本地图: {exc}", flush=True)
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def _fit_bold_font(draw: Any, text: str, max_width: int, start_size: int, min_size: int = 52):
    size = start_size
    while size >= min_size:
        fn = _load_font(size, bold=True)
        bbox = draw.textbbox((0, 0), text, font=fn, stroke_width=5)
        if (bbox[2] - bbox[0]) <= max_width:
            return fn
        size -= 4
    return _load_font(min_size, bold=True)


def generate_cover(slug: str) -> tuple[Path, Path]:
    """
    合成 1800x766 (2.35:1) 居中 1:1 安全区真实实拍/官方主视觉封面，并输出 766x766 1:1 裁切预览图。
    按文章类型自动区分视觉风格（model_review / bigtech_editorial / pitfall_guide），
    全部采用大字号 + 粗黑描边 + 强投影，确保微信 1:1 信息流小图 1 秒抓眼。
    """
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

    art_dir, meta, _ = load_article_bundle(slug)
    out_dir = OUT_ARTICLES_DIR / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    topic_id = str(meta.get("topicId") or "").strip()

    photos = meta.get("photos") or []
    if isinstance(photos, list) and photos:
        download_wiki_photos(art_dir, photos)

    cfg = meta.get("cover") if isinstance(meta.get("cover"), dict) else {}
    track = str(meta.get("track") or "bigtech_capital").strip()
    style = str(cfg.get("style") or ("model_review" if track == "ai_tools_config" else "bigtech_editorial")).strip()
    W, H = 1800, 766

    # 1. 定位背景图（优先支持 cover.bgUrl 自动拉取官方主视觉图）
    bg_ref = str(cfg.get("bgImage") or "").strip()
    bg_url = str(cfg.get("bgUrl") or "").strip()
    bg_path = resolve_image_path(art_dir, bg_ref, topic_id=topic_id) if bg_ref else None
    if bg_path is None and bg_url:
        target_rel = bg_ref if bg_ref else "assets/official-cover-bg.png"
        target_dst = (art_dir / target_rel).resolve()
        bg_path = _download_cover_url(bg_url, target_dst)

    if bg_path is None:
        assets_dir = art_dir / "assets"
        if assets_dir.is_dir():
            imgs = sorted(
                [p for p in assets_dir.iterdir() if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
            )
            if imgs:
                bg_path = imgs[0]

    # 按风格决定底图构图：
    # - ai_tools_config / model_review 默认「方案一：满版 2.35:1 极简蓝白峰会风」(canva_minimal_blue_white)
    # - bigtech_capital / 新闻线默认「V2 路透/财新权威快讯风」(reuters_editorial)：全幅实拍 + 左侧深石板渐变 + 阿里巴巴普惠体 Heavy
    layout = str(cfg.get("layout") or "").strip()
    if not layout:
        layout = "canva_minimal_blue_white" if style == "model_review" else "reuters_editorial"

    if layout in ("reuters_editorial", "news_red_gold_headline"):
        from PIL import ImageOps

        fg_ref = str(cfg.get("fgImage") or "").strip()
        fg_path = resolve_image_path(art_dir, fg_ref, topic_id=topic_id) if fg_ref else None
        hero_path = fg_path or bg_path
        focus_x = float(cfg.get("focusX") if cfg.get("focusX") is not None else 0.65)
        focus_y = float(cfg.get("focusY") if cfg.get("focusY") is not None else 0.45)

        if hero_path is not None:
            raw_hero = Image.open(hero_path).convert("RGB")
            bg_v2 = ImageOps.fit(raw_hero, (W, H), method=Image.Resampling.LANCZOS, centering=(focus_x, focus_y))
            bg_v2 = ImageEnhance.Contrast(bg_v2).enhance(1.08)
            bg_v2 = ImageEnhance.Brightness(bg_v2).enhance(0.92)
        else:
            bg_v2 = Image.new("RGB", (W, H), (14, 18, 28))

        c_v2 = bg_v2.convert("RGBA")
        ov_v2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od_v2 = ImageDraw.Draw(ov_v2)
        for x in range(0, 1220):
            t = 1 - x / 1220
            od_v2.line([(x, 0), (x, H)], fill=(12, 16, 24, int(242 * (t ** 1.25))))
        od_v2.rectangle([0, 0, 420, 10], fill=(239, 68, 68, 255))
        c_v2 = Image.alpha_composite(c_v2, ov_v2).convert("RGB")
        d2 = ImageDraw.Draw(c_v2)

        title = str(meta.get("title") or slug).strip()
        h1 = str(cfg.get("h1") or title[:10]).strip()
        h2 = str(cfg.get("h2") or title[10:20]).strip()
        sub = str(cfg.get("sub") or str(meta.get("digest") or "")[:24]).strip()
        badge = str(cfg.get("badge") or "突发深度 · 科技前线").strip()
        h1_col = str(cfg.get("h1Color") or "#FFFFFF")
        h2_col = str(cfg.get("h2Color") or "#FBBF24")
        brand = str(cfg.get("brand") or "BREAKING DEPTH  ·  我用AI做事 · 深度观察").strip()

        def _fit_news_heavy(txt: str, max_w: int, start_sz: int, min_sz: int = 56):
            sz = start_sz
            while sz >= min_sz:
                fn = _load_font(sz, bold=True, style="news_heavy")
                bb = d2.textbbox((0, 0), txt, font=fn)
                if (bb[2] - bb[0]) <= max_w:
                    return fn
                sz -= 4
            return _load_font(min_sz, bold=True, style="news_heavy")

        f_kicker = _load_font(26, bold=True, style="news_heavy")
        d2.rectangle([88, 98, 100, 134], fill="#EF4444")
        d2.text((116, 98), badge[:22], font=f_kicker, fill="#FCA5A5")

        fh1 = _fit_news_heavy(h1[:14], 960, 102)
        d2.text((91, 190), h1[:14], font=fh1, fill="#000000")
        d2.text((88, 186), h1[:14], font=fh1, fill=h1_col)
        if h2:
            fh2 = _fit_news_heavy(h2[:14], 960, 114)
            d2.text((91, 330), h2[:14], font=fh2, fill="#000000")
            d2.text((88, 326), h2[:14], font=fh2, fill=h2_col)

        d2.rectangle([88, 490, 220, 496], fill="#EF4444")
        if sub:
            f_sub = _load_font(34, bold=True, style="sans")
            d2.text((88, 524), sub[:26], font=f_sub, fill="#E2E8F0")
        if brand:
            f_brand = _load_font(23, bold=False, style="sans")
            d2.text((88, 668), brand[:34], font=f_brand, fill="#94A3B8")

        cover_full = out_dir / "cover_235x1.png"
        c_v2.save(cover_full, "PNG")
        left = (W - H) // 2
        cover_1x1 = out_dir / "cover_1x1_preview.png"
        c_v2.crop((left, 0, left + H, H)).save(cover_1x1, "PNG")
        print(f"✅ 已生成 2.35:1 封面 ({style}/reuters_editorial): {cover_full}", flush=True)
        print(f"✅ 已生成 1:1 裁切预览: {cover_1x1}", flush=True)
        return cover_full, cover_1x1

    if layout == "canva_minimal_blue_white":
        # 方案一（标准模板）：极简蓝白峰会风（满版 1800×766，得意黑 + 冬青黑体 W6）
        def _grad_h(w: int, h: int, c1: tuple[int, int, int], c2: tuple[int, int, int]):
            g = Image.new("RGB", (w, h))
            px = g.load()
            for yy in range(h):
                for xx in range(w):
                    t = xx / max(1, w - 1)
                    px[xx, yy] = (
                        int(c1[0] + (c2[0] - c1[0]) * t),
                        int(c1[1] + (c2[1] - c1[1]) * t),
                        int(c1[2] + (c2[2] - c1[2]) * t),
                    )
            return g

        def _pill(dr, x: int, y: int, text: str, fn, bg_col, fg_col, pad_x: int = 26, pad_y: int = 12):
            bb = dr.textbbox((0, 0), text, font=fn)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            rw, rh = tw + pad_x * 2, th + pad_y * 2
            dr.rounded_rectangle([x, y, x + rw, y + rh], radius=rh // 2, fill=bg_col)
            dr.text((x + pad_x - bb[0], y + pad_y - bb[1]), text, font=fn, fill=fg_col)
            return rw, rh

        c1_img = _grad_h(W, H, (244, 248, 255), (222, 236, 255)).convert("RGBA")
        ov1 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od1 = ImageDraw.Draw(ov1)
        od1.ellipse([-140, 480, 380, 1000], fill=(37, 99, 235, 16))
        od1.ellipse([680, -160, 1180, 340], fill=(59, 130, 246, 18))
        for gx in range(72, 260, 22):
            for gy in range(48, 120, 22):
                od1.ellipse([gx, gy, gx + 4, gy + 4], fill=(37, 99, 235, 45))
        c1_img = Image.alpha_composite(c1_img, ov1)

        if bg_path is not None:
            raw_h = Image.open(bg_path).convert("RGB")
            hw, hh = raw_h.size
            tw, th = 700, 626
            zoom = float(cfg.get("bgScale") or 1.22)
            cw = int(hw / zoom)
            ch = int(cw * th / tw)
            if ch > hh:
                ch = hh
                cw = int(ch * tw / th)
            x0 = max(0, min(hw - cw, int(hw * 0.48 - cw / 2)))
            y0 = max(0, min(hh - ch, int(hh * 0.50 - ch / 2)))
            hero_fit = raw_h.crop((x0, y0, x0 + cw, y0 + ch)).resize((tw, th), Image.Resampling.LANCZOS)

            sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(sh).rounded_rectangle([1030, 90, 1030 + tw, 90 + th], radius=32, fill=(10, 22, 55, 75))
            sh = sh.filter(ImageFilter.GaussianBlur(30))
            c1_img = Image.alpha_composite(c1_img, sh)

            mk = Image.new("L", (tw, th), 0)
            ImageDraw.Draw(mk).rounded_rectangle([0, 0, tw, th], radius=32, fill=255)
            card = hero_fit.convert("RGBA")
            card.putalpha(mk)
            c1_img.paste(card, (1030, 70), card)
            ImageDraw.Draw(c1_img).rounded_rectangle([1030, 70, 1030 + tw, 70 + th], radius=32, outline=(255, 255, 255, 230), width=6)

        d1 = ImageDraw.Draw(c1_img)
        title = str(meta.get("title") or slug).strip()
        h1 = str(cfg.get("h1") or title[:14]).strip()
        h2 = str(cfg.get("h2") or title[14:22]).strip()
        sub = str(cfg.get("sub") or str(meta.get("digest") or "")[:24]).strip()
        badge = str(cfg.get("badge") or "AI 深度实测").strip()
        cta = str(cfg.get("cta") or "附实战提示词清单  →").strip()
        brand = str(cfg.get("brand") or "我用AI做事 · 2026实测报告").strip()

        _pill(d1, 88, 106, badge[:18], _load_font(26, bold=True, style="sans"), (219, 234, 254), (29, 78, 216), pad_x=24, pad_y=11)

        def _fit_display(txt: str, max_w: int, start_sz: int, min_sz: int = 64):
            sz = start_sz
            while sz >= min_sz:
                fn = _load_font(sz, bold=True, style="display")
                bb = d1.textbbox((0, 0), txt, font=fn)
                if (bb[2] - bb[0]) <= max_w:
                    return fn
                sz -= 4
            return _load_font(min_sz, bold=True, style="display")

        d1.text((88, 178), h1[:16], font=_fit_display(h1[:16], 900, 112), fill=(15, 23, 42))
        if h2:
            d1.text((88, 318), h2[:12], font=_fit_display(h2[:12], 900, 124), fill=(29, 78, 216))

        d1.rounded_rectangle([88, 480, 198, 490], radius=5, fill=(37, 99, 235))
        if sub:
            d1.text((88, 514), sub[:26], font=_load_font(36, bold=True, style="sans"), fill=(51, 65, 85))
        if cta:
            _pill(d1, 88, 594, cta[:22], _load_font(28, bold=True, style="sans"), (29, 78, 216), (255, 255, 255), pad_x=30, pad_y=15)
        if brand:
            d1.text((88, 696), brand[:26], font=_load_font(22, bold=False, style="sans"), fill=(100, 116, 139))

        cover_full = out_dir / "cover_235x1.png"
        c1_rgb = c1_img.convert("RGB")
        c1_rgb.save(cover_full, "PNG")
        left = (W - H) // 2
        cover_1x1 = out_dir / "cover_1x1_preview.png"
        c1_rgb.crop((left, 0, left + H, H)).save(cover_1x1, "PNG")
        print(f"✅ 已生成 2.35:1 封面 ({style}/{layout}): {cover_full}", flush=True)
        print(f"✅ 已生成 1:1 裁切预览: {cover_1x1}", flush=True)
        return cover_full, cover_1x1

    if bg_path is not None:
        raw_bg = Image.open(bg_path).convert("RGB")
        # 自动检测浅色官方发布图（平均亮度 > 165 且未手动指定 layout）
        if not layout and style == "model_review":
            small = raw_bg.resize((64, 36)).convert("L")
            pixels = list(small.get_flattened_data()) if hasattr(small, "get_flattened_data") else list(small.getdata())
            avg_luma = sum(pixels) / len(pixels)
            if avg_luma > 165:
                layout = "official_showcase"

        if layout == "official_showcase":
            # 保持官方图高亮度与原色彩，按宽度适配并上移构图，让官方主标题/Logo完整露在上半区
            scale_factor = float(cfg.get("bgScale") or 1.0)
            sc = max(W / raw_bg.width, H / raw_bg.height) * scale_factor
            rw, rh = max(W, int(raw_bg.width * sc)), max(H, int(raw_bg.height * sc))
            resized = raw_bg.resize((rw, rh), Image.Resampling.LANCZOS)
            crop_x = (rw - W) // 2
            offset_y_px = int(cfg.get("bgOffsetY") or 0)
            crop_y = max(0, min(rh - H, int((rh - H) * 0.90) + offset_y_px))
            bg = resized.crop((crop_x, crop_y, crop_x + W, crop_y + H))
        else:
            sc = max(W / raw_bg.width, H / raw_bg.height)
            bg = raw_bg.resize((int(raw_bg.width * sc), int(raw_bg.height * sc)), Image.Resampling.LANCZOS)
            bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width + W) // 2, (bg.height + H) // 2))
            if style == "model_review":
                bg = ImageEnhance.Contrast(ImageEnhance.Brightness(bg).enhance(0.66)).enhance(1.08)
            else:
                bg = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(radius=2))).enhance(0.42)
    else:
        bg = Image.new("RGB", (W, H), (14, 18, 28))

    canvas = bg.convert("RGBA")

    # 2. 前景人物/主体实拍（仅配置了 fgImage 且非 official_showcase 时叠加）
    fg_ref = str(cfg.get("fgImage") or "").strip()
    fg_path = resolve_image_path(art_dir, fg_ref, topic_id=topic_id) if fg_ref else None
    if fg_path is not None and layout != "official_showcase":
        fg = Image.open(fg_path).convert("RGB")
        fw, fh = fg.size
        fg = fg.crop((0, 0, fw, int(fh * 0.88)))
        tw = int(fg.width * (H / fg.height))
        fg = fg.resize((tw, H), Image.Resampling.LANCZOS)
        mask = Image.new("L", (tw, H), 255)
        md = ImageDraw.Draw(mask)
        fl, fr = max(1, int(tw * 0.34)), max(1, int(tw * 0.25))
        for x in range(fl):
            md.line([(x, 0), (x, H)], fill=int(255 * (x / fl) ** 1.4))
        for x in range(tw - fr, tw):
            md.line([(x, 0), (x, H)], fill=int(255 * ((tw - x) / fr) ** 1.4))
        canvas.paste(fg.convert("RGBA"), (860, 0), mask)

    title = str(meta.get("title") or slug).strip()
    h1 = str(cfg.get("h1") or title[:8]).strip()
    h2 = str(cfg.get("h2") or title[8:16]).strip()
    sub = str(cfg.get("sub") or str(meta.get("digest") or "")[:24]).strip()

    if layout == "tech_blue_card":
        # 方案 D：科技蓝渐变卡片风（少数派 / 谷歌发布风：深蓝科技渐变 + 上方官方主视觉白卡 + 亮青胶囊标签 + 纯白/天蓝超大字）
        from PIL import ImageOps

        c_d = Image.new("RGB", (W, H), (15, 23, 42))
        dd_bg = ImageDraw.Draw(c_d)
        for y in range(H):
            r = y / H
            col = (int(18 - 8 * r), int(52 - 34 * r), int(120 - 88 * r))
            dd_bg.line([(0, y), (W, y)], fill=col)

        if bg_path is not None:
            raw_hero = Image.open(bg_path).convert("RGB")
            rw, rh = raw_hero.size
            # 截取官方主视觉中段（含官方主标题与核心功能卡片）
            top_crop = raw_hero.crop((int(rw * 0.07), int(rh * 0.18), int(rw * 0.93), int(rh * 0.78)))
            top_fit = ImageOps.fit(top_crop, (710, 290), method=Image.Resampling.LANCZOS).convert("RGBA")
            mask = Image.new("L", (710, 290), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, 710, 290], radius=22, fill=255)
            dd = ImageDraw.Draw(c_d)
            dd.rounded_rectangle([541, 34, 1259, 332], radius=26, fill="#FFFFFF", outline="#60A5FA", width=3)
            c_d.paste(top_fit, (545, 38), mask)
        else:
            dd = ImageDraw.Draw(c_d)

        badge_left = str(cfg.get("badge") or "像素级深度实测").strip()
        badge_right = str(cfg.get("badgeRight") or "含6套可抄模板").strip()
        f_b1 = _load_font(24, bold=True)
        f_b2 = _load_font(23, bold=True)
        tb1 = dd.textbbox((0, 0), badge_left[:14], font=f_b1)
        w1 = (tb1[2] - tb1[0]) + 44
        dd.rounded_rectangle([545, 358, 545 + w1, 404], radius=23, fill="#22D3EE")
        dd.text((567, 368), badge_left[:14], font=f_b1, fill="#0F172A")
        if badge_right:
            x2 = 545 + w1 + 16
            tb2 = dd.textbbox((0, 0), badge_right[:14], font=f_b2)
            w2 = (tb2[2] - tb2[0]) + 44
            if x2 + w2 <= 1258:
                dd.rounded_rectangle([x2, 358, x2 + w2, 404], radius=23, fill="#1E3A8A", outline="#60A5FA", width=2)
                dd.text((x2 + 22, 368), badge_right[:14], font=f_b2, fill="#E0F2FE")

        fh1 = _fit_bold_font(dd, h1[:11], 708, 90)
        dd.text((545, 426), h1[:11], font=fh1, fill=str(cfg.get("h1Color") or "#FFFFFF"))
        if h2:
            fh2 = _fit_bold_font(dd, h2[:11], 708, 90)
            dd.text((545, 534), h2[:11], font=fh2, fill=str(cfg.get("h2Color") or "#38BDF8"))
        if sub:
            fsub = _load_font(25, bold=True)
            dd.text((548, 662), sub[:28], font=fsub, fill="#CBD5E1")

        cover_full = out_dir / "cover_235x1.png"
        c_d.save(cover_full, "PNG")
        left = (W - H) // 2
        cover_1x1 = out_dir / "cover_1x1_preview.png"
        c_d.crop((left, 0, left + H, H)).save(cover_1x1, "PNG")
        print(f"✅ 已生成 2.35:1 封面 ({style}/{layout}): {cover_full}", flush=True)
        print(f"✅ 已生成 1:1 安全区预览: {cover_1x1}", flush=True)
        return cover_full, cover_1x1

    if layout == "official_showcase":
        # 上半区 100% 保持官方原图清透明亮，下半区居中 1:1 安全区内绘制深色高对比标题卡片（留足呼吸间距，绝不遮挡官方 Logo）
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        for y in range(int(H * 0.58), H):
            ratio = (y - int(H * 0.58)) / (H - int(H * 0.58))
            od.line([(0, y), (W, y)], fill=(10, 15, 28, int(125 * (ratio ** 1.3))))
        card_box = [536, 412, 1264, 738]
        od.rounded_rectangle([card_box[0] + 6, card_box[1] + 8, card_box[2] + 6, card_box[3] + 8], radius=24, fill=(0, 0, 0, 110))
        od.rounded_rectangle(card_box, radius=24, fill=(11, 18, 32, 242), outline=(255, 230, 0, 255), width=4)
        canvas = Image.alpha_composite(canvas, ov).convert("RGB")
        d = ImageDraw.Draw(canvas)

        badge = str(cfg.get("badge") or "深度实测 · 附防重绘清单").strip()
        badge_bg = str(cfg.get("badgeBg") or "#FFE600")
        badge_fg = str(cfg.get("badgeFg") or "#111827")
        h1_col = str(cfg.get("h1Color") or "#FFFFFF")
        h2_col = str(cfg.get("h2Color") or "#FFE600")
        accent_col = str(cfg.get("accentColor") or "#FFE600")

        # 骑跨卡片顶边的荧光黄实心标签（与上方官方 Logo 留足呼吸间距）
        ftag = _load_font(25, bold=True)
        tb = d.textbbox((0, 0), badge[:20], font=ftag)
        tw_badge = (tb[2] - tb[0]) + 42
        d.rounded_rectangle([562, 386, min(1238, 562 + tw_badge), 434], radius=24, fill=badge_bg, outline="#0B1220", width=3)
        d.text((583, 397), badge[:20], font=ftag, fill=badge_fg)

        # 左侧竖向荧光黄强调条
        d.rounded_rectangle([562, 454, 574, 646], radius=6, fill=accent_col)

        text_x = 594
        max_text_w = 648
        fh1 = _fit_bold_font(d, h1[:11], max_text_w, 84)
        d.text((text_x, 450), h1[:11], font=fh1, fill=h1_col)
        if h2:
            fh2 = _fit_bold_font(d, h2[:11], max_text_w, 84)
            d.text((text_x, 550), h2[:11], font=fh2, fill=h2_col)
        if sub:
            fsub = _load_font(25, bold=True)
            d.text((564, 676), sub[:26], font=fsub, fill="#CBD5E1")

        cover_full = out_dir / "cover_235x1.png"
        canvas.save(cover_full, "PNG")
        left = (W - H) // 2
        crop_1x1 = canvas.crop((left, 0, left + H, H))
        cover_1x1 = out_dir / "cover_1x1_preview.png"
        crop_1x1.save(cover_1x1, "PNG")
        print(f"✅ 已生成 2.35:1 封面 ({style}/{layout}): {cover_full}", flush=True)
        print(f"✅ 已生成 1:1 安全区预览: {cover_1x1}", flush=True)
        return cover_full, cover_1x1

    # 3. 局部暗角渐变（只压文字区域，保证官方主视觉清晰透出且文字超高对比度）
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for y in range(int(H * 0.36), H):
        ratio = (y - int(H * 0.36)) / (H - int(H * 0.36))
        alpha = int((225 if style == "model_review" else 210) * (ratio ** 1.25))
        od.line([(0, y), (W, y)], fill=(8, 12, 20, alpha))
    for y in range(0, 175):
        alpha = int(140 * (1 - y / 175))
        od.line([(0, y), (W, y)], fill=(8, 12, 20, alpha))
    if style != "model_review":
        for x in range(0, 980):
            od.line([(x, 0), (x, H)], fill=(10, 14, 22, int(145 * (1 - x / 980))))
    canvas = Image.alpha_composite(canvas, ov).convert("RGB")

    d = ImageDraw.Draw(canvas)
    title = str(meta.get("title") or slug).strip()
    h1 = str(cfg.get("h1") or title[:8]).strip()
    h2 = str(cfg.get("h2") or title[8:16]).strip()
    sub = str(cfg.get("sub") or str(meta.get("digest") or "")[:24]).strip()

    # 4. 分类型配色与醒目排版系统（所有核心文字严格锁死在 1:1 安全区 x: 540..1260 内）
    if style == "model_review":
        badge = str(cfg.get("badge") or "官方实测 · AI 新模型").strip()
        badge_bg = str(cfg.get("badgeBg") or "#FFE600")
        badge_border = str(cfg.get("badgeBorder") or "#FEF08A")
        badge_fg = str(cfg.get("badgeFg") or "#111827")
        h1_col = str(cfg.get("h1Color") or "#FFFFFF")
        h2_col = str(cfg.get("h2Color") or "#FFE600")
        accent_col = str(cfg.get("accentColor") or "#FFE600")
        sub_bg = "#090D16"
        sub_border = "#FFE600"
        stroke_w = 6
        start_sz = 84
    elif style == "pitfall_guide":
        badge = str(cfg.get("badge") or "硬核避坑 · 实测清单").strip()
        badge_bg = str(cfg.get("badgeBg") or "#EF4444")
        badge_border = str(cfg.get("badgeBorder") or "#FCA5A5")
        badge_fg = str(cfg.get("badgeFg") or "#FFFFFF")
        h1_col = str(cfg.get("h1Color") or "#FFFFFF")
        h2_col = str(cfg.get("h2Color") or "#FFE600")
        accent_col = "#EF4444"
        sub_bg = "#18090B"
        sub_border = "#F87171"
        stroke_w = 6
        start_sz = 82
    else:
        badge = str(cfg.get("badge") or "AI 算力深度").strip()
        badge_bg = str(cfg.get("badgeBg") or "#0C4A6E")
        badge_border = str(cfg.get("badgeBorder") or "#38BDF8")
        badge_fg = str(cfg.get("badgeFg") or "#E0F2FE")
        h1_col = str(cfg.get("h1Color") or "#FFFFFF")
        h2_col = str(cfg.get("h2Color") or "#FFE600")
        accent_col = "#38BDF8"
        sub_bg = "#0F172A"
        sub_border = badge_border
        stroke_w = 5
        start_sz = 78

    ftag = _load_font(28, bold=True)
    fsub = _load_font(26, bold=True)

    # 顶部高对比胶囊标签（自适应宽度）
    tb = d.textbbox((0, 0), badge[:20], font=ftag)
    tw_badge = (tb[2] - tb[0]) + 46
    d.rounded_rectangle([545, 58, min(1255, 545 + tw_badge), 114], radius=28, fill=badge_bg, outline=badge_border, width=3)
    d.text((568, 71), badge[:20], font=ftag, fill=badge_fg)

    # 左侧醒目竖向强调色条（拉升视觉聚焦感）
    d.rounded_rectangle([545, 368, 557, 566], radius=6, fill=accent_col)

    def draw_bold_headline(xy: tuple[int, int], txt: str, fn: Any, col: str) -> None:
        # 双层投影 + 粗黑描边，保证复杂官方底图上依然一秒看清
        d.text((xy[0] + 5, xy[1] + 6), txt, font=fn, fill="#000000", stroke_width=stroke_w, stroke_fill="#000000")
        d.text(xy, txt, font=fn, fill=col, stroke_width=stroke_w, stroke_fill="#000000")

    text_x = 576
    max_text_w = 678  # 576 + 678 = 1254，严格留在 1:1 安全区 x: 517..1283 内
    fh1 = _fit_bold_font(d, h1[:11], max_text_w, start_sz)
    draw_bold_headline((text_x, 366), h1[:11], fh1, h1_col)
    if h2:
        fh2 = _fit_bold_font(d, h2[:11], max_text_w, start_sz)
        draw_bold_headline((text_x, 472), h2[:11], fh2, h2_col)
    if sub:
        d.rounded_rectangle([545, 606, 1255, 676], radius=16, fill=sub_bg, outline=sub_border, width=3)
        d.text((574, 626), sub[:26], font=fsub, fill="#FFFFFF")

    cover_full = out_dir / "cover_235x1.png"
    canvas.save(cover_full, "PNG")

    # 裁切正中间 1:1 安全区预览图 (766x766)
    left = (W - H) // 2
    crop_1x1 = canvas.crop((left, 0, left + H, H))
    cover_1x1 = out_dir / "cover_1x1_preview.png"
    crop_1x1.save(cover_1x1, "PNG")

    print(f"✅ 已生成 2.35:1 封面 ({style}): {cover_full}", flush=True)
    print(f"✅ 已生成 1:1 安全区预览: {cover_1x1}", flush=True)
    return cover_full, cover_1x1

