import unittest
from copy import deepcopy
from hashlib import sha256

import visual_evidence as ve


def _rgba_solid(w: int, h: int, r: int, g: int, b: int, a: int = 255) -> bytes:
    return bytes([r, g, b, a]) * (w * h)


def _rgba_with_patch(w: int, h: int, bg: tuple[int, int, int, int], fg: tuple[int, int, int, int]) -> bytes:
    buf = bytearray(bytes(bg) * (w * h))
    for y in range(h // 3, (2 * h) // 3):
        for x in range(w // 3, (2 * w) // 3):
            idx = (y * w + x) * 4
            buf[idx : idx + 4] = bytes(fg)
    return bytes(buf)


class TestSingleDrawEvidenceReceipt(unittest.TestCase):
    def setUp(self) -> None:
        self.w = 16
        self.h = 12
        self.on1 = _rgba_with_patch(self.w, self.h, (10, 12, 18, 255), (0, 220, 255, 255))
        self.off = _rgba_solid(self.w, self.h, 10, 12, 18, 255)
        self.on2 = bytes(self.on1)
        self.instance_id = "inst:target_a"
        self.event_id = "evt:101"
        self.engine_frame = {
            "scene_id": "shibuya_crossing",
            "epoch": 1,
            "state_seq": 42,
            "terrain_version": 7,
            "expects_vector_frame": True,
            "tick": 120,
            "sim_t": 2.0,
            "instances": {
                self.instance_id: {
                    "event_id": self.event_id,
                    "cast_id": "cast:1",
                    "target_id": "target:1",
                    "phase": "new_hit",
                    "triggered_this_frame": True,
                    "effect_active": True,
                }
            },
        }
        self.render_capture = {
            "scene_id": "shibuya_crossing",
            "epoch": 1,
            "state_seq": 42,
            "render_frame_id": 300,
            "rendered_terrain_version": 7,
            "terrain_provenance": {
                "status": "matched",
                "reason": "applied_exact",
                "scene_id": "shibuya_crossing",
                "applied_state_seq": 42,
            },
            "instance_id": self.instance_id,
            "source_event_id": self.event_id,
            "part_ids": ["part-uuid-core", "part-uuid-ring"],
            "isolated_target_only": True,
            "mesh_submitted": True,
            "drawn_instances": 2,
            "postprocessing_active": True,
            "fps_viewmodel_included": True,
            "camera_hash_before": "cam_pose_abc123",
            "camera_hash_after": "cam_pose_abc123",
            "readback_mode": "canvas_srgb_rgba8",
            "capture_ms": 14.5,
            "pixels": {
                "width": self.w,
                "height": self.h,
                "on1_rgba": self.on1,
                "off_rgba": self.off,
                "on2_rgba": self.on2,
            },
        }
        self.matching_stamps = {
            slot: {
                "scene_id": "shibuya_crossing",
                "epoch": 1,
                "state_seq": 42,
                "render_frame_id": 300,
                "instance_id": self.instance_id,
            }
            for slot in ("on1", "off", "on2")
        }

        self.render_capture.update(cast_id="cast:1",target_id="target:1")
        self.seal_example(self.render_capture)

    @staticmethod
    def seal_example(cap):
        identity = {k:cap[k] for k in ("scene_id","epoch","state_seq","render_frame_id",
                    "rendered_terrain_version","instance_id","source_event_id","part_ids","cast_id","target_id")}
        identity["camera_hash"] = cap["camera_hash_before"]
        px=cap["pixels"]
        cap["draw_receipt"] = {"identity":identity, "width":px["width"], "height":px["height"],
                "hashes":[sha256(px[k]).hexdigest() for k in ("on1_rgba","off_rgba","on2_rgba")],
                "read_passes":[{"width":px["width"],"height":px["height"],"mode":"canvas_sync"} for _ in range(3)],
                "mask_read":None}

    def test_complete_triplet_from_another_valid_draw_is_not_its_receipt(self):
        a=self.render_capture
        b=deepcopy(a); b["render_frame_id"] += 7
        for k in ("on1_rgba","off_rgba","on2_rgba"):
            b["pixels"][k]=bytes(v^15 for v in b["pixels"][k])
        self.seal_example(b)
        def verify(cap):
            return ve.compile_targeted_evidence(engine_frame=self.engine_frame, render_capture=cap,
                       instance_id=self.instance_id, require_draw_receipt=True)
        self.assertTrue(verify(a)["draw_receipt"]["verified"])
        self.assertTrue(verify(b)["draw_receipt"]["verified"])
        for c in ({**a,"pixels":b["pixels"]}, {**a,"cast_id":"another"},
                  {**a,"target_id":"another"}, {**a,"scene_id":None}, {**a,"render_frame_id":307},
                  {**a,"epoch":9},{**a,"instance_id":"other"}, {**a,"draw_receipt":None}):
            with self.subTest(keys=list(c)):
                self.assertFalse(verify(c)["facts"]["sample_valid"])
                self.assertNotIn("draw_receipt",verify(c))

    def test_positive_single_callback_receipt_passes(self) -> None:
        receipt = ve.bind_single_draw_evidence_receipt(
            engine_frame=self.engine_frame,
            render_capture=self.render_capture,
            instance_id=self.instance_id,
            image_frame_stamps=self.matching_stamps,
        )
        self.assertEqual(receipt["status"], "PASS")
        self.assertEqual(receipt["verdict"], "CONFIRMED_DIFF_DETECTED")
        self.assertEqual(receipt["binding"]["scene_id"], "shibuya_crossing")
        self.assertEqual(receipt["binding"]["epoch"], 1)
        self.assertEqual(receipt["binding"]["state_seq"], 42)
        self.assertEqual(receipt["binding"]["render_frame_id"], 300)
        self.assertEqual(receipt["binding"]["rendered_terrain_version"], 7)
        self.assertEqual(receipt["binding"]["camera_hash"], "cam_pose_abc123")
        self.assertEqual(receipt["binding"]["instance_id"], self.instance_id)
        self.assertEqual(receipt["binding"]["part_ids"], ["part-uuid-core", "part-uuid-ring"])
        self.assertEqual(receipt["binding"]["source_event_id"], self.event_id)
        self.assertEqual(receipt["images"]["width"], self.w)
        self.assertEqual(receipt["images"]["height"], self.h)
        self.assertTrue(receipt["images"]["restore_exact"])
        self.assertEqual(receipt["images"]["on1_sha256"], receipt["images"]["on2_sha256"])
        self.assertNotEqual(receipt["images"]["on1_sha256"], receipt["images"]["off_sha256"])

    def test_negative_wrong_frame_rejected(self) -> None:
        # Adjacent state_seq mismatch
        wrong_seq = {**self.render_capture, "state_seq": 41}
        res_seq = ve.bind_single_draw_evidence_receipt(
            engine_frame=self.engine_frame,
            render_capture=wrong_seq,
            instance_id=self.instance_id,
        )
        self.assertEqual(res_seq["status"], "FAIL")
        self.assertEqual(res_seq["verdict"], "UNVERIFIED_STATE_SEQ_MISMATCH")

        # Swapped scene_id mismatch
        wrong_scene = {**self.render_capture, "scene_id": "neighbor_scene"}
        res_scene = ve.bind_single_draw_evidence_receipt(
            engine_frame=self.engine_frame,
            render_capture=wrong_scene,
            instance_id=self.instance_id,
        )
        self.assertEqual(res_scene["status"], "FAIL")
        self.assertEqual(res_scene["verdict"], "UNVERIFIED_SCENE_MISMATCH")

        # Swapped adjacent-frame image stamp on `off`
        bad_stamps = {
            **self.matching_stamps,
            "off": {**self.matching_stamps["off"], "render_frame_id": 299},
        }
        res_stamp = ve.bind_single_draw_evidence_receipt(
            engine_frame=self.engine_frame,
            render_capture=self.render_capture,
            instance_id=self.instance_id,
            image_frame_stamps=bad_stamps,
        )
        self.assertEqual(res_stamp["status"], "FAIL")
        self.assertEqual(res_stamp["verdict"], "UNVERIFIED_IMAGE_FRAME_MISMATCH")

    def test_negative_wrong_object_rejected(self) -> None:
        # Swapped instance_id
        wrong_inst = {**self.render_capture, "instance_id": "inst:target_b"}
        res_inst = ve.bind_single_draw_evidence_receipt(
            engine_frame=self.engine_frame,
            render_capture=wrong_inst,
            instance_id=self.instance_id,
        )
        self.assertEqual(res_inst["status"], "FAIL")
        self.assertEqual(res_inst["verdict"], "UNVERIFIED_WRONG_INSTANCE")

        # Swapped source_event_id
        wrong_evt = {**self.render_capture, "source_event_id": "evt:other_999"}
        res_evt = ve.bind_single_draw_evidence_receipt(
            engine_frame=self.engine_frame,
            render_capture=wrong_evt,
            instance_id=self.instance_id,
        )
        self.assertEqual(res_evt["status"], "FAIL")
        self.assertEqual(res_evt["verdict"], "UNVERIFIED_SOURCE_EVENT")

        # Missing part_ids
        no_parts = {**self.render_capture, "part_ids": []}
        res_parts = ve.bind_single_draw_evidence_receipt(
            engine_frame=self.engine_frame,
            render_capture=no_parts,
            instance_id=self.instance_id,
        )
        self.assertEqual(res_parts["status"], "FAIL")
        self.assertEqual(res_parts["verdict"], "UNVERIFIED_MISSING_PART_IDS")

    def test_zero_diff_and_missing_or_unstable_images_fail_closed(self) -> None:
        # Submitted with zero pixel diff must NOT be PASS and must NOT assert occlusion
        zero_cap = {
            **self.render_capture,
            "pixels": {
                "width": self.w,
                "height": self.h,
                "on1_rgba": self.off,
                "off_rgba": self.off,
                "on2_rgba": self.off,
            },
        }
        res_zero = ve.bind_single_draw_evidence_receipt(
            engine_frame=self.engine_frame,
            render_capture=zero_cap,
            instance_id=self.instance_id,
        )
        self.assertEqual(res_zero["status"], "FAIL")
        self.assertEqual(res_zero["verdict"], "ZERO_PIXEL_DIFF")
        self.assertIn("does not assert occluded or undrawn", res_zero["reason"])

        # Missing raw images
        no_px = {**self.render_capture, "pixels": None}
        res_nopx = ve.bind_single_draw_evidence_receipt(
            engine_frame=self.engine_frame,
            render_capture=no_px,
            instance_id=self.instance_id,
        )
        self.assertEqual(res_nopx["status"], "FAIL")
        self.assertEqual(res_nopx["verdict"], "UNVERIFIED_NO_PIXELS")

        # Unstable restore (on2 != on1)
        unstable = {
            **self.render_capture,
            "pixels": {
                "width": self.w,
                "height": self.h,
                "on1_rgba": self.on1,
                "off_rgba": self.off,
                "on2_rgba": _rgba_solid(self.w, self.h, 255, 0, 0, 255),
            },
        }
        res_unstable = ve.bind_single_draw_evidence_receipt(
            engine_frame=self.engine_frame,
            render_capture=unstable,
            instance_id=self.instance_id,
        )
        self.assertEqual(res_unstable["status"], "FAIL")
        self.assertEqual(res_unstable["verdict"], "UNVERIFIED_UNSTABLE_RESTORE")
        self.assertFalse(res_unstable["images"]["restore_exact"])


if __name__ == "__main__":
    unittest.main()
