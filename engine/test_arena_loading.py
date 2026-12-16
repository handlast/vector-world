"""Loading optimizations never share authoritative combat or map state."""
import unittest
from unittest.mock import patch

import mesh_sculptor
import shinjuku_duel
import world_game
from web_bridge import ArenaBridge


class ArenaLoadingTest(unittest.TestCase):
    def test_cached_sculpts_keep_exact_glyphs_and_allocate_live_actors(self):
        specs = (
            (mesh_sculptor._mahoraga_surface, mesh_sculptor.add_sculpted_sdf_mahoraga),
            (shinjuku_duel._gojo_surface, shinjuku_duel.add_gojo_satoru),
            (shinjuku_duel._sukuna_surface, shinjuku_duel.add_ryomen_sukuna),
            (shinjuku_duel._agito_surface, shinjuku_duel.add_merged_beast_agito),
        )
        for cache, build in specs:
            with self.subTest(build=build.__name__):
                cache.cache_clear()
                first, second = world_game._GeometryBuilder(), world_game._GeometryBuilder()
                cold = build(first, lambda x, z: 2., 7., -12.)
                self.assertTrue(all(not a.flags.writeable for a in cache()))
                with patch.object(mesh_sculptor, "_extract_sdf_surface",
                                  side_effect=AssertionError("rest pose was rebuilt")):
                    warm = build(second, lambda x, z: 2., 7., -12.)
                self.assertIsNot(cold, warm)
                self.assertEqual(first.glyphs, second.glyphs)
                cold.hp = 0
                self.assertGreater(warm.hp, 0)

    def test_tokyo_reuses_the_manifest_that_placed_landmarks(self):
        import scene_blueprint
        with patch.object(scene_blueprint, "build_macro_metropolis_manifest",
                          wraps=scene_blueprint.build_macro_metropolis_manifest) as build:
            bridge = ArenaBridge("tokyo_10km")
            self.addCleanup(bridge.close)
            self.assertEqual(build.call_count, 1)
            self.assertIs(bridge.game.world.macro_metropolis, bridge._macro_streamer.manifest)
            self.assertTrue(bridge._macro_streamer.skyline)
