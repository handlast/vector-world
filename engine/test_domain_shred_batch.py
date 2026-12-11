"""The domain moves real environment vectors, not one effect object per strike."""
import math
import unittest

import numpy as np

import scene_destruction
import web_bridge
from domain_shred_batch import ShrineCutBatch


class DomainShredBatchTest(unittest.TestCase):
    def setUp(self):
        self.b = web_bridge.ArenaBridge("shibuya_crossing")
        self.addCleanup(self.b.close)
        self.g = self.b.game
        self.actor = self.b._duelist("ryomen_sukuna")
        self.b.apply_command({"type":"set_replay_dummy","active":True})
        scene_destruction._ensure_state(self.g)

    def test_one_second_cast_uses_real_vectors(self):
        domain=self.g.domain_manager.expand(self.g,self.actor)
        self.assertIsNotNone(domain)
        domain.fuga_detonated=True  # Isolate Shrine from the follow-on blast.
        before=self.g._destruction_claimed.copy()
        self.b.vector_frame(force_full=True,include_actors=False)
        for _ in range(60):
            self.b.advance(1/60)
        batch=domain.shred_batch
        self.assertEqual(batch.scheduled,1000)
        self.assertEqual(batch.applied,1000)
        self.assertGreater(batch.detached,0)
        affected=self.g._destruction_claimed & ~before
        self.assertGreaterEqual(int(affected.sum()),batch.detached)
        self.assertTrue(self.b.vector_frame(include_actors=False).startswith(b"VEC1"))
        receipt = next(d for d in self.b.public_state()["domains"] if d["owner"] == self.actor.identifier)["environment_cut"]
        self.assertGreater(receipt["pulse"], 0)
        self.assertGreater(len(receipt["contacts"]), 0)
        self.assertLessEqual(len(receipt["contacts"]), 4)
        for point in receipt["contacts"]:
            self.assertTrue(np.any(np.linalg.norm(self.g.rasterizer.positions[affected] - point,axis=1) < .02))


    def test_exclusion_and_radius_use_real_candidate_bounds(self):
        batch=ShrineCutBatch()
        center=(0.,1.5,0.)
        exclusion=((-10.,1.5,0.),18.)
        for _ in range(10):
            batch.step(self.g,center,44.,.1,(exclusion,))
        self.assertEqual(batch.scheduled,1000)
        positions=self.g.rasterizer.positions[batch.indices]
        self.assertTrue(len(positions))
        self.assertTrue(all(math.dist(p,center)<=44. for p in positions))
        self.assertTrue(all(math.dist(p,exclusion[0])>exclusion[1] for p in positions))
        self.assertTrue(batch.detached>0)
