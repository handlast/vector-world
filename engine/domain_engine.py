"""Universal Domain / Reality Marble / Ghost Domain Engine.

A scene- and franchise-agnostic rule system unifying diverse supernatural domain mechanics:
- Jujutsu Kaisen (领域展开): Refinement tug-of-war, Closed vs Open Barrier exterior shatter,
  pointwise Sure-Hit neutralization, actual activation timestamps, Cursed Technique Burnout,
  and Open-Domain Dust-Fuel -> Thermobaric Fuga detonation.
- Fate (固有结界 / Reality Marble, e.g. Unlimited Blade Works): World overwrite, continuous
  World Counter-Force (世界抑止力) decay, weapon-field barrage.
- 神秘复苏 (鬼域 / Ghost Domain): Multi-layer Tier suppression (higher tier >= +2 instantly
  swallows lower-tier domains; local space-distortion & rule pressure).
"""

from __future__ import annotations

import math
import body_links
from domain_shell_contact import ACTOR_POINT_HEIGHT
import combat_feel
from collections import deque
from dataclasses import dataclass, field, replace

import mahoraga_adaptation as adaptation
from shrine_vector_field import ShrineVectorField, cut_visual_sample, dust_visual_sample, shatter_visual_sample
import scene_destruction
import sound_fx


VOID_CLASH_STUN_SECONDS = 0.0  # Compatibility audit key: no unconditional hard stun.
_SURE_HIT_INTERVAL = 0.65
_EPSILON = 1e-9
def void_controlled(actor) -> bool:
    return bool(getattr(actor, "_void_lock_sources", None))


_SCENE_FURNACE_MIN_RADIUS = 150.0
_SCENE_FURNACE_TERRAIN_SPEED = 55.0
_SCENE_FURNACE_SHOCKWAVE_DISTANCE = 100.0
_SCENE_FURNACE_SHOCKWAVE_SPEED = 80.0
_SCENE_FURNACE_VAPORIZE_SIZE = 25.0


def _is_scene_scale_furnace(dom) -> bool:
    return float(dom.spec.radius) >= _SCENE_FURNACE_MIN_RADIUS


def furnace_radius(dom) -> float:
    if _is_scene_scale_furnace(dom):
        return float(dom.spec.radius)
    # Game tuning: a paid pressure burst reaches past the 42-unit slicing
    # field to the next courtyard. Neither constant is a measurement in metres.
    return float(dom.spec.radius) * (12.0/7.0)


def furnace_distance_falloff(distance: float, core_radius: float, shockwave_distance: float, base_damage: float) -> tuple[float, float, float]:
    """Monotonic distance-falloff (damage, poise_damage, knockback_speed): closer = higher."""
    d = max(0.0, float(distance))
    core_r = max(1e-6, float(core_radius))
    sw_d = max(0.0, float(shockwave_distance))
    max_r = core_r + sw_d
    if d > max_r + 1e-6:
        return 0.0, 0.0, 0.0
    if d <= core_r:
        t = d / core_r
        dmg = base_damage * (1.0 - 0.50 * t)
        poise = 200.0 - 80.0 * t
        kb = 22.0 - 10.0 * t
        return dmg, poise, kb
    s = (d - core_r) / max(1e-6, sw_d)
    dmg = base_damage * (0.45 - 0.30 * s)
    poise = 110.0 - 70.0 * s
    kb = 12.0 - 8.0 * s
    return dmg, poise, kb


@dataclass
class _FurnaceWave:
    owner_id: str
    faction: str
    center: tuple[float, float, float]
    core_radius: float
    terrain_speed: float
    shockwave_distance: float
    shockwave_speed: float
    current_radius: float = 0.0
    hit_actors: set[str] = field(default_factory=set)


_FURNACE_WINDUP = 0.90
_FURNACE_FUEL_COST = 100.0
_FUEL_PER_PULVERIZED_VECTOR = 1.0
GOJO_SHRINE_RCT_PER_SECOND = 16.0
FALLING_BLOSSOM_DURATION = 8.0
FALLING_BLOSSOM_COOLDOWN = 12.0
FALLING_BLOSSOM_DAMAGE_MULT = 0.28
_RECOVERY_BASE_HP_COST = 55.0
_RECOVERY_HP_PER_STRAIN = 35.0


@dataclass(frozen=True)
class DomainResourceProfile:
    """Domain reserve is separate from the optional projectile-loadout budget."""

    mode: str
    maximum: float | None
    domain_cost: float
    recovery_cost: float
    max_recovery_strain: int = 3
    regen_per_second: float = 0.0


_DOMAIN_RESOURCES = {
    "yuta_okkotsu": DomainResourceProfile("finite", 1200., 210., 80., regen_per_second=12.),
    "gojo_satoru": DomainResourceProfile("effective_infinite", None, 210.0, 80.0),
    "ryomen_sukuna": DomainResourceProfile("finite", 1000.0, 210.0, 80.0, regen_per_second=12.0),
}


@dataclass(frozen=True)
class DomainSpec:
    domain_id: str
    display_name: str
    domain_type: str             # "closed_barrier" | "open_barrier" | "reality_marble" | "ghost_domain"
    tier: int = 3                # 1..6 (Ghost Domain layer / ontological rank)
    refinement: float = 80.0     # 0..100 (JJK domain polish / tug-of-war power)
    radius: float = 28.0
    duration: float = 12.0
    barrier_hp: float = 420.0
    sure_hit_effect: str = "endless_slash"  # "info_overload" | "endless_slash" | "sword_barrage" | "ghost_suppression"
    sure_hit_dps: float = 42.0
    tint_rgb: tuple[int, int, int] = (30, 12, 48)
    burnout_seconds: float = 16.0
    maintain_hp: float = 420.0
    outer_resistance: float = 1.0
    inner_resistance: float = 1.0
    shell_pressure_dps: float = 0.0
    form: str = "standard"
    sure_hit_phenomenon: str = ""


@dataclass
class ActiveDomainInstance:
    spec: DomainSpec
    owner_id: str
    faction: str
    center: tuple[float, float, float]
    remaining: float
    barrier_hp: float
    max_barrier_hp: float
    clashing: bool = False
    dust_fuel: float = 0.0       # Accumulated pulverized building dust (for Thermobaric Fuga!)
    fuga_detonated: bool = False
    furnace_target: str | None = None
    furnace_cast_id: str | None = None
    furnace_cast_seq: int = 0
    furnace_release_at: float = 0.0
    furnace_retry_at: float = 0.0
    furnace_ground_y: float | None = None
    terrain_field: ShrineVectorField | None = None
    last_environment_cut: dict | None = None
    tick_accum: float = 0.0
    maintain_hp: float = 420.0
    max_maintain_hp: float = 420.0
    opened_at: float = 0.0
    applied_until: float = 0.0
    last_contact_at: dict[str, float] = field(default_factory=dict)
    adaptation_exposure: adaptation.AdaptationExposure = field(default_factory=adaptation.AdaptationExposure)
    shell_break_point: tuple[float, float, float] | None = None


@dataclass
class _VisualDomain:
    """Compatibility payload for legacy draw/tick readers, not a skill owner."""
    kind: str
    center: tuple[float, float, float]
    remaining: float
    duration: float
    radius: float
    owner_id: str
    power_multiplier: float = 1.35
    tick_timer: float = 0.0
    visual_only: bool = True


@dataclass
class DomainClashState:
    domain_a_owner: str
    domain_b_owner: str
    balance: float = 0.0         # -1.0 (B wins) .. +1.0 (A wins)
    elapsed: float = 0.0
    reason: str = ""


# Built-in Universal Domain Library (JJK + Fate + 神秘复苏 + extensible for mods!)
BUILTIN_DOMAINS: dict[str, DomainSpec] = {
    "authentic_mutual_love": DomainSpec(
        domain_id="authentic_mutual_love", display_name="真贋相愛", domain_type="closed_barrier",
        tier=4, refinement=95., radius=24., duration=15., barrier_hp=480.,
        sure_hit_effect="jacobs_ladder", sure_hit_dps=49., tint_rgb=(64, 27, 51),
        sure_hit_phenomenon="jacobs_ladder",
    ),
    "unlimited_void": DomainSpec(
        domain_id="unlimited_void",
        display_name="无量空处",
        domain_type="closed_barrier",
        tier=4,
        refinement=98.0,
        radius=26.0,
        duration=11.0,
        barrier_hp=460.0,
        sure_hit_effect="info_overload",
        sure_hit_dps=48.0,
        tint_rgb=(14, 24, 62),
        sure_hit_phenomenon="domain_void",
    ),
    "malevolent_shrine": DomainSpec(
        domain_id="malevolent_shrine",
        display_name="伏魔御厨子",
        domain_type="open_barrier",
        tier=4,
        refinement=98.0,
        radius=42.0,
        duration=12.5,
        barrier_hp=520.0,
        shell_pressure_dps=62.0,
        sure_hit_effect="endless_slash",
        sure_hit_dps=50.0,
        tint_rgb=(58, 10, 16),
        sure_hit_phenomenon="adaptive_cut",
    ),
    "unlimited_blade_works": DomainSpec(
        domain_id="unlimited_blade_works",
        display_name="无限剑制",
        domain_type="reality_marble",
        tier=3,
        refinement=86.0,
        radius=34.0,
        duration=10.5,
        barrier_hp=380.0,
        sure_hit_effect="sword_barrage",
        sure_hit_dps=44.0,
        tint_rgb=(56, 26, 12),
    ),
    "ghost_domain_crimson": DomainSpec(
        domain_id="ghost_domain_crimson",
        display_name="五层鬼域·猩红重启",
        domain_type="ghost_domain",
        tier=5,
        refinement=90.0,
        radius=38.0,
        duration=13.0,
        barrier_hp=500.0,
        sure_hit_effect="ghost_suppression",
        sure_hit_dps=46.0,
        tint_rgb=(46, 6, 12),
    ),
    "abyss_cathedral": DomainSpec(
        domain_id="abyss_cathedral",
        display_name="深渊圣堂领域",
        domain_type="closed_barrier",
        tier=3,
        refinement=82.0,
        radius=30.0,
        duration=11.0,
        barrier_hp=410.0,
        sure_hit_effect="sword_barrage",
        sure_hit_dps=40.0,
        tint_rgb=(28, 12, 52),
    ),
}

PRESET_DOMAIN_MAP: dict[str, str] = {
    "gojo_satoru": "unlimited_void",
    "yuta_okkotsu": "authentic_mutual_love",
    "ryomen_sukuna": "malevolent_shrine",
    "sukuna_vessel": "malevolent_shrine",
    "merlin_archmage": "unlimited_blade_works",
    "abyss_seraph": "abyss_cathedral",
    "mirror_phantom": "ghost_domain_crimson",
}


def register_domain(spec: DomainSpec, *, preset: str | None = None):
    """Register any custom DomainSpec (JJK, Reality Marble, Ghost Domain, or mod)."""
    BUILTIN_DOMAINS[spec.domain_id] = spec
    if preset:
        PRESET_DOMAIN_MAP[preset] = spec.domain_id


def get_actor_domain_spec(actor, game=None) -> DomainSpec | None:
    custom_id = getattr(actor, "domain_id", "")
    mapped = PRESET_DOMAIN_MAP.get(getattr(actor, "preset", ""))
    spec = BUILTIN_DOMAINS.get(custom_id) or BUILTIN_DOMAINS.get(mapped)
    scene = getattr(game, "scene_blueprint", None)
    radius = getattr(scene, "shrine_radius_metres", None)
    if spec and spec.domain_id == "malevolent_shrine" and radius is not None:
        return replace(spec, radius=radius)
    return spec


@dataclass(frozen=True)
class BarrierForm:
    radius_scale: float
    outer_scale: float
    inner_scale: float


# Skill designs modify geometry/resistance, never alter the spell's ID or who owns it.
BARRIER_FORMS = {
    "standard": BarrierForm(1.0, 1.0, 1.0),
    "inverted": BarrierForm(1.0, 1.6, 0.55),
    "compact": BarrierForm(0.55, 2.1, 0.70),
}


def with_barrier_form(spec: DomainSpec, form: str) -> DomainSpec:
    if spec.form == form:
        return spec
    variant = BARRIER_FORMS.get(form)
    if variant is None or spec.form != "standard" or (form != "standard" and spec.domain_type != "closed_barrier"):
        raise ValueError("unsupported barrier form")
    return replace(
        spec, form=form, radius=spec.radius * variant.radius_scale,
        outer_resistance=spec.outer_resistance * variant.outer_scale,
        inner_resistance=spec.inner_resistance * variant.inner_scale,
    )


def _actor_point(actor) -> tuple[float, float, float]:
    x, z = actor.anchor
    return float(x), float(getattr(actor, "base_y", 0.0)) + ACTOR_POINT_HEIGHT, float(z)


def _contains(domain: ActiveDomainInstance, point: tuple[float, float, float]) -> bool:
    return math.dist(domain.center, point) < domain.spec.radius


def _overlaps(a: ActiveDomainInstance, b: ActiveDomainInstance) -> bool:
    return math.dist(a.center, b.center) < a.spec.radius + b.spec.radius


def _covered_shell(open_field: ActiveDomainInstance, closed_field: ActiveDomainInstance):
    """Return exact fraction of a spherical shell inside an open field, and a sampled contact point."""
    d = math.dist(closed_field.center, open_field.center)
    shell_radius, field_radius = closed_field.spec.radius, open_field.spec.radius
    if shell_radius <= _EPSILON or field_radius <= _EPSILON:
        return 0.0, None
    if d <= _EPSILON:
        if field_radius <= shell_radius:
            return 0.0, None
        return 1.0, (closed_field.center[0] + shell_radius, *closed_field.center[1:])
    cap_height = 1.0 - (shell_radius**2 + d**2 - field_radius**2) / (2.0 * shell_radius * d)
    fraction = max(0.0, min(1.0, cap_height * 0.5))
    if fraction <= _EPSILON:
        return 0.0, None
    point = tuple(c + (p - c) * shell_radius / d for c, p in zip(closed_field.center, open_field.center))
    return fraction, point


class DomainManager:
    """Authoritative geometry, competing sure-hits, and two independent collapse resources."""

    def __init__(self):
        self.active: dict[str, ActiveDomainInstance] = {}
        self.clash: DomainClashState | None = None
        self.events: list[str] = []
        self.domain_events: deque[dict] = deque(maxlen=48)
        self.event_sequence = 0
        self._shell_event_at: dict[tuple[str, str], float] = {}
        self._sim_time = 0.0
        self._locked_targets = {}
        self._opening_credits: dict[tuple[str, str], float] = {}
        self._furnace_waves: list[_FurnaceWave] = []

    def reset(self):
        for a in self._locked_targets.values():
            a._void_lock_sources.clear()
        self._locked_targets.clear()
        self.active.clear()
        self.clash = None
        self.events.clear()
        self.domain_events.clear()
        self._shell_event_at.clear()
        self._opening_credits.clear()
        self._furnace_waves.clear()
        self._sim_time = 0.0

    def _now(self, game) -> float:
        return max(self._sim_time, float(getattr(game, "elapsed", 0.0)))

    def _record(self, kind, at, owner, *, target=None, point=None, reason="", coverage=None):
        self.event_sequence += 1
        self.domain_events.append({
            "seq": self.event_sequence, "kind": kind, "at": round(float(at), 6),
            "owner": owner, "target": target,
            "point": [round(float(v), 4) for v in point] if point is not None else None,
            "reason": reason,
            **(coverage or {}),
        })

    def _emit(self, game, text: str):
        self.events.append(text)
        if len(self.events) > 24:
            self.events.pop(0)
        vre = getattr(game, "vector_rule_engine", None)
        if vre is not None and hasattr(vre, "record_rule"):
            if "对拼" in text or "对冲" in text:
                rid = "R64"
            elif "熔断" in text:
                rid = "R67"
            elif "反转" in text:
                rid = "R68"
            elif "压制" in text:
                rid = "R65"
            elif "灶" in text or "FUGA" in text.upper():
                rid = "R76"
            else:
                rid = "R61"
            vre.record_rule(
                rid,
                text[:48],
                outcome="domain",
                elapsed=float(getattr(game, "elapsed", 0.0)),
                cooldown=0.4,
            )
        if game is not None and hasattr(game, "_set_message"):
            game._set_message(text)

    def _actors(self, game):
        roster = getattr(game, "roster", None)
        return getattr(roster, "actors", {})

    def _publish_visual_domain(self, game, dom: ActiveDomainInstance):
        if not hasattr(game, "active_domains"):
            return
        # Some repo-root tools import an older shadow module, whose legacy
        # field ticker applies combat regardless of visual_only. Never feed
        # authoritative domains to a ticker that cannot keep them render-only.
        import skill_runtime
        if "visual_only" not in getattr(skill_runtime.DomainExpansionField, "__dataclass_fields__", {}):
            return
        self._remove_visual(game, dom)
        game.active_domains.append(_VisualDomain(
            dom.spec.domain_id, dom.center, dom.remaining,
            dom.spec.duration, dom.spec.radius, dom.owner_id,
        ))

    @staticmethod
    def _remove_visual(game, dom):
        if hasattr(game, "active_domains"):
            game.active_domains[:] = [
                visual for visual in game.active_domains
                if not (visual.kind == dom.spec.domain_id and getattr(visual, "owner_id", "") == dom.owner_id)
            ]

    @staticmethod
    def _resource_profile(actor) -> DomainResourceProfile | None:
        return _DOMAIN_RESOURCES.get(getattr(actor, "preset", ""))

    @staticmethod
    def _reserve(actor, profile: DomainResourceProfile) -> float | None:
        if profile.maximum is None:
            return None  # use JSON null, never Infinity on the wire
        return max(0.0, profile.maximum - float(getattr(actor, "_domain_energy_spent", 0.0)))

    @staticmethod
    def _spend(actor, profile: DomainResourceProfile | None, amount: float):
        if profile is not None and profile.maximum is not None:
            actor._domain_energy_spent = float(getattr(actor, "_domain_energy_spent", 0.0)) + amount

    def _regen_rate(self, actor, profile):
        if (not profile or profile.maximum is None or not actor.alive
                or actor.identifier in self.active or getattr(actor, "_domain_energy_spent", 0.) <= 0.):
            return 0.
        return profile.regen_per_second

    def _expand_reason(self, actor, *, rehearsal=False) -> str | None:
        if not actor.alive:
            return "unavailable"
        if getattr(actor, "_void_lock_sources", None):
            return "void_exposure"
        if get_actor_domain_spec(actor) is None:
            return "no_domain"
        if actor.identifier in self.active:
            return "active"
        if rehearsal:
            return None  # explicit server-side staging only
        if float(getattr(actor, "domain_burnout", 0.0)) > 0:
            return "ct_burnout"
        profile = self._resource_profile(actor)
        reserve = self._reserve(actor, profile) if profile else None
        if reserve is not None and reserve < profile.domain_cost:
            return "insufficient_energy"
        return None

    def can_expand(self, actor) -> bool:
        return self._expand_reason(actor) is None

    def activate_falling_blossom(self, game, actor, *, duration: float = FALLING_BLOSSOM_DURATION) -> bool:
        """Anti-domain Big Three Families secret technique (落花之情):
        usable even during CT burnout or domain clash; wraps caster in auto-counter cursed energy."""
        if actor is None or not actor.alive or void_controlled(actor):
            return False
        actor.falling_blossom_remaining = max(float(getattr(actor, "falling_blossom_remaining", 0.0)), float(duration))
        actor._fbe_cooldown = FALLING_BLOSSOM_COOLDOWN
        self._record(
            "falling_blossom",
            self._sim_time,
            actor.identifier,
            point=_actor_point(actor),
        )
        self._emit(game, f"{getattr(actor, 'name', '五条悟')} · 落花之情（自动咒力反斩领域必中！）")
        return True

    def _force_recover_reason(self, actor) -> str | None:
        if not actor.alive:
            return "unavailable"
        profile = self._resource_profile(actor)
        if profile is None or get_actor_domain_spec(actor) is None:
            return "recovery_unavailable"
        if getattr(actor, "_void_lock_sources", None):
            return "void_exposure"
        if actor.identifier in self.active:
            return "active"
        if float(getattr(actor, "domain_burnout", 0.0)) <= 0:
            return "no_burnout"
        strain = int(getattr(actor, "_domain_recovery_strain", 0))
        if strain >= profile.max_recovery_strain:
            return "recovery_strain_limit"
        reserve = self._reserve(actor, profile)
        if reserve is not None and reserve < profile.recovery_cost:
            return "insufficient_energy"
        if float(actor.hp) <= self._recovery_hp_cost(strain):
            return "insufficient_hp"
        return None

    @staticmethod
    def _recovery_hp_cost(strain: int) -> float:
        return _RECOVERY_BASE_HP_COST + _RECOVERY_HP_PER_STRAIN * strain

    def actor_status(self, actor, game=None) -> dict:
        """Authoritative HUD projection; status queries do not allocate or spend."""
        profile = self._resource_profile(actor)
        burnout = max(0.0, float(getattr(actor, "domain_burnout", 0.0)))
        strain = int(getattr(actor, "_domain_recovery_strain", 0))
        expand_reason = self._expand_reason(actor)
        recovery_reason = self._force_recover_reason(actor)
        active = self.active.get(actor.identifier)
        return {
            "state": {"active": "active", "ct_burnout": "burnout"}.get(
                expand_reason, "ready" if expand_reason is None else "unavailable"
            ),
            "can_expand": expand_reason is None,
            "counter_reason": self.counter_reason(actor, game),
            "expand_reason": expand_reason,
            "active_remaining": max(0.0, active.remaining) if active is not None else 0.0,
            "furnace": self._furnace_status(active),
            "burnout_remaining": burnout,
            "energy": None if profile is None else {
                "mode": profile.mode,
                "current": self._reserve(actor, profile),
                "maximum": profile.maximum,
                "domain_cost": profile.domain_cost,
                "recovery_cost": profile.recovery_cost,
                "regen_per_second": self._regen_rate(actor, profile) if not burnout else 0.,
            },
            "recovery_strain": strain,
            "max_recovery_strain": profile.max_recovery_strain if profile else 0,
            "can_force_recover": recovery_reason is None,
            "force_recover_reason": recovery_reason,
            "next_recovery_hp_cost": (
                self._recovery_hp_cost(strain) if profile and strain < profile.max_recovery_strain else None
            ),
        }

    def force_recover(self, game, actor) -> dict:
        """Clear a real burnout in exchange for persistent strain and current HP."""
        reason = self._force_recover_reason(actor)
        if reason is not None:
            return {"ok": False, "reason": reason}
        profile = self._resource_profile(actor)
        strain = int(getattr(actor, "_domain_recovery_strain", 0))
        hp_cost = self._recovery_hp_cost(strain)
        self._spend(actor, profile, profile.recovery_cost)
        actor.hp -= hp_cost
        actor.domain_burnout = 0.0
        actor._domain_recovery_strain = strain + 1
        self._record("force_recovery", self._now(game), actor.identifier, point=_actor_point(actor),
                     reason="technique_strain")
        return {"ok": True, "actor": actor.identifier, "burnout_cleared": True,
                "hp_cost": hp_cost, "recovery_strain": actor._domain_recovery_strain}

    def counter_reason(self, actor, game=None):
        """HUD reason only while an opposing domain is actually present."""
        if not self.active or get_actor_domain_spec(actor) is None:
            return None
        from boss_ai import are_factions_hostile
        if not any(d.owner_id != actor.identifier and
                   are_factions_hostile(getattr(actor,"faction","hostile"),d.faction)
                   for d in self.active.values()):
            return None
        if actor.identifier in self.active:
            return None if self.active[actor.identifier].clashing else "out_of_range"
        reason = self._expand_reason(actor)
        if reason:
            return reason
        if not self.overlaps_hostile_field(actor, game):
            return "out_of_range"
        if getattr(actor, "_player_controlled", False):
            return "manual"
        if getattr(actor,"frozen",False) or getattr(actor,"time_lock_remaining",0.)>0.:
            return "locked"
        if getattr(actor,"stagger_remaining",0.)>0.:
            return "staggered"
        return None

    def overlaps_hostile_field(self, actor, game=None) -> bool:
        from boss_ai import are_factions_hostile

        spec = get_actor_domain_spec(actor, game)
        if spec is None:
            return False
        origin = _actor_point(actor)
        faction = getattr(actor, "faction", "hostile")
        return any(are_factions_hostile(faction, dom.faction)
                   and math.dist(origin, dom.center) < spec.radius + dom.spec.radius
                   for dom in self.active.values())

    @staticmethod
    def _competitors(a, b) -> bool:
        from boss_ai import are_factions_hostile

        return a.owner_id != b.owner_id and are_factions_hostile(a.faction, b.faction) and _overlaps(a, b)

    def _choose_pairs(self):
        domains = sorted(self.active.values(), key=lambda d: d.owner_id)
        return [(a, b) for i, a in enumerate(domains) for b in domains[i + 1:] if self._competitors(a, b)]

    def _refresh_clash(self, game, at):
        pairs = self._choose_pairs()
        contested = {dom.owner_id for pair in pairs for dom in pair}
        actors = self._actors(game)
        for dom in self.active.values():
            dom.clashing = dom.owner_id in contested
            if dom.clashing:
                self._cancel_furnace(dom, at, "clash")
            if dom.clashing and dom.owner_id in actors:
                actors[dom.owner_id].domain_clashed = True
        if not pairs:
            self.clash = None
            return
        # Legacy HUD reports one stable pair; pointwise adjudication still sees every field.
        pair = next((pair for pair in pairs
                     if self.clash is not None and tuple(d.owner_id for d in pair)
                     == (self.clash.domain_a_owner, self.clash.domain_b_owner)), pairs[0])
        a, b = pair
        identifiers = a.owner_id, b.owner_id
        if self.clash is None or identifiers != (self.clash.domain_a_owner, self.clash.domain_b_owner):
            self.clash = DomainClashState(*identifiers)
            d = math.dist(a.center, b.center)
            along = (max(0.0, d - b.spec.radius) + min(d, a.spec.radius)) * 0.5
            point = (tuple(x + (y - x) * along / d for x, y in zip(a.center, b.center))
                     if d > _EPSILON else a.center)
            self._record("clash_start", at, a.owner_id, target=b.owner_id, point=point, reason="overlap")
            self._emit(game, f"DOMAIN CLASH! {a.spec.display_name} VS {b.spec.display_name}")
        self.clash.elapsed = max(0.0, at - max(a.opened_at, b.opened_at))
        self.clash.balance = self._integrity(a) - self._integrity(b)

    @staticmethod
    def _integrity(dom):
        shell = max(0.0, dom.barrier_hp / max(1.0, dom.max_barrier_hp))
        caster = max(0.0, dom.maintain_hp / max(1.0, dom.max_maintain_hp))
        return min(shell, caster) if dom.spec.domain_type == "closed_barrier" else caster

    def expand(self, game, owner, spec: DomainSpec | None = None, *, timing_edge: float = 0.0,
               _is_counter: bool = False, form: str = "standard",
               rehearsal: bool = False) -> ActiveDomainInstance | None:
        """Open at actual simulation time. Legacy timing_edge is accepted but never adjudicates."""
        spec = spec or get_actor_domain_spec(owner, game)
        if spec is None or self._expand_reason(owner, rehearsal=rehearsal) is not None:
            return None
        if form != "standard":
            spec = with_barrier_form(spec, form)
        # A valid attempted cast is paid even if a dominant rival collapses it
        # or a first sure-hit interrupts it before registration.
        if not rehearsal and (profile := self._resource_profile(owner)) is not None:
            self._spend(owner, profile, profile.domain_cost)
        # Reactive counters are evaluated at the PREVIOUS simulation boundary,
        # before the new step integrates any exposure. Never back-date a manual
        # late cast; those flush their real elapsed tail as before.
        at = self._sim_time if _is_counter else self._now(game)
        self._sim_time = at
        inst = ActiveDomainInstance(
            spec, owner.identifier, getattr(owner, "faction", "hostile"), _actor_point(owner),
            spec.duration, spec.barrier_hp, spec.barrier_hp, maintain_hp=spec.maintain_hp,
            max_maintain_hp=spec.maintain_hp, opened_at=at, applied_until=at,
        )
        rivals = sorted((d for d in self.active.values() if self._competitors(inst, d)),
                        key=lambda d: (-d.spec.tier, d.owner_id))
        if rivals and rivals[0].spec.tier >= spec.tier + 2:
            owner.domain_burnout = spec.burnout_seconds
            self._record("collapse", at, inst.owner_id, target=rivals[0].owner_id,
                         point=inst.center, reason="tier_suppression")
            self._emit(game, f"展开失败！{spec.display_name} 被 {rivals[0].spec.display_name} 层数压制！")
            return None
        for rival in rivals:
            if spec.tier >= rival.spec.tier + 2:
                self._collapse_domain(game, rival, "tier_suppression", at, winner=inst.owner_id)
                continue
            lead = at - rival.opened_at
            if lead <= _EPSILON or not _contains(rival, inst.center):
                continue
            if any(self._competitors(rival, other) and _contains(other, inst.center)
                   for other in self.active.values()):
                continue
            # Flush only an as-yet unpaid tail. Earlier regular ticks must not be paid twice.
            # This is a missed-rival coverage event, not a hard-coded per-skill stun.
            exposure = min(lead, max(0.0, at - rival.applied_until))
            already_hit = math.isclose(rival.last_contact_at.get(inst.owner_id, -math.inf),
                                       rival.applied_until, abs_tol=_EPSILON, rel_tol=0.0)
            if exposure > _EPSILON and rival.spec.sure_hit_dps > 0.0:
                already_hit |= self._apply_sure_hit(game, rival, owner, exposure, at)
                self._opening_credits[(rival.owner_id, inst.owner_id)] = at
            if already_hit:
                self._record("opening_hit", at, rival.owner_id, target=inst.owner_id,
                             point=inst.center, reason="unopposed_activation")
                if not owner.alive or getattr(owner, "_void_lock_sources", None):
                    return None
        self.active[owner.identifier] = inst
        self._publish_visual_domain(game, inst)
        self._refresh_clash(game, at)
        self._prune_void_locks()
        sound_fx.play("domain")
        if not inst.clashing:
            self._emit(game, f"领域展开 · {spec.display_name} ({spec.domain_type.upper()} Lv.{spec.tier})")
        return inst

    def _collapse_domain(self, game, dom, reason, at, *, winner=None, point=None, cause=None):
        self._cancel_furnace(dom, at, reason)
        self.active.pop(dom.owner_id, None)
        self._prune_void_locks()
        self._remove_visual(game, dom)
        self._shell_event_at = {pair: t for pair, t in self._shell_event_at.items() if dom.owner_id not in pair}
        self._opening_credits = {pair: t for pair, t in self._opening_credits.items() if dom.owner_id not in pair}
        owner = self._actors(game).get(dom.owner_id)
        if owner is not None:
            owner.domain_burnout = max(float(getattr(owner, "domain_burnout", 0.0)), dom.spec.burnout_seconds)
        # Mutual is an outcome, not the reason this particular field broke.
        # Keep the old outcome while distinguishing expiry from a forced break.
        ending = {"cause": cause} if cause else {}
        # A compacted barrier can open and break between two displayed frames.
        # Its last authoritative geometry survives even if the live field did not.
        if dom.spec.domain_type == "closed_barrier" and (cause or reason) != "expired":
            ending.update(shell_id=dom.spec.domain_id, shell_type=dom.spec.domain_type, shell_center=[round(float(x), 4) for x in dom.center],
                          shell_radius=dom.spec.radius, shell_opened_at=dom.opened_at)
        self._record("collapse", at, dom.owner_id, target=winner, point=point or dom.center,
                     reason=reason, coverage=ending)
        vre = getattr(game, "vector_rule_engine", None)
        if vre is not None and hasattr(vre, "record_rule"):
            vre.record_rule("R78", f"领域结界破碎·碎片离心飞散 ({dom.spec.display_name})",
                            outcome="domain", dom=2.2, elapsed=at, cooldown=0.2)
        self._emit(game, f"{dom.spec.display_name} 领域崩解：{reason}，术式熔断")

    def shrink_domain(self, game, actor) -> bool:
        """Actively compress a closed domain into compact ('basketball') form mid-clash,
        or expand directly in compact form to resist Malevolent Shrine's external slashes."""
        if actor is None or not getattr(actor, "alive", False):
            return False
        at = float(getattr(game, "elapsed", 0.0))
        dom = self.active.get(actor.identifier)
        if dom is None:
            if not self.can_expand(actor):
                return False
            return self.expand(game, actor, form="compact") is not None
        if dom.spec.domain_type != "closed_barrier":
            return False
        if getattr(dom.spec, 'form', 'standard') == "compact":
            return True
        base_spec = get_actor_domain_spec(actor)
        if base_spec is None:
            return False
        compact_spec = with_barrier_form(base_spec, "compact")
        ratio = dom.barrier_hp / max(1.0, dom.max_barrier_hp)
        dom.spec = compact_spec
        dom.max_barrier_hp = compact_spec.barrier_hp
        dom.barrier_hp = min(dom.max_barrier_hp, max(dom.barrier_hp, dom.max_barrier_hp * max(0.55, ratio)))
        self._record("expand", at, dom.owner_id, point=dom.center, reason="compact_shrink")
        feel = getattr(game, "combat_feel", None)
        if feel is not None:
            pt = _actor_point(actor)
            if hasattr(feel, "spawn_text"):
                feel.spawn_text((pt[0], pt[1] + 2.8, pt[2]), "无量空处 · 缩域 (抗斩×2.1)!", "#5cf4ff", duration=1.25)
            if hasattr(feel, "spawn_shock_ring"):
                feel.spawn_shock_ring(pt, max_radius=11.0, color="#5cf4ff", duration=0.48)
            if hasattr(feel, "trigger_hitstop"):
                feel.trigger_hitstop(0.05, kind="impact")
        self._emit(game, f"{compact_spec.display_name} 主动缩域：结界压缩，外部抗斩×2.1")
        return True

    def notify_owner_damaged(self, game, owner_id: str, damage: float):
        """Submitted health damage strains the caster, not their shell. Collapse is batched."""
        dom = self.active.get(owner_id)
        if dom is not None and math.isfinite(damage) and damage > 0.0:
            dom.maintain_hp = max(0.0, dom.maintain_hp - float(damage))

    def apply_shell_damage(self, owner_id, source_point, impact_point, damage) -> float:
        """Apply a verified contact on a closed shell using the source side's resistance."""
        dom = self.active.get(owner_id)
        if dom is None or dom.spec.domain_type != "closed_barrier" or damage <= 0 or not math.isfinite(damage):
            return 0.0
        radius = dom.spec.radius
        if not math.isclose(math.dist(dom.center, impact_point), radius, abs_tol=1e-5):
            return 0.0
        resistance = dom.spec.inner_resistance if _contains(dom, source_point) else dom.spec.outer_resistance
        amount = min(dom.barrier_hp, damage / max(resistance, _EPSILON))
        dom.barrier_hp -= amount
        # A direct strike (including an adapted blade) happens between domain
        # ticks. Preserve its terminal point until the batched loss is emitted.
        if amount > 0.0 and dom.barrier_hp <= _EPSILON:
            dom.shell_break_point = tuple(impact_point)
        return amount

    def _prune_void_locks(self):
        # Exposure is source-specific, never a generic freeze timer. Do not clear
        # controls from another field or restore unrelated stun when one ends.
        from boss_ai import are_factions_hostile
        for key, actor in tuple(self._locked_targets.items()):
            point = _actor_point(actor)
            for source, prior in tuple(actor._void_lock_sources.items()):
                if (self.active.get(source) is not prior or not actor.alive
                        or not getattr(actor, "roster_visible", True) or not _contains(prior, point)
                        or prior.maintain_hp<=_EPSILON or prior.barrier_hp<=_EPSILON
                        or not are_factions_hostile(prior.faction,getattr(actor,"faction","hostile"))
                        or "domain_void" in getattr(actor, "adaptation_immune", ())
                        or any(self._competitors(prior,r) and _contains(r,point) for r in self.active.values())):
                    del actor._void_lock_sources[source]
            if not actor._void_lock_sources:
                del self._locked_targets[key]

    def _lock_void(self, dom, actor):
        if not hasattr(actor, "_void_lock_sources"):
            actor._void_lock_sources = {}
        # A committed parry is still a voluntary response. Otherwise its
        # frozen timer can reduce incoming damage and riposte during exposure.
        if not actor._void_lock_sources and getattr(actor, "_tactical_active_timer", 0.) > 0.:
            actor._active_counter = None
            actor._tactical_active_timer = 0.
            actor._tactical_state = "neutral"
            actor._tactical_tag = ""
        actor._traverse_drive = 0.
        actor._void_lock_sources[dom.owner_id] = dom
        self._locked_targets[actor.identifier] = actor
        actor.ai_pending_skill = ""; actor.ai_telegraph = 0.
        actor._committed_ai_target = None

    def _apply_sure_hit(self, game, dom, target, dt, at):
        """Apply a contact already authorized by this manager's spatial checks."""
        damage = dom.spec.sure_hit_dps * dt
        family = dom.spec.sure_hit_phenomenon
        if dom.spec.sure_hit_effect == "endless_slash" and getattr(target, "has_cursed_energy", True) is False:
            # A roster entity may explicitly opt out of cursed energy. It
            # gets ordinary 解 rather than the adaptive 捌 channel, just as
            # environmental objects use the ordinary slash path.
            family = "slash"
        resistance = (adaptation.hit_multiplier(target, family)
                      if family and hasattr(target, "adaptation_immune") else 1.0)
        if resistance <= 0.0 or not target.alive:
            return False
        damage *= resistance
        countered = (
            float(getattr(target, "falling_blossom_remaining", 0.0)) > 0.0
            and dom.spec.sure_hit_effect in ("endless_slash", "sword_barrage")
        )
        if countered:
            damage *= FALLING_BLOSSOM_DAMAGE_MULT
        before = target.hp
        if dom.spec.sure_hit_effect == "info_overload":
            self._lock_void(dom, target)
            target.vector_mode = "domain_void"
            # Control is produced by exposure, not by skill identity or a fixed clash stun.
            target.vector_control_remaining = max(float(getattr(target, "vector_control_remaining", 0.0)), dt)
        elif dom.spec.sure_hit_effect == "ghost_suppression":
            target.speed = max(0.55, target.speed * (0.96 ** (dt / _SURE_HIT_INTERVAL)))
        if hasattr(target, "apply_damage"):
            target.apply_damage(damage, poise_damage=damage * 0.5)
        elif hasattr(target, "apply_hp_damage"):
            target.apply_hp_damage(damage)
        else:
            target.hp = max(0.0, target.hp - damage)
        applied = max(0.0, before - target.hp)
        if countered and applied > _EPSILON:
            # Stamp actual mitigated contacts, before any automatic healing.
            target._blossom_counter_at = at
        combat_feel.confirm_player_hit(self._actors(game).get(dom.owner_id), target, applied)
        if dom.spec.sure_hit_effect == "endless_slash":
            body_links.record_hit(game, target, "malevolent_shrine", applied)
        if (applied > _EPSILON and target.alive and target.hp > 0.0
                and target.preset == "gojo_satoru" and dom.spec.domain_id == "malevolent_shrine"):
            from boss_ai import are_factions_hostile
            if are_factions_hostile(dom.faction, target.faction):
                # Shrine RCT offsets only this actual injury. It never restores old HP
                # when Falling Blossom leaves less damage than the RCT rate.
                recovered = min(applied, GOJO_SHRINE_RCT_PER_SECOND * dt)
                target.hp = min(target.max_hp, target.hp + recovered)
                target._domain_rct_active = recovered > _EPSILON
        if (family and target.alive and applied > _EPSILON and hasattr(target, "register_adaptation")
                and not adaptation.protected(game, target)):
            target.register_adaptation(family, exposure=dom.adaptation_exposure)
        if applied > _EPSILON or dom.spec.sure_hit_effect == "info_overload":
            dom.last_contact_at[target.identifier] = at
        self.notify_owner_damaged(game, target.identifier, applied)
        return applied > _EPSILON or dom.spec.sure_hit_effect == "info_overload"

    def _resolve_losses(self, game, at, losses, pairs):
        if not losses:
            return
        rivals = {oid: set() for oid in losses}
        for a, b in pairs:
            if a.owner_id in losses:
                rivals[a.owner_id].add(b.owner_id)
            if b.owner_id in losses:
                rivals[b.owner_id].add(a.owner_id)
        for oid, (cause, point) in sorted(losses.items()):
            dom = self.active[oid]
            simultaneous = sorted(rivals[oid] & losses.keys())
            winner = None if simultaneous else next(iter(sorted(rivals[oid])), None)
            self._collapse_domain(game, dom, "mutual" if simultaneous else cause, at,
                                  winner=winner, point=point, cause=cause if simultaneous else None)

    def _collect_losses(self, actors, shell_contacts):
        losses = {}
        for oid, dom in self.active.items():
            actor = actors.get(oid)
            if actor is None or not actor.alive:
                losses[oid] = ("owner_down", None)
            elif dom.maintain_hp <= _EPSILON:
                losses[oid] = ("caster_broken", None)
            elif dom.spec.domain_type == "closed_barrier" and dom.barrier_hp <= _EPSILON:
                losses[oid] = ("shell_broken", dom.shell_break_point or shell_contacts.get(oid))
            elif dom.remaining <= _EPSILON:
                losses[oid] = ("expired", None)
        return losses

    @staticmethod
    def _advance_falling_blossom(actors, dt):
        # This buff can outlive the last field, or be cast before one opens.
        for actor in actors:
            fbe = float(getattr(actor, "falling_blossom_remaining", 0.0))
            if fbe > 0.0:
                actor.falling_blossom_remaining = max(0.0, fbe - dt)
            fbe_cd = float(getattr(actor, "_fbe_cooldown", 0.0))
            if fbe_cd > 0.0:
                actor._fbe_cooldown = max(0.0, fbe_cd - dt)

    def update(self, game, dt: float):
        if dt <= 0.0:
            return
        import boss_ai

        if not self.active:
            self._sim_time = max(self._sim_time + dt, float(getattr(game, "elapsed", 0.0)))
        else:
            self._sim_time = max(self._sim_time + dt, float(getattr(game, "elapsed", 0.0)),
                                 max(d.opened_at for d in self.active.values()))
        at = self._sim_time
        by_id = self._actors(game)
        actors = sorted(by_id.values(), key=lambda a: a.identifier)
        for actor in actors:
            actor._domain_rct_active = False
            burnout = max(0., getattr(actor, "domain_burnout", 0.))
            if burnout:
                actor.domain_burnout = max(0., burnout - dt)
            # One simulation clock for players and AI. Don't refund an active
            # field, its burnout or any forced recovery's HP/strain cost.
            if dt > burnout and getattr(actor, "_domain_energy_spent", 0.) > 0.:
                rate = self._regen_rate(actor, self._resource_profile(actor))
                if rate:
                    debt = actor._domain_energy_spent - (dt - burnout) * rate
                    actor._domain_energy_spent = 0. if debt <= _EPSILON else debt
        self._prune_void_locks()
        if self._furnace_waves:
            self._step_furnace_waves(game, actors, dt)
        if not self.active:
            self._advance_falling_blossom(actors, dt)
            return

        pairs = self._choose_pairs()
        contacts = {}
        active_step = {}
        for dom in self.active.values():
            decay = 1.25 if dom.spec.domain_type == "reality_marble" else 1.0
            active_step[dom.owner_id] = min(dt, max(0.0, dom.remaining / decay))
            dom.remaining -= dt * decay
        for a, b in pairs:
            outer, shell = (a, b) if a.spec.domain_type == "open_barrier" else (b, a)
            if outer.spec.domain_type != "open_barrier" or shell.spec.domain_type != "closed_barrier":
                continue
            fraction, point = _covered_shell(outer, shell)
            quality = outer.spec.refinement / max(shell.spec.refinement, 1.0)
            contact_dt = min(active_step[outer.owner_id], active_step[shell.owner_id])
            damage = outer.spec.shell_pressure_dps * fraction * contact_dt * quality
            if damage > _EPSILON:
                shell.barrier_hp = max(0.0, shell.barrier_hp - damage / max(shell.spec.outer_resistance, _EPSILON))
                contacts[shell.owner_id] = point
                pair = outer.owner_id, shell.owner_id
                if at - self._shell_event_at.get(pair, -math.inf) >= 0.35:
                    self._shell_event_at[pair] = at
                    self._record("shell_hit", at, outer.owner_id, target=shell.owner_id, point=point, reason="exterior_coverage")

        # Stage hits against the fields valid at the beginning of the step, then
        # resolve every shell/caster loss together. Existing cancellation cannot
        # retroactively become damage on the same step that a rival collapses.
        domains = sorted(self.active.values(), key=lambda d: d.owner_id)
        live_at_start = {
            d.owner_id for d in domains if (d.owner_id in by_id and by_id[d.owner_id].alive)
            and d.maintain_hp > _EPSILON and active_step[d.owner_id] > _EPSILON
        }
        pulses = []
        for dom in domains:
            elapsed = min(active_step[dom.owner_id], max(0.0, at - dom.applied_until))
            start = at - elapsed
            dom.applied_until = at
            if dom.owner_id not in live_at_start or elapsed <= _EPSILON:
                continue
            for target in actors:
                if not target.alive or target.identifier == dom.owner_id or not getattr(target, "roster_visible", True):
                    continue
                if (dom.spec.sure_hit_effect != "endless_slash"
                        and not boss_ai.are_factions_hostile(dom.faction, getattr(target, "faction", "hostile"))):
                    continue
                point = _actor_point(target)
                if not _contains(dom, point) or any(self._competitors(dom, rival) and _contains(rival, point) for rival in domains):
                    continue
                already_paid = self._opening_credits.pop((dom.owner_id, target.identifier), start)
                exposure = min(elapsed, max(0.0, at - max(already_paid, start)))
                if exposure > _EPSILON:
                    pulses.append((dom, target, exposure))

        for dom, target, exposure in pulses:
            self._apply_sure_hit(game, dom, target, exposure, at)
        self._resolve_losses(game, at, self._collect_losses(by_id, contacts), pairs)
        self._refresh_clash(game, at)
        previously_contested = {field.owner_id for pair in pairs for field in pair}
        for dom in self.active.values():
            if dom.spec.sure_hit_effect != "endless_slash":
                continue
            # Neutralization is pointwise. A closed shell protects objects
            # inside it, not the entire exterior of an open-barrier Shrine.
            rivals = [r for r in domains if self._competitors(dom,r)]
            dom.tick_accum += active_step.get(dom.owner_id, 0.0)
            if dom.tick_accum + _EPSILON >= _SURE_HIT_INTERVAL:
                dom.tick_accum = max(0.0, (dom.tick_accum + _EPSILON) % _SURE_HIT_INTERVAL - _EPSILON)
                if not any(math.dist(dom.center,r.center)+dom.spec.radius <= r.spec.radius for r in rivals):
                    self._shred_for_dust(game, dom, rivals, at)
            if dom.owner_id not in previously_contested and not dom.clashing:
                self._step_furnace(game, dom, actors, at, dt)
        self._resolve_losses(game, at, self._collect_losses(by_id, contacts), self._choose_pairs())
        self._refresh_clash(game, at)
        self._prune_void_locks()
        self._advance_falling_blossom(actors, dt)
        if self.active:
            shrines = [d for d in self.active.values() if d.spec.sure_hit_effect == "endless_slash"]
            for actor in actors:
                if actor.preset == "gojo_satoru" and actor.alive:
                    # Autonomous Gojo deploys Falling Blossom Emotion when facing Malevolent Shrine
                    # during a pressured clash or right after his barrier collapses.
                    if (
                        shrines
                        and not getattr(actor, "_player_controlled", False)
                        and float(getattr(actor, "falling_blossom_remaining", 0.0)) <= 0.0
                        and float(getattr(actor, "_fbe_cooldown", 0.0)) <= 0.0
                    ):
                        gojo_dom = self.active.get(actor.identifier)
                        in_shrine = any(_contains(s, _actor_point(actor)) and s.owner_id != actor.identifier for s in shrines)
                        pressured_clash = gojo_dom is not None and gojo_dom.clashing and gojo_dom.barrier_hp < gojo_dom.max_barrier_hp * 0.72
                        if in_shrine and (gojo_dom is None or pressured_clash):
                            self.activate_falling_blossom(game, actor)


    @staticmethod
    def _shred_for_dust(game, dom, rivals, at):
        if getattr(game, "rasterizer", None) is None:
            return
        if dom.terrain_field is None:
            dom.terrain_field = ShrineVectorField(dom.center,dom.spec.radius)
        field = dom.terrain_field
        field.begin([(r.center,r.spec.radius) for r in rivals])
        hits = scene_destruction.destroy(
            game, "shred", dom.center, dom.spec.radius, strength=1.55, domain_field=field,
            # Rival shells exclude direct cuts at the field boundary. They
            # do not carry the weight of a building whose supports were cut.
            deform_ground=False, bound_outer=True,
        )
        # Fuel is actual pulverized material, never changed offsets or retired
        # old physics blocks. During a clash the furnace remains fully sealed.
        if not rivals and not dom.fuga_detonated:
            dom.dust_fuel = min(_FURNACE_FUEL_COST, dom.dust_fuel + field.pulverized * _FUEL_PER_PULVERIZED_VECTOR)
        dom.last_environment_cut = {
            "pulse": field.turn,
            "at": round(at, 4),
            "contacts": field.contacts,
            "segments": cut_visual_sample(field.accepted_cuts, excluded=field.excluded),
            "dust_samples": dust_visual_sample(field.dust_points, excluded=field.excluded),
            "shatter_samples": shatter_visual_sample(field.shatter_points, excluded=field.excluded),
            "affected": int(hits),
            "pulverized": field.pulverized,
        }

    def is_furnace_charging(self, owner_id):
        dom = self.active.get(owner_id)
        return dom is not None and dom.furnace_cast_id is not None

    @staticmethod
    def _furnace_geometry(dom):
        scene_scale = _is_scene_scale_furnace(dom)
        terrain_radius = furnace_radius(dom)
        terrain_speed = _SCENE_FURNACE_TERRAIN_SPEED if scene_scale else 30.0
        geom = {
            "radius": terrain_radius,
            "terrain_radius": terrain_radius,
            "terrain_speed": terrain_speed,
            "ground_y": dom.furnace_ground_y,
        }
        if scene_scale:
            geom["terrain_shape"] = "cylinder"
            geom["shockwave_distance"] = _SCENE_FURNACE_SHOCKWAVE_DISTANCE
            geom["shockwave_speed"] = _SCENE_FURNACE_SHOCKWAVE_SPEED
            geom["vaporize_size"] = _SCENE_FURNACE_VAPORIZE_SIZE
        return geom

    def _furnace_status(self, dom):
        if dom is None or dom.spec.sure_hit_effect != "endless_slash":
            return None
        state = ("spent" if dom.fuga_detonated else "charging" if dom.furnace_cast_id is not None
                 else "ready" if dom.dust_fuel >= _FURNACE_FUEL_COST else "collecting")
        return {
            "state": state,
            "fuel": round(dom.dust_fuel, 2),
            "clashing": bool(dom.clashing),
            "target": dom.furnace_target,
            "cast_id": dom.furnace_cast_id,
            "remaining": round(max(0.0, dom.furnace_release_at - self._sim_time), 3),
            "duration": _FURNACE_WINDUP,
            **self._furnace_geometry(dom),
        }

    @staticmethod
    def _furnace_ground(game, point):
        support = getattr(getattr(game, "collision", None), "support_height", None)
        if not callable(support):
            return None
        x, y, z = point
        height = float(support(x, y, z))
        return round(height, 4) if math.isfinite(height) and height <= y + .25 else None

    def _cancel_furnace(self, dom, at, reason):
        if dom.furnace_cast_id is not None:
            coverage = self._furnace_geometry(dom)
            if dom.furnace_cast_id:
                coverage["cast_id"] = dom.furnace_cast_id
            self._record(
                "furnace_cancel", at, dom.owner_id, target=dom.furnace_target, point=dom.center, reason=reason,
                coverage=coverage,
            )
            dom.furnace_target = None
            dom.furnace_cast_id = None
            dom.furnace_release_at = 0.0
            dom.furnace_retry_at = at + _SURE_HIT_INTERVAL

    @staticmethod
    def _furnace_enemy(dom, actor, *, radius=None):
        from boss_ai import are_factions_hostile

        # Shrine's indiscriminate cuts do not make a friendly summon an AI target
        # for Furnace. Recheck current position, faction and life, not an old ID.
        return (actor is not None and actor.identifier != dom.owner_id and actor.alive
                and getattr(actor, "roster_visible", True)
                and are_factions_hostile(dom.faction, getattr(actor, "faction", "hostile"))
                and math.dist(dom.center,_actor_point(actor)) < (dom.spec.radius if radius is None else radius))

    @staticmethod
    def _opening_seconds(target):
        # Observe actual commitment/control or the recovery penalty from a broken
        # barrier; mere proximity, faction, elapsed time and powdered terrain are
        # not an opening. No scripted opponent identity or health manipulation.
        return max(float(getattr(target, key, 0.0)) for key in (
            "ai_telegraph", "stagger_remaining", "freeze_remaining", "time_lock_remaining",
            "_tactical_recovery_open", "domain_burnout",
        ))

    @staticmethod
    def _furnace_caster_available(owner):
        return (owner is not None and owner.alive and getattr(owner, "roster_visible", True)
                and not void_controlled(owner)
                and not any(float(getattr(owner, key, 0.0)) > 0.0 for key in
                            ("freeze_remaining", "time_lock_remaining", "stagger_remaining",
                             "domain_burnout", "ai_telegraph")))

    def _begin_furnace(self, game, dom, at, target=None):
        # A manual cast commits to the fixed domain center, not a fighter.
        # The cast ID (not a made-up target ID) identifies both windups.
        dom.furnace_cast_seq += 1
        dom.furnace_cast_id = f"{dom.owner_id}:{round(dom.opened_at, 4)}:furnace:{dom.furnace_cast_seq}"
        dom.furnace_target = target
        dom.furnace_release_at = at + _FURNACE_WINDUP
        dom.furnace_ground_y = self._furnace_ground(game, dom.center)
        self._record("furnace_charge", at, dom.owner_id, target=target, point=dom.center,
                     reason="manual_ignition" if target is None else "target_open",
                     coverage={"cast_id": dom.furnace_cast_id, **self._furnace_geometry(dom)})
        self._emit(game, "灶·开：正在引燃领域粉尘" if target is None else "灶·开：锁定破绽，正在引燃领域粉尘")

    def request_player_furnace(self, game, owner):
        """Return None to use the ordinary flame; never spawn it on a busy/denied cast."""
        dom = self.active.get(owner.identifier)
        if (dom is None or dom.spec.domain_id != "malevolent_shrine" or dom.fuga_detonated
                or dom.clashing or dom.dust_fuel < _FURNACE_FUEL_COST):
            return None
        at = self._now(game)
        if (dom.furnace_cast_id is not None or at < dom.furnace_retry_at):
            return {"ok": False, "reason": "cast_busy"}
        if (self._actors(game).get(dom.owner_id) is not owner or owner.preset != "ryomen_sukuna"
                or not getattr(owner, "_player_controlled", False) or not self._furnace_caster_available(owner)):
            return {"ok": False, "reason": "caster_unavailable"}
        if (dom.remaining <= _FURNACE_WINDUP or dom.maintain_hp <= _EPSILON
                or not _contains(dom, _actor_point(owner))):
            return None
        self._begin_furnace(game, dom, at)
        return {"ok": True, "variant": "shrine_furnace", "cast_id": dom.furnace_cast_id,
                "windup": True, "phase": "windup", "windup_remaining": _FURNACE_WINDUP}

    def _step_furnace(self, game, dom, actors, at, dt):
        if dom.fuga_detonated or dom.dust_fuel < _FURNACE_FUEL_COST:
            self._cancel_furnace(dom, at, "fuel_unavailable")
            return
        owner = self._actors(game).get(dom.owner_id)
        manual = dom.furnace_cast_id is not None and dom.furnace_target is None
        if (not self._furnace_caster_available(owner)
                or bool(getattr(owner, "_player_controlled", False)) != manual
                or (manual and not _contains(dom, _actor_point(owner)))):
            self._cancel_furnace(dom, at, "caster_unavailable")
            return
        if manual:
            if at + _EPSILON >= dom.furnace_release_at:
                self._release_furnace(game, dom, actors, at)
            return
        if dom.furnace_target is not None:
            target = self._actors(game).get(dom.furnace_target)
            if not self._furnace_enemy(dom, target):
                self._cancel_furnace(dom, at, "target_lost")
            elif at + _EPSILON >= dom.furnace_release_at:
                if self._opening_seconds(target) <= _EPSILON:
                    self._cancel_furnace(dom, at, "opening_closed")
                else:
                    self._release_furnace(game, dom, actors, at)
            return
        if (at < dom.furnace_retry_at or dom.remaining <= _FURNACE_WINDUP
                or float(getattr(owner, "ai_cooldown", 0.0)) > dt + _EPSILON):
            return
        enemies = ((self._opening_seconds(a), a.identifier) for a in actors if self._furnace_enemy(dom, a))
        # Prefer the most exposed foe, stable ID tie-breaker. Commit to that foe
        # throughout the tell. An escape must not retarget a bystander.
        choice = min(((-opening, key) for opening, key in enemies if opening >= 0.30), default=None)
        if choice is not None:
            self._begin_furnace(game, dom, at, choice[1])

    def _release_furnace(self, game, dom, actors, at):
        cast_id = dom.furnace_cast_id or f"{dom.owner_id}:{round(dom.opened_at, 4)}:furnace:{max(1, dom.furnace_cast_seq)}"
        fuel_used = round(float(dom.dust_fuel), 2)
        dom.fuga_detonated = True
        dom.dust_fuel = 0.0
        owner = self._actors(game)[dom.owner_id]
        owner.ai_cooldown = max(float(getattr(owner, "ai_cooldown", 0.0)), _SURE_HIT_INTERVAL)
        scene_scale = _is_scene_scale_furnace(dom)
        terrain_radius = furnace_radius(dom)
        terrain_speed = _SCENE_FURNACE_TERRAIN_SPEED if scene_scale else 30.0
        dom.furnace_ground_y = self._furnace_ground(game, dom.center)
        x, y, z = dom.center
        terrain_center = (x, y if dom.furnace_ground_y is None else dom.furnace_ground_y, z)
        coverage = {
            "cast_id": cast_id,
            "fuel_used": fuel_used,
            **self._furnace_geometry(dom),
        }
        self._record("furnace_release", at, dom.owner_id, target=dom.furnace_target, point=dom.center,
                     reason="dust_ignited", coverage=coverage)
        dom.furnace_target = None
        dom.furnace_cast_id = None
        dom.furnace_release_at = 0.0
        # A pressure wave detaches chunks instead of erasing the whole district.
        # The core can overcome strong frame connections; the outer ring strips
        # weak materials only. Material and bond checks still own actual failure.
        if scene_scale:
            scene_destruction.queue_wave(game, "blast", terrain_center, terrain_radius,
                                         strength=4.2, edge_strength=.55, speed=terrain_speed,
                                         shape="cylinder",
                                         vaporize_half_extent=_SCENE_FURNACE_VAPORIZE_SIZE * 0.5)
            self._furnace_waves.append(_FurnaceWave(
                owner_id=dom.owner_id,
                faction=dom.faction,
                center=dom.center,
                core_radius=terrain_radius,
                terrain_speed=terrain_speed,
                shockwave_distance=_SCENE_FURNACE_SHOCKWAVE_DISTANCE,
                shockwave_speed=_SCENE_FURNACE_SHOCKWAVE_SPEED,
            ))
        else:
            scene_destruction.queue_wave(game, "blast", terrain_center, terrain_radius,
                                         strength=4.2, edge_strength=.55, speed=terrain_speed)
            for target in actors:
                if self._furnace_enemy(dom, target, radius=terrain_radius):
                    burst = 360.0 if target.preset == "mahoraga" else 175.0
                    self._apply_furnace_hit(game, owner, target, "fire", burst, 200.)
        sound_fx.play("fuga")
        self._emit(game, f"灶·开 (THERMOBARIC FUGA)！{dom.spec.display_name} 引爆建筑粉尘！")

    def _apply_furnace_hit(self, game, owner, target, family, damage, poise):
        # Each wave already owns a hit_actors set. Its burning core and
        # outer pressure front are distinct, mutually exclusive contacts.
        wheel = getattr(target, "preset", "") == "mahoraga"
        if wheel:
            resistance = adaptation.hit_multiplier(target, family)
            if resistance <= 0. or adaptation.protected(game, target):
                return False
            damage *= resistance
        before = target.hp
        if hasattr(target, "apply_damage"):
            target.apply_damage(damage, poise_damage=poise)
        elif hasattr(target, "apply_hp_damage"):
            target.apply_hp_damage(damage)
        else:
            target.hp = max(0.0, target.hp - damage)
        applied = max(0.0, before - target.hp)
        if wheel and applied > _EPSILON and target.alive:
            target.register_adaptation(family)
        combat_feel.confirm_player_hit(owner, target, applied)
        self.notify_owner_damaged(game, target.identifier, applied)
        return True

    def _step_furnace_waves(self, game, actors, dt: float):
        from boss_ai import are_factions_hostile

        kept = []
        for wave in self._furnace_waves:
            max_r = wave.core_radius + wave.shockwave_distance
            rem_dt = float(dt)
            cur = wave.current_radius
            if cur < wave.core_radius and rem_dt > 0.0:
                to_edge = (wave.core_radius - cur) / max(1e-6, wave.terrain_speed)
                if rem_dt <= to_edge:
                    cur += wave.terrain_speed * rem_dt
                    rem_dt = 0.0
                else:
                    cur = wave.core_radius
                    rem_dt -= to_edge
            if cur >= wave.core_radius - 1e-6 and rem_dt > 0.0 and cur < max_r:
                cur = min(max_r, cur + wave.shockwave_speed * rem_dt)
            wave.current_radius = cur

            cx, _, cz = wave.center
            for target in actors:
                tid = target.identifier
                if tid == wave.owner_id or tid in wave.hit_actors or not target.alive:
                    continue
                if not getattr(target, "roster_visible", True):
                    continue
                if not are_factions_hostile(wave.faction, getattr(target, "faction", "hostile")):
                    continue
                tx, _, tz = _actor_point(target)
                dist = math.hypot(tx - cx, tz - cz)
                if dist > cur + 1e-6 or dist > max_r + 1e-6:
                    continue
                wave.hit_actors.add(tid)
                base = 360.0 if getattr(target, "preset", "") == "mahoraga" else 175.0
                dmg, poise, kb = furnace_distance_falloff(dist, wave.core_radius, wave.shockwave_distance, base)
                family = "fire" if dist <= wave.core_radius else "impact"
                if dmg <= 0.0 or not self._apply_furnace_hit(
                        game, self._actors(game).get(wave.owner_id), target, family, dmg, poise):
                    continue
                if kb > 0.0:
                    dx, dz = tx - cx, tz - cz
                    horiz = math.hypot(dx, dz)
                    ux, uz = (dx / horiz, dz / horiz) if horiz > 1e-4 else (1.0, 0.0)
                    prev_kv = getattr(target, "knockback_vel", None)
                    if prev_kv is not None and len(prev_kv) == 2:
                        target.knockback_vel = [float(prev_kv[0]) + ux * kb, float(prev_kv[1]) + uz * kb]
                    else:
                        target.knockback_vel = [ux * kb, uz * kb]
            if cur < max_r - 1e-4:
                kept.append(wave)
        self._furnace_waves = kept

    def hud_status(self) -> str:
        """Concise status string for WorldGame HUD."""
        if self.clash is not None:
            da = self.active.get(self.clash.domain_a_owner)
            db = self.active.get(self.clash.domain_b_owner)
            if da and db:
                pct = int((self.clash.balance + 1.0) * 50.0)
                return f"DOMAIN CLASH [{da.spec.domain_id.upper().replace('_', ' ')} {pct}% | {100 - pct}% {db.spec.domain_id.upper().replace('_', ' ')}]"
        if self.active:
            dom = next(iter(self.active.values()))
            fuel = f" FUEL:{min(100, int(dom.dust_fuel))}%" if dom.spec.sure_hit_effect == "endless_slash" else ""
            return f"DOMAIN ACTIVE: {dom.spec.domain_id.upper().replace('_', ' ')} (Lv.{dom.spec.tier} {dom.remaining:.1f}s{fuel})"
        return ""
