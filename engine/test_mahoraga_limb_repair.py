"""Exercise live roster and wire state, not a client-side timeout."""
import math
import unittest

import body_links
import skill_runtime
from web_bridge import ArenaBridge


class WheelRepairTests(unittest.TestCase):
    def setUp(self):
        self.bridge = ArenaBridge("shibuya_scramble")
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game
        self.actor = self.bridge._spawn_rule_actor("mahoraga", "sukuna")

    def tick(self, n=1):
        for _ in range(n):
            self.game.elapsed += .05
            self.game.roster.update(.05, self.game.elapsed)

    def wire(self):
        return next(a for a in self.bridge._serialize_actors() if a["id"] == self.actor.identifier)

    def strike(self, *parts, skill="spatial_slash", amount=100.):
        return skill_runtime.apply_boss_damage_and_counterplay(
            self.game, self.actor, skill, "slash_spatial", amount, hit_parts=parts)

    def test_both_arms_and_leg_only_repair_on_fourth_survived_hit(self):
        a = self.actor
        initial_speed = a.speed
        arm, leg = "mahoraga-arm-right", "mahoraga-leg-left"
        self.strike(arm, leg, "mahoraga-arm-left")
        self.assertLess(a.speed, initial_speed)
        self.assertLess(a.hp, a.max_hp)
        for turn in range(1, 4):
            self.tick(16)
            current = self.wire()
            self.assertNotIn("repairing", current["adaptation"])
            self.assertCountEqual(current["body_breaks"], ["arm_right", "arm_left"])
            self.assertIn(leg, current["severed_parts"])
            self.assertEqual(current["adaptation"]["turn_seq"], turn)
            self.strike()
        paid = a.hp
        self.assertTrue(self.wire()["adaptation"]["repairing"])
        self.assertEqual(a.adaptation_immune, {"slash"})
        self.tick(5)
        self.assertIn("arm_right", self.wire()["body_breaks"])
        self.tick()
        after = self.wire()
        self.assertFalse(after["body_breaks"] or after["severed_parts"])
        self.assertFalse(a.part_damage or a.severed_drop or a.link_damage or a.detached_glyphs)
        self.assertAlmostEqual(a.speed, initial_speed + .12)  # retained counter buff
        self.assertNotIn("repairing", after["adaptation"])
        self.assertEqual(a.hp, paid)
        self.assertEqual(a.adaptation_turn_count, 4)
        self.assertAlmostEqual(a.adaptation_wheel_angle, math.pi)
        # A later Cleave injury must not be healed by immune Dismantle.
        self.strike(arm, skill="cleave")
        self.assertTrue(self.strike()["adaptation_blocked"])
        self.tick(16)
        self.assertEqual(self.wire()["body_breaks"], ["arm_right"])
        self.assertEqual(a.adaptation_stacks, {"slash":4, "adaptive_cut":1})
        a.reset()
        self.assertFalse(a.limb_repair or a.adaptation_stacks)

    def test_late_shrine_cut_does_not_learn_again_or_repair(self):
        dm = self.game.domain_manager
        dom = dm.expand(self.game, self.bridge._duelist("ryomen_sukuna"))
        self.assertIsNotNone(dom)
        a = self.actor
        dm._apply_sure_hit(self.game, dom, a, .05, self.game.elapsed)
        self.tick()
        self.assertFalse(a.body_breaks)
        self.assertEqual(a.adaptation_turn_count, 1)
        # Later ticks of one domain share the very first exposure.
        for _ in range(40):
            dm._apply_sure_hit(self.game, dom, a, .05, self.game.elapsed)
            self.tick()
            if a.body_breaks:
                break
        paid = a.hp
        self.assertIn("arm_left", a.detached_glyphs)
        damaged = self.wire()
        self.assertEqual(damaged["body_breaks"], ["arm_left"])
        self.assertNotIn("repairing", damaged["adaptation"])
        self.tick(16)
        self.assertEqual(self.wire()["body_breaks"], ["arm_left"])
        self.assertEqual(a.adaptation_turn_count, 1)
        self.assertAlmostEqual(a.adaptation_wheel_angle, math.pi / 4)
        self.assertEqual(a.hp, paid)

    def test_defeat_during_repair_never_restores_a_body(self):
        a = self.actor
        for _ in range(3):
            self.strike()
        # The fourth hit can itself cross the limb damage threshold.
        self.strike("mahoraga-arm-left", amount=700.)
        self.tick()
        self.assertTrue(self.wire()["adaptation"]["repairing"])
        a.apply_hp_damage(a.max_hp * 2)
        body_links.record_hit(self.game, a, "world_cutting_slash", 100.)
        self.tick(25)
        self.assertEqual(a.hp, 0)
        self.assertFalse(a.alive)
        self.assertEqual(body_links.broken(a), {"arm_left", "waist"})
        self.assertEqual(a.adaptation_turn_count, 4)
