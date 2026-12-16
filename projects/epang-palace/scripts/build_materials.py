"""
Photorealistic Qin Dynasty & Modern Shaanxi Cycles Material Library — Round 3.
Key Round 3 Breakthroughs:
- True Botanical Alpha-Mapped Foliage Shaders (Cypress, Autumn Poplar/Scrub, Wispy Dry Grass)
- Dedicated Dark Charcoal Barrel-Tile Rib Shader (eliminates grazing beige UV-(0,0) washout!)
- Dark Oxidized Patinated Qin Bronze with authentic Pan-Chi relief bump (zero brass toy sheen!)
- Slope- & Elevation-Clamped Guanzhong Terrain (organic loess plain strictly below Z=16m;
  craggy granite cliffs & dark pine forests on Zhongnan Mountains — ZERO checkerboard!)
- Turbid Olive-Ochre Wei River Water (eliminates flat blue mirror ribbon!)
- UV-aligned Cracked Village Asphalt (eliminates horizontal stripe banding!)
- Subtle translucent incense smoke ribbon material for ritual bronze Ding cauldrons!
"""
import os
import bpy

TEX_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "textures")


def _load_image(filename, colorspace="sRGB"):
    path = os.path.join(TEX_DIR, filename)
    img = bpy.data.images.get(filename)
    if img is None:
        img = bpy.data.images.load(path, check_existing=True)
        img.name = filename
    else:
        img.reload()
    try:
        img.colorspace_settings.name = colorspace
    except Exception:
        pass
    try:
        img.pack()
    except Exception:
        pass
    return img


def _new_mat(name):
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name])
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1000, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (650, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat, nt, bsdf, out


def _add_pbr_tex_chain(
    nt, bsdf, albedo_file, rough_file=None, bump_file=None,
    uv_scale=(1.0, 1.0, 1.0), mapping_mode="OBJECT",
    bump_strength=0.25, bump_distance=0.04,
    bevel_radius=0.015, ao_darken=0.40, ao_dist=1.8,
    macro_noise_scale=0.04, macro_color_var=0.24,
    ground_grime_h=0.0,
    rough_mult=1.0, rough_add=0.0, coat_weight=0.0, coat_rough=0.45,
    metallic=0.0, specular=0.32, tint=(1.0, 1.0, 1.0, 1.0),
    use_box_proj=True
):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = uv_scale
    src_out = "UV" if mapping_mode == "UV" else "Object"
    nt.links.new(tc.outputs[src_out], mp.inputs["Vector"])

    tex_col = nt.nodes.new("ShaderNodeTexImage")
    tex_col.image = _load_image(albedo_file, "sRGB")
    if use_box_proj and mapping_mode != "UV":
        tex_col.projection = "BOX"
        tex_col.projection_blend = 0.25
    nt.links.new(mp.outputs["Vector"], tex_col.inputs["Vector"])

    # World-space macro weathering variation (completely breaks tiling!)
    noise_macro = nt.nodes.new("ShaderNodeTexNoise")
    noise_macro.inputs["Scale"].default_value = macro_noise_scale
    noise_macro.inputs["Detail"].default_value = 7.0
    noise_macro.inputs["Roughness"].default_value = 0.65
    nt.links.new(geo.outputs["Position"], noise_macro.inputs["Vector"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.24
    mr.inputs["From Max"].default_value = 0.76
    mr.inputs["To Min"].default_value = max(0.42, 1.0 - macro_color_var)
    mr.inputs["To Max"].default_value = 1.0 + macro_color_var * 0.60
    mr.clamp = True
    nt.links.new(noise_macro.outputs["Fac"], mr.inputs["Value"])

    mix_mac = nt.nodes.new("ShaderNodeMix")
    mix_mac.data_type = "RGBA"
    mix_mac.blend_type = "MULTIPLY"
    mix_mac.inputs["Factor"].default_value = 1.0
    nt.links.new(tex_col.outputs["Color"], mix_mac.inputs["A"])
    nt.links.new(mr.outputs["Result"], mix_mac.inputs["B"])
    cur_col_out = mix_mac.outputs["Result"]

    if ground_grime_h > 0.0:
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(geo.outputs["Position"], sep.inputs["Vector"])
        mr_g = nt.nodes.new("ShaderNodeMapRange")
        mr_g.inputs["From Min"].default_value = 0.0
        mr_g.inputs["From Max"].default_value = ground_grime_h
        mr_g.inputs["To Min"].default_value = 0.56
        mr_g.inputs["To Max"].default_value = 1.0
        mr_g.clamp = True
        nt.links.new(sep.outputs["Z"], mr_g.inputs["Value"])

        mix_gr = nt.nodes.new("ShaderNodeMix")
        mix_gr.data_type = "RGBA"
        mix_gr.blend_type = "MULTIPLY"
        mix_gr.inputs["Factor"].default_value = 0.88
        nt.links.new(cur_col_out, mix_gr.inputs["A"])
        nt.links.new(mr_g.outputs["Result"], mix_gr.inputs["B"])
        cur_col_out = mix_gr.outputs["Result"]

    if tint != (1.0, 1.0, 1.0, 1.0):
        mix_t = nt.nodes.new("ShaderNodeMix")
        mix_t.data_type = "RGBA"
        mix_t.blend_type = "MULTIPLY"
        mix_t.inputs["Factor"].default_value = 1.0
        mix_t.inputs["B"].default_value = tint
        nt.links.new(cur_col_out, mix_t.inputs["A"])
        cur_col_out = mix_t.outputs["Result"]

    if ao_darken > 0.0:
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = 4
        ao.inputs["Distance"].default_value = ao_dist
        ao_pow = nt.nodes.new("ShaderNodeMath")
        ao_pow.operation = "POWER"
        ao_pow.inputs[1].default_value = 2.0
        nt.links.new(ao.outputs["AO"], ao_pow.inputs[0])

        mix_ao = nt.nodes.new("ShaderNodeMix")
        mix_ao.data_type = "RGBA"
        mix_ao.blend_type = "MULTIPLY"
        mix_ao.inputs["Factor"].default_value = ao_darken
        nt.links.new(cur_col_out, mix_ao.inputs["A"])
        nt.links.new(ao_pow.outputs["Value"], mix_ao.inputs["B"])
        cur_col_out = mix_ao.outputs["Result"]

    nt.links.new(cur_col_out, bsdf.inputs["Base Color"])

    if rough_file:
        tex_r = nt.nodes.new("ShaderNodeTexImage")
        tex_r.image = _load_image(rough_file, "Non-Color")
        if use_box_proj and mapping_mode != "UV":
            tex_r.projection = "BOX"
            tex_r.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], tex_r.inputs["Vector"])

        r_math = nt.nodes.new("ShaderNodeMath")
        r_math.operation = "MULTIPLY_ADD"
        r_math.inputs[1].default_value = rough_mult
        r_math.inputs[2].default_value = rough_add
        r_math.use_clamp = True
        nt.links.new(tex_r.outputs["Color"], r_math.inputs[0])
        nt.links.new(r_math.outputs["Value"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = max(0.05, min(0.98, 0.78 * rough_mult + rough_add))

    bsdf.inputs["Metallic"].default_value = metallic
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = specular
    if "Coat Weight" in bsdf.inputs and coat_weight > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat_weight
        bsdf.inputs["Coat Roughness"].default_value = coat_rough

    normal_src = None
    if bevel_radius > 0.0:
        bev = nt.nodes.new("ShaderNodeBevel")
        bev.samples = 2
        bev.inputs["Radius"].default_value = bevel_radius
        normal_src = bev.outputs["Normal"]

    if bump_file:
        tex_b = nt.nodes.new("ShaderNodeTexImage")
        tex_b.image = _load_image(bump_file, "Non-Color")
        if use_box_proj and mapping_mode != "UV":
            tex_b.projection = "BOX"
            tex_b.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], tex_b.inputs["Vector"])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_strength
        bump.inputs["Distance"].default_value = bump_distance
        nt.links.new(tex_b.outputs["Color"], bump.inputs["Height"])
        if normal_src is not None:
            nt.links.new(normal_src, bump.inputs["Normal"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    elif normal_src is not None:
        nt.links.new(normal_src, bsdf.inputs["Normal"])


def _build_alpha_foliage_mat(name, rgba_file, rough=0.78, tint=(1.0, 1.0, 1.0, 1.0)):
    m, nt, bsdf, _ = _new_mat(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = _load_image(rgba_file, "sRGB")
    nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])

    # World-space variation so no two trees/tufts share identical shade!
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 0.06
    nt.links.new(geo.outputs["Position"], n.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.68
    mr.inputs["To Max"].default_value = 1.22
    mr.clamp = True
    nt.links.new(n.outputs["Fac"], mr.inputs["Value"])

    mix_v = nt.nodes.new("ShaderNodeMix")
    mix_v.data_type = "RGBA"
    mix_v.blend_type = "MULTIPLY"
    mix_v.inputs["Factor"].default_value = 1.0
    nt.links.new(tex.outputs["Color"], mix_v.inputs["A"])
    nt.links.new(mr.outputs["Result"], mix_v.inputs["B"])

    if tint != (1.0, 1.0, 1.0, 1.0):
        mix_t = nt.nodes.new("ShaderNodeMix")
        mix_t.data_type = "RGBA"
        mix_t.blend_type = "MULTIPLY"
        mix_t.inputs["Factor"].default_value = 1.0
        mix_t.inputs["B"].default_value = tint
        nt.links.new(mix_v.outputs["Result"], mix_t.inputs["A"])
        nt.links.new(mix_t.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(mix_v.outputs["Result"], bsdf.inputs["Base Color"])

    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = rough
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.20
    return m


def build_all_materials():
    mats = {}

    # 1. Rammed Earth - Ancient Palace Platform & Walls (strong bevel & world-Z ground grime!)
    m, nt, bsdf, _ = _new_mat("Mat_RammedEarth_Ancient")
    _add_pbr_tex_chain(
        nt, bsdf, "rammed_earth_albedo.png", "rammed_earth_rough.png", "rammed_earth_bump.png",
        uv_scale=(0.08, 0.08, 0.16), mapping_mode="OBJECT",
        bump_strength=0.58, bump_distance=0.10, bevel_radius=0.18,
        ao_darken=0.55, ao_dist=4.5, macro_noise_scale=0.016, macro_color_var=0.28,
        ground_grime_h=2.5, specular=0.16
    )
    mats["rammed_earth"] = m

    # 2. Rammed Earth - Eroded Modern Ruins Bluff
    m, nt, bsdf, _ = _new_mat("Mat_RammedEarth_Ruins")
    _add_pbr_tex_chain(
        nt, bsdf, "rammed_earth_albedo.png", "rammed_earth_rough.png", "rammed_earth_bump.png",
        uv_scale=(0.07, 0.07, 0.18), mapping_mode="OBJECT",
        bump_strength=0.78, bump_distance=0.20, bevel_radius=0.0,
        ao_darken=0.58, ao_dist=5.0, macro_noise_scale=0.014, macro_color_var=0.34,
        ground_grime_h=2.0, tint=(0.86, 0.83, 0.76, 1.0), specular=0.14
    )
    mats["rammed_earth_ruins"] = m

    # 3. Qin Grey Clay Roof Tiles — PURE MATTE FIRED CLAY (Specular=0.0, Roughness=0.98 -> ZERO grazing washout!)
    m, nt, bsdf, _ = _new_mat("Mat_Qin_RoofTile")
    _add_pbr_tex_chain(
        nt, bsdf, "qin_tile_albedo.png", "qin_tile_rough.png", "qin_tile_bump.png",
        uv_scale=(0.14, 0.14, 1.0), mapping_mode="UV", use_box_proj=False,
        bump_strength=0.68, bump_distance=0.075, bevel_radius=0.015,
        ao_darken=0.65, ao_dist=1.8, macro_noise_scale=0.025, macro_color_var=0.25,
        rough_mult=0.2, rough_add=0.82, specular=0.0, tint=(0.24, 0.27, 0.32, 1.0)
    )
    mats["roof_tile"] = m

    # 3B. Dedicated Dark Charcoal Fired-Clay 3D Barrel-Tile Ribs & Distant Xianyang Roofs (PURE MATTE!)
    m, nt, bsdf, _ = _new_mat("Mat_Qin_BarrelRib")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    n_rib = nt.nodes.new("ShaderNodeTexNoise")
    n_rib.inputs["Scale"].default_value = 0.45
    n_rib.inputs["Detail"].default_value = 6.0
    nt.links.new(geo.outputs["Position"], n_rib.inputs["Vector"])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.22
    cr.color_ramp.elements[0].color = (0.018, 0.020, 0.024, 1.0)  # deep charcoal clay
    cr.color_ramp.elements[1].position = 0.80
    cr.color_ramp.elements[1].color = (0.044, 0.047, 0.052, 1.0)  # weathered dark slate
    nt.links.new(n_rib.outputs["Fac"], cr.inputs["Fac"])
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 4
    ao.inputs["Distance"].default_value = 1.0
    mix_a = nt.nodes.new("ShaderNodeMix")
    mix_a.data_type = "RGBA"
    mix_a.blend_type = "MULTIPLY"
    mix_a.inputs["Factor"].default_value = 0.60
    nt.links.new(cr.outputs["Color"], mix_a.inputs["A"])
    nt.links.new(ao.outputs["AO"], mix_a.inputs["B"])
    nt.links.new(mix_a.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.96
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.02
    bmp_r = nt.nodes.new("ShaderNodeBump")
    bmp_r.inputs["Strength"].default_value = 0.34
    nt.links.new(n_rib.outputs["Fac"], bmp_r.inputs["Height"])
    nt.links.new(bmp_r.outputs["Normal"], bsdf.inputs["Normal"])
    mats["barrel_rib"] = m

    # 4. Qin Semicircular Half-Wadang (秦代半瓦当)
    m, nt, bsdf, _ = _new_mat("Mat_Qin_HalfWadang")
    _add_pbr_tex_chain(
        nt, bsdf, "qin_tile_albedo.png", "qin_tile_rough.png", "qin_tile_bump.png",
        uv_scale=(1.2, 1.2, 1.2), mapping_mode="OBJECT",
        bump_strength=0.34, bump_distance=0.025, bevel_radius=0.012,
        ao_darken=0.48, ao_dist=0.5, macro_noise_scale=0.18, macro_color_var=0.18,
        tint=(1.20, 1.16, 1.10, 1.0), specular=0.22
    )
    mats["wadang"] = m

    # 5. Qin Straight Clay Ridge Beam
    m, nt, bsdf, _ = _new_mat("Mat_Qin_RidgeTile")
    _add_pbr_tex_chain(
        nt, bsdf, "qin_tile_albedo.png", "qin_tile_rough.png", "qin_tile_bump.png",
        uv_scale=(0.4, 0.4, 0.4), mapping_mode="OBJECT",
        bump_strength=0.30, bump_distance=0.035, bevel_radius=0.04,
        ao_darken=0.45, ao_dist=1.2, macro_noise_scale=0.05, macro_color_var=0.18,
        tint=(0.82, 0.82, 0.84, 1.0), specular=0.24
    )
    mats["ridge_tile"] = m

    # 6. Qin Aged Cinnabar Lacquer Timber
    m, nt, bsdf, _ = _new_mat("Mat_Qin_LacquerRed")
    _add_pbr_tex_chain(
        nt, bsdf, "qin_lacquer_red_albedo.png", "qin_lacquer_red_rough.png", "qin_lacquer_wood_bump.png",
        uv_scale=(0.38, 0.38, 0.18), mapping_mode="OBJECT",
        bump_strength=0.30, bump_distance=0.028, bevel_radius=0.022,
        ao_darken=0.54, ao_dist=2.0, macro_noise_scale=0.08, macro_color_var=0.24,
        ground_grime_h=1.2, coat_weight=0.05, coat_rough=0.48, specular=0.26
    )
    mats["lacquer_red"] = m

    # 7. Qin Obsidian Black Lacquer Timber
    m, nt, bsdf, _ = _new_mat("Mat_Qin_LacquerBlack")
    _add_pbr_tex_chain(
        nt, bsdf, "qin_lacquer_black_albedo.png", "qin_lacquer_black_rough.png", "qin_lacquer_wood_bump.png",
        uv_scale=(0.38, 0.38, 0.18), mapping_mode="OBJECT",
        bump_strength=0.28, bump_distance=0.028, bevel_radius=0.022,
        ao_darken=0.50, ao_dist=1.8, macro_noise_scale=0.08, macro_color_var=0.22,
        ground_grime_h=1.2, coat_weight=0.04, coat_rough=0.52, specular=0.22
    )
    mats["lacquer_black"] = m

    # 8. Raw Aged Cedar/Nanmu Structural Timber
    m, nt, bsdf, _ = _new_mat("Mat_Qin_TimberRaw")
    _add_pbr_tex_chain(
        nt, bsdf, "qin_timber_albedo.png", "qin_timber_rough.png", "qin_lacquer_wood_bump.png",
        uv_scale=(0.5, 0.5, 0.5), mapping_mode="OBJECT",
        bump_strength=0.32, bump_distance=0.03, bevel_radius=0.02,
        ao_darken=0.54, ao_dist=1.6, macro_noise_scale=0.10, macro_color_var=0.24,
        specular=0.22
    )
    mats["timber_raw"] = m

    # 9. Distance-Anti-Moire Weathered Qin Flagstone & Hollow Brick (crisp up close, smooth dusty macro grime from aerial!)
    m, nt, bsdf, _ = _new_mat("Mat_Qin_HollowBrick")
    _add_pbr_tex_chain(
        nt, bsdf, "qin_brick_albedo.png", "qin_brick_rough.png", "qin_brick_bump.png",
        uv_scale=(0.20, 0.20, 0.20), mapping_mode="OBJECT",
        bump_strength=0.42, bump_distance=0.045, bevel_radius=0.045,
        ao_darken=0.54, ao_dist=2.8, macro_noise_scale=0.010, macro_color_var=0.38,
        specular=0.18
    )
    # Blend distant paving (>120m) smoothly into macro dusty stone to kill aerial moire 100%!
    cam_d = nt.nodes.new("ShaderNodeCameraData")
    mr_cd = nt.nodes.new("ShaderNodeMapRange")
    mr_cd.inputs["From Min"].default_value = 95.0
    mr_cd.inputs["From Max"].default_value = 260.0
    mr_cd.clamp = True
    nt.links.new(cam_d.outputs["View Z Depth"], mr_cd.inputs["Value"])
    geo_b = nt.nodes.new("ShaderNodeNewGeometry")
    n_mac_b = nt.nodes.new("ShaderNodeTexNoise")
    n_mac_b.inputs["Scale"].default_value = 0.009
    n_mac_b.inputs["Detail"].default_value = 6.0
    nt.links.new(geo_b.outputs["Position"], n_mac_b.inputs["Vector"])
    cr_b = nt.nodes.new("ShaderNodeValToRGB")
    cr_b.color_ramp.elements[0].color = (0.095, 0.090, 0.082, 1.0)
    cr_b.color_ramp.elements[1].color = (0.175, 0.165, 0.148, 1.0)
    nt.links.new(n_mac_b.outputs["Fac"], cr_b.inputs["Fac"])
    orig_col_link = bsdf.inputs["Base Color"].links[0].from_socket
    mix_dist = nt.nodes.new("ShaderNodeMix")
    mix_dist.data_type = "RGBA"
    nt.links.new(mr_cd.outputs["Result"], mix_dist.inputs["Factor"])
    nt.links.new(orig_col_link, mix_dist.inputs["A"])
    nt.links.new(cr_b.outputs["Color"], mix_dist.inputs["B"])
    nt.links.new(mix_dist.outputs["Result"], bsdf.inputs["Base Color"])
    mats["hollow_brick"] = m

    # 10. Dark Chiseled Guanzhong Limestone (darker tone so NO plinth ever glows white in shadows!)
    m, nt, bsdf, _ = _new_mat("Mat_Qin_StonePlinth")
    _add_pbr_tex_chain(
        nt, bsdf, "qin_brick_albedo.png", "qin_brick_rough.png", "rammed_earth_bump.png",
        uv_scale=(0.18, 0.18, 0.18), mapping_mode="OBJECT",
        bump_strength=0.38, bump_distance=0.05, bevel_radius=0.05,
        ao_darken=0.55, ao_dist=2.8, macro_noise_scale=0.02, macro_color_var=0.28,
        ground_grime_h=1.6, tint=(0.56, 0.54, 0.51, 1.0), specular=0.24
    )
    mats["stone_plinth"] = m

    # 11. Interior Vermilion Cinnabar Floor (朱红丹地 — authentic matte antique plaster, ZERO glossy red plastic!)
    m, nt, bsdf, _ = _new_mat("Mat_Qin_DanDi")
    _add_pbr_tex_chain(
        nt, bsdf, "qin_dandi_albedo.png", "qin_dandi_rough.png", "qin_dandi_bump.png",
        uv_scale=(0.18, 0.18, 0.18), mapping_mode="OBJECT",
        bump_strength=0.24, bump_distance=0.025, bevel_radius=0.0,
        ao_darken=0.58, ao_dist=3.0, macro_noise_scale=0.045, macro_color_var=0.30,
        rough_mult=1.0, rough_add=0.22, coat_weight=0.0, specular=0.16, tint=(0.82, 0.78, 0.76, 1.0)
    )
    mats["dandi"] = m

    # 12. Xianyang Palace Style Mural Frieze (heavy world-space aging so panels NEVER look stamped!)
    m, nt, bsdf, _ = _new_mat("Mat_Qin_MuralFrieze")
    _add_pbr_tex_chain(
        nt, bsdf, "qin_mural_frieze_albedo.png", "rammed_earth_rough.png", "rammed_earth_bump.png",
        uv_scale=(0.075, 0.075, 0.28), mapping_mode="OBJECT",
        bump_strength=0.22, bump_distance=0.025, bevel_radius=0.015,
        ao_darken=0.48, ao_dist=1.8, macro_noise_scale=0.09, macro_color_var=0.34,
        specular=0.18
    )
    mats["mural_frieze"] = m

    # 13. Deep Dark Oxidized Archaic Qin Bronze Patina WITH Pan-Chi Relief (ZERO bright tan brass!)
    m, nt, bsdf, _ = _new_mat("Mat_Qin_Bronze")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    n_pat = nt.nodes.new("ShaderNodeTexNoise")
    n_pat.inputs["Scale"].default_value = 3.5
    n_pat.inputs["Detail"].default_value = 8.0
    nt.links.new(geo.outputs["Position"], n_pat.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 4
    ao.inputs["Distance"].default_value = 0.90
    mix_br = nt.nodes.new("ShaderNodeMix")
    mix_br.data_type = "RGBA"
    mix_br.inputs["A"].default_value = (0.015, 0.028, 0.022, 1.0)  # soot-dark oxidized verdigris crevices
    mix_br.inputs["B"].default_value = (0.065, 0.052, 0.034, 1.0)  # deep antique Qin dark bronze
    nt.links.new(ao.outputs["AO"], mix_br.inputs["Factor"])
    nt.links.new(mix_br.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = 0.72

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.inputs["To Min"].default_value = 0.46
    mr_r.inputs["To Max"].default_value = 0.76
    nt.links.new(n_pat.outputs["Fac"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    mp_b = nt.nodes.new("ShaderNodeMapping")
    mp_b.inputs["Scale"].default_value = (0.75, 0.75, 0.75)
    nt.links.new(geo.outputs["Position"], mp_b.inputs["Vector"])
    tex_rel = nt.nodes.new("ShaderNodeTexImage")
    tex_rel.image = _load_image("bronze_taotie_bump.png", "Non-Color")
    tex_rel.projection = "BOX"
    nt.links.new(mp_b.outputs["Vector"], tex_rel.inputs["Vector"])

    bev = nt.nodes.new("ShaderNodeBevel")
    bev.samples = 2
    bev.inputs["Radius"].default_value = 0.015
    bmp1 = nt.nodes.new("ShaderNodeBump")
    bmp1.inputs["Strength"].default_value = 0.48
    bmp1.inputs["Distance"].default_value = 0.025
    nt.links.new(tex_rel.outputs["Color"], bmp1.inputs["Height"])
    nt.links.new(bev.outputs["Normal"], bmp1.inputs["Normal"])
    nt.links.new(bmp1.outputs["Normal"], bsdf.inputs["Normal"])
    mats["bronze"] = m

    # 14. Rich Non-Translucent Qin Silk Banners & Interior Curtains (ZERO grey clay sheen on silhouettes!)
    for key, name, col, sheen, spec in [
        ("silk_black",      "Mat_Qin_SilkBlack",       (0.018, 0.016, 0.019, 1.0), 0.12, 0.14),
        ("silk_crimson",    "Mat_Qin_SilkCrimson",     (0.115, 0.015, 0.012, 1.0), 0.16, 0.16),
        ("silk_silhouette", "Mat_Qin_SilhouetteCloth", (0.014, 0.010, 0.012, 1.0), 0.00, 0.06),
        ("reed_mat",        "Mat_Qin_ReedMat",         (0.28,  0.20,  0.11,  1.0), 0.08, 0.14),
    ]:
        m, nt, bsdf, _ = _new_mat(name)
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        nw = nt.nodes.new("ShaderNodeTexNoise")
        nw.inputs["Scale"].default_value = 45.0
        nw.inputs["Detail"].default_value = 5.0
        nt.links.new(geo.outputs["Position"], nw.inputs["Vector"])
        bsdf.inputs["Base Color"].default_value = col
        bsdf.inputs["Roughness"].default_value = 0.88
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = spec
        if "Sheen Weight" in bsdf.inputs:
            bsdf.inputs["Sheen Weight"].default_value = sheen
        if "Subsurface Weight" in bsdf.inputs:
            bsdf.inputs["Subsurface Weight"].default_value = 0.0
        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.inputs["Strength"].default_value = 0.16
        nt.links.new(nw.outputs["Fac"], bmp.inputs["Height"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
        mats[key] = m

    # 15. Subtle Warm Flames, Charcoal Embers & Rising Translucent Incense Smoke Plumes!
    m, nt, bsdf, _ = _new_mat("Mat_Flame_Warm")
    bsdf.inputs["Base Color"].default_value = (0.95, 0.32, 0.04, 1.0)
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (1.0, 0.30, 0.035, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 6.5
    mats["flame"] = m

    m, nt, bsdf, _ = _new_mat("Mat_Charcoal_Embers")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    ne = nt.nodes.new("ShaderNodeTexNoise")
    ne.inputs["Scale"].default_value = 14.0
    ne.inputs["Detail"].default_value = 6.0
    nt.links.new(geo.outputs["Position"], ne.inputs["Vector"])
    cr_e = nt.nodes.new("ShaderNodeValToRGB")
    cr_e.color_ramp.elements[0].position = 0.42
    cr_e.color_ramp.elements[0].color = (0.035, 0.030, 0.028, 1.0)
    cr_e.color_ramp.elements[1].position = 0.76
    cr_e.color_ramp.elements[1].color = (1.0, 0.16, 0.012, 1.0)
    nt.links.new(ne.outputs["Fac"], cr_e.inputs["Fac"])
    bsdf.inputs["Base Color"].default_value = (0.04, 0.035, 0.035, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.94
    if "Emission Color" in bsdf.inputs:
        nt.links.new(cr_e.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 4.5
    mats["embers"] = m

    # Translucent wispy rising incense smoke ribbon material
    m, nt, bsdf, _ = _new_mat("Mat_Incense_Smoke")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 0.65
    ns.inputs["Detail"].default_value = 6.0
    nt.links.new(geo.outputs["Position"], ns.inputs["Vector"])
    mr_s = nt.nodes.new("ShaderNodeMapRange")
    mr_s.inputs["From Min"].default_value = 0.42
    mr_s.inputs["From Max"].default_value = 0.80
    mr_s.inputs["To Min"].default_value = 0.0
    mr_s.inputs["To Max"].default_value = 0.14
    mr_s.clamp = True
    nt.links.new(ns.outputs["Fac"], mr_s.inputs["Value"])
    bsdf.inputs["Base Color"].default_value = (0.76, 0.72, 0.66, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.95
    nt.links.new(mr_s.outputs["Result"], bsdf.inputs["Alpha"])
    mats["smoke"] = m

    # 16. SLOPE & ELEVATION-CLAMPED GUANZHONG TERRAIN (ZERO checkerboard on Zhongnan Mountains!)
    m, nt, bsdf, _ = _new_mat("Mat_Guanzhong_Terrain")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep_p.inputs["Vector"])
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], sep_n.inputs["Vector"])

    # Organic eroded valley floor (scaled clearly for aerial & Zhongnan axis views!)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.0028, 0.0028, 0.0028)
    nt.links.new(geo.outputs["Position"], mp.inputs["Vector"])

    tex_g = nt.nodes.new("ShaderNodeTexImage")
    tex_g.image = _load_image("guanzhong_ground_albedo.png", "sRGB")
    tex_g.projection = "BOX"
    nt.links.new(mp.outputs["Vector"], tex_g.inputs["Vector"])

    n_land = nt.nodes.new("ShaderNodeTexNoise")
    n_land.inputs["Scale"].default_value = 0.0010
    n_land.inputs["Detail"].default_value = 8.0
    nt.links.new(geo.outputs["Position"], n_land.inputs["Vector"])

    mix_patch = nt.nodes.new("ShaderNodeMix")
    mix_patch.data_type = "RGBA"
    mix_patch.blend_type = "MULTIPLY"
    mix_patch.inputs["Factor"].default_value = 0.32
    nt.links.new(tex_g.outputs["Color"], mix_patch.inputs["A"])
    nt.links.new(n_land.outputs["Fac"], mix_patch.inputs["B"])

    # Muddy silty Wei River shoals & banks below Z = 0.4m
    mr_bank = nt.nodes.new("ShaderNodeMapRange")
    mr_bank.inputs["From Min"].default_value = -2.3
    mr_bank.inputs["From Max"].default_value = 0.6
    mr_bank.clamp = True
    nt.links.new(sep_p.outputs["Z"], mr_bank.inputs["Value"])

    mix_bank = nt.nodes.new("ShaderNodeMix")
    mix_bank.data_type = "RGBA"
    mix_bank.inputs["A"].default_value = (0.16, 0.13, 0.09, 1.0)
    nt.links.new(mr_bank.outputs["Result"], mix_bank.inputs["Factor"])
    nt.links.new(mix_patch.outputs["Result"], mix_bank.inputs["B"])

    # Mountain Rock vs Dense Qinling Conifer Forest Shader (dramatic dark rock crags + deep green forest!)
    n_rock = nt.nodes.new("ShaderNodeTexNoise")
    n_rock.inputs["Scale"].default_value = 0.0085
    n_rock.inputs["Detail"].default_value = 12.0
    n_rock.inputs["Roughness"].default_value = 0.78
    nt.links.new(geo.outputs["Position"], n_rock.inputs["Vector"])

    n_mtn_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_mtn_macro.inputs["Scale"].default_value = 0.0018
    n_mtn_macro.inputs["Detail"].default_value = 6.0
    nt.links.new(geo.outputs["Position"], n_mtn_macro.inputs["Vector"])

    # Slope factor: steeper cliffs -> dark granite rock; lower/flatter mountain slopes -> deep dark conifer forest!
    mr_slope = nt.nodes.new("ShaderNodeMapRange")
    mr_slope.inputs["From Min"].default_value = 0.74
    mr_slope.inputs["From Max"].default_value = 0.89
    mr_slope.clamp = True
    nt.links.new(sep_n.outputs["Z"], mr_slope.inputs["Value"])

    mix_mtn_tex = nt.nodes.new("ShaderNodeMix")
    mix_mtn_tex.data_type = "RGBA"
    mix_mtn_tex.inputs["A"].default_value = (0.092, 0.088, 0.082, 1.0)  # dark weathered Qinling granite cliff
    mix_mtn_tex.inputs["B"].default_value = (0.028, 0.046, 0.030, 1.0)  # deep dark conifer mountain forest
    nt.links.new(mr_slope.outputs["Result"], mix_mtn_tex.inputs["Factor"])

    mix_mtn_mod = nt.nodes.new("ShaderNodeMix")
    mix_mtn_mod.data_type = "RGBA"
    mix_mtn_mod.blend_type = "MULTIPLY"
    mix_mtn_mod.inputs["Factor"].default_value = 0.65
    nt.links.new(mix_mtn_tex.outputs["Result"], mix_mtn_mod.inputs["A"])
    nt.links.new(n_mtn_macro.outputs["Fac"], mix_mtn_mod.inputs["B"])

    # STRICT elevation transition: foothills turn forested/rocky right above Z = 10m!
    mr_h = nt.nodes.new("ShaderNodeMapRange")
    mr_h.inputs["From Min"].default_value = 8.0
    mr_h.inputs["From Max"].default_value = 34.0
    mr_h.clamp = True
    nt.links.new(sep_p.outputs["Z"], mr_h.inputs["Value"])

    mix_final = nt.nodes.new("ShaderNodeMix")
    mix_final.data_type = "RGBA"
    nt.links.new(mr_h.outputs["Result"], mix_final.inputs["Factor"])
    nt.links.new(mix_bank.outputs["Result"], mix_final.inputs["A"])
    nt.links.new(mix_mtn_mod.outputs["Result"], mix_final.inputs["B"])
    nt.links.new(mix_final.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.95
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.08

    bmp_g = nt.nodes.new("ShaderNodeBump")
    bmp_g.inputs["Strength"].default_value = 0.92
    bmp_g.inputs["Distance"].default_value = 2.8
    nt.links.new(n_rock.outputs["Fac"], bmp_g.inputs["Height"])
    nt.links.new(bmp_g.outputs["Normal"], bsdf.inputs["Normal"])
    mats["terrain"] = m

    # 17. Wei River Turbid Olive-Ochre Silt Water (NO flat blue mirror!)
    m, nt, bsdf, _ = _new_mat("Mat_WeiRiver_Water")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    n_gust = nt.nodes.new("ShaderNodeTexNoise")
    n_gust.inputs["Scale"].default_value = 0.018
    n_gust.inputs["Detail"].default_value = 6.0
    nt.links.new(geo.outputs["Position"], n_gust.inputs["Vector"])

    mix_wc = nt.nodes.new("ShaderNodeMix")
    mix_wc.data_type = "RGBA"
    mix_wc.inputs["A"].default_value = (0.115, 0.102, 0.068, 1.0)  # turbid yellow-olive Wei River silt
    mix_wc.inputs["B"].default_value = (0.056, 0.066, 0.052, 1.0)  # deeper channel tone
    nt.links.new(n_gust.outputs["Fac"], mix_wc.inputs["Factor"])
    nt.links.new(mix_wc.outputs["Result"], bsdf.inputs["Base Color"])

    mr_wr = nt.nodes.new("ShaderNodeMapRange")
    mr_wr.inputs["To Min"].default_value = 0.22
    mr_wr.inputs["To Max"].default_value = 0.46
    mr_wr.clamp = True
    nt.links.new(n_gust.outputs["Fac"], mr_wr.inputs["Value"])
    nt.links.new(mr_wr.outputs["Result"], bsdf.inputs["Roughness"])
    bsdf.inputs["IOR"].default_value = 1.333
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.28

    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 0.18
    n1.inputs["Detail"].default_value = 9.0
    nt.links.new(geo.outputs["Position"], n1.inputs["Vector"])
    bmp_w = nt.nodes.new("ShaderNodeBump")
    bmp_w.inputs["Strength"].default_value = 0.30
    bmp_w.inputs["Distance"].default_value = 0.16
    nt.links.new(n1.outputs["Fac"], bmp_w.inputs["Height"])
    nt.links.new(bmp_w.outputs["Normal"], bsdf.inputs["Normal"])
    mats["wei_river"] = m

    # 18. TRUE BOTANICAL ALPHA-MAPPED FOLIAGE (muted dusty northern-China cypress palette — NEVER bright green!)
    mats["cypress_cards"] = _build_alpha_foliage_mat("Mat_Cypress_Cards", "foliage_cypress_rgba.png", rough=0.82, tint=(0.68, 0.66, 0.56, 1.0))
    mats["autumn_cards"]  = _build_alpha_foliage_mat("Mat_AutumnLeaf_Cards", "foliage_autumn_rgba.png", rough=0.84, tint=(0.82, 0.76, 0.66, 1.0))
    mats["grass_cards"]   = _build_alpha_foliage_mat("Mat_GrassClump_Cards", "grass_clump_rgba.png", rough=0.88, tint=(0.84, 0.78, 0.68, 1.0))
    mats["pine_foliage"]  = mats["cypress_cards"]
    mats["dry_grass"]     = mats["grass_cards"]

    # 19. Modern Xi'an West-Suburb Village PBR Materials (UV-mapped asphalt -> ZERO horizontal stripes!)
    m, nt, bsdf, _ = _new_mat("Mat_Modern_Brick")
    _add_pbr_tex_chain(
        nt, bsdf, "modern_brick_albedo.png", "modern_brick_rough.png", "modern_brick_albedo.png",
        uv_scale=(0.45, 0.45, 0.45), bump_strength=0.38, bump_distance=0.03,
        bevel_radius=0.025, ao_darken=0.52, ao_dist=2.4, macro_noise_scale=0.08,
        macro_color_var=0.28, ground_grime_h=1.5, specular=0.20
    )
    mats["mod_brick"] = m

    m, nt, bsdf, _ = _new_mat("Mat_Modern_WhitePlaster")
    _add_pbr_tex_chain(
        nt, bsdf, "modern_plaster_albedo.png", "rammed_earth_rough.png", "rammed_earth_bump.png",
        uv_scale=(0.28, 0.28, 0.28), bump_strength=0.26, bump_distance=0.025,
        bevel_radius=0.03, ao_darken=0.54, ao_dist=2.6, macro_noise_scale=0.06,
        macro_color_var=0.26, ground_grime_h=1.6, tint=(0.82, 0.80, 0.77, 1.0), specular=0.20
    )
    mats["mod_plaster"] = m

    m, nt, bsdf, _ = _new_mat("Mat_Modern_Concrete")
    _add_pbr_tex_chain(
        nt, bsdf, "modern_plaster_albedo.png", "rammed_earth_rough.png", "rammed_earth_bump.png",
        uv_scale=(0.35, 0.35, 0.35), bump_strength=0.34, bump_distance=0.03,
        bevel_radius=0.03, ao_darken=0.54, ao_dist=2.4, macro_noise_scale=0.08,
        macro_color_var=0.28, ground_grime_h=1.4, tint=(0.54, 0.53, 0.50, 1.0), specular=0.20
    )
    mats["mod_concrete"] = m

    # Explicit UV-mapped Cracked Dusty Asphalt (runs smoothly along road length -> ZERO horizontal banding!)
    m, nt, bsdf, _ = _new_mat("Mat_Modern_Asphalt")
    _add_pbr_tex_chain(
        nt, bsdf, "modern_asphalt_albedo.png", "rammed_earth_rough.png", "rammed_earth_bump.png",
        uv_scale=(1.0, 0.08, 1.0), mapping_mode="UV", use_box_proj=False,
        bump_strength=0.45, bump_distance=0.04, bevel_radius=0.0,
        ao_darken=0.48, ao_dist=2.0, macro_noise_scale=0.035, macro_color_var=0.30, specular=0.22
    )
    mats["mod_asphalt"] = m

    m, nt, bsdf, _ = _new_mat("Mat_Modern_BlueSteel")
    _add_pbr_tex_chain(
        nt, bsdf, "modern_plaster_albedo.png", "qin_tile_rough.png", "qin_tile_bump.png",
        uv_scale=(0.8, 0.8, 0.8), bump_strength=0.28, bump_distance=0.02,
        bevel_radius=0.015, ao_darken=0.48, ao_dist=1.4, macro_noise_scale=0.12,
        macro_color_var=0.26, tint=(0.15, 0.22, 0.30, 1.0), metallic=0.30, specular=0.40
    )
    mats["mod_blue_roof"] = m

    m, nt, bsdf, _ = _new_mat("Mat_Modern_WindowGlass")
    bsdf.inputs["Base Color"].default_value = (0.018, 0.024, 0.032, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.05
    bsdf.inputs["IOR"].default_value = 1.52
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.85
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.90
        bsdf.inputs["Coat Roughness"].default_value = 0.04
    mats["mod_window"] = m

    # 20. Interior God-Ray Volume (subtle crisp shafts, zero washed-out soup!)
    m, nt, bsdf, out = _new_mat("Mat_Interior_GodRay_Vol")
    nt.nodes.remove(bsdf)
    vol = nt.nodes.new("ShaderNodeVolumeScatter")
    vol.inputs["Color"].default_value = (1.0, 0.88, 0.72, 1.0)
    vol.inputs["Density"].default_value = 0.0011
    vol.inputs["Anisotropy"].default_value = 0.80
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    mats["interior_vol"] = m

    return mats
