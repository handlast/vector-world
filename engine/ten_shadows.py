"""Shinjuku encounter policy. Domain clocks, health, movement and shell HP stay in the engine.

Four distinct exposures use the existing wheel budget; timings and distances below
are game tuning, not chapter timings. This is not a generic Sukuna immunity buff.
"""
from dataclasses import dataclass, field
import math

import boss_ai
import domain_engine
import mahoraga_adaptation as adaptation
from ten_shadows_registry import ShadowRegistry
import tactical_combat
import world_runtime

GOJO, SUKUNA, MAHO, AGITO = "gojo_satoru", "ryomen_sukuna", "mahoraga", "merged_beast_agito"
PRESSURE_MEMORY = 4.0
PRESSURE_OPPONENTS = {"shinjuku": (GOJO,), "yuta": ("yuta_okkotsu", "rika")}
BLADE_REACH = 4.5
# Finite strike power; changed shell resistance/HP can survive and demand another hit.
ADAPTED_BLADE_POWER = 550.0


@dataclass
class ShadowPlan:
    ledger: ShadowRegistry | None = None
    void_turns: int = 0
    burden: dict = field(default_factory=dict)
    hit_at: float = -math.inf
    black_flash_at: float = -math.inf
    attacker: str = ""
    maho_id: str = ""
    agito_id: str = ""
    reserve: bool = False
    rescued: bool = False
    shell: object = None
    blade_due: float = 0.0


def _plan(owner):
    plan = getattr(owner, "_shadow_plan", None)
    if plan is None:
        owner._shadow_plan = plan = ShadowPlan(ledger=ShadowRegistry.shinjuku(owner.identifier))
    return plan


def _alive(actor):
    return actor is not None and actor.alive and getattr(actor, "roster_visible", True)


def _autonomous(actor):
    return _alive(actor) and not (getattr(actor, "_player_controlled", False)
        or getattr(actor, "frozen", False) or getattr(actor, "time_lock_remaining", 0) > 0
        or getattr(actor, "stagger_remaining", 0) > 0)


def observe_hit(game, attacker, target, skill, damage):
    # Ordinary Ten Shadows earns the same response to actual hostile damage
    # in either encounter. Unlimited Void soul proxy remains Gojo-specific.
    if (damage <= 0 or target.preset != SUKUNA
            or attacker.preset not in PRESSURE_OPPONENTS.get(getattr(game, "duel_preset", ""), ())
            or not boss_ai.are_factions_hostile(attacker.faction, target.faction)):
        return
    p = _plan(target)
    p.hit_at, p.attacker = float(game.elapsed), attacker.identifier
    if skill == "black_flash":
        p.black_flash_at = p.hit_at
    if not p.maho_id and getattr(target, "ai_pending_skill", "") != "domain_amplification":
        family = adaptation.phenomenon_for(skill, boss_ai.SKILL_DAMAGE_PROFILE.get(skill, (0, "impact"))[1])
        # Bearing an ordinary hit prepares, but does not complete, the wheel.
        # This is a confirmed-hit observer: no charge on cast, miss, or immune hit.
        if family != "domain_void":
            p.burden[family] = min(adaptation.MAX_TURNS - 1, p.burden.get(family, 0) + 1)


def _active_void(dm, caster):
    field = dm.active.get(caster.identifier) if dm else None
    return field if field and field.spec.domain_id == "unlimited_void" else None


def _suppressed(dm, field, owner):
    if not field or field.barrier_hp <= 0.0 or not boss_ai.are_factions_hostile(field.faction, owner.faction) or not domain_engine._contains(field, domain_engine._actor_point(owner)):
        return False
    if not math.isclose(field.last_contact_at.get(owner.identifier, -math.inf),
                        dm._sim_time, rel_tol=0.0, abs_tol=1.e-6):
        return False
    # A paid opening contact is historical as soon as counter-coverage is restored.
    return not any(dm._competitors(field, rival) and domain_engine._contains(rival, domain_engine._actor_point(owner))
                   for rival in dm.active.values())


def _actor(game, ident):
    return getattr(getattr(game, "roster", None), "actors", {}).get(ident)


def ten_shadows_status(actor, phase, game=None):
    if actor.preset != SUKUNA:
        return None
    p = getattr(actor, "_shadow_plan", None) or ShadowPlan()
    now = float(getattr(game, "elapsed", 0.))
    maho, agito = _actor(game, p.maho_id), _actor(game, p.agito_id)
    foe = _actor(game, p.attacker)
    pressure = _alive(foe) and 0 <= now - p.hit_at <= PRESSURE_MEMORY
    heavy = pressure and 0 <= now - p.black_flash_at <= PRESSURE_MEMORY
    wounded = actor.hp < .7 * actor.max_hp
    burden_ready = max(p.burden.values(), default=0) >= adaptation.MAX_TURNS - 1
    need_help = pressure and (heavy or wounded and burden_ready)
    # A pincer is only an opportunity if a real, live ally has actually reached its target.
    engaged = _actor(game, getattr(maho, "ai_target_id", "")) if _alive(maho) else None
    pincer = (_alive(engaged) and boss_ai.are_factions_hostile(actor.faction, engaged.faction)
              and boss_ai.cleave_can_reach(game, maho, engaged))
    dm = getattr(game, "domain_manager", None)
    void = next((d for d in getattr(dm, "active", {}).values()
                 if d.spec.domain_id == "unlimited_void" and _suppressed(dm, d, actor)), None)
    emergency = bool(void and p.void_turns >= adaptation.MAX_TURNS and not p.maho_id and not p.rescued)
    burnout = getattr(actor, "domain_burnout", 0) > 0
    def stage(state):
        return {"ready": state == "ready", "state": state}
    m = ("lost" if p.maho_id and (maho is None or not maho.alive)
         else "summoned" if _alive(maho) else "ready" if emergency else "burnout" if burnout
         else "phase_locked" if phase < 2 else "wait_pressure" if not need_help or void else "ready")
    a = ("summoned" if _alive(agito) else "lost" if p.agito_id else "burnout" if burnout
         else "phase_locked" if phase < 2 else "wait_mahoraga" if not _alive(maho)
         else "wait_pressure" if p.shell or void or not (pincer or pressure and (heavy or wounded)) else "ready")
    return {"hp_ratio": actor.hp / max(1., actor.max_hp), "phase": phase, "mahoraga": stage(m),
            "agito": stage(a), "void_turns": p.void_turns, "turns_required": adaptation.MAX_TURNS,
            "emergency": emergency, "reserved": p.reserve,
            "registry": p.ledger.snapshot() if p.ledger else None}


def _spawn_spot(game, owner):
    ax, az = owner.anchor
    coll = getattr(game, "collision", None)
    for dx, dz in ((6, 4), (-6, 4), (6, -4), (-6, -4), (0, 5), (0, -5)):
        x, z = ax + dx, az + dz
        if not coll or not coll.blocked_3d(x, owner.base_y, z):
            return x, z
    return None


def release_shadow(game, owner, kind, target, *, rescue_field=None):
    if (kind not in ("mahoraga", "agito") or owner.preset != SUKUNA
            or not _alive(owner) or not _alive(target) or not boss_ai.are_factions_hostile(owner.faction, target.faction)):
        return None
    state = ten_shadows_status(owner, int(getattr(game, "battle_phase", 2)), game)
    if not state[kind]["ready"]:
        return None
    if rescue_field is not None:
        dm = game.domain_manager
        if (kind != "mahoraga" or not state["emergency"]
                or rescue_field is not _active_void(dm, target) or not _suppressed(dm, rescue_field, owner)):
            return None
    elif state["emergency"] or getattr(owner, "domain_burnout", 0) > 0:
        return None  # immediate release is reserved for a verified, prepared reflex
    pos = _spawn_spot(game, owner)
    if pos is None:
        return None
    p = _plan(owner)
    if p.ledger.eligibility(kind) != "ready":
        return None
    is_maho = kind == "mahoraga"
    if is_maho and p.reserve:
        actor = _actor(game, p.maho_id)
        if actor is None or not actor.alive:
            return None
        boss_ai._move_actor(game, actor, pos[0] - actor.anchor[0], pos[1] - actor.anchor[1], allow_wall_pass=True)
        actor.roster_visible, p.reserve = True, False
        game.roster._sync_visibility()
    else:
        ident = f"{kind}-shadow-{owner.identifier}"
        if ident in game.roster.actors:
            return None
        sp = world_runtime.basic_spawn(MAHO if is_maho else AGITO, anchor=pos, hp=1150 if is_maho else 720,
                                       faction=owner.faction, identifier=ident)
        actor = game.roster._create_dynamic_actor(sp)
        if actor is None:
            return None
        game.roster._apply_spawn_stats(actor, sp)
        game.roster.actors[ident] = actor
        if is_maho:
            p.maho_id = ident
            for family, turns in {**p.burden, "domain_void": p.void_turns}.items():
                for _ in range(turns):
                    actor.register_adaptation(family)
        else:
            p.agito_id = ident
    # Dynamic glyph builders use legacy valley terrain. Seat a new or
    # recalled shadow immediately, before its first public snapshot; borrow
    # the summoner's elevation only as a ceiling for the live support query.
    coll = getattr(game, "collision", None)
    if getattr(coll, "vector_buildings", None) is not None:
        x, z = actor.anchor
        actor.base_y = float(coll.support_height(x, owner.base_y, z))
        actor._jump_vy = 0.0
    # Only commit a receipt once the authoritative world actually produced a live
    # entity; the ledger never invents hitpoints, upgrades, or a second body.
    p.ledger.manifest(kind, actor.identifier)
    if rescue_field is not None:
        p.rescued, p.shell = True, rescue_field
    return actor


def _clear(actor):
    actor.ai_pending_skill, actor.ai_telegraph, actor._committed_ai_target = "", 0., None


def _move_toward(game, actor, point, speed, dt):
    dx, dz = point[0] - actor.anchor[0], point[2] - actor.anchor[1]
    distance = math.hypot(dx, dz)
    if distance > .01:
        scale = min(1., speed * dt / distance)
        boss_ai._move_actor(game, actor, dx * scale, dz * scale)


def _blade_contact(game, dm, maho, p, now, dt, events):
    field = p.shell
    if not _autonomous(maho) or "domain_void" not in maho.adaptation_immune:
        return
    source = boss_ai._actor_pos(maho)
    delta = [x - y for x, y in zip(source, field.center)]
    norm = math.hypot(*delta)
    # At the exact center any radial direction is equivalent.
    direction = [c / norm for c in delta] if norm > .001 else [1., 0., 0.]
    point = tuple(c + d * field.spec.radius for c, d in zip(field.center, direction))
    if math.dist(source, point) > BLADE_REACH:
        _move_toward(game, maho, point, 21., dt)
        return
    if now < p.blade_due:
        return
    vectors = getattr(getattr(game, "collision", None), "vector_buildings", None)
    if vectors is not None:
        steps = max(1, math.ceil(math.dist(source, point) / .5))
        for i in range(1, steps + 1):
            xyz = tuple(a + (b - a) * i / steps for a, b in zip(source, point))
            if vectors.blocked(*xyz, radius=.25, height=.4):
                return
    if dm.apply_shell_damage(field.owner_id, source, point, ADAPTED_BLADE_POWER) <= 0:
        return
    import actor_cues
    actor_cues.release(game, maho, "adapted_shell_strike", point=point)
    maho._strike_timer = .28
    p.blade_due = now + .65
    events.append(f"{maho.identifier}:adapted_shell_strike:{field.owner_id}")
    dm._record("shell_hit", dm._sim_time, maho.identifier, target=field.owner_id, point=point, reason="adapted_blade_contact")
    if field.barrier_hp <= 1.e-6:
        p.ledger.end(p.ledger.active.get("mahoraga"))
        p.shell, p.reserve = None, True
        maho.roster_visible = False
        _clear(maho)
        game.roster._sync_visibility()


def step_ten_shadows(game, dt, events):
    """Called after the real domain/impact step, before ordinary AI; returned actors keep normal physics."""
    held = set()
    if getattr(game, "duel_preset", "") not in PRESSURE_OPPONENTS or dt <= 0:
        return held
    dm = getattr(game, "domain_manager", None)
    if not dm:
        return held
    now = float(game.elapsed)
    roster = list(game.roster.actors.values())
    for owner in (a for a in roster if a.preset == SUKUNA and _alive(a)):
        p = _plan(owner)
        # Mirror confirmed deaths, not visibility changes or missing snapshots.
        for receipt in tuple(p.ledger.active.values()):
            bound = _actor(game, receipt.entity)
            if bound is not None and not bound.alive:
                p.ledger.end(receipt, defeated=True)
        maho = _actor(game, p.maho_id)
        if p.shell is not None:
            if dm.active.get(p.shell.owner_id) is not p.shell or not _alive(maho):
                p.shell = None  # no attack on a replacement/expired barrier
            else:
                held.add(maho.identifier)
                _blade_contact(game, dm, maho, p, now, dt, events)
        if game.duel_preset != "shinjuku":
            continue
        for gojo in (a for a in roster if a.preset == GOJO and _alive(a) and boss_ai.are_factions_hostile(owner.faction, a.faction)):
            void = _active_void(dm, gojo)
            if not void:
                continue
            shrine = dm.active.get(owner.identifier)
            contested = (shrine and shrine.spec.domain_id == "malevolent_shrine" and dm._competitors(void, shrine)
                         and all(domain_engine._contains(f, domain_engine._actor_point(owner)) for f in (void, shrine)))
            if (contested and not p.maho_id and p.void_turns < adaptation.MAX_TURNS
                    and owner.ai_pending_skill != "domain_amplification"
                    and void.adaptation_exposure.take("shadow-proxy:" + owner.identifier, "domain_void")):
                p.void_turns += 1  # separate soul proxy; owner's body never gains immunity
            if not _suppressed(dm, void, owner):
                continue
            if not getattr(owner, "_player_controlled", False):
                if (not p.rescued and not p.maho_id and p.void_turns >= adaptation.MAX_TURNS
                        and not getattr(owner, "frozen", False) and not getattr(owner, "time_lock_remaining", 0) > 0):
                    summon = release_shadow(game, owner, "mahoraga", gojo, rescue_field=void)
                    if summon:
                        _clear(owner)
                        owner.ai_cast_count += 1
                        owner._chant_hud_release = ("summon_mahoraga", owner.ai_cast_count)
                        events.append(f"{owner.identifier}:shadow_rescue:{summon.identifier}")
                        tactical_combat.record_tactical_event(game, "伏黑之魂已承担适应，魔虚罗现身寻壳", kind="shadow_rescue")
                # Allow an already-legal counter-domain. Do not execute ordinary strikes while suppressed.
                if not dm.can_expand(owner) or p.rescued:
                    _clear(owner)
                    held.add(owner.identifier)
            if not _autonomous(gojo) or getattr(gojo, "_tactical_recovery_open", 0) > 0:
                continue
            held.add(gojo.identifier)
            if getattr(gojo, "_void_punish_started", None) is not void:
                # Do not cancel an unrelated committed action, or skip a prior recovery.
                if gojo.ai_telegraph > 0:
                    held.discard(gojo.identifier)
                    continue
                gojo._void_punish_started = void
            gojo.ai_cooldown = max(0., gojo.ai_cooldown - dt)
            if not boss_ai.cleave_can_reach(game, gojo, owner):
                _move_toward(game, gojo, boss_ai._actor_pos(owner), 20., dt)
            elif gojo.ai_cooldown <= 0.:
                damage = boss_ai._apply_damage_to_actor(game, gojo, owner, "melee_strike", boss_ai.resolve_profile(gojo))
                gojo.ai_cast_count += 1
                gojo.ai_target_id = owner.identifier
                gojo.ai_cooldown = .65
                events.append(f"{gojo.identifier}:void_punish:melee_strike:{owner.identifier}:{damage:.0f}")
    return held
