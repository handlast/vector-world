"""Public contract regressions using real R3 records and seven binary channels."""
import copy
import hashlib
import json
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.vw_toolchain import acceptance as gate


class StaticReference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.live = cls.root / "live"
        cls.result = gate.run_acceptance(cls.live, with_c=True)
        cls.plan = [("A1", 11, 1), ("B", 17, 2), ("C", 23, 3), ("A2", 11, 4)]
        cls.lots = ["nw_01", "ne_01"]
        cls.node = gate.detect_node_binary()[0]

    def test_real_seed_and_omitted_seed(self):
        js = """
import {planDistrict} from './web/tw-buildings/city/district.mjs';
import {generateBuilding} from './web/tw-buildings/city/grammar.mjs';
console.log(JSON.stringify(planDistrict(11,10).lots.slice(0,2).map(lot =>
    [generateBuilding(lot,11).parts.length,generateBuilding(lot).parts.length])));
"""
        pairs = json.loads(subprocess.check_output(
            [self.node, "--input-type=module", "-e", js], cwd=gate.ROOT, timeout=30))
        self.assertEqual(pairs, [[387, 490], [1081, 801]])
        rows = self.result["stages"]
        self.assertEqual([[b["members"] for b in r["buildings"]] for r in rows],
                         [[387, 1081], [578, 923], [795, 598], [387, 1081]])
        for stage, (name, seed, revision) in zip(rows, self.plan, strict=True):
            self.assertEqual(stage["stage"], name)
            for lot, entry in zip(self.lots, stage["buildings"], strict=True):
                cmd = entry["command"]
                self.assertEqual(cmd[cmd.index("--seed") + 1], str(seed))
                self.assertEqual(cmd[cmd.index("--count") + 1], "10")
                rec = json.loads((self.live / name / lot / "record.json").read_bytes())
                self.assertEqual((rec["seed"], rec["scene_revision"]), (seed, revision))
                self.assertEqual(len(rec["buffers"]), 7)
                self.assertEqual(len({m["member_id"] for m in rec["members"]}), entry["members"])
                self.assertEqual(sum(entry["roles"].values()), entry["members"])
                self.assertEqual(sum(entry["lod"][k]["triangle_count"] for k in ("macro", "detail")),
                                 entry["triangles"])
                for meta in rec["buffers"].values():
                    data = (self.live / name / lot / meta["path"]).read_bytes()
                    self.assertEqual(meta["sha256"], hashlib.sha256(data).hexdigest())
                    if name == "A2":
                        self.assertEqual(data, (self.live / "A1" / lot / meta["path"]).read_bytes())
        self.assertEqual(self.result["observer"], "WAIT_INPUT")

    def test_coverage_and_order(self):
        a, b, c, end = self.result["stages"]
        empty = dict(c, buildings=[])
        zero = copy.deepcopy(b)
        zero["buildings"][0]["members"] = 0
        for rows in ([], [a], [a, b, end], [a, b, b, end], [a, c, b, end],
                     [a, b, end, empty], [a, b, empty, end], [a, zero, c, end],
                     [a, b, dict(c, revision=2), end], [a, b, c, end, end]):
            with self.subTest(order=[s["stage"] for s in rows]), self.assertRaises(ValueError):
                gate._check(self.live, self.plan, self.lots, rows)

    def test_relabelled_directory_never_proves_capture(self):
        forged = self.root / "replay"
        shutil.copytree(self.live / "A1", forged / "A2")
        (forged / "report.json").write_text(json.dumps({
            "capture_id": "fresh", "pid": 123456, "nonce": "new", "status": "STATIC_REFERENCE_PASS",
        }))
        with self.assertRaises(FileExistsError):
            gate.run_acceptance(forged)
        with self.assertRaises(FileExistsError):
            gate.run_acceptance(self.live)
        self.assertEqual(len(list((forged / "A2").glob("*/record.json"))), 2)

    def test_sealed_file_set(self):
        directory = self.root / "modified"
        shutil.copytree(self.live, directory)
        target = directory / "A2/nw_01/buffers/aSem.f32"
        target.write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError, "changed after capture"):
            gate._check(directory, self.plan, self.lots, self.result["stages"])

    def test_resigned_and_cross_stage_inputs(self):
        # Manufacture an entirely matching outer summary for each modified
        # record. The trusted oracle still has to reject the underlying lie.
        for issue in ("fake_sha", "wrong_seed", "missing_seed", "fake_b", "a1_as_a2",
                      "wrong_count", "lot", "role", "lod", "version", "source",
                      "missing_triangle", "index", "ghost", "empty", "extra"):
            with self.subTest(issue=issue):
                d = self.root / issue
                shutil.copytree(self.live / "A1/nw_01", d)
                path = d / "record.json"
                r = json.loads(path.read_bytes())
                m = r["members"][0]
                if issue == "wrong_seed":
                    r["seed"] = 17
                elif issue == "missing_seed":
                    del r["seed"]
                elif issue == "wrong_count":
                    r["district_count"] = 30
                elif issue == "lot":
                    r["lot"]["cx"] += 1
                elif issue == "role":
                    m["role"] = "sign" if m["role"] != "sign" else "metal"
                elif issue == "lod":
                    m["global_index_range"][0] += 3
                elif issue == "version":
                    m["scene_revision"] += 1
                elif issue == "source":
                    r["source_files"][0]["git_blob_sha1"] = "f" * 40
                elif issue == "ghost":
                    m["member_id"] += "_ghost"
                elif issue == "empty":
                    r["members"] = []
                elif issue == "extra":
                    (d / "unlisted").touch()
                elif issue in ("index", "missing_triangle"):
                    meta = r["buffers"]["index"]
                    f = d / meta["path"]
                    data = f.read_bytes()
                    data = data[:-12] if issue == "missing_triangle" else struct.pack("<I", 999999) + data[4:]
                    f.write_bytes(data)
                    meta.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                                count=len(data) // 4, element_count=len(data) // 4)
                path.write_bytes(json.dumps(r).encode())
                summary = dict(
                    ok=True, out_dir=str(d), record_path=str(path), building_id="nw_01",
                    seed=r.get("seed"), scene_revision=1, record_bytes=path.stat().st_size,
                    record_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                    source_bundle_sha256=r["source_bundle_sha256"], cpu_ms=1,
                    buffers={k: {key: v[key] for key in ("bytes", "sha256")} for k, v in r["buffers"].items()},
                    **{k: r["geometry_summary"][k] for k in ("member_count", "vertex_count", "triangle_count")},
                )
                if issue == "fake_sha":
                    summary["record_sha256"] = "0" * 64
                seed = 17 if issue in ("wrong_seed", "fake_b") else 11
                revision = {"fake_b": 2, "a1_as_a2": 4}.get(issue, 1)
                with self.assertRaises(ValueError):
                    gate._verify(d, self.node, seed, 10, "nw_01", revision, summary)


if __name__ == "__main__":
    unittest.main()
