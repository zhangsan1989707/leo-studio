"""中文字体查找、自适应字号、描边文字与封面图像裁剪公共工具。"""

from __future__ import annotations

import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from common.config import FONTS_DIR, load_settings, resolve_project_path


def find_chinese_font() -> str:
    """优先使用环境变量 / settings.json / assets/fonts/ 中的免费商用字体，最后回退 macOS 系统字体。"""
    candidates: list[Path] = []
    env_font = os.environ.get("Y2D_FONT_PATH")
    if env_font:
        candidates.append(resolve_project_path(env_font))

    fonts_cfg = load_settings().get("fonts", {})
    for pref in fonts_cfg.get("preferred", []):
        candidates.append(resolve_project_path(pref))

    if FONTS_DIR.exists():
        for ext in ("*.ttf", "*.otf", "*.ttc"):
            candidates.extend(sorted(FONTS_DIR.glob(ext)))

    for fb in fonts_cfg.get(
        "mac_fallbacks",
        [
            "/System/Library/Fonts/STHeiti Medium.ttc",
            "/System/Library/Fonts/Hiragino Sans GB.ttc",
            "/System/Library/Fonts/STHeiti Light.ttc",
            "/System/Library/Fonts/Supplemental/Songti.ttc",
        ],
    ):
        candidates.append(Path(fb))

    for path in candidates:
        if path.exists():
            return str(path)
    raise FileNotFoundError("未找到可用的中文字体，请将思源黑体/站酷酷黑/得意黑等字体放入 assets/fonts/")


def fit_title_font(
    font_path: str,
    text: str,
    max_width: int,
    start_size: int = 100,
    min_size: int = 40,
    step: int = 2,
    stroke_width: int = 0,
) -> ImageFont.FreeTypeFont:
    dummy = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    for size in range(start_size, min_size - 1, -step):
        font = ImageFont.truetype(font_path, size)
        bbox = dummy.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
        if bbox[2] - bbox[0] <= max_width:
            return font
    return ImageFont.truetype(font_path, min_size)


def draw_outlined_text(
    draw: ImageDraw.ImageDraw,
    pos: tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: str,
    stroke_fill: str,
    stroke_width: int,
    shadow: bool = False,
    anchor: str = "mm",
) -> None:
    x, y = pos
    if shadow:
        draw.text(
            (x + 6, y + 6),
            text,
            font=font,
            fill="#000000",
            stroke_width=stroke_width,
            stroke_fill="#000000",
            anchor=anchor,
        )
    draw.text(
        (x, y),
        text,
        font=font,
        fill=fill,
        stroke_width=stroke_width,
        stroke_fill=stroke_fill,
        anchor=anchor,
    )


def wrap_chinese_text(
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
    draw: ImageDraw.ImageDraw,
    stroke_width: int = 6,
) -> list[str]:
    """均衡中文换行：避免出现单字孤行，优先按全角标点断句。"""
    if draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)[2] <= max_width:
        return [text]

    best_split = None
    mid = len(text) // 2
    for idx in range(1, len(text)):
        if text[idx - 1] in "，。？！：；、":
            a, b = text[:idx], text[idx:]
            wa = draw.textbbox((0, 0), a, font=font, stroke_width=stroke_width)[2]
            wb = draw.textbbox((0, 0), b, font=font, stroke_width=stroke_width)[2]
            if wa <= max_width and wb <= max_width and len(b) >= 4:
                if best_split is None or abs(idx - mid) < abs(best_split - mid):
                    best_split = idx
    if best_split is not None:
        return [text[:best_split], text[best_split:]]

    total_w = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)[2]
    num_lines = max(2, math.ceil(total_w / (max_width * 0.92)))
    target_chars = math.ceil(len(text) / num_lines)
    lines, current = [], ""
    for ch in text:
        candidate = current + ch
        w = draw.textbbox((0, 0), candidate, font=font, stroke_width=stroke_width)[2]
        if (w > max_width or len(current) >= target_chars) and current:
            lines.append(current)
            current = ch
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def dark_bg(w: int, h: int, color: tuple[int, int, int, int] = (22, 18, 34, 255)) -> Image.Image:
    return Image.new("RGBA", (w, h), color)


def crop_center_square(img_path: Path, size: int, radius: int = 28) -> Image.Image:
    im = Image.open(img_path).convert("RGBA")
    iw, ih = im.size
    side = min(iw, ih)
    x0 = (iw - side) // 2
    y0 = (ih - side) // 2
    im = im.crop((x0, y0, x0 + side, y0 + side)).resize((size, size), Image.Resampling.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size, size), radius=radius, fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


def fit_rect_cover(img_path: Path, tw: int, th: int, radius: int = 28) -> Image.Image:
    im = Image.open(img_path).convert("RGBA")
    iw, ih = im.size
    scale = max(tw / iw, th / ih)
    nw, nh = int(iw * scale), int(ih * scale)
    im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    x0 = (nw - tw) // 2
    y0 = (nh - th) // 2
    im = im.crop((x0, y0, x0 + tw, y0 + th))
    mask = Image.new("L", (tw, th), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, tw, th), radius=radius, fill=255)
    out = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out
