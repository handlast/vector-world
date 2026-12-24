"""VW-142: Unit and counterexample tests for immutable support template cache."""
from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOL_PATH = REPO_ROOT / "tools" / "VW-142-support-template-cache.py"
EXPORTER_PATH = REPO_ROOT / "tools" / "VW-142-export-city-parts.mjs"

spec = importlib.util.spec_from_file_location("vw142_cache", TOOL_PATH)
assert spec and spec.loader
vw142 = importlib.util.module_from_spec(spec)
import sys
sys.modules["vw142_cache"] = vw142
spec.loader.exec_module(vw142)


class TestVW142SupportTemplateCache(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "city_30.json"
            subprocess.run(
                ["node", str(EXPORTER_PATH), "--seed", "11", "--count", "30", "--out", str(out_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            cls.city_data = json.loads(out_path.read_text(encoding="utf-8"))

    def test_real_city_dataset_loaded(self) -> None:
        self.assertEqual(self.city_data["building_count"], 30)
        self.assertGreater(self.city_data["total_parts"], 10000)

    def test_all_truth_and_counterexample_checks(self) -> None:
        res = vw142.verify_truth_and_counterexamples(self.city_data)
        for name, detail in res["checks"].items():
            with self.subTest(check=name):
                self.assertTrue(detail["pass"], f"Check failed: {name} -> {detail}")
        self.assertTrue(res["all_pass"])

    def test_ledger_hash_mismatch_rejected(self) -> None:
        b0 = self.city_data["buildings"][0]
        c, he, roles, bm = vw142.compute_local_arrays(b0)
        key = vw142.make_cache_key(c, he, roles, bm, b0["seed"], b0["dimensions"])
        cache = vw142.ImmutableSupportTemplateCache()
        tpl, _ = cache.get_or_build(key, c, he, roles, bm)
        bad_ledger = vw142.DamageLedger(owner_id="owner_bad", template_topology_hash="0" * 64, damaged_indices=(0,))
        with self.assertRaises(ValueError):
            cache.restore_from_ledger(tpl, bad_ledger, instance_id="inst_bad", origin_xz=(0.0, 0.0), base_y=0.16, yaw=0.0)

    def test_non_bearing_glass_cannot_relay_load(self) -> None:
        # Grounded glass panel under concrete block must NOT support concrete block
        c = np.asarray([[0.0, 0.5, 0.0], [0.0, 1.5, 0.0]], dtype=np.float64)
        he = np.asarray([[0.5, 0.5, 0.5], [0.5, 0.5, 0.5]], dtype=np.float64)
        roles = ("glass", "concrete")
        bm = np.asarray([False, True], dtype=bool)
        dims = {"frontage_w": 1.0, "lot_depth": 1.0, "total_h": 2.0, "floors": 2}
        key = vw142.make_cache_key(c, he, roles, bm, 1, dims)
        tpl = vw142.build_immutable_template(key, c, he, roles, bm)
        cache = vw142.ImmutableSupportTemplateCache()
        inst = cache.spawn_instance(tpl, owner_id="o_glass", instance_id="i_glass", origin_xz=(0.0, 0.0), base_y=0.0, yaw=0.0)
        sup = inst.compute_supported_mask()
        self.assertTrue(bool(sup[0]))   # glass itself touches ground
        self.assertFalse(bool(sup[1]))  # concrete above glass has NO bearing path

    def test_benchmark_interleaved_30_samples_ms_only(self) -> None:
        bench = vw142.run_benchmark(self.city_data, samples=30)
        self.assertEqual(bench["unit"], "ms")
        self.assertEqual(bench["samples_per_phase"], 30)
        for phase_name in ("cold_build", "warm_revisit", "clone_instance", "ledger_restore"):
            self.assertIn(phase_name, bench["phases"])
        # VW-142 warm revisit MUST hit 100% of templates
        self.assertEqual(bench["phases"]["warm_revisit"]["vw142_cache_stats"]["misses"], 0)
        self.assertEqual(bench["phases"]["warm_revisit"]["vw142_cache_stats"]["hits"], 30)
        # Ward maxsize=4 cannot keep 30 shifted buildings hot
        self.assertEqual(bench["phases"]["warm_revisit"]["ward_cache_info"]["maxsize"], 4)
        self.assertEqual(bench["phases"]["warm_revisit"]["ward_cache_info"]["hits"], 0)


if __name__ == "__main__":
    unittest.main()
