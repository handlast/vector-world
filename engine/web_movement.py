"""Swept player movement for the Three.js vector arena.

Game colliders still own arena bounds and intact structures. The vector stream
can protrude beyond those coarse colliders (and keep pieces after a breach), so
we also sweep the player's volume against the very same active vector boxes.
"""

from __future__ import annotations

import math

import numpy as np


_CLEARANCE = 0.025
_MAX_ESCAPE = 2.75
_MAX_STEP = 0.6
_SOLE_RADIUS = 0.22  # finite foot contact bridges sub-voxel roof seams


def _nearby_boxes(game, solid, half_sizes, half_max, start, end, feet, head, radius):
    raster = game.rasterizer
    slash = game.slash_system
    if raster is None or not len(solid):
        return np.empty((0, 3)), np.empty(0), np.empty(0)
    # Authored centers use the existing scene hash. Claimed vectors can
    # travel outside their original bucket; check their *current* positions.
    # This also works for rubble after the active rigid-body chunk settles.
    cell = slash.environment_cell_size
    pad = half_max + radius
    low = (min(start[0], end[0]) - pad, feet - pad, min(start[1], end[1]) - pad)
    high = (max(start[0], end[0]) + pad, head + pad, max(start[1], end[1]) + pad)
    ranges = [range(math.floor(a / cell), math.floor(b / cell) + 1) for a, b in zip(low, high)]
    bucket = slash.environment_cells
    indexes = np.fromiter(
        (i for x in ranges[0] for y in ranges[1] for z in ranges[2]
         for i in bucket.get((x, y, z), ())),
        dtype=np.intp,
    )
    claimed = np.flatnonzero(slash.claimed[:len(solid)])
    if len(claimed):
        indexes = np.concatenate((indexes, claimed))
    indexes = indexes[solid[indexes] & raster.active[indexes]]
    centers = raster.positions[indexes] + raster.offsets[indexes]
    half = half_sizes[indexes]
    # Same near-ground vertical flattening as the vector box shader.
    half_y = np.where((centers[:, 1] > -0.35) & (centers[:, 1] < 0.45), half * 0.28, half)
    hits_height = ((centers[:, 1] + half_y > feet + _CLEARANCE)
                   & (centers[:, 1] - half_y < head))
    return centers[hits_height], half[hits_height], half_y[hits_height]


class VectorBuildings:
    """Web authority for authored building body, roofs, and flight impacts."""

    def __init__(self, game, geometry, half_sizes):
        self.game = game
        self.half_sizes = half_sizes
        self.half_max = float(half_sizes.max(initial=0.0))
        self.solid = np.zeros(len(half_sizes), dtype=bool)
        self.owner = np.full(len(half_sizes), -1, dtype=np.int16)
        self.bodies = [indexes for _, indexes in geometry]
        self.roofs = {}
        self.floor_bins = {}
        self.floor_outer = np.zeros(len(half_sizes), dtype=bool)
        scene = getattr(game, "scene_blueprint", None)
        if getattr(scene, "terrain", "") == "flat_city":
            outside = float(getattr(scene, "extent", 0.0)) == 160.0
            for index, glyph in enumerate(game.world.entity.glyphs[:len(half_sizes)]):
                if glyph.part not in ("road", "path"):
                    continue
                x, _, z = game.rasterizer.positions[index]
                outer = outside and max(abs(x), abs(z)) > 42.0
                self.floor_outer[index] = outer
                half = 1.951 if outer else float(half_sizes[index])
                for cx in range(math.floor((x - half) / 4), math.floor((x + half) / 4) + 1):
                    for cz in range(math.floor((z - half) / 4), math.floor((z + half) / 4) + 1):
                        self.floor_bins.setdefault((cx, cz), []).append(index)
            self.floor_bins = {
                key: np.asarray(indexes, dtype=np.intp)
                for key, indexes in self.floor_bins.items()
            }
        for i, (collider, indexes) in enumerate(geometry):
            self.solid[indexes] = True
            self.owner[indexes] = i
            ys = game.rasterizer.positions[indexes, 1]
            self.roofs[id(collider)] = indexes[np.abs(ys - collider.height) < 0.15]

    def affected_buildings(self, indexes):
        owners = np.unique(self.owner[indexes])
        return [self.bodies[int(owner)] for owner in owners if owner >= 0]

    def owns(self, collider):
        return id(collider) in self.roofs

    def floor_height(self, x, z, current_y):
        indexes = self.floor_bins.get((math.floor(x / 4), math.floor(z / 4)))
        if indexes is None:
            return None
        raster = self.game.rasterizer
        pos = raster.positions[indexes] + raster.offsets[indexes]
        half = self.half_sizes[indexes]
        half_xz = np.where(self.floor_outer[indexes], 1.951, half)
        tops = pos[:, 1] + half * np.where(
            self.floor_outer[indexes]
            | ((pos[:, 1] > -0.35) & (pos[:, 1] < 0.45)),
            0.28,
            1.0,
        )
        contact = (
            raster.active[indexes]
            & (np.abs(pos[:, 0] - x) <= half_xz + _SOLE_RADIUS)
            & (np.abs(pos[:, 2] - z) <= half_xz + _SOLE_RADIUS)
            & (tops <= float(current_y) + _MAX_STEP)
        )
        return float(tops[contact].max()) if contact.any() else None

    def rubble_height(self, x, z, current_y):
        claimed = np.flatnonzero(
            self.game.slash_system.claimed[:len(self.solid)] & self.solid
        )
        if not len(claimed):
            return None
        raster = self.game.rasterizer
        pos = raster.positions[claimed] + raster.offsets[claimed]
        half = self.half_sizes[claimed]
        tops = pos[:, 1] + np.where(
            (pos[:, 1] > -0.35) & (pos[:, 1] < 0.45), 0.28 * half, half,
        )
        contact = (
            raster.active[claimed]
            & (np.abs(pos[:, 0] - x) <= half + _SOLE_RADIUS)
            & (np.abs(pos[:, 2] - z) <= half + _SOLE_RADIUS)
            & (tops <= float(current_y) + _MAX_STEP)
        )
        return float(tops[contact].max()) if contact.any() else None

    def blocked(self, x, y, z, *, radius=0.55, height=1.8):
        centers, half, _ = _nearby_boxes(
            self.game, self.solid, self.half_sizes, self.half_max,
            (x, z), (x, z), y, y + height, radius,
        )
        radius = half + radius
        return bool(((np.abs(centers[:, 0] - x) < radius)
                     & (np.abs(centers[:, 2] - z) < radius)).any())

    def roof_height(self, collider, x, y, z):
        if (y < collider.height - 2.4
                or abs(x - collider.x) > collider.half_width + self.half_max
                or abs(z - collider.z) > collider.half_depth + self.half_max):
            return 0.0
        idx = self.roofs[id(collider)]
        if not len(idx):
            return 0.0
        raster = self.game.rasterizer
        offsets = raster.offsets[idx]
        intact = raster.active[idx] & ~(np.abs(offsets) > 0.35).any(axis=1)
        if self.game._destruction_claimed is not None:
            intact &= ~self.game._destruction_claimed[idx]
        idx = idx[intact]
        centers = raster.positions[idx] + raster.offsets[idx]
        half = self.half_sizes[idx]
        tops = centers[:, 1] + half
        above_support = ((np.abs(centers[:, 0] - x) <= half + _SOLE_RADIUS)
                         & (np.abs(centers[:, 2] - z) <= half + _SOLE_RADIUS)
                         & (y + 2.4 >= tops))
        return float(tops[above_support].max(initial=0.0))


class PlayerSweep:
    def __init__(self, game, actor, solid, half_sizes, body_radius):
        self.game = game
        self.solid = solid
        self.half_sizes = half_sizes
        self.half_max = float(half_sizes.max(initial=0.0))
        self.radius = body_radius
        self.feet = float(actor.base_y)
        self.head = self.feet + max(3.4 * float(actor.size), 2.0 * float(actor.center_height))

    def _vector_limit(self, start, end):
        centers, half, _ = _nearby_boxes(
            self.game, self.solid, self.half_sizes, self.half_max,
            start, end, self.feet, self.head, self.radius,
        )
        half += self.radius
        if not len(centers):
            return 1.0
        delta = (end[0] - start[0], end[1] - start[1])
        lower, upper = -np.inf, np.inf
        # Minkowski expand each box by the radius of the player's footprint,
        # then solve exact segment-vs-box slab intervals in the XZ plane.
        for coord, origin, d in ((centers[:, 0], start[0], delta[0]),
                                 (centers[:, 2], start[1], delta[1])):
            near, far = coord - half - origin, coord + half - origin
            if abs(d) < 1e-9:
                inside = (near < 0.0) & (far > 0.0)
                lower = np.maximum(lower, np.where(inside, -np.inf, np.inf))
            else:
                u0, u1 = near / d, far / d
                lower = np.maximum(lower, np.minimum(u0, u1))
                upper = np.minimum(upper, np.maximum(u0, u1))
        hits = (upper > 0.0) & (lower < 1.0) & (lower < upper)
        distance = math.hypot(*delta)
        initial = hits & (lower < 0.0)
        if initial.any():
            # Nearby cubes can overlap one another along a seam. Escape
            # toward the nearest side of their union (not toward each
            # cube's individual closest side), without ignoring any *new*
            # obstacle. A blink must clear the old overlap locally, not
            # tunnel a long distance just because it started inside.
            x = centers[initial, 0] - start[0]
            z = centers[initial, 2] - start[1]
            h = half[initial]
            sides = (h - x).max(), (h + x).max(), (h - z).max(), (h + z).max()
            toward = (-delta[0], delta[0], -delta[1], delta[1])
            closest = min(sides)
            backing_out = any(d > 1e-9 and face <= closest + 1e-6
                              for d, face in zip(toward, sides))
            escape_distance = float(upper[initial].max()) * distance
            if backing_out and (distance <= 0.5 or escape_distance <= _MAX_ESCAPE):
                hits &= ~initial
        if not hits.any():
            return 1.0
        first = float(lower[hits].min())
        return max(0.0, first - _CLEARANCE / distance)

    def _clip(self, start, end):
        dx, dz = end[0] - start[0], end[1] - start[1]
        distance = math.hypot(dx, dz)
        if distance < 1e-7:
            return start, False
        limit = self._vector_limit(start, end)
        collision = self.game.collision
        if collision is not None and limit > 0.0:
            # Keep authored collision semantics (water, arena, intact boxes
            # and their holes). A short sweep also preserves rooftop support
            # conventions. Thin vector walls use the exact test above.
            steps = max(1, math.ceil(distance * limit / 0.42))
            prev = 0.0
            for step in range(1, steps + 1):
                t = limit * step / steps
                if collision.blocked_3d(start[0] + dx * t, self.feet, start[1] + dz * t, include_vector_buildings=False):
                    for _ in range(8):
                        mid = (prev + t) * 0.5
                        if collision.blocked_3d(start[0] + dx * mid, self.feet, start[1] + dz * mid, include_vector_buildings=False):
                            t = mid
                        else:
                            prev = mid
                    limit = max(0.0, prev - _CLEARANCE / distance)
                    break
                prev = t
        return (start[0] + dx * limit, start[1] + dz * limit), limit < 1.0

    def resolve(self, start, end, *, slide=False):
        landing, blocked = self._clip(start, end)
        collision = self.game.collision
        vectors = getattr(collision, "vector_buildings", None)
        # A grounded walk may step onto one authored support layer. Run the
        # complete volume at the raised feet plane so the same query cannot
        # bypass a wall or low ceiling.
        if blocked and slide and vectors is not None:
            support = collision.support_height(start[0], self.feet, start[1])
            height = collision.support_height(end[0], self.feet, end[1])
            rise = height - self.feet
            if abs(self.feet - support) <= 0.065 and _CLEARANCE < rise <= _MAX_STEP:
                self.feet += rise
                self.head += rise
                try:
                    raised, still_blocked = self._clip(start, end)
                    if not still_blocked:
                        return raised, False
                finally:
                    self.feet -= rise
                    self.head -= rise
        if blocked and slide:
            # Retain ordinary wall-slide without nudging a blink sideways.
            x_only, _ = self._clip(landing, (end[0], landing[1]))
            z_only, _ = self._clip(landing, (landing[0], end[1]))
            landing = min((x_only, z_only, landing), key=lambda pos: math.dist(pos, end))
        return landing, blocked

    def vertical_limit(self, start_y, end_y, xz):
        """Clip a feet-plane rise or fall against the live vector volume.

        Upward movement stops at a box underside; downward movement may land
        on a box top. Moved debris is included through _nearby_boxes().
        """
        if abs(end_y - start_y) < 1e-9:
            return end_y
        height = self.head - self.feet
        centers, half, half_y = _nearby_boxes(
            self.game, self.solid, self.half_sizes, self.half_max, xz, xz,
            min(start_y, end_y) - 0.06,
            max(start_y, end_y) + height + 0.06,
            self.radius,
        )
        x, z = xz
        near = (
            (np.abs(centers[:, 0] - x) < half + self.radius)
            & (np.abs(centers[:, 2] - z) < half + self.radius)
        )
        if end_y > start_y:
            underside = centers[near, 1] - half_y[near] - height
            crossing = underside[
                (underside >= start_y - _CLEARANCE)
                & (underside <= end_y + _CLEARANCE)
            ]
            return (
                max(start_y, float(crossing.min()) - _CLEARANCE)
                if len(crossing) else end_y
            )
        top = centers[near, 1] + half_y[near]
        crossing = top[(top <= start_y + _CLEARANCE) & (top >= end_y)]
        return float(crossing.max()) if len(crossing) else end_y
