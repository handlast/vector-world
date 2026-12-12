"""Order-independent skill composition & 1-step SkillBlueprint baseline (up to 5 per slot)."""

from __future__ import annotations

from dataclasses import dataclass

import skill_effects
from universal_combat_rules import AttackVectorSpec


MAX_SLOT_COMPONENTS = 5
VALID_CAST_KINDS = frozenset({"slash", "field", "domain", "buff", "bind", "black_hole"})

_GROUP_LABELS = {
    "slash_spatial": "空间与斩击组",
    "force_gravity": "引力与力场组",
    "magic_arcane": "奥术与元素魔法组",
    "domain_expansion": "领域展开组",
    "control_buff": "控制与结界组",
    "wand_modifier": "法杖修正与触发组（Noita风格）",
}


@dataclass(frozen=True)
class SkillBlueprint:
    """1-step declarative skill creation baseline (zero world_game.py edits required)."""
    skill_id: str
    group: str
    label: str
    action: str
    stage: int
    sigil: str
    accent: str
    channels: tuple[str, ...]
    vector_mode: str
    vector_strength: float
    hp_damage: float = 0.0
    poise_damage: float = 0.0
    control_seconds: float = 0.0
    mass_limit: float | None = None
    cast_kind: str = "field"
    radius: float = 13.0
    duration: float = 1.4
    ignore_armor: bool = False
    freeze_seconds: float = 0.35
    split_gap: float = 1.15
    mana_cost: float = 18.0
    cooldown: float = 1.0
    combat_rule: AttackVectorSpec | None = None


SKILL_TYPE_GROUPS = {gid: {"label": lbl, "skills": ()} for gid, lbl in _GROUP_LABELS.items()}
SKILL_BLUEPRINTS: dict[str, SkillBlueprint] = {}
COMPONENT_GROUPS: dict[str, str] = {}
COMPONENT_LABELS: dict[str, str] = {}
COMPONENT_ACTIONS: dict[str, str] = {}
COMPONENT_STAGES: dict[str, int] = {}
COMPONENT_SIGILS: dict[str, str] = {}
COMPONENT_ACCENTS: dict[str, str] = {}
COMPONENTS: dict[str, skill_effects.SkillSpec] = {}


def validate_skill_blueprint(bp: SkillBlueprint) -> SkillBlueprint:
    if not bp.skill_id or not bp.label or not bp.sigil or not bp.accent:
        raise ValueError("skill blueprint requires non-empty id, label, sigil, and accent")
    if bp.group not in _GROUP_LABELS:
        raise ValueError(f"unknown skill group: {bp.group!r}")
    if not 1 <= int(bp.stage) <= 4:
        raise ValueError("skill stage must be 1..4")
    if bp.cast_kind not in VALID_CAST_KINDS:
        raise ValueError(f"unknown cast_kind: {bp.cast_kind!r}")
    if bp.vector_strength <= 0.0 or bp.radius < 0.0 or bp.duration <= 0.0:
        raise ValueError("vector_strength and duration must be positive, radius non-negative")
    if bp.combat_rule is not None:
        if not isinstance(bp.combat_rule, AttackVectorSpec) or bp.combat_rule.skill != bp.skill_id:
            raise ValueError("combat_rule must be compiled for this skill id")
        if bp.combat_rule.delivery == "domain_sure_hit" and bp.cast_kind != "domain":
            raise ValueError("domain_sure_hit is only available to domain casts")
    return bp


def register_skill(bp: SkillBlueprint, *, spec: skill_effects.SkillSpec | None = None) -> skill_effects.SkillSpec:
    """Register a new skill into the engine, composer, HUD, and console in one call."""
    validate_skill_blueprint(bp)
    skill_effects.register_vector_mode(bp.vector_mode)
    if spec is None:
        spec = skill_effects.SkillSpec(
            skill_effects.SKILL_SPEC_FORMAT, bp.channels,
            bp.hp_damage, bp.poise_damage, bp.control_seconds,
            skill_effects.VectorControlSpec(bp.vector_mode, bp.vector_strength, bp.mass_limit),
        )
    SKILL_BLUEPRINTS[bp.skill_id] = bp
    COMPONENTS[bp.skill_id] = spec
    COMPONENT_GROUPS[bp.skill_id] = bp.group
    COMPONENT_LABELS[bp.skill_id] = bp.label
    COMPONENT_ACTIONS[bp.skill_id] = bp.action
    COMPONENT_STAGES[bp.skill_id] = bp.stage
    COMPONENT_SIGILS[bp.skill_id] = bp.sigil
    COMPONENT_ACCENTS[bp.skill_id] = bp.accent
    cur = SKILL_TYPE_GROUPS[bp.group]["skills"]
    if bp.skill_id not in cur:
        SKILL_TYPE_GROUPS[bp.group]["skills"] = (*cur, bp.skill_id)
    return spec


# Built-in skills: (id, group, label, action, stage, sigil, accent, spec, cast_kind, radius, duration, extra)
_BUILTIN_SKILLS = (
    ("spatial_slash", "slash_spatial", "空间斩击", "slash", 2, "//", "#ffc45d", skill_effects.SPATIAL_SLASH, "slash", 4.5, 0.45, {}),
    ("cleave", "slash_spatial", "捌", "cleave", 2, "X/", "#ff6b6b", skill_effects.CLEAVE, "slash", 4.5, 0.45, {"ignore_armor": True}),
    ("dismantle", "slash_spatial", "解", "dismantle", 2, "##", "#ff9e7d", skill_effects.DISMANTLE, "slash", 4.5, 0.45, {}),
    ("world_cutting_slash", "slash_spatial", "世界斩", "world_cut", 2, "W/", "#ffffff", skill_effects.WORLD_CUTTING_SLASH, "slash", 5.5, 0.6, {"ignore_armor": True, "freeze_seconds": 0.55, "split_gap": 1.85}),
    ("black_hole", "force_gravity", "黑洞", "attract", 3, "@@", "#b58cff", skill_effects.BLACK_HOLE, "black_hole", 13.0, 2.4, {}),
    ("lapse_blue", "force_gravity", "术式顺转·苍", "blue_vortex", 3, "(B)", "#4db8ff", skill_effects.LAPSE_BLUE, "field", 13.0, 2.2, {}),
    ("reversal_red", "force_gravity", "术式反转·赫", "repulse_blast", 3, "(R)", "#ff5252", skill_effects.REVERSAL_RED, "field", 14.0, 0.9, {}),
    ("hollow_purple", "force_gravity", "虚式·茈", "hollow_purple", 3, "(*)", "#c26bff", skill_effects.HOLLOW_PURPLE, "field", 16.0, 1.4, {"ignore_armor": True}),
    ("gravity_crush", "force_gravity", "重力碾压", "gravity_crush", 3, "vv", "#a87cff", skill_effects.GRAVITY_CRUSH, "field", 12.5, 1.5, {}),
    ("vortex_lift", "force_gravity", "风暴龙卷", "vortex_lift", 3, "~~", "#7ef2c9", skill_effects.VORTEX_LIFT, "field", 12.0, 2.4, {}),
    ("arcane_impact", "magic_arcane", "奥术冲击", "arcane_impact", 3, "<>", "#5ce1e6", skill_effects.ARCANE_IMPACT, "field", 13.5, 0.85, {}),
    ("fuga_flame", "magic_arcane", "灶·开", "flame_arrow", 3, "^^", "#ff8c2b", skill_effects.FUGA_FLAME, "field", 14.0, 1.6, {}),
    ("frost_nova", "magic_arcane", "极寒新星", "frost_nova", 4, "**", "#9be8ff", skill_effects.FROST_NOVA, "field", 13.0, 2.2, {}),
    ("lightning_chain", "magic_arcane", "雷霆连锁", "lightning_chain", 3, "Z>", "#fff066", skill_effects.LIGHTNING_CHAIN, "field", 15.0, 0.8, {}),
    ("starfall_meteor", "magic_arcane", "星陨坠落", "starfall_meteor", 3, "!!", "#ff7a3d", skill_effects.STARFALL_METEOR, "field", 15.0, 1.3, {}),
    ("unlimited_void", "domain_expansion", "领域展开·无量空处", "domain_void", 1, "[V]", "#70d6ff", skill_effects.UNLIMITED_VOID, "domain", 22.0, 5.5, {}),
    ("malevolent_shrine", "domain_expansion", "领域展开·伏魔御厨子", "domain_shrine", 1, "[S]", "#e63946", skill_effects.MALEVOLENT_SHRINE, "domain", 22.0, 6.0, {"ignore_armor": True}),
    ("arcane_domain", "domain_expansion", "绝对领域", "domain_amplify", 1, "[D]", "#8affc1", skill_effects.ARCANE_DOMAIN, "domain", 22.0, 6.5, {}),
    ("golden_chain", "control_buff", "金锁链", "freeze", 4, "8=", "#ffe58a", skill_effects.GOLDEN_CHAIN, "bind", 12.0, 6.0, {}),
    ("limitless_infinity", "control_buff", "无下限·停止", "infinity_barrier", 4, "oo", "#c8f2ff", skill_effects.LIMITLESS_INFINITY, "buff", 7.5, 4.5, {}),
    ("power_buff", "wand_modifier", "力量增幅", "power_buff", 1, "++", "#ffe066", skill_effects.POWER_BUFF, "buff", 0.0, 6.0, {}),
    ("trigger_on_hit", "wand_modifier", "命中触发", "wand_trigger", 1, "T>", "#ffea70", skill_effects.TRIGGER_ON_HIT, "buff", 0.0, 1.0, {}),
    ("multicast_split", "wand_modifier", "三重散射", "wand_multicast", 1, "x3", "#7ef9ff", skill_effects.MULTICAST_SPLIT, "buff", 0.0, 1.0, {}),
    ("homing_vector", "wand_modifier", "追踪向量", "wand_homing", 1, "->", "#9cff88", skill_effects.HOMING_VECTOR, "buff", 0.0, 1.0, {}),
)
for _sid, _grp, _lbl, _act, _stg, _sig, _acc, _spec, _ck, _rad, _dur, _ext in _BUILTIN_SKILLS:
    _options = {
        "mana_cost": {
            "domain": 55.0,
            "buff": 8.0,
            "slash": 14.0,
            "bind": 16.0,
            "black_hole": 24.0,
        }.get(_ck, 22.0),
        "cooldown": {
            "domain": 5.5,
            "buff": 0.35,
            "slash": 0.45,
            "bind": 1.2,
            "black_hole": 1.8,
        }.get(_ck, 1.1),
    }
    _options.update(_ext)
    register_skill(
        SkillBlueprint(
            _sid, _grp, _lbl, _act, _stg, _sig, _acc, _spec.channels,
            _spec.vector_control.mode, _spec.vector_control.strength,
            _spec.hp_damage, _spec.poise_damage, _spec.control_seconds, _spec.vector_control.mass_limit,
            _ck, _rad, _dur,
            **_options,
        ),
        spec=_spec,
    )

register_skill(SkillBlueprint(
    "time_rewind", "control_buff", "时间溯源", "time_rewind", 4, "<<", "#7ef9ff",
    ("control", "terrain"), "time_rewind", 1.2, cast_kind="field",
    radius=18.0, duration=1.6, mana_cost=28.0, cooldown=3.0,
))
register_skill(SkillBlueprint(
    "restore_heal", "magic_arcane", "圣愈复原", "restore_heal", 4, "+*", "#6effa8",
    ("buff", "terrain"), "restore_heal", 1.0, cast_kind="field",
    radius=16.0, duration=2.0, mana_cost=24.0, cooldown=2.5,
))

COMPOSITE_ACCENTS = {
    "time-slash": "#75e8ff", "gravity-cut": "#ff9d63", "gravity-bind": "#85e7c5",
    "hollow-purple-fusion": "#c26bff", "shrine-barrage": "#ff4d5a", "cataclysm-singularity": "#ff7bf5",
}
COMPOSITE_SIGILS = {
    "time-slash": "T|", "gravity-cut": "@/", "gravity-bind": "@8",
    "hollow-purple-fusion": "B+R", "shrine-barrage": "X#", "cataclysm-singularity": "5X",
}


@dataclass(frozen=True)
class CompositeSkill:
    identifier: str
    label: str
    components: tuple[str, ...]
    timing: str
    actions: tuple[str, ...]
    delay_seconds: float = 0.0
    vector_controls: tuple[skill_effects.VectorControlSpec, ...] = ()
    channels: tuple[str, ...] = ()
    power_multiplier: float = 1.0
    radius_multiplier: float = 1.0
    mana_cost: float = 15.0
    cooldown: float = 0.5

    def __post_init__(self):
        if not self.components or not self.actions or self.timing not in ("simultaneous", "delayed") or self.delay_seconds < 0.0:
            raise ValueError("invalid composite skill definition")


def skill_group(skill_id):
    return COMPONENT_GROUPS.get(skill_id, "magic_arcane")


def composite_visual(composite):
    default_sigil = "+".join(COMPONENT_SIGILS[n] for n in composite.components[:3])
    if len(composite.components) > 3:
        default_sigil += f"+{len(composite.components) - 3}"
    return (
        COMPOSITE_SIGILS.get(composite.identifier, default_sigil),
        COMPOSITE_ACCENTS.get(composite.identifier, COMPONENT_ACCENTS[composite.components[0]]),
    )


def _rule(ident, label, comps, actions, channels, *, timing="simultaneous", delay=0.0, power=1.0, radius=1.0):
    return CompositeSkill(
        ident, label, comps, timing, actions, delay,
        tuple(COMPONENTS[c].vector_control for c in comps), channels, power, radius,
    )


_EXPLICIT_RULES = {
    frozenset(("spatial_slash", "golden_chain")): _rule(
        "time-slash", "时间斩击", ("spatial_slash", "golden_chain"), ("slash", "freeze"),
        ("hp_damage", "poise_damage", "terrain", "control"), timing="delayed", delay=2.2,
    ),
    frozenset(("spatial_slash", "black_hole")): _rule(
        "gravity-cut", "引力断界", ("spatial_slash", "black_hole"), ("attract", "slash"),
        ("movement", "hp_damage", "poise_damage", "terrain"),
    ),
    frozenset(("golden_chain", "black_hole")): _rule(
        "gravity-bind", "引力缚锁", ("golden_chain", "black_hole"), ("attract", "freeze"),
        ("movement", "control", "poise_damage"),
    ),
    frozenset(("lapse_blue", "reversal_red")): CompositeSkill(
        "hollow-purple-fusion", "苍赫融合·虚式茈", ("lapse_blue", "reversal_red"), "simultaneous",
        ("blue_vortex", "repulse_blast", "hollow_purple"), 0.0,
        (skill_effects.LAPSE_BLUE.vector_control, skill_effects.REVERSAL_RED.vector_control, skill_effects.HOLLOW_PURPLE.vector_control),
        ("movement", "hp_damage", "poise_damage", "terrain"), 1.35, 1.25,
    ),
    frozenset(("cleave", "dismantle")): _rule(
        "shrine-barrage", "御厨子连斩·捌解", ("cleave", "dismantle"), ("cleave", "dismantle"),
        ("hp_damage", "poise_damage", "terrain"), power=1.25, radius=1.15,
    ),
    frozenset(("spatial_slash", "black_hole", "arcane_impact", "arcane_domain", "power_buff")): _rule(
        "cataclysm-singularity", "裂界黑洞奥术领域斩",
        ("arcane_domain", "arcane_impact", "black_hole", "power_buff", "spatial_slash"),
        ("power_buff", "domain_amplify", "slash", "attract", "arcane_impact"),
        ("buff", "control", "terrain", "hp_damage", "poise_damage", "movement"), power=2.16, radius=1.55,
    ),
}

_MULT_TABLE = {
    "power_buff": (skill_effects.POWER_BUFF.vector_control.strength, 1.15),
    "arcane_domain": (skill_effects.ARCANE_DOMAIN.vector_control.strength, 1.35),
    "unlimited_void": (1.2, 1.25),
    "malevolent_shrine": (1.25, 1.4),
}


def compose_skills(component_ids):
    """Compose 1 to 5 skill cores without depending on slot order."""
    unique = tuple(dict.fromkeys(component_ids))
    if not 1 <= len(unique) <= MAX_SLOT_COMPONENTS:
        raise ValueError(f"a skill slot must contain 1 to {MAX_SLOT_COMPONENTS} components")
    if set(unique) - set(COMPONENTS):
        raise ValueError(f"unknown skill components: {sorted(set(unique) - set(COMPONENTS))}")
    ordered = tuple(sorted(unique))
    if (explicit := _EXPLICIT_RULES.get(frozenset(ordered))) is not None:
        return explicit

    power = radius = 1.0
    for cid in ordered:
        pm, rm = _MULT_TABLE.get(cid, (1.0, 1.0))
        power *= pm
        radius *= rm
    power, radius = round(power, 3), round(radius, 3)

    staged = sorted(ordered, key=lambda n: (COMPONENT_STAGES[n], n))
    channels = tuple(dict.fromkeys(ch for c in staged for ch in COMPONENTS[c].channels))
    actions = list(dict.fromkeys(COMPONENT_ACTIONS[c] for c in staged))
    vcontrols = [COMPONENTS[c].vector_control for c in staged]
    if "lapse_blue" in staged and "reversal_red" in staged and "hollow_purple" not in actions:
        actions.append("hollow_purple")
        vcontrols.append(skill_effects.HOLLOW_PURPLE.vector_control)
    total_mana = round(sum(SKILL_BLUEPRINTS[c].mana_cost for c in staged if c in SKILL_BLUEPRINTS), 1)
    total_cd = round(max((SKILL_BLUEPRINTS[c].cooldown for c in staged if c in SKILL_BLUEPRINTS), default=0.5) + 0.25 * (len(staged) - 1), 2)
    return CompositeSkill(
        ordered[0] if len(ordered) == 1 else "+".join(ordered),
        COMPONENT_LABELS[ordered[0]] if len(ordered) == 1 else " × ".join(COMPONENT_LABELS[c] for c in staged),
        ordered, "simultaneous", tuple(actions), 0.0, tuple(vcontrols), channels, power, radius, total_mana, total_cd,
    )
