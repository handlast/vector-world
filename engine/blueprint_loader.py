"""External JSON hot-loader for SkillBlueprint and BossBlueprint mods."""

from __future__ import annotations

import json
from pathlib import Path

import skill_composition
from universal_combat_rules import compile_attack_spec
import world_boss
import world_runtime


def _as_tuple(value):
    if isinstance(value, list):
        return tuple(_as_tuple(v) for v in value)
    return value


def load_skill_blueprints_dir(directory) -> list[str]:
    """Load and register all *.json SkillBlueprint mods from directory."""
    path = Path(directory)
    if not path.is_dir():
        return []
    loaded = []
    for file_path in sorted(path.glob("*.json")):
        data = json.loads(file_path.read_text(encoding="utf-8"))
        skill_id = str(data["skill_id"])
        cast_kind = str(data.get("cast_kind", "field"))
        combat_rule = (compile_attack_spec(skill_id, data["combat_rule"], cast_kind=cast_kind)
                       if "combat_rule" in data else None)
        bp = skill_composition.SkillBlueprint(
            skill_id=skill_id,
            group=str(data["group"]),
            label=str(data["label"]),
            action=str(data["action"]),
            stage=int(data.get("stage", 3)),
            sigil=str(data["sigil"]),
            accent=str(data["accent"]),
            channels=tuple(data["channels"]),
            vector_mode=str(data["vector_mode"]),
            vector_strength=float(data["vector_strength"]),
            hp_damage=float(data.get("hp_damage", 0.0)),
            poise_damage=float(data.get("poise_damage", 0.0)),
            control_seconds=float(data.get("control_seconds", 0.0)),
            mass_limit=None if data.get("mass_limit") is None else float(data["mass_limit"]),
            cast_kind=cast_kind,
            radius=float(data.get("radius", 13.0)),
            duration=float(data.get("duration", 1.4)),
            ignore_armor=bool(data.get("ignore_armor", False)),
            freeze_seconds=float(data.get("freeze_seconds", 0.35)),
            split_gap=float(data.get("split_gap", 1.15)),
            mana_cost=float(data.get("mana_cost", 18.0)),
            cooldown=float(data.get("cooldown", 1.0)),
            combat_rule=combat_rule,
        )
        skill_composition.register_skill(bp)
        loaded.append(bp.skill_id)
    return loaded


def load_boss_blueprints_dir(directory) -> list[str]:
    """Load and register all *.json BossBlueprint mods from directory."""
    path = Path(directory)
    if not path.is_dir():
        return []
    loaded = []
    for file_path in sorted(path.glob("*.json")):
        data = json.loads(file_path.read_text(encoding="utf-8"))
        bp = world_boss.BossBlueprint(
            preset=str(data["preset"]),
            name=str(data["name"]),
            max_hp=float(data["max_hp"]),
            max_poise=float(data["max_poise"]),
            speed=float(data.get("speed", 1.2)),
            center_height=float(data.get("center_height", 8.5)),
            move_axis=tuple(float(v) for v in data.get("move_axis", [1.0, 0.0])),
            move_span=float(data.get("move_span", 3.5)),
            ellipsoids=_as_tuple(data.get("ellipsoids", [])),
            rings=_as_tuple(data.get("rings", [])),
            beams=_as_tuple(data.get("beams", [])),
            armor_parts=tuple(data.get("armor_parts", [])),
            core_part=str(data.get("core_part", "")),
        )
        world_boss.register_boss_blueprint(bp)
        world_runtime.register_boss_preset(bp.preset, bp.max_hp)
        loaded.append(bp.preset)
    return loaded
