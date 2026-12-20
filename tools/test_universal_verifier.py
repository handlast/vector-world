"""Unit tests for the domain-agnostic universal verifier (Verifier v1)."""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import universal_verifier as uv  # noqa: E402


BANNED_ENGLISH_WORDS = (
    "qfront",
    "gojo",
    "sukuna",
    "shibuya",
    "shinjuku",
    "tokyo",
    "magnet",
    "station",
    "mahoraga",
    "furnace",
    "shrine",
    "dismantle",
    "cleave",
    "limitless",
    "hollow",
    "concrete",
    "brick",
    "glass",
    "building",
    "voxel",
    "shatter",
    "red",
    "blue",
    "purple",
)

BANNED_CHINESE_WORDS = (
    "五条",
    "宿傩",
    "赫",
    "苍",
    "茈",
    "御厨子",
    "灶",
    "魔虚罗",
    "涩谷",
    "新宿",
    "混凝土",
    "建筑",
    "大楼",
    "技能",
    "体素",
)


class UniversalVerifierTest(unittest.TestCase):
    def test_01_core_source_contains_zero_domain_words(self):
        source = (TOOLS_DIR / "universal_verifier.py").read_text(encoding="utf-8")
        lowered = source.lower()
        for word in BANNED_ENGLISH_WORDS:
            match = re.search(rf"\b{re.escape(word)}\b", lowered)
            self.assertIsNone(match, f"Forbidden domain term found in core verifier: {word!r}")
        for word in BANNED_CHINESE_WORDS:
            self.assertNotIn(word, source, f"Forbidden domain term found in core verifier: {word!r}")

    def test_02_pass_fail_untested_three_states_and_exit_codes(self):
        case = {
            "case_id": "tri_state_case",
            "initial_state": {"seed": 1},
            "operations": [{"op_id": "op_a"}],
            "evidence_keys": [{"key": "val", "required": True}],
            "assertions": [{"op_id": "op_a", "evidence_key": "val", "operator": "exact_eq", "expected": 42}],
        }

        def make_adapter(cand_val):
            def _adapter(target, spec):
                return {"target_ref": target, "case_id": spec["case_id"], "ops": {"op_a": {"val": 42 if target == "base" else cand_val}}}

            return _adapter

        with tempfile.TemporaryDirectory() as tmp:
            res_pass = uv.verify("base", "cand", [case], adapter=make_adapter(42), output_dir=Path(tmp) / "p")
            self.assertEqual(res_pass.status, uv.STATUS_PASS)
            self.assertEqual(res_pass.exit_code, 0)
            self.assertIsNone(res_pass.first_diff)
            self.assertTrue((Path(tmp) / "p" / "verifier_report.json").is_file())
            self.assertFalse((Path(tmp) / "p" / "first_failure.json").exists())

            res_fail = uv.verify("base", "cand", [case], adapter=make_adapter(99), output_dir=Path(tmp) / "f")
            self.assertEqual(res_fail.status, uv.STATUS_FAIL)
            self.assertEqual(res_fail.exit_code, 1)
            self.assertIsNotNone(res_fail.first_diff)
            self.assertEqual(res_fail.first_diff["case_id"], "tri_state_case")
            self.assertEqual(res_fail.first_diff["op_id"], "op_a")
            self.assertEqual(res_fail.first_diff["evidence_key"], "val")
            self.assertEqual(res_fail.first_diff["expected"], 42)
            self.assertEqual(res_fail.first_diff["actual"], 99)
            failure_path = Path(tmp) / "f" / "first_failure.json"
            self.assertTrue(failure_path.is_file())
            scene = json.loads(failure_path.read_text(encoding="utf-8"))
            self.assertEqual(scene["first_diff"]["actual"], 99)

            res_untested = uv.verify("base", "cand", [case], adapter=make_adapter(None), output_dir=Path(tmp) / "u")
            self.assertEqual(res_untested.status, uv.STATUS_UNTESTED)
            self.assertEqual(res_untested.exit_code, 2)
            self.assertIsNone(res_untested.first_diff)
            self.assertTrue(len(res_untested.missing_evidence) >= 1)
            self.assertEqual(res_untested.missing_evidence[0]["status"], "unknown")

    def test_03_all_operators_and_no_offset_by_passing_assertions(self):
        cases = [
            {
                "case_id": "ops_suite",
                "initial_state": {},
                "operations": [{"op_id": "op1"}],
                "evidence_keys": [
                    {"key": "deep", "required": True},
                    {"key": "tag", "required": True},
                    {"key": "score", "required": True},
                    {"key": "flag", "required": True},
                    {"key": "latency", "required": True},
                    {"key": "perf", "required": True},
                ],
                "assertions": [
                    {"op_id": "op1", "evidence_key": "deep", "operator": "exact_eq", "compare_to": "baseline"},
                    {"op_id": "op1", "evidence_key": "tag", "operator": "in_set", "expected": ["alpha", "beta"]},
                    {"op_id": "op1", "evidence_key": "tag", "operator": "not_in_set", "expected": ["gamma"]},
                    {"op_id": "op1", "evidence_key": "score", "operator": "gt", "expected": 5},
                    {"op_id": "op1", "evidence_key": "score", "operator": "gte", "expected": 10},
                    {"op_id": "op1", "evidence_key": "score", "operator": "lt", "expected": 20},
                    {"op_id": "op1", "evidence_key": "score", "operator": "lte", "expected": 10},
                    {"op_id": "op1", "evidence_key": "flag", "operator": "bool_eq", "expected": True},
                    {"op_id": "op1", "evidence_key": "latency", "operator": "no_new_regression", "direction": "lower_is_better"},
                    {
                        "op_id": "op1",
                        "evidence_key": "perf",
                        "operator": "perf_reported",
                        "max_ratio": 1.05,
                        "max_memory_ratio": 1.1,
                        "max_ffi_overhead_ms": 0.2,
                        "max_copy_overhead_ms": 0.2,
                    },
                ],
            }
        ]

        def adapter(target, spec):
            if target == "base":
                return {
                    "target_ref": target, "case_id": spec["case_id"],
                    "ops": {
                        "op1": {
                            "deep": {"a": [1, 2], "b": {"c": True}},
                            "tag": "alpha",
                            "score": 10,
                            "flag": True,
                            "latency": 5.0,
                            "perf": {"p95_ms": 2.0, "p99_ms": 2.5, "max_ms": 3.0, "memory_mb": 100.0},
                        }
                    }
                }
            return {
                "target_ref": target, "case_id": spec["case_id"],
                "ops": {
                    "op1": {
                        "deep": {"a": [1, 2], "b": {"c": True}},
                        "tag": "alpha",
                        "score": 10,
                        "flag": True,
                        "latency": 4.2,
                        "perf": {
                            "p95_ms": 1.1,
                            "p99_ms": 1.4,
                            "max_ms": 1.8,
                            "memory_mb": 102.0,
                            "ffi_overhead_ms": 0.05,
                            "copy_overhead_ms": 0.02,
                        },
                    }
                }
            }

        res = uv.verify("base", "cand", cases, adapter=adapter)
        self.assertEqual(res.status, uv.STATUS_PASS)
        self.assertEqual(res.assertions_passed, 10)

        # Flip one deep field while keeping perf faster -> must still FAIL.
        def failing_adapter(target, spec):
            data = adapter(target, spec)
            if target == "cand":
                data["ops"]["op1"]["deep"]["b"]["c"] = False
            return data

        res_fail = uv.verify("base", "cand", cases, adapter=failing_adapter)
        self.assertEqual(res_fail.status, uv.STATUS_FAIL)
        self.assertEqual(res_fail.exit_code, 1)
        self.assertEqual(res_fail.assertions_passed, 9)
        self.assertEqual(res_fail.assertions_failed, 1)
        self.assertEqual(res_fail.first_diff["evidence_key"], "deep")

    def test_04_perf_demo_subprocess_adapter(self):
        adapter_cmd = [sys.executable, str(TOOLS_DIR / "verifier_adapters" / "perf_demo_adapter.py")]
        cases_path = TOOLS_DIR / "verifier_cases" / "perf_demo_cases.json"
        with tempfile.TemporaryDirectory() as tmp:
            res_pass = uv.verify("demo:slow", "demo:fast", cases_path, adapter=adapter_cmd, output_dir=Path(tmp) / "ok")
            self.assertEqual(res_pass.status, uv.STATUS_UNTESTED if sys.platform == "win32" else uv.STATUS_PASS)
            self.assertEqual(res_pass.exit_code, 2 if sys.platform == "win32" else 0)

            res_fail = uv.verify("demo:slow", "demo:wrong", cases_path, adapter=adapter_cmd, output_dir=Path(tmp) / "bad")
            self.assertEqual(res_fail.status, uv.STATUS_FAIL)
            self.assertEqual(res_fail.exit_code, 1)
            self.assertEqual(res_fail.first_diff["evidence_key"], "checksum")


if __name__ == "__main__":
    unittest.main()
