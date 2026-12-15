"""The shipped macro city, not a synthetic wall or animation pose."""
import math
import unittest
from unittest.mock import patch

import boss_ai
import vertical_traversal as traversal
from web_bridge import ArenaBridge


class LiveWalkAndRoof(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge("tokyo_10km", materials1024=True)
        cls.addClassCleanup(cls.bridge.close)
        cls.game = cls.bridge.game
        cls.actor = cls.bridge._duelist("gojo_satoru")
        other = cls.bridge._duelist("ryomen_sukuna")
        other.anchor = (200., -200.)
        other.ai_cooldown = 1000.

    def setUp(self):
        self.command("walk_stop")
        self.actor.anchor = (21., -14.)  # clear sidewalk west of the 106 m tower
        self.actor.base_y = self.game.collision.support_height(21., 0., -14.)
        self.actor._jump_vy = 0.
        self.actor.knockback_vel = [0., 0.]
        self.actor.stagger_remaining = 0.

    def command(self, kind, **extra):
        return self.bridge.apply_command(dict(type=kind, actor_id=self.actor.identifier,
                                              view="first_person", yaw=-math.pi/2, pitch=0., **extra))

    def test_held_walk_preserves_distance_without_packet_steps(self):
        for live in (False, True):
            self.actor.anchor = (-7., -4.)
            self.actor.base_y = self.game.collision.support_height(-7., 0., -4.)
            distances = []
            for tick in range(54):
                start = self.actor.anchor
                if tick * 100 % 270 < 100:  # 20 packets over 0.9 seconds
                    self.command("player_control", continuous_walk=live, forward=1.)
                self.bridge.advance(1/60)
                distances.append(math.dist(self.actor.anchor, start))
            self.assertAlmostEqual(sum(distances), 8.5 * .9, places=4)
            self.assertEqual(distances.count(0.), 0 if live else 34)
            self.assertAlmostEqual(max(distances), 8.5/60 if live else 8.5*.045)
        self.command("walk_stop")
        start = self.actor.anchor
        self.bridge.advance(1/60)
        self.assertEqual(start, self.actor.anchor)

    def test_climb_from_sidewalk_to_supported_roof_then_release(self):
        self.command("player_shift", phase="down")
        self.actor._air_dash_used = True
        start = self.actor.base_y
        peak = start
        for tick in range(560):
            if tick * 100 % 270 < 100:
                self.command("player_control", continuous_walk=True, shift_held=True, forward=1.)
            prev = self.actor.base_y
            self.bridge.advance(1/60)
            peak = max(peak, self.actor.base_y)
            self.assertLessEqual(self.actor.base_y - prev, traversal.CLIMB_SPEED/60+.001)
            if self.actor.anchor[0] > 28.:
                break
        self.assertGreater(peak-start, 106.)
        self.assertGreater(self.actor.anchor[0], 28.)
        self.assertTrue(traversal.is_grounded(self.game,self.actor))
        roof = self.game.collision.rooftop_height(*self.actor.anchor, self.actor.base_y)
        self.assertAlmostEqual(roof, self.actor.base_y, places=3)
        landed = self.actor.anchor
        self.assertEqual(self.command("player_shift", phase="up")["triggered"], "release_hold")
        self.bridge.advance(.04)
        self.assertEqual(self.actor.anchor, landed)
        self.assertAlmostEqual(roof, self.actor.base_y, places=3)

    def test_lost_input_stun_and_relinquished_actor(self):
        for loss in ("timeout", "lag", "stagger", "release", "void"):
            self.command("player_control", continuous_walk=True, forward=1.)
            if loss == "release":
                self.command("player_control", active=False)
            elif loss == "stagger":
                self.actor.stagger_remaining = .1
            elif loss == "void":
                self.actor._void_lock_sources = {"test"}
            elif loss == "timeout":
                for _ in range(7):
                    self.bridge._advance_walk(1/60, 1/60)
            start = self.actor.anchor
            self.bridge._advance_walk(.08, .4 if loss == "lag" else .08)
            self.assertEqual(start, self.actor.anchor)
            self.assertIsNone(self.bridge._walk_intent)
            self.actor.stagger_remaining = 0.
            self.actor._void_lock_sources = set()

    def test_knockback_cannot_cross_intact_facade_or_fake_a_breach(self):
        # Controls: collide with the same west wall via manual dash and AI knockback.
        result = self.command("player_dash", forward=1.)
        self.assertTrue(result["blocked"])
        stop = self.actor.anchor
        self.assertAlmostEqual(stop[0], 26.8, places=2)
        for destroyed_elsewhere in (0, 1):
            self.actor.anchor = (21., -14.)
            self.actor.knockback_vel = [180., 0.]
            with patch("boss_ai.scene_destruction.destroy", return_value=destroyed_elsewhere):
                boss_ai._step_knockback_and_wall_slam(self.game, self.actor, .06)
            self.assertAlmostEqual(self.actor.anchor[0], stop[0], places=4)
            self.assertEqual(self.actor.knockback_vel, [0., 0.])
        self.actor.anchor = (21., -14.)
        with patch("boss_ai.scene_destruction.destroy", return_value=1):
            boss_ai.resolve_actor_motion(self.game, self.actor, 38., -14., allow_wall_pass=True)
        self.assertAlmostEqual(self.actor.anchor[0], stop[0], places=4)
