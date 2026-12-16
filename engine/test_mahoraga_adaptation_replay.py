"""Controlled replays of Mahoraga's wheel using real combat entry points."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import boss_ai
import skill_composition
import world_game
import world_runtime


class MahoragaAdaptationReplayTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="mahoraga-replay-")
        self.addCleanup(directory.cleanup)
        runtime = Path(directory.name)
        scene = runtime / "arena.json"
        world_runtime.atomic_write_json(scene, {
            "scene_id": "mahoraga_replay_range", "name": "Wheel Test Range",
            "terrain": "flat_city", "extent": 36,
            "start": [0.0, 24.0], "arena_center": [12.0, -20.0],
            "boss_preset": "colossus", "props": [],
        })
        world_runtime.atomic_write_json(runtime / "world-roster.json", world_runtime.default_roster([
            world_runtime.basic_spawn("mahoraga", anchor=(0.0, 0.0),
                                      identifier="replay-mahoraga", faction="team_b"),
            world_runtime.basic_spawn("ryomen_sukuna", anchor=(-19.0, 0.0),
                                      identifier="replay-caster", faction="team_a"),
            world_runtime.basic_spawn("gojo_satoru", anchor=(-19.0, -6.0),
                                      identifier="replay-gojo", faction="team_a"),
        ]))
        self.game = world_game.WorldGame(
            64, 24, backend="raster", runtime_dir=runtime, scene_path=scene,
        )
        self.addCleanup(self.game.close)
        self.mahoraga = self.game.roster.actors["replay-mahoraga"]
        self.attacker = self.game.roster.actors["replay-caster"]
        self.gojo = self.game.roster.actors["replay-gojo"]
        self.assertEqual(self.mahoraga.preset, "mahoraga")
        self.assertEqual(self.mahoraga.adaptation_stacks, {})

    def _projectile(self, skill, *, misses=False):
        """Run flight and collision, observing—not replacing—the damage result."""
        feel = self.game.combat_feel
        power, _family, dest_mode, radius, strength = boss_ai.SKILL_DAMAGE_PROFILE[skill]
        owner = self.gojo if skill in {"lapse_blue", "reversal_red", "arcane_impact"} else self.attacker
        aim_point = boss_ai.furnace_cast_point if skill == "fuga_flame" else boss_ai._actor_pos
        to = aim_point(self.mahoraga)
        if misses:
            to = (to[0], to[1], to[2] + 22.0)
        shot = feel.spawn_projectile(
            owner.identifier, owner.faction, skill,
            aim_point(owner), to, power=power,
            dest_mode=dest_mode, dest_radius=radius, strength=strength,
        )
        start = tuple(shot.position)
        before = self.mahoraga.hp
        effects = []
        with patch.object(boss_ai, "_resolve_skill_hit", wraps=boss_ai._resolve_skill_hit) as resolve:
            for _ in range(160):
                effects.extend(feel.step_projectiles(self.game, 0.02))
                if all(active.identifier != shot.identifier for active in feel.projectiles):
                    break
        self.assertNotEqual(tuple(shot.position), start, "The shot never flew")
        self.assertFalse(any(active.identifier == shot.identifier for active in feel.projectiles))
        if misses:
            resolve.assert_not_called()
            self.assertFalse(any(event.startswith("proj_hit:") for event in effects), effects)
            self.assertEqual(self.mahoraga.hp, before)
            return 0.0
        resolve.assert_called_once()
        self.assertIn(f"proj_hit:{skill}:{self.mahoraga.identifier}", effects)
        self.assertIs(resolve.call_args.args[2], self.mahoraga)
        return before - self.mahoraga.hp

    def _free_aim_slash(self):
        # A player camera makes the curve; the engine must find the target's
        # actual posed glyphs and spend health through WorldGame.
        raster = self.game.rasterizer
        indexes = np.asarray(self.mahoraga.part_glyphs["mahoraga-torso"])
        indexes = indexes[raster.active[indexes]]
        points = raster.positions[indexes] + raster.offsets[indexes]
        self.assertGreater(len(points), 0)
        point = points[np.argmin(np.linalg.norm(points - points.mean(axis=0), axis=1))]
        x, y, z = map(float, point)
        camera = world_game.FlyCamera((x, y, z + 12), yaw=0.0, pitch=0.0)
        curve = self.game._make_slash_curve(140.0, None, camera)
        hits = self.game.roster.hit_curve(curve)
        self.assertTrue(any(hit.actor is self.mahoraga for hit in hits))
        before = self.mahoraga.hp
        self.game.fire_spatial_slash(140.0, camera_snapshot=camera)
        return before - self.mahoraga.hp

    def test_repeated_real_slash_projectiles_progress_to_immunity(self):
        self._projectile("dismantle", misses=True)
        self.assertEqual(self.mahoraga.adaptation_stacks, {})
        self.assertEqual(self.mahoraga.adaptation_turn_count, 0)
        damage = []
        for turn in range(1, 6):
            damage.append(self._projectile("dismantle"))
            self.assertEqual(self.mahoraga.adaptation_stacks, {"slash": min(turn, 4)})
            self.assertEqual(self.mahoraga.adaptation_turn_count, min(turn, 4))
            self.assertEqual(self.mahoraga.adaptation_last_family, "slash")
        self.assertGreater(damage[0], 0.0)
        for value, factor in zip(damage, [1.0, 0.65, 0.35, 0.15, 0.0]):
            self.assertAlmostEqual(value / damage[0], factor)
        self.assertIn("slash", self.mahoraga.adaptation_immune)

    def test_projectile_and_free_aim_share_slash_but_not_impact_or_fresh_fire(self):
        self.assertGreater(self._projectile("dismantle"), 0.0)
        self.assertGreater(self._free_aim_slash(), 0.0)
        self.assertGreater(self._projectile("dismantle"), 0.0)
        self.assertGreater(self._projectile("dismantle"), 0.0)
        self.assertEqual(self.mahoraga.adaptation_turn_count, 4)
        self.assertEqual(self.mahoraga.adaptation_stacks, {"slash": 4})
        self.assertEqual(self._free_aim_slash(), 0.0)
        self.assertEqual(self.mahoraga.adaptation_turn_count, 4)

        self.assertGreater(self._projectile("arcane_impact"), 0.0)
        self.assertEqual(self.mahoraga.adaptation_stacks, {"slash": 4, "impact": 1})
        before_fire = dict(self.mahoraga.adaptation_stacks)
        count = self.mahoraga.adaptation_turn_count
        self.assertGreater(self._projectile("fuga_flame"), 0.0)
        self.assertTrue(self.mahoraga.alive)
        self.assertEqual(self.mahoraga.adaptation_stacks, {**before_fire, "fire": 1})
        self.assertEqual(self.mahoraga.adaptation_turn_count, count + 1)
        self.assertNotIn("fire", self.mahoraga.adaptation_immune)

    def test_cleave_still_damages_after_dismantle_immunity(self):
        for _ in range(4):
            self.assertGreater(self._projectile("dismantle"), 0.0)
        self.assertEqual(self._projectile("dismantle"), 0.0)

        # Cleave is not a projectile in the actual combat path. Put Sukuna
        # within contact range and use the same melee resolver as the bridge.
        mx, mz = self.mahoraga.anchor
        self.attacker.anchor = (mx - 2.0, mz)
        profile = boss_ai.resolve_profile(self.attacker)
        hp_before = self.mahoraga.hp
        actual = boss_ai._apply_damage_to_actor(self.game, self.attacker, self.mahoraga, "cleave", profile)
        self.assertGreater(actual, 0.0)
        self.assertLess(self.mahoraga.hp, hp_before)
        self.assertEqual(self.mahoraga.adaptation_stacks, {"slash": 4, "adaptive_cut": 1})
        self.assertEqual(self.mahoraga.adaptation_immune, {"slash"})

    def test_learning_new_families_never_forgets_completed_immunities(self):
        attacks = (("dismantle", "slash"), ("lapse_blue", "gravity"),
                   ("reversal_red", "force"), ("arcane_impact", "impact"))
        learned = {}
        for skill, family in attacks:
            for _ in range(4):
                self.assertGreater(self._projectile(skill), 0.0)
            learned[family] = skill
            self.assertEqual(self.mahoraga.adaptation_immune, set(learned))
            self.assertEqual(self.mahoraga.adaptation_stacks, dict.fromkeys(learned, 4))
            for known_attack in learned.values():
                self.assertEqual(self._projectile(known_attack), 0.0)
            self.assertEqual(self.mahoraga.adaptation_turn_count, 4 * len(learned))
        self.assertTrue(self.mahoraga.alive)

    def test_three_contacts_from_one_composed_cast_only_teach_once(self):
        self.game.left_composite = skill_composition.compose_skills(("spatial_slash", "multicast_split"))
        camera = world_game.FlyCamera((0.0, 13.0, 10.0), yaw=0.0, pitch=0.0)
        before = self.mahoraga.hp
        with patch.object(self.game, "_apply_slash_hits", wraps=self.game._apply_slash_hits) as hit:
            self.game.use_skill("left", 140.0, camera_snapshot=camera)
        self.assertEqual(hit.call_count, 3)
        for call in hit.call_args_list:
            self.assertTrue(any(contact.actor is self.mahoraga for contact in call.args[1]))
        self.assertLess(self.mahoraga.hp, before)
        self.assertEqual(self.mahoraga.adaptation_stacks, {"slash": 1})
        self.assertEqual(self.mahoraga.adaptation_turn_count, 1)

    def test_one_native_shrine_pays_damage_across_ticks_but_learns_only_once(self):
        before = self.mahoraga.hp
        self.game.cast_domain_expansion("malevolent_shrine", radius=38.0)
        self.assertEqual(len(self.game.active_domains), 1)
        self.assertLess(self.mahoraga.hp, before, "Opening sure-hit never reached the actor")
        self.assertEqual(self.mahoraga.adaptation_stacks, {"adaptive_cut": 1})
        for _ in range(3):
            before = self.mahoraga.hp
            self.game._update_fields_and_domains(0.25)
            self.assertLess(self.mahoraga.hp, before, "A paid domain tick was silently discarded")
            self.assertEqual(self.mahoraga.adaptation_stacks, {"adaptive_cut": 1})
            self.assertEqual(self.mahoraga.adaptation_turn_count, 1)

    def test_waiting_in_a_live_roster_does_not_learn_a_second_exposure(self):
        self._projectile("dismantle")
        # Hold the controllers still but advance the real physics, effects
        # and AI clock through the old 4.5-second passive-wheel window.
        for actor in (self.mahoraga, self.attacker, self.gojo):
            actor._player_controlled = True
        self.assertGreaterEqual(len(self.game.roster.actors), 2)
        start = self.game.elapsed
        for _ in range(104):
            self.game.update(0.05)
        self.assertGreater(self.game.elapsed - start, 4.5)
        self.assertEqual(self.mahoraga.adaptation_stacks, {"slash": 1})
        self.assertEqual(self.mahoraga.adaptation_turn_count, 1)

    def test_no_wheel_turn_or_counter_on_lethal_fourth_native_hit(self):
        import skill_runtime
        from mahoraga_adaptation import AdaptationExposure
        a = self.mahoraga
        exposure = AdaptationExposure()
        def strike():
            return skill_runtime.apply_boss_damage_and_counterplay(
                self.game, a, "dismantle", "slash_spatial", 30., adaptation_exposure=exposure)
        self.assertEqual(strike()["events"], ["mahoraga-wheel:1/4"])
        self.assertFalse(strike()["events"])
        self.assertEqual(a.adaptation_turn_count, 1)
        for _ in range(2):
            exposure = AdaptationExposure()
            strike()
        exposure = AdaptationExposure()
        a.hp = 1.
        before = self.game.player_hp
        self.assertFalse(strike()["events"])
        self.assertFalse(a.alive)
        self.assertEqual(self.game.player_hp, before)
        self.assertEqual(a.adaptation_stacks, {"slash": 3})
        self.assertFalse(a.adaptation_immune or exposure.seen)

    def test_invulnerable_contacts_and_lethal_free_aim_do_not_teach(self):
        a = self.mahoraga
        self.game._invincible_until = {a.identifier: self.game.elapsed + 10.}
        self.assertEqual(self._free_aim_slash(), 0.)
        self.assertFalse(a.severed_parts or a.adaptation_stacks)
        self.game._invincible_until.clear()
        a.hp = 1.
        self.assertGreater(self._free_aim_slash(), 0.)
        self.assertFalse(a.alive or a.adaptation_stacks)

    def test_fire_and_pressure_are_independent_one_receipt_per_expanding_wave(self):
        from domain_engine import _FurnaceWave
        dm = self.game.domain_manager
        a, owner = self.mahoraga, self.attacker
        def wave(distance):
            before = a.hp
            x, z = a.anchor
            dm._furnace_waves.append(_FurnaceWave(
                owner.identifier, owner.faction, (x-distance, 0., z), 200., 55., 100., 80.))
            dm._step_furnace_waves(self.game, [a], .05)
            dm._step_furnace_waves(self.game, [a], 5.)
            return before - a.hp
        for amount in (360., 234., 126., 54., 0.):
            self.assertAlmostEqual(wave(0.), amount)
        self.assertEqual(a.adaptation_stacks, {"fire": 4})
        self.assertEqual(wave(301.), 0.)
        self.assertAlmostEqual(wave(250.), 108.)
        self.assertEqual(a.adaptation_stacks, {"fire": 4, "impact": 1})
        a.hp = 1.
        self.assertEqual(wave(250.), 1.)
        self.assertEqual(a.adaptation_turn_count, 5)


if __name__ == "__main__":
    unittest.main()
