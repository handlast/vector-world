# Universal Verifier v1 — Adapter Contract & Protocol

Core module: `tools/universal_verifier.py` (frozen, domain-agnostic, zero LLM calls).

## Case Schema (4 Core Sections)

```json
{
  "case_id": "example_case",
  "description": "...",
  "required": true,
  "initial_state": { "...": "..." },
  "operations": [{ "op_id": "op_1", "...": "..." }],
  "evidence_keys": [{ "key": "metric_a", "required": true }],
  "assertions": [
    {
      "op_id": "op_1",
      "evidence_key": "metric_a",
      "operator": "exact_eq",
      "expected": 0
    }
  ]
}
```

## Subprocess Adapter Contract

- **stdin**: `{"target_ref": "<ref>", "case_spec": {...}}`
- **stdout**:
  ```json
  {
    "target_ref": "<ref>",
    "case_id": "<case_id>",
    "ops": {
      "<op_id>": {
        "<evidence_key>": "<value or null>"
      }
    },
    "meta": {}
  }
  ```
- Missing evidence must be omitted or explicitly `null`; never fabricate defaults.

## Three-State Exit Codes

| Verdict | Exit Code | Meaning |
| --- | --- | --- |
| `PASS` | `0` | All required cases and required evidence are present and every assertion passed. |
| `FAIL` | `1` | At least one assertion failed (cannot be offset by counts or speedups). First diff is saved to `first_failure.json`. |
| `UNTESTED` | `2` | No assertion failed, but required evidence is missing or `null` (`unknown`). |

## CLI Invocation (standalone demo only)

```bash
python3 tools/universal_verifier.py \
  --baseline demo:slow \
  --candidate demo:fast \
  --cases tools/verifier_cases/perf_demo_cases.json \
  --adapter-cmd "python3 tools/verifier_adapters/perf_demo_adapter.py" \
  --output-dir artifacts/verifier_runs/demo
```

### Trust boundary (local revision)

Responses must match both case_id and target_ref exactly. These fields bind records; they do **not** attest a Git SHA or prove that an adapter used the intended checkout. Pin and verify the worktree separately. Invalid cases, empty assertions, adapter errors, missing dependencies and timeouts produce UNTESTED (2).

perf_reported checks adapter-provided summaries only. perf_interleaved makes additional fresh requests in baseline/candidate, candidate/baseline order. The case_spec.measurement object carries a fresh sample_id, pair index, op_id and key. Return that ID and one measured sample_ms inside the specified metric object. The core aggregates these raw samples; unpaired summaries cannot substitute. Timings describe adapter-defined work units, **not** runtime of the whole application; pair counts should reflect the precision required. The default four pairs are a protocol smoke test, not a meaningful p99 benchmark. Each bound on memory or overhead requires actual evidence or the verdict is unknown. Peak RSS is unavailable in the stdlib demo on Windows; do not use zero to mean unknown. For Windows paths pass --adapter-argv-json with a JSON string array instead of shell-quoting one command line. Native Windows execution requires independent verification.

Reproduce all standalone tests: python -B -m unittest discover -s tools -p 'test_universal_verifier*.py' -v

This is a standalone report/checking tool, not an integrated game release gate. The demo kernel is synthetic. No structural, render, collision, or live-browser assertion is implemented by this adapter. Game adapters require separate evidence and compatibility acceptance. The standalone Windows memory metric is unknown, so its performance demo returns UNTESTED rather than a false pass.
