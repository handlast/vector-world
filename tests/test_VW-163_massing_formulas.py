#!/usr/bin/env python3
"""Unit tests for VW-163 standalone urban massing parametric formula drafts."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
import time
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = REPO_ROOT / "tools" / "VW-163-massing-formulas.py"

spec = importlib.util.spec_from_file_location("vw163_massing", TOOL_PATH)
assert spec is not None and spec.loader is not None
vw163 = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = vw163
spec.loader.exec_module(vw163)


class TestVW163MassingFormulas(unittest.TestCase):
    def test_positive_all_four_families_pass(self) -> None:
        results = [
            vw163.eval_m1_narrow_streetfront(vw163.M1Params(case_id="POS-M1")),
            vw163.eval_m2_podium_setback(vw163.M2Params(case_id="POS-M2")),
            vw163.eval_m3_highrise_tower(vw163.M3Params(case_id="POS-M3")),
            vw163.eval_m4_split_courtyard(vw163.M4Params(case_id="POS-M4")),
        ]
        for r in results:
            with self.subTest(case_id=r["case_id"]):
                self.assertEqual(r["status"], "OFFLINE_FORMULA_PASS", r["violations"])
                self.assertEqual(r["violations"], [])
                self.assertLessEqual(r["max_tier_box_cells"], vw163.MAX_BOX_CELLS)
                self.assertEqual(r["evidence_boundary"], "offline_math_only_not_gpu_or_playtest")

    def test_negative_byte13_quantization_drift_caught(self) -> None:
        r = vw163.eval_m1_narrow_streetfront(
            vw163.M1Params(case_id="NEG-byte13", vec1_byte=13, h_ground_m=3.9, h_upper_m=3.0)
        )
        self.assertEqual(r["status"], "OFFLINE_FORMULA_FAIL")
        self.assertTrue(any("quant_error" in v for v in r["violations"]), r["violations"])

    def test_negative_crushed_floor_clear_height_caught(self) -> None:
        r = vw163.eval_m1_narrow_streetfront(
            vw163.M1Params(
                case_id="NEG-crushed",
                h_ground_m=2.4,
                h_slab_m=0.4,
                h_door_clear_m=2.0,
                h_lintel_min_m=0.4,
            )
        )
        self.assertEqual(r["status"], "OFFLINE_FORMULA_FAIL")
        self.assertTrue(any("ground_clear_m" in v for v in r["violations"]), r["violations"])

    def test_negative_illegal_overhang_caught(self) -> None:
        r = vw163.eval_m2_podium_setback(
            vw163.M2Params(case_id="NEG-overhang", setback_mid_x_m=-1.2)
        )
        self.assertEqual(r["status"], "OFFLINE_FORMULA_FAIL")
        self.assertTrue(any("overhang" in v for v in r["violations"]), r["violations"])

    def test_negative_slenderness_and_box_cells_caught(self) -> None:
        r = vw163.eval_m3_highrise_tower(
            vw163.M3Params(
                case_id="NEG-slender",
                tower_floors=60,
                tower_w_m=18.0,
                tower_d_m=18.0,
            )
        )
        self.assertEqual(r["status"], "OFFLINE_FORMULA_FAIL")
        self.assertTrue(any("slenderness" in v for v in r["violations"]), r["violations"])

    def test_negative_courtyard_void_overflow_caught(self) -> None:
        r = vw163.eval_m4_split_courtyard(
            vw163.M4Params(case_id="NEG-void", n_void_slots=9, void_width_m=1.2)
        )
        self.assertEqual(r["status"], "OFFLINE_FORMULA_FAIL")
        self.assertTrue(any("voids+piers" in v for v in r["violations"]), r["violations"])

    def test_deterministic_seed_reproducibility(self) -> None:
        a = vw163.eval_m1_narrow_streetfront(
            vw163.M1Params(case_id="SEED-A", seed=4242, random_jitter_cells=3)
        )
        b = vw163.eval_m1_narrow_streetfront(
            vw163.M1Params(case_id="SEED-B", seed=4242, random_jitter_cells=3)
        )
        self.assertEqual(a["total_height_m"], b["total_height_m"])
        self.assertEqual(a["extra"]["jitter_ground_cells"], b["extra"]["jitter_ground_cells"])

    def test_independent_rounding_and_invalid_inputs(self):
        r=vw163.eval_m1_narrow_streetfront(vw163.M1Params(case_id="odd",lot_w_m=4.4))
        self.assertEqual(r["status"],"OFFLINE_FORMULA_PASS")
        o=r["openings"];self.assertEqual(o["pier_left_cells"]+o["n_bays"]*o["bay_cells"]+o["pier_right_cells"],11)
        r=vw163.eval_m1_narrow_streetfront(vw163.M1Params(case_id="ceil",h_ground_m=2.8,h_door_clear_m=2.01,h_lintel_min_m=.3))
        self.assertEqual(r["status"],"OFFLINE_FORMULA_FAIL")
        a=vw163.eval_m4_split_courtyard(vw163.M4Params(case_id="side",front_depth_m=4.8,rear_depth_m=6.4))
        self.assertEqual(a["status"],"OFFLINE_FORMULA_PASS")
        self.assertEqual(a["total_height_m"],16.)
        b=vw163.eval_m4_split_courtyard(vw163.M4Params(case_id="void-rounding",lot_w_m=4.,n_void_slots=2,void_width_m=1.01,pier_min_m=.51,open_min_m=.4,bay_target_m=2.))
        self.assertTrue(any("voids+piers" in x for x in b["violations"]))
        for p,fn in [(vw163.M1Params(case_id="zero",n_floors=0),vw163.eval_m1_narrow_streetfront),
                     (vw163.M2Params(case_id="negative",h_podium_floor_m=-1.),vw163.eval_m2_podium_setback),
                     (vw163.M3Params(case_id="nan",tower_w_m=float("nan")),vw163.eval_m3_highrise_tower)]:
            with self.assertRaises(ValueError):fn(p)

    def test_many_seeds_only_m1_jitter_is_implemented(self):
        heights=set()
        for seed in range(64):
            p=vw163.M1Params(case_id="s",seed=seed,random_jitter_cells=3)
            a=vw163.eval_m1_narrow_streetfront(p);b=vw163.eval_m1_narrow_streetfront(p)
            self.assertEqual(a,b);self.assertEqual(a["runtime_status"],"WAIT_INPUT")
            self.assertTrue(0<=a["extra"]["jitter_ground_cells"]<=3);heights.add(a["total_height_m"])
        self.assertEqual(len(heights),4)
        a=vw163.eval_m2_podium_setback(vw163.M2Params(case_id="draft"))
        self.assertFalse(a["requested_dimensions_on_grid"])
        self.assertIn("UNKNOWN",a["opening_height_check"])

    def test_no_style_keys_and_valid_default_report_time_ms(self) -> None:
        t0 = time.perf_counter()
        examples = vw163.build_default_examples()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertEqual(len(examples), 9)
        pos = [x for x in examples if x["case_id"].startswith("POS-")]
        neg = [x for x in examples if x["case_id"].startswith("NEG-")]
        self.assertEqual(len(pos), 4)
        self.assertEqual(len(neg), 5)
        for x in pos:
            self.assertEqual(x["status"], "OFFLINE_FORMULA_PASS")
        for x in neg:
            self.assertEqual(x["status"], "OFFLINE_FORMULA_FAIL")
        self.assertLess(elapsed_ms, 5000.0)


if __name__ == "__main__":
    unittest.main()
