"""Integration tests for Merlin, time rewind, healing, and restoration."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import merlin_boss  # noqa: E402
import skill_runtime  # noqa: E402
import world_boss  # noqa: E402
import world_game  # noqa: E402
import world_runtime  # noqa: E402


class MerlinBossTest(unittest.TestCase):
    @staticmethod
    def _actor():
        actor = merlin_boss.add_merlin(
            world_game._GeometryBuilder(),
            lambda _x, _z: 0.0,
            0.0,
            -15.0,
        )
        actor.combat_controller = merlin_boss.MerlinCombatController(actor)
        return actor

    def test_registration_and_geometry(self):
        merlin_boss.register_merlin()
        self.assertIn(
            merlin_boss.MERLIN_PRESET,
            world_runtime.PRESETS,
        )
        self.assertIn(
            merlin_boss.MERLIN_PRESET,
            world_boss.BOSS_PRESET_CATALOG,
        )
        actor = self._actor()
        self.assertEqual(actor.max_hp, merlin_boss.MERLIN_MAX_HP)
        self.assertEqual(actor.armor_intact, 2)
        self.assertIn("merlin-staff", actor.part_glyphs)
        self.assertIn("merlin-sigil-ring", actor.part_glyphs)
        self.assertTrue(actor.core_indexes)
        self.assertTrue(
            set(actor.core_indexes).issubset(
                actor.part_glyphs["merlin-head"]
            )
        )

    def test_ring_defense_combo_break_and_staff_sever(self):
        actor = self._actor()
        resisted = actor.resolve_skill_interaction(
            "arcane_impact",
            "magic_arcane",
            100.0,
        )
        self.assertAlmostEqual(resisted["effective_damage"], 35.0)
        self.assertEqual(
            actor.combat_controller.arcane_charge,
            25.0,
        )

        broken = actor.resolve_skill_interaction(
            "unlimited_void",
            "domain_expansion",
            100.0,
            is_domain=True,
        )
        self.assertGreater(broken["effective_damage"], 100.0)
        self.assertIn("merlin-ring-shattered", broken["events"])
        self.assertEqual(actor.armor_intact, 1)

        severed = actor.resolve_skill_interaction(
            "spatial_slash",
            "slash_spatial",
            90.0,
            hit_parts=("merlin-staff",),
        )
        self.assertIn("merlin-staff", severed["severed_parts"])
        self.assertTrue(actor.alive)

    def test_world_game_spawns_updates_and_renders_merlin(self):
        with tempfile.TemporaryDirectory() as directory:
            game = world_game.WorldGame(
                120,
                40,
                runtime_dir=Path(directory),
                backend="raster",
            )
            try:
                document = world_runtime.load_roster(
                    game.roster_path,
                    game.roster.seed["spawns"],
                )
                spawn = world_runtime.basic_spawn(
                    merlin_boss.MERLIN_PRESET,
                    anchor=(game.player_x, game.player_z - 12.0),
                    identifier="merlin-test",
                )
                world_runtime.atomic_write_json(
                    game.roster_path,
                    world_runtime.next_roster(
                        document,
                        [*document["spawns"], spawn],
                    ),
                )
                game.roster.sync(force=True)
                actor = game.roster.actors["merlin-test"]
                self.assertIsInstance(
                    actor.combat_controller,
                    merlin_boss.MerlinCombatController,
                )
                game.update(0.05)
                grid = game.render(60.0)
                self.assertEqual((grid.cols, grid.rows), (120, 40))
            finally:
                game.close()


class RestorationSkillTest(unittest.TestCase):
    def test_heal_restores_health_and_erased_environment(self):
        with tempfile.TemporaryDirectory() as directory:
            game = world_game.WorldGame(
                96,
                32,
                runtime_dir=Path(directory),
                backend="raster",
            )
            try:
                index = next(
                    index
                    for index, glyph in enumerate(game.world.entity.glyphs)
                    if glyph.part == "building-wall"
                )
                center = tuple(
                    float(value)
                    for value in game.rasterizer.positions[index]
                )
                self.assertGreater(
                    game.destruct_environment("erase", center, 5.0),
                    0,
                )
                erased = tuple(game.erased_env_indexes)
                game.player_hp = 50.0
                restored = skill_runtime.restore_environment(
                    game,
                    "heal",
                    center,
                    5.0,
                    duration=0.1,
                )
                self.assertGreater(restored, 0)
                self.assertAlmostEqual(game.player_hp, 85.0)
                self.assertTrue(game.rasterizer.active[list(erased)].all())
                self.assertTrue(game.restore_waves)
                skill_runtime.update_fields_and_domains(game, 0.2)
                self.assertFalse(game.restore_waves)
                self.assertFalse(
                    game.rasterizer.offsets[list(erased)].any()
                )
            finally:
                game.close()


if __name__ == "__main__":
    unittest.main()
