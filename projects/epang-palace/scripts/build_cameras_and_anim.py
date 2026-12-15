"""
90-Second (2160 frames @ 24fps) Cinematic Flythrough Camera Rig,
Time-Reversal Architectural Rise Animation, Camera Breathing & Upgraded Cinema Audit/Cover Cameras (Iter 2).
"""
import math
import bpy
from mathutils import Vector


def _ensure_collection(name):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def _set_bezier_handles(action):
    if not action:
        return
    fcurves = []
    if hasattr(action, "fcurves"):
        fcurves = list(action.fcurves)
    elif hasattr(action, "layers"):
        for layer in action.layers:
            for strip in layer.strips:
                for bag in getattr(strip, "channelbags", []):
                    fcurves.extend(list(bag.fcurves))
    for fc in fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.handle_left_type = "AUTO_CLAMPED"
            kp.handle_right_type = "AUTO_CLAMPED"


def _add_camera(name, loc, target, lens=35.0, fstop=5.6, clip_end=28000.0, col=None):
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.25
    cam_data.clip_end = clip_end
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = max(4.0, (Vector(target) - Vector(loc)).length)
    cam_data.dof.aperture_fstop = fstop

    cam_obj = bpy.data.objects.new(name, cam_data)
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    if col is not None:
        col.objects.link(cam_obj)
    else:
        bpy.context.scene.collection.objects.link(cam_obj)
    return cam_obj


def setup_time_reversal_animation(col_mod, palace_cols):
    for obj in col_mod.objects:
        obj.hide_render = False
        obj.hide_viewport = False
        obj.keyframe_insert(data_path="hide_render", frame=1)
        obj.keyframe_insert(data_path="hide_render", frame=192)
        obj.hide_render = True
        obj.keyframe_insert(data_path="hide_render", frame=193)

        orig_z = obj.location.z
        obj.location.z = orig_z
        obj.keyframe_insert(data_path="location", index=2, frame=1)
        obj.keyframe_insert(data_path="location", index=2, frame=132)
        drop = -18.0 if "Mound" not in obj.name else -4.5
        obj.location.z = orig_z + drop
        obj.keyframe_insert(data_path="location", index=2, frame=192)
        obj.location.z = orig_z
        _set_bezier_handles(obj.animation_data.action if obj.animation_data else None)

    rise_schedule = [
        (palace_cols["col_plat"],  130, 198, -14.0),
        (palace_cols["col_gate"],  152, 228, -24.0),
        (palace_cols["col_corr"],  168, 248, -22.0),
        (palace_cols["col_main"],  182, 278, -44.0),
        (palace_cols["col_int"],   182, 278, -44.0),
        (palace_cols["col_fudao"], 195, 286, -24.0),
        (palace_cols["col_trees"], 160, 245, -14.0),
    ]
    for col, f_start, f_end, z_drop in rise_schedule:
        for obj in col.objects:
            obj.hide_render = True
            obj.keyframe_insert(data_path="hide_render", frame=1)
            obj.keyframe_insert(data_path="hide_render", frame=f_start - 1)
            obj.hide_render = False
            obj.keyframe_insert(data_path="hide_render", frame=f_start)
            obj.keyframe_insert(data_path="hide_render", frame=2160)

            orig_z = obj.location.z
            obj.location.z = orig_z + z_drop
            obj.keyframe_insert(data_path="location", index=2, frame=f_start)
            obj.location.z = orig_z
            obj.keyframe_insert(data_path="location", index=2, frame=f_end)
            obj.keyframe_insert(data_path="location", index=2, frame=2160)
            _set_bezier_handles(obj.animation_data.action if obj.animation_data else None)


def build_cameras_and_animation(scene, col_mod, palace_cols):
    scene.frame_start = 1
    scene.frame_end = 2160
    scene.render.fps = 24
    col_cam = _ensure_collection("Col_Cameras")

    setup_time_reversal_animation(col_mod, palace_cols)

    # =========================================================================
    # 1. MASTER 90-SECOND FLYTHROUGH CAMERA (2160 FRAMES @ 24fps)
    #    Motivated cinema camera grammar + organic handheld/drone breathing
    # =========================================================================
    cam_data = bpy.data.cameras.new("Cam_Master_90s")
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.25
    cam_data.clip_end = 28000.0
    cam_data.dof.use_dof = True

    cam_obj = bpy.data.objects.new("Cam_Master_90s", cam_data)
    col_cam.objects.link(cam_obj)

    tgt = bpy.data.objects.new("Cam_Master_Target", None)
    col_cam.objects.link(tgt)
    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = tgt
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    waypoints = [
        # --- ACT 1: Present-Day Xi'an Ruins (0.0s - 5.5s, f1 - f132) ---
        # Motivated low documentary drone glide down the village road toward the giant 12m rammed-earth bluff
        (1,    (-15.0, -395.0,  15.5), (  14.0, -175.0,   7.5), 35.0, 6.3),
        (132,  (-14.0, -345.0,  19.5), (  10.0, -155.0,   9.5), 32.0, 6.3),

        # --- ACT 2: Time-Reversal Architectural Rise (5.5s - 14.5s, f133 - f348) ---
        (215,  (-22.0, -405.0,  46.0), (   0.0,  -85.0,  24.0), 28.0, 8.0),
        (300,  (-18.0, -425.0,  26.0), (   0.0, -220.0,  19.0), 30.0, 6.3),
        (348,  (-14.0, -415.0,  12.5), (   2.0, -260.0,  17.0), 32.0, 5.6),

        # --- ACT 3: South Palace Gate & Stepped Mother-and-Child Que (14.5s - 25.0s, f349 - f600) ---
        (460,  (-12.0, -372.0,   9.0), (   2.0, -140.0,  23.0), 32.0, 5.0),
        (560,  ( 12.0, -290.0,  11.5), (  28.0,  -80.0,  25.0), 34.0, 5.0),
        (600,  ( 40.0, -280.0,  13.5), (  96.0, -235.0,  14.5), 36.0, 4.5),

        # --- ACT 4: Winding Covered Corridors & Pavilions (25.0s - 41.0s, f601 - f984) ---
        (690,  (102.0, -305.0,  14.5), ( 124.0, -225.0,  14.5), 38.0, 4.0),
        (780,  (114.0, -252.0,  12.5), (  80.0, -185.0,  16.5), 38.0, 4.0),
        (885,  ( 84.0, -206.0,  13.2), (  80.0, -140.0,  16.5), 40.0, 4.0),
        (984,  ( 54.0, -148.0,  16.5), (   0.0,   14.0,  30.0), 34.0, 5.0),

        # --- ACT 5: Main Sovereign Front Hall Heroic Low-Angle Ascent (41.0s - 56.0s, f985 - f1344) ---
        (1080, ( 28.0, -122.0,  15.6), (   0.0,   20.0,  33.0), 28.0, 5.6),
        (1170, ( 18.0,  -78.0,  16.4), (   0.0,   22.0,  31.5), 26.0, 5.6),
        (1265, (  0.0,  -34.0,  17.6), (   0.0,   24.0,  22.0), 32.0, 4.5),
        (1344, ( -1.8,   -3.0,  17.2), (   1.5,   34.0,  19.8), 30.0, 3.5),

        # --- ACT 6: Great Hall Interior — Unobstructed Central Nave Glide (x in [-2.8, +2.8], clear of +-6.7 doors!) ---
        (1440, ( -2.8,    8.5,  16.7), (   3.2,   36.0,  20.4), 28.0, 3.2),
        (1545, (  0.2,   15.5,  16.8), (   2.5,   36.5,  20.2), 28.0, 3.2),
        (1640, (  2.8,   17.5,  17.0), (  -3.0,   36.5,  20.0), 30.0, 3.5),
        # Sweeps cleanly back out through the wide central south portal (x~0, well clear of +-6.7 doors)!
        (1728, (  0.0,  -12.0,  19.5), (   0.0,   40.0,  28.0), 28.0, 5.0),

        # --- ACT 7: Epic Aerial Reveal — Full 1270m U-Walled Palace, Wei River & Xianyang (72.0s - 90.0s, f1729 - f2160) ---
        (1820, (-120.0, -145.0,  88.0), (   0.0,  120.0,  18.0), 28.0, 8.0),
        (1930, (-340.0, -340.0, 210.0), (  15.0,  220.0,  16.0), 26.0, 8.0),
        (2040, (-520.0, -520.0, 305.0), (  10.0,  340.0,  12.0), 25.0, 9.0),
        (2160, (-620.0, -610.0, 360.0), (  10.0,  460.0,   8.0), 25.0, 9.0),
    ]

    for f, pos, look, lens, fstop in waypoints:
        t_sec = f / 24.0
        breath_z = 0.20 * math.sin(t_sec * 0.72) + 0.10 * math.cos(t_sec * 1.35)
        breath_x = 0.16 * math.sin(t_sec * 0.51 + 0.8)
        cam_obj.location = Vector((pos[0] + breath_x, pos[1], pos[2] + breath_z))
        cam_obj.keyframe_insert(data_path="location", frame=f)

        tgt.location = Vector((look[0], look[1], look[2] + 0.12 * math.sin(t_sec * 0.65)))
        tgt.keyframe_insert(data_path="location", frame=f)

        cam_data.lens = lens
        cam_data.keyframe_insert(data_path="lens", frame=f)

        cam_data.dof.focus_distance = max(5.0, (Vector(look) - Vector(pos)).length)
        cam_data.dof.keyframe_insert(data_path="focus_distance", frame=f)
        cam_data.dof.aperture_fstop = fstop
        cam_data.dof.keyframe_insert(data_path="aperture_fstop", frame=f)

    _set_bezier_handles(cam_obj.animation_data.action if cam_obj.animation_data else None)
    _set_bezier_handles(tgt.animation_data.action if tgt.animation_data else None)
    _set_bezier_handles(cam_data.animation_data.action if cam_data.animation_data else None)

    # =========================================================================
    # 2. UPGRADED CINEMA-GRAMMAR AUDIT & COVER CAMERAS (Iteration 2)
    # =========================================================================
    named_cams = {
        # Cover 1 (Exact shared angle for Ruins vs Reconstructed Palace split comparison!)
        "Cam_Cover_Split_Compare": ((-26.0, -420.0, 36.0), (10.0, -25.0, 18.0), 28.0, 8.0),
        # Cover 2: Heroic Monumental Low-Angle Main Sovereign Hall (clean framing without cropped foreground ding!)
        "Cam_Cover_MainHall_Low":  ((14.0, -90.0, 17.5), (0.0, 26.0, 34.5), 28.0, 4.5),
        # Cover 3: Epic Panoramic Aerial capturing FULL 1270m U-walled enclosure + Wei River + Xianyang!
        "Cam_Cover_Aerial_Full":   ((-580.0, -560.0, 330.0), (10.0, 360.0, 10.0), 25.0, 9.0),

        # 7 Audit Inspection Cameras (Final locked cinema framing!)
        "Cam_Audit_01_Ruins":      ((-13.5, -356.0, 11.2), (10.0, -172.0, 8.0), 35.0, 5.6),
        "Cam_Audit_02_GateQue":    ((-15.0, -424.0, 9.8), (4.0, -220.0, 19.0), 28.0, 5.6),
        "Cam_Audit_03_Corridor":   ((106.0, -304.0, 13.8), (118.0, -210.0, 16.5), 36.0, 4.5),
        "Cam_Audit_04_MainHall":   ((14.0, -90.0, 17.5), (0.0, 26.0, 34.5), 28.0, 4.5),
        "Cam_Audit_05_Interior":   ((-3.2, 8.8, 16.5), (3.4, 36.5, 20.6), 28.0, 2.8),
        "Cam_Audit_06_Aerial":     ((-580.0, -560.0, 330.0), (10.0, 360.0, 10.0), 25.0, 9.0),
        "Cam_Audit_07_Zhongnan":   ((-58.0, -108.0, 44.0), (0.0, -360.0, 22.0), 30.0, 8.0),
    }

    cam_objs = {"Cam_Master_90s": cam_obj}
    for cname, (loc, look, lens, fstop) in named_cams.items():
        cam_objs[cname] = _add_camera(cname, loc, look, lens=lens, fstop=fstop, col=col_cam)

    scene.camera = cam_obj
    return cam_objs
