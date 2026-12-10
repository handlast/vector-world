import unittest

import numpy as np

import scene_destruction
import web_bridge


class WebBuildingsTest(unittest.TestCase):
    def bridge(self):
        bridge = web_bridge.ArenaBridge("shibuya_crossing")
        self.addCleanup(bridge.close)
        return bridge

    @staticmethod
    def body(bridge, target_id):
        for definition, geometry in zip(bridge._buildings, bridge._building_geometry):
            if definition["id"] == target_id:
                return geometry
        raise AssertionError("unknown compiled building")

    def test_named_black_hole_targets_real_tower_and_topples_its_upper_body(self):
        bridge = self.bridge()
        target = bridge._nearest_building()
        self.assertEqual(target["kind"], "skyscraper")
        self.assertEqual(target["integrity"], 1.0)
        collider, idx = self.body(bridge, target["id"])
        self.assertEqual(target["pos"], [collider.x, 0.0, collider.z])
        self.assertAlmostEqual(target["size"][1], collider.height)
        raster = bridge.game.rasterizer
        upper = idx[raster.positions[idx, 1] > collider.height * 0.80]
        self.assertGreater(len(upper), 10)
        bridge.vector_frame(force_full=True)
        result = bridge.apply_command({"type": "prompt_rule", "prompt": "召唤黑洞吞噬大楼"})
        self.assertEqual(result["effects"], [{"type": "spawn_black_hole", "target": target["id"]}])
        before_update = bridge.public_state()  # Must serialize live rigid debris without disconnecting.
        self.assertTrue(before_update["rigid_blocks"])
        self.assertEqual(before_update["black_holes"][0]["center"][::2], [collider.x, collider.z])
        after = next(item for item in before_update["buildings"] if item["id"] == target["id"])
        self.assertLess(after["integrity"], 0.30)
        self.assertNotIn(id(collider), bridge.game.collision.breached_colliders)
        self.assertTrue(bridge.game._destruction_claimed[upper].all())

        for _ in range(16):
            bridge.advance(0.05)
        # A rolling/leaning structure moves laterally too, rather than
        # forcing the whole piece into the ground to match a Y-only measure.
        self.assertGreater(np.count_nonzero(np.linalg.norm(raster.offsets[upper], axis=1) > 0.5), len(upper) // 2)
        delta = bridge.vector_frame(include_actors=False)
        self.assertGreater(len(delta), 24)
        self.assertTrue(bridge.public_state()["rigid_blocks"])

    def test_live_wall_opening_and_roof_no_longer_use_whole_building_box(self):
        bridge = self.bridge()
        game = bridge.game
        building = next(item for item in bridge._buildings if item["pos"] == [46.0, 0.0, 24.0])
        collider, _ = self.body(bridge, building["id"])
        a = bridge._duelist("gojo_satoru")
        a.anchor, a.base_y = (32.0, 24.0), 0.0
        wall = {"type": "player_dash", "actor_id": a.identifier, "yaw": -np.pi / 2}
        self.assertTrue(bridge.apply_command(wall)["blocked"])
        self.assertTrue(game.collision.blocked_3d(38, 6, 24))
        self.assertFalse(game.collision.blocked_3d(38, collider.height + 3, 24))
        self.assertGreater(game.collision.rooftop_height(46, 24, collider.height + 3), collider.height)

        # Deliberate partial face removal with no whole-building knockout.
        self.assertGreater(scene_destruction.destroy(
            game, "erase", (38, 7.5, 24), 11.5, strength=2,
            deform_ground=False, check_collapse=False,
        ), 0)
        self.assertFalse(game.collision.blocked_3d(38, 6, 24))
        self.assertTrue(game.collision.blocked_3d(54, 6, 24))
        self.assertNotIn(id(collider), game.collision.breached_colliders)
        # Detached rim blocks are still real solids until their first
        # few timesteps have carried them out of the body's opening.
        for _ in range(10):
            scene_destruction.update(game, 1 / 60)
        a.anchor = (32.0, 24.0)
        landed = bridge.apply_command(wall)
        self.assertFalse(landed["blocked"])
        self.assertAlmostEqual(landed["pos"][0], 43.5)
        # A destroyed roof does not keep acting as an invisible platform.
        self.assertGreater(scene_destruction.destroy(
            game, "erase", (46, collider.height, 24), 5.0, strength=2,
            deform_ground=False, check_collapse=False,
        ), 0)
        self.assertEqual(game.collision.rooftop_height(46, 24, collider.height + 3), 0.0)

    def test_actual_manual_purple_ray_breaks_near_face_and_replicates_debris(self):
        bridge = self.bridge()
        game = bridge.game
        target = bridge._nearest_building()
        collider, idx = self.body(bridge, target["id"])
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo.anchor, gojo.base_y = (collider.x + 25, collider.z), 0.0
        sukuna.anchor, sukuna.base_y = (collider.x - 17, collider.z), 0.0
        command = bridge.apply_command({"type": "player_control", "skill_key": "3",
                                        "actor_id": gojo.identifier, "active": True})
        self.assertTrue(command["ok"])
        self.assertEqual(bridge.director.active_chant.spec.skill, "hollow_purple")
        sukuna._player_controlled = True
        for _ in range(120):
            bridge.advance(0.08)
            if bridge.director.signature_beams:
                break
        self.assertTrue(bridge.director.signature_beams)
        self.assertFalse(game._destruction_claimed[idx].any(), "muzzle cue preceded wall contact")
        # Step the launched carrier, not another actor or city-wide damage cheat.
        for _ in range(35):
            bridge.advance(.04)
            if not any(p.skill_name == "hollow_purple" for p in game.combat_feel.projectiles):
                break
        state = bridge.public_state()
        self.assertTrue(state["rigid_blocks"])
        after = next(item for item in state["buildings"] if item["id"] == target["id"])
        self.assertLess(after["integrity"], 1.0)
        damaged = idx[game._destruction_claimed[idx]]
        self.assertGreater(len(damaged), 0)
        # Normal Purple is a local cross-section, not a guaranteed whole floor.
        self.assertTrue((game.rasterizer.positions[damaged,1] < collider.height*.7).all())
        self.assertFalse(game._destruction_claimed[idx[game.rasterizer.positions[idx,1] >= collider.height*.8]].any())
        displaced = np.asarray(sorted(game.displaced_env_indexes), dtype=np.intp)
        still_at_origin = (game.rasterizer.active[displaced]
                           & ~(np.abs(game.rasterizer.offsets[displaced]) > 1e-6).any(axis=1))
        simulated = {int(i) for ch in game.debris_chunks for block in ch.blocks for i in block.indices}
        self.assertTrue(set(displaced[still_at_origin]).issubset(simulated))


if __name__ == "__main__":
    unittest.main()
