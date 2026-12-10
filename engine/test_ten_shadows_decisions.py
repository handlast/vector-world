"""Decision-layer replays through the same arena bridge that serves Three.js."""

import unittest

import shinjuku_duel as duel
import web_bridge


DT = 1.0 / 30.0


class TenShadowsDecisionsTest(unittest.TestCase):
    def setUp(self):
        self.bridge = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game
        self.gojo = self.bridge._duelist(duel.GOJO_PRESET)
        self.sukuna = self.bridge._duelist(duel.SUKUNA_PRESET)
        self.assertTrue(self.bridge.apply_command({
            "type": "player_control", "actor_id": self.gojo.identifier, "active": True,
        })["ok"])

    def _late_duel_at(self, hp_ratio):
        # Represent the late duel after the proactive first-domain policy
        # has passed; leave actual recovery, movement, cast and spawn live.
        self.game.battle_phase = 3
        self.sukuna.ai_cast_count = 5
        self.sukuna.hp = self.sukuna.max_hp * hp_ratio
        # A confirmed impact, not the HP setting alone, makes this summon a response.
        import ten_shadows
        ten_shadows.observe_hit(self.game, self.gojo, self.sukuna, "black_flash", 40)
        self.bridge.advance(DT)
        self.assertEqual(self.sukuna.ai_pending_skill, "summon_mahoraga")
        self.assertGreater(self.sukuna.ai_telegraph, 0.0)
        preview = self.bridge.public_state()["director"]["chant"]
        self.assertEqual(preview["skill"], "summon_mahoraga")
        self.assertFalse(preview["released"])
        self.assertEqual(self._allies(), [])

    def _allies(self):
        return [
            actor for actor in self.game.roster.actors.values()
            if actor.preset in ("mahoraga", duel.AGITO_PRESET) and actor.alive
        ]

    def _finish_pending(self):
        for _ in range(32):
            self.bridge.advance(DT)
            if self.sukuna.ai_telegraph <= 0.0:
                return
        self.fail("The real windup did not resolve")

    def test_pressure_expiring_during_windup_cancels(self):
        self._late_duel_at(0.416)
        # Advance past the evidence window; a stale hit is no longer a threat.
        self.game.elapsed += 5.0
        self._finish_pending()
        self.assertEqual(self.bridge.public_state()["ten_shadows"]["mahoraga"]["state"], "wait_pressure")
        self.assertEqual(self._allies(), [])
        self.assertEqual(self.sukuna.ai_cast_count, 5)
        self.assertEqual(self.sukuna.ai_pending_skill, "")
        self.assertIsNone(self.bridge.public_state()["director"]["chant"])

    def test_burnout_before_release_cancels(self):
        self._late_duel_at(0.30)
        # Inject only the status that the domain engine would inflict.
        self.sukuna.domain_burnout = 3.5
        self._finish_pending()
        self.assertEqual(self.bridge.public_state()["ten_shadows"]["mahoraga"]["state"], "burnout")
        self.assertEqual(self._allies(), [])
        self.assertEqual(self.sukuna.ai_cast_count, 5)
        self.assertEqual(self.sukuna.ai_pending_skill, "")
        self.assertIsNone(self.bridge.public_state()["director"]["chant"])

    def test_legal_summons_complete_in_order_and_reach_web_state(self):
        self._late_duel_at(0.27)
        self._finish_pending()
        self.assertEqual([actor.preset for actor in self._allies()], ["mahoraga"])
        self.assertEqual(self.bridge.public_state()["ten_shadows"]["agito"]["state"], "ready")
        for _ in range(180):
            self.bridge.advance(DT)
            if len(self._allies()) == 2:
                break
        self.assertEqual([actor.preset for actor in self._allies()], ["mahoraga", duel.AGITO_PRESET])
        self.assertTrue(all(actor.faction == self.sukuna.faction for actor in self._allies()))
        public = self.bridge.public_state()
        self.assertEqual(
            {actor["preset"] for actor in public["actors"]},
            {duel.GOJO_PRESET, duel.SUKUNA_PRESET, "mahoraga", duel.AGITO_PRESET},
        )
        self.assertEqual(public["ten_shadows"]["mahoraga"]["state"], "summoned")
        self.assertEqual(public["ten_shadows"]["agito"]["state"], "summoned")

    def test_hostile_domain_already_open_is_answered_even_in_phase_one(self):
        self.assertEqual(self.game.battle_phase, 1)
        self.assertTrue(self.bridge.apply_command({
            "type": "cast_skill", "actor_id": self.gojo.identifier, "skill": "unlimited_void",
        })["ok"])
        self.assertNotIn(self.sukuna.identifier, self.game.domain_manager.active)
        self.bridge.advance(DT)
        mine = self.game.domain_manager.active[self.sukuna.identifier]
        self.assertEqual(mine.spec.domain_id, "malevolent_shrine")
        self.assertTrue(mine.clashing)
        self.assertTrue(self.game.domain_manager.active[self.gojo.identifier].clashing)
        self.assertEqual(len(self.bridge.public_state()["domains"]), 2)


if __name__ == "__main__":
    unittest.main()
