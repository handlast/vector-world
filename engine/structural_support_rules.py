"""Reusable data-driven structural support, load-budget & collapse rules.

Designed to extend 38a1712's face-connected support invariant without rewriting
it or introducing building-specific hardcoding:
- Roles are authored from data: load_bearing, floor_slab, exterior_wall,
  facade_glazing, decoration.
- Strict face-to-face contact only (no corner-to-corner sticking, no air-gap
  bridging, no accidental welding of adjacent buildings).
- Cross-building connections (skybridges/corridors) require explicit link config.
- Simplified game bearing capacity budget prevents a single tiny surviving
  sliver from holding up an entire upper tower.
- Local cantilever/bay rule drops ONLY unsupported floor segments when a local
  column/pier is severed.
- Breaking facade_glazing or decoration never destabilizes structural slabs or
  upper stories.
- Collapse updates only the affected local building and caps per-frame debris
  spawning into coherent (tier, connected_component) RigidBlocks.
"""

from __future__ import annotations

from collections import deque
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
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


def _pick_spaced_indices(coords: list[tuple[int, int]], spacing_cells: int) -> set[tuple[int, int]]:
    """Deterministically pick well-spaced perimeter column grid coordinates."""
    if not coords:
        return set()
    # Order perimeter cells by angle around centroid so columns distribute evenly
    arr = np.asarray(coords, dtype=np.float64)
    cx, cz = arr.mean(axis=0)
    angles = np.arctan2(arr[:, 1] - cz, arr[:, 0] - cx)
    order = np.argsort(angles)
    ordered = [coords[int(i)] for i in order]
    chosen: list[tuple[int, int]] = []
    min_d2 = float(max(2, spacing_cells) ** 2)
    # Always include extreme corners (min/max X and Z) first so corners are braced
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
    """Compile a surveyed building polygon with explicit game-proxy structural roles.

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

    gx, gz = np.meshgrid(axis(xs_ring), axis(zs_ring))
    filled = contains_fn(prop["rings"], gx, gz)
    if not filled.any():
        raise ValueError("Part narrower than battle lattice: " + prop["part_id"])

    rows, cols = filled.shape
    pad = np.pad(filled, 1)
    edge = filled & ~(pad[1:-1, :-2] & pad[1:-1, 2:] & pad[:-2, 1:-1] & pad[2:, 1:-1])
    interior = filled & ~edge

    edge_ij = [(int(r), int(c)) for r, c in np.argwhere(edge)]
    spacing_cells = max(3, int(round(float(profile.get("column_spacing_m", 10.0)) / cell)))
    column_ij = _pick_spaced_indices(edge_ij, spacing_cells)

    # Optional interior load-bearing core/columns strictly inside official footprint
    if profile.get("interior_core_columns", True) and interior.any():
        int_ij = [(int(r), int(c)) for r, c in np.argwhere(interior)]
        int_arr = np.asarray(int_ij, dtype=np.float64)
        min_r, min_c = int_arr.min(axis=0)
        max_r, max_c = int_arr.max(axis=0)
        # Place interior columns on a regular lattice at least 3 cells from perimeter piers
        step_r = max(4, spacing_cells)
        step_c = max(4, spacing_cells)
        for rr in range(int(min_r + step_r // 2), int(max_r) + 1, step_r):
            for cc in range(int(min_c + step_c // 2), int(max_c) + 1, step_c):
                if 0 <= rr < rows and 0 <= cc < cols and interior[rr, cc]:
                    if all((rr - o[0]) ** 2 + (cc - o[1]) ** 2 >= 9 for o in column_ij):
                        column_ij.add((rr, cc))
        # Guarantee at least one interior core pier on wide buildings
        if not any(interior[r, c] for r, c in column_ij) and len(int_ij) >= 9:
            center_r, center_c = int(round(float(int_arr[:, 0].mean()))), int(round(float(int_arr[:, 1].mean())))
            best_int = min(int_ij, key=lambda rc: (rc[0] - center_r) ** 2 + (rc[1] - center_c) ** 2)
            column_ij.add(best_int)

    h = float(prop["height"])
    n_levels = max(2, math.ceil(h / cell))
    ys = [cell / 2.0 + j * (h - cell) / (n_levels - 1) for j in range(n_levels)]

    # Determine horizontal story floor slab levels (always includes top roof level n_levels - 1)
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

    # Distinct, player-readable architectural colors when surveyed facade exposes VEC1
    bearing_hex = "#2d3744"   # dark structural steel/concrete piers
    slab_hex = "#87929c"      # architectural floor/roof slab
    glass_hex = "#589ec2"     # cool glazing curtain wall
    decor_hex = "#d69c46"     # warm rooftop signage/cornice accent

    filled_ij = [(int(r), int(c)) for r, c in np.argwhere(filled)]
    column_set = set(column_ij)
    edge_set = set(edge_ij)

    # Precompute non-column edge cells that become facade glazing vs exterior infill wall
    glazing_cells: set[tuple[int, int]] = set()
    for idx_e, (r, c) in enumerate(sorted(edge_set - column_set)):
        # Deterministic bay glazing distribution
        hval = ((r * 73856093) ^ (c * 19349663)) & 0xFF
        if (hval / 255.0) < glazing_ratio:
            glazing_cells.add((r, c))

    for j, y in enumerate(ys):
        is_roof = j == n_levels - 1
        is_slab = j in slab_levels
        podium = y < podium_h
        if is_slab:
            # Every filled cell on a floor/roof slab level is emitted once:
            # column intersections remain struct-bearing (continuous vertical spine),
            # while all other slab cells are struct-slab (walkable horizontal deck).
            for r, c in filled_ij:
                px, pz = float(gx[r, c]), float(gz[r, c])
                if (r, c) in column_set:
                    if is_roof:
                        # Roof cap atop column keeps roof color/walkability while remaining bearing
                        builder.add((px, y, pz), (0, 1, 0), "#", bearing_hex, "struct-bearing")
                    else:
                        builder.add((px, y, pz), (0, 0, 1), "#", bearing_hex, "struct-bearing")
                elif is_roof and rooftop_decor and (r, c) in edge_set and ((r + c) % 3 == 0):
                    # Non-load-bearing rooftop signage/cornice trim on outer rim (never changes height)
                    builder.add((px, y, pz), (0, 1, 0), "#", decor_hex, "struct-decor")
                else:
                    builder.add((px, y, pz), (0, 1, 0), "#", slab_hex, "struct-slab")
        else:
            # Between slabs: emit continuous load-bearing piers + perimeter glazing/exterior wall
            for r, c in sorted(column_set):
                px, pz = float(gx[r, c]), float(gz[r, c])
                builder.add((px, y, pz), (0, 0, 1), "#", bearing_hex, "struct-bearing")
            for r, c in sorted(edge_set - column_set):
                px, pz = float(gx[r, c]), float(gz[r, c])
                # Ground-level sill (j == 0) is exterior wall; upper bays follow glazing_ratio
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
            float((np.ptp(xx) + cell) / 2.0),
            float((np.ptp(zz) + cell) / 2.0),
            "midrise",
            height=h - cell / 2.0,
        )
    )
    return {
        "columns": len(column_set),
        "slab_levels": slab_levels_sorted,
        "story_count": len(slab_levels_sorted),
    }


def building_uses_structural_rules(game, b_ids: np.ndarray) -> bool:
    """Detect generically from compiled glyph roles whether a building uses structural rules."""
    if not len(b_ids):
        return False
    glyphs = game.world.entity.glyphs
    # Sample first/middle/last to avoid O(N) scan
    for idx in (int(b_ids[0]), int(b_ids[len(b_ids) // 2]), int(b_ids[-1])):
        if idx < len(glyphs) and str(glyphs[idx].part).startswith("struct-"):
            return True
    return False


class StructuralSupportGraph:
    """Cached, role-aware face-contact structural graph for ONE building.

    Never scans the rest of the city; enforces:
      1. Strict face-to-face contact (no corner-to-corner or air-gap connections).
      2. Role-aware load flow (glass/decoration never transmit structural load).
      3. Per-story simplified game bearing capacity budget.
      4. Local floor-slab cantilever distance from live grounded load-bearing piers.
      5. Non-structural cladding/glazing/decoration attachment pass.
    """

    __slots__ = (
        "ids",
        "part_id",
        "num_nodes",
        "roles",
        "tiers",
        "tier_y_levels",
        "neighbors",
        "grounded_bearing",
        "grounded_any",
        "authored_bearing_per_tier",
        "bearing_y_rows",
        "min_story_support_ratio",
        "cantilever_max_hops",
        "slab_hop_limit",
        "max_cladding_hops",
        "max_blocks_per_frame",
        "max_voxels_per_frame",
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

        glyphs = game.world.entity.glyphs
        roles = np.full(n, ROLE_EXTERIOR_WALL, dtype=np.uint8)
        for i, gid in enumerate(b_ids.tolist()):
            part = str(glyphs[gid].part) if gid < len(glyphs) else ""
            roles[i] = PART_TO_ROLE.get(part, ROLE_EXTERIOR_WALL)
        self.roles = roles

        pos = game.rasterizer.positions[b_ids]
        half = structures.half_sizes[b_ids]
        hy = np.where((pos[:, 1] > -0.35) & (pos[:, 1] < 0.45), half * 0.28, half)
        extents = np.column_stack((half, hy, half))

        # Strict face-to-face contact graph (reusing 38a1712 exact contact predicate)
        radius = 2.0 * float(half.max(initial=0.6)) + 0.0651
        pairs = cKDTree(pos).query_pairs(radius, p=np.inf, output_type="ndarray")
        rows = [[] for _ in range(n)]
        if len(pairs):
            ii, jj = pairs.T
            overlap = extents[ii] + extents[jj] - np.abs(pos[ii] - pos[jj])
            # Face contact requires non-separation on all 3 axes and meaningful
            # overlap on at least 2 axes (eliminates corner-to-corner & edge-only touch).
            contacts = (overlap >= -0.065).all(axis=1) & ((overlap > 0.018).sum(axis=1) >= 2)
            for a, b in pairs[contacts].tolist():
                rows[a].append(b)
                rows[b].append(a)
        self.neighbors = tuple(tuple(sorted(r)) for r in rows)

        # Share live floor probes with the regular shell solver.
        columns, column_index = np.unique(pos[:, (0, 2)], axis=0, return_inverse=True)
        floors = structures.floor_heights_for_columns(columns)
        for row in np.flatnonzero(np.isnan(floors)):
            floors[row] = game.collision.terrain_height(*map(float, columns[row]))
        bottoms = pos[:, 1].astype(np.float64) - hy.astype(np.float64)
        grounded = bottoms <= floors[column_index] + 0.10
        self.grounded_any = tuple(np.flatnonzero(grounded).tolist())
        self.grounded_bearing = tuple(np.flatnonzero(grounded & (roles == ROLE_LOAD_BEARING)).tolist())

        # Group vertical levels into discrete story tiers using slab Y elevations
        slab_ys = np.unique(np.round(pos[roles == ROLE_FLOOR_SLAB, 1], 2))
        if not len(slab_ys):
            slab_ys = np.array([float(pos[:, 1].max())], dtype=np.float64)
        self.tier_y_levels = tuple(float(v) for v in slab_ys.tolist())

        # Assign each node to its story tier index (0 = ground..slab0, 1 = slab0..slab1, ...)
        tier_thresholds = np.asarray(self.tier_y_levels, dtype=np.float64) + 0.15
        tiers = np.minimum(
            np.searchsorted(tier_thresholds, pos[:, 1], side="left"),
            len(tier_thresholds) - 1,
        ).astype(np.int16)
        self.tiers = tiers

        # Count authored load-bearing column footprint per story tier.
        # Within each tier, use the minimum bearing-cell count across the Y rows
        # of that tier (= number of continuous columns passing through that story).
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
        # Precompute horizontal cross-section rows of load-bearing cells (sorted bottom-up)
        # so cutting >66% of columns at ANY elevation y triggers bottleneck overload above y.
        b_idx_all = np.flatnonzero(roles == ROLE_LOAD_BEARING)
        y_rows_list = []
        if len(b_idx_all):
            y_rounded = np.round(pos[b_idx_all, 1], 2)
            for yv in np.unique(y_rounded):
                row_nodes = b_idx_all[y_rounded == yv]
                y_rows_list.append((float(yv), row_nodes))
        self.bearing_y_rows = tuple(y_rows_list)
        self.last_live_key: bytes | None = None
        self.last_diagnostics: dict[str, Any] = {}

        # Per-slab hop budget = max(configured cantilever_max_hops, authored intact distance).
        # Guarantees intact slabs NEVER self-drop on glass hits, while severing a local pier
        # increases local bay hop distance past its limit and drops ONLY that bay!
        self.slab_hop_limit = self._compute_slab_hop_limits()

    def _compute_slab_hop_limits(self) -> np.ndarray:
        n = self.num_nodes
        roles = self.roles
        nbs = self.neighbors
        dist = np.full(n, -1, dtype=np.int16)
        q = deque()
        for i in range(n):
            if roles[i] == ROLE_LOAD_BEARING:
                dist[i] = 0
                q.append(i)
        while q:
            cur = q.popleft()
            d = int(dist[cur])
            for nb in nbs[cur]:
                if dist[nb] < 0 and roles[nb] == ROLE_FLOOR_SLAB:
                    dist[nb] = d + 1
                    q.append(nb)
        return np.maximum(self.cantilever_max_hops, dist).astype(np.int16)

    def evaluate_support(
        self,
        live: np.ndarray,
        *,
        external_anchors: tuple[int, ...] = (),
    ) -> tuple[np.ndarray, dict[str, Any]]:
        """Evaluate which live nodes remain structurally supported.

        Returns:
          supported: bool array of length num_nodes
          diagnostics: dict with overload_tier, supported_bearing, unsupported_by_role
        """
        n = self.num_nodes
        roles = self.roles
        tiers = self.tiers
        nbs = self.neighbors
        live_b = live.tobytes()

        # 1) Grounded load-bearing skeleton BFS (ONLY through load_bearing + optional
        #    explicit skybridge external anchors; NEVER through glass/wall/decor!)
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
                if live_b[nb] and not bearing_sup[nb] and roles[nb] == ROLE_LOAD_BEARING:
                    bearing_sup[nb] = 1
                    q.append(nb)

        # 2) Simplified game bearing capacity budget (bottom-up per horizontal cross-section y).
        #    If a cross-section carries upper structure above it, its surviving grounded
        #    load-bearing column count must meet min_story_support_ratio.
        overload_tier: int | None = None
        overload_y: float | None = None
        bearing_sup_arr = np.frombuffer(bearing_sup, dtype=np.uint8).astype(bool)
        for yv, row_nodes in self.bearing_y_rows:
            authored = len(row_nodes)
            if authored <= 0:
                continue
            live_c = int(bearing_sup_arr[row_nodes].sum())
            ratio = live_c / float(authored)
            if ratio < self.min_story_support_ratio:
                # Check if there is still live structural mass at or above this elevation
                t_row = int(tiers[row_nodes[0]])
                overload_tier = t_row
                overload_y = yv
                # Sever bearing support at this overloaded cross-section and all rows above it
                for y2, r2 in self.bearing_y_rows:
                    if y2 >= yv - 0.05:
                        bearing_sup_arr[r2] = False
                break

        # Re-verify vertical continuity of surviving bearing nodes after overload cut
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
                    if live_b[nb] and bearing_sup_arr[nb] and not re_sup[nb] and roles[nb] == ROLE_LOAD_BEARING:
                        re_sup[nb] = 1
                        rq.append(nb)
            bearing_sup = re_sup
        else:
            bearing_sup = bytearray(bearing_sup_arr.astype(np.uint8).tobytes())

        # 3) Floor-slab local cantilever support:
        #    A floor slab cell is supported ONLY if its shortest live slab-path to a
        #    surviving grounded load_bearing pier is <= slab_hop_limit[cell].
        supported = bytearray(bearing_sup)
        slab_dist = [-1] * n
        slab_q = deque()
        limits = self.slab_hop_limit
        max_limit = int(limits.max(initial=self.cantilever_max_hops))
        for i in range(n):
            if bearing_sup[i]:
                for nb in nbs[i]:
                    if live_b[nb] and slab_dist[nb] < 0 and roles[nb] == ROLE_FLOOR_SLAB:
                        slab_dist[nb] = 1
                        if 1 <= int(limits[nb]):
                            supported[nb] = 1
                        slab_q.append(nb)
        while slab_q:
            cur = slab_q.popleft()
            nd = slab_dist[cur] + 1
            if nd > max_limit:
                continue
            for nb in nbs[cur]:
                if live_b[nb] and slab_dist[nb] < 0 and roles[nb] == ROLE_FLOOR_SLAB:
                    slab_dist[nb] = nd
                    if nd <= int(limits[nb]):
                        supported[nb] = 1
                    slab_q.append(nb)

        # 4) Non-structural attachment pass (exterior_wall, facade_glazing, decoration):
        #    May attach to surviving load_bearing, surviving floor_slab, or ground,
        #    within max_cladding_hops. Never supports load_bearing or floor_slab.
        clad_q = deque()
        for g in self.grounded_any:
            if live_b[g] and not supported[g] and roles[g] >= ROLE_EXTERIOR_WALL:
                supported[g] = 1
                clad_q.append((g, 0))
        for i in range(n):
            if supported[i] and roles[i] <= ROLE_FLOOR_SLAB:
                for nb in nbs[i]:
                    if live_b[nb] and not supported[nb] and roles[nb] >= ROLE_EXTERIOR_WALL:
                        supported[nb] = 1
                        clad_q.append((nb, 1))
        max_clad = self.max_cladding_hops
        while clad_q:
            cur, dist = clad_q.popleft()
            if dist >= max_clad:
                continue
            nd = dist + 1
            for nb in nbs[cur]:
                if live_b[nb] and not supported[nb] and roles[nb] >= ROLE_EXTERIOR_WALL:
                    supported[nb] = 1
                    clad_q.append((nb, nd))

        sup_arr = np.frombuffer(supported, dtype=np.uint8).astype(bool)
        unsup_mask = live & ~sup_arr
        unsup_by_role = {
            ROLE_NAMES[r]: int((unsup_mask & (roles == r)).sum())
            for r in range(5)
        }
        diag = {
            "part_id": self.part_id,
            "overload_tier": overload_tier,
            "supported_count": int(sup_arr.sum()),
            "unsupported_count": int(unsup_mask.sum()),
            "unsupported_by_role": unsup_by_role,
        }
        self.last_diagnostics = diag
        return sup_arr, diag


def _group_unsupported_segments(
    graph: StructuralSupportGraph,
    unsupported: list[int],
) -> list[list[int]]:
    """Group unsupported nodes into coherent (story tier, connected component) segments.

    Prevents turning individual voxels into independent rigid bodies while keeping
    local floor-bay drops and story-by-story upper collapses visually clear.
    """
    n = graph.num_nodes
    unsup_flag = bytearray(n)
    for i in unsupported:
        unsup_flag[i] = 1
    visited = bytearray(n)
    tiers = graph.tiers
    nbs = graph.neighbors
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

    # Order bottom-to-top so lower severed segments drop first in multi-frame cascades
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
) -> tuple[int, list[list[int]]]:
    """Spawn up to (max_blocks, max_voxels) segments as coherent RigidBlocks.

    Returns (spawned_voxel_count, remaining_segments).
    """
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
        collapsed_blocks.append(
            sd.RigidBlock(
                indices=b_idx,
                base_positions=b_base,
                local_pts=local_pts,
                centroid=centroid,
                velocity=vel,
                omega=omega,
                radius_y=radius_y,
                can_shatter=(len(b_idx) >= sd.SECONDARY_SHATTER_MIN_VOXELS),
            )
        )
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
            remaining=4.2,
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
                return get_building_profile(scene_id, pid)
    return None


def solve_cohesive_structural_collapse(
    game,
    structures,
    building: np.ndarray,
    damage_center: np.ndarray,
    strength: float,
) -> int:
    """Solve role-aware structural collapse for one local building with per-frame debris caps."""
    cache = getattr(game, "_structural_support_graphs", None)
    if cache is None:
        cache = {}
        game._structural_support_graphs = cache
    bkey = int(building[0])
    graph = cache.get(bkey)
    if graph is None:
        mask = game._destructible_env_mask
        limit = min(len(mask), len(game.rasterizer.positions))
        b_ids = building[building < limit]
        b_ids = b_ids[mask[b_ids] & ~game._bonded_mask[b_ids]]
        if not len(b_ids):
            return 0
        profile = _resolve_building_profile(game, b_ids)
        graph = StructuralSupportGraph(game, structures, b_ids, profile)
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

    supported, _diag = graph.evaluate_support(live)
    unsupported = np.flatnonzero(live & ~supported).tolist()
    if not unsupported:
        graph.last_live_key = live_key
        return 0

    # Immediately claim ALL unsupported voxels so collision, rooftop_height, and
    # wall-climbing stop treating detached segments as solid walls on frame 0.
    all_unsup_idx = b_ids[np.asarray(unsupported, dtype=np.intp)]
    game._destruction_claimed[all_unsup_idx] = True
    if getattr(game, "slash_system", None) is not None and getattr(game.slash_system, "claimed", None) is not None:
        valid_c = all_unsup_idx[all_unsup_idx < len(game.slash_system.claimed)]
        game.slash_system.claimed[valid_c] = True
    graph.last_live_key = supported.tobytes()

    segments = _group_unsupported_segments(graph, unsupported)
    spawned, remaining = _spawn_segment_batch(
        game,
        b_ids,
        segments,
        damage_center,
        strength,
        max_blocks=graph.max_blocks_per_frame,
        max_voxels=graph.max_voxels_per_frame,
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
        ))
    return int(len(all_unsup_idx))


def drain_pending_structural_segments(game) -> int:
    """Drain budgeted multi-frame collapse segments (capped per tick)."""
    pending = getattr(game, "_pending_structural_segments", None)
    if not pending or game.rasterizer is None:
        return 0
    b_ids, segments, dc, strength, max_blocks, max_voxels = pending.popleft()
    spawned, remaining = _spawn_segment_batch(
        game,
        b_ids,
        segments,
        dc,
        strength,
        max_blocks=max_blocks,
        max_voxels=max_voxels,
    )
    if remaining:
        pending.appendleft((b_ids, remaining, dc, strength, max_blocks, max_voxels))
    return spawned


def evaluate_explicit_link_anchors(
    scene_id: str,
    part_graphs: dict[str, StructuralSupportGraph],
    part_live: dict[str, np.ndarray],
    positions_by_part: dict[str, np.ndarray],
    *,
    links_override: list[dict[str, Any]] | None = None,
) -> dict[str, tuple[int, ...]]:
    """Compute cross-building anchor nodes ONLY for explicitly configured links.

    Adjacent buildings that merely touch (or have decorative contact) are NEVER
    connected unless declared in explicit_links.
    """
    links = links_override if links_override is not None else get_explicit_links(scene_id)
    anchors: dict[str, list[int]] = {pid: [] for pid in part_graphs}
    for link in links:
        a_id = link.get("from_part_id")
        b_id = link.get("to_part_id")
        if a_id not in part_graphs or b_id not in part_graphs:
            continue
        ga, gb = part_graphs[a_id], part_graphs[b_id]
        la, lb = part_live[a_id], part_live[b_id]
        # Check which side currently has grounded structural support
        sup_a, _ = ga.evaluate_support(la)
        sup_b, _ = gb.evaluate_support(lb)
        pos_a, pos_b = positions_by_part[a_id], positions_by_part[b_id]
        tol = float(link.get("contact_tol_m", 1.35))
        # Only load_bearing or floor_slab nodes (never decoration/glazing) may transfer link load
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
