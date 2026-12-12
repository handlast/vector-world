import struct
import unittest
from unittest.mock import patch

import numpy as np

import scene_destruction
import vec1_batch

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
            with patch.object(vec1_batch, "READY", False):
                self.assertEqual(bridge.vector_frame(include_actors=False), delta)
            full = bridge.vector_frame(force_full=True, include_actors=False)
            self.assertEqual(full[24 + env_n*16 + 2*idx:24 + env_n*16 + 2*idx + 2], delta[-2:])
        finally:
            bridge.close()


if __name__ == "__main__":
    unittest.main()
