"""VW-190: Conservative visibility hierarchy (BVH) and front-to-back frustum test.

Pure CPU draft inspired by CHC spatial hierarchy & front-to-back traversal
(Bittner et al. 2004, DOI 10.1111/j.1467-8659.2004.00793.x).
Engineering extension: handles camera-inside-AABB, near-plane crossing,
negative coordinates, finite validated bounds. The offline wrapper restricts magnitude and vector lengths.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Optional


Vec3 = tuple[float, float, float]


@dataclass(frozen=True)
class AABB:
    min_pt: Vec3
    max_pt: Vec3

    def is_valid(self) -> bool:
        return all(
            math.isfinite(lo) and math.isfinite(hi) and lo <= hi
            for lo, hi in zip(self.min_pt, self.max_pt)
        )

    def center(self) -> Vec3:
        return tuple((lo + hi) * 0.5 for lo, hi in zip(self.min_pt, self.max_pt))  # type: ignore[return-value]

    def contains(self, p: Vec3) -> bool:
        return all(lo <= c <= hi for lo, c, hi in zip(self.min_pt, p, self.max_pt))

    def union(self, other: "AABB") -> "AABB":
        return AABB(
            min_pt=tuple(min(a, b) for a, b in zip(self.min_pt, other.min_pt)),  # type: ignore[arg-type]
            max_pt=tuple(max(a, b) for a, b in zip(self.max_pt, other.max_pt)),  # type: ignore[arg-type]
        )

    def distance_sq_to(self, p: Vec3) -> float:
        d2 = 0.0
        for lo, c, hi in zip(self.min_pt, p, self.max_pt):
            if c < lo:
                d = lo - c
            elif c > hi:
                d = c - hi
            else:
                d = 0.0
            d2 += d * d
        return d2


@dataclass(frozen=True)
class SceneItem:
    item_id: str
    owner_id: str
    bounds: AABB
    is_dynamic: bool = False


@dataclass(frozen=True)
class BVHNode:
    bounds: AABB
    items: tuple[SceneItem, ...] = ()
    left: Optional["BVHNode"] = None
    right: Optional["BVHNode"] = None


@dataclass(frozen=True)
class Plane:
    # Inside/visible half-space: dot(normal, p) + d >= 0
    normal: Vec3
    d: float

    def max_corner_distance(self, box: AABB) -> float:
        nx, ny, nz = self.normal
        px = box.max_pt[0] if nx >= 0.0 else box.min_pt[0]
        py = box.max_pt[1] if ny >= 0.0 else box.min_pt[1]
        pz = box.max_pt[2] if nz >= 0.0 else box.min_pt[2]
        t0, t1, t2, t3 = nx * px, ny * py, nz * pz, self.d
        est = math.fsum((t0, t1, t2, t3))
        scale = max(abs(t0), abs(t1), abs(t2), abs(t3), 1.0)
        # Exact Fraction fallback when catastrophic cancellation could flip the sign
        if abs(est) <= scale * 1e-11:
            exact = (
                Fraction(nx) * Fraction(px)
                + Fraction(ny) * Fraction(py)
                + Fraction(nz) * Fraction(pz)
                + Fraction(self.d)
            )
            return float(exact)
        return est


def build_bvh(items: list[SceneItem], leaf_size: int = 4) -> Optional[BVHNode]:
    if not items:
        return None
    for it in items:
        if not it.bounds.is_valid():
            raise ValueError(f"invalid_bounds:{it.item_id}")
    if len(items) <= leaf_size:
        b = items[0].bounds
        for it in items[1:]:
            b = b.union(it.bounds)
        return BVHNode(bounds=b, items=tuple(sorted(items, key=lambda x: x.item_id)))
    centers = [it.bounds.center() for it in items]
    spans = [max(c[a] for c in centers) - min(c[a] for c in centers) for a in range(3)]
    axis = max(range(3), key=lambda a: spans[a])
    ordered = sorted(items, key=lambda it: (it.bounds.center()[axis], it.item_id))
    mid = len(ordered) // 2
    left = build_bvh(ordered[:mid], leaf_size)
    right = build_bvh(ordered[mid:], leaf_size)
    assert left is not None and right is not None
    return BVHNode(bounds=left.bounds.union(right.bounds), left=left, right=right)


def box_visible_in_frustum(box: AABB, cam_pos: Vec3, planes: tuple[Plane, ...]) -> bool:
    """Conservative AABB-vs-frustum test (never culls invalid/non-finite/cam-inside)."""
    if not box.is_valid():
        return True
    if box.contains(cam_pos):
        return True
    for p in planes:
        if not (all(math.isfinite(x) for x in p.normal) and math.isfinite(p.d)):
            return True
        if p.max_corner_distance(box) < 0.0:
            return False
    return True


def traverse_front_to_back(
    root: Optional[BVHNode], cam_pos: Vec3, planes: tuple[Plane, ...]
) -> list[SceneItem]:
    if root is None:
        return []
    out: list[SceneItem] = []
    stack: list[BVHNode] = [root]
    while stack:
        node = stack.pop()
        if not box_visible_in_frustum(node.bounds, cam_pos, planes):
            continue
        if node.items:
            out.extend(node.items)
        else:
            children = [c for c in (node.left, node.right) if c is not None]
            children.sort(key=lambda c: c.bounds.distance_sq_to(cam_pos), reverse=True)
            stack.extend(children)
    out.sort(key=lambda it: (it.bounds.distance_sq_to(cam_pos), it.item_id))
    return out
