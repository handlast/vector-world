"""For ordinary PLATEAU exteriors, modify inferred paint, never authored landmarks or geometry."""
import unittest
from unittest.mock import patch

import numpy as np
import shibuya_ward_battle as ward


class WardFacadeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = ward.ShibuyaWardPack.load()
        cls.record = next(b for b in cls.pack.raw_chunks["-1,-1"]["b"] if
                          b["s"] == 5 and not b.get("lm") and not b.get("n") and b["h"] > 13)

    def test_inferred_shell_changes_only_color_and_recompiles_identically(self):
        sample = self.record
        compiled = self.pack._compile_ward_building(sample, "-1,-1")
        with patch.object(ward, "_inferred_facade", return_value=None):
            old = self.pack._compile_ward_building(sample, "-1,-1")
        self.assertEqual(old[0], compiled[0])
        for i in (1,2,4,5,6):
            np.testing.assert_array_equal(old[i], compiled[i])
        self.assertGreater(np.count_nonzero(old[3] != compiled[3]), 0)
        np.testing.assert_array_equal(compiled[3], self.pack._compile_ward_building(sample, "-1,-1")[3])

    def test_named_measured_registered_and_special_facades_do_not_get_paint(self):
        reg = self.pack.interior_registry
        for extras in ({"lm":"hikarie"}, {"n":"渋谷駅"}, {"facade_source":"surveyed"},
                       {"s":2}, {"id":"bldg_840056c1-4ff3-45cb-9401-4973f8fd5ed1"}):
            self.assertIsNone(ward._inferred_facade(self.record | extras, reg))
        self.assertIsNotNone(ward._inferred_facade(self.record, reg))
