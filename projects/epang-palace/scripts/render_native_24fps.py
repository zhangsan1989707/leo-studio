"""
Native 24fps (2160 frames, step=1) Cycles Metal GPU Renderer for Epang Palace 90s 4K Movie.
- Eliminates ALL optical-flow ghosting & water-ripple artifacts by rendering every frame natively.
- Automatically reuses all ~370 existing valid Cycles frames from renders/frames_4k/*/f_*_srcXXXX.png
  so zero prior GPU work is wasted.
- Strictly splits into 5 visibility-pure chunks (avoiding Metal persistent-data toggles at f130, f1300, f1751).
- 100% resumable: skips any existing valid PNG (>200KB) in renders/frames_native24/.

Usage:
  /Applications/Blender.app/Contents/MacOS/Blender --factory-startup --background \
    epang_palace_master.blend --python scripts/render_native_24fps.py -- <chunk_id> [res_x] [res_y] [ext_spp] [int_spp]
"""
import os
import sys
import glob
import time
import shutil
import bpy

argv = sys.argv
args = argv[argv.index("--") + 1:] if "--" in argv else []
chunk = args[0] if len(args) > 0 else "act1"
res_x = int(args[1]) if len(args) > 1 else 1920
res_y = int(args[2]) if len(args) > 2 else 1080
ext_spp = int(args[3]) if len(args) > 3 else 14
int_spp = int(args[4]) if len(args) > 4 else 22

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD_FRAMES_ROOT = os.path.join(PROJECT_DIR, "renders", "frames_4k")
OUT_DIR = os.path.join(PROJECT_DIR, "renders", "frames_native24")
os.makedirs(OUT_DIR, exist_ok=True)

# Exact 2160 frames (1..2160) partitioned into strictly visibility-pure chunks:
#   - Modern ruins / palace rise toggles happen in frames 130..195 -> act2 uses persistent_data=False
#   - Interior volume box toggles ON at frame 1300 and OFF at frame 1751 -> act6 is strictly 1300..1750
CHUNKS = {
    "act1":  (list(range(1, 130)),     ext_spp, True),   # 129 frames (1..129, modern ruins only)
    "act2":  (list(range(130, 299)),   ext_spp, False),  # 169 frames (130..298, rise toggles, pers=False)
    "act35": (list(range(299, 1300)),  ext_spp, True),   # 1001 frames (299..1299, exterior palace)
    "act6":  (list(range(1300, 1751)), int_spp, True),   # 451 frames (1300..1750, interior vol ON)
    "act7":  (list(range(1751, 2161)), ext_spp, True),   # 410 frames (1751..2160, exterior aerial)
}

if chunk not in CHUNKS:
    raise ValueError(f"Unknown chunk '{chunk}'. Expected one of: {list(CHUNKS.keys())}")

frames, spp, use_pers = CHUNKS[chunk]

# Build lookup table of already-rendered frames from renders/frames_4k/*/f_*_srcXXXX.png
existing_by_src = {}
for p in glob.glob(os.path.join(OLD_FRAMES_ROOT, "act*", "f_*_src*.png")):
    if os.path.getsize(p) > 200_000:
        base = os.path.basename(p)
        try:
            src_num = int(base.split("_src")[1].split(".")[0])
            existing_by_src[src_num] = p
        except (IndexError, ValueError):
            pass

# Pre-populate OUT_DIR by copying any matching existing frames for this chunk
reused = 0
for f in frames:
    out_p = os.path.join(OUT_DIR, f"frame_{f:04d}.png")
    if os.path.exists(out_p) and os.path.getsize(out_p) > 200_000:
        continue
    if f in existing_by_src:
        shutil.copy2(existing_by_src[f], out_p)
        reused += 1

if reused:
    print(f"[{chunk}] Reused {reused} existing Cycles frames from renders/frames_4k/", flush=True)

# Configure Cycles Metal GPU
scene = bpy.context.scene
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "METAL"
prefs.get_devices()
for d in prefs.devices:
    d.use = (d.type == "METAL")
scene.cycles.device = "GPU"
scene.cycles.samples = spp
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.035
scene.cycles.adaptive_min_samples = min(8, spp)
scene.cycles.use_denoising = True
scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2
scene.cycles.transmission_bounces = 2
scene.cycles.transparent_max_bounces = 4
scene.cycles.volume_bounces = 0
scene.cycles.volume_step_rate = 3.0
scene.cycles.volume_max_steps = 48
scene.render.resolution_x = res_x
scene.render.resolution_y = res_y
scene.render.use_persistent_data = use_pers
scene.camera = bpy.data.objects["Cam_Master_90s"]
scene.world = bpy.data.worlds["World_Master_Animated"]
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.compression = 15

todo = [f for f in frames if not (os.path.exists(os.path.join(OUT_DIR, f"frame_{f:04d}.png")) and os.path.getsize(os.path.join(OUT_DIR, f"frame_{f:04d}.png")) > 200_000)]
print(f"[{chunk}] Total={len(frames)} | Already ready={len(frames)-len(todo)} | To render={len(todo)} (spp={spp}, pers={use_pers})", flush=True)

t_chunk = time.time()
rendered = 0
for f in todo:
    out_p = os.path.join(OUT_DIR, f"frame_{f:04d}.png")
    scene.frame_set(f)
    scene.render.filepath = out_p
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    dt = time.time() - t0
    rendered += 1
    if rendered == 1 or rendered % 20 == 0 or rendered == len(todo):
        elapsed = time.time() - t_chunk
        eta = (elapsed / rendered) * (len(todo) - rendered)
        print(f"[{chunk}] {rendered}/{len(todo)} (frame {f:04d}) {dt:.2f}s | elapsed {elapsed/60:.1f}m | ETA {eta/60:.1f}m", flush=True)

print(f"CHUNK {chunk} COMPLETE: {len(frames)}/total ({rendered} newly rendered) in {(time.time()-t_chunk)/60:.2f}m", flush=True)
