"""NumPy batch backend for large character-vector cell scenes.

Geometry remains owned by :mod:`glyph_vectors`. This module only replaces the
per-glyph Python loop with array transforms and one deterministic depth pass.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

import glyph_vectors
import visual_director

try:
    import glyph_numba
except ImportError:  # pragma: no cover - environment-dependent
    glyph_numba = None
else:
    if glyph_numba.njit is None:
        glyph_numba = None


@dataclass(frozen=True)
class GlyphCellBatch:
    xs: np.ndarray
    ys: np.ndarray
    zs: np.ndarray
    colors: np.ndarray
    alphas: np.ndarray
    char_indexes: np.ndarray
    entity_indexes: np.ndarray
    glyph_indexes: np.ndarray
    glyph_chars: tuple[str, ...]


@lru_cache(maxsize=128)
def _prepare_entity(entity):
    glyphs = entity.glyphs
    material_context = visual_director.entity_context(entity)
    positions = np.asarray(
        [glyph.position for glyph in glyphs],
        dtype="f8",
    )
    normals = np.asarray(
        [glyph.normal for glyph in glyphs],
        dtype="f8",
    )
    colors = np.asarray(
        [glyph_vectors._hex_rgb(glyph.color) for glyph in glyphs],
        dtype="f8",
    )
    colors = np.rint(
        colors
        * np.asarray(
            [
                visual_director.glyph_shade(glyph.part, material_context)
                for glyph in glyphs
            ],
            dtype="f8",
        )[:, None]
    ).clip(0, 255)
    alpha = np.asarray(
        [glyph.alpha for glyph in glyphs],
        dtype="i2",
    )
    bone_index = {
        bone.identifier: index
        for index, bone in enumerate(entity.bones)
    }
    weight_count = max((len(glyph.weights) for glyph in glyphs), default=0)
    bone_ids = np.full(
        (len(glyphs), weight_count),
        -1,
        dtype="i4",
    )
    weights = np.zeros(
        (len(glyphs), weight_count),
        dtype="f8",
    )
    for glyph_index, glyph in enumerate(glyphs):
        for weight_index, (identifier, weight) in enumerate(glyph.weights):
            bone_ids[glyph_index, weight_index] = bone_index[identifier]
            weights[glyph_index, weight_index] = weight
    return {
        "positions": positions,
        "normals": normals,
        "colors": colors,
        "alpha": alpha,
        "chars": tuple(glyph.char for glyph in glyphs),
        "bone_ids": bone_ids,
        "weights": weights,
    }


def _pose_arrays(entity, pose):
    prepared = _prepare_entity(entity)
    positions = prepared["positions"].copy()
    normals = prepared["normals"].copy()
    bone_ids = prepared["bone_ids"]
    weights = prepared["weights"]
    weight_sum = weights.sum(axis=1)
    weighted = weight_sum > 0.0
    if np.any(weighted) and entity.bones:
        poses, rest_joints = glyph_vectors._prepare_bones(
            entity.bones,
            pose.get("bones", {}),
        )
        joints = np.asarray(
            [poses[bone.identifier][0] for bone in entity.bones],
            dtype="f8",
        )
        rotations = np.asarray(
            [poses[bone.identifier][1] for bone in entity.bones],
            dtype="f8",
        )
        rests = np.asarray(
            [rest_joints[bone.identifier] for bone in entity.bones],
            dtype="f8",
        )
        selected_ids = np.maximum(bone_ids, 0)
        selected_joints = joints[selected_ids]
        selected_rotations = rotations[selected_ids]
        selected_rests = rests[selected_ids]
        relative = (
            prepared["positions"][:, None, :]
            - selected_rests
        )
        rotated_positions = np.einsum(
            "nkij,nkj->nki",
            selected_rotations,
            relative,
            optimize=True,
        )
        transformed = selected_joints + rotated_positions
        skinned_positions = np.sum(
            weights[:, :, None] * transformed,
            axis=1,
        )
        rotated_normals = np.einsum(
            "nkij,nj->nki",
            selected_rotations,
            prepared["normals"],
            optimize=True,
        )
        skinned_normals = np.sum(
            weights[:, :, None] * rotated_normals,
            axis=1,
        )
        lengths = np.sqrt(np.sum(skinned_normals * skinned_normals, axis=1))
        skinned_normals /= np.maximum(lengths[:, None], 1e-12)
        positions[weighted] = skinned_positions[weighted]
        normals[weighted] = skinned_normals[weighted]
    return prepared, positions, normals


def _shaded_colors(colors, brightness):
    values = np.rint(colors * brightness[:, None])
    return np.clip(values, 0, 255).astype("u1")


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
    """Return the same ``trace`` and ``visible_glyphs`` contract as source cells."""
    if glyph_numba is not None and not include_trace:
        result = glyph_numba.render_cells(
            entities,
            poses,
            columns,
            rows,
            cell_aspect,
            light,
            ambient,
            diffuse,
            camera=camera,
            include_trace=include_trace,
        )
        if include_trace:
            return result
        return {
            "cells": GlyphCellBatch(
                xs=result["xs"],
                ys=result["ys"],
                zs=result["zs"],
                colors=result["colors"],
                alphas=result["alphas"],
                char_indexes=result["char_indexes"],
                entity_indexes=result["entity_indexes"],
                glyph_indexes=result["glyph_indexes"],
                glyph_chars=result["glyph_chars"],
            ),
            "visible_glyphs": result["visible_glyphs"],
        }
    entities = tuple(entities)
    visible = {entity.identifier: 0 for entity in entities}
    identifiers = set(visible)
    unknown = set(poses) - identifiers
    if unknown:
        raise ValueError(f"未知实体姿态: {sorted(unknown)[0]}")
    if any(
        not 0 <= entity.splat_radius <= 2
        for entity in entities
    ):
        raise ValueError("字符泼溅半径范围为 0–2")

    light_array = np.asarray(glyph_vectors._normalize(light), dtype="f8")
    camera_values = None
    if camera is not None:
        eye, forward, right, camera_up = camera.basis()
        camera_values = (
            np.asarray(eye, dtype="f8"),
            np.asarray(forward, dtype="f8"),
            np.asarray(right, dtype="f8"),
            np.asarray(camera_up, dtype="f8"),
            rows * cell_aspect
            / (2.0 * math.tan(camera.fov_y * 0.5)),
        )

    candidates = []
    all_colors = []
    all_alpha = []
    all_chars = []
    glyph_offsets = []
    traversal_base = 0
    next_glyph = 0
    for entity_index, entity in enumerate(entities):
        prepared, positions, normals = _pose_arrays(
            entity,
            poses[entity.identifier],
        )
        pose = poses[entity.identifier]
        anchor = np.asarray(
            pose.get("anchor", (columns / 2, rows / 2, 0.0)),
            dtype="f8",
        )
        scale = np.asarray(
            pose.get("scale", (1.0, 1.0, 1.0)),
            dtype="f8",
        )
        rotation = np.asarray(
            glyph_vectors.rotation_matrix(
                pose.get("rotation", (0.0, 0.0, 0.0))
            ),
            dtype="f8",
        )
        local = positions * scale
        world = local @ rotation.T + anchor
        inverse_scale = np.maximum(scale, 1e-9)
        world_normals = (normals / inverse_scale) @ rotation.T
        lengths = np.sqrt(np.sum(world_normals * world_normals, axis=1))
        world_normals /= np.maximum(lengths[:, None], 1e-12)
        lambert = np.maximum(world_normals @ light_array, 0.0)
        brightness = ambient + diffuse * lambert
        all_colors.append(_shaded_colors(prepared["colors"], brightness))
        all_alpha.append(prepared["alpha"])
        all_chars.extend(prepared["chars"])
        glyph_offsets.append(next_glyph)
        next_glyph += len(entity.glyphs)

        if camera_values is None:
            projected_x = world[:, 0]
            projected_y = anchor[1] - (world[:, 1] - anchor[1]) / cell_aspect
            projected_z = world[:, 2]
        else:
            eye, forward, right, camera_up, focal = camera_values
            relative = world - eye
            distance = relative @ forward
            valid_depth = (distance >= camera.near) & (distance <= camera.far)
            safe_distance = np.where(valid_depth, distance, 1.0)
            projected_x = (
                columns * 0.5
                + (relative @ right) / safe_distance * focal
            )
            projected_y = (
                rows * 0.5
                - (relative @ camera_up) / safe_distance * focal / cell_aspect
            )
            projected_z = -distance
            projected_x = np.where(valid_depth, projected_x, np.nan)

        columns_cell = np.floor(projected_x + 0.5)
        rows_cell = np.floor(projected_y + 0.5)
        valid = (
            np.isfinite(columns_cell)
            & np.isfinite(rows_cell)
            & np.isfinite(projected_z)
            & (columns_cell >= 0)
            & (columns_cell < columns)
            & (rows_cell >= 0)
            & (rows_cell < rows)
        )
        source_indexes = np.flatnonzero(valid)
        if not len(source_indexes):
            continue
        radius = entity.splat_radius
        offsets = np.asarray(
            glyph_vectors._splat_offsets(radius),
            dtype="f8",
        )
        repeated = np.repeat(source_indexes, len(offsets))
        offset_indexes = np.tile(
            np.arange(len(offsets), dtype="i8"),
            len(source_indexes),
        )
        sample_x = (
            columns_cell[repeated]
            + offsets[offset_indexes, 0]
        )
        sample_y = (
            rows_cell[repeated]
            + offsets[offset_indexes, 1]
        )
        sample_z = (
            projected_z[repeated]
            - offsets[offset_indexes, 2]
        )
        sample_valid = (
            (sample_x >= 0)
            & (sample_x < columns)
            & (sample_y >= 0)
            & (sample_y < rows)
        )
        repeated = repeated[sample_valid]
        offset_indexes = offset_indexes[sample_valid]
        sample_x = sample_x[sample_valid].astype("i4")
        sample_y = sample_y[sample_valid].astype("i4")
        sample_z = sample_z[sample_valid]
        cell_indexes = sample_y * columns + sample_x
        entity_indexes = np.full(len(cell_indexes), entity_index, dtype="i4")
        tie_order = (
            traversal_base
            + repeated * len(offsets)
            + offset_indexes
        )
        traversal_base += len(entity.glyphs) * len(offsets)
        candidates.append((
            cell_indexes,
            sample_z,
            repeated,
            entity_indexes,
            tie_order,
        ))

    if not candidates:
        return {"trace": [], "visible_glyphs": visible}

    cell_indexes = np.concatenate([item[0] for item in candidates])
    sample_z = np.concatenate([item[1] for item in candidates])
    source_indexes = np.concatenate([item[2] for item in candidates])
    entity_indexes = np.concatenate([item[3] for item in candidates])
    tie_order = np.concatenate([item[4] for item in candidates])
    glyph_offset_array = np.asarray(glyph_offsets, dtype="i8")
    global_event_sources = (
        source_indexes
        + glyph_offset_array[entity_indexes]
    )
    contributed = np.zeros(len(all_chars), dtype="u1")
    current_depth = np.full(columns * rows, -np.inf)
    for event in np.argsort(tie_order, kind="stable"):
        index = cell_indexes[event]
        depth_value = sample_z[event]
        if depth_value >= current_depth[index]:
            current_depth[index] = depth_value
            contributed[global_event_sources[event]] = 1
    ordering = np.lexsort((tie_order, sample_z, cell_indexes))
    sorted_cells = cell_indexes[ordering]
    winners = ordering[
        np.r_[
            sorted_cells[1:] != sorted_cells[:-1],
            True,
        ]
    ]
    winning_cells = cell_indexes[winners]
    winning_z = sample_z[winners]
    winning_sources = source_indexes[winners]
    winning_entities = entity_indexes[winners]

    color_bank = np.concatenate(all_colors)
    alpha_bank = np.concatenate(all_alpha)
    global_sources = (
        winning_sources
        + glyph_offset_array[winning_entities]
    )
    winning_colors = color_bank[global_sources]
    winning_alpha = alpha_bank[global_sources].tolist()
    visible_counts = {}
    next_glyph = 0
    for entity_index, entity in enumerate(entities):
        end = next_glyph + len(entity.glyphs)
        visible_counts[entity.identifier] = int(
            contributed[next_glyph:end].sum()
        )
        next_glyph = end
    if not include_trace:
        char_indexes = {}
        glyph_chars = []
        source_char_indexes = np.empty(len(all_chars), dtype="u2")
        for index, char in enumerate(all_chars):
            char_index = char_indexes.get(char)
            if char_index is None:
                char_index = len(glyph_chars)
                char_indexes[char] = char_index
                glyph_chars.append(char)
            source_char_indexes[index] = char_index
        return {
            "cells": GlyphCellBatch(
                xs=(winning_cells % columns).astype("u2"),
                ys=(winning_cells // columns).astype("u2"),
                zs=winning_z.astype("f8"),
                colors=winning_colors,
                alphas=np.asarray(winning_alpha, dtype="u1"),
                char_indexes=source_char_indexes[global_sources],
                entity_indexes=winning_entities.astype("u2"),
                glyph_indexes=winning_sources.astype("u4"),
                glyph_chars=tuple(glyph_chars),
            ),
            "visible_glyphs": visible_counts,
        }
    trace = []
    for index, cell in enumerate(winning_cells.tolist()):
        entity_index = int(winning_entities[index])
        glyph_index = int(winning_sources[index])
        y, x = divmod(cell, columns)
        red, green, blue = winning_colors[index].tolist()
        trace.append((
            x,
            y,
            round(float(winning_z[index]), 4),
            all_chars[glyph_offsets[entity_index] + glyph_index],
            glyph_vectors._shaded_hex(red, green, blue),
            int(winning_alpha[index]),
        ))
    return {"trace": trace, "visible_glyphs": visible_counts}
