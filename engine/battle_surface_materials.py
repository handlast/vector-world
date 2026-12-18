"""Dynamic battle-damage material transitions for Shibuya VEC1.

Transitions live voxel material IDs and surface state flags when skills hit:
- Malevolent Shrine (`shred`):
    * glass -> 114 (shattered_tempered_glass) + STATE_SLASH_CUT
    * steel/metal -> 113 (exposed_bent_rebar) + STATE_SLASH_CUT
    * concrete/facade -> 118 (shrine_mirror_cut_face) + STATE_SLASH_CUT
- Thermobaric Fuga (`blast` with vaporize_half_extent > 0 or high strength):
    * inner blast zone -> 115 (fuga_charred_carbon) + STATE_SCORCHED (darkened albedo)
    * outer rim -> 116 (molten_ember_edge) + STATE_SCORCHED (ember rim tint)
- Hollow Purple / Unlimited Purple (`erase` rim):
    * rim voxels -> 126 (hollow_purple_afterglow) + STATE_CURSED_RESIDUE
- Structural collapse fracture:
    * concrete fracture edges -> 112 (fresh_concrete_fracture)

Every change is 100% reversible on scene reset via `restore_battle_surfaces(game)`.
"""
from __future__ import annotations

import numpy as np

from surface_catalog import BASE_IDS, DISTRICT, LEGACY
from shibuya_materials_128 import (
    STATE_CURSED_RESIDUE,
    STATE_SCORCHED,
    STATE_SLASH_CUT,
)

MAT_CONCRETE_FRACTURE = BASE_IDS["fresh_concrete_fracture"]
MAT_EXPOSED_REBAR = BASE_IDS["exposed_bent_rebar"]
MAT_SHATTERED_GLASS = BASE_IDS["shattered_tempered_glass"]
MAT_FUGA_CHARRED = BASE_IDS["fuga_charred_carbon"]
MAT_MOLTEN_EMBER = BASE_IDS["molten_ember_edge"]
MAT_SHRINE_CUT = BASE_IDS["shrine_mirror_cut_face"]
MAT_PURPLE_AFTERGLOW = BASE_IDS["hollow_purple_afterglow"]

_CUT_SLOTS = np.full(256, MAT_SHRINE_CUT, dtype=np.uint16)
_CUT_SLOTS[[8, 9, 10, 11, 12, 65, 75, 90, 97, 106, 114]] = MAT_SHATTERED_GLASS
_CUT_SLOTS[[24, 25, 26, 27, 28, 29, 74, 77, 83, 85, 88, 89, 92, 93, 102, 110, 113]] = MAT_EXPOSED_REBAR


def _layout(game):
    return DISTRICT if getattr(game, "_extended_surfaces", False) else LEGACY


def _targets(game, indices):
    mat = getattr(game, "_vector_material", None)
    if mat is None or mat.dtype != np.uint16 or indices is None or not len(indices):
        return None, ()
    if getattr(game, "_orig_vector_material", None) is None:
        game._orig_vector_material = mat.copy()
        game._battle_mat_dirty = set()
    idx = np.asarray(indices, dtype=np.intp)
    return mat, np.unique(idx[(idx >= 0) & (idx < len(mat))])


def _apply(game, idx, slots, state):
    mat = game._vector_material
    old = mat[idx]
    updated = _layout(game).replace_base(old, slots, state)
    changed = updated != old
    ids = idx[changed]
    mat[ids] = updated[changed]
    game._battle_mat_dirty.update(ids.tolist())
    return len(ids)


def apply_shrine_slash_surface(game, indices) -> int:
    mat, idx = _targets(game, indices)
    if not len(idx):
        return 0
    # Repeat cuts must still recognize the underlying glass or metal.
    slots = _CUT_SLOTS[game._orig_vector_material[idx] & _layout(game).base_mask]
    return _apply(game, idx, slots, STATE_SLASH_CUT)


def apply_fuga_scorch_surface(game, indices, center, radius: float) -> int:
    mat, idx = _targets(game, indices)
    raster = getattr(game, "rasterizer", None)
    if not len(idx) or raster is None:
        return 0
    delta = raster.positions[idx] + raster.offsets[idx] - np.asarray(center, dtype=np.float32)
    inner = np.einsum("ij,ij->i", delta, delta) <= (max(1., float(radius)) * .72) ** 2
    slots = np.where(inner, MAT_FUGA_CHARRED, MAT_MOLTEN_EMBER).astype(np.uint16)
    if getattr(raster, "colors", None) is not None:
        # Snapshot environment colors on first scorch. Red occupies the low byte.
        if getattr(game, "_scorched_colors", None) is None:
            game._scorched_colors = raster.colors[:len(mat)].copy()
        col = game._scorched_colors[idx]
        red = col & 255
        green = (col >> 8) & 255
        blue = (col >> 16) & 255
        soot = ((red * 38) >> 8) | (((green * 34) >> 8) << 8) | (((blue * 36) >> 8) << 16)
        ember = np.maximum(red, 220) | ((green // 3 + 48) << 8) | ((blue // 6) << 16)
        raster.colors[idx] = np.where(inner, soot, ember)
    return _apply(game, idx, slots, STATE_SCORCHED)


def apply_furnace_ruin_surface(game, indices) -> int:
    """Cold carbon after a paid core front; temporary embers are shader-only."""
    mat, idx = _targets(game, indices)
    raster = getattr(game, "rasterizer", None)
    if not len(idx) or raster is None:
        return 0
    layout = _layout(game)
    already_soot = ((mat[idx] & layout.base_mask) == MAT_FUGA_CHARRED) & (
        (mat[idx] & (STATE_SCORCHED << layout.state_shift)) != 0
    )
    idx = idx[~already_soot]
    if not len(idx):
        return 0
    if getattr(raster, "colors", None) is not None:
        if getattr(game, "_scorched_colors", None) is None:
            game._scorched_colors = raster.colors[:len(mat)].copy()
        col = game._scorched_colors[idx]
        red = col & 255
        green = (col >> 8) & 255
        blue = (col >> 16) & 255
        raster.colors[idx] = ((red * 92) >> 8) | (((green * 86) >> 8) << 8) | (((blue * 87) >> 8) << 16)
    return _apply(game, idx, MAT_FUGA_CHARRED, STATE_SCORCHED)


def apply_purple_afterglow_surface(game, rim_indices) -> int:
    _, idx = _targets(game, rim_indices)
    return _apply(game, idx, MAT_PURPLE_AFTERGLOW, STATE_CURSED_RESIDUE) if len(idx) else 0


def apply_collapse_fracture_surface(game, indices) -> int:
    mat, idx = _targets(game, indices)
    if not len(idx):
        return 0
    slots = mat[idx] & _layout(game).base_mask
    concrete = idx[(slots <= 7) | (slots == 91)]
    return _apply(game, concrete, MAT_CONCRETE_FRACTURE, 0)


def restore_battle_surfaces(game) -> int:
    """Send restored surfaces even when the affected voxels have not moved."""
    mat = getattr(game, "_vector_material", None)
    orig = getattr(game, "_orig_vector_material", None)
    if mat is None or orig is None or len(mat) != len(orig):
        return 0
    saved = getattr(game, "_scorched_colors", None)
    if saved is not None:
        shift = _layout(game).state_shift
        burned = np.flatnonzero(mat & (STATE_SCORCHED << shift))
        game.rasterizer.colors[burned] = saved[burned]
        game._battle_mat_dirty.update(burned.tolist())
        game._scorched_colors = None
    changed = np.flatnonzero(mat != orig)
    mat[changed] = orig[changed]
    game._battle_mat_dirty.update(changed.tolist())
    return len(changed)
