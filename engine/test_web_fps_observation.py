import unittest

import web_bridge


class WebFpsObservationTest(unittest.TestCase):
    def setUp(self):
        self.bridge = web_bridge.ArenaBridge()
        self.addCleanup(self.bridge.close)
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.sukuna = self.bridge._duelist("ryomen_sukuna")

    def actors(self):
        return {actor["id"]: actor for actor in self.bridge.public_state()["actors"]}

    def test_feedback_is_scoped_to_the_attacker_and_survives_target_removal(self):
        import combat_feel
        attacker, victim = self.gojo, self.sukuna
        attacker._player_controlled = True
        attacker._jump_vy = -7.5
        combat_feel.confirm_player_hit(attacker, victim, 0)
        self.assertIsNone(self.actors()[attacker.identifier]["fps_hit"])
        combat_feel.confirm_player_hit(attacker, victim, 42)
        snapshot = self.actors()
        self.assertEqual(snapshot[attacker.identifier]["fps_hit"], {"seq": 1, "tier": "heavy"})
        self.assertEqual(snapshot[attacker.identifier]["vertical_speed"], -7.5)
        self.assertIsNone(snapshot[victim.identifier]["fps_hit"])
        victim.dead = True
        combat_feel.confirm_player_hit(attacker, victim, 5)
        self.assertEqual(self.actors()[attacker.identifier]["fps_hit"], {"seq": 2, "tier": "kill"})

    def test_windup_is_per_actor_not_taken_from_the_shared_chant(self):
        self.gojo.ai_pending_skill = "lapse_blue"
        self.gojo.ai_telegraph = 0.4
        self.sukuna.ai_pending_skill = "dismantle"
        self.sukuna.ai_telegraph = 0.2
        snapshot = self.actors()
        blue = snapshot[self.gojo.identifier]["skill_windup"]
        dismantle = snapshot[self.sukuna.identifier]["skill_windup"]
        self.assertEqual(blue["skill"], "lapse_blue")
        self.assertEqual(dismantle["skill"], "dismantle")
        self.assertNotEqual(blue["id"], dismantle["id"])
        self.sukuna.ai_telegraph = 0.1
        next_windup = self.actors()[self.sukuna.identifier]["skill_windup"]
        self.assertEqual(next_windup["id"], dismantle["id"])
        self.assertLess(next_windup["remaining"], dismantle["remaining"])
        self.sukuna.ai_telegraph = 0.0
        self.assertIsNone(self.actors()[self.sukuna.identifier]["skill_windup"])
        self.bridge.apply_command({"type": "player_control", "actor_id": self.gojo.identifier})
        controlled = self.actors()[self.gojo.identifier]
        self.assertTrue(controlled["player_controlled"])
        self.assertIsNone(controlled["skill_windup"])

    def test_domain_snapshot_exposes_opening_age_not_remaining_duration(self):
        self.assertTrue(self.bridge.apply_command({
            "type": "cast_skill", "skill": "unlimited_void",
        })["ok"])
        initial, = self.bridge.public_state()["domains"]
        self.assertEqual(initial["owner"], self.gojo.identifier)
        self.assertEqual(initial["age"], 0.0)
        self.bridge.advance(0.05)
        present = next(d for d in self.bridge.public_state()["domains"]
                       if d["owner"] == self.gojo.identifier)
        self.assertEqual(present["opened_at"], initial["opened_at"])
        self.assertGreater(present["age"], 0.0)

    def test_impact_sequence_and_kind_do_not_depend_on_hud_message(self):
        feel = self.bridge.game.combat_feel
        feel.trigger_hitstop(0.08, kind="black_flash")
        first = self.bridge.public_state()["impact_flash"]
        self.bridge.game._set_message("Different manga caption")
        self.assertEqual(self.bridge.public_state()["impact_flash"], first)
        self.assertEqual(first["kind"], "black_flash")
        feel.trigger_hitstop(0.05)
        self.bridge.game._set_message("BLACK FLASH left over from last hit")
        second = self.bridge.public_state()["impact_flash"]
        self.assertEqual(second["kind"], "impact")
        self.assertEqual(second["seq"], first["seq"] + 1)


if __name__ == "__main__":
    unittest.main()
