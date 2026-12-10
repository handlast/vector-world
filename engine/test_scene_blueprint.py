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
    def test_shibuya_geometry_calibrates_the_100m_city_block(self):
        blueprint = scene_blueprint.load_scene_blueprint(
            scene_blueprint.DEFAULT_SCENES_DIR / "shibuya_crossing.json"
        )
        buildings = [
            prop for prop in blueprint.props
            if str(prop.get("kind")) in ("skyscraper", "midrise")
        ]
        footprint = sum(float(prop["width"]) * float(prop["depth"]) for prop in buildings)
        skyscraper_heights = sorted(
            float(prop["height"]) for prop in buildings if prop["kind"] == "skyscraper"
        )
        self.assertAlmostEqual(footprint / 10_000.0, 1.0296, places=4)
        self.assertEqual(skyscraper_heights[len(skyscraper_heights) // 2], 106.0)
        self.assertAlmostEqual(scene_destruction.CITY_BLOCK_SIDE_M, 100.0)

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
                # Weak shockwave (strength=0.35) should shatter fragile glass but spare steel pillars
                glass_idx = next(i for i, g in enumerate(game.world.entity.glyphs) if "glass" in g.part)
                gx, gy, gz = (float(v) for v in game.rasterizer.positions[glass_idx])
                hits_weak = scene_destruction.destroy(game, "blast", (gx, gy, gz), 6.0, strength=0.35)
                self.assertGreater(hits_weak, 0)
                claimed_parts = {
                    game.world.entity.glyphs[i].part
                    for i in np.flatnonzero(game._destruction_claimed)
                }
                self.assertTrue(any("glass" in p for p in claimed_parts))
                self.assertFalse(any("steel" in p for p in claimed_parts))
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
