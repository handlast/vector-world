"""Generic observations, independent of game content."""

import base64
import json
import unittest

import numpy as np

try:
    from . import visual_evidence as ve
except ImportError:
    import visual_evidence as ve


def observe(on, off, w, h, *, restored=None, active=False, **overrides):
    event = dict(event_id="source", triggered_this_frame=False, effect_active=active)
    engine = dict(epoch=1, state_seq=1, terrain_version=1, instances={"sample": event})
    capture = dict(
        epoch=1,
        state_seq=1,
        rendered_terrain_version=1,
        render_frame_id=1,
        instance_id="sample",
        source_event_id="source",
        isolated_target_only=True,
        mesh_submitted=True,
        drawn_instances=1,
        camera_hash_before="p",
        camera_hash_after="p",
        pixels=dict(
            on1_rgba=on, off_rgba=off, on2_rgba=on if restored is None else restored, width=w, height=h
        ),
    )
    capture.update(overrides)
    return ve.compile_targeted_evidence(engine_frame=engine, render_capture=capture, instance_id="sample")


class Facts(unittest.TestCase):
    def test_draw_count_distinguishes_unknown_from_zero(self):
        rgba = bytes([8, 16, 24, 255])
        cases = (
            ("shared", dict(isolated_target_only=False, mesh_submitted=None, drawn_instances=None),
             None, None, "UNKNOWN_NOT_ISOLATED"),
            ("isolated_unknown_count", dict(drawn_instances=None),
             None, True, "UNVERIFIED_DRAW_COUNT"),
            ("invalid_bool_count", dict(drawn_instances=False),
             None, True, "UNVERIFIED_DRAW_COUNT"),
            ("explicit_zero", dict(mesh_submitted=False, drawn_instances=0),
             0, False, "UNVERIFIED_TARGET_NOT_SUBMITTED"),
            ("contradictory_zero", dict(drawn_instances=0),
             0, True, "UNVERIFIED_DRAW_COUNT"),
        )
        for name, capture, drawn, submitted, verdict in cases:
            with self.subTest(name=name):
                row = observe(rgba, rgba, 1, 1, active=True, **capture)
                public = json.loads(json.dumps(row))
                self.assertEqual(public["render_truth"]["drawn_instances"], drawn)
                self.assertEqual(public["verdict"], verdict)
                self.assertEqual(public["facts"], {
                    "mesh_submitted": submitted, "sample_valid": False, "rgb_diff_nonzero": None,
                })
                self.assertNotIn("未测得像素差异", public["summary_text"])

    def test_submitted_zero_regardless_of_trigger(self):
        for active in (False, True):
            with self.subTest(active=active):
                r = observe(bytes(16), bytes(16), 2, 2, active=active)
                self.assertEqual(
                    r["facts"], dict(mesh_submitted=True, sample_valid=True, rgb_diff_nonzero=False)
                )
                self.assertEqual(r["verdict"], "ZERO_PIXEL_DIFF")
                self.assertIn("已提交渲染，但开关该特效未测得像素差异", r["summary_text"])
                for word in ("未提交", "遮挡", "未触发"):
                    self.assertNotIn(word, r["summary_text"])

    def test_archived_inactive_zero(self):
        record = observe(bytes(4), bytes(4), 1, 1)
        record.pop("facts")
        record["verdict"] = "NOT_TRIGGERED"
        record["pixel_truth"].pop("grids")
        record["pixel_truth"]["status"] = "BELOW_DETECTION_THRESHOLD"
        self.assertIn("已提交渲染，但开关该特效未测得像素差异", ve.format_targeted_evidence(record))

    def test_archived_diff_requires_matching_isolated_submission(self):
        for changes in (dict(mesh_submitted=False), dict(isolated_target_only=False),
                        dict(drawn_instances=0), dict(instance_id="other"),
                        dict(source_event_id="other")):
            with self.subTest(changes=changes):
                record = observe(bytes([210] * 16), bytes(16), 2, 2, active=True)
                self.assertTrue(record["facts"]["sample_valid"])
                record["render_truth"].update(changes)  # stale cached facts
                self.assertFalse(ve.observation_facts(record)["sample_valid"])
                text = ve.format_targeted_evidence(record)
                self.assertIn("像素差异未知", text)
                for term in ("取样主色", "占屏", "投影", "差分质心", "CONFIRMED_DIFF_DETECTED"):
                    self.assertNotIn(term, text)

    def test_named_archive_cannot_treat_missing_sources_as_a_match(self):
        record = observe(bytes([210] * 16), bytes(16), 2, 2, active=True)
        record["engine_truth"]["event_id"] = None
        record["render_truth"]["source_event_id"] = None
        self.assertFalse(ve.observation_facts(record)["sample_valid"])

    def test_nonzero_pixels_without_submission_or_isolation(self):
        for changes in (dict(mesh_submitted=False), dict(isolated_target_only=False),
                        dict(drawn_instances=0), dict(drawn_instances=True)):
            with self.subTest(changes=changes):
                record = observe(bytes([210] * 16), bytes(16), 2, 2, **changes)
                self.assertTrue(record["verdict"].startswith(("UNKNOWN_", "UNVERIFIED_")))
                self.assertFalse(record["facts"]["sample_valid"])
                self.assertIsNone(record["facts"]["rgb_diff_nonzero"])
                self.assertNotIn("max_rgb_delta", record["pixel_truth"])
                self.assertIsNone(record["geometry_truth"])

    def test_nonzero_below_threshold(self):
        r = observe(bytes([1, 0, 0, 0]), bytes(4), 1, 1)
        self.assertTrue(r["facts"]["rgb_diff_nonzero"])
        self.assertEqual(r["verdict"], "BELOW_DETECTION_THRESHOLD")
        self.assertIn("有像素差异", r["summary_text"])

    def test_receipt_missing_or_bound_to_a_different_event_cannot_prove_absence(self):
        for fields, verdict in [
            (dict(mesh_submitted=None), "UNVERIFIED_SUBMISSION"),
            (dict(mesh_submitted=False, source_event_id="other"), "UNVERIFIED_SOURCE_EVENT"),
            (dict(mesh_submitted=False, state_seq=999), "UNVERIFIED_STATE_SEQ_MISMATCH"),
        ]:
            with self.subTest(fields=fields):
                rec = observe(bytes(4), bytes(4), 1, 1, **fields)
                self.assertEqual(rec["verdict"], verdict)
                self.assertIsNone(rec["facts"]["mesh_submitted"])
                self.assertFalse(rec["facts"]["sample_valid"])

    def test_invalid_is_unknown_even_for_identical_images(self):
        for extra, submitted in [
            (dict(restored=bytes([1, 0, 0, 0])), True),
            (dict(isolated_target_only=False), None),  # shared draw is not target-specific evidence
            (dict(mesh_submitted=False), False),
            (dict(mesh_submitted=None), None),
            (dict(pixels=None), True),
            (dict(instance_id="unrelated"), None),
        ]:
            with self.subTest(extra=extra):
                r = observe(bytes(4), bytes(4), 1, 1, **extra)
                self.assertEqual(
                    r["facts"], dict(mesh_submitted=submitted, sample_valid=False, rgb_diff_nonzero=None)
                )
                self.assertIn("像素差异未知", r["summary_text"])


class TerrainReceiptFacts(unittest.TestCase):
    def test_opted_in_binary_retains_original_exact_bytes(self):
        v = b"VEC1" + bytes(range(140))
        stamp = dict(epoch=8, state_seq=41, terrain_version=6)
        self.assertEqual(ve.tag_vector_bytes(stamp,v),
            b"VWT1" + bytes([8,0,0,0,41,0,0,0,6,0,0,0]) + v)

    def test_unknown_terrain_refuses_both_exits(self):
        engine = dict(epoch=1,state_seq=3,terrain_version=5,scene_id="arena",
            expects_vector_frame=False,instances={"part":{"event_id":"a","effect_active":True}})
        base = dict(epoch=1,state_seq=3,render_frame_id=80,rendered_terrain_version=5)
        row = dict(instance_id="part",source_event_id="a",isolated_target_only=True,
            mesh_submitted=False,drawn_instances=0,camera_hash_before="cam",camera_hash_after="cam")
        for evidence, expected in [
            ({"status":"unknown","reason":"missing_vector"},"missing_vector"),
            ({"status":"matched","scene_id":"neighbor","applied_state_seq":3},"receipt_engine_mismatch"),
            ({"status":"matched","scene_id":"arena","applied_state_seq":4},"receipt_engine_mismatch"),
        ]:
            with self.subTest(evidence=evidence):
                meta = {**base,"terrain_provenance":evidence}
                fast = ve.compile_quick_observe(engine_frame=engine,render_snapshot={**meta,"instances":[row]})
                target = ve.compile_targeted_evidence(engine_frame=engine,instance_id="part",render_capture={**meta,**row})
                self.assertEqual(fast["snapshot_status"],"unverified_frame_stamp")
                self.assertEqual(target["verdict"],"UNVERIFIED_TERRAIN_DESYNC")
                self.assertEqual(fast["terrain_provenance"]["reason"],expected)
                self.assertEqual(fast["terrain_provenance"],target["render_truth"]["terrain_provenance"])
                self.assertIsNone(target["facts"]["mesh_submitted"])


class QuickObserveProvenance(unittest.TestCase):
    def observe(self, *, stamp=None, rows=None):
        engine = dict(epoch=2, state_seq=11, terrain_version=4, instances={
            "sample": dict(event_id="new-event", phase="active"),
        })
        self.row = dict(instance_id="sample", source_event_id="new-event",
                        mesh_submitted=True, isolated_target_only=True,
                        in_frustum=True, screen_zone_9="TL")
        render = dict(epoch=2, state_seq=11, rendered_terrain_version=4, render_frame_id=16,
                      instances=[self.row] if rows is None else rows)
        render.update(stamp or {})
        return ve.compile_quick_observe(engine_frame=engine, render_snapshot=render)

    def test_valid_frame_keeps_target_and_render_only_rows(self):
        r = self.observe()
        self.assertEqual(r["frame_id"]["render_frame_id"], 16)
        self.assertEqual(r["objects"][0]["render_state"], "submitted_isolated")
        r = self.observe(rows=[self.row, dict(self.row, instance_id="orphan", source_event_id=None)])
        self.assertEqual({row["id"]: row["render_state"] for row in r["objects"]},
                         {"sample": "submitted_isolated", "orphan": "submitted_isolated"})

    def test_stale_or_unknown_frame_does_not_join(self):
        for stamp in (dict(epoch=1), dict(state_seq=10), dict(rendered_terrain_version=3),
                      dict(render_frame_id=0), dict(render_frame_id=True)):
            with self.subTest(stamp=stamp):
                r = self.observe(stamp=stamp)
                self.assertIsNone(r["frame_id"]["render_frame_id"])
                row = r["objects"][0]
                self.assertEqual(row["event_id"], "new-event")
                self.assertIsNone(row["source_event_id"])
                self.assertIsNone(row["screen_zone_9"])
                self.assertIsNone(row["in_frustum"])

    def test_same_frame_wrong_source_or_duplicate_does_not_join(self):
        self.observe()
        for rows in ([dict(self.row, source_event_id="old-event")],
                     [dict(self.row, source_event_id=None)],
                     [self.row, dict(self.row, mesh_submitted=False)]):
            with self.subTest(rows=rows):
                r = self.observe(rows=rows)
                self.assertEqual(r["frame_id"]["render_frame_id"], 16)
                row = r["objects"][0]
                self.assertIn(row["render_state"], {"unverified_source_event", "unverified_duplicate_instance"})
                self.assertIsNone(row["source_event_id"])
                self.assertIsNone(row["screen_zone_9"])


class Topology(unittest.TestCase):
    def test_pooling_does_not_bridge_gaps(self):
        # Two components fall in the very same text cell.
        width = 128
        on = bytearray(width * 4)
        on[0] = on[8] = 255
        r = observe(on, bytes(len(on)), width, 1)
        support = r["pixel_truth"]["grids"]["support"]
        self.assertEqual(support["components"], 2)
        self.assertEqual(support["empty_column_runs_px"], [1])
        self.assertEqual(support["rows"][0][0], "+")
        self.assertIsNone(r["geometry_truth"])
        self.assertNotIn("轮廓呈", r["summary_text"])

    def test_diagonal_and_enclosed_hole(self):
        # Connectivity and projected empty columns answer different questions.
        from scipy.ndimage import label

        mask = np.eye(3, dtype=bool)
        self.assertEqual(label(mask)[1], 3)
        pixels = np.repeat(mask.astype("uint8") * 255, 4).tobytes()
        r = observe(pixels, bytes(len(pixels)), 3, 3)
        self.assertEqual(r["pixel_truth"]["grids"]["support"]["components"], 1)
        mask = np.ones((5, 5), bool)
        mask[1:4, 1:4] = False
        pixels = np.repeat(mask.astype("uint8") * 255, 4).tobytes()
        r = observe(pixels, bytes(len(pixels)), 5, 5)
        self.assertEqual(r["pixel_truth"]["grids"]["support"]["rows"][2], "A...A")

    def test_independent_geometry_or_unknown(self):
        raw = bytes([255, 0, 0, 0, 255])
        mask = dict(
            kind="isolated_projection",
            epoch=1,
            state_seq=1,
            render_frame_id=1,
            instance_id="sample",
            source_event_id="source",
            part_ids=["piece"],
            rendered_terrain_version=1,
            camera_hash_before="p",
            width=5,
            height=1,
            mask_b64=base64.b64encode(raw).decode(),
        )

        def project(**changes):
            return observe(
                bytes([255] * 20), bytes(20), 5, 1, part_ids=["piece"], geometry_mask={**mask, **changes}
            )

        r = project()
        self.assertEqual(r["geometry_truth"]["components"], 2)
        self.assertEqual(r["pixel_truth"]["grids"]["support"]["components"], 1)
        self.assertIn("独立几何投影", r["summary_text"])
        for changes in [
            dict(render_frame_id=2),
            dict(part_ids=["other"]),
            dict(width=4),
            dict(mask_b64="AAAAAAE="),
            dict(source_event_id="stale"),
        ]:
            bad = project(**changes)
            self.assertIsNone(bad["geometry_truth"])
            self.assertTrue(bad["facts"]["sample_valid"])


class PresentedPeaks(unittest.TestCase):
    def test_same_projection_different_valleys(self):
        # Same bounds and two projected islands, different final sRGB images.
        width, height = 90, 10
        mask = np.zeros((height, width), np.uint8)
        mask[:, 10:30] = mask[:, 60:80] = 255

        def profile(bridge):
            image = np.repeat(mask[..., None], 4, axis=2)
            image[:, 30:60, :3] = bridge
            return ve.measure_peaks(image.tobytes(), bytes(image.size), mask.tobytes(), width, height)

        split, filled = profile(0), profile(255)
        self.assertEqual(split["peak_count"], 2)
        self.assertEqual(split["valleys"][0]["drop"], 1.0)
        self.assertEqual(split["valleys"][0]["michelson"], 1.0)
        self.assertEqual(split["deep_gaps"], 1)
        shallow = profile(254)
        self.assertEqual(shallow["peak_count"], 2)
        self.assertEqual(shallow["deep_gaps"], 0)
        self.assertTrue(all(p["prominence"] >= 0.08 for p in shallow["peaks"]))
        self.assertIn("等高峰可共用远处低谷", ve.describe_peaks(shallow))
        self.assertLess(shallow["valleys"][0]["michelson"], 0.01)
        self.assertGreater(shallow["luminance_range"][1], 0.99)
        self.assertEqual(filled["peak_count"], 1)
        self.assertEqual(filled["valleys"], [])
        self.assertGreater(split["strip_contrast"], filled["strip_contrast"])
        self.assertAlmostEqual(profile(128)["valleys"][0]["luminance"], 0.216, places=3)

    def test_background_is_not_a_target(self):
        pixel = np.zeros((5, 40, 4), np.uint8)
        pixel[:, 10:25, :3] = 255
        raw = pixel.tobytes()
        result = ve.measure_peaks(raw, raw, bytes([255] * 200), 40, 5)
        self.assertEqual(result["peak_count"], 0)
        self.assertIsNone(ve.measure_peaks(raw, raw, bytes(200), 40, 5))
