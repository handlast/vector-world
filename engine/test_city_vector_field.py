import unittest

import numpy as np

import scene_destruction
import web_bridge


class CityVectorFieldTest(unittest.TestCase):
    def test_field_moves_only_solids_and_updates_collision_index(self):
        bridge = web_bridge.ArenaBridge("shibuya_crossing")
        self.addCleanup(bridge.close)
        game = bridge.game
        initial = game.rasterizer.offsets[:bridge._vector_env_count].copy()
        self.assertTrue(bridge.apply_prompt("龙卷风卷碎大楼")["ok"])
        bridge.vector_compiler.step(bridge, 1 / 60)

        changed = np.flatnonzero(np.any(
            game.rasterizer.offsets[:bridge._vector_env_count] != initial, axis=1,
        ))
        self.assertGreater(len(changed), 100)
        self.assertTrue(bridge._vector_solid[changed].all())
        self.assertTrue(game.slash_system.claimed[changed].all())
        self.assertTrue(set(changed).issubset(game.displaced_env_indexes))
        self.assertLessEqual(len(changed), 4500)
        scene_destruction.reset(game)
        self.assertFalse(game.slash_system.claimed[changed].any())
        np.testing.assert_allclose(game.rasterizer.offsets[changed], initial[changed])


if __name__ == "__main__":
    unittest.main()
