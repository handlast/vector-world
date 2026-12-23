"""Rigid local frames shared by VEC1 shells, surface hits and occupancy.

Centers stay in world space for the hash, renderer and gameplay. Basis rows
are the world-space local unit vectors. Rotation is per owner, never a world
resampling pass or an extra per-vector network stream.
"""
from __future__ import annotations

import math
import numpy as np


def rigid_basis(forward, up=(0., 1., 0.)):
    """Build a proper frame, including a tilted axis when authored that way."""
    x = np.asarray(forward, dtype=float)
    z = np.cross(x, up)
    if (x.shape != (3,) or not np.isfinite([x, z]).all()
            or min(np.linalg.norm(x), np.linalg.norm(z)) < 1e-8):
        raise ValueError("invalid building axes")
    x = x / np.linalg.norm(x)
    z /= np.linalg.norm(z)
    return np.stack((x, np.cross(z, x), z))


def rectangle_lattice(rings, cell):
    """Reject non-rectangles instead of overwriting corners, holes or setbacks.

    Use the measured edge, canonicalized for ring order. Keep both outside
    faces on the survey, distributing sub-cell excess over the internal bays
    (like the existing vertical lattice). Never leave cracks between cells.
    """
    points = np.asarray(rings[0], dtype=float)
    if len(rings) != 1 or points.shape != (4, 2):
        raise ValueError("oriented footprint needs a single four-corner ring")
    edges = np.roll(points, -1, axis=0) - points
    dx, dz = max((tuple(e if tuple(e) > (0, 0) else -e) for e in edges),
                 key=lambda e: (math.hypot(*e), e))
    basis = rigid_basis((dx, 0., dz))
    flat = basis[::2, ::2]
    uv = points @ flat.T
    lo, hi = uv.min(axis=0), uv.max(axis=0)
    corners = uv > (lo+hi)/2
    if (len(np.unique(corners, axis=0)) != 4 or np.min(hi-lo) < 2*cell
            or np.max(abs(uv - np.where(corners, hi, lo))) > .012
            or np.any(np.count_nonzero(corners ^ np.roll(corners, -1, axis=0), axis=1) != 1)):
        raise ValueError("survey is not rectangular within centimetre tolerance")
    axes = [np.linspace(l+cell/2, h-cell/2, math.ceil((h-l)/cell)) for l,h in zip(lo,hi)]
    grid = np.stack(np.meshgrid(*axes), axis=-1) @ flat
    return grid[...,0], grid[...,1], basis


class FrameIndex:
    """Scene-immutable group table. Slot zero means the legacy world frame."""
    def __init__(self, game, half_sizes):
        self.keys = np.zeros(len(half_sizes), dtype=np.uint8)
        self.bases = [np.eye(3)]
        self.ranges = []
        props = game.scene_blueprint.props
        for geo in game.world.prop_geometry:
            basis = props[geo.prop_index].get("basis")
            if basis is None:
                continue
            # The current movement solver supports upright buildings only.
            if not np.allclose(basis[1], (0., 1., 0.)):
                raise ValueError("tilted buildings need a 3-D sweep")
            key = len(self.bases)
            if key >= 16:
                raise ValueError("building frame palette exhausted")
            self.keys[geo.start:geo.stop] = key
            self.ranges.append([geo.start, geo.stop, key])
            self.bases.append(basis)
        self.bases = np.asarray(self.bases)
        self.flat = self.bases[:, ::2, ::2].copy()
        self.expand = abs(self.flat[:, 0]).sum(axis=1)
        self.half_max = float(np.max(half_sizes * self.expand[self.keys], initial=0.))

    @classmethod
    def from_ranges(cls, bases, ranges, half_sizes):
        index=cls.__new__(cls)
        index.keys=np.zeros(len(half_sizes),dtype=np.uint8)
        index.ranges=ranges
        index.bases=np.asarray(bases)
        index.flat=index.bases[:,::2,::2].copy()
        index.expand=abs(index.flat[:,0]).sum(axis=1)
        for start,stop,key in ranges:
            index.keys[start:stop]=key
        index.half_max=float(np.max(half_sizes*index.expand[index.keys],initial=0.))
        return index

    def localize(self, ids, delta):
        """Rotate world offsets in place. Never translate or modify owner centers."""
        keys = self.keys[ids]
        mask = keys != 0
        if mask.any():
            delta[mask] = np.einsum("ijk,ik->ij", self.bases[keys[mask]], delta[mask])
        return delta

    def manifest(self):
        return {"bases": self.bases.reshape(-1,9).tolist(), "ranges": self.ranges}


def footprint(game, ids, centers, half, x, z, radius, *, inclusive=False):
    """Exact square vs upright OBB: separate on both world and both local axes."""
    compare = np.less_equal if inclusive else np.less
    extent = half + radius
    dx, dz = centers[:, 0]-x, centers[:, 2]-z
    result = compare(abs(dx), extent) & compare(abs(dz), extent)
    frames = getattr(game, "building_frames", None)
    if frames is not None:
        keys = frames.keys[ids]
        pick = np.flatnonzero(keys)
        if len(pick):
            k = keys[pick]
            uv = np.einsum("ijk,ik->ij", frames.flat[k], np.column_stack((dx[pick],dz[pick])))
            result[pick] = (compare(np.maximum(abs(dx[pick]), abs(dz[pick])), half[pick]*frames.expand[k]+radius)
                            & compare(abs(uv).max(axis=1), half[pick]+radius*frames.expand[k]))
    return result


def clip_upright(frames, keys, centers, half, start, delta, radius, lower, upper):
    """Intersect world slab times with local slabs (the other two SAT axes).

    Each frame shares one transformed origin/speed. Only potential crossings
    need work; retain the original time interval even for rays starting inside.
    """
    rows = np.flatnonzero((keys != 0) & (lower < upper))
    if not len(rows):
        return
    # Usually one owner. Indexing an array of 2x2 matrices for every row
    # is appreciably slower than rotating two scalar axes per group.
    for key in ((1,) if len(frames.bases) == 2 else np.unique(keys[rows])):
        pick = rows if len(frames.bases) == 2 else rows[keys[rows] == key]
        basis = frames.flat[key]
        points = centers[pick, ::2] @ basis.T
        origin, speed = basis @ start, basis @ delta
        extent = half[pick] + radius*frames.expand[key]
        lo, hi = lower[pick], upper[pick]
        for j in (0, 1):
            v = points[:, j] - origin[j]
            d = speed[j]
            if abs(d) < 1e-9:
                lo[abs(v) >= extent if radius else abs(v) > extent] = np.inf
            else:
                u = extent if d > 0 else -extent
                np.maximum(lo, (v-u)/d, out=lo)
                np.minimum(hi, (v+u)/d, out=hi)
        lower[pick], upper[pick] = lo, hi
