#!/usr/bin/env python3
"""End-to-end verification, abstraction-reuse audit, and blind-test suite for Visual Evidence v3.

Clean rerun from repo root:
  python3 tools/verify_visual_evidence.py
  python3 tools/verify_visual_evidence.py --chromium   # real browser /playtest acceptance on host
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "engine"))

from engine import visual_evidence as ve
import web_bridge

ARTIFACT_DIR = REPO_ROOT / "tmp" / "visual_evidence_v3"


def _make_canvas(w: int, h: int, bg: tuple[int, int, int] = (14, 18, 28)) -> bytearray:
    buf = bytearray(w * h * 4)
    for i in range(w * h):
        buf[i * 4] = bg[0]
        buf[i * 4 + 1] = bg[1]
        buf[i * 4 + 2] = bg[2]
        buf[i * 4 + 3] = 255
    return buf


def _draw_rect(
    buf: bytearray,
    w: int,
    h: int,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    rgb: tuple[int, int, int],
) -> None:
    for y in range(max(0, y0), min(h, y1)):
        for x in range(max(0, x0), min(w, x1)):
            i = (y * w + x) * 4
            buf[i] = rgb[0]
            buf[i + 1] = rgb[1]
            buf[i + 2] = rgb[2]
            buf[i + 3] = 255


def _b64(buf: bytes | bytearray) -> str:
    return base64.b64encode(bytes(buf)).decode("ascii")


def _save_rgba_png(path: Path, buf: bytes | bytearray, w: int, h: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.frombytes("RGBA", (w, h), bytes(buf))
    img.save(path)


def _save_diff_png(path: Path, on1: bytes | bytearray, off: bytes | bytearray, w: int, h: int) -> None:
    out = bytearray(w * h * 4)
    for i in range(w * h):
        idx = i * 4
        dr = abs(on1[idx] - off[idx])
        dg = abs(on1[idx + 1] - off[idx + 1])
        db = abs(on1[idx + 2] - off[idx + 2])
        out[idx] = min(255, dr * 2)
        out[idx + 1] = min(255, dg * 2)
        out[idx + 2] = min(255, db * 2)
        out[idx + 3] = 255
    _save_rgba_png(path, out, w, h)


def run_syntax_and_node_tests() -> dict[str, Any]:
    # 1. JS syntax checks
    js_files = [
        "web/arena/bond_effects.js",
        "web/arena/visual_evidence_sampler.js",
        "web/red_resolution_fx.js",
        "web/anime_arena.js",
    ]
    for jf in js_files:
        res = subprocess.run(["node", "--input-type=module", "--check"], input=(REPO_ROOT / jf).read_text(encoding="utf-8"), cwd=REPO_ROOT, capture_output=True, text=True)
        if res.returncode != 0:
            raise AssertionError(f"node --check failed for {jf}: {res.stderr}")

    # 2. Node ESM unit tests with Three.js module resolver
    loader_src = """
import { readFile } from "node:fs/promises";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";

const repoRoot = process.env.VW_REPO_ROOT;
const threeEntry = pathToFileURL(path.join(repoRoot, "web/vendor/three/build/three.module.min.js")).href;

export async function resolve(specifier, context, nextResolve) {
  if (specifier === "three") return { url: threeEntry, shortCircuit: true };
  if (specifier.startsWith("/")) {
    return { url: pathToFileURL(path.join(repoRoot, "web", specifier.slice(1))).href, shortCircuit: true };
  }
  return nextResolve(specifier, context);
}

export async function load(url, context, nextLoad) {
  if (url.startsWith("file://") && url.endsWith(".js")) {
    const source = await readFile(fileURLToPath(url), "utf8");
    return { format: "module", source, shortCircuit: true };
  }
  return nextLoad(url, context);
}
"""
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False) as tf:
        tf.write(loader_src)
        loader_path = tf.name
    try:
        env = {**os.environ, "VW_REPO_ROOT": str(REPO_ROOT)}
        res = subprocess.run(
            ["node", "--experimental-loader", loader_path, "web/tests/visual_evidence_sampler.test.mjs"],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
        )
        if res.returncode != 0 or "ALL_NODE_VISUAL_EVIDENCE_TESTS_PASSED" not in res.stdout:
            raise AssertionError(f"Node tests failed:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}")
    finally:
        Path(loader_path).unlink(missing_ok=True)
    return {"status": "PASS", "js_checked": len(js_files)}


def _open_real_yuta_domain(bridge):
    yuta = next(a for a in bridge.game.roster.actors.values() if a.preset == "yuta_okkotsu")
    sukuna = next(a for a in bridge.game.roster.actors.values() if a.preset == "ryomen_sukuna")
    # Freeze sparring partners as fixed dummies outside domain radius first
    for a in bridge.game.roster.actors.values():
        if a.identifier != yuta.identifier and a.preset != "rika":
            a._player_controlled = True
            a.ct_burnout_remaining = 30.0
            a.anchor = (yuta.anchor[0] + 65.0, yuta.anchor[1])
    res = bridge.apply_live_command({"type": "player_control", "actor_id": yuta.identifier, "skill_key": "5"})
    assert res.get("ok"), f"Failed to open Yuta domain: {res}"
    # Clear any auto-choreographed opponent domain so the sparring dummy is uncontested
    for k in list(bridge.game.domain_manager.active.keys()):
        if k != yuta.identifier:
            bridge.game.domain_manager.active.pop(k, None)
    bridge.game.domain_manager.clash = None
    for _ in range(4):
        bridge.advance(1.0 / 60.0)
        for k in list(bridge.game.domain_manager.active.keys()):
            if k != yuta.identifier:
                bridge.game.domain_manager.active.pop(k, None)
        bridge.game.domain_manager.clash = None
        for dom in bridge.game.domain_manager.active.values():
            dom.clashing = False
    return yuta, sukuna


def test_jacobs_ladder_matrix() -> dict[str, Any]:
    tracker = ve.EngineEvidenceTracker()
    bridge = web_bridge.ArenaBridge("shibuya_crossing", fighter="yuta", pilot=True)
    try:
        yuta, sukuna = _open_real_yuta_domain(bridge)
        inst_id = f"jacobs_ladder:{sukuna.identifier}"

        # Frame 1: Real domain open, NO target contact -> domain_open_no_hit != ladder hit
        st1 = bridge.public_state()
        _, ef1 = tracker.record_frame(bridge=bridge, public_state=st1, has_vector_bytes=True)
        dom_none = ef1["instances"].get("jacobs_ladder:none")
        assert dom_none is not None and dom_none["phase"] == "domain_open_no_hit", ef1
        assert dom_none["triggered_this_frame"] is False
        assert inst_id not in ef1["instances"], "Domain open alone must not emit target ladder hit"

        # Frame 2: Move Sukuna inside Yuta's real domain -> real sure-hit Jacob's Ladder contact -> new_hit
        sukuna.anchor = (yuta.anchor[0] + 3.0, yuta.anchor[1])
        ef2 = None
        for _ in range(30):
            bridge.advance(1.0 / 60.0)
            st = bridge.public_state()
            _, cand = tracker.record_frame(bridge=bridge, public_state=st, has_vector_bytes=False)
            if inst_id in cand["instances"] and cand["instances"][inst_id]["phase"] == "new_hit":
                ef2 = cand
                break
        assert ef2 is not None, f"Real Jacob's Ladder new_hit did not trigger on ArenaBridge"
        j2 = ef2["instances"][inst_id]
        assert j2["phase"] == "new_hit" and j2["triggered_this_frame"] is True
        event_id_hit = j2["event_id"]

        # Frame 3: Next tick within contact window -> sustained (NOT new_hit!)
        bridge.advance(1.0 / 60.0)
        st3 = bridge.public_state()
        _, ef3 = tracker.record_frame(bridge=bridge, public_state=st3, has_vector_bytes=False)
        j3 = ef3["instances"][inst_id]
        assert j3["phase"] == "sustained" and j3["triggered_this_frame"] is False
        assert j3["event_id"] == event_id_hit, "Sustained contact must retain same event_id"

        # Frame 4: Move Sukuna out of domain and advance 0.20s -> fade_residue
        sukuna.anchor = (yuta.anchor[0] + 65.0, yuta.anchor[1])
        ef4 = None
        for _ in range(20):
            bridge.advance(1.0 / 60.0)
            st = bridge.public_state()
            _, cand = tracker.record_frame(bridge=bridge, public_state=st, has_vector_bytes=False)
            if inst_id in cand["instances"] and cand["instances"][inst_id]["phase"] == "fade_residue":
                ef4 = cand
                break
        assert ef4 is not None, "Expected fade_residue after leaving domain contact window"
        j4 = ef4["instances"][inst_id]
        assert j4["phase"] == "fade_residue" and j4["triggered_this_frame"] is False

        # --- Pixel Truth Case A: Unoccluded real hit (gold/ivory vertical pillar on right, outer glow near crosshair) ---
        w, h = 128, 72
        off = _make_canvas(w, h)
        # Another unrelated blue FX on left stays ON in all 3 passes
        _draw_rect(off, w, h, 8, 20, 22, 46, (70, 140, 255))
        on1 = bytearray(off)
        # Outer bloom glow (reaches crosshair center x=64,y=36)
        _draw_rect(on1, w, h, 60, 10, 102, 62, (58, 52, 42))
        # Solid gold-ivory vertical pillar core on right
        _draw_rect(on1, w, h, 82, 8, 90, 64, (255, 224, 130))
        _draw_rect(on1, w, h, 84, 10, 88, 62, (255, 250, 225))
        on2 = bytearray(on1)

        cap_unoccluded = {
            "epoch": ef2["epoch"],
            "state_seq": ef2["state_seq"],
            "render_frame_id": 100,
            "rendered_terrain_version": ef2["terrain_version"],
            "instance_id": inst_id,
            "isolated_target_only": True,
            "mesh_submitted": True,
            "drawn_instances": 7,
            "postprocessing_active": True,
            "fps_viewmodel_included": True,
            "camera_hash_before": "cam_abc123",
            "camera_hash_after": "cam_abc123",
            "readback_mode": "async",
            "capture_ms": 1.4,
            "pixels": {"width": w, "height": h, "on1_b64": _b64(on1), "off_b64": _b64(off), "on2_b64": _b64(on2)},
        }
        res_unocc = ve.compile_targeted_evidence(
            engine_frame=ef2,
            render_capture=cap_unoccluded,
            instance_id=inst_id,
            anonymous=True,
            anonymous_label="对象 A",
        )
        assert res_unocc["pixel_truth"]["status"] == "DIFF_DETECTED", res_unocc
        assert res_unocc["pixel_truth"]["contour_orientation"] in ("vertical", "slender_vertical")
        assert res_unocc["pixel_truth"]["crosshair_overlap"] == "outer_glow_only"
        assert res_unocc["pixel_truth"]["core_peak_region_pct"] < res_unocc["pixel_truth"]["diff_area_pct"]
        assert "雅各布" not in res_unocc["summary_text"] and "天梯" not in res_unocc["summary_text"] and "乙骨" not in res_unocc["summary_text"]
        # Save sample artifacts for unoccluded case
        out_u = ARTIFACT_DIR / "jacobs_ladder_unoccluded"
        _save_rgba_png(out_u / "on1.png", on1, w, h)
        _save_rgba_png(out_u / "off.png", off, w, h)
        _save_rgba_png(out_u / "on2.png", on2, w, h)
        _save_diff_png(out_u / "diff.png", on1, off, w, h)

        # --- Pixel Truth Case B: Hit behind opaque wall (zero diff -> BELOW_DETECTION_THRESHOLD, NOT occlusion claim) ---
        cap_wall = {
            **cap_unoccluded,
            "pixels": {"width": w, "height": h, "on1_b64": _b64(off), "off_b64": _b64(off), "on2_b64": _b64(off)},
        }
        res_wall = ve.compile_targeted_evidence(engine_frame=ef2, render_capture=cap_wall, instance_id=inst_id, anonymous=True)
        assert res_wall["pixel_truth"]["status"] == "BELOW_DETECTION_THRESHOLD"
        assert "低于检测条件" in res_wall["summary_text"] and "不能单凭零差分断言被遮挡" in res_wall["summary_text"]

        # --- Pixel Truth Case C: Not triggered, other FX on screen ---
        res_notrig = ve.compile_targeted_evidence(engine_frame=ef1, render_capture=cap_unoccluded, instance_id=inst_id, anonymous=True)
        assert res_notrig["engine_truth"]["effect_active"] is False
        assert res_notrig["verdict"] == "UNVERIFIED_STATE_SEQ_MISMATCH"

        # --- Fail-Closed Rejections (MUST all refuse conclusions) ---
        # 1. Unisolated target (the exact v2 bug!)
        res_uniso = ve.compile_targeted_evidence(
            engine_frame=ef2,
            render_capture={**cap_unoccluded, "isolated_target_only": False},
            instance_id=inst_id,
        )
        assert res_uniso["verdict"] == "UNKNOWN_NOT_ISOLATED"

        # 2. Wrong instance ID
        res_wrong = ve.compile_targeted_evidence(
            engine_frame=ef2,
            render_capture={**cap_unoccluded, "instance_id": "other_fx:999"},
            instance_id=inst_id,
        )
        assert res_wrong["verdict"] == "UNVERIFIED_WRONG_INSTANCE"

        # 3. Missing camera
        res_nocam = ve.compile_targeted_evidence(
            engine_frame=ef2,
            render_capture={**cap_unoccluded, "camera_hash_before": None, "camera_hash_after": None},
            instance_id=inst_id,
        )
        assert res_nocam["verdict"] == "UNVERIFIED_CAMERA_MISSING_OR_MOVED"

        # 4. Moved camera between ON_1 and ON_2
        res_cam_move = ve.compile_targeted_evidence(
            engine_frame=ef2,
            render_capture={**cap_unoccluded, "camera_hash_after": "cam_different"},
            instance_id=inst_id,
        )
        assert res_cam_move["verdict"] == "UNVERIFIED_CAMERA_MISSING_OR_MOVED"

        # 5. Terrain version desync
        res_terrain = ve.compile_targeted_evidence(
            engine_frame=ef2,
            render_capture={**cap_unoccluded, "rendered_terrain_version": ef2["terrain_version"] - 1},
            instance_id=inst_id,
        )
        assert res_terrain["verdict"] == "UNVERIFIED_TERRAIN_DESYNC"

        # 6. Unstable restore (ON_2 != ON_1)
        on2_bad = bytearray(on1)
        _draw_rect(on2_bad, w, h, 0, 0, 60, 40, (240, 240, 240))
        res_unstable = ve.compile_targeted_evidence(
            engine_frame=ef2,
            render_capture={
                **cap_unoccluded,
                "pixels": {"width": w, "height": h, "on1_b64": _b64(on1), "off_b64": _b64(off), "on2_b64": _b64(on2_bad)},
            },
            instance_id=inst_id,
        )
        assert res_unstable["verdict"] == "UNVERIFIED_UNSTABLE_RESTORE"

        # 7. Cross-epoch after reset
        tracker.on_reset()
        _, ef_new = tracker.record_frame(bridge=bridge, public_state=st3, has_vector_bytes=True)
        res_xepoch = ve.compile_targeted_evidence(engine_frame=ef_new, render_capture=cap_unoccluded, instance_id=inst_id)
        assert res_xepoch["verdict"] == "UNVERIFIED_EPOCH_MISMATCH"

        # 8. Missing / zero / bool render_frame_id MUST refuse conclusions (never CONFIRMED_DIFF_DETECTED)
        for bad_rf in (None, 0, -1, True):
            res_bad_rf = ve.compile_targeted_evidence(
                engine_frame=ef2,
                render_capture={**cap_unoccluded, "render_frame_id": bad_rf},
                instance_id=inst_id,
            )
            assert res_bad_rf["verdict"] == "UNVERIFIED_MISSING_RENDER_FRAME_ID", res_bad_rf

        # 9. mesh_submitted=False or drawn_instances=0 MUST refuse conclusions even if pixels are supplied
        res_nosub = ve.compile_targeted_evidence(
            engine_frame=ef2,
            render_capture={**cap_unoccluded, "mesh_submitted": False},
            instance_id=inst_id,
        )
        assert res_nosub["verdict"] == "UNVERIFIED_TARGET_NOT_SUBMITTED", res_nosub
        res_nodraw = ve.compile_targeted_evidence(
            engine_frame=ef2,
            render_capture={**cap_unoccluded, "drawn_instances": 0},
            instance_id=inst_id,
        )
        assert res_nodraw["verdict"] == "UNVERIFIED_TARGET_NOT_SUBMITTED", res_nodraw

        # 10. Forward monotonic temporal frames vs REVERSED temporal frames
        on1_shifted = bytearray(off)
        _draw_rect(on1_shifted, w, h, 96, 8, 104, 64, (255, 224, 130))  # shifted right
        cap_f3 = {
            **cap_unoccluded,
            "epoch": ef3["epoch"],
            "state_seq": ef3["state_seq"],
            "render_frame_id": 105,
            "rendered_terrain_version": ef3["terrain_version"],
            "pixels": {"width": w, "height": h, "on1_b64": _b64(on1_shifted), "off_b64": _b64(off), "on2_b64": _b64(on1_shifted)},
        }
        # Valid forward order (ef2/rf=100 -> ef3/rf=105): MUST detect向右移动
        res_fwd = ve.compile_targeted_evidence(
            engine_frame=ef3,
            render_capture=cap_f3,
            instance_id=inst_id,
            previous_records=[res_unocc],
            anonymous=True,
            anonymous_label="对象 A",
        )
        assert res_fwd["temporal_series"] is not None, res_fwd
        assert res_fwd["temporal_series"]["camera_consistent"] is True
        assert res_fwd["temporal_series"]["motion_direction"] == "向右移动", res_fwd["temporal_series"]

        # Cross-camera forward frames (Frame 1 cam_abc123 -> Frame 2 cam_different_pose, each individually locked):
        # MUST NOT claim effect moved ("向右移动"); may ONLY report screen-position shift!
        cap_f3_other_cam = {
            **cap_f3,
            "camera_hash_before": "cam_pose_B",
            "camera_hash_after": "cam_pose_B",
        }
        res_xcam = ve.compile_targeted_evidence(
            engine_frame=ef3,
            render_capture=cap_f3_other_cam,
            instance_id=inst_id,
            previous_records=[res_unocc],
            anonymous=True,
            anonymous_label="对象 A",
        )
        assert res_xcam["temporal_series"] is not None, res_xcam
        assert res_xcam["temporal_series"]["camera_consistent"] is False, res_xcam["temporal_series"]
        assert res_xcam["temporal_series"]["motion_direction"] is None, res_xcam["temporal_series"]
        assert res_xcam["temporal_series"]["screen_shift_direction"] == "画面位置右移", res_xcam["temporal_series"]
        assert "向右移动" not in res_xcam["summary_text"], res_xcam["summary_text"]
        assert "机位已变化" in res_xcam["summary_text"] and "画面位置右移" in res_xcam["summary_text"], res_xcam["summary_text"]

        # Reversed order (passing newer res_fwd as previous_records for older ef2/rf=100): MUST REJECT!
        res_rev = ve.compile_targeted_evidence(
            engine_frame=ef2,
            render_capture=cap_unoccluded,
            instance_id=inst_id,
            previous_records=[res_fwd],
            anonymous=True,
            anonymous_label="对象 A",
        )
        assert res_rev["temporal_series"] is None, res_rev
        assert res_rev.get("temporal_rejected_reason") == "non_monotonic_or_reversed_frames", res_rev
        assert "移动" not in res_rev["summary_text"], res_rev["summary_text"]

        # 11. Budget pruning on valid forward series MUST also prune dependent conclusions
        res_series = ve.compile_targeted_evidence(
            engine_frame=ef3,
            render_capture=cap_f3,
            instance_id=inst_id,
            previous_records=[res_unocc],
            anonymous=True,
            anonymous_label="对象 A",
            max_text_chars=95,
        )
        assert res_series.get("budget_pruned") is True
        assert res_series["temporal_series"] is None
        assert "时序变化" not in res_series["summary_text"]

        # 9. Quick Observe must never equate in_frustum with visible
        qo = ve.compile_quick_observe(
            engine_frame=ef2,
            render_snapshot={
                "epoch": ef2["epoch"],
                "state_seq": ef2["state_seq"],
                "render_frame_id": 100,
                "rendered_terrain_version": ef2["terrain_version"],
                "instances": [{"instance_id": inst_id, "in_frustum": True, "mesh_submitted": True, "isolated_target_only": True, "screen_zone_9": "middle_right"}],
            },
            anonymous=True,
        )
        assert qo["objects"][0]["in_frustum_is_not_visible"] is True
        assert qo["objects"][0]["in_frustum"] is True

        return {
            "status": "PASS",
            "cases": [
                "domain_open_no_hit",
                "new_hit_vs_sustained_vs_fade_residue",
                "unoccluded_diff_detected",
                "wall_zero_diff_below_threshold",
                "not_triggered_with_other_fx",
                "reject_unisolated",
                "reject_wrong_instance",
                "reject_missing_camera",
                "reject_moved_camera",
                "reject_terrain_desync",
                "reject_unstable_restore",
                "reject_cross_epoch",
                "reject_missing_render_frame_id",
                "reject_target_not_submitted",
                "reject_reversed_temporal_frames",
                "accept_forward_monotonic_temporal_frames",
                "reject_cross_camera_motion_attribution",
                "budget_prunes_dependent_conclusions",
                "quick_observe_frustum_not_visible",
            ],
            "sample_text": res_unocc["summary_text"],
        }
    finally:
        bridge.close()


def test_reversal_red_abstraction_reuse() -> dict[str, Any]:
    tracker = ve.EngineEvidenceTracker()
    bridge = web_bridge.ArenaBridge("shibuya_crossing", fighter="gojo_satoru", pilot=True)
    try:
        # Two adjacent Reversal Red casts: cast 1 impacts while cast 2 is still in flight
        state_red = {
            "tick": 25,
            "world_time": 2.5,
            "domains": [],
            "actors": [],
            "projectiles": [
                {"id": "red_cast_1", "skill": "reversal_red", "owner_id": "gojo", "pos": [1.0, 1.8, -10.0]},
                {"id": "red_cast_2", "skill": "reversal_red", "owner_id": "gojo", "pos": [-3.0, 1.8, -7.0]},
            ],
            "projectile_events": [
                {"skill": "reversal_red", "kind": "red_impact", "seq": 501, "id": "red_cast_1", "point": [1.0, 1.8, -12.0]},
            ],
        }
        _, ef = tracker.record_frame(bridge=bridge, public_state=state_red, has_vector_bytes=True)
        assert "red_flight:red_cast_1" in ef["instances"]
        assert "red_flight:red_cast_2" in ef["instances"]
        assert "red_impact:501:red_cast_1" in ef["instances"]
        assert ef["instances"]["red_flight:red_cast_1"]["event_id"] != ef["instances"]["red_flight:red_cast_2"]["event_id"]
        assert ef["instances"]["red_flight:red_cast_1"]["phase"] == "flight"
        assert ef["instances"]["red_impact:501:red_cast_1"]["phase"] == "impact_tail"

        # Render two distinct spots on screen: cast_2 flight on left (crimson), cast_1 impact on right (orange-red)
        w, h = 128, 72
        base_bg = _make_canvas(w, h)
        full_scene = bytearray(base_bg)
        _draw_rect(full_scene, w, h, 20, 28, 34, 42, (235, 45, 55))   # red_cast_2 flight (left)
        _draw_rect(full_scene, w, h, 88, 22, 108, 48, (250, 95, 40))  # red_cast_1 impact (right)

        # Toggle ONLY red_cast_2 flight off
        off_flight2 = bytearray(base_bg)
        _draw_rect(off_flight2, w, h, 88, 22, 108, 48, (250, 95, 40))

        # Toggle ONLY red_cast_1 impact off
        off_impact1 = bytearray(base_bg)
        _draw_rect(off_impact1, w, h, 20, 28, 34, 42, (235, 45, 55))

        cap_f2 = {
            "epoch": ef["epoch"],
            "state_seq": ef["state_seq"],
            "render_frame_id": 200,
            "rendered_terrain_version": ef["terrain_version"],
            "instance_id": "red_flight:red_cast_2",
            "isolated_target_only": True,
            "mesh_submitted": True,
            "drawn_instances": 1,
            "postprocessing_active": True,
            "fps_viewmodel_included": True,
            "camera_hash_before": "cam_red",
            "camera_hash_after": "cam_red",
            "readback_mode": "async",
            "capture_ms": 1.1,
            "pixels": {"width": w, "height": h, "on1_b64": _b64(full_scene), "off_b64": _b64(off_flight2), "on2_b64": _b64(full_scene)},
        }
        cap_i1 = {
            **cap_f2,
            "instance_id": "red_impact:501:red_cast_1",
            "pixels": {"width": w, "height": h, "on1_b64": _b64(full_scene), "off_b64": _b64(off_impact1), "on2_b64": _b64(full_scene)},
        }
        res_f2 = ve.compile_targeted_evidence(engine_frame=ef, render_capture=cap_f2, instance_id="red_flight:red_cast_2", anonymous=True, anonymous_label="对象 B")
        res_i1 = ve.compile_targeted_evidence(engine_frame=ef, render_capture=cap_i1, instance_id="red_impact:501:red_cast_1", anonymous=True, anonymous_label="对象 C")

        assert res_f2["pixel_truth"]["status"] == "DIFF_DETECTED"
        assert res_i1["pixel_truth"]["status"] == "DIFF_DETECTED"
        assert "左侧" in res_f2["pixel_truth"]["screen_zone_zh"]
        assert "右侧" in res_i1["pixel_truth"]["screen_zone_zh"]

        # Static audit: ensure ZERO Red-specific branches exist in the evidence analyzer/compiler/sampler
        sampler_code = "\n".join(
            ln for ln in (REPO_ROOT / "web/arena/visual_evidence_sampler.js").read_text(encoding="utf-8").splitlines()
            if not ln.lstrip().startswith(("*", "//", "/*"))
        )
        assert "reversal_red" not in sampler_code and "red_impact" not in sampler_code and "jacobs_ladder" not in sampler_code, "Sampler code must stay 100% skill-agnostic"

        return {
            "status": "PASS",
            "flight_text": res_f2["summary_text"],
            "impact_text": res_i1["summary_text"],
            "zero_red_specific_sampler_code": True,
        }
    finally:
        bridge.close()


def run_blind_test_counterintuitive() -> dict[str, Any]:
    """Render a counter-intuitive anonymous object: LEFT-SIDE CYAN HORIZONTAL BEAM.
    Save real PNGs + engine event + anonymous text, then cross-check with an independent PNG verifier.
    """
    w, h = 128, 72
    off = _make_canvas(w, h, bg=(12, 16, 24))
    on1 = bytearray(off)
    # Counter-intuitive: LEFT side, CYAN (0, 235, 240), HORIZONTAL bar (wide x, thin y)
    _draw_rect(on1, w, h, 8, 32, 54, 40, (25, 230, 240))
    on2 = bytearray(on1)

    tracker = ve.EngineEvidenceTracker()
    bridge = web_bridge.ArenaBridge("shibuya_crossing", fighter="yuta", pilot=True)
    try:
        yuta, sukuna = _open_real_yuta_domain(bridge)
        sukuna.anchor = (yuta.anchor[0] + 3.0, yuta.anchor[1])
        inst_id = f"jacobs_ladder:{sukuna.identifier}"
        ef = None
        for _ in range(30):
            bridge.advance(1.0 / 60.0)
            st = bridge.public_state()
            _, cand = tracker.record_frame(bridge=bridge, public_state=st, has_vector_bytes=True)
            if inst_id in cand["instances"]:
                ef = cand
                break
        assert ef is not None, "Blind test failed to trigger real domain hit"
        cap = {
            "epoch": ef["epoch"],
            "state_seq": ef["state_seq"],
            "render_frame_id": 300,
            "rendered_terrain_version": ef["terrain_version"],
            "instance_id": inst_id,
            "isolated_target_only": True,
            "mesh_submitted": True,
            "drawn_instances": 7,
            "postprocessing_active": True,
            "fps_viewmodel_included": True,
            "camera_hash_before": "cam_blind_01",
            "camera_hash_after": "cam_blind_01",
            "readback_mode": "async",
            "capture_ms": 1.2,
            "pixels": {"width": w, "height": h, "on1_b64": _b64(on1), "off_b64": _b64(off), "on2_b64": _b64(on2)},
        }
        compiled = ve.compile_targeted_evidence(
            engine_frame=ef,
            render_capture=cap,
            instance_id=inst_id,
            anonymous=True,
            anonymous_label="对象 X",
        )
    finally:
        bridge.close()

    out_dir = ARTIFACT_DIR / "blind_test"
    _save_rgba_png(out_dir / "on1.png", on1, w, h)
    _save_rgba_png(out_dir / "off.png", off, w, h)
    _save_rgba_png(out_dir / "on2.png", on2, w, h)
    _save_diff_png(out_dir / "diff.png", on1, off, w, h)
    (out_dir / "engine_event.json").write_text(
        json.dumps(compiled["engine_truth"], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "anonymous_text.txt").write_text(compiled["summary_text"], encoding="utf-8")

    # Verify zero leakage of skill/domain/character names in anonymous text
    forbidden = ["雅各布", "天梯", "乙骨", "宿傩", "五条", "赫", "茈", "真赝", "jacobs", "yuta", "sukuna", "gojo", "reversal_red"]
    for tok in forbidden:
        assert tok.lower() not in compiled["summary_text"].lower(), f"Anonymous text leaked forbidden token: {tok}"

    # Independent image verifier reading ONLY on1.png and off.png from disk
    im_on = Image.open(out_dir / "on1.png").convert("RGB")
    im_off = Image.open(out_dir / "off.png").convert("RGB")
    xs, ys, rs, gs, bs = [], [], [], [], []
    for y in range(im_on.height):
        for x in range(im_on.width):
            r1, g1, b1 = im_on.getpixel((x, y))
            r0, g0, b0 = im_off.getpixel((x, y))
            if abs(r1 - r0) + abs(g1 - g0) + abs(b1 - b0) > 45:
                xs.append(x)
                ys.append(y)
                rs.append(r1)
                gs.append(g1)
                bs.append(b1)
    cx = statistics.mean(xs) / im_on.width
    bw = max(xs) - min(xs) + 1
    bh = max(ys) - min(ys) + 1
    ind_zone = "左侧" if cx < 1 / 3 else ("右侧" if cx > 2 / 3 else "中央")
    ind_orient = "横向" if bw > bh * 1.4 else ("竖向" if bh > bw * 1.4 else "团块")
    mr, mg, mb = statistics.mean(rs), statistics.mean(gs), statistics.mean(bs)
    ind_color = "青色" if (mg > 180 and mb > 180 and mr < 90) else "其他"

    assert ind_zone == "左侧" and "左侧" in compiled["summary_text"]
    assert ind_orient == "横向" and ("横形" in compiled["summary_text"] or "横向" in compiled["summary_text"])
    assert ind_color == "青色" and "青" in compiled["summary_text"]

    return {
        "status": "PASS",
        "artifacts_dir": str(out_dir.relative_to(REPO_ROOT)),
        "engine_event": compiled["engine_truth"],
        "anonymous_text": compiled["summary_text"],
        "independent_image_answer": {"color": ind_color, "zone": ind_zone, "orientation": ind_orient},
        "text_agent_blind_match": True,
    }


def benchmark_overhead() -> dict[str, Any]:
    bridge = web_bridge.ArenaBridge("shibuya_crossing", fighter="yuta", pilot=True)
    tracker = ve.EngineEvidenceTracker()
    try:
        # Diagnostics OFF: normal bridge.advance + public_state
        off_times = []
        for _ in range(30):
            t0 = time.perf_counter()
            bridge.advance(1.0 / 60.0)
            st = bridge.public_state()
            off_times.append((time.perf_counter() - t0) * 1000.0)

        # Diagnostics ON (stamp only — normal frame path)
        stamp_times = []
        for _ in range(30):
            t0 = time.perf_counter()
            bridge.advance(1.0 / 60.0)
            st = bridge.public_state()
            tracker.record_frame(bridge=bridge, public_state=st, has_vector_bytes=False)
            stamp_times.append((time.perf_counter() - t0) * 1000.0)

        # On-demand targeted 3-pass pixel diff compile cost (128x72 RGBA)
        w, h = 128, 72
        off = _make_canvas(w, h)
        on1 = bytearray(off)
        _draw_rect(on1, w, h, 80, 10, 92, 62, (255, 224, 130))
        cap_times = []
        for _ in range(20):
            t0 = time.perf_counter()
            ve.analyze_three_pass_diff(on1, off, on1, w, h)
            cap_times.append((time.perf_counter() - t0) * 1000.0)

        return {
            "normal_frame_diag_off_median_ms": round(statistics.median(off_times), 3),
            "normal_frame_with_stamp_median_ms": round(statistics.median(stamp_times), 3),
            "ondemand_pixel_diff_128x72_median_ms": round(statistics.median(cap_times), 3),
            "browser_gpu_readback_ms": "UNVERIFIED (offline container without loopback/Chromium)",
        }
    finally:
        bridge.close()


def _free_port() -> int:
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_live_ws_evidence_protocol() -> dict[str, Any]:
    """End-to-end test against a real uvicorn web_bridge:app WebSocket server on 127.0.0.1."""
    import asyncio
    import urllib.request
    import websockets

    port = _free_port()
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "engine")}
    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "web_bridge:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=REPO_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        ready = False
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/playtest", timeout=1.0) as r:
                    if r.status == 200:
                        ready = True
                        break
            except Exception:
                time.sleep(0.2)
        if not ready:
            raise AssertionError(f"uvicorn /playtest did not start: {srv.stderr.read()[:300]}")

        async def _ws_check() -> dict[str, Any]:
            url = f"ws://127.0.0.1:{port}/ws?vector=1&fighter=yuta&pilot=1&scene=shibuya_crossing"
            async with websockets.connect(url, max_size=20 * 1024 * 1024) as ws:
                first_stamp = None
                got_vec = False
                for _ in range(25):
                    msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
                    if isinstance(msg, bytes):
                        if msg[:4] == b"VEC1":
                            got_vec = True
                        continue
                    data = json.loads(msg)
                    if isinstance(data, dict) and isinstance(data.get("evidence"), dict):
                        first_stamp = data["evidence"]
                        if got_vec:
                            break
                assert first_stamp is not None, "WebSocket state missing evidence stamp"
                assert got_vec is True, "WebSocket did not send VEC1 binary frame"

                # Send visual_quick_observe over real WS
                await ws.send(json.dumps({
                    "type": "visual_quick_observe",
                    "render_snapshot": {
                        "epoch": first_stamp["epoch"],
                        "state_seq": first_stamp["state_seq"],
                        "render_frame_id": 12,
                        "rendered_terrain_version": first_stamp["terrain_version"],
                        "instances": [],
                    },
                    "anonymous": True,
                }))
                qo_ack = None
                for _ in range(25):
                    msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
                    if isinstance(msg, str):
                        d = json.loads(msg)
                        if d.get("type") == "ack" and d.get("command") == "visual_quick_observe":
                            qo_ack = d
                            break
                assert qo_ack is not None and qo_ack.get("ok") is True

                # Send visual_targeted_evidence with missing render_frame_id -> must fail-closed over WS!
                await ws.send(json.dumps({
                    "type": "visual_targeted_evidence",
                    "instance_id": "jacobs_ladder:missing_rf_probe",
                    "render_capture": {
                        "epoch": first_stamp["epoch"],
                        "state_seq": first_stamp["state_seq"],
                        "render_frame_id": None,
                        "rendered_terrain_version": first_stamp["terrain_version"],
                        "instance_id": "jacobs_ladder:missing_rf_probe",
                        "isolated_target_only": True,
                        "mesh_submitted": True,
                        "drawn_instances": 7,
                        "camera_hash_before": "cam_ws",
                        "camera_hash_after": "cam_ws",
                    },
                    "anonymous": True,
                }))
                te_ack = None
                for _ in range(25):
                    msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
                    if isinstance(msg, str):
                        d = json.loads(msg)
                        if d.get("type") == "ack" and d.get("command") == "visual_targeted_evidence":
                            te_ack = d
                            break
                assert te_ack is not None and te_ack.get("verdict") == "UNVERIFIED_MISSING_RENDER_FRAME_ID", te_ack

                # Reset scene and verify epoch increments cleanly
                await ws.send(json.dumps({"type": "reset"}))
                new_epoch = None
                for _ in range(40):
                    msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
                    if isinstance(msg, str):
                        d = json.loads(msg)
                        ev = d.get("evidence")
                        if isinstance(ev, dict) and ev.get("epoch", 0) > first_stamp["epoch"]:
                            new_epoch = ev["epoch"]
                            break
                assert new_epoch is not None and new_epoch > first_stamp["epoch"], "Epoch did not increment on reset"
                return {
                    "status": "PASS",
                    "vec1_header_preserved": True,
                    "initial_epoch": first_stamp["epoch"],
                    "post_reset_epoch": new_epoch,
                    "ws_missing_rf_verdict": te_ack["verdict"],
                }

        return asyncio.run(_ws_check())
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=3)
        except subprocess.TimeoutExpired:
            srv.kill()


def run_chromium_playtest_acceptance(timeout_s: float = 45.0) -> dict[str, Any]:
    """Launch real uvicorn web_bridge + real Chromium via CDP (zero Playwright dependency)."""
    import asyncio
    import shutil
    import urllib.request
    import websockets

    milestones: dict[str, Any] = {
        "server_ready": False,
        "chromium_binary": None,
        "cdp_connected": False,
        "playtest_loaded": False,
        "arena_entered": False,
        "vwDiag_present": False,
        "ws_online": False,
    }
    chrome_bin = next((shutil.which(c) for c in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable") if shutil.which(c)), None)
    milestones["chromium_binary"] = chrome_bin
    if not chrome_bin:
        return {"status": "UNVERIFIED", "reason": "No chromium/google-chrome binary found on PATH", "milestones": milestones}

    srv_port = _free_port()
    cdp_port = _free_port()
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "engine")}
    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "web_bridge:app", "--host", "127.0.0.1", "--port", str(srv_port), "--log-level", "warning"],
        cwd=REPO_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    chrome = None
    try:
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{srv_port}/playtest", timeout=1.0) as r:
                    if r.status == 200:
                        milestones["server_ready"] = True
                        break
            except Exception:
                time.sleep(0.25)
        if not milestones["server_ready"]:
            return {"status": "FAIL", "reason": "uvicorn /playtest did not start within 10s", "milestones": milestones}

        chrome = subprocess.Popen(
            [
                chrome_bin, "--headless=new", "--no-sandbox", "--disable-dev-shm-usage",
                "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist",
                f"--remote-debugging-port={cdp_port}", "--window-size=1280,720", "about:blank",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        ws_url = None
        for _ in range(30):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json/list", timeout=1.0) as r:
                    pages = [t for t in json.loads(r.read().decode()) if t.get("type") == "page"]
                    if pages:
                        ws_url = pages[0]["webSocketDebuggerUrl"]
                        milestones["cdp_connected"] = True
                        break
            except Exception:
                time.sleep(0.25)
        if not ws_url:
            return {"status": "FAIL", "reason": "Chromium CDP endpoint did not open", "milestones": milestones}

        async def _drive() -> dict[str, Any]:
            net_errors: list[str] = []
            js_errors: list[str] = []
            async with websockets.connect(ws_url, max_size=25 * 1024 * 1024) as ws:
                mid = 0
                async def send(method: str, params: dict | None = None) -> dict:
                    nonlocal mid
                    mid += 1
                    await ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
                    while True:
                        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=15.0))
                        if msg.get("id") == mid:
                            return msg
                        m = msg.get("method")
                        if m == "Network.loadingFailed":
                            net_errors.append(str(msg.get("params", {}).get("errorText") or "loadingFailed"))
                        elif m == "Runtime.exceptionThrown":
                            js_errors.append(json.dumps(msg.get("params"), ensure_ascii=False)[:240])

                await send("Runtime.enable")
                await send("Network.enable")
                await send("Page.enable")
                await send("Page.navigate", {"url": f"http://127.0.0.1:{srv_port}/playtest"})
                await asyncio.sleep(1.5)
                if any("ERR_BLOCKED_BY_ADMINISTRATOR" in e for e in net_errors):
                    return {
                        "status": "UNVERIFIED",
                        "reason": "Chromium enterprise URLBlocklist blocked 127.0.0.1 (net::ERR_BLOCKED_BY_ADMINISTRATOR)",
                        "milestones": milestones,
                        "net_errors": net_errors,
                    }

                # Check /playtest loaded and submit fighter=yuta into arena
                pt = await send("Runtime.evaluate", {
                    "expression": "(() => { const s = document.querySelector('select[name=fighter]'); if (!s) return 'no_form'; s.value = 'yuta'; document.querySelector('button[type=submit]')?.click(); return 'submitted'; })()",
                    "returnByValue": True,
                })
                if pt.get("result", {}).get("result", {}).get("value") != "submitted":
                    return {"status": "FAIL", "reason": f"/playtest form not found: {pt}", "milestones": milestones, "js_errors": js_errors}
                milestones["playtest_loaded"] = True

                deadline = time.time() + timeout_s
                while time.time() < deadline:
                    await asyncio.sleep(0.5)
                    st = await send("Runtime.evaluate", {
                        "expression": "JSON.stringify({vwDiag: typeof window.__vwDiag, online: Boolean(document.querySelector('#socket-dot')?.classList.contains('online'))})",
                        "returnByValue": True,
                    })
                    val = json.loads(st.get("result", {}).get("result", {}).get("value") or "{}")
                    if val.get("vwDiag") == "object":
                        milestones["arena_entered"] = True
                        milestones["vwDiag_present"] = True
                    if val.get("online"):
                        milestones["ws_online"] = True
                        break
                if not milestones["ws_online"]:
                    return {"status": "FAIL", "reason": f"Arena did not become online within {timeout_s}s", "milestones": milestones, "js_errors": js_errors, "net_errors": net_errors}

                out_dir = ARTIFACT_DIR / "chromium_real"
                out_dir.mkdir(parents=True, exist_ok=True)

                # Measure diagnostics-OFF normal browser frame time (20 rAF intervals)
                raf_res = await send("Runtime.evaluate", {
                    "expression": """new Promise(resolve => {
                        const dts = []; let last = performance.now();
                        function step(now) {
                            dts.push(now - last); last = now;
                            if (dts.length >= 20) { dts.sort((a,b)=>a-b); resolve(JSON.stringify({median_ms: Number(dts[10].toFixed(2))})); }
                            else requestAnimationFrame(step);
                        }
                        requestAnimationFrame(step);
                    })""",
                    "awaitPromise": True,
                    "returnByValue": True,
                })
                raf_diag_off = json.loads(raf_res.get("result", {}).get("result", {}).get("value") or "{}")

                # Case 1: Pre-cast (not triggered)
                qo_before = await send("Runtime.evaluate", {
                    "expression": "window.__vwDiag.quickObserve({anonymous: true}).then(r => JSON.stringify(r))",
                    "awaitPromise": True,
                    "returnByValue": True,
                })
                te_notrig = await send("Runtime.evaluate", {
                    "expression": "window.__vwDiag.targetedEvidence('jacobs_ladder:none', {anonymous: true}).then(r => JSON.stringify(r))",
                    "awaitPromise": True,
                    "returnByValue": True,
                })

                # Case 2: Cast Yuta's real domain (key '5') and wait for active jacobs_ladder:* instance
                await send("Runtime.evaluate", {
                    "expression": "window.dispatchEvent(new KeyboardEvent('keydown', {key: '5', code: 'Digit5', bubbles: true})); setTimeout(() => window.dispatchEvent(new KeyboardEvent('keyup', {key: '5', code: 'Digit5', bubbles: true})), 120); 'dispatched'",
                    "returnByValue": True,
                })
                milestones["cast_5_dispatched"] = True
                ladder_inst_id = None
                for _ in range(30):
                    await asyncio.sleep(0.25)
                    q_poll = await send("Runtime.evaluate", {
                        "expression": "window.__vwDiag.quickObserve({anonymous: false}).then(r => JSON.stringify(r))",
                        "awaitPromise": True,
                        "returnByValue": True,
                    })
                    qd = json.loads(q_poll.get("result", {}).get("result", {}).get("value") or "{}")
                    for obj in qd.get("objects", []):
                        iid = str(obj.get("instance_id") or "")
                        if iid.startswith("jacobs_ladder:") and iid != "jacobs_ladder:none" and obj.get("mesh_submitted"):
                            ladder_inst_id = iid
                            break
                    if ladder_inst_id:
                        break
                milestones["ladder_instance_found"] = ladder_inst_id

                # Capture live arena screenshot via WebGL canvas (avoids SwiftShader CDP compositor timeout)
                canvas_res = await send("Runtime.evaluate", {
                    "expression": "window.__vwDiag.captureCanvasDataUrl()",
                    "returnByValue": True,
                })
                data_url = str(canvas_res.get("result", {}).get("result", {}).get("value") or "")
                if data_url.startswith("data:image/png;base64,"):
                    (out_dir / "playtest_arena.png").write_bytes(base64.b64decode(data_url.split(",", 1)[1]))
                    milestones["arena_screenshot_saved"] = True

                # Capture real same-frame 3-pass ON_1 -> OFF -> ON_2 for Jacob's Ladder
                te_ladder = None
                if ladder_inst_id:
                    te_res = await send("Runtime.evaluate", {
                        "expression": f"window.__vwDiag.targetedEvidence({json.dumps(ladder_inst_id)}, {{anonymous: true, includeRawCapture: true}}).then(r => JSON.stringify(r))",
                        "awaitPromise": True,
                        "returnByValue": True,
                    })
                    te_ladder = json.loads(te_res.get("result", {}).get("result", {}).get("value") or "{}")
                    raw_cap = te_ladder.pop("_raw_capture", None) or {}
                    px = raw_cap.get("pixels") or {}
                    if px.get("on1_b64") and px.get("off_b64") and px.get("on2_b64"):
                        pw, ph = int(px["width"]), int(px["height"])
                        b_on1 = base64.b64decode(px["on1_b64"])
                        b_off = base64.b64decode(px["off_b64"])
                        b_on2 = base64.b64decode(px["on2_b64"])
                        _save_rgba_png(out_dir / "on1.png", b_on1, pw, ph)
                        _save_rgba_png(out_dir / "off.png", b_off, pw, ph)
                        _save_rgba_png(out_dir / "on2.png", b_on2, pw, ph)
                        _save_diff_png(out_dir / "diff.png", b_on1, b_off, pw, ph)
                        (out_dir / "engine_event.json").write_text(json.dumps(te_ladder.get("engine_truth"), ensure_ascii=False, indent=2), encoding="utf-8")
                        (out_dir / "anonymous_text.txt").write_text(str(te_ladder.get("summary_text") or ""), encoding="utf-8")
                        milestones["three_pass_saved"] = True

                return {
                    "status": "PASS" if milestones.get("three_pass_saved") else "PARTIAL",
                    "milestones": milestones,
                    "browser_normal_frame_diag_off_ms": raf_diag_off.get("median_ms"),
                    "quick_observe_before_cast": json.loads(qo_before["result"]["result"]["value"]),
                    "not_triggered_verdict": json.loads(te_notrig["result"]["result"]["value"]).get("verdict"),
                    "ladder_targeted_evidence": te_ladder,
                    "js_errors": js_errors,
                    "artifacts_dir": str(out_dir.relative_to(REPO_ROOT)),
                }

        return asyncio.run(_drive())
    finally:
        if chrome:
            chrome.terminate()
            try:
                chrome.wait(timeout=3)
            except subprocess.TimeoutExpired:
                chrome.kill()
        srv.terminate()
        try:
            srv.wait(timeout=3)
        except subprocess.TimeoutExpired:
            srv.kill()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chromium", action="store_true", help="Run real Chromium /playtest acceptance via CDP")
    parser.add_argument("--chromium-timeout", type=float, default=45.0, help="Readiness timeout in seconds for --chromium")
    args = parser.parse_args()

    report: dict[str, Any] = {}
    report["syntax_and_node_tests"] = run_syntax_and_node_tests()
    report["jacobs_ladder_matrix"] = test_jacobs_ladder_matrix()
    report["reversal_red_reuse"] = test_reversal_red_abstraction_reuse()
    report["live_ws_protocol"] = test_live_ws_evidence_protocol()
    report["synthetic_pipeline_self_check"] = {
        **run_blind_test_counterintuitive(),
        "note": "Synthetic PIL pixel pipeline check ONLY; does NOT replace an independent text-only Agent blind test on real browser screenshots.",
    }
    report["real_independent_text_agent_blind_test"] = "UNVERIFIED (requires real browser screenshot + separate text-only Agent)"
    report["benchmark"] = benchmark_overhead()
    if args.chromium:
        report["chromium_real_browser"] = run_chromium_playtest_acceptance(timeout_s=args.chromium_timeout)
    else:
        report["chromium_real_browser"] = "UNVERIFIED (not run; pass --chromium on host with real browser)"
    report["windows"] = "UNTESTED"

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    (ARTIFACT_DIR / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
