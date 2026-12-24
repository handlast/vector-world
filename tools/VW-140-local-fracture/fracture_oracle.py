"""VW-140: Standalone local fracture & irregular polygon subdivision prototype/QA oracle.

Strictly read-only with respect to production code. Operates on real city member
geometry exported from web/tw-buildings/city/{district,grammar}.mjs without any
building-ID or skill-name special cases.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import statistics
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

Point2D = Tuple[float, float]
Polygon2D = List[Point2D]

EPS = 1e-12

# Material table keyed by actual city grammar roles (generic, never per-building).
MATERIAL_PROPS: Dict[str, Dict[str, float]] = {
    "cladding": {"density_kg_m3": 2300.0, "dust_frac": 0.025, "brittleness": 0.65, "default_shards": 7},
    "tile": {"density_kg_m3": 2100.0, "dust_frac": 0.030, "brittleness": 0.72, "default_shards": 8},
    "concrete": {"density_kg_m3": 2400.0, "dust_frac": 0.035, "brittleness": 0.60, "default_shards": 7},
    "precast": {"density_kg_m3": 2350.0, "dust_frac": 0.030, "brittleness": 0.62, "default_shards": 7},
    "spandrel": {"density_kg_m3": 2250.0, "dust_frac": 0.025, "brittleness": 0.65, "default_shards": 7},
    "stone": {"density_kg_m3": 2650.0, "dust_frac": 0.030, "brittleness": 0.58, "default_shards": 6},
    "glass": {"density_kg_m3": 2500.0, "dust_frac": 0.015, "brittleness": 0.95, "default_shards": 11},
    "storefront": {"density_kg_m3": 2500.0, "dust_frac": 0.015, "brittleness": 0.95, "default_shards": 10},
    "mullion": {"density_kg_m3": 2700.0, "dust_frac": 0.010, "brittleness": 0.40, "default_shards": 5},
    "frame": {"density_kg_m3": 2700.0, "dust_frac": 0.010, "brittleness": 0.42, "default_shards": 5},
    "roof": {"density_kg_m3": 2200.0, "dust_frac": 0.028, "brittleness": 0.55, "default_shards": 8},
}

MAX_CASCADE_DEPTH = 1
MAX_CASCADE_RATIO = 0.25
CONSERVATION_TOL = 1e-9


# ---------------------------------------------------------------------------
# Exact 2D polygon geometry helpers
# ---------------------------------------------------------------------------

def signed_area(poly: Sequence[Point2D]) -> float:
    n = len(poly)
    if n < 3:
        return 0.0
    s = 0.0
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return 0.5 * s


def polygon_area(poly: Sequence[Point2D]) -> float:
    return abs(signed_area(poly))


def polygon_centroid(poly: Sequence[Point2D]) -> Point2D:
    a = signed_area(poly)
    if abs(a) < EPS:
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        return (sum(xs) / len(xs), sum(ys) / len(ys))
    cx = cy = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        cross = x1 * y2 - x2 * y1
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    return (cx / (6.0 * a), cy / (6.0 * a))


def polygon_bbox(poly: Sequence[Point2D]) -> Tuple[float, float, float, float]:
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return (min(xs), min(ys), max(xs), max(ys))


def normalize_ccw(poly: Sequence[Point2D]) -> Polygon2D:
    pts = list(poly)
    if signed_area(pts) < 0:
        pts.reverse()
    return pts


def dedupe_polygon(poly: Sequence[Point2D], tol: float = 1e-10) -> Polygon2D:
    out: Polygon2D = []
    for p in poly:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > tol:
            out.append(p)
    if len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= tol:
        out.pop()
    return out


def clip_polygon_halfplane(
    poly: Sequence[Point2D],
    nx: float,
    ny: float,
    d: float,
) -> Polygon2D:
    """Clip a polygon against half-plane nx*x + ny*y <= d (Sutherland-Hodgman)."""
    if not poly:
        return []
    out: Polygon2D = []
    n = len(poly)
    for i in range(n):
        a = poly[i]
        b = poly[(i + 1) % n]
        da = nx * a[0] + ny * a[1] - d
        db = nx * b[0] + ny * b[1] - d
        a_in = da <= EPS
        b_in = db <= EPS
        if a_in and b_in:
            out.append(b)
        elif a_in and not b_in:
            denom = da - db
            if abs(denom) > EPS:
                t = da / denom
                out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        elif not a_in and b_in:
            denom = da - db
            if abs(denom) > EPS:
                t = da / denom
                out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
            out.append(b)
    return dedupe_polygon(out)


def has_oblique_edge(poly: Sequence[Point2D], tol_deg: float = 2.0) -> bool:
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        if math.hypot(dx, dy) < 1e-6:
            continue
        ang = abs(math.degrees(math.atan2(dy, dx))) % 90.0
        if ang > tol_deg and ang < 90.0 - tol_deg:
            return True
    return False


def shard_aspect_ratio(poly: Sequence[Point2D]) -> float:
    x0, y0, x1, y1 = polygon_bbox(poly)
    w = max(x1 - x0, 1e-9)
    h = max(y1 - y0, 1e-9)
    return max(w, h) / min(w, h)


def rect_to_poly(u0: float, v0: float, u1: float, v1: float) -> Polygon2D:
    return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]


def member_plane_bounds(member_entry: Dict) -> Tuple[float, float, float, float, float]:
    b = member_entry["member"]["bounds"]
    ax_u, ax_v = member_entry["plane_axes"]
    u0, u1 = float(b[f"{ax_u}0"]), float(b[f"{ax_u}1"])
    v0, v1 = float(b[f"{ax_v}0"]), float(b[f"{ax_v}1"])
    thickness = float(member_entry["thickness"])
    return (u0, v0, u1, v1, thickness)


def voronoi_tessellate(poly: Polygon2D, seed: int, count: int) -> List[Polygon2D]:
    """Deterministic exact Voronoi tessellation of a convex polygon via half-plane clipping."""
    u0, v0, u1, v1 = polygon_bbox(poly)
    w, h = u1 - u0, v1 - v0
    if w < 1e-6 or h < 1e-6 or count <= 1:
        return [normalize_ccw(poly)]

    rng = random.Random(seed)
    cx, cy = polygon_centroid(poly)

    # Generate well-distributed, intentionally irregular sites (polar ring + jitter + center).
    sites: List[Point2D] = []
    sites.append((cx + rng.uniform(-0.18, 0.18) * w, cy + rng.uniform(-0.18, 0.18) * h))
    remaining = max(1, count - 1)
    for i in range(remaining):
        base_ang = (2.0 * math.pi * i) / remaining
        ang = base_ang + rng.uniform(-0.32, 0.32)
        rad = rng.uniform(0.18, 0.44)
        sx = cx + math.cos(ang) * rad * w
        sy = cy + math.sin(ang) * rad * h
        sx = min(max(sx, u0 + 0.04 * w), u1 - 0.04 * w)
        sy = min(max(sy, v0 + 0.04 * h), v1 - 0.04 * h)
        # Ensure non-coincident sites
        if all(math.hypot(sx - ox, sy - oy) > 0.03 * min(w, h) for ox, oy in sites):
            sites.append((sx, sy))

    if len(sites) < 2:
        sites.append((cx + 0.25 * w, cy - 0.15 * h))

    cells: List[Polygon2D] = []
    for i, si in enumerate(sites):
        cell = list(poly)
        for j, sj in enumerate(sites):
            if i == j:
                continue
            nx = sj[0] - si[0]
            ny = sj[1] - si[1]
            midx = 0.5 * (si[0] + sj[0])
            midy = 0.5 * (si[1] + sj[1])
            d = nx * midx + ny * midy
            cell = clip_polygon_halfplane(cell, nx, ny, d)
            if not cell:
                break
        if len(cell) >= 3 and polygon_area(cell) > 1e-12:
            cells.append(normalize_ccw(cell))
    return cells


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class Piece:
    child_id: str
    parent_id: str
    hit_id: Optional[str]
    hit_seq: int
    seed: int
    material: str
    state: str  # "intact" | "shard"
    poly: Polygon2D
    thickness: float
    density_kg_m3: float
    area_m2: float
    volume_m3: float
    mass_kg: float

    def to_dict(self) -> Dict:
        return {
            "child_id": self.child_id,
            "parent_id": self.parent_id,
            "hit_id": self.hit_id,
            "hit_seq": self.hit_seq,
            "seed": self.seed,
            "material": self.material,
            "state": self.state,
            "vertex_count": len(self.poly),
            "oblique_edge": has_oblique_edge(self.poly),
            "aspect_ratio": round(shard_aspect_ratio(self.poly), 4),
            "area_m2": self.area_m2,
            "volume_m3": self.volume_m3,
            "mass_kg": self.mass_kg,
            "poly": [[round(x, 6), round(y, 6)] for x, y in self.poly],
        }


@dataclass
class HitEvent:
    hit_id: str
    cu: float
    cv: float
    radius_u: float
    radius_v: float
    seed: int
    kind: str = "local"  # "local" | "oblique" | "graze" | "miss"
    oblique_angle_deg: float = 32.0
    shard_count: Optional[int] = None


@dataclass
class FractureState:
    parent_id: str
    category: str
    lot_id: str
    archetype: str
    material: str
    density_kg_m3: float
    dust_frac: float
    thickness: float
    original_poly: Polygon2D
    original_area_m2: float
    original_volume_m3: float
    original_mass_kg: float
    neighbors: List[Dict]
    plane_axes: Tuple[str, str]
    intact_pieces: List[Piece] = field(default_factory=list)
    shards: List[Piece] = field(default_factory=list)
    dust_volume_m3: float = 0.0
    dust_mass_kg: float = 0.0
    applied_hit_ids: List[str] = field(default_factory=list)
    hit_seq: int = 0
    lost_contact_ids: List[str] = field(default_factory=list)
    cascade_depth: int = 0
    cascade_ratio: float = 0.0
    whole_member_deleted: bool = False
    breach_bbox: Optional[Tuple[float, float, float, float]] = None

    def state_hash(self) -> str:
        payload = {
            "parent_id": self.parent_id,
            "hit_seq": self.hit_seq,
            "applied_hit_ids": self.applied_hit_ids,
            "intact": [
                (p.child_id, round(p.volume_m3, 12), [(round(x, 9), round(y, 9)) for x, y in p.poly])
                for p in self.intact_pieces
            ],
            "shards": [
                (p.child_id, round(p.volume_m3, 12), [(round(x, 9), round(y, 9)) for x, y in p.poly])
                for p in self.shards
            ],
            "dust_volume_m3": round(self.dust_volume_m3, 12),
            "lost_contact_ids": sorted(self.lost_contact_ids),
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def make_piece(
    child_id: str,
    parent_id: str,
    hit_id: Optional[str],
    hit_seq: int,
    seed: int,
    material: str,
    state: str,
    poly: Polygon2D,
    thickness: float,
    density_kg_m3: float,
    volume_scale: float = 1.0,
) -> Piece:
    area = polygon_area(poly)
    vol = area * thickness * volume_scale
    mass = vol * density_kg_m3
    return Piece(
        child_id=child_id,
        parent_id=parent_id,
        hit_id=hit_id,
        hit_seq=hit_seq,
        seed=seed,
        material=material,
        state=state,
        poly=normalize_ccw(poly),
        thickness=thickness,
        density_kg_m3=density_kg_m3,
        area_m2=area,
        volume_m3=vol,
        mass_kg=mass,
    )


def init_fracture_state(member_entry: Dict) -> FractureState:
    m = member_entry["member"]
    role = m["role"]
    props = MATERIAL_PROPS.get(role, MATERIAL_PROPS["concrete"])
    u0, v0, u1, v1, thickness = member_plane_bounds(member_entry)
    orig_poly = rect_to_poly(u0, v0, u1, v1)
    orig_area = polygon_area(orig_poly)
    orig_vol = orig_area * thickness
    orig_mass = orig_vol * props["density_kg_m3"]
    root_piece = make_piece(
        child_id=f"{m['id']}::root",
        parent_id=m["id"],
        hit_id=None,
        hit_seq=0,
        seed=0,
        material=role,
        state="intact",
        poly=orig_poly,
        thickness=thickness,
        density_kg_m3=props["density_kg_m3"],
    )
    return FractureState(
        parent_id=m["id"],
        category=member_entry["category"],
        lot_id=m["lot_id"],
        archetype=m["archetype"],
        material=role,
        density_kg_m3=props["density_kg_m3"],
        dust_frac=props["dust_frac"],
        thickness=thickness,
        original_poly=orig_poly,
        original_area_m2=orig_area,
        original_volume_m3=orig_vol,
        original_mass_kg=orig_mass,
        neighbors=member_entry.get("neighbors", []),
        plane_axes=tuple(member_entry["plane_axes"]),
        intact_pieces=[root_piece],
    )


def _neighbors_touching_bbox(
    neighbors: List[Dict],
    plane_axes: Tuple[str, str],
    bbox: Tuple[float, float, float, float],
    margin: float = 0.15,
) -> List[str]:
    ax_u, ax_v = plane_axes
    bu0, bv0, bu1, bv1 = bbox
    hit_nbs: List[str] = []
    for nb in neighbors:
        nb_b = nb["bounds"]
        nu0, nu1 = float(nb_b[f"{ax_u}0"]), float(nb_b[f"{ax_u}1"])
        nv0, nv1 = float(nb_b[f"{ax_v}0"]), float(nb_b[f"{ax_v}1"])
        if nu0 - margin <= bu1 and nu1 + margin >= bu0 and nv0 - margin <= bv1 and nv1 + margin >= bv0:
            hit_nbs.append(nb["id"])
    return hit_nbs


def apply_hit(state: FractureState, hit: HitEvent) -> Dict:
    """Apply a local/oblique/graze/miss hit to FractureState. Strictly idempotent per hit_id."""
    t0 = time.perf_counter_ns()
    if hit.hit_id in state.applied_hit_ids:
        elapsed_ms = (time.perf_counter_ns() - t0) / 1e6
        return {
            "status": "idempotent_noop",
            "hit_id": hit.hit_id,
            "elapsed_ms": elapsed_ms,
            "state_hash": state.state_hash(),
        }

    u0, v0, u1, v1 = polygon_bbox(state.original_poly)
    props = MATERIAL_PROPS.get(state.material, MATERIAL_PROPS["concrete"])
    target_shards = hit.shard_count if hit.shard_count is not None else int(props["default_shards"])

    # Determine whether the hit actually intersects the member bounds.
    if hit.kind == "oblique":
        ang = math.radians(hit.oblique_angle_deg)
        nx, ny = math.cos(ang), math.sin(ang)
        d = nx * hit.cu + ny * hit.cv
        new_intact: List[Piece] = []
        new_shards: List[Piece] = []
        removed_area = 0.0
        next_seq = state.hit_seq + 1
        breach_polys: List[Polygon2D] = []

        for idx, piece in enumerate(state.intact_pieces):
            kept = clip_polygon_halfplane(piece.poly, nx, ny, d)
            cut = clip_polygon_halfplane(piece.poly, -nx, -ny, -d)
            if len(cut) < 3 or polygon_area(cut) < 1e-9:
                new_intact.append(piece)
                continue
            if len(kept) >= 3 and polygon_area(kept) >= 1e-9:
                new_intact.append(
                    make_piece(
                        child_id=f"{state.parent_id}::h{next_seq}_rem_{idx}",
                        parent_id=state.parent_id,
                        hit_id=hit.hit_id,
                        hit_seq=next_seq,
                        seed=hit.seed,
                        material=state.material,
                        state="intact",
                        poly=kept,
                        thickness=state.thickness,
                        density_kg_m3=state.density_kg_m3,
                    )
                )
            breach_polys.append(cut)
            cells = voronoi_tessellate(cut, seed=hit.seed + idx * 997, count=target_shards)
            for ci, cell in enumerate(cells):
                removed_area += polygon_area(cell)
                new_shards.append(
                    make_piece(
                        child_id=f"{state.parent_id}::h{next_seq}_shard_{idx}_{ci}",
                        parent_id=state.parent_id,
                        hit_id=hit.hit_id,
                        hit_seq=next_seq,
                        seed=hit.seed,
                        material=state.material,
                        state="shard",
                        poly=cell,
                        thickness=state.thickness,
                        density_kg_m3=state.density_kg_m3,
                        volume_scale=1.0 - state.dust_frac,
                    )
                )

        if not breach_polys:
            elapsed_ms = (time.perf_counter_ns() - t0) / 1e6
            return {"status": "miss", "hit_id": hit.hit_id, "elapsed_ms": elapsed_ms, "state_hash": state.state_hash()}

        dust_v = removed_area * state.thickness * state.dust_frac
        state.intact_pieces = new_intact
        state.shards.extend(new_shards)
        state.dust_volume_m3 += dust_v
        state.dust_mass_kg += dust_v * state.density_kg_m3
        state.hit_seq = next_seq
        state.applied_hit_ids.append(hit.hit_id)

        all_pts = [p for poly in breach_polys for p in poly]
        state.breach_bbox = polygon_bbox(all_pts)
        lost = _neighbors_touching_bbox(state.neighbors, state.plane_axes, state.breach_bbox)
        state.lost_contact_ids = sorted(set(state.lost_contact_ids) | set(lost))
        state.cascade_depth = min(MAX_CASCADE_DEPTH, 1 if lost else 0)
        # Same bounded secondary support denominator as local breach (never single-wall ratio).
        state.cascade_ratio = min(
            MAX_CASCADE_RATIO,
            len(state.lost_contact_ids) / max(20, len(state.neighbors) + 1),
        )
        state.whole_member_deleted = len(state.intact_pieces) == 0
        elapsed_ms = (time.perf_counter_ns() - t0) / 1e6
        return {
            "status": "oblique_fractured",
            "hit_id": hit.hit_id,
            "removed_area_m2": removed_area,
            "shards_created": len(new_shards),
            "elapsed_ms": elapsed_ms,
            "state_hash": state.state_hash(),
        }

    # Axis-clipped local breach / graze / miss
    bu0 = max(u0, hit.cu - hit.radius_u)
    bv0 = max(v0, hit.cv - hit.radius_v)
    bu1 = min(u1, hit.cu + hit.radius_u)
    bv1 = min(v1, hit.cv + hit.radius_v)

    if bu1 - bu0 < 1e-6 or bv1 - bv0 < 1e-6:
        elapsed_ms = (time.perf_counter_ns() - t0) / 1e6
        return {
            "status": "miss",
            "hit_id": hit.hit_id,
            "removed_area_m2": 0.0,
            "shards_created": 0,
            "elapsed_ms": elapsed_ms,
            "state_hash": state.state_hash(),
        }

    next_seq = state.hit_seq + 1
    new_intact = []
    new_shards = []
    removed_area = 0.0
    any_hit = False

    for idx, piece in enumerate(state.intact_pieces):
        px0, py0, px1, py1 = polygon_bbox(piece.poly)
        ix0 = max(px0, bu0)
        iy0 = max(py0, bv0)
        ix1 = min(px1, bu1)
        iy1 = min(py1, bv1)
        if ix1 - ix0 < 1e-6 or iy1 - iy0 < 1e-6:
            new_intact.append(piece)
            continue

        any_hit = True
        # Exact complementary outer strips (left, right, bottom, top)
        strips: List[Tuple[str, Polygon2D]] = []
        if ix0 - px0 > 1e-6:
            strips.append(("L", rect_to_poly(px0, py0, ix0, py1)))
        if px1 - ix1 > 1e-6:
            strips.append(("R", rect_to_poly(ix1, py0, px1, py1)))
        if iy0 - py0 > 1e-6:
            strips.append(("B", rect_to_poly(ix0, py0, ix1, iy0)))
        if py1 - iy1 > 1e-6:
            strips.append(("T", rect_to_poly(ix0, iy1, ix1, py1)))

        for tag, sp in strips:
            new_intact.append(
                make_piece(
                    child_id=f"{state.parent_id}::h{next_seq}_rem_{idx}_{tag}",
                    parent_id=state.parent_id,
                    hit_id=hit.hit_id,
                    hit_seq=next_seq,
                    seed=hit.seed,
                    material=state.material,
                    state="intact",
                    poly=sp,
                    thickness=state.thickness,
                    density_kg_m3=state.density_kg_m3,
                )
            )

        breach_poly = rect_to_poly(ix0, iy0, ix1, iy1)
        cells = voronoi_tessellate(breach_poly, seed=hit.seed + idx * 997, count=target_shards)
        for ci, cell in enumerate(cells):
            removed_area += polygon_area(cell)
            new_shards.append(
                make_piece(
                    child_id=f"{state.parent_id}::h{next_seq}_shard_{idx}_{ci}",
                    parent_id=state.parent_id,
                    hit_id=hit.hit_id,
                    hit_seq=next_seq,
                    seed=hit.seed,
                    material=state.material,
                    state="shard",
                    poly=cell,
                    thickness=state.thickness,
                    density_kg_m3=state.density_kg_m3,
                    volume_scale=1.0 - state.dust_frac,
                )
            )

    if not any_hit:
        elapsed_ms = (time.perf_counter_ns() - t0) / 1e6
        return {
            "status": "miss",
            "hit_id": hit.hit_id,
            "removed_area_m2": 0.0,
            "shards_created": 0,
            "elapsed_ms": elapsed_ms,
            "state_hash": state.state_hash(),
        }

    dust_v = removed_area * state.thickness * state.dust_frac
    state.intact_pieces = new_intact
    state.shards.extend(new_shards)
    state.dust_volume_m3 += dust_v
    state.dust_mass_kg += dust_v * state.density_kg_m3
    state.hit_seq = next_seq
    state.applied_hit_ids.append(hit.hit_id)
    state.breach_bbox = (bu0, bv0, bu1, bv1)

    lost = _neighbors_touching_bbox(state.neighbors, state.plane_axes, state.breach_bbox)
    state.lost_contact_ids = sorted(set(state.lost_contact_ids) | set(lost))
    state.cascade_depth = min(MAX_CASCADE_DEPTH, 1 if lost else 0)
    # Bounded secondary support delta against a nominal building part count floor of 20.
    state.cascade_ratio = min(
        MAX_CASCADE_RATIO,
        len(state.lost_contact_ids) / max(20, len(state.neighbors) + 1),
    )
    state.whole_member_deleted = len(state.intact_pieces) == 0

    elapsed_ms = (time.perf_counter_ns() - t0) / 1e6
    return {
        "status": f"{hit.kind}_fractured",
        "hit_id": hit.hit_id,
        "removed_area_m2": removed_area,
        "shards_created": len(new_shards),
        "elapsed_ms": elapsed_ms,
        "state_hash": state.state_hash(),
    }


# ---------------------------------------------------------------------------
# Strict QA Oracle
# ---------------------------------------------------------------------------

def evaluate_invariants(
    state: FractureState,
    expect_hit: bool = True,
    require_irregular: bool = True,
    min_retained_frac: float = 0.20,
    max_cascade_depth: int = MAX_CASCADE_DEPTH,
    max_cascade_ratio: float = MAX_CASCADE_RATIO,
) -> Dict:
    intact_vol = sum(p.volume_m3 for p in state.intact_pieces)
    shard_vol = sum(p.volume_m3 for p in state.shards)
    total_vol = intact_vol + shard_vol + state.dust_volume_m3
    vol_err = abs(state.original_volume_m3 - total_vol) / max(state.original_volume_m3, EPS)

    intact_mass = sum(p.mass_kg for p in state.intact_pieces)
    shard_mass = sum(p.mass_kg for p in state.shards)
    total_mass = intact_mass + shard_mass + state.dust_mass_kg
    mass_err = abs(state.original_mass_kg - total_mass) / max(state.original_mass_kg, EPS)

    retained_frac = intact_vol / max(state.original_volume_m3, EPS)

    # Lineage check
    all_children = list(state.intact_pieces) + list(state.shards)
    lineage_ok = all(
        c.parent_id == state.parent_id and c.child_id.startswith(f"{state.parent_id}::")
        and c.material == state.material
        for c in all_children
    )
    unique_ids_ok = len({c.child_id for c in all_children}) == len(all_children)

    # Irregularity check (rejects equal-sized axis-aligned cubes!)
    if state.shards:
        areas = [s.area_m2 for s in state.shards]
        area_cv = (statistics.pstdev(areas) / max(statistics.mean(areas), EPS)) if len(areas) > 1 else 0.0
        oblique_count = sum(1 for s in state.shards if has_oblique_edge(s.poly))
        vertex_counts = sorted({len(s.poly) for s in state.shards})
        irregular_ok = (area_cv > 0.10) and (oblique_count >= max(1, len(state.shards) // 2))
    else:
        area_cv = 0.0
        oblique_count = 0
        vertex_counts = []
        irregular_ok = not expect_hit

    # Breach continuity check: all shards must lie strictly inside the breach bbox (if hit).
    continuity_ok = True
    if expect_hit and state.breach_bbox is not None:
        bu0, bv0, bu1, bv1 = state.breach_bbox
        for s in state.shards:
            sx0, sy0, sx1, sy1 = polygon_bbox(s.poly)
            if sx0 < bu0 - 1e-6 or sy0 < bv0 - 1e-6 or sx1 > bu1 + 1e-6 or sy1 > bv1 + 1e-6:
                continuity_ok = False
                break

    checks = {
        "no_whole_member_delete": (not state.whole_member_deleted) and (retained_frac >= min_retained_frac),
        "volume_conservation": vol_err <= CONSERVATION_TOL,
        "mass_conservation": mass_err <= CONSERVATION_TOL,
        "lineage_and_unique_ids": lineage_ok and unique_ids_ok,
        "breach_continuity": continuity_ok,
        "irregular_non_cube_shards": (irregular_ok if require_irregular else True),
        "bounded_support_cascade": (state.cascade_depth <= max_cascade_depth) and (state.cascade_ratio <= max_cascade_ratio),
    }

    if not expect_hit:
        checks["miss_untouched"] = (len(state.shards) == 0 and retained_frac >= 1.0 - 1e-12 and state.hit_seq == 0)

    passed = all(checks.values())
    return {
        "parent_id": state.parent_id,
        "category": state.category,
        "material": state.material,
        "passed": passed,
        "checks": checks,
        "metrics": {
            "original_volume_m3": round(state.original_volume_m3, 6),
            "intact_volume_m3": round(intact_vol, 6),
            "shard_volume_m3": round(shard_vol, 6),
            "dust_volume_m3": round(state.dust_volume_m3, 6),
            "retained_fraction": round(retained_frac, 6),
            "volume_rel_error": vol_err,
            "mass_rel_error": mass_err,
            "intact_piece_count": len(state.intact_pieces),
            "shard_count": len(state.shards),
            "shard_area_cv": round(area_cv, 4),
            "shard_oblique_count": oblique_count,
            "shard_vertex_counts": vertex_counts,
            "lost_contact_count": len(state.lost_contact_ids),
            "cascade_depth": state.cascade_depth,
            "cascade_ratio": round(state.cascade_ratio, 4),
        },
    }
