"""Collect and validate a real /playtest negative control pair:
object stationary (same submitted mesh pose), camera-only turn input between draws.

Reuses tools/export_visual_original_pair.py validate_pair and the existing
visual_fixture /playtest route. No screenshot, GPU readback, replay, or pixel/occlusion claims.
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
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from export_visual_original_pair import validate_pair

# Fixed pre-measurement tolerances for VW-029 camera-only negative control.
MAX_CAMERA_POS_DRIFT_M = 0.001       # <= 1 mm
MAX_TARGET_POS_DRIFT_M = 0.001       # <= 1 mm
MAX_TARGET_ROT_DEG = 0.1             # <= 0.1 deg
MIN_CAMERA_DIR_CHANGE_DEG = 3.0      # >= 3.0 deg
PROJECTION_EPS = 1e-6


def _norm(v):
    length = math.sqrt(sum(x * x for x in v))
    if not math.isfinite(length) or length <= 1e-12:
        raise ValueError("Degenerate vector in matrix")
    return tuple(x / length for x in v)


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _angle_deg(a, b):
    cos_theta = max(-1.0, min(1.0, _dot(_norm(a), _norm(b))))
    return math.degrees(math.acos(cos_theta))


def _rotation_3x3(col_major_4x4):
    """Extract normalized 3x3 rotation columns (X, Y, Z) from column-major 4x4 matrix."""
    if len(col_major_4x4) != 16 or not all(math.isfinite(v) for v in col_major_4x4):
        raise ValueError("Invalid 4x4 matrix")
    c0 = _norm(col_major_4x4[0:3])
    c1 = _norm(col_major_4x4[4:7])
    c2 = _norm(col_major_4x4[8:11])
    return (c0, c1, c2)


def rotation_delta_deg(mat_a, mat_b):
    """Exact geodesic angle (deg) between the rotational parts of two 4x4 matrices."""
    ra = _rotation_3x3(mat_a)
    rb = _rotation_3x3(mat_b)
    # trace(R_a^T @ R_b) = sum_{i=0..2} dot(col_i(R_a), col_i(R_b))
    trace = sum(_dot(ra[i], rb[i]) for i in range(3))
    cos_theta = max(-1.0, min(1.0, (trace - 1.0) / 2.0))
    return math.degrees(math.acos(cos_theta))


def camera_forward(col_major_world):
    """Three.js camera looks down local -Z."""
    return (-col_major_world[8], -col_major_world[9], -col_major_world[10])


def projection_max_abs_diff(proj_a, proj_b):
    return max(abs(x - y) for x, y in zip(proj_a, proj_b))


def _pose_basis(mat):
    cols = _rotation_3x3(mat)
    if ([mat[i] for i in (3, 7, 11, 15)] != [0, 0, 0, 1] or
            any(abs(_dot(cols[i], cols[j])) > 1e-6 for i, j in ((0, 1), (1, 2), (0, 2)))):
        raise ValueError("Expected orthogonal affine basis")
    x, y, z = cols
    cross = [x[1]*y[2]-x[2]*y[1], x[2]*y[0]-x[0]*y[2], x[0]*y[1]-x[1]*y[0]]
    if _dot(cross, z) < 1 - 1e-6:
        raise ValueError("Reflected pose is unsupported")
    return [math.hypot(*mat[i:i+3]) for i in (0, 4, 8)]


def _check_draw(sample, expected):
    f, o, r = sample["frame"], sample["object"], sample["draw_receipt"]
    terrain = f["terrain_provenance"]
    if (not expected.get("id") or not expected.get("event_id") or
            any(r[k] != f[k] for k in ("epoch","state_seq","render_frame_id","rendered_terrain_version")) or
            any(r[k] != terrain[k] for k in ("scene_id","applied_state_seq")) or
            not (r["instance_id"] == o["id"] == expected["id"] and
                 r["source_event_id"] == o["source_event_id"] == o["event_id"] == expected["event_id"]) or
            o["cast_id"] is not None or o["render_state"] != "submitted_isolated"):
        raise ValueError("Original draw receipt does not match requested fixture or frame")
    if any(abs(k - 1) > 1e-6 for k in _pose_basis(f["camera"]["world"])):
        raise ValueError("Camera is not a rigid transform")
    poses = o["submitted_mesh_world_poses"]
    if len(set(p["id"] for p in poses)) != len(poses):
        raise ValueError("Duplicate mesh UUID")
    for mesh in poses:
        m = mesh["world_matrix"]
        if not mesh["id"] or list(m[12:15]) != list(mesh["world_xyz"]):
            raise ValueError("Mesh matrix and position disagree")
        _pose_basis(m)


def evaluate_camera_only_control(a, b, *, expected,
                                 max_cam_pos_drift_m=MAX_CAMERA_POS_DRIFT_M,
                                 max_target_pos_drift_m=MAX_TARGET_POS_DRIFT_M,
                                 max_target_rot_deg=MAX_TARGET_ROT_DEG,
                                 min_cam_dir_change_deg=MIN_CAMERA_DIR_CHANGE_DEG,
                                 projection_eps=PROJECTION_EPS):
    """Validate a two-draw pair against VW-029 camera-only negative control rules.

    Raises ValueError for structural/receipt/source/order violations (via validate_pair)
    or mismatched submitted mesh sets. Returns a structured report dict indicating
    whether the pair qualifies as a clean camera-only control.
    """
    # Reuse baseline VW-027/original-pair checks (source, scene, epoch, object,
    # event_id, strictly ordered draw receipts, camera mode/viewport/finiteness,
    # terrain_provenance matched & applied).
    for draw in (a, b):
        _check_draw(draw, expected)
    validate_pair(a, b)
    if not a["draw_receipt"]["observer_actor_id"] or a["draw_receipt"]["observer_actor_id"] != b["draw_receipt"]["observer_actor_id"]:
        raise ValueError("Player identity changed")

    fa, fb = a["frame"], b["frame"]
    ca, cb = fa["camera"], fb["camera"]

    cam_pos_drift_m = math.dist(ca["world"][12:15], cb["world"][12:15])
    cam_dir_change_deg = _angle_deg(camera_forward(ca["world"]), camera_forward(cb["world"]))
    proj_diff = projection_max_abs_diff(ca["projection"], cb["projection"])
    projection_changed = proj_diff > projection_eps
    viewport_changed = list(ca["viewport_px"]) != list(cb["viewport_px"])

    poses_a = {p["id"]: p for p in a["object"]["submitted_mesh_world_poses"]}
    poses_b = {p["id"]: p for p in b["object"]["submitted_mesh_world_poses"]}
    if not poses_a or set(poses_a) != set(poses_b):
        raise ValueError("Submitted mesh set is empty or changed between draws")

    max_obj_pos_drift_m = 0.0
    max_obj_rot_deg = 0.0
    mesh_deltas = []
    for mid in sorted(poses_a):
        pa, pb = poses_a[mid], poses_b[mid]
        scales = [_pose_basis(p["world_matrix"]) for p in (pa, pb)]
        if any(not math.isclose(x, y, abs_tol=1e-8, rel_tol=1e-6) for x, y in zip(*scales)):
            raise ValueError("Object scale changed across draws")
        pos_d = math.dist(pa["world_xyz"], pb["world_xyz"])
        rot_d = rotation_delta_deg(pa["world_matrix"], pb["world_matrix"])
        max_obj_pos_drift_m = max(max_obj_pos_drift_m, pos_d)
        max_obj_rot_deg = max(max_obj_rot_deg, rot_d)
        mesh_deltas.append({"id": mid, "pos_drift_m": pos_d, "rot_delta_deg": rot_d})

    failures = []
    if cam_pos_drift_m > max_cam_pos_drift_m:
        failures.append(f"camera_pos_drift_exceeded:{cam_pos_drift_m:.6f}m>{max_cam_pos_drift_m}m")
    if max_obj_pos_drift_m > max_target_pos_drift_m:
        failures.append(f"target_pos_drift_exceeded:{max_obj_pos_drift_m:.6f}m>{max_target_pos_drift_m}m")
    if max_obj_rot_deg > max_target_rot_deg:
        failures.append(f"target_rot_exceeded:{max_obj_rot_deg:.4f}deg>{max_target_rot_deg}deg")
    if cam_dir_change_deg < min_cam_dir_change_deg:
        failures.append(f"camera_dir_change_too_small:{cam_dir_change_deg:.4f}deg<{min_cam_dir_change_deg}deg")
    if projection_changed:
        failures.append(f"projection_changed:{proj_diff:.6e}>{projection_eps}")
    if viewport_changed:
        failures.append(f"viewport_changed:{ca['viewport_px']}!={cb['viewport_px']}")

    if projection_changed and not [f for f in failures if not f.startswith("projection_changed")]:
        status = "PROJECTION_CHANGED_EXCLUDED"
    elif failures:
        status = "REJECTED_NOT_CAMERA_ONLY"
    else:
        status = "CLEAN_CAMERA_ONLY_CONTROL"

    return {
        "clean_camera_only": len(failures) == 0,
        "status": status,
        "failures": failures,
        "metrics": {
            "camera_pos_drift_m": cam_pos_drift_m,
            "camera_dir_change_deg": cam_dir_change_deg,
            "target_max_pos_drift_m": max_obj_pos_drift_m,
            "target_max_rot_deg": max_obj_rot_deg,
            "projection_max_abs_diff": proj_diff,
            "projection_changed": projection_changed,
            "viewport_changed": viewport_changed,
            "submitted_mesh_count": len(mesh_deltas),
        },
        "mesh_deltas": mesh_deltas,
        "tolerances": {
            "max_camera_pos_drift_m": max_cam_pos_drift_m,
            "max_target_pos_drift_m": max_target_pos_drift_m,
            "max_target_rot_deg": max_target_rot_deg,
            "min_camera_dir_change_deg": min_cam_dir_change_deg,
            "projection_eps": projection_eps,
        },
        "pixel_match": "not_measured",
        "replay": "not_tested",
        "occlusion": "not_measured",
    }


def _right_drag_turn(page, dx=60, dy=0, steps=4):
    """Apply real unlocked right-button drag look input (mouseAim) on the canvas."""
    point = page.evaluate("""dx => {
      const c=document.querySelector("#stage"), b=c?.getBoundingClientRect();
      if (!b || document.pointerLockElement) return null;
      for (const fy of [.5,.4,.6,.3,.7]) for (const fx of [.5,.35,.65,.2,.8]) {
        const x=b.x+b.width*fx, y=b.y+b.height*fy;
        if (x+dx>b.left && x+dx<b.right && document.elementFromPoint(x,y)===c) return [x,y];
      }
      return null;
    }""", dx)
    if not point:
        raise RuntimeError("No unlocked game canvas drag target")
    sx, sy = point
    page.mouse.move(sx, sy)
    page.mouse.down(button="right")
    try:
        for i in range(1, steps + 1):
            page.mouse.move(sx + dx * i / steps, sy + dy * i / steps)
    finally:
        page.mouse.up(button="right")


def run(out, timeout, drag_dx=60):
    from playwright.sync_api import sync_playwright
    from visual_browser import enter

    out.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="camera-only-control-", dir=out))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    opener = build_opener(ProxyHandler({}))
    deadline = time.monotonic() + timeout
    server_env = {k: v for k, v in os.environ.items() if k.upper() in {
        "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "USERPROFILE",
        "APPDATA", "LOCALAPPDATA", "PYTHONUTF8", "VIRTUAL_ENV", "HOME",
    }}
    server_env["PYTHONPATH"] = str(ROOT / "engine")
    with (directory / "server.log").open("wb") as log:
        server = subprocess.Popen(
            [sys.executable, "-X", "utf8", str(HERE / "visual_fixture.py"), str(port), str(directory)],
            cwd=ROOT, stdout=log, stderr=log, env=server_env,
        )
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
                    time.sleep(0.2)
            with sync_playwright() as pw:
                options = {
                    "headless": True,
                    "args": ["--use-angle=swiftshader"],
                    "timeout": max(1, int(1000 * (deadline - time.monotonic()))),
                }
                if sys.platform == "win32":
                    options["channel"] = "msedge"
                browser = pw.chromium.launch(**options)
                try:
                    page = browser.new_page(viewport={"width": 480, "height": 270})
                    page.set_default_timeout(max(1, int(1000 * (deadline - time.monotonic()))))
                    errors = []
                    page.on("pageerror", lambda exc: errors.append(str(exc)))

                    def enable_history(route):
                        url = urlsplit(route.request.url)
                        query = dict(parse_qsl(url.query))
                        query["frame_history"] = "1"
                        route.fulfill(
                            status=302,
                            headers={"Location": url._replace(query=urlencode(query)).geturl()},
                        )

                    page.route(
                        lambda url: url.startswith(base + "/?scene=shibuya_ward_2025&")
                        and "frame_history=" not in url,
                        enable_history,
                        times=1,
                    )

                    def fixture(route):
                        prior = route.fetch(max_redirects=0, timeout=5000)
                        if prior.status != 200 or prior.url != base + "/anime_arena.js":
                            raise RuntimeError("Unexpected arena script response")
                        text = prior.text()
                        for name in ("visual_fixture.js", "visual_camera_only_probe.js"):
                            text += "\n" + (HERE / name).read_text(encoding="utf8")
                        route.fulfill(response=prior, body=text)

                    page.route(base + "/anime_arena.js", fixture, times=1)
                    enter(page, base, "gojo")
                    if not page.url.startswith(base + "/?scene=shibuya_ward_2025&") or "frame_history=1" not in page.url:
                        raise RuntimeError("Not on the expected loopback frame-history route")
                    # Register the built-in static prop (no skill cast, no event/hit).
                    expected = page.evaluate("() => window.registerCameraOnlyProp()")
                    first = None
                    settling = None
                    while time.monotonic() < deadline:
                        draw = page.evaluate("(args) => window.readCameraOnlyDraw(args)", {
                            "after": (first or settling)["frame"]["state_seq"] if (first or settling) else 0,
                            "waitMs": max(1, min(7000, int(1000 * (deadline - time.monotonic())))),
                        })
                        if not draw:
                            continue
                        if first is None:
                            if settling is None or projection_max_abs_diff(
                                settling["frame"]["camera"]["projection"], draw["frame"]["camera"]["projection"]
                            ) > PROJECTION_EPS:
                                settling = draw
                                continue
                            first = draw
                            (directory / "camera-only-first.json").write_text(json.dumps(first, indent=2), encoding="utf8")
                            _right_drag_turn(page, dx=drag_dx, dy=0, steps=4)
                            continue
                        verdict = evaluate_camera_only_control(first, draw, expected=expected)
                        if errors:
                            raise RuntimeError(f"Browser page errors: {errors[:2]}")
                        payload = {
                            "schema": "vw.camera_only_control_pair.v1",
                            "status": "CAPTURED_ORIGINALS_ONLY" if verdict["clean_camera_only"] else verdict["status"],
                            "control_verdict": verdict,
                            "fixture": "visual_fixture",
                            "input": {"kind": "right_button_drag_mouseAim", "dx_px": drag_dx, "dy_px": 0},
                            "requested_fixture": expected,
                            "frames": [first, draw],
                            "pixel_match": "not_measured",
                            "replay": "not_tested",
                            "occlusion": "not_measured",
                            "camera_basis": "camera-to-world and projection",
                            "pose_basis": "world matrices of ordinary submitted mesh objects",
                        }
                        dest = directory / "camera-only-control-pair.json"
                        dest.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf8")
                        print(dest)
                        return 0 if verdict["clean_camera_only"] else 2
                    raise TimeoutError("Two matching original draws for camera-only control not found")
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
    p.add_argument("--out", type=Path, default=ROOT / "tmp" / "camera-only-control")
    p.add_argument("--timeout", type=int, default=85)
    p.add_argument("--drag-dx", type=int, default=60, help="Horizontal right-drag pixels (>~22px for >=3 deg)")
    args = p.parse_args()
    if not 10 <= args.timeout <= 180:
        p.error("--timeout must be 10-180 seconds")
    if not 25 <= abs(args.drag_dx) <= 90:
        p.error("--drag-dx magnitude must be 25-90 pixels (drag, not click)")
    sys.exit(run(args.out, args.timeout, drag_dx=args.drag_dx))
