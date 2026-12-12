import types
import unittest
import numpy as np

from rust_physics_bridge import (
    DEFAULT_PYTHON_MAX_ACTIVE_BLOCKS,
    RUST_PHYSICS_AVAILABLE,
    RustPhysicsBridge,
    effective_max_active_blocks,
)
from shrine_vector_field import ShrineVectorField, shatter_visual_sample


class _FakeRustWorld:
    def __init__(self, gravity_y, ground_y):
        self.gravity_y = gravity_y
        self.ground_y = ground_y
        self.next_id = 1
        self.statics = {}
        self.dynamics = {}
        self.woken_on_remove = 0

    def add_static_box(self, center, half_extents, friction, restitution):
        sid = self.next_id
        self.next_id += 1
        self.statics[sid] = (center, half_extents)
        return sid

    def remove_static_box(self, sid, wake_margin):
        if sid not in self.statics:
            return 0
        del self.statics[sid]
        self.woken_on_remove = len(self.dynamics)
        return self.woken_on_remove

    def spawn_block(self, pos, half_ext, linvel, angvel, density):
        bid = self.next_id
        self.next_id += 1
        self.dynamics[bid] = (pos, linvel)
        return bid

    def remove_block(self, bid):
        return self.dynamics.pop(bid, None) is not None

    def apply_radial_impulse(self, center, radius, strength, lift):
        return len(self.dynamics)

    def step(self, dt, crush_threshold, max_crushes):
        # Rotate 90 deg around Y: quat = (0, sin(pi/4), 0, cos(pi/4))
        s = float(np.sqrt(0.5))
        states = []
        for bid, (pos, vel) in self.dynamics.items():
            nx, ny, nz = pos[0] + vel[0] * dt, max(1.0, pos[1] - 0.5), pos[2]
            states.append((bid, (nx, ny, nz), (0.0, s, 0.0, s), (0.0, -1.5, 0.0), False))
        crushes = [(10.0, 2.0, -4.0, 32.5)]
        return states, crushes

    def reset(self):
        self.statics.clear()
        self.dynamics.clear()


class RustPhysicsAndShatterTests(unittest.TestCase):
    def test_python_fallback_is_safe_noop(self):
        bridge = RustPhysicsBridge(backend=None)
        if not RUST_PHYSICS_AVAILABLE:
            self.assertFalse(bridge.enabled)
            self.assertEqual(effective_max_active_blocks(), DEFAULT_PYTHON_MAX_ACTIVE_BLOCKS)
            self.assertIsNone(bridge.register_static_box("b1", (0, 5, 0), (3, 5, 3)))
            self.assertEqual(bridge.step(1 / 60), 0)
            self.assertEqual(bridge.drain_crush_contacts(), [])

    def test_mock_rust_backend_syncs_transforms_wake_and_crush_contacts(self):
        fake_mod = types.SimpleNamespace(RustRigidWorld=_FakeRustWorld)
        bridge = RustPhysicsBridge(backend=fake_mod)
        self.assertTrue(bridge.enabled)

        sid = bridge.register_static_box("neighbor_tower", (10.0, 12.0, 0.0), (4.0, 12.0, 4.0))
        self.assertIsNotNone(sid)

        blk = types.SimpleNamespace(
            indices=np.array([0, 1], dtype=np.intp),
            local_pts=np.array([[1.0, 0.0, 0.0], [-1.0, 0.0, 0.0]], dtype=np.float32),
            centroid=np.array([5.0, 6.0, 0.0], dtype=np.float32),
            velocity=np.array([0.0, 0.0, 0.0], dtype=np.float32),
            omega=np.array([0.0, 0.0, 0.0], dtype=np.float32),
            settled=False,
        )
        raster = types.SimpleNamespace(
            positions=np.array([[6.0, 6.0, 0.0], [4.0, 6.0, 0.0]], dtype=np.float32),
            offsets=np.zeros((2, 3), dtype=np.float32),
        )
        bid = bridge.spawn_rigid_block(blk)
        self.assertIsNotNone(bid)
        self.assertEqual(bridge.spawn_rigid_block(blk), bid)

        updated = bridge.step(1 / 60, rasterizer=raster)
        self.assertEqual(updated, 1)
        # 90 deg Y rotation maps (+1,0,0) -> (0,0,-1)
        self.assertAlmostEqual(float(blk.local_pts[0, 2]), -1.0, places=4)
        self.assertAlmostEqual(float(raster.offsets[0, 1]), -0.5, places=4)

        crushes = bridge.drain_crush_contacts()
        self.assertEqual(len(crushes), 1)
        self.assertGreater(crushes[0][3], 18.0)

        woken = bridge.remove_static_box("neighbor_tower")
        self.assertEqual(woken, 1)
        bridge.reset()
        self.assertIsNone(blk._rust_body_id)
        self.assertFalse(bridge.remove_rigid_block(blk))

    @unittest.skipUnless(RUST_PHYSICS_AVAILABLE, "optional native module")
    def test_native_support_removal_and_outer_ground(self):
        world = RustPhysicsBridge().world
        support = world.add_static_box((4000, 2, 0), (4, 2, 4))
        body = world.spawn_block((4000, 6, 0), (1, 1, 1))
        self.assertEqual(world.apply_radial_impulse((4000, 6, 0), 2, 1, 0), 1)
        for _ in range(300):
            states, _ = world.step(1 / 60)
        self.assertAlmostEqual(states[0][1][1], 5, delta=.03)
        self.assertTrue(states[0][-1])
        self.assertEqual(world.remove_static_box(support), 1)
        for _ in range(180):
            states, _ = world.step(1 / 60)
        self.assertAlmostEqual(states[0][1][1], 1, delta=.03)
        self.assertTrue(world.remove_block(body))

    def test_shrine_shatter_samples_preserve_real_colors_and_respect_exclusions(self):
        field = ShrineVectorField((0.0, 0.0, 0.0), 40.0)
        field.begin(excluded=[((20.0, 0.0, 0.0), 6.0)])
        game = types.SimpleNamespace(
            rasterizer=types.SimpleNamespace(
                positions=np.array(
                    [[5.0, 4.0, 2.0], [6.0, 5.0, 2.0], [20.0, 1.0, 0.0]], dtype=np.float32
                ),
                offsets=np.zeros((3, 3), dtype=np.float32),
                colors=np.array([0xCCBBAA, 0x554433, 0xFFFFFF], dtype=np.uint32),
            )
        )
        field.record_dust(game, np.array([0, 1, 2], dtype=np.intp))
        samples = shatter_visual_sample(field.shatter_points, excluded=field.excluded)
        self.assertEqual(len(samples), 2)
        self.assertEqual(samples[0][3], 0xAABBCC)
        self.assertEqual(samples[1][3], 0x334455)


if __name__ == "__main__":
    unittest.main()
