"""LLM Sight Compiler: Zero-Multimodal Visual & Spatial Compiler for Vector World.

Compiles live 3D voxel geometry, camera projection, and physics state into compact,
deterministic pure-text/JSON structures so a text-only LLM can "see" composition,
occlusion, crosshair hits, spatial anomalies, skill impact profiles, and
before/after semantic visual diffs without screenshots or multimodal models.

Subsystems:
1. Screen-Space Projection & Coverage: NDC 9-zone placement, viewport % coverage,
   crosshair angular offset, and near-clip detection.
2. Exact Crosshair Voxel Raycast: hit object alias, distance, 3D point, material,
   and hit face normal.
3. 16x9 Software Voxel Z-Buffer Grid: true occluded semantic viewport (~180 bytes)
   projected directly from live active+solid voxels.
4. Spatial Anomaly Scanner: camera wall-clip, furniture AABB overlaps, floating
   unsupported solid voxels, and visual-collision desync.
5. Skill Trajectory & Crater Profile: cast -> projectile -> destruction offset &
   cleared opening dimensions.
6. Semantic Visual Diff: deterministic before/after comparison for automated LLM
   modification & verification loops.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from surface_catalog import BASE_NAMES
import ward_interiors

SIGHT_SCHEMA_VERSION = "vt-sight/v1"

_GRID_W = 16
_GRID_H = 9
_LEGEND_CHARS = "123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def _camera_basis(cam: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    pos = np.asarray(cam["position"], dtype=np.float64)
    fwd = np.asarray(cam["forward"], dtype=np.float64)
    fn = float(np.linalg.norm(fwd))
    fwd = fwd / fn if fn > 1e-8 else np.array([0.0, 0.0, -1.0], dtype=np.float64)
    world_up = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    right = np.cross(fwd, world_up)
    rn = float(np.linalg.norm(right))
    right = right / rn if rn >= 1e-6 else np.array([1.0, 0.0, 0.0], dtype=np.float64)
    up = np.cross(right, fwd)
    return pos, fwd, right, up


def _grid_zone_9(nx: float, ny: float) -> str:
    col = "L" if nx < -0.33 else ("R" if nx > 0.33 else "C")
    row = "T" if ny > 0.33 else ("B" if ny < -0.33 else "M")
    return "C" if (row == "M" and col == "C") else f"{row}{col}"


def compile_screen_layout(
    cam: dict[str, Any],
    objects: list[dict[str, Any]],
    alias_map: dict[str, str],
    *,
    bridge=None,
    actors: list[dict[str, Any]] | None = None,
    actor_alias_map: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Project nearby object AABBs into NDC screen space for composition & coverage."""
    if cam.get("position") is None or cam.get("forward") is None:
        return []
    pos, fwd, right, up = _camera_basis(cam)
    fov_y = math.radians(float(cam.get("fov_deg") or 60.0))
    aspect = float(cam.get("aspect") or (16.0 / 9.0))
    near = float(cam.get("near_m") or 0.1)
    far = float(cam.get("far_m") or 420.0)
    tan_y = math.tan(fov_y * 0.5)
    tan_x = tan_y * aspect

    out: list[dict[str, Any]] = []
    for o in objects:
        ly = o.get("layers") or {}
        if ly.get("in_camera_frustum") is not True:
            continue
        aabb = o.get("bounds_aabb")
        if not isinstance(aabb, dict):
            continue
        bmin, bmax = aabb["min"], aabb["max"]
        corners = np.array([
            [x, y, z]
            for x in (bmin[0], bmax[0])
            for y in (bmin[1], bmax[1])
            for z in (bmin[2], bmax[2])
        ], dtype=np.float64)
        rel = corners - pos[None, :]
        z_c = rel @ fwd
        if np.all(z_c <= near) or np.all(z_c >= far):
            continue
        # Clamp depth to near plane for corners behind camera to get conservative screen rect
        z_safe = np.maximum(z_c, near)
        x_ndc = (rel @ right) / (z_safe * tan_x)
        y_ndc = (rel @ up) / (z_safe * tan_y)

        x0 = max(-1.0, float(x_ndc.min()))
        x1 = min(1.0, float(x_ndc.max()))
        y0 = max(-1.0, float(y_ndc.min()))
        y1 = min(1.0, float(y_ndc.max()))
        if x1 <= x0 or y1 <= y0:
            continue

        w_pct = round((x1 - x0) * 50.0, 1)
        h_pct = round((y1 - y0) * 50.0, 1)
        cx_ndc = 0.5 * (x0 + x1)
        cy_ndc = 0.5 * (y0 + y1)

        center_rel = np.asarray(o["position"], dtype=np.float64) - pos
        cdist = float(np.linalg.norm(center_rel))
        off_deg = 0.0
        if cdist > 1e-6:
            cos_a = max(-1.0, min(1.0, float(np.dot(center_rel / cdist, fwd))))
            off_deg = round(math.degrees(math.acos(cos_a)), 1)

        min_depth = round(float(z_c[z_c > 0].min()) if np.any(z_c > 0) else 0.0, 2)
        oid = str(o["id"])
        entry: dict[str, Any] = {
            "a": alias_map.get(oid, oid),
            "zone": _grid_zone_9(cx_ndc, cy_ndc),
            "cov": [w_pct, h_pct],
            "off_deg": off_deg,
            "z_m": min_depth,
        }
        if min_depth < 0.35 and o.get("semantic_type") != "interior:decor":
            entry["near_clip"] = 1
        out.append(entry)

    # Also project visible non-player actors (e.g. opponents/NPCs) into screen space
    if actors and actor_alias_map is not None:
        roster_map = getattr(getattr(getattr(bridge, "game", None), "roster", None), "actors", {}) or {}
        for a in actors:
            if a.get("is_player_controlled") and cam.get("mode") in ("first_person", "player"):
                continue
            aid = str(a["id"])
            act_obj = roster_map.get(aid)
            _, h_body, rad_body = bridge._body_dims(act_obj) if (bridge is not None and act_obj is not None) else (1.6, 1.8, 0.45)
            ax, ay, az = a["position"]
            corners = np.array([
                [x, y, z]
                for x in (ax - rad_body, ax + rad_body)
                for y in (ay, ay + h_body)
                for z in (az - rad_body, az + rad_body)
            ], dtype=np.float64)
            rel = corners - pos[None, :]
            z_c = rel @ fwd
            if np.all(z_c <= near) or np.all(z_c >= far):
                continue
            z_safe = np.maximum(z_c, near)
            x_ndc = (rel @ right) / (z_safe * tan_x)
            y_ndc = (rel @ up) / (z_safe * tan_y)
            x0, x1 = max(-1.0, float(x_ndc.min())), min(1.0, float(x_ndc.max()))
            y0, y1 = max(-1.0, float(y_ndc.min())), min(1.0, float(y_ndc.max()))
            if x1 <= x0 or y1 <= y0:
                continue
            center_rel = np.array([ax, ay + h_body * 0.5, az], dtype=np.float64) - pos
            cdist = float(np.linalg.norm(center_rel))
            off_deg = round(math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(center_rel / cdist, fwd)))))), 1) if cdist > 1e-6 else 0.0
            min_depth = round(float(z_c[z_c > 0].min()) if np.any(z_c > 0) else 0.0, 2)
            out.append({
                "a": actor_alias_map.get(aid, aid),
                "zone": _grid_zone_9(0.5 * (x0 + x1), 0.5 * (y0 + y1)),
                "cov": [round((x1 - x0) * 50.0, 1), round((y1 - y0) * 50.0, 1)],
                "off_deg": off_deg,
                "z_m": min_depth,
                "actor": 1,
            })

    out.sort(key=lambda e: (e["off_deg"], e["z_m"]))
    return out


def compile_crosshair_ray(
    bridge,
    cam: dict[str, Any],
    alias_map: dict[str, str],
    *,
    max_dist_m: float = 48.0,
) -> dict[str, Any]:
    """Exact vectorized raycast along camera forward axis through live solid voxels."""
    if cam.get("position") is None or cam.get("forward") is None:
        return {"hit": 0, "o": "unavailable"}

    raster = getattr(bridge.game, "rasterizer", None)
    solid_arr = getattr(bridge, "_vector_solid", None)
    half_sizes = getattr(bridge, "_vector_half_sizes", None)
    mats = getattr(bridge, "_vector_material", None)
    reg = getattr(bridge.game, "building_registry", None)
    streamer = getattr(bridge, "_ward_streamer", None)
    floor_end = int(getattr(streamer, "scramble_floor_count", 0) or 0)

    if raster is None or solid_arr is None or half_sizes is None:
        return {"hit": 0, "o": "unavailable"}

    pos, fwd, _, _ = _camera_basis(cam)
    n = min(len(raster.positions), len(solid_arr), len(half_sizes))
    live = np.asarray(raster.active[:n], dtype=np.bool_) & np.asarray(solid_arr[:n], dtype=np.bool_)
    idxs = np.flatnonzero(live)
    if not len(idxs):
        return {"hit": 0, "o": "sky"}

    vps = (raster.positions[idxs] + raster.offsets[idxs]).astype(np.float64)
    rel = vps - pos[None, :]
    proj = rel @ fwd
    in_range = (proj > 0.12) & (proj < max_dist_m)
    idxs = idxs[in_range]
    if not len(idxs):
        return {"hit": 0, "o": "sky"}

    vps = vps[in_range]
    hs = half_sizes[idxs].astype(np.float64)[:, None]
    bmins = vps - hs
    bmaxs = vps + hs

    tmin = np.full(len(idxs), 0.12, dtype=np.float64)
    tmax = np.full(len(idxs), max_dist_m, dtype=np.float64)
    hit_axis = np.zeros(len(idxs), dtype=np.int8)
    hit_sign = np.zeros(len(idxs), dtype=np.int8)
    alive = np.ones(len(idxs), dtype=np.bool_)

    for axis in range(3):
        d_ax = float(fwd[axis])
        o_ax = float(pos[axis])
        if abs(d_ax) < 1e-9:
            alive &= (o_ax >= bmins[:, axis]) & (o_ax <= bmaxs[:, axis])
        else:
            inv_d = 1.0 / d_ax
            t0 = (bmins[:, axis] - o_ax) * inv_d
            t1 = (bmaxs[:, axis] - o_ax) * inv_d
            lo = np.minimum(t0, t1)
            hi = np.maximum(t0, t1)
            pushed = lo > tmin
            tmin = np.where(pushed, lo, tmin)
            hit_axis = np.where(pushed, axis, hit_axis)
            hit_sign = np.where(pushed, -1 if d_ax > 0 else 1, hit_sign)
            tmax = np.minimum(tmax, hi)
            alive &= tmax >= tmin

    valid = alive & (tmin > 0.12) & (tmin < max_dist_m)
    if not valid.any():
        return {"hit": 0, "o": "sky"}

    best_k = int(np.argmin(np.where(valid, tmin, 1e9)))
    slot = int(idxs[best_k])
    t_hit = float(tmin[best_k])
    hit_pt = pos + fwd * t_hit

    if slot < floor_end:
        obj_ref = "floor"
    else:
        owner = reg.owner_of_slot(slot) if reg is not None else None
        if owner is not None:
            obj_ref = alias_map.get(owner.bldg_id, owner.bldg_id)
        else:
            obj_ref = "unknown_solid_voxel"

    mat_name = "unknown"
    if mats is not None and slot < len(mats):
        mid = int(mats[slot]) & 0x7F
        if 0 <= mid < len(BASE_NAMES) and BASE_NAMES[mid] != "reserved_slot_127":
            mat_name = BASE_NAMES[mid]

    ax_names = ("X", "Y", "Z")
    nrm = f"{'+' if hit_sign[best_k] > 0 else '-'}{ax_names[int(hit_axis[best_k])]}"
    return {
        "hit": 1,
        "o": obj_ref,
        "d": round(t_hit, 2),
        "p": [round(float(v), 2) for v in hit_pt],
        "mat": mat_name,
        "nrm": nrm,
    }


def compile_viewport_grid(
    bridge,
    cam: dict[str, Any],
    alias_map: dict[str, str],
    *,
    actors: list[dict[str, Any]] | None = None,
    actor_alias_map: dict[str, str] | None = None,
    width: int = _GRID_W,
    height: int = _GRID_H,
    max_dist_m: float = 36.0,
) -> dict[str, Any]:
    """Software-rasterize live active+solid voxels into an occluded 16x9 semantic Z-buffer."""
    if cam.get("position") is None or cam.get("forward") is None:
        return {"w": width, "h": height, "rows": [], "legend": {}}

    raster = getattr(bridge.game, "rasterizer", None)
    solid_arr = getattr(bridge, "_vector_solid", None)
    half_sizes = getattr(bridge, "_vector_half_sizes", None)
    reg = getattr(bridge.game, "building_registry", None)
    streamer = getattr(bridge, "_ward_streamer", None)
    floor_end = int(getattr(streamer, "scramble_floor_count", 0) or 0)

    if raster is None or solid_arr is None or half_sizes is None:
        return {"w": width, "h": height, "rows": [], "legend": {}}

    pos, fwd, right, up = _camera_basis(cam)
    fov_y = math.radians(float(cam.get("fov_deg") or 60.0))
    aspect = float(cam.get("aspect") or (16.0 / 9.0))
    near = float(cam.get("near_m") or 0.1)
    tan_y = math.tan(fov_y * 0.5)
    tan_x = tan_y * aspect

    n = min(len(raster.positions), len(solid_arr), len(half_sizes))
    live = np.asarray(raster.active[:n], dtype=np.bool_) & np.asarray(solid_arr[:n], dtype=np.bool_)
    idxs = np.flatnonzero(live)

    zbuf = np.full((height, width), max_dist_m + 1.0, dtype=np.float32)
    slotbuf = np.full((height, width), -1, dtype=np.int32)

    if len(idxs):
        vps = (raster.positions[idxs] + raster.offsets[idxs]).astype(np.float64)
        hs = half_sizes[idxs].astype(np.float64)
        rel = vps - pos[None, :]
        z_c = rel @ fwd
        in_z = (z_c > near) & (z_c < max_dist_m)
        if in_z.any():
            idxs = idxs[in_z]
            rel = rel[in_z]
            z_c = z_c[in_z]
            hs = hs[in_z]
            x_c = rel @ right
            y_c = rel @ up
            x_lim = z_c * tan_x + hs * 1.42
            y_lim = z_c * tan_y + hs * 1.42
            in_fr = (np.abs(x_c) <= x_lim) & (np.abs(y_c) <= y_lim)
            if in_fr.any():
                idxs = idxs[in_fr]
                z_c = z_c[in_fr]
                x_c = x_c[in_fr]
                y_c = y_c[in_fr]
                hs = hs[in_fr]

                # Screen-space cell bounds [c0..c1], [r0..r1] (row 0 = top)
                inv_zx = 1.0 / (z_c * tan_x)
                inv_zy = 1.0 / (z_c * tan_y)
                nx = x_c * inv_zx
                ny = y_c * inv_zy
                hnx = hs * inv_zx * 1.15
                hny = hs * inv_zy * 1.15

                c0 = np.clip(np.floor((nx - hnx + 1.0) * 0.5 * width).astype(np.int32), 0, width - 1)
                c1 = np.clip(np.floor((nx + hnx + 1.0) * 0.5 * width).astype(np.int32), 0, width - 1)
                r0 = np.clip(np.floor((1.0 - (ny + hny)) * 0.5 * height).astype(np.int32), 0, height - 1)
                r1 = np.clip(np.floor((1.0 - (ny - hny)) * 0.5 * height).astype(np.int32), 0, height - 1)

                # Near-to-far rasterization so close voxels win immediately
                order = np.argsort(z_c)
                for k in order:
                    zk = float(z_c[k])
                    rk0, rk1 = int(r0[k]), int(r1[k])
                    ck0, ck1 = int(c0[k]), int(c1[k])
                    sk = int(idxs[k])
                    sub_z = zbuf[rk0:rk1 + 1, ck0:ck1 + 1]
                    closer = zk < sub_z
                    if closer.any():
                        sub_z[closer] = zk
                        slotbuf[rk0:rk1 + 1, ck0:ck1 + 1][closer] = sk

    # Rasterize visible non-player actors into the same Z-buffer (negative slot codes -2, -3, ...)
    actor_slot_refs: dict[int, str] = {}
    if actors and actor_alias_map is not None:
        roster_map = getattr(getattr(getattr(bridge, "game", None), "roster", None), "actors", {}) or {}
        next_neg = -2
        for a in actors:
            if a.get("is_player_controlled") and cam.get("mode") in ("first_person", "player"):
                continue
            aid = str(a["id"])
            act_obj = roster_map.get(aid)
            _, h_body, rad_body = bridge._body_dims(act_obj) if (bridge is not None and act_obj is not None) else (1.6, 1.8, 0.45)
            ax, ay, az = a["position"]
            center = np.array([ax, ay + h_body * 0.5, az], dtype=np.float64)
            rel_a = center - pos
            z_a = float(np.dot(rel_a, fwd))
            if not (near < z_a < max_dist_m):
                continue
            x_a = float(np.dot(rel_a, right))
            y_a = float(np.dot(rel_a, up))
            nx_a = x_a / (z_a * tan_x)
            ny_a = y_a / (z_a * tan_y)
            hnx_a = rad_body / (z_a * tan_x)
            hny_a = (h_body * 0.5) / (z_a * tan_y)
            if nx_a + hnx_a < -1.0 or nx_a - hnx_a > 1.0 or ny_a + hny_a < -1.0 or ny_a - hny_a > 1.0:
                continue
            ac0 = max(0, min(width - 1, int(math.floor((nx_a - hnx_a + 1.0) * 0.5 * width))))
            ac1 = max(0, min(width - 1, int(math.floor((nx_a + hnx_a + 1.0) * 0.5 * width))))
            ar0 = max(0, min(height - 1, int(math.floor((1.0 - (ny_a + hny_a)) * 0.5 * height))))
            ar1 = max(0, min(height - 1, int(math.floor((1.0 - (ny_a - hny_a)) * 0.5 * height))))
            sub_z = zbuf[ar0:ar1 + 1, ac0:ac1 + 1]
            closer = z_a < sub_z
            if closer.any():
                sub_z[closer] = z_a
                slotbuf[ar0:ar1 + 1, ac0:ac1 + 1][closer] = next_neg
                actor_slot_refs[next_neg] = actor_alias_map.get(aid, aid)
                next_neg -= 1

    # Map winning slots to deterministic single-char symbols
    sym_for_ref: dict[str, str] = {}
    legend: dict[str, str] = {}
    next_sym_idx = 0

    def _get_symbol(ref: str) -> str:
        nonlocal next_sym_idx
        if ref == "sky":
            return "^"
        if ref == "floor":
            return "."
        if ref == "unknown_solid_voxel":
            legend["?"] = "unknown"
            return "?"
        s = sym_for_ref.get(ref)
        if s is None:
            # Prefer matching digit for o1..o9 so '1' -> o1 intuitively!
            if ref.startswith("o") and ref[1:].isdigit() and 1 <= int(ref[1:]) <= 9:
                cand = ref[1:]
                if cand not in legend:
                    s = cand
            if s is None:
                while next_sym_idx < len(_LEGEND_CHARS) and _LEGEND_CHARS[next_sym_idx] in legend:
                    next_sym_idx += 1
                s = _LEGEND_CHARS[next_sym_idx] if next_sym_idx < len(_LEGEND_CHARS) else "#"
                next_sym_idx += 1
            sym_for_ref[ref] = s
            legend[s] = ref
        return s

    rows: list[str] = []
    for r in range(height):
        chars: list[str] = []
        for c in range(width):
            slot = int(slotbuf[r, c])
            if slot <= -2 and slot in actor_slot_refs:
                aref = actor_slot_refs[slot]
                if "@" not in legend and len(actor_slot_refs) == 1:
                    legend["@"] = aref
                    chars.append("@")
                else:
                    chars.append(_get_symbol(aref))
            elif slot < 0:
                chars.append(_get_symbol("sky"))
            elif slot < floor_end:
                chars.append(_get_symbol("floor"))
            else:
                owner = reg.owner_of_slot(slot) if reg is not None else None
                if owner is not None:
                    ref = alias_map.get(owner.bldg_id, owner.bldg_id)
                else:
                    ref = "unknown_solid_voxel"
                chars.append(_get_symbol(ref))
        rows.append("".join(chars))

    return {
        "w": width,
        "h": height,
        "rows": rows,
        "legend": legend,
    }


def scan_spatial_anomalies(
    bridge,
    cam: dict[str, Any],
    objects: list[dict[str, Any]],
    alias_map: dict[str, str],
    *,
    actors: list[dict[str, Any]] | None = None,
    actor_alias_map: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Detect geometric/physical anomalies that humans spot visually (clipping, overlap, floating)."""
    anomalies: list[dict[str, Any]] = []
    raster = getattr(bridge.game, "rasterizer", None)
    solid_arr = getattr(bridge, "_vector_solid", None)
    half_sizes = getattr(bridge, "_vector_half_sizes", None)
    reg = getattr(bridge.game, "building_registry", None)

    # 1. Camera near-clip / inside solid voxel check
    if (
        cam.get("position") is not None
        and raster is not None
        and solid_arr is not None
        and half_sizes is not None
    ):
        cpos = np.asarray(cam["position"], dtype=np.float64)
        n = min(len(raster.positions), len(solid_arr), len(half_sizes))
        live = np.asarray(raster.active[:n], dtype=np.bool_) & np.asarray(solid_arr[:n], dtype=np.bool_)
        idxs = np.flatnonzero(live)
        if len(idxs):
            vps = (raster.positions[idxs] + raster.offsets[idxs]).astype(np.float64)
            hs = half_sizes[idxs].astype(np.float64)
            dx = np.maximum(0.0, np.abs(vps[:, 0] - cpos[0]) - hs)
            dy = np.maximum(0.0, np.abs(vps[:, 1] - cpos[1]) - hs)
            dz = np.maximum(0.0, np.abs(vps[:, 2] - cpos[2]) - hs)
            dist = np.sqrt(dx * dx + dy * dy + dz * dz)
            min_i = int(np.argmin(dist))
            if float(dist[min_i]) < 0.18:
                slot = int(idxs[min_i])
                owner = reg.owner_of_slot(slot) if reg is not None else None
                oid = owner.bldg_id if owner is not None else "unknown_solid_voxel"
                anomalies.append({
                    "kind": "camera_wall_clip",
                    "o": alias_map.get(oid, oid),
                    "gap_m": round(float(dist[min_i]), 3),
                })

    # 2. Furniture/obstacle 3D AABB overlap check (excluding parent building shell & decor)
    furn = [
        o for o in objects
        if str(o.get("semantic_type") or "").startswith("furniture:")
        and o.get("state") == "intact"
        and isinstance(o.get("bounds_aabb"), dict)
    ]
    for i in range(len(furn)):
        a_min, a_max = furn[i]["bounds_aabb"]["min"], furn[i]["bounds_aabb"]["max"]
        for j in range(i + 1, len(furn)):
            b_min, b_max = furn[j]["bounds_aabb"]["min"], furn[j]["bounds_aabb"]["max"]
            ox = min(a_max[0], b_max[0]) - max(a_min[0], b_min[0])
            oy = min(a_max[1], b_max[1]) - max(a_min[1], b_min[1])
            oz = min(a_max[2], b_max[2]) - max(a_min[2], b_min[2])
            if ox > 0.05 and oy > 0.05 and oz > 0.05 and (ox * oy * oz) > 0.05:
                anomalies.append({
                    "kind": "furniture_aabb_overlap",
                    "pair": [
                        alias_map.get(furn[i]["id"], furn[i]["id"]),
                        alias_map.get(furn[j]["id"], furn[j]["id"]),
                    ],
                    "vol_m3": round(ox * oy * oz, 3),
                })

    # 3. Floating solid voxel check for nearby small destructible furniture
    if raster is not None and solid_arr is not None and half_sizes is not None and reg is not None:
        for o in objects:
            if not str(o.get("semantic_type") or "").startswith("furniture:"):
                continue
            rec = reg.get(o["id"])
            if rec is None or rec.slot_stop <= rec.slot_start:
                continue
            s, e = rec.slot_start, rec.slot_stop
            live = np.asarray(raster.active[s:e], dtype=np.bool_) & np.asarray(solid_arr[s:e], dtype=np.bool_)
            if not live.any():
                continue
            pts = (raster.positions[s:e][live] + raster.offsets[s:e][live]).astype(np.float64)
            hs = half_sizes[s:e][live].astype(np.float64)
            # Any voxel elevated > 0.65m above floor with no voxel directly below it in the same object
            high_mask = (pts[:, 1] - hs) > 0.65
            if not high_mask.any():
                continue
            floating_pts = []
            for idx_h in np.flatnonzero(high_mask):
                p = pts[idx_h]
                h_s = hs[idx_h]
                below = (
                    (np.abs(pts[:, 0] - p[0]) <= h_s * 2.4)
                    & (np.abs(pts[:, 2] - p[2]) <= h_s * 2.4)
                    & (pts[:, 1] < p[1] - 0.05)
                    & (pts[:, 1] >= p[1] - h_s * 3.0)
                )
                if not below.any():
                    floating_pts.append(p)
            if floating_pts:
                anomalies.append({
                    "kind": "floating_solid_voxels",
                    "o": alias_map.get(o["id"], o["id"]),
                    "count": len(floating_pts),
                    "sample_p": [round(float(v), 2) for v in floating_pts[0]],
                })

    # 4. Actor movement anomalies: stuck on walk intent, teleport spike, below floor
    for a in (actors or ()):
        aid = str(a["id"])
        aref = (actor_alias_map or {}).get(aid, aid)
        mot = a.get("motion") or {}
        if float(mot.get("stuck_walk_s", 0.0) or 0.0) >= 0.35:
            anomalies.append({
                "kind": "actor_stuck_on_walk",
                "o": aref,
                "dur_s": mot["stuck_walk_s"],
                "net_m": mot.get("net_m_3s", 0.0),
            })
        if float(mot.get("max_step_m", 0.0) or 0.0) > 3.5 and float(mot.get("max_step_speed_mps", 0.0) or 0.0) > 45.0:
            anomalies.append({
                "kind": "actor_teleport_spike",
                "o": aref,
                "step_m": mot["max_step_m"],
                "spd_mps": mot["max_step_speed_mps"],
            })
        pos_a = a.get("position") or [0.0, 0.0, 0.0]
        if float(pos_a[1]) < -0.35:
            anomalies.append({
                "kind": "actor_below_floor",
                "o": aref,
                "y": round(float(pos_a[1]), 2),
            })

    return anomalies


def compile_skill_profile(
    raw: dict[str, Any],
    alias_map: dict[str, str],
) -> list[dict[str, Any]]:
    """Summarize recent skill casts, impact offsets, and newly opened crater/passage geometry."""
    evs = raw.get("recent_events") or []
    objs_by_id = {o["id"]: o for o in (raw.get("objects") or ())}
    casts = [e for e in evs if e.get("type") == "skill_cast" and e.get("ok")]
    if not casts:
        return []

    projs = [e for e in evs if e.get("type") == "projectile_event"]
    dests = [e for e in evs if e.get("type") in ("object_destroyed", "object_damaged")]

    profiles: list[dict[str, Any]] = []
    for c in casts[-3:]:
        cid = c["event_id"]
        c_t = float(c["sim_t"])
        c_actor = c.get("actor_id")
        c_skill = c.get("skill")

        rel_dests = [
            d for d in dests
            if (d.get("cause") or {}).get("cast_event_id") == cid
        ]
        rel_projs = [
            p for p in projs
            if p.get("actor_id") == c_actor
            and p.get("skill") == c_skill
            and -0.05 <= (float(p["sim_t"]) - c_t) <= 5.0
        ]

        entry: dict[str, Any] = {
            "cast_ev": cid.replace("ev-", "e"),
            "sk": c_skill,
            "origin": [round(float(v), 2) for v in c["origin"]] if c.get("origin") else None,
            "dir": [round(float(v), 3) for v in c["direction"]] if c.get("direction") else None,
            "hit_objs": [],
        }

        impact_pt = None
        for p in rel_projs:
            if p.get("point") is not None:
                impact_pt = [round(float(v), 2) for v in p["point"]]
        if impact_pt is not None:
            entry["impact_p"] = impact_pt

        seen_o: set[str] = set()
        for d in rel_dests:
            oid = str(d.get("object_id") or "")
            if oid in seen_o:
                continue
            seen_o.add(oid)
            obj = objs_by_id.get(oid)
            h_rec: dict[str, Any] = {
                "o": alias_map.get(oid, oid),
                "vox": int(d.get("affected_voxels", 0)),
                "blk_after": 1 if d.get("blocks_original_footprint_after") else 0,
            }
            if obj is not None:
                col = (obj.get("layers") or {}).get("collision") or {}
                h_rec["blk_after"] = 1 if col.get("blocks_original_footprint") else 0
                if h_rec["blk_after"] == 0 and obj.get("size"):
                    # Cleared obstacle footprint opening (width x height)
                    sz = obj["size"]
                    h_rec["opening_wh_m"] = [round(float(max(sz[0], sz[2])), 2), round(float(sz[1]), 2)]
            if impact_pt is not None and d.get("impact_center"):
                ic = d["impact_center"]
                h_rec["offset_m"] = round(math.dist(impact_pt, ic), 2)
            entry["hit_objs"].append(h_rec)

        profiles.append(entry)
    return profiles




def _project_point_in_frustum(
    pt: tuple[float, float, float] | list[float],
    pos: np.ndarray,
    fwd: np.ndarray,
    right: np.ndarray,
    up: np.ndarray,
    near: float,
    far: float,
    tan_x: float,
    tan_y: float,
) -> bool:
    rel = np.asarray(pt, dtype=np.float64) - pos
    z_c = float(np.dot(rel, fwd))
    if z_c <= near or z_c >= far:
        return False
    x_ndc = float(np.dot(rel, right)) / (z_c * tan_x)
    y_ndc = float(np.dot(rel, up)) / (z_c * tan_y)
    return (-1.0 <= x_ndc <= 1.0) and (-1.0 <= y_ndc <= 1.0)


def compile_domains_sight(
    bridge,
    raw: dict[str, Any],
    cam: dict[str, Any],
    actor_alias_map: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Compile authoritative backend domain & sword state cross-checked with frontend diagnostics.

    Strict honesty invariants:
    - Swords report three separate counts: logical_count, in_frustum_count (NOT visibility),
      and rendered_instance counts (None when frontend diagnostics are absent).
    - Configured sure_hit (e.g. jacobs_ladder) != triggered_this_frame.
    - `closed_domain_unrendered` fires ONLY when: same domain instance, frontend tick/time synced,
      domain_type == "closed_barrier", age_s >= 0.15 (past opening frame), AND frontend explicitly
      confirms shell.present is False.
    - Sukuna open_barrier having no closed shell is NEVER an error.
    """
    game = getattr(bridge, "game", None)
    dm = getattr(game, "domain_manager", None) if game is not None else None
    if dm is None:
        return [], [], []

    amap = actor_alias_map or {}
    elapsed = float(getattr(game, "elapsed", 0.0) or 0.0)
    sim_t = float(getattr(dm, "_sim_time", elapsed) or elapsed)
    be_tick = int((raw.get("time_basis") or {}).get("tick") or getattr(bridge, "tick", 0) or 0)

    has_cam = cam.get("position") is not None and cam.get("forward") is not None
    if has_cam:
        cpos, cfwd, cright, cup = _camera_basis(cam)
        fov_y = math.radians(float(cam.get("fov_deg") or 60.0))
        aspect = float(cam.get("aspect") or (16.0 / 9.0))
        near = float(cam.get("near_m") or 0.1)
        far = float(cam.get("far_m") or 420.0)
        tan_y = math.tan(fov_y * 0.5)
        tan_x = tan_y * aspect
    else:
        cpos = cfwd = cright = cup = None
        near = 0.1
        far = 420.0
        tan_x = tan_y = 1.0

    # Extract frontend domain diagnostics if provided
    rd = raw.get("render_diag") if isinstance(raw.get("render_diag"), dict) else None
    fs = rd.get("fx_sight") if isinstance(rd, dict) and isinstance(rd.get("fx_sight"), dict) else None
    fe_dom_diag = fs.get("domain_diag") if isinstance(fs, dict) and isinstance(fs.get("domain_diag"), dict) else None
    fe_l2 = fs.get("layer2_pixel_probe") if isinstance(fs, dict) and isinstance(fs.get("layer2_pixel_probe"), dict) else None
    fe_ab_enabled = bool(fe_l2.get("ab_enabled")) if isinstance(fe_l2, dict) else False
    fe_l1_by_id = {
        str(it.get("id")): it
        for it in ((fs.get("layer1_three_fx") or []) if isinstance(fs, dict) else [])
        if isinstance(it, dict)
    }

    fe_synced = False
    fe_desync_reason: str | None = None
    fe_manif_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    fe_manif_by_id_type: dict[tuple[str, str], dict[str, Any]] = {}
    if isinstance(fe_dom_diag, dict):
        fe_tick = fe_dom_diag.get("state_tick")
        fe_sim_t = fe_dom_diag.get("sim_t")
        tick_ok = (fe_tick is None) or (abs(int(fe_tick) - be_tick) <= 2)
        time_ok = (fe_sim_t is None) or (abs(float(fe_sim_t) - elapsed) <= 0.35)
        fe_synced = bool(tick_ok and time_ok)
        if not fe_synced:
            fe_desync_reason = f"fe_tick={fe_tick},be_tick={be_tick},fe_t={fe_sim_t},be_t={round(elapsed, 3)}"
        for m in fe_dom_diag.get("manifestations") or ():
            if not isinstance(m, dict):
                continue
            inst_k = str(m.get("domain_instance_id") or "")
            dom_k = str(m.get("domain_id") or "")
            mtype = str(m.get("manifestation_type") or "")
            if inst_k and mtype:
                fe_manif_by_key[(inst_k, mtype)] = m
            if dom_k and mtype and (dom_k, mtype) not in fe_manif_by_id_type:
                fe_manif_by_id_type[(dom_k, mtype)] = m

    clash_obj = getattr(dm, "clash", None)
    percent_a = 50
    if clash_obj is not None:
        percent_a = int(max(0, min(100, round((float(clash_obj.balance) + 1.0) * 50.0))))

    domains_out: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []
    active_map = getattr(dm, "active", {}) or {}

    for instance in active_map.values():
        spec = instance.spec
        did = str(spec.domain_id)
        owner = str(instance.owner_id)
        opened_at = float(getattr(instance, "opened_at", 0.0) or 0.0)
        inst_id = f"{owner}:{did}:{round(opened_at, 4)}"
        age_s = round(max(0.0, elapsed - opened_at), 3)
        center = [round(float(v), 3) for v in instance.center]
        radius_m = round(float(spec.radius), 2)
        dtype = str(spec.domain_type)
        requires_shell = dtype == "closed_barrier"

        # Camera relation
        if has_cam and cpos is not None:
            cam_dist = float(math.dist(cpos.tolist(), center))
            cam_rel = "inside" if cam_dist < radius_m else "outside"
            cam_dist_r: float | None = round(cam_dist, 2)
        else:
            cam_rel = "unknown"
            cam_dist_r = None

        # Clash pair & progress
        side = ""
        opp_owner = None
        opp_domain_id = None
        if clash_obj is not None:
            if clash_obj.domain_a_owner == owner:
                side = "A"
                opp_owner = clash_obj.domain_b_owner
            elif clash_obj.domain_b_owner == owner:
                side = "B"
                opp_owner = clash_obj.domain_a_owner
        if opp_owner and opp_owner in active_map:
            opp_domain_id = str(active_map[opp_owner].spec.domain_id)
        clash_pct = (percent_a if side != "B" else 100 - percent_a) if side else 100

        # Sure-hit configured vs actual triggered state (configured != triggered!)
        last_contacts = getattr(instance, "last_contact_at", None) or {}
        active_contacts = [
            str(aid) for aid, at in last_contacts.items()
            if (sim_t - float(at)) < 0.16
        ]
        suppressed = bool(getattr(instance, "clashing", False))
        triggered_now = bool(active_contacts) and not suppressed
        if triggered_now:
            sh_state = "triggered"
        elif suppressed:
            sh_state = "suppressed_by_clash"
        else:
            sh_state = "idle_no_target_contact"

        # Frontend manifestations lookup for this domain instance
        def _find_m(mtype: str) -> dict[str, Any] | None:
            return fe_manif_by_key.get((inst_id, mtype)) or fe_manif_by_id_type.get((did, mtype))

        fe_shell = _find_m("shell")
        fe_seam = _find_m("clash_seam")
        fe_swords = _find_m("sword_field")
        fe_ladder = _find_m("jacobs_ladder")

        # Swords telemetry (logical / in_frustum / rendered_instances)
        copies = getattr(instance, "_copies", None)
        swords_info: dict[str, Any] | None = None
        if did == "authentic_mutual_love" or isinstance(copies, dict):
            copies_dict = copies if isinstance(copies, dict) else {}
            logical_cnt = len(copies_dict)
            if has_cam and cpos is not None:
                in_fr_cnt = 0
                for _idx, (pt, _mv) in copies_dict.items():
                    if _project_point_in_frustum(
                        (float(pt[0]), float(pt[1]) + 0.7, float(pt[2])),
                        cpos, cfwd, cright, cup, near, far, tan_x, tan_y,
                    ):
                        in_fr_cnt += 1
            else:
                in_fr_cnt = None
            swords_info = {
                "logical_count": logical_cnt,
                "in_frustum_count": in_fr_cnt,
                "in_frustum_is_not_visibility": True,
                "rendered_gameplay_instances": (
                    int(fe_swords.get("gameplay_drawn", fe_swords.get("drawn_instances", 0)))
                    if isinstance(fe_swords, dict) else None
                ),
                "rendered_decor_instances": (
                    int(fe_swords.get("decor_drawn", 0))
                    if isinstance(fe_swords, dict) else None
                ),
                "requested_instances": (
                    int(fe_swords.get("requested_instances", 0))
                    if isinstance(fe_swords, dict) else None
                ),
                "dropped_instances": (
                    int(fe_swords.get("dropped_instances", 0))
                    if isinstance(fe_swords, dict) else None
                ),
                "held": getattr(instance, "_held", None),
            }

        # Strict visual status & anomaly classification
        visual_status = "unsampled_no_frontend"
        if fe_dom_diag is None:
            visual_status = "unsampled_no_frontend"
        elif not fe_synced:
            visual_status = "frontend_backend_desync"
            anomalies.append({
                "kind": "domain_frontend_backend_desync",
                "o": did,
                "domain_instance_id": inst_id,
                "detail": fe_desync_reason,
            })
        elif not requires_shell:
            # Open barrier (e.g. Sukuna malevolent_shrine): no closed shell is expected, never an error.
            visual_status = "open_barrier_no_shell_expected"
        elif age_s < 0.15:
            visual_status = "opening_not_ready"
        else:
            # Closed barrier past opening frames, same synced tick/time
            shell_present = bool(fe_shell.get("present")) if isinstance(fe_shell, dict) else False
            if not shell_present:
                visual_status = "closed_domain_unrendered"
                anomalies.append({
                    "kind": "closed_domain_unrendered",
                    "o": did,
                    "domain_instance_id": inst_id,
                    "age_s": age_s,
                    "frontend_synced": True,
                    "shell_present": False,
                })
            else:
                # Shell exists in frontend: check A/B pixel delta if available
                shell_l1 = fe_l1_by_id.get(f"domain_shell:{did}") or fe_l1_by_id.get("domain_clash")
                ab = shell_l1.get("ab") if isinstance(shell_l1, dict) else None
                if isinstance(ab, dict):
                    if ab.get("confirmed"):
                        visual_status = "pixel_delta_confirmed"
                    else:
                        visual_status = "occluded_or_no_pixel_delta"
                elif not fe_ab_enabled:
                    visual_status = "rendered_unsampled_pixels"
                else:
                    visual_status = "rendered_unverified_pixels"

        # Check Jacob's Ladder false-positive when suppressed by clash
        if isinstance(fe_ladder, dict) and fe_ladder.get("present") and not triggered_now:
            stage = str(fe_ladder.get("ladder_stage") or "unknown")
            if stage != "dissipate":
                anomalies.append({
                    "kind": "sure_hit_visual_false_positive",
                    "o": did,
                    "domain_instance_id": inst_id,
                    "sure_hit_state": sh_state,
                    "ladder_stage": stage,
                })

        # Check instance drops across any manifestation
        for mtype, mobj in (("shell", fe_shell), ("clash_seam", fe_seam), ("sword_field", fe_swords), ("jacobs_ladder", fe_ladder)):
            if isinstance(mobj, dict) and int(mobj.get("dropped_instances") or 0) > 0:
                anomalies.append({
                    "kind": "fx_instance_budget_dropped",
                    "o": f"{did}:{mtype}",
                    "domain_instance_id": inst_id,
                    "requested": int(mobj.get("requested_instances") or 0),
                    "drawn": int(mobj.get("drawn_instances") or 0),
                    "dropped": int(mobj.get("dropped_instances") or 0),
                    "capacity": int(mobj.get("capacity") or 0),
                })

        entry: dict[str, Any] = {
            "instance_id": inst_id,
            "domain_id": did,
            "display_name": str(spec.display_name),
            "caster_id": owner,
            "caster": amap.get(owner, owner),
            "domain_type": dtype,
            "requires_closed_shell": requires_shell,
            "center": center,
            "radius_m": radius_m,
            "age_s": age_s,
            "remaining_s": round(float(instance.remaining), 3),
            "barrier_hp": round(float(instance.barrier_hp), 2),
            "max_barrier_hp": round(float(instance.max_barrier_hp), 2),
            "maintain_hp": round(float(instance.maintain_hp), 2),
            "max_maintain_hp": round(float(instance.max_maintain_hp), 2),
            "camera_relation": cam_rel,
            "cam_dist_m": cam_dist_r,
            "clash": {
                "clashing": bool(getattr(instance, "clashing", False)),
                "side": side,
                "clash_percent": clash_pct,
                "opponent_owner": opp_owner,
                "opponent_domain_id": opp_domain_id,
            },
            "sure_hit": {
                "configured_effect": str(spec.sure_hit_effect),
                "configured_phenomenon": str(spec.sure_hit_phenomenon),
                "suppressed_by_clash": suppressed,
                "triggered_this_frame": triggered_now,
                "active_contacts": active_contacts,
                "state": sh_state,
            },
            "visual_status": visual_status,
            "frontend_synced": fe_synced if fe_dom_diag is not None else None,
        }
        if swords_info is not None:
            entry["swords"] = swords_info
        if fe_dom_diag is not None:
            entry["fe_manifestations"] = {
                "shell": fe_shell,
                "clash_seam": fe_seam,
                "sword_field": fe_swords,
                "jacobs_ladder": fe_ladder,
            }
        domains_out.append(entry)

    # Recent domain lifecycle events (collapse / forced_break / natural_expiry)
    dom_events: list[dict[str, Any]] = []
    raw_evs = getattr(dm, "events", None) or []
    for ev in list(raw_evs)[-6:]:
        if isinstance(ev, dict):
            dom_events.append({
                "kind": ev.get("kind"),
                "owner": ev.get("owner"),
                "shell_id": ev.get("shell_id") or ev.get("domain_id"),
                "reason": ev.get("reason"),
                "at": round(float(ev.get("at", 0.0) or 0.0), 3),
            })

    return domains_out, dom_events, anomalies

def compile_frontend_fx_visuals(
    raw: dict[str, Any],
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Ingest frontend Layer 1 (Three.js projection) + Layer 2 (strict pixel attribution).

    Honesty invariant:
    - Single-pass framebuffer color samples are ALWAYS labeled `unattributed_screen_sample`
      (never attributed to an FX hidden behind a white or black wall).
    - Only same-camera A/B toggle delta (`ab.confirmed == True`) upgrades evidence to
      `webgl_pixel_delta_confirmed` ("seen").
    """
    rd = raw.get("render_diag")
    if not isinstance(rd, dict) or not isinstance(rd.get("fx_sight"), dict):
        return None, []
    fs = rd["fx_sight"]
    l1 = fs.get("layer1_three_fx") or []
    l2 = fs.get("layer2_pixel_probe") or {}
    backend_projs = {str(e.get("id")): e for e in (raw.get("active_effects") or ())}

    anomalies: list[dict[str, Any]] = []
    compact_items: list[dict[str, Any]] = []
    any_ab_confirmed = False
    any_unattributed_sample = False

    for it in l1[:12]:
        is_shared_batch = bool(it.get("shared_instanced")) or it.get("attribution_scope") == "shared_instanced_batch"
        entry: dict[str, Any] = {
            "id": str(it.get("id") or "?"),
            "sk": str(it.get("skill") or it.get("kind") or "unknown"),
            "fr": 1 if it.get("in_frustum") else 0,
            "vis": 1 if it.get("visible") else 0,
            "meshes": int(it.get("meshes", 0)),
        }
        if is_shared_batch:
            entry["attribution_scope"] = "shared_instanced_batch"
            entry["per_entity_pixel_attribution"] = False
        if isinstance(it.get("instance_stats"), dict):
            entry["instance_stats"] = it["instance_stats"]
            if int(it["instance_stats"].get("dropped") or 0) > 0:
                anomalies.append({
                    "kind": "fx_instance_budget_dropped",
                    "o": entry["sk"],
                    "fx_id": entry["id"],
                    "requested": int(it["instance_stats"].get("requested") or 0),
                    "drawn": int(it["instance_stats"].get("drawn") or 0),
                    "dropped": int(it["instance_stats"].get("dropped") or 0),
                    "capacity": int(it["instance_stats"].get("capacity") or 0),
                })
        if it.get("in_frustum"):
            entry["zone"] = it.get("zone")
            entry["cov"] = it.get("cov")

        px = it.get("px")
        ab = it.get("ab")
        if isinstance(px, dict):
            entry["px"] = {
                "source": "unattributed_screen_sample",
                "rgb": px.get("rgb"),
                "hue": px.get("hue"),
                "luma": px.get("luma"),
            }
            any_unattributed_sample = True

        if isinstance(ab, dict):
            confirmed = bool(ab.get("confirmed"))
            entry["ab"] = {
                "confirmed": 1 if confirmed else 0,
                "delta_rgb": ab.get("delta_rgb"),
                "delta_max": ab.get("delta_max"),
                "delta_luma": ab.get("delta_luma"),
            }
            if confirmed:
                entry["attribution"] = (
                    "shared_batch_pixel_delta_confirmed" if is_shared_batch else "pixel_delta_confirmed"
                )
                any_ab_confirmed = True
            else:
                entry["attribution"] = "no_pixel_change_occluded_or_invisible"
                if it.get("in_frustum") and it.get("visible") and float(it.get("max_opacity", 1.0)) > 0.05:
                    anomalies.append({
                        "kind": "fx_no_pixel_delta",
                        "o": entry["sk"],
                        "fx_id": entry["id"],
                        "delta_max": ab.get("delta_max", 0),
                    })
        elif isinstance(px, dict):
            # Single-pass sample without A/B toggle: NEVER blame wall color as FX evidence or black shader!
            entry["attribution"] = "unattributed_screen_sample"

        # Cross-check frontend FX world_pos vs authoritative backend projectile position
        bp = backend_projs.get(entry["id"])
        if bp is not None and isinstance(it.get("world_pos"), list) and isinstance(bp.get("position"), list):
            delta = round(math.dist(it["world_pos"], bp["position"]), 2)
            entry["be_fe_offset_m"] = delta
            if delta > 1.5:
                anomalies.append({
                    "kind": "fx_backend_frontend_desync",
                    "o": entry["sk"],
                    "fx_id": entry["id"],
                    "offset_m": delta,
                })
        compact_items.append(entry)

    l2_ok = bool(l2.get("ok"))
    if l2_ok and any_ab_confirmed:
        ev_level = "webgl_pixel_delta_confirmed"
    elif l2_ok and (any_unattributed_sample or isinstance(l2.get("crosshair"), dict)):
        ev_level = "screen_sample_unattributed"
    else:
        ev_level = "frontend_three_projected_unverified_pixels"

    out: dict[str, Any] = {
        "evidence": ev_level,
        "probe_ms": fs.get("probe_ms"),
        "fx": compact_items,
    }
    if isinstance(l2.get("crosshair"), dict):
        xh_px = l2["crosshair"]
        out["xhair_px"] = {
            "source": "unattributed_screen_sample",
            "rgb": xh_px.get("rgb"),
            "hue": xh_px.get("hue"),
            "luma": xh_px.get("luma"),
        }
    return out, anomalies

def compile_sight(
    bridge,
    raw: dict[str, Any],
    alias_map: dict[str, str],
    actor_alias_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build complete zero-multimodal LLM Sight payload from live engine state."""
    cam = raw.get("camera") or {}
    objs = raw.get("objects") or []
    actors = raw.get("actors") or []
    amap = actor_alias_map or {}
    trails = []
    for a in actors:
        mot = a.get("motion") or {}
        wps = mot.get("waypoints") or []
        if wps:
            trails.append({
                "a": amap.get(str(a["id"]), str(a["id"])),
                "g": mot.get("gait"),
                "spd": mot.get("speed_mps", 0.0),
                "vy": mot.get("vy_mps", 0.0),
                "path_m": mot.get("path_m_3s", 0.0),
                "net_m": mot.get("net_m_3s", 0.0),
                "pts": wps,
            })
    fe_fx, fe_anoms = compile_frontend_fx_visuals(raw)
    dom_list, dom_events, dom_anoms = compile_domains_sight(bridge, raw, cam, actor_alias_map=amap)
    anoms = scan_spatial_anomalies(bridge, cam, objs, alias_map, actors=actors, actor_alias_map=amap)
    anoms.extend(fe_anoms)
    anoms.extend(dom_anoms)
    out: dict[str, Any] = {
        "v": SIGHT_SCHEMA_VERSION,
        "xhair": compile_crosshair_ray(bridge, cam, alias_map),
        "screen": compile_screen_layout(cam, objs, alias_map, bridge=bridge, actors=actors, actor_alias_map=amap),
        "grid": compile_viewport_grid(bridge, cam, alias_map, actors=actors, actor_alias_map=amap),
        "motion_trails": trails,
        "anomalies": anoms,
        "skill_profile": compile_skill_profile(raw, alias_map),
    }
    if dom_list:
        out["domains"] = dom_list
    if dom_events:
        out["domain_events"] = dom_events
    if fe_fx is not None:
        out["fx_visuals"] = fe_fx
    return out


def diff_sight_snapshots(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compute a deterministic semantic visual diff between two compiled sight snapshots."""
    out: dict[str, Any] = {}

    xh0, xh1 = before.get("xhair") or {}, after.get("xhair") or {}
    if xh0.get("o") != xh1.get("o") or abs(float(xh0.get("d", 0.0)) - float(xh1.get("d", 0.0))) >= 0.25:
        out["xhair_diff"] = {"before": xh0, "after": xh1}

    s0 = {e["a"]: e for e in (before.get("screen") or ())}
    s1 = {e["a"]: e for e in (after.get("screen") or ())}
    scr_diff: list[dict[str, Any]] = []
    for a in sorted(set(s0) | set(s1)):
        if a not in s0:
            scr_diff.append({"a": a, "chg": "appeared", "now": s1[a]})
        elif a not in s1:
            scr_diff.append({"a": a, "chg": "disappeared"})
        else:
            e0, e1 = s0[a], s1[a]
            if (
                e0.get("zone") != e1.get("zone")
                or abs(e0["cov"][0] - e1["cov"][0]) >= 4.0
                or abs(e0["cov"][1] - e1["cov"][1]) >= 4.0
                or abs(e0["z_m"] - e1["z_m"]) >= 0.5
            ):
                scr_diff.append({"a": a, "chg": "moved", "was": e0, "now": e1})
    if scr_diff:
        out["screen_diff"] = scr_diff

    r0 = (before.get("grid") or {}).get("rows") or []
    r1 = (after.get("grid") or {}).get("rows") or []
    if len(r0) == len(r1) and r0:
        total = sum(len(row) for row in r0)
        changed = sum(
            1
            for row0, row1 in zip(r0, r1)
            for c0, c1 in zip(row0, row1)
            if c0 != c1
        )
        out["grid_diff"] = {"changed_cells": changed, "total_cells": total, "pct": round(changed * 100.0 / max(1, total), 1)}

    an0 = {json_key(a): a for a in (before.get("anomalies") or ())}
    an1 = {json_key(a): a for a in (after.get("anomalies") or ())}
    added = [an1[k] for k in an1 if k not in an0]
    resolved = [an0[k] for k in an0 if k not in an1]
    if added:
        out["anomalies_added"] = added
    if resolved:
        out["anomalies_resolved"] = resolved

    return out


def json_key(item: dict[str, Any]) -> str:
    return f"{item.get('kind')}:{item.get('o') or item.get('pair')}"


def render_sight_text(sight: dict[str, Any]) -> str:
    """Render LLM Sight payload into an ultra-compact human/LLM readable text block."""
    lines: list[str] = []
    xh = sight.get("xhair") or {}
    if xh.get("hit"):
        lines.append(f"准星命中: {xh['o']} d={xh['d']}m p={xh['p']} 材质={xh['mat']} 法线={xh['nrm']}")
    else:
        lines.append(f"准星命中: 无 ({xh.get('o', 'unknown')})")

    scr = sight.get("screen") or []
    if scr:
        parts = [
            f"{e['a']}[{e['zone']} {e['cov'][0]}%x{e['cov'][1]}% 偏{e['off_deg']}° 距{e['z_m']}m{' 近裁切!' if e.get('near_clip') else ''}]"
            for e in scr[:6]
        ]
        lines.append("屏幕占位: " + "; ".join(parts))

    grid = sight.get("grid") or {}
    rows = grid.get("rows") or []
    if rows:
        leg = " ".join(f"{k}={v}" for k, v in (grid.get("legend") or {}).items())
        lines.append(f"16x9语义视口 ({leg} .=地面 ^=天空):")
        for row in rows:
            lines.append("  |" + row + "|")

    anoms = sight.get("anomalies") or []
    if anoms:
        lines.append("空间异常: " + "; ".join(f"{a['kind']}({a.get('o') or a.get('pair')})" for a in anoms))
    else:
        lines.append("空间异常: 无")

    profs = sight.get("skill_profile") or []
    if profs:
        for pr in profs:
            hits = ", ".join(
                f"{h['o']}(毁{h['vox']}块,挡={h['blk_after']}" + (f",豁口={h['opening_wh_m'][0]}x{h['opening_wh_m'][1]}m" if h.get("opening_wh_m") else "") + ")"
                for h in pr.get("hit_objs") or ()
            ) or "未命中对象"
            lines.append(f"技能剖面 [{pr['cast_ev']} {pr['sk']}]: 命中={hits}")

    fxv = sight.get("fx_visuals")
    if isinstance(fxv, dict):
        fx_parts = []
        for f in fxv.get("fx") or ():
            px = f.get("px")
            ab = f.get("ab")
            if isinstance(ab, dict):
                if ab.get("confirmed"):
                    px_s = f" 同机位对照确认可见(Δmax={ab.get('delta_max')},Δ亮={ab.get('delta_luma')})"
                else:
                    px_s = f" 同机位开关无变化(可能被遮挡或未渲染,Δmax={ab.get('delta_max')})"
            elif isinstance(px, dict):
                px_s = f" 该位置画面采样(来源未确认:{px['hue']},rgb={px['rgb']},亮={px['luma']})"
            else:
                px_s = " 像素未探"
            off_s = f" 偏后端={f['be_fe_offset_m']}m" if "be_fe_offset_m" in f else ""
            fx_parts.append(f"{f['sk']}[{'屏内' if f['fr'] else '屏外'} {f.get('zone','?')} {f.get('cov','?')}{px_s}{off_s}]")
        xh_px = fxv.get("xhair_px")
        xh_s = f" | 准星位置画面采样(来源未确认:{xh_px['hue']},rgb={xh_px['rgb']},亮={xh_px['luma']})" if isinstance(xh_px, dict) else ""
        lines.append(f"前端特效实证({fxv.get('evidence')}): " + ("; ".join(fx_parts) if fx_parts else "无活跃特效") + xh_s)

    doms = sight.get("domains") or []
    if doms:
        d_parts = []
        for d in doms:
            cl = d.get("clash") or {}
            sh = d.get("sure_hit") or {}
            cl_s = f" 对拼={cl.get('clash_percent')}%({cl.get('side')},对手={cl.get('opponent_domain_id')})" if cl.get("clashing") else ""
            sh_s = f" 必中={sh.get('configured_effect')}[{sh.get('state')}]"
            sw = d.get("swords")
            sw_s = (
                f" 刀=逻辑{sw['logical_count']}/视锥{sw['in_frustum_count']}/渲染(玩法{sw['rendered_gameplay_instances']},装饰{sw['rendered_decor_instances']})"
                if isinstance(sw, dict) else ""
            )
            d_parts.append(
                f"{d['display_name']}({d['domain_id']},{d['domain_type']},R={d['radius_m']}m,壳HP={d['barrier_hp']}/{d['max_barrier_hp']},镜={d['camera_relation']}{cl_s}{sh_s}{sw_s},视证={d['visual_status']})"
            )
        lines.append("领域诊断: " + "; ".join(d_parts))

    trails = sight.get("motion_trails") or []
    if trails:
        t_parts = [
            f"{t['a']}({t['g']} {t['spd']}m/s, 3s路程={t['path_m']}m/净={t['net_m']}m, 轨迹={t['pts'][0]}->{t['pts'][-1]})"
            for t in trails
        ]
        lines.append("移动轨迹: " + "; ".join(t_parts))

    return "\n".join(lines)
