"""Prove actual gate decisions, not arbitrary archetype or skill-name perks."""

from dataclasses import replace
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import skill_boss_blueprint_loader
import domain_engine
import mahoraga_adaptation as adaptation
import skill_composition
import universal_combat_rules as rules
from world_boss import MonsterActor


def fighter(identifier, preset, x, faction):
    return MonsterActor(identifier, preset, (x, 0.0), (), 0.0,
                        1000.0, 1000.0, faction=faction)


class DeclarativeCombatRulesTest(unittest.TestCase):
    def setUp(self):
        self.manager = domain_engine.DomainManager()
        self.gojo = fighter("defender", "gojo_satoru", 3.0, "team_b")
        self.sukuna = fighter("caster", "ryomen_sukuna", -3.0, "team_a")
        self.wheel = fighter("wheel", "mahoraga", 0.0, "team_b")
        self.game = SimpleNamespace(
            elapsed=0.0, roster=SimpleNamespace(actors={
                a.identifier: a for a in (self.gojo, self.sukuna, self.wheel)
            }),
        )

    def hit(self, attacker, skill, token=None):
        return rules.evaluate_universal_combat_hit(
            self.game, attacker, self.gojo, skill, adaptation_exposure=token,
        )

    def test_skill_name_is_not_distance_bypass_or_domain_contact(self):
        armor_filter = rules.get_universal_profile(self.gojo).defense.approach_damage_mult
        for skill in ("dismantle", "cleave", "black_flash", "unlimited_void",
                      "world_shrine_spatial_nova", "void_purple_dimension"):
            with self.subTest(skill=skill):
                verdict = self.hit(self.sukuna, skill)
                self.assertFalse(verdict.bypassed_defense)
                self.assertEqual(verdict.damage_mult, armor_filter)
        for skill in ("world_cutting_slash", "domain_amplification"):
            with self.subTest(skill=skill):
                self.assertTrue(self.hit(self.sukuna, skill).bypassed_defense)
        self.gojo.domain_burnout = 1.0
        verdict = self.hit(self.sukuna, "cleave")
        self.assertFalse(verdict.bypassed_defense)
        self.assertGreaterEqual(verdict.damage_mult, 1.0)

    def test_only_completed_boundary_and_eligible_strike_allow_adaptive_bypass(self):
        for _ in range(4):
            self.wheel.register_adaptation("dismantle")
        self.assertEqual(self.wheel.adaptation_immune, {"slash"})
        self.assertFalse(self.hit(self.wheel, "arcane_impact").bypassed_defense)
        self.assertEqual(self.wheel.adaptation_stacks, {"slash": 4})
        for turn in range(1, 5):
            token = adaptation.AdaptationExposure()
            self.assertFalse(self.hit(self.wheel, "spatial_slash", token).bypassed_defense)
            self.assertEqual(self.wheel.adaptation_stacks[rules.SPATIAL_SUBDIVISION], turn)
            self.assertFalse(self.hit(self.wheel, "spatial_slash", token).bypassed_defense)
            self.assertEqual(self.wheel.adaptation_stacks[rules.SPATIAL_SUBDIVISION], turn)
        self.assertTrue(self.hit(self.wheel, "spatial_slash", adaptation.AdaptationExposure()).bypassed_defense)
        self.assertFalse(self.hit(self.wheel, "arcane_impact").bypassed_defense)
        self.sukuna.adaptation_immune.add(rules.SPATIAL_SUBDIVISION)
        self.assertFalse(self.hit(self.sukuna, "spatial_slash").bypassed_defense)
        self.assertEqual(self.wheel.adaptation_immune, {"slash", rules.SPATIAL_SUBDIVISION})
        self.assertNotIn("adaptive_cut", self.wheel.adaptation_immune)
        self.assertEqual(adaptation.phenomenon_for("cleave", "slash"), "adaptive_cut")

    def test_offline_json_declaration_preserves_identity_through_composition(self):
        def payload(identifier, **kwargs):
            return {
                "skill_id": identifier, "group": "slash_spatial", "label": "Sample",
                "action": "slash", "stage": 2, "sigil": "/", "accent": "#ffffff",
                "channels": ["hp_damage", "terrain"], "vector_mode": "slice", "vector_strength": 1.0,
                "hp_damage": 40.0,
                "cast_kind": "slash", **kwargs,
            }

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "skill.json"
            with patch.dict(skill_composition.SKILL_BLUEPRINTS), patch.dict(skill_composition.COMPONENTS), \
                    patch.dict(skill_composition.COMPONENT_GROUPS), patch.dict(skill_composition.COMPONENT_LABELS), \
                    patch.dict(skill_composition.COMPONENT_ACTIONS), patch.dict(skill_composition.COMPONENT_STAGES), \
                    patch.dict(skill_composition.COMPONENT_SIGILS), patch.dict(skill_composition.COMPONENT_ACCENTS), \
                    patch.dict(skill_composition.SKILL_TYPE_GROUPS, {
                        key: dict(values) for key, values in skill_composition.SKILL_TYPE_GROUPS.items()
                    }):
                source.write_text(json.dumps(payload(
                    "quartz_shear", combat_rule={"delivery": "approach", "phenomenon": "adaptive_cut"},
                )), encoding="utf-8")
                self.assertEqual(skill_boss_blueprint_loader.load_skill_blueprints_dir(directory), ["quartz_shear"])
                combined = skill_composition.compose_skills(("quartz_shear", "dismantle", "multicast_split"))
                self.assertEqual(set(combined.components), {"quartz_shear", "dismantle", "multicast_split"})
                self.assertEqual(adaptation.phenomenon_for("quartz_shear", "slash_spatial"), "adaptive_cut")
                self.assertEqual(adaptation.phenomenon_for("dismantle", "slash_spatial"), "slash")
                self.assertFalse(self.hit(self.sukuna, "quartz_shear").bypassed_defense)
                source.write_text(json.dumps(payload(
                    "quartz_coordinate", combat_rule={"delivery": "coordinate_cut", "phenomenon": "world_slash"},
                )), encoding="utf-8")
                self.assertEqual(skill_boss_blueprint_loader.load_skill_blueprints_dir(directory), ["quartz_coordinate"])
                self.assertTrue(self.hit(self.sukuna, "quartz_coordinate").bypassed_defense)

        for entry in ({"delivery": "domain_sure_hit"}, {"pierces_distance": True},
                      {"phenomenon": rules.SPATIAL_SUBDIVISION}):
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                rules.compile_attack_spec("invalid", entry, cast_kind="slash")

    def test_domain_pointwise_overlap_blocks_learning_until_coverage_is_unopposed(self):
        shrine = replace(domain_engine.BUILTIN_DOMAINS["malevolent_shrine"],
                         radius=9.0, shell_pressure_dps=0.0)
        void = replace(domain_engine.BUILTIN_DOMAINS["unlimited_void"], radius=9.0)
        active_shrine = self.manager.expand(self.game, self.sukuna, shrine)
        active_void = self.manager.expand(self.game, self.gojo, void)
        self.assertIsNotNone(self.manager.clash)
        self.manager.update(self.game, 0.2)
        self.assertEqual(self.wheel.hp, 1000.0)
        self.assertEqual(self.wheel.adaptation_stacks, {})
        self.assertEqual(active_shrine.last_contact_at, {})
        self.assertEqual(active_void.last_contact_at, {})

        # Leave the competing field but stay within the original Shrine.
        self.wheel.anchor = (-8.0, 0.0)
        self.manager.update(self.game, 0.2)
        self.assertEqual(self.wheel.hp, 990.0)
        self.assertEqual(self.wheel.adaptation_stacks, {"adaptive_cut": 1})
        self.manager.update(self.game, 0.2)
        self.assertAlmostEqual(self.wheel.hp, 983.5)
        self.assertEqual(self.wheel.adaptation_stacks, {"adaptive_cut": 1})
        self.wheel.anchor = (-20.0, 0.0)
        self.manager.update(self.game, 0.2)
        self.assertAlmostEqual(self.wheel.hp, 983.5)

    def test_actual_unopposed_sure_hit_bypasses_natural_spatial_filter(self):
        shrine = replace(domain_engine.BUILTIN_DOMAINS["malevolent_shrine"], radius=9.0)
        active = self.manager.expand(self.game, self.sukuna, shrine)
        self.manager.update(self.game, 0.2)
        self.assertEqual(self.gojo.last_hit, shrine.sure_hit_dps * 0.2)
        self.assertIn(self.gojo.identifier, active.last_contact_at)


if __name__ == "__main__":
    unittest.main()
