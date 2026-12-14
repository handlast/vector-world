"""Optional ordered SoA solver for small web debris. No Python objects in the kernel."""
import logging
import math
import os

import numpy as np

from debris_support import _CELL, _SKIN

try:
    from numba import njit
except ImportError:
    njit = None

READY = False
_attempted = False
_FLOOR = 16384
_CELLS = 2048
_LIMIT = 32
_MISS = -2147483648


def _slot(x, z, size):
    return ((x * 73856093) ^ (z * 19349663)) & (size - 1)


class Contacts:
    """Bounded direct-mapped mirror. A key mismatch always asks Python to refill."""
    def __init__(self):
        self.floor = np.full((_FLOOR, 3), np.nan)
        self.keys = np.full((_CELLS, 3), _MISS, np.int64)
        self.rows = np.empty((_CELLS, _LIMIT, 5), np.float64)
        self.args = (self.floor, self.keys, self.rows)

    def invalidate(self, cell):
        self.keys[_slot(*cell, _CELLS), 0] = _MISS

    def load(self, support, kind, x, z):
        if kind == 1:
            key = int(x), int(z)
            floor = support._floor_cache.get(key)
            if floor is None:
                floor = support.field.floor_height(x, z)
                if floor is None:
                    floor = support.game.collision.terrain_height(x, z)
                support._floor_cache[key] = floor
            self.floor[_slot(*key, _FLOOR)] = (*key, floor)
        else:
            key = int(x), int(z)
            slot = _slot(*key, _CELLS)
            bucket = support.buckets.get(key, {})
            count = len(bucket)
            if 0 < count <= _LIMIT:
                self.rows[slot, :count] = tuple(bucket.values())
            self.keys[slot] = (*key, count)


def _step(start, arrays, contacts, offsets, dt, gravity, drag, spin_drag, restitution, friction, slide, remaining):
    # Each row is contiguous across bodies. A miss or a gameplay event exits
    # before committing the current body, so earlier blocks never advance twice.
    pose, ids, half, local, base, sizes = arrays
    floor, keys, rows = contacts
    rotated = np.empty((4, 3), np.float32)
    for i in range(start, len(sizes)):
        n = sizes[i]
        if n < 0:
            continue
        if n == 0:
            return i, 0, 0., 0.
        vx, vy, vz = pose[3,i], np.float32(pose[4,i] - gravity), pose[5,i]
        x = np.float32(pose[0,i] + vx * dt)
        y = np.float32(pose[1,i] + vy * dt)
        z = np.float32(pose[2,i] + vz * dt)
        vx, vy, vz = vx * drag, vy * drag, vz * drag
        ox, oy, oz = np.float64(pose[6,i]), np.float64(pose[7,i]), np.float64(pose[8,i])
        speed = math.sqrt(ox*ox + oy*oy + oz*oz)
        spinning = speed > 1.e-4
        angle = speed * dt
        rotate = spinning and angle >= 1.e-4 and n > 1
        if rotate:
            ax, ay, az = ox/speed, oy/speed, oz/speed
            c, s = math.cos(angle), math.sin(angle)
            t = 1. - c
        correction = -math.inf
        for j in range(n):
            a, b, d = local[i,j,0], local[i,j,1], local[i,j,2]
            if rotate:
                a, b, d = (np.float32((t*ax*ax+c)*a + (t*ax*ay-s*az)*b + (t*ax*az+s*ay)*d),
                           np.float32((t*ax*ay+s*az)*a + (t*ay*ay+c)*b + (t*ay*az-s*ax)*d),
                           np.float32((t*ax*az-s*ay)*a + (t*ay*az+s*ax)*b + (t*az*az+c)*d))
            rotated[j,0], rotated[j,1], rotated[j,2] = a, b, d
            px, pz = np.float64(x+a), np.float64(z+d)
            h = half[i,j]
            if spinning:
                wx, wz = px, pz
                bottom = np.float64((y+b)-h)
                before = np.float64((pose[1,i]+local[i,j,1])-h)
                low = bottom
            else:
                wx, wz = np.float64(x)+a, np.float64(z)+d
                bottom = np.float64(y+(b-h))
                before = np.float64(pose[1,i]+(b-h))
                low = np.float64(y)+(b-h)
            fx, fz = int(wx), int(wz)
            k = _hash(fx, fz, _FLOOR)
            if floor[k,0] != fx or floor[k,1] != fz:
                return i, 1, wx, wz
            correction = max(correction, floor[k,2]-low)
            ceiling = np.float32(before+_SKIN)
            if bottom > ceiling:
                continue
            for gx in range(math.floor((px-h)/_CELL), math.floor((px+h)/_CELL)+1):
                for gz in range(math.floor((pz-h)/_CELL), math.floor((pz+h)/_CELL)+1):
                    k = _hash(gx, gz, _CELLS)
                    if keys[k,0] != gx or keys[k,1] != gz:
                        return i, 2, float(gx), float(gz)
                    if keys[k,2] > _LIMIT:
                        return i, 0, 0., 0.
                    for r in range(keys[k,2]):
                        top = rows[k,r,4]
                        if bottom <= top <= ceiling and rows[k,r,0] != ids[i,0]:
                            radius = h + rows[k,r,3]
                            if abs(px-rows[k,r,1]) < radius and abs(pz-rows[k,r,2]) < radius:
                                correction = max(correction, top-bottom)
        if spinning:
            ox, oy, oz = np.float32(ox)*spin_drag, np.float32(oy)*spin_drag, np.float32(oz)*spin_drag
        level = np.float32(y + np.float32(correction))
        if y <= level:
            y = level
            if vy < -1.8:
                vy = -vy * restitution
                vx, vz = vx * friction, vz * friction
                ox, oy, oz = ox*.55, oy*.55, oz*.55
            elif remaining > 1.10 and (math.hypot(vx, vz) > .42 or ox*ox+oy*oy+oz*oz > .18**2):
                vy, vx, vz = np.float32(0.), vx*slide, vz*slide
            else:
                return i, 0, 0., 0.
        pose[0,i], pose[1,i], pose[2,i] = x,y,z
        pose[3,i], pose[4,i], pose[5,i] = vx,vy,vz
        pose[6,i], pose[7,i], pose[8,i] = ox,oy,oz
        for j in range(n):
            idx = ids[i,j]
            for axis in range(3):
                local[i,j,axis] = rotated[j,axis]
                offsets[idx,axis] = (pose[axis,i]+rotated[j,axis])-base[i,j,axis]
    return len(sizes), 0, 0., 0.


def _allocate(n):
    return (np.empty((9,n), np.float32), np.zeros((n,4), np.int64),
            np.empty((n,4), np.float32), np.empty((n,4,3), np.float32),
            np.empty((n,4,3), np.float32), np.zeros(n, np.int32))


def warmup():
    global _attempted, READY, _hash, _kernel
    if (_attempted or njit is None or os.getenv("SHRINE_NUMBA") == "0"
            or os.getenv("NUMBA_DISABLE_JIT") == "1"):
        return READY
    _attempted = True
    try:
        _hash = njit(inline="always")(_slot)
        _kernel = njit(cache=True)(_step)
        _kernel(0, _allocate(0), Contacts().args, np.empty((0,3), np.float32),
                *([np.float32(1)]*7), 1.)
        READY = True
    except Exception:
        logging.getLogger(__name__).warning("Using Python debris solver", exc_info=True)
    for _mod_name in ("building_collapse_connectivity", "debris_support_contacts", "vec1_environment_delta"):
        try:
            __import__(_mod_name).warmup()
        except Exception:
            logging.getLogger(__name__).warning("Fallback for %s", _mod_name, exc_info=True)
    return READY


class Batch:
    """Keep public RigidBlock vectors as writable views of the chunk's SoA."""
    def __init__(self, blocks, support, limit):
        self.arrays = _allocate(len(blocks))
        pose, ids, half, local, base, sizes = self.arrays
        self.refs = []
        for i, blk in enumerate(blocks):
            n = len(blk.indices)
            if (not blk.settled and 0 < n <= 4 and not blk.can_shatter and getattr(blk, 'hinge_pivot', None) is None
                    and blk.assembly is None and support.managed(blk)
                    and (n > 1 or not blk.local_pts.any())
                    and int(blk.indices.min()) >= 0 and int(blk.indices.max()) < limit
                    and blk.local_pts.shape == blk.base_positions.shape == (n, 3)
                    and all(v.dtype == np.float32 for v in
                            (blk.centroid, blk.velocity, blk.omega, blk.local_pts, blk.base_positions))):
                sizes[i] = n
                ids[i,:n] = blk.indices
                half[i,:n] = support.field.half_sizes[blk.indices]
                base[i,:n] = blk.base_positions
                local[i,:n] = blk.local_pts
                pose[:3,i], pose[3:6,i], pose[6:,i] = blk.centroid, blk.velocity, blk.omega
                blk.centroid, blk.velocity, blk.omega = pose[:3,i], pose[3:6,i], pose[6:,i]
                blk.local_pts = local[i,:n]
                blk._support_static_geom = None
            self.refs.append((blk, blk.centroid, blk.velocity, blk.omega, blk.local_pts, blk.indices))

    def refresh(self, blocks):
        if len(blocks) != len(self.refs):
            return False
        sizes = self.arrays[-1]
        for i, (blk, center, vel, omega, pts, ids) in enumerate(self.refs):
            if blocks[i] is not blk:
                return False
            if blk.settled:
                sizes[i] = -1
            elif sizes[i] != 0:
                if (sizes[i] < 0 or blk.centroid is not center or blk.velocity is not vel
                        or blk.omega is not omega or blk.local_pts is not pts or blk.indices is not ids):
                    return False
                blk._support_static_geom = None
        return True


def advance(chunk, support, offsets, params):
    """Yield only blocks requiring the original solver, in simulation order."""
    blocks = chunk.blocks
    if (params is None or len(blocks) < 4 or chunk.mode == "uproot"
            or offsets.dtype != np.float32 or not offsets.flags.c_contiguous):
        yield from blocks
        return
    cache = support.batch_contacts
    if cache is None:
        cache = support.batch_contacts = Contacts()
    batch = getattr(chunk, "_batch", None)
    if batch is None or not batch.refresh(blocks):
        batch = chunk._batch = Batch(blocks, support, len(offsets))
    i = retries = 0
    while i < len(blocks):
        stop, kind, x, z = _kernel(i, batch.arrays, cache.args, offsets, *params, float(chunk.remaining))
        if stop == len(blocks):
            break
        if stop != i:
            retries = 0
        i = stop
        # Bound retries for direct-map collisions between cells of one body.
        if kind and retries < 12:
            cache.load(support, kind, x, z)
            retries += 1
            continue
        yield blocks[i]
        retries = 0
        i += 1
