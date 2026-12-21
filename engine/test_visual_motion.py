"""Constructed counterexamples only. No holdout inputs or expected verdicts."""
import json
import unittest

try:
    from .visual_evidence import compile_visual_motion
except ImportError:
    from visual_evidence import compile_visual_motion


def world(x=0, y=0, z=0, *, turn=0):
    # Exact quarter-turns about the world Z axis, column major.
    c, s = (0 if turn else 1), turn
    return [c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, x, y, z, 1]


def mesh(key="a", x=1, y=0, z=-4, **kwargs):
    return dict(id=key, world_matrix=world(x, y, z, **kwargs), world_xyz=[x, y, z])


def draw(n, *meshes, seq=7, eye=None, zoom=1, scene="room", epoch=1, segment="tab"):
    stamp = dict(epoch=epoch, state_seq=seq, render_frame_id=n, rendered_terrain_version=3)
    applied = dict(scene_id=scene, applied_state_seq=seq)
    camera = dict(mode="player", viewport_px=[400, 200], world=eye or world(),
                  projection=[zoom, 0, 0, 0, 0, 2*zoom, 0, 0, 0, 0, -1.02, -1, 0, 0, -0.2, 0])
    return dict(
        frame=dict(**stamp, segment=segment, page_ms=n*10, camera=camera,
                   state_terrain_version=3, terrain_alignment="matched",
                   terrain_provenance=dict(status="matched", reason=None, **applied)),
        draw_receipt=dict(**stamp, **applied, observer_actor_id="viewer",
                          instance_id="object", source_event_id="event"),
        object=dict(id="object", event_id="event", source_event_id="event", cast_id=None,
                    render_state="submitted_isolated", submitted_mesh_world_poses=list(meshes)),
    )


def pair(*frames):
    return dict(schema="vw.camera_only_control_pair.v1", fixture="visual_fixture",
                requested_fixture=dict(id="object", event_id="event"), frames=list(frames))


class Motion(unittest.TestCase):
    def checked(self, a, b):
        # Spoofed selection hints must not influence the measurements.
        report = compile_visual_motion(dict(pair(a, b), moved_submitted_meshes=["fake"],
                                            control_verdict={"clean_camera_only": True}))
        self.assertEqual(report["status"], "CONFIRMED", report.get("reason"))
        for key in ("pixel_contribution", "occlusion", "trajectory"):
            self.assertEqual(report[key], "UNKNOWN")
        json.dumps(report, allow_nan=False)
        return report["motion"]

    def unknown(self, data):
        report = compile_visual_motion(data)
        self.assertEqual(report["status"], "UNKNOWN")
        self.assertIsNone(report["motion"])
        self.assertNotIn("matrix_diagnostics", report)

    def test_same_state_different_draws_and_camera_roll(self):
        a, b = draw(1, mesh()), draw(3, mesh(), eye=world(turn=1))
        result = self.checked(a, b)
        self.assertEqual(compile_visual_motion(pair(a, b))["clocks"]["state_seq_delta"], 0)
        self.assertAlmostEqual(result["camera"]["rotation_deg"], 90)
        self.assertAlmostEqual(result["camera"]["forward_angle_deg"], 0)
        self.assertFalse(result["camera"]["translated"])
        self.assertFalse(result["projection"]["changed"])
        self.assertEqual(result["submitted"]["translation"], "none")
        screen = result["parts"][0]["predicted_screen"]
        self.assertEqual(screen["endpoints"][0]["xy_px"], [250, 100])
        self.assertAlmostEqual(screen["delta_px"][0], -50)
        self.assertAlmostEqual(screen["delta_px"][1], 50)
        b["draw_receipt"] = a["draw_receipt"]
        self.unknown(pair(a, b))

    def test_camera_position_and_mesh_translation_cancel_on_screen(self):
        result = self.checked(draw(1, mesh()), draw(2, mesh(x=2), eye=world(1)))
        self.assertEqual(result["camera"]["delta_m"], [1, 0, 0])
        self.assertFalse(result["camera"]["rotated"])
        self.assertEqual(result["submitted"]["common_delta_m"], [1, 0, 0])
        self.assertEqual(result["parts"][0]["predicted_screen"]["delta_px"], [0, 0])

    def test_zoom_only_then_viewport_only(self):
        a = draw(1, mesh())
        result = self.checked(a, draw(2, mesh(), zoom=2))
        self.assertFalse(result["camera"]["rotated"] or result["camera"]["translated"])
        self.assertFalse(result["parts"][0]["translated"] or result["parts"][0]["rotated"])
        self.assertTrue(result["projection"]["changed"])
        self.assertEqual(result["parts"][0]["predicted_screen"]["delta_px"], [50, 0])
        b = draw(2, mesh())
        b["frame"]["camera"]["viewport_px"] = [800, 400]
        projection = self.checked(a, b)["projection"]
        self.assertFalse(projection["changed"])
        self.assertTrue(projection["viewport_changed"])

    def test_line_of_sight_translation_without_screen_motion(self):
        result = self.checked(draw(1, mesh()), draw(2, mesh(x=2, z=-8)))
        self.assertEqual(result["submitted"]["common_delta_m"], [1, 0, -4])
        self.assertEqual(result["parts"][0]["predicted_screen"]["delta_px"], [0, 0])

    def test_no_mirrored_prediction_on_or_behind_eye_plane(self):
        for z in [0, 1]:
            result = self.checked(draw(1, mesh()), draw(2, mesh(z=z)))
            screen = result["parts"][0]["predicted_screen"]
            self.assertIsNone(screen["delta_px"])
            self.assertNotIn("xy_px", screen["endpoints"][1])
            self.assertEqual(screen["endpoints"][1]["status"], "UNKNOWN")
            self.assertEqual(result["submitted"]["translated_count"], 1)

    def test_opposing_motion_after_reordering_and_partial_rotation(self):
        a = draw(1, mesh("a", 1), mesh("b", -1))
        b = draw(2, mesh("b", -2, turn=1), mesh("a", 2))
        result = self.checked(a, b)
        summary = result["submitted"]
        self.assertEqual(summary["translation"], "different")
        self.assertEqual(summary["rotation"], "partial")
        self.assertIsNone(summary["common_delta_m"])
        self.assertIsNone(summary["rigid_transform"])
        self.assertEqual([p["indices"] for p in result["parts"]], [[0, 1], [1, 0]])
        self.assertEqual([p["delta_m"][0] for p in result["parts"]], [1, -1])
        self.assertAlmostEqual(result["parts"][1]["rotation_deg"], 90)

    def test_rigid_rotation_and_opposite_rotations(self):
        a = draw(1, mesh("a", 1), mesh("b", -1))
        b = draw(2, mesh("a", 0, 1, turn=1), mesh("b", 0, -1, turn=1))
        summary = self.checked(a, b)["submitted"]
        self.assertIsNone(summary["common_delta_m"])
        self.assertAlmostEqual(summary["rigid_transform"]["rotation_vector_deg"][2], 90)
        b = draw(2, mesh("a", 1, turn=-1), mesh("b", -1, turn=1))
        self.assertEqual(self.checked(a, b)["submitted"]["rotation"], "different")

    def test_scale_is_not_rotation(self):
        scaled = mesh()
        scaled["world_matrix"][0] = 2
        summary = self.checked(draw(1, mesh()), draw(2, scaled))["submitted"]
        self.assertTrue(summary["scale_changed"])
        self.assertEqual(summary["rotation"], "none")
        self.assertIsNone(summary["rigid_transform"])

    def test_absent_or_changed_mesh_identity(self):
        a = draw(1, mesh(), mesh("b"))
        for data in (None, {}, pair(), pair(a), pair(a, a, a), pair(a, draw(2)),
                     pair(a, draw(2, mesh())), pair(a, draw(2, mesh(), mesh())),
                     pair(a, draw(2, mesh(), mesh("c"))), pair(a, draw(2, mesh(), mesh("")))):
            self.unknown(data)

    def test_mixed_draws_and_bad_clocks(self):
        a = draw(2, mesh())
        for b in (draw(3, mesh(), scene="elsewhere"), draw(3, mesh(), epoch=2),
                  draw(3, mesh(), segment="other"), draw(2, mesh(), seq=8),
                  draw(1, mesh(), seq=9), draw(3, mesh(), seq=6)):
            self.unknown(pair(a, b))
        b = draw(3, mesh(), seq=8)
        self.checked(a, b)
        b["frame"]["page_ms"] = a["frame"]["page_ms"]
        self.unknown(pair(a, b))

    def test_persistent_terrain_and_contradictory_versions(self):
        a, b = draw(1, mesh()), draw(2, mesh(), seq=8)
        b["frame"]["terrain_provenance"]["applied_state_seq"] = 7
        b["draw_receipt"]["applied_state_seq"] = 7
        self.checked(a, b)
        b["frame"].update(state_terrain_version=4, rendered_terrain_version=4)
        b["draw_receipt"]["rendered_terrain_version"] = 4
        self.unknown(pair(a, b))

    def test_multiple_causes_can_coexist(self):
        a = draw(1, mesh("a"), mesh("b", -1))
        b = draw(2, mesh("a", 2), mesh("b", -1), eye=world(1, turn=1), zoom=2)
        result = self.checked(a, b)
        self.assertTrue(result["camera"]["translated"] and result["camera"]["rotated"])
        self.assertTrue(result["projection"]["changed"])
        self.assertEqual(result["submitted"]["translation"], "partial")
        self.assertIsNone(result["submitted"]["rigid_transform"])

    def test_bad_receipt_source_or_matrix(self):
        a = draw(1, mesh())
        for change in (
            lambda b: b.pop("draw_receipt"),
            lambda b: b["draw_receipt"].update(observer_actor_id="another"),
            lambda b: b["draw_receipt"].update(epoch=True),
            lambda b: b["draw_receipt"].update(applied_state_seq=1),
            lambda b: b["draw_receipt"].update(instance_id="different"),
            lambda b: b["draw_receipt"].update(source_event_id="different"),
            lambda b: b["object"].update(source_event_id="mixed"),
            lambda b: b["object"].update(render_state="not_submitted"),
            lambda b: b["frame"]["terrain_provenance"].update(status="unknown"),
            lambda b: b["frame"]["camera"]["projection"].__setitem__(0, float("nan")),
            lambda b: b["frame"]["camera"]["world"].__setitem__(0, 2),
            lambda b: b["object"]["submitted_mesh_world_poses"][0]["world_xyz"].pop(),
            lambda b: b["object"]["submitted_mesh_world_poses"][0]["world_matrix"].__setitem__(12, 2),
            lambda b: b["object"]["submitted_mesh_world_poses"][0]["world_matrix"].__setitem__(0, -1),
        ):
            with self.subTest(line=change.__code__.co_firstlineno):
                b = draw(2, mesh())
                change(b)
                self.unknown(pair(a, b))
        data = pair(a, draw(2, mesh()))
        data["requested_fixture"]["id"] = "another"
        self.unknown(data)

    def test_history_only_does_not_upgrade_to_a_draw_receipt(self):
        a, b = draw(1, mesh()), draw(2, mesh(x=2))
        data = dict(schema="vw.original_draw_pair.v1", fixture="visual_fixture", frames=[a, b])
        self.unknown(data)  # extra receipts are not in this export format
        for row in data["frames"]:
            del row["draw_receipt"], row["object"]["cast_id"]
        report = compile_visual_motion(data)
        self.assertEqual(report["status"], "UNKNOWN")
        self.assertIsNone(report["motion"])
        self.assertEqual(report["matrix_diagnostics"]["parts"][0]["distance_m"], 1)
        b["frame"]["segment"] = "different"
        self.unknown(data)
