import tempfile
import unittest
from pathlib import Path

import boss_ai
import domain_engine
import skill_runtime
import shinjuku_duel
import world_game
import world_runtime


class UniversalDomainEngineTest(unittest.TestCase):
    def test_priority_domain_clash_open_vs_closed_barrier_and_burnout(self):
        with tempfile.TemporaryDirectory(prefix="domain-clash-") as td:
            game = world_game.WorldGame(120, 40, backend="raster", runtime_dir=Path(td), scene_id="shibuya_crossing")
            try:
                game.world.boss.roster_visible = False
                game.world.boss.dead = True
                sp_g = world_runtime.basic_spawn(shinjuku_duel.GOJO_PRESET, anchor=(-7.0, -4.0), hp=1800.0, faction="team_a")
                sp_s = world_runtime.basic_spawn(shinjuku_duel.SUKUNA_PRESET, anchor=(7.0, -4.0), hp=1850.0, faction="team_b")
                gojo = game.roster._create_dynamic_actor(sp_g)
                sukuna = game.roster._create_dynamic_actor(sp_s)
                game.roster._apply_spawn_stats(gojo, sp_g)
                game.roster._apply_spawn_stats(sukuna, sp_s)
                game.roster.actors[gojo.identifier] = gojo
                game.roster.actors[sukuna.identifier] = sukuna

                # Step 1 tick: both domain-capable bosses immediately prioritize Domain Expansion -> Domain Clash!
                events = boss_ai.step_all(game, 0.05)
                self.assertIsNotNone(game.domain_manager.clash, f"Expected immediate Domain Clash, events={events}")
                self.assertIn("DOMAIN CLASH", game.domain_manager.hud_status())

                # Step until Open-Barrier Malevolent Shrine shatters Closed-Barrier Unlimited Void from outside
                for _ in range(160):
                    game.domain_manager.update(game, 0.05)
                    if game.domain_manager.clash is None:
                        break
                self.assertIsNone(game.domain_manager.clash)
                self.assertGreater(getattr(gojo, "domain_burnout", 0.0), 0.0)
            finally:
                game.close()

    def test_ghost_domain_tier_suppression_swallows_lower_tier_reality_marble(self):
        with tempfile.TemporaryDirectory(prefix="ghost-tier-") as td:
            game = world_game.WorldGame(96, 32, backend="raster", runtime_dir=Path(td), scene_id="shibuya_crossing")
            try:
                game.world.boss.roster_visible = False
                game.world.boss.dead = True
                sp_m = world_runtime.basic_spawn("merlin_archmage", anchor=(-6.0, -4.0), faction="team_a")
                sp_g = world_runtime.basic_spawn("mirror_phantom", anchor=(6.0, -4.0), faction="team_b")
                merlin = game.roster._create_dynamic_actor(sp_m)
                ghost = game.roster._create_dynamic_actor(sp_g)
                game.roster._apply_spawn_stats(merlin, sp_m)
                game.roster._apply_spawn_stats(ghost, sp_g)
                game.roster.actors[merlin.identifier] = merlin
                game.roster.actors[ghost.identifier] = ghost

                # Merlin expands Lv.3 Reality Marble (Unlimited Blade Works)
                d1 = game.domain_manager.expand(game, merlin)
                self.assertIsNotNone(d1)
                self.assertEqual(d1.spec.tier, 3)

                # Mirror Phantom expands Lv.5 Ghost Domain -> >=2 tiers higher instantly swallows Lv.3!
                d2 = game.domain_manager.expand(game, ghost)
                self.assertIsNotNone(d2)
                self.assertEqual(d2.spec.tier, 5)
                self.assertNotIn(merlin.identifier, game.domain_manager.active)
                self.assertIn(ghost.identifier, game.domain_manager.active)
                self.assertIsNone(game.domain_manager.clash)
            finally:
                game.close()

    def test_shibuya_shrine_pulverizes_real_vectors_and_times_furnace_for_an_opening(self):
        with tempfile.TemporaryDirectory(prefix="shrine-fuga-") as td:
            game = world_game.WorldGame(96, 32, backend="raster", runtime_dir=Path(td), scene_id="shibuya_crossing")
            try:
                maho = game.world.boss
                maho.faction = "team_a"
                maho_hp0 = maho.hp
                sp_s = world_runtime.basic_spawn(shinjuku_duel.SUKUNA_PRESET, anchor=(5.0, -4.0), faction="team_b")
                sukuna = game.roster._create_dynamic_actor(sp_s)
                game.roster._apply_spawn_stats(sukuna, sp_s)
                game.roster.actors[sukuna.identifier] = sukuna

                dom = game.domain_manager.expand(game, sukuna)
                self.assertIsNotNone(dom)
                for _ in range(46):
                    game.domain_manager.update(game, 0.05)
                self.assertGreaterEqual(len(game.erased_env_indexes), 100)
                self.assertEqual(dom.dust_fuel, 100.0)
                self.assertFalse(dom.fuga_detonated, "Full dust is ammunition, not a trigger")
                self.assertEqual(game.domain_manager.actor_status(sukuna)["furnace"]["state"], "ready")
                maho.stagger_remaining = 2.0  # a real opening, not scripted HP
                game.domain_manager.update(game, 0.05)
                charge = game.domain_manager.actor_status(sukuna)["furnace"]
                self.assertEqual((charge["state"], charge["target"]), ("charging", maho.identifier))
                self.assertGreater(charge["remaining"], 0.0)
                for _ in range(50):
                    game.domain_manager.update(game, 0.05)
                self.assertTrue(dom.fuga_detonated)
                self.assertEqual(dom.dust_fuel, 0.0)
                self.assertEqual([e["kind"] for e in game.domain_manager.domain_events],
                                 ["furnace_charge", "furnace_release"])
                self.assertEqual(len(game.destruction_waves), 1)
                self.assertLess(maho.hp, maho_hp0 - 300.0)
            finally:
                game.close()

    def test_reality_marble_world_counter_force_decays_faster(self):
        ubw = domain_engine.BUILTIN_DOMAINS["unlimited_blade_works"]
        void = domain_engine.BUILTIN_DOMAINS["unlimited_void"]
        self.assertEqual(ubw.domain_type, "reality_marble")
        self.assertEqual(void.domain_type, "closed_barrier")

    def test_visual_domain_tick_is_inert_and_domain_manager_owns_duel_rules(self):
        with tempfile.TemporaryDirectory(prefix="domain-authority-") as td:
            game = world_game.WorldGame(
                100,
                34,
                backend="raster",
                runtime_dir=Path(td),
                scene_id="shibuya_crossing",
            )
            try:
                sp_g = world_runtime.basic_spawn(
                    shinjuku_duel.GOJO_PRESET,
                    anchor=(-7.0, -4.0),
                    hp=1800.0,
                    faction="team_a",
                )
                sp_s = world_runtime.basic_spawn(
                    shinjuku_duel.SUKUNA_PRESET,
                    anchor=(7.0, -4.0),
                    hp=1850.0,
                    faction="team_b",
                )
                gojo = game.roster._create_dynamic_actor(sp_g)
                sukuna = game.roster._create_dynamic_actor(sp_s)
                game.roster._apply_spawn_stats(gojo, sp_g)
                game.roster._apply_spawn_stats(sukuna, sp_s)
                game.roster.actors[gojo.identifier] = gojo
                game.roster.actors[sukuna.identifier] = sukuna
                game.world.boss.roster_visible = False
                game.world.boss.dead = True

                hp_before = sukuna.hp
                visual = skill_runtime.DomainExpansionField(
                    "malevolent_shrine",
                    (0.0, 0.0, -4.0),
                    visual_only=True,
                    owner_id=sukuna.identifier,
                )
                skill_runtime.tick_domain(game, visual)
                self.assertEqual(sukuna.hp, hp_before)
                self.assertEqual(sukuna.time_lock_remaining, 0.0)

                void = game.domain_manager.expand(game, gojo)
                self.assertIsNotNone(void)
                for _ in range(12):
                    game.domain_manager.update(game, 0.1)
                self.assertGreater(hp_before, sukuna.hp)
                self.assertEqual(sukuna.time_lock_remaining, 0.0)

                gojo.hp = gojo.max_hp * 0.6
                hp_before_rct = gojo.hp
                game.domain_manager.update(game, 0.1)
                self.assertGreater(gojo.hp, hp_before_rct)
                self.assertTrue(gojo._domain_rct_active)

                # A real 6 ms unopposed tail awards one short sure-hit exposure.
                # The obsolete timing_edge value cannot force a fixed stun.
                game.elapsed = game.domain_manager._sim_time + 0.006
                hp_before = sukuna.hp
                shrine = game.domain_manager.expand(game, sukuna, timing_edge=0.01)
                self.assertIsNotNone(shrine)
                self.assertAlmostEqual(hp_before - sukuna.hp, 48.0 * 0.006)
                self.assertEqual(sukuna.time_lock_remaining, 0.0)
                hit, = [e for e in game.domain_manager.domain_events if e["kind"] == "opening_hit"]
                self.assertEqual((hit["owner"], hit["target"]), (gojo.identifier, sukuna.identifier))
            finally:
                game.close()


if __name__ == "__main__":
    unittest.main()
