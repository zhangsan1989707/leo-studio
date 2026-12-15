#!/opt/homebrew/bin/python3.13
"""
Composes the 3 Final 4K Deliverable Covers with 35mm Cinema Grading & Museum-Grade Split Comparison:
1. cover_01_ruins_vs_palace_4k.png (Pixel-aligned split: Left=Present Ruins, Right=Reconstructed Qin Palace)
2. cover_02_main_hall_lowangle_4k.png
3. cover_03_aerial_panorama_4k.png
Copies all 3 final covers into projects/epang-palace/deliverables/.
"""
import os
import shutil
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from film_grade import apply_cinema_grade

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
COV_DIR = os.path.join(PROJECT_DIR, "renders", "covers")
DELIV_DIR = os.path.join(PROJECT_DIR, "deliverables")
os.makedirs(DELIV_DIR, exist_ok=True)


def find_cn_font(size):
    candidates = [
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Songti.ttc",
        "/System/Library/Fonts/Supplemental/Songti.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def build_split_cover():
    left_p = os.path.join(COV_DIR, "raw_cover01_ruins_4k.png")
    right_p = os.path.join(COV_DIR, "raw_cover01_palace_4k.png")
    apply_cinema_grade(left_p, grain_strength=0.014, vignette_strength=0.18, seed=101)
    apply_cinema_grade(right_p, grain_strength=0.014, vignette_strength=0.18, seed=102)

    im_l = Image.open(left_p).convert("RGB")
    im_r = Image.open(right_p).convert("RGB")
    W, H = im_l.size
    a_l = np.asarray(im_l, dtype=np.float32)
    a_r = np.asarray(im_r, dtype=np.float32)

    # Slight 6px feathered diagonal/vertical cinema wipe at center x = W // 2
    xx = np.arange(W, dtype=np.float32)[None, :]
    split_x = W * 0.5
    alpha = np.clip((xx - (split_x - 4.0)) / 8.0, 0.0, 1.0)[:, :, None]
    comp = a_l * (1.0 - alpha) + a_r * alpha
    out_im = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGB")

    draw = ImageDraw.Draw(out_im, "RGBA")
    # Crisp museum-grade vertical hairline divider
    sx = W // 2
    draw.rectangle([sx - 3, 0, sx + 3, H], fill=(240, 224, 192, 215))

    # Minimal restrained documentary labels in top corners (zero gaudy social-media clutter!)
    font_tag = find_cn_font(54)
    font_sub = find_cn_font(34)

    # Left badge: 现状 · 西安阿房宫遗址
    draw.rounded_rectangle([88, 76, 800, 216], radius=10, fill=(14, 14, 16, 175))
    draw.text((120, 94), "现状 · 西安阿房宫遗址", font=font_tag, fill=(238, 236, 230, 255))
    draw.text((120, 162), "考古实测夯土台基 1270m × 426m · 未建成", font=font_sub, fill=(195, 192, 184, 240))

    # Right badge: 秦制复原 · 前殿全景（假设建成态）
    draw.rounded_rectangle([W - 960, 76, W - 88, 216], radius=10, fill=(18, 14, 12, 175))
    draw.text((W - 928, 94), "秦制复原 · 阿房宫前殿全景", font=font_tag, fill=(246, 222, 176, 255))
    draw.text((W - 928, 162), "依《史记》与秦咸阳宫规制推演 · Blender 4K", font=font_sub, fill=(215, 198, 168, 240))

    out_path = os.path.join(DELIV_DIR, "cover_01_ruins_vs_palace_4k.png")
    out_im.save(out_path, optimize=True)
    print("COMPOSED COVER 1:", out_path)


def finalize_single_covers():
    for fname, seed in [
        ("cover_02_main_hall_lowangle_4k.png", 202),
        ("cover_03_aerial_panorama_4k.png", 303),
    ]:
        src = os.path.join(COV_DIR, fname)
        apply_cinema_grade(src, grain_strength=0.013, vignette_strength=0.20, seed=seed)
        dst = os.path.join(DELIV_DIR, fname)
        shutil.copy2(src, dst)
        print("FINALIZED COVER:", dst)


if __name__ == "__main__":
    build_split_cover()
    finalize_single_covers()
