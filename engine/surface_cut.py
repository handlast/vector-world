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
    "section": SurfaceProfile(0., .02, ()),
    "shrine_rim": SurfaceProfile(0., .02, ()),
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
    buckets = slash.environment_cells
    ids = np.fromiter((i for x in axes[0] for y in axes[1] for z in axes[2]
                       for i in buckets.get((x, y, z), ())), dtype=np.intp)
    ids = ids[ids < len(vectors.solid)]
    ids = np.unique(ids[vectors.solid[ids] & raster.active[ids] & ~slash.claimed[ids]])
    if not ids.size:
        return
    c = raster.positions[ids] + raster.offsets[ids]
    h = vectors.half_sizes[ids]
    detail = getattr(game, "impact_subcells", None)
    if detail is not None and detail.used:
        ids, c, h = detail.boxes(ids, c, h)
    half = np.column_stack((h, np.where((c[:,1] > -.35) & (c[:,1] < .45), h*.28, h), h))
    # Coarse buckets can contain hundreds of unrelated cells. Cull them in
    # bulk before the exact slab intersection and clipped-face operations.
    frames = getattr(game, "building_frames", None)
    keys = frames.keys[ids] if frames is not None else None
    oriented = keys is not None and keys.any()
    if oriented:
        h_world = h * frames.expand[keys]
        half[:, 0] = half[:, 2] = h_world
    lo, hi = c - half, c + half
    near = ((hi >= np.minimum(a,b)-reach) & (lo <= np.maximum(a,b)+reach)).all(axis=1)
    previous, basis = 0, None
    for row in np.flatnonzero(near):
        if oriented and (key := keys[row]):
            if previous != key:
                previous, basis = key, frames.bases[key]
            center = basis @ c[row]
            half[row,0] = half[row,2] = h[row]
            yield int(ids[row]), center-half[row], center+half[row], basis
        else:
            yield int(ids[row]), lo[row], hi[row], None


def _entry(a, d, lo, hi, *, inside=False):
    near, far, axis = -math.inf, 1.0, -1
    for k in range(len(d)):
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
    if inside and near <= 0 <= far:
        return 0., axis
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


def first_street_contact(collision, start, end):
    """Street tiles are not wall solids. Sweep the live road, not its old y=0."""
    vectors = getattr(collision, "vector_buildings", None)
    if vectors is None:
        return None
    # A VEC1 street is authoritative where present, including a previous
    # crater. Water/terrain holes and gaps keep the analytic fallback.
    def probe(t):
        x, y, z = (a + (b-a)*t for a, b in zip(start, end))
        floor = vectors.floor_height(x,z) if getattr(vectors,"floor_bins",None) else None
        if floor is None:
            floor = collision.terrain_height(x,z)
        return (x, y, z) if y <= floor + .20 else None

    steps = max(1, math.ceil(math.dist(start, end) / .35))
    for i in range(steps+1):
        hit = probe(i/steps)
        if hit is None:
            continue
        if i:
            lo, hi = (i-1)/steps, i/steps
            for _ in range(8):
                mid = .5*(lo+hi)
                pt = probe(mid)
                if pt is None:
                    lo = mid
                else:
                    hi, hit = mid, pt
        return hit
    return None


def pressure_face(vectors, start, end):
    """Swept contact of the original 0.35 × 0.20 probe with attached boxes."""
    a, d = np.asarray(start, dtype=float), np.subtract(end, start)
    half = np.array([.35, .20, .35])
    best = None
    for i, lo, hi, basis in _cells(vectors, start, end, .35):
        if basis is None:
            hit = _entry(a, d, lo - half, hi + half, inside=True)
        else:
            # Upright box vs translated world-aligned pressure probe:
            # project onto all five distinct separating axes.
            ext = abs(basis) @ half
            world = ((hi + lo) * .5 @ basis)[::2]
            span = ((hi - lo) * .5 @ abs(basis) + half)[::2]
            hit = _entry(np.concatenate((basis @ a, a[::2])), np.concatenate((basis @ d, d[::2])),
                         np.concatenate((lo-ext, world-span)), np.concatenate((hi+ext, world+span)),
                         inside=True)
        if hit is not None and (best is None or hit[0] < best[0]):
            best = hit[0], i
    return (tuple(a + d * best[0]), best[1]) if best else None


def first_face(vectors, start, end):
    """Nearest exact voxel face without constructing the decorative cut."""
    a,b=np.asarray(start,dtype=float),np.asarray(end,dtype=float)
    d=b-a
    hit=None
    last, origin, ray = None, a, d
    for _,lo,hi,basis in _cells(vectors,a,b):
        if basis is not last:
            last = basis
            origin, ray = (a,d) if basis is None else (basis @ a, basis @ d)
        entry=_entry(origin,ray,lo,hi)
        if entry is not None and (hit is None or entry[0] < hit[0]):
            t,axis=entry
            hit=(t,axis,-1.0 if ray[axis]>0. else 1.0)
    return hit


def trace(vectors, start, end, profile="blade", *, scale=1.):
    """Return (actual contact, outward normal, same-face clipped cut polygons)."""
    spec = PROFILES[profile]
    a, b = np.asarray(start, dtype=float), np.asarray(end, dtype=float)
    d = b - a
    hit = None
    for i, lo, hi, basis in _cells(vectors, a, b):
        origin, ray = (a,d) if basis is None else (basis @ a, basis @ d)
        entry = _entry(origin, ray, lo, hi)
        if entry is not None and (hit is None or entry[0] < hit[0]):
            hit = (*entry, i, basis)
    if hit is None:
        return None
    t, axis, first, frame = hit
    world_p = a + t*d
    if frame is not None:
        a, d = frame @ a, frame @ d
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
    for idx, lo, hi, _ in _cells(vectors, world_p, world_p, reach + .04):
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
        clipped = np.asarray(poly) + n * .016
        marks.append((idx, (clipped if frame is None else clipped @ frame).tolist()))
    marks.sort(key=lambda item: (item[0] != first, item[0]))
    return world_p.tolist(), (n if frame is None else n @ frame).tolist(), marks[:MAX_CELLS]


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


def record(records, seq, normal, pieces, profile):
    # Identical repeated casts reignite one contact; they never stack decals
    # or impose a cooldown. Millimetre precision beats the 2 cm pitch.
    if not pieces:
        return
    saved = [(i, [[round(v,3) for v in point] for point in poly]) for i, poly in pieces]
    entry = (seq, normal, saved, profile)
    if records and records[-1][1:] == entry[1:]:
        records.pop()
    records.append(entry)


def visible_marks(records, game):
    raster, claimed = game.rasterizer, game.slash_system.claimed
    limit = min(len(raster.active),len(claimed))
    result = []
    remaining = 48
    for mark_id, normal, pieces, profile in reversed(records):
        if not remaining:
            break
        live = {str(i): poly for i, poly in pieces if 0 <= i < limit and raster.active[i] and not claimed[i]}
        if live:
            if len(live) > remaining:
                live = dict(list(live.items())[:remaining])
            remaining -= len(live)
            result.append({"id": mark_id, "normal": normal, "profile": profile,
                           "depth": PROFILES[profile].depth, "polygons": live})
    return result[::-1]


def section_edges(vectors, removed, normal):
    """Paint only the front lip and return of a severed, face-connected bay.

    Consult only the prewarmed graph of this body. Neighbours separated by
    empty space, other owners and loose chunks cannot receive a section.
    """
    if not removed:
        return
    game = vectors.game
    owner = int(vectors.owner[removed[0]])
    if owner < 0 or getattr(game, "_structural_graph_owner", None) is not vectors:
        return
    graphs = game._structural_support_graphs
    graph = graphs.get(int(vectors.bodies[owner][0]))
    if graph is None:
        return
    raster = game.rasterizer
    claimed = game.slash_system.claimed
    face = next(i for i, v in enumerate(normal) if v)
    sign = normal[face]
    groups = {}
    count = 0
    for i in removed[:MAX_CELLS]:
        k = int(graph.ids.searchsorted(i))
        if k >= len(graph.ids) or graph.ids[k] != i:
            continue
        a = raster.positions[i]
        for m in graph.neighbors[k]:
            j = int(graph.ids[m])
            if not raster.active[j] or claimed[j] or vectors.owner[j] != owner:
                continue
            b = raster.positions[j]
            side = int(np.argmax(np.abs(a-b)))
            if side == face:
                continue
            h, g = float(vectors.half_sizes[i]), float(vectors.half_sizes[j])
            if abs(abs(float(a[side]-b[side]))-h-g) > .065:
                continue
            axis = 3-face-side
            lo = max(float(a[axis])-h, float(b[axis])-g)
            hi = min(float(a[axis])+h, float(b[axis])+g)
            outer = float(b[face])+sign*g
            if hi-lo < .02 or abs(float(a[face])+sign*h-outer) > .065:
                continue
            d = 1. if a[side] > b[side] else -1.
            # Two strips meet at the same sharp 90-degree shoulder. Never
            # create a quad across the opening or extend into the next cell.
            for f, s, direction, width in ((face, side, sign, .11), (side, face, d, .32)):
                n = [0., 0., 0.]
                n[f] = direction
                poly = []
                for length, inset in ((lo,0.), (hi,0.), (hi,width), (lo,width)):
                    p = b.tolist()
                    p[f] += direction*(g+.006)
                    p[s] += (sign if s == face else d)*(g-min(inset,g))
                    p[axis] = length
                    poly.append(p)
                groups.setdefault(tuple(n), {})[j] = poly
            count += 1
            if count >= MAX_CELLS//2:
                break
        if count >= MAX_CELLS//2:
            break
    for n, pieces in groups.items():
        yield list(n), list(pieces.items())
