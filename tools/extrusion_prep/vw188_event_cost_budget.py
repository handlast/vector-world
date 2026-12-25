"""VW-188: Synthetic event-queue cost & pre-allocated memory budget probe for 20/30-building lots.

Explicitly synthetic (does NOT masquerade as VW-184 or live GPU/game timing).
Measures CPU wall time in ms (p50/p95/max), peak queue depth, pre-allocated byte budget,
strict integer budget validation, and BOUNDED rejection accounting (exact reason/phase
counts plus a fixed-cap sample ring buffer so rejection logging never grows O(N)).
"""

from __future__ import annotations

import heapq
import math
import time
from collections import Counter
from dataclasses import dataclass


EST_BYTES_PER_EVENT = 96  # explicit engineering estimate per queued tuple + metadata
DEFAULT_MAX_REJECTED_SAMPLES = 16


@dataclass(frozen=True)
class BuildingLotSpec:
    building_id: str
    n_edges: int
    n_kinks: int


def _require_int(value: object, name: str, min_value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < min_value:
        raise ValueError(f"invalid_int:{name}")
    return value


def run_synthetic_event_probe(
    spec: BuildingLotSpec,
    *,
    max_events: int = 512,
    max_queue_capacity: int = 256,
    max_rejected_samples: int = DEFAULT_MAX_REJECTED_SAMPLES,
) -> dict:
    """Process a synthetic height-ordered priority queue with strict bounded memory."""
    n_edges = _require_int(spec.n_edges, "n_edges", 3)
    n_kinks = _require_int(spec.n_kinks, "n_kinks", 0)
    max_ev = _require_int(max_events, "max_events", 1)
    max_cap = _require_int(max_queue_capacity, "max_queue_capacity", 1)
    max_samp = _require_int(max_rejected_samples, "max_rejected_samples", 0)

    t0 = time.perf_counter()
    pq: list[tuple[float, int, str]] = []
    seq = 0
    queue_budget_rejected = 0
    rejected_total = 0
    rejected_truncated = 0
    reason_counts: Counter[str] = Counter()
    phase_counts: Counter[str] = Counter()
    rejected_samples: list[dict] = []

    def _record_rejection(eid: str, reason: str, phase: str, h: float) -> None:
        nonlocal rejected_total, rejected_truncated
        rejected_total += 1
        reason_counts[reason] += 1
        phase_counts[phase] += 1
        if len(rejected_samples) < max_samp:
            rejected_samples.append({
                "event_id": eid,
                "reason": reason,
                "phase": phase,
                "height": round(h, 4),
            })
        else:
            rejected_truncated += 1

    for e in range(n_edges):
        for k in range(n_kinks):
            h = (k + 1) * 0.8 + (e % 3) * 0.05
            eid = f"{spec.building_id}:e{e}:k{k}"
            if len(pq) >= max_cap:
                queue_budget_rejected += 1
                _record_rejection(eid, "queue_capacity_exceeded", "enqueue", h)
                continue
            heapq.heappush(pq, (h, seq, eid))
            seq += 1

    peak_q = len(pq)
    processed = 0
    cancelled = False
    while pq:
        if processed >= max_ev:
            cancelled = True
            for h_rem, _s_rem, eid_rem in pq:
                _record_rejection(eid_rem, "storm_cap_remaining", "storm_cancel", h_rem)
            break
        h, _, _eid = heapq.heappop(pq)
        if (processed % 11 == 0) and (processed + len(pq) < n_edges * n_kinks * 2):
            split_id = f"{spec.building_id}:split:{seq}"
            if len(pq) >= max_cap:
                queue_budget_rejected += 1
                _record_rejection(split_id, "queue_capacity_exceeded", "split_enqueue", h + 0.01)
            else:
                heapq.heappush(pq, (h + 0.01, seq, split_id))
                seq += 1
                if len(pq) > peak_q:
                    peak_q = len(pq)
        processed += 1

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "building_id": spec.building_id,
        "processed_events": processed,
        "peak_queue": peak_q,
        "max_queue_capacity": max_cap,
        "preallocated_budget_bytes": max_cap * EST_BYTES_PER_EVENT,
        "rejected_log_bytes_budget": max_samp * EST_BYTES_PER_EVENT,
        "queue_budget_rejected": queue_budget_rejected,
        "remaining_events": len(pq),
        "rejected_events_count": rejected_total,
        "rejected_reason_counts": dict(reason_counts),
        "rejected_phase_counts": dict(phase_counts),
        "rejected_samples_cap": max_samp,
        "rejected_samples_truncated": rejected_truncated,
        "rejected_samples": rejected_samples,
        "storm_capped": cancelled,
        "cpu_ms": elapsed_ms,
    }


def _pct(vals: list[float], p: float) -> float:
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(math.floor((p / 100.0) * len(s)))))
    return s[idx]


def benchmark_urban_lot(
    n_buildings: int,
    *,
    n_edges: int = 8,
    n_kinks: int = 6,
    max_events: int = 512,
    max_queue_capacity: int = 256,
    max_rejected_samples: int = DEFAULT_MAX_REJECTED_SAMPLES,
) -> dict:
    n_b = _require_int(n_buildings, "n_buildings", 1)
    n_e = _require_int(n_edges, "n_edges", 3)
    n_k = _require_int(n_kinks, "n_kinks", 0)
    max_ev = _require_int(max_events, "max_events", 1)
    max_cap = _require_int(max_queue_capacity, "max_queue_capacity", 1)
    max_samp = _require_int(max_rejected_samples, "max_rejected_samples", 0)

    t0 = time.perf_counter()
    runs = [
        run_synthetic_event_probe(
            BuildingLotSpec(f"b{i}", n_e, n_k),
            max_events=max_ev,
            max_queue_capacity=max_cap,
            max_rejected_samples=max_samp,
        )
        for i in range(n_b)
    ]
    total_ms = (time.perf_counter() - t0) * 1000.0
    ms_list = [r["cpu_ms"] for r in runs]
    all_reasons: Counter[str] = Counter()
    for r in runs:
        all_reasons.update(r["rejected_reason_counts"])
    return {
        "n_buildings": n_b,
        "total_ms": round(total_ms, 3),
        "p50_ms": round(_pct(ms_list, 50), 4),
        "p95_ms": round(_pct(ms_list, 95), 4),
        "max_ms": round(max(ms_list), 4),
        "peak_queue_max": max(r["peak_queue"] for r in runs),
        "preallocated_budget_bytes_per_bldg": max_cap * EST_BYTES_PER_EVENT,
        "rejected_log_bytes_budget_per_bldg": max_samp * EST_BYTES_PER_EVENT,
        "queue_budget_rejected_total": sum(r["queue_budget_rejected"] for r in runs),
        "rejected_events_total": sum(r["rejected_events_count"] for r in runs),
        "rejected_reason_counts": dict(all_reasons),
        "storm_capped_count": sum(1 for r in runs if r["storm_capped"]),
        "provenance": "synthetic_cpu_probe_not_gpu_or_live_game",
    }
