"""Tests for data-driven architectural material assignment in Shibuya Ward."""
from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import patch

import numpy as np

import shibuya_ward_battle as ward
import ward_material_selector as wms
from surface_catalog import BASE_IDS

_VALID_BASE_IDS = frozenset(BASE_IDS.values())
_EMISSIVE_LAMP_NEON_IDS = frozenset(range(16, 24)) | frozenset(range(64, 72))


class WardMaterialSelectorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = ward.ShibuyaWardPack.load()

    def test_all_registered_families_use_valid_base_ids_and_evidence_tags(self):
        wms.validate_material_families()
        for style, families in wms.MATERIAL_FAMILIES.items():
            for fam in families:
                self.assertEqual(fam.evidence, wms.EVIDENCE_INFERRED)
                for role in (
                    "wall_slots",
                    "podium_slots",
                    "glass_slots",
                    "storefront_slots",
                    "roof_slots",
                    "structure_slots",
                ):
                    for slot in getattr(fam, role):
                        self.assertIn(slot, _VALID_BASE_IDS)
                        self.assertNotEqual(slot, 127)
                # Structural shell surfaces must not reuse neon/lamp emissive IDs.
                for role in ("wall_slots", "podium_slots", "roof_slots", "structure_slots"):
                    self.assertTrue(
                        _EMISSIVE_LAMP_NEON_IDS.isdisjoint(getattr(fam, role)),
                        f"{fam.family_id}.{role} (style {style}) contains emissive lamp/neon ID",
                    )

    def test_validator_rejects_reserved_overflow_empty_and_bad_evidence(self):
        valid_fam = wms.BuildingMaterialFamily(
            family_id="ok",
            wall_slots=(2,),
            podium_slots=(36,),
            glass_slots=(9,),
            storefront_slots=(97,),
            roof_slots=(5,),
            structure_slots=(24,),
        )
        bad_cases = (
            {0: (replace(valid_fam, wall_slots=(127,)),)},
            {0: (replace(valid_fam, wall_slots=(128,)),)},
            {0: (replace(valid_fam, roof_slots=()),)},
            {0: (replace(valid_fam, evidence="guess"),)},
        )
        for bad_table in bad_cases:
            with self.subTest(bad_table=bad_table), self.assertRaises(ValueError):
                wms.validate_material_families(bad_table)

    def test_selection_is_deterministic_and_independent_of_building_name(self):
        rec_a = {"id": "bldg_test_001", "s": 5, "h": 18.0}
        rec_b = {"id": "bldg_test_001", "s": 5, "h": 18.0, "n": "Some Shop"}
        first = wms.select_ward_building_materials(rec_a, "-1,-1")
        second = wms.select_ward_building_materials(rec_a, "-1,-1")
        named = wms.select_ward_building_materials(rec_b, "-1,-1")
        self.assertEqual(first, second)
        self.assertEqual(first, named)

    def test_real_chunk_coverage_expands_beyond_legacy_style_materials(self):
        bs = self.pack.raw_chunks["-1,-1"]["b"]
        unique_mats: set[int] = set()
        for rec in bs:
            _, _, _, _, mat, _, _ = self.pack._compile_ward_building(rec, "-1,-1")
            unique_mats.update(int(v) & 0x7F for v in np.unique(mat))
        # Legacy STYLE_MATERIALS only produced 7 IDs in chunk -1,-1.
        self.assertGreaterEqual(len(unique_mats), 20)
        self.assertTrue(unique_mats.issubset(_VALID_BASE_IDS))

    def test_special_roof_coating_respects_height_and_style(self):
        # Below the qualifying height regular roof candidates cannot leak slot 95.
        for fams in wms.MATERIAL_FAMILIES.values():
            for fam in fams:
                self.assertNotIn(95, fam.roof_slots)
        for style in range(8):
            for h in (1.6, 47.99, 48.0):
                ids = {wms.select_ward_building_materials(
                    {"id": f"bldg_{i}", "s": style, "h": h}, "0,0"
                ).roof for i in range(512)}
                self.assertEqual(95 in ids, h >= 48.0 and style in (1, 6))

    def test_every_glass_role_renders_and_breaks_as_glazing(self):
        import battle_surface_materials as battle
        # Use the real cut-surface handler, not duplicated classifications.
        from types import SimpleNamespace
        for families in wms.MATERIAL_FAMILIES.values():
            for fam in families:
                for role in ("glass_slots", "storefront_slots"):
                    ids = np.array(getattr(fam, role), dtype=np.uint16)
                    game = SimpleNamespace(_vector_material=ids.copy(), _extended_surfaces=True)
                    with self.subTest(family=fam.family_id, role=role):
                        battle.apply_shrine_slash_surface(game, np.arange(len(ids)))
                        np.testing.assert_array_equal(
                            game._vector_material & 127,
                            np.full(len(ids), battle.MAT_SHATTERED_GLASS),
                        )

    def test_material_assignment_orthogonal_to_inferred_facade_color(self):
        sample = next(
            b for b in self.pack.raw_chunks["-1,-1"]["b"]
            if b["s"] == 5 and not b.get("lm") and not b.get("n") and b["h"] > 13
        )
        compiled = self.pack._compile_ward_building(sample, "-1,-1")
        with patch.object(ward, "_inferred_facade", return_value=None):
            no_paint = self.pack._compile_ward_building(sample, "-1,-1")
        self.assertEqual(compiled[0], no_paint[0])
        for idx in (1, 2, 4, 5, 6):
            np.testing.assert_array_equal(compiled[idx], no_paint[idx])
        self.assertGreater(np.count_nonzero(compiled[3] != no_paint[3]), 0)


if __name__ == "__main__":
    unittest.main()
