import struct
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

import battle_surface_materials as bsm
import scene_destruction
import vec1_environment_delta

from shibuya_materials_128 import (
    MATERIAL_FAMILIES_128,
    STATE_SCORCHED,
    STATE_SLASH_CUT,
    STATE_WET,
    VEC1_FLAG_MAT16,
    classify_shibuya_128_material,
    pack_material16,
)
from web_bridge import ArenaBridge, VEC1_MAGIC, _classify_tokyo10_material


class Shibuya128MaterialsTests(unittest.TestCase):
    def test_registry_has_16_families_and_128_named_slots(self):
        self.assertEqual(len(MATERIAL_FAMILIES_128), 16)
        total = sum(len(slots) for _, slots in MATERIAL_FAMILIES_128.values())
        self.assertEqual(total, 128)

    def test_uint16_packing_supports_256_materials_4_cracks_and_states(self):
        code = pack_material16(255, crack=3, state=STATE_SCORCHED | STATE_WET | STATE_SLASH_CUT)
        self.assertEqual(code & 0xFF, 255)
        self.assertEqual((code >> 8) & 3, 3)
        self.assertEqual((code >> 10) & 0x3F, STATE_SCORCHED | STATE_WET | STATE_SLASH_CUT)

    def test_classifier_routes_shibuya_landmarks_and_battle_surfaces_into_64_127(self):
        self.assertEqual(classify_shibuya_128_material("qfront-screen", "#ffffff", 0), 64)
        self.assertEqual(classify_shibuya_128_material("tactile-tile", "#ffd000", 0), 72)
        self.assertEqual(classify_shibuya_128_material("vending-machine", "#ffffff", 0), 80)
        self.assertEqual(classify_shibuya_128_material("scramble-square-facade", "#d8c4a0", 0), 88)
        self.assertEqual(classify_shibuya_128_material("lit-window-office", "#ffddaa", 0), 96)
        self.assertEqual(classify_shibuya_128_material("wet-asphalt", "#222428", 0), 104)
        self.assertEqual(classify_shibuya_128_material("slash-cut-edge", "#cccccc", 0), 118)
        self.assertEqual(classify_shibuya_128_material("hachiko-statue", "#6a7b6c", 0), 120)

    def test_specific_surfaces_take_precedence_over_generic_substrings(self):
        for part, expected in (("platform-screen-door", 75), ("perforated-sunscreen", 92),
                               ("exit-sign", 78), ("road-viaduct", 33), ("traffic-signal", 20)):
            with self.subTest(part=part):
                self.assertEqual(classify_shibuya_128_material(part, "", 2, _classify_tokyo10_material), expected)

    def test_painted_road_markings_are_not_wet_asphalt(self):
        for variant in (0, 4):
            self.assertEqual(classify_shibuya_128_material("road", "#e2e9f6", variant), 82)
            self.assertEqual(classify_shibuya_128_material("road", "#cfd6e2", variant), 34)
            self.assertEqual(classify_shibuya_128_material("road", "#181c24", variant), 104)

    def test_tokyo_10km_emits_vec1_mat16_uint16_payload_with_shibuya_slots(self):
        bridge = ArenaBridge("tokyo_10km")
        try:
            raw = bridge.vector_frame(force_full=True, include_actors=False)
            magic, flags, env_n, delta_n, actor_n, _ = struct.unpack_from("<6I", raw, 0)
            self.assertEqual(magic, VEC1_MAGIC)
            self.assertEqual(flags & VEC1_FLAG_MAT16, VEC1_FLAG_MAT16)
            self.assertEqual(flags & 4, 4)
            expected_len = 24 + env_n * 16 + env_n * 2
            self.assertEqual(len(raw), expected_len)
            mats = np.frombuffer(raw, dtype="<u2", count=env_n, offset=24 + env_n * 16)
            self.assertTrue(np.any((mats & 0xFF) >= 64), "tokyo_10km should activate 64..127 Shibuya material slots")
            scene_destruction._ensure_state(bridge.game)
            idx = int(np.flatnonzero(mats >= 64)[0])
            damage = bridge.game._destruction_damage
            damage[idx] = 3
            delta = bridge.vector_frame(include_actors=False)
            self.assertEqual(struct.unpack_from("<6I", delta)[1:5], (24, env_n, 1, 0))
            self.assertEqual(len(delta), 24 + 20 + 2)
            self.assertEqual(struct.unpack_from("<I", delta, 24)[0], idx)
            self.assertEqual(struct.unpack_from("<H", delta, 44)[0], int(mats[idx]) | (3 << 8))
            bridge._last_sent_env_crack[idx] = 0
            with patch.object(vec1_environment_delta, "READY", False):
                self.assertEqual(bridge.vector_frame(include_actors=False), delta)
            full = bridge.vector_frame(force_full=True, include_actors=False)
            self.assertEqual(full[24 + env_n*16 + 2*idx:24 + env_n*16 + 2*idx + 2], delta[-2:])
        finally:
            bridge.close()

    def test_repeated_cuts_preserve_base_type_cracks_and_other_flags(self):
        original = np.array([pack_material16(8, 2, STATE_WET), 24, 91, 5], dtype=np.uint16)
        game = SimpleNamespace(_vector_material=original.copy())
        self.assertEqual(bsm.apply_collapse_fracture_surface(game, [0, 1, 2, 3]), 2)
        self.assertEqual(bsm.apply_shrine_slash_surface(game, [-1, 0, 0, 1, 2, 4]), 3)
        self.assertEqual(bsm.apply_shrine_slash_surface(game, [0, 1, 2]), 0)
        np.testing.assert_array_equal(game._vector_material & 255, [114, 113, 118, 112])
        self.assertEqual(game._vector_material[0], pack_material16(114, 2, STATE_WET | STATE_SLASH_CUT))
        self.assertEqual(bsm.restore_battle_surfaces(game), 4)
        np.testing.assert_array_equal(game._vector_material, original)
        game = SimpleNamespace(_vector_material=np.array([8], dtype=np.uint8))
        self.assertEqual(bsm.apply_shrine_slash_surface(game, [0]), 0)
        self.assertEqual(game._vector_material[0], 8)

    def test_battle_damage_mutates_materials_and_restores_cleanly(self):
        bridge = ArenaBridge("tokyo_10km")
        try:
            # Verify initial frame populates broad 64..127 Shibuya palette
            mats0 = bridge._vector_material.copy()
            unique0 = len(set((mats0 & 0xFF).tolist()))
            self.assertGreaterEqual(unique0, 60)

            # Prime baseline full frame
            bridge.vector_frame(force_full=True, include_actors=False)

            # 1) Shrine slash -> 118 / 114 / 113 + delta material packet
            orig_colors = bridge.game.rasterizer.colors.copy()
            changed_shrine = bsm.apply_shrine_slash_surface(bridge.game, np.arange(0, 60, dtype=np.intp))
            self.assertGreater(changed_shrine, 0)
            delta_pkt = bridge.vector_frame(force_full=False, include_actors=False)
            magic, flags, env_n, delta_n, actor_n, _ = struct.unpack_from("<6I", delta_pkt, 0)
            self.assertEqual(magic, VEC1_MAGIC)
            self.assertEqual(flags & 8, 8)
            self.assertEqual(flags & VEC1_FLAG_MAT16, VEC1_FLAG_MAT16)
            self.assertEqual(delta_n, changed_shrine)
            codes = np.frombuffer(delta_pkt, "<u2", delta_n, 24 + delta_n*20)
            self.assertTrue(np.all(codes >> 10 == STATE_SLASH_CUT))
            self.assertEqual(bsm.apply_shrine_slash_surface(bridge.game, np.arange(60)), 0)

            # 2) Fuga scorch -> 115 / 116 + darkened charcoal color
            bsm.apply_fuga_scorch_surface(
                bridge.game, np.arange(60, 120, dtype=np.intp), bridge.game.rasterizer.positions[60], 20.0
            )
            fuga_slots = set((bridge._vector_material[60:120] & 0xFF).tolist())
            self.assertTrue(fuga_slots.issubset({115, 116}))

            colors = bridge.game.rasterizer.colors[60:120].copy()
            self.assertFalse(np.array_equal(colors, orig_colors[60:120]))
            self.assertEqual(bsm.apply_fuga_scorch_surface(
                bridge.game, np.arange(60, 120), bridge.game.rasterizer.positions[60], 20.0), 0)
            np.testing.assert_array_equal(colors, bridge.game.rasterizer.colors[60:120])

            # 3) Hollow Purple rim -> 126
            bsm.apply_purple_afterglow_surface(bridge.game, np.arange(120, 140, dtype=np.intp))
            self.assertTrue(np.all((bridge._vector_material[120:140] & 0xFF) == 126))

            # 4) Full restore -> 100% original materials & colors
            full = bridge.vector_frame(force_full=True, include_actors=False)
            np.testing.assert_array_equal(np.frombuffer(full, "<u2", env_n, 24 + env_n*16)[:140],
                                          bridge._vector_material[:140])
            self.assertEqual(bridge.vector_frame(include_actors=False), b"")
            scene_destruction.reset(bridge.game)
            with patch.object(vec1_environment_delta, "READY", False):
                restored = bridge.vector_frame(include_actors=False)
            self.assertEqual(struct.unpack_from("<6I", restored)[3], 140)
            np.testing.assert_array_equal(np.frombuffer(restored, "<u2", 140, 24 + 140*20), mats0[:140])
            rgba = np.frombuffer(restored, "<u4", 140, 24 + 140*16)
            np.testing.assert_array_equal(rgba & 0xffffff, orig_colors[:140])
            self.assertTrue(np.array_equal(bridge._vector_material, mats0))
            self.assertTrue(np.array_equal(bridge.game.rasterizer.colors, orig_colors))
        finally:
            bridge.close()


if __name__ == "__main__":
    unittest.main()
