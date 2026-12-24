#!/usr/bin/env python3
"""VW-163 standalone urban massing parametric formula drafts (style-free).

Offline mathematical/engineering reference evaluator aligned to the existing
neutral VEC1/voxel contract (`VW-159-161-neutral-engine-contract.zh.md`).
Does NOT modify engine code, rewrite the compiler, or claim GPU/playtest proof.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field, asdict
import hashlib
import json
import math
import random
import time
from typing import Any

# Verified engine constants (read-only alignment)
ENV_MAX_SCALE_M = 6.0  # engine/voxel_scale_tiers.py
VEC1_BYTE_MIN = 1
VEC1_BYTE_MAX = 255
WARD_CELL_BYTE = 17  # 17 * 6 / 255 == 0.4 m exact
MAX_BOX_CELLS = 32768  # engine/vector_structure_shapes.py
QUANT_TOL_M = 1e-6  # VW-161 preflight <= 1 um tolerance

FORBIDDEN_STYLE_KEYS = frozenset(
    {
        "color",
        "colour",
        "hex",
        "rgb",
        "rgba",
        "palette",
        "style",
        "theme",
        "texture",
        "shader",
        "albedo",
        "emissive",
        "lighting",
        "mood",
    }
)


def vec1_cell_size_m(byte: int) -> float:
    if not isinstance(byte, int) or isinstance(byte, bool):
        raise ValueError(f"vec1_byte must be int, got {type(byte).__name__}")
    if not (VEC1_BYTE_MIN <= byte <= VEC1_BYTE_MAX):
        raise ValueError(
            f"vec1_byte {byte} out of range [{VEC1_BYTE_MIN}, {VEC1_BYTE_MAX}]"
        )
    return (byte * ENV_MAX_SCALE_M) / 255.0


def quant_error_m(value_m: float, cell_m: float) -> float:
    if cell_m <= 0.0:
        raise ValueError("cell_m must be > 0")
    k = round(value_m / cell_m)
    return abs(value_m - k * cell_m)


def snap_down_cells(value_m: float, cell_m: float) -> int:
    return int(math.floor((value_m + 1e-12) / cell_m))


def snap_up_cells(value_m: float, cell_m: float) -> int:
    return int(math.ceil((value_m - 1e-12) / cell_m))


def derive_rng(seed: int, salt: str) -> random.Random:
    digest = hashlib.sha256(f"VW-163:{seed}:{salt}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _validate_parameters(p):
    for name,value in asdict(p).items():
        if name.endswith("_m") or name=="slenderness_max":
            if type(value) not in (int,float) or not math.isfinite(value):
                raise ValueError(f"nonfinite {name}")
            if value<=0 and name not in {"street_setback_m","setback_mid_x_m","setback_mid_z_m","setback_top_x_m","setback_top_z_m","corner_step_m","parapet_h_m"}:
                raise ValueError(f"{name} must be positive")
        if name.endswith("floors") or name in {"n_void_slots","random_jitter_cells"}:
            lower=0 if name in {"n_void_slots","random_jitter_cells"} else 1
            if type(value) is not int or not lower<=value<=10000:
                raise ValueError(f"invalid {name}")
    if type(p.seed) is not int:raise ValueError("seed must be integer")


def _annotate(result,p,cell_m):
    result["requested_parameters"]=asdict(p)
    result["dimension_residuals_m"]={name:quant_error_m(v,cell_m)
        for name,v in asdict(p).items() if name.endswith("_m")}
    result["requested_dimensions_on_grid"]=all(v<=QUANT_TOL_M for v in result["dimension_residuals_m"].values())
    result["runtime_status"]="WAIT_INPUT"
    result["opening_height_check"]="snapped reservation diagnostic" if isinstance(p,M1Params) else "UNKNOWN (horizontal opening math only)"
    result["scope_note"]="formula proposal; raw requests and snapped envelopes are distinct; no compiler members, support or live budget"
    return result


def _floor_count_cells(h_m: float, cell_m: float) -> int:
    return snap_down_cells(h_m, cell_m)


def _check_opening_and_bays(
    width_cells: int,
    cell_m: float,
    pier_cells: int,
    bay_target_m: float,
    open_min_m: float,
    violations: list[str],
    label: str,
) -> dict[str, Any]:
    usable_cells = width_cells - 2 * pier_cells
    bay_target_cells = max(1, round(bay_target_m / cell_m))
    if usable_cells < bay_target_cells:
        violations.append(
            f"{label}: usable_width_m={usable_cells * cell_m:.4f} < bay_target_m={bay_target_cells * cell_m:.4f}"
        )
        return {
            "n_bays": 0,
            "bay_cells": 0,
            "pier_end_cells": pier_cells,
            "opening_cells": 0,
            "opening_clear_m": 0.0,
        }
    n_bays = usable_cells // bay_target_cells
    remainder = usable_cells - n_bays * bay_target_cells
    pier_end_cells = pier_cells + remainder // 2
    pier_right_cells = pier_cells + remainder - remainder // 2
    # Keep pier jamb inside each bay >= 1 cell on each side when possible
    jamb_cells = 1
    opening_cells = bay_target_cells - 2 * jamb_cells
    opening_clear_m = opening_cells * cell_m
    if opening_cells<=0:violations.append(f"{label}: no positive opening cells")
    if opening_clear_m + 1e-9 < open_min_m:
        violations.append(
            f"{label}: opening_clear_m={opening_clear_m:.4f} < open_min_m={open_min_m:.4f}"
        )
    return {
        "n_bays": n_bays,
        "bay_cells": bay_target_cells,
        "bay_m": round(bay_target_cells * cell_m, 6),
        "pier_end_cells": pier_end_cells,
        "pier_left_cells":pier_end_cells,
        "pier_right_cells":pier_right_cells,
        "width_conserved":pier_end_cells+pier_right_cells+n_bays*bay_target_cells==width_cells,
        "pier_end_m": round(pier_end_cells * cell_m, 6),
        "opening_cells": opening_cells,
        "opening_clear_m": round(opening_clear_m, 6),
    }


def _check_style_free(obj: Any) -> list[str]:
    bad: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in FORBIDDEN_STYLE_KEYS:
                bad.append(str(k))
            bad.extend(_check_style_free(v))
    elif isinstance(obj, list):
        for item in obj:
            bad.extend(_check_style_free(item))
    return bad


def _box_cells(w_cells: int, h_cells: int, d_cells: int) -> int:
    return max(0, w_cells) * max(0, h_cells) * max(0, d_cells)


def _finalize_result(
    family: str,
    case_id: str,
    seed: int,
    vec1_byte: int,
    cell_m: float,
    tiers: list[dict[str, Any]],
    openings: dict[str, Any],
    roof: dict[str, Any],
    street_edge: dict[str, Any],
    extra: dict[str, Any],
    violations: list[str],
) -> dict[str, Any]:
    total_h_m = round(sum(t["height_m"] for t in tiers), 6)
    for t in tiers:
        if min(t["w_cells"],t["d_cells"],t["h_cells"],t["floors"])<=0:violations.append("degenerate tier "+t["tier"])
    max_tier_cells = max((t["box_cells_est"] for t in tiers), default=0)
    if max_tier_cells > MAX_BOX_CELLS:
        violations.append(
            f"max_tier_box_cells={max_tier_cells} > MAX_BOX_CELLS={MAX_BOX_CELLS}"
        )
    # Check monotonic setback containment
    for idx in range(1, len(tiers)) if family!="M4_split_courtyard" else ():
        prev_t = tiers[idx - 1]
        curr_t = tiers[idx]
        if curr_t["w_cells"] > prev_t["w_cells"] or curr_t["d_cells"] > prev_t["d_cells"]:
            violations.append(
                f"tier[{idx}] overhang violates monotonic setback: "
                f"({curr_t['w_m']:.3f}x{curr_t['d_m']:.3f}) > ({prev_t['w_m']:.3f}x{prev_t['d_m']:.3f})"
            )

    payload: dict[str, Any] = {
        "schema": "vw-163-massing-draft/1",
        "family": family,
        "case_id": case_id,
        "seed": seed,
        "units": "m",
        "coord_frame": "y_up_rhs",
        "vec1_byte": vec1_byte,
        "cell_size_m": round(cell_m, 9),
        "total_height_m": total_h_m,
        "tiers": tiers,
        "openings": openings,
        "roof": roof,
        "street_edge": street_edge,
        "extra": extra,
        "max_tier_box_cells": max_tier_cells,
        "status": "OFFLINE_FORMULA_PASS" if not violations else "OFFLINE_FORMULA_FAIL",
        "violations": violations,
        "evidence_boundary": "offline_math_only_not_gpu_or_playtest",
    }
    bad_keys = _check_style_free(payload)
    if bad_keys:
        payload["violations"].append(f"forbidden_style_keys={sorted(set(bad_keys))}")
        payload["status"] = "OFFLINE_FORMULA_FAIL"
    return payload


@dataclass
class M1Params:
    case_id: str
    seed: int = 16301
    vec1_byte: int = WARD_CELL_BYTE
    lot_w_m: float = 4.0
    lot_d_m: float = 10.0
    street_setback_m: float = 0.0
    n_floors: int = 3
    h_ground_m: float = 4.0
    h_upper_m: float = 3.2
    h_door_clear_m: float = 2.0
    h_lintel_min_m: float = 0.4
    h_slab_m: float = 0.4
    bay_target_m: float = 2.4
    pier_min_m: float = 0.4
    open_min_m: float = 1.2
    parapet_h_m: float = 0.8
    roof_mode: str = "parapet"  # parapet | shed_step | flat_cap
    random_jitter_cells: int = 0
    enforce_quantization: bool = True


def eval_m1_narrow_streetfront(p: M1Params) -> dict[str, Any]:
    """M1: Narrow-Deep Streetfront Bay-Stack (e.g., R-01 host context)."""
    _validate_parameters(p)
    cell_m = vec1_cell_size_m(p.vec1_byte)
    rng = derive_rng(p.seed, "M1")
    violations: list[str] = []

    if p.enforce_quantization:
        for name, val in [
            ("lot_w_m", p.lot_w_m),
            ("lot_d_m", p.lot_d_m),
            ("h_ground_m", p.h_ground_m),
            ("h_upper_m", p.h_upper_m),
            ("h_slab_m", p.h_slab_m),
            ("parapet_h_m", p.parapet_h_m),
        ]:
            err = quant_error_m(val, cell_m)
            if err > QUANT_TOL_M:
                violations.append(
                    f"quant_error({name}={val})={err:.6f}m > tol={QUANT_TOL_M:.6f}m (cell={cell_m:.6f}m)"
                )

    jitter_h = rng.randint(0, p.random_jitter_cells) if p.random_jitter_cells > 0 else 0
    w_cells = snap_down_cells(p.lot_w_m, cell_m)
    setback_cells=snap_up_cells(p.street_setback_m,cell_m)
    d_cells = snap_down_cells(p.lot_d_m,cell_m)-setback_cells
    if p.street_setback_m < 0.0:
        violations.append(f"street_setback_m={p.street_setback_m} < 0")
    if w_cells <= 0 or d_cells <= 0:
        violations.append(f"degenerate footprint cells=({w_cells}, {d_cells})")

    h_g_cells = _floor_count_cells(p.h_ground_m, cell_m) + jitter_h
    h_u_cells = _floor_count_cells(p.h_upper_m, cell_m)
    slab_cells=snap_up_cells(p.h_slab_m,cell_m)
    need_cells=snap_up_cells(p.h_door_clear_m,cell_m)+snap_up_cells(p.h_lintel_min_m,cell_m)
    h_ground_clear = (h_g_cells-slab_cells)*cell_m
    if h_ground_clear + 1e-9 < (need_cells*cell_m):
        violations.append(
            f"ground_clear_m={h_ground_clear:.4f} < door+lintel={p.h_door_clear_m + p.h_lintel_min_m:.4f}"
        )

    h_upper_clear = (h_u_cells-slab_cells)*cell_m
    if p.n_floors>1 and h_upper_clear + 1e-9 < (need_cells*cell_m):
        violations.append(
            f"upper_clear_m={h_upper_clear:.4f} < door+lintel={p.h_door_clear_m + p.h_lintel_min_m:.4f}"
        )

    tiers = [
        {
            "tier": "ground_retail",
            "floors": 1,
            "w_cells": w_cells,
            "d_cells": d_cells,
            "h_cells": h_g_cells,
            "w_m": round(w_cells * cell_m, 6),
            "d_m": round(d_cells * cell_m, 6),
            "height_m": round(h_g_cells * cell_m, 6),
            "box_cells_est": _box_cells(w_cells, h_g_cells, d_cells),
        }
    ]
    if p.n_floors > 1:
        upper_h_cells = (p.n_floors - 1) * h_u_cells
        tiers.append(
            {
                "tier": "upper_stack",
                "floors": p.n_floors - 1,
                "w_cells": w_cells,
                "d_cells": d_cells,
                "h_cells": upper_h_cells,
                "w_m": round(w_cells * cell_m, 6),
                "d_m": round(d_cells * cell_m, 6),
                "height_m": round(upper_h_cells * cell_m, 6),
                "box_cells_est": _box_cells(w_cells, upper_h_cells, d_cells),
            }
        )

    pier_cells = max(1, snap_up_cells(p.pier_min_m, cell_m))
    openings = _check_opening_and_bays(
        w_cells, cell_m, pier_cells, p.bay_target_m, p.open_min_m, violations, "M1.streetfront"
    )
    openings["ground_clear_m"] = round(h_ground_clear, 6)
    openings["upper_clear_m"] = round(h_upper_clear, 6)

    parapet_cells = snap_down_cells(p.parapet_h_m, cell_m)
    roof = {
        "mode": p.roof_mode,
        "parapet_cells": parapet_cells,
        "parapet_m": round(parapet_cells * cell_m, 6),
    }
    street_edge = {
        "build_to_line_m": round(setback_cells*cell_m, 6),
        "lot_w_m": p.lot_w_m,
        "lot_d_m": p.lot_d_m,
    }
    result = _finalize_result(
        "M1_narrow_streetfront",
        p.case_id,
        p.seed,
        p.vec1_byte,
        cell_m,
        tiers,
        openings,
        roof,
        street_edge,
        {"jitter_ground_cells": jitter_h, "width_to_depth": round(p.lot_w_m / max(p.lot_d_m, 1e-9), 4)},
        violations,
    )
    result["roof_envelope_height_m"]=round(result["total_height_m"]+roof["parapet_m"],6)
    return _annotate(result,p,cell_m)


@dataclass
class M2Params:
    case_id: str
    seed: int = 16302
    vec1_byte: int = 34  # 34 * 6 / 255 == 0.8 m exact coarse podium massing grid
    lot_w_m: float = 16.0
    lot_d_m: float = 12.0
    podium_floors: int = 3
    mid_floors: int = 4
    top_floors: int = 3
    h_podium_floor_m: float = 4.4
    h_mid_floor_m: float = 3.6
    h_top_floor_m: float = 3.6
    setback_mid_x_m: float = 1.6
    setback_mid_z_m: float = 1.2
    setback_top_x_m: float = 1.2
    setback_top_z_m: float = 1.2
    corner_step_m: float = 1.2
    bay_target_m: float = 3.2
    pier_min_m: float = 0.8
    open_min_m: float = 1.6
    roof_mode: str = "terrace_crown"


def eval_m2_podium_setback(p: M2Params) -> dict[str, Any]:
    """M2: Podium-Setback & Stepped Street-Edge (e.g., C-01/C-03/O-02 concept)."""
    _validate_parameters(p)
    cell_m = vec1_cell_size_m(p.vec1_byte)
    violations: list[str] = []

    w0 = snap_down_cells(p.lot_w_m, cell_m)
    d0 = snap_down_cells(p.lot_d_m, cell_m)
    sx1 = snap_up_cells(p.setback_mid_x_m, cell_m)
    sz1 = snap_up_cells(p.setback_mid_z_m, cell_m)
    sx2 = snap_up_cells(p.setback_top_x_m, cell_m)
    sz2 = snap_up_cells(p.setback_top_z_m, cell_m)

    if min(p.setback_mid_x_m,p.setback_mid_z_m,p.setback_top_x_m,p.setback_top_z_m)<0:
        violations.append("negative setback creates illegal overhang past lower tier")

    w1, d1 = w0 - 2 * sx1, d0 - 2 * sz1
    w2, d2 = w1 - 2 * sx2, d1 - 2 * sz2
    if min(w0, d0, w1, d1, w2, d2) <= 0:
        violations.append(f"setback collapses tier footprint: ({w0},{d0})->({w1},{d1})->({w2},{d2})")

    hp_c = snap_down_cells(p.h_podium_floor_m, cell_m)
    hm_c = snap_down_cells(p.h_mid_floor_m, cell_m)
    ht_c = snap_down_cells(p.h_top_floor_m, cell_m)

    tiers = [
        {
            "tier": "podium",
            "floors": p.podium_floors,
            "w_cells": w0,
            "d_cells": d0,
            "h_cells": p.podium_floors * hp_c,
            "w_m": round(w0 * cell_m, 6),
            "d_m": round(d0 * cell_m, 6),
            "height_m": round(p.podium_floors * hp_c * cell_m, 6),
            "box_cells_est": _box_cells(w0, p.podium_floors * hp_c, d0),
        },
        {
            "tier": "mid_setback",
            "floors": p.mid_floors,
            "w_cells": w1,
            "d_cells": d1,
            "h_cells": p.mid_floors * hm_c,
            "w_m": round(w1 * cell_m, 6),
            "d_m": round(d1 * cell_m, 6),
            "height_m": round(p.mid_floors * hm_c * cell_m, 6),
            "box_cells_est": _box_cells(w1, p.mid_floors * hm_c, d1),
        },
        {
            "tier": "top_terrace",
            "floors": p.top_floors,
            "w_cells": w2,
            "d_cells": d2,
            "h_cells": p.top_floors * ht_c,
            "w_m": round(w2 * cell_m, 6),
            "d_m": round(d2 * cell_m, 6),
            "height_m": round(p.top_floors * ht_c * cell_m, 6),
            "box_cells_est": _box_cells(w2, p.top_floors * ht_c, d2),
        },
    ]

    pier_cells = max(1, snap_up_cells(p.pier_min_m, cell_m))
    openings = _check_opening_and_bays(
        w0, cell_m, pier_cells, p.bay_target_m, p.open_min_m, violations, "M2.podium"
    )
    step_cells = snap_down_cells(p.corner_step_m, cell_m)
    roof = {"mode": p.roof_mode, "terrace_depth_mid_m": round(sz1 * cell_m, 6)}
    street_edge = {
        "build_to_line_m": 0.0,
        "corner_orthogonal_step_cells": step_cells,
        "corner_orthogonal_step_m": round(step_cells * cell_m, 6),
        "diagonal_chamfer_allowed": False,
    }
    result = _finalize_result(
        "M2_podium_setback",
        p.case_id,
        p.seed,
        p.vec1_byte,
        cell_m,
        tiers,
        openings,
        roof,
        street_edge,
        {"setback_ratio_w_top_to_base": round(w2 / max(w0, 1), 4)},
        violations,
    )
    return _annotate(result,p,cell_m)


@dataclass
class M3Params:
    case_id: str
    seed: int = 16303
    vec1_byte: int = 68  # 68 * 6 / 255 == 1.6 m exact coarse tower massing grid (keeps single box <= 32768)
    base_w_m: float = 36.0
    base_d_m: float = 30.0
    tower_w_m: float = 28.8
    tower_d_m: float = 24.0
    podium_floors: int = 4
    tower_floors: int = 31
    h_podium_m: float = 4.8
    h_tower_m: float = 3.2
    h_mech_m: float = 6.4
    slenderness_max: float = 8.0
    bay_target_m: float = 4.8
    pier_min_m: float = 1.6
    open_min_m: float = 1.6
    roof_mode: str = "mechanical_crown"  # mechanical_crown | stepped_cap | flat_parapet


def eval_m3_highrise_tower(p: M3Params) -> dict[str, Any]:
    """M3: High-Rise Tower Massing & Mechanical Crown (e.g., A-01/O-01/O-03 concept)."""
    _validate_parameters(p)
    cell_m = vec1_cell_size_m(p.vec1_byte)
    violations: list[str] = []

    bw = snap_down_cells(p.base_w_m, cell_m)
    bd = snap_down_cells(p.base_d_m, cell_m)
    tw = snap_down_cells(p.tower_w_m, cell_m)
    td = snap_down_cells(p.tower_d_m, cell_m)
    hp = snap_down_cells(p.h_podium_m, cell_m)
    ht = snap_down_cells(p.h_tower_m, cell_m)
    hm = snap_down_cells(p.h_mech_m, cell_m)

    # Bounding estimates only: no actual splitting or compiler members are generated.
    podium_h_c = p.podium_floors * hp
    tower_h_c = p.tower_floors * ht
    mech_w = max(1, tw // 2)
    mech_d = max(1, td // 2)

    tiers = [
        {
            "tier": "podium_base",
            "floors": p.podium_floors,
            "w_cells": bw,
            "d_cells": bd,
            "h_cells": podium_h_c,
            "w_m": round(bw * cell_m, 6),
            "d_m": round(bd * cell_m, 6),
            "height_m": round(podium_h_c * cell_m, 6),
            "box_cells_est": _box_cells(bw, podium_h_c, bd),
        },
        {
            "tier": "tower_shaft",
            "floors": p.tower_floors,
            "w_cells": tw,
            "d_cells": td,
            "h_cells": tower_h_c,
            "w_m": round(tw * cell_m, 6),
            "d_m": round(td * cell_m, 6),
            "height_m": round(tower_h_c * cell_m, 6),
            "box_cells_est": _box_cells(tw, tower_h_c, td),
        },
        {
            "tier": "mechanical_crown",
            "floors": 1,
            "w_cells": mech_w,
            "d_cells": mech_d,
            "h_cells": hm,
            "w_m": round(mech_w * cell_m, 6),
            "d_m": round(mech_d * cell_m, 6),
            "height_m": round(hm * cell_m, 6),
            "box_cells_est": _box_cells(mech_w, hm, mech_d),
        },
    ]

    total_h_m = (podium_h_c + tower_h_c + hm) * cell_m
    slenderness = total_h_m / max(min(tw, td) * cell_m, 1e-9)
    if slenderness > p.slenderness_max:
        violations.append(
            f"slenderness={slenderness:.3f} > slenderness_max={p.slenderness_max:.3f}"
        )

    pier_cells = max(1, snap_up_cells(p.pier_min_m, cell_m))
    openings = _check_opening_and_bays(
        tw, cell_m, pier_cells, p.bay_target_m, p.open_min_m, violations, "M3.tower"
    )
    roof = {"mode": p.roof_mode, "crown_height_m": round(hm * cell_m, 6)}
    street_edge = {"build_to_line_m": 0.0, "podium_to_tower_margin_x_m": round((bw - tw) * cell_m / 2.0, 6)}
    result = _finalize_result(
        "M3_highrise_tower",
        p.case_id,
        p.seed,
        p.vec1_byte,
        cell_m,
        tiers,
        openings,
        roof,
        street_edge,
        {
            "slenderness_ratio": round(slenderness, 4),
            "total_floors_above_approx": p.podium_floors + p.tower_floors,
        },
        violations,
    )
    return _annotate(result,p,cell_m)


@dataclass
class M4Params:
    case_id: str
    seed: int = 16304
    vec1_byte: int = WARD_CELL_BYTE
    lot_w_m: float = 12.0
    lot_d_m: float = 16.0
    n_floors: int = 5
    h_floor_m: float = 3.2
    front_depth_m: float = 5.6
    rear_depth_m: float = 5.6
    courtyard_depth_m: float = 4.8
    n_void_slots: int = 6
    void_width_m: float = 1.2
    void_min_m: float = 0.8
    pier_min_m: float = 0.4
    bay_target_m: float = 2.4
    open_min_m: float = 1.2
    roof_mode: str = "twin_parapet"


def eval_m4_split_courtyard(p: M4Params) -> dict[str, Any]:
    """M4: Split-Volume Courtyard / Multi-Void (e.g., A-03 Fudomae concept)."""
    _validate_parameters(p)
    cell_m = vec1_cell_size_m(p.vec1_byte)
    violations: list[str] = []

    w_c = snap_down_cells(p.lot_w_m, cell_m)
    d_front_c = snap_down_cells(p.front_depth_m, cell_m)
    d_rear_c = snap_down_cells(p.rear_depth_m, cell_m)
    d_court_c = snap_up_cells(p.courtyard_depth_m, cell_m)
    d_lot_c = snap_down_cells(p.lot_d_m, cell_m)
    h_c = p.n_floors * snap_down_cells(p.h_floor_m, cell_m)

    if d_front_c + d_court_c + d_rear_c > d_lot_c:
        violations.append(
            f"depth_sum_m={(d_front_c + d_court_c + d_rear_c) * cell_m:.3f} > lot_d_m={p.lot_d_m:.3f}"
        )
    void_cells=snap_up_cells(p.void_width_m,cell_m)
    pier_min_cells=snap_up_cells(p.pier_min_m,cell_m)
    if p.void_width_m + 1e-9 < p.void_min_m:
        violations.append(f"void_width_m={p.void_width_m:.3f} < void_min_m={p.void_min_m:.3f}")
    if p.n_void_slots > 0:
        void_total_m = p.n_void_slots * p.void_width_m
        pier_total_min_m = (p.n_void_slots + 1) * p.pier_min_m
        if p.n_void_slots*void_cells+(p.n_void_slots+1)*pier_min_cells > w_c:
            violations.append(
                f"voids+piers snapped={(p.n_void_slots*void_cells+(p.n_void_slots+1)*pier_min_cells)*cell_m:.3f}m > grid lot={w_c*cell_m:.3f}m; requested sum={void_total_m+pier_total_min_m:.3f}m"
            )

    tiers = [
        {
            "tier": "front_volume",
            "floors": p.n_floors,
            "w_cells": w_c,
            "d_cells": d_front_c,
            "h_cells": h_c,
            "w_m": round(w_c * cell_m, 6),
            "d_m": round(d_front_c * cell_m, 6),
            "height_m": round(h_c * cell_m, 6),
            "box_cells_est": _box_cells(w_c, h_c, d_front_c),
        },
        {
            "tier": "rear_volume",
            "floors": p.n_floors,
            "w_cells": w_c,
            "d_cells": d_rear_c,
            "h_cells": h_c,
            "w_m": round(w_c * cell_m, 6),
            "d_m": round(d_rear_c * cell_m, 6),
            "height_m": round(h_c * cell_m, 6),
            "box_cells_est": _box_cells(w_c, h_c, d_rear_c),
        },
    ]
    pier_cells = max(1, snap_up_cells(p.pier_min_m, cell_m))
    openings = _check_opening_and_bays(
        w_c, cell_m, pier_cells, p.bay_target_m, p.open_min_m, violations, "M4.front_facade"
    )
    roof = {"mode": p.roof_mode}
    street_edge = {"build_to_line_m": 0.0, "courtyard_depth_m": round(d_court_c * cell_m, 6)}
    result = _finalize_result(
        "M4_split_courtyard",
        p.case_id,
        p.seed,
        p.vec1_byte,
        cell_m,
        tiers,
        openings,
        roof,
        street_edge,
        {"n_void_slots": p.n_void_slots, "void_width_m": p.void_width_m,"void_cells":void_cells,"void_pier_cells":pier_min_cells,"front_depth_cells":d_front_c,"courtyard_depth_cells":d_court_c,"rear_start_cells":d_front_c+d_court_c,"rear_depth_cells":d_rear_c},
        violations,
    )
    # Two side-by-side volumes at same height are NOT vertical stacking; recompute total height cleanly
    result["total_height_m"] = round(h_c * cell_m, 6)
    return _annotate(result,p,cell_m)


def build_default_examples() -> list[dict[str, Any]]:
    t0 = time.perf_counter()
    results = [
        # Positive examples (4 families)
        eval_m1_narrow_streetfront(M1Params(case_id="POS-M1-narrow-3F", seed=16301)),
        eval_m2_podium_setback(M2Params(case_id="POS-M2-podium-10F", seed=16302)),
        eval_m3_highrise_tower(M3Params(case_id="POS-M3-tower-35F", seed=16303)),
        eval_m4_split_courtyard(M4Params(case_id="POS-M4-courtyard-5F", seed=16304)),
        # Negative examples (guardrail traps)
        eval_m1_narrow_streetfront(
            M1Params(case_id="NEG-M1-byte13-drift", vec1_byte=13, h_ground_m=3.9, h_upper_m=3.0)
        ),
        eval_m1_narrow_streetfront(
            M1Params(case_id="NEG-M1-crushed-floor", h_ground_m=2.4, h_door_clear_m=2.0, h_lintel_min_m=0.4)
        ),
        eval_m2_podium_setback(
            M2Params(case_id="NEG-M2-illegal-overhang", setback_mid_x_m=-1.2)
        ),
        eval_m3_highrise_tower(
            M3Params(case_id="NEG-M3-over-slender-and-cells", vec1_byte=51, tower_floors=60, tower_w_m=18.0, tower_d_m=18.0, h_tower_m=3.6)
        ),
        eval_m4_split_courtyard(
            M4Params(case_id="NEG-M4-void-overflow", n_void_slots=9, void_width_m=1.2)
        ),
    ]
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    for r in results:
        r["batch_eval_ms"] = round(elapsed_ms, 4)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="VW-163 parametric massing formula report")
    parser.add_argument("--report", action="store_true", help="Print JSON summary of pos/neg examples")
    args = parser.parse_args()
    examples = build_default_examples()
    if args.report:
        print(json.dumps(examples, indent=2, ensure_ascii=False))
    else:
        for r in examples:
            print(
                f"{r['case_id']}: {r['status']} | h={r['total_height_m']}m | "
                f"max_box_cells={r['max_tier_box_cells']} | violations={len(r['violations'])}"
            )


if __name__ == "__main__":
    main()
