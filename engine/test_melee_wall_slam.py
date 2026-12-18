"""Mirror the same four player strikes across a live wall and an existing breach."""

import unittest
from unittest.mock import patch

import boss_ai
import scene_destruction
from web_bridge import ArenaBridge


class MeleeWallSlam(unittest.TestCase):
    def run_lane(self, reverse, breached):
        bridge = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(bridge.close)
        game = bridge.game
        a, b = bridge._duelist("gojo_satoru"), bridge._duelist("ryomen_sukuna")
        attacker, victim = (b, a) if reverse else (a, b)
        attacker.anchor, victim.anchor = (-12.6, -21.), (-12.6, -23.)
        attacker.base_y = victim.base_y = 0.
        scene_destruction._ensure_state(game)
        if breached:
            scene_destruction.destroy(game, "erase", (-12.6, 1.2, -29.4), 1.8,
                                      strength=2., deform_ground=False)
        before = game._destruction_claimed.copy()
        command = dict(actor_id=attacker.identifier, view="first_person", yaw=0., pitch=0.)
        self.assertTrue(bridge.apply_command(dict(command, type="player_control", active=True))["ok"])
        with patch("melee_combos._roll_passive_black_flash", return_value=False):
            for i in range(4):
                hit = bridge.apply_command(dict(command, type="player_attack"))
                self.assertEqual(hit["combo_step"], i + 1)
        self.assertEqual(hit["action"], "combo_launch")
        self.assertEqual(victim.anchor, (-12.6, -23.))  # never warp to a building
        self.assertLess(victim.knockback_vel[1], 0.)
        self.assertTrue((game._destruction_claimed == before).all())
        hp = victim.hp
        # Only the shared knockback, vertical and environment steps, so no
        # AI evasion, new casts, summons or other sources of damage.
        for _ in range(30):
            prev = victim.anchor[1]
            boss_ai._step_knockback_and_wall_slam(game, victim, 1 / 60.)
            boss_ai._step_vertical_physics(game, victim, 1 / 60.)
            scene_destruction.update(game, 1 / 60.)
            self.assertLess(abs(victim.anchor[1] - prev), .75)
        self.assertLess(victim.anchor[1], -31.)
        if breached:
            self.assertEqual(victim.hp, hp)
            self.assertEqual(victim._slam_penetrations, 0)
            self.assertTrue((game._destruction_claimed == before).all())
        else:
            self.assertEqual(victim.hp, hp - 45.)  # original single wall slam
            self.assertEqual(victim._slam_penetrations, 1)
            self.assertTrue((game._destruction_claimed & ~before).any())

    def test_finisher_wall_slam_and_existing_breach_for_both_fighters(self):
        for reverse in (False, True):
            for breached in (False, True):
                with self.subTest(reverse=reverse, breached=breached):
                    self.run_lane(reverse, breached)
