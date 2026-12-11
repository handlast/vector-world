"""Shared kinetic traversal. No input supplies a height, a destination or immunity."""
import math

import numpy as np

from web_movement import PlayerSweep

GRAVITY = 34.
AIR_VY = 24.
WALL_VY = 42.


def sweep_for(game, actor):
    vec = getattr(getattr(game, 'collision', None), 'vector_buildings', None)
    if vec is None:
        return None
    if not hasattr(vec, 'solid') or not hasattr(vec, 'half_sizes'):
        return None
    from world_game import PLAYER_RADIUS
    return PlayerSweep(game, actor, getattr(vec, 'movement_solid', vec.solid),
                       vec.half_sizes, PLAYER_RADIUS * max(1., float(actor.size)))


def immobilized(actor):
    return (not actor.alive or getattr(actor, 'frozen', False)
            or any(getattr(actor, k, 0.) > 0. for k in
                   ('stagger_remaining', 'freeze_remaining', 'time_lock_remaining')))


def _vector_ledge(game, sweep, start, direction, *, initial=False, previous_feet=None):
    """Find a real, still-attached ledge, including tops exposed by damage."""
    vec = game.collision.vector_buildings
    raster, slash = game.rasterizer, game.slash_system
    dx, dz = direction
    if not any(direction):
        return None
    x, z = start
    cell = slash.environment_cell_size
    end = x + dx * (sweep.radius + .85), z + dz * (sweep.radius + .85)
    pad = vec.half_max + .25
    lo_y = sweep.feet + (.60 if initial else -.30)
    if not initial and previous_feet is not None:
        # Include the ledge height crossed by this tick, even at a slower
        # WebSocket cadence where the feet can overshoot the narrow band.
        lo_y = min(lo_y, previous_feet - .025)
    hi_y = sweep.feet + 2.45
    axes = ((min(x, end[0]), max(x, end[0])), (lo_y, hi_y),
            (min(z, end[1]), max(z, end[1])))
    ranges = [range(math.floor((lo-pad)/cell), math.floor((hi+pad)/cell)+1)
              for lo, hi in axes]
    ix = np.fromiter((i for a in ranges[0] for b in ranges[1] for c in ranges[2]
                      for i in slash.environment_cells.get((a,b,c), ())), dtype=np.intp)
    ix = ix[vec.solid[ix] & (vec.owner[ix] >= 0) & raster.active[ix] & ~slash.claimed[ix]]
    if not len(ix):
        return None
    centers = raster.positions[ix] + raster.offsets[ix]
    half = vec.half_sizes[ix]
    half_y = np.where((centers[:,1] > -.35) & (centers[:,1] < .45), half*.28, half)
    tops = centers[:,1] + half_y
    # An initial vault requires a face standing at the player's current level;
    # never hoist onto a floating piece or a roof across empty space.
    candidates = (tops >= lo_y) & (tops <= hi_y)
    if initial:
        candidates &= centers[:,1] - half_y <= sweep.feet + .55
    for advance in (.30, .50, .70, .85):
        distance = sweep.radius + advance
        target = x + dx*distance, z + dz*distance
        inside = (candidates & (abs(centers[:,0]-target[0]) <= half + .06)
                  & (abs(centers[:,2]-target[1]) <= half + .06))
        if inside.any():
            top = float(tops[inside].max())
            if top > game.collision.ground_height(*target) + .5:
                return target, top
    return None


def _wall_ahead(game, actor, direction, sweep):
    """Two bands of attached facade, never the arena boundary / loose particles."""
    if not any(direction) or sweep is None:
        return None
    vec = game.collision.vector_buildings
    half_height = min(1.9, (sweep.head - sweep.feet) * .34)
    x = actor.anchor[0] + direction[0] * (sweep.radius + 1.0)
    z = actor.anchor[1] + direction[1] * (sweep.radius + 1.0)
    # Only attached building pixels are useful purchase for a wall-run.
    # Keep transient debris/claimed positions from becoming climbable walls.
    # World positions for these static cells come from the same live raster.
    slash = game.slash_system
    cell = slash.environment_cell_size
    # Search the entire capsule width on either heading, then project each
    # live box onto forward and tangent axes. World X/Z cannot stand in for
    # those axes or a ninety-degree rotation changes whether a wall is usable.
    lateral = sweep.radius + .28
    p = vec.half_max + .28
    dx, dz = direction
    side_x, side_z = -dz, dx
    bx, bz = p+abs(side_x)*lateral,p+abs(side_z)*lateral
    ys = (sweep.feet + .65, sweep.feet + .65 + half_height)
    roi = [range(math.floor((lo-pad)/cell), math.floor((hi+pad)/cell)+1)
           for lo,hi,pad in ((x,x,bx),(ys[0],ys[1],p),(z,z,bz))]
    ix = np.fromiter((i for a in roi[0] for b in roi[1] for c in roi[2]
                      for i in slash.environment_cells.get((a,b,c),())), dtype=np.intp)
    ix = ix[vec.solid[ix] & game.rasterizer.active[ix] & ~slash.claimed[ix]]
    if not len(ix):
        return None
    pos = game.rasterizer.positions[ix] + game.rasterizer.offsets[ix]
    half = vec.half_sizes[ix]
    delta_x, delta_z = pos[:,0]-x, pos[:,2]-z
    along = delta_x*dx + delta_z*dz
    across = delta_x*side_x + delta_z*side_z
    extent = half*(abs(dx)+abs(dz))
    same = (abs(along) <= extent+.28) & (abs(across) <= extent+lateral)
    bands = tuple(same & (abs(pos[:,1]-y) <= half+.15) for y in ys)
    owners = vec.owner[ix]
    supported = np.intersect1d(owners[bands[0]],owners[bands[1]])
    supported = supported[supported>=0]
    if not len(supported):
        return None
    candidates = np.flatnonzero(bands[0] & np.isin(owners,supported))
    nearest = int(candidates[np.argmin(abs(along[candidates]) + abs(across[candidates])*.25)])
    center = pos[nearest]
    # The query direction points into the facade; the usable wall normal
    # points back toward the player.
    contact = center - np.array((direction[0], 0.0, direction[1])) * half[nearest]
    return {
        "point": [float(v) for v in contact],
        "normal": [-float(direction[0]), -float(direction[1])],
    }


def wall_ahead(game, actor, sweep=None):
    """Return the current facade support used by an active wall run."""
    direction = getattr(actor, "_traverse_axis", (0.0, 0.0))
    sweep = sweep or sweep_for(game, actor)
    contact = _wall_ahead(game, actor, direction, sweep)
    previous = (getattr(actor, "_traverse_support", {}) or {}).get("wall") or {}
    if contact is None and sweep is not None and previous:
        candidate = _vector_ledge(game, sweep, actor.anchor, direction)
        if candidate is not None:
            target, top = candidate
            contact = {"point": [target[0], top, target[1]],
                       "normal": [-direction[0], -direction[1]], "ledge": True}
    return contact


def launch(game, actor, direction=(0.,0.), *, wall_only=False):
    if immobilized(actor):
        return None, 'immobilized'
    if getattr(actor,'preset','') == 'mahoraga':
        return None, 'ground_bound'
    dm = getattr(game, "domain_manager", None)
    ai_committed = (not getattr(actor, "_player_controlled", False)
                    and (getattr(actor, "ai_telegraph", 0.) > 0. or getattr(actor, "ai_pending_skill", "")))
    furnace_check = getattr(dm, "is_furnace_charging", None)
    if ai_committed or (callable(furnace_check) and furnace_check(actor.identifier)):
        return None, 'committed'
    if getattr(game, 'elapsed', 0.) < getattr(actor,'_traverse_ready_at',-1.):
        return None, 'cooldown'
    coll = getattr(game, 'collision', None)
    if coll is None:
        return None, 'no_support'
    x,z = actor.anchor
    feet = actor.base_y
    floor = coll.support_height(x,feet,z)
    sweep = sweep_for(game, actor)
    on_ledge = (sweep is not None and feet - .065 <= sweep.vertical_limit(feet, feet-.12, actor.anchor) <= feet+.025)
    length = math.hypot(*direction)
    unit = tuple(d/length for d in direction) if length > 1e-5 else (0.,0.)
    wall = _wall_ahead(game,actor,unit,sweep)
    short = None
    if not wall and sweep is not None and not getattr(actor, '_traverse_in_air', False):
        short = _vector_ledge(game, sweep, actor.anchor, unit, initial=True)
        if short is not None:
            target, top = short
            # Must meet the face now rather than jump at it from a distance.
            near = (x + unit[0]*.18, z + unit[1]*.18)
            clear_on_entry = sweep.vertical_limit(feet, top + .035, actor.anchor) >= top
            if not clear_on_entry or sweep._vector_limit(actor.anchor, near) >= 1.0:
                short = None
            else:
                wall = {"point":[target[0],top,target[1]],
                        "normal":[-unit[0],-unit[1]], "ledge":True}
    if wall_only and not wall:
        return None, 'no_wall'
    traversing = bool(getattr(actor, '_traverse_in_air', False))
    wall_chain = traversing and wall is not None
    if ((abs(feet-floor) > .10 and not on_ledge and not wall_chain)
            or (abs(getattr(actor,'_jump_vy',0.)) > .10 and not wall_chain)
            or (traversing and not wall_chain)):
        return None, 'airborne'
    if traversing and not wall:
        return None, 'airborne'
    if not short and sweep and sweep.vertical_limit(feet,feet+.85,actor.anchor) < feet+.80:
        return None, 'low_ceiling'
    actor._jump_vy = (math.sqrt(2 * GRAVITY * float(getattr(game, "gravity_scale", 1.))
                               * (short[1] - feet + .75)) + 2.0
                      if short else WALL_VY if wall else AIR_VY)
    actor._traverse_in_air = True
    actor._traverse_ready_at = getattr(game, 'elapsed', 0.) + 1.05
    actor._traverse_axis = unit
    actor._traverse_drive = .82 if wall else .32
    actor._traverse_mode = 'wall_run' if wall else 'air_step'
    actor._traverse_steps = int(getattr(actor, '_traverse_steps', 0)) + 1
    actor._traverse_support = {
        "mode": actor._traverse_mode,
        "feet": [round(float(x), 3), round(float(feet), 3), round(float(z), 3)],
        "floor": round(float(floor), 3),
        "wall": wall,
    }
    return actor._traverse_mode, None


def glide(game, actor, dt, sweep):
    remaining = getattr(actor,'_traverse_drive',0.)
    if remaining <= 0. or sweep is None:
        return
    actor._traverse_drive = max(0.,remaining-dt)
    dx,dz = actor._traverse_axis
    dist = min(remaining,dt) * (8. if actor._traverse_mode == 'wall_run' else 11.)
    start = actor.anchor
    dest = (start[0]+dx*dist,start[1]+dz*dist)
    end, _ = sweep.resolve(start, dest, slide=actor._traverse_mode == "wall_run")
    if start != end:
        actor.anchor = end
        idx = np.asarray(actor.glyph_indexes,dtype=np.intp)
        if len(idx):
            offsets = game.rasterizer.offsets
            idx = idx[idx<len(offsets)]
            offsets[idx,0] += end[0]-start[0]
            offsets[idx,2] += end[1]-start[1]


def settle_ledge(game, actor, sweep, *, previous_feet=None):
    """Carry a wall-runner just over an intact roof edge once feet clear it."""
    if sweep is None or getattr(actor, "_traverse_mode", "") != "wall_run":
        return False
    collision = getattr(game, "collision", None)
    if collision is None:
        return False
    dx, dz = getattr(actor, "_traverse_axis", (0.0, 0.0))
    distance = sweep.radius + 0.85
    target = (
        float(actor.anchor[0]) + dx * distance,
        float(actor.anchor[1]) + dz * distance,
    )
    support = float(collision.support_height(
        target[0], float(actor.base_y) + 0.04, target[1],
    ))
    start = (float(actor.anchor[0]), float(actor.anchor[1]))
    ground = float(collision.ground_height(target[0], target[1]))
    is_vector_ledge = support <= ground + 0.5 or support > float(actor.base_y) + 2.45
    if is_vector_ledge:
        candidate = _vector_ledge(game, sweep, start, (dx, dz), previous_feet=previous_feet)
        if candidate is None:
            return False
        target, support = candidate
        if support > actor.base_y + .025:
            return False
    # Rooftop support becomes queryable up to 2.4m before the feet reach its
    # walking plane. Use that same engine margin for the ledge carry.
    height = sweep.head - sweep.feet
    old_feet, old_head = sweep.feet, sweep.head
    # Mantle onto the roof plane before the horizontal sweep. At the last
    # facade row the body otherwise intersects that row while trying to step
    # over its top, even though the roof query has already accepted support.
    sweep.feet, sweep.head = support, support + height
    try:
        landing, blocked = sweep.resolve(start, target)
    finally:
        sweep.feet, sweep.head = old_feet, old_head
    if blocked or math.dist(landing, target) > 0.08:
        return False
    actor.anchor = landing
    actor.base_y = support
    actor._jump_vy = 0.0
    actor._traverse_in_air = False
    actor._traverse_drive = 0.0
    actor._traverse_landed = "ledge" if is_vector_ledge else "roof"
    actor._support_point = [round(landing[0], 3), round(support, 3), round(landing[1], 3)]
    if game.rasterizer is not None and len(actor.glyph_indexes):
        idx = np.asarray(actor.glyph_indexes, dtype=np.intp)
        idx = idx[idx < len(game.rasterizer.offsets)]
        game.rasterizer.offsets[idx, 0] += landing[0] - start[0]
        game.rasterizer.offsets[idx, 2] += landing[1] - start[1]
    return True


def projectile_threat(game, actor, shot, dt):
    """Intersect the future XZ disk AND body height; predict physical rise.

    Returns (threat, jump_clears). Never grant a blanket flag to hit resolution.
    """
    vx,vy,vz = shot.velocity
    speed2 = vx*vx+vz*vz
    if speed2 < .01:
        return False, False
    dx, dz = actor.anchor[0]-shot.position[0], actor.anchor[1]-shot.position[2]
    near = (dx*vx+dz*vz)/speed2
    body_r = shot.radius + 3.2*actor.size
    gap2 = body_r**2 - ((dx-vx*near)**2+(dz-vz*near)**2)
    if near <= 0 or gap2 < 0:
        return False, False
    band = math.sqrt(gap2/speed2)
    entry, exit_ = max(0.,near-band), min(shot.remaining,near+band)
    if entry > .68 or exit_ < entry:
        return False, False
    is_arrow = shot.skill_name == 'fuga_flame'
    h = (3.4*actor.size if is_arrow else actor.center_height) + actor.base_y
    r = shot.radius + (2.*actor.size if is_arrow else 3.2*actor.size)
    y0,y1 = shot.position[1]+vy*entry, shot.position[1]+vy*exit_
    if max(y0,y1) < h-r or min(y0,y1) > h+r:
        return False, False
    if entry <= .075 or max(y0,y1)>h+.15 or getattr(actor,'preset','')=='mahoraga':
        return True, False
    gravity = GRAVITY * float(getattr(game,'gravity_scale',1.))
    # The shot advances before the AI actor. Reserve one tick's lead plus the
    # semi-implicit integration margin; check both ends of the contact window.
    def lift(t):
        t = max(0.,t-dt)
        return max(0., AIR_VY*t - .5*gravity*t*(t+dt))
    rise = min(lift(entry),lift(exit_))
    sweep = sweep_for(game,actor)
    if sweep is not None:
        rise = sweep.vertical_limit(actor.base_y,actor.base_y+rise,actor.anchor)-actor.base_y
    return True, h+rise-r > max(y0,y1)+.12
