import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

import chunk_culling
import scene_blueprint
import scene_destruction
import world_game


class SceneBlueprintAndCreationTest(unittest.TestCase):
    def test_shibuya_crossing_blueprint_loads_renders_and_destructs(self):
        with tempfile.TemporaryDirectory(prefix="shibuya-test-") as td:
            game = world_game.WorldGame(
                120,
                40,
                backend="raster",
                runtime_dir=Path(td),
                scene_id="shibuya_crossing",
            )
            try:
                self.assertIsNotNone(game.atmosphere)
                self.assertEqual(game.atmosphere.weather, "rain")
                self.assertIsNotNone(game.chunk_index)
                self.assertGreater(len(game.chunk_index.chunks), 1)
                self.assertGreater(len(game.collision.colliders), 5)

                grid = game.render()
                self.assertEqual(len(grid._chars), 120 * 40)

                # Blast a glass skyscraper base -> shatters glass, breaches collider, sculpts road crater
                target = (-22.0, 2.0, -16.0)
                hits = scene_destruction.destroy(game, "blast", target, 8.0, strength=1.35)
                self.assertGreater(hits, 0)
                self.assertTrue(game.collision.breached_colliders)
                self.assertTrue(game.collision.terrain_craters)

                for _ in range(70):
                    scene_destruction.update(game, 0.05)
                self.assertTrue(game.collision.rubble_surfaces)

                game.reset()
                self.assertFalse(game.collision.rubble_surfaces)
                self.assertFalse(game.collision.breached_colliders)
            finally:
                game.close()

    def test_material_durability_glass_vs_steel(self):
        with tempfile.TemporaryDirectory(prefix="mat-test-") as td:
            game = world_game.WorldGame(
                96,
                32,
                backend="raster",
                runtime_dir=Path(td),
                scene_id="shibuya_crossing",
            )
            try:
                # Test direct material damage, not structural support
                # fallout: an unsupported steel column can fall intact.
                glyphs = game.world.entity.glyphs
                glass = next(i for i, glyph in enumerate(glyphs) if "glass" in glyph.part)
                positions = game.rasterizer.positions
                center = tuple(map(float, positions[glass]))
                radius = 6.0
                within_steel_blast = np.linalg.norm(positions[:len(glyphs)] - center, axis=1) <= 5.0
                nearby_steel = [
                    i for i in np.flatnonzero(within_steel_blast)
                    if scene_destruction.classify_material(glyphs[i].part) == "steel"
                ]
                self.assertTrue(nearby_steel, "the fixture must expose steel to both shocks")

                count = scene_destruction.destroy(
                    game, "blast", center, radius, strength=0.35,
                    check_collapse=False, deform_ground=False,
                )
                self.assertGreater(count, 0)
                self.assertTrue(game._destruction_claimed[glass])
                self.assertFalse(game._destruction_claimed[nearby_steel].any())

                # The same geometry responds differently to a sufficiently
                # strong direct impact; steel wasn't merely out of range.
                game.reset()
                count = scene_destruction.destroy(
                    game, "blast", center, radius, strength=1.35,
                    check_collapse=False, deform_ground=False,
                )
                self.assertGreater(count, 0)
                self.assertTrue(game._destruction_claimed[glass])
                self.assertTrue(game._destruction_claimed[nearby_steel].all())
            finally:
                game.close()

    def test_spatial_chunk_frustum_culling_skips_behind_camera(self):
        # 2 clusters: one in front (+Z), one far behind (-Z)
        front = np.column_stack((np.zeros(200), np.zeros(200), np.full(200, 45.0))).astype(np.float32)
        back = np.column_stack((np.zeros(200), np.zeros(200), np.full(200, -75.0))).astype(np.float32)
        pts = np.concatenate((front, back), axis=0)
        idx = chunk_culling.SpatialChunkIndex(pts, chunk_size=32.0)
        vis = idx.visible_glyph_mask(cam_pos=(0.0, 5.0, 0.0), cam_forward=(0.0, 0.0, 1.0))
        self.assertTrue(np.all(vis[:200]))
        self.assertFalse(np.any(vis[200:]))

    def test_external_obj_mesh_prop_generates_box_collider(self):
        with tempfile.TemporaryDirectory(prefix="mesh-scene-") as td:
            td_p = Path(td)
            (td_p / "monolith.obj").write_text(
                "o monolith\nv -1 0 -1\nv 1 0 -1\nv 1 6 1\nv -1 6 1\nf 1 2 3 4\n",
                encoding="utf-8",
            )
            scene_json = td_p / "custom_arena.json"
            scene_json.write_text(
                json.dumps(
                    {
                        "scene_id": "custom_arena",
                        "name": "Custom OBJ Arena",
                        "terrain": "flat_city",
                        "extent": 30.0,
                        "props": [
                            {"kind": "mesh", "path": "monolith.obj", "x": 8.0, "z": -8.0, "height": 10.0, "sample_count": 400}
                        ],
                    }
                ),
                encoding="utf-8",
            )
            game = world_game.WorldGame(96, 32, backend="raster", runtime_dir=td_p, scene_path=scene_json)
            try:
                labels = [getattr(c, "label", "") for c in game.collision.colliders]
                self.assertIn("mesh-prop", labels)
            finally:
                game.close()


if __name__ == "__main__":
    unittest.main()
