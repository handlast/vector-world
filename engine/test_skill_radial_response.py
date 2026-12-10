import unittest

import numpy as np

import boss_ai
import scene_destruction
import skill_scene_interactions as scene
import web_bridge


def _block(x: float):
    return scene_destruction.RigidBlock(
        indices=np.array([0], dtype=np.intp),
        base_positions=np.zeros((1, 3), dtype=np.float32),
        local_pts=np.zeros((1, 3), dtype=np.float32),
        centroid=np.array((x, 3.0, 0.0), dtype=np.float32),
        velocity=np.zeros(3, dtype=np.float32),
        omega=np.zeros(3, dtype=np.float32),
        radius_y=0.5,
    )


class SkillRadialResponseTest(unittest.TestCase):
    def setUp(self):
        self.bridge = web_bridge.ArenaBridge("shibuya_crossing")
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game

    def _debris(self, skill):
        blocks = [_block(2.0), _block(8.0), _block(24.0)]
        self.game.debris_chunks = [
            scene_destruction.DebrisChunk(
                np.array([0], dtype=np.intp), blocks, 2.0, "loose_impulse", (0.0, 3.0, 0.0),
            ),
        ]
        self.game._settled_debris = {}
        rule = scene.rule(skill)
        impulse = -7.5 if rule.contact == "uproot" else 9.0
        moved = scene.move_loose(
            self.game, (0.0, 3.0, 0.0), radius=rule.radius * 1.4, impulse=impulse,
        )
        return moved, blocks

    def test_blue_and_red_share_center_radius_and_opposite_directions(self):
        blue_moved, blue = self._debris("lapse_blue")
        self.assertEqual(blue_moved, 2)
        self.assertLess(float(blue[0].velocity[0]), 0.0)
        self.assertLess(float(blue[1].velocity[0]), 0.0)
        self.assertGreater(abs(float(blue[0].velocity[0])), abs(float(blue[1].velocity[0])))
        self.assertEqual(float(blue[2].velocity[0]), 0.0)

        red_moved, red = self._debris("reversal_red")
        self.assertEqual(red_moved, 2)
        self.assertGreater(float(red[0].velocity[0]), 0.0)
        self.assertGreater(float(red[1].velocity[0]), 0.0)
        self.assertGreater(abs(float(red[0].velocity[0])), abs(float(red[1].velocity[0])))
        self.assertEqual(float(red[2].velocity[0]), 0.0)

    def test_blue_pulls_and_red_repels_actor_only_at_contact_handler(self):
        gojo = self.bridge._duelist("gojo_satoru")
        sukuna = self.bridge._duelist("ryomen_sukuna")
        gojo.anchor, sukuna.anchor = (0.0, 0.0), (12.0, 0.0)
        gojo.base_y = sukuna.base_y = 0.0
        profile = boss_ai.resolve_profile(gojo)

        sukuna.knockback_vel = [0.0, 0.0]
        boss_ai._apply_damage_to_actor(self.game, gojo, sukuna, "lapse_blue", profile)
        self.assertLess(float(sukuna.knockback_vel[0]), 0.0)

        sukuna.knockback_vel = [0.0, 0.0]
        boss_ai._apply_damage_to_actor(self.game, gojo, sukuna, "reversal_red", profile)
        self.assertGreater(float(sukuna.knockback_vel[0]), 0.0)


if __name__ == "__main__":
    unittest.main()
