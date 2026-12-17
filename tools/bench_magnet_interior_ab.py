"""A/B (with vs without furniture) and room-count stress benchmark for MAGNET shop interior."""
from __future__ import annotations

import gc
import json
import math
import resource
import sys
import time
import tracemalloc
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

import boss_ai
import shibuya_ward_battle as ward
import ward_interiors
from web_bridge import ArenaBridge

DT = 1.0 / 60.0
QFRONT = ward_interiors.QFRONT_ID
MAGNET = ward_interiors.MAGNET_ID


def _controlled_physics(game, dt):
    game.combat_feel.step_projectiles(game, dt)
    for actor in game.roster.actors.values():
        if getattr(actor, "_player_controlled", False):
            boss_ai._step_vertical_physics(game, actor, dt)


def _stats(samples_ms: list[float]) -> dict:
    arr = np.asarray(samples_ms, dtype=np.float64)
    if not len(arr):
        return {"count": 0, "p95_ms": 0.0, "p99_ms": 0.0, "max_ms": 0.0}
    return {
        "count": int(len(arr)),
        "p95_ms": round(float(np.percentile(arr, 95)), 3),
        "p99_ms": round(float(np.percentile(arr, 99)), 3),
        "max_ms": round(float(arr.max()), 3),
    }


def _run_route(furniture_enabled: bool) -> dict:
    with patch.object(boss_ai, "step_all", _controlled_physics):
        t_init0 = time.perf_counter()
        bridge = ArenaBridge("shibuya_ward_2025", materials1024=True, furniture_enabled=furniture_enabled)
        init_ms = (time.perf_counter() - t_init0) * 1000.0
        try:
            player = bridge._duelist("gojo_satoru")
            stream = bridge._ward_streamer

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

            def go_timed(x, z, bucket: list[float], tol=0.7, max_ticks=720):
                for _ in range(max_ticks):
                    dx, dz = x - player.anchor[0], z - player.anchor[1]
                    if math.hypot(dx, dz) <= tol:
                        return
                    step_timed(math.atan2(-dx, -dz), bucket)

            cmd(yaw=0.0, pitch=0.0)
            bridge.advance(DT)

            # 1. First entry: street -> MAGNET west door -> around cover -> south exit
            first_entry_ms: list[float] = []
            for wx, wz in [(18.0, -27.0), (28.0, -27.0), (29.8, -30.2), (36.8, -30.2), (36.8, -17.5), (33.6, -15.0), (33.6, -7.0)]:
                go_timed(wx, wz, first_entry_ms, tol=0.75)

            # 2. First destruction: walk to west entry, cast real Red at center-display-counter
            first_destr_ms: list[float] = []
            for wx, wz in [(33.6, -15.0), (36.8, -17.5), (36.8, -30.2), (29.8, -30.2), (28.2, -26.8)]:
                go_timed(wx, wz, [], tol=0.75)
            bridge.apply_live_command({"type": "walk_stop", "actor_id": player.identifier})
            t0 = time.perf_counter()
            cmd(yaw=-math.pi * 0.5, pitch=-0.22, skill_key="2")
            bridge.advance(DT)
            first_destr_ms.append((time.perf_counter() - t0) * 1000.0)
            for _ in range(179):
                t0 = time.perf_counter()
                bridge.advance(DT)
                first_destr_ms.append((time.perf_counter() - t0) * 1000.0)

            # 3. Cross-zone unload: exit west door and run north across chunk seam to (20, -270)
            cross_zone_ms: list[float] = []
            for wx, wz in [(18.0, -27.0), (18.0, -90.0), (20.0, -180.0), (20.0, -270.0)]:
                go_timed(wx, wz, cross_zone_ms, tol=2.0)

            # 4. Revisit: return to MAGNET shop and walk through center area
            revisit_ms: list[float] = []
            for wx, wz in [(20.0, -180.0), (18.0, -90.0), (18.0, -27.0), (28.2, -26.8), (34.5, -26.8)]:
                go_timed(wx, wz, revisit_ms, tol=1.2)

            return {
                "furniture_enabled": furniture_enabled,
                "init_ms": round(init_ms, 2),
                "active_rooms_at_end": len(stream.active_room_ids),
                "active_furniture_at_end": len(stream.active_furniture_ids),
                "used_voxels_at_end": int(stream.used_voxels),
                "first_entry": _stats(first_entry_ms),
                "first_destruction": _stats(first_destr_ms),
                "cross_zone": _stats(cross_zone_ms),
                "revisit": _stats(revisit_ms),
            }
        finally:
            bridge.close()


def _run_stress_scaling() -> list[dict]:
    pack = ward.ShibuyaWardPack.load()
    base_reg = ward_interiors.default_registry()
    rows = []
    for total_rooms in (2, 50, 200, 1000):
        gc.collect()
        tracemalloc.start()
        reg = ward_interiors.InteriorRoomRegistry()
        for bid in (QFRONT, MAGNET):
            reg.register_profile(base_reg.get(bid).profile)
        for idx in range(total_rooms - 2):
            reg.register_profile({
                "building_id": f"synthetic-far-room:{idx:04d}",
                "is_surveyed_interior": False,
                "seed": 20000 + idx,
                "cell": ward_interiors.CELL,
                "preload_radius_m": 85.0,
                "portals": [],
                "walk_lanes": [],
                "furniture": [
                    {"id": "counter-a", "kind": "counter", "x": 600.0 + idx * 10.0, "z": -600.0, "width_cells": 6}
                ],
            })
        s = ward.ShibuyaWardStreamer(pack, interior_registry=reg)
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
            "total_rooms": total_rooms,
            "active_rooms": len(s.active_room_ids),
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
    out = {
        "ab_backend": {
            "with_furniture": _run_route(True),
            "without_furniture": _run_route(False),
        },
        "stress_scaling": _run_stress_scaling(),
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
