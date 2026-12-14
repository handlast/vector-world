"""A last partial simulation tick must still resolve valid combat contact."""
import unittest

import boss_ai
from web_bridge import ArenaBridge


class ProjectileFinalContactTest(unittest.TestCase):
    def setUp(self):
        self.bridge = ArenaBridge("shinjuku_ruins", materials1024=True)
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.target = self.bridge._duelist("ryomen_sukuna")
        self.feel = self.game.combat_feel

    def launch_near_expiry(self, skill, range_fraction):
        # Flat open street; keep the shot at the target's body height.
        self.target.anchor = (0.0, 0.0)
        tx, ty, tz = boss_ai._actor_pos(self.target)
        self.gojo.anchor = (-14.0, 0.0)
        shot = self.feel.spawn_projectile(
            self.gojo.identifier, self.gojo.faction, skill,
            (tx-15., ty, tz), (tx, ty, tz), power=80.0,
            dest_mode="blast", dest_radius=0.0, strength=0.0,
        )
        shot.remaining = .025
        hit_r = shot.radius + 3.2 * self.target.size
        dx = shot.velocity[0] * shot.remaining
        shot.position[0] = tx-hit_r-dx*range_fraction
        return shot

    def test_last_live_piece_hits_once(self):
        shot = self.launch_near_expiry("reversal_red", .65)
        before = self.target.hp
        result = self.feel.step_projectiles(self.game, .05)
        self.assertLess(self.target.hp, before, result)
        self.assertEqual(shot.hit_actor_id, self.target.identifier)
        after = self.target.hp
        self.feel.step_projectiles(self.game, .05)
        self.assertEqual(self.target.hp, after)
        self.assertEqual([e["kind"] for e in self.feel.projectile_events], ["red_impact"])

    def test_metric_damage_label_follows_visible_target_height(self):
        self.game._metric_height = 1.9
        point = (0., 1.3, 0.)
        self.target.anchor, self.target.base_y = (0., 0.), 0.
        damage = boss_ai._resolve_skill_hit(
            self.game, self.gojo, self.target, "reversal_red",
            boss_ai.resolve_profile(self.gojo), impact=(point, (1., 0., 0.)),
        )
        self.assertGreater(damage, 0.)
        labels = [t for t in self.feel.floating_texts if t.text == f"-{damage:.0f}"]
        self.assertEqual(len(labels), 1)
        self.assertAlmostEqual(labels[0].position[1], 2.35)

    def test_does_not_extend_flight_beyond_expiry(self):
        shot = self.launch_near_expiry("reversal_red", 1.45)
        before = self.target.hp
        self.feel.step_projectiles(self.game, .05)
        self.assertEqual(self.target.hp, before)
        self.assertNotIn(shot, self.feel.projectiles)
