"""Reproducible backend microbench; not end-to-end frame time.

Run with the engine under test on PYTHONPATH, e.g. from repository root:
    PYTHONPATH=engine python scripts/bench_macro_collision.py
"""
import math
import os
import statistics
import time
import tracemalloc
from unittest.mock import patch

import web_bridge
import world_game


def measure(label, call, repeats=120, batch=1):
    samples = []
    for i in range(repeats):
        start = time.perf_counter_ns()
        for _ in range(batch):
            call(i)
        samples.append((time.perf_counter_ns() - start) / batch / 1000)
    p95 = sorted(samples)[math.ceil(.95 * repeats) - 1]
    print(f"{label} µs: p50={statistics.median(samples):.2f} "
          f"p95={p95:.2f} max={max(samples):.2f}")


def bench(bridge):
    actor = bridge._duelist("gojo_satoru")
    actor._player_controlled = True
    actor.anchor, actor.base_y = (0., -2047.), 0.
    bridge.public_state()
    stream = bridge._macro_streamer
    collision = bridge.game.collision
    print("buildings", len(stream.manifest["buildings"]),
          "base", len(collision._base_colliders),
          "mounted", len(collision.colliders) - len(collision._base_colliders))
    measure("stationary sync", lambda _: bridge._sync_macro_streamer(), 200, 50)
    measure("stationary publish check", lambda _: stream.consume_visual(), 200, 50)

    created = 0
    init = world_game.BoxCollider.__init__

    def count(box, *a, **kw):
        nonlocal created
        created += 1
        init(box, *a, **kw)

    def seam(i):
        actor.anchor = (0., -2049. if i % 2 == 0 else -2047.)
        bridge._sync_macro_streamer()

    with patch.object(world_game.BoxCollider, "__init__", count):
        measure("120 seam crossings", seam)
    print("constructed boxes", created)

    def sweep(_):
        return bridge._player_sweep(actor).resolve((-80., -2038.), (-80., -2058.))

    assert sweep(0) == ((-80., -2058.), False)
    measure("20m open sweep", sweep)

    if getattr(collision, "_district_index", None) is not None:
        cls = type(collision._district_index)
        base = collision._base_colliders
        measure("index build and disposal", lambda _: cls(base, stream), 20)
        tracemalloc.start()
        index = cls(base, stream)
        print("indexed bins", len(index.rows), "index bytes", tracemalloc.get_traced_memory()[0])
        tracemalloc.stop()


if __name__ == "__main__":
    with patch.dict(os.environ, VECTOR_TOKYO_SURVEY=""):
        bridge = web_bridge.ArenaBridge("tokyo_10km")
        try:
            bench(bridge)
        finally:
            bridge.close()
