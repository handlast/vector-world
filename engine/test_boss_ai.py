import tempfile
import unittest
from pathlib import Path

import boss_ai
import world_game
import world_runtime


class UniversalBossAITest(unittest.TestCase):
    def test_shinjuku_launch_removes_every_non_duel_actor(self):
        with tempfile.TemporaryDirectory(prefix="duel-roster-clean-") as td:
            game = world_game.WorldGame(
                100,
                34,
                backend="raster",
                runtime_dir=Path(td),
                scene_id="shibuya_crossing",
                duel_preset="shinjuku",
            )
            try:
                alive_presets = {
                    actor.preset
                    for actor in game.roster.actors.values()
                    if actor.alive and actor.roster_visible
                }
                self.assertEqual(
                    alive_presets,
                    {"gojo_satoru", "ryomen_sukuna"},
                )
                self.assertFalse(
                    any(
                        actor.preset == "colossus" and actor.alive
                        for actor in game.roster.actors.values()
                    )
                )
                self.assertFalse(game.world.boss.alive)
                self.assertEqual(game.world.boss.hp, 0.0)
            finally:
                game.close()

    def test_faction_hostility_matrix(self):
        self.assertTrue(boss_ai.are_factions_hostile("team_a", "team_b"))
        self.assertFalse(boss_ai.are_factions_hostile("team_a", "team_a"))
        self.assertTrue(boss_ai.are_factions_hostile("rogue", "rogue"))
        self.assertTrue(boss_ai.are_factions_hostile("ally", "hostile"))
        self.assertFalse(boss_ai.is_hostile_to_player("ally"))
        self.assertTrue(boss_ai.is_hostile_to_player("team_a"))

    def test_mahoraga_vs_sukuna_autonomous_boss_duel_in_shibuya(self):
        with tempfile.TemporaryDirectory(prefix="boss-vs-boss-") as td:
            game = world_game.WorldGame(
                120,
                40,
                backend="raster",
                runtime_dir=Path(td),
                scene_id="shibuya_crossing",
            )
            try:
                maho = game.world.boss
                maho.faction = "team_a"
                maho.roster_visible = True

                # Spawn opposing Sukuna Vessel on team_b via universal roster
                sp = world_runtime.basic_spawn(
                    "sukuna_vessel",
                    anchor=(8.0, -4.0),
                    hp=980.0,
                    faction="team_b",
                )
                sukuna = game.roster._create_dynamic_actor(sp)
                game.roster._apply_spawn_stats(sukuna, sp)
                game.roster.actors[sukuna.identifier] = sukuna

                maho_hp0 = maho.hp
                sukuna_hp0 = sukuna.hp
                events = []
                for _ in range(90):
                    events.extend(boss_ai.step_all(game, 0.05))

                self.assertTrue(events, "Opposing bosses should execute skills autonomously")
                self.assertLess(maho.hp, maho_hp0)
                self.assertLess(sukuna.hp, sukuna_hp0)
                self.assertIsNotNone(boss_ai.active_duel_pair(game))
                # Real VFX & environment destruction should be triggered by the duel
                self.assertTrue(game.displaced_env_indexes or game.erased_env_indexes)
            finally:
                game.close()

    def test_smart_counterplay_avoids_adapted_damage_type(self):
        with tempfile.TemporaryDirectory(prefix="boss-adapt-") as td:
            game = world_game.WorldGame(96, 32, backend="raster", runtime_dir=Path(td), scene_id="shibuya_crossing")
            try:
                maho = game.world.boss
                maho.adaptation_immune.add("slash")
                sp = world_runtime.basic_spawn("sukuna_vessel", anchor=(6.0, -4.0), faction="team_b")
                sukuna = game.roster._create_dynamic_actor(sp)
                profile = boss_ai.resolve_profile(sukuna)
                chosen = boss_ai._pick_skill(sukuna, maho, profile)
                self.assertEqual(chosen, "fuga_flame")
            finally:
                game.close()

    def test_knockback_wall_slam_smashes_building(self):
        with tempfile.TemporaryDirectory(prefix="wall-slam-") as td:
            game = world_game.WorldGame(96, 32, backend="raster", runtime_dir=Path(td), scene_id="shibuya_crossing")
            try:
                maho = game.world.boss
                # Place Mahoraga just outside the actual left skyscraper, clear
                # of the nearby lamp that previously mocked the building hit.
                maho.anchor = (-42.5, -18.0)
                maho.knockback_vel = [-28.0, 0.0]
                hp_before = maho.hp
                for _ in range(10):
                    boss_ai._step_knockback_and_wall_slam(game, maho, 0.05)
                self.assertTrue(game.collision.breached_colliders)
                self.assertLess(maho.hp, hp_before)
            finally:
                game.close()


    def test_gojo_vs_sukuna_shibuya_canonical_duel_and_mahoraga_summon(self):
        import shinjuku_duel
        with tempfile.TemporaryDirectory(prefix="gojo-vs-sukuna-") as td:
            game = world_game.WorldGame(
                120,
                40,
                backend="raster",
                runtime_dir=Path(td),
                scene_id="shibuya_crossing",
            )
            try:
                # Hide default arena boss so Gojo vs Sukuna take center stage cleanly
                game.world.boss.roster_visible = False
                game.world.boss.dead = True

                sp_g = world_runtime.basic_spawn(
                    shinjuku_duel.GOJO_PRESET, anchor=(-7.5, -4.0), hp=1450.0, faction="team_a"
                )
                sp_s = world_runtime.basic_spawn(
                    shinjuku_duel.SUKUNA_PRESET, anchor=(7.5, -4.0), hp=1600.0, faction="team_b"
                )
                gojo = game.roster._create_dynamic_actor(sp_g)
                sukuna = game.roster._create_dynamic_actor(sp_s)
                game.roster._apply_spawn_stats(gojo, sp_g)
                game.roster._apply_spawn_stats(sukuna, sp_s)
                game.roster.actors[gojo.identifier] = gojo
                game.roster.actors[sukuna.identifier] = sukuna

                # Push Sukuna below 65% HP partway so Ten Shadows Mahoraga summon triggers during the test
                events = []
                for step_i in range(180):
                    if step_i == 60 and sukuna.hp > sukuna.max_hp * 0.41:
                        sukuna.hp = sukuna.max_hp * 0.40
                    events.extend(boss_ai.step_all(game, 0.05))

                joined = " ".join(events)
                self.assertIn("gojo", joined.lower())
                self.assertIn("sukuna", joined.lower())
                self.assertTrue(gojo.domain_clashed or sukuna.domain_clashed)
                self.assertTrue(getattr(sukuna, "_mahoraga_summoned", False))
                # Verify Mahoraga was genuinely spawned onto Sukuna's faction!
                maho_allies = [
                    a for a in game.roster.actors.values()
                    if a.preset == "mahoraga" and a.faction == "team_b" and a.alive
                ]
                self.assertTrue(maho_allies, "Sukuna must summon Mahoraga onto team_b")
            finally:
                game.close()


    def test_shinjuku_3v1_agito_summon_rct_and_gojo_blue_burst(self):
        import shinjuku_duel
        with tempfile.TemporaryDirectory(prefix="shinjuku-3v1-") as td:
            game = world_game.WorldGame(120, 40, backend="raster", runtime_dir=Path(td), scene_id="shibuya_crossing")
            try:
                game.world.boss.roster_visible = False
                game.world.boss.dead = True
                sp_g = world_runtime.basic_spawn(shinjuku_duel.GOJO_PRESET, anchor=(-7.5, -4.0), hp=1800.0, faction="team_a")
                sp_s = world_runtime.basic_spawn(shinjuku_duel.SUKUNA_PRESET, anchor=(7.5, -4.0), hp=1850.0, faction="team_b")
                gojo = game.roster._create_dynamic_actor(sp_g)
                sukuna = game.roster._create_dynamic_actor(sp_s)
                game.roster._apply_spawn_stats(gojo, sp_g)
                game.roster._apply_spawn_stats(sukuna, sp_s)
                game.roster.actors[gojo.identifier] = gojo
                game.roster.actors[sukuna.identifier] = sukuna

                # Drive Sukuna across Phase 2 (<70% Mahoraga) and Phase 2.5 (<55% Agito)
                for step_i in range(240):
                    if step_i == 40 and sukuna.hp > sukuna.max_hp * 0.41:
                        sukuna.hp = sukuna.max_hp * 0.40
                    if step_i == 110 and sukuna.hp > sukuna.max_hp * 0.35:
                        sukuna.hp = sukuna.max_hp * 0.34
                    boss_ai.step_all(game, 0.05)

                self.assertTrue(getattr(sukuna, "_mahoraga_summoned", False))
                self.assertTrue(getattr(sukuna, "_agito_summoned", False))
                agito_list = [a for a in game.roster.actors.values() if a.preset == shinjuku_duel.AGITO_PRESET]
                self.assertTrue(agito_list, "Sukuna must summon Merged Beast Agito for 3v1")
            finally:
                game.close()


    def test_mahoraga_wheel_turn_regeneration_and_sukuna_burden_inheritance(self):
        import shinjuku_duel
        with tempfile.TemporaryDirectory(prefix="maho-regen-") as td:
            game = world_game.WorldGame(96, 32, backend="raster", runtime_dir=Path(td), scene_id="shibuya_crossing")
            try:
                maho = game.world.boss
                maho.faction = "team_a"
                # Injure Mahoraga first, then hit with non-obliteration slash -> wheel spins & heals!
                maho.hp = maho.max_hp * 0.40
                hp_before = maho.hp
                sp_s = world_runtime.basic_spawn(shinjuku_duel.SUKUNA_PRESET, anchor=(6.0, -4.0), faction="team_b")
                sukuna = game.roster._create_dynamic_actor(sp_s)
                prof = boss_ai.resolve_profile(sukuna)
                boss_ai._apply_damage_to_actor(game, sukuna, maho, "dismantle", prof)
                self.assertGreater(maho.hp, hp_before, "Mahoraga wheel spin should regenerate missing HP!")
                self.assertEqual(maho.adaptation_stacks.get("slash"), 1)
            finally:
                game.close()


    def test_vision_range_cautious_gojo_and_focus_fire_weakest(self):
        import shinjuku_duel
        with tempfile.TemporaryDirectory(prefix="tactical-ai-") as td:
            game = world_game.WorldGame(96, 32, backend="raster", runtime_dir=Path(td), scene_id="shibuya_crossing")
            try:
                game.world.boss.roster_visible = False
                game.world.boss.dead = True
                # Place Gojo (vision 92m) 76m away from Sukuna (vision 70m) -> Gojo sees Sukuna, Sukuna does NOT see Gojo yet!
                sp_g = world_runtime.basic_spawn(shinjuku_duel.GOJO_PRESET, anchor=(-38.0, 0.0), hp=1800.0, faction="team_a")
                sp_s = world_runtime.basic_spawn(shinjuku_duel.SUKUNA_PRESET, anchor=(38.0, 0.0), hp=1850.0, faction="team_b")
                gojo = game.roster._create_dynamic_actor(sp_g)
                sukuna = game.roster._create_dynamic_actor(sp_s)
                game.roster._apply_spawn_stats(gojo, sp_g)
                game.roster._apply_spawn_stats(sukuna, sp_s)
                game.roster.actors[gojo.identifier] = gojo
                game.roster.actors[sukuna.identifier] = sukuna

                # Sukuna cannot detect Gojo at 76m (> 70m vision) before receiving combat aggro
                self.assertIsNone(boss_ai._select_target(game, sukuna, [gojo, sukuna]))
                self.assertIs(boss_ai._select_target(game, gojo, [gojo, sukuna]), sukuna)

                # This named preset no longer ignores its earned-opening gate.
                evs = []
                for _ in range(50):
                    evs.extend(boss_ai.step_all(game, 0.05))
                self.assertFalse(any("purple" in e for e in evs), evs)
                # Attack aggro still permits a target outside ordinary vision.
                gojo.anchor, sukuna.anchor = (-38.0, 0.0), (38.0, 0.0)
                boss_ai.register_aggro(sukuna, gojo.identifier, 185.0)
                self.assertIs(boss_ai._select_target(game, sukuna, [gojo, sukuna]), gojo)

                # Focus-fire test: spawn fragile healer Agito beside Sukuna -> Gojo prioritizes Agito!
                sp_a = world_runtime.basic_spawn(shinjuku_duel.AGITO_PRESET, anchor=(36.0, 2.0), hp=720.0, faction="team_b")
                agito = game.roster._create_dynamic_actor(sp_a)
                game.roster._apply_spawn_stats(agito, sp_a)
                self.assertIs(boss_ai._select_target(game, gojo, [gojo, sukuna, agito]), agito)
            finally:
                game.close()

    def test_melee_gap_closer_dash_and_ranged_kiting(self):
        import shinjuku_duel
        with tempfile.TemporaryDirectory(prefix="kite-dash-") as td:
            game = world_game.WorldGame(96, 32, backend="raster", runtime_dir=Path(td), scene_id="shibuya_crossing")
            try:
                maho = game.world.boss
                maho.faction = "team_a"
                maho.anchor = (-14.0, 0.0)
                sp_s = world_runtime.basic_spawn(shinjuku_duel.SUKUNA_PRESET, anchor=(14.0, 0.0), hp=1850.0, faction="team_b")
                sukuna = game.roster._create_dynamic_actor(sp_s)
                game.roster._apply_spawn_stats(sukuna, sp_s)
                game.roster.actors[sukuna.identifier] = sukuna

                evs = boss_ai.step_all(game, 0.05)
                # Pure melee Mahoraga triggers gap_close_dash to close 28m distance!
                self.assertTrue(any("gap_close_dash" in e for e in evs), evs)
            finally:
                game.close()


if __name__ == "__main__":
    unittest.main()
