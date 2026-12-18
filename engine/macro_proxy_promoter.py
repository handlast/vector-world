"""Reusable outer-proxy promotion pool & persistent destruction ledger.

Promotes nearby outer COLLISION_PROXY buildings (e.g. tokyo_10km MacroDistrictStreamer
boxes, and future districts like Shinjuku) into fixed-budget DESTRUCTIBLE_ENTITY voxel
slices using the same CityBuildingRegistry and ChunkDestructionLedger authority as
shibuya_ward_2025, without shifting actor glyph indices or per-building special cases.
"""
from __future__ import annotations

import math
from collections import OrderedDict

import numpy as np

from city_building_registry import (
    BuildingAuthorityRecord,
    BuildingTier,
    NonDestructibleReason,
)
from shibuya_ward_battle import ChunkDestructionLedger, PART_ID_TO_STR, _hex_to_bgr_u32

PROMO_POOL_CAPACITY = 4_096
DEFAULT_PROMOTE_RADIUS = 65.0
DEFAULT_DEMOTE_RADIUS = 95.0
MAX_BUILDING_SLOTS = 960

_PROMO_RUNTIME_REGISTRY: dict[int, tuple[int, int]] = {}


def reserve(builder, capacity: int = PROMO_POOL_CAPACITY) -> tuple[int, int]:
    """Append fixed-capacity inactive empty slots at the tail of environment glyphs."""
    import glyph_vectors

    base = len(builder.glyphs)
    GV = glyph_vectors.GlyphVector
    for _ in range(int(capacity)):
        builder.glyphs.append(
            GV(
                position=(0.0, -999.0, 0.0),
                normal=(0.0, 1.0, 0.0),
                char=".",
                color="#000000",
                part="empty",
            )
        )
    return base, int(capacity)


def register_runtime(world_data, base: int, capacity: int) -> None:
    _PROMO_RUNTIME_REGISTRY[id(world_data)] = (int(base), int(capacity))


def get_runtime(world_data) -> tuple[int, int] | None:
    return _PROMO_RUNTIME_REGISTRY.get(id(world_data))


def release_runtime(world_data) -> None:
    _PROMO_RUNTIME_REGISTRY.pop(id(world_data), None)


def macro_component_id(x: float, z: float, w: float, d: float, h: float) -> str:
    """Canonical component ID distinguishing co-located macro volumes without shifting coordinates."""
    return f"macro:{float(x):.1f}:{float(z):.1f}:{float(w):.1f}:{float(d):.1f}:{float(h):.1f}"


def macro_collider_id(collider) -> str:
    return macro_component_id(
        collider.x,
        collider.z,
        collider.half_width * 2.0,
        collider.half_depth * 2.0,
        collider.height,
    )


def _compile_box_shell(rec: BuildingAuthorityRecord):
    """Compile a hollow facade + roof voxel shell for any axis-aligned collision proxy."""
    hw = max(1.5, float(rec.half_w))
    hd = max(1.5, float(rec.half_d))
    h = max(4.0, float(rec.height))
    cell = 2.4
    while True:
        nx = max(2, int(round((2.0 * hw) / cell)))
        nz = max(2, int(round((2.0 * hd) / cell)))
        ny = max(2, int(math.ceil(h / cell)))
        perim = nx * nz if (nx <= 2 or nz <= 2) else (2 * nx + 2 * nz - 4)
        est = perim * (ny - 1) + nx * nz
        if est <= MAX_BUILDING_SLOTS or cell >= 5.2:
            break
        cell = min(5.2, cell * 1.35)

    xs = np.linspace(rec.cx - hw + cell * 0.5, rec.cx + hw - cell * 0.5, nx, dtype=np.float32)
    zs = np.linspace(rec.cz - hd + cell * 0.5, rec.cz + hd - cell * 0.5, nz, dtype=np.float32)
    gx, gz = np.meshgrid(xs, zs)
    edge = np.zeros_like(gx, dtype=np.bool_)
    edge[0, :] = edge[-1, :] = edge[:, 0] = edge[:, -1] = True
    wx, wz = gx[edge].ravel(), gz[edge].ravel()
    rx, rz = gx.ravel(), gz.ravel()

    lw = len(wx)
    wall_n = lw * (ny - 1)
    roof_n = len(rx)
    tot = wall_n + roof_n

    pos = np.empty((tot, 3), dtype=np.float32)
    nrm = np.zeros((tot, 3), dtype=np.float32)
    col = np.empty(tot, dtype=np.uint32)
    mat = np.empty(tot, dtype=np.uint16)
    scl = np.full(tot, cell, dtype=np.float32)
    pids = np.empty(tot, dtype=np.uint8)

    c_wall = _hex_to_bgr_u32(0x6c7c8c)
    c_glass = _hex_to_bgr_u32(0x3a5268)
    c_roof = _hex_to_bgr_u32(0x8a959c)
    w_mod = (np.floor(wx / cell).astype(np.int32) + np.floor(wz / cell).astype(np.int32)) % 3 != 0

    cursor = 0
    for j in range(ny - 1):
        y = cell * 0.5 + j * (h - cell) / max(1, ny - 1)
        is_win = (y > 2.5) and (j % 2 == 1)
        win_mask = w_mod if is_win else np.zeros(lw, dtype=np.bool_)
        pos[cursor:cursor + lw, 0] = wx
        pos[cursor:cursor + lw, 1] = y
        pos[cursor:cursor + lw, 2] = wz
        nrm[cursor:cursor + lw, 2] = 1.0
        col[cursor:cursor + lw] = np.where(win_mask, c_glass, c_wall)
        mat[cursor:cursor + lw] = np.where(win_mask, 8, 24 if y < 4.5 else 27)
        pids[cursor:cursor + lw] = np.where(win_mask, 4, 3)
        cursor += lw

    pos[cursor:, 0] = rx
    pos[cursor:, 1] = h - cell * 0.5
    pos[cursor:, 2] = rz
    nrm[cursor:, 1] = 1.0
    col[cursor:] = c_roof
    mat[cursor:] = 5
    pids[cursor:] = 7
    return pos, nrm, col, mat, scl, pids, cell


class MacroProxyPromoter:
    """Promotes outer COLLISION_PROXY buildings into a fixed-budget voxel pool."""

    def __init__(self, base: int, capacity: int = PROMO_POOL_CAPACITY):
        self.base = int(base)
        self.capacity = int(capacity)
        self.ledger = ChunkDestructionLedger()
        self._shell_cache: OrderedDict[str, tuple] = OrderedDict()
        self._cache_limit = 256
        # Active promoted records: bldg_id -> dict(chunk_key, start, stop, cx, cz, half_w, half_d, height, cell)
        self.promoted: dict[str, dict] = {}
        self.used_slots: int = 0
        self.promotion_swaps: int = 0
        self._indexed_cells: set[tuple[int, int, int]] = set()
        self._purged_reserved_cells: bool = False
        self._bound_collider_ids: dict[str, tuple[int, ...]] = {}
        self._demoted_breaches: dict[str, dict] = {}
        self.demolished_ids: set[str] = set()

    def clear_pool(self, bridge) -> None:
        game = bridge.game
        if game is None or game.rasterizer is None:
            return
        s, e = self.base, self.base + self.capacity
        raster = game.rasterizer
        raster.positions[s:e] = (0.0, -999.0, 0.0)
        raster.active[s:e] = False
        raster.offsets[s:e] = 0.0
        bridge._vector_solid[s:e] = False
        bridge._vector_material[s:e] = 0
        bridge._vector_base_scale[s:e] = 1
        bridge._vector_half_sizes[s:e] = 0.0
        if hasattr(game, "_destructible_env_mask"):
            game._destructible_env_mask[s:e] = False
        if hasattr(game, "_destruction_claimed"):
            game._destruction_claimed[s:e] = False
        if hasattr(game, "_destruction_damage"):
            game._destruction_damage[s:e] = 0
        slash = getattr(game, "slash_system", None)
        if slash is not None:
            slash.claimed[s:e] = False
            keys_to_clean = set(self._indexed_cells)
            if not self._purged_reserved_cells:
                # Initial reserved empty slots live at (0, -999, 0); purge them once.
                keys_to_clean.add((0, math.floor(-999.0 / slash.environment_cell_size), 0))
                self._purged_reserved_cells = True
            cells = slash.environment_cells
            for key in keys_to_clean:
                bucket = cells.get(key)
                if not bucket:
                    continue
                kept = [idx for idx in bucket if idx < s or idx >= e]
                if kept:
                    cells[key] = kept
                else:
                    del cells[key]
            self._indexed_cells.clear()
        self.promoted.clear()
        self._bound_collider_ids.clear()
        self.used_slots = 0
        self._refresh_shrine_index(game)

    def snapshot_active_destruction(self, game) -> int:
        raster = getattr(game, "rasterizer", None)
        if raster is None or not self.promoted:
            return 0
        damage = getattr(game, "_destruction_damage", None)
        claimed = getattr(game, "_destruction_claimed", None)
        reg = getattr(game, "building_registry", None)
        recorded = 0
        for bid, info in self.promoted.items():
            s, e = info["start"], info["stop"]
            changed = self.ledger.record_building_state(
                info["chunk_key"],
                bid,
                e - s,
                raster.active[s:e],
                raster.offsets[s:e],
                damage[s:e] if damage is not None else None,
                claimed[s:e] if claimed is not None else None,
            )
            if changed:
                recorded += 1
                ratio = self.ledger.damaged_ratio(info["chunk_key"], bid)
                lrec = self.ledger.get(info["chunk_key"], bid)
                severe = self._severe_collapse_ratio(lrec, float(info["cell"]), e - s)
                if severe >= 0.35:
                    self.demolished_ids.add(bid)
                if reg is not None:
                    reg.mark_damaged(bid, ratio)
        return recorded

    def is_promoted(self, bldg_id: str) -> bool:
        return bldg_id in self.promoted

    def sync_near_focus(
        self,
        bridge,
        focus_x: float,
        focus_z: float,
        *,
        promote_radius: float = DEFAULT_PROMOTE_RADIUS,
        demote_radius: float = DEFAULT_DEMOTE_RADIUS,
    ) -> list[str]:
        game = bridge.game
        if game is None or game.rasterizer is None:
            return []
        reg = getattr(game, "building_registry", None)
        if reg is None:
            return []

        # Collect candidates: currently promoted buildings still within demote_radius,
        # plus any COLLISION_PROXY buildings within promote_radius.
        desired: list[tuple[float, BuildingAuthorityRecord]] = []
        seen: set[str] = set()
        for bid, info in self.promoted.items():
            rec = reg.get(bid)
            if rec is None:
                continue
            dx = max(0.0, abs(focus_x - rec.cx) - rec.half_w)
            dz = max(0.0, abs(focus_z - rec.cz) - rec.half_d)
            dist = math.hypot(dx, dz)
            if dist <= demote_radius:
                desired.append((dist, rec))
                seen.add(bid)

        for rec in reg.in_radius(focus_x, focus_z, promote_radius):
            if rec.bldg_id in seen:
                continue
            if rec.tier is BuildingTier.COLLISION_PROXY:
                dx = max(0.0, abs(focus_x - rec.cx) - rec.half_w)
                dz = max(0.0, abs(focus_z - rec.cz) - rec.half_d)
                desired.append((math.hypot(dx, dz), rec))
                seen.add(rec.bldg_id)

        # Prioritize already-damaged outer buildings (Tier 0) ahead of intact ones
        desired.sort(key=lambda item: (0 if self.ledger.is_damaged(item[1].chunk_key, item[1].bldg_id) else 1, item[0], item[1].bldg_id))

        # Pre-plan which candidates actually fit inside the fixed 4,096-slot pool so
        # stationary frames never thrash when more candidates exist than fit in the budget.
        planned: list[tuple[BuildingAuthorityRecord, tuple]] = []
        planned_ids: set[str] = set()
        budget_used = 0
        for _, rec in desired:
            shell = self._shell_cache.get(rec.bldg_id)
            if shell is None:
                shell = _compile_box_shell(rec)
                self._shell_cache[rec.bldg_id] = shell
                if len(self._shell_cache) > self._cache_limit:
                    self._shell_cache.popitem(last=False)
            else:
                self._shell_cache.move_to_end(rec.bldg_id)
            n = len(shell[0])
            if budget_used + n > self.capacity:
                continue
            planned.append((rec, shell))
            planned_ids.add(rec.bldg_id)
            budget_used += n

        if planned_ids == set(self.promoted.keys()):
            # Always keep live destruction snapshotted for active promoted buildings
            self.snapshot_active_destruction(game)
            if self.promoted:
                live_cols = self._live_macro_colliders_by_id(bridge)
                if any(
                    bid in live_cols
                    and tuple(sorted(id(c) for c in live_cols[bid])) != self._bound_collider_ids.get(bid)
                    for bid in self.promoted
                ):
                    self._sync_collision_for_promoted(bridge)
            return list(self.promoted.keys())

        # Snapshot live destruction before clearing/repacking the pool
        self.snapshot_active_destruction(game)
        prev_promoted = dict(self.promoted)
        self.clear_pool(bridge)

        # Demote buildings leaving the pool back to COLLISION_PROXY in registry
        for bid, info in prev_promoted.items():
            if bid not in planned_ids:
                rec = reg.get(bid)
                if rec is not None:
                    reg.register_collision_proxy(
                        bid,
                        chunk_key=info["chunk_key"],
                        cx=info["cx"],
                        cz=info["cz"],
                        half_w=info["half_w"],
                        half_d=info["half_d"],
                        height=info["height"],
                        reason=NonDestructibleReason.MACRO_PROXY_UNPROMOTED,
                        source_key=rec.source_key,
                    )
                    if self.ledger.is_damaged(info["chunk_key"], bid):
                        reg.mark_damaged(bid, self.ledger.damaged_ratio(info["chunk_key"], bid))
                        self._record_demoted_breaches(bid, info["chunk_key"])

        raster = game.rasterizer
        slash = game.slash_system
        import scene_destruction
        from web_bridge import ENV_MAX_SCALE

        scene_destruction._ensure_state(game)
        profiles = [
            scene_destruction.MATERIAL_PROFILES[scene_destruction.classify_material(part)]
            for part in PART_ID_TO_STR
        ]
        min_str_lut = np.asarray([v["min_strength"] for v in profiles], dtype=np.float32)
        rad_scl_lut = np.asarray([v["radius_scale"] for v in profiles], dtype=np.float32)

        cursor = self.base
        limit = self.base + self.capacity
        for rec, shell in planned:
            bp, bn, bc, bm, bs, bi, cell = shell
            n = len(bp)
            if cursor + n > limit:
                continue
            s, e = cursor, cursor + n
            raster.positions[s:e] = bp
            raster.colors[s:e] = bc
            raster.active[s:e] = True
            raster.offsets[s:e] = 0.0
            bridge._vector_material[s:e] = bm
            game._orig_vector_material[s:e] = bm
            bridge._vector_base_scale[s:e] = np.clip(
                np.round(bs * (255.0 / ENV_MAX_SCALE)), 1, 255
            ).astype(np.uint8)
            bridge._vector_half_sizes[s:e] = bridge._vector_base_scale[s:e].astype(np.float32) * (ENV_MAX_SCALE / 510.0)
            bridge._vector_solid[s:e] = True
            game._destructible_env_mask[s:e] = True
            game._destruction_claimed[s:e] = False
            game._destruction_damage[s:e] = 0
            game._material_min_strength[s:e] = min_str_lut[bi]
            game._material_radius_scale[s:e] = rad_scl_lut[bi]

            # Restore persistent destruction from ledger (never heals back to intact!)
            lrec = self.ledger.get(rec.chunk_key, rec.bldg_id)
            if lrec is not None:
                if lrec["destroyed"]:
                    inactive = np.fromiter(lrec["destroyed"], dtype=np.intp)
                    inactive = inactive[inactive < n]
                    raster.active[s + inactive] = False
                    game._destruction_claimed[s + inactive] = True
                for li, off in lrec["offsets"].items():
                    if li < n and raster.active[s + li]:
                        raster.offsets[s + li] = off
                        game._destruction_claimed[s + li] = True
                        if slash is not None:
                            slash.claimed[s + li] = True
                for li, dval in lrec["damage"].items():
                    if li < n:
                        game._destruction_damage[s + li] = dval

            # Register voxels in slash spatial hash (tracked so clear_pool recycles them cleanly)
            if slash is not None:
                xyz = np.floor(bp / slash.environment_cell_size).astype(np.int32)
                for idx_local, key in enumerate(zip(*[a.tolist() for a in xyz.T])):
                    slash.environment_cells[key].append(s + idx_local)
                    self._indexed_cells.add(key)

            dmg_ratio = self.ledger.damaged_ratio(rec.chunk_key, rec.bldg_id) if lrec is not None else 0.0
            reg.register_destructible(
                rec.bldg_id,
                chunk_key=rec.chunk_key,
                cx=rec.cx,
                cz=rec.cz,
                half_w=rec.half_w,
                half_d=rec.half_d,
                height=rec.height,
                slot_start=s,
                slot_stop=e,
                damaged=lrec is not None,
                damaged_ratio=dmg_ratio,
                source_key=rec.source_key,
            )
            self._demoted_breaches.pop(rec.bldg_id, None)
            self.promoted[rec.bldg_id] = {
                "chunk_key": rec.chunk_key,
                "start": s,
                "stop": e,
                "cx": rec.cx,
                "cz": rec.cz,
                "half_w": rec.half_w,
                "half_d": rec.half_d,
                "height": rec.height,
                "cell": cell,
            }
            cursor = e

        self.used_slots = cursor - self.base
        self.promotion_swaps += 1
        bridge._vector_needs_full_env = True
        self._sync_collision_for_promoted(bridge)
        self._refresh_shrine_index(game)
        return list(self.promoted.keys())

    def _refresh_shrine_index(self, game) -> None:
        """Keep ShrineVectorField spatial index synchronized with promoted/demoted outer voxels."""
        slash = getattr(game, "slash_system", None)
        if slash is not None and hasattr(slash, "_shrine_index"):
            import shrine_vector_field
            shrine_vector_field.prepare_shrine_index(game)
        dom_engine = getattr(game, "domain_manager", None)
        if dom_engine is not None:
            for dom in getattr(dom_engine, "active", {}).values():
                tf = getattr(dom, "terrain_field", None)
                if tf is not None:
                    tf.indices = None
                    tf.sectors = None

    @staticmethod
    def _severe_collapse_ratio(lrec: dict | None, cell: float, total: int) -> float:
        """Fraction of voxels truly destroyed or displaced past one full voxel cell."""
        if not lrec or total <= 0:
            return 0.0
        severe = set(lrec["destroyed"])
        thresh_sq = float(cell) * float(cell)
        for li, off in lrec["offsets"].items():
            if off[0] * off[0] + off[1] * off[1] + off[2] * off[2] > thresh_sq:
                severe.add(li)
        return len(severe) / float(total)

    def _record_demoted_breaches(self, bldg_id: str, chunk_key: str) -> None:
        """Preserve breach openings, hollow interior, and demolished state on demotion."""
        lrec = self.ledger.get(chunk_key, bldg_id)
        shell = self._shell_cache.get(bldg_id)
        if lrec is None or shell is None:
            return
        ratio = self.ledger.damaged_ratio(chunk_key, bldg_id)
        bp = shell[0]
        cell = float(shell[6])
        half = cell * 0.5
        severe = self._severe_collapse_ratio(lrec, cell, len(bp))
        breached_indices = set(lrec["destroyed"])
        for li, off in lrec["offsets"].items():
            if off[0] * off[0] + off[1] * off[1] + off[2] * off[2] > (cell * 0.45) ** 2:
                breached_indices.add(li)

        ground_total = 0
        ground_breached = 0
        openings: list[tuple[float, float, float, float, float]] = []
        for li in range(len(bp)):
            vy = float(bp[li, 1])
            if vy - half <= 3.2:
                ground_total += 1
                if li in breached_indices:
                    ground_breached += 1
                    vx, vz = float(bp[li, 0]), float(bp[li, 2])
                    openings.append((vx - half, vx + half, vz - half, vz + half, vy + half))

        if severe >= 0.35 or (ground_total > 0 and ground_breached / ground_total >= 0.60):
            self.demolished_ids.add(bldg_id)
            self._demoted_breaches.pop(bldg_id, None)
            return

        if openings:
            min_bx = float(bp[:, 0].min()) - half
            max_bx = float(bp[:, 0].max()) + half
            min_bz = float(bp[:, 2].min()) - half
            max_bz = float(bp[:, 2].max()) + half
            max_bh = float(bp[:, 1].max()) + half
            # Hollow interior inset by one wall voxel cell so intact perimeter walls still block
            # while walking deeper inside through a breach is never re-blocked!
            inset = cell
            interior = None
            if (max_bx - min_bx) > 2.0 * inset + 1.0 and (max_bz - min_bz) > 2.0 * inset + 1.0:
                interior = (
                    min_bx + inset,
                    max_bx - inset,
                    min_bz + inset,
                    max_bz - inset,
                    max(3.5, max_bh - cell),
                )
            breach_top = max(o[4] for o in openings)
            self._demoted_breaches[bldg_id] = {
                "openings": openings,
                "interior": interior,
                "breach_top": round(float(breach_top), 2),
                "damaged_ratio": round(float(ratio), 4),
            }

    def demoted_damaged_payload(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for bid, entry in sorted(self._demoted_breaches.items()):
            if bid in self.promoted or bid in self.demolished_ids:
                continue
            out[bid] = {
                "breach_top": entry["breach_top"],
                "damaged_ratio": entry["damaged_ratio"],
                "openings": [
                    [round(o[0], 2), round(o[1], 2), round(o[2], 2), round(o[3], 2), round(o[4], 2)]
                    for o in entry["openings"]
                ],
            }
        return out

    def is_demoted_breach(self, collider, x: float, y: float, z: float) -> bool:
        if (not self._demoted_breaches and not self.demolished_ids) or getattr(collider, "label", None) not in ("macro-building", "shinjuku-landmark"):
            return False
        bid = macro_collider_id(collider)
        if bid in self.demolished_ids:
            return True
        entry = self._demoted_breaches.get(bid)
        if not entry:
            return False
        interior = entry.get("interior")
        if interior is not None:
            ix0, ix1, iz0, iz1, imax_y = interior
            if y < imax_y and ix0 <= x <= ix1 and iz0 <= z <= iz1:
                return True
        for min_x, max_x, min_z, max_z, max_y in entry["openings"]:
            if y < max_y and (min_x - 0.8) <= x <= (max_x + 0.8) and (min_z - 0.8) <= z <= (max_z + 0.8):
                return True
        return False

    def _live_macro_colliders_by_id(self, bridge) -> dict[str, list[object]]:
        """Return all live BoxCollider instances (streamed + landmark base copies) keyed by canonical component bldg_id."""
        by_id: dict[str, list[object]] = {}
        seen_obj_ids: dict[str, set[int]] = {}

        def _add(c):
            bid = macro_collider_id(c)
            oid = id(c)
            bucket = seen_obj_ids.setdefault(bid, set())
            if oid not in bucket:
                bucket.add(oid)
                by_id.setdefault(bid, []).append(c)

        ms = getattr(bridge, "_macro_streamer", None)
        if ms is not None:
            for group in getattr(ms, "_warm_colliders", {}).values():
                for c in group:
                    _add(c)
            for group in getattr(ms, "_active_colliders", {}).values():
                for c in group:
                    _add(c)
        game = getattr(bridge, "game", None)
        if game is not None and game.collision is not None:
            for c in getattr(game.collision, "colliders", ()):
                if getattr(c, "label", None) in ("macro-building", "shinjuku-landmark"):
                    _add(c)
        return by_id

    def _sync_collision_for_promoted(self, bridge) -> None:
        """Bind promoted outer buildings' live BoxColliders into VectorBuildings ownership.

        Passing all live BoxCollider instances matching each promoted component ID (both
        MacroDistrictStreamer boxes and any co-registered shinjuku-landmark base box) lets
        WorldCollision.blocked_3d / _DistrictBroadPhase recognize `vectors.owns(collider)`
        as True without ever touching a co-located sibling component (e.g. Docomo podium vs tower).
        """
        import web_movement
        import world_game

        game = bridge.game
        if game is None or game.collision is None:
            return
        live_by_id = self._live_macro_colliders_by_id(bridge)
        extra_geo = []
        bound_ids: dict[str, tuple[int, ...]] = {}
        for bid, info in self.promoted.items():
            cols = live_by_id.get(bid)
            if not cols:
                cols = [
                    world_game.BoxCollider(
                        info["cx"],
                        info["cz"],
                        info["half_w"],
                        info["half_d"],
                        "macro-building",
                        height=info["height"],
                    )
                ]
            idx_arr = np.arange(info["start"], info["stop"], dtype=np.int32)
            bound_ids[bid] = tuple(sorted(id(bc) for bc in cols))
            for bc in cols:
                extra_geo.append((bc, idx_arr))
        self._bound_collider_ids = bound_ids
        game.collision.vector_buildings = web_movement.VectorBuildings(
            game,
            list(bridge._building_geometry) + extra_geo,
            bridge._vector_half_sizes,
        )
        game.collision.vector_buildings.movement_solid = bridge._vector_solid
        game.collision.demoted_breach_check = self.is_demoted_breach
