"""Web integration checks for the optional Shibuya viaduct."""
import struct
import unittest

import numpy as np

from boss_ai import _step_vertical_physics
from vector_viaduct import DECK_TOP, approach, sample_width
from web_bridge import ArenaBridge, ENV_MAX_SCALE, VEC1_MAGIC


class VectorViaductTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge("shibuya_crossing")
        cls.game = cls.bridge.game

    @classmethod
    def tearDownClass(cls):
        cls.bridge.close()

    def fighters(self):
        return [next(a for a in self.game.roster.actors.values() if a.preset == preset)
                for preset in ("gojo_satoru", "ryomen_sukuna")]

    def place(self, actor, x, z, feet):
        actor.anchor = (x, z)
        actor.base_y = self.game.collision.support_height(x, feet, z)
        actor._jump_vy = 0.

    def walk(self, actor, dx, dz, steps):
        for _ in range(steps):
            self.bridge._move_player(actor, dx, dz, slide=True)
            _step_vertical_physics(self.game, actor, 1 / 60)

    def test_vector_payload_samples_are_the_collider_samples(self):
        packet = self.bridge.vector_frame(include_actors=False, force_full=True)
        magic, flags, count, delta_count, actors, _ = struct.unpack_from("<6I", packet)
        self.assertEqual((magic, flags, delta_count, actors), (VEC1_MAGIC, 1, count, 0))
        pos = np.frombuffer(packet, "<f4", count=count*3, offset=24).reshape((-1, 3))
        width_byte = np.frombuffer(packet, "<u4", count=count, offset=24 + count*12) >> 24
        vector_buildings = self.game.collision.vector_buildings
        part_kinds = set()
        for box, indexes in self.bridge._building_geometry:
            if box.label != "viaduct":
                continue
            self.assertTrue(vector_buildings.solid[indexes].all())
            np.testing.assert_array_equal(pos[indexes], self.game.rasterizer.positions[indexes])
            np.testing.assert_allclose(
                width_byte[indexes] * ENV_MAX_SCALE / 510,
                vector_buildings.half_sizes[indexes],
            )
            for i in indexes:
                part = self.game.world.entity.glyphs[i].part
                part_kinds.add(part.split(":")[0])
                if sample_width(part) is not None:
                    self.assertAlmostEqual(sample_width(part), width_byte[i] * ENV_MAX_SCALE / 255)
        self.assertEqual(part_kinds, {
            "concrete-viaduct-deck", "concrete-viaduct-pier", "concrete-viaduct-approach",
            "steel-viaduct-rail", "steel-viaduct-brace",
        })
        self.assertNotIn("viaduct", {b["kind"] for b in self.bridge._serialize_buildings()})

    def test_underpass_clear_but_concrete_pier_blocks(self):
        for actor in self.fighters():
            with self.subTest(actor=actor.preset):
                self.place(actor, 32., 64., .5)
                street = actor.base_y
                self.walk(actor, 0., .325, 56)
                self.assertGreater(actor.anchor[1], 81.)
                self.assertAlmostEqual(actor.base_y, street, places=3)
                self.place(actor, 17., 64., .5)
                self.walk(actor, 0., .325, 56)
                self.assertLess(actor.anchor[1], 70.)

    def test_stairs_reach_deck_and_an_unguarded_edge_falls(self):
        bottom_x = next(reversed(list(approach(17., 72.))))[0]
        for actor in self.fighters():
            with self.subTest(actor=actor.preset):
                self.place(actor, bottom_x - 2, 72., .5)
                self.walk(actor, .325, 0., 300)
                self.assertGreater(actor.anchor[0], 27.)
                self.assertAlmostEqual(actor.base_y, DECK_TOP, places=4)
                self.place(actor, -30., 72., 10.)
                elevated = actor.base_y
                self.assertGreater(elevated, 8.)
                self.walk(actor, 0., .325, 54)
                self.assertGreater(actor.anchor[1], 84.)
                self.walk(actor, 0., 0., 20)
                self.assertLess(actor.base_y, 2.)

    def test_visible_local_destruction_removes_deck_support(self):
        from scene_destruction import destroy

        raster = self.game.rasterizer
        center = (35.3, DECK_TOP - 1.84, 72.)
        self.assertAlmostEqual(self.game.collision.support_height(center[0], DECK_TOP, center[2]),
                               DECK_TOP, places=4)
        self.bridge.vector_frame(include_actors=False, force_full=True)
        changed = destroy(self.game, "erase", center, 1.9, strength=1.5, deform_ground=False,
                          check_collapse=False)
        self.assertGreater(changed, 0)
        packet = self.bridge.vector_frame(include_actors=False)
        _, flags, _, count, _, _ = struct.unpack_from("<6I", packet)
        self.assertEqual(flags, 0)
        changed_indexes = np.frombuffer(packet, "<u4", count=count, offset=24)
        deck_idx = next(i for i in changed_indexes if
                        self.game.world.entity.glyphs[i].part == "concrete-viaduct-deck"
                        and abs(raster.positions[i, 2] - center[2]) < .1)
        self.assertFalse(raster.active[deck_idx])
        self.assertLess(self.game.collision.support_height(center[0], DECK_TOP, center[2]), 2.)
        self.assertAlmostEqual(self.game.collision.support_height(43., DECK_TOP, center[2]),
                               DECK_TOP, places=4)
