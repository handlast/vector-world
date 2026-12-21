"""Collect two original drawn frames through the existing controlled /playtest fixture.
No screenshot, GPU readback, replay, or pixel/occlusion claims.
"""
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
from urllib.parse import parse_qsl, urlencode, urlsplit
from urllib.request import ProxyHandler, build_opener

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def moved_meshes(a, b):
    prev = {p["id"]: p["world_xyz"] for p in a["object"]["submitted_mesh_world_poses"]}
    return [p["id"] for p in b["object"]["submitted_mesh_world_poses"] if p["id"] in prev
            and math.dist(p["world_xyz"], prev[p["id"]]) > 1e-6]


def validate_pair(a, b):
    x, y = a["frame"], b["frame"]
    oa, ob = a["object"], b["object"]
    def same_fields(m, n, keys):
        return all(m.get(k) is not None and m[k] == n.get(k) for k in keys)
    if not same_fields(x, y, ("segment", "epoch")) or not same_fields(
        x["terrain_provenance"], y["terrain_provenance"], ("scene_id",)
    ) or not same_fields(oa, ob, ("id", "event_id", "source_event_id")):
        raise ValueError("Pair crossed source, scene, round, or target")
    if not (y["render_frame_id"] > x["render_frame_id"] and y["state_seq"] > x["state_seq"]
            and y["page_ms"] > x["page_ms"]):
        raise ValueError("Draw receipts are not strictly ordered")
    for f in (x, y):
        cam = f["camera"]
        if (cam["mode"] != "player" or len(cam["viewport_px"]) != 2 or min(cam["viewport_px"]) <= 0
                or any(len(cam[k]) != 16 or not all(math.isfinite(v) for v in cam[k])
                       for k in ("world", "projection"))
                or f["terrain_provenance"]["status"] != "matched"
                or f["terrain_alignment"] != "matched"
                or f["rendered_terrain_version"] != f["state_terrain_version"]
                or not 0 < f["terrain_provenance"]["applied_state_seq"] <= f["state_seq"]):
            raise ValueError("Invalid original player camera or applied terrain")
    return moved_meshes(a, b)


def run(out, timeout, browser_path=None):
    from compile_visual_motion import ORIGINAL_V2, compile_pair
    from playwright.sync_api import sync_playwright
    from visual_browser import enter, press
    out.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="original-draws-", dir=out))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    opener = build_opener(ProxyHandler({}))
    deadline = time.monotonic() + timeout
    server_env = {k:v for k,v in os.environ.items() if k.upper() in {
        "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "USERPROFILE",
        "APPDATA", "LOCALAPPDATA", "PYTHONUTF8", "VIRTUAL_ENV", "HOME",
    }}
    server_env["PYTHONPATH"] = str(ROOT / "engine")
    with (directory / "server.log").open("wb") as log:
        server = subprocess.Popen([sys.executable, "-X", "utf8", str(HERE / "visual_fixture.py"),
            str(port), str(directory)], cwd=ROOT, stdout=log, stderr=log,
            env=server_env)
        try:
            while True:
                try:
                    with opener.open(base + "/playtest", timeout=1) as r:
                        if r.status != 200:
                            raise RuntimeError("Expected /playtest response")
                    break
                except OSError:
                    if server.poll() is not None or time.monotonic() >= deadline:
                        raise
                    time.sleep(.2)
            with sync_playwright() as pw:
                options = {"headless": True, "args": ["--use-angle=swiftshader"],
                    "timeout": max(1, int(1000 * (deadline - time.monotonic())))}
                if browser_path:
                    options["executable_path"] = str(browser_path)
                elif sys.platform == "win32":
                    options["channel"] = "msedge"
                browser = pw.chromium.launch(**options)
                try:
                    page = browser.new_page(viewport={"width":480,"height":270})
                    page.set_default_timeout(max(1, int(1000 * (deadline - time.monotonic()))))
                    errors = []
                    page.on("pageerror", lambda exc: errors.append(str(exc)))
                    def enable_history(route):
                        url = urlsplit(route.request.url)
                        query = dict(parse_qsl(url.query))
                        query["frame_history"] = "1"
                        route.fulfill(status=302, headers={"Location":url._replace(query=urlencode(query)).geturl()})
                    page.route(lambda url: url.startswith(base + "/?scene=shibuya_ward_2025&")
                               and "frame_history=" not in url, enable_history, times=1)
                    def fixture(route):
                        prior = route.fetch(max_redirects=0, timeout=5000)
                        if prior.status != 200 or prior.url != base + "/anime_arena.js":
                            raise RuntimeError("Unexpected arena script response")
                        text = prior.text()
                        for name in ("visual_fixture.js", "visual_original_pair_probe.js"):
                            text += "\n" + (HERE / name).read_text(encoding="utf8")
                        route.fulfill(response=prior, body=text)
                    page.route(base + "/anime_arena.js", fixture, times=1)
                    enter(page, base, "gojo")
                    if not page.url.startswith(base + "/?scene=shibuya_ward_2025&") or "frame_history=1" not in page.url:
                        raise RuntimeError("Not on the expected loopback frame-history route")
                    press(page, directory, "2")
                    first = None
                    while time.monotonic() < deadline:
                        draw = page.evaluate("(args) => window.readOriginalDraw(args)", {
                            "after": first["frame"]["render_frame_id"] if first else 0,
                            "target": {k:first["object"][k] for k in ("id", "event_id", "cast_id")} if first else None,
                            "waitMs":max(1,min(7000,int(1000*(deadline-time.monotonic())))),
                        })
                        if not draw:
                            continue
                        if first is None:
                            # Preserve the first untouched original even if a second draw is unavailable.
                            first = draw
                            (directory / "original-first.json").write_text(json.dumps(first), encoding="utf8")
                            continue
                        payload = dict(schema=ORIGINAL_V2, status="CAPTURED_ORIGINALS_ONLY",
                            fixture="visual_fixture", frames=[first,draw],
                            pixel_match="not_measured", replay="not_tested", occlusion="not_measured",
                            camera_basis="camera-to-world and projection",
                            pose_basis="world matrices of ordinary submitted mesh objects")
                        report = compile_pair(payload)
                        if report["status"] != "CONFIRMED":
                            raise ValueError(f"Unverified original draws: {report['reason']}")
                        if not report["motion"]["submitted"]["translated_count"]:
                            continue
                        if errors:
                            raise RuntimeError(f"Browser page errors: {errors[:2]}")
                        payload["moved_submitted_meshes"] = moved_meshes(first, draw)
                        dest = directory / "original-draw-pair.json"
                        dest.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf8")
                        print(dest)
                        return 0
                    raise TimeoutError("Two matching original draws with same moving submitted mesh not found")
                finally:
                    browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=4)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=4)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "tmp" / "original-draw-pair")
    p.add_argument("--timeout", type=int, default=85)
    p.add_argument("--browser-path", type=Path, help="Use an installed Chromium executable")
    args = p.parse_args()
    if not 10 <= args.timeout <= 180:
        p.error("--timeout must be 10–180 seconds")
    sys.exit(run(args.out, args.timeout, args.browser_path))
