"""3-round same-machine/same-route A/B benchmark (Baseline defaultdict vs PackedSpatialCells)
plus registry scaling with synthetic room templates linked to real outer-Ward footprints.
"""
from __future__ import annotations

import gc
import json
import math
import resource
import sys
import time
import tracemalloc
from collections import defaultdict
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

import boss_ai
import shibuya_ward_battle as ward
import ward_interiors
import web_bridge
from web_bridge import ArenaBridge

DT = 1.0 / 60.0
QFRONT = ward_interiors.QFRONT_ID
MAGNET = ward_interiors.MAGNET_ID
ARCADE = ward_interiors.KOEN_DORI_ARCADE_ID


def _controlled_physics(game, dt):
    game.combat_feel.step_projectiles(game, dt)
    for actor in game.roster.actors.values():
        if getattr(actor, "_player_controlled", False):
            boss_ai._step_vertical_physics(game, actor, dt)


def _stats(samples_ms: list[float]) -> dict:
    arr = np.asarray(samples_ms, dtype=np.float64)
    if not len(arr):
        return {"count": 0, "p95_ms": 0.0, "p99_ms": 0.0, "max_ms": 0.0, "gt_16_7ms": 0, "gt_33_3ms": 0}
    return {
        "count": int(len(arr)),
        "p95_ms": round(float(np.percentile(arr, 95)), 3),
        "p99_ms": round(float(np.percentile(arr, 99)), 3),
        "max_ms": round(float(arr.max()), 3),
        "gt_16_7ms": int((arr > 16.7).sum()),
        "gt_33_3ms": int((arr > 33.3).sum()),
    }


class LegacySpatialCells(defaultdict):
    """Old dict/list index behind the same rebuild entry point as the packed index."""

    def __init__(self):
        super().__init__(list)

    def build_from_xyz(self, xyz: np.ndarray):
        self.clear()
        for i, key in enumerate(zip(*[axis.tolist() for axis in xyz.T])):
            self[key].append(i)


def _run_one_round(*, use_packed: bool) -> dict:
    index_backend = nullcontext() if use_packed else patch.object(web_bridge, "PackedSpatialCells", LegacySpatialCells)
    with patch.object(boss_ai, "step_all", _controlled_physics), index_backend:
        bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
        try:
            player = bridge._duelist("gojo_satoru")

            def cmd(**fields):
                bridge.apply_live_command({
                    "type": "player_control",
                    "actor_id": player.identifier,
                    "active": True,
                    "view": "first_person",
                    **fields,
                })

            def step_timed(yaw, bucket: list[float]):
                t0 = time.perf_counter()
                cmd(yaw=yaw, pitch=0.0, forward=1, continuous_walk=True, shift_held=False)
                bridge._fresh_walk_received = True
                bridge.advance(DT)
                bucket.append((time.perf_counter() - t0) * 1000.0)

            def go_timed(x, z, bucket: list[float], tol=1.0, max_ticks=720):
                for _ in range(max_ticks):
                    dx, dz = x - player.anchor[0], z - player.anchor[1]
                    if math.hypot(dx, dz) <= tol:
                        return
                    step_timed(math.atan2(-dx, -dz), bucket)

            cmd(yaw=0.0, pitch=0.0)
            bridge.advance(DT)

            # 1. Cold approach from (33.6, 49.0) normal W across 85m threshold + street entry
            player.anchor = (33.6, 130.0)
            bridge._sync_ward_streamer()
            player.anchor = (33.6, 49.0)
            player.base_y = 0.0
            bridge._sync_ward_streamer()
            cold_entry_ms: list[float] = []
            for _ in range(30):
                step_timed(0.0, cold_entry_ms)

            # 2. First destruction: position at MAGNET west entry, cast real Red at center-display-counter
            player.anchor = (28.2, -26.8)
            player.base_y = 0.0
            bridge._sync_ward_streamer()
            bridge.apply_live_command({"type": "walk_stop", "actor_id": player.identifier})
            first_destr_ms: list[float] = []
            t0 = time.perf_counter()
            cmd(yaw=-math.pi * 0.5, pitch=-0.22, skill_key="2")
            bridge.advance(DT)
            first_destr_ms.append((time.perf_counter() - t0) * 1000.0)
            for _ in range(179):
                t0 = time.perf_counter()
                bridge.advance(DT)
                first_destr_ms.append((time.perf_counter() - t0) * 1000.0)

            # 3. Cross-zone unload north to (20, -270)
            cross_zone_ms: list[float] = []
            for wx, wz in [(18.0, -27.0), (18.0, -90.0), (20.0, -180.0), (20.0, -270.0)]:
                go_timed(wx, wz, cross_zone_ms, tol=2.0)

            # 4. Warm revisit back to MAGNET and through cleared counter lane
            revisit_ms: list[float] = []
            for wx, wz in [(20.0, -180.0), (18.0, -90.0), (18.0, -27.0), (28.2, -26.8), (34.5, -26.8)]:
                go_timed(wx, wz, revisit_ms, tol=1.2)

            return {
                "cold_entry": cold_entry_ms,
                "first_destruction": first_destr_ms,
                "cross_zone": cross_zone_ms,
                "warm_revisit": revisit_ms,
            }
        finally:
            bridge.close()


def _aggregate_3_rounds(*, use_packed: bool, rounds: int = 3) -> dict:
    merged = {k: [] for k in ("cold_entry", "first_destruction", "cross_zone", "warm_revisit")}
    per_round_max = {k: [] for k in merged}
    for _ in range(rounds):
        r = _run_one_round(use_packed=use_packed)
        for k, vals in r.items():
            merged[k].extend(vals)
            per_round_max[k].append(round(max(vals), 2) if vals else 0.0)
    return {
        k: {**_stats(vals), "per_round_max_ms": per_round_max[k]}
        for k, vals in merged.items()
    }


def _collect_real_outer_buildings(pack: ward.ShibuyaWardPack, limit: int = 250) -> list[dict]:
    """Select real PLATEAU buildings from outer Ward chunks (>160m from Scramble) for real mountable rooms."""
    out = []
    seen = {QFRONT, MAGNET, ARCADE}
    for ck, ch in sorted(pack.raw_chunks.items()):
        if ck == "0,0":
            continue
        for rec in ch.get("b", ()):
            bid = rec["id"]
            if bid in seen:
                continue
            cx, cz = float(rec["x"]), float(rec["z"])
            if math.hypot(cx - 24.0, cz + 27.0) < 160.0:
                continue
            if float(rec["l"]) >= 12.0 and float(rec["w"]) >= 10.0 and float(rec["h"]) >= 8.0:
                seen.add(bid)
                out.append({
                    "building_id": bid,
                    "chunk_key": ck,
                    "is_surveyed_interior": False,
                    "seed": 50000 + len(out),
                    "cell": ward_interiors.CELL,
                    "preload_radius_m": 85.0,
                    "portals": [],
                    "walk_lanes": [],
                    "furniture": [
                        {"id": "counter-a", "kind": "counter", "x": round(cx, 1), "z": round(cz, 1), "width_cells": 4}
                    ],
                })
                if len(out) >= limit:
                    return out
    return out


def _run_real_outer_room_scaling() -> list[dict]:
    pack = ward.ShibuyaWardPack.load()
    base_reg = ward_interiors.default_registry()
    outer_profiles = _collect_real_outer_buildings(pack, limit=250)
    rows = []
    for total_rooms in (3, 25, 100, 250):
        gc.collect()
        tracemalloc.start()
        reg = ward_interiors.InteriorRoomRegistry()
        for bid in (QFRONT, MAGNET, ARCADE):
            reg.register_profile(base_reg.get(bid).profile)
        for prof in outer_profiles[: max(0, total_rooms - 3)]:
            reg.register_profile(prof)
        # The pack compiles shells and the streamer attaches rooms from the same registry.
        trial_pack = ward.ShibuyaWardPack.load()
        trial_pack.interior_registry = reg
        s = ward.ShibuyaWardStreamer(trial_pack)
        (cx, cz), keys = s.compute_desired_battle_keys(24.0, -27.0)
        s.update_visual_window(cx, cz)
        build_ms = []
        for _ in range(15):
            t0 = time.perf_counter()
            s.build_active_arrays(keys, 24.0, -27.0)
            build_ms.append((time.perf_counter() - t0) * 1000.0)
        cur_b, peak_b = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
        rows.append({
            "total_registered_room_templates": total_rooms,
            "active_rooms_nearby": len(s.active_room_ids),
            "active_furniture": len(s.active_furniture_ids),
            "active_parts": len(s.active_parts),
            "used_voxels": int(s.used_voxels),
            "compiled_cache_entries": reg.compiled_cache_size,
            "build_active_arrays": _stats(build_ms),
            "tracemalloc_cur_kb": round(cur_b / 1024.0, 1),
            "tracemalloc_peak_kb": round(peak_b / 1024.0, 1),
            "rss_mb": round(rss_mb, 1),
        })
    return rows


def main():
    report = {
        "backend_3_round_ab": {
            "baseline_defaultdict": _aggregate_3_rounds(use_packed=False, rounds=3),
            "optimized_packed_cells": _aggregate_3_rounds(use_packed=True, rounds=3),
        },
        "real_outer_room_scaling": _run_real_outer_room_scaling(),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
