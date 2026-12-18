"""Real browser CDP playtest freeze/stall probe for Vector World.

Drives /playtest -> 全涩谷五宿手操 -> 全区 BvB 导演镜头 -> 返回菜单 -> 重进
using real browser Input.dispatchKeyEvent and mouse events (no coordinate teleporting).
Runs on cloud Linux headless Chromium (SwiftShader WebGL); NOT Windows GPU.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets


def _free_port(host: str = "127.0.1.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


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

    async def mouse_drag(self, x0: float, y0: float, dx: float, dy: float, steps: int = 5):
        await self.call("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x0, "y": y0, "button": "right", "buttons": 2, "clickCount": 1})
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
            await asyncio.sleep(0.015)
        await self.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x0 + dx, "y": y0 + dy, "button": "right", "buttons": 0, "clickCount": 1})


async def _wait_for_cdp(cdp_port: int, timeout: float = 20.0) -> str:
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


async def _wait_for_server(host: str, port: int, timeout: float = 25.0):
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


async def _backend_diag(cdp):
    result = await cdp.eval_js("window.__vwDiag.backend()", await_promise=True)
    if not result or not result.get("ok") or not result.get("diag", {}).get("enabled"):
        raise RuntimeError("Current arena has no backend diagnostic samples")
    return result


async def _wait_arena_ready(cdp: CDPClient, timeout: float = 25.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        ready = await cdp.eval_js(
            "Boolean(window.__vwDiag && document.querySelector('#socket-status')?.textContent?.includes('在线') && (window.__vwDiag.dump().state_frames?.length || 0) >= 3)"
        )
        if ready:
            return True
        await asyncio.sleep(0.25)
    return False


async def click_hub_mode(cdp, base_url, mode, *, navigate=True):
    if navigate:
        nav = await cdp.call("Page.navigate", {"url": base_url + "/playtest?diag=1"})
        if nav.get("errorText"):
            raise RuntimeError(f"Could not open playtest menu: {nav['errorText']}")
    if mode not in ("shibuya_ward_fps", "ward_bvb_director"):
        raise ValueError(mode)
    play = "0" if mode == "ward_bvb_director" else "1"
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        href = await cdp.eval_js(f"""(() => {{
            const form = location.pathname === '/playtest' && document.querySelector('#match');
            if (!form) return null;
            form.play.value = '{play}'; form.fighter.value = 'gojo';
            const href = '/?' + new URLSearchParams(new FormData(form)) + '&diag=1';
            form.requestSubmit(); return href;
        }})()""")
        if href:
            return href
        await asyncio.sleep(.15)
    raise TimeoutError(f"Menu link for {mode} did not become available")


async def check_course_calibration(cdp, base_url):
    """Use gameplay keys on fresh pages; 7000 traversed search bands alone is not a hit."""
    cases = []
    for key2, expected in ((False, (146, 1166, 136)), (True, (438, 3501, 0))):
        await cdp.call("Page.navigate", {"url": base_url + "/?scene=rift_7000&play=1&diag=1"})
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            ready = await cdp.eval_js("window.__ANIME_ARENA__?.diagnostics?.cameraMode === 'player' && "
                                      "window.__ANIME_ARENA__?.state?.course?.seq === 0")
            if ready:
                break
            await asyncio.sleep(.2)
        else:
            raise TimeoutError("7 km player view never became ready")
        if key2:
            await cdp.key("keyDown", "2", "Digit2", 50)
            await cdp.key("keyUp", "2", "Digit2", 50)
        await cdp.key("keyDown", "1", "Digit1", 49)
        await cdp.key("keyUp", "1", "Digit1", 49)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            course = await cdp.eval_js("window.__ANIME_ARENA__?.state?.course")
            if course and course.get("done"):
                break
            await asyncio.sleep(.25)
        else:
            raise TimeoutError("7 km player cast never completed")
        observed = tuple(course[k] for k in ("columns", "removed", "damage"))
        if observed != expected or course["slope"] != 0 or course["bands_completed"] != 7000:
            raise RuntimeError(f"7 km {'2→1' if key2 else '1'}: {observed}, expected {expected}, "
                               f"slope={course['slope']}, bands={course['bands_completed']}")
        cases.append({"keys": "2→1" if key2 else "1", "contacts": observed})
    return cases


async def run_probe(repo_dir: str, out_json: str | None = None):
    host = "127.0.0.1"
    port = _free_port(host)
    cdp_port = _free_port("127.0.0.1")
    executable = os.environ.get("VW_CHROMIUM") or next((path for name in
        ("google-chrome", "chromium", "chromium-browser") if (path := shutil.which(name))), None)
    if not executable:
        raise RuntimeError("Set VW_CHROMIUM to a working Chromium executable")
    profile = tempfile.TemporaryDirectory(prefix="vw_chrome_probe_")
    user_data_dir = profile.name

    srv_env = {**os.environ, "VW_DIAG": "1", "PYTHONUNBUFFERED": "1"}
    srv_proc = subprocess.Popen(
        [sys.executable, "-u", "engine/web_bridge.py", "--host", host, "--port", str(port),
         "--auto-shutdown-delay", "0"],
        cwd=repo_dir,
        env=srv_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    chrome_proc = None
    result: dict = {"host": host, "port": port, "env": "cloud_linux_headless_chromium_swiftshader", "phases": {}}

    try:
        await _wait_for_server(host, port)
        chrome_proc = subprocess.Popen(
            [
                executable,
                "--headless=new",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--window-size=640,400",
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-webgl",
                "--enable-unsafe-swiftshader",
                f"--remote-debugging-port={cdp_port}",
                f"--user-data-dir={user_data_dir}",
                f"http://{host}:{port}/playtest?diag=1",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        ws_url = await _wait_for_cdp(cdp_port)
        async with websockets.connect(ws_url, max_size=32 * 1024 * 1024) as ws:
            cdp = CDPClient(ws)
            await cdp.call("Runtime.enable")
            await cdp.call("Page.enable")
            base_url = f"http://{host}:{port}"
            hub_href = await click_hub_mode(cdp, base_url, "shibuya_ward_fps", navigate=False)
            result["hub_clicked_href"] = hub_href
            ready = await _wait_arena_ready(cdp, timeout=30.0)
            result["ward_fps_ready"] = ready
            if not ready:
                result["status_text"] = await cdp.eval_js("document.querySelector('#socket-status')?.textContent")
                raise RuntimeError(f"Arena failed to become ready: {result['status_text']}")

            # Wait for the real player state, not just an open WS. Confirm Red
            # immediately, before long held-key runs can evict its trace.
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if await cdp.eval_js("window.__ANIME_ARENA__?.ready && "
                        "window.__ANIME_ARENA__?.diagnostics?.cameraMode === 'player' && "
                        "window.__ANIME_ARENA__?.state?.actors?.some(a => a.player_controlled && a.preset === 'gojo_satoru')"):
                    break
                await asyncio.sleep(.15)
            else:
                raise RuntimeError("Ward never reached Gojo's first-person player state")
            await cdp.eval_js("window.__vwDiag.clear()")
            await cdp.key("keyDown", "2", "Digit2", 50)
            await cdp.key("keyUp", "2", "Digit2", 50)
            red = None
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                red = await cdp.eval_js("window.__vwDiag.dump().input_traces.find(t => t.cmd === 'player_control' "
                                        "&& t.ack_skill === 'reversal_red' && t.ack_ok === true)")
                if red:
                    break
                await asyncio.sleep(.1)
            if not red:
                tail = await cdp.eval_js("window.__vwDiag.dump().input_traces.slice(-12)"
                                         ".map(t=>[t.key,t.cmd,t.ack_skill,t.ack_ok,t.ack_reason])")
                raise RuntimeError(f"Fresh Gojo Digit2 did not confirm Red: {tail}")
            result["red_cast"] = {k:red.get(k) for k in ("actor","input_seq","ack_skill","server_tick")}
            # Four direction changes retain the A/D + camera alternation;
            # the purpose is to observe the route, not benchmark SwiftShader.
            await cdp.key("keyDown", "w", "KeyW", 87)
            await cdp.key("keyDown", "Shift", "ShiftLeft", 16)
            for step in range(4):
                print(f"[probe] step={step}", file=sys.stderr, flush=True)
                # Rapid A/D switch & camera turns while running
                if step % 2 == 0:
                    await cdp.key("keyDown", "a", "KeyA", 65)
                    await cdp.mouse_drag(310, 180, -70, 0, steps=2)
                    await asyncio.sleep(0.28)
                    await cdp.key("keyUp", "a", "KeyA", 65)
                else:
                    await cdp.key("keyDown", "d", "KeyD", 68)
                    await cdp.mouse_drag(310, 180, 70, 0, steps=2)
                    await asyncio.sleep(0.28)
                    await cdp.key("keyUp", "d", "KeyD", 68)
                if step == 2:
                    # Jump/traverse
                    await cdp.key("keyDown", " ", "Space", 32)
                    await asyncio.sleep(0.06)
                    await cdp.key("keyUp", " ", "Space", 32)
            await cdp.key("keyUp", "Shift", "ShiftLeft", 16)
            await cdp.key("keyUp", "w", "KeyW", 87)
            await asyncio.sleep(0.5)

            fe_p1 = await cdp.eval_js("window.__vwDiag.dump()")
            be_p1 = await _backend_diag(cdp)
            if not fe_p1["summary"]["send_to_move_ms"]["n"]:
                raise RuntimeError("No acknowledged player walk produced a measured step")
            result["phases"]["ward_fps_run"] = {
                "red_cast_accepted": True, "red_contact": "not_measured", "indoor_route": "not_measured",
                "frontend_summary": fe_p1.get("summary") if isinstance(fe_p1, dict) else fe_p1,
                "frontend_stall_count": fe_p1.get("stall_count") if isinstance(fe_p1, dict) else None,
                "frontend_max_raf_gap_ms": fe_p1.get("max_raf_gap_ms") if isinstance(fe_p1, dict) else None,
                "frontend_max_state_gap_ms": fe_p1.get("max_state_gap_ms") if isinstance(fe_p1, dict) else None,
                "frontend_freezes": (fe_p1.get("freezes") or [])[:5] if isinstance(fe_p1, dict) else [],
                "frontend_longtasks": (fe_p1.get("longtasks") or [])[-10:] if isinstance(fe_p1, dict) else [],
                "backend_summary": (be_p1.get("diag") or {}).get("summary"),
                "backend_total_swaps": (be_p1.get("diag") or {}).get("total_swaps"),
                "backend_total_stalls": (be_p1.get("diag") or {}).get("total_stalls"),
                "backend_max_tick_ms": (be_p1.get("diag") or {}).get("max_tick_ms"),
                "backend_swaps": ((be_p1.get("diag") or {}).get("swaps") or [])[-8:],
                "backend_stalls": ((be_p1.get("diag") or {}).get("stalls") or [])[-5:],
            }

            # Phase 2: Control round — return to /playtest -> 全区 BvB 导演镜头
            await click_hub_mode(cdp, base_url, "ward_bvb_director")
            bvb_ready = await _wait_arena_ready(cdp, timeout=25.0)
            if not bvb_ready or "shibuya_ward_2025" not in (await cdp.eval_js("location.search")):
                raise RuntimeError("BvB control never became ready")
            await asyncio.sleep(3.5)
            fe_bvb = await cdp.eval_js("window.__vwDiag.dump()")
            if not any(f["camera"] == "cinematic" for f in fe_bvb["state_frames"]):
                raise RuntimeError("BvB had no director-camera state frames")
            be_bvb = await _backend_diag(cdp)
            result["phases"]["ward_bvb_control"] = {
                "ready": bvb_ready,
                "frontend_summary": fe_bvb.get("summary") if isinstance(fe_bvb, dict) else None,
                "frontend_stall_count": fe_bvb.get("stall_count") if isinstance(fe_bvb, dict) else None,
                "backend_summary": (be_bvb.get("diag") or {}).get("summary"),
                "backend_max_tick_ms": (be_bvb.get("diag") or {}).get("max_tick_ms"),
            }

            # Phase 3: Return to /playtest -> re-enter 全涩谷五宿手操 & verify keys/movement
            await click_hub_mode(cdp, base_url, "shibuya_ward_fps")
            re_ready = await _wait_arena_ready(cdp, timeout=25.0)
            if not re_ready or "shibuya_ward_2025" not in (await cdp.eval_js("location.search")):
                raise RuntimeError("Ward reentry never became ready")
            await cdp.eval_js("window.__vwDiag.clear()")
            await cdp.key("keyDown", "w", "KeyW", 87)
            await asyncio.sleep(1.2)
            await cdp.key("keyUp", "w", "KeyW", 87)
            await cdp.key("keyDown", "d", "KeyD", 68)
            await asyncio.sleep(0.8)
            await cdp.key("keyUp", "d", "KeyD", 68)
            await asyncio.sleep(0.4)
            fe_re = await cdp.eval_js("window.__vwDiag.dump()")
            be_re = await _backend_diag(cdp)
            if not fe_re["summary"]["send_to_move_ms"]["n"]:
                raise RuntimeError("Reentered ward had no acknowledged player walk displacement")
            result["phases"]["menu_switch_reenter_ward"] = {
                "ready": re_ready,
                "frontend_summary": fe_re.get("summary") if isinstance(fe_re, dict) else None,
                "frontend_stall_count": fe_re.get("stall_count") if isinstance(fe_re, dict) else None,
                "frontend_freezes": (fe_re.get("freezes") or [])[:3] if isinstance(fe_re, dict) else [],
                "backend_summary": (be_re.get("diag") or {}).get("summary"),
                "backend_total_swaps": (be_re.get("diag") or {}).get("total_swaps"),
                "backend_max_tick_ms": (be_re.get("diag") or {}).get("max_tick_ms"),
            }
            result["phases"]["7km_calibration"] = await check_course_calibration(cdp, f"http://{host}:{port}")
            result["console_errors"] = cdp.console_errors[:10]
            result["page_errors"] = cdp.page_errors[:10]
            if cdp.page_errors:
                raise RuntimeError("Browser reported uncaught exceptions")
    except Exception as exc:
        result["error"] = repr(exc)

    finally:
        if chrome_proc is not None:
            chrome_proc.terminate()
            try:
                chrome_proc.wait(timeout=5)
            except Exception:
                chrome_proc.kill()
        srv_poll = srv_proc.poll()
        result["server_poll_before_terminate"] = srv_poll

        srv_proc.terminate()
        try:
            srv_out, _ = srv_proc.communicate(timeout=5)
        except Exception:
            srv_proc.kill()
            srv_out, _ = srv_proc.communicate()
        result["server_log_tail"] = (srv_out or "")[-2000:]
        profile.cleanup()

    text = json.dumps(result, ensure_ascii=False, indent=2)
    if out_json:
        Path(out_json).write_text(text, encoding="utf-8")
    print(text)
    return not result.get("error")


if __name__ == "__main__":
    repo = sys.argv[1] if len(sys.argv) > 1 else "."
    out = sys.argv[2] if len(sys.argv) > 2 else None
    sys.exit(0 if asyncio.run(run_probe(repo, out)) else 1)
