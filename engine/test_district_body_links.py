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
        dealt = actor.apply_hp_damage(actor.hp)
        body_links.record_hit(game, actor, "world_cutting_slash", dealt)
        self.assertEqual(body_links.broken(actor), {"arm_left", "waist"})
        self.assertEqual(actor.detached_glyphs["arm_left"][0].tolist(), [1])
        self.assertEqual(actor.detached_glyphs["waist"][0].tolist(), [2])
        body_links.pose_fragments(actor, raster, 2.)
        self.assertLess(raster.offsets[1, 1], 0)
        actor.reset()
        self.assertFalse(body_links.broken(actor) or actor.detached_glyphs or actor.link_damage)

    def test_sustained_slashes_only_separate_arms_on_a_survivor(self):
        actor = MonsterActor("a", "gojo_satoru", (0, 0), (), 0, 1800, 1800)
        game = SimpleNamespace(elapsed=0.)
        for _ in range(10):
            body_links.record_hit(game, actor, "malevolent_shrine", actor.apply_hp_damage(50.))
        self.assertEqual(body_links.broken(actor), {"arm_left", "arm_right"})
        self.assertFalse(actor.severed)
        self.assertNotIn("waist", actor.severed_parts)
        body_links.record_hit(game, actor, "cleave", actor.apply_hp_damage(200.), parts=["torso"])
        self.assertNotIn("waist", actor.body_breaks)
        body_links.record_hit(game, actor, "cleave", actor.apply_hp_damage(actor.hp), parts=["torso"])
        self.assertIn("waist", actor.body_breaks)

    def test_protected_lethal_hit_does_not_leave_a_break_after_hp_rollback(self):
        actor = MonsterActor("a", "gojo_satoru", (0, 0), (), 0, 1800, 1)
        game = SimpleNamespace(elapsed=1., _invincible_until={"a": 5.})
        body_links.record_hit(game, actor, "world_cutting_slash", actor.apply_hp_damage(10.))
        self.assertFalse(actor.body_breaks or actor.severed or actor.severed_parts)

    def test_world_cut_preserves_live_target_and_launch_then_retires_lethal_target(self):
        bridge = ArenaBridge()
        self.addCleanup(bridge.close)
        caster = bridge._duelist("ryomen_sukuna")
        target = bridge._duelist("gojo_satoru")
        def cut():
            return boss_ai._apply_damage_to_actor(
                bridge.game, caster, target, "world_cutting_slash", boss_ai.resolve_profile(caster))

        before = target.hp
        dealt = cut()
        self.assertGreater(dealt, 0)
        self.assertAlmostEqual(before-target.hp, dealt)
        self.assertTrue(target.alive)
        self.assertFalse(target.severed or target.detached_glyphs)
        self.assertTrue(any(target.knockback_vel))
        self.assertGreater(target._jump_vy, 0.)
        state = bridge.public_state()
        live = next(a for a in state["actors"] if a["id"] == target.identifier)
        self.assertNotIn("waist", live["body_breaks"])
        self.assertNotIn("waist", live["severed_parts"])
        self.assertFalse(state["body_remnants"])

        target.hp = 1.
        self.assertEqual(cut(), 1.)
        self.assertFalse(target.alive)
        self.assertTrue(target.severed)
        self.assertGreater(len(target.detached_glyphs["waist"][0]), 0)
        anchor, casts = target.anchor, target.ai_cast_count
        for tick in range(21):
            if tick:
                bridge.advance(.08)
            if tick not in (0, 5, 15, 20):
                continue
            state = bridge.public_state()
            self.assertNotIn(target.identifier, [a["id"] for a in state["actors"]])
            self.assertEqual((target.anchor, target.ai_cast_count), (anchor, casts))
            if tick == 20:
                self.assertFalse(state["body_remnants"])
            else:
                self.assertEqual(state["body_remnants"], [
                    {"id": target.identifier, "preset": target.preset, "body_breaks": ["waist"]}])
            if tick == 5:
                # Duplicate receipt cannot restart the falling pieces' lifetime.
                body_links.record_hit(bridge.game, target, "world_cutting_slash", 1.)

    def test_late_player_inputs_do_not_control_a_defeated_actor(self):
        bridge = ArenaBridge()
        self.addCleanup(bridge.close)
        actor = bridge._duelist("gojo_satoru")
        def send(kind, **extra):
            return bridge.apply_command({"type": kind, "actor_id": actor.identifier, **extra})

        self.assertTrue(send("player_control")["ok"])
        body_links.record_hit(bridge.game, actor, "world_cutting_slash", actor.apply_hp_damage(actor.hp))
        anchor = actor.anchor
        for kind, extras in [
            ("player_control", {"forward": 1., "dash": True, "skill_key": "1"}),
            ("player_shift", {"phase": "down"}), ("player_dash", {}),
            ("player_traverse", {}), ("player_attack", {}), ("rct_ct_recovery", {}),
            ("cast_skill", {"skill": "lapse_blue"}), ("cast_loadout", {"slot": "1"}),
        ]:
            with self.subTest(kind=kind):
                result = send(kind, **extras)
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason"], "actor_defeated")
        self.assertTrue(send("player_shift", phase="cancel")["ok"])
        self.assertTrue(send("player_control", active=False, forward=1., skill_key="1")["ok"])
        self.assertFalse(actor._player_controlled)
        self.assertEqual(anchor, actor.anchor)
        self.assertIsNone(bridge.director.active_chant)
