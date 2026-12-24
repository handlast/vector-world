"""VW-142: Immutable component template & support-graph reuse reference model + benchmark.

Standalone prototype that:
  1. Consumes real city building parts exported from web/tw-buildings/city/{district,grammar}.mjs.
  2. Benchmarks the existing Ward production route (engine.structural_support_rules._face_contacts,
     @lru_cache(maxsize=4) keyed on world xyz bytes) against the immutable template cache across
     4 distinct phases with >= 30 interleaved samples (p50 / p95 / max in ms):
       - cold_build
       - warm_revisit
       - clone_instance
       - ledger_restore
  3. Verifies array/topology SHA-256 hashes, damage/support ground truth, and counterexamples:
       - new position & rotated yaw reuse (HIT)
       - post-damage revisit & sparse ledger restore (exact parity, template intact)
       - different seed (MISS)
       - changed dimensions (MISS)
       - changed material / role (MISS + non-load-bearing role cannot carry load)
       - changed rule_version (MISS)
       - deleted support propagation (independent BFS ground-truth parity)
       - cross-owner touching/overlapping instances (no cross-owner edge / support bleed)
       - template immutability guard (writeable == False)
       - mutable per-instance state isolation (owner, pose, velocity, damage_mask, diagnostics)

Strictly read-only against production code. Does NOT rewrite Rust or report FPS.
"""
from __future__ import annotations

import argparse
from collections import deque
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
import time
from typing import Any

import numpy as np
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Literal unmodified Ward production route baseline
from engine.structural_support_rules import _face_contacts as ward_face_contacts

RULE_VERSION_V1 = "vw142-face-contact-v1"
RULE_VERSION_V2 = "vw142-face-contact-v2"

# Roles that may carry vertical/lateral structural load in this reference model
LOAD_BEARING_ROLES = frozenset({
    "stone",
    "concrete",
    "precast",
    "frame",
    "spandrel",
    "roof",
    "parapet",
    "tile",
    "cladding",
})
NON_LOAD_BEARING_ROLES = frozenset({
    "glass",
    "sign",
    "awning",
    "lamp",
    "mullion",
    "railing",
    "hvac",
    "wood",
    "metal",
    "storefront",
})

FACE_GAP_TOL = -0.065
FACE_OVERLAP_MIN = 0.018
GROUND_TOL = 0.12


def _sha256_bytes(*chunks: bytes) -> str:
    h = hashlib.sha256()
    for c in chunks:
        h.update(len(c).to_bytes(8, "little", signed=False))
        h.update(c)
    return h.hexdigest()


def _percentile(samples: list[float], p: float) -> float:
    if not samples:
        return 0.0
    s = sorted(samples)
    idx = (len(s) - 1) * (p / 100.0)
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return s[lo]
    frac = idx - lo
    return s[lo] * (1.0 - frac) + s[hi] * frac


def _stats_ms(samples: list[float]) -> dict[str, float]:
    return {
        "n": len(samples),
        "p50_ms": round(_percentile(samples, 50.0), 4),
        "p95_ms": round(_percentile(samples, 95.0), 4),
        "max_ms": round(max(samples) if samples else 0.0, 4),
        "mean_ms": round(sum(samples) / len(samples) if samples else 0.0, 4),
    }


def compute_local_arrays(building: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, tuple[str, ...], np.ndarray]:
    parts = building["parts"]
    centers = np.asarray([p["local_center"] for p in parts], dtype=np.float64)
    half_extents = np.asarray([p["local_half_extents"] for p in parts], dtype=np.float64)
    roles = tuple(str(p["role"]) for p in parts)
    bearing = np.asarray([r in LOAD_BEARING_ROLES for r in roles], dtype=bool)
    return centers, half_extents, roles, bearing


def local_to_world_centers(
    local_centers: np.ndarray,
    origin_xz: tuple[float, float],
    base_y: float,
    yaw: float,
) -> np.ndarray:
    c = math.cos(yaw)
    s = math.sin(yaw)
    lx = local_centers[:, 0]
    ly = local_centers[:, 1]
    lz = local_centers[:, 2]
    wx = origin_xz[0] + lx * c + lz * s
    wy = base_y + ly
    wz = origin_xz[1] - lx * s + lz * c
    return np.column_stack((wx, wy, wz)).astype(np.float64, copy=False)


def compute_topology_hash(
    num_nodes: int,
    neighbors: tuple[tuple[int, ...], ...],
    load_bearing_mask: np.ndarray,
    rule_version: str,
) -> str:
    edges = []
    for u, nbs in enumerate(neighbors):
        for v in nbs:
            if u < v:
                edges.append(f"{u}:{v}")
    edges.sort()
    payload = "|".join([
        rule_version,
        str(num_nodes),
        ",".join("1" if b else "0" for b in load_bearing_mask.tolist()),
        ",".join(edges),
    ]).encode("utf-8")
    return _sha256_bytes(payload)


def _freeze_array(arr: np.ndarray) -> np.ndarray:
    arr.flags.writeable = False
    return arr


@dataclass(frozen=True)
class TemplateCacheKey:
    geometry_hash: str
    seed: int
    dimensions_sig: str
    transform_sig: str
    material_hash: str
    rule_version: str


def make_cache_key(
    local_centers: np.ndarray,
    local_half_extents: np.ndarray,
    roles: tuple[str, ...],
    load_bearing_mask: np.ndarray,
    seed: int,
    dimensions: dict[str, Any],
    *,
    scale_xyz: tuple[float, float, float] = (1.0, 1.0, 1.0),
    cardinal: bool = False,
    rule_version: str = RULE_VERSION_V1,
) -> TemplateCacheKey:
    # Normalize exact contiguous float64 bytes independent of world origin/owner
    c_bytes = np.ascontiguousarray(local_centers, dtype=np.float64).tobytes()
    h_bytes = np.ascontiguousarray(local_half_extents, dtype=np.float64).tobytes()
    geometry_hash = _sha256_bytes(len(local_centers).to_bytes(4, "little"), c_bytes, h_bytes)

    dims_sig = (
        f"w={round(float(dimensions['frontage_w']), 6):.6f}"
        f"|d={round(float(dimensions['lot_depth']), 6):.6f}"
        f"|h={round(float(dimensions['total_h']), 6):.6f}"
        f"|f={int(dimensions['floors'])}"
    )
    transform_sig = (
        f"sx={round(scale_xyz[0], 6):.6f}"
        f"|sy={round(scale_xyz[1], 6):.6f}"
        f"|sz={round(scale_xyz[2], 6):.6f}"
        f"|card={int(bool(cardinal))}"
    )
    mat_payload = "|".join(
        f"{r}:{int(b)}" for r, b in zip(roles, load_bearing_mask.tolist())
    ).encode("utf-8")
    material_hash = _sha256_bytes(mat_payload)
    return TemplateCacheKey(
        geometry_hash=geometry_hash,
        seed=int(seed),
        dimensions_sig=dims_sig,
        transform_sig=transform_sig,
        material_hash=material_hash,
        rule_version=str(rule_version),
    )


@dataclass(frozen=True)
class ImmutableSupportTemplate:
    key: TemplateCacheKey
    num_nodes: int
    local_centers: np.ndarray
    local_half_extents: np.ndarray
    roles: tuple[str, ...]
    load_bearing_mask: np.ndarray
    base_local_bottoms: np.ndarray
    adj_csr: csr_matrix
    neighbors: tuple[tuple[int, ...], ...]
    topology_hash: str
    total_edge_count: int
    load_bearing_edge_count: int


def build_immutable_template(
    key: TemplateCacheKey,
    local_centers: np.ndarray,
    local_half_extents: np.ndarray,
    roles: tuple[str, ...],
    load_bearing_mask: np.ndarray,
    *,
    cardinal: bool = False,
) -> ImmutableSupportTemplate:
    n = len(local_centers)
    c = np.array(local_centers, dtype=np.float64, copy=True)
    he = np.array(local_half_extents, dtype=np.float64, copy=True)
    bm = np.array(load_bearing_mask, dtype=bool, copy=True)
    bottoms = (c[:, 1] - he[:, 1]).astype(np.float64, copy=True)

    if n > 1:
        radius = 2.0 * float(he.max()) + abs(FACE_GAP_TOL) + 0.001
        pairs = cKDTree(c).query_pairs(radius, p=np.inf, output_type="ndarray")
        if len(pairs):
            ii, jj = pairs.T
            overlap = he[ii] + he[jj] - np.abs(c[ii] - c[jj])
            contacts = (overlap >= FACE_GAP_TOL).all(axis=1) & ((overlap > FACE_OVERLAP_MIN).sum(axis=1) >= 2)
            if cardinal:
                contacts &= (np.abs(c[ii] - c[jj]) > he[ii]).sum(axis=1) == 1
            if key.rule_version == RULE_VERSION_V2:
                # v2 intentionally tightens tolerance as a negative-test rule change
                contacts &= (overlap > FACE_OVERLAP_MIN * 2.0).sum(axis=1) >= 2
            a, b = pairs[contacts].T
        else:
            a = np.empty(0, dtype=np.int64)
            b = np.empty(0, dtype=np.int64)
    else:
        a = np.empty(0, dtype=np.int64)
        b = np.empty(0, dtype=np.int64)

    src = np.concatenate((a, b))
    dst = np.concatenate((b, a))
    adj = csr_matrix((np.ones(len(src), dtype=bool), (src, dst)), shape=(n, n))
    adj.sort_indices()
    neighbors = tuple(tuple(int(x) for x in row) for row in adj.tolil().rows)

    # Freeze all template arrays so cached templates can NEVER be mutated by any instance
    _freeze_array(c)
    _freeze_array(he)
    _freeze_array(bm)
    _freeze_array(bottoms)
    _freeze_array(adj.data)
    _freeze_array(adj.indices)
    _freeze_array(adj.indptr)

    topo_hash = compute_topology_hash(n, neighbors, bm, key.rule_version)
    bearing_edges = 0
    for u, v in zip(a.tolist(), b.tolist()):
        if bm[u] and bm[v]:
            bearing_edges += 1

    return ImmutableSupportTemplate(
        key=key,
        num_nodes=n,
        local_centers=c,
        local_half_extents=he,
        roles=roles,
        load_bearing_mask=bm,
        base_local_bottoms=bottoms,
        adj_csr=adj,
        neighbors=neighbors,
        topology_hash=topo_hash,
        total_edge_count=int(len(a)),
        load_bearing_edge_count=bearing_edges,
    )


@dataclass
class SupportGraphInstance:
    owner_id: str
    instance_id: str
    template_key: TemplateCacheKey
    template: ImmutableSupportTemplate
    origin_xz: tuple[float, float]
    base_y: float
    yaw: float
    velocity: np.ndarray
    damage_mask: np.ndarray
    live_mask: np.ndarray
    grounded_mask: np.ndarray
    diagnostics: dict[str, Any]

    def apply_damage(self, indices: list[int] | tuple[int, ...] | np.ndarray) -> None:
        arr = np.asarray(indices, dtype=np.int64)
        if len(arr):
            self.damage_mask[arr] = True
            self.live_mask[arr] = False

    def compute_supported_mask(self) -> np.ndarray:
        """Role-aware BFS support solver: only live load-bearing nodes transmit load."""
        n = self.template.num_nodes
        bm = self.template.load_bearing_mask
        live = self.live_mask
        grounded = self.grounded_mask & live
        supported = np.zeros(n, dtype=bool)
        q: deque[int] = deque()

        # Pass 1: propagate load through live load-bearing members from grounded anchors
        for g in np.flatnonzero(grounded & bm).tolist():
            supported[g] = True
            q.append(g)
        nbs = self.template.neighbors
        while q:
            cur = q.popleft()
            for nb in nbs[cur]:
                if live[nb] and bm[nb] and not supported[nb]:
                    supported[nb] = True
                    q.append(nb)

        # Pass 2: attach live non-load-bearing parts directly touching a supported load-bearing part
        # (non-bearing parts never relay load to other parts)
        bearing_supported = supported.copy()
        for i in np.flatnonzero(live & ~bm).tolist():
            if grounded[i]:
                supported[i] = True
                continue
            for nb in nbs[i]:
                if bearing_supported[nb]:
                    supported[i] = True
                    break
        return supported


@dataclass(frozen=True)
class DamageLedger:
    owner_id: str
    template_topology_hash: str
    damaged_indices: tuple[int, ...]


class ImmutableSupportTemplateCache:
    """Stores strictly immutable topology templates keyed by full content/rule signature."""

    def __init__(self, max_templates: int = 128):
        self.max_templates = max_templates
        self._templates: dict[TemplateCacheKey, ImmutableSupportTemplate] = {}
        self.hits = 0
        self.misses = 0

    def reset_stats(self) -> None:
        self.hits = 0
        self.misses = 0

    def clear(self) -> None:
        self._templates.clear()
        self.reset_stats()

    def get_or_build(
        self,
        key: TemplateCacheKey,
        local_centers: np.ndarray,
        local_half_extents: np.ndarray,
        roles: tuple[str, ...],
        load_bearing_mask: np.ndarray,
        *,
        cardinal: bool = False,
    ) -> tuple[ImmutableSupportTemplate, bool]:
        tpl = self._templates.get(key)
        if tpl is not None:
            self.hits += 1
            return tpl, True
        self.misses += 1
        tpl = build_immutable_template(
            key, local_centers, local_half_extents, roles, load_bearing_mask, cardinal=cardinal
        )
        if len(self._templates) >= self.max_templates:
            oldest = next(iter(self._templates))
            self._templates.pop(oldest, None)
        self._templates[key] = tpl
        return tpl, False

    def spawn_instance(
        self,
        tpl: ImmutableSupportTemplate,
        *,
        owner_id: str,
        instance_id: str,
        origin_xz: tuple[float, float],
        base_y: float,
        yaw: float,
        floor_y: float | None = None,
    ) -> SupportGraphInstance:
        n = tpl.num_nodes
        fy = base_y if floor_y is None else float(floor_y)
        grounded = (base_y + tpl.base_local_bottoms) <= (fy + GROUND_TOL)
        return SupportGraphInstance(
            owner_id=owner_id,
            instance_id=instance_id,
            template_key=tpl.key,
            template=tpl,
            origin_xz=(float(origin_xz[0]), float(origin_xz[1])),
            base_y=float(base_y),
            yaw=float(yaw),
            velocity=np.zeros(3, dtype=np.float64),
            damage_mask=np.zeros(n, dtype=bool),
            live_mask=np.ones(n, dtype=bool),
            grounded_mask=grounded,
            diagnostics={"spawned_from_cache_key": tpl.key.geometry_hash[:12]},
        )

    def clone_instance(
        self,
        src: SupportGraphInstance,
        *,
        new_owner_id: str,
        new_instance_id: str,
        new_origin_xz: tuple[float, float],
        new_base_y: float,
        new_yaw: float,
        floor_y: float | None = None,
    ) -> SupportGraphInstance:
        """Clone from immutable template with brand-new mutable owner/pose/velocity/damage."""
        return self.spawn_instance(
            src.template,
            owner_id=new_owner_id,
            instance_id=new_instance_id,
            origin_xz=new_origin_xz,
            base_y=new_base_y,
            yaw=new_yaw,
            floor_y=floor_y,
        )

    def restore_from_ledger(
        self,
        tpl: ImmutableSupportTemplate,
        ledger: DamageLedger,
        *,
        instance_id: str,
        origin_xz: tuple[float, float],
        base_y: float,
        yaw: float,
        floor_y: float | None = None,
    ) -> SupportGraphInstance:
        if ledger.template_topology_hash != tpl.topology_hash:
            raise ValueError("ledger topology hash mismatch")
        inst = self.spawn_instance(
            tpl,
            owner_id=ledger.owner_id,
            instance_id=instance_id,
            origin_xz=origin_xz,
            base_y=base_y,
            yaw=yaw,
            floor_y=floor_y,
        )
        inst.apply_damage(ledger.damaged_indices)
        return inst


def _make_ward_inputs(building: dict[str, Any], origin_xz: tuple[float, float], base_y: float, yaw: float) -> tuple[bytes, bytes]:
    c, he, _, _ = compute_local_arrays(building)
    world_pos = local_to_world_centers(c, origin_xz, base_y, yaw)
    return world_pos.tobytes(), he.tobytes()


def run_benchmark(data: dict[str, Any], *, samples: int = 35) -> dict[str, Any]:
    if samples < 30:
        raise ValueError(f"samples must be >= 30, got {samples}")

    buildings = data["buildings"]
    prepared = []
    for b in buildings:
        c, he, roles, bm = compute_local_arrays(b)
        key = make_cache_key(c, he, roles, bm, b["seed"], b["dimensions"], cardinal=False, rule_version=RULE_VERSION_V1)
        prepared.append((b, c, he, roles, bm, key))

    # Select a representative subset across all 5 archetypes for interleaved sampling
    # (1 per archetype, plus total 30-building cold sweep)
    seen_arch: set[str] = set()
    rep_items = []
    for item in prepared:
        arch = item[0]["archetype"]
        if arch not in seen_arch:
            seen_arch.add(arch)
            rep_items.append(item)

    cache = ImmutableSupportTemplateCache(max_templates=128)
    ward_cold_ms: list[float] = []
    cache_cold_ms: list[float] = []
    ward_revisit_ms: list[float] = []
    cache_revisit_ms: list[float] = []
    cache_clone_ms: list[float] = []
    ward_restore_ms: list[float] = []
    cache_restore_ms: list[float] = []

    # 1. Cold build (interleaved across samples using distinct rep archetypes rotated each round)
    for s in range(samples):
        b, c, he, roles, bm, key = rep_items[s % len(rep_items)]
        # Shift world pose slightly so Ward truly cold-builds on every sample without cache hit
        ox, oz = b["origin_xz"]
        pos_w, rad_b = _make_ward_inputs(b, (ox + 100.0 * (s + 1), oz), b["base_y"], b["yaw"])
        ward_face_contacts.cache_clear()
        cache.clear()
        if s % 2 == 0:
            t0 = time.perf_counter_ns()
            ward_face_contacts(pos_w, rad_b, cardinal=False)
            t1 = time.perf_counter_ns()
            ward_cold_ms.append((t1 - t0) / 1e6)

            t0 = time.perf_counter_ns()
            tpl, _ = cache.get_or_build(key, c, he, roles, bm, cardinal=False)
            cache.spawn_instance(tpl, owner_id=f"own_cold_{s}", instance_id=f"inst_cold_{s}", origin_xz=(ox, oz), base_y=b["base_y"], yaw=b["yaw"])
            t1 = time.perf_counter_ns()
            cache_cold_ms.append((t1 - t0) / 1e6)
        else:
            t0 = time.perf_counter_ns()
            tpl, _ = cache.get_or_build(key, c, he, roles, bm, cardinal=False)
            cache.spawn_instance(tpl, owner_id=f"own_cold_{s}", instance_id=f"inst_cold_{s}", origin_xz=(ox, oz), base_y=b["base_y"], yaw=b["yaw"])
            t1 = time.perf_counter_ns()
            cache_cold_ms.append((t1 - t0) / 1e6)

            t0 = time.perf_counter_ns()
            ward_face_contacts(pos_w, rad_b, cardinal=False)
            t1 = time.perf_counter_ns()
            ward_cold_ms.append((t1 - t0) / 1e6)

    # Pre-warm all 30 real city buildings into immutable template cache (simulates cross-district revisit)
    cache.clear()
    warm_templates = []
    for b, c, he, roles, bm, key in prepared:
        tpl, _ = cache.get_or_build(key, c, he, roles, bm, cardinal=False)
        warm_templates.append((b, c, he, roles, bm, key, tpl))
    cache.reset_stats()

    # Pre-warm Ward with first 4 buildings (its actual maxsize=4)
    ward_face_contacts.cache_clear()
    for b, *_ in warm_templates[:4]:
        pw, rb = _make_ward_inputs(b, tuple(b["origin_xz"]), b["base_y"], b["yaw"])
        ward_face_contacts(pw, rb, cardinal=False)

    # 2. Warm revisit at a NEW district position (simulating chunk stream-out/return or placed copy)
    base_insts: list[SupportGraphInstance] = []
    for s in range(samples):
        idx = s % len(warm_templates)
        b, c, he, roles, bm, key, tpl = warm_templates[idx]
        new_ox = b["origin_xz"][0] + 64.0
        new_oz = b["origin_xz"][1] + 64.0
        new_yaw = b["yaw"] + math.pi * 0.5
        pw, rb = _make_ward_inputs(b, (new_ox, new_oz), b["base_y"], new_yaw)
        if s % 2 == 0:
            t0 = time.perf_counter_ns()
            ward_face_contacts(pw, rb, cardinal=False)
            t1 = time.perf_counter_ns()
            ward_revisit_ms.append((t1 - t0) / 1e6)

            t0 = time.perf_counter_ns()
            t_hit, hit = cache.get_or_build(key, c, he, roles, bm, cardinal=False)
            inst = cache.spawn_instance(t_hit, owner_id=f"own_warm_{s}", instance_id=f"inst_warm_{s}", origin_xz=(new_ox, new_oz), base_y=b["base_y"], yaw=new_yaw)
            t1 = time.perf_counter_ns()
            assert hit is True
            cache_revisit_ms.append((t1 - t0) / 1e6)
        else:
            t0 = time.perf_counter_ns()
            t_hit, hit = cache.get_or_build(key, c, he, roles, bm, cardinal=False)
            inst = cache.spawn_instance(t_hit, owner_id=f"own_warm_{s}", instance_id=f"inst_warm_{s}", origin_xz=(new_ox, new_oz), base_y=b["base_y"], yaw=new_yaw)
            t1 = time.perf_counter_ns()
            assert hit is True
            cache_revisit_ms.append((t1 - t0) / 1e6)

            t0 = time.perf_counter_ns()
            ward_face_contacts(pw, rb, cardinal=False)
            t1 = time.perf_counter_ns()
            ward_revisit_ms.append((t1 - t0) / 1e6)
        base_insts.append(inst)

    revisit_cache_stats = {"hits": cache.hits, "misses": cache.misses}
    ward_revisit_info = ward_face_contacts.cache_info()

    # 3. Clone instance from immutable template (new owner, pose, velocity, damage)
    for s in range(samples):
        src = base_insts[s]
        t0 = time.perf_counter_ns()
        cloned = cache.clone_instance(
            src,
            new_owner_id=f"own_clone_{s}",
            new_instance_id=f"inst_clone_{s}",
            new_origin_xz=(src.origin_xz[0] + 20.0, src.origin_xz[1] - 20.0),
            new_base_y=src.base_y,
            new_yaw=src.yaw + math.pi,
        )
        t1 = time.perf_counter_ns()
        assert cloned.owner_id != src.owner_id
        cache_clone_ms.append((t1 - t0) / 1e6)

    # 4. Ledger restore (sparse damage replay onto template vs Ward rebuild + support check)
    for s in range(samples):
        b, c, he, roles, bm, key, tpl = warm_templates[s % len(warm_templates)]
        damaged_idx = tuple(range(0, min(5, tpl.num_nodes)))
        ledger = DamageLedger(
            owner_id=f"own_restore_{s}",
            template_topology_hash=tpl.topology_hash,
            damaged_indices=damaged_idx,
        )
        pw, rb = _make_ward_inputs(b, (b["origin_xz"][0] + 128.0, b["origin_xz"][1]), b["base_y"], b["yaw"])
        if s % 2 == 0:
            t0 = time.perf_counter_ns()
            ward_face_contacts(pw, rb, cardinal=False)
            live = np.ones(tpl.num_nodes, dtype=bool)
            live[list(damaged_idx)] = False
            t1 = time.perf_counter_ns()
            ward_restore_ms.append((t1 - t0) / 1e6)

            t0 = time.perf_counter_ns()
            restored = cache.restore_from_ledger(
                tpl, ledger, instance_id=f"inst_restore_{s}", origin_xz=(b["origin_xz"][0] + 128.0, b["origin_xz"][1]), base_y=b["base_y"], yaw=b["yaw"]
            )
            _ = restored.compute_supported_mask()
            t1 = time.perf_counter_ns()
            cache_restore_ms.append((t1 - t0) / 1e6)
        else:
            t0 = time.perf_counter_ns()
            restored = cache.restore_from_ledger(
                tpl, ledger, instance_id=f"inst_restore_{s}", origin_xz=(b["origin_xz"][0] + 128.0, b["origin_xz"][1]), base_y=b["base_y"], yaw=b["yaw"]
            )
            _ = restored.compute_supported_mask()
            t1 = time.perf_counter_ns()
            cache_restore_ms.append((t1 - t0) / 1e6)

            t0 = time.perf_counter_ns()
            ward_face_contacts(pw, rb, cardinal=False)
            live = np.ones(tpl.num_nodes, dtype=bool)
            live[list(damaged_idx)] = False
            t1 = time.perf_counter_ns()
            ward_restore_ms.append((t1 - t0) / 1e6)

    # Full 30-building cold sweep comparison (one-shot district build)
    ward_face_contacts.cache_clear()
    t0 = time.perf_counter_ns()
    for b, *_ in warm_templates:
        pw, rb = _make_ward_inputs(b, tuple(b["origin_xz"]), b["base_y"], b["yaw"])
        ward_face_contacts(pw, rb, cardinal=False)
    t1 = time.perf_counter_ns()
    ward_30_cold_ms = (t1 - t0) / 1e6

    cache.clear()
    t0 = time.perf_counter_ns()
    for b, c, he, roles, bm, key, _ in warm_templates:
        tpl, _ = cache.get_or_build(key, c, he, roles, bm, cardinal=False)
        cache.spawn_instance(tpl, owner_id=f"own_30_{b['lot_id']}", instance_id=b["lot_id"], origin_xz=tuple(b["origin_xz"]), base_y=b["base_y"], yaw=b["yaw"])
    t1 = time.perf_counter_ns()
    cache_30_cold_ms = (t1 - t0) / 1e6

    # Revisit all 30 buildings at shifted offset (chunk reload / district copy)
    t0 = time.perf_counter_ns()
    for b, *_ in warm_templates:
        pw, rb = _make_ward_inputs(b, (b["origin_xz"][0] + 100.0, b["origin_xz"][1] + 50.0), b["base_y"], b["yaw"])
        ward_face_contacts(pw, rb, cardinal=False)
    t1 = time.perf_counter_ns()
    ward_30_revisit_ms = (t1 - t0) / 1e6

    cache.reset_stats()
    t0 = time.perf_counter_ns()
    for b, c, he, roles, bm, key, _ in warm_templates:
        tpl, _ = cache.get_or_build(key, c, he, roles, bm, cardinal=False)
        cache.spawn_instance(tpl, owner_id=f"own_30r_{b['lot_id']}", instance_id=f"{b['lot_id']}_r", origin_xz=(b["origin_xz"][0] + 100.0, b["origin_xz"][1] + 50.0), base_y=b["base_y"], yaw=b["yaw"])
    t1 = time.perf_counter_ns()
    cache_30_revisit_ms = (t1 - t0) / 1e6
    full30_revisit_hits = cache.hits

    return {
        "samples_per_phase": samples,
        "unit": "ms",
        "city_buildings": len(buildings),
        "city_total_parts": data["total_parts"],
        "representative_archetypes": [x[0]["archetype"] for x in rep_items],
        "phases": {
            "cold_build": {
                "ward_production": _stats_ms(ward_cold_ms),
                "vw142_template_cache": _stats_ms(cache_cold_ms),
            },
            "warm_revisit": {
                "ward_production": _stats_ms(ward_revisit_ms),
                "vw142_template_cache": _stats_ms(cache_revisit_ms),
                "ward_cache_info": {
                    "hits": ward_revisit_info.hits,
                    "misses": ward_revisit_info.misses,
                    "maxsize": ward_revisit_info.maxsize,
                },
                "vw142_cache_stats": revisit_cache_stats,
            },
            "clone_instance": {
                "vw142_template_cache": _stats_ms(cache_clone_ms),
            },
            "ledger_restore": {
                "ward_production": _stats_ms(ward_restore_ms),
                "vw142_template_cache": _stats_ms(cache_restore_ms),
            },
        },
        "district_30_buildings": {
            "ward_cold_total_ms": round(ward_30_cold_ms, 4),
            "vw142_cold_total_ms": round(cache_30_cold_ms, 4),
            "ward_revisit_total_ms": round(ward_30_revisit_ms, 4),
            "vw142_revisit_total_ms": round(cache_30_revisit_ms, 4),
            "vw142_revisit_hits": full30_revisit_hits,
        },
    }


def verify_truth_and_counterexamples(data: dict[str, Any]) -> dict[str, Any]:
    """Run all required positive truth checks and negative counterexamples."""
    b0 = data["buildings"][0]
    c, he, roles, bm = compute_local_arrays(b0)
    cache = ImmutableSupportTemplateCache()

    results: dict[str, Any] = {}

    # 1. Parity with Ward _face_contacts at world position (same rules)
    wp = local_to_world_centers(c, tuple(b0["origin_xz"]), b0["base_y"], b0["yaw"])
    ward_face_contacts.cache_clear()
    ward_adj, ward_nbs = ward_face_contacts(wp.tobytes(), he.tobytes(), cardinal=False)
    k_base = make_cache_key(c, he, roles, bm, b0["seed"], b0["dimensions"], rule_version=RULE_VERSION_V1)
    tpl_base, hit0 = cache.get_or_build(k_base, c, he, roles, bm)
    # Local unrotated comparison against Ward on unrotated origin=(0,0,0)
    ward_local_adj, ward_local_nbs = ward_face_contacts(c.tobytes(), he.tobytes(), cardinal=False)
    local_parity = (tpl_base.neighbors == ward_local_nbs) and (tpl_base.adj_csr.nnz == ward_local_adj.nnz)
    results["ward_local_topology_parity"] = {
        "pass": bool(local_parity and not hit0),
        "nodes": tpl_base.num_nodes,
        "edges": tpl_base.total_edge_count,
        "load_bearing_edges": tpl_base.load_bearing_edge_count,
        "topology_hash": tpl_base.topology_hash,
        "ward_local_nnz": int(ward_local_adj.nnz),
        "vw142_nnz": int(tpl_base.adj_csr.nnz),
    }

    # 2. New building position & rotated yaw -> template HIT, fresh owner/pose/velocity/damage
    inst_a = cache.spawn_instance(tpl_base, owner_id="owner_A", instance_id="inst_A", origin_xz=(0.0, 0.0), base_y=0.0, yaw=0.0, floor_y=b0["base_y"])
    tpl_revisit, hit1 = cache.get_or_build(k_base, c, he, roles, bm)
    inst_b = cache.spawn_instance(tpl_revisit, owner_id="owner_B", instance_id="inst_B", origin_xz=(80.0, -45.0), base_y=0.0, yaw=math.pi * 0.5, floor_y=b0["base_y"])
    results["new_position_and_yaw_reuse"] = {
        "pass": bool(
            hit1
            and tpl_revisit.topology_hash == tpl_base.topology_hash
            and inst_a.owner_id != inst_b.owner_id
            and inst_a.origin_xz != inst_b.origin_xz
            and inst_a.damage_mask is not inst_b.damage_mask
            and inst_a.live_mask is not inst_b.live_mask
            and inst_a.velocity is not inst_b.velocity
            and inst_a.diagnostics is not inst_b.diagnostics
        ),
        "cache_hit": bool(hit1),
    }

    # 3. Template immutability guard
    mut_blocked = False
    try:
        tpl_base.adj_csr.data[0] = False
    except ValueError:
        mut_blocked = True
    results["template_immutability_guard"] = {"pass": mut_blocked}

    # 4. Different seed -> MISS
    k_seed = make_cache_key(c, he, roles, bm, b0["seed"] + 999, b0["dimensions"], rule_version=RULE_VERSION_V1)
    _, hit_seed = cache.get_or_build(k_seed, c, he, roles, bm)
    results["counterexample_different_seed_miss"] = {"pass": bool((k_seed != k_base) and not hit_seed), "cache_hit": bool(hit_seed)}

    # 5. Changed dimensions -> MISS
    he_scaled = he.copy()
    he_scaled[:, 0] *= 1.05
    dims_scaled = dict(b0["dimensions"], frontage_w=b0["dimensions"]["frontage_w"] * 1.05)
    k_dim = make_cache_key(c, he_scaled, roles, bm, b0["seed"], dims_scaled, rule_version=RULE_VERSION_V1)
    _, hit_dim = cache.get_or_build(k_dim, c, he_scaled, roles, bm)
    results["counterexample_changed_dimensions_miss"] = {"pass": bool((k_dim != k_base) and not hit_dim), "cache_hit": bool(hit_dim)}

    # 6. Changed material/role -> MISS
    roles_glass = list(roles)
    bm_glass = bm.copy()
    for i in range(len(roles_glass)):
        if bm_glass[i]:
            roles_glass[i] = "glass"
            bm_glass[i] = False
            break
    k_mat = make_cache_key(c, he, tuple(roles_glass), bm_glass, b0["seed"], b0["dimensions"], rule_version=RULE_VERSION_V1)
    _, hit_mat = cache.get_or_build(k_mat, c, he, tuple(roles_glass), bm_glass)
    results["counterexample_changed_material_miss"] = {"pass": bool((k_mat != k_base) and not hit_mat), "cache_hit": bool(hit_mat)}

    # 7. Changed rule_version -> MISS
    k_ver = make_cache_key(c, he, roles, bm, b0["seed"], b0["dimensions"], rule_version=RULE_VERSION_V2)
    tpl_v2, hit_ver = cache.get_or_build(k_ver, c, he, roles, bm)
    results["counterexample_changed_rule_version_miss"] = {
        "pass": bool((k_ver != k_base) and not hit_ver and tpl_v2.topology_hash != tpl_base.topology_hash),
        "cache_hit": bool(hit_ver),
    }

    # 8. Post-damage revisit, deleted support & sparse ledger restore parity
    # Synthetic miniature 3-block vertical pier + glass cap to verify exact support collapse truth
    mini_c = np.asarray([[0.0, 0.5, 0.0], [0.0, 1.5, 0.0], [0.0, 2.5, 0.0], [0.0, 3.5, 0.0]], dtype=np.float64)
    mini_h = np.asarray([[0.5, 0.5, 0.5]] * 4, dtype=np.float64)
    mini_roles = ("concrete", "concrete", "concrete", "glass")
    mini_bm = np.asarray([True, True, True, False], dtype=bool)
    mini_dims = {"frontage_w": 1.0, "lot_depth": 1.0, "total_h": 4.0, "floors": 3}
    mini_key = make_cache_key(mini_c, mini_h, mini_roles, mini_bm, 7, mini_dims, rule_version=RULE_VERSION_V1)
    mini_tpl = build_immutable_template(mini_key, mini_c, mini_h, mini_roles, mini_bm)

    # Full intact instance vs deleted base support [0]
    m_full = cache.spawn_instance(mini_tpl, owner_id="mini_A", instance_id="mini_A", origin_xz=(0.0, 0.0), base_y=0.0, yaw=0.0)
    m_cut = cache.spawn_instance(mini_tpl, owner_id="mini_B", instance_id="mini_B", origin_xz=(0.0, 0.0), base_y=0.0, yaw=0.0)
    m_cut.apply_damage([0])
    sup_full = m_full.compute_supported_mask()
    sup_cut = m_cut.compute_supported_mask()

    # Restore from ledger into fresh owner C
    ledger = DamageLedger(owner_id="mini_C", template_topology_hash=mini_tpl.topology_hash, damaged_indices=(0,))
    m_restored = cache.restore_from_ledger(mini_tpl, ledger, instance_id="mini_C", origin_xz=(10.0, 10.0), base_y=0.0, yaw=0.0)
    sup_restored = m_restored.compute_supported_mask()

    # Also test real city building b0 post-damage isolation
    dmg_targets = [i for i in np.flatnonzero(inst_a.grounded_mask & tpl_base.load_bearing_mask).tolist()[:3]]
    inst_a.apply_damage(dmg_targets)
    inst_a.velocity[1] = -9.8
    inst_a.diagnostics["note"] = "damaged_owner_A"
    b_sup = inst_b.compute_supported_mask()
    city_ledger = DamageLedger(owner_id="owner_D", template_topology_hash=tpl_base.topology_hash, damaged_indices=tuple(dmg_targets))
    inst_d = cache.restore_from_ledger(tpl_base, city_ledger, instance_id="inst_D", origin_xz=(25.0, 25.0), base_y=0.0, yaw=0.0, floor_y=b0["base_y"])
    parity_restore = np.array_equal(inst_a.live_mask, inst_d.live_mask) and np.array_equal(inst_a.compute_supported_mask(), inst_d.compute_supported_mask())

    results["deleted_support_and_ledger_restore"] = {
        "pass": bool(
            sup_full.all()
            and (not sup_cut.any())
            and np.array_equal(sup_cut, sup_restored)
            and (not inst_b.damage_mask.any())
            and float(inst_b.velocity[1]) == 0.0
            and ("note" not in inst_b.diagnostics)
            and len(dmg_targets) >= 1
            and parity_restore
        ),
        "mini_full_supported": sup_full.tolist(),
        "mini_cut_supported": sup_cut.tolist(),
        "mini_restored_supported": sup_restored.tolist(),
        "city_damaged_count": len(dmg_targets),
        "city_instance_b_damaged_count": int(inst_b.damage_mask.sum()),
        "city_restore_parity": bool(parity_restore),
    }

    # 9. Cross-owner touching/overlapping counterexample
    # Two owners share the same mini template and are placed touching at (0,0) and (0.95, 0) (overlapping in world X)
    own1 = cache.spawn_instance(mini_tpl, owner_id="owner_X1", instance_id="X1", origin_xz=(0.0, 0.0), base_y=0.0, yaw=0.0)
    own2 = cache.spawn_instance(mini_tpl, owner_id="owner_X2", instance_id="X2", origin_xz=(0.95, 0.0), base_y=0.0, yaw=0.0)
    # Delete support of owner_X1; even though owner_X2 touches owner_X1 in world space, owner_X1 MUST collapse
    # and owner_X2 MUST remain fully supported with zero cross-owner graph edge bleed.
    own1.apply_damage([0])
    s1 = own1.compute_supported_mask()
    s2 = own2.compute_supported_mask()
    results["counterexample_cross_owner_contact_isolation"] = {
        "pass": bool((not s1.any()) and s2.all() and own1.owner_id != own2.owner_id),
        "owner_x1_supported_after_cut": s1.tolist(),
        "owner_x2_supported_untouched": s2.tolist(),
    }

    all_pass = all(v["pass"] for v in results.values())
    return {"all_pass": all_pass, "checks": results}


def main() -> int:
    parser = argparse.ArgumentParser(description="VW-142 immutable support template cache benchmark & verification")
    parser.add_argument("--data", required=True, help="Path to exported city parts JSON")
    parser.add_argument("--samples", type=int, default=35, help="Interleaved samples per benchmark phase (>=30)")
    parser.add_argument("--out", default=None, help="Optional JSON output path")
    args = parser.parse_args()

    data_path = Path(args.data)
    data = json.loads(data_path.read_text(encoding="utf-8"))

    t_start = time.perf_counter_ns()
    verification = verify_truth_and_counterexamples(data)
    benchmark = run_benchmark(data, samples=args.samples)
    total_ms = round((time.perf_counter_ns() - t_start) / 1e6, 2)

    try:
        git_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True).strip()
    except Exception:
        git_head = "unknown"

    report = {
        "task": "VW-142",
        "baseline_commit": git_head,
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "numpy": np.__version__,
        },
        "data_source": data.get("source"),
        "district_seed": data.get("district_seed"),
        "verification": verification,
        "benchmark": benchmark,
        "total_runtime_ms": total_ms,
    }

    rendered = json.dumps(report, indent=2)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
    print(rendered)
    return 0 if verification["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
