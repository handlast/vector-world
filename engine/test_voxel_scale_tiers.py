import unittest
import numpy as np

from voxel_scale_tiers import (
    ACTOR_MAX_SCALE,
    ENV_MAX_SCALE,
    VOXEL_SCALE_TIERS,
    encode_actor_scale_byte,
    encode_env_scale_byte,
    nearest_tier,
    quantize_to_tier,
    subdivide_voxel_to_tier,
    tier_size,
)


class VoxelScaleTiersTests(unittest.TestCase):
    def test_exact_2x_geometric_progression_from_2cm_to_256cm(self):
        self.assertEqual(len(VOXEL_SCALE_TIERS), 8)
        self.assertAlmostEqual(tier_size(0), 0.02, places=6)
        self.assertAlmostEqual(tier_size(6), 1.28, places=6)
        self.assertAlmostEqual(tier_size(7), 2.56, places=6)
        for i in range(1, len(VOXEL_SCALE_TIERS)):
            self.assertAlmostEqual(tier_size(i) / tier_size(i - 1), 2.0, places=6)

    def test_quantize_and_vec1_byte_encoding_cover_actor_pixels_and_env_blocks(self):
        self.assertEqual(nearest_tier(0.021), 0)
        self.assertEqual(nearest_tier(0.042), 1)
        self.assertEqual(nearest_tier(1.25), 6)
        self.assertAlmostEqual(quantize_to_tier(0.30), 0.32, places=6)
        # T0 (2cm) encodes cleanly in actor layer (~4/255 * 1.25 = 1.96cm) and env layer (>=1)
        a_byte = encode_actor_scale_byte(tier_size(0))
        self.assertEqual(a_byte, 4)
        self.assertAlmostEqual(a_byte / 255.0 * ACTOR_MAX_SCALE, 0.02, delta=0.002)
        e_byte = encode_env_scale_byte(tier_size(6))
        self.assertAlmostEqual(e_byte / 255.0 * ENV_MAX_SCALE, 1.28, delta=0.02)

    def test_octree_subdivision_preserves_volume_and_respects_budget(self):
        # T6 (1.28m) -> T4 (0.32m) = 4x4x4 = 64 children
        pts, child_size = subdivide_voxel_to_tier((10.0, 5.0, -2.0), tier_size(6), target_tier=4)
        self.assertEqual(pts.shape, (64, 3))
        self.assertAlmostEqual(child_size, 0.32, places=5)
        self.assertAlmostEqual(float(pts[:, 0].mean()), 10.0, places=5)
        self.assertAlmostEqual(float(pts[:, 1].mean()), 5.0, places=5)
        # Bounded budget cap when requesting extreme T6 -> T0 subdivision
        pts_cap, cap_size = subdivide_voxel_to_tier((0.0, 0.0, 0.0), tier_size(6), target_tier=0, max_children=64)
        self.assertLessEqual(len(pts_cap), 64)
        self.assertAlmostEqual(len(pts_cap) * (cap_size ** 3), tier_size(6) ** 3, places=4)

    def test_only_complete_octree_levels_fit_the_budget(self):
        for budget, count in ((1, 1), (7, 1), (8, 8), (26, 8), (63, 8),
                              (64, 64), (100, 64), (511, 64), (512, 512)):
            with self.subTest(budget=budget):
                pts, size = subdivide_voxel_to_tier((0, 0, 0), 2.56, 0, max_children=budget)
                self.assertEqual(len(pts), count)
                self.assertEqual(size, quantize_to_tier(size))
                self.assertAlmostEqual(count * size**3, 2.56**3)
                self.assertEqual(len(np.unique(pts, axis=0)), count)
                np.testing.assert_allclose(np.max(abs(pts), axis=0) + size / 2, 1.28)

    def test_authored_scale_and_invalid_inputs(self):
        for parent in (0.01, 1.0, 3.98):
            pts, size = subdivide_voxel_to_tier((0, 0, 0), parent, 3)
            self.assertAlmostEqual(len(pts) * size**3, parent**3)
        for parent, budget in ((0, 8), (float("inf"), 8), (1, 0), (1, -1)):
            with self.assertRaises(ValueError):
                subdivide_voxel_to_tier((0, 0, 0), parent, 0, max_children=budget)

    def test_tier_boundaries_and_byte_saturation(self):
        self.assertEqual(tier_size(2.9), 0.08)
        self.assertEqual(nearest_tier(0.02 * np.sqrt(2)), 1)
        self.assertEqual(nearest_tier(float("inf")), 7)
        for encode in (encode_env_scale_byte, encode_actor_scale_byte):
            self.assertEqual(encode(0), 1)
            self.assertEqual(encode(1e308), 255)


if __name__ == "__main__":
    unittest.main()
