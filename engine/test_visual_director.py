import inspect
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np


HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import visual_director  # noqa: E402


class VisualDirectorTest(unittest.TestCase):
    def test_compose_coverage_keeps_its_public_signature(self):
        self.assertEqual(
            tuple(
                inspect.signature(
                    visual_director.compose_coverage
                ).parameters
            ),
            (
                "background_colors",
                "background_alpha",
                "grid_chars",
                "grid_colors",
                "grid_alpha",
                "depth",
                "colors",
                "alphas",
                "char_codes",
                "parts",
                "columns",
                "rows",
                "part_shade",
                "part_detail",
                "no_block_mask",
                "rim_mask",
                "rim_rgb",
            ),
        )

    def test_agent_authored_material_names_are_classified(self):
        cases = {
            "dragon-armor-left": "armor",
            "forest_canopy": "vegetation",
            "harbor-water": "water",
            "stone-floor": "terrain",
            "magic-portal": "effect",
            "tower-window": "accent",
            "shrine-base": "architecture",
            "bridge-rail": "structure",
            "boss-upper-arm-left": "boss-limb",
            "boss-torso": "boss-body",
            "mist-wolf": "creature",
            "unexpected-thing": "unknown",
        }
        for part, expected in cases.items():
            with self.subTest(part=part):
                self.assertEqual(
                    visual_director.classify_material(part),
                    expected,
                )

    def test_multilingual_agent_part_names_are_classified(self):
        cases = {
            "龙鳞护甲": "armor",
            "森林树冠": "vegetation",
            "港口水面": "water",
            "石质地面": "terrain",
            "魔法传送法阵": "effect",
            "塔楼窗户": "accent",
            "神殿基座": "architecture",
            "桥边栏杆": "structure",
            "雾狼生物": "creature",
            "未知几何": "unknown",
        }
        for part, expected in cases.items():
            with self.subTest(part=part):
                self.assertEqual(
                    visual_director.classify_material(part),
                    expected,
                )

    def test_character_limbs_have_stronger_hierarchy_than_bodies(self):
        for kind in ("creature", "boss"):
            with self.subTest(kind=kind):
                body = visual_director.PROFILES[f"{kind}-body"]
                limb = visual_director.PROFILES[f"{kind}-limb"]
                self.assertGreater(limb.shade, body.shade)
                self.assertGreater(
                    sum(limb.rim_rgb),
                    sum(body.rim_rgb),
                )

    def test_unknown_materials_keep_opaque_safe_defaults(self):
        profile = visual_director.material_profile("unexpected-thing")
        self.assertTrue(profile.occludes)
        self.assertGreaterEqual(profile.detail, 0.5)
        self.assertEqual(profile.rim_rgb, (1.0, 1.0, 1.0))
        self.assertEqual(visual_director.glyph_shade("unexpected-thing"), 1.0)
        self.assertEqual(
            visual_director.glyph_shade("dragon-armor-left"),
            1.0 + (visual_director.PROFILES["armor"].shade - 0.65) * 0.75,
        )

    def test_entity_context_resolves_agent_anatomy_and_magic_geometry(self):
        self.assertEqual(
            visual_director.classify_material("torso", "character/elf-mage"),
            "creature-body",
        )
        self.assertEqual(
            visual_director.classify_material("leg-left", "character/elf-mage"),
            "creature-limb",
        )
        self.assertEqual(
            visual_director.classify_material("glove-right", "character/elf-mage"),
            "creature-limb",
        )
        self.assertEqual(
            visual_director.classify_material(
                "unmapped-geometry",
                "magic/grand-circle",
            ),
            "effect",
        )
        self.assertEqual(
            visual_director.classify_material("carapace", "animal/crab"),
            "creature",
        )
        self.assertEqual(
            visual_director.classify_material("needle", "artifact/compass"),
            "structure",
        )
        entities = (
            SimpleNamespace(
                kind="character/elf-mage",
                material="silver hair and indigo cloth",
                name="",
                description="",
                glyphs=(SimpleNamespace(part="torso"),),
            ),
            SimpleNamespace(
                kind="magic/grand-circle",
                material="blue runes",
                name="",
                description="",
                glyphs=(SimpleNamespace(part="radial-spokes"),),
            ),
            SimpleNamespace(
                kind="generated",
                material="",
                name="可见角色",
                description="森林中的精灵人物",
                glyphs=(SimpleNamespace(part="torso"),),
            ),
        )
        report = visual_director.audit_entities(entities)
        self.assertEqual(report["unknown"], 0)
        self.assertEqual(
            report["categories"],
            {"creature-body": 2, "effect": 1},
        )

    def test_effects_and_thin_structure_do_not_block_backgrounds(self):
        for part in ("magic-portal", "bridge-rail", "torch-lamp"):
            with self.subTest(part=part):
                self.assertFalse(
                    visual_director.material_profile(part).occludes
                )

    def test_material_audit_exposes_unknown_agent_parts(self):
        report = visual_director.audit_materials((
            "stone-floor",
            "harbor-water",
            "dragon-armor-left",
            "mystery-symbol",
        ))
        self.assertEqual(report["total"], 4)
        self.assertEqual(report["unknown"], 1)
        self.assertAlmostEqual(report["unknown_ratio"], 0.25)
        self.assertEqual(report["categories"]["armor"], 1)
        self.assertEqual(report["warnings"], ["unknown material names"])

    def test_material_audit_requires_environment_and_focus(self):
        report = visual_director.audit_materials(("tree-branch",))
        self.assertEqual(report["warnings"], ["no visual focus material"])

    def test_shared_coverage_composer_handles_agent_material_slots(self):
        columns, rows = 4, 3
        size = columns * rows
        depth = np.full(size, -1.0e30, dtype=np.float32)
        depth[5] = -4.0
        colors = np.zeros(size, dtype=np.uint32)
        colors[5] = 0x00204080
        alphas = np.zeros(size, dtype=np.uint8)
        alphas[5] = 255
        char_codes = np.full(size, ord(" "), dtype=np.uint32)
        char_codes[5] = ord("#")
        parts = np.zeros(size, dtype=np.uint8)
        background = np.zeros(size, dtype=np.uint32)
        background_alpha = np.zeros(size, dtype=np.uint8)
        chars = np.full(size, ord(" "), dtype=np.uint16)
        glyph_colors = np.zeros(size, dtype=np.uint32)
        glyph_alpha = np.zeros(size, dtype=np.uint8)

        visible = visual_director.compose_coverage(
            background,
            background_alpha,
            chars,
            glyph_colors,
            glyph_alpha,
            depth,
            colors,
            alphas,
            char_codes,
            parts,
            columns,
            rows,
            np.asarray((0.8,), dtype=np.float32),
            np.asarray((1.0,), dtype=np.float32),
            np.asarray((False,), dtype=np.bool_),
            np.asarray((False,), dtype=np.bool_),
            np.asarray(((1.0, 1.0, 1.0),), dtype=np.float32),
        )

        self.assertEqual(visible, 1)
        self.assertNotEqual(int(background[5]), 0)
        self.assertEqual(int(background_alpha[5]), 255)
        self.assertEqual(int(chars[5]), ord("#"))

    def test_compiled_coverage_composer_matches_numpy_composer(self):
        columns, rows = 17, 9
        size = columns * rows
        rng = np.random.default_rng(7319)
        depth = np.full(size, -1.0e30, dtype=np.float32)
        visible = rng.random(size) > 0.28
        depth[visible] = rng.uniform(
            -20.0,
            20.0,
            int(visible.sum()),
        )
        colors = rng.integers(
            0,
            0x01000000,
            size=size,
            dtype=np.uint32,
        )
        alphas = rng.integers(0, 256, size=size, dtype=np.uint8)
        char_codes = rng.integers(
            ord("!"),
            ord("~") + 1,
            size=size,
            dtype=np.uint32,
        )
        parts = rng.integers(0, 6, size=size, dtype=np.uint8)
        part_shade = np.linspace(0.42, 1.18, 6, dtype=np.float32)
        part_detail = np.linspace(0.0, 1.0, 6, dtype=np.float32)
        no_block_mask = np.asarray(
            (False, False, False, True, True, False),
            dtype=np.bool_,
        )
        rim_mask = np.asarray(
            (False, True, True, False, True, False),
            dtype=np.bool_,
        )
        rim_rgb = np.linspace(
            0.9,
            1.35,
            18,
            dtype=np.float32,
        ).reshape(6, 3)

        def buffers():
            return (
                rng.integers(
                    0,
                    0x01000000,
                    size=size,
                    dtype=np.uint32,
                ),
                rng.integers(0, 256, size=size, dtype=np.uint8),
                np.zeros(size, dtype=np.uint16),
                np.zeros(size, dtype=np.uint32),
                np.zeros(size, dtype=np.uint8),
            )

        expected_buffers = buffers()
        actual_buffers = tuple(values.copy() for values in expected_buffers)
        common = (
            depth,
            colors,
            alphas,
            char_codes,
            parts,
            columns,
            rows,
            part_shade,
            part_detail,
            no_block_mask,
            rim_mask,
            rim_rgb,
        )
        expected_visible = visual_director._compose_coverage_numpy(
            *expected_buffers,
            *common,
        )
        actual_visible = visual_director._compose_coverage_kernel(
            *actual_buffers,
            *common,
        )

        self.assertEqual(actual_visible, expected_visible)
        for actual, expected in zip(actual_buffers, expected_buffers):
            np.testing.assert_array_equal(actual, expected)

    def test_frame_metrics_report_flat_and_structured_compositions(self):
        columns, rows = 6, 4
        size = columns * rows
        chars = np.full(size, ord("#"), dtype=np.uint16)
        alpha = np.full(size, 255, dtype=np.uint8)

        flat = visual_director.frame_metrics(
            np.zeros(size, dtype=np.uint32),
            np.zeros(size, dtype=np.uint32),
            alpha,
            chars,
            columns,
            rows,
        )
        self.assertIn("flat composition", flat["warnings"])

        backgrounds = np.asarray(
            [
                0x00102030 + (index % columns) * 20 + (index // columns) * 12
                for index in range(size)
            ],
            dtype=np.uint32,
        )
        colored = np.tile(
            np.asarray((0x0040E0FF, 0x00FFB030, 0x009050FF), dtype=np.uint32),
            size // 3 + 1,
        )[:size]
        structured = visual_director.frame_metrics(
            backgrounds,
            colored,
            alpha,
            chars,
            columns,
            rows,
        )
        self.assertGreater(structured["luminance_std"], flat["luminance_std"])
        self.assertGreater(structured["luminance_bands"], flat["luminance_bands"])
        self.assertGreater(structured["bright_accent_ratio"], 0.0)

    def test_numpy_postprocess_matches_compiled_kernel(self):
        columns, rows = 9, 6
        size = columns * rows
        background = (
            np.arange(size, dtype=np.uint32) * 17 + 0x00102030
        )
        glyphs = np.full(size, 0x00F0C040, dtype=np.uint32)
        alpha = np.full(size, 255, dtype=np.uint8)
        chars = np.full(size, ord("#"), dtype=np.uint16)
        chars[0] = ord("@")
        chars[-1] = ord("-")
        haze = np.linspace(0.0, 1.0, rows, dtype=np.float32)
        vignette = np.linspace(0.92, 1.0, size, dtype=np.float32)
        expected = background.copy()
        actual = background.copy()

        visual_director._apply_postprocess_kernel(
            expected,
            glyphs,
            alpha,
            chars,
            haze,
            vignette,
            columns,
            rows,
        )
        visual_director._apply_postprocess_numpy(
            actual,
            glyphs,
            alpha,
            chars,
            haze,
            vignette,
            columns,
            rows,
        )

        np.testing.assert_array_equal(actual, expected)


if __name__ == "__main__":
    unittest.main()
