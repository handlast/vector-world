"""Domain-agnostic universal verifier (Verifier v1).

Public semantics:
    result = verify(baseline, candidate, cases, adapter=..., output_dir=...)

Each declarative case specification contains four core sections:
    1. initial_state: mapping describing the starting condition.
    2. operations: list of mappings, each carrying a unique ``op_id``.
    3. evidence_keys: list of ``{"key": str, "required": bool}`` declarations.
    4. assertions: list of assertion rules evaluated after aligning baseline and
       candidate outputs on ``op_id``.

Supported assertion operators:
    - exact_eq
    - in_set / not_in_set
    - gt / gte / lt / lte
    - bool_eq
    - no_new_regression
    - perf_interleaved

Strict three-state verdict & exit codes:
    - PASS     (0): all required cases and required evidence are present and pass.
    - FAIL     (1): at least one assertion failed (cannot be offset by counts or speedups).
    - UNTESTED (2): no assertion failed, but required evidence is missing or unknown.

Adapter contract:
    A callable ``adapter(target_ref, case_spec) -> dict`` or a subprocess command
    accepting JSON on stdin (``{"target_ref": ..., "case_spec": ...}``) and
    emitting JSON on stdout:
        {
            "target_ref": "<ref>",
            "case_id": "<case_id>",
            "ops": {
                "<op_id>": {
                    "<evidence_key>": <value or null>
                }
            },
            "meta": {}
        }
    Missing evidence must be omitted or explicitly set to ``null``. This module
    never fabricates missing evidence and never invokes external language models.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import copy
import sys
import uuid
import subprocess
import time
from typing import Any, Callable, Mapping, Sequence

STATUS_PASS = "PASS"
STATUS_FAIL = "FAIL"
STATUS_UNTESTED = "UNTESTED"

EXIT_CODES = {
    STATUS_PASS: 0,
    STATUS_FAIL: 1,
    STATUS_UNTESTED: 2,
}

SUPPORTED_OPERATORS = frozenset(
    {
        "exact_eq",
        "in_set",
        "not_in_set",
        "gt",
        "gte",
        "lt",
        "lte",
        "bool_eq",
        "no_new_regression",
        "perf_interleaved",
        "perf_reported",
    }
)


AdapterCallable = Callable[[Any, dict[str, Any]], Mapping[str, Any]]


@dataclass
class FirstDiff:
    case_id: str
    op_id: str
    evidence_key: str
    operator: str
    expected: Any
    actual: Any
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "op_id": self.op_id,
            "evidence_key": self.evidence_key,
            "operator": self.operator,
            "expected": self.expected,
            "actual": self.actual,
            "reason": self.reason,
        }


@dataclass
class VerifierResult:
    status: str
    exit_code: int
    baseline: Any
    candidate: Any
    cases_total: int
    cases_evaluated: int
    assertions_total: int
    assertions_passed: int
    assertions_failed: int
    assertions_untested: int
    first_diff: dict[str, Any] | None = None
    missing_evidence: list[dict[str, Any]] = field(default_factory=list)
    case_results: list[dict[str, Any]] = field(default_factory=list)
    failure_artifact_path: str | None = None
    report_path: str | None = None
    generated_at: str = ""
    verifier_sha256: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "universal-verifier-v1",
            "status": self.status,
            "exit_code": self.exit_code,
            "baseline": str(self.baseline),
            "candidate": str(self.candidate),
            "cases_total": self.cases_total,
            "cases_evaluated": self.cases_evaluated,
            "assertions_total": self.assertions_total,
            "assertions_passed": self.assertions_passed,
            "assertions_failed": self.assertions_failed,
            "assertions_untested": self.assertions_untested,
            "first_diff": self.first_diff,
            "missing_evidence": self.missing_evidence,
            "case_results": self.case_results,
            "failure_artifact_path": self.failure_artifact_path,
            "report_path": self.report_path,
            "generated_at": self.generated_at,
            "verifier_sha256": self.verifier_sha256,
        }


class SubprocessAdapter:
    """Adapter wrapper executing an external command per ``(target_ref, case_spec)``."""

    def __init__(
        self,
        command: Sequence[str],
        *,
        timeout_s: float = 120.0,
        cwd: str | Path | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        if not command:
            raise ValueError("SubprocessAdapter requires a non-empty command sequence")
        self.command = list(command)
        self.timeout_s = float(timeout_s)
        self.cwd = str(cwd) if cwd is not None else None
        self.env = dict(env) if env is not None else None

    def __call__(self, target_ref: Any, case_spec: dict[str, Any]) -> dict[str, Any]:
        payload = json.dumps(
            {"target_ref": str(target_ref), "case_spec": case_spec},
            ensure_ascii=False,
        )
        proc = subprocess.run(
            self.command,
            input=payload,
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=self.timeout_s,
            cwd=self.cwd,
            env={**(os.environ if self.env is None else self.env), "PYTHONIOENCODING": "utf-8"},
            check=False,
        )
        if proc.returncode != 0:
            return {
                "target_ref": str(target_ref),
                "case_id": case_spec.get("case_id", ""),
                "ops": {},
                "error": (
                    f"adapter exited with code {proc.returncode}: "
                    f"{proc.stderr.strip() or proc.stdout.strip()}"
                ),
            }
        raw = proc.stdout.strip()
        if not raw:
            return {
                "target_ref": str(target_ref),
                "case_id": case_spec.get("case_id", ""),
                "ops": {},
                "error": "adapter produced empty stdout",
            }
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            return {
                "target_ref": str(target_ref),
                "case_id": case_spec.get("case_id", ""),
                "ops": {},
                "error": f"adapter stdout is not valid JSON: {exc}",
            }
        if not isinstance(data, dict):
            return {
                "target_ref": str(target_ref),
                "case_id": case_spec.get("case_id", ""),
                "ops": {},
                "error": "adapter JSON root must be an object",
            }
        return data


def file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _finite(x: Any) -> bool:
    return _is_number(x) and math.isfinite(x)


def _nonnegative(x: Any) -> bool:
    return _finite(x) and x >= 0


def _deep_equal(a: Any, b: Any, *, tolerance: float | None = None) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and (a is b)
    if _is_number(a) and _is_number(b):
        if tolerance is not None:
            return abs(float(a) - float(b)) <= float(tolerance)
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, Mapping):
        if set(a.keys()) != set(b.keys()):
            return False
        return all(_deep_equal(a[k], b[k], tolerance=tolerance) for k in a.keys())
    if isinstance(a, list):
        if len(a) != len(b):
            return False
        return all(_deep_equal(x, y, tolerance=tolerance) for x, y in zip(a, b))
    return a == b


def _contains_value(container: Sequence[Any], target: Any, *, tolerance: float | None = None) -> bool:
    return any(_deep_equal(item, target, tolerance=tolerance) for item in container)


def _percentile(sorted_vals: Sequence[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    pos = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(sorted_vals[lo])
    frac = pos - lo
    return float(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac)


def summarize_samples(samples_ms: Sequence[float]) -> dict[str, float]:
    ordered = sorted(float(x) for x in samples_ms)
    if not ordered or any(not math.isfinite(v) or v < 0 for v in ordered):
        raise ValueError("timings require nonnegative finite samples")
    return {
        "p50_ms": round(_percentile(ordered, 50.0), 6),
        "p95_ms": round(_percentile(ordered, 95.0), 6),
        "p99_ms": round(_percentile(ordered, 99.0), 6),
        "max_ms": round(float(ordered[-1]), 6),
        "mean_ms": round(sum(ordered) / len(ordered), 6),
    }


def measure_interleaved(
    baseline_fn: Callable[[], Any],
    candidate_fn: Callable[[], Any],
    *,
    iterations: int = 30,
    warmup: int = 5,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run alternating A/B/B/A interleaved timings and return metric dicts."""
    for _ in range(max(0, warmup)):
        baseline_fn()
        candidate_fn()

    base_samples: list[float] = []
    cand_samples: list[float] = []
    for idx in range(max(1, iterations)):
        order = ("a", "b") if (idx % 2 == 0) else ("b", "a")
        for tag in order:
            t0 = time.perf_counter()
            if tag == "a":
                baseline_fn()
                base_samples.append((time.perf_counter() - t0) * 1000.0)
            else:
                candidate_fn()
                cand_samples.append((time.perf_counter() - t0) * 1000.0)

    base_metrics = summarize_samples(base_samples)
    cand_metrics = summarize_samples(cand_samples)
    base_metrics["memory_mb"] = None  # Shared-process peak cannot be attributed to either side.
    cand_metrics["memory_mb"] = None
    base_metrics["samples_count"] = len(base_samples)
    cand_metrics["samples_count"] = len(cand_samples)
    return base_metrics, cand_metrics


def _normalize_evidence_keys(raw_keys: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if isinstance(raw_keys, Mapping):
        for key, meta in raw_keys.items():
            if isinstance(meta, bool):
                out.append({"key": str(key), "required": meta})
            elif isinstance(meta, Mapping):
                out.append(
                    {
                        "key": str(key),
                        "required": bool(meta.get("required", True)),
                        "description": str(meta.get("description", "")),
                    }
                )
            else:
                out.append({"key": str(key), "required": True})
        return out
    if not isinstance(raw_keys, Sequence) or isinstance(raw_keys, (str, bytes)):
        raise ValueError("evidence_keys must be a list or mapping")
    for item in raw_keys:
        if isinstance(item, str):
            out.append({"key": item, "required": True})
        elif isinstance(item, Mapping) and "key" in item:
            out.append(
                {
                    "key": str(item["key"]),
                    "required": bool(item.get("required", True)),
                    "description": str(item.get("description", "")),
                }
            )
        else:
            raise ValueError(f"invalid evidence_key entry: {item!r}")
    return out


def normalize_case(raw_case: Mapping[str, Any], index: int = 0) -> dict[str, Any]:
    """Validate and normalize a declarative case spec."""
    if not isinstance(raw_case, Mapping):
        raise ValueError(f"case[{index}] must be a mapping")
    for section in ("initial_state", "operations", "evidence_keys", "assertions"):
        if section not in raw_case:
            raise ValueError(f"case[{index}] missing required section: {section}")

    case_id = str(raw_case.get("case_id") or f"case_{index:03d}")
    initial_state = (
        dict(raw_case["initial_state"])
        if isinstance(raw_case["initial_state"], Mapping)
        else raw_case["initial_state"]
    )
    if not isinstance(raw_case["operations"], Sequence) or isinstance(raw_case["operations"], (str, bytes)):
        raise ValueError(f"case[{case_id}].operations must be a list")

    operations: list[dict[str, Any]] = []
    seen_ops: set[str] = set()
    for op_idx, op in enumerate(raw_case["operations"]):
        if not isinstance(op, Mapping) or not op.get("op_id"):
            raise ValueError(f"case[{case_id}].operations[{op_idx}] requires non-empty op_id")
        op_id = str(op["op_id"])
        if op_id in seen_ops:
            raise ValueError(f"case[{case_id}] duplicate op_id: {op_id}")
        seen_ops.add(op_id)
        operations.append(dict(op))

    evidence_keys = _normalize_evidence_keys(raw_case["evidence_keys"])
    names = [entry["key"] for entry in evidence_keys]
    if len(names) != len(set(names)) or any(not name.strip() for name in names):
        raise ValueError(f"case[{case_id}] invalid or duplicate evidence key")

    if not isinstance(raw_case["assertions"], Sequence) or isinstance(raw_case["assertions"], (str, bytes)):
        raise ValueError(f"case[{case_id}].assertions must be a list")
    assertions: list[dict[str, Any]] = []
    for a_idx, rule in enumerate(raw_case["assertions"]):
        if not isinstance(rule, Mapping):
            raise ValueError(f"case[{case_id}].assertions[{a_idx}] must be a mapping")
        op_id = str(rule.get("op_id", ""))
        evidence_key = str(rule.get("evidence_key", ""))
        operator = str(rule.get("operator", ""))
        if not op_id or not evidence_key or not operator:
            raise ValueError(
                f"case[{case_id}].assertions[{a_idx}] requires op_id, evidence_key, and operator"
            )
        if operator not in SUPPORTED_OPERATORS:
            raise ValueError(
                f"case[{case_id}].assertions[{a_idx}] unsupported operator: {operator!r}"
            )
        fields = {"op_id", "operator", "evidence_key", "required"}
        if operator in ("exact_eq", "bool_eq", "gt", "gte", "lt", "lte"):
            fields.update(("compare_to", "expected"))
        if operator in ("in_set", "not_in_set"):
            fields.add("expected")
        if operator in ("exact_eq", "in_set", "not_in_set", "no_new_regression"):
            fields.add("tolerance")
        if operator == "no_new_regression":
            fields.add("direction")
        if operator in ("perf_reported", "perf_interleaved"):
            fields.update(("metrics", "max_ratio", "max_delta_ms", "metric_ratios",
                           "max_memory_ratio", "max_ffi_overhead_ms", "max_copy_overhead_ms"))
        if operator == "perf_interleaved":
            fields.add("pairs")
        extras = set(rule) - fields
        if extras:
            raise ValueError(f"unsupported assertion fields for {operator}: {sorted(extras)}")
        if op_id not in seen_ops or evidence_key not in {k["key"] for k in evidence_keys}:
            raise ValueError(f"undeclared assertion reference: {op_id}/{evidence_key}")
        if "required" in rule and not isinstance(rule["required"], bool):
            raise ValueError("assertion.required must be boolean")
        if rule.get("compare_to", "baseline") != "baseline" or ("expected" in rule and "compare_to" in rule):
            raise ValueError("ambiguous or invalid comparison target")
        if "expected" in rule:
            if rule["expected"] is None:
                raise ValueError("expected null is reserved for unknown evidence")
            if operator == "bool_eq" and not isinstance(rule["expected"], bool):
                raise ValueError("bool_eq requires boolean expected")
            if operator in ("gt", "gte", "lt", "lte") and not _finite(rule["expected"]):
                raise ValueError("numeric threshold must be finite")
        if operator in ("in_set", "not_in_set") and not isinstance(rule.get("expected"), list):
            raise ValueError("set comparison requires a list")
        if operator == "no_new_regression" and rule.get("direction", "lower_is_better") not in ("lower_is_better", "higher_is_better"):
            raise ValueError("invalid comparison direction")
        for field in ("tolerance", "max_ratio", "max_memory_ratio", "max_delta_ms", "max_copy_overhead_ms", "max_ffi_overhead_ms"):
            if field in rule and not _nonnegative(rule[field]):
                raise ValueError(f"invalid numeric limit: {field}")
        if "metrics" in rule and (not isinstance(rule["metrics"], list) or not rule["metrics"] or any(not isinstance(x, str) or not x for x in rule["metrics"])):
            raise ValueError("metrics must be a nonempty list of names")
        if "metric_ratios" in rule and (not isinstance(rule["metric_ratios"], Mapping) or any(not _nonnegative(x) for x in rule["metric_ratios"].values())):
            raise ValueError("invalid metric_ratios")
        if "pairs" in rule and (type(rule["pairs"]) is not int or not 2 <= rule["pairs"] <= 128):
            raise ValueError("pairs must be an integer from 2 to 128")
        assertions.append(dict(rule))
    if not assertions:
        raise ValueError(f"case[{case_id}] has no assertions")

    return {
        "case_id": case_id,
        "description": str(raw_case.get("description", "")),
        "required": bool(raw_case.get("required", True)),
        "tags": list(raw_case.get("tags", ())),
        "initial_state": initial_state,
        "operations": operations,
        "evidence_keys": evidence_keys,
        "assertions": assertions,
    }


def load_cases(
    cases_input: str | Path | Sequence[Mapping[str, Any]] | Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Load declarative cases from a JSON/YAML file path, dict, or list of dicts."""
    raw: Any
    if isinstance(cases_input, (str, Path)):
        path = Path(cases_input)
        text = path.read_text(encoding="utf-8")
        if path.suffix.lower() in (".yaml", ".yml"):
            try:
                import yaml  # type: ignore
            except ImportError as exc:
                raise RuntimeError("PyYAML is required to load YAML case files") from exc
            raw = yaml.safe_load(text)
        else:
            raw = json.loads(text)
    else:
        raw = cases_input

    if isinstance(raw, Mapping) and "cases" in raw:
        items = raw["cases"]
    elif isinstance(raw, Mapping):
        items = [raw]
    elif isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
        items = raw
    else:
        raise ValueError("cases must be a list of case dicts or a mapping with a 'cases' key")

    normalized = [normalize_case(item, idx) for idx, item in enumerate(items)]
    ids = [spec["case_id"] for spec in normalized]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("suite has no cases or repeats a case_id")
    return normalized


def _extract_op_value(adapter_payload: Mapping[str, Any] | None, op_id: str, key: str) -> tuple[bool, Any]:
    if not isinstance(adapter_payload, Mapping):
        return False, None
    ops = adapter_payload.get("ops")
    if not isinstance(ops, Mapping):
        return False, None
    op_entry = ops.get(op_id)
    if not isinstance(op_entry, Mapping):
        return False, None
    if key not in op_entry:
        return False, None
    val = op_entry[key]
    if val is None:
        return False, None
    return True, val


def _normalize_perf_dict(val: Any) -> dict[str, Any] | None:
    if not isinstance(val, Mapping):
        return None
    out = dict(val)
    if "samples_ms" in out:
        samples = out["samples_ms"]
        if not isinstance(samples, list) or not samples or any(not _nonnegative(v) for v in samples):
            return None
        out.update(summarize_samples(samples))
    return out


def _evaluate_assertion(
    rule: Mapping[str, Any],
    *,
    base_present: bool,
    base_val: Any,
    cand_present: bool,
    cand_val: Any,
) -> tuple[str, Any, Any, str]:
    """Return ``(verdict, expected_repr, actual_repr, reason)`` for one assertion."""
    op = str(rule["operator"])
    tol = rule.get("tolerance")
    compare_to = rule.get("compare_to")
    has_explicit_expected = "expected" in rule

    if not cand_present:
        return (
            STATUS_UNTESTED,
            rule.get("expected", base_val if base_present else "present"),
            None,
            "candidate evidence missing or null (unknown)",
        )

    if op == "exact_eq":
        if has_explicit_expected and compare_to != "baseline":
            expected = rule["expected"]
        else:
            if not base_present:
                return (
                    STATUS_UNTESTED,
                    "baseline_value",
                    cand_val,
                    "baseline evidence missing or null for exact_eq comparison",
                )
            expected = base_val
        ok = _deep_equal(cand_val, expected, tolerance=tol)
        return (STATUS_PASS if ok else STATUS_FAIL), expected, cand_val, ("" if ok else "values are not deeply equal")

    if op == "bool_eq":
        expected = rule["expected"] if has_explicit_expected else base_val
        if not has_explicit_expected and not base_present:
            return STATUS_UNTESTED, "baseline_bool", cand_val, "baseline evidence missing or null for bool_eq"
        if not isinstance(cand_val, bool):
            return STATUS_FAIL, bool(expected), cand_val, f"expected bool, got {type(cand_val).__name__}"
        if not isinstance(expected, bool):
            return STATUS_UNTESTED, "boolean baseline", cand_val, "baseline type not boolean"
        exp_bool = expected
        ok = cand_val is exp_bool
        return (STATUS_PASS if ok else STATUS_FAIL), exp_bool, cand_val, ("" if ok else "boolean mismatch")

    if op == "in_set":
        allowed = rule.get("expected")
        if not isinstance(allowed, Sequence) or isinstance(allowed, (str, bytes)):
            return STATUS_FAIL, allowed, cand_val, "in_set requires a sequence in 'expected'"
        ok = _contains_value(allowed, cand_val, tolerance=tol)
        return (STATUS_PASS if ok else STATUS_FAIL), list(allowed), cand_val, ("" if ok else "value not in allowed set")

    if op == "not_in_set":
        forbidden = rule.get("expected")
        if not isinstance(forbidden, Sequence) or isinstance(forbidden, (str, bytes)):
            return STATUS_FAIL, forbidden, cand_val, "not_in_set requires a sequence in 'expected'"
        ok = not _contains_value(forbidden, cand_val, tolerance=tol)
        return (
            STATUS_PASS if ok else STATUS_FAIL,
            {"not_in": list(forbidden)},
            cand_val,
            "" if ok else "value is in forbidden set",
        )

    if op in ("gt", "gte", "lt", "lte"):
        if has_explicit_expected and compare_to != "baseline":
            threshold = rule["expected"]
        else:
            if not base_present:
                return STATUS_UNTESTED, f"baseline_for_{op}", cand_val, f"baseline evidence missing or null for {op}"
            threshold = base_val
        if not (_is_number(cand_val) and _is_number(threshold)):
            return STATUS_FAIL, {op: threshold}, cand_val, f"{op} requires numeric values"
        a, b = float(cand_val), float(threshold)
        ok = (
            (a > b)
            if op == "gt"
            else (a >= b)
            if op == "gte"
            else (a < b)
            if op == "lt"
            else (a <= b)
        )
        return (STATUS_PASS if ok else STATUS_FAIL), {op: threshold}, cand_val, ("" if ok else f"{a} failed {op} {b}")

    if op == "no_new_regression":
        if not base_present:
            return (
                STATUS_UNTESTED,
                "baseline_value",
                cand_val,
                "baseline evidence missing or null for no_new_regression",
            )
        if isinstance(base_val, bool) and isinstance(cand_val, bool):
            ok = not (base_val is True and cand_val is False)
            return (
                STATUS_PASS if ok else STATUS_FAIL,
                base_val,
                cand_val,
                "" if ok else "boolean regressed from True to False",
            )
        if _is_number(base_val) and _is_number(cand_val):
            direction = str(rule.get("direction", "lower_is_better"))
            delta_tol = float(tol) if tol is not None else 0.0
            if direction == "higher_is_better":
                ok = float(cand_val) + delta_tol >= float(base_val)
                reason = "" if ok else f"regressed below baseline ({cand_val} < {base_val} - {delta_tol})"
            else:
                ok = float(cand_val) <= float(base_val) + delta_tol
                reason = "" if ok else f"regressed above baseline ({cand_val} > {base_val} + {delta_tol})"
            return (
                STATUS_PASS if ok else STATUS_FAIL,
                {"baseline": base_val, "direction": direction},
                cand_val,
                reason,
            )
        ok = _deep_equal(cand_val, base_val, tolerance=tol)
        return (STATUS_PASS if ok else STATUS_FAIL), base_val, cand_val, ("" if ok else "value changed relative to baseline")

    if op in ("perf_interleaved", "perf_reported"):
        if not base_present:
            return STATUS_UNTESTED, "baseline_perf_metrics", cand_val, "baseline perf evidence missing or null"
        b_perf = _normalize_perf_dict(base_val)
        c_perf = _normalize_perf_dict(cand_val)
        if b_perf is None or c_perf is None:
            return STATUS_UNTESTED, "perf_metrics_object", cand_val, "perf_interleaved expects metric mappings"

        required_metrics = tuple(rule.get("metrics") or ("p95_ms", "p99_ms", "max_ms"))
        for m in required_metrics:
            if not _nonnegative(b_perf.get(m)) or not _nonnegative(c_perf.get(m)):
                return (
                    STATUS_UNTESTED,
                    {m: "present"},
                    {m: c_perf.get(m)},
                    f"missing required perf metric: {m} (unknown)",
                )

        max_ratio = float(rule.get("max_ratio", 1.05))
        metric_ratios = rule.get("metric_ratios") or {}
        max_delta_ms = rule.get("max_delta_ms")
        for m in required_metrics:
            bv = float(b_perf[m])
            cv = float(c_perf[m])
            allowed_ratio = float(metric_ratios.get(m, max_ratio))
            limit = bv * allowed_ratio + (float(max_delta_ms) if max_delta_ms is not None else 0.0)
            if cv > limit:
                return (
                    STATUS_FAIL,
                    {m: f"<= {limit:.6f} (baseline={bv:.6f}, max_ratio={allowed_ratio})"},
                    {m: cv},
                    f"interleaved perf metric '{m}' exceeded limit",
                )

        if "max_memory_ratio" in rule:
            bm = b_perf.get("memory_mb")
            cm = c_perf.get("memory_mb")
            if not _nonnegative(bm) or not _nonnegative(cm):
                return STATUS_UNTESTED, {"memory_mb": "present"}, {"memory_mb": cm}, "missing memory_mb metric (unknown)"
            limit_mem = float(bm) * float(rule["max_memory_ratio"])
            if float(cm) > limit_mem:
                return (
                    STATUS_FAIL,
                    {"memory_mb": f"<= {limit_mem:.3f}"},
                    {"memory_mb": float(cm)},
                    "memory_mb exceeded allowed ratio",
                )

        for overhead_key, limit_key in (
            ("ffi_overhead_ms", "max_ffi_overhead_ms"),
            ("copy_overhead_ms", "max_copy_overhead_ms"),
        ):
            if limit_key in rule:
                val = c_perf.get(overhead_key)
                if not _nonnegative(val):
                    return (
                        STATUS_UNTESTED,
                        {overhead_key: "present"},
                        {overhead_key: None},
                        f"missing {overhead_key} (unknown)",
                    )
                if float(val) > float(rule[limit_key]):
                    return (
                        STATUS_FAIL,
                        {overhead_key: f"<= {float(rule[limit_key]):.6f}"},
                        {overhead_key: float(val)},
                        f"{overhead_key} exceeded limit",
                    )

        return (
            STATUS_PASS,
            {m: b_perf[m] for m in required_metrics},
            {m: c_perf[m] for m in required_metrics},
            "",
        )

    return STATUS_FAIL, "supported_operator", op, f"unsupported operator: {op}"


def _capture(runner, target, spec):
    try:
        payload = runner(target, copy.deepcopy(spec))
        if not isinstance(payload, Mapping):
            raise ValueError("response is not a mapping")
        if payload.get("target_ref") != str(target) or payload.get("case_id") != spec["case_id"]:
            raise ValueError("adapter response target_ref/case_id does not match request")
        if payload.get("error"):
            raise ValueError(str(payload["error"]))
        if not isinstance(payload.get("ops"), Mapping):
            raise ValueError("missing ops mapping")
        # Require a portable JSON record from in-process and external adapters alike.
        json.dumps(payload, allow_nan=False)
        return dict(payload)
    except Exception as exc:
        return {"ops": {}, "error": f"{type(exc).__name__}: {exc}"}


def _paired_metrics(runner, targets, spec, rule):
    """Observe the call order; individual work-unit timings are adapter measurements."""
    samples = [[], []]
    extras = [{}, {}]
    order = []
    for pair in range(rule.get("pairs", 4)):
        sides = (0, 1) if pair % 2 == 0 else (1, 0)
        for side in sides:
            token = uuid.uuid4().hex
            request = dict(spec, measurement={"sample_id": token, "pair": pair,
                                           "op_id": rule["op_id"], "key": rule["evidence_key"]})
            payload = _capture(runner, targets[side], request)
            present, val = _extract_op_value(payload, rule["op_id"], rule["evidence_key"])
            if not present or not isinstance(val, Mapping) or val.get("sample_id") != token or not _nonnegative(val.get("sample_ms")):
                return None, order, payload.get("error", "missing or mismatched individual timing")
            samples[side].append(val["sample_ms"])
            for k in ("memory_mb", "ffi_overhead_ms", "copy_overhead_ms"):
                extras[side].setdefault(k, []).append(val.get(k))
            order.append({"side": ("baseline", "candidate")[side], "pair": pair,
                          "sample_id": token, "sample_ms": val["sample_ms"]})
    metrics = []
    for values, ext in zip(samples, extras):
        summary = summarize_samples(values)
        for k, vals in ext.items():
            summary[k] = max(vals) if all(_nonnegative(v) for v in vals) else None
        metrics.append(summary)
    return metrics, order, ""


def _write_json(path: Path, payload: Mapping[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return str(path)


def verify(
    baseline: Any,
    candidate: Any,
    cases: str | Path | Sequence[Mapping[str, Any]] | Mapping[str, Any],
    *,
    adapter: AdapterCallable | Sequence[str],
    output_dir: str | Path | None = None,
    stop_on_first_fail: bool = False,
) -> VerifierResult:
    """Execute the universal verification contract on ``(baseline, candidate, cases)``."""
    invalid = None
    try:
        normalized_cases = load_cases(cases)
        json.dumps(normalized_cases, allow_nan=False)
    except (OSError, TypeError, ValueError, RuntimeError) as exc:
        invalid = f"invalid case suite: {exc}"
        normalized_cases = []
    runner: AdapterCallable = (
        SubprocessAdapter(adapter)
        if isinstance(adapter, (list, tuple))
        else adapter
    )

    first_diff: FirstDiff | None = None
    failure_scene: dict[str, Any] | None = None
    missing_evidence: list[dict[str, Any]] = []
    case_results: list[dict[str, Any]] = []

    assertions_total = 0
    assertions_passed = 0
    assertions_failed = 0
    assertions_untested = 0
    cases_evaluated = 0
    any_required_untested = False
    if invalid:
        missing_evidence.append({"status": "unknown", "required": True, "reason": invalid})

    for case_spec in normalized_cases:
        case_id = case_spec["case_id"]
        case_required = case_spec["required"]
        cases_evaluated += 1

        base_payload = _capture(runner, baseline, case_spec)
        cand_payload = _capture(runner, candidate, case_spec)

        base_error = base_payload.get("error")
        cand_error = cand_payload.get("error")

        case_missing: list[dict[str, Any]] = []
        case_assertions: list[dict[str, Any]] = []
        case_status = STATUS_PASS

        if base_error or cand_error:
            err_msg = "; ".join(
                p
                for p in (
                    f"baseline: {base_error}" if base_error else "",
                    f"candidate: {cand_error}" if cand_error else "",
                )
                if p
            )
            missing_entry = {
                "case_id": case_id,
                "op_id": "*",
                "evidence_key": "*",
                "status": "unknown",
                "reason": err_msg,
                "required": case_required,
            }
            case_missing.append(missing_entry)
            missing_evidence.append(missing_entry)
            if case_required:
                any_required_untested = True
            case_status = STATUS_UNTESTED

        # Check all declared required evidence keys across all operations.
        for op in case_spec["operations"]:
            op_id = op["op_id"]
            for ek in case_spec["evidence_keys"]:
                key = ek["key"]
                req = bool(ek.get("required", True))
                b_ok, _ = _extract_op_value(base_payload, op_id, key)
                c_ok, _ = _extract_op_value(cand_payload, op_id, key)
                has_static_expected = any(
                    a["op_id"] == op_id
                    and a["evidence_key"] == key
                    and "expected" in a
                    and a.get("compare_to") != "baseline"
                    for a in case_spec["assertions"]
                )
                if not c_ok or (not b_ok and req and not has_static_expected):
                    missing_sides = []
                    if not b_ok:
                        missing_sides.append("baseline")
                    if not c_ok:
                        missing_sides.append("candidate")
                    entry = {
                        "case_id": case_id,
                        "op_id": op_id,
                        "evidence_key": key,
                        "status": "unknown",
                        "missing_in": missing_sides,
                        "required": bool(req and case_required),
                    }
                    case_missing.append(entry)
                    if req:
                        missing_evidence.append(entry)
                        if case_required:
                            any_required_untested = True

        # Evaluate assertions aligned by op_id.
        for rule in case_spec["assertions"]:
            assertions_total += 1
            op_id = rule["op_id"]
            key = rule["evidence_key"]
            rule_required = bool(rule.get("required", True)) and case_required

            b_ok, b_val = _extract_op_value(base_payload, op_id, key)
            c_ok, c_val = _extract_op_value(cand_payload, op_id, key)

            schedule = []
            err = base_error or cand_error
            if rule["operator"] == "perf_interleaved" and not err:
                pair, schedule, err = _paired_metrics(runner, (baseline, candidate), case_spec, rule)
                if pair:
                    b_ok = c_ok = True
                    b_val, c_val = pair
            if err:
                verdict, expected_val, actual_val, reason = STATUS_UNTESTED, "validated evidence", None, str(err)
            else:
                verdict, expected_val, actual_val, reason = _evaluate_assertion(
                    rule, base_present=b_ok, base_val=b_val, cand_present=c_ok, cand_val=c_val,
                )

            a_record = {
                "op_id": op_id,
                "evidence_key": key,
                "operator": rule["operator"],
                "required": rule_required,
                "status": verdict,
                "expected": expected_val,
                "actual": actual_val,
                "reason": reason,
            }
            if rule["operator"] == "perf_interleaved":
                a_record["sample_schedule"] = schedule
            case_assertions.append(a_record)

            if verdict == STATUS_PASS:
                assertions_passed += 1
            elif verdict == STATUS_FAIL:
                assertions_failed += 1
                case_status = STATUS_FAIL
                if first_diff is None:
                    first_diff = FirstDiff(
                        case_id=case_id,
                        op_id=op_id,
                        evidence_key=key,
                        operator=rule["operator"],
                        expected=expected_val,
                        actual=actual_val,
                        reason=reason,
                    )
                    failure_scene = {
                        "schema_version": "universal-verifier-v1-failure",
                        "first_diff": first_diff.to_dict(),
                        "case_spec": case_spec,
                        "baseline_payload": base_payload,
                        "candidate_payload": cand_payload,
                    }
                if stop_on_first_fail:
                    break
            else:
                assertions_untested += 1
                if rule_required:
                    any_required_untested = True
                if case_status != STATUS_FAIL:
                    case_status = STATUS_UNTESTED

        if case_status == STATUS_PASS and any(m.get("required") for m in case_missing):
            case_status = STATUS_UNTESTED

        case_results.append(
            {
                "case_id": case_id,
                "description": case_spec["description"],
                "required": case_required,
                "status": case_status,
                "assertions": case_assertions,
                "missing_evidence": case_missing,
                "baseline_meta": base_payload.get("meta", {}),
                "candidate_meta": cand_payload.get("meta", {}),
            }
        )
        if stop_on_first_fail and first_diff is not None:
            break

    if assertions_failed > 0:
        overall_status = STATUS_FAIL
    elif any_required_untested or assertions_untested > 0 or len(normalized_cases) == 0:
        overall_status = STATUS_UNTESTED
    else:
        overall_status = STATUS_PASS

    now = dt.datetime.now(dt.timezone.utc).isoformat()
    result = VerifierResult(
        status=overall_status,
        exit_code=EXIT_CODES[overall_status],
        baseline=baseline,
        candidate=candidate,
        cases_total=len(normalized_cases),
        cases_evaluated=cases_evaluated,
        assertions_total=assertions_total,
        assertions_passed=assertions_passed,
        assertions_failed=assertions_failed,
        assertions_untested=assertions_untested,
        first_diff=first_diff.to_dict() if first_diff is not None else None,
        missing_evidence=missing_evidence,
        case_results=case_results,
        generated_at=now,
        verifier_sha256=file_sha256(__file__),
    )

    if output_dir is not None:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        if failure_scene is not None:
            result.failure_artifact_path = _write_json(out / "first_failure.json", failure_scene)
        result.report_path = _write_json(out / "verifier_report.json", result.to_dict())

    return result


def _build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Domain-agnostic universal verifier (v1)")
    parser.add_argument("--baseline", required=True, help="Baseline target reference")
    parser.add_argument("--candidate", required=True, help="Candidate target reference")
    parser.add_argument("--cases", required=True, help="Path to JSON/YAML case suite")
    adapters = parser.add_mutually_exclusive_group(required=True)
    adapters.add_argument("--adapter-argv-json", help="JSON array of arguments; preserves Windows paths")
    adapters.add_argument(
        "--adapter-cmd",
        help="Subprocess adapter command string (JSON stdin -> JSON stdout)",
    )
    parser.add_argument(
        "--output-dir",
        default="artifacts/verifier_runs",
        help="Directory for report and failure artifacts",
    )
    parser.add_argument(
        "--stop-on-first-fail",
        action="store_true",
        help="Stop immediately on first assertion failure",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    import shlex

    args = _build_cli().parse_args(argv)
    try:
        cmd = json.loads(args.adapter_argv_json) if args.adapter_argv_json is not None else shlex.split(args.adapter_cmd)
        if not isinstance(cmd, list) or not cmd or not all(isinstance(t, str) and t for t in cmd):
            raise ValueError("adapter command requires a nonempty argument list")
    except ValueError as exc:
        print(f"STATUS: UNTESTED (exit=2): {exc}", file=sys.stderr)
        return 2
    res = verify(
        args.baseline,
        args.candidate,
        args.cases,
        adapter=cmd,
        output_dir=args.output_dir,
        stop_on_first_fail=args.stop_on_first_fail,
    )
    print(f"STATUS: {res.status} (exit={res.exit_code})")
    print(
        f"CASES: {res.cases_evaluated}/{res.cases_total}  "
        f"ASSERTIONS: pass={res.assertions_passed} fail={res.assertions_failed} untested={res.assertions_untested}"
    )
    if res.first_diff is not None:
        print("FIRST_DIFF:", json.dumps(res.first_diff, ensure_ascii=False))
    if res.missing_evidence:
        print(f"MISSING_EVIDENCE_COUNT: {len(res.missing_evidence)}")
    if res.failure_artifact_path:
        print(f"FAILURE_ARTIFACT: {res.failure_artifact_path}")
    if res.report_path:
        print(f"REPORT: {res.report_path}")
    return res.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
