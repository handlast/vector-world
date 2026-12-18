"""Acceptance export & idle-overhead verification runner for Vector Translator.

Runs two complementary checks without teleporting, manual block deletion, or
fabricated events:
1. Official Shibuya MAGNET route (Gojo: street -> MAGNET west door ->
   center-display-counter -> south door -> street) using real `player_control`
   movement and real `reversal_red` projectile physics (isolating opponent AI
   via the same pattern as `engine/test_magnet_shop_interior.py`), exporting:
   - positive_intact_blocked.{json,txt}
   - positive_intact_camera_away.{json,txt}
   - positive_red_destroyed_passed.{json,txt}
   - counterexample_no_cast.{json,txt}
   - counterexample_red_missed.{json,txt}
2. Live unmodified `engine/web_bridge.py` uvicorn server over WebSocket
   `/ws?vector=1&materials=1024&surfaceDelta=1&diag=1&scene=shibuya_ward_2025`,
   verifying the on-demand `vector_translate` wire protocol, export latency,
   payload size, and `diag=False` vs `diag=True` idle tick overhead.

Note: Full browser Input.dispatchKeyEvent + WebGL camera/render_diag
verification lives in `tools/verify_vector_translator_browser.py`.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from unittest.mock import patch
import urllib.request

import websockets

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "engine") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "engine"))

COUNTER_ID = "shibuya2025-layout-v1:7f2b5a232aed/interior/center-display-counter"
DT = 1.0 / 60.0


def _free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


async def _wait_for_server(host: str, port: int, timeout: float = 30.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"http://{host}:{port}/playtest", timeout=1) as r:
                if r.status == 200:
                    return
        except Exception:
            pass
        await asyncio.sleep(0.2)
    raise TimeoutError("Timed out waiting for web_bridge server")


class LiveWSClient:
    def __init__(self, ws):
        self.ws = ws
        self.latest_state: dict | None = None
        self._seq = 0

    async def recv_until(self, predicate, timeout: float = 15.0):
        deadline = time.monotonic() + timeout
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise TimeoutError("Timed out waiting for WS message")
            msg = await asyncio.wait_for(self.ws.recv(), timeout=rem)
            if isinstance(msg, bytes):
                continue
            data = json.loads(msg)
            if "actors" in data:
                self.latest_state = data
            if predicate(data):
                return data

    async def send_cmd(self, payload: dict, wait_command: str | None = None) -> dict:
        self._seq += 1
        cmd = {**payload, "input_seq": self._seq}
        await self.ws.send(json.dumps(cmd))
        target_seq = self._seq
        return await self.recv_until(
            lambda d: d.get("type") == "ack"
            and (
                (wait_command is not None and d.get("command") == wait_command)
                or (wait_command is None and d.get("input_seq") == target_seq)
            ),
            timeout=15.0,
        )

    def gojo_pos(self) -> tuple[float, float]:
        assert self.latest_state is not None
        for a in self.latest_state.get("actors") or ():
            if a.get("preset") == "gojo_satoru":
                return float(a["pos"][0]), float(a["pos"][2])
        raise RuntimeError("gojo_satoru not found in state")

    async def walk_to(self, tx: float, tz: float, tol: float = 0.75, timeout_s: float = 25.0, sprint: bool = False):
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            x, z = self.gojo_pos()
            dx, dz = tx - x, tz - z
            if math.hypot(dx, dz) <= tol:
                await self.send_cmd({"type": "walk_stop", "actor_id": "gojo_satoru"})
                return (x, z)
            yaw = math.atan2(-dx, -dz)
            await self.send_cmd({
                "type": "player_control",
                "actor_id": "gojo_satoru",
                "active": True,
                "view": "first_person",
                "yaw": yaw,
                "pitch": 0.0,
                "forward": 1,
                "continuous_walk": True,
                "shift_held": sprint,
            })
            await self.recv_until(lambda d: "actors" in d, timeout=5.0)
        raise TimeoutError(f"Could not walk to {(tx, tz)} from {self.gojo_pos()}")

    async def push_dir(self, yaw: float, steps: int = 16, sprint: bool = False):
        for _ in range(steps):
            await self.send_cmd({
                "type": "player_control",
                "actor_id": "gojo_satoru",
                "active": True,
                "view": "first_person",
                "yaw": yaw,
                "pitch": 0.0,
                "forward": 1,
                "continuous_walk": True,
                "shift_held": sprint,
            })
            await self.recv_until(lambda d: "actors" in d, timeout=5.0)
        await self.send_cmd({"type": "walk_stop", "actor_id": "gojo_satoru"})


def _save(out_dir: Path, name: str, ack: dict):
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{name}.json").write_text(
        json.dumps(ack["payload"], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (out_dir / f"{name}.txt").write_text(ack["summary_text"] + "\n", encoding="utf-8")


def _controlled_physics(game, dt):
    import boss_ai

    game.combat_feel.step_projectiles(game, dt)
    for actor in game.roster.actors.values():
        if getattr(actor, "_player_controlled", False):
            boss_ai._step_vertical_physics(game, actor, dt)


def run_deterministic_route_exports(out_dir: Path) -> dict:
    """Export clean positive & counterexample runs on official shibuya_ward_2025."""
    import boss_ai
    from web_bridge import ArenaBridge

    result: dict = {"exports": {}, "checks": {}}

    def _run_session():
        bridge = ArenaBridge("shibuya_ward_2025", materials1024=True, diag=True)
        player = bridge._duelist("gojo_satoru")

        def cmd(**fields):
            ack = bridge.apply_live_command({
                "type": "player_control",
                "actor_id": player.identifier,
                "active": True,
                "view": "first_person",
                **fields,
            })
            assert ack.get("ok"), ack
            return ack

        def tick_walk(yaw: float):
            cmd(yaw=yaw, pitch=0.0, forward=1, continuous_walk=True, shift_held=False)
            bridge._fresh_walk_received = True
            bridge.advance(DT)

        def go(x: float, z: float, tol: float = 0.55, max_ticks: int = 720):
            for _ in range(max_ticks):
                dx, dz = x - player.anchor[0], z - player.anchor[1]
                if math.hypot(dx, dz) <= tol:
                    return
                tick_walk(math.atan2(-dx, -dz))
            raise RuntimeError(f"Can't reach {(x, z)} from {player.anchor}")

        def stop():
            bridge.apply_live_command({"type": "walk_stop", "actor_id": player.identifier})

        cmd(yaw=0.0, pitch=0.0)
        bridge.advance(DT)
        return bridge, player, cmd, tick_walk, go, stop

    with patch.object(boss_ai, "step_all", _controlled_physics):
        # --- 1. Positive Route: street -> MAGNET west -> intact blocked -> camera away -> Red destroy -> walk through -> south door ---
        bridge, player, cmd, tick_walk, go, stop = _run_session()
        try:
            go(18.0, -27.0, tol=0.8)
            go(28.2, -26.8, tol=0.5)
            for _ in range(55):
                tick_walk(-math.pi * 0.5)
            stop()
            x_blk = float(player.anchor[0])
            assert x_blk < 32.0, f"Intact counter must block, got x={x_blk}"

            cmd(yaw=-math.pi * 0.5, pitch=-0.08)
            exp_intact = bridge.apply_live_command({"type": "vector_translate", "options": {"event_window_s": 25.0}})
            _save(out_dir, "positive_intact_blocked", exp_intact)
            c1 = next(o for o in exp_intact["payload"]["objects"] if o["id"] == COUNTER_ID)
            assert c1["state"] == "intact" and c1["layers"]["in_camera_frustum"] is True
            assert c1["layers"]["visibility"]["status"] == "voxel_line_of_sight_clear"
            assert c1["layers"]["collision"]["blocks_original_footprint"] is True
            result["exports"]["positive_intact_blocked"] = exp_intact["metrics"]
            result["checks"]["positive_intact_blocked"] = {
                "player_x": round(x_blk, 2),
                "counter_state": c1["state"],
                "in_frustum": c1["layers"]["in_camera_frustum"],
                "visibility": c1["layers"]["visibility"]["status"],
                "blocks_original_footprint": c1["layers"]["collision"]["blocks_original_footprint"],
            }

            # Turn camera 180 deg away from intact counter
            cmd(yaw=math.pi * 0.5, pitch=0.0)
            exp_away = bridge.apply_live_command({"type": "vector_translate", "options": {"event_window_s": 25.0}})
            _save(out_dir, "positive_intact_camera_away", exp_away)
            c_away = next(o for o in exp_away["payload"]["objects"] if o["id"] == COUNTER_ID)
            assert c_away["state"] == "intact" and c_away["layers"]["in_camera_frustum"] is False
            assert c_away["layers"]["collision"]["blocks_original_footprint"] is True
            result["exports"]["positive_intact_camera_away"] = exp_away["metrics"]
            result["checks"]["positive_intact_camera_away"] = {
                "counter_state": c_away["state"],
                "in_frustum": c_away["layers"]["in_camera_frustum"],
                "visibility": c_away["layers"]["visibility"]["status"],
                "blocks_original_footprint": c_away["layers"]["collision"]["blocks_original_footprint"],
            }

            # Turn back east, cast Red (key "2") at counter, walk through original footprint, exit south door
            cmd(yaw=-math.pi * 0.5, pitch=-0.22, skill_key="2")
            for _ in range(180):
                bridge.advance(DT)
            for _ in range(110):
                tick_walk(-math.pi * 0.5)
            x_pass = float(player.anchor[0])
            assert x_pass > 33.5, f"Expected passage through destroyed counter, got x={x_pass}"
            go(33.6, -15.0, tol=0.65)
            go(33.6, -7.0, tol=0.65)
            stop()
            x_out, z_out = float(player.anchor[0]), float(player.anchor[1])

            exp_after = bridge.apply_live_command({"type": "vector_translate", "options": {"event_window_s": 25.0}})
            _save(out_dir, "positive_red_destroyed_passed", exp_after)
            c2 = next(o for o in exp_after["payload"]["objects"] if o["id"] == COUNTER_ID)
            ch2 = [c for c in exp_after["payload"]["causal_chains"] if c["object_id"] == COUNTER_ID]
            assert c2["state"] == "destroyed" and c2["layers"]["collision"]["blocks_original_footprint"] is False
            assert ch2 and ch2[0]["skill"] == "reversal_red" and ch2[0]["original_footprint_traversed"] is True
            result["exports"]["positive_red_destroyed_passed"] = exp_after["metrics"]
            result["checks"]["positive_red_destroyed_passed"] = {
                "x_after_pass": round(x_pass, 2),
                "exit_pos_xz": [round(x_out, 2), round(z_out, 2)],
                "player_zone": exp_after["payload"]["scene"]["player_zone"]["kind"],
                "counter_state": c2["state"],
                "blocks_original_footprint": c2["layers"]["collision"]["blocks_original_footprint"],
                "causal_chains": len(ch2),
                "footprint_traversed": ch2[0]["original_footprint_traversed"],
            }
        finally:
            bridge.close()

        # --- 2. Counterexample A: No cast (just blocked by intact counter) ---
        bridge, player, cmd, tick_walk, go, stop = _run_session()
        try:
            go(18.0, -27.0, tol=0.8)
            go(28.2, -26.8, tol=0.5)
            for _ in range(55):
                tick_walk(-math.pi * 0.5)
            stop()
            cmd(yaw=-math.pi * 0.5, pitch=-0.08)
            exp_nocast = bridge.apply_live_command({"type": "vector_translate", "options": {"event_window_s": 25.0}})
            _save(out_dir, "counterexample_no_cast", exp_nocast)
            c_nc = next(o for o in exp_nocast["payload"]["objects"] if o["id"] == COUNTER_ID)
            assert c_nc["state"] == "intact" and c_nc["layers"]["collision"]["blocks_original_footprint"] is True
            assert exp_nocast["payload"]["causal_chains"] == []
            result["exports"]["counterexample_no_cast"] = exp_nocast["metrics"]
            result["checks"]["counterexample_no_cast"] = {
                "counter_state": c_nc["state"],
                "blocks_original_footprint": c_nc["layers"]["collision"]["blocks_original_footprint"],
                "causal_chains": 0,
            }
        finally:
            bridge.close()

        # --- 3. Counterexample B: Red cast aimed AWAY from counter (west/up) ---
        bridge, player, cmd, tick_walk, go, stop = _run_session()
        try:
            go(18.0, -27.0, tol=0.8)
            go(28.2, -26.8, tol=0.5)
            for _ in range(55):
                tick_walk(-math.pi * 0.5)
            stop()
            cmd(yaw=math.pi * 0.5, pitch=0.35, skill_key="2")
            for _ in range(180):
                bridge.advance(DT)
            # Try walking east again: intact counter must STILL block
            for _ in range(45):
                tick_walk(-math.pi * 0.5)
            stop()
            x_miss = float(player.anchor[0])
            assert x_miss < 32.0, f"Missed Red must leave counter blocking, got x={x_miss}"
            cmd(yaw=-math.pi * 0.5, pitch=-0.08)
            exp_miss = bridge.apply_live_command({"type": "vector_translate", "options": {"event_window_s": 25.0}})
            _save(out_dir, "counterexample_red_missed", exp_miss)
            c_m = next(o for o in exp_miss["payload"]["objects"] if o["id"] == COUNTER_ID)
            ch_m = [c for c in exp_miss["payload"]["causal_chains"] if c["object_id"] == COUNTER_ID]
            assert c_m["state"] == "intact" and c_m["layers"]["collision"]["blocks_original_footprint"] is True
            assert not ch_m, f"Missed Red must NOT emit causal chain for counter: {ch_m}"
            assert any(e["type"] == "skill_cast" and e["skill"] == "reversal_red" for e in exp_miss["payload"]["recent_events"])
            result["exports"]["counterexample_red_missed"] = exp_miss["metrics"]
            result["checks"]["counterexample_red_missed"] = {
                "player_x": round(x_miss, 2),
                "counter_state": c_m["state"],
                "blocks_original_footprint": c_m["layers"]["collision"]["blocks_original_footprint"],
                "counter_causal_chains": 0,
            }
        finally:
            bridge.close()

    return result


async def run_live_ws_check(repo_dir: Path, out_dir: Path) -> dict:
    """Verify the live unmodified uvicorn WebSocket transport for `vector_translate`."""
    host = "127.0.0.1"
    port = _free_port(host)
    srv_proc = subprocess.Popen(
        [sys.executable, "-u", "engine/web_bridge.py", "--host", host, "--port", str(port), "--auto-shutdown-delay", "0"],
        cwd=str(repo_dir),
        env={**os.environ, "VW_DIAG": "1", "PYTHONUNBUFFERED": "1"},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    ws_url = f"ws://{host}:{port}/ws?vector=1&materials=1024&surfaceDelta=1&diag=1&scene=shibuya_ward_2025"
    report: dict = {"transport": "live_uvicorn_websocket", "exports": {}, "checks": {}}
    try:
        await _wait_for_server(host, port)
        async with websockets.connect(ws_url, max_size=32 * 1024 * 1024) as ws:
            cli = LiveWSClient(ws)
            await cli.recv_until(lambda d: "actors" in d, timeout=20.0)
            await cli.send_cmd({
                "type": "player_control", "actor_id": "gojo_satoru",
                "active": True, "view": "first_person", "yaw": 0.0, "pitch": 0.0,
            })
            await cli.walk_to(20.5, -26.8, tol=1.2, sprint=True)
            await cli.walk_to(29.8, -26.8, tol=0.55, sprint=True)
            await cli.push_dir(-math.pi * 0.5, steps=12, sprint=True)
            x_blk, _ = cli.gojo_pos()
            assert x_blk < 32.15, f"Live WS intact counter should block, got x={x_blk}"

            await cli.send_cmd({
                "type": "player_control", "actor_id": "gojo_satoru",
                "active": True, "view": "first_person", "yaw": -math.pi * 0.5, "pitch": -0.08,
            })
            exp_ws = await cli.send_cmd(
                {"type": "vector_translate", "options": {"event_window_s": 20.0}},
                wait_command="vector_translate",
            )
            _save(out_dir, "ws_live_intact_blocked", exp_ws)
            c_ws = next(o for o in exp_ws["payload"]["objects"] if o["id"] == COUNTER_ID)
            assert c_ws["state"] == "intact" and c_ws["layers"]["in_camera_frustum"] is True
            assert c_ws["layers"]["collision"]["blocks_original_footprint"] is True
            report["exports"]["ws_live_intact_blocked"] = exp_ws["metrics"]
            report["checks"]["ws_live_intact_blocked"] = {
                "player_x": round(x_blk, 2),
                "counter_state": c_ws["state"],
                "in_frustum": c_ws["layers"]["in_camera_frustum"],
                "visibility": c_ws["layers"]["visibility"]["status"],
                "blocks_original_footprint": c_ws["layers"]["collision"]["blocks_original_footprint"],
            }
    finally:
        srv_proc.terminate()
        try:
            srv_proc.wait(timeout=5)
        except Exception:
            srv_proc.kill()
    return report


def benchmark_idle_overhead() -> dict:
    """Compare per-tick advance(1/60) latency with diag=False vs diag=True (no export called)."""
    from web_bridge import ArenaBridge

    results = {}
    for flag in (False, True):
        b = ArenaBridge("shibuya_ward_2025", materials1024=True, diag=flag)
        try:
            for _ in range(20):
                b.advance(DT)
            t0 = time.perf_counter()
            for _ in range(180):
                b.advance(DT)
            dt_ms = (time.perf_counter() - t0) * 1000.0
            results[f"diag_{str(flag).lower()}"] = {
                "ticks": 180,
                "total_ms": round(dt_ms, 2),
                "avg_ms_per_tick": round(dt_ms / 180.0, 4),
                "recorder_enabled": b.vector_translator.enabled,
                "recorded_events": len(b.vector_translator.events),
                "on_destruction_hook_attached": getattr(b.game, "_on_destruction_event", None) is not None,
            }
        finally:
            b.close()
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    out_dir = args.out_dir.resolve()

    route_report = run_deterministic_route_exports(out_dir)
    ws_report = asyncio.run(run_live_ws_check(REPO_ROOT, out_dir))
    overhead = benchmark_idle_overhead()

    full_report = {
        "deterministic_route": route_report,
        "live_websocket": ws_report,
        "idle_overhead_benchmark": overhead,
    }
    (out_dir / "verification_report.json").write_text(
        json.dumps(full_report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(full_report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
