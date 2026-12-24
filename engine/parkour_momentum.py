"""Opt-in continuous parkour momentum state machine (VW-117).

Default-off companion to ``fps_street_parkour`` that preserves every existing
authoritative sweep, floor/support height check, keybind, and skill cooldown
while tightening momentum chaining, directional carry, input buffering,
coyote time, live mantle clearance, skill-displacement interruption, and
fixed-substep frame-rate independence.

Zero UI/WebSocket imports, zero fixed building names, zero copied proprietary
source/assets/tuning tables. All defaults derive from Vector World's own
``fps_street_parkour`` / ``vertical_traversal`` constants.
"""
from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
import math
import os
from typing import Any

import fps_street_parkour as base
import vertical_traversal as vt

# Default OFF per VW-117 contract; enable per-actor via
# ``actor._parkour_momentum_v2 = True`` or env ``VW_PARKOUR_MOMENTUM_V2=1``.
DEFAULT_ENABLED = False
_ENV_FLAG = "VW_PARKOUR_MOMENTUM_V2"


@dataclass(frozen=True)
class MomentumConfig:
    """Bounded, parameterized configuration for VW-117 momentum chaining."""

    jump_buffer_seconds: float = 0.12
    coyote_seconds: float = 0.10
    slide_hop_window: float = base.SLIDE_HOP_WINDOW
    slide_min_carry_cos: float = 0.25
    slide_cancel_min_age: float = 0.06
    slide_cooldown_seconds: float = 0.95
    slide_graze_min_progress: float = 0.35
    slide_brake_accel: float = 36.0
    wall_attach_min_tangent_cos: float = 0.15
    wall_attach_min_normal_cos: float = -0.08
    wall_attach_max_normal_cos: float = 0.78
    wall_max_time_budget: float = 2.5 * base.WALL_SECONDS
    wall_max_kicks: int = base.MAX_KICKS
    wall_kick_cool_seconds: float = 0.16
    wall_min_speed_retention: float = 0.50
    wall_entry_min_age: float = 0.055
    wall_kick_lockout_seconds: float = 0.18
    wall_kick_vy: float = 10.4
    wall_attach_vy_floor: float = 2.4
    wall_hold_vy_cap: float = 5.5
    wall_sustain_seconds: float = 0.55
    wall_sustain_vy_late: float = -1.4
    wall_boost_per_kick: float = 1.6
    wall_carry_gain: float = 1.03
    slide_carry_gain: float = 1.04
    hop_carry_gain: float = 0.98
    air_drag_over_cap: float = 4.2
    air_accel: float = 24.0
    mantle_clearance_step_check: bool = True
    mantle_auto_min_age: float = 0.10
    mantle_destroy_drop_tol: float = 0.55
    knockback_interrupt_speed: float = 0.40
    substep_dt: float = 1.0 / 120.0
    max_frame_dt: float = 0.10
    diagnostic_ring_size: int = 64


DEFAULT_CONFIG = MomentumConfig()


@dataclass(frozen=True)
class TransitionRecord:
    """Compact bounded record describing a parkour transition or rejection."""

    seq: int
    t: float
    event: str
    from_mode: str | None
    to_mode: str | None
    reason: str | None
    speed_in: float
    speed_out: float
    chain: int
    wall: tuple[float, float] | None
    dt: float


def is_enabled(actor: Any) -> bool:
    """Return True only when opted in explicitly on the actor or environment."""
    if actor is not None:
        explicit = getattr(actor, "_parkour_momentum_v2", None)
        if explicit is not None:
            return bool(explicit)
    if DEFAULT_ENABLED:
        return True
    return os.environ.get(_ENV_FLAG, "").strip().lower() in {"1", "true", "yes", "on"}


def get_config(actor: Any) -> MomentumConfig:
    cfg = getattr(actor, "_parkour_momentum_config", None)
    return cfg if isinstance(cfg, MomentumConfig) else DEFAULT_CONFIG


def _record(
    actor: Any,
    elapsed: float,
    event: str,
    from_mode: str | None,
    to_mode: str | None,
    *,
    reason: str | None = None,
    speed_in: float = 0.0,
    speed_out: float = 0.0,
    chain: int = 0,
    wall: tuple[float, float] | None = None,
    dt: float = 0.0,
    cfg: MomentumConfig = DEFAULT_CONFIG,
) -> TransitionRecord:
    ring = getattr(actor, "_parkour_diag", None)
    if not isinstance(ring, deque) or ring.maxlen != cfg.diagnostic_ring_size:
        ring = deque(maxlen=cfg.diagnostic_ring_size)
        actor._parkour_diag = ring
    seq = (ring[-1].seq + 1) if ring else 1
    rec = TransitionRecord(
        seq=seq,
        t=round(float(elapsed), 4),
        event=event,
        from_mode=from_mode,
        to_mode=to_mode,
        reason=reason,
        speed_in=round(float(speed_in), 3),
        speed_out=round(float(speed_out), 3),
        chain=int(chain),
        wall=(round(float(wall[0]), 3), round(float(wall[1]), 3)) if wall is not None else None,
        dt=round(float(dt), 4),
    )
    ring.append(rec)
    return rec


def diagnostics(actor: Any) -> list[dict[str, Any]]:
    """Return bounded transition diagnostics as JSON-safe dictionaries."""
    ring = getattr(actor, "_parkour_diag", None)
    if not isinstance(ring, deque):
        return []
    return [asdict(item) for item in ring]


def clear_diagnostics(actor: Any) -> None:
    ring = getattr(actor, "_parkour_diag", None)
    if isinstance(ring, deque):
        ring.clear()


def _unit(vec: tuple[float, float]) -> tuple[float, float]:
    length = math.hypot(vec[0], vec[1])
    if length < 1e-6:
        return (0.0, 0.0)
    return (vec[0] / length, vec[1] / length)


def _dot(a: tuple[float, float], b: tuple[float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _scale(a: tuple[float, float], k: float) -> tuple[float, float]:
    return (a[0] * k, a[1] * k)


def _clamp_speed(v: tuple[float, float], limit: float) -> tuple[float, float]:
    spd = math.hypot(v[0], v[1])
    return _scale(v, limit / spd) if spd > limit > 0.0 else v


def directional_carry(
    game: Any,
    actor: Any,
    desired_dir: tuple[float, float],
    cfg: MomentumConfig = DEFAULT_CONFIG,
) -> tuple[float, int]:
    """Return carried landing speed projected onto ``desired_dir``.

    Unlike legacy scalar carry, reversing direction after landing does NOT
    grant a free backward momentum boost.
    """
    landed_at = float(getattr(actor, "_parkour_land_at", -99.0))
    if float(game.elapsed) - landed_at > cfg.slide_hop_window:
        return 0.0, 0
    vel = getattr(actor, "_parkour_land_vel", (0.0, 0.0))
    spd = math.hypot(vel[0], vel[1])
    if spd < 1e-4:
        return 0.0, 0
    du = _unit(desired_dir)
    if not any(du):
        return 0.0, 0
    cos_align = _dot((vel[0] / spd, vel[1] / spd), du)
    if cos_align < cfg.slide_min_carry_cos:
        return 0.0, 0
    chain = int(getattr(actor, "_parkour_land_chain", 0))
    return spd * cos_align, chain


def wall_attach_eligible(
    direction: tuple[float, float],
    side: tuple[float, float],
    cfg: MomentumConfig = DEFAULT_CONFIG,
) -> tuple[bool, float]:
    """Check whether approach vector can legitimately attach to ``side``.

    Rejects nearly perpendicular head-on impacts so players never snap
    arbitrarily along a facade tangent.
    """
    du = _unit(direction)
    if not any(du):
        return False, 0.0
    normal_dot = _dot(du, side)
    if not (cfg.wall_attach_min_normal_cos <= normal_dot <= cfg.wall_attach_max_normal_cos):
        return False, 0.0
    tangent = (-side[1], side[0])
    tan_dot = _dot(du, tangent)
    if abs(tan_dot) < cfg.wall_attach_min_tangent_cos:
        return False, 0.0
    return True, math.copysign(1.0, tan_dot)


def should_interrupt_for_skill(
    game: Any,
    actor: Any,
    cfg: MomentumConfig = DEFAULT_CONFIG,
) -> str | None:
    """Return interrupt reason if combat/skill displacement overrides parkour."""
    if vt.immobilized(actor) or getattr(actor, "preset", None) == "mahoraga":
        return "immobilized"
    dm = getattr(game, "domain_manager", None)
    if dm is not None and dm.is_furnace_charging(actor.identifier):
        return "committed"
    if float(getattr(actor, "_recoil_timer", 0.0)) > 0.0:
        return "skill_recoil"
    kb = getattr(actor, "knockback_vel", None) or (0.0, 0.0)
    if math.hypot(kb[0], kb[1]) >= cfg.knockback_interrupt_speed:
        return "skill_knockback"
    return None


def _store_landing(game: Any, actor: Any, velocity: tuple[float, float], chain: int) -> None:
    actor._parkour_land_at = float(game.elapsed)
    actor._parkour_land_vel = velocity
    actor._parkour_land_chain = int(chain)


def cancel_pending_input(actor: Any) -> None:
    # Never let an old key press or chained boost cross cancellation/forced movement.
    if hasattr(actor, "_parkour_jump_buffer_until"):
        actor._parkour_jump_buffer_until = -99.0
        actor._parkour_jump_buffer_dir = None
    if hasattr(actor, "_parkour_land_at"):
        actor._parkour_land_at = -99.0
    if hasattr(actor, "_parkour_grounded_at"):
        actor._parkour_grounded_at = -99.0


def record_authoritative_landing(game: Any, actor: Any, state: base.Motion) -> None:
    speed = math.hypot(*state.velocity)
    _store_landing(game, actor, state.velocity, state.chain)
    _mark_grounded(game, actor)
    base._emit_event(actor, "land", speed=speed, chain=state.chain)
    _record(actor, float(game.elapsed), "exit", state.mode, "land",
            speed_in=speed, speed_out=speed, chain=state.chain, cfg=get_config(actor))


def _bridge_interrupt(bridge: Any, actor: Any, cfg: MomentumConfig) -> str | None:
    # Same authoritative commitment that rejects a new player_traverse command.
    chant = getattr(getattr(bridge, "director", None), "active_chant", None)
    if ((chant is not None and chant.caster_id == actor.identifier) or
            actor.identifier in getattr(bridge, "_manual_cleave", ())):
        return "committed"
    return should_interrupt_for_skill(bridge.game, actor, cfg)


def _clear_wall(actor: Any, state: base.Motion) -> None:
    actor._parkour_last_wall = state.wall
    state.wall = None
    state.mode = "jump"
    state.age = 0.0


def _queue_jump_buffer(game: Any, actor: Any, direction: tuple[float, float], cfg: MomentumConfig) -> None:
    actor._parkour_jump_buffer_until = float(game.elapsed) + cfg.jump_buffer_seconds
    actor._parkour_jump_buffer_dir = _unit(direction)
    _record(
        actor,
        float(game.elapsed),
        "buffer_queued",
        getattr(getattr(actor, "_parkour", None), "mode", None),
        "jump",
        reason="airborne",
        chain=int(getattr(getattr(actor, "_parkour", None), "chain", 0)),
        cfg=cfg,
    )


def _consume_jump_buffer(game: Any, actor: Any) -> tuple[float, float] | None:
    until = float(getattr(actor, "_parkour_jump_buffer_until", -99.0))
    if until < float(game.elapsed):
        return None
    buf_dir = getattr(actor, "_parkour_jump_buffer_dir", None)
    actor._parkour_jump_buffer_until = -99.0
    actor._parkour_jump_buffer_dir = None
    return buf_dir


def _has_coyote(game: Any, actor: Any, cfg: MomentumConfig) -> bool:
    if getattr(actor, "_parkour_airborne", False) or getattr(actor, "_traverse_in_air", False):
        return False
    last_grounded = float(getattr(actor, "_parkour_grounded_at", -99.0))
    return (float(game.elapsed) - last_grounded) <= cfg.coyote_seconds


def _mark_grounded(game: Any, actor: Any) -> None:
    actor._parkour_grounded_at = float(game.elapsed)


def _mantle_step_clear(
    game: Any,
    sweep: Any,
    old_pos: tuple[float, float, float],
    new_pos: tuple[float, float, float],
    cfg: MomentumConfig,
) -> bool:
    """Verify both live vertical headroom and destination body clearance."""
    if not cfg.mantle_clearance_step_check or sweep is None:
        return True
    ox, oy, oz = old_pos
    nx, ny, nz = new_pos
    if ny > oy + 1e-4:
        allowed_y = sweep.vertical_limit(oy, ny, (ox, oz))
        if allowed_y < ny - 0.04:
            return False
    vec = getattr(getattr(game, "collision", None), "vector_buildings", None)
    if vec is not None and hasattr(vec, "blocked"):
        body_h = max(1.55, float(sweep.head - sweep.feet))
        r = float(sweep.radius)
        if vec.blocked(nx, ny + 0.08, nz, radius=r, height=body_h):
            return False
    return True


def _launch_ground_jump(
    bridge: Any,
    actor: Any,
    unit: tuple[float, float],
    prior: base.Motion | None,
    cfg: MomentumConfig,
    *,
    from_buffer: bool = False,
    from_coyote: bool = False,
) -> str:
    game = bridge.game
    is_slide = prior is not None and prior.mode == "slide"
    prev_mode = prior.mode if prior else None
    prev_spd = math.hypot(*prior.velocity) if prior else 0.0
    land_spd, land_chain = directional_carry(game, actor, unit, cfg)
    base_spd = base.SPRINT if getattr(actor, "_shift_mode", "") == "sprint" else vt.WALK_SPEED
    if is_slide:
        # Honor slide-hop direction: full carry if aligned, natural brake if reversed.
        su = _unit(prior.velocity)
        cos_align = _dot(su, unit) if any(unit) else 1.0
        if any(unit) and cos_align < cfg.slide_min_carry_cos:
            vel = _scale(unit, base_spd)
            next_chain = 0
        else:
            vel = _clamp_speed(_scale(prior.velocity, cfg.slide_carry_gain), base.MOMENTUM_CAP)
            next_chain = prior.chain + 1
    elif land_spd > base_spd and any(unit):
        vel = _scale(unit, min(base.MOMENTUM_CAP, land_spd * cfg.hop_carry_gain))
        next_chain = land_chain + 1
    else:
        vel = _scale(unit, base_spd)
        next_chain = 0
    actor._parkour = base.Motion(
        "jump",
        vel,
        crouch=prior.crouch if is_slide else 0.0,
        chain=next_chain,
    )
    actor._jump_vy = base.JUMP_SPEED
    actor._parkour_airborne = True
    actor._traverse_in_air = True
    actor._traverse_drive = 0.0
    actor._parkour_jump_buffer_until = -99.0
    out_spd = math.hypot(*vel)
    reason = "buffered" if from_buffer else ("coyote" if from_coyote else None)
    base._emit_event(actor, "jump", speed=out_spd, chain=next_chain)
    _record(
        actor,
        float(game.elapsed),
        "buffer_consumed" if from_buffer else "enter",
        prev_mode,
        "jump",
        reason=reason,
        speed_in=prev_spd,
        speed_out=out_spd,
        chain=next_chain,
        cfg=cfg,
    )
    return "jump"


def request(bridge: Any, actor: Any, action: str, direction: tuple[float, float]) -> tuple[str | None, str | None]:
    """Opt-in request handler preserving legacy return contract ``(mode, reason)``."""
    game = bridge.game
    cfg = get_config(actor)
    prior = getattr(actor, "_parkour", None)
    prev_mode = prior.mode if prior else None
    prev_spd = math.hypot(*prior.velocity) if prior else 0.0

    interrupt = _bridge_interrupt(bridge, actor, cfg)
    if interrupt is not None:
        cancel_pending_input(actor)
        if prior is not None and interrupt in {"skill_recoil", "skill_knockback", "immobilized", "committed"}:
            actor._parkour = None
        _record(actor, float(game.elapsed), "reject", prev_mode, action, reason=interrupt, speed_in=prev_spd, cfg=cfg)
        return None, "immobilized" if interrupt != "committed" else "committed"

    length = math.hypot(direction[0], direction[1])
    unit = _scale(direction, 1.0 / max(1.0, length))

    if action == "slide":
        walk = bridge._walk_intent
        if (
            not walk
            or walk[0] is not actor
            or not walk[2]
            or not any(walk[1])
            or getattr(actor, "_shift_mode", "") != "sprint"
            or not vt.is_grounded(game, actor)
        ):
            _record(actor, float(game.elapsed), "reject", prev_mode, "slide", reason="need_sprint", speed_in=prev_spd, cfg=cfg)
            return None, "need_sprint"
        if float(game.elapsed) < float(getattr(actor, "_slide_ready", -1.0)):
            _record(actor, float(game.elapsed), "reject", prev_mode, "slide", reason="cooldown", speed_in=prev_spd, cfg=cfg)
            return None, "cooldown"
        land_spd, land_chain = directional_carry(game, actor, walk[1], cfg)
        prior_spd = 0.0
        prior_chain = 0
        if prior is not None:
            pu = _unit(prior.velocity)
            if _dot(pu, _unit(walk[1])) >= cfg.slide_min_carry_cos:
                prior_spd = math.hypot(*prior.velocity)
                prior_chain = prior.chain
        carry_spd = max(prior_spd, land_spd)
        slide_spd = max(base.SLIDE_SPEED, min(base.MOMENTUM_CAP, carry_spd * cfg.slide_carry_gain))
        next_chain = max(prior_chain, land_chain) + 1
        actor._parkour = base.Motion("slide", _scale(_unit(walk[1]), slide_spd), chain=next_chain)
        actor._slide_ready = float(game.elapsed) + cfg.slide_cooldown_seconds
        _mark_grounded(game, actor)
        base._emit_event(actor, "slide", speed=slide_spd, chain=next_chain)
        _record(
            actor,
            float(game.elapsed),
            "enter",
            prev_mode,
            "slide",
            speed_in=prev_spd,
            speed_out=slide_spd,
            chain=next_chain,
            cfg=cfg,
        )
        return "slide", None

    if action != "jump":
        _record(actor, float(game.elapsed), "reject", prev_mode, action, reason="invalid_traversal", speed_in=prev_spd, cfg=cfg)
        return None, "invalid_traversal"

    sweep = bridge._player_sweep(actor)
    y = float(actor.base_y)
    if sweep.vertical_limit(y, y + 0.55, actor.anchor) < y + 0.50:
        _record(actor, float(game.elapsed), "reject", prev_mode, "jump", reason="low_ceiling", speed_in=prev_spd, cfg=cfg)
        return None, "low_ceiling"

    if prior is not None and prior.mode == "mantle":
        return "mantle", None

    if prior is not None and prior.wall is not None:
        if not base._touch(game, actor, prior.wall, sweep):
            old_wall = prior.wall
            _clear_wall(actor, prior)
            _record(actor, float(game.elapsed), "reject", "wall_run", "wall_jump", reason="no_wall", speed_in=prev_spd, wall=old_wall, cfg=cfg)
            return None, "no_wall"
        old_wall = prior.wall
        base_spd = math.hypot(*prior.velocity)
        boosted = _scale(prior.velocity, min(base.MOMENTUM_CAP, base_spd + cfg.wall_boost_per_kick) / max(1e-4, base_spd))
        velocity = _clamp_speed(
            tuple(v * 0.95 - n * base.WALL_KICK for v, n in zip(boosted, old_wall)),
            base.MOMENTUM_CAP * 1.08,
        )
        next_chain = prior.chain + 1
        _clear_wall(actor, prior)
        actor._parkour = base.Motion("wall_jump", velocity, chain=next_chain)
        actor._jump_vy = cfg.wall_kick_vy
        actor._wall_kicks = int(getattr(actor, "_wall_kicks", 0)) + 1
        actor._parkour_airborne = True
        actor._traverse_in_air = True
        actor._traverse_drive = 0.0
        out_spd = math.hypot(*velocity)
        base._emit_event(actor, "wall_kick", speed=out_spd, chain=next_chain)
        _record(
            actor,
            float(game.elapsed),
            "enter",
            "wall_run",
            "wall_jump",
            speed_in=prev_spd,
            speed_out=out_spd,
            chain=next_chain,
            wall=old_wall,
            cfg=cfg,
        )
        return "wall_jump", None

    grounded = vt.is_grounded(game, actor)
    if grounded:
        _mark_grounded(game, actor)
    elif getattr(actor, "_shift_mode", "") != "climb":
        ledge = base._find_mantle_ledge(game, actor, unit, sweep)
        if ledge is not None:
            incoming = math.hypot(*prior.velocity) if prior else base.SPRINT
            base._start_mantle(actor, ledge, unit, incoming, chain=prior.chain if prior else 0)
            _record(
                actor,
                float(game.elapsed),
                "enter",
                prev_mode,
                "mantle",
                speed_in=incoming,
                speed_out=math.hypot(*actor._parkour.velocity),
                chain=actor._parkour.chain,
                cfg=cfg,
            )
            return "mantle", None
        if _has_coyote(game, actor, cfg):
            mode = _launch_ground_jump(bridge, actor, unit, prior, cfg, from_coyote=True)
            return mode, None
        _queue_jump_buffer(game, actor, unit, cfg)
        return None, "airborne"

    if getattr(actor, "_shift_mode", "") == "climb":
        _record(actor, float(game.elapsed), "reject", prev_mode, "jump", reason="airborne", speed_in=prev_spd, cfg=cfg)
        return None, "airborne"

    mode = _launch_ground_jump(bridge, actor, unit, prior, cfg)
    return mode, None


def _advance_substep(
    bridge: Any,
    actor: Any,
    direction: tuple[float, float],
    shift: bool,
    dt: float,
    cfg: MomentumConfig,
) -> bool:
    game = bridge.game
    state = getattr(actor, "_parkour", None)
    grounded_now = vt.is_grounded(game, actor)
    if grounded_now and (state is None or state.mode == "slide"):
        _mark_grounded(game, actor)

    # Buffered/no-motion input must pass the same gate as an explicit press.
    interrupt = _bridge_interrupt(bridge, actor, cfg)
    if interrupt is not None:
        pending = getattr(actor, "_parkour_jump_buffer_until", -99.0) >= float(game.elapsed)
        if state is not None or pending:
            _record(actor, float(game.elapsed), "interrupt", state.mode if state else None, None,
                    reason=interrupt, speed_in=math.hypot(*state.velocity) if state else 0.0,
                    chain=state.chain if state else 0, wall=state.wall if state else None, dt=dt, cfg=cfg)
        actor._parkour = None
        cancel_pending_input(actor)
        return False

    # Auto-consume buffered jump on first grounded tick.
    if grounded_now and state is None:
        buf_dir = _consume_jump_buffer(game, actor)
        if buf_dir is not None:
            use_dir = buf_dir if any(buf_dir) else _unit(direction)
            sweep = bridge._player_sweep(actor)
            y = float(actor.base_y)
            if sweep.vertical_limit(y, y + 0.55, actor.anchor) >= y + 0.50:
                _launch_ground_jump(bridge, actor, use_dir, None, cfg, from_buffer=True)
                state = actor._parkour

    entering = state is None
    if entering:
        vy = float(getattr(actor, "_jump_vy", 0.0))
        if (
            not shift
            or not -10.0 < vy < -0.5
            or getattr(actor, "_traverse_in_air", False)
            or getattr(actor, "_shift_mode", "") not in ("sprint", "air_hold")
            or float(getattr(actor, "_recoil_timer", 0.0)) > 0.0
            or math.hypot(*(getattr(actor, "knockback_vel", None) or (0.0, 0.0))) >= cfg.knockback_interrupt_speed
        ):
            return False
        state = base.Motion("jump", _scale(direction, base.SPRINT), age=cfg.wall_entry_min_age)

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
        live_top = base._ledge_top(game, vec, target[0], target[2], float(sweep.radius))
        if live_top is None or live_top < target[1] - cfg.mantle_destroy_drop_tol:
            actor._parkour = base.Motion("jump", state.velocity, age=0.06, chain=state.chain)
            actor._parkour_airborne = True
            actor._traverse_in_air = True
            _record(
                actor,
                float(game.elapsed),
                "interrupt",
                "mantle",
                "jump",
                reason="ledge_destroyed",
                speed_in=math.hypot(*state.velocity),
                speed_out=math.hypot(*state.velocity),
                chain=state.chain,
                dt=dt,
                cfg=cfg,
            )
            return True
        t = min(1.0, state.age / max(0.08, state.mantle_duration))
        lift = 1.0 - (1.0 - min(1.0, t * 1.45)) ** 2
        forward = max(0.0, (t - 0.18) / 0.82) if t < 1.0 else 1.0
        ox, oy, oz = float(actor.anchor[0]), float(actor.base_y), float(actor.anchor[1])
        nx = start[0] + (target[0] - start[0]) * forward
        ny = start[1] + (target[1] - start[1]) * lift
        nz = start[2] + (target[2] - start[2]) * forward
        if not _mantle_step_clear(game, sweep, (ox, oy, oz), (nx, ny, nz), cfg):
            actor._parkour = base.Motion("jump", _scale(state.velocity, 0.35), age=0.06, chain=state.chain)
            actor._parkour_airborne = True
            actor._traverse_in_air = True
            _record(
                actor,
                float(game.elapsed),
                "interrupt",
                "mantle",
                "jump",
                reason="mantle_blocked",
                speed_in=math.hypot(*state.velocity),
                speed_out=math.hypot(*actor._parkour.velocity),
                chain=state.chain,
                dt=dt,
                cfg=cfg,
            )
            return True
        actor.anchor = (nx, nz)
        actor.base_y = ny
        actor._jump_vy = 0.0
        if t >= 1.0:
            actor.anchor = (target[0], target[2])
            actor.base_y = target[1]
            actor._wall_time = 0.0
            actor._wall_kicks = 0
            actor._parkour_last_wall = None
            _store_landing(game, actor, state.velocity, state.chain)
            _mark_grounded(game, actor)
            actor._parkour = None
            out_spd = math.hypot(*state.velocity)
            base._emit_event(actor, "land", speed=out_spd, chain=state.chain)
            _record(actor, float(game.elapsed), "exit", "mantle", "land", speed_in=out_spd, speed_out=out_spd, chain=state.chain, dt=dt, cfg=cfg)
        return True

    if state.mode == "slide":
        if not shift or state.age >= base.SLIDE_SECONDS or not any(direction) or not grounded_now:
            _store_landing(game, actor, state.velocity, state.chain)
            actor._parkour = None
            reason = "release" if not shift else ("timeout" if state.age >= base.SLIDE_SECONDS else "no_ground_or_dir")
            spd = math.hypot(*state.velocity)
            _record(actor, float(game.elapsed), "exit", "slide", None, reason=reason, speed_in=spd, speed_out=spd, chain=state.chain, dt=dt, cfg=cfg)
            return False
        state.crouch = min(1.0, state.age / 0.12, (base.SLIDE_SECONDS - state.age) / 0.14)
        speed = math.hypot(*state.velocity)
        # Frame-rate-independent natural deceleration toward sprint speed (with braking on reversal).
        du = _unit(direction)
        su = _unit(state.velocity)
        align = _dot(su, du) if any(du) and any(su) else 1.0
        if align < cfg.slide_min_carry_cos:
            decel = cfg.slide_brake_accel * dt
        else:
            decel = (base.SLIDE_SPEED - base.SPRINT) * dt / base.SLIDE_SECONDS
        new_speed = max(0.0, speed - decel)
        if align < cfg.slide_min_carry_cos and new_speed <= base.SPRINT * 0.65:
            _store_landing(game, actor, _scale(su, new_speed), 0)
            actor._parkour = None
            _record(actor, float(game.elapsed), "exit", "slide", None, reason="braked", speed_in=speed, speed_out=new_speed, chain=0, dt=dt, cfg=cfg)
            return False
        state.velocity = _scale(su, new_speed)
        origin = actor.anchor
        intended = math.hypot(state.velocity[0] * dt, state.velocity[1] * dt)
        blocked = bridge._move_player(actor, state.velocity[0] * dt, state.velocity[1] * dt, slide=True)
        if blocked:
            moved_x = float(actor.anchor[0]) - float(origin[0])
            moved_z = float(actor.anchor[1]) - float(origin[1])
            moved = math.hypot(moved_x, moved_z)
            if intended > 1e-5 and (moved / intended) >= cfg.slide_graze_min_progress:
                # Shallow graze: project momentum onto actual slide direction instead of dropping state.
                actual_spd = min(new_speed, moved / max(1e-6, dt))
                state.velocity = _scale(_unit((moved_x, moved_z)), actual_spd)
            else:
                _store_landing(game, actor, (0.0, 0.0), 0)
                actor._parkour = None
                _record(actor, float(game.elapsed), "exit", "slide", None, reason="blocked", speed_in=speed, speed_out=0.0, chain=0, dt=dt, cfg=cfg)
        return True

    if not entering and not getattr(actor, "_traverse_in_air", False):
        record_authoritative_landing(game, actor, state)
        actor._parkour = None
        return False

    state.crouch = max(0.0, state.crouch - dt / 0.12)
    down = getattr(actor, "_shift_down_at", None)
    running = shift and down is not None
    if running and not entering:
        actor._shift_mode = "air_hold"

    can_run = (
        running
        and any(direction)
        and float(getattr(actor, "_wall_time", 0.0)) < cfg.wall_max_time_budget
        and int(getattr(actor, "_wall_kicks", 0)) < cfg.wall_max_kicks
        and float(getattr(actor, "_jump_vy", 0.0)) > -10.5
        and (state.mode != "wall_jump" or state.age >= cfg.wall_kick_cool_seconds)
    )
    if state.wall is not None and (
        not can_run
        or state.age >= base.WALL_SECONDS
        or _dot(direction, state.wall) < -0.12
        or _dot(direction, state.velocity) < cfg.wall_min_speed_retention * base.WALL_SPEED
    ):
        old_wall = state.wall
        _clear_wall(actor, state)
        _record(actor, float(game.elapsed), "exit", "wall_run", "jump", reason="condition_lost", speed_in=math.hypot(*state.velocity), speed_out=math.hypot(*state.velocity), chain=state.chain, wall=old_wall, dt=dt, cfg=cfg)

    if can_run:
        sweep = bridge._player_sweep(actor)
        if state.wall is not None and not base._touch(game, actor, state.wall, sweep):
            old_wall = state.wall
            _clear_wall(actor, state)
            _record(actor, float(game.elapsed), "exit", "wall_run", "jump", reason="wall_lost", speed_in=math.hypot(*state.velocity), speed_out=math.hypot(*state.velocity), chain=state.chain, wall=old_wall, dt=dt, cfg=cfg)
        if state.wall is None and state.age >= cfg.wall_entry_min_age:
            last_wall = getattr(actor, "_parkour_last_wall", None)
            for side in base.SIDES:
                if last_wall is not None and _dot(side, last_wall) > 0.85:
                    continue
                ok, sign = wall_attach_eligible(direction, side, cfg)
                if not ok:
                    continue
                if base._touch(game, actor, side, sweep):
                    tangent = (-side[1], side[0])
                    incoming_tangent = abs(_dot(state.velocity, tangent))
                    run_speed = max(base.WALL_SPEED, min(base.MOMENTUM_CAP, incoming_tangent * cfg.wall_carry_gain))
                    in_spd = math.hypot(*state.velocity)
                    state.velocity = _scale(tangent, sign * run_speed)
                    state.chain += 1
                    state.mode = "wall_run"
                    state.wall = side
                    state.age = 0.0
                    actor._jump_vy = max(float(getattr(actor, "_jump_vy", 0.0)), cfg.wall_attach_vy_floor)
                    base._emit_event(actor, "wall_run", speed=run_speed, chain=state.chain)
                    _record(actor, float(game.elapsed), "enter", "jump", "wall_run", speed_in=in_spd, speed_out=run_speed, chain=state.chain, wall=side, dt=dt, cfg=cfg)
                    break

    if entering:
        if state.wall is None:
            return False
        actor._parkour = state
        actor._shift_mode = "air_hold"
        actor._traverse_in_air = True
        actor._parkour_airborne = True
        actor._traverse_drive = 0.0

    if state.wall is not None:
        actor._wall_time = float(getattr(actor, "_wall_time", 0.0)) + dt
        actor._jump_vy = min(float(getattr(actor, "_jump_vy", 0.0)), cfg.wall_hold_vy_cap)
        actor._jump_vy = max(actor._jump_vy, 0.0 if state.age < cfg.wall_sustain_seconds else cfg.wall_sustain_vy_late)
        origin = actor.anchor
        blocked = bridge._move_player(actor, state.velocity[0] * dt, state.velocity[1] * dt, slide=True)
        if blocked and math.dist(origin, actor.anchor) < base.WALL_SPEED * dt * 0.5:
            old_wall = state.wall
            _clear_wall(actor, state)
            _record(actor, float(game.elapsed), "exit", "wall_run", "jump", reason="wall_blocked", speed_in=math.hypot(*state.velocity), speed_out=math.hypot(*state.velocity), chain=state.chain, wall=old_wall, dt=dt, cfg=cfg)
        return True

    if running and any(direction) and -8.5 <= float(getattr(actor, "_jump_vy", 0.0)) <= 5.5 and state.age >= cfg.mantle_auto_min_age:
        sweep = bridge._player_sweep(actor)
        ledge = base._find_mantle_ledge(game, actor, direction, sweep)
        if ledge is not None:
            in_spd = math.hypot(*state.velocity)
            base._start_mantle(actor, ledge, direction, in_spd, chain=state.chain)
            _record(actor, float(game.elapsed), "enter", state.mode, "mantle", speed_in=in_spd, speed_out=math.hypot(*actor._parkour.velocity), chain=actor._parkour.chain, dt=dt, cfg=cfg)
            return True

    if state.mode != "wall_jump" or state.age >= cfg.wall_kick_lockout_seconds:
        target = _scale(direction, base.SPRINT if running else vt.WALK_SPEED)
        delta = (target[0] - state.velocity[0], target[1] - state.velocity[1])
        accel = cfg.air_drag_over_cap if _dot(state.velocity, direction) > math.hypot(*target) else cfg.air_accel
        change = _scale(delta, min(1.0, accel * dt / max(1e-5, math.hypot(*delta))))
        state.velocity = (state.velocity[0] + change[0], state.velocity[1] + change[1])

    bridge._move_player(actor, state.velocity[0] * dt, state.velocity[1] * dt, slide=True)
    return True


def advance(bridge: Any, actor: Any, direction: tuple[float, float], shift: bool, dt: float) -> bool:
    """Advance opt-in parkour using bounded substeps for frame-rate independence."""
    cfg = get_config(actor)
    total_dt = max(0.0, min(cfg.max_frame_dt, float(dt)))
    if total_dt <= 0.0:
        return bool(getattr(actor, "_parkour", None))
    steps = max(1, math.ceil(total_dt / max(1e-4, cfg.substep_dt)))
    step_dt = total_dt / steps
    consumed = False
    for _ in range(steps):
        if _advance_substep(bridge, actor, direction, shift, step_dt, cfg):
            consumed = True
        elif not consumed:
            return False
        else:
            break
    return consumed
