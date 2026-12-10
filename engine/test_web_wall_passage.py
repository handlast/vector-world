"""Real Shibuya wall, physics and VEC1 regression; no fake render meshes."""

import math
import struct
import unittest

import numpy as np

import scene_destruction
import skill_effects
import skill_runtime
import web_bridge


def vector_records(frame):
    magic, flags, total, count, actors, _ = struct.unpack_from("<6I", frame)
    assert magic == web_bridge.VEC1_MAGIC and not actors
    if flags & 1:
        assert total == count
        ids, start = np.arange(count), 24
    else:
        ids = np.frombuffer(frame, "<u4", count, 24)
        start = 24 + 4 * count
    xyz = np.frombuffer(frame, "<f4", count * 3, start).reshape((-1, 3))
    scales = np.frombuffer(frame, "<u4", count, start + count * 12) >> 24
    return {int(i): (point, int(scale)) for i, point, scale in zip(ids, xyz, scales)}


class WallPassageTest(unittest.TestCase):
    def setUp(self):
        self.bridge = web_bridge.ArenaBridge("shibuya_crossing")
        self.addCleanup(self.bridge.close)
        self.game = game = self.bridge.game
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.collider, self.ids = next(
            body for body in self.bridge._building_geometry
            if (body[0].x, body[0].z) == (46.0, 24.0)
        )
        self.raster = game.rasterizer

    def dash(self, z, *, x=32.0, direction=1):
        self.gojo.anchor, self.gojo.base_y = (x, z), 0.0
        return self.bridge.apply_command({
            "type": "player_dash", "actor_id": self.gojo.identifier,
            "yaw": -direction * math.pi / 2,
        })

    def walk(self, z):
        self.gojo.anchor, self.gojo.base_y = (32.0, z), 0.0
        # Player control advances 9 m/s at the server's fixed 60 Hz tick.
        for _ in range(60):
            result = self.bridge.apply_command({
                "type": "player_control", "actor_id": self.gojo.identifier,
                "yaw": -math.pi / 2, "forward": 1,
            })
        return result

    def test_breach_clears_one_layer_with_adjacent_wall_and_roof_intact(self):
        g = self.game
        wall_x = self.collider.x - self.collider.half_width
        centers = self.raster.positions[self.ids]
        original_support = g.collision.support_height(46.0, 22.0, 24.0)
        initial = vector_records(self.bridge.vector_frame(include_actors=False))
        neighbor = int(self.ids[(centers[:, 0] == wall_x) & (centers[:, 1] > 2)
                               & (centers[:, 2] == 27.5)][0])
        for z in (20.5, 24.0, 27.5):
            self.assertTrue(self.dash(z)["blocked"])

        # A narrow vertical test cut (engine input, not a mock player skill)
        # detaches only one column from the west face of the actual midrise.
        height = 16.7
        curve = skill_effects.SpatialCurve(
            ((wall_x, 0.0, 24.0), (wall_x, height, 24.0)), (height,), height,
        )
        cut = scene_destruction.shred_curve(g, curve, 1.2, strength=1.5)
        self.assertEqual(len(cut), 6)
        self.assertTrue(set(cut).issubset(self.ids))
        self.assertTrue(all(initial[i][0][0] == wall_x and initial[i][0][2] == 24.0
                            and initial[i][1] > 0 for i in cut))
        self.assertTrue(self.dash(24.0)["blocked"])  # renderable debris still fills the hole
        for _ in range(240):
            scene_destruction.update(g, 1 / 60)
            if not g.debris_chunks:
                break
        self.assertFalse(g.debris_chunks)
        self.assertTrue(g.collision.rubble_surfaces)
        self.assertTrue(self.dash(24.0)["blocked"])  # settlement is not deletion

        # Clear the rubble at its settled position, not its pre-cut facade.
        # A nearby surface outside the blast remains even when the heap is removed.
        g.collision.add_rubble_surface(39.8, 40.0, 24.0, 24.2, 0.25)
        adjacent_support = g.collision.rubble_surfaces[-1]
        displaced = vector_records(self.bridge.vector_frame(include_actors=False))
        # Pieces now land on real lower pieces instead of all resetting to
        # a single ground height. Aim each clearing cast at the actual pile.
        cleared = 0
        for i in cut:
            if self.raster.active[i]:
                cleared += scene_destruction.destroy(
                    g, "erase", displaced[i][0], 0.10, deform_ground=False,
                )
        self.assertEqual(cleared, len(cut))
        self.assertEqual(g.collision.rubble_surfaces, [adjacent_support])
        self.assertFalse(g._settled_debris)
        self.assertNotIn(id(self.collider), g.collision.breached_colliders)
        self.assertEqual(g.collision.support_height(46.0, 22.0, 24.0), original_support)
        self.assertTrue(g.collision.blocked_3d(wall_x, 5.0, 27.5))
        self.assertFalse(g.collision.blocked_3d(wall_x, 5.0, 24.0))

        delta = vector_records(self.bridge.vector_frame(include_actors=False))
        self.assertEqual(set(delta), set(cut))
        self.assertTrue(all(displaced[i][1] == initial[i][1] and delta[i][1] == 0
                            for i in cut))
        full = vector_records(self.bridge.vector_frame(force_full=True, include_actors=False))
        np.testing.assert_allclose(full[neighbor][0], initial[neighbor][0])
        self.assertEqual(full[neighbor][1], initial[neighbor][1])
        self.assertTrue(all(full[i][1] == 0 for i in cut))
        self.assertFalse(self.dash(24.0)["blocked"])
        self.assertFalse(self.dash(24.0, x=43.5, direction=-1)["blocked"])
        self.assertTrue(self.dash(24.0, x=43.5)["blocked"])  # far face
        for z in (20.5, 27.5):
            self.assertTrue(self.dash(z)["blocked"])         # same layer, uncut neighbor
            self.assertLess(self.walk(z)["pos"][0], 37.0)
        self.assertGreater(self.walk(24.0)["pos"][0], 40.0)

        scene_destruction.reset(g)
        self.assertTrue(self.dash(24.0)["blocked"])
        restored = vector_records(self.bridge.vector_frame(force_full=True, include_actors=False))
        self.assertTrue(all(restored[i][1] == initial[i][1] for i in cut))

    def test_dynamic_fragment_is_solid_at_replicated_position_not_authored_cell(self):
        g = self.game
        wall_x = self.collider.x - self.collider.half_width
        centers = self.raster.positions[self.ids]
        target = int(self.ids[(centers[:, 0] == wall_x) & (centers[:, 2] == 24.0)
                              & np.isclose(centers[:, 1], 10.0)][0])
        old = self.raster.positions[target].copy()
        field = g.collision.vector_buildings
        self.bridge.vector_frame(include_actors=False)
        self.assertTrue(field.blocked(*old, radius=0.05, height=0.1))
        self.assertEqual(scene_destruction.destroy(
            g, "blast", old + (0.45, 0, 0), 0.9, strength=1.4,
            deform_ground=False, check_collapse=False,
        ), 1)
        for _ in range(33):
            scene_destruction.update(g, 1 / 60)
        self.assertTrue(g.debris_chunks)
        moved = self.raster.positions[target] + self.raster.offsets[target]
        self.assertLess(float(moved[0]), float(old[0]) - g.slash_system.environment_cell_size)
        self.assertFalse(field.blocked(*old, radius=0.05, height=0.1))
        self.assertTrue(field.blocked(*moved, radius=0.05, height=0.1))
        wire = vector_records(self.bridge.vector_frame(include_actors=False))
        np.testing.assert_allclose(wire[target][0], moved)
        self.assertGreater(wire[target][1], 0)
        self.assertEqual(scene_destruction.destroy(
            g, "erase", moved, 0.8, deform_ground=False, check_collapse=False,
        ), 1)
        self.assertFalse(field.blocked(*moved, radius=0.05, height=0.1))
        self.assertEqual(vector_records(self.bridge.vector_frame(include_actors=False))[target][1], 0)

    def test_rewind_restores_authored_vector_and_releases_settled_support(self):
        g = self.game
        authored = np.array((38.0, 10.0, 24.0), dtype=np.float32)
        self.assertEqual(scene_destruction.destroy(
            g, "blast", authored + (0.45, 0, 0), 0.9, strength=1.4,
            deform_ground=False, check_collapse=False,
        ), 1)
        for _ in range(300):
            scene_destruction.update(g, 1 / 60)
            if not g.debris_chunks:
                break
        self.assertFalse(g.debris_chunks)
        target, block = next(iter(g._settled_debris.items()))
        old_support = block.support
        old_rubble = self.raster.positions[target] + self.raster.offsets[target]
        self.assertIn(old_support, g.collision.rubble_surfaces)
        self.assertEqual(skill_runtime.restore_environment(g, "rewind", authored, 0.8, duration=0.1), 1)
        skill_runtime.update_fields_and_domains(g, 0.2)
        self.assertFalse(g._settled_debris)
        self.assertNotIn(old_support, g.collision.rubble_surfaces)
        np.testing.assert_allclose(self.raster.offsets[target], 0.0)
        self.assertEqual(scene_destruction.destroy(
            g, "erase", old_rubble, 0.8, deform_ground=False, check_collapse=False,
        ), 0)
        self.assertTrue(self.raster.active[target])


if __name__ == "__main__":
    unittest.main()
