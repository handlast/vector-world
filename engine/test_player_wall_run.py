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

    def test_held_wall_only_chain_reaches_same_roof_from_all_cardinal_faces(self):
        for dx,dz in ((1,0),(0,1),(-1,0),(0,-1)):
            with self.subTest(direction=(dx,dz)):
                self.setUp()
                self.yaw=math.atan2(-dx,-dz)
                self.gojo.anchor=(self.box.x-dx*(self.box.half_width+8.),
                                  self.box.z-dz*(self.box.half_depth+8.))
                self.gojo.base_y=self.game.collision.support_height(self.gojo.anchor[0],0.,self.gojo.anchor[1])

                def chain():
                    return self.bridge.apply_command({
                        "type":"player_traverse","actor_id":self.gojo.identifier,
                        "yaw":self.yaw,"forward":1.,"wall_only":True,
                    })

                too_far=chain()
                self.assertFalse(too_far["ok"],too_far)
                self.assertEqual(too_far["reason"],"no_wall")
                for _ in range(100):
                    hit=self.control(forward=1.)
                    self.bridge.advance(1/60)
                    if hit.get("blocked"):
                        break
                self.assertEqual(chain().get("mode"),"wall_run")
                for tick in range(720):
                    if tick and tick%69==0 and self.gojo.base_y<self.box.height-.25:
                        ack=chain()
                        if ack["ok"]:
                            self.assertEqual(ack["mode"],"wall_run")
                    self.bridge.advance(1/60)
                    if not self.gojo._traverse_in_air and getattr(self.gojo,"_traverse_landed","")=="roof":
                        break
                self.assertEqual(self.gojo._traverse_landed,"roof")
                self.assertGreaterEqual(self.gojo.base_y,self.box.height-.35)
                x,z=self.gojo.anchor
                support=self.game.collision.support_height(x,self.gojo.base_y+.1,z)
                self.assertAlmostEqual(self.gojo.base_y,support,places=2)

    def test_held_intent_chains_on_server_ticks_without_client_traverse_repeats(self):
        for _ in range(100):
            movement=self.control(forward=1.)
            self.bridge.advance(1/60)
            if movement.get("blocked"):
                break
        for tick in range(540):
            if tick%40==0: self.control(forward=1.,wall_hold=True)
            self.bridge.advance(1/60)
            if not self.gojo._traverse_in_air and getattr(self.gojo,"_traverse_landed","")=="roof":
                break
        self.assertEqual(getattr(self.gojo,"_traverse_landed",None),"roof",
                         (self.gojo.base_y,self.gojo.anchor,getattr(self.gojo,"_traverse_steps",0)))
        self.assertGreaterEqual(self.gojo._traverse_steps,2)
        self.assertLessEqual(self.gojo._traverse_steps,8)
        self.control(wall_hold=False)
        self.assertLess(self.gojo._wall_hold_until,self.game.elapsed)

    def test_low_ledge_uses_solid_attached_vectors_and_requires_contact(self):
        raster = self.game.rasterizer
        vec = self.game.collision.vector_buildings
        slash = self.game.slash_system
        # A knee-to-waist-high facade tile on the same production collision grid.
        _, indexes = next(item for item in self.bridge._building_geometry if item[0] is self.box)
        raster.active[indexes] = False
        i = int(indexes[0])
        x, z = 58.0, 18.0
        y = self.gojo.base_y + .48
        half = .68
        raster.positions[i] = (x, y, z)
        vec.half_sizes[i] = half
        cell = slash.environment_cell_size
        key = tuple(math.floor(v / cell) for v in (x, y, z))
        slash.environment_cells[key] = [*slash.environment_cells.get(key, ()), i]
        raster.active[i] = True
        self.gojo.anchor = (x - half - .55 - .65, z)
        self.control()
        self.assertEqual(
            vertical_traversal.launch(self.game, self.gojo, (1., 0.), wall_only=True),
            (None, "no_wall"),
        )
        self.gojo.anchor = (x - half - .55 - .04, z)
        sweep = vertical_traversal.sweep_for(self.game, self.gojo)
        self.assertIsNone(vertical_traversal._wall_ahead(self.game,self.gojo,(1.,0.),sweep))
        for available in (False, True):
            slash.claimed[i] = not available
            mode, reason = vertical_traversal.launch(self.game, self.gojo, (1.,0.), wall_only=True)
            self.assertEqual((mode, reason), ("wall_run", None) if available else (None,"no_wall"))
        for _ in range(45):
            self.bridge.advance(1/60)
            if getattr(self.gojo, "_traverse_landed", None) == "ledge":
                break
        self.assertEqual(getattr(self.gojo, "_traverse_landed", None), "ledge")
        self.assertAlmostEqual(self.gojo.base_y, y + half, places=4)
        self.assertGreater(self.gojo.anchor[0], x - half)
        self.assertEqual(self.gojo._traverse_steps, 1)
        for _ in range(15):
            self.bridge.advance(1/60)
        self.assertAlmostEqual(self.gojo.base_y, y + half, places=4)

    def test_attached_broken_wall_can_land_on_the_cut_top(self):
        _, ids = next(item for item in self.bridge._building_geometry if item[0] is self.box)
        raster = self.game.rasterizer
        ys = raster.positions[ids, 1]
        # Simulate an intact lower section after the destroyed upper facade
        # leaves its original spatial hash, not a roof metadata change.
        raster.active[ids[ys > 8.0]] = False
        top = float(ys[ys <= 8.0].max()) + 1.8352942
        for _ in range(100):
            move = self.control(forward=1.)
            self.bridge.advance(1/60)
            if move["blocked"]:
                break
        for tick in range(150):
            if tick % 30 == 0:
                self.control(forward=1., wall_hold=True)
            self.bridge.advance(1/60)
            if getattr(self.gojo, "_traverse_landed", None) == "ledge":
                break
        self.assertEqual(getattr(self.gojo, "_traverse_landed", None), "ledge")
        self.assertAlmostEqual(self.gojo.base_y, top, places=4)

    def test_slow_tick_cannot_skip_broken_wall_landing_height(self):
        import boss_ai

        _, ids = next(item for item in self.bridge._building_geometry if item[0] is self.box)
        raster = self.game.rasterizer
        ys = raster.positions[ids, 1]
        raster.active[ids[ys > 8.0]] = False
        self.gojo.anchor = (56.35, 18.)
        self.gojo.base_y = 8.25
        self.gojo._jump_vy = 30.
        self.gojo._traverse_axis = (1., 0.)
        self.gojo._traverse_mode = "wall_run"
        self.gojo._traverse_in_air = True
        self.gojo._traverse_drive = .5
        self.gojo._traverse_support = {"wall": {"normal": [-1., 0.]}}
        boss_ai._step_vertical_physics(self.game, self.gojo, 1. / 30.)
        self.assertEqual(self.gojo._traverse_landed, "ledge")
        self.assertAlmostEqual(self.gojo.base_y, 8.894118, places=4)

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
