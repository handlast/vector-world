"""Paid Furnace leaves actual, streamed VEC1 ruins in the surveyed play scene."""
import math
import unittest
from unittest.mock import patch

import numpy as np

import battle_surface_materials as mats
import scene_destruction as sd
from web_bridge import ArenaBridge


class SurveyFurnaceRuins(unittest.TestCase):
    def test_key_three_burns_real_building_rubble_and_unchanged_floor(self):
        bridge = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(bridge.close)
        game = bridge.game
        owner = bridge._duelist("ryomen_sukuna")
        opponent = bridge._duelist("gojo_satoru")
        owner.anchor, owner.base_y = (-12.6, -22.), 0.
        opponent.anchor, opponent.base_y = (65., 0.), 0.

        def key(n=""):
            return bridge.apply_command(dict(type="player_control", actor_id=owner.identifier,
                    active=True, view="first_person", yaw=0., pitch=0., skill_key=n))

        def advance(number):
            for i in range(number):
                if i % 8 == 0:
                    key()
                bridge.advance(.05)

        # Freeze hostile AI choices, but preserve domain resolution, real
        # roster, all scene physics, and unchanged command/encoding paths.
        with patch("boss_ai.step_all", side_effect=lambda g, dt: g.domain_manager.update(g, dt)):
            self.assertTrue(key("5")["ok"])
            advance(65)
            domain = game.domain_manager.active[owner.identifier]
            self.assertEqual(domain.dust_fuel, 100.)
            sd._ensure_state(game)
            claimed_at_charge = game._destruction_claimed.copy()
            self.assertFalse(np.any((game._vector_material & mats._layout(game).base_mask)
                                    == mats.MAT_FUGA_CHARRED))
            answer = key("3")
            self.assertEqual(answer.get("variant"), "shrine_furnace")
            advance(106)

        events = [e for e in bridge.public_state()["domain_events"] if e["kind"] == "furnace_release"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["cast_id"], answer["cast_id"])
        self.assertEqual((events[0]["radius"], events[0]["shockwave_distance"]), (200., 100.))
        self.assertFalse(game.destruction_waves)
        self.assertGreater(int((game._destruction_claimed & ~claimed_at_charge).sum()), 1000)
        n = bridge._vector_env_count
        pos = game.rasterizer.positions[:n]
        active = game.rasterizer.active[:n]
        soot = (game._vector_material[:n] & mats._layout(game).base_mask) == mats.MAT_FUGA_CHARRED
        self.assertGreater(int((soot & active & game.collision.vector_buildings.solid[:n]).sum()), 100)
        unchanged_floor = (soot & active & game._terrain_env_mask[:n]
                           & ~np.any(game.rasterizer.offsets[:n] != 0, axis=1))
        self.assertGreater(int(unchanged_floor.sum()), 100)
        i = int(np.flatnonzero(unchanged_floor)[0])
        x, _, z = pos[i]
        self.assertTrue(math.isfinite(game.collision.support_height(float(x), .5, float(z))))
