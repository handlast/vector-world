"""Parity for loading authored support early without freezing live ground."""
from collections import deque
from types import SimpleNamespace
import unittest

import numpy as np

import scene_destruction as sd


def fixture():
    # One attached stack, a disconnected stack, and a removable middle link.
    game = SimpleNamespace(rasterizer=SimpleNamespace(positions=np.asarray([
        [0, 1.0, 0], [0, 2.2, 0], [0, 3.4, 0],
        [5, 1.0, 0], [5, 2.2, 0], [5, 3.4, 0],
    ], dtype=np.float32)))
    heights = np.array([.4, 0.])
    structures = SimpleNamespace(
        half_sizes=np.full(6, .6, dtype=np.float32),
        floor_heights_for_columns=lambda columns: heights.copy())
    return game, structures, heights


class CohesiveTopologyTest(unittest.TestCase):
    def test_anchors_are_sampled_live_after_topology_creation(self):
        game, structures, heights = fixture()
        graph = sd._CohesiveSupportGraph(game, structures, np.arange(6))
        self.assertIsNone(graph.grounded)
        heights[:] = 0., .4  # The floor that actually supports the second body changes before the hit.
        graph.sample_ground(game, structures)
        self.assertEqual(graph.grounded.tolist(), [3])
        self.assertEqual(graph.unsupported(np.ones(6, dtype=bool)), [0, 1, 2])

    def test_sparse_reachability_matches_ordered_flood_for_every_damage_mask(self):
        game, structures, _ = fixture()
        graph = sd._CohesiveSupportGraph(game, structures, np.arange(6))
        graph.sample_ground(game, structures)
        self.assertEqual(graph.neighbors, ((1,), (0, 2), (1,), (4,), (3, 5), (4,)))
        for bitset in range(64):
            live = np.array([bool(bitset & (1 << i)) for i in range(6)])
            reached = {int(i) for i in graph.grounded if live[i]}
            queue = deque(reached)
            while queue:
                for node in graph.neighbors[queue.popleft()]:
                    if live[node] and node not in reached:
                        reached.add(node)
                        queue.append(node)
            self.assertEqual(graph.unsupported(live), [i for i in range(6) if live[i] and i not in reached])


if __name__ == "__main__":
    unittest.main()
