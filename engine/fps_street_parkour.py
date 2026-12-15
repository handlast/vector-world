"""Player parkour only. Commands request actions, never energy, velocity or a wall.

Input lease, swept collision and gravity are owned by ArenaBridge and the normal
body update. A wall is a fresh two-height contact, never a decorative skyline.
"""
from dataclasses import dataclass
import math

import vertical_traversal as vt

JUMP_SPEED = 11.4
WALL_SPEED = 16.
WALL_KICK = 13.
WALL_SECONDS = 1.1
MAX_KICKS = 2
SLIDE_SECONDS = .65
SLIDE_SPEED = 17.5
SPRINT = vt.WALK_SPEED * vt.SPRINT_SPEED_MULT
SIDES = ((1., 0.), (-1., 0.), (0., 1.), (0., -1.))


@dataclass
class Motion:
    mode: str
    velocity: tuple
    age: float = 0.
    wall: tuple | None = None  # points into the facade
    crouch: float = 0.


def _dot(a, b):
    return a[0]*b[0] + a[1]*b[1]


def _scale(a, k):
    return a[0]*k, a[1]*k


def _touch(game, actor, wall, sweep):
    return vt._wall_ahead(game, actor, wall, sweep, probe=.42)


def _leave_wall(actor, motion):
    actor._parkour_last_wall = motion.wall
    motion.wall, motion.mode, motion.age = None, "jump", 0.


def request(bridge, actor, action, direction):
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
        actor._parkour = Motion("slide", _scale(walk[1], SLIDE_SPEED))
        actor._slide_ready = game.elapsed + 1.05
        return "slide", None
    if action != "jump":
        return None, "invalid_traversal"
    sweep = bridge._player_sweep(actor)
    y = actor.base_y
    if sweep.vertical_limit(y, y + .55, actor.anchor) < y + .50:
        return None, "low_ceiling"
    if prior and prior.wall:
        if not _touch(game, actor, prior.wall, sweep):
            _leave_wall(actor, prior)
            return None, "no_wall"
        # Preserve down-street momentum, add an outward kick. No dash reset.
        velocity = tuple(v*.86 - n*WALL_KICK for v, n in zip(prior.velocity, prior.wall))
        _leave_wall(actor, prior)
        actor._parkour = Motion("wall_jump", velocity)
        actor._jump_vy = 10.
        actor._wall_kicks = getattr(actor, "_wall_kicks", 0) + 1
    else:
        if not vt.is_grounded(game, actor) or getattr(actor, "_shift_mode", "") == "climb":
            return None, "airborne"
        slide = prior and prior.mode == "slide"
        speed = SPRINT if getattr(actor, "_shift_mode", "") == "sprint" else vt.WALK_SPEED
        actor._parkour = Motion("jump", prior.velocity if slide else _scale(unit, speed),
                                crouch=prior.crouch if slide else 0.)
        actor._jump_vy = JUMP_SPEED
    actor._parkour_airborne = True
    actor._traverse_in_air = True
    actor._traverse_drive = 0.  # one integration only; never stack legacy glide
    return actor._parkour.mode, None


def advance(bridge, actor, direction, shift, dt):
    """Consume this leased walk tick or yield to ordinary sprint/climb."""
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
    if state.mode == "slide":
        if (not shift or state.age >= SLIDE_SECONDS or not any(direction)
                or not vt.is_grounded(game, actor)):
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
        actor._parkour = None
        return False
    state.crouch = max(0., state.crouch - dt/.12)
    down = getattr(actor, "_shift_down_at", None)
    running = shift and down is not None and vt._shift_clock(game)-down >= vt.SHIFT_HOLD_THRESHOLD
    if running and not entering:
        actor._shift_mode = "air_hold"
    # Only a genuinely supported landing replenishes the wall budget.
    can_run = (running and any(direction) and getattr(actor, "_wall_time", 0.) < 2*WALL_SECONDS
               and getattr(actor, "_wall_kicks", 0) < MAX_KICKS
               and actor._jump_vy > -10. and (state.mode != "wall_jump" or state.age >= .18))
    if state.wall and (not can_run or state.age >= WALL_SECONDS
                       or _dot(direction, state.wall) < -.12
                       or _dot(direction, state.velocity) < .5*WALL_SPEED):
        _leave_wall(actor, state)
    if can_run:
        sweep = bridge._player_sweep(actor)
        if state.wall and not _touch(game, actor, state.wall, sweep):
            _leave_wall(actor, state)
        if not state.wall and state.age >= .055:
            for side in SIDES:
                if (side != getattr(actor, "_parkour_last_wall", None)
                        and -.08 <= _dot(direction, side) <= .76 and _touch(game, actor, side, sweep)):
                    tangent = (-side[1], side[0])
                    state.velocity = _scale(tangent, math.copysign(WALL_SPEED, _dot(direction, tangent)))
                    state.mode, state.wall, state.age = "wall_run", side, 0.
                    break
    if entering:
        if not state.wall:
            return False
        actor._parkour, actor._shift_mode = state, "air_hold"
        actor._traverse_in_air = actor._parkour_airborne = True
        actor._traverse_drive = 0.
    if state.wall:
        actor._wall_time = getattr(actor, "_wall_time", 0.) + dt
        # Limit ascent once; bleed height down the wall. Existing gravity,
        # headroom and floor contacts still run after this movement tick.
        actor._jump_vy = min(actor._jump_vy, 6.)
        actor._jump_vy = max(actor._jump_vy, 0.)
        origin = actor.anchor
        blocked = bridge._move_player(actor, *_scale(state.velocity, dt), slide=True)
        if blocked and math.dist(origin, actor.anchor) < WALL_SPEED * dt * .5:
            _leave_wall(actor, state)
        return True
    # The first fraction of a kick is physical departure, not instant WASD reversal.
    if state.mode != "wall_jump" or state.age >= .20:
        target = _scale(direction, SPRINT if running else vt.WALK_SPEED)
        delta = tuple(t-v for t, v in zip(target, state.velocity))
        # Let a slide jump carry speed along the street, but allow steering.
        accel = 6. if _dot(state.velocity, direction) > math.hypot(*target) else 24.
        change = _scale(delta, min(1., accel*dt/max(1.e-5, math.hypot(*delta))))
        state.velocity = tuple(v+d for v, d in zip(state.velocity, change))
    bridge._move_player(actor, *_scale(state.velocity, dt), slide=True)
    return True
