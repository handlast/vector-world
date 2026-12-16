import math
import tempfile
import unittest
from pathlib import Path

import boss_ai
import combat_feel
import shinjuku_duel
import world_game
import world_runtime


class CombatFeelAndProjectileTest(unittest.TestCase):
    def test_hitstop_camera_shake_and_floating_text(self):
        feel = combat_feel.CombatFeelEngine()
        feel.trigger_hitstop(0.08)
        self.assertTrue(feel.step_feel_timers(0.04))
        self.assertFalse(feel.step_feel_timers(0.05))

        # Shake attenuates with distance
        feel.trigger_shake(1.0, 0.30, origin=(0.0, 0.0, 0.0), cam_pos=(0.0, 0.0, 0.0))
        near_amp = feel.shake_intensity
        feel2 = combat_feel.CombatFeelEngine()
        feel2.trigger_shake(1.0, 0.30, origin=(80.0, 0.0, 0.0), cam_pos=(0.0, 0.0, 0.0))
        self.assertGreater(near_amp, feel2.shake_intensity)

        feel.spawn_text((0.0, 5.0, 0.0), "BLACK FLASH! -92", "#ff6878", duration=0.5)
        feel.step_feel_timers(0.1)
        self.assertGreater(feel.floating_texts[0].position[1], 5.0)

    def test_equal_damage_to_two_targets_has_two_ids_even_at_same_location(self):
        feel = combat_feel.CombatFeelEngine()
        for target in ("a", "b"):
            feel.spawn_text((0.0, 1.0, 0.0), "-35", damage=35, target_id=target)
        self.assertEqual([item.target_id for item in feel.floating_texts], ["a", "b"])
        ids = [item.sequence for item in feel.floating_texts]
        self.assertEqual(len(set(ids)), 2)
        feel.reset()
        feel.spawn_text((0.0, 1.0, 0.0), "IMPACT!")
        self.assertGreater(feel.floating_texts[0].sequence, max(ids))
        self.assertEqual(feel.floating_texts[0].damage, 0.0)

    def test_projectile_pierces_shibuya_skyscraper(self):
        with tempfile.TemporaryDirectory(prefix="proj-pierce-") as td:
            game = world_game.WorldGame(120, 40, backend="raster", runtime_dir=Path(td), scene_id="shibuya_crossing")
            try:
                # Fire Hollow Purple directly through the left cyan skyscraper at (-34, 8, -34)
                game.combat_feel.spawn_projectile(
                    owner_id="gojo-1",
                    faction="team_a",
                    skill_name="hollow_purple",
                    origin=(-34.0, 8.0, -5.0),
                    target_pos=(-34.0, 8.0, -65.0),
                    power=140.0,
                    dest_mode="erase",
                    dest_radius=7.0,
                    strength=1.6,
                )
                evs = []
                for _ in range(30):
                    evs.extend(game.combat_feel.step_projectiles(game, 0.04))
                self.assertTrue(any("pierce:hollow_purple" in e for e in evs), evs)
                self.assertTrue(game.collision.breached_colliders)
                self.assertTrue(game.erased_env_indexes or game.displaced_env_indexes)
            finally:
                game.close()

    def test_mid_air_beam_clash_mutual_and_overwhelming(self):
        with tempfile.TemporaryDirectory(prefix="beam-clash-") as td:
            game = world_game.WorldGame(96, 32, backend="raster", runtime_dir=Path(td), scene_id="shibuya_crossing")
            try:
                # 1) Equal power mutual explosion (Reversal Red vs Fuga Flame)
                game.combat_feel.spawn_projectile(
                    "gojo-1", "team_a", "reversal_red", (-12.0, 6.0, 0.0), (12.0, 6.0, 0.0),
                    power=80.0, dest_mode="blast", dest_radius=6.0, strength=1.3,
                )
                game.combat_feel.spawn_projectile(
                    "sukuna-1", "team_b", "fuga_flame", (12.0, 6.0, 0.0), (-12.0, 6.0, 0.0),
                    power=85.0, dest_mode="blast", dest_radius=6.0, strength=1.3,
                )
                evs = []
                for _ in range(15):
                    evs.extend(game.combat_feel.step_projectiles(game, 0.04))
                self.assertTrue(any("beam_clash" in e for e in evs), evs)
                self.assertEqual(len(game.combat_feel.projectiles), 0)
                self.assertGreater(game.combat_feel.hitstop_remaining, 0.0)

                # 2) Overwhelming clash: Unlimited Purple (165) swallows weak Dismantle (42) and keeps flying!
                game.world.boss.dead = True
                game.combat_feel.reset()
                game.combat_feel.spawn_projectile(
                    "gojo-1", "team_a", "unlimited_purple", (-12.0, 6.0, 0.0), (20.0, 6.0, 0.0),
                    power=165.0, dest_mode="erase", dest_radius=8.0, strength=1.8,
                )
                game.combat_feel.spawn_projectile(
                    "sukuna-1", "team_b", "dismantle", (12.0, 6.0, 0.0), (-20.0, 6.0, 0.0),
                    power=42.0, dest_mode="shred", dest_radius=5.0, strength=1.1,
                )
                for _ in range(6):
                    game.combat_feel.step_projectiles(game, 0.04)
                survivors = [p.skill_name for p in game.combat_feel.projectiles]
                self.assertEqual(survivors, ["unlimited_purple"])
            finally:
                game.close()

    def test_long_range_ai_launches_physical_projectile_and_hits(self):
        with tempfile.TemporaryDirectory(prefix="ai-proj-") as td:
            game = world_game.WorldGame(
                120, 40, backend="raster", runtime_dir=Path(td),
                scene_id="shibuya_crossing", duel_preset="shinjuku",
            )
            try:
                gojo = next(a for a in game.roster.actors.values() if a.preset == shinjuku_duel.GOJO_PRESET)
                sukuna = next(a for a in game.roster.actors.values() if a.preset == shinjuku_duel.SUKUNA_PRESET)
                # Exercise the real opening policy in a clear lane. The
                # player-controlled opponent provides no inputs: this checks
                # projectile flight, not whether a dueling AI counters it.
                game.battle_phase = 1
                sukuna._player_controlled = True
                boss_ai.resolve_actor_motion(game, gojo, -14.0, -4.0)
                boss_ai.resolve_actor_motion(game, sukuna, 14.0, -4.0)
                hp_before = sukuna.hp
                launch = f"{gojo.identifier}:proj_launch:lapse_blue:{sukuna.identifier}"
                hit = f"proj_hit:lapse_blue:{sukuna.identifier}"
                evs = []

                for _ in range(45):
                    game.elapsed += 0.04
                    evs.extend(boss_ai.step_all(game, 0.04))
                    if launch in evs:
                        break
                self.assertIn(launch, evs)
                self.assertEqual(game.battle_phase, 1)
                self.assertFalse(game.domain_manager.active)
                self.assertNotIn(hit, evs)
                self.assertEqual(sukuna.hp, hp_before, "launch must not inflict hitscan damage")
                shot, = game.combat_feel.projectiles
                self.assertEqual((shot.owner_id, shot.skill_name), (gojo.identifier, "lapse_blue"))
                self.assertGreaterEqual(math.dist(shot.position, boss_ai._actor_pos(sukuna)), 16.0)
                origin = tuple(shot.position)

                game.elapsed += 0.04
                evs.extend(boss_ai.step_all(game, 0.04))
                self.assertIn(shot, game.combat_feel.projectiles)
                self.assertGreater(shot.position[0], origin[0])
                self.assertLess(math.dist(shot.position, boss_ai._actor_pos(sukuna)),
                                math.dist(origin, boss_ai._actor_pos(sukuna)))
                game.render()  # The in-flight projectile is renderable.

                for _ in range(30):
                    game.elapsed += 0.04
                    evs.extend(boss_ai.step_all(game, 0.04))
                    if hit in evs:
                        break
                self.assertIn(hit, evs)
                self.assertNotIn(shot, game.combat_feel.projectiles)
                self.assertLess(sukuna.hp, hp_before)
                self.assertEqual(gojo._duel_blue_hit[0], sukuna.identifier)
            finally:
                game.close()

    def test_procedural_limb_animation_moves_parts_without_drift_and_draws_vs_bars(self):
        with tempfile.TemporaryDirectory(prefix="anim-bars-") as td:
            game = world_game.WorldGame(160, 48, backend="raster", runtime_dir=Path(td), scene_id="shibuya_crossing")
            try:
                game.world.boss.roster_visible = False
                game.world.boss.dead = True
                sp_g = world_runtime.basic_spawn(shinjuku_duel.GOJO_PRESET, anchor=(-8.0, -4.0), hp=1800.0, faction="team_a")
                sp_s = world_runtime.basic_spawn(shinjuku_duel.SUKUNA_PRESET, anchor=(8.0, -4.0), hp=1850.0, faction="team_b")
                gojo = game.roster._create_dynamic_actor(sp_g)
                sukuna = game.roster._create_dynamic_actor(sp_s)
                game.roster._apply_spawn_stats(gojo, sp_g)
                game.roster._apply_spawn_stats(sukuna, sp_s)
                game.roster.actors[gojo.identifier] = gojo
                game.roster.actors[sukuna.identifier] = sukuna

                # Trigger telegraph wind-up on Gojo and verify arm glyphs raise upward cleanly
                gojo.ai_target_id = sukuna.identifier
                sukuna.ai_target_id = gojo.identifier
                gojo.ai_telegraph = 0.35
                arm_idxs = gojo.part_glyphs["gojo-arm"]
                y_before = float(game.rasterizer.offsets[arm_idxs[0], 1])
                combat_feel.step_actor_animations(game, 0.05, 1.0)
                y_windup = float(game.rasterizer.offsets[arm_idxs[0], 1])
                self.assertGreater(y_windup, y_before + 0.8)

                # Clear telegraph -> animation delta cleanly resets (zero cumulative drift!)
                gojo.ai_telegraph = 0.0
                combat_feel.step_actor_animations(game, 0.05, 0.0)
                y_rest1 = float(game.rasterizer.offsets[arm_idxs[0], 1])
                combat_feel.step_actor_animations(game, 0.05, 0.0)
                y_rest2 = float(game.rasterizer.offsets[arm_idxs[0], 1])
                self.assertAlmostEqual(y_rest1, y_rest2, places=4)
                self.assertGreater(y_windup, y_rest1 + 1.5)

                # Damage Sukuna -> verify delayed damage trail & VS bars render cleanly
                sukuna._display_hp = 1850.0
                sukuna.hp = 1200.0
                game.render()
                combat_feel.draw_boss_health_bars(game, dt=0.05)
                self.assertGreater(sukuna._display_hp, sukuna.hp)
                self.assertLess(sukuna._display_hp, 1850.0)
            finally:
                game.close()


if __name__ == "__main__":
    unittest.main()
