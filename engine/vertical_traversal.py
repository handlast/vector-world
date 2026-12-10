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


def _wall_ahead(game, actor, direction, sweep):
    """Two bands of attached facade, never the arena boundary / loose particles."""
    if not any(direction) or sweep is None:
        return False
    vec = game.collision.vector_buildings
    half_height = min(1.9, (sweep.head - sweep.feet) * .34)
    x = actor.anchor[0] + direction[0] * (sweep.radius + 1.0)
    z = actor.anchor[1] + direction[1] * (sweep.radius + 1.0)
    # Only attached building pixels are useful purchase for a wall-run.
    # Keep transient debris/claimed positions from becoming climbable walls.
    # World positions for these static cells come from the same live raster.
    slash = game.slash_system
    cell = slash.environment_cell_size
    p = vec.half_max + .28
    ys = (sweep.feet + .65, sweep.feet + .65 + half_height)
    roi = [range(math.floor((lo-p)/cell), math.floor((hi+p)/cell)+1)
           for lo,hi in ((x,x),(ys[0],ys[1]),(z,z))]
    ix = np.fromiter((i for a in roi[0] for b in roi[1] for c in roi[2]
                      for i in slash.environment_cells.get((a,b,c),())), dtype=np.intp)
    ix = ix[vec.solid[ix] & game.rasterizer.active[ix] & ~slash.claimed[ix]]
    if not len(ix):
        return False
    pos = game.rasterizer.positions[ix] + game.rasterizer.offsets[ix]
    half = vec.half_sizes[ix]
    same = (abs(pos[:,0]-x) <= half+.28) & (abs(pos[:,2]-z) <= half+.28)
    return all(np.any(same & (abs(pos[:,1]-y) <= half+.15)) for y in ys)


def launch(game, actor, direction=(0.,0.), *, wall_only=False):
    if immobilized(actor):
        return None, 'immobilized'
    if getattr(actor,'preset','') == 'mahoraga':
        return None, 'ground_bound'
    dm = getattr(game, "domain_manager", None)
    ai_committed = (not getattr(actor, "_player_controlled", False)
                    and (getattr(actor, "ai_telegraph", 0.) > 0. or getattr(actor, "ai_pending_skill", "")))
    if ai_committed or (dm is not None and dm.is_furnace_charging(actor.identifier)):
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
    if ((abs(feet-floor) > .10 and not on_ledge) or abs(getattr(actor,'_jump_vy',0.)) > .10
            or getattr(actor,'_traverse_in_air',False)):
        return None, 'airborne'
    length = math.hypot(*direction)
    unit = tuple(d/length for d in direction) if length > 1e-5 else (0.,0.)
    wall = _wall_ahead(game,actor,unit,sweep)
    if wall_only and not wall:
        return None, 'no_wall'
    if sweep and sweep.vertical_limit(feet,feet+.85,actor.anchor) < feet+.80:
        return None, 'low_ceiling'
    actor._jump_vy = WALL_VY if wall else AIR_VY
    actor._traverse_in_air = True
    actor._traverse_ready_at = getattr(game, 'elapsed', 0.) + 1.05
    actor._traverse_axis = unit
    actor._traverse_drive = .82 if wall else .32
    actor._traverse_mode = 'wall_run' if wall else 'air_step'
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
