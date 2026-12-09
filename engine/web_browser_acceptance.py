"""Real Edge/WebGL acceptance for camera, rule compiler and 200 FPS throughput."""

from __future__ import annotations

import argparse
import base64
import json
import struct
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parent.parent
URL = "http://127.0.0.1:8765/?browser-acceptance=1"
SERVER_URL = "http://127.0.0.1:8765/"


def wait_server(timeout: float = 20.0):
    deadline = time.monotonic() + timeout
    last_error = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(SERVER_URL, timeout=1.0) as response:
                if response.status == 200:
                    return
        except Exception as exc:
            last_error = exc
            time.sleep(0.2)
    raise RuntimeError(f"server did not start: {last_error}")


def minimal_glb_base64() -> str:
    positions = struct.pack(
        "<9f",
        -0.5, 0.0, 0.0,
        0.5, 0.0, 0.0,
        0.0, 1.0, 0.0,
    )
    indices = struct.pack("<3H", 0, 1, 2)
    binary = positions + indices
    binary += b"\x00" * ((4 - len(binary) % 4) % 4)
    document = {
        "asset": {"version": "2.0", "generator": "anime-arena-acceptance"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(positions), "target": 34962},
            {"buffer": 0, "byteOffset": len(positions), "byteLength": len(indices), "target": 34963},
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": 3,
                "type": "VEC3",
                "min": [-0.5, 0.0, 0.0],
                "max": [0.5, 1.0, 0.0],
            },
            {
                "bufferView": 1,
                "componentType": 5123,
                "count": 3,
                "type": "SCALAR",
            },
        ],
    }
    encoded = json.dumps(document, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    total = 12 + 8 + len(encoded) + 8 + len(binary)
    glb = (
        struct.pack("<4sII", b"glTF", 2, total)
        + struct.pack("<I4s", len(encoded), b"JSON")
        + encoded
        + struct.pack("<I4s", len(binary), b"BIN\x00")
        + binary
    )
    return base64.b64encode(glb).decode("ascii")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--vrm",
        type=Path,
        help="optional real VRM file for an end-to-end drag-and-rig check",
    )
    args = parser.parse_args()
    failures: list[str] = []
    server_process = None
    try:
        wait_server(timeout=0.6)
    except Exception:
        server_process = subprocess.Popen(
            [
                sys.executable,
                "-X",
                "utf8",
                str(ROOT / "engine" / "web_bridge.py"),
            ],
            cwd=str(ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        wait_server()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            channel="msedge",
            headless=False,
            args=[
                "--disable-frame-rate-limit",
                "--disable-gpu-vsync",
                "--window-position=40,40",
            ],
        )
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            device_scale_factor=1,
        )
        page = context.new_page()
        console_errors: list[str] = []
        page_errors: list[str] = []
        page.on(
            "console",
            lambda message: console_errors.append(message.text)
            if message.type == "error"
            else None,
        )
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.goto(URL, wait_until="load")
        page.wait_for_function(
            "() => window.__ANIME_ARENA__?.ready === true",
            timeout=30000,
        )
        fatal_overlay = page.evaluate(
            """() => {
                const fatal = document.querySelector("#fatal");
                return {
                    hidden: fatal.hidden,
                    display: getComputedStyle(fatal).display,
                };
            }"""
        )
        if not fatal_overlay["hidden"] or fatal_overlay["display"] != "none":
            failures.append("successful arena launch left the fatal overlay visible")
        page.bring_to_front()

        page.keyboard.press("c")
        page.wait_for_function(
            "() => window.__ANIME_ARENA__.diagnostics.cameraMode === 'orbit'",
            timeout=3000,
        )
        page.keyboard.press("c")
        page.wait_for_function(
            "() => window.__ANIME_ARENA__.diagnostics.cameraMode === 'player'",
            timeout=3000,
        )
        before = page.evaluate(
            """() => {
                const api = window.__ANIME_ARENA__;
                const actor = api.state.actors.find(
                    (item) => item.id === api.diagnostics.playerActorId,
                );
                return actor ? actor.pos : null;
            }"""
        )
        page.keyboard.down("w")
        page.wait_for_timeout(850)
        page.keyboard.up("w")
        page.wait_for_timeout(250)
        after = page.evaluate(
            """() => {
                const api = window.__ANIME_ARENA__;
                const actor = api.state.actors.find(
                    (item) => item.id === api.diagnostics.playerActorId,
                );
                return actor ? actor.pos : null;
            }"""
        )
        if before is None or after is None or before == after:
            failures.append("WASD player movement did not change the controlled actor")
        page.keyboard.press("c")
        page.wait_for_function(
            "() => window.__ANIME_ARENA__.diagnostics.cameraMode === 'cinematic'",
            timeout=3000,
        )

        page.evaluate(
            """() => window.__ANIME_ARENA__.send({
                type: "prompt_rule",
                prompt: "给五条悟满血并放无限制茈",
            })"""
        )
        page.wait_for_function(
            """() => {
                const text = document.querySelector("#rule-json")?.textContent ?? "";
                return text.includes('"heal"')
                    && text.includes('"unlimited_purple"')
                    && text.includes("rule-dsl/1");
            }""",
            timeout=5000,
        )

        page.evaluate(
            """() => {
                const api = window.__ANIME_ARENA__;
                api.send({ type: "prompt_rule", prompt: "开启 0.25x 领域对波" });
                api.send({ type: "prompt_rule", prompt: "召唤黑洞吞噬大楼" });
                for (let index = 0; index < 8; index += 1) {
                    api.send({
                        type: "cast_skill",
                        skill: index % 2 ? "reversal_red" : "lapse_blue",
                    });
                }
            }"""
        )
        page.wait_for_function(
            """() => {
                const state = window.__ANIME_ARENA__.state;
                return state.domains.length >= 2 && state.projectiles.length > 0;
            }""",
            timeout=15000,
        )
        performance = page.evaluate(
            """async () => await new Promise((resolve) => {
                const gaps = [];
                let start = 0;
                let previous = 0;
                let maxDomains = 0;
                function frame(now) {
                    maxDomains = Math.max(
                        maxDomains,
                        window.__ANIME_ARENA__.state?.domains?.length ?? 0,
                    );
                    if (!start) {
                        start = now;
                        previous = now;
                    } else {
                        gaps.push(now - previous);
                        previous = now;
                    }
                    if (now - start < 6000) {
                        requestAnimationFrame(frame);
                        return;
                    }
                    gaps.sort((a, b) => a - b);
                    resolve({
                        fps: (gaps.length * 1000) / (now - start),
                        medianGapMs: gaps[Math.floor(gaps.length * 0.5)],
                        p95GapMs: gaps[Math.floor(gaps.length * 0.95)],
                        p99GapMs: gaps[Math.floor(gaps.length * 0.99)],
                        frames: gaps.length,
                        maxDomains,
                    });
                }
                requestAnimationFrame(frame);
            })"""
        )
        page.evaluate(
            """(encoded) => {
                const bytes = Uint8Array.from(atob(encoded), (char) => char.charCodeAt(0));
                const transfer = new DataTransfer();
                transfer.items.add(new File([bytes], "acceptance.glb", {
                    type: "model/gltf-binary",
                }));
                window.dispatchEvent(new DragEvent("drop", {
                    dataTransfer: transfer,
                    bubbles: true,
                    cancelable: true,
                }));
            }""",
            minimal_glb_base64(),
        )
        page.wait_for_function(
            "() => window.__ANIME_ARENA__.diagnostics.modelIO.externalLoaded === true",
            timeout=10000,
        )
        try:
            page.wait_for_function(
                "() => window.__ANIME_ARENA__.diagnostics.actors.includes('gojo_satoru')",
                timeout=5000,
            )
        except Exception:
            failures.append("dragged GLB did not materialize the Gojo avatar")

        vrm_verified = None
        if args.vrm is not None:
            vrm_verified = False
            if not args.vrm.is_file():
                failures.append(f"VRM file not found: {args.vrm}")
            else:
                page.evaluate(
                    """() => {
                        const input = document.createElement("input");
                        input.id = "__vrm_acceptance_input";
                        input.type = "file";
                        input.hidden = true;
                        document.body.append(input);
                    }"""
                )
                page.set_input_files(
                    "#__vrm_acceptance_input",
                    str(args.vrm.resolve()),
                )
                page.evaluate(
                    """() => {
                        const input = document.querySelector(
                            "#__vrm_acceptance_input",
                        );
                        const transfer = new DataTransfer();
                        for (const file of input.files) transfer.items.add(file);
                        window.dispatchEvent(new DragEvent("drop", {
                            dataTransfer: transfer,
                            bubbles: true,
                            cancelable: true,
                        }));
                    }"""
                )
                try:
                    page.wait_for_function(
                        """() => {
                            const io = window.__ANIME_ARENA__.diagnostics.modelIO;
                            return io.isVRM === true && io.humanoidRig === true;
                        }""",
                        timeout=30000,
                    )
                    vrm_verified = True
                except Exception:
                    failures.append(
                        "dragged VRM did not expose a parsed humanoid rig",
                    )
        diagnostics = page.evaluate("() => window.__ANIME_ARENA__.diagnostics")
        state = page.evaluate(
            """() => ({
                phase: window.__ANIME_ARENA__.state.battle_phase,
                actors: window.__ANIME_ARENA__.state.actors.length,
                actorPresets: window.__ANIME_ARENA__.state.actors.map((actor) => actor.preset),
                projectiles: window.__ANIME_ARENA__.state.projectiles.length,
                rigidBlocks: window.__ANIME_ARENA__.state.rigid_blocks.length,
                domains: window.__ANIME_ARENA__.state.domains.length,
                blackHoles: window.__ANIME_ARENA__.state.black_holes.length,
                timeScale: window.__ANIME_ARENA__.state.time_scale,
                audit: window.__ANIME_ARENA__.state.audit,
            })"""
        )
        if not diagnostics["modelIO"]["vrmLoader"].startswith("@pixiv/three-vrm@"):
            failures.append("VRM loader interface missing")
        if diagnostics["qualityDowngrades"] != 0:
            failures.append("quality was downgraded")
        if performance["fps"] < 200.0:
            failures.append(f"end-to-end requestAnimationFrame throughput below 200 FPS: {performance['fps']}")
        if diagnostics["renderedFrames"] < 600:
            failures.append("render loop did not remain active")
        if (
            diagnostics["drawingBuffer"][0] < 1920
            or diagnostics["drawingBuffer"][1] < 1080
        ):
            failures.append(f"full-HD drawing buffer not preserved: {diagnostics['drawingBuffer']}")
        if performance["maxDomains"] < 2 or state["timeScale"] != 0.25:
            failures.append("domain/time prompt rules were not applied")
        if diagnostics["lastImpactKind"] not in {
            "domain",
            "world",
            "black_flash",
            "impact",
        }:
            failures.append("impact-frame overlay never fired")
        if state["audit"]["colossus_present"]:
            failures.append("COLOSSUS leaked into browser state")
        if page_errors:
            failures.append(f"browser page errors: {page_errors[-3:]}")
        result = {
            "viewport": [1920, 1080],
            "camera_modes_verified": ["cinematic", "orbit", "player"],
            "player_motion": {"before": before, "after": after},
            "drag_drop_glb_loaded": diagnostics["modelIO"]["externalLoaded"],
            "drag_drop_vrm_verified": vrm_verified,
            "rule_log": page.locator("#rule-json").inner_text(),
            "render_performance": performance,
            "diagnostics": diagnostics,
            "state": state,
            "fatal_overlay": fatal_overlay,
            "console_errors": console_errors[-20:],
            "page_errors": page_errors[-20:],
            "failures": failures,
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        context.close()
        browser.close()
    if server_process is not None:
        server_process.terminate()
        try:
            server_process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            server_process.kill()
            server_process.wait(timeout=3)
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
