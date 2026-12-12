"""Standardized 8-tier 2x geometric voxel scale ladder (0.02 m -> 2.56 m).

Provides a unified scale hierarchy spanning from character-level micro-pixels
(T0: 2 cm) up to standard urban building blocks (T6: 1.28 m) and mega structural
slabs (T7: 2.56 m). Every step doubles edge length (1 parent = 2x2x2 = 8 children),
guaranteeing exact octree nesting and volume conservation.

Designed as an opt-in capability ("available everywhere, zero overhead when unused"):
existing scenes continue at their authored scales, while characters, props, glass
shatter, and dynamic fracture can subdivide down to any tier on demand.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

ENV_MAX_SCALE = 6.0
ACTOR_MAX_SCALE = 1.25


@dataclass(frozen=True)
class VoxelScaleTier:
    tier: int
    name: str
    size_m: float
    role: str


# Exact 2x geometric progression: 0.02 * (2 ** tier)
VOXEL_SCALE_TIERS: tuple[VoxelScaleTier, ...] = (
    VoxelScaleTier(0, "micro_pixel", 0.02, "Character micro-pixel (eyes, knuckles, hair, glass dust)"),
    VoxelScaleTier(1, "actor_fine",  0.04, "Character fine detail (face, fingers, collar, tile chips)"),
    VoxelScaleTier(2, "actor_std",   0.08, "Character standard limb/torso block & pebbles"),
    VoxelScaleTier(3, "prop_fine",   0.16, "Street micro-prop (bricks, railings, sign letters)"),
    VoxelScaleTier(4, "prop_std",    0.32, "Interior furniture & Shrine standard shatter shard"),
    VoxelScaleTier(5, "arch_fine",   0.64, "Architectural trim (window frames, AC units, steps)"),
    VoxelScaleTier(6, "arch_std",    1.28, "Standard building wall/floor/road block"),
    VoxelScaleTier(7, "mega_block",  2.56, "Mega structural slab (viaduct piers, skyscraper core)"),
)

TIER_SIZES_M: tuple[float, ...] = tuple(t.size_m for t in VOXEL_SCALE_TIERS)
MIN_TIER = 0
MAX_TIER = len(VOXEL_SCALE_TIERS) - 1


def tier_size(tier: int) -> float:
    """Return exact edge length in metres for a tier index `0..7`."""
    idx = max(MIN_TIER, min(MAX_TIER, int(tier)))
    return TIER_SIZES_M[idx]


def nearest_tier(size_m: float) -> int:
    """Snap any physical voxel size (in metres) to its closest 2x ladder tier."""
    s = float(size_m)
    if not s > TIER_SIZES_M[0]:
        return MIN_TIER
    if s >= TIER_SIZES_M[-1]:
        return MAX_TIER
    # Use the same geometric midpoints and upward ties as the JS picker.
    return math.floor(math.log2(s / TIER_SIZES_M[0]) + 0.5)


def quantize_to_tier(size_m: float) -> float:
    """Return the exact ladder edge length (metres) nearest to `size_m`."""
    return tier_size(nearest_tier(size_m))


def _encode_scale(size_m: float, maximum: float) -> int:
    # Scale byte zero is reserved for inactive voxels.
    size = min(maximum, max(0.0, float(size_m)))
    return max(1, round(size / maximum * 255.0))


def encode_actor_scale_byte(size_m: float) -> int:
    return _encode_scale(size_m, ACTOR_MAX_SCALE)


def encode_env_scale_byte(size_m: float) -> int:
    return _encode_scale(size_m, ENV_MAX_SCALE)


def subdivide_voxel_to_tier(
    center: tuple[float, float, float],
    parent_size_m: float,
    target_tier: int,
    *,
    max_children: int = 512,
) -> tuple[np.ndarray, float]:
    """Subdivide a parent cube into an exact grid of child centers at `target_tier`.

    Only complete octree levels are emitted. A non-tier parent retains its
    authored volume and stops before its children would be smaller than the
    target. The budget must accommodate at least the unsplit parent.
    """
    origin = np.asarray(center, dtype=np.float32)
    p_size = float(parent_size_m)
    budget = int(max_children)
    if origin.shape != (3,) or not np.isfinite(origin).all():
        raise ValueError("center must contain three finite coordinates")
    if not math.isfinite(p_size) or p_size <= 0 or budget < 1:
        raise ValueError("parent size and child budget must be positive")
    target = tier_size(target_tier)
    divisions = 1
    while (divisions * 2) ** 3 <= budget and target * (divisions * 2) <= p_size:
        divisions *= 2
    if divisions == 1:
        return origin.reshape(1, 3).copy(), p_size

    actual_child = p_size / divisions
    offsets = (np.arange(divisions, dtype=np.float32) - (divisions - 1) * 0.5) * actual_child
    grid = np.empty((divisions, divisions, divisions, 3), dtype=np.float32)
    grid[..., 0] = offsets[:, None, None] + origin[0]
    grid[..., 1] = offsets[None, :, None] + origin[1]
    grid[..., 2] = offsets + origin[2]
    return grid.reshape(-1, 3), actual_child
