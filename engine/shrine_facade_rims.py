"""Surface receipts for real Shrine shears, not the decorative airborne storm."""
from collections import defaultdict
import math

import numpy as np

import surface_cut

# Bound pulse work, mesh size and the per-client surface delta independently of
# field radius. Don't build adjacency graphs (especially in the streamed ward).
MAX_BUILDINGS = 4
MAX_BODY_CELLS = 8192
MAX_PIECES = 24


def _best_run(vectors, owner, hit_ids, field):
    """Find a connected outer lip where a removed row meets an attached one."""
    game = vectors.game
    raster = game.rasterizer
    body = vectors.bodies[owner]
    if len(body) > MAX_BODY_CELLS:
        return None
    # The city's metric shells use vertical columns on a shared XZ lattice.
    # No guesses across a setback, gap, tilted piece or adjacent building.
    tops = {}
    static = hit_ids[~raster.offsets[hit_ids].any(axis=1)]
    for i, (x, y, z) in zip(static.tolist(), raster.positions[static].tolist()):
        if (x, z) not in tops or y > tops[x, z][0]:
            tops[x, z] = y, i
    if len(tops) < 2:
        return None
    low = min(p[0] for p in tops.values())
    high = max(p[0] for p in tops.values()) + 2 * vectors.half_max + .01
    ys = raster.positions[body, 1]
    candidates = body[(ys > low) & (ys <= high) & raster.active[body] & ~game.slash_system.claimed[body]]
    candidates = candidates[~raster.offsets[candidates].any(axis=1)]
    cx, _, cz = field.center.tolist()
    rows = defaultdict(list)
    # For each street-facing column, only the first facade in that body
    # can carry a visible lip. A parallel back wall is not a front wall.
    faces = {}
    for x, z in tops:
        for axis, plane, along in ((0, x, z), (2, z, x)):
            eye = cx if axis == 0 else cz
            key = axis, along
            dist = abs(eye-plane)
            if dist < faces.get(key, math.inf):
                faces[key] = dist
    for j, (x, y, z) in zip(candidates.tolist(), raster.positions[candidates].tolist()):
        pair = tops.get((x, z))
        if not pair:
            continue
        below, i = pair
        h = float(vectors.half_sizes[j])
        if not (0 < y - below <= h + float(vectors.half_sizes[i]) + .001):
            continue
        for axis, plane, along, eye in ((0, x, z, cx), (2, z, x, cz)):
            if abs(eye-plane) > faces[axis, along]:
                continue
            sign = 1 if eye >= plane else -1
            rows[axis, sign, plane, y, h].append((along, j))

    best, score = None, 0.
    for (axis, sign, plane, y, h), cells in rows.items():
        if len(cells) < 2:
            continue
        cells.sort()
        split = 0
        for end in range(1, len(cells)+1):
            if end < len(cells) and cells[end][0]-cells[end-1][0] <= h*2 + .001:
                continue
            if end-split >= 2:
                span = cells[end-1][0]-cells[split][0] + 2*h
                # Prefer the frontage opposite the field instead of a long,
                # heavily foreshortened return. Side faces remain depth tested.
                normal_dist = abs(float(field.center[axis]) - plane)
                along_dist = abs(float(field.center[2-axis]) - (cells[split][0]+cells[end-1][0])*.5)
                value = span * normal_dist / max(.1, math.hypot(normal_dist, along_dist))
                if value > score:
                    best = axis, sign, plane, y, h, cells[split:end]
                    score = value
            split = end
    return best


def record_rims(game, field, hits):
    """Write clipped, owner-backed strips only for directly cut buildings."""
    vectors = getattr(getattr(game, "collision", None), "vector_buildings", None)
    feel = getattr(game, "combat_feel", None)
    if not field.wide_area or not hasattr(feel, "surface_cuts") or not hasattr(vectors, "bodies"):
        return
    owners = vectors.owner[hits]
    names, counts = np.unique(owners[owners >= 0], return_counts=True)
    left = MAX_PIECES
    for owner in names[np.argsort(-counts, kind="stable")[:MAX_BUILDINGS]]:
        if left < 2:
            break
        run = _best_run(vectors, owner, hits[owners == owner], field)
        if run is None:
            continue
        axis, sign, plane, y, h, cells = run
        normal = [0., 0., 0.]
        normal[axis] = float(sign)
        pieces = []
        for k, (along, j) in enumerate(cells[:min(left, 9)]):
            # Miter overlapping VEC1 cells at their shared midpoint. Never
            # bridge a missing cell or paint the back of a now-empty opening.
            start = (cells[k-1][0]+along)*.5 if k else along-h
            end = (cells[k+1][0]+along)*.5 if k+1 < len(cells) else along+h
            if end-start < .01:
                continue
            poly = []
            for u, inset in ((start, 0.), (end, 0.), (end, 1.), (start, 1.)):
                p = [0., y-h+inset*min(.52, h*.55), 0.]
                p[axis] = plane+sign*(h+.009)
                p[2-axis] = u
                poly.append(p)
            # A contested sphere may cut across the interior of a strip even
            # when all four corners lie outside. Reject on conservative bounds.
            mid = tuple((a+b)*.5 for a,b in zip(poly[0], poly[2]))
            r = .5*math.dist(poly[0], poly[2]) + .002
            if (math.dist(mid, field.center)+r > field.radius or
                    any(math.dist(mid, c) <= math.sqrt(r2)+r for c,r2 in field.excluded)):
                continue
            pieces.append((j, poly))
        if pieces:
            feel._projectile_event_seq += 1
            surface_cut.record(feel.surface_cuts, feel._projectile_event_seq, normal, pieces, 'shrine_rim')
            left -= len(pieces)
