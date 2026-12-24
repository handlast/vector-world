import copy
import hashlib
import json
import unittest

from tools.extract_tw_form import extract


class TWFormSourceIntegrity(unittest.TestCase):
    def test_tg12_input_hash_checks_content_not_just_claim(self):
        source = {
            "sample_id": "source-fixture",
            "bounds": [0, 0, 0, 4, 4, 4],
            "voxels": [
                {"role": "wall_plaster", "x": 0, "y": 1, "z": 0},
                {"role": "wall_plaster", "x": 4, "y": 1, "z": 4},
            ],
            "openings": [
                {"kind": "door", "min": [2, 1, 0], "max": [2, 2, 0], "opening_id": "门"},
            ],
        }
        canonical = json.dumps(source, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        expected = {"source": hashlib.sha256(canonical.encode("utf-8")).hexdigest(), "sha256": "packet-hash"}
        source["canonical_sha256"] = expected["source"]
        self.assertEqual(extract(source, expected)["openings"], source["openings"])
        self.assertEqual(extract({**source, "generation_ms": 123}, expected), extract(source, expected))

        tampered = copy.deepcopy(source)
        tampered["openings"][0]["min"][0] += 1
        self.assertEqual(tampered["canonical_sha256"], expected["source"])
        with self.assertRaisesRegex(ValueError, "source mismatch"):
            extract(tampered, expected)

        with self.assertRaisesRegex(ValueError, "source mismatch"):
            extract({**source, "canonical_sha256": "forged"}, expected)


if __name__ == "__main__":
    unittest.main()
