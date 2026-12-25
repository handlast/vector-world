"""Read-only adapter for tools/facade_member_period_prep (VW-339)."""

from __future__ import annotations

import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from ..ir_validator import LoadedBuffers
from .base import (
    AdapterContext,
    AdapterResult,
    ToolAdapter,
    canonical_json_bytes,
    run_subprocess_timed,
    sha256_bytes,
    timed_call,
)


def _load_facade_audit(repo_root: Path):
    mod_name = "_vw_archived_facade_audit"
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(
        mod_name,
        repo_root / "tools" / "facade_member_period_prep" / "audit.py",
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _extract_wall_lower_edges(
    member: dict[str, Any],
    buffers: LoadedBuffers,
) -> list[list[list[float]]]:
    """Extract the 4 vertical wall lower edges directly from unified binary buffers using global LOD range."""
    pos = buffers.position
    nor = buffers.normal
    uv = buffers.aUv
    idx = buffers.index

    t_start, t_end = member["triangle_range"]
    if (t_end - t_start) != 12:
        raise ValueError(f"unsupported_baked_triangle_count:{t_end - t_start}")

    # Each baked rectangular box has 6 quad faces (2 triangles = 6 indices = 4 unshared vertices per face).
    wall_edges: list[list[list[float]]] = []
    for tri in range(t_start, t_end, 2):
        # Collect unique 4 vertices of this quad face in vertex-buffer order
        v_indices = sorted({
            idx[tri * 3], idx[tri * 3 + 1], idx[tri * 3 + 2],
            idx[(tri + 1) * 3], idx[(tri + 1) * 3 + 1], idx[(tri + 1) * 3 + 2],
        })
        if len(v_indices) != 4:
            raise ValueError(f"non_quad_face_vertex_count:{len(v_indices)}")
        v0 = v_indices[0]
        if abs(nor[v0 * 3 + 1]) > 0.9:
            continue
        verts = [
            [
                float(pos[vi * 3]),
                float(pos[vi * 3 + 1]),
                float(pos[vi * 3 + 2]),
                float(uv[vi * 2]),
                float(uv[vi * 2 + 1]),
            ]
            for vi in v_indices
        ]
        y0 = min(v[1] for v in verts)
        edge = [v for v in verts if abs(v[1] - y0) < 1e-5]
        if len(edge) != 2:
            raise ValueError("no_rectangular_lower_edge")
        wall_edges.append(edge)
    if len(wall_edges) != 4:
        raise ValueError(f"unsupported_wall_face_count:{len(wall_edges)}")
    return wall_edges


class FacadeMemberPeriodAdapter(ToolAdapter):
    tool_name = "facade_member_period_prep"
    tool_path = "tools/facade_member_period_prep"
    stage_kind = "OFFLINE_PREP_MATERIAL_PERIOD_DIAGNOSTIC"

    def run(
        self,
        record: dict[str, Any],
        buffers: LoadedBuffers,
        context: AdapterContext,
    ) -> AdapterResult:
        repo = context.repo_root
        facade_audit = _load_facade_audit(repo)

        target_seed = record["seed"]
        target_building = record["building_id"]
        target_members = record["members"]
        eligible_roles = facade_audit.ROLE_PERIODS

        failure_reasons: list[str] = []

        # 1) Execute original unmodified CLI: capture.mjs -> audit.py
        orig_info: dict[str, Any] = {"invoked": False}
        orig_data: dict[str, Any] | None = None
        orig_target_by_id: dict[str, dict[str, Any]] = {}

        if context.run_original_cli:
            cap_proc = run_subprocess_timed(
                [context.node_bin, "tools/facade_member_period_prep/capture.mjs", "."],
                cwd=repo,
            )
            tmp_cap = context.work_dir / "facade_member_period_orig_capture.json"
            if cap_proc["returncode"] != 0:
                orig_info = {
                    "invoked": True,
                    "status": "FAIL",
                    "capture_command": cap_proc["command"],
                    "capture_returncode": cap_proc["returncode"],
                    "reason": cap_proc["stderr"] or f"capture exit {cap_proc['returncode']}",
                }
                failure_reasons.append(f"original_cli_capture_failed: {orig_info['reason']}")
            else:
                tmp_cap.write_bytes(cap_proc["stdout"])
                aud_proc = run_subprocess_timed(
                    [context.python_bin, "-B", "tools/facade_member_period_prep/audit.py", str(tmp_cap)],
                    cwd=repo,
                )
                orig_info = {
                    "invoked": True,
                    "capture_command": cap_proc["command"],
                    "capture_wall_ms": cap_proc["wall_ms"],
                    "capture_bytes": cap_proc["stdout_bytes"],
                    "capture_sha256": cap_proc["stdout_sha256"],
                    "audit_command": aud_proc["command"],
                    "audit_returncode": aud_proc["returncode"],
                    "audit_wall_ms": aud_proc["wall_ms"],
                    "stdout_bytes": aud_proc["stdout_bytes"],
                    "stdout_sha256": aud_proc["stdout_sha256"],
                    "pinned_scope": (
                        "seed=11, 30 buildings (12641 total source parts, 3892 eligible across 6 roles: "
                        "concrete/precast/parapet/cladding/stone/tile)"
                    ),
                }
                if aud_proc["returncode"] == 0:
                    orig_data = json.loads(aud_proc["stdout"])
                    orig_info["status"] = "PASS"
                    if target_seed == 11:
                        for row in orig_data["members"]:
                            if row["building"] == target_building:
                                orig_target_by_id[row["id"]] = row
                    orig_info["key_metrics"] = {
                        "status": orig_data["status"],
                        "total_source_parts": orig_data["total_source_parts"],
                        "known_actual_baked_members": orig_data["known_actual_baked_members"],
                        "max_endpoint_error_m": orig_data["max_endpoint_error_m"],
                        "max_perimeter_error_m": orig_data["max_perimeter_error_m"],
                        "target_building_intersected_records": len(orig_target_by_id),
                    }
                else:
                    orig_info["status"] = "FAIL"
                    orig_info["reason"] = aud_proc["stderr"] or f"audit exit {aud_proc['returncode']}"
                    failure_reasons.append(f"original_cli_audit_failed: {orig_info['reason']}")

        # 2) Run real audit.audit_one(p) directly from Unified Building Record binary buffers!
        def _run_adapter():
            excluded_roles: Counter[str] = Counter()
            included_roles: Counter[str] = Counter()
            results_by_id: dict[str, dict[str, Any]] = {}
            failed_members: list[dict[str, str]] = []

            for m in target_members:
                role = m["role"]
                if role not in eligible_roles:
                    excluded_roles[role] += 1
                    continue
                family = eligible_roles[role][0]
                sg = m["source_geometry"]
                try:
                    wall_edges = _extract_wall_lower_edges(m, buffers)
                    payload = {
                        "seed": target_seed,
                        "building": target_building,
                        "id": m["member_id"],
                        "role": role,
                        "family": family,
                        "origin": sg["origin"],
                        "yaw": sg["yaw"],
                        "poly": sg["poly"],
                        "z": sg["z"],
                        "wallEdges": wall_edges,
                    }
                    res = facade_audit.audit_one(payload)
                    results_by_id[m["member_id"]] = res
                    included_roles[role] += 1
                except ValueError as exc:
                    failed_members.append({"member_id": m["member_id"], "reason": str(exc)})

            rows = list(results_by_id.values())
            return {
                "audited_count": len(rows),
                "excluded_count": sum(excluded_roles.values()),
                "included_role_counts": dict(included_roles),
                "excluded_role_counts": dict(excluded_roles),
                "max_endpoint_error_m": max((r["max_endpoint_error_m"] for r in rows), default=0.0),
                "max_perimeter_error_m": max(
                    (abs(r["source_perimeter_m"] - r["actual_baked_perimeter_m"]) for r in rows),
                    default=0.0,
                ),
                "synthetic_2pct_count": sum(r["relative_period_error_hypothesis"] <= 0.02 for r in rows),
                "u_corner_phase_gap_gt_0p01_count": sum(
                    r["actual_u_corner_cell_phase_gap_cycles"] > 0.01 for r in rows
                ),
                "results_by_id": results_by_id,
                "failed_members": failed_members,
            }

        input_digest = sha256_bytes(canonical_json_bytes({
            "building_id": target_building,
            "seed": target_seed,
            "position_sha256": buffers.digests["position"],
            "normal_sha256": buffers.digests["normal"],
            "aUv_sha256": buffers.digests["aUv"],
            "index_sha256": buffers.digests["index"],
        }))

        adapter_out, cpu_ms, wall_ms = timed_call(_run_adapter)
        if adapter_out["failed_members"]:
            failure_reasons.append(f"facade_adapter_failed_members: {len(adapter_out['failed_members'])}")

        # Cross-verify EVERY audited nw_01 member against original 30-building CLI output!
        cross_check: dict[str, Any] = {
            "compared_to_original_cli": False,
            "intersected_pinned_members": len(orig_target_by_id),
        }
        if target_seed == 11 and orig_target_by_id:
            cand_ids = set(adapter_out["results_by_id"].keys())
            orig_ids = set(orig_target_by_id.keys())
            id_set_match = (cand_ids == orig_ids)
            max_n_diff = 0
            max_perim_diff = 0.0
            max_phase_diff = 0.0
            mismatched_ids: list[str] = []
            for mid in sorted(cand_ids & orig_ids):
                a = adapter_out["results_by_id"][mid]
                b = orig_target_by_id[mid]
                if (
                    a["integer_n_hypothesis"] != b["integer_n_hypothesis"]
                    or a["baked_n_hypothesis"] != b["baked_n_hypothesis"]
                ):
                    max_n_diff = max(
                        max_n_diff,
                        abs(a["integer_n_hypothesis"] - b["integer_n_hypothesis"]),
                        abs(a["baked_n_hypothesis"] - b["baked_n_hypothesis"]),
                    )
                    mismatched_ids.append(mid)
                max_perim_diff = max(
                    max_perim_diff,
                    abs(a["actual_baked_perimeter_m"] - b["actual_baked_perimeter_m"]),
                )
                max_phase_diff = max(
                    max_phase_diff,
                    abs(a["actual_u_corner_cell_phase_gap_cycles"] - b["actual_u_corner_cell_phase_gap_cycles"]),
                )
            if not id_set_match or max_n_diff > 0 or max_perim_diff > 1e-9 or max_phase_diff > 1e-9:
                failure_reasons.append("facade_adapter_original_cli_cross_check_mismatch")
            cross_check = {
                "compared_to_original_cli": True,
                "id_set_exact_match": id_set_match,
                "intersected_pinned_members": len(orig_target_by_id),
                "max_integer_n_diff": max_n_diff,
                "max_baked_perimeter_diff_m": max_perim_diff,
                "max_phase_gap_diff_cycles": max_phase_diff,
                "mismatched_ids": mismatched_ids[:10],
            }

        out_bytes = canonical_json_bytes(adapter_out)
        compatibility = "PARTIAL_FIXED_SNAPSHOT" if target_seed == 11 else "INCOMPATIBLE_FIXED_SNAPSHOT"
        status = "FAIL" if failure_reasons else "PARTIAL_COMPATIBLE"

        return AdapterResult(
            tool_name=self.tool_name,
            tool_path=self.tool_path,
            stage_kind=self.stage_kind,
            status=status,
            target_compatibility=compatibility,
            member_coverage={
                "total_target_members": len(target_members),
                "intersected_pinned_members": len(orig_target_by_id),
                "adapter_evaluated_members": adapter_out["audited_count"] + len(adapter_out["failed_members"]),
                "adapter_passed_members": adapter_out["audited_count"],
                "adapter_blocked_members": len(adapter_out["failed_members"]),
                "adapter_excluded_members": adapter_out["excluded_count"],
                "coverage_ratio": round(adapter_out["audited_count"] / len(target_members), 6),
            },
            original_cli=orig_info,
            adapter_run={
                "invoked": True,
                "status": "PASS" if not failure_reasons else "FAIL",
                "wall_ms": wall_ms,
                "cpu_ms": cpu_ms,
                "input_sha256": input_digest,
                "output_sha256": sha256_bytes(out_bytes),
                "output_bytes": len(out_bytes),
                "cross_check": cross_check,
                "key_metrics": {
                    "audited_members": adapter_out["audited_count"],
                    "excluded_members": adapter_out["excluded_count"],
                    "included_role_counts": adapter_out["included_role_counts"],
                    "excluded_role_counts": adapter_out["excluded_role_counts"],
                    "max_endpoint_error_m": adapter_out["max_endpoint_error_m"],
                    "max_perimeter_error_m": adapter_out["max_perimeter_error_m"],
                    "synthetic_2pct_count": adapter_out["synthetic_2pct_count"],
                    "u_corner_phase_gap_gt_0p01_count": adapter_out["u_corner_phase_gap_gt_0p01_count"],
                },
                "failed_members": adapter_out["failed_members"][:25],
            },
            domain_limitations=[
                "Original CLI pins all 30 buildings at seed=11 (12641 source parts, 3892 eligible); only 133/387 members of nw_01 fall in the 6 supported material roles.",
                "Per-member rectangular lower-edge diagnostic only; no continuous whole-facade grouping, UV scaling authorization, or texture/geometry mutation.",
                "UV corner phase gap is purely mathematical and does not prove screen-visible seams without GPU/pixel evidence (WAIT_INPUT).",
            ],
            runtime_evidence={
                "offline_tool_usable": (status != "FAIL"),
                "engine_integrated": False,
                "gpu_verified": False,
                "player_tested": False,
                "gpu_status": "WAIT_INPUT",
                "gameplay_status": "WAIT_INPUT",
            },
            failure_reasons=failure_reasons,
        )
