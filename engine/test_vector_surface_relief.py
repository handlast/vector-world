"""Real QFRONT static wall, ground and per-connection receipt contracts."""
import unittest
import numpy as np

import scene_destruction as sd
import surface_cut
import vector_surface_relief as relief
from web_bridge import ArenaBridge


class ContactScars(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.arena = ArenaBridge("shibuya_scramble", materials1024=True)
        cls.addClassCleanup(cls.arena.close)
        cls.g = cls.arena.game
        cls.v = cls.g.collision.vector_buildings
        cls.attacker = cls.arena._duelist("ryomen_sukuna")
        cls.attacker.anchor = (-17., -28.)
        cls.arena._duelist("gojo_satoru").anchor = (0., 0.)

    def setUp(self):
        sd.reset(self.g)
        self.g.combat_feel.surface_cuts.clear()

    def test_contact_glance_then_cut_same_face(self):
        g = self.g
        start, end = (-16., 1.65, -28.45), (-9., 1.65, -29.15)
        feel = g.combat_feel
        cast = lambda a, b: feel.resolve_charged_slash(g, self.attacker, "dismantle", a, b, 0.)
        first, last = (-12.6, 1.65, -22.), (-12.6, 1.65, -32.)
        active = g.rasterizer.active.copy()
        for _ in range(3):
            self.assertEqual(cast(start, end)[0], "terrain_hit")
        marks = self.arena.public_state()["surface_cuts"]
        self.assertEqual(len(marks), 1)
        self.assertEqual(marks[0]["profile"], "blade")
        self.assertFalse(g._destruction_claimed.any())
        self.assertTrue(np.array_equal(active, g.rasterizer.active))
        self.assertIsNotNone(surface_cut.first_face(self.v, first, last))
        contact = surface_cut.trace(self.v, first, last)
        direct = {i for i, _ in contact[2]}
        self.assertEqual(cast(first, last)[0], "terrain_hit")
        self.assertEqual(set(np.flatnonzero(g._destruction_claimed)), direct)
        marks = self.arena.public_state()["surface_cuts"]
        sections = [m for m in marks if m["profile"] == "section"]
        self.assertGreater(len({tuple(m["normal"]) for m in sections}), 1)
        for m in sections:
            for i, poly in m["polygons"].items():
                j = int(i)
                self.assertNotIn(j, direct)
                self.assertEqual(self.v.owner[j], self.v.owner[next(iter(direct))])
                delta = np.array(poly) - g.rasterizer.positions[j]
                self.assertTrue((np.abs(delta) <= self.v.half_sizes[j]+.01).all())
        self.assertIsNone(surface_cut.first_face(self.v, first, last))
        sd.reset(g)
        self.assertEqual(self.arena.public_state()["surface_cuts"], [])

    def test_relief_tracks_changed_terrain_and_retiring_ids(self):
        g = self.g
        for mode, shape in relief.PROFILES.items():
            sd.reset(g)
            self.assertEqual(relief.snapshot(g), [])
            self.assertTrue(sd._deform_terrain(g, mode, (0,0,0), 4., strength=1.))
            mark, = relief.snapshot(g)
            self.assertTrue(mark[3])
            self.assertEqual(mark[0], shape)
            ids = mark[-1]
            self.assertTrue((g.rasterizer.offsets[ids,1] != 0).all())
            self.assertTrue(g._terrain_env_mask[ids].all())
            g.slash_system.claimed[ids[0]] = True
            self.assertNotIn(ids[0], relief.snapshot(g)[0][-1])
            g.slash_system.claimed[ids[0]] = False
            self.assertNotIn(ids[0], relief.snapshot(g)[0][-1])

    def test_weak_wall_real_fringe_no_terrain(self):
        g = self.g
        sd.destroy(g,"blast",(-12.6,1.6,-28.5),4.,strength=.45,
                   shape="box_contact",deform_ground=False)
        row, = relief.snapshot(g)
        self.assertFalse(row[3])
        self.assertEqual(row[0],"dent")
        self.assertTrue((g._destruction_damage[row[-1]] > 0).all())
        self.assertFalse(g._destruction_claimed[row[-1]].any())
        sd.reset(g)
        self.assertEqual(relief.snapshot(g), [])

    def test_bounds_and_wire_replay(self):
        g = self.g
        for x in range(-16, 16, 2):
            sd._deform_terrain(g, "blast", (x,0.,0.), 8., strength=.5)
        snap = relief.snapshot(g)
        self.assertLessEqual(len(snap), relief.MAX_CONTACTS)
        self.assertLessEqual(sum(len(s[-1]) for s in snap), relief.MAX_VISIBLE)
        full = {"scene_id":"a","surface_relief":snap,"surface_cuts":[]}
        client = relief.SurfaceStream()
        self.assertEqual(client.encode(full.copy()), full)
        self.assertEqual(client.encode(full.copy()), {"scene_id":"a"})
        self.assertEqual(relief.SurfaceStream().encode(full.copy()),full)
        self.assertEqual(client.encode(dict(full,surface_relief=[]))["surface_relief"],[])
        switched = dict(full,scene_id="b")
        self.assertEqual(client.encode(switched.copy()), switched)
