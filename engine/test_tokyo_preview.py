"""Tokyo extends VEC1 without changing old scenes or their damage policy."""
import struct
import unittest

import numpy as np
import scene_destruction
from web_bridge import ArenaBridge, VEC1_MAGIC


class TokyoPreviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = ArenaBridge("shibuya_tokyo")
        cls.addClassCleanup(cls.b.close)

    def test_materials_cracks_motion_and_reset(self):
        b = self.b
        b.reset("shibuya_tokyo")
        self.assertEqual(b.public_state()["unit_system"], "metre")
        full = b.vector_frame(force_full=True, include_actors=False)
        magic, flags, n, delta_n, actors, _ = struct.unpack_from("<6I", full)
        self.assertEqual((magic, flags, delta_n, actors), (VEC1_MAGIC, 5, n, 0))
        self.assertEqual(len(full), 24 + 17 * n)
        self.assertEqual(set(full[-n:]), set(range(12)))
        game = b.game
        box, ids = b._building_geometry[0]
        target = (box.x, box.height * 0.50, box.z + box.half_depth)
        scene_destruction.destroy(game, "blast", target, 12., strength=.35, deform_ground=False)
        damaged = np.flatnonzero(game._destruction_damage)
        self.assertGreater(len(damaged), 5)
        packet = b.vector_frame(include_actors=False)
        _, flags, _, changed, actors, _ = struct.unpack_from("<6I", packet)
        self.assertEqual((flags, actors, len(packet)), (8, 0, 24 + 21 * changed))
        indices = np.frombuffer(packet, dtype="<u4", count=changed, offset=24)
        data = np.frombuffer(packet, dtype=np.uint8, count=changed, offset=24 + 20 * changed)
        np.testing.assert_equal(data >> 4, game._destruction_damage[indices])
        # The number of damaged blocks is unchanged; an update is still sent.
        i = int(damaged[0])
        game._destruction_damage[i] = 1 if game._destruction_damage[i] != 1 else 2
        packet = b.vector_frame(include_actors=False)
        self.assertEqual(struct.unpack_from("<6I", packet)[1:4], (8, n, 1))
        self.assertEqual(struct.unpack_from("<I", packet, 24)[0], i)
        self.assertEqual(packet[-1] >> 4, game._destruction_damage[i])
        for _ in range(2):
            game.rasterizer.offsets[i, 1] += .1
            packet = b.vector_frame(include_actors=False)
            self.assertEqual(struct.unpack_from("<6I", packet)[1:4], (0, n, 1))
        scene_destruction.reset(game)
        self.assertFalse(np.any(game._destruction_damage))

    def test_legacy_wire_and_map_switch(self):
        b = self.b
        b.reset("shibuya_crossing")
        full = b.vector_frame(force_full=True, include_actors=False)
        self.assertEqual(struct.unpack_from("<6I", full)[1], 1)
        self.assertIsNone(getattr(b.game, "_destruction_damage", None))
        b.reset("shibuya_metropolis")
        full = b.vector_frame(force_full=True, include_actors=False)
        self.assertEqual(struct.unpack_from("<6I", full)[1], 5)
        self.assertEqual(set(b._vector_material), set(range(8)))
