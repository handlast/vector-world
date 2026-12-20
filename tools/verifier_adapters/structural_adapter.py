"""Generic structural-support subprocess adapter for universal_verifier.py.

Contract:
    stdin  : {"target_ref": "<repo_or_worktree_path>", "case_spec": {...}}
    stdout : {"target_ref": ..., "case_id": ..., "ops": {<op_id>: {...}}, "meta": {...}}

This adapter is physically isolated from tools/universal_verifier.py and runs
against the target worktree's own ``engine/`` directory in an isolated process.
"""

from __future__ import annotations

import inspect
import json
from pathlib import Path
import sys
import time
from typing import Any


def _load_target_modules(target_root: Path):
    engine_dir = str(target_root / "engine")
    if engine_dir not in sys.path:
        sys.path.insert(0, engine_dir)
    import numpy as np
    import scene_destruction as sd
    import shibuya_scramble_battle as survey
    import structural_support_rules as ssr
    from web_bridge import ArenaBridge

    return np, sd, survey, ssr, ArenaBridge


def _supports_material_eq(ssr) -> bool:
    sig = inspect.signature(ssr.StructuralSupportGraph.evaluate_support)
    return "use_material_equilibrium" in sig.parameters


def _evaluate_part(
    np,
    sd,
    survey,
    ssr,
    ArenaBridge,
    initial_state: dict[str, Any],
    operations: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    part_id = str(initial_state["part_id"])
    mode = initial_state.get("solver_mode", "auto")
    eq_kwargs = dict(initial_state.get("material_eq_kwargs") or {})
    has_mat_eq = _supports_material_eq(ssr)
    use_mat_eq = (mode == "material_equilibrium" and has_mat_eq) or (
        mode == "auto" and has_mat_eq
    )

    bridge = ArenaBridge(survey.SCENE, materials1024=True)
    try:
        bridge.reset()
        game = bridge.game
        sd._ensure_state(game)
        desc = bridge.public_state()["survey_battle"]
        parts = {p["part_id"]: p for p in desc["parts"]}
        if part_id not in parts:
            return {}, {"error": f"part_id not found: {part_id}"}

        part = parts[part_id]
        ids = np.arange(part["start"], part["stop"], dtype=np.intp)
        profile = ssr.get_building_profile(survey.SCENE, part_id)
        graph = ssr.StructuralSupportGraph(game, game.collision.vector_buildings, ids, profile)
        base_live = np.ones(len(ids), dtype=bool)
        core_mask_all = graph.roles <= 1
        glass_role = ssr.PART_TO_ROLE.get("struct-glass", 2)
        bearing_role = ssr.PART_TO_ROLE.get("struct-bearing", 0)

        ops_out: dict[str, dict[str, Any]] = {}
        for op in operations:
            op_id = str(op["op_id"])
            action = str(op.get("action", "intact"))
            live = base_live.copy()

            if action == "intact" or action == "miss_outside":
                pass
            elif action == "sever_non_structural":
                live[graph.roles == glass_role] = False
            elif action == "sever_key_supports":
                y_min = float(op.get("y_min", 1.5))
                y_max = float(op.get("y_max", 9.0))
                in_band = (
                    (graph.roles == bearing_role)
                    & (graph.positions[:, 1] >= y_min)
                    & (graph.positions[:, 1] <= y_max)
                )
                live[in_band] = False
            else:
                ops_out[op_id] = {
                    "collapse_mode": None,
                    "supported_count": None,
                    "unsupported_count": None,
                    "core_unsupported_count": None,
                    "core_intact_ratio": None,
                    "solver_backend": "material_equilibrium" if use_mat_eq else "baseline_graph",
                    "solve_time_ms": None,
                }
                continue

            t0 = time.perf_counter()
            if use_mat_eq:
                sup_arr, diag = graph.evaluate_support(
                    live,
                    use_material_equilibrium=True,
                    material_eq_kwargs=eq_kwargs,
                )
            else:
                sup_arr, diag = graph.evaluate_support(live)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            live_core = live & core_mask_all
            live_core_count = int(live_core.sum())
            sup_core_count = int((live_core & sup_arr).sum())
            core_unsup = live_core_count - sup_core_count
            core_intact_ratio = (
                round(sup_core_count / live_core_count, 6)
                if live_core_count > 0
                else 1.0
            )
            ops_out[op_id] = {
                "collapse_mode": str(diag.get("collapse_mode", "unknown")),
                "supported_count": int(diag.get("supported_count", int(sup_arr.sum()))),
                "unsupported_count": int(diag.get("unsupported_count", int((live & ~sup_arr).sum()))),
                "core_unsupported_count": int(core_unsup),
                "core_intact_ratio": float(core_intact_ratio),
                "solver_backend": "material_equilibrium" if use_mat_eq else "baseline_graph",
                "solve_time_ms": round(elapsed_ms, 3),
            }

        meta = {
            "part_id": part_id,
            "node_count": int(len(ids)),
            "has_material_equilibrium": bool(has_mat_eq),
            "solver_backend": "material_equilibrium" if use_mat_eq else "baseline_graph",
        }
        return ops_out, meta
    finally:
        bridge.close()


def main() -> int:
    req = json.loads(sys.stdin.read())
    target_ref = str(req["target_ref"])
    case_spec = dict(req["case_spec"])
    case_id = str(case_spec.get("case_id", ""))
    target_root = Path(target_ref).resolve()

    if not (target_root / "engine").is_dir():
        print(
            json.dumps(
                {
                    "target_ref": target_ref,
                    "case_id": case_id,
                    "ops": {},
                    "error": f"missing engine directory under {target_root}",
                },
                ensure_ascii=False,
            )
        )
        return 0

    np, sd, survey, ssr, ArenaBridge = _load_target_modules(target_root)
    ops_out, meta = _evaluate_part(
        np,
        sd,
        survey,
        ssr,
        ArenaBridge,
        case_spec["initial_state"],
        case_spec["operations"],
    )
    payload: dict[str, Any] = {
        "target_ref": target_ref,
        "case_id": case_id,
        "ops": ops_out,
        "meta": meta,
    }
    if "error" in meta:
        payload["error"] = meta["error"]
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
