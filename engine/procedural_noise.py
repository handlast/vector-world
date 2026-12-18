"""Deterministic, vectorized 3D procedural noise & cellular fracture fields.

Used by scene_destruction to break uniform spherical craters into jagged
masonry/concrete fracture rims and give falling rubble unique, non-repetitive
angular/velocity dispersion—without introducing nondeterminism or frame spikes.
"""
from __future__ import annotations

import numpy as np


def _hash3_unit(ix: np.ndarray, iy: np.ndarray, iz: np.ndarray, seed: int = 0) -> np.ndarray:
    """Fast deterministic integer lattice hash -> float32 in [0, 1]."""
    s_term = np.uint32((int(seed) * 1597334677) & 0xFFFFFFFF)
    with np.errstate(over="ignore"):
        h = (
            ix.astype(np.uint32) * np.uint32(374761393)
            + iy.astype(np.uint32) * np.uint32(668265263)
            + iz.astype(np.uint32) * np.uint32(2147483647)
            + s_term
        )
    h = (h ^ (h >> np.uint32(13))) * np.uint32(1274126177)
    h = h ^ (h >> np.uint32(16))
    return (h & np.uint32(0x00FFFFFF)).astype(np.float32) * np.float32(1.0 / 16777215.0)


def value_noise_3d(pts: np.ndarray, *, scale: float = 0.45, seed: int = 0) -> np.ndarray:
    """Smooth trilinear 3D lattice value noise in [-1, 1] for an (N, 3) array."""
    if len(pts) == 0:
        return np.empty(0, dtype=np.float32)
    p = np.asarray(pts, dtype=np.float32) * np.float32(scale)
    i0 = np.floor(p).astype(np.int32)
    f = p - i0
    # Quintic smoothstep for C2 continuity (no visible lattice creases)
    u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0)
    ix, iy, iz = i0[:, 0], i0[:, 1], i0[:, 2]
    ux, uy, uz = u[:, 0], u[:, 1], u[:, 2]

    c000 = _hash3_unit(ix, iy, iz, seed)
    c100 = _hash3_unit(ix + 1, iy, iz, seed)
    c010 = _hash3_unit(ix, iy + 1, iz, seed)
    c110 = _hash3_unit(ix + 1, iy + 1, iz, seed)
    c001 = _hash3_unit(ix, iy, iz + 1, seed)
    c101 = _hash3_unit(ix + 1, iy, iz + 1, seed)
    c011 = _hash3_unit(ix, iy + 1, iz + 1, seed)
    c111 = _hash3_unit(ix + 1, iy + 1, iz + 1, seed)

    c00 = c000 + (c100 - c000) * ux
    c10 = c010 + (c110 - c010) * ux
    c01 = c001 + (c101 - c001) * ux
    c11 = c011 + (c111 - c011) * ux
    c0 = c00 + (c10 - c00) * uy
    c1 = c01 + (c11 - c01) * uy
    return (c0 + (c1 - c0) * uz) * np.float32(2.0) - np.float32(1.0)


def fbm_3d(
    pts: np.ndarray,
    *,
    scale: float = 0.35,
    octaves: int = 3,
    lacunarity: float = 2.05,
    gain: float = 0.5,
    seed: int = 0,
) -> np.ndarray:
    """Multi-octave 3D fractal Brownian motion normalized to [-1, 1]."""
    if len(pts) == 0:
        return np.empty(0, dtype=np.float32)
    total = np.zeros(len(pts), dtype=np.float32)
    amp = 1.0
    norm = 0.0
    freq = float(scale)
    for o in range(max(1, int(octaves))):
        total += value_noise_3d(pts, scale=freq, seed=seed + o * 1013) * np.float32(amp)
        norm += amp
        freq *= lacunarity
        amp *= gain
    return np.clip(total / np.float32(max(1e-6, norm)), -1.0, 1.0)


def worley_crack_3d(pts: np.ndarray, *, cell_size: float = 2.4, seed: int = 0) -> np.ndarray:
    """Approximate 3D cellular fracture-seam field in [0, 1] (high along crack planes).

    Samples the local 2x2x2 nearest lattice cell jittered feature points (8-neighbor
    Voronoi approximation — fast in vectorized NumPy and produces sharp concrete
    block fracture seams without 27-neighbor overhead).
    """
    if len(pts) == 0:
        return np.empty(0, dtype=np.float32)
    p = np.asarray(pts, dtype=np.float32) * np.float32(1.0 / max(0.25, cell_size))
    base = np.floor(p - np.float32(0.5)).astype(np.int32)
    f1 = np.full(len(pts), 1e9, dtype=np.float32)
    f2 = np.full(len(pts), 1e9, dtype=np.float32)
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                cx = base[:, 0] + dx
                cy = base[:, 1] + dy
                cz = base[:, 2] + dz
                jx = cx.astype(np.float32) + _hash3_unit(cx, cy, cz, seed + 17) * np.float32(0.82) + np.float32(0.09)
                jy = cy.astype(np.float32) + _hash3_unit(cx, cy, cz, seed + 53) * np.float32(0.82) + np.float32(0.09)
                jz = cz.astype(np.float32) + _hash3_unit(cx, cy, cz, seed + 97) * np.float32(0.82) + np.float32(0.09)
                d = np.sqrt((p[:, 0] - jx) ** 2 + (p[:, 1] - jy) ** 2 + (p[:, 2] - jz) ** 2)
                closer = d < f1
                f2 = np.where(closer, f1, np.minimum(f2, d))
                f1 = np.where(closer, d, f1)
    edge = np.clip(f2 - f1, 0.0, 1.0)
    # Invert so 1.0 = right on a fracture seam, 0.0 = solid block interior
    return np.clip(1.0 - edge * np.float32(2.4), 0.0, 1.0)


def fracture_radius_field(
    pts: np.ndarray,
    center: np.ndarray,
    *,
    fbm_amp: float = 0.13,
    crack_amp: float = 0.09,
    seed: int = 0,
) -> np.ndarray:
    """Combined 3D fBm + Worley crack-seam radius multiplier in [1-amp, 1+amp]."""
    if len(pts) == 0:
        return np.empty(0, dtype=np.float32)
    c_seed = seed ^ (
        (int(round(float(center[0]) * 10)) * 73856093)
        ^ (int(round(float(center[1]) * 10)) * 19349663)
        ^ (int(round(float(center[2]) * 10)) * 83492791)
    )
    fbm = fbm_3d(pts, scale=0.38, octaves=3, seed=c_seed)
    cracks = worley_crack_3d(pts, cell_size=2.3, seed=c_seed + 313)
    # Cracks extend fracture slightly outward; block interiors resist slightly
    delta = fbm * np.float32(fbm_amp) + (cracks - np.float32(0.35)) * np.float32(crack_amp)
    cap = float(fbm_amp + crack_amp)
    return np.clip(np.float32(1.0) + delta, np.float32(1.0 - cap), np.float32(1.0 + cap))


def organic_seed_from_point(point, seq: int = 0) -> float:
    """Deterministic seed in [0, 1) from world point + sequence."""
    ix = np.array([int(round(float(point[0]) * 100))], dtype=np.int32)
    iy = np.array([int(round(float(point[1]) * 100))], dtype=np.int32)
    iz = np.array([int(round(float(point[2]) * 100))], dtype=np.int32)
    return round(float(_hash3_unit(ix, iy, iz, seed=int(seq) * 7919)[0]), 4)


def organic_vector_jitter(index: int, seed: int = 0, spread: float = 0.25) -> tuple[float, float, float]:
    """Deterministic 3D vector offset in [-spread, +spread] for unique debris tumble."""
    i = np.array([index], dtype=np.int32)
    z = np.zeros(1, dtype=np.int32)
    jx = (float(_hash3_unit(i, z, z, seed + 11)[0]) * 2.0 - 1.0) * spread
    jy = (float(_hash3_unit(i, z, z, seed + 29)[0]) * 2.0 - 1.0) * spread
    jz = (float(_hash3_unit(i, z, z, seed + 47)[0]) * 2.0 - 1.0) * spread
    return (jx, jy, jz)
