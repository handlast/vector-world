"""Capture a deterministic Shinjuku first-punch baseline through the live UI.

The script drives the normal player key path, watches the authoritative
WebSocket state, records player/fixed-side screenshots and WebM clips, and
samples the 1x browser frame time. It intentionally does not call gameplay
commands other than the same reset/camera controls available to the page.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import shutil
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parent.parent


def find_chrome() -> str | None:
    configured = os.environ.get("VECTOR_CHROME_BIN")
    candidates = [
        configured,
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def add_capture_query(url: str) -> str:
    split = urlsplit(url)
    query = dict(parse_qsl(split.query, keep_blank_values=True))
    query.setdefault("scene", "shinjuku_ruins")
    query["capture"] = "1"
    return urlunsplit((split.scheme, split.netloc, split.path or "/", urlencode(query), split.fragment))


def wait_ready(page, scene: str = "shinjuku_ruins") -> None:
    page.wait_for_function(
        """scene => {
          const arena = window.__ANIME_ARENA__;
          return Boolean(arena?.ready && arena.diagnostics.webgl
            && arena.diagnostics.vectorEngine.ready
            && arena.state?.scene_id === scene
            && arena.state.actors?.some(a => a.preset === 'gojo_satoru')
            && arena.state.actors?.some(a => a.preset === 'ryomen_sukuna'));
        }""",
        arg=scene,
        timeout=60000,
    )


def install_timeline(page) -> None:
    page.evaluate(
        """() => {
          const arena = window.__ANIME_ARENA__;
          const cap = window.__FIRST_PUNCH_CAPTURE__ = {
            started: performance.now(), samples: [], marks: [],
          };
          cap.timer = setInterval(() => {
            const s = arena.state;
            if (!s) return;
            cap.samples.push({
              wallMs: performance.now(),
              tick: s.tick,
              serverTime: s.server_time,
              timeScale: s.time_scale,
              actors: s.actors.map(a => ({
                id: a.id, preset: a.preset, pos: a.pos, yaw: a.yaw,
                hp: a.hp, pose: a.pose, target: a.target,
              })),
              arcs: (s.slash_arcs || []).map(a => ({
                origin: a.origin, target: a.target, combo: a.combo,
                remaining: a.remaining,
              })),
              broken: (s.buildings || []).filter(b => b.integrity < 0.999)
                .map(b => ({ id: b.id, kind: b.kind, pos: b.pos, integrity: b.integrity })),
              rigidCount: s.rigid_blocks?.length || 0,
            });
          }, 32);
        }"""
    )


def mark(page, label: str) -> None:
    page.evaluate(
        """label => {
          const cap = window.__FIRST_PUNCH_CAPTURE__;
          if (!cap) return;
          const s = window.__ANIME_ARENA__.state;
          cap.marks.push({
            label,
            wallMs: performance.now(),
            tick: s?.tick,
            actors: (s?.actors || []).map(a => ({
              id: a.id, preset: a.preset, pos: a.pos, yaw: a.yaw, hp: a.hp, pose: a.pose,
            })),
          });
        }""",
        label,
    )


def frame_sample(page, frames: int = 180) -> dict:
    return page.evaluate(
        """frames => new Promise(resolve => {
          const intervals = [];
          let previous = null;
          const started = performance.now();
          function step(now) {
            if (previous !== null) intervals.push(now - previous);
            previous = now;
            if (intervals.length >= frames) {
              const sorted = [...intervals].sort((a, b) => a - b);
              const pick = q => sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * q))];
              resolve({
                frames,
                elapsedMs: performance.now() - started,
                fps: intervals.length * 1000 / (performance.now() - started),
                medianMs: pick(.50), p95Ms: pick(.95), p99Ms: pick(.99),
                maxMs: sorted[sorted.length - 1], intervals,
              });
              return;
            }
            requestAnimationFrame(step);
          }
          requestAnimationFrame(step);
        })""",
        frames,
    )


def trimmed_state(page) -> dict:
    return page.evaluate(
        """() => {
          const a = window.__ANIME_ARENA__;
          const s = a.state;
          return {
            scene: s.scene_id, tick: s.tick, timeScale: s.time_scale,
            actors: s.actors.map(x => ({
              id: x.id, preset: x.preset, pos: x.pos, yaw: x.yaw, hp: x.hp,
              pose: x.pose, tags: x.tags, target: x.target,
              combat_telemetry: x.combat_telemetry,
            })),
            buildingCount: s.buildings.length,
            brokenBuildings: s.buildings.filter(b => b.integrity < .999)
              .map(b => ({ id: b.id, kind: b.kind, pos: b.pos, integrity: b.integrity })),
            arcs: s.slash_arcs,
            rigidCount: s.rigid_blocks?.length || 0,
            projectileCount: s.projectiles?.length || 0,
          };
        }"""
    )


def webgl_renderer(page) -> dict:
    return page.evaluate(
        """() => {
          const canvas = document.querySelector('canvas');
          const gl = canvas?.getContext('webgl2') || canvas?.getContext('webgl');
          if (!gl) return {available: false};
          const ext = gl.getExtension('WEBGL_debug_renderer_info');
          return {
            available: true,
            vendor: ext ? gl.getParameter(ext.UNMASKED_VENDOR_WEBGL) : gl.getParameter(gl.VENDOR),
            renderer: ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER),
            version: gl.getParameter(gl.VERSION),
            drawingBuffer: [gl.drawingBufferWidth, gl.drawingBufferHeight],
          };
        }"""
    )


def choose_scenario_yaw(page, scenario: str) -> tuple[float, list[float], dict]:
    data = page.evaluate(
        """() => {
          const actors = window.__ANIME_ARENA__.state.actors;
          const player = actors.find(a => a.preset === 'gojo_satoru');
          const target = actors.find(a => a.preset === 'ryomen_sukuna');
          return {player: player.pos, target: target.pos,
            buildings: window.__ANIME_ARENA__.state.buildings};
        }"""
    )
    px, pz = float(data["player"][0]), float(data["player"][2])
    tx, tz = float(data["target"][0]), float(data["target"][2])
    dx, dz = tx - px, tz - pz
    length = math.hypot(dx, dz) or 1.0
    target_dir = (dx / length, dz / length)
    if scenario == "miss":
        direction = (-target_dir[0], -target_dir[1])
    elif scenario == "open":
        direction = max(
            ((1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)),
            key=lambda candidate: candidate[0] * target_dir[0] + candidate[1] * target_dir[1],
        )
    else:
        candidates = []
        for building in data["buildings"]:
            bx, bz = float(building["pos"][0]), float(building["pos"][2])
            vx, vz = bx - px, bz - pz
            distance = math.hypot(vx, vz) or 1.0
            candidates.append((
                (vx / distance) * target_dir[0] + (vz / distance) * target_dir[1],
                distance, (vx / distance, vz / distance),
            ))
        dot, distance, direction = max(candidates, key=lambda item: item[0])
        if dot < math.cos(math.radians(55.0)):
            raise RuntimeError(f"no wall direction inside player hit cone: best dot={dot:.3f}")
    yaw = math.atan2(-direction[0], -direction[1])
    return yaw, [round(direction[0], 6), round(direction[1], 6)], data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8799/")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--label", default="baseline")
    parser.add_argument("--scenario", choices=["auto", "wall", "open", "miss"], default="auto")
    parser.add_argument("--replay-dummy", action="store_true")
    parser.add_argument("--browser-path", type=Path)
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--attack-wait-ms", type=int, default=180)
    args = parser.parse_args()

    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    video_dir = out_dir / f".{args.label}-video-source"
    video_dir.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    result: dict = {
        "label": args.label,
        "startedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "url": add_capture_query(args.url),
        "outDir": str(out_dir),
    }

    browser_path = args.browser_path or find_chrome()
    launch_args = [
        "--ignore-gpu-blocklist",
        "--enable-webgl",
        "--disable-background-timer-throttling",
        "--disable-backgrounding-occluded-windows",
        "--disable-renderer-backgrounding",
    ]
    with sync_playwright() as playwright:
        launch = {
            "headless": not args.headed,
            "args": launch_args,
        }
        if browser_path:
            launch["executable_path"] = str(browser_path)
        browser = playwright.chromium.launch(**launch)
        context = browser.new_context(
            viewport={"width": args.width, "height": args.height},
            device_scale_factor=1,
            record_video_dir=str(video_dir),
            record_video_size={"width": args.width, "height": args.height},
        )
        page = context.new_page()
        ws_messages: list[dict] = []
        page.on("pageerror", lambda exc: errors.append(f"pageerror:{exc}"))
        page.on("console", lambda msg: errors.append(f"console:{msg.text}") if msg.type == "error" else None)
        page.on(
            "response",
            lambda response: errors.append(f"http:{response.status}:{response.url}")
            if response.status >= 400 else None,
        )

        def record_ws(socket) -> None:
            def decoded(payload):
                if isinstance(payload, bytes):
                    try:
                        payload = payload.decode("utf-8")
                    except UnicodeDecodeError:
                        return None
                if isinstance(payload, str):
                    try:
                        return json.loads(payload)
                    except json.JSONDecodeError:
                        return None
                return payload

            def on_sent(payload) -> None:
                value = decoded(payload)
                if isinstance(value, dict):
                    ws_messages.append({"direction": "sent", "payload": value})

            def on_received(payload) -> None:
                value = decoded(payload)
                if isinstance(value, dict):
                    ws_messages.append({"direction": "received", "payload": value})

            socket.on("framesent", on_sent)
            socket.on("framereceived", on_received)

        page.on("websocket", record_ws)
        player_video = page.video
        video_paths: list[tuple[object, str]] = []
        try:
            page.goto(result["url"], wait_until="domcontentloaded", timeout=60000)
            wait_ready(page)

            old_ids = page.evaluate("window.__ANIME_ARENA__.state.actors.map(a => a.id)")
            page.evaluate("window.__ANIME_ARENA__.send({type:'reset'})")
            page.wait_for_function(
                "oldIds => window.__ANIME_ARENA__.state.actors.every(a => !oldIds.includes(a.id))",
                arg=old_ids,
                timeout=15000,
            )
            wait_ready(page)

            page.evaluate("window.__ANIME_ARENA__.setCameraMode('player')")
            page.wait_for_function("window.__ANIME_ARENA__.diagnostics.cameraMode === 'player'")
            if args.replay_dummy:
                page.evaluate("window.__ANIME_ARENA__.send({type:'set_replay_dummy', active:true})")
                page.wait_for_timeout(120)
                result["replayDummy"] = True
            page.wait_for_timeout(250)

            scenario_yaw = None
            if args.scenario != "auto":
                scenario_yaw, scenario_direction, _ = choose_scenario_yaw(page, args.scenario)
                result["scenario"] = args.scenario
                result["scenarioDirection"] = scenario_direction

            result["initial"] = trimmed_state(page)
            result["diagnosticsBefore"] = page.evaluate("window.__ANIME_ARENA__.diagnostics")
            result["webgl"] = webgl_renderer(page)
            result["renderBenchmark"] = page.evaluate("window.__ANIME_ARENA__.benchmarkRender(180)")
            result["frameSample"] = frame_sample(page, 180)

            install_timeline(page)
            page.screenshot(path=str(out_dir / f"{args.label}-player-before.png"))
            mark(page, "before")
            result["attacks"] = []
            launch_seen = False
            for index in range(1 if args.scenario == "miss" else 5):
                if args.scenario != "auto":
                    scenario_yaw, scenario_direction, _ = choose_scenario_yaw(page, args.scenario)
                    page.evaluate(
                        "yaw => window.__ANIME_ARENA__.setPlayerView(yaw, -0.04)",
                        scenario_yaw,
                    )
                    result.setdefault("commandDirections", []).append(scenario_direction)
                page.keyboard.press("j")
                page.wait_for_timeout(args.attack_wait_ms)
                mark(page, f"attack-{index + 1}")
                result["attacks"].append(trimmed_state(page))
                recent_acks = [
                    item["payload"] for item in ws_messages[-80:]
                    if item["direction"] == "received" and item["payload"].get("type") == "ack"
                    and item["payload"].get("action", "").startswith("combo_")
                ]
                if recent_acks and recent_acks[-1].get("action") == "combo_launch":
                    launch_seen = True
                    page.screenshot(path=str(out_dir / f"{args.label}-player-combo4.png"))
                    page.evaluate("window.__ANIME_ARENA__.setCameraMode('fixed')")
                    page.wait_for_function("window.__ANIME_ARENA__.diagnostics.cameraMode === 'fixed'")
                    page.wait_for_timeout(180)
                    result["fixedDiagnostics"] = page.evaluate("window.__ANIME_ARENA__.diagnostics")
                    page.screenshot(path=str(out_dir / f"{args.label}-side-combo4.png"))
                    mark(page, "launch-side")
                    break

            if not launch_seen:
                page.evaluate("window.__ANIME_ARENA__.setCameraMode('fixed')")
                page.wait_for_function("window.__ANIME_ARENA__.diagnostics.cameraMode === 'fixed'")
                page.wait_for_timeout(180)
                page.screenshot(path=str(out_dir / f"{args.label}-side-after.png"))

            if launch_seen:
                try:
                    page.wait_for_function(
                        """() => window.__ANIME_ARENA__.state.actors.some((actor) => {
                          const c = actor.combat_telemetry;
                          return Boolean(c?.first_wall_impact || c?.landing);
                        })""",
                        timeout=12000,
                    )
                except PlaywrightTimeoutError:
                    result["impactWaitTimedOut"] = True
                page.screenshot(path=str(out_dir / f"{args.label}-side-impact.png"))
                mark(page, "impact")
                try:
                    page.wait_for_function(
                        """() => window.__ANIME_ARENA__.state.actors.some(
                          (actor) => Boolean(actor.combat_telemetry?.landing)
                        )""",
                        timeout=12000,
                    )
                except PlaywrightTimeoutError:
                    result["landingWaitTimedOut"] = True
            mark(page, "settled")
            page.screenshot(path=str(out_dir / f"{args.label}-side-after.png"))
            page.evaluate("window.__ANIME_ARENA__.setCameraMode('player')")
            page.wait_for_function("window.__ANIME_ARENA__.diagnostics.cameraMode === 'player'")
            page.wait_for_timeout(120)
            page.screenshot(path=str(out_dir / f"{args.label}-player-after.png"))

            result["final"] = trimmed_state(page)
            result["diagnosticsAfter"] = page.evaluate("window.__ANIME_ARENA__.diagnostics")
            result["timeline"] = page.evaluate(
                """() => {
                  const cap = window.__FIRST_PUNCH_CAPTURE__;
                  clearInterval(cap.timer);
                  return {started: cap.started, samples: cap.samples, marks: cap.marks};
                }"""
            )
            result["observedCombos"] = sorted({
                int(arc["combo"])
                for sample in result["timeline"]["samples"]
                for arc in sample.get("arcs", [])
                if arc.get("combo") is not None
            })
            result["launchSeen"] = launch_seen
            result["ackActions"] = [
                item["payload"]["action"] for item in ws_messages
                if item["direction"] == "received"
                and item["payload"].get("type") == "ack"
                and str(item["payload"].get("action", "")).startswith("combo_")
            ]
            result["observedCombos"] = sorted(set(result["observedCombos"]) | {
                int(item["payload"].get("combo_step", 1)) - 1
                for item in ws_messages
                if item["direction"] == "received"
                and item["payload"].get("type") == "ack"
                and str(item["payload"].get("action", "")).startswith("combo_")
            })
            result["acks"] = [
                item["payload"] for item in ws_messages
                if item["direction"] == "received"
                and item["payload"].get("type") in {"ack", "error"}
            ]
            result["errors"] = list(dict.fromkeys(errors))
            result["completedAt"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
            (out_dir / f"{args.label}.json").write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        finally:
            context.close()
            video_paths = [(player_video, "mixed-views.webm")]
            browser.close()

        for source, name in video_paths:
            try:
                rendered = source.path() if source else None
                if rendered and Path(rendered).is_file():
                    shutil.copy2(rendered, out_dir / f"{args.label}-{name}")
                else:
                    errors.append(f"video:{name}:missing")
            except Exception as exc:
                errors.append(f"video:{name}:{exc}")

    result["errors"] = list(dict.fromkeys(errors))
    result["artifacts"] = sorted(path.name for path in out_dir.iterdir() if path.is_file())
    (out_dir / f"{args.label}.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    shutil.rmtree(video_dir, ignore_errors=True)
    print(json.dumps({k: result[k] for k in ("label", "outDir", "observedCombos", "artifacts", "errors")}, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
