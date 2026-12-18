"""Stable material IDs, future reservations and real battle-surface reversibility."""
import hashlib
from types import SimpleNamespace
import unittest

import numpy as np

import battle_surface_materials as battle
import shibuya_surfaces as surfaces
from surface_catalog import (
    BASE_IDS, CATALOG_CAPACITY, DISTRICT, LEGACY, PACKS, URBAN_ROWS,
    SurfaceLayout, ThemePack, registry,
)


class SurfaceCatalogTest(unittest.TestCase):
    def test_original_wire_order_including_placeholders(self):
        # Fingerprint of all 1024 (base,finish) names on 92984e98 in wire order.
        pairs = "\n".join(a + "/" + b for a, b in surfaces.MATERIALS)
        self.assertEqual(hashlib.sha256(pairs.encode()).hexdigest(),
                         "3a331cc5d2698ca9bbd9dcc6275b9ea7c7b33bfa060acd9d422801193ee0ff26")
        self.assertEqual(len(BASE_IDS), 127)
        self.assertEqual(len(URBAN_ROWS), 8)
        for page, row in enumerate(URBAN_ROWS):
            self.assertNotIn(127, row)
            for key, base in BASE_IDS.items():
                slot = page * 128 + base
                self.assertEqual(row[base], slot)
                self.assertEqual(PACKS["urban"].entries[slot], (key, surfaces.FINISHES[page]))
            with self.assertRaises(ValueError):
                PACKS["urban"].district_id(page * 128 + 127)

    def test_reserved_themes_have_no_wire_aliases(self):
        self.assertEqual(CATALOG_CAPACITY, 2048)
        for key, first in (("nature", 1024), ("magic", 1536)):
            pack = PACKS[key]
            self.assertEqual((pack.first, pack.capacity, pack.entries), (first, 512, ()))
            with self.assertRaises(ValueError):
                pack.catalog_id(0)
            # Even when authored, 1024 must not turn into material 0 + a crack.
            future = ThemePack(key, first, 512, (("fixture", "plain"),))
            self.assertEqual(future.catalog_id(0), first)
            with self.assertRaises(ValueError):
                future.district_id(0)
        with self.assertRaises(ValueError):
            SurfaceLayout(7, 11, 13)
        with self.assertRaises(ValueError):
            PACKS["urban"].catalog_id(-1)

    def test_invalid_manifests_are_rejected_before_scene_load(self):
        for bad in (ThemePack("urban", 1024, 8), ThemePack("other", 1023, 2),
                    ThemePack("other", 2047, 2)):
            with self.subTest(pack=bad), self.assertRaises(ValueError):
                registry((bad, PACKS["urban"]), CATALOG_CAPACITY)
        for records in ((("a", "b"), ("a", "b")), (("a", ""),), (None,) * 3):
            with self.subTest(records=records), self.assertRaises(ValueError):
                ThemePack("bad", 0, 2, records)

    def test_all_finish_crack_state_combinations_round_trip(self):
        # Reserved codes remain decodable on the wire for compatibility.
        words = np.arange(65536, dtype=np.uint16)
        cracks = ((words >> 10) & 3).astype(np.uint8)
        self.assertEqual(surfaces.pack_surfaces(words ^ 0x0C00, cracks), words.astype("<u2").tobytes())
        for layout, mask, shift in ((LEGACY, 255, 10), (DISTRICT, 127, 12)):
            updated = layout.replace_base(words, 114, 4)
            np.testing.assert_array_equal(updated, (words & (65535 ^ mask)) | 114 | (4 << shift))

    def test_scorch_cut_residue_and_restore_keep_finish_and_cracks(self):
        for extended, shift, crack in ((False, 10, 8), (True, 12, 10)):
            pages = range(8) if extended else [0]
            words = np.array([base | (page << 7) | (3 << crack) | (2 << shift)
                              for page in pages for base in (8, 24, 0)], dtype=np.uint16)
            n = len(words)
            colors = np.arange(n, dtype=np.uint32) + 0x776655
            raster = SimpleNamespace(colors=colors.copy(), offsets=np.zeros((n, 3), np.float32),
                                     positions=np.zeros((n, 3), np.float32))
            game = SimpleNamespace(_vector_material=words.copy(), _extended_surfaces=extended, rasterizer=raster)
            idx = np.arange(n)
            self.assertEqual(battle.apply_fuga_scorch_surface(game, idx, (0, 0, 0), 8), n)
            self.assertFalse(np.array_equal(raster.colors, colors))
            self.assertEqual(battle.apply_shrine_slash_surface(game, idx), n)
            bases = np.tile(np.array([114, 113, 118], np.uint16), len(pages))
            np.testing.assert_array_equal(game._vector_material, (words & 0xFF80) | bases | (5 << shift))
            self.assertEqual(battle.apply_purple_afterglow_surface(game, idx), n)
            np.testing.assert_array_equal(game._vector_material, (words & 0xFF80) | 126 | (13 << shift))
            game._battle_mat_dirty.clear()
            self.assertEqual(battle.restore_battle_surfaces(game), n)
            np.testing.assert_array_equal(game._vector_material, words)
            np.testing.assert_array_equal(raster.colors, colors)
            self.assertEqual(game._battle_mat_dirty, set(range(n)))
