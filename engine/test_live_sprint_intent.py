"""Exercise the same held inputs as the browser on surveyed ground and roof."""
import math
import unittest

import vertical_traversal as traversal
from web_bridge import ArenaBridge


class LiveSprintIntent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge("shibuya_scramble", materials1024=True)
        cls.addClassCleanup(cls.bridge.close)
        cls.game = cls.bridge.game
        cls.actor = cls.bridge._duelist("gojo_satoru")
        other = cls.bridge._duelist("ryomen_sukuna")
        other.anchor = (45., 45.)
        other.freeze_remaining = 1000.
        other.ai_cooldown = 1000.

    def setUp(self):
        self.place()

    def place(self, roof=False):
        self.command("walk_stop")
        self.game.time_scale = 1.
        self.actor.anchor = (-12.6, -33.) if roof else (-7., -4.)
        x, z = self.actor.anchor
        self.actor.base_y = self.game.collision.support_height(x, 45.9 if roof else 0., z)
        if roof:
            self.assertAlmostEqual(self.actor.base_y, 45.9, places=3)
        self.actor._jump_vy = 0.
        self.actor._traverse_in_air = False
        self.actor.stagger_remaining = 0.
        self.command("player_control", active=True)

    def command(self, kind, **extra):
        return self.bridge.apply_command(dict(type=kind, actor_id=self.actor.identifier,
                                              view="first_person", yaw=0., pitch=0., **extra))

    def walk(self, shift):
        self.command("player_control", continuous_walk=True, shift_held=shift, forward=1.)

    def test_held_shift_accelerates_ground_displacement_after_tap_window(self):
        self.command("player_shift", phase="down")
        for tick in range(42):
            if tick % 3 == 0:
                self.walk(True)
            before = self.actor.anchor
            self.bridge.advance(1/60)
            speed = math.dist(before, self.actor.anchor) * 60
            self.assertAlmostEqual(speed, 8.5 if tick < 11 else 16.46875, places=4, msg=f"tick={tick}")
        self.assertEqual(self.command("player_shift", phase="up")["triggered"], "release_hold")

    def test_sparse_refresh_sprints_on_street_and_roof_without_stale_steps(self):
        for roof in (False, True):
            with self.subTest(roof=roof):
                distances = []
                for shift in (False, True):
                    self.place(roof)
                    start = self.actor.anchor
                    height = self.actor.base_y
                    if shift:
                        self.command("player_shift", phase="down")
                    for tick in range(60):
                        if tick % 9 == 0:  # 150 ms between live packets, 100 ms lease
                            self.walk(shift)
                        old = self.actor.anchor
                        self.bridge.advance(1/60)
                        if tick % 9 >= 6:
                            self.assertEqual(old, self.actor.anchor)
                            self.assertEqual(self.actor._shift_mode, "normal")
                        elif tick >= 18 and shift:
                            self.assertEqual(self.actor._shift_mode, "sprint")
                        self.assertAlmostEqual(height, self.actor.base_y, places=3)
                    distances.append(math.dist(start, self.actor.anchor))
                    if shift:
                        before = self.actor.anchor
                        self.assertEqual(self.command("player_shift", phase="up")["triggered"], "release_hold")
                        self.assertEqual(self.actor.anchor, before)
                self.assertGreater(distances[1], distances[0] * 1.3)
                self.assertLessEqual(distances[1], distances[0] * traversal.SPRINT_SPEED_MULT)

    def test_stall_drops_motion_and_releases_without_turning_hold_into_tap(self):
        self.command("player_shift", phase="down")
        self.walk(True)
        start = self.actor.anchor
        self.bridge.advance(.4)
        self.assertIsNone(self.bridge._walk_intent)
        self.assertEqual(self.actor._shift_mode, "normal")
        self.assertEqual(self.command("player_shift", phase="up")["triggered"], "release_hold")
        self.assertEqual(self.actor.anchor, start)

    def test_stale_key_is_cancelled_by_unmodified_input_or_losing_control(self):
        for stop in ["walk", "walk_stop", "handoff", "cancel"]:
            self.command("player_control", active=True)
            self.command("player_shift", phase="down")
            self.walk(True)
            self.bridge.advance(.25)
            if stop == "walk":
                self.walk(False)
            elif stop == "handoff":
                self.command("player_control", active=False)
            elif stop == "cancel":
                self.command("player_shift", phase="cancel")
            else:
                self.command("walk_stop")
            self.assertIsNone(self.actor._shift_down_at)
            self.assertEqual(self.command("player_shift", phase="up")["triggered"], "none")

    def test_hold_recovered_after_stun_is_not_a_second_tap(self):
        self.command("player_shift", phase="down")
        self.walk(True)
        self.actor.stagger_remaining = .1
        self.bridge.advance(1/60)
        self.actor.stagger_remaining = 0.
        self.walk(True)
        self.bridge.advance(1/60)
        start = self.actor.anchor
        self.assertEqual(self.command("player_shift", phase="up")["triggered"], "release_hold")
        self.assertEqual(self.actor.anchor, start)

    def test_climb_timeout_releases_gravity_and_requires_fresh_contact(self):
        self.actor.anchor = (-12.6, -22.)
        self.command("player_shift", phase="down")
        for tick in range(80):
            if tick % 3 == 0:
                self.walk(True)
            self.bridge.advance(1/60)
            if self.actor.base_y > 3.:
                break
        self.assertEqual(self.actor._shift_mode, "climb")
        for _ in range(7):
            self.bridge.advance(1/60)
        self.assertIsNone(self.bridge._walk_intent)
        self.assertEqual(self.actor._shift_mode, "normal")
        start = self.actor.base_y
        self.bridge.advance(1/60)
        self.assertLess(self.actor.base_y, start)
        self.walk(True)
        self.bridge.advance(1/60)
        self.assertEqual(self.actor._shift_mode, "climb")
        self.assertGreater(self.actor.base_y, start)
