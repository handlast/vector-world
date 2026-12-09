"""Automated HTTP + 20 second WebSocket acceptance for the anime arena."""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from websockets.asyncio.client import connect


ROOT = Path(__file__).resolve().parent.parent
BRIDGE = ROOT / "engine" / "web_bridge.py"


def wait_http(url: str, timeout: float = 20.0):
    deadline = time.monotonic() + timeout
    last_error = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2.0) as response:
                return response.status, response.read().decode("utf-8")
        except Exception as exc:
            last_error = exc
            time.sleep(0.2)
    raise RuntimeError(f"HTTP server did not become ready: {last_error}")


async def run_stream(ws_url: str, duration: float):
    phases = set()
    packet_count = 0
    last_state = None
    ack_messages = []
    sent_black_hole = False
    sent_phase_fallback = False
    sent_domain_war = False
    baseline_integrity = None
    min_gojo_hp = float("inf")
    shrine_hard_control_seen = False
    black_hole_seen = False
    rigid_block_seen = False
    started = time.monotonic()

    async with connect(ws_url, max_size=16 * 1024 * 1024, open_timeout=10) as socket:
        while (elapsed := time.monotonic() - started) < duration:
            if elapsed >= 5.0 and not sent_black_hole:
                await socket.send(json.dumps({
                    "type": "prompt_rule",
                    "prompt": "召唤黑洞吞噬大楼",
                }))
                sent_black_hole = True
                if last_state is not None:
                    baseline_integrity = sum(
                        building["integrity"]
                        for building in last_state["buildings"]
                    )
            phase3_seen = 3 in phases or 4 in phases
            if elapsed >= 15.0 and not phase3_seen and not sent_phase_fallback:
                await socket.send(json.dumps({
                    "type": "prompt_rule",
                    "prompt": "宿傩进入三阶段",
                }))
                sent_phase_fallback = True
            if elapsed >= 16.2 and not sent_domain_war:
                await socket.send(json.dumps({
                    "type": "prompt_rule",
                    "prompt": "开启 0.25x 领域对波",
                }))
                sent_domain_war = True
            try:
                raw = await asyncio.wait_for(
                    socket.recv(),
                    timeout=min(0.6, max(0.02, duration - elapsed)),
                )
            except asyncio.TimeoutError:
                continue
            packet = json.loads(raw)
            if packet.get("type") == "ack":
                ack_messages.append(packet)
                continue
            if packet.get("type") == "error":
                raise RuntimeError(f"bridge command error: {packet}")
            packet_count += 1
            last_state = packet
            phases.add(int(packet["battle_phase"]))
            gojo = next(
                (
                    actor
                    for actor in packet["actors"]
                    if actor["preset"] == "gojo_satoru"
                ),
                None,
            )
            if gojo is not None:
                min_gojo_hp = min(min_gojo_hp, float(gojo["hp"]))
            shrine_hard_control_seen |= bool(
                packet["audit"]["shrine_hard_control_on_gojo"]
            )
            black_hole_seen |= bool(packet["black_holes"])
            rigid_block_seen |= bool(packet["rigid_blocks"])

    if last_state is None:
        raise RuntimeError("WebSocket produced no state packets")
    final_integrity = sum(
        building["integrity"]
        for building in last_state["buildings"]
    )
    results = {
        "ws_url": ws_url,
        "duration_seconds": duration,
        "packet_count": packet_count,
        "packets_per_second": round(packet_count / duration, 2),
        "phases_seen": sorted(phases),
        "phase_labels": last_state["battle_phase_label"],
        "winner": last_state["winner"],
        "actors": [actor["preset"] for actor in last_state["actors"]],
        "colossus_present": last_state["audit"]["colossus_present"],
        "shrine_hard_control_on_gojo": shrine_hard_control_seen,
        "min_gojo_hp": round(min_gojo_hp, 2),
        "time_scale": last_state["time_scale"],
        "domains": [domain["id"] for domain in last_state["domains"]],
        "black_holes": len(last_state["black_holes"]),
        "black_hole_seen": black_hole_seen,
        "rigid_block_seen": rigid_block_seen,
        "building_integrity_before": round(baseline_integrity, 3)
        if baseline_integrity is not None
        else None,
        "building_integrity_after": round(final_integrity, 3),
        "command_acks": len(ack_messages),
    }
    failures = []
    if packet_count < duration * 20:
        failures.append("state stream below 20Hz")
    if not {1, 2}.issubset(phases) or not ({3, 4} & phases):
        failures.append(f"phases 1-3 not observed: {sorted(phases)}")
    if "colossus" in results["actors"] or results["colossus_present"]:
        failures.append("ghost COLOSSUS present")
    if shrine_hard_control_seen:
        failures.append("Malevolent Shrine hard-controlled Gojo")
    if min_gojo_hp <= 0.0:
        failures.append("Gojo was killed during 20 second acceptance")
    if last_state["time_scale"] != 0.25:
        failures.append("prompt_rule did not apply 0.25x time scale")
    if set(results["domains"]) != {"unlimited_void", "malevolent_shrine"}:
        failures.append("prompt_rule did not create both domain visuals")
    if not black_hole_seen:
        failures.append("prompt_rule black hole was never streamed")
    if len(ack_messages) < 2:
        failures.append("prompt_rule acknowledgements missing")
    return results, failures


async def main_async(args):
    base = f"http://127.0.0.1:{args.port}"
    process = subprocess.Popen(
        [
            sys.executable,
            "-X",
            "utf8",
            str(BRIDGE),
            "--host",
            "127.0.0.1",
            "--port",
            str(args.port),
        ],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        status, html = await asyncio.to_thread(wait_http, base + "/")
        if status != 200:
            raise RuntimeError(f"HTTP status was {status}")
        if "anime_arena.js" not in html or "ANIME ARENA" not in html:
            raise RuntimeError("served HTML is not the anime arena")
        results, failures = await run_stream(
            f"ws://127.0.0.1:{args.port}/ws",
            args.duration,
        )
        results["http_status"] = status
        results["failures"] = failures
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0 if not failures else 1
    finally:
        process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--duration", type=float, default=20.0)
    return asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
