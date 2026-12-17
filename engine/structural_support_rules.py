"""Universal data-driven structural support, load-budget, tilt-topple & collapse rules.

Designed to extend 38a1712's face-connected support invariant without rewriting
it or introducing building-specific hardcoding:
- Roles are authored from data: load_bearing, floor_slab, exterior_wall,
  facade_glazing, decoration.
- Strict face-to-face contact only (no corner-to-corner sticking, no air-gap
  bridging, no accidental welding of adjacent buildings).
- Cross-building connections (skybridges/corridors) require explicit link config.
- Clean 3-step separation:
    1) Direct skill hits (accounted separately, never double-counted).
    2) Structural connectivity, bearing budget & eccentricity evaluation:
       - facade_glazing / decoration damage never topples the building.
       - local pier loss drops ONLY the locally unsupported bay.
       - eccentric one-sided support loss triggers phase-1 hinge tilt followed
         by phase-2 snap & topple as a coherent macro trunk ("tilt_topple").
       - complete cross-section separation drops upper section vertically
         ("vertical_drop") while leaving intact lower stump standing.
    3) Live debris mass & positions feed movement, climbing and pushable light
       vs blocking heavy debris collision.
- Material tiers honor docs/material_evidence_shibuya_shinjuku/: current
  shibuya_scramble sample adds zero high-strength concrete overrides; external
  landmarks map only verified specific component classes, never whole buildings.
"""

from __future__ import annotations

from collections import deque
from copy import copy
from functools import lru_cache
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

ROLE_LOAD_BEARING = 0
ROLE_FLOOR_SLAB = 1
ROLE_EXTERIOR_WALL = 2
ROLE_FACADE_GLAZING = 3
ROLE_DECORATION = 4

PART_TO_ROLE = {
    "struct-bearing": ROLE_LOAD_BEARING,
    "struct-slab": ROLE_FLOOR_SLAB,
    "struct-wall": ROLE_EXTERIOR_WALL,
    "struct-glass": ROLE_FACADE_GLAZING,
    "struct-decor": ROLE_DECORATION,
}

ROLE_NAMES = {
    ROLE_LOAD_BEARING: "load_bearing",
    ROLE_FLOOR_SLAB: "floor_slab",
    ROLE_EXTERIOR_WALL: "exterior_wall",
    ROLE_FACADE_GLAZING: "facade_glazing",
    ROLE_DECORATION: "decoration",
}

# Relative game mass per voxel by role (used for light pushable vs heavy blocking debris)
ROLE_WEIGHTS = {
    ROLE_LOAD_BEARING: 1.0,
    ROLE_FLOOR_SLAB: 0.75,
    ROLE_EXTERIOR_WALL: 0.45,
    ROLE_FACADE_GLAZING: 0.15,
    ROLE_DECORATION: 0.05,
}

LIGHT_DEBRIS_MAX_MASS = 2.2

_PROFILES_DIR = Path(__file__).resolve().parent / "data" / "structural_profiles"
_CONFIG_CACHE: dict[str, dict[str, Any] | None] = {}


def load_structural_config(scene_id: str) -> dict[str, Any] | None:
    """Load and cache scene structural rules JSON if present."""
    if scene_id in _CONFIG_CACHE:
        return _CONFIG_CACHE[scene_id]
    path = _PROFILES_DIR / f"{scene_id}_structural_rules.json"
    if not path.is_file():
        _CONFIG_CACHE[scene_id] = None
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    _CONFIG_CACHE[scene_id] = data
    return data


def get_building_profile(scene_id: str, part_id: str) -> dict[str, Any] | None:
    """Return merged structural profile for a building part_id, or None."""
    cfg = load_structural_config(scene_id)
    if not cfg:
        return None
    raw = cfg.get("profiles", {}).get(part_id)
    if not raw:
        return None
    merged = dict(cfg.get("default_budget", {}))
    merged.update(raw)
    merged["part_id"] = part_id
    return merged


def get_explicit_links(scene_id: str) -> list[dict[str, Any]]:
    """Return explicit cross-building skybridge/corridor links from config."""
    cfg = load_structural_config(scene_id)
    if not cfg:
        return []
    return list(cfg.get("explicit_links", ()))


def estimate_block_mass(game, indices: np.ndarray) -> float:
    """Estimate game mass of a voxel RigidBlock from its authored glyph roles."""
    glyphs = getattr(getattr(getattr(game, "world", None), "entity", None), "glyphs", None)
    if glyphs is None or not len(indices):
        return float(len(indices)) * 0.5
    n_glyphs = len(glyphs)
    total = 0.0
    for idx in indices.tolist():
        if 0 <= idx < n_glyphs:
            part = str(glyphs[idx].part)
            if part in PART_TO_ROLE:
                total += ROLE_WEIGHTS[PART_TO_ROLE[part]]
            elif "glass" in part or "window" in part:
                total += ROLE_WEIGHTS[ROLE_FACADE_GLAZING]
            elif "decor" in part or "sign" in part:
                total += ROLE_WEIGHTS[ROLE_DECORATION]
            elif "slab" in part or "roof" in part or "cap" in part:
                total += ROLE_WEIGHTS[ROLE_FLOOR_SLAB]
            else:
                total += 0.65
        else:
            total += 0.5
    return round(total, 3)


def _pick_spaced_indices(coords: list[tuple[int, int]], spacing_cells: int) -> set[tuple[int, int]]:
    """Deterministically pick well-spaced perimeter column grid coordinates."""
    if not coords:
        return set()
    arr = np.asarray(coords, dtype=np.float64)
    cx, cz = arr.mean(axis=0)
    angles = np.arctan2(arr[:, 1] - cz, arr[:, 0] - cx)
    order = np.argsort(angles)
    ordered = [coords[int(i)] for i in order]
    chosen: list[tuple[int, int]] = []
    min_d2 = float(max(2, spacing_cells) ** 2)
    for key_fn in (
        lambda c: (c[0], c[1]),
        lambda c: (-c[0], c[1]),
        lambda c: (c[0], -c[1]),
        lambda c: (-c[0], -c[1]),
    ):
        cand = min(ordered, key=key_fn)
        if all((cand[0] - o[0]) ** 2 + (cand[1] - o[1]) ** 2 >= min_d2 * 0.5 for o in chosen):
            chosen.append(cand)
    for cand in ordered:
        if all((cand[0] - o[0]) ** 2 + (cand[1] - o[1]) ** 2 >= min_d2 for o in chosen):
            chosen.append(cand)
    return set(chosen)


def compile_structured_shell(builder, colliders, prop, box, profile: dict[str, Any], *, cell: float, contains_fn):
    """Compile a surveyed or synthetic building polygon with explicit game-proxy structural roles.

    Preserves the exact official PLATEAU outer footprint and roof height while
    differentiating:
      - struct-bearing: grounded continuous vertical piers/columns & interior core
      - struct-slab: horizontal story floor slabs + roof slab (walkable)
      - struct-wall: non-load-bearing exterior spandrel/infill panels
      - struct-glass: non-load-bearing curtain-wall glazing bays
      - struct-decor: rooftop cornice/signage trim (non-load-bearing)
    """
    xs_ring, zs_ring = np.asarray(prop["rings"][0]).T

    def axis(v):
        return (np.arange(math.floor(min(v) / cell), math.ceil(max(v) / cell)) + 0.5) * cell

    world_width = cell
    if profile.get("lattice") == "survey_rectangle":
        from building_frames import rectangle_lattice
        gx, gz, basis = rectangle_lattice(prop["rings"], cell)
        prop["basis"] = basis.tolist()
        world_width = cell * abs(basis[0]).sum()
    else:
        gx, gz = np.meshgrid(axis(xs_ring), axis(zs_ring))
    filled = contains_fn(prop["rings"], gx, gz)
    if not filled.any():
        raise ValueError("Part narrower than battle lattice: " + prop["part_id"])

    rows, cols = filled.shape
    pad = np.pad(filled, 1)
    edge = filled & ~(pad[1:-1, :-2] & pad[1:-1, 2:] & pad[:-2, 1:-1] & pad[2:, 1:-1])
    interior = filled & ~edge

    edge_ij = [(int(r), int(c)) for r, c in np.argwhere(edge)]
    spacing_cells = max(2, int(round(float(profile.get("column_spacing_m", 10.0)) / cell)))
    column_ij = _pick_spaced_indices(edge_ij, spacing_cells)

    if profile.get("interior_core_columns", True) and interior.any():
        int_ij = [(int(r), int(c)) for r, c in np.argwhere(interior)]
        int_arr = np.asarray(int_ij, dtype=np.float64)
        min_r, min_c = int_arr.min(axis=0)
        max_r, max_c = int_arr.max(axis=0)
        step_r = max(4, spacing_cells)
        step_c = max(4, spacing_cells)
        for rr in range(int(min_r + step_r // 2), int(max_r) + 1, step_r):
            for cc in range(int(min_c + step_c // 2), int(max_c) + 1, step_c):
                if 0 <= rr < rows and 0 <= cc < cols and interior[rr, cc]:
                    if all((rr - o[0]) ** 2 + (cc - o[1]) ** 2 >= 9 for o in column_ij):
                        column_ij.add((rr, cc))
        if not any(interior[r, c] for r, c in column_ij) and len(int_ij) >= 9:
            center_r, center_c = int(round(float(int_arr[:, 0].mean()))), int(round(float(int_arr[:, 1].mean())))
            best_int = min(int_ij, key=lambda rc: (rc[0] - center_r) ** 2 + (rc[1] - center_c) ** 2)
            column_ij.add(best_int)

    h = float(prop["height"])
    n_levels = max(2, math.ceil(h / cell))
    ys = [cell / 2.0 + j * (h - cell) / (n_levels - 1) for j in range(n_levels)]

    story_m = max(3.6, float(profile.get("story_height_m", 6.0)))
    slab_levels = {n_levels - 1}
    target_y = story_m
    while target_y < h - 2.2 * cell:
        best_j = min(range(1, n_levels - 1), key=lambda j: abs(ys[j] - target_y))
        slab_levels.add(best_j)
        target_y += story_m
    slab_levels_sorted = sorted(slab_levels)

    finish = prop.get("finish", {})
    base_tint = finish.get("color", 0x8897A3)
    wall_hex = f"#{base_tint:06x}"
    podium_hex = f"#{finish.get('podiumColor', base_tint):06x}"
    podium_h = float(finish.get("podiumHeight", finish.get("shopHeight", 0.0)))
    glazing_ratio = float(profile.get("glazing_ratio", 0.65))
    rooftop_decor = bool(profile.get("rooftop_decoration", False))

    bearing_hex = "#2d3744"
    slab_hex = "#87929c"
    glass_hex = "#589ec2"
    decor_hex = "#d69c46"

    filled_ij = [(int(r), int(c)) for r, c in np.argwhere(filled)]
    column_set = set(column_ij)
    edge_set = set(edge_ij)

    glazing_cells: set[tuple[int, int]] = set()
    for (r, c) in sorted(edge_set - column_set):
        hval = ((r * 73856093) ^ (c * 19349663)) & 0xFF
        if (hval / 255.0) < glazing_ratio:
            glazing_cells.add((r, c))

    for j, y in enumerate(ys):
        is_roof = j == n_levels - 1
        is_slab = j in slab_levels
        podium = y < podium_h
        if is_slab:
            for r, c in filled_ij:
                px, pz = float(gx[r, c]), float(gz[r, c])
                if (r, c) in column_set:
                    if is_roof:
                        builder.add((px, y, pz), (0, 1, 0), "#", bearing_hex, "struct-bearing")
                    else:
                        builder.add((px, y, pz), (0, 0, 1), "#", bearing_hex, "struct-bearing")
                elif is_roof and rooftop_decor and (r, c) in edge_set and ((r + c) % 3 == 0):
                    builder.add((px, y, pz), (0, 1, 0), "#", decor_hex, "struct-decor")
                else:
                    builder.add((px, y, pz), (0, 1, 0), "#", slab_hex, "struct-slab")
        else:
            for r, c in sorted(column_set):
                px, pz = float(gx[r, c]), float(gz[r, c])
                builder.add((px, y, pz), (0, 0, 1), "#", bearing_hex, "struct-bearing")
            for r, c in sorted(edge_set - column_set):
                px, pz = float(gx[r, c]), float(gz[r, c])
                is_glass = (j > 0) and ((r, c) in glazing_cells)
                if is_glass:
                    builder.add((px, y, pz), (0, 0, 1), "+", glass_hex, "struct-glass")
                else:
                    builder.add(
                        (px, y, pz),
                        (0, 0, 1),
                        "#",
                        podium_hex if podium else wall_hex,
                        "struct-wall",
                    )

    xx, zz = gx[filled], gz[filled]
    colliders.append(
        box(
            float((xx.max() + xx.min()) / 2.0),
            float((zz.max() + zz.min()) / 2.0),
            float((np.ptp(xx) + world_width) / 2.0),
            float((np.ptp(zz) + world_width) / 2.0),
            "midrise",
            height=h - cell / 2.0,
        )
    )
    return {
        "columns": len(column_set),
        "slab_levels": slab_levels_sorted,
        "story_count": len(slab_levels_sorted),
    }


def make_synthetic_chimney_prop(
    *,
    cx: float = 0.0,
    cz: float = 0.0,
    width: float = 4.8,
    depth: float = 4.8,
    height: float = 24.0,
    part_id: str = "synthetic-chimney-v1:stack_a",
) -> dict[str, Any]:
    """Build a synthetic chimney polygon prop compatible with compile_structured_shell."""
    hw, hd = width * 0.5, depth * 0.5
    ring = [
        [cx - hw, cz - hd],
        [cx + hw, cz - hd],
        [cx + hw, cz + hd],
        [cx - hw, cz + hd],
        [cx - hw, cz - hd],
    ]
    return {
        "kind": "survey_shell",
        "part_id": part_id,
        "source_key": part_id,
        "rings": [ring],
        "height": float(height),
        "vector_only": True,
        "finish": {"color": 0x9B6A56, "podiumColor": 0x6F5347, "podiumHeight": 4.0},
    }


def building_uses_structural_rules(game, b_ids: np.ndarray) -> bool:
    """Detect generically from compiled glyph roles whether a building uses structural rules."""
    if not len(b_ids):
        return False
    glyphs = game.world.entity.glyphs
    for idx in (int(b_ids[0]), int(b_ids[len(b_ids) // 2]), int(b_ids[-1])):
        if idx < len(glyphs) and str(glyphs[idx].part).startswith("struct-"):
            return True
    return False


@lru_cache(maxsize=4)
def _face_contacts(xyz: bytes, radii: bytes, cardinal=False):
    """Share only immutable authored topology, never a world or live support state.

    Exact float64 coordinates and half extents (including the flattened base)
    distinguish changed geometry even if two scenes reuse the same slot IDs.
    """
    pos = np.frombuffer(xyz, dtype=np.float64).reshape(-1, 3)
    extents = np.frombuffer(radii, dtype=np.float64).reshape(-1, 3)
    radius = 2.0 * float(extents[:, 0].max(initial=0.6)) + 0.0651
    pairs = cKDTree(pos).query_pairs(radius, p=np.inf, output_type="ndarray")
    ii, jj = pairs.T
    overlap = extents[ii] + extents[jj] - np.abs(pos[ii] - pos[jj])
    contacts = (overlap >= -0.065).all(axis=1) & ((overlap > 0.018).sum(axis=1) >= 2)
    if cardinal:
        # Fitting the surveyed outside faces slightly compresses the spacing.
        # Overlapping corners of those rows must not acquire diagonal support.
        contacts &= (np.abs(pos[ii] - pos[jj]) > extents[ii]).sum(axis=1) == 1
    a, b = pairs[contacts].T
    src, dst = np.concatenate((a, b)), np.concatenate((b, a))
    adjacency = csr_matrix((np.ones(len(src), dtype=bool), (src, dst)), shape=(len(pos), len(pos)))
    adjacency.sort_indices()
    # Keep deterministic neighbour order for rigid block grouping. Boolean CSR
    # is also the bounded-hop flood operator; it never builds a dense N*N mask.
    neighbors = tuple(map(tuple, adjacency.tolil().rows))
    for array in (adjacency.data, adjacency.indices, adjacency.indptr):
        array.flags.writeable = False
    return adjacency, neighbors


class StructuralSupportGraph:
    """Cached, role-aware face-contact structural graph for ONE building.

    Never scans the rest of the city; enforces:
      1. Strict face-to-face contact (no corner-to-corner or air-gap connections).
      2. Role-aware load flow (glass/decoration never transmit structural load).
      3. Per-story simplified game bearing capacity budget + eccentric tilt-topple check.
      4. Local floor-slab cantilever distance from live grounded load-bearing piers.
      5. Non-structural cladding/glazing/decoration attachment pass.
    """

    __slots__ = (
        "ids",
        "part_id",
        "num_nodes",
        "positions",
        "roles",
        "tiers",
        "tier_y_levels",
        "neighbors",
        "_adjacency",
        "_frame_key",
        "_frame_result",
        "_floor_snapshot",
        "grounded_bearing",
        "grounded_any",
        "authored_bearing_per_tier",
        "bearing_y_rows",
        "bearing_row_spans",
        "min_story_support_ratio",
        "cantilever_max_hops",
        "slab_hop_limit",
        "max_cladding_hops",
        "max_blocks_per_frame",
        "max_voxels_per_frame",
        "tilt_eccentricity_threshold",
        "tilt_max_support_ratio",
        "tilt_snap_angle_rad",
        "last_live_key",
        "last_diagnostics",
    )

    def __init__(self, game, structures, b_ids: np.ndarray, profile: dict[str, Any] | None = None):
        self.ids = b_ids
        n = len(b_ids)
        self.num_nodes = n
        self.part_id = str((profile or {}).get("part_id", ""))

        cfg = profile or {}
        self.min_story_support_ratio = float(cfg.get("min_story_support_ratio", 0.34))
        cell = 1.2
        cantilever_m = float(cfg.get("cantilever_max_m", 6.6))
        self.cantilever_max_hops = max(1, int(math.ceil(cantilever_m / cell)))
        self.max_cladding_hops = max(1, int(cfg.get("max_cladding_hops", 4)))
        self.max_blocks_per_frame = max(1, int(cfg.get("max_collapse_blocks_per_frame", 10)))
        self.max_voxels_per_frame = max(100, int(cfg.get("max_debris_voxels_per_frame", 3600)))
        self.tilt_eccentricity_threshold = float(cfg.get("tilt_eccentricity_threshold", 0.24))
        self.tilt_max_support_ratio = float(cfg.get("tilt_max_support_ratio", 0.65))
        self.tilt_snap_angle_rad = float(cfg.get("tilt_snap_angle_rad", 0.28))

        glyphs = game.world.entity.glyphs
        roles = np.full(n, ROLE_EXTERIOR_WALL, dtype=np.uint8)
        for i, gid in enumerate(b_ids.tolist()):
            part = str(glyphs[gid].part) if gid < len(glyphs) else ""
            roles[i] = PART_TO_ROLE.get(part, ROLE_EXTERIOR_WALL)
        self.roles = roles

        pos = game.rasterizer.positions[b_ids].astype(np.float64, copy=True)
        self.positions = pos
        half = structures.half_sizes[b_ids]
        hy = np.where((pos[:, 1] > -0.35) & (pos[:, 1] < 0.45), half * 0.28, half)
        extents = np.column_stack((half, hy, half))

        # Ground queries and tipping use world positions; adjacency must
        # use the same local frame as the authored cells and their subfaces.
        contact_pos = pos
        frames = getattr(game, "building_frames", None)
        if frames is not None and (key := frames.keys[b_ids[0]]):
            contact_pos = pos @ frames.bases[key].T
        self._adjacency, self.neighbors = _face_contacts(
            contact_pos.tobytes(), extents.astype(np.float64, copy=False).tobytes(),
            cardinal=contact_pos is not pos,
        )
        self._floor_snapshot = None
        self._sample_ground(game, structures)

        slab_ys = np.unique(np.round(pos[roles == ROLE_FLOOR_SLAB, 1], 2))
        if not len(slab_ys):
            slab_ys = np.array([float(pos[:, 1].max())], dtype=np.float64)
        self.tier_y_levels = tuple(float(v) for v in slab_ys.tolist())

        tier_thresholds = np.asarray(self.tier_y_levels, dtype=np.float64) + 0.15
        tiers = np.minimum(
            np.searchsorted(tier_thresholds, pos[:, 1], side="left"),
            len(tier_thresholds) - 1,
        ).astype(np.int16)
        self.tiers = tiers

        n_tiers = len(self.tier_y_levels)
        authored_per_tier = [0] * n_tiers
        for t in range(n_tiers):
            t_mask = (tiers == t) & (roles == ROLE_LOAD_BEARING)
            if not t_mask.any():
                authored_per_tier[t] = 0
                continue
            y_rows = np.round(pos[t_mask, 1], 2)
            _, counts = np.unique(y_rows, return_counts=True)
            authored_per_tier[t] = int(counts.min())
        self.authored_bearing_per_tier = tuple(authored_per_tier)

        b_idx_all = np.flatnonzero(roles == ROLE_LOAD_BEARING)
        y_rows_list = []
        row_spans = []
        if len(b_idx_all):
            y_rounded = np.round(pos[b_idx_all, 1], 2)
            for yv in np.unique(y_rounded):
                row_nodes = b_idx_all[y_rounded == yv]
                y_rows_list.append((float(yv), row_nodes))
                xz = pos[row_nodes][:, (0, 2)]
                half_span = max(0.6, 0.5 * max(float(np.ptp(xz[:, 0])), float(np.ptp(xz[:, 1]))))
                row_spans.append(half_span)
        self.bearing_y_rows = tuple(y_rows_list)
        self.bearing_row_spans = tuple(row_spans)
        self.last_live_key: bytes | None = None
        self.last_diagnostics: dict[str, Any] = {}
        self.slab_hop_limit = self._compute_slab_hop_limits()

    def drop_cladding_edge(self, a, b):
        """Local copy on first edit. Templates and other arenas stay immutable."""
        if not self._adjacency.data.flags.writeable:
            self._adjacency = self._adjacency.copy()
            self.neighbors = list(self.neighbors)
        for x, y in ((a, b), (b, a)):
            start, stop = self._adjacency.indptr[x:x+2]
            index = self._adjacency.indices[start:stop].searchsorted(y)
            self._adjacency.data[start + index] = False
            self.neighbors[x] = tuple(k for k in self.neighbors[x] if k != y)
        self.last_live_key = None

    def _sample_ground(self, game, structures):
        pos = self.positions
        half = structures.half_sizes[self.ids]
        hy = np.where((pos[:, 1] > -0.35) & (pos[:, 1] < 0.45), half * 0.28, half)
        columns, column_index = np.unique(pos[:, (0, 2)], axis=0, return_inverse=True)
        floors = structures.floor_heights_for_columns(columns)
        for row in np.flatnonzero(np.isnan(floors)):
            floors[row] = game.collision.terrain_height(*map(float, columns[row]))
        grounded = pos[:, 1] - hy.astype(np.float64) <= floors[column_index] + 0.10
        self.grounded_any = tuple(np.flatnonzero(grounded).tolist())
        self.grounded_bearing = tuple(np.flatnonzero(grounded & (self.roles == ROLE_LOAD_BEARING)).tolist())
        self._frame_key = self._frame_result = None

    def warm(self, game):
        # Capture only this building's floor bins. The former lazy builder used
        # live floors at first impact, not necessarily the undamaged scene.
        bins = game.collision.vector_buildings.floor_bins
        cells = np.unique(np.floor(self.positions[:, (0, 2)] / 4).astype(np.int64), axis=0)
        tiles = [bins[cell] for cell in map(tuple, cells) if cell in bins]
        if tiles:
            idx = np.unique(np.concatenate(tiles))
            r = game.rasterizer
            self._floor_snapshot = idx, r.active[idx], r.offsets[idx]
        self._structural_frame(np.ones(self.num_nodes, dtype=bool), ())

    def sync_first_contact(self, game, structures):
        if self._floor_snapshot is not None:
            idx, active, offsets = self._floor_snapshot
            self._floor_snapshot = None
            r = game.rasterizer
            if not (np.array_equal(r.active[idx], active) and np.array_equal(r.offsets[idx], offsets)):
                self._sample_ground(game, structures)

    def _slab_distances(self, sources, allowed, limit):
        # As in the reference BFS, a slab beyond its own hop limit may
        # transmit a shortest path to a neighbour with a larger limit.
        dist = np.full(self.num_nodes, -1, dtype=np.int16)
        wave = sources
        for hop in range(1, limit + 1):
            wave = (self._adjacency @ wave) & allowed & (dist < 0)
            if not wave.any():
                break
            dist[wave] = hop
        return dist

    def _compute_slab_hop_limits(self) -> np.ndarray:
        dist = self._slab_distances(self.roles == ROLE_LOAD_BEARING,
                                    self.roles == ROLE_FLOOR_SLAB, self.num_nodes)
        return np.maximum(self.cantilever_max_hops, dist).astype(np.int16)

    def evaluate_support(
        self,
        live: np.ndarray,
        *,
        external_anchors: tuple[int, ...] = (),
    ) -> tuple[np.ndarray, dict[str, Any]]:
        """Evaluate which live nodes remain structurally supported and classify failure mode.

        Failure modes returned in diagnostics["collapse_mode"]:
          - "none": no unsupported structural or cladding nodes
          - "local_bay_drop": building globally stable, local unsupported bay/cladding drops
          - "vertical_drop": full-ring separation or symmetric overload -> clean vertical drop
          - "tilt_topple": eccentric one-sided support loss -> phase-1 hinge tilt then phase-2 snap topple
        """
        roles = self.roles
        frame, collapse_mode, overload_tier, overload_y, tilt_info = self._structural_frame(live, external_anchors)

        # Glazing and decor cannot support the frame, but can support EACH
        # OTHER. Recompute their exact bounded attachment paths on every
        # changed mask, including when a removed pane strands an ornament.
        clad = live & (roles >= ROLE_EXTERIOR_WALL)
        grounded = np.zeros_like(live)
        grounded[list(self.grounded_any)] = True
        roots = (frame & (roles <= ROLE_FLOOR_SLAB)) | (grounded & clad & ~frame)
        if overload_y is not None:
            clad &= self.positions[:, 1] <= overload_y + 0.05
        sup_arr = frame | roots
        wave = roots
        for _ in range(self.max_cladding_hops):
            wave = (self._adjacency @ wave) & clad & ~sup_arr
            if not wave.any():
                break
            sup_arr |= wave

        unsup_mask = live & ~sup_arr
        unsup_count = int(unsup_mask.sum())
        if unsup_count > 0 and collapse_mode == "none":
            collapse_mode = "local_bay_drop"

        unsup_by_role = {
            ROLE_NAMES[r]: int((unsup_mask & (roles == r)).sum())
            for r in range(5)
        }
        diag = {
            "part_id": self.part_id,
            "collapse_mode": collapse_mode,
            "overload_tier": overload_tier,
            "overload_y": overload_y,
            "tilt_info": dict(tilt_info) if tilt_info else None,
            "supported_count": int(sup_arr.sum()),
            "unsupported_count": unsup_count,
            "unsupported_by_role": unsup_by_role,
        }
        self.last_diagnostics = diag
        return sup_arr, diag


    def _structural_frame(self, live, external_anchors):
        # Only structural nodes affect pier capacity, mass, tilt and cantilever.
        # Explicit anchors may refer to other roles; never cache those calls.
        key = None if external_anchors else live[self.roles <= ROLE_FLOOR_SLAB].tobytes()
        if key is not None and key == self._frame_key:
            return self._frame_result
        result = self._solve_frame(live, external_anchors)
        if key is not None:
            self._frame_key, self._frame_result = key, result
        return result

    def _solve_frame(self, live, external_anchors):
        n = self.num_nodes
        roles = self.roles
        role_bytes = roles.tobytes()
        tiers = self.tiers
        nbs = self.neighbors
        pos = self.positions
        live_b = live.tobytes()
        # 1) Grounded load-bearing skeleton BFS
        bearing_sup = bytearray(n)
        q = deque()
        for g in self.grounded_bearing:
            if live_b[g]:
                bearing_sup[g] = 1
                q.append(g)
        for ext in external_anchors:
            if 0 <= ext < n and live_b[ext] and not bearing_sup[ext]:
                bearing_sup[ext] = 1
                q.append(ext)
        while q:
            cur = q.popleft()
            for nb in nbs[cur]:
                if live_b[nb] and not bearing_sup[nb] and role_bytes[nb] == ROLE_LOAD_BEARING:
                    bearing_sup[nb] = 1
                    q.append(nb)

        # 2) Per-elevation load-bearing budget + eccentricity (tilt-topple vs vertical-drop)
        overload_tier: int | None = None
        overload_y: float | None = None
        collapse_mode = "none"
        tilt_info: dict[str, Any] | None = None
        bearing_sup_arr = np.frombuffer(bearing_sup, dtype=np.uint8).astype(bool)

        live_structure = live & (roles <= ROLE_FLOOR_SLAB)
        top = pos[live_structure, 1].max(initial=-np.inf)
        for row_idx, (yv, row_nodes) in enumerate(self.bearing_y_rows):
            authored = len(row_nodes)
            if authored <= 0:
                continue
            if top <= yv + 0.15:
                continue
            live_row_nodes = row_nodes[bearing_sup_arr[row_nodes]]
            live_c = len(live_row_nodes)
            ratio = live_c / float(authored)

            if live_c == 0:
                # Complete cross-section separation: upper section detaches vertically,
                # intact lower section below yv stays standing.
                overload_tier = int(tiers[row_nodes[0]])
                overload_y = yv
                collapse_mode = "vertical_drop"
                for y2, r2 in self.bearing_y_rows:
                    if y2 >= yv - 0.05:
                        bearing_sup_arr[r2] = False
                break

            if live_c < authored:
                # Compute horizontal eccentricity of live upper mass relative to surviving support
                above_pos = pos[live_structure & (pos[:, 1] > yv + 0.15)]
                com_x = float(above_pos[:, 0].mean())
                com_z = float(above_pos[:, 2].mean())
                sup_xz = pos[live_row_nodes][:, (0, 2)]
                sup_x = float(sup_xz[:, 0].mean())
                sup_z = float(sup_xz[:, 1].mean())
                ex = com_x - sup_x
                ez = com_z - sup_z
                ecc_dist = math.hypot(ex, ez)
                half_span = self.bearing_row_spans[row_idx]
                ecc_ratio = ecc_dist / max(0.6, half_span)

                eccentric_tip = (ratio <= self.tilt_max_support_ratio and ecc_ratio >= self.tilt_eccentricity_threshold)
                overloaded = ratio < self.min_story_support_ratio
                if eccentric_tip or overloaded:
                    overload_tier = int(tiers[row_nodes[0]])
                    overload_y = yv
                    if ecc_ratio >= self.tilt_eccentricity_threshold and ecc_dist > 0.25:
                        collapse_mode = "tilt_topple"
                        ux, uz = ex / ecc_dist, ez / ecc_dist
                        # Pick surviving support edge closest to CoM along tilt direction as hinge pivot
                        projs = (sup_xz[:, 0] - sup_x) * ux + (sup_xz[:, 1] - sup_z) * uz
                        edge_mask = projs >= float(projs.max()) - 0.35
                        pivot_xz = sup_xz[edge_mask].mean(axis=0)
                        pivot = (float(pivot_xz[0]), float(yv), float(pivot_xz[1]))
                        # Right-hand rotation axis: rotating +Y by +theta around (uz, 0, -ux) tilts toward (ux, 0, uz)
                        axis = (float(uz), 0.0, float(-ux))
                        tilt_info = {
                            "pivot": pivot,
                            "axis": axis,
                            "tilt_dir": (float(ux), 0.0, float(uz)),
                            "cut_y": float(yv),
                            "eccentricity_ratio": round(ecc_ratio, 3),
                            "support_ratio": round(ratio, 3),
                            "snap_angle_rad": self.tilt_snap_angle_rad,
                        }
                        # Keep surviving lower hinge stump at yv grounded; sever upper trunk strictly above yv
                        for y2, r2 in self.bearing_y_rows:
                            if y2 > yv + 0.05:
                                bearing_sup_arr[r2] = False
                    else:
                        collapse_mode = "vertical_drop"
                        for y2, r2 in self.bearing_y_rows:
                            if y2 >= yv - 0.05:
                                bearing_sup_arr[r2] = False
                    break

        # Re-verify vertical continuity of surviving bearing nodes after overload/tilt cut
        if overload_tier is not None:
            re_sup = bytearray(n)
            rq = deque()
            for g in self.grounded_bearing:
                if live_b[g] and bearing_sup_arr[g]:
                    re_sup[g] = 1
                    rq.append(g)
            for ext in external_anchors:
                if 0 <= ext < n and live_b[ext] and bearing_sup_arr[ext] and not re_sup[ext]:
                    re_sup[ext] = 1
                    rq.append(ext)
            while rq:
                cur = rq.popleft()
                for nb in nbs[cur]:
                    if live_b[nb] and bearing_sup_arr[nb] and not re_sup[nb] and role_bytes[nb] == ROLE_LOAD_BEARING:
                        re_sup[nb] = 1
                        rq.append(nb)
            bearing_sup = re_sup
        else:
            bearing_sup = bytearray(bearing_sup_arr.astype(np.uint8).tobytes())

        # 3) Exact slab reachability by distance from surviving supports.
        frame = np.frombuffer(bearing_sup, dtype=bool).copy()
        allowed = live & (roles == ROLE_FLOOR_SLAB)
        if collapse_mode == "tilt_topple":
            allowed &= pos[:, 1] <= overload_y + 0.05
        dist = self._slab_distances(frame, allowed, int(self.slab_hop_limit.max()))
        frame |= (dist >= 0) & (dist <= self.slab_hop_limit)
        return frame, collapse_mode, overload_tier, overload_y, tilt_info


def _group_unsupported_segments(
    graph: StructuralSupportGraph,
    unsupported: list[int],
    *,
    collapse_mode: str = "local_bay_drop",
) -> list[list[int]]:
    """Group unsupported nodes into coherent macro RigidBlock segments.

    - For 'tilt_topple', keep each 3D connected unsupported trunk together as ONE
      coherent macro body so a chimney or upper section tilts and snaps intact!
    - For 'vertical_drop' / 'local_bay_drop', group by (story tier, connected component)
      ordered bottom-to-top to preserve macro story solidity within per-frame budgets.
    """
    n = graph.num_nodes
    unsup_flag = bytearray(n)
    for i in unsupported:
        unsup_flag[i] = 1
    visited = bytearray(n)
    tiers = graph.tiers
    nbs = graph.neighbors

    if collapse_mode == "tilt_topple":
        trunks: list[list[int]] = []
        for start_i in unsupported:
            if visited[start_i]:
                continue
            comp = []
            cq = deque([start_i])
            visited[start_i] = 1
            while cq:
                cur = cq.popleft()
                comp.append(cur)
                for nb in nbs[cur]:
                    if unsup_flag[nb] and not visited[nb]:
                        visited[nb] = 1
                        cq.append(nb)
            if comp:
                if len(comp) <= graph.max_voxels_per_frame:
                    trunks.append(comp)
                else:
                    # Split oversized towers into macro multi-tier chunks <= max_voxels_per_frame
                    by_tier: dict[int, list[int]] = {}
                    for node in comp:
                        by_tier.setdefault(int(tiers[node]), []).append(node)
                    cur_chunk: list[int] = []
                    for t_k in sorted(by_tier):
                        t_nodes = by_tier[t_k]
                        if cur_chunk and len(cur_chunk) + len(t_nodes) > graph.max_voxels_per_frame:
                            trunks.append(cur_chunk)
                            cur_chunk = list(t_nodes)
                        else:
                            cur_chunk.extend(t_nodes)
                    if cur_chunk:
                        trunks.append(cur_chunk)
        return trunks

    segments: list[tuple[int, list[int]]] = []
    for start_i in unsupported:
        if visited[start_i]:
            continue
        t0 = int(tiers[start_i])
        comp = []
        cq = deque([start_i])
        visited[start_i] = 1
        while cq:
            cur = cq.popleft()
            comp.append(cur)
            for nb in nbs[cur]:
                if unsup_flag[nb] and not visited[nb] and int(tiers[nb]) == t0:
                    visited[nb] = 1
                    cq.append(nb)
        if comp:
            segments.append((t0, comp))

    segments.sort(key=lambda item: (item[0], -len(item[1])))
    return [comp for _, comp in segments]


def _spawn_segment_batch(
    game,
    b_ids: np.ndarray,
    segments: list[list[int]],
    damage_center: np.ndarray,
    strength: float,
    *,
    max_blocks: int,
    max_voxels: int,
    collapse_mode: str = "local_bay_drop",
    tilt_info: dict[str, Any] | None = None,
) -> tuple[int, list[list[int]]]:
    """Spawn up to (max_blocks, max_voxels) segments as coherent RigidBlocks."""
    import scene_destruction as sd

    raster_pos = game.rasterizer.positions
    raster_off = game.rasterizer.offsets
    collapsed_blocks = []
    spawned_idx = []
    voxel_budget = 0
    consumed = 0

    for comp in segments:
        if consumed > 0 and (consumed >= max_blocks or voxel_budget + len(comp) > max_voxels):
            break
        b_idx = b_ids[np.asarray(comp, dtype=np.intp)]
        b_base = raster_pos[b_idx].astype(np.float32)
        b_cur = b_base + raster_off[b_idx].astype(np.float32)
        centroid = b_cur.mean(axis=0).astype(np.float32)
        local_pts = (b_cur - centroid[None, :]).astype(np.float32)
        radius_y = float(max(0.45, -float(local_pts[:, 1].min())))
        blk_mass = estimate_block_mass(game, b_idx)

        if collapse_mode == "tilt_topple" and tilt_info is not None:
            pivot = np.asarray(tilt_info["pivot"], dtype=np.float32)
            axis = np.asarray(tilt_info["axis"], dtype=np.float32)
            snap_rad = float(tilt_info.get("snap_angle_rad", 0.28))
            init_w = 0.55 + 0.15 * min(2.0, strength)
            omega = (axis * init_w).astype(np.float32)
            rel = centroid - pivot
            vel = np.cross(omega, rel).astype(np.float32)
            blk = sd.RigidBlock(
                indices=b_idx,
                base_positions=b_base,
                local_pts=local_pts,
                centroid=centroid,
                velocity=vel,
                omega=omega,
                radius_y=radius_y,
                can_shatter=False,
                mass=blk_mass,
                collapse_mode="tilt_topple",
                collapse_phase="tilting",
                hinge_pivot=pivot,
                hinge_axis=axis,
                tilt_angle=0.0,
                snap_angle=snap_rad,
            )
            sd.record_collapse_event(
                game, "tilt_start", pivot,
                mass=blk_mass, voxels=len(b_idx), mode="tilt_topple",
            )
        elif collapse_mode == "vertical_drop":
            # Full-ring separation: clean straight downward drop (no artificial sideways kick)
            vel = np.array([0.0, -1.5, 0.0], dtype=np.float32)
            omega = np.zeros(3, dtype=np.float32)
            blk = sd.RigidBlock(
                indices=b_idx,
                base_positions=b_base,
                local_pts=local_pts,
                centroid=centroid,
                velocity=vel,
                omega=omega,
                radius_y=radius_y,
                can_shatter=(len(b_idx) >= sd.SECONDARY_SHATTER_MIN_VOXELS),
                mass=blk_mass,
                collapse_mode="vertical_drop",
                collapse_phase="falling",
            )
        else:
            to_x = float(damage_center[0] - centroid[0])
            to_z = float(damage_center[2] - centroid[2])
            h_len = math.hypot(to_x, to_z)
            tip_x, tip_z = (to_x / h_len, to_z / h_len) if h_len > 1e-3 else (1.0, 0.0)
            if len(b_idx) >= 2:
                omega = np.zeros(3, dtype=np.float32)
            else:
                s_val = 0.68 + 0.28 * min(2.0, strength)
                omega = np.array([tip_z * s_val, 0.0, -tip_x * s_val], dtype=np.float32)
            s_vel = 1.6 * min(2.0, strength)
            vel = np.array([tip_x * s_vel, -1.2, tip_z * s_vel], dtype=np.float32)
            blk = sd.RigidBlock(
                indices=b_idx,
                base_positions=b_base,
                local_pts=local_pts,
                centroid=centroid,
                velocity=vel,
                omega=omega,
                radius_y=radius_y,
                can_shatter=(len(b_idx) >= sd.SECONDARY_SHATTER_MIN_VOXELS),
                mass=blk_mass,
                collapse_mode=collapse_mode,
                collapse_phase="falling",
            )

        collapsed_blocks.append(blk)
        spawned_idx.append(b_idx)
        voxel_budget += len(comp)
        consumed += 1

    if not collapsed_blocks:
        return 0, segments

    merged_idx = spawned_idx[0] if len(spawned_idx) == 1 else np.concatenate(spawned_idx)
    sd._push(
        game,
        sd.DebrisChunk(
            indices=merged_idx,
            blocks=collapsed_blocks,
            remaining=5.5 if collapse_mode == "tilt_topple" else 4.2,
            mode="collapse",
            anchor=tuple(map(float, damage_center)),
        ),
    )
    return int(len(merged_idx)), segments[consumed:]


def _resolve_building_profile(game, b_ids: np.ndarray) -> dict[str, Any] | None:
    scene_id = getattr(getattr(game, "scene_blueprint", None), "scene_id", "")
    props = getattr(getattr(game, "scene_blueprint", None), "props", ())
    first = int(b_ids[0])
    for geo in getattr(getattr(game, "world", None), "prop_geometry", ()):
        if geo.start <= first < geo.stop:
            if 0 <= geo.prop_index < len(props):
                pid = props[geo.prop_index].get("part_id", "")
                prof = get_building_profile(scene_id, pid)
                if prof is not None:
                    return prof
                # Also allow synthetic chimney profile in any test/demo scene
                if pid.startswith("synthetic-chimney"):
                    return get_building_profile("synthetic_chimney", pid)
    return None


def _make_graph(game, structures, building):
    mask = game._destructible_env_mask
    limit = min(len(mask), len(game.rasterizer.positions))
    b_ids = building[building < limit]
    b_ids = b_ids[mask[b_ids] & ~game._bonded_mask[b_ids]]
    if len(b_ids):
        return StructuralSupportGraph(game, structures, b_ids, _resolve_building_profile(game, b_ids))
    return None


def prepare_structural_graphs(game):
    """Run during scene setup/reset only, not in the movement/stream loop.

    The surveyed arena owns three authored structural bodies. Ordinary building
    proxies and remote stream colliders never enter this cache. A new owner
    always starts with its own ground probes, masks and diagnostics.
    """
    structures = getattr(getattr(game, "collision", None), "vector_buildings", None)
    game._structural_graph_owner = structures
    game._structural_graph_templates = {}
    game._structural_support_graphs = {}
    if structures is None or not getattr(structures, "cohesive_roots", None):
        return
    for building in structures.bodies:
        if not len(building) or int(building[0]) not in structures.cohesive_roots:
            continue
        if not building_uses_structural_rules(game, building):
            continue
        graph = _make_graph(game, structures, building)
        if graph is not None:
            graph.warm(game)
            game._structural_graph_templates[int(building[0])] = graph
    reset_structural_graphs(game)


def reset_structural_graphs(game):
    """Restore scene-local warmed data, never replay damage or pay for a rebuild.

    Graph methods replace cached fields instead of mutating shared arrays;
    each live graph gets fresh diagnostic state. An owner replacement denotes
    a new set of bodies and must not reuse this scene's templates.
    """
    structures = getattr(getattr(game, "collision", None), "vector_buildings", None)
    game._structural_support_graphs = {}
    if structures is not getattr(game, "_structural_graph_owner", None):
        if getattr(game, "_structural_graph_owner", None) is not None:
            prepare_structural_graphs(game)
        return
    for key, template in getattr(game, "_structural_graph_templates", {}).items():
        graph = copy(template)
        graph.last_diagnostics = {}
        game._structural_support_graphs[key] = graph


def solve_cohesive_structural_collapse(
    game,
    structures,
    building: np.ndarray,
    damage_center: np.ndarray,
    strength: float,
) -> int:
    """Solve role-aware structural collapse for one local building with per-frame debris caps."""
    if getattr(game, "_structural_graph_owner", None) is not structures:
        game._structural_graph_owner = structures
        game._structural_graph_templates = {}
        game._structural_support_graphs = {}
    cache = game._structural_support_graphs
    bkey = int(building[0])
    graph = cache.get(bkey)
    if graph is None:
        # Non-bridge callers (e.g. a standalone synthetic scene).
        graph = _make_graph(game, structures, building)
        if graph is None:
            return 0
        cache[bkey] = graph
    graph.sync_first_contact(game, structures)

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

    supported, diag = graph.evaluate_support(live)
    unsupported = np.flatnonzero(live & ~supported).tolist()
    if not unsupported:
        graph.last_live_key = live_key
        return 0

    collapse_mode = str(diag.get("collapse_mode", "local_bay_drop"))
    tilt_info = diag.get("tilt_info")

    all_unsup_idx = b_ids[np.asarray(unsupported, dtype=np.intp)]
    game._destruction_claimed[all_unsup_idx] = True
    if getattr(game, "slash_system", None) is not None and getattr(game.slash_system, "claimed", None) is not None:
        valid_c = all_unsup_idx[all_unsup_idx < len(game.slash_system.claimed)]
        game.slash_system.claimed[valid_c] = True
    graph.last_live_key = supported.tobytes()

    segments = _group_unsupported_segments(graph, unsupported, collapse_mode=collapse_mode)
    spawned, remaining = _spawn_segment_batch(
        game,
        b_ids,
        segments,
        damage_center,
        strength,
        max_blocks=graph.max_blocks_per_frame,
        max_voxels=graph.max_voxels_per_frame,
        collapse_mode=collapse_mode,
        tilt_info=tilt_info,
    )
    if remaining:
        pending = getattr(game, "_pending_structural_segments", None)
        if pending is None:
            pending = deque()
            game._pending_structural_segments = pending
        pending.append((
            b_ids,
            remaining,
            np.asarray(damage_center, dtype=np.float32).copy(),
            float(strength),
            graph.max_blocks_per_frame,
            graph.max_voxels_per_frame,
            collapse_mode,
            tilt_info,
        ))
    game._last_structural_collapse = {
        "part_id": graph.part_id,
        "collapse_mode": collapse_mode,
        "collapsed_voxels": int(len(all_unsup_idx)),
        "collapsed_ids": tuple(map(int, all_unsup_idx)),
        "tilt_info": tilt_info,
        "segments_total": len(segments),
        "spawned_voxels": int(spawned),
    }
    return int(len(all_unsup_idx))


def drain_pending_structural_segments(game) -> int:
    """Drain budgeted multi-frame collapse segments (capped per tick)."""
    pending = getattr(game, "_pending_structural_segments", None)
    if not pending or game.rasterizer is None:
        return 0
    item = pending.popleft()
    b_ids, segments, dc, strength, max_blocks, max_voxels, collapse_mode, tilt_info = item
    spawned, remaining = _spawn_segment_batch(
        game,
        b_ids,
        segments,
        dc,
        strength,
        max_blocks=max_blocks,
        max_voxels=max_voxels,
        collapse_mode=collapse_mode,
        tilt_info=tilt_info,
    )
    if remaining:
        pending.appendleft((b_ids, remaining, dc, strength, max_blocks, max_voxels, collapse_mode, tilt_info))
    return spawned


def evaluate_explicit_link_anchors(
    scene_id: str,
    part_graphs: dict[str, StructuralSupportGraph],
    part_live: dict[str, np.ndarray],
    positions_by_part: dict[str, np.ndarray],
    *,
    links_override: list[dict[str, Any]] | None = None,
) -> dict[str, tuple[int, ...]]:
    """Compute cross-building anchor nodes ONLY for explicitly configured links."""
    links = links_override if links_override is not None else get_explicit_links(scene_id)
    anchors: dict[str, list[int]] = {pid: [] for pid in part_graphs}
    for link in links:
        a_id = link.get("from_part_id")
        b_id = link.get("to_part_id")
        if a_id not in part_graphs or b_id not in part_graphs:
            continue
        ga, gb = part_graphs[a_id], part_graphs[b_id]
        la, lb = part_live[a_id], part_live[b_id]
        sup_a, _ = ga.evaluate_support(la)
        sup_b, _ = gb.evaluate_support(lb)
        pos_a, pos_b = positions_by_part[a_id], positions_by_part[b_id]
        tol = float(link.get("contact_tol_m", 1.35))
        a_ok = np.flatnonzero(la & sup_a & (ga.roles <= ROLE_FLOOR_SLAB))
        b_ok = np.flatnonzero(lb & (gb.roles <= ROLE_FLOOR_SLAB))
        if len(a_ok) and len(b_ok):
            tree_a = cKDTree(pos_a[a_ok])
            dists, _ = tree_a.query(pos_b[b_ok], distance_upper_bound=tol)
            for idx_local, d in zip(b_ok.tolist(), dists.tolist()):
                if math.isfinite(d) and d <= tol:
                    anchors[b_id].append(idx_local)
        b_sup_ok = np.flatnonzero(lb & sup_b & (gb.roles <= ROLE_FLOOR_SLAB))
        a_cand = np.flatnonzero(la & (ga.roles <= ROLE_FLOOR_SLAB))
        if len(b_sup_ok) and len(a_cand):
            tree_b = cKDTree(pos_b[b_sup_ok])
            dists, _ = tree_b.query(pos_a[a_cand], distance_upper_bound=tol)
            for idx_local, d in zip(a_cand.tolist(), dists.tolist()):
                if math.isfinite(d) and d <= tol:
                    anchors[a_id].append(idx_local)
    return {pid: tuple(sorted(set(v))) for pid, v in anchors.items()}
