"""Read-only adapter for tools/chc_offline (VW-189–195)."""

from __future__ import annotations

import json
import sys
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


class ChcOfflineAdapter(ToolAdapter):
    tool_name = "chc_offline"
    tool_path = "tools/chc_offline"
    stage_kind = "OFFLINE_PREP_VISIBILITY_DIAGNOSTIC"

    def run(
        self,
        record: dict[str, Any],
        buffers: LoadedBuffers,
        context: AdapterContext,
    ) -> AdapterResult:
        repo = context.repo_root
        if str(repo) not in sys.path:
            sys.path.insert(0, str(repo))
        from tools.chc_offline import (  # noqa: PLC0415
            AABB,
            Replay,
            Reply,
            SceneItem,
            View,
            WebGL2QueryCapabilities,
            baseline,
        )

        target_seed = record["seed"]
        target_building = record["building_id"]
        target_members = record["members"]
        target_member_ids = [m["member_id"] for m in target_members]
        is_pinned_target = (target_seed == 11 and target_building == "nw_01")

        failure_reasons: list[str] = []

        # 1) Execute original unmodified CLI: python -B -m tools.chc_offline
        orig_info: dict[str, Any] = {"invoked": False}
        orig_data: dict[str, Any] | None = None
        if context.run_original_cli:
            proc = run_subprocess_timed(
                [context.python_bin, "-B", "-m", "tools.chc_offline"],
                cwd=repo,
            )
            orig_info = {
                "invoked": True,
                "command": proc["command"],
                "returncode": proc["returncode"],
                "wall_ms": proc["wall_ms"],
                "stdout_bytes": proc["stdout_bytes"],
                "stdout_sha256": proc["stdout_sha256"],
                "pinned_scope": "seed=11, building=nw_01 (13 pinned files in source.sha256 + capture sha256)",
            }
            if proc["returncode"] == 0:
                orig_data = json.loads(proc["stdout"])
                orig_info["status"] = "PASS"
                orig_info["key_metrics"] = {
                    "owner": orig_data["owner"],
                    "parts": orig_data["parts"],
                    "triangles": orig_data["triangles"],
                    "rays": orig_data["rays"],
                    "hits": orig_data["hits"],
                    "capture_sha256": orig_data["provenance"]["capture_sha256"],
                    "physical_queries": orig_data["fallback"]["physical_queries"],
                    "counterexamples_count": len(orig_data["counterexamples"]),
                    "median_cpu_ms": orig_data["median_cpu_ms"],
                }
            else:
                orig_info["status"] = "FAIL"
                orig_info["reason"] = proc["stderr"] or f"exit code {proc['returncode']}"
                failure_reasons.append(f"original_cli_failed: {orig_info['reason']}")

        # 2) Run real tools.chc_offline Python API directly on Unified Building Record binary AABBs
        def _run_adapter():
            # Sort members by global_index_range start to match chc_offline/capture.mjs row ordering
            ordered = sorted(target_members, key=lambda m: m["global_index_range"][0])
            items = tuple(
                SceneItem(
                    m["member_id"],
                    target_building,
                    AABB(tuple(m["baked_aabb"]["lo"]), tuple(m["baked_aabb"]["hi"])),
                )
                for m in ordered
            )
            glo = record["geometry_summary"]["aabb_lo"]
            ghi = record["geometry_summary"]["aabb_hi"]
            size = [ghi[i] - glo[i] for i in range(3)]
            center = [(glo[i] + ghi[i]) * 0.5 for i in range(3)]
            view = View(
                eye=(center[0], center[1], ghi[2] + 10.0),
                half=(size[0] * 0.38, size[1] * 0.42),
                near=1.0,
                far=size[2] + 20.0,
            )
            clock = dict(scene=record["scene_revision"], generation=1, view_epoch=1)
            front_a1 = [it.item_id for it in baseline(items, view)]
            report_b = Replay().step(items, view, frame=1, **clock)
            front_a2 = [it.item_id for it in baseline(items, view)]
            if front_a1 != front_a2:
                raise RuntimeError("baseline_nondeterministic")
            if report_b["draw"] != [it.item_id for it in items]:
                raise RuntimeError("draw_list_modified")
            if report_b["frustum_candidates"] != front_a1:
                raise RuntimeError("frustum_candidates_mismatch")
            if report_b["physical_queries"] != 0:
                raise RuntimeError("unexpected_physical_queries")

            # Run simulated false-reply negative control using real chc_offline.Replay
            mock_caps = WebGL2QueryCapabilities(True, True, True, True, True, False)
            sim = Replay()
            pending = sim.step(items, view, frame=1, simulate=mock_caps, **clock)
            replies = [Reply(t, 2, False) for t in pending["simulated_issued"]]
            challenged = sim.step(items, view, frame=2, simulate=mock_caps, replies=replies, **clock)
            if challenged["draw"] != [it.item_id for it in items]:
                raise RuntimeError("simulated_draw_list_modified")

            return {
                "ordered_member_ids": [it.item_id for it in items],
                "frustum_candidates": front_a1,
                "rectangle_pairs_count": len(report_b["rectangle_pairs"]),
                "rectangle_checks": report_b["rectangle_checks"],
                "physical_queries": report_b["physical_queries"],
                "simulated_issued_count": len(pending["simulated_issued"]),
                "hypothetical_omissions_under_false_replies": len(challenged["hypothetical_omissions"]),
                "pixel_truth": report_b["pixel_truth"],
                "occlusion_evidence": report_b["occlusion_evidence"],
            }

        input_digest = sha256_bytes(canonical_json_bytes({
            "building_id": target_building,
            "seed": target_seed,
            "position_sha256": buffers.digests["position"],
            "index_sha256": buffers.digests["index"],
        }))

        adapter_out, cpu_ms, wall_ms = timed_call(_run_adapter)
        out_bytes = canonical_json_bytes(adapter_out)

        cross_check: dict[str, Any] = {"compared_to_original_cli": False}
        intersected_members = 0
        if orig_data is not None and is_pinned_target:
            orig_ids = orig_data["fallback"]["draw"]
            intersected_members = len(set(target_member_ids) & set(orig_ids))
            draw_match = (adapter_out["ordered_member_ids"] == orig_ids)
            frustum_match = (adapter_out["frustum_candidates"] == orig_data["fallback"]["frustum_candidates"])
            rect_match = (adapter_out["rectangle_pairs_count"] == len(orig_data["fallback"]["rectangle_pairs"]))
            tri_match = (record["geometry_summary"]["triangle_count"] == orig_data["triangles"])
            cross_check = {
                "compared_to_original_cli": True,
                "draw_order_exact_match": draw_match,
                "frustum_candidates_exact_match": frustum_match,
                "rectangle_pairs_count_match": rect_match,
                "triangle_count_match": tri_match,
                "intersected_members": intersected_members,
            }
            if not (draw_match and frustum_match and rect_match and tri_match):
                failure_reasons.append("chc_adapter_original_cli_cross_check_mismatch")
        elif orig_data is not None:
            orig_ids = orig_data["fallback"]["draw"]
            intersected_members = len(set(target_member_ids) & set(orig_ids))
            cross_check = {
                "compared_to_original_cli": False,
                "reason": (
                    f"original CLI pinned to seed=11/nw_01, target is seed={target_seed}/{target_building}; "
                    "executed independently without re-signing"
                ),
                "intersected_members": intersected_members,
            }

        compatibility = "EXACT_SAME_SOURCE" if is_pinned_target else "INCOMPATIBLE_FIXED_SNAPSHOT"
        if failure_reasons:
            status = "FAIL"
        elif is_pinned_target:
            status = "PASS"
        else:
            status = "PARTIAL_COMPATIBLE"

        return AdapterResult(
            tool_name=self.tool_name,
            tool_path=self.tool_path,
            stage_kind=self.stage_kind,
            status=status,
            target_compatibility=compatibility,
            member_coverage={
                "total_target_members": len(target_members),
                "intersected_pinned_members": intersected_members,
                "adapter_evaluated_members": len(target_members),
                "adapter_passed_members": len(target_members),
                "adapter_blocked_members": 0,
                "adapter_excluded_members": 0,
                "coverage_ratio": 1.0,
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
                    "frustum_candidates": len(adapter_out["frustum_candidates"]),
                    "rectangle_pairs": adapter_out["rectangle_pairs_count"],
                    "rectangle_checks": adapter_out["rectangle_checks"],
                    "physical_queries": adapter_out["physical_queries"],
                    "simulated_issued": adapter_out["simulated_issued_count"],
                    "hypothetical_omissions_false_replies": adapter_out["hypothetical_omissions_under_false_replies"],
                    "pixel_truth": adapter_out["pixel_truth"],
                    "occlusion_evidence": adapter_out["occlusion_evidence"],
                },
                "failed_members": [],
            },
            domain_limitations=[
                "Static orthographic CPU broad-phase and simulated ticket diagnostics only; physical_queries=0.",
                "draw list always preserves 100% of source IDs; culling/skip-draw is forbidden.",
                "Real WebGL2 hardware occlusion queries, GPU timing, and pixel truth remain WAIT_INPUT.",
            ],
            runtime_evidence={
                "offline_tool_usable": (status in ("PASS", "PARTIAL_COMPATIBLE")),
                "engine_integrated": False,
                "gpu_verified": False,
                "player_tested": False,
                "gpu_status": "WAIT_INPUT",
                "gameplay_status": "WAIT_INPUT",
            },
            failure_reasons=failure_reasons,
        )
