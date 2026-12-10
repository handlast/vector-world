"""Contextual duel rules, independent of timings of a full/showcase fight."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import anime_director
import boss_ai
import combat_feel
import shinjuku_duel as duel


def fighter(preset, x, z=0, y=0, faction="team_a", **changes):
    values = dict(
        identifier=preset, preset=preset, anchor=(x, z), base_y=y,
        center_height=2.0, hp=1000.0, max_hp=1000.0, alive=True,
        roster_visible=True, faction=faction, ai_cast_count=0,
        ai_target_id="", ai_telegraph=0.0, ai_pending_skill="",
    )
    values.update(changes)
    return SimpleNamespace(**values)


class ShinjukuStyleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        duel.register_shinjuku_bosses()

    def setUp(self):
        self.gojo = fighter(duel.GOJO_PRESET, 0)
        self.sukuna = fighter(duel.SUKUNA_PRESET, 22, faction="team_b")
        self.game = SimpleNamespace(elapsed=10.0, battle_phase=2)

    def test_named_styles_at_matching_distances_and_height(self):
        for range_, gojo_skill, sukuna_skill in (
            (22.0, "lapse_blue", "dismantle"),
            (11.0, "reversal_red", "dismantle"),  # short range, still outside touch
            (8.0, "reversal_red", "domain_amplification"),
        ):
            with self.subTest(range=range_):
                self.sukuna.anchor = (range_, 0)
                self.assertEqual(duel._duel_style_skill(self.gojo, self.sukuna, now=10), gojo_skill)
                self.assertEqual(duel._duel_style_skill(self.sukuna, self.gojo, now=10), sukuna_skill)
        self.sukuna._duel_last_intent = {"domain_amplification": 9.0}
        self.assertEqual(duel._duel_style_skill(self.sukuna, self.gojo, now=10), "cleave")
        self.sukuna.base_y = 19.0
        self.assertEqual(duel._duel_style_skill(self.sukuna, self.gojo, now=10), "dismantle")

    def test_purple_needs_real_setup_same_target_and_phase(self):
        self.gojo.ai_cast_count = 30
        self.gojo.hp = 400.0
        duel._record_shinjuku_hit(self.game, self.gojo, self.sukuna, "lapse_blue", 0.0)
        self.assertEqual(duel._duel_style_skill(self.gojo, self.sukuna, now=10), "lapse_blue")
        duel._record_shinjuku_hit(self.game, self.gojo, self.sukuna, "lapse_blue", 24.0)
        self.game.elapsed = 13.0
        self.assertEqual(duel._duel_style_skill(self.gojo, self.sukuna, now=13), "reversal_red")
        duel._record_shinjuku_hit(self.game, self.gojo, self.sukuna, "reversal_red", 31.0)
        self.assertEqual(duel._duel_style_skill(self.gojo, self.sukuna, now=14), "unlimited_purple")
        self.assertNotEqual(duel._duel_style_skill(self.gojo, self.sukuna, now=14, phase=1), "unlimited_purple")
        self.assertNotEqual(duel._duel_style_skill(self.gojo, self.sukuna, now=19), "unlimited_purple")
        another = fighter("mahoraga", 22, faction="team_b")
        self.assertNotEqual(duel._duel_style_skill(self.gojo, another, now=14), "unlimited_purple")

    def test_burnout_hold_does_not_fall_through_to_generic_poke(self):
        for actor, target in ((self.gojo, self.sukuna), (self.sukuna, self.gojo)):
            actor.domain_burnout = 1.0
            self.assertEqual(boss_ai._pick_skill(actor, target, boss_ai.resolve_profile(actor), game=self.game), "")

    def test_completed_slashes_unlock_only_this_target(self):
        self.sukuna._world_slash_unlocked = True
        self.sukuna.hp = 20
        self.sukuna._mahoraga_summoned = self.sukuna._agito_summoned = True
        self.assertFalse(duel.world_slash_ready(self.sukuna, self.gojo))
        self.sukuna.ai_pending_skill = "dismantle"
        for skill in ("dismantle", "dismantle", "cleave", "cleave", "black_flash"):
            duel.record_completed_duel_skill(self.sukuna, self.gojo, skill)
        self.assertFalse(duel.world_slash_ready(self.sukuna, self.gojo))
        duel.record_completed_duel_skill(self.sukuna, self.gojo, "dismantle")
        self.assertTrue(duel.world_slash_ready(self.sukuna, self.gojo))
        self.assertEqual(duel._duel_style_skill(self.sukuna, self.gojo, now=10), "world_cutting_slash")
        self.assertNotEqual(duel._duel_style_skill(self.sukuna, self.gojo, now=10, phase=1), "world_cutting_slash")
        other_gojo = fighter(duel.GOJO_PRESET, 0, identifier="another-gojo")
        self.assertFalse(duel.world_slash_ready(self.sukuna, other_gojo))

    def test_blue_sidestep_uses_geometry_and_real_projectile_hit(self):
        for obstructed in (False, True):
            with self.subTest(obstructed=obstructed):
                feel = combat_feel.CombatFeelEngine()
                self.gojo.anchor = (0, 0)
                destination = duel.blue_evade_destination(self.gojo.anchor, (22, 0), (-22, 0), lambda x, z: obstructed)
                self.assertEqual(destination is None, obstructed)
                if destination is not None:
                    self.gojo.anchor = destination
                # Locked line is the original aiming vector, not the moved target.
                feel.spawn_projectile(
                    self.sukuna.identifier, self.sukuna.faction, "world_cutting_slash",
                    (22, 2, 0), (0, 2, 0), power=120, dest_mode="erase", dest_radius=8, strength=1,
                )
                game = SimpleNamespace(roster=SimpleNamespace(actors={
                    self.gojo.identifier: self.gojo, self.sukuna.identifier: self.sukuna,
                }))
                with patch.object(boss_ai, "_resolve_skill_hit") as hit:
                    for _ in range(12):
                        feel.step_projectiles(game, 0.035)
                    self.assertEqual(hit.call_count, int(obstructed))

    def test_summons_threshold_and_order_not_automatic(self):
        self.sukuna.hp = 421
        self.assertNotIn(duel._duel_style_skill(self.sukuna, self.gojo, now=10), ("summon_mahoraga", "summon_agito"))
        self.sukuna.hp = 350
        self.assertEqual(duel._duel_style_skill(self.sukuna, self.gojo, now=10), "summon_mahoraga")
        self.sukuna._mahoraga_summoned = True
        self.assertEqual(duel._duel_style_skill(self.sukuna, self.gojo, now=10), "summon_agito")
        self.sukuna.domain_burnout = 1.0
        self.assertEqual(duel._duel_style_skill(self.sukuna, self.gojo, now=10), "")

    def test_mahoraga_adapts_into_melee_and_agito_heals_when_needed(self):
        maho = fighter("mahoraga", 7, adaptation_stacks={"gravity": 2})
        self.assertEqual(duel._duel_style_skill(maho, self.gojo, now=10), "spatial_slash")
        maho.anchor = (18, 0)
        self.assertEqual(duel._duel_style_skill(maho, self.gojo, now=10), "")
        agito = fighter(duel.AGITO_PRESET, 16)
        self.assertEqual(duel._duel_style_skill(agito, self.gojo, now=10), "agito_nue_lightning")
        self.assertEqual(duel._duel_style_skill(agito, self.gojo, now=10, wounded_ally=True), "agito_deer_rct")
        agito._duel_last_intent = {"agito_deer_rct": 9}
        self.assertEqual(duel._duel_style_skill(agito, self.gojo, now=10, wounded_ally=True), "agito_nue_lightning")

    def test_director_observes_windup_without_synthetic_cast_or_motion(self):
        self.game.roster = SimpleNamespace(actors={a.identifier: a for a in (self.gojo, self.sukuna)})
        self.game.domain_manager = SimpleNamespace(active={})
        bridge = SimpleNamespace(
            game=self.game,
            _actor=self.game.roster.actors.get,
            _duelist=self.game.roster.actors.get,
            _opponent=lambda actor: self.sukuna if actor is self.gojo else self.gojo,
            _spawn_skill=Mock(),
        )
        director = anime_director.AnimeBattleDirector()
        for _ in range(90):
            director.step(bridge, 0.04)
        self.assertIsNone(director.serialize()["chant"])
        self.assertIsNone(director.active_combo)
        self.assertEqual((self.gojo.anchor, self.sukuna.anchor), ((0, 0), (22, 0)))
        self.assertFalse(director.start_chant(bridge, self.sukuna, "world_cutting_slash", self.gojo))
        self.gojo.ai_pending_skill, self.gojo.ai_telegraph = "lapse_blue", 0.6
        director.step(bridge, 0.04)
        preview = director.serialize()["chant"]
        self.assertEqual(preview["skill"], "lapse_blue")
        self.assertFalse(preview["released"])
        self.gojo.ai_pending_skill, self.gojo.ai_telegraph = "", 0
        director.step(bridge, 0.04)
        self.assertIsNone(director.serialize()["chant"])
        bridge._spawn_skill.assert_not_called()


if __name__ == "__main__":
    unittest.main()
