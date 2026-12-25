"""VW-184: Minimal pure-math sweep-plane extrusion prototype (convex rect & concave L-shape).

Supports uniform height-step setbacks, closed bottom cap, and flat roof capping with
stable face IDs, explicit outward winding (verified signed volume > 0), and closed
2-manifold edge pairing. Rejects unsupported complex topologies cleanly instead of
pretending full Kelly & Wonka (2011) straight-skeleton generality.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class SweepStep:
    step_id: str
    dh: float      # vertical rise (>= 0)
    inset: float   # uniform inward perpendicular offset (>= 0)


@dataclass(frozen=True)
class SweepFace:
    face_id: str
    kind: str  # "wall" | "terrace" | "roof" | "bottom"
    step_id: str
    edge_idx: int
    verts: tuple[tuple[float, float, float], ...]  # CCW outward winding


def _signed_area(poly: list[tuple[float, float]]) -> float:
    n = len(poly)
    return 0.5 * sum(
        poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1]
        for i in range(n)
    )


def _inset_polygon(poly: list[tuple[float, float]], d: float) -> list[tuple[float, float]] | None:
    """Exact mitered parallel inset for orthogonal/rectilinear & convex simple CCW polygons."""
    if d == 0.0:
        return list(poly)
    n = len(poly)
    lines = []
    for i in range(n):
        x0, z0 = poly[i]
        x1, z1 = poly[(i + 1) % n]
        dx, dz = x1 - x0, z1 - z0
        length = math.hypot(dx, dz)
        if length <= 1e-8:
            return None
        # CCW polygon in (x, z) plane: inward normal is (-dz, dx) / length
        nx, nz = -dz / length, dx / length
        ox, oz = x0 + nx * d, z0 + nz * d
        lines.append((ox, oz, dx / length, dz / length))
    out: list[tuple[float, float]] = []
    for i in range(n):
        px, pz, dx0, dz0 = lines[(i - 1) % n]
        qx, qz, dx1, dz1 = lines[i]
        det = dx0 * (-dz1) - dz0 * (-dx1)
        if abs(det) < 1e-8:
            return None
        t = ((qx - px) * (-dz1) - (qz - pz) * (-dx1)) / det
        out.append((px + dx0 * t, pz + dz0 * t))
    if _signed_area(out) <= 1e-4:
        return None
    for i in range(n):
        ox0, oz0 = poly[i]
        ox1, oz1 = poly[(i + 1) % n]
        nx0, nz0 = out[i]
        nx1, nz1 = out[(i + 1) % n]
        dot = (ox1 - ox0) * (nx1 - nx0) + (oz1 - oz0) * (nz1 - nz0)
        if dot <= 1e-6:
            return None
    return out


def _triangulate_earclip_ccw(poly: list[tuple[float, float]]) -> list[tuple[int, int, int]]:
    """Minimal ear-clipping triangulator for simple CCW polygons (handles L-shapes)."""
    idxs = list(range(len(poly)))
    tris: list[tuple[int, int, int]] = []

    def cross(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    def in_tri(p, a, b, c):
        return cross(a, b, p) >= -1e-9 and cross(b, c, p) >= -1e-9 and cross(c, a, p) >= -1e-9

    guard = 0
    while len(idxs) > 3 and guard < 1024:
        guard += 1
        found = False
        m = len(idxs)
        for i in range(m):
            ia, ib, ic = idxs[(i - 1) % m], idxs[i], idxs[(i + 1) % m]
            a, b, c = poly[ia], poly[ib], poly[ic]
            if cross(a, b, c) <= 1e-8:
                continue
            if any(in_tri(poly[k], a, b, c) for k in idxs if k not in (ia, ib, ic)):
                continue
            tris.append((ia, ib, ic))
            idxs.pop(i)
            found = True
            break
        if not found:
            return []
    if len(idxs) == 3:
        tris.append((idxs[0], idxs[1], idxs[2]))
    return tris


def faces_to_triangles(faces: list[SweepFace]) -> list[tuple[tuple[float, float, float], ...]]:
    tris = []
    for f in faces:
        vs = f.verts
        if len(vs) == 3:
            tris.append(vs)
        elif len(vs) == 4:
            tris.append((vs[0], vs[1], vs[2]))
            tris.append((vs[0], vs[2], vs[3]))
    return tris


def mesh_signed_volume(tris: list[tuple[tuple[float, float, float], ...]]) -> float:
    """Compute signed volume of a closed triangle mesh (>0 means outward CCW normals)."""
    vol6 = 0.0
    for a, b, c in tris:
        cx = b[1] * c[2] - b[2] * c[1]
        cy = b[2] * c[0] - b[0] * c[2]
        cz = b[0] * c[1] - b[1] * c[0]
        vol6 += a[0] * cx + a[1] * cy + a[2] * cz
    return vol6 / 6.0


def _orient2d(p, q, r) -> float:
    return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])


def _on_seg2d(p, q, r, tol: float) -> bool:
    return (
        min(p[0], r[0]) - tol <= q[0] <= max(p[0], r[0]) + tol
        and min(p[1], r[1]) - tol <= q[1] <= max(p[1], r[1]) + tol
    )


def _seg_intersect2d(a, b, c, d, rel_tol: float = 1e-12) -> bool:
    ab = math.hypot(b[0] - a[0], b[1] - a[1])
    cd = math.hypot(d[0] - c[0], d[1] - c[1])
    eps_len = rel_tol * max(ab, cd, 1e-30)
    tol1 = rel_tol * max(ab * max(math.hypot(c[0] - a[0], c[1] - a[1]), math.hypot(d[0] - a[0], d[1] - a[1])), 1e-30)
    tol2 = rel_tol * max(cd * max(math.hypot(a[0] - c[0], a[1] - c[1]), math.hypot(b[0] - c[0], b[1] - c[1])), 1e-30)
    o1, o2 = _orient2d(a, b, c), _orient2d(a, b, d)
    o3, o4 = _orient2d(c, d, a), _orient2d(c, d, b)
    if ((o1 > tol1 and o2 < -tol1) or (o1 < -tol1 and o2 > tol1)) and (
        (o3 > tol2 and o4 < -tol2) or (o3 < -tol2 and o4 > tol2)
    ):
        return True
    if abs(o1) <= tol1 and _on_seg2d(a, c, b, eps_len):
        return True
    if abs(o2) <= tol1 and _on_seg2d(a, d, b, eps_len):
        return True
    if abs(o3) <= tol2 and _on_seg2d(c, a, d, eps_len):
        return True
    if abs(o4) <= tol2 and _on_seg2d(c, b, d, eps_len):
        return True
    return False


def _has_self_intersection(poly: list[tuple[float, float]]) -> tuple[bool, str | None]:
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = poly[j], poly[(j + 1) % n]
            if _seg_intersect2d(a, b, c, d):
                return True, f"{i},{j}"
    return False, None


def sweep_extrude(
    footprint: list[tuple[float, float]],
    steps: list[SweepStep],
) -> tuple[bool, list[SweepFace], dict]:
    if len(footprint) < 3:
        return False, [], {"error": "invalid_or_non_ccw_footprint"}
    for i, (x, z) in enumerate(footprint):
        if not (math.isfinite(x) and math.isfinite(z)):
            return False, [], {"error": f"non_finite_footprint_vertex:{i}"}
    n_fp = len(footprint)
    for i in range(n_fp):
        a, b = footprint[i], footprint[(i + 1) % n_fp]
        if math.hypot(b[0] - a[0], b[1] - a[1]) <= 1e-12:
            return False, [], {"error": f"zero_length_footprint_edge:{i}"}
    has_si, si_pair = _has_self_intersection(footprint)
    if has_si:
        return False, [], {"error": f"self_intersecting_footprint:{si_pair}"}
    if _signed_area(footprint) <= 1e-6:
        return False, [], {"error": "invalid_or_non_ccw_footprint"}
    if not steps:
        return False, [], {"error": "empty_steps"}

    # Validate steps up front (unique IDs, finite non-negative params, positive total height)
    seen_step_ids: set[str] = set()
    total_dh = 0.0
    for step in steps:
        if not step.step_id or step.step_id in seen_step_ids:
            return False, [], {"error": f"duplicate_or_empty_step_id:{step.step_id}"}
        seen_step_ids.add(step.step_id)
        if not (math.isfinite(step.dh) and math.isfinite(step.inset)):
            return False, [], {"error": f"non_finite_step:{step.step_id}"}
        if step.dh < 0.0 or step.inset < 0.0:
            return False, [], {"error": f"negative_step:{step.step_id}"}
        total_dh += step.dh

    # Emit bottom cap with outward normal (0, -1, 0) in right-handed (x, y, z)
    # Note: in (x, z) CCW, (a, b, c) has normal (b-a)x(c-a) pointing -Y!
    bottom_tris = _triangulate_earclip_ccw(footprint)
    if not bottom_tris:
        return False, [], {"error": "bottom_triangulation_failed"}

    faces: list[SweepFace] = []
    for t_i, (ia, ib, ic) in enumerate(bottom_tris):
        va = (footprint[ia][0], 0.0, footprint[ia][1])
        vb = (footprint[ib][0], 0.0, footprint[ib][1])
        vc = (footprint[ic][0], 0.0, footprint[ic][1])
        faces.append(SweepFace(f"bottom:{t_i}", "bottom", "bottom", t_i, (va, vb, vc)))

    # Deterministic event processing with explicit (order_idx, step_id) tie-break metadata
    cur_ring = list(footprint)
    cur_y = 0.0
    event_log = []

    for order_idx, step in enumerate(steps):
        if step.inset > 0.0:
            nxt = _inset_polygon(cur_ring, step.inset)
            if nxt is None:
                return False, [], {"error": f"unsupported_or_collapsed_inset:{step.step_id}"}
            n = len(cur_ring)
            for i in range(n):
                j = (i + 1) % n
                # Terrace outward normal must point +Y -> reverse (a, b, c, d) to (a, d, c, b)
                a = (cur_ring[i][0], cur_y, cur_ring[i][1])
                b = (cur_ring[j][0], cur_y, cur_ring[j][1])
                c = (nxt[j][0], cur_y, nxt[j][1])
                d = (nxt[i][0], cur_y, nxt[i][1])
                faces.append(SweepFace(f"{step.step_id}:terrace:{i}", "terrace", step.step_id, i, (a, d, c, b)))
            cur_ring = nxt
            event_log.append({"order": order_idx, "step_id": step.step_id, "event": "inset", "y": round(cur_y, 4)})
        if step.dh > 0.0:
            nxt_y = cur_y + step.dh
            n = len(cur_ring)
            for i in range(n):
                j = (i + 1) % n
                # Wall outward normal points away from interior -> (a, d, c, b)
                a = (cur_ring[i][0], cur_y, cur_ring[i][1])
                b = (cur_ring[j][0], cur_y, cur_ring[j][1])
                c = (cur_ring[j][0], nxt_y, cur_ring[j][1])
                d = (cur_ring[i][0], nxt_y, cur_ring[i][1])
                faces.append(SweepFace(f"{step.step_id}:wall:{i}", "wall", step.step_id, i, (a, d, c, b)))
            cur_y = nxt_y
            event_log.append({"order": order_idx, "step_id": step.step_id, "event": "rise", "y": round(cur_y, 4)})

    if cur_y <= 1e-9:
        return False, [], {"error": "zero_total_height"}

    roof_tris = _triangulate_earclip_ccw(cur_ring)
    if not roof_tris:
        return False, [], {"error": "roof_triangulation_failed"}
    for t_i, (ia, ib, ic) in enumerate(roof_tris):
        # Roof outward normal must point +Y -> (va, vc, vb)
        va = (cur_ring[ia][0], cur_y, cur_ring[ia][1])
        vb = (cur_ring[ib][0], cur_y, cur_ring[ib][1])
        vc = (cur_ring[ic][0], cur_y, cur_ring[ic][1])
        faces.append(SweepFace(f"roof:{t_i}", "roof", "roof", t_i, (va, vc, vb)))

    tris = faces_to_triangles(faces)
    vol = mesh_signed_volume(tris)
    return True, faces, {
        "events": event_log,
        "top_y": round(cur_y, 4),
        "face_count": len(faces),
        "tri_count": len(tris),
        "signed_volume": round(vol, 4),
        "closed_outward": vol > 0.0,
    }
