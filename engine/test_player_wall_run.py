"""Normal-player wall traversal against the live Shinjuku vector facade."""
import math
import unittest
from contextlib import contextmanager

import numpy as np

import scene_destruction
import vertical_traversal
import web_bridge


class PlayerWallRunTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = web_bridge.ArenaBridge("shinjuku_ruins")
        cls.addClassCleanup(cls.bridge.close)

    def setUp(self):
        self.bridge.reset("shinjuku_ruins")
        self.game = self.bridge.game
        self.bridge.apply_command({"type": "set_replay_dummy", "active": True})
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.box = next(
            collider
            for collider, _ in self.bridge._building_geometry
            if (collider.x, collider.z) == (68.0, 18.0)
        )
        self.gojo.anchor = (50.0, self.box.z)
        self.gojo.base_y = self.game.collision.support_height(
            self.gojo.anchor[0], 0.0, self.gojo.anchor[1],
        )
        self.gojo._jump_vy = 0.0
        self.gojo._traverse_in_air = False
        self.gojo._traverse_ready_at = -1.0
        self.yaw = -math.pi / 2.0  # camera-forward is +X

    def control(self, **extra):
        return self.bridge.apply_command({
            "type": "player_control",
            "actor_id": self.gojo.identifier,
            "active": True,
            "yaw": self.yaw,
            **extra,
        })

    def traverse(self):
        return self.bridge.apply_command({
            "type": "player_traverse",
            "actor_id": self.gojo.identifier,
            "forward": 1.0,
            "strafe": 0.0,
            "yaw": self.yaw,
        })

    @contextmanager
    def relocated_ceiling(self, height):
        raster = self.game.rasterizer
        solid = self.bridge._vector_solid
        index = int(np.flatnonzero(solid & (raster.positions[:len(solid), 0] > 40))[0])
        half = self.bridge._vector_half_sizes[index]
        old_offset = raster.offsets[index].copy()
        old_claimed = bool(self.game.slash_system.claimed[index])
        x, z = self.gojo.anchor
        raster.offsets[index] = np.array([x, height + half, z]) - raster.positions[index]
        self.game.slash_system.claimed[index] = True
        try:
            yield index
        finally:
            raster.offsets[index] = old_offset
            self.game.slash_system.claimed[index] = old_claimed

    def test_ground_run_chains_facade_steps_to_rooftop_support(self):
        blocked = False
        for _ in range(90):
            result = self.control(forward=1.0)
            self.bridge.advance(1.0 / 60.0)
            blocked = bool(result["blocked"])
            if blocked and self.gojo.anchor[0] > 55.5:
                break
        self.assertTrue(blocked)
        self.assertLess(self.gojo.anchor[0], self.box.x - self.box.half_width + 1.0)

        first = self.traverse()
        self.assertTrue(first["ok"], first)
        self.assertEqual(first["mode"], "wall_run")
        heights = [self.gojo.base_y]
        modes = [first["mode"]]
        for tick in range(720):
            if tick and tick % 70 == 0 and self.gojo.base_y < self.box.height - 0.5:
                ack = self.traverse()
                if ack.get("ok"):
                    modes.append(ack["mode"])
            self.bridge.advance(1.0 / 60.0)
            heights.append(self.gojo.base_y)
            if self.gojo.base_y >= self.box.height - 0.35 and not self.gojo._traverse_in_air:
                break

        self.assertGreaterEqual(len(modes), 2, modes)
        self.assertTrue(all(mode == "wall_run" for mode in modes), modes)
        self.assertGreater(max(heights), self.box.height - 1.0)
        support = self.game.collision.support_height(
            self.gojo.anchor[0], self.gojo.base_y + 0.1, self.gojo.anchor[1],
        )
        self.assertAlmostEqual(self.gojo.base_y, support, places=2)
        self.assertFalse(self.gojo._traverse_in_air)
        self.assertLess(self.gojo.anchor[0], self.box.x + self.box.half_width + 1.0)
        self.assertEqual(self.gojo._traverse_landed, "roof")
        self.assertAlmostEqual(self.gojo._support_point[1], support, places=2)

    def test_overhead_blocking_volume_closes_route_until_removed(self):
        sweep = vertical_traversal.sweep_for(self.game, self.gojo)
        with self.relocated_ceiling(sweep.head + 0.4) as index:
            limit = sweep.vertical_limit(
                self.gojo.base_y, self.gojo.base_y + 0.85, self.gojo.anchor,
            )
            self.assertLess(limit, self.gojo.base_y + 0.80)
            fresh_sweep = vertical_traversal.sweep_for(self.game, self.gojo)
            fresh_limit = fresh_sweep.vertical_limit(
                self.gojo.base_y, self.gojo.base_y + 0.85, self.gojo.anchor,
            )
            self.assertLess(fresh_limit, self.gojo.base_y + 0.80)
            self.assertTrue(self.game.slash_system.claimed[index])
            blocked = self.traverse()
            self.assertTrue(self.game.slash_system.claimed[index])
            self.assertFalse(blocked["ok"], blocked)
            self.assertEqual(blocked["reason"], "low_ceiling")
            self.game.rasterizer.active[index] = False
            try:
                reopened = self.traverse()
                self.assertTrue(reopened["ok"], reopened)
                self.assertEqual(reopened["mode"], "air_step")
            finally:
                self.game.rasterizer.active[index] = True

    def test_destroyed_facade_band_prevents_next_wall_purchase(self):
        raster = self.game.rasterizer
        _collider, indexes = next(
            item for item in self.bridge._building_geometry
            if (item[0].x, item[0].z) == (68.0, 18.0)
        )
        pos = raster.positions[indexes] + raster.offsets[indexes]
        wall = pos[
            (pos[:, 0] > self.box.x - self.box.half_width)
            & (np.abs(pos[:, 2] - self.box.z) < 4.0)
            & (pos[:, 1] >= 20.0) & (pos[:, 1] <= 28.0)
        ]
        self.assertGreater(len(wall), 0)
        destroyed = sum(
            scene_destruction.destroy(
                self.game, "erase", tuple(point), 0.85,
                deform_ground=False, check_collapse=False,
            )
            for point in wall
        )
        self.assertGreater(destroyed, 0)
        self.assertTrue(self.traverse()["ok"])
        peak = self.gojo.base_y
        for tick in range(600):
            if tick and tick <= 210 and tick % 70 == 0:
                self.traverse()
            self.bridge.advance(1.0 / 60.0)
            peak = max(peak, self.gojo.base_y)
        self.assertLess(peak, self.box.height - 5.0)
        self.assertFalse(self.gojo._traverse_in_air)

    def test_replay_facade_tool_is_guarded_and_destroys_real_vectors(self):
        for value in self.game.roster.actors.values():
            value._replay_frozen = False
        wall_x = self.box.x - self.box.half_width
        _, indexes = next(
            item for item in self.bridge._building_geometry
            if (item[0].x, item[0].z) == (68.0, 18.0)
        )
        positions = self.game.rasterizer.positions[indexes] + self.game.rasterizer.offsets[indexes]
        candidates = positions[np.abs(positions[:, 0] - wall_x) < 0.8]
        actual = candidates[np.argmin(
            np.abs(candidates[:, 1] - 12.0) + np.abs(candidates[:, 2] - self.box.z)
        )]
        point = actual.tolist()
        denied = self.bridge.apply_command({
            "type": "destroy_replay_facade", "points": [point], "radius": 1.0,
        })
        self.assertFalse(denied["ok"])
        self.assertEqual(denied["reason"], "replay_only")

        self.bridge.apply_command({"type": "set_replay_dummy", "active": True})
        allowed = self.bridge.apply_command({
            "type": "destroy_replay_facade", "points": [point], "radius": 1.0,
        })
        self.assertTrue(allowed["ok"], allowed)
        self.assertGreater(allowed["destroyed"], 0)


if __name__ == "__main__":
    unittest.main()
