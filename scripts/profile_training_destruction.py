"""Two-hit stress profile for the standardized training targets."""

import argparse
import json
import statistics
import time
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

import web_bridge


def percentile(values, q):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * (len(ordered) - 1)))] if ordered else 0.0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--hits", type=int, default=2)
    args = parser.parse_args()

    bridge = web_bridge.ArenaBridge("skill_test_range")
    samples = []
    casts = []
    peak_blocks = 0
    peak_chunks = 0
    peak_body_cells = 0
    try:
        bridge.vector_frame(force_full=True, include_actors=False)
        for hit in range(args.hits):
            actor = bridge._duelist("ryomen_sukuna")
            command = {
                "type": "player_control",
                "actor_id": actor.identifier,
                "skill_key": "3",
                "active": True,
            }
            started = time.perf_counter()
            response = bridge.apply_command(command)
            casts.append({
                "hit": hit + 1,
                "response": response,
                "lock": bridge._test_range_lock(actor),
                "command_ms": round((time.perf_counter() - started) * 1000.0, 3),
            })
            for tick in range(180):
                t0 = time.perf_counter()
                bridge.advance(1.0 / 60.0)
                frame = bridge.vector_frame(include_actors=False)
                elapsed = (time.perf_counter() - t0) * 1000.0
                blocks = sum(len(chunk.blocks) for chunk in bridge.game.debris_chunks)
                chunks = len(bridge.game.debris_chunks)
                peak_blocks = max(peak_blocks, blocks)
                peak_chunks = max(peak_chunks, chunks)
                peak_body_cells = max(
                    peak_body_cells,
                    max((len(block.indices) for chunk in bridge.game.debris_chunks for block in chunk.blocks), default=0),
                )
                samples.append({
                    "hit": hit + 1,
                    "tick": tick,
                    "ms": elapsed,
                    "frame_bytes": len(frame),
                    "blocks": blocks,
                    "chunks": chunks,
                    "destroyed": int(bridge._vector_env_destroyed),
                })
        result = {
            "hits": casts,
            "peak_blocks": peak_blocks,
            "peak_chunks": peak_chunks,
            "peak_body_cells": peak_body_cells,
            "tick_ms": {
                "avg": round(statistics.mean(s["ms"] for s in samples), 3),
                "p95": round(percentile([s["ms"] for s in samples], 0.95), 3),
                "p99": round(percentile([s["ms"] for s in samples], 0.99), 3),
                "max": round(max(s["ms"] for s in samples), 3),
            },
            "slowest": sorted(samples, key=lambda s: s["ms"], reverse=True)[:12],
            "max_frame_bytes": max(s["frame_bytes"] for s in samples),
            "final_destroyed": int(bridge._vector_env_destroyed),
        }
        print("JSON_RESULT:" + json.dumps(result, ensure_ascii=False))
    finally:
        bridge.close()


if __name__ == "__main__":
    main()
