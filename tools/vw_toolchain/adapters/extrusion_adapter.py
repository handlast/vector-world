"""Read-only adapter for tools/extrusion_prep (VW-183–188)."""

from __future__ import annotations

import importlib.util
import json
import re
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

_SELECTED_REGEX = re.compile(r"/main/(front|back|left|right)/corner[LR]$|/main/f1/front/sp[BT]$")


def _load_extrusion_compose(repo_root: Path):
    ext_dir = repo_root / "tools" / "extrusion_prep"
    if str(ext_dir) not in sys.path:
        sys.path.insert(0, str(ext_dir))
    mod_name = "_vw_archived_extrusion_compose"
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(mod_name, ext_dir / "compose.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _member_to_extrusion_part(m: dict[str, Any]) -> dict[str, Any]:
    sg = m["source_geometry"]
    return {
        "id": m["member_id"],
        "role": m["role"],
        "origin": list(sg["origin"]),
        "yaw": sg["yaw"],
        "poly": [list(pt) for pt in sg["poly"]],
        "z": list(sg["z"]),
    }


class ExtrusionPrepAdapter(ToolAdapter):
    tool_name = "extrusion_prep"
    tool_path = "tools/extrusion_prep"
    stage_kind = "OFFLINE_PREP_EXTRUSION_CONTRACT"

    def run(
        self,
        record: dict[str, Any],
        buffers: LoadedBuffers,
        context: AdapterContext,
    ) -> AdapterResult:
        repo = context.repo_root
        ext_compose = _load_extrusion_compose(repo)

        target_seed = record["seed"]
        target_building = record["building_id"]
        target_members = record["members"]
        target_member_ids = {m["member_id"] for m in target_members}

        failure_reasons: list[str] = []

        # 1) Execute original unmodified CLI: capture.mjs -> compose.py
        orig_info: dict[str, Any] = {"invoked": False}
        orig_data: dict[str, Any] | None = None
        orig_pinned_ids: set[str] = set()
        orig_target_building_entry: dict[str, Any] | None = None

        if context.run_original_cli:
            cap_proc = run_subprocess_timed(
                [context.node_bin, "tools/extrusion_prep/capture.mjs", "."],
                cwd=repo,
            )
            tmp_cap = context.work_dir / "extrusion_prep_orig_capture.json"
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
                comp_proc = run_subprocess_timed(
                    [context.python_bin, "-B", "tools/extrusion_prep/compose.py", str(tmp_cap)],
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
                    "pinned_scope": "seed=11, planDistrict(11,3) [nw_01, ne_01, sw_01], 30 selected corner/f1-spandrel parts",
                }
                if comp_proc["returncode"] == 0:
                    orig_data = json.loads(comp_proc["stdout"])
                    orig_info["status"] = "PASS"
                    for b in orig_data["buildings"]:
                        for item in b["individual"]:
                            orig_pinned_ids.add(item["id"])
                        if target_seed == 11 and b["building_id"] == target_building:
                            orig_target_building_entry = b
                    orig_info["key_metrics"] = {
                        "status": orig_data["status"],
                        "buildings_count": len(orig_data["buildings"]),
                        "selected_total_parts": len(orig_pinned_ids),
                        "target_building_in_pinned_snapshot": orig_target_building_entry is not None,
                    }
                else:
                    orig_info["status"] = "FAIL"
                    orig_info["reason"] = comp_proc["stderr"] or f"compose exit {comp_proc['returncode']}"
                    failure_reasons.append(f"original_cli_compose_failed: {orig_info['reason']}")

        intersected_ids = sorted(target_member_ids & orig_pinned_ids) if target_seed == 11 else []

        # 2) Run original compose.audit_member(p) across ALL target members from Unified Building Record
        def _run_adapter():
            passed_base = 0
            passed_split = 0
            blocked_base_reasons: Counter[str] = Counter()
            blocked_split_reasons: Counter[str] = Counter()
            blocked_member_samples: list[dict[str, str]] = []
            by_id: dict[str, dict[str, Any]] = {}
            selected_parts: list[dict[str, Any]] = []

            for m in target_members:
                part = _member_to_extrusion_part(m)
                if _SELECTED_REGEX.search(part["id"]):
                    selected_parts.append(part)
                try:
                    res = ext_compose.audit_member(part)
                    passed_base += 1
                    split_res = res.get("split")
                    if isinstance(split_res, dict) and "blocked" in split_res:
                        reason = str(split_res["blocked"])
                        blocked_split_reasons[reason] += 1
                    else:
                        passed_split += 1
                    by_id[part["id"]] = res
                except ValueError as exc:
                    reason = str(exc)
                    blocked_base_reasons[reason] += 1
                    if len(blocked_member_samples) < 25:
                        blocked_member_samples.append({"member_id": part["id"], "reason": reason})
                    by_id[part["id"]] = {"id": part["id"], "blocked": reason}

            # Run original overlap_pairs on the selected facade subset (matches compose.py scope)
            overlaps: list[dict[str, Any]] = []
            overlap_error: str | None = None
            if selected_parts:
                try:
                    overlaps = ext_compose.overlap_pairs(selected_parts)
                except ValueError as exc:
                    overlap_error = str(exc)
            return {
                "passed_base_count": passed_base,
                "passed_split_count": passed_split,
                "blocked_base_count": len(target_members) - passed_base,
                "blocked_base_reasons": dict(blocked_base_reasons),
                "blocked_split_reasons": dict(blocked_split_reasons),
                "blocked_member_samples": blocked_member_samples,
                "selected_subset_count": len(selected_parts),
                "selected_subset_overlap_pairs": overlaps,
                "selected_subset_overlap_error": overlap_error,
                "by_id_summary": {
                    mid: (
                        {"blocked": r["blocked"]}
                        if "blocked" in r
                        else {
                            "base_triangle_sha256": r["base"]["triangle_sha256"],
                            "base_volume_m3": r["base"]["volume_m3"],
                            "split_blocked": r["split"].get("blocked") if isinstance(r["split"], dict) else None,
                        }
                    )
                    for mid, r in by_id.items()
                },
            }

        input_digest = sha256_bytes(canonical_json_bytes({
            "building_id": target_building,
            "seed": target_seed,
            "source_bundle_sha256": record["source_bundle_sha256"],
            "member_count": len(target_members),
        }))

        adapter_out, cpu_ms, wall_ms = timed_call(_run_adapter)
        out_bytes = canonical_json_bytes(adapter_out)

        # Cross-verify all intersected members against original CLI compose.py output
        cross_check: dict[str, Any] = {"compared_to_original_cli": False, "intersected_members": len(intersected_ids)}
        if orig_target_building_entry is not None and intersected_ids:
            mismatches = []
            for orig_item in orig_target_building_entry["individual"]:
                mid = orig_item["id"]
                cand = adapter_out["by_id_summary"].get(mid)
                if cand is None:
                    mismatches.append(f"missing:{mid}")
                    continue
                if "blocked" in orig_item:
                    if cand.get("blocked") != orig_item["blocked"]:
                        mismatches.append(f"blocked_mismatch:{mid}")
                else:
                    if (
                        cand.get("base_triangle_sha256") != orig_item["base"]["triangle_sha256"]
                        or cand.get("base_volume_m3") != orig_item["base"]["volume_m3"]
                    ):
                        mismatches.append(f"geom_mismatch:{mid}")
            overlap_match = (
                adapter_out["selected_subset_overlap_pairs"]
                == orig_target_building_entry["positive_overlap_pairs"]
            )
            cross_check = {
                "compared_to_original_cli": True,
                "intersected_members": len(intersected_ids),
                "intersected_exact_matches": len(intersected_ids) - len(mismatches),
                "mismatches": mismatches,
                "selected_overlap_pairs_exact_match": overlap_match,
            }
            if mismatches or not overlap_match:
                failure_reasons.append(f"extrusion_cross_check_mismatch: {mismatches}")

        if target_seed == 11 and target_building in ("nw_01", "ne_01", "sw_01"):
            compatibility = "PARTIAL_FIXED_SNAPSHOT"
        else:
            compatibility = "INCOMPATIBLE_FIXED_SNAPSHOT"

        status = "FAIL" if failure_reasons else "PARTIAL_COMPATIBLE"

        return AdapterResult(
            tool_name=self.tool_name,
            tool_path=self.tool_path,
            stage_kind=self.stage_kind,
            status=status,
            target_compatibility=compatibility,
            member_coverage={
                "total_target_members": len(target_members),
                "intersected_pinned_members": len(intersected_ids),
                "adapter_evaluated_members": len(target_members),
                "adapter_passed_members": adapter_out["passed_base_count"],
                "adapter_blocked_members": adapter_out["blocked_base_count"],
                "adapter_excluded_members": 0,
                "coverage_ratio": round(adapter_out["passed_base_count"] / len(target_members), 6),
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
                    "passed_base_count": adapter_out["passed_base_count"],
                    "passed_split_count": adapter_out["passed_split_count"],
                    "blocked_base_count": adapter_out["blocked_base_count"],
                    "blocked_base_reasons": adapter_out["blocked_base_reasons"],
                    "blocked_split_reasons": adapter_out["blocked_split_reasons"],
                    "selected_subset_overlap_pairs_count": len(adapter_out["selected_subset_overlap_pairs"]),
                },
                "failed_members": adapter_out["blocked_member_samples"],
            },
            domain_limitations=[
                "Original CLI pins planDistrict(11,3) (3 buildings, 30 selected parts; only 10/387 intersect nw_01).",
                "Bounded to canonical axis-aligned local boxes; thin facade members fail vw185 quantization and are honestly reported as blocked.",
                "Corner pillar positive overlaps and unapproved material scale policies remain product-blocking.",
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
