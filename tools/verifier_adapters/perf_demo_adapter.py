"""Pure optimization demo adapter (exact_eq + interleaved latency/memory)."""

from __future__ import annotations

import json
try:
    import resource
except ImportError:
    resource = None
import sys
import time
from typing import Any


def _sum_of_squares_slow(n: int) -> int:
    total = 0
    for i in range(n):
        total += i * i
    return total


def _sum_of_squares_fast(n: int) -> int:
    # Closed-form identity with identical integer output.
    return (n - 1) * n * (2 * n - 1) // 6


def _percentile(ordered: list[float], pct: float) -> float:
    if len(ordered) == 1:
        return ordered[0]
    pos = (pct / 100.0) * (len(ordered) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    frac = pos - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def _run_kernel(target_ref: str, n: int, iterations: int) -> tuple[int, dict[str, Any]]:
    fn = _sum_of_squares_fast if target_ref.endswith(":fast") else _sum_of_squares_slow
    if target_ref.endswith(":wrong"):
        fn = lambda x: _sum_of_squares_fast(x) + 1
    samples_ms: list[float] = []
    result = 0
    for _ in range(iterations):
        t0 = time.perf_counter()
        result = fn(n)
        samples_ms.append((time.perf_counter() - t0) * 1000.0)
    ordered = sorted(samples_ms)
    rss_mb = None if resource is None else resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024.0 ** 2 if sys.platform == "darwin" else 1024.0)
    perf = {
        "p50_ms": round(_percentile(ordered, 50.0), 6),
        "p95_ms": round(_percentile(ordered, 95.0), 6),
        "p99_ms": round(_percentile(ordered, 99.0), 6),
        "max_ms": round(ordered[-1], 6),
        "memory_mb": None if rss_mb is None else round(rss_mb, 3),
        "ffi_overhead_ms": 0.0,
        "copy_overhead_ms": 0.0,
    }
    perf["samples_ms"] = samples_ms
    return result, perf


def main() -> int:
    req = json.loads(sys.stdin.read())
    target_ref = str(req["target_ref"])
    case_spec = dict(req["case_spec"])
    n = int(case_spec["initial_state"]["n"])
    iterations = int(case_spec["initial_state"].get("iterations", 40))

    ops_out: dict[str, dict[str, Any]] = {}
    for op in case_spec["operations"]:
        op_id = str(op["op_id"])
        request = case_spec.get("measurement")
        val, perf = _run_kernel(target_ref, n, 1 if request else iterations)
        if request and request["op_id"] == op_id:
            perf.update(sample_id=request["sample_id"], sample_ms=perf["samples_ms"][0])
        ops_out[op_id] = {
            "checksum": val,
            "perf": perf,
        }
    print(
        json.dumps(
            {
                "target_ref": target_ref,
                "case_id": case_spec.get("case_id", ""),
                "ops": ops_out,
                "meta": {"kernel": target_ref},
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
