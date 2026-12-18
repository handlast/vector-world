"""Bounded surface relief receipts; never a second damage/physics authority.

The underlying VEC1 box is already translated, cut, or cracked by destruction.
Only surviving material gets a relief. A wall hit cannot paint the road, and a
replayed state does not create a second imprint. Real holes stay empty.
"""
from collections import deque
import math
import numpy as np

MAX_CONTACTS = 8
CELLS_PER_CONTACT = 72
MAX_VISIBLE = 192
PROFILES = {"blast": "dent", "shred": "groove", "erase": "spall", "uproot": "lift"}


def mark(game, mode, center, radius, ids, *, ground, normal=None, strength=1.):
    if not len(ids) or mode not in PROFILES or radius <= 0 or strength <= 0:
        return
    if getattr(getattr(game, "collision", None), "vector_buildings", None) is None:
        return
    # Keep the local failure, not a second whole-domain/scorch pass.
    if radius > 24.:
        return
    raster = game.rasterizer
    if len(ids) > CELLS_PER_CONTACT:
        # Array-order decimation painted a dotted pattern across crater
        # floors. Retain a contiguous patch, measured in the impact plane
        # for a street (the deepest part has already changed height).
        delta = raster.positions[ids] + raster.offsets[ids] - np.asarray(center)
        if ground:
            delta[:,1] = 0.
        distance2 = np.einsum("ij,ij->i", delta, delta)
        ids = ids[np.argsort(distance2, kind="stable")[:CELLS_PER_CONTACT]]
    p = [round(float(v), 3) for v in center]
    angle = 0.
    if mode == "shred":
        n = (.65, 0., .76) if normal is None else normal
        angle = math.atan2(float(n[0]), -float(n[2]))
    spec = [PROFILES[mode], p, round(float(radius), 3), bool(ground),
            round(min(1., .46 + float(strength)*.25), 3), round(angle, 4)]
    records = getattr(game, "_vector_surface_relief", None)
    if records is None:
        records = game._vector_surface_relief = deque(maxlen=MAX_CONTACTS)
    if records and records[-1][0] == spec and np.array_equal(records[-1][1], ids):
        return
    records.append((spec, ids.copy(), raster.positions[ids].copy()))


def snapshot(game):
    """No scans over buildings. Retire stale or healed IDs permanently."""
    records = getattr(game, "_vector_surface_relief", None)
    if not records:
        return []
    raster = game.rasterizer
    result, keep = [], []
    left = MAX_VISIBLE
    for spec, ids, base in reversed(records):
        if not left:
            break
        available = (ids >= 0) & (ids < min(len(raster.active), len(game._destruction_claimed),
                                           len(game.slash_system.claimed)))
        if not available.all():
            ids, base = ids[available], base[available]
        valid = (raster.active[ids] & ~game._destruction_claimed[ids] &
                 ~game.slash_system.claimed[ids] & (raster.positions[ids] == base).all(axis=1))
        if spec[3]:
            valid &= np.abs(raster.offsets[ids, 1]) > .0001
        else:
            valid &= game._destruction_damage[ids] > 0
        if not valid.any():
            continue
        if not valid.all():
            ids, base = ids[valid], base[valid]
        keep.append((spec, ids, base))
        shown = ids[:left].tolist()
        result.append([*spec, shown])
        left -= len(shown)
    records.clear()
    records.extend(reversed(keep))
    return result


class SurfaceStream:
    """Per-WebSocket, ordered reliable stream: complete on change or reset.

    No reliance on a global revision or on clients retaining old scene data.
    Unnegotiated WebSocket clients still receive full public snapshots.
    """
    def __init__(self):
        self.previous = {}
        self.scene = None

    def encode(self, state):
        scene = state.get("scene_id")
        if self.scene != scene:
            self.previous.clear()
            self.scene = scene
        for field in ("surface_cuts", "surface_relief"):
            if self.previous.get(field) == state[field]:
                del state[field]
            else:
                self.previous[field] = state[field]
        return state
