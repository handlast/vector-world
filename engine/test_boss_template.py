"""Tests for the Universal Boss Generation Template (engine/boss_template.py)."""

import json
import unittest

from boss_template import (
    BUILTIN_BOSS_BLUEPRINTS,
    compile_boss_blueprint,
    export_frontend_manifest,
    register_blueprint_chants,
    register_boss_blueprint,
)
from universal_combat_rules import LAYER_COORDINATE_CUT, LAYER_DOMAIN_RULE, LAYER_FUSION_BURST


class BossTemplateTests(unittest.TestCase):
    def test_builtin_gojo_and_sukuna_blueprints(self):
        self.assertIn("gojo_satoru", BUILTIN_BOSS_BLUEPRINTS)
        self.assertIn("ryomen_sukuna", BUILTIN_BOSS_BLUEPRINTS)

        gojo = BUILTIN_BOSS_BLUEPRINTS["gojo_satoru"]
        self.assertTrue(gojo.has_distance_barrier)
        by_id = {s.skill_id: s for s in gojo.skills}
        self.assertEqual(by_id["hollow_purple"].vfx_archetype, "plow_to_detonate")
        self.assertEqual(by_id["unlimited_purple"].vfx_archetype, "implode_to_detonate")
        self.assertEqual(by_id["unlimited_purple"].to_attack_spec().layer, LAYER_FUSION_BURST)

        sukuna = BUILTIN_BOSS_BLUEPRINTS["ryomen_sukuna"]
        s_by_id = {s.skill_id: s for s in sukuna.skills}
        self.assertEqual(s_by_id["world_cutting_slash"].to_attack_spec().layer, LAYER_COORDINATE_CUT)
        self.assertEqual(s_by_id["malevolent_shrine"].to_attack_spec().layer, LAYER_DOMAIN_RULE)

    def test_compile_custom_boss_from_json_and_export_manifest(self):
        custom_json = json.dumps({
            "boss_id": "void_monarch_test",
            "name_cn": "虚空君主",
            "faction": "abyss",
            "max_hp": 1500,
            "max_poise": 400,
            "rig": {"torso": [1.2, 1.1, 1.1], "primary_color": "#55ffaa", "accent_color": "#ffffff"},
            "skills": [
                {
                    "hotkey": "1",
                    "skill_id": "abyss_singularity",
                    "title_cn": "深渊奇点",
                    "cast_kind": "orb",
                    "vfx_archetype": "inward_singularity",
                    "combat_rule": {"delivery": "vector_control", "phenomenon": "gravity_well"},
                    "destruction": {"mode": "uproot", "radius": 16.0, "depth": 30.0, "strength": 2.0},
                },
                {
                    "hotkey": "2",
                    "skill_id": "abyss_detonation",
                    "title_cn": "虚空终焉爆",
                    "cast_kind": "beam",
                    "vfx_archetype": "implode_to_detonate",
                    "combat_rule": {"delivery": "fusion", "phenomenon": "void_collapse"},
                    "destruction": {"mode": "erase", "radius": 32.0, "depth": 60.0, "strength": 3.5},
                },
            ],
        })
        bp = compile_boss_blueprint(custom_json)
        manifest = export_frontend_manifest(bp)
        self.assertEqual(manifest["boss_id"], "void_monarch_test")
        self.assertEqual(manifest["skills"]["abyss_detonation"]["vfx_archetype"], "implode_to_detonate")
        self.assertEqual(manifest["skills"]["abyss_detonation"]["destruction"]["radius"], 32.0)

    def test_rejects_unknown_vfx_archetype(self):
        with self.assertRaises(ValueError):
            register_boss_blueprint({
                "boss_id": "bad_boss",
                "name_cn": "异常",
                "skills": [{
                    "hotkey": "1",
                    "skill_id": "bad_skill",
                    "title_cn": "未知",
                    "cast_kind": "orb",
                    "vfx_archetype": "nonexistent_fx",
                    "combat_rule": {"delivery": "approach"},
                }],
            })



    def test_register_blueprint_chants_into_anime_director(self):
        from anime_director import ChantSpec
        bp = compile_boss_blueprint({
            "boss_id": "test_temp_boss",
            "name_cn": "测试首领",
            "skills": [{
                "hotkey": "1",
                "skill_id": "temp_void_burst",
                "title_cn": "虚空爆",
                "cast_kind": "beam",
                "vfx_archetype": "implode_to_detonate",
                "combat_rule": {"delivery": "fusion", "phenomenon": "void_burst"},
                "destruction": {"mode": "erase", "radius": 24.0, "depth": 40.0, "strength": 3.0},
            }],
        })
        lib = {}
        added = register_blueprint_chants(bp, lib, ChantSpec)
        self.assertEqual(added, ["temp_void_burst"])
        self.assertEqual(lib["temp_void_burst"].destroy_radius, 24.0)

if __name__ == "__main__":
    unittest.main()
