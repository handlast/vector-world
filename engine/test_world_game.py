import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import world_game  # noqa: E402


class FlyCameraTest(unittest.TestCase):
    def test_zero_yaw_looks_down_negative_z(self):
        camera = world_game.FlyCamera(position=(0, 5, 10))
        eye, forward, right, up = camera.basis()
        self.assertEqual(eye, (0, 5, 10))
        self.assertAlmostEqual(forward[0], 0.0, places=6)
        self.assertLess(forward[2], -0.99)
        self.assertAlmostEqual(sum(a * b for a, b in zip(right, up)), 0.0)

    def test_pitch_is_bounded(self):
        camera = world_game.FlyCamera(position=(0, 0, 0))
        camera.orbit(0, 100)
        self.assertLessEqual(abs(camera.pitch), 1.28)


class WorldCollisionTest(unittest.TestCase):
    def setUp(self):
        self.colliders = (
            world_game.BoxCollider(4.0, -4.0, 2.0, 2.0, "house"),
            world_game.CircleCollider(-5.0, 5.0, 1.0, "tree"),
        )
        self.collision = world_game.WorldCollision(self.colliders)

    def test_bridge_is_walkable_over_deep_water(self):
        self.assertFalse(self.collision.blocked(0.0, 23.0))
        self.assertGreater(
            world_game.ground_height(0.0, 23.0),
            world_game.WATER_Y,
        )

    def test_deep_water_off_bridge_is_blocked(self):
        self.assertTrue(
            self.collision.blocked(20.0, world_game.river_center(20.0))
        )

    def test_building_and_tree_colliders_block(self):
        self.assertTrue(self.collision.blocked(4.0, -4.0))
        self.assertTrue(self.collision.blocked(-5.0, 5.0))

    def test_cut_holes_change_floor_and_open_structures(self):
        self.collision.add_hole(1, 4.0, -4.0, 4.0, "structure")
        self.assertFalse(self.collision.blocked(4.0, -4.0))
        self.collision.remove_hole(1)
        bridge_before = self.collision.ground_height(0.0, 23.0)
        self.collision.add_hole(2, 0.0, 23.0, 3.0, "bridge")
        self.assertLess(self.collision.ground_height(0.0, 23.0), bridge_before)
        self.assertFalse(self.collision.blocked(0.0, 23.0))


class WorldGenerationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = world_game.build_world()

    def test_required_scene_features_are_generated(self):
        stats = self.world.stats
        self.assertGreaterEqual(stats["ground"], 4000)
        self.assertGreaterEqual(stats["water"], 250)
        self.assertGreaterEqual(stats["building-wall"], 1000)
        self.assertGreaterEqual(stats["tree-crown"], 500)
        self.assertEqual(stats["houses"], 6)
        self.assertGreaterEqual(stats["trees"], 40)
        self.assertEqual(len(self.world.shards), 5)
        self.assertEqual(stats["visual-unknown-material-count"], 0)
        self.assertEqual(stats["visual-material-warnings"], [])
        self.assertGreater(max(glyph.position[1] for glyph in self.world.entity.glyphs), 25.0)

    def test_all_glyphs_are_owned_by_generated_parts(self):
        self.assertEqual(
            len(self.world.entity.glyphs),
            self.world.stats["total-glyphs"],
        )
        self.assertTrue(all(glyph.part for glyph in self.world.entity.glyphs))

    def test_new_agent_material_names_receive_generic_visual_ids(self):
        glyphs = tuple(
            world_game.glyph_vectors.GlyphVector(
                (float(index), 1.0, -8.0),
                (0.0, 0.0, 1.0),
                "*",
                "#ffffff",
                part=part,
            )
            for index, part in enumerate((
                "forest-canopy",
                "dragon-armor-left",
                "magic-portal",
                "unknown-prop",
            ))
        )
        entity = SimpleNamespace(glyphs=glyphs)
        arrays = world_game.CoverageRasterizer._glyph_arrays(entity)
        coverage = arrays[5]
        part_ids = arrays[6]
        expected = (
            world_game.MATERIAL_PART_IDS["vegetation"],
            world_game.MATERIAL_PART_IDS["armor"],
            world_game.MATERIAL_PART_IDS["effect"],
            world_game.MATERIAL_PART_IDS["unknown"],
        )
        self.assertEqual(tuple(part_ids), expected)
        self.assertAlmostEqual(
            float(coverage[0]),
            world_game.visual_director.PROFILES["vegetation"].coverage,
        )

    def test_agent_materials_reach_composited_frame(self):
        columns, rows = 64, 36
        camera = world_game.FlyCamera(
            position=(0.0, 0.0, 0.0),
            pitch=0.0,
            far=100.0,
        )
        glyphs = (
            world_game.glyph_vectors.GlyphVector(
                (0.0, 0.0, -24.0),
                (0.0, 0.0, 1.0),
                "A",
                "#b07040",
                part="dragon-armor-left",
            ),
            world_game.glyph_vectors.GlyphVector(
                (6.0, 0.0, -24.0),
                (0.0, 0.0, 1.0),
                "*",
                "#fff0a0",
                part="magic-portal",
            ),
        )
        rasterizer = world_game.CoverageRasterizer(
            SimpleNamespace(glyphs=glyphs)
        )
        depth, colors, alphas, char_codes, parts = rasterizer.render(
            camera,
            columns,
            rows,
            2.0,
        )
        background = np.full(columns * rows, 0x00101010, dtype=np.uint32)
        background_alpha = np.full(columns * rows, 24, dtype=np.uint8)
        chars = np.full(columns * rows, ord(" "), dtype=np.uint16)
        glyph_colors = np.zeros(columns * rows, dtype=np.uint32)
        glyph_alpha = np.zeros(columns * rows, dtype=np.uint8)

        visible = world_game.visual_director.compose_coverage(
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
            world_game.PART_SHADE,
            world_game.PART_DETAIL,
            world_game.NO_BLOCK_MASK,
            world_game.RIM_MASK,
            world_game.RIM_RGB,
        )

        armor_cells = np.flatnonzero(
            parts == world_game.MATERIAL_PART_IDS["armor"]
        )
        effect_cells = np.flatnonzero(
            parts == world_game.MATERIAL_PART_IDS["effect"]
        )
        self.assertGreater(visible, 1)
        self.assertTrue(len(armor_cells))
        self.assertTrue(len(effect_cells))
        self.assertTrue(np.all(background_alpha[armor_cells] == 255))
        self.assertTrue(np.all(background_alpha[effect_cells] == 24))
        self.assertTrue(np.all(background[armor_cells] != 0x00101010))

    def test_sky_background_has_a_depth_cued_gradient(self):
        game = world_game.WorldGame(120, 40, backend="raster")
        try:
            grid = game.render()
            colors = np.frombuffer(grid._bg_colors, dtype="<u4").reshape(
                grid.rows,
                grid.cols,
            )
            self.assertGreater(len(np.unique(colors[:, 0])), 6)
            self.assertNotEqual(int(colors[0, 0]), int(colors[grid.rows // 2, 0]))
            self.assertTrue(
                np.all(np.frombuffer(grid._bg_alpha, dtype=np.uint8) > 0)
            )
        finally:
            game.close()

    def test_sky_star_pattern_reuses_its_69_phase_cycle(self):
        game = world_game.WorldGame(64, 24, backend="cpu")
        try:
            game.elapsed = 0.0
            game._draw_sky()
            chars = bytes(game.grid._chars)
            colors = bytes(game.grid._colors)
            alphas = bytes(game.grid._alpha)

            game.elapsed = 34.5
            game._draw_sky()

            self.assertEqual(bytes(game.grid._chars), chars)
            self.assertEqual(bytes(game.grid._colors), colors)
            self.assertEqual(bytes(game.grid._alpha), alphas)
            self.assertEqual(set(game._star_patterns), {0})
        finally:
            game.close()

    def test_game_can_collect_all_fires_and_win(self):
        game = world_game.WorldGame(96, 32, backend="cpu")
        try:
            for identifier, _label, x, z in game.world.shards:
                game.player_x = x
                game.player_z = z
                game.player_y = world_game.ground_height(x, z)
                game.camera.position = (
                    x,
                    game.player_y + world_game.EYE_HEIGHT,
                    z,
                )
                game.update(1 / 60)
            self.assertEqual(len(game.collected), 5)
            sx, sz = game.world.shrine
            game.player_x = sx + 2.4
            game.player_z = sz
            game.player_y = world_game.ground_height(game.player_x, game.player_z)
            game.update(1 / 60)
            self.assertEqual(game.mode, "won")
        finally:
            game.close()

    def test_cpu_fallback_keeps_normal_slash_collision(self):
        directory = tempfile.TemporaryDirectory(prefix="world-game-cpu-")
        self.addCleanup(directory.cleanup)
        game = world_game.WorldGame(
            96,
            32,
            backend="cpu",
            runtime_dir=Path(directory.name),
        )
        try:
            actor = game.roster.actors["sunfall-colossus"]
            positions = np.asarray([
                game.world.entity.glyphs[int(index)].position
                for index in actor.glyph_indexes
            ], dtype=np.float32)
            center = positions.mean(axis=0)
            curve = world_game.skill_effects.SpatialCurve(
                points=(
                    tuple(center - np.asarray((5.0, 0.0, 0.0))),
                    tuple(center + np.asarray((5.0, 0.0, 0.0))),
                ),
                segment_lengths=(10.0,),
                path_distance=10.0,
            )
            hits = game.roster.hit_curve(curve, half_width=2.0)
            self.assertTrue(any(hit.actor is actor for hit in hits))
            before = actor.hp
            game._apply_slash_hits(curve, hits)
            self.assertLess(actor.hp, before)
        finally:
            game.close()

    def test_data_fracture_hides_and_restores_vector_chunk(self):
        demo = self.world.destructible
        rasterizer = SimpleNamespace(
            active=np.ones(len(self.world.entity.glyphs), dtype=np.bool_)
        )
        effect = world_game.DataDamageEffect(demo, self.world.entity)
        message = effect.trigger(
            rasterizer,
            (demo.center[0], demo.base_y + world_game.EYE_HEIGHT, demo.center[1]),
        )
        self.assertIn("fracture", message)
        self.assertFalse(rasterizer.active[list(effect.hidden)].any())
        for _ in range(440):
            effect.update(1 / 60, rasterizer)
        self.assertEqual(effect.state, "ready")
        self.assertTrue(rasterizer.active[list(effect.hidden)].all())

    def test_spatial_cut_protects_ground_and_reaches_other_materials(self):
        ground_source = next(
            index
            for index, glyph in enumerate(self.world.entity.glyphs)
            if glyph.part == "ground"
        )
        ground_raster = world_game.CoverageRasterizer(self.world.entity)
        ground_collision = world_game.WorldCollision(self.world.colliders)
        ground_manager = world_game.SpatialCutManager(
            self.world.entity,
            ground_raster,
            ground_collision,
        )
        self.assertIn(
            "anchored",
            ground_manager.cut(ground_source),
        )
        self.assertFalse(ground_manager.cuts)
        self.assertFalse(ground_collision.holes)

        for part in ("water", "bridge-deck", "building-wall"):
            source = next(
                index
                for index, glyph in enumerate(self.world.entity.glyphs)
                if glyph.part == part
            )
            rasterizer = world_game.CoverageRasterizer(self.world.entity)
            collision = world_game.WorldCollision(self.world.colliders)
            manager = world_game.SpatialCutManager(
                self.world.entity,
                rasterizer,
                collision,
            )
            message = manager.cut(source, extra_radius=1.5)
            self.assertIn("Spatial cut", message)
            self.assertTrue(manager.cuts)
            self.assertEqual(len(collision.holes), 1)
            self.assertGreaterEqual(
                manager.cuts[0].radius,
                world_game._cut_radius(part) + 1.5,
            )
            self.assertFalse(rasterizer.active[list(manager.cuts[0].hidden)].any())
            for _ in range(440):
                manager.update(1 / 60, (0.0, 0.0, 0.0))
            self.assertFalse(manager.cuts)
            self.assertTrue(rasterizer.active.all())
            self.assertFalse(collision.holes)

    def test_golden_chain_freezes_monster_and_draws_effect(self):
        game = world_game.WorldGame(120, 40, backend="raster")
        try:
            cx, cy, cz = game.monster_controller.center
            game.camera.position = (cx, cy, cz + 10.0)
            game.camera.yaw = 0.0
            game.camera.pitch = 0.0
            game.cast_golden_chain()
            self.assertTrue(game.monster_controller.frozen)

            grid = game.render()
            gold = grid._resolve_color("#ffd66d")
            self.assertGreater(
                int(np.count_nonzero(np.asarray(grid._colors) == gold)),
                20,
            )

            remaining = game.monster_controller.freeze_remaining
            game.update(0.05)
            self.assertAlmostEqual(
                game.monster_controller.freeze_remaining,
                remaining - 0.05,
            )
            game.monster_controller.update(6.1)
            self.assertFalse(game.monster_controller.frozen)
        finally:
            game.close()

        cpu_game = world_game.WorldGame(64, 24, backend="cpu")
        try:
            self.assertIsNone(cpu_game.rasterizer)
            cpu_game.monster_controller.update(1 / 60)
        finally:
            cpu_game.close()

    def test_auto_backend_promotes_only_large_raster_scenes(self):
        game = world_game.WorldGame(96, 32, backend="raster")
        try:
            game.backend_requested = "auto"
            fake_gpu = SimpleNamespace(availability=lambda: (True, "test"))
            with patch.dict(sys.modules, {"gpu_coverage": fake_gpu}):
                game._maybe_enable_adaptive_gpu()
                self.assertFalse(game.rasterizer.gpu_requested)

                game.rasterizer.positions = np.zeros(
                    (world_game.AUTO_GPU_MIN_GLYPHS, 3),
                    dtype=np.float32,
                )
                game._maybe_enable_adaptive_gpu()
        finally:
            game.close()
        self.assertTrue(game.rasterizer.gpu_requested)
        self.assertEqual(game.backend, "gpu")
        self.assertIn(f"{world_game.AUTO_GPU_MIN_GLYPHS:,}", game.backend_detail)

    def test_curved_cut_is_permanent_and_leaves_immune_monster_intact(self):
        game = world_game.WorldGame(120, 40, backend="raster")
        try:
            slash = game.slash_system
            source = next(
                index
                for index, glyph in enumerate(self.world.entity.glyphs)
                if glyph.part == "building-wall"
            )
            position = slash.rasterizer.positions[source]
            curve = world_game.skill_effects.SpatialCurve(
                points=(
                    tuple(position - np.asarray((4.0, 0.0, 0.0))),
                    tuple(position + np.asarray((4.0, 0.0, 0.0))),
                ),
                segment_lengths=(8.0,),
                path_distance=8.0,
            )
            self.assertGreater(slash.emit_curve(curve, half_width=2.2), 0)
            self.assertTrue(slash.cuts)
            cut = slash.cuts[0]
            self.assertTrue(slash.claimed[cut.indices].all())
            for index in cut.indices:
                self.assertNotIn(
                    self.world.entity.glyphs[index].part,
                    world_game.PLANAR_SLASH_IMMUNE_PARTS,
                )

            for _ in range(300):
                slash.update(1 / 60)
            self.assertIn(cut, slash.cuts)
            self.assertTrue(cut.settled)
            self.assertGreater(
                float(np.linalg.norm(slash.rasterizer.offsets[cut.indices], axis=1).max()),
                0.0,
            )

            monster_index = game.world.monster.glyph_indexes[0]
            monster_position = slash.rasterizer.positions[monster_index]
            monster_curve = world_game.skill_effects.SpatialCurve(
                points=(
                    (
                        float(monster_position[0] - 4.0),
                        float(monster_position[1]),
                        float(monster_position[2]),
                    ),
                    (
                        float(monster_position[0] + 4.0),
                        float(monster_position[1]),
                        float(monster_position[2]),
                    ),
                ),
                segment_lengths=(8.0,),
                path_distance=8.0,
            )
            slash.emit_curve(monster_curve, half_width=3.0)
            monster_indices = list(game.world.monster.glyph_indexes)
            self.assertFalse(slash.claimed[monster_indices].any())
        finally:
            game.close()


if __name__ == "__main__":
    unittest.main()
