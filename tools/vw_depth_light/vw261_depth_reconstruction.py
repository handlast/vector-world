"""VW-261: View-space position reconstruction from display depth (pure CPU).

Supports perspective and orthographic projections, pixel-center unprojection,
explicit reverse-Z mode, background clear sentinel rejection, and non-finite
input rejection. Never treats raw depth decimals as world distances.
"""
from __future__ import annotations

import math


def linearize_depth(
    depth_01: float,
    near: float,
    far: float,
    reverse_z: bool = False,
) -> float:
    """Convert depth in [0, 1] to positive view-space distance Z along -Z view axis."""
    if not (math.isfinite(depth_01) and math.isfinite(near) and math.isfinite(far)):
        raise ValueError("non_finite_input")
    if near <= 0.0 or far <= near:
        raise ValueError("invalid_planes")
    if depth_01 < 0.0 or depth_01 > 1.0:
        raise ValueError("depth_out_of_range")
    d = (1.0 - depth_01) if reverse_z else depth_01
    z_ndc = 2.0 * d - 1.0
    denom = far + near - z_ndc * (far - near)
    if abs(denom) < 1e-12:
        raise ValueError("singular_projection")
    return (2.0 * near * far) / denom


def reconstruct_view_pos_perspective(
    px: float,
    py: float,
    depth_01: float,
    width: int,
    height: int,
    fov_y_rad: float,
    near: float,
    far: float,
    reverse_z: bool = False,
    clear_sentinel: float | None = None,
) -> tuple[float, float, float] | None:
    """Reconstruct right-handed view-space (x, y, z) with camera looking down -Z."""
    if width <= 0 or height <= 0:
        raise ValueError("invalid_viewport")
    if not (0.0 < fov_y_rad < math.pi):
        raise ValueError("invalid_fov")
    if clear_sentinel is not None and abs(depth_01 - clear_sentinel) <= 1e-9:
        return None
    z_pos = linearize_depth(depth_01, near, far, reverse_z=reverse_z)
    aspect = float(width) / float(height)
    tan_half = math.tan(0.5 * fov_y_rad)
    ndc_x = 2.0 * ((px + 0.5) / float(width)) - 1.0
    ndc_y = 1.0 - 2.0 * ((py + 0.5) / float(height))
    vx = ndc_x * aspect * tan_half * z_pos
    vy = ndc_y * tan_half * z_pos
    vz = -z_pos
    return (vx, vy, vz)


def reconstruct_view_pos_ortho(
    px: float,
    py: float,
    depth_01: float,
    width: int,
    height: int,
    left: float,
    right: float,
    bottom: float,
    top: float,
    near: float,
    far: float,
    reverse_z: bool = False,
) -> tuple[float, float, float]:
    """Reconstruct view-space (x, y, z) for an orthographic camera."""
    if width <= 0 or height <= 0 or right <= left or top <= bottom or far <= near:
        raise ValueError("invalid_ortho_frustum")
    if not math.isfinite(depth_01) or depth_01 < 0.0 or depth_01 > 1.0:
        raise ValueError("depth_out_of_range")
    d = (1.0 - depth_01) if reverse_z else depth_01
    u = (px + 0.5) / float(width)
    v = 1.0 - (py + 0.5) / float(height)
    vx = left + u * (right - left)
    vy = bottom + v * (top - bottom)
    vz = -(near + d * (far - near))
    return (vx, vy, vz)


def project_perspective_to_depth(
    z_view: float,
    near: float,
    far: float,
    reverse_z: bool = False,
) -> float:
    """Independent analytic forward projection of view-space z_view (< 0) to depth [0, 1]."""
    if z_view >= 0.0:
        raise ValueError("z_view_must_be_negative")
    z_pos = -z_view
    z_ndc = (far + near - (2.0 * near * far) / z_pos) / (far - near)
    d = 0.5 * (z_ndc + 1.0)
    return (1.0 - d) if reverse_z else d


def max_roundtrip_error(
    z_samples: list[float],
    near: float,
    far: float,
    quant_bits: int = 24,
    reverse_z: bool = False,
) -> dict:
    """Measure absolute and relative reconstruction error under depth quantization."""
    levels = (1 << quant_bits) - 1
    max_abs = 0.0
    max_rel = 0.0
    for z in z_samples:
        d = project_perspective_to_depth(z, near, far, reverse_z=reverse_z)
        dq = round(max(0.0, min(1.0, d)) * levels) / levels
        z_rec = -linearize_depth(dq, near, far, reverse_z=reverse_z)
        err = abs(z_rec - z)
        rel = err / abs(z)
        if err > max_abs:
            max_abs = err
        if rel > max_rel:
            max_rel = rel
    return {"quant_bits": quant_bits, "reverse_z": reverse_z, "max_abs_err": max_abs, "max_rel_err": max_rel}
