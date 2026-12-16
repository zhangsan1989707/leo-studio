"""
Master Blender 5.3 Assembly Script for the Qin Dynasty Epang Palace Reconstruction.
Builds the entire 1:1 photorealistic world, packs all PBR textures, configures
Blender 5.3 Cycles Metal GPU + AgX + subtle filmic compositor, and saves
`projects/epang-palace/epang_palace_master.blend`.
"""
import os
import sys
import time
import bpy

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from build_materials import build_all_materials
from build_world_env import build_world_presets, configure_cycles_metal
from build_architecture import build_epang_palace
from build_modern_ruins import build_modern_ruins
from build_cameras_and_anim import build_cameras_and_animation


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def setup_compositor_53(scene):
    """
    Sets up Blender 5.3 Filmic Compositor:
    1. Physically calibrated Mist-Pass Aerial Perspective (instant noise-free Guanzhong atmospheric depth!)
    2. Subtle real-lens Fog Glow optical bloom on bright sunlight & firelight highlights only.
    Safely resets scene.compositing_node_group = None on any error so blank frames can NEVER occur.
    """
    try:
        # Enable Mist pass on active view layer & configure world mist depth (180m -> 4800m)
        for vl in scene.view_layers:
            vl.use_pass_mist = True
        for w in bpy.data.worlds:
            w.mist_settings.use_mist = True
            w.mist_settings.start = 160.0
            w.mist_settings.depth = 19000.0  # > 14.8km terrain radius -> ZERO peak/horizon clipping!
            w.mist_settings.falloff = "INVERSE_QUADRATIC"

        ng = bpy.data.node_groups.new("Epang_Filmic_Comp", "CompositorNodeTree")
        ng.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")

        rl = ng.nodes.new("CompositorNodeRLayers")
        rl.location = (-720, 0)

        # Mask ONLY infinite background sky (Mist >= 0.998) so mountains & 7km horizon dissolve smoothly!
        is_geom = ng.nodes.new("ShaderNodeMath")
        is_geom.operation = "LESS_THAN"
        is_geom.inputs[1].default_value = 0.998
        is_geom.location = (-460, -340)
        ng.links.new(rl.outputs["Mist"], is_geom.inputs[0])

        mist_masked = ng.nodes.new("ShaderNodeMath")
        mist_masked.operation = "MULTIPLY"
        mist_masked.location = (-260, -260)
        ng.links.new(rl.outputs["Mist"], mist_masked.inputs[0])
        ng.links.new(is_geom.outputs["Value"], mist_masked.inputs[1])

        mist_mul = ng.nodes.new("ShaderNodeMath")
        mist_mul.operation = "MULTIPLY"
        mist_mul.inputs[1].default_value = 0.56
        mist_mul.location = (-80, -260)
        ng.links.new(mist_masked.outputs["Value"], mist_mul.inputs[0])

        # Warm-gold atmospheric horizon haze matched directly to sky horizon color (erases any hard horizon seam!)
        mix_haze = ng.nodes.new("ShaderNodeMix")
        mix_haze.data_type = "RGBA"
        mix_haze.blend_type = "MIX"
        mix_haze.inputs["B"].default_value = (0.76, 0.68, 0.60, 1.0)
        mix_haze.location = (80, 0)
        ng.links.new(mist_mul.outputs["Value"], mix_haze.inputs["Factor"])
        ng.links.new(rl.outputs["Image"], mix_haze.inputs["A"])

        # Subtle real-lens Fog Glow bloom using Blender 5.3 socket inputs
        glare = ng.nodes.new("CompositorNodeGlare")
        glare.location = (180, 0)
        if "Type" in glare.inputs:
            glare.inputs["Type"].default_value = "Fog Glow"
        if "Quality" in glare.inputs:
            glare.inputs["Quality"].default_value = "High"
        if "Threshold" in glare.inputs:
            glare.inputs["Threshold"].default_value = 2.2
        if "Strength" in glare.inputs:
            glare.inputs["Strength"].default_value = 0.16
        if "Size" in glare.inputs:
            glare.inputs["Size"].default_value = 0.65

        go = ng.nodes.new("NodeGroupOutput")
        go.location = (460, 0)

        ng.links.new(mix_haze.outputs["Result"], glare.inputs["Image"])
        ng.links.new(glare.outputs["Image"], go.inputs["Image"])

        # Assign ONLY after full graph succeeds!
        scene.compositing_node_group = ng
        print("Blender 5.3 Filmic Compositor (Mist Aerial Haze + Fog Glow) configured successfully.")
    except Exception as e:
        scene.compositing_node_group = None
        print(f"Compositor skipped safely ({e}); using clean AgX direct output.")


def embed_switch_helper_text():
    """Embeds a convenient in-Blender Python script for 1-click camera/day-night/weather switching."""
    txt = bpy.data.texts.new("EPANG_SWITCH_ENV.py")
    txt.write('''"""
Epang Palace Quick Environment & Camera Switcher (Run inside Blender Text Editor).
Available World Presets:
  - World_Master_Animated   (Auto Modern -> Golden Hour across 90s animation)
  - World_GoldenHour_Haze   (Sunset Golden Hour, default ancient look)
  - World_Modern_Overcast   (Cool hazy Guanzhong autumn overcast for ruins)
  - World_Dawn_Mist         (Cool-warm sunrise mist)
  - World_Noon_Clear        (Bright midday sunlight)
  - World_Night_Torches     (Moonlit night with glowing interior/courtyard flames)
  - World_Rain_Storm        (Stormy overcast Qinling clouds)

Available Cameras:
  - Cam_Master_90s, Cam_Cover_Split_Compare, Cam_Cover_MainHall_Low,
    Cam_Cover_Aerial_Full, Cam_Audit_01_Ruins .. Cam_Audit_06_Aerial
"""
import bpy

def switch_env(world_name="World_GoldenHour_Haze", cam_name="Cam_Master_90s", frame=None):
    scene = bpy.context.scene
    if world_name in bpy.data.worlds:
        scene.world = bpy.data.worlds[world_name]
    if cam_name in bpy.data.objects:
        scene.camera = bpy.data.objects[cam_name]
    if frame is not None:
        scene.frame_set(frame)
    print(f"Switched to World={scene.world.name}, Camera={scene.camera.name}, Frame={scene.frame_current}")

# Example usage:
# switch_env("World_Dawn_Mist", "Cam_Cover_MainHall_Low", frame=500)
''')


def main():
    t0 = time.time()
    clear_scene()
    scene = bpy.context.scene

    print("[1/6] Configuring Cycles Metal GPU & AgX...")
    configure_cycles_metal(scene, samples=64, res_x=1920, res_y=1080, use_denoising=True)

    print("[2/6] Building photorealistic Qin Dynasty PBR material library...")
    mats = build_all_materials()

    print("[3/6] Building switchable day/night & weather physical worlds...")
    build_world_presets(scene)

    print("[4/6] Constructing 1:1 scale Epang Palace (1270m x 426m) & Guanzhong landscape...")
    palace_cols = build_epang_palace(mats)

    print("[5/6] Constructing present-day Xi'an ruins mound & village...")
    col_mod = build_modern_ruins(mats)

    print("[6/6] Building 90s cinematic camera, time-reversal animation & standalone cameras...")
    build_cameras_and_animation(scene, col_mod, palace_cols)

    setup_compositor_53(scene)
    embed_switch_helper_text()

    # Set default viewport frame to 500 (Reconstructed Palace Golden Hour) so opening .blend shows the full palace!
    scene.frame_set(500)

    # Pack all external PBR textures so the .blend is 100% portable & self-contained
    try:
        bpy.ops.file.pack_all()
    except Exception as e:
        print("Pack note:", e)

    out_blend = os.path.join(PROJECT_DIR, "epang_palace_master.blend")
    bpy.ops.wm.save_as_mainfile(filepath=out_blend, compress=True)
    print(f"MASTER BLEND SAVED: {out_blend} ({os.path.getsize(out_blend)/1024/1024:.2f} MB) in {time.time()-t0:.2f}s")


if __name__ == "__main__":
    main()
