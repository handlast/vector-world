"""Black Flash is evidence from combat, not the name of an active skill."""
import math
import unittest
from unittest.mock import patch

import boss_ai
import melee_combos
import tactical_combat
import web_bridge


class PassiveBlackFlashTest(unittest.TestCase):
    def setUp(self):
        self.bridge = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game
        self.g = self.bridge._duelist("gojo_satoru")
        self.s = self.bridge._duelist("ryomen_sukuna")
        self.g.anchor, self.s.anchor = (-2., -4.), (0., -4.)
        self.g.base_y = self.s.base_y = 0.

    def attack(self):
        return self.bridge.apply_command({"type": "player_attack", "actor_id": self.g.identifier})

    def test_manual_and_vector_prompt_cannot_inject_active_black_flash(self):
        hp = self.g.hp, self.s.hp
        response = self.bridge.apply_command({"type": "cast_skill", "actor_id": self.g.identifier, "skill": "black_flash"})
        self.assertFalse(response["ok"])
        self.assertEqual(response["reason"], "contact_only")
        response = self.bridge.apply_command({"type": "player_control", "actor_id": self.g.identifier,
                                              "active": True, "skill_key": "4",
                                              "view": "first_person", "yaw": -math.pi/2., "pitch": 0.})
        self.assertEqual(response["reason"], "passive_only")
        self.assertEqual(boss_ai._apply_damage_to_actor(self.game, self.g, self.s, "black_flash",
                                                       boss_ai.resolve_profile(self.g)), 0.)
        self.assertFalse(self.bridge._spawn_skill(self.g, "black_flash"))
        self.assertEqual((self.g.hp, self.s.hp), hp)
        self.assertFalse(melee_combos.in_black_flash_zone(self.g, self.game.elapsed))

    def test_true_hit_rolls_once_keeps_hp_and_reduces_burnout_once(self):
        self.g.hp -= 150.
        self.g.domain_burnout = 6.
        before = self.g.hp, self.s.hp
        with patch("melee_combos._roll_passive_black_flash", return_value=True) as coin:
            ack = self.attack()
        self.assertTrue(ack.get("black_flash"), ack)
        coin.assert_called_once()
        self.assertEqual(self.g.hp, before[0])
        self.assertEqual(self.s.hp, before[1] - ack["damage"])
        self.assertEqual(self.g.domain_burnout, 3.5)
        self.assertEqual(self.g._black_flash_count, 1)
        self.assertTrue(ack["in_zone"])

    def test_range_protection_and_parry_never_roll(self):
        with patch("melee_combos._roll_passive_black_flash", return_value=True) as coin:
            self.s.anchor = (10., -4.)
            self.assertFalse(self.attack()["ok"])
            self.s.anchor = (0., -4.)
            self.bridge.invincible_until[self.s.identifier] = self.game.elapsed + 1.
            self.assertEqual(self.attack()["reason"], "no_damage_contact")
            self.bridge.invincible_until.clear()
            self.s._tactical_active_timer = 1.
            self.s._active_counter = tactical_combat.CounterDecision("parry_guard", "", .25, .85, 0., 0.)
            self.assertFalse(self.attack()["black_flash"])
        coin.assert_not_called()

    def test_ai_contact_uses_same_code_and_never_casts_black_flash(self):
        self.g.ai_pending_skill, self.g.ai_telegraph = "melee_strike", .005
        self.g._committed_ai_target = ("melee_strike", self.s.identifier)
        self.s._tactical_counter_cd = 1.
        self.g._force_next_black_flash = True
        self.bridge.advance(.02)
        self.assertEqual(getattr(self.g, "_black_flash_count", 0), 1)
        self.assertEqual(self.game.combat_feel.hitstop_kind, "black_flash")
        payload = self.bridge.public_state()["director"]["actor_actions"][self.g.identifier]
        self.assertEqual(payload["motion"], "wingchun_right_punch")


if __name__ == "__main__":
    unittest.main()
