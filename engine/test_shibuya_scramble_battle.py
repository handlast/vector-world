"""Survey → VEC1 → sweep/roof → destruction, no alternative preview physics."""
import json
import struct
import unittest

import numpy as np

import scene_destruction
import shibuya_scramble_battle as survey
import skill_effects
from web_bridge import ArenaBridge, VEC1_MAGIC


class ScrambleBattleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge(survey.SCENE, materials1024=True)
        cls.addClassCleanup(cls.bridge.close)
        cls.layout = json.loads((survey.SURVEY / 'scramble_source_layout.json').read_text(encoding='utf-8'))

    def test_batched_structural_footings_match_live_floor_queries(self):
        self.bridge.reset()
        g = self.bridge.game
        structures = g.collision.vector_buildings
        raster = g.rasterizer
        pts = np.unique(raster.positions[:, (0, 2)], axis=0)[::7]
        perturbed = pts[::5] + np.asarray([0.35, -0.21], dtype=pts.dtype)
        columns = np.concatenate([pts, perturbed, [[900, 900]]])
        def check():
            expect = [structures.floor_height(*map(float, point)) for point in columns]
            expect = [np.nan if h is None else h for h in expect]
            np.testing.assert_array_equal(structures.floor_heights_for_columns(columns), expect)
        check()
        tiles = np.unique(np.concatenate(list(structures.floor_bins.values())))
        raster.active[tiles[::8]] = False
        raster.offsets[tiles[::7], 1] += 0.19
        check()
        self.bridge.reset()

    def test_identity_and_vanilla_1024_route(self):
        b = self.bridge
        self.assertEqual(b.scene_id, survey.SCENE)
        self.assertIsNone(b._macro_streamer)
        full = b.vector_frame(force_full=True, include_actors=False)
        magic, flags, n, entries, _, _ = struct.unpack_from('<6I', full)
        self.assertEqual((magic, flags, entries), (VEC1_MAGIC, 53, n))
        payload = b.public_state()
        self.assertEqual(payload['unit_system'], 'metre')
        self.assertNotIn('survey_battle', b.public_state())
        desc = payload['survey_battle']
        self.assertEqual(len(desc['parts']), 23)
        self.assertEqual(len({p['part_id'] for p in desc['parts']}), 23)
        raw = {survey.part_id(row): row for row in self.layout['buildings']}
        slots = np.frombuffer(full, '<u4', n, offset=24+n*12) >> 24
        self.assertTrue(np.all(slots[:desc['floor_count']] == 85))
        start = desc['floor_count']
        for row in desc['parts']:
            original = raw[row['part_id']]
            self.assertEqual(original['source_key'], row['source_key'])
            reversed_part = dict(original, rings=[ring[1:]+ring[:1] for ring in original['rings']])
            self.assertEqual(survey.part_id(reversed_part), row['part_id'])
            self.assertEqual(start, row['start'])
            self.assertGreater(row['stop'], start)
            self.assertTrue(np.all(slots[start:row['stop']] == 51))
            start = row['stop']

    def test_paths_flat_and_bounds_have_support(self):
        c = self.bridge.game.collision
        self.assertEqual(c.playable_radius, 71)
        x0, z0, x1, z1 = self.bridge.game.scene_blueprint.survey_playable_bounds
        self.assertEqual((x0, z0, x1, z1), (-75., -71., 78., 75.))
        for x, z in ((x0, z0), (x1, z0), (x0, z1), (x1, z1), (76., 0.)):
            self.assertAlmostEqual(c.vector_buildings.floor_height(x, z), 0, places=5)
            self.assertFalse(c.blocked_3d(x, 150, z))
        for x, z in ((x0 - .1, 0.), (x1 + .1, 0.), (0., z0 - .1), (0., z1 + .1)):
            self.assertTrue(c.blocked_3d(x, 150, z))
        for mark in self.layout['marks']:
            a, b, d, e = np.array(mark['points'])
            for x, z in np.linspace((a+b)*.5, (d+e)*.5, 60):
                self.assertFalse(c.blocked_3d(x, 0, z), (mark['name'], x, z))
                self.assertAlmostEqual(c.support_height(x,0,z), 0, places=5)

    def test_qfront_wall_breach_drops_collision_not_remote_roof(self):
        b, g = self.bridge, self.bridge.game
        c = g.collision
        point = (-12.6, .6, -29.4)
        self.assertTrue(c.blocked_3d(*point))
        self.assertFalse(c.blocked_3d(-12.6, 0, -25))
        self.assertAlmostEqual(c.rooftop_height(34.3, -37.3, 35), 34.2, places=4)
        b.vector_frame(force_full=True, include_actors=False)
        data = b.public_state()['survey_battle']
        q = next(p for p in data['parts'] if p['part_id'].endswith(':557eda346632'))
        try:
            removed = scene_destruction.destroy(g, 'erase', point, 4, strength=2, deform_ground=False)
            self.assertGreater(removed, 10)
            self.assertFalse(c.blocked_3d(*point))
            self.assertAlmostEqual(c.rooftop_height(-12.6,-29.4,46), 45.9, places=4)
            delta = b.vector_frame(include_actors=False)
            _, flags, _, entries, _, _ = struct.unpack_from('<6I', delta)
            self.assertFalse(flags & 1)
            ids = np.frombuffer(delta, '<u4', entries, offset=24)
            self.assertTrue(np.all((ids >= q['start']) & (ids < q['stop'])))
        finally:
            b.reset()
        self.assertTrue(b.game.collision.blocked_3d(*point))

    def test_face_support_requires_unbroken_path_to_ground(self):
        b, g = self.bridge, self.bridge.game
        b.reset()
        g = b.game
        self.addCleanup(b.reset)
        c = g.collision
        description = b.public_state()["survey_battle"]
        q = next(part for part in description["parts"]
                 if part["part_id"].endswith(":7f2b5a232aed"))
        ids = np.arange(q["start"], q["stop"], dtype=np.intp)
        p = g.rasterizer.positions
        yy = p[ids, 1]
        # Remove a complete authored row, 1.2 m of real geometry. Input the
        # exact shape-hit cells, so this asserts support not range tuning.
        y = float(np.unique(yy)[3])
        seam = ids[np.abs(yy-y) < .08]
        above, below = ids[yy > y+.08], ids[yy < y-.08]
        self.assertGreater(len(above), 3000)
        # Keep a surviving, face-connected wall strip for the first hit.
        # It must be valid support regardless of how much cladding was removed.
        post, rest = seam[0:1], seam[1:]
        curve = skill_effects.SpatialCurve(((10., y, -37.), (55., y, -37.)), (75.,), 75.)

        def cut(cells):
            hit = scene_destruction.shred_curve(g, curve, .65, strength=2., shape_hits=cells)
            self.assertEqual(set(hit), set(cells.tolist()))

        self.assertAlmostEqual(c.rooftop_height(34.3, -37.3, 35), 34.2, places=4)
        cut(rest)
        self.assertFalse(g._destruction_claimed[above].any())
        self.assertAlmostEqual(c.rooftop_height(34.3, -37.3, 35), 34.2, places=4)
        cut(post)
        self.assertTrue(g._destruction_claimed[above].all())
        self.assertFalse(g._destruction_claimed[below].any())
        others = next(part for part in description["parts"] if part["part_id"] != q["part_id"])
        self.assertFalse(g._destruction_claimed[others["start"]:others["stop"]].any())
        self.assertEqual(c.rooftop_height(34.3, -37.3, 35), 0.)
        self.assertTrue(any(chunk.mode == "collapse" for chunk in g.debris_chunks))
        before_y = g.rasterizer.offsets[above, 1].copy()
        for _ in range(20):
            scene_destruction.update(g, 1/60)
        self.assertLess(float(np.median(g.rasterizer.offsets[above, 1]-before_y)), -.2)
