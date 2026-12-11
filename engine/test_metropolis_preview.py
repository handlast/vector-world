import collections
import struct
import unittest

import numpy as np

from web_bridge import ArenaBridge, VEC1_MAGIC, _classify_render_material
from scene_blueprint import discover_scenes, load_scene_blueprint


class MetropolisPreviewTest(unittest.TestCase):
    def test_old_blueprint_is_distinct_and_new_full_wire_materials_are_opt_in(self):
        scenes = discover_scenes()
        old = load_scene_blueprint(scenes["shibuya_crossing"])
        metro = load_scene_blueprint(scenes["shibuya_metropolis"])
        self.assertNotEqual(old.scene_id, metro.scene_id)
        self.assertEqual(metro.extent, 160.0)
        kinds = collections.Counter(prop["kind"] for prop in metro.props)
        for name in ("skyscraper", "vehicle", "train_car", "skybridge", "street_tree", "subway_entrance"):
            self.assertGreaterEqual(kinds[name], 1)
        bridge = ArenaBridge("shibuya_metropolis")
        self.addCleanup(bridge.close)
        packet = bridge.vector_frame(include_actors=False, force_full=True)
        magic, flags, n, changed, actor_n, _ = struct.unpack_from("<6I", packet)
        self.assertEqual((magic, flags, changed, actor_n), (VEC1_MAGIC, 5, n, 0))
        self.assertEqual(len(packet), 24 + n * 17)
        ids = np.frombuffer(packet, dtype="uint8", count=n, offset=24 + n * 16)
        self.assertEqual(set(ids), set(range(8)))
        bridge.game.rasterizer.offsets[0, 1] += .09
        delta = bridge.vector_frame(include_actors=False)
        self.assertFalse(struct.unpack_from("<I", delta, 4)[0] & 4)

    def test_metres_share_character_height_and_aim_with_movement_collision(self):
        bridge=ArenaBridge("shibuya_metropolis")
        self.addCleanup(bridge.close)
        gojo=bridge._duelist("gojo_satoru")
        self.assertIsNotNone(gojo)
        scale=float(gojo.size)
        state=bridge.public_state()
        actor=next(a for a in state["actors"] if a["id"]==gojo.identifier)
        self.assertEqual(state["unit_system"],"metre")
        self.assertAlmostEqual(actor["eye_height"],1.74*scale,places=3)
        self.assertAlmostEqual(actor["body_height"],1.90*scale,places=3)
        self.assertAlmostEqual(actor["body_radius"],.34*scale,places=3)
        sweep=bridge._player_sweep(gojo)
        self.assertAlmostEqual(sweep.head-sweep.feet,actor["body_height"],places=3)
        self.assertAlmostEqual(sweep.radius,actor["body_radius"],places=3)
        ray=bridge._fps_aim(gojo,{"view":"first_person","yaw":0,"pitch":0})
        self.assertAlmostEqual(ray.origin[1]-gojo.base_y,actor["eye_height"],places=3)
        bridge.reset("shibuya_crossing")
        self.assertEqual(bridge.game.scene_blueprint.human_body_height, 1.90)
        self.assertEqual(bridge.public_state()["unit_system"], "metre")
        crossing_gojo = bridge._duelist("gojo_satoru")
        crossing_sweep = bridge._player_sweep(crossing_gojo)
        self.assertAlmostEqual(crossing_sweep.head-crossing_sweep.feet, 1.90*crossing_gojo.size)
        old_wire = bridge.vector_frame(include_actors=False, force_full=True)
        self.assertFalse(struct.unpack_from("<I", old_wire, 4)[0] & 4)
        bridge.reset("shibuya_open")
        self.assertEqual(bridge.public_state()["unit_system"],"legacy")
        self.assertGreater(bridge._body_dims(bridge._duelist("gojo_satoru"))[0],4)

    def test_material_classifier_has_stable_precedence(self):
        self.assertEqual(_classify_render_material("lit-window"), 5)
        self.assertEqual(_classify_render_material("neon-window"), 2)
        self.assertEqual(_classify_render_material("steel-girder"), 3)
        self.assertEqual(_classify_render_material("road"), 4)
