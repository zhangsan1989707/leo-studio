#!/opt/homebrew/bin/python3.13
"""
Procedural 3D SDF Raymarched Character Engine for WeChat Channels (leo-studio).

Supports two signature WeChat Channels protagonist characters with true 3D multi-angle
camera rotation (yaw/pitch), articulated poses, expressions, PBR matte shading,
warm-gold Fresnel rim lighting (works on both warm parchment & dark midnight scenes),
and real glowing point-light props:
  - Character A ("obsidian"): Minimalist matte charcoal-black 3D figurine + terracotta scarf + glowing oval eyes
  - Character B ("traveler"): Editorial matte-obsidian cloaked traveler + round gold wire glasses + glowing golden lantern
"""

from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent.parent


# ---------------------------------------------------------------------------
# Vectorized 3D SDF Primitives (all operate on shape (..., 3) float32 arrays)
# ---------------------------------------------------------------------------

def _length(v: np.ndarray) -> np.ndarray:
    return np.sqrt(np.sum(v * v, axis=-1) + 1e-12)


def _norm(v: np.ndarray) -> np.ndarray:
    return v / _length(v)[..., None]


def _smin(a: np.ndarray, b: np.ndarray, k: float) -> np.ndarray:
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b * (1.0 - h) + a * h - k * h * (1.0 - h)


def _sd_sphere(p: np.ndarray, c: tuple[float, float, float], r: float) -> np.ndarray:
    d = p - np.array(c, dtype=np.float32)
    return _length(d) - r


def _sd_ellipsoid(p: np.ndarray, c: tuple[float, float, float], r: tuple[float, float, float]) -> np.ndarray:
    q = p - np.array(c, dtype=np.float32)
    rv = np.array(r, dtype=np.float32)
    k0 = _length(q / rv)
    k1 = _length(q / (rv * rv))
    return k0 * (k0 - 1.0) / (k1 + 1e-6)


def _sd_capsule(
    p: np.ndarray,
    a: tuple[float, float, float],
    b: tuple[float, float, float],
    ra: float,
    rb: float | None = None,
) -> np.ndarray:
    av = np.array(a, dtype=np.float32)
    bv = np.array(b, dtype=np.float32)
    pa = p - av
    ba = bv - av
    ba2 = float(np.dot(ba, ba)) + 1e-8
    h = np.clip(np.sum(pa * ba, axis=-1) / ba2, 0.0, 1.0)
    rad = ra if rb is None else (ra + (rb - ra) * h)
    return _length(pa - ba * h[..., None]) - rad


def _sd_torus_z(p: np.ndarray, c: tuple[float, float, float], R: float, r: float) -> np.ndarray:
    """Torus lying in the XY plane (axis along Z) — ideal for round glasses."""
    q = p - np.array(c, dtype=np.float32)
    xy = np.sqrt(q[..., 0] ** 2 + q[..., 1] ** 2 + 1e-12) - R
    return np.sqrt(xy * xy + q[..., 2] ** 2 + 1e-12) - r


def _sd_torus_y(p: np.ndarray, c: tuple[float, float, float], R: float, r: float, squash_y: float = 1.0) -> np.ndarray:
    """Torus lying in the XZ plane (axis along Y) — ideal for neck scarf / collar."""
    q = p - np.array(c, dtype=np.float32)
    xz = np.sqrt(q[..., 0] ** 2 + q[..., 2] ** 2 + 1e-12) - R
    return np.sqrt(xz * xz + (q[..., 1] * squash_y) ** 2 + 1e-12) - r


def _rot_y_mat(deg: float) -> np.ndarray:
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]], dtype=np.float32)


def _rot_x_mat(deg: float) -> np.ndarray:
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]], dtype=np.float32)


# ---------------------------------------------------------------------------
# Scene SDF Evaluators (return dist, material_id)
# Material IDs:
#   1 = matte charcoal-obsidian body
#   2 = warm terracotta-gold scarf (Plan A) / warm gold trim (Plan B)
#   3 = glowing cream-white eyes (Plan A)
#   4 = brushed warm gold metal (Plan B glasses / lantern frame)
#   5 = matte dark slate-obsidian cloak (Plan B)
#   6 = glowing golden lantern flame / spark (emissive)
# ---------------------------------------------------------------------------

def _eval_plan_a(p: np.ndarray, pose: str, expression: str, phase: float) -> tuple[np.ndarray, np.ndarray, tuple[float, float, float] | None]:
    """Plan A: Minimalist matte charcoal-obsidian 3D figurine + terracotta scarf + glowing oval eyes."""
    breath = 0.015 * math.sin(phase * 2.0 * math.pi)
    head_nod = 0.0
    head_tilt_z = 0.0
    if pose == "think":
        head_nod = -0.04
        head_tilt_z = 0.03
    elif pose == "slump":
        head_nod = -0.07
    elif pose in ("point", "eureka"):
        head_nod = 0.04

    head_c = (head_tilt_z, 0.62 + breath + head_nod * 0.4, 0.02 if pose == "slump" else 0.0)
    d_head = _sd_sphere(p, head_c, 0.275)

    # Tapered smooth capsule torso
    d_torso = _sd_capsule(p, (0.0, -0.14 + breath * 0.5, 0.0), (0.0, 0.30 + breath, 0.0), 0.185, 0.155)
    d_body = _smin(d_head, d_torso, 0.055)

    # Legs & cute rounded feet
    walk_sw = 0.09 * math.sin(phase * 2.0 * math.pi) if pose == "walk" else 0.0
    if pose == "climb":
        d_lleg = _sd_capsule(p, (-0.09, -0.15, 0.0), (-0.11, -0.68, -0.03), 0.062, 0.052)
        d_rleg = _sd_capsule(p, (0.09, -0.15, 0.02), (0.14, -0.44, 0.18), 0.062, 0.052)
        d_rleg = _smin(d_rleg, _sd_capsule(p, (0.14, -0.44, 0.18), (0.14, -0.58, 0.18), 0.052, 0.048), 0.02)
        d_lfoot = _sd_ellipsoid(p, (-0.11, -0.71, 0.01), (0.062, 0.038, 0.085))
        d_rfoot = _sd_ellipsoid(p, (0.14, -0.60, 0.22), (0.062, 0.038, 0.085))
    else:
        d_lleg = _sd_capsule(p, (-0.085, -0.15, 0.0), (-0.095, -0.68, walk_sw), 0.062, 0.050)
        d_rleg = _sd_capsule(p, (0.085, -0.15, 0.0), (0.095, -0.68, -walk_sw), 0.062, 0.050)
        d_lfoot = _sd_ellipsoid(p, (-0.095, -0.71, walk_sw + 0.035), (0.062, 0.038, 0.088))
        d_rfoot = _sd_ellipsoid(p, (0.095, -0.71, -walk_sw + 0.035), (0.062, 0.038, 0.088))

    d_body = _smin(d_body, _smin(d_lleg, d_lfoot, 0.025), 0.04)
    d_body = _smin(d_body, _smin(d_rleg, d_rfoot, 0.025), 0.04)

    # Articulated arms by pose
    sway = 0.025 * math.sin(phase * 2.0 * math.pi)
    if pose == "think":
        # Left arm folded across waist, right hand resting thoughtfully on chin
        d_larm = _smin(
            _sd_capsule(p, (-0.17, 0.24 + breath, 0.0), (-0.23, 0.02 + breath, 0.08), 0.048, 0.044),
            _sd_capsule(p, (-0.23, 0.02 + breath, 0.08), (0.06, 0.04 + breath, 0.17), 0.044, 0.042),
            0.02,
        )
        d_rarm = _smin(
            _sd_capsule(p, (0.17, 0.24 + breath, 0.0), (0.24, 0.05 + breath, 0.14), 0.048, 0.044),
            _sd_capsule(p, (0.24, 0.05 + breath, 0.14), (0.07, 0.36 + breath, 0.21), 0.044, 0.040),
            0.02,
        )
    elif pose in ("point", "eureka"):
        # Right arm raised pointing up-right toward glowing golden spark
        d_larm = _sd_capsule(p, (-0.17, 0.24 + breath, 0.0), (-0.29, -0.08 + breath, -0.04), 0.048, 0.042)
        d_rarm = _smin(
            _sd_capsule(p, (0.17, 0.24 + breath, 0.0), (0.34, 0.36 + breath, 0.10), 0.048, 0.044),
            _sd_capsule(p, (0.34, 0.36 + breath, 0.10), (0.50, 0.56 + breath + sway, 0.16), 0.044, 0.032),
            0.02,
        )
    elif pose == "slump":
        # Arms slightly forward holding an imaginary glowing phone / drooping shoulders
        d_larm = _smin(
            _sd_capsule(p, (-0.17, 0.22 + breath, 0.02), (-0.22, 0.02 + breath, 0.14), 0.048, 0.044),
            _sd_capsule(p, (-0.22, 0.02 + breath, 0.14), (-0.07, 0.06 + breath, 0.24), 0.044, 0.040),
            0.02,
        )
        d_rarm = _smin(
            _sd_capsule(p, (0.17, 0.22 + breath, 0.02), (0.22, 0.02 + breath, 0.14), 0.048, 0.044),
            _sd_capsule(p, (0.22, 0.02 + breath, 0.14), (0.07, 0.06 + breath, 0.24), 0.044, 0.040),
            0.02,
        )
    else:
        # Relaxed natural stance / walk
        d_larm = _sd_capsule(p, (-0.17, 0.24 + breath, 0.0), (-0.25, -0.10 + breath, -walk_sw + sway), 0.048, 0.042)
        d_rarm = _sd_capsule(p, (0.17, 0.24 + breath, 0.0), (0.25, -0.10 + breath, walk_sw - sway), 0.048, 0.042)

    d_body = _smin(d_body, d_larm, 0.035)
    d_body = _smin(d_body, d_rarm, 0.035)

    # Signature terracotta-gold scarf around neck + fluttering tail
    scarf_ring = _sd_torus_y(p, (0.0, 0.345 + breath, 0.01), 0.162, 0.046, squash_y=0.72)
    scarf_front = _sd_ellipsoid(p, (0.0, 0.295 + breath, 0.155), (0.125, 0.072, 0.055))
    tail_wave = 0.035 * math.sin(phase * 2.0 * math.pi)
    scarf_tail1 = _sd_capsule(p, (-0.13, 0.33 + breath, -0.11), (-0.26, 0.26 + breath + tail_wave, -0.20), 0.034, 0.016)
    scarf_tail2 = _sd_capsule(p, (-0.11, 0.31 + breath, -0.13), (-0.22, 0.20 + breath - tail_wave * 0.6, -0.22), 0.030, 0.014)
    d_scarf = _smin(_smin(scarf_ring, scarf_front, 0.035), _smin(scarf_tail1, scarf_tail2, 0.02), 0.025)

    # Expressive glowing warm-cream oval eyes
    eye_y = head_c[1] + (0.045 if expression == "curious" else (-0.035 if expression == "tired" else 0.005))
    eye_h = 0.044 if expression in ("tired", "happy") else 0.064
    eye_w = 0.044 if expression == "happy" else 0.036
    eye_z = head_c[2] + 0.245
    d_leye = _sd_ellipsoid(p, (head_c[0] - 0.095, eye_y, eye_z), (eye_w, eye_h, 0.032))
    d_reye = _sd_ellipsoid(p, (head_c[0] + 0.095, eye_y, eye_z), (eye_w, eye_h, 0.032))
    d_eyes = np.minimum(d_leye, d_reye)

    # Optional golden spark prop in point / eureka pose
    light_pos: tuple[float, float, float] | None = None
    d_spark = np.full_like(d_body, 1e3)
    if pose in ("point", "eureka"):
        sp_c = (0.60, 0.68 + breath + sway, 0.18)
        light_pos = sp_c
        d_spark = _sd_sphere(p, sp_c, 0.052 + 0.006 * math.sin(phase * 4.0 * math.pi))

    # Combine materials
    dist = d_body
    mat = np.ones_like(dist, dtype=np.int8)

    m_scarf = d_scarf < dist
    dist = np.where(m_scarf, d_scarf, dist)
    mat = np.where(m_scarf, 2, mat)

    m_eyes = d_eyes < dist
    dist = np.where(m_eyes, d_eyes, dist)
    mat = np.where(m_eyes, 3, mat)

    m_spark = d_spark < dist
    dist = np.where(m_spark, d_spark, dist)
    mat = np.where(m_spark, 6, mat)

    return dist, mat, light_pos


def _eval_plan_b(p: np.ndarray, pose: str, expression: str, phase: float) -> tuple[np.ndarray, np.ndarray, tuple[float, float, float] | None]:
    """Plan B: Editorial matte-obsidian cloaked traveler + round gold wire glasses + glowing golden lantern."""
    breath = 0.012 * math.sin(phase * 2.0 * math.pi)
    wind = 0.055 * math.sin(phase * 2.0 * math.pi)

    head_c = (0.0, 0.69 + breath, 0.0)
    d_head = _sd_ellipsoid(p, head_c, (0.165, 0.195, 0.175))
    d_neck = _sd_capsule(p, (0.0, 0.48 + breath, 0.0), (0.0, 0.56 + breath, 0.0), 0.068, 0.062)
    d_inner = _sd_capsule(p, (0.0, -0.18 + breath * 0.4, 0.0), (0.0, 0.44 + breath, 0.0), 0.145, 0.125)
    d_body = _smin(_smin(d_head, d_neck, 0.03), d_inner, 0.035)

    # Slender stylized legs & boots
    walk_sw = 0.11 * math.sin(phase * 2.0 * math.pi) if pose == "walk" else 0.0
    d_lleg = _sd_capsule(p, (-0.075, -0.16, 0.0), (-0.085, -0.76, walk_sw), 0.044, 0.032)
    d_rleg = _sd_capsule(p, (0.075, -0.16, 0.0), (0.085, -0.76, -walk_sw), 0.044, 0.032)
    d_lfoot = _sd_ellipsoid(p, (-0.085, -0.79, walk_sw + 0.04), (0.044, 0.028, 0.078))
    d_rfoot = _sd_ellipsoid(p, (0.085, -0.79, -walk_sw + 0.04), (0.044, 0.028, 0.078))
    d_body = _smin(d_body, np.minimum(_smin(d_lleg, d_lfoot, 0.02), _smin(d_rleg, d_rfoot, 0.02)), 0.03)

    # Articulated arms
    lantern_pos: tuple[float, float, float] | None = None
    if pose in ("lantern", "lantern_warm"):
        # Right arm raised holding glowing golden lantern high
        d_larm = _sd_capsule(p, (-0.15, 0.40 + breath, 0.0), (-0.23, 0.04 + breath, -0.02), 0.038, 0.032)
        d_rarm = _smin(
            _sd_capsule(p, (0.15, 0.40 + breath, 0.0), (0.31, 0.56 + breath, 0.12), 0.038, 0.034),
            _sd_capsule(p, (0.31, 0.56 + breath, 0.12), (0.43, 0.78 + breath, 0.18), 0.034, 0.030),
            0.02,
        )
        lantern_pos = (0.44, 0.58 + breath + 0.012 * math.sin(phase * 2.0 * math.pi), 0.20)
    elif pose == "look_horizon":
        # Right hand raised to brow shielding eyes while gazing at the horizon
        d_larm = _sd_capsule(p, (-0.15, 0.40 + breath, 0.0), (-0.23, 0.04 + breath, -0.03), 0.038, 0.032)
        d_rarm = _smin(
            _sd_capsule(p, (0.15, 0.40 + breath, 0.0), (0.32, 0.52 + breath, 0.12), 0.038, 0.034),
            _sd_capsule(p, (0.32, 0.52 + breath, 0.12), (0.12, 0.78 + breath, 0.18), 0.034, 0.028),
            0.02,
        )
    else:
        d_larm = _sd_capsule(p, (-0.15, 0.40 + breath, 0.0), (-0.23, 0.02 + breath, -walk_sw), 0.038, 0.032)
        d_rarm = _sd_capsule(p, (0.15, 0.40 + breath, 0.0), (0.23, 0.02 + breath, walk_sw), 0.038, 0.032)

    d_body = _smin(d_body, np.minimum(d_larm, d_rarm), 0.025)

    # Flowing layered editorial cloak/cape (tapered flared cone + soft wind sway + collar)
    # Build cloak by bending p slightly backward at lower y for graceful wind billow
    t_cloak = np.clip((0.46 - p[..., 1]) / 0.85, 0.0, 1.0)
    p_cloak = p.copy()
    p_cloak[..., 2] = p_cloak[..., 2] + (0.08 + wind) * (t_cloak ** 1.6)
    p_cloak[..., 0] = p_cloak[..., 0] - 0.04 * wind * (t_cloak ** 1.5)
    # Outer cloak shell: sleek flared cape sliced cleanly at hem so slender legs emerge naturally
    d_cloak_outer = _sd_capsule(p_cloak, (0.0, -0.58 + breath * 0.4, -0.03), (0.0, 0.44 + breath, 0.0), 0.33, 0.145)
    # Clean sloped cloak hem cut (slightly longer in back, crisp editorial coat silhouette)
    hem_y = -0.30 - 0.06 * np.clip(-p[..., 2] * 2.5, -0.5, 1.0)
    d_hem_cut = hem_y - p[..., 1]
    # Carve front V-opening so inner coat & legs show cleanly
    d_front_cut = _sd_capsule(p, (0.0, -0.48, 0.25), (0.0, 0.32, 0.23), 0.165, 0.055)
    d_cloak = np.maximum(np.maximum(d_cloak_outer, d_hem_cut), -d_front_cut)
    # Add high sculpted shoulder mantle & collar
    d_collar = _sd_torus_y(p, (0.0, 0.46 + breath, 0.0), 0.145, 0.038, squash_y=0.65)
    d_cloak = _smin(d_cloak, d_collar, 0.03)

    # Warm gold collar trim ring
    d_gold_trim = _sd_torus_y(p, (0.0, 0.42 + breath, 0.0), 0.172, 0.012, squash_y=1.0)

    # Signature round gold wire glasses
    gy = head_c[1] + 0.015
    gz = head_c[2] + 0.168
    d_g_left = _sd_torus_z(p, (-0.064, gy, gz), 0.046, 0.0085)
    d_g_right = _sd_torus_z(p, (0.064, gy, gz), 0.046, 0.0085)
    d_g_bridge = _sd_capsule(p, (-0.018, gy + 0.006, gz), (0.018, gy + 0.006, gz), 0.007)
    d_gold = np.minimum(np.minimum(d_g_left, d_g_right), np.minimum(d_g_bridge, d_gold_trim))

    # Optional glowing golden lantern prop
    d_flame = np.full_like(d_body, 1e3)
    if lantern_pos is not None:
        lx, ly, lz = lantern_pos
        d_handle = _sd_capsule(p, (lx, ly + 0.12, lz), (lx, ly + 0.20, lz), 0.010)
        d_cap_top = _sd_ellipsoid(p, (lx, ly + 0.095, lz), (0.065, 0.028, 0.065))
        d_cap_bot = _sd_ellipsoid(p, (lx, ly - 0.095, lz), (0.062, 0.022, 0.062))
        d_gold = np.minimum(d_gold, np.minimum(d_handle, np.minimum(d_cap_top, d_cap_bot)))
        d_flame = _sd_capsule(p, (lx, ly - 0.065, lz), (lx, ly + 0.065, lz), 0.048)

    # Combine materials
    dist = d_body
    mat = np.ones_like(dist, dtype=np.int8)

    m_cloak = d_cloak < dist
    dist = np.where(m_cloak, d_cloak, dist)
    mat = np.where(m_cloak, 5, mat)

    m_gold = d_gold < dist
    dist = np.where(m_gold, d_gold, dist)
    mat = np.where(m_gold, 4, mat)

    m_flame = d_flame < dist
    dist = np.where(m_flame, d_flame, dist)
    mat = np.where(m_flame, 6, mat)

    return dist, mat, lantern_pos


# ---------------------------------------------------------------------------
# Main Vectorized 3D Raymarch Renderer
# ---------------------------------------------------------------------------

def render_character_sprite(
    character: str = "A",
    *,
    width: int = 280,
    height: int = 360,
    yaw_deg: float = -24.0,
    pitch_deg: float = 6.0,
    pose: str = "idle",
    expression: str = "normal",
    phase: float = 0.0,
    bg_theme: str = "light",  # "light" (warm parchment) | "dark" (midnight gold)
    supersample: int = 1,
) -> Image.Image:
    """
    Render a transparent RGBA 3D character sprite with true multi-angle camera,
    PBR matte shading, warm-gold Fresnel rim light, and soft ground contact shadow.
    """
    rw, rh = width * supersample, height * supersample
    aspect = rw / float(rh)

    xs = np.linspace(-1.0, 1.0, rw, dtype=np.float32) * aspect
    ys = np.linspace(1.0, -1.0, rh, dtype=np.float32)
    gx, gy = np.meshgrid(xs, ys)

    # Camera setup (gentle portrait telephoto lens for designer-toy look)
    fov_scale = 0.42
    cam_dist = 3.25
    target = np.array([0.04 if pose in ("point", "eureka", "lantern", "lantern_warm") else 0.0, 0.02, 0.0], dtype=np.float32)

    rot = _rot_y_mat(yaw_deg) @ _rot_x_mat(pitch_deg)
    ro_local = np.array([0.0, 0.0, cam_dist], dtype=np.float32)
    ro = (rot @ ro_local) + target

    rd_local = np.stack([gx * fov_scale, gy * fov_scale, -np.ones_like(gx)], axis=-1)
    rd_local = _norm(rd_local)
    rd = np.einsum("ij,...j->...i", rot, rd_local)

    eval_fn = _eval_plan_a if character.upper() == "A" else _eval_plan_b

    # Sphere tracing (vectorized raymarching)
    t = np.zeros((rh, rw), dtype=np.float32)
    hit = np.zeros((rh, rw), dtype=bool)
    max_t = 6.2
    eps = 0.0022

    for _ in range(44):
        p = ro + rd * t[..., None]
        d, _, _ = eval_fn(p, pose, expression, phase)
        newly_hit = (~hit) & (d < eps)
        hit |= newly_hit
        active = (~hit) & (t < max_t)
        if not np.any(active):
            break
        t = np.where(active, t + np.maximum(d, 0.001), t)

    # Evaluate final hit surface, normals, and PBR shading
    p_hit = ro + rd * t[..., None]
    _, mat, prop_light = eval_fn(p_hit, pose, expression, phase)

    # Central-difference normals only on hit pixels (huge speedup!)
    rgb = np.zeros((rh, rw, 3), dtype=np.float32)
    alpha = np.zeros((rh, rw), dtype=np.float32)

    if np.any(hit):
        pts = p_hit[hit]
        mats = mat[hit]
        rds = rd[hit]
        ne = 0.0035
        dx = eval_fn(pts + np.array([ne, 0, 0], np.float32), pose, expression, phase)[0] - eval_fn(pts - np.array([ne, 0, 0], np.float32), pose, expression, phase)[0]
        dy = eval_fn(pts + np.array([0, ne, 0], np.float32), pose, expression, phase)[0] - eval_fn(pts - np.array([0, ne, 0], np.float32), pose, expression, phase)[0]
        dz = eval_fn(pts + np.array([0, 0, ne], np.float32), pose, expression, phase)[0] - eval_fn(pts - np.array([0, 0, ne], np.float32), pose, expression, phase)[0]
        nrm = _norm(np.stack([dx, dy, dz], axis=-1))
        view = -rds

        # Studio 3-point lighting (key + warm fill + crisp warm-gold Fresnel rim light)
        key_dir = _norm(np.array([0.55, 0.78, 0.65], dtype=np.float32))
        fill_dir = _norm(np.array([-0.68, 0.25, 0.45], dtype=np.float32))
        rim_dir = _norm(np.array([-0.45, 0.55, -0.78], dtype=np.float32))

        ndotl_key = np.clip(np.sum(nrm * key_dir, axis=-1), 0.0, 1.0)
        ndotl_fill = np.clip(np.sum(nrm * fill_dir, axis=-1), 0.0, 1.0)
        ndotl_rim = np.clip(np.sum(nrm * rim_dir, axis=-1), 0.0, 1.0)
        ndotv = np.clip(np.sum(nrm * view, axis=-1), 0.0, 1.0)
        fresnel = (1.0 - ndotv) ** 2.6

        # Half-vector specular for subtle matte-vinyl / metallic sheen
        h_key = _norm(key_dir + view)
        spec_matte = np.clip(np.sum(nrm * h_key, axis=-1), 0.0, 1.0) ** 14.0
        spec_metal = np.clip(np.sum(nrm * h_key, axis=-1), 0.0, 1.0) ** 48.0

        # Base albedo per material
        albedo = np.zeros((pts.shape[0], 3), dtype=np.float32)
        albedo[mats == 1] = np.array([0.13, 0.135, 0.15], dtype=np.float32)   # Matte charcoal-obsidian
        albedo[mats == 2] = np.array([0.78, 0.43, 0.22], dtype=np.float32)    # Warm terracotta-gold scarf
        albedo[mats == 3] = np.array([1.00, 0.96, 0.86], dtype=np.float32)    # Glowing cream eyes
        albedo[mats == 4] = np.array([0.92, 0.74, 0.34], dtype=np.float32)    # Brushed warm gold glasses/lantern
        albedo[mats == 5] = np.array([0.11, 0.12, 0.145], dtype=np.float32)   # Matte editorial cloak
        albedo[mats == 6] = np.array([1.00, 0.86, 0.44], dtype=np.float32)    # Glowing lantern/spark

        is_dark_bg = (bg_theme == "dark")
        rim_boost = 1.05 if is_dark_bg else 0.48
        amb_boost = 0.26 if is_dark_bg else 0.34
        rim_color = np.array([0.98, 0.78, 0.38], dtype=np.float32) if is_dark_bg else np.array([0.96, 0.86, 0.68], dtype=np.float32)

        # Combine diffuse + ambient + soft sheen + warm-gold Fresnel rim light
        lit = (
            albedo * (amb_boost + 0.78 * ndotl_key[..., None] + 0.24 * ndotl_fill[..., None])
            + np.array([0.22, 0.21, 0.20], dtype=np.float32) * spec_matte[..., None] * 0.42
            + rim_color * (fresnel * (0.45 + 0.85 * ndotl_rim) * rim_boost)[..., None]
        )

        # Metallic highlight on gold glasses / lantern frame
        is_metal = (mats == 4)
        if np.any(is_metal):
            lit[is_metal] += np.array([1.0, 0.90, 0.58], dtype=np.float32) * (spec_metal[is_metal][..., None] * 0.85)

        # Real 3D point light from glowing lantern or eureka spark!
        if prop_light is not None:
            lp = np.array(prop_light, dtype=np.float32)
            to_l = lp - pts
            dist_l = _length(to_l)
            l_dir = to_l / dist_l[..., None]
            atten = 1.0 / (1.0 + 3.2 * dist_l * dist_l)
            ndotl_p = np.clip(np.sum(nrm * l_dir, axis=-1), 0.0, 1.0)
            warm_glow = np.array([1.0, 0.74, 0.28], dtype=np.float32)
            lit += (albedo * 1.4 + 0.22) * warm_glow * (ndotl_p * atten * 1.35)[..., None]

        # Emissive override for eyes and glowing lantern/spark
        is_eye = (mats == 3)
        if np.any(is_eye):
            lit[is_eye] = np.array([1.0, 0.96, 0.88], dtype=np.float32) * (0.88 + 0.14 * ndotv[is_eye][..., None])
        is_emit = (mats == 6)
        if np.any(is_emit):
            lit[is_emit] = np.array([1.0, 0.90, 0.55], dtype=np.float32) * (0.95 + 0.25 * ndotv[is_emit][..., None])

        # Soft tone mapping + gamma
        lit = np.clip(lit, 0.0, 1.0)
        lit = np.power(lit, 1.0 / 1.12)
        rgb[hit] = lit
        alpha[hit] = 1.0

    # Soft ground contact shadow projected onto plane y = -0.78 (light bg) or subtle warm glow (dark bg)
    ground_y = -0.80 if character.upper() == "B" else -0.74
    valid_g = (~hit) & (rd[..., 1] < -0.02)
    if np.any(valid_g):
        tg = (ground_y - ro[1]) / np.where(valid_g, rd[..., 1], -1.0)
        pg = ro + rd * tg[..., None]
        rad2 = (pg[..., 0] / 0.34) ** 2 + (pg[..., 2] / 0.28) ** 2
        sh = np.where(valid_g & (tg > 0) & (rad2 < 1.6), np.exp(-rad2 * 2.4), 0.0)
        if bg_theme == "dark":
            # Subtle warm-gold ground reflection under traveler
            sh_a = sh * 0.22
            rgb = np.where((sh_a > 0.01)[..., None], np.array([0.85, 0.65, 0.30], dtype=np.float32), rgb)
            alpha = np.maximum(alpha, sh_a)
        else:
            sh_a = sh * 0.24
            rgb = np.where((sh_a > 0.01)[..., None], np.array([0.16, 0.14, 0.12], dtype=np.float32), rgb)
            alpha = np.maximum(alpha, sh_a)

    # Assemble RGBA image
    rgba = np.zeros((rh, rw, 4), dtype=np.uint8)
    rgba[..., :3] = (np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8)
    rgba[..., 3] = (np.clip(alpha, 0.0, 1.0) * 255.0).astype(np.uint8)
    img = Image.fromarray(rgba, mode="RGBA")

    # Add soft volumetric bloom around emissive lantern/spark (if present)
    if prop_light is not None:
        emit_mask = np.where(hit & (mat == 6), 255, 0).astype(np.uint8)
        if np.any(emit_mask):
            glow = Image.new("RGBA", (rw, rh), (255, 205, 92, 0))
            glow.putalpha(Image.fromarray(emit_mask, mode="L").filter(ImageFilter.GaussianBlur(radius=18 * supersample)))
            img = Image.alpha_composite(glow, img)

    if supersample > 1:
        img = img.resize((width, height), Image.Resampling.LANCZOS)
    return img


# ---------------------------------------------------------------------------
# Timeline-Driven Video Compositor
# ---------------------------------------------------------------------------

def _render_char_frame_worker(args: tuple) -> tuple[int, bytes, int, int]:
    idx, character, sw, sh, yaw, pitch, pose, expr, phase, bg_theme, px, py = args
    sp = render_character_sprite(
        character,
        width=sw,
        height=sh,
        yaw_deg=yaw,
        pitch_deg=pitch,
        pose=pose,
        expression=expr,
        phase=phase,
        bg_theme=bg_theme,
        supersample=1,
    )
    return idx, sp.tobytes(), px, py


def composite_character_onto_video(
    src_mp4: Path,
    dst_mp4: Path,
    *,
    character: str,
    bg_theme: str,
    keyframes: list[dict[str, Any]],
    sprite_size: tuple[int, int] = (250, 330),
    pos_xy: tuple[int, int] = (760, 440),
    char_fps: int = 8,
) -> Path:
    """
    Overlay an animated 3D multi-angle character onto an existing MP4 video while
    preserving original audio, resolution, and 30fps smoothness. Uses multi-core
    ProcessPoolExecutor + quantized pose cache for fast rendering on Apple Silicon.
    """
    import os
    from concurrent.futures import ThreadPoolExecutor

    pr = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate,duration",
            "-of", "json", str(src_mp4),
        ],
        capture_output=True, text=True, check=True,
    )
    import json as _json
    st = _json.loads(pr.stdout)["streams"][0]
    W, H = int(st["width"]), int(st["height"])
    num, den = (int(x) for x in str(st["r_frame_rate"]).split("/"))
    fps = round(num / max(1, den))
    dur = float(st["duration"])

    sw, sh = sprite_size
    n_char_frames = max(1, int(math.ceil(dur * char_fps)))

    def _sample_kf(sec: float) -> dict[str, Any]:
        if sec <= keyframes[0]["t"]:
            return dict(keyframes[0])
        if sec >= keyframes[-1]["t"]:
            return dict(keyframes[-1])
        for i in range(len(keyframes) - 1):
            a, b = keyframes[i], keyframes[i + 1]
            if a["t"] <= sec <= b["t"]:
                u = (sec - a["t"]) / max(1e-4, b["t"] - a["t"])
                su = u * u * (3.0 - 2.0 * u)
                return {
                    "yaw": a["yaw"] + (b["yaw"] - a["yaw"]) * su,
                    "pitch": a["pitch"] + (b["pitch"] - a["pitch"]) * su,
                    "pose": a["pose"] if u < 0.72 else b["pose"],
                    "expression": a["expression"] if u < 0.72 else b["expression"],
                    "dx": a.get("dx", 0) + (b.get("dx", 0) - a.get("dx", 0)) * su,
                    "dy": a.get("dy", 0) + (b.get("dy", 0) - a.get("dy", 0)) * su,
                }
        return dict(keyframes[-1])

    # Deduplicate quantized (yaw, pitch, pose, expr, phase_bucket) frames for 2-3x extra speedup
    frame_keys: list[tuple] = []
    frame_pos: list[tuple[int, int]] = []
    unique_jobs: dict[tuple, tuple] = {}
    for ci in range(n_char_frames):
        sec = ci / float(char_fps)
        kf = _sample_kf(sec)
        phase_q = round(((sec / 3.2) % 1.0) * 12) / 12.0
        yaw_q = round(float(kf["yaw"]) / 2.0) * 2.0
        pitch_q = round(float(kf["pitch"]))
        key = (yaw_q, pitch_q, str(kf["pose"]), str(kf["expression"]), phase_q)
        frame_keys.append(key)
        px = int(round(pos_xy[0] + float(kf.get("dx", 0))))
        py = int(round(pos_xy[1] + float(kf.get("dy", 0))))
        frame_pos.append((px, py))
        if key not in unique_jobs:
            unique_jobs[key] = (
                len(unique_jobs), character, sw, sh, float(yaw_q), float(pitch_q),
                str(kf["pose"]), str(kf["expression"]), phase_q, bg_theme, px, py,
            )

    workers = max(2, min(8, (os.cpu_count() or 4)))
    print(
        f"🎨 [3D Char {character}] Rendering {len(unique_jobs)} unique frames (for {n_char_frames} timeline frames, {sw}x{sh}) on {workers} threads...",
        flush=True,
    )
    key_list = list(unique_jobs.keys())
    job_list = list(unique_jobs.values())
    rendered_map: dict[tuple, Image.Image] = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for idx, raw_bytes, _, _ in ex.map(_render_char_frame_worker, job_list):
            rendered_map[key_list[idx]] = Image.frombytes("RGBA", (sw, sh), raw_bytes)

    sprites: list[tuple[Image.Image, int, int]] = [
        (rendered_map[frame_keys[ci]], frame_pos[ci][0], frame_pos[ci][1])
        for ci in range(n_char_frames)
    ]

    # Stream source video frames -> alpha-composite character -> encode with original audio
    dec_cmd = [
        "ffmpeg", "-v", "error", "-i", str(src_mp4),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    enc_cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
        "-i", str(src_mp4),
        "-map", "0:v:0", "-map", "1:a:0?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart",
        "-shortest", str(dst_mp4),
    ]
    dec = subprocess.Popen(dec_cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    enc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert dec.stdout is not None and enc.stdin is not None

    frame_bytes = W * H * 3
    fi = 0
    try:
        while True:
            raw = dec.stdout.read(frame_bytes)
            if len(raw) < frame_bytes:
                break
            frame = Image.frombytes("RGB", (W, H), raw)
            ci = min(n_char_frames - 1, int((fi / float(fps)) * char_fps))
            sp, px, py = sprites[ci]
            frame.paste(sp, (px, py), sp)
            enc.stdin.write(frame.tobytes())
            fi += 1
    finally:
        dec.stdout.close()
        enc.stdin.close()
        dec.wait()
        rc = enc.wait()
        if rc != 0:
            err = enc.stderr.read().decode("utf-8", errors="ignore") if enc.stderr else ""
            raise RuntimeError(f"FFmpeg encode failed ({rc}): {err[-500:]}")

    mb = dst_mp4.stat().st_size / (1024 * 1024)
    print(f"  ✅ Composited {fi} frames -> {dst_mp4.relative_to(ROOT)} ({mb:.1f} MB)", flush=True)
    return dst_mp4


def render_turnaround_preview(out_path: Path) -> Path:
    """Render a quick visual contact sheet showing coded 3D Plan A (light bg) and Plan B (dark bg)."""
    w, h = 1200, 760
    sheet = Image.new("RGBA", (w, h), (244, 239, 230, 255))
    d = ImageDraw.Draw(sheet)
    # Bottom half dark midnight background for Plan B
    d.rectangle([0, h // 2, w, h], fill=(12, 16, 26, 255))

    a_specs = [
        (-28, "idle", "normal"),
        (-38, "think", "curious"),
        (0, "slump", "tired"),
        (24, "point", "happy"),
    ]
    for idx, (yaw, pose, expr) in enumerate(a_specs):
        sp = render_character_sprite("A", width=250, height=330, yaw_deg=yaw, pitch_deg=6, pose=pose, expression=expr, phase=0.2, bg_theme="light", supersample=2)
        sheet.alpha_composite(sp, (40 + idx * 290, 24))

    b_specs = [
        (35, "look_horizon", "normal"),
        (26, "lantern", "normal"),
        (0, "lantern_warm", "normal"),
        (-35, "walk", "normal"),
    ]
    for idx, (yaw, pose, expr) in enumerate(b_specs):
        sp = render_character_sprite("B", width=250, height=330, yaw_deg=yaw, pitch_deg=5, pose=pose, expression=expr, phase=0.25, bg_theme="dark", supersample=2)
        sheet.alpha_composite(sp, (40 + idx * 290, h // 2 + 24))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(out_path, quality=94)
    print(f"✅ Saved coded 3D turnaround sheet -> {out_path}", flush=True)
    return out_path


if __name__ == "__main__":
    if "--preview" in sys.argv:
        render_turnaround_preview(ROOT / "out" / "_char_preview" / "coded_3d_turnaround.jpg")
