"""Unit & regression tests for [VW-161] design-model import preflight tool."""
from __future__ import annotations

import copy
import importlib.util
import json
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = REPO_ROOT / "tools" / "VW-161-design-import-preflight.py"
SAMPLES_PATH = REPO_ROOT / "data" / "VW-161-design-import-samples.json"

_SPEC = importlib.util.spec_from_file_location("vw161_preflight", TOOL_PATH)
assert _SPEC and _SPEC.loader
vw161 = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(vw161)


class TestVW161DesignImportPreflight(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.samples = json.loads(SAMPLES_PATH.read_text(encoding="utf-8"))
        cls.by_id = {c["case_id"]: c for c in cls.samples["cases"]}

    def test_all_deterministic_samples_match_expected(self) -> None:
        for case in self.samples["cases"]:
            with self.subTest(case_id=case["case_id"]):
                res = vw161.validate_design_bundle(case["payload"])
                self.assertEqual(res["status"], case["expected_status"], msg=res["errors"])
                got_codes = {e["code"] for e in res["errors"]}
                for expected_code in case["expected_error_codes"]:
                    self.assertIn(expected_code, got_codes)
                self.assertIsInstance(res["elapsed_ms"], float)
                self.assertGreaterEqual(res["elapsed_ms"], 0.0)

    def test_valid_entry_bay_opening_and_budget_details(self) -> None:
        res = vw161.validate_design_bundle(self.by_id["valid_entry_bay"]["payload"])
        self.assertTrue(res["accepted"])
        self.assertEqual(res["status"],"OFFLINE_GEOMETRY_PASS")
        self.assertEqual(res["runtime_status"],"WAIT_INPUT")
        self.assertEqual(res["compiled_member_count"], 4)
        self.assertEqual(len(res["openings"]), 1)
        opening = res["openings"][0]
        self.assertTrue(opening["open"])
        self.assertTrue(opening["door"])
        self.assertAlmostEqual(opening["clear_width_m"], 1.6, places=4)
        self.assertAlmostEqual(opening["clear_height_m"], 2.8, places=4)
        self.assertEqual(opening["blocked_by"], {})
        self.assertGreater(res["budget"]["estimated_edges"], 0)
        self.assertTrue(res["budget"]["within_budget"])
        expected_bytes = 24 + 18 * res["budget"]["occupied_cells"]
        self.assertEqual(res["budget"]["estimated_vec1_bytes"], expected_bytes)

    def test_duplicate_identical_geometry_rejected(self) -> None:
        payload = copy.deepcopy(self.by_id["valid_entry_bay"]["payload"])
        dup = copy.deepcopy(payload["members"][1])
        dup["member_id"] = "entry_lintel_copy"
        dup["source_id"] = "src_dup_002"
        payload["members"].append(dup)
        res = vw161.validate_design_bundle(payload)
        self.assertEqual(res["status"], "REJECT")
        codes = {e["code"] for e in res["errors"]}
        self.assertIn("DUPLICATE_GEOMETRY", codes)

    def test_invalid_building_frame_rejected(self) -> None:
        payload = copy.deepcopy(self.by_id["valid_entry_bay"]["payload"])
        payload["forward_dir"] = [0.0, 1.0, 0.0]
        res = vw161.validate_design_bundle(payload)
        self.assertEqual(res["status"], "REJECT")
        codes = {e["code"] for e in res["errors"]}
        self.assertIn("INVALID_BUILDING_FRAME", codes)

    def test_additional_counterexamples_and_rotated_frame(self):
        sample=self.by_id["valid_entry_bay"]["payload"]
        def probe(mut,code):
            p=copy.deepcopy(sample);mut(p)
            r=vw161.validate_design_bundle(p)
            self.assertFalse(r["accepted"])
            self.assertIn(code,{e["code"] for e in r["errors"]})
        probe(lambda p:p.update(cell_size_m=.3),"VEC1_CELL_QUANTIZATION")
        probe(lambda p:p.update(forward_dir=[0,0,-1]),"UNAPPLIED_BUILDING_FRAME")
        probe(lambda p:p["members"][0].update(door=False),"OPENING_ROLE_FLAG_MISMATCH")
        probe(lambda p:p["members"][0].update(mirror=[False,True,False]),"NON_UPRIGHT_OPENING")
        probe(lambda p:p["members"][0].update(poly=[[0,0],[1,2]]),"UNSUPPORTED_MEMBER_FIELDS")
        probe(lambda p:p["members"][0].update(origin_m=[0.012,0,0]),"QUANTIZATION_OUT_OF_TOLERANCE")
        probe(lambda p:p["members"][0].update(surface_name="reserved_slot_127"),"INVALID_SURFACE_NAME")
        probe(lambda p:p["members"][0].update(color=-1),"INVALID_COLOR")
        p=copy.deepcopy(sample);p["members"]=p["members"][:1]
        p["members"][0].update(turns=[0,1,0],origin_m=[-2.,.2,1.4])
        p["zero_center_m"]=[0,.2,.2]
        r=vw161.validate_design_bundle(p)
        self.assertTrue(r["accepted"],r["errors"])
        self.assertEqual(r["runtime_status"],"WAIT_INPUT")
        self.assertEqual(r["openings"][0]["clear_width_cells"],4)
        c=r["compiled_members"][0]
        self.assertEqual(len(c["occupied_cells"]),c["cell_count"])
        self.assertAlmostEqual(c["physical_bounds_m"][0][0],-2.2)

    def test_cli_runs_samples_exit_zero(self) -> None:
        rc = vw161.main([str(SAMPLES_PATH)])
        self.assertEqual(rc, 0)

    def test_cli_single_reject_case_exit_one(self) -> None:
        tmp_path = REPO_ROOT / "data" / "._tmp_vw161_reject_test.json"
        try:
            tmp_path.write_text(
                json.dumps(self.by_id["reject_unsupported_shape_curve"]["payload"]),
                encoding="utf-8",
            )
            rc = vw161.main([str(tmp_path)])
            self.assertEqual(rc, 1)
        finally:
            if tmp_path.exists():
                tmp_path.unlink()


if __name__ == "__main__":
    unittest.main()
