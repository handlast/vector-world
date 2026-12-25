"""VW-262: Multi-resolution depth hierarchy prefilter (min / avg / rotated-sub)."""
from __future__ import annotations

import math
import time


def downsample_min_2x2(grid: list[list[float]]) -> list[list[float]]:
    """Strict 2x2 min-depth downsample (preserves original contract)."""
    h = len(grid)
    w = len(grid[0]) if h else 0
    if h == 0 or w == 0 or h % 2 or w % 2:
        raise ValueError("even_grid_required")
    return [
        [min(grid[y][x], grid[y][x + 1], grid[y + 1][x], grid[y + 1][x + 1]) for x in range(0, w, 2)]
        for y in range(0, h, 2)
    ]


def build_depth_pyramid(
    grid: list[list[float]],
    mode: str = "min",
    levels: int = 4,
    sentinel: float | None = None,
) -> list[list[list[float]]]:
    """Build a depth pyramid handling odd dimensions and background sentinels."""
    if not grid or not grid[0]:
        raise ValueError("empty_grid")
    if mode not in ("min", "avg"):
        raise ValueError("unsupported_mode")
    pyr = [grid]
    for _ in range(levels - 1):
        cur = pyr[-1]
        h, w = len(cur), len(cur[0])
        if h <= 1 and w <= 1:
            break
        nh = (h + 1) // 2
        nw = (w + 1) // 2
        nxt: list[list[float]] = []
        for ny in range(nh):
            row: list[float] = []
            for nx in range(nw):
                vals = []
                for dy in (0, 1):
                    sy = min(h - 1, ny * 2 + dy)
                    for dx in (0, 1):
                        sx = min(w - 1, nx * 2 + dx)
                        v = cur[sy][sx]
                        if not math.isfinite(v):
                            continue
                        if sentinel is not None and abs(v - sentinel) <= 1e-9:
                            continue
                        vals.append(v)
                if not vals:
                    row.append(sentinel if sentinel is not None else float("inf"))
                elif mode == "min":
                    row.append(min(vals))
                else:
                    row.append(sum(vals) / len(vals))
            nxt.append(row)
        pyr.append(nxt)
    return pyr


def compare_prefilter_edge_error(
    grid: list[list[float]],
    edge_threshold: float = 1.0,
) -> dict:
    """Compare min vs avg prefilter edge error against full-res reference."""
    t0 = time.perf_counter()
    p_min = build_depth_pyramid(grid, mode="min", levels=2)
    p_avg = build_depth_pyramid(grid, mode="avg", levels=2)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    h, w = len(grid), len(grid[0])
    min_err_sum = 0.0
    avg_err_sum = 0.0
    edge_cells = 0
    for ny, row in enumerate(p_min[1]):
        for nx in range(len(row)):
            block = [
                grid[min(h - 1, ny * 2 + dy)][min(w - 1, nx * 2 + dx)]
                for dy in (0, 1)
                for dx in (0, 1)
            ]
            if max(block) - min(block) >= edge_threshold:
                edge_cells += 1
            # Nearest foreground occluder reference is min(block)
            ref = min(block)
            min_err_sum += abs(p_min[1][ny][nx] - ref)
            avg_err_sum += abs(p_avg[1][ny][nx] - ref)
    return {
        "edge_cells": edge_cells,
        "min_vs_fg_err": min_err_sum,
        "avg_vs_fg_err": avg_err_sum,
        "elapsed_ms": round(elapsed_ms, 4),
    }
