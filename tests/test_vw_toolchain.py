"""Comprehensive Phase-1 Single-Building Research Toolchain test suite.

Covers:
1. Real end-to-end nw_01 (planDistrict(11,1)) run invoking all 5 archived tools.
2. Independent Node bakeSector cross-check of all 5 vertex attributes + index + LOD tiers.
3. Genuinely independent A1 -> B -> A2 verification (distinct runs, A1==A2, B!=A1).
4. Exhaustive negative test matrix:
   - Wrong LOD offset (tier-local read as global, +1000 shift)
   - Missing triangles & truncated binary buffers
   - Duplicate/wrong member IDs, building mismatch, triangle ownership swap
   - Material role swap (same-sem and cross-sem) & LOD tier used as material
   - Tampered source hashes & working-tree source modification
   - Different scene revisions, worlds, and observation frames
   - Illegal numeric values (NaN/Inf/bool/negative/empty/fake 1x1x1 box)
   - Display/Observation -> Authoritative write-back & provenance cycles
   - Mid-pipeline failures, crash-before-pointer recovery, stale revision, corrupt manifest, disk budget
"""

from __future__ import annotations

import array
import copy
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.vw_toolchain.adapters import ChcOfflineAdapter  # noqa: E402
from tools.vw_toolchain.adapters.base import detect_node_binary  # noqa: E402
from tools.vw_toolchain.ir_validator import (  # noqa: E402
    ValidationError,
    validate_observation_frame,
    validate_record_dir,
)
from tools.vw_toolchain.pipeline import (  # noqa: E402
    run_independent_aba,
    run_single_building_pipeline,
)
from tools.vw_toolchain.publisher import (  # noqa: E402
    PublicationError,
    commit_publication,
    create_staging_dir,
    new_run_id,
    read_current_publication,
    recover_latest_valid_publication,
)


def _rewrite_buffer_and_meta(rec_dir: Path, rec: dict, buf_name: str, new_bytes: bytes) -> None:
    meta = rec["buffers"][buf_name]
    (rec_dir / meta["path"]).write_bytes(new_bytes)
    meta["bytes"] = len(new_bytes)
    elem_bytes = 4
    meta["element_count"] = len(new_bytes) // elem_bytes
    meta["count"] = meta["element_count"] // meta["item_size"]
    meta["sha256"] = hashlib.sha256(new_bytes).hexdigest()


class TestPhase1SingleBuildingToolchain(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="vw_toolchain_test_")
        cls.tmp_root = Path(cls._tmp.name)
        cls.node_bin, cls.node_ver = detect_node_binary()
        # Capture one clean nw_01 record dir to clone for fast negative mutation tests
        cls.base_cap_dir = cls.tmp_root / "base_capture"
        proc = subprocess.run(
            [
                cls.node_bin,
                str(REPO_ROOT / "tools/vw_toolchain/capture_building.mjs"),
                "--repo-root", str(REPO_ROOT),
                "--out-dir", str(cls.base_cap_dir),
                "--seed", "11",
                "--count", "1",
                "--building-id", "nw_01",
                "--scene-revision", "1",
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        cls.base_cap_stdout = json.loads(proc.stdout)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def _clone_capture(self, name: str) -> tuple[Path, dict]:
        dst = self.tmp_root / name
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(self.base_cap_dir, dst)
        rec = json.loads((dst / "record.json").read_text(encoding="utf-8"))
        return dst, rec

    # ------------------------------------------------------------------
    # 1. End-to-End Positive Test (All 5 Real Archived Tools on nw_01)
    # ------------------------------------------------------------------
    def test_01_full_e2e_nw01_all_five_tools(self) -> None:
        out_dir = self.tmp_root / "e2e_nw01"
        report = run_single_building_pipeline(
            repo_root=REPO_ROOT,
            out_dir=out_dir,
            building_id="nw_01",
            seed=11,
            count=1,
            scene_revision=1,
            run_original_cli=True,
        )
        self.assertEqual(report["status"], "OFFLINE_PREP_PASS", report.get("failure_reasons"))
        self.assertEqual(report["target"]["building_id"], "nw_01")
        self.assertEqual(report["target"]["seed"], 11)
        self.assertTrue(report["publication"]["committed"])
        self.assertEqual(report["publication"]["publication_revision"], 1)

        # Verify readiness honesty (offline usable != engine integrated != GPU/player verified)
        self.assertTrue(report["readiness"]["offline_tool_usable"])
        self.assertFalse(report["readiness"]["engine_integrated"])
        self.assertFalse(report["readiness"]["player_and_gpu_verified"])
        wait_scopes = {w["scope"] for w in report["unknown_and_wait_input"]}
        self.assertIn("native_gpu_and_presented_pixels", wait_scopes)
        self.assertIn("production_engine_integration", wait_scopes)
        self.assertIn("live_player_playtest", wait_scopes)

        # Verify all 5 archived tools ran both original CLI and adapter
        by_tool = {a["tool_name"]: a for a in report["adapters"]}
        self.assertEqual(
            set(by_tool.keys()),
            {"extrusion_prep", "chc_offline", "vw_depth_light", "numeric_truth", "facade_member_period_prep"},
        )
        for name, a in by_tool.items():
            self.assertTrue(a["original_cli"]["invoked"], name)
            self.assertEqual(a["original_cli"]["status"], "PASS", name)
            self.assertTrue(a["adapter_run"]["invoked"], name)
            self.assertEqual(a["adapter_run"]["status"], "PASS", name)
            self.assertFalse(a["may_write_authoritative"], name)
            self.assertEqual(a["runtime_evidence"]["gpu_status"], "WAIT_INPUT", name)

        # Verify honest compatibility classifications & exact member intersections
        self.assertEqual(by_tool["chc_offline"]["target_compatibility"], "EXACT_SAME_SOURCE")
        self.assertEqual(by_tool["chc_offline"]["member_coverage"]["intersected_pinned_members"], 387)
        self.assertTrue(by_tool["chc_offline"]["adapter_run"]["cross_check"]["draw_order_exact_match"])

        self.assertEqual(by_tool["vw_depth_light"]["target_compatibility"], "SAME_BUILDING_PINNED_CAMERA")
        self.assertEqual(by_tool["vw_depth_light"]["member_coverage"]["intersected_pinned_members"], 387)
        self.assertEqual(by_tool["vw_depth_light"]["adapter_run"]["cross_check"]["triangle_index_mismatches"], 0)
        self.assertEqual(by_tool["vw_depth_light"]["adapter_run"]["cross_check"]["triangle_owner_mismatches"], 0)

        self.assertEqual(by_tool["extrusion_prep"]["target_compatibility"], "PARTIAL_FIXED_SNAPSHOT")
        self.assertEqual(by_tool["extrusion_prep"]["member_coverage"]["intersected_pinned_members"], 10)
        self.assertEqual(by_tool["extrusion_prep"]["adapter_run"]["cross_check"]["intersected_exact_matches"], 10)
        self.assertEqual(by_tool["extrusion_prep"]["member_coverage"]["adapter_passed_members"], 158)
        self.assertEqual(by_tool["extrusion_prep"]["member_coverage"]["adapter_blocked_members"], 229)

        self.assertEqual(by_tool["numeric_truth"]["target_compatibility"], "INCOMPATIBLE_FIXED_SNAPSHOT")
        self.assertEqual(by_tool["numeric_truth"]["member_coverage"]["intersected_pinned_members"], 0)
        self.assertEqual(by_tool["numeric_truth"]["member_coverage"]["adapter_passed_members"], 387)
        self.assertEqual(by_tool["numeric_truth"]["adapter_run"]["key_metrics"]["degenerate_triangles"], 0)
        self.assertEqual(by_tool["numeric_truth"]["adapter_run"]["key_metrics"]["inward_wound_triangles"], 0)

        self.assertEqual(by_tool["facade_member_period_prep"]["target_compatibility"], "PARTIAL_FIXED_SNAPSHOT")
        self.assertEqual(by_tool["facade_member_period_prep"]["member_coverage"]["intersected_pinned_members"], 133)
        self.assertTrue(by_tool["facade_member_period_prep"]["adapter_run"]["cross_check"]["id_set_exact_match"])
        self.assertEqual(by_tool["facade_member_period_prep"]["adapter_run"]["cross_check"]["max_integer_n_diff"], 0)

        # Verify committed publication reads back validly
        cur = read_current_publication(out_dir)
        self.assertEqual(cur["status"], "VALID")
        self.assertEqual(cur["manifest"]["publication_revision"], 1)

    # ------------------------------------------------------------------
    # 2. Independent Oracle Verification of Binary Attributes & Global LOD Ranges
    # ------------------------------------------------------------------
    def test_02_independent_bake_sector_oracle_match(self) -> None:
        rec, bufs, summary = validate_record_dir(self.base_cap_dir, repo_root=REPO_ROOT)
        self.assertTrue(summary["valid"])
        self.assertEqual(summary["member_count"], 387)
        self.assertEqual(summary["macro_members"], 205)
        self.assertEqual(summary["detail_members"], 182)
        self.assertEqual(summary["vertex_count"], 9288)
        self.assertEqual(summary["triangle_count"], 4644)
        self.assertEqual(summary["distinct_role_count"], 14)

        # Independently invoke Node bakeSector and hash all 5 attributes + index
        js = """
import {createHash} from 'node:crypto';
import {planDistrict} from './web/tw-buildings/city/district.mjs';
import {generateBuilding} from './web/tw-buildings/city/grammar.mjs';
import {bakeSector} from './web/tw-buildings/city/bake.mjs';
const lot = planDistrict(11, 1).lots[0];
const b = generateBuilding(lot, 11);
const baked = bakeSector(b.parts, {keyColors: b.paletteColors, owner: lot.id});
const g = baked.geometry;
const h = (arr) => createHash('sha256').update(new Uint8Array(arr.buffer, arr.byteOffset, arr.byteLength)).digest('hex');
console.log(JSON.stringify({
  position: h(g.attributes.position.array),
  normal: h(g.attributes.normal.array),
  aCol: h(g.attributes.aCol.array),
  aUv: h(g.attributes.aUv.array),
  aSem: h(g.attributes.aSem.array),
  index: h(g.index.array),
  macroCount: baked.lists.macro.length,
  detailCount: baked.lists.detail.length,
}));
"""
        raw = subprocess.check_output(
            [
                self.node_bin,
                "--no-warnings",
                "--input-type=module",
                "--experimental-loader",
                "./tools/vw138_three_loader.mjs",
                "-e",
                js,
            ],
            cwd=REPO_ROOT,
        )
        oracle = json.loads(raw)
        for attr in ("position", "normal", "aCol", "aUv", "aSem", "index"):
            self.assertEqual(bufs.digests[attr], oracle[attr], f"mismatch on {attr}")
        self.assertEqual(rec["lod_tiers"]["macro"]["index_count"], oracle["macroCount"])
        self.assertEqual(rec["lod_tiers"]["detail"]["index_offset"], oracle["macroCount"])
        self.assertEqual(rec["lod_tiers"]["detail"]["index_count"], oracle["detailCount"])

    # ------------------------------------------------------------------
    # 3. Genuine Independent A1 -> B -> A2 Execution (Full 5 Archived Tools)
    # ------------------------------------------------------------------
    def test_03_independent_aba_execution(self) -> None:
        aba_dir = self.tmp_root / "aba_runs"
        aba = run_independent_aba(
            repo_root=REPO_ROOT,
            out_dir=aba_dir,
            a_building="nw_01",
            a_seed=11,
            a_count=1,
            b_building="nw_01",
            b_seed=17,
            b_count=1,
            run_original_cli=True,
        )
        self.assertTrue(aba["ok"], aba["checks"])
        self.assertTrue(aba["checks"]["distinct_run_ids"])
        self.assertTrue(aba["checks"]["a1_equals_a2_record_sha256"])
        self.assertTrue(aba["checks"]["a1_equals_a2_all_binary_buffers"])
        self.assertTrue(aba["checks"]["a1_equals_a2_all_adapter_outputs"])
        self.assertTrue(aba["checks"]["b_distinct_from_a1"])
        self.assertEqual(aba["reports"]["A1"]["status"], "OFFLINE_PREP_PASS")
        self.assertEqual(aba["reports"]["A2"]["status"], "OFFLINE_PREP_PASS")

        # On B (seed=17), vw_depth_light must honestly report INCOMPATIBLE_FIXED_SNAPSHOT + WAIT_INPUT
        b_adapters = {a["tool_name"]: a for a in aba["reports"]["B"]["adapters"]}
        self.assertEqual(b_adapters["vw_depth_light"]["target_compatibility"], "INCOMPATIBLE_FIXED_SNAPSHOT")
        self.assertEqual(b_adapters["vw_depth_light"]["status"], "WAIT_INPUT")
        self.assertEqual(aba["reports"]["B"]["status"], "WAIT_INPUT_PARTIAL")

    # ------------------------------------------------------------------
    # 4. Negative Tests: Wrong LOD Offsets & Missing Triangles
    # ------------------------------------------------------------------
    def test_04_negative_wrong_lod_offset_tier_local_as_global(self) -> None:
        d, rec = self._clone_capture("neg_lod_tier_local")
        detail_m = next(m for m in rec["members"] if m["lod_tier"] == "detail")
        # Simulate VW-388/395 bug: using tier-local range directly as global range
        detail_m["global_index_range"] = list(detail_m["tier_local_index_range"])
        detail_m["triangle_range"] = [detail_m["global_index_range"][0] // 3, detail_m["global_index_range"][1] // 3]
        with self.assertRaises(ValidationError) as ctx:
            validate_record_dir(d, repo_root=REPO_ROOT, record_override=rec)
        self.assertEqual(ctx.exception.code, "LOD_OFFSET_MISMATCH")

    def test_05_negative_wrong_lod_offset_shifted_1000(self) -> None:
        d, rec = self._clone_capture("neg_lod_shift_1000")
        m0 = rec["members"][0]
        m0["global_index_range"] = [m0["global_index_range"][0] + 999, m0["global_index_range"][1] + 999]
        m0["triangle_range"] = [m0["global_index_range"][0] // 3, m0["global_index_range"][1] // 3]
        with self.assertRaises(ValidationError) as ctx:
            validate_record_dir(d, repo_root=REPO_ROOT, record_override=rec)
        self.assertEqual(ctx.exception.code, "LOD_OFFSET_MISMATCH")

    def test_06_negative_missing_detail_triangles_and_truncated_index(self) -> None:
        # Case A: drop last detail member (missing 12 detail triangles)
        d, rec = self._clone_capture("neg_missing_tris")
        rec["members"] = [m for m in rec["members"] if m["member_index"] != len(rec["members"]) - 1]
        with self.assertRaises(ValidationError) as ctx:
            validate_record_dir(d, repo_root=REPO_ROOT, record_override=rec)
        self.assertEqual(ctx.exception.code, "MISSING_TRIANGLES")

        # Case B: truncate index.u32 on disk
        d2, _ = self._clone_capture("neg_truncated_index")
        idx_path = d2 / "buffers" / "index.u32"
        idx_path.write_bytes(idx_path.read_bytes()[:-12])
        with self.assertRaises(ValidationError) as ctx2:
            validate_record_dir(d2, repo_root=REPO_ROOT)
        self.assertEqual(ctx2.exception.code, "BUFFER_SIZE_MISMATCH")

    # ------------------------------------------------------------------
    # 5. Negative Tests: Duplicate/Wrong Members & Triangle Ownership
    # ------------------------------------------------------------------
    def test_07_negative_duplicate_wrong_member_and_owner_swap(self) -> None:
        # Duplicate member_id
        d, rec = self._clone_capture("neg_dup_member")
        rec["members"][1]["member_id"] = rec["members"][0]["member_id"]
        with self.assertRaises(ValidationError) as ctx:
            validate_record_dir(d, repo_root=REPO_ROOT, record_override=rec)
        self.assertEqual(ctx.exception.code, "DUPLICATE_MEMBER_ID")

        # Wrong building ownership prefix
        d2, rec2 = self._clone_capture("neg_wrong_owner")
        rec2["members"][0]["member_id"] = "ne_01/core/main"
        with self.assertRaises(ValidationError) as ctx2:
            validate_record_dir(d2, repo_root=REPO_ROOT, record_override=rec2)
        self.assertEqual(ctx2.exception.code, "BUILDING_OWNERSHIP_MISMATCH")

        # Swapped triangle_member.u32 ownership
        d3, rec3 = self._clone_capture("neg_tri_owner_swap")
        tmem = array.array("I")
        tmem.frombytes((d3 / "buffers" / "triangle_member.u32").read_bytes())
        tmem[0] = 1  # wrong member index for tri 0
        _rewrite_buffer_and_meta(d3, rec3, "triangle_member", tmem.tobytes())
        with self.assertRaises(ValidationError) as ctx3:
            validate_record_dir(d3, repo_root=REPO_ROOT, record_override=rec3)
        self.assertEqual(ctx3.exception.code, "TRIANGLE_MEMBER_MAP_MISMATCH")

    # ------------------------------------------------------------------
    # 6. Negative Tests: Material Swap & LOD Tier as Material
    # ------------------------------------------------------------------
    def test_08_negative_material_swap_and_tier_as_material(self) -> None:
        # LOD tier masquerading as material role (VW-398 failure mode)
        d, rec = self._clone_capture("neg_tier_as_role")
        rec["members"][0]["role"] = "macro"
        with self.assertRaises(ValidationError) as ctx:
            validate_record_dir(d, repo_root=REPO_ROOT, record_override=rec)
        self.assertEqual(ctx.exception.code, "INVALID_MATERIAL_ROLE")

        # Cross-semantic role swap (cladding <-> glass)
        d2, rec2 = self._clone_capture("neg_mat_swap_cross")
        m_clad = next(m for m in rec2["members"] if m["role"] == "cladding")
        m_glass = next(m for m in rec2["members"] if m["role"] == "glass")
        m_clad["role"], m_glass["role"] = m_glass["role"], m_clad["role"]
        with self.assertRaises(ValidationError) as ctx2:
            validate_record_dir(d2, repo_root=REPO_ROOT, record_override=rec2)
        self.assertEqual(ctx2.exception.code, "ROLE_SEM_MISMATCH")

        # Same-semantic role swap (cladding <-> stone, both sem_id=1) — caught via exact urbanAlbedoFor!
        d3, rec3 = self._clone_capture("neg_mat_swap_same_sem")
        m_c = next(m for m in rec3["members"] if m["role"] == "cladding")
        m_s = next(m for m in rec3["members"] if m["role"] == "stone")
        m_c["role"], m_s["role"] = m_s["role"], m_c["role"]
        with self.assertRaises(ValidationError) as ctx3:
            validate_record_dir(d3, repo_root=REPO_ROOT, record_override=rec3)
        self.assertEqual(ctx3.exception.code, "MATERIAL_ALBEDO_MISMATCH")

    # ------------------------------------------------------------------
    # 7. Negative Tests: Tampered Source Hash & Working-Tree Drift
    # ------------------------------------------------------------------
    def test_09_negative_tampered_source_hash_and_tree_drift(self) -> None:
        # Flip 1 hex char in source_files sha256
        d, rec = self._clone_capture("neg_tamper_sha")
        orig = rec["source_files"][0]["sha256"]
        rec["source_files"][0]["sha256"] = ("0" if orig[0] != "0" else "1") + orig[1:]
        with self.assertRaises(ValidationError) as ctx:
            validate_record_dir(d, repo_root=REPO_ROOT, record_override=rec)
        self.assertEqual(ctx.exception.code, "SOURCE_HASH_MISMATCH")

        # Simulate modified working-tree file while record still carries old hashes
        fake_repo = self.tmp_root / "fake_modified_repo"
        if fake_repo.exists():
            shutil.rmtree(fake_repo)
        for sf in rec["source_files"]:
            src = REPO_ROOT / sf["path"]
            dst_f = fake_repo / sf["path"]
            dst_f.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst_f)
        # Modify 1 byte in grammar.mjs
        g_file = fake_repo / "web/tw-buildings/city/grammar.mjs"
        g_file.write_bytes(g_file.read_bytes() + b"\n// drifted\n")
        with self.assertRaises(ValidationError) as ctx2:
            validate_record_dir(self.base_cap_dir, repo_root=fake_repo)
        self.assertEqual(ctx2.exception.code, "SOURCE_HASH_MISMATCH")

    # ------------------------------------------------------------------
    # 8. Negative Tests: Different Revision / World / Frame
    # ------------------------------------------------------------------
    def test_10_negative_revision_world_and_frame_mismatch(self) -> None:
        d, rec = self._clone_capture("neg_rev_mix")
        rec["members"][0]["scene_revision"] = 2
        with self.assertRaises(ValidationError) as ctx:
            validate_record_dir(d, repo_root=REPO_ROOT, record_override=rec)
        self.assertEqual(ctx.exception.code, "REVISION_MISMATCH")

        d2, rec2 = self._clone_capture("neg_world_mix")
        rec2["members"][0]["world_id"] = "other-world"
        with self.assertRaises(ValidationError) as ctx2:
            validate_record_dir(d2, repo_root=REPO_ROOT, record_override=rec2)
        self.assertEqual(ctx2.exception.code, "WORLD_MISMATCH")

        # Observation frame checks: negative frame, wrong revision, NaN camera, authoritative writeback
        base_obs = {
            "stage": "ObservationEvidence",
            "authority": "DISPLAY_ONLY",
            "may_write_authoritative": False,
            "frame": 5,
            "world_id": "tw-city-tokyo",
            "building_id": "nw_01",
            "scene_revision": 1,
            "source_bundle_sha256": rec["source_bundle_sha256"],
            "camera": {"eye": [5.0, 14.0, 15.0], "target": [-19.0, 14.0, -17.0], "near": 1.0, "far": 80.0},
        }
        validate_observation_frame(
            base_obs,
            expected_world_id="tw-city-tokyo",
            expected_building_id="nw_01",
            expected_scene_revision=1,
            expected_source_bundle_sha256=rec["source_bundle_sha256"],
        )
        for field_mut, expected_code in (
            ({"frame": -1}, "INVALID_FRAME"),
            ({"frame": True}, "INVALID_FRAME"),
            ({"scene_revision": 99}, "REVISION_MISMATCH"),
            ({"world_id": "wrong"}, "WORLD_MISMATCH"),
            ({"camera": {"eye": [math.nan, 0.0, 0.0], "near": 1.0, "far": 10.0}}, "INVALID_CAMERA"),
            ({"authority": "AUTHORITATIVE"}, "AUTHORITY_WRITEBACK_FORBIDDEN"),
        ):
            bad = copy.deepcopy(base_obs)
            bad.update(field_mut)
            with self.assertRaises(ValidationError) as octx:
                validate_observation_frame(
                    bad,
                    expected_world_id="tw-city-tokyo",
                    expected_building_id="nw_01",
                    expected_scene_revision=1,
                    expected_source_bundle_sha256=rec["source_bundle_sha256"],
                )
            self.assertEqual(octx.exception.code, expected_code)

    # ------------------------------------------------------------------
    # 9. Negative Tests: Illegal Numbers, Fake 1x1x1 Box, Authority Write-Back
    # ------------------------------------------------------------------
    def test_11_negative_illegal_numbers_fake_box_and_authority_writeback(self) -> None:
        # NaN inside binary position.f32
        d, rec = self._clone_capture("neg_nan_pos")
        pos = array.array("f")
        pos.frombytes((d / "buffers" / "position.f32").read_bytes())
        pos[0] = float("nan")
        _rewrite_buffer_and_meta(d, rec, "position", pos.tobytes())
        with self.assertRaises(ValidationError) as ctx:
            validate_record_dir(d, repo_root=REPO_ROOT, record_override=rec)
        self.assertEqual(ctx.exception.code, "NONFINITE_BUFFER_VALUE")

        # Bool masquerading as scene_revision
        d2, rec2 = self._clone_capture("neg_bool_rev")
        rec2["scene_revision"] = True
        with self.assertRaises(ValidationError) as ctx2:
            validate_record_dir(d2, repo_root=REPO_ROOT, record_override=rec2)
        self.assertEqual(ctx2.exception.code, "INVALID_SCENE_REVISION")

        # Fake default 1x1x1 box replacing real source_geometry
        d3, rec3 = self._clone_capture("neg_fake_1x1x1")
        rec3["members"][0]["source_geometry"] = {
            "origin": [0.0, 0.0],
            "yaw": 0.0,
            "poly": [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
            "z": [0.0, 1.0],
        }
        with self.assertRaises(ValidationError) as ctx3:
            validate_record_dir(d3, repo_root=REPO_ROOT, record_override=rec3)
        self.assertEqual(ctx3.exception.code, "BAKED_SOURCE_GEOMETRY_MISMATCH")

        # Display -> Authoritative write-back via forged provenance graph
        d4, rec4 = self._clone_capture("neg_writeback_graph")
        rec4["provenance_graph"].append({
            "node_id": "vm:forged_writeback",
            "stage": "VectorMember",
            "parents": ["dg:nw_01"],
            "authority": "OFFLINE_AUTHORITATIVE_SNAPSHOT",
        })
        with self.assertRaises(ValidationError) as ctx4:
            validate_record_dir(d4, repo_root=REPO_ROOT, record_override=rec4)
        self.assertEqual(ctx4.exception.code, "AUTHORITY_WRITEBACK_FORBIDDEN")

        # may_write_authoritative = True
        d5, rec5 = self._clone_capture("neg_may_write_true")
        rec5["may_write_authoritative"] = True
        with self.assertRaises(ValidationError) as ctx5:
            validate_record_dir(d5, repo_root=REPO_ROOT, record_override=rec5)
        self.assertEqual(ctx5.exception.code, "AUTHORITY_VIOLATION")

    # ------------------------------------------------------------------
    # 10. Negative Tests: Mid-Pipeline Failure, Crash Recovery & Rollback Safety
    # ------------------------------------------------------------------
    def test_12_negative_mid_failure_rollback_crash_retry_and_corrupt_manifest(self) -> None:
        pub_root = self.tmp_root / "atomic_pub"

        # 1) Commit valid rev 1
        rep1 = run_single_building_pipeline(
            repo_root=REPO_ROOT,
            out_dir=pub_root,
            building_id="nw_01",
            seed=11,
            count=1,
            run_original_cli=False,
        )
        self.assertEqual(rep1["status"], "WAIT_INPUT_PARTIAL")
        cur1 = read_current_publication(pub_root)
        self.assertEqual(cur1["status"], "VALID")
        self.assertEqual(cur1["manifest"]["publication_revision"], 1)
        rev1_rel = cur1["manifest"]["release_relpath"]

        # 2) Inject mid-pipeline failure during chc_offline adapter -> MUST NOT overwrite rev 1!
        rep_fail = run_single_building_pipeline(
            repo_root=REPO_ROOT,
            out_dir=pub_root,
            building_id="nw_01",
            seed=11,
            count=1,
            run_original_cli=False,
            inject_failure="during_adapter:chc_offline",
        )
        self.assertEqual(rep_fail["status"], "FAIL")
        self.assertFalse(rep_fail["publication"]["committed"])
        self.assertEqual(rep_fail["publication"]["preserved_current_revision"], 1)
        self.assertTrue(Path(rep_fail["publication"]["failure_report_path"]).is_file())
        cur_after_fail = read_current_publication(pub_root)
        self.assertEqual(cur_after_fail["status"], "VALID")
        self.assertEqual(cur_after_fail["manifest"]["publication_revision"], 1)
        self.assertEqual(cur_after_fail["manifest"]["release_relpath"], rev1_rel)

        # 3) Inject crash AFTER release dir move BEFORE current.json swap -> rev 1 intact + retry succeeds!
        rep_crash = run_single_building_pipeline(
            repo_root=REPO_ROOT,
            out_dir=pub_root,
            building_id="nw_01",
            seed=11,
            count=1,
            run_original_cli=False,
            inject_failure="after_release_move_before_pointer",
        )
        self.assertEqual(rep_crash["status"], "FAIL")
        cur_after_crash = read_current_publication(pub_root)
        self.assertEqual(cur_after_crash["status"], "VALID")
        self.assertEqual(cur_after_crash["manifest"]["publication_revision"], 1)

        # Retry cleanly (must NOT fail with VERSION_ALREADY_EXISTS!)
        rep2 = run_single_building_pipeline(
            repo_root=REPO_ROOT,
            out_dir=pub_root,
            building_id="nw_01",
            seed=11,
            count=1,
            run_original_cli=False,
        )
        self.assertEqual(rep2["status"], "WAIT_INPUT_PARTIAL")
        cur2 = read_current_publication(pub_root)
        self.assertEqual(cur2["status"], "VALID")
        self.assertEqual(cur2["manifest"]["publication_revision"], 2)

        # 4) Stale revision (rev 1 over rev 2) rejected!
        rep_stale = run_single_building_pipeline(
            repo_root=REPO_ROOT,
            out_dir=pub_root,
            building_id="nw_01",
            seed=11,
            count=1,
            run_original_cli=False,
            publication_revision=1,
        )
        self.assertEqual(rep_stale["status"], "FAIL")
        self.assertEqual(read_current_publication(pub_root)["manifest"]["publication_revision"], 2)

        # 5) 1-byte disk budget rejected cleanly!
        rep_budget = run_single_building_pipeline(
            repo_root=REPO_ROOT,
            out_dir=pub_root,
            building_id="nw_01",
            seed=11,
            count=1,
            run_original_cli=False,
            max_disk_bytes=1,
        )
        self.assertEqual(rep_budget["status"], "FAIL")
        self.assertEqual(read_current_publication(pub_root)["manifest"]["publication_revision"], 2)

        # 6) Empty {} manifest must be reported as UNKNOWN (never VALID!)
        (pub_root / "current.json").write_text("{}", encoding="utf-8")
        self.assertEqual(read_current_publication(pub_root)["status"], "UNKNOWN")

    # ------------------------------------------------------------------
    # 11. Negative Test: Unknown Building ID Fails Closed
    # ------------------------------------------------------------------
    def test_13_negative_unknown_building_id(self) -> None:
        out_dir = self.tmp_root / "neg_unknown_bldg"
        rep = run_single_building_pipeline(
            repo_root=REPO_ROOT,
            out_dir=out_dir,
            building_id="nonexistent_99",
            seed=11,
            count=1,
            run_original_cli=False,
        )
        self.assertEqual(rep["status"], "FAIL")
        self.assertFalse(rep["publication"]["committed"])

    # ------------------------------------------------------------------
    # 12. Adversarial Audit Hardening Tests
    # ------------------------------------------------------------------
    def test_14_negative_audit_hardening_bypass_regressions(self) -> None:
        # (a) Dropped member faces (only 2 triangles instead of 12)
        d1, rec1 = self._clone_capture("neg_dropped_faces")
        rec1["members"][0]["tier_local_index_range"] = [0, 6]
        rec1["members"][0]["global_index_range"] = [0, 6]
        rec1["members"][0]["triangle_range"] = [0, 2]
        rec1["members"][0]["triangle_count"] = 2
        with self.assertRaises(ValidationError) as ctx1:
            validate_record_dir(d1, repo_root=REPO_ROOT, record_override=rec1)
        self.assertEqual(ctx1.exception.code, "DROPPED_OR_EXTRA_MEMBER_FACES")

        # (b) Tampered binary aUv (even on final vertex)
        d2, rec2 = self._clone_capture("neg_tamper_uv")
        uv_arr = array.array("f")
        uv_arr.frombytes((d2 / "buffers" / "aUv.f32").read_bytes())
        uv_arr[-1] += 0.25
        _rewrite_buffer_and_meta(d2, rec2, "aUv", uv_arr.tobytes())
        with self.assertRaises(ValidationError) as ctx2:
            validate_record_dir(d2, repo_root=REPO_ROOT, record_override=rec2)
        self.assertEqual(ctx2.exception.code, "BAKED_AUV_MISMATCH")

        # (c) Orphan unreferenced vertex appended to all 5 vertex buffers
        d3, rec3 = self._clone_capture("neg_orphan_vertex")
        for bname, item_size in (("position", 3), ("normal", 3), ("aCol", 3), ("aUv", 2), ("aSem", 4)):
            arr = array.array("f")
            arr.frombytes((d3 / rec3["buffers"][bname]["path"]).read_bytes())
            arr.extend([0.0] * item_size)
            _rewrite_buffer_and_meta(d3, rec3, bname, arr.tobytes())
        rec3["geometry_summary"]["vertex_count"] += 1
        with self.assertRaises(ValidationError) as ctx3:
            validate_record_dir(d3, repo_root=REPO_ROOT, record_override=rec3)
        self.assertEqual(ctx3.exception.code, "ORPHAN_VERTICES")

        # (d) Forged stage='VectorMember' with AUTHORITATIVE tag
        d4, rec4 = self._clone_capture("neg_forged_stage")
        rec4["stage"] = "VectorMember"
        rec4["authority"] = "AUTHORITATIVE_PHYSICS"
        with self.assertRaises(ValidationError) as ctx4:
            validate_record_dir(d4, repo_root=REPO_ROOT, record_override=rec4)
        self.assertEqual(ctx4.exception.code, "INVALID_STAGE")

        # (e) Forged member.provenance writeback
        d5, rec5 = self._clone_capture("neg_member_prov")
        rec5["members"][0]["provenance"]["stage"] = "VectorMember"
        rec5["members"][0]["provenance"]["parent_stage"] = "DisplayGeometry"
        with self.assertRaises(ValidationError) as ctx5:
            validate_record_dir(d5, repo_root=REPO_ROOT, record_override=rec5)
        self.assertEqual(ctx5.exception.code, "AUTHORITY_WRITEBACK_FORBIDDEN")

        # (f) Provenance graph cycle
        d6, rec6 = self._clone_capture("neg_prov_cycle")
        rec6["provenance_graph"].append({
            "node_id": "dg:cycle_a",
            "stage": "DisplayGeometry",
            "parents": ["dg:cycle_b"],
            "authority": "OFFLINE_PREP_DISPLAY_DERIVED",
        })
        rec6["provenance_graph"].append({
            "node_id": "dg:cycle_b",
            "stage": "DisplayGeometry",
            "parents": ["dg:cycle_a"],
            "authority": "OFFLINE_PREP_DISPLAY_DERIVED",
        })
        with self.assertRaises(ValidationError) as ctx6:
            validate_record_dir(d6, repo_root=REPO_ROOT, record_override=rec6)
        self.assertEqual(ctx6.exception.code, "PROVENANCE_CYCLE")

        # (g) Empty camera {} rejected by validate_observation_frame
        with self.assertRaises(ValidationError) as ctx7:
            validate_observation_frame(
                {
                    "stage": "ObservationEvidence",
                    "authority": "DISPLAY_ONLY",
                    "may_write_authoritative": False,
                    "frame": 0,
                    "world_id": "tw-city-tokyo",
                    "building_id": "nw_01",
                    "scene_revision": 1,
                    "source_bundle_sha256": rec1["source_bundle_sha256"],
                    "camera": {},
                },
                expected_world_id="tw-city-tokyo",
                expected_building_id="nw_01",
                expected_scene_revision=1,
                expected_source_bundle_sha256=rec1["source_bundle_sha256"],
            )
        self.assertEqual(ctx7.exception.code, "INVALID_CAMERA")

        # (h) Path traversal in source_files rejected
        d8, rec8 = self._clone_capture("neg_path_traversal")
        rec8["source_files"][0]["path"] = "../../etc/passwd"
        with self.assertRaises(ValidationError) as ctx8:
            validate_record_dir(d8, repo_root=REPO_ROOT, record_override=rec8)
        self.assertEqual(ctx8.exception.code, "INVALID_SOURCE_PATH")

        # (i) Non-finite JSON constant (NaN) in record.json rejected
        d9, _ = self._clone_capture("neg_json_nan")
        txt = (d9 / "record.json").read_text(encoding="utf-8")
        (d9 / "record.json").write_text(txt.replace('"emis": 0', '"emis": NaN', 1), encoding="utf-8")
        with self.assertRaises(ValidationError) as ctx9:
            validate_record_dir(d9, repo_root=REPO_ROOT)
        self.assertEqual(ctx9.exception.code, "NONFINITE_JSON")

        # (j) Commit over corrupt {} current.json MUST fail closed and preserve prior releases!
        pub_corrupt = self.tmp_root / "pub_corrupt_fail_closed"
        rep_ok = run_single_building_pipeline(
            repo_root=REPO_ROOT,
            out_dir=pub_corrupt,
            building_id="nw_01",
            seed=11,
            count=1,
            run_original_cli=False,
        )
        self.assertEqual(rep_ok["status"], "WAIT_INPUT_PARTIAL")
        rel1_dir = Path(rep_ok["publication"]["release_dir"])
        self.assertTrue(rel1_dir.is_dir())
        # Verify on-disk report.json has truthful publication metadata (not committed=False)
        disk_rep = json.loads((rel1_dir / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(disk_rep["publication"]["status"], "STAGED_FOR_ATOMIC_COMMIT")
        self.assertEqual(disk_rep["publication"]["publication_revision"], 1)

        # Corrupt current.json with {} -> subsequent run MUST fail closed & keep rel1_dir intact!
        (pub_corrupt / "current.json").write_text("{}", encoding="utf-8")
        rep_blocked = run_single_building_pipeline(
            repo_root=REPO_ROOT,
            out_dir=pub_corrupt,
            building_id="nw_01",
            seed=11,
            count=1,
            run_original_cli=False,
        )
        self.assertEqual(rep_blocked["status"], "FAIL")
        self.assertFalse(rep_blocked["publication"]["committed"])
        self.assertTrue(rel1_dir.is_dir(), "Prior release directory must NOT be deleted on corrupt manifest")
        self.assertEqual(read_current_publication(pub_corrupt)["status"], "UNKNOWN")

    # ------------------------------------------------------------------
    # 13. Sol High Rework Item 1: Real Generator Binding
    # ------------------------------------------------------------------
    def test_15_rework1_generator_binding_rejects_forged_seed_lot_id_and_geometry(self) -> None:
        # (a) Forged lot coordinate while source file hashes & binary buffers remain intact
        d1, rec1 = self._clone_capture("rework1_forged_lot")
        rec1["lot"]["cx"] += 0.25
        with self.assertRaises(ValidationError) as ctx1:
            validate_record_dir(d1, repo_root=REPO_ROOT, record_override=rec1)
        self.assertEqual(ctx1.exception.code, "GENERATOR_BINDING_MISMATCH")

        # (b) Forged seed (claiming seed=17 on nw_01 actually generated from seed=11)
        d2, rec2 = self._clone_capture("rework1_forged_seed")
        rec2["seed"] = 17
        with self.assertRaises(ValidationError) as ctx2:
            validate_record_dir(d2, repo_root=REPO_ROOT, record_override=rec2)
        self.assertEqual(ctx2.exception.code, "GENERATOR_BINDING_MISMATCH")

        # (c) Forged member source_geometry WITH self-consistent re-baked/re-signed buffers!
        # Take member 0's exact geometry shifted by +0.5m in Y in BOTH source_geometry AND binary buffers:
        # passes every buffer/attribute/topology/source-hash check, caught ONLY by real generator binding!
        d3, rec3 = self._clone_capture("rework1_forged_geom_resigned")
        m0 = rec3["members"][0]
        dy = 0.5
        m0["source_geometry"]["poly"] = [[pt[0], pt[1] + dy] for pt in m0["source_geometry"]["poly"]]
        m0["baked_aabb"]["lo"][1] += dy
        m0["baked_aabb"]["hi"][1] += dy
        # Update position.f32 and aUv.f32 for member 0's 24 vertices (indices 0..35 -> verts 0..23)
        pos_arr = array.array("f")
        pos_arr.frombytes((d3 / "buffers" / "position.f32").read_bytes())
        nor_arr = array.array("f")
        nor_arr.frombytes((d3 / "buffers" / "normal.f32").read_bytes())
        uv_arr = array.array("f")
        uv_arr.frombytes((d3 / "buffers" / "aUv.f32").read_bytes())
        idx_arr = array.array("I")
        idx_arr.frombytes((d3 / "buffers" / "index.u32").read_bytes())
        m0_verts = sorted({idx_arr[j] for j in range(m0["global_index_range"][0], m0["global_index_range"][1])})
        for vi in m0_verts:
            pos_arr[vi * 3 + 1] += dy
            # On vertical walls (|ny| <= 0.9), V = (0,1,0) so aUv.v increases by dy
            if abs(nor_arr[vi * 3 + 1]) <= 0.9:
                uv_arr[vi * 2 + 1] += dy
        _rewrite_buffer_and_meta(d3, rec3, "position", pos_arr.tobytes())
        _rewrite_buffer_and_meta(d3, rec3, "aUv", uv_arr.tobytes())
        # Recompute global geometry_summary AABB
        ys = [pos_arr[k] for k in range(1, len(pos_arr), 3)]
        rec3["geometry_summary"]["aabb_lo"][1] = min(ys)
        rec3["geometry_summary"]["aabb_hi"][1] = max(ys)
        # Without generator binding it would pass all buffer checks; WITH generator binding it MUST fail!
        validate_record_dir(d3, repo_root=REPO_ROOT, record_override=rec3, verify_generator=False)
        with self.assertRaises(ValidationError) as ctx3:
            validate_record_dir(d3, repo_root=REPO_ROOT, record_override=rec3, verify_generator=True)
        self.assertEqual(ctx3.exception.code, "GENERATOR_BINDING_MISMATCH")

    # ------------------------------------------------------------------
    # 14. Sol High Rework Item 2: Re-Signed Wrong aSem.y & Duplicate/Missing Faces
    # ------------------------------------------------------------------
    def test_16_rework2_resigned_wrong_asem_y_and_duplicate_missing_face_topology(self) -> None:
        # (a) Tamper aSem.y and re-sign aSem.f32 hash
        d1, rec1 = self._clone_capture("rework2_resigned_asem_y")
        sem_arr = array.array("f")
        sem_arr.frombytes((d1 / "buffers" / "aSem.f32").read_bytes())
        sem_arr[1] = 0.123456 if abs(sem_arr[1] - 0.123456) > 1e-3 else 0.654321
        _rewrite_buffer_and_meta(d1, rec1, "aSem", sem_arr.tobytes())
        with self.assertRaises(ValidationError) as ctx1:
            validate_record_dir(d1, repo_root=REPO_ROOT, record_override=rec1)
        self.assertEqual(ctx1.exception.code, "BAKED_ASEM_Y_MISMATCH")

        # (b) Duplicate face + missing face (overwrite face 1 [cap B, verts 4..7] with an exact
        #     copy of face 0 [cap A, verts 0..3] across all 5 vertex buffers and re-sign all hashes!
        #     All 8 corners remain hit by the 4 side faces, 6 vertex groups & 12 tris remain intact!)
        d2, rec2 = self._clone_capture("rework2_dup_missing_face")
        for bname, item_size in (("position", 3), ("normal", 3), ("aCol", 3), ("aUv", 2), ("aSem", 4)):
            arr = array.array("f")
            arr.frombytes((d2 / rec2["buffers"][bname]["path"]).read_bytes())
            # Copy verts 0..3 into verts 4..7
            arr[4 * item_size : 8 * item_size] = arr[0 : 4 * item_size]
            _rewrite_buffer_and_meta(d2, rec2, bname, arr.tobytes())
        with self.assertRaises(ValidationError) as ctx2:
            validate_record_dir(d2, repo_root=REPO_ROOT, record_override=rec2)
        self.assertEqual(ctx2.exception.code, "DUPLICATE_OR_MISSING_FACE_TOPOLOGY")

    # ------------------------------------------------------------------
    # 15. Sol High Rework Item 3: Strict DAG (No Isolated or Wrong-Source Nodes)
    # ------------------------------------------------------------------
    def test_17_rework3_strict_dag_forbids_isolated_and_wrong_source_nodes(self) -> None:
        # (a) Isolated dead-end DisplayGeometry node
        d1, rec1 = self._clone_capture("rework3_isolated_sink")
        rec1["provenance_graph"].append({
            "node_id": "obs:dead_end",
            "stage": "ObservationEvidence",
            "parents": ["vm:nw_01"],
            "authority": "DISPLAY_ONLY",
        })
        with self.assertRaises(ValidationError) as ctx1:
            validate_record_dir(d1, repo_root=REPO_ROOT, record_override=rec1)
        self.assertEqual(ctx1.exception.code, "ISOLATED_PROVENANCE_NODE")

        # (b) Rootless non-source node
        d2, rec2 = self._clone_capture("rework3_rootless_node")
        rec2["provenance_graph"].append({
            "node_id": "cg:orphan",
            "stage": "CompiledGeometry",
            "parents": [],
            "authority": "OFFLINE_PREP",
        })
        with self.assertRaises(ValidationError) as ctx2:
            validate_record_dir(d2, repo_root=REPO_ROOT, record_override=rec2)
        self.assertEqual(ctx2.exception.code, "ISOLATED_PROVENANCE_NODE")

        # (c) Extra / wrong SourceAsset node
        d3, rec3 = self._clone_capture("rework3_wrong_source")
        rec3["provenance_graph"].append({
            "node_id": "src:forged",
            "stage": "SourceAsset",
            "parents": [],
            "authority": "READ_ONLY_SOURCE",
        })
        with self.assertRaises(ValidationError) as ctx3:
            validate_record_dir(d3, repo_root=REPO_ROOT, record_override=rec3)
        self.assertEqual(ctx3.exception.code, "WRONG_SOURCE_NODE")

        # (d) Wrong-building VectorMember node (vm:ne_01 inside nw_01 record)
        d4, rec4 = self._clone_capture("rework3_wrong_building_node")
        rec4["provenance_graph"].append({
            "node_id": "vm:ne_01",
            "stage": "VectorMember",
            "parents": ["src:city-js"],
            "authority": "OFFLINE_AUTHORITATIVE_SNAPSHOT",
        })
        rec4["provenance_graph"][2]["parents"].append("vm:ne_01")
        with self.assertRaises(ValidationError) as ctx4:
            validate_record_dir(d4, repo_root=REPO_ROOT, record_override=rec4)
        self.assertEqual(ctx4.exception.code, "WRONG_SOURCE_NODE")

        # (e) DisplayGeometry bypassing VectorMember directly from SourceAsset
        d5, rec5 = self._clone_capture("rework3_bypass_vm")
        rec5["provenance_graph"] = [
            {"node_id": "src:city-js", "stage": "SourceAsset", "parents": [], "authority": "READ_ONLY_SOURCE"},
            {"node_id": "vm:nw_01", "stage": "VectorMember", "parents": ["src:city-js"], "authority": "OFFLINE_AUTHORITATIVE_SNAPSHOT"},
            {"node_id": "dg:nw_01", "stage": "DisplayGeometry", "parents": ["src:city-js"], "authority": "OFFLINE_PREP_DISPLAY_DERIVED"},
        ]
        with self.assertRaises(ValidationError) as ctx5:
            validate_record_dir(d5, repo_root=REPO_ROOT, record_override=rec5)
        self.assertEqual(ctx5.exception.code, "WRONG_SOURCE_NODE")

    # ------------------------------------------------------------------
    # 16. Sol High Rework Item 4: Strict 5-Adapter Execution Gate
    # ------------------------------------------------------------------
    def test_18_rework4_five_adapters_required_rejects_empty_and_partial_pass(self) -> None:
        # (a) Empty adapters=[] MUST FAIL closed and NOT commit!
        out_empty = self.tmp_root / "rework4_empty_adapters"
        rep_empty = run_single_building_pipeline(
            repo_root=REPO_ROOT,
            out_dir=out_empty,
            building_id="nw_01",
            seed=11,
            count=1,
            adapters=[],
            run_original_cli=False,
        )
        self.assertEqual(rep_empty["status"], "FAIL")
        self.assertFalse(rep_empty["publication"]["committed"])
        self.assertFalse(rep_empty["readiness"]["offline_tool_usable"])
        self.assertFalse(rep_empty["readiness"]["all_five_tools_verified"])
        self.assertTrue(any("EMPTY_ADAPTERS" in r for r in rep_empty["failure_reasons"]))

        # (b) Duplicate adapters MUST FAIL closed!
        out_dup = self.tmp_root / "rework4_dup_adapters"
        rep_dup = run_single_building_pipeline(
            repo_root=REPO_ROOT,
            out_dir=out_dup,
            building_id="nw_01",
            seed=11,
            count=1,
            adapters=[ChcOfflineAdapter(), ChcOfflineAdapter()],
            run_original_cli=False,
        )
        self.assertEqual(rep_dup["status"], "FAIL")
        self.assertFalse(rep_dup["publication"]["committed"])
        self.assertTrue(any("DUPLICATE_ADAPTER" in r for r in rep_dup["failure_reasons"]))

        # (c) Partial 1-adapter subset MUST NOT claim OFFLINE_PREP_PASS or offline_tool_usable!
        out_sub = self.tmp_root / "rework4_partial_subset"
        rep_sub = run_single_building_pipeline(
            repo_root=REPO_ROOT,
            out_dir=out_sub,
            building_id="nw_01",
            seed=11,
            count=1,
            adapters=[ChcOfflineAdapter()],
            run_original_cli=False,
        )
        self.assertEqual(rep_sub["status"], "WAIT_INPUT_PARTIAL")
        self.assertFalse(rep_sub["readiness"]["offline_tool_usable"])
        self.assertFalse(rep_sub["readiness"]["all_five_tools_verified"])
        self.assertEqual(len(rep_sub["readiness"]["missing_required_tools"]), 4)
        self.assertNotIn("5 archived tool", rep_sub["readiness"]["summary"])

        # (d) CLI --adapters "" must fail with exit code 2
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "tools.vw_toolchain", "--adapters", "", "--out-dir", str(self.tmp_root / "rework4_cli_empty")],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 2)

    # ------------------------------------------------------------------
    # 17. Sol High Rework Item 5: Publisher Manifest Completeness, Missing current.json & Safe Recovery
    # ------------------------------------------------------------------
    def test_19_rework5_publisher_manifest_completeness_missing_current_and_recovery(self) -> None:
        pub = self.tmp_root / "rework5_pub"

        # Commit rev 1 and rev 2
        r1 = run_single_building_pipeline(
            repo_root=REPO_ROOT, out_dir=pub, building_id="nw_01", seed=11, count=1, run_original_cli=False,
        )
        r2 = run_single_building_pipeline(
            repo_root=REPO_ROOT, out_dir=pub, building_id="nw_01", seed=11, count=1, run_original_cli=False,
        )
        self.assertTrue(r1["publication"]["committed"])
        self.assertTrue(r2["publication"]["committed"])
        self.assertEqual(r2["publication"]["publication_revision"], 2)
        rel1_dir = Path(r1["publication"]["release_dir"])
        rel2_dir = Path(r2["publication"]["release_dir"])
        self.assertTrue(rel1_dir.is_dir() and rel2_dir.is_dir())

        cur_path = pub / "current.json"
        orig_cur_bytes = cur_path.read_bytes()
        orig_manifest = json.loads(orig_cur_bytes)
        # Verify manifest covers ALL 9 required files (record.json, report.json, 7 buffers)
        self.assertEqual(len(orig_manifest["files"]), 9)

        # (a) Manifest missing a required binary buffer -> UNKNOWN (INCOMPLETE_MANIFEST)
        incomplete = copy.deepcopy(orig_manifest)
        del incomplete["files"]["buffers/aSem.f32"]
        cur_path.write_text(json.dumps(incomplete), encoding="utf-8")
        st_inc = read_current_publication(pub)
        self.assertEqual(st_inc["status"], "UNKNOWN")
        self.assertIn("INCOMPLETE_MANIFEST", st_inc["reason"])

        # (b) Manifest publication_revision disagrees with release_relpath -> UNKNOWN (VERSION_DIR_MISMATCH)
        bad_ver = copy.deepcopy(orig_manifest)
        bad_ver["publication_revision"] = 99
        cur_path.write_text(json.dumps(bad_ver), encoding="utf-8")
        st_ver = read_current_publication(pub)
        self.assertEqual(st_ver["status"], "UNKNOWN")
        self.assertIn("VERSION_DIR_MISMATCH", st_ver["reason"])

        # (c) Delete current.json completely while releases/ has rev 1 and rev 2!
        cur_path.unlink()
        st_missing = read_current_publication(pub)
        self.assertEqual(st_missing["status"], "UNKNOWN")
        self.assertEqual(st_missing["recoverable_latest_revision"], 2)

        # Attempting a new commit while current.json is missing MUST FAIL CLOSED (never reset to rev 1 or delete releases!)
        r_blocked = run_single_building_pipeline(
            repo_root=REPO_ROOT, out_dir=pub, building_id="nw_01", seed=11, count=1, run_original_cli=False,
        )
        self.assertEqual(r_blocked["status"], "FAIL")
        self.assertFalse(r_blocked["publication"]["committed"])
        self.assertTrue(rel1_dir.is_dir() and rel2_dir.is_dir(), "Valid releases must NOT be deleted when current.json is missing")

        # (d) Explicitly recover latest valid release -> restores rev 2 cleanly, then safe retry commits rev 3!
        rec_res = recover_latest_valid_publication(pub)
        self.assertTrue(rec_res["recovered"])
        self.assertEqual(rec_res["publication_revision"], 2)
        st_recovered = read_current_publication(pub)
        self.assertEqual(st_recovered["status"], "VALID")
        self.assertEqual(st_recovered["manifest"]["publication_revision"], 2)

        r3 = run_single_building_pipeline(
            repo_root=REPO_ROOT, out_dir=pub, building_id="nw_01", seed=11, count=1, run_original_cli=False,
        )
        self.assertTrue(r3["publication"]["committed"])
        self.assertEqual(r3["publication"]["publication_revision"], 3)
        self.assertTrue(rel1_dir.is_dir() and rel2_dir.is_dir(), "Historical valid releases preserved across recovery and retry")

    # R3 publication regressions, using the real capture above.
    def _prepare(self, pub: Path, run: str) -> dict:
        stage = create_staging_dir(pub, run)
        shutil.copytree(self.base_cap_dir, stage, dirs_exist_ok=True)
        cap = self.base_cap_stdout
        return dict(run_id=run, staging_dir=stage, report={
            "status": "WAIT_INPUT_PARTIAL",
            "target": {k: cap[k] for k in ("seed", "building_id", "scene_revision")},
            "record_sha256": cap["record_sha256"],
            "source_bundle_sha256": cap["source_bundle_sha256"],
        })

    @staticmethod
    def _snapshot(pub: Path) -> dict:
        return {
            p.relative_to(pub).as_posix(): (p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest())
            for root in ("releases", ".commits") for p in (pub / root).rglob("*") if p.is_file()
        }

    def _child(self, pub: Path, run: str, where: str = ""):
        args = self._prepare(pub, run)
        script = """
import json, os, sys
from pathlib import Path
from tools.vw_toolchain.publisher import commit_publication
pub, run, where = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
replace = os.replace
def crash(src, dst):
    pointer = Path(dst) == pub / 'current.json'
    if pointer and where == 'before':
        os._exit(92)
    replace(src, dst)
    if where == 'move' and Path(dst).parent == pub / 'releases':
        os._exit(91)
    if pointer and where == 'after':
        os._exit(93)
os.replace = crash
commit_publication(pub, run_id=run, staging_dir=pub/'staging'/run, report=json.loads(sys.argv[4]))
"""
        return subprocess.Popen(
            [sys.executable, "-B", "-c", script, str(pub), run, where, json.dumps(args["report"])],
            cwd=REPO_ROOT,
        )

    def test_20_first_orphan_never_recovers(self):
        pub = self.tmp_root / "first_orphan"
        self.assertEqual(self._child(pub, "run_first", "move").wait(timeout=120), 91)
        snapshot = self._snapshot(pub)
        state = read_current_publication(pub)
        self.assertEqual(state["status"], "UNKNOWN")
        self.assertIsNone(state["recoverable_latest_revision"])
        with self.assertRaises(PublicationError):
            recover_latest_valid_publication(pub)
        with self.assertRaisesRegex(PublicationError, "RUN_ID_EXISTS"):
            commit_publication(pub, **self._prepare(pub, "run_first"))
        self.assertFalse((pub / "current.json").exists())
        self.assertEqual(snapshot, self._snapshot(pub))

    def test_21_pre_pointer_keeps_only_proven_head_and_accounts_for_orphans(self):
        pub = self.tmp_root / "pre_pointer"
        commit_publication(pub, **self._prepare(pub, "run_ok"))
        ptr = pub / "current.json"
        original = ptr.read_bytes()
        self.assertEqual(self._child(pub, "run_stop", "before").wait(timeout=120), 92)
        self.assertEqual(ptr.read_bytes(), original)
        saved = self._snapshot(pub)
        ptr.unlink()
        self.assertEqual(read_current_publication(pub)["recoverable_latest_revision"], 1)
        self.assertEqual(recover_latest_valid_publication(pub)["publication_revision"], 1)
        self.assertEqual(ptr.read_bytes(), original)
        with self.assertRaisesRegex(PublicationError, "RUN_ID_EXISTS"):
            commit_publication(pub, **self._prepare(pub, "run_stop"))
        # Two releases would fit, but the retained orphan has to count too.
        with self.assertRaisesRegex(PublicationError, "DISK_BUDGET_EXCEEDED"):
            commit_publication(pub, **self._prepare(pub, "run_limit"),
                               max_disk_bytes=2 * json.loads(original)["release_total_bytes"] + 65536)
        self.assertEqual(saved, self._snapshot(pub))
        self.assertEqual(ptr.read_bytes(), original)
        result = commit_publication(pub, **self._prepare(pub, "run_new"))
        self.assertEqual(result["publication_revision"], 2)
        self.assertLessEqual(saved.items(), self._snapshot(pub).items())

    def test_22_post_pointer_crash_and_missing_pointer(self):
        pub = self.tmp_root / "post_pointer"
        commit_publication(pub, **self._prepare(pub, "run_a"))
        self.assertEqual(self._child(pub, "run_b", "after").wait(timeout=120), 93)
        ptr = pub / "current.json"
        head = ptr.read_bytes()
        self.assertEqual(read_current_publication(pub)["manifest"]["publication_revision"], 2)
        saved = self._snapshot(pub)
        ptr.unlink()
        self.assertEqual(recover_latest_valid_publication(pub)["publication_revision"], 2)
        self.assertEqual(head, ptr.read_bytes())
        self.assertEqual(saved, self._snapshot(pub))
        # Double fault before the first reader witnesses the swap. No guess.
        self.assertEqual(self._child(pub, "run_c", "after").wait(timeout=120), 93)
        ptr.unlink()
        saved = self._snapshot(pub)
        self.assertIsNone(read_current_publication(pub)["recoverable_latest_revision"])
        with self.assertRaisesRegex(PublicationError, "COMMIT_UNCERTAIN"):
            recover_latest_valid_publication(pub)
        self.assertFalse(ptr.exists())
        self.assertEqual(saved, self._snapshot(pub))

    def test_23_stale_pointer_never_reuses_committed_revision(self):
        pub = self.tmp_root / "stale"
        ptr = pub / "current.json"
        commit_publication(pub, **self._prepare(pub, "run_a"))
        old = ptr.read_bytes()
        commit_publication(pub, **self._prepare(pub, "run_b"))
        new = ptr.read_bytes()
        saved = self._snapshot(pub)
        ptr.write_bytes(old)
        self.assertEqual(read_current_publication(pub)["status"], "UNKNOWN")
        args = self._prepare(pub, "run_c")
        with self.assertRaises(PublicationError):
            commit_publication(pub, **args)
        self.assertEqual(saved, self._snapshot(pub))
        self.assertEqual(old, ptr.read_bytes())
        recover_latest_valid_publication(pub)
        self.assertEqual(new, ptr.read_bytes())
        self.assertEqual(commit_publication(pub, **args)["publication_revision"], 3)
        self.assertLessEqual(saved.items(), self._snapshot(pub).items())

    def test_24_manifest_only_and_resigned_report_disagree_with_record(self):
        pub = self.tmp_root / "identity"
        release = Path(commit_publication(pub, **self._prepare(pub, "run_a"))["release_dir"])
        ptr = pub / "current.json"
        manifest = json.loads(ptr.read_bytes())
        ptr.write_bytes(b"\xff")
        self.assertEqual(read_current_publication(pub)["status"], "UNKNOWN")
        fake = dict(building_id="made_up", seed=999, scene_revision=888)
        manifest.update(**fake, source_bundle_sha256="0" * 64)
        ptr.write_text(json.dumps(manifest), encoding="utf-8")
        self.assertEqual(read_current_publication(pub)["status"], "UNKNOWN")
        path = release / "report.json"
        report = json.loads(path.read_bytes())
        report["target"].update(fake)
        report["source_bundle_sha256"] = manifest["source_bundle_sha256"]
        path.write_text(json.dumps(report), encoding="utf-8")
        manifest["files"]["report.json"] = {
            "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        manifest["release_total_bytes"] = sum(v["bytes"] for v in manifest["files"].values())
        ptr.write_text(json.dumps(manifest), encoding="utf-8")
        self.assertEqual(read_current_publication(pub)["status"], "UNKNOWN")
        ptr.unlink()
        with self.assertRaisesRegex(PublicationError, "IDENTITY_MISMATCH"):
            recover_latest_valid_publication(pub)
        self.assertFalse(ptr.exists())

    def test_25_direct_commit_validates_record_and_exact_buffer_set(self):
        pub = self.tmp_root / "direct"
        for fault in ("broken", "resigned", "metadata", "extra", "record", "source", "seed", "bool", "bytes"):
            with self.subTest(fault=fault):
                args = self._prepare(pub, "run_" + fault)
                stage = args["staging_dir"]
                report = args["report"]
                sem = stage / "buffers/aSem.f32"
                path = stage / "record.json"
                rec = json.loads(path.read_bytes())
                if fault == "broken":
                    sem.write_bytes(b"broken")
                elif fault in ("resigned", "metadata"):
                    if fault == "metadata":
                        rec["buffers"]["aSem"]["item_size"] = 3
                    else:
                        _rewrite_buffer_and_meta(stage, rec, "aSem", bytes(sem.stat().st_size))
                    path.write_text(json.dumps(rec), encoding="utf-8")
                    report["record_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
                elif fault == "extra":
                    (stage / "extra.txt").write_bytes(b"extra")
                elif fault == "record":
                    report["record_sha256"] = "0" * 64
                elif fault == "source":
                    report["source_bundle_sha256"] = "0" * 64
                elif fault == "seed":
                    report["target"]["seed"] = 17
                elif fault == "bool":
                    report["target"]["scene_revision"] = True
                elif fault == "bytes":
                    report["record_bytes"] = 1
                with self.assertRaises(PublicationError):
                    commit_publication(pub, **args)
                self.assertFalse((pub / "current.json").exists())
                self.assertFalse(self._snapshot(pub))

    def test_26_concurrent_processes_serialize_and_keep_receipts(self):
        pub = self.tmp_root / "concurrent"
        children = [self._child(pub, "run_" + key) for key in ("left", "right")]
        self.assertEqual([child.wait(timeout=120) for child in children], [0, 0])
        head = read_current_publication(pub)["manifest"]
        self.assertEqual((head["previous_revision"], head["publication_revision"]), (1, 2))
        self.assertEqual(len(list((pub / "releases").iterdir())), 2)
        self.assertEqual(len(list((pub / ".commits").glob("*.json"))), 2)
        with self.assertRaisesRegex(PublicationError, "RUN_ID_EXISTS"):
            commit_publication(pub, **self._prepare(pub, head["run_id"]))

    def test_27_missing_receipt_is_not_permission_to_reset(self):
        pub = self.tmp_root / "missing_receipt"
        commit_publication(pub, **self._prepare(pub, "run_a"))
        next((pub / ".commits").glob("*.json")).unlink()
        saved = self._snapshot(pub)
        self.assertEqual(read_current_publication(pub)["status"], "UNKNOWN")
        with self.assertRaises(PublicationError):
            recover_latest_valid_publication(pub)
        with self.assertRaises(PublicationError):
            commit_publication(pub, **self._prepare(pub, "run_b"))
        self.assertEqual(saved, self._snapshot(pub))

if __name__ == "__main__":
    unittest.main()
