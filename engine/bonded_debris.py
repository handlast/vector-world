"""Adapter: authored bond changes to live scene rigid blocks and vector IDs."""
import numpy as np

import bonded_structure


def impact_members(block, half_sizes, downward_speed):
    """Deliver impact only to members at the current downward footprint.

    Values are gameplay bond impulses, not SI loads. Candidate contacts
    use the actual moved samples and the unbroken internal edges.
    """
    assembly = block.assembly
    if assembly is None or len(block.member_keys) < 2:
        return {}
    lows = block.local_pts[:, 1] - half_sizes[block.indices]
    front = set(map(int, block.indices[lows <= lows.min() + .36]))
    strength = min(3.8, max(0.0, downward_speed - 5.0) * .34)
    delivered = {key: strength for key in block.member_keys
                 if not front.isdisjoint(map(int, assembly.ids[key]))}
    if any(max(delivered.get(a, 0.), delivered.get(b, 0.)) > assembly.joints[a, b]
           for a, b in assembly.live_edges):
        return delivered
    return {}


def resolve(game, assembly, delivered, mode, center, normal=None):
    import scene_destruction as sd
    if not delivered or mode not in ("erase", "blast", "uproot", "shred"):
        return ()
    obsolete, new, erased = assembly.resolve(delivered, erase=(mode == "erase"))
    # A liberated rigid member no longer needs its old weld to be pushed.
    # Wake it again at its *current* pose, not at its original facade slot.
    kicked = []
    for keys in sorted(assembly.groups - new):
        power = max((delivered.get(k,0.) for k in keys),default=0.)
        if power <= 0.:
            continue
        block = next((b for ch in game.debris_chunks for b in ch.blocks
                      if b.assembly is assembly and b.member_keys == keys),None)
        if block is None:
            first = int(assembly.ids[keys[0]][0])
            block = game._settled_debris.get(first)
        if block is None or block.assembly is not assembly:
            continue
        if block.settled:
            game._settled_debris.pop(int(block.indices[0]),None)
            sd._remove_block_support(game,block)
            for ch in game.debris_chunks:
                ch.blocks = [b for b in ch.blocks if b is not block]
            game.debris_chunks = [ch for ch in game.debris_chunks if ch.blocks]
            block.settled = False
            sd._push(game,sd.DebrisChunk(block.indices,[block],2.,"bonded",tuple(map(float,center))))
        n = (block.centroid-center).astype(np.float32)
        if np.linalg.norm(n) < .1:
            n[:] = (0.,1.,0.)
        n /= np.linalg.norm(n)
        block.velocity += n*min(12.,6.*power / len(block.indices)**.5)
        block.velocity[1] += min(3.,power)
        kicked.extend(map(int,block.indices))
    if not obsolete and not new and not erased:
        return tuple(kicked)
    moving = {}
    for chunk in game.debris_chunks:
        for b in chunk.blocks:
            if getattr(b, "assembly", None) is assembly and b.member_keys in obsolete:
                moving[b.member_keys] = b
        chunk.blocks = [b for b in chunk.blocks if not (getattr(b, "assembly", None) is assembly
                                                        and b.member_keys in obsolete)]
    game.debris_chunks = [ch for ch in game.debris_chunks if ch.blocks]
    for key,b in tuple(game._settled_debris.items()):
        if getattr(b, "assembly", None) is assembly and b.member_keys in obsolete:
            moving[b.member_keys] = b
            del game._settled_debris[key]
    for b in moving.values():
        sd._remove_block_support(game,b)
    affected = set(erased).union(*new)
    ids = np.concatenate([assembly.ids[k] for k in sorted(affected)])
    g = game.rasterizer
    game._destruction_claimed[ids] = True
    game.slash_system.claimed[ids] = True
    for key in erased:
        gone = assembly.ids[key]
        g.active[gone] = False
        game.erased_env_indexes.update(map(int, gone))
    blocks = []
    for keys in sorted(new):
        idx = np.concatenate([assembly.ids[k] for k in keys])
        base = g.positions[idx].copy()
        points = base + g.offsets[idx]
        centroid = points.mean(axis=0)
        local = points-centroid
        mass = sum(len(assembly.ids[k])*bonded_structure.MATERIAL[assembly.members[k].material][0]
                   for k in keys)
        impulse = max((delivered.get(k,0.) for k in keys), default=0.)
        direction = np.asarray(normal if normal is not None else centroid-center, dtype=np.float32).copy()
        if np.linalg.norm(direction) < .1:
            direction = np.array([0.,.1,-1.], dtype=np.float32)
        direction /= max(1.e-6, float(np.linalg.norm(direction)))
        vel = direction * min(20., 13.*impulse/max(1.,mass**.5))
        vel[1] += min(5.,1.8*impulse)
        spin = np.cross([0.,1.,0.], direction).astype(np.float32)*min(1.6,impulse)
        parent = next((b for old,b in moving.items() if keys[0] in old), None)
        if parent is not None:
            vel += parent.velocity + np.cross(parent.omega, centroid-parent.centroid)
            spin += parent.omega
        block = sd.RigidBlock(idx,base,local,centroid,vel,spin, float(-local[:,1].min()+bonded_structure.HALF))
        block.assembly, block.member_keys = assembly, keys
        if len(keys) >= 3 and np.ptp(points[:, 1]) >= 5.0 and parent is None:
            # A failed off-axis joint applies toppling torque to the actual
            # unsupported compound, even if the hit was paid by a member
            # that did not stay in this component.
            horizontal = np.array([center[0]-centroid[0], 0., center[2]-centroid[2]], dtype=np.float32)
            distance = float(np.linalg.norm(horizontal))
            if distance > .1:
                horizontal /= distance
                block.velocity += horizontal * 1.25
                block.omega += np.cross([0., 1., 0.], horizontal).astype(np.float32) * .75
        blocks.append(block)
    if blocks:
        indices = np.concatenate([b.indices for b in blocks])
        sd._push(game, sd.DebrisChunk(indices,blocks,3., "bonded",tuple(map(float,center))))
    return tuple(kicked) + tuple(map(int, ids))


def restore_bonded_members(game, targets):
    """Repair a whole cohesive member/compound, not arbitrary sample IDs.
    Weld only to surviving static neighbors. A floating island cannot become
    a static blocker without a path to a footing.
    """
    import scene_destruction as sd
    remainder = targets
    count = 0
    for obj in getattr(game, "_bonded_assemblies", ()):
        if not np.isin(remainder, obj.all_ids).any():
            continue
        raw = set(map(int, remainder))
        requested = {k for k,ids in obj.ids.items() if any(int(i) in raw for i in ids)}
        remainder = remainder[~np.isin(remainder, obj.all_ids)]
        airborne = set().union(*obj.groups)
        for group in obj.groups:
            if requested.intersection(group):
                requested.update(group)
        fixed = set(obj.members) - (obj.removed | airborne)
        restorable = requested & (obj.removed | airborne)
        reachable = fixed | {k for k in restorable if obj.members[k].anchored}
        welds = {edge for edge in obj.joints if restorable.intersection(edge)
                 and set(edge) <= fixed | restorable}
        for _ in range(len(restorable)):
            new = set().union(*(set(edge) for edge in welds if reachable.intersection(edge)))
            if new <= reachable:
                break
            reachable |= new
        selected = restorable & reachable
        if not selected:
            continue
        obj.live_edges.update(e for e in welds if set(e) <= reachable)
        obj.removed -= selected
        obj.groups = {g for g in obj.groups if not selected.intersection(g)}
        ids = np.concatenate([obj.ids[k] for k in sorted(selected)])
        def keep(block):
            if getattr(block,"assembly",None) is obj and selected.intersection(block.member_keys):
                sd._remove_block_support(game,block)
                return False
            return True
        for key,block in tuple(game._settled_debris.items()):
            if not keep(block):
                del game._settled_debris[key]
        for ch in game.debris_chunks:
            kept = [b for b in ch.blocks if keep(b)]
            if len(kept) != len(ch.blocks):
                ch.blocks = kept
                ch.indices = np.concatenate([b.indices for b in kept]) if kept else ids[:0]
        game.debris_chunks = [ch for ch in game.debris_chunks if ch.blocks]
        game.rasterizer.offsets[ids] = 0.
        game.rasterizer.active[ids] = True
        game._destruction_claimed[ids] = False
        game.slash_system.claimed[ids] = False
        game.erased_env_indexes.difference_update(map(int,ids))
        game.displaced_env_indexes.difference_update(map(int,ids))
        count += len(ids)
    return remainder, count
