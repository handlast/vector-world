import math
import unittest

import numpy as np

import scene_destruction
import surface_cut
import web_bridge
import vector_loadout


class SurfaceCutTest(unittest.TestCase):
    def setUp(self):
        self.arena = web_bridge.ArenaBridge("skill_test_range")
        self.addCleanup(self.arena.close)
        self.sukuna = self.arena._duelist("ryomen_sukuna")
        self.arena.apply_command({"type": "set_replay_dummy", "active": True})

    def cast(self, key, yaw):
        reply = self.arena.apply_command({
            "type": "player_control", "actor_id": self.sukuna.identifier,
            "skill_key": key, "yaw": yaw, "pitch": 0., "active": True,
        })
        self.assertTrue(reply["skill_result"]["ok"])
        for _ in range(100):
            self.arena.advance(1.0 / 60)

    def test_light_cut_is_first_face_only_and_does_not_detach_wall(self):
        game = self.arena.game
        scene_destruction._ensure_state(game)
        before = game._destruction_claimed.copy()
        self.cast("1", 0.)
        state = self.arena.public_state()
        self.assertEqual(len(state["surface_cuts"]), 1)
        mark = state["surface_cuts"][0]
        event = state["projectile_events"][0]
        self.assertEqual(event["kind"], "surface_cut")
        self.assertEqual(event["destroyed_units"], 0)
        np.testing.assert_array_equal(before, game._destruction_claimed)
        xyz = np.asarray([v for p in mark["polygons"].values() for v in p])
        offset = xyz - event["contact"]
        theta = math.radians(18)
        across = np.array([-math.sin(theta), math.cos(theta), 0.])
        along = np.array([math.cos(theta), math.sin(theta), 0.])
        np.testing.assert_allclose(offset[:, 2], .016, atol=.00001)
        self.assertGreater(np.ptp(offset @ along), 5.8)
        self.assertLess(np.ptp(offset @ across), .61)

        # A later heavy hit can sever the backing blocks; no floating magic mark.
        for i in mark["polygons"]:
            game.slash_system.claimed[int(i)] = True
        self.assertEqual(self.arena.public_state()["surface_cuts"], [])
        game.combat_feel.reset()
        self.assertFalse(game.combat_feel.surface_cuts)

    def test_empty_center_sweep_makes_no_wall_mark(self):
        game = self.arena.game
        self.assertIsNone(surface_cut.trace(game.collision.vector_buildings,
                                          (0, 3, 105), (0, 3, 114)))
        self.assertEqual(self.arena.public_state()["surface_cuts"], [])

    def test_furnace_still_disrupts_the_same_wall(self):
        self.cast("3", 0.)
        state = self.arena.public_state()
        self.assertEqual(state["surface_cuts"], [])
        hits = [e for e in state["projectile_events"] if e["kind"] == "structure"]
        self.assertTrue(hits)
        self.assertGreater(hits[0]["destroyed_units"], 0)

    def test_assembled_magic_missile_uses_round_crater_on_same_wall(self):
        self.assertEqual(vector_loadout.compile_slot(["dismantle","merlin_fire_infusion"]).surface_profile, "blade")
        self.assertEqual(vector_loadout.compile_slot(["magic_missile","electric_infusion"]).surface_profile, "crater")
        slot = self.arena.apply_command({
            "type":"set_loadout", "actor_id":self.sukuna.identifier,
            "slot":"2", "components":["magic_missile"],
        })
        self.assertTrue(slot["ok"])
        reply = self.arena.apply_command({
            "type":"player_control","actor_id":self.sukuna.identifier,"skill_key":"2",
            "yaw":0., "pitch":0., "active":True,
        })
        self.assertEqual(reply["skill"], "magic_missile")
        for _ in range(100):
            self.arena.advance(1/60)
        snap = self.arena.public_state()
        self.assertEqual(len(snap["surface_cuts"]),1)
        cut=snap["surface_cuts"][0]
        self.assertEqual(cut["profile"], "crater")
        self.assertGreater(cut["depth"], .27)
        xyz=np.asarray([p for polygon in cut["polygons"].values() for p in polygon])
        x_width,y_width=np.ptp(xyz[:,:2],axis=0)
        self.assertAlmostEqual(x_width,y_width,places=2)
        self.assertGreater(x_width,2.8)
        self.assertEqual(snap["projectile_events"][0]["destroyed_units"],0)
