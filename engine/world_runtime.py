"""Versioned, atomic runtime documents shared by the game and monster console."""

from __future__ import annotations

import json
import math
import os
import tempfile
import time
import uuid
from pathlib import Path

import skill_composition


ROSTER_FORMAT = "world-roster/1"
SAVE_FORMAT = "world-save/1"
RUNTIME_FORMAT = "world-runtime/1"
LOADOUT_FORMAT = "skill-loadout/1"
LOADOUT_SLOTS = ("left", "right", "1", "2", "3", "4", "5")
PRESETS = (
    "warden",
    "thrall",
    "colossus",
    "mahoraga",
    "sukuna_vessel",
    "mirror_phantom",
    "abyss_seraph",
)
_DYNAMIC_BOSS_HP: dict[str, float] = {}


def register_boss_preset(preset: str, max_hp: float):
    global PRESETS
    if preset not in PRESETS:
        PRESETS = (*PRESETS, preset)
    _DYNAMIC_BOSS_HP[preset] = float(max_hp)


def default_runtime_dir():
    return Path(__file__).resolve().parent.parent / "tmp" / "world-game"


def _finite_number(value, name, minimum=None, maximum=None):
    if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(f"{name} must be a finite number")
    value = float(value)
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be at most {maximum}")
    return value


def atomic_write_json(path, document):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.stem}.",
        suffix=".tmp",
        delete=False,
    )
    try:
        json.dump(document, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.close()
        os.replace(handle.name, path)
    finally:
        if not handle.closed:
            handle.close()
        if os.path.exists(handle.name):
            os.unlink(handle.name)


def load_json(path, default):
    path = Path(path)
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def validate_roster(document, *, seed=None):
    if not isinstance(document, dict):
        raise TypeError("world roster must be a JSON object")
    if document.get("format") != ROSTER_FORMAT:
        raise ValueError("unsupported world roster format")
    revision = document.get("revision")
    if not isinstance(revision, int) or revision < 1:
        raise ValueError("world roster revision must be a positive integer")
    spawns = document.get("spawns")
    if not isinstance(spawns, list):
        raise TypeError("world roster spawns must be an array")
    identifiers = set()
    for spawn in spawns:
        if not isinstance(spawn, dict):
            raise TypeError("each world roster spawn must be an object")
        identifier = spawn.get("id")
        if not isinstance(identifier, str) or not identifier.strip():
            raise ValueError("each spawn requires a non-empty id")
        if identifier in identifiers:
            raise ValueError(f"duplicate spawn id: {identifier}")
        identifiers.add(identifier)
        preset = spawn.get("preset", "custom")
        if preset not in (*PRESETS, "custom", "mesh"):
            raise ValueError(f"unknown spawn preset: {preset!r}")
        anchor = spawn.get("anchor")
        if (
            not isinstance(anchor, list)
            or len(anchor) != 2
            or any(not isinstance(value, (int, float)) for value in anchor)
        ):
            raise ValueError("spawn anchor must be [x, z]")
        _finite_number(spawn.get("hp", 100.0), "hp", 1.0, 100000.0)
        _finite_number(spawn.get("speed", 1.0), "speed", 0.05, 8.0)
        _finite_number(spawn.get("size", 1.0), "size", 0.2, 5.0)
        if spawn.get("builtin") not in (None, False, True):
            raise ValueError("builtin must be boolean when present")
        plan = spawn.get("plan")
        if preset == "custom":
            if not isinstance(plan, dict):
                raise ValueError("custom spawns require a semantic model plan")
            import semantic_plan

            semantic_plan.validate_plan(plan)
        elif preset == "mesh":
            mesh_path = spawn.get("mesh_path")
            if not isinstance(mesh_path, str) or not mesh_path.strip():
                raise ValueError("mesh spawns require a non-empty mesh_path")
    command = document.get("command")
    if command is not None:
        if not isinstance(command, dict):
            raise TypeError("world roster command must be an object")
        if command.get("kind") not in ("rechallenge-colossus",):
            raise ValueError("unknown world roster command")
        if not isinstance(command.get("nonce"), int):
            raise ValueError("world roster command requires an integer nonce")
    if seed is not None and not spawns:
        document = dict(seed)
    return document


def default_roster(spawns):
    return {
        "format": ROSTER_FORMAT,
        "revision": 1,
        "spawns": list(spawns),
    }


def load_roster(path, seed_spawns):
    default = default_roster(seed_spawns)
    document = load_json(path, default)
    try:
        return validate_roster(document, seed=default)
    except (TypeError, ValueError):
        return default


def next_roster(document, spawns, command=None):
    updated = {
        "format": ROSTER_FORMAT,
        "revision": int(document.get("revision", 0)) + 1,
        "spawns": list(spawns),
    }
    if command is not None:
        updated["command"] = dict(command)
    return updated


def basic_spawn(
    preset,
    *,
    anchor,
    hp=None,
    speed=1.0,
    size=1.0,
    identifier=None,
    faction="hostile",
    ai_archetype="auto",
):
    if preset not in PRESETS:
        raise ValueError(f"unknown preset: {preset!r}")
    default_hp = {
        "warden": 180.0,
        "thrall": 24.0,
        "colossus": 750.0,
        "mahoraga": 1200.0,
        "sukuna_vessel": 980.0,
        "mirror_phantom": 640.0,
        "abyss_seraph": 1600.0,
        **_DYNAMIC_BOSS_HP,
    }[preset]
    return {
        "id": identifier or f"{preset}-{uuid.uuid4().hex[:12]}",
        "preset": preset,
        "anchor": [round(float(anchor[0]), 3), round(float(anchor[1]), 3)],
        "hp": float(default_hp if hp is None else hp),
        "speed": float(speed),
        "size": float(size),
        "builtin": False,
        "faction": str(faction),
        "ai_archetype": str(ai_archetype),
    }


def mesh_spawn(
    mesh_path,
    *,
    anchor,
    hp=1400.0,
    speed=1.0,
    size=1.0,
    sample_count=8000,
    target_height=18.0,
    identifier=None,
):
    path_str = str(mesh_path).strip()
    if not path_str:
        raise ValueError("mesh_path must be a non-empty path")
    stem = Path(path_str).stem or "model"
    return {
        "id": identifier or f"mesh-{stem}-{uuid.uuid4().hex[:10]}",
        "preset": "mesh",
        "mesh_path": path_str,
        "sample_count": int(sample_count),
        "target_height": float(target_height),
        "anchor": [round(float(anchor[0]), 3), round(float(anchor[1]), 3)],
        "hp": float(hp),
        "speed": float(speed),
        "size": float(size),
        "builtin": False,
    }


def custom_spawn(plan, *, anchor, hp=100.0, speed=1.0, size=1.0):
    import semantic_plan

    semantic_plan.validate_plan(plan)
    return {
        "id": f"custom-{plan['entity']['id']}-{uuid.uuid4().hex[:10]}",
        "preset": "custom",
        "anchor": [round(float(anchor[0]), 3), round(float(anchor[1]), 3)],
        "hp": float(hp),
        "speed": float(speed),
        "size": float(size),
        "builtin": False,
        "plan": plan,
    }


def default_save():
    return {
        "format": SAVE_FORMAT,
        "first_heart_collected": False,
        "boss_defeated": False,
        "heart_pending": False,
        "challenges_started": 0,
        "fastest_time_seconds": None,
    }


def validate_save(document):
    if not isinstance(document, dict) or document.get("format") != SAVE_FORMAT:
        raise ValueError("unsupported world save format")
    for key in ("first_heart_collected", "boss_defeated", "heart_pending"):
        if not isinstance(document.get(key), bool):
            raise ValueError(f"{key} must be boolean")
    attempts = document.get("challenges_started")
    if not isinstance(attempts, int) or attempts < 0:
        raise ValueError("challenges_started must be a non-negative integer")
    fastest = document.get("fastest_time_seconds")
    if fastest is not None:
        _finite_number(fastest, "fastest_time_seconds", 0.0)
    return document


def load_save(path):
    default = default_save()
    document = load_json(path, default)
    try:
        return validate_save(document)
    except (TypeError, ValueError):
        return default


def default_loadout():
    return {
        "format": LOADOUT_FORMAT,
        "revision": 1,
        "left": ["spatial_slash"],
        "right": ["golden_chain", "restore_heal"],
        "1": [
            "spatial_slash",
            "black_hole",
            "arcane_impact",
            "arcane_domain",
            "power_buff",
        ],
        "2": ["lapse_blue", "reversal_red", "hollow_purple"],
        "3": ["unlimited_void", "limitless_infinity", "time_rewind"],
        "4": ["cleave", "dismantle", "world_cutting_slash"],
        "5": ["malevolent_shrine", "fuga_flame", "power_buff"],
    }


def validate_loadout(document):
    if not isinstance(document, dict) or document.get("format") != LOADOUT_FORMAT:
        raise ValueError("unsupported skill loadout format")
    if not isinstance(document.get("revision"), int):
        raise ValueError("skill loadout revision must be an integer")
    max_comp = skill_composition.MAX_SLOT_COMPONENTS
    for slot in LOADOUT_SLOTS:
        if slot not in ("left", "right") and slot not in document:
            continue
        comps = document.get(slot)
        if not isinstance(comps, list) or not 1 <= len(comps) <= max_comp:
            raise ValueError(f"{slot} must contain 1 to {max_comp} components")
        if any(c not in skill_composition.COMPONENTS for c in comps):
            raise ValueError(f"{slot} contains an unknown skill component")
    return document


def load_loadout(path):
    default = default_loadout()
    document = load_json(path, default)
    try:
        validated = validate_loadout(document)
    except (TypeError, ValueError):
        return default
    # Backfill numeric hotkeys 1-5 for older 2-slot loadout files.
    merged = dict(validated)
    for slot in ("1", "2", "3", "4", "5"):
        merged.setdefault(slot, list(default[slot]))
    return merged


def load_runtime(path):
    document = load_json(path, {})
    if (
        not isinstance(document, dict)
        or document.get("format") != RUNTIME_FORMAT
        or not isinstance(document.get("player"), list)
        or len(document["player"]) != 3
        or not isinstance(document.get("crosshair"), list)
        or len(document["crosshair"]) != 2
    ):
        return None
    return document


def save_runtime(path, *, player, crosshair, boss_state, loadout=None):
    atomic_write_json(path, {
        "format": RUNTIME_FORMAT,
        "updated_at": time.time(),
        "player": [round(float(value), 3) for value in player],
        "crosshair": [round(float(value), 3) for value in crosshair],
        "boss_state": boss_state,
        "loadout": loadout,
    })
