"""Capture close runtime views and a real-input heavy punch for the Gojo VRM."""

from __future__ import annotations

import argparse
import json
import math
import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright


def actor_snapshot(page):
    return page.evaluate(
        """() => {
          const a = window.__ANIME_ARENA__;
          return {
            actor: a.state.actors.find(x => x.preset === 'gojo_satoru'),
            modelIO: a.diagnostics.modelIO,
            errors: [],
          };
        }"""
    )


def wait_ready(page):
    page.wait_for_function("() => window.__ANIME_ARENA__?.ready === true", timeout=30000)
    page.wait_for_function(
        """() => {
          const io = window.__ANIME_ARENA__.diagnostics.modelIO;
          return io.autoAsset && io.isVRM && io.humanoidRig
            && io.externalActorPresets.length === 1
            && io.externalActorPresets[0] === 'gojo_satoru';
        }""",
        timeout=30000,
    )


def set_camera(page, eye, target, wait_ms=180):
    page.evaluate(
        "([eye,target]) => window.__ANIME_ARENA__.setFixedCameraPose(eye,target)",
        [eye, target],
    )
    page.wait_for_timeout(wait_ms)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8799/")
    parser.add_argument("--out-dir", type=Path, default=Path("tmp/first-punch/m3-gojo-close"))
    args = parser.parse_args()
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    video_dir = out_dir / ".video-source"
    video_dir.mkdir(exist_ok=True)
    errors = []
    snapshots = {}
    acknowledgements = []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                channel="msedge",
                headless=False,
                args=["--disable-frame-rate-limit", "--disable-gpu-vsync", "--window-position=40,40"],
            )
            context = browser.new_context(
                viewport={"width": 1280, "height": 720},
                device_scale_factor=1,
                record_video_dir=str(video_dir),
                record_video_size={"width": 1280, "height": 720},
            )
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(f"pageerror:{error}"))

            def on_websocket(websocket):
                def on_frame(payload):
                    try:
                        if isinstance(payload, bytes):
                            payload = payload.decode("utf-8")
                        message = json.loads(payload)
                        if message.get("type") == "ack":
                            acknowledgements.append(message)
                    except Exception:
                        return

                websocket.on("framereceived", on_frame)

            page.on("websocket", on_websocket)
            page.goto(args.url, wait_until="domcontentloaded", timeout=60000)
            wait_ready(page)
            page.evaluate("() => window.__ANIME_ARENA__.send({type:'reset'})")
            page.wait_for_timeout(900)
            wait_ready(page)
            page.evaluate("() => window.__ANIME_ARENA__.send({type:'set_replay_dummy',active:true})")
            page.wait_for_timeout(250)
            facing = page.evaluate(
                """() => {
                  const actors = window.__ANIME_ARENA__.state.actors;
                  const player = actors.find(a => a.preset === 'gojo_satoru');
                  const target = actors.find(a => a.preset === 'ryomen_sukuna');
                  return {player: player.pos, target: target.pos};
                }"""
            )
            dx = facing["target"][0] - facing["player"][0]
            dz = facing["target"][2] - facing["player"][2]
            yaw_to_target = math.atan2(-dx, -dz)
            page.evaluate(
                "yaw => window.__ANIME_ARENA__.setPlayerView(yaw, -0.04)",
                yaw_to_target,
            )
            page.evaluate("() => { document.body.classList.add('cinema-clean'); window.__ANIME_ARENA__.setCameraMode('fixed'); }")
            actor = actor_snapshot(page)["actor"]
            x, y, z = actor["pos"]
            yaw = actor["yaw"]
            front = (math.sin(yaw), math.cos(yaw))
            right = (math.cos(yaw), -math.sin(yaw))
            set_camera(
                page,
                [x + front[0] * 8.2, y + 3.1, z + front[1] * 8.2],
                [x, y + 2.75, z],
            )
            snapshots["idleBones"] = page.evaluate(
                "() => window.__ANIME_ARENA__.boneWorldPositions('gojo_satoru')"
            )
            snapshots["idleModel"] = page.evaluate(
                "() => window.__ANIME_ARENA__.externalModelState('gojo_satoru')"
            )
            page.screenshot(path=str(out_dir / "gojo-runtime-front.png"))
            set_camera(
                page,
                [x + right[0] * 8.2, y + 3.1, z + right[1] * 8.2],
                [x, y + 2.75, z],
            )
            page.screenshot(path=str(out_dir / "gojo-runtime-side.png"))
            set_camera(
                page,
                [x + front[0] * 4.0 + right[0] * 2.2, y + 5.0, z + front[1] * 4.0 + right[1] * 2.2],
                [x, y + 4.25, z],
            )
            page.screenshot(path=str(out_dir / "gojo-runtime-head-3q.png"))
            set_camera(
                page,
                [x + front[0] * 8.2, y + 3.1, z + front[1] * 8.2],
                [x, y + 2.75, z],
            )
            launch_ack = None
            for _ in range(8):
                facing = page.evaluate(
                    """() => {
                      const actors = window.__ANIME_ARENA__.state.actors;
                      const player = actors.find(a => a.preset === 'gojo_satoru');
                      const target = actors.find(a => a.preset === 'ryomen_sukuna');
                      return {player: player.pos, target: target.pos};
                    }"""
                )
                dx = facing["target"][0] - facing["player"][0]
                dz = facing["target"][2] - facing["player"][2]
                page.evaluate(
                    "yaw => window.__ANIME_ARENA__.setPlayerView(yaw, -0.04)",
                    math.atan2(-dx, -dz),
                )
                actor = actor_snapshot(page)["actor"]
                x, y, z = actor["pos"]
                yaw = actor["yaw"]
                front = (math.sin(yaw), math.cos(yaw))
                set_camera(
                    page,
                    [x + front[0] * 8.2, y + 3.1, z + front[1] * 8.2],
                    [x, y + 2.75, z],
                )
                page.keyboard.press("j")
                page.wait_for_timeout(220)
                launch_ack = next(
                    (
                        ack
                        for ack in reversed(acknowledgements)
                        if ack.get("action") == "combo_launch"
                    ),
                    None,
                )
                if launch_ack:
                    break
            if not launch_ack:
                raise RuntimeError("normal keyboard input never reached combo_launch")
            page.wait_for_function(
                """() => {
                  const io = window.__ANIME_ARENA__.diagnostics.modelIO;
                  return io.pose === 'combo_launch' && io.poseTime >= 0.12;
                }""",
                timeout=2000,
            )
            snapshots["hitBones"] = page.evaluate(
                "() => window.__ANIME_ARENA__.boneWorldPositions('gojo_satoru')"
            )
            snapshots["hitModel"] = page.evaluate(
                "() => window.__ANIME_ARENA__.externalModelState('gojo_satoru')"
            )
            snapshots["hit"] = actor_snapshot(page)
            arm = [
                snapshots["hitBones"]["rightHand"][i]
                - snapshots["hitBones"]["rightUpperArm"][i]
                for i in range(3)
            ]
            arm_length = math.sqrt(sum(value * value for value in arm)) or 1.0
            model_yaw = snapshots["hitModel"]["yaw"]
            forward = (math.sin(model_yaw), math.cos(model_yaw))
            forward_dot = (arm[0] * forward[0] + arm[2] * forward[1]) / arm_length
            snapshots["checks"] = {
                "heavyPunchForwardDot": round(forward_dot, 4),
                "rightHandAboveShoulder": round(
                    snapshots["hitBones"]["rightHand"][1]
                    - snapshots["hitBones"]["rightUpperArm"][1],
                    4,
                ),
            }
            if forward_dot < 0.25:
                raise RuntimeError(f"heavy punch arm does not travel forward: dot={forward_dot:.3f}")
            yaw = snapshots["hit"]["actor"]["yaw"]
            front = (math.sin(yaw), math.cos(yaw))
            right = (math.cos(yaw), -math.sin(yaw))
            center = snapshots["hitBones"].get("chest") or snapshots["hit"]["actor"]["pos"]
            set_camera(
                page,
                [center[0] + front[0] * 7.2, center[1] + 1.2, center[2] + front[1] * 7.2],
                center,
                20,
            )
            page.screenshot(path=str(out_dir / "gojo-runtime-heavy-punch.png"))
            set_camera(
                page,
                [center[0] + right[0] * 8.2, center[1] + 1.2, center[2] + right[1] * 8.2],
                center,
                20,
            )
            page.screenshot(path=str(out_dir / "gojo-runtime-heavy-punch-side.png"))
            page.wait_for_timeout(650)
            snapshots["afterHit"] = actor_snapshot(page)
            page.evaluate("() => window.__ANIME_ARENA__.setCameraMode('player')")
            page.wait_for_function("() => window.__ANIME_ARENA__.diagnostics.cameraMode === 'player'")
            page.wait_for_timeout(250)
            snapshots["firstPerson"] = page.evaluate("() => window.__ANIME_ARENA__.diagnostics.firstPerson")
            page.screenshot(path=str(out_dir / "gojo-runtime-first-person.png"))
            video = page.video
            context.close()
            if video:
                video.save_as(str(out_dir / "gojo-runtime-close.webm"))
            browser.close()
    finally:
        shutil.rmtree(video_dir, ignore_errors=True)
    payload = {
        "errors": errors,
        "snapshots": snapshots,
        "attackAcknowledgements": [
            item for item in acknowledgements if item.get("command") == "player_attack"
        ],
    }
    (out_dir / "gojo-runtime-close.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
