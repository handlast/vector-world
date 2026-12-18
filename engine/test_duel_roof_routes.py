"""Live city geometry, ordinary simulation and uninterrupted AI movement."""

import math
import unittest

from duel_roof_routes import _plan
from web_bridge import ArenaBridge


class RoofRouteTests(unittest.TestCase):
    def setUp(self):
        self.b = ArenaBridge("tokyo_10km")
        self.addCleanup(self.b.close)
        self.g = self.b._duelist("gojo_satoru")
        self.s = self.b._duelist("ryomen_sukuna")

    def setup_chase(self):
        self.g.anchor, self.s.anchor = (-25., 24.), (-20., 24.)
        coll = self.b.game.collision
        # Keep both autonomous; establish an ordinary cooldown window so the
        # test observes traversal rather than a randomly interrupted cast.
        for a in (self.g, self.s):
            a.ai_cooldown = 6.
            a.ai_cast_count = 8
            a.base_y = coll.support_height(a.anchor[0], 0., a.anchor[1])

    def test_take_high_ground_and_contest_live_midrise(self):
        self.setup_chase()
        starts = [a.base_y for a in (self.g, self.s)]
        peaks = list(starts)
        rises = [0., 0.]
        seen = [set(), set()]
        roofed = [False, False]
        for _ in range(300):
            prev = [a.base_y for a in (self.g, self.s)]
            self.b.advance(1/60)
            for j, a in enumerate((self.g, self.s)):
                route = getattr(a, "_duel_roof_route", None)
                if route:
                    seen[j].add(route.intent)
                    if route.phase == "climb":
                        rises[j] = max(rises[j], a.base_y - prev[j])
                        self.assertFalse(getattr(a, "_player_controlled", False))
                peaks[j] = max(peaks[j], a.base_y)
                roofed[j] |= bool(getattr(a, "_duel_roof_hold", None))
            if all(roofed):
                break
        self.assertIn("take_high_ground", seen[0])
        self.assertIn("contest", seen[1])
        self.assertTrue(all(roofed))
        for peak, rise in zip(peaks, rises):
            self.assertAlmostEqual(peak, 21.6753, places=3)
            self.assertGreater(rise, .20)
            self.assertLessEqual(rise, 14./60 + 1e-5)
        self.assertGreater(self.s._duel_roof_after, self.b.game.elapsed)

    def test_no_roof_fixture_and_player_takeover_releases_climb(self):
        self.assertIsNone(_plan(self.b.game, self.g, self.s, math.dist(self.g.anchor, self.s.anchor),
                                self.b.game.elapsed, "take_high_ground"))
        self.setup_chase()
        for _ in range(90):
            self.b.advance(1/60)
            if self.g.base_y > 3. and getattr(self.g, "_shift_mode", None) == "climb":
                break
        self.assertEqual(self.b._actor_pose(self.g), "climb")
        self.assertAlmostEqual(self.b._actor_yaw(self.g, self.s), -math.pi/2)
        self.assertTrue(self.b.apply_command({"type": "player_control", "actor_id": self.g.identifier,
                                              "active": True})["ok"])
        start = self.g.base_y
        for _ in range(10):
            self.b.advance(1/60)
        self.assertIsNone(self.g._duel_roof_route)
        self.assertEqual(self.g._shift_mode, "normal")
        self.assertLess(self.g.base_y, start)
