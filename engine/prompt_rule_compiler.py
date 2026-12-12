"""Deterministic natural-language to safe battlefield rule compiler."""

from __future__ import annotations

import argparse
import json
import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass


RULE_FORMAT = "rule-dsl/1"
ALLOWED_ACTIONS = frozenset(
    {
        "set_gravity",
        "set_time_scale",
        "set_invincible",
        "set_actor_scale",
        "heal",
        "spawn_black_hole",
        "spawn_actor",
        "cast_skill",
        "domain_clash",
        "force_phase",
    }
)
ALLOWED_ACTORS = frozenset({"gojo", "sukuna", "mahoraga", "current"})
ALLOWED_SKILLS = frozenset(
    {
        "lapse_blue",
        "reversal_red",
        "black_flash",
        "unlimited_purple",
        "unlimited_void",
        "falling_blossom_emotion",
        "shrink_domain",
        "terrain_vault",
        "malevolent_shrine",
        "world_cutting_slash",
        "dismantle",
        "cleave",
        "fuga_flame",
    }
)
ALLOWED_SPAWNS = frozenset({"mahoraga", "merged_beast_agito", "dual_scale_pivot"})
_ACTION_FIELDS = {
    "set_gravity": frozenset({"actor", "scale"}),
    "set_time_scale": frozenset({"scale"}),
    "set_invincible": frozenset({"actor", "seconds"}),
    "set_actor_scale": frozenset({"actor", "scale"}),
    "heal": frozenset({"actor", "fraction"}),
    "spawn_black_hole": frozenset({"target", "radius"}),
    "spawn_actor": frozenset({"preset", "faction"}),
    "cast_skill": frozenset({"actor", "skill"}),
    "domain_clash": frozenset(),
    "force_phase": frozenset({"phase"}),
}
_REQUIRED_FIELDS = {
    "set_gravity": frozenset({"scale"}),
    "set_time_scale": frozenset({"scale"}),
    "set_invincible": frozenset({"seconds"}),
    "set_actor_scale": frozenset({"scale"}),
    "heal": frozenset({"fraction"}),
    "spawn_black_hole": frozenset({"target", "radius"}),
    "spawn_actor": frozenset({"preset"}),
    "cast_skill": frozenset({"skill"}),
    "domain_clash": frozenset(),
    "force_phase": frozenset({"phase"}),
}
_NUMBER_BOUNDS = {
    ("set_gravity", "scale"): (-4.0, 4.0),
    ("set_time_scale", "scale"): (0.05, 1.0),
    ("set_invincible", "seconds"): (0.5, 20.0),
    ("set_actor_scale", "scale"): (0.35, 3.0),
    ("heal", "fraction"): (0.0, 1.0),
    ("spawn_black_hole", "radius"): (3.0, 48.0),
    ("force_phase", "phase"): (1.0, 4.0),
}


@dataclass(frozen=True)
class CompileResult:
    program: dict
    provider: str
    summary: str


def _actor_from_text(text: str) -> str:
    lower = text.lower()
    if any(alias in lower for alias in ("五条", "gojo")):
        return "gojo"
    if any(alias in lower for alias in ("宿傩", "sukuna")):
        return "sukuna"
    if any(alias in lower for alias in ("魔虚罗", "mahoraga")):
        return "mahoraga"
    return "current"


def _skill_from_text(text: str) -> str:
    lower = text.lower()
    aliases = (
        (("无限制茈", "虚式", "紫色", "hollow purple", "unlimited purple"), "unlimited_purple"),
        (("世界斩", "空间斩", "world slash", "world cutting"), "world_cutting_slash"),
        (("黑闪", "black flash"), "black_flash"),
        (("无量", "空处", "unlimited void"), "unlimited_void"),
        (("伏魔", "御厨子", "malevolent shrine"), "malevolent_shrine"),
        (("灶", "fuga"), "fuga_flame"),
        (("赫", "reversal red"), "reversal_red"),
        (("苍", "lapse blue"), "lapse_blue"),
        (("捌", "cleave"), "cleave"),
        (("解", "dismantle"), "dismantle"),
    )
    for words, skill in aliases:
        if any(word in lower for word in words):
            return skill
    return ""


def _number(text: str, patterns: tuple[str, ...], default=None):
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            try:
                return float(match.group(1))
            except (TypeError, ValueError):
                continue
    return default


def _bounded_number(value, field: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field} must be finite")
    return number


def _choice(value, allowed: frozenset[str], field: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"unknown {field}")
    return value


def _validate_program(program: Mapping, source: str) -> dict:
    if program.get("format") != RULE_FORMAT:
        raise ValueError("compiled rule format must be rule-dsl/1")
    actions = program.get("actions")
    if not isinstance(actions, list) or not actions:
        raise ValueError("compiled rule requires a non-empty actions array")
    clean_actions = []
    for action in actions:
        if not isinstance(action, Mapping) or action.get("type") not in ALLOWED_ACTIONS:
            raise ValueError(f"unsupported action: {action!r}")
        kind = str(action["type"])
        missing = _REQUIRED_FIELDS[kind] - set(action)
        if missing:
            raise ValueError(f"{kind} requires {sorted(missing)}")
        clean = {
            "type": kind,
            **{field: action[field] for field in _ACTION_FIELDS[kind] if field in action},
        }
        if "actor" in clean:
            clean["actor"] = _choice(clean["actor"], ALLOWED_ACTORS, "actor")
        if "skill" in clean:
            clean["skill"] = _choice(clean["skill"], ALLOWED_SKILLS, "skill")
        if "preset" in clean:
            clean["preset"] = _choice(clean["preset"], ALLOWED_SPAWNS, "spawn preset")
        if "target" in clean and clean["target"] != "nearest_building":
            raise ValueError("unknown spawn target")
        if "faction" in clean:
            clean["faction"] = _choice(
                clean["faction"],
                frozenset({"sukuna", "gojo"}),
                "faction",
            )
        for (numeric_kind, field), (lower, upper) in _NUMBER_BOUNDS.items():
            if numeric_kind != kind or field not in clean:
                continue
            number = _bounded_number(clean[field], field)
            clean[field] = (
                int(max(lower, min(upper, number)))
                if field == "phase"
                else max(lower, min(upper, number))
            )
        clean_actions.append(clean)
    return {
        "format": RULE_FORMAT,
        "source": source[:240],
        "actions": clean_actions,
    }


def compile_prompt(
    prompt: str,
    llm_provider: Callable[[str], Mapping] | None = None,
) -> CompileResult:
    text = " ".join(str(prompt or "").strip().split())
    if not text:
        raise ValueError("prompt_rule requires prompt")
    if len(text) > 240:
        raise ValueError("prompt_rule is limited to 240 characters")

    if llm_provider is not None:
        program = _validate_program(llm_provider(text), text)
        return CompileResult(
            program=program,
            provider="llm",
            summary=_summarize(program["actions"]),
        )

    lower = text.lower()
    actions: list[dict] = []
    actor = _actor_from_text(text)

    scale = _number(
        text,
        (
            r"(?:体型|大小|身高|size).*?(\d+(?:\.\d+)?)\s*(?:倍|x)",
            r"scale.*?(\d+(?:\.\d+)?)",
        ),
    )
    if scale is not None:
        actions.append(
            {
                "type": "set_actor_scale",
                "actor": actor,
                "scale": max(0.35, min(3.0, scale)),
            }
        )

    gravity = None
    if any(word in text for word in ("重力减半", "gravity half", "half gravity")):
        gravity = 0.5
    elif any(word in text for word in ("零重力", "zero gravity")):
        gravity = 0.0
    elif any(word in text for word in ("反重力", "anti gravity", "reverse gravity")):
        gravity = -1.0
    elif any(word in text for word in ("重力翻倍", "double gravity")):
        gravity = 2.0
    elif any(word in text for word in ("重力", "gravity")):
        gravity = _number(
            text,
            (
                r"(\d+(?:\.\d+)?)\s*(?:倍重力|g)",
                r"gravity.*?(\d+(?:\.\d+)?)",
            ),
            default=1.0,
        )
    if gravity is not None:
        actions.append(
            {
                "type": "set_gravity",
                "actor": actor,
                "scale": max(-4.0, min(4.0, gravity)),
            }
        )

    if (
        any(word in text for word in ("子弹时间", "慢动作", "slow motion", "slowmo"))
        or re.search(r"0\.\d+\s*x", text, flags=re.IGNORECASE)
    ):
        duration_scale = _number(
            text,
            (r"(0\.\d+)\s*x",),
            default=0.25,
        )
        actions.append(
            {
                "type": "set_time_scale",
                "scale": max(0.05, min(1.0, duration_scale)),
            }
        )

    if any(word in text for word in ("无敌", "invincible", "untouchable")):
        seconds = _number(
            text,
            (r"(\d+(?:\.\d+)?)\s*(?:秒|s\b)",),
            default=6.0,
        )
        actions.append(
            {
                "type": "set_invincible",
                "actor": actor,
                "seconds": max(0.5, min(20.0, seconds)),
            }
        )

    if any(word in text for word in ("满血", "回满", "full heal", "heal full", "治疗")):
        actions.append({"type": "heal", "actor": actor, "fraction": 1.0})

    if any(word in text for word in ("黑洞", "black hole")):
        actions.append(
            {
                "type": "spawn_black_hole",
                "target": "nearest_building",
                "radius": 13.0,
            }
        )

    if any(word in text for word in ("召唤魔虚罗", "summon mahoraga")):
        actions.append(
            {
                "type": "spawn_actor",
                "preset": "mahoraga",
                "faction": "sukuna",
            }
        )
    if any(word in text for word in ("召唤颚吐", "summon agito")):
        actions.append(
            {
                "type": "spawn_actor",
                "preset": "merged_beast_agito",
                "faction": "sukuna",
            }
        )
    if any(word in text for word in ("召唤双尺枢机", "双尺枢机")) or any(
        word in lower for word in ("summon dual scale", "dual_scale_pivot")
    ):
        actions.append(
            {
                "type": "spawn_actor",
                "preset": "dual_scale_pivot",
                "faction": "sukuna",
            }
        )

    if "对波" in text or "domain clash" in lower:
        actions.append({"type": "domain_clash"})
    if any(tok in lower for tok in ("落花之情", "落花", "falling blossom", "fbe")):
        actions.append({"type": "cast_skill", "actor": "gojo", "skill": "falling_blossom_emotion"})
    if any(tok in lower for tok in ("缩小领域", "缩域", "篮球领域", "紧凑结界", "compact domain", "shrink domain")):
        actions.append({"type": "cast_skill", "actor": "gojo", "skill": "shrink_domain"})
    if any(tok in lower for tok in ("借楼突击", "地形突击", "借楼拉扯", "地形拉扯", "苍位移", "苍瞬移", "terrain vault")):
        who = "sukuna" if ("宿傩" in lower or "sukuna" in lower) else "gojo"
        actions.append({"type": "cast_skill", "actor": who, "skill": "terrain_vault"})
    skill = _skill_from_text(text)
    if skill:
        actions.append({"type": "cast_skill", "actor": actor, "skill": skill})

    if "三阶段" in text or "phase 3" in lower:
        actions.append({"type": "force_phase", "phase": 3})
    elif "四阶段" in text or "phase 4" in lower:
        actions.append({"type": "force_phase", "phase": 4})

    if not actions:
        raise ValueError("no supported battlefield rule was found")
    program = _validate_program(
        {
            "format": RULE_FORMAT,
            "source": text,
            "actions": actions,
        },
        text,
    )
    return CompileResult(
        program=program,
        provider="local",
        summary=_summarize(actions),
    )


def _summarize(actions: list[Mapping]) -> str:
    labels = []
    for action in actions:
        kind = action["type"]
        if kind == "cast_skill":
            labels.append(str(action["skill"]).replace("_", " ").upper())
        elif kind == "set_gravity":
            labels.append(f"GRAVITY {float(action['scale']):+.2f}G")
        elif kind == "set_time_scale":
            labels.append(f"TIME {float(action['scale']):.2f}x")
        elif kind == "set_invincible":
            labels.append(f"INVINCIBLE {float(action['seconds']):.1f}s")
        elif kind == "heal":
            labels.append("FULL HEAL")
        elif kind == "spawn_black_hole":
            labels.append("BLACK HOLE")
        elif kind == "spawn_actor":
            labels.append(str(action["preset"]).replace("_", " ").upper())
        elif kind == "set_actor_scale":
            labels.append(f"SIZE {float(action['scale']):.2f}x")
        elif kind == "domain_clash":
            labels.append("DOMAIN CLASH")
        elif kind == "force_phase":
            labels.append(f"PHASE {action['phase']}")
    return " / ".join(labels) or "RULE INJECTED"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("prompt")
    args = parser.parse_args()
    result = compile_prompt(args.prompt)
    print(json.dumps(result.program, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
