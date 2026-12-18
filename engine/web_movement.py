"""Swept player movement for the Three.js vector arena.

Game colliders still own arena bounds and intact structures. The vector stream
can protrude beyond those coarse colliders (and keep pieces after a breach), so
we also sweep the player's volume against the very same active vector boxes.
"""

from __future__ import annotations

import math

import numpy as np

import domain_shell_contact as shell
from building_frames import footprint, clip_upright


_CLEARANCE = 0.025
_MAX_ESCAPE = 2.75
_MAX_STEP = 0.6
_SOLE_RADIUS = 0.22  # finite footprint bridges sub-voxel rooftop seams, not a missing tile


def swept_box_intervals(centers, half, start, delta):
    """Entry/exit fractions for a horizontal sweep against expanded boxes."""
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
    return lower, upper


def swept_cells(game, ids, centers, half, start, delta, radius):
    frames = getattr(game, "building_frames", None)
    if frames is None or not (keys := frames.keys[ids]).any():
        return swept_box_intervals(centers, half + radius, start, delta)
    lower, upper = swept_box_intervals(centers, half*frames.expand[keys] + radius, start, delta)
    clip_upright(frames, keys, centers, half, start, delta, radius, lower, upper)
    return lower, upper


def _nearby_boxes(game, solid, half_sizes, half_max, start, end, feet, head, radius, *, return_ids=False):
    raster = game.rasterizer
    slash = game.slash_system
    if raster is None or not len(solid):
        if return_ids:
            return np.empty((0, 3)), np.empty(0), np.empty(0), np.empty(0, dtype=np.intp)
        return np.empty((0, 3)), np.empty(0), np.empty(0)
    # Authored centers use the existing scene hash. Claimed vectors can
    # travel outside their original bucket; check their *current* positions.
    # This also works for rubble after the active rigid-body chunk settles.
    cell = slash.environment_cell_size
    frames = getattr(game, "building_frames", None)
    pad = (max(half_max, frames.half_max) if frames is not None else half_max) + radius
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
        # Ownership changes before motion. Until an active piece moves, its
        # old position still blocks. Never double-count it in the static hash.
        indexes = np.concatenate((indexes[~slash.claimed[indexes]], claimed))
    indexes = indexes[solid[indexes] & raster.active[indexes]]
    centers = raster.positions[indexes] + raster.offsets[indexes]
    half = half_sizes[indexes]
    detail = getattr(game, "impact_subcells", None)
    if detail is not None and detail.used:
        indexes, centers, half = detail.boxes(indexes, centers, half)
    # Same near-ground vertical flattening as the vector box shader.
    half_y = np.where((centers[:, 1] > -0.35) & (centers[:, 1] < 0.45), half * 0.28, half)
    hits_height = ((centers[:, 1] + half_y > feet + _CLEARANCE)
                   & (centers[:, 1] - half_y < head))
    if return_ids:
        return centers[hits_height], half[hits_height], half_y[hits_height], indexes[hits_height]
    return centers[hits_height], half[hits_height], half_y[hits_height]


class VectorBuildings:
    """Web authority for authored building body, roofs, and flight impacts."""

    def __init__(self, game, geometry, half_sizes):
        self.game = game
        self.half_sizes = half_sizes
        self.half_max = max(float(half_sizes.max(initial=0.0)), getattr(getattr(game, "building_frames", None), "half_max", 0.))
        self.solid = np.zeros(len(half_sizes), dtype=bool)
        self.owner = np.full(len(half_sizes), -1, dtype=np.int16)
        self.bodies = [indexes for _, indexes in geometry]
        self.cohesive_bodies = {}
        self.cohesive_roots = set()
        self.roofs = {}
        self.struct_roof_bins = {}
        self.struct_bin_width = {}
        self.walkable_storeys = set()
        # Flat-city glyph centers have zero thickness in the analytic floor,
        # but their VEC1 boxes do not. Index the authored XZ cells once;
        # craters, trenches and uproot edit Y in place. At query time read
        # active flags and current offsets, never a cached top height.
        self.floor_bins = {}
        self.floor_outer = np.zeros(len(half_sizes), dtype=bool)
        self.floor_far = np.zeros(len(half_sizes), dtype=bool)
        scene = getattr(game, "scene_blueprint", None)
        ward = getattr(scene, "scene_id", None) == "shibuya_ward_2025"
        previous = getattr(game.collision, "vector_buildings", None) if ward else None
        if previous is not None:
            # The ward streamer pins the station floor to the same slots.
            self.floor_bins = previous.floor_bins
        elif getattr(scene, "terrain", "") == "flat_city":
            pos = game.rasterizer.positions
            is_macro = scene.scene_id == "tokyo_10km"
            is_outer_grid = float(scene.extent) == 160.0 or is_macro
            for i, glyph in enumerate(game.world.entity.glyphs[:len(half_sizes)]):
                if glyph.part not in ("road", "path", "park-ground", "river-water", "stone-embankment"):
                    continue
                x, _, z = pos[i]
                max_xz = max(abs(x), abs(z))
                self.floor_outer[i] = is_outer_grid and max_xz > 42.0
                self.floor_far[i] = is_macro and max_xz > 160.0
                # Include every static bucket the rendered tile touches.
                half = 5.95 if self.floor_far[i] else (1.951 if self.floor_outer[i] else float(half_sizes[i]))
                for cx in range(math.floor((x-half)/4), math.floor((x+half)/4)+1):
                    for cz in range(math.floor((z-half)/4), math.floor((z+half)/4)+1):
                        self.floor_bins.setdefault((cx,cz), []).append(i)
            self.floor_bins = {key: np.asarray(indexes, dtype=np.intp)
                               for key, indexes in self.floor_bins.items()}
        glyphs = game.world.entity.glyphs
        for i, (collider, indexes) in enumerate(geometry):
            self.solid[indexes] = collider.label != "interior-decor"
            self.owner[indexes] = i
            ys = game.rasterizer.positions[indexes, 1]
            if ward:
                if collider.label == "interior-walk":
                    self._add_storey_index(collider, indexes, frame=0)
                elif collider.label == "interior-decor":
                    self.roofs[id(collider)] = indexes[:0]
                else:
                    # Streamed surveyed shells have only one walkable roof.
                    self.roofs[id(collider)] = indexes[np.abs(ys - collider.height) < .15]
                continue
            authored_storeys = [
                j for j in indexes if (glyphs[j].part.startswith("bond-concrete-slab-")
                                       or (glyphs[j].part == "bond-concrete-base" and ys[0] < .45))
            ]
            struct_storeys = [
                j for j in indexes
                if glyphs[j].part == "struct-slab"
                or (glyphs[j].part in ("struct-bearing", "struct-decor")
                    and abs(float(game.rasterizer.positions[j, 1]) - collider.height) < 0.15)
            ]
            if authored_storeys and ys[0] < .45:
                self.walkable_storeys.add(id(collider))
                self.roofs[id(collider)] = np.asarray(authored_storeys, dtype=np.intp)
            elif struct_storeys:
                frames = getattr(game, "building_frames", None)
                frame = frames.keys[indexes[0]] if frames is not None else 0
                self._add_storey_index(collider, struct_storeys, frame)
            else:
                self.roofs[id(collider)] = indexes[np.abs(ys - collider.height) < 0.15]
        # The surveyed shells share a 1.2 m authored lattice. Use actual
        # face contacts within each owned shell: a legacy 3.68 m proximity
        # cell can bridge a missing entire storey of these smaller voxels.
        if getattr(scene, "scene_id", None) == "shibuya_scramble":
            self.cohesive_roots.update(int(ids[0]) for ids in self.bodies if len(ids))
        spans = {}
        for prop in game.world.prop_geometry:
            if prop.collider.label != "viaduct":
                continue
            owner = int(self.owner[prop.start])
            if owner >= 0:
                spans.setdefault(prop.prop_index, []).append(owner)
        for owners in spans.values():
            # Collision still has one live roof per tread. Structure uses
            # a single physical adjacency graph for the scene-authored bridge.
            common = np.concatenate([self.bodies[owner] for owner in owners])
            self.cohesive_roots.add(int(common[0]))
            self.cohesive_bodies.update({owner: common for owner in owners})

    def _add_storey_index(self, collider, indexes, frame):
        key = id(collider)
        self.walkable_storeys.add(key)
        self.roofs[key] = np.asarray(indexes, dtype=np.intp)
        frames = getattr(self.game, "building_frames", None)
        expansion = frames.expand[frame] if frame else 1.
        width = self.struct_bin_width[key] = 2 if frame or collider.label == "interior-walk" else 4
        buckets = {}
        for i in indexes:
            x, _, z = map(float, self.game.rasterizer.positions[i])
            reach = float(self.half_sizes[i])*expansion + .58 + .35 + .001
            for bx in range(math.floor((x - reach) / width), math.floor((x + reach) / width) + 1):
                for bz in range(math.floor((z - reach) / width), math.floor((z + reach) / width) + 1):
                    buckets.setdefault((bx, bz), []).append(i)
        self.struct_roof_bins[key] = {
            cell: np.asarray(ids, dtype=np.intp) for cell, ids in buckets.items()
        }

    def floor_height(self, x, z):
        idx = self.floor_bins.get((math.floor(x / 4), math.floor(z / 4)))
        if idx is None:
            return None
        raster = self.game.rasterizer
        # Typical street bins have only a few tiles. Read live transforms
        # directly instead of allocating a dozen arrays per contact.
        if len(idx) <= 8:
            best = None
            for i in idx:
                if not raster.active[i]:
                    continue
                outer = self.floor_outer[i]
                half = self.half_sizes[i]
                width = 5.95 if self.floor_far[i] else (1.951 if outer else float(half))
                px, py, pz = raster.positions[i] + raster.offsets[i]
                if abs(px - x) > width or abs(pz - z) > width:
                    continue
                flat = outer or -0.35 < py < 0.45
                top = float(py) + float(half) * (0.28 if flat else 1.0)
                if best is None or top > best:
                    best = top
            return best
        pos = raster.positions[idx] + raster.offsets[idx]
        half = self.half_sizes[idx]
        outer = self.floor_outer[idx]
        far = self.floor_far[idx]
        half_xz = np.where(far, 5.95, np.where(outer, 1.951, half))
        inside = ((np.abs(pos[:,0] - x) <= half_xz) & (np.abs(pos[:,2] - z) <= half_xz)
                  & raster.active[idx])
        if not inside.any():
            return None
        y = pos[:,1]
        flat = outer | ((y > -0.35) & (y < 0.45))
        tops = y + half * np.where(flat, 0.28, 1.0)
        return float(tops[inside].max())

    def floor_heights_for_columns(self, columns):
        """Sample fixed XZ columns against live tiles, gathering each bin once."""
        heights = np.full(len(columns), np.nan, dtype=np.float64)
        groups = {}
        for i, (x, z) in enumerate(columns):
            groups.setdefault((math.floor(float(x) / 4), math.floor(float(z) / 4)), []).append(i)
        raster = self.game.rasterizer
        for key, rows in groups.items():
            idx = self.floor_bins.get(key)
            if idx is None:
                continue
            if len(idx) <= 8 or len(rows) == 1:
                for row in rows:
                    h = self.floor_height(*map(float, columns[row]))
                    if h is not None:
                        heights[row] = h
                continue
            idx = idx[raster.active[idx]]
            if not len(idx):
                continue
            pos = raster.positions[idx] + raster.offsets[idx]
            half = self.half_sizes[idx]
            outer = self.floor_outer[idx]
            width = np.where(self.floor_far[idx], 5.95, np.where(outer, 1.951, half))
            y = pos[:, 1]
            tops = y + half * np.where(outer | ((y > -0.35) & (y < 0.45)), 0.28, 1.0)
            # Bound scratch size for dense imported scenes as well as the pilot.
            for start in range(0, len(rows), 128):
                block = rows[start:start + 128]
                xz = columns[block].astype(pos.dtype, copy=False)
                inside = ((np.abs(xz[:, 0, None] - pos[:, 0]) <= width)
                          & (np.abs(xz[:, 1, None] - pos[:, 2]) <= width))
                values = np.where(inside, tops, -np.inf).max(axis=1)
                heights[block] = np.where(np.isfinite(values), values, np.nan)
        return heights

    def rubble_height(self, x, cy, z):
        # Settled fragments keep claimed ownership; a cleared/re-hit piece
        # must not keep supporting an actor at its old bounding rectangle.
        g = self.game
        claimed = np.flatnonzero(g.slash_system.claimed[:len(self.solid)] & self.solid)
        if not len(claimed):
            return None
        r = g.rasterizer
        pos = r.positions[claimed] + r.offsets[claimed]
        half = self.half_sizes[claimed]
        detail = getattr(g, "impact_subcells", None)
        if detail is not None and detail.used:
            claimed, pos, half = detail.boxes(claimed, pos, half)
        y = pos[:,1]
        top = y + np.where((y > -0.35) & (y < 0.45), 0.28 * half, half)
        within = (r.active[claimed] & (top <= cy + _MAX_STEP)
                  & footprint(g, claimed, pos, half, x, z, _SOLE_RADIUS, inclusive=True))
        return float(top[within].max()) if within.any() else None

    def affected_buildings(self, indexes):
        owners = np.unique(self.owner[indexes])
        group = {}
        for owner in owners:
            if owner >= 0:
                body = self.cohesive_bodies.get(int(owner), self.bodies[int(owner)])
                group[int(body[0])] = body
        return list(group.values())

    def owns(self, collider):
        return id(collider) in self.roofs

    def blocked(self, x, y, z, *, radius=0.55, height=1.8):
        centers, half, _, ids = _nearby_boxes(
            self.game, self.solid, self.half_sizes, self.half_max,
            (x, z), (x, z), y, y + height, radius, return_ids=True,
        )
        return bool(footprint(self.game, ids, centers, half, x, z, radius).any())

    def roof_height(self, collider, x, y, z):
        storeys = id(collider) in self.walkable_storeys
        if ((not storeys and y < collider.height - 2.4)
                or abs(x - collider.x) > collider.half_width + self.half_max
                or abs(z - collider.z) > collider.half_depth + self.half_max):
            return 0.0
        key = id(collider)
        bins = self.struct_roof_bins.get(key)
        width = self.struct_bin_width.get(key, 4)
        idx = self.roofs[key] if bins is None else bins.get((math.floor(x / width), math.floor(z / width)))
        if idx is None or not len(idx):
            return 0.0
        raster = self.game.rasterizer
        offsets = raster.offsets[idx]
        intact = raster.active[idx] & ~(np.abs(offsets) > 0.35).any(axis=1)
        if self.game._destruction_claimed is not None:
            intact &= ~self.game._destruction_claimed[idx]
        idx = idx[intact]
        centers = raster.positions[idx] + raster.offsets[idx]
        half = self.half_sizes[idx]
        if storeys:
            half_y = np.where((centers[:, 1] > -.35) & (centers[:, 1] < .45), half*.28, half)
        else:
            half_y = half
        tops = centers[:, 1] + half_y
        # Viaduct stairs must step up as the movement capsule reaches their
        # leading edge; a narrower footprint collides before it can climb.
        sole_radius = .58 if collider.label == "viaduct" or storeys else _SOLE_RADIUS
        reach = 2.4
        if storeys:
            # Do not auto-step onto the interior's low second storey from below.
            reach = (_MAX_STEP if collider.label == "interior-walk"
                     else np.where(np.abs(centers[:, 1] - collider.height) < 0.15, 2.4, _MAX_STEP))
        above_support = (footprint(self.game, idx, centers, half, x, z, sole_radius, inclusive=True)
                         & (y + reach >= tops))
        return float(tops[above_support].max(initial=0.0))


class PlayerSweep:
    def __init__(self, game, actor, solid, half_sizes, body_radius, *, body_height=None):
        self.game = game
        self.solid = solid
        self.half_sizes = half_sizes
        self.half_max = max(float(half_sizes.max(initial=0.0)), getattr(getattr(game, "building_frames", None), "half_max", 0.))
        self.radius = body_radius
        self.feet = float(actor.base_y)
        height = max(3.4 * float(actor.size), 2.0 * float(actor.center_height))
        calibrated = getattr(getattr(game, "scene_blueprint", None), "human_body_height", None)
        if calibrated is not None and getattr(actor, "preset", None) in {"gojo_satoru", "ryomen_sukuna"}:
            height = calibrated * float(actor.size)
        self.head = self.feet + (height if body_height is None else float(body_height))

    def _vector_limit(self, start, end, *, contacts=None):
        centers, half, _, box_ids = _nearby_boxes(
            self.game, self.solid, self.half_sizes, self.half_max,
            start, end, self.feet, self.head, self.radius, return_ids=True,
        )
        if not len(centers):
            return 1.0
        delta = (end[0] - start[0], end[1] - start[1])
        lower, upper = swept_cells(self.game, box_ids, centers, half, start, delta, self.radius)
        hits = (upper > 0.0) & (lower < 1.0) & (lower < upper)
        distance = math.hypot(*delta)
        initial = hits & (lower < 0.0)
        if initial.any():
            x = centers[initial, 0] - start[0]
            z = centers[initial, 2] - start[1]
            h = half[initial] + self.radius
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
        first = max(0.0, float(lower[hits].min()))
        if contacts is not None:
            # Only the reachable contact layer, not everything down a long
            # dash. Crowded heaps are solid rather than unbounded push work.
            ids = box_ids[hits & (lower <= first + _CLEARANCE / distance)]
            detail = getattr(self.game, "impact_subcells", None)
            if detail is not None and detail.used:
                ids = ids[np.sort(np.unique(ids, return_index=True)[1])]
            contacts.extend(ids[:9].tolist())  # eight pushes max; ninth signals a heap
        return max(0.0, first - _CLEARANCE / distance)

    def _clip(self, start, end, *, allow_push=False):
        dx, dz = end[0] - start[0], end[1] - start[1]
        distance = math.hypot(dx, dz)
        if distance < 1e-7:
            return start, False
        contacts = [] if allow_push else None
        limit = self._vector_limit(start, end, contacts=contacts)
        collision = self.game.collision
        if collision is not None and limit > 0.0:
            # Keep authored collision semantics (water, arena, intact boxes
            # and their holes). A short sweep also preserves rooftop support
            # conventions. Thin vector walls use the exact test above.
            steps = max(1, math.ceil(distance * limit / 0.42))
            prev = 0.0
            for step in range(1, steps + 1):
                t = limit * step / steps
                if collision.blocked_3d(start[0] + dx * t, self.feet, start[1] + dz * t, include_vector_buildings=False, swept_move=True):
                    for _ in range(8):
                        mid = (prev + t) * 0.5
                        if collision.blocked_3d(start[0] + dx * mid, self.feet, start[1] + dz * mid, include_vector_buildings=False, swept_move=True):
                            t = mid
                        else:
                            prev = mid
                    contacts = None  # terrain was closer than the debris
                    limit = max(0.0, prev - _CLEARANCE / distance)
                    break
                prev = t
        claimed = getattr(self.game, "_destruction_claimed", None)
        if contacts and len(contacts) <= 8 and claimed is not None and claimed[contacts].all():
            import scene_destruction
            if scene_destruction.push_contact_debris(self.game, contacts, start, (dx, dz)):
                # The new pose must actually clear the capsule. Don't grant
                # passthrough or apply another push on a slide/step retry.
                return self._clip(start, end)
        return (start[0] + dx * limit, start[1] + dz * limit), limit < 1.0

    def resolve(self, start, end, *, slide=False, allow_push=True, report_shell=True):
        # Restrict the reachable path BEFORE any rubble push, slide, or
        # wall-slam query. A shell is not a destructible street building.
        end, shell_hit = shell.horizontal(self.game, start, end, self.feet, slide=slide)
        landing, blocked = self._clip(start, end, allow_push=allow_push)
        collision = self.game.collision
        vectors = getattr(collision, "vector_buildings", None)
        # Only a grounded walk may step onto a low support. Keep the exact
        # sweep at the higher sole/head elevation: stairs cannot bypass a
        # wall, a low ceiling, or a blink landing inside one.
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
                        return raised, shell_hit and report_shell
                finally:
                    self.feet -= rise
                    self.head -= rise
        if blocked and slide:
            # Retain ordinary wall-slide without nudging a blink sideways.
            x_goal, _ = shell.horizontal(self.game, landing, (end[0], landing[1]), self.feet)
            z_goal, _ = shell.horizontal(self.game, landing, (landing[0], end[1]), self.feet)
            x_only, _ = self._clip(landing, x_goal)
            z_only, _ = self._clip(landing, z_goal)
            landing = min((x_only, z_only, landing), key=lambda pos: math.dist(pos, end))
        return landing, blocked or (shell_hit and report_shell)

    def vertical_limit(self, start_y, end_y, xz):
        """Sweep sole/head planes against the live boxes, including moved debris.

        Upward queries use the underside, not the rooftop support heuristic.
        A box already intersecting the body can never be promoted to a floor.
        """
        if abs(end_y - start_y) < 1e-9:
            return end_y
        height = self.head - self.feet
        centers, half, half_y, ids = _nearby_boxes(
            self.game, self.solid, self.half_sizes, self.half_max, xz, xz,
            min(start_y, end_y) - .06, max(start_y, end_y) + height + .06, self.radius, return_ids=True)
        x, z = xz
        near = footprint(self.game, ids, centers, half, x, z, self.radius)
        if end_y > start_y:
            underside = centers[near, 1] - half_y[near] - height
            crossing = underside[(underside >= start_y - _CLEARANCE) & (underside <= end_y + _CLEARANCE)]
            return max(start_y, float(crossing.min()) - _CLEARANCE) if len(crossing) else end_y
        top = centers[near, 1] + half_y[near]
        crossing = top[(top <= start_y + _CLEARANCE) & (top >= end_y)]
        return float(crossing.max()) if len(crossing) else end_y
