#!/usr/bin/env python3
"""Reproducible single-component ablation study for rooftop building destruction.

Usage:
    PYTHONPATH=engine python3 scripts/ablation_rooftop_destruction.py

Isolates one architectural fix at a time on identical scene (shibuya_crossing),
target skyscraper (B0), blast parameters (rooftop center, r=28.0m, strength=2.6),
and duration (90 ticks @ 30 Hz = 3.0s).
"""
from __future__ import annotations

import os
import sys
import time
from dataclasses import dataclass

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE_DIR = os.path.join(ROOT, "engine")
if ENGINE_DIR not in sys.path:
    sys.path.insert(0, ENGINE_DIR)

import scene_destruction as sd
import web_bridge

SCENE_ID = "shibuya_crossing"
BLAST_RADIUS = 28.0
BLAST_STRENGTH = 2.6
SIM_TICKS = 90
DT = 1.0 / 30.0


@dataclass(frozen=True)
class Variant:
    name: str
    altitude_gate: bool
    graded_fracture: bool
    glass_radius_scale: float


VARIANTS = (
    Variant("Full Fix (Ours)", True, True, 1.16),
    Variant("w/o 3D Altitude Terrain Gate", False, True, 1.16),
    Variant("w/o Epicenter-Graded Fracture", True, False, 1.16),
    Variant("w/o Glass Radius Cap (1.38x)", True, True, 1.38),
    Variant("Original Baseline (All OFF)", False, False, 1.38),
)


def run_variant(variant: Variant) -> dict:
    orig_gate = sd.ENABLE_ALTITUDE_TERRAIN_GATE
    orig_graded = sd.ENABLE_GRADED_FRACTURE
    orig_glass = sd.MATERIAL_PROFILES["glass"]["radius_scale"]

    sd.ENABLE_ALTITUDE_TERRAIN_GATE = variant.altitude_gate
    sd.ENABLE_GRADED_FRACTURE = variant.graded_fracture
    sd.MATERIAL_PROFILES["glass"]["radius_scale"] = variant.glass_radius_scale

    bridge = web_bridge.ArenaBridge(scene_id=SCENE_ID)
    try:
        game = bridge.game
        box, ids = bridge._building_geometry[0]
        roof_center = np.array([box.x, box.height, box.z], dtype=np.float32)

        # Prime full VEC1 frame so subsequent ticks measure pure delta bandwidth
        bridge.vector_frame(force_full=True)

        t0 = time.perf_counter()
        hits = sd.destroy(game, "blast", roof_center, BLAST_RADIUS, strength=BLAST_STRENGTH)
        blast_ms = (time.perf_counter() - t0) * 1000.0

        # Snapshot immediately after detonation (tick 0)
        ground_fn = sd._ground_height_fn(game)
        crater_depth = float(ground_fn(box.x, box.z))
        crater_count = len(game.collision.terrain_craters)
        active_blocks_t0 = sum(len(ch.blocks) for ch in game.debris_chunks)
        evicted_t0 = len(game._settled_debris)

        # Measure epicenter vs rim fragment size right after detonation (from blast blocks)
        blast_blocks = [
            b for ch in game.debris_chunks if ch.mode == "blast" for b in ch.blocks
        ]
        if blast_blocks:
            dists = [float(np.linalg.norm(b.centroid - roof_center)) for b in blast_blocks]
            med = float(np.median(dists))
            core_sizes = [len(b.indices) for b, d in zip(blast_blocks, dists) if d <= med]
            rim_sizes = [len(b.indices) for b, d in zip(blast_blocks, dists) if d > med]
            core_avg = float(np.mean(core_sizes)) if core_sizes else 0.0
            rim_avg = float(np.mean(rim_sizes)) if rim_sizes else 0.0
        else:
            core_avg, rim_avg = 0.0, 0.0

        # Run 90 physics ticks (3.0s) and measure tick latency + VEC1 delta bandwidth
        tick_latencies_ms = []
        delta_bytes = 0
        peak_active_blocks = active_blocks_t0
        for _ in range(SIM_TICKS):
            ts = time.perf_counter()
            sd.update(game, DT)
            tick_latencies_ms.append((time.perf_counter() - ts) * 1000.0)
            peak_active_blocks = max(
                peak_active_blocks, sum(len(ch.blocks) for ch in game.debris_chunks)
            )
            delta_bytes += len(bridge.vector_frame(force_full=False, include_actors=False))

        # Final structural integrity of lower + middle tower (below 66% height)
        pts0 = game.rasterizer.positions[ids]
        claimed = game._destruction_claimed[ids]
        lower_mid_mask = pts0[:, 1] < box.height * 0.66
        lower_mid_total = int(lower_mid_mask.sum())
        lower_mid_intact = int((lower_mid_mask & ~claimed).sum())
        lower_mid_pct = (100.0 * lower_mid_intact / max(1, lower_mid_total))
        lowest_damaged_y = float(pts0[claimed, 1].min()) if claimed.any() else float(box.height)

        sim_seconds = SIM_TICKS * DT
        return {
            "variant": variant.name,
            "blast_ms": blast_ms,
            "avg_ms": float(np.mean(tick_latencies_ms)),
            "p95_ms": float(np.percentile(tick_latencies_ms, 95)),
            "bw_kbps": (delta_bytes / 1024.0) / sim_seconds,
            "hits": int(hits),
            "crater_depth": crater_depth,
            "crater_count": crater_count,
            "lower_mid_pct": lower_mid_pct,
            "lowest_damaged_y": lowest_damaged_y,
            "peak_blocks": int(peak_active_blocks),
            "evicted_t0": int(evicted_t0),
            "core_avg": core_avg,
            "rim_avg": rim_avg,
        }
    finally:
        bridge.close()
        sd.ENABLE_ALTITUDE_TERRAIN_GATE = orig_gate
        sd.ENABLE_GRADED_FRACTURE = orig_graded
        sd.MATERIAL_PROFILES["glass"]["radius_scale"] = orig_glass


def main():
    results = [run_variant(v) for v in VARIANTS]
    print(
        f"Scenario: {SCENE_ID} | Target: Skyscraper B0 (h=72.2m) | "
        f"Rooftop Blast r={BLAST_RADIUS}m, s={BLAST_STRENGTH} | {SIM_TICKS} ticks (3.0s @ 30Hz)\n"
    )
    header = (
        "| Variant | Avg / P95 Tick (ms) | VEC1 Delta (KB/s) | Crater (m) | "
        "Lower+Mid Intact | Lowest Hit Y | Peak Blk / Evicted@t0 | Core -> Rim Avg Vox |"
    )
    sep = "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |"
    print(header)
    print(sep)
    for r in results:
        grad = (
            f"{r['core_avg']:.2f} -> {r['rim_avg']:.2f}"
            if r["core_avg"] > 0
            else "EVICTED (0)"
        )
        print(
            f"| {r['variant']} | {r['avg_ms']:.3f} / {r['p95_ms']:.3f} | "
            f"{r['bw_kbps']:.1f} | {r['crater_depth']:.2f} | "
            f"{r['lower_mid_pct']:.1f}% | {r['lowest_damaged_y']:.1f}m | "
            f"{r['peak_blocks']} / {r['evicted_t0']} | {grad} |"
        )


if __name__ == "__main__":
    main()
