import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import skill_effects  # noqa: E402
import skill_composition  # noqa: E402
import world_boss  # noqa: E402
import world_game  # noqa: E402
import world_runtime  # noqa: E402


class DummyTarget:
    def __init__(self, identifier="target"):
        self.identifier = identifier
        self.hp_damage = 0.0
        self.poise_damage = 0.0
        self.control = 0.0
        self.buffs = []

    def apply_hp_damage(self, amount):
        self.hp_damage += amount
        return amount

    def apply_poise_damage(self, amount):
        self.poise_damage += amount
        return amount

    def apply_control(self, seconds, _source, _payload):
        self.control += seconds
        return seconds

    def add_buff(self, modifier):
        self.buffs.append(modifier)


class SkillEffectTest(unittest.TestCase):
    def test_skill_specs_declare_required_channels(self):
        self.assertEqual(
            set(skill_effects.SPATIAL_SLASH.channels),
            {"hp_damage", "poise_damage", "terrain"},
        )
        self.assertEqual(
            set(skill_effects.GOLDEN_CHAIN.channels),
            {"control", "poise_damage"},
        )
        self.assertTrue({
            "hp_damage",
            "poise_damage",
            "control",
            "buff",
            "terrain",
            "movement",
            "summon",
        }.issubset(skill_effects.EFFECT_CHANNELS))
        for spec in (
            skill_effects.SPATIAL_SLASH,
            skill_effects.GOLDEN_CHAIN,
            skill_effects.BLACK_HOLE,
        ):
            self.assertIsNotNone(spec.vector_control)
        self.assertEqual(
            skill_effects.BLACK_HOLE.vector_control.mode,
            "attract",
        )

    def test_commands_are_once_per_cast_and_buffs_are_order_independent(self):
        def resolve(buff_first):
            target = DummyTarget()
            buffs = (
                skill_effects.SkillCommand(
                    "cast-a",
                    "target",
                    "buff",
                    source="slow",
                    payload=(
                        ("identifier", "slow"),
                        ("hp_multiplier", 1.2),
                    ),
                ),
                skill_effects.SkillCommand(
                    "cast-b",
                    "target",
                    "buff",
                    source="weak",
                    payload=(
                        ("identifier", "weak"),
                        ("hp_multiplier", 1.5),
                    ),
                ),
            )
            damage = skill_effects.SkillCommand(
                "cast-c",
                "target",
                "hp_damage",
                100.0,
                "test",
            )
            commands = (
                (*buffs, damage, damage)
                if buff_first
                else (*reversed(buffs), damage, damage)
            )
            engine = skill_effects.SkillEffectEngine()
            result = engine.apply(commands, {"target": target})
            return target, result

        left, left_result = resolve(True)
        right, right_result = resolve(False)
        self.assertAlmostEqual(left.hp_damage, 180.0)
        self.assertAlmostEqual(right.hp_damage, 180.0)
        self.assertEqual(left_result.skipped_duplicates, 1)
        self.assertEqual(right_result.skipped_duplicates, 1)

    def test_black_hole_uses_vector_quantity_as_mass_limit(self):
        light = skill_effects.attract_all_vectors(
            [(2.0, 3.0, 4.0), (4.0, 3.0, 4.0)],
            (0.0, 0.0, 0.0),
            384,
        )
        heavy = skill_effects.attract_all_vectors(
            [(2.0, 3.0, 4.0), (4.0, 3.0, 4.0)],
            (0.0, 0.0, 0.0),
            2896,
        )
        self.assertTrue(light.applied)
        self.assertTrue(any(
            sum(value * value for value in offset) > 0.0
            for offset in light.offsets
        ))
        self.assertFalse(heavy.applied)
        self.assertEqual(heavy.reason, "too-heavy")
        self.assertTrue(all(offset == (0.0, 0.0, 0.0) for offset in heavy.offsets))

    def test_black_hole_attaches_light_vectors_and_rejects_heavy_body(self):
        with tempfile.TemporaryDirectory() as directory:
            game = world_game.WorldGame(
                96,
                32,
                backend="raster",
                runtime_dir=directory,
            )
            try:
                light = game.world.monster
                heavy = game.world.boss
                game.cast_black_hole(center=light.center())
                self.assertEqual(light.vector_mode, "attract")
                self.assertEqual(
                    game.black_holes[0].affected,
                    {light.identifier},
                )
                game.black_holes.clear()
                game.cast_black_hole(center=heavy.center())
                self.assertIn(heavy.identifier, game.black_holes[0].rejected)
                self.assertNotEqual(heavy.vector_mode, "attract")
            finally:
                game.close()

    def test_spatial_curve_uses_press_camera_and_hard_range(self):
        camera = world_game.FlyCamera(position=(0.0, 5.0, 10.0), yaw=0.0, pitch=0.0)
        short = skill_effects.build_spatial_curve(
            camera,
            [(0.0, 0.0)],
            0.0,
        )
        long = skill_effects.build_spatial_curve(
            camera,
            [(0.0, 0.0), (0.18, 0.08), (0.34, -0.06)],
            1000.0,
        )
        camera.orbit(1.0, 0.2)
        self.assertAlmostEqual(short.path_distance, 10.0, places=3)
        self.assertLessEqual(long.path_distance, 32.0 + 1e-6)
        self.assertEqual(long.points[0], (0.0, 5.0, 10.0))
        self.assertGreater(long.points[-1][0], 1.0)
        self.assertGreater(
            max(
                math.dist(long.points[0], point)
                for point in long.points
            ),
            30.0,
        )


class SkillCompositionTest(unittest.TestCase):
    def test_named_combinations_are_order_independent(self):
        pairs = {
            ("spatial_slash", "golden_chain"): "time-slash",
            ("spatial_slash", "black_hole"): "gravity-cut",
            ("golden_chain", "black_hole"): "gravity-bind",
        }
        for components, identifier in pairs.items():
            forward = skill_composition.compose_skills(components)
            reverse = skill_composition.compose_skills(tuple(reversed(components)))
            self.assertEqual(forward, reverse)
            self.assertEqual(forward.identifier, identifier)
            self.assertTrue(forward.vector_controls)
            sigil, color = skill_composition.composite_visual(forward)
            self.assertTrue(sigil)
            self.assertRegex(color, r"^#[0-9a-fA-F]{6}$")

    def test_loadout_defaults_and_validation(self):
        document = world_runtime.default_loadout()
        self.assertEqual(document["left"], ["spatial_slash"])
        self.assertEqual(
            document["right"],
            ["golden_chain", "restore_heal"],
        )
        world_runtime.validate_loadout(document)
        invalid = dict(document)
        invalid["left"] = ["missing"]
        with self.assertRaises(ValueError):
            world_runtime.validate_loadout(invalid)


class BossCombatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = world_game.build_world()

    def make_game(self, directory):
        return world_game.WorldGame(
            120,
            40,
            backend="raster",
            runtime_dir=directory,
        )

    def test_world_contains_separate_boss_arena_armor_and_core(self):
        boss = self.world.boss
        self.assertGreaterEqual(self.world.stats["boss-glyphs"], 2500)
        self.assertLessEqual(self.world.stats["boss-glyphs"], 3000)
        self.assertEqual(boss.identifier, "sunfall-colossus")
        visible_height = (
            max(
                self.world.entity.glyphs[index].position[1]
                for index in boss.glyph_indexes
            )
            - boss.base_y
        )
        self.assertGreaterEqual(visible_height, 16.0)
        self.assertLessEqual(visible_height, 18.0)
        self.assertEqual(len(boss.armor), 3)
        self.assertTrue(boss.core_indexes)
        self.assertGreaterEqual(
            self.world.stats["arena-glyphs"],
            150,
        )

    def test_armor_break_opens_phase_two_and_poise_staggers(self):
        actor = self.world.boss
        actor.reset()
        for plate in actor.armor:
            actor.destroy_armor({actor.armor.index(plate)})
        self.assertEqual(actor.phase, 2)
        self.assertTrue(all(plate.destroyed for plate in actor.armor))
        actor.poise = 20.0
        actor.apply_poise_damage(50.0)
        self.assertEqual(actor.poise, 0.0)
        self.assertGreaterEqual(actor.stagger_remaining, 4.0)
        self.assertGreater(actor.hp_multiplier(), 1.0)

    def test_chain_interrupts_core_charge_and_boss_reset_restores_state(self):
        with tempfile.TemporaryDirectory() as directory:
            game = self.make_game(directory)
            try:
                boss = game.world.boss
                cx, cy, cz = boss.center()
                game.camera.position = (cx, cy, cz + 11.0)
                game.camera.yaw = 0.0
                game.camera.pitch = 0.0
                game.boss_controller.challenge_active = True
                game.boss_controller.charging_core = True
                game.boss_controller.charge_timer = 2.0
                game.cast_golden_chain()
                self.assertFalse(game.boss_controller.charging_core)
                self.assertGreaterEqual(boss.stagger_remaining, 4.0)
                self.assertGreater(boss.freeze_remaining, 0.0)
                self.assertEqual(boss.vector_mode, "bind")
                self.assertGreater(boss.vector_strength, 0.0)
                game.boss_controller.reset()
                self.assertEqual(boss.hp, boss.max_hp)
                self.assertEqual(boss.poise, boss.max_poise)
                self.assertTrue(all(not plate.destroyed for plate in boss.armor))
            finally:
                game.close()

    def test_spatial_slash_damages_boss_poise_and_breaks_one_armor(self):
        with tempfile.TemporaryDirectory() as directory:
            game = self.make_game(directory)
            try:
                boss = game.world.boss
                hp_before = boss.hp
                poise_before = boss.poise
                game.camera.position = (
                    boss.anchor[0],
                    boss.base_y + world_game.EYE_HEIGHT,
                    boss.anchor[1] + 22.0,
                )
                game.camera.yaw = 0.0
                game.camera.pitch = math.atan2(
                    boss.base_y + 13.0 - game.camera.position[1],
                    22.0,
                )
                game.fire_spatial_slash(180.0, gesture=[(0.0, 0.0)])
                self.assertLess(boss.hp, hp_before)
                self.assertLess(boss.poise, poise_before)
                self.assertEqual(boss.armor_intact, 2)
                self.assertTrue(boss.severed_parts)
                cut_indexes = [
                    index
                    for part in boss.severed_parts
                    for index in boss.part_glyphs.get(part, ())
                ]
                self.assertGreater(
                    np.linalg.norm(
                        game.rasterizer.offsets[cut_indexes],
                        axis=1,
                    ).max(),
                    0.0,
                )
            finally:
                game.close()

    def test_boss_body_reacts_to_slash_even_before_armor_breaks(self):
        with tempfile.TemporaryDirectory() as directory:
            game = self.make_game(directory)
            try:
                boss = game.world.boss
                game.camera.position = (
                    boss.anchor[0],
                    boss.base_y + world_game.EYE_HEIGHT,
                    boss.anchor[1] + 22.0,
                )
                game.camera.yaw = 0.0
                game.camera.pitch = 0.0
                hp_before = boss.hp
                game.fire_spatial_slash(180.0, gesture=[(0.0, 0.0)])
                self.assertEqual(boss.armor_intact, 3)
                self.assertLess(boss.hp, hp_before)
                self.assertTrue(
                    any(
                        part.startswith("boss-")
                        and not part.startswith("boss-armor-")
                        for part in boss.severed_parts
                    )
                )
            finally:
                game.close()

    def test_boss_enters_combat_quickly_and_issues_a_warning(self):
        with tempfile.TemporaryDirectory() as directory:
            game = self.make_game(directory)
            try:
                game.player_x = world_boss.ARENA_CENTER[0] + 12.0
                game.player_z = world_boss.ARENA_CENTER[1] + 4.0
                game.player_y = game.collision.ground_height(
                    game.player_x,
                    game.player_z,
                )
                game.camera.position = (
                    game.player_x,
                    game.player_y + world_game.EYE_HEIGHT,
                    game.player_z,
                )
                for _ in range(8):
                    game.update(0.08)
                self.assertTrue(game.challenge_active)
                self.assertIsNotNone(game.boss_controller.warning)
            finally:
                game.close()

    def test_curved_slash_visual_has_a_moving_head(self):
        with tempfile.TemporaryDirectory() as directory:
            game = self.make_game(directory)
            try:
                curve = skill_effects.build_spatial_curve(
                    game.camera,
                    [(0.0, 0.0), (0.08, 0.02), (0.16, -0.02)],
                    180.0,
                )
                game.slash_system.fire_curve(curve, emit=False)
                visual = game.slash_system.curves[0]
                self.assertEqual(visual.distance, 0.0)
                game.slash_system.update(0.04)
                self.assertGreater(visual.distance, 3.0)
                self.assertLessEqual(visual.distance, curve.path_distance)
                grid = game.render()
                bright = {
                    grid._resolve_color(color)
                    for color in ("#ffffff", "#ffe066", "#00f5ff")
                }
                self.assertGreater(
                    int(
                        sum(
                            np.count_nonzero(np.asarray(grid._colors) == color)
                            for color in bright
                        )
                    ),
                    0,
                )
            finally:
                game.close()

    def test_slash_identifies_and_separates_the_crossed_body_part(self):
        with tempfile.TemporaryDirectory() as directory:
            game = self.make_game(directory)
            try:
                warden = game.world.monster
                head_index = warden.part_glyphs["monster-head"][0]
                point = game.rasterizer.positions[head_index].astype(float)
                start = (float(point[0] - 1.8), float(point[1]), float(point[2]))
                end = (float(point[0] + 1.8), float(point[1]), float(point[2]))
                curve = skill_effects.SpatialCurve(
                    (start, end),
                    (math.dist(start, end),),
                    math.dist(start, end),
                )
                hit = next(
                    item
                    for item in game.roster.hit_curve(curve)
                    if item.actor is warden
                )
                self.assertIn("monster-head", hit.parts)
                before = game.rasterizer.offsets[
                    list(warden.part_glyphs["monster-head"])
                ].copy()
                game.roster.cut_hit(hit, curve)
                after = game.rasterizer.offsets[
                    list(warden.part_glyphs["monster-head"])
                ]
                self.assertGreater(np.linalg.norm(after - before, axis=1).max(), 0.3)
                self.assertIn("monster-head", warden.severed_parts)
            finally:
                game.close()

    def test_time_slash_locks_vectors_then_delivers_damage_and_poise(self):
        with tempfile.TemporaryDirectory() as directory:
            game = self.make_game(directory)
            try:
                boss = game.world.boss
                target = boss.center()
                game.camera.position = (
                    target[0],
                    target[1],
                    target[2] + 10.0,
                )
                game.camera.yaw = 0.0
                game.camera.pitch = 0.0
                composite = skill_composition.compose_skills(
                    ("golden_chain", "spatial_slash")
                )
                hp_before = boss.hp
                poise_before = boss.poise
                game.start_time_slash(
                    180.0,
                    gesture=[(0.0, 0.0)],
                    camera_snapshot=game.camera,
                    composite=composite,
                )
                self.assertEqual(composite.identifier, "time-slash")
                self.assertGreater(boss.time_lock_remaining, 2.0)
                self.assertEqual(boss.hp, hp_before)
                self.assertEqual(boss.poise, poise_before)
                self.assertFalse(game.slash_system.cuts)
                for _ in range(31):
                    game.update(0.08)
                self.assertLess(boss.hp, hp_before)
                self.assertLess(boss.poise, poise_before)
                self.assertFalse(game.pending_time_slashes)
            finally:
                game.close()

    def test_jump_avoids_quake_ring_but_grounded_player_is_hit(self):
        with tempfile.TemporaryDirectory() as directory:
            game = self.make_game(directory)
            try:
                boss = game.world.boss
                game.challenge_active = True
                game.boss_controller.challenge_active = True
                training = (boss.anchor[0], boss.base_y + 1.15, boss.anchor[1] + 3.0)
                warning = world_boss.BossWarning(
                    "quake",
                    (boss.anchor[0], boss.base_y, boss.anchor[1]),
                    (0.0, 0.0, 0.0),
                    22.0,
                    0.1,
                    0.09,
                )
                game.boss_controller.warning = warning
                hp_before = game.player_hp
                game.boss_controller.update(
                    0.02,
                    player_position=training,
                    ground_fn=game.collision.ground_height,
                    damage_player=game._damage_player,
                    in_arena=True,
                    rasterizer=game.rasterizer,
                )
                self.assertEqual(game.player_hp, hp_before)
                self.assertFalse(game.boss_controller.shockwaves)

                game.player_x = boss.anchor[0]
                game.player_z = boss.anchor[1]
                game.player_y = game.collision.ground_height(
                    game.player_x,
                    game.player_z,
                )
                grounded = (
                    game.player_x,
                    game.player_y,
                    game.player_z,
                )
                game.boss_controller.warning = world_boss.BossWarning(
                    "quake",
                    boss.center(),
                    (0.0, 0.0, 0.0),
                    22.0,
                    0.1,
                    0.09,
                )
                game.boss_controller.update(
                    0.02,
                    player_position=grounded,
                    ground_fn=game.collision.ground_height,
                    damage_player=game._damage_player,
                    in_arena=True,
                    rasterizer=game.rasterizer,
                )
                self.assertTrue(game.boss_controller.shockwaves)
                game.boss_controller.update(
                    0.02,
                    player_position=grounded,
                    ground_fn=game.collision.ground_height,
                    damage_player=game._damage_player,
                    in_arena=True,
                    rasterizer=game.rasterizer,
                )
                self.assertLess(game.player_hp, hp_before)
            finally:
                game.close()

    def test_player_iframes_death_and_respawn_preserve_fire_progress(self):
        with tempfile.TemporaryDirectory() as directory:
            game = self.make_game(directory)
            try:
                game.collected.add("south")
                damage = game._damage_player(25.0, (0.0, 0.0, 0.0))
                self.assertEqual(damage, 25.0)
                self.assertTrue(game.invulnerable_remaining > 0.0)
                self.assertEqual(
                    game._damage_player(25.0, (0.0, 0.0, 0.0)),
                    0.0,
                )
                game.invulnerable_remaining = 0.0
                game._damage_player(100.0, (0.0, 0.0, 0.0))
                self.assertEqual(game.mode, "dead")
                for _ in range(18):
                    game.update(0.08)
                self.assertEqual(game.mode, "playing")
                self.assertEqual(game.player_hp, world_game.PLAYER_MAX_HP)
                self.assertIn("south", game.collected)
            finally:
                game.close()

    def test_stone_heart_and_fastest_time_are_saved(self):
        with tempfile.TemporaryDirectory() as directory:
            game = self.make_game(directory)
            try:
                boss = game.world.boss
                game.challenge_active = True
                game.challenge_started = 5.0
                game.elapsed = 17.5
                boss.hp = 1.0
                boss.apply_hp_damage(1000.0)
                game._record_boss_victory()
                self.assertTrue(game.heart_available)
                game.player_x = game.heart_position[0]
                game.player_z = game.heart_position[2]
                game.camera.position = game.heart_position
                game._update_stone_heart()
                saved = world_runtime.load_save(game.save_path)
                self.assertTrue(saved["boss_defeated"])
                self.assertTrue(saved["first_heart_collected"])
                self.assertFalse(saved["heart_pending"])
                self.assertAlmostEqual(saved["fastest_time_seconds"], 12.5)
            finally:
                game.close()

    def test_completed_run_recalls_boss_on_next_launch(self):
        with tempfile.TemporaryDirectory() as directory:
            game = self.make_game(directory)
            try:
                game.save.update({
                    "boss_defeated": True,
                    "first_heart_collected": True,
                    "heart_pending": False,
                    "fastest_time_seconds": 12.5,
                })
                game._save_state()
            finally:
                game.close()

            revived = self.make_game(directory)
            try:
                self.assertTrue(revived.world.boss.alive)
                self.assertTrue(revived.world.boss.roster_visible)
                self.assertFalse(revived.save["boss_defeated"])
                self.assertTrue(revived.save["first_heart_collected"])
                self.assertEqual(revived.save["fastest_time_seconds"], 12.5)
            finally:
                revived.close()

    def test_loaded_gravity_combinations_cast_and_render(self):
        with tempfile.TemporaryDirectory() as directory:
            loadout = {
                "format": world_runtime.LOADOUT_FORMAT,
                "revision": 2,
                "left": ["spatial_slash", "black_hole"],
                "right": ["black_hole", "golden_chain"],
            }
            world_runtime.atomic_write_json(
                Path(directory) / "skill-loadout.json",
                loadout,
            )
            game = self.make_game(directory)
            try:
                game.configure_preview("boss-front")
                snapshot = world_game.FlyCamera(
                    position=game.camera.position,
                    yaw=game.camera.yaw,
                    pitch=game.camera.pitch,
                    fov_y=game.camera.fov_y,
                    near=game.camera.near,
                    far=game.camera.far,
                )
                game.use_skill(
                    "left",
                    180.0,
                    gesture=[(0.0, 0.0), (0.04, 0.01), (0.08, -0.01)],
                    camera_snapshot=snapshot,
                )
                for _ in range(45):
                    game.update(1.0 / 60.0)
                    game.render()
                game.use_skill("right")
                for _ in range(45):
                    game.update(1.0 / 60.0)
                    game.render()
                self.assertEqual(game.left_composite.identifier, "gravity-cut")
                self.assertEqual(game.right_composite.identifier, "gravity-bind")
            finally:
                game.close()


class RuntimeRosterTest(unittest.TestCase):
    def test_skill_loadout_hot_reloads_without_resetting_world(self):
        with tempfile.TemporaryDirectory() as directory:
            game = world_game.WorldGame(
                96,
                32,
                backend="raster",
                runtime_dir=directory,
            )
            try:
                game.player_x = 8.5
                game.player_z = 16.0
                document = {
                    "format": world_runtime.LOADOUT_FORMAT,
                    "revision": 2,
                    "left": ["spatial_slash", "golden_chain"],
                    "right": ["golden_chain", "black_hole"],
                }
                world_runtime.atomic_write_json(game.loadout_path, document)
                game._refresh_loadout()
                self.assertEqual(game.left_composite.identifier, "time-slash")
                self.assertEqual(game.right_composite.identifier, "gravity-bind")
                self.assertEqual((game.player_x, game.player_z), (8.5, 16.0))
            finally:
                game.close()

    def test_hot_reload_adds_character_without_resetting_player_or_cut(self):
        with tempfile.TemporaryDirectory() as directory:
            game = world_game.WorldGame(
                120,
                40,
                backend="raster",
                runtime_dir=directory,
            )
            try:
                source = next(
                    index
                    for index, glyph in enumerate(game.world.entity.glyphs)
                    if glyph.part == "building-wall"
                )
                game.cut_manager.cut(source)
                cuts_before = len(game.cut_manager.cuts)
                game.player_x = 7.25
                game.player_z = 19.5
                document = world_runtime.load_roster(game.roster_path, [])
                spawn = world_runtime.basic_spawn(
                    "thrall",
                    anchor=(30.0, -20.0),
                )
                document = world_runtime.next_roster(
                    document,
                    [*document["spawns"], spawn],
                )
                world_runtime.atomic_write_json(game.roster_path, document)
                game.roster.sync(force=True)
                self.assertIn(spawn["id"], game.roster.actors)
                self.assertEqual(game.player_x, 7.25)
                self.assertEqual(game.player_z, 19.5)
                self.assertEqual(len(game.cut_manager.cuts), cuts_before)
                self.assertEqual(
                    len(game.rasterizer.positions),
                    len(game.world.entity.glyphs)
                    + sum(
                        len(entity.glyphs)
                        for entity in game.roster.scene_entities
                    ),
                )
            finally:
                game.close()

    def test_dead_character_does_not_revive_from_hot_reload(self):
        with tempfile.TemporaryDirectory() as directory:
            game = world_game.WorldGame(
                96,
                32,
                backend="raster",
                runtime_dir=directory,
            )
            try:
                warden = game.world.monster
                warden.dead = True
                game.roster._sync_visibility()
                document = world_runtime.load_roster(game.roster_path, [])
                without = [
                    spawn
                    for spawn in document["spawns"]
                    if spawn["id"] != warden.identifier
                ]
                document = world_runtime.next_roster(document, without)
                world_runtime.atomic_write_json(game.roster_path, document)
                game.roster.sync(force=True)
                with_hidden = world_runtime.next_roster(document, document["spawns"])
                world_runtime.atomic_write_json(game.roster_path, with_hidden)
                game.roster.sync(force=True)
                self.assertTrue(warden.dead)
                self.assertFalse(game.rasterizer.active[list(warden.glyph_indexes)].any())
            finally:
                game.close()

    def test_semantic_plan_is_compiled_locally_and_invalid_plan_rejected(self):
        plan_path = HERE / "examples" / "semantic-plan" / "elf-caster.json"
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as directory:
            game = world_game.WorldGame(
                120,
                40,
                backend="raster",
                runtime_dir=directory,
            )
            try:
                document = world_runtime.load_roster(game.roster_path, [])
                spawn = world_runtime.custom_spawn(
                    plan,
                    anchor=(24.0, -4.0),
                )
                document = world_runtime.next_roster(
                    document,
                    [*document["spawns"], spawn],
                )
                world_runtime.atomic_write_json(game.roster_path, document)
                game.roster.sync(force=True)
                self.assertIn(spawn["id"], game.roster.actors)
                self.assertTrue(game.roster.scene_entities)
                invalid = dict(plan)
                invalid["primitives"] = []
                invalid_spawn = world_runtime.basic_spawn(
                    "thrall",
                    anchor=(0.0, 0.0),
                )
                invalid_spawn.update({
                    "preset": "custom",
                    "plan": invalid,
                })
                invalid_document = {
                    "format": world_runtime.ROSTER_FORMAT,
                    "revision": 9,
                    "spawns": [invalid_spawn],
                }
                with self.assertRaises(ValueError):
                    world_runtime.validate_roster(invalid_document)
            finally:
                game.close()


if __name__ == "__main__":
    unittest.main()
