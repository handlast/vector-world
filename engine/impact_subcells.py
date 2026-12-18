"""Bounded pressure refinement of surveyed non-bearing glazing.

The building graph keeps one logical bay for attachment, never 27 supports.
Its surviving occupancy is authoritative for physical boxes and VEC1 alike.
Reserved VEC1 rows are views of that occupancy, never independent damage or
dust targets. Children follow their owner if the rest of the panel detaches.
"""
from __future__ import annotations

from itertools import product

import numpy as np

from voxel_scale_tiers import ENV_MAX_SCALE, tier_size

PART = "impact-detail-reserved"
MAX_PARENTS = 32
PER_CONTACT = 12
PARENT_BYTE = 51
CHILD_BYTE = 17
PITCH = CHILD_BYTE * ENV_MAX_SCALE / 255.
assert PITCH >= tier_size(0) and 3 * CHILD_BYTE == PARENT_BYTE
OFFSETS = (np.indices((3, 3, 3), dtype=np.float32).reshape(3, -1).T - 1.) * PITCH
CAPACITY = MAX_PARENTS * len(OFFSETS)
# Matching 3x3 subfaces (also clipped edges for compressed authored rows).
_GRID = np.arange(27).reshape(3,3,3)
_FULL = np.ones(27, bool)
_FACES = {side: _GRID[tuple(slice(None) if not v else (2 if v > 0 else 0)
                            for v in side)].reshape(-1)
          for side in product((-1,0,1), repeat=3)}


def reserve(builder):
    # Outside the street hash. Appended after every authored index. No slot
    # enters any body's ownership range or gets a damage/collision proxy.
    for _ in range(CAPACITY):
        builder.add((0., -500., 0.), (0, 1, 0), ".", "#000000", PART)


class ImpactSubcells:
    def __init__(self, game, scale):
        self.start = len(scale) - CAPACITY
        glyphs = game.world.entity.glyphs
        if not all(g.part == PART for g in glyphs[self.start:]):
            raise ValueError("expected reserved impact detail tail")
        self.eligible = np.fromiter((g.part == "struct-glass" for g in glyphs), bool)
        self.eligible &= scale == PARENT_BYTE
        scale[self.start:] = CHILD_BYTE
        game.rasterizer.active[self.start:len(scale)] = False
        self.slot = np.full(len(scale), -1, dtype=np.int16)
        self.parent = np.empty(MAX_PARENTS, dtype=np.intp)
        self.live = np.zeros((MAX_PARENTS, len(OFFSETS)), dtype=bool)
        self.used = 0
        self.changed = []
        self.frames = getattr(game, "building_frames", None)
        self.offsets = (OFFSETS[None] if self.frames is None else
                        (OFFSETS @ self.frames.bases).astype(np.float32))
        self.slot_keys = np.zeros(MAX_PARENTS, dtype=np.uint8)
        self.frame_revision = 0
        self.frame_ranges = []

    def reset(self):
        self.changed.clear()
        self.slot.fill(-1)
        self.slot_keys.fill(0)
        if self.frame_ranges:
            self.frame_ranges = []
            self.frame_revision += 1
        self.live.fill(False)
        self.used = 0

    def pressure(self, game, hits, center, radius, bound_outer):
        """After material/strength checks, sample the same sphere at child centres.

        Interior bays stay on the fast ordinary debris path. Only the ring
        needs samples. A tangency or exhausted pool never punches a coarse hole.
        Subsequent hits intersect the surviving mask, never replenish it.
        """
        self.changed.clear()
        rows = np.flatnonzero(self.eligible[hits])
        if not len(rows):
            return hits
        ids = hits[rows]
        r = game.rasterizer
        delta = r.positions[ids] + r.offsets[ids] - center
        if self.frames is not None:
            self.frames.localize(ids, delta)
        reach = radius * game._material_radius_scale[ids]
        if bound_outer:
            reach = np.minimum(reach, radius)
        # Farthest child centre. Full coverage uses the original physical
        # owner (which still draws/collides as its remaining subset, if split).
        rim = np.sum((np.abs(delta) + PITCH)**2, axis=1) > reach**2
        if not rim.any():
            return hits
        keep = np.ones(len(hits), dtype=bool)
        keep[rows[rim]] = False
        # Prioritise existing partials, then the largest likely intersections.
        rr = np.flatnonzero(rim)
        score = np.linalg.norm(delta[rr], axis=1) - reach[rr]
        score[self.slot[ids[rr]] >= 0] -= 4.
        picked = rr[np.argsort(score, kind="stable")[:PER_CONTACT]]
        dist = delta[picked, None] + OFFSETS
        inside = np.einsum("ijk,ijk->ij", dist, dist) <= reach[picked, None]**2
        for k, cut in zip(picked, inside):
            if not cut.any():
                continue
            i = ids[k]
            s = self.slot[i]
            if s < 0:
                if self.used >= MAX_PARENTS:
                    continue
                s = self.used
                self.used += 1
                self.slot[i] = s
                self.parent[s] = i
                if self.frames is not None and (key := self.frames.keys[i]):
                    self.slot_keys[s] = key
                    start = int(self.start + s*len(OFFSETS))
                    self.frame_ranges = [*self.frame_ranges, [start, start+len(OFFSETS), int(key)]]
                    self.frame_revision += 1
                self.live[s] = True
            remaining = self.live[s] & ~cut
            if remaining.any():
                if not np.array_equal(remaining, self.live[s]):
                    self.live[s] = remaining
                    self.changed.append(int(i))
            else:
                # The last subset leaves as one piece via the regular
                # claimed/debris path. Don't resurrect missing subcells.
                keep[rows[k]] = True
        return hits[keep]

    def detach_lost_faces(self, game):
        """Prune only lost facade attachments. Never add support by subdivision."""
        affected = []
        vectors = game.collision.vector_buildings
        for i in self.changed:
            owner = vectors.owner[i]
            graph = game._structural_support_graphs[int(vectors.bodies[owner][0])]
            a = int(graph.ids.searchsorted(i))
            live = self.live[self.slot[i]]
            for b in graph.neighbors[a]:
                relative = graph.positions[b] - graph.positions[a]
                if key := self.slot_keys[self.slot[i]]:
                    relative = self.frames.bases[key] @ relative
                side = tuple(1 if x > .6 else -1 if x < -.6 else 0 for x in relative)
                s = self.slot[graph.ids[b]]
                other = _FULL if s < 0 else self.live[s]
                if not (live[_FACES[side]] & other[_FACES[tuple(-x for x in side)]]).any():
                    graph.drop_cladding_edge(a, b)
                    affected.append(i)
        return np.asarray(affected, dtype=np.intp)

    def boxes(self, ids, centers, half):
        """Expand broad-phase owners to occupied collision boxes, keeping source IDs."""
        rows = self.slot[ids]
        split = rows >= 0
        if not split.any():
            return ids, centers, half
        parents = np.flatnonzero(split)
        row, child = np.nonzero(self.live[rows[parents]])
        src = parents[row]
        return (np.concatenate((ids[~split], ids[src])),
                np.concatenate((centers[~split], centers[src] + self.offsets[self.slot_keys[rows[src]], child])),
                np.concatenate((half[~split], np.full(len(src), PITCH/2, dtype=half.dtype))))

    def frame(self, game, active, material, crack):
        """Populate otherwise inactive reserved rows under the normal VEC1 lock."""
        if not self.used:
            return active, CAPACITY
        r = game.rasterizer
        parents = self.parent[:self.used]
        tail = slice(self.start, self.start + self.used * len(OFFSETS))
        visible = active.copy()
        visible[parents] = False
        visible[tail] = (self.live[:self.used] & active[parents, None]).ravel()
        r.positions[tail] = (r.positions[parents, None] + r.offsets[parents, None] + self.offsets[self.slot_keys[:self.used]]).reshape(-1, 3)
        source = np.repeat(parents, len(OFFSETS))
        r.colors[tail] = r.colors[source]
        inherited = material[source]
        dirty = np.flatnonzero(material[tail] != inherited)
        if len(dirty):
            game._battle_mat_dirty.update((self.start + dirty).tolist())
            material[tail] = inherited
        if crack is not None:
            crack[tail] = crack[source]
        # Keep gameplay counters in source units; neither idle slots nor
        # replaced-but-still-standing parents count as destroyed.
        stationary = (r.offsets[parents]**2).sum(axis=1) <= .04
        correction = CAPACITY - int(visible[tail].sum()) + int((active[parents] & stationary).sum())
        return visible, correction
