from types import SimpleNamespace as NS
import unittest

import numpy as np

from terrain_substrate import PATCHES_PER_FRAME, SKIN, TerrainSubstrate
from skill_scene_interactions import GroundTraces
from world_game import WorldCollision


class TerrainSubstrateTest(unittest.TestCase):
    def fixture(self, parts):
        n = len(parts)
        self.visual = TerrainSubstrate([NS(part=p) for p in parts], n)
        self.col = WorldCollision((), flat_ground=True)
        self.col.vector_buildings = NS(
            floor_far=np.zeros(n, bool), floor_outer=np.zeros(n, bool),
            half_sizes=np.ones(n), floor_bins={})
        self.raster = NS(positions=np.zeros((n, 3)), offsets=np.zeros((n, 3)),
                         active=np.ones(n, bool))
        self.game = NS(collision=self.col, rasterizer=self.raster)
        return np.arange(n, dtype=np.intp)

    def test_only_exposed_pavement_at_actual_height_and_no_resting_resend(self):
        ids = self.fixture(["road", "wall", "river-water", "path", "road"])
        self.raster.offsets[:3, 1] = 1.4  # Blue lifting only a road, not walls/lakes
        self.raster.offsets[3, 1] = -.65  # Purple lowered a live surface; no cap
        self.raster.active[4] = False
        self.visual.note(self.game, ids)
        before = self.col.support_height(0, 0, 0)
        p = self.visual.consume(self.col)
        self.assertEqual([f[0] for f in p["add"]], [0, 4])
        self.assertEqual(p["add"][0][-1], (before - SKIN,) * 4)
        self.assertEqual(self.col.support_height(0, 0, 0), before)
        self.visual.note(self.game, ids)
        self.assertIsNone(self.visual.consume(self.col))
        self.raster.offsets[0, 1] = 0
        self.raster.active[4] = True
        self.visual.note_full(self.game)
        self.assertEqual(self.visual.consume(self.col), {"add": [], "remove": [0, 4]})
        self.assertIsNone(self.visual.consume(self.col))

    def test_existing_patch_follows_local_craters_and_furrows(self):
        ids = self.fixture(["path", "path"])
        self.raster.positions[1, 0] = 18.
        self.raster.active[:] = False
        self.visual.note(self.game, ids)
        self.visual.consume(self.col)
        self.col.add_terrain_crater(0., 0., 3., 2., .2)
        before = self.col.support_height(0, 0, 0)
        self.assertAlmostEqual(before, -2.)
        tile, = self.visual.consume(self.col)["add"]
        i, _, _, _, n, heights = tile
        self.assertEqual(i, 0)
        self.assertAlmostEqual(heights[(n+1)**2//2], before-SKIN)
        self.assertIsNone(self.visual.consume(self.col))
        self.assertEqual(self.col.support_height(0, 0, 0), before)
        t = self.col.skill_ground_traces = GroundTraces()
        t.extend("purple", -3., 0., 1., 0., 1., .34)
        tile, = self.visual.consume(self.col)["add"]
        self.assertAlmostEqual(tile[-1][len(tile[-1])//2], self.col.terrain_height(0,0)-SKIN)
        t.extend("purple", 1., 0., 2., 0., 1., .34)
        self.visual.consume(self.col)
        self.assertIsNone(self.visual.consume(self.col))

    def test_bounded_initial_batch_and_full_reload_are_idempotent(self):
        ids = self.fixture(["road"] * (PATCHES_PER_FRAME*2+1))
        self.raster.offsets[:, 1] = 1
        self.visual.note(self.game, ids)
        for count in (PATCHES_PER_FRAME, PATCHES_PER_FRAME, 1):
            self.assertEqual(len(self.visual.consume(self.col)["add"]), count)
        self.visual.note_full(self.game)
        self.assertIsNone(self.visual.consume(self.col))

    def test_old_patches_cannot_starve_recent_damage_at_capacity(self):
        from unittest.mock import patch
        ids = self.fixture(["road"] * 3)
        self.raster.offsets[:, 1] = 1
        with patch("terrain_substrate.MAX_PATCHES", 2):
            self.visual.note(self.game, ids[:2])
            self.assertEqual(len(self.visual.consume(self.col)["add"]), 2)
            self.visual.note(self.game, ids[2:])
            update = self.visual.consume(self.col)
            self.assertEqual(update["remove"], [0])
            self.assertEqual([tile[0] for tile in update["add"]], [2])
            self.assertIsNone(self.visual.consume(self.col))

    def test_full_snapshot_replaces_missing_removals_and_can_be_empty(self):
        ids = self.fixture(["road"] * 3)
        self.raster.positions[:, 0] = [0., 10., 20.]
        self.raster.active[:] = False
        self.visual.note(self.game, ids)
        first = self.visual.consume(self.col, force_full=True)
        self.assertEqual(first["full"], True)
        self.assertEqual([face[0] for face in first["add"]], [0, 1, 2])

        # Client misses a removal. The next full snapshot must omit removed
        # geometry, even when no more pending deltas remain.
        self.raster.active[0] = True
        self.visual.note_full(self.game)
        self.assertEqual(self.visual.consume(self.col)["remove"], [0])
        recovered = self.visual.consume(self.col, force_full=True)
        self.assertEqual(recovered["full"], True)
        self.assertEqual(recovered["remove"], [])
        self.assertEqual(recovered["add"], first["add"][1:])

        # A queued removal beyond the per-tick geometry budget must not leak
        # back into a full snapshot.
        self.raster.active[:] = True
        self.visual.note_full(self.game)
        from unittest.mock import patch
        with patch("terrain_substrate.PATCHES_PER_FRAME", 1):
            empty = self.visual.consume(self.col, force_full=True)
        self.assertEqual(empty, {"full": True, "add": [], "remove": []})
        self.visual.consume(self.col)
        self.assertEqual(self.visual.consume(self.col, force_full=True), empty)
        self.assertIsNone(self.visual.consume(self.col))
