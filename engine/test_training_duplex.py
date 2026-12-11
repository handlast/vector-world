"""Independent front/back training targets must agree with projectile contact."""

from contextlib import closing
import math
import unittest
from unittest.mock import patch

import numpy as np

import scene_destruction
import web_bridge


class TrainingDuplexTest(unittest.TestCase):
    def setUp(self):
        self.bridge = web_bridge.ArenaBridge("skill_test_range")
        self.addCleanup(self.bridge.close)
        self.actor = self.bridge._duelist("gojo_satoru")
        self.yaw = -math.pi / 2

    def test_hole_through_front_target_lets_projectile_hit_back_target(self):
        before = self.bridge._test_range_lock(self.actor, self.yaw, 0.0)
        self.assertEqual(before["id"], "building-3")

        self.bridge.apply_command({"type": "set_replay_dummy", "active": True})
        hole = self.bridge.apply_command({
            "type": "destroy_replay_facade",
            "points": ((20.25, 2.6, 80.0), (20.25, 2.6, 85.0), (20.25, 2.6, 90.0)),
            "radius": 10.0,
        })
        self.assertTrue(hole["ok"])
        self.assertGreater(hole["destroyed"], 0)

        after = self.bridge._test_range_lock(self.actor, self.yaw, 0.0)
        self.assertEqual(after["id"], "building-4")
        self.assertGreater(after["impact"][0], 40.0)

        response = self.bridge.apply_command({
            "type": "player_control",
            "actor_id": self.actor.identifier,
            "skill_key": "3",
            "yaw": self.yaw,
            "pitch": 0.0,
            "active": True,
        })
        self.assertTrue(response["skill_result"]["ok"])
        self.assertEqual(response["skill_result"]["lock"]["id"], "building-4")

        for _ in range(180):
            self.bridge.advance(1.0 / 60.0)
            if self.bridge.game.combat_feel.projectile_events:
                break
        events = list(self.bridge.game.combat_feel.projectile_events)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["kind"], "structure")
        self.assertGreater(events[0]["contact"][0], 40.0)
        self.assertEqual(events[0]["destroyed_units"], 1)

    def test_purple_opens_intact_wall_without_collapsing_grounded_sides(self):
        before = self.bridge._test_range_lock(self.actor, self.yaw, 0.0)
        self.assertEqual(before["id"], "building-3")
        self.bridge.apply_command({"type": "set_replay_dummy", "active": True})
        cast = self.bridge.apply_command({
            "type": "player_control",
            "actor_id": self.actor.identifier,
            "skill_key": "3",
            "yaw": self.yaw,
            "pitch": 0.0,
            "active": True,
        })["skill_result"]
        self.assertTrue(cast["ok"])
        for _ in range(100):
            self.bridge.advance(1.0 / 60.0)

        # No pre-erasure or replay damage: only the normal cast opened the lane.
        self.assertEqual(self.bridge._test_range_lock(self.actor, self.yaw, 0.0)["id"], "building-4")
        for offset in (-0.35, 0.35):
            hit = self.bridge._test_range_lock(self.actor, self.yaw + offset, 0.0)
            self.assertEqual(hit["id"], "building-3")

        integrity = {item["id"]: item["integrity"] for item in self.bridge._serialize_buildings()}
        self.assertGreater(integrity["building-3"], 0.5)
        self.assertLess(integrity["building-3"], 1.0)
        self.assertGreater(integrity["building-4"], 0.8)
        self.assertLess(integrity["building-4"], 1.0)
        self.assertEqual(integrity["building-2"], 1.0)

    def test_standard_target_does_not_anchor_to_lowest_surviving_layer(self):
        game = self.bridge.game
        hit = self.bridge._test_range_lock(self.actor, self.yaw, 0.0)
        index = next(i for i, body in enumerate(self.bridge._buildings) if body["id"] == hit["id"])
        _, body = self.bridge._building_geometry[index]
        y = game.rasterizer.positions[body, 1]
        bottom = body[np.isclose(y, y.min())]
        scene_destruction._ensure_state(game)
        game._destruction_claimed[bottom] = True
        game.rasterizer.active[bottom] = False
        detached = scene_destruction._trigger_structural_collapse(
            game, np.asarray(hit["impact"], dtype=np.float32), 3.6, building=body,
        )
        self.assertEqual(detached, len(body) - len(bottom))


    def test_authored_targets_contact_at_two_cm_but_not_three(self):
        for gap in (0.0, 0.02, 0.03):
            # Fresh simulation per gap: detaching one body mutates its state.
            with closing(web_bridge.ArenaBridge("skill_test_range")) as bridge:
                current = bridge.game
                for _, body in bridge._building_geometry:
                    with self.subTest(gap=gap, count=len(body)):
                        center = current.rasterizer.positions[body].mean(axis=0)
                        with patch.object(scene_destruction, "_ground_height_fn",
                                          return_value=lambda _x, _z: -gap):
                            detached = scene_destruction._trigger_structural_collapse(
                                current, center, 3.6, building=body,
                            )
                        if gap <= 0.02:
                            self.assertEqual(detached, 0)
                        else:
                            self.assertGreater(detached, 0)


if __name__ == "__main__":
    unittest.main()
