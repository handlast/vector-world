import unittest
from types import SimpleNamespace as NS

import numpy as np

import scene_destruction as sd
from shrine_vector_field import ShrineVectorField


class FastPathTests(unittest.TestCase):
    def test_dust_preserves_groups_and_exclusions(self):
        xyz = np.zeros((27, 3), np.float32)
        xyz[:, 0] = np.arange(27) - 13
        game = NS(rasterizer=NS(positions=xyz, offsets=xyz * 0))
        groups = np.split(np.arange(27), [1, 5, 7, 12, 14, 19])
        field = ShrineVectorField((0, 0, 0), 10)
        field.begin([((0, 0, 0), 2.)])
        for ids in groups:
            field.record_dust(game, ids)
        expected = field.dust_points
        field.dust_points = []
        field.record_dust_groups(game, np.concatenate(groups), groups)
        self.assertEqual(expected, field.dust_points)

    def test_dense_and_sparse_support_agree(self):
        rng = np.random.default_rng(725)
        xyz = np.indices((7, 8, 6)).reshape(3, -1).T * 3.68 + .1
        game = NS(rasterizer=NS(positions=xyz))
        graph = sd._BuildingSupportGraph(game, np.arange(len(xyz)), lambda x, z: 0.)
        shape = graph.grid_shape
        self.assertIsNotNone(shape)
        for _ in range(20):
            live = rng.random(len(xyz)) < .18
            anchors = [i for i in graph.cell_base_grounded if live[i]]
            graph.grid_shape = shape
            dense = graph.connected(live, anchors)
            graph.grid_shape = None
            np.testing.assert_array_equal(dense, graph.connected(live, anchors))

    def test_erase_can_touch_the_tip_of_a_long_slab(self):
        xyz = np.zeros((11, 3), np.float32)
        xyz[:, 0] = np.arange(11) * 3.5
        center = xyz.mean(axis=0)
        block = sd.RigidBlock(np.arange(11), xyz, xyz - center, center, np.zeros(3),
                              np.zeros(3), 1., settled=True)
        field = NS(solid=np.ones(11, bool), half_sizes=np.full(11, 1.8))
        game = NS(debris_chunks=[], _settled_debris={0: block}, collision=NS(vector_buildings=field),
                  rasterizer=NS(active=np.ones(11, bool)), erased_env_indexes=set())
        count = sd._process_existing_debris_interaction(game, "erase", np.zeros(3), 2., 2.)
        self.assertEqual(count, 11)

    def test_sorted_contacts_invalidate_on_removal(self):
        field = NS(solid=np.ones(10, bool), half_sizes=np.ones(10, np.float32),
                   floor_height=lambda x, z: 0.)
        game = NS(collision=NS(vector_buildings=field), _settled_debris={},
                  rasterizer=NS(active=np.ones(10, bool)))
        support = sd.DebrisSupport(game)
        blocks = []
        for i in range(9):
            block = NS(indices=np.array([i]))
            blocks.append(block)
            support.add(block, np.array([[3., i + 1., 3.]], np.float32))
        point = NS(indices=np.array([9]), centroid=np.array([3., 10.5, 3.], np.float32))
        self.assertEqual(support.correction_single(point, 11.), .5)
        support.remove(blocks[-1])
        self.assertLess(support.correction_single(point, 11.), 0.)
        support.add(blocks[-1], np.array([[3., 9., 3.]], np.float32))
        self.assertEqual(support.correction_single(point, 11.), .5)
