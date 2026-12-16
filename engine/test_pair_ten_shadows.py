"""No free summon or world slash; the same gates use real opposing damage."""
import unittest

import boss_ai
import ten_shadows
import yuta_combat as pair
from web_bridge import ArenaBridge


class PairShadowGate(unittest.TestCase):
    def setUp(self):
        self.b = ArenaBridge("shibuya_scramble", materials1024=True, fighter="yuta")
        self.addCleanup(self.b.close)
        self.g = self.b.game
        self.y = self.b._duelist(pair.YUTA)
        self.s = self.b._duelist("ryomen_sukuna")
        self.y.anchor, self.s.anchor = (-7., -4.), (7., -4.)
        self.y.base_y = self.s.base_y = 0.
        self.g.battle_phase = 2

    def test_ordinary_summon_is_earned_by_real_pair_damage(self):
        s, g = self.s, self.g
        self.assertFalse(ten_shadows.ten_shadows_status(s, 2, g)["mahoraga"]["ready"])
        self.assertIsNone(ten_shadows.release_shadow(g, s, "mahoraga", self.y))
        self.assertTrue(pair.summon(g, self.y))
        rika = pair.companion(g, self.y)
        s.hp = s.max_hp * .72
        for i, attacker in enumerate((self.y, rika, self.y)):
            skill = next(iter(pair.SLASHES)) if attacker is self.y else pair.CLAW
            damage = boss_ai._apply_damage_to_actor(g, attacker, s, skill, boss_ai.resolve_profile(attacker))
            self.assertGreater(damage, 0)
            if i < 2:
                self.assertFalse(ten_shadows.ten_shadows_status(s, 2, g)["mahoraga"]["ready"])
        gate = ten_shadows.ten_shadows_status(s, 2, g)
        self.assertTrue(gate["mahoraga"]["ready"], gate)
        self.assertEqual(gate["void_turns"], 0)
        self.assertFalse(gate["emergency"])
        self.assertFalse(getattr(s, "_world_slash_unlocked", False))
        shadow = ten_shadows.release_shadow(g, s, "mahoraga", self.y)
        self.assertTrue(shadow and shadow.alive)
        self.assertEqual(shadow.faction, s.faction)
        self.assertIsNone(ten_shadows.release_shadow(g, s, "mahoraga", self.y))

    def test_zero_damage_friendly_and_distant_pressure_do_not_open_gate(self):
        s, g = self.s, self.g
        ten_shadows.observe_hit(g, self.y, s, "black_flash", 0.)
        ten_shadows.observe_hit(g, s, s, "black_flash", 60.)
        self.assertFalse(ten_shadows.ten_shadows_status(s, 2, g)["mahoraga"]["ready"])
        self.assertIsNone(getattr(s, "_shadow_plan", None))
        ten_shadows.observe_hit(g, self.y, s, "black_flash", 60.)
        self.assertTrue(ten_shadows.ten_shadows_status(s, 2, g)["mahoraga"]["ready"])
        g.elapsed += ten_shadows.PRESSURE_MEMORY + .01
        self.assertFalse(ten_shadows.ten_shadows_status(s, 2, g)["mahoraga"]["ready"])
