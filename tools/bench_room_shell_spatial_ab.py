"""Isolated cold/warm A/B benchmark for VW-090 visited room-shell spatial index & LRU eviction.

Note: Measures headless Python CPU query latency, RSS, cache entries, candidate counts,
and serialized VEC1 frame header flags/bytes. NOT live browser WebGL2 GPU FPS.
"""
from __future__ import annotations

import argparse
import json
import math
import resource
import struct
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ENGINE_DIR = REPO_ROOT / "engine"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))


def _pct(vals: list[float], p: float) -> float:
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, math.ceil((p / 100.0) * len(s)) - 1))
    return round(float(s[idx]), 4)


def _stats(vals: list[float]) -> dict[str, float]:
    return {
        "p50": _pct(vals, 50),
        "p95": _pct(vals, 95),
        "p99": _pct(vals, 99),
        "max": round(float(max(vals)), 4),
    }


def _populate_and_measure(n_visited: int, enabled: bool, cache_limit: int, iters: int) -> dict:
    import shibuya_ward_battle as ward
    import ward_interiors
    from web_bridge import ArenaBridge

    t_setup0 = time.perf_counter()
    pack = ward.ShibuyaWardPack(
        ward.DEFAULT_PACK_DIR,
        shell_spatial_index=enabled,
        closed_shell_cache_limit=cache_limit,
    )
    base_reg = ward_interiors.default_registry()
    reg = ward_interiors.InteriorRoomRegistry()
    for bid in (ward_interiors.QFRONT_ID, ward_interiors.MAGNET_ID):
        reg.register_profile(base_reg.get(bid).profile)

    added = 0
    pack.interior_registry = reg
    for ckey, ch in sorted(pack.raw_chunks.items()):
        if ckey == "0,0":
            continue
        for rec in ch.get("b", ()):
            if added >= n_visited:
                break
            bid = rec["id"]
            if bid in reg:
                continue
            x, z = float(rec["x"]), float(rec["z"])
            if math.hypot(x, z) < 220.0:
                continue
            reg.register_profile({
                "building_id": bid,
                "seed": 900000 + added,
                "cell": ward_interiors.CELL,
                "preload_radius_m": 85.0,
                "portals": [{"id": "p0", "bounds_xz": [x - 1.0, x + 1.0, z - 1.0, z + 1.0], "clear_height": 3.0}],
                "walk_lanes": [],
                "furniture": [],
                "is_surveyed_interior": False,
            })
            pack._compile_ward_building(rec, ckey)
            added += 1
        if added >= n_visited:
            break

    stream = ward.ShibuyaWardStreamer(pack, interior_registry=reg)
    (_, _), keys = stream.compute_desired_battle_keys(-10.0, -24.0)
    stream.build_active_arrays(keys, -10.0, -24.0)
    occ = [(-10.0, -24.0), (33.6, -26.0)]
    setup_ms = (time.perf_counter() - t_setup0) * 1000.0

    # Cold measurement (first call after build_active_arrays)
    t0 = time.perf_counter()
    trans_cold_res = stream.interior_transition_needed(-10.0, -24.0, occupied_points=occ)
    trans_cold_ms = (time.perf_counter() - t0) * 1000.0
    t1 = time.perf_counter()
    occ_cold_res = pack.occupied_interiors(occ)
    occ_cold_ms = (time.perf_counter() - t1) * 1000.0

    # Warm loop
    trans_warm: list[float] = []
    occ_warm: list[float] = []
    for _ in range(iters):
        t0 = time.perf_counter()
        stream.interior_transition_needed(-10.0, -24.0, occupied_points=occ)
        trans_warm.append((time.perf_counter() - t0) * 1000.0)
        t1 = time.perf_counter()
        pack.occupied_interiors(occ)
        occ_warm.append((time.perf_counter() - t1) * 1000.0)

    rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0

    # Real VEC1 full-frame check via ArenaBridge (separate from query timing)
    token = ward.WARD_SHELL_SPATIAL_INDEX.set(enabled)
    vec1_info = {}
    try:
        bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
        try:
            vec = bridge.vector_frame(include_actors=False)
            magic = vec[:4].decode("ascii", errors="replace") if len(vec) >= 4 else ""
            flags = int(struct.unpack_from("<I", vec, 4)[0]) if len(vec) >= 8 else -1
            vec1_info = {"magic": magic, "flags": flags, "bytes": len(vec)}
        finally:
            bridge.close()
    finally:
        ward.WARD_SHELL_SPATIAL_INDEX.reset(token)

    return {
        "n_visited": added,
        "enabled": enabled,
        "cache_limit": cache_limit,
        "setup_ms": round(setup_ms, 2),
        "active_rooms": len(stream.active_room_ids),
        "active_furniture": len(stream.active_furniture_ids),
        "heavy_closed_shells": len(pack._closed_interior_shells),
        "meta_index_entries": len(pack._interior_shell_index),
        "evictions": pack.closed_shell_evictions,
        "reloads": pack.closed_shell_reloads,
        "transition_candidates": stream.last_transition_candidates,
        "occupied_candidates": pack.last_occupied_candidates,
        "transition_cold_ms": round(trans_cold_ms, 4),
        "occupied_cold_ms": round(occ_cold_ms, 4),
        "transition_warm_ms": _stats(trans_warm),
        "occupied_warm_ms": _stats(occ_warm),
        "transition_result": bool(trans_cold_res),
        "occupied_count": len(occ_cold_res),
        "rss_mb": round(rss_mb, 2),
        "vec1": vec1_info,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--single", action="store_true")
    parser.add_argument("--n", type=int, default=100)
    parser.add_argument("--enabled", type=int, default=0)
    parser.add_argument("--cache-limit", type=int, default=64)
    parser.add_argument("--iters", type=int, default=60)
    parser.add_argument("--counts", type=str, default="100,1000,10000")
    args = parser.parse_args()

    if args.single:
        res = _populate_and_measure(args.n, bool(args.enabled), args.cache_limit, args.iters)
        print(json.dumps(res, ensure_ascii=False))
        return

    counts = [int(x.strip()) for x in args.counts.split(",") if x.strip()]
    results = []
    for n in counts:
        for enabled in (0, 1):
            proc = subprocess.run(
                [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    "--single",
                    "--n",
                    str(n),
                    "--enabled",
                    str(enabled),
                    "--cache-limit",
                    str(args.cache_limit),
                    "--iters",
                    str(args.iters),
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                check=True,
            )
            line = [ln for ln in proc.stdout.strip().splitlines() if ln.strip()][-1]
            row = json.loads(line)
            results.append(row)
            print(json.dumps(row, ensure_ascii=False))
    # Print compact summary table
    print("\nSUMMARY:")
    for r in results:
        tw = r["transition_warm_ms"]
        ow = r["occupied_warm_ms"]
        print(
            f"n={r['n_visited']:5d} on={int(r['enabled'])} "
            f"heavy={r['heavy_closed_shells']:5d} meta={r['meta_index_entries']:5d} evict={r['evictions']:5d} "
            f"cand=({r['transition_candidates']}/{r['occupied_candidates']}) "
            f"trans_cold={r['transition_cold_ms']:.3f} trans_p50/p95/p99/max={tw['p50']:.3f}/{tw['p95']:.3f}/{tw['p99']:.3f}/{tw['max']:.3f}ms "
            f"occ_cold={r['occupied_cold_ms']:.3f} occ_p50/p95/p99/max={ow['p50']:.3f}/{ow['p95']:.3f}/{ow['p99']:.3f}/{ow['max']:.3f}ms "
            f"rss={r['rss_mb']:.1f}MB vec1={r['vec1']['magic']}/flags={r['vec1']['flags']}/bytes={r['vec1']['bytes']}"
        )


if __name__ == "__main__":
    main()
