"""Universal Boss Generation Template extracted from the Gojo vs Sukuna vertical slice.

Allows any new Boss (and its 1..7 skill loadout, 5-layer combat rules, destruction
profiles, rig proportions, and Three.js VFX archetypes) to be defined purely as
data (`BossBlueprint`) and compiled into engine + frontend manifests without
hardcoding character-specific branches.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from typing import Any

from universal_combat_rules import (
    AttackVectorSpec,
    LAYER_APPROACH,
    LAYER_COORDINATE_CUT,
    LAYER_DOMAIN_RULE,
    LAYER_FUSION_BURST,
    LAYER_VECTOR_CONTROL,
    compile_attack_spec,
)


VFX_ARCHETYPES = frozenset({
    "inward_singularity",    # Blue-style inward pull + Bezier arcs + nebula
    "outward_repulsion_blast",  # Red-style breathing push + shockwaves + blast dome
    "plow_to_detonate",      # Hollow Purple plow tunnel -> terminal explosion
    "implode_to_detonate",   # Unlimited Purple inward pull -> omnidirectional blast
    "linear_slash",          # Dismantle long ribbon + trailing sparks
    "contact_cleave",        # Cleave crisp cross-cut + short spark burst
    "flame_plume",           # Furnace turbulent rising flame arrow + scorch
    "coordinate_world_cut",  # World Slash hollow negative-space slit + segmented blades
    "enveloping_domain",     # Expanding territory shell (Domain Expansion)
})


@dataclass(frozen=True)
class RigTemplate:
    torso: tuple[float, float, float] = (1.0, 1.0, 1.0)
    shoulder: float = 0.45
    thigh: float = 1.05
    arm: float = 1.05
    stance: float = 0.20
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0)
    primary_color: str = "#48e8ff"
    accent_color: str = "#ffffff"


@dataclass(frozen=True)
class DestructionProfile:
    mode: str = "blast"  # "uproot" | "blast" | "erase" | "shred" | "slice"
    radius: float = 12.0
    depth: float = 32.0
    strength: float = 2.4


@dataclass(frozen=True)
class BossSkillTemplate:
    hotkey: str
    skill_id: str
    title_cn: str
    title_jp: str
    cast_kind: str  # "orb" | "beam" | "slash" | "domain" | "buff"
    cast_action: str
    beats: tuple[str, ...]
    beat_interval: float
    color: str
    accent: str
    vfx_archetype: str
    combat_rule: dict[str, Any]
    destruction: DestructionProfile
    levitate_height: float = 2.4
    slowmo_scale: float = 0.28

    def to_attack_spec(self) -> AttackVectorSpec:
        return compile_attack_spec(self.skill_id, self.combat_rule, cast_kind=self.cast_kind)


@dataclass(frozen=True)
class BossBlueprint:
    boss_id: str
    name_cn: str
    name_jp: str
    faction: str
    max_hp: float
    max_poise: float
    has_distance_barrier: bool
    barrier_bypass_rule: str
    rig: RigTemplate
    skills: tuple[BossSkillTemplate, ...] = field(default_factory=tuple)


def _skill_from_dict(d: dict[str, Any]) -> BossSkillTemplate:
    vfx = str(d.get("vfx_archetype", "linear_slash"))
    if vfx not in VFX_ARCHETYPES:
        raise ValueError(f"Unknown vfx_archetype: {vfx!r}")
    dest_raw = d.get("destruction", {})
    dest = DestructionProfile(
        mode=str(dest_raw.get("mode", "blast")),
        radius=float(dest_raw.get("radius", 12.0)),
        depth=float(dest_raw.get("depth", 32.0)),
        strength=float(dest_raw.get("strength", 2.4)),
    )
    tpl = BossSkillTemplate(
        hotkey=str(d["hotkey"]),
        skill_id=str(d["skill_id"]),
        title_cn=str(d["title_cn"]),
        title_jp=str(d.get("title_jp", d["title_cn"])),
        cast_kind=str(d.get("cast_kind", "beam")),
        cast_action=str(d.get("cast_action", "cast_beam")),
        beats=tuple(d.get("beats", (d["title_cn"],))),
        beat_interval=float(d.get("beat_interval", 0.5)),
        color=str(d.get("color", "#48e8ff")),
        accent=str(d.get("accent", "#ffffff")),
        vfx_archetype=vfx,
        combat_rule=dict(d.get("combat_rule", {"delivery": "approach"})),
        destruction=dest,
        levitate_height=float(d.get("levitate_height", 2.4)),
        slowmo_scale=float(d.get("slowmo_scale", 0.28)),
    )
    tpl.to_attack_spec()  # validate combat_rule immediately
    return tpl


def compile_boss_blueprint(data: dict[str, Any] | str) -> BossBlueprint:
    """Validate and compile a JSON/dict BossBlueprint into typed engine & VFX specs."""
    raw = json.loads(data) if isinstance(data, str) else dict(data)
    rig_raw = raw.get("rig", {})
    rig = RigTemplate(
        torso=tuple(float(x) for x in rig_raw.get("torso", (1.0, 1.0, 1.0))),
        shoulder=float(rig_raw.get("shoulder", 0.45)),
        thigh=float(rig_raw.get("thigh", 1.05)),
        arm=float(rig_raw.get("arm", 1.05)),
        stance=float(rig_raw.get("stance", 0.20)),
        scale=tuple(float(x) for x in rig_raw.get("scale", (1.0, 1.0, 1.0))),
        primary_color=str(rig_raw.get("primary_color", "#48e8ff")),
        accent_color=str(rig_raw.get("accent_color", "#ffffff")),
    )
    skills = tuple(_skill_from_dict(s) for s in raw.get("skills", ()))
    return BossBlueprint(
        boss_id=str(raw["boss_id"]),
        name_cn=str(raw["name_cn"]),
        name_jp=str(raw.get("name_jp", raw["name_cn"])),
        faction=str(raw.get("faction", "boss")),
        max_hp=float(raw.get("max_hp", 1000.0)),
        max_poise=float(raw.get("max_poise", 300.0)),
        has_distance_barrier=bool(raw.get("has_distance_barrier", False)),
        barrier_bypass_rule=str(raw.get("barrier_bypass_rule", "")),
        rig=rig,
        skills=skills,
    )


def export_frontend_manifest(blueprint: BossBlueprint) -> dict[str, Any]:
    """Export a clean JSON-serializable manifest consumed by web/boss_template_registry.js."""
    return {
        "boss_id": blueprint.boss_id,
        "name_cn": blueprint.name_cn,
        "name_jp": blueprint.name_jp,
        "rig": asdict(blueprint.rig),
        "skills": {
            s.skill_id: {
                "hotkey": s.hotkey,
                "title_cn": s.title_cn,
                "color": s.color,
                "accent": s.accent,
                "vfx_archetype": s.vfx_archetype,
                "cast_action": s.cast_action,
                "destruction": asdict(s.destruction),
            }
            for s in blueprint.skills
        },
    }


# ---------------------------------------------------------------------------
# Reference Canonical Blueprints (Extracted from Gojo vs Sukuna Vertical Slice)
# ---------------------------------------------------------------------------

GOJO_BLUEPRINT = compile_boss_blueprint({
    "boss_id": "gojo_satoru",
    "name_cn": "五条悟",
    "name_jp": "五条 悟",
    "faction": "sorcerer",
    "max_hp": 1200.0,
    "max_poise": 340.0,
    "has_distance_barrier": True,
    "barrier_bypass_rule": "spatial_subdivision",
    "rig": {
        "torso": [0.94, 1.04, 0.92],
        "shoulder": 0.43,
        "thigh": 1.06,
        "arm": 1.04,
        "stance": 0.19,
        "scale": [0.99, 1.05, 0.99],
        "primary_color": "#2288ff",
        "accent_color": "#61e7ff",
    },
    "skills": [
        {
            "hotkey": "1",
            "skill_id": "lapse_blue",
            "title_cn": "术式顺转「苍」",
            "title_jp": "術式順転「蒼」",
            "cast_kind": "orb",
            "cast_action": "cast_blue",
            "beats": ["位相", "黄昏", "智慧之瞳", "术式顺转「苍」"],
            "beat_interval": 0.46,
            "color": "#2288ff",
            "accent": "#88d4ff",
            "vfx_archetype": "inward_singularity",
            "combat_rule": {"delivery": "vector_control", "phenomenon": "centripetal_pull"},
            "destruction": {"mode": "uproot", "radius": 18.0, "depth": 34.0, "strength": 1.65},
            "levitate_height": 2.8,
        },
        {
            "hotkey": "2",
            "skill_id": "reversal_red",
            "title_cn": "术式反转「赫」",
            "title_jp": "術式反転「赫」",
            "cast_kind": "orb",
            "cast_action": "cast_red",
            "beats": ["位相", "波罗蜜", "光之柱", "术式反转「赫」"],
            "beat_interval": 0.56,
            "color": "#dd2222",
            "accent": "#ff9a52",
            "vfx_archetype": "outward_repulsion_blast",
            "combat_rule": {"delivery": "vector_control", "phenomenon": "centrifugal_blast"},
            "destruction": {"mode": "blast", "radius": 24.0, "depth": 35.0, "strength": 2.6},
            "levitate_height": 3.2,
        },
        {
            "hotkey": "3",
            "skill_id": "hollow_purple",
            "title_cn": "虚式「茈」（推进吞噬）",
            "title_jp": "虚式「茈」",
            "cast_kind": "beam",
            "cast_action": "cast_purple",
            "beats": ["九纲", "偏光", "乌与声明", "表里之间", "虚式「茈」"],
            "beat_interval": 0.60,
            "color": "#9933dd",
            "accent": "#e070ff",
            "vfx_archetype": "plow_to_detonate",
            "combat_rule": {"delivery": "fusion", "phenomenon": "imaginary_plow"},
            "destruction": {"mode": "erase", "radius": 19.5, "depth": 66.0, "strength": 3.2},
            "levitate_height": 4.8,
        },
        {
            "hotkey": "6",
            "skill_id": "unlimited_purple",
            "title_cn": "无限制·虚式「茈」",
            "title_jp": "無制限・虚式「茈」",
            "cast_kind": "beam",
            "cast_action": "cast_purple",
            "beats": ["九纲", "偏光", "乌与声明", "表里之间", "虚式「茈」"],
            "beat_interval": 0.64,
            "color": "#b255ff",
            "accent": "#ffffff",
            "vfx_archetype": "implode_to_detonate",
            "combat_rule": {"delivery": "fusion", "phenomenon": "imaginary_detonation"},
            "destruction": {"mode": "erase", "radius": 34.0, "depth": 61.0, "strength": 3.8},
            "levitate_height": 5.2,
        },
        {
            "hotkey": "4",
            "skill_id": "unlimited_void",
            "title_cn": "领域展开「无量空处」",
            "title_jp": "領域展開「無量空処」",
            "cast_kind": "domain",
            "cast_action": "domain_void",
            "beats": ["领域展开", "无量空处"],
            "beat_interval": 0.72,
            "color": "#61e7ff",
            "accent": "#ffffff",
            "vfx_archetype": "enveloping_domain",
            "combat_rule": {"delivery": "domain_sure_hit", "phenomenon": "infinite_info_overload"},
            "destruction": {"mode": "blast", "radius": 28.0, "depth": 28.0, "strength": 2.2},
            "levitate_height": 3.6,
        },
    ],
})


SUKUNA_BLUEPRINT = compile_boss_blueprint({
    "boss_id": "ryomen_sukuna",
    "name_cn": "两面宿傩",
    "name_jp": "両面宿儺",
    "faction": "curse",
    "max_hp": 1350.0,
    "max_poise": 380.0,
    "has_distance_barrier": False,
    "barrier_bypass_rule": "",
    "rig": {
        "torso": [1.16, 1.02, 1.10],
        "shoulder": 0.51,
        "thigh": 1.05,
        "arm": 1.10,
        "stance": 0.22,
        "scale": [1.0, 1.0, 1.0],
        "primary_color": "#ff3333",
        "accent_color": "#ff7722",
    },
    "skills": [
        {
            "hotkey": "1",
            "skill_id": "dismantle",
            "title_cn": "解（飞斩）",
            "title_jp": "解",
            "cast_kind": "slash",
            "cast_action": "cast_slash",
            "beats": ["解"],
            "beat_interval": 0.28,
            "color": "#ff3333",
            "accent": "#ffd0d0",
            "vfx_archetype": "linear_slash",
            "combat_rule": {"delivery": "approach", "phenomenon": "flying_slash"},
            "destruction": {"mode": "slice", "radius": 10.0, "depth": 32.0, "strength": 2.0},
        },
        {
            "hotkey": "2",
            "skill_id": "cleave",
            "title_cn": "捌（接触斩）",
            "title_jp": "捌",
            "cast_kind": "slash",
            "cast_action": "cast_cleave",
            "beats": ["捌"],
            "beat_interval": 0.22,
            "color": "#ff2438",
            "accent": "#fff0b0",
            "vfx_archetype": "contact_cleave",
            "combat_rule": {"delivery": "approach", "phenomenon": "adaptive_cleave"},
            "destruction": {"mode": "shred", "radius": 6.0, "depth": 8.0, "strength": 2.4},
        },
        {
            "hotkey": "3",
            "skill_id": "furnace_open",
            "title_cn": "灶·开（炎箭）",
            "title_jp": "竈・開",
            "cast_kind": "beam",
            "cast_action": "cast_furnace",
            "beats": ["灶", "开"],
            "beat_interval": 0.55,
            "color": "#ff7722",
            "accent": "#ffe488",
            "vfx_archetype": "flame_plume",
            "combat_rule": {"delivery": "fusion", "phenomenon": "thermobaric_flame"},
            "destruction": {"mode": "blast", "radius": 22.0, "depth": 38.0, "strength": 3.1},
        },
        {
            "hotkey": "5",
            "skill_id": "world_cutting_slash",
            "title_cn": "世界斩（空间切断）",
            "title_jp": "世界を断つ斬撃",
            "cast_kind": "slash",
            "cast_action": "cast_world_slash",
            "beats": ["龙鳞", "反拨", "成双流星", "世界斩"],
            "beat_interval": 0.52,
            "color": "#ff3333",
            "accent": "#ffffff",
            "vfx_archetype": "coordinate_world_cut",
            "combat_rule": {
                "delivery": "coordinate_cut",
                "pierces_distance": True,
                "pierces_distance": True,
            },
            "destruction": {"mode": "slice", "radius": 50.0, "depth": 68.0, "strength": 4.0},
        },
        {
            "hotkey": "4",
            "skill_id": "malevolent_shrine",
            "title_cn": "领域展开「伏魔御厨子」",
            "title_jp": "領域展開「伏魔御廚子」",
            "cast_kind": "domain",
            "cast_action": "domain_shrine",
            "beats": ["领域展开", "伏魔御厨子"],
            "beat_interval": 0.72,
            "color": "#ff718f",
            "accent": "#ffd0d0",
            "vfx_archetype": "enveloping_domain",
            "combat_rule": {"delivery": "domain_sure_hit", "phenomenon": "open_barrier_slashing"},
            "destruction": {"mode": "shred", "radius": 34.0, "depth": 34.0, "strength": 2.9},
        },
    ],
})


BUILTIN_BOSS_BLUEPRINTS: dict[str, BossBlueprint] = {
    GOJO_BLUEPRINT.boss_id: GOJO_BLUEPRINT,
    SUKUNA_BLUEPRINT.boss_id: SUKUNA_BLUEPRINT,
}


def register_boss_blueprint(data: dict[str, Any] | str) -> BossBlueprint:
    """Compile and register a new BossBlueprint into BUILTIN_BOSS_BLUEPRINTS."""
    bp = compile_boss_blueprint(data)
    BUILTIN_BOSS_BLUEPRINTS[bp.boss_id] = bp
    return bp


def _vfx_kind_for_skill(skill: BossSkillTemplate) -> str:
    mapping = {
        "inward_singularity": "blue_vortex",
        "outward_repulsion_blast": "red_blast",
        "plow_to_detonate": "purple_beam",
        "implode_to_detonate": "purple_beam",
        "linear_slash": "slash_arc",
        "contact_cleave": "slash_arc",
        "flame_plume": "flame_arrow",
        "coordinate_world_cut": "world_slash",
        "enveloping_domain": "domain_void",
    }
    return mapping.get(skill.vfx_archetype, "purple_beam")


def register_blueprint_chants(blueprint: BossBlueprint, chant_library: dict[str, Any], chant_cls: type) -> list[str]:
    """Compile a BossBlueprint's skills into ChantSpec entries and register them if absent."""
    added: list[str] = []
    for s in blueprint.skills:
        if s.skill_id in chant_library:
            continue
        chant_library[s.skill_id] = chant_cls(
            skill=s.skill_id,
            cast_action=s.cast_action,
            title_cn=s.title_cn,
            title_jp=s.title_jp,
            beats=s.beats,
            beat_interval=s.beat_interval,
            color=s.color,
            accent=s.accent,
            vfx_kind=_vfx_kind_for_skill(s),
            levitate_height=s.levitate_height,
            slowmo_scale=s.slowmo_scale,
            destroy_ray=s.destruction.depth >= 20.0,
            destroy_radius=s.destruction.radius,
            destroy_strength=s.destruction.strength,
        )
        added.append(s.skill_id)
    return added


def generate_frontend_registry_js(blueprints: dict[str, BossBlueprint] | None = None) -> str:
    """Generate web/boss_template_registry.js from Python BossBlueprints (Single Source of Truth)."""
    bps = blueprints or BUILTIN_BOSS_BLUEPRINTS
    manifests = {}
    for bid, bp in bps.items():
        m = export_frontend_manifest(bp)
        palette = {}
        for sk in m["skills"].values():
            palette[sk["vfx_archetype"]] = {"core": sk["color"], "accent": sk["accent"]}
        manifests[bid] = {
            "boss_id": m["boss_id"],
            "name_cn": m["name_cn"],
            "rig": m["rig"],
            "vfx_palette": palette,
        }
    payload = json.dumps(manifests, ensure_ascii=False, indent=2)
    return (
        "/**\n"
        " * AUTO-GENERATED by engine/boss_template.py — DO NOT EDIT MANUALLY.\n"
        " * Single Source of Truth for Three.js rig proportions and VFX palettes.\n"
        " */\n\n"
        f"export const BOSS_TEMPLATE_MANIFESTS = {payload};\n\n"
        "export function registerBossManifest(manifest) {\n"
        "  if (!manifest || !manifest.boss_id) throw new Error('Boss manifest requires boss_id');\n"
        "  const palette = {};\n"
        "  for (const skill of Object.values(manifest.skills || {})) {\n"
        "    if (skill.vfx_archetype) {\n"
        "      palette[skill.vfx_archetype] = {\n"
        "        core: skill.color || manifest.rig?.primary_color || '#48e8ff',\n"
        "        accent: skill.accent || manifest.rig?.accent_color || '#ffffff',\n"
        "      };\n"
        "    }\n"
        "  }\n"
        "  BOSS_TEMPLATE_MANIFESTS[manifest.boss_id] = { ...manifest, vfx_palette: palette };\n"
        "  return BOSS_TEMPLATE_MANIFESTS[manifest.boss_id];\n"
        "}\n\n"
        "export function resolveBossRigPreset(bossId) {\n"
        "  return BOSS_TEMPLATE_MANIFESTS[bossId]?.rig || BOSS_TEMPLATE_MANIFESTS.gojo_satoru.rig;\n"
        "}\n\n"
        "export function resolveVfxPalette(bossId, vfxArchetype) {\n"
        "  const entry = BOSS_TEMPLATE_MANIFESTS[bossId];\n"
        "  return entry?.vfx_palette?.[vfxArchetype] || {\n"
        "    core: entry?.rig?.primary_color || '#48e8ff',\n"
        "    accent: entry?.rig?.accent_color || '#ffffff',\n"
        "  };\n"
        "}\n"
    )
