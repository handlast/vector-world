"""Screen support at sample resolution, with a small labelled text projection."""

import numpy as np
from scipy import ndimage


def support_grid(mask, *, outline=False):
    """Label before pooling. An empty column separates even diagonally adjacent runs."""
    height, width = mask.shape
    rows, cols = min(height, 18), min(width, 32)
    labels, count = ndimage.label(mask, structure=np.ones((3, 3), bool))
    y, x = np.nonzero(mask)
    centroid = None
    gaps = []
    if x.size:
        centroid = [
            round(float((x.mean() + 0.5) * 2 / width - 1), 5),
            round(float(1 - (y.mean() + 0.5) * 2 / height), 5),
        ]
        occupied = np.flatnonzero(mask.any(axis=0))
        gaps = [int(g - 1) for g in np.diff(occupied) if g > 1]

    # IDs refer to the filled support, even when only its boundary is shown.
    if outline:
        y, x = np.nonzero(mask & ~ndimage.binary_erosion(mask))
    cell = (y * rows // height) * cols + x * cols // width
    low = np.full(rows * cols, count + 1)
    high = np.zeros_like(low)
    np.minimum.at(low, cell, labels[y, x])
    np.maximum.at(high, cell, labels[y, x])
    symbols = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    grid = "".join(
        "." if b == 0 else "+" if a != b else symbols[b - 1] if b <= len(symbols) else "?"
        for a, b in zip(low, high)
    )
    return {
        "sample_size": [width, height],
        "connectivity": 8,
        "components": int(count),
        "pixels": int(mask.sum()),
        "centroid_ndc": centroid,
        "empty_column_runs_px": gaps,
        "outline": outline,
        "rows": [grid[i : i + cols] for i in range(0, len(grid), cols)],
    }


def difference_grids(deltas, width, height, threshold, high):
    values = np.asarray(deltas).reshape(height, width)
    return {
        "threshold": threshold,
        "support": support_grid(values >= threshold),
        "strong_threshold": high,
        "strong": support_grid(values >= high),
    }


def describe_grid(title, grid):
    gaps = grid["empty_column_runs_px"]
    widths = "、".join(map(str, gaps[:12])) + ("…" if len(gaps) > 12 else "")
    gap_text = f"内部有{len(gaps)}段全空列，宽度依次为{widths}像素" if gaps else "没有内部全空列"
    if not grid["pixels"]:
        gap_text = "网格全空"
    return f"{title}，{grid['pixels']}像素，{grid['components']}个连通区，{gap_text}。\n" + "\n".join(
        grid["rows"]
    )


def geometry_grid(raw, width, height):
    plane = np.frombuffer(raw, dtype=np.uint8)
    if not np.all((plane == 0) | (plane == 255)):
        return None
    return support_grid(plane.reshape(height, width) == 255, outline=True)
