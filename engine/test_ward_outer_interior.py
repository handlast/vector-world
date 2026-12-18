"""Stage 3 acceptance: regular Ward chunk (0,-1) streetfront building using shared interior rules.

Building: bldg_840056c1-4ff3-45cb-9401-4973f8fd5ed1 (Shibuya Ward 2025 PLATEAU LOD1, chunk 0,-1, 17.8m).
Interior layout is explicitly game-design (is_surveyed_interior=False), not surveyed.
"""
from __future__ import annotations

import math
import unittest
from unittest.mock import patch

import numpy as np

import boss_ai
import shibuya_ward_battle as ward
import ward_interiors
from web_bridge import ArenaBridge

ARCADE = ward_interiors.KOEN_DORI_ARCADE_ID
ARCADE_ROOM = ARCADE + "/interior/"
DT = 1.0 / 60.0


def _controlled_physics(game, dt):
    game.combat_feel.step_projectiles(game, dt)
    for actor in game.roster.actors.values():
        if getattr(actor, "_player_controlled", False):
            boss_ai._step_vertical_physics(game, actor, dt)


class WardOuterInteriorTest(unittest.TestCase):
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

    def stop(self):
        self.bridge.apply_live_command({"type": "walk_stop", "actor_id": self.player.identifier})

    def go(self, x, z, tol=0.7, max_ticks=900):
        for _ in range(max_ticks):
            dx, dz = x - self.player.anchor[0], z - self.player.anchor[1]
            if math.hypot(dx, dz) <= tol:
                return
            self.command(yaw=math.atan2(-dx, -dz), pitch=0.0, forward=1, continuous_walk=True, shift_held=False)
            self.bridge._fresh_walk_received = True
            self.bridge.advance(DT)
        self.fail(f"Did not reach ({x}, {z}); stopped at {self.player.anchor}")

    def test_01_outer_ward_building_provenance_and_shared_rules(self):
        reg = ward_interiors.default_registry()
        tmpl = reg.get(ARCADE)
        self.assertIsNotNone(tmpl)
        self.assertFalse(tmpl.profile["is_surveyed_interior"])
        self.assertEqual(tmpl.profile["chunk_key"], "0,-1")
        # Strictly outside scramble_core_bounds [-76, -72, 79, 76]
        x0, z0, x1, z1 = self.stream.pack.manifest["scramble_core_bounds"]
        self.player.anchor = (30.0, -112.0)
        self.bridge._sync_ward_streamer()
        part = next((p for p in self.stream.active_parts if p["bldg_id"] == ARCADE), None)
        self.assertIsNotNone(part)
        self.assertFalse(part["is_scramble"])
        self.assertEqual(part["chunk_key"], "0,-1")
        self.assertTrue(part.get("live_apertures", False))
        self.assertIn(ARCADE, self.stream.active_room_ids)
        rec = self.game.building_registry.get(ARCADE)
        self.assertLess(rec.cz, z0, "Building must lie strictly outside scramble_core_bounds")

    def test_02_first_person_enter_west_weave_cover_exit_east_and_intact_wall_blocks(self):
        # Position on west street outside entrance and approach naturally
        self.player.anchor = (30.0, -112.8)
        self.player.base_y = 0.0
        self.bridge._sync_ward_streamer()
        self.bridge.advance(DT)
        self.assertIn(ARCADE, self.stream.active_room_ids)

        # Enter west street door -> north turn lane around central island counter -> east alley exit
        for wx, wz in [
            (38.0, -112.8),
            (41.5, -116.4),
            (48.8, -116.4),
            (49.5, -109.2),
            (58.0, -109.2),
        ]:
            self.go(wx, wz, tol=0.9)
        self.assertGreater(self.player.anchor[0], 57.0, "Must exit cleanly onto east street")

        # Return inside and verify intact west-south wall at x=34.8, z=-106.8 blocks walking
        self.go(49.5, -109.2, tol=0.9)
        self.go(39.0, -106.8, tol=0.8)
        for _ in range(90):
            self.command(yaw=math.pi * 0.5, pitch=0.0, forward=1, continuous_walk=True, shift_held=False)
            self.bridge._fresh_walk_received = True
            self.bridge.advance(DT)
        self.assertGreater(
            self.player.anchor[0], 35.0,
            f"Intact west-south wall must block player before Red, got {self.player.anchor}",
        )

    def test_03_red_opens_shortcut_wall_while_preserving_upper_structure(self):
        self.player.anchor = (39.5, -106.8)
        self.player.base_y = 0.0
        self.bridge._sync_ward_streamer()
        self.bridge.advance(DT)
        self.stop()
        # Cast real Red west (+pi/2 yaw -> -X direction) at intact west-south wall (x=34.8, z=-106.8)
        self.command(yaw=math.pi * 0.5, pitch=-0.05, skill_key="2")
        for _ in range(180):
            self.bridge.advance(DT)
        # Walk through the newly blasted shortcut out to west street x < 32.0
        self.go(31.0, -106.8, tol=0.9, max_ticks=360)
        self.assertLess(self.player.anchor[0], 32.0, "Red shortcut must allow exiting directly to west street")
        # Upper roof/load-bearing structure still intact above breach
        rec = self.game.building_registry.get(ARCADE)
        s, e = rec.slot_start, rec.slot_stop
        upper_active = int((self.game.rasterizer.active[s:e] & (self.game.rasterizer.positions[s:e, 1] > 10.0)).sum())
        self.assertGreater(upper_active, 30, "Upper building structure must remain intact after ground-floor shortcut")

    def test_04_cover_destruction_unload_revisit_and_walk_sprint_debris_consistency(self):
        cover_id = ARCADE_ROOM + "central-island-counter"
        self.player.anchor = (39.2, -112.0)
        self.player.base_y = 0.0
        self.bridge._sync_ward_streamer()
        self.bridge.advance(DT)
        self.stop()
        # Blast central-island-counter (at x=44.4, z=-112.0) with real Red facing east (-pi/2)
        self.command(yaw=-math.pi * 0.5, pitch=-0.18, skill_key="2")
        for _ in range(180):
            self.bridge.advance(DT)

        # Unload by moving far north (>200m away), then revisit
        self.player.anchor = (30.0, -320.0)
        self.bridge._sync_ward_streamer()
        self.assertNotIn(ARCADE, self.stream.active_room_ids)

        self.player.anchor = (39.2, -112.0)
        self.player.base_y = 0.0
        self.bridge._sync_ward_streamer()
        self.assertIn(ARCADE, self.stream.active_room_ids)

        rec = self.game.building_registry.get(cover_id)
        self.assertIsNotNone(rec)
        s, e = rec.slot_start, rec.slot_stop
        vb = self.game.collision.vector_buildings
        active_mask = self.game.rasterizer.active[s:e]
        self.assertTrue(
            np.array_equal(self.bridge._vector_solid[s:e][active_mask], vb.solid[s:e][active_mask]),
            "Walk and sprint must agree on revisited debris solid mask",
        )
        # Verify damage persisted (either destroyed or displaced voxels)
        damaged_voxels = int((~active_mask).sum() + (active_mask & np.any(self.game.rasterizer.offsets[s:e] != 0, axis=1)).sum())
        self.assertGreater(damaged_voxels, 4, "Central counter destruction must persist after revisit")

        # Both walk and sprint pass through the cleared counter space
        for sprint_flag in (False, True):
            self.player.anchor = (39.2, -112.0)
            self.player.base_y = 0.0
            self.bridge.advance(DT)
            for _ in range(110):
                self.command(yaw=-math.pi * 0.5, pitch=0.0, forward=1, continuous_walk=True, shift_held=sprint_flag)
                self.bridge._fresh_walk_received = True
                self.bridge.advance(DT)
            self.assertGreater(
                self.player.anchor[0], 45.2,
                f"Cleared counter lane must be passable (shift_held={sprint_flag}), got {self.player.anchor}",
            )


if __name__ == "__main__":
    unittest.main()
