"""Wire-level checks for the unaccelerated path, independent of JIT availability."""
import struct
import unittest
from unittest.mock import patch

import numpy as np

import vec1_environment_delta


@patch.object(vec1_environment_delta, "READY", False)
class NumpyDeltaTest(unittest.TestCase):
    def setUp(self):
        self.buffers = {}
        self.reset(4)

    def reset(self, n):
        self.positions = np.zeros((n, 3), np.float32)
        self.offsets = np.zeros_like(self.positions)
        self.active = np.ones(n, bool)
        self.colors = np.full(n, 0xEE0A0B0C, np.uint32)
        self.scale = np.full(n, 70, np.uint8)
        self.last_pos = self.positions.copy()
        self.last_active = self.active.copy()
        self.crack = self.last_crack = None
        self.material = np.zeros(n, np.uint8)
        self.shift = 4

    def inputs(self):
        return (
            self.positions, self.offsets, self.active, self.colors, self.scale,
            self.last_pos, self.last_active, self.crack, self.last_crack,
            self.material, self.shift, self.buffers,
        )

    def pack(self):
        count, destroyed, moved, parts, materials = vec1_environment_delta.env_delta_parts(*self.inputs())
        return count, destroyed, moved, b"".join(parts), materials

    def test_legacy_jit_only_call_preserves_fallback_signal_and_history(self):
        self.offsets[0, 0] = 0.125
        self.assertIsNone(vec1_environment_delta.pack_env_delta(*self.inputs()))
        self.assertEqual(self.pack()[0], 1)

    def test_accumulate_motion_only_from_last_sent_and_reuse_scratch(self):
        self.offsets[1] = (0.01, -0.02, 0.02)
        self.assertEqual(self.pack()[0], 0)
        scratch = self.buffers["numpy"]
        self.assertFalse(self.last_pos.any())
        self.offsets[1, 2] += 0.005
        self.offsets[3, 0] = 0.01
        self.active[3] = False
        count, destroyed, moved, raw, materials = self.pack()
        self.assertEqual((count, destroyed, moved, materials), (2, 1, 1, b""))
        expected = struct.pack("<2I6f2I", 1, 3, *self.offsets[1], *self.offsets[3], 0x460A0B0C, 0x000A0B0C)
        self.assertEqual(raw, expected)
        self.assertEqual(self.pack()[0], 0)
        self.assertIs(self.buffers["numpy"], scratch)
        self.assertEqual(self.last_pos[3, 0], self.offsets[3, 0])
        self.reset(1)
        self.assertEqual(self.pack()[0], 0)
        self.assertEqual(raw, expected)

    def test_material_only_and_mixed_updates_use_negotiated_width(self):
        for shift, dtype, code, fmt in ((4, np.uint8, 7, "<2B"), (8, np.uint16, 0x1412, "<2H"),
                                        (10, np.uint16, 0xA333, "<2H")):
            with self.subTest(shift=shift):
                self.reset(4)
                self.shift = shift
                self.material = np.full(4, code, dtype)
                self.crack = np.zeros(4, np.uint8)
                self.last_crack = self.crack.copy()
                self.last_crack[0] = 255  # force material-only resend
                self.crack[2] = 3
                self.offsets[2, 1] = -0.21
                count, destroyed, moved, raw, mats = self.pack()
                self.assertEqual((count, destroyed, moved), (2, 1, 1))
                self.assertEqual(struct.unpack_from("<2I", raw), (0, 2))
                self.assertEqual(struct.unpack(fmt, mats), (code, code | (3 << shift)))
                self.assertEqual(self.pack()[0], 0)
                self.crack[2] = 0
                self.assertEqual(self.pack()[-1], struct.pack("<" + fmt[-1], code))

    def test_double_precision_offset_fallback_rounds_before_comparison(self):
        self.offsets = self.offsets.astype(np.float64)
        self.offsets[0, 0] = 0.02000000001
        self.assertEqual(self.pack()[0], 0)
        self.offsets[0, 0] = 0.02000001
        self.assertEqual(self.pack()[0], 1)
