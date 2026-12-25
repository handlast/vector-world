"""VW-185: Independent mesh manifold, outward winding, overlap & 0.4m quantization QA oracle.

Zero dependency on VW-184. Does not claim collision/load-bearing validity from closed meshes.
Checks:
- non-degenerate triangle area (> area_eps)
- duplicate / double-sided triangles
- directed edge pairing & consistent winding
- undeclared open boundary edges (declared vents/openings allowed)
- outward signed volume (> 0 for closed shells; rejects completely inside-out shells)
- 0.4m quantization collapse (no triangle collapses to area <= area_eps after snapping)
"""

from __future__ import annotations

import math
from collections import Counter


def _qpt(p: tuple[float, float, float], tol: float = 1e-4) -> tuple[int, int, int]:
    return (round(p[0] / tol), round(p[1] / tol), round(p[2] / tol))


def _tri_area(a, b, c) -> float:
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    cx = uy * vz - uz * vy
    cy = uz * vx - ux * vz
    cz = ux * vy - uy * vx
    return 0.5 * math.sqrt(cx * cx + cy * cy + cz * cz)


def _signed_volume(tris) -> float:
    vol6 = 0.0
    for a, b, c in tris:
        cx = b[1] * c[2] - b[2] * c[1]
        cy = b[2] * c[0] - b[0] * c[2]
        cz = b[0] * c[1] - b[1] * c[0]
        vol6 += a[0] * cx + a[1] * cy + a[2] * cz
    return vol6 / 6.0


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _tri_aabb(t):
    return (
        (min(t[0][0], t[1][0], t[2][0]), min(t[0][1], t[1][1], t[2][1]), min(t[0][2], t[1][2], t[2][2])),
        (max(t[0][0], t[1][0], t[2][0]), max(t[0][1], t[1][1], t[2][1]), max(t[0][2], t[1][2], t[2][2])),
    )


def _aabb_overlap_strict(a_min, a_max, b_min, b_max, eps: float = 1e-9) -> bool:
    return (
        a_min[0] < b_max[0] - eps and a_max[0] > b_min[0] + eps
        and a_min[1] < b_max[1] - eps and a_max[1] > b_min[1] + eps
        and a_min[2] < b_max[2] - eps and a_max[2] > b_min[2] + eps
    )


def _seg_pierces_tri_interior(p0, p1, tri, eps: float = 1e-8) -> bool:
    """Return True iff segment (p0, p1) strictly pierces the interior of triangle tri."""
    a, b, c = tri
    e1 = _sub(b, a)
    e2 = _sub(c, a)
    d = _sub(p1, p0)
    h = _cross(d, e2)
    det = _dot(e1, h)
    if abs(det) <= eps:
        return False
    inv_det = 1.0 / det
    s = _sub(p0, a)
    u = inv_det * _dot(s, h)
    if u <= eps or u >= 1.0 - eps:
        return False
    q = _cross(s, e1)
    v = inv_det * _dot(d, q)
    if v <= eps or u + v >= 1.0 - eps:
        return False
    t = inv_det * _dot(e2, q)
    return eps < t < 1.0 - eps


def _tris_strictly_intersect(t1, t2) -> bool:
    """True if any edge of t1 strictly pierces interior of t2 or vice versa."""
    for i in range(3):
        if _seg_pierces_tri_interior(t1[i], t1[(i + 1) % 3], t2):
            return True
    for i in range(3):
        if _seg_pierces_tri_interior(t2[i], t2[(i + 1) % 3], t1):
            return True
    return False


def _point_inside_closed_shell(pt, shell_tris, eps: float = 1e-9) -> bool:
    """Ray-cast point-in-closed-mesh test using slightly tilted ray to avoid edges."""
    ray_dir = (1.0, 0.000173, 0.000319)
    hits = 0
    for a, b, c in shell_tris:
        e1 = _sub(b, a)
        e2 = _sub(c, a)
        h = _cross(ray_dir, e2)
        det = _dot(e1, h)
        if abs(det) <= eps:
            continue
        inv_det = 1.0 / det
        s = _sub(pt, a)
        u = inv_det * _dot(s, h)
        if u < -eps or u > 1.0 + eps:
            continue
        q = _cross(s, e1)
        v = inv_det * _dot(ray_dir, q)
        if v < -eps or u + v > 1.0 + eps:
            continue
        t = inv_det * _dot(e2, q)
        if t > eps:
            hits += 1
    return (hits % 2) == 1


def _find_connected_components(qtris: list[tuple[tuple[int, int, int], ...]]) -> list[list[int]]:
    """Partition triangles into connected components via shared undirected edges."""
    edge_to_tris: dict[tuple, list[int]] = {}
    for idx, (qa, qb, qc) in enumerate(qtris):
        for u, v in ((qa, qb), (qb, qc), (qc, qa)):
            ek = (u, v) if u <= v else (v, u)
            edge_to_tris.setdefault(ek, []).append(idx)
    visited = [False] * len(qtris)
    comps: list[list[int]] = []
    for start in range(len(qtris)):
        if visited[start]:
            continue
        stack = [start]
        visited[start] = True
        comp: list[int] = []
        while stack:
            cur = stack.pop()
            comp.append(cur)
            qa, qb, qc = qtris[cur]
            for u, v in ((qa, qb), (qb, qc), (qc, qa)):
                ek = (u, v) if u <= v else (v, u)
                for nxt in edge_to_tris.get(ek, ()):
                    if not visited[nxt]:
                        visited[nxt] = True
                        stack.append(nxt)
        comps.append(comp)
    return comps


def check_mesh_oracle(
    tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]],
    *,
    member_ids: list[str] | None = None,
    declared_open_edges: set[tuple[tuple[int, int, int], tuple[int, int, int]]] | None = None,
    quant_cell_m: float = 0.4,
    area_eps: float = 1e-6,
    require_positive_volume: bool = True,
) -> dict:
    if not tris:
        return {"ok": False, "errors": ["empty_mesh"], "stats": {}}
    if member_ids is not None:
        if len(member_ids) != len(tris):
            return {"ok": False, "errors": ["member_id_count_mismatch"], "stats": {}}
        if any(not isinstance(mid, str) or not mid.strip() for mid in member_ids):
            return {"ok": False, "errors": ["invalid_empty_member_id"], "stats": {}}

    errors: list[str] = []
    directed_edges: Counter = Counter()
    undirected_tris: Counter = Counter()
    degen_count = 0
    quant_collapsed = 0
    quant_errs: list[float] = []

    for idx, (a, b, c) in enumerate(tris):
        area = _tri_area(a, b, c)
        if area <= area_eps:
            degen_count += 1
            errors.append(f"degenerate_triangle:{idx}")
        qa, qb, qc = _qpt(a), _qpt(b), _qpt(c)
        key = tuple(sorted((qa, qb, qc)))
        undirected_tris[key] += 1
        directed_edges[(qa, qb)] += 1
        directed_edges[(qb, qc)] += 1
        directed_edges[(qc, qa)] += 1
        qpts = []
        for p in (a, b, c):
            qp = tuple(round(coord / quant_cell_m) * quant_cell_m for coord in p)
            qpts.append(qp)
            quant_errs.append(math.sqrt(sum((p[k] - qp[k]) ** 2 for k in range(3))))
        if _tri_area(qpts[0], qpts[1], qpts[2]) <= area_eps:
            quant_collapsed += 1

    if quant_collapsed:
        errors.append(f"quantization_collapsed_tris:{quant_collapsed}")

    dup_faces = sum(1 for v in undirected_tris.values() if v > 1)
    if dup_faces:
        errors.append(f"duplicate_or_double_sided_faces:{dup_faces}")

    declared = declared_open_edges or set()
    open_edges = 0
    bad_winding_edges = 0
    for (u, v), cnt in directed_edges.items():
        if cnt > 1:
            bad_winding_edges += 1
        rev = directed_edges.get((v, u), 0)
        if rev == 0 and (u, v) not in declared:
            open_edges += 1

    if bad_winding_edges:
        errors.append(f"inconsistent_winding_edges:{bad_winding_edges}")
    if open_edges:
        errors.append(f"undeclared_open_edges:{open_edges}")

    # Partition into connected shells and check EACH closed shell's signed volume independently
    qtris_list = [(_qpt(a), _qpt(b), _qpt(c)) for a, b, c in tris]
    comps = _find_connected_components(qtris_list)
    comp_volumes: list[float] = []
    comp_closed: list[bool] = []
    inward_comps: list[int] = []
    for c_idx, comp_idxs in enumerate(comps):
        c_dir: Counter = Counter()
        for ti in comp_idxs:
            qa, qb, qc = qtris_list[ti]
            c_dir[(qa, qb)] += 1
            c_dir[(qb, qc)] += 1
            c_dir[(qc, qa)] += 1
        c_open = sum(1 for (u, v) in c_dir if c_dir.get((v, u), 0) == 0 and (u, v) not in declared)
        c_is_closed = (c_open == 0 and not any((u, v) in declared for (u, v) in c_dir))
        c_vol = _signed_volume([tris[ti] for ti in comp_idxs])
        comp_closed.append(c_is_closed)
        comp_volumes.append(round(c_vol, 5))
        if require_positive_volume and c_is_closed and c_vol <= area_eps:
            inward_comps.append(c_idx)
            errors.append(f"inward_or_zero_signed_volume_component:{c_idx}")

    is_closed = (open_edges == 0 and not declared)
    vol = _signed_volume(tris)
    if require_positive_volume and is_closed and vol <= area_eps:
        errors.append("inward_or_zero_signed_volume")

    # Detect overlapping solids between distinct connected components
    tri_aabbs = [_tri_aabb(t) for t in tris]
    comp_aabbs = []
    for comp_idxs in comps:
        mins = [tri_aabbs[ti][0] for ti in comp_idxs]
        maxs = [tri_aabbs[ti][1] for ti in comp_idxs]
        comp_aabbs.append((
            (min(m[0] for m in mins), min(m[1] for m in mins), min(m[2] for m in mins)),
            (max(m[0] for m in maxs), max(m[1] for m in maxs), max(m[2] for m in maxs)),
        ))

    overlapping_pairs: set[tuple[int, int]] = set()
    overlapping_tri_pairs = 0
    for c1 in range(len(comps)):
        for c2 in range(c1 + 1, len(comps)):
            if not _aabb_overlap_strict(comp_aabbs[c1][0], comp_aabbs[c1][1], comp_aabbs[c2][0], comp_aabbs[c2][1]):
                continue
            hit = False
            for ti in comps[c1]:
                a1, b1 = tri_aabbs[ti]
                for tj in comps[c2]:
                    a2, b2 = tri_aabbs[tj]
                    if not _aabb_overlap_strict(a1, b1, a2, b2):
                        continue
                    if _tris_strictly_intersect(tris[ti], tris[tj]):
                        overlapping_tri_pairs += 1
                        hit = True
            if not hit and comp_closed[c1] and comp_closed[c2]:
                shell1 = [tris[ti] for ti in comps[c1]]
                shell2 = [tris[ti] for ti in comps[c2]]
                # Probe interior of the AABB intersection box (catches coplanar-face aligned overlaps
                # like 12.8 / 2.56 / 5.76 m^3 where no triangle edge strictly pierces a single interior)
                ix0 = max(comp_aabbs[c1][0][0], comp_aabbs[c2][0][0])
                iy0 = max(comp_aabbs[c1][0][1], comp_aabbs[c2][0][1])
                iz0 = max(comp_aabbs[c1][0][2], comp_aabbs[c2][0][2])
                ix1 = min(comp_aabbs[c1][1][0], comp_aabbs[c2][1][0])
                iy1 = min(comp_aabbs[c1][1][1], comp_aabbs[c2][1][1])
                iz1 = min(comp_aabbs[c1][1][2], comp_aabbs[c2][1][2])
                probe_pts = [
                    ((ix0 + ix1) * 0.5, (iy0 + iy1) * 0.5, (iz0 + iz1) * 0.5),
                ]
                for fx in (0.25, 0.75):
                    for fy in (0.25, 0.75):
                        for fz in (0.25, 0.75):
                            probe_pts.append((
                                ix0 + (ix1 - ix0) * fx,
                                iy0 + (iy1 - iy0) * fy,
                                iz0 + (iz1 - iz0) * fz,
                            ))
                for pt in probe_pts:
                    if _point_inside_closed_shell(pt, shell1) and _point_inside_closed_shell(pt, shell2):
                        hit = True
                        break
                if not hit:
                    c1_pts = tris[comps[c1][0]][0]
                    c2_pts = tris[comps[c2][0]][0]
                    if _point_inside_closed_shell(c2_pts, shell1) or _point_inside_closed_shell(c1_pts, shell2):
                        hit = True
            if hit:
                overlapping_pairs.add((c1, c2))
                errors.append(f"overlapping_solids_components:{c1},{c2}")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "stats": {
            "tri_count": len(tris),
            "component_count": len(comps),
            "component_volumes_m3": comp_volumes,
            "inward_components": inward_comps,
            "overlapping_component_pairs": sorted(list(p) for p in overlapping_pairs),
            "overlapping_tri_pairs": overlapping_tri_pairs,
            "degenerate_tris": degen_count,
            "quant_collapsed_tris": quant_collapsed,
            "duplicate_faces": dup_faces,
            "bad_winding_edges": bad_winding_edges,
            "undeclared_open_edges": open_edges,
            "signed_volume_m3": round(vol, 5),
            "quant_max_err_m": round(max(quant_errs), 5) if quant_errs else 0.0,
            "quant_mean_err_m": round(sum(quant_errs) / len(quant_errs), 5) if quant_errs else 0.0,
            "note": "Closed mesh does NOT prove collision, load-bearing support, or traversability.",
        },
    }


def make_closed_box_tris(x0=0.0, y0=0.0, z0=0.0, x1=4.0, y1=4.0, z1=4.0):
    p000, p100 = (x0, y0, z0), (x1, y0, z0)
    p110, p010 = (x1, y1, z0), (x0, y1, z0)
    p001, p101 = (x0, y0, z1), (x1, y0, z1)
    p111, p011 = (x1, y1, z1), (x0, y1, z1)
    quads = [
        (p001, p101, p111, p011),  # +z
        (p100, p000, p010, p110),  # -z
        (p101, p100, p110, p111),  # +x
        (p000, p001, p011, p010),  # -x
        (p011, p111, p110, p010),  # +y
        (p000, p100, p101, p001),  # -y
    ]
    tris = []
    for a, b, c, d in quads:
        tris.append((a, b, c))
        tris.append((a, c, d))
    return tris
