"""Physics roles and metre-authored extents for natural scene presets."""
import unittest

from vector_natural_presets import (
    ADULT_REFERENCE_M, NaturalPreset, Sample, make_natural, rocky_foothill,
    stream_reach, street_tree,
)


class NaturalPresetTest(unittest.TestCase):
    def test_tree_has_taper_and_branch_wood_but_does_not_collide_with_foliage(self):
        tree = street_tree()
        trunk = {s.cell for s in tree.samples if s.material == "timber"}
        self.assertGreater(len([c for c in trunk if c[1] == 0]), len([c for c in trunk if c[1] == 5]))
        self.assertIn((5, 9, 0), trunk)
        self.assertGreater(max(s.cell[1] + 1 for s in tree.samples) * tree.pitch_m, ADULT_REFERENCE_M * 2.5)
        self.assertTrue(all(not s.solid and not s.fracturable for s in tree.samples if s.material == "foliage"))
        self.assertIsNone(tree.support_top_m(0.15, 1.65))

    def test_stream_contains_no_imaginary_floor_at_water_height(self):
        river = stream_reach()
        self.assertAlmostEqual(river.water_depth_m(.1, .1), .9)
        self.assertAlmostEqual(river.support_top_m(.1, .1), -.9)
        self.assertGreater(river.support_top_m(2.4, .1), 0.0)
        self.assertEqual(river.water_depth_m(2.4, .1), 0)
        self.assertTrue(all(not s.solid for s in river.samples if s.material == "water"))

    def test_foothill_support_from_real_samples_and_only_opt_in_rock_fractures(self):
        stable, mixed = rocky_foothill(), rocky_foothill(loose_rock=True)
        tops = [mixed.support_top_m((i + .5) * mixed.pitch_m, .2) for i in range(44)]
        self.assertAlmostEqual(tops[25], tops[31])
        self.assertAlmostEqual(tops[6] - tops[4], mixed.pitch_m)
        self.assertGreater(tops[33] - tops[32], ADULT_REFERENCE_M)
        self.assertFalse(any(s.fracturable for s in stable.samples))
        self.assertTrue(any(s.fracturable for s in mixed.samples))
        self.assertEqual([s.cell for s in stable.samples], [s.cell for s in mixed.samples])

    def test_runtime_conversion_is_explicit_and_does_not_change_roles(self):
        tree = make_natural("street_tree")
        point, size, _, sample = next(tree.placed_samples(units_per_m=4, origin=(10, 2, 5)))
        expected = tuple(offset + (k + .5) * size for offset, k in zip((10, 2, 5), sample.cell))
        self.assertEqual(point, expected)
        self.assertAlmostEqual(size, 1.2)
        with self.assertRaises(ValueError):
            next(tree.placed_samples(units_per_m=0))
        with self.assertRaises(ValueError):
            make_natural("unsupported")
        with self.assertRaises(ValueError):
            NaturalPreset(.3, (Sample((0, 0, 0), "bed"), Sample((0, 0, 0), "water")))


if __name__ == "__main__":
    unittest.main()
