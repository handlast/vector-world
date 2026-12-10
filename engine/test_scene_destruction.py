import tempfile
import unittest
from pathlib import Path

import numpy as np

import scene_destruction
import skill_runtime
import world_game


class SceneDestructionTest(unittest.TestCase):
    def _game(self):
        directory = tempfile.TemporaryDirectory(prefix="scene-destruction-")
        game = world_game.WorldGame(
            96,
            32,
            backend="raster",
            runtime_dir=Path(directory.name),
        )
        self.addCleanup(directory.cleanup)
        self.addCleanup(game.close)
        return game

    @staticmethod
    def _center(game, part):
        index = next(
            index
            for index, glyph in enumerate(game.world.entity.glyphs)
            if glyph.part == part
        )
        return tuple(
            float(value)
            for value in (
                game.rasterizer.positions[index]
                + game.rasterizer.offsets[index]
            )
        )

    def test_black_hole_uproots_bounded_environment_and_update_moves_it(self):
        game = self._game()
        center = self._center(game, "building-wall")
        before = game.rasterizer.offsets.copy()

        game.cast_black_hole(center)
        self.assertTrue(game.debris_chunks)
        self.assertTrue(game.displaced_env_indexes)
        displaced = np.asarray(
            sorted(game.displaced_env_indexes),
            dtype=np.intp,
        )

        scene_destruction.update(game, 0.05)
        moved = np.any(
            game.rasterizer.offsets[displaced] != before[displaced],
            axis=1,
        )
        self.assertTrue(np.any(moved))

    def test_erase_is_bounded_and_game_reset_restores_environment(self):
        game = self._game()
        center = self._center(game, "building-wall")
        count = game.destruct_environment(
            "erase",
            center,
            5.0,
        )

        self.assertGreater(count, 0)
        self.assertTrue(game.erased_env_indexes)
        erased = np.asarray(sorted(game.erased_env_indexes), dtype=np.intp)
        self.assertFalse(np.any(game.rasterizer.active[erased]))

        game.reset()
        self.assertFalse(game.erased_env_indexes)
        self.assertFalse(np.any(game.slash_system.claimed[erased]))
        self.assertTrue(np.all(game.rasterizer.active[erased]))
        self.assertTrue(np.all(game.rasterizer.offsets[erased] == 0.0))

    def test_runtime_restore_reactivates_erased_environment(self):
        game = self._game()
        center = self._center(game, "building-wall")

        self.assertGreater(
            game.destruct_environment("erase", center, 5.0),
            0,
        )
        erased = np.asarray(
            sorted(game.erased_env_indexes),
            dtype=np.intp,
        )
        self.assertGreater(
            skill_runtime.restore_environment(
                game,
                "rewind",
                center,
                5.0,
                duration=0.1,
            ),
            0,
        )
        self.assertTrue(game.rasterizer.active[erased].all())
        skill_runtime.update_fields_and_domains(game, 0.2)
        self.assertFalse(game.restore_waves)
        self.assertFalse(game.rasterizer.offsets[erased].any())


    def test_structural_collapse_rubble_collision_and_crater_physics(self):
        game = self._game()
        # Find the lowest wall voxel of a building to blast its base support
        wall_idxs = [
            i for i, g in enumerate(game.world.entity.glyphs)
            if g.part == "building-wall"
        ]
        self.assertTrue(wall_idxs)
        base_idx = min(wall_idxs, key=lambda i: float(game.rasterizer.positions[i, 1]))
        base_pt = tuple(float(v) for v in game.rasterizer.positions[base_idx])
        nat_ground = game.collision.ground_height(base_pt[0], base_pt[2])

        # Blast the base of the building
        hits = scene_destruction.destroy(game, "blast", base_pt, 5.5, strength=1.2)
        self.assertGreater(hits, 0)
        # Original building collider should be breached (no invisible wall)
        self.assertTrue(game.collision.breached_colliders)
        # Terrain crater should dip ground height at epicenter
        self.assertTrue(game.collision.terrain_craters)
        crater_ground = game.collision.ground_height(base_pt[0], base_pt[2])
        self.assertLess(crater_ground, nat_ground)

        # Simulate physics until rigid blocks tumble, bounce, and settle into walkable rubble
        for _ in range(90):
            scene_destruction.update(game, 0.05)

        self.assertTrue(game.collision.rubble_surfaces)
        min_x, max_x, min_z, max_z, top_y = game.collision.rubble_surfaces[0]
        rx, rz = (min_x + max_x) * 0.5, (min_z + max_z) * 0.5
        rubble_h = game.collision.ground_height(rx, rz)
        self.assertGreaterEqual(rubble_h, top_y - 1e-4)

        # Reset must restore terrain craters, breached colliders, and rubble surfaces
        game.reset()
        self.assertFalse(game.collision.rubble_surfaces)
        self.assertFalse(game.collision.terrain_craters)
        self.assertFalse(game.collision.breached_colliders)

    def test_wave_sliced_shockwave_expands_across_frames(self):
        game = self._game()
        center = self._center(game, "building-wall")
        scene_destruction.queue_wave(game, "shred", center, 14.0, strength=1.1, speed=20.0)
        self.assertEqual(len(game.destruction_waves), 1)
        for _ in range(20):
            scene_destruction.update(game, 0.05)
        self.assertFalse(game.destruction_waves)
        self.assertTrue(game.displaced_env_indexes)


    def test_universal_gravity_devour_and_slash_pulverization_of_debris(self):
        game = self._game()
        center = self._center(game, "building-wall")
        # 1) Blast building into rigid debris blocks
        scene_destruction.destroy(game, "blast", center, 6.0, strength=1.2)
        self.assertTrue(game.debris_chunks)
        # 2) Repeated shred (e.g. Sukuna Dismantle/Shrine) pulverizes debris blocks into dust (erased_env_indexes)
        scene_destruction.destroy(game, "shred", center, 7.5, strength=1.2)
        scene_destruction.destroy(game, "shred", center, 7.5, strength=1.2)
        self.assertTrue(game.erased_env_indexes, "Repeated shredding must pulverize debris to save compute")
        # 3) Reset restores all pulverized voxels cleanly
        game.reset()
        self.assertFalse(game.erased_env_indexes)


    def test_standardized_vector_block_clustering_scales_by_elevation_and_material(self):
        game = self._game()
        # Low-elevation props stay at 2.2m
        low_pos = np.array([[0.0, 0.8, 0.0], [1.0, 1.2, 0.0]], dtype=np.float32)
        self.assertAlmostEqual(
            scene_destruction.resolve_vector_block_cell_size(game, np.array([0, 1], dtype=np.intp), low_pos),
            scene_destruction.RIGID_BLOCK_CELL_SIZE,
            places=2,
        )
        # Elevated building walls resolve into the 5.5-6.5m standardized concrete slab band
        wall_idxs = np.asarray(
            [i for i, g in enumerate(game.world.entity.glyphs) if g.part == "building-wall"][:16],
            dtype=np.intp,
        )
        self.assertTrue(len(wall_idxs))
        elevated_pos = np.full((len(wall_idxs), 3), 12.0, dtype=np.float32)
        cell_sz = scene_destruction.resolve_vector_block_cell_size(game, wall_idxs, elevated_pos)
        self.assertGreaterEqual(cell_sz, 5.5)
        self.assertLessEqual(cell_sz, 6.5)
        self.assertAlmostEqual(scene_destruction.BUILDING_SUPPORT_CELL_SIZE, 3.68, places=2)


if __name__ == "__main__":
    unittest.main()
