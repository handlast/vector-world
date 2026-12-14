"""VEC1 environment delta encoding: Numba kernel and reusable NumPy scanner."""
import logging
import os

import numpy as np

import shibuya_surfaces as surfaces
from shibuya_materials_128 import MAT16_STATE_SHIFT, pack_material16_array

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


def material_payload(material, crack, crack_shift):
    """Serialize negotiated material, state and crack bits for full and delta packets."""
    if crack_shift == surfaces.CRACK_SHIFT:
        return surfaces.pack_surfaces(material, crack)
    if material.dtype == np.uint16:
        return pack_material16_array(material, crack, material >> MAT16_STATE_SHIFT).astype("<u2", copy=False).tobytes()
    return (material if crack is None else material | (crack << 4)).tobytes()


class _NumpyScratch:
    """18 bytes per vector, retained only by the current bridge/scene."""

    def __init__(self, n):
        self.xyz = np.empty((n, 3), dtype=np.float32)
        self.peak = np.empty(n, dtype=np.float32)
        self.changed = np.empty(n, dtype=bool)
        self.mask = np.empty(n, dtype=bool)


def _pack_numpy(positions, offsets, active, colors, base_scale, last_pos, last_active,
                crack, last_crack, material, crack_shift, buffers):
    n = len(active)
    scratch = buffers.get("numpy")
    if scratch is None or len(scratch.changed) != n:
        scratch = buffers["numpy"] = _NumpyScratch(n)
    xyz, peak, changed, mask = scratch.xyz, scratch.peak, scratch.changed, scratch.mask

    # Compare against the last *sent* coordinates, not the previous simulation
    # step. Sub-threshold movement must accumulate until a delta is sent.
    np.add(positions, offsets, out=xyz)
    np.subtract(xyz, last_pos, out=xyz)
    np.abs(xyz, out=xyz)
    if xyz.max(initial=0) <= 0.02:
        changed.fill(False)
        moved = 0
    else:
        # Three strided ufuncs instead of one costly reduction per short row.
        np.maximum(xyz[:, 0], xyz[:, 1], out=peak)
        np.maximum(peak, xyz[:, 2], out=peak)
        np.greater(peak, 0.02, out=changed)
        moved = int(np.count_nonzero(changed))

    np.not_equal(active, last_active, out=mask)
    changed |= mask
    send_material = False
    if crack is not None and last_crack is not None:
        np.not_equal(crack, last_crack, out=mask)
        send_material = bool(mask.any())
        changed |= mask

    idx = np.flatnonzero(changed)
    if not len(idx):
        # As with the bridge's previous fallback, destroyed is consumed only
        # for a non-empty delta. No packet means no new counter or rule event.
        return 0, 0, 0, (), b""

    # Gather only changed rows. In particular an active/crack-only change
    # also transmits the current sub-threshold coordinates for that row.
    pos = (positions[idx] + offsets[idx]).astype("<f4", copy=False)
    enabled = active[idx]
    scale = np.where(enabled, base_scale[idx], 0).astype(np.uint32)
    rgba = (colors[idx].astype(np.uint32) & 0x00FFFFFF) | (scale << 24)
    parts = (idx.astype("<u4"), pos, rgba.astype("<u4", copy=False))
    materials = material_payload(material[idx], crack[idx], crack_shift) if send_material else b""

    # Preserve the old squared-norm calculation even for non-float32 inputs.
    squared = np.einsum("ij,ij->i", offsets, offsets, out=peak if offsets.dtype == np.float32 else None)
    np.greater(squared, 0.04, out=changed)
    np.logical_not(active, out=mask)
    changed |= mask
    destroyed = int(np.count_nonzero(changed))

    last_pos[idx] = pos
    last_active[idx] = enabled
    if send_material:
        last_crack[idx] = crack[idx]
    return len(idx), destroyed, moved, parts, materials


def env_delta_parts(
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
    *,
    _jit_only=False,
):
    """Return (count, destroyed, moved, columns, materials) for a locked stream.

    Columns borrow the encoder's scratch until its next call. Join them into
    the final immutable packet before unlocking. Ignore destroyed if count=0.
    """
    if (not READY or _scan_kernel is None
            or positions.dtype != np.float32 or offsets.dtype != np.float32
            or last_pos.dtype != np.float32 or colors.dtype != np.uint32 or base_scale.dtype != np.uint8):
        if _jit_only:
            return None
        return _pack_numpy(positions, offsets, active, colors, base_scale, last_pos, last_active,
                           crack, last_crack, material, crack_shift, buffers)
    n = len(active)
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
        parts = (out_idx[:k], out_pos[:k], out_rgba[:k])
        delta_material = out_mat[:k].tobytes() if any_crack_diff else b""
    else:
        parts = ()
        delta_material = b""
    return int(k), int(destroyed), int(diff_pos_count), parts, delta_material


def pack_env_delta(*args, **kwargs):
    """Legacy JIT-only API: immutable bytes on success, None without a compatible kernel."""
    result = env_delta_parts(*args, **kwargs, _jit_only=True)
    if result is None:
        return None
    count, destroyed, moved, parts, materials = result
    return count, destroyed, moved, b"".join(parts), materials
