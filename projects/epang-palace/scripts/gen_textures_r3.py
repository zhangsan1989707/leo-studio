#!/opt/homebrew/bin/python3.13
"""
Round 3 Photorealistic Asset Texture Bakery (NumPy + Pillow):
Adds:
- 4K Equirectangular Photographic Cloud Sky Panoramas (Golden Hour + Xi'an Autumn Overcast)
- True Botanical RGBA Alpha-Mapped Foliage Cards (Chinese Cypress, Autumn Poplar/Scrub, Dry Grass)
- Authentic Qin Bronze Pan-Chi / Cord Relief Bump Map (蟠螭纹/弦纹)
- Completely rebuilt Organic Eroded Guanzhong Valley & Loess Terrain Map (ZERO pastel checkerboard!)
- Refined anti-moire Charcoal Clay Roof Tiles & Stratified Rammed Earth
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


def save_rgba(arr, name):
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    Image.fromarray(arr, mode="RGBA").save(os.path.join(OUT_DIR, name), optimize=True)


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


def gen_cloud_skies():
    """
    Generates 2048x1024 Equirectangular Sky Panoramas with physically perspective-compressed
    multi-layer stratocumulus & cirrus clouds + golden-hour Mie sun scattering!
    Eliminates blank cloudless CG skies across ALL exterior frames!
    """
    H, W = 1024, 2048
    # Equirectangular spherical coordinates: u -> azimuth [0, 2pi], v -> elevation [pi/2 .. -pi/2]
    u = np.linspace(0.0, 2.0 * math.pi, W, endpoint=False)[None, :]
    v = np.linspace(math.pi * 0.5, -math.pi * 0.5, H)[:, None]  # top = zenith (+pi/2), mid = horizon (0)
    sin_el = np.sin(v)
    cos_el = np.cos(v)

    # Direction unit vectors on sky dome
    dx = cos_el * np.cos(u)
    dy = cos_el * np.sin(u)
    dz = sin_el

    # Perspective projection onto horizontal cloud deck (creates authentic horizon cloud compression!)
    z_clamped = np.maximum(0.045, dz)
    px = dx / z_clamped
    py = dy / z_clamped

    # Sample tileable noise on projected cloud coordinates via fast bilinear indexing
    noise_base = tileable_fbm(512, 512, octaves=(4, 10, 24, 64, 128), weights=(0.38, 0.26, 0.18, 0.11, 0.07), seed=701)
    noise_wisp = tileable_fbm(512, 512, octaves=(8, 24, 72, 160), weights=(0.30, 0.30, 0.25, 0.15), seed=702)

    def sample_cloud(cx, cy, scale, n_img):
        N = n_img.shape[0]
        ix = np.floor(cx * scale * N).astype(np.int64) % N
        iy = np.floor(cy * scale * N).astype(np.int64) % N
        return n_img[iy, ix]

    # Warp cloud coordinates for realistic wind-sheared stratocumulus & wispy cirrus!
    w_x = sample_cloud(px, py, 0.08, noise_wisp)
    w_y = sample_cloud(px + 3.7, py + 1.9, 0.08, noise_wisp)
    c1 = sample_cloud(px + (w_x - 0.5) * 1.4, py + (w_y - 0.5) * 1.4, 0.12, noise_base)
    c2 = sample_cloud(px * 1.8 - 2.1, py * 0.9 + 4.3, 0.18, noise_wisp)
    cloud_raw = 0.68 * c1 + 0.32 * c2

    # Fade clouds gracefully right down into horizon mist band (dz in [0.01 .. 0.18])
    hor_fade = np.clip((dz - 0.008) / 0.18, 0.0, 1.0)
    above_hor = (dz > 0.0).astype(np.float32)

    # --- 1. RADIANT PHYSICAL-MATCH GOLDEN HOUR SKY WITH CRISP GOLDEN CLOUDS (ZERO mauve/brown band!) ---
    s_el = math.radians(11.5)
    s_az = math.radians(122.0 + 90.0)
    sx, sy, sz = math.cos(s_el) * math.cos(s_az), math.cos(s_el) * math.sin(s_az), math.sin(s_el)
    cos_sun = np.clip(dx * sx + dy * sy + dz * sz, -1.0, 1.0)
    sun_glow = np.power(np.maximum(0.0, cos_sun), 5.0) * 0.65 + np.power(np.maximum(0.0, cos_sun), 36.0) * 0.90

    # Smooth luminous horizon glow extending cleanly down to dz = -0.18 (ZERO dark brown horizon cutoff band!)
    dz_pos = np.maximum(0.0, dz)
    t_zen = np.power(dz_pos, 0.42)
    sky_r = (242 * (1 - t_zen) + 52  * t_zen) + sun_glow * 55
    sky_g = (212 * (1 - t_zen) + 110 * t_zen) + sun_glow * 38
    sky_b = (176 * (1 - t_zen) + 186 * t_zen) + sun_glow * 12

    # Natural neutral-blue cloud bellies (G > R, B > G -> ZERO purple/mauve!) + bright cream-gold sunlit rims!
    c_den = np.clip((cloud_raw - 0.46) * 2.6, 0.0, 1.0) * hor_fade * above_hor
    c_thick = np.clip((cloud_raw - 0.56) * 2.8, 0.0, 1.0)
    rim = np.clip((1.0 - c_thick) * (0.55 + 0.80 * sun_glow), 0.0, 1.0)

    cl_r = 148 * c_thick + 255 * rim + (1 - c_thick - rim * 0.55) * 224
    cl_g = 158 * c_thick + 236 * rim + (1 - c_thick - rim * 0.55) * 212
    cl_b = 176 * c_thick + 198 * rim + (1 - c_thick - rim * 0.55) * 200

    # Smooth horizon-matched earth blend below dz = -0.15 so aerial horizons NEVER show a dark strip!
    below_t = np.clip((-dz - 0.02) / 0.22, 0.0, 1.0)
    hor_r, hor_g, hor_b = 226.0, 202.0, 174.0
    out_r = np.where(dz >= 0, sky_r * (1 - c_den * 0.78) + cl_r * (c_den * 0.78), hor_r * (1 - below_t) + 150.0 * below_t)
    out_g = np.where(dz >= 0, sky_g * (1 - c_den * 0.78) + cl_g * (c_den * 0.78), hor_g * (1 - below_t) + 136.0 * below_t)
    out_b = np.where(dz >= 0, sky_b * (1 - c_den * 0.78) + cl_b * (c_den * 0.78), hor_b * (1 - below_t) + 118.0 * below_t)
    save_rgb(np.stack([out_r, out_g, out_b], axis=-1), "sky_golden_clouds.png")

    # --- 2. MODERN XI'AN AUTUMN OVERCAST LAYERED CLOUD SKY (smooth luminous horizon, ZERO dark band!) ---
    t_ov = np.power(dz_pos, 0.45)
    os_r = 216 * (1 - t_ov) + 150 * t_ov
    os_g = 220 * (1 - t_ov) + 162 * t_ov
    os_b = 224 * (1 - t_ov) + 178 * t_ov

    ov_den = np.clip((cloud_raw - 0.32) * 2.0, 0.0, 1.0) * hor_fade * above_hor
    ov_dark = np.clip((cloud_raw - 0.50) * 2.4, 0.0, 1.0)
    ocl_r = 226 * (1 - ov_dark * 0.34)
    ocl_g = 228 * (1 - ov_dark * 0.32)
    ocl_b = 232 * (1 - ov_dark * 0.28)

    or_r = np.where(dz >= 0, os_r * (1 - ov_den * 0.80) + ocl_r * (ov_den * 0.80), 205.0 * (1 - below_t) + 138.0 * below_t)
    or_g = np.where(dz >= 0, os_g * (1 - ov_den * 0.80) + ocl_g * (ov_den * 0.80), 208.0 * (1 - below_t) + 134.0 * below_t)
    or_b = np.where(dz >= 0, os_b * (1 - ov_den * 0.80) + ocl_b * (ov_den * 0.80), 210.0 * (1 - below_t) + 126.0 * below_t)
    save_rgb(np.stack([or_r, or_g, or_b], axis=-1), "sky_overcast_clouds.png")
    print("Generated 2K equirectangular cloud sky panoramas")


def gen_botanical_alpha_cards():
    """
    Generates crisp RGBA botanical foliage & grass alpha cards so trees and shrubs look like
    real branching leaves/needles — completely eradicating Play-Doh icosphere blob trees!
    """
    rng = np.random.default_rng(8088)

    # --- 1. CHINESE CYPRESS / PINE FROND SPRAY CARD (古柏松枝 RGBA) ---
    S = 1024
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Central woody branch stem & branching twigs
    draw.line([(S // 2, S - 20), (S // 2, 140)], fill=(54, 42, 30, 255), width=18)
    branches = []
    for i in range(16):
        t = 0.14 + (i / 16.0) * 0.78
        y0 = int(S * (1.0 - t))
        side = -1 if i % 2 == 0 else 1
        blen = int(S * (0.42 - t * 0.24) * rng.uniform(0.85, 1.15))
        x1 = S // 2 + side * blen
        y1 = y0 - int(blen * rng.uniform(0.32, 0.58))
        draw.line([(S // 2, y0), (x1, y1)], fill=(58, 46, 32, 255), width=max(5, int(12 * (1 - t * 0.5))))
        branches.append((S // 2, y0, x1, y1))

    # Draw hundreds of fine overlapping cypress scale-leaf sprays & pine needle fans!
    for x0, y0, x1, y1 in branches:
        for k in range(28):
            u = rng.uniform(0.10, 1.05)
            cx = int(x0 + (x1 - x0) * u + rng.uniform(-32, 32))
            cy = int(y0 + (y1 - y0) * u + rng.uniform(-28, 28))
            # Fan of 7 slender serrated cypress needles per cluster
            for _ in range(7):
                ang = rng.uniform(-math.pi, math.pi)
                r_len = rng.uniform(22, 54)
                ex = int(cx + math.cos(ang) * r_len)
                ey = int(cy + math.sin(ang) * r_len)
                # Muted natural northern-China ancient cypress olive/pine green (NEVER neon!)
                g_val = int(rng.integers(58, 104))
                r_val = int(g_val * rng.uniform(0.58, 0.78))
                b_val = int(g_val * rng.uniform(0.42, 0.58))
                draw.line([(cx, cy), (ex, ey)], fill=(r_val, g_val, b_val, 255), width=int(rng.integers(4, 9)))

    # Top apex frond crown
    for _ in range(90):
        cx = int(S // 2 + rng.uniform(-110, 110))
        cy = int(rng.uniform(75, 250))
        ang = rng.uniform(-math.pi, math.pi)
        r_len = rng.uniform(22, 48)
        g_val = int(rng.integers(64, 108))
        draw.line([(cx, cy), (int(cx + math.cos(ang) * r_len), int(cy + math.sin(ang) * r_len))],
                  fill=(int(g_val * 0.66), g_val, int(g_val * 0.48), 255), width=6)

    img.save(os.path.join(OUT_DIR, "foliage_cypress_rgba.png"))

    # --- 2. AUTUMN POPLAR / DRY SCRUB TWIGS & LEAVES CARD (关中秋杨/枯灌 RGBA) ---
    img2 = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw2 = ImageDraw.Draw(img2)
    draw2.line([(S // 2, S - 15), (S // 2, 120)], fill=(78, 68, 56, 255), width=14)
    twigs = []
    for i in range(14):
        t = 0.16 + (i / 14.0) * 0.76
        y0 = int(S * (1.0 - t))
        side = -1 if i % 2 == 0 else 1
        blen = int(S * (0.40 - t * 0.20) * rng.uniform(0.8, 1.15))
        x1 = S // 2 + side * blen
        y1 = y0 - int(blen * rng.uniform(0.45, 0.80))
        draw2.line([(S // 2, y0), (x1, y1)], fill=(82, 72, 60, 255), width=max(4, int(9 * (1 - t * 0.4))))
        twigs.append((S // 2, y0, x1, y1))

    # Sparse late-autumn dry ochre/olive-brown leaves clinging to twigs (documentary autumn Shaanxi!)
    for x0, y0, x1, y1 in twigs:
        for _ in range(38):
            u = rng.uniform(0.15, 1.05)
            lx = int(x0 + (x1 - x0) * u + rng.uniform(-38, 38))
            ly = int(y0 + (y1 - y0) * u + rng.uniform(-34, 34))
            rx, ry = int(rng.integers(10, 22)), int(rng.integers(7, 16))
            pal = [(128, 102, 54), (108, 88, 48), (88, 92, 52), (138, 114, 62), (96, 76, 46)]
            col = pal[int(rng.integers(0, len(pal)))]
            draw2.ellipse([lx - rx, ly - ry, lx + rx, ly + ry], fill=col + (255,))
    img2.save(os.path.join(OUT_DIR, "foliage_autumn_rgba.png"))

    # --- 3. WISPY GUANZHONG DRY AUTUMN GRASS TUFT CARD (荒草丛 RGBA) ---
    img3 = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw3 = ImageDraw.Draw(img3)
    for _ in range(140):
        bx = int(S * rng.uniform(0.14, 0.86))
        by = S - 8
        h_bl = rng.uniform(0.32, 0.90) * S
        bend = rng.uniform(-0.32, 0.32) * S
        pal_g = [(126, 108, 66), (104, 92, 56), (142, 124, 78), (88, 88, 54), (112, 94, 58)]
        col = pal_g[int(rng.integers(0, len(pal_g)))]
        pts = []
        for s in range(7):
            ft = s / 6.0
            px = int(bx + bend * (ft ** 1.7))
            py = int(by - h_bl * ft)
            pts.append((px, py))
        draw3.line(pts, fill=col + (255,), width=int(rng.integers(5, 11)))
    img3.save(os.path.join(OUT_DIR, "grass_clump_rgba.png"))
    print("Generated botanical RGBA alpha foliage & grass cards")


def gen_bronze_taotie_bump():
    """Authentic Qin/Warring-States coiled dragon/cloud relief & cord bands (蟠螭纹/弦纹) for bronze Ding."""
    H, W = 1024, 1024
    img = Image.new("L", (W, H), 120)
    draw = ImageDraw.Draw(img)
    # Horizontal decorative frieze registers
    for y_band in (180, 460, 740):
        draw.rectangle([0, y_band - 14, W, y_band + 14], fill=215)
        draw.rectangle([0, y_band + 18, W, y_band + 26], fill=60)
    # Intricate repeating Qin coiled cloud / Pan-Chi spiral relief between bands
    for row_y in (310, 600):
        for x in range(0, W, 64):
            draw.arc([x + 4, row_y - 42, x + 56, row_y + 10], 0, 290, fill=210, width=7)
            draw.arc([x + 16, row_y - 10, x + 68, row_y + 42], 180, 110, fill=200, width=7)
            draw.rectangle([x + 26, row_y - 6, x + 38, row_y + 6], fill=190)
    img = img.filter(ImageFilter.GaussianBlur(1.2))
    img.save(os.path.join(OUT_DIR, "bronze_taotie_bump.png"))
    print("Generated Qin bronze Pan-Chi relief bump map")


def gen_organic_guanzhong_terrain():
    """
    COMPLETELY REBUILT Organic Eroded Guanzhong Valley & Loess Plain Map (Round 3):
    ZERO pastel checkerboard squares! Uses domain-warped organic watershed soil tones,
    subtle irregular ancient agricultural terraces, dark alluvial loam, and loess gullies.
    """
    H, W = 2048, 2048
    n_warp1 = tileable_fbm(H, W, octaves=(3, 8, 24), weights=(0.55, 0.30, 0.15), seed=901)
    n_warp2 = tileable_fbm(H, W, octaves=(3, 8, 24), weights=(0.55, 0.30, 0.15), seed=902)
    n_macro = tileable_fbm(H, W, octaves=(4, 12, 36, 96), weights=(0.38, 0.28, 0.20, 0.14), seed=903)
    n_micro = tileable_fbm(H, W, octaves=(24, 80, 220), weights=(0.35, 0.35, 0.30), seed=904)

    # Organic domain-warped contour terraces (like real Guanzhong loess terraces seen from 300m drone!)
    y, x = np.mgrid[0:H, 0:W].astype(np.float32) / float(H)
    wx = x + (n_warp1 - 0.5) * 0.28
    wy = y + (n_warp2 - 0.5) * 0.28

    # Subtle irregular elongated field contours (heavily muted & natural earthy tones, ZERO pink/pastel!)
    strip = np.sin(wx * math.pi * 14.0 + np.sin(wy * math.pi * 6.0) * 1.6) * 0.5 + 0.5
    cross = np.cos(wy * math.pi * 10.0 + np.cos(wx * math.pi * 5.0) * 1.4) * 0.5 + 0.5
    terrace_var = (strip * 0.55 + cross * 0.45)

    # Rich satellite-scale Guanzhong valley floor: organic patchwork earth, dark cultivated loam, dry scrub & dirt trails
    veg_mask = np.clip((n_macro * 0.65 + terrace_var * 0.35 - 0.32) * 2.6, 0.0, 1.0)
    gully = np.exp(-(((n_warp1 - 0.5) / 0.045) ** 2)) * 0.65

    soil_r = 104 + (terrace_var - 0.5) * 34 + (n_micro - 0.5) * 30
    soil_g = 89  + (terrace_var - 0.5) * 28 + (n_micro - 0.5) * 26
    soil_b = 64  + (terrace_var - 0.5) * 18 + (n_micro - 0.5) * 18

    veg_r = 56 + (n_micro - 0.5) * 22
    veg_g = 64 + (n_micro - 0.5) * 22
    veg_b = 42 + (n_micro - 0.5) * 14

    r = soil_r * (1 - veg_mask) + veg_r * veg_mask - gully * 28
    g = soil_g * (1 - veg_mask) + veg_g * veg_mask - gully * 25
    b = soil_b * (1 - veg_mask) + veg_b * veg_mask - gully * 18

    save_rgb(np.stack([r, g, b], axis=-1), "guanzhong_ground_albedo.png")
    save_gray((0.92 + (n_micro - 0.5) * 0.12) * 255.0, "guanzhong_ground_rough.png")
    save_gray((0.52 + (n_macro - 0.5) * 0.42 + (n_micro - 0.5) * 0.36 - gully * 0.35) * 255.0, "guanzhong_ground_bump.png")
    print("Generated Round 3 organic eroded Guanzhong terrain PBR maps")


def gen_dark_charcoal_roof_tiles():
    """Refined anti-moire deep charcoal-slate Qin roof tiles (consistent tone under grazing sun!)."""
    H, W = 2048, 2048
    rng = np.random.default_rng(2029)
    cols, rows = 20, 16
    u = (np.arange(W, dtype=np.float32) / W) * cols
    v = (np.arange(H, dtype=np.float32) / H) * rows
    uu, vv = np.meshgrid(u, v)
    col_idx = np.floor(uu).astype(np.int32) % cols
    row_idx = np.floor(vv).astype(np.int32) % rows
    uf = uu - np.floor(uu)
    vf = vv - np.floor(vv)

    is_barrel = (uf >= 0.32) & (uf <= 0.68)
    barrel_prof = np.where(is_barrel, np.sqrt(np.clip(1.0 - ((uf - 0.50) / 0.18) ** 2, 0, 1)), 0.0)
    pan_u = np.where(uf < 0.32, uf / 0.32, (1.0 - uf) / 0.32)
    pan_prof = np.where(~is_barrel, 0.14 + 0.18 * (1.0 - np.sin(pan_u * math.pi * 0.5)), 0.0)
    height = np.where(is_barrel, 0.44 + 0.52 * barrel_prof, pan_prof)
    lip = np.exp(-((vf - 0.04) / 0.032) ** 2)
    height = height * (0.86 + 0.14 * (1.0 - vf)) - lip * 0.24

    tile_tone = rng.uniform(-14.0, 14.0, size=(rows, cols)).astype(np.float32)[row_idx, col_idx]
    weather = tileable_fbm(H, W, octaves=(6, 20, 64, 192), weights=(0.35, 0.30, 0.20, 0.15), seed=44)
    # Keep dust restrained so sunlit grazing slopes stay authentically charcoal-slate, NOT beige!
    dust = np.clip((0.42 - height) * 1.15 * weather, 0, 1)

    r = 52 + tile_tone + (weather - 0.5) * 20 - lip * 22 + dust * 22
    g = 54 + tile_tone + (weather - 0.5) * 18 - lip * 22 + dust * 19
    b = 58 + tile_tone + (weather - 0.5) * 18 - lip * 20 + dust * 11

    save_rgb(np.stack([r, g, b], axis=-1), "qin_tile_albedo.png")
    save_gray((0.76 + dust * 0.18 + (1.0 - barrel_prof) * 0.06 + (weather - 0.5) * 0.12) * 255.0, "qin_tile_rough.png")
    save_gray(np.clip(height * 0.86 + (weather - 0.5) * 0.12, 0, 1) * 255.0, "qin_tile_bump.png")
    print("Generated Round 3 anti-moire charcoal Qin roof tiles")


if __name__ == "__main__":
    gen_cloud_skies()
    gen_botanical_alpha_cards()
    gen_bronze_taotie_bump()
    gen_organic_guanzhong_terrain()
    gen_dark_charcoal_roof_tiles()
    print("ROUND3_TEXTURES_DONE:", OUT_DIR)
