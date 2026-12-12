"""The opt-in city boundary must remain the same across movement paths."""
from types import SimpleNamespace
import unittest

import boss_ai
from world_game import WORLD_LIMIT, WorldCollision


class ScenePlayableRadiusTest(unittest.TestCase):
    def test_legacy_radius_unchanged_and_new_radius_reaches_far_blocks(self):
        old = WorldCollision((), flat_ground=True)
        larger = WorldCollision((), flat_ground=True, playable_radius=146.0)
        for probe in (old.blocked, lambda x, z: old.blocked_3d(x, 1.0, z)):
            self.assertFalse(probe(WORLD_LIMIT - 1, 0))
            self.assertTrue(probe(WORLD_LIMIT + 1, 0))
        for probe in (larger.blocked, lambda x, z: larger.blocked_3d(x, 1.0, z)):
            self.assertFalse(probe(145.0, 0))
            self.assertTrue(probe(147.0, 0))
            self.assertTrue(probe(107.0, 107.0))

    def test_ai_uses_same_center_and_stays_inside_scene_boundary(self):
        actor = SimpleNamespace(anchor=(131., 0.), base_y=0.)
        game = SimpleNamespace(
            scene_blueprint=SimpleNamespace(playable_radius=146.0),
            world=SimpleNamespace(shrine=(0., -4.)),
            collision=WorldCollision((), flat_ground=True, playable_radius=146.0),
            rasterizer=None,
        )
        boss_ai._move_actor(game, actor, 1., 0.)
        self.assertEqual(actor.anchor, (132., 0.))
        for _ in range(20):
            boss_ai._move_actor(game, actor, 1., 0.)
        self.assertEqual(actor.anchor, (142., 0.))
        self.assertFalse(game.collision.blocked(*actor.anchor))


if __name__ == "__main__":
    unittest.main()
