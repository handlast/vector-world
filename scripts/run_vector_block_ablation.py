#!/usr/bin/env python3
"""Vector Block & Structural Collapse Ablation Study (向量块专项消融实验).

Targets the 3D Vector Block subsystem (`engine/scene_destruction.py`) in a
controlled ground-level skyscraper-base severing benchmark on `shibuya_crossing`:
- Simultaneous horizontal ground-floor cuts (`y=2.5m`, `radius=16.0m`, `mode="shred"`)
  across 4 Shibuya skyscrapers (`building-0..3`) at tick 5, followed by 175 ticks
  (6.0s total @ 30 Hz) of rigid-block tumbling, gravity collapse, and secondary shatter.

Variants (single-variable isolation in separate subprocesses):
  1. Full Vector Block System (Ours)        -- time-sliced queue + clustering + 3D tumbling + secondary shatter + gravity BFS
  2. w/o Time-Sliced Collapse Queue         -- synchronous multi-building BFS in 1 tick (pre-optimization)
  3. w/o Rigid-Block Clustering             -- per-voxel unclustered scatter instead of cohesive 3D blocks
  4. w/o 3D Tumbling & Secondary Shatter    -- no Rodrigues rotation (omega=0) & no ground-impact shatter
  5. w/o Structural Gravity Support Solver  -- no 3D support BFS (severed upper floors stay floating)

Usage:
    python3 scripts/run_vector_block_ablation.py
"""
from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = ROOT / "engine"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

SEED = 42
SCENE_ID = "shibuya_crossing"
NUM_TICKS = 180
DT = 1.0 / 30.0
CUT_TICK = 5

VARIANTS = [
    ("full", "Full Vector Block System (Ours)"),
    ("no_timeslice", "w/o Time-Sliced Collapse Queue"),
    ("no_cluster", "w/o Rigid-Block Clustering"),
    ("no_tumble_shatter", "w/o 3D Tumbling & Secondary Shatter"),
    ("no_gravity_bfs", "w/o Structural Gravity Support Solver"),
]


def run_single_variant(variant_key: str, label: str) -> dict:
    import scene_destruction
    import web_bridge

    random.seed(SEED)
    np.random.seed(SEED)

    bridge = web_bridge.ArenaBridge(scene_id=SCENE_ID)
    game = bridge.game

    orig_trigger = scene_destruction._trigger_structural_collapse
    orig_cluster = scene_destruction._cluster_into_rigid_blocks

    secondary_shatter_events = 0
    orig_deform = scene_destruction._deform_terrain

    def _counting_deform(g, mode, center, radius, *, strength=1.0, slash_normal=None):
        nonlocal secondary_shatter_events
        if mode == "blast" and abs(float(radius) - 4.2) < 1e-3:
            secondary_shatter_events += 1
        return orig_deform(g, mode, center, radius, strength=strength, slash_normal=slash_normal)

    scene_destruction._deform_terrain = _counting_deform

    if variant_key == "no_timeslice":
        # Pre-optimization synchronous multi-building collapse in 1 tick
        def _sync_collapse(g, damage_center, damage_radius, strength=1.0, *, structure_hits=None, building=None):
            structures = getattr(getattr(g, "collision", None), "vector_buildings", None)
            if structures is not None and building is None and structure_hits is not None:
                return sum(
                    orig_trigger(g, damage_center, damage_radius, strength, building=b)
                    for b in structures.affected_buildings(structure_hits)
                )
            return orig_trigger(g, damage_center, damage_radius, strength, structure_hits=structure_hits, building=building)
        scene_destruction._trigger_structural_collapse = _sync_collapse

    elif variant_key == "no_cluster":
        # Unclustered per-voxel micro-blocks (cell_size=0.05m -> each voxel becomes its own RigidBlock)
        def _unclustered_blocks(g, indices, mode, center, strength, slash_normal=None, cell_size=2.2):
            return orig_cluster(g, indices, mode, center, strength, slash_normal=slash_normal, cell_size=0.05)
        scene_destruction._cluster_into_rigid_blocks = _unclustered_blocks

    elif variant_key == "no_tumble_shatter":
        # Disable Rodrigues 3D rotation and secondary ground-impact shatter
        def _no_rot(local_pts, omega, dt):
            return local_pts
        scene_destruction._rotate_local_pts = _no_rot
        scene_destruction.SECONDARY_SHATTER_MIN_VOXELS = 10**9

    elif variant_key == "no_gravity_bfs":
        def _no_collapse(*args, **kwargs):
            return 0
        scene_destruction._trigger_structural_collapse = _no_collapse

    bridge.vector_frame(force_full=True, include_actors=False)

    st0 = bridge.public_state()
    targets = st0["buildings"][:4]
    target_ids = [b["id"] for b in targets]

    tick_ms: list[float] = []
    cut_tick_ms = 0.0
    peak_blocks = 0
    peak_chunks = 0
    unclustered_blocks_spawned = 0
    block_volumes_m3: list[float] = []
    block_cells_m: list[float] = []

    for step in range(NUM_TICKS):
        t0 = time.perf_counter()
        if step == CUT_TICK:
            for b in targets:
                bx, _, bz = b["pos"]
                scene_destruction.destroy(
                    game,
                    "shred",
                    (bx, 2.5, bz),
                    16.0,
                    strength=2.4,
                    slash_normal=(1.0, 0.12, 0.0),
                    deform_ground=False,
                    check_collapse=True,
                )
        scene_destruction.update(game, DT)
        t1 = time.perf_counter()
        dt_ms = (t1 - t0) * 1000.0
        tick_ms.append(dt_ms)
        if step == CUT_TICK:
            cut_tick_ms = dt_ms

        chunks = getattr(game, "debris_chunks", [])
        if len(chunks) > peak_chunks:
            peak_chunks = len(chunks)
        n_blocks = sum(len(c.blocks) for c in chunks)
        if step == CUT_TICK:
            for chunk in chunks:
                for block in chunk.blocks:
                    local = np.asarray(block.local_pts, dtype=np.float32)
                    if len(local):
                        extent = local.max(axis=0) - local.min(axis=0)
                        block_volumes_m3.append(float(np.prod(np.maximum(extent, 0.0))))
                    block_cells_m.append(float(scene_destruction.resolve_vector_block_cell_size(
                        game, block.indices,
                    )))
        if n_blocks > peak_blocks:
            peak_blocks = n_blocks
        if step == CUT_TICK:
            unclustered_blocks_spawned = n_blocks

    # Measure final building & vector-block state
    env_n = int(getattr(bridge, "_vector_env_count", 0))
    offsets = game.rasterizer.offsets[:env_n]
    pos = game.rasterizer.positions[:env_n]
    active = game.rasterizer.active[:env_n]
    disp_mag = np.linalg.norm(offsets, axis=1)
    collapsed_voxels_displaced = int(((disp_mag > 0.5) | (~active)).sum())

    # Count floating upper voxels in the 4 severed buildings (y > 6.0m with zero displacement!)
    floating_upper_voxels = 0
    structures = getattr(getattr(game, "collision", None), "vector_buildings", None)
    if structures is not None:
        for body in structures.bodies[:4]:
            b_idx = np.asarray(body, dtype=np.intp)
            b_idx = b_idx[b_idx < env_n]
            upper = (pos[b_idx, 1] > 6.0) & active[b_idx] & (disp_mag[b_idx] < 0.1)
            floating_upper_voxels += int(upper.sum())

    rubble_surfaces_final = len(getattr(getattr(game, "collision", None), "rubble_surfaces", []))
    st_end = bridge.public_state()
    avg_target_int = round(
        100.0 * sum(float(b["integrity"]) for b in st_end["buildings"][:4]) / len(targets), 2
    )
    vr = st_end.get("vector_rules") or {}

    bridge.close()

    sorted_ms = sorted(tick_ms)
    sorted_volumes = sorted(block_volumes_m3)
    sorted_cells = sorted(block_cells_m)
    def percentile(values, fraction):
        return round(values[min(len(values) - 1, int(fraction * (len(values) - 1)))], 3) if values else 0.0
    return {
        "variant_key": variant_key,
        "label": label,
        "target_buildings": target_ids,
        "cut_tick_ms": round(cut_tick_ms, 3),
        "avg_tick_ms": round(statistics.mean(tick_ms), 3),
        "p95_tick_ms": round(sorted_ms[int(0.95 * (len(sorted_ms) - 1))], 3),
        "max_tick_ms": round(sorted_ms[-1], 3),
        "peak_rigid_blocks": peak_blocks,
        "cut_tick_blocks": unclustered_blocks_spawned,
        "rigid_block_volume_m3": {
            "samples": len(sorted_volumes),
            "p50": percentile(sorted_volumes, 0.50),
            "p95": percentile(sorted_volumes, 0.95),
            "max": percentile(sorted_volumes, 1.0),
        },
        "rigid_block_cells_m": {
            "p50": percentile(sorted_cells, 0.50),
            "p95": percentile(sorted_cells, 0.95),
            "max": percentile(sorted_cells, 1.0),
        },
        "peak_debris_chunks": peak_chunks,
        "secondary_shatter_events": secondary_shatter_events,
        "collapsed_displaced_voxels": collapsed_voxels_displaced,
        "floating_upper_voxels": floating_upper_voxels,
        "rubble_surfaces_created": rubble_surfaces_final,
        "target_avg_integrity_pct": avg_target_int,
        "r25_rule_triggers": int(vr.get("total_triggers", 0)),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--variant", type=str, default=None)
    args = parser.parse_args()

    if args.variant:
        label = dict(VARIANTS)[args.variant]
        res = run_single_variant(args.variant, label)
        print("JSON_RESULT:" + json.dumps(res, ensure_ascii=False))
        return

    print("=== Vector Block & Structural Collapse Ablation Study (4 Shibuya Skyscrapers Ground-Cut) ===")
    results = []
    env = dict(os.environ)
    env["PYTHONHASHSEED"] = str(SEED)

    for key, label in VARIANTS:
        print(f"Running [{label}] ...", flush=True)
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--variant", key],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        json_line = next(line for line in proc.stdout.splitlines() if line.startswith("JSON_RESULT:"))
        res = json.loads(json_line[len("JSON_RESULT:"):])
        results.append(res)
        print(
            f"  -> cut_tick={res['cut_tick_ms']:.2f}ms | max={res['max_tick_ms']:.2f}ms | "
            f"avg={res['avg_tick_ms']:.2f}ms | peak_blocks={res['peak_rigid_blocks']} | "
            f"shatter={res['secondary_shatter_events']} | displaced={res['collapsed_displaced_voxels']} | "
            f"floating={res['floating_upper_voxels']} | rubble={res['rubble_surfaces_created']}"
        )

    out_dir = ROOT / "tmp" / "ablation"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "vector_block_ablation.json"
    out_path.write_text(json.dumps({"variants": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved JSON to: {out_path}")


if __name__ == "__main__":
    main()
