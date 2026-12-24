"""Deterministic verification tests for VW-165 continuous surface & noise formulas."""
from __future__ import annotations

import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "VW-165-noise-reference"))

import check_vw165_formulas as vw165  # noqa: E402


class TestVW165NoiseFormulas(unittest.TestCase):
    def test_params_schema_and_classifications(self) -> None:
        data = json.loads((ROOT / "data" / "VW-165-noise-formula-params.json").read_text(encoding="utf-8"))
        self.assertEqual(data["task_id"], "VW-165")
        self.assertEqual(data["timing_unit"], "ms")
        for name, spec in data["parameters"].items():
            self.assertLessEqual(spec["min"], spec["value"], f"{name} below min")
            self.assertLessEqual(spec["value"], spec["max"], f"{name} above max")
            self.assertIn(spec["classification"], ("EXISTING_VW150", "NEW_PROPOSAL"))
            self.assertEqual(spec["gpu_cost"], "UNKNOWN")

    def test_P1_off_identity(self) -> None:
        base = (0.31, 0.42, 0.53)
        ng = (0.0, 0.0, 1.0)
        res = vw165.eval_surface_noise(
            base, (2.3, 1.1, 4.7), ng, (0.0, 0.0, 1.0), 0, 0, 12.0, 0.004, blend=0.0, rough_0=0.86, spec_0=0.04
        )
        self.assertTrue(res["skipped"])
        self.assertEqual(res["color"], base)
        self.assertEqual(res["normal"], ng)
        self.assertEqual(res["rough"], 0.86)
        self.assertEqual(res["spec"], 0.04)

    def test_P2_cross_member_continuity_and_triplanar(self) -> None:
        p_left = (3.999999, 1.2, 0.0)
        p_right = (4.000001, 1.2, 0.0)
        ng = (0.0, 0.0, 1.0)
        g_l = vw165.triplanar_fbm(p_left, ng, 5.5, 0.005)
        g_r = vw165.triplanar_fbm(p_right, ng, 5.5, 0.005)
        self.assertLess(abs(g_l - g_r), 1e-3)

        p_diag = (2.3, 1.5, 3.7)
        n_a = vw165.norm3((0.49, 0.0, 0.872))
        n_b = vw165.norm3((0.51, 0.0, 0.860))
        t_a = vw165.triplanar_fbm(p_diag, n_a, 5.5, 0.005, k_tri=4.0)
        t_b = vw165.triplanar_fbm(p_diag, n_b, 5.5, 0.005, k_tri=4.0)
        self.assertLess(abs(t_a - t_b), 0.05)

    def test_P3_nyquist_attenuation(self) -> None:
        g_far = vw165.band_limited_fbm_2d(1.7, 2.3, f0=24.0, fp=0.05)
        self.assertEqual(g_far, 0.0)

    def test_frequency_and_axis_threshold_continuity(self):
        for i in range(4):
            fp=0.5/(5.5*2.07**i)
            lo=vw165.band_limited_fbm_2d(1.7,2.3,5.5,fp-1e-9)
            hi=vw165.band_limited_fbm_2d(1.7,2.3,5.5,fp+1e-9)
            self.assertLess(abs(lo-hi),1e-6)
        def sample(x):
            return vw165.triplanar_fbm((2.3,1.5,3.7),(x,math.sqrt(1-x*x),0),5.5,0.005,k_tri=1.0)
        self.assertLess(abs(sample(0.995-1e-8)-sample(0.995+1e-8)),1e-5)
        with self.assertRaises(ValueError): vw165.band_limited_fbm_2d(1,2,5.5,float("nan"))
        with self.assertRaises(ValueError): vw165.band_limited_fbm_2d(1,2,5.5,0.01,lacunarity=0.5)

    def test_fade_identity_unclamped_base_and_tangent(self):
        base=(0.31,0.42,0.53);ng=(0.,0.,1.)
        off=vw165.eval_surface_noise(base,(2.3,1.1,4.7),ng,ng,0,0,165.,0.004,rough_0=0.0,spec_0=1.0)
        self.assertEqual((off["color"],off["normal"],off["rough"],off["spec"]),(base,ng,0.0,1.0))
        self.assertEqual(vw165.apply_bump_safe(ng,(0,0,3),1,True),ng)
        res=vw165.eval_surface_noise(base,(2.3,1.1,4.7),ng,ng,0,0,164.999,0.004,rough_0=0.0,spec_0=1.0)
        self.assertLess(abs(res["rough"]),1e-8)

    def test_P4_wear_and_upward_puddle(self) -> None:
        road = vw165.eval_surface_noise(
            (0.2, 0.2, 0.2), (1.1, 0.0, 2.2), (0.0, 1.0, 0.0), (0.0, 1.0, 0.0),
            32, 0, 10.0, 0.005, rough_0=0.84, spec_0=0.04, wetness=0.9,
        )
        wall = vw165.eval_surface_noise(
            (0.2, 0.2, 0.2), (1.1, 0.5, 2.2), (0.0, 0.0, 1.0), (0.0, 0.0, 1.0),
            0, 0, 10.0, 0.005, rough_0=0.86, spec_0=0.04, wetness=0.9,
        )
        self.assertGreater(road["damp"], 0.0)
        self.assertLess(road["rough"], 0.84)
        self.assertEqual(wall["damp"], 0.0)

    def test_N1_cut_face_and_emissive_no_bump(self) -> None:
        ng = (0.0, 0.0, 1.0)
        cut = vw165.eval_surface_noise(
            (0.5, 0.5, 0.5), (1.0, 1.0, 1.0), ng, (0.0, 0.0, 1.0), 0, 4, 10.0, 0.005, h_grad=(0.5, 0.5, 0.0)
        )
        sign = vw165.eval_surface_noise(
            (0.5, 0.5, 0.5), (1.0, 1.0, 1.0), ng, (0.0, 0.0, 1.0), 16, 0, 10.0, 0.005, h_grad=(0.5, 0.5, 0.0)
        )
        paint = vw165.eval_surface_noise(
            (0.5, 0.5, 0.5), (1.0, 1.0, 1.0), ng, (0.0, 0.0, 1.0), 34, 0, 10.0, 0.005, h_grad=(0.5, 0.5, 0.0)
        )
        self.assertEqual(cut["normal"], ng)
        self.assertEqual(sign["normal"], ng)
        self.assertEqual(paint["normal"], ng)

    def test_N2_excluded_materials_skip(self) -> None:
        for idx in (13, 14, 56, 57, 58, 60, 61, 62, 63):
            res = vw165.eval_surface_noise((0.4, 0.4, 0.4), (1.0, 1.0, 1.0), (0.0, 1.0, 0.0), (0.0, 1.0, 0.0), idx, 0, 10.0, 0.005)
            self.assertTrue(res["skipped"], f"mIdx {idx} must be skipped")
            self.assertEqual(res["sem"], "EXCLUDED")

    def test_N3_degenerate_det_safe_and_tilt_clamp(self) -> None:
        ng = (0.0, 0.0, 1.0)
        n_det0 = vw165.apply_bump_safe(ng, (10.0, 10.0, 0.0), det=0.0, allow_bump=True)
        self.assertEqual(n_det0, ng)
        n_clamped = vw165.apply_bump_safe(ng, (10.0, 0.0, 0.0), det=1.0, allow_bump=True, max_tilt_deg=35.0)
        self.assertGreaterEqual(vw165.dot3(n_clamped, ng), math.cos(math.radians(35.0)) - 1e-6)
        self.assertFalse(any(math.isnan(c) or math.isinf(c) for c in n_clamped))

    def test_N4_hard_axis_snap_seam_counterexample(self) -> None:
        p = (2.3, 1.5, 3.7)
        # Cross VW-150's |Ng.x| == 0.5 hard projection switch threshold.
        n_a = vw165.norm3((0.49, 0.0, 0.872))
        n_b = vw165.norm3((0.51, 0.0, 0.860))
        u_a, v_a = vw165.hard_axis_uv(p, n_a)
        u_b, v_b = vw165.hard_axis_uv(p, n_b)
        self.assertNotEqual((u_a, v_a), (u_b, v_b))
        h_a = vw165.band_limited_fbm_2d(u_a, v_a, 5.5, 0.005)
        h_b = vw165.band_limited_fbm_2d(u_b, v_b, 5.5, 0.005)
        t_a = vw165.triplanar_fbm(p, n_a, 5.5, 0.005, k_tri=4.0)
        t_b = vw165.triplanar_fbm(p, n_b, 5.5, 0.005, k_tri=4.0)
        self.assertGreater(abs(h_a - h_b), abs(t_a - t_b))

    def test_N5_distinct_physical_materials(self) -> None:
        data = json.loads((ROOT / "data" / "VW-165-noise-formula-params.json").read_text(encoding="utf-8"))
        concrete = data["material_profiles_reference_only"]["CONCRETE"]
        glass = data["material_profiles_reference_only"]["GLASS"]
        self.assertNotEqual(concrete["rough_0"], glass["rough_0"])
        self.assertNotEqual(concrete["spec_0"], glass["spec_0"])


if __name__ == "__main__":
    unittest.main()
