"""Numba-accelerated contact queries for large-scale structural debris parking and landing.

Accelerates both large-block (`correction_static`) and small-block (`_small_contact`)
vertical contact queries against per-cell contiguous float32 entry arrays.
"""
import logging
import math
import os

import numpy as np

try:
    from numba import njit
except ImportError:
    njit = None

READY = False
_attempted = False
_static_contact_kernel = None
_small_contact_kernel = None


def _static_contact_py(
    lx,
    lz,
    local_bottoms,
    half,
    cx,
    cy,
    prev_y,
    cz,
    entries,
    owner,
    skin,
    drop,
    init_corr,
):
    correction = init_corr
    n_m = len(half)
    n_e = len(entries)
    max_e_top = -1e30
    for j in range(n_e):
        if int(entries[j, 0]) != owner:
            t = entries[j, 4]
            if t > max_e_top:
                max_e_top = t
    if max_e_top < -1e29:
        return correction

    for i in range(n_m):
        lb = np.float32(local_bottoms[i])
        bot = np.float32(lb + np.float32(cy))
        if (not drop) and bot > max_e_top:
            continue
        ceil = np.float32(np.float32(lb + np.float32(prev_y)) + np.float32(skin))
        mx = np.float32(lx[i] + np.float32(cx))
        mz = np.float32(lz[i] + np.float32(cz))
        mh = np.float32(half[i])
        for j in range(n_e):
            if int(entries[j, 0]) == owner:
                continue
            top = entries[j, 4]
            if top > ceil:
                continue
            if (not drop) and top < bot:
                continue
            rad = mh + entries[j, 3]
            dx = mx - entries[j, 1]
            if dx < 0.0:
                dx = -dx
            if dx >= rad:
                continue
            dz = mz - entries[j, 2]
            if dz < 0.0:
                dz = -dz
            if dz >= rad:
                continue
            d = float(np.float32(top - bot))
            if d > correction:
                correction = d
    return correction


def _small_contact_cell_py(x, z, half, ceiling, best, owner, entries):
    n_e = len(entries)
    b = best
    for j in range(n_e):
        if int(entries[j, 0]) == owner:
            continue
        y = entries[j, 4]
        if y < b or y > ceiling:
            continue
        rad = half + entries[j, 3]
        dx = x - entries[j, 1]
        if dx < 0.0:
            dx = -dx
        if dx >= rad:
            continue
        dz = z - entries[j, 2]
        if dz < 0.0:
            dz = -dz
        if dz >= rad:
            continue
        b = y
    return b


def warmup():
    global _attempted, READY, _static_contact_kernel, _small_contact_kernel
    if (
        _attempted
        or njit is None
        or os.getenv("SHRINE_NUMBA") == "0"
        or os.getenv("NUMBA_DISABLE_JIT") == "1"
    ):
        return READY
    _attempted = True
    try:
        _static_contact_kernel = njit(cache=True)(_static_contact_py)
        _small_contact_kernel = njit(cache=True)(_small_contact_cell_py)
        z_f32 = np.empty(0, dtype=np.float32)
        z_e = np.empty((0, 5), dtype=np.float32)
        _static_contact_kernel(z_f32, z_f32, z_f32, z_f32, 0.0, 0.0, 0.0, 0.0, z_e, 0, 0.06, False, -math.inf)
        _small_contact_kernel(0.0, 0.0, 0.5, 1.0, -math.inf, 0, z_e)
        READY = True
    except Exception:
        logging.getLogger(__name__).warning("Using NumPy static debris contact fallback", exc_info=True)
    return READY


def static_contact(lx, lz, local_bottoms, half, cx, cy, prev_y, cz, entries, owner, skin, drop, init_corr):
    if not READY or _static_contact_kernel is None:
        return None
    return float(
        _static_contact_kernel(
            lx,
            lz,
            local_bottoms,
            half,
            float(cx),
            float(cy),
            float(prev_y),
            float(cz),
            entries,
            int(owner),
            float(skin),
            bool(drop),
            float(init_corr),
        )
    )


def small_contact_cell(x, z, half, ceiling, best, owner, entries):
    if not READY or _small_contact_kernel is None:
        return None
    return float(_small_contact_kernel(float(x), float(z), float(half), float(ceiling), float(best), int(owner), entries))
