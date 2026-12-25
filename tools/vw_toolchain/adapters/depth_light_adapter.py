"""Read-only adapter for tools/vw_depth_light (VW-260–267)."""

from __future__ import annotations

import json
import math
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


class VwDepthLightAdapter(ToolAdapter):
    tool_name = "vw_depth_light"
    tool_path = "tools/vw_depth_light"
    stage_kind = "OFFLINE_PREP_DISPLAY_OBSERVATION"

    def run(
        self,
        record: dict[str, Any],
        buffers: LoadedBuffers,
        context: AdapterContext,
    ) -> AdapterResult:
        repo = context.repo_root
        target_seed = record["seed"]
        target_building = record["building_id"]
        target_members = record["members"]
        is_pinned_target = (target_seed == 11 and target_building == "nw_01")

        failure_reasons: list[str] = []

        # 1) Execute original unmodified CLI: capture.mjs -> compose.py
        orig_info: dict[str, Any] = {"invoked": False}
        cap_data: dict[str, Any] | None = None
        comp_data: dict[str, Any] | None = None

        if context.run_original_cli:
            cap_proc = run_subprocess_timed(
                [context.node_bin, "tools/vw_depth_light/capture.mjs"],
                cwd=repo,
            )
            tmp_cap = context.work_dir / "vw_depth_light_orig_capture.json"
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
                cap_data = json.loads(cap_proc["stdout"])
                comp_proc = run_subprocess_timed(
                    [context.python_bin, "-B", "tools/vw_depth_light/compose.py", str(tmp_cap)],
                    cwd=repo,
                )
                orig_info = {
                    "invoked": True,
                    "capture_command": cap_proc["command"],
                    "capture_wall_ms": cap_proc["wall_ms"],
                    "capture_bytes": cap_proc["stdout_bytes"],
                    "capture_sha256": cap_proc["stdout_sha256"],
                    "compose_command": comp_proc["command"],
                    "compose_returncode": comp_proc["returncode"],
                    "compose_wall_ms": comp_proc["wall_ms"],
                    "stdout_bytes": comp_proc["stdout_bytes"],
                    "stdout_sha256": comp_proc["stdout_sha256"],
                    "pinned_scope": (
                        "seed=11, count=1, batch=city-block-NW (nw_01), pinned symmetric-ortho camera "
                        "eye=[5,14,15] target=[-19,14,-17] 65x65, fixed snapshot SHA256 ae859a4b..."
                    ),
                }
                if comp_proc["returncode"] == 0:
                    comp_data = json.loads(comp_proc["stdout"])
                    rep = comp_data["report"]
                    orig_info["status"] = "PASS"
                    orig_info["key_metrics"] = {
                        "status": rep["status"],
                        "snapshotSHA256": rep["snapshotSHA256"],
                        "packedDepthSHA256": rep["packedDepthSHA256"],
                        "packedDepthBytes": rep["packedDepthBytes"],
                        "counts": rep["counts"],
                        "hitMembers": rep["hitMembers"],
                        "shadedMembers": rep["shadedMembers"],
                        "fullSceneOnlyCount": len(rep["fullSceneOnly"]),
                        "gpu": rep["gpu"],
                        "actualPixels": rep["actualPixels"],
                    }
                else:
                    orig_info["status"] = "FAIL"
                    orig_info["reason"] = comp_proc["stderr"] or f"compose exit {comp_proc['returncode']}"
                    failure_reasons.append(f"original_cli_compose_failed: {orig_info['reason']}")

        # 2) Adapter check:
        #    - For pinned (seed=11, nw_01): cross-verify EVERY position, triangle index, aCol, and 387 member label
        #      between Unified Building Record binary buffers and the real vw_depth_light capture!
        #    - For any other seed/building: NEVER re-sign ae859a4b...; mark INCOMPATIBLE_FIXED_SNAPSHOT / WAIT_INPUT.
        input_digest = sha256_bytes(canonical_json_bytes({
            "building_id": target_building,
            "seed": target_seed,
            "position_sha256": buffers.digests["position"],
            "index_sha256": buffers.digests["index"],
            "aCol_sha256": buffers.digests["aCol"],
        }))

        if not is_pinned_target:
            return AdapterResult(
                tool_name=self.tool_name,
                tool_path=self.tool_path,
                stage_kind=self.stage_kind,
                status="WAIT_INPUT" if not failure_reasons else "FAIL",
                target_compatibility="INCOMPATIBLE_FIXED_SNAPSHOT",
                member_coverage={
                    "total_target_members": len(target_members),
                    "intersected_pinned_members": 0,
                    "adapter_evaluated_members": 0,
                    "adapter_passed_members": 0,
                    "adapter_blocked_members": 0,
                    "adapter_excluded_members": len(target_members),
                    "coverage_ratio": 0.0,
                },
                original_cli=orig_info,
                adapter_run={
                    "invoked": False,
                    "status": "WAIT_INPUT",
                    "wall_ms": 0.0,
                    "cpu_ms": 0.0,
                    "input_sha256": input_digest,
                    "output_sha256": None,
                    "output_bytes": 0,
                    "reason": (
                        f"vw_depth_light/compose.py pins fixed snapshot (seed=11, nw_01, SHA256 ae859a4b...); "
                        f"target is seed={target_seed}/{target_building}. Refusing to re-sign or fabricate oracle."
                    ),
                    "cross_check": {"compared_to_original_cli": False},
                    "key_metrics": {},
                    "failed_members": [],
                },
                domain_limitations=[
                    "Strictly pinned to one immutable display snapshot (seed=11, nw_01) and one symmetric-ortho 65x65 camera.",
                    "Refuses to re-sign snapshot SHA256 or claim depth/normal oracle parity for other seeds/buildings.",
                    "Display-only observation; no real GPU pixels, renderer pass, or compiler/eye runtime integration.",
                ],
                runtime_evidence={
                    "offline_tool_usable": (not failure_reasons),
                    "engine_integrated": False,
                    "gpu_verified": False,
                    "player_tested": False,
                    "gpu_status": "WAIT_INPUT",
                    "gameplay_status": "WAIT_INPUT",
                },
                failure_reasons=failure_reasons,
            )

        if not context.run_original_cli:
            return AdapterResult(
                tool_name=self.tool_name,
                tool_path=self.tool_path,
                stage_kind=self.stage_kind,
                status="WAIT_INPUT",
                target_compatibility="SAME_BUILDING_PINNED_CAMERA",
                member_coverage={
                    "total_target_members": len(target_members),
                    "intersected_pinned_members": 0,
                    "adapter_evaluated_members": 0,
                    "adapter_passed_members": 0,
                    "adapter_blocked_members": 0,
                    "adapter_excluded_members": len(target_members),
                    "coverage_ratio": 0.0,
                },
                original_cli=orig_info,
                adapter_run={
                    "invoked": False,
                    "status": "WAIT_INPUT",
                    "reason": "original_cli_skipped_by_caller (pinned snapshot capture required for vw_depth_light cross-check)",
                    "wall_ms": 0.0,
                    "cpu_ms": 0.0,
                    "input_sha256": input_digest,
                    "output_sha256": None,
                    "output_bytes": 0,
                    "cross_check": {"compared_to_original_cli": False},
                    "key_metrics": {},
                    "failed_members": [],
                },
                domain_limitations=[
                    "vw_depth_light verification requires running its pinned capture/compose snapshot (skipped via --skip-original-cli).",
                ],
                runtime_evidence={
                    "offline_tool_usable": True,
                    "engine_integrated": False,
                    "gpu_verified": False,
                    "player_tested": False,
                    "gpu_status": "WAIT_INPUT",
                    "gameplay_status": "WAIT_INPUT",
                },
                failure_reasons=[],
            )

        if cap_data is None or comp_data is None:
            return AdapterResult(
                tool_name=self.tool_name,
                tool_path=self.tool_path,
                stage_kind=self.stage_kind,
                status="FAIL",
                target_compatibility="SAME_BUILDING_PINNED_CAMERA",
                member_coverage={
                    "total_target_members": len(target_members),
                    "intersected_pinned_members": 0,
                    "adapter_evaluated_members": 0,
                    "adapter_passed_members": 0,
                    "adapter_blocked_members": 0,
                    "adapter_excluded_members": len(target_members),
                    "coverage_ratio": 0.0,
                },
                original_cli=orig_info,
                adapter_run={
                    "invoked": False,
                    "status": "FAIL",
                    "reason": "original vw_depth_light capture/compose did not succeed",
                    "wall_ms": 0.0,
                    "cpu_ms": 0.0,
                    "input_sha256": input_digest,
                    "output_sha256": None,
                    "output_bytes": 0,
                    "cross_check": {"compared_to_original_cli": False},
                    "key_metrics": {},
                    "failed_members": [],
                },
                domain_limitations=[
                    "Original vw_depth_light capture/compose failed; cannot verify single-building alignment.",
                ],
                failure_reasons=failure_reasons or ["vw_depth_light_original_missing"],
            )

        def _cross_verify():
            # Decode UID tuples ["TW/373b13d/display-v1", 11, "static", "nw_01", "<member_id>"]
            cap_member_labels = [json.loads(uid)[4] for uid in cap_data["ids"]]
            rec_member_labels = [m["member_id"] for m in target_members]
            labels_match = (cap_member_labels == rec_member_labels)

            # Verify positions float-exact match against binary position.f32
            cap_pos = cap_data["positions"]
            pos_len_match = (len(cap_pos) == len(buffers.position))
            max_pos_diff = 0.0
            if pos_len_match:
                for a, b in zip(cap_pos, buffers.position):
                    d = abs(a - b)
                    if d > max_pos_diff:
                        max_pos_diff = d

            # Verify every single triangle (4644) matches binary index.u32, triangle_member.u32, and aCol.f32
            cap_tris = cap_data["triangles"]
            tri_len_match = (len(cap_tris) == len(buffers.index) // 3)
            tri_idx_mismatches = 0
            tri_owner_mismatches = 0
            max_col_diff = 0.0
            if tri_len_match:
                for fi, (m_idx, verts, col) in enumerate(cap_tris):
                    if buffers.triangle_member[fi] != m_idx:
                        tri_owner_mismatches += 1
                    b_verts = [buffers.index[fi * 3], buffers.index[fi * 3 + 1], buffers.index[fi * 3 + 2]]
                    if verts != b_verts:
                        tri_idx_mismatches += 1
                    v0 = b_verts[0]
                    for ch in range(3):
                        cd = abs(col[ch] - buffers.aCol[v0 * 3 + ch])
                        if cd > max_col_diff:
                            max_col_diff = cd

            return {
                "member_labels_exact_match": labels_match,
                "matched_member_count": len(set(cap_member_labels) & set(rec_member_labels)),
                "positions_length_match": pos_len_match,
                "max_position_diff_m": max_pos_diff,
                "triangles_length_match": tri_len_match,
                "triangle_index_mismatches": tri_idx_mismatches,
                "triangle_owner_mismatches": tri_owner_mismatches,
                "max_acol_diff": max_col_diff,
                "pinned_camera": cap_data["camera"],
                "authority": cap_data["authority"],
                "presentedPixels": cap_data["presentedPixels"],
                "depth_report_counts": comp_data["report"]["counts"],
                "packedDepthSHA256": comp_data["report"]["packedDepthSHA256"],
                "fullSceneOnly_hits": comp_data["report"]["fullSceneOnly"],
            }

        xverify, cpu_ms, wall_ms = timed_call(_cross_verify)
        out_bytes = canonical_json_bytes(xverify)

        all_ok = (
            xverify["member_labels_exact_match"]
            and xverify["positions_length_match"]
            and xverify["max_position_diff_m"] <= 1e-6
            and xverify["triangles_length_match"]
            and xverify["triangle_index_mismatches"] == 0
            and xverify["triangle_owner_mismatches"] == 0
            and xverify["max_acol_diff"] <= 1e-6
            and xverify["authority"] == "DISPLAY_ONLY"
        )
        if not all_ok:
            failure_reasons.append("vw_depth_light_binary_buffer_cross_check_failed")

        status = "PASS" if (all_ok and not failure_reasons) else "FAIL"
        return AdapterResult(
            tool_name=self.tool_name,
            tool_path=self.tool_path,
            stage_kind=self.stage_kind,
            status=status,
            target_compatibility="SAME_BUILDING_PINNED_CAMERA",
            member_coverage={
                "total_target_members": len(target_members),
                "intersected_pinned_members": xverify["matched_member_count"],
                "adapter_evaluated_members": len(target_members),
                "adapter_passed_members": xverify["matched_member_count"] if all_ok else 0,
                "adapter_blocked_members": 0,
                "adapter_excluded_members": 0,
                "coverage_ratio": round(xverify["matched_member_count"] / len(target_members), 6),
            },
            original_cli=orig_info,
            adapter_run={
                "invoked": True,
                "status": "PASS" if all_ok else "FAIL",
                "wall_ms": wall_ms,
                "cpu_ms": cpu_ms,
                "input_sha256": input_digest,
                "output_sha256": sha256_bytes(out_bytes),
                "output_bytes": len(out_bytes),
                "cross_check": xverify,
                "key_metrics": {
                    "depth_samples": 4225,
                    "strict_planar_shaded_samples": comp_data["report"]["counts"]["shaded"],
                    "hit_members": comp_data["report"]["hitMembers"],
                    "shaded_members": comp_data["report"]["shadedMembers"],
                    "full_scene_only_observer_hits": len(comp_data["report"]["fullSceneOnly"]),
                    "packedDepthSHA256": comp_data["report"]["packedDepthSHA256"],
                },
                "failed_members": [],
            },
            domain_limitations=[
                "Pinned to one symmetric-ortho 65x65 camera (eye=[5,14,15], target=[-19,14,-17]), different from CHC camera.",
                "Observer includes 1 full-scene tree canopy hit outside single-building mesh (preserved honestly, not suppressed).",
                "DISPLAY_ONLY observation; actual GPU pixels, WebGL shaders, and live eye authority remain WAIT_INPUT.",
            ],
            runtime_evidence={
                "offline_tool_usable": (status == "PASS"),
                "engine_integrated": False,
                "gpu_verified": False,
                "player_tested": False,
                "gpu_status": "WAIT_INPUT",
                "gameplay_status": "WAIT_INPUT",
            },
            failure_reasons=failure_reasons,
        )
