"""Machine-readable glyph semantics, composable actions and attachment rules."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import glyph_vectors as gv


PROTOCOL = "semantic-composition/1"
MOTION_FORMAT = gv.MOTION_FORMAT

GLYPH_FIELDS = {
    "position": {
        "semantics": "surface sample in entity-local glyph space",
        "axes": ["x_tail_to_head", "y_down_to_up", "z_back_to_front"],
        "unit": "one character column horizontally",
    },
    "normal": {
        "semantics": "unit outward surface direction used for lighting",
        "space": "entity_local",
    },
    "char": {
        "semantics": "one raster glyph selected by the parametric compiler",
        "ink_density": "solid > shade > organic > contour",
    },
    "color": {
        "semantics": "material albedo before view-space lighting",
    },
    "alpha": {
        "semantics": "per-glyph opacity in the range 1..255",
    },
    "weights": {
        "semantics": "normalized bone influence used for deformation",
        "sum": 1.0,
    },
    "part": {
        "semantics": "stable semantic part id declared by this object",
    },
}

CHARACTER_CLASSES = (
    {
        "id": "solid",
        "glyphs": ["█", "▓"],
        "meaning": "closed or strongly lit mass; use for volume, not empty outline",
        "affordances": ["volume", "body-mass", "armor", "building-structure"],
    },
    {
        "id": "shade",
        "glyphs": ["▒", "░"],
        "meaning": "surface shading and translucent membrane",
        "affordances": ["curvature", "soft-body", "membrane", "depth-shading"],
    },
    {
        "id": "contour",
        "glyphs": ["/", "\\", "-", "|", "─", "="],
        "meaning": "silhouette, hard edge or directional surface seam",
        "affordances": ["silhouette", "rim-light", "seam", "directional-edge"],
    },
    {
        "id": "organic",
        "glyphs": ["~", "≈", "≋", "·", ":"],
        "meaning": "soft tissue, motion or open water within a body part",
        "affordances": ["surface-pattern", "motion", "current", "texture"],
    },
    {
        "id": "sensor",
        "glyphs": ["◉", "◎", "●", "◦"],
        "meaning": "eye, lens, beacon or other perceivable sensor",
        "affordances": ["focal-point", "eye", "light", "perception"],
    },
    {
        "id": "point",
        "glyphs": ["^", "v", "✦", "◇", "△", "▽", "⊕", "☾", "☼", "✧", "◆"],
        "meaning": "spike, tooth, rune, spark or deliberate focal detail",
        "affordances": ["spike", "tooth", "rune", "spark", "focal-detail"],
    },
)

_CHAR_CLASS = {
    glyph: item["id"]
    for item in CHARACTER_CLASSES
    for glyph in item["glyphs"]
}
_CHAR_CLASS_INFO = {item["id"]: item for item in CHARACTER_CLASSES}
_ROLE_AFFORDANCES = {
    "body": ["support", "surface", "carry-attachment"],
    "head": ["identity", "mouth", "direction"],
    "mouth": ["intake", "emit", "mouthpiece"],
    "sensor": ["perception", "focal-point", "light"],
    "fin": ["stabilize", "propel", "display"],
    "limb": ["articulate", "grasp", "strike"],
    "light": ["illuminate", "lure", "signal"],
    "protection": ["defend", "spike", "shell"],
    "magic": ["rotate", "channel", "seal"],
    "mechanism": ["drive", "rotate", "transmit-force"],
    "foundation": ["support", "ground", "anchor"],
    "structure": ["enclose", "span", "carry-load"],
    "surface": ["decorate", "seam", "texture"],
}
_COLLISIONS = {"aabb", "ellipse", "capsule", "disc", "mesh"}
_KERNELS = {
    "undulate",
    "limb-wave",
    "rotate",
    "counter-rotate",
    "pulse",
    "float",
}


@dataclass(frozen=True)
class CompositionResult:
    entity: gv.VectorEntity
    document: dict


def _number_parameter(default, minimum, maximum, meaning):
    return {
        "type": "number",
        "default": default,
        "minimum": minimum,
        "maximum": maximum,
        "meaning": meaning,
    }


def _bounds(glyphs):
    values = [glyph.position for glyph in glyphs]
    return {
        "min": [round(min(axis), 4) for axis in zip(*values)],
        "max": [round(max(axis), 4) for axis in zip(*values)],
        "center": [
            round(sum(axis) / len(values), 4) for axis in zip(*values)
        ],
    }


def _fallback_role(identifier):
    if identifier == "body":
        return "body"
    if identifier in {"head", "jaw"}:
        return "head"
    if identifier.startswith(("eye", "sensor")):
        return "sensor"
    if identifier.startswith(("arm", "claw", "leg", "limb", "tail")):
        return "limb"
    if (
        "fin" in identifier
        or "crest" in identifier
        or "spine-ray" in identifier
        or identifier.startswith("wing-")
    ):
        return "fin"
    if identifier.startswith(("tooth", "spike", "pincer")):
        return "protection"
    if identifier.startswith(("boiler", "cabin", "chassis")):
        return "body"
    if identifier.startswith(("wheel", "crank", "piston", "rod")):
        return "mechanism"
    if identifier in {"ring", "core"}:
        return "magic"
    if identifier in {
        "foundation", "structure", "ornament", "mechanism"
    }:
        return identifier
    return "surface"


def _part_table(entity, declarations=()):
    declared = {item["id"]: dict(item) for item in declarations}
    grouped = {}
    for glyph in entity.glyphs:
        grouped.setdefault(glyph.part, []).append(glyph)
    result = []
    for identifier in sorted(grouped):
        glyphs = grouped[identifier]
        info = declared.get(identifier, {})
        info.update({
            "id": identifier,
            "role": info.get("role", _fallback_role(identifier)),
            "material": info.get("material", entity.material),
            "glyph_count": len(glyphs),
            "bounds": _bounds(glyphs),
            "glyph_classes": sorted({
                _CHAR_CLASS.get(glyph.char, "custom") for glyph in glyphs
            }),
        })
        result.append(info)
    return result


def _part_map(parts):
    return {part["id"]: part for part in parts}


def _nearest_bone(glyph, fallback="body"):
    if not glyph.weights:
        return fallback
    return max(glyph.weights, key=lambda item: item[1])[0]


def _surface_direction(normal):
    directions = []
    for axis, positive, negative in (
        (0, "forward", "rearward"),
        (1, "dorsal", "ventral"),
        (2, "front", "back"),
    ):
        if normal[axis] > 0.35:
            directions.append(positive)
        elif normal[axis] < -0.35:
            directions.append(negative)
    return directions or ["tangent"]


def _part_local(glyph, part):
    bounds = part["bounds"]
    low, high = bounds["min"], bounds["max"]
    return {
        axis: round(
            (glyph.position[index] - low[index])
            / max(1e-9, high[index] - low[index]),
            4,
        )
        for index, axis in enumerate(("forward", "up", "toward_viewer"))
    }


def _socket(identifier, part, glyph, accepts, meaning, glyph_index):
    return {
        "id": identifier,
        "glyph_index": glyph_index,
        "part": part,
        "position": [round(value, 4) for value in glyph.position],
        "normal": [round(value, 5) for value in gv._normalize(glyph.normal)],
        "bone": _nearest_bone(glyph),
        "accepts": list(accepts),
        "meaning": meaning,
    }


def _infer_sockets(entity, parts):
    grouped = {}
    for glyph in entity.glyphs:
        grouped.setdefault(glyph.part, []).append(glyph)
    roles = {part["id"]: part["role"] for part in parts}
    body_ids = [
        identifier for identifier, role in roles.items()
        if role == "body" and identifier in grouped
    ] or sorted(grouped)
    root_part = body_ids[0]
    root = min(
        grouped[root_part],
        key=lambda glyph: math.dist(
            glyph.position, _part_map(parts)[root_part]["bounds"]["center"]
        ),
    )
    sockets = [
        _socket(
            "root",
            root_part,
            root,
            {"any"},
            "assembly origin for this object",
            next(
                index for index, glyph in enumerate(entity.glyphs)
                if glyph is root
            ),
        )
    ]
    head_ids = [
        identifier for identifier, role in roles.items()
        if role in {"head", "mouth"} and identifier in grouped
    ]
    if head_ids:
        mouth = max(grouped[head_ids[-1]], key=lambda glyph: glyph.position[0])
        sockets.append(_socket(
            "mouth", head_ids[-1], mouth,
            {"lure", "breath", "mouthpiece"},
            "forward-facing opening; local +x is outward",
            next(index for index, glyph in enumerate(entity.glyphs) if glyph is mouth),
        ))
    dorsal = [glyph for glyph in grouped[root_part] if glyph.normal[1] > 0.2]
    if dorsal:
        top = max(dorsal, key=lambda glyph: glyph.position[1])
        sockets.append(_socket(
            "dorsal", root_part, top,
            {"sensor", "rider", "growth", "fin"},
            "upper surface attachment",
            next(index for index, glyph in enumerate(entity.glyphs) if glyph is top),
        ))
    ventral = [glyph for glyph in grouped[root_part] if glyph.normal[1] < -0.2]
    if ventral:
        bottom = min(ventral, key=lambda glyph: glyph.position[1])
        sockets.append(_socket(
            "ventral", root_part, bottom,
            {"weapon", "anchor", "engine", "growth"},
            "lower surface attachment",
            next(index for index, glyph in enumerate(entity.glyphs) if glyph is bottom),
        ))
    rear = [glyph for glyph in grouped[root_part] if glyph.normal[0] < -0.2]
    if rear:
        aft = min(rear, key=lambda glyph: glyph.position[0])
        sockets.append(_socket(
            "rear", root_part, aft,
            {"engine", "tail", "fin", "weapon"},
            "rearward surface attachment",
            next(index for index, glyph in enumerate(entity.glyphs) if glyph is aft),
        ))
    return sockets


def _bone_ids(entity, *prefixes):
    return [
        bone.identifier for bone in entity.bones
        if any(bone.identifier.rsplit("/", 1)[-1] == prefix
               or bone.identifier.rsplit("/", 1)[-1].startswith(f"{prefix}-")
               for prefix in prefixes)
    ]


def _action_schema(mimetype, default, minimum, maximum, meaning):
    return _number_parameter(default, minimum, maximum, meaning)


def _infer_actions(entity, category, behavior):
    bones = {bone.identifier for bone in entity.bones}
    actions = []
    if category in {"animal", "machine", "magic", "artifact"}:
        actions.append({
            "id": "float",
            "kernel": "float",
            "bones": [],
            "effects": ["idle-motion"],
            "parameters": {
                "amplitude": _action_schema(
                    "number", 0.35, 0.0, 3.0,
                    "vertical displacement in glyph units",
                ),
                "frequency": _action_schema(
                    "number", 0.12, 0.0, 2.0,
                    "cycles per second",
                ),
            },
        })
    spines = _bone_ids(entity, "spine")
    if len(spines) >= 2:
        actions.append({
            "id": "swim",
            "kernel": "undulate",
            "bones": spines[1:],
            "effects": ["locomotion", "soft-body-wave"],
            "parameters": {
                "amplitude": _action_schema(
                    "number", 0.16, 0.0, 0.6,
                    "bone rotation in radians",
                ),
                "frequency": _action_schema(
                    "number", 0.72, 0.0, 4.0,
                    "cycles per second",
                ),
                "phase_step": _action_schema(
                    "number", 0.78, -math.pi, math.pi,
                    "phase delay between consecutive bones",
                ),
            },
        })
    limbs = [
        identifier for identifier in sorted(bones)
        if identifier.rsplit("/", 1)[-1] == "tail"
        or identifier.rsplit("/", 1)[-1].startswith(
            (
                "arm-", "tentacle-", "oral-arm-", "tail-", "wing-",
                "claw-", "leg-", "crest-", "spine-ray-", "dorsal-ray-",
                "branch-", "ear-",
            )
        )
    ]
    if limbs:
        actions.append({
            "id": "limb-wave",
            "kernel": "limb-wave",
            "bones": limbs,
            "effects": ["articulated-motion", behavior],
            "parameters": {
                "amplitude": _action_schema(
                    "number", 0.35, 0.0, 1.2,
                    "limb rotation in radians",
                ),
                "frequency": _action_schema(
                    "number", 0.85, 0.0, 5.0,
                    "cycles per second",
                ),
                "phase_step": _action_schema(
                    "number", 0.65, -math.pi, math.pi,
                    "alternating phase between limbs",
                ),
            },
        })
    rotary = _bone_ids(entity, "screw", "core", "needle", "wheel", "crank")
    if rotary:
        actions.append({
            "id": "rotate",
            "kernel": "rotate",
            "bones": rotary,
            "effects": ["continuous-rotation"],
            "parameters": {
                "rate": _action_schema(
                    "number", 2.4, -20.0, 20.0,
                    "radians per second",
                ),
            },
        })
    counter = _bone_ids(entity, "outer", "inner")
    if len(counter) >= 2:
        actions.append({
            "id": "counter-rotate",
            "kernel": "counter-rotate",
            "bones": counter,
            "effects": ["magic-seal", "counter-rotation"],
            "parameters": {
                "rate": _action_schema(
                    "number", 0.42, 0.0, 5.0,
                    "absolute radians per second; directions alternate",
                ),
            },
        })
    if category in {"animal", "magic"}:
        actions.append({
            "id": "breathe",
            "kernel": "pulse",
            "bones": [],
            "effects": ["volume-pulse"],
            "parameters": {
                "amplitude": _action_schema(
                    "number", 0.02, 0.0, 0.20,
                    "additive scale on each axis",
                ),
                "frequency": _action_schema(
                    "number", 0.28, 0.0, 3.0,
                    "cycles per second",
                ),
            },
        })
    return actions


def describe(entity, *, category, behavior, collision,
             parts=(), identity=()):
    """Build the canonical semantic graph consumed by the runtime."""
    if category not in {
        "animal", "plant", "building", "machine", "magic", "artifact"
    }:
        raise ValueError(f"未知对象类别: {category}")
    if collision not in _COLLISIONS:
        raise ValueError(f"未知碰撞体: {collision}")
    gv._validate_entity(entity)
    part_table = _part_table(entity, parts)
    sockets = _infer_sockets(entity, part_table)
    actions = _infer_actions(entity, category, behavior)
    document = {
        "format": PROTOCOL,
        "entity": {
            "id": entity.identifier,
            "name": entity.name,
            "kind": entity.kind,
            "material": entity.material,
            "geometry_source": entity.geometry_source,
        },
        "category": category,
        "behavior": behavior,
        "identity": list(identity or entity.description.split("; ")),
        "coordinate_system": {
            "handedness": "right",
            "axes": ["x_forward", "y_up", "z_toward_viewer"],
            "rest_space": "entity_local",
            "rotation_order": ["Rz", "Ry", "Rx"],
            "unit": "glyph_column",
        },
        "glyph_fields": GLYPH_FIELDS,
        "character_classes": list(CHARACTER_CLASSES),
        "parts": part_table,
        "sockets": sockets,
        "actions": actions,
        "constraints": [
            {
                "kind": "declared-parts",
                "rule": "every glyph.part must name one declared part",
            },
            {
                "kind": "normalized-deformation",
                "rule": "each glyph with weights has non-negative bone weights summing to 1",
            },
            {
                "kind": "collision",
                "collider": collision,
            },
        ],
        "queries": {
            "glyph": "semantic_composition.describe_glyph(entity, graph, index)",
            "attachment": "semantic_composition.find_socket(graph, accepts)",
            "motion": "semantic_composition.sample_actions(entity, graph, ids, time)",
        },
    }
    validate_document(entity, document)
    return document


def validate_document(entity, document):
    if document.get("format") != PROTOCOL:
        raise ValueError("未知语义组合协议")
    parts = {part["id"] for part in document["parts"]}
    used = {glyph.part for glyph in entity.glyphs}
    if used - parts:
        raise ValueError(f"字符引用了未声明部件: {sorted(used - parts)}")
    bones = {bone.identifier for bone in entity.bones}
    for socket in document["sockets"]:
        if socket["part"] not in parts:
            raise ValueError(f"插槽引用了未知部件: {socket['id']}")
        if abs(math.hypot(*socket["normal"]) - 1.0) > 1e-4:
            raise ValueError(f"插槽法线未归一化: {socket['id']}")
        if not 0 <= socket["glyph_index"] < len(entity.glyphs):
            raise ValueError(f"插槽字符索引无效: {socket['id']}")
    for action in document["actions"]:
        if action["kernel"] not in _KERNELS:
            raise ValueError(f"未知动作内核: {action['kernel']}")
        unknown = set(action["bones"]) - bones
        if unknown:
            raise ValueError(f"动作引用了未知骨骼: {sorted(unknown)}")
    return document


def describe_glyph(entity, document, index):
    if not 0 <= index < len(entity.glyphs):
        raise IndexError(index)
    glyph = entity.glyphs[index]
    part = _part_map(document["parts"]).get(glyph.part)
    if part is None:
        raise ValueError(f"字符引用了未声明部件: {glyph.part}")
    character_class = _CHAR_CLASS.get(glyph.char, "custom")
    class_info = _CHAR_CLASS_INFO.get(character_class, {})
    weighted_bones = {identifier for identifier, _ in glyph.weights}
    actions = [
        {
            "id": action["id"],
            "kernel": action["kernel"],
            "effects": action["effects"],
        }
        for action in document["actions"]
        if not action["bones"] or weighted_bones.intersection(action["bones"])
    ]
    sockets = sorted(
        (
            {
                "id": socket["id"],
                "part": socket["part"],
                "accepts": socket["accepts"],
                "distance": round(
                    math.dist(glyph.position, socket["position"]),
                    4,
                ),
                "same_glyph": socket["glyph_index"] == index,
            }
            for socket in document["sockets"]
        ),
        key=lambda socket: socket["distance"],
    )
    return {
        "entity_id": entity.identifier,
        "glyph_index": index,
        "char": glyph.char,
        "character_class": character_class,
        "character_affordances": class_info.get("affordances", []),
        "position": list(glyph.position),
        "normal": list(glyph.normal),
        "surface_direction": _surface_direction(glyph.normal),
        "part_local_position": _part_local(glyph, part),
        "color": glyph.color,
        "alpha": glyph.alpha,
        "weights": list(glyph.weights),
        "part": {
            key: part[key]
            for key in ("id", "role", "material", "bounds")
        },
        "part_affordances": _ROLE_AFFORDANCES.get(part["role"], []),
        "affected_actions": actions,
        "attachment": {
            "nearest_socket": sockets[0],
            "matching_sockets": [
                socket for socket in sockets if socket["same_glyph"]
            ],
        },
        "fields": GLYPH_FIELDS,
    }


def find_socket(document, accepts):
    candidates = [
        socket for socket in document["sockets"]
        if "any" in socket["accepts"] or accepts in socket["accepts"]
    ]
    if not candidates:
        raise ValueError(f"没有可接受 {accepts} 的插槽")
    return candidates[0]


def _parameters(action, overrides):
    schema = action["parameters"]
    result = {
        name: spec["default"]
        for name, spec in schema.items()
    }
    for name, value in (overrides or {}).items():
        if name not in schema:
            raise ValueError(f"{action['id']} 没有参数 {name}")
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{action['id']}.{name} 必须是有限数值")
        spec = schema[name]
        if not spec["minimum"] <= value <= spec["maximum"]:
            raise ValueError(
                f"{action['id']}.{name} 超出范围 "
                f"[{spec['minimum']}, {spec['maximum']}]"
            )
        result[name] = float(value)
    return result


def _action_tracks(action, overrides):
    value = _parameters(action, overrides)
    kernel = action["kernel"]
    tracks = []
    if kernel == "undulate":
        omega = math.tau * value["frequency"]
        bone_count = max(1, len(action["bones"]))
        for index, bone in enumerate(action["bones"]):
            # Most fish keep the head and abdomen stable; propulsion belongs
            # near the caudal peduncle. A squared envelope avoids the uniform
            # body-wide bend that reads as a worm instead of a swimming fish.
            amplitude = value["amplitude"] * ((index + 1) / bone_count) ** 2
            tracks.append({
                "target": ["bones", bone, 2],
                "mode": "sine",
                "amplitude": amplitude,
                "omega": omega,
                "phase": index * value["phase_step"],
            })
    elif kernel == "limb-wave":
        omega = math.tau * value["frequency"]
        for index, bone in enumerate(action["bones"]):
            tracks.append({
                "target": ["bones", bone, 2],
                "mode": "sine",
                "amplitude": value["amplitude"] * (-1 if index % 2 else 1),
                "omega": omega,
                "phase": index * value["phase_step"],
            })
    elif kernel == "rotate":
        for bone in action["bones"]:
            tracks.append({
                "target": ["bones", bone, 2],
                "mode": "linear",
                "rate": value["rate"],
            })
    elif kernel == "counter-rotate":
        for index, bone in enumerate(action["bones"]):
            tracks.append({
                "target": ["bones", bone, 2],
                "mode": "linear",
                "rate": value["rate"] * (-1 if index % 2 else 1),
            })
    elif kernel == "pulse":
        omega = math.tau * value["frequency"]
        for axis in range(3):
            tracks.append({
                "target": ["scale", axis],
                "mode": "sine",
                "amplitude": value["amplitude"],
                "omega": omega,
            })
    elif kernel == "float":
        tracks.append({
            "target": ["anchor", 1],
            "mode": "sine",
            "amplitude": value["amplitude"],
            "omega": math.tau * value["frequency"],
        })
    return tracks


def sample_actions(entity, document, action_ids, timestamp,
                   parameters=None):
    """Evaluate one or more declared actions without executing arbitrary code."""
    if not math.isfinite(timestamp):
        raise ValueError("时间必须有限")
    if isinstance(action_ids, str):
        action_ids = [action_ids]
    actions = {action["id"]: action for action in document["actions"]}
    unknown = set(action_ids) - actions.keys()
    if unknown:
        raise ValueError(f"未知动作: {sorted(unknown)}")
    parameters = parameters or {}
    tracks = []
    for identifier in action_ids:
        tracks.extend(_action_tracks(
            actions[identifier], parameters.get(identifier, {})
        ))
    motion = {
        "format": MOTION_FORMAT,
        "base_pose": {
            "anchor": [0, 0, 0],
            "rotation": [0, 0, 0],
            "scale": [1, 1, 1],
            "bones": {},
        },
        "tracks": tracks,
    }
    return gv.sample_motion(motion, timestamp)


def _dot(left, right):
    return sum(a * b for a, b in zip(left, right))


def _cross(left, right):
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


def _rotation_between(source, target):
    source = gv._normalize(source)
    target = gv._normalize(target)
    cosine = max(-1.0, min(1.0, _dot(source, target)))
    if cosine > 1 - 1e-9:
        return ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    if cosine < -1 + 1e-9:
        axis = (0.0, 1.0, 0.0) if abs(source[1]) < 0.9 else (1.0, 0.0, 0.0)
        angle = math.pi
    else:
        cross = _cross(source, target)
        length = math.sqrt(_dot(cross, cross))
        axis = tuple(value / length for value in cross)
        angle = math.acos(cosine)
    x, y, z = axis
    cosine = math.cos(angle)
    sine = math.sin(angle)
    complement = 1.0 - cosine
    return (
        (
            cosine + x * x * complement,
            x * y * complement - z * sine,
            x * z * complement + y * sine,
        ),
        (
            y * x * complement + z * sine,
            cosine + y * y * complement,
            y * z * complement - x * sine,
        ),
        (
            z * x * complement - y * sine,
            z * y * complement + x * sine,
            cosine + z * z * complement,
        ),
    )


def _transform_point(matrix, point, scale, offset):
    rotated = gv._matrix_vector(
        matrix, tuple(value * scale for value in point)
    )
    return tuple(a + b for a, b in zip(rotated, offset))


def compose(base_entity, base_document, attachment_entity, attachment_document,
            socket_id, *, scale=0.25, offset=(0, 0, 0),
            identifier="attached-part"):
    """Bake an attachment onto a socket and return a queryable combined entity."""
    validate_document(base_entity, base_document)
    validate_document(attachment_entity, attachment_document)
    socket = next(
        (item for item in base_document["sockets"] if item["id"] == socket_id),
        None,
    )
    if socket is None:
        raise ValueError(f"{base_entity.identifier} 没有插槽 {socket_id}")
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("组合缩放必须为正数")
    child_root = next(
        (item for item in attachment_document["sockets"]
         if item["id"] == "root"),
        attachment_document["sockets"][0],
    )
    rotation = _rotation_between(child_root["normal"], socket["normal"])

    destination = tuple(
        value + delta
        for value, delta in zip(socket["position"], offset)
    )

    def place(point):
        relative = tuple(
            value - origin
            for value, origin in zip(point, child_root["position"])
        )
        return _transform_point(rotation, relative, scale, destination)

    bone_names = {}
    child_bones = []
    for bone in attachment_entity.bones:
        name = f"{identifier}/{bone.identifier}"
        bone_names[bone.identifier] = name
        parent = (
            f"{identifier}/{bone.parent}" if bone.parent is not None
            else socket["bone"]
        )
        child_bones.append(gv.Bone(
            name,
            parent,
            place(bone.rest_joint),
        ))
    child_glyphs = tuple(
        replace(
            glyph,
            position=place(glyph.position),
            normal=gv._normalize(gv._matrix_vector(rotation, glyph.normal)),
            weights=tuple(
                (bone_names[bone], weight)
                for bone, weight in glyph.weights
            ),
            part=f"{identifier}/{glyph.part}",
        )
        for glyph in attachment_entity.glyphs
    )
    combined = gv.VectorEntity(
        identifier=f"{base_entity.identifier}__{identifier}",
        name=f"{base_entity.name} + {attachment_entity.name}",
        kind=base_entity.kind,
        material=f"{base_entity.material}; {attachment_entity.material}",
        glyphs=base_entity.glyphs + child_glyphs,
        bones=base_entity.bones + tuple(child_bones),
        description=(
            f"{base_entity.description}; attached {attachment_entity.description}"
        ),
        splat_radius=base_entity.splat_radius,
        geometry_source=(
            f"semantic_composition.compose@"
            f"{base_entity.geometry_source}+{attachment_entity.geometry_source}"
        ),
    )
    gv._validate_entity(combined)

    declarations = list(base_document["parts"])
    for part in attachment_document["parts"]:
        declarations.append({
            **part,
            "id": f"{identifier}/{part['id']}",
            "parent": (
                f"{identifier}/{part['parent']}"
                if part.get("parent") else None
            ),
        })
    category = base_document["category"]
    document = describe(
        combined,
        category=category,
        behavior=base_document["behavior"],
        collision=next(
            item["collider"] for item in base_document["constraints"]
            if item["kind"] == "collision"
        ),
        parts=declarations,
        identity=(
            base_document.get("identity", [])
            + [f"attached:{attachment_entity.identifier}@{socket_id}"]
        ),
    )
    document["composition"] = {
        "socket": socket_id,
        "base": base_entity.identifier,
        "attachment": attachment_entity.identifier,
        "scale": scale,
        "offset": list(offset),
    }
    return CompositionResult(combined, document)


def catalog():
    """List every engine-owned asset that exposes the semantic contract."""
    import aquarium_scene
    import representative_models
    import semantic_volume
    import world_rules

    assets = []

    def add(source, document):
        assets.append({
            "source": source,
            "id": document["entity"]["id"],
            "name": document["entity"]["name"],
            "category": document["category"],
            "parts": [part["id"] for part in document["parts"]],
            "sockets": [socket["id"] for socket in document["sockets"]],
            "actions": [action["id"] for action in document["actions"]],
            "geometry_source": document["entity"]["geometry_source"],
        })

    for lod, models in aquarium_scene.load_vector_models().items():
        for species, entity in models.items():
            add(
                f"approved20:{lod}:{species}",
                describe(
                    entity,
                    category="animal",
                    behavior="swim",
                    collision="ellipse",
                ),
            )
    for lod, models in semantic_volume.build_pilot_models().items():
        for species, asset in models.items():
            add(
                f"semantic-volume:{lod}:{species}",
                asset.document["semantic_graph"],
            )
    for item in world_rules.build_world_objects():
        add(f"world:{item.category}", item.semantic_document())
    for name, asset in representative_models.build_assets().items():
        add(f"representative:{name}", asset.document)
    return {
        "format": "semantic-catalog/1",
        "count": len(assets),
        "assets": assets,
    }


if __name__ == "__main__":
    import argparse
    import json

    import semantic_volume

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("species", nargs="?", choices=sorted(semantic_volume.BUILDERS))
    parser.add_argument("--lod", choices=("near", "mid", "far"), default="near")
    parser.add_argument("--glyph", type=int)
    parser.add_argument("--action", action="append", default=[])
    parser.add_argument("--time", type=float, default=0.0)
    parser.add_argument("--parameters", default="{}")
    parser.add_argument("--catalog", action="store_true")
    args = parser.parse_args()
    if args.catalog:
        print(json.dumps(catalog(), ensure_ascii=False, indent=2))
        raise SystemExit(0)
    if args.species is None:
        parser.error("species is required unless --catalog is used")
    asset = semantic_volume.build_species(args.species, args.lod)
    graph = asset.document["semantic_graph"]
    if args.action:
        result = sample_actions(
            asset.entity,
            graph,
            args.action,
            args.time,
            json.loads(args.parameters),
        )
    elif args.glyph is not None:
        result = describe_glyph(asset.entity, graph, args.glyph)
    else:
        result = graph
    print(json.dumps(result, ensure_ascii=False, indent=2))
