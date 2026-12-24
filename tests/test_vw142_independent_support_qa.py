"""Tests for independent VW-142 evidence, not production release."""
import importlib.util
from pathlib import Path
import unittest
P = Path(__file__).resolve().parents[1] / 'tools/vw142_independent_support_qa.py'
spec = importlib.util.spec_from_file_location('vw142_independent', P)
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)


class VW142Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.source_sha = R.source()
        cls.cases = R.inspect_geometry(cls.data)

    def test_source_anchored_geometry(self):
        self.assertEqual(len(self.cases),30)
        self.assertEqual(sum(row['nodes'] for row in self.cases),12641)
        self.assertTrue(all(row['edges']>0 for row in self.cases))
        self.assertEqual(self.source_sha,'7eaf1a601c6ee78cfa27e54dbc873273335c64e6883ff6388e579f7a7d6985da')

    def test_ground_is_world_authored_and_default_spawn_is_wrong(self):
        self.assertEqual(sum(row['expected_grounded'] for row in self.cases),771)
        self.assertEqual(sum(row['raw_grounded'] for row in self.cases),0)
        self.assertEqual(sum(row['expected_supported'] for row in self.cases),9135)
        self.assertEqual(sum(row['dirty_supported'] for row in self.cases),8975)
        self.assertTrue(all(abs(row['original_world_y_error_m']-.16)<1e-11 for row in self.cases))

    def test_world_box_mismatch_is_not_runtime_parity(self):
        self.assertEqual(sum(bool(row['ward_correct_delta']) for row in self.cases),20)
        self.assertEqual(sum(bool(row['ward_orig_input_delta']) for row in self.cases),24)
        self.assertTrue(all(row['yaw45_world_aabb_delta']>0 for row in self.cases))

    def test_clean_clone_but_unsafe_artifact_and_ledger_reuse(self):
        for name,value in R.adversarial(self.data).items():
            with self.subTest(name):
                self.assertTrue(value, 'Original flaw no longer reproduced; reassess this result')


if __name__=='__main__':
    unittest.main()
