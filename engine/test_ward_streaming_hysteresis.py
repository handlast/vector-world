"""Stage 2 regression tests: PackedSpatialCells parity, 85m/95m hysteresis across all triggers,
occupied-room retention, threshold/diagonal anti-thrash, and cold-approach swap latency.
"""
from __future__ import annotations

import math
import time
import unittest
from collections import defaultdict
from unittest.mock import patch

import numpy as np

import boss_ai
import shibuya_ward_battle as ward
import ward_interiors
from spatial_cells import PackedSpatialCells
from web_bridge import ArenaBridge

DT = 1.0 / 60.0
MAGNET = ward_interiors.MAGNET_ID
QFRONT = ward_interiors.QFRONT_ID


def _controlled_physics(game, dt):
    game.combat_feel.step_projectiles(game, dt)
    for actor in game.roster.actors.values():
        if getattr(actor, "_player_controlled", False):
            boss_ai._step_vertical_physics(game, actor, dt)


class WardStreamingHysteresisTest(unittest.TestCase):
    def test_01_packed_spatial_cells_matches_defaultdict_and_supports_mutation(self):
        rng = np.random.default_rng(42)
        xyz = rng.integers(-40, 40, size=(5000, 3), dtype=np.int32)
        ref = defaultdict(list)
        for i, row in enumerate(xyz.tolist()):
            ref[tuple(row)].append(i)
        packed = PackedSpatialCells()
        packed.build_from_xyz(xyz)
        self.assertEqual(len(packed), len(ref))
        self.assertTrue(bool(packed))
        for k, v in ref.items():
            self.assertIn(k, packed)
            self.assertEqual(sorted(packed.get(k, ())), v)
        self.assertIsNone(packed.get((999, 999, 999)))
        self.assertEqual(packed.get((999, 999, 999), ()), ())
        # Verify defaultdict-style append on missing and existing keys
        packed[(999, 999, 999)].append(12345)
        self.assertEqual(packed.get((999, 999, 999)), [12345])
        some_key = next(iter(ref))
        packed[some_key].append(54321)
        self.assertIn(54321, packed.get(some_key))
        items_dict = dict(packed.items())
        self.assertEqual(items_dict[(999, 999, 999)], [12345])

    def test_02_hysteresis_85m_enter_95m_exit_holds_across_refocus_neighbor_and_domain(self):
        pack = ward.ShibuyaWardPack.load()
        stream = ward.ShibuyaWardStreamer(pack)
        # 1. Start outside MAGNET's 85m radius: (33.6, 55.0) -> dist ~92.2m
        (_, _), keys = stream.compute_desired_battle_keys(33.6, 55.0)
        stream.build_active_arrays(keys, 33.6, 55.0)
        self.assertNotIn(MAGNET, stream.active_room_ids)

        # 2. Enter within 85m: (33.6, 46.0) -> dist ~83.2m
        self.assertTrue(stream.interior_transition_needed(33.6, 46.0))
        (_, _), keys = stream.compute_desired_battle_keys(33.6, 46.0)
        stream.build_active_arrays(keys, 33.6, 46.0)
        self.assertIn(MAGNET, stream.active_room_ids)

        # 3. Step back to 88m (between 85m and 95m): (33.6, 50.8) -> dist ~88.0m
        # Must NOT need transition, AND must stay open even when a swap is forced by
        # normal refocus, neighbor building, or a domain pinned_point!
        self.assertFalse(stream.interior_transition_needed(33.6, 50.8))
        (_, _), keys_dom = stream.compute_desired_battle_keys(
            33.6, 50.8, pinned_points=[(120.0, 120.0, 200.0)]
        )
        stream.build_active_arrays(keys_dom, 33.6, 50.8, pinned_points=[(120.0, 120.0, 200.0)])
        self.assertIn(MAGNET, stream.active_room_ids, "MAGNET must stay open at 88m during domain-triggered swap")

        # 4. Cross past 95m exit threshold: (33.6, 60.0) -> dist ~97.2m
        self.assertTrue(stream.interior_transition_needed(33.6, 60.0))
        (_, _), keys_far = stream.compute_desired_battle_keys(33.6, 60.0)
        stream.build_active_arrays(keys_far, 33.6, 60.0)
        self.assertNotIn(MAGNET, stream.active_room_ids, "MAGNET must close once beyond 95m exit threshold")

    def test_03_occupied_room_never_unloads_even_when_focus_moves_far(self):
        pack = ward.ShibuyaWardPack.load()
        stream = ward.ShibuyaWardStreamer(pack)
        # Open MAGNET first
        (_, _), keys = stream.compute_desired_battle_keys(33.6, -26.0)
        stream.build_active_arrays(keys, 33.6, -26.0)
        self.assertIn(MAGNET, stream.active_room_ids)
        # Move focus 110m away while an occupant stands inside MAGNET shop at (33.6, -26.0):
        # unoccupied QFRONT may unload, while occupied MAGNET must stay mounted and stable.
        occupant = [(33.6, -26.0)]
        (_, _), keys_far = stream.compute_desired_battle_keys(33.6, 75.0)
        stream.build_active_arrays(keys_far, 33.6, 75.0, occupied_points=occupant)
        self.assertIn(MAGNET, stream.active_room_ids, "Occupied MAGNET room must remain mounted")
        self.assertNotIn(QFRONT, stream.active_room_ids, "Unoccupied QFRONT should unload beyond 95m")
        self.assertFalse(
            stream.interior_transition_needed(33.6, 75.0, occupied_points=occupant),
            "Occupied MAGNET room must not request unload once unoccupied rooms have settled",
        )

    def test_04_threshold_pacing_and_diagonal_run_do_not_thrash_rebuilds(self):
        with patch.object(boss_ai, "step_all", _controlled_physics):
            bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
            self.addCleanup(bridge.close)
            player = bridge._duelist("gojo_satoru")
            stream = bridge._ward_streamer
            player._player_controlled = True

            # Pace back and forth across MAGNET's 85m boundary (z=48.5 <-> z=46.5) 20 times
            player.anchor = (33.6, 130.0)
            bridge._sync_ward_streamer()
            player.anchor = (33.6, 49.0)
            bridge._sync_ward_streamer()
            swaps_before = stream.swap_count
            for i in range(20):
                player.anchor = (33.6, 46.5 if i % 2 == 0 else 48.5)
                bridge._sync_ward_streamer()
            swaps_pacing = stream.swap_count - swaps_before
            self.assertLessEqual(
                swaps_pacing, 1,
                f"Pacing across 85m threshold must not thrash (got {swaps_pacing} swaps in 20 crossings)",
            )
            self.assertIn(MAGNET, stream.active_room_ids)

            # Diagonal run between QFRONT and MAGNET (both open, no thrashing)
            player.anchor = (-10.0, -24.0)
            bridge._sync_ward_streamer()
            swaps_diag0 = stream.swap_count
            for step in range(90):
                t = step / 89.0
                player.anchor = (-10.0 + 34.0 * t, -24.0 - 4.0 * t)
                bridge._sync_ward_streamer()
            swaps_diag = stream.swap_count - swaps_diag0
            self.assertLessEqual(
                swaps_diag, 1,
                f"Diagonal run between QFRONT and MAGNET must not rebuild repeatedly (got {swaps_diag} swaps)",
            )

    def test_05_magnet_cold_approach_from_33_6_49_normal_w_opens_smoothly(self):
        with patch.object(boss_ai, "step_all", _controlled_physics):
            bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
            self.addCleanup(bridge.close)
            player = bridge._duelist("gojo_satoru")
            stream = bridge._ward_streamer

            player.anchor = (33.6, 130.0)
            bridge._sync_ward_streamer()
            player.anchor = (33.6, 49.0)
            player.base_y = 0.0
            bridge._sync_ward_streamer()
            self.assertNotIn(MAGNET, stream.active_room_ids)

            prev_swaps = stream.swap_count
            swap_tick_ms = []
            for _ in range(30):
                t0 = time.perf_counter()
                bridge.apply_live_command({
                    "type": "player_control",
                    "actor_id": player.identifier,
                    "active": True,
                    "view": "first_person",
                    "yaw": 0.0,
                    "pitch": 0.0,
                    "forward": 1,
                    "continuous_walk": True,
                    "shift_held": False,
                })
                bridge._fresh_walk_received = True
                bridge.advance(DT)
                dt_ms = (time.perf_counter() - t0) * 1000.0
                if stream.swap_count != prev_swaps:
                    prev_swaps = stream.swap_count
                    swap_tick_ms.append(dt_ms)

            self.assertIn(MAGNET, stream.active_room_ids)
            self.assertEqual(len(swap_tick_ms), 1, f"Expected single clean swap on cold approach, got {swap_tick_ms}")
            self.assertLess(swap_tick_ms[0], 60.0, f"Cold-approach swap spike too high: {swap_tick_ms[0]:.2f}ms")
            self.assertFalse(bridge.game.collision.blocked_3d(33.6, 0.5, -11.4), "South door must be open with no air wall")


    def test_06_occupied_shop_survives_cross_zone_without_rebuild_loop(self):
        """Crossing >160m and across chunks while Sukuna remains inside a shop must not unload it or thrash."""
        with patch.object(boss_ai, "step_all", _controlled_physics):
            bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
            self.addCleanup(bridge.close)
            gojo = bridge._duelist("gojo_satoru")
            sukuna = bridge._duelist("ryomen_sukuna")
            gojo._player_controlled = True
            stream = bridge._ward_streamer

            # 1. Core shop (MAGNET): Sukuna inside MAGNET while Gojo crosses >160m and >600m away.
            gojo.anchor = (33.6, 49.0)
            bridge._sync_ward_streamer()
            magnet_meta = stream.pack._closed_interior_shells[MAGNET][0]
            sukuna.anchor = (magnet_meta.cx, magnet_meta.cz)
            bridge._sync_ward_streamer()
            self.assertIn(MAGNET, stream.active_room_ids)

            gojo.anchor = (220.0, 49.0)
            bridge._sync_ward_streamer()
            self.assertIn(MAGNET, stream.active_room_ids, "MAGNET unloaded while Sukuna was inside (>160m cross-zone)")
            swaps_mid = stream.swap_count
            for _ in range(10):
                bridge._sync_ward_streamer()
            self.assertEqual(stream.swap_count, swaps_mid, "Rebuild loop while Sukuna inside MAGNET at 220m")

            gojo.anchor = (600.0, 49.0)
            bridge._sync_ward_streamer()
            self.assertIn(MAGNET, stream.active_room_ids, "MAGNET unloaded while Sukuna was inside (>600m chunk swap)")
            swaps_far = stream.swap_count
            for _ in range(10):
                bridge._sync_ward_streamer()
            self.assertEqual(stream.swap_count, swaps_far, "Rebuild loop while Sukuna inside MAGNET at 600m")

            # Once Sukuna leaves MAGNET while Gojo is far away, it unloads cleanly in 1 swap and stabilizes.
            sukuna.anchor = (33.6, 60.0)
            bridge._sync_ward_streamer()
            self.assertNotIn(MAGNET, stream.active_room_ids)
            swaps_after_exit = stream.swap_count
            for _ in range(10):
                bridge._sync_ward_streamer()
            self.assertEqual(stream.swap_count, swaps_after_exit, "Rebuild loop after Sukuna exited MAGNET")

            # 2. Outer-Ward interior (bldg_840056c1, chunk 0,-1): Sukuna inside while Gojo crosses >500m away.
            outer_id = ward_interiors.KOEN_DORI_ARCADE_ID
            gojo.anchor = (34.8, -111.5)
            bridge._sync_ward_streamer()
            outer_meta = stream.pack._closed_interior_shells[outer_id][0]
            sukuna.anchor = (outer_meta.cx, outer_meta.cz)
            bridge._sync_ward_streamer()
            self.assertIn(outer_id, stream.active_room_ids)

            gojo.anchor = (550.0, 200.0)
            bridge._sync_ward_streamer()
            self.assertIn(outer_id, stream.active_room_ids, "Outer-Ward shop unloaded while Sukuna was inside")
            swaps_outer_far = stream.swap_count
            for _ in range(10):
                bridge._sync_ward_streamer()
            self.assertEqual(stream.swap_count, swaps_outer_far, "Rebuild loop while Sukuna inside outer-Ward shop")

            sukuna.anchor = (10.0, -111.5)
            bridge._sync_ward_streamer()
            self.assertNotIn(outer_id, stream.active_room_ids)
            swaps_outer_exit = stream.swap_count
            for _ in range(10):
                bridge._sync_ward_streamer()
            self.assertEqual(stream.swap_count, swaps_outer_exit, "Rebuild loop after Sukuna exited outer-Ward shop")

if __name__ == "__main__":
    unittest.main()
