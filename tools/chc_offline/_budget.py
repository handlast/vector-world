"""VW-194: WebGL2 occlusion query capability & cost budget contract.

Separates WebGL2 capability probing, query pool limits, non-blocking readback,
and CPU submit vs. GPU execution time. In this sandbox without hardware GPU or
live WebGL2 context, hardware timings MUST remain UNKNOWN (WAIT_INPUT).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class WebGL2QueryCapabilities:
    webgl2_context: bool
    has_create_query: bool
    has_begin_query: bool
    has_get_query_parameter: bool
    has_any_samples_passed_conservative: bool
    context_lost: bool


def assess_capability_and_budget(
    caps: WebGL2QueryCapabilities,
    pool_limit: int = 128,
    requested_queries: int = 0,
) -> dict[str, Any]:
    if type(caps) is not WebGL2QueryCapabilities or any(type(v) is not bool for v in vars(caps).values()):
        raise ValueError("invalid_capability_flags")
    if (
        isinstance(pool_limit, bool) or not isinstance(pool_limit, int) or pool_limit < 1
        or isinstance(requested_queries, bool) or not isinstance(requested_queries, int) or requested_queries < 0
    ):
        raise ValueError("invalid_query_budget_args")
    usable = (
        caps.webgl2_context
        and caps.has_create_query
        and caps.has_begin_query
        and caps.has_get_query_parameter
        and caps.has_any_samples_passed_conservative
        and not caps.context_lost
    )
    if caps.context_lost:
        mode = "fallback_no_occlusion_queries_unchanged_frame"
        admitted = 0
        status = "CONTEXT_LOST_UNUSABLE"
        gpu_ms = "UNKNOWN"
    elif not usable:
        mode = "fallback_no_occlusion_queries_unchanged_frame"
        admitted = 0
        status = "CAPABILITY_MISSING_UNUSABLE"
        gpu_ms = "UNKNOWN"
    else:
        mode = "async_nonblocking_query_pool"
        admitted = min(requested_queries, pool_limit)
        status = "WAIT_INPUT_NO_HARDWARE_GPU"
        gpu_ms = "UNKNOWN"
    return {
        "usable": usable,
        "mode": mode,
        "pool_limit": pool_limit,
        "admitted_queries": admitted,
        "overflow_conservative_draw": max(0, requested_queries - admitted),
        "sync_readback_allowed": False,
        "gpu_elapsed_ms": gpu_ms,
        "status": status,
    }
