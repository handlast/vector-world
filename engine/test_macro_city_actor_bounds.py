"""The generated city must not silently pin opponents to the legacy shrine."""
import math
import unittest

import boss_ai
import shinjuku_duel
import vertical_traversal
from web_bridge import ArenaBridge


class MacroCityActorBoundsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge("tokyo_10km", materials1024=True)
        cls.addClassCleanup(cls.bridge.close)

    def test_cross_legacy_ring_then_stop_at_a_real_wall(self):
        bridge = self.bridge
        game = bridge.game
        actor = bridge._duelist("ryomen_sukuna")
        actor.anchor = (93., 0.)
        actor.base_y = game.collision.support_height(93., 0., 0.)
        clear, blocked = vertical_traversal.sweep_for(game, actor).resolve(
            actor.anchor, (97., 0.), allow_push=False)
        self.assertEqual((clear, blocked), ((97., 0.), False))
        self.assertFalse(boss_ai._move_actor(game, actor, 4., 0.))
        self.assertEqual(actor.anchor, (97., 0.))
        self.assertTrue(boss_ai._move_actor(game, actor, 4., 0.))
        self.assertGreater(actor.anchor[0], 97.)
        self.assertLess(actor.anchor[0], 101.)
        self.assertAlmostEqual(actor.anchor[1], 0.)

    def test_retreat_from_a_player_on_the_outer_side(self):
        bridge = self.bridge
        game = bridge.game
        actor = bridge._duelist("gojo_satoru")
        opponent = bridge._duelist("ryomen_sukuna")
        actor.anchor, opponent.anchor = (95.5, 0.), (92., 0.)
        actor.base_y = game.collision.support_height(95.5, 0., 0.)
        actor.domain_burnout = 1.
        self.assertTrue(boss_ai._space_while_recovering(
            game, actor, opponent, shinjuku_duel.GOJO_AI_PROFILE, 1/60))
        self.assertGreater(actor.anchor[0], 95.5)
        self.assertAlmostEqual(actor.anchor[1], 0.)


class StationStreetBoundsTest(unittest.TestCase):
    def test_player_and_ai_cross_rendered_street_and_keep_real_edge(self):
        bridge = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(bridge.close)
        game = bridge.game
        for name in ("gojo_satoru", "ryomen_sukuna"):
            actor = bridge._duelist(name)
            actor.anchor = (69., 0.)
            actor.base_y = game.collision.support_height(69., 0., 0.)
            if name == "gojo_satoru":
                actor._player_controlled = True
                self.assertTrue(bridge.apply_command({
                    "type": "player_dash", "actor_id": actor.identifier,
                    "view": "first_person", "yaw": -math.pi / 2,
                })["ok"])
            else:
                self.assertTrue(boss_ai._move_actor(game, actor, 14., 0.))
            self.assertGreater(actor.anchor[0], 77.)
            self.assertLessEqual(actor.anchor[0], 78.)
            self.assertAlmostEqual(actor.anchor[1], 0.)
            actor.anchor = (0., 30.)
