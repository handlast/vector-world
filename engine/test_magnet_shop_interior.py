"""MAGNET streetfront shop acceptance: shared room rules, first-person navigation,
destructible cover persistence, budget degradation order, and O(nearby) scaling.
"""
from __future__ import annotations

import copy
import math
import unittest
from unittest.mock import patch

import boss_ai
import shibuya_ward_battle as ward
import ward_interiors
from web_bridge import ArenaBridge

MAGNET = ward_interiors.MAGNET_ID
QFRONT = ward_interiors.QFRONT_ID
MAGNET_ROOM = MAGNET + "/interior/"
DT = 1.0 / 60.0


def _controlled_physics(game, dt):
    """Freeze opponent AI while keeping real player physics, gravity and projectiles."""
    game.combat_feel.step_projectiles(game, dt)
    for actor in game.roster.actors.values():
        if getattr(actor, "_player_controlled", False):
            boss_ai._step_vertical_physics(game, actor, dt)


class MagnetShopInteriorTest(unittest.TestCase):
    def setUp(self):
        physics = patch.object(boss_ai, "step_all", _controlled_physics)
        physics.start()
        self.addCleanup(physics.stop)
        self.bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game
        self.player = self.bridge._duelist("gojo_satoru")
        self.stream = self.bridge._ward_streamer
        self.command(yaw=0.0, pitch=0.0)
        self.bridge.advance(DT)

    def command(self, **fields):
        ack = self.bridge.apply_live_command({
            "type": "player_control",
            "actor_id": self.player.identifier,
            "active": True,
            "view": "first_person",
            **fields,
        })
        self.assertTrue(ack.get("ok"), ack)
        return ack

    def tick_walk(self, yaw):
        self.command(yaw=yaw, pitch=0.0, forward=1, continuous_walk=True, shift_held=False)
        self.bridge._fresh_walk_received = True
        self.bridge.advance(DT)

    def go(self, x, z, tol=0.55, max_ticks=720):
        for _ in range(max_ticks):
            dx, dz = x - self.player.anchor[0], z - self.player.anchor[1]
            if math.hypot(dx, dz) <= tol:
                return
            self.tick_walk(math.atan2(-dx, -dz))
        self.fail(f"Can't reach {(x, z)} from {self.player.anchor} at y={self.player.base_y}")

    def stop(self):
        self.bridge.apply_live_command({"type": "walk_stop", "actor_id": self.player.identifier})

    def test_01_shared_rules_seeded_variation_and_layout_validation(self):
        reg = ward_interiors.default_registry()
        q_tmpl = reg.get(QFRONT)
        m_tmpl = reg.get(MAGNET)
        self.assertIsNotNone(q_tmpl)
        self.assertIsNotNone(m_tmpl)
        self.assertFalse(q_tmpl.is_surveyed_interior)
        self.assertFalse(m_tmpl.is_surveyed_interior)

        # Deterministic compile cache: same seed yields exact same object & colors
        p1 = reg.compile_parts(MAGNET)
        p2 = reg.compile_parts(MAGNET)
        self.assertIs(p1, p2)
        self.assertEqual(p1[-1].id, "accents")
        self.assertEqual(p1[-1].role, ward_interiors.DECOR)

        # Different seed varies color/style without changing coordinates
        alt_profile = copy.deepcopy(m_tmpl.profile)
        alt_profile["seed"] = m_tmpl.seed + 999
        alt_parts = ward_interiors.compile_room_parts(alt_profile)
        coords_a = [(g[0], g[1], g[2]) for g in p1[0].glyphs]
        coords_b = [(g[0], g[1], g[2]) for g in alt_parts[0].glyphs]
        colors_a = [g[3] for g in p1[0].glyphs]
        colors_b = [g[3] for g in alt_parts[0].glyphs]
        self.assertEqual(coords_a, coords_b)
        self.assertNotEqual(colors_a, colors_b)

        # Negative validation: furniture overlapping a walk lane must be rejected
        bad_profile = copy.deepcopy(m_tmpl.profile)
        bad_profile["furniture"][0]["x"] = 26.0
        bad_profile["furniture"][0]["z"] = -27.0
        with self.assertRaises(ValueError):
            ward_interiors.validate_room_profile(bad_profile)

    def test_02_magnet_first_person_enter_navigate_cover_exit_and_intact_wall_blocks(self):
        # Verify MAGNET shop furniture is solid and batched decor is non-solid
        cover = self.game.building_registry.get(MAGNET_ROOM + "center-display-counter")
        decor = self.game.building_registry.get(MAGNET_ROOM + "accents")
        self.assertIsNotNone(cover)
        self.assertIsNotNone(decor)
        self.assertTrue(self.bridge._vector_solid[cover.slot_start:cover.slot_stop].all())
        self.assertFalse(self.bridge._vector_solid[decor.slot_start:decor.slot_stop].any())
        self.assertTrue(self.game.rasterizer.active[decor.slot_start:decor.slot_stop].all())

        # Enter MAGNET from street through west entrance (18, -27) -> (28, -27)
        self.go(18.0, -27.0, tol=0.8)
        self.go(28.0, -27.0, tol=0.6)

        # Walking straight east (+x) into intact center-display-counter must be BLOCKED before x=31.0
        for _ in range(55):
            self.tick_walk(-math.pi * 0.5)
        self.assertLess(self.player.anchor[0], 32.0, f"Intact cover counter must block player, got {self.player.anchor}")

        # Navigate AROUND the cover via north-bypass-lane -> east-return-lane -> south-scramble-exit
        for wx, wz in [(28.0, -27.0), (29.8, -30.2), (36.8, -30.2), (36.8, -17.5), (33.6, -15.0), (33.6, -7.0)]:
            self.go(wx, wz, tol=0.65)
        self.assertGreater(self.player.anchor[1], -8.0, f"Must exit MAGNET south door onto Scramble, got {self.player.anchor}")

        # Negative test: intact MAGNET west exterior wall at z=-37.0 must block player
        self.go(16.0, -37.0, tol=0.8)
        for _ in range(90):
            self.tick_walk(-math.pi * 0.5)
        self.assertGreater(self.player.anchor[0], 21.5, f"Must be able to walk up to MAGNET wall, got {self.player.anchor}")
        self.assertLess(self.player.anchor[0], 25.0, f"Intact MAGNET exterior wall must block, got {self.player.anchor}")

    def test_03_magnet_cover_destruction_cross_zone_unload_and_revisit_persistence(self):
        cover_id = MAGNET_ROOM + "center-display-counter"
        cover = self.game.building_registry.get(cover_id)
        self.assertIsNotNone(cover)

        # Enter MAGNET west door and stand facing center-display-counter (east, yaw=-pi/2)
        self.go(18.0, -27.0, tol=0.8)
        self.go(28.2, -26.8, tol=0.5)
        self.stop()
        self.command(yaw=-math.pi * 0.5, pitch=-0.22, skill_key="2")
        for _ in range(180):
            self.bridge.advance(DT)

        self.assertTrue(
            self.game._destruction_claimed[cover.slot_start:cover.slot_stop].any()
            or (~self.game.rasterizer.active[cover.slot_start:cover.slot_stop]).any(),
            "Real Red must damage MAGNET cover counter",
        )
        # Walk straight through where the destroyed cover stood
        for _ in range(110):
            self.tick_walk(-math.pi * 0.5)
        self.assertGreater(self.player.anchor[0], 33.5, f"Must walk through destroyed cover, got {self.player.anchor}")

        # Exit west door and cross chunk seam far north until MAGNET unloads
        for wx, wz in [(28.0, -27.0), (18.0, -27.0), (18.0, -90.0), (20.0, -180.0), (20.0, -270.0)]:
            self.go(wx, wz, tol=2.0)
        self.assertNotIn(MAGNET, self.stream.active_room_ids)
        self.assertIsNotNone(self.stream.ledger.get("0,0", cover_id), "Delta ledger must keep destroyed furniture record")

        # Return to MAGNET shop and verify destroyed cover did NOT regrow and stays passable
        for wx, wz in [(20.0, -180.0), (18.0, -90.0), (18.0, -27.0), (28.2, -26.8)]:
            self.go(wx, wz, tol=1.2)
        self.assertIn(MAGNET, self.stream.active_room_ids)
        cover_after = self.game.building_registry.get(cover_id)
        self.assertIsNotNone(cover_after)
        self.assertTrue(cover_after.damaged, "Destroyed cover must remain damaged after revisit")
        for _ in range(110):
            self.tick_walk(-math.pi * 0.5)
        self.assertGreater(self.player.anchor[0], 33.5, f"Destroyed cover must remain passable after revisit, got {self.player.anchor}")

    def test_04_budget_pressure_drops_small_decor_first_with_visual_collision_parity(self):
        # Compute exact slot budget where MAGNET shell + all 4 gameplay cover items fit, but batched accents does NOT
        base_stream = ward.ShibuyaWardStreamer(self.stream.pack)
        (cx, cz), keys = base_stream.compute_desired_battle_keys(30.0, -27.0)
        base_stream.update_visual_window(cx, cz)
        base_stream.build_active_arrays(keys, 30.0, -27.0)
        decor_rec = base_stream.registry.get(MAGNET_ROOM + "accents")
        self.assertIsNotNone(decor_rec)
        tight_cap = decor_rec.slot_start + 1  # Room shell + all 4 cover pieces fit, accents does NOT

        with patch.object(ward, "ENV_POOL_CAPACITY", tight_cap):
            tight = ward.ShibuyaWardStreamer(self.stream.pack)
            (cx, cz), keys = tight.compute_desired_battle_keys(30.0, -27.0)
            tight.update_visual_window(cx, cz)
            arrs = tight.build_active_arrays(keys, 30.0, -27.0)

        self.assertIn(MAGNET, tight.omitted_decor_rooms)
        self.assertIsNone(tight.registry.get(MAGNET_ROOM + "accents"))
        # All 4 gameplay cover items must still be mounted with matching visual active & collision solid
        for fid in ("center-display-counter", "west-checkout-counter", "east-merch-shelf", "south-bench"):
            rec = tight.registry.get(MAGNET_ROOM + fid)
            self.assertIsNotNone(rec, f"Gameplay cover {fid} must survive when only decor exceeds budget")
            self.assertTrue(arrs["active"][rec.slot_start:rec.slot_stop].all())
            self.assertTrue(arrs["solid"][rec.slot_start:rec.slot_stop].all())

    def test_05_stress_room_count_scaling_keeps_active_objects_constant(self):
        base_reg = ward_interiors.default_registry()
        results = {}
        for total_rooms in (2, 200, 1000):
            reg = ward_interiors.InteriorRoomRegistry()
            for bid in (QFRONT, MAGNET):
                reg.register_profile(base_reg.get(bid).profile)
            for idx in range(total_rooms - 2):
                # Synthetic distant templates registered far from Scramble (>500m away)
                reg.register_profile({
                    "building_id": f"synthetic-far-room:{idx:04d}",
                    "is_surveyed_interior": False,
                    "seed": 10000 + idx,
                    "cell": ward_interiors.CELL,
                    "preload_radius_m": 85.0,
                    "portals": [],
                    "walk_lanes": [],
                    "furniture": [
                        {"id": "counter-a", "kind": "counter", "x": 600.0 + idx * 10.0, "z": -600.0, "width_cells": 6}
                    ],
                })
            s = ward.ShibuyaWardStreamer(self.stream.pack, interior_registry=reg)
            (cx, cz), keys = s.compute_desired_battle_keys(24.0, -27.0)
            s.update_visual_window(cx, cz)
            s.build_active_arrays(keys, 24.0, -27.0)
            results[total_rooms] = (len(reg), len(s.active_room_ids), len(s.active_furniture_ids), s.used_voxels)
        self.assertEqual(results[2][1:], results[200][1:])
        self.assertEqual(results[2][1:], results[1000][1:])
        self.assertEqual(results[1000][0], 1000)



    def test_06_portal_visual_and_collision_closed_when_unready_and_open_when_ready(self):
        # 1. Unready state: player far (>85m) from MAGNET center (34.2, -37.2)
        (cx, cz), keys = self.stream.compute_desired_battle_keys(33.6, 60.0)
        self.stream.update_visual_window(cx, cz)
        arrs_far = self.stream.build_active_arrays(keys, 33.6, 60.0)
        self.bridge._apply_ward_arrays(arrs_far, rebuild_world=True)
        mp_far = next((p for p in self.stream.active_parts if p["bldg_id"] == MAGNET), None)
        self.assertIsNotNone(mp_far)
        self.assertFalse(mp_far.get("live_apertures", False), "Visuals must stay closed when room is unready")
        self.assertNotIn(MAGNET, self.stream.active_room_ids)
        self.assertTrue(
            self.game.collision.blocked_3d(33.6, 0.5, -11.4),
            "South door collision must stay CLOSED while visuals show intact wall",
        )
        self.assertTrue(
            self.game.collision.blocked_3d(23.4, 0.5, -27.0),
            "West door collision must stay CLOSED while visuals show intact wall",
        )

        # 2. Ready state: player approaches within preload radius (<=85m)
        (cx2, cz2), keys2 = self.stream.compute_desired_battle_keys(33.6, -7.0)
        self.stream.update_visual_window(cx2, cz2)
        arrs_near = self.stream.build_active_arrays(keys2, 33.6, -7.0)
        self.bridge._apply_ward_arrays(arrs_near, rebuild_world=True)
        mp_near = next((p for p in self.stream.active_parts if p["bldg_id"] == MAGNET), None)
        self.assertIsNotNone(mp_near)
        self.assertTrue(mp_near.get("live_apertures", False), "Visuals must open once room is ready")
        self.assertIn(MAGNET, self.stream.active_room_ids)
        self.assertFalse(
            self.game.collision.blocked_3d(33.6, 0.5, -11.4),
            "South door collision must open simultaneously with visuals",
        )
        self.assertFalse(
            self.game.collision.blocked_3d(23.4, 0.5, -27.0),
            "West door collision must open simultaneously with visuals",
        )
        # Actual first-person walk north through south door enters shop
        self.player.anchor = (33.6, -7.0)
        self.player.base_y = 0.0
        self.bridge.advance(DT)
        self.go(33.6, -15.0, tol=0.7)
        self.assertLess(self.player.anchor[1], -13.5)

    def test_07_revisit_debris_consistent_for_walk_and_sprint_while_original_counter_passable(self):
        import numpy as np
        cover_id = MAGNET_ROOM + "center-display-counter"
        self.go(18.0, -27.0, tol=0.8)
        self.go(28.2, -26.8, tol=0.5)
        self.stop()
        self.command(yaw=-math.pi * 0.5, pitch=-0.22, skill_key="2")
        for _ in range(180):
            self.bridge.advance(DT)

        # Cross-zone unload and revisit
        for wx, wz in [(28.0, -27.0), (18.0, -27.0), (18.0, -90.0), (20.0, -180.0), (20.0, -270.0)]:
            self.go(wx, wz, tol=2.0)
        self.assertNotIn(MAGNET, self.stream.active_room_ids)
        for wx, wz in [(20.0, -180.0), (18.0, -90.0), (18.0, -27.0), (28.2, -26.8)]:
            self.go(wx, wz, tol=1.2)

        rec = self.game.building_registry.get(cover_id)
        self.assertIsNotNone(rec)
        s, e = rec.slot_start, rec.slot_stop
        # 1. Unified solid authority: _vector_solid and vector_buildings.solid must agree on all active debris
        vb = self.game.collision.vector_buildings
        active_mask = self.game.rasterizer.active[s:e]
        self.assertTrue(
            np.array_equal(self.bridge._vector_solid[s:e][active_mask], vb.solid[s:e][active_mask]),
            "Walk and sprint must share identical solid mask on revisited counter debris",
        )
        moved_active = np.flatnonzero(active_mask & np.any(self.game.rasterizer.offsets[s:e] != 0, axis=1)) + s
        self.assertGreater(len(moved_active), 0, "Expected visible displaced counter debris after revisit")
        self.assertTrue(self.bridge._vector_solid[moved_active].all(), "Displaced debris stays solid at its new position")

        # 2. Original counter position is passable for BOTH walking (shift=False) and sprinting (shift=True)
        for sprint_flag in (False, True):
            self.player.anchor = (28.2, -26.8)
            self.player.base_y = 0.0
            self.bridge.advance(DT)
            for _ in range(90):
                self.command(yaw=-math.pi * 0.5, pitch=0.0, forward=1, continuous_walk=True, shift_held=sprint_flag)
                self.bridge._fresh_walk_received = True
                self.bridge.advance(DT)
            self.assertGreater(
                self.player.anchor[0], 33.5,
                f"Original counter position must be passable after revisit (shift_held={sprint_flag}), got {self.player.anchor}",
            )


    def test_08_approaching_from_south_opens_door_without_getting_stuck(self):
        # Simulate player arriving from far south so active_center is outside MAGNET's 85m
        # preload radius (~94.8m from MAGNET center (34.2, -37.2)), yet within REFOCUS_METRES (80m)
        # of the south door (33.6, -11.4).
        self.player.anchor = (12.0, 136.0)
        self.bridge._sync_ward_streamer()
        self.player.anchor = (12.0, 55.0)
        self.player.base_y = 0.0
        self.bridge._sync_ward_streamer()
        self.assertNotIn(MAGNET, self.stream.active_room_ids)
        self.assertTrue(
            self.game.collision.blocked_3d(33.6, 0.5, -11.4),
            "South door must start closed when player is outside preload radius",
        )
        # Walk north from south toward MAGNET south door and straight inside via real first-person input
        for wx, wz in [(12.0, 10.0), (20.0, -5.0), (33.6, -7.0), (33.6, -15.5)]:
            self.go(wx, wz, tol=1.0, max_ticks=900)
        self.assertIn(MAGNET, self.stream.active_room_ids, "MAGNET interior must open automatically when approaching from south")
        mp = next((p for p in self.stream.active_parts if p["bldg_id"] == MAGNET), None)
        self.assertIsNotNone(mp)
        self.assertTrue(mp.get("live_apertures", False), "Visuals must open when approaching from south")
        self.assertLess(self.player.anchor[1], -14.0, f"Player got stuck outside south door: {self.player.anchor}")

    def test_09_portal_brick_damage_does_not_bleed_into_interior_or_counter(self):
        import numpy as np
        # Mount MAGNET closed shell (far south)
        self.player.anchor = (33.6, 136.0)
        self.bridge._sync_ward_streamer()
        self.player.anchor = (33.6, 55.0)
        self.bridge._sync_ward_streamer()
        self.assertNotIn(MAGNET, self.stream.active_room_ids)
        mp_closed = next(p for p in self.stream.active_parts if p["bldg_id"] == MAGNET)
        ms, me = mp_closed["start"], mp_closed["stop"]
        # Damage, offset and destroy trailing portal-fill bricks (indices >= open_shell length)
        for idx in range(me - 32, me):
            self.game.rasterizer.active[idx] = False
            self.game.rasterizer.offsets[idx] = (1.5, 0.5, -1.0)
            self.game._destruction_damage[idx] = 99
        self.stream.snapshot_active_destruction(self.game)
        # Approach MAGNET so open_shell + interior/counter mount
        self.player.anchor = (33.6, -7.0)
        self.bridge._sync_ward_streamer()
        self.assertIn(MAGNET, self.stream.active_room_ids)
        interior_parts = [p for p in self.stream.active_parts if p["bldg_id"].startswith(MAGNET_ROOM)]
        self.assertGreater(len(interior_parts), 0)
        for rp in interior_parts:
            rs, re = rp["start"], rp["stop"]
            self.assertEqual(
                int((~self.game.rasterizer.active[rs:re]).sum()), 0,
                f"Portal-brick destruction bled into {rp['bldg_id']}",
            )
            self.assertEqual(
                int((self.game._destruction_damage[rs:re] > 0).sum()), 0,
                f"Portal-brick damage bled into {rp['bldg_id']}",
            )
            self.assertFalse(
                bool(np.any(self.game.rasterizer.offsets[rs:re] != 0)),
                f"Portal-brick offsets bled into {rp['bldg_id']}",
            )


if __name__ == "__main__":
    unittest.main()
