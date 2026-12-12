"""Compare ordered JIT steps with the Python reference, including settlement."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

import numpy as np

import debris_batch
import scene_destruction as sd


def fixture():
    objects = []
    for i in range(8):
        count = 1 + (i % 4)
        pts = np.zeros((count, 3), np.float32)
        pts[:, 0] = np.arange(count) - (count - 1) * .5
        center = np.array([i * 6, 4. + i, 2.], np.float32)
        velocity = np.array([.2, -1.5, .1], np.float32)
        spin = np.array([0., .3, .1] if i in (0, 2, 6) else [0., 0., 0.], np.float32)
        objects.append(sd.RigidBlock(np.arange(4*i, 4*i+count), pts+center, pts, center,
                                    velocity, spin, .5))
    field = NS(solid=np.ones(32, bool), half_sizes=np.full(32, .5, np.float32),
               floor_height=lambda x, z: 0.)
    raster = NS(positions=np.zeros((32, 3), np.float32), offsets=np.zeros((32, 3), np.float32),
                active=np.ones(32, bool))
    for blk in objects:
        raster.positions[blk.indices] = blk.base_positions
    chunk = sd.DebrisChunk(np.concatenate([b.indices for b in objects]), objects, 3., "shred", (0,0,0))
    return NS(rasterizer=raster, collision=NS(vector_buildings=field), _destruction_ready=True,
              _destruction_claimed=np.ones(32, bool), _settled_debris={}, destruction_waves=[],
              debris_chunks=[chunk], ground_height=lambda x, z: 0.)


class BatchTests(unittest.TestCase):
    def test_motion_and_settlement(self):
        if not debris_batch.warmup():
            self.skipTest("JIT disabled or unavailable")
        reference, candidate = fixture(), fixture()
        chunk = candidate.debris_chunks[0]
        for step in range(135):
            with patch.object(debris_batch, "READY", False):
                sd.update(reference, 1/60)
            sd.update(candidate, 1/60)
            if step == 0:
                self.assertTrue(np.shares_memory(chunk.blocks[0].centroid, chunk._batch.arrays[0]))
            np.testing.assert_allclose(reference.rasterizer.offsets, candidate.rasterizer.offsets,
                                       atol=2e-5, err_msg=f"step {step}")
            self.assertEqual(reference._settled_debris.keys(), candidate._settled_debris.keys())
        self.assertEqual(len(candidate._settled_debris), 8)

    def test_cached_cell_tracks_add_remove(self):
        game = fixture()
        support = sd._structural_index(game)
        cache = support.batch_contacts = debris_batch.Contacts()
        block = game.debris_chunks[0].blocks[0]
        key = (0, 0)
        slot = debris_batch._slot(*key, debris_batch._CELLS)
        cache.load(support, 2, *key)
        self.assertEqual(cache.keys[slot, 2], 0)
        support.add(block)
        self.assertNotEqual(cache.keys[slot, 0], 0)
        cache.load(support, 2, *key)
        self.assertEqual(cache.keys[slot, 2], 1)
        support.remove(block)
        self.assertNotEqual(cache.keys[slot, 0], 0)
