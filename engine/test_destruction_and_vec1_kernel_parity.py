import os
import unittest
from unittest.mock import patch

import numpy as np

import building_collapse_connectivity
import debris_batch
import scene_destruction as sd
import debris_support_contacts
import vec1_environment_delta
from web_bridge import ArenaBridge


class V4BatchKernelsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        debris_batch.warmup()

    def test_vec1_delta_numba_matches_numpy_fallback_byte_for_byte(self):
        bridge = ArenaBridge("tokyo_10km")
        self.addCleanup(bridge.close)
        actor = bridge._duelist("ryomen_sukuna")
        actor.anchor, actor.base_y = (0.0, -4.0), 0.0
        self.assertTrue(bridge.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})["ok"])
        bridge.vector_frame(force_full=True, include_actors=False)
        # Compare the same physical snapshot and previous packet. Independent
        # simulations can process different buildings under wall-clock budgets.
        fields = ("_last_sent_env_pos", "_last_sent_env_active", "_last_sent_env_crack")
        for _ in range(2):
            bridge.game.elapsed += 0.65
            bridge.game.domain_manager.update(bridge.game, 0.65)
            for _ in range(10):
                sd.update(bridge.game, 1.0 / 60.0)
                previous = {k: getattr(bridge, k).copy() for k in fields}
                destroyed = bridge._vector_env_destroyed
                # Sending also consumes material-only updates. Replay the same
                # pending rows so both encoders see the exact same snapshot.
                dirty = bridge.game._battle_mat_dirty.copy()
                raw_numba = bridge.vector_frame(include_actors=False)
                current = {k: getattr(bridge, k) for k in fields}
                for k in fields:
                    setattr(bridge, k, previous[k])
                bridge._vector_env_destroyed = destroyed
                bridge.game._battle_mat_dirty.update(dirty)
                with patch.object(vec1_environment_delta, "READY", False):
                    raw_py = bridge.vector_frame(include_actors=False)
                self.assertEqual(raw_numba, raw_py)
                for k in fields:
                    np.testing.assert_array_equal(current[k], getattr(bridge, k))

    def test_index_preserves_bucket_order_and_pulse_parity(self):
        from shrine_vector_field import ShrineVectorField
        bridge = ArenaBridge("tokyo_10km")
        self.addCleanup(bridge.close)
        game = bridge.game
        for center, radius in [((0, 1.5, -4), 200), ((-41.5, 0, 12), 42)]:
            fast, ref = (ShrineVectorField(center, radius) for _ in range(2))
            for _ in range(2):
                fast.begin([])
                ref.begin([])
                got = fast.candidates(game)
                with patch.object(game.slash_system, "_shrine_index", None):
                    np.testing.assert_array_equal(got, ref.candidates(game))

    def test_removed_rubble_cannot_reappear_after_next_add(self):
        from types import SimpleNamespace
        from world_game import WorldCollision

        for action in ("reset", "remove", "prune"):
            with self.subTest(action=action):
                col = WorldCollision([], flat_ground=True)
                game = SimpleNamespace(collision=col)
                col.add_rubble_surface(0, 2, 0, 2, 5)
                self.assertEqual(col.ground_height(1, 1), 5)
                if action == "reset":
                    col.reset_destruction()
                elif action == "remove":
                    sd._remove_block_support(game, SimpleNamespace(support=col.rubble_surfaces[0]))
                else:
                    sd._prune_rubble_surfaces_near(game, (1, 0, 1), 10)
                col.add_rubble_surface(22, 24, 22, 24, 1)
                self.assertEqual(col.ground_height(1, 1), 0)
                self.assertEqual(col.ground_height(23, 23), 1)

    def test_collapse_batch_csr_matches_scipy_python_fallback_bit_for_bit(self):
        b_numba = ArenaBridge("tokyo_10km")
        b_py = ArenaBridge("tokyo_10km")
        self.addCleanup(b_numba.close)
        self.addCleanup(b_py.close)

        for br in (b_numba, b_py):
            s = br._duelist("ryomen_sukuna")
            s.anchor, s.base_y = (0.0, -4.0), 0.0
            self.assertTrue(br.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})["ok"])

        for _ in range(3):
            b_numba.game.elapsed += 0.65
            b_numba.game.domain_manager.update(b_numba.game, 0.65)
            for _ in range(20):
                sd.update(b_numba.game, 1.0 / 60.0)

        with patch.object(building_collapse_connectivity, "READY", False):
            for _ in range(3):
                b_py.game.elapsed += 0.65
                b_py.game.domain_manager.update(b_py.game, 0.65)
                for _ in range(20):
                    sd.update(b_py.game, 1.0 / 60.0)

        n = b_numba._vector_env_count
        self.assertTrue(np.array_equal(b_numba.game._destruction_claimed[:n], b_py.game._destruction_claimed[:n]))
        self.assertTrue(np.array_equal(b_numba.game.rasterizer.active[:n], b_py.game.rasterizer.active[:n]))

    def test_support_batch_contacts_match_python_fallback(self):
        if not debris_support_contacts.READY:
            self.skipTest("Numba not enabled")
        rng = np.random.default_rng(42)
        entries = np.column_stack(
            [
                rng.integers(1, 5, size=24).astype(np.float32),
                rng.uniform(-4.0, 4.0, size=24).astype(np.float32),
                rng.uniform(-4.0, 4.0, size=24).astype(np.float32),
                rng.uniform(0.4, 1.8, size=24).astype(np.float32),
                rng.uniform(0.5, 12.0, size=24).astype(np.float32),
            ]
        ).astype(np.float32)
        lx = rng.uniform(-2.0, 2.0, size=8).astype(np.float32)
        lz = rng.uniform(-2.0, 2.0, size=8).astype(np.float32)
        half = rng.uniform(0.5, 1.5, size=8).astype(np.float32)
        lb = rng.uniform(-1.5, 1.5, size=8).astype(np.float32)
        cx, cy, prev_y, cz = 0.25, 4.0, 4.5, -0.5
        owner = 2

        for drop in (False, True):
            got = debris_support_contacts.static_contact(lx, lz, lb, half, cx, cy, prev_y, cz, entries, owner, 0.06, drop, -1e9)
            # Reference calculation
            ref = -1e9
            for i in range(len(half)):
                bot = float(np.float32(lb[i] + np.float32(cy)))
                ceil = float(np.float32(np.float32(lb[i] + np.float32(prev_y)) + np.float32(0.06)))
                mx = float(np.float32(lx[i] + np.float32(cx)))
                mz = float(np.float32(lz[i] + np.float32(cz)))
                mh = float(half[i])
                for row in entries:
                    if int(row[0]) == owner:
                        continue
                    top = float(row[4])
                    if top <= ceil and (drop or top >= bot):
                        rad = mh + float(row[3])
                        if abs(mx - float(row[1])) < rad and abs(mz - float(row[2])) < rad:
                            ref = max(ref, float(np.float32(top - bot)))
            self.assertAlmostEqual(got, ref, places=5)

        got_s = debris_support_contacts.small_contact_cell(0.1, -0.2, 0.8, 10.0, -1e9, owner, entries)
        ref_s = -1e9
        for row in entries:
            if int(row[0]) != owner and ref_s <= float(row[4]) <= 10.0:
                if abs(0.1 - float(row[1])) < 0.8 + float(row[3]) and abs(-0.2 - float(row[2])) < 0.8 + float(row[3]):
                    ref_s = float(row[4])
        self.assertAlmostEqual(got_s, ref_s, places=5)

    def test_rubble_grid_ground_height_matches_linear_scan(self):
        bridge = ArenaBridge("tokyo_10km")
        self.addCleanup(bridge.close)
        col = bridge.game.collision
        rng = np.random.default_rng(7)
        for i in range(180):
            x = float(rng.uniform(-40, 40))
            z = float(rng.uniform(-40, 40))
            col.add_rubble_surface(x - 1.5, x + 1.5, z - 1.5, z + 1.5, float(rng.uniform(0.5, 3.0)))
        for _ in range(50):
            qx = float(rng.uniform(-45, 45))
            qz = float(rng.uniform(-45, 45))
            got = col.ground_height(qx, qz)
            ref = col.terrain_height(qx, qz)
            for min_x, max_x, min_z, max_z, top_y in col.rubble_surfaces:
                if (min_x - 0.35) <= qx <= (max_x + 0.35) and (min_z - 0.35) <= qz <= (max_z + 0.35):
                    ref = max(ref, top_y)
            self.assertAlmostEqual(got, ref, places=6)


if __name__ == "__main__":
    unittest.main()
