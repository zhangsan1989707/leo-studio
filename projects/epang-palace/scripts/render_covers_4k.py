"""
Renders all 3 Ultra-HD 4K (3840x2160, 96 spp Cycles Metal GPU + OIDN) Hero Cover Images:
1. cover_01_ruins_vs_palace_4k.png  (Exact same lens/camera split-screen: Left=Present Ruins, Right=Reconstructed Palace)
2. cover_02_main_hall_lowangle_4k.png (Monumental Low-Angle Sovereign Front Hall)
3. cover_03_aerial_panorama_4k.png  (Epic Panoramic Aerial of Full 1270m Palace, Three-Sided Walls, Wei River & Fudao)
"""
import os
import sys
import time
import bpy

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(PROJECT_DIR, "renders", "covers")
os.makedirs(OUT_DIR, exist_ok=True)

scene = bpy.context.scene
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "METAL"
prefs.get_devices()
for d in prefs.devices:
    d.use = (d.type == "METAL")
scene.cycles.device = "GPU"
scene.cycles.samples = 96
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.018
scene.cycles.use_denoising = True
scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
scene.render.resolution_x = 3840
scene.render.resolution_y = 2160
scene.render.use_persistent_data = False

COVERS = [
    ("raw_cover01_ruins_4k.png",       "Cam_Cover_Split_Compare", 60,   "World_Modern_Overcast"),
    ("raw_cover01_palace_4k.png",      "Cam_Cover_Split_Compare", 500,  "World_GoldenHour_Haze"),
    ("cover_02_main_hall_lowangle_4k.png", "Cam_Cover_MainHall_Low", 1160, "World_GoldenHour_Haze"),
    ("cover_03_aerial_panorama_4k.png",    "Cam_Cover_Aerial_Full",  2040, "World_GoldenHour_Haze"),
]

t_all = time.time()
for fname, cname, frame, wname in COVERS:
    scene.world = bpy.data.worlds[wname]
    scene.camera = bpy.data.objects[cname]
    scene.frame_set(frame)
    scene.render.filepath = os.path.join(OUT_DIR, fname)
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"4K COVER RENDERED: {fname} in {time.time()-t0:.2f}s", flush=True)

print(f"ALL 4K COVERS DONE in {time.time()-t_all:.2f}s", flush=True)
