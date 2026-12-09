import unittest

import prompt_rule_compiler


class PromptRuleCompilerTest(unittest.TestCase):
    def test_demo_prompts_compile_to_bounded_rule_actions(self):
        cases = {
            "重力减半": {
                "type": "set_gravity",
                "actor": "current",
                "scale": 0.5,
            },
            "召唤黑洞吞噬大楼": {
                "type": "spawn_black_hole",
                "target": "nearest_building",
                "radius": 13.0,
            },
            "给五条悟满血并放无限制茈": {
                "type": "heal",
                "actor": "gojo",
                "fraction": 1.0,
            },
            "召唤魔虚罗": {
                "type": "spawn_actor",
                "preset": "mahoraga",
                "faction": "sukuna",
            },
            "把宿傩体型放大1.5倍": {
                "type": "set_actor_scale",
                "actor": "sukuna",
                "scale": 1.5,
            },
        }
        for prompt, expected in cases.items():
            with self.subTest(prompt=prompt):
                result = prompt_rule_compiler.compile_prompt(prompt)
                self.assertEqual(result.program["format"], "rule-dsl/1")
                self.assertIn(expected, result.program["actions"])
                self.assertEqual(result.provider, "local")

    def test_multiaction_prompt_orders_heal_and_skill(self):
        result = prompt_rule_compiler.compile_prompt(
            "给五条悟满血并放无限制茈"
        )
        self.assertEqual(
            [action["type"] for action in result.program["actions"]],
            ["heal", "cast_skill"],
        )
        self.assertEqual(result.program["actions"][1]["skill"], "unlimited_purple")

    def test_llm_provider_slot_is_validated_against_allowlist(self):
        def provider(_prompt):
            return {
                "format": "rule-dsl/1",
                "source": "ignored",
                "actions": [
                    {
                        "type": "cast_skill",
                        "actor": "gojo",
                        "skill": "unlimited_purple",
                    }
                ],
            }

        result = prompt_rule_compiler.compile_prompt("model wins", llm_provider=provider)
        self.assertEqual(result.provider, "llm")
        self.assertEqual(result.program["actions"][0]["skill"], "unlimited_purple")

        def unsafe_provider(_prompt):
            return {
                "format": "rule-dsl/1",
                "actions": [{"type": "execute_python", "code": "import os"}],
            }

        with self.assertRaises(ValueError):
            prompt_rule_compiler.compile_prompt("unsafe", llm_provider=unsafe_provider)

    def test_llm_provider_actions_use_same_bounds_and_required_fields(self):
        def provider(_prompt):
            return {
                "format": "rule-dsl/1",
                "actions": [
                    {
                        "type": "set_actor_scale",
                        "actor": "sukuna",
                        "scale": 999,
                        "execute_python": "ignored",
                    },
                    {"type": "set_time_scale", "scale": -10},
                    {
                        "type": "spawn_black_hole",
                        "target": "nearest_building",
                        "radius": 1e9,
                    },
                    {"type": "force_phase", "phase": 99.5},
                ],
            }

        result = prompt_rule_compiler.compile_prompt(
            "bounded model output",
            llm_provider=provider,
        )
        self.assertEqual(
            result.program["actions"],
            [
                {"type": "set_actor_scale", "actor": "sukuna", "scale": 3.0},
                {"type": "set_time_scale", "scale": 0.05},
                {
                    "type": "spawn_black_hole",
                    "target": "nearest_building",
                    "radius": 48.0,
                },
                {"type": "force_phase", "phase": 4},
            ],
        )

        def missing_required(_prompt):
            return {
                "format": "rule-dsl/1",
                "actions": [{"type": "heal", "actor": "gojo"}],
            }

        with self.assertRaises(ValueError):
            prompt_rule_compiler.compile_prompt(
                "missing fraction",
                llm_provider=missing_required,
            )

        def nonfinite(_prompt):
            return {
                "format": "rule-dsl/1",
                "actions": [{"type": "set_gravity", "scale": float("nan")}],
            }

        with self.assertRaises(ValueError):
            prompt_rule_compiler.compile_prompt(
                "nonfinite gravity",
                llm_provider=nonfinite,
            )


if __name__ == "__main__":
    unittest.main()
