"""Deterministic positive and negative unit tests for VW-166 analytic city light formulas."""

from __future__ import annotations

import importlib.util
import math
import pathlib
import unittest

TOOL_PATH = pathlib.Path(__file__).resolve().parents[1] / "tools" / "VW-166-analytic-city-light-check.py"
SPEC = importlib.util.spec_from_file_location("vw166_check", TOOL_PATH)
vw166 = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(vw166)


class TestVW166AnalyticCityLight(unittest.TestCase):
    def test_attenuation_monotonic_and_cutoff(self) -> None:
        radius = 24.0
        for fn in (
            lambda r: vw166.atten_d1_windowed_inv_sq(r, radius, 0.5),
            lambda r: vw166.atten_d2_smoothstep_quad(r, radius),
            lambda r: vw166.atten_d3_exp_hybrid(r, radius, 10.0),
        ):
            vals = [fn(float(r)) for r in range(0, 25)]
            self.assertTrue(all(math.isfinite(v) and v >= 0.0 for v in vals))
            self.assertTrue(all(vals[i] >= vals[i + 1] for i in range(len(vals) - 1)))
            self.assertEqual(fn(radius), 0.0)
            self.assertEqual(fn(radius + 5.0), 0.0)

    def test_day_night_weights_sum_to_one(self) -> None:
        for e in [-0.5, -0.18, -0.05, 0.04, 0.15, 0.30, 0.80]:
            w_day, w_dusk, w_night = vw166.transition_t2_weights(e)
            self.assertAlmostEqual(w_day + w_dusk + w_night, 1.0, places=9)
            self.assertTrue(0.0 <= w_day <= 1.0 and 0.0 <= w_dusk <= 1.0 and 0.0 <= w_night <= 1.0)

    def test_window_emissive_determinism_and_extremes(self) -> None:
        self.assertEqual(vw166.window_w1_hash(1, 2, 3, 0.0), 0)
        self.assertEqual(vw166.window_w1_hash(1, 2, 3, 1.0), 1)
        self.assertEqual(vw166.window_w3_clustered(1, 2, 3, 0.0), 0)
        self.assertEqual(vw166.window_w3_clustered(1, 2, 3, 1.0), 1)
        a = [vw166.window_w3_clustered(4, 2, c, 0.42) for c in range(20)]
        b = [vw166.window_w3_clustered(4, 2, c, 0.42) for c in range(20)]
        self.assertEqual(a, b)

    def test_grounding_ao_bounds_and_vertical_orientation(self) -> None:
        # Flat roof (ny=1) has no wall-foot AO darkening.
        self.assertEqual(vw166.grounding_g1_base_ao(0.0, 1.0), 1.0)
        self.assertEqual(vw166.grounding_g2_dual_radius(0.0, 1.0), 1.0)
        # Vertical wall base is darker than upper facade, and clamped by ao_min.
        low = vw166.grounding_g1_base_ao(0.0, 0.0)
        high = vw166.grounding_g1_base_ao(10.0, 0.0)
        self.assertLess(low, high)
        self.assertGreaterEqual(low, 0.55)
        self.assertEqual(vw166.grounding_g1_base_ao(-5.0, 0.0), low)

    def test_disable_and_far_distance_bypass_identity(self) -> None:
        base = (0.13, 0.17, 0.23)
        self.assertEqual(
            vw166.eval_pipeline(base, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 10.0, 2.0, 1, 1, 1, enabled=False),
            base,
        )
        self.assertEqual(
            vw166.eval_pipeline(base, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 10.0, 2.0, 1, 1, 1, blend=0.0),
            base,
        )
        self.assertEqual(
            vw166.eval_pipeline(base, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 195.0, 2.0, 1, 1, 1, enabled=True),
            base,
        )

    def test_chroma_preserve_luma_and_soft_shoulder(self) -> None:
        src = (0.4, 0.4, 0.4)
        shifted = vw166.chroma_preserve_luma(src, (0.9, 0.5, 0.2))
        self.assertAlmostEqual(vw166.luminance_rec709(src), vw166.luminance_rec709(shifted), places=5)
        bright = (5.0, 10.0, 20.0)
        comp = vw166.soft_shoulder(bright, 0.35)
        self.assertTrue(all(comp[i] < bright[i] and comp[i] < (1.0 / 0.35) for i in range(3)))

    def test_clustered_marginal_and_black_target(self):
        for alpha in (0.,0.35,1.):
            # Expect approximately the requested fraction over independent building/room keys.
            seq=[vw166.window_w3_clustered(b,2,c,0.10,alpha=alpha) for b in range(200) for c in range(50)]
            self.assertLess(abs(sum(seq)/len(seq)-0.10),0.025)
        base=(0.1,0.2,0.3)
        self.assertEqual(vw166.chroma_preserve_luma(base,(0,0,0)),base)

    def test_pipeline_authority_gates(self):
        base=(0.2,0.2,0.2)
        args=(base,(0,0,0),(1,0,0),10,2,1,1,1)
        for kwargs in ({"surf_state":4},{"surface_sem":"WATER"},{"surface_sem":"FOLIAGE"},{"surface_sem":"TURF"}):
            self.assertEqual(vw166.eval_pipeline(*args,**kwargs),base)
        self.assertEqual(vw166.eval_pipeline(*args,p_occ=0),vw166.eval_pipeline(*args,p_occ=1))
        self.assertNotEqual(vw166.eval_pipeline(*args,p_occ=0,window_role=True),vw166.eval_pipeline(*args,p_occ=1,window_role=True))
        self.assertEqual(vw166.eval_pipeline(base,(0,0,0),(1,0,0),165,2,1,1,1),base)

    def test_negative_invalid_inputs_rejected(self) -> None:
        for fn in (lambda:vw166.atten_d1_windowed_inv_sq(float("nan"),5,0.5),lambda:vw166.atten_d2_smoothstep_quad(1,float("inf")),lambda:vw166.transition_t1_night_weight(0,1,-1),lambda:vw166.grounding_g2_dual_radius(1,0,s1=-1),lambda:vw166.soft_shoulder((float("nan"),0,0))):
            with self.assertRaises(ValueError):fn()
        with self.assertRaises(ValueError):
            vw166.atten_d1_windowed_inv_sq(1.0, 0.0, 0.5)
        with self.assertRaises(ValueError):
            vw166.atten_d2_smoothstep_quad(-1.0, 10.0)
        with self.assertRaises(ValueError):
            vw166.window_w1_hash(0, 0, 0, 1.5)
        with self.assertRaises(ValueError):
            vw166.soft_shoulder((1.0, 1.0, 1.0), -0.1)
        with self.assertRaises(ValueError):
            vw166.transition_t2_weights(0.0, a=0.2, b=0.1, c=0.3)
        with self.assertRaises(ValueError):
            vw166.grounding_g1_base_ao(0.0, 0.0, h_ao=0.0)


if __name__ == "__main__":
    unittest.main()
