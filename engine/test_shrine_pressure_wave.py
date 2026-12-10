"""Real city vector coverage for Shrine Furnace's expanding pressure."""
import unittest

import numpy as np

import scene_destruction
from web_bridge import ArenaBridge


class ShrinePressureWaveTest(unittest.TestCase):
    def test_core_breaks_support_and_weaker_outer_pressure_releases_only_infill(self):
        bridge = ArenaBridge("shibuya_open")
        self.addCleanup(bridge.close)
        game = bridge.game
        scene_destruction._ensure_state(game)

        def building(center):
            candidates = [a for a in game._bonded_assemblies if hasattr(a, "authored_bounds")]
            return min(candidates, key=lambda a: np.linalg.norm(
                ((a.authored_bounds[0] + a.authored_bounds[1]) * .5)[[0, 2]] - center))

        affected = building((55., 1.))
        outside = building((-49., -4.))
        core_post = affected.ids["post-0-0"]
        outer_post = affected.ids["post-0-1"]
        outer_brick = affected.ids["face-0-0-3-brick"]
        claimed = game._destruction_claimed
        pos = game.rasterizer.positions
        x, _, z = pos[core_post[0]]
        origin = (float(x), game.collision.support_height(x, 0., z), float(z))
        before_stream = bridge.vector_frame(include_actors=False, force_full=True)
        self.assertTrue(before_stream)
        scene_destruction.queue_wave(game, "blast", origin, 42.0, strength=4.2,
                                     edge_strength=.55, speed=30.)
        scene_destruction.update(game, 1 / 60)
        self.assertTrue(claimed[core_post].all())
        self.assertFalse(claimed[outer_brick].any())
        self.assertFalse(claimed[outer_post].any())
        for _ in range(89):
            scene_destruction.update(game, 1 / 60)
        self.assertFalse(game.destruction_waves)
        self.assertTrue(claimed[outer_brick].any())
        self.assertFalse(claimed[outer_post].any())
        self.assertFalse(claimed[affected.ids["slab-0"]].any())
        self.assertFalse(claimed[outside.all_ids].any())
        self.assertTrue(bridge.vector_frame(include_actors=False))


if __name__ == "__main__":
    unittest.main()
