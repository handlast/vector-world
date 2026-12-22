"""Draw the physical subgrade revealed by missing/lifted pavement, not a new collider.

The vector stream already enumerates changed rows. Only selected pavement rows are
tracked here; rebuilding or transmitting the whole city floor on combat ticks would
cost much more than the visual fix. Height is sampled from the terrain authority,
never from the distant visual backing or from the top of floating rubble.
"""

from collections import Counter
import math

import numpy as np


PAVEMENT = frozenset(("road", "path", "park-ground", "stone-embankment"))
MAX_PATCHES = 4096
PATCHES_PER_FRAME = 24
MIN_EXPOSURE = .12
SKIN = .018


class TerrainSubstrate:
    def __init__(self, glyphs, n):
        self.floor = np.asarray(
            [g.part in PAVEMENT for g in glyphs[:n]], dtype=np.bool_)
        self.floor_ids = np.flatnonzero(self.floor)
        self.tiles = {}
        self.sent = {}
        self.pending = {}
        self.cell_tiles = {}
        self.terrain_revision = -1
        self.trace_revision = -1
        self.terrain_shapes = Counter()
        self.terrain_paths = ()

    def drop(self, i):
        tile = self.tiles.pop(i)
        for key in self.cell_keys(*self.bounds(*tile)):
            bucket = self.cell_tiles[key]
            bucket.remove(i)
            if not bucket:
                del self.cell_tiles[key]
        self.pending[i] = None

    def note(self, game, indexes):
        if not len(indexes):
            return
        indexes = indexes[indexes < len(self.floor)]
        floors = indexes[self.floor[indexes]]
        if not len(floors):
            return
        raster = game.rasterizer
        vector = game.collision.vector_buildings
        if vector is None:
            return
        for index in floors:
            i = int(index)
            dx, dy, dz = raster.offsets[i]
            # An intact lowered tile remains the walkable/rendered surface.
            # In particular, never flatten Purple's real depressed road layer.
            revealed = (not raster.active[i] or dy > MIN_EXPOSURE or
                        max(abs(dx), abs(dz)) > MIN_EXPOSURE)
            if not revealed:
                if i in self.tiles:
                    self.drop(i)
                continue
            if i in self.tiles:
                continue
            x, _, z = raster.positions[i]
            macro = getattr(getattr(game, "scene_blueprint", None), "scene_id", None) == "tokyo_10km"
            # Tokyo's deliberately overlapping live boxes cover a lattice
            # finer than their rendered width. Give each exposed sample its
            # own footprint so the substrate never draws overlapping sheets.
            half = (5.851 if vector.floor_far[i] else 1.951 if vector.floor_outer[i]
                    else .651 if macro else float(vector.half_sizes[i]))
            if half <= 0:
                continue
            if len(self.tiles) >= MAX_PATCHES:
                self.drop(next(iter(self.tiles)))  # newer battle damage stays represented
            self.tiles[i] = (round(float(x), 4), round(float(z), 4), round(half, 4))
            for key in self.cell_keys(*self.bounds(*self.tiles[i])):
                self.cell_tiles.setdefault(key, set()).add(i)
            self.pending[i] = None

    def note_full(self, game):
        # A full VEC1 frame can follow a streamed district swap. Its pinned
        # pavement keeps IDs, but may have been reset/restored by the engine.
        floor = self.floor_ids
        raster = game.rasterizer
        offsets = raster.offsets[floor]
        moved = ((offsets[:, 1] > MIN_EXPOSURE) | (np.abs(offsets[:, 0]) > MIN_EXPOSURE) |
                 (np.abs(offsets[:, 2]) > MIN_EXPOSURE) | ~raster.active[floor])
        ids = floor[moved]
        if self.tiles:
            ids = np.union1d(ids, np.fromiter(self.tiles, dtype=np.intp))
        self.note(game, ids)

    @staticmethod
    def bounds(x, z, radius):
        return x - radius, z - radius, x + radius, z + radius

    @staticmethod
    def cell_keys(x0, z0, x1, z1):
        for x in range(math.floor(x0 / 12), math.floor(x1 / 12) + 1):
            for z in range(math.floor(z0 / 12), math.floor(z1 / 12) + 1):
                yield x, z

    def invalidate_shape_changes(self, collision, traces):
        # Diff the bounded collision ledger only on terrain revisions. A
        # growing furrow can invalidate its new tip, not the whole street.
        shapes = Counter(("crater", *crater) for crater in collision.terrain_craters)
        shapes.update(("hole", h.x, h.z, h.radius) for h in collision.holes.values()
                      if h.kind in ("terrain", "bridge"))
        if traces:
            shapes.update({("repair", x, z, math.sqrt(r2), age)
                           for patches in traces.repairs.values() for x, z, r2, age in patches})
        bounds = [self.bounds(row[1], row[2], row[3] * (1.15 if row[0] == "crater" else 1.))
                  for row in shapes.keys() | self.terrain_shapes.keys()
                  if shapes[row] != self.terrain_shapes[row]]
        paths = tuple(tuple(span) for span in traces.paths) if traces else ()
        for i in range(max(len(paths), len(self.terrain_paths))):
            old = self.terrain_paths[i] if i < len(self.terrain_paths) else ()
            new = paths[i] if i < len(paths) else ()
            if old == new:
                continue
            if old and new and old[:2] == new[:2] and old[4:] == new[4:]:
                ends = (old[2:4], new[2:4])
            else:
                ends = tuple(point for path in (old, new) if path for point in (path[:2], path[2:4]))
            width = max(p[6] for p in (old, new) if p)
            xs, zs = zip(*ends)
            bounds.append((min(xs)-width, min(zs)-width, max(xs)+width, max(zs)+width))
        self.terrain_shapes, self.terrain_paths = shapes, paths
        stale = set()
        for x0, z0, x1, z1 in bounds:
            for key in self.cell_keys(x0,z0,x1,z1):
                for i in self.cell_tiles.get(key, ()):
                    x,z,r = self.tiles[i]
                    if x+r >= x0 and x-r <= x1 and z+r >= z0 and z-r <= z1:
                        self.pending[i] = None
                        if self.sent.pop(i, None) is not None:
                            stale.add(i)
        return sorted(stale)

    def consume(self, collision, *, force_full=False):
        if not self.tiles and not self.pending:
            return {"full": True, "add": [], "remove": []} if force_full else None
        traces = collision.skill_ground_traces
        revision, trace_revision = collision.terrain_revision, getattr(traces, "revision", 0)
        if revision != self.terrain_revision or trace_revision != self.trace_revision:
            self.terrain_revision, self.trace_revision = revision, trace_revision
            # Drop obsolete surfaces immediately even if the replacement is
            # deferred. Never show an old flat cap over a new depression.
            removals = self.invalidate_shape_changes(collision, traces)
        elif not self.pending and not force_full:
            return None
        else:
            removals = []
        shaped = bool(self.terrain_shapes or self.terrain_paths)
        additions = []
        for _ in range(min(PATCHES_PER_FRAME, len(self.pending))):
            i = next(iter(self.pending))
            del self.pending[i]
            tile = self.tiles.get(i)
            if tile is None:
                if self.sent.pop(i, None) is not None:
                    removals.append(i)
                continue
            x, z, r = tile
            if not shaped and collision.flat_ground:
                n = 1
                heights = (round(collision.terrain_height(x, z) - SKIN, 4),) * 4
            else:
                # Keep the sharpest local marks resolved without a dense mesh
                # for the bare 10 km region. Shared tile corners use the same
                # terrain query. A small bias prevents coplanar flicker.
                n = max(1, min(6, math.ceil(r * 2)))
                heights = tuple(
                    round(collision.terrain_height(x - r + 2*r*a/n, z - r + 2*r*b/n) - SKIN, 4)
                    for b in range(n + 1) for a in range(n + 1))
                if max(heights) - min(heights) < .0001:
                    n, heights = 1, (heights[0],) * 4
            face = (i, x, z, r, n, heights)
            if self.sent.get(i) != face:
                self.sent[i] = face
                additions.append(face)
        if force_full:
            # A full replacement supersedes even unconsumed removals. Keep
            # pending new geometry bounded as usual; deliver it incrementally.
            for i in self.sent.keys() - self.tiles.keys():
                self.sent.pop(i)
            return {"full": True, "add": list(self.sent.values()), "remove": []}
        return {"add": additions, "remove": removals} if additions or removals else None
