"""Generic observations, independent of game content."""

import unittest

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

    def test_nonzero_below_threshold(self):
        r = observe(bytes([1, 0, 0, 0]), bytes(4), 1, 1)
        self.assertTrue(r["facts"]["rgb_diff_nonzero"])
        self.assertEqual(r["verdict"], "BELOW_DETECTION_THRESHOLD")
        self.assertIn("有像素差异", r["summary_text"])

    def test_invalid_is_unknown_even_for_identical_images(self):
        for extra, submitted in [
            (dict(restored=bytes([1, 0, 0, 0])), True),
            (dict(isolated_target_only=False), True),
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
