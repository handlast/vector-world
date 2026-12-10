"""Capture a Shinjuku wall-run and a destroyed-facade failure in the live UI."""
from __future__ import annotations

import argparse
import json
import math
import shutil
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from capture_first_punch import (
    find_chrome,
    frame_sample,
    webgl_renderer,
)


ROOT = Path(__file__).resolve().parent.parent


def capture_url(url: str) -> str:
    split = urlsplit(url)
    query = dict(parse_qsl(split.query, keep_blank_values=True))
    query.update({"scene": "shinjuku_ruins", "capture": "1", "play": "1"})
    return urlunsplit((split.scheme, split.netloc, split.path or "/", urlencode(query), split.fragment))


def wait_ready(page) -> None:
    page.wait_for_function(
        """() => {
          const a = window.__ANIME_ARENA__;
          return Boolean(a?.ready && a.diagnostics.webgl
            && a.diagnostics.vectorEngine.ready
            && a.state?.scene_id === 'shinjuku_ruins'
            && a.state.actors?.some(x => x.preset === 'gojo_satoru'));
        }""",
        timeout=60000,
    )


def actor(page, preset: str = "gojo_satoru") -> dict:
    value = page.evaluate(
        "preset => window.__ANIME_ARENA__.state.actors.find(a => a.preset === preset)",
        preset,
    )
    if value is None:
        raise RuntimeError(f"actor missing: {preset}")
    return value


def building(page, x: float, z: float) -> dict:
    value = page.evaluate(
        """([x, z]) => window.__ANIME_ARENA__.state.buildings.find(
          b => Math.abs(b.pos[0] - x) < .01 && Math.abs(b.pos[2] - z) < .01
        )""",
        [x, z],
    )
    if value is None:
        raise RuntimeError(f"building missing at {x},{z}")
    return value


def reset_and_freeze(page) -> None:
    wait_ready(page)
    old_ids = page.evaluate("window.__ANIME_ARENA__.state.actors.map(a => a.id)")
    page.evaluate("window.__ANIME_ARENA__.send({type:'reset'})")
    page.wait_for_function(
        "ids => window.__ANIME_ARENA__.state.actors.every(a => !ids.includes(a.id))",
        arg=old_ids,
        timeout=15000,
    )
    wait_ready(page)
    page.evaluate("window.__ANIME_ARENA__.send({type:'set_replay_dummy',active:true})")
    page.wait_for_function(
        """() => window.__ANIME_ARENA__.state.actors.some(
          a => a.preset === 'ryomen_sukuna' && a.player_controlled
        )""",
        timeout=10000,
    )
    page.evaluate("window.__ANIME_ARENA__.setCameraMode('player')")
    page.wait_for_function("window.__ANIME_ARENA__.diagnostics.cameraMode === 'player'")


def set_yaw(page, dx: float, dz: float) -> float:
    yaw = math.atan2(-dx, -dz)
    page.evaluate("yaw => window.__ANIME_ARENA__.setPlayerView(yaw, -0.04)", yaw)
    return yaw


def move_to_waypoint(page, target_x: float, target_z: float, timeout_ms: int = 24000) -> dict:
    deadline = time.monotonic() + timeout_ms / 1000.0
    page.keyboard.down("w")
    last = None
    try:
        while time.monotonic() < deadline:
            current = actor(page)
            x, z = current["pos"][0], current["pos"][2]
            distance = math.hypot(target_x - x, target_z - z)
            last = current
            if distance < 1.2:
                return current
            set_yaw(page, target_x - x, target_z - z)
            page.wait_for_timeout(80)
        raise RuntimeError(f"waypoint timeout {target_x},{target_z}; last={last}")
    finally:
        page.keyboard.up("w")


def approach_wall(page, wall_x: float, z: float) -> tuple[dict, float]:
    deadline = time.monotonic() + 8.0
    yaw = set_yaw(page, 1.0, 0.0)
    page.keyboard.down("w")
    previous_x = actor(page)["pos"][0]
    stalled = 0
    try:
        while time.monotonic() < deadline:
            current = actor(page)
            x = current["pos"][0]
            if x > wall_x - 2.35:
                return current, yaw
            stalled = stalled + 1 if abs(x - previous_x) < 0.025 else 0
            previous_x = x
            if stalled >= 8:
                return current, yaw
            page.wait_for_timeout(80)
        raise RuntimeError(f"wall approach timeout; actor={current}")
    finally:
        page.keyboard.up("w")


def install_timeline(page) -> None:
    page.evaluate(
        """() => {
          const arena = window.__ANIME_ARENA__;
          const cap = window.__WALL_RUN_CAPTURE__ = {
            started: performance.now(), samples: [], marks: [],
          };
          cap.timer = setInterval(() => {
            const s = arena.state;
            if (!s) return;
            cap.samples.push({
              wallMs: performance.now(), tick: s.tick, serverTime: s.server_time,
              actors: s.actors.map(a => ({
                id: a.id, preset: a.preset, pos: a.pos, pose: a.pose,
                traverse: a.traverse, support_point: a.support_point,
              })),
            });
          }, 32);
        }"""
    )


def mark(page, label: str) -> None:
    page.evaluate(
        """label => {
          const cap = window.__WALL_RUN_CAPTURE__;
          const a = window.__ANIME_ARENA__.state.actors.find(x => x.preset === 'gojo_satoru');
          cap.marks.push({label, wallMs: performance.now(), tick: window.__ANIME_ARENA__.state.tick,
                          pos: a?.pos, traverse: a?.traverse});
        }""",
        label,
    )


def finish_timeline(page) -> dict:
    return page.evaluate(
        """() => {
          const cap = window.__WALL_RUN_CAPTURE__;
          clearInterval(cap.timer);
          return {started: cap.started, samples: cap.samples, marks: cap.marks};
        }"""
    )


def ws_acks(messages: list[dict], command: str | None = None) -> list[dict]:
    values = [
        item["payload"] for item in messages
        if item["direction"] == "received" and item["payload"].get("type") == "ack"
    ]
    return [value for value in values if command is None or value.get("command") == command]


def facade_acks(messages: list[dict]) -> list[dict]:
    return [
        value for value in ws_acks(messages)
        if "replay_only" in value and "destroyed" in value
    ]


def attach_page(context, url: str, errors: list[str], messages: list[dict]):
    page = context.new_page()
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
                payload = payload.decode("utf-8", errors="replace")
            if isinstance(payload, str):
                try:
                    return json.loads(payload)
                except json.JSONDecodeError:
                    return None
            return payload

        socket.on("framesent", lambda payload: messages.append({
            "direction": "sent", "payload": decoded(payload),
        }) if isinstance(decoded(payload), dict) else None)
        socket.on("framereceived", lambda payload: messages.append({
            "direction": "received", "payload": decoded(payload),
        }) if isinstance(decoded(payload), dict) else None)

    page.on("websocket", record_ws)
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    return page


def navigate_to_wall(page, box: dict) -> tuple[dict, float]:
    move_to_waypoint(page, 50.0, -4.0)
    move_to_waypoint(page, 50.0, box["pos"][2])
    wall_x = float(box["pos"][0]) - float(box["size"][0]) * 0.5
    return approach_wall(page, wall_x, float(box["pos"][2]))


def destroy_gap(page, messages: list[dict], box: dict, current_y: float) -> dict:
    wall_x = float(box["pos"][0]) - float(box["size"][0]) * 0.5
    z = float(box["pos"][2])
    points = [
        [wall_x, current_y + 1.0 + row * 3.2, z + offset]
        for row in (0, 1)
        for offset in (-6.0, -3.0, 0.0, 3.0, 6.0)
    ]
    page.evaluate(
        "payload => window.__ANIME_ARENA__.send(payload)",
        {"type": "destroy_replay_facade", "points": points, "radius": 1.25},
    )
    for _ in range(30):
        page.wait_for_timeout(100)
        ack = next(
            (value for value in reversed(facade_acks(messages))),
            None,
        )
        if ack is not None:
            return ack
    return {"ok": False, "reason": "ack_timeout"}


def run_view(browser, args, scenario: str, view: str, building_xy: tuple[float, float]) -> dict:
    out_dir = args.out_dir.resolve()
    source_dir = out_dir / f".{args.label}-{scenario}-{view}-video"
    source_dir.mkdir(parents=True, exist_ok=True)
    context = browser.new_context(
        viewport={"width": args.width, "height": args.height},
        device_scale_factor=1,
        record_video_dir=str(source_dir),
        record_video_size={"width": args.width, "height": args.height},
    )
    errors: list[str] = []
    messages: list[dict] = []
    page = attach_page(context, capture_url(args.url), errors, messages)
    video = page.video
    result: dict = {}
    try:
        reset_and_freeze(page)
        box = building(page, *building_xy)
        wall, yaw = navigate_to_wall(page, box)
        initial_floor = float(wall["pos"][1])
        if view == "player":
            # Look along the facade instead of into the nearest vector cell.
            yaw = set_yaw(page, 1.0, -0.06)
        install_timeline(page)
        page.screenshot(path=str(out_dir / f"{args.label}-{scenario}-{view}-wall-before.png"))
        mark(page, "wall-before")
        if view == "fixed":
            page.evaluate("window.__ANIME_ARENA__.setCameraMode('fixed')")
            page.wait_for_function("window.__ANIME_ARENA__.diagnostics.cameraMode === 'fixed'")
            page.evaluate(
                "payload => window.__ANIME_ARENA__.send(payload)",
                {"type": "player_control", "actor_id": wall["id"], "active": True, "yaw": yaw},
            )
            height = float(box["size"][1])
            z = float(box["pos"][2])
            page.evaluate(
                "([eye,target]) => window.__ANIME_ARENA__.setFixedCameraPose(eye,target)",
                [[float(box["pos"][0]) - 34.0, height * 0.72, z + 38.0],
                 [float(box["pos"][0]) - float(box["size"][0]) * 0.5, height * 0.5, z]],
            )
            page.wait_for_timeout(250)
        else:
            page.keyboard.down("w")
            page.keyboard.down("Shift")

        gap_ack = None
        gap_requested = False
        gap_triggered = False
        peak = float(wall["pos"][1])
        mid_captured = False
        deadline = time.monotonic() + args.timeout
        while time.monotonic() < deadline:
            if view == "fixed":
                if not gap_triggered:
                    page.evaluate(
                        "payload => window.__ANIME_ARENA__.send(payload)",
                        {"type": "player_traverse", "actor_id": wall["id"], "forward": 1.0,
                         "strafe": 0.0, "yaw": yaw},
                    )
                page.wait_for_timeout(1160 if not gap_triggered else 140)
            else:
                page.wait_for_timeout(120)
            current = actor(page)
            peak = max(peak, float(current["pos"][1]))
            traverse = current.get("traverse") or {}
            if not mid_captured and traverse.get("steps", 0) >= 2 and float(current["pos"][1]) > 6.0:
                page.screenshot(path=str(out_dir / f"{args.label}-{scenario}-{view}-midwall.png"))
                mark(page, "midwall")
                mid_captured = True
            if (scenario == "gap" and not gap_requested and traverse.get("steps", 0) >= 2
                    and float(current["pos"][1]) > initial_floor + 10.0):
                gap_requested = True
                gap_ack = destroy_gap(page, messages, box, float(current["pos"][1]))
                gap_triggered = bool(gap_ack.get("ok") and gap_ack.get("destroyed", 0) > 0)
                if view == "player":
                    page.keyboard.up("Shift")
                page.screenshot(path=str(out_dir / f"{args.label}-{scenario}-{view}-gap.png"))
                mark(page, "gap")
            if scenario in ("full", "chain") and traverse.get("landed") == "roof" and not traverse.get("active"):
                break
            if (scenario == "gap" and gap_triggered and not traverse.get("active")
                    and float(current["pos"][1]) <= initial_floor + 0.15):
                break
        chain = None
        if scenario == "chain":
            if view != "player":
                raise RuntimeError("chain capture requires the player keyboard view")
            page.keyboard.up("Shift")
            page.keyboard.up("w")
            page.screenshot(path=str(out_dir / f"{args.label}-{scenario}-{view}-roof.png"))
            mark(page, "roof")
            # Stage on the ray from the live target toward the southwest
            # tower, using its current frozen position rather than a guessed
            # arena coordinate. The next fourth punch therefore has a real
            # first facade directly down its launch lane.
            target = actor(page, "ryomen_sukuna")
            wall_center = (-56.0, -56.0)
            dx = wall_center[0] - target["pos"][0]
            dz = wall_center[1] - target["pos"][2]
            length = math.hypot(dx, dz) or 1.0
            stage = (
                target["pos"][0] - dx / length * 8.0,
                target["pos"][2] - dz / length * 8.0,
            )
            move_to_waypoint(page, *stage, timeout_ms=26000)
            page.wait_for_function(
                """() => {
                  const a = window.__ANIME_ARENA__.state.actors.find(x => x.preset === 'gojo_satoru');
                  return a && a.pos[1] < 2.0;
                }""",
                timeout=8000,
            )
            page.screenshot(path=str(out_dir / f"{args.label}-{scenario}-{view}-approach.png"))
            mark(page, "approach")
            combo_acks = []
            for index in range(4):
                target = actor(page, "ryomen_sukuna")
                me = actor(page)
                set_yaw(page, target["pos"][0] - me["pos"][0], target["pos"][2] - me["pos"][2])
                page.keyboard.press("j")
                page.wait_for_timeout(190)
                mark(page, f"combo-{index + 1}")
                combo_acks = ws_acks(messages, "player_attack")
            page.screenshot(path=str(out_dir / f"{args.label}-{scenario}-{view}-combo4.png"))
            page.wait_for_function(
                """() => window.__ANIME_ARENA__.state.actors.some(a => {
                  const t = a.combat_telemetry;
                  return Boolean(t?.first_wall_impact || t?.landing);
                })""",
                timeout=16000,
            )
            page.screenshot(path=str(out_dir / f"{args.label}-{scenario}-{view}-impact.png"))
            mark(page, "impact")
            page.evaluate("window.__ANIME_ARENA__.setCameraMode('fixed')")
            page.wait_for_function("window.__ANIME_ARENA__.diagnostics.cameraMode === 'fixed'")
            page.wait_for_timeout(250)
            page.screenshot(path=str(out_dir / f"{args.label}-{scenario}-{view}-side-impact.png"))
            mark(page, "side-impact")
            try:
                page.wait_for_function(
                    """() => window.__ANIME_ARENA__.state.actors.some(
                      a => Boolean(a.combat_telemetry?.landing)
                    )""",
                    timeout=14000,
                )
            except PlaywrightTimeoutError:
                page.evaluate("window.__ANIME_ARENA__.diagnostics")
            page.screenshot(path=str(out_dir / f"{args.label}-{scenario}-{view}-side-settled.png"))
            mark(page, "side-settled")
            chain = {
                "comboAcks": combo_acks,
                "wallImpact": next(
                    (a.get("combat_telemetry", {}).get("first_wall_impact")
                     for a in page.evaluate("window.__ANIME_ARENA__.state.actors") if a.get("combat_telemetry", {}).get("first_wall_impact")),
                    None,
                ),
                "finalActors": page.evaluate("window.__ANIME_ARENA__.state.actors"),
            }
        final = actor(page)
        page.screenshot(path=str(out_dir / f"{args.label}-{scenario}-{view}-final.png"))
        mark(page, "final")
        sample = frame_sample(page, args.frames)
        timeline = finish_timeline(page)
        heights = [
            float(state["pos"][1])
            for entry in timeline["samples"]
            for state in entry.get("actors", ())
            if state.get("preset") == "gojo_satoru"
        ]
        result = {
            "scenario": scenario,
            "view": view,
            "building": box,
            "wallApproach": wall,
            "final": final,
            "peak": round(peak, 3),
            "maxSampleHeight": round(max(heights), 3) if heights else None,
            "gapAck": gap_ack,
            "gapTriggered": gap_triggered,
            "frameSample": sample,
            "webgl": webgl_renderer(page),
            "traverseAcks": ws_acks(messages, "player_traverse"),
            "facadeAcks": facade_acks(messages),
            "chain": chain,
            "timeline": timeline,
            "errors": list(dict.fromkeys(errors)),
        }
    finally:
        if view == "player":
            page.keyboard.up("Shift")
            page.keyboard.up("w")
        context.close()
        rendered = video.path() if video else None
        if rendered and Path(rendered).is_file():
            target = out_dir / f"{args.label}-{scenario}-{view}.webm"
            shutil.copy2(rendered, target)
            result["video"] = str(target)
        else:
            result["video"] = None
            errors.append("video:missing")
        shutil.rmtree(source_dir, ignore_errors=True)
        result["errors"] = list(dict.fromkeys(errors))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8799/")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--label", default="m2-wallrun")
    parser.add_argument("--scenario", choices=("full", "gap", "chain"), default="full")
    parser.add_argument("--view", choices=("player", "fixed", "both"), default="both")
    parser.add_argument("--browser-path", type=Path)
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--frames", type=int, default=180)
    parser.add_argument("--timeout", type=float, default=24.0)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    browser_path = args.browser_path or find_chrome()
    launch_args = [
        "--ignore-gpu-blocklist", "--enable-webgl",
        "--disable-background-timer-throttling",
        "--disable-backgrounding-occluded-windows",
        "--disable-renderer-backgrounding",
    ]
    result = {
        "label": args.label,
        "scenario": args.scenario,
        "startedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "url": capture_url(args.url),
        "runs": [],
    }
    with sync_playwright() as playwright:
        launch = {"headless": not args.headed, "args": launch_args}
        if browser_path:
            launch["executable_path"] = str(browser_path)
        browser = playwright.chromium.launch(**launch)
        try:
            views = ("player", "fixed") if args.view == "both" else (args.view,)
            for view in views:
                result["runs"].append(run_view(browser, args, args.scenario, view, (68.0, 18.0)))
        finally:
            browser.close()
    result["completedAt"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    result["errors"] = sorted({error for run in result["runs"] for error in run.get("errors", [])})
    result["artifacts"] = sorted(path.name for path in args.out_dir.iterdir() if path.is_file())
    (args.out_dir / f"{args.label}.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({
        "label": args.label,
        "scenario": args.scenario,
        "peaks": [run["peak"] for run in result["runs"]],
        "errors": result["errors"],
        "artifacts": result["artifacts"],
    }, ensure_ascii=False, indent=2))
    return 0 if not result["errors"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
