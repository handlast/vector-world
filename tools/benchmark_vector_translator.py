"""Reproducible Ablation & Token-Efficiency Benchmark for Vector Translator v1 vs v2.

Runs the authentic MAGNET Shibuya route (intact blocked -> inspect -> camera away
-> Red cast & counter destruction -> walk through footprint -> idle -> south exit
to street) and compares:
  1. Raw Voxel Dump (baseline reference: all active voxels in 32m radius)
  2. Vector Translator v1 (Full JSON + Text every turn)
  3. Vector Translator v2 (Token-Native Topology Semantic Stream: Keyframe + Delta + Inspect)

Outputs exact JSON bytes, text bytes, estimated LLM tokens, and export CPU latency
(avg / p95 / max ms) so every claim is 100% reproducible.
"""
from __future__ import annotations

import json
import math
import statistics
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

import boss_ai
import ward_interiors
from web_bridge import ArenaBridge

COUNTER_ID = f"{ward_interiors.MAGNET_ID}/interior/center-display-counter"
DT = 1.0 / 60.0


def _controlled_physics(game, dt):
    game.combat_feel.step_projectiles(game, dt)
    for actor in game.roster.actors.values():
        if getattr(actor, "_player_controlled", False):
            boss_ai._step_vertical_physics(game, actor, dt)


def _est_tokens(text_or_json: str, is_json: bool) -> int:
    # Conservative empirical estimate: ~3.5 UTF-8 chars/token for compact JSON,
    # ~1.8 chars/token for Chinese-heavy text summaries.
    return max(1, int(round(len(text_or_json) / (3.5 if is_json else 1.8))))


def _cmd(bridge: ArenaBridge, player, **fields):
    return bridge.apply_live_command({
        "type": "player_control",
        "actor_id": player.identifier,
        "active": True,
        "view": "first_person",
        **fields,
    })


def _tick_walk(bridge: ArenaBridge, player, yaw: float):
    _cmd(bridge, player, yaw=yaw, pitch=0.0, forward=1, continuous_walk=True, shift_held=False)
    bridge._fresh_walk_received = True
    bridge.advance(DT)


def _go(bridge: ArenaBridge, player, x: float, z: float, tol: float = 0.55, max_ticks: int = 720):
    for _ in range(max_ticks):
        dx, dz = x - player.anchor[0], z - player.anchor[1]
        if math.hypot(dx, dz) <= tol:
            return
        _tick_walk(bridge, player, math.atan2(-dx, -dz))


def _stop(bridge: ArenaBridge, player):
    bridge.apply_live_command({"type": "walk_stop", "actor_id": player.identifier})


def _raw_voxel_baseline_bytes(bridge: ArenaBridge, px: float, pz: float, radius_m: float = 32.0) -> tuple[int, int]:
    raster = bridge.game.rasterizer
    pos = raster.positions + raster.offsets
    dx = pos[:, 0] - px
    dz = pos[:, 2] - pz
    mask = raster.active & ((dx * dx + dz * dz) <= radius_m * radius_m)
    count = int(mask.sum())
    # Each raw voxel JSON row: {"p":[x,y,z],"m":id,"s":1} ~ 34 bytes
    return count, count * 34


def run_benchmark(save_samples_dir: Path | None = None) -> dict:
    with patch.object(boss_ai, "step_all", _controlled_physics):
        bridge = ArenaBridge("shibuya_ward_2025", materials1024=True, diag=True)
        try:
            player = bridge._duelist("gojo_satoru")
            _cmd(bridge, player, yaw=0.0, pitch=0.0)
            bridge.advance(DT)

            steps: list[tuple[str, dict, dict]] = []

            def _capture(step_name: str, v2_opts: dict | None = None):
                r1 = bridge.apply_live_command({"type": "vector_translate", "options": {"format": "v1"}})
                opts2 = {"format": "v2", "mode": "auto", "session_id": "bench"}
                if v2_opts:
                    opts2.update(v2_opts)
                r2 = bridge.apply_live_command({"type": "vector_translate", "options": opts2})
                steps.append((step_name, r1, r2))
                if save_samples_dir is not None:
                    save_samples_dir.mkdir(parents=True, exist_ok=True)
                    (save_samples_dir / f"{step_name}_v2.json").write_text(
                        json.dumps(r2["payload"], ensure_ascii=False, separators=(",", ":")),
                        encoding="utf-8",
                    )
                    (save_samples_dir / f"{step_name}_v2.txt").write_text(
                        r2["summary_text"],
                        encoding="utf-8",
                    )
                return r1, r2

            # Step 1: Walk from street -> MAGNET west entrance -> blocked by intact counter
            _go(bridge, player, 18.0, -27.0, tol=0.8)
            _go(bridge, player, 28.2, -26.8, tol=0.5)
            for _ in range(45):
                _tick_walk(bridge, player, -math.pi * 0.5)
            _stop(bridge, player)
            _cmd(bridge, player, yaw=-math.pi * 0.5, pitch=-0.08)

            raw_vox_cnt, raw_vox_bytes = _raw_voxel_baseline_bytes(bridge, player.anchor[0], player.anchor[1])
            _, kf_res = _capture("1_intact_blocked_keyframe")

            # Step 2: Inspect counter alias on demand
            ca = next(o["a"] for o in kf_res["payload"]["obj"] if o["id"] == COUNTER_ID)
            _capture("2_inspect_counter_detail", {"mode": "inspect", "target": ca})

            # Step 3: Turn camera away (facing west) while counter is intact
            _cmd(bridge, player, yaw=math.pi * 0.5, pitch=0.0)
            bridge.advance(DT)
            _capture("3_camera_turned_away_delta")

            # Step 4: Turn back & cast Red aimed at counter -> destroys counter
            _cmd(bridge, player, yaw=-math.pi * 0.5, pitch=-0.22, skill_key="2")
            for _ in range(180):
                bridge.advance(DT)
            _capture("4_red_destroyed_counter_delta")

            # Step 5: Walk through original counter footprint
            _go(bridge, player, 33.4, -26.8, tol=0.55)
            _stop(bridge, player)
            _capture("5_traversed_footprint_delta")

            # Step 6: Idle heartbeat (no state change)
            bridge.advance(DT)
            _capture("6_idle_no_change_delta")

            # Step 7: Walk south through south door back to street
            _go(bridge, player, 33.6, -12.0, tol=0.6)
            _go(bridge, player, 33.6, -8.2, tol=0.6)
            _stop(bridge, player)
            _capture("7_exited_south_to_street_delta")

            # Aggregate metrics
            v1_json_total = sum(r1["metrics"]["json_bytes"] for _, r1, _ in steps)
            v2_json_total = sum(r2["metrics"]["json_bytes"] for _, _, r2 in steps)
            v1_text_total = sum(r1["metrics"]["text_bytes"] for _, r1, _ in steps)
            v2_text_total = sum(r2["metrics"]["text_bytes"] for _, _, r2 in steps)

            v1_json_toks = sum(_est_tokens(json.dumps(r1["payload"], ensure_ascii=False, separators=(",", ":")), True) for _, r1, _ in steps)
            v2_json_toks = sum(_est_tokens(json.dumps(r2["payload"], ensure_ascii=False, separators=(",", ":")), True) for _, _, r2 in steps)
            v1_text_toks = sum(_est_tokens(r1["summary_text"], False) for _, r1, _ in steps)
            v2_text_toks = sum(_est_tokens(r2["summary_text"], False) for _, _, r2 in steps)

            # Latency benchmark (30 repeated calls)
            v1_lat, v2_lat = [], []
            for _ in range(30):
                v1_lat.append(bridge.apply_live_command({"type": "vector_translate", "options": {"format": "v1"}})["metrics"]["export_ms"])
                v2_lat.append(bridge.apply_live_command({"type": "vector_translate", "options": {"format": "v2", "mode": "auto", "session_id": "bench"}})["metrics"]["export_ms"])

            report = {
                "raw_voxel_baseline": {
                    "active_voxels_in_32m": raw_vox_cnt,
                    "single_frame_est_bytes": raw_vox_bytes,
                    "seven_turn_est_bytes": raw_vox_bytes * len(steps),
                },
                "steps": [
                    {
                        "step": name,
                        "v1_json_bytes": r1["metrics"]["json_bytes"],
                        "v2_json_bytes": r2["metrics"]["json_bytes"],
                        "json_reduction_pct": round((1.0 - r2["metrics"]["json_bytes"] / max(1, r1["metrics"]["json_bytes"])) * 100.0, 1),
                        "v1_text_bytes": r1["metrics"]["text_bytes"],
                        "v2_text_bytes": r2["metrics"]["text_bytes"],
                        "v2_kind": r2["payload"].get("k"),
                    }
                    for name, r1, r2 in steps
                ],
                "seven_turn_totals": {
                    "v1_json_bytes": v1_json_total,
                    "v2_json_bytes": v2_json_total,
                    "json_savings_pct": round((1.0 - v2_json_total / max(1, v1_json_total)) * 100.0, 1),
                    "v1_text_bytes": v1_text_total,
                    "v2_text_bytes": v2_text_total,
                    "text_savings_pct": round((1.0 - v2_text_total / max(1, v1_text_total)) * 100.0, 1),
                    "v1_est_json_tokens": v1_json_toks,
                    "v2_est_json_tokens": v2_json_toks,
                    "v1_est_text_tokens": v1_text_toks,
                    "v2_est_text_tokens": v2_text_toks,
                },
                "latency_ms_30runs": {
                    "v1_avg": round(statistics.mean(v1_lat), 3),
                    "v1_p95": round(sorted(v1_lat)[int(len(v1_lat) * 0.95)], 3),
                    "v1_max": round(max(v1_lat), 3),
                    "v2_avg": round(statistics.mean(v2_lat), 3),
                    "v2_p95": round(sorted(v2_lat)[int(len(v2_lat) * 0.95)], 3),
                    "v2_max": round(max(v2_lat), 3),
                },
            }
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return report
        finally:
            bridge.close()


if __name__ == "__main__":
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    run_benchmark(out_dir)
