"""VW-144 acceptance tests: generic live-room furniture placement.

Verifies that existing playable rooms gain real, collidable, destructible
furniture planned generically from actual room boundaries, portals, walk lanes,
and stairs — with explicit reasons when no clear space exists.
"""
from __future__ import annotations

import math
import os
import unittest
from unittest.mock import patch

import numpy as np

import boss_ai
import room_furniture_planner as rfp
import shibuya_ward_battle as ward
import ward_interiors
from web_bridge import ArenaBridge

QFRONT = ward_interiors.QFRONT_ID
MAGNET = ward_interiors.MAGNET_ID
ARCADE = ward_interiors.KOEN_DORI_ARCADE_ID
DT = 1.0 / 60.0


def _controlled_physics(game, dt):
    game.combat_feel.step_projectiles(game, dt)
    for actor in game.roster.actors.values():
        if getattr(actor, "_player_controlled", False):
            boss_ai._step_vertical_physics(game, actor, dt)


class Vw144RoomFurnitureTest(unittest.TestCase):
    def test_01_generic_planner_reusable_without_building_id_hardcoding(self):
        synth_ring = [[
            (0.0, 0.0), (24.0, 0.0), (24.0, 20.0), (0.0, 20.0),
        ]]
        synth_profile = {
            "building_id": "synthetic-office:test-01",
            "room_name": "Synthetic Generic Office",
            "room_purpose": "office",
            "seed": 424242,
            "cell": ward_interiors.CELL,
            "portals": [
                {"id": "main-door", "bounds_xz": [10.0, 14.0, 0.0, 2.0], "clear_height": 3.2},
            ],
            "walk_lanes": [
                {"id": "central-aisle", "bounds_xz": [10.0, 14.0, 2.0, 18.0]},
            ],
            "stairs": {
                "x": [18.0, 20.0],
                "start_z": 16.0,
                "run_cells": 2,
                "steps": 4,
                "landing_xz": [17.2, 20.8, 11.2, 12.8],
            },
            "furniture": [
                {"id": "entry-counter", "kind": "counter", "x": 6.0, "z": 5.2, "width_cells": 5},
            ],
        }
        plan = rfp.plan_room_furniture(synth_profile, footprint_rings=synth_ring, wall_pitch=1.2)
        self.assertGreaterEqual(len(plan.items), 2, plan)
        self.assertEqual(plan.metrics["room_purpose"], "office")

        # Verify clearance invariants on every generated item
        portal_boxes = [rfp.expand_box(tuple(p["bounds_xz"]), rfp.DEFAULT_PORTAL_CLEARANCE_M) for p in synth_profile["portals"]]
        lane_boxes = [rfp.expand_box(tuple(ln["bounds_xz"]), rfp.DEFAULT_LANE_CLEARANCE_M) for ln in synth_profile["walk_lanes"]]
        stair_boxes = [rfp.expand_box(sb, rfp.DEFAULT_STAIRS_CLEARANCE_M) for sb in rfp.stairs_boxes_xz(synth_profile["stairs"])]
        for it in plan.items:
            box = rfp.item_bounds_xz(it)
            for pb in portal_boxes:
                self.assertFalse(rfp.boxes_overlap_xz(box, pb), f"{it['id']} overlaps portal clearance")
            for lb in lane_boxes:
                self.assertFalse(rfp.boxes_overlap_xz(box, lb), f"{it['id']} overlaps lane clearance")
            for sb in stair_boxes:
                self.assertFalse(rfp.boxes_overlap_xz(box, sb), f"{it['id']} overlaps stairs clearance")

        # Verify deterministic repeatability
        plan2 = rfp.plan_room_furniture(synth_profile, footprint_rings=synth_ring, wall_pitch=1.2)
        self.assertEqual(plan.items, plan2.items)

        # Verify all new shapes compile into real FURNITURE glyphs
        parts = ward_interiors.compile_room_parts(synth_profile, footprint_rings=synth_ring, wall_pitch=1.2)
        auto_parts = [p for p in parts if p.id.startswith("auto-")]
        self.assertEqual(len(auto_parts), len(plan.items))
        for p in auto_parts:
            self.assertEqual(p.role, ward_interiors.FURNITURE)
            self.assertFalse(p.optional)
            self.assertGreater(len(p.glyphs), 0)

    def test_02_counterexamples_return_explicit_reasons(self):
        base_profile = {
            "building_id": "synthetic-empty:test",
            "room_name": "Tiny Test Room",
            "seed": 123,
            "cell": ward_interiors.CELL,
            "portals": [],
            "walk_lanes": [],
            "furniture": [],
        }
        # 1. Missing footprint rings
        p_no_ring = rfp.plan_room_furniture(base_profile, footprint_rings=None)
        self.assertEqual(len(p_no_ring.items), 0)
        self.assertEqual(p_no_ring.reason, "no_footprint_rings")

        # 2. Tiny footprint below minimum usable area
        tiny_ring = [[(0.0, 0.0), (2.4, 0.0), (2.4, 2.4), (0.0, 2.4)]]
        p_tiny = rfp.plan_room_furniture(base_profile, footprint_rings=tiny_ring)
        self.assertEqual(len(p_tiny.items), 0)
        self.assertEqual(p_tiny.reason, "area_below_minimum")

        # 3. Adequate area, completely occupied by walk lane -> explicit clearance reason
        blocked_profile = dict(base_profile)
        blocked_profile["walk_lanes"] = [{"id": "full-floor", "bounds_xz": [0.0, 12.0, 0.0, 12.0]}]
        room_ring = [[(0.0, 0.0), (12.0, 0.0), (12.0, 12.0), (0.0, 12.0)]]
        p_blocked = rfp.plan_room_furniture(blocked_profile, footprint_rings=room_ring)
        self.assertEqual(len(p_blocked.items), 0)
        self.assertEqual(p_blocked.reason, "all_candidates_blocked_by_clearance")
        self.assertGreater(p_blocked.metrics["excluded_reasons"].get("lane_clearance", 0), 0)

    def test_holes_and_profile_recompile(self):
        outer = [[(0., 0.), (24., 0.), (24., 20.), (0., 20.)]]
        hole = [[(1., 1.), (1.2, 1.), (1.2, 1.2), (1., 1.2)]]
        self.assertFalse(rfp._box_inside_rings(outer + hole, (.5, 3., .5, 3.)))
        profile = {"building_id":"synthetic/cache", "room_name":"Office", "seed":23, "cell":.4,
                   "portals":[], "walk_lanes":[], "furniture":[]}
        reg = ward_interiors.InteriorRoomRegistry()
        reg.register_profile(profile)
        old = reg.compile_parts(profile["building_id"], footprint_rings=outer)
        self.assertTrue(old)
        moved = [[(x + 100., z + 100.) for x, z in outer[0]]]
        new = reg.compile_parts(profile["building_id"], footprint_rings=moved)
        self.assertIsNot(old, new)
        self.assertTrue(new and all(x > 100 and z > 100 for p in new for x, _, z, *_ in p.glyphs))
        self.assertEqual(old, reg.compile_parts(profile["building_id"], footprint_rings=outer))

    def test_inlay_budget_is_exact_and_signage_preserved(self):
        profile = {"building_id":"synthetic/inlay", "room_name":"Office", "seed":23, "cell":.4,
                   "portals":[], "walk_lanes":[], "furniture":[],
                   "floor_inlay":[(5., 15., 5., 11.)],
                   "sign_trims":[{"axis":"x", "fixed_coord":5., "span":(7.,9.), "ys":(2.8,)}]}
        rings = [[(0., 0.), (24., 0.), (24., 20.), (0., 20.)]]
        old = ward_interiors.compile_room_parts(profile, auto_furniture=False)
        new = ward_interiors.compile_room_parts(profile, footprint_rings=rings, balance_inlay_budget=True)
        added = [p for p in new if p.role == ward_interiors.FURNITURE]
        self.assertTrue(added)
        self.assertEqual(sum(len(p.glyphs) for p in old), sum(len(p.glyphs) for p in new))
        self.assertEqual([g for g in old[-1].glyphs if g[4] != 5], [g for g in new[-1].glyphs if g[4] != 5])
        self.assertEqual(len(old[-1].glyphs)-len(new[-1].glyphs), sum(len(p.glyphs) for p in added))
        self.assertEqual(old[-1].id, "accents")
        self.assertEqual(new[-1].id, "accents-vw144-v2")


    def test_full_room_or_legacy_and_old_decor_ledger_isolated(self):
        with patch.dict(os.environ, {"VW_ROOM_FURNITURE_V2": "0"}):
            b = ArenaBridge("shibuya_ward_2025", materials1024=True, ward_oriented=True)
        self.addCleanup(b.close)
        old = b._ward_streamer
        old_decor = old.registry.get(QFRONT + "/interior/accents")
        self.assertIsNotNone(old_decor)
        x, z = old.active_center
        # A pool that can fit the original room except one inlay must not
        # silently admit trial solids and thereby change later structures.
        cap = old_decor.slot_stop - 1
        with patch.dict(os.environ, {"VW_ROOM_FURNITURE_V2": "1"}), patch.object(ward, "ENV_POOL_CAPACITY", cap):
            trial = ward.ShibuyaWardStreamer(old.pack)
            arr = trial.build_active_arrays(old.active_battle_keys, x, z)
        self.assertLessEqual(arr["used"], cap)
        self.assertIsNone(trial.registry.get(QFRONT + "/interior/accents"))
        self.assertIsNone(trial.registry.get(QFRONT + "/interior/accents-vw144-v2"))
        self.assertFalse(any("/auto-" in k and k.startswith(QFRONT) for k in trial.active_furniture_ids))

        with patch.dict(os.environ, {"VW_ROOM_FURNITURE_V2": "1"}):
            trial = ward.ShibuyaWardStreamer(old.pack)
        # Conflicting old legacy row number could address a different row of
        # the shortened part; out-of-date records must not hit the new owner.
        mask = np.ones(old_decor.slot_count, dtype=bool)
        mask[0] = False
        trial.ledger.record_building_state(old_decor.chunk_key, old_decor.bldg_id,
                                           old_decor.slot_count, mask, np.zeros((len(mask), 3)), None)
        trial.build_active_arrays(old.active_battle_keys, x, z)
        new_decor = trial.registry.get(QFRONT + "/interior/accents-vw144-v2")
        self.assertIsNotNone(new_decor)
        self.assertFalse(new_decor.damaged)
        self.assertTrue(trial._buf_active[new_decor.slot_start:new_decor.slot_stop].all())
        self.assertFalse(trial._buf_solid[new_decor.slot_start:new_decor.slot_stop].any())


    def test_03_live_game_entry_mounts_collidable_destructible_auto_furniture(self):
        with patch.dict(os.environ, {"VW_ROOM_FURNITURE_V2": "1"}), patch.object(boss_ai, "step_all", _controlled_physics):
            bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
            try:
                game = bridge.game
                stream = bridge._ward_streamer
                player = bridge._duelist("gojo_satoru")
                bridge.apply_live_command({
                    "type": "player_control",
                    "actor_id": player.identifier,
                    "active": True,
                    "view": "first_person",
                    "yaw": 0.0,
                    "pitch": 0.0,
                })
                bridge.advance(DT)

                # Confirm QFRONT & MAGNET both loaded real auto-placed furniture at spawn
                q_auto = [fid for fid in stream.active_furniture_ids if fid.startswith(QFRONT + "/interior/auto-")]
                m_auto = [fid for fid in stream.active_furniture_ids if fid.startswith(MAGNET + "/interior/auto-")]
                self.assertGreaterEqual(len(q_auto), 4, q_auto)
                self.assertGreaterEqual(len(m_auto), 4, m_auto)

                # Verify every auto-placed piece is solid and active in the live scene
                for fid in q_auto + m_auto:
                    rec = game.building_registry.get(fid)
                    self.assertIsNotNone(rec, f"Missing live registry record for {fid}")
                    self.assertGreater(rec.slot_stop, rec.slot_start)
                    self.assertTrue(bridge._vector_solid[rec.slot_start:rec.slot_stop].all(), f"{fid} must be solid")
                    self.assertTrue(game.rasterizer.active[rec.slot_start:rec.slot_stop].all(), f"{fid} must be active")

                # Verify Koen-dori Arcade reports explicit no-space reason rather than blocking lanes
                player.anchor = (30.0, -112.0)
                bridge._sync_ward_streamer()
                arcade_plan = stream.interior_registry.last_furniture_plans.get(ARCADE)
                self.assertIsNotNone(arcade_plan)
                self.assertEqual(arcade_plan.reason, "all_candidates_blocked_by_clearance")
                self.assertEqual(len(arcade_plan.items), 0)

                # Return to QFRONT and verify real collision + Red destruction + revisit persistence
                player.anchor = (-12.4, -34.2)
                player.base_y = 0.0
                bridge._sync_ward_streamer()
                bridge.advance(DT)
                target_id = QFRONT + "/interior/auto-cabinet-01"
                target_rec = game.building_registry.get(target_id)
                self.assertIsNotNone(target_rec)

                # Negative check: intact auto-placed cabinet must physically block collision at its center
                self.assertTrue(game.collision.blocked_3d(target_rec.cx, 0.5, target_rec.cz))

                # Fire real Red (skill_key="2") north (yaw=0 -> -Z) toward auto-cabinet-01 at (-12.4, -31.6)
                # Stand slightly south of it at (-12.4, -29.0)? No, check portal wall: stand inside at (-12.4, -34.4) and face south (yaw=pi -> +Z)
                bridge.apply_live_command({"type": "walk_stop", "actor_id": player.identifier})
                bridge.apply_live_command({
                    "type": "player_control",
                    "actor_id": player.identifier,
                    "active": True,
                    "view": "first_person",
                    "yaw": math.pi,
                    "pitch": -0.15,
                    "skill_key": "2",
                })
                for _ in range(180):
                    bridge.advance(DT)
                damaged = (
                    game._destruction_claimed[target_rec.slot_start:target_rec.slot_stop].any()
                    or (~game.rasterizer.active[target_rec.slot_start:target_rec.slot_stop]).any()
                )
                self.assertTrue(damaged, f"Real Red must damage live auto-placed furniture {target_id}")

                # Unload far north and revisit -> damage must persist in delta ledger
                player.anchor = (20.0, -270.0)
                bridge._sync_ward_streamer()
                self.assertNotIn(QFRONT, stream.active_room_ids)
                self.assertIsNotNone(stream.ledger.get("0,0", target_id))

                player.anchor = (-12.4, -34.2)
                bridge._sync_ward_streamer()
                self.assertIn(QFRONT, stream.active_room_ids)
                revisited = game.building_registry.get(target_id)
                self.assertIsNotNone(revisited)
                self.assertTrue(revisited.damaged, "Damaged auto-placed furniture must persist on revisit")
            finally:
                bridge.close()


if __name__ == "__main__":
    unittest.main()
