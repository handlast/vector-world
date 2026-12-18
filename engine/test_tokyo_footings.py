"""Procedural city foundations are both visible and hittable; no cosmetic skirt."""
import unittest

import numpy as np

import scene_destruction
from web_bridge import ArenaBridge
from web_fps_aim import Sight, _solid


class TokyoFootingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge("tokyo_10km", materials1024=True)
        cls.addClassCleanup(cls.bridge.close)
        cls.game = cls.bridge.game
        cls.raster = cls.game.rasterizer
        cls.v = cls.game.collision.vector_buildings

    def test_ground_course_connects_to_next_row_across_both_lods(self):
        tested = [0, 0]
        for box, ids in self.bridge._building_geometry:
            if box.label not in ("midrise", "skyscraper"):
                continue
            pos = self.raster.positions[ids]
            y = pos[:, 1]
            foot = (y >= .46) & (y <= 1.25)
            if not foot.any():  # Native tall cells already start from ground.
                continue
            for xyz, half in zip(pos[foot], self.v.half_sizes[ids[foot]]):
                x, yy, z = xyz
                # A true buried footing, not something suspended over the
                # rendered earth or floating just above the collision plane.
                self.assertLessEqual(float(yy - half), -.025)
                larger = (y > 1.25) & (np.abs(pos[:, 0] - x) < .01) & (np.abs(pos[:, 2] - z) < .01)
                self.assertTrue(larger.any())
                upper_bottom = float((y[larger] - self.v.half_sizes[ids[larger]]).min())
                self.assertGreaterEqual(float(yy + half), upper_bottom - .024,
                                        (float(x), float(z), yy, half, upper_bottom))
                tested[int(max(abs(x), abs(z)) > 160)] += 1
        self.assertGreater(min(tested), 300)

    def test_actual_low_aim_blocked_and_cut_can_remove_the_foundation(self):
        # This street-side tower used to have a 1.24 m gap above pavement at
        # the player's slide height, despite a nominal collidable façade.
        box, ids = self.bridge._building_geometry[0]
        z = float(box.z + box.half_depth)
        pos = self.raster.positions[ids]
        x = float(pos[(abs(pos[:, 2] - z) < .02) & (pos[:, 1] < 1.25), 0][2])
        shot = Sight((x, 1.22, z + 8.), (0., 0., -1.))
        self.assertIsNotNone(_solid(self.bridge, shot, 14.))
        self.assertGreater(scene_destruction.destroy(
            self.game, "erase", (x, 1.2, z), 4.1, strength=3.0, deform_ground=False), 0)
        vanished = ~self.raster.active[ids] | self.game._destruction_claimed[ids]
        self.assertTrue((vanished & (pos[:, 1] < 1.25)).any())
        self.assertFalse(vanished[pos[:, 1] > 15.].any())
        # Restore just as in a live arena round before other tests reuse it.
        scene_destruction.reset(self.game)
