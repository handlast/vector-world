"""Sparse per-glyph vectors for AI-readable pseudo-3D character scenes."""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from functools import lru_cache
from itertools import islice
from pathlib import Path

import visual_director


FORMAT = "ASCAI"
VERSION = 1
GEOMETRY_FORMAT = "glyph-field/1"
MOTION_FORMAT = "glyph-motion/1"
INTERIOR_INK_GLYPHS = {"░": "▓", "▒": "▓"}
DEFAULT_LIGHT = (0.35, 0.72, 0.60)
DEFAULT_AMBIENT = 0.50
DEFAULT_DIFFUSE = 0.50


def _vector(values):
    return tuple(float(value) for value in values)


def _add(left, right):
    return left[0] + right[0], left[1] + right[1], left[2] + right[2]


def _subtract(left, right):
    return left[0] - right[0], left[1] - right[1], left[2] - right[2]


def _scale(vector, factor):
    return vector[0] * factor, vector[1] * factor, vector[2] * factor


def _dot(left, right):
    return left[0] * right[0] + left[1] * right[1] + left[2] * right[2]


def _normalize(vector):
    length = math.sqrt(_dot(vector, vector))
    if length <= 1e-12:
        raise ValueError("向量长度不能为零")
    factor = 1.0 / length
    return vector[0] * factor, vector[1] * factor, vector[2] * factor


def _round_cell(value):
    return math.floor(value + 0.5)


def _matrix_vector(matrix, vector):
    x, y, z = vector
    a, b, c = matrix
    return (
        a[0] * x + a[1] * y + a[2] * z,
        b[0] * x + b[1] * y + b[2] * z,
        c[0] * x + c[1] * y + c[2] * z,
    )


def _matrix_multiply(left, right):
    return tuple(
        tuple(sum(left[row][item] * right[item][column] for item in range(3))
              for column in range(3))
        for row in range(3)
    )


@lru_cache(maxsize=4096)
def _rotation_matrix(angles):
    x, y, z = angles
    cx, sx = math.cos(x), math.sin(x)
    cy, sy = math.cos(y), math.sin(y)
    cz, sz = math.cos(z), math.sin(z)
    rx = ((1, 0, 0), (0, cx, -sx), (0, sx, cx))
    ry = ((cy, 0, sy), (0, 1, 0), (-sy, 0, cy))
    rz = ((cz, -sz, 0), (sz, cz, 0), (0, 0, 1))
    return _matrix_multiply(rz, _matrix_multiply(ry, rx))


def rotation_matrix(angles):
    """Return a cached XYZ Euler rotation matrix."""
    return _rotation_matrix(tuple(float(value) for value in angles))


@lru_cache(maxsize=1024)
def _hex_rgb(color):
    if len(color) != 7 or not color.startswith("#"):
        raise ValueError("颜色必须是 #RRGGBB")
    return tuple(int(color[index:index + 2], 16) for index in (1, 3, 5))


def _rgb_hex(color):
    return "#" + "".join(f"{max(0, min(255, round(value))):02x}" for value in color)


def _shade(color, brightness):
    red, green, blue = _hex_rgb(color)
    if 0.0 <= brightness <= 1.0:
        return _shaded_hex(round(red * brightness), round(green * brightness),
                           round(blue * brightness))
    return _rgb_hex((
        red * brightness,
        green * brightness,
        blue * brightness,
    ))


@lru_cache(maxsize=4096)
def _shaded_hex(red, green, blue):
    return f"#{red:02x}{green:02x}{blue:02x}"


@dataclass(frozen=True)
class GlyphVector:
    position: tuple[float, float, float]
    normal: tuple[float, float, float]
    char: str
    color: str
    alpha: int = 255
    weights: tuple[tuple[str, float], ...] = ()
    part: str = ""


@dataclass(frozen=True)
class Bone:
    identifier: str
    parent: str | None
    rest_joint: tuple[float, float, float]


@dataclass(frozen=True)
class VectorEntity:
    identifier: str
    name: str
    kind: str
    material: str
    glyphs: tuple[GlyphVector, ...]
    bones: tuple[Bone, ...] = ()
    description: str = ""
    splat_radius: int = 0
    geometry_source: str = ""


def _validate_entity(entity):
    if not entity.glyphs:
        raise ValueError("实体至少需要一个字符向量")
    if type(entity.splat_radius) is not int or not 0 <= entity.splat_radius <= 2:
        raise ValueError("字符泼溅半径范围为 0–2")
    bone_ids = {bone.identifier for bone in entity.bones}
    if len(bone_ids) != len(entity.bones):
        raise ValueError("骨骼 ID 必须唯一")
    for bone in entity.bones:
        if bone.parent is not None and bone.parent not in bone_ids:
            raise ValueError("骨骼父级不存在")
    for glyph in entity.glyphs:
        if len(glyph.char) != 1 or glyph.char.isspace():
            raise ValueError("每个向量必须对应一个非空字符")
        if not 1 <= glyph.alpha <= 255:
            raise ValueError("字符透明度范围为 1–255")
        _normalize(glyph.normal)
        _hex_rgb(glyph.color)
        total = sum(weight for _, weight in glyph.weights)
        if glyph.weights and (not bone_ids or abs(total - 1.0) > 1e-6):
            raise ValueError("骨骼权重必须合计为 1")
        if any(identifier not in bone_ids for identifier, _ in glyph.weights):
            raise ValueError("字符引用了不存在的骨骼")


def build_cube(resolution=10):
    """Build a hard-surface cube from sparse surface glyph vectors."""
    if not 2 <= resolution <= 32:
        raise ValueError("立方体采样密度范围为 2–32")
    glyphs = []
    face_glyphs = ("#", "+", "/", "\\", "*", "=")
    face_colors = ("#48d8ff", "#4cc8e9", "#69e3ff",
                   "#2f9fc4", "#7ff0ff", "#398fae")
    for axis in range(3):
        for side in (-1, 1):
            face_index = axis * 2 + (side > 0)
            for row in range(resolution):
                for column in range(resolution):
                    u = -1 + 2 * column / (resolution - 1)
                    v = -1 + 2 * row / (resolution - 1)
                    point = [0.0, 0.0, 0.0]
                    point[axis] = float(side)
                    point[(axis + 1) % 3] = u
                    point[(axis + 2) % 3] = v
                    normal = [0.0, 0.0, 0.0]
                    normal[axis] = float(side)
                    glyphs.append(GlyphVector(
                        position=tuple(point),
                        normal=tuple(normal),
                        char=face_glyphs[face_index],
                        color=face_colors[face_index],
                    ))
    entity = VectorEntity(
        identifier="v01-cube",
        name="旋转字符立方体",
        kind="hard-surface-object",
        material="faceted hard surface",
        glyphs=tuple(glyphs),
        description="六个字符采样面共享几何法线，按深度缓冲遮挡。",
        splat_radius=1,
    )
    _validate_entity(entity)
    return entity


def build_tentacle(segments=32, ring_size=14, length=32.0, radius=7.0):
    """Build a tapered soft tube with two-bone skinning weights."""
    if not 4 <= segments <= 48 or not 5 <= ring_size <= 24:
        raise ValueError("触腕分段或截面密度超出范围")
    bone_count = 5
    bones = tuple(
        Bone(
            identifier=f"bone-{index}",
            parent=None if index == 0 else f"bone-{index - 1}",
            rest_joint=(
                -length / 2 + length * index / (bone_count - 1),
                0.0,
                0.0,
            ),
        )
        for index in range(bone_count)
    )
    glyphs = []
    ring_chars = "/\\|─/\\|─"
    for segment in range(segments + 1):
        ratio = segment / segments
        x = -length / 2 + length * ratio
        local_radius = radius * (1.0 - 0.78 * ratio)
        bone_span = ratio * (bone_count - 1)
        bone_index = min(bone_count - 1, int(bone_span))
        next_index = min(bone_count - 1, bone_index + 1)
        blend = bone_span - bone_index if bone_index != next_index else 0.0
        weights = (
            (bones[bone_index].identifier, 1.0 - blend),
            (bones[next_index].identifier, blend),
        )
        weights = tuple((identifier, weight) for identifier, weight in weights
                        if weight > 1e-6)
        for ring in range(ring_size):
            angle = math.tau * ring / ring_size
            normal = _normalize((0.0, math.cos(angle), math.sin(angle)))
            position = (
                x,
                local_radius * normal[1],
                local_radius * normal[2],
            )
            color = "#36d9e8" if ratio < 0.72 else "#ffbd65"
            glyphs.append(GlyphVector(
                position=position,
                normal=normal,
                char=ring_chars[ring % len(ring_chars)],
                color=color,
                weights=weights,
            ))
    entity = VectorEntity(
        identifier="v02-tentacle",
        name="软体字符触腕",
        kind="soft-body-creature-part",
        material="elastic biopolymer",
        glyphs=tuple(glyphs),
        bones=bones,
        description="五节骨骼链驱动字符顶点，两端字符使用相邻骨骼混合权重。",
        splat_radius=1,
    )
    _validate_entity(entity)
    return entity


def _chain_poses(bones, angles):
    transforms = {}
    for bone in bones:
        if bone.parent is None:
            parent_joint = (0.0, 0.0, 0.0)
            parent_rotation = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
            parent_rest = (0.0, 0.0, 0.0)
        else:
            parent_joint, parent_rotation = transforms[bone.parent][:2]
            parent_rest = next(
                item.rest_joint for item in bones if item.identifier == bone.parent
            )
        local_rotation = rotation_matrix(angles.get(bone.identifier, (0.0, 0.0, 0.0)))
        joint = _add(
            parent_joint,
            _matrix_vector(parent_rotation, _subtract(bone.rest_joint, parent_rest)),
        )
        rotation = _matrix_multiply(parent_rotation, local_rotation)
        transforms[bone.identifier] = (joint, rotation)
    return transforms


def _skin_glyph(glyph, bone_poses, rest_joints):
    weights = glyph.weights
    if not weights:
        return glyph.position, glyph.normal
    px, py, pz = glyph.position
    nx, ny, nz = glyph.normal
    if len(weights) == 1:
        identifier, _weight = weights[0]
        joint, rotation = bone_poses[identifier]
        rest_x, rest_y, rest_z = rest_joints[identifier]
        dx, dy, dz = px - rest_x, py - rest_y, pz - rest_z
        a, b, c = rotation
        return (
            joint[0] + a[0] * dx + a[1] * dy + a[2] * dz,
            joint[1] + b[0] * dx + b[1] * dy + b[2] * dz,
            joint[2] + c[0] * dx + c[1] * dy + c[2] * dz,
        ), (
            a[0] * nx + a[1] * ny + a[2] * nz,
            b[0] * nx + b[1] * ny + b[2] * nz,
            c[0] * nx + c[1] * ny + c[2] * nz,
        )
    position_x = position_y = position_z = 0.0
    normal_x = normal_y = normal_z = 0.0
    for identifier, weight in weights:
        joint, rotation = bone_poses[identifier]
        rest_x, rest_y, rest_z = rest_joints[identifier]
        dx, dy, dz = px - rest_x, py - rest_y, pz - rest_z
        a, b, c = rotation
        position_x += weight * (
            joint[0] + a[0] * dx + a[1] * dy + a[2] * dz
        )
        position_y += weight * (
            joint[1] + b[0] * dx + b[1] * dy + b[2] * dz
        )
        position_z += weight * (
            joint[2] + c[0] * dx + c[1] * dy + c[2] * dz
        )
        normal_x += weight * (a[0] * nx + a[1] * ny + a[2] * nz)
        normal_y += weight * (b[0] * nx + b[1] * ny + b[2] * nz)
        normal_z += weight * (c[0] * nx + c[1] * ny + c[2] * nz)
    return (
        position_x,
        position_y,
        position_z,
    ), _normalize((normal_x, normal_y, normal_z))


def _prepare_bones(bones, angles):
    poses = _chain_poses(bones, angles)
    return poses, {bone.identifier: bone.rest_joint for bone in bones}


@lru_cache(maxsize=64)
def entity_component_ids(entity):
    """Group each glyph by the anatomical limb attached to the body."""
    bones = {bone.identifier: bone for bone in entity.bones}

    def root_group(identifier):
        bone = bones[identifier]
        while bone.parent is not None and bone.parent != "body":
            bone = bones[bone.parent]
        return bone.identifier

    result = []
    for glyph in entity.glyphs:
        if not glyph.weights:
            result.append("body")
            continue
        identifier, _weight = max(glyph.weights, key=lambda item: item[1])
        if identifier == "body" or identifier.startswith("spine-"):
            result.append("body")
            continue
        result.append(root_group(identifier))
    return tuple(result)


@lru_cache(maxsize=64)
def entity_component_inkable(entity):
    """Whether an anatomical group should receive dense interior hatching."""
    components = entity_component_ids(entity)
    return tuple(
        component == "body" or component.startswith("fin-")
        for component in components
    )


def _component_is_inkable(component):
    return component is None or len(component) < 3 or bool(component[2])


def _repair_cell_trace(
    cells,
    columns,
    rows,
    minimum_neighbors=4,
    rounds=8,
    components=None,
):
    """Close isolated projection holes without expanding object silhouettes."""
    owners = {(cell[0], cell[1]): cell for cell in cells}
    components = components if components is not None else {}
    repaired = list(cells)
    for _ in range(rounds):
        added = []
        for y in range(rows):
            for x in range(columns):
                if (x, y) in owners:
                    continue
                neighbors = []
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if dx or dy:
                            neighbor = owners.get((x + dx, y + dy))
                            if neighbor is not None:
                                neighbors.append(neighbor)
                if len(neighbors) < minimum_neighbors:
                    continue
                source = max(neighbors, key=lambda cell: cell[2])
                component = components.get((source[0], source[1]))
                if not _component_is_inkable(component):
                    continue
                matching = sum(
                    components.get((neighbor[0], neighbor[1])) == component
                    for neighbor in neighbors
                )
                if matching < minimum_neighbors:
                    continue
                char = (
                    INTERIOR_INK_GLYPHS.get(source[3], source[3])
                    if _component_is_inkable(component)
                    else source[3]
                )
                cell = (x, y, source[2], char, source[4], source[5])
                added.append((cell, component))
        for cell, component in added:
            owners[(cell[0], cell[1])] = cell
            components[(cell[0], cell[1])] = component
            repaired.append(cell)
        if not added:
            break
    return repaired


def _solidify_interior_trace(
    cells,
    columns,
    rows,
    minimum_neighbors=5,
    components=None,
):
    """Raise sparse shade glyphs to an opaque hatch inside closed surfaces."""
    owners = {(cell[0], cell[1]): cell for cell in cells}
    result = []
    components = components if components is not None else {}
    for cell in cells:
        x, y = cell[0], cell[1]
        replacement = (
            INTERIOR_INK_GLYPHS.get(cell[3])
            if cell[5] >= 200
            and _component_is_inkable(components.get((x, y)))
            else None
        )
        if replacement is not None:
            neighbors = sum(
                (x + dx, y + dy) in owners
                and components.get((x + dx, y + dy))
                == components.get((x, y))
                for dy in (-1, 0, 1)
                for dx in (-1, 0, 1)
                if dx or dy
            )
            if neighbors >= minimum_neighbors:
                cell = (cell[0], cell[1], cell[2], replacement, cell[4], cell[5])
        result.append(cell)
    return result


@lru_cache(maxsize=3)
def _splat_offsets(radius):
    return tuple(
        (x, y, 0.01 * (abs(x) + abs(y)))
        for y in range(-radius, radius + 1)
        for x in range(-radius, radius + 1)
    )


def render_frame(entities, poses, columns, rows, cell_aspect=2.1,
                 light=DEFAULT_LIGHT, ambient=DEFAULT_AMBIENT, diffuse=DEFAULT_DIFFUSE,
                 deformer=None, *, cells_only=False, coverage="source",
                 on_world_glyph=None, camera=None, backend="auto",
                 compact=False):
    """Project glyphs into a z-buffer. An optional observer sees all glyphs before clipping.

    Observer coordinates are +x right, +y up, +z toward the viewer, in
    glyph units (one column horizontally). The canvas top-left is x=y=0.
    With camera=None, pose anchors remain screen-cell positions. With an
    OrbitCamera, anchors are world positions and perspective is applied.
    ``compact=True`` returns array-backed cells for large realtime scenes;
    otherwise ``cells_only`` keeps the existing tuple trace contract.
    """
    if columns < 8 or rows < 6:
        raise ValueError("画布至少为 8 × 6")
    if coverage not in ("source", "detail"):
        raise ValueError("coverage 必须为 source 或 detail")
    if backend not in ("auto", "cpu", "numpy"):
        raise ValueError("backend 必须为 auto、cpu 或 numpy")
    entities = tuple(entities)
    batch_eligible = (
        cells_only
        and coverage == "source"
        and deformer is None
        and on_world_glyph is None
    )
    if compact and not batch_eligible:
        raise ValueError("compact 需要 source 覆盖且不能使用 deformer/on_world_glyph")
    if (
        backend in ("auto", "numpy")
        and batch_eligible
        and (
            backend == "numpy"
            or compact
        )
    ):
        try:
            import glyph_batch
        except ImportError:
            if backend == "numpy":
                raise
        else:
            return glyph_batch.render_cells(
                entities,
                poses,
                columns,
                rows,
                cell_aspect,
                light,
                ambient,
                diffuse,
                camera=camera,
                include_trace=not compact,
            )
    detail_coverage = coverage == "detail"
    light = _normalize(light)
    depth = [-math.inf] * (columns * rows)
    visible = {entity.identifier: 0 for entity in entities}
    cross_occluded = {entity.identifier: set() for entity in entities}
    cross_events = {}
    owners = [None] * (columns * rows)
    by_id = {entity.identifier: entity for entity in entities}
    if detail_coverage:
        components_by_entity = {
            entity.identifier: entity_component_ids(entity)
            for entity in entities
        }
        inkable_by_entity = {
            entity.identifier: entity_component_inkable(entity)
            for entity in entities
        }
    else:
        components_by_entity = {}
        inkable_by_entity = {}
    report_occlusions = not cells_only and len(by_id) > 1
    floor = math.floor
    shade_transforms = {}
    camera_project = (
        camera.projector(columns, rows, cell_aspect)
        if camera is not None
        else None
    )
    top, bottom = rows, 0
    for identifier in poses:
        if identifier not in by_id:
            raise ValueError(f"未知实体姿态: {identifier}")

    for entity in entities:
        identifier = entity.identifier
        material_context = visual_director.entity_context(entity)
        pose = poses[identifier]
        ax, ay, az = _vector(pose.get("anchor", (columns / 2, rows / 2, 0.0)))
        rotation = rotation_matrix(pose.get("rotation", (0.0, 0.0, 0.0)))
        sx, sy, sz = _vector(pose.get("scale", (1.0, 1.0, 1.0)))
        nx_scale, ny_scale, nz_scale = (max(1e-9, value) for value in (sx, sy, sz))
        shade_transforms[identifier] = (rotation, nx_scale, ny_scale, nz_scale)
        bone_poses, rest_joints = _prepare_bones(entity.bones, pose.get("bones", {}))
        radius = 0 if coverage == "detail" else entity.splat_radius
        offsets = _splat_offsets(radius)
        strides = tuple((dy * columns + dx, bias) for dx, dy, bias in offsets)
        contributed = 0
        for glyph_index, glyph in enumerate(entity.glyphs):
            if glyph.weights:
                position, normal = _skin_glyph(glyph, bone_poses, rest_joints)
            else:
                position, normal = glyph.position, glyph.normal
            if deformer is not None:
                position, normal = deformer(glyph, position, normal)
            px, py, pz = position
            wx, wy, wz = _matrix_vector(rotation, (px * sx, py * sy, pz * sz))
            if camera_project is None:
                x_world, y_world, z_world = ax + wx, wy - ay * cell_aspect, az + wz
                z = z_world
            else:
                x_world, y_world, z_world = ax + wx, ay + wy, az + wz
                projected = camera_project((x_world, y_world, z_world))
                if projected is None:
                    continue
                projected_x, projected_y, z = projected
            if on_world_glyph is not None:
                on_world_glyph(entity, glyph_index, (x_world, y_world, z_world))
            if camera_project is None:
                x = floor(ax + wx + 0.5)
                y = floor(ay - wy / cell_aspect + 0.5)
            else:
                x = floor(projected_x + 0.5)
                y = floor(projected_y + 0.5)
            if not (0 <= x < columns and 0 <= y < rows):
                continue
            if y - radius < top:
                top = y - radius
            if y + radius + 1 > bottom:
                bottom = y + radius + 1
            center = y * columns + x
            if radius <= x < columns - radius and radius <= y < rows - radius:
                samples = strides
            else:
                samples = (
                    (stride, bias)
                    for (dx, dy, _), (stride, bias) in zip(offsets, strides)
                    if 0 <= x + dx < columns and 0 <= y + dy < rows
                )
            glyph_owner = None
            for stride, bias in samples:
                index = center + stride
                sample_depth = z - bias
                old_depth = depth[index]
                blocked = sample_depth < old_depth
                if report_occlusions:
                    owner = owners[index]
                    if owner and owner[0] != identifier:
                        if blocked:
                            loser, winner = (identifier, glyph_index), owner
                            loser_z, winner_z = sample_depth, old_depth
                        else:
                            loser, winner = owner, (identifier, glyph_index)
                            loser_z, winner_z = old_depth, sample_depth
                        cross_occluded[loser[0]].add(loser[1])
                        key = (loser[0], loser[1], winner[0], winner[1])
                        event = cross_events.get(key)
                        if event is None:
                            draw_y, draw_x = divmod(index, columns)
                            event = cross_events[key] = {
                                "loser_entity": loser[0],
                                "loser_glyph_index": loser[1],
                                "winner_entity": winner[0],
                                "winner_glyph_index": winner[1],
                                "x": draw_x,
                                "y": draw_y,
                                "loser_z": round(loser_z, 4),
                                "winner_z": round(winner_z, 4),
                                "lost_cells": 0,
                            }
                        event["lost_cells"] += 1
                if blocked:
                    continue
                if glyph_owner is None:
                    glyph_owner = [identifier, glyph_index, glyph, normal, None]
                    contributed += 1
                depth[index] = sample_depth
                owners[index] = glyph_owner
        visible[identifier] = contributed

    trace = []
    cell_components = {}
    start = max(0, top) * columns
    end = min(rows, bottom) * columns
    for index, owner in enumerate(islice(owners, start, end), start):
        if owner is None:
            continue
        identifier, glyph_index, glyph, normal, shaded = owner
        if shaded is None:
            rotation, sx, sy, sz = shade_transforms[identifier]
            nx, ny, nz = normal
            world_normal = _normalize(_matrix_vector(rotation, (nx / sx, ny / sy, nz / sz)))
            lambert = max(0.0, _dot(world_normal, light))
            brightness = ambient + diffuse * lambert
            shaded = owner[4] = _shade(
                visual_director.shaded_glyph_color(
                    glyph.color,
                    glyph.part,
                    material_context,
                ),
                brightness,
            )
        y, x = divmod(index, columns)
        if detail_coverage:
            cell_components[(x, y)] = (
                identifier,
                components_by_entity[identifier][glyph_index],
                inkable_by_entity[identifier][glyph_index],
            )
        z = round(depth[index], 4)
        if cells_only:
            trace.append((x, y, z, glyph.char, shaded, glyph.alpha))
        else:
            trace.append({
                "x": x, "y": y, "z": z, "entity": identifier,
                "glyph_index": glyph_index, "char": glyph.char,
                "color": shaded, "alpha": glyph.alpha,
            })
    if cells_only:
        if detail_coverage:
            trace = _repair_cell_trace(
                trace,
                columns,
                rows,
                components=cell_components,
            )
            trace = _solidify_interior_trace(
                trace,
                columns,
                rows,
                components=cell_components,
            )
        return {"trace": trace, "visible_glyphs": visible}

    chars = [" "] * (columns * rows)
    colors = [None] * (columns * rows)
    alpha = [0] * (columns * rows)
    for cell in trace:
        index = cell["y"] * columns + cell["x"]
        chars[index], colors[index], alpha[index] = cell["char"], cell["color"], cell["alpha"]
    rows_out = [
        "".join(chars[row * columns:(row + 1) * columns])
        for row in range(rows)
    ]
    return {
        "ascii": rows_out,
        "colors": colors,
        "alpha": alpha,
        "depth": depth,
        "visible_glyphs": visible,
        "cross_occluded_glyphs": {
            identifier: len(indices) for identifier, indices in cross_occluded.items()
        },
        "cross_occlusions": sorted(
            cross_events.values(),
            key=lambda item: (
                item["loser_entity"],
                item["loser_glyph_index"],
                item["winner_entity"],
                item["winner_glyph_index"],
            ),
        ),
        "trace": trace,
    }


def _serialize_entity(entity):
    return {
        "id": entity.identifier,
        "name": entity.name,
        "kind": entity.kind,
        "material": entity.material,
        "description": entity.description,
        "splat_radius": entity.splat_radius,
        **({"geometry_source": entity.geometry_source} if entity.geometry_source else {}),
        "bones": [
            {
                "id": bone.identifier,
                "parent": bone.parent,
                "rest_joint": list(bone.rest_joint),
            }
            for bone in entity.bones
        ],
        "glyphs": [
            {
                "position": list(glyph.position),
                "normal": list(glyph.normal),
                "glyph": glyph.char,
                "color": glyph.color,
                "alpha": glyph.alpha,
                **({"part": glyph.part} if glyph.part else {}),
                "weights": [
                    [identifier, weight]
                    for identifier, weight in glyph.weights
                ],
            }
            for glyph in entity.glyphs
        ],
    }


def _palette(colors):
    counts = {}
    for color in colors:
        if color:
            counts[color] = counts.get(color, 0) + 1
    return [
        {"color": color, "glyph_cells": count}
        for color, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]


def sample_motion(motion, timestamp, *, base_pose=None):
    """Evaluate additive, JSON-compatible tracks without changing the base pose."""
    if motion["format"] != MOTION_FORMAT:
        raise ValueError("未知字符运动格式")
    defaults = {"anchor": (0, 0, 0), "rotation": (0, 0, 0), "scale": (1, 1, 1)}
    pose = {**motion.get("base_pose", {}), **(base_pose or {})}
    for name in defaults:
        if name in pose:
            pose[name] = list(pose[name])
    bones = {name: list(angles) for name, angles in pose.get("bones", {}).items()}
    for track in motion["tracks"]:
        channel, *path, axis = track["target"]
        if type(axis) is not int or axis not in (0, 1, 2):
            raise ValueError("运动分量必须为 0、1 或 2")
        if channel == "bones" and len(path) == 1 and isinstance(path[0], str):
            values = bones.setdefault(path[0], [0, 0, 0])
        elif not path and channel in defaults:
            if channel not in pose:
                pose[channel] = list(defaults[channel])
            values = pose[channel]
        else:
            raise ValueError(f"无效运动目标: {track['target']}")
        mode = track["mode"]
        if mode == "linear":
            delta = track["rate"] * timestamp
        elif mode == "sine":
            angle = track["omega"] * timestamp + track.get("phase", 0)
            delta = track["amplitude"] * math.sin(angle)
        else:
            raise ValueError(f"未知运动模式: {mode}")
        values[axis] += delta
    if bones:
        pose["bones"] = bones
    return pose


def _round_pose(pose):
    result = {
        "anchor": [round(value, 3) for value in pose["anchor"]],
        "rotation": [round(value, 4) for value in pose.get("rotation", (0.0, 0.0, 0.0))],
        "scale": [round(value, 4) for value in pose.get("scale", (1.0, 1.0, 1.0))],
    }
    if pose.get("bones"):
        result["bones"] = {
            identifier: [round(value, 4) for value in angles]
            for identifier, angles in pose["bones"].items()
        }
    return result


def _trace_check(document):
    trace_included = document["geometry"]["trace_included"]
    trace_coverage = (
        all(
            frame.get("trace")
            and len(frame["trace"]) == frame["visible_cells"]
            and len({(cell["x"], cell["y"]) for cell in frame["trace"]})
            == frame["visible_cells"]
            and all(frame["ascii"][cell["y"]][cell["x"]] == cell["char"]
                    for cell in frame["trace"])
            for frame in document["frames"]
        )
        if trace_included else None
    )
    return {
        "name": "trace coverage",
        "expected": "all occupied cells" if trace_included else "optional",
        "actual": (
            "not requested" if trace_coverage is None
            else "exact" if trace_coverage else "mismatch"
        ),
        "pass": trace_coverage is not False,
    }


def _checks(document):
    cube, tentacle = document["geometry"]["entities"]
    face_normals = {
        tuple(round(value, 6) for value in glyph["normal"])
        for glyph in cube["glyphs"]
    }
    cross_occluded = sum(
        entity["cross_occluded_glyphs"]
        for frame in document["frames"]
        for entity in frame["entities"]
    )
    weighted = sum(bool(glyph["weights"]) for glyph in tentacle["glyphs"])
    return [
        {"name": "cube surface normals", "expected": 6,
         "actual": len(face_normals), "pass": len(face_normals) == 6},
        {"name": "tentacle bones", "expected": 5,
         "actual": len(tentacle["bones"]), "pass": len(tentacle["bones"]) == 5},
        {"name": "weighted tentacle glyphs", "expected": len(tentacle["glyphs"]),
         "actual": weighted, "pass": weighted == len(tentacle["glyphs"])},
        _trace_check(document),
        {"name": "cross-object occlusion",
         "expected": "at least one source glyph",
         "actual": cross_occluded, "pass": cross_occluded > 0},
    ]


def capture_demo(timestamps=(0.0, 1.0, 2.0, 3.0), columns=128, rows=64,
                 include_trace=True):
    entities = (build_cube(), build_tentacle())
    motions = {
        "v01-cube": {
            "format": MOTION_FORMAT,
            "base_pose": {"anchor": [34, 31, 0], "rotation": [0.34, 0, 0],
                          "scale": [14, 14, 14]},
            "tracks": [
                {"target": ["rotation", 0], "mode": "sine", "amplitude": 0.12, "omega": 0.7},
                {"target": ["rotation", 1], "mode": "linear", "rate": 0.66},
                {"target": ["rotation", 2], "mode": "sine", "amplitude": 0.08, "omega": 1},
            ],
        },
        "v02-tentacle": {
            "format": MOTION_FORMAT,
            "base_pose": {"anchor": [64, 35, 0], "rotation": [0.12, 0.28, -0.08],
                          "scale": [1, 1, 1]},
            "tracks": [
                {"target": ["bones", f"bone-{index}", axis], "mode": "sine",
                 "amplitude": amplitude * (index / 4), "omega": omega, "phase": -phase * index}
                for index in range(5)
                for axis, (amplitude, omega, phase) in enumerate(
                    ((0.05, 1.3, 0.35), (0.13, 0.9, 0.55), (0.55, 1.7, 0.65))
                )
            ],
        },
    }
    document = capture_motion_scene(
        entities, motions, timestamps, columns, rows,
        title="字符向量场：硬表面与软体", include_trace=include_trace,
    )
    document["environment"].append(
        "the soft tentacle crosses the cube depth field to expose cross-object occlusion"
    )
    document["checks"] = _checks(document)
    return document


def capture_motion_scene(entities, motions, timestamps, columns, rows, *,
                         title="字符向量运动", include_trace=True):
    """Record user-supplied glyph entities and motion tracks in an ASCAI document."""
    entities = tuple(entities)
    if len(entities) != len(motions) or {entity.identifier for entity in entities} != motions.keys():
        raise ValueError("每个实体须有一份同 ID 的运动定义")
    json.dumps(motions, allow_nan=False)
    for entity in entities:
        _validate_entity(entity)
        motion = motions[entity.identifier]
        bone_ids = {bone.identifier for bone in entity.bones}
        targets = set(sample_motion(motion, 0).get("bones", {}))
        if targets - bone_ids:
            raise ValueError(f"{entity.identifier} 引用了未知运动骨骼: {sorted(targets - bone_ids)}")
    frames = []
    for timestamp in timestamps:
        poses = {
            identifier: sample_motion(motion, timestamp)
            for identifier, motion in motions.items()
        }
        for pose in poses.values():
            pose.setdefault("anchor", [columns / 2, rows / 2, 0.0])
        render = render_frame(entities, poses, columns, rows)
        frame = {
            "timestamp_seconds": timestamp,
            "entities": [
                {
                    "id": entity.identifier,
                    "contributing_glyphs": render["visible_glyphs"][entity.identifier],
                    "cross_occluded_glyphs": (
                        render["cross_occluded_glyphs"][entity.identifier]
                    ),
                    "pose": _round_pose(poses[entity.identifier]),
                }
                for entity in entities
            ],
            "ascii": render["ascii"],
            "colors": render["colors"],
            "palette": _palette(render["colors"]),
            "visible_cells": sum(char != " " for row in render["ascii"] for char in row),
            "cross_occlusions": render["cross_occlusions"],
        }
        if include_trace:
            frame["trace"] = render["trace"]
        frames.append(frame)
    document = {
        "format": FORMAT,
        "version": VERSION,
        "title": title,
        "motion": motions,
        "canvas": {
            "columns": columns,
            "rows": rows,
            "cell_aspect": 2.1,
            "background": "#071820",
        },
        "geometry": {
            "format": GEOMETRY_FORMAT,
            "coordinate_system": "right-handed local space; +z points toward viewer",
            "normal_space": "unit length before per-frame rotation",
            "layout": "one sparse vector per rendered character sample",
            "pose_semantics": {
                "rotation_unit": "radian",
                "rotation_matrix": "Rz(z) @ Ry(y) @ Rx(x)",
                "world_axes": "+x right, +y up, +z toward viewer",
                "canvas_axes": "+column right, +row down",
                "entity_transform_order": (
                    "linear blend skinning; anisotropic scale; rotate about local "
                    "origin; translate by anchor"
                ),
                "projection": (
                    "column=floor(anchor_x+world_x+0.5); "
                    "row=floor(anchor_y-world_y/cell_aspect+0.5); "
                    "depth=anchor_z+world_z"
                ),
                "bone_rotation_space": "local parent space",
                "rest_joint_space": "entity-local coordinates",
                "skinning": (
                    "p'=sum(w_b*(J_b+R_b*(p-rest_joint_b))); "
                    "n'=normalize(sum(w_b*R_b*n))"
                ),
                "depth_direction": "higher z is closer to the viewer",
                "tie_break": (
                    "later entity iteration, then later glyph index and splat offset"
                ),
                "splat_semantics": (
                    "splat_radius r stamps a (2r+1) square; nearer samples win "
                    "each destination cell"
                ),
                "interpolation": (
                    "evaluate Motion tracks at the requested timestamp"
                ),
            },
            "entities": [_serialize_entity(entity) for entity in entities],
            "trace_included": include_trace,
        },
        "environment": [
            "one directional cool-white key light",
            "fixed orthographic character-cell projection",
            "per-glyph depth buffer with normal-based color shading",
        ],
        "frames": frames,
        "reading_contract": [
            "Treat the geometry section as the editable model and Frame ASCII as the deterministic render.",
            "Positions and normals are in model-local coordinates; bone weights use linear blend skinning.",
            "All rotations are radians; matrices use Rz(z) @ Ry(y) @ Rx(x).",
            "Higher z values are closer to the viewer; render traces identify the winning source glyph.",
            "Cross-occlusion records name both the losing and winning source glyphs.",
            "Character identities remain attached to surface samples while motion changes their projected cells.",
            "Frames are sampled poses. Evaluate Motion for times between them.",
            "Do not infer geometry hidden by the depth buffer from the final character canvas alone.",
        ],
    }
    if not frames:
        raise ValueError("至少需要一个采样时刻")
    document["checks"] = [_trace_check(document)]
    return document


def _geometry_header(entity):
    return json.dumps({
        "id": entity["id"],
        "name": entity["name"],
        "kind": entity["kind"],
        "material": entity["material"],
        "description": entity["description"],
        "splat_radius": entity["splat_radius"],
        **({"geometry_source": entity["geometry_source"]} if entity.get("geometry_source") else {}),
        "bones": entity["bones"],
    }, ensure_ascii=False, separators=(",", ":"))


def _glyph_line(glyph):
    record = {
        "p": glyph["position"],
        "n": glyph["normal"],
        "g": glyph["glyph"],
        "c": glyph["color"],
        "a": glyph["alpha"],
    }
    if glyph["weights"]:
        record["w"] = glyph["weights"]
    if glyph.get("part"):
        record["part"] = glyph["part"]
    return json.dumps(record, ensure_ascii=False, separators=(",", ":"))


def render_markdown(document):
    canvas = document["canvas"]
    lines = [
        f"# {document['format']} {document['version']} — {document['title']}",
        "",
        "> Direct AI-readable vector-character model. ASCII is the render; "
        "Glyph field is the editable geometry.",
        "",
        "## Record",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| Format | `{document['format']}/{document['version']}` |",
        f"| Geometry | `{document['geometry']['format']}` |",
        f"| Canvas | {canvas['columns']} × {canvas['rows']} character cells |",
        f"| Cell aspect | {canvas['cell_aspect']} |",
        f"| Background | `{canvas['background']}` |",
        f"| Space | {document['geometry']['coordinate_system']} |",
        f"| Rotation | {document['geometry']['pose_semantics']['rotation_matrix']}, radians |",
        f"| Depth | {document['geometry']['pose_semantics']['depth_direction']} |",
        f"| Trace | {'included' if document['geometry']['trace_included'] else 'omitted'} |",
        "",
        "## Environment",
        "",
    ]
    lines.extend(f"- {item}" for item in document["environment"])
    lines.extend([
        "",
        "## Pose semantics",
        "",
        "```json",
        json.dumps(
            document["geometry"]["pose_semantics"],
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        ),
        "```",
        "",
        "## Cast",
        "",
        "| ID | Name | Kind | Material | Glyphs | Bones |",
        "|---|---|---|---|---:|---:|",
    ])
    for entity in document["geometry"]["entities"]:
        lines.append(
            f"| `{entity['id']}` | {entity['name']} | {entity['kind']} | "
            f"{entity['material']} | {len(entity['glyphs'])} | {len(entity['bones'])} |"
        )
    if document.get("motion"):
        lines.extend([
            "", "## Motion", "",
            "Tracks add to the base pose. Time is in seconds.",
            "Linear uses rate × time. Sine uses amplitude × sin(omega × time + phase).",
            "Targets name a pose channel and axis (0, 1, 2), or a bone and its local axis.",
            "", "```json", json.dumps(document["motion"], ensure_ascii=False, indent=2), "```",
        ])
    lines.extend([
        "",
        "## Glyph field",
        "",
        "The rest geometry is stored once. Each following JSONL line is one glyph sample:",
        "`p` position, `n` normal, `g` glyph, `c` color, `a` alpha, `w` bone weights, "
        "`part` optional shape group.",
        "",
        "- JSONL line order is zero-based and equals trace `glyph_index`.",
        "- Entity rotation is rigid in radians and uses "
        "`Rz(z) @ Ry(y) @ Rx(x)` after scale.",
        "- Bone rotations are local to the parent bone and use the same matrix order.",
        "- Screen mapping: `column=floor(anchor_x+world_x+0.5)`, "
        "`row=floor(anchor_y-world_y/cell_aspect+0.5)`, "
        "`depth=anchor_z+world_z`.",
        "- Skinning: `p'=sum(w_b*(J_b+R_b*(p-rest_joint_b)))`; "
        "normals are rotation-weighted and normalized.",
        "- `splat_radius: 1` stamps a 3×3 area; the nearest sourced sample wins each cell.",
        "- Exact-depth ties are resolved in favor of later entity iteration, "
        "then later glyph index and splat offset.",
        "- Frames are key samples; this format does not encode interpolation between them.",
    ])
    for entity in document["geometry"]["entities"]:
        lines.extend([
            "",
            f"### Entity `{entity['id']}`",
            "",
            "```json",
            _geometry_header(entity),
            "```",
            "",
            "```jsonl",
        ])
        lines.extend(_glyph_line(glyph) for glyph in entity["glyphs"])
        lines.extend(["```"])
    lines.extend([
        "",
        "## Checks",
        "",
        "| Check | Expected | Actual | Result |",
        "|---|---|---|---|",
    ])
    for check in document["checks"]:
        lines.append(
            f"| {check['name']} | {check['expected']} | {check['actual']} | "
            f"{'PASS' if check['pass'] else 'FAIL'} |"
        )
    for index, frame in enumerate(document["frames"]):
        lines.extend([
            "",
            f"## Frame {index} — t={frame['timestamp_seconds']:.3f}s",
            "",
            f"Occupied cells: {frame['visible_cells']}.",
            "",
            "`Cross-occluded glyphs` counts source samples hidden by another entity, "
            "not the number of hidden destination cells.",
            "",
            "### Entity state",
            "",
            "| ID | Contributing glyphs | Cross-occluded glyphs | Low-level pose |",
            "|---|---:|---:|---|",
        ])
        for entity in frame["entities"]:
            pose = json.dumps(entity["pose"], ensure_ascii=False, separators=(",", ":"))
            lines.append(
                f"| `{entity['id']}` | {entity['contributing_glyphs']} | "
                f"{entity['cross_occluded_glyphs']} | `{pose}` |"
            )
        lines.extend([
            "",
            "### Cross-object occlusion",
            "",
            "| Losing glyph | Winning glyph | Example cell | Loser z | Winner z | Lost cells |",
            "|---|---|---|---:|---:|---:|",
        ])
        for event in frame["cross_occlusions"]:
            lines.append(
                f"| `{event['loser_entity']}#{event['loser_glyph_index']}` | "
                f"`{event['winner_entity']}#{event['winner_glyph_index']}` | "
                f"({event['x']}, {event['y']}) | {event['loser_z']} | "
                f"{event['winner_z']} | {event['lost_cells']} |"
            )
        lines.extend(["", "### Visible character canvas", "", "````text"])
        lines.extend(frame["ascii"])
        lines.extend(["````", "", "### Palette", ""])
        lines.append(", ".join(
            f"`{item['color']}`×{item['glyph_cells']}" for item in frame["palette"]
        ))
        if frame.get("trace"):
            lines.extend([
                "",
                "### Render trace",
                "",
                "Each occupied cell names the winning source glyph after splat and depth testing.",
                "",
                "```text",
                "x y z entity glyph_index glyph color alpha",
            ])
            lines.extend(
                f"{item['x']:03d} {item['y']:02d} {item['z']:.4f} "
                f"{item['entity']} {item['glyph_index']:04d} "
                f"{item['char']} {item['color']} {item['alpha']:03d}"
                for item in frame["trace"]
            )
            lines.extend(["```"])
    lines.extend(["", "## Reading contract", ""])
    lines.extend(f"- {item}" for item in document["reading_contract"])
    lines.append("")
    return "\n".join(lines)


def save_markdown(document, path):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_markdown(document), encoding="utf-8", newline="\n")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Export a pseudo-3D sparse glyph-vector demonstration as ASCAI."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "比赛交付" / "Ascll-Vector-Demo.ascai.md",
    )
    parser.add_argument("--columns", type=int, default=128)
    parser.add_argument("--rows", type=int, default=64)
    parser.add_argument(
        "--no-trace",
        action="store_true",
        help="omit exact per-cell render traces",
    )
    args = parser.parse_args(argv)
    document = capture_demo(
        columns=args.columns,
        rows=args.rows,
        include_trace=not args.no_trace,
    )
    save_markdown(document, args.output)
    print(json.dumps({
        "ok": True,
        "output": str(args.output.resolve()),
        "format": f"{FORMAT}/{VERSION}",
        "geometry": GEOMETRY_FORMAT,
        "frames": len(document["frames"]),
        "entities": len(document["geometry"]["entities"]),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

