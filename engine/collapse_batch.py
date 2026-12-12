"""Numba-accelerated building support-graph connectivity and component extraction.

Builds a flat CSR 26-neighbor adjacency table once per building and runs a single
compiled BFS + unsupported-component extractor that preserves exact deterministic
BFS voxel order, with a clean fallback when Numba is disabled or unavailable.
"""
import logging
import os

import numpy as np

try:
    from numba import njit
except ImportError:
    njit = None

READY = False
_attempted = False
_build_csr_kernel = None
_solve_csr_kernel = None

_OFFSETS_26 = np.asarray(
    [
        (dx << 34) + (dy << 17) + dz
        for dx in (-1, 0, 1)
        for dy in (-1, 0, 1)
        for dz in (-1, 0, 1)
        if dx or dy or dz
    ],
    dtype=np.int64,
)


def _bsearch_key(keys, target):
    lo = 0
    hi = len(keys)
    while lo < hi:
        mid = (lo + hi) >> 1
        val = keys[mid]
        if val < target:
            lo = mid + 1
        elif val > target:
            hi = mid
        else:
            return mid
    return -1


_bsearch_fn = _bsearch_key


def _build_csr_py(keys, offsets_26):
    k = len(keys)
    starts = np.empty(k, dtype=np.int32)
    stops = np.empty(k, dtype=np.int32)
    nbs = np.empty(k * 26, dtype=np.int32)
    pos = 0
    for cid in range(k):
        starts[cid] = pos
        base_key = keys[cid]
        for o in range(26):
            nb = _bsearch_fn(keys, base_key + offsets_26[o])
            if nb >= 0:
                nbs[pos] = nb
                pos += 1
        stops[cid] = pos
    return starts, stops, nbs[:pos]


def _solve_csr_py(
    adj_starts,
    adj_stops,
    adj_nbs,
    voxel_order,
    cell_starts,
    cell_stops,
    cell_first_idx,
    live_voxels,
    live_cells,
    grounded_cells,
    b_ids,
):
    k = len(adj_starts)
    supported = np.zeros(k, dtype=np.bool_)
    queue = np.empty(k, dtype=np.int32)
    q_head = 0
    q_tail = 0

    for i in range(len(grounded_cells)):
        g = grounded_cells[i]
        if live_cells[g] and not supported[g]:
            supported[g] = True
            queue[q_tail] = g
            q_tail += 1

    while q_head < q_tail:
        cur = queue[q_head]
        q_head += 1
        s = adj_starts[cur]
        e = adj_stops[cur]
        for p in range(s, e):
            nb = adj_nbs[p]
            if live_cells[nb] and not supported[nb]:
                supported[nb] = True
                queue[q_tail] = nb
                q_tail += 1

    unsup_count = 0
    for cid in range(k):
        if live_cells[cid] and not supported[cid]:
            unsup_count += 1

    if unsup_count == 0:
        return (
            supported,
            np.empty(0, dtype=np.int64),
            np.empty(0, dtype=np.int64),
            np.empty(0, dtype=np.int64),
        )

    unsup = np.empty(unsup_count, dtype=np.int32)
    unsup_first = np.empty(unsup_count, dtype=np.int64)
    unsup_flag = np.zeros(k, dtype=np.bool_)
    u = 0
    for cid in range(k):
        if live_cells[cid] and not supported[cid]:
            unsup[u] = cid
            unsup_first[u] = cell_first_idx[cid]
            unsup_flag[cid] = True
            u += 1

    if unsup_count > 1:
        order = np.argsort(unsup_first)
        unsup_sorted = np.empty(unsup_count, dtype=np.int32)
        for i in range(unsup_count):
            unsup_sorted[i] = unsup[order[i]]
        unsup = unsup_sorted

    max_vox = 0
    for i in range(unsup_count):
        cid = unsup[i]
        max_vox += int(cell_stops[cid] - cell_starts[cid])

    merged_idx = np.empty(max_vox, dtype=np.int64)
    comp_starts = np.empty(unsup_count, dtype=np.int64)
    comp_stops = np.empty(unsup_count, dtype=np.int64)
    visited = np.zeros(k, dtype=np.bool_)

    out_pos = 0
    num_comps = 0
    for i in range(unsup_count):
        start_cid = unsup[i]
        if visited[start_cid]:
            continue
        c_start = out_pos
        q_head = 0
        q_tail = 0
        visited[start_cid] = True
        queue[q_tail] = start_cid
        q_tail += 1
        while q_head < q_tail:
            cur = queue[q_head]
            q_head += 1
            begin = cell_starts[cur]
            end = cell_stops[cur]
            for v in range(begin, end):
                loc = voxel_order[v]
                if live_voxels[loc]:
                    merged_idx[out_pos] = b_ids[loc]
                    out_pos += 1
            s = adj_starts[cur]
            e = adj_stops[cur]
            for p in range(s, e):
                nb = adj_nbs[p]
                if unsup_flag[nb] and not visited[nb]:
                    visited[nb] = True
                    queue[q_tail] = nb
                    q_tail += 1
        if out_pos > c_start:
            comp_starts[num_comps] = c_start
            comp_stops[num_comps] = out_pos
            num_comps += 1

    return supported, merged_idx[:out_pos], comp_starts[:num_comps], comp_stops[:num_comps]


def warmup():
    global _attempted, READY, _bsearch_fn, _build_csr_kernel, _solve_csr_kernel
    if (
        _attempted
        or njit is None
        or os.getenv("SHRINE_NUMBA") == "0"
        or os.getenv("NUMBA_DISABLE_JIT") == "1"
    ):
        return READY
    _attempted = True
    try:
        _bsearch_fn = njit(inline="always")(_bsearch_key)
        _build_csr_kernel = njit(cache=True, nogil=True)(_build_csr_py)
        _solve_csr_kernel = njit(cache=True, nogil=True)(_solve_csr_py)
        z_i64 = np.empty(0, dtype=np.int64)
        z_i32 = np.empty(0, dtype=np.int32)
        z_b = np.empty(0, dtype=np.bool_)
        _build_csr_kernel(z_i64, _OFFSETS_26)
        _solve_csr_kernel(z_i32, z_i32, z_i32, z_i64, z_i64, z_i64, z_i64, z_b, z_b, z_i32, z_i64)
        READY = True
    except Exception:
        logging.getLogger(__name__).warning("Using Python/SciPy collapse solver fallback", exc_info=True)
    return READY


def solve_building_collapse(graph, live_voxels, live_cells, live_grounded):
    """Return (supported, merged_idx, comp_starts, comp_stops) or None if Numba is unavailable."""
    if not READY or _solve_csr_kernel is None:
        return None
    csr = getattr(graph, "_csr_adj", None)
    if csr is None:
        csr = _build_csr_kernel(graph.keys, _OFFSETS_26)
        graph._csr_adj = csr
    adj_starts, adj_stops, adj_nbs = csr
    grounded_arr = np.asarray(live_grounded, dtype=np.int32)
    b_ids = graph.ids if graph.ids.dtype == np.int64 else graph.ids.astype(np.int64, copy=False)
    v_order = graph.voxel_order if graph.voxel_order.dtype == np.int64 else graph.voxel_order.astype(np.int64, copy=False)
    c_starts = graph.cell_starts if graph.cell_starts.dtype == np.int64 else graph.cell_starts.astype(np.int64, copy=False)
    c_stops = graph.cell_stops if graph.cell_stops.dtype == np.int64 else graph.cell_stops.astype(np.int64, copy=False)
    c_first = graph.cell_first_idx if graph.cell_first_idx.dtype == np.int64 else graph.cell_first_idx.astype(np.int64, copy=False)
    return _solve_csr_kernel(
        adj_starts,
        adj_stops,
        adj_nbs,
        v_order,
        c_starts,
        c_stops,
        c_first,
        live_voxels,
        live_cells,
        grounded_arr,
        b_ids,
    )
