"""QFRONT pressure rim: VEC1, physical boxes and real skill carrier agree."""
import struct
import unittest
from dataclasses import replace
from unittest.mock import patch

import numpy as np

import impact_subcells as sub
import scene_destruction as sd
import skill_scene_interactions as skills
import surface_cut
from web_bridge import ArenaBridge


def packet(b, full=False):
    raw = b.vector_frame(force_full=full, include_actors=False)
    _, flags, n, count, _, destroyed = struct.unpack_from("<6I", raw)
    assert bool(flags & 1) == full
    ids = np.arange(n) if full else np.frombuffer(raw, "<u4", count, 24)
    start = 24 + (0 if full else 4 * count)
    xyz = np.frombuffer(raw, "<f4", count*3, start).reshape(-1, 3)
    rgba = np.frombuffer(raw, "<u4", count, start+12*count)
    mat = np.frombuffer(raw, "<u2", count, start+16*count) if flags & 12 else None
    return ids, xyz, rgba, mat, destroyed


class SurveyPressure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = ArenaBridge("shibuya_scramble", materials1024=True)
        cls.addClassCleanup(cls.b.close)
        cls.g = cls.b.game
        cls.v = cls.g.collision.vector_buildings
        cls.d = cls.g.impact_subcells
        cls.i, = np.flatnonzero(cls.d.eligible & np.all(np.abs(
            cls.g.rasterizer.positions[:cls.d.slot.size] - (-11.4, 1.78, -29.4)) < .01, axis=1))
        cls.center = cls.g.rasterizer.positions[cls.i].copy()

    def setUp(self):
        sd.reset(self.g)
        self.base = packet(self.b, True)

    def hit(self, radius, point=None, strength=1.35):
        return sd.destroy(self.g, "blast", self.center if point is None else point,
                          radius, strength=strength, shape="box_contact",
                          bound_outer=True, deform_ground=False)

    def test_one_real_bay_changes_only_inside_the_sphere(self):
        i, d, c = self.i, self.d, self.center
        self.assertEqual(self.base[2][i] >> 24, 51)
        self.assertFalse((self.base[2][d.start:] >> 24).any())
        self.assertFalse(self.g._destructible_env_mask[d.start:].any())
        self.hit(.46)
        self.assertEqual(d.used, 1)
        self.assertEqual(d.parent[0], i)
        self.assertFalse(self.g._destruction_claimed[i])
        with patch.object(self.g.vector_rule_engine, "record_rule") as record:
            ids, xyz, color, mat, destroyed = packet(self.b)
            record.assert_not_called()
        self.assertEqual(self.base[-1], destroyed)
        self.assertEqual(set(ids[ids < d.start]), {i})
        self.assertEqual(color[ids == i][0] >> 24, 0)
        self.assertEqual(self.b.vector_frame(include_actors=False), b"")
        full = packet(self.b, True)
        np.testing.assert_array_equal(full[1][ids], xyz)
        np.testing.assert_array_equal(full[2][ids], color)
        if mat is not None:
            np.testing.assert_array_equal(full[3][ids], mat)
        sl = slice(d.start, d.start+27)
        children, rgb = full[1][sl], full[2][sl]
        live = (rgb >> 24) > 0
        self.assertEqual(int(live.sum()), 20)
        self.assertTrue(np.all((rgb[live] >> 24) == 17))
        self.assertTrue(np.all((rgb[live] & 0xffffff) == (self.base[2][i] & 0xffffff)))
        self.assertTrue(np.all(full[3][sl][live] == self.base[3][i]))
        np.testing.assert_array_equal(live, np.linalg.norm(children-c, axis=1) > .46)
        self.assertEqual(len(set(map(tuple, children))), 27)
        np.testing.assert_allclose(np.abs(children-c).max(axis=0)+.2, .6, atol=2.e-6)
        self.assertAlmostEqual(27*(17*6/255)**3, (51*6/255)**3)
        for pos, solid in zip(children, live):
            self.assertEqual(self.v.blocked(pos[0], pos[1]-.05, pos[2], radius=.01, height=.1), solid)
        ray = (c + (0, 0, 2), c - (0, 0, 2))
        self.assertIsNone(surface_cut.first_face(self.v, *ray))
        self.assertIsNotNone(surface_cut.pressure_face(self.v, *ray))
        start, end = (c[0], -27.), (c[0], -31.)
        self.assertLess(self.b._player_sweep(self.b._duelist("gojo_satoru"))._vector_limit(start,end), 1.)
        self.hit(.46)
        self.assertEqual(d.used, 1)
        self.assertEqual(self.b.vector_frame(include_actors=False), b"")
        self.hit(.41, c+(.29,.27,.31))
        self.assertEqual(d.used, 1)
        self.assertLess(d.live[0].sum(), live.sum())
        self.assertFalse((d.live[0] & ~live).any())
        sd.reset(self.g)
        self.assertEqual(d.used, 0)
        restored = packet(self.b, True)
        self.assertEqual(restored[2][i] >> 24, 51)
        self.assertFalse((restored[2][d.start:] >> 24).any())
        self.assertIsNotNone(surface_cut.first_face(self.v, *ray))

    def test_miss_tangent_resistance_and_interior(self):
        self.hit(.35, self.center + (0., 0., 1.1))
        self.hit(.35, self.center + (0., 0., .94))
        self.hit(.46, strength=.02)
        self.assertEqual(self.d.used, 0)
        self.assertFalse(self.g._destruction_claimed[self.i])
        self.hit(.72)
        self.assertTrue(self.g._destruction_claimed[self.i])
        self.assertEqual(self.d.used, 0)

    def test_last_subface_detaches_only_after_the_real_attachment_is_cut(self):
        # Keep just the pane's grounded lower neighbour. A shallow central
        # opening preserves this link. Removing the bottom layer breaks it.
        g, i, c, d = self.g, self.i, self.center, self.d
        key = int(self.v.bodies[self.v.owner[i]][0])
        graph = g._structural_support_graphs[key]
        a = int(graph.ids.searchsorted(i))
        neighbours = graph.neighbors[a]
        below, = [k for k in neighbours if graph.positions[k,1] < c[1]-.8
                  and np.linalg.norm(graph.positions[k,(0,2)] - c[[0,2]]) < .1]
        isolate = graph.ids[[k for k in neighbours if k != below]]
        g._destruction_claimed[isolate] = g.slash_system.claimed[isolate] = True
        self.hit(.46)
        self.assertIn(below, graph.neighbors[a])
        self.assertFalse(g._destruction_claimed[i])
        sd.destroy(g, "blast", c-(0,.5,0), .82, strength=1.35, deform_ground=False,
                   shape="box_contact", bound_outer=True, shell_candidates=np.asarray([i]))
        self.assertNotIn(below, graph.neighbors[a])
        self.assertNotIn(a, graph.neighbors[below])
        self.assertTrue(g._destruction_claimed[i])
        self.assertIn(i, g._last_destruction_accounting["secondary_collapsed_ids"])
        self.assertEqual(g._last_destruction_accounting["direct_destroyed_count"], 0)
        # The detached shell still shows the surviving subset only.
        slot = int(d.slot[i])
        self.assertEqual(d.live[slot].sum(), 8)
        tail = slice(d.start+27*slot, d.start+27*(slot+1))
        g.rasterizer.offsets[i] = (1.,.2,.15)
        _, xyz, rgb, _, _ = packet(self.b, True)
        self.assertEqual(rgb[i] >> 24, 0)
        np.testing.assert_array_equal((rgb[tail] >> 24) > 0, d.live[slot])
        np.testing.assert_allclose(xyz[tail], c + g.rasterizer.offsets[i] + sub.OFFSETS, atol=2.e-6)
        sd.reset(g)
        self.assertIn(below, g._structural_support_graphs[key].neighbors[a])

    def test_subsequent_blade_never_claims_the_same_owner_twice(self):
        self.hit(.46)
        c = self.center
        start, end = c+(.39,.39,2.), c+(.39,.39,-2.)
        _, normal, pieces = surface_cut.trace(self.v, start, end)
        self.assertGreater(sum(i == self.i for i, _ in pieces), 1)
        ids = skills.cut_surface(self.g, "dismantle", start, end, pieces, 0., normal=normal)
        self.assertIn(self.i, ids)
        self.assertEqual(len(ids), len(set(ids)))

    def test_capacity_protects_marginal_contacts_and_never_reuses_live_rows(self):
        d, g = self.d, self.g
        panes = np.flatnonzero(d.eligible)[:sub.MAX_PARENTS+1]
        for i in panes:
            self.assertFalse(d.pressure(g, np.array([i]), g.rasterizer.positions[i], .46, True).size)
        self.assertEqual(d.used, sub.MAX_PARENTS)
        self.assertEqual(d.slot[panes[-1]], -1)
        np.testing.assert_array_equal(d.parent, panes[:-1])
        self.assertTrue((d.live.sum(axis=1) == 20).all())
        self.assertEqual(d.pressure(g, panes[-1:], g.rasterizer.positions[panes[-1]], .72, True)[0], panes[-1])


class PressureCarrier(unittest.TestCase):
    def fire(self, x):
        b = self.b = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(b.close)
        g = b.game
        self.d = g.impact_subcells
        player, target = b._duelist("gojo_satoru"), b._duelist("ryomen_sukuna")
        player.anchor, target.anchor = (x, -22.), (x, -32.)
        player.base_y = target.base_y = 0.
        ack = b.apply_command(dict(type="player_control", skill_key="2",
                                    actor_id=player.identifier, active=True, view="first_person",
                                    yaw=0., pitch=0.))
        self.assertTrue(ack["ok"], ack)
        b.director._release_chant(b, b.director.active_chant)
        for _ in range(50):
            g.combat_feel.step_projectiles(g, 1/60.)
            if not g.combat_feel.projectiles:
                break
        self.assertFalse(g.combat_feel.projectiles)
        self.events = list(g.combat_feel.projectile_events)
        self.damage = target.max_hp - target.hp

    def test_scale_down_pressure_leaves_remaining_shield_no_body_hit(self):
        with patch.dict(skills.RULES, pressure=replace(skills.RULES["pressure"], radius=.64)):
            self.fire(-11.4)
        self.assertGreater(self.d.used, 0)
        self.assertEqual(self.damage, 0.)
        self.assertEqual([(e["kind"], e["target_kind"]) for e in self.events], [("red_impact","terrain")])

    def test_live_pressure_shot_and_rim_at_qfront(self):
        self.fire(-12.6)
        self.assertEqual(self.damage, 44.)
        self.assertEqual([(e["kind"], e["target_kind"]) for e in self.events],
                         [("red_pierce","terrain"),("red_impact","actor")])
        self.assertGreater(self.d.used, 0)
        self.assertLessEqual(self.d.used, sub.PER_CONTACT)
        delta = self.b.game.rasterizer.positions[self.d.parent[:self.d.used],None] + sub.OFFSETS - self.events[0]["point"]
        np.testing.assert_array_equal(np.linalg.norm(delta, axis=2)>6.8, self.d.live[:self.d.used])
