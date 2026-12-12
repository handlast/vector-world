"""Tests for 26 vector skills, Noita combos, 7 slots, and 6 bosses."""

from __future__ import annotations

import inspect
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import skill_composition  # noqa: E402
import skill_effects  # noqa: E402
import world_boss  # noqa: E402
import world_game  # noqa: E402
import world_runtime  # noqa: E402


class SkillCatalogAndCompositionTest(unittest.TestCase):
    def test_table_driven_skill_api_is_stable(self):
        self.assertEqual(len(skill_effects._SKILL_DEFS), 24)
        self.assertIsInstance(skill_effects.VECTOR_CONTROL_MODES, set)
        self.assertEqual(
            list(inspect.signature(
                skill_effects.attract_all_vectors
            ).parameters),
            ["points", "center", "glyph_count", "spec"],
        )
        self.assertEqual(
            list(inspect.signature(
                skill_effects.SkillEffectEngine.apply
            ).parameters),
            ["self", "commands", "targets"],
        )
        self.assertEqual(
            list(inspect.signature(
                skill_effects.build_spatial_curve
            ).parameters),
            [
                "camera",
                "gesture",
                "pointer_distance",
                "minimum",
                "maximum",
            ],
        )

    def test_twenty_six_skills_across_six_type_groups(self):
        self.assertGreaterEqual(len(skill_composition.COMPONENTS), 26)
        self.assertIn("time_rewind", skill_composition.COMPONENTS)
        self.assertIn("restore_heal", skill_composition.COMPONENTS)
        self.assertEqual(len(skill_composition.SKILL_TYPE_GROUPS), 6)
        grouped = {s for info in skill_composition.SKILL_TYPE_GROUPS.values() for s in info["skills"]}
        self.assertEqual(grouped, set(skill_composition.COMPONENTS))
        for sid, spec in skill_composition.COMPONENTS.items():
            self.assertIsNotNone(spec.vector_control)
            for table in (skill_composition.COMPONENT_LABELS, skill_composition.COMPONENT_SIGILS, skill_composition.COMPONENT_ACCENTS, skill_composition.COMPONENT_ACTIONS):
                self.assertIn(sid, table)

    def test_gojo_and_sukuna_full_sets_and_domains_exist(self):
        for sid in (
            "limitless_infinity", "lapse_blue", "reversal_red", "hollow_purple", "unlimited_void",
            "cleave", "dismantle", "world_cutting_slash", "fuga_flame", "malevolent_shrine",
            "time_rewind", "restore_heal",
        ):
            comp = skill_composition.compose_skills((sid,))
            self.assertEqual(comp.components, (sid,))
            self.assertTrue(comp.vector_controls)

    def test_five_skill_combo_is_order_independent_and_six_is_rejected(self):
        combo = ("spatial_slash", "black_hole", "arcane_impact", "arcane_domain", "power_buff")
        fwd, rev = skill_composition.compose_skills(combo), skill_composition.compose_skills(tuple(reversed(combo)))
        self.assertEqual(fwd, rev)
        self.assertEqual(fwd.identifier, "cataclysm-singularity")
        self.assertGreater(fwd.power_multiplier, 2.0)
        with self.assertRaises(ValueError):
            skill_composition.compose_skills((*combo, "fuga_flame"))

    def test_blue_plus_red_fuses_into_hollow_purple(self):
        fused = skill_composition.compose_skills(("lapse_blue", "reversal_red"))
        self.assertEqual(fused.identifier, "hollow-purple-fusion")
        self.assertIn("hollow_purple", fused.actions)

    def test_noita_wand_modifiers_compose_up_to_five(self):
        wand = skill_composition.compose_skills(("spatial_slash", "trigger_on_hit", "multicast_split", "homing_vector", "arcane_impact"))
        self.assertEqual(len(wand.components), 5)
        for act in ("wand_trigger", "wand_multicast", "wand_homing"):
            self.assertIn(act, wand.actions)

    def test_spatial_slash_vector_split_separates_one_object_into_two(self):
        grid = np.stack(np.meshgrid(np.linspace(-1, 1, 5), np.linspace(1, 3, 5), np.linspace(-11, -9, 3), indexing="ij"), axis=-1).reshape(-1, 3)
        res = skill_effects.split_vectors_along_curve(grid, (-4, 2, -10), (4, 2, -10), (0, 0, -1), radius=3.5, gap=1.2, slide=0.4)
        self.assertTrue(np.any(res.positive_mask) and np.any(res.negative_mask) and not np.any(res.positive_mask & res.negative_mask))
        orig = np.linalg.norm(np.mean(grid[res.positive_mask], 0) - np.mean(grid[res.negative_mask], 0))
        new = np.linalg.norm(np.mean(grid[res.positive_mask] + res.split_offsets[res.positive_mask], 0) - np.mean(grid[res.negative_mask] + res.split_offsets[res.negative_mask], 0))
        self.assertGreater(new, orig + 1.5)


    def test_skill_blueprint_one_step_registration_and_cast(self):
        bp = skill_composition.SkillBlueprint(
            skill_id="solar_lance_demo", group="magic_arcane", label="烈阳贯枪",
            action="solar_lance", stage=3, sigil="=>", accent="#ffcf56",
            channels=("hp_damage", "movement"), vector_mode="repulse_blast",
            vector_strength=1.4, hp_damage=130.0, cast_kind="field", radius=14.0, duration=1.0,
        )
        skill_composition.register_skill(bp)
        try:
            comp = skill_composition.compose_skills(("solar_lance_demo", "power_buff"))
            self.assertEqual(len(comp.components), 2)
            with tempfile.TemporaryDirectory() as tmp:
                game = world_game.WorldGame(columns=120, rows=40, runtime_dir=Path(tmp), backend="raster")
                try:
                    game.slot_composites["5"] = comp
                    game.use_skill("5")
                    self.assertTrue(any(fx.skill_id == "solar_lance_demo" for fx in game.vector_fields))
                finally:
                    game.close()
        finally:
            for d in (skill_composition.SKILL_BLUEPRINTS, skill_composition.COMPONENTS, skill_composition.COMPONENT_GROUPS, skill_composition.COMPONENT_LABELS, skill_composition.COMPONENT_ACTIONS, skill_composition.COMPONENT_STAGES, skill_composition.COMPONENT_SIGILS, skill_composition.COMPONENT_ACCENTS):
                d.pop("solar_lance_demo", None)
            skill_composition.SKILL_TYPE_GROUPS["magic_arcane"]["skills"] = tuple(s for s in skill_composition.SKILL_TYPE_GROUPS["magic_arcane"]["skills"] if s != "solar_lance_demo")

    def test_every_vector_and_domain_vfx_branch_draws_finite_points(self):
        import skill_runtime

        class Grid:
            @staticmethod
            def _resolve_color(color):
                return int(str(color).replace("#", "")[:6] or "ffffff", 16)

        class Game:
            def __init__(self):
                self.elapsed = 0.8
                self.grid = Grid()
                self.points = []

            def _put_world(self, point, char, color):
                self.points.append((point, char, color))

        field_skills = (
            "lapse_blue",
            "reversal_red",
            "hollow_purple",
            "limitless_infinity",
            "fuga_flame",
            "gravity_crush",
            "vortex_lift",
            "frost_nova",
            "lightning_chain",
            "starfall_meteor",
            "arcane_impact",
            "time_rewind",
            "restore_heal",
            "custom_json_skill",
        )
        for skill_id in field_skills:
            with self.subTest(skill_id=skill_id):
                game = Game()
                field = skill_runtime.VectorImpulseField(
                    skill_id,
                    skill_id,
                    (0.0, 0.0, 0.0),
                    remaining=0.5,
                    duration=1.0,
                    radius=8.0,
                )
                skill_runtime._draw_vector_field_vfx(game, field)
                self.assertTrue(game.points)
                self.assertTrue(
                    all(
                        math.isfinite(value)
                        for point, _char, _color in game.points
                        for value in point
                    )
                )

        for kind in ("unlimited_void", "malevolent_shrine", "arcane_domain"):
            with self.subTest(domain=kind):
                game = Game()
                domain = skill_runtime.DomainExpansionField(
                    kind,
                    (0.0, 0.0, 0.0),
                    remaining=2.0,
                    duration=4.0,
                )
                skill_runtime._draw_domain_vfx(game, domain)
                self.assertTrue(game.points)
                self.assertTrue(
                    all(
                        math.isfinite(value)
                        for point, _char, _color in game.points
                        for value in point
                    )
                )


class BossInteractionMatrixTest(unittest.TestCase):
    def _build(self, fn):
        b = world_game._GeometryBuilder()
        actor = fn(b, lambda _x, _z: 0.0, 0.0, -15.0)
        self.assertGreater(len(actor.glyph_indexes), 40)
        return actor

    def test_mahoraga_four_turn_adaptation_wheel_and_immunity(self):
        maho = self._build(world_boss.add_mahoraga)
        self.assertIn("mahoraga-wheel", maho.part_glyphs)
        hits = [
            maho.resolve_skill_interaction("dismantle", "slash_spatial", 100.0)["effective_damage"]
            for _ in range(5)
        ]
        self.assertEqual(hits, [100.0, 65.0, 35.0, 15.0, 0.0])
        self.assertEqual(maho.adaptation_immune, {"slash"})
        self.assertEqual(maho.resolve_skill_interaction("hollow_purple", "force_gravity", 240.0)["effective_damage"], 240.0)

    def test_abyss_seraph_world_boss_absorbs_magic_until_halo_shattered_and_loses_wings(self):
        s = self._build(world_boss.add_abyss_seraph)
        s.hp = 1200.0
        ab = s.resolve_skill_interaction("arcane_impact", "magic_arcane", 100.0)
        self.assertEqual((ab["effective_damage"], ab["absorbed"], s.stance), (0.0, 100.0, "magic-overcharged"))
        self.assertGreater(s.hp, 1200.0)
        self.assertIn("halo-shattered", s.resolve_skill_interaction("unlimited_void", "domain_expansion", 0.0, is_domain=True)["events"])
        self.assertEqual(s.resolve_skill_interaction("arcane_impact", "magic_arcane", 100.0)["effective_damage"], 100.0)
        self.assertIn("seraph-grounded", s.resolve_skill_interaction("gravity_crush", "force_gravity", 90.0, force_pressure=100.0)["events"])
        self.assertIn("seraph-wing-1-left", s.resolve_skill_interaction("spatial_slash", "slash_spatial", 90.0, hit_parts=("seraph-wing-1-left",))["severed_parts"])

    def test_colossus_heavy_armor_resists_slash_and_cracks_under_force(self):
        col = self._build(world_boss.add_colossus)
        self.assertAlmostEqual(col.resolve_skill_interaction("spatial_slash", "slash_spatial", 100.0)["effective_damage"], 45.0)
        before = col.armor_intact
        self.assertIn("force-shattered-armor", col.resolve_skill_interaction("gravity_crush", "force_gravity", 100.0, force_pressure=100.0)["events"])
        self.assertEqual(col.armor_intact, before - 1)

    def test_sukuna_domain_clash_and_mirror_phantom_refraction(self):
        suk = self._build(world_boss.add_sukuna_vessel)
        self.assertIn("domain-clash", suk.resolve_skill_interaction("unlimited_void", "domain_expansion", 50.0, is_domain=True)["events"])
        self.assertTrue(suk.domain_clashed and suk.stagger_remaining > 0.0)
        mir = self._build(world_boss.add_mirror_phantom)
        self.assertAlmostEqual(mir.resolve_skill_interaction("fuga_flame", "magic_arcane", 100.0)["effective_damage"], 25.0)
        mir.resolve_skill_interaction("spatial_slash", "slash_spatial", 80.0)
        sh = mir.resolve_skill_interaction("arcane_impact", "magic_arcane", 100.0, force_pressure=70.0)
        self.assertEqual((mir.mirror_echoes, mir.stance), (0, "refraction-broken"))
        self.assertGreater(sh["effective_damage"], 130.0)


    def test_boss_blueprint_baseline_builds_and_validates_custom_boss(self):
        bp = world_boss.BossBlueprint(
            preset="custom_titan", name="测试巨神", max_hp=880.0, max_poise=300.0,
            ellipsoids=((0.0, 8.0, 0.0, 2.5, 4.0, 2.0, "titan-torso", "▓", "#d0d8e8", 6, 16),),
            rings=((0.0, 13.0, 0.0, 3.0, 20, "titan-halo", "O", "#ffd86b"),),
            beams=(((2.5, 7.0, 0.0), (5.5, 4.0, 1.0), 10, "titan-blade", "/", "#ffe89e"),),
            armor_parts=("titan-halo",),
        )
        actor = world_boss.build_boss_from_blueprint(bp, world_game._GeometryBuilder(), lambda _x, _z: 0.0)
        self.assertEqual((actor.max_hp, actor.armor_intact), (880.0, 1))
        self.assertIn("titan-blade", actor.part_glyphs)
        with self.assertRaises(ValueError):
            world_boss.validate_boss_blueprint(world_boss.BossBlueprint("bad", "无部件", 100.0, 50.0))


class WorldGameEndToEndIntegrationTest(unittest.TestCase):
    def test_json_skill_and_boss_survive_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime_dir = Path(tmp)
            game = world_game.WorldGame(
                columns=96,
                rows=32,
                runtime_dir=runtime_dir,
                backend="raster",
            )
            try:
                loadout = world_runtime.default_loadout()
                loadout["revision"] += 1
                loadout["right"] = ["solar_lance"]
                world_runtime.atomic_write_json(
                    game.loadout_path,
                    loadout,
                )
                roster = world_runtime.load_roster(
                    game.roster_path,
                    game.roster.seed["spawns"],
                )
                custom = world_runtime.basic_spawn(
                    "void_titan",
                    anchor=(game.player_x + 5.0, game.player_z),
                    identifier="persisted-titan",
                )
                world_runtime.atomic_write_json(
                    game.roster_path,
                    world_runtime.next_roster(
                        roster,
                        [*roster["spawns"], custom],
                    ),
                )
            finally:
                game.close()

            restarted = world_game.WorldGame(
                columns=96,
                rows=32,
                runtime_dir=runtime_dir,
                backend="raster",
            )
            try:
                self.assertEqual(
                    restarted.right_composite.identifier,
                    "solar_lance",
                )
                self.assertIn(
                    "persisted-titan",
                    restarted.roster.actors,
                )
            finally:
                restarted.close()

    def test_seven_slots_all_bosses_domains_and_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = world_game.WorldGame(columns=120, rows=40, runtime_dir=Path(tmp), backend="raster")
            try:
                for slot in world_runtime.LOADOUT_SLOTS:
                    self.assertIn(slot, game.slot_composites)
                roster = world_runtime.load_roster(game.roster.roster_path, game.roster.seed["spawns"])
                spawns = list(roster["spawns"]) + [
                    world_runtime.basic_spawn(p, anchor=(game.player_x + (i - 1.5) * 4.0, game.player_z - 12.0), identifier=f"boss-{p}")
                    for i, p in enumerate(("mahoraga", "sukuna_vessel", "mirror_phantom", "abyss_seraph", "merlin_archmage"))
                ]
                world_runtime.atomic_write_json(game.roster.roster_path, world_runtime.next_roster(roster, spawns))
                game.roster.sync(force=True)
                for p in ("mahoraga", "sukuna_vessel", "mirror_phantom", "abyss_seraph", "merlin_archmage"):
                    self.assertIn(f"boss-{p}", game.roster.actors)
                for slot in world_runtime.LOADOUT_SLOTS:
                    game.use_skill(slot, pointer_distance=140.0, gesture=[(-0.15, 0.0), (0.15, 0.0)])
                    game.update(0.05)
                self.assertTrue(game.active_domains and game.vector_fields)
                grid = game.render(60.0)
                self.assertEqual((grid.cols, grid.rows), (120, 40))
            finally:
                game.close()


    def test_mana_cooldown_budget_boss_visuals_and_json_mods(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = world_game.WorldGame(columns=120, rows=40, runtime_dir=Path(tmp), backend="raster")
            try:
                # 1) External JSON mods auto-loaded
                self.assertIn("solar_lance", skill_composition.COMPONENTS)
                self.assertIn("void_titan", world_boss.CUSTOM_BOSS_BLUEPRINTS)

                # 2) Spawn mahoraga + JSON mod boss void_titan
                roster = world_runtime.load_roster(game.roster.roster_path, game.roster.seed["spawns"])
                spawns = list(roster["spawns"]) + [
                    world_runtime.basic_spawn("mahoraga", anchor=(game.player_x, game.player_z - 12.0), identifier="maho-vis"),
                    world_runtime.basic_spawn("void_titan", anchor=(game.player_x + 5.0, game.player_z - 12.0), identifier="titan-mod"),
                ]
                world_runtime.atomic_write_json(game.roster.roster_path, world_runtime.next_roster(roster, spawns))
                game.roster.sync(force=True)
                self.assertIn("titan-mod", game.roster.actors)
                maho = game.roster.actors["maho-vis"]

                # 3) Mahoraga wheel visual rotation + severed limb gravity drop
                maho.register_adaptation("spatial_slash")
                maho.severed_parts.add("mahoraga-arm-right")
                game.roster.update(0.08, 1.0)
                w_idx = np.asarray(maho.part_glyphs["mahoraga-wheel"], dtype=np.intp)
                a_idx = np.asarray(maho.part_glyphs["mahoraga-arm-right"], dtype=np.intp)
                self.assertGreater(float(np.max(np.abs(game.rasterizer.offsets[w_idx]))), 0.1)
                self.assertLess(float(np.mean(game.rasterizer.offsets[a_idx, 1])), -0.2)

                # 4) Mana & per-slot cooldown enforcement
                mp0 = game.player_mana
                game.use_skill("1")
                self.assertLess(game.player_mana, mp0)
                self.assertGreater(game.slot_cooldowns["1"], 0.0)
                mp_after = game.player_mana
                game.use_skill("1")  # blocked by cooldown
                self.assertEqual(game.player_mana, mp_after)
                game.update(0.5)
                self.assertGreater(game.player_mana, mp_after)
            finally:
                game.close()

if __name__ == "__main__":
    unittest.main()
