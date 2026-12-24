"""Player parkour only. Commands request actions, never energy, velocity or a wall.

Input lease, swept collision and gravity are owned by ArenaBridge and the normal
body update. A wall or mantle ledge is a fresh live solid contact, never a
decorative skyline or teleport.
"""
from dataclasses import dataclass
import math

import vertical_traversal as vt

JUMP_SPEED = 11.4
SPRINT = vt.WALK_SPEED * vt.SPRINT_SPEED_MULT
WALL_SPEED = max(16.5, SPRINT * 1.18)
WALL_KICK = 13.
WALL_SECONDS = 1.15
MAX_KICKS = 2
SLIDE_SECONDS = .68
SLIDE_SPEED = max(18.0, SPRINT * 1.22)
MOMENTUM_CAP = max(22.5, SPRINT * 1.48)
SLIDE_HOP_WINDOW = .22
MANTLE_MIN_HEIGHT = .55
MANTLE_MAX_HEIGHT = 2.75
MANTLE_DURATION = .26
MANTLE_EXIT_SPEED = max(12.0, SPRINT * .92)
_D = 0.7071067811865476
# 8-direction facade probes support both orthogonal and rotated buildings.
SIDES = (
    (1., 0.), (-1., 0.), (0., 1.), (0., -1.),
    (_D, _D), (_D, -_D), (-_D, _D), (-_D, -_D),
)


@dataclass
class Motion:
    mode: str
    velocity: tuple
    age: float = 0.
    wall: tuple | None = None  # points into the facade
    crouch: float = 0.
    chain: int = 0
    mantle_start: tuple | None = None
    mantle_target: tuple | None = None
    mantle_duration: float = MANTLE_DURATION


def _dot(a, b):
    return a[0]*b[0] + a[1]*b[1]


def _scale(a, k):
    return a[0]*k, a[1]*k


def _clamp_speed(v, limit):
    spd = math.hypot(*v)
    return _scale(v, limit / spd) if spd > limit > 0. else v


def _emit_event(actor, kind, *, speed=0., chain=0):
    prev = getattr(actor, "_parkour_event", None)
    seq = int(prev.get("seq", 0)) + 1 if isinstance(prev, dict) else 1
    actor._parkour_event = {
        "seq": seq,
        "kind": kind,
        "speed": round(float(speed), 1),
        "chain": int(chain),
    }


def _touch(game, actor, wall, sweep):
    return vt._wall_ahead(game, actor, wall, sweep, probe=.44)


def _leave_wall(actor, motion):
    actor._parkour_last_wall = motion.wall
    motion.wall, motion.mode, motion.age = None, "jump", 0.


def _ledge_top(game, vec, x, z, radius):
    top = vec.floor_height(x, z)
    macro = getattr(game.collision, "mounted_macro_top", None)
    if callable(macro):
        mtop = macro(x, z, margin=radius)
        if mtop is not None:
            top = float(mtop) if top is None else max(top, float(mtop))
    return top


def _find_mantle_ledge(game, actor, direction, sweep):
    """Find a live solid waist-to-head ledge ahead with verified standing headroom."""
    if not any(direction) or sweep is None:
        return None
    vec = getattr(getattr(game, "collision", None), "vector_buildings", None)
    if vec is None or not hasattr(vec, "floor_height") or not hasattr(vec, "blocked"):
        return None
    length = math.hypot(*direction)
    if length < 1e-4:
        return None
    ux, uz = direction[0] / length, direction[1] / length
    r = float(sweep.radius)
    body_h = max(1.55, float(sweep.head - sweep.feet))
    y = float(actor.base_y)
    ax, az = float(actor.anchor[0]), float(actor.anchor[1])
    for probe in (r + .55, r + 1.15):
        tx, tz = ax + ux * probe, az + uz * probe
        top = _ledge_top(game, vec, tx, tz, r)
        if top is None:
            continue
        rise = top - y
        if not (MANTLE_MIN_HEIGHT <= rise <= MANTLE_MAX_HEIGHT):
            continue
        if not vec.blocked(tx, y + .25, tz, radius=max(.25, r * .85), height=min(.95, rise)):
            continue
        if sweep.vertical_limit(y, top + .12, actor.anchor) < top + .02:
            continue
        if vec.blocked(tx, top + .08, tz, radius=r, height=body_h):
            continue
        return (tx, top, tz)
    return None


def _start_mantle(actor, target, direction, incoming_speed, chain=0):
    ux, uz = direction
    length = math.hypot(ux, uz)
    if length < 1e-4:
        dx, dz = target[0] - float(actor.anchor[0]), target[2] - float(actor.anchor[1])
        length = max(1e-4, math.hypot(dx, dz))
        ux, uz = dx / length, dz / length
    else:
        ux, uz = ux / length, uz / length
    exit_speed = max(MANTLE_EXIT_SPEED, min(MOMENTUM_CAP, incoming_speed))
    next_chain = chain + 1
    actor._parkour = Motion(
        "mantle",
        (ux * exit_speed, uz * exit_speed),
        chain=next_chain,
        mantle_start=(float(actor.anchor[0]), float(actor.base_y), float(actor.anchor[1])),
        mantle_target=target,
        mantle_duration=MANTLE_DURATION,
    )
    actor._jump_vy = 0.
    actor._parkour_airborne = False
    actor._traverse_in_air = False
    actor._traverse_drive = 0.
    _emit_event(actor, "mantle", speed=exit_speed, chain=next_chain)


def _recent_landing_carry(game, actor):
    """Return preserved landing speed & chain if within the Titanfall slide-hop window."""
    landed_at = float(getattr(actor, "_parkour_land_at", -99.0))
    if game.elapsed - landed_at <= SLIDE_HOP_WINDOW:
        vel = getattr(actor, "_parkour_land_vel", (0., 0.))
        chain = int(getattr(actor, "_parkour_land_chain", 0))
        return math.hypot(*vel), chain
    return 0., 0


def request(bridge, actor, action, direction):
    import parkour_momentum
    if parkour_momentum.is_enabled(actor):
        return parkour_momentum.request(bridge, actor, action, direction)
    game = bridge.game
    if vt.immobilized(actor) or actor.preset == "mahoraga":
        return None, "immobilized"
    if game.domain_manager.is_furnace_charging(actor.identifier):
        return None, "committed"
    length = math.hypot(*direction)
    unit = _scale(direction, 1./max(1., length))
    prior = getattr(actor, "_parkour", None)
    if action == "slide":
        walk = bridge._walk_intent
        if (not walk or walk[0] is not actor or not walk[2] or not any(walk[1])
                or getattr(actor, "_shift_mode", "") != "sprint"
                or not vt.is_grounded(game, actor)):
            return None, "need_sprint"
        if game.elapsed < getattr(actor, "_slide_ready", -1.):
            return None, "cooldown"
        land_spd, land_chain = _recent_landing_carry(game, actor)
        prior_spd = math.hypot(*prior.velocity) if prior else 0.
        carry_spd = max(prior_spd, land_spd)
        slide_spd = max(SLIDE_SPEED, min(MOMENTUM_CAP, carry_spd * 1.04))
        next_chain = (prior.chain if prior else land_chain) + 1
        actor._parkour = Motion("slide", _scale(walk[1], slide_spd), chain=next_chain)
        actor._slide_ready = game.elapsed + .95
        _emit_event(actor, "slide", speed=slide_spd, chain=next_chain)
        return "slide", None
    if action != "jump":
        return None, "invalid_traversal"
    sweep = bridge._player_sweep(actor)
    y = actor.base_y
    if sweep.vertical_limit(y, y + .55, actor.anchor) < y + .50:
        return None, "low_ceiling"
    if prior and prior.mode == "mantle":
        return "mantle", None
    if prior and prior.wall:
        if not _touch(game, actor, prior.wall, sweep):
            _leave_wall(actor, prior)
            return None, "no_wall"
        # Titanfall wall-kick: preserve + boost down-wall momentum, add outward kick, zero auto-turn.
        base_spd = math.hypot(*prior.velocity)
        boosted = _scale(prior.velocity, min(MOMENTUM_CAP, base_spd + 1.6) / max(1e-4, base_spd))
        velocity = _clamp_speed(
            tuple(v * .95 - n * WALL_KICK for v, n in zip(boosted, prior.wall)),
            MOMENTUM_CAP * 1.08,
        )
        next_chain = prior.chain + 1
        _leave_wall(actor, prior)
        actor._parkour = Motion("wall_jump", velocity, chain=next_chain)
        actor._jump_vy = 10.4
        actor._wall_kicks = getattr(actor, "_wall_kicks", 0) + 1
        _emit_event(actor, "wall_kick", speed=math.hypot(*velocity), chain=next_chain)
    else:
        grounded = vt.is_grounded(game, actor)
        if not grounded and getattr(actor, "_shift_mode", "") != "climb":
            ledge = _find_mantle_ledge(game, actor, unit, sweep)
            if ledge is not None:
                incoming = math.hypot(*prior.velocity) if prior else SPRINT
                _start_mantle(actor, ledge, unit, incoming, chain=prior.chain if prior else 0)
                return "mantle", None
            return None, "airborne"
        if getattr(actor, "_shift_mode", "") == "climb":
            return None, "airborne"
        slide = prior and prior.mode == "slide"
        land_spd, land_chain = _recent_landing_carry(game, actor)
        base_spd = SPRINT if getattr(actor, "_shift_mode", "") == "sprint" else vt.WALK_SPEED
        if slide:
            vel = _clamp_speed(_scale(prior.velocity, 1.04), MOMENTUM_CAP)
            next_chain = prior.chain + 1
        elif land_spd > base_spd and any(unit):
            vel = _scale(unit, min(MOMENTUM_CAP, land_spd * 0.98))
            next_chain = land_chain + 1
        else:
            vel = _scale(unit, base_spd)
            next_chain = 0
        actor._parkour = Motion("jump", vel, crouch=prior.crouch if slide else 0., chain=next_chain)
        actor._jump_vy = JUMP_SPEED
        _emit_event(actor, "jump", speed=math.hypot(*vel), chain=next_chain)
    actor._parkour_airborne = True
    actor._traverse_in_air = True
    actor._traverse_drive = 0.  # one integration only; never stack legacy glide
    return actor._parkour.mode, None


def advance(bridge, actor, direction, shift, dt):
    """Consume this leased walk tick or yield to ordinary sprint/climb."""
    import parkour_momentum
    if parkour_momentum.is_enabled(actor):
        return parkour_momentum.advance(bridge, actor, direction, shift, dt)
    game = bridge.game
    state = getattr(actor, "_parkour", None)
    # A running step off a ledge can also feed the first wall. Don't capture
    # a knockback, legacy traversal, low-speed drop, or an intentional climb.
    entering = not state
    if entering:
        vy = getattr(actor, "_jump_vy", 0.)
        if (not shift or not -10. < vy < -.5 or getattr(actor, "_traverse_in_air", False)
                or getattr(actor, "_shift_mode", "") not in ("sprint", "air_hold")
                or getattr(actor, "_recoil_timer", 0.) > 0.
                or math.hypot(*(getattr(actor, "knockback_vel", None) or (0., 0.))) >= .4):
            return False
        state = Motion("jump", _scale(direction, SPRINT), age=.055)

    state.age += dt
    if state.mode == "mantle":
        target = state.mantle_target
        start = state.mantle_start
        if target is None or start is None:
            actor._parkour = None
            return False
        sweep = bridge._player_sweep(actor)
        vec = getattr(getattr(game, "collision", None), "vector_buildings", None)
        if vec is None or sweep is None:
            actor._parkour = None
            return False
        # Verify the ledge is still physically intact mid-mantle (live destruction).
        live_top = _ledge_top(game, vec, target[0], target[2], float(sweep.radius))
        if live_top is None or live_top < target[1] - .55:
            actor._parkour = Motion("jump", state.velocity, age=.06, chain=state.chain)
            actor._parkour_airborne = True
            actor._traverse_in_air = True
            return True
        t = min(1., state.age / max(.08, state.mantle_duration))
        lift = 1. - (1. - min(1., t * 1.45)) ** 2
        forward = max(0., (t - .18) / .82) if t < 1. else 1.
        nx = start[0] + (target[0] - start[0]) * forward
        ny = start[1] + (target[1] - start[1]) * lift
        nz = start[2] + (target[2] - start[2]) * forward
        actor.anchor = (nx, nz)
        actor.base_y = ny
        actor._jump_vy = 0.
        if t >= 1.:
            actor.anchor = (target[0], target[2])
            actor.base_y = target[1]
            actor._wall_time = 0.
            actor._wall_kicks = 0
            actor._parkour_last_wall = None
            actor._parkour_land_at = float(game.elapsed)
            actor._parkour_land_vel = state.velocity
            actor._parkour_land_chain = state.chain
            actor._parkour = None
            _emit_event(actor, "land", speed=math.hypot(*state.velocity), chain=state.chain)
        return True

    if state.mode == "slide":
        if (not shift or state.age >= SLIDE_SECONDS or not any(direction)
                or not vt.is_grounded(game, actor)):
            actor._parkour_land_at = float(game.elapsed)
            actor._parkour_land_vel = state.velocity
            actor._parkour_land_chain = state.chain
            actor._parkour = None
            return False
        state.crouch = min(1., state.age/.12, (SLIDE_SECONDS-state.age)/.14)
        factor = (SLIDE_SPEED - SPRINT)*dt/SLIDE_SECONDS
        speed = math.hypot(*state.velocity)
        state.velocity = _scale(state.velocity, max(0., 1. - factor/max(speed, .01)))
        if bridge._move_player(actor, *_scale(state.velocity, dt), slide=True):
            actor._parkour = None
        return True
    if not entering and not getattr(actor, "_traverse_in_air", False):
        actor._parkour_land_at = float(game.elapsed)
        actor._parkour_land_vel = state.velocity
        actor._parkour_land_chain = state.chain
        actor._parkour = None
        _emit_event(actor, "land", speed=math.hypot(*state.velocity), chain=state.chain)
        return False
    state.crouch = max(0., state.crouch - dt/.12)
    down = getattr(actor, "_shift_down_at", None)
    running = shift and down is not None
    if running and not entering:
        actor._shift_mode = "air_hold"
    # Only a genuinely supported landing replenishes the wall budget.
    can_run = (running and any(direction) and getattr(actor, "_wall_time", 0.) < 2.5 * WALL_SECONDS
               and getattr(actor, "_wall_kicks", 0) < MAX_KICKS
               and actor._jump_vy > -10.5 and (state.mode != "wall_jump" or state.age >= .16))
    if state.wall and (not can_run or state.age >= WALL_SECONDS
                       or _dot(direction, state.wall) < -.12
                       or _dot(direction, state.velocity) < .5*WALL_SPEED):
        _leave_wall(actor, state)
    if can_run:
        sweep = bridge._player_sweep(actor)
        if state.wall and not _touch(game, actor, state.wall, sweep):
            _leave_wall(actor, state)
        if not state.wall and state.age >= .055:
            last_wall = getattr(actor, "_parkour_last_wall", None)
            for side in SIDES:
                if (last_wall is not None and _dot(side, last_wall) > .85):
                    continue
                if -.08 <= _dot(direction, side) <= .78 and _touch(game, actor, side, sweep):
                    tangent = (-side[1], side[0])
                    sign = math.copysign(1., _dot(direction, tangent))
                    incoming_tangent = abs(_dot(state.velocity, tangent))
                    run_speed = max(WALL_SPEED, min(MOMENTUM_CAP, incoming_tangent * 1.03))
                    state.velocity = _scale(tangent, sign * run_speed)
                    state.chain += 1
                    state.mode, state.wall, state.age = "wall_run", side, 0.
                    # Classic Titanfall gentle upward wall-attach arc
                    actor._jump_vy = max(float(getattr(actor, "_jump_vy", 0.)), 2.4)
                    _emit_event(actor, "wall_run", speed=run_speed, chain=state.chain)
                    break
    if entering:
        if not state.wall:
            return False
        actor._parkour, actor._shift_mode = state, "air_hold"
        actor._traverse_in_air = actor._parkour_airborne = True
        actor._traverse_drive = 0.
    if state.wall:
        actor._wall_time = getattr(actor, "_wall_time", 0.) + dt
        # Subtle initial lift that levels out cleanly along the facade.
        actor._jump_vy = min(actor._jump_vy, 5.5)
        actor._jump_vy = max(actor._jump_vy, 0. if state.age < .55 else -1.4)
        origin = actor.anchor
        blocked = bridge._move_player(actor, *_scale(state.velocity, dt), slide=True)
        if blocked and math.dist(origin, actor.anchor) < WALL_SPEED * dt * .5:
            _leave_wall(actor, state)
        return True
    # Auto-mantle when airborne, holding sprint/forward directly into a solid ledge near apex/descent.
    if running and any(direction) and -8.5 <= getattr(actor, "_jump_vy", 0.) <= 5.5 and state.age >= .10:
        sweep = bridge._player_sweep(actor)
        ledge = _find_mantle_ledge(game, actor, direction, sweep)
        if ledge is not None:
            _start_mantle(actor, ledge, direction, math.hypot(*state.velocity), chain=state.chain)
            return True
    # The first fraction of a kick is physical departure, not instant WASD reversal.
    if state.mode != "wall_jump" or state.age >= .18:
        target = _scale(direction, SPRINT if running else vt.WALK_SPEED)
        delta = tuple(t-v for t, v in zip(target, state.velocity))
        # Preserve super-sprint momentum along the travel vector while allowing crisp air strafing.
        accel = 4.2 if _dot(state.velocity, direction) > math.hypot(*target) else 24.
        change = _scale(delta, min(1., accel*dt/max(1.e-5, math.hypot(*delta))))
        state.velocity = tuple(v+d for v, d in zip(state.velocity, change))
    bridge._move_player(actor, *_scale(state.velocity, dt), slide=True)
    return True
