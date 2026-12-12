"""Run from engine/ on either revision with python benchmark_shrine_200m.py --runs 5."""
import argparse
import hashlib
import json
import time

import numpy as np

import debris_batch
import scene_destruction as sd
from web_bridge import ArenaBridge


def run(*, vec1=False):
    start = time.perf_counter_ns()
    bridge = ArenaBridge("tokyo_10km")
    try:
        load_ms = (time.perf_counter_ns() - start) / 1e6
        game = bridge.game
        actor = bridge._duelist("ryomen_sukuna")
        actor.anchor, actor.base_y = (0., -4.), 0.
        if not bridge.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})["ok"]:
            raise RuntimeError("Shrine cast failed")
        n = bridge._vector_env_count
        raster = game.rasterizer
        initial = raster.active[:n].copy()
        if vec1:
            bridge.vector_frame(force_full=True, include_actors=False)
        pulses, frames, packets = [], [], []
        for _ in range(5):
            game.elapsed += .65
            start = time.perf_counter_ns()
            game.domain_manager.update(game, .65)
            pulses.append((time.perf_counter_ns() - start) / 1e6)
            for _ in range(20):
                start = time.perf_counter_ns()
                sd.update(game, 1 / 60)
                frames.append((time.perf_counter_ns() - start) / 1e6)
                if vec1:
                    start = time.perf_counter_ns()
                    bridge.vector_frame(include_actors=False)
                    packets.append((time.perf_counter_ns() - start) / 1e6)
        if getattr(game, "_pending_collapse_queue", None):
            raise RuntimeError("Pending work after the benchmark")
        gone = initial & ~raster.active[:n]
        moved = initial & (np.linalg.norm(raster.offsets[:n], axis=1) > .025)
        combined = np.array(frames)
        combined[::20] += pulses
        stream = {}
        if vec1:
            service = combined + packets
            stream = dict(
                vec_ms=sum(packets), vec_median_ms=float(np.median(packets)),
                service_ms=float(service.sum()), service_p95_ms=float(np.percentile(service, 95)),
                service_median_ms=float(np.median(service)), service_max_ms=float(service.max()),
                over_service=int((service >= 1000 / 60).sum()),
                over_pulse=int((service[::20] >= 1000 / 60).sum()),
                pulse_steps=service[::20].tolist(),
            )
        return dict(
            **stream,
            load_ms=load_ms,            numba=debris_batch.READY,
            over_budget=int((combined >= 1000 / 60).sum()),
            worst_step_ms=float(combined.max()),
            physics_median_ms=float(np.median(frames)),
            pulses_ms=sum(pulses), physics_ms=sum(frames),
            total_ms=sum(pulses) + sum(frames), physics_p95_ms=float(np.percentile(frames, 95)),
            physics_max_ms=max(frames), peak_combined_ms=max(a + b for a, b in zip(pulses, frames[::20])),
            moved_or_gone=int((gone | moved).sum()),
            claimed=hashlib.sha256(game._destruction_claimed[:n]).hexdigest(),
            gone=hashlib.sha256(gone).hexdigest(),
            delay_steps=int(getattr(game, "_max_collapse_delay_frames", 0)),
        )
    finally:
        bridge.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--sync", action="store_true")
    parser.add_argument("--vec1", action="store_true",
                        help="Measure environment deltas after an untimed initial full packet")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    if args.sync:
        sd.COLLAPSE_QUEUE_SYNC_THRESHOLD = float("inf")
    start = time.perf_counter()
    ready = debris_batch.warmup()
    print(json.dumps({"numba": ready, "warmup_ms": (time.perf_counter() - start) * 1000}))
    rows = []
    for _ in range(args.runs):
        rows.append(run(vec1=args.vec1))
        print(json.dumps(rows[-1]), flush=True)
    print(json.dumps({"median": {k: float(np.median([r[k] for r in rows]))
                                 for k in rows[0] if k.endswith("_ms")}}))
