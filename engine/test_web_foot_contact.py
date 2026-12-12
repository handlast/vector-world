"""Web wire coordinates are the feet; urban terrain assertions read VEC1 boxes."""
import struct
import unittest

import numpy as np

import boss_ai
import scene_destruction
import web_bridge


class VectorFootContactTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = web_bridge.ArenaBridge("shinjuku_ruins")
        cls.addClassCleanup(cls.bridge.close)

    def setUp(self):
        self.game = self.bridge.game
        self.actor = self.bridge._duelist("gojo_satoru")
        self.actor._jump_vy = 0.0
        self.col = self.game.collision
        self.vec = self.col.vector_buildings

    def flat_top_on_wire(self, x, z):
        packet = self.bridge.vector_frame(force_full=True, include_actors=False)
        _, _, n, _, _, _ = struct.unpack_from("<6I", packet)
        p = np.frombuffer(packet, "<f4", 3*n, 24).reshape(-1, 3)
        half = (np.frombuffer(packet, "<u4", n, 24+12*n) >> 24) * (web_bridge.ENV_MAX_SCALE/510)
        road = np.array([g.part in ("road", "path") for g in self.game.world.entity.glyphs[:n]])
        outer = road & (np.maximum(abs(p[:,0]), abs(p[:,2])) > 42)
        xz_half = np.where(outer, 3.902 / 2, half)  # streamed city outer-grid shader
        at = road & (half > 0) & (abs(x-p[:,0]) <= xz_half) & (abs(z-p[:,2]) <= xz_half)
        top = p[:,1] + half * np.where(outer | ((p[:,1] > -.35) & (p[:,1] < .45)), .28, 1)
        return top[at].max()

    def settle(self, n=1):
        for _ in range(n):
            boss_ai._step_vertical_physics(self.game, self.actor, 1/60)

    def test_floor_follows_raster_not_zero_in_normal_opening_and_in_live_trench(self):
        x, z = self.actor.anchor = (-7., -4.)
        road_y = self.flat_top_on_wire(x,z)
        self.assertGreater(road_y, .32)
        self.actor.base_y = 0
        self.settle()
        self.assertAlmostEqual(self.actor.base_y, road_y, places=5)
        self.assertAlmostEqual(next(a for a in self.bridge._serialize_actors() if a['id']==self.actor.identifier)['pos'][1],road_y,places=3)
        # Real live ground deformation modifies raster offsets, not a test-only heightfield.
        scene_destruction._deform_terrain(self.game, 'shred', (x,0,z), 11, strength=2.0, slash_normal=(1,0,0))
        try:
            trench_y = self.flat_top_on_wire(x,z)
            self.assertLess(trench_y,0)
            self.settle(80)
            self.assertAlmostEqual(self.actor.base_y,trench_y,places=5)
        finally:
            scene_destruction.reset(self.game)

    def test_step_up_and_walk_off_vector_ground_into_lower_tile(self):
        # Real pathway tiles sit slightly above street glyphs in the same scene.
        self.actor.anchor = (10,18)
        self.actor.base_y = self.col.support_height(10,0,18)
        self.actor.anchor = (18,18)
        self.settle()
        self.assertAlmostEqual(self.actor.base_y,self.flat_top_on_wire(18,18),places=5)
        high = self.actor.base_y
        self.actor.anchor = (10,18)
        self.settle()
        self.assertLess(self.actor.base_y,high)
        self.settle(50)
        self.assertAlmostEqual(self.actor.base_y,self.flat_top_on_wire(10,18),places=5)

    def test_intact_roof_takes_weight_but_actual_erased_opening_drops_to_street(self):
        box, ids = next((c, idx) for c,idx in self.bridge._building_geometry
                        if c.half_width > 5 and c.half_depth > 5)
        x,z = self.actor.anchor = (box.x,box.z)
        self.actor.base_y = box.height+2
        self.settle(45)
        roof=self.actor.base_y
        self.assertGreater(roof,box.height)
        self.assertGreater(scene_destruction.destroy(self.game,'erase',(x,box.height,z),5.5,
                              strength=2,deform_ground=False,check_collapse=False),0)
        try:
            self.settle()
            self.assertLess(self.actor.base_y,roof)
            self.settle(200)
            self.assertAlmostEqual(self.actor.base_y,self.flat_top_on_wire(x,z),places=4)
        finally:
            scene_destruction.reset(self.game)
