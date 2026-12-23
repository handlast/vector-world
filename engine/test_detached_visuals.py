from types import SimpleNamespace as NS
import unittest

import numpy as np

from detached_visuals import detached_groups


class DetachedVisualTest(unittest.TestCase):
    def setUp(self):
        base = np.arange(18, dtype=np.float32).reshape(-1, 3)
        base[2, 0] += 2
        base[5, 0] += 2
        self.blocks = [NS(indices=np.arange(i, i+3), base_positions=base[i:i+3].copy(),
                          local_pts=base[i:i+3]-base[i], centroid=base[i]+1,
                          omega=np.zeros(3)) for i in (0, 3)]
        self.owner = NS(bldg_id="wall", slot_start=0, slot_stop=6)
        self.game = NS(rasterizer=NS(active=np.ones(6, bool), positions=base, offsets=np.ones_like(base)),
                       debris_chunks=[NS(blocks=self.blocks)], _settled_debris={},
                       building_registry=NS(owner_of_slot=lambda i: self.owner),
                       _destruction_claimed=np.ones(6, bool), _orig_vector_material=np.array([2,9,137]*2))

    def test_order_rehit_settle_retire(self):
        initial = detached_groups(self.game)
        self.assertEqual(initial, [["wall", 0, [[0,2],[1,9],[2,9]]], ["wall", 0, [[3,2],[4,9],[5,9]]]])
        self.blocks.reverse()
        self.game._settled_debris[3] = self.blocks[0]
        self.assertEqual(initial, detached_groups(self.game))
        self.blocks.pop(0)
        self.assertEqual(initial, detached_groups(self.game))
        self.game._settled_debris.clear()
        self.assertEqual(initial[:1], detached_groups(self.game))
        self.blocks.clear()
        self.assertEqual([], detached_groups(self.game))

    def test_refuse_unknown_intact_hidden_duplicate_stale_rotating(self):
        self.blocks.pop()
        for attr, index, value in [(self.game.rasterizer.active,1,False),
                                   (self.game._destruction_claimed,2,False),
                                   (self.game.rasterizer.positions,(0,0),99),
                                   (self.blocks[0].omega,0,1),
                                   (self.blocks[0].indices,1,0),
                                   (self.game.rasterizer.offsets,(1,0),2),
                                   (self.blocks[0].local_pts,(1,0),2)]:
            old = attr[index]
            attr[index] = value
            self.assertEqual([], detached_groups(self.game))
            attr[index] = old
        self.owner = None
        self.assertEqual([], detached_groups(self.game))


    def test_collinear_settled_pose_and_conflicting_ownership_are_unknown(self):
        self.blocks.pop()
        self.assertEqual(len(detached_groups(self.game)), 1)
        self.game.building_registry.owner_of_slot = lambda i: self.owner if i != 1 else None
        self.assertEqual(detached_groups(self.game), [])
        self.game.building_registry.owner_of_slot = lambda i: self.owner
        body = self.blocks[0]
        body.base_positions[2] = 2*body.base_positions[1]-body.base_positions[0]
        self.game.rasterizer.positions[body.indices] = body.base_positions
        body.local_pts = body.base_positions - body.base_positions[0]
        self.assertEqual(detached_groups(self.game), [])
