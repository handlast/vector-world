"""One foreground page, one WebSocket, real first-person inputs. No screen recording."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
import uuid

from .stage import now_ms


@contextmanager
def server(checkout, output):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    trace = output / "server.json"
    with (output / "server.log").open("w") as log:
        process = subprocess.Popen([sys.executable, "-B", str(Path(__file__).with_name("stage.py")),
                                    str(trace), str(port)], cwd=checkout, stdout=log, stderr=log,
                                   env={**os.environ, "PYTHONHASHSEED": "0"})
        try:
            for _ in range(240):
                if process.poll() is not None:
                    raise RuntimeError(f"Server exited; see {output}/server.log")
                try:
                    urllib.request.urlopen(url, timeout=.5).close()
                    break
                except OSError:
                    time.sleep(.25)
            else:
                raise TimeoutError("Server did not start")
            yield url + "/?scene=shibuya_scramble&play=1&fpsRender=fixed"
            for _ in range(100):
                if trace.exists():
                    break
                time.sleep(.1)
            else:
                raise RuntimeError("No completed server trace; check server.log")
        finally:
            process.terminate()
            process.wait(10)


def offset(page):
    samples = []
    for _ in range(7):
        start = now_ms()
        stamp = page.evaluate("performance.now()")
        end = now_ms()
        samples.append(((end - start) / 2, (start + end) / 2 - stamp))
    error, delta = min(samples)
    return {"uncertainty": error, "delta": delta}


def route(page):
    page.wait_for_function("""window.__ANIME_ARENA__?.diagnostics?.survey?.ready &&
        __ANIME_ARENA__.diagnostics.cameraMode === 'player' &&
        __ANIME_ARENA__.state?.actors.some(a=>a.player_controlled && a.preset==='gojo_satoru')""", timeout=90000)
    page.wait_for_timeout(800)
    sync = offset(page)
    page.evaluate("""() => {
        const rows = [], markers = [], sends = [];
        window.probe = {rows, markers, sends};
        const send = WebSocket.prototype.send;
        WebSocket.prototype.send = function(data) {
            const at = performance.now();
            const result = send.call(this,data);
            if (typeof data==='string' && data.includes('skill_key') && JSON.parse(data).skill_key==='2')
                sends.push(at);
            return result;
        };
        function observe(now) {
            const {state,diagnostics:d}=__ANIME_ARENA__;
            const player=state?.actors.find(a=>a.player_controlled);
            const at=performance.now();
            rows.push({at, now, tick:state?.tick, frame:d.renderedFrames, render:d.lastFrameMs,
                yaw:d.firstPerson.viewAngles[0], player:player?.pos, ratio:d.fpsRenderBudget.ratio,
                events:state?.projectile_events.map(e=>e.seq),
                valid:!document.hidden && d.cameraMode==='player' && !!player && d.firstPerson.actorId===player.id});
            if (!probe.done && rows.length < 20000) requestAnimationFrame(observe);
        }
        addEventListener('keydown',e=>{
            if (['Shift','2'].includes(e.key)) markers.push({key:e.key,at:performance.now()});
        },true);
        requestAnimationFrame(observe);
    }""")
    width, height = page.viewport_size["width"], page.viewport_size["height"]
    x, y = width*.85, height*.43
    # A real pointer-down drag, never an injected aim vector or a target lock.
    page.mouse.move(x, y)
    page.evaluate("probe.start=performance.now()")
    page.mouse.down(button="right")
    page.mouse.move(x-312, y, steps=8)
    page.mouse.move(x, y, steps=8)
    page.mouse.up(button="right")
    page.wait_for_timeout(1400)
    page.keyboard.press("Shift", delay=32)
    page.wait_for_function("__ANIME_ARENA__.state.actors.find(a=>a.player_controlled).pos[2] < -20", timeout=15000)
    page.keyboard.press("2")
    page.wait_for_function("""() => {
        const state=__ANIME_ARENA__.state;
        return state.projectile_events.some(e=>e.target_kind==='terrain') &&
            state.actors.find(a=>a.player_controlled).gojo_technique.cooldowns.reversal_red===0 && !state.director.chant;
    }""", timeout=40000)
    page.mouse.move(x,y)
    page.mouse.down(button="right")
    page.mouse.move(x-312,y,steps=8)
    page.mouse.up(button="right")
    page.keyboard.press("2")
    page.wait_for_function("""new Set(__ANIME_ARENA__.state.projectile_events.map(e=>e.id)).size >= 2""", timeout=25000)
    page.wait_for_timeout(1800)
    result = page.evaluate("""() => {
        probe.done=true; probe.end=performance.now();
        return {...probe, screen:[innerWidth,innerHeight], dpr:devicePixelRatio,
                canvas:[document.querySelector("#stage").width,document.querySelector("#stage").height]};
    }""")
    result.update(sync=sync, endSync=offset(page))
    return result


@contextmanager
def capture_pm(path, output, pid):
    # Target only the isolated test browser's GPU process. Never stop existing sessions.
    if not path:
        yield
        return
    with (output / "presentmon.log").open("w") as log:
        process = subprocess.Popen([str(path), "--process_id", str(pid), "--output_file",
                                    str(output / "presentmon.csv"), "--qpc_time_ms",
                                    "--no_console_stats", "--session_name", "Qfront_" + uuid.uuid4().hex,
                                    "--timed", "100", "--terminate_after_timed", "--terminate_on_proc_exit"],
                                   stdout=log, stderr=log)
        try:
            time.sleep(1)
            if process.poll() is not None:
                raise RuntimeError(f"PresentMon exited before capture; see {output}/presentmon.log")
            yield
        finally:
            try:
                process.wait(12)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(5)
                raise RuntimeError("PresentMon did not close normally; capture not certified")
        if process.returncode or not (output / "presentmon.csv").is_file():
            raise RuntimeError(f"PresentMon capture failed; check {output}/presentmon.log")


def run(checkout, output, args):
    from playwright.sync_api import sync_playwright

    output.mkdir(parents=True, exist_ok=False)
    flags = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] if args.software else []
    with server(checkout, output) as url, sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROME"), headless=args.software, args=flags)
        page = browser.new_page(viewport={"width": args.width, "height": args.height})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url, wait_until="domcontentloaded")
        cdp = browser.new_browser_cdp_session()
        info = cdp.send("SystemInfo.getInfo")["gpu"]["auxAttributes"]
        gpu = [p["id"] for p in cdp.send("SystemInfo.getProcessInfo")["processInfo"] if p["type"] == "GPU"]
        if args.presentmon and any(t in str(info.get("glRenderer")).lower()
                                   for t in ("swiftshader", "llvmpipe", "basic render", "warp")):
            raise RuntimeError("Software renderer detected; no hardware presentation claim")
        if args.presentmon and len(gpu) != 1:
            raise RuntimeError(f"Cannot uniquely identify Chromium GPU PID: {gpu}")
        pid = gpu[0] if len(gpu) == 1 else None
        print(f"{output.name}: {browser.version}, {info.get('glRenderer')}, GPU PID={pid}",flush=True)
        with capture_pm(args.presentmon, output, pid):
            try:
                result = route(page)
                result.update(gpuPid=pid, renderer=info.get("glRenderer"), browser=browser.version,
                              software=args.software, errors=errors, platform=sys.platform)
                (output / "browser.json").write_text(json.dumps(result), encoding="utf-8")
            finally:
                browser.close()
