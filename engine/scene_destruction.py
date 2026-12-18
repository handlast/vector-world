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
from collections import deque
from copy import copy
from dataclasses import dataclass, field
from typing import Callable

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

import sound_fx
import shrine_facade_rims
import impact_subcells
import vector_surface_relief as relief
import battle_surface_materials as _battle_mats
import bonded_structure
import bonded_debris
import building_collapse_connectivity
import debris_batch
from debris_support import DebrisSupport, split_indices
import shibuya_bonded_buildings
import structural_support_rules


FLUID_PARTS = frozenset({"water", "river"})
TERRAIN_PARTS = frozenset({"ground", "road", "path", "arena-floor", "park-ground", "river-water", "stone-embankment"})
PROTECTED_PARTS = FLUID_PARTS | TERRAIN_PARTS | {impact_subcells.PART}

# Universal material durability & fracture profiles (classified from glyph.part prefixes/tokens)
MATERIAL_PROFILES = {
    "glass":    {"min_strength": 0.20, "radius_scale": 1.16, "block_size": 1.15},
    "neon":     {"min_strength": 0.35, "radius_scale": 1.18, "block_size": 1.40},
    "wood":     {"min_strength": 0.45, "radius_scale": 1.05, "block_size": 1.85},
    "brick":    {"min_strength": 0.33, "radius_scale": 1.00, "block_size": 1.70},
    "ceramic":  {"min_strength": 0.36, "radius_scale": 1.00, "block_size": 1.65},
    "concrete": {"min_strength": 0.65, "radius_scale": 1.00, "block_size": 2.20},
    "steel":    {"min_strength": 1.25, "radius_scale": 0.85, "block_size": 2.60},
}


def classify_material(part: str) -> str:
    low = str(part or "").lower()
    if "glass" in low or "window" in low:
        return "glass"
    if "neon" in low or "sign" in low or "lamp" in low:
        return "neon"
    if "steel" in low or "girder" in low or "rail" in low or "iron" in low:
        return "steel"
    if "brick" in low:
        return "brick"
    if "wood" in low or "tree" in low or "roof" in low or "fence" in low:
        return "wood"
    return "concrete"

# Performance budgets (calibrated for 60 FPS even on 100,000+ voxel urban maps)
MAX_ACTIVE_CHUNKS = 18
MAX_ACTIVE_BLOCKS = 112
MAX_INDICES_PER_CAST = 720
MAX_COLLAPSE_INDICES = 1400
MAX_TERRAIN_DEFORM_PER_CAST = 900
MAX_CELL_SCAN_SPAN = 4
RIGID_BLOCK_CELL_SIZE = 2.2
SUPPORT_CELL_SIZE = 2.2
GROUND_ANCHOR_TOLERANCE = 1.35
GRAVITY = 22.0
GROUND_RESTITUTION = 0.28
GROUND_FRICTION = 0.62
SECONDARY_SHATTER_SPEED = 7.5
SECONDARY_SHATTER_MIN_VOXELS = 85
ENABLE_ALTITUDE_TERRAIN_GATE = True
ENABLE_GRADED_FRACTURE = True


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
    fracture_stage: int = 0      # Legacy counters; structural rebonding/fragment IDs remain explicit.
    support: tuple[float, float, float, float, float] | None = None
    assembly: bonded_structure.Assembly | None = None
    member_keys: tuple[str, ...] = ()
    mass: float = 0.0
    collapse_mode: str = ""
    collapse_phase: str = ""
    hinge_pivot: np.ndarray | None = None
    _impact_event_emitted: bool = False
    hinge_axis: np.ndarray | None = None
    tilt_angle: float = 0.0
    snap_angle: float = 0.28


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
    edge_strength: float | None = None
    shell_index: tuple | None = None
    shape: str = "sphere"
    vaporize_half_extent: float = 0.0
    token: object = field(default_factory=object, compare=False, repr=False)
    on_front: Callable[[object, DestructionWave, float], None] | None = field(default=None, compare=False, repr=False)


def record_collapse_event(game, kind: str, point, *, mass: float = 0.0, voxels: int = 0, mode: str = ""):
    """Emit a bounded, sequenced structural collapse lifecycle event with deterministic organic seed."""
    if game is None:
        return
    import procedural_noise as pnoise
    buf = getattr(game, "_collapse_events", None)
    if buf is None:
        buf = deque(maxlen=16)
        game._collapse_events = buf
    seq = int(getattr(game, "_collapse_event_seq", 0)) + 1
    game._collapse_event_seq = seq
    px, py, pz = float(point[0]), float(point[1]), float(point[2])
    buf.append({
        "seq": seq,
        "kind": str(kind),
        "pos": [round(px, 3), round(py, 3), round(pz, 3)],
        "mass": round(float(mass), 1),
        "voxels": int(voxels),
        "mode": str(mode or ""),
        "seed": pnoise.organic_seed_from_point((px, py, pz), seq),
        "at": round(float(getattr(game, "elapsed", 0.0)), 3),
    })


def _ensure_state(game):
    if getattr(game, "_destruction_ready", False) and game.rasterizer is not None and len(game._destruction_claimed) >= len(game.rasterizer.positions):
        return
    for attr, factory in (
        ("debris_chunks", list),
        ("destruction_waves", list),
        ("erased_env_indexes", set),
        ("displaced_env_indexes", set),
        ("_settled_debris", dict),
        ("_cracked_env_indexes", set),
        ("_crack_revision", lambda: 0),
        ("_pending_park_queue", deque),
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
    if getattr(game, "_destruction_damage", None) is None:
        game._destruction_damage = np.zeros(n_pos, dtype=np.uint8)
    elif len(game._destruction_damage) < n_pos:
        game._destruction_damage = np.pad(
            game._destruction_damage, (0, n_pos - len(game._destruction_damage))
        )

    blueprint = getattr(game, "scene_blueprint", None)
    if getattr(blueprint, "scene_id", None) == "shibuya_tokyo":
        n_env = len(game.world.entity.glyphs)
        if getattr(game, "_destruction_damage", None) is None:
            game._destruction_damage = np.zeros(n_env, dtype=np.uint8)

    if getattr(game, "_destructible_env_mask", None) is None or getattr(game, "_terrain_env_mask", None) is None:
        glyphs = game.world.entity.glyphs
        base_n = len(glyphs)
        # Classify unique parts once and gather all four columns in bulk.
        parts = [glyph.part for glyph in glyphs]
        lookup = {part: i for i, part in enumerate(dict.fromkeys(parts))}
        codes = np.fromiter(map(lookup.__getitem__, parts), dtype=np.intp, count=base_n)
        kind = np.zeros(len(lookup), dtype=np.uint8)
        strength = np.full(len(lookup), 0.65, dtype=np.float32)
        scale = np.ones(len(lookup), dtype=np.float32)
        for part, i in lookup.items():
            if part in FLUID_PARTS or part == impact_subcells.PART:
                continue
            if part in TERRAIN_PARTS:
                kind[i] = 1
            else:
                kind[i] = 2
                profile = MATERIAL_PROFILES[classify_material(part)]
                strength[i] = profile["min_strength"]
                scale[i] = profile["radius_scale"]
        kinds = kind[codes]
        struct_mask = kinds == 2
        terrain_mask = kinds == 1
        mat_min_strength = strength[codes]
        mat_radius_scale = scale[codes]
        for actor in game.roster.base_actors.values():
            indexes = np.asarray(actor.glyph_indexes, dtype=np.intp)
            indexes = indexes[indexes < base_n]
            if len(indexes):
                struct_mask[indexes] = False
                terrain_mask[indexes] = False
                mat_min_strength[indexes] = 0.65
                mat_radius_scale[indexes] = 1.0
        game._destructible_env_mask = struct_mask
        game._destruction_ready = True
        game._terrain_env_mask = terrain_mask
        game._material_min_strength = mat_min_strength
        game._material_radius_scale = mat_radius_scale
        game._bonded_assemblies = []
        game._bonded_mask = np.zeros(base_n, dtype=bool)
        props = getattr(getattr(game, "scene_blueprint", None), "props", ())
        for geo in getattr(game.world, "prop_geometry", ()):
            prop = props[geo.prop_index]
            prefab = prop.get("structure")
            # Non-web/ASCII retains the original procedural rendering.
            if not glyphs[geo.start].part.startswith("bond-"):
                continue
            if prefab == bonded_structure.PREFAB:
                obj = bonded_structure.Assembly(*bonded_structure.arcade(), geo.start)
            elif prefab == shibuya_bonded_buildings.PREFAB:
                obj = shibuya_bonded_buildings.DistrictBuilding(prop, geo.start, game)
            else:
                continue
            if geo.stop - geo.start != len(obj.all_ids):
                raise ValueError("bonded prefab sample ownership mismatch")
            game._bonded_assemblies.append(obj)
            game._bonded_mask[obj.all_ids] = True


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


def _wave_candidates(game, wave, inner, outer):
    """One sparse static index per pressure wave, then binary-search each band."""
    if wave.shell_index is None:
        sub = game.slash_system
        r = wave.max_radius
        origin = np.asarray(wave.center, dtype=np.float32)
        low,high = sub._environment_cell(origin-r),sub._environment_cell(origin+r)
        if getattr(wave, "shape", "sphere") == "cylinder":
            ids = np.fromiter((i for (x,y,z),bucket in sub.environment_cells.items()
                               if low[0]<=x<=high[0] and low[2]<=z<=high[2]
                               for i in bucket),dtype=np.intp)
        else:
            ids = np.fromiter((i for (x,y,z),bucket in sub.environment_cells.items()
                               if low[0]<=x<=high[0] and low[1]<=y<=high[1] and low[2]<=z<=high[2]
                               for i in bucket),dtype=np.intp)
        # Unclaimed structural glyph centres are static. Owned moving rigid
        # blocks use the live-centroid debris path, never this shell cache.
        eligible = game._destructible_env_mask[ids] & ~game._bonded_mask[ids]
        if (getattr(wave, "mode", None) == "blast" and getattr(wave, "shape", "sphere") == "cylinder"
                and getattr(wave, "vaporize_half_extent", 0.) > 0.):
            # The paid thermal core can leave surface damage on structural
            # remnants and streets, but the destruction query still owns hits.
            eligible |= (game._destructible_env_mask[ids] | game._terrain_env_mask[ids])
        ids = ids[eligible]
        pos = game.rasterizer.positions[ids]+game.rasterizer.offsets[ids]
        if getattr(wave, "shape", "sphere") == "cylinder":
            distances = np.hypot(pos[:, 0] - origin[0], pos[:, 2] - origin[2])
        else:
            distances = np.linalg.norm(pos-origin,axis=1)
        order = np.argsort(distances)
        wave.shell_index = distances[order], ids[order]
    distances, ids = wave.shell_index
    return ids[np.searchsorted(distances,inner,'left'):np.searchsorted(distances,outer,'right')]



def _query(
    game,
    center,
    radius,
    *,
    inner_radius: float = 0.0,
    max_count: int = MAX_INDICES_PER_CAST,
    mode: str = "blast",
    strength: float = 1.0,
    bound_outer: bool = False,
    domain_field=None,
    shell_candidates=None,
    shape: str = "sphere",
    slash_normal=None,
    wave_reach=None,
):
    _ensure_state(game)
    # Query slightly wider to catch fragile glass curtain walls shattered by outer shockwave
    indexes = (shell_candidates if shell_candidates is not None else
               domain_field.candidates(game) if domain_field is not None else
               _query_cells(game, center, float(radius) * 1.38))
    if not len(indexes):
        return indexes
    mask = game._destructible_env_mask
    limit = min(len(mask), len(game.rasterizer.positions))
    indexes = indexes[indexes < limit]
    indexes = indexes[
        mask[indexes]
        & ~game._bonded_mask[indexes]
        & game.rasterizer.active[indexes]
        & ~game._destruction_claimed[indexes]
    ]
    if not len(indexes):
        return indexes
    positions = game.rasterizer.positions[indexes] + game.rasterizer.offsets[indexes]
    min_str = getattr(game, "_material_min_strength", None)
    if domain_field is None or inner_radius > 0.0:
        c_arr = np.asarray(center, dtype=np.float32)
        if shape == "cylinder":
            distances = np.hypot(positions[:, 0] - c_arr[0], positions[:, 2] - c_arr[2])
        else:
            delta = positions - c_arr
            if shape == "box_contact":
                vectors = getattr(game.collision, "vector_buildings", None)
                if vectors is not None:
                    # Pressure reaches the near face of a solid, not just its
                    # centre. Match VEC1's flattened road-height boxes.
                    h = vectors.half_sizes[indexes] * vectors.solid[indexes]
                    hy = np.where((positions[:, 1] > -.35) & (positions[:, 1] < .45), h*.28, h)
                    frames = getattr(game, "building_frames", None)
                    if frames is not None:
                        frames.localize(indexes, delta)
                    delta = np.maximum(0., np.abs(delta) - np.column_stack((h, hy, h)))
            distances = np.linalg.norm(delta, axis=1)
    if domain_field is None:
        r_scale = getattr(game, "_material_radius_scale", None)
        # A travelling front samples each distance once. Scaling the
        # *current* radius instead of the total reach would leave steel
        # permanently behind the annulus, even right next to the caster.
        reach = radius if wave_reach is None else wave_reach
        eff_r = float(reach) * (r_scale[indexes] if r_scale is not None else 1.0)
        if mode in ("blast", "shred", "uproot") and len(positions):
            import procedural_noise as pnoise
            eff_r = eff_r * pnoise.fracture_radius_field(positions, center, fbm_amp=0.13, crack_amp=0.09)
        if bound_outer:
            eff_r = np.minimum(eff_r, float(radius))
        keep = distances <= eff_r
    else:
        keep = domain_field.inside(positions)
    dmg_arr = getattr(game, "_destruction_damage", None)
    eff_str = float(strength) * (1.25 if mode == "shred" else 1.0)
    req_str = min_str[indexes] if min_str is not None else None
    if req_str is not None and dmg_arr is not None:
        req_str = req_str * np.maximum(0.45, 1.0 - 0.18 * dmg_arr[indexes].astype(np.float32))
    if req_str is not None and mode not in ("erase",):
        keep &= eff_str >= req_str
    if inner_radius > 0.0:
        keep &= distances >= float(inner_radius)
    # 2-bit crack damage (0..3): sub-threshold direct hits & outer shockwave fringe crack surviving blocks
    if dmg_arr is not None and domain_field is None and mode in ("blast", "shred", "uproot", "erase"):
        surv = ~keep
        if inner_radius > 0.0:
            surv &= distances >= float(inner_radius)
        sub_hit = surv & (distances <= eff_r) & ((eff_str >= req_str * 0.42) if req_str is not None else True)
        rim_hit = surv & (distances > eff_r) & (distances <= eff_r * 1.24) & ((eff_str >= req_str * 0.55) if req_str is not None else True)
        if np.any(sub_hit) or np.any(rim_hit):
            crk_mask = sub_hit | rim_hit
            crk_idx = indexes[crk_mask]
            add_lvl = np.where(sub_hit[crk_mask], 2, 1).astype(np.uint8)
            prev_lvl = dmg_arr[crk_idx]
            next_lvl = np.minimum(3, prev_lvl + add_lvl).astype(np.uint8)
            changed = next_lvl > prev_lvl
            if np.any(changed):
                upd_idx = crk_idx[changed]
                dmg_arr[upd_idx] = next_lvl[changed]
                game._cracked_env_indexes.update(int(i) for i in upd_idx)
                game._crack_revision = int(getattr(game, "_crack_revision", 0)) + 1
            if wave_reach is None and not inner_radius:
                relief.mark(game, mode, center, radius, crk_idx, ground=False,
                            strength=strength, normal=slash_normal)
    indexes = indexes[keep]
    if domain_field is not None:
        return domain_field.spread(indexes, max_count)
    if len(indexes) > max_count and wave_reach is None:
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
    ground_fn = _ground_height_fn(game)
    base_gy = float(ground_fn(float(c[0]), float(c[2])))
    # 3D altitude gate: an explosion high on a rooftop must NOT dig a phantom crater at y=0
    # underneath the building's foundation (which would falsely un-anchor the intact lower tower).
    if ENABLE_ALTITUDE_TERRAIN_GATE:
        vert_reach = r * 1.15
        vert_gap = max(0.0, float(c[1]) - base_gy)
        if vert_gap >= vert_reach:
            return 0
        vert_scale = max(0.0, 1.0 - (vert_gap / vert_reach) ** 2)
        if vert_scale <= 0.05:
            return 0
        eff_r = r * math.sqrt(vert_scale)
    else:
        vert_scale = 1.0
        eff_r = r

    cand = _query_cells(game, (float(c[0]), base_gy, float(c[2])), eff_r * 1.15)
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
        t_idx = all_t[dist_xz <= eff_r * 1.15]
        if not len(t_idx):
            return 0

    if len(t_idx) > MAX_TERRAIN_DEFORM_PER_CAST:
        step = max(1, len(t_idx) // MAX_TERRAIN_DEFORM_PER_CAST)
        t_idx = t_idx[::step][:MAX_TERRAIN_DEFORM_PER_CAST]

    pos = game.rasterizer.positions[t_idx]
    dx = pos[:, 0] - c[0]
    dz = pos[:, 2] - c[2]
    dist_xz = np.sqrt(dx * dx + dz * dz)
    u = dist_xz / max(1.0, eff_r)

    dy = np.zeros(len(t_idx), dtype=np.float32)
    eff_strength = float(strength) * vert_scale
    if mode in ("blast", "erase"):
        depth = min(3.4, 1.35 * eff_strength * (1.25 if mode == "erase" else 1.0))
        rim_h = min(1.3, 0.45 * eff_strength)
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
    relief.mark(game, mode, c, eff_r, hit_t, ground=True,
                normal=slash_normal, strength=eff_strength)
    collision = getattr(game, "collision", None)
    if collision is not None and mode in ("blast", "erase") and hasattr(collision, "add_terrain_crater"):
        depth = min(3.4, 1.35 * eff_strength * (1.25 if mode == "erase" else 1.0))
        rim_h = min(1.3, 0.45 * eff_strength)
        collision.add_terrain_crater(float(c[0]), float(c[2]), eff_r, depth, rim_h)
    return int(len(hit_t))


def _cluster_into_rigid_blocks(
    game,
    indices: np.ndarray,
    mode: str,
    center: np.ndarray,
    strength: float,
    slash_normal: tuple[float, float, float] | None = None,
    *,
    cell_size: float = RIGID_BLOCK_CELL_SIZE,
    max_blocks: int | None = None,
):
    """Partition scattered structure voxels into cohesive 3D rigid blocks with realistic kinematics."""
    if not len(indices):
        return ([], []) if max_blocks is not None else []
    base_pos = game.rasterizer.positions[indices].astype(np.float32)
    cur_pos = base_pos + game.rasterizer.offsets[indices].astype(np.float32)

    dists_all = np.linalg.norm(cur_pos - center[None, :], axis=1)
    max_dist = float(dists_all.max()) if len(dists_all) else 1.0
    structures = getattr(getattr(game, "collision", None), "vector_buildings", None)
    owner_lookup = getattr(structures, "owner", None)
    if owner_lookup is not None:
        n_own = len(owner_lookup)
        if isinstance(owner_lookup, np.ndarray) and indices.max() < n_own:
            owners_list = owner_lookup[indices].tolist()
        else:
            owners_list = [int(owner_lookup[int(g)]) if int(g) < n_own else -1 for g in indices]
    else:
        owners_list = None

    buckets: dict[tuple[int, int, int, int, int], list[int]] = {}
    if ENABLE_GRADED_FRACTURE and mode == "blast" and cell_size == RIGID_BLOCK_CELL_SIZE and max_dist > cell_size * 1.5 and len(indices) >= 12:
        # Epicenter-graded fragmentation: finest shards near the blast core,
        # cohesive medium slabs in the transition band, and larger chunks at the outer rim.
        core_r = max_dist * 0.46
        mid_r = max_dist * 0.76
        fine_cell = cell_size
        mid_cell = max(cell_size * 2.4, 5.4)
        outer_cell = max(cell_size * 3.7, 8.2)
        pos_list = cur_pos.tolist()
        dist_list = dists_all.tolist()
        for local_i, (d, (px, py, pz)) in enumerate(zip(dist_list, pos_list)):
            if d <= core_r:
                zone, cs = 0, fine_cell
            elif d <= mid_r:
                zone, cs = 1, mid_cell
            else:
                zone, cs = 2, outer_cell
            own = owners_list[local_i] if owners_list is not None else -1
            key = (own, zone, math.floor(px / cs), math.floor(py / cs), math.floor(pz / cs))
            buckets.setdefault(key, []).append(local_i)
    else:
        cell_list = np.floor(cur_pos / cell_size).astype(np.int32).tolist()
        if owners_list is not None:
            for local_i, (own, (cx, cy, cz)) in enumerate(zip(owners_list, cell_list)):
                buckets.setdefault((own, 0, cx, cy, cz), []).append(local_i)
        else:
            for local_i, (cx, cy, cz) in enumerate(cell_list):
                buckets.setdefault((-1, 0, cx, cy, cz), []).append(local_i)

    s_norm = np.asarray(slash_normal or (0.6, 0.7, 0.38), dtype=np.float32)
    s_norm /= max(1e-5, float(np.linalg.norm(s_norm)))

    blocks: list[RigidBlock] = []
    overflow_groups: list[np.ndarray] = []
    for b_idx, local_list in enumerate(buckets.values()):
        if len(local_list) == 1:
            first = local_list[0]
            loc = slice(first, first + 1)
        else:
            loc = np.asarray(local_list, dtype=np.intp)
        b_indices = indices[loc]
        if max_blocks is not None and b_idx >= max_blocks:
            overflow_groups.append(b_indices)
            continue
        b_base = base_pos[loc]
        b_cur = cur_pos[loc]
        if len(local_list) == 1:
            centroid = b_cur[0].copy()
            local_pts = np.zeros((1, 3), dtype=np.float32)
            radius_y = 0.35
        else:
            centroid = b_cur.mean(axis=0)
            local_pts = b_cur - centroid
            radius_y = max(0.35, -float(local_pts[:, 1].min()))

        dx = float(centroid[0] - center[0])
        dy = float(centroid[1] - center[1])
        dz = float(centroid[2] - center[2])
        if mode != "shred":
            dist = max(0.35, math.sqrt(dx * dx + dy * dy + dz * dz))
            inv_d = 1.0 / dist
            r_hat = np.array((dx * inv_d, dy * inv_d, dz * inv_d), dtype=np.float32)
        h1 = math.sin(b_idx * 12.9898 + float(centroid[0]) * 78.233) * 43758.5453
        h2 = math.sin(b_idx * 39.3468 + float(centroid[2]) * 11.135) * 24634.6345
        jitter = np.array(
            [(h1 - math.floor(h1)) - 0.5, (h2 - math.floor(h2)) * 0.5, ((h1 + h2) - math.floor(h1 + h2)) - 0.5],
            dtype=np.float32,
        )

        if mode == "blast":
            if ENABLE_GRADED_FRACTURE:
                falloff = max(0.35, 1.0 - 0.58 * (dist / max(1.0, max_dist)))
                mass_scale = 1.0 / (max(1, len(b_indices)) ** 0.28)
                eff_s = strength * falloff * mass_scale
                vel = r_hat * (13.5 * eff_s) + jitter * (3.5 * falloff)
                vel[1] += 7.8 * eff_s
                omega = np.zeros(3, dtype=np.float32) if len(b_indices) >= 2 else (np.array((r_hat[2], 0.0, -r_hat[0]), dtype=np.float32) * (4.4 * eff_s) + jitter * (2.8 * falloff))
            else:
                vel = r_hat * (12.5 * strength) + jitter * 3.5
                vel[1] += 7.5 * strength
                omega = np.zeros(3, dtype=np.float32) if len(b_indices) >= 2 else (np.array((r_hat[2], 0.0, -r_hat[0]), dtype=np.float32) * (4.2 * strength) + jitter * 2.8)
        elif mode == "uproot":
            tangent = np.array([-r_hat[2], 0.0, r_hat[0]], dtype=np.float32)
            vel = (-r_hat * 3.2 + tangent * 9.0) * strength
            vel[1] += 6.2 * strength
            omega = (tangent * 2.5 + np.array([0.8, 3.2, -0.6], np.float32)) * strength
        elif mode == "shred":
            side = 1.0 if (dx * float(s_norm[0]) + dy * float(s_norm[1]) + dz * float(s_norm[2])) >= 0.0 else -1.0
            vel = side * s_norm * (3.6 * strength) + jitter * 0.35
            vel[1] += 0.6 * strength
            # Keep multi-voxel building slabs upright so axis-aligned VEC1 boxes
            # preserve the original building facade silhouette while cleaving/dropping.
            omega = np.zeros(3, dtype=np.float32) if len(b_indices) >= 2 else (s_norm * (side * 2.4 * strength) + jitter * 1.2)
        elif mode == "collapse_shatter":
            # Secondary shatter when a falling building slams into the ground
            vel = r_hat * (5.2 * strength) + jitter * 1.4
            vel[1] = abs(float(vel[1])) * 0.35 + 2.0 * strength
            omega = np.zeros(3, dtype=np.float32) if len(b_indices) >= 2 else (jitter * 3.2)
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
                mass=structural_support_rules.estimate_block_mass(game, b_indices),
            )
        )
    if max_blocks is not None:
        return blocks, overflow_groups
    return blocks



import time as _time

_NEIGHBORS_26 = tuple(
    (dx, dy, dz)
    for dx in (-1, 0, 1)
    for dy in (-1, 0, 1)
    for dz in (-1, 0, 1)
    if dx or dy or dz
)

COLLAPSE_QUEUE_SYNC_THRESHOLD = 4
COLLAPSE_PULSE_BUDGET_MS = 0.0
COLLAPSE_FRAME_BUDGET_MS = 3.5
PARK_FRAME_BUDGET_MS = 2.0
PARK_IDLE_BUDGET_MS = 3.5


class _BuildingSupportGraph:
    """Cached 3.68m cell-connectivity graph for one static non-cohesive vector building."""

    __slots__ = (
        "ids",
        "voxel_y",
        "cell_of_voxel",
        "voxel_order",
        "cell_starts",
        "cell_stops",
        "cell_first_idx",
        "cell_total_counts",
        "neighbors",
        "_csr_adj",
        "cell_min_y",
        "cell_xz",
        "cell_gy",
        "cell_base_grounded",
        "num_cells",
        "grid_shape", "grid_indices", "keys",
        "crater_state",
        "last_live_state",
    )

    _CONNECTIVITY = np.ones((3, 3, 3), dtype=bool)
    _PACKED_OFFSETS_26 = np.asarray(
        [(dx << 34) + (dy << 17) + dz for dx, dy, dz in _NEIGHBORS_26],
        dtype=np.int64,
    )

    def __init__(self, game, b_ids: np.ndarray, ground_fn):
        self.ids = b_ids
        pos = game.rasterizer.positions[b_ids]
        vb = getattr(getattr(game, "collision", None), "vector_buildings", None)
        half_sizes = getattr(vb, "half_sizes", None)
        if half_sizes is not None and len(b_ids) and int(b_ids.max()) < len(half_sizes):
            hs = half_sizes[b_ids]
            voxel_y = np.where(hs > GROUND_ANCHOR_TOLERANCE, pos[:, 1] - hs, pos[:, 1]).astype(np.float32, copy=True)
            cell_step = max(3.68, float(hs.max()) * 2.05)
        else:
            voxel_y = pos[:, 1].astype(np.float32, copy=True)
            cell_step = 3.68
        self.voxel_y = voxel_y
        cells_xyz = np.floor(pos / cell_step).astype(np.int64)
        keys = ((cells_xyz[:, 0] + 32768) << 34) | ((cells_xyz[:, 1] + 32768) << 17) | (cells_xyz[:, 2] + 32768)
        uniq_keys, first_idx, cell_of_voxel, counts = np.unique(
            keys, return_index=True, return_inverse=True, return_counts=True
        )
        k = int(len(uniq_keys))
        self.num_cells = k
        self.cell_of_voxel = cell_of_voxel.astype(np.int32, copy=False)
        self.cell_total_counts = counts.astype(np.int32, copy=False)
        self.cell_first_idx = first_idx

        if not k:
            raise ValueError("empty building graph")
        self.voxel_order = np.argsort(self.cell_of_voxel, kind="stable")
        stops = np.cumsum(counts)
        starts = np.empty(k, dtype=np.intp)
        starts[0] = 0
        if k > 1:
            starts[1:] = stops[:-1]
        self.cell_starts = starts
        self.cell_stops = stops

        lex = np.lexsort((voxel_y, self.cell_of_voxel))
        min_idx = lex[starts]
        self.cell_min_y = tuple(voxel_y[min_idx].tolist())
        self.cell_xz = tuple(zip(pos[min_idx, 0].tolist(), pos[min_idx, 2].tolist()))

        # A compact facade grid can be labelled directly in compiled code.
        # Sparse or long structures must never allocate their whole bounding box.
        self.keys = uniq_keys
        xyz = cells_xyz[first_idx]
        xyz -= xyz.min(axis=0)
        shape = tuple(map(int, xyz.max(axis=0) + 1))
        self.grid_shape = shape if math.prod(shape) <= min(16 * k, 262144) else None
        self.grid_indices = np.ravel_multi_index(xyz.T, shape) if self.grid_shape else None
        self.neighbors = None
        self._csr_adj = None
        self.crater_state = None
        self.cell_gy: tuple[float, ...] = ()
        self.cell_base_grounded: tuple[int, ...] = ()
        self.last_live_state: tuple[bytes, bytes] | None = None
        self.refresh_grounded(game, ground_fn)

    def refresh_grounded(self, game, ground_fn):
        collision = getattr(game, "collision", None)
        craters = tuple(getattr(collision, "terrain_craters", ()))
        if craters == self.crater_state:
            return
        self.crater_state = craters
        self.last_live_state = None
        rubble_n = len(getattr(collision, "rubble_surfaces", ())) if collision is not None else 0
        cell_gy = [0.0] * self.num_cells
        grounded = []
        tol = GROUND_ANCHOR_TOLERANCE
        traces = getattr(collision, "skill_ground_traces", None) if collision is not None else None
        has_traces = traces is not None and bool(getattr(traces, "traces", None) or getattr(traces, "items", None))
        flat_zero = (
            collision is not None
            and getattr(collision, "flat_ground", False)
            and not getattr(collision, "holes", None)
            and not craters
            and rubble_n == 0
            and not has_traces
        )
        if flat_zero:
            for cid, min_y in enumerate(self.cell_min_y):
                if min_y <= tol:
                    grounded.append(cid)
        else:
            shared_key = (craters, rubble_n, getattr(collision, "_rubble_revision", 0))
            if getattr(game, "_shared_gh_key", None) != shared_key:
                game._shared_gh_key = shared_key
                game._shared_gh_cache = {}
            gh_cache = game._shared_gh_cache
            # Compute building footprint base terrain height once; rubble_surfaces
            # never rises more than +2.8m above terrain, so upper floors cannot be grounded.
            terrain_fn = getattr(collision, "terrain_height", None) if collision is not None else None
            if callable(terrain_fn) and self.num_cells > 0:
                x0, z0 = self.cell_xz[0]
                upper_skip_y = float(terrain_fn(x0, z0)) + 4.5 + tol
            else:
                upper_skip_y = float("inf")
            for cid in range(self.num_cells):
                min_y = self.cell_min_y[cid]
                if min_y > upper_skip_y:
                    continue
                cx, cz = self.cell_xz[cid]
                col_key = (round(cx, 1), round(cz, 1))
                gy = gh_cache.get(col_key)
                if gy is None:
                    gy = float(ground_fn(cx, cz))
                    gh_cache[col_key] = gy
                cell_gy[cid] = gy
                if min_y <= gy + tol:
                    grounded.append(cid)
        self.cell_gy = tuple(cell_gy)
        self.cell_base_grounded = tuple(grounded)

    def adjacency(self, cells):
        keys = self.keys
        target = keys[cells, None] + self._PACKED_OFFSETS_26
        idx = np.searchsorted(keys, target)
        valid = (idx < len(keys)) & (keys[np.minimum(idx, len(keys) - 1)] == target)
        rows = [[] for _ in cells]
        row, col = np.nonzero(valid)
        for i, j in zip(row.tolist(), idx[row, col].tolist()):
            rows[i].append(j)
        return dict(zip(cells, rows))

    def connected(self, live, anchors):
        if self.grid_shape:
            grid = np.zeros(self.grid_shape, dtype=bool)
            grid.flat[self.grid_indices] = live
            labels, count = ndimage.label(grid, self._CONNECTIVITY)
            components = labels.ravel()[self.grid_indices]
            grounded = np.zeros(count + 1, dtype=bool)
            grounded[components[anchors]] = True
            return grounded[components]
        if self.neighbors is None:
            self.neighbors = self.adjacency(range(self.num_cells))
        supported = np.zeros(self.num_cells, dtype=bool)
        supported[anchors] = True
        queue = deque(anchors)
        while queue:
            for nb in self.neighbors[queue.popleft()]:
                if live[nb] and not supported[nb]:
                    supported[nb] = True
                    queue.append(nb)
        return supported


class _CohesiveSupportGraph:
    """Cached contact-overlap graph for one cohesive structure (e.g. viaduct)."""

    __slots__ = ("ids", "neighbors", "grounded", "num_nodes", "last_live_key",
                 "_adjacency", "_ground_columns", "_ground_column_index", "_base_bottoms")

    def __init__(self, game, structures, b_ids: np.ndarray):
        self.ids = b_ids
        pos = game.rasterizer.positions[b_ids]
        half = structures.half_sizes[b_ids]
        hy = np.where((pos[:, 1] > -0.35) & (pos[:, 1] < 0.45), half * 0.28, half)
        extents = np.column_stack((half, hy, half))
        # Query unordered candidate pairs once. The largest possible box
        # overlap in any axis bounds the Chebyshev distance of a contact.
        n = len(b_ids)
        self.num_nodes = n
        radius = 2.0 * float(half.max()) + 0.0651
        pairs = cKDTree(pos).query_pairs(radius, p=np.inf, output_type="ndarray")
        i, j = pairs.T
        overlap = extents[i] + extents[j] - np.abs(pos[i] - pos[j])
        contacts = (overlap >= -0.065).all(axis=1) & ((overlap > 0.018).sum(axis=1) >= 2)
        a, b = pairs[contacts].T
        src, dst = np.concatenate((a, b)), np.concatenate((b, a))
        adjacency = csr_matrix((np.ones(len(src), dtype=bool), (src, dst)), shape=(n, n))
        adjacency.sort_indices()
        self._adjacency = adjacency
        # Keep the former ascending neighbour order for deterministic rubble
        # component enumeration (including centroid rounding and block IDs).
        self.neighbors = tuple(map(tuple, adjacency.tolil().rows))
        self._ground_columns, self._ground_column_index = np.unique(
            pos[:, (0, 2)], axis=0, return_inverse=True
        )
        self._base_bottoms = pos[:, 1].astype(np.float64) - hy.astype(np.float64)
        self.grounded = None
        self.last_live_key: bytes | None = None

    def sample_ground(self, game, structures):
        # Ground remains live on first contact, even when the authored
        # topology was warmed before play. Existing craters still count.
        columns = self._ground_columns
        floors = structures.floor_heights_for_columns(columns)
        for row in np.flatnonzero(np.isnan(floors)):
            floors[row] = game.collision.terrain_height(*map(float, columns[row]))
        self.grounded = np.flatnonzero(self._base_bottoms <= floors[self._ground_column_index] + 0.10)

    def unsupported(self, live):
        survivors = np.flatnonzero(live)
        anchors = self.grounded[live[self.grounded]]
        if not len(anchors):
            return survivors.tolist()
        # Drop dead endpoints before labelling so an absent voxel cannot
        # transmit support. Components are only used for reachability; the
        # caller retains its exact existing rubble grouping order.
        count, labels = connected_components(
            self._adjacency[survivors][:, survivors], directed=False
        )
        attached = np.zeros(count, dtype=bool)
        attached[labels[np.searchsorted(survivors, anchors)]] = True
        return survivors[~attached[labels]].tolist()


def _make_cohesive_graph(game, structures, building):
    mask = game._destructible_env_mask
    limit = min(len(mask), len(game.rasterizer.positions))
    ids = building[building < limit]
    ids = ids[mask[ids] & ~game._bonded_mask[ids]]
    return _CohesiveSupportGraph(game, structures, ids) if len(ids) else None


def prepare_cohesive_topology(game):
    """Warm bounded immutable topology during small battle scene loading."""
    structures = game.collision.vector_buildings
    game._cohesive_template_owner = structures
    templates = game._cohesive_topology_templates = {}
    game._cohesive_support_graphs = {}
    # Do not eagerly decompose an imported city or a huge custom asset.
    remaining = 32_000
    for building in structures.bodies:
        if (not 0 < len(building) <= remaining or int(building[0]) not in structures.cohesive_roots
                or structural_support_rules.building_uses_structural_rules(game, building)):
            continue
        graph = _make_cohesive_graph(game, structures, building)
        if graph is not None:
            templates[int(building[0])] = graph
            remaining -= len(building)


def _collapse_cached_cohesive(game, structures, building: np.ndarray, damage_center: np.ndarray, strength: float) -> int:
    if structural_support_rules.building_uses_structural_rules(game, building):
        return structural_support_rules.solve_cohesive_structural_collapse(
            game, structures, building, damage_center, strength
        )
    cache = getattr(game, "_cohesive_support_graphs", None)
    if cache is None:
        cache = {}
        game._cohesive_support_graphs = cache
    bkey = int(building[0])
    graph = cache.get(bkey)
    if graph is None:
        template = (game._cohesive_topology_templates.get(bkey)
                    if getattr(game, "_cohesive_template_owner", None) is structures else None)
        graph = copy(template) if template is not None else _make_cohesive_graph(game, structures, building)
        if graph is None:
            return 0
        graph.sample_ground(game, structures)
        cache[bkey] = graph

    b_ids = graph.ids
    offsets = game.rasterizer.offsets[b_ids]
    live = (
        game.rasterizer.active[b_ids]
        & ~game._destruction_claimed[b_ids]
        & ~(np.abs(offsets) > 0.35).any(axis=1)
    )
    if not live.any():
        return 0
    live_key = live.tobytes()
    if live_key == graph.last_live_key:
        return 0

    n = graph.num_nodes
    nbs_table = graph.neighbors
    unsupported = graph.unsupported(live)
    if not unsupported:
        graph.last_live_key = live_key
        return 0

    unsup_flag = bytearray(n)
    for i in unsupported:
        unsup_flag[i] = 1
    visited = bytearray(n)
    collapsed_blocks: list[RigidBlock] = []
    all_collapsed_idx: list[np.ndarray] = []
    raster_pos = game.rasterizer.positions
    raster_off = game.rasterizer.offsets

    for start_i in unsupported:
        if visited[start_i]:
            continue
        comp = []
        cq = deque([start_i])
        visited[start_i] = 1
        while cq:
            cur = cq.popleft()
            comp.append(cur)
            for nb in nbs_table[cur]:
                if unsup_flag[nb] and not visited[nb]:
                    visited[nb] = 1
                    cq.append(nb)
        if not comp:
            continue
        b_idx = b_ids[np.asarray(comp, dtype=np.intp)]
        b_base = raster_pos[b_idx].astype(np.float32)
        b_cur = b_base + raster_off[b_idx].astype(np.float32)
        centroid = b_cur.mean(axis=0).astype(np.float32)
        local_pts = (b_cur - centroid[None, :]).astype(np.float32)
        radius_y = float(max(0.45, -float(local_pts[:, 1].min())))
        to_x = float(damage_center[0] - centroid[0])
        to_z = float(damage_center[2] - centroid[2])
        h_len = math.hypot(to_x, to_z)
        tip_x, tip_z = (to_x / h_len, to_z / h_len) if h_len > 1e-3 else (1.0, 0.0)
        if len(b_idx) >= 2:
            omega = np.zeros(3, dtype=np.float32)
        else:
            s_val = 0.68 + 0.28 * min(2.0, strength)
            omega = np.array([tip_z * s_val, 0.0, -tip_x * s_val], dtype=np.float32)
        s_vel = 1.8 * min(2.0, strength)
        vel = np.array([tip_x * s_vel, -1.0, tip_z * s_vel], dtype=np.float32)
        collapsed_blocks.append(
            RigidBlock(
                indices=b_idx,
                base_positions=b_base,
                local_pts=local_pts,
                centroid=centroid,
                velocity=vel,
                omega=omega,
                radius_y=radius_y,
                can_shatter=(len(b_idx) >= SECONDARY_SHATTER_MIN_VOXELS),
            )
        )
        all_collapsed_idx.append(b_idx)

    if not collapsed_blocks:
        graph.last_live_key = live_key
        return 0
    merged_idx = all_collapsed_idx[0] if len(all_collapsed_idx) == 1 else np.concatenate(all_collapsed_idx)
    game._destruction_claimed[merged_idx] = True
    if getattr(game, "slash_system", None) is not None and getattr(game.slash_system, "claimed", None) is not None:
        valid_c = merged_idx[merged_idx < len(game.slash_system.claimed)]
        game.slash_system.claimed[valid_c] = True
    live[unsupported] = False
    graph.last_live_key = live.tobytes()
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
    return int(len(merged_idx))


def _collapse_cached_building(game, building: np.ndarray, damage_center: np.ndarray, strength: float) -> int:
    """Fast cached-graph structural collapse for a single non-cohesive vector building."""
    cache = getattr(game, "_building_support_graphs", None)
    if cache is None:
        cache = {}
        game._building_support_graphs = cache

    ground_fn = _ground_height_fn(game)
    bkey = int(building[0])
    graph = cache.get(bkey)
    if graph is None:
        mask = game._destructible_env_mask
        limit = min(len(mask), len(game.rasterizer.positions))
        b_ids = building[building < limit]
        b_ids = b_ids[mask[b_ids] & ~game._bonded_mask[b_ids]]
        if len(b_ids) < 6:
            return 0
        graph = _BuildingSupportGraph(game, b_ids, ground_fn)
        cache[bkey] = graph
    else:
        graph.refresh_grounded(game, ground_fn)

    b_ids = graph.ids
    offsets = game.rasterizer.offsets[b_ids]
    live = (
        game.rasterizer.active[b_ids]
        & ~game._destruction_claimed[b_ids]
        & ~(np.abs(offsets) > 0.35).any(axis=1)
    )
    live_count = int(live.sum())
    if live_count < 6:
        return 0

    k = graph.num_cells
    live_cell_counts = np.bincount(graph.cell_of_voxel[live], minlength=k)
    live_cells_bool = live_cell_counts > 0

    # Exact grounded check: if a ground-band cell lost some voxels, verify at
    # least one remaining live voxel in that cell still sits within ground tolerance.
    tol = GROUND_ANCHOR_TOLERANCE
    total_counts = graph.cell_total_counts
    voxel_order = graph.voxel_order
    cell_starts = graph.cell_starts
    cell_stops = graph.cell_stops
    cell_gy = graph.cell_gy
    voxel_y = graph.voxel_y
    live_grounded = []
    for g in graph.cell_base_grounded:
        cnt = int(live_cell_counts[g])
        if cnt == 0:
            continue
        if cnt == int(total_counts[g]):
            live_grounded.append(g)
        else:
            v_loc = voxel_order[cell_starts[g]:cell_stops[g]]
            v_live = v_loc[live[v_loc]]
            if float(voxel_y[v_live].min()) <= cell_gy[g] + tol:
                live_grounded.append(g)

    live_key = live_cells_bool.tobytes()
    grounded_key = bytes(live_grounded) if k <= 255 else np.asarray(live_grounded, dtype=np.int32).tobytes()
    state_key = (live_key, grounded_key)
    if state_key == graph.last_live_state:
        return 0

    fast_solve = building_collapse_connectivity.solve_building_collapse(graph, live, live_cells_bool, live_grounded)
    collapsed_blocks: list[RigidBlock] = []
    raster_pos = game.rasterizer.positions
    raster_off = game.rasterizer.offsets
    if fast_solve is not None:
        supported, merged_idx, starts, stops = fast_solve
        if len(merged_idx) == 0:
            graph.last_live_state = state_key
            return 0
        sizes = (stops - starts).astype(np.intp, copy=False)
        all_collapsed_idx = [merged_idx[int(s):int(e)] for s, e in zip(starts.tolist(), stops.tolist())]
    else:
        supported = graph.connected(live_cells_bool, live_grounded)
        unsupported = np.flatnonzero(live_cells_bool & ~supported).tolist()
        if not unsupported:
            graph.last_live_state = state_key
            return 0
        if len(unsupported) > 1:
            first_idx = graph.cell_first_idx
            unsupported.sort(key=lambda cid: int(first_idx[cid]))

        # Retain the original BFS member order for impact splits and centroids.
        nbs_table = graph.neighbors or graph.adjacency(unsupported)
        unsup_flag = bytearray(k)
        for cid in unsupported:
            unsup_flag[cid] = 1
        visited = bytearray(k)
        all_collapsed_idx = []

        for start_cid in unsupported:
            if visited[start_cid]:
                continue
            component = []
            cq = deque([start_cid])
            visited[start_cid] = 1
            while cq:
                cur = cq.popleft()
                begin, end = cell_starts[cur], cell_stops[cur]
                if end == begin + 1:
                    component.append(int(b_ids[voxel_order[begin]]))
                else:
                    loc = voxel_order[begin:end]
                    component.extend(b_ids[loc[live[loc]]].tolist())
                for nb in nbs_table[cur]:
                    if unsup_flag[nb] and not visited[nb]:
                        visited[nb] = 1
                        cq.append(nb)
            all_collapsed_idx.append(np.asarray(component, dtype=np.intp))

        # Gather once for all fragments. Preserve BFS order and float32 addition
        # order, since both affect subsequent contact and fracture decisions.
        merged_idx = np.concatenate(all_collapsed_idx)
        sizes = np.fromiter(map(len, all_collapsed_idx), dtype=np.intp)
        stops = np.cumsum(sizes)
        starts = stops - sizes
    group = np.repeat(np.arange(len(sizes)), sizes)
    base = np.asarray(raster_pos[merged_idx], dtype=np.float32)
    current = base + np.asarray(raster_off[merged_idx], dtype=np.float32)
    centers = np.zeros((len(sizes), 3), dtype=np.float32)
    np.add.at(centers, group, current)
    centers /= sizes[:, None]
    local = current - centers[group]
    radii = np.maximum(0.45, -np.minimum.reduceat(local[:, 1], starts))
    tips = (damage_center - centers)[:, [0, 2]].astype(np.float64)
    lengths = np.hypot(tips[:, 0], tips[:, 1])
    tips[lengths <= 1e-3] = (1., 0.)
    tips /= np.where(lengths > 1e-3, lengths, 1.)[:, None]
    velocities = np.full_like(centers, -1.)
    velocities[:, [0, 2]] = tips * (1.8 * min(2.0, strength))
    spin = np.zeros_like(centers)
    single = sizes == 1
    angular_speed = 0.68 + 0.28 * min(2.0, strength)
    spin[single, 0] = tips[single, 1] * angular_speed
    spin[single, 2] = -tips[single, 0] * angular_speed
    for i, ids in enumerate(all_collapsed_idx):
        sl = slice(starts[i], stops[i])
        collapsed_blocks.append(RigidBlock(
            ids, base[sl], local[sl], centers[i], velocities[i], spin[i], float(radii[i]),
            can_shatter=len(ids) >= SECONDARY_SHATTER_MIN_VOXELS,
        ))

    game._destruction_claimed[merged_idx] = True
    if getattr(game, "slash_system", None) is not None and getattr(game.slash_system, "claimed", None) is not None:
        valid_c = merged_idx[merged_idx < len(game.slash_system.claimed)]
        game.slash_system.claimed[valid_c] = True

    graph.last_live_state = (bytes(supported), grounded_key)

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
    return int(len(merged_idx))


def drain_collapse_queue(game, *, budget_ms: float = COLLAPSE_FRAME_BUDGET_MS) -> int:
    """Process queued structural collapse tasks deterministically within a time budget."""
    queue = getattr(game, "_pending_collapse_queue", None)
    if not queue or game.rasterizer is None:
        return 0
    structures = getattr(getattr(game, "collision", None), "vector_buildings", None)
    cohesive_roots = getattr(structures, "cohesive_roots", ()) if structures is not None else ()
    cur_step = int(getattr(game, "_collapse_step_counter", 0))
    cur_elapsed = float(getattr(game, "elapsed", 0.0))
    cur_gen = int(getattr(game, "_collapse_generation", 0))
    cur_struct_id = id(structures) if structures is not None else 0
    deadline = _time.perf_counter() + (budget_ms * 0.001)
    detached_total = 0
    processed = 0
    while queue:
        bkey, task = next(iter(queue.items()))
        del queue[bkey]
        body, damage_center, damage_radius, strength, enq_step, enq_elapsed, enq_gen, enq_struct_id = task
        if enq_gen != cur_gen or enq_struct_id != cur_struct_id:
            continue
        if len(body) and int(body[0]) in cohesive_roots and structures is not None:
            detached = _collapse_cached_cohesive(game, structures, body, damage_center, strength)
        else:
            detached = _collapse_cached_building(game, body, damage_center, strength)
        if detached > 0:
            delay_frames = max(0, cur_step - enq_step)
            delay_s = max(0.0, cur_elapsed - enq_elapsed)
            if delay_frames > int(getattr(game, "_max_collapse_delay_frames", 0)):
                game._max_collapse_delay_frames = delay_frames
            if delay_s > float(getattr(game, "_max_collapse_delay_s", 0.0)):
                game._max_collapse_delay_s = delay_s
            detached_total += detached
        processed += 1
        if processed >= 1 and _time.perf_counter() >= deadline:
            break
    return detached_total


def _trigger_structural_collapse(
    game, damage_center: np.ndarray, damage_radius: float, strength: float = 1.0,
    *, structure_hits=None, building=None,
) -> int:
    """Detach truly unsupported structure, including a tall building's actual roof."""
    _ensure_state(game)
    if game.rasterizer is None:
        return 0
    structures = getattr(getattr(game, "collision", None), "vector_buildings", None)
    if structures is not None and building is None and structure_hits is not None:
        # Use explicit compiled ownership, not a cylinder shared with nearby
        # towers. A scar on a low facade can affect the actual top 80 m up.
        affected = list(structures.affected_buildings(structure_hits))
        if not affected:
            return 0
        cohesive_roots = getattr(structures, "cohesive_roots", ())
        if len(affected) <= COLLAPSE_QUEUE_SYNC_THRESHOLD and not getattr(game, "_pending_collapse_queue", None):
            total = 0
            for body in affected:
                if len(body) and int(body[0]) in cohesive_roots:
                    total += _collapse_cached_cohesive(game, structures, body, damage_center, strength)
                else:
                    total += _collapse_cached_building(game, body, damage_center, strength)
            return total
        queue = getattr(game, "_pending_collapse_queue", None)
        if queue is None:
            queue = {}
            game._pending_collapse_queue = queue
        cur_step = int(getattr(game, "_collapse_step_counter", 0))
        cur_elapsed = float(getattr(game, "elapsed", 0.0))
        cur_gen = int(getattr(game, "_collapse_generation", 0))
        cur_struct_id = id(structures)
        dc_copy = np.asarray(damage_center, dtype=np.float32).copy()
        for body in affected:
            if not len(body):
                continue
            bkey = int(body[0])
            existing = queue.get(bkey)
            if existing is not None and existing[6] == cur_gen and existing[7] == cur_struct_id:
                # Merge duplicate building task while preserving earliest enqueue timestamp.
                queue[bkey] = (
                    body, dc_copy, float(damage_radius), max(existing[3], float(strength)),
                    existing[4], existing[5], cur_gen, cur_struct_id,
                )
            else:
                queue[bkey] = (
                    body, dc_copy, float(damage_radius), float(strength),
                    cur_step, cur_elapsed, cur_gen, cur_struct_id,
                )
        if COLLAPSE_PULSE_BUDGET_MS <= 0.0:
            return 0
        return drain_collapse_queue(game, budget_ms=COLLAPSE_PULSE_BUDGET_MS)

    scan_r = max(4.5, float(damage_radius) * 1.45)
    cand = (_query_cells(game, damage_center, scan_r, extra_up=26.0)
            if building is None else building)
    if not len(cand):
        return 0
    mask = game._destructible_env_mask
    limit = min(len(mask), len(game.rasterizer.positions))
    cand = cand[cand < limit]
    cand = cand[mask[cand] & ~game._bonded_mask[cand] & game.rasterizer.active[cand] & ~game._destruction_claimed[cand]]
    if not len(cand):
        return 0

    offsets = game.rasterizer.offsets[cand]
    pos = game.rasterizer.positions[cand] + offsets
    if building is None:
        in_col = np.hypot(pos[:, 0] - damage_center[0], pos[:, 2] - damage_center[2]) <= scan_r
    else:
        in_col = ~(np.abs(offsets) > 0.35).any(axis=1)
    cand, pos = cand[in_col], pos[in_col]
    cohesive = building is not None and int(building[0]) in getattr(structures, "cohesive_roots", ())
    if not len(cand) or (len(cand) < 6 and not cohesive):
        return 0

    ground_fn = _ground_height_fn(game)
    # Quantize remaining intact voxels into 3D coarse support cells
    # Web facade blocks are drawn at 3.68 m, and spacing is about
    # 3.4–3.6 m. A 2.2 m grid falsely disconnected the undamaged shell.
    cell_size = SUPPORT_CELL_SIZE if building is None else 3.68
    cells_xyz = np.floor(pos / cell_size).astype(np.int32)
    if cohesive:
        # Viaduct treads have individually measured widths, so bucketing
        # their centers on the facade grid would invent/wipe connections.
        cells_xyz = np.column_stack((np.arange(len(cand)), np.zeros((len(cand), 2), dtype=int)))
        half = structures.half_sizes[cand]
        hy = np.where((pos[:,1] > -.35) & (pos[:,1] < .45), half*.28, half)
        extents = np.column_stack((half, hy, half))
        overlap = extents[:, None, :] + extents[None, :, :] - np.abs(pos[:, None, :] - pos[None, :, :])
        contacts = ((overlap >= -.065).all(axis=-1)
                    & ((overlap > .018).sum(axis=-1) >= 2))
        np.fill_diagonal(contacts, False)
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

    # Identify grounded load-bearing anchor cells (touching ground or boundary of scan column)
    grounded: set[tuple[int, int, int]] = set()
    for key, min_y in cell_min_y.items():
        cx, cz = cell_center_xz[key]
        if cohesive:
            floor = structures.floor_height(cx, cz)
            if floor is None:
                floor = game.collision.terrain_height(cx, cz)
            if min_y - hy[key[0]] <= floor + .10:
                grounded.add(key)
            continue
        gy = float(ground_fn(cx, cz))
        if min_y <= gy + GROUND_ANCHOR_TOLERANCE:
            grounded.add(key)
        elif building is None and math.hypot(cx - float(damage_center[0]), cz - float(damage_center[2])) >= scan_r * 0.88:
            # Connected to intact structure outside our local scan cylinder
            grounded.add(key)

    # 6-connected BFS from grounded anchors to find all structurally supported cells
    supported = set(grounded)
    queue = deque(grounded)
    neighbors = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
    if building is not None:
        neighbors = tuple((dx, dy, dz) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                          for dz in (-1, 0, 1) if dx or dy or dz)
    def adjacent(key):
        if cohesive:
            return ((int(i), 0, 0) for i in np.flatnonzero(contacts[key[0]]))
        x, y, z = key
        return ((x+dx, y+dy, z+dz) for dx, dy, dz in neighbors)

    while queue:
        for nb in adjacent(queue.popleft()):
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
    max_indices = MAX_COLLAPSE_INDICES if building is None else len(cand)

    for start_cell in unsupported:
        if start_cell in visited or total_count >= max_indices:
            continue
        comp_locals: list[int] = []
        q = deque([start_cell])
        visited.add(start_cell)
        while q:
            cur = q.popleft()
            comp_locals.extend(cell_members[cur])
            for nb in adjacent(cur):
                if nb in unsup_set and nb not in visited:
                    visited.add(nb)
                    q.append(nb)

        if not comp_locals:
            continue
        loc = np.asarray(comp_locals[: max(1, max_indices - total_count)], dtype=np.intp)
        b_idx = cand[loc]
        b_base = game.rasterizer.positions[b_idx].astype(np.float32)
        b_cur = b_base + game.rasterizer.offsets[b_idx].astype(np.float32)
        centroid = b_cur.mean(axis=0).astype(np.float32)
        local_pts = (b_cur - centroid[None, :]).astype(np.float32)
        radius_y = float(max(0.45, -float(local_pts[:, 1].min())))

        # Physical toppling torque: tip toward the damaged/cut side!
        to_damage = damage_center - centroid
        horiz_dir = np.array([to_damage[0], 0.0, to_damage[2]], dtype=np.float32)
        h_len = float(np.linalg.norm(horiz_dir))
        if h_len > 1e-3:
            tip_dir = horiz_dir / h_len
        else:
            tip_dir = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        # Keep multi-voxel collapsing building super-blocks upright in VEC1 so
        # axis-aligned voxels retain the original building geometry while dropping.
        if len(b_idx) >= 2:
            omega = np.zeros(3, dtype=np.float32)
        else:
            tip_axis = np.cross(np.array([0.0, 1.0, 0.0], np.float32), tip_dir)
            omega = tip_axis * (0.68 + 0.28 * min(2.0, strength))
        vel = tip_dir * (1.8 * min(2.0, strength)) + np.array([0.0, -1.0, 0.0], np.float32)

        collapsed_blocks.append(
            RigidBlock(
                indices=b_idx,
                base_positions=b_base,
                local_pts=local_pts,
                centroid=centroid,
                velocity=vel.astype(np.float32),
                omega=omega.astype(np.float32),
                radius_y=radius_y,
                can_shatter=(len(b_idx) >= SECONDARY_SHATTER_MIN_VOXELS),
            )
        )
        all_collapsed_idx.append(b_idx)
        total_count += len(b_idx)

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
    return int(len(merged_idx))


def _rotate_local_pts(local_pts: np.ndarray, omega: np.ndarray, dt: float) -> np.ndarray:
    ox, oy, oz = float(omega[0]), float(omega[1]), float(omega[2])
    speed = math.sqrt(ox * ox + oy * oy + oz * oz)
    angle = speed * dt
    if angle < 1e-4:
        return local_pts
    inv = 1.0 / speed
    ax, ay, az = ox * inv, oy * inv, oz * inv
    c, s = math.cos(angle), math.sin(angle)
    t = 1.0 - c
    rot_t = np.array((
        (t * ax * ax + c,      t * ax * ay + s * az, t * ax * az - s * ay),
        (t * ax * ay - s * az, t * ay * ay + c,      t * ay * az + s * ax),
        (t * ax * az + s * ay, t * ay * az - s * ax, t * az * az + c),
    ), dtype=np.float32)
    return local_pts @ rot_t



MIN_PULVERIZE_VOXELS = 14


def _remove_block_support(game, blk: RigidBlock):
    support = getattr(game, "_structural_support", None)
    if support is not None and support.remove(blk):
        game._structural_support_dirty.append(_block_bounds(blk))
    collision = getattr(game, "collision", None)
    if collision is not None and blk.support is not None:
        surfaces = getattr(collision, "rubble_surfaces", ())
        for i, surface in enumerate(surfaces):
            if surface is blk.support:
                del surfaces[i]
                if hasattr(collision, "invalidate_rubble_grid"):
                    collision.invalidate_rubble_grid()
                break
    blk.support = None


def _add_block_support(game, blk: RigidBlock, points, ground_fn):
    collision = getattr(game, "collision", None)
    if collision is None or not hasattr(collision, "add_rubble_surface") or not len(points):
        return
    if len(points) == 1:
        min_x, top_y, min_z = map(float, points[0])
        max_x, max_z = min_x, min_z
    else:
        min_x, _, min_z = points.min(axis=0).tolist()
        max_x, top_y, max_z = points.max(axis=0).tolist()
    base_g = float(ground_fn(float(blk.centroid[0]), float(blk.centroid[2])))
    top_y = min(top_y, base_g + 2.8)
    collision.add_rubble_surface(min_x, max_x, min_z, max_z, top_y)
    surfaces = getattr(collision, "rubble_surfaces", ())
    blk.support = surfaces[-1] if surfaces else None


def _settle_block(game, blk: RigidBlock, ground_fn):
    blk.settled = True
    blk.velocity[:] = 0.0
    blk.omega[:] = 0.0
    blk._xz_bounds = _block_bounds(blk)
    points = blk.centroid[None, :] + blk.local_pts
    _add_block_support(game, blk, points, ground_fn)
    collision = getattr(game, "collision", None)
    if len(blk.indices) and getattr(collision, "vector_buildings", None) is not None:
        # Keep material ownership after this block leaves the active physics
        # budget. Authored vector IDs bound the number of settled records.
        game._settled_debris[int(blk.indices[0])] = blk
        support = getattr(game, "_structural_support", None)
        if support is not None:
            support.add(blk, points)


def _structural_index(game):
    field = getattr(getattr(game, "collision", None), "vector_buildings", None)
    if field is None:
        return None
    if getattr(game, "_structural_support", None) is None:
        game._structural_support_dirty = []
        game._structural_support = DebrisSupport(game)
    return game._structural_support


def _block_bounds(blk):
    cx, cz = float(blk.centroid[0]), float(blk.centroid[2])
    lp = blk.local_pts
    if len(lp) == 1:
        x, z = cx + float(lp[0, 0]), cz + float(lp[0, 2])
        return x - 4., z - 4., x + 4., z + 4.
    return (
        cx + float(lp[:, 0].min()) - 4.0,
        cz + float(lp[:, 2].min()) - 4.0,
        cx + float(lp[:, 0].max()) + 4.0,
        cz + float(lp[:, 2].max()) + 4.0,
    )


def _wake_unsupported_rubble(game, support):
    dirty = game._structural_support_dirty
    if not dirty:
        return
    game._structural_support_dirty = []
    ux0 = min(d[0] for d in dirty)
    uz0 = min(d[1] for d in dirty)
    ux1 = max(d[2] for d in dirty)
    uz1 = max(d[3] for d in dirty)
    waking = []
    for key, blk in tuple(game._settled_debris.items()):
        if not support.managed(blk):
            continue
        bounds = getattr(blk, "_xz_bounds", None)
        if bounds is None:
            bounds = _block_bounds(blk)
            blk._xz_bounds = bounds
        bx0, bz0, bx1, bz1 = bounds
        if bx0 > ux1 or bx1 < ux0 or bz0 > uz1 or bz1 < uz0:
            continue
        overlaps = False
        for dx0, dz0, dx1, dz1 in dirty:
            if bx0 <= dx1 and bx1 >= dx0 and bz0 <= dz1 and bz1 >= dz0:
                overlaps = True
                break
        if not overlaps:
            continue
        pose = blk.centroid[None, :] + blk.local_pts
        if support.correction(blk, pose, pose, drop=True) >= -.12:
            continue
        del game._settled_debris[key]
        blk._xz_bounds = None
        _remove_block_support(game, blk)
        blk.settled = False
        waking.append(blk)
    if waking:
        identities = {id(blk) for blk in waking}
        for chunk in game.debris_chunks:
            chunk.blocks = [blk for blk in chunk.blocks if id(blk) not in identities]
        game.debris_chunks = [chunk for chunk in game.debris_chunks if chunk.blocks]
        idx = np.concatenate([blk.indices for blk in waking])
        _push(game, DebrisChunk(idx, waking, 2.0, "bonded", (0., 0., 0.)))


def _publish_block_pose(game, blk):
    if len(blk.indices) == 1:
        game.rasterizer.offsets[blk.indices[0]] = blk.centroid + blk.local_pts[0] - blk.base_positions[0]
    else:
        points = blk.centroid[None, :] + blk.local_pts
        game.rasterizer.offsets[blk.indices] = points - blk.base_positions


def _park_structural_block(game, blk, support, ground_fn):
    """Budget eviction retires dynamics, never deletes structural material."""
    if getattr(blk, "_pressure_panel", False):
        # Preserve a bounded part of the existing outward impulse in the
        # cheap landing approximation. A purely vertical snap re-stacks
        # every panel on its original footprint, recreating an intact wall.
        vx, vz = float(blk.velocity[0]), float(blk.velocity[2])
        drift = min(.9, 26. / max(.01, math.hypot(vx, vz)))
        blk.centroid[0] += vx * drift
        blk.centroid[2] += vz * drift
    ox, oy, oz = float(blk.omega[0]), float(blk.omega[1]), float(blk.omega[2])
    if len(blk.indices) == 1 and not blk.local_pts.any() and hasattr(support, "correction_single"):
        blk.centroid[1] += support.correction_single(blk, float(blk.centroid[1]), drop=True)
    elif (ox * ox + oy * oy + oz * oz) <= 1e-8 and hasattr(support, "correction_static"):
        blk.centroid[1] += support.correction_static(blk, float(blk.centroid[1]), blk.centroid, drop=True)
    else:
        before = blk.centroid[None, :] + blk.local_pts
        blk.centroid[1] += support.correction(blk, before, before, drop=True)
    _publish_block_pose(game, blk)
    _settle_block(game, blk, ground_fn)


def _split_structural_block(game, blk, impulse, direction=None):
    """Reuse the real source vector IDs; a fragment never turns into dust."""
    points = blk.centroid[None, :] + blk.local_pts
    groups = split_indices(points)
    blocks = []
    for members in groups:
        new_points = points[members]
        centroid = new_points.mean(axis=0)
        away = centroid - blk.centroid
        dl = max(.01, float(np.linalg.norm(away)))
        # The initial separation is velocity, not teleporting geometry. A
        # floor impact gets a small bounce; siblings start at the old pose.
        impulse_vec = away * (min(3.5, impulse) / dl)
        impulse_vec[1] = max(0.7, abs(float(impulse_vec[1])) *.35)
        if direction is not None:
            impulse_vec += direction * min(2.2, impulse)
        relative = new_points - centroid
        child = RigidBlock(
            blk.indices[members], blk.base_positions[members], relative, centroid,
            (blk.velocity * .22 + impulse_vec).astype(np.float32),
            blk.omega.copy() * .7, float(max(.35, -relative[:, 1].min())),
            fracture_stage=blk.fracture_stage + 1,
        )
        blocks.append(child)
    return blocks


def _sync_restored_rubble(game):
    if not game._settled_debris or not getattr(game, "restore_waves", None):
        return
    for key, blk in tuple(game._settled_debris.items()):
        kept = game._destruction_claimed[blk.indices]
        if kept.all():
            continue
        _remove_block_support(game, blk)
        del game._settled_debris[key]
        if kept.any():
            idx = blk.indices[kept]
            points = game.rasterizer.positions[idx] + game.rasterizer.offsets[idx]
            # Do not mutate a block still referenced by an updating chunk.
            centroid = points.mean(axis=0)
            remaining = RigidBlock(
                idx, blk.base_positions[kept], points - centroid, centroid,
                blk.velocity.copy(), blk.omega.copy(), blk.radius_y,
                settled=True, fracture_stage=blk.fracture_stage,
            )
            _add_block_support(game, remaining, points, _ground_height_fn(game))
            game._settled_debris[int(idx[0])] = remaining
            support = getattr(game, "_structural_support", None)
            if support is not None:
                support.add(remaining, positions=points)


def _vaporize_block(game, blk: RigidBlock):
    """Turn a devoured or pulverized rigid debris block into invisible dust (frees rasterizer & physics, still 100% restorable)."""
    if game.rasterizer is not None and len(blk.indices):
        valid = blk.indices[blk.indices < len(game.rasterizer.active)]
        if len(valid):
            game.rasterizer.active[valid] = False
            game.erased_env_indexes.update(int(i) for i in valid)
    if len(blk.indices):
        game._settled_debris.pop(int(blk.indices[0]), None)
    _remove_block_support(game, blk)
    blk.settled = True
    blk.velocity[:] = 0.0
    blk.omega[:] = 0.0


def _shrine_recut_settled(game, field, blk, selected):
    """Thin a settled block without moving any of its surviving vectors."""
    ids = blk.indices[selected]
    field.record_cut(game, ids, material_classifier=classify_material)
    field.record_dust(game, ids)
    game.rasterizer.active[ids] = False
    game.erased_env_indexes.update(ids.tolist())
    _remove_block_support(game, blk)
    del game._settled_debris[int(blk.indices[0])]
    # Replace the record instead of mutating it: a chunk can still reference
    # the old settled block. That reference is pruned by the regular pass.
    keep = np.ones(len(blk.indices), dtype=bool)
    keep[selected] = False
    local = blk.local_pts[keep]
    remaining = RigidBlock(
        blk.indices[keep], blk.base_positions[keep], local, blk.centroid.copy(),
        blk.velocity.copy(), blk.omega.copy(), float(max(.35, -local[:, 1].min())),
        settled=True, fracture_stage=blk.fracture_stage,
    )
    _settle_block(game, remaining, _ground_height_fn(game))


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
    if hasattr(collision, "invalidate_rubble_grid"):
        collision.invalidate_rubble_grid()


def _process_existing_debris_interaction(game, mode: str, center: np.ndarray, radius: float, strength: float, domain_field=None, inner_radius: float = 0.0, *, wave_token=None) -> int:
    """Universal debris cleanup rules for ALL skills:
    - Gravity / Singularity / Erasure (uproot with strength>=1.05, or erase): devours existing rigid debris blocks!
    - Ordinary structural impacts split substantial pieces; only explicit
      erasure/singularity removes retained building material.
    - Non-structural legacy effects retain their short dust lifecycle.
    """
    pending_park = getattr(game, "_pending_park_queue", None)
    if not game.debris_chunks and not game._settled_debris and not pending_park:
        return 0
    _sync_restored_rubble(game)
    devoured_voxels = 0
    r = float(radius)
    is_devour = (mode == "erase") or (mode == "uproot" and float(strength) >= 1.05)
    is_shred = mode in ("shred", "blast")
    if not (is_devour or is_shred):
        return 0
    if is_devour and pending_park:
        drain_park_queue(game, budget_ms=1e6)

    vector_collision = getattr(getattr(game, "collision", None), "vector_buildings", None)
    if is_devour and vector_collision is None:
        _prune_rubble_surfaces_near(game, center, r * 0.95)

    replaced = set()
    fragments = []

    max_split_dist = (r * (1.0 - 1.25 / float(strength)) / 0.65) if (is_shred and not is_devour and r > 0.0 and float(strength) >= 1.25) else -1.0
    cx0, cy0, cz0 = float(center[0]), float(center[1]), float(center[2])
    inner_r = float(inner_radius)

    # In a district-scale cutting field, already detached city slabs are
    # still real targets on the next pulse. Ordinary explosions, parking
    # pressure and the legacy 42-unit arena never grant this ability.
    recut = set()
    if domain_field is not None and domain_field.wide_area and mode == "shred":
        candidates = list(game._settled_debris.values())
        candidates.extend(b for ch in game.debris_chunks for b in ch.blocks if not b.settled)
        candidates.extend(pending_park or ())
        # Group by original body before spending the budget. Collapse jobs
        # may fracture one body into different numbers of shards; scoring
        # each shard independently would make erasure depend on queue timing.
        by_body = {}
        for b in candidates:
            if b.assembly is not None or vector_collision is None:
                continue
            owner = int(vector_collision.owner[b.indices[0]])
            if owner >= 0:
                by_body.setdefault(owner, []).append(b)
        budget = remaining = 4 * MAX_INDICES_PER_CAST
        for owner in sorted(by_body):
            if not remaining:
                break
            group = by_body[owner]
            size = sum(len(b.indices) for b in group)
            if remaining < size <= budget:
                # It can fit as a whole on another pulse.
                continue
            # Evaluate all samples of this owner as one vectorized batch.
            # Keep each slice attached to its actual rigid block; outside
            # siblings must not veto cuts to material within the field.
            points = np.concatenate([b.local_pts + b.centroid for b in group])
            eligible = domain_field.inside(points)
            wholly_inside = eligible.all()
            if wholly_inside and size <= remaining:
                recut.update(id(b) for b in group)
                remaining -= size
                continue
            # Do not subdivide a body straddling a rival shell.
            if not wholly_inside and (domain_field.excluded or not eligible.any()):
                continue
            starts = np.cumsum(np.fromiter((len(b.indices) for b in group), dtype=np.intp))
            first = np.r_[0, starts[:-1]]
            for i in sorted(range(len(group)), key=lambda j: int(group[j].indices[0])):
                if not remaining:
                    break
                blk = group[i]
                count = len(blk.indices)
                inside = eligible[first[i]:starts[i]]
                if count <= remaining and (wholly_inside or inside.all()):
                    recut.add(id(blk))
                    remaining -= count
                    continue
                if game._settled_debris.get(int(blk.indices[0])) is blk:
                    selected = np.flatnonzero(inside)[:remaining]
                    if len(selected):
                        _shrine_recut_settled(game, domain_field, blk, selected)
                        devoured_voxels += len(selected)
                        remaining -= len(selected)

    if recut and pending_park:
        for blk in pending_park:
            if id(blk) in recut:
                domain_field.record_cut(game, blk.indices, material_classifier=classify_material)
                domain_field.record_dust(game, blk.indices)
                _vaporize_block(game, blk)
                devoured_voxels += len(blk.indices)
        game._pending_park_queue = deque(b for b in pending_park if id(b) not in recut)

    def removes(blk):
        if wave_token is not None and getattr(blk, "_pressure_panel", None) is wave_token:
            return False  # Never split the same wave's newly displaced panels again.
        if id(blk) in recut:
            return True
        if getattr(blk, "assembly", None) is not None:
            return False  # Explicit connections, not the legacy two-hit dust rule.
        dx_c = float(blk.centroid[0]) - cx0
        dy_c = float(blk.centroid[1]) - cy0
        dz_c = float(blk.centroid[2]) - cz0
        dist = math.sqrt(dx_c * dx_c + dy_c * dy_c + dz_c * dz_c)
        cached_m = getattr(blk, "_support_managed", None)
        if cached_m is not None:
            structural = cached_m
        else:
            structural = vector_collision is not None and bool(vector_collision.solid[blk.indices].all())
            blk._support_managed = structural
        if structural:
            # Large Shrine pulses can drop entire towers. Bound repeat
            # splits of fallen slabs so they cannot crowd out fresh cuts.
            if domain_field is not None and domain_field.wide_area:
                return False
            if is_shred and (len(blk.indices) < 4 or max_split_dist < 0.0):
                return False
            # Conservatively enclose every voxel box, even on long collapsed slabs.
            bound_r = getattr(blk, "_bound_r", None)
            if bound_r is None:
                lp = blk.local_pts
                bound_r = math.sqrt(float(np.max(np.einsum("ij,ij->i", lp, lp))))
                bound_r += math.sqrt(3.) * float(vector_collision.half_sizes[blk.indices].max())
                blk._bound_r = bound_r
            if dist - bound_r > (min(r, max_split_dist) if is_shred else r) + 1e-4:
                return False
            if inner_r > 0.0 and dist + bound_r < inner_r - 1e-4:
                return False
            points = blk.centroid[None, :] + blk.local_pts
            half = vector_collision.half_sizes[blk.indices]
            half_y = np.where((points[:, 1] > -.35) & (points[:, 1] < .45), half*.28, half)
            box_half = np.column_stack((half, half_y, half))
            dist = float(np.linalg.norm(np.maximum(0., np.abs(points-center) - box_half), axis=1).min())
        if dist > r or (inner_r > 0.0 and not structural and dist < inner_r):
            return False
        if domain_field is not None:
            points = game.rasterizer.positions[blk.indices] + game.rasterizer.offsets[blk.indices]
            # A rigid block straddling a barrier is not wholly pulverized
            # because its pivot happens to be outside the contested lens.
            if not domain_field.inside(points).all():
                return False
        if is_devour and (mode == "erase" or dist <= r * 0.85):
            return True
        if is_shred:
            if structural:
                local_impulse = float(strength) * (1. - .65 * dist / r) if r > 0. else 0.
                if local_impulse >= 1.25:
                    outward = blk.centroid - center
                    outward /= max(.1, float(np.linalg.norm(outward)))
                    children = _split_structural_block(game, blk, local_impulse, outward)
                    if children:
                        if domain_field is not None:
                            domain_field.record_cut(game, blk.indices, material_classifier=classify_material)
                        replaced.add(id(blk))
                        fragments.extend(children)
                        game._settled_debris.pop(int(blk.indices[0]), None)
                        _remove_block_support(game, blk)
                return False
            blk.fracture_stage += 1
            return blk.fracture_stage >= 2 or len(blk.indices) <= MIN_PULVERIZE_VOXELS
        return False

    settled = tuple(game._settled_debris.values())
    for blk in settled:
        if removes(blk):
            if domain_field is not None:
                domain_field.record_cut(game, blk.indices, material_classifier=classify_material)
                domain_field.record_dust(game, blk.indices)
            _vaporize_block(game, blk)
            devoured_voxels += len(blk.indices)

    for chunk in game.debris_chunks:
        remaining_blocks = []
        for blk in chunk.blocks:
            if blk.settled and vector_collision is not None:
                # Settled blocks may remain in a moving chunk but are
                # tested once, through the stationary ledger above.
                if int(blk.indices[0]) in game._settled_debris and id(blk) not in replaced:
                    remaining_blocks.append(blk)
            elif removes(blk):
                if domain_field is not None:
                    domain_field.record_cut(game, blk.indices, material_classifier=classify_material)
                    domain_field.record_dust(game, blk.indices)
                _vaporize_block(game, blk)
                devoured_voxels += len(blk.indices)
            else:
                if id(blk) not in replaced:
                    remaining_blocks.append(blk)
        chunk.blocks = remaining_blocks
    game.debris_chunks = [ch for ch in game.debris_chunks if ch.blocks]
    if fragments:
        idx = np.concatenate([blk.indices for blk in fragments])
        _push(game, DebrisChunk(idx, fragments, 2.0, "blast", tuple(map(float, center))))
    if devoured_voxels and is_shred and vector_collision is None:
        _prune_rubble_surfaces_near(game, center, r * 0.75)
    if domain_field is not None:
        domain_field.pulverized += devoured_voxels
    return devoured_voxels

def drain_park_queue(game, *, budget_ms: float = PARK_FRAME_BUDGET_MS) -> int:
    """Settle evicted structural blocks within a per-frame time budget."""
    queue = getattr(game, "_pending_park_queue", None)
    if not queue or game.rasterizer is None:
        return 0
    support = _structural_index(game)
    if support is None:
        queue.clear()
        return 0
    ground_fn = _ground_height_fn(game)
    deadline = _time.perf_counter() + (budget_ms * 0.001)
    parked = 0
    while queue:
        blk = queue.popleft()
        if blk.settled:
            continue
        _park_structural_block(game, blk, support, ground_fn)
        parked += 1
        if parked >= 1 and _time.perf_counter() >= deadline:
            break
    return parked


def _push(game, chunk: DebrisChunk):
    _ensure_state(game)
    if chunk.mode == "collapse":
        _battle_mats.apply_collapse_fracture_surface(game, chunk.indices)
    web_buildings = getattr(getattr(game, "collision", None), "vector_buildings", None)

    support = None
    park_queue = getattr(game, "_pending_park_queue", None)
    if park_queue is None:
        park_queue = deque()
        game._pending_park_queue = park_queue

    ground_fn = None

    def park_or_remove(block):
        nonlocal support, ground_fn
        if support is None:
            support = _structural_index(game)
        if support.managed(block):
            if getattr(block, "assembly", None) is not None:
                if ground_fn is None:
                    ground_fn = _ground_height_fn(game)
                _park_structural_block(game, block, support, ground_fn)
            else:
                park_queue.append(block)
        else:
            _vaporize_block(game, block)

    def retire(old):
        if web_buildings is not None:
            # A gameplay budget can simplify an airborne block's
            # motion, but cannot dissolve solid building vectors.
            for block in old.blocks:
                if not block.settled:
                    park_or_remove(block)

    if web_buildings is not None and len(chunk.blocks) > MAX_ACTIVE_BLOCKS:
        by_mass = sorted(chunk.blocks, key=lambda block: len(block.indices), reverse=True)
        chunk.blocks = by_mass[:MAX_ACTIVE_BLOCKS]
        for block in by_mass[MAX_ACTIVE_BLOCKS:]:
            park_or_remove(block)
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
    edge_strength: float | None = None,
    shape: str = "sphere",
    vaporize_half_extent: float = 0.0,
    on_front=None,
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
            edge_strength=None if edge_strength is None else max(0.0, float(edge_strength)),
            shape=str(shape or "sphere"),
            on_front=on_front,
            vaporize_half_extent=max(0.0, float(vaporize_half_extent)),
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
    slash = getattr(game, "slash_system", None)
    if slash is not None and getattr(slash, "claimed", None) is not None:
        slash.claimed[hits[hits < len(slash.claimed)]] = True
    point = np.asarray(center, dtype=np.float32)
    blocks = _cluster_into_rigid_blocks(game, hits, "shred", point, 1.05)
    _push(game, DebrisChunk(hits, blocks, 2.6, "shred", tuple(map(float, center))))
    _trigger_structural_collapse(game, point, 4.5, 1.05, structure_hits=hits)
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
    _ensure_state(game)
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
        ranked = sorted(
            (d, i) for d, i in choices
            if i in allowed and math.hypot(float(raster.positions[i, 0]) - point[0],
                                          float(raster.positions[i, 2]) - point[2]) > 2.2
        )
        roof_hits.extend(i for _, i in ranked[:quota])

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
        base_y = float(raster.positions[i, 1])
        old = float(offsets[i, 1])
        depth = .18 + .10 * (1. - min(1., distance / 1.58))
        new = min(old, max(-.33 - base_y, -depth))
        if new < old - 1e-4:
            offsets[i, 1] = new
            game.displaced_env_indexes.add(i)
            terrain_hits.append(i)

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
    bound_outer: bool = False,
    domain_field=None,
    shell_candidates=None,
    shape: str = "sphere",
    vaporize_half_extent: float = 0.0,
    wave_reach=None,
    wave_token=None,
) -> int:
    """Universal engine destruction entry point (erase | blast | uproot | shred)."""
    if game.rasterizer is None:
        return 0
    _ensure_state(game)

    c_vec = np.asarray(center, dtype=np.float32)
    # Universal debris devouring (gravity/erase) & pulverization (repeated slash/blast)
    debris_hits = _process_existing_debris_interaction(game, mode, c_vec, radius, strength, domain_field, inner_radius=inner_radius, wave_token=wave_token)
    vap_half = float(vaporize_half_extent)
    if vap_half > 0.0 and inner_radius <= vap_half * 1.42 and domain_field is None:
        cx_v, cz_v = float(c_vec[0]), float(c_vec[2])
        for blk in tuple(game._settled_debris.values()):
            if abs(float(blk.centroid[0]) - cx_v) <= vap_half and abs(float(blk.centroid[2]) - cz_v) <= vap_half:
                _vaporize_block(game, blk)
                debris_hits += len(blk.indices)
        for ch in game.debris_chunks:
            kept_b = []
            for blk in ch.blocks:
                if abs(float(blk.centroid[0]) - cx_v) <= vap_half and abs(float(blk.centroid[2]) - cz_v) <= vap_half:
                    _vaporize_block(game, blk)
                    debris_hits += len(blk.indices)
                else:
                    kept_b.append(blk)
            ch.blocks = kept_b
        game.debris_chunks = [ch for ch in game.debris_chunks if ch.blocks]
        pq = getattr(game, "_pending_park_queue", None)
        if pq:
            kept_p = deque()
            while pq:
                blk = pq.popleft()
                if abs(float(blk.centroid[0]) - cx_v) <= vap_half and abs(float(blk.centroid[2]) - cz_v) <= vap_half:
                    _vaporize_block(game, blk)
                    debris_hits += len(blk.indices)
                else:
                    kept_p.append(blk)
            game._pending_park_queue = kept_p

    bond_recut_budget = MAX_INDICES_PER_CAST // 10
    for assembly in getattr(game, "_bonded_assemblies", ()):
        delivered = assembly.sphere(game,c_vec,float(radius),float(inner_radius),float(strength))
        if domain_field is not None and delivered:
            for key in tuple(delivered):
                ids = assembly.ids[key]
                points = game.rasterizer.positions[ids] + game.rasterizer.offsets[ids]
                if not domain_field.inside(points).any():
                    del delivered[key]
            raw_impulse = delivered.copy()
            domain_field.load_bonds(assembly,delivered)
            if domain_field.wide_area and not domain_field.excluded and mode == "shred":
                # After the joints have already failed, the next pulses can
                # cut the isolated material too, not just kick it forever.
                # Keep whole members across the rim and still-connected parts.
                jointed = {key for edge in assembly.live_edges for key in edge}
                inspect = game.rasterizer
                erase_members = {}
                for key, peak in tuple(delivered.items()):
                    ids = assembly.ids[key]
                    threshold = bonded_structure.MATERIAL[assembly.members[key].material][1]
                    exposure = domain_field.fatigue[id(assembly), key]
                    if (key in jointed or len(ids) > bond_recut_budget
                            or exposure <= .56 * raw_impulse[key] or peak < threshold):
                        continue
                    p = inspect.positions[ids] + inspect.offsets[ids]
                    if not domain_field.inside(p).all():
                        continue
                    erase_members[key] = delivered.pop(key)
                    bond_recut_budget -= len(ids)
                    domain_field.record_cut(game, ids, material_classifier=classify_material)
                    domain_field.record_dust(game, ids)
                    domain_field.pulverized += len(ids)
                if erase_members:
                    debris_hits += len(bonded_debris.resolve(game,assembly,erase_members,"erase",c_vec,slash_normal))
        if not delivered:
            continue
        detached = bonded_debris.resolve(game,assembly,delivered,mode,c_vec,slash_normal)
        debris_hits += len(detached)
        if domain_field is not None and len(detached):
            # Record actual impulses, not a scheduled pulse or merely a nearby
            # anchored member. Pieces dropping only by lost support are not hits.
            for k in delivered:
                member_direct = np.intersect1d(detached, assembly.ids[k])
                if len(member_direct):
                    domain_field.record_cut(game, member_direct, material_classifier=classify_material)
            if len(domain_field.contacts)<4:
                direct = np.intersect1d(detached,np.concatenate([assembly.ids[k] for k in delivered]))
                points = game.rasterizer.positions[direct] + game.rasterizer.offsets[direct]
                domain_field.witness(points[domain_field.inside(points)])

    terrain_hits = 0
    if deform_ground and inner_radius <= 0.1:
        terrain_hits = _deform_terrain(
            game, mode, center, radius, strength=strength, slash_normal=slash_normal
        )

    hits = _query(game, center, radius, inner_radius=inner_radius, mode=mode,
                  strength=strength, bound_outer=bound_outer, domain_field=domain_field,
                  shell_candidates=shell_candidates, shape=shape, slash_normal=slash_normal, wave_reach=wave_reach)
    attachment_changes = None
    detail = getattr(game, "impact_subcells", None)
    if (detail is not None and len(hits) and mode == "blast" and shape == "box_contact"
            and not inner_radius and domain_field is None and wave_reach is None):
        hits = detail.pressure(game, hits, c_vec, float(radius), bound_outer)
        if detail.changed:
            attachment_changes = detail.detach_lost_faces(game)
    furnace_front = mode == "blast" and shape == "cylinder" and vap_half > 0.0 and wave_reach is not None
    if furnace_front and shell_candidates is not None and len(shell_candidates):
        # A real paid core leaves soot after the flame shader has faded. Do
        # this on the current shell only; don't turn the outer actor-only
        # shockwave into a demolition or scorch wave. Static candidates may
        # contain already loose rubble: recheck its current position.
        candidates = shell_candidates[game.rasterizer.active[shell_candidates]]
        p = game.rasterizer.positions[candidates] + game.rasterizer.offsets[candidates]
        dist = np.hypot(p[:, 0] - c_vec[0], p[:, 2] - c_vec[2])
        _battle_mats.apply_furnace_ruin_surface(
            game, candidates[(dist >= inner_radius) & (dist <= radius)],
        )
    if not len(hits):
        secondary = 0
        report = {}
        if check_collapse and attachment_changes is not None and len(attachment_changes):
            game._last_structural_collapse = None
            secondary = _trigger_structural_collapse(game, c_vec, radius, strength=strength,
                                                       structure_hits=attachment_changes)
            report = game._last_structural_collapse or {}
        game._last_destruction_accounting = {
            "mode": mode,
            "direct_destroyed_count": 0,
            "direct_destroyed_ids": (),
            "secondary_collapsed_count": int(secondary or 0),
            "secondary_collapsed_ids": tuple(report.get("collapsed_ids", ())),
            "secondary_mode": report.get("collapse_mode", "none"),
            "overlap_count": 0,
        }
        return debris_hits + terrain_hits

    game._destruction_claimed[hits] = True
    collision = getattr(game, "collision", None)
    if domain_field is None and collision is not None and hasattr(collision, "breach_colliders_near"):
        collision.breach_colliders_near(float(center[0]), float(center[2]), float(radius))
    if getattr(game, "slash_system", None) is not None and getattr(game.slash_system, "claimed", None) is not None:
        valid_c = hits[hits < len(game.slash_system.claimed)]
        game.slash_system.claimed[valid_c] = True

    c = np.asarray(center, dtype=np.float32)
    points = game.rasterizer.positions[hits] + game.rasterizer.offsets[hits]
    anchor = tuple(map(float, center))

    if mode == "erase":
        core_reach = float(radius if wave_reach is None else wave_reach)
        inner = np.linalg.norm(points - c[None, :], axis=1) <= core_reach * 0.72
        erased = hits[inner]
        if len(erased):
            game.rasterizer.active[erased] = False
            game.erased_env_indexes.update(int(i) for i in erased)
        rim = hits[~inner]
        if len(rim):
            _battle_mats.apply_purple_afterglow_surface(game, rim)
            blocks = _cluster_into_rigid_blocks(game, rim, "blast", c, strength, slash_normal)
            _push(game, DebrisChunk(rim, blocks, 2.2, "blast", anchor))
        if check_collapse:
            _trigger_structural_collapse(game, c, radius, strength=strength, structure_hits=hits)
        _hook = getattr(game, "_on_destruction_event", None)
        if _hook is not None and len(hits):
            _hook(mode=mode, center=anchor, radius=float(radius), direct_ids=tuple(map(int, hits)), secondary_ids=())
        return debris_hits + int(len(hits))

    if mode not in ("blast", "uproot", "shred"):
        game._destruction_claimed[hits] = False
        if getattr(game, "slash_system", None) is not None and getattr(game.slash_system, "claimed", None) is not None:
            valid_c = hits[hits < len(game.slash_system.claimed)]
            game.slash_system.claimed[valid_c] = False
        return terrain_hits

    duration = {"blast": 2.6, "uproot": 2.8, "shred": 2.2}[mode]
    if domain_field is None:
        blast_hits = hits
        if vap_half > 0.0 and mode == "blast":
            vap_mask = (np.abs(points[:, 0] - c[0]) <= vap_half) & (np.abs(points[:, 2] - c[2]) <= vap_half)
            if vap_mask.any():
                vaporized = hits[vap_mask]
                valid_v = vaporized[vaporized < len(game.rasterizer.active)]
                if len(valid_v):
                    game.rasterizer.active[valid_v] = False
                    game.erased_env_indexes.update(valid_v.tolist())
                blast_hits = hits[~vap_mask]
        if len(blast_hits):
            if furnace_front:
                _battle_mats.apply_furnace_ruin_surface(game, blast_hits)
            elif mode == "blast" and (vap_half > 0.0 or float(strength) >= 1.35):
                _battle_mats.apply_fuga_scorch_surface(game, blast_hits, c, radius)
            elif mode == "shred":
                _battle_mats.apply_shrine_slash_surface(game, blast_hits)
            # The cylinder can cross several hundred storeys per step.
            # Group each thin shell into local panels per owner, not one
            # moving rigid body for every window in a high-rise.
            wave_panels = wave_reach is not None and shape == "cylinder"
            blocks = _cluster_into_rigid_blocks(
                game, blast_hits, mode, c, strength, slash_normal,
                cell_size=11.0 if wave_panels else RIGID_BLOCK_CELL_SIZE,
            )
            if wave_panels:
                for block in blocks:
                    block._pressure_panel = wave_token
                    # A cylindrical pressure front moves the high floors
                    # outward as well, not almost vertically up the facade.
                    dx, dz = block.centroid[0] - c[0], block.centroid[2] - c[2]
                    dist = max(.1, math.hypot(dx, dz))
                    angle = int(block.indices[0]) * 2.399963
                    impulse = min(25., strength * 7.) / len(block.indices)**.2
                    block.velocity[0] = impulse * (dx / dist + .75 * math.cos(angle))
                    block.velocity[2] = impulse * (dz / dist + .75 * math.sin(angle))
            _push(game, DebrisChunk(blast_hits, blocks, duration, mode, anchor))
    else:
        # Only the vectors just cut may turn to dust on budget overflow.
        # Never evict an unrelated existing chunk (possibly across a barrier).
        slots = MAX_ACTIVE_BLOCKS - sum(len(ch.blocks) for ch in game.debris_chunks)
        room = max(0, slots) if len(game.debris_chunks) < MAX_ACTIVE_CHUNKS else 0
        blocks, overflow_groups = _cluster_into_rigid_blocks(
            game, hits, mode, c, strength, slash_normal, max_blocks=room,
        )
        if mode == "shred":
            _battle_mats.apply_shrine_slash_surface(game, hits)
            shrine_facade_rims.record_rims(game, domain_field, hits)
        domain_field.witness(points)
        for block in blocks:
            domain_field.record_cut(game, block.indices, material_classifier=classify_material)
        if overflow_groups:
            active_arr = game.rasterizer.active
            n_active = len(active_arr)
            erased_set = game.erased_env_indexes
            ids = np.concatenate(overflow_groups)
            for group in overflow_groups:
                if len(group) >= 2:
                    domain_field.record_cut(game, group, material_classifier=classify_material)
            domain_field.record_dust_groups(game, ids, overflow_groups)
            valid = ids[ids < n_active]
            active_arr[valid] = False
            erased_set.update(valid.tolist())
            domain_field.pulverized += len(ids)
        if blocks:
            ids = np.concatenate([b.indices for b in blocks])
            _push(game, DebrisChunk(ids, blocks, duration, mode, anchor))

    # A new field pulse already did the direct cuts and fragmentation. Start
    # its queued work one step later. Never postpone an existing backlog.
    game._last_structural_collapse = None
    secondary_collapsed = 0
    secondary_mode = "none"
    secondary_ids = ()
    if check_collapse:
        fresh = domain_field is not None and not getattr(game, "_pending_collapse_queue", None)
        check_ids = hits if attachment_changes is None else np.concatenate((hits, attachment_changes))
        secondary_collapsed = int(_trigger_structural_collapse(game, c, radius, strength=strength, structure_hits=check_ids) or 0)
        if fresh and getattr(game, "_pending_collapse_queue", None):
            game._defer_new_collapse = True
        last_sc = getattr(game, "_last_structural_collapse", None)
        if isinstance(last_sc, dict):
            secondary_mode = str(last_sc.get("collapse_mode", "none"))
            secondary_ids = tuple(last_sc.get("collapsed_ids", ()))
    direct_ids = tuple(map(int, hits))
    overlap = len(set(direct_ids).intersection(secondary_ids)) if secondary_ids else 0
    game._last_destruction_accounting = {
        "mode": mode,
        "direct_destroyed_count": int(len(direct_ids)),
        "direct_destroyed_ids": direct_ids,
        "secondary_collapsed_count": int(secondary_collapsed),
        "secondary_collapsed_ids": secondary_ids,
        "secondary_mode": secondary_mode,
        "overlap_count": int(overlap),
    }
    _hook = getattr(game, "_on_destruction_event", None)
    if _hook is not None and (direct_ids or secondary_ids):
        _hook(mode=mode, center=anchor, radius=float(radius), direct_ids=direct_ids, secondary_ids=secondary_ids)
    return debris_hits + int(len(hits))


def shred_curve(game, curve, half_width: float, *, strength: float = 1.0, shape_hits=None) -> tuple[int, ...]:
    """Detach structure vectors crossed by a slash capsule, not an impact sphere.

    The returned glyph IDs are direct cuts. Unsupported pieces may additionally
    fall through ordinary structural physics and aren't reported as lane hits.
    """
    if game.rasterizer is None:
        return ()
    _ensure_state(game)
    slash = game.slash_system
    hits = slash.crossed_environment_indexes(curve, half_width) if shape_hits is None else shape_hits
    shaped_bonds = None if shape_hits is None else set(hits[game._bonded_mask[hits]])
    bonded_ids = []
    for assembly in getattr(game, "_bonded_assemblies", ()):
        if shaped_bonds is None:
            delivered = assembly.curve(game,curve,half_width,strength)
        else:
            if not shaped_bonds or shaped_bonds.isdisjoint(assembly.all_ids):
                continue
            delivered = {name:strength for name, indices in assembly.ids.items()
                         if name not in assembly.removed and not shaped_bonds.isdisjoint(indices)}
        bonded_ids.extend(bonded_debris.resolve(game,assembly,delivered,"shred",np.asarray(curve.points[0])))
    hits = hits[
        game._destructible_env_mask[hits]
        & ~game._bonded_mask[hits]
        & ~game._destruction_claimed[hits]
        & ~slash.claimed[hits]
        & (game._material_min_strength[hits] <= strength)
    ][:MAX_INDICES_PER_CAST]
    if not len(hits):
        return tuple(bonded_ids)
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
    _trigger_structural_collapse(game, center, half_width, strength=strength, structure_hits=hits)
    return tuple(bonded_ids) + tuple(int(index) for index in hits)


def find_debris_block(game, voxel_index: int) -> RigidBlock | None:
    """Locate the live or settled RigidBlock owning a given voxel index."""
    idx = int(voxel_index)
    settled = getattr(game, "_settled_debris", None)
    if settled:
        blk = settled.get(idx)
        if blk is not None:
            return blk
        support = getattr(game, "_structural_support", None)
        if support is not None:
            blk = support.settled_owner(idx)
            if blk is not None:
                return blk
        elif len(settled) <= MAX_ACTIVE_BLOCKS:
            # Small unindexed fixtures / partially loaded worlds only.
            for cand in settled.values():
                if idx in cand.indices:
                    return cand
    for chunk in getattr(game, "debris_chunks", ()):
        for cand in chunk.blocks:
            if idx in cand.indices:
                return cand
    return None


def push_contact_debris(game, contacts, start, delta):
    """One local shove per reached layer; mixed heavy/light contacts stay solid."""
    blocks = {}
    for index in contacts:
        block = find_debris_block(game, index)
        if block is None:
            return False
        if block.mass <= 0.0:
            block.mass = structural_support_rules.estimate_block_mass(game, block.indices)
        if block.mass > structural_support_rules.LIGHT_DEBRIS_MAX_MASS:
            return False
        blocks[int(block.indices[0])] = block
    # A step may wake light fragments but must never evict distant chunks.
    active = {id(b) for chunk in game.debris_chunks for b in chunk.blocks}
    wake = sum(b.settled and id(b) not in active for b in blocks.values())
    if (len(game.debris_chunks) + wake > MAX_ACTIVE_CHUNKS
            or len(active) + wake > MAX_ACTIVE_BLOCKS):
        return False
    dx, dz = delta
    speed = max(6.5, min(14.0, math.hypot(dx, dz) * 16.0))
    for block in blocks.values():
        # Deflect toward its own side of the player's route so small pieces
        # don't slide along in front like a plough. Keep the displacement cap.
        x, _, z = block.centroid
        side = 1.4 if (z - start[1]) * dx >= (x - start[0]) * dz else -1.4
        push_light_debris(game, block, (dx - dz * side, dz + dx * side), push_speed=speed)
    return bool(blocks)


def push_light_debris(
    game,
    blk: RigidBlock,
    push_dir: tuple[float, float],
    *,
    push_speed: float = 6.5,
    dt: float = 0.06,
) -> bool:
    """Physically shove a light debris block along push_dir without disabling collision.

    Returns True only if the block is light (mass <= LIGHT_DEBRIS_MAX_MASS) and was moved.
    Heavy structural blocks (columns, slabs, large trunks) return False and stay solid.
    """
    mass = float(getattr(blk, "mass", 0.0))
    if mass <= 0.0:
        mass = structural_support_rules.estimate_block_mass(game, blk.indices)
        blk.mass = mass
    if mass > structural_support_rules.LIGHT_DEBRIS_MAX_MASS:
        return False
    dx, dz = float(push_dir[0]), float(push_dir[1])
    norm = math.hypot(dx, dz)
    if norm < 1e-6:
        return False
    ux, uz = dx / norm, dz / norm
    if blk.settled:
        settled = getattr(game, "_settled_debris", None)
        if settled is not None:
            settled.pop(int(blk.indices[0]), None)
        _remove_block_support(game, blk)
        blk.settled = False
        already_active = any(blk is b for ch in game.debris_chunks for b in ch.blocks)
        if not already_active:
            _push(
                game,
                DebrisChunk(
                    indices=blk.indices,
                    blocks=[blk],
                    remaining=2.0,
                    mode="pushed",
                    anchor=tuple(map(float, blk.centroid)),
                ),
            )
    eff_speed = float(push_speed) / max(0.65, math.sqrt(max(0.25, mass)))
    blk.velocity[0] = ux * eff_speed
    blk.velocity[2] = uz * eff_speed
    blk.velocity[1] = max(float(blk.velocity[1]), 0.85)
    step_d = min(0.85, eff_speed * max(0.04, float(dt)))
    blk.centroid[0] += ux * step_d
    blk.centroid[2] += uz * step_d
    blk._support_static_geom = None
    _publish_block_pose(game, blk)
    return True


def update(game, dt: float):
    """Advance active shockwaves, rigid-block 3D physics, ground bounce & secondary impact shatter."""
    if game.rasterizer is None:
        return
    rust_bridge = getattr(game, "rust_physics", None)
    if rust_bridge is not None and getattr(rust_bridge, "enabled", False):
        # Python-owned debris must never be integrated twice.
        for chunk in getattr(game, "debris_chunks", ()):
            for block in chunk.blocks:
                if getattr(block, "_rust_body_id", None) is not None:
                    rust_bridge.remove_rigid_block(block)
        rust_bridge.step(dt, game.rasterizer)
    if (getattr(game, "_destruction_ready", False)
            and not game.destruction_waves
            and not game.debris_chunks
            and not game._settled_debris
            and not getattr(game, "_pending_collapse_queue", None)
            and not getattr(game, "_pending_structural_segments", None)
            and not getattr(game, "_pending_park_queue", None)):
        return
    _ensure_state(game)
    _sync_restored_rubble(game)
    game._collapse_step_counter = int(getattr(game, "_collapse_step_counter", 0)) + 1
    deferred_pulse = bool(getattr(game, "_defer_new_collapse", False))
    ran_collapse = False
    if deferred_pulse:
        game._defer_new_collapse = False
    elif getattr(game, "_pending_collapse_queue", None):
        drain_collapse_queue(game, budget_ms=COLLAPSE_FRAME_BUDGET_MS)
        ran_collapse = True
    elif getattr(game, "_pending_structural_segments", None):
        structural_support_rules.drain_pending_structural_segments(game)
        ran_collapse = True
    if not deferred_pulse and getattr(game, "_pending_park_queue", None):
        park_budget = PARK_FRAME_BUDGET_MS if (ran_collapse or game.destruction_waves) else PARK_IDLE_BUDGET_MS
        drain_park_queue(game, budget_ms=park_budget)

    # 1) Advance multi-frame expanding shockwaves (Shibuya-safe bounded ring slices)
    if game.destruction_waves:
        kept_waves = []
        for wave in game.destruction_waves:
            prev_r = wave.current_radius
            next_r = min(wave.max_radius, prev_r + wave.speed * dt)
            wave.current_radius = next_r
            strength = wave.strength
            if wave.edge_strength is not None:
                fraction = next_r / max(wave.max_radius, 1e-6)
                strength += (wave.edge_strength - strength) * fraction
            # A timed erasure must not use the tiny first tick's radius
            # (or skip the street entirely at 60 Hz). Apply one bounded bowl
            # only once the front has reached even the rim, never ahead of it.
            erase_bloom = wave.mode == "erase" and wave.edge_strength is not None
            if erase_bloom:
                bowl = min(10., wave.max_radius * .50)
                if prev_r < bowl * 1.15 <= next_r:
                    _deform_terrain(game, wave.mode, wave.center, bowl, strength=wave.strength)
            destroy(
                game,
                wave.mode,
                wave.center,
                next_r,
                strength=strength,
                inner_radius=max(0.0, prev_r - 0.6),
                slash_normal=wave.slash_normal,
                deform_ground=(not erase_bloom and prev_r <= 0.1),
                check_collapse=True,
                bound_outer=wave.edge_strength is not None,
                wave_reach=(wave.max_radius if wave.edge_strength is not None
                            and (wave.shape == "cylinder" or wave.mode == "erase") else None),
                wave_token=wave.token,
                shell_candidates=(_wave_candidates(game,wave,max(0.,prev_r-.6),next_r)
                                  if wave.edge_strength is not None else None),
                shape=getattr(wave, "shape", "sphere"),
                vaporize_half_extent=getattr(wave, "vaporize_half_extent", 0.0),
            )
            if wave.on_front is not None:
                wave.on_front(game, wave, prev_r)
            if next_r < wave.max_radius - 1e-3:
                kept_waves.append(wave)
        game.destruction_waves = kept_waves

    # 2) Integrate rigid-body debris & collapsing buildings
    support = _structural_index(game) if game.debris_chunks or game._settled_debris else None
    if support is not None:
        _wake_unsupported_rubble(game, support)
    if not game.debris_chunks:
        return
    ground_fn = _ground_height_fn(game)
    drag = math.exp(-0.75 * dt)
    ang_drag = math.exp(-0.95 * dt)
    kept_chunks = []
    secondary_chunks: list[DebrisChunk] = []
    bonded_impacts = []
    batch_params = None
    if debris_batch.READY and isinstance(support, DebrisSupport):
        batch_params = tuple(map(np.float32, (
            dt, GRAVITY * float(getattr(game, "gravity_scale", 1.0)) * dt,
            drag, ang_drag, GROUND_RESTITUTION, GROUND_FRICTION, math.exp(-1.3 * dt),
        )))

    for chunk in game.debris_chunks:
        chunk.remaining = max(0.0, chunk.remaining - dt)
        anchor_v = np.asarray(chunk.anchor, dtype=np.float32)
        blocks = (debris_batch.advance(chunk, support, game.rasterizer.offsets, batch_params)
                  if batch_params is not None else chunk.blocks)
        for blk in blocks:
            if blk.settled:
                continue
            if getattr(blk, "hinge_pivot", None) is not None and getattr(blk, "hinge_axis", None) is not None:
                axis = blk.hinge_axis
                pivot = blk.hinge_pivot
                rel = blk.centroid - pivot
                lever = max(1.0, float(np.linalg.norm(rel)))
                alpha = max(1.8, GRAVITY * (0.42 + 0.95 * math.sin(max(0.05, float(blk.tilt_angle)))) / max(2.2, lever * 0.45))
                w_cur = float(np.dot(blk.omega, axis)) + alpha * dt
                w_vec = (axis * w_cur).astype(np.float32)
                rel_rot = _rotate_local_pts(rel[None, :], w_vec, dt)[0]
                blk.local_pts = _rotate_local_pts(blk.local_pts, w_vec, dt)
                blk.centroid = (pivot + rel_rot).astype(np.float32)
                blk.omega = w_vec
                blk.velocity = np.cross(w_vec, rel_rot).astype(np.float32)
                blk.tilt_angle = float(blk.tilt_angle) + abs(w_cur * dt)
                blk._support_static_geom = None
                if blk.tilt_angle >= float(blk.snap_angle):
                    snap_pt = blk.hinge_pivot if blk.hinge_pivot is not None else blk.centroid
                    blk.hinge_pivot = None
                    blk.collapse_phase = "toppling"
                    record_collapse_event(
                        game, "shear_snap", snap_pt,
                        mass=blk.mass, voxels=len(blk.indices), mode=blk.collapse_mode,
                    )
                _publish_block_pose(game, blk)
                continue
            structural = support is not None and support.managed(blk)
            ox, oy, oz = float(blk.omega[0]), float(blk.omega[1]), float(blk.omega[2])
            rotating = (ox * ox + oy * oy + oz * oz) > 1e-8
            prev_y = float(blk.centroid[1])
            single = structural and rotating and len(blk.indices) == 1 and not blk.local_pts.any()
            previous = blk.centroid[None, :] + blk.local_pts if structural and rotating and not single else None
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
            if rotating:
                if not single:
                    blk.local_pts = _rotate_local_pts(blk.local_pts, blk.omega, dt)
                blk.omega *= ang_drag
                blk._support_static_geom = None

            if structural:
                if single:
                    floor_y = blk.centroid[1] + support.correction_single(blk, prev_y)
                elif rotating:
                    proposed = blk.centroid[None, :] + blk.local_pts
                    floor_y = blk.centroid[1] + support.correction(blk, previous, proposed)
                else:
                    floor_y = blk.centroid[1] + support.correction_static(blk, prev_y, blk.centroid)
            else:
                eff_ry = (-float(blk.local_pts[:,1].min()) + bonded_structure.HALF
                          if getattr(blk, "assembly", None) is not None else min(float(blk.radius_y), 1.35))
                floor_y = float(ground_fn(float(blk.centroid[0]), float(blk.centroid[2]))) + eff_ry
            if blk.centroid[1] <= floor_y:
                impact_speed = -float(blk.velocity[1])
                blk.centroid[1] = floor_y
                if (structural and blk.assembly is not None
                        and impact_speed >= SECONDARY_SHATTER_SPEED and not blk.fracture_stage):
                    delivered = bonded_debris.impact_members(blk, support.field.half_sizes, impact_speed)
                    if delivered:
                        blk.fracture_stage = 1
                        bonded_impacts.append((blk.assembly, delivered, blk.centroid.copy()))
                # Secondary Impact Fracture: a falling upper building slams into the ground and shatters!
                if not blk._impact_event_emitted and impact_speed >= 4.2 and (
                    len(blk.indices) >= 8 or float(blk.mass) >= 20.0 or blk.can_shatter
                ):
                    blk._impact_event_emitted = True
                    record_collapse_event(
                        game, "heavy_impact", blk.centroid,
                        mass=blk.mass, voxels=len(blk.indices), mode=blk.collapse_mode,
                    )
                if blk.can_shatter and impact_speed >= SECONDARY_SHATTER_SPEED:
                    _publish_block_pose(game, blk)
                    blk.settled = True
                    blk.can_shatter = False
                    if not structural:
                        _deform_terrain(game, "blast", blk.centroid, 4.2, strength=0.85)
                    feel = getattr(game, "combat_feel", None)
                    if feel is not None:
                        feel.trigger_shake(0.85, 0.34, origin=blk.centroid, cam_pos=getattr(getattr(game, "camera", None), "position", None))
                    sound_fx.play("collapse")
                    if structural:
                        sub_blocks = _split_structural_block(game, blk, impact_speed * .22)
                        if not sub_blocks:
                            _settle_block(game, blk, ground_fn)
                            continue
                    else:
                        sub_blocks = _cluster_into_rigid_blocks(
                            game, blk.indices, "collapse_shatter", blk.centroid,
                            min(1.6, impact_speed / 10.0), cell_size=1.9,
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
                elif (structural and chunk.remaining > 1.10
                      and (math.hypot(float(blk.velocity[0]), float(blk.velocity[2])) > .42
                           or float(np.linalg.norm(blk.omega)) > .18)):
                    # A falling body can slide or pivot at its real contact
                    # while the floor arrests vertical motion. Don't erase
                    # horizontal/rotational momentum on the first soft hit.
                    blk.velocity[1] = 0.
                    blk.velocity[[0, 2]] *= math.exp(-1.3 * dt)
                else:
                    _publish_block_pose(game, blk)
                    _settle_block(game, blk, ground_fn)

            _publish_block_pose(game, blk)

        # Never abandon falling vector blocks in mid-air: keep simulating until settled or hard-settle at -3.5s
        if any(not blk.settled for blk in chunk.blocks):
            if chunk.remaining < -3.5:
                for blk in chunk.blocks:
                    if blk.settled:
                        continue
                    if support is not None and support.managed(blk):
                        _park_structural_block(game, blk, support, ground_fn)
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
    for assembly, delivered, center in bonded_impacts:
        bonded_debris.resolve(game, assembly, delivered, "blast", center)


def reset(game):
    """Restore all erased, displaced, collapsed, rigid-rubble, and terrain-deformed voxels."""
    if getattr(game, "rust_physics", None) is not None:
        game.rust_physics.reset()
    if game.rasterizer is None:
        return
    _ensure_state(game)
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
    for assembly in getattr(game, "_bonded_assemblies", ()):
        assembly.reset()
    detail = getattr(game, "impact_subcells", None)
    if detail is not None:
        detail.reset()
    game._vector_surface_relief = None
    marks = getattr(getattr(game, "combat_feel", None), "surface_cuts", None)
    if marks is not None:
        marks.clear()
    game._destruction_claimed[:] = False
    if getattr(game, "_destruction_damage", None) is not None:
        game._destruction_damage.fill(0)
    _battle_mats.restore_battle_surfaces(game)
    game.erased_env_indexes.clear()
    game.displaced_env_indexes.clear()
    game.debris_chunks.clear()
    game._settled_debris.clear()
    game._building_support_graphs = {}
    game._shared_gh_key = None
    game._shared_gh_cache = {}
    game._cohesive_support_graphs = {}
    structural_support_rules.reset_structural_graphs(game)
    game._pending_structural_segments = None
    game._last_structural_collapse = None
    game._last_destruction_accounting = None
    if getattr(game, "_pending_collapse_queue", None) is not None:
        game._pending_collapse_queue.clear()
    if getattr(game, "_pending_park_queue", None) is not None:
        game._pending_park_queue.clear()
    game._collapse_generation = int(getattr(game, "_collapse_generation", 0)) + 1
    game._collapse_step_counter = 0
    game._defer_new_collapse = False
    game._max_collapse_delay_frames = 0
    game._max_collapse_delay_s = 0.0
    game._structural_support = None
    game._structural_support_dirty = []
    game.destruction_waves.clear()
    collision = getattr(game, "collision", None)
    if collision is not None and hasattr(collision, "reset_destruction"):
        collision.reset_destruction()
