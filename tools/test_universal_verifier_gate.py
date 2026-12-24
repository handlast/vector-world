"""Adversarial contract checks independent of all engine assets."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import universal_verifier as uv

TOOLS = Path(__file__).resolve().parent
FIXTURE = dict(case_id="holdout-packing", initial_state={"sizes": [3, 5, 4, 4], "capacity": 8},
               operations=[{"op_id": "repack"}], evidence_keys=["bin_count"],
               assertions=[dict(op_id="repack", evidence_key="bin_count", operator="exact_eq", expected=2)])

def run(spec=FIXTURE, fn=None, target="release"):
    return uv.verify("ref", target, [spec], adapter=fn or adapter)

def adapter(ref, spec):
    # Previously unseen first-fit bin packing, decoupled from the verifier.
    free = []
    for item in spec["initial_state"]["sizes"]:
        for i, capacity in enumerate(free):
            if item <= capacity:
                free[i] -= item
                break
        else:
            free.append(spec["initial_state"]["capacity"] - item)
    return {"case_id": spec["case_id"], "target_ref": ref,
            "ops": {"repack": {"bin_count": len(free) + (ref == "mutant")}}}

class EvidenceGateTests(unittest.TestCase):
    def test_frozen_core_novel_adapter_good_mutant_and_wrong_target(self):
        digest = uv.file_sha256(TOOLS / "universal_verifier.py")
        self.assertEqual(run().exit_code, 0)
        self.assertEqual(run(target="mutant").exit_code, 1)
        for field, value in (("target_ref", "stale"), ("case_id", "unrelated"), ("case_id", None)):
            for broken in ("release", "ref"):
                with self.subTest(field=field, broken=broken):
                    def stale(ref, spec):
                        p = adapter(ref, spec)
                        if ref == broken:
                            p[field] = value
                        return p
                    result = run(fn=stale)
                    self.assertEqual((result.exit_code, result.assertions_passed), (2, 0))
                    self.assertIn("does not match", result.missing_evidence[0]["reason"])
        self.assertEqual(uv.file_sha256(TOOLS / "universal_verifier.py"), digest)

    def test_bad_suites_and_assertions_never_execute(self):
        for change in (None, {"expectd": 3}, {"op_id": "absent"}, {"evidence_key": "absent"},
                       {"required": "false"}, {"operator": "bool_eq", "expected": "false"},
                       {"operator": "gt", "expected": None}, {"operator": "lt", "expected": float("nan")},
                       {"operator": "no_new_regression", "direction": "invalid"}, {"compare_to": "ignored"}):
            spec = copy.deepcopy(FIXTURE)
            if change is None:
                spec["assertions"] = []
            else:
                spec["assertions"][0].update(change)
            with self.subTest(change=change):
                calls = []
                result = run(spec, fn=lambda *args: calls.append(args))
                self.assertEqual((result.exit_code, calls), (2, []))
                self.assertIn("invalid case suite", result.missing_evidence[0]["reason"])

    def test_subprocess_timeout_missing_and_non_json(self):
        for command in ([sys.executable, "-c", "import time;time.sleep(3)"], ["vworld-no-such-executable-012"],
                        [sys.executable, "-c", "print('not-json')"]):
            with self.subTest(command=command):
                res = run(fn=uv.SubprocessAdapter(command, timeout_s=0.10))
                self.assertEqual((res.exit_code, res.assertions_passed), (2, 0))
                self.assertTrue(res.missing_evidence[0]["reason"])

    def test_summary_cannot_prove_alternation_or_inject_nan(self):
        spec = copy.deepcopy(FIXTURE)
        rule = spec["assertions"][0]
        del rule["expected"]
        rule.update(operator="perf_interleaved", pairs=2)
        def make(mode):
            def capture(ref, case):
                p = adapter(ref, case)
                metrics = {"p95_ms": 1, "p99_ms": 1, "max_ms": 1}
                if req := case.get("measurement"):
                    self.observed.append(ref)
                    if mode != "summary":
                        metrics.update(sample_id=req["sample_id"] if mode!="stale" else "last",
                                       sample_ms=(9 if mode=="slow" and ref=="release" else 1))
                    if mode == "nan":
                        metrics["sample_ms"] = float("nan")
                p["ops"]["repack"]["bin_count"] = metrics
                return p
            return capture
        for mode, code in (("ok", 0), ("slow", 1), ("stale", 2), ("summary", 2), ("nan", 2)):
            with self.subTest(mode=mode):
                self.observed = []
                result = run(spec, fn=make(mode))
                self.assertEqual(result.exit_code, code)
                if code in (0, 1):
                    self.assertEqual(self.observed, ["ref","release","release","ref"])
                    schedule = result.case_results[0]["assertions"][0]["sample_schedule"]
                    self.assertEqual(len({row["sample_id"] for row in schedule}), 4)

    def test_without_resource_and_utf8_cli(self):
        # Simulated missing optional module, not a native Windows performance test.
        code = """import sys;sys.modules['resource']=None;sys.path.insert(0,sys.argv[1]);import universal_verifier as u;sys.path.insert(0,sys.argv[2]);import perf_demo_adapter as a;assert a._run_kernel('demo:fast',100,2)[1]['memory_mb'] is None;assert u.measure_interleaved(lambda:0,lambda:0)[0]['memory_mb'] is None"""
        subprocess.run([sys.executable,"-B","-c",code,str(TOOLS),str(TOOLS/"verifier_adapters")],check=True)
        with tempfile.TemporaryDirectory(prefix="验收 ") as tmp:
            root=Path(tmp)
            spec=root/"输入.json"
            spec.write_text(json.dumps([FIXTURE],ensure_ascii=False),encoding="utf-8")
            script=root/"未知 样例.py"
            script.write_text("import json,sys\nr=json.load(sys.stdin);print(json.dumps({'case_id':r['case_spec']['case_id'],'target_ref':r['target_ref'],'ops':{'repack':{'bin_count':2}}}))\n",encoding="utf-8")
            argv=[sys.executable,str(TOOLS/"universal_verifier.py"),"--cases",str(spec),"--baseline","初始","--candidate","修复","--output-dir",tmp,
                  "--adapter-argv-json",json.dumps([sys.executable,str(script)],ensure_ascii=False)]
            proc=subprocess.run(argv,capture_output=True,env={**os.environ,"PYTHONIOENCODING":"utf-8"})
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(json.loads((root/"verifier_report.json").read_text("utf-8"))["status"],"PASS")
