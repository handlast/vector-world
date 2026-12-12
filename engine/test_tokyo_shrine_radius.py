import math
import unittest
from unittest.mock import patch

import numpy as np

import domain_engine as de
from web_bridge import ArenaBridge


class TokyoShrineRadiusTest(unittest.TestCase):
    def test_real_cast_cuts_buildings_past_old_radius_and_reset_preserves_old_scene(self):
        bridge = ArenaBridge("tokyo_10km")
        self.addCleanup(bridge.close)
        game = bridge.game
        self.assertEqual(game.scene_blueprint.unit_system, "metre")
        sukuna = bridge._duelist("ryomen_sukuna")
        sukuna.anchor = (0., -4.)
        sukuna.base_y = 0.
        self.assertTrue(bridge.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})["ok"])
        domain = game.domain_manager.active[sukuna.identifier]
        self.assertEqual(domain.spec.radius, 200.0)
        self.assertEqual(bridge.public_state()["domains"][0]["radius"], 200.0)
        self.assertEqual(de.get_actor_domain_spec(bridge._duelist("gojo_satoru"), game).radius, 26.0)
        game.elapsed += 0.65
        game.domain_manager.update(game, 0.65)
        cut = domain.last_environment_cut
        self.assertGreater(cut["affected"], 0)
        self.assertTrue(cut["segments"])
        self.assertTrue(all(math.dist(domain.center, seg[key]) <= 200.001
                            for seg in cut["segments"] for key in ("a", "b")))
        raster = game.rasterizer
        distance = np.linalg.norm(raster.positions[:bridge._vector_env_count] - domain.center, axis=1)
        claimed = game._destruction_claimed
        self.assertTrue(any(np.any(claimed[idx] & (distance[idx] > 42) & (distance[idx] < 200))
                            for box, idx in bridge._building_geometry if box.label in ("midrise", "skyscraper")))
        reset = bridge.apply_command({"type": "switch_scene", "scene_id": "shibuya_open"})
        self.assertTrue(reset["ok"])
        self.assertFalse(bridge.game.domain_manager.active)
        sukuna = bridge._duelist("ryomen_sukuna")
        self.assertEqual(de.get_actor_domain_spec(sukuna, bridge.game).radius, 42.0)

    def test_substepped_clock_emits_one_pulse_per_interval(self):
        bridge = ArenaBridge("shibuya_open")
        self.addCleanup(bridge.close)
        game = bridge.game
        sukuna = bridge._duelist("ryomen_sukuna")
        self.assertTrue(bridge.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})["ok"])
        with patch.object(de.DomainManager, "_shred_for_dust") as shred:
            for tick in range(1, 102):
                game.elapsed += 0.0325
                game.domain_manager.update(game, 0.0325)
                self.assertEqual(shred.call_count, tick // 20)
