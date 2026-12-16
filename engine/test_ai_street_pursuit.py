"""Replays through the same ward bridge used by AI POV and manual play."""
import math
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import ai_street_pursuit as street
import boss_ai
import shinjuku_duel
import vertical_traversal
from web_bridge import ArenaBridge


class StreetPursuitTest(unittest.TestCase):
    def test_u_turn_takes_initially_worse_route_and_notices_opening(self):
        # Inside a U open at the south. A greedy distance-only step fails:
        # the actor must travel away from its target to leave by the mouth.
        wall = [(x, 1., -2.) for x in range(-4, 5)]
        wall.extend((x, 1., z) for z in range(-1, 7) for x in (-4, 4))
        sweep = SimpleNamespace(radius=.36, game=None, solid=[], half_sizes=[], half_max=.5,
                                feet=0., head=1.9, _vector_limit=lambda *_: 1.)
        boxes = np.array(wall), np.full(len(wall), .5), None
        nav = street.Pursuit('other')
        with patch.object(street, '_nearby_boxes', return_value=boxes) as sample:
            nav.plan(0., (0., 0.), (0., -8.), sweep)
            self.assertGreaterEqual(max(z for x, z in nav.turns), 7.)
            self.assertEqual(nav.turns[0], (0., -8.))
            first = nav.steer(.01, (0., 0.), (0., -8.), .2, sweep)
            self.assertAlmostEqual(math.hypot(*first), .2)
            self.assertGreater(math.dist(first, (0., -8.)), 8.)
            self.assertIsNone(nav.steer(.3, (0., 0.), (0., -8.), .2, sweep))
            self.assertFalse(nav.turns)
            self.assertEqual(sample.call_count, 1)

    def test_recovery_far_from_origin_uses_authored_map_not_legacy_shrine(self):
        actor = SimpleNamespace(anchor=(185., -1304.), speed=1., base_y=0.,
                                glyph_indexes=(), domain_burnout=1.)
        target = SimpleNamespace(anchor=(193., -1304.))
        game = SimpleNamespace(rasterizer=None, collision=None,
                               scene_blueprint=SimpleNamespace(playable_radius=4200.))
        self.assertTrue(boss_ai._space_while_recovering(
            game, actor, target, shinjuku_duel.GOJO_AI_PROFILE, 1/60))
        self.assertLess(actor.anchor[0], 185.)

    def test_pressure_requires_moving_target_and_has_recovery(self):
        nav = street.Pursuit('opponent')
        self.assertEqual(nav.pressure(0., 10., (0., 0.), True), 1.)
        self.assertEqual(nav.pressure(.6, 10., (0., 0.), True), 1.)
        self.assertGreater(nav.pressure(1.2, 10., (4., 0.), True), 1.)
        self.assertEqual(nav.pressure(1.8, 10., (8., 0.), True), 1.)
        self.assertEqual(nav.pressure(2.4, 10., (12., 0.), False), 1.)


class WardPursuitBridgeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
        cls.addClassCleanup(cls.bridge.close)

    def arrange(self, start, goal):
        b = self.bridge
        b.reset()
        self.runner = b._duelist('gojo_satoru')
        self.chaser = b._duelist('ryomen_sukuna')
        self.assertTrue(b.apply_command({
            'type': 'player_control', 'actor_id': self.runner.identifier, 'active': True,
        })['ok'])
        for actor, point in ((self.runner, goal), (self.chaser, start)):
            actor.anchor = point
            c = b.game.collision
            actor.base_y = c.support_height(point[0], 0., point[1])
            self.assertFalse(c.blocked_3d(point[0], actor.base_y, point[1], radius=.36))
            # Isolate locomotion from both skills and existing gap-close dashes.
            actor.ai_cooldown = actor.domain_burnout = actor._dash_cd = 100.

    def test_real_qfront_west_approach_routes_around_facade_without_wall_hopping(self):
        self.arrange((-36., -42.), (6., -42.))
        b, s, g = self.bridge, self.chaser, self.runner
        self.assertTrue(vertical_traversal.sweep_for(b.game, s).resolve(
            s.anchor, g.anchor, allow_push=False)[1])
        path = []
        with patch.object(street, 'local_route', wraps=street.local_route) as planner:
            for _ in range(145):
                before = s.anchor
                b.advance(1/60)
                self.assertLess(math.dist(s.anchor, before), .6)
                self.assertLess(abs(s.base_y), .1)
                self.assertFalse(getattr(s, '_traverse_in_air', False))
                self.assertEqual(g.anchor, (6., -42.))
                path.append(s.anchor)
                if math.dist(s.anchor, g.anchor) < 8.35:
                    break
            self.assertGreaterEqual(planner.call_count, 1)
            self.assertLessEqual(planner.call_count, 4)
        self.assertGreater(max(z for x, z in path), -30.)
        self.finish_approach()

    def test_equal_speed_runner_enters_reach_without_passive_push_or_teleport(self):
        self.arrange((-23., 0.), (-11., 0.))
        b, s, g = self.bridge, self.chaser, self.runner
        for tick in range(70):
            before = s.anchor
            boss_ai._move_actor(b.game, g, 24.8/60, 0.)
            b.advance(1/60)
            self.assertAlmostEqual(g.anchor[0], -11. + (tick + 1) * 24.8/60)
            self.assertLess(math.dist(s.anchor, before), .59)
            if tick == 25:
                self.assertAlmostEqual(math.dist(g.anchor, s.anchor), 12.)
        self.finish_approach()
        self.assertIsNone(getattr(g, '_street_pursuit', None))

    def finish_approach(self):
        b, s, g = self.bridge, self.chaser, self.runner
        # Retain the original chase deadline. The old 8.4-unit cast
        # shortcut counted this approach as contact in a metre scene.
        self.assertLess(math.dist(g.anchor, s.anchor), 8.35)
        self.assertFalse(boss_ai.cleave_can_reach(b.game, s, g))
        goal = g.anchor
        for _ in range(20):
            before = s.anchor
            b.advance(1/60)
            self.assertEqual(g.anchor, goal)
            self.assertLess(math.dist(s.anchor, before), .59)
            if boss_ai.cleave_can_reach(b.game, s, g):
                break
        self.assertLessEqual(math.dist(s.anchor, g.anchor), 3.5)
        self.assertTrue(boss_ai.cleave_can_reach(b.game, s, g))
