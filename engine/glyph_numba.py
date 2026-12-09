"""Compiled CPU batch kernel for very large character-vector scenes."""

from __future__ import annotations

import math
from collections import OrderedDict

import numpy as np

try:
    from numba import njit
except ImportError:  # pragma: no cover - environment-dependent
    njit = None

import glyph_vectors
import visual_director


def _jit(function):
    if njit is None:
        return function
    return njit(cache=True)(function)


@_jit
def _render_kernel(
    positions,
    normals,
    bone_ids,
    weights,
    source_colors,
    source_alpha,
    source_chars,
    source_entities,
    source_glyphs,
    bone_rests,
    bone_joints,
    bone_rotations,
    entity_anchors,
    entity_scales,
    entity_rotations,
    entity_radii,
    entity_skinning,
    entity_uniform_scale,
    entity_identity_rotation,
    eye,
    forward,
    right,
    camera_up,
    camera_enabled,
    near,
    far,
    focal,
    columns,
    rows,
    cell_aspect,
    light,
    ambient,
    diffuse,
):
    glyph_count = len(positions)
    entity_count = len(entity_anchors)
    cell_count = columns * rows
    depths = np.full(cell_count, -np.inf)
    owner = np.full(cell_count, -1, dtype=np.int64)
    owner_normals = np.zeros((cell_count, 3))
    owner_colors = np.zeros((cell_count, 3), dtype=np.uint8)
    owner_alpha = np.zeros(cell_count, dtype=np.int16)
    owner_chars = np.zeros(cell_count, dtype=np.int32)
    owner_entities = np.zeros(cell_count, dtype=np.int32)
    owner_glyphs = np.zeros(cell_count, dtype=np.int32)
    owner_z = np.zeros(cell_count)
    contributed = np.zeros(glyph_count, dtype=np.uint8)

    for glyph_index in range(glyph_count):
        position_x = positions[glyph_index, 0]
        position_y = positions[glyph_index, 1]
        position_z = positions[glyph_index, 2]
        normal_x = normals[glyph_index, 0]
        normal_y = normals[glyph_index, 1]
        normal_z = normals[glyph_index, 2]
        entity_index = source_entities[glyph_index]
        weight_sum = 0.0
        if entity_skinning[entity_index]:
            for weight_index in range(weights.shape[1]):
                weight_sum += weights[glyph_index, weight_index]
        if weight_sum > 0.0:
            skinned_x = 0.0
            skinned_y = 0.0
            skinned_z = 0.0
            skinned_nx = 0.0
            skinned_ny = 0.0
            skinned_nz = 0.0
            for weight_index in range(weights.shape[1]):
                weight = weights[glyph_index, weight_index]
                if weight == 0.0:
                    continue
                bone = bone_ids[glyph_index, weight_index]
                relative_x = position_x - bone_rests[bone, 0]
                relative_y = position_y - bone_rests[bone, 1]
                relative_z = position_z - bone_rests[bone, 2]
                rotation = bone_rotations[bone]
                skinned_x += weight * (
                    bone_joints[bone, 0]
                    + rotation[0, 0] * relative_x
                    + rotation[0, 1] * relative_y
                    + rotation[0, 2] * relative_z
                )
                skinned_y += weight * (
                    bone_joints[bone, 1]
                    + rotation[1, 0] * relative_x
                    + rotation[1, 1] * relative_y
                    + rotation[1, 2] * relative_z
                )
                skinned_z += weight * (
                    bone_joints[bone, 2]
                    + rotation[2, 0] * relative_x
                    + rotation[2, 1] * relative_y
                    + rotation[2, 2] * relative_z
                )
                skinned_nx += weight * (
                    rotation[0, 0] * normal_x
                    + rotation[0, 1] * normal_y
                    + rotation[0, 2] * normal_z
                )
                skinned_ny += weight * (
                    rotation[1, 0] * normal_x
                    + rotation[1, 1] * normal_y
                    + rotation[1, 2] * normal_z
                )
                skinned_nz += weight * (
                    rotation[2, 0] * normal_x
                    + rotation[2, 1] * normal_y
                    + rotation[2, 2] * normal_z
                )
            position_x = skinned_x
            position_y = skinned_y
            position_z = skinned_z
            normal_length = math.sqrt(
                skinned_nx * skinned_nx
                + skinned_ny * skinned_ny
                + skinned_nz * skinned_nz
            )
            normal_length = max(normal_length, 1e-12)
            normal_x = skinned_nx / normal_length
            normal_y = skinned_ny / normal_length
            normal_z = skinned_nz / normal_length

        scale_x = entity_scales[entity_index, 0]
        scale_y = entity_scales[entity_index, 1]
        scale_z = entity_scales[entity_index, 2]
        local_x = position_x * scale_x
        local_y = position_y * scale_y
        local_z = position_z * scale_z
        anchor_x = entity_anchors[entity_index, 0]
        anchor_y = entity_anchors[entity_index, 1]
        anchor_z = entity_anchors[entity_index, 2]
        rotation = entity_rotations[entity_index]
        if entity_identity_rotation[entity_index]:
            world_x = anchor_x + local_x
            world_y = anchor_y + local_y
            world_z = anchor_z + local_z
        else:
            world_x = (
                anchor_x
                + rotation[0, 0] * local_x
                + rotation[0, 1] * local_y
                + rotation[0, 2] * local_z
            )
            world_y = (
                anchor_y
                + rotation[1, 0] * local_x
                + rotation[1, 1] * local_y
                + rotation[1, 2] * local_z
            )
            world_z = (
                anchor_z
                + rotation[2, 0] * local_x
                + rotation[2, 1] * local_y
                + rotation[2, 2] * local_z
            )
        if entity_uniform_scale[entity_index]:
            normalized_x = normal_x
            normalized_y = normal_y
            normalized_z = normal_z
        else:
            normalized_x = normal_x / max(scale_x, 1e-9)
            normalized_y = normal_y / max(scale_y, 1e-9)
            normalized_z = normal_z / max(scale_z, 1e-9)
        if entity_identity_rotation[entity_index]:
            world_nx = normalized_x
            world_ny = normalized_y
            world_nz = normalized_z
        else:
            world_nx = (
                rotation[0, 0] * normalized_x
                + rotation[0, 1] * normalized_y
                + rotation[0, 2] * normalized_z
            )
            world_ny = (
                rotation[1, 0] * normalized_x
                + rotation[1, 1] * normalized_y
                + rotation[1, 2] * normalized_z
            )
            world_nz = (
                rotation[2, 0] * normalized_x
                + rotation[2, 1] * normalized_y
                + rotation[2, 2] * normalized_z
            )
        if not entity_uniform_scale[entity_index]:
            world_length = math.sqrt(
                world_nx * world_nx
                + world_ny * world_ny
                + world_nz * world_nz
            )
            world_length = max(world_length, 1e-12)
            world_nx /= world_length
            world_ny /= world_length
            world_nz /= world_length

        if camera_enabled:
            relative_x = world_x - eye[0]
            relative_y = world_y - eye[1]
            relative_z = world_z - eye[2]
            distance = (
                forward[0] * relative_x
                + forward[1] * relative_y
                + forward[2] * relative_z
            )
            if distance < near or distance > far:
                continue
            projected_x = (
                columns * 0.5
                + (
                    right[0] * relative_x
                    + right[1] * relative_y
                    + right[2] * relative_z
                ) / distance * focal
            )
            projected_y = (
                rows * 0.5
                - (
                    camera_up[0] * relative_x
                    + camera_up[1] * relative_y
                    + camera_up[2] * relative_z
                ) / distance * focal / cell_aspect
            )
            projected_z = -distance
        else:
            projected_x = world_x
            projected_y = (
                entity_anchors[entity_index, 1]
                - (world_y - entity_anchors[entity_index, 1]) / cell_aspect
            )
            projected_z = world_z

        cell_x = int(math.floor(projected_x + 0.5))
        cell_y = int(math.floor(projected_y + 0.5))
        radius = int(entity_radii[entity_index])
        for offset_y in range(-radius, radius + 1):
            draw_y = cell_y + offset_y
            if draw_y < 0 or draw_y >= rows:
                continue
            for offset_x in range(-radius, radius + 1):
                draw_x = cell_x + offset_x
                if draw_x < 0 or draw_x >= columns:
                    continue
                index = draw_y * columns + draw_x
                sample_depth = projected_z - 0.01 * (
                    abs(offset_x) + abs(offset_y)
                )
                if sample_depth < depths[index]:
                    continue
                depths[index] = sample_depth
                owner[index] = glyph_index
                owner_z[index] = sample_depth
                owner_normals[index, 0] = world_nx
                owner_normals[index, 1] = world_ny
                owner_normals[index, 2] = world_nz
                owner_colors[index, 0] = source_colors[glyph_index, 0]
                owner_colors[index, 1] = source_colors[glyph_index, 1]
                owner_colors[index, 2] = source_colors[glyph_index, 2]
                owner_alpha[index] = source_alpha[glyph_index]
                owner_chars[index] = source_chars[glyph_index]
                owner_entities[index] = entity_index
                owner_glyphs[index] = source_glyphs[glyph_index]
                contributed[glyph_index] = 1

    visible = np.zeros(entity_count, dtype=np.int32)
    for glyph_index in range(glyph_count):
        if contributed[glyph_index]:
            visible[source_entities[glyph_index]] += 1
    return (
        owner,
        owner_z,
        owner_normals,
        owner_colors,
        owner_alpha,
        owner_chars,
        owner_entities,
        owner_glyphs,
        visible,
        light,
        ambient,
        diffuse,
    )


def _build_scene_arrays(entities):
    glyph_count = sum(len(entity.glyphs) for entity in entities)
    positions = np.empty((glyph_count, 3), dtype="f8")
    normals = np.empty((glyph_count, 3), dtype="f8")
    colors = np.empty((glyph_count, 3), dtype="u1")
    alpha = np.empty(glyph_count, dtype="i2")
    source_entities = np.empty(glyph_count, dtype="i4")
    source_glyphs = np.empty(glyph_count, dtype="i4")
    weight_count = max(
        (len(glyph.weights) for entity in entities for glyph in entity.glyphs),
        default=0,
    )
    bone_ids = np.full((glyph_count, weight_count), -1, dtype="i4")
    weights = np.zeros((glyph_count, weight_count), dtype="f8")
    chars = []
    char_indexes = {}
    source_chars = np.empty(glyph_count, dtype="i4")
    bone_rests = []
    next_glyph = 0
    for entity_index, entity in enumerate(entities):
        material_context = visual_director.entity_context(entity)
        bone_offset = len(bone_rests)
        bone_index = {
            bone.identifier: bone_offset + index
            for index, bone in enumerate(entity.bones)
        }
        bone_rests.extend(bone.rest_joint for bone in entity.bones)
        for glyph_index, glyph in enumerate(entity.glyphs):
            index = next_glyph + glyph_index
            positions[index] = glyph.position
            normals[index] = glyph.normal
            colors[index] = np.rint(
                np.asarray(glyph_vectors._hex_rgb(glyph.color), dtype="f8")
                * visual_director.glyph_shade(glyph.part, material_context)
            ).clip(0, 255)
            alpha[index] = glyph.alpha
            source_entities[index] = entity_index
            source_glyphs[index] = glyph_index
            char_index = char_indexes.get(glyph.char)
            if char_index is None:
                char_index = len(chars)
                chars.append(glyph.char)
                char_indexes[glyph.char] = char_index
            source_chars[index] = char_index
            for weight_index, (identifier, weight) in enumerate(glyph.weights):
                bone_ids[index, weight_index] = bone_index[identifier]
                weights[index, weight_index] = weight
        next_glyph += len(entity.glyphs)
    return (
        positions,
        normals,
        bone_ids,
        weights,
        colors,
        alpha,
        source_chars,
        source_entities,
        source_glyphs,
        np.asarray(bone_rests, dtype="f8").reshape(-1, 3),
        tuple(chars),
        np.asarray([entity.splat_radius for entity in entities], dtype="i4"),
    )


_PREPARED_SCENES = OrderedDict()


def _prepare_scene(entities):
    """Cache immutable scene arrays without hashing every glyph each frame."""
    entities = tuple(entities)
    key = tuple(id(entity) for entity in entities)
    cached = _PREPARED_SCENES.get(key)
    if cached is not None:
        _PREPARED_SCENES.move_to_end(key)
        return cached[1]
    prepared = _build_scene_arrays(entities)
    _PREPARED_SCENES[key] = (entities, prepared)
    if len(_PREPARED_SCENES) > 64:
        _PREPARED_SCENES.popitem(last=False)
    return prepared


def render_cells(
    entities,
    poses,
    columns,
    rows,
    cell_aspect=2.1,
    light=glyph_vectors.DEFAULT_LIGHT,
    ambient=glyph_vectors.DEFAULT_AMBIENT,
    diffuse=glyph_vectors.DEFAULT_DIFFUSE,
    *,
    camera=None,
    include_trace=True,
):
    if njit is None:
        raise RuntimeError("Numba backend unavailable")
    entities = tuple(entities)
    (
        positions,
        normals,
        bone_ids,
        weights,
        colors,
        alpha,
        source_chars,
        source_entities,
        source_glyphs,
        bone_rests,
        chars,
        radii,
    ) = _prepare_scene(entities)
    bone_joints = np.array(bone_rests, copy=True)
    bone_rotations = np.repeat(
        np.eye(3, dtype="f8")[None, :, :],
        len(bone_rests),
        axis=0,
    )
    anchors = np.empty((len(entities), 3), dtype="f8")
    scales = np.empty((len(entities), 3), dtype="f8")
    rotations = np.empty((len(entities), 3, 3), dtype="f8")
    entity_skinning = np.zeros(len(entities), dtype=np.bool_)
    entity_uniform_scale = np.zeros(len(entities), dtype=np.bool_)
    entity_identity_rotation = np.zeros(len(entities), dtype=np.bool_)
    bone_offset = 0
    for entity_index, entity in enumerate(entities):
        pose = poses[entity.identifier]
        anchors[entity_index] = pose.get(
            "anchor",
            (columns / 2, rows / 2, 0.0),
        )
        scale_values = tuple(float(value) for value in pose.get(
            "scale",
            (1.0, 1.0, 1.0),
        ))
        scales[entity_index] = scale_values
        entity_uniform_scale[entity_index] = (
            max(scale_values) - min(scale_values) <= 1e-12
        )
        rotation_values = tuple(float(value) for value in pose.get(
            "rotation",
            (0.0, 0.0, 0.0),
        ))
        rotations[entity_index] = glyph_vectors.rotation_matrix(
            rotation_values
        )
        entity_identity_rotation[entity_index] = all(
            abs(value) <= 1e-15 for value in rotation_values
        )
        posed_bones = pose.get("bones", {})
        entity_skinning[entity_index] = bool(posed_bones)
        if posed_bones:
            bone_poses, _rest_joints = glyph_vectors._prepare_bones(
                entity.bones,
                posed_bones,
            )
            for bone_index, bone in enumerate(entity.bones):
                joint, rotation = bone_poses[bone.identifier]
                bone_joints[bone_offset + bone_index] = joint
                bone_rotations[bone_offset + bone_index] = rotation
        bone_offset += len(entity.bones)

    if camera is None:
        eye = np.zeros(3)
        forward = np.zeros(3)
        right = np.zeros(3)
        camera_up = np.zeros(3)
        camera_enabled = False
        near = far = focal = 0.0
    else:
        eye, forward, right, camera_up = (
            np.asarray(value, dtype="f8")
            for value in camera.basis()
        )
        camera_enabled = True
        near = camera.near
        far = camera.far
        focal = (
            rows * cell_aspect
            / (2.0 * math.tan(camera.fov_y * 0.5))
        )
    (
        owner,
        owner_z,
        owner_normals,
        owner_colors,
        owner_alpha,
        owner_chars,
        owner_entities,
        owner_glyphs,
        visible_counts,
        light_array,
        ambient,
        diffuse,
    ) = _render_kernel(
        positions,
        normals,
        bone_ids,
        weights,
        colors,
        alpha,
        source_chars,
        source_entities,
        source_glyphs,
        bone_rests,
        bone_joints,
        bone_rotations,
        anchors,
        scales,
        rotations,
        radii,
        entity_skinning,
        entity_uniform_scale,
        entity_identity_rotation,
        eye,
        forward,
        right,
        camera_up,
        camera_enabled,
        near,
        far,
        focal,
        columns,
        rows,
        cell_aspect,
        np.asarray(glyph_vectors._normalize(light), dtype="f8"),
        ambient,
        diffuse,
    )
    visible = {
        entity.identifier: int(visible_counts[index])
        for index, entity in enumerate(entities)
    }
    occupied = np.flatnonzero(owner >= 0)
    selected_normals = owner_normals[occupied]
    lambert = np.maximum(selected_normals @ light_array, 0.0)
    brightness = ambient + diffuse * lambert
    shaded_colors = np.rint(
        owner_colors[occupied] * brightness[:, None]
    ).clip(0, 255).astype("u1")
    if not include_trace:
        return {
            "xs": (occupied % columns).astype("u2"),
            "ys": (occupied // columns).astype("u2"),
            "zs": owner_z[occupied].astype("f8"),
            "colors": shaded_colors,
            "alphas": owner_alpha[occupied].astype("u1"),
            "char_indexes": owner_chars[occupied].astype("u2"),
            "entity_indexes": owner_entities[occupied].astype("u2"),
            "glyph_indexes": owner_glyphs[occupied].astype("u4"),
            "glyph_chars": chars,
            "visible_glyphs": visible,
        }
    trace = []
    for index, cell_index in enumerate(occupied.tolist()):
        y, x = divmod(cell_index, columns)
        red, green, blue = shaded_colors[index].tolist()
        trace.append((
            x,
            y,
            round(owner_z[cell_index], 4),
            chars[int(owner_chars[cell_index])],
            glyph_vectors._shaded_hex(red, green, blue),
            int(owner_alpha[cell_index]),
        ))
    return {"trace": trace, "visible_glyphs": visible}
