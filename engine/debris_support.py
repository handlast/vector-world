"""One-sided vertical contact between live structural vector blocks.

Solid geometry is the same quantized box per vector used by VEC1 and
player collision. This is deliberately a grounded-pile solver: sleeping
blocks may support moving ones, but we don't pretend to solve equal-mass
moving-body impulses, side forces, or arbitrary oriented boxes.
"""

import math

import numpy as np

_CELL = 8.0
_SKIN = 0.06


class DebrisSupport:
    def __init__(self, game):
        self.game = game
        self.field = game.collision.vector_buildings
        self.buckets = {}
        self.members = {}
        self._floor_cache = {}
        self._max_bucket_y = -1e9
        for block in game._settled_debris.values():
            self.add(block)

    def managed(self, block):
        return bool(len(block.indices)) and bool(self.field.solid[block.indices].all())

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
        for i, (x, y, z) in zip(block.indices, positions):
            if not raster.active[i]:
                continue
            h = float(self.field.half_sizes[i])
            top = y + (h * .28 if -.35 < y < .45 else h)
            if top > self._max_bucket_y: self._max_bucket_y = top
            row = (owner, x, z, h, top)
            for cell in self._cells(x - h, x + h, z - h, z + h):
                self.buckets.setdefault(cell, {})[int(i)] = row
                locators.append((cell, int(i)))
        self.members[owner] = locators

    def remove(self, block):
        owner = int(block.indices[0])
        locators = self.members.pop(owner, ())
        for key, index in locators:
            values = self.buckets[key]
            del values[index]
            if not values:
                del self.buckets[key]
        return bool(locators)

    def correction(self, block, previous, current, *, drop=False):
        """How far to raise the proposed pose to a crossed physical top.

        The lower point of each moving box uses its measured half-width.
        A body cannot jump onto a taller box by touching its side. Dropping
        an evicted simulation body uses the same query with a longer sweep.
        """
        half = self.field.half_sizes[block.indices]
        bottoms = current[:, 1] - half
        highest_before = previous[:, 1] - half
        # A collapsed structure can also land on a locally deformed floor;
        # sample its lowest contact band, not an old rubble bounding rectangle.
        low = range(len(bottoms)) if len(bottoms) <= 4 else lowest_contact_points(current, bottoms)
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

        if self.buckets and (drop or float(bottoms.min()) <= self._max_bucket_y + _SKIN + 0.5):
            rows = {}
            for cell in self._cells(float((current[:, 0] - half).min()),
                                    float((current[:, 0] + half).max()),
                                    float((current[:, 2] - half).min()),
                                    float((current[:, 2] + half).max())):
                rows.update(self.buckets.get(cell, {}))
            others = tuple(row for row in rows.values() if row[0] != int(block.indices[0]))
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


def lowest_contact_points(points, bottoms):
    """At most twelve true sample sites from the moving downward silhouette."""
    # Try the lowest voxels and the extrema of their projected footprint.
    low = np.flatnonzero(bottoms <= float(bottoms.min()) + .45)
    if len(low) <= 12:
        return low
    xz = points[low][:, (0, 2)]
    directions = np.array(((1, 0), (-1, 0), (0, 1), (0, -1),
                           (1, 1), (1, -1), (-1, 1), (-1, -1)))
    extrema = np.argmax(xz @ directions.T, axis=0)
    return np.unique(np.concatenate((low[extrema], low[np.argsort(bottoms[low])[:4]])))


def split_indices(points):
    """Deterministically partition along the longest measured axis."""
    if len(points) < 4:
        return ()
    span = np.ptp(points, axis=0)
    axis = int(np.argmax(span))
    if span[axis] < .35:
        return ()
    order = np.argsort(points[:, axis], kind="stable")
    sorted_axis = points[order, axis]
    # Prefer a genuine gap near the center and never turn the outermost
    # decorative sample into a separate fragment when there is a real split.
    cut = np.flatnonzero(np.diff(sorted_axis) >= .12) + 1
    split = len(order) // 2
    legal = cut[(cut >= 2) & (cut <= len(order) - 2)]
    if len(legal):
        split = int(legal[np.argmin(np.abs(legal - split))])
    return order[:split], order[split:]
