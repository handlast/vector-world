"""Only resolved carrier impacts and successful counters produce feedback."""
import unittest
import skill_scene_interactions
from web_bridge import ArenaBridge


class OrbAndBlossomReceiptTest(unittest.TestCase):
    def setUp(self):
        self.b = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(self.b.close)
        self.g = self.b._duelist("gojo_satoru")
        self.s = self.b._duelist("ryomen_sukuna")
        self.g.anchor, self.s.anchor = (-9., 0.), (8., 0.)
        self.g.base_y = self.s.base_y = 0.
        self.feel = self.b.game.combat_feel

    def test_native_blue_reports_once_without_consuming_field_or_repeating_damage(self):
        self.assertTrue(self.b._spawn_skill(self.g, "lapse_blue"))
        before = self.s.hp
        for _ in range(60):
            self.feel.step_projectiles(self.b.game, 1/60.)
            if not self.feel.projectiles:
                break
        self.assertLess(self.s.hp, before)
        hp = self.s.hp
        self.feel.step_projectiles(self.b.game, 1/60.)
        event, = self.b.public_state()["director"]["blue_resolutions"]
        self.assertEqual(event["kind"], "impact")
        self.assertIsNone(event["field_id"])
        self.assertEqual(event["radius"], skill_scene_interactions.rule("lapse_blue").radius)
        self.assertEqual(self.s.hp, hp)
        self.assertTrue(self.feel.blue_releases)

    def test_native_blue_expiry_cannot_fake_an_impact(self):
        self.b._spawn_skill(self.g, "lapse_blue", aim=(-8., 100., 0.))
        self.feel.projectiles[-1].remaining = .001
        self.feel.step_projectiles(self.b.game, 1/60.)
        self.assertFalse(self.b.public_state()["director"]["blue_resolutions"])

    def test_guard_has_no_counter_on_activation_only_on_mitigated_contact(self):
        dm = self.b.game.domain_manager
        game = self.b.game
        dom = dm.expand(game, self.s)
        self.assertTrue(dm.activate_falling_blossom(game, self.g))
        def actor():
            return next(a for a in self.b.public_state()["actors"] if a["id"] == self.g.identifier)
        self.assertNotIn("blossom_counter_at", actor())
        self.assertTrue(dm._apply_sure_hit(game, dom, self.g, .1, .25))
        self.assertEqual(actor()["blossom_counter_at"], .25)
        self.g.falling_blossom_remaining = 0.
        self.assertNotIn("blossom_counter_at", actor())
