"""Numba-accelerated single-pass VEC1 environment delta scanner and packer.

Eliminates per-frame full-array (N, 3) temporary allocations and np.einsum scans
in ArenaBridge.vector_frame(), with an exact pure-NumPy fallback when Numba is
disabled or unavailable.
"""
import logging
import os

import numpy as np

try:
    from numba import njit
except ImportError:
    njit = None

READY = False
_attempted = False
_scan_kernel = None


def _scan_env_delta_py(
    positions,
    offsets,
    active,
    colors,
    base_scale,
    last_pos,
    last_active,
    crack,
    last_crack,
    material,
    crack_shift,
    has_crack,
    out_idx,
    out_pos,
    out_rgba,
    out_mat,
):
    n = len(active)
    k = 0
    destroyed = 0
    diff_pos_count = 0
    any_crack_diff = 0
    c_shift = np.uint16(crack_shift)
    for i in range(n):
        ox = offsets[i, 0]
        oy = offsets[i, 1]
        oz = offsets[i, 2]
        act = active[i]
        if (not act) or (ox * ox + oy * oy + oz * oz > 0.04):
            destroyed += 1

        px = np.float32(positions[i, 0] + ox)
        py = np.float32(positions[i, 1] + oy)
        pz = np.float32(positions[i, 2] + oz)

        dx = px - last_pos[i, 0]
        if dx < 0.0:
            dx = -dx
        dy = py - last_pos[i, 1]
        if dy < 0.0:
            dy = -dy
        dz = pz - last_pos[i, 2]
        if dz < 0.0:
            dz = -dz

        pos_changed = (dx > 0.02) or (dy > 0.02) or (dz > 0.02)
        if pos_changed:
            diff_pos_count += 1
        act_changed = act != last_active[i]
        crack_changed = False
        if has_crack:
            crack_changed = crack[i] != last_crack[i]

        if pos_changed or act_changed or crack_changed:
            out_idx[k] = np.uint32(i)
            out_pos[k, 0] = px
            out_pos[k, 1] = py
            out_pos[k, 2] = pz
            last_pos[i, 0] = px
            last_pos[i, 1] = py
            last_pos[i, 2] = pz
            last_active[i] = act
            scale = np.uint32(base_scale[i]) if act else np.uint32(0)
            out_rgba[k] = (np.uint32(colors[i]) & np.uint32(0x00FFFFFF)) | (scale << np.uint32(24))
            if has_crack:
                if crack_changed:
                    any_crack_diff = 1
                c_val = crack[i]
                last_crack[i] = c_val
                out_mat[k] = np.uint16(material[i]) | (np.uint16(c_val & 3) << c_shift)
            k += 1
    return k, destroyed, diff_pos_count, any_crack_diff


def warmup():
    global _attempted, READY, _scan_kernel
    if (
        _attempted
        or njit is None
        or os.getenv("SHRINE_NUMBA") == "0"
        or os.getenv("NUMBA_DISABLE_JIT") == "1"
    ):
        return READY
    _attempted = True
    try:
        _scan_kernel = njit(cache=True)(_scan_env_delta_py)
        z_f32 = np.zeros((0, 3), dtype=np.float32)
        z_b = np.zeros(0, dtype=np.bool_)
        z_u32 = np.zeros(0, dtype=np.uint32)
        z_u8 = np.zeros(0, dtype=np.uint8)
        _scan_kernel(
            z_f32, z_f32, z_b, z_u32, z_u8,
            z_f32, z_b, z_u8, z_u8, z_u8,
            4, False,
            z_u32, z_f32, z_u32, z_u8,
        )
        # Compile the wider Tokyo signature before the first live delta.
        z_u16 = np.zeros(0, dtype=np.uint16)
        _scan_kernel(
            z_f32, z_f32, z_b, z_u32, z_u8,
            z_f32, z_b, z_u8, z_u8, z_u16,
            8, True,
            z_u32, z_f32, z_u32, z_u16,
        )
        READY = True
    except Exception:
        logging.getLogger(__name__).warning("Using NumPy VEC1 delta fallback", exc_info=True)
    return READY


def pack_env_delta(
    positions,
    offsets,
    active,
    colors,
    base_scale,
    last_pos,
    last_active,
    crack,
    last_crack,
    material,
    crack_shift: int,
    buffers: dict,
):
    """Return (delta_count, destroyed, diff_pos_count, env_payload, delta_material) or None if unavailable."""
    if not READY or _scan_kernel is None:
        return None
    n = len(active)
    if (
        positions.dtype != np.float32
        or offsets.dtype != np.float32
        or last_pos.dtype != np.float32
        or colors.dtype != np.uint32
        or base_scale.dtype != np.uint8
    ):
        return None

    has_crack = crack is not None and last_crack is not None
    mat_dtype = np.dtype("<u2") if (has_crack and material.dtype == np.uint16) else np.dtype(np.uint8)
    out_idx = buffers.get("idx")
    if out_idx is None or len(out_idx) < n:
        out_idx = np.empty(n, dtype="<u4")
        out_pos = np.empty((n, 3), dtype="<f4")
        out_rgba = np.empty(n, dtype="<u4")
        out_mat = np.empty(n, dtype=mat_dtype)
        buffers["idx"] = out_idx
        buffers["pos"] = out_pos
        buffers["rgba"] = out_rgba
        buffers["mat"] = out_mat
    else:
        out_pos = buffers["pos"]
        out_rgba = buffers["rgba"]
        out_mat = buffers["mat"]
        if out_mat.dtype != mat_dtype:
            out_mat = np.empty(len(out_idx), dtype=mat_dtype)
            buffers["mat"] = out_mat

    if has_crack:
        c_arr = crack if crack.dtype == np.uint8 else crack.astype(np.uint8, copy=False)
        lc_arr = last_crack
        m_arr = material
    else:
        empty_u8 = buffers.get("empty_u8")
        if empty_u8 is None:
            empty_u8 = np.empty(0, dtype=np.uint8)
            buffers["empty_u8"] = empty_u8
        c_arr = empty_u8
        lc_arr = empty_u8
        m_arr = empty_u8

    k, destroyed, diff_pos_count, any_crack_diff = _scan_kernel(
        positions,
        offsets,
        active,
        colors,
        base_scale,
        last_pos,
        last_active,
        c_arr,
        lc_arr,
        m_arr,
        int(crack_shift),
        bool(has_crack),
        out_idx,
        out_pos,
        out_rgba,
        out_mat,
    )
    if k > 0:
        env_payload = (
            out_idx[:k].tobytes()
            + out_pos[:k].tobytes()
            + out_rgba[:k].tobytes()
        )
        delta_material = out_mat[:k].tobytes() if any_crack_diff else b""
    else:
        env_payload = b""
        delta_material = b""
    return int(k), int(destroyed), int(diff_pos_count), env_payload, delta_material
