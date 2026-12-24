#!/usr/bin/env python3
"""VW-166 standalone deterministic offline checker for analytic city light formulas.

Strictly read-only / zero production imports. Reports CPU offline timing in ms only.
Does NOT represent GPU rendering, WebGL2 shaders, real GI, or live visual verification.
"""

from __future__ import annotations

import json
import math
import time
from typing import Dict, Tuple

Vec3 = Tuple[float, float, float]


def clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


def smoothstep(e0: float, e1: float, x: float) -> float:
    if not all(math.isfinite(z) for z in (e0,e1,x)) or e0 >= e1:
        raise ValueError("smoothstep requires finite ascending edges")
    t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def mix(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def mix3(a: Vec3, b: Vec3, t: float) -> Vec3:
    return (mix(a[0], b[0], t), mix(a[1], b[1], t), mix(a[2], b[2], t))


def hash01(a: int, b: int, c: int, seed: int = 20261224) -> float:
    h = ((a * 374761393) + (b * 668265263) + (c * 2246822519) + (seed * 1442695041)) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = h ^ (h >> 16)
    return (h & 0xFFFFFFFF) / 4294967296.0


# --- 2.1 Ambient Fill Candidates ---
def ambient_a1_hemi_canyon(
    ny: float,
    sky_col: Vec3,
    gnd_col: Vec3,
    urban_glow: Vec3,
    amb_i: float,
    night: float,
    lamp_on: float,
    a0: float = 0.28,
    a1: float = 0.32,
) -> Vec3:
    if not all(math.isfinite(z) for z in (ny,*sky_col,*gnd_col,*urban_glow,amb_i,night,lamp_on,a0,a1)) or min(*sky_col,*gnd_col,*urban_glow,amb_i,a0,a1)<0:
        raise ValueError("amb_i must be >= 0")
    t = clamp(0.5 * ny + 0.5, 0.0, 1.0)
    hemi = mix3(gnd_col, sky_col, t)
    canyon_w = (a0 + a1 * (1.0 - abs(clamp(ny, -1.0, 1.0)))) * clamp(night, 0.0, 1.0) * clamp(lamp_on, 0.0, 1.0)
    return (
        hemi[0] * amb_i + urban_glow[0] * canyon_w,
        hemi[1] * amb_i + urban_glow[1] * canyon_w,
        hemi[2] * amb_i + urban_glow[2] * canyon_w,
    )


def ambient_a2_height_dome(
    y: float,
    ny: float,
    sky_col: Vec3,
    gnd_col: Vec3,
    urban_glow: Vec3,
    amb_i: float,
    falloff_h: float = 18.0,
    y0: float = 0.0,
) -> Vec3:
    if not all(math.isfinite(z) for z in (y,ny,*sky_col,*gnd_col,*urban_glow,amb_i,falloff_h,y0)) or falloff_h <= 0.0 or min(*sky_col,*gnd_col,*urban_glow,amb_i)<0:
        raise ValueError("falloff_h must be > 0")
    t = clamp(0.5 * ny + 0.5, 0.0, 1.0)
    hemi = mix3(gnd_col, sky_col, t)
    h_fade = math.exp(-max(y - y0, 0.0) / falloff_h)
    w_orient = mix(0.52, 1.0, t)
    return (
        hemi[0] * amb_i + urban_glow[0] * h_fade * w_orient,
        hemi[1] * amb_i + urban_glow[1] * h_fade * w_orient,
        hemi[2] * amb_i + urban_glow[2] * h_fade * w_orient,
    )


# --- 2.2 Distance Attenuation Candidates ---
def atten_d1_windowed_inv_sq(r: float, radius: float, r_min: float = 0.5) -> float:
    if not all(math.isfinite(z) for z in (r,radius,r_min)) or radius < 1e-6 or r_min < 1e-6:
        raise ValueError("radius and r_min must be > 0")
    if r < 0.0:
        raise ValueError("r must be >= 0")
    if r >= radius:
        return 0.0
    u = r / radius
    w = clamp(1.0 - (u ** 4), 0.0, 1.0)
    return (w / max(r,r_min)) ** 2


def atten_d2_smoothstep_quad(r: float, radius: float) -> float:
    if not all(math.isfinite(z) for z in (r,radius)) or radius < 1e-6:
        raise ValueError("radius must be > 0")
    if r < 0.0:
        raise ValueError("r must be >= 0")
    if r >= radius:
        return 0.0
    s = 1.0 - smoothstep(0.0, radius, r)
    return s * s


def atten_d3_exp_hybrid(r: float, radius: float, lam: float) -> float:
    if not all(math.isfinite(z) for z in (r,radius,lam)) or radius < 1e-6 or lam < 1e-6:
        raise ValueError("radius and lam must be > 0")
    if r < 0.0:
        raise ValueError("r must be >= 0")
    if r >= radius:
        return 0.0
    cov = 1.0 - smoothstep(0.64 * radius, radius, r)
    return math.exp(-r / lam) * cov


# --- 2.3 Window Emissive Ratio Candidates ---
def window_w1_hash(bldg_id: int, floor_idx: int, cell_idx: int, p_occ: float, seed: int = 20261224) -> int:
    if not (0.0 <= p_occ <= 1.0):
        raise ValueError("p_occ must be in [0, 1]")
    if p_occ == 0.0:
        return 0
    if p_occ == 1.0:
        return 1
    return 1 if hash01(bldg_id, floor_idx, cell_idx, seed) < p_occ else 0


def window_w2_height_prob(
    floor_idx: int,
    total_floors: int,
    p0: float,
    p_ground: float = 0.25,
    p_top: float = 0.15,
    k_g: float = 2.0,
) -> float:
    if not all(math.isfinite(z) for z in (p0,p_ground,p_top,k_g)) or not isinstance(floor_idx,int) or not isinstance(total_floors,int) or not 0<=floor_idx<total_floors or total_floors <= 0 or k_g <= 0.0:
        raise ValueError("total_floors and k_g must be > 0")
    f = max(floor_idx, 0)
    top = p_top if f >= total_floors - 1 else 0.0
    return clamp(p0 + p_ground * math.exp(-f / k_g) + top, 0.0, 1.0)


def window_w3_clustered(
    bldg_id: int,
    floor_idx: int,
    cell_idx: int,
    p_occ: float,
    room_width: int = 3,
    alpha: float = 0.35,
    seed: int = 20261224,
) -> int:
    if not (0.0 <= p_occ <= 1.0) or not (0.0 <= alpha <= 1.0):
        raise ValueError("p_occ and alpha must be in [0, 1]")
    if not isinstance(room_width,int) or isinstance(room_width,bool) or room_width <= 0:
        raise ValueError("room_width must be > 0")
    if p_occ == 0.0:
        return 0
    if p_occ == 1.0:
        return 1
    grp = cell_idx // room_width
    ug = hash01(bldg_id, floor_idx, grp, seed + 17)
    uc = hash01(bldg_id, floor_idx, cell_idx, seed)
    # Mixing two uniforms is not uniform. Select a group or individual hash
    # with a third stable hash to preserve the marginal probability assumption.
    choose_cell = hash01(bldg_id,floor_idx,cell_idx,seed+31337) < alpha
    return 1 if (uc if choose_cell else ug) < p_occ else 0


# --- 2.4 Color Contrast Candidates ---
def luminance_rec709(c: Vec3) -> float:
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def chroma_preserve_luma(c_src: Vec3, c_target: Vec3, eps: float = 1e-4) -> Vec3:
    if not all(math.isfinite(z) and 0<=z<=1e6 for z in (*c_src,*c_target)) or not math.isfinite(eps) or eps<=0:
        raise ValueError("finite nonnegative relative RGB domain required")
    y_src = luminance_rec709(c_src)
    y_tgt = luminance_rec709(c_target)
    if y_tgt < eps: return c_src  # black target has no chroma to rescale
    scale = y_src / y_tgt
    return (c_target[0] * scale, c_target[1] * scale, c_target[2] * scale)


def soft_shoulder(c: Vec3, k: float = 0.35) -> Vec3:
    if not math.isfinite(k) or not 0<=k<=1e6 or not all(math.isfinite(z) and 0<=z<=1e6 for z in c):
        raise ValueError("finite nonnegative relative RGB and k, bounded at 1e6")
    return (
        c[0] / (1.0 + k * max(c[0], 0.0)),
        c[1] / (1.0 + k * max(c[1], 0.0)),
        c[2] / (1.0 + k * max(c[2], 0.0)),
    )


# --- 2.5 Day-Night Transition Candidates ---
def transition_t1_night_weight(sun_sin_elev: float, e0: float = -0.10, e1: float = 0.22) -> float:
    if not -1<=sun_sin_elev<=1 or not -1<=e0<e1<=1: raise ValueError("sun sine domain")
    return 1.0 - smoothstep(e0, e1, sun_sin_elev)


def transition_t2_weights(sun_sin_elev: float, a: float = -0.18, b: float = 0.04, c: float = 0.30) -> Tuple[float, float, float]:
    if not all(math.isfinite(z) for z in (sun_sin_elev,a,b,c)) or not -1<=sun_sin_elev<=1 or not (-1<=a < b < c<=1):
        raise ValueError("require a < b < c")
    w_dusk = smoothstep(a, b, sun_sin_elev) * (1.0 - smoothstep(b, c, sun_sin_elev))
    w_day = smoothstep(b, c, sun_sin_elev)
    rem = max(0.0, 1.0 - w_day)
    w_night = max(0.0, rem - w_dusk)
    s = w_day + w_dusk + w_night
    if s <= 0.0:
        return (0.0, 0.0, 1.0)
    return (w_day / s, w_dusk / s, w_night / s)


# --- 2.6 Local Grounding AO Candidates ---
def grounding_g1_base_ao(
    y: float,
    ny: float,
    s_ao: float = 0.22,
    h_ao: float = 2.4,
    ao_min: float = 0.55,
) -> float:
    if not all(math.isfinite(z) for z in (y,ny,h_ao,s_ao,ao_min)) or h_ao <= 0.0 or not (0.0 <= ao_min <= 1.0) or s_ao < 0.0:
        raise ValueError("invalid AO parameters")
    y_pos = max(y, 0.0)
    vert = 1.0 - abs(clamp(ny, -1.0, 1.0))
    return clamp(1.0 - s_ao * (1.0 - smoothstep(0.0, h_ao, y_pos)) * vert, ao_min, 1.0)


def grounding_g2_dual_radius(
    y: float,
    ny: float,
    s1: float = 0.18,
    h1: float = 0.4,
    s2: float = 0.14,
    h2: float = 2.8,
    ao_min: float = 0.50,
) -> float:
    if not all(math.isfinite(z) for z in (y,ny,h1,h2,s1,s2,ao_min)) or h1 <= 0.0 or h2 <= 0.0 or s1<0 or s2<0 or not (0.0 <= ao_min <= 1.0):
        raise ValueError("invalid dual-radius AO parameters")
    y_pos = max(y, 0.0)
    vert = 1.0 - abs(clamp(ny, -1.0, 1.0))
    occl = (s1 * math.exp(-y_pos / h1) + s2 * math.exp(-y_pos / h2)) * vert
    return clamp(1.0 - occl, ao_min, 1.0)


def eval_pipeline(
    base_lit: Vec3,
    wp: Vec3,
    normal: Vec3,
    dist: float,
    emitter_dist: float,
    bldg_id: int,
    floor_idx: int,
    cell_idx: int,
    enabled: bool = True,
    blend: float = 1.0,
    fade_start: float = 42.0,
    max_dist: float = 195.0,
    fade_end: float = 165.0,
    sun_sin_elev: float = -0.25,
    p_occ: float = 0.35,
    shoulder_k: float = 0.35,
    surface_sem: str = "CONCRETE",
    surf_state: int = 0,
    window_role: bool = False,
    emitter_present: bool = False,
    y_ground: float = 0.0,
) -> Vec3:
    if not enabled or blend == 0.0 or (surf_state & 4) or surface_sem in ("EXCLUDED","WATER","FOLIAGE","TURF"):
        return base_lit
    if not all(math.isfinite(z) for z in (blend,dist,fade_start,fade_end,max_dist,y_ground,*wp,*normal,*base_lit)) or not (0<=fade_start<fade_end<=max_dist and dist>=0 and 0<=blend<=1 and abs(math.hypot(*normal)-1)<1e-6):
        raise ValueError("pipeline distance/weight/normal domain")
    if dist >= fade_end: return base_lit
    fade = 1.0 - smoothstep(fade_start, fade_end, dist)
    _, _, w_night = transition_t2_weights(sun_sin_elev)
    amb = ambient_a1_hemi_canyon(
        normal[1],
        (0.12, 0.12, 0.12),
        (0.08, 0.08, 0.08),
        (0.04, 0.04, 0.04),
        0.5,
        w_night,
        1.0,
    )
    ao = grounding_g1_base_ao(wp[1]-y_ground, normal[1])
    # Role and emitter presence must come from the caller, never fabricate a window/light at every surface.
    win = window_w3_clustered(bldg_id, floor_idx, cell_idx, p_occ) * 0.25 * w_night if window_role else 0.0
    att = atten_d2_smoothstep_quad(emitter_dist, 24.0) * 0.30 * w_night if emitter_present else 0.0
    raw = (
        base_lit[0] * ao + (amb[0] + att + win) * ao,
        base_lit[1] * ao + (amb[1] + att + win) * ao,
        base_lit[2] * ao + (amb[2] + att + win) * ao,
    )
    comp = soft_shoulder(raw, shoulder_k)
    t = clamp(blend, 0.0, 1.0) * fade
    return mix3(base_lit, (max(comp[0], 0.0), max(comp[1], 0.0), max(comp[2], 0.0)), t)


def run_checks() -> Dict[str, object]:
    t0 = time.perf_counter()
    iters = 5000
    for i in range(iters):
        d = (i % 200) * 1.0
        ed = (i % 30) * 1.0
        out = eval_pipeline(
            (0.2, 0.22, 0.28),
            (float(i % 10), float(i % 15), 2.0),
            (1.0, 0.0, 0.0),
            d,
            ed,
            i % 7,
            i % 12,
            i % 8,
        )
        assert all(math.isfinite(c) and c >= 0.0 for c in out)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "status": "OFFLINE_MATH_PASS",
        "iterations": iters,
        "cpu_total_ms": round(elapsed_ms, 3),
        "cpu_per_eval_ms": round(elapsed_ms / iters, 6),
        "gpu_verified": False,
    }


if __name__ == "__main__":
    print(json.dumps(run_checks(), indent=2))
