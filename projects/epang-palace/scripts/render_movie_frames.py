"""
Chunked, Crash-Proof, Resumable Cycles Metal GPU Flythrough Renderer for Epang Palace 90s 4K Movie.
Renders every Act in isolated constant-visibility chunks so Cycles Metal `use_persistent_data=True`
runs at peak Apple M5 Hardware Raytracing speed without BVH volume-toggle instability!

Usage:
  Blender --factory-startup --background epang_palace_master.blend --python render_movie_frames.py -- <chunk_id> [res_x] [res_y] [ext_spp] [int_spp]
Chunks:
  act1 : frames 1..132    (Modern Ruins, step=4)
  act2 : frames 134..296  (Time-Reversal Rise, step=2 for silky rise motion!)
  act35: frames 300..1300 (Gate -> Corridors -> Main Hall, step=4)
  act6 : frames 1306..1744(Interior Hall God-Rays & Silhouettes, step=6, higher spp!)
  act7 : frames 1748..2160(Grand Aerial & Wei River, step=4)
"""
import os
import sys
import time
import bpy

argv = sys.argv
args = argv[argv.index("--") + 1:] if "--" in argv else []
chunk = args[0] if len(args) > 0 else "act1"
res_x = int(args[1]) if len(args) > 1 else 1920
res_y = int(args[2]) if len(args) > 2 else 1080
ext_spp = int(args[3]) if len(args) > 3 else 14
int_spp = int(args[4]) if len(args) > 4 else 22

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(PROJECT_DIR, "renders", "frames_4k", chunk)
os.makedirs(OUT_DIR, exist_ok=True)

# Strictly visibility-pure chunk ranges (avoiding Metal persistent-data toggles at frames 130, 1300, 1751!)
CHUNKS = {
    "act1":  (list(range(1, 129, 6)),     ext_spp, True),   # 22 frames (strictly < 130, modern ruins only)
    "act2":  (list(range(130, 299, 3)),   ext_spp, False),  # 57 frames (time-reversal rise, persistent=False)
    "act35": (list(range(300, 1297, 6)),  ext_spp, True),   # 167 frames (strictly < 1300, exterior palace)
    "act6":  (list(range(1306, 1745, 8)), int_spp, True),   # 55 frames (strictly 1306..1745, interior vol ON)
    "act7":  (list(range(1752, 2161, 6)), ext_spp, True),   # 69 frames (strictly >= 1751, exterior aerial)
}

if chunk not in CHUNKS:
    raise ValueError(f"Unknown chunk {chunk}")

frames, spp, use_pers = CHUNKS[chunk]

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
scene.render.image_settings.compression = 15  # fast PNG save

t_chunk = time.time()
done = 0
for idx, f in enumerate(frames):
    out_p = os.path.join(OUT_DIR, f"f_{idx:04d}_src{f:04d}.png")
    if os.path.exists(out_p) and os.path.getsize(out_p) > 200_000:
        done += 1
        continue
    scene.frame_set(f)
    scene.render.filepath = out_p
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    dt = time.time() - t0
    done += 1
    if done % 10 == 0 or done == 1 or done == len(frames):
        elapsed = time.time() - t_chunk
        eta = (elapsed / done) * (len(frames) - done)
        print(f"[{chunk}] {done}/{len(frames)} (frame {f}) {dt:.2f}s | elapsed {elapsed/60:.1f}m | ETA {eta/60:.1f}m", flush=True)

print(f"CHUNK {chunk} COMPLETE: {len(frames)} frames in {(time.time()-t_chunk)/60:.2f}m", flush=True)
