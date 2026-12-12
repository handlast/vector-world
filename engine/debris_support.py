"""One-sided vertical contact between live structural vector blocks.

Solid geometry is the same quantized box per vector used by VEC1 and
player collision. This is deliberately a grounded-pile solver: sleeping
blocks may support moving ones, but we don't pretend to solve equal-mass
moving-body impulses, side forces, or arbitrary oriented boxes.
"""

import math
from bisect import bisect_right

import numpy as np

_CELL = 8.0
_SKIN = 0.06


class DebrisSupport:
    def __init__(self, game):
        self.game = game
        self.field = game.collision.vector_buildings
        self.batch_contacts = None
        self.buckets = {}
        self._sorted_tops = {}
        self._cell_max_y = {}
        self.members = {}
        self._floor_cache = {}
        self._max_bucket_y = -1e9
        for block in game._settled_debris.values():
            self.add(block)

    def managed(self, block):
        cached = getattr(block, "_support_managed", None)
        if cached is not None:
            return cached
        ok = bool(len(block.indices)) and bool(self.field.solid[block.indices].all())
        block._support_managed = ok
        return ok

    def _static_geom(self, block):
        geom = getattr(block, "_support_static_geom", None)
        if geom is not None:
            return geom
        half = np.asarray(self.field.half_sizes[block.indices], dtype=np.float32)
        lp = block.local_pts
        local_bottoms = (lp[:, 1] - half).astype(np.float32)
        min_lb = float(local_bottoms.min())
        low_idx = range(len(local_bottoms)) if len(local_bottoms) <= 4 else lowest_contact_points(lp, local_bottoms, min_lb)
        low_pts = tuple((float(lp[i, 0]), float(lp[i, 2]), float(local_bottoms[i])) for i in low_idx)
        if len(half) <= 4:
            # Small blocks use per-point bucket probes and need no aggregate bounds.
            geom = (int(block.indices[0]), half, lp[:, 0], lp[:, 2], local_bottoms,
                    min_lb, low_pts, None, None, None, None)
            block._support_static_geom = geom
            return geom
        lx0 = float((lp[:, 0] - half).min())
        lx1 = float((lp[:, 0] + half).max())
        lz0 = float((lp[:, 2] - half).min())
        lz1 = float((lp[:, 2] + half).max())
        owner = int(block.indices[0])
        geom = (owner, half, lp[:, 0], lp[:, 2], local_bottoms, min_lb, low_pts, lx0, lx1, lz0, lz1)
        block._support_static_geom = geom
        return geom

    def _cells(self, x0, x1, z0, z1):
        for x in range(math.floor(x0 / _CELL), math.floor(x1 / _CELL) + 1):
            for z in range(math.floor(z0 / _CELL), math.floor(z1 / _CELL) + 1):
                yield x, z

    def add(self, block, positions=None):
        if not self.managed(block):
            return
        self.remove(block)
        raster = self.game.rasterizer
        if positions is None:
            positions = raster.positions[block.indices] + raster.offsets[block.indices]
        owner = int(block.indices[0])
        locators = []
        cell_max = self._cell_max_y
        for i, (x, y, z) in zip(block.indices, positions):
            if not raster.active[i]:
                continue
            h = float(self.field.half_sizes[i])
            top = float(y) + (h * .28 if -.35 < y < .45 else h)
            if top > self._max_bucket_y:
                self._max_bucket_y = top
            row = (owner, float(x), float(z), h, float(np.float32(top)))
            for cell in self._cells(x - h, x + h, z - h, z + h):
                self._sorted_tops.pop(cell, None)
                if self.batch_contacts is not None:
                    self.batch_contacts.invalidate(cell)
                self.buckets.setdefault(cell, {})[int(i)] = row
                if top > cell_max.get(cell, -1e9):
                    cell_max[cell] = top
                locators.append((cell, int(i)))
        self.members[owner] = locators

    def remove(self, block):
        owner = int(block.indices[0])
        locators = self.members.pop(owner, ())
        dirty = set()
        for key, index in locators:
            self._sorted_tops.pop(key, None)
            if self.batch_contacts is not None:
                self.batch_contacts.invalidate(key)
            values = self.buckets[key]
            del values[index]
            if not values:
                del self.buckets[key]
                self._cell_max_y.pop(key, None)
            else:
                dirty.add(key)
        for key in dirty:
            bucket = self.buckets.get(key)
            if bucket:
                self._cell_max_y[key] = max(r[4] for r in bucket.values())
        return bool(locators)

    def _small_contact(self, owner, points, drop, correction):
        """Query only the cells under each box, without building a contact matrix."""
        for x, z, bottom, before, half in points:
            if not drop and (bottom > self._max_bucket_y or bottom > before + _SKIN + 1e-4):
                continue
            ceiling = float(np.float32(before + _SKIN))
            best = -math.inf if drop else math.nextafter(bottom, -math.inf)
            lower = best
            for cell in self._cells(x - half, x + half, z - half, z + half):
                top = self._cell_max_y.get(cell)
                if top is None or top < best:
                    continue
                bucket = self.buckets[cell]
                if drop or len(bucket) < 8:
                    for other, ox, oz, h, y in bucket.values():
                        if other != owner and best <= y <= ceiling:
                            radius = half + h
                            if abs(x - ox) < radius and abs(z - oz) < radius:
                                best = y
                else:
                    # A tall pile may share one XZ cell. Search only the swept Y band.
                    rows = self._sorted_tops.get(cell)
                    if rows is None:
                        rows = sorted((r[4], *r[:4]) for r in bucket.values())
                        self._sorted_tops[cell] = rows
                    i = bisect_right(rows, (ceiling, math.inf)) - 1
                    while i >= 0 and rows[i][0] >= best:
                        y, other, ox, oz, h = rows[i]
                        if other != owner and abs(x - ox) < half + h and abs(z - oz) < half + h:
                            best = y
                            break
                        i -= 1
            if best > lower:
                correction = max(correction, float(np.float32(best - bottom)))
        return correction

    def correction_single(self, block, prev_y, *, drop=False):
        """A point at its own pivot has the same pose at every rotation."""
        owner = int(block.indices[0])
        h = self.field.half_sizes[owner]
        x, y, z = block.centroid
        bottom = float(y - h)
        x, z = float(x), float(z)
        key = (int(x), int(z))
        floor = self._floor_cache.get(key)
        if floor is None:
            floor = self.field.floor_height(x, z)
            if floor is None:
                floor = self.game.collision.terrain_height(x, z)
            self._floor_cache[key] = floor
        correction = floor - bottom
        if self.buckets and (drop or bottom <= self._max_bucket_y):
            point = (x, z, bottom, float(np.float32(prev_y) - h), float(h))
            return self._small_contact(owner, (point,), drop, correction)
        return correction

    def correction_static(self, block, prev_y: float, centroid, *, drop=False):
        """Fast path for non-rotating blocks (local_pts unchanged across frames)."""
        owner, half, lx, lz, local_bottoms, min_lb, low_pts, lx0, lx1, lz0, lz1 = self._static_geom(block)
        cx = float(centroid[0])
        cy = float(centroid[1])
        cz = float(centroid[2])
        min_bottom = cy + min_lb
        collision = self.game.collision
        fcache = self._floor_cache
        correction = -math.inf
        for px, pz, lb in low_pts:
            wx = cx + px
            wz = cz + pz
            ck = (int(wx), int(wz))
            floor = fcache.get(ck)
            if floor is None:
                floor = self.field.floor_height(wx, wz)
                if floor is None:
                    floor = collision.terrain_height(wx, wz)
                fcache[ck] = floor
            d = floor - (cy + lb)
            if d > correction:
                correction = d

        if self.buckets and (drop or min_bottom <= self._max_bucket_y + _SKIN + 0.5):
            if len(half) <= 4:
                points = ((float(lx[i] + cx), float(lz[i] + cz),
                           float(local_bottoms[i] + cy), float(local_bottoms[i] + prev_y),
                           float(half[i])) for i in range(len(half)))
                return self._small_contact(owner, points, drop, correction)
            ix0, ix1 = math.floor((cx + lx0) / _CELL), math.floor((cx + lx1) / _CELL)
            iz0, iz1 = math.floor((cz + lz0) / _CELL), math.floor((cz + lz1) / _CELL)
            cell_max = self._cell_max_y
            buckets = self.buckets
            rows = None
            for gx in range(ix0, ix1 + 1):
                for gz in range(iz0, iz1 + 1):
                    cell = (gx, gz)
                    cmax = cell_max.get(cell)
                    if cmax is None or (not drop and cmax < min_bottom):
                        continue
                    bucket = buckets.get(cell)
                    if bucket:
                        if rows is None:
                            rows = dict(bucket)
                        else:
                            rows.update(bucket)
            if rows:
                others = tuple(row for row in rows.values() if row[0] != owner)
                if others:
                    entries = np.asarray(others, dtype=np.float32)
                    max_e_top = float(entries[:, 4].max())
                    if drop or min_bottom <= max_e_top:
                        bottoms = local_bottoms + cy
                        highest_before = local_bottoms + float(prev_y)
                        # Only test moving voxels low enough to reach the tallest settled entry.
                        active_m = np.flatnonzero(bottoms <= max_e_top) if not drop else None
                        if active_m is None:
                            m_half, m_cx, m_cz, m_bot, m_prev = half, lx + cx, lz + cz, bottoms, highest_before
                        elif len(active_m) == 0:
                            return correction
                        else:
                            m_half = half[active_m]
                            m_cx = lx[active_m] + cx
                            m_cz = lz[active_m] + cz
                            m_bot = bottoms[active_m]
                            m_prev = highest_before[active_m]
                        ex = entries[None, :, 1]
                        ez = entries[None, :, 2]
                        eh = entries[None, :, 3]
                        tops = entries[None, :, 4]
                        for start in range(0, len(m_half), 64):
                            sl = slice(start, start + 64)
                            radius = m_half[sl, None] + eh
                            cross = (
                                (tops <= m_prev[sl, None] + _SKIN)
                                & (np.abs(m_cx[sl, None] - ex) < radius)
                                & (np.abs(m_cz[sl, None] - ez) < radius)
                            )
                            if not drop:
                                cross &= tops >= m_bot[sl, None]
                            if cross.any():
                                val = float(np.max(np.where(cross, tops - m_bot[sl, None], -np.inf)))
                                if val > correction:
                                    correction = val
        return correction

    def correction(self, block, previous, current, *, drop=False):
        """How far to raise the proposed pose to a crossed physical top.

        The lower point of each moving box uses its measured half-width.
        A body cannot jump onto a taller box by touching its side. Dropping
        an evicted simulation body uses the same query with a longer sweep.
        """
        half = self.field.half_sizes[block.indices]
        bottoms = current[:, 1] - half
        highest_before = previous[:, 1] - half
        min_bottom = float(bottoms.min())
        # A collapsed structure can also land on a locally deformed floor;
        # sample its lowest contact band, not an old rubble bounding rectangle.
        low = range(len(bottoms)) if len(bottoms) <= 4 else lowest_contact_points(current, bottoms, min_bottom)
        collision = self.game.collision
        fcache = self._floor_cache
        correction = -math.inf
        for i in low:
            x, z = float(current[i, 0]), float(current[i, 2])
            ck = (int(x), int(z))
            floor = fcache.get(ck)
            if floor is None:
                floor = self.field.floor_height(x, z)
                if floor is None:
                    floor = collision.terrain_height(x, z)
                fcache[ck] = floor
            d = floor - float(bottoms[i])
            if d > correction:
                correction = d

        if self.buckets and (drop or min_bottom <= self._max_bucket_y + _SKIN + 0.5):
            cell_max = self._cell_max_y
            rows = None
            for cell in self._cells(float((current[:, 0] - half).min()),
                                    float((current[:, 0] + half).max()),
                                    float((current[:, 2] - half).min()),
                                    float((current[:, 2] + half).max())):
                cmax = cell_max.get(cell)
                if cmax is None or (not drop and cmax < min_bottom):
                    continue
                bucket = self.buckets.get(cell)
                if bucket:
                    if rows is None:
                        rows = dict(bucket)
                    else:
                        rows.update(bucket)
            if rows:
                owner = int(block.indices[0])
                others = tuple(row for row in rows.values() if row[0] != owner)
                if others:
                    entries = np.asarray(others, dtype=np.float32)
                    # Tile real voxel contacts; no broad-phase centroid hit and
                    # no NxM allocation for a fallen skyscraper's entire pile.
                    for start in range(0, len(half), 64):
                        sl = slice(start, start + 64)
                        radius = half[sl, None] + entries[None, :, 3]
                        tops = entries[None, :, 4]
                        cross = (
                            (tops <= highest_before[sl, None] + _SKIN)
                            & (np.abs(current[sl, 0, None] - entries[None, :, 1]) < radius)
                            & (np.abs(current[sl, 2, None] - entries[None, :, 2]) < radius)
                        )
                        if not drop:
                            cross &= tops >= bottoms[sl, None]
                        if cross.any():
                            correction = max(correction, float(np.max(np.where(
                                cross, tops - bottoms[sl, None], -np.inf,
                            ))))
        return correction


def lowest_contact_points(points, bottoms, min_bottom=None):
    """At most twelve true sample sites from the moving downward silhouette."""
    # Try the lowest voxels and the extrema of their projected footprint.
    mb = float(bottoms.min()) if min_bottom is None else min_bottom
    low = np.flatnonzero(bottoms <= mb + .45)
    if len(low) <= 12:
        return low
    pts = points[low]
    pick = {
        int(low[int(np.argmin(bottoms[low]))]),
        int(low[int(np.argmin(pts[:, 0]))]),
        int(low[int(np.argmax(pts[:, 0]))]),
        int(low[int(np.argmin(pts[:, 2]))]),
        int(low[int(np.argmax(pts[:, 2]))]),
    }
    step = max(1, len(low) // (12 - len(pick)))
    for i in low[::step]:
        pick.add(int(i))
        if len(pick) == 12:
            break
    return sorted(pick)


def split_indices(points):
    """Split a fallen compound along its longest horizontal span into 2-4 coherent pieces."""
    n = len(points)
    if n < 4:
        return ()
    span = points.max(axis=0) - points.min(axis=0)
    axis = 0 if span[0] >= span[2] else 2
    if float(span[axis]) < 1.2:
        axis = 1
    order = np.argsort(points[:, axis], kind="stable")
    parts = 2 if n < 18 else (3 if n < 48 else 4)
    chunks = [chunk for chunk in np.array_split(order, parts) if len(chunk) >= 2]
    return tuple(chunks) if len(chunks) >= 2 else ()
