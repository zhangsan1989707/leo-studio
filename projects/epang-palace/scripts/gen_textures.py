#!/opt/homebrew/bin/python3.13
"""
Photorealistic Qin Dynasty & Modern Shaanxi PBR Texture Generator (Iteration 2).
Eliminates procedural stripes and checkerboard repetition using multi-scale natural soil,
weathered fired clay tiles, aged irregular flagstones, rural brick/plaster, cracked asphalt,
and Guanzhong alluvial farmland patchwork.
"""
import os
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "textures")
os.makedirs(OUT_DIR, exist_ok=True)


def save_rgb(arr, name):
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    Image.fromarray(arr, mode="RGB").save(os.path.join(OUT_DIR, name), optimize=True)


def save_gray(arr, name):
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    Image.fromarray(arr, mode="L").save(os.path.join(OUT_DIR, name), optimize=True)


def tileable_fbm(h, w, octaves=(4, 8, 16, 32, 64), weights=(0.40, 0.25, 0.16, 0.11, 0.08), seed=42):
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    for freq, wt in zip(octaves, weights):
        gh = max(2, min(h, freq))
        gw = max(2, min(w, freq))
        grid = rng.random((gh, gw), dtype=np.float32)
        tiled = np.tile(grid, (3, 3))
        img = Image.fromarray((tiled * 255.0).astype(np.uint8), mode="L")
        up = img.resize((w * 3, h * 3), resample=Image.Resampling.BICUBIC)
        crop = np.asarray(up, dtype=np.float32)[h:2*h, w:2*w] / 255.0
        acc += crop * wt
    acc = (acc - acc.min()) / (acc.max() - acc.min() + 1e-6)
    return acc


def gen_rammed_earth():
    """
    Natural Guanzhong compacted loess rammed earth (版筑夯土) — Iteration 2:
    Replaces regular wavy stripes with authentic irregular soil strata, pitted gravel,
    subtle hairline cracks, and vertical rain-wash runoff streaks.
    """
    H, W = 2048, 2048
    rng = np.random.default_rng(1011)
    y = np.linspace(0, 1, H, endpoint=False)[:, None]

    # Subtle irregular compacted strata (mostly flat horizontal with tiny realistic variation, NOT wavy sine stripes!)
    warp = tileable_fbm(H, W, octaves=(4, 16), weights=(0.65, 0.35), seed=11)
    n_layers = 32
    layer_coord = y * n_layers + (warp - 0.5) * 0.18
    layer_id = np.floor(layer_coord).astype(np.int32) % n_layers
    layer_tones = rng.uniform(-0.065, 0.065, size=n_layers).astype(np.float32)
    strata_val = layer_tones[layer_id]

    # Very subtle compacted seam indentation (not stark black lines)
    frac = layer_coord - np.floor(layer_coord)
    seam = np.exp(-((frac - 0.03) / 0.025) ** 2) * 0.55

    # Broad patchy moisture & mineral weathering (breaks up horizontal repetition completely!)
    patch = tileable_fbm(H, W, octaves=(3, 8, 24), weights=(0.50, 0.30, 0.20), seed=19)
    # Strong vertical rain-erosion streaks
    rain_col = tileable_fbm(128, W, octaves=(12, 36, 96), weights=(0.40, 0.35, 0.25), seed=23)
    rain_streaks = np.asarray(
        Image.fromarray((rain_col * 255).astype(np.uint8)).resize((W, H), Image.Resampling.BILINEAR),
        dtype=np.float32
    ) / 255.0
    rain_mod = tileable_fbm(H, W, octaves=(8, 24), weights=(0.5, 0.5), seed=24)
    rain_dark = np.clip((rain_streaks - 0.50) * 2.4, 0, 1) * (0.3 + 0.7 * rain_mod)

    # Fine gritty soil texture + pitted holes + small mineral pebbles
    fine = tileable_fbm(H, W, octaves=(48, 128, 320), weights=(0.35, 0.35, 0.30), seed=33)
    pits = (rng.random((H, W), dtype=np.float32) > 0.992).astype(np.float32)
    pits = np.asarray(Image.fromarray((pits * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0

    # Authentic muted dusty Guanzhong loess ochre-taupe (desaturated real-world earth)
    r = 136 + strata_val * 90 + (patch - 0.5) * 44 + (fine - 0.5) * 32 - seam * 18 - rain_dark * 38 - pits * 45
    g = 118 + strata_val * 78 + (patch - 0.5) * 38 + (fine - 0.5) * 28 - seam * 16 - rain_dark * 34 - pits * 40
    b = 92  + strata_val * 58 + (patch - 0.5) * 28 + (fine - 0.5) * 22 - seam * 14 - rain_dark * 26 - pits * 32

    save_rgb(np.stack([r, g, b], axis=-1), "rammed_earth_albedo.png")
    save_gray((0.88 + (1.0 - fine) * 0.10 - rain_dark * 0.05) * 255.0, "rammed_earth_rough.png")
    save_gray((0.55 + strata_val * 0.50 - seam * 0.28 - rain_dark * 0.25 + (fine - 0.5) * 0.38 - pits * 0.55) * 255.0, "rammed_earth_bump.png")
    print("Generated Iter2 rammed_earth PBR maps")


def gen_qin_roof_tiles():
    """
    Crisp straight Qin Dynasty charcoal-grey clay barrel & pan tiles (板瓦筒瓦) — Iteration 2.
    Designed for explicit slope-aligned UVs: crisp straight overlapping courses, individual
    kiln-fired tile tonal shifts, soot/dust in grooves, and micro clay grain.
    """
    H, W = 2048, 2048
    rng = np.random.default_rng(2022)
    cols = 20
    rows = 16

    u = (np.arange(W, dtype=np.float32) / W) * cols
    v = (np.arange(H, dtype=np.float32) / H) * rows
    uu, vv = np.meshgrid(u, v)

    col_idx = np.floor(uu).astype(np.int32) % cols
    row_idx = np.floor(vv).astype(np.int32) % rows
    uf = uu - np.floor(uu)
    vf = vv - np.floor(vv)

    # Crisp cylindrical barrel tile (筒瓦) + wide curved pan trough (板瓦)
    is_barrel = (uf >= 0.32) & (uf <= 0.68)
    barrel_prof = np.where(is_barrel, np.sqrt(np.clip(1.0 - ((uf - 0.50) / 0.18) ** 2, 0, 1)), 0.0)
    pan_u = np.where(uf < 0.32, uf / 0.32, (1.0 - uf) / 0.32)
    pan_prof = np.where(~is_barrel, 0.14 + 0.18 * (1.0 - np.sin(pan_u * math.pi * 0.5)), 0.0)
    height = np.where(is_barrel, 0.44 + 0.52 * barrel_prof, pan_prof)

    # Crisp step-down overlap lip at every tile course (vital for real ceramic look!)
    lip = np.exp(-((vf - 0.04) / 0.032) ** 2)
    height = height * (0.86 + 0.14 * (1.0 - vf)) - lip * 0.24

    # Strong individual tile kiln variation (never uniform CG gray!)
    tile_tone = rng.uniform(-18.0, 18.0, size=(rows, cols)).astype(np.float32)[row_idx, col_idx]
    tile_warm = rng.uniform(-7.0, 7.0, size=(rows, cols)).astype(np.float32)[row_idx, col_idx]

    weather = tileable_fbm(H, W, octaves=(6, 20, 64, 192), weights=(0.35, 0.30, 0.20, 0.15), seed=44)
    dust = np.clip((0.55 - height) * 1.45 * weather, 0, 1)
    lichen = np.clip((lip * 0.7 + (0.45 - height) * 0.5) * (weather - 0.60) * 3.8, 0, 1)

    r = 62 + tile_tone + tile_warm + (weather - 0.5) * 24 - lip * 26 + dust * 38 + lichen * 10
    g = 63 + tile_tone + (weather - 0.5) * 22 - lip * 26 + dust * 32 + lichen * 18
    b = 66 + tile_tone - tile_warm * 0.6 + (weather - 0.5) * 20 - lip * 24 + dust * 18 - lichen * 4

    save_rgb(np.stack([r, g, b], axis=-1), "qin_tile_albedo.png")
    save_gray((0.66 + dust * 0.24 + (1.0 - barrel_prof) * 0.08 + (weather - 0.5) * 0.16) * 255.0, "qin_tile_rough.png")
    save_gray(np.clip(height * 0.86 + (weather - 0.5) * 0.12, 0, 1) * 255.0, "qin_tile_bump.png")
    print("Generated Iter2 qin_tile PBR maps")


def gen_qin_meander_brick():
    """
    Weathered Qin Flagstone & Geometric Square Pavers — Iteration 2:
    Eliminates sterile checkerboard grid! Uses large varied-tone grey flagstones with
    dust-filled joints, chipped edges, subtle Qin geometric relief, and windblown loess drift.
    """
    H, W = 2048, 2048
    rng = np.random.default_rng(3033)
    tiles = 4
    ts = W // tiles

    relief_img = Image.new("L", (W, H), 178)
    draw = ImageDraw.Draw(relief_img)
    for ty in range(tiles):
        for tx in range(tiles):
            x0, y0 = tx * ts, ty * ts
            x1, y1 = x0 + ts - 1, y0 + ts - 1
            # Deep dusty mortar joint
            draw.rectangle([x0, y0, x1, y1], outline=24, width=12)
            # Subtle weathered inner border (less busy than a loud grid!)
            pad = 26
            draw.rectangle([x0 + pad, y0 + pad, x1 - pad, y1 - pad], outline=135, width=4)
            # Faint carved Qin geometric diamond motif
            cx, cy = x0 + ts // 2, y0 + ts // 2
            d = ts // 2 - 64
            draw.polygon([(cx, cy - d), (cx + d, cy), (cx, cy + d), (cx - d, cy)], outline=142, width=4)

    relief = np.asarray(relief_img.filter(ImageFilter.GaussianBlur(2.2)), dtype=np.float32) / 255.0

    bx = np.minimum(tiles - 1, np.arange(W) // ts)
    by = np.minimum(tiles - 1, np.arange(H) // ts)
    bxx, byy = np.meshgrid(bx, by)
    btone = rng.uniform(-16.0, 16.0, size=(tiles, tiles)).astype(np.float32)[byy, bxx]
    bwarm = rng.uniform(-6.0, 6.0, size=(tiles, tiles)).astype(np.float32)[byy, bxx]

    grime = tileable_fbm(H, W, octaves=(4, 12, 40, 128), weights=(0.38, 0.28, 0.20, 0.14), seed=55)
    dust_drift = np.clip((grime - 0.42) * 1.8, 0, 1)
    groove = np.clip((0.60 - relief) * 2.5, 0, 1)

    r = 98  + btone + bwarm + (grime - 0.5) * 32 + groove * 26 + dust_drift * 22 - (1.0 - relief) * 26
    g = 95  + btone + (grime - 0.5) * 28 + groove * 20 + dust_drift * 17 - (1.0 - relief) * 26
    b = 90  + btone - bwarm * 0.5 + (grime - 0.5) * 24 + groove * 10 + dust_drift * 8 - (1.0 - relief) * 24

    save_rgb(np.stack([r, g, b], axis=-1), "qin_brick_albedo.png")
    save_gray((0.68 + groove * 0.26 + dust_drift * 0.16 + (grime - 0.5) * 0.16) * 255.0, "qin_brick_rough.png")
    save_gray(np.clip(relief * 0.72 + (grime - 0.5) * 0.30, 0, 1) * 255.0, "qin_brick_bump.png")
    print("Generated Iter2 qin_brick PBR maps")


def gen_lacquer_woods():
    """
    Qin Aged Cinnabar Lacquer (朱红生漆) & Obsidian Black Lacquer (玄黑生漆) — Iteration 2:
    Authentic matte-satin aged wood lacquer (Roughness 0.45-0.70, ZERO chrome/plastic sheen!)
    with visible vertical timber grain & subtle lacquer age patina.
    """
    H, W = 1024, 1024
    grain_small = tileable_fbm(192, W, octaves=(10, 36, 112), weights=(0.45, 0.35, 0.20), seed=66)
    grain = np.asarray(
        Image.fromarray((grain_small * 255).astype(np.uint8)).resize((W, H), Image.Resampling.BILINEAR),
        dtype=np.float32
    ) / 255.0
    fine = tileable_fbm(H, W, octaves=(16, 48, 128), weights=(0.40, 0.35, 0.25), seed=67)
    wear = np.clip((fine - 0.58) * 2.8, 0, 1)

    # 1. Deep oxidized Qin Cinnabar Lacquer (朱红古漆)
    r = 78 + (grain - 0.5) * 26 - wear * 22 + (fine - 0.5) * 14
    g = 22 + (grain - 0.5) * 10 + wear * 8 + (fine - 0.5) * 8
    b = 18 + (grain - 0.5) * 8 + wear * 6 + (fine - 0.5) * 6
    save_rgb(np.stack([r, g, b], axis=-1), "qin_lacquer_red_albedo.png")
    save_gray((0.50 + wear * 0.26 + (grain - 0.5) * 0.16) * 255.0, "qin_lacquer_red_rough.png")
    save_gray((0.50 + (grain - 0.5) * 0.45 - wear * 0.22) * 255.0, "qin_lacquer_wood_bump.png")

    # 2. Qin Obsidian-Black Lacquer (玄黑古木 — matte-satin charcoal-umber timber, NOT metallic chrome!)
    br = 30 + (grain - 0.5) * 16 + wear * 18
    bg = 26 + (grain - 0.5) * 13 + wear * 14
    bb = 24 + (grain - 0.5) * 11 + wear * 10
    save_rgb(np.stack([br, bg, bb], axis=-1), "qin_lacquer_black_albedo.png")
    save_gray((0.54 + wear * 0.28 + (grain - 0.5) * 0.16) * 255.0, "qin_lacquer_black_rough.png")

    # 3. Raw aged dark cedar/nanmu beams & brackets
    tr = 58 + (grain - 0.5) * 28 + (fine - 0.5) * 14
    tg = 42 + (grain - 0.5) * 20 + (fine - 0.5) * 12
    tb = 30 + (grain - 0.5) * 14 + (fine - 0.5) * 10
    save_rgb(np.stack([tr, tg, tb], axis=-1), "qin_timber_albedo.png")
    save_gray((0.74 + (fine - 0.5) * 0.20) * 255.0, "qin_timber_rough.png")
    print("Generated Iter2 Qin lacquer & timber PBR maps")


def gen_cinnabar_floor():
    """Authentic Qin Xianyang Palace interior Dan-Di (朱红丹地) — rich matte-satin cinnabar floor."""
    H, W = 1024, 1024
    fbm1 = tileable_fbm(H, W, octaves=(4, 12, 36, 96), weights=(0.40, 0.28, 0.20, 0.12), seed=77)
    fbm2 = tileable_fbm(H, W, octaves=(16, 48, 128), weights=(0.35, 0.35, 0.30), seed=78)
    u = np.arange(W) % 256
    v = np.arange(H) % 256
    seam = ((u < 3) | (v < 3)).astype(np.float32)

    # Unmistakable deep oxidized Qin vermilion Dan-Di (matte-satin lime-cinnabar, NOT glossy plastic!)
    r = 104 + (fbm1 - 0.5) * 28 + (fbm2 - 0.5) * 16 - seam * 34
    g = 30  + (fbm1 - 0.5) * 12 + (fbm2 - 0.5) * 8  - seam * 14
    b = 24  + (fbm1 - 0.5) * 10 + (fbm2 - 0.5) * 6  - seam * 12
    save_rgb(np.stack([r, g, b], axis=-1), "qin_dandi_albedo.png")
    # Calibrated matte-satin (0.50 - 0.72) so oil lamps cast soft warm sheen without wet plastic hotspots!
    save_gray((0.56 + (fbm1 - 0.5) * 0.20 + seam * 0.26) * 255.0, "qin_dandi_rough.png")
    save_gray((0.55 + (fbm2 - 0.5) * 0.20 - seam * 0.38) * 255.0, "qin_dandi_bump.png")
    print("Generated Iter2 qin_dandi floor PBR maps")


def gen_qin_mural_frieze():
    """Authentic Xianyang Palace No. 3 style charcoal/cinnabar/ochre cloud-scroll & geometric mural."""
    H, W = 512, 2048
    img = Image.new("RGB", (W, H), (28, 25, 24))
    draw = ImageDraw.Draw(img)

    # Deep cinnabar & ochre architectural border bands
    draw.rectangle([0, 0, W, 38], fill=(96, 28, 22))
    draw.rectangle([0, 38, W, 52], fill=(154, 122, 74))
    draw.rectangle([0, H - 52, W, H - 38], fill=(154, 122, 74))
    draw.rectangle([0, H - 38, W, H], fill=(96, 28, 22))

    # Richer Qin flowing cloud-scroll (云气纹) & ceremonial chariot/geometric panels
    step = 256
    for x in range(0, W, step):
        cx = x + step // 2
        cy = H // 2
        # Framing vertical dividers
        draw.line([(x + 6, 56), (x + 6, H - 56)], fill=(132, 102, 64), width=5)
        # Interlocking Qin cloud volutes in ochre & cinnabar
        draw.arc([x + 26, 95, x + 130, 230], 180, 30, fill=(166, 130, 78), width=8)
        draw.arc([x + 95, 165, x + 225, 340], 0, 210, fill=(116, 36, 26), width=9)
        draw.arc([x + 40, 240, x + 170, 400], 150, 350, fill=(166, 130, 78), width=7)
        # Central stylized diamond medallion
        pts = [(cx, cy - 68), (cx + 44, cy), (cx, cy + 68), (cx - 44, cy)]
        draw.polygon(pts, fill=(84, 24, 20), outline=(172, 138, 86), width=5)

    arr = np.asarray(img, dtype=np.float32)
    age = tileable_fbm(H, W, octaves=(6, 20, 64), weights=(0.45, 0.35, 0.20), seed=88)
    arr = arr * (0.68 + 0.44 * age[:, :, None]) + (age[:, :, None] - 0.5) * 16.0
    save_rgb(arr, "qin_mural_frieze_albedo.png")
    print("Generated Iter2 qin_mural_frieze texture")


def gen_guanzhong_farmland():
    """
    Guanzhong Alluvial Plain Farmland Patchwork & Loess Terrain (关中阡陌农田与黄土原) — Iteration 2.
    Eliminates barren empty tan desert in aerial shots!
    """
    H, W = 2048, 2048
    rng = np.random.default_rng(4044)
    # Create authentic irregular ancient Chinese strip-fields (阡陌) patchwork
    field_img = Image.new("RGB", (W, H), (112, 98, 72))
    draw = ImageDraw.Draw(field_img)

    # Subdivide into irregular agricultural strips & paths
    y = 0
    while y < H:
        rh = int(rng.integers(90, 240))
        x = 0
        while x < W:
            rw = int(rng.integers(110, 310))
            # Natural autumn Guanzhong crop/soil palette (plowed loess, wheat stubble, dark loam, dry pasture)
            palettes = [
                (118, 102, 74),  # dry loess soil
                (92,  86,  62),  # muted autumn olive stubble
                (104, 88,  64),  # plowed brown earth
                (78,  80,  58),  # darker irrigated pasture
                (128, 112, 82),  # pale sun-baked fallow strip
                (84,  74,  54),  # rich dark river loam
            ]
            c = palettes[int(rng.integers(0, len(palettes)))]
            c = tuple(int(np.clip(v + rng.integers(-8, 9), 20, 220)) for v in c)
            draw.rectangle([x, y, min(W, x + rw), min(H, y + rh)], fill=c, outline=(68, 62, 46), width=3)
            # Subtle furrow lines inside field
            horiz = rng.random() > 0.5
            if horiz:
                for fy in range(y + 8, min(H, y + rh), 10):
                    draw.line([(x + 3, fy), (min(W, x + rw) - 3, fy)], fill=tuple(max(0, v - 10) for v in c), width=2)
            else:
                for fx in range(x + 8, min(W, x + rw), 10):
                    draw.line([(fx, y + 3), (fx, min(H, y + rh) - 3)], fill=tuple(max(0, v - 10) for v in c), width=2)
            x += rw
        y += rh

    arr = np.asarray(field_img.filter(ImageFilter.GaussianBlur(1.4)), dtype=np.float32)
    n1 = tileable_fbm(H, W, octaves=(4, 16, 48, 128), weights=(0.35, 0.30, 0.20, 0.15), seed=99)
    n2 = tileable_fbm(H, W, octaves=(24, 96, 256), weights=(0.4, 0.35, 0.25), seed=100)
    # Blend organic loess erosion noise so fields look ancient & natural, not crisp CAD rectangles
    arr = arr * (0.76 + 0.42 * n1[:, :, None]) + (n2[:, :, None] - 0.5) * 24.0
    save_rgb(arr, "guanzhong_ground_albedo.png")
    save_gray((0.90 + (n2 - 0.5) * 0.12) * 255.0, "guanzhong_ground_rough.png")
    save_gray((0.50 + (n1 - 0.5) * 0.45 + (n2 - 0.5) * 0.35) * 255.0, "guanzhong_ground_bump.png")
    print("Generated Iter2 Guanzhong farmland patchwork PBR maps")


def gen_modern_shaanxi_textures():
    """Authentic weathered Xi'an suburban rural brick, stained concrete plaster, and cracked asphalt."""
    H, W = 1024, 1024
    rng = np.random.default_rng(5055)

    # 1. Weathered Shaanxi Rural Brick Wall (red/grey kiln brick with mortar & soot)
    brick_img = Image.new("RGB", (W, H), (118, 114, 108))  # mortar color
    draw = ImageDraw.Draw(brick_img)
    bh, bw = 24, 64
    for row_i, y in enumerate(range(0, H, bh)):
        off = (bw // 2) if (row_i % 2 == 1) else 0
        for x in range(-off, W, bw):
            tone = int(rng.integers(-18, 19))
            r = int(np.clip(112 + tone, 40, 180))
            g = int(np.clip(74 + tone * 0.7, 30, 150))
            b = int(np.clip(62 + tone * 0.6, 25, 140))
            draw.rectangle([x + 2, y + 2, x + bw - 3, y + bh - 3], fill=(r, g, b))
    arr_b = np.asarray(brick_img, dtype=np.float32)
    grime = tileable_fbm(H, W, octaves=(6, 20, 64), weights=(0.45, 0.35, 0.20), seed=51)
    arr_b = arr_b * (0.72 + 0.42 * grime[:, :, None])
    save_rgb(arr_b, "modern_brick_albedo.png")
    save_gray((0.86 + (grime - 0.5) * 0.16) * 255.0, "modern_brick_rough.png")

    # 2. Stained Rural Grey-White Concrete Plaster (with rain streaks & damp bottom stains!)
    p_noise = tileable_fbm(H, W, octaves=(4, 16, 64, 160), weights=(0.35, 0.30, 0.20, 0.15), seed=52)
    streak = tileable_fbm(128, W, octaves=(12, 40), weights=(0.55, 0.45), seed=53)
    streak = np.asarray(Image.fromarray((streak * 255).astype(np.uint8)).resize((W, H), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    pr = 164 + (p_noise - 0.5) * 42 - np.clip(streak - 0.5, 0, 1) * 58
    pg = 160 + (p_noise - 0.5) * 40 - np.clip(streak - 0.5, 0, 1) * 56
    pb = 152 + (p_noise - 0.5) * 38 - np.clip(streak - 0.5, 0, 1) * 52
    save_rgb(np.stack([pr, pg, pb], axis=-1), "modern_plaster_albedo.png")

    # 3. Cracked Dusty Village Asphalt Road (with tire tracks & dust edges)
    an1 = tileable_fbm(H, W, octaves=(8, 32, 128, 320), weights=(0.25, 0.25, 0.25, 0.25), seed=54)
    u = np.linspace(0, 1, W)[None, :]
    # Subtle paler dusty shoulders near edges + darker worn tire ruts
    shoulder = np.clip((np.abs(u - 0.5) - 0.35) * 5.0, 0, 1)
    tire = np.exp(-((np.abs(u - 0.5) - 0.18) / 0.06) ** 2)
    ar = 58 + (an1 - 0.5) * 28 - tire * 14 + shoulder * 56
    ag = 58 + (an1 - 0.5) * 28 - tire * 14 + shoulder * 48
    ab = 60 + (an1 - 0.5) * 26 - tire * 13 + shoulder * 34
    save_rgb(np.stack([ar, ag, ab], axis=-1), "modern_asphalt_albedo.png")
    print("Generated Iter2 modern Shaanxi village PBR maps")


if __name__ == "__main__":
    gen_rammed_earth()
    gen_qin_roof_tiles()
    gen_qin_meander_brick()
    gen_lacquer_woods()
    gen_cinnabar_floor()
    gen_qin_mural_frieze()
    gen_guanzhong_farmland()
    gen_modern_shaanxi_textures()
    print("ALL_ITER2_TEXTURES_DONE:", OUT_DIR)
