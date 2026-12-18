"""Wide field: reveal only real, still attached cut lips."""
from types import SimpleNamespace as NS
import unittest

import numpy as np

import shrine_facade_rims as rims
from shrine_vector_field import ShrineVectorField
from surface_cut import visible_marks


class ShrineFacadeTests(unittest.TestCase):
    def setUp(self):
        positions = np.array([(x, y, -10.) for y in (.5, 1.5) for x in range(-2, 3)], np.float32)
        raster = NS(positions=positions, offsets=positions*0, active=np.ones(10, bool))
        self.hits = np.arange(5)
        self.field = ShrineVectorField((0, 0, 0), 200)
        self.game = NS(rasterizer=raster, slash_system=NS(claimed=np.arange(10) < 5),
                       combat_feel=NS(surface_cuts=[], _projectile_event_seq=0))
        self.vectors = NS(game=self.game, owner=np.zeros(10, int), bodies=[np.arange(10)],
                          half_sizes=np.full(10, .5), half_max=.5)
        self.game.collision = NS(vector_buildings=self.vectors)

    def marks(self):
        return visible_marks(self.game.combat_feel.surface_cuts, self.game)

    def test_lip_runs_across_cells_but_not_the_cancelled_volume(self):
        self.field.begin([((0., 1.1, -9.49), .15)])
        rims.record_rims(self.game, self.field, self.hits)
        mark, = self.marks()
        self.assertEqual(mark["normal"], [0., 0., 1.])
        p = mark["polygons"]
        self.assertEqual(list(p), ["5", "6", "8", "9"])
        self.assertEqual(p["5"][1], p["6"][0])
        self.assertEqual(p["5"][0], [-2.5, 1., -9.491])
        self.game.slash_system.claimed[6] = True
        self.game.rasterizer.active[8] = False
        self.assertEqual(list(self.marks()[0]["polygons"]), ["5", "9"])

    def test_no_paint_on_miss_empty_space_separate_owner_or_standard_field(self):
        for field, hits in ((self.field, self.hits[:0]), (self.field, self.hits[::2]),
                            (ShrineVectorField((0, 0, 0), 42), self.hits),
                            (ShrineVectorField((0, 0, 150), 100), self.hits)):
            rims.record_rims(self.game, field, hits)
            self.assertEqual(self.marks(), [])
        self.vectors.bodies[0] = self.hits
        rims.record_rims(self.game, self.field, self.hits)
        self.assertEqual(self.marks(), [])

    def test_real_tokyo_command_marks_only_live_cells_over_a_real_cut(self):
        from web_bridge import ArenaBridge
        b = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(b.close)
        game = b.game
        actor = b._duelist("ryomen_sukuna")
        actor.anchor, actor.base_y = (0., -4.), 0.
        b.vector_frame(force_full=True)
        self.assertTrue(b.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})["ok"])
        game.elapsed += .65
        game.domain_manager.update(game, .65)
        marks = [m for m in b.public_state()["surface_cuts"] if m["profile"] == "shrine_rim"]
        self.assertTrue(marks)
        self.assertLessEqual(sum(len(m["polygons"]) for m in marks), rims.MAX_PIECES)
        vectors = game.collision.vector_buildings
        xyz = game.rasterizer.positions
        for mark in marks:
            for key, poly in mark["polygons"].items():
                j = int(key)
                self.assertFalse(game.slash_system.claimed[j])
                self.assertTrue(np.all(abs(np.asarray(poly)-xyz[j]) <= vectors.half_sizes[j]+.01))
                body = vectors.bodies[vectors.owner[j]]
                delta = xyz[j]-xyz[body]
                self.assertTrue(np.any(game._destruction_claimed[body] &
                                       (delta[:, 0] == 0) & (delta[:, 2] == 0) &
                                       (delta[:, 1] > 0) &
                                       (delta[:, 1] <= vectors.half_sizes[body]+vectors.half_sizes[j]+.001)))
