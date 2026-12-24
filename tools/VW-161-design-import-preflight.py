#!/usr/bin/env python3
"""[VW-161] Standalone preflight validator for design-model building member JSON.

Reuses existing Vector World backend modules without modifying production code:
  - engine/vector_structure_shapes.py (KINDS, MAX_BOX_CELLS, compile_shape)
  - engine/bonded_structure.py        (MATERIAL, MAX_MEMBERS, MAX_EDGES, MAX_SAMPLES)
  - engine/building_frames.py         (rigid_basis)

Never converts unsupported geometry into fallback/random boxes.
Reports exact rejection codes, real opening checks, overlap checks, budget
estimates (including VEC1 wire bytes = 24 + 18 * cells), and elapsed time in ms.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import struct
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
ENGINE_DIR = REPO_ROOT / "engine"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from bonded_structure import MATERIAL as BONDED_MATERIALS  # noqa: E402
from bonded_structure import MAX_EDGES, MAX_MEMBERS, MAX_SAMPLES  # noqa: E402
from building_frames import rigid_basis  # noqa: E402
from vector_structure_shapes import KINDS as SUPPORTED_SHAPES  # noqa: E402
from vector_structure_shapes import MAX_BOX_CELLS, LatticeShape, compile_shape
from voxel_scale_tiers import ENV_MAX_SCALE, encode_env_scale_byte
from surface_catalog import BASE_IDS, URBAN_ROWS  # noqa: E402

SCHEMA_VERSION = "vw-design-import/1"
SUPPORTED_UNITS = "m"
SUPPORTED_COORD_FRAME = "y_up_rhs"
VEC1_HEADER_BYTES = 24
VEC1_BYTES_PER_VOXEL = 18  # isolated full env position+rgba+mat16 only
GEOMETRY_EPS_M = 1e-6
ROOT_KEYS = frozenset({"schema_version","units","coord_frame","bldg_id","cell_size_m","forward_dir","zero_center_m","members"})
MEMBER_KEYS = frozenset({"member_id","source_id","role","shape","material","surface_name","color","origin_m","size_m","turns","mirror","wall","door"})

ALLOWED_ROLES = frozenset({
    "foundation",
    "base",
    "slab",
    "column",
    "beam",
    "lintel",
    "wall",
    "cladding",
    "glazing",
    "door_frame",
    "window_frame",
    "brace",
    "wedge",
    "roof",
    "angle",
    "trim",
    "balcony",
    "stair",
    "furniture",
})

OPENING_ROLES = frozenset({"door_frame", "window_frame"})


def _is_num(value: Any) -> bool:
    try:return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))
    except (OverflowError, ValueError):return False


def _vec3(value: Any) -> tuple[float, float, float] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return None
    if not all(_is_num(v) for v in value):
        return None
    return (float(value[0]), float(value[1]), float(value[2]))


def _int_vec3(value: Any, default: tuple[int, int, int] = (0, 0, 0)) -> tuple[int, int, int] | None:
    if value is None:
        return default
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return None
    if not all(type(v) is int for v in value):
        return None
    return (int(value[0]), int(value[1]), int(value[2]))


def _bool_vec3(value: Any) -> tuple[bool, bool, bool] | None:
    if value is None:
        return (False, False, False)
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return None
    if not all(type(v) is bool for v in value):
        return None
    return (value[0], value[1], value[2])


def _canonical_sha256(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _frame_opening_cells(
    size_cells: tuple[int, int, int],
    origin_cells: tuple[int, int, int],
    turns: tuple[int, int, int],
    mirror: tuple[bool, bool, bool],
    wall: int,
    door: bool,
    compiled: LatticeShape,
) -> tuple[set[tuple[int, int, int]], tuple[int, int]]:
    """Compute true through-opening interior cells in world lattice coordinates.

    Matches vector_structure_shapes._transform exactly so rotated/mirrored frames
    have their real opening voids checked without guessing.
    """
    from vector_structure_shapes import _transform

    w, h, d = size_cells
    y_start = 0 if door else wall
    y_end = h - wall
    x_start = wall
    x_end = w - wall
    local_void = [
        (x, y, z)
        for x in range(x_start, x_end)
        for y in range(y_start, y_end)
        for z in range(d)
    ]
    if not local_void:
        return set(), (0, 0)

    # Align transformed bounding box min with origin_cells using compiled solid reference.
    raw_solid = [
        _transform((x, y, z), mirror, turns)
        for x in range(w)
        for y in range(h)
        for z in range(d)
        if not (x_start <= x < x_end and y_start <= y < y_end)
    ]
    min_raw = (
        min(p[0] for p in raw_solid),
        min(p[1] for p in raw_solid),
        min(p[2] for p in raw_solid),
    )
    shift = (
        origin_cells[0] - min_raw[0],
        origin_cells[1] - min_raw[1],
        origin_cells[2] - min_raw[2],
    )
    void_cells = {
        (t[0] + shift[0], t[1] + shift[1], t[2] + shift[2])
        for p in local_void
        for t in (_transform(p, mirror, turns),)
    }
    # Sanity invariant: void must never intersect compiled solid cells.
    if void_cells.intersection(compiled.cells):
        raise ValueError("internal opening alignment mismatch with compiled frame")
    return void_cells, (x_end - x_start, y_end - y_start)


def validate_design_bundle(
    payload: dict[str, Any],
    *,
    max_quantization_error_m: float = GEOMETRY_EPS_M,
    strict_budget: bool = True,
) -> dict[str, Any]:
    """Validate a design-model building member JSON payload without silent fallback."""
    t0 = time.perf_counter()
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    def add_error(code: str, message: str, member_id: str | None = None, **extra: Any) -> None:
        item: dict[str, Any] = {"code": code, "message": message}
        if member_id is not None:
            item["member_id"] = member_id
        item.update(extra)
        errors.append(item)

    if not isinstance(payload, dict):
        add_error("INVALID_ROOT", "payload must be a JSON object")
        return {
            "accepted": False,
            "status": "REJECT",
            "errors": errors,
            "warnings": warnings,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 3),
        }

    if not _is_num(max_quantization_error_m) or not 0 <= max_quantization_error_m <= GEOMETRY_EPS_M:
        add_error("INVALID_TOLERANCE","Exact preflight tolerance must be <=1 micrometre")
        max_quantization_error_m=GEOMETRY_EPS_M
    if extra_keys:=set(payload)-ROOT_KEYS:
        add_error("UNSUPPORTED_ROOT_FIELDS",f"Unsupported input fields: {sorted(extra_keys)}")
    # 1. Version & unit / coordinate frame fields
    schema_version = payload.get("schema_version")
    if schema_version != SCHEMA_VERSION:
        add_error(
            "INVALID_VERSION",
            f"schema_version must be {SCHEMA_VERSION!r}, got {schema_version!r}",
        )
    units = payload.get("units")
    if units != SUPPORTED_UNITS:
        add_error("INVALID_UNITS", f"units must be {SUPPORTED_UNITS!r}, got {units!r}")

    coord_frame = payload.get("coord_frame")
    if coord_frame != SUPPORTED_COORD_FRAME:
        add_error(
            "INVALID_COORD_FRAME",
            f"coord_frame must be {SUPPORTED_COORD_FRAME!r}, got {coord_frame!r}",
        )

    bldg_id = payload.get("bldg_id")
    if not isinstance(bldg_id, str) or not bldg_id.strip():
        add_error("MISSING_BLDG_ID", "bldg_id must be a non-empty string")

    cell_size_m = payload.get("cell_size_m")
    if not _is_num(cell_size_m) or float(cell_size_m) <= 0.0:
        add_error("INVALID_CELL_SIZE", "cell_size_m must be a finite positive number")
        cell_size = 0.0
    else:
        cell_size = float(cell_size_m)
        byte=encode_env_scale_byte(cell_size)
        if abs(byte*ENV_MAX_SCALE/255-cell_size)>GEOMETRY_EPS_M:
            add_error("VEC1_CELL_QUANTIZATION",f"authored cell {cell_size} differs from decoded byte {byte}: {byte*ENV_MAX_SCALE/255}")
        if not (ENV_MAX_SCALE/255 <= cell_size <= ENV_MAX_SCALE):cell_size=0.0
    zero_center=_vec3(payload.get("zero_center_m",[0.,0.,0.]))
    if zero_center is None:
        add_error("INVALID_ZERO_CENTER","zero_center_m must be 3 finite metres")
        zero_center=(0.,0.,0.)

    # Optional rigid building forward axis checked via building_frames.rigid_basis
    forward_dir = payload.get("forward_dir", [1.0, 0.0, 0.0])
    basis_matrix = None
    try:
        basis_matrix = rigid_basis(forward_dir)
        # No implicit transform of the actual component grid is implemented.
        if any(abs(basis_matrix[i,j]-(i==j))>1e-8 for i in range(3) for j in range(3)):
            add_error("UNAPPLIED_BUILDING_FRAME","author world/cardinal turns per member; a separate nonidentity frame is not applied")
    except Exception as exc:
        add_error("INVALID_BUILDING_FRAME", f"forward_dir failed rigid_basis: {exc}")

    members_raw = payload.get("members")
    if not isinstance(members_raw, list) or len(members_raw) == 0:
        add_error("EMPTY_MEMBERS", "members must be a non-empty JSON array")
        members_raw = []

    seen_ids: set[str] = set()
    seen_cell_sigs: dict[frozenset[tuple[int, int, int]], str] = {}
    compiled_records: list[dict[str, Any]] = []
    cell_owner: dict[tuple[int, int, int], str] = {}
    opening_records: list[dict[str, Any]] = []
    all_cells: set[tuple[int, int, int]] = set()
    member_shapes: dict[str, LatticeShape] = {}

    for idx, raw in enumerate(members_raw):
        if not isinstance(raw, dict):
            add_error("INVALID_MEMBER_OBJECT", f"members[{idx}] must be an object")
            continue

        if extra_keys:=set(raw)-MEMBER_KEYS:
            add_error("UNSUPPORTED_MEMBER_FIELDS",f"Unsupported fields: {sorted(extra_keys)}",member_id=raw.get("member_id"))
        # 2. Source ID & member ID
        member_id = raw.get("member_id")
        if not isinstance(member_id, str) or not member_id.strip():
            add_error("MISSING_MEMBER_ID", f"members[{idx}].member_id must be a non-empty string")
            continue
        if member_id in seen_ids:
            add_error("DUPLICATE_MEMBER_ID", f"duplicate member_id {member_id!r}", member_id=member_id)
            continue
        seen_ids.add(member_id)

        source_id = raw.get("source_id")
        if not isinstance(source_id, str) or not source_id.strip():
            add_error("MISSING_SOURCE_ID", "source_id must be a non-empty string", member_id=member_id)

        # 3. Role (explicit only; never inferred)
        role = raw.get("role")
        if not isinstance(role, str) or role not in ALLOWED_ROLES:
            add_error(
                "INVALID_ROLE",
                f"unsupported or missing role {role!r}; allowed={sorted(ALLOWED_ROLES)}",
                member_id=member_id,
            )

        # 4. Material (reuses bonded_structure.MATERIAL)
        material = raw.get("material")
        if not isinstance(material, str) or material not in BONDED_MATERIALS:
            add_error(
                "INVALID_MATERIAL",
                f"unsupported material {material!r}; allowed={sorted(BONDED_MATERIALS)}",
                member_id=member_id,
            )

        surface=raw.get("surface_name")
        if surface is not None and (not isinstance(surface,str) or surface not in BASE_IDS):
            add_error("INVALID_SURFACE_NAME","use a real non-reserved surface_catalog name",member_id=member_id)
        if "color" in raw and (type(raw["color"]) is not int or not 0<=raw["color"]<=0xffffff):
            add_error("INVALID_COLOR","source RGB metadata must be a 24-bit integer",member_id=member_id)
        # 5. Shape (strictly vector_structure_shapes.KINDS — NEVER fallback to random boxes)
        shape = raw.get("shape")
        if not isinstance(shape, str) or shape not in SUPPORTED_SHAPES:
            add_error(
                "UNSUPPORTED_SHAPE",
                (
                    f"shape {shape!r} is not supported by vector_structure_shapes "
                    f"({SUPPORTED_SHAPES}); fallback to boxes is forbidden"
                ),
                member_id=member_id,
            )
            continue

        # Opening roles must use real hollow frame shape, never solid panels/beams
        if role in OPENING_ROLES and shape != "frame":
            add_error(
                "FAKE_OPENING_SHAPE",
                f"role {role!r} requires shape='frame' with real through-opening, got {shape!r}",
                member_id=member_id,
            )
            continue
        if shape=="frame" and role not in OPENING_ROLES:
            add_error("FRAME_ROLE_REQUIRED","frame openings require explicit door_frame or window_frame; no implied gameplay opening",member_id=member_id)
            continue

        # 6. Metric coordinates & quantization against cell_size_m
        origin_m = _vec3(raw.get("origin_m"))
        size_m = _vec3(raw.get("size_m"))
        if origin_m is None:
            add_error("INVALID_ORIGIN_M", "origin_m must be 3 finite numbers in metres", member_id=member_id)
            continue
        if size_m is None or any(v <= 0.0 for v in size_m):
            add_error("INVALID_SIZE_M", "size_m must be 3 finite positive numbers in metres", member_id=member_id)
            continue
        if cell_size <= 0.0:
            continue

        origin_cells_f = tuple((v-o) / cell_size for v,o in zip(origin_m,zero_center))
        size_cells_f = tuple(v / cell_size for v in size_m)
        if any(not math.isfinite(v) or abs(v)>2**31-1 for v in (*origin_cells_f,*size_cells_f)):
            add_error("OUT_OF_LATTICE_RANGE","finite bounded index required",member_id=member_id)
            continue
        origin_cells = tuple(round(v) for v in origin_cells_f)
        size_cells = tuple(round(v) for v in size_cells_f)
        origin_err_m = max(abs(origin_m[i] - (origin_cells[i] * cell_size +zero_center[i])) for i in range(3))
        size_err_m = max(abs(size_m[i] - size_cells[i] * cell_size) for i in range(3))
        max_err_m = max(origin_err_m, size_err_m)
        if max_err_m > max_quantization_error_m:
            add_error(
                "QUANTIZATION_OUT_OF_TOLERANCE",
                (
                    f"metric quantization error {max_err_m:.4f} m exceeds "
                    f"tolerance {max_quantization_error_m:.4f} m"
                ),
                member_id=member_id,
                origin_error_m=round(origin_err_m, 5),
                size_error_m=round(size_err_m, 5),
            )
            continue

        if any(c <= 0 for c in size_cells):
            add_error("ZERO_QUANTIZED_DIMENSION", f"quantized size_cells {size_cells} must be positive", member_id=member_id)
            continue

        turns = _int_vec3(raw.get("turns"), (0, 0, 0))
        mirror = _bool_vec3(raw.get("mirror"))
        wall = raw.get("wall", 1)
        door = raw.get("door", role == "door_frame" if shape == "frame" else False)
        if turns is None:
            add_error("INVALID_TURNS", "turns must be 3 integers", member_id=member_id)
            continue
        if mirror is None:
            add_error("INVALID_MIRROR", "mirror must be 3 booleans", member_id=member_id)
            continue
        if type(wall) is not int or wall < 1:
            add_error("INVALID_WALL_CELLS", "wall must be a positive integer", member_id=member_id)
            continue
        if type(door) is not bool:
            add_error("INVALID_DOOR_FLAG", "door must be a boolean", member_id=member_id)
            continue

        if role in OPENING_ROLES:
            from vector_structure_shapes import _transform
            if door!=(role=="door_frame"):
                add_error("OPENING_ROLE_FLAG_MISMATCH","door and window roles must match the real frame sill",member_id=member_id)
                continue
            if _transform((0,1,0),mirror,turns)!=(0,1,0):
                add_error("NON_UPRIGHT_OPENING","opening height/threshold must preserve +Y",member_id=member_id)
                continue
        # Compile via authoritative engine/vector_structure_shapes.compile_shape
        try:
            compiled = compile_shape(
                shape,
                size_cells,
                origin=origin_cells,
                turns=turns,
                mirror=mirror,
                wall=wall,
                door=door,
            )
        except Exception as exc:
            add_error("SHAPE_COMPILE_FAILED", str(exc), member_id=member_id)
            continue

        # Actual VEC1 position packing uses float32 world-space centers. Even
        # when lattice and size are exact, very large placement may lose them.
        wire_center_error=0.0
        for c in compiled.cells:
            for k in range(3):
                position=zero_center[k]+c[k]*cell_size
                try:decoded=struct.unpack("<f",struct.pack("<f",position))[0]
                except (OverflowError,struct.error):decoded=math.inf
                wire_center_error=max(wire_center_error,abs(decoded-position))
        if wire_center_error>GEOMETRY_EPS_M:
            add_error("VEC1_CENTER_QUANTIZATION","float32 center packing exceeds exact tolerance",member_id=member_id,error_m=wire_center_error)
        cell_set = frozenset(compiled.cells)
        if cell_set in seen_cell_sigs:
            add_error(
                "DUPLICATE_GEOMETRY",
                f"occupied cells identical to {seen_cell_sigs[cell_set]!r}",
                member_id=member_id,
                duplicate_of=seen_cell_sigs[cell_set],
            )
            continue
        seen_cell_sigs[cell_set] = member_id

        # Overlap check against already-compiled members
        overlaps: dict[str, int] = {}
        for cell in compiled.cells:
            prev = cell_owner.get(cell)
            if prev is not None:
                overlaps[prev] = overlaps.get(prev, 0) + 1
            else:
                cell_owner[cell] = member_id
        for other_id, count in sorted(overlaps.items()):
            add_error(
                "MEMBER_OVERLAP",
                f"overlaps {count} occupied cell(s) with {other_id!r}",
                member_id=member_id,
                other_member_id=other_id,
                overlap_cells=count,
            )

        member_shapes[member_id] = compiled
        all_cells.update(compiled.cells)

        opening_info = None
        if shape == "frame":
            try:
                void_cells, clear_wh = _frame_opening_cells(
                    size_cells, origin_cells, turns, mirror, wall, door, compiled
                )
            except Exception as exc:
                add_error("OPENING_CHECK_FAILED", str(exc), member_id=member_id)
                continue
            opening_info = {
                "door": door,
                "clear_width_cells": clear_wh[0],
                "clear_height_cells": clear_wh[1],
                "clear_width_m": round(clear_wh[0] * cell_size, 4),
                "clear_height_m": round(clear_wh[1] * cell_size, 4),
                "void_cell_count": len(void_cells),
                "scope":"empty compiled through-aperture only; not route/headroom/support/door state proof",
                "_void_cells": void_cells,
            }
            opening_records.append({"member_id": member_id, "info": opening_info})

        compiled_records.append({
            "member_id": member_id,
            "source_id": source_id,
            "role": role,
            "shape": shape,
            "material": material,
            "origin_cells": list(origin_cells),
            "size_cells": list(size_cells),
            "quantization_error_m": round(max_err_m, 5),
            "cell_count": len(compiled.cells),
            "occupied_cells": [list(c) for c in compiled.cells],
            "physical_bounds_m": [
                list(compiled.physical_bounds(cell_size,zero_center=zero_center)[0]),
                list(compiled.physical_bounds(cell_size,zero_center=zero_center)[1]),
            ],
            "geometry_compiled": True,
            "wire_center_error_m":wire_center_error,
            "surface_name":surface,
            "district_surface_id":URBAN_ROWS[0][BASE_IDS[surface]] if isinstance(surface,str) and surface in BASE_IDS else None,
            "source_color":raw.get("color"),
        })

    # 7. Real opening blockage check across all compiled members
    openings_summary: list[dict[str, Any]] = []
    for rec in opening_records:
        mid = rec["member_id"]
        info = rec["info"]
        void_cells: set[tuple[int, int, int]] = info.pop("_void_cells")
        blockers: dict[str, int] = {}
        for cell in void_cells:
            owner = cell_owner.get(cell)
            if owner is not None and owner != mid:
                blockers[owner] = blockers.get(owner, 0) + 1
        info["blocked_by"] = blockers
        info["open"] = len(blockers) == 0
        if blockers:
            add_error(
                "BLOCKED_OPENING",
                f"frame opening is blocked by {blockers}",
                member_id=mid,
                blocked_by=blockers,
            )
        openings_summary.append({"member_id": mid, **info})

    # 8. Contact/joint estimate (reuse LatticeShape.contact_faces on non-overlapping members)
    member_ids = [r["member_id"] for r in compiled_records]
    contact_edges = 0
    for i in range(len(member_ids)):
        a_id = member_ids[i]
        a_shape = member_shapes[a_id]
        a_lo, a_hi = a_shape.cell_bounds
        for j in range(i + 1, len(member_ids)):
            b_id = member_ids[j]
            b_shape = member_shapes[b_id]
            b_lo, b_hi = b_shape.cell_bounds
            # Quick expanded AABB filter for face adjacency
            if (
                a_hi[0] < b_lo[0] or b_hi[0] < a_lo[0]
                or a_hi[1] < b_lo[1] or b_hi[1] < a_lo[1]
                or a_hi[2] < b_lo[2] or b_hi[2] < a_lo[2]
            ):
                continue
            try:
                faces = a_shape.contact_faces(b_shape)
                if faces:
                    contact_edges += 1
            except ValueError:
                # Overlap already reported above
                pass

    # 9. Budget estimation against bonded_structure & VEC1 wire format
    member_count = len(compiled_records)
    total_cells = len(all_cells)
    vec1_bytes = VEC1_HEADER_BYTES + VEC1_BYTES_PER_VOXEL * total_cells if total_cells else 0
    budget = {
        "member_count": member_count,
        "max_members": MAX_MEMBERS,
        "estimated_edges": contact_edges,
        "max_edges": MAX_EDGES,
        "occupied_cells": total_cells,
        "max_samples": MAX_SAMPLES,
        "max_box_cells": MAX_BOX_CELLS,
        "estimated_vec1_bytes": vec1_bytes,
        "estimate_scope":"illustrative full isolated environment rows with mat16; excludes actors, existing slots, deltas and metadata",
        "budget_scope":"legacy bonded_arcade preset only; not a global runtime limit or reservation",
        "observed_ward_free_slots_previous":1,
        "runtime_budget_verified":False,
        "within_budget": (
            member_count <= MAX_MEMBERS
            and contact_edges <= MAX_EDGES
            and total_cells <= MAX_SAMPLES
        ),
    }
    if not budget["within_budget"]:
        msg = (
            f"budget exceeded: members={member_count}/{MAX_MEMBERS}, "
            f"edges={contact_edges}/{MAX_EDGES}, cells={total_cells}/{MAX_SAMPLES}"
        )
        if strict_budget:
            add_error("BUDGET_EXCEEDED", msg)
        else:
            warnings.append({"code": "BUDGET_EXCEEDED", "message": msg})

    accepted = len(errors) == 0
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    return {
        "accepted": accepted,
        "status": "OFFLINE_GEOMETRY_PASS" if accepted else "REJECT",
        "runtime_status":"WAIT_INPUT",
        "schema_version": schema_version,
        "bldg_id": bldg_id,
        "cell_size_m": cell_size_m,
        "basis": [[round(float(x), 6) for x in row] for row in basis_matrix] if basis_matrix is not None else None,
        "input_sha256": _canonical_sha256(payload),
        "compiled_member_count": member_count,
        "compiled_members": compiled_records,
        "openings": openings_summary,
        "budget": budget,
        "errors": errors,
        "warnings": warnings,
        "elapsed_ms": elapsed_ms,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input_json", type=Path, help="Design-model bundle or samples JSON")
    ap.add_argument("--case", type=str, default=None, help="Run a single named case from a samples file")
    ap.add_argument("--max-quant-error-m", type=float, default=GEOMETRY_EPS_M)
    ap.add_argument("--geometry-only-report", action="store_true", help="Report legacy-preset excess as warning; runtime_status always WAIT_INPUT")
    args = ap.parse_args(argv)

    data = json.loads(args.input_json.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "cases" in data and isinstance(data["cases"], list):
        cases = data["cases"]
        if args.case:
            cases = [c for c in cases if c.get("case_id") == args.case]
            if not cases:
                print(json.dumps({"error": f"case not found: {args.case}"}), file=sys.stderr)
                return 2
        results = []
        all_matched = True
        t0 = time.perf_counter()
        for case in cases:
            res = validate_design_bundle(
                case["payload"],
                max_quantization_error_m=args.max_quant_error_m,
                strict_budget=not args.geometry_only_report,
            )
            expected = case.get("expected_status")
            expected_codes = set(case.get("expected_error_codes", []))
            got_codes = {e["code"] for e in res["errors"]}
            matched = (res["status"] == expected) and expected_codes.issubset(got_codes)
            if not matched:
                all_matched = False
            results.append({
                "case_id": case["case_id"],
                "expected_status": expected,
                "actual_status": res["status"],
                "expected_error_codes": sorted(expected_codes),
                "actual_error_codes": sorted(got_codes),
                "matched": matched,
                "occupied_cells": res.get("budget", {}).get("occupied_cells", 0),
                "estimated_vec1_bytes": res.get("budget", {}).get("estimated_vec1_bytes", 0),
                "elapsed_ms": res["elapsed_ms"],
            })
        summary = {
            "total_cases": len(results),
            "all_matched": all_matched,
            "total_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 3),
            "results": results,
        }
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0 if all_matched else 1

    res = validate_design_bundle(
        data,
        max_quantization_error_m=args.max_quant_error_m,
        strict_budget=not args.geometry_only_report,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
