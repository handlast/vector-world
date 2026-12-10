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
import scene_destruction


def percentile(values, q):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * (len(ordered) - 1)))] if ordered else 0.0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--hits", type=int, default=2)
    parser.add_argument("--ticks", type=int, default=180)
    parser.add_argument("--actor-preset", default="ryomen_sukuna")
    parser.add_argument("--skill-key", default="3")
    parser.add_argument("--yaw", type=float, default=0.0)
    parser.add_argument("--pitch", type=float, default=0.0)
    parser.add_argument("--forward", type=float, default=0.0)
    parser.add_argument("--strafe", type=float, default=0.0)
    parser.add_argument("--erase-radius", type=float, default=0.0)
    parser.add_argument("--output", type=Path)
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
            actor = bridge._duelist(args.actor_preset)
            before_destroyed = int(bridge._vector_env_destroyed)
            before_pos = list(actor.anchor)
            initial_lock = bridge._test_range_lock(actor, args.yaw, args.pitch)
            hole = None
            if args.erase_radius > 0.0 and initial_lock is not None:
                removed = scene_destruction.destroy(
                    bridge.game,
                    "erase",
                    initial_lock["vector_center"],
                    args.erase_radius,
                    strength=0.75,
                    deform_ground=False,
                    check_collapse=False,
                )
                hole = {
                    "erase_center": initial_lock["vector_center"],
                    "removed": int(removed),
                    "before": initial_lock,
                    "after": bridge._test_range_lock(actor, args.yaw, args.pitch),
                }
            command = {
                "type": "player_control",
                "actor_id": actor.identifier,
                "skill_key": args.skill_key,
                "view": "first_person",
                "yaw": args.yaw,
                "pitch": args.pitch,
                "forward": args.forward,
                "strafe": args.strafe,
                "active": True,
            }
            started = time.perf_counter()
            response = bridge.apply_command(command)
            after_pos = list(actor.anchor)
            lock_after = bridge._test_range_lock(actor)
            projectiles_after = bridge._serialize_projectiles()
            shot_ids = list(response.get("skill_result", {}).get("projectile_ids", []))
            shot_frames = []
            casts.append({
                "hit": hit + 1,
                "response": response,
                "lock": bridge._test_range_lock(actor),
                "before_pos": before_pos,
                "hole": hole,
                "after_pos": after_pos,
                "before_destroyed": before_destroyed,
                "projectiles_after": projectiles_after,
                "command_ms": round((time.perf_counter() - started) * 1000.0, 3),
            })
            for tick in range(args.ticks):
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
                for shot in bridge._serialize_projectiles():
                    if shot["id"] in shot_ids:
                        shot_frames.append({"tick": tick, **shot})
            casts[-1].update({
                "lock_after": lock_after,
                "projectile_events": [
                    event for event in bridge.game.combat_feel.projectile_events
                    if event["projectile"] in shot_ids
                ],
                "projectile_frames": shot_frames[:3] + shot_frames[-3:] if len(shot_frames) > 6 else shot_frames,
                "after_destroyed": int(bridge._vector_env_destroyed),
            })
        result = {
            "config": {
                "actor_preset": args.actor_preset,
                "skill_key": args.skill_key,
                "yaw": args.yaw,
                "pitch": args.pitch,
                "forward": args.forward,
                "strafe": args.strafe,
                "erase_radius": args.erase_radius,
                "ticks": args.ticks,
            },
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
        serialized = json.dumps(result, ensure_ascii=False)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(serialized + "\n", encoding="utf-8")
        print("JSON_RESULT:" + serialized)
    finally:
        bridge.close()


if __name__ == "__main__":
    main()
