"""Check healing and its HUD tag through the running arena's normal clock."""
import unittest

from web_bridge import ArenaBridge


class ShrineRctSourceTest(unittest.TestCase):
    def setUp(self):
        self.bridge = ArenaBridge("shinjuku_ruins")
        self.addCleanup(self.bridge.close)
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.sukuna = self.bridge._duelist("ryomen_sukuna")
        self.gojo.anchor, self.sukuna.anchor = (-2., -4.), (2., -4.)
        for actor in (self.gojo, self.sukuna):
            actor.base_y = 0.
            actor._player_controlled = True
            actor._last_player_input_at = 0.
        self.gojo.hp = 1400.  # Outside general low-HP recovery.

    def open_domain(self, actor, skill):
        ack = self.bridge.apply_command({"type": "cast_skill", "actor_id": actor.identifier, "skill": skill})
        self.assertTrue(ack["ok"], ack)

    def tick_one_second(self):
        for _ in range(30):
            self.bridge.advance(1 / 30)
        actor = next(a for a in self.bridge.public_state()["actors"] if a["id"] == self.gojo.identifier)
        return actor["tags"]

    def test_unopposed_shrine_pays_exactly_once_then_stops_outside(self):
        self.open_domain(self.sukuna, "malevolent_shrine")
        self.assertIn("RCT", self.tick_one_second())
        self.assertAlmostEqual(self.gojo.hp, 1366., places=5)
        self.gojo.anchor = (60., -4.)
        self.assertNotIn("RCT", self.tick_one_second())
        self.assertAlmostEqual(self.gojo.hp, 1366., places=5)

    def test_falling_blossom_prevents_loss_without_healing_old_damage(self):
        self.open_domain(self.sukuna, "malevolent_shrine")
        self.assertTrue(self.bridge.game.domain_manager.activate_falling_blossom(self.bridge.game, self.gojo))
        self.assertIn("RCT", self.tick_one_second())
        self.assertAlmostEqual(self.gojo.hp, 1400., places=5)

    def test_no_shrine_recovery_from_clash_cancellation_or_own_void(self):
        self.open_domain(self.gojo, "unlimited_void")
        self.assertNotIn("RCT", self.tick_one_second())
        self.assertAlmostEqual(self.gojo.hp, 1400., places=5)
        # Use simultaneous expansions on a fresh arena; neither fighter
        # receives the other domain's opening sure hit through the overlap.
        self.bridge.reset()
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.sukuna = self.bridge._duelist("ryomen_sukuna")
        self.gojo.anchor, self.sukuna.anchor = (-2., -4.), (2., -4.)
        for actor in (self.gojo, self.sukuna):
            actor.base_y = 0.
            actor._player_controlled = True
            actor._last_player_input_at = 0.
        self.gojo.hp = 1400.
        self.open_domain(self.gojo, "unlimited_void")
        self.open_domain(self.sukuna, "malevolent_shrine")
        self.assertNotIn("RCT", self.tick_one_second())
        self.assertAlmostEqual(self.gojo.hp, 1400., places=5)

    def test_rct_does_not_revive_a_lethal_shrine_hit(self):
        self.open_domain(self.sukuna, "malevolent_shrine")
        self.gojo.hp = 0.5
        self.bridge.advance(1 / 30)
        self.assertFalse(self.gojo.alive)
        self.assertFalse(self.gojo._domain_rct_active)
