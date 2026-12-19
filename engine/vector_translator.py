"""Read-only Vector Translator: aggregates authoritative engine facts into
versioned JSON and deterministic text summaries for text-only LLMs.

Design invariants:
- Single source of truth: reads only from live engine registries, rasterizer,
  collision arrays, combat_feel, and optional browser camera/render diagnostics.
- Zero per-frame translation: aggregation runs strictly on demand via
  `translate_world()`. When diagnostics are disabled, event hooks are no-ops.
- Layered honesty: separates world existence, camera frustum membership,
  occlusion/visibility evidence, and live collision/passability. Never guesses
  semantics for untagged blocks, never upgrades engine-triggered VFX to
  "player saw", and preserves contradictory evidence side-by-side.
- Strict causality: only links skill cast -> object destruction -> passage
  clearance when authoritative tick/skill/slot evidence matches.
"""
from __future__ import annotations

from collections import deque
import json
import math
import time
from typing import Any

import numpy as np

from city_building_registry import BuildingAuthorityRecord, BuildingTier
from surface_catalog import BASE_NAMES
import ward_interiors
import web_fps_aim
import web_movement
from vector_sight_compiler import compile_sight
from vector_translator_v2 import DEFAULT_V2_MAX_BYTES, SemanticStreamSession, encode_v2_stream

SCHEMA_VERSION = "vector-translator/v1"

DEFAULT_MAX_OBJECTS = 8
DEFAULT_MAX_EVENTS = 16
DEFAULT_MAX_BYTES = 12288
DEFAULT_RADIUS_M = 32.0
DEFAULT_EVENT_WINDOW_S = 12.0

_FURNITURE_ZH_LABELS: dict[str, str] = {
    "center-display-counter": "中岛柜",
    "west-checkout-counter": "西侧收银台",
    "east-merch-shelf": "东侧货架",
    "south-bench": "南侧长椅",
}

_PORTAL_ZH_LABELS: dict[str, str] = {
    "west-street-entrance": "西门",
    "south-scramble-exit": "南门",
}

_SKILL_ZH_LABELS: dict[str, str] = {
    "reversal_red": "术式反转·赫",
    "lapse_blue": "术式顺转·苍",
    "hollow_purple": "虚式·茈",
    "dismantle": "解",
    "cleave": "捌",
    "fuga_flame": "灶·开",
    "world_cutting_slash": "世界斩",
    "basic_attack": "体术普攻",
}


def _round_vec(vec, digits: int = 3) -> list[float]:
    return [round(float(v), digits) for v in vec]


def _cardinal_from_forward(fx: float, fz: float) -> str:
    mag = math.hypot(fx, fz)
    if mag < 1e-6:
        return "unknown"
    ang = math.degrees(math.atan2(fx, -fz))  # 0 = North (-Z), 90 = East (+X)
    dirs = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
    idx = int(((ang + 22.5) % 360.0) // 45.0)
    return dirs[idx]


def _point_in_xz(x: float, z: float, bounds_xz: tuple[float, float, float, float], margin: float = 0.0) -> bool:
    x0, x1, z0, z1 = bounds_xz
    return (x0 - margin) <= x <= (x1 + margin) and (z0 - margin) <= z <= (z1 + margin)


def _decode_materials(bridge, start: int, stop: int, max_names: int = 3) -> list[str]:
    mats = getattr(bridge, "_vector_material", None)
    if mats is None or start < 0 or stop <= start or stop > len(mats):
        return ["unknown"]
    sl = np.asarray(mats[start:stop], dtype=np.int64)
    if not len(sl):
        return ["unknown"]
    base_ids = sl & 0x7F
    uniq, counts = np.unique(base_ids, return_counts=True)
    order = np.argsort(-counts)
    names: list[str] = []
    for idx in order[:max_names]:
        mid = int(uniq[idx])
        if 0 <= mid < len(BASE_NAMES) and BASE_NAMES[mid] != "reserved_slot_127":
            names.append(BASE_NAMES[mid])
        else:
            names.append("unknown")
    return names or ["unknown"]


def _landmark_map(bridge) -> dict[str, str]:
    streamer = getattr(bridge, "_ward_streamer", None)
    pack = getattr(streamer, "pack", None)
    manifest = getattr(pack, "manifest", None) if pack is not None else None
    out: dict[str, str] = {}
    if isinstance(manifest, dict):
        for lm in manifest.get("featured_landmarks") or ():
            gid = str(lm.get("gml_id") or "")
            label = str(lm.get("label") or "")
            if gid and label:
                out[gid] = label
    return out


def _interior_registry(bridge):
    streamer = getattr(bridge, "_ward_streamer", None)
    if streamer is not None and getattr(streamer, "interior_registry", None) is not None:
        return streamer.interior_registry
    return ward_interiors.default_registry()


def _room_short_name(room_name: str, building_id: str) -> str:
    if building_id == ward_interiors.MAGNET_ID:
        return "MAGNET"
    if building_id == ward_interiors.QFRONT_ID:
        return "QFRONT"
    return room_name or building_id


def _describe_record_semantics(
    rec: BuildingAuthorityRecord,
    int_reg,
    landmarks: dict[str, str],
) -> tuple[str, str, dict[str, Any]]:
    """Return (label, semantic_type, zone_dict) strictly from engine metadata."""
    bid = rec.bldg_id
    if "/interior/" in bid:
        parent_id, part_id = bid.split("/interior/", 1)
        tmpl = int_reg.get(parent_id) if int_reg is not None else None
        room_name = str(tmpl.profile.get("room_name", "")) if tmpl is not None else ""
        short = _room_short_name(room_name, parent_id)
        zone = {
            "kind": "interior",
            "building_id": parent_id,
            "room_name": room_name or "unknown",
        }
        if tmpl is not None:
            for item in tmpl.profile.get("furniture") or ():
                if str(item.get("id")) == part_id:
                    kind = str(item.get("kind") or "unknown")
                    zh = _FURNITURE_ZH_LABELS.get(part_id)
                    label = f"{short} / {zh} ({part_id})" if zh else f"{short} / {part_id}"
                    return label, f"furniture:{kind}", zone
        if part_id == "accents" or rec.source_key == ward_interiors.DECOR:
            return f"{short} / accents", "interior:decor", zone
        if part_id == "stairs-landing" or rec.source_key == ward_interiors.WALK:
            return f"{short} / stairs-landing", "interior:stairs", zone
        return f"{short} / {part_id}", "unknown", zone

    tmpl = int_reg.get(bid) if int_reg is not None else None
    if tmpl is not None:
        room_name = str(tmpl.profile.get("room_name", ""))
        short = _room_short_name(room_name, bid)
        label = f"{short} ({room_name})" if room_name and room_name != short else short
        return label, "building:interior_shell", {
            "kind": "building",
            "building_id": bid,
            "room_name": room_name or "unknown",
        }

    if bid in landmarks:
        return landmarks[bid], "building:landmark", {
            "kind": "building",
            "building_id": bid,
            "room_name": None,
        }

    # Unlabeled surveyed structure: do not invent a name.
    return "unknown", "building:structure", {
        "kind": "building",
        "building_id": bid,
        "room_name": None,
    }


def _actor_zone(bridge, x: float, z: float) -> dict[str, Any]:
    """Determine authoritative zone (room, portal, walk lane, or street)."""
    int_reg = _interior_registry(bridge)
    reg = getattr(bridge.game, "building_registry", None)
    streamer = getattr(bridge, "_ward_streamer", None)
    active_rooms = set(getattr(streamer, "active_room_ids", ()) or ())

    candidate_rooms = list(active_rooms)
    for rid in (ward_interiors.MAGNET_ID, ward_interiors.QFRONT_ID, ward_interiors.KOEN_DORI_ARCADE_ID):
        if rid not in candidate_rooms and int_reg is not None and rid in int_reg:
            candidate_rooms.append(rid)

    for rid in candidate_rooms:
        tmpl = int_reg.get(rid) if int_reg is not None else None
        if tmpl is None:
            continue
        profile = tmpl.profile
        room_name = str(profile.get("room_name") or rid)
        short = _room_short_name(room_name, rid)
        for portal in profile.get("portals") or ():
            if _point_in_xz(x, z, tuple(portal["bounds_xz"])):
                pid = str(portal["id"])
                return {
                    "kind": "portal",
                    "building_id": rid,
                    "room_name": room_name,
                    "short_name": short,
                    "portal_id": pid,
                    "portal_label": _PORTAL_ZH_LABELS.get(pid, pid),
                    "room_loaded": rid in active_rooms,
                }
        rec = reg.get(rid) if reg is not None else None
        if rec is not None and rec.contains_xz(x, z):
            lane_id = None
            for lane in profile.get("walk_lanes") or ():
                if _point_in_xz(x, z, tuple(lane["bounds_xz"])):
                    lane_id = str(lane["id"])
                    break
            return {
                "kind": "interior",
                "building_id": rid,
                "room_name": room_name,
                "short_name": short,
                "walk_lane": lane_id,
                "room_loaded": rid in active_rooms,
            }

    return {
        "kind": "street",
        "building_id": None,
        "room_name": None,
        "short_name": "street",
        "portal_id": None,
        "walk_lane": None,
        "room_loaded": False,
    }


def _voxel_footprint_stats(bridge, rec: BuildingAuthorityRecord) -> dict[str, Any]:
    """Compute live voxel existence, destruction, displacement, and solid collision counts."""
    raster = getattr(bridge.game, "rasterizer", None)
    solid_arr = getattr(bridge, "_vector_solid", None)
    claimed_arr = getattr(bridge.game, "_destruction_claimed", None)

    if (
        raster is None
        or rec.slot_start < 0
        or rec.slot_stop <= rec.slot_start
        or rec.slot_stop > len(raster.positions)
    ):
        has_proxy = rec.tier is BuildingTier.COLLISION_PROXY
        return {
            "total": rec.slot_count,
            "active": 0,
            "solid": 0,
            "claimed_destroyed": 0,
            "displaced": 0,
            "solid_in_original_footprint": 0,
            "active_in_original_footprint": 0,
            "has_collision": has_proxy,
            "blocks_original_footprint": has_proxy,
        }

    s, e = rec.slot_start, rec.slot_stop
    active = np.asarray(raster.active[s:e], dtype=np.bool_)
    solid = (
        np.asarray(solid_arr[s:e], dtype=np.bool_)
        if solid_arr is not None and e <= len(solid_arr)
        else np.zeros(e - s, dtype=np.bool_)
    )
    claimed = (
        np.asarray(claimed_arr[s:e], dtype=np.bool_)
        if claimed_arr is not None and e <= len(claimed_arr)
        else np.zeros(e - s, dtype=np.bool_)
    )
    offs = np.asarray(raster.offsets[s:e], dtype=np.float32)
    off_sq = np.einsum("ij,ij->i", offs, offs)
    displaced = off_sq > 0.04  # > 0.2 m displacement from authored cell

    curr_pos = np.asarray(raster.positions[s:e], dtype=np.float32) + offs
    in_fp = (
        (np.abs(curr_pos[:, 0] - rec.cx) <= rec.half_w + 0.15)
        & (np.abs(curr_pos[:, 2] - rec.cz) <= rec.half_d + 0.15)
        & (curr_pos[:, 1] >= -0.2)
        & (curr_pos[:, 1] <= max(2.2, rec.height + 0.2))
    )

    active_solid = active & solid
    solid_in_fp = active_solid & in_fp & ~claimed
    # Note: if a claimed debris block has NOT moved out of the footprint yet,
    # it still physically occupies the footprint until it moves away.
    unmoved_claimed_solid_in_fp = active_solid & in_fp & claimed & ~displaced
    effective_solid_in_fp = solid_in_fp | unmoved_claimed_solid_in_fp
    active_in_fp = active & in_fp

    return {
        "total": int(e - s),
        "active": int(active.sum()),
        "solid": int(active_solid.sum()),
        "claimed_destroyed": int(claimed.sum()),
        "displaced": int(displaced.sum()),
        "solid_in_original_footprint": int(effective_solid_in_fp.sum()),
        "active_in_original_footprint": int(active_in_fp.sum()),
        "has_collision": bool(active_solid.any()),
        "blocks_original_footprint": bool(effective_solid_in_fp.any()),
    }


def _probe_footprint_passable(bridge, actor, rec: BuildingAuthorityRecord, vstats: dict[str, Any]) -> bool | None:
    """Read-only sweep across the object's original XZ center to verify walk passability."""
    if rec.source_key == ward_interiors.DECOR:
        return True
    if actor is None:
        return None
    if rec.half_w > 6.0 or rec.half_d > 6.0:
        # Large building shell: footprint passability is governed by portals, not one sweep.
        return None
    sweep = bridge._player_sweep(actor)
    # Sweep across the thinner axis through the object's original center.
    if rec.half_w <= rec.half_d:
        start = (rec.cx - rec.half_w - 0.85, rec.cz)
        end = (rec.cx + rec.half_w + 0.85, rec.cz)
    else:
        start = (rec.cx, rec.cz - rec.half_d - 0.85)
        end = (rec.cx, rec.cz + rec.half_d + 0.85)
    landing, blocked = sweep.resolve(start, end, slide=False)
    reached = math.hypot(landing[0] - end[0], landing[1] - end[1]) <= 0.35
    return (not blocked) and reached


def _object_state_label(rec: BuildingAuthorityRecord, vstats: dict[str, Any]) -> str:
    if rec.tier is BuildingTier.DISPLAY_ONLY:
        return "display_only"
    if rec.tier is BuildingTier.COLLISION_PROXY:
        return "proxy_only"
    if rec.source_key == ward_interiors.DECOR:
        return "non_solid_decor"
    total = vstats["total"]
    if total <= 0:
        return "empty"
    claimed = vstats["claimed_destroyed"]
    in_fp_solid = vstats["solid_in_original_footprint"]
    if in_fp_solid == 0 and (claimed > 0 or vstats["active"] == 0):
        return "destroyed"
    if claimed > 0 or rec.damaged or in_fp_solid < total:
        return "damaged"
    return "intact"


def _camera_basis(cam: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    pos = np.asarray(cam["position"], dtype=np.float64)
    fwd = np.asarray(cam["forward"], dtype=np.float64)
    fn = float(np.linalg.norm(fwd))
    fwd = fwd / fn if fn > 1e-8 else np.array([0.0, 0.0, -1.0], dtype=np.float64)
    world_up = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    right = np.cross(fwd, world_up)
    rn = float(np.linalg.norm(right))
    if rn < 1e-6:
        right = np.array([1.0, 0.0, 0.0], dtype=np.float64)
    else:
        right = right / rn
    up = np.cross(right, fwd)
    return pos, fwd, right, up


def _aabb_in_frustum(cam: dict[str, Any], bmin: list[float], bmax: list[float]) -> bool:
    """Conservative AABB vs perspective frustum test."""
    pos, fwd, right, up = _camera_basis(cam)
    fov_y = math.radians(float(cam.get("fov_deg", 60.0)))
    aspect = float(cam.get("aspect", 16.0 / 9.0))
    near = float(cam.get("near_m", 0.1))
    far = float(cam.get("far_m", 420.0))
    tan_y = math.tan(fov_y * 0.5)
    tan_x = tan_y * aspect

    corners = np.array([
        [x, y, z]
        for x in (bmin[0], bmax[0])
        for y in (bmin[1], bmax[1])
        for z in (bmin[2], bmax[2])
    ], dtype=np.float64)
    rel = corners - pos[None, :]
    z_c = rel @ fwd
    if np.all(z_c < near) or np.all(z_c > far):
        return False
    x_c = rel @ right
    y_c = rel @ up
    # Check against the 4 side planes; if all 8 corners are outside any single plane -> outside.
    if np.all(x_c > z_c * tan_x) or np.all(x_c < -z_c * tan_x):
        return False
    if np.all(y_c > z_c * tan_y) or np.all(y_c < -z_c * tan_y):
        return False
    return True


def _segment_intersects_aabb_2d(
    x0: float, z0: float, x1: float, z1: float,
    xmin: float, xmax: float, zmin: float, zmax: float,
) -> bool:
    """Exact 2D slab intersection for segment (x0,z0)->(x1,z1) vs [xmin,xmax]x[zmin,zmax]."""
    tmin, tmax = 0.0, 1.0
    for p0, p1, lo, hi in ((x0, x1, xmin, xmax), (z0, z1, zmin, zmax)):
        d = p1 - p0
        if abs(d) < 1e-9:
            if p0 <= lo or p0 >= hi:
                return False
        else:
            inv = 1.0 / d
            t0 = (lo - p0) * inv
            t1 = (hi - p0) * inv
            if t0 > t1:
                t0, t1 = t1, t0
            tmin = max(tmin, t0)
            tmax = min(tmax, t1)
            if tmax <= tmin:
                return False
    return True


def _ray_aabb_distance(origin: np.ndarray, direction: np.ndarray, bmin: np.ndarray, bmax: np.ndarray) -> float | None:
    tmin = 0.0
    tmax = 1e9
    for i in range(3):
        d = float(direction[i])
        if abs(d) < 1e-9:
            if origin[i] < bmin[i] or origin[i] > bmax[i]:
                return None
        else:
            inv_d = 1.0 / d
            t0 = (bmin[i] - origin[i]) * inv_d
            t1 = (bmax[i] - origin[i]) * inv_d
            if t0 > t1:
                t0, t1 = t1, t0
            tmin = max(tmin, t0)
            tmax = min(tmax, t1)
            if tmax < tmin:
                return None
    return float(tmin)


def _check_voxel_los(
    bridge,
    cam_pos: np.ndarray,
    rec: BuildingAuthorityRecord,
    bmin: list[float],
    bmax: list[float],
    vstats: dict[str, Any],
) -> dict[str, Any]:
    """Read-only voxel raycast along sample rays from camera eye to object AABB."""
    if vstats["active_in_original_footprint"] == 0 and vstats["active"] == 0:
        return {
            "status": "no_active_voxels",
            "occluder_id": None,
            "occlusion_evidence": "voxel_active_count",
        }
    slash = getattr(bridge.game, "slash_system", None)
    raster = getattr(bridge.game, "rasterizer", None)
    solid_arr = getattr(bridge, "_vector_solid", None)
    half_sizes = getattr(bridge, "_vector_half_sizes", None)
    reg = getattr(bridge.game, "building_registry", None)
    if (
        slash is None
        or raster is None
        or solid_arr is None
        or half_sizes is None
        or reg is None
        or not getattr(slash, "environment_cells", None)
    ):
        return {
            "status": "unknown",
            "occluder_id": None,
            "occlusion_evidence": "none",
        }

    # Sample center + mid-top + left/right midpoints of the object's original AABB.
    cx = 0.5 * (bmin[0] + bmax[0])
    cy = 0.5 * (bmin[1] + bmax[1])
    cz = 0.5 * (bmin[2] + bmax[2])
    sample_targets = [
        np.array([cx, cy, cz], dtype=np.float64),
        np.array([cx, min(bmax[1] - 0.1, cy + 0.35), cz], dtype=np.float64),
        np.array([bmin[0] + 0.1, cy, cz], dtype=np.float64),
        np.array([bmax[0] - 0.1, cy, cz], dtype=np.float64),
    ]

    cell_size = float(slash.environment_cell_size)
    cells = slash.environment_cells
    n_solid = len(solid_arr)
    last_occluder: str | None = None

    for tgt in sample_targets:
        diff = tgt - cam_pos
        dist = float(np.linalg.norm(diff))
        if dist < 0.25:
            return {
                "status": "voxel_line_of_sight_clear",
                "occluder_id": None,
                "occlusion_evidence": "voxel_raycast",
            }
        direction = diff / dist
        # Step along the ray in cell_size * 0.5 increments to gather candidate cells.
        steps = max(2, int(dist / max(0.4, cell_size * 0.5)) + 1)
        visited_cells: set[tuple[int, int, int]] = set()
        occluded_by: str | None = None
        best_t = dist - 0.15
        cand_chunks: list[Any] = []
        for k in range(1, steps):
            t_s = (k / steps) * (dist - 0.15)
            p = cam_pos + direction * t_s
            ck = (
                math.floor(float(p[0]) / cell_size),
                math.floor(float(p[1]) / cell_size),
                math.floor(float(p[2]) / cell_size),
            )
            if ck in visited_cells:
                continue
            visited_cells.add(ck)
            idxs = cells.get(ck)
            if idxs:
                cand_chunks.append(idxs)
        if cand_chunks:
            cand = np.unique(np.concatenate([np.asarray(c, dtype=np.int64) for c in cand_chunks]))
            mask = (cand < n_solid) & ~((cand >= rec.slot_start) & (cand < rec.slot_stop))
            cand = cand[mask]
            if len(cand):
                live = solid_arr[cand] & raster.active[cand]
                cand = cand[live]
            if len(cand):
                vps = (raster.positions[cand] + raster.offsets[cand]).astype(np.float64)
                hs = half_sizes[cand].astype(np.float64)[:, None]
                bmins = vps - hs
                bmaxs = vps + hs
                tmin = np.zeros(len(cand), dtype=np.float64)
                tmax = np.full(len(cand), best_t, dtype=np.float64)
                alive_ray = np.ones(len(cand), dtype=np.bool_)
                for axis in range(3):
                    d_ax = float(direction[axis])
                    o_ax = float(cam_pos[axis])
                    if abs(d_ax) < 1e-9:
                        alive_ray &= (o_ax >= bmins[:, axis]) & (o_ax <= bmaxs[:, axis])
                    else:
                        inv_d = 1.0 / d_ax
                        t0_ax = (bmins[:, axis] - o_ax) * inv_d
                        t1_ax = (bmaxs[:, axis] - o_ax) * inv_d
                        lo_ax = np.minimum(t0_ax, t1_ax)
                        hi_ax = np.maximum(t0_ax, t1_ax)
                        tmin = np.maximum(tmin, lo_ax)
                        tmax = np.minimum(tmax, hi_ax)
                        alive_ray &= tmax >= tmin
                hit_mask = alive_ray & (tmin > 0.15) & (tmin < best_t)
                if hit_mask.any():
                    hit_idxs = cand[hit_mask]
                    hit_ts = tmin[hit_mask]
                    for order_i in np.argsort(hit_ts):
                        slot = int(hit_idxs[order_i])
                        owner = reg.owner_of_slot(slot)
                        if owner is not None and owner.bldg_id == rec.bldg_id:
                            continue
                        best_t = float(hit_ts[order_i])
                        occluded_by = owner.bldg_id if owner is not None else "unknown_solid_voxel"
                        break
        if occluded_by is None:
            return {
                "status": "voxel_line_of_sight_clear",
                "occluder_id": None,
                "occlusion_evidence": "voxel_raycast",
            }
        last_occluder = occluded_by

    return {
        "status": "occluded",
        "occluder_id": last_occluder,
        "occlusion_evidence": "voxel_raycast",
    }


def _resolve_blocking_objects(bridge, actor, dx: float, dz: float) -> list[str]:
    """Identify blocking building_registry IDs for a failed player movement step."""
    reg = getattr(bridge.game, "building_registry", None)
    if reg is None:
        return []
    _, height, radius = bridge._body_dims(actor)
    metric = bridge._metric_scene()
    rad = radius if metric else 0.55
    feet = float(getattr(actor, "base_y", 0.0))
    head = feet + (height if metric else 1.8)
    start = (float(actor.anchor[0]), float(actor.anchor[1]))
    step_len = max(0.35, math.hypot(dx, dz))
    if math.hypot(dx, dz) > 1e-6:
        ux, uz = dx / math.hypot(dx, dz), dz / math.hypot(dx, dz)
    else:
        ux, uz = 0.0, 0.0
    end = (start[0] + ux * step_len, start[1] + uz * step_len)
    half_max = float(bridge._vector_half_sizes.max(initial=0.4)) if len(bridge._vector_half_sizes) else 0.4
    centers, half, _hy, ids = web_movement._nearby_boxes(
        bridge.game,
        bridge._vector_solid,
        bridge._vector_half_sizes,
        half_max,
        start,
        end,
        feet,
        head,
        rad + 0.15,
        return_ids=True,
    )
    if not len(ids):
        return []
    # Keep boxes roughly in front of / touching the player's motion.
    owners: list[str] = []
    seen: set[str] = set()
    dists = (centers[:, 0] - end[0]) ** 2 + (centers[:, 2] - end[1]) ** 2
    order = np.argsort(dists)
    for k in order[:16]:
        slot = int(ids[k])
        rec = reg.owner_of_slot(slot)
        oid = rec.bldg_id if rec is not None else "unknown_solid_voxel"
        if oid not in seen:
            seen.add(oid)
            owners.append(oid)
            if len(owners) >= 3:
                break
    return owners


class VectorTranslatorRecorder:
    """Bounded discrete event recorder attached to ArenaBridge.

    Zero overhead when `enabled` is False: every hook returns on line 1.
    """

    def __init__(self, *, enabled: bool = False, capacity: int = 160):
        self.enabled: bool = bool(enabled)
        self.events: deque[dict[str, Any]] = deque(maxlen=max(32, int(capacity)))
        self._seq: int = 0
        self._last_block_at: dict[tuple[str, tuple[str, ...]], float] = {}
        self._last_actor_pos: dict[str, tuple[float, float]] = {}
        self._last_actor_zone: dict[str, str] = {}
        self._destroyed_footprints: dict[str, dict[str, Any]] = {}
        self._traversed_footprints: set[tuple[str, str]] = set()
        self._v2_sessions: dict[str, SemanticStreamSession] = {}
        self._motion_trail: dict[str, deque[tuple[float, float, float, float, bool]]] = {}

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)

    def clear(self) -> None:
        self.events.clear()
        self._last_block_at.clear()
        self._last_actor_pos.clear()
        self._last_actor_zone.clear()
        self._destroyed_footprints.clear()
        self._traversed_footprints.clear()
        for sess in self._v2_sessions.values():
            sess.reset()
        self._v2_sessions.clear()
        self._motion_trail.clear()

    def get_v2_session(self, session_id: str = "default") -> SemanticStreamSession:
        sid = str(session_id or "default")
        sess = self._v2_sessions.get(sid)
        if sess is None:
            sess = SemanticStreamSession(sid)
            self._v2_sessions[sid] = sess
        return sess

    def _push(self, *, tick: int, sim_t: float, event_type: str, **fields: Any) -> dict[str, Any]:
        self._seq += 1
        ev = {
            "event_id": f"ev-{self._seq}",
            "seq": self._seq,
            "tick": int(tick),
            "sim_t": round(float(sim_t), 4),
            "type": event_type,
            **fields,
        }
        self.events.append(ev)
        return ev

    def record_skill_cast(
        self,
        *,
        tick: int,
        sim_t: float,
        actor_id: str,
        skill: str,
        skill_key: str | None,
        ok: bool,
        reason: str | None = None,
        origin: tuple[float, float, float] | list[float] | None = None,
        direction: tuple[float, float, float] | list[float] | None = None,
        yaw_rad: float | None = None,
        pitch_rad: float | None = None,
    ) -> None:
        if not self.enabled:
            return
        ev = self._push(
            tick=tick,
            sim_t=sim_t,
            event_type="skill_cast",
            actor_id=str(actor_id),
            skill=str(skill),
            skill_label=_SKILL_ZH_LABELS.get(str(skill), str(skill)),
            skill_key=str(skill_key) if skill_key else None,
            ok=bool(ok),
            reason=str(reason) if reason else None,
            status="engine_triggered" if ok else "rejected",
            origin=_round_vec(origin) if origin is not None else None,
            direction=_round_vec(direction) if direction is not None else None,
            yaw_rad=round(float(yaw_rad), 4) if yaw_rad is not None else None,
            pitch_rad=round(float(pitch_rad), 4) if pitch_rad is not None else None,
        )
        return ev

    def record_destruction(
        self,
        bridge,
        *,
        mode: str,
        center,
        radius: float,
        direct_ids: tuple[int, ...] = (),
        secondary_ids: tuple[int, ...] = (),
    ) -> None:
        if not self.enabled:
            return
        all_ids = tuple(direct_ids) + tuple(secondary_ids)
        if not all_ids:
            return
        reg = getattr(bridge.game, "building_registry", None)
        if reg is None:
            return
        by_owner: dict[str, int] = {}
        for slot in all_ids:
            rec = reg.owner_of_slot(int(slot))
            oid = rec.bldg_id if rec is not None else "unknown_unregistered_voxel"
            by_owner[oid] = by_owner.get(oid, 0) + 1

        ctx = getattr(bridge.game, "_active_skill_context", None) or {}
        cause_actor = ctx.get("actor_id")
        cause_skill = ctx.get("skill")
        cause_proj = ctx.get("projectile_id")
        cause_cast_ev = ctx.get("cast_event_id")
        sim_t = float(getattr(bridge.game, "elapsed", 0.0))
        tick = int(getattr(bridge, "tick", 0))
        int_reg = _interior_registry(bridge)
        landmarks = _landmark_map(bridge)

        for oid, hit_count in sorted(by_owner.items(), key=lambda kv: -kv[1])[:8]:
            rec = reg.get(oid) if oid != "unknown_unregistered_voxel" else None
            if rec is not None:
                vstats = _voxel_footprint_stats(bridge, rec)
                label, sem_type, _ = _describe_record_semantics(rec, int_reg, landmarks)
                state_after = _object_state_label(rec, vstats)
                blocks_after = bool(vstats["blocks_original_footprint"])
                # Track damaged/cleared obstacles so we can verify actual player traversal once rubble clears.
                if (vstats["claimed_destroyed"] > 0 or not blocks_after) and rec.half_w <= 6.0 and rec.half_d <= 6.0:
                    raster = getattr(bridge.game, "rasterizer", None)
                    hs_arr = getattr(bridge, "_vector_half_sizes", None)
                    y_min, y_max = 0.0, float(rec.height)
                    if raster is not None and rec.slot_stop > rec.slot_start:
                        ys = raster.positions[rec.slot_start:rec.slot_stop, 1]
                        if len(ys):
                            hs_max = float(hs_arr[rec.slot_start:rec.slot_stop].max()) if hs_arr is not None and len(hs_arr) >= rec.slot_stop else 0.25
                            y_min = max(0.0, float(ys.min()) - hs_max)
                            y_max = max(y_min + 0.2, float(ys.max()) + hs_max)
                    self._destroyed_footprints[oid] = {
                        "object_id": oid,
                        "label": label,
                        "cx": float(rec.cx),
                        "cz": float(rec.cz),
                        "half_w": float(rec.half_w),
                        "half_d": float(rec.half_d),
                        "y_min": y_min,
                        "y_max": y_max,
                        "destroyed_at_sim_t": sim_t,
                        "destroyed_at_tick": tick,
                        "cause_skill": cause_skill,
                        "cause_actor_id": cause_actor,
                        "cause_projectile_id": cause_proj,
                        "cause_cast_event_id": cause_cast_ev,
                    }
            else:
                vstats = None
                label = "unknown"
                sem_type = "unknown"
                state_after = "damaged"
                blocks_after = None

            self._push(
                tick=tick,
                sim_t=sim_t,
                event_type="object_destroyed" if state_after == "destroyed" else "object_damaged",
                object_id=oid,
                object_label=label,
                semantic_type=sem_type,
                mode=str(mode),
                impact_center=_round_vec(center),
                impact_radius_m=round(float(radius), 3),
                affected_voxels=int(hit_count),
                state_after=state_after,
                solid_in_original_footprint_after=(
                    int(vstats["solid_in_original_footprint"]) if vstats is not None else None
                ),
                blocks_original_footprint_after=blocks_after,
                cause={
                    "actor_id": cause_actor,
                    "skill": cause_skill,
                    "skill_label": _SKILL_ZH_LABELS.get(str(cause_skill), cause_skill) if cause_skill else None,
                    "projectile_id": cause_proj,
                    "cast_event_id": cause_cast_ev,
                } if cause_skill or cause_actor else None,
            )

    def record_collision_blocked(
        self,
        bridge,
        *,
        actor,
        dx: float,
        dz: float,
    ) -> None:
        if not self.enabled:
            return
        sim_t = float(getattr(bridge.game, "elapsed", 0.0))
        actor_id = str(actor.identifier)
        # Always sample blocked walk attempts into motion_trail so stuck detection sees zero-displacement holds
        trail = self._motion_trail.get(actor_id)
        if trail is None:
            trail = deque(maxlen=40)
            self._motion_trail[actor_id] = trail
        if not trail or (sim_t - trail[-1][0]) >= 0.10:
            trail.append((sim_t, float(actor.anchor[0]), float(getattr(actor, "base_y", 0.0)), float(actor.anchor[1]), True))
        blockers = _resolve_blocking_objects(bridge, actor, dx, dz)
        key = (actor_id, tuple(blockers))
        last_t = self._last_block_at.get(key, -1e9)
        if sim_t - last_t < 0.35:
            return
        self._last_block_at[key] = sim_t
        reg = getattr(bridge.game, "building_registry", None)
        int_reg = _interior_registry(bridge)
        landmarks = _landmark_map(bridge)
        blocker_labels = []
        for bid in blockers:
            rec = reg.get(bid) if reg is not None else None
            if rec is not None:
                lbl, _, _ = _describe_record_semantics(rec, int_reg, landmarks)
                blocker_labels.append(lbl)
            else:
                blocker_labels.append("unknown")
        self._push(
            tick=int(getattr(bridge, "tick", 0)),
            sim_t=sim_t,
            event_type="collision_blocked",
            actor_id=actor_id,
            position=_round_vec((actor.anchor[0], getattr(actor, "base_y", 0.0), actor.anchor[1])),
            blocking_object_ids=blockers,
            blocking_object_labels=blocker_labels,
        )

    def note_actor_motion(self, bridge, actor) -> None:
        if not self.enabled or actor is None:
            return
        actor_id = str(actor.identifier)
        x, z = float(actor.anchor[0]), float(actor.anchor[1])
        y = float(getattr(actor, "base_y", 0.0))
        sim_t = float(getattr(bridge.game, "elapsed", 0.0))
        walk_active = bool(bridge._walk_intent is not None and bridge._walk_intent[0] is actor)

        # Record bounded motion trail samples (~8Hz or on meaningful displacement) for speed/gait/stuck diagnostics
        trail = self._motion_trail.get(actor_id)
        if trail is None:
            trail = deque(maxlen=40)
            self._motion_trail[actor_id] = trail
        if (
            not trail
            or (sim_t - trail[-1][0]) >= 0.12
            or ((x - trail[-1][1]) ** 2 + (y - trail[-1][2]) ** 2 + (z - trail[-1][3]) ** 2) >= 0.09
        ):
            trail.append((sim_t, x, y, z, walk_active))

        prev = self._last_actor_pos.get(actor_id)
        if prev is not None and (x - prev[0]) ** 2 + (z - prev[1]) ** 2 < 0.0625:
            return
        self._last_actor_pos[actor_id] = (x, z)
        tick = int(getattr(bridge, "tick", 0))

        zone = _actor_zone(bridge, x, z)
        zone_sig = f"{zone['kind']}:{zone.get('building_id')}:{zone.get('portal_id')}"
        prev_sig = self._last_actor_zone.get(actor_id)
        if prev_sig is not None and prev_sig != zone_sig:
            self._push(
                tick=tick,
                sim_t=sim_t,
                event_type="zone_transition",
                actor_id=actor_id,
                position=_round_vec((x, getattr(actor, "base_y", 0.0), z)),
                from_zone=prev_sig,
                to_zone=zone,
            )
        self._last_actor_zone[actor_id] = zone_sig

        # Check if actor actually moved into or across the strict 3D original volume
        # of a recently cleared obstacle (never trigger while standing outside the footprint).
        if prev is not None and ((x - prev[0]) ** 2 + (z - prev[1]) ** 2) >= 0.01:
            actor_feet = float(getattr(actor, "base_y", 0.0))
            _, body_h, _ = bridge._body_dims(actor)
            actor_head = actor_feet + float(body_h)
            for oid, fp in list(self._destroyed_footprints.items()):
                if (actor_id, oid) in self._traversed_footprints:
                    continue
                if sim_t < fp["destroyed_at_sim_t"]:
                    continue
                fp_ymin = float(fp.get("y_min", 0.0))
                fp_ymax = float(fp.get("y_max", 2.0))
                if not (actor_feet < fp_ymax and actor_head > fp_ymin):
                    continue
                xmin, xmax = fp["cx"] - fp["half_w"], fp["cx"] + fp["half_w"]
                zmin, zmax = fp["cz"] - fp["half_d"], fp["cz"] + fp["half_d"]
                inside_now = (xmin < x < xmax) and (zmin < z < zmax)
                crossed = _segment_intersects_aabb_2d(prev[0], prev[1], x, z, xmin, xmax, zmin, zmax)
                if inside_now or crossed:
                    self._traversed_footprints.add((actor_id, oid))
                    self._push(
                        tick=tick,
                        sim_t=sim_t,
                        event_type="footprint_traversed",
                        actor_id=actor_id,
                        object_id=oid,
                        object_label=fp["label"],
                        position=_round_vec((x, getattr(actor, "base_y", 0.0), z)),
                        after_destruction_sim_t=round(fp["destroyed_at_sim_t"], 4),
                    )


    def summarize_actor_motion(self, bridge, actor, sim_t: float, window_s: float = 3.0) -> dict[str, Any]:
        actor_id = str(actor.identifier)
        x, y, z = float(actor.anchor[0]), float(getattr(actor, "base_y", 0.0)), float(actor.anchor[1])
        vy = float(getattr(actor, "_jump_vy", 0.0) or 0.0)
        shift_mode = str(getattr(actor, "_shift_mode", "normal") or "normal")
        walk_active = bool(bridge._walk_intent is not None and bridge._walk_intent[0] is actor)

        trail = [pt for pt in (self._motion_trail.get(actor_id) or ()) if sim_t - pt[0] <= window_s]
        if not trail or (x - trail[-1][1]) ** 2 + (z - trail[-1][3]) ** 2 > 1e-4:
            trail.append((sim_t, x, y, z, walk_active))

        path_m = 0.0
        max_step_m = 0.0
        max_step_speed = 0.0
        for i in range(1, len(trail)):
            dt = max(1e-4, trail[i][0] - trail[i - 1][0])
            step = math.hypot(trail[i][1] - trail[i - 1][1], trail[i][3] - trail[i - 1][3])
            path_m += step
            if step > max_step_m:
                max_step_m = step
            if dt <= 0.09 and (step / dt) > max_step_speed:
                max_step_speed = step / dt

        net_m = math.hypot(trail[-1][1] - trail[0][1], trail[-1][3] - trail[0][3]) if len(trail) >= 2 else 0.0

        # Recent instantaneous velocity over last ~0.35s
        speed_mps = 0.0
        move_dir: list[float] | None = None
        for pt in reversed(trail[:-1]):
            dt_r = trail[-1][0] - pt[0]
            if dt_r >= 0.08:
                dx = trail[-1][1] - pt[1]
                dz = trail[-1][3] - pt[3]
                dist_r = math.hypot(dx, dz)
                speed_mps = dist_r / dt_r
                if dist_r > 0.03:
                    move_dir = [round(dx / dist_r, 3), round(dz / dist_r, 3)]
                break

        # Walk-intent stuck detection: over the trailing >=0.35s of continuous walk_active,
        # check whether max displacement from current position stayed < 0.12m.
        stuck_dur = 0.0
        if walk_active and len(trail) >= 2:
            cur_t, cur_x, _, cur_z, _ = trail[-1]
            oldest_stuck_t = cur_t
            for pt in reversed(trail[:-1]):
                if not pt[4]:
                    break
                if math.hypot(cur_x - pt[1], cur_z - pt[3]) >= 0.12:
                    break
                oldest_stuck_t = pt[0]
            if (cur_t - oldest_stuck_t) >= 0.35:
                stuck_dur = cur_t - oldest_stuck_t

        # Authoritative gait classification
        if vy > 4.5:
            gait = "launched"
        elif vy > 0.35:
            gait = "jump_rise"
        elif vy < -0.35 or y > 0.45:
            gait = "fall" if vy < -0.35 else "airborne"
        elif shift_mode == "climb":
            gait = "climb"
        elif (walk_active or speed_mps > 0.4) and shift_mode == "sprint":
            gait = "sprint"
        elif walk_active or speed_mps > 0.4:
            gait = "walk"
        else:
            gait = "idle"

        # Downsample trail to at most 5 waypoints
        waypoints: list[list[float]] = []
        if path_m > 0.25 and len(trail) >= 2:
            idxs = sorted(set([0, len(trail) // 4, len(trail) // 2, (3 * len(trail)) // 4, len(trail) - 1]))
            waypoints = [[round(trail[i][1], 2), round(trail[i][2], 2), round(trail[i][3], 2)] for i in idxs]

        return {
            "gait": gait,
            "speed_mps": round(speed_mps, 2),
            "vy_mps": round(vy, 2),
            "move_dir": move_dir,
            "path_m_3s": round(path_m, 2),
            "net_m_3s": round(net_m, 2),
            "waypoints": waypoints,
            "stuck_walk_s": round(stuck_dur, 2),
            "max_step_m": round(max_step_m, 2),
            "max_step_speed_mps": round(max_step_speed, 2),
        }


def _build_camera_state(bridge, player, camera_input: dict[str, Any] | None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    conflicts: list[dict[str, Any]] = []
    backend_aim = None
    if player is not None:
        eye_h, _, _ = web_fps_aim.dims(player, metric_height=bridge._metric_height())
        eye = (float(player.anchor[0]), float(getattr(player, 'base_y', 0.0)) + float(eye_h), float(player.anchor[1]))
        yaw = getattr(player, "_fps_yaw", None)
        pitch = getattr(player, "_fps_pitch", None)
        if yaw is None:
            yaw = float(getattr(player, "yaw", 0.0))
        if pitch is None:
            pitch = 0.0
        fwd = [
            -math.sin(float(yaw)) * math.cos(float(pitch)),
            math.sin(float(pitch)),
            -math.cos(float(yaw)) * math.cos(float(pitch)),
        ]
        backend_aim = {
            "source": "backend_player_aim",
            "mode": "first_person" if getattr(player, "_player_controlled", False) else "unknown",
            "position": _round_vec(eye),
            "forward": _round_vec(fwd, 4),
            "facing_cardinal": _cardinal_from_forward(fwd[0], fwd[2]),
            "yaw_rad": round(float(yaw), 4),
            "pitch_rad": round(float(pitch), 4),
            "fov_deg": 60.0,
            "aspect": 16.0 / 9.0,
            "near_m": 0.1,
            "far_m": 420.0,
        }

    if isinstance(camera_input, dict) and camera_input.get("position") and camera_input.get("forward"):
        fwd = [float(v) for v in camera_input["forward"]]
        pos = [float(v) for v in camera_input["position"]]
        cam = {
            "source": str(camera_input.get("source") or "browser_three_camera"),
            "mode": str(camera_input.get("mode") or "unknown"),
            "position": _round_vec(pos),
            "forward": _round_vec(fwd, 4),
            "facing_cardinal": _cardinal_from_forward(fwd[0], fwd[2]),
            "yaw_rad": round(float(camera_input["yaw_rad"]), 4) if camera_input.get("yaw_rad") is not None else None,
            "pitch_rad": round(float(camera_input["pitch_rad"]), 4) if camera_input.get("pitch_rad") is not None else None,
            "fov_deg": round(float(camera_input.get("fov_deg", 60.0)), 2),
            "aspect": round(float(camera_input.get("aspect", 16.0 / 9.0)), 4),
            "near_m": round(float(camera_input.get("near_m", 0.1)), 3),
            "far_m": round(float(camera_input.get("far_m", 420.0)), 2),
        }
        if backend_aim is not None and cam["mode"] == "player":
            dist_eye = math.dist(pos, backend_aim["position"])
            if dist_eye > 1.25:
                conflicts.append({
                    "kind": "camera_position_mismatch",
                    "browser_camera_pos": cam["position"],
                    "backend_player_eye": backend_aim["position"],
                    "delta_m": round(dist_eye, 3),
                })
        return cam, conflicts

    if backend_aim is not None:
        return backend_aim, conflicts

    return {
        "source": "unavailable",
        "mode": "unknown",
        "position": None,
        "forward": None,
        "facing_cardinal": "unknown",
        "yaw_rad": None,
        "pitch_rad": None,
        "fov_deg": None,
        "aspect": None,
        "near_m": None,
        "far_m": None,
    }, conflicts


def _collect_unregistered_nearby_voxels(bridge, px: float, pz: float, radius_m: float = 8.0) -> dict[str, Any] | None:
    """Detect any live solid/active voxels near the player with no registry owner."""
    slash = getattr(bridge.game, "slash_system", None)
    raster = getattr(bridge.game, "rasterizer", None)
    reg = getattr(bridge.game, "building_registry", None)
    streamer = getattr(bridge, "_ward_streamer", None)
    if slash is None or raster is None or reg is None or not getattr(slash, "environment_cells", None):
        return None
    floor_end = int(getattr(streamer, "scramble_floor_count", 0) or 0)
    cell_size = float(slash.environment_cell_size)
    cells = slash.environment_cells
    cx0, cx1 = math.floor((px - radius_m) / cell_size), math.floor((px + radius_m) / cell_size)
    cz0, cz1 = math.floor((pz - radius_m) / cell_size), math.floor((pz + radius_m) / cell_size)
    cy0, cy1 = math.floor(-0.5 / cell_size), math.floor(4.0 / cell_size)
    untagged: list[int] = []
    for cx in range(cx0, cx1 + 1):
        for cy in range(cy0, cy1 + 1):
            for cz in range(cz0, cz1 + 1):
                for idx in cells.get((cx, cy, cz), ()):
                    if idx < floor_end:
                        continue
                    if not raster.active[idx]:
                        continue
                    if reg.owner_of_slot(idx) is None:
                        untagged.append(int(idx))
                        if len(untagged) >= 512:
                            break
    if not untagged:
        return None
    pts = raster.positions[untagged] + raster.offsets[untagged]
    bmin = pts.min(axis=0).tolist()
    bmax = pts.max(axis=0).tolist()
    solid_arr = getattr(bridge, "_vector_solid", None)
    solid_cnt = int(solid_arr[untagged].sum()) if solid_arr is not None else 0
    return {
        "id": "unregistered:nearby-unknown-voxels",
        "label": "unknown",
        "semantic_type": "unknown",
        "zone": {"kind": "unknown", "building_id": None, "room_name": None},
        "position": _round_vec(pts.mean(axis=0)),
        "size": _round_vec([bmax[i] - bmin[i] for i in range(3)]),
        "bounds_aabb": {"min": _round_vec(bmin), "max": _round_vec(bmax)},
        "materials": ["unknown"],
        "distance_m": round(math.hypot(float(pts[:, 0].mean()) - px, float(pts[:, 2].mean()) - pz), 2),
        "state": "unknown",
        "layers": {
            "exists_in_world": {
                "present": True,
                "tier": "unregistered_voxels",
                "total_voxels": len(untagged),
                "active_voxels": len(untagged),
                "claimed_destroyed_voxels": 0,
                "displaced_voxels": 0,
            },
            "in_camera_frustum": "unknown",
            "visibility": {
                "status": "unknown",
                "occluder_id": None,
                "occlusion_evidence": "none",
                "screen_render_evidence": "unverified",
            },
            "collision": {
                "has_collision": solid_cnt > 0,
                "solid_voxels": solid_cnt,
                "solid_in_original_footprint": solid_cnt,
                "blocks_original_footprint": solid_cnt > 0,
                "original_footprint_passable": None,
            },
        },
    }


def _build_causal_chains(events: list[dict[str, Any]], objects_by_id: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Build strictly verified causal chains from ordered authoritative events.

    Never infers a hit from skill_cast alone or from position changes alone.
    """
    casts_by_id: dict[str, dict[str, Any]] = {}
    casts_by_actor_skill: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for ev in events:
        if ev.get("type") == "skill_cast" and ev.get("ok"):
            casts_by_id[str(ev["event_id"])] = ev
            key = (str(ev.get("actor_id") or ""), str(ev.get("skill") or ""))
            casts_by_actor_skill.setdefault(key, []).append(ev)

    traversals_by_obj: dict[str, list[dict[str, Any]]] = {}
    for ev in events:
        if ev.get("type") == "footprint_traversed" and ev.get("object_id"):
            traversals_by_obj.setdefault(str(ev["object_id"]), []).append(ev)

    chains: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for ev in events:
        if ev.get("type") not in ("object_destroyed", "object_damaged"):
            continue
        cause = ev.get("cause")
        if not isinstance(cause, dict):
            continue
        c_actor = str(cause.get("actor_id") or "")
        c_skill = str(cause.get("skill") or "")
        oid = str(ev.get("object_id") or "")
        if not (c_actor and c_skill and oid):
            continue
        # Strict cast matching: prefer exact bound cast_event_id; if absent, only match
        # when there is a UNIQUE candidate cast in window (never guess between two casts).
        explicit_cast_id = cause.get("cast_event_id")
        matching_cast = None
        if explicit_cast_id:
            cand = casts_by_id.get(str(explicit_cast_id))
            if (
                cand is not None
                and str(cand.get("actor_id") or "") == c_actor
                and str(cand.get("skill") or "") == c_skill
                and float(ev["sim_t"]) >= float(cand["sim_t"]) - 1e-4
            ):
                matching_cast = cand
        else:
            candidates = [
                cast_ev
                for cast_ev in casts_by_actor_skill.get((c_actor, c_skill), ())
                if -1e-4 <= (float(ev["sim_t"]) - float(cast_ev["sim_t"])) <= 6.0
            ]
            if len(candidates) == 1:
                matching_cast = candidates[0]
        if matching_cast is None:
            continue
        pair_key = (matching_cast["event_id"], oid)
        if pair_key in seen_pairs:
            continue
        seen_pairs.add(pair_key)

        # Only stitch traversal by the SAME actor into this actor's causal chain.
        trav_ev = None
        for tv in traversals_by_obj.get(oid, ()):
            if (
                str(tv.get("actor_id") or "") == c_actor
                and float(tv["sim_t"]) >= float(ev["sim_t"]) - 1e-4
            ):
                trav_ev = tv
                break

        cur_obj = (objects_by_id or {}).get(oid)
        if cur_obj is not None:
            blocks_after = cur_obj["layers"]["collision"]["blocks_original_footprint"]
        else:
            blocks_after = ev.get("blocks_original_footprint_after")
        chain = {
            "kind": "skill_destruction_and_passage" if blocks_after is False else "skill_object_damage",
            "actor_id": c_actor,
            "skill": c_skill,
            "skill_label": _SKILL_ZH_LABELS.get(c_skill, c_skill),
            "object_id": oid,
            "object_label": ev.get("object_label") or oid,
            "cast_event_id": matching_cast["event_id"],
            "destruction_event_id": ev["event_id"],
            "traversal_event_id": trav_ev["event_id"] if trav_ev is not None else None,
            "blocks_original_footprint_after": blocks_after,
            "original_footprint_traversed": trav_ev is not None,
            "evidence_event_ids": [
                eid for eid in (
                    matching_cast["event_id"],
                    ev["event_id"],
                    trav_ev["event_id"] if trav_ev is not None else None,
                )
                if eid is not None
            ],
        }
        chains.append(chain)
    return chains


def translate_world(
    bridge,
    *,
    camera: dict[str, Any] | None = None,
    render_diag: dict[str, Any] | None = None,
    max_objects: int = DEFAULT_MAX_OBJECTS,
    max_events: int = DEFAULT_MAX_EVENTS,
    max_bytes: int | None = None,
    radius_m: float = DEFAULT_RADIUS_M,
    event_window_s: float = DEFAULT_EVENT_WINDOW_S,
    format: str = "v1",
    mode: str = "auto",
    session_id: str = "default",
    target: str | None = None,
    reset_stream: bool = False,
    include_sight: bool = False,
) -> dict[str, Any]:
    """On-demand read-only translation of nearby world state and recent events."""
    t0 = time.perf_counter()
    fmt = str(format or "v1").lower()
    max_objects = max(1, min(64, int(max_objects)))
    max_events = max(0, min(128, int(max_events)))
    if max_bytes is None:
        max_bytes = DEFAULT_V2_MAX_BYTES if fmt == "v2" else DEFAULT_MAX_BYTES
    min_cap = 512 if fmt == "v2" else 1024
    max_bytes = max(min_cap, min(262144, int(max_bytes)))
    radius_m = max(4.0, min(120.0, float(radius_m)))
    event_window_s = max(1.0, min(60.0, float(event_window_s)))

    game = bridge.game
    sim_t = float(getattr(game, "elapsed", 0.0))
    tick = int(getattr(bridge, "tick", 0))
    scene_id = str(getattr(getattr(game, "scene_blueprint", None), "scene_id", "unknown"))

    actors_map = getattr(getattr(game, "roster", None), "actors", {}) or {}
    # Strictly only select an actor that is actually player-controlled; never
    # impersonate an AI actor (e.g. Mahoraga/Sukuna) as player in spectator mode.
    player = next((a for a in actors_map.values() if getattr(a, "_player_controlled", False)), None)

    cam_state, conflicts = _build_camera_state(bridge, player, camera)
    cam_pos_np = np.asarray(cam_state["position"], dtype=np.float64) if cam_state["position"] is not None else None
    has_camera = cam_pos_np is not None and cam_state["forward"] is not None

    if player is not None:
        px = float(player.anchor[0])
        py = float(getattr(player, "base_y", 0.0))
        pz = float(player.anchor[1])
        spatial_anchor = "player"
    elif cam_pos_np is not None:
        px = float(cam_pos_np[0])
        py = float(cam_pos_np[1])
        pz = float(cam_pos_np[2])
        spatial_anchor = "camera"
    else:
        px, py, pz = 0.0, 0.0, 0.0
        spatial_anchor = "scene_origin" 

    # Render diagnostics provenance
    if isinstance(render_diag, dict):
        render_diag_block = {"status": "browser_reported", **render_diag}
        vec_eng = render_diag.get("vectorEngine")
        if isinstance(vec_eng, dict) and vec_eng.get("ready") is False:
            conflicts.append({
                "kind": "renderer_not_ready_while_backend_active",
                "backend_tick": tick,
                "renderer_ready": False,
            })
        fx_s = render_diag.get("fx_sight")
        l2_px = fx_s.get("layer2_pixel_probe") if isinstance(fx_s, dict) else None
        l1_items = fx_s.get("layer1_three_fx") if isinstance(fx_s, dict) else None
        any_ab_ok = isinstance(l1_items, list) and any(
            isinstance(it, dict) and isinstance(it.get("ab"), dict) and it["ab"].get("confirmed")
            for it in l1_items
        )
        if isinstance(l2_px, dict) and l2_px.get("ok") and any_ab_ok:
            screen_render_ev = "webgl_pixel_delta_confirmed"
        elif isinstance(l2_px, dict) and l2_px.get("ok"):
            screen_render_ev = "screen_sample_unattributed"
        elif isinstance(fx_s, dict):
            screen_render_ev = "frontend_three_projected_unverified_pixels"
        elif isinstance(vec_eng, dict) and vec_eng.get("ready"):
            screen_render_ev = "renderer_frame_ready_unverified_pixels"
        else:
            screen_render_ev = "unverified"
    else:
        render_diag_block = {"status": "unavailable"}
        screen_render_ev = "unverified"

    recorder = getattr(bridge, "vector_translator", None)
    # Actors
    player_zone = (
        _actor_zone(bridge, px, pz)
        if player is not None
        else {"kind": "unknown", "building_id": None, "room_name": None, "short_name": None, "portal_id": None}
    )
    actors_out: list[dict[str, Any]] = []
    for act in actors_map.values():
        if not getattr(act, "roster_visible", True):
            continue
        ax, ay, az = float(act.anchor[0]), float(getattr(act, "base_y", 0.0)), float(act.anchor[1])
        is_player = bool(getattr(act, "_player_controlled", False))
        dist_p = math.hypot(ax - px, az - pz)
        if not is_player and dist_p > max(radius_m * 2.0, 60.0):
            continue
        az_info = player_zone if act is player else _actor_zone(bridge, ax, az)
        yaw = getattr(act, "_fps_yaw", None)
        if yaw is None:
            yaw = float(getattr(act, "yaw", 0.0))
        pitch = float(getattr(act, "_fps_pitch", 0.0) or 0.0)
        actors_out.append({
            "id": str(act.identifier),
            "preset": str(getattr(act, "preset", "unknown")),
            "is_player_controlled": is_player,
            "alive": bool(getattr(act, "alive", True)),
            "hp": round(float(getattr(act, "hp", 0.0)), 2),
            "max_hp": round(float(getattr(act, "max_hp", 0.0)), 2),
            "position": _round_vec((ax, ay, az)),
            "distance_to_player_m": round(dist_p, 2) if player is not None else None,
            "yaw_rad": round(float(yaw), 4),
            "pitch_rad": round(float(pitch), 4),
            "zone": az_info,
            "action_state": {
                "walk_active": bool(bridge._walk_intent is not None and bridge._walk_intent[0] is act),
                "cast_busy": bool(getattr(act, "_cast_busy_timer", 0.0) > 0.0),
            },
            "motion": (
                recorder.summarize_actor_motion(bridge, act, sim_t)
                if (recorder is not None and hasattr(recorder, "summarize_actor_motion"))
                else {"gait": "unknown", "speed_mps": 0.0, "vy_mps": 0.0, "move_dir": None, "path_m_3s": 0.0, "net_m_3s": 0.0, "waypoints": [], "stuck_walk_s": 0.0, "max_step_m": 0.0, "max_step_speed_mps": 0.0}
            ),
        })

    # Recent events from recorder + combat_feel.projectile_events
    raw_events: list[dict[str, Any]] = []
    if recorder is not None:
        for ev in recorder.events:
            if sim_t - float(ev.get("sim_t", 0.0)) <= event_window_s:
                raw_events.append(dict(ev))

    feel = getattr(game, "combat_feel", None)
    if feel is not None:
        for pe in getattr(feel, "projectile_events", ()):
            pe_t = pe.get("at")
            if pe_t is not None and sim_t - float(pe_t) > event_window_s:
                continue
            raw_events.append({
                "event_id": f"proj-ev-{pe.get('seq', 0)}",
                "seq": int(pe.get("seq", 0)),
                "tick": tick,
                "sim_t": round(float(pe_t), 4) if pe_t is not None else round(sim_t, 4),
                "type": "projectile_event",
                "actor_id": pe.get("owner_id"),
                "skill": pe.get("skill"),
                "skill_label": _SKILL_ZH_LABELS.get(str(pe.get("skill") or ""), pe.get("skill")),
                "kind": pe.get("kind"),
                "point": pe.get("point"),
                "target_kind": pe.get("target_kind"),
                "projectile_id": pe.get("id"),
                "status": "engine_triggered",
            })

    raw_events.sort(key=lambda e: (float(e.get("sim_t", 0.0)), int(e.get("seq", 0))))
    events_total = len(raw_events)
    player_id_str = str(player.identifier) if player is not None else ""
    if events_total > max_events:
        # Prioritize player actions, traversals, collisions, and player-caused or interior events
        # over distant background building damage when enforcing max_events.
        def _ev_priority(e: dict[str, Any]) -> tuple[int, float, int]:
            et = e.get("type")
            c = e.get("cause") or {}
            is_player_ev = (
                e.get("actor_id") == player_id_str
                or c.get("actor_id") == player_id_str
                or et in ("skill_cast", "collision_blocked", "zone_transition", "footprint_traversed")
            )
            is_interior_obj = "/interior/" in str(e.get("object_id") or "")
            tier = 0 if is_player_ev else (1 if is_interior_obj else 2)
            return (tier, -float(e.get("sim_t", 0.0)), -int(e.get("seq", 0)))

        kept = sorted(raw_events, key=_ev_priority)[:max_events]
        kept.sort(key=lambda e: (float(e.get("sim_t", 0.0)), int(e.get("seq", 0))))
        events_out = kept
        events_truncated = events_total - len(events_out)
    else:
        events_out = raw_events
        events_truncated = 0

    recent_touched_ids = {
        str(e["object_id"])
        for e in events_out
        if e.get("object_id")
    } | {
        str(bid)
        for e in events_out
        for bid in (e.get("blocking_object_ids") or ())
    }

    # Objects via existing building_registry spatial query (never enumerate whole ward)
    reg = getattr(game, "building_registry", None)
    int_reg = _interior_registry(bridge)
    landmarks = _landmark_map(bridge)
    candidates = reg.in_radius(px, pz, radius_m) if reg is not None else []
    objects_total = len(candidates)

    def _priority_key(rec: BuildingAuthorityRecord):
        dist = math.hypot(
            max(0.0, abs(px - rec.cx) - rec.half_w),
            max(0.0, abs(pz - rec.cz) - rec.half_d),
        )
        is_touched = rec.bldg_id in recent_touched_ids
        is_interior_part = "/interior/" in rec.bldg_id and rec.source_key != ward_interiors.DECOR
        same_building = (
            player_zone.get("building_id") is not None
            and (rec.bldg_id == player_zone["building_id"] or rec.bldg_id.startswith(player_zone["building_id"] + "/"))
        )
        return (
            0 if is_touched else 1,
            0 if (same_building and is_interior_part) else 1,
            0 if same_building else 1,
            0 if is_interior_part else 1,
            dist,
            rec.bldg_id,
        )

    candidates.sort(key=_priority_key)
    selected_recs = candidates[:max_objects]
    objects_truncated = max(0, objects_total - len(selected_recs))

    objects_out: list[dict[str, Any]] = []
    for rec in selected_recs:
        label, sem_type, zone = _describe_record_semantics(rec, int_reg, landmarks)
        vstats = _voxel_footprint_stats(bridge, rec)
        state = _object_state_label(rec, vstats)
        bmin = [rec.cx - rec.half_w, 0.0, rec.cz - rec.half_d]
        bmax = [rec.cx + rec.half_w, float(rec.height), rec.cz + rec.half_d]
        dist_edge = math.hypot(
            max(0.0, abs(px - rec.cx) - rec.half_w),
            max(0.0, abs(pz - rec.cz) - rec.half_d),
        )

        if has_camera:
            in_frustum: bool | str = _aabb_in_frustum(cam_state, bmin, bmax)
            if not in_frustum:
                vis = {
                    "status": "not_in_frustum",
                    "occluder_id": None,
                    "occlusion_evidence": "frustum_cull",
                    "screen_render_evidence": screen_render_ev,
                }
            else:
                los = _check_voxel_los(bridge, cam_pos_np, rec, bmin, bmax, vstats)
                vis = {**los, "screen_render_evidence": screen_render_ev}
        else:
            in_frustum = "unknown"
            vis = {
                "status": "unknown",
                "occluder_id": None,
                "occlusion_evidence": "none",
                "screen_render_evidence": screen_render_ev,
            }

        passable_probe = _probe_footprint_passable(bridge, player, rec, vstats)
        voxel_blocks_fp = vstats["blocks_original_footprint"]
        if passable_probe is not None:
            blocks_fp = not passable_probe
            is_true_mismatch = (
                (vstats["claimed_destroyed"] == 0 and voxel_blocks_fp and passable_probe)
                or ((not voxel_blocks_fp) and (not passable_probe))
            )
            if is_true_mismatch:
                conflicts.append({
                    "kind": "footprint_collision_probe_mismatch",
                    "object_id": rec.bldg_id,
                    "voxel_blocks_original_footprint": voxel_blocks_fp,
                    "sweep_original_footprint_passable": passable_probe,
                })
        else:
            blocks_fp = voxel_blocks_fp

        if (
            rec.tier is BuildingTier.DESTRUCTIBLE_ENTITY
            and rec.source_key != ward_interiors.DECOR
            and vstats["active_in_original_footprint"] > 0
            and vstats["solid_in_original_footprint"] == 0
            and vstats["claimed_destroyed"] == 0
        ):
            conflicts.append({
                "kind": "visual_active_without_solid_collision",
                "object_id": rec.bldg_id,
                "active_in_original_footprint": vstats["active_in_original_footprint"],
                "solid_in_original_footprint": vstats["solid_in_original_footprint"],
            })

        objects_out.append({
            "id": rec.bldg_id,
            "label": label,
            "semantic_type": sem_type,
            "zone": zone,
            "position": _round_vec((rec.cx, rec.height * 0.5, rec.cz)),
            "size": _round_vec((rec.half_w * 2.0, rec.height, rec.half_d * 2.0)),
            "bounds_aabb": {"min": _round_vec(bmin), "max": _round_vec(bmax)},
            "materials": _decode_materials(bridge, rec.slot_start, rec.slot_stop),
            "distance_m": round(dist_edge, 2),
            "state": state,
            "layers": {
                "exists_in_world": {
                    "present": True,
                    "tier": rec.tier.value,
                    "total_voxels": vstats["total"],
                    "active_voxels": vstats["active"],
                    "claimed_destroyed_voxels": vstats["claimed_destroyed"],
                    "displaced_voxels": vstats["displaced"],
                },
                "in_camera_frustum": in_frustum,
                "visibility": vis,
                "collision": {
                    "has_collision": vstats["has_collision"],
                    "solid_voxels": vstats["solid"],
                    "solid_in_original_footprint": vstats["solid_in_original_footprint"],
                    "blocks_original_footprint": blocks_fp,
                    "original_footprint_passable": (
                        passable_probe
                        if passable_probe is not None
                        else (True if rec.source_key == ward_interiors.DECOR else "unknown")
                    ),
                },
            },
        })

    # Check for untagged nearby voxels not owned by any building_registry record
    unreg = _collect_unregistered_nearby_voxels(bridge, px, pz, radius_m=min(8.0, radius_m))
    if unreg is not None and len(objects_out) < max_objects:
        objects_out.append(unreg)

    # Portals for current/nearby interior room
    portals_out: list[dict[str, Any]] = []
    streamer = getattr(bridge, "_ward_streamer", None)
    active_rooms = set(getattr(streamer, "active_room_ids", ()) or ())
    focus_room_id = player_zone.get("building_id")
    if focus_room_id is None:
        # Include MAGNET portals if player is within 18m of MAGNET
        m_rec = reg.get(ward_interiors.MAGNET_ID) if reg is not None else None
        if m_rec is not None and math.hypot(max(0.0, abs(px - m_rec.cx) - m_rec.half_w), max(0.0, abs(pz - m_rec.cz) - m_rec.half_d)) <= 18.0:
            focus_room_id = ward_interiors.MAGNET_ID
    if focus_room_id and int_reg is not None and focus_room_id in int_reg:
        tmpl = int_reg.get(focus_room_id)
        for portal in tmpl.profile.get("portals") or ():
            x0, x1, z0, z1 = portal["bounds_xz"]
            pcx, pcz = 0.5 * (x0 + x1), 0.5 * (z0 + z1)
            blocked_portal = bool(game.collision.blocked_3d(pcx, 0.5, pcz))
            pid = str(portal["id"])
            portals_out.append({
                "id": f"{focus_room_id}/portal/{pid}",
                "portal_id": pid,
                "label": f"{_room_short_name(tmpl.profile.get('room_name', ''), focus_room_id)} / {_PORTAL_ZH_LABELS.get(pid, pid)} ({pid})",
                "building_id": focus_room_id,
                "bounds_xz": [round(float(v), 2) for v in (x0, x1, z0, z1)],
                "clear_height_m": round(float(portal["clear_height"]), 2),
                "room_loaded": focus_room_id in active_rooms,
                "collision_passable": not blocked_portal,
            })

    # Active engine effects (strictly labeled engine_triggered, never player_saw)
    active_effects: list[dict[str, Any]] = []
    if feel is not None:
        for proj in getattr(feel, "projectiles", ()):
            active_effects.append({
                "id": str(proj.identifier),
                "skill": str(proj.skill_name),
                "skill_label": _SKILL_ZH_LABELS.get(str(proj.skill_name), str(proj.skill_name)),
                "owner_id": str(proj.owner_id),
                "position": _round_vec(proj.position),
                "status": "engine_triggered",
            })

    causal_chains = _build_causal_chains(events_out, {o['id']: o for o in objects_out})

    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "coordinate_system": {
            "units": "meters",
            "axes": "right_handed_y_up",
            "forward_at_yaw_0": [0.0, 0.0, -1.0],
            "cardinals": {"N": "-z", "S": "+z", "E": "+x", "W": "-x"},
        },
        "time_basis": {
            "sim_t_s": round(sim_t, 4),
            "tick": tick,
            "wall_ms": round(time.perf_counter() * 1000.0, 2),
            "time_scale": round(float(getattr(game, "time_scale", 1.0)), 3),
            "event_window_s": event_window_s,
        },
        "scene": {
            "scene_id": scene_id,
            "control_mode": "player_controlled" if player is not None else "spectator",
            "player_actor_id": str(player.identifier) if player is not None else None,
            "spatial_anchor": spatial_anchor,
            "player_zone": player_zone,
            "active_room_ids": sorted(active_rooms),
        },
        "camera": cam_state,
        "actors": actors_out,
        "objects": objects_out,
        "portals": portals_out,
        "active_effects": active_effects,
        "recent_events": events_out,
        "causal_chains": causal_chains,
        "evidence_conflicts": conflicts,
        "render_diag": render_diag_block,
        "provenance": {
            "voxels": "game.rasterizer + bridge._vector_solid + game._destruction_claimed",
            "buildings_and_furniture": "game.building_registry + ward_streamer.interior_registry + pack.manifest",
            "actors": "game.roster.actors",
            "collision": "game.collision + web_movement.PlayerSweep + slash_system.environment_cells",
            "skills_and_impacts": "combat_feel.projectiles + combat_feel.projectile_events + vector_translator.events",
            "camera": cam_state["source"],
            "render_diag": render_diag_block["status"],
        },
        "budgets": {
            "max_objects": max_objects,
            "max_events": max_events,
            "max_bytes": max_bytes,
            "radius_m": radius_m,
            "objects_total_in_radius": objects_total,
            "objects_returned": len(objects_out),
            "objects_truncated": objects_truncated,
            "events_total_in_window": events_total,
            "events_returned": len(events_out),
            "events_truncated": events_truncated,
            "byte_budget_enforced": False,
            "bytes_truncated_objects": 0,
            "bytes_truncated_events": 0,
            "export_ms": 0.0,
            "json_bytes": 0,
            "text_bytes": 0,
        },
    }

    if fmt == "v2":
        rec_obj = getattr(bridge, "vector_translator", None)
        if rec_obj is not None and hasattr(rec_obj, "get_v2_session"):
            sess = rec_obj.get_v2_session(session_id)
        else:
            sess = SemanticStreamSession(session_id)
        want_sight = bool(include_sight) or str(mode or "").lower() == "sight"
        eff_mode = "auto" if str(mode or "").lower() == "sight" else str(mode or "auto").lower()
        sight_fn = (lambda omap, amap: compile_sight(bridge, payload, omap, amap)) if want_sight else None
        v2_cap = max(max_bytes, 8192) if (want_sight and max_bytes == DEFAULT_V2_MAX_BYTES) else max_bytes
        return encode_v2_stream(
            payload,
            sess,
            mode=eff_mode,
            target=target,
            max_bytes=v2_cap,
            reset_stream=bool(reset_stream),
            sight_builder=sight_fn,
            t0=t0,
        )

    def _payload_size(p: dict[str, Any]) -> int:
        return len(json.dumps(p, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

    def _refresh_chains() -> None:
        # Never keep a "verified" causal chain whose supporting events were truncated.
        objs_map = {o["id"]: o for o in payload["objects"]}
        payload["causal_chains"] = _build_causal_chains(payload["recent_events"], objs_map)

    # Reserve headroom for export_ms/json_bytes/text_bytes digits when enforcing hard cap.
    effective_cap = max(512, max_bytes - 24)
    raw_bytes = _payload_size(payload)
    dropped_objs = 0
    dropped_evs = 0

    def _sync_budget_flags() -> int:
        payload["budgets"]["byte_budget_enforced"] = True
        payload["budgets"]["bytes_truncated_objects"] = dropped_objs
        payload["budgets"]["bytes_truncated_events"] = dropped_evs
        payload["budgets"]["objects_returned"] = len(payload["objects"])
        payload["budgets"]["objects_truncated"] = objects_truncated + dropped_objs
        payload["budgets"]["events_returned"] = len(payload["recent_events"])
        payload["budgets"]["events_truncated"] = events_truncated + dropped_evs
        _refresh_chains()
        return _payload_size(payload)

    # Stage 1: trim tail objects and oldest events, re-verifying causal_chains every step.
    while raw_bytes > effective_cap and (len(payload["objects"]) > 1 or len(payload["recent_events"]) > 0):
        if len(payload["objects"]) > 4:
            payload["objects"].pop()
            dropped_objs += 1
        elif len(payload["recent_events"]) > 4:
            # Drop lowest-priority event first (never evict skill_cast / interior destruction / traversal before noise).
            def _drop_rank(idx_ev):
                i, e = idx_ev
                et = e.get("type")
                is_int = "/interior/" in str(e.get("object_id") or "")
                if et == "skill_cast":
                    pri = 5
                elif et == "footprint_traversed":
                    pri = 4
                elif et in ("object_destroyed", "object_damaged") and is_int and e.get("semantic_type") != "interior:decor" and (e.get("cause") or {}).get("skill"):
                    pri = 4
                elif et == "zone_transition":
                    pri = 2
                elif et == "collision_blocked":
                    pri = 1
                else:
                    pri = 0
                return (pri, float(e.get("sim_t", 0.0)), i)
            drop_i = min(enumerate(payload["recent_events"]), key=_drop_rank)[0]
            payload["recent_events"].pop(drop_i)
            dropped_evs += 1
        elif len(payload["objects"]) > 1:
            payload["objects"].pop()
            dropped_objs += 1
        elif len(payload["recent_events"]) > 0:
            payload["recent_events"].pop(0)
            dropped_evs += 1
        else:
            break
        raw_bytes = _sync_budget_flags()

    # Stage 2: if still above hard byte cap, progressively trim secondary sections
    # (never dropping player identity/camera before secondary metadata).
    if raw_bytes > effective_cap:
        if payload["portals"]:
            payload["portals"] = []
            raw_bytes = _sync_budget_flags()
    if raw_bytes > effective_cap and payload["active_effects"]:
        payload["active_effects"] = []
        raw_bytes = _sync_budget_flags()
    if raw_bytes > effective_cap and len(payload["actors"]) > 1:
        payload["actors"] = [a for a in payload["actors"] if a.get("is_player_controlled")] or payload["actors"][:1]
        raw_bytes = _sync_budget_flags()
    if raw_bytes > effective_cap and payload.get("provenance"):
        payload["provenance"] = {"truncated": True}
        raw_bytes = _sync_budget_flags()
    if raw_bytes > effective_cap and isinstance(payload.get("render_diag"), dict) and len(payload["render_diag"]) > 1:
        payload["render_diag"] = {"status": payload["render_diag"].get("status", "unavailable")}
        raw_bytes = _sync_budget_flags()
    if raw_bytes > effective_cap and payload["objects"]:
        # Compact remaining object(s) or drop to 0 to honor hard byte cap.
        while raw_bytes > effective_cap and payload["objects"]:
            payload["objects"].pop()
            dropped_objs += 1
            raw_bytes = _sync_budget_flags()
    if raw_bytes > effective_cap and payload["causal_chains"]:
        payload["causal_chains"] = []
        raw_bytes = _payload_size(payload)
    if raw_bytes > effective_cap and payload["evidence_conflicts"]:
        payload["evidence_conflicts"] = payload["evidence_conflicts"][:1]
        raw_bytes = _payload_size(payload)
        if raw_bytes > effective_cap:
            payload["evidence_conflicts"] = []
            raw_bytes = _payload_size(payload)
    if raw_bytes > effective_cap and payload["actors"]:
        payload["actors"] = []
        raw_bytes = _payload_size(payload)
    if raw_bytes > effective_cap:
        payload["coordinate_system"] = {"units": "m", "axes": "y_up"}
        raw_bytes = _payload_size(payload)
    if raw_bytes > effective_cap:
        # Stage 3 ultra-compact envelope for tight caps (e.g. max_bytes=1024).
        payload.pop("provenance", None)
        payload.pop("render_diag", None)
        payload.pop("portals", None)
        payload.pop("active_effects", None)
        payload.pop("evidence_conflicts", None)
        payload["coordinate_system"] = {"units": "m"}
        payload["time_basis"] = {"sim_t_s": round(sim_t, 4), "tick": tick}
        payload["scene"] = {
            "scene_id": scene_id,
            "control_mode": payload["scene"]["control_mode"],
            "player_actor_id": payload["scene"]["player_actor_id"],
        }
        payload["camera"] = {
            "source": cam_state["source"],
            "position": cam_state["position"],
            "forward": cam_state["forward"],
        }
        payload["budgets"] = {
            "max_bytes": max_bytes,
            "byte_budget_enforced": True,
            "objects_truncated": objects_truncated + dropped_objs,
            "events_truncated": events_truncated + dropped_evs,
            "export_ms": 0.0,
            "json_bytes": 0,
            "text_bytes": 0,
        }
        raw_bytes = _payload_size(payload)

    summary_text = render_summary_text(payload)
    export_ms = (time.perf_counter() - t0) * 1000.0
    payload["budgets"]["export_ms"] = round(export_ms, 3)
    payload["budgets"]["text_bytes"] = len(summary_text.encode("utf-8"))
    payload["budgets"]["json_bytes"] = _payload_size(payload)
    payload["budgets"]["json_bytes"] = _payload_size(payload)
    if payload["budgets"]["json_bytes"] > max_bytes:
        payload["camera"] = {"source": cam_state["source"]}
        payload["budgets"]["json_bytes"] = _payload_size(payload)
        payload["budgets"]["json_bytes"] = _payload_size(payload)

    return {
        "payload": payload,
        "summary_text": summary_text,
        "metrics": {
            "export_ms": payload["budgets"]["export_ms"],
            "json_bytes": payload["budgets"]["json_bytes"],
            "text_bytes": payload["budgets"]["text_bytes"],
        },
    }


def render_summary_text(payload: dict[str, Any]) -> str:
    """Deterministically render a text-only LLM summary strictly from payload JSON."""
    tb = payload.get("time_basis") or {}
    sc = payload.get("scene") or {}
    cam = payload.get("camera") or {}
    pz = sc.get("player_zone") or {}
    budgets = payload.get("budgets") or {}

    lines: list[str] = []
    lines.append(
        f"[Vector Translator {payload.get('schema_version')}] "
        f"场景={sc.get('scene_id')} | sim_t={tb.get('sim_t_s')}s (tick={tb.get('tick')}) | 单位=米(右手Y轴向上, yaw=0朝-Z北)"
    )

    # Player & zone
    player = next((a for a in payload.get("actors") or () if a.get("is_player_controlled")), None)
    if player is not None:
        z_desc = pz.get("short_name") or pz.get("kind") or "unknown"
        if pz.get("portal_id"):
            z_desc = f"{z_desc} / {pz.get('portal_label') or pz.get('portal_id')}"
        elif pz.get("walk_lane"):
            z_desc = f"{z_desc} (通道:{pz.get('walk_lane')})"
        lines.append(
            f"玩家: {player['id']} ({player['preset']}) 位置={player['position']} "
            f"区域={z_desc} HP={player['hp']}/{player['max_hp']} "
            f"步行中={player['action_state']['walk_active']} 施法中={player['action_state']['cast_busy']}"
        )
    else:
        mode_note = "观战模式" if sc.get("control_mode") == "spectator" else "未知"
        lines.append(f"玩家: 无手操角色 ({mode_note})")

    # Camera
    if cam.get("position") is not None:
        lines.append(
            f"镜头({cam.get('source')}, mode={cam.get('mode')}): 位置={cam.get('position')} "
            f"朝向={cam.get('forward')} ({cam.get('facing_cardinal')}) "
            f"FOV={cam.get('fov_deg')}° near={cam.get('near_m')}m far={cam.get('far_m')}m"
        )
    else:
        lines.append("镜头: 不可用 (无前端相机且无手操角色)")

    # Portals
    portals = payload.get("portals") or []
    if portals:
        p_parts = [
            f"{p['label']}[可通行={'是' if p['collision_passable'] else '否'}, 室内已载入={'是' if p['room_loaded'] else '否'}]"
            for p in portals
        ]
        lines.append("出入口: " + "; ".join(p_parts))

    # Nearby objects
    objs = payload.get("objects") or []
    lines.append(
        f"附近对象 (返回 {len(objs)}/{budgets.get('objects_total_in_radius', len(objs))}, "
        f"截断={budgets.get('objects_truncated', 0)}, 半径={budgets.get('radius_m')}m):"
    )
    for o in objs:
        ly = o.get("layers") or {}
        ex = ly.get("exists_in_world") or {}
        vis = ly.get("visibility") or {}
        col = ly.get("collision") or {}
        fr = ly.get("in_camera_frustum")
        fr_str = "是" if fr is True else ("否" if fr is False else "未知")
        vis_status = vis.get("status", "unknown")
        if vis_status == "occluded" and vis.get("occluder_id"):
            vis_str = f"被遮挡({vis['occluder_id']})"
        elif vis_status == "voxel_line_of_sight_clear":
            vis_str = "体素视线无遮挡(像素渲染未核验)"
        elif vis_status == "not_in_frustum":
            vis_str = "视锥外"
        elif vis_status == "no_active_voxels":
            vis_str = "原位无活跃体素"
        else:
            vis_str = "未知"
        pass_str = (
            "可通" if col.get("original_footprint_passable") is True
            else ("挡路" if col.get("original_footprint_passable") is False else "未知")
        )
        lines.append(
            f"- [{o['id']}] {o['label']} | 类型={o['semantic_type']} | 位置={o['position']} 尺寸={o['size']} "
            f"距离={o['distance_m']}m | 材质={','.join(o.get('materials') or ['unknown'])} | 状态={o['state']} | "
            f"存在(活跃={ex.get('active_voxels')}/{ex.get('total_voxels')}, 已破坏={ex.get('claimed_destroyed_voxels')}) | "
            f"视锥内={fr_str} | 可见性={vis_str} | "
            f"碰撞(原位实体块={col.get('solid_in_original_footprint')}, 原位挡路={'是' if col.get('blocks_original_footprint') else '否'}, 原位通路={pass_str})"
        )

    # Active effects
    effs = payload.get("active_effects") or []
    if effs:
        e_parts = [f"{e['skill_label']}({e['owner_id']} @ {e['position']}, 状态=引擎已触发)" for e in effs]
        lines.append("当前活跃特效: " + "; ".join(e_parts))

    # Recent events
    evs = payload.get("recent_events") or []
    lines.append(
        f"近期有序事件 (最近{tb.get('event_window_s')}s, 返回 {len(evs)}/{budgets.get('events_total_in_window', len(evs))}, "
        f"截断={budgets.get('events_truncated', 0)}):"
    )
    if not evs:
        lines.append("- 无")
    for ev in evs:
        et = ev.get("type")
        eid = ev.get("event_id")
        st = ev.get("sim_t")
        if et == "skill_cast":
            lines.append(
                f"- [{eid} t={st}s] 施放技能: {ev.get('actor_id')} -> {ev.get('skill_label')}({ev.get('skill')}) "
                f"状态={'引擎已触发' if ev.get('ok') else '被拒绝(' + str(ev.get('reason')) + ')'} 朝向={ev.get('direction')}"
            )
        elif et in ("object_destroyed", "object_damaged"):
            c = ev.get("cause") or {}
            c_str = f"来源={c.get('actor_id')}/{c.get('skill_label')}" if c.get("skill") else "来源=未知"
            lines.append(
                f"- [{eid} t={st}s] 对象受损: {ev.get('object_label')} [{ev.get('object_id')}] "
                f"受损体素={ev.get('affected_voxels')} 现状态={ev.get('state_after')} "
                f"原位剩余实体块={ev.get('solid_in_original_footprint_after')} "
                f"原位挡路={'是' if ev.get('blocks_original_footprint_after') else '否'} ({c_str})"
            )
        elif et == "collision_blocked":
            lines.append(
                f"- [{eid} t={st}s] 移动受阻: {ev.get('actor_id')} @ {ev.get('position')} "
                f"阻挡物={ev.get('blocking_object_labels')} ({ev.get('blocking_object_ids')})"
            )
        elif et == "zone_transition":
            tz = ev.get("to_zone") or {}
            lines.append(
                f"- [{eid} t={st}s] 区域切换: {ev.get('actor_id')} -> "
                f"{tz.get('short_name')}/{tz.get('portal_label') or tz.get('kind')} @ {ev.get('position')}"
            )
        elif et == "footprint_traversed":
            lines.append(
                f"- [{eid} t={st}s] 通过原位: {ev.get('actor_id')} 穿过 {ev.get('object_label')} [{ev.get('object_id')}] 原占位 @ {ev.get('position')}"
            )
        elif et == "projectile_event":
            lines.append(
                f"- [{eid} t={st}s] 投射物事件(引擎已触发): {ev.get('actor_id')} {ev.get('skill_label')} "
                f"{ev.get('kind')} @ {ev.get('point')} 目标类型={ev.get('target_kind')}"
            )
        else:
            lines.append(f"- [{eid} t={st}s] {et}")

    # Verified causal chains
    chains = payload.get("causal_chains") or []
    if chains:
        lines.append("已验证因果链:")
        for ch in chains:
            trav_note = "，且角色随后穿过原位" if ch.get("original_footprint_traversed") else ""
            block_note = "原位置不再挡路" if ch.get("blocks_original_footprint_after") is False else "原位置仍可能受阻"
            lines.append(
                f"- {ch['actor_id']} 施放 {ch['skill_label']} 命中并破坏 {ch['object_label']} [{ch['object_id']}]，"
                f"{block_note}{trav_note} (证据: {', '.join(ch['evidence_event_ids'])})"
            )
    else:
        lines.append("已验证因果链: 无")

    # Conflicts
    conflicts = payload.get("evidence_conflicts") or []
    if conflicts:
        lines.append(f"证据矛盾 ({len(conflicts)}):")
        for cf in conflicts:
            lines.append(f"- {json.dumps(cf, ensure_ascii=False)}")
    else:
        lines.append("证据矛盾: 无")

    return "\n".join(lines)
