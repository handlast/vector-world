#!/usr/bin/env python3
"""Headless Edge screenshots, render timing, upload counters and resource-count checks for /tw-buildings/city/."""
import argparse
import functools
import http.server
import json
import socketserver
import threading
import time
from pathlib import Path
from playwright.sync_api import sync_playwright


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_server(web_dir: Path):
    handler = functools.partial(QuietHandler, directory=str(web_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="Output directory for JSON and screenshots")
    ap.add_argument("--frames", type=int, default=150, help="Frames per steady-state benchmark")
    ap.add_argument("--warm", type=int, default=30, help="Warmup frames per benchmark")
    ap.add_argument("--cycles", type=int, default=20, help="Load/dispose lifecycle cycles")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    args = ap.parse_args()

    repo = Path(__file__).resolve().parent.parent
    web_dir = repo / "web"
    out_dir = Path(args.out).resolve()
    shot_dir = out_dir / "screenshots"
    shot_dir.mkdir(parents=True, exist_ok=True)

    httpd, port = start_server(web_dir)
    base_url = f"http://127.0.0.1:{port}/tw-buildings/city/"
    console_errors = []
    page_errors = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                channel="msedge",
                headless=True,
                args=[
                    "--use-angle=d3d11",
                    "--enable-webgl",
                    "--ignore-gpu-blocklist",
                    "--disable-gpu-vsync",
                ],
            )
            context = browser.new_context(viewport={"width": args.width, "height": args.height}, device_scale_factor=1)
            page = context.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))

            url = f"{base_url}?count=30&seed=11&preset=night&cam=hero&fixed={args.width}x{args.height}&capture=1&t=2.5"
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_function("() => window.__cityReady !== undefined && window.__city !== undefined", timeout=30000)
            err = page.evaluate("() => window.__cityError || null")
            if err:
                raise RuntimeError(f"City init error: {err}")

            gl_info = page.evaluate("() => window.__city.gl()")
            print("GL:", json.dumps(gl_info, ensure_ascii=False))

            # ---- 1. Deterministic Real Edge Screenshots ----
            shots = [
                # Same-camera 1 / 10 / 30 comparison
                ("city_hero_night_s11_c01.png", {"count": 1, "seed": 11, "preset": "night", "cam": "hero", "off": [], "frozenT": 2.5}),
                ("city_hero_night_s11_c10.png", {"count": 10, "seed": 11, "preset": "night", "cam": "hero", "off": [], "frozenT": 2.5}),
                ("city_hero_night_s11_c30.png", {"count": 30, "seed": 11, "preset": "night", "cam": "hero", "off": [], "frozenT": 2.5}),
                # 3 seeds comparison at count=30
                ("city_hero_night_s23_c30.png", {"count": 30, "seed": 23, "preset": "night", "cam": "hero", "off": [], "frozenT": 2.5}),
                ("city_hero_night_s47_c30.png", {"count": 30, "seed": 47, "preset": "night", "cam": "hero", "off": [], "frozenT": 2.5}),
                # Time of day comparison at count=30, seed=11
                ("city_hero_dusk_s11_c30.png", {"count": 30, "seed": 11, "preset": "dusk", "cam": "hero", "off": [], "frozenT": 2.5}),
                ("city_hero_day_s11_c30.png", {"count": 30, "seed": 11, "preset": "day", "cam": "hero", "off": [], "frozenT": 2.5}),
                # Street-level, aerial & close-up architectural detail views
                ("city_avenue_night_s11_c30.png", {"count": 30, "seed": 11, "preset": "night", "cam": "avenue", "off": [], "frozenT": 2.5}),
                ("city_aerial_night_s11_c30.png", {"count": 30, "seed": 11, "preset": "night", "cam": "aerial", "off": [], "frozenT": 2.5}),
                ("city_closeup_mansion_night_s11_c30.png", {"count": 30, "seed": 11, "preset": "night", "cam": "closeup_mansion", "off": [], "frozenT": 2.5}),
                ("city_closeup_shop_night_s11_c30.png", {"count": 30, "seed": 11, "preset": "night", "cam": "closeup_shop", "off": [], "frozenT": 2.5}),
                ("city_rooftop_night_s11_c30.png", {"count": 30, "seed": 11, "preset": "night", "cam": "rooftop", "off": [], "frozenT": 2.5}),
                # Feature toggle verification
                ("city_hero_night_off_lights_s11_c30.png", {"count": 30, "seed": 11, "preset": "night", "cam": "hero", "off": ["lights"], "frozenT": 2.5}),
            ]

            shot_meta = []
            for fname, cfg in shots:
                st = page.evaluate("(o) => window.__city.set(o)", cfg)
                ph = page.evaluate("() => window.__city.pixelHash()")
                path = shot_dir / fname
                page.screenshot(path=str(path))
                shot_meta.append({"file": fname, "config": cfg, "pixel_hash": ph["hash"], "state": st})
                print(f"Shot {fname} ({ph['hash'][:12]})")

            # ---- 2. Steady-state GPU query / CPU timing and scene rebuild cost ----
            bench_cases = [
                ("hero_night_s11_c01", {"count": 1, "seed": 11, "preset": "night", "cam": "hero", "off": [], "frozenT": None, "animate": True}, 0),
                ("hero_night_s11_c10", {"count": 10, "seed": 11, "preset": "night", "cam": "hero", "off": [], "frozenT": None, "animate": True}, 0),
                ("hero_night_s11_c30", {"count": 30, "seed": 11, "preset": "night", "cam": "hero", "off": [], "frozenT": None, "animate": True}, 0),
                ("hero_night_s23_c30", {"count": 30, "seed": 23, "preset": "night", "cam": "hero", "off": [], "frozenT": None, "animate": True}, 0),
                ("hero_night_s47_c30", {"count": 30, "seed": 47, "preset": "night", "cam": "hero", "off": [], "frozenT": None, "animate": True}, 0),
                ("hero_dusk_s11_c30", {"count": 30, "seed": 11, "preset": "dusk", "cam": "hero", "off": [], "frozenT": None, "animate": True}, 0),
                ("hero_day_s11_c30", {"count": 30, "seed": 11, "preset": "day", "cam": "hero", "off": [], "frozenT": None, "animate": True}, 0),
                ("avenue_orbit_night_s11_c30", {"count": 30, "seed": 11, "preset": "night", "cam": "avenue", "off": [], "frozenT": None, "animate": True}, 8),
                ("aerial_lod_on_s11_c30", {"count": 30, "seed": 11, "preset": "night", "cam": "aerial", "off": [], "frozenT": None, "animate": True}, 0),
                ("aerial_lod_off_s11_c30", {"count": 30, "seed": 11, "preset": "night", "cam": "aerial", "off": ["lod"], "frozenT": None, "animate": True}, 0),
            ]

            benchmarks = []
            for label, cfg, orbit_deg in bench_cases:
                page.evaluate("(o) => window.__city.set(o)", cfg)
                res = page.evaluate(
                    "({frames, warm, orbitDeg, label}) => window.__city.bench({frames, warm, orbitDeg, label})",
                    {"frames": args.frames, "warm": args.warm, "orbitDeg": orbit_deg, "label": label},
                )
                if len(res["raw"]["gpu_ms"]) > res["frames"]:
                    raise AssertionError(f"{label}: GPU samples exceeded measured frames")
                benchmarks.append(res)
                rep = res["report"]
                gpu_p50 = rep["gpu_ms"]["p50"] if isinstance(rep["gpu_ms"], dict) else rep["gpu_ms"]
                print(
                    f"Bench {label}: build+first-submit_CPU={res['cold']['cold_total_ms']}ms | "
                    f"CPU_render p50={rep['cpu_render_ms']['p50']}ms | GPU p50={gpu_p50}ms | "
                    f"interval p50={rep['frame_interval_ms']['p50']}ms | "
                    f"draws={rep['draw_calls']['p50']} tris={rep['triangles']['p50']} | "
                    f"steady_upload={res['steady_upload']['bytes']}B"
                )

            # ---- 3. 20x scene replacement resource-count check ----
            lifecycle = page.evaluate(
                "(cycles) => window.__city.runLifecycleTest(cycles, { count: 30, seeds: [11, 23, 47] })",
                args.cycles,
            )
            print("Lifecycle summary:", json.dumps(lifecycle["summary"], ensure_ascii=False))

            browser.close()
    finally:
        httpd.shutdown()

    payload = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "viewport": [args.width, args.height],
        "gl": gl_info,
        "console_errors": console_errors,
        "page_errors": page_errors,
        "screenshots": shot_meta,
        "benchmarks": benchmarks,
        "lifecycle_20x": lifecycle,
    }
    raw_path = out_dir / "bench_raw.json"
    raw_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    # Compact summary without per-frame raw arrays for fast reading
    summary = {
        "timestamp": payload["timestamp"],
        "viewport": payload["viewport"],
        "gl": payload["gl"],
        "console_errors": console_errors,
        "page_errors": page_errors,
        "screenshots": [{"file": s["file"], "pixel_hash": s["pixel_hash"]} for s in shot_meta],
        "benchmarks": [
            {
                "label": b["label"],
                "count": b["count"],
                "seed": b["seed"],
                "preset": b["preset"],
                "cam": b["cam"],
                "flags_off": b["flags_off"],
                "cold": b["cold"],
                "steady_upload": b["steady_upload"],
                "report": b["report"],
                "memory": b["memory"],
                "gl_live": b["gl_live"],
                "bytes": b["city_info"]["bytes"],
                "archetypeCounts": b["city_info"]["archetypeCounts"],
                "lodFarBlocks": b["city_info"]["lodFarBlocks"],
            }
            for b in benchmarks
        ],
        "lifecycle_20x": lifecycle,
    }
    (out_dir / "bench_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {raw_path}")
    if console_errors or page_errors:
        raise SystemExit(f"Browser errors detected: console={console_errors} page={page_errors}")


if __name__ == "__main__":
    main()
