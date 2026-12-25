"""VW-187: Continuous arc-length material UV projection across corners, setbacks & roof folds.

Strictly distinguishes Kelly & Wonka (2011) geometric sweep output from our original
cumulative arc-length UV projection (NOT attributed to the paper).

Key fixes (de05dfa + 8519c1a):
- compares actual independent corner UVs of adjacent FaceUVPatch surfaces across vertical
  corners, horizontal profile bends, and closed-loop wrap-around seam across ALL rows;
- rejects empty patch lists and non-finite (NaN/Inf) coordinates or UVs explicitly.
"""

from __future__ import annotations

import math
import pathlib
from dataclasses import dataclass


UV = tuple[float, float]


@dataclass(frozen=True)
class FaceUVPatch:
    edge_idx: int
    seg_idx: int
    # Corner UVs in (bl, br, tr, tl) order for this independent quad face
    bl: UV
    br: UV
    tr: UV
    tl: UV


def build_patches_continuous(
    ring_2d: list[tuple[float, float]],
    profile_nodes: list[tuple[float, float]],  # (y_height, inward_offset)
    *,
    tile_m: float = 2.0,
) -> tuple[bool, list[FaceUVPatch] | str]:
    if len(ring_2d) < 3 or len(profile_nodes) < 2 or not math.isfinite(tile_m) or tile_m <= 1e-6:
        return False, "invalid_uv_inputs"
    for p in ring_2d:
        if len(p) != 2 or not (math.isfinite(p[0]) and math.isfinite(p[1])):
            return False, "non_finite_ring_coord"
    for pn in profile_nodes:
        if len(pn) != 2 or not (math.isfinite(pn[0]) and math.isfinite(pn[1])):
            return False, "non_finite_profile_coord"

    u_coords = [0.0]
    for i in range(len(ring_2d)):
        p0 = ring_2d[i]
        p1 = ring_2d[(i + 1) % len(ring_2d)]
        seg_len = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        if seg_len <= 1e-8:
            return False, "zero_length_edge_tangent"
        u_coords.append(u_coords[-1] + seg_len / tile_m)

    v_coords = [0.0]
    for j in range(len(profile_nodes) - 1):
        y0, o0 = profile_nodes[j]
        y1, o1 = profile_nodes[j + 1]
        ds = math.hypot(y1 - y0, o1 - o0)
        if ds <= 1e-8:
            return False, "zero_length_profile_segment"
        v_coords.append(v_coords[-1] + ds / tile_m)

    patches: list[FaceUVPatch] = []
    for s in range(len(profile_nodes) - 1):
        v0, v1 = v_coords[s], v_coords[s + 1]
        for e in range(len(ring_2d)):
            u0, u1 = u_coords[e], u_coords[e + 1]
            patches.append(FaceUVPatch(e, s, (u0, v0), (u1, v0), (u1, v1), (u0, v1)))
    return True, patches


def build_patches_naive_reset(n_edges: int, n_segs: int) -> list[FaceUVPatch]:
    """Counterexample baseline: reset UV to [0, 1] per quad (causes visible seam striping)."""
    return [
        FaceUVPatch(e, s, (0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        for s in range(n_segs)
        for e in range(n_edges)
    ]


def _uv_dist(a: UV, b: UV) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def max_seam_jump(
    patches: list[FaceUVPatch],
    n_edges: int,
    n_segs: int,
    *,
    closed_loop: bool = True,
) -> dict:
    """Measure true UV discontinuity across corners, bends, and the closed-loop wrap seam."""
    if not patches or n_edges < 1 or n_segs < 1:
        return {
            "ok": False,
            "error": "empty_patches" if not patches else "invalid_dimensions",
            "max_corner_jump": None,
            "max_bend_jump": None,
            "max_wrap_jump": None,
            "max_interior_jump": None,
            "checked_adjacent_pairs": 0,
            "wrap_u_span": 0.0,
            "wrap_consistent": False,
        }
    for p in patches:
        for uv in (p.bl, p.br, p.tr, p.tl):
            if not (math.isfinite(uv[0]) and math.isfinite(uv[1])):
                return {
                    "ok": False,
                    "error": "non_finite_uv",
                    "max_corner_jump": None,
                    "max_bend_jump": None,
                    "max_wrap_jump": None,
                    "max_interior_jump": None,
                    "checked_adjacent_pairs": 0,
                    "wrap_u_span": 0.0,
                    "wrap_consistent": False,
                }

    by_key: dict[tuple[int, int], FaceUVPatch] = {}
    for p in patches:
        key = (p.edge_idx, p.seg_idx)
        if key in by_key:
            return {
                "ok": False,
                "error": "duplicate_face_patch",
                "max_corner_jump": None,
                "max_bend_jump": None,
                "max_wrap_jump": None,
                "max_interior_jump": None,
                "checked_adjacent_pairs": 0,
                "wrap_u_span": 0.0,
                "wrap_consistent": False,
            }
        by_key[key] = p

    expected_faces = n_edges * n_segs
    missing_faces = sum(
        1 for s in range(n_segs) for e in range(n_edges) if (e, s) not in by_key
    )
    if missing_faces > 0 or len(by_key) != expected_faces:
        return {
            "ok": False,
            "error": "incomplete_or_missing_faces",
            "missing_faces": missing_faces,
            "max_corner_jump": None,
            "max_bend_jump": None,
            "max_wrap_jump": None,
            "max_interior_jump": None,
            "checked_adjacent_pairs": 0,
            "wrap_u_span": 0.0,
            "wrap_consistent": False,
        }
    worst_corner = 0.0
    worst_bend = 0.0
    worst_wrap = 0.0
    checked_pairs = 0

    for s in range(n_segs):
        for e in range(n_edges - 1):
            left = by_key.get((e, s))
            right = by_key.get((e + 1, s))
            if left is None or right is None:
                continue
            d_bot = _uv_dist(left.br, right.bl)
            d_top = _uv_dist(left.tr, right.tl)
            worst_corner = max(worst_corner, d_bot, d_top)
            checked_pairs += 1

    for s in range(n_segs - 1):
        for e in range(n_edges):
            bot = by_key.get((e, s))
            top = by_key.get((e, s + 1))
            if bot is None or top is None:
                continue
            d_l = _uv_dist(bot.tl, top.bl)
            d_r = _uv_dist(bot.tr, top.br)
            worst_bend = max(worst_bend, d_l, d_r)
            checked_pairs += 1

    # Closed-loop wrap-around seam consistency across ALL segment rows
    wrap_span = 0.0
    wrap_checked = 0
    if (0, 0) in by_key and (n_edges - 1, 0) in by_key:
        wrap_span = by_key[(n_edges - 1, 0)].br[0] - by_key[(0, 0)].bl[0]
        for s in range(n_segs):
            first = by_key.get((0, s))
            last = by_key.get((n_edges - 1, s))
            if first is None or last is None:
                continue
            d_bot = math.hypot((last.br[0] - first.bl[0]) - wrap_span, last.br[1] - first.bl[1])
            d_top = math.hypot((last.tr[0] - first.tl[0]) - wrap_span, last.tr[1] - first.tl[1])
            worst_wrap = max(worst_wrap, d_bot, d_top)
            wrap_checked += 1

    expected_adj = n_segs * max(0, n_edges - 1) + max(0, n_segs - 1) * n_edges
    if checked_pairs != expected_adj or (closed_loop and n_edges >= 3 and wrap_checked != n_segs):
        return {
            "ok": False,
            "error": "incomplete_adjacency",
            "max_corner_jump": None,
            "max_bend_jump": None,
            "max_wrap_jump": None,
            "max_interior_jump": None,
            "checked_adjacent_pairs": checked_pairs,
            "wrap_u_span": round(abs(wrap_span), 6),
            "wrap_consistent": False,
        }
    wrap_consistent = (wrap_checked == n_segs and wrap_span > 1e-8 and worst_wrap <= 1e-6)
    return {
        "ok": True,
        "max_corner_jump": round(worst_corner, 8),
        "max_bend_jump": round(worst_bend, 8),
        "max_wrap_jump": round(worst_wrap, 8),
        "max_interior_jump": round(max(worst_corner, worst_bend), 8),
        "checked_adjacent_pairs": checked_pairs,
        "wrap_u_span": round(abs(wrap_span), 6),
        "wrap_consistent": wrap_consistent,
    }


def inspect_surface_anchors(repo_root: str | pathlib.Path) -> dict:
    root = pathlib.Path(repo_root)
    files = ["web/tw_live_material_bridge.js", "engine/vector_surface_relief.py"]
    return {
        rel: (root / rel).is_file()
        for rel in files
    }
