"""
Multi-Angle Audit Keyframe Renderer (Iteration 2+): 7 shots including South Zhongnan axis check.
Safe persistent-data handling (disabled across volume visibility changes to prevent Metal BVH crashes).
"""
import os
import sys
import time
import bpy

argv = sys.argv
args = argv[argv.index("--") + 1:] if "--" in argv else []
iter_tag = args[0] if len(args) > 0 else "iter2"
samples = int(args[1]) if len(args) > 1 else 64
res_x = int(args[2]) if len(args) > 2 else 1920
res_y = int(args[3]) if len(args) > 3 else 1080

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(PROJECT_DIR, "renders", iter_tag)
os.makedirs(OUT_DIR, exist_ok=True)

scene = bpy.context.scene
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "METAL"
prefs.get_devices()
for d in prefs.devices:
    d.use = (d.type == "METAL")
scene.cycles.device = "GPU"
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.022
scene.cycles.use_denoising = True
scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
scene.render.resolution_x = res_x
scene.render.resolution_y = res_y
scene.render.use_persistent_data = False  # Prevents Blender 5.3 Metal crash when toggling volume objects

SHOTS = [
    ("01_modern_ruins.png",         "Cam_Audit_01_Ruins",    60,   "World_Modern_Overcast"),
    ("02_south_gate_que.png",       "Cam_Audit_02_GateQue",  460,  "World_GoldenHour_Haze"),
    ("03_corridor_pavilions.png",   "Cam_Audit_03_Corridor", 780,  "World_GoldenHour_Haze"),
    ("04_main_hall_lowangle.png",   "Cam_Audit_04_MainHall", 1160, "World_GoldenHour_Haze"),
    ("05_interior_silhouettes.png", "Cam_Audit_05_Interior", 1540, "World_GoldenHour_Haze"),
    ("06_aerial_wei_river.png",     "Cam_Audit_06_Aerial",   2040, "World_GoldenHour_Haze"),
    ("07_south_zhongnan_axis.png",  "Cam_Audit_07_Zhongnan", 500,  "World_GoldenHour_Haze"),
]

total_t0 = time.time()
for fname, cname, frame, wname in SHOTS:
    cam = bpy.data.objects.get(cname)
    if cam is None:
        print(f"MISSING CAMERA: {cname}")
        continue
    if wname in bpy.data.worlds:
        scene.world = bpy.data.worlds[wname]
    scene.camera = cam
    scene.frame_set(frame)
    # Higher samples on moody interior volumetric shot for crystal-clean denoised shadows!
    scene.cycles.samples = int(samples * 2.6) if "interior" in fname else samples
    out_path = os.path.join(OUT_DIR, fname)
    scene.render.filepath = out_path
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    dt = time.time() - t0
    print(f"RENDERED {fname} ({res_x}x{res_y} @ {scene.cycles.samples}spp) in {dt:.2f}s", flush=True)

print(f"AUDIT BATCH '{iter_tag}' DONE in {time.time()-total_t0:.2f}s -> {OUT_DIR}", flush=True)
