"""Strict independent validator for Unified Building Records (JSON + raw TypedArrays).

Zero trust in self-reported metadata or re-signed buffers:
1. Verifies working-tree source file SHA256 + git blob SHA1 AND independently executes
   the real city generator (planDistrict + generateBuilding) from repo_root to bind
   seed, count, lot, building metadata, palette, and every member's ID, role, color,
   LOD tier, emis/room/seedVal, and source_geometry item-by-item.
2. Verifies all 7 binary TypedArrays and ALL attributes (position, normal, aCol, aUv,
   aSem.{x,y,z,w} including exact rng.mjs unit(id) for aSem.y, index, triangle_member)
   plus exact closed 2-manifold triangle topology (directed half-edge pairing, exact
   face fan triangulation, and 1-to-1 oriented face bijection — rejecting duplicate or
   missing faces even after buffer re-signing).
3. Enforces a strict single-source, single-sink connected provenance DAG (src:city-js
   -> vm:<building_id> -> dg:<building_id>) forbidding isolated nodes, wrong-source
   or cross-building nodes, cycles, and Display/Observation -> Authoritative writeback.
"""

from __future__ import annotations

import array
import hashlib
import json
import math
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import RECORD_SCHEMA, SCHEMA_VERSION

REQUIRED_SOURCE_FILES = (
    "web/tw-buildings/city/district.mjs",
    "web/tw-buildings/city/grammar.mjs",
    "web/tw-buildings/city/bake.mjs",
    "web/tw-buildings/city/palette.mjs",
    "web/tw-buildings/finish/rng.mjs",
    "web/tw-buildings/finish/palette.mjs",
    "web/vendor/three/build/three.module.min.js",
    "web/vendor/three/build/three.core.min.js",
)

# Authoritative mirror of web/tw-buildings/city/palette.mjs (read-only verification table).
CITY_SEM = {
    "CONCRETE": 0,
    "CLADDING": 1,
    "METAL": 2,
    "GLASS": 3,
    "SPANDREL": 4,
    "ASPHALT": 5,
    "SIDEWALK": 6,
    "TACTILE": 7,
    "PAINT": 8,
    "AWNING": 9,
    "SIGN_EMIS": 10,
    "LAMP_EMIS": 11,
    "ROOF_MEMBRANE": 12,
    "WOOD_ACCENT": 13,
    "BARK": 14,
    "VEHICLE_BODY": 15,
}

CITY_ROLE_SEM = {
    "concrete": 0, "precast": 0, "parapet": 0,
    "cladding": 1, "tile": 1, "stone": 1,
    "metal": 2, "mullion": 2, "railing": 2, "hvac": 2, "frame": 2,
    "glass": 3, "storefront": 3,
    "spandrel": 4,
    "asphalt": 5,
    "sidewalk": 6, "curb": 6,
    "tactile": 7,
    "paint": 8,
    "awning": 9,
    "sign": 10, "vending_face": 10,
    "beacon": 11, "lamp": 11,
    "roof": 12,
    "wood": 13,
    "bark": 14,
    "vehicle": 15,
}

_SAT = {
    "concrete": 0.78, "precast": 0.80, "parapet": 0.78,
    "cladding": 0.88, "tile": 0.90, "stone": 0.84,
    "metal": 0.65, "mullion": 0.60, "railing": 0.65, "hvac": 0.60, "frame": 0.68,
    "glass": 0.86, "storefront": 0.86, "spandrel": 0.82,
    "asphalt": 0.60, "sidewalk": 0.72, "curb": 0.74, "tactile": 0.96, "paint": 0.90,
    "awning": 0.92, "sign": 0.98, "beacon": 1.0, "lamp": 1.0, "vending_face": 0.96,
    "roof": 0.72, "wood": 0.90, "bark": 0.85, "vehicle": 0.92,
}

_KEY_PULL = {
    "concrete": 0.08, "precast": 0.08, "parapet": 0.10,
    "cladding": 0.06, "tile": 0.06, "stone": 0.08,
    "metal": 0.08, "mullion": 0.06, "railing": 0.06, "hvac": 0.05, "frame": 0.08,
    "glass": 0.04, "storefront": 0.04, "spandrel": 0.06,
    "asphalt": 0.0, "sidewalk": 0.02, "curb": 0.02, "tactile": 0.0, "paint": 0.0,
    "awning": 0.04, "sign": 0.0, "beacon": 0.0, "lamp": 0.0, "vending_face": 0.0,
    "roof": 0.06, "wood": 0.06, "bark": 0.0, "vehicle": 0.0,
}

_GAIN = {
    "concrete": 0.76, "precast": 0.78, "parapet": 0.74,
    "cladding": 0.80, "tile": 0.80, "stone": 0.78,
    "metal": 0.74, "mullion": 0.70, "railing": 0.72, "hvac": 0.74, "frame": 0.72,
    "glass": 0.72, "storefront": 0.74, "spandrel": 0.68,
    "asphalt": 0.56, "sidewalk": 0.72, "curb": 0.70, "tactile": 0.88, "paint": 0.88,
    "awning": 0.82, "sign": 0.92, "beacon": 1.0, "lamp": 1.0, "vending_face": 0.90,
    "roof": 0.68, "wood": 0.80, "bark": 0.74, "vehicle": 0.84,
}

_LONG_AXIS_SEM = {CITY_SEM["METAL"], CITY_SEM["WOOD_ACCENT"], CITY_SEM["BARK"]}

VALID_STAGES = {
    "SourceAsset": 0,
    "VectorMember": 1,
    "CompiledGeometry": 2,
    "DisplayGeometry": 3,
    "ObservationEvidence": 4,
}
DERIVED_STAGES = {"DisplayGeometry", "ObservationEvidence"}
FORBIDDEN_DERIVED_AUTHORITY_TOKENS = (
    "AUTHORITATIVE",
    "PHYSICS",
    "COLLISION",
    "DESTRUCTION",
    "RUNTIME_WRITE",
)

EXPECTED_BUFFERS = {
    "position": ("float32", 3, "f", 4),
    "normal": ("float32", 3, "f", 4),
    "aCol": ("float32", 3, "f", 4),
    "aUv": ("float32", 2, "f", 4),
    "aSem": ("float32", 4, "f", 4),
    "index": ("uint32", 1, "I", 4),
    "triangle_member": ("uint32", 1, "I", 4),
}

_CANONICAL_SOURCE_NODE_ID = "src:city-js"

_GENERATOR_ORACLE_JS = r"""
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
const [repoRoot, seedStr, countStr, buildingId] = process.argv.slice(1);
const seed = Number(seedStr);
const count = Number(countStr);
const { planDistrict } = await import(pathToFileURL(resolve(repoRoot, 'web/tw-buildings/city/district.mjs')).href);
const { generateBuilding } = await import(pathToFileURL(resolve(repoRoot, 'web/tw-buildings/city/grammar.mjs')).href);
const district = planDistrict(seed, count);
const lot = district.lots.find((l) => l.id === buildingId);
if (!lot) {
  process.stdout.write(JSON.stringify({ found: false, available: district.lots.map((l) => l.id) }));
  process.exit(0);
}
const building = generateBuilding(lot, seed);
process.stdout.write(JSON.stringify({
  found: true,
  lot: {
    id: lot.id, block: lot.block, zone: lot.zone, archetype: lot.archetype,
    cx: lot.cx, cz: lot.cz, baseY: lot.baseY,
    x0: lot.x0, x1: lot.x1, z0: lot.z0, z1: lot.z1,
    frontYaw: lot.frontYaw, cornerYaw: lot.cornerYaw, seed: lot.seed,
  },
  building_id: building.id,
  block: lot.block,
  archetype: building.archetype,
  palette_colors: building.paletteColors,
  parts: building.parts.map((p) => ({
    id: p.id,
    role: p.role,
    color: p.color,
    lod: p.lod === 'detail' ? 'detail' : 'macro',
    emis: p.emis ?? 0,
    room: p.room ?? 0,
    seedVal: p.seedVal ?? null,
    origin: [p.origin[0], p.origin[1]],
    yaw: p.yaw,
    poly: p.poly.map((pt) => [pt[0], pt[1]]),
    z: [p.z[0], p.z[1]],
  })),
}));
"""


class ValidationError(ValueError):
    """Structured fail-closed validation error with machine-readable code and member context."""

    def __init__(self, code: str, message: str, *, member_id: str | None = None):
        self.code = code
        self.member_id = member_id
        detail = f"{code}: {message}" + (f" [member={member_id}]" if member_id else "")
        super().__init__(detail)


@dataclass(frozen=True)
class LoadedBuffers:
    position: array.array
    normal: array.array
    aCol: array.array
    aUv: array.array
    aSem: array.array
    index: array.array
    triangle_member: array.array
    digests: dict[str, str]
    byte_sizes: dict[str, int]


def _req(cond: bool, code: str, message: str, *, member_id: str | None = None) -> None:
    if not cond:
        raise ValidationError(code, message, member_id=member_id)


def _is_strict_int(v: Any) -> bool:
    return type(v) is int


def _is_strict_num(v: Any) -> bool:
    return type(v) in (int, float) and math.isfinite(v)


def _is_nonempty_str(v: Any) -> bool:
    return type(v) is str and len(v) > 0 and v == v.strip()


def _is_sha256_hex(v: Any) -> bool:
    return type(v) is str and len(v) == 64 and all(c in "0123456789abcdef" for c in v)


def _is_sha1_hex(v: Any) -> bool:
    return type(v) is str and len(v) == 40 and all(c in "0123456789abcdef" for c in v)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git_blob_sha1(data: bytes) -> str:
    h = hashlib.sha1()
    h.update(f"blob {len(data)}\0".encode("ascii"))
    h.update(data)
    return h.hexdigest()


def hash32_js(text: str) -> int:
    """Bit-exact Python mirror of web/tw-buildings/finish/rng.mjs:hash32."""
    h = 2166136261
    # JS charCodeAt iterates UTF-16 code units; encode as utf-16-le for full fidelity.
    raw = text.encode("utf-16-le")
    for i in range(0, len(raw), 2):
        code_unit = raw[i] | (raw[i + 1] << 8)
        h ^= code_unit
        h = (h * 16777619) & 0xFFFFFFFF
    h ^= (h >> 16)
    h = (h * 0x85EBCA6B) & 0xFFFFFFFF
    h ^= (h >> 13)
    h = (h * 0xC2B2AE35) & 0xFFFFFFFF
    h ^= (h >> 16)
    return h & 0xFFFFFFFF


def compute_unit_seed(member_id: str) -> float:
    """Bit-exact Python mirror of web/tw-buildings/finish/rng.mjs:unit(p.id)."""
    return hash32_js(member_id) / 4294967296.0


def _confined_rel_path(base: Path, rel: Any, code: str) -> Path:
    _req(_is_nonempty_str(rel), code, f"Invalid relative path: {rel!r}")
    p = Path(rel)
    _req(not p.is_absolute() and ".." not in p.parts, code, f"Path traversal or absolute path forbidden: {rel!r}")
    base_res = base.resolve()
    target = (base_res / p).resolve()
    _req(target.is_relative_to(base_res), code, f"Resolved path escapes root directory: {rel!r}")
    return target


def _hex_to_linear(hx: int) -> tuple[float, float, float]:
    return (
        (((hx >> 16) & 255) / 255.0) ** 2.2,
        (((hx >> 8) & 255) / 255.0) ** 2.2,
        ((hx & 255) / 255.0) ** 2.2,
    )


def _lum(c: tuple[float, float, float]) -> float:
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def compute_building_key(hex_colors: list[int] | None) -> tuple[float, float, float]:
    if not hex_colors:
        return (1.0, 1.0, 1.0)
    acc = [0.0, 0.0, 0.0]
    for hx in hex_colors:
        c = _hex_to_linear(hx)
        acc[0] += c[0]
        acc[1] += c[1]
        acc[2] += c[2]
    n = len(hex_colors)
    m = (acc[0] / n, acc[1] / n, acc[2] / n)
    y = _lum(m) or 0.2
    return (m[0] / y, m[1] / y, m[2] / y)


def compute_urban_albedo(role: str, hx: int, key: tuple[float, float, float]) -> tuple[float, float, float]:
    c = _hex_to_linear(hx)
    y = _lum(c)
    s = _SAT.get(role, 0.85)
    k = _KEY_PULL.get(role, 0.06)
    g = _GAIN.get(role, 0.78)
    sem = CITY_ROLE_SEM[role]
    max_c = 0.96 if sem in (CITY_SEM["SIGN_EMIS"], CITY_SEM["LAMP_EMIS"]) else 0.74
    out = []
    for i in range(3):
        v = y + (c[i] - y) * s
        v = (v * (1.0 - k) + key[i] * y * k) * g
        out.append(min(max_c, max(0.012, v)))
    return (out[0], out[1], out[2])


def _cross(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _dot(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _face_basis(
    n: tuple[float, float, float],
    sem: int,
    pts: list[tuple[float, float, float]],
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    if abs(n[1]) > 0.9:
        u = (1.0, 0.0, 0.0)
        v = (0.0, 0.0, 1.0)
    else:
        h = math.hypot(n[0], n[2])
        u = (n[2] / h, 0.0, -n[0] / h)
        v = _cross(n, u)
        if v[1] < 0.0:
            v = (-v[0], -v[1], -v[2])
    if sem in _LONG_AXIS_SEM:
        def ext(d: tuple[float, float, float]) -> float:
            vals = [_dot(p, d) for p in pts]
            return max(vals) - min(vals)
        if ext(v) > ext(u) * 1.05:
            u, v = v, (-u[0], -u[1], -u[2])
    return u, v


def _canonical_cycle(seq: tuple[int, ...]) -> tuple[int, ...]:
    """Rotate a cyclic vertex sequence so its smallest ID comes first (preserves winding)."""
    m_idx = min(range(len(seq)), key=lambda idx: seq[idx])
    return seq[m_idx:] + seq[:m_idx]


def _nums_close(a: Any, b: Any, tol: float = 1e-12) -> bool:
    if a is None and b is None:
        return True
    if not (_is_strict_num(a) and _is_strict_num(b)):
        return False
    return abs(float(a) - float(b)) <= tol


def validate_provenance_graph(record: dict[str, Any]) -> None:
    """Enforce a strict connected single-source, single-sink provenance DAG with zero writeback.

    Forbids:
    - Display/Observation -> Authoritative writeback or forbidden authority tags
    - Cycles or dangling parent references
    - Isolated/disconnected nodes or dead branches
    - Multiple or wrong SourceAsset nodes (must have exact single root 'src:city-js')
    - Wrong-building nodes or DisplayGeometry bypassing VectorMember
    """
    _req(record.get("may_write_authoritative") is False, "AUTHORITY_VIOLATION",
         "Display/observation record must set may_write_authoritative=False")
    stage = record.get("stage")
    _req(stage == "DisplayGeometry", "INVALID_STAGE",
         f"Unified building record stage must be 'DisplayGeometry', got {stage!r}")
    _req(record.get("authoritative_source_stage") == "VectorMember", "INVALID_STAGE",
         f"Expected authoritative_source_stage='VectorMember', got {record.get('authoritative_source_stage')!r}")
    auth = record.get("authority")
    _req(_is_nonempty_str(auth), "INVALID_AUTHORITY", "Missing authority tag")
    upper_auth = auth.upper()
    for tok in FORBIDDEN_DERIVED_AUTHORITY_TOKENS:
        _req(tok not in upper_auth, "AUTHORITY_WRITEBACK_FORBIDDEN",
             f"Derived stage {stage} cannot carry authority token {tok} ({auth})")

    building_id = record.get("building_id")
    _req(_is_nonempty_str(building_id), "INVALID_BUILDING_ID", "Missing building_id for provenance validation")
    expected_vm_id = f"vm:{building_id}"
    expected_dg_id = f"dg:{building_id}"

    graph = record.get("provenance_graph")
    _req(isinstance(graph, list) and len(graph) >= 3, "INVALID_PROVENANCE_GRAPH",
         "provenance_graph must be a list containing SourceAsset -> VectorMember -> DisplayGeometry")
    nodes: dict[str, dict[str, Any]] = {}
    for node in graph:
        _req(isinstance(node, dict), "INVALID_PROVENANCE_NODE", "Node must be dict")
        nid = node.get("node_id")
        nst = node.get("stage")
        parents = node.get("parents")
        nauth = node.get("authority")
        _req(_is_nonempty_str(nid) and nid not in nodes, "INVALID_PROVENANCE_NODE",
             f"Missing or duplicate node_id: {nid!r}")
        _req(nst in VALID_STAGES, "INVALID_STAGE", f"Unknown node stage: {nst!r}")
        _req(isinstance(parents, list) and all(_is_nonempty_str(p) for p in parents),
             "INVALID_PROVENANCE_NODE", f"Invalid parents list on {nid}")
        _req(len(parents) == len(set(parents)), "DUPLICATE_PROVENANCE_PARENT",
             f"Duplicate parent entries on {nid}")
        _req(_is_nonempty_str(nauth), "INVALID_AUTHORITY", f"Missing authority on {nid}")
        if nst in DERIVED_STAGES:
            for tok in FORBIDDEN_DERIVED_AUTHORITY_TOKENS:
                _req(tok not in nauth.upper(), "AUTHORITY_WRITEBACK_FORBIDDEN",
                     f"Derived node {nid} ({nst}) has forbidden authority {nauth}")
        nodes[nid] = node

    # 1) Structural edge validation (dangling parents, reverse stage order, authority writeback)
    children_map: dict[str, list[str]] = {nid: [] for nid in nodes}
    for nid, node in nodes.items():
        child_stage = node["stage"]
        child_rank = VALID_STAGES[child_stage]
        for pid in node["parents"]:
            _req(pid in nodes, "DANGLING_PROVENANCE_PARENT",
                 f"Node {nid} references unknown parent {pid!r}")
            parent_stage = nodes[pid]["stage"]
            parent_rank = VALID_STAGES[parent_stage]
            _req(parent_rank <= child_rank, "AUTHORITY_WRITEBACK_FORBIDDEN",
                 f"Reverse stage edge {pid}({parent_stage}) -> {nid}({child_stage}) forbidden")
            if parent_stage in DERIVED_STAGES:
                _req(child_stage in DERIVED_STAGES, "AUTHORITY_WRITEBACK_FORBIDDEN",
                     f"Derived node {pid}({parent_stage}) cannot feed authoritative node {nid}({child_stage})")
            children_map[pid].append(nid)

    # 2) Cycle detection (DFS 3-color)
    color: dict[str, int] = {}

    def dfs(u: str) -> None:
        color[u] = 1
        for p in nodes[u]["parents"]:
            if color.get(p, 0) == 1:
                raise ValidationError("PROVENANCE_CYCLE", f"Cycle detected involving {u} -> {p}")
            if color.get(p, 0) == 0:
                dfs(p)
        color[u] = 2

    for nid in nodes:
        if color.get(nid, 0) == 0:
            dfs(nid)

    # 3) Enforce exact single canonical SourceAsset root, building binding, and zero isolated/wrong-source nodes.
    source_nodes = [nid for nid, n in nodes.items() if n["stage"] == "SourceAsset"]
    _req(source_nodes == [_CANONICAL_SOURCE_NODE_ID], "WRONG_SOURCE_NODE",
         f"Expected exact single SourceAsset node [{_CANONICAL_SOURCE_NODE_ID!r}], got {source_nodes!r}")
    _req(len(nodes[_CANONICAL_SOURCE_NODE_ID]["parents"]) == 0, "WRONG_SOURCE_NODE",
         f"SourceAsset node {_CANONICAL_SOURCE_NODE_ID} must have empty parents")

    _req(expected_vm_id in nodes and nodes[expected_vm_id]["stage"] == "VectorMember",
         "WRONG_SOURCE_NODE", f"Missing required VectorMember node {expected_vm_id!r}")
    _req(expected_dg_id in nodes and nodes[expected_dg_id]["stage"] == "DisplayGeometry",
         "WRONG_SOURCE_NODE", f"Missing required DisplayGeometry sink node {expected_dg_id!r}")

    for nid, node in nodes.items():
        child_stage = node["stage"]
        if child_stage != "SourceAsset":
            _req(len(node["parents"]) >= 1, "ISOLATED_PROVENANCE_NODE",
                 f"Non-source node {nid} ({child_stage}) has no parents")
        if nid.startswith("vm:") and nid != expected_vm_id:
            raise ValidationError("WRONG_SOURCE_NODE", f"Wrong-building VectorMember node {nid!r} for {building_id!r}")
        if nid.startswith("dg:") and nid != expected_dg_id:
            raise ValidationError("WRONG_SOURCE_NODE", f"Wrong-building DisplayGeometry node {nid!r} for {building_id!r}")
        if nid.startswith("src:") and nid != _CANONICAL_SOURCE_NODE_ID:
            raise ValidationError("WRONG_SOURCE_NODE", f"Unexpected source node {nid!r}")
        if child_stage == "DisplayGeometry":
            parent_stages = {nodes[pid]["stage"] for pid in node["parents"]}
            _req("VectorMember" in parent_stages or "CompiledGeometry" in parent_stages,
                 "WRONG_SOURCE_NODE",
                 f"DisplayGeometry node {nid} must descend directly from VectorMember/CompiledGeometry, not {parent_stages}")

    # 4) Strict connectivity: EVERY node must be forward-reachable from src:city-js AND
    #    backward-reachable from dg:<building_id>, and dg:<building_id> must be the unique sink!
    sinks = [nid for nid, ch in children_map.items() if len(ch) == 0]
    _req(sinks == [expected_dg_id], "ISOLATED_PROVENANCE_NODE",
         f"Provenance graph has isolated/dead-end sink(s): {sinks!r} (expected only [{expected_dg_id!r}])")

    fwd_seen: set[str] = set()
    stack = [_CANONICAL_SOURCE_NODE_ID]
    while stack:
        cur = stack.pop()
        if cur not in fwd_seen:
            fwd_seen.add(cur)
            stack.extend(children_map[cur])
    _req(fwd_seen == set(nodes.keys()), "ISOLATED_PROVENANCE_NODE",
         f"Nodes not reachable from {_CANONICAL_SOURCE_NODE_ID}: {sorted(set(nodes.keys()) - fwd_seen)}")

    bwd_seen: set[str] = set()
    stack = [expected_dg_id]
    while stack:
        cur = stack.pop()
        if cur not in bwd_seen:
            bwd_seen.add(cur)
            stack.extend(nodes[cur]["parents"])
    _req(bwd_seen == set(nodes.keys()), "ISOLATED_PROVENANCE_NODE",
         f"Nodes not reaching sink {expected_dg_id}: {sorted(set(nodes.keys()) - bwd_seen)}")


def validate_observation_frame(
    obs: dict[str, Any],
    *,
    expected_world_id: str,
    expected_building_id: str,
    expected_scene_revision: int,
    expected_source_bundle_sha256: str,
) -> None:
    """Validate an observation/camera record against the single source of truth."""
    _req(isinstance(obs, dict), "INVALID_OBSERVATION", "Observation must be dict")
    _req(obs.get("stage") == "ObservationEvidence", "INVALID_OBSERVATION_STAGE",
         f"Expected ObservationEvidence, got {obs.get('stage')!r}")
    _req(obs.get("authority") == "DISPLAY_ONLY", "AUTHORITY_WRITEBACK_FORBIDDEN",
         f"Observation authority must be DISPLAY_ONLY, got {obs.get('authority')!r}")
    _req(obs.get("may_write_authoritative") is False, "AUTHORITY_WRITEBACK_FORBIDDEN",
         "Observation cannot write authoritative state")
    frame = obs.get("frame")
    _req(_is_strict_int(frame) and frame >= 0, "INVALID_FRAME", f"Invalid frame index: {frame!r}")
    _req(obs.get("world_id") == expected_world_id, "WORLD_MISMATCH",
         f"Observation world_id {obs.get('world_id')!r} != {expected_world_id!r}")
    _req(obs.get("building_id") == expected_building_id, "BUILDING_MISMATCH",
         f"Observation building_id {obs.get('building_id')!r} != {expected_building_id!r}")
    _req(_is_strict_int(obs.get("scene_revision")) and obs.get("scene_revision") == expected_scene_revision,
         "REVISION_MISMATCH",
         f"Observation scene_revision {obs.get('scene_revision')!r} != {expected_scene_revision!r}")
    _req(obs.get("source_bundle_sha256") == expected_source_bundle_sha256, "SOURCE_HASH_MISMATCH",
         "Observation source_bundle_sha256 disagrees with unified building record")

    cam = obs.get("camera")
    _req(isinstance(cam, dict), "INVALID_CAMERA", "Missing camera dict")
    for req_vec in ("eye", "target"):
        v = cam.get(req_vec)
        _req(isinstance(v, (list, tuple)) and len(v) == 3 and all(_is_strict_num(x) for x in v),
             "INVALID_CAMERA", f"Missing or invalid camera.{req_vec}")
    _req(math.dist(cam["eye"], cam["target"]) > 1e-9, "INVALID_CAMERA", "camera.eye and camera.target coincide")
    if "up" in cam:
        up = cam["up"]
        _req(isinstance(up, (list, tuple)) and len(up) == 3 and all(_is_strict_num(x) for x in up)
             and math.hypot(*up) > 1e-9, "INVALID_CAMERA", "Invalid camera.up")
    near = cam.get("near")
    far = cam.get("far")
    _req(_is_strict_num(near) and near > 0 and _is_strict_num(far) and near < far,
         "INVALID_CAMERA", "Missing or invalid camera.near/far (require 0 < near < far)")


def _load_binary_buffers(record_dir: Path, record: dict[str, Any]) -> LoadedBuffers:
    buffers_meta = record.get("buffers")
    _req(isinstance(buffers_meta, dict), "INVALID_BUFFERS_META", "buffers must be dict")
    _req(set(buffers_meta.keys()) == set(EXPECTED_BUFFERS.keys()), "MISSING_OR_EXTRA_BUFFERS",
         f"Expected buffer keys {sorted(EXPECTED_BUFFERS)}, got {sorted(buffers_meta)}")

    loaded: dict[str, array.array] = {}
    digests: dict[str, str] = {}
    byte_sizes: dict[str, int] = {}

    for name, (exp_dtype, exp_item_size, typecode, elem_bytes) in EXPECTED_BUFFERS.items():
        meta = buffers_meta[name]
        _req(isinstance(meta, dict), "INVALID_BUFFER_META", f"Buffer {name} meta must be dict")
        _req(meta.get("dtype") == exp_dtype, "INVALID_BUFFER_DTYPE",
             f"Buffer {name} dtype {meta.get('dtype')!r} != {exp_dtype!r}")
        _req(_is_strict_int(meta.get("item_size")) and meta["item_size"] == exp_item_size,
             "INVALID_BUFFER_ITEM_SIZE", f"Buffer {name} item_size mismatch")
        _req(meta.get("endianness") == "little", "INVALID_ENDIANNESS",
             f"Buffer {name} must be little-endian")
        _req(_is_strict_int(meta.get("count")) and meta["count"] > 0,
             "INVALID_BUFFER_COUNT", f"Buffer {name} count must be positive int")
        _req(_is_strict_int(meta.get("element_count")) and meta["element_count"] == meta["count"] * exp_item_size,
             "INVALID_BUFFER_ELEMENT_COUNT", f"Buffer {name} element_count mismatch")
        _req(_is_strict_int(meta.get("bytes")) and meta["bytes"] == meta["element_count"] * elem_bytes,
             "INVALID_BUFFER_BYTES", f"Buffer {name} declared bytes mismatch")
        _req(_is_sha256_hex(meta.get("sha256")), "INVALID_BUFFER_HASH",
             f"Buffer {name} has malformed sha256")
        abs_path = _confined_rel_path(record_dir, meta.get("path"), "INVALID_BUFFER_PATH")
        _req(abs_path.is_file(), "MISSING_BUFFER_FILE", f"Missing binary buffer file: {abs_path}")
        raw = abs_path.read_bytes()
        _req(len(raw) == meta["bytes"], "BUFFER_SIZE_MISMATCH",
             f"Buffer {name} actual bytes {len(raw)} != declared {meta['bytes']}")
        actual_sha = _sha256_bytes(raw)
        _req(actual_sha == meta["sha256"], "BUFFER_HASH_MISMATCH",
             f"Buffer {name} sha256 mismatch: {actual_sha} != {meta['sha256']}")

        arr = array.array(typecode)
        _req(arr.itemsize == elem_bytes, "HOST_TYPE_SIZE_ERROR",
             f"Unexpected array itemsize for {typecode}: {arr.itemsize}")
        arr.frombytes(raw)
        if sys.byteorder != "little":
            arr.byteswap()
        if typecode == "f":
            for idx_f, fv in enumerate(arr):
                if not math.isfinite(fv):
                    raise ValidationError("NONFINITE_BUFFER_VALUE",
                                          f"Buffer {name} contains non-finite value at element {idx_f}")
        loaded[name] = arr
        digests[name] = actual_sha
        byte_sizes[name] = len(raw)

    return LoadedBuffers(
        position=loaded["position"],
        normal=loaded["normal"],
        aCol=loaded["aCol"],
        aUv=loaded["aUv"],
        aSem=loaded["aSem"],
        index=loaded["index"],
        triangle_member=loaded["triangle_member"],
        digests=digests,
        byte_sizes=byte_sizes,
    )


def _validate_source_files(record: dict[str, Any], repo_root: Path | None) -> dict[str, Any]:
    sfiles = record.get("source_files")
    _req(isinstance(sfiles, list) and len(sfiles) == len(REQUIRED_SOURCE_FILES),
         "INVALID_SOURCE_FILES",
         f"source_files must list the exact {len(REQUIRED_SOURCE_FILES)} required source files")
    seen_paths: set[str] = set()
    bundle = hashlib.sha256()
    checked_disk = 0

    for entry in sfiles:
        _req(isinstance(entry, dict), "INVALID_SOURCE_ENTRY", "source_files entry must be dict")
        rel = entry.get("path")
        nbytes = entry.get("bytes")
        sha256 = entry.get("sha256")
        git_blob = entry.get("git_blob_sha1")
        _req(_is_nonempty_str(rel) and rel not in seen_paths and rel in REQUIRED_SOURCE_FILES,
             "INVALID_SOURCE_PATH", f"Unknown or duplicate source file path: {rel!r}")
        _req(_is_strict_int(nbytes) and nbytes > 0, "INVALID_SOURCE_BYTES",
             f"Invalid byte count for {rel}")
        _req(_is_sha256_hex(sha256), "INVALID_SOURCE_HASH", f"Malformed sha256 for {rel}")
        _req(_is_sha1_hex(git_blob), "INVALID_SOURCE_HASH", f"Malformed git_blob_sha1 for {rel}")
        seen_paths.add(rel)

        if repo_root is not None:
            abs_f = _confined_rel_path(repo_root, rel, "INVALID_SOURCE_PATH")
            _req(abs_f.is_file(), "MISSING_SOURCE_FILE", f"Source file not found: {rel}")
            raw = abs_f.read_bytes()
            actual_sha256 = _sha256_bytes(raw)
            actual_blob = _git_blob_sha1(raw)
            _req(len(raw) == nbytes and actual_sha256 == sha256 and actual_blob == git_blob,
                 "SOURCE_HASH_MISMATCH",
                 f"Working-tree file {rel} disagrees with recorded digest ({actual_sha256} vs {sha256})")
            checked_disk += 1

        bundle.update(f"{rel}\0{nbytes}\0{sha256}\n".encode("utf-8"))

    _req(seen_paths == set(REQUIRED_SOURCE_FILES), "MISSING_REQUIRED_SOURCE",
         "source_files set does not match REQUIRED_SOURCE_FILES")

    expected_bundle = bundle.digest().hex()
    _req(record.get("source_bundle_sha256") == expected_bundle, "SOURCE_HASH_MISMATCH",
         f"source_bundle_sha256 mismatch: declared {record.get('source_bundle_sha256')} != recomputed {expected_bundle}")

    return {
        "source_file_count": len(sfiles),
        "verified_on_disk": checked_disk,
        "source_bundle_sha256": expected_bundle,
    }


def _verify_generator_binding(
    record: dict[str, Any],
    repo_root: Path,
    *,
    node_bin: str | None = None,
) -> dict[str, Any]:
    """Independently run planDistrict(seed, count) + generateBuilding(lot, seed) and bind item-by-item."""
    if node_bin is None:
        from .adapters.base import detect_node_binary  # noqa: PLC0415
        node_bin, _ = detect_node_binary()

    seed = record["seed"]
    dcount = record["district_count"]
    building_id = record["building_id"]

    proc = subprocess.run(
        [
            node_bin,
            "--input-type=module",
            "-e",
            _GENERATOR_ORACLE_JS,
            str(repo_root.resolve()),
            str(seed),
            str(dcount),
            str(building_id),
        ],
        cwd=repo_root,
        capture_output=True,
        text=True,
        timeout=30.0,
    )
    _req(proc.returncode == 0, "GENERATOR_EXECUTION_FAILED",
         f"Independent generator oracle failed: {proc.stderr.strip() or proc.returncode}")
    try:
        gen = json.loads(proc.stdout)
    except Exception as exc:
        raise ValidationError("GENERATOR_EXECUTION_FAILED", f"Invalid generator oracle JSON: {exc}") from exc

    _req(gen.get("found") is True, "GENERATOR_BINDING_MISMATCH",
         f"Building {building_id!r} not produced by planDistrict(seed={seed}, count={dcount})")
    _req(record.get("building_id") == gen["building_id"], "GENERATOR_BINDING_MISMATCH",
         f"building_id {record.get('building_id')!r} != generator {gen['building_id']!r}")
    _req(record.get("block") == gen["block"], "GENERATOR_BINDING_MISMATCH",
         f"block {record.get('block')!r} != generator {gen['block']!r}")
    _req(record.get("archetype") == gen["archetype"], "GENERATOR_BINDING_MISMATCH",
         f"archetype {record.get('archetype')!r} != generator {gen['archetype']!r}")
    _req(record.get("palette_colors") == gen["palette_colors"], "GENERATOR_BINDING_MISMATCH",
         "palette_colors disagrees with real generator output")

    rec_lot = record.get("lot")
    gen_lot = gen["lot"]
    _req(isinstance(rec_lot, dict), "GENERATOR_BINDING_MISMATCH", "Missing or invalid record.lot")
    for str_k in ("id", "block", "zone", "archetype"):
        _req(rec_lot.get(str_k) == gen_lot[str_k], "GENERATOR_BINDING_MISMATCH",
             f"lot.{str_k} mismatch: {rec_lot.get(str_k)!r} != {gen_lot[str_k]!r}")
    _req(_is_strict_int(rec_lot.get("seed")) and rec_lot["seed"] == gen_lot["seed"],
         "GENERATOR_BINDING_MISMATCH",
         f"lot.seed mismatch: {rec_lot.get('seed')!r} != {gen_lot['seed']!r}")
    for num_k in ("cx", "cz", "baseY", "x0", "x1", "z0", "z1", "frontYaw", "cornerYaw"):
        _req(_nums_close(rec_lot.get(num_k), gen_lot[num_k]), "GENERATOR_BINDING_MISMATCH",
             f"lot.{num_k} mismatch: {rec_lot.get(num_k)!r} != {gen_lot[num_k]!r}")

    members = record.get("members")
    gen_parts = gen["parts"]
    _req(isinstance(members, list) and len(members) == len(gen_parts), "GENERATOR_BINDING_MISMATCH",
         f"Member count {len(members) if isinstance(members, list) else None} != generator part count {len(gen_parts)}")

    for i, (m, gp) in enumerate(zip(members, gen_parts)):
        mid = m.get("member_id") if isinstance(m, dict) else None
        _req(isinstance(m, dict) and mid == gp["id"], "GENERATOR_BINDING_MISMATCH",
             f"Member {i} ID {mid!r} != generator part ID {gp['id']!r}", member_id=gp["id"])
        _req(m.get("role") == gp["role"], "GENERATOR_BINDING_MISMATCH",
             f"Member role {m.get('role')!r} != generator role {gp['role']!r}", member_id=mid)
        _req(_is_strict_int(m.get("color_hex")) and m["color_hex"] == gp["color"],
             "GENERATOR_BINDING_MISMATCH",
             f"Member color_hex {m.get('color_hex')!r} != generator {gp['color']!r}", member_id=mid)
        _req(m.get("lod_tier") == gp["lod"], "GENERATOR_BINDING_MISMATCH",
             f"Member lod_tier {m.get('lod_tier')!r} != generator {gp['lod']!r}", member_id=mid)
        _req(_nums_close(m.get("emis"), gp["emis"]), "GENERATOR_BINDING_MISMATCH",
             f"Member emis {m.get('emis')!r} != generator {gp['emis']!r}", member_id=mid)
        _req(_nums_close(m.get("room"), gp["room"]), "GENERATOR_BINDING_MISMATCH",
             f"Member room {m.get('room')!r} != generator {gp['room']!r}", member_id=mid)
        _req(_nums_close(m.get("seed_val"), gp["seedVal"]), "GENERATOR_BINDING_MISMATCH",
             f"Member seed_val {m.get('seed_val')!r} != generator {gp['seedVal']!r}", member_id=mid)

        sg = m.get("source_geometry")
        _req(isinstance(sg, dict), "GENERATOR_BINDING_MISMATCH", "Missing source_geometry", member_id=mid)
        _req(
            isinstance(sg.get("origin"), list) and len(sg["origin"]) == 2
            and _nums_close(sg["origin"][0], gp["origin"][0])
            and _nums_close(sg["origin"][1], gp["origin"][1]),
            "GENERATOR_BINDING_MISMATCH", "source_geometry.origin disagrees with generator", member_id=mid,
        )
        _req(_nums_close(sg.get("yaw"), gp["yaw"]), "GENERATOR_BINDING_MISMATCH",
             "source_geometry.yaw disagrees with generator", member_id=mid)
        _req(
            isinstance(sg.get("z"), list) and len(sg["z"]) == 2
            and _nums_close(sg["z"][0], gp["z"][0])
            and _nums_close(sg["z"][1], gp["z"][1]),
            "GENERATOR_BINDING_MISMATCH", "source_geometry.z disagrees with generator", member_id=mid,
        )
        rec_poly = sg.get("poly")
        gen_poly = gp["poly"]
        _req(
            isinstance(rec_poly, list) and len(rec_poly) == len(gen_poly)
            and all(
                isinstance(rp, list) and len(rp) == 2
                and _nums_close(rp[0], gp_pt[0]) and _nums_close(rp[1], gp_pt[1])
                for rp, gp_pt in zip(rec_poly, gen_poly)
            ),
            "GENERATOR_BINDING_MISMATCH", "source_geometry.poly disagrees with generator", member_id=mid,
        )

    return {
        "verified": True,
        "seed": seed,
        "district_count": dcount,
        "building_id": building_id,
        "bound_members": len(gen_parts),
    }


def _expected_member_corners(
    sg: dict[str, Any],
    member_id: str,
) -> tuple[
    list[tuple[float, float, float]],
    tuple[float, float, float, float, float, float],
    int,
    set[tuple[int, ...]],
]:
    _req(isinstance(sg, dict), "INVALID_SOURCE_GEOMETRY", "source_geometry must be dict", member_id=member_id)
    origin = sg.get("origin")
    yaw = sg.get("yaw")
    poly = sg.get("poly")
    z = sg.get("z")
    _req(isinstance(origin, list) and len(origin) == 2 and all(_is_strict_num(v) for v in origin),
         "INVALID_SOURCE_GEOMETRY", "Invalid origin", member_id=member_id)
    _req(_is_strict_num(yaw), "INVALID_SOURCE_GEOMETRY", "Invalid yaw", member_id=member_id)
    _req(isinstance(z, list) and len(z) == 2 and all(_is_strict_num(v) for v in z) and z[0] < z[1],
         "INVALID_SOURCE_GEOMETRY", "Invalid z interval (must satisfy z0 < z1)", member_id=member_id)
    _req(isinstance(poly, list) and len(poly) >= 3, "INVALID_SOURCE_GEOMETRY",
         "poly must have >= 3 vertices", member_id=member_id)
    pts2d = []
    for pt in poly:
        _req(isinstance(pt, list) and len(pt) == 2 and all(_is_strict_num(v) for v in pt),
             "INVALID_SOURCE_GEOMETRY", "Invalid 2D poly vertex", member_id=member_id)
        pts2d.append((float(pt[0]), float(pt[1])))
    area2 = 0.0
    for i in range(len(pts2d)):
        x1, y1 = pts2d[i]
        x2, y2 = pts2d[(i + 1) % len(pts2d)]
        area2 += x1 * y2 - x2 * y1
    _req(abs(area2) > 1e-10, "DEGENERATE_SOURCE_POLY", "Source polygon has zero area", member_id=member_id)

    co = math.cos(float(yaw))
    si = math.sin(float(yaw))
    ox, oz = float(origin[0]), float(origin[1])

    def to_world(ax: float, ay: float, az: float) -> tuple[float, float, float]:
        return (ox + co * ax + si * az, ay, oz - si * ax + co * az)

    n = len(pts2d)
    # Corner indices: 0..n-1 are A (z[0]), n..2n-1 are B (z[1]).
    corners = [to_world(x, y, float(z[0])) for x, y in pts2d] + [to_world(x, y, float(z[1])) for x, y in pts2d]
    xs = [c[0] for c in corners]
    ys = [c[1] for c in corners]
    zs = [c[2] for c in corners]

    # Exact expected oriented face cycles matching web/tw-buildings/city/bake.mjs:84-89:
    #   face([...A].reverse()), face(B), and face([A[i], A[k], B[k], B[i]]) for i=0..n-1
    expected_face_cycles: set[tuple[int, ...]] = {
        _canonical_cycle(tuple(range(n - 1, -1, -1))),
        _canonical_cycle(tuple(range(n, 2 * n))),
    }
    for i in range(n):
        k = (i + 1) % n
        expected_face_cycles.add(_canonical_cycle((i, k, n + k, n + i)))

    return corners, (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)), n, expected_face_cycles


def validate_record_dir(
    record_dir: Path | str,
    *,
    repo_root: Path | str | None = None,
    record_override: dict[str, Any] | None = None,
    node_bin: str | None = None,
    verify_generator: bool = True,
) -> tuple[dict[str, Any], LoadedBuffers, dict[str, Any]]:
    """Load and exhaustively validate a Unified Building Record directory.

    Returns (record_dict, loaded_buffers, validation_summary).
    Raises ValidationError on any schema, hash, generator-binding, LOD offset,
    triangle topology (duplicate/missing face), orphan-vertex, attribute (including
    aSem.y), material, geometry, or provenance DAG violation.
    """
    rdir = Path(record_dir)
    if record_override is not None:
        record = record_override
    else:
        rpath = rdir / "record.json"
        _req(rpath.is_file(), "MISSING_RECORD_JSON", f"Missing {rpath}")
        try:
            record = json.loads(
                rpath.read_text(encoding="utf-8"),
                parse_constant=lambda c: (_ for _ in ()).throw(
                    ValidationError("NONFINITE_JSON", f"Non-finite JSON constant {c}")
                ),
            )
        except ValidationError:
            raise
        except Exception as exc:
            raise ValidationError("INVALID_JSON", f"Failed to parse record.json: {exc}") from exc

    _req(isinstance(record, dict), "INVALID_RECORD", "record must be JSON object")
    _req(record.get("schema") == RECORD_SCHEMA, "INVALID_SCHEMA",
         f"Expected schema {RECORD_SCHEMA!r}, got {record.get('schema')!r}")
    _req(_is_strict_int(record.get("schema_version")) and record["schema_version"] == SCHEMA_VERSION,
         "INVALID_SCHEMA_VERSION", f"Expected schema_version {SCHEMA_VERSION}")
    _req(record.get("units") == "meters", "INVALID_UNITS", f"Expected units='meters', got {record.get('units')!r}")
    _req(record.get("coordinate_basis") == "Y_UP_RIGHT_HANDED", "INVALID_COORDINATE_BASIS",
         f"Unexpected coordinate_basis: {record.get('coordinate_basis')!r}")
    _req(record.get("endianness") == "little", "INVALID_ENDIANNESS", "Record must be little-endian")

    world_id = record.get("world_id")
    building_id = record.get("building_id")
    scene_rev = record.get("scene_revision")
    seed = record.get("seed")
    dcount = record.get("district_count")
    _req(_is_nonempty_str(world_id), "INVALID_WORLD_ID", "Invalid world_id")
    _req(_is_nonempty_str(building_id), "INVALID_BUILDING_ID", "Invalid building_id")
    _req(_is_strict_int(scene_rev) and scene_rev >= 1, "INVALID_SCENE_REVISION",
         f"scene_revision must be positive int, got {scene_rev!r}")
    _req(_is_strict_int(seed) and 0 <= seed <= 0xFFFFFFFF, "INVALID_SEED", f"Invalid seed: {seed!r}")
    _req(_is_strict_int(dcount) and 1 <= dcount <= 30, "INVALID_DISTRICT_COUNT", f"Invalid district_count: {dcount!r}")

    validate_provenance_graph(record)
    repo_path = Path(repo_root) if repo_root is not None else None
    source_summary = _validate_source_files(record, repo_path)
    buffers = _load_binary_buffers(rdir, record)

    vertex_count = len(buffers.position) // 3
    _req(len(buffers.normal) == vertex_count * 3, "ATTRIBUTE_COUNT_MISMATCH", "normal count != vertex_count")
    _req(len(buffers.aCol) == vertex_count * 3, "ATTRIBUTE_COUNT_MISMATCH", "aCol count != vertex_count")
    _req(len(buffers.aUv) == vertex_count * 2, "ATTRIBUTE_COUNT_MISMATCH", "aUv count != vertex_count")
    _req(len(buffers.aSem) == vertex_count * 4, "ATTRIBUTE_COUNT_MISMATCH", "aSem count != vertex_count")

    index_count = len(buffers.index)
    _req(index_count > 0 and index_count % 3 == 0, "INVALID_INDEX_LENGTH",
         f"index_count must be positive multiple of 3, got {index_count}")
    triangle_count = index_count // 3
    _req(len(buffers.triangle_member) == triangle_count, "TRIANGLE_MEMBER_LENGTH_MISMATCH",
         f"triangle_member length {len(buffers.triangle_member)} != triangle_count {triangle_count}")

    for pos_i, vi in enumerate(buffers.index):
        if vi >= vertex_count:
            raise ValidationError("INDEX_OUT_OF_RANGE",
                                  f"index[{pos_i}]={vi} >= vertex_count={vertex_count}")

    # Validate LOD tiers metadata
    lod_tiers = record.get("lod_tiers")
    _req(isinstance(lod_tiers, dict), "INVALID_LOD_TIERS", "lod_tiers must be dict")
    _req(lod_tiers.get("order") == ["macro", "detail"], "INVALID_LOD_ORDER",
         f"lod_tiers.order must be ['macro', 'detail'], got {lod_tiers.get('order')!r}")
    macro_meta = lod_tiers.get("macro")
    detail_meta = lod_tiers.get("detail")
    _req(isinstance(macro_meta, dict) and isinstance(detail_meta, dict), "INVALID_LOD_TIERS",
         "macro/detail tier metadata required")
    for tier_name, tm in (("macro", macro_meta), ("detail", detail_meta)):
        for k in ("index_offset", "index_count", "triangle_count", "member_count"):
            _req(_is_strict_int(tm.get(k)) and tm[k] >= 0, "INVALID_LOD_TIERS",
                 f"Invalid {tier_name}.{k}: {tm.get(k)!r}")
        _req(tm["index_count"] % 3 == 0 and tm["triangle_count"] == tm["index_count"] // 3,
             "INVALID_LOD_TIERS", f"Inconsistent {tier_name} triangle/index count")

    _req(macro_meta["index_offset"] == 0, "INVALID_LOD_OFFSET",
         f"macro.index_offset must be 0, got {macro_meta['index_offset']}")
    _req(detail_meta["index_offset"] == macro_meta["index_count"], "INVALID_LOD_OFFSET",
         f"detail.index_offset {detail_meta['index_offset']} != macro.index_count {macro_meta['index_count']}")
    _req(macro_meta["index_count"] + detail_meta["index_count"] == index_count, "LOD_INDEX_SUM_MISMATCH",
         f"macro+detail index counts != total index_count ({index_count})")

    palette_colors = record.get("palette_colors")
    _req(isinstance(palette_colors, list) and all(_is_strict_int(c) and 0 <= c <= 0xFFFFFF for c in palette_colors),
         "INVALID_PALETTE_COLORS", "palette_colors must be list of 24-bit hex ints")
    bkey = compute_building_key(palette_colors)

    members = record.get("members")
    _req(isinstance(members, list) and len(members) > 0, "EMPTY_MEMBER_BATCH",
         "members must be a non-empty list")
    member_count = len(members)

    tri_owner_seen = bytearray(triangle_count)
    vertex_seen = bytearray(vertex_count)
    seen_ids: set[str] = set()
    tier_member_counts = {"macro": 0, "detail": 0}
    tier_tri_counts = {"macro": 0, "detail": 0}
    role_counts: dict[str, int] = {}
    sem_counts: dict[str, int] = {}
    global_lo = [math.inf, math.inf, math.inf]
    global_hi = [-math.inf, -math.inf, -math.inf]
    max_vertex_pos_err = 0.0
    max_normal_err = 0.0
    max_albedo_err = 0.0
    max_uv_err = 0.0
    max_asem_y_err = 0.0

    pos_arr = buffers.position
    nor_arr = buffers.normal
    col_arr = buffers.aCol
    uv_arr = buffers.aUv
    sem_arr = buffers.aSem
    idx_arr = buffers.index
    tmem_arr = buffers.triangle_member

    for i, m in enumerate(members):
        _req(isinstance(m, dict), "INVALID_MEMBER", f"Member {i} must be dict")
        mid = m.get("member_id")
        _req(_is_nonempty_str(mid), "INVALID_MEMBER_ID", f"Invalid member_id at index {i}")
        _req(_is_strict_int(m.get("member_index")) and m["member_index"] == i, "MEMBER_INDEX_MISMATCH",
             f"member_index mismatch: {m.get('member_index')} != {i}", member_id=mid)
        _req(mid not in seen_ids, "DUPLICATE_MEMBER_ID", f"Duplicate member_id {mid}", member_id=mid)
        seen_ids.add(mid)
        _req(mid.startswith(building_id + "/"), "BUILDING_OWNERSHIP_MISMATCH",
             f"member_id does not start with building prefix {building_id}/", member_id=mid)
        _req(m.get("building_id") == building_id, "BUILDING_OWNERSHIP_MISMATCH",
             f"member building_id {m.get('building_id')!r} != {building_id!r}", member_id=mid)
        _req(m.get("world_id") == world_id, "WORLD_MISMATCH",
             f"member world_id {m.get('world_id')!r} != {world_id!r}", member_id=mid)
        _req(_is_strict_int(m.get("scene_revision")) and m["scene_revision"] == scene_rev,
             "REVISION_MISMATCH",
             f"member scene_revision {m.get('scene_revision')!r} != {scene_rev!r}", member_id=mid)

        # Validate per-member provenance (rejects forged Display -> Authoritative member provenance)
        mprov = m.get("provenance")
        _req(isinstance(mprov, dict), "INVALID_MEMBER_PROVENANCE", "Missing member.provenance", member_id=mid)
        _req(mprov.get("stage") == "DisplayGeometry" and mprov.get("parent_stage") == "VectorMember",
             "AUTHORITY_WRITEBACK_FORBIDDEN",
             f"Invalid member.provenance stages: {mprov.get('stage')!r} <- {mprov.get('parent_stage')!r}",
             member_id=mid)
        _req(_is_strict_int(mprov.get("source_part_index")) and mprov["source_part_index"] == i,
             "INVALID_MEMBER_PROVENANCE", "member.provenance.source_part_index mismatch", member_id=mid)

        tier = m.get("lod_tier")
        _req(tier in ("macro", "detail"), "INVALID_LOD_TIER", f"Invalid lod_tier {tier!r}", member_id=mid)

        role = m.get("role")
        _req(_is_nonempty_str(role) and role not in ("macro", "detail") and role in CITY_ROLE_SEM,
             "INVALID_MATERIAL_ROLE", f"Invalid or tier-confused material role {role!r}", member_id=mid)
        sem_id = m.get("sem_id")
        _req(_is_strict_int(sem_id) and sem_id == CITY_ROLE_SEM[role], "ROLE_SEM_MISMATCH",
             f"sem_id {sem_id!r} != CITY_ROLE_SEM[{role!r}]={CITY_ROLE_SEM[role]}", member_id=mid)

        color_hex = m.get("color_hex")
        _req(_is_strict_int(color_hex) and 0 <= color_hex <= 0xFFFFFF, "INVALID_COLOR_HEX",
             f"Invalid color_hex {color_hex!r}", member_id=mid)
        emis = m.get("emis")
        room = m.get("room")
        seed_val = m.get("seed_val")
        _req(_is_strict_num(emis) and _is_strict_num(room), "INVALID_SEM_FIELDS",
             "Non-finite emis/room", member_id=mid)
        _req(seed_val is None or _is_strict_num(seed_val), "INVALID_SEM_FIELDS",
             f"Invalid seed_val: {seed_val!r}", member_id=mid)
        expected_seed01 = float(seed_val) if seed_val is not None else compute_unit_seed(mid)

        expected_alb = compute_urban_albedo(role, color_hex, bkey)
        rec_alb = m.get("albedo_linear")
        _req(isinstance(rec_alb, list) and len(rec_alb) == 3 and all(_is_strict_num(x) for x in rec_alb),
             "INVALID_ALBEDO", "Invalid albedo_linear", member_id=mid)
        for ch in range(3):
            err_c = abs(rec_alb[ch] - expected_alb[ch])
            _req(err_c <= 1e-5, "MATERIAL_ALBEDO_MISMATCH",
                 f"Recorded albedo_linear[{ch}]={rec_alb[ch]} != expected {expected_alb[ch]} (possible material/color swap)",
                 member_id=mid)

        # Verify tier-local -> global LOD index range
        tlr = m.get("tier_local_index_range")
        gir = m.get("global_index_range")
        tr = m.get("triangle_range")
        tc = m.get("triangle_count")
        _req(isinstance(tlr, list) and len(tlr) == 2 and all(_is_strict_int(x) for x in tlr),
             "INVALID_LOD_RANGE", "Invalid tier_local_index_range", member_id=mid)
        _req(isinstance(gir, list) and len(gir) == 2 and all(_is_strict_int(x) for x in gir),
             "INVALID_LOD_RANGE", "Invalid global_index_range", member_id=mid)
        _req(isinstance(tr, list) and len(tr) == 2 and all(_is_strict_int(x) for x in tr),
             "INVALID_TRIANGLE_RANGE", "Invalid triangle_range", member_id=mid)

        tier_offset = macro_meta["index_offset"] if tier == "macro" else detail_meta["index_offset"]
        tier_len = macro_meta["index_count"] if tier == "macro" else detail_meta["index_count"]
        ls, le = tlr
        gs, ge = gir
        _req(0 <= ls < le <= tier_len and (le - ls) % 3 == 0, "INVALID_LOD_RANGE",
             f"tier_local_index_range [{ls}, {le}) invalid for tier {tier} len {tier_len}", member_id=mid)
        _req(gs == tier_offset + ls and ge == tier_offset + le, "LOD_OFFSET_MISMATCH",
             f"global_index_range [{gs}, {ge}) != tier_offset({tier_offset}) + [{ls}, {le})", member_id=mid)
        _req(0 <= gs < ge <= index_count, "GLOBAL_RANGE_OUT_OF_BOUNDS",
             f"global_index_range [{gs}, {ge}) out of [0, {index_count})", member_id=mid)
        _req(tr == [gs // 3, ge // 3] and _is_strict_int(tc) and tc == (ge - gs) // 3,
             "TRIANGLE_RANGE_MISMATCH", "triangle_range/triangle_count disagrees with global_index_range",
             member_id=mid)

        # Check source_geometry corners and expected closed extruded prism face set & triangle count
        corners, expected_aabb, poly_n, expected_face_cycles = _expected_member_corners(m.get("source_geometry"), mid)
        expected_prism_tris = 4 * poly_n - 4
        _req(tc == expected_prism_tris, "DROPPED_OR_EXTRA_MEMBER_FACES",
             f"Member triangle_count={tc} != expected closed prism triangles {expected_prism_tris} for {poly_n}-gon",
             member_id=mid)
        corners_hit = [False] * len(corners)

        tier_member_counts[tier] += 1
        tier_tri_counts[tier] += tc
        role_counts[role] = role_counts.get(role, 0) + 1
        sem_key = str(sem_id)
        sem_counts[sem_key] = sem_counts.get(sem_key, 0) + 1

        # Verify every triangle, attribute (including aSem.y!), and manifold half-edge topology
        lo = [math.inf, math.inf, math.inf]
        hi = [-math.inf, -math.inf, -math.inf]
        face_tris: dict[int, list[tuple[int, int, int]]] = {}
        vert_to_corner: dict[int, int] = {}
        directed_edges: Counter[tuple[int, int]] = Counter()

        for tri in range(tr[0], tr[1]):
            _req(tri_owner_seen[tri] == 0, "DUPLICATE_TRIANGLE_OWNERSHIP",
                 f"Triangle {tri} claimed by multiple members", member_id=mid)
            tri_owner_seen[tri] = 1
            _req(tmem_arr[tri] == i, "TRIANGLE_MEMBER_MAP_MISMATCH",
                 f"triangle_member[{tri}]={tmem_arr[tri]} != member_index {i}", member_id=mid)

            i0 = idx_arr[tri * 3]
            i1 = idx_arr[tri * 3 + 1]
            i2 = idx_arr[tri * 3 + 2]
            face_tris.setdefault(i0, []).append((i0, i1, i2))

            p0 = (pos_arr[i0 * 3], pos_arr[i0 * 3 + 1], pos_arr[i0 * 3 + 2])
            p1 = (pos_arr[i1 * 3], pos_arr[i1 * 3 + 1], pos_arr[i1 * 3 + 2])
            p2 = (pos_arr[i2 * 3], pos_arr[i2 * 3 + 1], pos_arr[i2 * 3 + 2])

            e1 = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
            e2 = (p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2])
            cn = _cross(e1, e2)
            cn_len = math.hypot(cn[0], cn[1], cn[2])
            _req(cn_len > 1e-10, "DEGENERATE_BAKED_TRIANGLE",
                 f"Triangle {tri} has zero/degenerate area", member_id=mid)
            fn = (cn[0] / cn_len, cn[1] / cn_len, cn[2] / cn_len)

            tri_corners: list[int] = []
            for vi, pt in ((i0, p0), (i1, p1), (i2, p2)):
                vertex_seen[vi] = 1
                for ax in range(3):
                    if pt[ax] < lo[ax]:
                        lo[ax] = pt[ax]
                    if pt[ax] > hi[ax]:
                        hi[ax] = pt[ax]
                    if pt[ax] < global_lo[ax]:
                        global_lo[ax] = pt[ax]
                    if pt[ax] > global_hi[ax]:
                        global_hi[ax] = pt[ax]

                best_c_idx = -1
                min_corner_d = math.inf
                for c_idx, c_pt in enumerate(corners):
                    d_c = math.dist(pt, c_pt)
                    if d_c < min_corner_d:
                        min_corner_d = d_c
                        best_c_idx = c_idx
                if min_corner_d > max_vertex_pos_err:
                    max_vertex_pos_err = min_corner_d
                _req(min_corner_d <= 2e-4, "BAKED_SOURCE_GEOMETRY_MISMATCH",
                     f"Baked vertex {vi} pos {pt} deviates {min_corner_d:.6g}m from source_geometry corners",
                     member_id=mid)
                corners_hit[best_c_idx] = True
                vert_to_corner[vi] = best_c_idx
                tri_corners.append(best_c_idx)

                # Verify normal
                nv = (nor_arr[vi * 3], nor_arr[vi * 3 + 1], nor_arr[vi * 3 + 2])
                n_err = math.dist(nv, fn)
                if n_err > max_normal_err:
                    max_normal_err = n_err
                _req(n_err <= 5e-4, "BAKED_NORMAL_MISMATCH",
                     f"Vertex {vi} normal {nv} disagrees with triangle normal {fn} (err={n_err:.6g})",
                     member_id=mid)

                # Verify aCol (catches material swap!)
                cv = (col_arr[vi * 3], col_arr[vi * 3 + 1], col_arr[vi * 3 + 2])
                c_err = max(abs(cv[0] - expected_alb[0]), abs(cv[1] - expected_alb[1]), abs(cv[2] - expected_alb[2]))
                if c_err > max_albedo_err:
                    max_albedo_err = c_err
                _req(c_err <= 1e-5, "BAKED_ACOL_MISMATCH",
                     f"Vertex {vi} aCol {cv} != expected {expected_alb} for role={role}", member_id=mid)

                # Verify ALL 4 channels of aSem: (sem_id, seed01, emis, room)!
                sv0 = sem_arr[vi * 4]
                sv1 = sem_arr[vi * 4 + 1]
                sv2 = sem_arr[vi * 4 + 2]
                sv3 = sem_arr[vi * 4 + 3]
                y_err = abs(sv1 - expected_seed01)
                if y_err > max_asem_y_err:
                    max_asem_y_err = y_err
                _req(abs(sv0 - sem_id) <= 1e-6, "BAKED_ASEM_MISMATCH",
                     f"Vertex {vi} aSem.x={sv0} != sem_id={sem_id}", member_id=mid)
                _req(y_err <= 1e-6, "BAKED_ASEM_Y_MISMATCH",
                     f"Vertex {vi} aSem.y={sv1} != expected seed01={expected_seed01}", member_id=mid)
                _req(abs(sv2 - float(emis)) <= 1e-5 and abs(sv3 - float(room)) <= 1e-5,
                     "BAKED_ASEM_MISMATCH", f"Vertex {vi} aSem emis/room mismatch", member_id=mid)

            # Record directed geometric half-edges on analytic corner IDs
            c0, c1, c2 = tri_corners
            _req(len({c0, c1, c2}) == 3, "DEGENERATE_BAKED_TRIANGLE",
                 f"Triangle {tri} collapses onto repeated analytic corners {tri_corners}", member_id=mid)
            directed_edges[(c0, c1)] += 1
            directed_edges[(c1, c2)] += 1
            directed_edges[(c2, c0)] += 1

        # Exact closed oriented 2-manifold check: every directed edge occurs once with one opposite!
        for (cu, cv), cnt in directed_edges.items():
            _req(cnt == 1 and directed_edges.get((cv, cu), 0) == 1, "DUPLICATE_OR_MISSING_FACE_TOPOLOGY",
                 f"Non-manifold / duplicate / missing face edge ({cu}->{cv}): count={cnt}, opp={directed_edges.get((cv, cu), 0)}",
                 member_id=mid)

        # Ensure EVERY source corner was realized
        _req(all(corners_hit), "MISSING_SOURCE_CORNERS",
             f"Only {sum(corners_hit)}/{len(corners)} source corners realized in baked vertices", member_id=mid)

        # Verify exact 1-to-1 bijection between baked faces and the expected n+2 oriented prism faces,
        # exact fan triangulation, AND exact world-meter UV projection on EVERY vertex (zero skips!).
        _req(len(face_tris) == poly_n + 2, "BAKED_FACE_COUNT_MISMATCH",
             f"Expected {poly_n + 2} baked faces for {poly_n}-gon prism, got {len(face_tris)}",
             member_id=mid)
        seen_face_cycles: set[tuple[int, ...]] = set()
        for v_root, f_tris in face_tris.items():
            v_set = {v for t in f_tris for v in t}
            ordered_vs = sorted(v_set)
            flen = len(ordered_vs)
            _req(flen >= 3 and ordered_vs[0] == v_root
                 and ordered_vs == list(range(v_root, v_root + flen)),
                 "INVALID_FACE_FAN_TOPOLOGY",
                 f"Non-canonical face fan vertices starting at {v_root}: {ordered_vs}", member_id=mid)
            expected_fan = [(v_root, v_root + j, v_root + j + 1) for j in range(1, flen - 1)]
            _req(f_tris == expected_fan, "INVALID_FACE_FAN_TOPOLOGY",
                 f"Face triangles {f_tris} != canonical fan {expected_fan}", member_id=mid)

            cycle = _canonical_cycle(tuple(vert_to_corner[vi] for vi in ordered_vs))
            _req(cycle in expected_face_cycles, "DUPLICATE_OR_MISSING_FACE_TOPOLOGY",
                 f"Face corner cycle {cycle} does not match any expected oriented prism face", member_id=mid)
            _req(cycle not in seen_face_cycles, "DUPLICATE_OR_MISSING_FACE_TOPOLOGY",
                 f"Duplicate baked face cycle {cycle}", member_id=mid)
            seen_face_cycles.add(cycle)

            face_verts = [
                (pos_arr[vi * 3], pos_arr[vi * 3 + 1], pos_arr[vi * 3 + 2])
                for vi in ordered_vs
            ]
            f_nv = (nor_arr[v_root * 3], nor_arr[v_root * 3 + 1], nor_arr[v_root * 3 + 2])
            u_dir, v_dir = _face_basis(f_nv, sem_id, face_verts)
            for vi, fpt in zip(ordered_vs, face_verts):
                eu = _dot(fpt, u_dir)
                ev = _dot(fpt, v_dir)
                au = uv_arr[vi * 2]
                av = uv_arr[vi * 2 + 1]
                u_err = max(abs(au - eu), abs(av - ev))
                if u_err > max_uv_err:
                    max_uv_err = u_err
                _req(u_err <= 2e-4, "BAKED_AUV_MISMATCH",
                     f"Vertex {vi} aUv ({au},{av}) != expected ({eu},{ev})", member_id=mid)

        _req(seen_face_cycles == expected_face_cycles, "DUPLICATE_OR_MISSING_FACE_TOPOLOGY",
             f"Missing expected prism face(s): {expected_face_cycles - seen_face_cycles}", member_id=mid)

        # Verify recorded baked_aabb matches BOTH binary positions AND transformed source_geometry AABB
        ba = m.get("baked_aabb")
        _req(isinstance(ba, dict) and isinstance(ba.get("lo"), list) and isinstance(ba.get("hi"), list)
             and len(ba["lo"]) == 3 and len(ba["hi"]) == 3
             and all(_is_strict_num(x) for x in ba["lo"] + ba["hi"]),
             "INVALID_BAKED_AABB", "Malformed baked_aabb", member_id=mid)
        for ax in range(3):
            _req(abs(ba["lo"][ax] - lo[ax]) <= 1e-5 and abs(ba["hi"][ax] - hi[ax]) <= 1e-5,
                 "BAKED_AABB_MISMATCH",
                 f"baked_aabb disagrees with actual position.f32 bounds on axis {ax}", member_id=mid)
            _req(abs(lo[ax] - expected_aabb[ax]) <= 2e-4 and abs(hi[ax] - expected_aabb[ax + 3]) <= 2e-4,
                 "SOURCE_AABB_MISMATCH",
                 f"position.f32 bounds disagree with source_geometry AABB on axis {ax}", member_id=mid)

    # Ensure zero missing/uncovered triangles AND zero orphan/unreferenced vertices!
    missing_tris = [t for t, seen in enumerate(tri_owner_seen) if seen == 0]
    _req(len(missing_tris) == 0, "MISSING_TRIANGLES",
         f"{len(missing_tris)} triangles in index.u32 have no owning member (first={missing_tris[:5]})")
    orphan_verts = [v for v, seen in enumerate(vertex_seen) if seen == 0]
    _req(len(orphan_verts) == 0, "ORPHAN_VERTICES",
         f"{len(orphan_verts)} unreferenced vertices found in vertex buffers (first={orphan_verts[:5]})")

    # Verify LOD tier member/triangle tallies match actual members
    _req(tier_member_counts["macro"] == macro_meta["member_count"]
         and tier_member_counts["detail"] == detail_meta["member_count"],
         "LOD_MEMBER_COUNT_MISMATCH",
         f"Actual tier member counts {tier_member_counts} disagree with lod_tiers metadata")
    _req(tier_tri_counts["macro"] == macro_meta["triangle_count"]
         and tier_tri_counts["detail"] == detail_meta["triangle_count"],
         "LOD_TRIANGLE_COUNT_MISMATCH",
         f"Actual tier triangle counts {tier_tri_counts} disagree with lod_tiers metadata")

    # Strictly verify EVERY field of geometry_summary
    gs_meta = record.get("geometry_summary")
    _req(isinstance(gs_meta, dict), "INVALID_GEOMETRY_SUMMARY", "geometry_summary must be dict")
    expected_vbytes = sum(buffers.byte_sizes[k] for k in ("position", "normal", "aCol", "aUv", "aSem"))
    expected_ibytes = buffers.byte_sizes["index"]
    _req(
        _is_strict_int(gs_meta.get("vertex_count")) and gs_meta["vertex_count"] == vertex_count
        and _is_strict_int(gs_meta.get("index_count")) and gs_meta["index_count"] == index_count
        and _is_strict_int(gs_meta.get("triangle_count")) and gs_meta["triangle_count"] == triangle_count
        and _is_strict_int(gs_meta.get("member_count")) and gs_meta["member_count"] == member_count
        and _is_strict_int(gs_meta.get("vertex_bytes")) and gs_meta["vertex_bytes"] == expected_vbytes
        and _is_strict_int(gs_meta.get("index_bytes")) and gs_meta["index_bytes"] == expected_ibytes
        and _is_strict_int(gs_meta.get("total_cpu_geometry_bytes"))
        and gs_meta["total_cpu_geometry_bytes"] == expected_vbytes + expected_ibytes
        and gs_meta.get("role_counts") == role_counts
        and _is_strict_int(gs_meta.get("distinct_role_count")) and gs_meta["distinct_role_count"] == len(role_counts)
        and gs_meta.get("sem_counts") == sem_counts
        and _is_strict_int(gs_meta.get("distinct_sem_count")) and gs_meta["distinct_sem_count"] == len(sem_counts),
        "GEOMETRY_SUMMARY_MISMATCH",
        "geometry_summary counts/bytes/roles disagree with verified binary buffers",
    )
    g_lo = gs_meta.get("aabb_lo")
    g_hi = gs_meta.get("aabb_hi")
    _req(
        isinstance(g_lo, list) and len(g_lo) == 3 and all(_is_strict_num(x) for x in g_lo)
        and isinstance(g_hi, list) and len(g_hi) == 3 and all(_is_strict_num(x) for x in g_hi)
        and all(abs(g_lo[ax] - global_lo[ax]) <= 1e-4 and abs(g_hi[ax] - global_hi[ax]) <= 1e-4 for ax in range(3)),
        "GEOMETRY_SUMMARY_AABB_MISMATCH",
        "geometry_summary aabb_lo/aabb_hi disagrees with actual position.f32 bounds",
    )

    # Independent real generator binding (Item 1: execute planDistrict + generateBuilding from exact baseline!)
    generator_binding: dict[str, Any] = {"verified": False}
    if repo_path is not None and verify_generator:
        generator_binding = _verify_generator_binding(record, repo_path, node_bin=node_bin)

    summary = {
        "valid": True,
        "world_id": world_id,
        "building_id": building_id,
        "scene_revision": scene_rev,
        "member_count": member_count,
        "vertex_count": vertex_count,
        "index_count": index_count,
        "triangle_count": triangle_count,
        "macro_members": tier_member_counts["macro"],
        "detail_members": tier_member_counts["detail"],
        "macro_triangles": tier_tri_counts["macro"],
        "detail_triangles": tier_tri_counts["detail"],
        "distinct_role_count": len(role_counts),
        "role_counts": role_counts,
        "max_vertex_pos_error_m": max_vertex_pos_err,
        "max_normal_error": max_normal_err,
        "max_albedo_error": max_albedo_err,
        "max_uv_error_m": max_uv_err,
        "max_asem_y_error": max_asem_y_err,
        "buffer_digests": buffers.digests,
        "buffer_bytes": buffers.byte_sizes,
        "total_binary_bytes": sum(buffers.byte_sizes.values()),
        "source_verification": source_summary,
        "generator_binding": generator_binding,
    }
    return record, buffers, summary
