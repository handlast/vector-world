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
