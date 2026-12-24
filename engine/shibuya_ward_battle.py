"""Full Shibuya Ward (13113) 2025 PLATEAU playable battle map & chunked voxel streamer.

Architecture:
  - Full-ward lightweight geometry (5x5 visual chunks + permanent ward skyline + real 2025 PLATEAU roads/parks/water/rail + N03 boundary)
  - Offline pre-sliced building shells loaded from data/city-maps/shibuya-ward-2025/
  - Per-chunk active vector blocks (3x3 candidates, nearest shells in a fixed-capacity VEC1 slot pool)
  - Persistent sparse destruction ledger keyed by (chunk_key, bldg_id) surviving chunk unload & revisit
  - Velocity look-ahead preloading for high-speed cross-chunk traversal
"""
from __future__ import annotations

from contextvars import ContextVar
import copy
import gzip
import json
import math
import os
import time
import zlib
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import shibuya_scramble_battle as scramble
import ward_interiors
import ward_material_selector
from scene_blueprint import _procedural_building_palette
from city_building_registry import (
    BuildingTier,
    CityBuildingRegistry,
    NonDestructibleReason,
)

SCENE = "shibuya_ward_2025"
REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PACK_DIR = REPO_ROOT / "data" / "city-maps" / "shibuya-ward-2025"

# Fixed-capacity VEC1 environment slot pool (matches tokyo_10km's ~91k scale) so actor glyph indices never shift.
ENV_POOL_CAPACITY = 92_000
SCRAMBLE_FLOOR_TILE = 2.0
FLOOR_Y = -0.28
CHUNK_SIZE = 256.0
ACTIVE_BATTLE_RADIUS = 1   # 3x3 candidate window; only nearest shells fit the active pool
VISUAL_CHUNK_RADIUS = 2    # 5x5 = 1280m x 1280m lightweight architectural shells
LOOKAHEAD_SECONDS = 0.65
REFOCUS_METRES = 80.0  # hysteresis: do not thrash at a tile edge
INTERIOR_HYSTERESIS_METRES = 10.0  # 85m enter / 95m exit hysteresis across all swap triggers
PLAYER_PROTECTED_RADIUS = 160.0  # distant domains use remaining budget, never evicting player-local walls

# Compact part ID lookup (avoids Python string list copying during chunk swaps)
PART_ID_TO_STR = (
    "empty",          # 0
    "road",           # 1
    "path",           # 2
    "concrete",       # 3
    "glass",          # 4
    "podium-concrete",# 5
    "podium-glass",   # 6
    "concrete-cap",   # 7
    ward_interiors.WALK,
    ward_interiors.FURNITURE,
    ward_interiors.DECOR,
)
_INTERIOR_WALK_ID = PART_ID_TO_STR.index(ward_interiors.WALK)
_INTERIOR_DECOR_ID = PART_ID_TO_STR.index(ward_interiors.DECOR)

# Style -> 1024-slot PBR material mapping (wall, glass, roof, podium_wall, color_hex)
STYLE_MATERIALS = {
    0: (2, 9, 5, 24, 0x7a8c99),    # scramble_core
    1: (27, 8, 5, 24, 0x6f8799),   # landmark_tower
    2: (21, 14, 19, 21, 0x6e5442), # shrine_temple (dark cedar + copper/slate roof)
    3: (24, 12, 5, 24, 0x8d959c),  # station_transit (steel/concrete concourse + bright glass)
    4: (21, 12, 5, 21, 0x6c7d6e),  # park_pavilion
    5: (2, 9, 5, 24, 0x878d94),    # commercial_retail
    6: (27, 8, 5, 24, 0x5c6d7e),   # office_highrise
    7: (24, 10, 5, 24, 0x9b958b),  # residential
}


def _hex_to_bgr_u32(hex_color: int) -> int:
    r = (hex_color >> 16) & 0xFF
    g = (hex_color >> 8) & 0xFF
    b = hex_color & 0xFF
    return int(r | (g << 8) | (b << 16))


# PLATEAU supplies massing, not paint. Only ordinary anonymous near shells
# with inferred finishes opt in. Surveyed Scramble facades use a separate compiler.
_INFERRED_FINISH_ZONES = {5: "commercial_neon", 6: "office_ceramic", 7: "residential_brick"}


def _inferred_facade(rec, interior_registry):
    zone = _INFERRED_FINISH_ZONES.get(rec.get("s"))
    if (not zone or rec.get("facade_source", "inferred") != "inferred"
            or rec.get("lm") or rec.get("n") or interior_registry.get(rec["id"])):
        return None
    x, z = rec["x"], rec["z"]
    # ID remains stable if the same building is rebuilt after eviction.
    parcel = zlib.crc32(rec["id"].encode("utf-8"))
    return _procedural_building_palette(
        {"zone": zone, "style": "", "x": x, "z": z}, parcel, 0, 2025,
        anchor=f"#{STYLE_MATERIALS[rec['s']][4]:06x}",
    )


def _point_in_ring(ring: list[list[float]], x: float, z: float) -> bool:
    inside = False
    x0, z0 = ring[-1]
    for x1, z1 in ring:
        if (z0 > z) != (z1 > z):
            if x < (x1 - x0) * (z - z0) / (z1 - z0) + x0:
                inside = not inside
        x0, z0 = x1, z1
    return inside


def _points_in_ring_vec(ring: list[list[float]], xs: np.ndarray, zs: np.ndarray) -> np.ndarray:
    inside = np.zeros_like(xs, dtype=np.bool_)
    x0, z0 = ring[-1]
    for x1, z1 in ring:
        if z0 != z1:
            inside ^= ((z0 > zs) != (z1 > zs)) & (xs < (x1 - x0) * (zs - z0) / (z1 - z0) + x0)
        x0, z0 = x1, z1
    return inside


def _obb_corners(cx: float, cz: float, length: float, width: float, yaw_deg: float) -> list[list[float]]:
    rad = math.radians(yaw_deg)
    c, s = math.cos(rad), math.sin(rad)
    hl, hw = length * 0.5, width * 0.5
    ux, uz = c * hl, -s * hl
    vx, vz = s * hw, c * hw
    return [
        [cx - ux - vx, cz - uz - vz],
        [cx + ux - vx, cz + uz - vz],
        [cx + ux + vx, cz + uz + vz],
        [cx - ux + vx, cz - uz + vz],
    ]


@dataclass
class CompiledBuildingMeta:
    bldg_id: str
    chunk_key: str
    is_scramble: bool
    source_key: str
    cx: float
    cz: float
    half_w: float
    half_d: float
    height: float
    pitch: float
    style: int
    local_start: int
    local_stop: int
    footprint_ring: tuple[tuple[float, float], ...] | None = None
    interior_owner: str = ""
    entrance_support_slots: int = 0
    has_interior: bool = False
    interior_preload_radius: float = 0.0
    frame_key: int = 0


class ChunkDestructionLedger:
    """Sparse persistent destruction state keyed by (chunk_key, bldg_id).

    Survives chunk unload & revisit so damaged buildings never heal into pristine shells.
    """

    def __init__(self):
        self._records: dict[tuple[str, str], dict] = {}

    def clear(self):
        self._records.clear()

    def record_building_state(
        self,
        chunk_key: str,
        bldg_id: str,
        total_voxels: int,
        active_slice: np.ndarray,
        offsets_slice: np.ndarray,
        damage_slice: np.ndarray | None,
        claimed_slice: np.ndarray | None = None,
    ) -> bool:
        destroyed_mask = ~active_slice
        inactive = np.flatnonzero(destroyed_mask)
        off_sq = np.einsum("ij,ij->i", offsets_slice, offsets_slice)
        moved_mask = active_slice & (off_sq > 0.04)
        if claimed_slice is not None:
            # Record even small settled displacements on claimed pieces without vaporizing them.
            moved_mask = moved_mask | (active_slice & claimed_slice & (off_sq > 1e-4))
        moved = np.flatnonzero(moved_mask)
        dmg_idx = np.flatnonzero(damage_slice > 0) if damage_slice is not None else np.empty(0, dtype=np.intp)
        if len(inactive) == 0 and len(moved) == 0 and len(dmg_idx) == 0:
            return False
        key = (chunk_key, bldg_id)
        rec = self._records.get(key)
        if rec is None:
            rec = {"destroyed": set(), "offsets": {}, "damage": {}, "total": int(total_voxels)}
            self._records[key] = rec
        rec["destroyed"].update(int(i) for i in inactive)
        for i in moved:
            ii = int(i)
            o = offsets_slice[ii]
            rec["offsets"][ii] = (float(o[0]), float(o[1]), float(o[2]))
        if damage_slice is not None:
            for i in dmg_idx:
                ii = int(i)
                rec["damage"][ii] = max(rec["damage"].get(ii, 0), int(damage_slice[ii]))
        return True

    def get(self, chunk_key: str, bldg_id: str) -> dict | None:
        return self._records.get((chunk_key, bldg_id))

    def is_damaged(self, chunk_key: str, bldg_id: str) -> bool:
        return (chunk_key, bldg_id) in self._records

    def damaged_ratio(self, chunk_key: str, bldg_id: str) -> float:
        rec = self._records.get((chunk_key, bldg_id))
        if not rec or rec["total"] <= 0:
            return 0.0
        affected = len(rec["destroyed"] | set(rec["offsets"].keys()))
        return min(1.0, affected / rec["total"])

    def damaged_ids_in_chunk(self, chunk_key: str) -> list[str]:
        return [bid for (ck, bid) in self._records if ck == chunk_key]

    def all_damaged_summary(self) -> dict[str, float]:
        return {bid: round(self.damaged_ratio(ck, bid), 3) for (ck, bid) in self._records}

    def __len__(self) -> int:
        return len(self._records)


WARD_ORIENTED_LAYOUT = ContextVar("ward_oriented_layout", default=False)
WARD_SHELL_SPATIAL_INDEX = ContextVar("ward_shell_spatial_index", default=False)

DEFAULT_CLOSED_SHELL_CACHE_LIMIT = 64
DEFAULT_SHELL_INDEX_CELL_SIZE = 128.0
MAX_LOCAL_SHELL_RADIUS = 256.0


def _ring_aabb(
    ring, cx: float, cz: float, half_w: float, half_d: float
) -> tuple[float, float, float, float]:
    if ring:
        xs = [float(p[0]) for p in ring]
        zs = [float(p[1]) for p in ring]
        return (min(xs), max(xs), min(zs), max(zs))
    return (cx - half_w, cx + half_w, cz - half_d, cz + half_d)


class InteriorShellSpatialIndex:
    """Lightweight 2D grid index over visited interior shell metadata (zero voxel arrays)."""

    def __init__(self, cell_size: float = DEFAULT_SHELL_INDEX_CELL_SIZE):
        self.cell_size = max(16.0, float(cell_size))
        self.metas: dict[str, CompiledBuildingMeta] = {}
        self._meta_cells: dict[str, tuple[tuple[int, int], ...]] = {}
        self._meta_center_cell: dict[str, tuple[int, int]] = {}
        self._grid: dict[tuple[int, int], list[str]] = {}
        self._center_grid: dict[tuple[int, int], list[str]] = {}
        self._large_radius_ids: set[str] = set()
        self.max_local_radius: float = 0.0

    def _cell(self, coord: float) -> int:
        return math.floor(coord / self.cell_size)

    def _remove_id(self, bldg_id: str) -> None:
        old_cells = self._meta_cells.pop(bldg_id, ())
        for ck in old_cells:
            bucket = self._grid.get(ck)
            if bucket is not None:
                try:
                    bucket.remove(bldg_id)
                except ValueError:
                    pass
                if not bucket:
                    del self._grid[ck]
        old_center = self._meta_center_cell.pop(bldg_id, None)
        if old_center is not None:
            bucket = self._center_grid.get(old_center)
            if bucket is not None:
                try:
                    bucket.remove(bldg_id)
                except ValueError:
                    pass
                if not bucket:
                    del self._center_grid[old_center]
        self._large_radius_ids.discard(bldg_id)

    def upsert(self, meta: CompiledBuildingMeta) -> None:
        bid = meta.bldg_id
        if bid in self.metas:
            self._remove_id(bid)
        self.metas[bid] = meta
        x0, x1, z0, z1 = _ring_aabb(meta.footprint_ring, meta.cx, meta.cz, meta.half_w, meta.half_d)
        ix0, ix1 = self._cell(x0), self._cell(x1)
        iz0, iz1 = self._cell(z0), self._cell(z1)
        cells: list[tuple[int, int]] = []
        for ix in range(ix0, ix1 + 1):
            for iz in range(iz0, iz1 + 1):
                ck = (ix, iz)
                cells.append(ck)
                self._grid.setdefault(ck, []).append(bid)
        self._meta_cells[bid] = tuple(cells)
        cck = (self._cell(meta.cx), self._cell(meta.cz))
        self._meta_center_cell[bid] = cck
        self._center_grid.setdefault(cck, []).append(bid)
        r = float(meta.interior_preload_radius)
        if r > MAX_LOCAL_SHELL_RADIUS:
            self._large_radius_ids.add(bid)
        elif r > self.max_local_radius:
            self.max_local_radius = r

    def query_point(self, x: float, z: float) -> list[str]:
        bucket = self._grid.get((self._cell(x), self._cell(z)))
        return list(bucket) if bucket else []

    def query_radius(self, x: float, z: float, extra_radius: float = 0.0) -> set[str]:
        radius = self.max_local_radius + max(0.0, float(extra_radius))
        out: set[str] = set()
        if radius > 0.0 or self._center_grid:
            ix0, ix1 = self._cell(x - radius), self._cell(x + radius)
            iz0, iz1 = self._cell(z - radius), self._cell(z + radius)
            for ix in range(ix0, ix1 + 1):
                for iz in range(iz0, iz1 + 1):
                    bucket = self._center_grid.get((ix, iz))
                    if bucket:
                        out.update(bucket)
        if self._large_radius_ids:
            out.update(self._large_radius_ids)
        return out

    def __len__(self) -> int:
        return len(self.metas)


class ShibuyaWardPack:
    """Loaded read-only 2025 Shibuya Ward map pack with cached contiguous compiled chunk shells."""

    oriented_owners = None
    _instance_cache: dict[str, "ShibuyaWardPack"] = {}

    @classmethod
    def load(cls, pack_dir: Path | None = None) -> "ShibuyaWardPack":
        target = (pack_dir or DEFAULT_PACK_DIR).resolve()
        key = str(target)
        cached = cls._instance_cache.get(key)
        if cached is None:
            cached = cls(target, shell_spatial_index=False)
            cls._instance_cache[key] = cached
        # Experimental layouts own caches. Resolve the flag once, not at
        # arbitrary later calls after a ContextVar token is restored.
        if WARD_SHELL_SPATIAL_INDEX.get():
            return cached._fresh_shell_session()
        return cached

    def __init__(
        self,
        pack_dir: Path,
        *,
        shell_spatial_index: bool | None = None,
        closed_shell_cache_limit: int = DEFAULT_CLOSED_SHELL_CACHE_LIMIT,
    ):
        self.pack_dir = pack_dir
        m_path = pack_dir / "shibuya_ward_2025_manifest.json.gz"
        c_path = pack_dir / "shibuya_ward_2025_chunks.json.gz"
        if not m_path.is_file() or not c_path.is_file():
            raise FileNotFoundError(
                f"Missing Shibuya Ward 2025 map pack in {pack_dir}. "
                "Run scripts/tokyo_survey/build_shibuya_ward_map_pack.py or fetch the pack."
            )
        self.manifest = json.loads(gzip.decompress(m_path.read_bytes()))
        self.raw_chunks = json.loads(gzip.decompress(c_path.read_bytes()))
        self.chunk_size = float(self.manifest.get("chunk_size", CHUNK_SIZE))
        self.ward_ring: list[list[float]] = self.manifest["ward_boundary_ring"]
        self.ward_bounds = tuple(float(v) for v in self.manifest["ward_bounds"])
        self._compiled_cache = OrderedDict()
        self._compiled_cache_limit = 1200
        self._core_parts = None
        self.scramble_layout = json.loads((scramble.SURVEY / "scramble_source_layout.json").read_text(encoding="utf-8"))
        self.scramble_allocations = json.loads((scramble.SURVEY / "facades/exported_frontage_allocations.json").read_text(encoding="utf-8"))
        self._scramble_floor_cache = None
        self.interior_registry = ward_interiors.default_registry()
        self._interior_rings: dict[str, list] = {}
        self._closed_interior_shells: OrderedDict[str, tuple] = OrderedDict()
        self._closed_shell_cache_limit = max(4, int(closed_shell_cache_limit))
        self._pinned_closed_shell_ids: set[str] = set()
        self._shell_spatial_index_override = bool(WARD_SHELL_SPATIAL_INDEX.get()) if shell_spatial_index is None else bool(shell_spatial_index)
        self._interior_shell_index = InteriorShellSpatialIndex()
        self._raw_building_lookup: dict[tuple[str, str], dict] = {}
        self.closed_shell_evictions: int = 0
        self.closed_shell_reloads: int = 0
        self.last_occupied_candidates: int = 0
        self._room_arrays_cache: OrderedDict = OrderedDict()
        self._room_arrays_cache_limit = 32

    def shell_spatial_index_enabled(self) -> bool:
        return self._shell_spatial_index_override

    def _fresh_shell_session(self):
        # Only immutable map sources may be shared. Compiled geometry and
        # owner/local ordinal metadata are not reusable between layouts.
        pack = copy.copy(self)
        pack._shell_spatial_index_override = True
        pack._compiled_cache = OrderedDict()
        pack._core_parts = None
        pack._interior_rings = {}
        pack._closed_interior_shells = OrderedDict()
        pack._pinned_closed_shell_ids = set()
        pack._interior_shell_index = InteriorShellSpatialIndex()
        pack._raw_building_lookup = {}
        pack._room_arrays_cache = OrderedDict()
        pack.closed_shell_evictions = pack.closed_shell_reloads = pack.last_occupied_candidates = 0
        return pack

    def _evict_closed_interior_shells(self) -> None:
        if not self.shell_spatial_index_enabled():
            return
        if len(self._closed_interior_shells) <= self._closed_shell_cache_limit:
            return
        evict_keys: list[str] = []
        excess = len(self._closed_interior_shells) - self._closed_shell_cache_limit
        for k in self._closed_interior_shells:
            if len(evict_keys) >= excess:
                break
            if k in self._pinned_closed_shell_ids:
                continue
            evict_keys.append(k)
        for k in evict_keys:
            self._closed_interior_shells.pop(k, None)
            self.closed_shell_evictions += 1

    def get_closed_interior_shell(self, bldg_id: str, *, chunk_key: str = "") -> tuple | None:
        cached = self._closed_interior_shells.get(bldg_id)
        if cached is not None:
            if self.shell_spatial_index_enabled():
                self._closed_interior_shells.move_to_end(bldg_id)
            return cached
        if not self.shell_spatial_index_enabled():
            return None
        meta = self._interior_shell_index.metas.get(bldg_id)
        ck = chunk_key or (meta.chunk_key if meta is not None else "")
        rec = self._raw_building_lookup.get((ck, bldg_id))
        if rec is None and ck in self.raw_chunks:
            for cand in self.raw_chunks[ck].get("b", ()):
                if cand["id"] == bldg_id:
                    rec = cand
                    self._raw_building_lookup[(ck, bldg_id)] = rec
                    break
        # Even when core has >cache_limit rooms, one requested shell is
        # transiently pinned while its exact source geometry is regenerated.
        # Mounted arrays are copied: no persistent pin depends on a live slot.
        self._pinned_closed_shell_ids.add(bldg_id)
        try:
            if rec is not None:
                self._compile_ward_building(rec, ck)
            elif meta is not None and meta.is_scramble:
                self._compile_scramble_shells()
            else:
                return None
            self.closed_shell_reloads += 1
            out = self._closed_interior_shells.get(bldg_id)
            if out is None:
                raise RuntimeError(f"closed interior shell absent after regeneration: {bldg_id}")
            self._closed_interior_shells.move_to_end(bldg_id)
            return out
        finally:
            self._pinned_closed_shell_ids.discard(bldg_id)
            self._evict_closed_interior_shells()

    # A session owns its layout and compiled local ordinals. Never mutate the
    # shared legacy pack or learn directions later as flight paths diverge.
    def oriented_session(self, x, z):
        from building_frames import rectangle_lattice
        pack = self._fresh_shell_session() if self.shell_spatial_index_enabled() else copy.copy(self)
        pack._compiled_cache = OrderedDict()
        pack.frame_bases = [np.eye(3)]
        pack.oriented_owners = {}
        # The pilot is deliberately bounded to the spawn neighbourhood.
        # Prefer measured rings; where only box/yaw exists the result remains inferred.
        cx, cz = math.floor(x / self.chunk_size), math.floor(z / self.chunk_size)
        candidates = sorted(((not bool(r.get("r")), math.hypot(r["x"] - x, r["z"] - z), r["id"], r)
                             for u in range(cx - 1, cx + 2) for v in range(cz - 1, cz + 2)
                             for r in self.raw_chunks.get(f"{u},{v}", {}).get("b", ())
                             if math.hypot(r["x"] - x, r["z"] - z) <= 220),
                            key=lambda row: row[:3])
        for _, _, bid, r in candidates:
            ring = r.get("r") or _obb_corners(r["x"], r["z"], r["l"], r["w"], r["yaw"])
            try:
                _, _, basis = rectangle_lattice([ring], float(r.get("p", 2.4)))
            except ValueError:
                continue
            if min(abs(basis[0, 0]), abs(basis[0, 2])) < .05:
                continue
            key = next((k for k, b in enumerate(pack.frame_bases) if np.max(abs(b - basis)) < 1e-8), None)
            if key is None:
                if len(pack.frame_bases) == 16:
                    continue
                key = len(pack.frame_bases)
                pack.frame_bases.append(basis)
            pack.oriented_owners[bid] = key
        return pack

    def contains_point(self, x: float, z: float, margin: float = 0.0) -> bool:
        """Check if (x, z) is inside Shibuya Ward N03 polygon (with small border margin for straddling landmarks)."""
        x0, z0, x1, z1 = self.ward_bounds
        if x < x0 - margin or x > x1 + margin or z < z0 - margin or z > z1 + margin:
            return False
        if _point_in_ring(self.ward_ring, x, z):
            return True
        if margin > 0.0:
            # Check 4 cardinal offsets at margin so buildings straddling the ward border remain accessible
            for dx, dz in ((margin, 0.0), (-margin, 0.0), (0.0, margin), (0.0, -margin)):
                if _point_in_ring(self.ward_ring, x + dx, z + dz):
                    return True
        return False

    def scramble_floor_arrays(self):
        if self._scramble_floor_cache is not None:
            return self._scramble_floor_cache
        x0, z0, x1, z1 = self.scramble_layout["bounds"]
        xs, zs = np.meshgrid(
            np.arange(x0, x1, SCRAMBLE_FLOOR_TILE) + SCRAMBLE_FLOOR_TILE * 0.5,
            np.arange(z0, z1, SCRAMBLE_FLOOR_TILE) + SCRAMBLE_FLOOR_TILE * 0.5,
        )
        road = np.zeros_like(xs, dtype=np.bool_)
        for rings in self.scramble_layout["roads"]:
            road |= scramble._contains(rings, xs, zs)
        fx = xs.ravel().astype(np.float32)
        fz = zs.ravel().astype(np.float32)
        n = len(fx)
        pos = np.empty((n, 3), dtype=np.float32)
        pos[:, 0] = fx
        pos[:, 1] = FLOOR_Y
        pos[:, 2] = fz
        nrm = np.zeros((n, 3), dtype=np.float32)
        nrm[:, 1] = 1.0
        road_flat = road.ravel()
        c_road = _hex_to_bgr_u32(0x3c444b)
        c_path = _hex_to_bgr_u32(0x99958a)
        col = np.where(road_flat, c_road, c_path).astype(np.uint32)
        mat = np.where(road_flat, 32, 35).astype(np.uint16)
        scl = np.full(n, SCRAMBLE_FLOOR_TILE, dtype=np.float32)
        pids = np.where(road_flat, 1, 2).astype(np.uint8)
        self._scramble_floor_cache = (pos, nrm, col, mat, scl, pids)
        return self._scramble_floor_cache

    def _compile_scramble_shells(self):
        out = []
        for building in sorted(self.scramble_layout["buildings"], key=scramble.part_id):
            pid = scramble.part_id(building)
            src = building["source_key"]
            rec = self.scramble_allocations["allocations"].get(pid, {})
            finish = (rec.get("params") if rec.get("source_group_id") == src else scramble.LANDMARKS.get(src)) or {}
            xs_ring, zs_ring = np.asarray(building["rings"][0]).T
            cell = scramble.CELL
            ax = (np.arange(math.floor(min(xs_ring) / cell), math.ceil(max(xs_ring) / cell)) + 0.5) * cell
            az = (np.arange(math.floor(min(zs_ring) / cell), math.ceil(max(zs_ring) / cell)) + 0.5) * cell
            gx, gz = np.meshgrid(ax, az)
            filled = scramble._contains(building["rings"], gx, gz)
            if not filled.any():
                continue
            pad = np.pad(filled, 1)
            edge = filled & ~(pad[1:-1, :-2] & pad[1:-1, 2:] & pad[:-2, 1:-1] & pad[2:, 1:-1])
            wx, wz = gx[edge].astype(np.float32), gz[edge].astype(np.float32)
            rx, rz = gx[filled].astype(np.float32), gz[filled].astype(np.float32)
            h = float(building["height"])
            interior_tmpl = self.interior_registry.get(pid)
            interior = interior_tmpl.profile if interior_tmpl is not None else None
            n_levels = max(2, math.ceil(h / cell))
            pitch = float(finish.get("upperPitch", finish.get("upperFloorHeight", 3.8)))
            podium_h = float(finish.get("podiumHeight", finish.get("shopHeight", 0.0)))
            c_main = _hex_to_bgr_u32(int(finish.get("color", 0x8897a3)))
            c_pod = _hex_to_bgr_u32(int(finish.get("podiumColor", finish.get("color", 0x8897a3))))
            c_glass = _hex_to_bgr_u32(0x466076)
            c_roof = _hex_to_bgr_u32(0x919da3)
            m_wall = int(finish.get("wall", 2))
            m_glass = int(finish.get("glass", 9))
            m_pwall = int(finish.get("podiumWall", 24))
            m_pglass = int(finish.get("podiumGlass", 9))
            m_roof = int(finish.get("roof", 5))

            lw = len(wx)
            wall_n = lw * (n_levels - 1)
            roof_n = len(rx)
            tot = wall_n + roof_n
            pos = np.empty((tot, 3), dtype=np.float32)
            nrm = np.zeros((tot, 3), dtype=np.float32)
            col = np.empty(tot, dtype=np.uint32)
            mat = np.empty(tot, dtype=np.uint16)
            pids = np.empty(tot, dtype=np.uint8)

            w_grid_mod = (np.floor(wx / cell).astype(np.int32) + np.floor(wz / cell).astype(np.int32)) % 4 != 0
            cursor = 0
            for j in range(n_levels - 1):
                y = cell * 0.5 + j * (h - cell) / (n_levels - 1)
                podium = y < podium_h
                win_band = bool(finish) and y > 1.0 and 0.23 < ((y / pitch) % 1.0) < 0.9
                win_mask = w_grid_mod if win_band else np.zeros(lw, dtype=np.bool_)
                pos[cursor:cursor + lw, 0] = wx
                pos[cursor:cursor + lw, 1] = y
                pos[cursor:cursor + lw, 2] = wz
                nrm[cursor:cursor + lw, 2] = 1.0
                col[cursor:cursor + lw] = np.where(win_mask, c_glass, c_pod if podium else c_main)
                mat[cursor:cursor + lw] = np.where(
                    win_mask,
                    m_pglass if podium else m_glass,
                    m_pwall if podium else m_wall,
                )
                pids[cursor:cursor + lw] = np.where(win_mask, 6 if podium else 4, 5 if podium else 3)
                cursor += lw

            pos[cursor:, 0] = rx
            pos[cursor:, 1] = h - cell * 0.5
            pos[cursor:, 2] = rz
            nrm[cursor:, 1] = 1.0
            col[cursor:] = c_roof
            mat[cursor:] = m_roof
            pids[cursor:] = 7

            meta = CompiledBuildingMeta(
                bldg_id=pid,
                chunk_key="0,0",
                is_scramble=True,
                source_key=src,
                cx=float((rx.max() + rx.min()) * 0.5),
                cz=float((rz.max() + rz.min()) * 0.5),
                half_w=float((np.ptp(rx) + cell) * 0.5),
                half_d=float((np.ptp(rz) + cell) * 0.5),
                height=h,
                pitch=cell,
                style=0,
                local_start=0,
                local_stop=tot,
                footprint_ring=tuple((float(pt[0]), float(pt[1])) for pt in building["rings"][0]),
            )
            if interior_tmpl is not None:
                pos, nrm, col, mat, pids = self._apply_interior_shell_split(
                    pid, meta, building["rings"], cell, wall_n, pos, nrm, col, mat, pids, interior_tmpl
                )
            out.append((meta, pos, nrm, col, mat, np.full(len(pos), cell, dtype=np.float32), pids))
        return out

    def _apply_interior_shell_split(
        self,
        pid: str,
        meta: CompiledBuildingMeta,
        rings: list,
        cell: float,
        wall_n: int,
        pos: np.ndarray,
        nrm: np.ndarray,
        col: np.ndarray,
        mat: np.ndarray,
        pids: np.ndarray,
        interior_tmpl: ward_interiors.RoomTemplate,
    ):
        """Shared portal-carving & closed-shell tail-append for both Scramble and regular Ward buildings."""
        interior = interior_tmpl.profile
        self._interior_rings[pid] = rings
        meta.has_interior = True
        meta.interior_preload_radius = interior_tmpl.preload_radius_m
        meta.entrance_support_slots = ward_interiors.mandatory_support_slots(interior)
        keep = np.ones(len(pos), dtype=np.bool_)
        keep[:wall_n] = ~ward_interiors.portal_mask(interior, *pos[:wall_n].T)
        fill = ~keep
        pos_open, nrm_open, col_open, mat_open, pids_open = (a[keep] for a in (pos, nrm, col, mat, pids))
        pos_closed = np.concatenate((pos_open, pos[fill]), axis=0)
        nrm_closed = np.concatenate((nrm_open, nrm[fill]), axis=0)
        col_closed = np.concatenate((col_open, col[fill]), axis=0)
        mat_closed = np.concatenate((mat_open, mat[fill]), axis=0)
        pids_closed = np.concatenate((pids_open, pids[fill]), axis=0)
        closed_meta = CompiledBuildingMeta(
            bldg_id=meta.bldg_id, chunk_key=meta.chunk_key, is_scramble=meta.is_scramble,
            source_key=meta.source_key, cx=meta.cx, cz=meta.cz, half_w=meta.half_w,
            half_d=meta.half_d, height=meta.height, pitch=meta.pitch, style=meta.style,
            local_start=0, local_stop=len(pos_closed), footprint_ring=meta.footprint_ring,
            has_interior=True, interior_preload_radius=meta.interior_preload_radius,
            entrance_support_slots=meta.entrance_support_slots,
        )
        if self.shell_spatial_index_enabled():
            self._interior_shell_index.upsert(closed_meta)
        self._closed_interior_shells[pid] = (
            closed_meta, pos_closed, nrm_closed, col_closed, mat_closed,
            np.full(len(pos_closed), cell, dtype=np.float32), pids_closed,
        )
        if self.shell_spatial_index_enabled():
            self._closed_interior_shells.move_to_end(pid)
            self._evict_closed_interior_shells()
        meta.local_stop = len(pos_open)
        return pos_open, nrm_open, col_open, mat_open, pids_open

    def compile_room_arrays(
        self,
        bldg_id: str,
        *,
        chunk_key: str = "0,0",
        registry: ward_interiors.InteriorRoomRegistry | None = None,
        include_furniture: bool = True,
        include_decor: bool = True,
        auto_furniture: bool = False,
        wall_pitch: float = 1.2,
    ):
        reg = registry if registry is not None else self.interior_registry
        tmpl = reg.get(bldg_id)
        if tmpl is None:
            return ()
        rings = self._interior_rings.get(bldg_id)
        cache_key = (
            reg,
            bldg_id,
            chunk_key,
            reg.profile_cache_key(tmpl),
            bool(include_furniture),
            bool(include_decor),
            bool(auto_furniture),
            ward_interiors.rfp.layout_geometry_key(rings, wall_pitch),
        )
        cached = self._room_arrays_cache.get(cache_key)
        if cached is not None:
            self._room_arrays_cache.move_to_end(cache_key)
            return cached
        cell = ward_interiors.CELL
        compiled = []
        for part in reg.compile_parts(
            bldg_id,
            include_furniture=include_furniture,
            include_decor=include_decor,
            footprint_rings=rings,
            wall_pitch=wall_pitch,
            auto_furniture=auto_furniture,
            balance_inlay_budget=True,
        ):
            pos = np.asarray([(x, y, z) for x, y, z, *_ in part.glyphs], dtype=np.float32)
            if rings is not None and not scramble._contains(rings, pos[:, 0], pos[:, 2]).all():
                raise ValueError(f"Interior {bldg_id} overlaps the street: {part.id}")
            n = len(pos)
            nrm = np.zeros((n, 3), dtype=np.float32)
            nrm[:, 1] = 1.0
            col = np.asarray([_hex_to_bgr_u32(row[3]) for row in part.glyphs], dtype=np.uint32)
            mat = np.asarray([row[4] for row in part.glyphs], dtype=np.uint16)
            pids = np.asarray([PART_ID_TO_STR.index(row[5]) for row in part.glyphs], dtype=np.uint8)
            x0, _, z0 = pos.min(axis=0)
            x1, y1, z1 = pos.max(axis=0)
            labels = tuple(dict.fromkeys(row[5] for row in part.glyphs))
            if len(labels) != 1:
                raise ValueError(f"Interior component mixed roles: {part.id}")
            meta = CompiledBuildingMeta(
                bldg_id=f"{bldg_id}/interior/{part.id}",
                chunk_key=chunk_key,
                is_scramble=False,
                source_key=labels[0],
                cx=float((x0 + x1) * 0.5),
                cz=float((z0 + z1) * 0.5),
                half_w=float((x1 - x0 + cell) * 0.5),
                half_d=float((z1 - z0 + cell) * 0.5),
                height=float(y1 + cell * 0.5),
                pitch=cell,
                style=0,
                local_start=0,
                local_stop=n,
                interior_owner=bldg_id,
            )
            compiled.append((meta, pos, nrm, col, mat, np.full(n, cell, dtype=np.float32), pids))
        res = tuple(compiled)
        self._room_arrays_cache[cache_key] = res
        while len(self._room_arrays_cache) > self._room_arrays_cache_limit:
            self._room_arrays_cache.popitem(last=False)
        return res

    def _compile_ward_building(self, rec: dict, chunk_key: str):
        cell = float(rec.get("p", 2.4))
        h = max(cell * 1.1, float(rec["h"]))
        ring = rec.get("r") or _obb_corners(rec["x"], rec["z"], rec["l"], rec["w"], rec["yaw"])
        key = self.oriented_owners and self.oriented_owners.get(rec["id"])
        if key:
            from building_frames import rectangle_lattice
            try:
                gx, gz, _ = rectangle_lattice([ring], cell)
                filled = np.ones(gx.shape, dtype=bool)
            except ValueError:
                # Coarsening can make a formerly eligible footprint too thin.
                # Do not silently attach a rotated basis to a legacy layout.
                key = None
        if not key:
            arr = np.asarray(ring, dtype=np.float64)
            xs_r, zs_r = arr[:, 0], arr[:, 1]
            x_lo, x_hi = math.floor(xs_r.min() / cell), math.ceil(xs_r.max() / cell)
            z_lo, z_hi = math.floor(zs_r.min() / cell), math.ceil(zs_r.max() / cell)
            ax = (np.arange(x_lo, x_hi) + 0.5) * cell
            az = (np.arange(z_lo, z_hi) + 0.5) * cell
            if len(ax) == 0 or len(az) == 0:
                ax = np.array([float(rec["x"])])
                az = np.array([float(rec["z"])])
            gx, gz = np.meshgrid(ax, az)
            filled = _points_in_ring_vec(ring, gx, gz)
        if not filled.any():
            rx = np.array([float(rec["x"])], dtype=np.float32)
            rz = np.array([float(rec["z"])], dtype=np.float32)
            wx, wz = rx, rz
        else:
            pad = np.pad(filled, 1)
            edge = filled & ~(pad[1:-1, :-2] & pad[1:-1, 2:] & pad[:-2, 1:-1] & pad[2:, 1:-1])
            wx, wz = gx[edge].astype(np.float32), gz[edge].astype(np.float32)
            rx, rz = gx[filled].astype(np.float32), gz[filled].astype(np.float32)

        n_levels = max(2, math.ceil(h / cell))
        if len(wx) * (n_levels - 1) + len(rx) > 1050 and cell < 4.8:
            rec2 = dict(rec, p=min(5.2, cell * 1.5))
            return self._compile_ward_building(rec2, chunk_key)

        style = int(rec.get("s", 7))
        _, _, _, _, c_hex = STYLE_MATERIALS.get(style, STYLE_MATERIALS[7])
        mat_assign = ward_material_selector.select_ward_building_materials(
            rec, chunk_key, style=style, height=h
        )
        m_wall = mat_assign.wall
        m_glass = mat_assign.glass
        m_roof = mat_assign.roof
        m_pwall = mat_assign.podium
        m_store = mat_assign.storefront
        m_struct = mat_assign.structure
        c_wall = _hex_to_bgr_u32(c_hex)
        c_glass = _hex_to_bgr_u32(0x3a5268 if style != 2 else 0x8b6a44)
        c_roof = _hex_to_bgr_u32(0x526b5c if style == 2 else 0x8a959c)

        palette = _inferred_facade(rec, self.interior_registry)
        c_base = c_accent = c_wall
        edge = None
        pattern = None
        if palette is not None:
            c_wall, c_glass, c_roof, c_base, c_accent = (
                _hex_to_bgr_u32(int(palette[key][1:], 16))
                for key in ("wall_color", "glass_color", "roof_color", "plinth_color", "facade_accent")
            )
            pattern = palette["facade_pattern"]
            if pattern == "edge_bays":
                # Use OBB-relative corners rather than decorating world-grid stripes.
                a = math.radians(rec["yaw"])
                dx, dz = wx - rec["x"], wz - rec["z"]
                u = dx * math.cos(a) - dz * math.sin(a)
                v = dx * math.sin(a) + dz * math.cos(a)
                edge = (np.abs(u) > rec["l"] * .5 - cell * 1.4) & (np.abs(v) > rec["w"] * .5 - cell * 1.4)

        lw = len(wx)
        wall_n = lw * (n_levels - 1)
        roof_n = len(rx)
        tot = wall_n + roof_n
        pos = np.empty((tot, 3), dtype=np.float32)
        nrm = np.zeros((tot, 3), dtype=np.float32)
        col = np.empty(tot, dtype=np.uint32)
        mat = np.empty(tot, dtype=np.uint16)
        pids = np.empty(tot, dtype=np.uint8)

        w_mod = (np.floor(wx / cell).astype(np.int32) + np.floor(wz / cell).astype(np.int32)) % 3 != 0
        cursor = 0
        for j in range(n_levels - 1):
            y = cell * 0.5 + j * (h - cell) / (n_levels - 1)
            is_win = (y > 2.5) and (j % 2 == 1) and (style != 2)
            win_mask = w_mod if is_win else np.zeros(lw, dtype=np.bool_)
            pos[cursor:cursor + lw, 0] = wx
            pos[cursor:cursor + lw, 1] = y
            pos[cursor:cursor + lw, 2] = wz
            nrm[cursor:cursor + lw, 2] = 1.0
            face = c_base if j == 0 else c_wall
            if j > 0 and edge is not None:
                face = np.where(edge, c_accent, c_wall)
            elif j > 0 and pattern == "belt" and j == n_levels // 2:
                face = c_accent
            col[cursor:cursor + lw] = np.where(win_mask, c_glass, face)
            if y < 4.5:
                m_face = m_pwall
                m_win = m_store
            elif n_levels >= 5 and j == n_levels // 2:
                m_face = m_struct
                m_win = m_glass
            else:
                m_face = m_wall
                m_win = m_glass
            mat[cursor:cursor + lw] = np.where(win_mask, m_win, m_face)
            pids[cursor:cursor + lw] = np.where(win_mask, 4, 3)
            cursor += lw

        pos[cursor:, 0] = rx
        pos[cursor:, 1] = h - cell * 0.5
        pos[cursor:, 2] = rz
        nrm[cursor:, 1] = 1.0
        col[cursor:] = c_roof
        mat[cursor:] = m_roof
        pids[cursor:] = 7

        span = cell * (abs(self.frame_bases[key][0, 0]) + abs(self.frame_bases[key][0, 2])) if key else cell
        meta = CompiledBuildingMeta(
            bldg_id=rec["id"],
            frame_key=key or 0,
            chunk_key=chunk_key,
            is_scramble=False,
            source_key=rec.get("lm") or rec["id"],
            cx=float((rx.max() + rx.min()) * 0.5),
            cz=float((rz.max() + rz.min()) * 0.5),
            half_w=float((np.ptp(rx) + span) * 0.5),
            half_d=float((np.ptp(rz) + span) * 0.5),
            height=h,
            pitch=cell,
            style=style,
            local_start=0,
            local_stop=tot,
            footprint_ring=tuple((float(pt[0]), float(pt[1])) for pt in ring),
        )
        interior_tmpl = self.interior_registry.get(meta.bldg_id)
        if interior_tmpl is not None:
            if self.shell_spatial_index_enabled():
                self._raw_building_lookup[(chunk_key, meta.bldg_id)] = rec
            pos, nrm, col, mat, pids = self._apply_interior_shell_split(
                meta.bldg_id, meta, [ring], cell, wall_n, pos, nrm, col, mat, pids, interior_tmpl
            )
        return (meta, pos, nrm, col, mat, np.full(len(pos), cell, dtype=np.float32), pids)

    def occupied_interiors(
        self,
        occupied_points: tuple[tuple[float, float], ...] | list[tuple[float, float]] = (),
    ) -> dict[str, str]:
        """Return {bldg_id: chunk_key} for every interior building currently containing an actor."""
        if not occupied_points:
            return {}
        if self._core_parts is None and any(max(abs(ox), abs(oz)) < 160.0 for ox, oz in occupied_points):
            self._core_parts = self._compile_scramble_shells()
        occupied: dict[str, str] = {}
        if self.shell_spatial_index_enabled():
            checked: set[str] = set()
            for ox, oz in occupied_points:
                for pid in self._interior_shell_index.query_point(ox, oz):
                    if pid in occupied:
                        continue
                    checked.add(pid)
                    meta = self._interior_shell_index.metas.get(pid)
                    if meta is not None and meta.footprint_ring and _point_in_ring(meta.footprint_ring, ox, oz):
                        occupied[pid] = meta.chunk_key
            self.last_occupied_candidates = len(checked)
            return occupied
        self.last_occupied_candidates = len(self._closed_interior_shells)
        for pid, (meta, *_) in self._closed_interior_shells.items():
            if meta.footprint_ring and any(_point_in_ring(meta.footprint_ring, ox, oz) for ox, oz in occupied_points):
                occupied[pid] = meta.chunk_key
        return occupied

    def nearby_buildings(
        self,
        battle_keys,
        x,
        z,
        pinned_points=(),
        damaged_ids=(),
        occupied_points=(),
    ):
        """Allocate whole buildings by distance to player, occupied interiors, or active skill coverage.

        Prioritizes occupied interiors and footprints near the player or inside active
        skill/domain coverage within the fixed VEC1 slot budget rather than arbitrary chunk order.
        """
        occ_interiors = self.occupied_interiors(occupied_points)
        in_core = max(abs(x), abs(z)) < 160 or any(
            math.hypot(px, pz) - pr < 160 for px, pz, pr in pinned_points
        )
        if "0,0" in battle_keys:
            if in_core:
                if self._core_parts is None:
                    self._core_parts = self._compile_scramble_shells()
                yield from self._core_parts
            elif occ_interiors:
                if self._core_parts is None:
                    self._core_parts = self._compile_scramble_shells()
                for item in self._core_parts:
                    if item[0].bldg_id in occ_interiors:
                        yield item
        candidates = []
        for key in battle_keys:
            for rec in self.raw_chunks.get(key, {}).get("b", ()):
                # conservative circumscribed circle also includes rotated corners
                half_diag = 0.5 * math.hypot(rec["l"], rec["w"])
                d = math.hypot(x - rec["x"], z - rec["z"]) - half_diag
                min_dp = math.inf
                for px, pz, pr in pinned_points:
                    dp = math.hypot(px - rec["x"], pz - rec["z"]) - pr - half_diag
                    if dp < min_dp:
                        min_dp = dp
                if rec["id"] in occ_interiors:
                    # Tier -1: Occupied interior building; never unloaded or evicted while an actor is inside.
                    candidates.append((-1, d, key, rec["id"], rec))
                elif d < PLAYER_PROTECTED_RADIUS or rec["id"] in damaged_ids:
                    # Tier 0: Player-local protected zone or already-breached building; never evicted or plugged.
                    candidates.append((0, d, key, rec["id"], rec))
                elif min_dp <= 0.0:
                    # Tier 1: Active domain/skill coverage uses remaining slot budget.
                    candidates.append((1, min_dp, key, rec["id"], rec))
                elif d < 325.0:
                    # Tier 2: Outer buildings sorted by distance to player.
                    candidates.append((2, d, key, rec["id"], rec))
        candidates.sort(key=lambda c: c[:4])
        for _, _, key, bid, rec in candidates:
            item = self._compiled_cache.get(bid)
            if item is None:
                item = self._compile_ward_building(rec, key)
                self._compiled_cache[bid] = item
                if len(self._compiled_cache) > self._compiled_cache_limit:
                    self._compiled_cache.popitem(last=False)
            else:
                self._compiled_cache.move_to_end(bid)
            yield item


class ShibuyaWardStreamer:
    """Manages active 3x3 destructible voxel chunks + 5x5 visual chunks + destruction persistence."""

    def __init__(
        self,
        pack: ShibuyaWardPack | None = None,
        *,
        furniture_enabled: bool = True,
        interior_registry: ward_interiors.InteriorRoomRegistry | None = None,
    ):
        self.pack = pack or ShibuyaWardPack.load()
        self.furniture_enabled = bool(furniture_enabled)
        # Opt-in at server start: never silently remove a player-facing inlay.
        self.auto_furniture_enabled = os.environ.get("VW_ROOM_FURNITURE_V2", "0") == "1"
        self.interior_registry = interior_registry if interior_registry is not None else self.pack.interior_registry
        self.active_room_ids: set[str] = set()
        self.active_furniture_ids: list[str] = []
        self.omitted_decor_rooms: set[str] = set()
        self.ledger = ChunkDestructionLedger()
        self.registry = CityBuildingRegistry(SCENE)
        self.chunk_size = self.pack.chunk_size
        self.focus_chunk: tuple[int, int] | None = None
        self.active_battle_keys: tuple[str, ...] = ()
        self.visual_keys: frozenset[str] = frozenset()
        self._published_visual_keys: frozenset[str] | None = None
        self._published_damage_rev: int = -1
        self._published_swap = -1
        self.active_center = None
        self._damage_rev: int = 0
        self.active_parts: list[dict] = []
        self.scramble_floor_count: int = 0
        self.used_voxels: int = 0
        self.swap_count: int = 0
        self.last_swap_ms: float = 0.0
        self.last_interior_load_ms: float = 0.0
        self.last_transition_candidates: int = 0
        self.swap_times_ms: list[float] = []
        # Reusable contiguous scratch buffers for zero-allocation chunk swaps
        self._buf_pos = np.zeros((ENV_POOL_CAPACITY, 3), dtype=np.float32)
        self._buf_nrm = np.zeros((ENV_POOL_CAPACITY, 3), dtype=np.float32)
        self._buf_col = np.zeros(ENV_POOL_CAPACITY, dtype=np.uint32)
        self._buf_mat = np.zeros(ENV_POOL_CAPACITY, dtype=np.uint16)
        self._buf_scl = np.full(ENV_POOL_CAPACITY, 1.2, dtype=np.float32)
        self._buf_active = np.zeros(ENV_POOL_CAPACITY, dtype=np.bool_)
        self._buf_offsets = np.zeros((ENV_POOL_CAPACITY, 3), dtype=np.float32)
        self._buf_damage = np.zeros(ENV_POOL_CAPACITY, dtype=np.uint8)
        self._buf_solid = np.zeros(ENV_POOL_CAPACITY, dtype=np.bool_)
        self._buf_pids = np.zeros(ENV_POOL_CAPACITY, dtype=np.uint8)

    def reset(self):
        self.ledger.clear()
        self.registry.clear()
        self.active_room_ids.clear()
        self.active_furniture_ids.clear()
        self.omitted_decor_rooms.clear()
        self.focus_chunk = None
        self.active_battle_keys = ()
        self.visual_keys = frozenset()
        self._published_visual_keys = None
        self._published_damage_rev = -1
        self._published_swap = -1
        self.active_center = None
        self._damage_rev = 0
        self.active_parts = []
        self.scramble_floor_count = 0
        self.used_voxels = 0
        self.swap_count = 0
        self.last_swap_ms = 0.0
        self.last_interior_load_ms = 0.0
        self.last_transition_candidates = 0
        self.swap_times_ms.clear()

    def point_chunk(self, x: float, z: float) -> tuple[int, int]:
        return math.floor(x / self.chunk_size), math.floor(z / self.chunk_size)

    def _window_keys(self, cx: int, cz: int, radius: int) -> set[str]:
        keys = set()
        for dx in range(-radius, radius + 1):
            for dz in range(-radius, radius + 1):
                k = f"{cx + dx},{cz + dz}"
                if k in self.pack.raw_chunks or k == "0,0":
                    keys.add(k)
        return keys

    def pinned_battle_keys(
        self,
        pinned_points: list[tuple[float, float, float]] = (),
    ) -> set[str]:
        keys: set[str] = set()
        for px, pz, pr in pinned_points:
            x0, x1 = math.floor((px - pr) / self.chunk_size), math.floor((px + pr) / self.chunk_size)
            z0, z1 = math.floor((pz - pr) / self.chunk_size), math.floor((pz + pr) / self.chunk_size)
            for bx in range(x0, x1 + 1):
                for bz in range(z0, z1 + 1):
                    k = f"{bx},{bz}"
                    if k in self.pack.raw_chunks or k == "0,0":
                        keys.add(k)
        return keys

    def compute_desired_battle_keys(
        self,
        x: float,
        z: float,
        vx: float = 0.0,
        vz: float = 0.0,
        pinned_points: list[tuple[float, float, float]] = (),
        occupied_points: tuple[tuple[float, float], ...] | list[tuple[float, float]] = (),
    ) -> tuple[tuple[int, int], tuple[str, ...]]:
        cx, cz = self.point_chunk(x, z)
        keys = self._window_keys(cx, cz, ACTIVE_BATTLE_RADIUS)
        speed = math.hypot(vx, vz)
        if speed > 8.0:
            lx, lz = x + vx * LOOKAHEAD_SECONDS, z + vz * LOOKAHEAD_SECONDS
            lcx, lcz = self.point_chunk(lx, lz)
            if (lcx, lcz) != (cx, cz):
                keys.update(self._window_keys(lcx, lcz, ACTIVE_BATTLE_RADIUS))
        if pinned_points:
            keys.update(self.pinned_battle_keys(pinned_points))
        for ckey in self.pack.occupied_interiors(occupied_points).values():
            if ckey in self.pack.raw_chunks or ckey == "0,0":
                keys.add(ckey)
        ordered = []
        if "0,0" in keys:
            ordered.append("0,0")
        center_k = f"{cx},{cz}"
        if center_k in keys and center_k not in ordered:
            ordered.append(center_k)
        for k in sorted(keys):
            if k not in ordered:
                ordered.append(k)
        return (cx, cz), tuple(ordered)

    def snapshot_active_destruction(self, game, *, first_hits_only=False) -> int:
        rasterizer = getattr(game, "rasterizer", None)
        if rasterizer is None or not self.active_parts:
            return 0
        damage = getattr(game, "_destruction_damage", None)
        claimed = getattr(game, "_destruction_claimed", None)
        newly_recorded = 0
        start, stop = self.scramble_floor_count, self.used_voxels
        off = rasterizer.offsets[start:stop]
        dirty = ~rasterizer.active[start:stop] | (np.einsum("ij,ij->i", off, off) > .04)
        if claimed is not None:
            dirty |= claimed[start:stop]
        if damage is not None:
            dirty |= damage[start:stop] > 0
        if not dirty.any():
            return 0
        for part in self.active_parts:
            if first_hits_only and part["damaged"]:
                continue
            s, e = part["start"], part["stop"]
            if not dirty[s-start:e-start].any():
                continue
            changed = self.ledger.record_building_state(
                part["chunk_key"],
                part["bldg_id"],
                e - s,
                rasterizer.active[s:e],
                rasterizer.offsets[s:e],
                damage[s:e] if damage is not None else None,
                claimed[s:e] if claimed is not None else None,
            )
            if changed:
                ratio = self.ledger.damaged_ratio(part["chunk_key"], part["bldg_id"])
                self.registry.mark_damaged(part["bldg_id"], ratio)
                if not part["damaged"]:
                    part["damaged"] = True
                    newly_recorded += 1
        if newly_recorded:
            self._damage_rev += 1
        return newly_recorded

    def build_active_arrays(
        self,
        battle_keys: tuple[str, ...],
        x: float,
        z: float,
        *,
        pinned_points: list[tuple[float, float, float]] = (),
        occupied_points: tuple[tuple[float, float], ...] | list[tuple[float, float]] = (),
    ):
        self.active_center = (x, z)
        self.registry.clear()
        t0 = time.perf_counter()
        pos = self._buf_pos
        nrm = self._buf_nrm
        col = self._buf_col
        mat = self._buf_mat
        scl = self._buf_scl
        active = self._buf_active
        offsets = self._buf_offsets
        damage = self._buf_damage
        solid = self._buf_solid
        pids = self._buf_pids

        active.fill(False)
        offsets.fill(0.0)
        damage.fill(0)
        solid.fill(False)
        pids.fill(0)

        cursor = 0
        # Keep the station ground in fixed slots so a road slot can never
        # become a wall on a chunk swap. Other districts use flat ground.
        fpos, fnrm, fcol, fmat, fscl, fpids = self.pack.scramble_floor_arrays()
        scramble_floor_count = cursor = len(fpos)
        pos[:cursor], nrm[:cursor], col[:cursor] = fpos, fnrm, fcol
        mat[:cursor], scl[:cursor], pids[:cursor] = fmat, fscl, fpids
        active[:cursor] = True
        active_parts = []
        colliders_meta = []
        proxy_colliders_meta = []
        damaged_ids = {bid for (_ck, bid) in self.ledger._records}
        open_interiors = set()
        active_furniture_ids = []
        omitted_decor_rooms = set()
        interior_load_s = 0.0

        def _mount_part(mb, mbp, mbn, mbc, mbm, mbs, mbi, *, live_apertures: bool = False) -> bool:
            nonlocal cursor
            m_needed = len(mbp)
            ms, me = cursor, cursor + m_needed
            if me > ENV_POOL_CAPACITY:
                return False
            mrec = self.ledger.get(mb.chunk_key, mb.bldg_id)
            mdmg = self.ledger.damaged_ratio(mb.chunk_key, mb.bldg_id) if mrec is not None else 0.0
            pos[ms:me], nrm[ms:me], col[ms:me] = mbp, mbn, mbc
            mat[ms:me], scl[ms:me], pids[ms:me] = mbm, mbs, mbi
            active[ms:me] = True
            solid[ms:me] = mbi != _INTERIOR_DECOR_ID
            if mrec is not None:
                inactive = np.fromiter(
                    (li for li in mrec["destroyed"] if 0 <= li < m_needed),
                    dtype=np.intp,
                )
                if len(inactive):
                    active[ms + inactive] = False
                    solid[ms + inactive] = False
                for li, off in mrec["offsets"].items():
                    if 0 <= li < m_needed and active[ms + li]:
                        offsets[ms + li] = off
                for li, dval in mrec["damage"].items():
                    if 0 <= li < m_needed:
                        damage[ms + li] = dval
            self.registry.register_destructible(
                mb.bldg_id,
                chunk_key=mb.chunk_key,
                cx=mb.cx,
                cz=mb.cz,
                half_w=mb.half_w,
                half_d=mb.half_d,
                height=mb.height,
                slot_start=ms,
                slot_stop=me,
                damaged=mrec is not None,
                damaged_ratio=mdmg,
                source_key=mb.source_key,
            )
            active_parts.append({
                "bldg_id": mb.bldg_id, "chunk_key": mb.chunk_key,
                "is_scramble": mb.is_scramble, "source_key": mb.source_key,
                "start": ms, "stop": me, "damaged": mrec is not None,
                "tier": BuildingTier.DESTRUCTIBLE_ENTITY.value,
                **({"frame_key": mb.frame_key} if mb.frame_key else {}),
                **({"live_apertures": True} if live_apertures else {}),
            })
            colliders_meta.append((
                mb.cx, mb.cz, mb.half_w, mb.half_d, mb.height - mb.pitch * 0.5,
                ms, me,
                "interior-walk" if mbi[0] == _INTERIOR_WALK_ID else
                "interior-decor" if mbi[0] == _INTERIOR_DECOR_ID else
                "midrise" if mb.height < 60 else "skyscraper",
            ))
            cursor = me
            return True

        for b, bp, bn, bc, bm, bs, bi in self.pack.nearby_buildings(
            battle_keys, x, z, pinned_points=pinned_points, damaged_ids=damaged_ids, occupied_points=occupied_points
        ):
            was_open = b.bldg_id in self.active_room_ids
            room_occupied = bool(
                b.has_interior
                and b.footprint_ring
                and (
                    _point_in_ring(b.footprint_ring, x, z)
                    or any(_point_in_ring(b.footprint_ring, ox, oz) for ox, oz in occupied_points)
                )
            )
            room_threshold = b.interior_preload_radius + (INTERIOR_HYSTERESIS_METRES if was_open else 0.0)
            near_room = bool(
                b.has_interior
                and (room_occupied or math.hypot(b.cx - x, b.cz - z) <= room_threshold)
            )
            if b.has_interior and not near_room:
                closed_shell = self.pack.get_closed_interior_shell(b.bldg_id, chunk_key=b.chunk_key)
                if closed_shell is not None:
                    b, bp, bn, bc, bm, bs, bi = closed_shell
                elif self.pack.shell_spatial_index_enabled():
                    raise RuntimeError(f"cannot mount unready interior without closed shell: {b.bldg_id}")
            needed = len(bp)
            rec = self.ledger.get(b.chunk_key, b.bldg_id)
            dmg_ratio = self.ledger.damaged_ratio(b.chunk_key, b.bldg_id) if rec is not None else 0.0
            required = needed + (b.entrance_support_slots if near_room else 0)
            if cursor + required > ENV_POOL_CAPACITY:
                # Never let an intact building turn into air when the voxel budget is full:
                # mount a lightweight COLLISION_PROXY collider under the same canonical bldg_id.
                self.registry.register_collision_proxy(
                    b.bldg_id,
                    chunk_key=b.chunk_key,
                    cx=b.cx,
                    cz=b.cz,
                    half_w=b.half_w,
                    half_d=b.half_d,
                    height=b.height,
                    reason=NonDestructibleReason.SLOT_BUDGET_EXCEEDED,
                    required_slots=required,
                    source_key=b.source_key,
                )
                if rec is not None:
                    self.registry.mark_damaged(b.bldg_id, dmg_ratio)
                proxy_colliders_meta.append(
                    (b.cx, b.cz, b.half_w, b.half_d, max(2.0, b.height - b.pitch * 0.5),
                     "proxy-midrise" if b.height < 60 else "proxy-skyscraper",
                     b.footprint_ring)
                )
                continue
            _mount_part(b, bp, bn, bc, bm, bs, bi, live_apertures=near_room)
            if near_room:
                _t_room = time.perf_counter()
                open_interiors.add(b.bldg_id)
                room_kwargs = dict(
                    chunk_key=b.chunk_key,
                    registry=self.interior_registry,
                    include_furniture=self.furniture_enabled,
                    include_decor=True,
                    wall_pitch=float(b.pitch),
                )
                room = self.pack.compile_room_arrays(b.bldg_id, **room_kwargs)
                # If the full legacy room would not fit, keep its existing
                # support/furniture/optional-decor ordering and skip the trial.
                if (self.auto_furniture_enabled and self.furniture_enabled
                        and cursor + sum(len(r[1]) for r in room) <= ENV_POOL_CAPACITY):
                    trial = self.pack.compile_room_arrays(b.bldg_id, auto_furniture=True, **room_kwargs)
                    if sum(len(r[1]) for r in trial) == sum(len(r[1]) for r in room):
                        room = trial
                for rb, rbp, rbn, rbc, rbm, rbs, rbi in room:
                    if _mount_part(rb, rbp, rbn, rbc, rbm, rbs, rbi):
                        if rbi[0] != _INTERIOR_DECOR_ID and rbi[0] != _INTERIOR_WALK_ID:
                            active_furniture_ids.append(rb.bldg_id)
                    elif rbi[0] == _INTERIOR_DECOR_ID:
                        omitted_decor_rooms.add(b.bldg_id)
                interior_load_s += time.perf_counter() - _t_room
        self.last_interior_load_ms = interior_load_s * 1000.0
        self.active_room_ids = open_interiors
        self.active_furniture_ids = active_furniture_ids
        self.omitted_decor_rooms = omitted_decor_rooms
        pos[cursor:] = 0
        mat[cursor:] = 0
        scl[cursor:] = 0
        self.active_battle_keys = battle_keys
        self.active_parts = active_parts
        self.scramble_floor_count = scramble_floor_count
        self.used_voxels = cursor
        self.swap_count += 1
        self.last_swap_ms = (time.perf_counter() - t0) * 1000.0
        self.swap_times_ms.append(self.last_swap_ms)
        del self.swap_times_ms[:-128]
        return {
            "pos": pos,
            "nrm": nrm,
            "col": col,
            "mat": mat,
            "scl": scl,
            "active": active,
            "offsets": offsets,
            "damage": damage,
            "solid": solid,
            "pids": pids,
            "colliders_meta": colliders_meta,
            "proxy_colliders_meta": proxy_colliders_meta,
            "used": cursor,
        }

    def interior_transition_needed(
        self,
        x: float,
        z: float,
        *,
        hysteresis_m: float = INTERIOR_HYSTERESIS_METRES,
        occupied_points: tuple[tuple[float, float], ...] | list[tuple[float, float]] = (),
    ) -> bool:
        """Return True when crossing an interior's preload/exit threshold requires swapping closed/open shells."""
        if self.pack.shell_spatial_index_enabled():
            idx = self.pack._interior_shell_index
            candidates = idx.query_radius(x, z, extra_radius=hysteresis_m)
            candidates.update(idx.query_point(x, z))
            for ox, oz in occupied_points:
                candidates.update(idx.query_point(ox, oz))
            candidates.update(self.active_room_ids)
            self.last_transition_candidates = len(candidates)
            for pid in candidates:
                meta = idx.metas.get(pid)
                if meta is None:
                    continue
                d = math.hypot(meta.cx - x, meta.cz - z)
                is_open = pid in self.active_room_ids
                occupied = bool(
                    meta.footprint_ring
                    and (
                        _point_in_ring(meta.footprint_ring, x, z)
                        or any(_point_in_ring(meta.footprint_ring, ox, oz) for ox, oz in occupied_points)
                    )
                )
                if not is_open and (occupied or d <= meta.interior_preload_radius):
                    entry = self.registry.get(pid)
                    if entry is None or entry.tier == BuildingTier.DESTRUCTIBLE_ENTITY:
                        return True
                elif is_open and not occupied and d > meta.interior_preload_radius + hysteresis_m:
                    return True
            return False
        self.last_transition_candidates = len(self.pack._closed_interior_shells)
        for pid, (meta, *_) in self.pack._closed_interior_shells.items():
            d = math.hypot(meta.cx - x, meta.cz - z)
            is_open = pid in self.active_room_ids
            occupied = bool(
                meta.footprint_ring
                and (
                    _point_in_ring(meta.footprint_ring, x, z)
                    or any(_point_in_ring(meta.footprint_ring, ox, oz) for ox, oz in occupied_points)
                )
            )
            if not is_open and (occupied or d <= meta.interior_preload_radius):
                entry = self.registry.get(pid)
                if entry is None or entry.tier == BuildingTier.DESTRUCTIBLE_ENTITY:
                    return True
            elif is_open and not occupied and d > meta.interior_preload_radius + hysteresis_m:
                return True
        return False

    def update_visual_window(self, cx: int, cz: int):
        self.focus_chunk = (cx, cz)
        self.visual_keys = frozenset(self._window_keys(cx, cz, VISUAL_CHUNK_RADIUS))

    def consume_payload(self, *, force_full: bool = False) -> dict:
        if self.focus_chunk is None:
            return {}
        swap_changed = self.swap_count != self._published_swap
        self._published_swap = self.swap_count
        if force_full or self._published_visual_keys is None:
            self._published_visual_keys = self.visual_keys
            self._published_damage_rev = self._damage_rev
            chunks_data = {k: self.pack.raw_chunks[k] for k in sorted(self.visual_keys) if k in self.pack.raw_chunks}
            return {
                "shibuya_ward": {
                    "schema": self.pack.manifest["schema"],
                    "region": self.pack.manifest["region"],
                    "data_version": self.pack.manifest["data_version"],
                    "chunk_size": self.chunk_size,
                    "ward_bounds": self.pack.manifest["ward_bounds"],
                    "ward_area_km2": self.pack.manifest["ward_area_km2"],
                    "ward_boundary_ring": self.pack.manifest["ward_boundary_ring"],
                    "scramble_core_bounds": self.pack.manifest["scramble_core_bounds"],
                    "skyline": self.pack.manifest["skyline"],
                    "featured_landmarks": self.pack.manifest["featured_landmarks"],
                    "overview_ground": self.pack.manifest["overview_ground"],
                    "coverage": self.pack.manifest["coverage_and_limitations"],
                    "focus_chunk": list(self.focus_chunk),
                    "active_battle_chunks": list(self.active_battle_keys),
                    "chunks": chunks_data,
                    "damaged": self.ledger.all_damaged_summary(),
                    "battle_ownership": self.ownership_manifest(),
                }
            }

        prev = self._published_visual_keys
        added = sorted(self.visual_keys - prev)
        removed = sorted(prev - self.visual_keys)
        dmg_changed = self._damage_rev != self._published_damage_rev
        if not added and not removed and not dmg_changed and not swap_changed:
            return {}
        self._published_visual_keys = self.visual_keys
        self._published_damage_rev = self._damage_rev
        return {
            "shibuya_ward_delta": {
                "focus_chunk": list(self.focus_chunk),
                "active_battle_chunks": list(self.active_battle_keys),
                "add": {k: self.pack.raw_chunks[k] for k in added if k in self.pack.raw_chunks},
                "remove": removed,
                "damaged": self.ledger.all_damaged_summary(),
                **({"battle_ownership": self.ownership_manifest()} if swap_changed or dmg_changed else {}),
            }
        }

    def ownership_manifest(self) -> dict:
        return {
            "floor_count": self.scramble_floor_count,
            "tile": SCRAMBLE_FLOOR_TILE,
            "floor_y": FLOOR_Y,
            "used_voxels": self.used_voxels,
            "pool_capacity": ENV_POOL_CAPACITY,
            "active_battle_chunks": list(self.active_battle_keys),
            "parts": [
                {
                    "bldg_id": p["bldg_id"],
                    "chunk_key": p["chunk_key"],
                    "is_scramble": p["is_scramble"],
                    "source_key": p["source_key"],
                    "start": p["start"],
                    "stop": p["stop"],
                    "damaged": p["damaged"],
                    "tier": p.get("tier", BuildingTier.DESTRUCTIBLE_ENTITY.value),
                    **({"live_apertures": True} if p.get("live_apertures") else {}),
                }
                for p in self.active_parts
            ],
            "registry_summary": self.registry.summary(),
        }


DEFAULT_FURNITURE_ENABLED = True


def compile_initial_pool(builder, blueprint):
    """Allocate the fixed-capacity environment pool in WorldData during scene_blueprint.build_scene_world."""
    pack = ShibuyaWardPack.load()
    sx, sz = float(blueprint.start[0]), float(blueprint.start[1])
    if WARD_ORIENTED_LAYOUT.get():
        pack = pack.oriented_session(sx, sz)
    streamer = ShibuyaWardStreamer(pack, furniture_enabled=DEFAULT_FURNITURE_ENABLED)
    (cx, cz), battle_keys = streamer.compute_desired_battle_keys(sx, sz)
    streamer.update_visual_window(cx, cz)
    arrs = streamer.build_active_arrays(battle_keys, sx, sz)

    import glyph_vectors
    pos = arrs["pos"]
    nrm = arrs["nrm"]
    col = arrs["col"]
    pids = arrs["pids"]
    glyphs = builder.glyphs
    GV = glyph_vectors.GlyphVector
    for i in range(ENV_POOL_CAPACITY):
        pstr = PART_ID_TO_STR[int(pids[i])]
        c = int(col[i])
        r = c & 0xFF
        g = (c >> 8) & 0xFF
        b = (c >> 16) & 0xFF
        glyphs.append(GV(
            position=(float(pos[i, 0]), float(pos[i, 1]), float(pos[i, 2])),
            normal=(float(nrm[i, 0]), float(nrm[i, 1]), float(nrm[i, 2])),
            char="#" if pstr not in ("road", "path", "empty") else ".",
            color=f"#{r:02x}{g:02x}{b:02x}",
            part=pstr,
        ))
    blueprint.props[:] = []
    return streamer, arrs


_RUNTIME_REGISTRY: dict[int, tuple[ShibuyaWardStreamer, dict]] = {}


def register_runtime(world_data, streamer: ShibuyaWardStreamer, initial_arrays: dict):
    _RUNTIME_REGISTRY[id(world_data)] = (streamer, initial_arrays)


def get_runtime(world_data) -> tuple[ShibuyaWardStreamer | None, dict | None]:
    return _RUNTIME_REGISTRY.get(id(world_data), (None, None))


def release_runtime(world_data):
    _RUNTIME_REGISTRY.pop(id(world_data), None)
