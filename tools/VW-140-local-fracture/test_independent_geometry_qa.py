"""Tests of the independent gate, including both known violations and true positives."""
import unittest

from independent_geometry_qa import run


class IndependentGeometryGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run()
        cls.cases = cls.report["cases"]

    def test_original_five_generate_partitions_and_exact_duplicate_noops(self):
        for name in ("long_wall", "window_edge", "glass_curtain_wall", "floor_slab", "column_pier"):
            with self.subTest(name=name):
                case = self.cases[name]
                self.assertTrue(case["checks"]["partition"])
                self.assertTrue(case["checks"]["shape_area_matches_source"])
                self.assertTrue(case["same_hit_state_equal"])

    def test_single_oblique_graze_and_outside_miss(self):
        for name in ("oblique_single", "edge_graze", "outside_miss"):
            self.assertTrue(self.cases[name]["checks"]["partition"], name)
            self.assertTrue(self.cases[name]["checks"]["per_hit_provenance"], name)
        self.assertTrue(self.cases["outside_miss"]["same_state"])

    def test_true_disjoint_holes_are_not_misclassified(self):
        case = self.cases["two_disjoint_holes"]
        self.assertTrue(case["checks"]["partition"])
        self.assertTrue(case["checks"]["per_hit_provenance"])
        self.assertFalse(case["original_continuity_pass"])

    def test_mixed_hit_resurrection_fails_closed(self):
        case = self.cases["oblique_then_hit_empty_corner"]
        self.assertFalse(case["checks"]["partition"])
        self.assertFalse(case["checks"]["per_hit_provenance"])
        self.assertGreater(case["intact_in_breach_m2"], 4.3)
        self.assertGreater(case["newly_removed_area_reported_m2"], 0.09)
        self.assertEqual(self.report["release_gate"], "NO_GO")

    def test_duplicate_shard_fails_even_when_claimed_metrics_unchanged(self):
        case = self.cases["duplicated_polygon_forged_accounting"]
        self.assertTrue(case["original_oracle_pass"])
        self.assertFalse(case["checks"]["partition"])
        self.assertGreater(case["partition_overlap_m2"], 0.07)
        self.assertGreater(case["missing_area_m2"], 0.36)

    def test_unknown_hit_id_fail_and_original_hash_does_not_cover_it(self):
        case = self.cases["forged_hit_provenance"]
        self.assertTrue(case["original_oracle_pass"])
        self.assertTrue(case["old_hash_equal"])
        self.assertFalse(case["checks"]["per_hit_provenance"])

    def test_exact_source_volume_not_rounded_bounds(self):
        self.assertEqual(self.report["exact_source_volume_failures"], ["long_wall", "column_pier"])
        self.assertFalse(self.cases["long_wall"]["checks"]["ledger_mass_matches_exact_source_assuming_density"])
        self.assertGreater(self.cases["column_pier"]["claimed_ledger_volume_difference_m3"], 0.00017)


if __name__ == "__main__":
    unittest.main(verbosity=2)
