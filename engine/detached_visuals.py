"""Read-only visual ownership for the ward's translated rigid debris."""
from itertools import chain

import numpy as np

from surface_catalog import DISTRICT


def detached_groups(game):
    # A settled body can still be listed in an active chunk. Never use chunk
    # order or object identity on the wire. Bound even the duplicate check.
    settled = game._settled_debris
    if len(settled) + sum(len(c.blocks) for c in game.debris_chunks) > 512:
        return []
    active = (b for c in game.debris_chunks for b in c.blocks)
    bodies = {id(b): b for b in chain(active, settled.values())}
    if sum(len(b.indices) for b in bodies.values()) > 4096:
        return []
    seen = set()
    groups = []
    remaining = 192
    raster = game.rasterizer
    for body in sorted(bodies.values(), key=lambda b: min(b.indices, default=-1)):
        ids = body.indices
        slots = sorted(map(int, ids))
        for i in slots:
            if i in seen:
                return []
            seen.add(i)
        # Singletons have no recoverable orientation. Only direct, upright
        # translations whose entire published pose agrees qualify.
        if not 3 <= len(ids) <= min(16, remaining) or body.omega.any():
            continue
        owner = game.building_registry.owner_of_slot(slots[0])
        if (owner is None or slots[0] < owner.slot_start or slots[-1] >= owner.slot_stop
                or any(game.building_registry.owner_of_slot(i) is not owner for i in slots[1:])):
            continue
        if not (raster.active[ids].all() and game._destruction_claimed[ids].all()
                and np.array_equal(raster.positions[ids], body.base_positions)):
            continue
        offsets = raster.offsets[ids]
        if not (np.max(np.abs(offsets[0])) > .05
                and np.max(np.abs(offsets - offsets[0])) < .001
                and np.max(np.abs(body.local_pts + body.centroid -
                                  (body.base_positions + offsets))) < .001):
            continue
        # Zero angular velocity only describes this instant (settling zeroes it).
        # Collinear centres cannot distinguish a twist around their common axis.
        # Require a well-conditioned triangle of source centres before claiming
        # the rigid body's translation. Use squared altitude in square metres.
        points = body.base_positions - body.base_positions[0]
        axis = points[np.argmax(np.einsum("ij,ij->i", points, points))]
        axis2 = float(axis @ axis)
        if axis2 < 1.e-4:
            continue
        cross = np.cross(points, axis)
        if np.max(np.einsum("ij,ij->i", cross, cross)) <= axis2 * .01**2:
            continue
        members = [[i, int(game._orig_vector_material[i]) & DISTRICT.base_mask] for i in slots]
        groups.append([owner.bldg_id, int(owner.slot_start), members])
        remaining -= len(ids)
    return groups
