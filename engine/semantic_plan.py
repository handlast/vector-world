"""Compile compact LLM-authored object plans into semantic glyph geometry."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import glyph_vectors as gv
import representative_models
import semantic_composition
import visual_director


PLAN_FORMAT = "semantic-model-plan/1"
PRIMITIVES = {
    "ellipsoid": {
        "required": ("center", "radii", "part"),
        "affordances": (
            "body-mass", "shell", "organic-volume", "lens", "joint",
        ),
    },
    "cylinder": {
        "required": ("center", "radius", "length", "axis", "part"),
        "affordances": (
            "boiler", "pipe", "column", "limb-core", "machine-body",
        ),
    },
    "box": {
        "required": ("center", "size", "part"),
        "affordances": (
            "building", "cab", "crate", "machine-enclosure", "platform",
        ),
    },
    "tube": {
        "required": ("points", "radii", "bones", "part"),
        "affordances": (
            "articulated-limb", "tentacle", "cable", "pipe", "branch",
        ),
    },
    "disc": {
        "required": ("center", "radius", "thickness", "part"),
        "affordances": (
            "wheel", "portal", "mirror", "seal", "dial",
        ),
    },
    "bar": {
        "required": ("start", "end", "width", "z", "part"),
        "affordances": (
            "truss", "connecting-rod", "spoke", "weapon", "beam",
        ),
    },
    "ring": {
        "required": ("radius", "count", "part"),
        "affordances": (
            "magic-circle", "wheel-rim", "halo", "collar", "orbital-path",
        ),
    },
}


def plan_schema():
    """Return the compact contract an LLM should emit."""
    return {
        "format": PLAN_FORMAT,
        "purpose": (
            "Describe parts, joints and primitive geometry. The local compiler "
            "expands this compact plan into every glyph vector."
        ),
        "coordinate_system": {
            "axes": ["x_forward", "y_up", "z_toward_viewer"],
            "rotation_order": ["Rz", "Ry", "Rx"],
            "unit": "glyph-column",
        },
        "weights": (
            "Fixed surfaces use weights [[bone, amount], ...] summing to 1. "
            "Tubes use bones [segment_bone, ...]."
        ),
        "primitives": {
            name: {
                "required": list(spec["required"]),
                "affordances": list(spec["affordances"]),
            }
            for name, spec in PRIMITIVES.items()
        },
        "steps": [
            "describe entity identity and category",
            "declare bones and parent joints",
            "choose geometric and material primitives",
            "use part names recognized by the shared visual material contract",
            "let semantic_composition infer sockets and safe actions",
            "query individual glyphs only when explanation is needed",
        ],
        "visual_contract": {
            "required": "every primitive.part must resolve to a known visual class",
            "audit": "visual_director.audit_materials(parts, context)",
            "safe_fallback": "unknown parts are rejected before compilation",
        },
    }


def _require(mapping, key, expected=None):
    if key not in mapping:
        raise ValueError(f"缺少字段: {key}")
    value = mapping[key]
    if expected is not None and not isinstance(value, expected):
        raise TypeError(f"{key} 类型应为 {expected}")
    return value


def validate_plan(plan):
    if not isinstance(plan, dict):
        raise TypeError("建模计划必须是 JSON 对象")
    if plan.get("format") != PLAN_FORMAT:
        raise ValueError(f"未知建模计划格式: {plan.get('format')!r}")
    entity = _require(plan, "entity", dict)
    for key in ("id", "name", "kind", "material"):
        _require(entity, key, str)
    composition = _require(plan, "composition", dict)
    for key in ("category", "behavior", "collision"):
        _require(composition, key, str)
    bones = plan.get("bones", [])
    if not isinstance(bones, list):
        raise TypeError("bones 必须是数组")
    for bone in bones:
        if not isinstance(bone, dict):
            raise TypeError("每个骨骼必须是对象")
        for key in ("id", "position"):
            _require(bone, key)
    operations = _require(plan, "primitives", list)
    if not operations:
        raise ValueError("建模计划至少需要一个几何原语")
    for operation in operations:
        if not isinstance(operation, dict):
            raise TypeError("每个几何原语必须是对象")
        kind = _require(operation, "op", str)
        if kind not in PRIMITIVES:
            raise ValueError(f"未知几何原语: {kind}")
        for key in PRIMITIVES[kind]["required"]:
            _require(operation, key)
    context = " ".join(
        str(entity.get(key, ""))
        for key in ("kind", "material", "name", "description")
    )
    unknown = sorted({
        operation["part"]
        for operation in operations
        if visual_director.classify_material(operation["part"], context)
        == "unknown"
    })
    if unknown:
        raise ValueError(
            "unknown visual material parts: "
            + ", ".join(unknown)
            + "; use semantic names such as stone-floor, creature-arm, "
            "magic-effect or tower-window"
        )
    return plan


def _weights(operation):
    values = operation.get("weights", [["body", 1.0]])
    result = []
    for item in values:
        if (
            not isinstance(item, list)
            or len(item) != 2
            or not isinstance(item[0], str)
            or not isinstance(item[1], (int, float))
        ):
            raise TypeError("weights 必须形如 [[bone, amount], ...]")
        result.append((item[0], float(item[1])))
    if abs(sum(weight for _, weight in result) - 1.0) > 1e-6:
        raise ValueError("weights 总和必须为 1")
    return tuple(result)


def _common(operation, assembly):
    return {
        "part": operation["part"],
        "role": operation.get("role", "surface"),
        "material": operation.get("material", assembly.material),
    }


def compile_plan(plan):
    """Compile a compact semantic plan into a queryable VectorEntity asset."""
    validate_plan(plan)
    entity_spec = plan["entity"]
    composition = plan["composition"]
    assembly = representative_models.Assembly(
        entity_spec["id"],
        entity_spec["name"],
        entity_spec["kind"],
        entity_spec["material"],
        entity_spec.get("description", ""),
    )
    for bone in plan.get("bones", []):
        if bone["id"] == "body":
            assembly.bones[0] = gv.Bone(
                "body", None, tuple(float(value) for value in bone["position"]),
            )
        else:
            assembly.bone(
                bone["id"],
                bone.get("parent", "body"),
                tuple(float(value) for value in bone["position"]),
            )
    for operation in plan["primitives"]:
        kind = operation["op"]
        common = _common(operation, assembly)
        if kind == "ellipsoid":
            assembly.add_ellipsoid(
                operation["center"],
                operation["radii"],
                **common,
                top_color=operation.get("top_color", operation.get("color", "#d8e4df")),
                side_color=operation.get("side_color", operation.get("color", "#9fb7b8")),
                bottom_color=operation.get(
                    "bottom_color", operation.get("color", "#667c82")
                ),
                bones=_weights(operation),
                latitude_steps=operation.get("latitude_steps", 10),
                longitude_steps=operation.get("longitude_steps", 24),
            )
        elif kind == "cylinder":
            assembly.add_cylinder(
                operation["center"],
                operation["radius"],
                operation["length"],
                axis=operation["axis"],
                **common,
                color=operation.get("color", "#9b493d"),
                accent=operation.get("accent", "#e2b46d"),
                sections=operation.get("sections", 14),
                ring_size=operation.get("ring_size", 20),
                bones=_weights(operation),
            )
        elif kind == "box":
            assembly.add_box(
                operation["center"],
                operation["size"],
                **common,
                color=operation.get("color", "#385b68"),
                edge_color=operation.get("edge_color", "#d7aa65"),
                step=operation.get("step", 1.4),
                bones=_weights(operation),
            )
        elif kind == "tube":
            assembly.add_tube(
                operation["points"],
                operation["radii"],
                **common,
                color=operation.get("color", "#c6533c"),
                bones=operation["bones"],
                ring_size=operation.get("ring_size", 7),
            )
        elif kind == "disc":
            assembly.add_disc(
                operation["center"],
                operation["radius"],
                operation["thickness"],
                **common,
                color=operation.get("color", "#4b5960"),
                rim_color=operation.get("rim_color", "#d4a65f"),
                weights=_weights(operation),
                rings=operation.get("rings", 5),
                ring_size=operation.get("ring_size", 28),
            )
        elif kind == "bar":
            assembly.add_bar(
                operation["start"],
                operation["end"],
                operation["width"],
                z=operation["z"],
                **common,
                color=operation.get("color", "#d7e0dd"),
                weights=_weights(operation),
                samples=operation.get("samples", 18),
            )
        elif kind == "ring":
            assembly.add_ring(
                operation["radius"],
                operation["count"],
                **common,
                color=operation.get("color", "#74b9ff"),
                char=operation.get("char", "·"),
                weights=_weights(operation),
                phase=operation.get("phase", 0.0),
            )
    return assembly.finish(
        category=composition["category"],
        behavior=composition["behavior"],
        collision=composition["collision"],
        identity=composition.get("identity", ()),
    )


def main():
    parser = argparse.ArgumentParser(
        description="Compile a semantic object plan into glyph geometry."
    )
    parser.add_argument("plan", nargs="?", type=Path)
    parser.add_argument("--schema", action="store_true")
    parser.add_argument("--glyph", type=int)
    args = parser.parse_args()
    if args.schema:
        print(json.dumps(plan_schema(), ensure_ascii=False, indent=2))
        return
    if args.plan is None:
        parser.error("需要 plan.json，或使用 --schema")
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    asset = compile_plan(plan)
    result = asset.document
    if args.glyph is not None:
        result = semantic_composition.describe_glyph(
            asset.entity, asset.document, args.glyph,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
