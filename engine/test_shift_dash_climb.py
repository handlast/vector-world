"""Tests for Shift locomotion: <180ms tap dash vs >=180ms hold sprint/wall-climb."""
import math
import unittest
from unittest.mock import patch

import vertical_traversal as vt
import web_bridge


class ShiftDashClimbTests(unittest.TestCase):
    def setUp(self):
        self.bridge = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game
        self.game.time_scale = 1.0
        self.actor = self.bridge._duelist("gojo_satoru")
        self.other = self.bridge._duelist("ryomen_sukuna")
        for a in (self.actor, self.other):
            a.ai_cooldown = 900.0
            a._player_controlled = True
            a._last_player_input_at = 10000.0
        self.other.anchor = (70.0, 70.0)

    def test_focus_loss_cancels_shift_without_a_dash(self):
        start = self.actor.anchor
        cmd = {"type": "player_shift", "actor_id": self.actor.identifier}
        self.bridge.apply_command({**cmd, "phase": "down"})
        self.game.elapsed += .08
        self.assertTrue(self.bridge.apply_command({**cmd, "phase": "cancel"})["ok"])
        self.assertEqual(self.actor._shift_mode, "normal")
        self.assertIsNone(self.actor._shift_down_at)
        self.assertEqual(self.bridge.apply_command({**cmd, "phase": "up"})["triggered"], "none")
        self.assertEqual(self.actor.anchor, start)

    def test_keydown_does_not_dash_and_short_tap_dashes_on_release(self):
        self.actor.anchor = (0.0, 0.0)
        self.actor.base_y = self.game.collision.support_height(0.0, 0.0, 0.0)
        start_anchor = tuple(self.actor.anchor)

        # Pressing Shift must NOT dash immediately
        down = self.bridge.apply_command({
            "type": "player_shift", "actor_id": self.actor.identifier,
            "phase": "down", "forward": 1.0, "strafe": 0.0, "yaw": 0.0,
        })
        self.assertTrue(down["ok"])
        self.assertEqual(down["mode"], "pending")
        self.assertEqual(self.actor.anchor, start_anchor)

        # Release after 120ms (< 180ms) -> ground_dash along movement direction
        self.game.elapsed += 0.12
        up = self.bridge.apply_command({
            "type": "player_shift", "actor_id": self.actor.identifier,
            "phase": "up", "forward": 1.0, "strafe": 0.0, "yaw": 0.0,
        })
        self.assertTrue(up["ok"])
        self.assertEqual(up["triggered"], "ground_dash")
        self.assertGreater(math.dist(start_anchor, self.actor.anchor), 5.0)
        self.assertTrue(up["air_dash_available"])

    def test_air_dash_towards_crosshair_once_per_airtime_refreshes_on_landing(self):
        self.actor.anchor = (0.0, 0.0)
        self.actor.base_y = 14.0
        self.actor._jump_vy = 2.0

        # First air tap (< 180ms) aiming upward at pitch=+0.5
        self.bridge.apply_command({
            "type": "player_shift", "actor_id": self.actor.identifier, "phase": "down",
        })
        self.game.elapsed += 0.10
        up1 = self.bridge.apply_command({
            "type": "player_shift", "actor_id": self.actor.identifier, "phase": "up",
            "view": "first_person", "yaw": 0.0, "pitch": 0.5,
        })
        self.assertTrue(up1["ok"])
        self.assertEqual(up1["triggered"], "air_dash")
        self.assertGreater(self.actor.base_y, 16.0, "Air dash must follow upward crosshair pitch")
        self.assertFalse(up1["air_dash_available"])

        # Second air tap before landing -> rejected (air_dash_spent)
        pos_after_1 = (self.actor.anchor, self.actor.base_y)
        self.bridge.apply_command({
            "type": "player_shift", "actor_id": self.actor.identifier, "phase": "down",
        })
        self.game.elapsed += 0.10
        up2 = self.bridge.apply_command({
            "type": "player_shift", "actor_id": self.actor.identifier, "phase": "up",
            "view": "first_person", "yaw": 0.0, "pitch": 0.5,
        })
        self.assertFalse(up2["ok"])
        self.assertEqual(up2["reason"], "air_dash_spent")
        self.assertEqual((self.actor.anchor, self.actor.base_y), pos_after_1)

        # Land firmly on ground -> air dash refreshes
        self.actor.base_y = self.game.collision.support_height(0.0, 0.0, 0.0) + 0.05
        self.actor._jump_vy = -1.0
        for _ in range(5):
            self.bridge.advance(0.05)
        self.assertTrue(vt.shift_status(self.actor)["air_dash_available"])

    def test_hold_sprint_on_ground_exits_without_dash(self):
        self.actor.anchor = (0.0, 0.0)
        self.actor.base_y = self.game.collision.support_height(0.0, 0.0, 0.0)
        self.bridge.apply_command({
            "type": "player_shift", "actor_id": self.actor.identifier, "phase": "down",
        })
        self.game.elapsed += 0.20  # >= 180ms
        hold = self.bridge.apply_command({
            "type": "player_shift", "actor_id": self.actor.identifier,
            "phase": "hold", "forward": 1.0, "strafe": 0.0, "yaw": 0.0,
        })
        self.assertTrue(hold["ok"])
        self.assertEqual(hold["mode"], "sprint")
        self.assertEqual(hold["locomotion_mode"], "sprint")

        # Release after hold -> exits sprint, NO dash triggered
        before_up = tuple(self.actor.anchor)
        up = self.bridge.apply_command({
            "type": "player_shift", "actor_id": self.actor.identifier,
            "phase": "up", "forward": 1.0, "strafe": 0.0, "yaw": 0.0,
        })
        self.assertTrue(up["ok"])
        self.assertEqual(up["triggered"], "release_hold")
        self.assertEqual(up["locomotion_mode"], "normal")
        self.assertEqual(self.actor.anchor, before_up)

    def test_hold_climb_near_wall_does_not_dash_or_refresh_air_dash(self):
        roof, _ = next((c, ids) for c, ids in self.bridge._building_geometry if (c.x, c.z) == (-68.0, 18.0))
        # Stand right outside the +X facade of the building facing -X (yaw = +pi/2)
        sweep = vt.sweep_for(self.game, self.actor)
        self.actor.anchor = (roof.x + roof.half_width + sweep.radius + 0.45, roof.z)
        self.actor.base_y = 6.0
        self.actor._jump_vy = 0.0
        self.actor._air_dash_used = True  # air dash already spent before clinging

        self.bridge.apply_command({
            "type": "player_shift", "actor_id": self.actor.identifier, "phase": "down",
        })
        self.game.elapsed += 0.22  # >= 180ms
        y_before = self.actor.base_y
        hold = self.bridge.apply_command({
            "type": "player_shift", "actor_id": self.actor.identifier,
            "phase": "hold", "forward": 1.0, "strafe": 0.0, "yaw": math.pi / 2, "dt": 0.05,
        })
        self.assertTrue(hold["ok"])
        self.assertEqual(hold["mode"], "climb")
        self.assertGreater(self.actor.base_y, y_before, "Holding Shift into wall must climb upward")
        self.assertFalse(hold["air_dash_available"], "Wall climb must NOT refresh air dash")

        # Advance gravity tick while climbing -> must not fall or refresh air dash
        y_climbing = self.actor.base_y
        self.bridge.advance(0.05)
        self.assertGreaterEqual(self.actor.base_y, y_climbing - 1e-4)
        self.assertFalse(vt.shift_status(self.actor)["air_dash_available"])

        # Release Shift -> exits climb cleanly, no dash, air dash still spent
        pos_before_release = tuple(self.actor.anchor)
        up = self.bridge.apply_command({
            "type": "player_shift", "actor_id": self.actor.identifier,
            "phase": "up", "forward": 1.0, "strafe": 0.0, "yaw": math.pi / 2,
        })
        self.assertTrue(up["ok"])
        self.assertEqual(up["triggered"], "release_hold")
        self.assertEqual(up["previous_mode"], "climb")
        self.assertEqual(self.actor.anchor, pos_before_release)
        self.assertFalse(up["air_dash_available"])


    def test_immediate_ground_retry_blocked_but_long_hold_still_sprints(self):
        self.actor.anchor = (0., 0.)
        self.actor.base_y = self.game.collision.support_height(0., 0., 0.)
        cmd = {"type": "player_shift", "actor_id": self.actor.identifier, "forward": 1., "yaw": 0.}
        def press(phase): return self.bridge.apply_command({**cmd, "phase": phase})
        def tap():
            press("down")
            self.game.elapsed += .10
            return press("up")
        first = tap()
        self.assertEqual(first["triggered"], "ground_dash")
        self.assertEqual(first["dash_cooldown"], 2.0)
        stop = self.actor.anchor
        self.assertEqual(tap()["reason"], "dash_cooldown")
        self.assertEqual(self.actor.anchor, stop)
        press("down")
        self.game.elapsed += .20
        self.assertEqual(press("hold")["mode"], "sprint")
        self.assertEqual(press("up")["triggered"], "release_hold")
        self.game.elapsed += vt.SHIFT_DASH_COOLDOWN
        cmd["forward"] = -1.
        self.assertEqual(tap()["triggered"], "ground_dash")

    def test_ground_dash_locks_air_dash_timer_without_consuming_air_charge(self):
        self.actor.anchor = (0., 0.)
        self.actor.base_y = self.game.collision.support_height(0., 0., 0.)
        cmd = {"type": "player_shift", "actor_id": self.actor.identifier, "view": "first_person", "yaw": 0., "pitch": .5}
        def tap():
            self.bridge.apply_command({**cmd, "phase": "down"})
            self.game.elapsed += .10
            return self.bridge.apply_command({**cmd, "phase": "up"})
        self.assertEqual(tap()["triggered"], "ground_dash")
        self.actor.base_y = 14.
        self.actor._jump_vy = 2.
        denied = tap()
        self.assertEqual(denied["reason"], "dash_cooldown")
        self.assertTrue(denied["air_dash_available"])
        self.game.elapsed += vt.SHIFT_DASH_COOLDOWN
        self.assertEqual(tap()["triggered"], "air_dash")
        self.game.elapsed += vt.SHIFT_DASH_COOLDOWN
        self.assertEqual(tap()["reason"], "air_dash_spent")

    def test_flush_wall_does_not_start_cooldown_or_queue_later_dash(self):
        self.actor.anchor = (0., 0.)
        self.actor.base_y = self.game.collision.support_height(0., 0., 0.)
        cmd = {"type": "player_shift", "actor_id": self.actor.identifier, "forward": 1., "yaw": 0.}
        self.bridge.apply_command({**cmd, "phase": "down"})
        with patch.object(self.bridge, "_player_blink", return_value=True):
            miss = self.bridge.apply_command({**cmd, "phase": "up"})
            self.assertEqual(miss["reason"], "dash_blocked")
        self.assertEqual(vt.shift_dash_remaining(self.game, self.actor), 0.)
        self.assertEqual(self.bridge.apply_command({**cmd, "phase": "up"})["triggered"], "none")


if __name__ == "__main__":
    unittest.main()
