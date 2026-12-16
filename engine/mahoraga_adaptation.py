"""Shared physical phenomena and per-cast adaptation bookkeeping."""

from dataclasses import dataclass, field


MAX_TURNS = 4
RESISTANCE = (1.0, 0.65, 0.35, 0.15, 0.0)

_FAMILY = {
    "slash_spatial": "slash", "cutting": "slash", "time_slash": "slash",
    "force_gravity": "gravity", "lapse_blue": "gravity", "gravity_crush": "gravity",
    "black_hole": "gravity", "vortex_lift": "gravity", "reversal_red": "force",
    "fuga_flame": "fire", "flame": "fire", "hollow_purple": "void",
    "unlimited_purple": "void",
    "arcane_impact": "impact", "black_flash": "impact", "agito_serpent_lash": "impact",
    "agito_nue_lightning": "lightning",
}


def phenomenon_for(skill_id: str, kind: str = "") -> str:
    """Declared mechanics win over legacy broad tags like slash_spatial."""
    from universal_combat_rules import get_attack_spec

    skill = str(skill_id or "").lower()
    dtype = str(kind or "").lower()
    declared = get_attack_spec(skill).phenomenon
    if declared:
        return declared
    return _FAMILY.get(skill, _FAMILY.get(dtype, dtype) if dtype else skill)


def protected(game, actor) -> bool:
    """Bridge invulnerability rolls back HP after the simulation tick."""
    return getattr(game, "_invincible_until", {}).get(actor.identifier, 0.) > getattr(game, "elapsed", 0.)


def hit_multiplier(actor, family: str) -> float:
    if family in actor.adaptation_immune:
        return 0.0
    turns = actor.adaptation_stacks.get(family, 0)
    return RESISTANCE[max(0, min(MAX_TURNS, turns))]


@dataclass
class AdaptationExposure:
    """Owned by a projectile, spell, or domain, not retained by the actor."""

    seen: set[tuple[str, str]] = field(default_factory=set)

    def has_seen(self, actor_id: str, family: str) -> bool:
        return (actor_id, family) in self.seen

    def take(self, actor_id: str, family: str) -> bool:
        key = (actor_id, family)
        if key in self.seen:
            return False
        self.seen.add(key)
        return True


# A repair is the payoff of crossing 4/4, not a passive timer on a wound.
# Match the wheel motion in web/mahoraga_adaptation.js. Wall time, HUD
# snapshots, repeated exposure and later immune contacts cannot buy a heal.
REPAIR_SECONDS = .30
_REPAIRABLE = frozenset({
    "arm_left", "arm_right", "mahoraga-blade",
    *(f"mahoraga-{part}-{side}" for part in ("arm", "wing", "leg") for side in ("left", "right")),
})


@dataclass
class LimbRepair:
    pending: frozenset = frozenset()
    remaining: float = 0.
    speed_loss: dict[str, float] = field(default_factory=dict)


def begin_limb_repair(actor):
    """Capture all current missing limbs on a newly completed family only."""
    if not actor.alive or actor.severed or not actor.roster_visible:
        return
    pending = _REPAIRABLE.intersection(actor.severed_parts | actor.body_breaks.keys())
    if pending:
        if actor.limb_repair is None:
            actor.limb_repair = LimbRepair()
        actor.limb_repair.pending = pending
        actor.limb_repair.remaining = REPAIR_SECONDS


def step_limb_repair(actor, dt, roster):
    import body_links

    state = actor.limb_repair
    if (not state.pending or not actor.alive or actor.severed
            or body_links.WAIST in actor.body_breaks or not actor.roster_visible):
        return
    state.remaining = max(0., state.remaining - dt)
    if state.remaining > 1.e-9:
        return

    # Keep unrelated damage, waist, statuses, HP, and ground contacts intact.
    # The ordinary roster pose immediately following this call rebuilds offsets.
    for part in state.pending:
        zone = body_links.zone_for_part(part)
        if zone in (body_links.LEFT, body_links.RIGHT):
            body_links.restore_arm(actor, zone)
        elif part in actor.severed_parts:
            actor.severed_parts.remove(part)
            actor.severed_drop.pop(part, None)
            actor.part_damage.pop(part, None)
            if actor.cut_offsets:
                for idx in actor.part_glyphs.get(part, ()):
                    actor.cut_offsets.pop(idx, None)
    for name in tuple(state.speed_loss):
        if name not in actor.severed_parts:
            actor.speed += state.speed_loss.pop(name)
    roster.cut_cache.pop(actor.identifier, None)
    state.pending = frozenset()
