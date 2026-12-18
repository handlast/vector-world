"""Real player commands, visible openings and post-collapse cover on the survey map."""

import unittest
from unittest.mock import patch

import numpy as np

import boss_ai
import scene_destruction as debris
import skill_effects
import structural_support_rules
import web_fps_aim
from web_bridge import ArenaBridge


class QfrontChaseRoute(unittest.TestCase):
    def setUp(self):
        bridge = self.bridge = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(bridge.close)
        self.game = bridge.game
        self.player = bridge._duelist("gojo_satoru")
        self.target = bridge._duelist("ryomen_sukuna")
        self.player.anchor, self.target.anchor = (-12.6, -22.), (-12.6, -32.)
        self.player.base_y = self.target.base_y = 0.

    def command(self, kind, **kw):
        return self.bridge.apply_command(dict(
            type=kind, actor_id=self.player.identifier,
            view="first_person", yaw=0., pitch=0., **kw,
        ))

    def tick(self, count):
        for _ in range(count):
            self.bridge.advance(1 / 60.)

    def tap_shift(self):
        self.assertTrue(self.command("player_shift", phase="down")["ok"])
        self.tick(3)
        return self.command("player_shift", phase="up", forward=1.)

    @patch.object(boss_ai, "step_all", lambda game, dt: game.combat_feel.step_projectiles(game, dt))
    def test_real_red_and_tapped_shift_through_the_breach_before_the_slab_lands(self):
        # Stop autonomous evasion, not the chant, projectile, or rubble physics.
        self.assertTrue(self.command("player_control", active=True)["ok"])
        intact = self.tap_shift()
        self.assertTrue(intact["blocked"])
        self.assertGreater(self.player.anchor[1], -29.)
        self.assertEqual(self.command("player_attack")["reason"], "path_blocked")
        self.tick(24)
        self.assertTrue(self.command("player_control", skill_key="2", active=True)["ok"])
        events = self.game.combat_feel.projectile_events
        for _ in range(210):
            self.tick(1)
            if events:
                break
        self.assertEqual(events[0]["kind"], "red_pierce")
        start = self.player.anchor
        sweep = self.bridge._player_sweep(self.player)
        end = (start[0], start[1] - 11.5)
        # Detached but not yet displaced: no one-frame gap through visible boxes.
        self.assertLess(sweep._vector_limit(start, end), .1)
        self.tick(12)
        self.assertEqual([(e["kind"], e["target_kind"]) for e in events],
                         [("red_pierce", "terrain"), ("red_impact", "actor")])
        self.assertLess(self.target.hp, self.target.max_hp)
        self.assertEqual(sweep._vector_limit(start, end), 1.)
        crossed = self.tap_shift()
        self.assertEqual(crossed["triggered"], "ground_dash")
        # An open wall is not permission to pass through the target behind it.
        self.assertTrue(crossed["blocked"])
        self.assertAlmostEqual(self.player.anchor[1], self.target.anchor[1] + .70)
        self.assertLess(self.player.anchor[1], -30.)
        self.assertTrue(self.command("player_attack")["ok"])
        # The opening is not a permanent permission to pass through future rubble.
        self.tick(70)
        self.assertLess(sweep._vector_limit(start, end), .5)

    def test_narrow_stable_opening_survives_settling_then_resets(self):
        # Separate local erase fixture, not a second claim about Red's radius.
        sweep = self.bridge._player_sweep(self.player)
        lane = (self.player.anchor, (-12.6, -33.5))
        self.assertLess(sweep._vector_limit(*lane), .6)
        removed = debris.destroy(self.game, "erase", (-12.6, 1.2, -29.4), 1.1,
                                 strength=2., deform_ground=False)
        self.assertGreater(removed, 0)
        for _ in range(120):
            debris.update(self.game, 1 / 60.)
        self.assertEqual(sweep._vector_limit(*lane), 1.)
        self.assertFalse(self.game.debris_chunks)
        self.assertAlmostEqual(self.game.collision.rooftop_height(-12.6, -29.4, 46.), 45.9, places=2)
        debris.reset(self.game)
        self.assertLess(sweep._vector_limit(*lane), .6)

    def test_tilted_section_is_now_cover_not_just_a_visual(self):
        game, bridge = self.game, self.bridge
        self.player.anchor, self.target.anchor = (-11., -31.), (-11., -41.)
        sweep = bridge._player_sweep(self.player)
        sight = web_fps_aim.Sight((-11., 1.65, -31.), (0., 0., -1.))
        self.assertIs(web_fps_aim.trace(bridge, self.player, sight, 11.)[1], self.target)
        self.assertEqual(sweep._vector_limit(self.player.anchor, (-11., -42.)), 1.)

        # Isolate the asymmetric game-rule fixture from the Red case above.
        # The simulated cut passes explicit cell IDs into the normal scene solver.
        q = next(p for p in bridge.public_state()["survey_battle"]["parts"]
                 if p["part_id"].endswith(":557eda346632"))
        pos = game.rasterizer.positions
        ids = np.array([i for i in range(q["start"], q["stop"])
                        if game.world.entity.glyphs[i].part == "struct-bearing"])
        y = float(np.unique(np.round(pos[ids, 1], 2))[2])
        row = ids[np.abs(pos[ids, 1] - y) < .15]
        notch = row[pos[row, 2] > np.quantile(pos[row, 2], .23)]
        curve = skill_effects.SpatialCurve(((-40., y, -45.), (10., y, -45.)), (50.,), 50.)
        debris.shred_curve(game, curve, 1., strength=2., shape_hits=notch)
        self.assertEqual(game._last_structural_collapse["collapse_mode"], "tilt_topple")
        pivot = game._last_structural_collapse["tilt_info"]["pivot"]
        self.assertEqual(
            {tuple(b["tilt_pivot"]) for b in bridge._serialize_rigid_blocks() if "tilt_pivot" in b},
            {tuple(round(float(v), 3) for v in pivot)},
        )
        for _ in range(140):
            debris.update(game, 1 / 60.)
        self.assertFalse(any("tilt_pivot" in b for b in bridge._serialize_rigid_blocks()))

        landing, blocked = sweep.resolve(self.player.anchor, (-11., -42.))
        self.assertTrue(blocked)
        self.assertTrue(-39. < landing[1] < -33., landing)
        self.assertEqual(sweep._vector_limit((-15., -31.), (-15., -42.)), 1.)
        distance, target, cover = web_fps_aim.trace(bridge, self.player, sight, 11.)
        self.assertTrue(cover)
        self.assertIsNone(target)
        self.assertLess(distance, 8.)

        # Decode the *sent* box which stops that sight ray. It must be a
        # visible member of the moved heavy section, not a stale wall proxy.
        frame = bridge.vector_frame(force_full=True, include_actors=False)
        count = int(np.frombuffer(frame, "<u4", count=6)[2])
        xyz = np.frombuffer(frame, "<f4", count=count*3, offset=24).reshape(-1, 3)
        scale = np.frombuffer(frame, "<u4", count=count, offset=24+count*12) >> 24
        hits = np.flatnonzero((scale > 0) & np.all(
            np.abs(xyz - sight.point(distance)) <= bridge._vector_half_sizes[:count, None] + .001, axis=1))
        self.assertTrue(len(hits))
        block = debris.find_debris_block(game, hits[0])
        self.assertEqual(block.collapse_mode, "tilt_topple")
        self.assertTrue(block.settled)
        self.assertGreater(block.mass, structural_support_rules.LIGHT_DEBRIS_MAX_MASS)
        self.assertGreater(np.linalg.norm(xyz[hits[0]] - pos[hits[0]]), 1.)
