"""Compile bounded web projectile loadouts without changing skill identity.

The carrier owns delivery and permissions. Optional modules only change the
numeric attribute/impact split or the aim geometry; no client-supplied numbers
or names can grant a different delivery, affinity, or rule privilege.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from skill_composition import MAX_SLOT_COMPONENTS, SKILL_BLUEPRINTS
from vector_rules_100 import ATTR_IDX, skill_attr_vector


SLOTS = ("LMB", "RMB", "1", "2", "3", "4", "5")
MANA_MAX = 100.0
MANA_PER_SECOND = 12.0
PROJECTILE_CARRIERS = frozenset({
    "dismantle", "lapse_blue", "reversal_red", "fuga_flame", "starfall_meteor", "magic_missile",
})


@dataclass(frozen=True)
class ElementImpact:
    attribute: str
    phenomenon: str
    share: float


@dataclass(frozen=True)
class TerminalEffect:
    event: str
    action: str
    strength: float


@dataclass(frozen=True)
class Modifier:
    label: str
    mana: float
    impact: ElementImpact | None = None
    yaw: tuple[float, ...] | None = None
    terminal: TerminalEffect | None = None


# New capabilities are declared once per modifier, never once per skill pair.
MODIFIERS = {
    "merlin_fire_infusion": Modifier("梅林·火元素附着", 8.0, ElementImpact("thermal", "fire", 0.24)),
    "electric_infusion": Modifier("雷元素附着", 8.0, ElementImpact("electric", "lightning", 0.22)),
    "multicast_split": Modifier("三重散射", 10.0, yaw=(-12.0, 0.0, 12.0)),
    "impact_push": Modifier("命中·推离", 7.0, terminal=TerminalEffect("on_hit", "impulse", 4.0)),
    "impact_pull": Modifier("命中·回牵", 7.0, terminal=TerminalEffect("on_hit", "impulse", -4.0)),
    "block_chip": Modifier("撞墙·止步凿击", 7.0, terminal=TerminalEffect("on_block", "surface_chip", 0.55)),
    "expiry_signal": Modifier("到期·回响", 3.0, terminal=TerminalEffect("on_expire", "signal", 2.8)),
}


@dataclass(frozen=True)
class CastPlan:
    components: tuple[str, ...]
    carrier_id: str
    attributes: tuple[float, ...]
    payloads: tuple[ElementImpact, ...]
    projectile_yaw_degrees: tuple[float, ...]
    mana_cost: float
    cooldown: float
    terminals: tuple[TerminalEffect, ...] = ()
    surface_profile: str | None = None

    @property
    def carrier_share(self) -> float:
        return 1.0 - sum(part.share for part in self.payloads)

    def aim_points(self, origin, target) -> tuple[tuple[float, float, float], ...]:
        ox, oy, oz = map(float, origin)
        dx, dy, dz = (float(target[0]) - ox, float(target[1]) - oy, float(target[2]) - oz)
        points = []
        for angle in self.projectile_yaw_degrees:
            radians = math.radians(angle)
            sin, cos = math.sin(radians), math.cos(radians)
            points.append((ox + dx * cos + dz * sin, oy + dy, oz - dx * sin + dz * cos))
        return tuple(points)

    def per_projectile_power(self, total: float) -> float:
        if not math.isfinite(total) or total < 0.0:
            raise ValueError("cast power must be finite and nonnegative")
        return total / len(self.projectile_yaw_degrees)

    def wire(self) -> dict:
        return {
            "components": list(self.components),
            "carrier_id": self.carrier_id,
            "surface_profile": self.surface_profile,
            "attributes": list(self.attributes),
            "payloads": [
                {"attribute": part.attribute, "phenomenon": part.phenomenon, "share": part.share}
                for part in self.payloads
            ],
            "projectile_yaw_degrees": list(self.projectile_yaw_degrees),
            "mana_cost": self.mana_cost,
            "cooldown": self.cooldown,
            "terminals": [{"event": effect.event, "action": effect.action, "strength": effect.strength}
                          for effect in self.terminals],
        }


def compile_slot(component_ids) -> CastPlan:
    """Validate an untrusted list of component IDs; return the native cast data."""
    if not isinstance(component_ids, (list, tuple)) or not 1 <= len(component_ids) <= MAX_SLOT_COMPONENTS:
        raise ValueError(f"a slot requires 1 to {MAX_SLOT_COMPONENTS} component ids")
    if any(not isinstance(cid, str) or not cid or len(cid) > 64 for cid in component_ids):
        raise ValueError("component ids must be short non-empty strings")
    if len(set(component_ids)) != len(component_ids):
        raise ValueError("duplicate components are not supported")
    unknown = set(component_ids) - PROJECTILE_CARRIERS - MODIFIERS.keys()
    if unknown:
        raise ValueError(f"unsupported component ids: {', '.join(sorted(unknown))}")
    carriers = PROJECTILE_CARRIERS.intersection(component_ids)
    if len(carriers) != 1:
        raise ValueError("a web cast requires exactly one projectile carrier")
    carrier, = carriers
    blueprint = SKILL_BLUEPRINTS[carrier]
    mods = tuple(MODIFIERS[cid] for cid in sorted(component_ids) if cid != carrier)
    payloads = tuple(mod.impact for mod in mods if mod.impact is not None)
    share = sum(part.share for part in payloads)
    if not math.isfinite(share) or not 0.0 <= share <= 0.50:
        raise ValueError("elemental payload exceeds half the cast energy")
    patterns = tuple(mod.yaw for mod in mods if mod.yaw is not None)
    if len(patterns) > 1:
        raise ValueError("projectile patterns conflict")
    yaws = patterns[0] if patterns else (0.0,)
    terminals = tuple(mod.terminal for mod in mods if mod.terminal is not None)
    if len({effect.event for effect in terminals}) != len(terminals):
        raise ValueError("terminal modules conflict: only one effect per event")
    attributes = [float(value) * (1.0 - share) for value in skill_attr_vector(carrier)]
    for part in payloads:
        attributes[ATTR_IDX[part.attribute]] += part.share
    attribute_total = sum(attributes)
    return CastPlan(
        tuple(sorted(component_ids)), carrier, tuple(value / attribute_total for value in attributes),
        payloads, yaws, round(blueprint.mana_cost + sum(mod.mana for mod in mods), 3),
        round(blueprint.cooldown + 0.25 * len(mods), 3), terminals, blueprint.surface_profile,
    )


def catalog() -> dict:
    """Return the small supported web catalog, never the full engine registry."""
    return {
        "slots": list(SLOTS),
        "carriers": [
            {"id": key, "label": SKILL_BLUEPRINTS[key].label}
            for key in sorted(PROJECTILE_CARRIERS)
        ],
        "modifiers": [
            {"id": key, "label": MODIFIERS[key].label,
             "terminal_event": MODIFIERS[key].terminal.event if MODIFIERS[key].terminal else None}
            for key in sorted(MODIFIERS)
        ],
    }


class Loadout:
    """Immutable slot plans and a shared, engine-clock cast budget per actor."""

    def __init__(self):
        self._slots: dict[str, CastPlan] = {}
        self._mana = MANA_MAX
        self._last_spend = 0.0
        self.ready_at = 0.0

    def set_slot(self, slot: str, components) -> CastPlan | None:
        if slot not in SLOTS:
            raise ValueError("unknown loadout slot")
        if isinstance(components, (list, tuple)) and not components:
            self._slots.pop(slot, None)
            return None
        # Compile first, so a rejected edit cannot lose the previous loadout.
        compiled = compile_slot(components)
        self._slots[slot] = compiled
        return compiled

    def get(self, slot: str) -> CastPlan | None:
        return self._slots.get(slot) if isinstance(slot, str) else None

    def find_carrier(self, skill: str) -> CastPlan | None:
        for slot in SLOTS:
            plan = self._slots.get(slot)
            if plan is not None and plan.carrier_id == skill:
                return plan
        return None

    def available_mana(self, now: float) -> float:
        if not math.isfinite(now):
            raise ValueError("invalid elapsed time")
        elapsed = max(0.0, now - self._last_spend)
        return min(MANA_MAX, self._mana + elapsed * MANA_PER_SECOND)

    def reserve(self, plan: CastPlan, now: float) -> bool:
        if not any(plan is equipped for equipped in self._slots.values()):
            return False
        if not math.isfinite(now) or now < self.ready_at:
            return False
        mana = self.available_mana(now)
        if mana < plan.mana_cost:
            return False
        self._mana = mana - plan.mana_cost
        self._last_spend = now
        self.ready_at = now + plan.cooldown
        return True

    def wire(self) -> dict:
        return {slot: self._slots[slot].wire() if slot in self._slots else None for slot in SLOTS}
