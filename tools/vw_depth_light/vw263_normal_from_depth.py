"""VW-263: View-space normal reconstruction from depth diffs with edge fallback."""
from __future__ import annotations

import math


def normal_from_tangents(dx, dy) -> tuple[float, float, float]:
    """Compute unit normal dx x dy; reject degenerate tangents."""
    nx = dx[1] * dy[2] - dx[2] * dy[1]
    ny = dx[2] * dy[0] - dx[0] * dy[2]
    nz = dx[0] * dy[1] - dx[1] * dy[0]
    mag = (nx * nx + ny * ny + nz * nz) ** 0.5
    if not math.isfinite(mag) or mag < 1e-12:
        raise ValueError("degenerate_tangents")
    return (nx / mag, ny / mag, nz / mag)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def reconstruct_normal_at(
    pos_grid: list[list[tuple[float, float, float] | None]],
    x: int,
    y: int,
    discontinuity_threshold: float = 0.5,
) -> dict:
    """Reconstruct geometric display normal choosing minimum-depth-jump side.

    Returns dict with normal, confidence flag, and fallback reason when near
    missing background, depth cliff, or non-finite values.
    """
    h = len(pos_grid)
    w = len(pos_grid[0]) if h else 0
    c = pos_grid[y][x]
    if c is None or not all(math.isfinite(v) for v in c):
        return {"normal": None, "valid": False, "reason": "missing_center"}

    def get(ix: int, iy: int):
        if 0 <= ix < w and 0 <= iy < h:
            p = pos_grid[iy][ix]
            if p is not None and all(math.isfinite(v) for v in p):
                return p
        return None

    l, r = get(x - 1, y), get(x + 1, y)
    u, d = get(x, y - 1), get(x, y + 1)

    def pick_tangent(p_neg, p_pos):
        cands = []
        if p_neg is not None:
            cands.append((abs(c[2] - p_neg[2]), _sub(c, p_neg)))
        if p_pos is not None:
            cands.append((abs(p_pos[2] - c[2]), _sub(p_pos, c)))
        if not cands:
            return None, float("inf")
        cands.sort(key=lambda t: t[0])
        return cands[0][1], cands[0][0]

    tx, jx = pick_tangent(l, r)
    ty, jy = pick_tangent(d, u)
    if tx is None or ty is None:
        return {"normal": None, "valid": False, "reason": "missing_neighbor"}
    if jx > discontinuity_threshold or jy > discontinuity_threshold:
        return {"normal": None, "valid": False, "reason": "depth_discontinuity"}
    try:
        n = normal_from_tangents(tx, ty)
    except ValueError:
        return {"normal": None, "valid": False, "reason": "degenerate_tangents"}
    # Ensure normal faces camera (+Z in right-handed view space)
    if n[2] < 0.0:
        n = (-n[0], -n[1], -n[2])
    return {"normal": n, "valid": True, "reason": "ok"}


def angular_error_deg(n1: tuple[float, float, float], n2: tuple[float, float, float]) -> float:
    dot = max(-1.0, min(1.0, _dot(n1, n2)))
    return math.degrees(math.acos(dot))
