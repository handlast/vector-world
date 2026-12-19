#!/usr/bin/env python3
"""One-command verification harness for LLM Sight domain diagnostics & Yuta's authentic_mutual_love v1.

Usage:
  # Headless Python + Node unit tests + deterministic backend/frontend exports & benchmarks:
  python3 tools/verify_yuta_domain_sight.py

  # Full verification INCLUDING real Chromium WebGL2 CDP screenshots & pixel A/B (for Dot):
  python3 tools/verify_yuta_domain_sight.py --chromium --out-dir tmp/yuta_verify
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = REPO_ROOT / "engine"
TOOLS_DIR = REPO_ROOT / "tools"

CAM_INSIDE = {
    "position": [-10.0, 2.2, 3.5],
    "forward": [0.75, -0.1, -0.65],
    "fov_deg": 60.0,
    "aspect": 16.0 / 9.0,
    "near_m": 0.1,
    "far_m": 400.0,
}
CAM_OUTSIDE = {
    "position": [-42.0, 12.0, 14.0],
    "forward": [0.89, -0.22, -0.39],
    "fov_deg": 60.0,
    "aspect": 16.0 / 9.0,
    "near_m": 0.1,
    "far_m": 400.0,
}


def _node_major() -> int:
    out = subprocess.check_output(["node", "-v"], text=True).strip()
    return int(out.lstrip("v").split(".")[0])


def _ensure_node18_loader(tmp_dir: Path) -> Path:
    loader = tmp_dir / "vw_three_loader.mjs"
    three_mod = (REPO_ROOT / "web/vendor/three/build/three.module.min.js").as_uri()
    addons_dir = (REPO_ROOT / "web/vendor/three/examples/jsm").as_posix()
    web_prefix = (REPO_ROOT / "web").as_posix()
    loader.write_text(
        'import fs from "node:fs";\n'
        'import path from "node:path";\n'
        'import { fileURLToPath, pathToFileURL } from "node:url";\n'
        f'const threeUrl = {json.dumps(three_mod)};\n'
        f'const addonsRoot = {json.dumps(addons_dir)};\n'
        f'const webRoot = {json.dumps(web_prefix)};\n'
        'export async function resolve(specifier, context, nextResolve) {\n'
        '  if (specifier === "three") return { url: threeUrl, shortCircuit: true };\n'
        '  if (specifier.startsWith("three/addons/")) {\n'
        '    return { url: pathToFileURL(path.join(addonsRoot, specifier.slice(13))).href, shortCircuit: true };\n'
        '  }\n'
        '  return nextResolve(specifier, context);\n'
        '}\n'
        'export async function load(url, context, nextLoad) {\n'
        '  if (url.startsWith("file://") && url.endsWith(".js") && fileURLToPath(url).startsWith(webRoot)) {\n'
        '    return { format: "module", source: fs.readFileSync(fileURLToPath(url), "utf8"), shortCircuit: true };\n'
        '  }\n'
        '  return nextLoad(url, context);\n'
        '}\n',
        encoding="utf-8",
    )
    return loader


def run_unit_tests(tmp_dir: Path) -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ENGINE_DIR)
    t0 = time.perf_counter()
    subprocess.run(
        [sys.executable, "-m", "unittest", "engine/test_vector_translator.py", "-v"],
        cwd=str(REPO_ROOT),
        env=env,
        check=True,
    )
    py_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    node_cmd = ["node"]
    if _node_major() < 22:
        loader = _ensure_node18_loader(tmp_dir)
        node_cmd += ["--experimental-loader", str(loader)]
    node_cmd += ["--test", "web/tests/fx_sight_probe.test.mjs", "web/tests/yuta_domain_sight.test.mjs"]
    t1 = time.perf_counter()
    subprocess.run(node_cmd, cwd=str(REPO_ROOT), check=True)
    node_ms = round((time.perf_counter() - t1) * 1000.0, 1)
    return {"python_unittest_ms": py_ms, "node_test_ms": node_ms}


def run_exports_and_benchmarks(out_dir: Path, tmp_dir: Path) -> dict:
    sys.path.insert(0, str(ENGINE_DIR))
    from web_bridge import ArenaBridge
    import yuta_combat

    out_dir.mkdir(parents=True, exist_ok=True)

    def _run_case(name: str, scene_id: str, clash: bool) -> dict:
        bridge = ArenaBridge(scene_id=scene_id, fighter="yuta")
        yuta = bridge._duelist(yuta_combat.YUTA)
        sukuna = bridge._duelist("ryomen_sukuna")
        yuta.anchor = (-7.0, 0.0)
        yuta.base_y = 0.0
        sukuna.anchor = (-2.0, 0.0)
        sukuna.base_y = 0.0
        yuta_combat.command(bridge, yuta, "5", None)
        if clash:
            bridge._open_domain(sukuna, "malevolent_shrine")
        adv_times = []
        for _ in range(40):
            t0 = time.perf_counter()
            bridge.advance(0.05)
            adv_times.append((time.perf_counter() - t0) * 1000.0)
        snap = bridge.public_state()
        wire_path = out_dir / f"{name}_wire.json"
        wire_path.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")

        fe_script = (
            'import fs from "node:fs";\n'
            'import * as THREE from "three";\n'
            'import { DomainClashVfx } from "./web/domain_clash_vfx.js";\n'
            'import { BondEffects } from "./web/arena/bond_effects.js";\n'
            'import { createAnimeSkyDome } from "./web/anime_shaders.js";\n'
            f'const snap = JSON.parse(fs.readFileSync({json.dumps(str(wire_path))}, "utf8"));\n'
            'const runCap = (cap, camPos) => {\n'
            '  const scene = new THREE.Scene();\n'
            '  const vfx = new DomainClashVfx(scene);\n'
            '  const bond = new BondEffects(scene, { capacity: cap });\n'
            '  const sky = createAnimeSkyDome().material;\n'
            '  const cam = new THREE.PerspectiveCamera(60, 16/9, 0.1, 400);\n'
            '  cam.position.set(...camPos);\n'
            '  cam.lookAt(-7, 1.5, 0);\n'
            '  vfx.sync(snap.domains, { authoritative: true, events: snap.domain_events || [], actors: snap.actors, domainTime: snap.domain_time });\n'
            '  const t0 = performance.now();\n'
            '  for (let i = 0; i < 6; i++) { vfx.update(0.2, cam, sky, null); bond.update(snap, "", cam, 0.06); }\n'
            '  const dtMs = (performance.now() - t0) / 6;\n'
            '  return {\n'
            '    fe_update_ms_cpu: Number(dtMs.toFixed(3)),\n'
            '    sky_love_weight: Number(sky.uniforms.uLoveWeight.value.toFixed(3)),\n'
            '    domain_diag: {\n'
            '      state_tick: snap.tick,\n'
            '      sim_t: snap.world_time,\n'
            '      manifestations: [...vfx.getDiagnostics().manifestations, ...bond.getDomainDiagnostics().manifestations],\n'
            '      weights: vfx.getDiagnostics().weights,\n'
            '      break_tails: vfx.getDiagnostics().break_tails,\n'
            '    },\n'
            '    bond_stats: bond.getStats(),\n'
            '  };\n'
            '};\n'
            'const out = {\n'
            '  inside: runCap(768, [-10, 2.2, 3.5]),\n'
            '  outside: runCap(768, [-42, 12, 14]),\n'
            '  capped_160: runCap(160, [-10, 2.2, 3.5]),\n'
            '};\n'
            'console.log(JSON.stringify(out));\n'
        )
        node_cmd = ["node", "--input-type=module"]
        if _node_major() < 22:
            node_cmd += ["--experimental-loader", str(_ensure_node18_loader(tmp_dir))]
        node_cmd += ["-e", fe_script]
        fe_out = json.loads(subprocess.check_output(node_cmd, cwd=str(REPO_ROOT), text=True))
        (out_dir / f"{name}_fe.json").write_text(json.dumps(fe_out, ensure_ascii=False, indent=2), encoding="utf-8")

        sight_results = {}
        for label, cam, fe_diag in [
            ("inside_new_fe", CAM_INSIDE, fe_out["inside"]["domain_diag"]),
            ("outside_new_fe", CAM_OUTSIDE, fe_out["outside"]["domain_diag"]),
            ("inside_no_fe", CAM_INSIDE, None),
        ]:
            cmd = {
                "type": "vector_translate",
                "camera": cam,
                "options": {"format": "v2", "mode": "sight", "session_id": f"{name}_{label}"},
            }
            if fe_diag is not None:
                cmd["render_diag"] = {
                    "webgl": True,
                    "fx_sight": {
                        "layer1_three_fx": [],
                        "layer2_pixel_probe": {"enabled": False, "ab_enabled": False},
                        "domain_diag": fe_diag,
                    },
                }
            t_c = time.perf_counter()
            res = bridge.apply_live_command(cmd)
            compile_ms = round((time.perf_counter() - t_c) * 1000.0, 2)
            (out_dir / f"{name}_sight_{label}.json").write_text(json.dumps(res["payload"], ensure_ascii=False, indent=2), encoding="utf-8")
            (out_dir / f"{name}_sight_{label}.txt").write_text(res["summary_text"], encoding="utf-8")
            sight_results[label] = {
                "compile_ms_cpu": compile_ms,
                "domains": res["payload"]["sight"].get("domains", []),
                "anomalies": res["payload"]["sight"].get("anomalies", []),
            }

        return {
            "scene_id": scene_id,
            "clash": clash,
            "backend_advance_ms_cpu_avg": round(sum(adv_times) / len(adv_times), 3),
            "fe_inside_ms_cpu": fe_out["inside"]["fe_update_ms_cpu"],
            "fe_inside_bond_stats": fe_out["inside"]["bond_stats"],
            "fe_capped160_bond_stats": fe_out["capped_160"]["bond_stats"],
            "sight": sight_results,
        }

    summary = {
        "shibuya_scramble_solo": _run_case("new_solo", "shibuya_scramble", clash=False),
        "shibuya_scramble_clash": _run_case("new_clash", "shibuya_scramble", clash=True),
        "formal_tokyo_10km_solo": _run_case("formal_tokyo10km_solo", "tokyo_10km", clash=False),
    }
    (out_dir / "verification_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


async def _capture_cdp_shot(cdp, out_dir: Path, name: str, pixel_ab: bool = True) -> dict:
    shot = await cdp.call("Page.captureScreenshot", {"format": "png"})
    png_path = out_dir / f"{name}.png"
    png_path.write_bytes(base64.b64decode(shot["data"]))
    diag = await cdp.eval_js(
        f"window.__vwDiag.translateWorld({{include_sight: true, pixel_probe: true, pixel_ab: {'true' if pixel_ab else 'false'}}})",
        await_promise=True,
    )
    frame_ms = await cdp.eval_js("window.__ANIME_ARENA__?.diagnostics?.lastFrameMs ?? null")
    (out_dir / f"{name}_sight.json").write_text(json.dumps(diag.get("payload", {}), ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / f"{name}_sight.txt").write_text(diag.get("summary_text", ""), encoding="utf-8")
    return {
        "png": str(png_path.name),
        "last_frame_ms_gpu": frame_ms,
        "domains": diag.get("payload", {}).get("sight", {}).get("domains", []),
        "anomalies": diag.get("payload", {}).get("sight", {}).get("anomalies", []),
    }


async def run_chromium_cdp_verification(out_dir: Path) -> dict:
    sys.path.insert(0, str(TOOLS_DIR))
    import websockets
    from verify_vector_translator_browser import CDPClient, _free_port, _wait_for_cdp, _wait_for_server

    chrome_bin = os.environ.get("CHROME_BIN") or shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chromium-browser")
    if not chrome_bin:
        return {"ok": False, "status": "untested", "reason": "No Chromium binary found"}

    srv_port = _free_port()
    cdp_port = _free_port()
    base_url = f"http://127.0.0.1:{srv_port}"
    profile = tempfile.TemporaryDirectory(prefix="vw_yuta_cdp_")
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ENGINE_DIR)
    srv_proc = subprocess.Popen(
        [sys.executable, str(ENGINE_DIR / "web_bridge.py"), "--host", "127.0.0.1", "--port", str(srv_port)],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    chrome_proc = None
    report: dict = {"ok": False, "status": "untested", "captures": {}, "console_errors": [], "page_errors": []}
    try:
        await _wait_for_server("127.0.0.1", srv_port, timeout=30.0)
        chrome_proc = subprocess.Popen(
            [
                chrome_bin,
                "--headless=new",
                f"--remote-debugging-port={cdp_port}",
                f"--user-data-dir={profile.name}",
                "--window-size=1280,720",
                "--no-sandbox",
                "--disable-gpu-sandbox",
                "--use-gl=angle",
                "--use-angle=swiftshader-webgl",
                "--enable-webgl",
                "--ignore-gpu-blocklist",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        ws_url = await _wait_for_cdp(cdp_port, timeout=25.0)
        async with websockets.connect(ws_url, max_size=32 * 1024 * 1024) as ws:
            cdp = CDPClient(ws)
            await cdp.call("Page.enable")
            await cdp.call("Runtime.enable")

            async def _open_and_wait(url: str):
                nav = await cdp.call("Page.navigate", {"url": url})
                if nav.get("errorText"):
                    raise RuntimeError(f"Navigation blocked: {nav['errorText']}")
                deadline = time.monotonic() + 35.0
                while time.monotonic() < deadline:
                    ready = await cdp.eval_js(
                        "Boolean(window.__vwDiag && window.__ANIME_ARENA__?.ready && (window.__vwDiag.dump().state_frames?.length || 0) >= 3)"
                    )
                    if ready:
                        return
                    await asyncio.sleep(0.25)
                raise TimeoutError(f"Timed out waiting for arena ready at {url}")

            # 1. Shibuya Scramble Yuta: inside, outside, clash seam, 3-stage ladder, break/exit
            await _open_and_wait(f"{base_url}/?scene=shibuya_scramble&fighter=yuta&play=1&capture=1&diag=1")
            await cdp.key("keyDown", "5", "Digit5", 53)
            await asyncio.sleep(0.08)
            await cdp.key("keyUp", "5", "Digit5", 53)
            await asyncio.sleep(2.0)
            report["captures"]["shibuya_inside_t2s"] = await _capture_cdp_shot(cdp, out_dir, "chromium_inside_t2s", pixel_ab=True)

            # Switch to outside overview camera
            await cdp.eval_js("""(() => {
                window.__vwDiag?.setCameraPose?.([-42, 12, 14], [-7, 1.5, 0]);
            })()""")
            await asyncio.sleep(0.35)
            report["captures"]["shibuya_outside_t2s"] = await _capture_cdp_shot(cdp, out_dir, "chromium_outside_t2s", pixel_ab=True)

            # Check D over-budget capacity cap
            await cdp.eval_js("window.__vwDiag?.setBondCapacity?.(160)")
            await asyncio.sleep(0.25)
            report["captures"]["shibuya_cap160"] = await _capture_cdp_shot(cdp, out_dir, "chromium_cap160", pixel_ab=False)

            # 2. Formal Shibuya playtest entry (tokyo_10km)
            await _open_and_wait(f"{base_url}/?scene=tokyo_10km&fighter=yuta&play=1&capture=1&diag=1")
            await cdp.key("keyDown", "5", "Digit5", 53)
            await asyncio.sleep(0.08)
            await cdp.key("keyUp", "5", "Digit5", 53)
            await asyncio.sleep(2.0)
            report["captures"]["formal_tokyo10km"] = await _capture_cdp_shot(cdp, out_dir, "chromium_formal_tokyo10km", pixel_ab=True)

            report["console_errors"] = cdp.console_errors
            report["page_errors"] = cdp.page_errors
            report["ok"] = True
            report["status"] = "passed"
    except Exception as exc:
        report["ok"] = False
        report["status"] = "blocked_or_failed"
        report["reason"] = str(exc)
    finally:
        if chrome_proc is not None:
            chrome_proc.terminate()
            try:
                chrome_proc.wait(timeout=5)
            except Exception:
                chrome_proc.kill()
        srv_proc.terminate()
        try:
            srv_proc.wait(timeout=5)
        except Exception:
            srv_proc.kill()
        profile.cleanup()

    (out_dir / "chromium_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify LLM Sight domain diagnostics & Yuta authentic_mutual_love v1.")
    parser.add_argument("--out-dir", default="tmp/yuta_domain_sight_verify", help="Directory for raw exports & benchmarks")
    parser.add_argument("--chromium", action="store_true", help="Also run real Chromium WebGL2 CDP verification (for Dot)")
    args = parser.parse_args()

    out_dir = (REPO_ROOT / args.out_dir).resolve()
    with tempfile.TemporaryDirectory(prefix="vw_verify_") as td:
        tmp_dir = Path(td)
        print("[1/3] Running Python + Node unit tests...")
        test_timings = run_unit_tests(tmp_dir)
        print(f"      PASS: Python ({test_timings['python_unittest_ms']} ms) + Node ({test_timings['node_test_ms']} ms)")

        print("[2/3] Generating same-camera backend/frontend exports & CPU/instance benchmarks...")
        summary = run_exports_and_benchmarks(out_dir, tmp_dir)
        for key, data in summary.items():
            bs = data["fe_inside_bond_stats"]
            cap = data["fe_capped160_bond_stats"]
            doms = data["sight"]["inside_new_fe"]["domains"]
            anoms = [a["kind"] for a in data["sight"]["inside_new_fe"]["anomalies"]]
            print(
                f"      {key}: adv={data['backend_advance_ms_cpu_avg']}ms(CPU), "
                f"fe={data['fe_inside_ms_cpu']}ms(CPU), "
                f"bond={bs['drawn']}/{bs['capacity']}(drop={bs['dropped']}), "
                f"cap160_decor_drop={cap['buckets']['decor_swords']['dropped']}, "
                f"cap160_gp_drop={cap['buckets']['gameplay_swords']['dropped']}, "
                f"domains={[(d['domain_id'], d['visual_status']) for d in doms]}, anomalies={anoms}"
            )

        if args.chromium:
            print("[3/3] Running real Chromium WebGL2 CDP verification...")
            cdp_res = asyncio.run(run_chromium_cdp_verification(out_dir))
            print(f"      Chromium status={cdp_res['status']} ok={cdp_res['ok']} reason={cdp_res.get('reason', 'none')}")
        else:
            print("[3/3] Real Chromium WebGL2 CDP skipped (pass --chromium on a host allowing 127.0.0.1 loopback).")
    print(f"Exports written to: {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
