#!/usr/bin/env python3
"""Deterministic positive and negative unit tests for VW-167."""

from __future__ import annotations

import importlib.util
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL_PATH = ROOT / "tools" / "VW-167-streetscape-layout-draft.py"
FIXTURES_PATH = ROOT / "data" / "VW-167-streetscape-layout-fixtures.json"

spec = importlib.util.spec_from_file_location("vw167_tool", TOOL_PATH)
assert spec and spec.loader
vw167 = importlib.util.module_from_spec(spec)
sys.modules["vw167_tool"] = vw167
spec.loader.exec_module(vw167)


class TestVW167StreetscapeLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
        cls.rules = cls.data["default_rules"]
        cls.dist_mat = cls.data["distance_matrix_m"]
        cls.seg_by_id = {s["id"]: s for s in cls.data["segments"]}

    def test_determinism_and_seed_sensitivity(self) -> None:
        seg = self.seg_by_id["seg_boulevard_wide"]
        p1, r1 = vw167.place_streetscape(seg, self.rules, self.dist_mat, seed=123)
        p2, r2 = vw167.place_streetscape(seg, self.rules, self.dist_mat, seed=123)
        p3, _ = vw167.place_streetscape(seg, self.rules, self.dist_mat, seed=456)
        self.assertEqual(p1, p2)
        self.assertEqual(r1, r2)
        self.assertNotEqual([(p.s_m, p.t_m) for p in p1], [(p.s_m, p.t_m) for p in p3])

    def test_category_seed_isolation(self) -> None:
        seg = self.seg_by_id["seg_boulevard_wide"]
        lamp_only = [r for r in self.rules if r["category"] == "streetlamp"]
        lamp_and_planter = [r for r in self.rules if r["category"] in {"streetlamp", "planter"}]
        a, _ = vw167.place_streetscape(seg, lamp_only, self.dist_mat, seed=77)
        b, _ = vw167.place_streetscape(seg, lamp_and_planter, self.dist_mat, seed=77)
        lamps_b = [p for p in b if p.category == "streetlamp"]
        self.assertEqual(a, lamps_b)

    def test_hard_spacing_doorway_clear_width_and_non_collision(self) -> None:
        for seg_id in ("seg_commercial_narrow", "seg_boulevard_wide"):
            seg = self.seg_by_id[seg_id]
            placements, _ = vw167.place_streetscape(seg, self.rules, self.dist_mat, seed=42)
            self.assertGreater(len(placements), 0, f"expected placements on {seg_id}")
            clear_t0 = seg["sidewalk_width_m"] - seg["sidewalk_clear_width_m"]
            ground_fn = vw167.make_ground_fn(seg["ground_profile"])

            for p in placements:
                self.assertFalse(p.collision_affecting)
                self.assertTrue(p.decorative_only)
                self.assertEqual(p.owner_policy, "read_only_no_engine_mutation")
                self.assertGreaterEqual(p.s_m - p.footprint_radius_m, seg["corner_setback_m"] - 1e-6)
                self.assertLessEqual(p.s_m + p.footprint_radius_m, seg["length_m"] - seg["corner_setback_m"] + 1e-6)
                self.assertLessEqual(p.t_m + p.footprint_radius_m, clear_t0 + 1e-6)
                self.assertFalse(
                    vw167.inside_doorway(p.s_m, p.t_m, p.footprint_radius_m, seg["sidewalk_width_m"], seg["doorways"])
                )
                g = ground_fn(p.s_m, p.t_m)
                self.assertIsNotNone(g)
                self.assertEqual(p.y_m, g.height_m)

            for i in range(len(placements)):
                for j in range(i + 1, len(placements)):
                    a, b = placements[i], placements[j]
                    req = vw167.pair_min_distance(
                        a.category, a.footprint_radius_m, 0.0,
                        b.category, b.footprint_radius_m, self.dist_mat
                    )
                    dist = math.hypot(a.s_m - b.s_m, a.t_m - b.t_m)
                    self.assertGreaterEqual(dist, req - 1e-3, f"spacing violated: {a.id} vs {b.id}")

    def test_oversize_and_independent_hard_boundaries(self):
        seg=self.seg_by_id["seg_commercial_narrow"]
        rule=dict(self.rules[0],footprint_radius_m=0.60,density_per_m=1.0)
        for algorithm in ("jittered_grid","poisson_disk_strip","low_discrepancy_strip"):
            p,_=vw167.place_streetscape(seg,[dict(rule,algorithm=algorithm)],{},seed=7)
            self.assertEqual(p,[])
        # Do not validate through implementation's own pair/doorway helper.
        mins={r["category"]:r["min_spacing_m"] for r in self.rules}
        for seg in self.seg_by_id.values():
            for seed in range(40):
                ps,_=vw167.place_streetscape(seg,self.rules,self.dist_mat,seed=seed)
                self.assertEqual(len(set(p.id for p in ps)),len(ps))
                for p in ps:
                    r=p.footprint_radius_m
                    self.assertGreaterEqual(p.t_m-r,seg["curb_offset_m"])
                    self.assertLessEqual(p.t_m+r,seg["curb_offset_m"]+seg["curb_zone_width_m"])
                    self.assertGreaterEqual(p.s_m-r,seg["corner_setback_m"])
                    self.assertLessEqual(p.s_m+r,seg["length_m"]-seg["corner_setback_m"])
                    for door in seg["doorways"]:
                        self.assertFalse(abs(p.s_m-door["s_center_m"])<door["half_width_m"]+r and p.t_m+r>seg["sidewalk_width_m"]-door["front_depth_m"])
                for i,p in enumerate(ps):
                    for q in ps[:i]:
                        a,b=p.category,q.category
                        base=self.dist_mat.get(f"{a}:{b}",self.dist_mat.get(f"{b}:{a}",max(mins[a],mins[b])))
                        if a==b:base=max(base,mins[a],mins[b])
                        self.assertGreaterEqual(math.hypot(p.s_m-q.s_m,p.t_m-q.t_m),p.footprint_radius_m+q.footprint_radius_m+base)

    def test_symmetric_spacing_and_order(self):
        self.assertEqual(vw167.pair_min_distance("a",1,1,"b",2,{},min_b=7),10)
        self.assertEqual(vw167.pair_min_distance("b",2,7,"a",1,{},min_b=1),10)
        self.assertEqual(vw167.pair_min_distance("a",1,3,"a",1,{"a:a":1},min_b=3),5)
        seg=self.seg_by_id["seg_boulevard_wide"]
        rules=[dict(r,priority=0) for r in self.rules]
        self.assertEqual(vw167.place_streetscape(seg,rules,{},seed=98),vw167.place_streetscape(seg,rules[::-1],{},seed=98))
        with self.assertRaises(vw167.LayoutValidationError):vw167.place_streetscape(seg,rules,{"bench:street_tree":1,"street_tree:bench":2})
        with self.assertRaises(vw167.LayoutValidationError):vw167.place_streetscape(seg,rules+[rules[0]],{})

    def test_ground_sample_slope_and_transform(self):
        seg=dict(self.seg_by_id["seg_boulevard_wide"],origin_x_m=100,origin_z_m=200,yaw_rad=math.pi/2)
        r=dict(self.rules[0])
        ps,_=vw167.place_streetscape(seg,[r],{},seed=42)
        self.assertGreater(len(ps),0)
        for p in ps:
            self.assertAlmostEqual(p.x_m,100+p.t_m,places=10)
            self.assertAlmostEqual(p.z_m,200-p.s_m,places=10)
        # Force an off-center unsupported rim sample via deterministic candidate.
        cand=ps[0]
        def ground(s,t):
            return vw167.GroundSample(0.1,0.0,"sidewalk_curb") if math.hypot(s-cand.s_m,t-cand.t_m)<0.01 else None
        bad,rej=vw167.place_streetscape(seg,[r],{},seed=42,ground_fn=ground)
        self.assertEqual(bad,[])
        self.assertGreater(rej.get("invalid_ground_surface",0),0)
        for slope,h in ((float("nan"),0),(-0.1,0),(0,float("inf"))):
            bad,_=vw167.place_streetscape(seg,[r],{},seed=42,ground_fn=lambda s,t:vw167.GroundSample(h,slope,"sidewalk_curb"))
            self.assertEqual(bad,[])

    def test_invalid_domains_and_prng_keys(self):
        seg=self.seg_by_id["seg_boulevard_wide"]
        for seed in (-1,2**64,True):
            with self.assertRaises(vw167.LayoutValidationError):vw167.place_streetscape(seg,self.rules,{},seed=seed)
        for field in ("length_m","curb_offset_m","corner_setback_m"):
            with self.assertRaises(vw167.LayoutValidationError):vw167.place_streetscape(dict(seg,**{field:float("nan")}),self.rules,{})
        for field in ("min_spacing_m","footprint_radius_m","max_slope_tan"):
            with self.assertRaises(vw167.LayoutValidationError):vw167.place_streetscape(seg,[dict(self.rules[0],**{field:float("nan")})],{})
        self.assertNotEqual(vw167.KeyedPRNG(1,"a|b","c").next_u64(),vw167.KeyedPRNG(1,"a","b|c").next_u64())

    def test_negative_steep_slope_rejects_all(self) -> None:
        seg = self.seg_by_id["seg_steep_ramp_negative"]
        placements, rejections = vw167.place_streetscape(seg, self.rules, self.dist_mat, seed=42)
        self.assertEqual(len(placements), 0)
        self.assertGreater(rejections.get("slope_exceeded", 0), 0)

    def test_negative_clear_width_overflow(self) -> None:
        seg = dict(self.seg_by_id["seg_commercial_narrow"])
        seg.update({"sidewalk_width_m": 2.0, "curb_offset_m": 0.3, "curb_zone_width_m": 1.0, "sidewalk_clear_width_m": 1.2})
        with self.assertRaises(vw167.LayoutValidationError) as ctx:
            vw167.place_streetscape(seg, self.rules, self.dist_mat, seed=42)
        self.assertIn("clear_width_overlap", str(ctx.exception))

    def test_negative_invalid_ground_surface(self) -> None:
        seg = dict(self.seg_by_id["seg_commercial_narrow"])
        seg["ground_profile"] = {"kind": "flat", "base_y_m": 0.0, "surface_tag": "road_asphalt"}
        placements, rejections = vw167.place_streetscape(seg, self.rules, self.dist_mat, seed=42)
        self.assertEqual(len(placements), 0)
        self.assertGreater(rejections.get("invalid_ground_surface", 0), 0)

    def test_negative_invalid_spacing_and_collision_tamper(self) -> None:
        seg = self.seg_by_id["seg_boulevard_wide"]
        bad_spacing = [dict(self.rules[0], min_spacing_m=0.0)]
        with self.assertRaises(vw167.LayoutValidationError):
            vw167.place_streetscape(seg, bad_spacing, self.dist_mat, seed=42)

        bad_collision = [dict(self.rules[0], collision_affecting=True)]
        with self.assertRaises(vw167.LayoutValidationError):
            vw167.place_streetscape(seg, bad_collision, self.dist_mat, seed=42)

    def test_zero_density_produces_empty(self) -> None:
        seg = self.seg_by_id["seg_boulevard_wide"]
        zero_rules = [dict(r, density_per_m=0.0) for r in self.rules]
        placements, _ = vw167.place_streetscape(seg, zero_rules, self.dist_mat, seed=42)
        self.assertEqual(placements, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
