import struct
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

import battle_surface_materials as battle
import body_links
import boss_ai
import scene_destruction
import shibuya_surfaces
import vec1_environment_delta
from web_bridge import ArenaBridge
from world_boss import MonsterActor


class DistrictTests(unittest.TestCase):
    def test_unified_district_and_delta_encoders(self):
        self.assertEqual(len(set(shibuya_surfaces.MATERIALS)), 1024)
        bridge = ArenaBridge("shibuya_open", materials1024=True)
        self.addCleanup(bridge.close)
        self.assertEqual(bridge.scene_id, "tokyo_10km")
        raw = bridge.vector_frame(force_full=True, include_actors=False)
        _, flags, n, *_ = struct.unpack_from("<6I", raw)
        self.assertEqual(flags, 53)
        materials = np.frombuffer(raw, dtype="<u2", count=n, offset=24+n*16)
        for display in (832, 833):
            self.assertTrue(np.any(materials == display))
        scene_destruction._ensure_state(bridge.game)
        bridge._vector_material[0] = 1023 | (15 << 12)
        bridge.game._destruction_damage[0] = 3
        delta = bridge.vector_frame(include_actors=False)
        self.assertEqual(struct.unpack_from("<6I", delta)[1:5], (56, n, 1, 0))
        self.assertEqual(delta[44:], b"\xff\xff")
        bridge.game._battle_mat_dirty.add(0)
        with patch.object(vec1_environment_delta, "READY", False):
            self.assertEqual(bridge.vector_frame(include_actors=False), delta)
        full = bridge.vector_frame(force_full=True, include_actors=False)
        self.assertEqual(full[24+n*16:26+n*16], delta[44:])

    def test_glass_preserves_finish_and_flags(self):
        original = np.array([8 | (7 << 7) | (2 << 12)], dtype=np.uint16)
        game = SimpleNamespace(_vector_material=original.copy(), _extended_surfaces=True)
        self.assertEqual(battle.apply_shrine_slash_surface(game, [0]), 1)
        self.assertEqual(game._vector_material[0], 114 | (7 << 7) | (6 << 12))
        battle.restore_battle_surfaces(game)
        np.testing.assert_array_equal(game._vector_material, original)


class LinkTests(unittest.TestCase):
    def test_boss_fragments_are_disjoint_and_resettable(self):
        actor = MonsterActor("id", "colossus", (0, 0), (0, 1, 2), 0, 500, 500)
        actor.part_glyphs = {"left_arm": (1,)}
        raster = SimpleNamespace(positions=np.array([[0.,0,0],[1,2,0],[0,3,0]]), offsets=np.zeros((3,3)))
        game = SimpleNamespace(elapsed=1., rasterizer=raster)
        for amount in (0, 15):
            body_links.record_hit(game, actor, "cleave", amount, parts=["UpperArm_L"])
        self.assertFalse(actor.body_breaks)
        body_links.record_hit(game, actor, "cleave", 15, parts=["UpperArm_L"])
        body_links.record_hit(game, actor, "world_cutting_slash", 1)
        self.assertEqual(body_links.broken(actor), {"arm_left", "waist"})
        self.assertEqual(actor.detached_glyphs["arm_left"][0].tolist(), [1])
        self.assertEqual(actor.detached_glyphs["waist"][0].tolist(), [2])
        body_links.pose_fragments(actor, raster, 2.)
        self.assertLess(raster.offsets[1, 1], 0)
        actor.reset()
        self.assertFalse(body_links.broken(actor) or actor.detached_glyphs or actor.link_damage)

    def test_confirmed_hit_and_lethal_remnant(self):
        bridge = ArenaBridge()
        self.addCleanup(bridge.close)
        caster = bridge._duelist("ryomen_sukuna")
        target = bridge._duelist("gojo_satoru")
        before = target.hp
        dealt = boss_ai._apply_damage_to_actor(
            bridge.game, caster, target, "world_cutting_slash", boss_ai.resolve_profile(caster))
        self.assertGreater(dealt, 0)
        self.assertAlmostEqual(before-target.hp, dealt)
        self.assertIn("waist", target.body_breaks)
        state = bridge.public_state()
        actors = state["actors"] if target.alive else state["body_remnants"]
        self.assertIn("waist", next(a for a in actors if a["id"] == target.identifier)["body_breaks"])
        target.dead = True
        bridge.game.elapsed += 2
        self.assertFalse(bridge.public_state()["body_remnants"])
