"""Real-browser CDP acceptance & export runner for Vector Translator.

Drives the official Shibuya entry (/playtest -> Gojo first-person) using ONLY
real browser Input.dispatchKeyEvent and Input.dispatchMouseEvent (no teleporting,
no block deletion, no fabricated events):
  Route: Street -> MAGNET west entrance -> center-display-counter -> south exit -> street.

Exports:
  1. positive_intact_blocked.{json,txt}    : intact counter blocking player
  2. positive_red_destroyed_passed.{json,txt} : Red destroys counter, player walks through & exits south
  3. counterexample_red_missed.{json,txt}  : Red cast aimed away from counter; counter stays intact & blocking
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import websockets

COUNTER_ID = "shibuya2025-layout-v1:7f2b5a232aed/interior/center-display-counter"


def _free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


def _wrap_pi(angle: float) -> float:
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


class CDPClient:
    def __init__(self, ws):
        self.ws = ws
        self._id = 0
        self.console_errors: list[str] = []
        self.page_errors: list[str] = []

    async def call(self, method: str, params: dict | None = None, timeout: float = 45.0):
        self._id += 1
        cid = self._id
        await self.ws.send(json.dumps({"id": cid, "method": method, "params": params or {}}))
        deadline = time.monotonic() + timeout
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise TimeoutError(f"CDP deadline expired: {method}")
            raw = await asyncio.wait_for(self.ws.recv(), timeout=rem)
            msg = json.loads(raw)
            if msg.get("id") == cid:
                if "error" in msg:
                    raise RuntimeError(f"CDP error {method}: {msg['error']}")
                return msg.get("result", {})
            if msg.get("method") == "Runtime.exceptionThrown":
                self.page_errors.append(json.dumps(msg.get("params", {}), ensure_ascii=False)[:300])
            elif msg.get("method") == "Runtime.consoleAPICalled":
                p = msg.get("params", {})
                if p.get("type") == "error":
                    self.console_errors.append(str(p.get("args", []))[:300])

    async def eval_js(self, expr: str, await_promise: bool = False):
        res = await self.call(
            "Runtime.evaluate",
            {"expression": expr, "returnByValue": True, "awaitPromise": await_promise},
        )
        if res.get("exceptionDetails"):
            raise RuntimeError(str(res["exceptionDetails"].get("exception", res["exceptionDetails"])))
        return res.get("result", {}).get("value")

    async def key(self, event_type: str, key: str, code: str, vk: int):
        await self.call(
            "Input.dispatchKeyEvent",
            {
                "type": event_type,
                "key": key,
                "code": code,
                "windowsVirtualKeyCode": vk,
                "nativeVirtualKeyCode": vk,
            },
        )

    async def mouse_drag(self, x0: float, y0: float, dx: float, dy: float, steps: int = 4):
        await self.call(
            "Input.dispatchMouseEvent",
            {"type": "mousePressed", "x": x0, "y": y0, "button": "right", "buttons": 2, "clickCount": 1},
        )
        for i in range(1, steps + 1):
            await self.call(
                "Input.dispatchMouseEvent",
                {
                    "type": "mouseMoved",
                    "x": x0 + dx * i / steps,
                    "y": y0 + dy * i / steps,
                    "button": "right",
                    "buttons": 2,
                },
            )
            await asyncio.sleep(0.012)
        await self.call(
            "Input.dispatchMouseEvent",
            {"type": "mouseReleased", "x": x0 + dx, "y": y0 + dy, "button": "right", "buttons": 0, "clickCount": 1},
        )


async def _wait_for_cdp(cdp_port: int, timeout: float = 25.0) -> str:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json", timeout=1).read().decode())
            for t in tabs:
                if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                    return t["webSocketDebuggerUrl"]
        except Exception:
            pass
        await asyncio.sleep(0.2)
    raise TimeoutError("Timed out waiting for Chromium CDP")


async def _wait_for_server(host: str, port: int, timeout: float = 30.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"http://{host}:{port}/playtest", timeout=1) as r:
                if r.status == 200:
                    return
        except Exception:
            pass
        await asyncio.sleep(0.25)
    raise TimeoutError("Timed out waiting for web_bridge server")


async def _enter_shibuya_gojo(cdp: CDPClient, base_url: str):
    nav = await cdp.call("Page.navigate", {"url": base_url + "/playtest?diag=1"})
    if nav.get("errorText"):
        raise RuntimeError(f"Could not open /playtest: {nav['errorText']}")
    deadline = time.monotonic() + 25.0
    while time.monotonic() < deadline:
        submitted = await cdp.eval_js("""(() => {
            const form = location.pathname === '/playtest' && document.querySelector('#match');
            if (!form) return null;
            form.play.value = '1';
            form.fighter.value = 'gojo';
            form.requestSubmit();
            return true;
        })()""")
        if submitted:
            break
        await asyncio.sleep(0.15)
    else:
        raise TimeoutError("Playtest form #match not found")

    deadline = time.monotonic() + 35.0
    while time.monotonic() < deadline:
        ready = await cdp.eval_js("""Boolean(
            window.__vwDiag &&
            window.__ANIME_ARENA__?.ready &&
            window.__ANIME_ARENA__?.diagnostics?.cameraMode === 'player' &&
            window.__ANIME_ARENA__?.state?.actors?.some(a => a.player_controlled && a.preset === 'gojo_satoru') &&
            (window.__vwDiag.dump().state_frames?.length || 0) >= 3
        )""")
        if ready:
            return
        await asyncio.sleep(0.2)
    raise TimeoutError("Timed out waiting for Gojo first-person Shibuya arena")


async def _player_pose(cdp: CDPClient) -> tuple[float, float, float, float]:
    pose = await cdp.eval_js("""(() => {
        const a = window.__ANIME_ARENA__?.state?.actors?.find(x => x.player_controlled);
        const fp = window.__ANIME_ARENA__?.diagnostics?.firstPerson;
        if (!a || !fp) return null;
        return [a.pos[0], a.pos[2], fp.viewAngles[0], fp.viewAngles[1]];
    })()""")
    if not pose:
        raise RuntimeError("Player pose unavailable")
    return float(pose[0]), float(pose[1]), float(pose[2]), float(pose[3])


async def _aim_to(cdp: CDPClient, target_yaw: float, target_pitch: float = -0.05, max_iters: int = 10):
    """Steer browser first-person camera via real right-mouse drags."""
    # From fps_controls.js: dx > 0 decreases yaw (turns right), dy > 0 decreases pitch (looks down).
    # Approximate sensitivity ~0.0045 rad/px; closed-loop real mouse drags converge quickly.
    for _ in range(max_iters):
        _, _, yaw, pitch = await _player_pose(cdp)
        dyaw = _wrap_pi(target_yaw - yaw)
        dpitch = target_pitch - pitch
        if abs(dyaw) < 0.045 and abs(dpitch) < 0.045:
            return
        dx = max(-180.0, min(180.0, -dyaw / 0.0048))
        dy = max(-120.0, min(120.0, -dpitch / 0.0048))
        await cdp.mouse_drag(320.0, 200.0, dx, dy, steps=3)
        await asyncio.sleep(0.04)


async def _walk_to(cdp: CDPClient, tx: float, tz: float, tol: float = 0.85, timeout_s: float = 22.0):
    """Walk to (tx, tz) using real browser KeyW + right-mouse steering."""
    deadline = time.monotonic() + timeout_s
    w_down = False
    try:
        while time.monotonic() < deadline:
            x, z, yaw, _ = await _player_pose(cdp)
            dx, dz = tx - x, tz - z
            dist = math.hypot(dx, dz)
            if dist <= tol:
                return (x, z)
            desired_yaw = math.atan2(-dx, -dz)
            dyaw = _wrap_pi(desired_yaw - yaw)
            if abs(dyaw) > 0.14:
                if w_down:
                    await cdp.key("keyUp", "w", "KeyW", 87)
                    w_down = False
                await _aim_to(cdp, desired_yaw, -0.04, max_iters=6)
            if not w_down:
                await cdp.key("keyDown", "w", "KeyW", 87)
                w_down = True
            await asyncio.sleep(0.14)
    finally:
        if w_down:
            await cdp.key("keyUp", "w", "KeyW", 87)
    x, z, _, _ = await _player_pose(cdp)
    raise TimeoutError(f"Failed to walk to ({tx}, {tz}) from ({x:.2f}, {z:.2f})")


async def _hold_w(cdp: CDPClient, seconds: float):
    await cdp.key("keyDown", "w", "KeyW", 87)
    try:
        await asyncio.sleep(seconds)
    finally:
        await cdp.key("keyUp", "w", "KeyW", 87)


def _save_export(out_dir: Path, name: str, res: dict):
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{name}.json").write_text(
        json.dumps(res["payload"], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (out_dir / f"{name}.txt").write_text(res["summary_text"] + "\n", encoding="utf-8")


async def run_verification(repo_dir: Path, out_dir: Path) -> dict:
    host = "127.0.0.1"
    port = _free_port(host)
    cdp_port = _free_port(host)
    executable = os.environ.get("VW_CHROMIUM") or next(
        (p for n in ("google-chrome", "chromium", "chromium-browser") if (p := shutil.which(n))),
        None,
    )
    if not executable:
        raise RuntimeError("No Chromium/Chrome executable found")

    profile = tempfile.TemporaryDirectory(prefix="vw_translator_cdp_")
    srv_env = {**os.environ, "VW_DIAG": "1", "PYTHONUNBUFFERED": "1"}
    srv_proc = subprocess.Popen(
        [sys.executable, "-u", "engine/web_bridge.py", "--host", host, "--port", str(port), "--auto-shutdown-delay", "0"],
        cwd=str(repo_dir),
        env=srv_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    chrome_proc = None
    report: dict = {"environment": "headless_chromium_cdp_swiftshader", "exports": {}, "checks": {}}

    try:
        await _wait_for_server(host, port)
        chrome_proc = subprocess.Popen(
            [
                executable,
                "--headless=new",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--window-size=960,540",
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-webgl",
                "--enable-unsafe-swiftshader",
                f"--remote-debugging-port={cdp_port}",
                f"--user-data-dir={profile.name}",
                f"http://{host}:{port}/playtest?diag=1",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        ws_url = await _wait_for_cdp(cdp_port)
        base_url = f"http://{host}:{port}"

        async with websockets.connect(ws_url, max_size=32 * 1024 * 1024) as ws:
            cdp = CDPClient(ws)
            await cdp.call("Runtime.enable")
            await cdp.call("Page.enable")

            # === POSITIVE RUN: Street -> MAGNET West Door -> Intact Counter -> Red -> Pass -> South Door ===
            await _enter_shibuya_gojo(cdp, base_url)
            await _walk_to(cdp, 18.0, -27.0, tol=1.2)
            await _walk_to(cdp, 28.2, -26.8, tol=0.75)

            # Face east toward intact center-display-counter & push W into it
            await _aim_to(cdp, -math.pi * 0.5, -0.08)
            await _hold_w(cdp, 1.1)
            x_blocked, z_blocked, _, _ = await _player_pose(cdp)
            if x_blocked >= 32.0:
                raise AssertionError(f"Expected intact counter to block player, got x={x_blocked:.2f}")

            exp_intact = await cdp.eval_js("window.__vwDiag.translate({event_window_s: 20})", await_promise=True)
            _save_export(out_dir, "positive_intact_blocked", exp_intact)
            c_intact = next((o for o in exp_intact["payload"]["objects"] if o["id"] == COUNTER_ID), None)
            assert c_intact is not None and c_intact["state"] == "intact", c_intact
            assert c_intact["layers"]["in_camera_frustum"] is True
            assert c_intact["layers"]["collision"]["blocks_original_footprint"] is True
            report["exports"]["positive_intact_blocked"] = exp_intact["metrics"]
            report["checks"]["positive_intact_blocked"] = {
                "player_x": round(x_blocked, 2),
                "counter_state": c_intact["state"],
                "in_frustum": c_intact["layers"]["in_camera_frustum"],
                "visibility": c_intact["layers"]["visibility"]["status"],
                "blocks_original_footprint": c_intact["layers"]["collision"]["blocks_original_footprint"],
            }

            # Turn camera 180 deg away (facing west) to prove frustum-out != destroyed
            await _aim_to(cdp, math.pi * 0.5, 0.0)
            exp_away = await cdp.eval_js("window.__vwDiag.translate({event_window_s: 20})", await_promise=True)
            _save_export(out_dir, "positive_intact_camera_away", exp_away)
            c_away = next((o for o in exp_away["payload"]["objects"] if o["id"] == COUNTER_ID), None)
            assert c_away is not None and c_away["layers"]["in_camera_frustum"] is False
            assert c_away["state"] == "intact" and c_away["layers"]["collision"]["blocks_original_footprint"] is True
            report["exports"]["positive_intact_camera_away"] = exp_away["metrics"]
            report["checks"]["positive_intact_camera_away"] = {
                "counter_state": c_away["state"],
                "in_frustum": c_away["layers"]["in_camera_frustum"],
                "visibility": c_away["layers"]["visibility"]["status"],
                "blocks_original_footprint": c_away["layers"]["collision"]["blocks_original_footprint"],
            }

            # Turn back east, aim at counter, press real key "2" (Red)
            await _aim_to(cdp, -math.pi * 0.5, -0.22)
            await cdp.key("keyDown", "2", "Digit2", 50)
            await asyncio.sleep(0.06)
            await cdp.key("keyUp", "2", "Digit2", 50)
            await asyncio.sleep(3.2)

            # Walk straight east through former counter footprint, then out south door onto street
            await _aim_to(cdp, -math.pi * 0.5, -0.05)
            await _hold_w(cdp, 2.2)
            x_through, z_through, _, _ = await _player_pose(cdp)
            if x_through <= 33.0:
                raise AssertionError(f"Expected to walk through destroyed counter, got x={x_through:.2f}")
            await _walk_to(cdp, 33.6, -15.0, tol=0.9)
            await _walk_to(cdp, 33.6, -7.0, tol=0.9)
            x_exit, z_exit, _, _ = await _player_pose(cdp)

            exp_after = await cdp.eval_js("window.__vwDiag.translate({event_window_s: 35})", await_promise=True)
            _save_export(out_dir, "positive_red_destroyed_passed", exp_after)
            c_after = next((o for o in exp_after["payload"]["objects"] if o["id"] == COUNTER_ID), None)
            chains_after = [c for c in exp_after["payload"]["causal_chains"] if c["object_id"] == COUNTER_ID]
            assert c_after is not None and c_after["state"] == "destroyed", c_after
            assert c_after["layers"]["collision"]["blocks_original_footprint"] is False
            assert chains_after and chains_after[0]["skill"] == "reversal_red", chains_after
            report["exports"]["positive_red_destroyed_passed"] = exp_after["metrics"]
            report["checks"]["positive_red_destroyed_passed"] = {
                "x_after_pass": round(x_through, 2),
                "exit_pos_xz": [round(x_exit, 2), round(z_exit, 2)],
                "player_zone": exp_after["payload"]["scene"]["player_zone"]["kind"],
                "counter_state": c_after["state"],
                "blocks_original_footprint": c_after["layers"]["collision"]["blocks_original_footprint"],
                "causal_chain_count": len(chains_after),
                "footprint_traversed": chains_after[0]["original_footprint_traversed"],
            }

            # === COUNTEREXAMPLE: Fresh match, walk to counter, cast Red aimed AWAY (west) ===
            await _enter_shibuya_gojo(cdp, base_url)
            await _walk_to(cdp, 18.0, -27.0, tol=1.2)
            await _walk_to(cdp, 28.2, -26.8, tol=0.75)

            # Aim WEST (+pi/2, away from counter) and cast Red
            await _aim_to(cdp, math.pi * 0.5, 0.15)
            await cdp.key("keyDown", "2", "Digit2", 50)
            await asyncio.sleep(0.06)
            await cdp.key("keyUp", "2", "Digit2", 50)
            await asyncio.sleep(3.0)

            # Turn back east toward counter and push W -> must still be blocked
            await _aim_to(cdp, -math.pi * 0.5, -0.08)
            await _hold_w(cdp, 1.0)
            x_ce, _, _, _ = await _player_pose(cdp)
            if x_ce >= 32.0:
                raise AssertionError(f"Counterexample: intact counter must still block, got x={x_ce:.2f}")

            exp_ce = await cdp.eval_js("window.__vwDiag.translate({event_window_s: 25})", await_promise=True)
            _save_export(out_dir, "counterexample_red_missed", exp_ce)
            c_ce = next((o for o in exp_ce["payload"]["objects"] if o["id"] == COUNTER_ID), None)
            chains_ce = [c for c in exp_ce["payload"]["causal_chains"] if c["object_id"] == COUNTER_ID]
            assert c_ce is not None and c_ce["state"] == "intact", c_ce
            assert c_ce["layers"]["collision"]["blocks_original_footprint"] is True
            assert chains_ce == [], f"Missed Red must NOT emit causal chain for counter: {chains_ce}"
            report["exports"]["counterexample_red_missed"] = exp_ce["metrics"]
            report["checks"]["counterexample_red_missed"] = {
                "player_x": round(x_ce, 2),
                "counter_state": c_ce["state"],
                "blocks_original_footprint": c_ce["layers"]["collision"]["blocks_original_footprint"],
                "counter_causal_chains": len(chains_ce),
            }
            # === BROWSER REGRESSION: Overlapping FX A/B order invariance ===
            # Red FX in front completely occludes Blue FX behind it.
            # Swapping detection order ([red, blue] vs [blue, red] vs [blue]) MUST produce
            # identical attribution and delta results (Blue stays occluded/unconfirmed).
            overlap_res = await cdp.eval_js(
                """(async () => {
                  const THREE = await import("three");
                  const { captureFxSightProbe } = await import("/arena/fx_sight_probe.js");
                  const canvas = document.createElement("canvas");
                  canvas.width = 64;
                  canvas.height = 64;
                  const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, preserveDrawingBuffer: true });
                  renderer.setSize(64, 64, false);
                  renderer.setClearColor(0x101010, 1);
                  const scene = new THREE.Scene();
                  const camera = new THREE.PerspectiveCamera(60, 1, 0.1, 100);
                  camera.position.set(0, 0, 0);
                  camera.lookAt(0, 0, -5);
                  camera.updateMatrixWorld(true);

                  const redMesh = new THREE.Mesh(
                    new THREE.BoxGeometry(2.2, 2.2, 0.1),
                    new THREE.MeshBasicMaterial({ color: 0xff2020 })
                  );
                  redMesh.position.set(0, 0, -4);
                  const blueMesh = new THREE.Mesh(
                    new THREE.BoxGeometry(2.2, 2.2, 0.1),
                    new THREE.MeshBasicMaterial({ color: 0x2040ff })
                  );
                  blueMesh.position.set(0, 0, -6);
                  scene.add(redMesh);
                  scene.add(blueMesh);

                  const renderFrame = () => renderer.render(scene, camera);
                  const runOrder = (fxRoots) => {
                    const out = captureFxSightProbe({
                      renderer,
                      camera,
                      renderFrame,
                      fxRoots,
                      pixelProbe: true,
                      pixelAb: true,
                    });
                    const byKind = {};
                    for (const it of out.layer1_three_fx) {
                      byKind[it.kind] = {
                        attribution: it.attribution,
                        confirmed: it.ab?.confirmed ?? null,
                        delta_max: it.ab?.delta_max ?? null,
                        rgb: it.px?.rgb ?? null,
                      };
                    }
                    return byKind;
                  };

                  const blueOnly = runOrder([{ kind: "blue_back", root: blueMesh }]);
                  const redThenBlue = runOrder([
                    { kind: "red_front", root: redMesh },
                    { kind: "blue_back", root: blueMesh },
                  ]);
                  const blueThenRed = runOrder([
                    { kind: "blue_back", root: blueMesh },
                    { kind: "red_front", root: redMesh },
                  ]);

                  redMesh.geometry.dispose();
                  redMesh.material.dispose();
                  blueMesh.geometry.dispose();
                  blueMesh.material.dispose();
                  renderer.dispose();
                  return { blueOnly, redThenBlue, blueThenRed };
                })()""",
                await_promise=True,
            )
            bo = overlap_res["blueOnly"]["blue_back"]
            rb_r = overlap_res["redThenBlue"]["red_front"]
            rb_b = overlap_res["redThenBlue"]["blue_back"]
            br_r = overlap_res["blueThenRed"]["red_front"]
            br_b = overlap_res["blueThenRed"]["blue_back"]
            assert bo["confirmed"] is False and bo["attribution"] == "no_pixel_change_occluded_or_invisible", overlap_res
            assert rb_r["confirmed"] is True and rb_r["attribution"] == "pixel_delta_confirmed", overlap_res
            assert rb_b["confirmed"] is False and rb_b["attribution"] == "no_pixel_change_occluded_or_invisible", overlap_res
            assert br_r == rb_r, f"Red result changed on order swap: {overlap_res}"
            assert br_b == rb_b, f"Blue result changed on order swap: {overlap_res}"
            report["checks"]["overlapping_fx_order_invariance"] = overlap_res

            report["console_errors"] = cdp.console_errors
            report["page_errors"] = cdp.page_errors
            report["ok"] = True
    finally:
        if chrome_proc is not None:
            chrome_proc.terminate()
            try:
                chrome_proc.wait(timeout=5)
            except Exception:
                chrome_proc.kill()
        srv_proc.terminate()
        try:
            srv_proc.wait(timeout=5)
        except Exception:
            srv_proc.kill()
        profile.cleanup()

    (out_dir / "browser_verification_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main():
    parser = argparse.ArgumentParser(description="Real-browser CDP verification for Vector Translator")
    parser.add_argument("--out-dir", default="tmp/vector_translator_exports", help="Directory to write raw exports")
    args = parser.parse_args()
    repo_dir = Path(__file__).resolve().parent.parent
    out_dir = (repo_dir / args.out_dir) if not os.path.isabs(args.out_dir) else Path(args.out_dir)
    report = asyncio.run(run_verification(repo_dir, out_dir))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
