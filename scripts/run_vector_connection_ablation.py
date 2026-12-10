#!/usr/bin/env python3
"""Compare lattice-connection rules for the standard vector-block range.

The experiment uses the actual generated glyph positions from skill_test_range.
It isolates topology from rendering and physics: the same impact sphere is
applied to each hardness band, then compares rigid-fragment and structural
support connectivity for face, edge, and corner bonding.
"""
from __future__ import annotations

import json
import argparse
import sys
from collections import deque
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / "engine"
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

import scene_destruction
import web_bridge


FACE = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
EDGE = tuple(
    (dx, dy, dz)
    for dx in (-1, 0, 1)
    for dy in (-1, 0, 1)
    for dz in (-1, 0, 1)
    if abs(dx) + abs(dy) + abs(dz) == 2
)
CORNER = tuple(
    (dx, dy, dz)
    for dx in (-1, 0, 1)
    for dy in (-1, 0, 1)
    for dz in (-1, 0, 1)
    if dx or dy or dz
)
MODES = {
    "face": FACE,
    "face_edge": tuple(sorted({*FACE, *EDGE})),
    "full": CORNER,
    "none": (),
}


def component_sizes(keys: set[tuple[int, int, int]], offsets) -> list[int]:
    unseen = set(keys)
    sizes: list[int] = []
    while unseen:
        start = unseen.pop()
        queue = deque([start])
        size = 1
        while queue:
            x, y, z = queue.popleft()
            for dx, dy, dz in offsets:
                key = (x + dx, y + dy, z + dz)
                if key in unseen:
                    unseen.remove(key)
                    queue.append(key)
                    size += 1
        sizes.append(size)
    return sorted(sizes, reverse=True)


def supported_keys(remaining: set[tuple[int, int, int]], offsets) -> set[tuple[int, int, int]]:
    supported = {key for key in remaining if key[1] == 0}
    queue = deque(supported)
    while queue:
        x, y, z = queue.popleft()
        for dx, dy, dz in offsets:
            key = (x + dx, y + dy, z + dz)
            if key in remaining and key not in supported:
                supported.add(key)
                queue.append(key)
    return supported


def bounded_connected_chunks(
    keys: set[tuple[int, int, int]],
    offsets,
    max_cells: int | None,
) -> list[int]:
    if max_cells is None:
        return component_sizes(keys, offsets)
    unseen = set(keys)
    sizes: list[int] = []
    while unseen:
        start = unseen.pop()
        queue = deque([start])
        component: list[tuple[int, int, int]] = []
        while queue:
            x, y, z = queue.popleft()
            component.append((x, y, z))
            for dx, dy, dz in offsets:
                key = (x + dx, y + dy, z + dz)
                if key not in unseen:
                    continue
                unseen.remove(key)
                queue.append(key)
        sizes.extend(len(component[index:index + max_cells]) for index in range(0, len(component), max_cells))
    return sorted(sizes, reverse=True)


def rank_grid(points: np.ndarray) -> np.ndarray:
    axes = [np.unique(np.round(points[:, axis], 4)) for axis in range(3)]
    lookup = [{float(value): index for index, value in enumerate(values)} for values in axes]
    return np.asarray([
        [lookup[axis][float(round(point[axis], 4))] for axis in range(3)]
        for point in points
    ], dtype=np.int32)


def evaluate_target(box, indexes: np.ndarray, game, hardness: str, impact_radius: float) -> dict:
    positions = game.rasterizer.positions[indexes].astype(np.float32)
    grid = rank_grid(positions)
    all_keys = {tuple(map(int, row)) for row in grid}
    aim = np.asarray((box.x, box.height * 0.45, box.z), dtype=np.float32)
    distances = np.linalg.norm(positions - aim[None, :], axis=1)
    hit_mask = distances <= impact_radius
    hit_keys = {tuple(map(int, row)) for row in grid[hit_mask]}

    block_size = scene_destruction.MATERIAL_PROFILES[
        {"soft": "glass", "medium": "concrete", "hard": "steel"}[hardness]
    ]["block_size"]
    gaps = []
    for axis in range(3):
        steps = np.diff(np.unique(np.round(positions[:, axis], 4)))
        if len(steps):
            gaps.append(round(float(steps.max() - block_size), 3))

    variants = {}
    for mode, offsets in MODES.items():
        hit_components = component_sizes(hit_keys, offsets) if offsets else [1] * len(hit_keys)
        remaining = all_keys - hit_keys
        supported = supported_keys(remaining, offsets) if offsets else set()
        unsupported = remaining - supported
        unsupported_components = component_sizes(unsupported, offsets) if offsets else [1] * len(unsupported)
        variants[mode] = {
            "hit_rigid_blocks": len(hit_components),
            "hit_largest_block_cells": hit_components[0] if hit_components else 0,
            "unsupported_cells": len(unsupported),
            "unsupported_rigid_blocks": len(unsupported_components),
            "unsupported_largest_block_cells": unsupported_components[0] if unsupported_components else 0,
            "estimated_rigid_bodies": len(hit_components) + len(unsupported_components),
        }
    cluster_variants = {"independent": [1] * len(hit_keys)}
    for cap in (16, 32, 64, 128):
        sizes = bounded_connected_chunks(hit_keys, FACE, cap)
        assert sum(sizes) == len(hit_keys)
        assert max(sizes, default=0) <= cap
        cluster_variants[f"bond_cap_{cap}"] = sizes
    cluster_variants["bond_full"] = component_sizes(hit_keys, FACE)
    return {
        "hardness": hardness,
        "cell_count": len(indexes),
        "hit_cells": int(hit_mask.sum()),
        "block_size_m": block_size,
        "max_lattice_gap_m": gaps,
        "variants": variants,
        "clusters": {
            name: {
                "rigid_blocks": len(sizes),
                "largest_cells": sizes[0] if sizes else 0,
                "within_112_blocks": len(sizes) <= scene_destruction.MAX_ACTIVE_BLOCKS,
            }
            for name, sizes in cluster_variants.items()
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--radius", type=float, default=scene_destruction.CITY_BLOCK_CENTER_TO_CORNER_M)
    args = parser.parse_args()
    bridge = web_bridge.ArenaBridge("skill_test_range")
    try:
        results = []
        for box, indexes in bridge._building_geometry:
            if not str(getattr(box, "label", "")).startswith("vector_block_"):
                continue
            hardness = str(box.label).removeprefix("vector_block_")
            results.append(evaluate_target(box, indexes, bridge.game, hardness, args.radius))
        payload = {
            "scene": "skill_test_range",
            "impact": {"shape": "sphere", "radius_m": args.radius},
            "variants": {name: len(offsets) for name, offsets in MODES.items()},
            "targets": results,
        }
        output = ROOT / "tmp" / "ablation" / "vector_connection_ablation.json"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

        print("hardness | mode | hit bodies/largest | unsupported bodies/largest | estimate")
        for target in results:
            for mode, metrics in target["variants"].items():
                print(
                    f"{target['hardness']:>8} | {mode:>9} | "
                    f"{metrics['hit_rigid_blocks']:>4}/{metrics['hit_largest_block_cells']:<5} | "
                    f"{metrics['unsupported_rigid_blocks']:>4}/{metrics['unsupported_largest_block_cells']:<5} | "
                    f"{metrics['estimated_rigid_bodies']:>5}"
                )
            print(f"  {target['hardness']} cluster policies: " + ", ".join(
                f"{name}={values['rigid_blocks']} bodies/{values['largest_cells']} max"
                for name, values in target["clusters"].items()
            ))
        print(f"JSON: {output}")
    finally:
        bridge.close()


if __name__ == "__main__":
    main()
