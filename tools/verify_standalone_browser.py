"""Spin up this checkout, then exercise its real WebSocket inside Chromium."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.parse import urlsplit

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

ROOT = Path(__file__).resolve().parent.parent


def watch_slash_frames(page):
    # Sample submitted Three frames inside the page, not across Playwright
    # round trips: at default motion the sweep lasts only a few hundred ms.
    page.evaluate("""() => {
      const trace = { frames: [], drewBlade: false, finalEmpty: 0 };
      window.__vectorABBladeTrace = trace;
      let lastFrame = -1;
      function sample() {
        if (window.__vectorABBladeTrace !== trace) return;
        const render = window.__ANIME_ARENA__.diagnostics, ab = render.skillAB;
        if (ab?.active && render.renderedFrames !== lastFrame) {
          lastFrame = render.renderedFrames;
          const blades = ab.bladeFronts?.filter(front => front.visible) ?? [];
          trace.frames.push({
            phase: ab.phase, age: ab.bladeAgeMs ?? null, blades,
            lanes: ab.visibleLaneCount,
          });
          if (ab.phase === 'resolved') {
            if (blades.length) {
              trace.drewBlade = true;
              trace.finalEmpty = 0;
            } else if (trace.drewBlade) {
              trace.finalEmpty += 1;
            }
          }
        }
        if (trace.finalEmpty < 2 && trace.frames.length < 360)
          requestAnimationFrame(sample);
      }
      sample();
    }""")


def assert_traveling_slash(page, lanes):
    try:
        page.wait_for_function(
            "window.__vectorABBladeTrace?.finalEmpty >= 2", timeout=10000,
        )
    except PlaywrightTimeoutError as error:
        tail = page.evaluate("window.__vectorABBladeTrace?.frames.slice(-8)")
        raise AssertionError(f"Never observed a drawn blade followed by cleanup: {tail}") from error
    frames = page.evaluate("window.__vectorABBladeTrace.frames")
    assert any(frame["phase"] == "windup" for frame in frames), frames
    assert all(not frame["blades"] for frame in frames if frame["phase"] != "resolved"), frames
    assert all(frame["lanes"] == 0 for frame in frames if frame["phase"] == "resolved"), +        "Release still draws the full-length lane guides"
    moving = [frame for frame in frames if frame["blades"]]
    assert len(moving) >= 2, moving
    assert all(frame["age"] is not None for frame in moving), moving
    by_lane = {lane["id"]: lane for lane in lanes}
    span_ratios = []
    for frame in moving:
        assert {front["id"] for front in frame["blades"]} == set(by_lane), frame
        assert len(frame["blades"]) == len(lanes), frame
        for front in frame["blades"]:
            assert all(math.isfinite(x) for x in (*front["start"], *front["end"])), front
            span_ratio = front["spanAlongPath"] / front["pathLength"]
            # The visible blade may drag a small wake but must not occupy much
            # of the planned lane at any one instant like a sustained beam.
            assert 0 < span_ratio <= 0.30, front
            assert 0 < math.dist(front["start"], front["end"]) <= 0.30 * front["pathLength"], front
            span_ratios.append(span_ratio)

    def center(front):
        return tuple((start + end) * 0.5 for start, end in zip(front["start"], front["end"]))

    displacements = []
    for lane_id, lane in by_lane.items():
        observed = [next(front for front in frame["blades"] if front["id"] == lane_id) for frame in moving]
        first, last = observed[0], observed[-1]
        origin, tip = lane["points"][0], lane["points"][-1]
        assert last["progress"] > first["progress"], observed
        assert math.dist(center(last), origin) > math.dist(center(first), origin), observed
        assert math.dist(center(last), tip) < math.dist(center(first), tip), observed
        displacement = math.dist(center(first), center(last)) / first["pathLength"]
        assert displacement > 0.08, observed
        displacements.append(displacement)
    return {
        "visible_frames": len(moving),
        "max_span_ratio": round(max(span_ratios), 3),
        "min_travel_ratio": round(min(displacements), 3),
        "cleared": True,
    }


def verify_skill_ab(page, ws):
    """Run the two trials through their actual UI and the live WebSocket."""
    page.locator("#ab-toggle").click()
    reports = {}
    for variant, lane_count in (("basic", 1), ("spread", 3)):
        page.locator(f"#ab-setup-{variant}").click()
        page.wait_for_function("""variant => {
          const arena = window.__ANIME_ARENA__;
          const ab = arena.state?.skill_ab;
          return ab?.variant === variant && ab.phase === "ready"
              && arena.diagnostics.vectorEngine.ready;
        }""", arg=variant, timeout=30000)
        before = page.evaluate("""() => {
          const s = window.__ANIME_ARENA__.state, ab = s.skill_ab;
          const caster = s.actors.find(actor => actor.id === ab.caster_id);
          const target = s.actors.find(actor => actor.id === ab.target_id);
          return {
            caster: caster ? [caster.preset, caster.pos, caster.yaw] : null,
            target: target ? [target.preset, target.pos, target.yaw] : null,
            target_hp: target?.hp,
            props: ab.props.map(p => [p.id, p.pos, p.state]),
            components: ab.components,
            vector_changes: window.__ANIME_ARENA__.diagnostics.vectorEngine.envDestroyed,
          };
        }""")
        assert before["caster"] and before["target"], before
        assert before["props"] and all(p[2] == "intact" for p in before["props"]), before
        page.wait_for_function("""count => {
          const arena = window.__ANIME_ARENA__;
          const ab = arena.state?.skill_ab, overlay = arena.diagnostics.skillAB;
          return ab?.phase === "ready" && ab.lanes.length === count
              && overlay?.visibleLaneCount === count && overlay.cameraEye?.length === 3;
        }""", arg=lane_count, timeout=15000)
        ready_frame = page.evaluate("window.__ANIME_ARENA__.diagnostics.renderedFrames")
        page.wait_for_function(
            "n => window.__ANIME_ARENA__.diagnostics.renderedFrames > n",
            arg=ready_frame, timeout=10000,
        )
        lanes = page.evaluate("window.__ANIME_ARENA__.state.skill_ab.lanes")
        view = page.evaluate("""() => {
            const d = window.__ANIME_ARENA__.diagnostics.skillAB;
            return [d.cameraMode, d.cameraEye, d.cameraFov];
        }""")
        assert view[0] == "fixed" and len(view[1]) == 3, view
        assert all(len(lane["points"]) >= 2 and lane["radius"] > 0 for lane in lanes), lanes
        assert len({tuple(lane["points"][-1]) for lane in lanes}) == lane_count, lanes
        watch_slash_frames(page)
        def is_windup(frame):
            if not isinstance(frame, str):
                return False
            phase = json.loads(frame).get("skill_ab") or {}
            return phase.get("variant") == variant and phase.get("phase") == "windup"
        # Latch the actual server frame: on a slow headless renderer the
        # short wind-up can otherwise begin and end between two RAF polls.
        with ws.expect_event("framereceived", predicate=is_windup, timeout=15000) as windup:
            page.locator("#ab-cast").click()
        assert json.loads(windup.value)["skill_ab"]["lanes"] == lanes
        page.wait_for_function(
            "window.__ANIME_ARENA__.state?.skill_ab?.phase === 'resolved'", timeout=15000
        )
        if variant == "spread":
            # The authoritative result arrives as JSON just before VEC1.
            page.wait_for_function("""before =>
              window.__ANIME_ARENA__.diagnostics.vectorEngine.envDestroyed > before
            """, arg=before["vector_changes"], timeout=10000)
        finished = page.evaluate("""() => {
          const s = window.__ANIME_ARENA__.state, ab = s.skill_ab;
          const target = s.actors.find(actor => actor.id === ab.target_id);
          return { result: ab.result, target_hp: target?.hp, props: ab.props, lanes: ab.lanes,
                   destroyed: window.__ANIME_ARENA__.diagnostics.vectorEngine.envDestroyed };
        }""")
        outcome = finished["result"]
        assert finished["lanes"] == lanes, "Release changed the locked server geometry"
        blade = assert_traveling_slash(page, lanes)
        assert abs(before["target_hp"] - finished["target_hp"] - outcome["damage"]) <= 0.05, finished
        for prop_id in outcome["damaged_props"]:
            assert any(p["id"] == prop_id and p["state"] == "damaged" for p in finished["props"]), finished
        reports[variant] = {"before": before, "endpoints": [lane["points"][-1] for lane in lanes],
                            "outcome": outcome, "destroyed": finished["destroyed"] - before["vector_changes"],
                            "view": view, "blade": blade}
    a, b = reports["basic"], reports["spread"]
    assert a["view"] == b["view"], (a["view"], b["view"])
    for key in ("caster", "target", "props"):
        assert a["before"][key] == b["before"][key], (key, a["before"], b["before"])
    assert set(b["before"]["components"]) - set(a["before"]["components"]) == {"multicast_split"}
    assert a["outcome"]["target"] == "miss" and a["outcome"]["damage"] == 0, a
    assert b["outcome"]["target"] == "hit" and b["outcome"]["damage"] == 90, b
    assert not a["outcome"]["damaged_props"], a
    assert a["outcome"]["lane_outcomes"]["center"]["cut_vectors"] == 0, a
    assert b["outcome"]["hit_lanes"] == ["right"], b
    assert b["outcome"]["damaged_props"] == ["building-0", "building-1"], b
    assert {key: value["cut_vectors"] for key, value in b["outcome"]["lane_outcomes"].items()} == {
        "left": 33, "center": 0, "right": 33,
    }, b
    assert b["destroyed"] > a["destroyed"], (a, b)
    page.locator("#ab-exit").click()
    page.wait_for_function("""() => {
      const arena = window.__ANIME_ARENA__;
      return arena.state?.skill_ab === null && arena.diagnostics.vectorEngine.ready;
    }""", timeout=30000)
    return {k: {"lanes": len(v["endpoints"]), **v["outcome"], "blade": v["blade"]}
            for k, v in reports.items()}


def wait_for_controlled_protagonist(page, preset):
    return page.wait_for_function("""preset => {
      const arena = window.__ANIME_ARENA__;
      if (!arena?.state) return false;
      const d = arena.diagnostics, fp = d.firstPerson;
      const actor = arena.state.actors.find(a => a.id === d.playerActorId);
      if (d.cameraMode !== "player" || !fp.handsVisible || actor?.preset !== preset
          || !actor.player_controlled || !fp.cameraEye?.every(Number.isFinite)) return false;
      const [eyeX, eyeY, eyeZ] = fp.cameraEye, [actorX, floorY, actorZ] = actor.pos;
      return Math.hypot(eyeX - actorX, eyeZ - actorZ) < 1.0 && eyeY > floorY + 0.35
        && arena.state.actors.filter(a => a.player_controlled).length === 1
        ? actor.id : false;
    }""", arg=preset, timeout=12000).json_value()


def check_hand_meshes(first_person):
    hands = first_person["handMeshes"]
    assert set(hands) == {"left", "right"}, hands
    for side, hand in hands.items():
        assert hand["visible"] and hand["meshCount"] >= 8, (side, hand)
        assert len(hand["palmNdc"]) == 3 and all(abs(c) < 1.0 for c in hand["palmNdc"]), (side, hand)
        assert all(finger in hand["fingerCurl"] for finger in ("thumb", "index", "middle", "ring", "pinky")), hand
    assert math.dist(hands["left"]["palmNdc"], hands["right"]["palmNdc"]) > 0.05, hands
    return hands


def actual_player_chant(payload, actor_id, skill):
    chant = payload.get("director", {}).get("chant") or {}
    # Manual director cast IDs are integers. The AI-only observed cues use
    # string IDs and are not evidence that the pressed skill was accepted.
    return chant if (
        type(chant.get("id")) is int and chant.get("skill") == skill
        and chant.get("caster_id") == actor_id
    ) else None


def request_player_hand_sign(page, ws, actor_id, key, skill):
    def announced_cast(raw):
        chant = actual_player_chant(json.loads(raw), actor_id, skill) if isinstance(raw, str) else None
        return chant is not None and not chant.get("released")

    # Listen in the actual socket before pressing the gameplay key; a local
    # animation by itself is not evidence of an accepted player cast.
    rejected = []
    def collect_denial(raw):
        if isinstance(raw, str):
            payload = json.loads(raw)
            if payload.get("type") == "ack" and payload.get("ok") is False:
                rejected.append(payload.get("reason"))
    ws.on("framereceived", collect_denial)
    try:
        with ws.expect_event("framereceived", predicate=announced_cast, timeout=15000):
            page.keyboard.press(key)
    except PlaywrightTimeoutError as error:
        raise AssertionError(f"No authoritative {skill} windup for {actor_id}; denials={rejected}") from error
    finally:
        ws.remove_listener("framereceived", collect_denial)


def verify_fresh_player_spells(browser, observe_page, sockets, url):
    reports = {}
    # Start separate real rounds to avoid inheriting AI domain burnout from
    # the preceding city/camera checks or from the other comparison cast.
    page = browser.new_page(viewport={"width": 600, "height": 380})
    observe_page(page)
    for key, skill, gesture in (("2", "reversal_red", "sign_red"), ("3", "hollow_purple", "sign_purple")):
        page.goto(f"{url}?play=1", wait_until="domcontentloaded", timeout=30000)
        actor_id = wait_for_controlled_protagonist(page, "gojo_satoru")
        guard = check_hand_meshes(page.evaluate("window.__ANIME_ARENA__.diagnostics.firstPerson"))
        page.evaluate("""expected => {
          const sample = { signing: null, release: null, finished: false, caption: false };
          window.__fpsReleaseTrace = sample;
          const watch = () => {
            if (window.__fpsReleaseTrace !== sample || sample.finished) return;
            const a = window.__ANIME_ARENA__, fp = a.diagnostics.firstPerson;
            if (fp.actorId === expected.actor && fp.handGesture === expected.gesture
                && fp.handPose?.source === "director") {
              if (fp.handPose.stage === "release") sample.release = fp;
              if (fp.handPose.stage === "windup") {
                sample.caption ||= Boolean(document.querySelector('.anime-chant-overlay.active .chant-beats-stack')
                  ?.textContent.trim());
                if (fp.handPose.progress >= expected.progress) sample.signing = fp;
              }
            }
            requestAnimationFrame(watch);
          };
          requestAnimationFrame(watch);
        }""", {"actor": actor_id, "gesture": gesture, "progress": 0.25 if key == "3" else 0.0})

        def released(raw):
            chant = actual_player_chant(json.loads(raw), actor_id, skill) if isinstance(raw, str) else None
            return chant is not None and chant.get("released") is True

        with sockets[-1].expect_event("framereceived", predicate=released, timeout=30000):
            request_player_hand_sign(page, sockets[-1], actor_id, key, skill)
        signing = page.evaluate("window.__fpsReleaseTrace.signing")
        if signing is None:
            signing = page.wait_for_function("window.__fpsReleaseTrace.signing || false", timeout=5000).json_value()
        hands = check_hand_meshes(signing)
        if key == "2":
            curl = hands["right"]["fingerCurl"]
            assert curl["middle"] - curl["index"] > 0.65, curl
        else:
            assert all(abs(hands[side]["mount"][0]) < abs(guard[side]["mount"][0]) - 0.025
                       for side in ("left", "right")), (guard, hands)
        # On software WebGL a short release pose may fall between submitted
        # frames. Keep that observation distinct from the mandatory real
        # windup/both palms and the independent authoritative release packet.
        try:
            rendered_release = page.wait_for_function(
                "window.__fpsReleaseTrace.release || false", timeout=2800,
            ).json_value()
        except PlaywrightTimeoutError:
            rendered_release = None
        if rendered_release is not None:
            check_hand_meshes(rendered_release)
        caption = page.evaluate("window.__fpsReleaseTrace.finished = true; window.__fpsReleaseTrace.caption")
        reports[skill] = {"gesture": gesture, "server_released": True,
                          "chant_caption_rendered": caption,
                          "release_pose_rendered": rendered_release is not None}
    page.goto(f"{url}?play=1", wait_until="domcontentloaded", timeout=30000)
    protagonist = wait_for_controlled_protagonist(page, "gojo_satoru")
    assert verify_locked_world_slash_stays_idle(page, sockets[-1]) == protagonist
    reports["locked_world_slash_does_not_pose"] = True
    page.close()
    return reports


def verify_locked_world_slash_stays_idle(page, ws):
    # Take over Sukuna on a freshly reset scene, before the AI has unlocked
    # World Slash. The denial must come from the real socket, not a stub.
    page.keyboard.press("g")
    actor_id = wait_for_controlled_protagonist(page, "ryomen_sukuna")
    page.wait_for_function("""actorId => {
      const arena = window.__ANIME_ARENA__;
      return arena.diagnostics.firstPerson.handGesture === "idle"
        && arena.state.actors.some(a => a.id === actorId && !a.tags.includes("WORLD SLASH"));
    }""", arg=actor_id, timeout=12000)
    page.evaluate("""actorId => {
      const trace = { samples: [], afterAck: null, afterFrames: 0 };
      window.__deniedSignTrace = trace;
      let priorFrame = -1;
      function watch() {
        if (window.__deniedSignTrace !== trace) return;
        const arena = window.__ANIME_ARENA__, d = arena.diagnostics;
        if (d.renderedFrames !== priorFrame && d.playerActorId === actorId) {
          priorFrame = d.renderedFrames;
          trace.samples.push(d.firstPerson.handGesture);
          if (trace.afterAck !== null && priorFrame > trace.afterAck) trace.afterFrames += 1;
        }
        if (trace.afterFrames < 3 && trace.samples.length < 180) requestAnimationFrame(watch);
      }
      watch();
    }""", actor_id)

    def locked(raw):
        if not isinstance(raw, str):
            return False
        ack = json.loads(raw)
        return ack.get("type") == "ack" and not ack.get("ok") and ack.get("reason") == "world_slash_locked"

    with ws.expect_event("framereceived", predicate=locked, timeout=15000):
        page.keyboard.press("6")
    page.evaluate("""() => {
      window.__deniedSignTrace.afterAck = window.__ANIME_ARENA__.diagnostics.renderedFrames;
    }""")
    page.wait_for_function("window.__deniedSignTrace.afterFrames >= 3", timeout=12000)
    trace = page.evaluate("window.__deniedSignTrace.samples")
    assert trace and all(gesture == "idle" for gesture in trace), trace
    page.keyboard.press("g")
    return wait_for_controlled_protagonist(page, "gojo_satoru")


def smoke(url, args):
    ext = []
    failures = []
    with sync_playwright() as playwright:
        config = {"headless": True}
        if args.browser_path:
            config["executable_path"] = str(args.browser_path.resolve())
        if args.software_webgl:
            config["args"] = [
                "--no-sandbox", "--disable-dev-shm-usage", "--use-gl=angle",
                "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
            ]
        browser = playwright.chromium.launch(**config)
        page = browser.new_page(viewport={"width": 960, "height": 600})
        results = {}
        tower = []
        sent = []
        sockets = []
        origin = urlsplit(url).netloc

        def local_assets(route):
            split = urlsplit(route.request.url)
            if split.scheme in ("http", "https") and split.netloc != origin:
                ext.append(route.request.url)
                route.abort()
            else:
                route.continue_()

        def response(resp):
            path = urlsplit(resp.url).path
            if path == "/assets/models/shibuya_tower.glb":
                tower.append(resp.status)
            if resp.status >= 400:
                failures.append(f"{resp.status} {path}")

        def observe_socket(ws):
            sockets.append(ws)
            def record(frame):
                if isinstance(frame, str):
                    sent.append(json.loads(frame))
            ws.on("framesent", record)

        def observe_page(tab):
            tab.route("**/*", local_assets)
            tab.on("response", response)
            tab.on("websocket", observe_socket)
            tab.on("pageerror", lambda error: failures.append(str(error)))
            tab.on("console", lambda message: failures.append(message.text) if message.type == "error" else None)

        if args.player_fps_only:
            page.close()
            results["player_hand_signs"] = verify_fresh_player_spells(browser, observe_page, sockets, url)
            assert not ext, ext
            assert not failures, failures
            browser.close()
            return results

        observe_page(page)
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_function(
            """() => { const arena = window.__ANIME_ARENA__;
                       return arena?.ready && arena.diagnostics.webgl
                          && arena.diagnostics.vectorEngine.ready
                          && arena.state?.scene_id === "shibuya_crossing"; }""",
            timeout=40000,
        )
        results["shibuya"] = page.evaluate("window.__ANIME_ARENA__.diagnostics.vectorEngine.envTotal")
        assert page.evaluate("""() => {
          const arena = window.__ANIME_ARENA__;
          return arena.diagnostics.cameraMode !== 'player'
            && arena.state.actors.every(actor => !actor.player_controlled);
        }"""), "Initial EvE arena unexpectedly takes over a player actor"
        assert not tower, "Normal gameplay must not load decorative building shells."
        assert page.evaluate("window.__ANIME_ARENA__.diagnostics.visibleBuildingProxies") == 0
        intact = page.evaluate("""() => window.__ANIME_ARENA__.state.buildings
          .filter(b => b.kind === 'skyscraper' && b.integrity > .99).map(b => b.id)""")
        assert intact, "Expected a real skyscraper in the Shibuya blueprint."
        page.evaluate("""window.__ANIME_ARENA__.send({
            type: 'prompt_rule', prompt: '召唤黑洞吞噬大楼',
        })""")
        page.wait_for_function(
            """ids => { const a=window.__ANIME_ARENA__;
                return a.state.black_holes.length > 0
                  && a.state.buildings.some(b => ids.includes(b.id) && b.integrity < .9)
                  && a.diagnostics.visibleBuildingProxies === 0; }""",
            arg=intact, timeout=25000,
        )
        results["actual_tower_damage"] = True
        # Proxies are retained only behind the explicit simple-view switch.
        page.keyboard.press("v")
        page.wait_for_function("window.__ANIME_ARENA__.diagnostics.visibleBuildingProxies > 0")
        page.wait_for_function("!window.__ANIME_ARENA__.diagnostics.vectorMode")
        page.keyboard.press("v")
        page.wait_for_function("window.__ANIME_ARENA__.diagnostics.visibleBuildingProxies === 0")
        page.keyboard.press("o")
        page.wait_for_function(
            "window.__ANIME_ARENA__.diagnostics.cameraMode === 'spectate'",
            timeout=10000,
        )
        marker = len(sent)
        for key in ("Space", "Shift", "w", "g", "2"):
            page.keyboard.press(key)
        assert page.evaluate("window.__ANIME_ARENA__.diagnostics.cameraMode") == "spectate"
        assert not any(c.get("type", "").startswith("player_") for c in sent[marker:]), sent[marker:]
        results["read_only_spectator"] = True
        page.keyboard.press("f")
        page.wait_for_function(
            "window.__ANIME_ARENA__.diagnostics.cameraMode === 'fixed'",
            timeout=10000,
        )
        page.evaluate("""window.__ANIME_ARENA__.send({
            type: 'switch_scene', scene_id: 'shinjuku_ruins',
        })""")
        page.wait_for_function(
            """previous => {const a=window.__ANIME_ARENA__;
                return a.state.scene_id === 'shinjuku_ruins' && a.diagnostics.vectorEngine.ready
                  && a.diagnostics.vectorEngine.envTotal > 0
                  && a.diagnostics.vectorEngine.envTotal !== previous; }""",
            arg=results["shibuya"],
            timeout=20000,
        )
        page.locator("#fps-toggle-btn").click()
        protagonist = wait_for_controlled_protagonist(page, "gojo_satoru")
        assert page.locator("#fps-toggle-btn").get_attribute("aria-pressed") == "true"
        check_hand_meshes(page.evaluate("window.__ANIME_ARENA__.diagnostics.firstPerson"))
        marker = len(sent)
        def is_dash_ack(frame):
            if not isinstance(frame, str):
                return False
            msg = json.loads(frame)
            return msg.get("type") == "ack" and "blocked" in msg and "actor" not in msg

        with sockets[-1].expect_event("framereceived", predicate=is_dash_ack, timeout=10000) as ack:
            page.keyboard.down("Space")
            page.keyboard.down("Space")  # Browser marks this keydown as a repeat.
            page.keyboard.up("Space")
        page.wait_for_function("window.__ANIME_ARENA__.diagnostics.cameraMode === 'player'")
        dash = [c for c in sent[marker:] if c.get("type") == "player_dash"]
        assert len(dash) == 1 and isinstance(dash[0].get("yaw"), (int, float)), dash
        assert json.loads(ack.value).get("ok") is True, ack.value
        assert not page.locator("#impact-frame").count(), "Full-screen Black Flash overlay was reintroduced"
        results["player_dash_with_camera_yaw"] = True
        page.keyboard.press("f")
        page.evaluate("""window.__ANIME_ARENA__.send({
            type: 'prompt_rule', prompt: '召唤魔虚罗',
        })""")
        page.wait_for_function(
            """window.__ANIME_ARENA__.state.actors.some(a => a.preset === 'mahoraga')""",
            timeout=20000,
        )
        results["shinjuku"] = page.evaluate("window.__ANIME_ARENA__.diagnostics.vectorEngine.envTotal")
        results["summoned"] = page.evaluate(
            "window.__ANIME_ARENA__.state.actors.map(a => a.preset)"
        )
        page.evaluate("window.__ANIME_ARENA__.send({type:'reset'})")
        page.wait_for_function("""() => {
            const a=window.__ANIME_ARENA__, actors=a.state.actors;
            return a.state.scene_id === 'shinjuku_ruins' && a.diagnostics.vectorEngine.ready
                && a.diagnostics.vectorEngine.envTotal > 0 && actors.length === 2
                && actors.every(x => !x.player_controlled)
                && !actors.some(x => x.preset === 'mahoraga');
        }""", timeout=20000)
        results["reset_clears_summon"] = True
        if args.skill_ab:
            results["skill_ab"] = verify_skill_ab(page, sockets[-1])
        if args.screenshot:
            page.screenshot(path=args.screenshot, timeout=20000)
        assert all(status == 200 for status in tower), tower
        assert not ext, ext
        assert not failures, failures
        browser.close()
        return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser-path", type=Path, help="Use an installed Chromium executable.")
    parser.add_argument("--software-webgl", action="store_true", help="Use SwiftShader in Linux CI.")
    parser.add_argument("--skill-ab", action="store_true", help="Also play and verify the fixed-view loadout trial.")
    parser.add_argument("--player-fps-only", action="store_true", help="Run isolated first-person spell and rejection replays.")
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    with tempfile.TemporaryDirectory(prefix="vector-arena-smoke-") as temp:
        log_path = Path(temp) / "server.log"
        with log_path.open("wb") as logfile:
            # Never borrow another checkout's modules through PYTHONPATH.
            server_env = dict(os.environ)
            server_env["PYTHONNOUSERSITE"] = "1"
            server_env["NUMBA_CACHE_DIR"] = str(Path(temp) / "numba-cache")
            server = subprocess.Popen(
                [sys.executable, "-B", str(ROOT / "engine" / "web_bridge.py"), "--port", str(port)],
                cwd=temp, env=server_env, stdout=logfile, stderr=logfile,
            )
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(log_path.read_text(encoding="utf-8", errors="replace"))
                try:
                    with urllib.request.urlopen(url, timeout=1) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.2)
            else:
                raise RuntimeError("Arena server did not start in 30s.")
            print(json.dumps(smoke(url, args), ensure_ascii=False), flush=True)
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()
