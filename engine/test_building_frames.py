"""An intact and damaged surveyed building uses the same local frame."""
import unittest

import numpy as np

import building_frames
import impact_subcells as sub
import scene_destruction as sd
import skill_effects
import surface_cut
import web_fps_aim as aim
from web_bridge import ArenaBridge

PART = "shibuya2025-layout-v1:30d0dffc9e52"
A, B = np.array([20.37, 1.6, 61.98]), np.array([38.41, 1.6, 59.26])
U = (B-A)/np.linalg.norm(B-A)
OUT = np.array([U[2], 0., -U[0]])


class StationFrame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = ArenaBridge("shibuya_scramble", materials1024=True)
        cls.addClassCleanup(cls.b.close)

    def setUp(self):
        self.g = g = self.b.game
        sd.reset(g)
        self.v = g.collision.vector_buildings
        self.graph = next(t for t in g._structural_support_graphs.values() if t.part_id == PART)
        self.b.vector_frame(force_full=True, include_actors=False)
        self.manifest = self.b.public_state()["building_frames"]
        self.basis = np.array(self.manifest["bases"][1]).reshape(3, 3)

    def test_survey_plane_sweep_aim_and_shallow_cut_agree(self):
        sweep = self.b._player_sweep(self.b._duelist("gojo_satoru"))
        stops = []
        for p in np.linspace(A, B, 57)[3:-3]:
            start, end = p + 3*OUT, p - 2*OUT
            t = surface_cut.first_face(self.v, start, end)[0]
            np.testing.assert_allclose(start + t*(end-start), p, atol=7.e-6)
            self.assertAlmostEqual(aim._solid(self.b, aim.Sight(tuple(start), tuple(-OUT)), 5.), 3., places=4)
            stops.append(3. - 5.*sweep._vector_limit(start[::2], end[::2]))
        self.assertLess(np.ptp(stops), .00002)
        shift = OUT[::2] * (max(stops)+.001)
        self.assertEqual(sweep._vector_limit(A[::2]+shift, B[::2]+shift), 1.)
        p = (A+B)/2
        point, normal, polygons = surface_cut.trace(self.v, p+OUT, p-OUT)
        np.testing.assert_allclose(point, p, atol=1e-5)
        np.testing.assert_allclose(normal, OUT, atol=1e-6)
        self.assertGreater(len(polygons), 1)
        for _, verts in polygons:
            np.testing.assert_allclose((verts-p) @ OUT, .016, atol=1e-5)
        pressure, _ = surface_cut.pressure_face(self.v, p+OUT, p-OUT)
        self.assertAlmostEqual((pressure-p) @ OUT, .35*sum(abs(OUT)), places=4)

    def test_live_subcells_and_reset_share_sparse_frame_ranges(self):
        g, detail = self.g, self.g.impact_subcells
        i, = np.flatnonzero(detail.eligible & (np.linalg.norm(
            g.rasterizer.positions[:len(detail.slot)] - [27.7955,1.7556,61.4672], axis=1)<.002))
        p = g.rasterizer.positions[i].copy()
        self.assertNotIn("building_frames", self.b.public_state())
        sd.destroy(g, "blast", p, .46, strength=1.35, shape="box_contact",
                   bound_outer=True, deform_ground=False)
        self.assertEqual(detail.used, 1)
        self.assertEqual(detail.live[0].sum(), 20)
        self.assertIsNone(surface_cut.first_face(self.v, p + OUT, p - OUT))
        self.assertIsNotNone(surface_cut.pressure_face(self.v, p + OUT, p - OUT))
        raw = self.b.vector_frame(include_actors=False)
        count = int(np.frombuffer(raw, "<u4", 1, 12)[0])
        ids = np.frombuffer(raw, "<u4", count, 24)
        xyz = np.frombuffer(raw, "<f4", count*3, 24+4*count).reshape(-1, 3)
        rows = ids >= detail.start
        offsets = (xyz[rows]-p) @ self.basis.T
        np.testing.assert_allclose(offsets, sub.OFFSETS[ids[rows]-detail.start], atol=6e-6)
        self.assertEqual(self.b.public_state()["building_frames"]["children"],
                         [[detail.start, detail.start+27, 1]])
        self.assertNotIn("building_frames", self.b.public_state())
        for child, live in zip(p + sub.OFFSETS @ self.basis, detail.live[0]):
            x,y,z = child
            self.assertEqual(self.v.blocked(x,y-.04,z,radius=.01,height=.08), live)
        sd.reset(g)
        self.assertEqual(self.b.public_state()["building_frames"]["children"], [])
        self.assertIsNotNone(surface_cut.first_face(self.v, p + OUT, p - OUT))

    def test_intact_graph_and_lower_band_release(self):
        graph = self.graph
        live, _ = graph.evaluate_support(np.ones(len(graph.ids), dtype=bool))
        self.assertTrue(live.all())
        self.assertLessEqual(max(map(len, graph.neighbors)), 6)
        y = graph.positions[:,1]
        seam = graph.ids[abs(y-1.7556)<.01]
        curve = skill_effects.SpatialCurve((tuple(A),tuple(B)),(18.,),18.)
        sd.shred_curve(self.g, curve, .6, strength=2., shape_hits=seam)
        self.assertTrue(self.g._destruction_claimed[graph.ids[y>2.]].all())
        self.assertFalse(self.g._destruction_claimed[graph.ids[y<1.]].any())

    def test_rigid_basis_and_non_rectangular_rejection(self):
        basis = building_frames.rigid_basis((.4,.5,.7), (.1,1.,.1))
        np.testing.assert_allclose(basis @ basis.T, np.eye(3), atol=1e-9)
        self.assertAlmostEqual(np.linalg.det(basis), 1.)
        with self.assertRaises(ValueError):
            building_frames.rectangle_lattice([[(0,0),(10,0),(9,8),(0,8)]], 1.2)


class LiveBreach(unittest.TestCase):
    def test_real_pressure_shot_opens_a_body_route_not_the_whole_building(self):
        b = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(b.close)
        g = b.game
        player, target = b._duelist("gojo_satoru"), b._duelist("ryomen_sukuna")
        player.anchor, target.anchor = (26.82,55.), (28.77,67.9)
        player.base_y = target.base_y = 0.
        sweep = b._player_sweep(player)

        def blocked(offset):
            p = np.array([27.773,60.461]) + offset * U[::2]
            start, end = tuple(p + OUT[::2]*2), tuple(p - OUT[::2]*2)
            landing, stopped = sweep.resolve(start, end, allow_push=False)
            if not stopped:
                np.testing.assert_allclose(landing, end)
            return stopped

        self.assertTrue(blocked(0.))
        ack = b.apply_live_command(dict(type="player_control", skill_key="2",
                                   actor_id=player.identifier, active=True, view="first_person",
                                   yaw=3.274192653589793, pitch=-.04))
        self.assertTrue(ack["ok"], ack)
        b.director._release_chant(b, b.director.active_chant)
        for _ in range(15):
            g.combat_feel.step_projectiles(g, 1/60.)
            if g.combat_feel.projectile_events:
                break
        self.assertEqual(g.combat_feel.projectile_events[0]["kind"], "red_pierce")
        self.assertGreater(g.impact_subcells.used, 0)
        for _ in range(15):
            sd.update(g, 1/60.)
        self.assertFalse(blocked(0.))
        self.assertTrue(blocked(8.))
