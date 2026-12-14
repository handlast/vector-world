"""First contact must not compile a building or ignore a stranded facade."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import scene_destruction as destruction
from skill_effects import SpatialCurve
import structural_support_rules as rules
from web_bridge import ArenaBridge


class StructuralFirstHitTest(unittest.TestCase):
    def test_bridge_first_glass_hit_reset_and_scene_reentry(self):
        bridge = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(bridge.close)
        curve = SpatialCurve(((-30., 12., -32.), (0., 12., -32.)), (30.,), 30.)

        def first_hit():
            game = bridge.game
            graphs = game._structural_support_graphs
            self.assertEqual(len(graphs), 2)
            self.assertIs(game._structural_graph_owner, game.collision.vector_buildings)
            q = next(graph for graph in graphs.values() if graph.part_id.endswith(":557eda346632"))
            self.assertIsNone(q.last_live_key)
            glass = q.ids[q.roles == rules.ROLE_FACADE_GLAZING][:10]
            with patch.object(rules.StructuralSupportGraph, "__init__", side_effect=AssertionError("cold graph")), \
                 patch.object(rules.StructuralSupportGraph, "_solve_frame", side_effect=AssertionError("re-solved frame")):
                for shard in np.split(glass, 2):
                    hit = destruction.shred_curve(game, curve, 1., strength=2., shape_hits=shard)
                    self.assertEqual(tuple(shard), hit)
            self.assertTrue(game._destruction_claimed[glass].all())
            self.assertFalse(game._destruction_claimed[q.ids[q.roles <= rules.ROLE_FLOOR_SLAB]].any())
            self.assertIsNotNone(q.last_live_key)
            return q

        original = first_hit()
        destruction.reset(bridge.game)
        restored = first_hit()
        self.assertIsNot(original, restored)
        self.assertIs(original.neighbors, restored.neighbors)
        bridge.reset("tokyo_10km")
        self.assertFalse(getattr(bridge.game, "_structural_support_graphs", None))
        bridge.reset("shibuya_scramble")
        returned = first_hit()
        self.assertIsNot(returned, restored)
        self.assertIsNot(returned._frame_result, restored._frame_result)

    def test_unsupported_ornament_still_falls_without_frame_solve(self):
        # One grounded post supports a pane and, via that pane, a sign.
        glyphs = [SimpleNamespace(part="struct-" + name)
                  for name in ("bearing", "bearing", "glass", "decor")]
        game = SimpleNamespace(
            world=SimpleNamespace(entity=SimpleNamespace(glyphs=glyphs)),
            rasterizer=SimpleNamespace(positions=np.array([
                [0., .6, 0.], [0., 1.8, 0.], [1.2, 1.8, 0.], [2.4, 1.8, 0.]
            ])),
        )
        structures = SimpleNamespace(half_sizes=np.full(4, .6),
                                     floor_heights_for_columns=lambda xz: np.zeros(len(xz)))
        graph = rules.StructuralSupportGraph(game, structures, np.arange(4))
        live = np.ones(4, dtype=bool)
        self.assertTrue(graph.evaluate_support(live)[0].all())
        live[2] = False
        with patch.object(rules.StructuralSupportGraph, "_solve_frame", side_effect=AssertionError):
            supported, diag = graph.evaluate_support(live)
        self.assertEqual(supported.tolist(), [True, True, False, False])
        self.assertEqual(diag["collapse_mode"], "local_bay_drop")
        self.assertEqual(diag["unsupported_by_role"]["decoration"], 1)
        live[0] = False
        self.assertFalse(graph.evaluate_support(live)[0].any())
        # Both cells now exist but are ungrounded; an explicit low anchor
        # should work for one solve only, not leak into the next evaluation.
        live[0] = True
        structures.floor_heights_for_columns = lambda xz: np.full(len(xz), -3.)
        graph._sample_ground(game, structures)
        self.assertFalse(graph.evaluate_support(live)[0].any())
        self.assertTrue(graph.evaluate_support(live, external_anchors=(0,))[0][1])
        self.assertFalse(graph.evaluate_support(live)[0].any())

    def test_deformed_floor_before_first_impact_matches_cold_graph(self):
        bridge = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(bridge.close)
        g = bridge.game
        vb = g.collision.vector_buildings
        graph = next(iter(g._structural_support_graphs.values()))
        prior = graph.grounded_bearing
        tiles, _, _ = graph._floor_snapshot
        g.rasterizer.offsets[tiles, 1] -= 2.
        graph.sync_first_contact(g, vb)
        cold = rules.StructuralSupportGraph(g, vb, graph.ids,
                                           rules.get_building_profile(bridge.scene_id, graph.part_id))
        self.assertNotEqual(prior, cold.grounded_bearing)
        self.assertEqual(graph.grounded_bearing, cold.grounded_bearing)
        self.assertEqual(graph.grounded_any, cold.grounded_any)
        self.assertIsNone(graph._frame_key)


if __name__ == "__main__":
    unittest.main()
