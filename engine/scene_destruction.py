"""Universal, scene-agnostic 3D environment destruction & structural collapse engine.

Works automatically on ANY authored or imported 3D scene without scene-specific rules:
1. Universal Rigid-Block Fracture: clusters impacted structure voxels into cohesive 3D
   rigid blocks with centroid kinematics, Rodrigues 3D tumbling, ground bounce, friction,
   and permanent rubble settling.
2. Universal Structural Support & Building Collapse Physics: whenever lower voxels are
   cut or blasted away, runs a fast 3D coarse-cell support BFS above the damage zone.
   Any upper structure detached from ground anchors (or with >65% base support lost)
   automatically detaches, tips with physical toppling torque toward the damaged side,
   falls under gravity, and shatters into secondary rubble on high-speed ground impact!
3. Universal 3D Terrain Deformation: never deletes walkable ground (zero void fall-through);
   sculpts parabolic impact craters + raised rims (blast/erase), V-shaped slash trenches
   (shred), and gravitational upheaval domes (uproot) via rasterizer offsets.
4. Wave-Sliced Shockwave Demolition: expands large-radius destruction across multiple
   frames (epicenter -> rim) to keep frame times flat even in 100,000+ voxel urban maps.
5. 100% Reversible: every crater, collapsed building, rubble block, and erased voxel is
   tracked so Time Rewind, Restore Heal, and World Reset reconstruct the scene cleanly.
"""

from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass

import numpy as np

import sound_fx


FLUID_PARTS = frozenset({"water", "river"})
TERRAIN_PARTS = frozenset({"ground", "road", "path", "arena-floor"})
PROTECTED_PARTS = FLUID_PARTS | TERRAIN_PARTS

# Universal material durability & fracture profiles (classified from glyph.part prefixes/tokens)
# Standardized Vector Block Rule (calibrated against Shibuya/Shinjuku 3.36-3.57m facade spacing):
# - Street-level low props (y <= 1.8m): keep 2.2m cell size to preserve fine street furniture
# - Elevated building structures (y > 1.8m): cell_size = BUILDING_VOXEL_BASE_SPACING * spacing_mult
#   * glass/neon: 1.15-1.20x (~4.0-4.2m, crisp shards)
#   * wood/concrete: 1.60-1.75x (~5.6-6.1m, sweet-spot 2.5-3.3 voxels/block wall slabs)
#   * steel: 2.15x (~7.5m, heavy structural chunks)
# - Structural gravity BFS support grid: BUILDING_SUPPORT_CELL_SIZE = 3.68m (~1.05x spacing)
BUILDING_VOXEL_BASE_SPACING = 3.50
BUILDING_SUPPORT_CELL_SIZE = 3.68
LOW_PROP_HEIGHT_THRESHOLD = 1.80

# Combat-power calibration. A city block is benchmarked as a 100 m cube;
# the radius covers its full 100 x 100 footprint, including all four corners.
CITY_BLOCK_SIDE_M = 100.0
CITY_BLOCK_CENTER_TO_CORNER_M = CITY_BLOCK_SIDE_M * (2.0 ** 0.5) * 0.5

MATERIAL_PROFILES = {
    "glass":    {"min_strength": 0.20, "radius_scale": 1.38, "block_size": 4.02, "spacing_mult": 1.15},
    "neon":     {"min_strength": 0.35, "radius_scale": 1.18, "block_size": 4.20, "spacing_mult": 1.20},
    "wood":     {"min_strength": 0.45, "radius_scale": 1.05, "block_size": 5.60, "spacing_mult": 1.60},
    "concrete": {"min_strength": 0.65, "radius_scale": 1.00, "block_size": 6.12, "spacing_mult": 1.75},
    "steel":    {"min_strength": 1.25, "radius_scale": 0.85, "block_size": 7.52, "spacing_mult": 2.15},
}


def classify_material(part: str) -> str:
    low = str(part or "").lower()
    if "glass" in low or "window" in low:
        return "glass"
    if "neon" in low or "sign" in low or "lamp" in low:
        return "neon"
    if "steel" in low or "girder" in low or "rail" in low or "iron" in low:
        return "steel"
    if "wood" in low or "tree" in low or "roof" in low or "fence" in low:
        return "wood"
    return "concrete"

# Performance budgets (calibrated for 60 FPS even on 100,000+ voxel urban maps)
MAX_ACTIVE_CHUNKS = 18
MAX_ACTIVE_BLOCKS = 112
MAX_INDICES_PER_CAST = 720
MAX_COLLAPSE_INDICES = 1400
MAX_BOND_CELLS_PER_BLOCK = 64
MAX_TERRAIN_DEFORM_PER_CAST = 900
MAX_CELL_SCAN_SPAN = 4
RIGID_BLOCK_CELL_SIZE = 2.2
SUPPORT_CELL_SIZE = 2.2
GROUND_ANCHOR_TOLERANCE = 1.35
STANDARD_TARGET_CONTACT_TOLERANCE = 0.02
STANDARD_TARGET_CONTACT_EPSILON = 1e-4
GRAVITY = 22.0
GROUND_RESTITUTION = 0.28
GROUND_FRICTION = 0.62
SECONDARY_SHATTER_SPEED = 7.5
SECONDARY_SHATTER_MIN_VOXELS = 85


@dataclass
class RigidBlock:
    """A cohesive cluster of voxels moving and tumbling as one rigid 3D body."""

    indices: np.ndarray          # (M,) intp global glyph indices
    base_positions: np.ndarray   # (M, 3) float32 authored world positions
    local_pts: np.ndarray        # (M, 3) float32 offsets from block centroid (rotated in-place)
    centroid: np.ndarray         # (3,) float32 current world centroid
    velocity: np.ndarray         # (3,) float32 linear velocity
    omega: np.ndarray            # (3,) float32 angular velocity (rad/s)
    radius_y: float              # half-height below centroid for ground contact
    settled: bool = False
    can_shatter: bool = False    # True for large collapsing building super-blocks
    fracture_stage: int = 0      # Increments when re-hit; >=2 or tiny fragment -> pulverizes to dust
    support: tuple[float, float, float, float, float] | None = None


@dataclass
class DebrisChunk:
    """Collection of rigid blocks spawned by a single destruction or collapse event."""

    indices: np.ndarray
    blocks: list[RigidBlock]
    remaining: float
    mode: str
    anchor: tuple[float, float, float]


@dataclass
class DestructionWave:
    """Multi-frame expanding shockwave that demolishes concentric rings without frame spikes."""

    mode: str
    center: tuple[float, float, float]
    current_radius: float
    max_radius: float
    speed: float
    strength: float
    ring_width: float = 3.8
    slash_normal: tuple[float, float, float] | None = None


def _ensure_state(game):
    for attr, factory in (
        ("debris_chunks", list),
        ("destruction_waves", list),
        ("pending_collapse_tasks", list),
        ("erased_env_indexes", set),
        ("displaced_env_indexes", set),
        ("_settled_debris", dict),
    ):
        if not hasattr(game, attr):
            setattr(game, attr, factory())

    if game.rasterizer is None:
        return
    n_pos = len(game.rasterizer.positions)
    if getattr(game, "_destruction_claimed", None) is None:
        game._destruction_claimed = np.zeros(n_pos, dtype=np.bool_)
    elif len(game._destruction_claimed) < n_pos:
        game._destruction_claimed = np.pad(
            game._destruction_claimed, (0, n_pos - len(game._destruction_claimed))
        )

    if getattr(game, "_destructible_env_mask", None) is None or getattr(game, "_terrain_env_mask", None) is None:
        glyphs = game.world.entity.glyphs
        base_n = len(glyphs)
        struct_mask = np.ones(base_n, dtype=np.bool_)
        terrain_mask = np.zeros(base_n, dtype=np.bool_)
        for index, glyph in enumerate(glyphs):
            part = glyph.part
            if part in FLUID_PARTS:
                struct_mask[index] = False
            elif part in TERRAIN_PARTS:
                struct_mask[index] = False
                terrain_mask[index] = True
        for actor in game.roster.base_actors.values():
            indexes = np.asarray(actor.glyph_indexes, dtype=np.intp)
            indexes = indexes[indexes < base_n]
            if len(indexes):
                struct_mask[indexes] = False
                terrain_mask[indexes] = False
        mat_min_strength = np.full(base_n, 0.65, dtype=np.float32)
        mat_radius_scale = np.ones(base_n, dtype=np.float32)
        for index, glyph in enumerate(glyphs):
            if struct_mask[index]:
                prof = MATERIAL_PROFILES[classify_material(glyph.part)]
                mat_min_strength[index] = prof["min_strength"]
                mat_radius_scale[index] = prof["radius_scale"]
        game._destructible_env_mask = struct_mask
        game._terrain_env_mask = terrain_mask
        game._material_min_strength = mat_min_strength
        game._material_radius_scale = mat_radius_scale


def _ground_height_fn(game):
    fn = getattr(game, "ground_height", None)
    if callable(fn):
        return fn
    world = getattr(game, "world", None)
    if world is not None and callable(getattr(world, "ground_height", None)):
        return world.ground_height
    try:
        import world_game

        if callable(getattr(world_game, "ground_height", None)):
            return world_game.ground_height
    except Exception:
        pass
    return lambda _x, _z: 0.0


def shred_curve(game, curve, half_width, *, strength=1.0, shape_hits=None):
    """Route a spatial curve through the existing planar cut authority."""
    _ensure_state(game)
    slash = getattr(game, "slash_system", None)
    if game.rasterizer is None or slash is None:
        return np.empty(0, dtype=np.intp)
    if shape_hits is None:
        # Direct engine-slash callers still get the pre-planar semantics:
        # report every structure vector crossed by the swept capsule.
        candidate_ids = set()
        for start, end, length in curve.sample_segments():
            steps = max(1, int(math.ceil(length / slash.environment_cell_size)))
            for step in range(steps + 1):
                ratio = step / steps
                point = tuple(
                    start[index] + (end[index] - start[index]) * ratio
                    for index in range(3)
                )
                cx, cy, cz = slash._environment_cell(point)
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        for dz in (-1, 0, 1):
                            candidate_ids.update(
                                slash.environment_cells.get(
                                    (cx + dx, cy + dy, cz + dz), (),
                                )
                            )
        if not candidate_ids:
            return np.empty(0, dtype=np.intp)
        indexes = np.asarray(sorted(candidate_ids), dtype=np.intp)
        points = game.rasterizer.positions[indexes] + game.rasterizer.offsets[indexes]
        hit_mask = np.zeros(len(indexes), dtype=np.bool_)
        radius_sq = float(half_width) * float(half_width)
        for start, end, _length in curve.sample_segments():
            start_v = np.asarray(start, dtype=np.float64)
            direction = np.asarray(end, dtype=np.float64) - start_v
            length_sq = float(direction @ direction)
            if length_sq <= 1e-12:
                hit_mask |= np.sum((points - start_v) ** 2, axis=1) <= radius_sq
                continue
            ratio = np.clip(((points - start_v) @ direction) / length_sq, 0.0, 1.0)
            closest = start_v + ratio[:, None] * direction
            hit_mask |= np.sum((points - closest) ** 2, axis=1) <= radius_sq
        bonded = getattr(game, "_bonded_mask", None)
        if bonded is None:
            bonded = np.zeros_like(game._destructible_env_mask)
        hits = indexes[
            hit_mask
            & game.rasterizer.active[indexes]
            & (game._destructible_env_mask | bonded)[indexes]
            & ~game._destruction_claimed[indexes]
            & ~slash.claimed[indexes]
            & (game._material_min_strength[indexes] <= strength)
        ][:MAX_INDICES_PER_CAST]
        if not len(hits):
            return np.empty(0, dtype=np.intp)
        game._destruction_claimed[hits] = True
        slash.claimed[hits] = True
        points = game.rasterizer.positions[hits] + game.rasterizer.offsets[hits]
        center = points.mean(axis=0)
        start, end = curve.points[0], curve.points[-1]
        dx, dz = end[0] - start[0], end[2] - start[2]
        span = max(1e-5, math.hypot(dx, dz))
        normal = (-dz / span, 0.28, dx / span)
        blocks = _cluster_into_rigid_blocks(game, hits, "shred", center, strength, normal)
        _push(game, DebrisChunk(hits, blocks, 2.2, "shred", tuple(map(float, center))))
        _trigger_structural_collapse(
            game, center, half_width, strength=strength, structure_hits=hits,
        )
        return hits
    if len(shape_hits) == 0:
        return np.empty(0, dtype=np.intp)
    before = slash.claimed.copy()
    slash.emit_curve(curve, half_width, shape_hits=shape_hits)
    cut_ids = np.flatnonzero(slash.claimed & ~before)
    if not len(cut_ids) and shape_hits is not None and len(shape_hits):
        import world_game

        groups = {}
        for raw_index in shape_hits:
            index = int(raw_index)
            if index < 0 or index >= len(game.world.entity.glyphs):
                continue
            part = game.world.entity.glyphs[index].part
            groups.setdefault(world_game._cut_group(part), []).append(index)
        for group in groups.values():
            indexes = np.sort(np.asarray(group, dtype=np.intp))
            indexes = indexes[game.rasterizer.active[indexes] & ~slash.claimed[indexes]]
            if len(indexes) >= 3:
                slash._create_cut(int(indexes[0]), indexes.tolist(), (1.0, 0.0, 0.0))
        cut_ids = np.flatnonzero(slash.claimed & ~before)
    if len(cut_ids):
        game._destruction_claimed[cut_ids] = True
        game.displaced_env_indexes.update(int(index) for index in cut_ids)
    return cut_ids


def _query_cells(game, center, radius, *, extra_up: float = 0.0):
    if not getattr(game, "slash_system", None) or not game.slash_system.environment_cells:
        return np.empty(0, dtype=np.intp)
    cell_size = game.slash_system.environment_cell_size
    cell = game.slash_system._environment_cell(center)
    span_xz = min(MAX_CELL_SCAN_SPAN, max(1, int(math.ceil(radius / cell_size))))
    span_up = min(MAX_CELL_SCAN_SPAN + 4, max(span_xz, int(math.ceil((radius + extra_up) / cell_size))))
    candidates = []
    cells = game.slash_system.environment_cells
    cx, cy, cz = cell
    for dx in range(-span_xz, span_xz + 1):
        for dy in range(-span_xz, span_up + 1):
            for dz in range(-span_xz, span_xz + 1):
                bucket = cells.get((cx + dx, cy + dy, cz + dz))
                if bucket:
                    candidates.extend(bucket)
    if not candidates:
        return np.empty(0, dtype=np.intp)
    return np.unique(np.asarray(candidates, dtype=np.intp))


def _query(
    game,
    center,
    radius,
    *,
    inner_radius: float = 0.0,
    max_count: int = MAX_INDICES_PER_CAST,
    mode: str = "blast",
    strength: float = 1.0,
):
    _ensure_state(game)
    # Query slightly wider to catch fragile glass curtain walls shattered by outer shockwave
    indexes = _query_cells(game, center, float(radius) * 1.38)
    if not len(indexes):
        return indexes
    mask = game._destructible_env_mask
    limit = min(len(mask), len(game.rasterizer.positions))
    indexes = indexes[indexes < limit]
    indexes = indexes[
        mask[indexes]
        & game.rasterizer.active[indexes]
        & ~game._destruction_claimed[indexes]
    ]
    if not len(indexes):
        return indexes
    positions = game.rasterizer.positions[indexes] + game.rasterizer.offsets[indexes]
    distances = np.linalg.norm(positions - np.asarray(center, dtype=np.float32), axis=1)
    r_scale = getattr(game, "_material_radius_scale", None)
    min_str = getattr(game, "_material_min_strength", None)
    eff_r = float(radius) * (r_scale[indexes] if r_scale is not None else 1.0)
    keep = distances <= eff_r
    if min_str is not None and mode not in ("erase",):
        # High-durability materials (e.g. steel girders) resist weak impacts unless strength >= min_strength
        eff_str = float(strength) * (1.25 if mode == "shred" else 1.0)
        keep &= eff_str >= min_str[indexes]
    if inner_radius > 0.0:
        keep &= distances >= float(inner_radius)
    indexes = indexes[keep]
    if len(indexes) > max_count:
        order = np.argsort(distances[keep])[:max_count]
        indexes = indexes[order]
    return indexes


def _deform_terrain(
    game,
    mode: str,
    center,
    radius: float,
    *,
    strength: float = 1.0,
    slash_normal: tuple[float, float, float] | None = None,
) -> int:
    """Universal 3D terrain sculpting (craters, slash trenches, gravity upheaval) without deleting ground."""
    _ensure_state(game)
    if game.rasterizer is None:
        return 0
    terrain_mask = game._terrain_env_mask
    if terrain_mask is None or not np.any(terrain_mask):
        return 0
    r = max(1.5, float(radius))
    c = np.asarray(center, dtype=np.float32)
    cand = _query_cells(game, center, r * 1.15)
    limit = min(len(terrain_mask), len(game.rasterizer.positions))
    cand = cand[cand < limit]
    t_idx = cand[terrain_mask[cand] & game.rasterizer.active[cand]] if len(cand) else np.empty(0, dtype=np.intp)
    if not len(t_idx):
        all_t = np.flatnonzero(terrain_mask[:limit] & game.rasterizer.active[:limit])
        if not len(all_t):
            return 0
        pos_all = game.rasterizer.positions[all_t]
        dx = pos_all[:, 0] - c[0]
        dz = pos_all[:, 2] - c[2]
        dist_xz = np.sqrt(dx * dx + dz * dz)
        t_idx = all_t[dist_xz <= r * 1.15]
        if not len(t_idx):
            return 0

    if len(t_idx) > MAX_TERRAIN_DEFORM_PER_CAST:
        step = max(1, len(t_idx) // MAX_TERRAIN_DEFORM_PER_CAST)
        t_idx = t_idx[::step][:MAX_TERRAIN_DEFORM_PER_CAST]

    pos = game.rasterizer.positions[t_idx]
    dx = pos[:, 0] - c[0]
    dz = pos[:, 2] - c[2]
    dist_xz = np.sqrt(dx * dx + dz * dz)
    u = dist_xz / r

    dy = np.zeros(len(t_idx), dtype=np.float32)
    if mode in ("blast", "erase"):
        depth = min(3.4, 1.35 * strength * (1.25 if mode == "erase" else 1.0))
        rim_h = min(1.3, 0.45 * strength)
        inside = u < 0.78
        rim = (u >= 0.78) & (u <= 1.15)
        if np.any(inside):
            t_in = u[inside] / 0.78
            dy[inside] = -depth * (1.0 - t_in * t_in)
        if np.any(rim):
            t_rim = (u[rim] - 0.78) / 0.37
            dy[rim] = rim_h * np.sin(t_rim * math.pi)
    elif mode == "shred":
        n = np.asarray(slash_normal or (0.65, 0.0, 0.76), dtype=np.float32)
        n_xz = math.hypot(float(n[0]), float(n[2])) or 1.0
        nx, nz = float(n[0]) / n_xz, float(n[2]) / n_xz
        perp = np.abs(dx * nx + dz * nz)
        along = np.abs(-dx * nz + dz * nx)
        in_len = along <= r * 1.1
        trench_w = max(1.1, r * 0.22)
        in_trench = in_len & (perp <= trench_w)
        in_lip = in_len & (perp > trench_w) & (perp <= trench_w * 2.1)
        if np.any(in_trench):
            dy[in_trench] = -min(2.6, 1.2 * strength) * (1.0 - perp[in_trench] / trench_w)
        if np.any(in_lip):
            t_lip = (perp[in_lip] - trench_w) / trench_w
            dy[in_lip] = min(0.95, 0.42 * strength) * np.sin(t_lip * math.pi)
    elif mode == "uproot":
        inside = u <= 1.0
        if np.any(inside):
            dy[inside] = min(2.2, 0.95 * strength) * (1.0 - u[inside] * u[inside])

    changed = np.abs(dy) > 1e-3
    if not np.any(changed):
        return 0
    hit_t = t_idx[changed]
    new_y = np.clip(game.rasterizer.offsets[hit_t, 1] + dy[changed], -4.2, 2.4)
    game.rasterizer.offsets[hit_t, 1] = new_y
    game.displaced_env_indexes.update(int(i) for i in hit_t)
    collision = getattr(game, "collision", None)
    if collision is not None and mode in ("blast", "erase") and hasattr(collision, "add_terrain_crater"):
        depth = min(3.4, 1.35 * strength * (1.25 if mode == "erase" else 1.0))
        rim_h = min(1.3, 0.45 * strength)
        collision.add_terrain_crater(float(c[0]), float(c[2]), r, depth, rim_h)
    return int(len(hit_t))


def resolve_vector_block_cell_size(
    game,
    indices: np.ndarray,
    cur_pos: np.ndarray | None = None,
) -> float:
    """Standardized vector block cell size: 2.2m for low props, spacing-scaled (4.0-7.5m) for buildings."""
    if not len(indices):
        return RIGID_BLOCK_CELL_SIZE
    if cur_pos is None:
        cur_pos = game.rasterizer.positions[indices] + game.rasterizer.offsets[indices]
    median_y = float(np.median(cur_pos[:, 1]))
    if median_y <= LOW_PROP_HEIGHT_THRESHOLD:
        return RIGID_BLOCK_CELL_SIZE

    glyphs = getattr(getattr(getattr(game, "world", None), "entity", None), "glyphs", None)
    if not glyphs:
        return round(BUILDING_VOXEL_BASE_SPACING * MATERIAL_PROFILES["concrete"]["spacing_mult"], 2)

    counts: dict[str, int] = {}
    sample = indices if len(indices) <= 48 else indices[:: max(1, len(indices) // 48)]
    g_len = len(glyphs)
    for idx in sample:
        ii = int(idx)
        if 0 <= ii < g_len:
            mat = classify_material(getattr(glyphs[ii], "part", ""))
            counts[mat] = counts.get(mat, 0) + 1
    dom_mat = max(counts, key=counts.get) if counts else "concrete"
    mult = float(MATERIAL_PROFILES.get(dom_mat, MATERIAL_PROFILES["concrete"])["spacing_mult"])
    return round(BUILDING_VOXEL_BASE_SPACING * mult, 2)


def _lattice_pitch(points: np.ndarray) -> float:
    """Return the largest axis pitch for an authored rectangular lattice."""
    pitches = []
    for axis in range(3):
        unique = np.unique(np.round(points[:, axis], 4))
        if len(unique) > 1:
            pitches.append(float(np.diff(unique).max()))
    return max(pitches, default=0.0)


def _standard_target_parts(game, indices: np.ndarray) -> set[str]:
    glyphs = getattr(getattr(getattr(game, "world", None), "entity", None), "glyphs", None)
    if not glyphs or not len(indices):
        return set()
    sample = indices if len(indices) <= 512 else indices[::max(1, len(indices) // 512)]
    return {
        str(glyphs[int(index)].part)
        for index in sample
        if 0 <= int(index) < len(glyphs)
        and str(glyphs[int(index)].part).endswith("-target")
    }


def _cluster_into_rigid_blocks(
    game,
    indices: np.ndarray,
    mode: str,
    center: np.ndarray,
    strength: float,
    slash_normal: tuple[float, float, float] | None = None,
    *,
    cell_size: float | None = None,
) -> list[RigidBlock]:
    """Partition scattered structure voxels into cohesive 3D rigid blocks with realistic kinematics."""
    if not len(indices):
        return []
    base_pos = game.rasterizer.positions[indices].astype(np.float32)
    cur_pos = base_pos + game.rasterizer.offsets[indices].astype(np.float32)

    target_parts = _standard_target_parts(game, indices)
    eff_cell_size = float(cell_size) if cell_size is not None else resolve_vector_block_cell_size(game, indices, cur_pos)
    if target_parts:
        # Target cells are authored on a coarse material lattice. Quantizing
        # with their own pitch keeps touching cells in one bond graph instead
        # of depending on the unrelated 3.68m facade spacing.
        eff_cell_size = max(eff_cell_size, _lattice_pitch(cur_pos))
    cell_coords = np.floor(cur_pos / eff_cell_size).astype(np.int32)
    buckets: dict[tuple[int, int, int], list[int]] = {}
    for local_i in range(len(indices)):
        key = (int(cell_coords[local_i, 0]), int(cell_coords[local_i, 1]), int(cell_coords[local_i, 2]))
        buckets.setdefault(key, []).append(local_i)

    s_norm = np.asarray(slash_normal or (0.6, 0.7, 0.38), dtype=np.float32)
    s_norm /= max(1e-5, float(np.linalg.norm(s_norm)))

    if target_parts:
        # A dense impact region is one face-connected component. Bound every
        # moving body to 64 lattice cells: enough to retain visible adhesion,
        # while preventing one thousands-cell rigid body and avoiding 1-cell
        # body storms.
        block_groups: list[list[int]] = []
        unseen = set(buckets)
        offsets = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
        while unseen:
            start = unseen.pop()
            queue = deque([start])
            cells = []
            while queue:
                key = queue.popleft()
                cells.append(key)
                for dx, dy, dz in offsets:
                    neighbor = (key[0] + dx, key[1] + dy, key[2] + dz)
                    if neighbor in unseen:
                        unseen.remove(neighbor)
                        queue.append(neighbor)
            for offset in range(0, len(cells), MAX_BOND_CELLS_PER_BLOCK):
                members = [
                    local_i
                    for key in cells[offset:offset + MAX_BOND_CELLS_PER_BLOCK]
                    for local_i in buckets[key]
                ]
                for member_offset in range(0, len(members), MAX_BOND_CELLS_PER_BLOCK):
                    block_groups.append(members[member_offset:member_offset + MAX_BOND_CELLS_PER_BLOCK])
    else:
        block_groups = list(buckets.values())

    blocks: list[RigidBlock] = []
    for b_idx, local_list in enumerate(block_groups):
        loc = np.asarray(local_list, dtype=np.intp)
        b_indices = indices[loc]
        b_base = base_pos[loc]
        b_cur = cur_pos[loc]
        centroid = b_cur.mean(axis=0).astype(np.float32)
        local_pts = (b_cur - centroid[None, :]).astype(np.float32)
        radius_y = float(max(0.35, -float(local_pts[:, 1].min()))) if len(local_pts) else 0.4

        delta = centroid - center
        dist = max(0.35, float(np.linalg.norm(delta)))
        r_hat = delta / dist
        h1 = math.sin(b_idx * 12.9898 + float(centroid[0]) * 78.233) * 43758.5453
        h2 = math.sin(b_idx * 39.3468 + float(centroid[2]) * 11.135) * 24634.6345
        jitter = np.array(
            [(h1 - math.floor(h1)) - 0.5, (h2 - math.floor(h2)) * 0.5, ((h1 + h2) - math.floor(h1 + h2)) - 0.5],
            dtype=np.float32,
        )

        if mode == "blast":
            vel = r_hat * (12.5 * strength) + jitter * 3.5
            vel[1] += 7.5 * strength
            omega = np.cross(np.array([0.0, 1.0, 0.0], np.float32), r_hat) * (4.2 * strength) + jitter * 2.8
        elif mode == "uproot":
            tangent = np.array([-r_hat[2], 0.0, r_hat[0]], dtype=np.float32)
            vel = (-r_hat * 3.2 + tangent * 9.0) * strength
            vel[1] += 6.2 * strength
            omega = (tangent * 2.5 + np.array([0.8, 3.2, -0.6], np.float32)) * strength
        elif mode == "shred":
            side = 1.0 if float(delta @ s_norm) >= 0.0 else -1.0
            vel = side * s_norm * (6.2 * strength) + jitter * 2.0
            vel[1] += 1.4 * strength
            omega = s_norm * (side * 3.6 * strength) + jitter * 2.2
        elif mode == "collapse_shatter":
            # Secondary shatter when a falling building slams into the ground
            vel = r_hat * (7.5 * strength) + jitter * 4.5
            vel[1] = abs(float(vel[1])) * 0.45 + 3.2 * strength
            omega = jitter * 5.2
        else:
            vel = r_hat * (9.5 * strength)
            vel[1] += 4.8 * strength
            omega = jitter * 4.0

        blocks.append(
            RigidBlock(
                indices=b_indices,
                base_positions=b_base,
                local_pts=local_pts,
                centroid=centroid,
                velocity=vel.astype(np.float32),
                omega=omega.astype(np.float32),
                radius_y=radius_y,
            )
        )
    return blocks


def _make_collapse_block(
    game,
    cand: np.ndarray,
    local_indices: np.ndarray,
    damage_center: np.ndarray,
    strength: float,
) -> RigidBlock:
    b_idx = cand[local_indices]
    b_base = game.rasterizer.positions[b_idx].astype(np.float32)
    b_cur = b_base + game.rasterizer.offsets[b_idx].astype(np.float32)
    centroid = b_cur.mean(axis=0).astype(np.float32)
    local_pts = (b_cur - centroid[None, :]).astype(np.float32)
    radius_y = float(max(0.45, -float(local_pts[:, 1].min())))

    to_damage = damage_center - centroid
    horiz_dir = np.array([to_damage[0], 0.0, to_damage[2]], dtype=np.float32)
    h_len = float(np.linalg.norm(horiz_dir))
    tip_dir = horiz_dir / h_len if h_len > 1e-3 else np.array([1.0, 0.0, 0.0], dtype=np.float32)
    tip_axis = np.cross(np.array([0.0, 1.0, 0.0], np.float32), tip_dir)
    omega = tip_axis * (0.68 + 0.28 * min(2.0, strength))
    vel = tip_dir * (1.8 * min(2.0, strength)) + np.array([0.0, -0.8, 0.0], np.float32)
    return RigidBlock(
        indices=b_idx,
        base_positions=b_base,
        local_pts=local_pts,
        centroid=centroid,
        velocity=vel.astype(np.float32),
        omega=omega.astype(np.float32),
        radius_y=radius_y,
        can_shatter=(len(b_idx) >= SECONDARY_SHATTER_MIN_VOXELS),
    )


def _trigger_structural_collapse(
    game, damage_center: np.ndarray, damage_radius: float, strength: float = 1.0,
    *, structure_hits=None, building=None,
) -> int:
    """Detach truly unsupported structure, including a tall building's actual roof."""
    _ensure_state(game)
    if game.rasterizer is None or float(strength) < MATERIAL_PROFILES["concrete"]["min_strength"]:
        return 0
    structures = getattr(getattr(game, "collision", None), "vector_buildings", None)
    if structures is not None and building is None and structure_hits is not None:
        # Use explicit compiled ownership, not a cylinder shared with nearby
        # towers. A scar on a low facade can affect the actual top 80 m up.
        bodies = list(structures.affected_buildings(structure_hits))
        if not bodies:
            return 0
        # Solve the primary affected building immediately; time-slice extra buildings across frames
        first_collapsed = _trigger_structural_collapse(
            game, damage_center, damage_radius, strength, building=bodies[0],
        )
        if len(bodies) > 1:
            queued_ids = {id(task[0]) for task in game.pending_collapse_tasks}
            c_copy = np.asarray(damage_center, dtype=np.float32).copy()
            for extra_body in bodies[1:]:
                if id(extra_body) not in queued_ids:
                    game.pending_collapse_tasks.append((extra_body, c_copy, float(damage_radius), float(strength)))
                    queued_ids.add(id(extra_body))
        return first_collapsed

    scan_r = max(4.5, float(damage_radius) * 1.45)
    cand = (_query_cells(game, damage_center, scan_r, extra_up=26.0)
            if building is None else building)
    if not len(cand):
        return 0
    mask = game._destructible_env_mask
    limit = min(len(mask), len(game.rasterizer.positions))
    cand = cand[cand < limit]
    cand = cand[mask[cand] & game.rasterizer.active[cand] & ~game._destruction_claimed[cand]]
    if not len(cand):
        return 0

    offsets = game.rasterizer.offsets[cand]
    pos = game.rasterizer.positions[cand] + offsets
    if building is None:
        in_col = np.hypot(pos[:, 0] - damage_center[0], pos[:, 2] - damage_center[2]) <= scan_r
    else:
        in_col = ~(np.abs(offsets) > 0.35).any(axis=1)
    cand, pos = cand[in_col], pos[in_col]
    if len(cand) < 6:
        return 0

    ground_fn = _ground_height_fn(game)
    # Quantize remaining intact voxels into 3D coarse support cells. Standard
    # targets use their authored lattice pitch; ordinary city facades retain
    # the calibrated 3.68m support grid.
    target_parts = _standard_target_parts(game, cand)
    cell_size = (
        max(BUILDING_SUPPORT_CELL_SIZE, _lattice_pitch(pos))
        if target_parts
        else (SUPPORT_CELL_SIZE if building is None else BUILDING_SUPPORT_CELL_SIZE)
    )
    cells_xyz = np.floor(pos / cell_size).astype(np.int32)
    cell_members: dict[tuple[int, int, int], list[int]] = {}
    cell_min_y: dict[tuple[int, int, int], float] = {}
    cell_center_xz: dict[tuple[int, int, int], tuple[float, float]] = {}

    for i in range(len(cand)):
        key = (int(cells_xyz[i, 0]), int(cells_xyz[i, 1]), int(cells_xyz[i, 2]))
        cell_members.setdefault(key, []).append(i)
        py = float(pos[i, 1])
        if key not in cell_min_y or py < cell_min_y[key]:
            cell_min_y[key] = py
            cell_center_xz[key] = (float(pos[i, 0]), float(pos[i, 2]))

    # Training targets store cell centers, not contact surfaces. Use the
    # original body's vertical pitch: a missing bottom layer must not turn
    # the lowest surviving sample into a new anchor.
    target_half_y = 0.0
    if target_parts and building is not None:
        base_y = np.unique(np.round(game.rasterizer.positions[building, 1], 4))
        if len(base_y) > 1:
            target_half_y = 0.5 * float(np.diff(base_y).min())
        elif len(base_y) == 1:
            # Blueprint target cells are authored from y=0.
            target_half_y = max(0.0, float(base_y[0]))

    # Identify grounded load-bearing anchor cells (touching ground or boundary of scan column)
    anchor_tolerance = (
        STANDARD_TARGET_CONTACT_TOLERANCE + STANDARD_TARGET_CONTACT_EPSILON
        if target_parts and building is not None else GROUND_ANCHOR_TOLERANCE
    )
    grounded: set[tuple[int, int, int]] = set()
    for key, min_y in cell_min_y.items():
        cx, cz = cell_center_xz[key]
        gy = float(ground_fn(cx, cz))
        if min_y - target_half_y <= gy + anchor_tolerance:
            grounded.add(key)
        elif building is None and math.hypot(cx - float(damage_center[0]), cz - float(damage_center[2])) >= scan_r * 0.88:
            # Connected to intact structure outside our local scan cylinder
            grounded.add(key)

    # 6-connected BFS from grounded anchors to find all structurally supported cells
    supported = set(grounded)
    queue = deque(grounded)
    neighbors = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
    if building is not None and not target_parts:
        neighbors = tuple((dx, dy, dz) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                          for dz in (-1, 0, 1) if dx or dy or dz)
    while queue:
        kx, ky, kz = queue.popleft()
        for dx, dy, dz in neighbors:
            nb = (kx + dx, ky + dy, kz + dz)
            if nb in cell_members and nb not in supported:
                supported.add(nb)
                queue.append(nb)

    # All unsupported cells detach into connected collapsing super-blocks!
    unsupported = [k for k in cell_members if k not in supported]
    if not unsupported:
        return 0

    unsup_set = set(unsupported)
    visited: set[tuple[int, int, int]] = set()
    collapsed_blocks: list[RigidBlock] = []
    all_collapsed_idx: list[np.ndarray] = []
    total_count = 0

    for start_cell in unsupported:
        if start_cell in visited or total_count >= MAX_COLLAPSE_INDICES:
            continue
        comp_locals: list[int] = []
        q = deque([start_cell])
        visited.add(start_cell)
        while q:
            cur = q.popleft()
            comp_locals.extend(cell_members[cur])
            kx, ky, kz = cur
            for dx, dy, dz in neighbors:
                nb = (kx + dx, ky + dy, kz + dz)
                if nb in unsup_set and nb not in visited:
                    visited.add(nb)
                    q.append(nb)

        if not comp_locals:
            continue
        allowed = max(1, MAX_COLLAPSE_INDICES - total_count)
        loc = np.asarray(comp_locals[:allowed], dtype=np.intp)
        chunk_size = MAX_BOND_CELLS_PER_BLOCK if target_parts else len(loc)
        for offset in range(0, len(loc), chunk_size):
            block_loc = loc[offset:offset + chunk_size]
            block = _make_collapse_block(game, cand, block_loc, damage_center, strength)
            collapsed_blocks.append(block)
            all_collapsed_idx.append(block.indices)
            total_count += len(block.indices)

    if not collapsed_blocks:
        return 0

    merged_idx = np.concatenate(all_collapsed_idx)
    game._destruction_claimed[merged_idx] = True
    if getattr(game, "slash_system", None) is not None and getattr(game.slash_system, "claimed", None) is not None:
        valid_c = merged_idx[merged_idx < len(game.slash_system.claimed)]
        game.slash_system.claimed[valid_c] = True

    _push(
        game,
        DebrisChunk(
            indices=merged_idx,
            blocks=collapsed_blocks,
            remaining=4.2,
            mode="collapse",
            anchor=tuple(map(float, damage_center)),
        ),
    )
    vre = getattr(game, "vector_rule_engine", None)
    if vre is not None and hasattr(vre, "record_rule"):
        vre.record_rule(
            "R25",
            f"重力支撑坍塌 · {len(merged_idx)} 建筑向量失稳倾倒",
            outcome="collapse",
            dom=min(9.9, len(merged_idx) / 100.0),
            elapsed=float(getattr(game, "elapsed", 0.0)),
            cooldown=1.2,
        )
    return int(len(merged_idx))


def _rotate_local_pts(local_pts: np.ndarray, omega: np.ndarray, dt: float) -> np.ndarray:
    """Rodrigues 3D incremental rotation of a rigid block's member voxels."""
    # A singleton at its own centroid has no member offset to rotate.
    if len(local_pts) == 1 and not local_pts[0].any():
        return local_pts
    x, y, z = (float(v) for v in omega)
    speed = math.sqrt(x*x + y*y + z*z)
    angle = speed * dt
    if angle < 1e-4:
        return local_pts
    x, y, z = x/speed, y/speed, z/speed
    c, s = math.cos(angle), math.sin(angle)
    t = 1.0 - c
    # Closed-form Rodrigues: an identical rigid rotation without allocating
    # an identity/skew matrix or multiplying K by K for every flying fragment.
    rot = np.asarray((
        (c+x*x*t, x*y*t-z*s, x*z*t+y*s),
        (y*x*t+z*s, c+y*y*t, y*z*t-x*s),
        (z*x*t-y*s, z*y*t+x*s, c+z*z*t),
    ), dtype=np.float32)
    return local_pts @ rot.T



MIN_PULVERIZE_VOXELS = 14


def _vaporize_block(game, blk: RigidBlock):
    """Turn a devoured or pulverized rigid debris block into invisible dust (frees rasterizer & physics, still 100% restorable)."""
    _remove_block_support(game, blk)
    if game.rasterizer is not None and len(blk.indices):
        valid = blk.indices[blk.indices < len(game.rasterizer.active)]
        if len(valid):
            game.rasterizer.active[valid] = False
            game.erased_env_indexes.update(int(i) for i in valid)
    blk.settled = True
    blk.velocity[:] = 0.0
    blk.omega[:] = 0.0
    ledger = getattr(game, "_settled_debris", None)
    if ledger is not None:
        ledger.pop(int(blk.indices[0]) if len(blk.indices) else -1, None)


def _remove_block_support(game, blk: RigidBlock):
    """Drop bookkeeping for a settled block that is being awakened or erased."""
    collision = getattr(game, "collision", None)
    if collision is not None and blk.support is not None:
        surfaces = getattr(collision, "rubble_surfaces", ())
        surfaces[:] = [surface for surface in surfaces if surface is not blk.support]
        blk.support = None
    ledger = getattr(game, "_settled_debris", None)
    if ledger is not None and len(blk.indices):
        ledger.pop(int(blk.indices[0]), None)


def _add_block_support(game, blk: RigidBlock, points, ground_fn):
    collision = getattr(game, "collision", None)
    if collision is None or not hasattr(collision, "add_rubble_surface") or not len(points):
        return
    min_x, max_x = float(points[:, 0].min()), float(points[:, 0].max())
    min_z, max_z = float(points[:, 2].min()), float(points[:, 2].max())
    base_ground = float(ground_fn(float(blk.centroid[0]), float(blk.centroid[2])))
    top_y = min(float(points[:, 1].max()), base_ground + 2.8)
    collision.add_rubble_surface(min_x, max_x, min_z, max_z, top_y)
    surfaces = getattr(collision, "rubble_surfaces", ())
    blk.support = surfaces[-1] if surfaces else None


def _settle_block(game, blk: RigidBlock, ground_fn):
    blk.velocity[:] = 0.0
    blk.omega[:] = 0.0
    blk.settled = True
    if len(blk.indices):
        game._settled_debris[int(blk.indices[0])] = blk
    _add_block_support(game, blk, blk.centroid[None, :] + blk.local_pts, ground_fn)


def _sync_restored_rubble(game):
    """Release support surfaces as soon as their member vector is restored."""
    ledger = getattr(game, "_settled_debris", None)
    if not ledger or not getattr(game, "restore_waves", None):
        return
    for key, blk in tuple(ledger.items()):
        kept = game._destruction_claimed[blk.indices]
        if kept.all():
            continue
        _remove_block_support(game, blk)
        if kept.any():
            indexes = blk.indices[kept]
            points = game.rasterizer.positions[indexes] + game.rasterizer.offsets[indexes]
            centroid = points.mean(axis=0)
            remaining = RigidBlock(
                indexes,
                blk.base_positions[kept],
                points - centroid,
                centroid,
                blk.velocity.copy(),
                blk.omega.copy(),
                blk.radius_y,
                settled=True,
                fracture_stage=blk.fracture_stage,
            )
            _add_block_support(game, remaining, points, _ground_height_fn(game))
            ledger[int(indexes[0])] = remaining


def _block_distance(blk: RigidBlock, center: np.ndarray) -> float:
    if not len(blk.indices):
        return math.inf
    points = blk.centroid[None, :] + blk.local_pts
    return float(np.min(np.linalg.norm(points - center[None, :], axis=1)))


def _prune_rubble_surfaces_near(game, center: np.ndarray, radius: float):
    collision = getattr(game, "collision", None)
    if collision is None or not getattr(collision, "rubble_surfaces", None):
        return
    cx, cz = float(center[0]), float(center[2])
    r = float(radius)
    kept = []
    for box in collision.rubble_surfaces:
        mx = (box[0] + box[1]) * 0.5
        mz = (box[2] + box[3]) * 0.5
        if math.hypot(mx - cx, mz - cz) > r:
            kept.append(box)
    collision.rubble_surfaces = kept


def _process_existing_debris_interaction(game, mode: str, center: np.ndarray, radius: float, strength: float) -> int:
    """Universal debris cleanup rules for ALL skills:
    - Gravity / Singularity / Erasure (uproot with strength>=1.05, or erase): devours existing rigid debris blocks!
    - Shredding / Repeated impacts (shred / blast): fractures debris blocks; once small or hit twice -> pulverizes to dust!
    """
    ledger = getattr(game, "_settled_debris", {})
    if not game.debris_chunks and not ledger:
        return 0
    devoured_voxels = 0
    r = float(radius)
    is_devour = (mode == "erase") or (mode == "uproot" and float(strength) >= 1.05)
    is_shred = mode in ("shred", "blast")

    if is_devour:
        _prune_rubble_surfaces_near(game, center, r * 0.95)

    for chunk in game.debris_chunks:
        remaining_blocks = []
        for blk in chunk.blocks:
            dist = _block_distance(blk, center)
            if dist > r:
                remaining_blocks.append(blk)
                continue
            if is_devour and (mode == "erase" or dist <= r * 0.85):
                _vaporize_block(game, blk)
                devoured_voxels += len(blk.indices)
            elif is_shred:
                blk.fracture_stage += 1
                if blk.fracture_stage >= 2 or len(blk.indices) <= MIN_PULVERIZE_VOXELS:
                    _vaporize_block(game, blk)
                    devoured_voxels += len(blk.indices)
                else:
                    remaining_blocks.append(blk)
            else:
                remaining_blocks.append(blk)
        chunk.blocks = remaining_blocks
    game.debris_chunks = [ch for ch in game.debris_chunks if ch.blocks]
    for key, blk in tuple(ledger.items()):
        dist = _block_distance(blk, center)
        if dist > r:
            continue
        if is_devour and (mode == "erase" or dist <= r * 0.85):
            ledger.pop(key, None)
            _vaporize_block(game, blk)
            devoured_voxels += len(blk.indices)
        elif is_shred:
            blk.fracture_stage += 1
            if blk.fracture_stage >= 2 or len(blk.indices) <= MIN_PULVERIZE_VOXELS:
                ledger.pop(key, None)
                _vaporize_block(game, blk)
                devoured_voxels += len(blk.indices)
    if devoured_voxels and is_shred:
        _prune_rubble_surfaces_near(game, center, r * 0.75)
    return devoured_voxels

def _push(game, chunk: DebrisChunk):
    _ensure_state(game)
    web_buildings = getattr(getattr(game, "collision", None), "vector_buildings", None)

    def retire(old):
        if web_buildings is not None:
            # Budget culling must not freeze airborne blocks in their
            # facade slots (or leave invisible original-volume blockers).
            for block in old.blocks:
                if not block.settled:
                    _vaporize_block(game, block)

    if web_buildings is not None and len(chunk.blocks) > MAX_ACTIVE_BLOCKS:
        by_mass = sorted(chunk.blocks, key=lambda block: len(block.indices), reverse=True)
        chunk.blocks = by_mass[:MAX_ACTIVE_BLOCKS]
        for block in by_mass[MAX_ACTIVE_BLOCKS:]:
            _vaporize_block(game, block)
    while len(game.debris_chunks) >= MAX_ACTIVE_CHUNKS:
        retire(game.debris_chunks.pop(0))
    total_blocks = sum(len(ch.blocks) for ch in game.debris_chunks)
    while game.debris_chunks and total_blocks + len(chunk.blocks) > MAX_ACTIVE_BLOCKS:
        old = game.debris_chunks.pop(0)
        total_blocks -= len(old.blocks)
        retire(old)
    game.debris_chunks.append(chunk)
    game.displaced_env_indexes.update(int(i) for i in chunk.indices)


def queue_wave(
    game,
    mode: str,
    center,
    max_radius: float,
    *,
    strength: float = 1.0,
    speed: float = 22.0,
    slash_normal: tuple[float, float, float] | None = None,
):
    """Queue a multi-frame expanding shockwave for large-scale city/arena demolition."""
    _ensure_state(game)
    game.destruction_waves.append(
        DestructionWave(
            mode=mode,
            center=tuple(map(float, center)),
            current_radius=0.0,
            max_radius=float(max_radius),
            speed=max(6.0, float(speed)),
            strength=float(strength),
            slash_normal=slash_normal,
        )
    )


def detach_claimed_batch(game, indices, center) -> int:
    """Detach exact authoritative hits; leave the floor and unselected cells alone."""
    if not indices or game.rasterizer is None:
        return 0
    _ensure_state(game)
    hits = np.unique(np.asarray(indices, dtype=np.intp))
    limit = min(len(game._destructible_env_mask), len(game.rasterizer.positions))
    hits = hits[(hits >= 0) & (hits < limit)]
    hits = hits[game._destructible_env_mask[hits] & game.rasterizer.active[hits]
                & ~game._destruction_claimed[hits]]
    if not len(hits):
        return 0
    game._destruction_claimed[hits] = True
    slash = getattr(game,"slash_system",None)
    if slash is not None and getattr(slash,"claimed",None) is not None:
        slash.claimed[hits[hits < len(slash.claimed)]] = True
    point = np.asarray(center,dtype=np.float32)
    blocks = _cluster_into_rigid_blocks(game,hits,"shred",point,1.05)
    _push(game,DebrisChunk(hits,blocks,2.6,"shred",tuple(map(float,center))))
    buildings = getattr(getattr(game,"collision",None),"vector_buildings",None)
    if buildings is None:
        _trigger_structural_collapse(game,point,4.5,1.05,structure_hits=hits)
    else:
        # This high-rate skill may hit a building again before the solver wakes.
        # One queued check reads every newly removed support; don't run one
        # collapse search now and the same building again after the physics tick.
        pending = {id(job[0]) for job in game.pending_collapse_tasks}
        for body in buildings.affected_buildings(hits):
            if id(body) not in pending:
                game.pending_collapse_tasks.append((body, point, 4.5, 1.05))
                pending.add(id(body))
    return int(len(hits))


def fracture_floor_lines(game, point, segments, reach):
    """Apply a narrow, top-layer-only floor fracture along a confirmed web.

    A roof opening detaches existing non-perimeter slabs. Solid earth/paving
    is never removed: its touched cells step down into shallow trenches.
    """
    import surface_cut
    from web_movement import _SOLE_RADIUS

    vectors = getattr(getattr(game, "collision", None), "vector_buildings", None)
    if vectors is None or game.rasterizer is None:
        return (), ()
    # Discover the same top faces as the impact-time imprint, from *live*
    # vectors: another cut or a collapse could have changed them during delay.
    faces = surface_cut.spiderweb_floor(
        vectors, segments, point, reach, max_marks=len(segments), half_width=.32,
    )
    candidates = sorted({i for piece in faces for i, _ in piece})
    if not candidates:
        return (), ()
    raster, glyphs = game.rasterizer, game.world.entity.glyphs
    line_starts = np.asarray([a for a, _ in segments], dtype=np.float32)[:, (0, 2)]
    line_ends = np.asarray([b for _, b in segments], dtype=np.float32)[:, (0, 2)]
    line_delta = line_ends - line_starts
    line_length = np.maximum(1e-6, np.sum(line_delta * line_delta, axis=1))
    offsets = raster.offsets
    roof_candidates = {}
    ground_candidates = []
    for i in candidates:
        glyph = glyphs[i]
        if glyph.normal[1] < .8 or game._destruction_claimed[i]:
            continue
        center = raster.positions[i] + offsets[i]
        d = center[[0, 2]] - line_starts
        t = np.clip(np.sum(d * line_delta, axis=1) / line_length, 0., 1.)
        distance = float(np.linalg.norm(d - t[:, None] * line_delta, axis=1).min())
        half = float(vectors.half_sizes[i])
        if game._terrain_env_mask[i] and int(vectors.owner[i]) == -1:
            if distance <= min(1.58, 1.19 * half) and abs(float(center[1]) - float(point[1])) < 1.35:
                ground_candidates.append((distance, i))
        elif (int(vectors.owner[i]) >= 0 and glyph.part == "concrete-roof"
              and game._destructible_env_mask[i]):
            if distance <= max(.45, .51 * half):
                roof_candidates.setdefault(int(vectors.owner[i]), []).append((distance, i))

    # Only interior roof slabs are eligible: preserve the perimeter support
    # ring and leave most still-active slabs attached. Repeated casts therefore
    # do not chew through facades, columns, or the full surviving roof.
    roof_hits = []
    for owner, choices in roof_candidates.items():
        body = vectors.bodies[owner]
        pos = raster.positions[body][:, (0, 2)]
        low, high = pos.min(axis=0), pos.max(axis=0)
        interior = (pos > low + .5) & (pos < high - .5)
        intact = [
            int(i) for i in body[interior.all(axis=1)]
            if (glyphs[int(i)].part == "concrete-roof" and raster.active[int(i)]
                and not game._destruction_claimed[int(i)])
        ]
        allowed = set(intact)
        quota = min(4, len(intact) // 4, max(0, len(intact) - 4))
        if quota <= 0:
            continue
        # The palm contact stays an anchor; leave safe footing at the centre
        # and open gaps farther along the struck spokes/rings.
        ranked = sorted(
            (d, i) for d, i in choices
            if i in allowed and math.hypot(float(raster.positions[i, 0]) - point[0],
                                          float(raster.positions[i, 2]) - point[2]) > 2.2
        )
        roof_hits.extend(i for _, i in ranked[:quota])

    # Roads are tiled with overlap broad enough to bridge a hairline. A
    # fractured seam must lower all tiles offering support at its sampled
    # points, including neighboring tile lips, or collision stays flat.
    ground_quota = 72
    ground_impacts = {}
    for a, b in segments:
        for t in (.28, .52, .76):
            x, y, z = (p + (q - p) * t for p, q in zip(a, b))
            bins = vectors.floor_bins.get((math.floor(x / 4), math.floor(z / 4)))
            if bins is None:
                continue
            cover = set()
            for raw in bins:
                i = int(raw)
                if (not game._terrain_env_mask[i] or not raster.active[i]
                        or game.slash_system.claimed[i] or game._destruction_claimed[i]):
                    continue
                cx, cy, cz = raster.positions[i] + offsets[i]
                half = float(vectors.half_sizes[i])
                outer = vectors.floor_outer[i]
                pad = _SOLE_RADIUS + (1.951 if outer else half)
                top = float(cy) + half * (.28 if outer or -.35 < cy < .45 else 1.)
                if abs(float(cx) - x) <= pad and abs(float(cz) - z) <= pad and abs(top - y) <= .38:
                    cover.add(i)
            if len(ground_impacts) + len(cover - ground_impacts.keys()) <= ground_quota:
                for i in cover:
                    ground_impacts.setdefault(i, .44)
    for distance, i in sorted(ground_candidates):
        if i not in ground_impacts and len(ground_impacts) == ground_quota:
            continue
        ground_impacts[i] = min(ground_impacts.get(i, distance), distance)

    terrain_hits = []
    for i, distance in sorted(ground_impacts.items()):
        # Preserve the grounded profile (including the renderer's near-zero
        # thin-road rule) while creating a real step, not a void/crater.
        base_y = float(raster.positions[i, 1])
        old = float(offsets[i, 1])
        depth = .18 + .10 * (1. - min(1., distance / 1.58))
        new = min(old, max(-.33 - base_y, -depth))
        if new < old - 1e-4:
            offsets[i, 1] = new
            game.displaced_env_indexes.add(i)
            terrain_hits.append(i)

    # The common rigid-body/support solver owns all real openings + debris.
    # Not a radius blast; it receives only selected authoring cells.
    roof_hits = tuple(roof_hits[:12])
    if roof_hits:
        detach_claimed_batch(game, roof_hits, point)
        roof_hits = tuple(i for i in roof_hits if game._destruction_claimed[i])
    return roof_hits, tuple(terrain_hits)


def destroy(
    game,
    mode: str,
    center,
    radius: float,
    *,
    strength: float = 1.0,
    inner_radius: float = 0.0,
    slash_normal: tuple[float, float, float] | None = None,
    deform_ground: bool = True,
    check_collapse: bool = True,
) -> int:
    """Universal engine destruction entry point (erase | blast | uproot | shred)."""
    if game.rasterizer is None:
        return 0
    _ensure_state(game)

    c_vec = np.asarray(center, dtype=np.float32)
    # Universal debris devouring (gravity/erase) & pulverization (repeated slash/blast)
    debris_hits = _process_existing_debris_interaction(game, mode, c_vec, radius, strength)

    terrain_hits = 0
    if deform_ground and inner_radius <= 0.1:
        terrain_hits = _deform_terrain(
            game, mode, center, radius, strength=strength, slash_normal=slash_normal
        )

    hits = _query(game, center, radius, inner_radius=inner_radius, mode=mode, strength=strength)
    if not len(hits):
        return debris_hits + terrain_hits

    game._destruction_claimed[hits] = True
    collision = getattr(game, "collision", None)
    if collision is not None and hasattr(collision, "breach_colliders_near"):
        collision.breach_colliders_near(float(center[0]), float(center[2]), float(radius))
    if getattr(game, "slash_system", None) is not None and getattr(game.slash_system, "claimed", None) is not None:
        valid_c = hits[hits < len(game.slash_system.claimed)]
        game.slash_system.claimed[valid_c] = True

    c = np.asarray(center, dtype=np.float32)
    points = game.rasterizer.positions[hits] + game.rasterizer.offsets[hits]
    dist = np.linalg.norm(points - c[None, :], axis=1)
    anchor = tuple(map(float, center))

    if mode == "erase":
        inner = dist <= float(radius) * 0.72
        erased = hits[inner]
        if len(erased):
            game.rasterizer.active[erased] = False
            game.erased_env_indexes.update(int(i) for i in erased)
        rim = hits[~inner]
        if len(rim):
            blocks = _cluster_into_rigid_blocks(game, rim, "blast", c, strength, slash_normal)
            _push(game, DebrisChunk(rim, blocks, 2.2, "blast", anchor))
        if check_collapse:
            _trigger_structural_collapse(game, c, radius, strength=strength, structure_hits=hits)
        return debris_hits + int(len(hits))

    if mode not in ("blast", "uproot", "shred"):
        game._destruction_claimed[hits] = False
        if getattr(game, "slash_system", None) is not None and getattr(game.slash_system, "claimed", None) is not None:
            valid_c = hits[hits < len(game.slash_system.claimed)]
            game.slash_system.claimed[valid_c] = False
        return debris_hits + terrain_hits

    duration = {"blast": 2.6, "uproot": 2.8, "shred": 2.2}[mode]
    blocks = _cluster_into_rigid_blocks(game, hits, mode, c, strength, slash_normal)
    _push(game, DebrisChunk(hits, blocks, duration, mode, anchor))

    # Universal structural gravity check: topple any unsupported upper floors/roofs!
    if check_collapse:
        _trigger_structural_collapse(game, c, radius, strength=strength, structure_hits=hits)
    return debris_hits + int(len(hits))


def update(game, dt: float):
    """Advance active shockwaves, rigid-block 3D physics, ground bounce & secondary impact shatter."""
    if game.rasterizer is None:
        return
    _ensure_state(game)
    _sync_restored_rubble(game)

    # 0) Drain queued multi-building structural collapse checks within a 2.5ms frame budget
    if game.pending_collapse_tasks:
        budget_deadline = time.perf_counter() + 0.0025
        while game.pending_collapse_tasks:
            body, c_vec, d_rad, d_str = game.pending_collapse_tasks.pop(0)
            _trigger_structural_collapse(game, c_vec, d_rad, d_str, building=body)
            if time.perf_counter() >= budget_deadline:
                break

    # 1) Advance multi-frame expanding shockwaves (Shibuya-safe bounded ring slices)
    if game.destruction_waves:
        kept_waves = []
        for wave in game.destruction_waves:
            prev_r = wave.current_radius
            next_r = min(wave.max_radius, prev_r + wave.speed * dt)
            wave.current_radius = next_r
            destroy(
                game,
                wave.mode,
                wave.center,
                next_r,
                strength=wave.strength,
                inner_radius=max(0.0, prev_r - 0.6),
                slash_normal=wave.slash_normal,
                deform_ground=(prev_r <= 0.1),
                check_collapse=True,
            )
            if next_r < wave.max_radius - 1e-3:
                kept_waves.append(wave)
        game.destruction_waves = kept_waves

    # 2) Integrate rigid-body debris & collapsing buildings
    if not game.debris_chunks:
        return
    ground_fn = _ground_height_fn(game)
    drag = math.exp(-0.75 * dt)
    ang_drag = math.exp(-0.95 * dt)
    kept_chunks = []
    secondary_chunks: list[DebrisChunk] = []

    for chunk in game.debris_chunks:
        chunk.remaining = max(0.0, chunk.remaining - dt)
        anchor_v = np.asarray(chunk.anchor, dtype=np.float32)
        any_moving = False

        for blk in chunk.blocks:
            if blk.settled:
                continue
            if chunk.mode == "uproot" and chunk.remaining > 0.75:
                to_c = anchor_v - blk.centroid
                if float(np.linalg.norm(to_c)) < 2.2:
                    _vaporize_block(game, blk)
                    continue
                tangent = np.array([-to_c[2], 0.0, to_c[0]], dtype=np.float32)
                blk.velocity += (to_c * 1.6 + tangent * 2.4) * dt
            else:
                blk.velocity[1] -= GRAVITY * float(getattr(game, "gravity_scale", 1.0)) * dt

            blk.centroid = blk.centroid + blk.velocity * dt
            blk.velocity *= drag
            blk.local_pts = _rotate_local_pts(blk.local_pts, blk.omega, dt)
            blk.omega *= ang_drag

            eff_ry = min(float(blk.radius_y), 1.35)
            floor_y = float(ground_fn(float(blk.centroid[0]), float(blk.centroid[2]))) + eff_ry
            if blk.centroid[1] <= floor_y:
                impact_speed = -float(blk.velocity[1])
                blk.centroid[1] = floor_y
                # Secondary Impact Fracture: a falling upper building slams into the ground and shatters!
                if blk.can_shatter and impact_speed >= SECONDARY_SHATTER_SPEED:
                    new_world = blk.centroid[None, :] + blk.local_pts
                    game.rasterizer.offsets[blk.indices] = new_world - blk.base_positions
                    blk.settled = True
                    blk.can_shatter = False
                    # Sculpt a secondary ground crater under the collapsed building + shake screen!
                    _deform_terrain(game, "blast", blk.centroid, 4.2, strength=0.85)
                    feel = getattr(game, "combat_feel", None)
                    if feel is not None:
                        feel.trigger_shake(0.85, 0.34, origin=blk.centroid, cam_pos=getattr(getattr(game, "camera", None), "position", None))
                    sound_fx.play("collapse")
                    sub_blocks = _cluster_into_rigid_blocks(
                        game,
                        blk.indices,
                        "collapse_shatter",
                        blk.centroid,
                        min(1.6, impact_speed / 10.0),
                        cell_size=round(BUILDING_VOXEL_BASE_SPACING * 1.45, 2),
                    )
                    secondary_chunks.append(
                        DebrisChunk(
                            blk.indices,
                            sub_blocks,
                            2.0,
                            "blast",
                            tuple(map(float, blk.centroid)),
                        )
                    )
                    continue

                if blk.velocity[1] < -1.8:
                    blk.velocity[1] = -blk.velocity[1] * GROUND_RESTITUTION
                    blk.velocity[0] *= GROUND_FRICTION
                    blk.velocity[2] *= GROUND_FRICTION
                    blk.omega *= 0.55
                else:
                    _settle_block(game, blk, ground_fn)

            new_world = blk.centroid[None, :] + blk.local_pts
            game.rasterizer.offsets[blk.indices] = new_world - blk.base_positions
            if not blk.settled:
                any_moving = True

        # Never abandon falling vector blocks in mid-air: keep simulating until settled or hard-settle at -3.5s
        if any_moving:
            if chunk.remaining < -3.5:
                for blk in chunk.blocks:
                    if blk.settled:
                        continue
                    eff_ry = min(float(blk.radius_y), 1.35)
                    blk.centroid[1] = float(ground_fn(float(blk.centroid[0]), float(blk.centroid[2]))) + eff_ry
                    _settle_block(game, blk, ground_fn)
                    new_world = blk.centroid[None, :] + blk.local_pts
                    game.rasterizer.offsets[blk.indices] = new_world - blk.base_positions
            else:
                kept_chunks.append(chunk)

    game.debris_chunks = kept_chunks
    for sc in secondary_chunks:
        _push(game, sc)


def reset(game):
    """Restore all erased, displaced, collapsed, rigid-rubble, and terrain-deformed voxels."""
    if game.rasterizer is None:
        return
    _ensure_state(game)
    game._settled_debris.clear()
    touched = np.flatnonzero(game._destruction_claimed)
    if len(touched):
        game.rasterizer.offsets[touched] = 0.0
        if getattr(game, "slash_system", None) is not None and getattr(game.slash_system, "claimed", None) is not None:
            valid_c = touched[touched < len(game.slash_system.claimed)]
            game.slash_system.claimed[valid_c] = False
    if game.displaced_env_indexes:
        disp = np.asarray(sorted(game.displaced_env_indexes), dtype=np.intp)
        disp = disp[disp < len(game.rasterizer.offsets)]
        if len(disp):
            game.rasterizer.offsets[disp] = 0.0
            claimed = getattr(getattr(game, "slash_system", None), "claimed", None)
            if claimed is not None:
                claimed[disp[disp < len(claimed)]] = False
    if game.erased_env_indexes:
        erased = np.asarray(sorted(game.erased_env_indexes), dtype=np.intp)
        erased = erased[erased < len(game.rasterizer.active)]
        if len(erased):
            game.rasterizer.active[erased] = True
            game.rasterizer.offsets[erased] = 0.0
    game._destruction_claimed[:] = False
    game.erased_env_indexes.clear()
    game.displaced_env_indexes.clear()
    game.debris_chunks.clear()
    game.destruction_waves.clear()
    game.pending_collapse_tasks.clear()
    collision = getattr(game, "collision", None)
    if collision is not None and hasattr(collision, "reset_destruction"):
        collision.reset_destruction()
