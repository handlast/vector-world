"""Unit tests for VW-029 camera-only negative control validator."""
import copy
import math
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import export_visual_camera_only_control as ctrl


def _rot_y_matrix(yaw_deg, tx=0.0, ty=0.0, tz=0.0):
    r = math.radians(yaw_deg)
    c, s = math.cos(r), math.sin(r)
    # Column-major 4x4 rotation around Y axis
    return [
        c, 0.0, -s, 0.0,
        0.0, 1.0, 0.0, 0.0,
        s, 0.0, c, 0.0,
        tx, ty, tz, 1.0,
    ]


def _proj_matrix(fov_scale=1.5):
    return [
        fov_scale, 0.0, 0.0, 0.0,
        0.0, fov_scale * 16.0 / 9.0, 0.0, 0.0,
        0.0, 0.0, -1.002, -1.0,
        0.0, 0.0, -0.2, 0.0,
    ]


def _make_sample(
    *,
    render_frame_id=10,
    state_seq=100,
    page_ms=1000.0,
    cam_yaw_deg=0.0,
    cam_pos=(0.0, 1.6, 5.0),
    cam_proj=None,
    obj_id="prop",
    event_id="evt-static-1",
    obj_yaw_deg=0.0,
    obj_pos=(-2.0, 2.0, -2.0),
    mesh_id="mesh-box-1",
    segment="seg-1",
    epoch=1,
    scene_id="shibuya_ward_2025",
):
    obj_mat = _rot_y_matrix(obj_yaw_deg, *obj_pos)
    return {
        "draw_receipt":{"epoch":epoch, "state_seq":state_seq, "render_frame_id":render_frame_id,
                        "rendered_terrain_version":1, "scene_id":scene_id, "applied_state_seq":state_seq,
                        "observer_actor_id":"player:p1", "instance_id":obj_id, "source_event_id":event_id},
        "frame": {
            "segment": segment,
            "epoch": epoch,
            "render_frame_id": render_frame_id,
            "state_seq": state_seq,
            "page_ms": page_ms,
            "rendered_terrain_version": 1,
            "state_terrain_version": 1,
            "terrain_alignment": "matched",
            "terrain_provenance": {
                "status": "matched",
                "reason": "ok",
                "scene_id": scene_id,
                "applied_state_seq": state_seq,
            },
            "camera": {
                "mode": "player",
                "viewport_px": [480, 270],
                "world": _rot_y_matrix(cam_yaw_deg, *cam_pos),
                "projection": list(cam_proj if cam_proj is not None else _proj_matrix()),
            },
        },
        "object": {
            "id": obj_id, "cast_id":None,
            "event_id": event_id,
            "source_event_id": event_id,
            "phase": "placed",
            "screen_zone_9": "center",
            "in_frustum": True,
            "render_state": "submitted_isolated",
            "submitted_mesh_world_poses": [
                {
                    "id": mesh_id,
                    "world_matrix": obj_mat,
                    "world_xyz": list(obj_pos),
                }
            ],
        },
    }


def evaluate(a,b):
    return ctrl.evaluate_camera_only_control(a,b,expected={"id":"prop","event_id":"evt-static-1"})


class TestCameraOnlyControl(unittest.TestCase):
    def test_positive_clean_camera_turn_only(self):
        a = _make_sample(render_frame_id=10, state_seq=100, page_ms=1000.0, cam_yaw_deg=0.0)
        b = _make_sample(
            render_frame_id=11,
            state_seq=101,
            page_ms=1016.0,
            cam_yaw_deg=8.0,
            cam_pos=(0.0004, 1.6, 5.0),  # 0.4 mm <= 1 mm
            obj_pos=(-2.0002, 2.0, -2.0),  # 0.2 mm <= 1 mm
            obj_yaw_deg=0.05,  # 0.05 deg <= 0.1 deg
        )
        res = evaluate(a, b)
        self.assertTrue(res["clean_camera_only"])
        self.assertEqual(res["status"], "CLEAN_CAMERA_ONLY_CONTROL")
        self.assertEqual(res["failures"], [])
        self.assertAlmostEqual(res["metrics"]["camera_dir_change_deg"], 8.0, places=3)
        self.assertEqual(res["pixel_match"], "not_measured")
        self.assertEqual(res["replay"], "not_tested")
        self.assertEqual(res["occlusion"], "not_measured")

    def test_negative_object_moved_or_rotated(self):
        a = _make_sample(render_frame_id=10, state_seq=100, page_ms=1000.0, cam_yaw_deg=0.0)
        b_pos = _make_sample(
            render_frame_id=11,
            state_seq=101,
            page_ms=1016.0,
            cam_yaw_deg=8.0,
            obj_pos=(-1.995, 2.0, -2.0),  # 5 mm > 1 mm
        )
        res_pos = evaluate(a, b_pos)
        self.assertFalse(res_pos["clean_camera_only"])
        self.assertEqual(res_pos["status"], "REJECTED_NOT_CAMERA_ONLY")
        self.assertTrue(any(f.startswith("target_pos_drift_exceeded") for f in res_pos["failures"]))

        b_rot = _make_sample(
            render_frame_id=11,
            state_seq=101,
            page_ms=1016.0,
            cam_yaw_deg=8.0,
            obj_yaw_deg=0.5,  # 0.5 deg > 0.1 deg
        )
        res_rot = evaluate(a, b_rot)
        self.assertFalse(res_rot["clean_camera_only"])
        self.assertTrue(any(f.startswith("target_rot_exceeded") for f in res_rot["failures"]))

    def test_negative_wrong_frame_or_object_receipt(self):
        a = _make_sample(render_frame_id=10, state_seq=100, page_ms=1000.0)
        # Wrong object/event receipt
        b_obj = _make_sample(
            render_frame_id=11, state_seq=101, page_ms=1016.0, cam_yaw_deg=8.0, event_id="evt-other"
        )
        with self.assertRaises(ValueError):
            evaluate(a, b_obj)
        # Non-increasing draw receipt
        b_order = _make_sample(
            render_frame_id=10, state_seq=101, page_ms=1016.0, cam_yaw_deg=8.0
        )
        with self.assertRaises(ValueError):
            evaluate(a, b_order)
        # Swapped submitted mesh ID
        b_mesh = copy.deepcopy(a)
        b_mesh["frame"]["render_frame_id"] = 11
        b_mesh["frame"]["state_seq"] = 101
        b_mesh["frame"]["page_ms"] = 1016.0
        b_mesh["frame"]["camera"]["world"] = _rot_y_matrix(8.0, 0.0, 1.6, 5.0)
        b_mesh["draw_receipt"].update(render_frame_id=11,state_seq=101,applied_state_seq=101)
        b_mesh["object"]["submitted_mesh_world_poses"][0]["id"] = "mesh-box-2"
        with self.assertRaises(ValueError):
            evaluate(a, b_mesh)

    def test_negative_zoom_only_without_camera_turn(self):
        a = _make_sample(render_frame_id=10, state_seq=100, page_ms=1000.0, cam_yaw_deg=0.0, cam_proj=_proj_matrix(1.5))
        b = _make_sample(render_frame_id=11, state_seq=101, page_ms=1016.0, cam_yaw_deg=0.0, cam_proj=_proj_matrix(2.2))
        res = evaluate(a, b)
        self.assertFalse(res["clean_camera_only"])
        self.assertEqual(res["status"], "REJECTED_NOT_CAMERA_ONLY")
        self.assertTrue(res["metrics"]["projection_changed"])
        self.assertTrue(any(f.startswith("camera_dir_change_too_small") for f in res["failures"]))
        self.assertTrue(any(f.startswith("projection_changed") for f in res["failures"]))

    def test_projection_changed_with_turn_is_separated_and_excluded(self):
        a = _make_sample(render_frame_id=10, state_seq=100, page_ms=1000.0, cam_yaw_deg=0.0, cam_proj=_proj_matrix(1.5))
        b = _make_sample(render_frame_id=11, state_seq=101, page_ms=1016.0, cam_yaw_deg=10.0, cam_proj=_proj_matrix(1.8))
        res = evaluate(a, b)
        self.assertFalse(res["clean_camera_only"])
        self.assertEqual(res["status"], "PROJECTION_CHANGED_EXCLUDED")
        self.assertTrue(res["metrics"]["projection_changed"])


    def test_wrong_target_consistent_on_both_draws(self):
        with self.assertRaises(ValueError):
            evaluate(_make_sample(obj_id="decoy"), _make_sample(obj_id="decoy",render_frame_id=11,state_seq=101,page_ms=1016,cam_yaw_deg=8))

    def test_replaced_receipt_and_pose_false_positives(self):
        a = _make_sample()
        b = _make_sample(render_frame_id=11,state_seq=101,page_ms=1016,cam_yaw_deg=8)
        for key, change in {
            "old_receipt": lambda x: x.update(draw_receipt=a["draw_receipt"]),
            "player_swapped": lambda x: x["draw_receipt"].update(observer_actor_id="other"),
            "scale": lambda x: x["object"]["submitted_mesh_world_poses"][0]["world_matrix"].__setitem__(0,2.0),
            "matrix_translation": lambda x: x["object"]["submitted_mesh_world_poses"][0]["world_matrix"].__setitem__(12,4.0),
            "NaN": lambda x: x["object"]["submitted_mesh_world_poses"][0]["world_xyz"].__setitem__(0,float("nan")),
            "duplicate_uuid": lambda x: x["object"]["submitted_mesh_world_poses"].append(x["object"]["submitted_mesh_world_poses"][0]),
            "no_submission": lambda x: x["object"].update(render_state="not_submitted"),
            "cast": lambda x: x["object"].update(cast_id="some-cast")
        }.items():
            with self.subTest(key):
                x=copy.deepcopy(b)
                change(x)
                with self.assertRaises(ValueError):
                    evaluate(a,x)
        b["frame"]["camera"]["world"][12]+=0.002
        self.assertFalse(evaluate(a,b)["clean_camera_only"])


if __name__ == "__main__":
    unittest.main()
