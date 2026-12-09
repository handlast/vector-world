"""Semantic, articulated models for high-recognition engine evaluation."""

from __future__ import annotations

import argparse
import json
import math

import glyph_vectors as gv
import semantic_composition
import semantic_engine


def _add(left, right):
    return tuple(a + b for a, b in zip(left, right))


def _sub(left, right):
    return tuple(a - b for a, b in zip(left, right))


def _mul(value, amount):
    return tuple(item * amount for item in value)


def _cross(left, right):
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


class Assembly:
    def __init__(self, identifier, name, kind, material, description):
        self.identifier = identifier
        self.name = name
        self.kind = kind
        self.material = material
        self.description = description
        self.glyphs = []
        self.bones = [gv.Bone("body", None, (0, 0, 0))]
        self.parts = {}

    def part(self, identifier, role, material, color):
        self.parts.setdefault(identifier, {
            "id": identifier,
            "role": role,
            "material": material,
            "color": color,
        })

    def add(
        self,
        position,
        normal,
        char,
        color,
        part,
        *,
        role="surface",
        material=None,
        weights=(("body", 1.0),),
        alpha=255,
    ):
        self.part(part, role, material or part.replace("-", " "), color)
        self.glyphs.append(gv.GlyphVector(
            tuple(float(value) for value in position),
            gv._normalize(normal),
            char,
            color,
            alpha,
            tuple(weights),
            part,
        ))

    def bone(self, identifier, parent, rest_joint):
        self.bones.append(gv.Bone(identifier, parent, rest_joint))

    def add_ellipsoid(
        self,
        center,
        radii,
        *,
        part,
        role,
        material,
        top_color,
        side_color,
        bottom_color,
        bones=(("body", 1.0),),
        latitude_steps=10,
        longitude_steps=24,
    ):
        cx, cy, cz = center
        rx, ry, rz = radii
        for latitude in range(latitude_steps + 1):
            angle = -math.pi / 2 + math.pi * latitude / latitude_steps
            ring = math.cos(angle)
            height = math.sin(angle)
            for longitude in range(longitude_steps):
                azimuth = math.tau * (
                    longitude + 0.5 * (latitude % 2)
                ) / longitude_steps
                nx = ring * math.cos(azimuth)
                ny = height
                nz = ring * math.sin(azimuth)
                if ny > 0.45:
                    char, color = "▓", top_color
                elif ny < -0.42:
                    char, color = "░", bottom_color
                else:
                    char, color = "▒", side_color
                self.add(
                    (cx + rx * nx, cy + ry * ny, cz + rz * nz),
                    (nx, ny, nz),
                    char,
                    color,
                    part,
                    role=role,
                    material=material,
                    weights=bones,
                )

    def add_cylinder(
        self,
        center,
        radius,
        length,
        *,
        axis,
        part,
        role,
        material,
        color,
        accent,
        sections=14,
        ring_size=20,
        bones=(("body", 1.0),),
    ):
        axis_index = {"x": 0, "y": 1, "z": 2}[axis]
        radial_axes = [index for index in range(3) if index != axis_index]
        for section in range(sections + 1):
            along = -length / 2 + length * section / sections
            for ring in range(ring_size):
                angle = math.tau * ring / ring_size
                position = [0.0, 0.0, 0.0]
                normal = [0.0, 0.0, 0.0]
                position[axis_index] = center[axis_index] + along
                value = math.cos(angle)
                normal[radial_axes[0]] = value
                position[radial_axes[0]] = (
                    center[radial_axes[0]] + radius * value
                )
                normal[radial_axes[1]] = math.sin(angle)
                position[radial_axes[1]] = (
                    center[radial_axes[1]] + radius * math.sin(angle)
                )
                char = "▓" if value > 0.36 else "▒" if value > -0.45 else "░"
                surface_color = accent if abs(value) > 0.86 else color
                self.add(
                    position,
                    normal,
                    char,
                    surface_color,
                    part,
                    role=role,
                    material=material,
                    weights=bones,
                )

    def add_box(
        self,
        center,
        size,
        *,
        part,
        role,
        material,
        color,
        edge_color,
        step=1.4,
        bones=(("body", 1.0),),
    ):
        cx, cy, cz = center
        sx, sy, sz = size
        x0, x1 = cx - sx / 2, cx + sx / 2
        y0, y1 = cy - sy / 2, cy + sy / 2
        z0, z1 = cz - sz / 2, cz + sz / 2
        for u in _axis_values(x0, x1, step):
            for v in _axis_values(y0, y1, step):
                for z, normal in ((z0, (0, 0, -1)), (z1, (0, 0, 1))):
                    self.add(
                        (u, v, z), normal, "▒", color, part,
                        role=role, material=material, weights=bones,
                    )
        for u in _axis_values(x0, x1, step):
            for v in _axis_values(z0, z1, step):
                for y, normal in ((y0, (0, -1, 0)), (y1, (0, 1, 0))):
                    self.add(
                        (u, y, v), normal, "▓" if y == y1 else "░",
                        edge_color if y == y1 else color, part,
                        role=role, material=material, weights=bones,
                    )
        for u in _axis_values(y0, y1, step):
            for v in _axis_values(z0, z1, step):
                for x, normal in ((x0, (-1, 0, 0)), (x1, (1, 0, 0))):
                    self.add(
                        (x, u, v), normal, "▒", edge_color if x == x1 else color,
                        part, role=role, material=material, weights=bones,
                    )

    def add_tube(
        self,
        points,
        radii,
        *,
        part,
        role,
        material,
        color,
        bones,
        ring_size=7,
    ):
        for index, (start, end) in enumerate(zip(points, points[1:])):
            tangent = gv._normalize(_sub(end, start))
            reference = (0, 1, 0) if abs(tangent[1]) < 0.86 else (1, 0, 0)
            first = gv._normalize(_cross(tangent, reference))
            second = gv._normalize(_cross(tangent, first))
            radius = (radii[index] + radii[index + 1]) * 0.5
            bone = bones[min(index, len(bones) - 1)]
            for step in range(8):
                amount = step / 7
                center = tuple(
                    a + (b - a) * amount for a, b in zip(start, end)
                )
                for ring in range(ring_size):
                    angle = math.tau * ring / ring_size
                    normal = gv._normalize(_add(
                        _mul(first, math.cos(angle)),
                        _mul(second, math.sin(angle)),
                    ))
                    self.add(
                        _add(center, _mul(normal, radius)),
                        normal,
                        "/" if ring % 3 == 0 else "▒",
                        color,
                        part,
                        role=role,
                        material=material,
                        weights=((bone, 1.0),),
                    )

    def add_ring(
        self,
        radius,
        count,
        *,
        part,
        role,
        material,
        color,
        char="·",
        weights=(("body", 1.0),),
        phase=0.0,
    ):
        for index in range(count):
            angle = math.tau * index / count + phase
            self.add(
                (radius * math.cos(angle), radius * math.sin(angle), 0.4),
                (0, 0, 1),
                char,
                color,
                part,
                role=role,
                material=material,
                weights=weights,
            )

    def add_disc(
        self,
        center,
        radius,
        thickness,
        *,
        part,
        role,
        material,
        color,
        rim_color,
        weights,
        rings=5,
        ring_size=28,
    ):
        cx, cy, cz = center
        for side in (-1, 1):
            z = cz + side * thickness / 2
            normal = (0, 0, side)
            for ring in range(rings + 1):
                fraction = ring / rings
                current = radius * fraction
                count = max(1, round(ring_size * (0.25 + 0.75 * fraction)))
                for step in range(count):
                    angle = math.tau * step / count
                    char = "▓" if fraction > 0.88 else "▒" if fraction else "◉"
                    shade = rim_color if fraction > 0.82 else color
                    self.add(
                        (
                            cx + current * math.cos(angle),
                            cy + current * math.sin(angle),
                            z,
                        ),
                        normal,
                        char,
                        shade,
                        part,
                        role=role,
                        material=material,
                        weights=weights,
                    )

    def add_bar(
        self,
        start,
        end,
        width,
        *,
        z,
        part,
        role,
        material,
        color,
        weights,
        samples=18,
    ):
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = max(1e-9, math.hypot(dx, dy))
        nx, ny = -dy / length, dx / length
        for sample in range(samples + 1):
            amount = sample / samples
            x = start[0] + dx * amount
            y = start[1] + dy * amount
            for across in (-width, 0, width):
                self.add(
                    (x + nx * across, y + ny * across, z),
                    (0, 0, 1),
                    "▓" if across == 0 else "▒",
                    color,
                    part,
                    role=role,
                    material=material,
                    weights=weights,
                )

    def finish(self, *, category, behavior, collision, identity):
        entity = gv.VectorEntity(
            self.identifier,
            self.name,
            self.kind,
            self.material,
            tuple(self.glyphs),
            tuple(self.bones),
            self.description,
            splat_radius=1,
            geometry_source=f"engine/representative_models.py:{self.identifier}",
        )
        gv._validate_entity(entity)
        document = semantic_composition.describe(
            entity,
            category=category,
            behavior=behavior,
            collision=collision,
            parts=self.parts.values(),
            identity=identity,
        )
        return semantic_engine.SemanticAsset(
            self.identifier, "near", entity, document,
        )


def _axis_values(start, end, step):
    count = max(1, math.ceil((end - start) / step))
    return [
        start + (end - start) * index / count
        for index in range(count + 1)
    ]


def build_crab():
    assembly = Assembly(
        "representative-crab",
        "装甲螃蟹",
        "animal/crab",
        "chitin and wet shell",
        "宽扁甲壳、复眼、双侧四关节步足和一对大型螯钳。",
    )
    assembly.add_ellipsoid(
        (0, 0, 0), (18, 7.5, 11),
        part="carapace", role="body", material="red chitin",
        top_color="#d85e42", side_color="#b94635", bottom_color="#efc38b",
        latitude_steps=10, longitude_steps=24,
    )
    for side in (-1, 1):
        for x in (-8, -2, 4):
            assembly.add(
                (x, 6.2 - abs(x) * 0.08, side * 7.2),
                (0, 1, side * 0.18),
                "≈",
                "#ffb06c",
                "carapace-marking",
                role="surface",
                material="raised shell ridge",
            )
        eye_x = side * 8.5
        assembly.add_tube(
            ((eye_x, 5.5, 7), (eye_x + side, 8.2, 8.5)),
            (0.8, 0.55),
            part=f"eye-stalk-{side:+d}", role="sensor",
            material="eye stalk", color="#c64d38",
            bones=("body",),
        )
        assembly.add_ellipsoid(
            (eye_x + side, 8.8, 9),
            (1.2, 1.2, 1.2),
            part="eye" if side > 0 else "eye-far",
            role="sensor", material="compound eye",
            top_color="#fff0a8", side_color="#f5c85d", bottom_color="#93653a",
            latitude_steps=3, longitude_steps=8,
        )

    for side in (-1, 1):
        for index in range(4):
            root = f"leg-{side:+d}-{index}-upper"
            middle = f"leg-{side:+d}-{index}-middle"
            tip = f"leg-{side:+d}-{index}-tip"
            depth = -5.5 + index * 3.6
            first = (side * 11, -1.5 + (index - 1.5) * 1.1, depth)
            knee = (side * (18 + index), -5.0 - index * 0.7, depth * 1.18)
            foot = (side * (24 + index * 1.7), -12.0 - index * 0.8, depth * 1.32)
            assembly.bone(root, "body", first)
            assembly.bone(middle, root, knee)
            assembly.bone(tip, middle, foot)
            part = f"leg-{side:+d}-{index}"
            assembly.add_tube(
                (first, knee, foot),
                (1.45, 1.0, 0.55),
                part=part,
                role="limb",
                material="jointed chitin leg",
                color="#c6533c" if index % 2 == 0 else "#a84536",
                bones=(root, middle, tip),
            )

        prefix = f"claw-{side:+d}"
        first = (side * 11, 4.8, side * 2.5)
        elbow = (side * 20, 9.5, side * 5.5)
        wrist = (side * 27, 12.5, side * 7)
        assembly.bone(f"{prefix}-upper", "body", first)
        assembly.bone(f"{prefix}-lower", f"{prefix}-upper", elbow)
        assembly.bone(f"{prefix}-pincer", f"{prefix}-lower", wrist)
        assembly.add_tube(
            (first, elbow, wrist),
            (2.0, 1.6, 1.2),
            part=prefix,
            role="limb",
            material="heavy pincer shell",
            color="#e26745",
            bones=(f"{prefix}-upper", f"{prefix}-lower", f"{prefix}-pincer"),
        )
        for offset in (-2.0, 2.0):
            assembly.add_tube(
                (
                    wrist,
                    (side * 31, 14.5 + offset, side * 7.5),
                    (side * 34, 16.5 + offset, side * 8),
                ),
                (1.15, 0.72, 0.25),
                part=f"{prefix}-finger",
                role="protection",
                material="pincer finger",
                color="#f09a63",
                bones=(f"{prefix}-pincer",),
                ring_size=5,
            )
    return assembly.finish(
        category="animal",
        behavior="scuttle",
        collision="ellipse",
        identity=(
            "wide flattened carapace",
            "two compound eyes",
            "eight articulated walking legs",
            "two heavy pincers",
        ),
    )


def build_steam_engine():
    assembly = Assembly(
        "representative-steam-engine",
        "蒸汽机车",
        "machine/steam-engine",
        "painted iron, brass and coal smoke",
        "圆柱锅炉、驾驶室、烟囱、汽包、六只辐条车轮与连杆组成的蒸汽机车。",
    )
    assembly.add_cylinder(
        (-1, 3, 0), 6.8, 31,
        axis="x", part="boiler", role="body", material="riveted iron boiler",
        color="#9b493d", accent="#e2b46d", sections=18, ring_size=20,
    )
    assembly.add_disc(
        (15.2, 3, 0), 7.0, 1.1,
        part="smokebox", role="body", material="iron front",
        color="#343c41", rim_color="#d49d5c",
        weights=(("body", 1.0),), rings=5, ring_size=26,
    )
    assembly.add_cylinder(
        (12.5, 12.5, 0), 2.5, 15,
        axis="y", part="chimney", role="structure", material="blackened steel",
        color="#303b41", accent="#c07c45",
        sections=8, ring_size=16,
    )
    for y in (8.5, 17.5):
        assembly.add_disc(
            (12.5, y, 0), 3.5 if y > 15 else 2.8, 0.75,
            part="chimney", role="structure", material="blackened steel",
            color="#303b41", rim_color="#d19152",
            weights=(("body", 1.0),), rings=3, ring_size=18,
        )
    assembly.add_box(
        (-15.5, 2.5, 0), (10, 15, 10),
        part="cabin", role="body", material="painted cab",
        color="#385b68", edge_color="#d7aa65", step=1.8,
    )
    assembly.add_box(
        (-15.5, 10.8, 0), (11.5, 1.2, 11.5),
        part="cab-roof", role="body", material="roof sheet",
        color="#263a42", edge_color="#7e9ba3", step=2.0,
    )
    assembly.add_cylinder(
        (3.5, 10.5, 0), 2.8, 4.2,
        axis="y", part="steam-dome", role="structure",
        material="polished brass", color="#d9a75d", accent="#f4d08a",
        sections=5, ring_size=16,
    )
    for x in (-11, 1, 13):
        assembly.add(
            (x, 8.2, 0), (0, 1, 0), "▄", "#e4c27c", "steam-dome",
            role="structure", material="brass safety valve",
        )

    wheel_radius = 6.8
    for x in (-10, 10):
        for side in (-1, 1):
            wheel = f"wheel-{'rear' if x < 0 else 'front'}-{side:+d}"
            center = (x, -10.5, side * 5.8)
            assembly.bone(wheel, "body", center)
            assembly.add_disc(
                center, wheel_radius, 1.1,
                part=f"wheel-{'rear' if x < 0 else 'front'}",
                role="mechanism",
                material="steel driving wheel",
                color="#4b5960",
                rim_color="#d4a65f",
                weights=((wheel, 1.0),),
                rings=6,
                ring_size=30,
            )
            for spoke in range(8):
                angle = math.tau * spoke / 8
                tip = (
                    x + wheel_radius * 0.82 * math.cos(angle),
                    -10.5 + wheel_radius * 0.82 * math.sin(angle),
                )
                assembly.add_bar(
                    (x, -10.5), tip, 0.22,
                    z=center[2] + side * 0.62,
                    part=f"wheel-{'rear' if x < 0 else 'front'}",
                    role="mechanism",
                    material="steel driving wheel",
                    color="#c9d2cf",
                    weights=((wheel, 1.0),),
                    samples=10,
                )
    for side in (-1, 1):
        z = side * 6.7
        assembly.add_bar(
            (-18, -5.5), (16, -5.5), 0.45,
            z=z, part="side-rod", role="mechanism",
            material="polished connecting rod", color="#d7e0dd",
            weights=(("body", 1.0),), samples=36,
        )
        assembly.add_bar(
            (-10, -10.5), (1, -5.5), 0.35,
            z=z, part="main-rod", role="mechanism",
            material="polished connecting rod", color="#edf1dc",
            weights=(("body", 1.0),), samples=20,
        )
    for index in range(6):
        x = 20 + index * 1.1
        assembly.add(
            (x, -10 + index * 1.5, 0),
            (1, 0, 0),
            "/",
            "#c8a263",
            "cowcatcher",
            role="protection",
            material="iron pilot",
        )
    assembly.add_ellipsoid(
        (17.5, 5.5, 4.8), (1.4, 1.4, 1.4),
        part="headlamp", role="light", material="locomotive lamp",
        top_color="#fff3ad", side_color="#f2c05e", bottom_color="#9f6c38",
        latitude_steps=3, longitude_steps=8,
    )
    return assembly.finish(
        category="machine",
        behavior="drive",
        collision="aabb",
        identity=(
            "horizontal cylindrical boiler",
            "rear driver cabin",
            "vertical chimney",
            "four spoked driving wheels",
            "side connecting rods",
        ),
    )


BUILDERS = {
    "crab": build_crab,
    "steam-engine": build_steam_engine,
}


def build_assets():
    return {name: builder() for name, builder in BUILDERS.items()}


def main():
    parser = argparse.ArgumentParser(
        description="Inspect representative semantic character models."
    )
    parser.add_argument("asset", choices=sorted(BUILDERS))
    parser.add_argument("--glyph", type=int)
    args = parser.parse_args()
    asset = BUILDERS[args.asset]()
    graph = asset.document
    if args.glyph is not None:
        graph = semantic_composition.describe_glyph(
            asset.entity, graph, args.glyph,
        )
    print(json.dumps(graph, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
