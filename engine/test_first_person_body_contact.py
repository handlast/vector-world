"""Live player controls and full boss ticks: an approach is not an attack."""
import math
import unittest

import boss_ai
from web_bridge import ArenaBridge


class FirstPersonBodyContact(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge("shibuya_scramble", materials1024=True)
        cls.addClassCleanup(cls.bridge.close)

    def setUp(self):
        self.player = self.bridge._duelist("gojo_satoru")
        self.other = self.bridge._duelist("ryomen_sukuna")
        self.player.anchor, self.other.anchor = (-7., -4.), (-6., -4.)
        self.player.base_y = self.other.base_y = 0.
        self.other.freeze_remaining = 120.
        self.other.knockback_vel = [0., 0.]
        self.player._shift_dash_ready_at = 0.
        self.command("walk_stop")
        self.command("player_control", active=True)

    def command(self, kind, **inputs):
        return self.bridge.apply_command(dict(type=kind, actor_id=self.player.identifier,
                                              view="first_person", yaw=-math.pi/2, pitch=0., **inputs))

    def tap(self):
        self.command("player_shift", phase="down")
        for _ in range(3):
            self.bridge.advance(1/60)
        return self.command("player_shift", phase="up", forward=1.)

    def test_idle_and_high_speed_ai_approach_do_not_shove_player(self):
        for _ in range(30):
            self.bridge.advance(1/60)
        self.assertEqual(self.player.anchor, (-7., -4.))
        self.assertEqual(self.other.anchor, (-6., -4.))
        # Gap closer would have ended well past the player's opposite side.
        self.assertFalse(boss_ai._move_actor(self.bridge.game, self.other, -7., 0.))
        for _ in range(5):
            self.bridge.advance(1/60)
        self.assertEqual(self.player.anchor, (-7., -4.))
        self.assertAlmostEqual(self.other.anchor[0], -6.30)

    def test_held_head_on_sprint_stops_then_strafes_without_moving_opponent(self):
        self.command("player_shift", phase="down")
        for tick in range(45):
            if tick % 3 == 0:
                self.command("player_control", active=True, continuous_walk=True, forward=1., shift_held=True)
            self.bridge.advance(1/60)
        self.assertEqual(self.command("player_shift", phase="up")["triggered"], "release_hold")
        self.assertAlmostEqual(self.player.anchor[0], -6.70)
        self.assertAlmostEqual(self.player.anchor[1], -4.)
        self.command("player_control", active=True, forward=1., strafe=1.)
        self.assertGreater(self.player.anchor[1], -3.8)
        self.assertGreaterEqual(math.dist(self.player.anchor, self.other.anchor), .70)
        self.assertEqual(self.other.anchor, (-6., -4.))

    def test_tap_stops_at_melee_range_then_cooldown_denies_second_tap(self):
        self.other.anchor = (0., -4.)
        first = self.tap()
        self.assertTrue(first["ok"] and first["blocked"])
        self.assertAlmostEqual(first["distance"], 6.3)
        self.assertEqual(self.other.anchor, (0., -4.))
        self.assertEqual(self.tap()["reason"], "dash_cooldown")
        self.assertAlmostEqual(self.player.anchor[0], -.70)
        hp = self.other.hp
        attack = self.command("player_attack")
        self.assertTrue(attack["ok"])
        self.assertLess(self.other.hp, hp)
        self.assertEqual(attack["target"], self.other.identifier)

    def test_dash_below_another_floor_and_level_crossing(self):
        self.other.base_y = 4.
        self.assertFalse(self.bridge._move_player(self.player, 2., 0., slide=True))
        self.assertEqual(self.player.anchor, (-5., -4.))
        self.other.anchor = (0., 6.)
        self.other.base_y = 0.
        dash = self.tap()
        self.assertTrue(dash["ok"] and not dash["blocked"])
        self.assertEqual(dash["distance"], 14.)

    def test_first_person_miss_still_swings_without_hit_or_combo(self):
        self.other.anchor = (-10., -4.)
        before = self.other.hp, getattr(self.player, "_player_combo_idx", 0)
        self.bridge.director.actor_actions.pop(self.player.identifier, None)
        miss = self.command("player_attack")
        self.assertEqual(miss["reason"], "aim_miss")
        self.assertTrue(self.bridge.director.actor_actions[self.player.identifier].motion)
        self.assertEqual(before, (self.other.hp, getattr(self.player, "_player_combo_idx", 0)))
