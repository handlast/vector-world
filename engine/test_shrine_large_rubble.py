"""District Shrine must keep cutting when a collapsed owner exceeds one pulse."""
import struct
import unittest

import numpy as np

import scene_destruction as sd
from shrine_vector_field import ShrineVectorField
from web_bridge import ArenaBridge


class ShrineLargeRubbleTest(unittest.TestCase):
    def test_full_shibuya_cast_reaches_large_settled_buildings(self):
        bridge = ArenaBridge("shibuya_scramble")
        self.addCleanup(bridge.close)
        game = bridge.game
        owner = bridge._duelist("ryomen_sukuna")
        owner.anchor, owner.base_y = (0., -4.), 0.
        cast = bridge.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})
        self.assertTrue(cast["ok"])
        dom = game.domain_manager.active[owner.identifier]
        n_env = bridge._vector_env_count
        raster = game.rasterizer
        structure = game._destructible_env_mask[:n_env]
        dist = np.linalg.norm(raster.positions[:n_env] - dom.center, axis=1)
        nearby = structure & raster.active[:n_env] & (dist < 42.)
        terrain = game._terrain_env_mask[:n_env] & raster.active[:n_env]
        self.assertGreater(nearby.sum(), 1800)
        self.assertGreater(terrain.sum(), 0)
        for _ in range(19):
            game.elapsed += .65
            game.domain_manager.update(game, .65)
            for _ in range(39):
                sd.update(game, 1. / 60.)
        self.assertEqual(dom.last_environment_cut["pulse"], 19)
        self.assertFalse(raster.active[:n_env][nearby].any())
        self.assertTrue(raster.active[:n_env][terrain].all())
        frame = bridge.vector_frame(force_full=True, include_actors=False)
        _, _, n, entries, _, _ = struct.unpack_from("<6I", frame)
        self.assertEqual(n, entries)
        scale = np.frombuffer(frame, "<u4", n, 24+12*n) >> 24
        self.assertTrue((scale[:n_env][nearby] == 0).all())

    def test_oversized_settled_body_respects_barrier_then_advances_one_budget(self):
        bridge = ArenaBridge("shibuya_scramble")
        self.addCleanup(bridge.close)
        g = bridge.game
        center = (0., 1.5, -4.)
        field = ShrineVectorField(center, 200.)
        v = g.collision.vector_buildings
        r = g.rasterizer
        budget = 4 * sd.MAX_INDICES_PER_CAST
        ids = next(body for body in v.bodies if len(body) > budget + 2)[:budget+2]
        points = r.positions[ids] + r.offsets[ids]
        self.assertTrue(field.inside(points).all())
        centroid = points.mean(axis=0)
        blk = sd.RigidBlock(ids, r.positions[ids], points-centroid, centroid,
                            np.zeros(3), np.zeros(3), 1.)
        g._destruction_claimed[ids] = True
        sd._settle_block(g, blk, sd._ground_height_fn(g))

        def recut(exclude):
            field.begin(exclude)
            return sd._process_existing_debris_interaction(
                g, "shred", field.center, field.radius, 1.55, field)

        self.assertEqual(recut([(points[0], .1)]), 0)
        self.assertTrue(r.active[ids].all())
        self.assertEqual(recut([]), budget)
        self.assertEqual(field.pulverized, budget)
        self.assertFalse(r.active[ids[:budget]].any())
        tail = ids[budget:]
        replacement = g._settled_debris[int(tail[0])]
        np.testing.assert_array_equal(replacement.indices, tail)
        np.testing.assert_allclose(replacement.centroid+replacement.local_pts,
                                   points[budget:], atol=.0001)
        self.assertTrue(r.active[tail].all())
        self.assertEqual(recut([]), 2)
        self.assertFalse(g._settled_debris)
        self.assertFalse(r.active[ids].any())

    def test_settled_fragment_across_shrine_rim_only_loses_in_range_samples(self):
        bridge = ArenaBridge("shibuya_scramble")
        self.addCleanup(bridge.close)
        g = bridge.game
        r = g.rasterizer
        v = g.collision.vector_buildings
        field = ShrineVectorField((0., 1.5, -4.), 200.)
        ids = next(body for body in v.bodies if len(body) > 50)[:4]
        points = np.array([[199., 1.5, -4.], [201., 1.5, -4.],
                           [198., 1.5, -4.], [202., 1.5, -4.]], dtype=np.float32)
        r.offsets[ids] = points-r.positions[ids]
        centroid = points.mean(axis=0)
        blk = sd.RigidBlock(ids, r.positions[ids].copy(), points-centroid, centroid,
                            np.zeros(3), np.zeros(3), 1.)
        g._destruction_claimed[ids] = True
        sd._settle_block(g, blk, sd._ground_height_fn(g))

        def recut(excluded):
            field.begin(excluded)
            return sd._process_existing_debris_interaction(
                g, "shred", field.center, field.radius, 1.55, field)

        self.assertEqual(recut([(points[0], .3)]), 0)
        self.assertEqual(recut([]), 2)
        self.assertEqual(field.pulverized, 2)
        np.testing.assert_array_equal(r.active[ids], [False, True, False, True])
        retained = g._settled_debris[int(ids[1])]
        np.testing.assert_array_equal(retained.indices, ids[[1, 3]])
        np.testing.assert_allclose(retained.centroid + retained.local_pts, points[[1, 3]])
        self.assertEqual(recut([]), 0)

    def test_tokyo_eliminates_isolated_bonds_but_not_beyond_the_radius(self):
        bridge = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(bridge.close)
        game = bridge.game
        owner = bridge._duelist("ryomen_sukuna")
        owner.anchor, owner.base_y = (0., -4.), 0.
        self.assertTrue(bridge.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})["ok"])
        dom = game.domain_manager.active[owner.identifier]
        raster = game.rasterizer
        n = bridge._vector_env_count
        ds = np.linalg.norm(raster.positions[:n]-dom.center, axis=1)
        outside = (ds > 225.) & raster.active[:n] & game._destructible_env_mask[:n]
        self.assertGreater(outside.sum(), 1000)
        bonds = game._bonded_mask[:n] & (ds < 150.) & raster.active[:n]
        self.assertGreater(bonds.sum(), 0)
        for _ in range(19):
            game.elapsed += .65
            game.domain_manager.update(game, .65)
            for _ in range(39):
                sd.update(game, 1./60.)
        self.assertFalse(raster.active[:n][bonds].any())
        self.assertTrue(raster.active[:n][outside].all())
        dist = np.linalg.norm(raster.positions[:n]+raster.offsets[:n]-dom.center, axis=1)
        inside = game._destructible_env_mask[:n] & (dist < 200.)
        live = inside & raster.active[:n]
        # Parking is wall-clock budgeted. A few already-moving cells can
        # cross back into the rim after the last legal pulse; no large slabs
        # or standing inner structures may survive the fixture.
        self.assertLess(int(live.sum()), 32)
        self.assertTrue((dist[live] >= 175.).all())
        self.assertTrue(game._destruction_claimed[:n][live].all())
        frame = bridge.vector_frame(force_full=True, include_actors=False)
        _, _, count, _, _, _ = struct.unpack_from("<6I", frame)
        scale = (np.frombuffer(frame, "<u4", count, 24+12*count) >> 24)[:n]
        self.assertTrue((scale[inside & ~live] == 0).all())
        self.assertTrue((scale[outside] > 0).all())
