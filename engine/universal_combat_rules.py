"""Universal Cross-System Combat Rule Engine (5 Standard Interfaces).

Abstracts character-specific lore (e.g., Limitless, Shrine, Ten Shadows, Magic)
into 5 universe-agnostic computable combat interfaces so any character from any
franchise can be judged, simulated, and balanced without hardcoded lore branches:

  1. ActionPriority       - Layer & precedence resolution (coordinate > domain > fusion > approach)
  2. DefenseBoundary      - What a barrier blocks vs. what bypasses it (distance vs. coordinate/rule)
  3. ResourceDrainModel   - Low-cost sustained output, Zone recovery, and Cost-Exchange (Binding Vow)
  4. StateWindowTracker   - Burnout vulnerability, transition windows, and desperation overclock
  5. EvolutionAndMimicry  - Progressive adaptation & observing/copying opponent bypass mechanics
"""

from __future__ import annotations

from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# 1. Action Priority Layers (Higher layer overrides / resolves before lower)
# ---------------------------------------------------------------------------
LAYER_APPROACH = 10        # Physical strikes, ballistics, distance-traveling beams
LAYER_VECTOR_CONTROL = 20  # Centripetal pull / centrifugal push (disrupts stance & casts)
LAYER_FUSION_BURST = 30    # Dual-vector fusion / high-threshold finishers
LAYER_DOMAIN_RULE = 40     # Territory rule override (sure-hit unless countered by equal/higher domain)
LAYER_COORDINATE_CUT = 50  # Direct coordinate / space-targeted attack (bypasses distance filters)


@dataclass(frozen=True)
class AttackVectorSpec:
    skill: str
    layer: int
    delivery: str          # "approach" | "vector_control" | "fusion" | "domain_sure_hit" | "coordinate_cut" | "adaptation_strike"
    pierces_distance: bool = False
    cost_exchange_eligible: bool = False
    tag: str = "physical"
    phenomenon: str = ""


SKILL_UNIVERSAL_SPECS: dict[str, AttackVectorSpec] = {
    # Approach / Ballistic / Kinetic
    "melee_strike":        AttackVectorSpec("melee_strike", LAYER_APPROACH, "approach", tag="physical"),
    "black_flash":         AttackVectorSpec("black_flash", LAYER_FUSION_BURST, "approach", pierces_distance=True, tag="cursed"),
    "dismantle":           AttackVectorSpec("dismantle", LAYER_APPROACH, "approach", tag="cutting", phenomenon="slash"),
    "cleave":              AttackVectorSpec("cleave", LAYER_VECTOR_CONTROL, "approach", tag="cutting", phenomenon="adaptive_cut"),
    "agito_nue_lightning": AttackVectorSpec("agito_nue_lightning", LAYER_APPROACH, "approach", tag="lightning"),
    "agito_serpent_lash":  AttackVectorSpec("agito_serpent_lash", LAYER_APPROACH, "approach", tag="physical"),
    # Vector Control (Pull / Push / Disrupt)
    "lapse_blue":          AttackVectorSpec("lapse_blue", LAYER_VECTOR_CONTROL, "vector_control", tag="gravity"),
    "reversal_red":        AttackVectorSpec("reversal_red", LAYER_VECTOR_CONTROL, "vector_control", tag="force"),
    "domain_amplification":AttackVectorSpec("domain_amplification", LAYER_VECTOR_CONTROL, "domain_amp", pierces_distance=True, tag="cursed"),
    # High-Threshold Fusion
    "hollow_purple":       AttackVectorSpec("hollow_purple", LAYER_FUSION_BURST, "fusion", pierces_distance=True, tag="spatial"),
    "unlimited_purple":    AttackVectorSpec("unlimited_purple", LAYER_FUSION_BURST, "fusion", pierces_distance=True, tag="spatial"),
    "fuga_flame":          AttackVectorSpec("fuga_flame", LAYER_FUSION_BURST, "fusion", cost_exchange_eligible=True, tag="thermal"),
    # Domain Sure-Hit
    "unlimited_void":      AttackVectorSpec("unlimited_void", LAYER_DOMAIN_RULE, "domain_sure_hit", pierces_distance=True, tag="spatial"),
    "malevolent_shrine":   AttackVectorSpec("malevolent_shrine", LAYER_DOMAIN_RULE, "domain_sure_hit", pierces_distance=True, tag="cutting"),
    # Coordinate / Space-Targeted Bypass
    "world_cutting_slash": AttackVectorSpec("world_cutting_slash", LAYER_COORDINATE_CUT, "coordinate_cut", pierces_distance=True, cost_exchange_eligible=True, tag="spatial"),
}


def get_attack_spec(skill_name: str) -> AttackVectorSpec:
    key = str(skill_name or "").lower()
    if key in SKILL_UNIVERSAL_SPECS:
        return SKILL_UNIVERSAL_SPECS[key]
    if "world" in key or "spatial" in key or "dimension" in key:
        return AttackVectorSpec(key, LAYER_COORDINATE_CUT, "coordinate_cut", pierces_distance=True, tag="spatial")
    if "domain" in key or "void" in key or "shrine" in key:
        return AttackVectorSpec(key, LAYER_DOMAIN_RULE, "domain_sure_hit", pierces_distance=True, tag="spatial")
    if "purple" in key or "fuga" in key:
        return AttackVectorSpec(key, LAYER_FUSION_BURST, "fusion", pierces_distance=True, tag="thermal")
    return AttackVectorSpec(key, LAYER_APPROACH, "approach", tag="physical")


# ---------------------------------------------------------------------------
# 2. Defense Boundary & Bypass Matrix
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class DefenseBoundary:
    kind: str  # "spatial_subdivision" | "area_pressure" | "adaptive_shell" | "standard"
    blocked_deliveries: tuple[str, ...] = ()
    bypass_deliveries: tuple[str, ...] = ()
    approach_damage_mult: float = 1.0


# ---------------------------------------------------------------------------
# 3-5. Universal Character Combat Profile (Resource, Windows, Evolution)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class UniversalRuleProfile:
    archetype: str
    defense: DefenseBoundary
    zero_dodge_against_approach: bool = False  # Saves dodge cost on blocked approach attacks
    crit_zone_recovery: bool = False           # Crit/Black Flash restores output & cuts burnout
    cost_exchange_vow: bool = False            # Binding Vow: sacrifice HP/cooldown for burst/instant bypass
    desperation_overclock: bool = False        # Maintains peak aggression & punishes openings at low HP
    can_mimic_bypass: bool = False             # Can reverse-engineer opponent's bypass mechanic


UNIVERSAL_PROFILES: dict[str, UniversalRuleProfile] = {
    "gojo_satoru": UniversalRuleProfile(
        archetype="gojo_satoru",
        defense=DefenseBoundary(
            kind="spatial_subdivision",
            blocked_deliveries=("approach", "vector_control"),
            bypass_deliveries=("coordinate_cut", "domain_sure_hit", "domain_amp", "adaptation_strike"),
            approach_damage_mult=0.22,
        ),
        zero_dodge_against_approach=True,
        crit_zone_recovery=True,
        cost_exchange_vow=False,
        desperation_overclock=False,
        can_mimic_bypass=False,
    ),
    "ryomen_sukuna": UniversalRuleProfile(
        archetype="ryomen_sukuna",
        defense=DefenseBoundary(
            kind="area_pressure",
            blocked_deliveries=(),
            bypass_deliveries=("coordinate_cut", "domain_sure_hit", "fusion"),
            approach_damage_mult=0.88,
        ),
        zero_dodge_against_approach=False,
        crit_zone_recovery=True,
        cost_exchange_vow=True,
        desperation_overclock=True,
        can_mimic_bypass=True,
    ),
    "mahoraga": UniversalRuleProfile(
        archetype="mahoraga",
        defense=DefenseBoundary(
            kind="adaptive_shell",
            blocked_deliveries=(),
            bypass_deliveries=("fusion",),
            approach_damage_mult=0.90,
        ),
        zero_dodge_against_approach=False,
        crit_zone_recovery=False,
        cost_exchange_vow=False,
        desperation_overclock=True,
        can_mimic_bypass=False,
    ),
}

DEFAULT_UNIVERSAL_PROFILE = UniversalRuleProfile(
    archetype="standard",
    defense=DefenseBoundary(kind="standard"),
)


def get_universal_profile(actor) -> UniversalRuleProfile:
    preset = str(getattr(actor, "preset", "") or "").lower()
    return UNIVERSAL_PROFILES.get(preset, DEFAULT_UNIVERSAL_PROFILE)


@dataclass
class UniversalHitVerdict:
    damage_mult: float
    bypassed_defense: bool
    triggered_rule_id: str
    note: str
    cost_exchange_hp: float = 0.0


def evaluate_universal_combat_hit(game, attacker, target, skill_name: str) -> UniversalHitVerdict:
    """Resolve Priority + Defense Boundary + Cost-Exchange + Mimicry across ANY two characters."""
    spec = get_attack_spec(skill_name)
    atk_prof = get_universal_profile(attacker)
    def_prof = get_universal_profile(target)
    atk_burnout = float(getattr(attacker, "domain_burnout", 0.0)) > 0.0
    def_burnout = float(getattr(target, "domain_burnout", 0.0)) > 0.0

    damage_mult = 1.0
    bypassed = False
    rule_id = "U01"
    note = ""
    cost_hp = 0.0

    # --- Interface 2: Defense Boundary Check (disabled if defender is in Burnout!) ---
    if def_prof.defense.kind == "spatial_subdivision" and not def_burnout:
        is_adaptive_attacker = getattr(attacker, "preset", "") == "mahoraga"
        delivery = "adaptation_strike" if is_adaptive_attacker else spec.delivery
        if delivery in def_prof.defense.bypass_deliveries or spec.pierces_distance:
            bypassed = True
            rule_id = "U02-BYPASS"
            note = f"规则穿透[{spec.delivery}]绕过空间过滤防御"
        elif delivery in def_prof.defense.blocked_deliveries:
            damage_mult *= def_prof.defense.approach_damage_mult
            rule_id = "U02-FILTER"
            note = f"空间过滤拦截[{spec.delivery}] (×{damage_mult:.2f})"

    # --- Interface 3 & 4: Cost-Exchange (Binding Vow) & Opportunity Punish Window ---
    target_in_window = (
        def_burnout
        or float(getattr(target, "_tactical_recovery_open", 0.0)) > 0.0
        or float(getattr(target, "stagger_remaining", 0.0)) > 0.0
    )
    if atk_prof.desperation_overclock and target_in_window and spec.layer >= LAYER_VECTOR_CONTROL:
        damage_mult *= 1.18
        if not note:
            rule_id = "U04-WINDOW"
            note = "状态窗口抓破绽 (+18% 伤害)"

    atk_hp_ratio = float(getattr(attacker, "hp", 1.0)) / max(1.0, float(getattr(attacker, "max_hp", 1.0)))
    if (
        atk_prof.cost_exchange_vow
        and spec.cost_exchange_eligible
        and not atk_burnout
        and atk_hp_ratio < 0.50
        and float(getattr(attacker, "_vow_cd", 0.0)) <= 0.0
    ):
        # Binding Vow: sacrifice 4% max HP to amplify burst by +28% and guarantee bypass
        cost_hp = float(getattr(attacker, "max_hp", 1000.0)) * 0.04
        damage_mult *= 1.28
        bypassed = True
        attacker._vow_cd = 10.0
        rule_id = "U03-VOW"
        note = f"代价交换(自损{cost_hp:.0f}HP)换取+28%破防爆发"

    # --- Interface 5: Observation & Mechanic Mimicry ---
    if def_prof.can_mimic_bypass and spec.layer >= LAYER_FUSION_BURST:
        obs = getattr(target, "_observed_bypasses", None)
        if obs is None:
            obs = {}
            target._observed_bypasses = obs
        obs[spec.tag] = obs.get(spec.tag, 0) + 1
        if obs[spec.tag] >= 2 and not getattr(target, "_world_slash_unlocked", False):
            target._world_slash_unlocked = True
            rule_id = "U05-MIMIC"
            note = f"机制拆解完成：解析[{spec.tag}]并解锁升维反制"

    # Record into live VectorRuleEngine100 telemetry if attached
    vre = getattr(game, "vector_rule_engine", None)
    if vre is not None and hasattr(vre, "record_rule") and note:
        vre.record_rule(
            rule_id,
            note,
            outcome="universal_rule",
            dom=round(damage_mult, 2),
            elapsed=float(getattr(game, "elapsed", 0.0)),
            cooldown=0.85,
        )

    return UniversalHitVerdict(
        damage_mult=damage_mult,
        bypassed_defense=bypassed,
        triggered_rule_id=rule_id,
        note=note,
        cost_exchange_hp=cost_hp,
    )


def should_skip_dodge_for_pressure(actor, incoming_skill: str) -> bool:
    """Interface 2+3: Spatial-filter defenders skip dodging low-tier approach projectiles
    to preserve forward pressure (unless in CT burnout or facing a bypass attack!)."""
    prof = get_universal_profile(actor)
    if not prof.zero_dodge_against_approach:
        return False
    if float(getattr(actor, "domain_burnout", 0.0)) > 0.0:
        return False
    spec = get_attack_spec(incoming_skill)
    return spec.delivery == "approach" and not spec.pierces_distance
