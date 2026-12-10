"""Spin up this checkout, then exercise its real WebSocket inside Chromium."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent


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

        page.route("**/*", local_assets)
        page.on("response", response)
        page.on("pageerror", lambda error: failures.append(str(error)))
        page.on("console", lambda message: failures.append(message.text) if message.type == "error" else None)
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_function(
            """() => { const arena = window.__ANIME_ARENA__;
                       return arena?.ready && arena.diagnostics.webgl
                          && arena.diagnostics.vectorEngine.ready
                          && arena.state?.scene_id === "shibuya_crossing"; }""",
            timeout=40000,
        )
        results["shibuya"] = page.evaluate("window.__ANIME_ARENA__.diagnostics.vectorEngine.envTotal")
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
        page.keyboard.press("f")
        page.wait_for_function(
            "window.__ANIME_ARENA__.diagnostics.cameraMode === 'fixed'",
            timeout=10000,
        )
        page.evaluate("""window.__ANIME_ARENA__.send({
            type: 'switch_scene', scene_id: 'shinjuku_ruins',
        })""")
        page.wait_for_function(
            "window.__ANIME_ARENA__.state.scene_id === 'shinjuku_ruins'",
            timeout=20000,
        )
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
        assert all(status == 200 for status in tower), tower
        assert not ext, ext
        assert not failures, failures
        if args.screenshot:
            page.screenshot(path=args.screenshot, timeout=20000)
        browser.close()
        return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser-path", type=Path, help="Use an installed Chromium executable.")
    parser.add_argument("--software-webgl", action="store_true", help="Use SwiftShader in Linux CI.")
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
