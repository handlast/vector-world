#!/usr/bin/env python3
"""One-command verification harness for LLM Sight domain diagnostics & Yuta's authentic_mutual_love v1.

Usage:
  # Headless Python + Node unit tests + deterministic backend/frontend exports & benchmarks:
  python3 tools/verify_yuta_domain_sight.py

  # Also capture the live first-person cast with Chromium CDP; see each export for its evidence level:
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
from unittest.mock import patch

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


def _ensure_three_loader(tmp_dir: Path) -> Path:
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
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(ENGINE_DIR), env.get("PYTHONPATH"))))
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
        loader = _ensure_three_loader(tmp_dir)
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
        # Controlled benchmark: no AI casts. Duel input and WebGL are exercised separately.
        with patch("boss_ai.step_all", return_value=None):
            for _ in range(40):
                t0 = time.perf_counter()
                bridge.advance(0.05)
                adv_times.append((time.perf_counter() - t0) * 1000.0)
        snap = bridge.public_state()
        observed = {domain["id"] for domain in snap["domains"]}
        expected = {"authentic_mutual_love", "malevolent_shrine"} if clash else {"authentic_mutual_love"}
        if observed != expected:
            raise RuntimeError(f"{name}: expected domains {expected}, got {observed}")
        if clash and not all(domain["clashing"] for domain in snap["domains"]):
            raise RuntimeError(f"{name}: both fields exist but are not clashing")
        wire_path = out_dir / f"{name}_wire.json"
        wire_path.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")

        fe_script = (
            'import fs from "node:fs";\n'
            'import * as THREE from "three";\n'
            'import { DomainClashVfx } from "./web/domain_clash_vfx.js";\n'
            'import { BondEffects } from "./web/arena/bond_effects.js";\n'
            'import { createAnimeSkyDome } from "./web/anime_shaders.js";\n'
            f'const snap = JSON.parse(fs.readFileSync({json.dumps(str(wire_path))}, "utf8"));\n'
            'const runCap = (cap, view) => {\n'
            '  const scene = new THREE.Scene();\n'
            '  const vfx = new DomainClashVfx(scene);\n'
            '  const bond = new BondEffects(scene, { capacity: cap });\n'
            '  const sky = createAnimeSkyDome().material;\n'
            '  const cam = new THREE.PerspectiveCamera(view.fov_deg, view.aspect, view.near_m, view.far_m);\n'
            '  cam.position.set(...view.position);\n'
            '  cam.lookAt(cam.position.clone().add(new THREE.Vector3(...view.forward)));\n'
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
            f'  inside: runCap(768, {json.dumps(CAM_INSIDE)}),\n'
            f'  outside: runCap(768, {json.dumps(CAM_OUTSIDE)}),\n'
            f'  capped_160: runCap(160, {json.dumps(CAM_INSIDE)}),\n'
            '};\n'
            'console.log(JSON.stringify(out));\n'
        )
        node_cmd = ["node", "--input-type=module", "--experimental-loader", str(_ensure_three_loader(tmp_dir))]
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
    diag = await cdp.eval_js(
        f"window.__vwDiag.translate({{mode: \"sight\", format: \"v2\", max_bytes: 16000, include_sight: true, pixel_probe: {str(pixel_ab).lower()}, pixel_ab: {'true' if pixel_ab else 'false'}}})",
        await_promise=True,
    )
    if not isinstance(diag, dict) or not diag.get("ok") or "sight" not in diag.get("payload", {}):
        raise RuntimeError(f"{name}: browser translation failed or returned no sight payload")
    shot = await cdp.call("Page.captureScreenshot", {"format": "png"})
    png_path = out_dir / f"{name}.png"
    png_path.write_bytes(base64.b64decode(shot["data"]))
    frame_ms = await cdp.eval_js("window.__ANIME_ARENA__?.diagnostics?.lastFrameMs ?? null")
    (out_dir / f"{name}_sight.json").write_text(json.dumps(diag.get("payload", {}), ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / f"{name}_sight.txt").write_text(diag.get("summary_text", ""), encoding="utf-8")
    return {
        "png": str(png_path.name),
        "last_animation_frame_ms": frame_ms,
        "domains": diag.get("payload", {}).get("sight", {}).get("domains", []),
        "anomalies": diag.get("payload", {}).get("sight", {}).get("anomalies", []),
    }


async def run_chromium_cdp_verification(out_dir: Path, *, pixel_ab: bool = False, controlled: bool = False) -> dict:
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
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(ENGINE_DIR), env.get("PYTHONPATH"))))
    if controlled:
        fixture = (
            "import sys, uvicorn, boss_ai, web_bridge; "
            "from test_deathmatch_route_acceptance import _player_only_physics; "
            "boss_ai.step_all=_player_only_physics; "
            "web_bridge._auto_shutdown_delay=0; "
            "uvicorn.run(web_bridge.app, host='127.0.0.1', port=int(sys.argv[1]))"
        )
        server_cmd = [sys.executable, "-u", "-c", fixture, str(srv_port)]
    else:
        server_cmd = [sys.executable, str(ENGINE_DIR / "web_bridge.py"), "--host",
                      "127.0.0.1", "--port", str(srv_port), "--auto-shutdown-delay", "0"]
    srv_proc = subprocess.Popen(
        server_cmd,
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    chrome_proc = None
    report: dict = {"ok": False, "status": "untested", "captures": {}, "console_errors": [], "page_errors": [], "controlled": controlled}
    try:
        await _wait_for_server("127.0.0.1", srv_port, timeout=30.0)
        chrome_proc = subprocess.Popen(
            [
                chrome_bin,
                "--headless=new",
                f"--remote-debugging-port={cdp_port}",
                f"--user-data-dir={profile.name}",
                "--window-size=640,420",
                "--disable-dev-shm-usage",
                "--force-device-scale-factor=0.55",
                "--enable-unsafe-swiftshader",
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

            async def _wait_for(expression: str, description: str):
                deadline = time.monotonic() + 35.0
                while time.monotonic() < deadline:
                    if await cdp.eval_js(expression):
                        return
                    await asyncio.sleep(0.15)
                raise TimeoutError(description)

            await cdp.call("Page.navigate", {"url": base_url + "/playtest?diag=1"})
            await _wait_for("Boolean(document.querySelector('#match'))", "Missing playtest menu")
            await cdp.eval_js("""(() => {
                const form = document.querySelector('#match');
                form.fighter.value = 'yuta';
                form.play.value = '1';
                form.requestSubmit();
            })()""")
            await _wait_for("""Boolean(window.__ANIME_ARENA__?.ready &&
                (window.__vwDiag.dump().state_frames?.length ?? 0) >= 3 &&
                window.__ANIME_ARENA__.diagnostics.cameraMode === 'player' &&
                window.__ANIME_ARENA__.state.actors?.some(a => a.player_controlled && a.preset === 'yuta_okkotsu'))""",
                "Yuta first-person playtest not ready")
            report["captures"]["before_cast"] = await _capture_cdp_shot(cdp, out_dir, "before_cast", pixel_ab=False)
            if any(d["domain_id"] == "authentic_mutual_love" for d in report["captures"]["before_cast"]["domains"]):
                raise RuntimeError("Expected no Yuta domain before casting")
            await cdp.key("keyDown", "5", "Digit5", 53)
            await cdp.key("keyUp", "5", "Digit5", 53)
            await _wait_for("""Boolean(window.__ANIME_ARENA__?.diagnostics.domainVisuals.love
                ?.some(d => d.shell > 0.5))""", "Yuta domain never rendered after key 5")
            report["captures"]["after_cast"] = await _capture_cdp_shot(cdp, out_dir, "after_cast", pixel_ab=False)
            report["pixel_ab"] = {"status": "not_requested"}
            if pixel_ab:
                try:
                    report["captures"]["after_cast_pixel_probe"] = await _capture_cdp_shot(
                        cdp, out_dir, "after_cast_pixel_probe", pixel_ab=True)
                    report["pixel_ab"] = {"status": "exported", "per_shell_pixels": "unverified"}
                except Exception as exc:
                    report["pixel_ab"] = {"status": "unverified", "reason": str(exc)}
            domains = report["captures"]["after_cast"]["domains"]
            if not any(d["domain_id"] == "authentic_mutual_love" for d in domains):
                raise RuntimeError("The live sight export did not contain the Yuta domain")
            report["ok"] = not (cdp.page_errors or cdp.console_errors)
            report["status"] = "passed_live_cast_and_sight_export" if report["ok"] else "browser_errors"
    except Exception as exc:
        report["ok"] = False
        report["status"] = "blocked_or_failed"
        report["reason"] = str(exc)
    finally:
        if "cdp" in locals():
            report["console_errors"] = cdp.console_errors
            report["page_errors"] = cdp.page_errors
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
    parser.add_argument("--pixel-ab", action="store_true", help="With --chromium, also request the costly WebGL pixel probe")
    parser.add_argument("--controlled", action="store_true", help="With --chromium, freeze the AI sparring partner without changing player input or domain physics")
    args = parser.parse_args()
    if (args.pixel_ab or args.controlled) and not args.chromium:
        parser.error("--pixel-ab and --controlled require --chromium")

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
            cdp_res = asyncio.run(run_chromium_cdp_verification(out_dir, pixel_ab=args.pixel_ab, controlled=args.controlled))
            print(f"      Chromium status={cdp_res['status']} ok={cdp_res['ok']} reason={cdp_res.get('reason', 'none')}")
        else:
            print("[3/3] Real Chromium WebGL2 CDP skipped (pass --chromium on a host allowing 127.0.0.1 loopback).")
    print(f"Exports written to: {out_dir}")
    return 1 if args.chromium and not cdp_res["ok"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
