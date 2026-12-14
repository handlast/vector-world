"""Cell-backed shallow cuts; no new body, support, or collision volume."""
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np


LENGTH = 6.0
WIDTH = 0.6
MAX_CELLS = 24
MAX_MARKS = 48

@dataclass(frozen=True)
class SurfaceProfile:
    angle: float
    depth: float
    outline: tuple[tuple[float, float], ...]


PROFILES = {
    "blade": SurfaceProfile(18., .27, (
        (-3., 0.), (-2.2, -.17), (-.65, -.25), (.65, -.30), (2.4, -.13),
        (3., 0.), (1.85, .17), (.15, .30), (-1.55, .21))),
    "spiderweb": SurfaceProfile(0., .13, ()),
    "crater": SurfaceProfile(0., .52, tuple(
        (1.45 * math.cos(k * math.tau / 16), 1.45 * math.sin(k * math.tau / 16))
        for k in range(16)
    )),
}


def _cells(vectors, a, b, reach=0.0):
    game = vectors.game
    slash = game.slash_system
    raster = game.rasterizer
    pad = vectors.half_max + reach
    size = slash.environment_cell_size
    axes = [range(math.floor((min(x, y) - pad) / size),
                  math.floor((max(x, y) + pad) / size) + 1)
            for x, y in zip(a, b)]
    indexes = sorted({i for x in axes[0] for y in axes[1] for z in axes[2]
                      for i in slash.environment_cells.get((x, y, z), ())
                      if i < len(vectors.solid) and vectors.solid[i]
                      and raster.active[i] and not slash.claimed[i]})
    for i in indexes:
        c = raster.positions[i] + raster.offsets[i]
        h = float(vectors.half_sizes[i])
        hy = h * .28 if -.35 < c[1] < .45 else h
        half = np.array([h, hy, h])
        yield i, c - half, c + half


def _entry(a, d, lo, hi):
    near, far, axis = -math.inf, 1.0, -1
    for k in range(3):
        if abs(d[k]) < 1e-9:
            if not lo[k] <= a[k] <= hi[k]:
                return None
            continue
        x, y = sorted(((lo[k] - a[k]) / d[k], (hi[k] - a[k]) / d[k]))
        if x > near:
            near, axis = x, k
        far = min(far, y)
        if near > far:
            return None
    return (near, axis) if axis >= 0 and 0 <= near <= far else None


def _clip(poly, axis, edge, sign):
    out = []
    for p, q in zip(poly, poly[1:] + poly[:1]):
        dp, dq = sign * (p[axis] - edge), sign * (q[axis] - edge)
        if dp >= -1e-8:
            out.append(p)
        if (dp >= 0) != (dq >= 0):
            out.append(p + (q - p) * (dp / (dp - dq)))
    return out


def pressure_face(vectors, start, end):
    """Swept contact of the original 0.35 × 0.20 probe with attached boxes."""
    a, d = np.asarray(start, dtype=float), np.subtract(end, start)
    half = np.array([.35, .20, .35])
    best = None
    for i, lo, hi in _cells(vectors, start, end, .35):
        hit = _entry(a, d, lo - half, hi + half)
        if hit is not None and (best is None or hit[0] < best[0]):
            best = hit[0], i
        elif (a >= lo - half).all() and (a <= hi + half).all():
            return tuple(a), i
    return (tuple(a + d * best[0]), best[1]) if best else None


def first_face(vectors, start, end):
    """Nearest exact voxel face without constructing the decorative cut."""
    a,b=np.asarray(start,dtype=float),np.asarray(end,dtype=float)
    d=b-a
    hit=None
    for _,lo,hi in _cells(vectors,a,b):
        entry=_entry(a,d,lo,hi)
        if entry is not None and (hit is None or entry[0] < hit[0]):
            t,axis=entry
            hit=(t,axis,-1.0 if d[axis]>0. else 1.0)
    return hit


def trace(vectors, start, end, profile="blade", *, scale=1.):
    """Return (actual contact, outward normal, same-face clipped cut polygons)."""
    spec = PROFILES[profile]
    a, b = np.asarray(start, dtype=float), np.asarray(end, dtype=float)
    d = b - a
    hit = None
    for i, lo, hi in _cells(vectors, a, b):
        entry = _entry(a, d, lo, hi)
        if entry is not None and (hit is None or entry[0] < hit[0]):
            hit = (*entry, i)
    if hit is None:
        return None
    t, axis, first = hit
    n = np.zeros(3)
    n[axis] = -1.0 if d[axis] > 0 else 1.0
    # Keep the same diagonal read on different wall orientations.
    u = np.cross([0., 1., 0.], n)
    if not u.any():
        u = np.array([1., 0., 0.])
    v = np.cross(n, u)
    theta = math.radians(spec.angle)
    along = u * math.cos(theta) + v * math.sin(theta)
    across = np.cross(n, along)
    p = a + t * d
    marks = []
    reach = scale * max(math.hypot(x,y) for x,y in spec.outline)
    for idx, lo, hi in _cells(vectors, p, p, reach + .04):
        face = lo[axis] if n[axis] < 0 else hi[axis]
        if vectors.owner[first] != vectors.owner[idx] or abs(face - p[axis]) > .035:
            continue
        # Face-clipped taper: the cut is a narrow plane, not a radius around impact.
        c = p.copy()
        c[axis] = face
        poly = [c + scale * (s * along + w * across) for s, w in spec.outline]
        for k in range(3):
            if k != axis:
                poly = _clip(poly, k, lo[k], 1)
                poly = _clip(poly, k, hi[k], -1)
        if len(poly) < 3:
            continue
        marks.append((idx, [(q + n * .016).tolist() for q in poly]))
    marks.sort(key=lambda item: (item[0] != first, item[0]))
    return p.tolist(), n.tolist(), marks[:MAX_CELLS]


def spiderweb_floor(vectors, segments, center, reach, *, max_marks=16, half_width=.095):
    """Build real shallow top-face openings for confirmed web strokes."""
    if vectors is None:
        return []
    import scene_destruction as sd
    game = vectors.game
    raster = game.rasterizer
    sd._ensure_state(game)
    ids = sd._query_cells(game, center, reach + vectors.half_max)
    ids = ids[ids < len(vectors.solid)]
    ids = ids[(vectors.solid[ids] | game._terrain_env_mask[ids])
              & raster.active[ids] & ~game.slash_system.claimed[ids]]
    if not len(ids):
        return []
    xyz = raster.positions[ids] + raster.offsets[ids]
    hs = vectors.half_sizes[ids]
    flat = vectors.floor_outer[ids] | ((xyz[:,1] > -.35) & (xyz[:,1] < .45))
    tops = xyz[:,1] + hs * np.where(flat,.28,1.)
    hxs = np.where(vectors.floor_outer[ids],1.951,hs)
    output = []
    slots = {}
    for start, end in segments:
        a,b=np.array(start),np.array(end)
        delta=b-a
        length=math.hypot(delta[0],delta[2])
        if length < .15:
            continue
        side=np.array([-delta[2],0.,delta[0]]) * (half_width/length)
        stem=[a,a+.10*delta+side,b-.10*delta+side,b,b-.10*delta-side,a+.10*delta-side]
        pad = half_width + .005
        cids=np.flatnonzero((np.abs(tops - (a[1]+b[1])*.5) <= .25)
            & (xyz[:,0]+hxs >= min(a[0],b[0])-pad) & (xyz[:,0]-hxs <= max(a[0],b[0])+pad)
            & (xyz[:,2]+hxs >= min(a[2],b[2])-pad) & (xyz[:,2]-hxs <= max(a[2],b[2])+pad))
        polys=[]
        for j in cids:
            index=int(ids[j])
            if slots.get(index,0) >= 2:
                continue
            poly=[p.copy() for p in stem]
            for axis in (0,2):
                poly=_clip(poly,axis,xyz[j,axis]-hxs[j],1)
                poly=_clip(poly,axis,xyz[j,axis]+hxs[j],-1)
            if len(poly)>=3:
                slots[index]=slots.get(index,0)+1
                polys.append((index,[[float(p[0]),float(tops[j]+.016),float(p[2])] for p in poly]))
            if len(polys)>=MAX_CELLS:
                break
        if polys:
            output.append(polys)
        if len(output)>=max_marks:
            break
    return output


def visible_marks(records, game):
    raster, claimed = game.rasterizer, game.slash_system.claimed
    return [{"id": mark_id, "normal": normal, "profile": profile,
             "depth": PROFILES[profile].depth,
             "polygons": {str(i): poly for i, poly in pieces
                          if raster.active[i] and not claimed[i]}}
            for mark_id, normal, pieces, profile in records
            if any(raster.active[i] and not claimed[i] for i, _ in pieces)]
