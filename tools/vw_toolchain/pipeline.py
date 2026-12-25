"""Master Python orchestrator for the Phase-1 Single-Building Research Toolchain."""

from __future__ import annotations

import json
import platform
import subprocess
import sys
from pathlib import Path
from time import perf_counter_ns, process_time_ns
from typing import Any

from . import REPORT_SCHEMA, SCHEMA_VERSION
from .adapters import (
    AdapterContext,
    ToolAdapter,
    detect_node_binary,
    get_default_adapters,
)
from .adapters.base import canonical_json_bytes, run_subprocess_timed, sha256_bytes
from .ir_validator import ValidationError, validate_record_dir
from .publisher import (
    PublicationError,
    commit_publication,
    create_staging_dir,
    new_run_id,
    read_current_publication,
    record_failed_run,
)

REPO_ROOT_DEFAULT = Path(__file__).resolve().parents[2]
REQUIRED_FIVE_TOOLS: tuple[str, ...] = (
    "extrusion_prep",
    "chc_offline",
    "vw_depth_light",
    "numeric_truth",
    "facade_member_period_prep",
)


def _git_info(repo_root: Path) -> dict[str, Any]:
    info: dict[str, Any] = {"head": None, "tree": None, "dirty": None}
    try:
        info["head"] = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=repo_root, text=True, stderr=subprocess.DEVNULL
        ).strip()
        info["tree"] = subprocess.check_output(
            ["git", "rev-parse", "HEAD^{tree}"], cwd=repo_root, text=True, stderr=subprocess.DEVNULL
        ).strip()
        status_out = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=repo_root, text=True, stderr=subprocess.DEVNULL
        ).strip()
        info["dirty"] = bool(status_out)
    except Exception:
        pass
    return info


def run_single_building_pipeline(
    *,
    repo_root: Path | str = REPO_ROOT_DEFAULT,
    out_dir: Path | str,
    building_id: str = "nw_01",
    seed: int = 11,
    count: int = 1,
    scene_revision: int = 1,
    world_id: str = "tw-city-tokyo",
    adapters: list[ToolAdapter] | None = None,
    run_original_cli: bool = True,
    publication_revision: int | None = None,
    max_disk_bytes: int | None = None,
    inject_failure: str | None = None,
) -> dict[str, Any]:
    """Execute the full Phase-1 pipeline for one real urban building with atomic publication.

    Strict adapter completeness gate:
    - Empty `adapters=[]` or duplicate adapter names fail closed immediately without committing.
    - `status == 'OFFLINE_PREP_PASS'` and `readiness.offline_tool_usable == True` require ALL FIVE
      archived tool adapters to actually execute with their original CLIs and zero FAIL/WAIT_INPUT.
    - Any subset (<5 tools) or skipped original CLI is honestly marked `WAIT_INPUT_PARTIAL`
      with `all_five_tools_verified=False` and `offline_tool_usable=False`.
    """
    repo = Path(repo_root).resolve()
    pub_root = Path(out_dir).resolve()
    node_bin, node_version = detect_node_binary()
    selected_adapters = list(adapters) if adapters is not None else get_default_adapters()

    valid_fault_hooks = {
        "after_capture",
        "after_validate",
        "before_commit",
        "after_release_move_before_pointer",
    } | {f"during_adapter:{a.tool_name}" for a in selected_adapters}
    if inject_failure is not None and inject_failure not in valid_fault_hooks:
        raise ValueError(f"Unknown inject_failure hook: {inject_failure!r}")

    run_id = new_run_id()
    staging_dir = create_staging_dir(pub_root, run_id)
    tool_work_dir = staging_dir / "tool_work"
    tool_work_dir.mkdir(parents=True, exist_ok=True)

    wall_start = perf_counter_ns()
    cpu_start = process_time_ns()

    stages: list[dict[str, Any]] = []
    failure_reasons: list[str] = []
    source_bundle_sha256: str | None = None
    record_sha256: str | None = None
    record_bytes: int = 0
    building_meta: dict[str, Any] = {
        "world_id": world_id,
        "scene_revision": scene_revision,
        "seed": seed,
        "count": count,
        "building_id": building_id,
        "block": None,
        "archetype": None,
    }
    adapter_results: list[dict[str, Any]] = []
    wait_input_ledger: list[dict[str, str]] = [
        {
            "scope": "native_gpu_and_presented_pixels",
            "status": "WAIT_INPUT",
            "reason": "Phase-1 offline CPU pipeline only; no real GPU timer, WebGL framebuffer, or pixel readout.",
        },
        {
            "scope": "production_engine_integration",
            "status": "WAIT_INPUT",
            "reason": "Phase-1 does not modify world_game.py, collision, destruction, or production renderer.",
        },
        {
            "scope": "live_player_playtest",
            "status": "WAIT_INPUT",
            "reason": "No live gameplay, traversal, or destruction playtest evidence in Phase-1.",
        },
    ]

    def _finalize_failure(error_code: str, error_msg: str) -> dict[str, Any]:
        if error_msg not in failure_reasons:
            failure_reasons.append(f"{error_code}: {error_msg}")
        total_wall_ms = round((perf_counter_ns() - wall_start) / 1e6, 3)
        total_cpu_ms = round((process_time_ns() - cpu_start) / 1e6, 3)
        prev_pub = read_current_publication(pub_root)
        executed_names = [r["tool_name"] for r in adapter_results]
        missing_tools = sorted(set(REQUIRED_FIVE_TOOLS) - set(executed_names))
        report = {
            "schema": REPORT_SCHEMA,
            "schema_version": SCHEMA_VERSION,
            "run_id": run_id,
            "status": "FAIL",
            "git": _git_info(repo),
            "runtime": {
                "python_version": platform.python_version(),
                "node_version": node_version,
                "node_bin": node_bin,
                "platform": platform.platform(),
                "total_wall_ms": total_wall_ms,
                "total_cpu_ms": total_cpu_ms,
            },
            "target": building_meta,
            "source_bundle_sha256": source_bundle_sha256,
            "record_sha256": record_sha256,
            "record_bytes": record_bytes,
            "stages": stages,
            "adapters": adapter_results,
            "failure_reasons": failure_reasons,
            "unknown_and_wait_input": wait_input_ledger,
            "readiness": {
                "offline_tool_usable": False,
                "all_five_tools_verified": False,
                "executed_tools": executed_names,
                "missing_required_tools": missing_tools,
                "engine_integrated": False,
                "player_and_gpu_verified": False,
                "summary": "FAILED_NO_COMMIT_PREVIOUS_VALID_PRESERVED",
            },
            "publication": {
                "committed": False,
                "preserved_current_status": prev_pub["status"],
                "preserved_current_revision": (
                    prev_pub["manifest"]["publication_revision"]
                    if prev_pub["status"] == "VALID"
                    else None
                ),
            },
        }
        fail_path = record_failed_run(pub_root, run_id, report, staging_dir=staging_dir)
        report["publication"]["failure_report_path"] = str(fail_path)
        return report

    # ---- Pre-check: refuse empty or duplicate adapter lists (Item 4) ----
    if len(selected_adapters) == 0:
        stages.append({
            "stage": "adapter_preflight",
            "status": "FAIL",
            "reason": "empty adapter list: all five archived tool adapters are required for OFFLINE_PREP_PASS",
        })
        return _finalize_failure("EMPTY_ADAPTERS", "Refusing empty adapter list (0 tools cannot claim PASS)")

    seen_adapter_names: set[str] = set()
    for a in selected_adapters:
        if a.tool_name in seen_adapter_names:
            stages.append({
                "stage": "adapter_preflight",
                "status": "FAIL",
                "reason": f"duplicate adapter name: {a.tool_name}",
            })
            return _finalize_failure("DUPLICATE_ADAPTER", f"Duplicate adapter {a.tool_name}")
        seen_adapter_names.add(a.tool_name)

    # ---- Stage 1: Real building generation + real Three.js bakeSector (Node.js) ----
    cap_script = repo / "tools" / "vw_toolchain" / "capture_building.mjs"
    cap_cmd = [
        node_bin,
        str(cap_script),
        "--repo-root", str(repo),
        "--out-dir", str(staging_dir),
        "--seed", str(seed),
        "--count", str(count),
        "--building-id", str(building_id),
        "--scene-revision", str(scene_revision),
        "--world-id", str(world_id),
    ]
    try:
        cap_proc = run_subprocess_timed(cap_cmd, cwd=repo)
    except Exception as exc:
        stages.append({"stage": "building_capture_and_bake", "status": "FAIL", "reason": str(exc)})
        return _finalize_failure("CAPTURE_EXCEPTION", str(exc))

    if cap_proc["returncode"] != 0:
        stages.append({
            "stage": "building_capture_and_bake",
            "status": "FAIL",
            "wall_ms": cap_proc["wall_ms"],
            "reason": cap_proc["stderr"] or f"exit code {cap_proc['returncode']}",
        })
        return _finalize_failure("CAPTURE_FAILED", cap_proc["stderr"] or f"exit {cap_proc['returncode']}")

    try:
        cap_summary = json.loads(cap_proc["stdout"])
    except Exception as exc:
        stages.append({"stage": "building_capture_and_bake", "status": "FAIL", "reason": f"invalid capture JSON: {exc}"})
        return _finalize_failure("CAPTURE_INVALID_JSON", str(exc))
    source_bundle_sha256 = cap_summary["source_bundle_sha256"]
    record_sha256 = cap_summary["record_sha256"]
    record_bytes = cap_summary["record_bytes"]
    stages.append({
        "stage": "building_capture_and_bake",
        "status": "PASS",
        "wall_ms": cap_proc["wall_ms"],
        "node_cpu_ms": round(cap_summary["cpu_ms"], 3),
        "source_bundle_sha256": source_bundle_sha256,
        "output_sha256": record_sha256,
        "record_bytes": record_bytes,
        "buffers": cap_summary["buffers"],
        "member_count": cap_summary["member_count"],
        "vertex_count": cap_summary["vertex_count"],
        "triangle_count": cap_summary["triangle_count"],
    })

    if inject_failure == "after_capture":
        stages.append({"stage": "injected_fault", "status": "FAIL", "reason": "after_capture"})
        return _finalize_failure("INJECTED_FAILURE", "Injected failure after_capture")

    # ---- Stage 2: Independent IR, Real Generator Binding & Binary TypedArray Verification ----
    val_c0, val_w0 = process_time_ns(), perf_counter_ns()
    try:
        record, buffers, val_summary = validate_record_dir(
            staging_dir,
            repo_root=repo,
            node_bin=node_bin,
            verify_generator=True,
        )
    except ValidationError as exc:
        stages.append({
            "stage": "ir_and_binary_validation",
            "status": "FAIL",
            "wall_ms": round((perf_counter_ns() - val_w0) / 1e6, 3),
            "cpu_ms": round((process_time_ns() - val_c0) / 1e6, 3),
            "error_code": exc.code,
            "member_id": exc.member_id,
            "reason": str(exc),
        })
        return _finalize_failure(exc.code, str(exc))

    building_meta["block"] = record["block"]
    building_meta["archetype"] = record["archetype"]
    val_out_bytes = canonical_json_bytes(val_summary)
    stages.append({
        "stage": "ir_and_binary_validation",
        "status": "PASS",
        "wall_ms": round((perf_counter_ns() - val_w0) / 1e6, 3),
        "cpu_ms": round((process_time_ns() - val_c0) / 1e6, 3),
        "input_sha256": record_sha256,
        "output_sha256": sha256_bytes(val_out_bytes),
        "member_count": val_summary["member_count"],
        "macro_members": val_summary["macro_members"],
        "detail_members": val_summary["detail_members"],
        "triangle_count": val_summary["triangle_count"],
        "distinct_role_count": val_summary["distinct_role_count"],
        "total_binary_bytes": val_summary["total_binary_bytes"],
        "generator_binding": val_summary["generator_binding"],
        "max_errors": {
            "vertex_pos_m": val_summary["max_vertex_pos_error_m"],
            "normal": val_summary["max_normal_error"],
            "albedo": val_summary["max_albedo_error"],
            "uv_m": val_summary["max_uv_error_m"],
            "asem_y": val_summary["max_asem_y_error"],
        },
    })

    if inject_failure == "after_validate":
        stages.append({"stage": "injected_fault", "status": "FAIL", "reason": "after_validate"})
        return _finalize_failure("INJECTED_FAILURE", "Injected failure after_validate")

    # ---- Stage 3..7: Five Archived Tool Read-Only Adapters ----
    ctx = AdapterContext(
        repo_root=repo,
        node_bin=node_bin,
        node_version=node_version,
        python_bin=sys.executable,
        work_dir=tool_work_dir,
        run_original_cli=run_original_cli,
    )

    for adapter in selected_adapters:
        st_name = f"adapter_{adapter.tool_name}"
        if inject_failure == f"during_adapter:{adapter.tool_name}":
            stages.append({"stage": st_name, "status": "FAIL", "reason": f"injected failure in {adapter.tool_name}"})
            return _finalize_failure("INJECTED_FAILURE", f"Injected failure in adapter {adapter.tool_name}")

        ad_c0, ad_w0 = process_time_ns(), perf_counter_ns()
        try:
            res = adapter.run(record, buffers, ctx)
            res_dict = res.to_dict()
        except Exception as exc:
            stages.append({
                "stage": st_name,
                "status": "FAIL",
                "wall_ms": round((perf_counter_ns() - ad_w0) / 1e6, 3),
                "cpu_ms": round((process_time_ns() - ad_c0) / 1e6, 3),
                "reason": f"unhandled_adapter_exception: {exc}",
            })
            return _finalize_failure("ADAPTER_EXCEPTION", f"{adapter.tool_name}: {exc}")

        adapter_results.append(res_dict)
        if res.target_compatibility != "EXACT_SAME_SOURCE":
            wait_input_ledger.append({
                "scope": f"tool_snapshot_alignment:{adapter.tool_name}",
                "status": res.target_compatibility,
                "reason": (
                    f"{adapter.tool_path} original CLI snapshot compatibility={res.target_compatibility}; "
                    f"intersected_pinned_members={res.member_coverage['intersected_pinned_members']}/"
                    f"{res.member_coverage['total_target_members']}."
                ),
            })

        stages.append({
            "stage": st_name,
            "status": res.status,
            "target_compatibility": res.target_compatibility,
            "wall_ms": round((perf_counter_ns() - ad_w0) / 1e6, 3),
            "cpu_ms": round((process_time_ns() - ad_c0) / 1e6, 3),
            "member_coverage": res.member_coverage,
            "original_cli_sha256": res.original_cli.get("stdout_sha256"),
            "adapter_output_sha256": res.adapter_run.get("output_sha256"),
            "failure_reasons": res.failure_reasons,
        })

        if res.status == "FAIL":
            return _finalize_failure(
                "ADAPTER_FAILED",
                f"{adapter.tool_name}: {'; '.join(res.failure_reasons) or 'failed'}",
            )

    if inject_failure == "before_commit":
        stages.append({"stage": "atomic_publication", "status": "FAIL", "reason": "injected before_commit"})
        return _finalize_failure("INJECTED_FAILURE", "Injected failure before_commit")

    # ---- Strict 5-Tool Completeness & Readiness Classification (Item 4) ----
    executed_tools = [r["tool_name"] for r in adapter_results]
    missing_required_tools = sorted(set(REQUIRED_FIVE_TOOLS) - set(executed_tools))
    all_five_present = (len(missing_required_tools) == 0)
    all_five_orig_cli_passed = (
        all_five_present
        and all(
            r["original_cli"].get("invoked") is True and r["original_cli"].get("status") == "PASS"
            for r in adapter_results
            if r["tool_name"] in REQUIRED_FIVE_TOOLS
        )
    )
    all_five_adapters_invoked = (
        all_five_present
        and all(
            r["adapter_run"].get("invoked") is True and r["adapter_run"].get("status") == "PASS"
            for r in adapter_results
            if r["tool_name"] in REQUIRED_FIVE_TOOLS
        )
    )
    any_wait_input = any(r["status"] == "WAIT_INPUT" for r in adapter_results)

    if missing_required_tools:
        wait_input_ledger.append({
            "scope": "missing_required_adapters",
            "status": "WAIT_INPUT",
            "reason": f"Subset run omitted required archived tool adapter(s): {missing_required_tools}",
        })
    if not run_original_cli:
        wait_input_ledger.append({
            "scope": "original_cli_execution",
            "status": "WAIT_INPUT",
            "reason": "run_original_cli=False; original unmodified archived CLIs were not executed in this run.",
        })

    all_five_verified = (
        all_five_present
        and all_five_orig_cli_passed
        and all_five_adapters_invoked
        and not any_wait_input
    )

    if all_five_verified:
        final_status = "OFFLINE_PREP_PASS"
        readiness_summary = (
            "OFFLINE_PREP_ONLY (real single-building binary IR + all 5 archived tool CLIs & adapters verified; "
            "production engine integration, native GPU, and live playtest remain WAIT_INPUT)"
        )
    else:
        final_status = "WAIT_INPUT_PARTIAL"
        readiness_summary = (
            f"PARTIAL_OR_WAIT_INPUT (executed {len(executed_tools)}/5 required adapters, "
            f"missing={missing_required_tools}, original_cli_all_passed={all_five_orig_cli_passed}; "
            "cannot claim 5-tool OFFLINE_PREP_PASS)"
        )

    # ---- Stage 8: Atomic Publication ----
    total_wall_ms = round((perf_counter_ns() - wall_start) / 1e6, 3)
    total_cpu_ms = round((process_time_ns() - cpu_start) / 1e6, 3)

    report = {
        "schema": REPORT_SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "status": final_status,
        "git": _git_info(repo),
        "runtime": {
            "python_version": platform.python_version(),
            "node_version": node_version,
            "node_bin": node_bin,
            "platform": platform.platform(),
            "total_wall_ms": total_wall_ms,
            "total_cpu_ms": total_cpu_ms,
        },
        "target": building_meta,
        "source_bundle_sha256": source_bundle_sha256,
        "record_sha256": record_sha256,
        "record_bytes": record_bytes,
        "binary_buffers": {
            k: {"bytes": buffers.byte_sizes[k], "sha256": buffers.digests[k]}
            for k in sorted(buffers.digests)
        },
        "stages": stages,
        "adapters": adapter_results,
        "failure_reasons": [],
        "unknown_and_wait_input": wait_input_ledger,
        "readiness": {
            "offline_tool_usable": all_five_verified,
            "all_five_tools_verified": all_five_verified,
            "executed_tools": executed_tools,
            "missing_required_tools": missing_required_tools,
            "engine_integrated": False,
            "player_and_gpu_verified": False,
            "summary": readiness_summary,
        },
        "publication": {"committed": False},
    }

    pub_w0 = perf_counter_ns()
    try:
        pub_res = commit_publication(
            pub_root,
            run_id=run_id,
            staging_dir=staging_dir,
            report=report,
            publication_revision=publication_revision,
            max_disk_bytes=max_disk_bytes,
            inject_crash_before_pointer=(inject_failure == "after_release_move_before_pointer"),
        )
    except PublicationError as exc:
        stages.append({
            "stage": "atomic_publication",
            "status": "FAIL",
            "wall_ms": round((perf_counter_ns() - pub_w0) / 1e6, 3),
            "error_code": exc.code,
            "reason": str(exc),
        })
        return _finalize_failure(exc.code, str(exc))

    stages.append({
        "stage": "atomic_publication",
        "status": "PASS",
        "wall_ms": round((perf_counter_ns() - pub_w0) / 1e6, 3),
        "publication_revision": pub_res["publication_revision"],
        "manifest_sha256": pub_res["manifest_sha256"],
        "release_total_bytes": pub_res["release_total_bytes"],
    })
    report["publication"] = pub_res
    return report


def run_independent_aba(
    *,
    repo_root: Path | str = REPO_ROOT_DEFAULT,
    out_dir: Path | str,
    a_building: str = "nw_01",
    a_seed: int = 11,
    a_count: int = 1,
    b_building: str = "nw_01",
    b_seed: int = 17,
    b_count: int = 1,
    run_original_cli: bool = True,
) -> dict[str, Any]:
    """Execute genuinely independent A1 -> B -> A2 runs in isolated directories and cross-check."""
    base_dir = Path(out_dir).resolve()
    a1_dir = base_dir / "A1"
    b_dir = base_dir / "B"
    a2_dir = base_dir / "A2"

    rep_a1 = run_single_building_pipeline(
        repo_root=repo_root,
        out_dir=a1_dir,
        building_id=a_building,
        seed=a_seed,
        count=a_count,
        scene_revision=1,
        run_original_cli=run_original_cli,
    )
    rep_b = run_single_building_pipeline(
        repo_root=repo_root,
        out_dir=b_dir,
        building_id=b_building,
        seed=b_seed,
        count=b_count,
        scene_revision=1,
        run_original_cli=run_original_cli,
    )
    rep_a2 = run_single_building_pipeline(
        repo_root=repo_root,
        out_dir=a2_dir,
        building_id=a_building,
        seed=a_seed,
        count=a_count,
        scene_revision=1,
        run_original_cli=run_original_cli,
    )

    a1_eq_a2_record = (rep_a1["record_sha256"] == rep_a2["record_sha256"]) and (rep_a1["record_sha256"] is not None)
    a1_eq_a2_buffers = (rep_a1.get("binary_buffers") == rep_a2.get("binary_buffers"))
    a1_ad_hashes = {a["tool_name"]: a["adapter_run"].get("output_sha256") for a in rep_a1["adapters"]}
    a2_ad_hashes = {a["tool_name"]: a["adapter_run"].get("output_sha256") for a in rep_a2["adapters"]}
    b_ad_hashes = {a["tool_name"]: a["adapter_run"].get("output_sha256") for a in rep_b["adapters"]}

    a1_eq_a2_adapters = (a1_ad_hashes == a2_ad_hashes) and (set(a1_ad_hashes.keys()) == set(REQUIRED_FIVE_TOOLS))
    b_distinct_from_a1 = (
        rep_b["record_sha256"] != rep_a1["record_sha256"]
        and rep_b.get("binary_buffers") != rep_a1.get("binary_buffers")
    )
    distinct_runs = (len({rep_a1["run_id"], rep_b["run_id"], rep_a2["run_id"]}) == 3)
    all_five_executed_each = all(
        set(r["readiness"]["executed_tools"]) == set(REQUIRED_FIVE_TOOLS)
        for r in (rep_a1, rep_b, rep_a2)
    )

    ok = (
        rep_a1["status"] != "FAIL"
        and rep_b["status"] != "FAIL"
        and rep_a2["status"] != "FAIL"
        and a1_eq_a2_record
        and a1_eq_a2_buffers
        and a1_eq_a2_adapters
        and b_distinct_from_a1
        and distinct_runs
        and all_five_executed_each
    )

    return {
        "schema": "vw-toolchain-phase1-aba-v1",
        "ok": ok,
        "checks": {
            "distinct_run_ids": distinct_runs,
            "all_five_adapters_executed_in_each_run": all_five_executed_each,
            "a1_equals_a2_record_sha256": a1_eq_a2_record,
            "a1_equals_a2_all_binary_buffers": a1_eq_a2_buffers,
            "a1_equals_a2_all_adapter_outputs": a1_eq_a2_adapters,
            "b_distinct_from_a1": b_distinct_from_a1,
        },
        "summary": {
            "A1": {
                "run_id": rep_a1["run_id"],
                "status": rep_a1["status"],
                "target": rep_a1["target"],
                "record_sha256": rep_a1["record_sha256"],
                "position_sha256": rep_a1.get("binary_buffers", {}).get("position", {}).get("sha256"),
                "adapter_output_sha256": a1_ad_hashes,
                "wall_ms": rep_a1["runtime"]["total_wall_ms"],
            },
            "B": {
                "run_id": rep_b["run_id"],
                "status": rep_b["status"],
                "target": rep_b["target"],
                "record_sha256": rep_b["record_sha256"],
                "position_sha256": rep_b.get("binary_buffers", {}).get("position", {}).get("sha256"),
                "adapter_output_sha256": b_ad_hashes,
                "wall_ms": rep_b["runtime"]["total_wall_ms"],
            },
            "A2": {
                "run_id": rep_a2["run_id"],
                "status": rep_a2["status"],
                "target": rep_a2["target"],
                "record_sha256": rep_a2["record_sha256"],
                "position_sha256": rep_a2.get("binary_buffers", {}).get("position", {}).get("sha256"),
                "adapter_output_sha256": a2_ad_hashes,
                "wall_ms": rep_a2["runtime"]["total_wall_ms"],
            },
        },
        "reports": {"A1": rep_a1, "B": rep_b, "A2": rep_a2},
    }
