"""Shared kinetic traversal. No input supplies a height, a destination or immunity."""
import math
from building_frames import footprint

import numpy as np

import domain_shell_contact as shell

from web_movement import PlayerSweep, swept_cells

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
    height, radius = None, PLAYER_RADIUS * max(1., float(actor.size))
    scene = getattr(game, 'scene_blueprint', None)
    if getattr(scene, 'unit_system', None) == 'metre' and scene.human_body_height:
        from web_fps_aim import dims
        _, height, radius = dims(actor, metric_height=scene.human_body_height)
    return PlayerSweep(game, actor, getattr(vec, 'movement_solid', vec.solid),
                       vec.half_sizes, radius, body_height=height)


def immobilized(actor):
    return (not actor.alive or getattr(actor, 'frozen', False)
            or any(getattr(actor, k, 0.) > 0. for k in
                   ('stagger_remaining', 'freeze_remaining', 'time_lock_remaining')))


def _wall_ahead(game, actor, direction, sweep, *, anchor=None, probe=1.25):
    """Two bands of attached facade, never the arena boundary / loose particles."""
    if not any(direction) or sweep is None:
        return False
    vec = game.collision.vector_buildings
    half_height = min(1.9, (sweep.head - sweep.feet) * .34)
    ys = (sweep.feet + .65, sweep.feet + .65 + half_height)
    # Same footprint and slab test as horizontal movement. A single sample
    # a metre behind the contact misses chamfers and exposed breach edges.
    x, z = actor.anchor if anchor is None else anchor
    dx, dz = delta = (direction[0] * probe, direction[1] * probe)
    slash = game.slash_system
    cell = slash.environment_cell_size
    p = vec.half_max + sweep.radius + .15
    roi = [range(math.floor((min(a,b)-p)/cell), math.floor((max(a,b)+p)/cell)+1)
           for a,b in ((x,x+dx),ys,(z,z+dz))]
    ix = np.fromiter((i for a in roi[0] for b in roi[1] for c in roi[2]
                      for i in slash.environment_cells.get((a,b,c),())), dtype=np.intp)
    raster = game.rasterizer
    live = vec.solid[ix] & raster.active[ix] & ~slash.claimed[ix]
    claimed = getattr(game, "_destruction_claimed", None)
    if claimed is not None:
        live &= ~claimed[ix]
    ix = ix[live]
    if len(ix):
        pos = raster.positions[ix] + raster.offsets[ix]
        half = vec.half_sizes[ix]
        detail = getattr(game, "impact_subcells", None)
        if detail is not None and detail.used:
            ix, pos, half = detail.boxes(ix, pos, half)
        near, far = swept_cells(game, ix, pos, half, (x, z), delta, sweep.radius)
        # Legacy oversized wall cells sometimes already overlap the body.
        # Only accept those if a forward probe still points into the wall.
        reach = sweep.radius + 1.
        inside = footprint(game, ix, pos, half, x+direction[0]*reach, z+direction[1]*reach,
                           .28, inclusive=True)
        hits = (near <= 1.) & (far > 0.) & (near < far) & ((near >= -1e-5) | inside)
        if hits.any():
            y = pos[:,1]
            # Require both bands at the same contact depth. Use authored
            # vertical pitch as before: grounded cities flatten the first
            # row visually, leaving a sub-body gap under the next row.
            low = hits & (abs(y-ys[0]) <= half+.15)
            high = hits & (abs(y-ys[1]) <= half+.15)
            if low.any() and high.any():
                entry = max(0., near[low].min(), near[high].min())
                contact = (near <= entry) & (entry < far)
                if (contact & low).any() and (contact & high).any():
                    return True
    # The 10 km scene also has physical, streamed buildings with no voxel
    # owner. Their mounted collider is the authority, not the skyline mesh.
    from world_game import PLAYER_RADIUS
    top = game.collision.mounted_macro_top(x+dx, z+dz, margin=PLAYER_RADIUS)
    return top is not None and ys[1] <= top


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


# ------------------------------------------------------------------
# Shift locomotion: <180ms tap -> dash on release; >=180ms hold -> sprint / wall climb
# ------------------------------------------------------------------
SHIFT_HOLD_THRESHOLD = 0.180
WALK_SPEED = 8.5
SPRINT_SPEED_MULT = 1.9375  # 16.46875 m/s grounded; dash and climb are independent.
CLIMB_SPEED = 14.0
TAP_DASH_DISTANCE = 14.0
AIR_DASH_DISTANCE = 14.0
SHIFT_DASH_COOLDOWN = 2.0
DASH_MIN_TRAVEL = .05


def is_grounded(game, actor) -> bool:
    coll = getattr(game, "collision", None)
    if coll is None:
        return True
    x, z = float(actor.anchor[0]), float(actor.anchor[1])
    feet = float(getattr(actor, "base_y", 0.0))
    floor = float(coll.support_height(x, feet, z))
    sweep = sweep_for(game, actor)
    on_ledge = (
        sweep is not None
        and feet - 0.065 <= sweep.vertical_limit(feet, feet - 0.12, actor.anchor) <= feet + 0.025
    )
    vy = float(getattr(actor, "_jump_vy", 0.0))
    return (abs(feet - floor) <= 0.10 or on_ledge) and abs(vy) <= 0.10 and not getattr(actor, "_traverse_in_air", False)


def refresh_air_dash_if_grounded(actor, game=None) -> None:
    if getattr(actor, "_shift_mode", "normal") != "climb":
        actor._air_dash_used = False
        if getattr(actor, "_parkour_airborne", False):
            actor._parkour_airborne = False
        motion = getattr(actor, "_parkour", None)
        if motion is not None and motion.mode != "slide":
            import parkour_momentum
            if game is not None and motion.mode in ("jump", "wall_run", "wall_jump") and parkour_momentum.is_enabled(actor):
                parkour_momentum.record_authoritative_landing(game, actor, motion)
            actor._parkour = None
        if getattr(actor, "_wall_time", 0.) or getattr(actor, "_parkour_last_wall", None):
            actor._wall_time = 0.
            actor._wall_kicks = 0
            actor._parkour_last_wall = None


def shift_status(actor) -> dict:
    mode = str(getattr(actor, "_shift_mode", "normal") or "normal")
    public_mode = mode if mode in ("sprint", "climb") else "normal"
    return {
        "locomotion_mode": public_mode,
        "air_dash_available": not bool(getattr(actor, "_air_dash_used", False)),
    }


def _shift_clock(game):
    # The standalone simulator does not have the bridge's real-time clock.
    return max(float(getattr(game, "elapsed", 0.)), float(getattr(game, "_input_elapsed", 0.)))


def shift_dash_remaining(game, actor) -> float:
    return max(0., float(getattr(actor, "_shift_dash_ready_at", 0.)) - _shift_clock(game))


def shift_down(game, actor) -> dict:
    if immobilized(actor):
        return {"ok": False, "action": "shift_down", "reason": "immobilized", **shift_status(actor)}
    now = _shift_clock(game)
    if getattr(actor, "_shift_down_at", None) is None or getattr(actor, "_shift_mode", "") == "normal":
        actor._shift_tap_armed = True
        actor._shift_down_at = now
        actor._shift_mode = "pending"
    return {"ok": True, "action": "shift_down", "mode": actor._shift_mode, **shift_status(actor)}


def _crest_height(game, actor, unit, sweep):
    """Only finish an existing climb onto a live roof within hand reach."""
    if getattr(actor, "_shift_mode", "") != "climb" or not any(unit) or sweep is None:
        return None
    x, z = actor.anchor
    reach = sweep.radius + 1.5
    point = x + unit[0] * reach, z + unit[1] * reach
    top = game.collision.rooftop_height(*point, actor.base_y)
    if not top or not -.025 <= top - actor.base_y <= 1.9:
        return None
    # Don't mistake an opening high on the facade for a landing: check
    # the live tread and the entire swept corridor at the proposed height.
    if (abs(sweep.vertical_limit(top + .03, top - .15, point) - top) > .04
            and game.collision.mounted_macro_top(*point) != top):
        return None
    rise = max(0., top - actor.base_y)
    sweep.feet += rise
    sweep.head += rise
    try:
        if not sweep.resolve(actor.anchor, point)[1]:
            return top
    finally:
        sweep.feet -= rise
        sweep.head -= rise
    return None


def climb_step(game, actor, unit, dt):
    """Shared wall contact/ceiling/crest step; callers own input or route intent."""
    if immobilized(actor):
        return None
    sweep = sweep_for(game, actor)
    can_climb = (
        getattr(actor, "preset", "") != "mahoraga"
        and any(unit)
        and _wall_ahead(game, actor, unit, sweep)
    )
    crest = None if can_climb else _crest_height(game, actor, unit, sweep)
    if can_climb or crest is not None:
        actor._shift_mode = "climb"
        actor._jump_vy = 0.0
        actor._traverse_in_air = False
        actor._traverse_drive = 0.0
        cur_y = float(getattr(actor, "base_y", 0.0))
        target_y = cur_y + CLIMB_SPEED * max(0.0, float(dt))
        if crest is not None:
            target_y = min(target_y, crest)
        target_y = sweep.vertical_limit(cur_y, target_y, actor.anchor)
        actor.base_y = target_y = shell.vertical(game, actor, float(target_y))
        if crest is not None and abs(target_y - crest) < 1e-5:
            # Advance horizontally one bounded step at a time; suppress
            # gravity only until the sole really reaches the edge.
            x, z = actor.anchor
            if abs(game.collision.support_height(x, target_y, z) - crest) < .05:
                actor._shift_mode = "sprint"
            return "crest"

        return "climb"

    return None


def shift_hold(game, actor, direction=(0.0, 0.0), dt: float = 1.0 / 60.0, *, sprint_only=False) -> dict:
    if immobilized(actor):
        actor._shift_down_at = None
        actor._shift_mode = "normal"
        return {"ok": False, "action": "shift_hold", "reason": "immobilized", **shift_status(actor)}
    now = _shift_clock(game)
    down_at = getattr(actor, "_shift_down_at", None)
    if down_at is None:
        # A held packet after an interruption may resume sprinting but is
        # never a new tap. Only an explicit key-down can arm a dash.
        actor._shift_tap_armed = False
        down_at = actor._shift_down_at = now
        if not sprint_only:
            actor._shift_mode = "pending"
            return {"ok": True, "action": "shift_hold", "mode": "pending", **shift_status(actor)}
    held = now - float(down_at)
    if not sprint_only and held + 1e-9 < SHIFT_HOLD_THRESHOLD:
        actor._shift_mode = "pending"
        return {"ok": True, "action": "shift_hold", "mode": "pending", "held": round(held, 4), **shift_status(actor)}

    length = math.hypot(*direction)
    unit = (direction[0] / length, direction[1] / length) if length > 1e-5 else (0.0, 0.0)
    mode = None if sprint_only else climb_step(game, actor, unit, dt)
    if mode is not None:
        return {"ok": True, "action": "shift_hold", "mode": mode,
                **({"held": round(held, 4)} if mode == "climb" else {}), **shift_status(actor)}

    if is_grounded(game, actor):
        actor._shift_mode = "sprint"
        return {"ok": True, "action": "shift_hold", "mode": "sprint", "held": round(held, 4), **shift_status(actor)}

    # Airborne hold without a climbable wall: mark as held so release will not fire a dash.
    actor._shift_mode = "air_hold"
    return {"ok": True, "action": "shift_hold", "mode": "air_hold", "held": round(held, 4), **shift_status(actor)}


def shift_up(bridge, actor, command: dict, forward: float, strafe: float) -> dict:
    game = bridge.game
    now = _shift_clock(game)
    down_at = getattr(actor, "_shift_down_at", None)
    prev_mode = str(getattr(actor, "_shift_mode", "normal") or "normal")
    actor._shift_down_at = None
    actor._shift_mode = "normal"

    if down_at is None:
        return {"ok": True, "action": "shift_up", "triggered": "none", **shift_status(actor)}

    held = now - float(down_at)
    # Hold (>= 180ms) or already entered sprint/climb/air_hold: exit cleanly without dashing
    if (held + 1e-9 >= SHIFT_HOLD_THRESHOLD or prev_mode in ("sprint", "climb", "air_hold")
            or not getattr(actor, "_shift_tap_armed", False)):
        return {
            "ok": True,
            "action": "shift_up",
            "triggered": "release_hold",
            "previous_mode": prev_mode,
            "held": round(held, 4),
            **shift_status(actor),
        }

    return execute_player_dash(bridge, actor, command, forward, strafe,
                               ack={"action": "shift_up", "held": round(held, 4)})


def execute_player_dash(bridge, actor, command, forward, strafe, *, ack=None):
    game = bridge.game
    now = _shift_clock(game)
    ack = {"action": "dash"} if ack is None else ack
    if immobilized(actor):
        return {**ack, "ok": False, "reason": "immobilized", **shift_status(actor)}

    # Ground and air share one timer for either dash binding.
    grounded = is_grounded(game, actor)
    if not grounded and getattr(actor, "_air_dash_used", False):
        return {**ack, "ok": False, "triggered": "none", "reason": "air_dash_spent",
                **shift_status(actor)}
    remaining = shift_dash_remaining(game, actor)
    if remaining > 1e-6:
        return {**ack, "ok": False, "triggered": "none", "reason": "dash_cooldown",
                "dash_cooldown": round(remaining, 3), **shift_status(actor)}

    if grounded:
        start = tuple(actor.anchor)
        blocked = bridge._player_blink(actor, command, forward, strafe, distance=TAP_DASH_DISTANCE)
        moved = math.dist(start, actor.anchor) > DASH_MIN_TRAVEL
        if moved:
            actor._shift_dash_ready_at = now + SHIFT_DASH_COOLDOWN
        return {
            **ack, "ok": moved, "triggered": "ground_dash" if moved else "none",
            **({} if moved else {"reason": "dash_blocked"}),
            "pos": list(actor.anchor), "base_y": round(float(actor.base_y), 4),
            "distance": round(math.dist(start, actor.anchor), 3),
            "blocked": blocked, "dash_cooldown": SHIFT_DASH_COOLDOWN if moved else 0.,
            **shift_status(actor),
        }

    # Airborne tap dash: once per airtime, towards crosshair 3D direction.
    sight = bridge._fps_aim(actor, command)
    if sight is not None:
        dx, dy, dz = sight.direction
    else:
        mag = math.hypot(forward, strafe)
        f_use, s_use = (forward / mag, strafe / mag) if mag > 0.01 else (1.0, 0.0)
        dx, dz = bridge._player_direction(actor, command, f_use, s_use)
        dy = 0.0
    old_pos = (float(actor.anchor[0]), float(actor.base_y) + 1.8, float(actor.anchor[1]))
    blocked = bridge._move_player(actor, dx * AIR_DASH_DISTANCE, dz * AIR_DASH_DISTANCE, slide=True)
    cur_y = float(getattr(actor, "base_y", 0.0))
    target_y = cur_y + dy * AIR_DASH_DISTANCE
    sweep = sweep_for(game, actor)
    if sweep is not None:
        target_y = sweep.vertical_limit(cur_y, target_y, actor.anchor)
    coll = getattr(game, "collision", None)
    if coll is not None:
        floor_y = float(coll.support_height(actor.anchor[0], target_y, actor.anchor[1]))
        target_y = max(floor_y, target_y)
    accessible_y = shell.vertical(game, actor, target_y)
    blocked = blocked or accessible_y != target_y
    target_y = accessible_y
    new_pos = (float(actor.anchor[0]), float(target_y) + 1.8, float(actor.anchor[1]))
    moved = math.dist(old_pos, new_pos) > DASH_MIN_TRAVEL
    if moved:
        actor.base_y = float(target_y)
        actor._jump_vy = 0.0
        actor._air_dash_used = True
        actor._shift_dash_ready_at = now + SHIFT_DASH_COOLDOWN
        bridge.director._set_action(actor.identifier, "dash_in", 0.28, dashing=True)
        bridge.director._spawn_dash_trail(actor, old_pos, new_pos)
        bridge.director._emit_cue("shunpo", preset=actor.preset)
    return {
        **ack, "ok": moved, "triggered": "air_dash" if moved else "none",
        **({} if moved else {"reason": "dash_blocked"}),
        "distance": round(math.dist(old_pos, new_pos), 3),
        "dash_cooldown": SHIFT_DASH_COOLDOWN if moved else 0.,
        "direction": [round(float(dx), 4), round(float(dy), 4), round(float(dz), 4)],
        "pos": [actor.anchor[0], actor.anchor[1]],
        "base_y": round(float(actor.base_y), 4),
        "blocked": blocked,
        **shift_status(actor),
    }
