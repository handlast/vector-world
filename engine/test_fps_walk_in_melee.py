"""Walk into a live duel, not a punch fixture with a pre-aligned victim."""
import math
import unittest
from unittest.mock import patch

import boss_ai
import domain_engine
from web_bridge import ArenaBridge


class WalkInMeleeTest(unittest.TestCase):
    def setUp(self):
        self.b = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(self.b.close)
        self.g = self.b._duelist("gojo_satoru")
        self.s = self.b._duelist("ryomen_sukuna")
        self.g.anchor, self.s.anchor = (-7., -4.), (5., -4.)
        self.g.base_y = self.s.base_y = 0.
        self.yaw, self.pitch = -math.pi/2, math.atan2(-.18*1.74, 12.)
        self.assertTrue(self.cmd("player_control", active=True)["ok"])

    def cmd(self, kind, **args):
        return self.b.apply_command(dict(type=kind, actor_id=self.g.identifier,
                                         view="first_person", yaw=self.yaw, pitch=self.pitch, **args))

    def walk(self, ticks):
        # Mirror fps_target_lock.js's bounded motion and a 50 ms walk
        # refresh. Perfect per-tick retargeting conceals runaway strafing.
        def turn(delta):
            return max(-8/60, min(8/60, (1-math.exp(-15/60))*delta))

        for tick in range(ticks):
            x, z = (a-b for a, b in zip(self.s.anchor, self.g.anchor))
            y = self.s.base_y - self.g.base_y - .18*1.74
            delta = math.atan2(-x, -z) - self.yaw
            self.yaw += turn(math.atan2(math.sin(delta), math.cos(delta)))
            self.pitch += turn(math.atan2(y, math.hypot(x, z)) - self.pitch)
            if tick % 3 == 0:
                self.cmd("player_control", active=True, continuous_walk=True, forward=1.)
            self.b.advance(1/60)
            self.assertGreaterEqual(math.dist(self.g.anchor, self.s.anchor), .70-1e-6)

    def punch(self):
        before = self.s.hp
        result = self.cmd("player_attack")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["target"], self.s.identifier)
        self.assertGreater(result["damage"], 0.)
        self.assertLess(self.s.hp, before)

    def test_w_into_live_opponent_without_domain(self):
        self.assertFalse(self.cmd("player_attack")["ok"])
        self.walk(61)
        self.assertFalse(self.b.game.domain_manager.active)
        self.assertLess(math.dist(self.g.anchor, self.s.anchor), 3.5)
        self.punch()

    def test_w_and_delayed_punch_while_both_inside_clashing_shell(self):
        self.assertTrue(self.cmd("domain_clash")["ok"])
        self.s.ai_cooldown = 100.  # footwork only; no windup to park the target
        self.walk(96)
        dom = self.b.game.domain_manager.active[self.g.identifier]
        self.assertTrue(dom.clashing)
        for actor in (self.g, self.s):
            self.assertTrue(domain_engine._contains(dom, domain_engine._actor_point(actor)))
            self.assertFalse(domain_engine.void_controlled(actor))
        self.assertLess(math.dist(self.g.anchor, self.s.anchor), .75)
        self.assertNotAlmostEqual(self.s.anchor[1], -4.)  # still steps sideways
        self.punch()

    def test_height_and_contact_are_not_an_eight_metre_proxy(self):
        self.s.anchor = (0., -4.)
        self.assertFalse(boss_ai.cleave_can_reach(self.b.game, self.s, self.g))
        self.s.anchor = (-5., -4.)
        self.s.base_y = 4.
        self.assertFalse(boss_ai.cleave_can_reach(self.b.game, self.s, self.g))
        self.assertFalse(self.cmd("player_attack")["ok"])
        self.s.base_y = .35
        self.assertTrue(boss_ai.cleave_can_reach(self.b.game, self.s, self.g))
        self.punch()

    def test_only_unsighted_manual_cast_keeps_legacy_selection_range(self):
        self.s.anchor = (-2., -4.)  # 5 m is neither fist nor FPS touch range
        cmd = dict(type="cast_skill", actor_id=self.s.identifier, skill="zero_dismantle")
        self.assertFalse(self.cmd("player_attack")["ok"])
        self.assertFalse(self.b.apply_command(dict(
            cmd, view="first_person", yaw=math.pi/2, pitch=0.))["ok"])
        with patch.object(self.b.game.collision.vector_buildings, "blocked", return_value=True):
            self.assertFalse(self.b.apply_command(cmd)["ok"])
        self.assertTrue(self.b.apply_command(cmd)["ok"])
