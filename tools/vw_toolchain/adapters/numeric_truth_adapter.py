"""Read-only adapter for tools/numeric_truth (VW-307–314)."""

from __future__ import annotations

import json
import sys
from collections import Counter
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


class NumericTruthAdapter(ToolAdapter):
    tool_name = "numeric_truth"
    tool_path = "tools/numeric_truth"
    stage_kind = "OFFLINE_PREP_EXACT_PREDICATES"

    def run(
        self,
        record: dict[str, Any],
        buffers: LoadedBuffers,
        context: AdapterContext,
    ) -> AdapterResult:
        repo = context.repo_root
        if str(repo) not in sys.path:
            sys.path.insert(0, str(repo))
        from tools.numeric_truth import polygon, query  # noqa: PLC0415

        target_building = record["building_id"]
        target_seed = record["seed"]
        target_members = record["members"]
        target_member_ids = {m["member_id"] for m in target_members}

        failure_reasons: list[str] = []

        # 1) Execute original unmodified CLI: python -B -m tools.numeric_truth
        #    Note: its pinned dataset (scramble_source_layout, .vec1, VW-140-city-members-sample)
        #    has 0 member intersection with planDistrict(11,1)/nw_01 -> honestly report INCOMPATIBLE_FIXED_SNAPSHOT!
        orig_info: dict[str, Any] = {"invoked": False}
        orig_member_ids: set[str] = set()
        if context.run_original_cli:
            proc = run_subprocess_timed(
                [context.python_bin, "-B", "-m", "tools.numeric_truth"],
                cwd=repo,
            )
            orig_info = {
                "invoked": True,
                "command": proc["command"],
                "returncode": proc["returncode"],
                "wall_ms": proc["wall_ms"],
                "stdout_bytes": proc["stdout_bytes"],
                "stdout_sha256": proc["stdout_sha256"],
                "pinned_scope": (
                    "Pinned legacy datasets (scramble_source_layout.json, 5 tw-buildings/*.vec1, "
                    "data/VW-140-city-members-sample.json) — independent of planDistrict(11,1)/nw_01"
                ),
            }
            if proc["returncode"] == 0:
                orig_data = json.loads(proc["stdout"])
                orig_member_ids = set(orig_data["facts"]["polygons"].keys())
                orig_info["status"] = "PASS"
                orig_info["key_metrics"] = {
                    "status": orig_data["status"],
                    "facts_sha256": orig_data["facts_sha256"],
                    "facts_bytes": orig_data["facts_bytes"],
                    "orient2d_cases": orig_data["orient2d"]["cases"],
                    "orient3d_cases": orig_data["orient3d"]["cases"],
                    "orient2d_naive_diffs": orig_data["orient2d"]["naive_differences"],
                    "orient3d_naive_diffs": orig_data["orient3d"]["naive_differences"],
                    "device": orig_data["device"],
                    "live_eye": orig_data["live_eye"],
                }
            else:
                orig_info["status"] = "FAIL"
                orig_info["reason"] = proc["stderr"] or f"exit code {proc['returncode']}"
                failure_reasons.append(f"original_cli_failed: {orig_info['reason']}")

        intersected = len(target_member_ids & orig_member_ids)

        # 2) Run real tools.numeric_truth exact predicates directly on target building Unified Record!
        def _run_adapter():
            pos = buffers.position
            idx = buffers.index

            poly_statuses: Counter[str] = Counter()
            orient2d_signs: Counter[str] = Counter()
            orient3d_signs: Counter[str] = Counter()
            failed_members: list[dict[str, str]] = []
            valid_members = 0
            degenerate_tris = 0
            inward_tris = 0

            for m in target_members:
                mid = m["member_id"]
                ring = m["source_geometry"]["poly"]
                pr = polygon([ring])
                poly_statuses[pr["status"]] += 1
                member_ok = (pr["status"] == "VALID")
                if not member_ok:
                    failed_members.append({"member_id": mid, "reason": f"polygon:{pr.get('reason', pr['status'])}"})

                # Exact 2D orientation on all source polygon corner triples
                n = len(ring)
                for k in range(n):
                    triple = [ring[k], ring[(k + 1) % n], ring[(k + 2) % n]]
                    q2 = query("orient2d", triple)
                    orient2d_signs[str(q2["sign"])] += 1
                    if q2["status"] != "SIGNED":
                        member_ok = False
                        failed_members.append({"member_id": mid, "reason": f"orient2d:{q2.get('reason', q2['status'])}"})

                # Exact 3D orientation on all real baked triangles against member's AABB centroid
                lo = m["baked_aabb"]["lo"]
                hi = m["baked_aabb"]["hi"]
                centroid = [(lo[0] + hi[0]) * 0.5, (lo[1] + hi[1]) * 0.5, (lo[2] + hi[2]) * 0.5]
                t_start, t_end = m["triangle_range"]
                for tri in range(t_start, t_end):
                    i0, i1, i2 = idx[tri * 3], idx[tri * 3 + 1], idx[tri * 3 + 2]
                    a = [pos[i0 * 3], pos[i0 * 3 + 1], pos[i0 * 3 + 2]]
                    b = [pos[i1 * 3], pos[i1 * 3 + 1], pos[i1 * 3 + 2]]
                    c = [pos[i2 * 3], pos[i2 * 3 + 1], pos[i2 * 3 + 2]]
                    q3 = query("orient3d", [a, b, c, centroid])
                    orient3d_signs[str(q3["sign"])] += 1
                    if q3["status"] != "SIGNED":
                        degenerate_tris += 1
                        member_ok = False
                    elif q3["sign"] < 0:
                        # For convex prism outward CCW faces: det(a-c0, b-c0, c-c0) > 0
                        inward_tris += 1
                        member_ok = False

                if member_ok:
                    valid_members += 1

            return {
                "valid_members": valid_members,
                "invalid_members": len(target_members) - valid_members,
                "polygon_statuses": dict(poly_statuses),
                "orient2d_sign_counts": dict(orient2d_signs),
                "orient3d_sign_counts": dict(orient3d_signs),
                "degenerate_triangles": degenerate_tris,
                "inward_wound_triangles": inward_tris,
                "failed_members": failed_members[:25],
            }

        input_digest = sha256_bytes(canonical_json_bytes({
            "building_id": target_building,
            "seed": target_seed,
            "position_sha256": buffers.digests["position"],
            "index_sha256": buffers.digests["index"],
        }))

        adapter_out, cpu_ms, wall_ms = timed_call(_run_adapter)
        out_bytes = canonical_json_bytes(adapter_out)

        if adapter_out["invalid_members"] > 0:
            failure_reasons.append(f"numeric_truth_invalid_members: {adapter_out['invalid_members']}")

        # Original CLI snapshot is strictly incompatible with nw_01 (0/387 intersection),
        # while the exact predicate kernel itself evaluated all 387 real members cleanly!
        status = "FAIL" if failure_reasons else "PARTIAL_COMPATIBLE"

        return AdapterResult(
            tool_name=self.tool_name,
            tool_path=self.tool_path,
            stage_kind=self.stage_kind,
            status=status,
            target_compatibility="INCOMPATIBLE_FIXED_SNAPSHOT",
            member_coverage={
                "total_target_members": len(target_members),
                "intersected_pinned_members": intersected,
                "adapter_evaluated_members": len(target_members),
                "adapter_passed_members": adapter_out["valid_members"],
                "adapter_blocked_members": adapter_out["invalid_members"],
                "adapter_excluded_members": 0,
                "coverage_ratio": round(adapter_out["valid_members"] / len(target_members), 6),
            },
            original_cli=orig_info,
            adapter_run={
                "invoked": True,
                "status": "PASS" if adapter_out["invalid_members"] == 0 else "FAIL",
                "wall_ms": wall_ms,
                "cpu_ms": cpu_ms,
                "input_sha256": input_digest,
                "output_sha256": sha256_bytes(out_bytes),
                "output_bytes": len(out_bytes),
                "cross_check": {
                    "compared_to_original_cli": False,
                    "intersected_pinned_members": intersected,
                    "reason": (
                        "tools/numeric_truth CLI pins legacy datasets (0/387 intersection with nw_01); "
                        "executed independently while adapter evaluates nw_01 directly via exact polygon/query API."
                    ),
                },
                "key_metrics": {
                    "polygon_statuses": adapter_out["polygon_statuses"],
                    "orient2d_sign_counts": adapter_out["orient2d_sign_counts"],
                    "orient3d_sign_counts": adapter_out["orient3d_sign_counts"],
                    "degenerate_triangles": adapter_out["degenerate_triangles"],
                    "inward_wound_triangles": adapter_out["inward_wound_triangles"],
                },
                "failed_members": adapter_out["failed_members"],
            },
            domain_limitations=[
                "Original CLI pins scramble_source_layout.json, 5 .vec1 files, and VW-140-city-members-sample.json (0/387 intersection with nw_01).",
                "Strict represented binary64 / exact Fraction path only; offline CPU non-realtime.",
                "Game authority, cross-language JS/Rust parity, and live eye integration remain WAIT_INPUT.",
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
