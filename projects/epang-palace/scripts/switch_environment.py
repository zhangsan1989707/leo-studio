#!/opt/homebrew/bin/python3.13
"""
CLI Environment, Weather & Camera Switcher for epang_palace_master.blend.
Allows instant 1-command switching of day/night lighting, weather, and camera angle
and optional test frame rendering.

Example:
  /opt/homebrew/bin/python3.13 projects/epang-palace/scripts/switch_environment.py \
      --world World_Night_Torches --camera Cam_Cover_MainHall_Low --frame 500 \
      --render out_night.png --samples 64
"""
import os
import sys
import argparse
import subprocess

BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MASTER_BLEND = os.path.join(PROJECT_DIR, "epang_palace_master.blend")

VALID_WORLDS = [
    "World_Master_Animated",
    "World_GoldenHour_Haze",
    "World_Modern_Overcast",
    "World_Dawn_Mist",
    "World_Noon_Clear",
    "World_Night_Torches",
    "World_Rain_Storm",
]

VALID_CAMERAS = [
    "Cam_Master_90s",
    "Cam_Cover_Split_Compare",
    "Cam_Cover_MainHall_Low",
    "Cam_Cover_Aerial_Full",
    "Cam_Audit_01_Ruins",
    "Cam_Audit_02_GateQue",
    "Cam_Audit_03_Corridor",
    "Cam_Audit_04_MainHall",
    "Cam_Audit_05_Interior",
    "Cam_Audit_06_Aerial",
    "Cam_Audit_07_Zhongnan",
]


def main():
    p = argparse.ArgumentParser(description="Switch day/night, weather, and camera in epang_palace_master.blend")
    p.add_argument("--world", choices=VALID_WORLDS, default="World_GoldenHour_Haze")
    p.add_argument("--camera", choices=VALID_CAMERAS, default="Cam_Cover_MainHall_Low")
    p.add_argument("--frame", type=int, default=500)
    p.add_argument("--save", action="store_true", help="Save switched state back into master .blend")
    p.add_argument("--render", type=str, default=None, help="Optional PNG path to render immediately")
    p.add_argument("--samples", type=int, default=64)
    p.add_argument("--res", type=str, default="1920x1080")
    args = p.parse_args()

    rx, ry = [int(v) for v in args.res.lower().split("x")]
    py_expr = f"""
import bpy
s = bpy.context.scene
s.world = bpy.data.worlds[{args.world!r}]
s.camera = bpy.data.objects[{args.camera!r}]
s.frame_set({args.frame})
if {args.save!r}:
    bpy.ops.wm.save_mainfile()
    print("Saved updated state to epang_palace_master.blend")
if {args.render!r}:
    s.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'METAL'; prefs.get_devices()
    for d in prefs.devices: d.use = (d.type == 'METAL')
    s.cycles.device = 'GPU'; s.cycles.samples = {args.samples}; s.cycles.use_denoising = True
    s.render.resolution_x = {rx}; s.render.resolution_y = {ry}
    s.render.filepath = {os.path.abspath(args.render) if args.render else ''!r}
    bpy.ops.render.render(write_still=True)
    print("Rendered:", s.render.filepath)
"""
    subprocess.run([BLENDER, "--factory-startup", "--background", MASTER_BLEND, "--python-expr", py_expr], check=True)


if __name__ == "__main__":
    main()
