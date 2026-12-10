"""Close Dismantle shares the real defensive rules and has one receipt."""
import unittest
from unittest.mock import patch

import web_bridge


class PointBlankDismantleTest(unittest.TestCase):
    def setUp(self):
        self.bridge = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(self.bridge.close)
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.sukuna = self.bridge._duelist("ryomen_sukuna")
        self.gojo.anchor, self.sukuna.anchor = (-4.0, -4.0), (4.0, -4.0)
        self.gojo.domain_burnout = 3.0

    def test_close_key_commits_one_ordinary_slash_without_a_flying_projectile(self):
        before = self.gojo.hp
        response = self.bridge.apply_command({"type": "player_control", "actor_id": self.sukuna.identifier, "skill_key": "1"})
        self.assertEqual((response["ok"], response["variant"]), (True, "point_blank"))
        state = self.bridge.public_state()
        self.assertEqual(len(state["skill_contacts"]), 1)
        contact = state["skill_contacts"][0]
        self.assertEqual((contact["skill"], contact["variant"], contact["kind"]), ("dismantle", "point_blank", "actor_hit"))
        self.assertAlmostEqual(before - self.gojo.hp, contact["damage"], places=3)
        self.assertFalse(any(shot["skill"] == "dismantle" for shot in state["projectiles"]))

    def test_far_key_flies_and_explicit_close_command_cannot_hit_through_geometry(self):
        before = self.gojo.hp
        self.gojo.anchor = (-24.0, -4.0)
        response = self.bridge.apply_command({"type": "player_control", "actor_id": self.sukuna.identifier, "skill_key": "1"})
        self.assertTrue(response["ok"])
        self.assertNotIn("variant", response)
        self.assertTrue(any(shot["skill"] == "dismantle" for shot in self.bridge.public_state()["projectiles"]))
        self.gojo.anchor = (-4.0, -4.0)
        with patch.object(self.bridge.game.collision.vector_buildings, "blocked", return_value=True):
            rejected = self.bridge.apply_command({"type": "cast_skill", "skill": "zero_dismantle"})
        self.assertEqual(rejected["reason"], "point_blank_out_of_range")
        self.assertEqual(self.gojo.hp, before)
        self.assertFalse(self.bridge.public_state()["skill_contacts"])

    def test_point_blank_does_not_grant_an_infinity_bypass(self):
        impact = {"type": "cast_skill", "skill": "zero_dismantle"}
        start = self.gojo.hp
        self.assertTrue(self.bridge.apply_command(impact)["ok"])
        without_filter = start - self.gojo.hp
        self.gojo.hp = start
        self.gojo.domain_burnout = 0.0
        self.assertTrue(self.bridge.apply_command(impact)["ok"])
        self.assertLess(start - self.gojo.hp, without_filter)
