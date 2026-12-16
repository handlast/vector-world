"""Real, unmodified WebGL + WebSocket smoke. The controlled replay never runs here."""
from __future__ import annotations

import base64
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import TimeoutError as BrowserTimeout, sync_playwright

from .fixtures import ROOT, SCENE, write_packet


@contextmanager
def arena(output):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    with (output / "server.log").open("w") as log:
        proc = subprocess.Popen([sys.executable, "-B", "engine/web_bridge.py", "--port", str(port),
                                 "--auto-shutdown-delay", "0"], cwd=ROOT, stdout=log, stderr=log)
        try:
            for _ in range(180):
                if proc.poll() is not None:
                    raise RuntimeError("Arena server exited; see server.log")
                try:
                    urllib.request.urlopen(url, timeout=.5).close()
                    break
                except OSError:
                    time.sleep(.25)
            else:
                raise TimeoutError("Starting WebSocket server")
            yield url + "/?scene=" + SCENE
        finally:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


# Hook only the existing public probes after each submitted frame. Do not
# inject a timestep, replace the renderer or patch the game WebSocket.
CAPTURE = """async count => {
  const rows = [], began = performance.now();
  while (rows.length < count) {
    const now = await new Promise((resolve, reject) => {
      const abort = setTimeout(() => reject(Error('No submitted frame in 30s')), 30000);
      requestAnimationFrame(t => { clearTimeout(abort); resolve(t); });
    });
    if (now - began > Math.max(60000, count * 3000)) throw Error('Render probe stalled');
    const {state:s,diagnostics:d} = __ANIME_ARENA__;
    if (!s || rows.at(-1)?.seq === d.renderedFrames) continue;
    rows.push({
      seq: d.renderedFrames, now, renderMs: d.lastFrameMs, mode: d.cameraMode,
      player: s.actors.find(a=>a.player_controlled)?.id ?? null,
      hands: d.firstPerson.handsVisible, pov: d.firstPerson.actorId,
      angles: d.firstPerson.viewAngles, directed: !!d.duelReadability,
      view: {...d.viewCamera, aspect: innerWidth / innerHeight},
      state: {scene_id:s.scene_id, tick:s.tick, world_time:s.world_time, winner:s.winner,
        actors:s.actors.map(({id,preset,pos,body_height,eye_height,player_controlled}) =>
          ({id,preset,pos,body_height,eye_height,player_controlled})),
        projectile_events: s.projectile_events}
    });
  }
  return rows;
}"""


class Stream:
    """Collect actual VEC1 packets for independent off-line sight queries."""
    def __init__(self):
        self.commands = []
        self.acks = []
        self.packets = []
        self.survey = None
        self.tick = 0

    def attach(self, connection):
        connection.on("framesent", lambda raw: self.commands.append(json.loads(raw)))
        connection.on("framereceived", self.received)

    def received(self, raw):
        if self.packets is None and isinstance(raw, bytes):
            return
        if isinstance(raw, bytes):
            self.packets.append((self.tick, raw))
        else:
            snap = json.loads(raw)
            if snap.get("type") in ("ack", "error"):
                self.acks.append({"lastTick": self.tick, **snap})
            if "tick" in snap:
                self.tick = snap["tick"]
                if snap.get("survey_battle"):
                    self.survey = snap["survey_battle"]

    def emit(self, path, frames):
        if not self.packets or self.survey is None:
            raise AssertionError("No live survey VEC1 stream")
        index = 0
        seen = set()
        with path.open("w", encoding="utf-8") as out:
            for i, row in enumerate(frames):
                state = row["state"]
                while index < len(self.packets) and self.packets[index][0] <= state["tick"]:
                    tick, data = self.packets[index]
                    update = {"tick": tick, "scene_id": SCENE}
                    if index == 0:
                        update["survey_battle"] = self.survey
                    write_packet(out, update, data, case="live")
                    index += 1
                interval = row["now"] - frames[i-1]["now"] if i else None
                events = []
                for e in state["projectile_events"]:
                    if e["seq"] not in seen:
                        events.append(e["kind"] + ":" + str(e["seq"]))
                        seen.add(e["seq"])
                write_packet(out, state, b"", case="live", t=(row["now"]-frames[0]["now"])/1000,
                             dt=(interval or 0)/1000, intervalMs=interval, renderMs=row["renderMs"],
                             worldTime=state["world_time"], view=row["view"], events=events)
        self.packets = None


def matches_first_person(row):
    subject = next((a for a in row["state"]["actors"] if a["id"] == row["pov"]), None)
    if not subject:
        return False
    x, y, z = subject["pos"]
    expected = [x, y + subject["eye_height"], z]
    if math.dist(row["view"]["position"], expected) > .17:
        return False
    if row["mode"] == "spectate":
        return True
    x, y, z, w = row["view"]["rotation"]
    forward = [-2*(x*z+w*y), 2*(w*x-y*z), 2*(x*x+y*y)-1]
    yaw, pitch = row["angles"]
    aimed = [-math.sin(yaw)*math.cos(pitch), math.sin(pitch), -math.cos(yaw)*math.cos(pitch)]
    return math.dist(forward, aimed) < .005


def controls(page, stream):
    failures = []
    stages = {}

    def check(name, passed):
        if not passed:
            failures.append(name)

    def sample(key, name, mode):
        page.keyboard.press(key)
        rows = page.evaluate(CAPTURE, 3)
        check(name, all(s["mode"] == mode and s["directed"] == (mode == "cinematic") for s in rows))
        stages[name] = rows
        print(name, rows[0]["mode"], rows[0]["state"]["tick"], len(rows[0]["state"]["actors"]), flush=True)
        return rows

    def fresh_pair():
        # Independent tests should not inherit the end of a long fight.
        first = page.evaluate("__ANIME_ARENA__.state.actors[0]?.id")
        marker = len(stream.commands)
        page.keyboard.press("r")
        page.keyboard.down("n")
        page.keyboard.down("n")  # keyboard repeat must not start a second round
        page.keyboard.up("n")
        page.wait_for_function("""first => __ANIME_ARENA__.diagnostics.survey?.ready &&
            __ANIME_ARENA__.state.actors.length === 2 && __ANIME_ARENA__.state.actors[0].id !== first""",
            arg=first, timeout=45000)
        check("unexpected restart/input", [c["type"] for c in stream.commands[marker:]] == ["reset"])

    fresh_pair()
    fixed = sample("f", "fixed", "fixed")
    check("fixed camera moved", all(r["view"] == fixed[0]["view"] for r in fixed))
    sample("f", "fixedExit", "cinematic")
    page.keyboard.down("w")
    fly = page.evaluate(CAPTURE, 3)
    page.keyboard.up("w")
    idle = page.evaluate(CAPTURE, 3)
    stages.update(orbit=fly, orbitIdle=idle)
    check("orbit input ignored", all(s["mode"] == "orbit" and not s["directed"] for s in fly+idle)
          and math.dist(fly[0]["view"]["position"], fly[-1]["view"]["position"]) > .01)
    check("orbit drift", math.dist(idle[0]["view"]["position"], idle[-1]["view"]["position"]) < .001)
    watch = sample("o", "watch", "spectate")
    check("spectate took control or lost hands", all(s["hands"] and s["pov"] and not s["player"] and matches_first_person(s) for s in watch))
    marker = len(stream.commands)
    for key in ("2", "7", "8", "9", "b", "r"):
        page.keyboard.press(key)
    sample("o", "watchExit", "cinematic")
    check("spectator sent gameplay input or reset", len(stream.commands) == marker)
    fresh_pair()
    start = len(stream.commands)
    page.keyboard.press("p")
    try:
        page.wait_for_function("__ANIME_ARENA__.state.actors.some(a=>a.player_controlled)", timeout=30000)
    except BrowserTimeout:
        failures.append("P did not acquire an actor")
        stages["acquisitionTimeout"] = page.evaluate(CAPTURE, 1)
        return {"failures": failures, "stages": stages, "commands": stream.commands}
    player = page.evaluate(CAPTURE, 4)
    stages["player"] = player
    check("first person overwritten", all(
        s["hands"] and s["pov"] == s["player"] and s["mode"] == "player"
        and not s["directed"] and s["angles"] == player[0]["angles"] and matches_first_person(s) for s in player))
    page.keyboard.press("p")
    page.wait_for_function("!__ANIME_ARENA__.state.actors.some(a=>a.player_controlled)", timeout=30000)
    back = page.evaluate(CAPTURE, 4)
    stages["back"] = back
    check("BvB did not resume", all(s["mode"] == "cinematic" and s["directed"] and not s["hands"]
                                    and not s["player"] for s in back))
    sent = [c["active"] for c in stream.commands[start:] if c["type"] == "player_control"]
    check("missing possession or release", bool(sent) and sent[0] and not sent[-1])
    return {"failures": failures, "stages": stages, "commands": stream.commands}


def run_browser(path, args):
    stream, errors = Stream(), []
    with arena(args.output) as url, sync_playwright() as pw:
        env = dict(os.environ)
        if args.chromium and sys.platform.startswith("linux"):
            env["LD_LIBRARY_PATH"] = str(Path(args.chromium).resolve().parent) + os.pathsep + env.get("LD_LIBRARY_PATH", "")
        flags = (["--disable-dev-shm-usage", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
                 if args.software else [])
        browser = pw.chromium.launch(executable_path=args.chromium, env=env, args=flags, headless=not args.headed)
        page = browser.new_page(viewport={"width": args.width, "height": args.height})
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("websocket", stream.attach)
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_function("window.__ANIME_ARENA__?.diagnostics?.survey?.ready", timeout=90000)
        renderer = page.evaluate("""() => {
            const gl = document.querySelector('canvas').getContext('webgl2');
            const ext = gl?.getExtension('WEBGL_debug_renderer_info');
            return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : 'not exposed';
        }""")
        frames = page.evaluate(CAPTURE, args.live_frames)
        stream.emit(path, frames)
        print("Captured", len(frames), "live BvB submissions, ticks",
              frames[0]["state"]["tick"], "to", frames[-1]["state"]["tick"], flush=True)
        # Read back one separate post-probe WebGL frame, without HUD or
        # compositor screenshot stalls contaminating the timing sample.
        png, snapshot_tick = page.evaluate(
            "[__ANIME_ARENA__.captureDataURL(), __ANIME_ARENA__.state.tick]")
        (args.output / "bvb-live.png").write_bytes(base64.b64decode(png.split(",", 1)[1]))
        report = controls(page, stream)
        if not all(s["mode"] == "cinematic" and s["directed"] and not s["player"] for s in frames):
            report["failures"].append("live frame outside BvB")
        if len({s["state"]["tick"] for s in frames}) < 2:
            report["failures"].append("backend snapshots stalled")
        browser.close()
    report.update(acks=stream.acks, renderer=renderer, snapshotTick=snapshot_tick, viewport=[args.width, args.height], pageErrors=errors)
    if errors:
        report["failures"].append("browser errors")
    print("Browser:", renderer, report["failures"] or "mode isolation ok", flush=True)
    return report
