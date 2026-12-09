import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import semantic_plan  # noqa: E402
import semantic_composition  # noqa: E402


class SemanticPlanTest(unittest.TestCase):
    def test_schema_explains_primitive_affordances(self):
        schema = semantic_plan.plan_schema()
        self.assertEqual(schema["format"], semantic_plan.PLAN_FORMAT)
        self.assertIn("boiler", schema["primitives"]["cylinder"]["affordances"])
        self.assertIn("seal", schema["primitives"]["disc"]["affordances"])
        self.assertTrue(schema["visual_contract"]["required"])

    def test_all_example_plans_satisfy_the_shared_visual_contract(self):
        paths = sorted((HERE / "examples" / "semantic-plan").glob("*.json"))
        self.assertTrue(paths)
        for path in paths:
            with self.subTest(plan=path.name):
                plan = json.loads(path.read_text(encoding="utf-8"))
                self.assertIs(semantic_plan.validate_plan(plan), plan)

    def test_compact_plan_compiles_to_queryable_glyph_geometry(self):
        path = (
            HERE / "examples" / "semantic-plan"
            / "orbital-crawler.json"
        )
        plan = json.loads(path.read_text(encoding="utf-8"))
        asset = semantic_plan.compile_plan(plan)
        self.assertTrue(asset.entity.glyphs)
        self.assertEqual(
            {part["id"] for part in asset.document["parts"]},
            {"shell", "leg-left", "leg-right", "halo"},
        )
        self.assertIn(
            "limb-wave",
            {action["id"] for action in asset.document["actions"]},
        )
        glyph = asset.entity.glyphs[0]
        description = semantic_composition.describe_glyph(
            asset.entity, asset.document, 0,
        )
        self.assertEqual(description["part"]["id"], glyph.part)

    def test_unknown_primitive_is_rejected(self):
        with self.assertRaises(ValueError):
            semantic_plan.validate_plan({
                "format": semantic_plan.PLAN_FORMAT,
                "entity": {
                    "id": "bad",
                    "name": "bad",
                    "kind": "test",
                    "material": "none",
                },
                "composition": {
                    "category": "animal",
                    "behavior": "idle",
                    "collision": "ellipse",
                },
                "primitives": [{"op": "arbitrary-python"}],
            })

    def test_unknown_visual_part_is_rejected_with_actionable_message(self):
        plan = {
            "format": semantic_plan.PLAN_FORMAT,
            "entity": {
                "id": "unstyled",
                "name": "Unstyled",
                "kind": "generated",
                "material": "none",
                "description": "No semantic visual metadata.",
            },
            "composition": {
                "category": "prop",
                "behavior": "static",
                "collision": "box",
            },
            "primitives": [{
                "op": "box",
                "center": [0, 0, 0],
                "size": [2, 2, 2],
                "part": "mystery-object",
            }],
        }
        with self.assertRaisesRegex(
            ValueError,
            "unknown visual material parts: mystery-object",
        ):
            semantic_plan.validate_plan(plan)


if __name__ == "__main__":
    unittest.main()
