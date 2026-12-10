"""Standardized high-resolution headless screenshot pipeline for Vector World.

Supports both local HTTP (`http://127.0.0.1`) and `file://` fallback when
enterprise/sandbox policies block localhost (`net::ERR_BLOCKED_BY_ADMINISTRATOR`),
captures JS/network exceptions fail-fast, and saves lossless 1920x1080+ PNGs.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

from PIL import Image, ImageDraw
import websockets

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
DEFAULT_OUT = ROOT / "artifacts" / "screenshots"


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        return


def find_browser() -> str:
    env_bin = os.environ.get("VECTOR_CHROME_BIN")
    if env_bin and Path(env_bin).exists():
        return env_bin
    for name in ("chromium", "chromium-browser", "google-chrome", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    for win_path in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ):
        if Path(win_path).exists():
            return win_path
    raise RuntimeError("No Chrome/Chromium binary found. Set VECTOR_CHROME_BIN.")


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def start_web_server() -> tuple[ThreadingHTTPServer, int]:
    handler = partial(_QuietHandler, directory=str(WEB_DIR))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


def build_target_url(base_url: str, rel_path: str) -> str:
    rel = rel_path.lstrip("/")
    if base_url.startswith("file://"):
        if "?" in rel:
            page, query = rel.split("?", 1)
            return f"{(WEB_DIR / page).resolve().as_uri()}?{query}"
        return (WEB_DIR / rel).resolve().as_uri()
    return f"{base_url}/{rel}"


async def cdp_capture_jobs(
    base_url: str,
    jobs: list[dict],
    width: int,
    height: int,
    dpr: float,
    timeout_s: float,
    allow_file_fallback: bool = True,
) -> list[dict]:
    browser = find_browser()
    cdp_port = free_port()
    with tempfile.TemporaryDirectory(prefix="vw_cdp_") as profile_dir:
        cmd = [
            browser,
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu-sandbox",
            "--disable-dev-shm-usage",
            "--use-gl=angle",
            "--use-angle=swiftshader",
            "--enable-webgl",
            "--ignore-gpu-blocklist",
            "--disable-web-security",
            "--allow-file-access-from-files",
            f"--user-data-dir={profile_dir}",
            f"--remote-debugging-port={cdp_port}",
            f"--window-size={width},{height}",
            f"--force-device-scale-factor={dpr}",
            "about:blank",
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            ws_url = None
            for _ in range(50):
                try:
                    raw = urllib.request.urlopen(
                        f"http://127.0.0.1:{cdp_port}/json", timeout=1
                    ).read().decode()
                    targets = [t for t in json.loads(raw) if t.get("type") == "page"]
                    if targets:
                        ws_url = targets[0]["webSocketDebuggerUrl"]
                        break
                except Exception:
                    await asyncio.sleep(0.15)
            if not ws_url:
                raise RuntimeError("Chrome CDP endpoint failed to start.")

            results = []
            async with websockets.connect(ws_url, max_size=64 * 1024 * 1024) as ws:
                msg_id = 0
                pending: dict[int, asyncio.Future] = {}
                errors: list[str] = []
                blocked_by_admin = False

                async def reader():
                    nonlocal blocked_by_admin
                    async for raw_msg in ws:
                        msg = json.loads(raw_msg)
                        if "id" in msg and msg["id"] in pending:
                            pending.pop(msg["id"]).set_result(msg)
                        elif msg.get("method") == "Runtime.exceptionThrown":
                            details = msg.get("params", {}).get("exceptionDetails", {})
                            ex = details.get("exception", {})
                            errors.append(
                                ex.get("description")
                                or details.get("text")
                                or json.dumps(details)
                            )
                        elif msg.get("method") == "Log.entryAdded":
                            entry = msg.get("params", {}).get("entry", {})
                            if entry.get("level") == "error":
                                errors.append(f"[{entry.get('source')}] {entry.get('text')}")
                        elif msg.get("method") == "Network.loadingFailed":
                            p = msg.get("params", {})
                            err_text = p.get("errorText", "")
                            if "ERR_BLOCKED_BY_ADMINISTRATOR" in err_text:
                                blocked_by_admin = True
                            errors.append(f"[network:{p.get('type')}] {err_text}")

                reader_task = asyncio.create_task(reader())

                async def call(method: str, params: dict | None = None) -> dict:
                    nonlocal msg_id
                    msg_id += 1
                    cid = msg_id
                    fut = asyncio.get_running_loop().create_future()
                    pending[cid] = fut
                    await ws.send(json.dumps({"id": cid, "method": method, "params": params or {}}))
                    res = await fut
                    if "error" in res:
                        raise RuntimeError(f"CDP {method} failed: {res['error']}")
                    return res.get("result", {})

                await call("Page.enable")
                await call("Runtime.enable")
                await call("Network.enable")
                await call("Log.enable")
                await call(
                    "Emulation.setDeviceMetricsOverride",
                    {
                        "width": width,
                        "height": height,
                        "deviceScaleFactor": dpr,
                        "mobile": False,
                    },
                )

                active_base = base_url
                for job in jobs:
                    errors.clear()
                    blocked_by_admin = False
                    target_url = build_target_url(active_base, job["path"])
                    await call("Page.navigate", {"url": target_url})

                    ready = False
                    deadline = time.monotonic() + timeout_s
                    while time.monotonic() < deadline:
                        if blocked_by_admin and allow_file_fallback and not active_base.startswith("file://"):
                            active_base = "file://"
                            errors.clear()
                            blocked_by_admin = False
                            target_url = build_target_url(active_base, job["path"])
                            await call("Page.navigate", {"url": target_url})
                            await asyncio.sleep(0.2)
                            continue
                        if errors:
                            raise RuntimeError(
                                f"Page error on {target_url}:\n" + "\n".join(errors)
                            )
                        ev = await call(
                            "Runtime.evaluate",
                            {
                                "expression": f"Boolean({job.get('wait_expr', 'window.__RENDER_READY__')})",
                                "returnByValue": True,
                            },
                        )
                        if ev.get("result", {}).get("value") is True:
                            ready = True
                            break
                        await asyncio.sleep(0.15)

                    if not ready:
                        err_detail = "\n".join(errors) if errors else "No console errors reported."
                        raise RuntimeError(
                            f"Timed out waiting for render ready on {target_url}.\n{err_detail}"
                        )

                    await asyncio.sleep(0.25)

                    metrics = None
                    if job.get("metrics_expr"):
                        m_res = await call(
                            "Runtime.evaluate",
                            {"expression": job["metrics_expr"], "returnByValue": True},
                        )
                        metrics = m_res.get("result", {}).get("value")

                    shot = await call(
                        "Page.captureScreenshot",
                        {"format": "png", "fromSurface": True},
                    )
                    out_path = Path(job["out"])
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    out_path.write_bytes(base64.b64decode(shot["data"]))
                    results.append({"out": str(out_path), "metrics": metrics})

                reader_task.cancel()
                return results
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()


def build_grid_overview(image_paths: list[Path], out_path: Path, cols: int = 2) -> None:
    imgs = [Image.open(p).convert("RGB") for p in image_paths]
    if not imgs:
        return
    rows = (len(imgs) + cols - 1) // cols
    cell_w, cell_h = 960, 540
    pad = 12
    canvas = Image.new("RGB", (cols * cell_w + (cols + 1) * pad, rows * cell_h + (rows + 1) * pad), (8, 12, 24))
    draw = ImageDraw.Draw(canvas)
    for idx, im in enumerate(imgs):
        r, c = divmod(idx, cols)
        x = pad + c * (cell_w + pad)
        y = pad + r * (cell_h + pad)
        resized = im.resize((cell_w, cell_h), Image.Resampling.LANCZOS)
        canvas.paste(resized, (x, y))
        draw.rectangle([x, y, x + cell_w - 1, y + cell_h - 1], outline=(56, 118, 196), width=2)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG", optimize=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Vector World standardized high-res screenshot pipeline")
    parser.add_argument("--suite", choices=["vector-range"], default="vector-range")
    parser.add_argument("--url", help="Custom relative path under web/, e.g. vector_range_test.html?skill=purple&capture=1")
    parser.add_argument("--out", help="Output PNG path when using --url")
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--dpr", type=float, default=1.0)
    parser.add_argument("--transport", choices=["auto", "http", "file"], default="auto")
    parser.add_argument("--timeout", type=float, default=20.0)
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.url:
        out_file = Path(args.out) if args.out else (out_dir / "capture.png")
        jobs = [{"path": args.url, "out": str(out_file)}]
    else:
        jobs = [
            {
                "path": "vector_range_test.html?skill=blue&capture=1",
                "out": str(out_dir / "range_01_blue.png"),
                "metrics_expr": "window.__RANGE_METRICS__",
            },
            {
                "path": "vector_range_test.html?skill=red&capture=1",
                "out": str(out_dir / "range_02_red.png"),
                "metrics_expr": "window.__RANGE_METRICS__",
            },
            {
                "path": "vector_range_test.html?skill=purple_plow&capture=1",
                "out": str(out_dir / "range_03_purple_plow.png"),
                "metrics_expr": "window.__RANGE_METRICS__",
            },
            {
                "path": "vector_range_test.html?skill=purple_detonate&capture=1",
                "out": str(out_dir / "range_04_purple_detonate.png"),
                "metrics_expr": "window.__RANGE_METRICS__",
            },
            {
                "path": "vector_range_test.html?skill=world_slash&capture=1",
                "out": str(out_dir / "range_05_world_slash.png"),
                "metrics_expr": "window.__RANGE_METRICS__",
            },
        ]

    server = None
    if args.transport == "file":
        base_url = "file://"
    else:
        server, port = start_web_server()
        base_url = f"http://127.0.0.1:{port}"

    try:
        results = asyncio.run(
            cdp_capture_jobs(
                base_url,
                jobs,
                args.width,
                args.height,
                args.dpr,
                args.timeout,
                allow_file_fallback=(args.transport == "auto"),
            )
        )
    finally:
        if server is not None:
            server.shutdown()

    if not args.url and args.suite == "vector-range":
        overview = out_dir / "range_destruction_overview.png"
        build_grid_overview([Path(r["out"]) for r in results], overview, cols=2)
        print(f"OVERVIEW: {overview}")

    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
