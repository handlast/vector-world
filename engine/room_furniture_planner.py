"""Generic deterministic furniture layout planner for playable rooms.

Plans collidable furniture placements directly from actual building footprint
rings, portals, guaranteed walk lanes, optional stairs, and existing authored
furniture — never hardcoding building IDs.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
from typing import Any

import numpy as np

import shibuya_scramble_battle as scramble

CELL = 0.4
DEFAULT_WALL_CLEARANCE_M = 1.6
DEFAULT_PORTAL_CLEARANCE_M = 1.6
DEFAULT_LANE_CLEARANCE_M = 1.4
DEFAULT_STAIRS_CLEARANCE_M = 1.2
DEFAULT_FURNITURE_CLEARANCE_M = 1.2
MIN_USABLE_AREA_M2 = 12.0


@dataclass(frozen=True)
class FurniturePlan:
    items: tuple[dict[str, Any], ...]
    reason: str
    metrics: dict[str, Any]


# Reusable data-driven furniture templates (width_cells x depth_cells on 0.4m grid).
FURNITURE_TEMPLATES: dict[str, dict[str, Any]] = {
    "office_desk": {"kind": "office_desk", "width_cells": 5, "depth_cells": 4, "prefix": "auto-office-desk"},
    "table_chair": {"kind": "table_chair", "width_cells": 5, "depth_cells": 4, "prefix": "auto-table-chair"},
    "desk": {"kind": "desk", "width_cells": 4, "depth_cells": 2, "prefix": "auto-desk"},
    "cabinet": {"kind": "cabinet", "width_cells": 4, "depth_cells": 2, "prefix": "auto-cabinet"},
    "chair": {"kind": "chair", "width_cells": 2, "depth_cells": 2, "prefix": "auto-chair"},
    "bench": {"kind": "bench", "width_cells": 5, "depth_cells": 2, "prefix": "auto-bench"},
    "shelf": {"kind": "shelf", "width_cells": 5, "depth_cells": 2, "prefix": "auto-shelf"},
}

PURPOSE_PALETTES: dict[str, tuple[str, ...]] = {
    "lobby": ("office_desk", "table_chair", "cabinet", "bench", "chair"),
    "shop": ("table_chair", "cabinet", "desk", "shelf", "chair"),
    "arcade": ("table_chair", "cabinet", "desk", "bench", "chair"),
    "office": ("office_desk", "cabinet", "table_chair", "desk", "chair"),
    "general": ("table_chair", "office_desk", "cabinet", "desk", "chair"),
}


def infer_room_purpose(profile: dict[str, Any]) -> str:
    explicit = str(profile.get("room_purpose", "")).strip().lower()
    if explicit in PURPOSE_PALETTES:
        return explicit
    name = str(profile.get("room_name", "")).lower()
    for key in ("office", "lobby", "shop", "store", "market", "arcade", "cafe"):
        if key in name:
            if key in ("store", "market"):
                return "shop"
            if key == "cafe":
                return "lobby"
            return key
    return "general"


def item_bounds_xz(item: dict[str, Any], cell: float = CELL) -> tuple[float, float, float, float]:
    w = int(item["width_cells"])
    d = int(item.get("depth_cells", 2))
    hw = w * cell * 0.5
    hd = d * cell * 0.5
    cx, cz = float(item["x"]), float(item["z"])
    return (cx - hw, cx + hw, cz - hd, cz + hd)


def expand_box(box: tuple[float, float, float, float], margin: float) -> tuple[float, float, float, float]:
    return (box[0] - margin, box[1] + margin, box[2] - margin, box[3] + margin)


def boxes_overlap_xz(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
    eps: float = 1e-4,
) -> bool:
    return (a[0] < b[1] - eps) and (a[1] > b[0] + eps) and (a[2] < b[3] - eps) and (a[3] > b[2] + eps)


def stairs_boxes_xz(stairs: dict[str, Any] | None, cell: float = CELL) -> tuple[tuple[float, float, float, float], ...]:
    if not stairs:
        return ()
    x0, x1 = float(stairs["x"][0]), float(stairs["x"][1])
    start_z = float(stairs["start_z"])
    run = int(stairs["run_cells"])
    steps = int(stairs["steps"])
    end_z = start_z - steps * run * cell
    run_box = (min(x0, x1), max(x0, x1), min(start_z, end_z), max(start_z, end_z))
    lx0, lx1, lz0, lz1 = (float(v) for v in stairs["landing_xz"])
    landing_box = (min(lx0, lx1), max(lx0, lx1), min(lz0, lz1), max(lz0, lz1))
    return (run_box, landing_box)


def _point_in_any_box(x: float, z: float, boxes: tuple[tuple[float, float, float, float], ...] | list[tuple[float, float, float, float]]) -> bool:
    for x0, x1, z0, z1 in boxes:
        if x0 <= x <= x1 and z0 <= z <= z1:
            return True
    return False


def layout_geometry_key(rings: list[Any] | None, wall_pitch: float) -> tuple[Any, ...]:
    """Hashable exact geometry; a changed ring cannot reuse a prior compile."""
    if rings is None:
        return ()
    return (float(wall_pitch), tuple(tuple((float(x), float(z)) for x, z in ring) for ring in rings))


def _segment_intersects_box(ax: float, az: float, bx: float, bz: float, box: tuple[float, ...]) -> bool:
    """Clip the continuous segment parameter to a closed rectangular box."""
    x0, x1, z0, z1 = box
    t0, t1 = 0., 1.
    for start, delta, lower, upper in ((ax, bx-ax, x0, x1), (az, bz-az, z0, z1)):
        if delta == 0.:
            if not lower <= start <= upper:
                return False
            continue
        u, v = (lower-start)/delta, (upper-start)/delta
        t0, t1 = max(t0, min(u, v)), min(t1, max(u, v))
        if t0 > t1:
            return False
    return True


def _box_inside_rings(
    rings: list[Any],
    box: tuple[float, float, float, float],
    margin: float = 0.0,
) -> bool:
    x0, x1, z0, z1 = grown = expand_box(box, margin)
    px = np.array([x0, x1, x0, x1], dtype=np.float64)
    pz = np.array([z0, z0, z1, z1], dtype=np.float64)
    if not scramble._contains(rings, px, pz).all():
        return False
    # Corner membership alone misses a concave notch or a wholly enclosed hole.
    # Require every source boundary edge to be disjoint from the closed box.
    for ring in rings:
        ax, az = ring[-1]
        for bx, bz in ring:
            if (max(ax, bx) >= x0 and min(ax, bx) <= x1 and max(az, bz) >= z0 and min(az, bz) <= z1
                    and _segment_intersects_box(ax, az, bx, bz, grown)):
                return False
            ax, az = bx, bz
    return True


def _compute_reachable_walkable(
    rings: list[Any],
    bbox: tuple[float, float, float, float],
    portals: list[dict[str, Any]],
    walk_lanes: list[dict[str, Any]],
    blocked_boxes: list[tuple[float, float, float, float]],
    grid_step: float = 0.8,
) -> tuple[np.ndarray, float, float, float, int, int]:
    """Flood-fill walkable cells connected to room portals/lanes."""
    x0, x1, z0, z1 = bbox
    nx = max(1, int(np.floor((x1 - x0) / grid_step)))
    nz = max(1, int(np.floor((z1 - z0) / grid_step)))
    xs = x0 + (np.arange(nx) + 0.5) * grid_step
    zs = z0 + (np.arange(nz) + 0.5) * grid_step
    gx, gz = np.meshgrid(xs, zs, indexing="ij")
    inside = scramble._contains(rings, gx.ravel(), gz.ravel()).reshape((nx, nz))

    walkable = inside.copy()
    for bx0, bx1, bz0, bz1 in blocked_boxes:
        ix0 = max(0, int(np.floor((bx0 - x0) / grid_step)))
        ix1 = min(nx, int(np.ceil((bx1 - x0) / grid_step)))
        iz0 = max(0, int(np.floor((bz0 - z0) / grid_step)))
        iz1 = min(nz, int(np.ceil((bz1 - z0) / grid_step)))
        if ix0 < ix1 and iz0 < iz1:
            walkable[ix0:ix1, iz0:iz1] = False

    seed_boxes = [tuple(float(v) for v in p["bounds_xz"]) for p in portals]
    if not seed_boxes:
        seed_boxes = [tuple(float(v) for v in ln["bounds_xz"]) for ln in walk_lanes]

    visited = np.zeros((nx, nz), dtype=bool)
    q: deque[tuple[int, int]] = deque()
    for sx0, sx1, sz0, sz1 in seed_boxes:
        ix0 = max(0, int(np.floor((sx0 - x0) / grid_step)))
        ix1 = min(nx, int(np.ceil((sx1 - x0) / grid_step)))
        iz0 = max(0, int(np.floor((sz0 - z0) / grid_step)))
        iz1 = min(nz, int(np.ceil((sz1 - z0) / grid_step)))
        for ix in range(ix0, ix1):
            for iz in range(iz0, iz1):
                if walkable[ix, iz] and not visited[ix, iz]:
                    visited[ix, iz] = True
                    q.append((ix, iz))

    if not q and not seed_boxes:
        # An unconstrained offline fixture has no required route to verify.
        ys, zs_i = np.nonzero(walkable)
        if len(ys) > 0:
            visited[ys[0], zs_i[0]] = True
            q.append((int(ys[0]), int(zs_i[0])))

    while q:
        ix, iz = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nix, niz = ix + dx, iz + dz
            if 0 <= nix < nx and 0 <= niz < nz and walkable[nix, niz] and not visited[nix, niz]:
                visited[nix, niz] = True
                q.append((nix, niz))

    return visited, x0, z0, grid_step, nx, nz


def _box_adjacent_to_reachable(
    box: tuple[float, float, float, float],
    visited: np.ndarray,
    origin_x: float,
    origin_z: float,
    grid_step: float,
    nx: int,
    nz: int,
    reach_margin: float = 0.9,
) -> bool:
    ex0, ex1, ez0, ez1 = expand_box(box, reach_margin)
    ix0 = max(0, int(np.floor((ex0 - origin_x) / grid_step)))
    ix1 = min(nx, int(np.ceil((ex1 - origin_x) / grid_step)))
    iz0 = max(0, int(np.floor((ez0 - origin_z) / grid_step)))
    iz1 = min(nz, int(np.ceil((ez1 - origin_z) / grid_step)))
    if ix0 >= ix1 or iz0 >= iz1:
        return False
    return bool(visited[ix0:ix1, iz0:iz1].any())


def plan_room_furniture(
    profile: dict[str, Any],
    *,
    footprint_rings: list[Any] | None,
    wall_pitch: float = 1.2,
    cell: float = CELL,
    portal_clearance_m: float = DEFAULT_PORTAL_CLEARANCE_M,
    lane_clearance_m: float = DEFAULT_LANE_CLEARANCE_M,
    stairs_clearance_m: float = DEFAULT_STAIRS_CLEARANCE_M,
    furniture_clearance_m: float = DEFAULT_FURNITURE_CLEARANCE_M,
    max_new_items: int | None = None,
    candidate_step_m: float = 1.6,
) -> FurniturePlan:
    """Generate a deterministic, non-blocking furniture layout inside actual room bounds."""
    if not footprint_rings:
        return FurniturePlan(
            items=(),
            reason="no_footprint_rings",
            metrics={
                "footprint_area_m2": 0.0,
                "usable_area_m2": 0.0,
                "target_count": 0,
                "placed_count": 0,
                "room_purpose": infer_room_purpose(profile),
                "excluded_reasons": {},
            },
        )

    try:
        ring_arrays = tuple(np.asarray(ring, dtype=np.float64) for ring in footprint_rings)
    except (TypeError, ValueError):
        ring_arrays = ()
    if (not ring_arrays or any(rr.ndim != 2 or rr.shape[0] < 3 or rr.shape[1] != 2
                               or not np.isfinite(rr).all() for rr in ring_arrays)
            or not math.isfinite(float(wall_pitch))):
        return FurniturePlan(
            items=(),
            reason="invalid_footprint_rings",
            metrics={
                "footprint_area_m2": 0.0,
                "usable_area_m2": 0.0,
                "target_count": 0,
                "placed_count": 0,
                "room_purpose": infer_room_purpose(profile),
                "excluded_reasons": {},
            },
        )

    outer = ring_arrays[0]
    wall_clearance_m = max(DEFAULT_WALL_CLEARANCE_M, float(wall_pitch) * 0.65 + 0.6)
    bbox = (
        float(outer[:, 0].min()),
        float(outer[:, 0].max()),
        float(outer[:, 1].min()),
        float(outer[:, 1].max()),
    )

    portals = list(profile.get("portals") or ())
    walk_lanes = list(profile.get("walk_lanes") or ())
    stairs = profile.get("stairs")
    existing_items = list(profile.get("furniture") or ())
    existing_ids = {str(it["id"]) for it in existing_items}

    portal_boxes = [expand_box(tuple(float(v) for v in p["bounds_xz"]), portal_clearance_m) for p in portals]
    lane_boxes = [expand_box(tuple(float(v) for v in ln["bounds_xz"]), lane_clearance_m) for ln in walk_lanes]
    stairs_raw = stairs_boxes_xz(stairs, cell=cell)
    stairs_boxes = [expand_box(sb, stairs_clearance_m) for sb in stairs_raw]
    existing_boxes = [expand_box(item_bounds_xz(it, cell=cell), furniture_clearance_m) for it in existing_items]

    # Sample footprint area and compute baseline reachable walkable grid.
    grid_step = 0.8
    # Preserve the main portal's existing access to other authored portals
    # and walk lanes rather than declaring every protected lane reachable.
    seeds = portals[:1]
    old_blockers = list(stairs_raw) + [item_bounds_xz(it, cell=cell) for it in existing_items]
    visited, ox, oz, gs, nx, nz = _compute_reachable_walkable(
        footprint_rings, bbox, seeds, walk_lanes, old_blockers, grid_step=grid_step,
    )
    required_access = tuple(
        tuple(float(v) for v in p["bounds_xz"])
        for p in [*portals[1:], *walk_lanes]
        if _box_adjacent_to_reachable(tuple(float(v) for v in p["bounds_xz"]),
                                      visited, ox, oz, gs, nx, nz, reach_margin=0.)
    )
    gx_area = np.arange(bbox[0] + 0.5 * grid_step, bbox[1], grid_step)
    gz_area = np.arange(bbox[2] + 0.5 * grid_step, bbox[3], grid_step)
    if len(gx_area) == 0 or len(gz_area) == 0:
        return FurniturePlan(
            items=(),
            reason="area_below_minimum",
            metrics={
                "footprint_area_m2": 0.0,
                "usable_area_m2": 0.0,
                "target_count": 0,
                "placed_count": 0,
                "room_purpose": infer_room_purpose(profile),
                "excluded_reasons": {},
            },
        )
    agx, agz = np.meshgrid(gx_area, gz_area, indexing="ij")
    in_mask = scramble._contains(footprint_rings, agx.ravel(), agz.ravel())
    footprint_area_m2 = float(in_mask.sum() * (grid_step * grid_step))
    usable_area_m2 = float(visited.sum() * (grid_step * grid_step))

    purpose = infer_room_purpose(profile)
    if usable_area_m2 < MIN_USABLE_AREA_M2:
        return FurniturePlan(
            items=(),
            reason="area_below_minimum",
            metrics={
                "footprint_area_m2": round(footprint_area_m2, 2),
                "usable_area_m2": round(usable_area_m2, 2),
                "target_count": 0,
                "placed_count": 0,
                "room_purpose": purpose,
                "excluded_reasons": {},
            },
        )

    # Target furniture count scales conservatively with usable area (budget-friendly).
    area_target = max(1, min(6, int(usable_area_m2 // 90.0)))
    target_count = int(max_new_items) if max_new_items is not None else area_target
    target_count = max(0, target_count)
    if target_count == 0:
        return FurniturePlan(
            items=(),
            reason="target_zero",
            metrics={
                "footprint_area_m2": round(footprint_area_m2, 2),
                "usable_area_m2": round(usable_area_m2, 2),
                "target_count": 0,
                "placed_count": 0,
                "room_purpose": purpose,
                "excluded_reasons": {},
            },
        )

    # Build deterministic candidate grid snapped to 0.4m cell centers.
    xs = np.arange(bbox[0] + wall_clearance_m, bbox[1] - wall_clearance_m, candidate_step_m)
    zs = np.arange(bbox[2] + wall_clearance_m, bbox[3] - wall_clearance_m, candidate_step_m)
    candidates: list[tuple[float, float]] = []
    for x in xs:
        sx = round(float(x) / cell) * cell
        for z in zs:
            sz = round(float(z) / cell) * cell
            if _point_in_any_box(sx, sz, portal_boxes):
                continue
            candidates.append((round(sx, 3), round(sz, 3)))

    # Prefer perimeter / alcove positions away from central circulation lanes
    # (deterministic tie-break using room seed, zero building-specific logic).
    rng = np.random.default_rng(int(profile.get("seed", 0)) ^ 0xA144F)
    if candidates:
        cx_mid = 0.5 * (bbox[0] + bbox[1])
        cz_mid = 0.5 * (bbox[2] + bbox[3])
        jitter = rng.random(len(candidates))
        scored = []
        for idx, (cx, cz) in enumerate(candidates):
            # Distance from bbox center normalized: larger = closer to perimeter/corners
            dx = abs(cx - cx_mid) / max(1.0, 0.5 * (bbox[1] - bbox[0]))
            dz = abs(cz - cz_mid) / max(1.0, 0.5 * (bbox[3] - bbox[2]))
            perim_score = max(dx, dz) + 0.35 * min(dx, dz)
            scored.append((-(perim_score + 0.08 * float(jitter[idx])), cx, cz))
        scored.sort()
        candidates = [(cx, cz) for _, cx, cz in scored]

    palette = PURPOSE_PALETTES[purpose]
    placed: list[dict[str, Any]] = []
    placed_boxes: list[tuple[float, float, float, float]] = []
    excluded_reasons: dict[str, int] = {}

    def _reject(key: str) -> None:
        excluded_reasons[key] = excluded_reasons.get(key, 0) + 1

    seq_by_kind: dict[str, int] = {}
    for cx, cz in candidates:
        if len(placed) >= target_count:
            break
        tmpl_name = palette[len(placed) % len(palette)]
        tmpl = FURNITURE_TEMPLATES[tmpl_name]
        probe = {
            "x": cx,
            "z": cz,
            "width_cells": tmpl["width_cells"],
            "depth_cells": tmpl["depth_cells"],
        }
        raw_box = item_bounds_xz(probe, cell=cell)

        if not _box_inside_rings(footprint_rings, raw_box, margin=wall_clearance_m):
            _reject("outside_footprint_or_wall_clearance")
            continue
        if any(boxes_overlap_xz(raw_box, pb) for pb in portal_boxes):
            _reject("portal_clearance")
            continue
        if any(boxes_overlap_xz(raw_box, lb) for lb in lane_boxes):
            _reject("lane_clearance")
            continue
        if any(boxes_overlap_xz(raw_box, sb) for sb in stairs_boxes):
            _reject("stairs_clearance")
            continue
        if any(boxes_overlap_xz(raw_box, eb) for eb in existing_boxes):
            _reject("existing_furniture_overlap")
            continue
        if any(boxes_overlap_xz(raw_box, ab) for ab in placed_boxes):
            _reject("auto_furniture_overlap")
            continue
        if not _box_adjacent_to_reachable(raw_box, visited, ox, oz, gs, nx, nz):
            _reject("unreachable_from_portal")
            continue

        # Recompute coarse route connectivity *with* the proposed solid in
        # place. This is a design filter, not a substitute for live movement.
        trial = _compute_reachable_walkable(
            footprint_rings, bbox, seeds, walk_lanes,
            old_blockers + [item_bounds_xz(it, cell=cell) for it in placed] + [raw_box],
            grid_step=grid_step,
        )[0]
        if (not _box_adjacent_to_reachable(raw_box, trial, ox, oz, gs, nx, nz)
                or any(not _box_adjacent_to_reachable(lane, trial, ox, oz, gs, nx, nz, reach_margin=0.)
                       for lane in required_access)):
            _reject("post_placement_route")
            continue
        visited = trial

        n = seq_by_kind.get(tmpl_name, 0) + 1
        seq_by_kind[tmpl_name] = n
        fid = f"{tmpl['prefix']}-{n:02d}"
        while fid in existing_ids:
            n += 1
            seq_by_kind[tmpl_name] = n
            fid = f"{tmpl['prefix']}-{n:02d}"
        existing_ids.add(fid)

        placed.append({
            "id": fid,
            "kind": tmpl["kind"],
            "x": cx,
            "z": cz,
            "width_cells": tmpl["width_cells"],
            "depth_cells": tmpl["depth_cells"],
            "source": "auto_layout",
        })
        placed_boxes.append(expand_box(raw_box, furniture_clearance_m))

    if not placed:
        reason = "all_candidates_blocked_by_clearance" if excluded_reasons else "no_clear_space_after_exclusions"
    elif len(placed) < target_count:
        reason = "partial_placement_clearance_limited"
    else:
        reason = "target_reached"

    return FurniturePlan(
        items=tuple(placed),
        reason=reason,
        metrics={
            "footprint_area_m2": round(footprint_area_m2, 2),
            "usable_area_m2": round(usable_area_m2, 2),
            "wall_clearance_m": round(wall_clearance_m, 2),
            "portal_clearance_m": round(portal_clearance_m, 2),
            "lane_clearance_m": round(lane_clearance_m, 2),
            "stairs_clearance_m": round(stairs_clearance_m, 2),
            "furniture_clearance_m": round(furniture_clearance_m, 2),
            "candidate_count": len(candidates),
            "target_count": target_count,
            "placed_count": len(placed),
            "room_purpose": purpose,
            "excluded_reasons": excluded_reasons,
        },
    )
