"""The opt-in Ward geometry belongs to a new round, never to shared pack caches."""
import math
import unittest
import numpy as np

from building_frames import FrameIndex
import shibuya_ward_battle as ward


class WardRectangleLayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.legacy = ward.ShibuyaWardPack.load()
        cls.pilot = cls.legacy.oriented_session(0., 12.)

    def test_palette_stable_and_bounded(self):
        other = self.legacy.oriented_session(0., 12.)
        self.assertEqual(self.pilot.oriented_owners, other.oriented_owners)
        self.assertGreaterEqual(len(other.frame_bases), 3)
        self.assertLessEqual(len(other.frame_bases), 16)
        np.testing.assert_array_equal(self.pilot.frame_bases, other.frame_bases)
        self.assertIsNone(self.legacy.oriented_owners)
        self.assertIsNot(self.legacy._compiled_cache, self.pilot._compiled_cache)
        self.assertIsNot(other._compiled_cache, self.pilot._compiled_cache)

    def test_recompile_stable_ordinals_and_surface_bounds(self):
        checked = set()
        for ck,chunk in self.pilot.raw_chunks.items():
            for rec in chunk.get("b", ()):
                bk = self.pilot.oriented_owners.get(rec["id"])
                if not bk:
                    continue
                meta, xyz, _, _, mat, sizes, _ = self.pilot._compile_ward_building(rec, ck)
                if not meta.frame_key:
                    continue  # if the coarser layout is too thin it must stay legacy
                self.assertEqual(meta.frame_key, bk)
                copied = self.pilot._compile_ward_building(dict(rec), ck)
                np.testing.assert_array_equal(xyz, copied[1])
                np.testing.assert_array_equal(mat, copied[4])
                basis = self.pilot.frame_bases[bk][::2, ::2]
                uv = xyz[:, ::2] @ basis.T
                ring = np.asarray(meta.footprint_ring) @ basis.T
                # VEC1 uses a quantized common width. Half an encoded unit is
                # below six millimetres; survey tolerance is another 1.2 cm.
                half = np.round(float(sizes[0]) * 255/6)*3/255
                np.testing.assert_allclose(uv.min(0)-half,ring.min(0),atol=.018)
                np.testing.assert_allclose(uv.max(0)+half,ring.max(0),atol=.018)
                checked.add(bk)
        self.assertGreaterEqual(len(checked),2)

    def test_recycling_slots_and_empty_spans(self):
        half = np.array([1.,2.,1.,2.,2.,0.])
        bases = self.pilot.frame_bases
        a = FrameIndex.from_ranges(bases, [[2,5,2]], half)
        b = FrameIndex.from_ranges(bases, [[0,3,1]], half)
        self.assertEqual(b.keys.tolist(),[1,1,1,0,0,0])
        self.assertEqual(a.keys.tolist(),[0,0,2,2,2,0])
        self.assertTrue(math.isfinite(b.half_max))
        self.assertFalse(FrameIndex.from_ranges(bases, [],half).keys.any())

if __name__ == "__main__":
    unittest.main()
