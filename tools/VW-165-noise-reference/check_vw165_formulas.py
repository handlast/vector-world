#!/usr/bin/env python3
"""VW-165 standalone offline math reference for continuous surface & multi-scale noise.

NOT a production shader, NOT GPU timing, NOT visual acceptance.
Timing is reported strictly in ms (headless Python CPU reference evaluation only).
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Tuple

Vec3 = Tuple[float, float, float]


def clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else (hi if x > hi else x)


def fract(x: float) -> float:
    return x - math.floor(x)


def smoothstep(e0: float, e1: float, x: float) -> float:
    if not all(math.isfinite(v) for v in (e0,e1,x)) or e1 <= e0:
        raise ValueError("smoothstep requires finite increasing edges")
    t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def dot3(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm3(v: Vec3) -> Vec3:
    if not all(math.isfinite(x) for x in v): raise ValueError("nonfinite vector")
    l = math.hypot(*v)
    if l < 1e-12:
        return (0.0, 1.0, 0.0)
    return (v[0] / l, v[1] / l, v[2] / l)


def h21(px: float, py: float) -> float:
    qx, qy, qz = fract(px * 0.1031), fract(py * 0.1031), fract(px * 0.1031)
    d = qx * (qy + 33.33) + qy * (qz + 33.33) + qz * (qx + 33.33)
    qx += d
    qy += d
    qz += d
    return fract((qx + qy) * qz)


def vn2(px: float, py: float) -> float:
    ix, iy = math.floor(px), math.floor(py)
    fx, fy = px - ix, py - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = h21(ix, iy)
    b = h21(ix + 1.0, iy)
    c = h21(ix, iy + 1.0)
    d = h21(ix + 1.0, iy + 1.0)
    return (a * (1.0 - ux) + b * ux) * (1.0 - uy) + (c * (1.0 - ux) + d * ux) * uy


def map_vector_material_to_sem(m_idx: int) -> str:
    """Mirror VW-150 tw_live_material_bridge.js exclusion contract."""
    if not isinstance(m_idx, int) or isinstance(m_idx, bool) or m_idx < 0 or m_idx > 63:
        return "EXCLUDED"
    if m_idx == 15:
        return "ASPHALT"
    fam = m_idx >> 3
    if fam == 0:
        return "CONCRETE"
    if fam == 1:
        return "GLASS" if m_idx <= 12 else "EXCLUDED"  # 13,14 water
    if fam == 2:
        return "SIGN_EMIS"
    if fam == 3:
        return "METAL"
    if fam == 4:
        if m_idx in (32, 33):
            return "ASPHALT"
        if m_idx == 34:
            return "PAINT"
        return "SIDEWALK"
    if fam == 5:
        return "CLADDING"
    if fam == 6:
        return "CLADDING" if m_idx <= 51 else "WOOD_ACCENT"
    if fam == 7:
        return "BARK" if m_idx == 59 else "EXCLUDED"  # 56-58, 60-63 foliage/turf
    return "EXCLUDED"


def hard_axis_uv(p: Vec3, n: Vec3) -> Tuple[float, float]:
    if abs(n[1]) > 0.5:
        return (p[0], p[2])
    if abs(n[0]) > 0.5:
        return (p[2], p[1])
    return (p[0], p[1])


def triplanar_weights(n: Vec3, k_tri: float = 4.0) -> Vec3:
    if not math.isfinite(k_tri) or not 1.0 <= k_tri <= 12.0 or math.hypot(*n) < 1e-12:
        raise ValueError("normal and exponent must be in domain")
    n = norm3(n)
    wx = abs(n[0]) ** k_tri
    wy = abs(n[1]) ** k_tri
    wz = abs(n[2]) ** k_tri
    s = wx + wy + wz
    return (wx / s, wy / s, wz / s)


def band_limited_fbm_2d(
    u: float,
    v: float,
    f0: float,
    fp: float,
    octs: int = 4,
    lacunarity: float = 2.07,
    persistence: float = 0.5,
    c0: float = 0.20,
    c1: float = 0.50,
) -> float:
    if not all(math.isfinite(x) for x in (u,v,f0,fp,lacunarity,persistence,c0,c1)):
        raise ValueError("nonfinite noise parameters")
    if not (0 < f0 <= 1e6 and max(abs(u),abs(v)) <= 1e6 and 0 <= fp <= 1e6 and isinstance(octs,int) and not isinstance(octs,bool) and 1 <= octs <= 4 and 1 < lacunarity <= 8 and 0 < persistence <= 1 and 0 <= c0 < c1 <= 0.5):
        raise ValueError("noise domain")
    # Fixed denominator, including octaves removed by the footprint window.
    # Renormalizing by active octaves jumps at every cutoff.
    total_amp = sum(persistence ** i for i in range(octs))
    total = 0.0
    for i in range(octs):
        f = f0 * lacunarity ** i
        if fp * f >= c1: break
        fade = 1.0 - smoothstep(c0, c1, fp * f)
        total += persistence ** i * fade * (2.0 * vn2(u*f, v*f)-1.0)
    return total / total_amp


def triplanar_fbm(
    p: Vec3,
    n: Vec3,
    f0: float,
    fp: float,
    k_tri: float = 4.0,
    octs: int = 4,
    lacunarity: float = 2.07,
    persistence: float = 0.5,
    c0: float = 0.20,
    c1: float = 0.50,
) -> float:
    weights = triplanar_weights(n,k_tri)
    uv = ((p[2],p[1]),(p[0],p[2]),(p[0],p[1]))
    # Only exact zero weights skip work. No normal threshold that changes result.
    return sum(w*band_limited_fbm_2d(*q,f0,fp,octs,lacunarity,persistence,c0,c1)
               for w,q in zip(weights,uv) if w>0.0)


def apply_bump_safe(
    ng: Vec3,
    grad_tangent: Vec3,
    det: float,
    allow_bump: bool,
    det_eps: float = 1e-8,
    max_tilt_deg: float = 35.0,
) -> Vec3:
    if not allow_bump or abs(det) < det_eps:
        return ng
    if not all(math.isfinite(x) for x in (*ng,*grad_tangent,det,det_eps,max_tilt_deg)) or max(abs(x) for x in grad_tangent)>1e6 or not (0 <= max_tilt_deg < 90 and det_eps>0):
        raise ValueError("invalid bump inputs")
    if abs(math.hypot(*ng)-1.0)>1e-6: raise ValueError("unit geometry normal required")
    # Project even an imperfect incoming gradient to tangent; limit its length
    # to tan(theta_max), then normalize Ng - g_tan. Avoid projecting a reversed
    # normal with zero tangent (the prior code could emit an invalid cone).
    gdot=dot3(grad_tangent,ng)
    g=tuple(x-gdot*n for x,n in zip(grad_tangent,ng))
    size=math.hypot(*g)
    cap=math.tan(math.radians(max_tilt_deg))
    factor=min(1.0,cap/size) if size>0 else 0.0
    return norm3(tuple(n-x*factor for n,x in zip(ng,g)))


def eval_surface_noise(
    base_lit: Vec3,
    p_w: Vec3,
    ng: Vec3,
    view_dir: Vec3,
    m_idx: int,
    surf_state: int,
    dist: float,
    fp: float,
    *,
    blend: float = 1.0,
    f0: float = 5.5,
    h_scale: float = 0.0018,
    rough_0: float = 0.86,
    spec_0: float = 0.04,
    wetness: float = 0.0,
    rough_wet: float = 0.22,
    spec_wet: float = 0.16,
    d_dark: float = 0.12,
    delta_r: float = 0.08,
    d0: float = 42.0,
    d1: float = 165.0,
    d_exit: float = 195.0,
    bf0: float = 0.008,
    bf1: float = 0.045,
    grime_h0: float = 0.2,
    grime_h1: float = 2.4,
    k_tri: float = 4.0,
    h_max: float = 0.005,
    max_tilt_deg: float = 35.0,
    det: float = 1.0,
    h_grad: Vec3 = (0.0, 0.0, 0.0),
    y_ground: float = 0.0,
) -> dict:
    if not all(math.isfinite(x) for x in (blend,dist,d0,d1,d_exit)) or not (0<=d0<d1<=d_exit and dist>=0): raise ValueError("distance/fade domain")
    blend_c = clamp(blend, 0.0, 1.0)
    if blend_c == 0.0 or dist >= d1 or (surf_state & 4) != 0:
        return {
            "skipped": True,
            "sem": map_vector_material_to_sem(m_idx),
            "color": base_lit,
            "normal": ng,
            "rough": rough_0,
            "spec": spec_0,
            "wear": 0.0,
            "damp": 0.0,
            "noise": 0.0,
        }
    sem = map_vector_material_to_sem(m_idx)
    if sem == "EXCLUDED":
        return {
            "skipped": True,
            "sem": sem,
            "color": base_lit,
            "normal": ng,
            "rough": rough_0,
            "spec": spec_0,
            "wear": 0.0,
            "damp": 0.0,
            "noise": 0.0,
        }

    if (not all(math.isfinite(x) for x in (*base_lit,*p_w,*ng,*view_dir,*h_grad,fp,h_scale,rough_0,spec_0,wetness,rough_wet,spec_wet,d_dark,delta_r,y_ground,h_max))
       or abs(math.hypot(*ng)-1)>1e-6 or abs(math.hypot(*view_dir)-1)>1e-6 or fp<0 or not (0<=rough_0<=1 and 0<=spec_0<=1 and 0<=rough_wet<=1 and 0<=spec_wet<=1 and 0<=wetness<=1 and 0<=d_dark<=1 and h_max>=0)):
        raise ValueError("surface input domain")
    dist_fade = 1.0 - smoothstep(d0, d1, dist)
    b = clamp(blend_c * dist_fade, 0.0, 1.0)
    g = triplanar_fbm(p_w, ng, f0, fp, k_tri=k_tri)

    m_h = 1.0 - smoothstep(grime_h0, grime_h1, p_w[1]-y_ground)
    m_s = clamp(1.0 - abs(ng[1]), 0.0, 1.0)
    wear = clamp(m_h * m_s * (0.5 + 0.5 * (g * 0.5 + 0.5)), 0.0, 1.0)

    upward = smoothstep(0.80, 0.90, ng[1])
    damp = clamp(smoothstep(0.25, 0.75, 0.55 + 0.35 * g) * clamp(wetness, 0.0, 1.0) * upward, 0.0, 1.0)

    tint = 1.0 + (1.0 - d_dark * wear - 1.0) * b
    color_out = (base_lit[0] * tint, base_lit[1] * tint, base_lit[2] * tint)
    rough_target = clamp(rough_0 + (rough_wet - rough_0) * damp + delta_r * wear, 0.04, 0.98)
    rough_out = rough_0 + (rough_target-rough_0)*b
    spec_out = clamp(spec_0 + (spec_wet - spec_0) * (damp * b), 0.0, 1.0)

    allow_bump = ((surf_state & 4) == 0) and sem not in ("SIGN_EMIS", "PAINT")
    bf = (1.0 - smoothstep(bf0, bf1, fp)) * smoothstep(0.05, 0.25, abs(dot3(ng, view_dir)))
    eff_scale = clamp(abs(h_scale), 0.0, h_max) * bf * b
    # Caller provides gradient of bounded unitless noise in 1/m; this exemplar
    # treats attenuation as locally constant, not an analytic derivative of the complete field.
    scaled_grad = tuple(x*eff_scale for x in h_grad)
    n_out = apply_bump_safe(ng, scaled_grad, det, allow_bump, max_tilt_deg=max_tilt_deg)

    return {
        "skipped": False,
        "sem": sem,
        "color": color_out,
        "normal": n_out,
        "rough": rough_out,
        "spec": spec_out,
        "wear": wear,
        "damp": damp,
        "noise": g,
    }


def run_benchmark(iterations: int = 1000) -> float:
    t0 = time.perf_counter()
    for i in range(iterations):
        eval_surface_noise(
            (0.5, 0.5, 0.5),
            (i * 0.01, 1.2, 3.4),
            (0.0, 0.0, 1.0),
            (0.0, 0.0, 1.0),
            0,
            0,
            18.0,
            0.005,
        )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return elapsed_ms


def main() -> int:
    ms_total = run_benchmark(1000)
    report = {
        "task_id": "VW-165",
        "scope": "offline_python_cpu_math_reference_only",
        "gpu_verified": False,
        "iterations": 1000,
        "cpu_eval_total_ms": round(ms_total, 3),
        "cpu_eval_per_sample_ms": round(ms_total / 1000.0, 6),
        "note": "CPU Python reference time in ms; NOT WebGL2 GPU frame time.",
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
