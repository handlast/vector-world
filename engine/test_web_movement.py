import math
import unittest
from contextlib import contextmanager

import numpy as np

import web_bridge


class WebPlayerMovementTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = web_bridge.ArenaBridge("shibuya_crossing")
        cls.addClassCleanup(cls.bridge.close)

    def setUp(self):
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.sukuna = self.bridge._duelist("ryomen_sukuna")
        self.gojo.anchor, self.gojo.base_y = (-7.0, -4.0), 0.0
        # Keep the bystander clear of x=6.5 blink landings in wall-only tests.
        self.sukuna.anchor, self.sukuna.base_y = (8.5, -4.0), 0.0
        self.bridge.director.reset()

    def command(self, kind, **data):
        return self.bridge.apply_command({"type": kind, "actor_id": self.gojo.identifier, **data})

    @contextmanager
    def relocated_thin_vector(self, x, z, y=1.0, ordinal=0):
        # Use a real environment vector, displaced outside its baked cell.
        # This covers detached chunks/rubble with no coarse BoxCollider.
        game = self.bridge.game
        raster = game.rasterizer
        n = len(self.bridge._vector_solid)
        index = int(np.flatnonzero(self.bridge._vector_solid
                                   & (np.abs(raster.positions[:n, 0]) > 30))[ordinal])
        orig_offset = raster.offsets[index].copy()
        orig_active = bool(raster.active[index])
        orig_claimed = bool(game.slash_system.claimed[index])
        orig_half = self.bridge._vector_half_sizes[index].copy()
        try:
            raster.offsets[index] = np.array((x, y, z)) - raster.positions[index]
            raster.active[index] = True
            game.slash_system.claimed[index] = True
            self.bridge._vector_half_sizes[index] = 0.05
            yield index
        finally:
            raster.offsets[index] = orig_offset
            raster.active[index] = orig_active
            game.slash_system.claimed[index] = orig_claimed
            self.bridge._vector_half_sizes[index] = orig_half

    def test_both_blink_routes_stop_before_visible_shibuya_wall(self):
        # Actual midrise centered at (46, 24). Rendered facade protrudes
        # beyond the authored BoxCollider's western edge, x=38.
        start = (32.0, 24.0)
        for command in ({"type": "player_dash"}, {"type": "player_control", "dash": True}):
            with self.subTest(command=command):
                self.gojo.anchor = start
                result = self.command(command["type"], forward=1, yaw=-math.pi / 2,
                                      **{k: v for k, v in command.items() if k != "type"})
                self.assertTrue(result["ok"])
                self.assertTrue(result["blocked"])
                if command["type"] == "player_dash":
                    self.assertEqual((result["command"], result["actor"]), ("player_dash", self.gojo.identifier))
                self.assertAlmostEqual(result["pos"][0], 35.80, places=2)
                self.assertAlmostEqual(result["pos"][1], 24.0)
        # Even after the coarse collider is breached, intact face vectors
        # still block. A breach isn't a license to land inside the facade.
        collision = self.bridge.game.collision
        old_breaches = set(collision.breached_colliders)
        try:
            collision.breach_colliders_near(38, 24, 1)
            self.assertFalse(collision.blocked_3d(43.5, self.gojo.base_y, 24.0))
            self.gojo.anchor = start
            result = self.command("player_dash", forward=1, yaw=-math.pi / 2)
            self.assertTrue(result["blocked"])
            self.assertAlmostEqual(result["pos"][0], 35.80, places=2)
        finally:
            collision.breached_colliders.clear()
            collision.breached_colliders.update(old_breaches)

    def test_open_blink_direction_distance_and_glyph_offsets(self):
        actor = self.gojo
        raster = self.bridge.game.rasterizer
        idx = np.asarray(actor.glyph_indexes)
        before = raster.offsets[idx].copy()
        try:
            # Diagonal input has the same total speed with explicit camera yaw.
            result = self.command("player_dash", forward=1, strafe=1, yaw=0)
            self.assertFalse(result["blocked"])
            leg = 11.5 / math.sqrt(2)
            self.assertAlmostEqual(result["pos"][0], -7.0 + leg)
            self.assertAlmostEqual(result["pos"][1], -4.0 - leg)
            expected = np.tile((leg, 0.0, -leg), (len(idx), 1))
            np.testing.assert_allclose(raster.offsets[idx] - before, expected, atol=1e-6)
        finally:
            raster.offsets[idx] = before
        # A client without a camera yaw retains the opponent-facing dash.
        actor.anchor = (-7.0, -4.0)
        result = self.command("player_dash", forward=1)
        self.assertFalse(result["blocked"])
        self.assertAlmostEqual(result["pos"][0], 4.5)

    def test_exact_sweep_crossing_thin_relocated_vector_and_removal(self):
        self.gojo.anchor = (-5.0, -4.0)
        with self.relocated_thin_vector(0, -4) as idx:
            result = self.command("player_dash", yaw=-math.pi / 2)
            self.assertTrue(result["blocked"])
            self.assertAlmostEqual(result["pos"][0], -0.415, places=3)
            # This same exact path is clear when the vector is destroyed.
            self.bridge.game.rasterizer.active[idx] = False
            self.gojo.anchor = (-5.0, -4.0)
            result = self.command("player_dash", yaw=-math.pi / 2)
            self.assertFalse(result["blocked"])
            self.assertAlmostEqual(result["pos"][0], 6.5)

    def test_walk_slides_and_blink_can_move_away_from_an_existing_overlap(self):
        direction = {"forward": 1, "yaw": -math.pi / 2}
        with self.relocated_thin_vector(0, -4):
            self.gojo.anchor = (-0.42, -4.0)
            result = self.command("player_control", strafe=1, **direction)
            self.assertTrue(result["blocked"])
            self.assertLess(result["pos"][0], -0.38)
            self.assertAlmostEqual(result["pos"][1], -4. + 8.5 * .045 / math.sqrt(2), places=3)
            # Starting partly inside from debris landing on a stationary
            # actor must not let them blink straight through to the far side.
            self.gojo.anchor = (-0.30, -4.0)
            result = self.command("player_dash", **direction)
            self.assertTrue(result["blocked"])
            self.assertAlmostEqual(result["pos"][0], -0.30)
            with self.relocated_thin_vector(-3, -4, ordinal=1):
                result = self.command("player_dash", forward=1, yaw=math.pi / 2)
                self.assertTrue(result["blocked"])
                self.assertAlmostEqual(result["pos"][0], -2.585, places=3)

    def test_shallow_union_overlap_and_vertical_clearance(self):
        direction = {"forward": 1, "yaw": -math.pi / 2}
        # Two cubes on a seam disagree on their respective nearest
        # sides, but the union has one short exit to the west.
        with self.relocated_thin_vector(0, -4.3):
            with self.relocated_thin_vector(0, -3.7, ordinal=1):
                self.gojo.anchor = (-0.29, -4.0)
                self.assertTrue(self.command("player_dash", **direction)["blocked"])
                result = self.command("player_dash", forward=1, yaw=math.pi / 2)
                self.assertFalse(result["blocked"])
                self.assertAlmostEqual(result["pos"][0], -11.79)
        # Vertical occupancy matters: the same XZ path passes below
        # this high suspended cube and blocks at its actual level.
        with self.relocated_thin_vector(0, -4, y=20):
            self.gojo.anchor = (-5.0, -4.0)
            self.assertFalse(self.command("player_dash", **direction)["blocked"])
            self.gojo.anchor, self.gojo.base_y = (-5.0, -4.0), 19.0
            self.assertTrue(self.command("player_dash", **direction)["blocked"])
            self.assertAlmostEqual(self.gojo.anchor[0], -0.415, places=3)

    def test_metric_body_clears_210cm_but_not_180cm_lintel(self):
        for clearance, blocked in ((2.10, False), (1.80, True)):
            with self.subTest(clearance=clearance):
                with self.relocated_thin_vector(0, -4, y=clearance + 0.05):
                    self.gojo.anchor, self.gojo.base_y = (-5.0, -4.0), 0.0
                    result = self.command("player_dash", forward=1, yaw=-math.pi / 2)
                    self.assertEqual(result["blocked"], blocked)

    def test_melee_cannot_auto_lunge_or_hit_through_vector_wall(self):
        starting_hp = self.sukuna.hp
        self.command("player_control", active=True)
        sight = {"view":"first_person", "yaw":-math.pi/2, "pitch":0.}
        eye_y = self.bridge._fps_aim(self.gojo,sight).origin[1]
        for start, opponent in ((-5.0, 5.0), (-1.2, 1.2)):
            with self.subTest(start=start):
                self.gojo.anchor, self.sukuna.anchor = (start, -4.0), (opponent, -4.0)
                with self.relocated_thin_vector(0, -4, y=eye_y):
                    result = self.command("player_attack", **sight)
                    self.assertFalse(result["ok"])
                    self.assertEqual(result["reason"], "aim_miss" if start == -5.0 else "path_blocked")
                    self.assertEqual(self.sukuna.hp, starting_hp)
                    self.assertEqual(self.gojo.anchor, (start, -4.0))
                    self.assertEqual(getattr(self.gojo, "_player_combo_idx", 0), 0)
        self.gojo.anchor = (-2.0, -4.0)
        self.sukuna.anchor, self.sukuna.base_y = (2.0, -4.0), 8.0
        self.assertEqual(self.command("player_attack", **sight)["reason"], "aim_miss")
        self.assertEqual(self.gojo.anchor, (-2.0, -4.0))
        self.assertEqual(self.sukuna.hp, starting_hp)


if __name__ == "__main__":
    unittest.main()
