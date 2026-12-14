import unittest
import numpy as np

import domain_engine as de
import scene_destruction as sd
from web_bridge import ArenaBridge


class BuildingShatterOptTests(unittest.TestCase):
    def test_shred_and_collapse_preserve_original_building_voxel_shape(self):
        bridge = ArenaBridge("shibuya_open")
        self.addCleanup(bridge.close)
        game = bridge.game
        sukuna = bridge._duelist("ryomen_sukuna")
        sukuna.anchor = (36.0, 0.0)
        sukuna.base_y = 0.0
        game.domain_manager.expand(game, sukuna, de.BUILTIN_DOMAINS["malevolent_shrine"])
        game.domain_manager.update(game, 0.65)

        multi_blocks = [
            blk
            for ch in game.debris_chunks
            for blk in ch.blocks
            if len(blk.indices) >= 2 and not blk.settled
        ]
        self.assertGreater(len(multi_blocks), 0)

        # Snapshot initial relative voxel geometry of each multi-voxel building slab
        initial_shapes = {id(blk): blk.local_pts.copy() for blk in multi_blocks}
        for blk in multi_blocks:
            self.assertLessEqual(float(np.linalg.norm(blk.omega)), 1e-6)

        # Advance several physics frames: multi-voxel building slabs must translate/drop
        # without rotating into scrambled/re-formed shapes.
        for _ in range(8):
            sd.update(game, 1.0 / 60.0)

        for blk in multi_blocks:
            np.testing.assert_allclose(blk.local_pts, initial_shapes[id(blk)], atol=1e-5)

    def test_cluster_never_merges_voxels_from_different_buildings(self):
        bridge = ArenaBridge("shibuya_open")
        self.addCleanup(bridge.close)
        game = bridge.game
        structures = getattr(getattr(game, "collision", None), "vector_buildings", None)
        if structures is None or getattr(structures, "owner", None) is None:
            self.skipTest("scene has no vector_buildings ownership table")

        owners = structures.owner
        unique_owners = [int(o) for o in np.unique(owners) if int(o) >= 0]
        if len(unique_owners) < 2:
            self.skipTest("need at least 2 distinct buildings")

        b0 = np.flatnonzero(owners == unique_owners[0])[:6]
        b1 = np.flatnonzero(owners == unique_owners[1])[:6]
        combined = np.concatenate([b0, b1])
        center = game.rasterizer.positions[combined].mean(axis=0).astype(np.float32)
        # Huge cell_size would merge both buildings if ownership wasn't isolated
        blocks = sd._cluster_into_rigid_blocks(
            game, combined, "shred", center, strength=1.2, cell_size=500.0
        )
        self.assertGreaterEqual(len(blocks), 2)
        for blk in blocks:
            blk_owners = set(int(owners[int(i)]) for i in blk.indices)
            self.assertEqual(len(blk_owners), 1)


if __name__ == "__main__":
    unittest.main()
