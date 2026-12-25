"""VW-183: Profile-driven generic extrusion contract (Kelly & Wonka 2011, DOI:10.1145/1944846.1944854).

Provenance:
- Paper contribution (§3-§4, *Interactive Architectural Modeling with Procedural Extrusions*):
  parameterizing architectural masses with a 2D footprint polygon plus per-edge height/offset
  profiles driven through a sweep plane.
- Engineering inference (Vector World specific, NOT in the paper):
  0.4 m quantization mapping labels referencing verified repo anchors discovered dynamically
  from the repository checkout via ``inspect_repo_compiler_anchors``.
"""

from __future__ import annotations

import math
import pathlib
from dataclasses import dataclass, field


QUANT_CELL_M = 0.4
VALID_SEGMENT_KINDS = frozenset({"vertical", "slope", "setback", "overhang", "awning"})
COORD_TOL = 1e-6


@dataclass(frozen=True)
class ProfileSegment:
    segment_id: str
    dh: float          # vertical height delta (meters, >= 0)
    d_offset: float    # inward (+) or outward (-) perpendicular offset (meters)
    kind: str = "vertical"
    semantic_role: str = "wall"


@dataclass(frozen=True)
class EdgeProfile:
    edge_id: str
    p0: tuple[float, float]
    p1: tuple[float, float]
    segments: tuple[ProfileSegment, ...]


@dataclass(frozen=True)
class ExtrusionContract:
    contract_id: str
    footprint: tuple[tuple[float, float], ...]  # CCW ring (first != last)
    edges: tuple[EdgeProfile, ...]
    provenance_note: str = (
        "Kelly & Wonka (2011) TOG 30(2) per-edge profile concept; "
        "0.4m quantization mapping is Vector World engineering inference."
    )
    metadata: dict = field(default_factory=dict)


def signed_area(poly: tuple[tuple[float, float], ...]) -> float:
    n = len(poly)
    s = 0.0
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        s += x0 * y1 - x1 * y0
    return 0.5 * s


def _pt_dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _orient(p, q, r) -> float:
    return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])


def _on_segment(p, q, r, tol: float = 1e-12) -> bool:
    return (
        min(p[0], r[0]) - tol <= q[0] <= max(p[0], r[0]) + tol
        and min(p[1], r[1]) - tol <= q[1] <= max(p[1], r[1]) + tol
    )


def _seg_intersect(a, b, c, d, rel_tol: float = 1e-12) -> bool:
    """Scale-aware 2D segment intersection catching micro-scale crossings."""
    ab = _pt_dist(a, b)
    cd = _pt_dist(c, d)
    eps_len = rel_tol * max(ab, cd, 1e-30)
    tol1 = rel_tol * max(ab * max(_pt_dist(a, c), _pt_dist(a, d)), 1e-30)
    tol2 = rel_tol * max(cd * max(_pt_dist(c, a), _pt_dist(c, b)), 1e-30)
    o1, o2 = _orient(a, b, c), _orient(a, b, d)
    o3, o4 = _orient(c, d, a), _orient(c, d, b)
    if ((o1 > tol1 and o2 < -tol1) or (o1 < -tol1 and o2 > tol1)) and (
        (o3 > tol2 and o4 < -tol2) or (o3 < -tol2 and o4 > tol2)
    ):
        return True
    # Collinear overlapping or endpoint-touching segments count as self-intersection
    if abs(o1) <= tol1 and _on_segment(a, c, b, eps_len):
        return True
    if abs(o2) <= tol1 and _on_segment(a, d, b, eps_len):
        return True
    if abs(o3) <= tol2 and _on_segment(c, a, d, eps_len):
        return True
    if abs(o4) <= tol2 and _on_segment(c, b, d, eps_len):
        return True
    return False


def validate_contract(contract: ExtrusionContract, coord_tol: float = COORD_TOL) -> tuple[bool, list[str]]:
    errors: list[str] = []
    fp = contract.footprint
    if len(fp) < 3:
        return False, ["footprint_requires_at_least_3_vertices"]
    for i, (x, y) in enumerate(fp):
        if not (math.isfinite(x) and math.isfinite(y)):
            errors.append(f"non_finite_vertex:{i}")
    if errors:
        return False, errors
    if _pt_dist(fp[0], fp[-1]) <= coord_tol:
        errors.append("duplicate_closing_vertex")
    n = len(fp)
    for i in range(n):
        if _pt_dist(fp[i], fp[(i + 1) % n]) <= coord_tol:
            errors.append(f"zero_length_footprint_edge:{i}")
    area = signed_area(fp)
    if area <= 1e-6:
        errors.append("footprint_must_be_ccw_positive_area")
    for i in range(n):
        a, b = fp[i], fp[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = fp[j], fp[(j + 1) % n]
            if _seg_intersect(a, b, c, d):
                errors.append(f"self_intersecting_edges:{i},{j}")
    if len(contract.edges) != n:
        errors.append("edge_profile_count_mismatch")
    seen_edges: set[str] = set()
    for idx, ep in enumerate(contract.edges):
        if not ep.edge_id or ep.edge_id in seen_edges:
            errors.append(f"invalid_or_duplicate_edge_id:{ep.edge_id}")
        seen_edges.add(ep.edge_id)
        if not (all(math.isfinite(v) for v in ep.p0) and all(math.isfinite(v) for v in ep.p1)):
            errors.append(f"non_finite_edge_endpoint:{ep.edge_id}")
        elif idx < n:
            fp_p0, fp_p1 = fp[idx], fp[(idx + 1) % n]
            if _pt_dist(ep.p0, fp_p0) > coord_tol or _pt_dist(ep.p1, fp_p1) > coord_tol:
                errors.append(f"edge_footprint_mismatch:{idx}:{ep.edge_id}")
        if not ep.segments:
            errors.append(f"empty_profile:{ep.edge_id}")
        seen_segs: set[str] = set()
        for seg in ep.segments:
            if not seg.segment_id or seg.segment_id in seen_segs:
                errors.append(f"invalid_or_duplicate_segment_id:{ep.edge_id}:{seg.segment_id}")
            seen_segs.add(seg.segment_id)
            if seg.kind not in VALID_SEGMENT_KINDS:
                errors.append(f"unknown_segment_kind:{seg.kind}")
            if not (math.isfinite(seg.dh) and math.isfinite(seg.d_offset)):
                errors.append(f"non_finite_segment_param:{seg.segment_id}")
            elif seg.dh < 0.0 or (seg.dh == 0.0 and abs(seg.d_offset) <= 1e-9):
                errors.append(f"degenerate_segment:{seg.segment_id}")
    return len(errors) == 0, errors


def inspect_repo_compiler_anchors(repo_root: str | pathlib.Path) -> dict:
    """Dynamically verify real compiler/surface anchors in the repo checkout."""
    root = pathlib.Path(repo_root)
    targets = [
        "web/tw-buildings/city/bake.mjs",
        "web/tw-buildings/surface-roles.json",
        "engine/surface_catalog.py",
    ]
    found = {}
    for rel in targets:
        p = root / rel
        if p.is_file():
            text = p.read_text(encoding="utf-8", errors="replace")
            found[rel] = {
                "exists": True,
                "lines": len(text.splitlines()),
                "has_04m_literal": "0.4" in text,
            }
        else:
            found[rel] = {"exists": False, "lines": 0, "has_04m_literal": False}
    return {
        "anchors": found,
        "live_extrusion_compiler_supported": False,
        "status": "WAIT_INPUT_NO_LIVE_EXTRUSION_COMPILER",
    }


def map_to_quant_cells(contract: ExtrusionContract, cell_m: float = QUANT_CELL_M) -> dict:
    """Map contract spans/heights to discrete cell counts (WAIT_INPUT for live compiler)."""
    if not math.isfinite(cell_m) or cell_m <= 0.0:
        return {"ok": False, "errors": ["invalid_cell_size"], "status": "FAIL"}
    ok, errs = validate_contract(contract)
    if not ok:
        return {"ok": False, "errors": errs, "status": "FAIL"}
    total_heights = []
    edge_summaries = []
    for ep in contract.edges:
        edge_len = _pt_dist(ep.p0, ep.p1)
        h = sum(s.dh for s in ep.segments)
        total_heights.append(h)
        edge_summaries.append({
            "edge_id": ep.edge_id,
            "length_m": round(edge_len, 4),
            "length_cells_04m": round(edge_len / cell_m, 2),
            "total_height_m": round(h, 4),
            "height_cells_04m": round(h / cell_m, 2),
            "sub_cell_profile_features": any(
                (0.0 < s.dh < cell_m) or (0.0 < abs(s.d_offset) < cell_m) for s in ep.segments
            ),
        })
    return {
        "ok": True,
        "contract_id": contract.contract_id,
        "cell_m": cell_m,
        "max_height_m": round(max(total_heights), 4),
        "edges": edge_summaries,
        "live_compiler_status": "WAIT_INPUT",
    }


def make_example_contracts() -> list[ExtrusionContract]:
    rect = ((0.0, 0.0), (12.0, 0.0), (12.0, 8.0), (0.0, 8.0))
    tower_edges = tuple(
        EdgeProfile(
            f"e{i}", rect[i], rect[(i + 1) % 4],
            (
                ProfileSegment(f"e{i}_base", 4.0, 0.0, "vertical", "podium"),
                ProfileSegment(f"e{i}_shaft", 20.0, 0.0, "vertical", "facade"),
                ProfileSegment(f"e{i}_parapet", 1.2, 0.0, "vertical", "parapet"),
            ),
        )
        for i in range(4)
    )
    podium_edges = tuple(
        EdgeProfile(
            f"p{i}", rect[i], rect[(i + 1) % 4],
            (
                (ProfileSegment(f"p{i}_shop", 4.0, 0.0, "vertical", "storefront"),
                 ProfileSegment(f"p{i}_awn", 0.4, -1.2, "awning", "canopy"),
                 ProfileSegment(f"p{i}_step", 0.0, 2.0, "setback", "terrace"),
                 ProfileSegment(f"p{i}_upper", 8.0, 0.0, "vertical", "facade"))
                if i == 0 else
                (ProfileSegment(f"p{i}_shop", 4.0, 0.0, "vertical", "storefront"),
                 ProfileSegment(f"p{i}_step", 0.0, 1.0, "setback", "terrace"),
                 ProfileSegment(f"p{i}_upper", 8.0, 0.0, "vertical", "facade"))
            ),
        )
        for i in range(4)
    )
    cottage_edges = tuple(
        EdgeProfile(
            f"c{i}", rect[i], rect[(i + 1) % 4],
            (
                (ProfileSegment(f"c{i}_wall", 3.2, 0.0, "vertical", "wall"),
                 ProfileSegment(f"c{i}_roof", 2.4, 3.6, "slope", "roof"))
                if i in (0, 2) else
                (ProfileSegment(f"c{i}_wall", 3.2, 0.0, "vertical", "gable_wall"),)
            ),
        )
        for i in range(4)
    )
    return [
        ExtrusionContract("urban_flat_tower", rect, tower_edges),
        ExtrusionContract("urban_setback_awning", rect, podium_edges),
        ExtrusionContract("rural_sloped_cottage", rect, cottage_edges),
    ]
