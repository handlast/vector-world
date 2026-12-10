"""Independent front/back training targets must agree with projectile contact."""

import math
import unittest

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


if __name__ == "__main__":
    unittest.main()
