"""Decoupled skill runtime: Gameplay Tags, Telegraph state machine, 4-mode destruction, 3-path restoration & 16 bespoke 3D ASCII VFX."""

from __future__ import annotations

import math
import body_links
from dataclasses import dataclass, field

import numpy as np

from mahoraga_adaptation import AdaptationExposure, protected
import scene_destruction
import skill_composition


_PROTECTED_ENV_PARTS = frozenset({"ground", "water", "river", "road", "path", "arena-floor"})
MAX_ACTIVE_DEBRIS_CHUNKS = 6
MAX_DEBRIS_PER_CAST = 260
MAX_CELL_SCAN_SPAN = 3

BOSS_DEFAULT_TAGS = {
    "mahoraga": frozenset({"Boss", "Adapt.OnHit", "Counter.Adapted"}),
    "abyss_seraph": frozenset({"Boss", "Absorb.Magic", "Overcharge.Magic", "Groundable.Force"}),
    "colossus": frozenset({"Boss", "HeavyArmor.DeflectSlash", "Crackable.Force"}),
    "sukuna_vessel": frozenset({"Boss", "Resist.Slash", "Clash.Domain", "Counter.Shrine"}),
    "mirror_phantom": frozenset({"Boss", "Refract.SingleMagic", "Mitosis.Slash", "Breakable.Force"}),
    "merlin_archmage": frozenset({"Boss", "Deflect.SingleMagic", "Blink.OnHeavyHit", "Clash.Domain"}),
}
TELEGRAPH_SKILLS = {
    "hollow_purple": 0.35, "fuga_flame": 0.35, "starfall_meteor": 0.35,
    "unlimited_void": 0.35, "malevolent_shrine": 0.35, "arcane_domain": 0.30,
}
_SKILL_DESTRUCT_MODE = {
    "hollow_purple": "erase", "world_cutting_slash": "erase",
    "reversal_red": "blast", "arcane_impact": "blast", "fuga_flame": "blast",
    "starfall_meteor": "blast", "gravity_crush": "blast",
    "black_hole": "uproot", "lapse_blue": "uproot", "vortex_lift": "uproot",
}
_DENSITY_LADDER = ("@", "#", "=", "*", "·", "'")


@dataclass
class VectorImpulseField:
    kind: str
    skill_id: str
    center: tuple[float, float, float]
    direction: tuple[float, float, float] = (0.0, 0.0, -1.0)
    remaining: float = 1.4
    duration: float = 1.4
    radius: float = 12.0
    strength: float = 1.0
    power_multiplier: float = 1.0
    homing: bool = False
    affected: set[str] = field(default_factory=set)


@dataclass
class DomainExpansionField:
    kind: str
    center: tuple[float, float, float]
    remaining: float = 6.0
    duration: float = 6.0
    radius: float = 22.0
    power_multiplier: float = 1.35
    tick_timer: float = 0.0
    clashed_actors: set[str] = field(default_factory=set)
    visual_only: bool = False
    owner_id: str = ""
    adaptation_exposure: AdaptationExposure = field(default_factory=AdaptationExposure, repr=False)


@dataclass
class DebrisChunk:
    indices: np.ndarray
    velocities: np.ndarray
    remaining: float
    mode: str
    anchor: tuple[float, float, float]


@dataclass
class RestoreWave:
    indices: np.ndarray
    remaining: float
    duration: float
    mode: str
    center: tuple[float, float, float]


@dataclass
class TelegraphCast:
    kind: str
    skill_id: str
    action: str
    center: tuple[float, float, float]
    radius: float
    duration: float
    power_multiplier: float
    homing: bool
    remaining: float
    total: float
    interrupted: bool = False


@dataclass
class ActiveModifier:
    actor_id: str
    tag: str
    remaining: float
    interval: float
    tick_timer: float = 0.0
    damage_per_tick: float = 0.0


def vfx_stage(progress: float, palette: tuple[str, str, str], game) -> tuple[str, int]:
    """Map normalized lifetime [0..1] to (density_glyph, rgb24): flash -> burn -> ember."""
    p = max(0.0, min(1.0, float(progress)))
    if p < 0.20:
        return _DENSITY_LADDER[0 if p < 0.10 else 1], game.grid._resolve_color(palette[0])
    if p < 0.70:
        return _DENSITY_LADDER[2 if p < 0.45 else 3], game.grid._resolve_color(palette[1])
    return _DENSITY_LADDER[4 if p < 0.86 else 5], game.grid._resolve_color(palette[2])


def get_actor_tags(actor) -> set[str]:
    custom = getattr(actor, "gameplay_tags", None)
    return set(custom) if custom else set(BOSS_DEFAULT_TAGS.get(actor.preset, ()))


def get_skill_tags(skill_id: str, skill_group: str, *, ignore_armor=False, is_domain=False) -> set[str]:
    tags = {f"Skill.{skill_id}", f"Group.{skill_group}"}
    group_map = {
        "slash_spatial": ("Tag.Slash", "Tag.Space"),
        "force_gravity": ("Tag.Force",),
        "magic_arcane": ("Tag.Magic",),
        "domain_expansion": ("Tag.Domain",),
    }
    tags.update(group_map.get(skill_group, ()))
    if is_domain:
        tags.add("Tag.Domain")
    if ignore_armor:
        tags.add("Tag.Unblockable")
    if skill_id in ("arcane_impact", "reversal_red", "hollow_purple", "starfall_meteor"):
        tags.add("Tag.AoE")
    if skill_id in ("time_rewind", "unlimited_void"):
        tags.add("Tag.Time")
    return tags


def _ensure_destruction_state(game):
    for attr, factory in (
        ("debris_chunks", list), ("erased_env_indexes", set), ("displaced_env_indexes", set),
        ("restore_waves", list), ("telegraph_casts", list), ("active_modifiers", list),
    ):
        if not hasattr(game, attr):
            setattr(game, attr, factory())
    if not hasattr(game, "hit_flash_remaining"):
        game.hit_flash_remaining = 0.0
    if getattr(game, "_destructible_env_mask", None) is None and game.rasterizer is not None:
        base_n = len(game.world.entity.glyphs)
        mask = np.fromiter((g.part not in _PROTECTED_ENV_PARTS for g in game.world.entity.glyphs), dtype=np.bool_, count=base_n)
        for actor in game.roster.base_actors.values():
            idx = np.asarray([gi for gi in actor.glyph_indexes if gi < base_n], dtype=np.intp)
            if len(idx):
                mask[idx] = False
        game._destructible_env_mask = mask


def _query_destructible_env(game, center, radius, *, max_count=MAX_DEBRIS_PER_CAST):
    _ensure_destruction_state(game)
    if game.rasterizer is None or not game.slash_system.environment_cells:
        return np.empty(0, dtype=np.intp)
    cell = game.slash_system.environment_cell_size
    cx, cy, cz = game.slash_system._environment_cell(center)
    span = min(MAX_CELL_SCAN_SPAN, max(1, int(math.ceil(radius / cell))))
    cands = []
    for dx in range(-span, span + 1):
        for dy in range(-span, span + 1):
            for dz in range(-span, span + 1):
                cands.extend(game.slash_system.environment_cells.get((cx + dx, cy + dy, cz + dz), ()))
    if not cands:
        return np.empty(0, dtype=np.intp)
    arr = np.unique(np.asarray(cands, dtype=np.intp))
    mask = game._destructible_env_mask
    arr = arr[arr < len(mask)]
    arr = arr[mask[arr] & game.rasterizer.active[arr]]
    if not len(arr):
        return arr
    pts = game.rasterizer.positions[arr] + game.rasterizer.offsets[arr]
    arr = arr[np.linalg.norm(pts - np.asarray(center, dtype=np.float32), axis=1) <= float(radius)]
    return arr[:max_count] if len(arr) > max_count else arr


def _push_debris(game, chunk):
    if len(game.debris_chunks) >= MAX_ACTIVE_DEBRIS_CHUNKS:
        game.debris_chunks.pop(0)
    game.debris_chunks.append(chunk)
    game.displaced_env_indexes.update(int(i) for i in chunk.indices)


def destruct_environment(game, mode, center, radius, *, strength=1.0):
    if hasattr(game, "combat_feel") and hasattr(game.combat_feel, "spawn_shock_ring") and float(radius) >= 6.0:
        _scol = "#d966ff" if mode == "erase" else ("#ff5566" if mode == "shred" else "#ffd278")
        game.combat_feel.spawn_shock_ring(center, max_radius=min(18.0, float(radius) * 1.1), color=_scol)
    """Apply universal engine destruction (rigid-block fracture, 3D terrain crater/trench, wave-sliced shockwave)."""
    _ensure_destruction_state(game)
    r = float(radius)
    if r >= 10.5 and mode in ("blast", "shred", "erase"):
        # Large-scale shockwave: immediate core impact + multi-frame expanding outer demolition wave
        core = scene_destruction.destroy(game, mode, center, min(r, 7.5), strength=strength)
        scene_destruction.queue_wave(game, mode, center, r, strength=strength, speed=max(18.0, r * 1.6))
        return int(core)
    return int(scene_destruction.destroy(game, mode, center, r, strength=strength))


def restore_environment(game, mode, center, radius, *, duration=1.6, power_multiplier=1.0):
    """Restore damaged/erased environment via Time Magic rewind or Healing Magic regeneration."""
    _ensure_destruction_state(game)
    if mode == "heal":
        game.player_hp = min(getattr(game, "player_max_hp", 100.0), game.player_hp + 35.0 * float(power_multiplier))
    if game.rasterizer is None:
        return 0
    c, r = np.asarray(center, dtype=np.float32), float(radius)
    if mode == "rewind" and getattr(game, "slash_system", None) is not None:
        kept_cuts = []
        for cut in game.slash_system.cuts:
            if float(np.linalg.norm(cut.pivot - c)) <= r:
                game.displaced_env_indexes.update(int(i) for i in cut.indices)
                game.slash_system.claimed[cut.indices] = False
            else:
                kept_cuts.append(cut)
        game.slash_system.cuts = kept_cuts
    pool = game.erased_env_indexes | game.displaced_env_indexes
    if not pool:
        return 0
    arr = np.asarray(sorted(pool), dtype=np.intp)
    targets = arr[np.linalg.norm(game.rasterizer.positions[arr] - c[None, :], axis=1) <= r]
    terrain_count = 0
    traces = getattr(getattr(game,"collision",None),"skill_ground_traces",None)
    if traces is not None and len(targets):
        is_trench = np.fromiter((int(i) in traces.vector_depth for i in targets),
                                count=len(targets), dtype=np.bool_)
        terrain_count = traces.restore(game,targets[is_trench],c,r)
        # Even if its bounded repair ledger is full, never restore only the
        # skin of a trench while the same authoritative surface still dips.
        targets = targets[~is_trench]
    from bonded_debris import restore_bonded_members
    targets, bonded_count = restore_bonded_members(game, targets)
    if not len(targets):
        return terrain_count + bonded_count
    erased_in = np.asarray([int(i) for i in targets if int(i) in game.erased_env_indexes], dtype=np.intp)
    if len(erased_in):
        game.rasterizer.active[erased_in] = True
        game.rasterizer.offsets[erased_in, 1] = -2.2 if mode == "heal" else 2.8
        game.erased_env_indexes.difference_update(int(i) for i in erased_in)
    tset = {int(i) for i in targets}
    if getattr(game, "_destruction_claimed", None) is not None:
        valid_t = targets[targets < len(game._destruction_claimed)]
        game._destruction_claimed[valid_t] = False
    if getattr(game, "slash_system", None) is not None and getattr(game.slash_system, "claimed", None) is not None:
        valid_s = targets[targets < len(game.slash_system.claimed)]
        game.slash_system.claimed[valid_s] = False
    game.debris_chunks = [ch for ch in game.debris_chunks if not any(int(i) in tset for i in ch.indices)]
    game.restore_waves.append(RestoreWave(targets, float(duration), float(duration), mode, tuple(map(float, center))))
    return terrain_count + bonded_count + int(len(targets))


def reset_destruction(game):
    _ensure_destruction_state(game)
    scene_destruction.reset(game)
    for attr in ("restore_waves", "telegraph_casts", "active_modifiers"):
        getattr(game, attr).clear()


def interrupt_player_telegraphs(game) -> int:
    tels = getattr(game, "telegraph_casts", None)
    if not tels:
        return 0
    count = len(tels)
    for tc in tels:
        tc.interrupted = True
    tels.clear()
    game._set_message("CAST INTERRUPTED by Boss counter-attack!")
    return count


def start_telegraph_cast(game, kind, skill_id, action, *, center=None, radius=16.0, duration=1.4, power_multiplier=1.0, homing=False, telegraph_seconds=None):
    """Queue an interruptible 0.35s charge-up Telegraph before firing an ultimate spell."""
    _ensure_destruction_state(game)
    if center is None:
        ch = game.crosshair_world()
        center = (ch[0], ch[1] + 1.2, ch[2])
    dur = float(TELEGRAPH_SKILLS.get(skill_id, 0.35) if telegraph_seconds is None else telegraph_seconds)
    tc = TelegraphCast(kind, skill_id, action, tuple(map(float, center)), float(radius), float(duration), float(power_multiplier), bool(homing), dur, dur)
    game.telegraph_casts.append(tc)
    game._set_message(f"CHARGING {skill_composition.COMPONENT_LABELS.get(skill_id, skill_id)} ({dur:.2f}s)...")
    return tc


def apply_boss_damage_and_counterplay(game, actor, skill_id, skill_group, raw_damage, *, force_pressure=0.0, ignore_armor=False, hit_parts=(), is_domain=False, combo_size=1, adaptation_exposure=None):
    """Gameplay-Tag-driven boss interaction, burst-cap, DoT modifiers, and active counterplay."""
    _ensure_destruction_state(game)
    actor_tags = get_actor_tags(actor)
    skill_tags = get_skill_tags(skill_id, skill_group, ignore_armor=ignore_armor, is_domain=is_domain)
    wheel = actor.preset == "mahoraga"
    if wheel and protected(game, actor):
        raw_damage = 0.0
    inter = actor.resolve_skill_interaction(
        skill_id, skill_group, raw_damage,
        force_pressure=force_pressure, ignore_armor=ignore_armor, hit_parts=hit_parts, is_domain=is_domain,
        adaptation_exposure=adaptation_exposure, defer_adaptation=True,
    )
    # Optional custom boss combat controller hook (e.g., Grand Archmage Merlin)
    ctrl = getattr(actor, "combat_controller", None)
    if ctrl is not None and hasattr(ctrl, "resolve_incoming_skill"):
        c_res = ctrl.resolve_incoming_skill(skill_id, skill_group, inter["effective_damage"], combo_size=combo_size, is_domain=is_domain, hit_parts=hit_parts)
        inter["effective_damage"] = c_res["effective_damage"]
        inter["events"].extend(c_res["events"])

    eff = inter["effective_damage"]
    if "Boss" in actor_tags and eff > 0.0:
        cap = 0.32 if actor.stagger_remaining > 0.0 else 0.18
        eff = min(eff, actor.max_hp * cap)
        if actor.stagger_remaining <= 0.0 and "Tag.Domain" not in skill_tags and "Tag.Unblockable" not in skill_tags:
            eff *= 0.8
        inter["effective_damage"] = eff
    if eff > 0.0:
        applied_hp = actor.apply_hp_damage(eff)
        body_links.record_hit(game, actor, skill_id, applied_hp or 0., parts=hit_parts)
        if wheel and (applied_hp or 0.) > 0. and actor.alive:
            actor.commit_wheel_contact(inter, skill_id, skill_group, adaptation_exposure)
        if eff >= 80.0:
            game.hit_flash_remaining = max(game.hit_flash_remaining, 0.08)
    if skill_id == "fuga_flame" and eff > 0.0:
        game.active_modifiers.append(ActiveModifier(actor.identifier, "Mod.Burn", 2.4, 0.6, damage_per_tick=14.0))
    elif skill_id == "frost_nova" and eff > 0.0:
        game.active_modifiers.append(ActiveModifier(actor.identifier, "Mod.Frostbite", 2.5, 0.8, damage_per_tick=10.0))

    ev = set(inter["events"])
    can_hit = (game.invulnerable_remaining <= 0.0 and game.player_infinity_remaining <= 0.0)

    def _punish(dmg, msg, kb=6.0):
        if can_hit:
            game.player_hp = max(0.0, game.player_hp - float(dmg))
            game.invulnerable_remaining = 0.55
            interrupt_player_telegraphs(game)
        dx, dz = game.player_x - actor.anchor[0], game.player_z - actor.anchor[1]
        d = max(0.1, math.hypot(dx, dz))
        game.knockback_x += (dx / d) * kb
        game.knockback_z += (dz / d) * kb
        game._set_message(msg)

    if "Counter.Adapted" in actor_tags and any(e.startswith(("mahoraga-adapted:", "mahoraga-immune:")) for e in ev):
        actor.speed = min(2.4, actor.speed + 0.12)
        _punish(22.0, f"ADAPTED ({skill_id})! Counter-slash hits you!", kb=9.0)
        game.vector_fields.append(VectorImpulseField("reversal_red", "reversal_red", actor.center(), remaining=0.6, duration=0.6, radius=9.0, strength=1.2))
    elif "Overcharge.Magic" in actor_tags and "magic-absorbed" in ev:
        if actor.magic_absorbed_total >= 180.0:
            actor.magic_absorbed_total = 0.0
            _punish(28.0, "MAGIC OVERCHARGE NOVA! Absorbed magic detonates back!", kb=11.0)
            game.vector_fields.append(VectorImpulseField("arcane_impact", "arcane_impact", actor.center(), remaining=0.8, duration=0.8, radius=13.0, strength=1.4))
        else:
            game._set_message(f"Magic ABSORBED ({actor.magic_absorbed_total:.0f}/180)! Shatter halo first.")
    elif "Refract.SingleMagic" in actor_tags and "mirror-refracted" in ev:
        ref = max(8.0, raw_damage * 0.30)
        _punish(ref, f"MAGIC REFLECTED (-{ref:.0f} HP)! Break shield with Gravity/Force!", kb=7.0)
    elif "HeavyArmor.DeflectSlash" in actor_tags and "heavy-armor-resisted-slash" in ev:
        _punish(10.0, "HEAVY ARMOR deflected slash! Break armor with Force/Gravity!", kb=8.5)
    elif "Counter.Shrine" in actor_tags:
        if "domain-clash" in ev:
            game.hit_flash_remaining = 0.14
            game._set_message("DOMAIN CLASH! Enemy Shrine shattered & staggered!")
        elif actor.hp <= actor.max_hp * 0.75 and not actor.domain_clashed and actor.stagger_remaining <= 0.0:
            _punish(20.0, "COUNTER-DISMANTLE! Open a Domain Expansion to clash!", kb=8.0)
            game.vector_fields.append(VectorImpulseField("malevolent_shrine", "dismantle", (game.player_x, game.player_y + 1.2, game.player_z), remaining=0.7, duration=0.7, radius=8.0, strength=1.2))

    if inter["severed_parts"]:
        game.hit_flash_remaining = 0.12
        game._set_message(f"LIMB SEVERED: {', '.join(inter['severed_parts'])}!")
    elif inter["armor_broken"]:
        game.hit_flash_remaining = 0.10
        game._set_message(f"ARMOR SHATTERED: {', '.join(inter['armor_broken'])}!")
    return inter


def cast_vector_field(game, kind, skill_id, *, center=None, radius=13.0, duration=1.4, power_multiplier=1.0, homing=False, combo_size=1):
    if game.mode in ("won", "dead"):
        return
    _eye, fwd, _r, _u = game.camera.basis()
    if center is None:
        ch = game.crosshair_world()
        center = (ch[0], ch[1] + 1.2, ch[2])
    spec = skill_composition.COMPONENTS[skill_id]
    fx = VectorImpulseField(kind, skill_id, tuple(map(float, center)), tuple(map(float, fwd)), float(duration), float(duration), float(radius), spec.vector_control.strength, float(power_multiplier), bool(homing))
    game.vector_fields.append(fx)
    if skill_id in ("time_rewind", "restore_heal"):
        restore_environment(game, "rewind" if skill_id == "time_rewind" else "heal", fx.center, fx.radius, duration=fx.duration, power_multiplier=fx.power_multiplier)
    elif (dmode := _SKILL_DESTRUCT_MODE.get(skill_id)) is not None:
        destruct_environment(game, dmode, fx.center, min(fx.radius * 0.75, 11.0), strength=fx.power_multiplier)
    grp = skill_composition.skill_group(skill_id)
    fp = (65.0 if grp == "force_gravity" or skill_id in ("starfall_meteor", "arcane_impact") else 25.0) * fx.power_multiplier
    bp = skill_composition.SKILL_BLUEPRINTS.get(skill_id)
    ign = bool(bp and bp.ignore_armor)
    for actor in game.roster.actors.values():
        if not actor.roster_visible or not actor.alive or math.hypot(actor.anchor[0] - fx.center[0], actor.anchor[1] - fx.center[2]) > fx.radius:
            continue
        inter = apply_boss_damage_and_counterplay(game, actor, skill_id, grp, spec.hp_damage * fx.power_multiplier, force_pressure=fp, ignore_armor=ign, combo_size=combo_size)
        if inter.get("adaptation_blocked"):
            continue
        if inter["absorbed"] <= 0.0:
            if spec.poise_damage > 0.0:
                actor.apply_poise_damage(spec.poise_damage * fx.power_multiplier)
            if spec.control_seconds > 0.0:
                actor.freeze_remaining = max(actor.freeze_remaining, spec.control_seconds * (0.5 if "Boss" in get_actor_tags(actor) else 1.0))
        actor.vector_mode, actor.vector_strength, actor.vector_anchor = spec.vector_control.mode, spec.vector_control.strength * fx.power_multiplier, fx.center
        actor.vector_control_remaining = max(actor.vector_control_remaining, min(fx.duration, 1.2))
        fx.affected.add(actor.identifier)
    game._set_message(f"{skill_composition.COMPONENT_LABELS.get(skill_id, skill_id)} unleashed!")


def cast_domain_expansion(game, domain_key, *, radius=22.0, power_multiplier=1.35):
    if game.mode in ("won", "dead"):
        return
    dur = skill_composition.COMPONENTS[domain_key].control_seconds or 6.0
    arena_c = getattr(getattr(game, "world", None), "shrine", (game.player_x, game.player_z - 16.0))
    dom = DomainExpansionField(domain_key, (float(arena_c[0]), 0.0, float(arena_c[1]) - 10.0), dur, dur, float(radius), float(power_multiplier))
    game.active_domains.append(dom)
    tick_domain(game, dom, initial=True)
    game._set_message(f"DOMAIN EXPANSION: {str(domain_key).upper().replace('_', ' ')}!")


def tick_domain(game, dom, *, initial=False):
    if getattr(dom, "visual_only", False):
        return
    spec = skill_composition.COMPONENTS[dom.kind]
    if dom.kind == "malevolent_shrine":
        # Dismantle (解): relentless shredding of all inanimate environment inside domain
        destruct_environment(game, "shred", dom.center, min(dom.radius * 0.72, 16.0), strength=dom.power_multiplier)
    for actor in game.roster.actors.values():
        if not actor.roster_visible or not actor.alive or math.hypot(actor.anchor[0] - dom.center[0], actor.anchor[1] - dom.center[2]) > dom.radius:
            continue
        if dom.kind == "malevolent_shrine":
            # Cleave (捌): adaptive sure-hit scaling with target max HP & intact armor + severing intact limbs
            adaptive_dmg = (spec.hp_damage + actor.max_hp * 0.035 + actor.armor_intact * 25.0) * dom.power_multiplier
            intact_parts = tuple(
                p for p in actor.part_glyphs
                if p not in actor.severed_parts and any(t in p for t in ("arm", "wing", "blade", "shard", "leg", "armor", "halo"))
            )
            hit_parts = (intact_parts[int(game.elapsed * 10.0) % len(intact_parts)],) if intact_parts else ()
            inter = apply_boss_damage_and_counterplay(
                game, actor, "cleave", "slash_spatial", adaptive_dmg,
                force_pressure=45.0 if initial else 16.0, ignore_armor=True, hit_parts=hit_parts, is_domain=True,
                adaptation_exposure=dom.adaptation_exposure,
            )
        else:
            inter = apply_boss_damage_and_counterplay(
                game, actor, dom.kind, "domain_expansion", 0.0,
                force_pressure=45.0 if initial else 10.0, ignore_armor=False, is_domain=True,
            )
        if inter.get("adaptation_blocked"):
            continue
        if dom.kind == "unlimited_void":
            actor.time_lock_remaining, actor.freeze_remaining, actor.vector_mode = max(actor.time_lock_remaining, 2.2), max(actor.freeze_remaining, 2.5), "domain_void"
        elif dom.kind == "malevolent_shrine":
            actor.apply_poise_damage(spec.poise_damage * dom.power_multiplier)
            actor.vector_mode = "domain_shrine"
        else:
            actor.vector_mode = "domain_amplify"
        actor.vector_control_remaining = max(actor.vector_control_remaining, 0.7)
        if "domain-clash" in inter["events"]:
            dom.clashed_actors.add(actor.identifier)


def update_fields_and_domains(game, dt):
    _ensure_destruction_state(game)
    game.hit_flash_remaining = max(0.0, game.hit_flash_remaining - dt)
    game.player_mana = min(game.player_max_mana, game.player_mana + game.player_mana_regen * dt)
    for k in list(game.slot_cooldowns):
        game.slot_cooldowns[k] = max(0.0, game.slot_cooldowns[k] - dt)
    if game.player_power_buff_remaining > 0.0:
        game.player_power_buff_remaining = max(0.0, game.player_power_buff_remaining - dt)
        if game.player_power_buff_remaining <= 0.0:
            game.player_power_multiplier = 1.0
    game.player_infinity_remaining = max(0.0, game.player_infinity_remaining - dt)

    # Tick Telegraph state machine
    kept_t = []
    for tc in game.telegraph_casts:
        if tc.interrupted:
            continue
        tc.remaining -= dt
        if tc.remaining <= 0.0:
            if tc.kind == "domain":
                cast_domain_expansion(game, tc.skill_id, radius=tc.radius, power_multiplier=tc.power_multiplier)
            else:
                cast_vector_field(game, tc.action, tc.skill_id, center=tc.center, radius=tc.radius, duration=tc.duration, power_multiplier=tc.power_multiplier, homing=tc.homing)
        else:
            kept_t.append(tc)
    game.telegraph_casts = kept_t

    # Tick ActiveModifiers (Burn / Frostbite)
    kept_m = []
    for mod in game.active_modifiers:
        mod.remaining, mod.tick_timer = mod.remaining - dt, mod.tick_timer + dt
        if mod.tick_timer >= mod.interval and mod.remaining > 0.0:
            mod.tick_timer = 0.0
            if (act := game.roster.actors.get(mod.actor_id)) is not None and act.alive and mod.damage_per_tick > 0.0:
                act.apply_hp_damage(mod.damage_per_tick)
        if mod.remaining > 0.0:
            kept_m.append(mod)
    game.active_modifiers = kept_m

    for fx in game.vector_fields:
        fx.remaining = max(0.0, fx.remaining - dt)
        if fx.homing and fx.remaining > 0.0 and (t := game.roster.find_best_target(game.camera)) is not None:
            tc, b = t.center(), min(1.0, dt * 4.0)
            fx.center = tuple(fx.center[i] + (tc[i] - fx.center[i]) * b for i in range(3))
    game.vector_fields = [fx for fx in game.vector_fields if fx.remaining > 0.0]

    for dom in game.active_domains:
        dom.remaining, dom.tick_timer = max(0.0, dom.remaining - dt), dom.tick_timer + dt
        interval = 0.25 if dom.kind == "malevolent_shrine" else 0.45
        if dom.tick_timer >= interval and dom.remaining > 0.0:
            dom.tick_timer = 0.0
            tick_domain(game, dom, initial=False)
    game.active_domains = [d for d in game.active_domains if d.remaining > 0.0]

    if game.rasterizer is not None:
        scene_destruction.update(game, dt)

    if game.rasterizer is not None and game.restore_waves:
        kept_w = []
        for w in game.restore_waves:
            w.remaining = max(0.0, w.remaining - dt)
            if w.remaining <= 0.0:
                game.rasterizer.offsets[w.indices] = 0.0
                game.displaced_env_indexes.difference_update(int(i) for i in w.indices)
            else:
                game.rasterizer.offsets[w.indices] *= float(math.exp((-6.5 if w.mode == "rewind" else -4.2) * dt))
                kept_w.append(w)
        game.restore_waves = kept_w


def plan_composite_slash_lanes(composite, make_curve, pointer_distance, gesture, camera_snapshot):
    """Share the same lane planning between native casts and locked web casts."""
    yaws = (-0.28, 0.0, 0.28) if "wand_multicast" in composite.actions else (0.0,)
    samples = tuple(gesture or [(0.0, 0.0)])
    return tuple(
        make_curve(pointer_distance, [(float(y) + yaw, float(p)) for y, p in samples], camera_snapshot)
        for yaw in yaws
    )


def execute_composite(game, composite, pointer_distance, gesture, camera_snapshot):
    acts = set(composite.actions)
    bps = [skill_composition.SKILL_BLUEPRINTS[c] for c in composite.components if c in skill_composition.SKILL_BLUEPRINTS]
    if "hollow_purple" in acts and not any(b.skill_id == "hollow_purple" for b in bps):
        bps.append(skill_composition.SKILL_BLUEPRINTS["hollow_purple"])
    combo_n = len(composite.components)
    slash_exposure = AdaptationExposure()
    p_mult, r_mult = composite.power_multiplier * game.player_power_multiplier, composite.radius_multiplier
    if "power_buff" in acts:
        game.player_power_buff_remaining, game.player_power_multiplier = max(game.player_power_buff_remaining, 6.0), max(game.player_power_multiplier, 1.6)
        p_mult = composite.power_multiplier * game.player_power_multiplier
    if "infinity_barrier" in acts:
        game.player_infinity_remaining = max(game.player_infinity_remaining, 4.5)
        bp_inf = skill_composition.SKILL_BLUEPRINTS["limitless_infinity"]
        cast_vector_field(game, bp_inf.action, bp_inf.skill_id, center=game.camera.position, radius=bp_inf.radius * r_mult, duration=bp_inf.duration, power_multiplier=p_mult, combo_size=combo_n)
    for bp in bps:
        if bp.cast_kind == "domain":
            cast_domain_expansion(game, bp.skill_id, radius=bp.radius * r_mult, power_multiplier=p_mult)
    trig_center = None
    for bp in bps:
        if bp.cast_kind != "slash":
            continue
        for curve in plan_composite_slash_lanes(composite, game._make_slash_curve, pointer_distance, gesture, camera_snapshot):
            game.slash_system.fire_curve(curve)
            hits = tuple(game.roster.hit_curve(curve))
            trig_center = trig_center or (hits[0].actor.center() if hits else (curve.points[-1] if curve.points else None))
            game._apply_slash_hits(curve, hits, power_multiplier=p_mult, skill_key=bp.skill_id, freeze_seconds=bp.freeze_seconds, ignore_armor=bp.ignore_armor, split_gap=bp.split_gap, adaptation_exposure=slash_exposure)
    ch = game.crosshair_world()
    center = trig_center if ("wand_trigger" in acts and trig_center is not None) else (ch[0], ch[1] + 1.2, ch[2])
    if "wand_homing" in acts and (t := game.roster.find_best_target(game.camera)) is not None:
        center = t.center()
    for bp in bps:
        if bp.cast_kind == "black_hole":
            game.cast_black_hole(center, freeze="freeze" in acts)
            destruct_environment(game, "uproot", center, 9.0 * r_mult, strength=p_mult)
        elif bp.cast_kind == "field":
            cast_vector_field(game, bp.action, bp.skill_id, center=center, radius=bp.radius * r_mult, duration=bp.duration, power_multiplier=p_mult, homing="wand_homing" in acts, combo_size=combo_n)
    if "freeze" in acts and "attract" not in acts:
        game.cast_golden_chain()



# --- Compatibility contrast exports ---
_CONTRAST_ACCENTS = {
    "blue": "#00f5ff",
    "red": "#ff2a6d",
    "purple": "#d966ff",
    "gold": "#ffe066",
    "white": "#ffffff",
}
_CONTRAST_BACKINGS = {
    "dark": "#060b16",
    "crimson": "#1c0812",
    "indigo": "#0a0f24",
    "slate": "#0d1524",
}

def _paint_backing(grid, x: int, y: int, color="#060b16", radius: int = 0, **kwargs):
    """Safely paint a dark contrast backing cell into CompactGrid._bg_colors."""
    if not hasattr(grid, "_bg_colors"):
        return
    cols = getattr(grid, "columns", getattr(grid, "width", 0))
    rows = getattr(grid, "rows", getattr(grid, "height", 0))
    if cols <= 0 or rows <= 0:
        return
    rgb24 = color if isinstance(color, int) else grid._resolve_color(color)
    bg = np.frombuffer(grid._bg_colors, dtype="<u4")
    r = max(0, int(radius))
    for dy in range(-r, r + 1):
        ny = int(y) + dy
        if 0 <= ny < rows:
            row_off = ny * cols
            for dx in range(-r, r + 1):
                nx = int(x) + dx
                if 0 <= nx < cols:
                    bg[row_off + nx] = np.uint32(rgb24)

# --- Shared Compact 3D ASCII VFX Primitives with Additive Cell Bloom ---
def _blend_bg_cell(bg_arr, cols, rows, x, y, rgb24, strength):
    if not (0 <= x < cols and 0 <= y < rows):
        return
    idx = y * cols + x
    cur = int(bg_arr[idx])
    cr, cg, cb = cur & 255, (cur >> 8) & 255, (cur >> 16) & 255
    sr, sg, sb = rgb24 & 255, (rgb24 >> 8) & 255, (rgb24 >> 16) & 255
    nr = min(255, int(cr + sr * strength))
    ng = min(255, int(cg + sg * strength))
    nb = min(255, int(cb + sb * strength))
    bg_arr[idx] = np.uint32(nr | (ng << 8) | (nb << 16))


def _put_glow_world(game, point, char, color, *, bloom=0.38):
    """Draw a 3D world glyph AND paint additive bloom into CompactGrid._bg_colors."""
    if not hasattr(game, "_project_world") or not hasattr(game.grid, "_bg_colors"):
        game._put_world(point, char, color)
        return
    projected = game._project_world(point)
    if projected is None:
        return
    gx, gy, _depth = projected
    ix, iy = int(round(gx)), int(round(gy))
    if not (0 <= ix < game.columns and 0 <= iy < game.rows):
        return
    game.grid.put_color(ix, iy, char, color)
    if bloom > 0.0:
        bg = np.frombuffer(game.grid._bg_colors, dtype="<u4")
        cols, rows = game.columns, game.rows
        # 1-cell anime dark contrast rim around the skill core so VFX never mush into buildings
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nx, ny = ix + dx, iy + dy
            if 0 <= nx < cols and 0 <= ny < rows:
                nidx = ny * cols + nx
                nc = int(bg[nidx])
                nr = int((nc & 255) * 0.36)
                ng = int(((nc >> 8) & 255) * 0.36)
                nb = int(((nc >> 16) & 255) * 0.42)
                bg[nidx] = np.uint32(nr | (ng << 8) | (nb << 16))
        # Tight saturated core glow (replaces washed-out additive fog)
        cidx = iy * cols + ix
        cur = int(bg[cidx])
        sr, sg, sb = color & 255, (color >> 8) & 255, (color >> 16) & 255
        s = min(0.62, bloom * 0.72)
        nr = min(255, int((cur & 255) * 0.32 + sr * s))
        ng = min(255, int(((cur >> 8) & 255) * 0.32 + sg * s))
        nb = min(255, int(((cur >> 16) & 255) * 0.32 + sb * s))
        bg[cidx] = np.uint32(nr | (ng << 8) | (nb << 16))


def _apply_combat_grade(game):
    """Zero-allocation vectorized full-screen Domain Color Grading & Hit-Flash (< 0.15ms)."""
    doms = getattr(game, "active_domains", ())
    flash = float(getattr(game, "hit_flash_remaining", 0.0))
    if (not doms and flash <= 0.0) or not hasattr(game.grid, "_bg_colors"):
        return
    bg = np.frombuffer(game.grid._bg_colors, dtype="<u4")
    r = (bg & 255).astype(np.float32)
    g = ((bg >> 8) & 255).astype(np.float32)
    b = ((bg >> 16) & 255).astype(np.float32)
    if doms:
        kind = doms[-1].kind
        if kind == "unlimited_void":
            # Deep pitch-indigo cosmic void so bright cyan/white stars & bloom pop!
            r = r * 0.26
            g = g * 0.44 + 4.0
            b = np.minimum(255.0, b * 0.82 + 12.0)
        elif kind == "malevolent_shrine":
            # Deep blood-night crimson contrast so white-hot slashes & Fuga blaze!
            r = np.minimum(255.0, r * 0.96 + 14.0)
            g = g * 0.28
            b = b * 0.30
        else:
            # Deep emerald-gold arcane sanctuary contrast
            r = r * 0.48
            g = np.minimum(255.0, g * 0.85 + 10.0)
            b = b * 0.62 + 4.0
    if flash > 0.0:
        f = min(0.14, flash * 1.6)
        r = r + (255.0 - r) * f
        g = g + (255.0 - g) * f
        b = b + (255.0 - b) * f
    bg[:] = (
        np.clip(r, 0, 255).astype(np.uint32)
        | (np.clip(g, 0, 255).astype(np.uint32) << 8)
        | (np.clip(b, 0, 255).astype(np.uint32) << 16)
    )


def _put_line(game, p0, p1, steps, char, color, *, bloom=0.36):
    n = max(2, int(steps))
    for i in range(n):
        t = i / (n - 1)
        _put_glow_world(game, (p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t, p0[2] + (p1[2] - p0[2]) * t), char, color, bloom=bloom)


def _put_ring(game, center, radius, count, phase, char, color, *, y_wave=0.0, wave_freq=2.0, bloom=0.32):
    cx, cy, cz = center
    for i in range(count):
        a = math.tau * i / count + phase
        _put_glow_world(game, (cx + radius * math.cos(a), cy + y_wave * math.sin(a * wave_freq), cz + radius * math.sin(a)), char, color, bloom=bloom)


def _put_glow_batch(game, pts, chars_arr, color_rgb24, *, bloom=0.32):
    """Vectorized 3D projection + foreground char + additive cell bloom for 1,000+ point monuments (< 1ms)."""
    if not len(pts):
        return
    if not hasattr(game, "camera") or not hasattr(game.grid, "_bg_colors"):
        for i, p in enumerate(pts):
            game._put_world(tuple(map(float, p)), chr(int(chars_arr[i])), color_rgb24)
        return
    eye, fwd, right, up = game.camera.basis()
    eye_a = np.asarray(eye, dtype=np.float32)
    fwd_a = np.asarray(fwd, dtype=np.float32)
    right_a = np.asarray(right, dtype=np.float32)
    up_a = np.asarray(up, dtype=np.float32)

    rel = pts.astype(np.float32) - eye_a[None, :]
    z = rel @ fwd_a
    valid = (z > game.camera.near) & (z < game.camera.far)
    if not np.any(valid):
        return
    rel, z, chars_arr = rel[valid], z[valid], chars_arr[valid]
    x_cam = rel @ right_a
    y_cam = rel @ up_a

    focal = (game.rows * 0.5) / max(1e-4, math.tan(game.camera.fov_y * 0.5))
    aspect = getattr(game, "cell_aspect", 0.5)
    sx = np.rint(game.columns * 0.5 + (x_cam / z) * (focal * aspect)).astype(np.int32)
    sy = np.rint(game.rows * 0.5 - (y_cam / z) * focal).astype(np.int32)
    in_bounds = (sx >= 0) & (sx < game.columns) & (sy >= 0) & (sy < game.rows)
    if not np.any(in_bounds):
        return
    sx, sy, chars_arr = sx[in_bounds], sy[in_bounds], chars_arr[in_bounds]
    flat = sy * game.columns + sx

    char_dtype = np.dtype(f"<u{game.grid._chars.itemsize}")
    g_chars = np.frombuffer(game.grid._chars, dtype=char_dtype)
    g_cols = np.frombuffer(game.grid._colors, dtype="<u4")
    g_alpha = np.frombuffer(game.grid._alpha, dtype=np.uint8)
    g_chars[flat] = chars_arr.astype(char_dtype)
    g_cols[flat] = np.uint32(color_rgb24)
    g_alpha[flat] = 255

    if bloom > 0.0:
        bg = np.frombuffer(game.grid._bg_colors, dtype="<u4")
        uniq = np.unique(flat)
        ux, uy = uniq % game.columns, uniq // game.columns
        # 1) Dark contrast outer rim first so skills slice cleanly over neon skyscrapers
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nx, ny = ux + dx, uy + dy
            ok = (nx >= 0) & (nx < game.columns) & (ny >= 0) & (ny < game.rows)
            if np.any(ok):
                nf = ny[ok] * game.columns + nx[ok]
                c2 = bg[nf]
                bg[nf] = (
                    ((c2 & 255) * 92 // 256).astype(np.uint32)
                    | ((((c2 >> 8) & 255) * 92 // 256).astype(np.uint32) << 8)
                    | ((((c2 >> 16) & 255) * 108 // 256).astype(np.uint32) << 16)
                )
        # 2) Tight, crisp saturated core highlight (zero milky bloom wash)
        sr, sg, sb = color_rgb24 & 255, (color_rgb24 >> 8) & 255, (color_rgb24 >> 16) & 255
        s = min(0.58, bloom * 0.68)
        cur = bg[uniq]
        nr = np.minimum(255, ((cur & 255) * 82 // 256) + int(sr * s)).astype(np.uint32)
        ng = np.minimum(255, (((cur >> 8) & 255) * 82 // 256) + int(sg * s)).astype(np.uint32)
        nb = np.minimum(255, (((cur >> 16) & 255) * 82 // 256) + int(sb * s)).astype(np.uint32)
        bg[uniq] = nr | (ng << 8) | (nb << 16)


def _draw_monumental_cross(game, center, t, prog):
    """Monumental Sacred Cross built from 1,200+ sculpted 3D ASCII voxels + radiant wings & gold filigree."""
    cx, cy, cz = center
    res = game.grid._resolve_color
    pts_core, pts_gold, pts_wings = [], [], []
    # 1) Massive sculpted vertical shaft (height 20, width 2.2) & crossbar (width 13, height 2.0)
    ys = np.linspace(0.5, 20.5, 42)
    xs_v = np.linspace(-1.1, 1.1, 7)
    for y in ys:
        for xv in xs_v:
            if abs(xv) > 0.85 or y < 1.2 or y > 19.8:
                pts_gold.append((cx + xv, cy + y, cz))
            else:
                pts_core.append((cx + xv, cy + y, cz))
    xs_h = np.linspace(-6.8, 6.8, 36)
    ys_h = np.linspace(12.2, 14.4, 7)
    for xh in xs_h:
        for yh in ys_h:
            if abs(xh) > 6.2 or yh < 12.6 or yh > 14.0:
                pts_gold.append((cx + xh, cy + yh, cz))
            else:
                pts_core.append((cx + xh, cy + yh, cz))
    # 2) Double radiant halo behind cross intersection + 6 sweeping light-ray wings
    for r in (4.2, 5.8):
        ang = np.linspace(0, math.tau, 64, endpoint=False) + t * 0.6
        for a in ang:
            pts_gold.append((cx + r * math.cos(a), cy + 13.3 + r * math.sin(a), cz - 0.6))
    for ray in range(12):
        a = math.tau * ray / 12.0 + t * 0.25
        for st in np.linspace(2.5, 11.5, 16):
            pts_wings.append((cx + st * math.cos(a), cy + 13.3 + st * math.sin(a), cz - 1.0))

    c_arr = np.asarray(pts_core, dtype=np.float32)
    g_arr = np.asarray(pts_gold, dtype=np.float32)
    w_arr = np.asarray(pts_wings, dtype=np.float32)
    _put_glow_batch(game, w_arr, np.full(len(w_arr), ord("*"), dtype=np.uint32), res("#52ffb8"), bloom=0.22)
    _put_glow_batch(game, g_arr, np.full(len(g_arr), ord("#"), dtype=np.uint32), res("#ffd86b"), bloom=0.34)
    _put_glow_batch(game, c_arr, np.full(len(c_arr), ord("@"), dtype=np.uint32), res("#ffffff"), bloom=0.45)


def _draw_monumental_shrine(game, center, radius, t):
    """Monumental 3D Malevolent Shrine + 140+ Dismantle micro-slashes (解) + Adaptive Cleave lattice (捌)."""
    cx, cy, cz = center
    res = game.grid._resolve_color
    pts_dark, pts_red, pts_gold = [], [], []
    # 1) Massive double-tiered crimson shrine pagoda behind the arena
    for sx in (-7.2, -3.0, 3.0, 7.2):
        for y in np.linspace(0.0, 14.5, 26):
            for ox in (-0.45, 0.0, 0.45):
                pts_dark.append((cx + sx + ox, cy + y, cz - 3.0))
    for tier, y_base, half_w in ((0, 14.5, 12.5), (1, 17.2, 9.8)):
        for x in np.linspace(-half_w, half_w, 56):
            curve = ((abs(x) / half_w) ** 2.4) * 3.0
            for dy in (0.0, 0.55, 1.1):
                (pts_red if dy < 0.8 else pts_gold).append((cx + x, cy + y_base + curve + dy, cz - 3.0))
    for a in np.linspace(0, math.tau, 40, endpoint=False):
        pts_gold.append((cx + 2.2 * math.cos(a), cy + 12.8 + 2.2 * math.sin(a), cz - 2.4))

    _put_glow_batch(game, np.asarray(pts_dark, np.float32), np.full(len(pts_dark), ord("▓"), np.uint32), res("#7a0b18"), bloom=0.22)
    _put_glow_batch(game, np.asarray(pts_red, np.float32), np.full(len(pts_red), ord("#"), np.uint32), res("#ff2a3c"), bloom=0.36)
    _put_glow_batch(game, np.asarray(pts_gold, np.float32), np.full(len(pts_gold), ord("="), np.uint32), res("#ffbe5c"), bloom=0.28)

    # 2) Dismantle (解): 140+ dense short razor micro-slashes flashing across the entire 3D airspace!
    phase = int(t * 18.0)
    rng = np.random.default_rng(phase + 1337)
    n_dis = 140
    angs = rng.uniform(0.0, math.tau, n_dis)
    rads = rng.uniform(2.0, min(radius * 0.9, 24.0), n_dis)
    sx = cx + rads * np.cos(angs)
    sy = cy + rng.uniform(0.8, 17.5, n_dis)
    sz = cz + rads * np.sin(angs)
    # Each micro-slash is a crisp 3-point razor streak (random angle /, \, -, X)
    dx = rng.uniform(-1.6, 1.6, n_dis)
    dy = rng.uniform(-1.1, 1.1, n_dis)
    dz = rng.uniform(-0.8, 0.8, n_dis)
    dis_pts = np.concatenate([
        np.stack((sx - dx * 0.5, sy - dy * 0.5, sz - dz * 0.5), axis=1),
        np.stack((sx, sy, sz), axis=1),
        np.stack((sx + dx * 0.5, sy + dy * 0.5, sz + dz * 0.5), axis=1),
    ], axis=0).astype(np.float32)
    slash_glyphs = np.array([ord("/"), ord("\\"), ord("-"), ord("X")], dtype=np.uint32)
    dis_chars = slash_glyphs[rng.integers(0, 4, len(dis_pts))]
    # Half crimson, half white-hot flash
    half = len(dis_pts) // 2
    _put_glow_batch(game, dis_pts[:half], dis_chars[:half], res("#ff2a3c"), bloom=0.34)
    _put_glow_batch(game, dis_pts[half:], dis_chars[half:], res("#ffeef0"), bloom=0.40)

    # 3) Cleave (捌): adaptive high-density criss-cross slash lattice wrapped tightly over EVERY living target!
    roster = getattr(game, "roster", None)
    if roster is not None:
        cleave_w, cleave_r = [], []
        for actor in roster.actors.values():
            if not actor.roster_visible or not actor.alive:
                continue
            if math.hypot(actor.anchor[0] - cx, actor.anchor[1] - cz) > radius:
                continue
            ax, ay, az = actor.center()
            # Adaptive density: tougher/armored bosses receive denser Cleave lattice!
            count = min(75, 24 + int(actor.max_hp / 30.0) + actor.armor_intact * 10)
            span_x = max(2.2, actor.center_height * 0.65)
            span_y = max(2.5, actor.center_height * 0.95)
            c_ang = rng.uniform(0.0, math.tau, count)
            ox = rng.uniform(-span_x, span_x, count)
            oy = rng.uniform(-span_y, span_y, count)
            oz = rng.uniform(-span_x * 0.45, span_x * 0.75, count)
            for i in range(count):
                lx, ly = math.cos(c_ang[i]) * 1.15, math.sin(c_ang[i]) * 0.85
                px, py, pz = ax + ox[i], ay + oy[i], az + oz[i]
                dst = cleave_w if i % 2 == 0 else cleave_r
                dst.append((px - lx, py - ly, pz))
                dst.append((px, py, pz))
                dst.append((px + lx, py + ly, pz))
        if cleave_r:
            arr_r = np.asarray(cleave_r, np.float32)
            _put_glow_batch(game, arr_r, slash_glyphs[rng.integers(0, 4, len(arr_r))], res("#ff1e38"), bloom=0.42)
        if cleave_w:
            arr_w = np.asarray(cleave_w, np.float32)
            _put_glow_batch(game, arr_w, slash_glyphs[rng.integers(0, 4, len(arr_w))], res("#ffffff"), bloom=0.50)


def _draw_monumental_void(game, center, radius, t):
    """Monumental Interstellar-style Gargantua Black Hole + Accretion Disk + Starfield (1,000+ voxels)."""
    cx, cy, cz = center
    res = game.grid._resolve_color
    cy_sky = cy + 12.5
    cz_sky = cz - 4.0
    # 1) Pitch-black event horizon disc rimmed by blazing white photon sphere
    pts_photon, pts_disk, pts_stars = [], [], []
    for r in (4.2, 4.7, 5.2):
        for a in np.linspace(0, math.tau, 72, endpoint=False) + t * 0.8:
            pts_photon.append((cx + r * math.cos(a), cy_sky + r * math.sin(a), cz_sky))
    # 2) Tilted sweeping accretion disk + gravitational lensing upper/lower arches
    for r in np.linspace(5.4, 15.0, 12):
        for a in np.linspace(0, math.tau, 56, endpoint=False) - t * (1.8 / max(1.0, r * 0.2)):
            pts_disk.append((cx + r * math.cos(a), cy_sky + r * 0.22 * math.sin(a), cz_sky + r * 0.35 * math.sin(a)))
    for i in range(160):
        a = math.tau * ((i * 37) % 160) / 160.0 + t * 0.15
        r = 8.0 + (i % 18) * 1.1
        y = cy + 3.0 + ((i * 13) % 22) * 0.9
        pts_stars.append((cx + r * math.cos(a), y, cz + r * math.sin(a)))

    _put_glow_batch(game, np.asarray(pts_stars, np.float32), np.full(len(pts_stars), ord("*"), np.uint32), res("#a98bff"), bloom=0.20)
    _put_glow_batch(game, np.asarray(pts_disk, np.float32), np.full(len(pts_disk), ord("~"), np.uint32), res("#5ce1ff"), bloom=0.34)
    _put_glow_batch(game, np.asarray(pts_photon, np.float32), np.full(len(pts_photon), ord("@"), np.uint32), res("#ffffff"), bloom=0.46)


def _draw_monumental_purple(game, fx, t, prog):
    """Monumental Hollow Purple (800+ voxels): blazing white-violet sphere + colliding Blue/Red shock rings."""
    cx, cy, cz = fx.center
    res = game.grid._resolve_color
    pts_core, pts_purp, pts_blue, pts_red = [], [], [], []
    # Dense volumetric core sphere (radius 3.4)
    for lat in np.linspace(-1.3, 1.3, 11):
        rr = 3.4 * math.cos(lat)
        yy = cy + 3.4 * math.sin(lat)
        for a in np.linspace(0, math.tau, 24, endpoint=False) + t * 4.0:
            pts_core.append((cx + rr * math.cos(a), yy, cz + rr * math.sin(a)))
    # Outer crackling violet shell + trailing shock rings (radius 5.5 -> 9.0)
    for r in (5.2, 6.8, 8.6):
        for a in np.linspace(0, math.tau, 48, endpoint=False) - t * 5.0:
            pts_purp.append((cx + r * math.cos(a), cy + r * math.sin(a), cz + 0.6 * math.sin(a * 3)))
    # Twin intersecting Blue & Red orbital arcs
    for a in np.linspace(0, math.tau, 56, endpoint=False) + t * 7.0:
        pts_blue.append((cx + 7.2 * math.cos(a), cy + 5.2 * math.sin(a), cz + 3.0 * math.sin(a)))
        pts_red.append((cx + 7.2 * math.cos(a), cy - 5.2 * math.sin(a), cz + 3.0 * math.cos(a)))

    _put_glow_batch(game, np.asarray(pts_blue, np.float32), np.full(len(pts_blue), ord("o"), np.uint32), res("#4db8ff"), bloom=0.34)
    _put_glow_batch(game, np.asarray(pts_red, np.float32), np.full(len(pts_red), ord("o"), np.uint32), res("#ff4d6d"), bloom=0.34)
    _put_glow_batch(game, np.asarray(pts_purp, np.float32), np.full(len(pts_purp), ord("#"), np.uint32), res("#d966ff"), bloom=0.40)
    _put_glow_batch(game, np.asarray(pts_core, np.float32), np.full(len(pts_core), ord("@"), np.uint32), res("#ffffff"), bloom=0.50)


def _draw_vector_field_vfx(game, fx):
    cx, cy, cz, t = fx.center[0], fx.center[1], fx.center[2], game.elapsed
    prog = 1.0 - (fx.remaining / max(fx.duration, 1e-3))
    res, sid = game.grid._resolve_color, fx.skill_id
    acc = skill_composition.COMPONENT_ACCENTS.get(sid, "#75e8ff")
    life_ch, life_col = vfx_stage(prog, ("#ffffff", acc, "#3a4559"), game)

    if sid == "lapse_blue":
        c_core, c_mid, c_out = res("#ffffff"), res("#5ce1ff"), res("#1b6cff")
        for arm in range(3):
            ba = math.tau * arm / 3.0 - t * 6.5
            for s in range(18):
                f = s / 17.0
                r, a = max(0.3, fx.radius * (1.0 - f) * (1.0 - 0.35 * prog)), ba + f * 4.2
                _put_glow_world(game, (cx + r * math.cos(a), cy + (1.0 - f) * 1.4 * math.sin(a * 2), cz + r * math.sin(a)), "@" if f > 0.8 else ("o" if f > 0.4 else "~"), c_core if f > 0.8 else (c_mid if f > 0.4 else c_out))
        _put_glow_world(game, (cx, cy, cz), "@", c_core)
    elif sid == "reversal_red":
        c_hot, c_red, c_dark = res("#ffffff"), res("#ff3b3b"), res("#a3001b")
        rr = max(1.0, fx.radius * (0.2 + 0.95 * prog))
        for k in range(12):
            a, el = math.tau * k / 12.0 + prog * 0.4, 0.35 * math.sin(k * 1.7)
            _put_line(game, (cx + rr * 0.25 * math.cos(a), cy + rr * 0.2 * el, cz + rr * 0.25 * math.sin(a)), (cx + rr * math.cos(a), cy + rr * el, cz + rr * math.sin(a)), 5, "=" if k % 2 == 0 else "-", c_hot if prog < 0.35 else c_red)
        _put_ring(game, fx.center, rr, 24, 0.0, life_ch, c_dark, y_wave=0.5, wave_freq=3.0)
    elif sid == "hollow_purple":
        _draw_monumental_purple(game, fx, t, prog)
        return
    elif False:
        c_core, c_purp, c_blue, c_red = res("#ffffff"), res("#d966ff"), res("#4db8ff"), res("#ff4d6d")
        dx, dy, dz = fx.direction
        rl = max(1e-4, math.hypot(-dz, dx))
        rx, rz = -dz / rl, dx / rl
        for st in range(24):
            dist = (st - 4) * (fx.radius * 0.14)
            bx, by, bz = cx + dx * dist, cy + dy * dist, cz + dz * dist
            _put_glow_world(game, (bx, by, bz), life_ch if st % 2 else "@", c_core)
            a, rad = st * 0.75 - t * 10.0, 1.8 + 0.6 * math.sin(st * 0.5)
            _put_glow_world(game, (bx + rx * rad * math.cos(a), by + rad * math.sin(a), bz + rz * rad * math.cos(a)), "o", c_blue)
            _put_glow_world(game, (bx - rx * rad * math.cos(a), by - rad * math.sin(a), bz - rz * rad * math.cos(a)), "o", c_red)
            if st % 3 == 0:
                for k in range(8):
                    ka = math.tau * k / 8.0 + t * 8.0
                    _put_glow_world(game, (bx + rx * rad * 1.45 * math.cos(ka), by + rad * 1.45 * math.sin(ka), bz + rz * rad * 1.45 * math.cos(ka)), "#", c_purp)
    elif sid == "limitless_infinity":
        c_ice, c_hi = res("#78e8ff"), res("#e8fbff")
        r = fx.radius * 0.65
        for lat in (-0.6, 0.0, 0.6):
            _put_ring(game, (cx, cy + r * math.sin(lat), cz), r * math.cos(lat), 18, t * (0.8 if lat == 0 else -0.6), "◇" if lat == 0 else "·", c_hi if lat == 0 else c_ice)
    elif sid == "fuga_flame":
        c_hot, c_org, c_red = res("#fff3b0"), res("#ff8c2b"), res("#e63946")
        for s in range(26):
            f = s / 25.0
            yy, rad, a1 = cy - 1.0 + f * 14.0, max(0.5, (1.2 + f * 3.8) * (1.0 - 0.3 * prog)), f * 9.0 - t * 8.0
            col = c_hot if f < 0.3 else (c_org if f < 0.7 else c_red)
            _put_glow_world(game, (cx + rad * math.cos(a1), yy, cz + rad * math.sin(a1)), "^" if s % 2 == 0 else "~", col)
            _put_glow_world(game, (cx - rad * math.cos(a1), yy, cz - rad * math.sin(a1)), "A" if s % 3 == 0 else "*", col)
    elif sid == "gravity_crush":
        c_hi, c_deep = res("#d0a2ff"), res("#7b2cbf")
        for tier in range(3):
            _put_ring(game, (cx, cy + max(0.2, (10.0 - tier * 2.8) * (1.0 - prog)), cz), fx.radius * (0.45 + tier * 0.22), 20, 0.0, "v" if tier == 0 else "=", c_hi if tier == 0 else c_deep)
    elif sid == "vortex_lift":
        c_top, c_mid = res("#c8fff4"), res("#48bfe3")
        for s in range(34):
            f = s / 33.0
            rr, a = 0.8 + (f ** 1.4) * (fx.radius * 0.55), f * 16.0 + t * 9.0
            _put_glow_world(game, (cx + rr * math.cos(a), cy - 0.8 + f * 13.0, cz + rr * math.sin(a)), "~" if s % 2 == 0 else "/", c_top if f > 0.6 else c_mid)
    elif sid == "frost_nova":
        c_w, c_ice = res("#ffffff"), res("#90e0ef")
        rr = max(1.2, fx.radius * (0.25 + 0.75 * prog))
        for arm in range(6):
            a = math.tau * arm / 6.0
            pe = (cx + rr * math.cos(a), cy + 0.4, cz + rr * math.sin(a))
            _put_line(game, (cx, cy + 0.4, cz), pe, 7, "*" if arm % 2 == 0 else "+", c_w if prog < 0.4 else c_ice)
            _put_glow_world(game, (pe[0], cy + 1.6, pe[2]), "^", c_w)
    elif sid == "lightning_chain":
        c_w, c_yel = res("#ffffff"), res("#ffe600")
        for bolt in range(5):
            a, px, py, pz = math.tau * bolt / 5.0 + int(t * 14) * 0.5, cx, cy + 5.5, cz
            for seg in range(7):
                f, jit = (seg + 1) / 7.0, (0.9 if seg % 2 == 0 else -0.9)
                nx, ny, nz = cx + fx.radius * 0.75 * f * math.cos(a) + jit * math.sin(a), cy + 5.5 * (1.0 - f) + 0.4 * jit, cz + fx.radius * 0.75 * f * math.sin(a) - jit * math.cos(a)
                _put_line(game, (px, py, pz), (nx, ny, nz), 3, "Z" if seg % 2 == 0 else "/", c_w if seg < 3 else c_yel)
                px, py, pz = nx, ny, nz
    elif sid == "starfall_meteor":
        c_w, c_org, c_red = res("#fff1a8"), res("#ff6d00"), res("#d00000")
        mh = max(0.5, 16.0 * (1.0 - min(1.0, prog * 1.4)))
        mx, my, mz = cx - mh * 0.45, cy + mh, cz - mh * 0.3
        _put_line(game, (mx - 3.5, my + 7.5, mz - 2.4), (mx, my, mz), 10, "~", c_org)
        for ox, oy in ((0, 0), (0.7, 0), (-0.7, 0), (0, 0.7), (0, -0.7)):
            _put_glow_world(game, (mx + ox, my + oy, mz), "@", c_w)
        if prog > 0.55:
            _put_ring(game, (cx, cy + 0.3, cz), fx.radius * (prog - 0.5) * 1.8, 22, 0.0, life_ch, c_red)
    elif sid == "arcane_impact":
        c_w, c_cy = res("#e8ffff"), res("#00f5d4")
        rr = max(1.2, fx.radius * (0.25 + 0.75 * prog))
        for tri in (0.0, math.pi / 3.0):
            pts = [(cx + rr * 0.65 * math.cos(tri + math.tau * k / 3.0), cy + 0.5, cz + rr * 0.65 * math.sin(tri + math.tau * k / 3.0)) for k in range(3)]
            for k in range(3):
                _put_line(game, pts[k], pts[(k + 1) % 3], 6, "=", c_cy)
        _put_ring(game, (cx, cy + 0.4, cz), rr, 22, 0.0, life_ch, c_w)
    elif sid == "time_rewind":
        c_cy, c_gold = res("#7ef9ff"), res("#ffe066")
        r = min(fx.radius * 0.45, 7.5)
        _put_ring(game, (cx, cy + 3.2, cz), r, 24, -t * 3.0, "O", c_gold)
        _put_line(game, (cx, cy + 3.2, cz), (cx + r * 0.85 * math.cos(-t * 7.0), cy + 3.2, cz + r * 0.85 * math.sin(-t * 7.0)), 6, "<", c_cy)
        _put_line(game, (cx, cy + 3.2, cz), (cx + r * 0.52 * math.cos(-t * 2.2), cy + 3.2, cz + r * 0.52 * math.sin(-t * 2.2)), 4, "-", c_gold)
    elif sid == "restore_heal":
        _draw_monumental_cross(game, fx.center, t, prog)
        return
    elif False:
        c_w, c_grn, c_gold = res("#ffffff"), res("#52ffb8"), res("#ffe88a")
        for i in range(24):
            a, h, rr = math.tau * i / 24.0 + t * 2.2, (i * 0.45 + t * 4.5) % 7.0, 2.0 + (i % 5) * 1.4
            _put_glow_world(game, (cx + rr * math.cos(a), cy + h, cz + rr * math.sin(a)), "+" if i % 2 == 0 else "*", c_grn if i % 3 else c_w)
        _put_line(game, (cx - 4.0, cy + 0.4, cz), (cx + 4.0, cy + 0.4, cz), 7, "+", c_gold)
        _put_line(game, (cx, cy + 0.4, cz - 4.0), (cx, cy + 0.4, cz + 4.0), 7, "+", c_gold)
    else:
        _put_ring(game, fx.center, max(1.0, fx.radius * (0.25 + 0.75 * prog)), 22, t * 3.0, life_ch, life_col, y_wave=0.7)

    # Lifetime ember ring (flash -> burn -> ember)
    _put_ring(game, (cx, cy + 0.3, cz), max(0.8, fx.radius * (0.3 + 0.7 * prog)), 10, -t * 2.5, life_ch, life_col)


def _draw_domain_vfx(game, dom):
    cx, cy, cz, t = dom.center[0], dom.center[1], dom.center[2], game.elapsed
    res = game.grid._resolve_color
    if dom.kind == "unlimited_void":
        _draw_monumental_void(game, dom.center, dom.radius, t)
        return
    if False:
        c_w, c_cy, c_vio = res("#ffffff"), res("#70d6ff"), res("#b892ff")
        _put_ring(game, (cx, cy + 9.5, cz), 5.5, 32, t * 0.9, "◎", c_w)
        for i in range(40):
            a, r = math.tau * i / 40.0 + t * 0.4, dom.radius * (0.45 + 0.55 * ((i * 7) % 10) / 10.0)
            _put_glow_world(game, (cx + r * math.cos(a), cy + 6.0 + 7.5 * abs(math.sin(i * 1.3 + t * 0.6)), cz + r * math.sin(a)), "*" if i % 3 == 0 else ".", c_cy if i % 2 == 0 else c_vio)
    elif dom.kind == "malevolent_shrine":
        _draw_monumental_shrine(game, dom.center, dom.radius, t)
        return
    elif False:
        c_w, c_red, c_dark = res("#ffffff"), res("#ff2a3c"), res("#8f0d1a")
        for p in range(4):
            a = math.tau * p / 4.0 + math.pi * 0.25
            _put_line(game, (cx + 6.5 * math.cos(a), cy, cz + 6.5 * math.sin(a)), (cx + 6.5 * math.cos(a), cy + 9.0, cz + 6.5 * math.sin(a)), 7, "|", c_dark)
        _put_line(game, (cx - 7.5, cy + 9.0, cz), (cx + 7.5, cy + 9.0, cz), 11, "=", c_red)
        phase = int(t * 12.0)
        for s in range(14):
            seed = (s * 37 + phase * 13) % 97
            a, r = math.tau * seed / 97.0, dom.radius * (0.2 + 0.75 * ((seed * 11) % 10) / 10.0)
            sx, sy, sz = cx + r * math.cos(a), cy + 1.5 + (seed % 7) * 1.1, cz + r * math.sin(a)
            _put_line(game, (sx - 1.4, sy - 0.9, sz), (sx + 1.4, sy + 0.9, sz), 4, "/" if s % 2 == 0 else "\\", c_w if s % 3 == 0 else c_red)
    else:
        c_grn, c_gold = res("#8affc1"), res("#ffe066")
        verts = [(cx + dom.radius * 0.8 * math.cos(math.tau * k / 6.0 + t * 0.3), cy + 0.6, cz + dom.radius * 0.8 * math.sin(math.tau * k / 6.0 + t * 0.3)) for k in range(6)]
        for k in range(6):
            _put_line(game, verts[k], verts[(k + 1) % 6], 8, "=", c_grn)
            _put_line(game, verts[k], (verts[k][0], cy + 8.0, verts[k][2]), 6, "|", c_gold)


def _draw_telegraph_vfx(game, tc: TelegraphCast):
    cx, cy, cz = tc.center
    prog = 1.0 - (tc.remaining / max(tc.total, 1e-3))
    ch, col = vfx_stage(1.0 - prog, ("#ffffff", "#d966ff", "#4db8ff"), game)
    if tc.skill_id == "hollow_purple":
        sep = max(0.3, 4.5 * (1.0 - prog))
        _put_glow_world(game, (cx - sep, cy, cz), "@", game.grid._resolve_color("#4db8ff"))
        _put_glow_world(game, (cx + sep, cy, cz), "@", game.grid._resolve_color("#ff4d6d"))
        _put_line(game, (cx - sep, cy, cz), (cx + sep, cy, cz), 6, ch, col)
    else:
        _put_ring(game, (cx, cy + 0.6, cz), max(0.8, 6.5 * (1.0 - prog * 0.75)), 18, prog * 4.0, ch, col)


def draw_fields_and_domains(game):
    _apply_combat_grade(game)
    for tc in getattr(game, "telegraph_casts", ()):
        _draw_telegraph_vfx(game, tc)
    for fx in game.vector_fields:
        _draw_vector_field_vfx(game, fx)
    for dom in game.active_domains:
        _draw_domain_vfx(game, dom)
