"""Acceptance tests for Vector World's universal building destruction system.

Covers:
1. 3-step separation & direct destruction budget vs secondary collapse accounting (no double-count).
2. Same synthetic test chimney via JSON config:
   - One-sided support loss -> phase-1 hinge tilt -> phase-2 snap & sideways topple.
   - Full-ring cut -> clean vertical upper/lower separation (lower stump stands).
3. QFRONT combat-route progression on shibuya_scramble:
   - Intact wall blocks player.
   - Small projectile-sized hole lets projectiles pass but still blocks human player.
   - Dash-sized breach lets real player Shift+W input dash inside QFRONT.
   - Clean reset restores intact wall & rooftop height.
4. Light debris is physically pushable; heavy structural blocks remain solid blockers.
5. Material evidence policy compliance (zero high-strength overrides on shibuya_scramble).
"""

from __future__ import annotations

import math
import unittest

import numpy as np

import scene_destruction
import shibuya_scramble_battle as ssb
import structural_support_rules as ssr
from dataclasses import dataclass

@dataclass
class _MiniGlyph:
    position: tuple
    normal: tuple
    char: str
    color: str
    part: str

class GlyphBuilder:
    def __init__(self):
        self.glyphs = []
    def add(self, position, normal, char, color, part):
        self.glyphs.append(_MiniGlyph(position, normal, char, color, part))
from web_bridge import ArenaBridge
from web_movement import PlayerSweep, VectorBuildings


class _DummyCollider:
    def __init__(self, x, z, half_width, half_depth, label, height=10.0):
        self.x = x
        self.z = z
        self.half_width = half_width
        self.half_depth = half_depth
        self.label = label
        self.height = height


class _MiniRasterizer:
    def __init__(self, positions):
        self.positions = np.asarray(positions, dtype=np.float32)
        self.offsets = np.zeros_like(self.positions, dtype=np.float32)
        self.active = np.ones(len(positions), dtype=bool)
        self.colors = np.zeros((len(positions), 3), dtype=np.float32)


class _MiniSlash:
    def __init__(self, n):
        self.claimed = np.zeros(n, dtype=bool)
        self.environment_cell_size = 4.0
        self.environment_cells = {}


class _MiniCollision:
    def __init__(self, vb):
        self.vector_buildings = vb

    @staticmethod
    def terrain_height(x, z):
        return 0.0

    @staticmethod
    def support_height(x, y, z):
        return 0.0


class _MiniGame:
    def __init__(self, scene_id, prop, profile):
        builder = GlyphBuilder()
        colliders = []
        ssr.compile_structured_shell(
            builder, colliders, prop, _DummyCollider, profile,
            cell=ssb.CELL, contains_fn=ssb._contains,
        )
        n = len(builder.glyphs)
        pos = np.asarray([g.position for g in builder.glyphs], dtype=np.float32)

        class _Entity:
            pass
        ent = _Entity()
        ent.glyphs = builder.glyphs

        class _Geo:
            def __init__(self, start, stop, prop_index, collider):
                self.start = start
                self.stop = stop
                self.prop_index = prop_index
                self.collider = collider

        class _World:
            pass
        self.world = _World()
        self.world.entity = ent
        self.world.prop_geometry = [_Geo(0, n, 0, colliders[0])]

        class _Blueprint:
            pass
        self.scene_blueprint = _Blueprint()
        self.scene_blueprint.scene_id = scene_id
        self.scene_blueprint.props = [prop]

        self.rasterizer = _MiniRasterizer(pos)
        self.slash_system = _MiniSlash(n)
        self._destruction_claimed = np.zeros(n, dtype=bool)
        self._destructible_env_mask = np.ones(n, dtype=bool)
        self._bonded_mask = np.zeros(n, dtype=bool)
        self.erased_env_indexes = set()
        self.displaced_env_indexes = set()
        self.debris_chunks = []
        self._settled_debris = {}
        self.destruction_waves = []
        self.rubble_surfaces = []
        self.gravity_scale = 1.0
        self.combat_feel = None
        self.camera = None
        self.roster = type('R', (), {'base_actors': {}})()
        self.world.floor_count = 0
        self._destructible_env_mask_ready = True

        half_sizes = np.full(n, ssb.CELL * 0.5, dtype=np.float32)
        vb = VectorBuildings(self, [(colliders[0], np.arange(n, dtype=np.intp))], half_sizes)
        self.collision = _MiniCollision(vb)


def _find_part(bridge, suffix: str) -> tuple[dict, np.ndarray]:
    parts = bridge.public_state()["survey_battle"]["parts"]
    part = next(p for p in parts if p["part_id"].endswith(suffix))
    return part, np.arange(part["start"], part["stop"], dtype=np.intp)


class UniversalBuildingDestructionTest(unittest.TestCase):
    def test_01_three_step_accounting_direct_budget_vs_secondary_collapse(self):
        """Skill budget counts direct hits once; secondary collapse is accounted separately with 0 overlap."""
        bridge = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(bridge.close)
        g = bridge.game
        _, q_ids = _find_part(bridge, ":557eda346632")
        glyphs = g.world.entity.glyphs
        pos = g.rasterizer.positions

        # Find a ground-level corner bearing pier on QFRONT
        bearing = q_ids[[glyphs[i].part == "struct-bearing" for i in q_ids]]
        low_bearing = bearing[pos[bearing, 1] < 4.5]
        cx_min = float(pos[low_bearing, 0].min())
        cz_max = float(pos[low_bearing, 2].max())
        corner_pt = min(
            [pos[i] for i in low_bearing],
            key=lambda p: (p[0] - cx_min) ** 2 + (p[2] - cz_max) ** 2,
        )

        # Direct hit on corner column
        direct_ret = scene_destruction.destroy(
            g, "blast", corner_pt, 2.5, strength=3.0, check_collapse=True, deform_ground=False
        )
        acc = g._last_destruction_accounting
        self.assertIsNotNone(acc)
        self.assertGreater(acc["direct_destroyed_count"], 0)
        self.assertEqual(acc["overlap_count"], 0, "Direct and secondary collapsed sets must never overlap")
        self.assertEqual(
            direct_ret,
            acc["direct_destroyed_count"],
            "destroy() return must report direct hits only, never inflated by secondary collapse",
        )
        # Hitting the exact same already-claimed point again must NOT double-count the same blocks
        first_direct = set(acc["direct_destroyed_ids"])
        scene_destruction.destroy(
            g, "blast", corner_pt, 1.2, strength=3.0, check_collapse=True, deform_ground=False
        )
        acc2 = g._last_destruction_accounting
        second_direct = set(acc2["direct_destroyed_ids"])
        self.assertTrue(
            first_direct.isdisjoint(second_direct),
            "Already-destroyed blocks must never be charged to direct budget twice",
        )

    def test_02_synthetic_chimney_one_sided_tilt_then_snap_vs_full_ring_vertical_drop(self):
        """Same config-driven chimney: one-sided cut -> tilt then snap; full-ring cut -> vertical drop."""
        prop = ssr.make_synthetic_chimney_prop(cx=0.0, cz=0.0, width=4.8, depth=4.8, height=24.0)
        profile = ssr.get_building_profile("synthetic_chimney", prop["part_id"])
        self.assertIsNotNone(profile)

        # --- RUN A: One-sided support loss on +X side at y in [3.5, 6.0] ---
        g_tilt = _MiniGame("synthetic_chimney", prop, profile)
        n = len(g_tilt.rasterizer.positions)
        all_ids = np.arange(n, dtype=np.intp)
        pos = g_tilt.rasterizer.positions
        cut_band = (pos[:, 1] >= 3.5) & (pos[:, 1] <= 6.2)
        plus_x_cut = all_ids[cut_band & (pos[:, 0] > 0.0)]
        self.assertGreater(len(plus_x_cut), 0)

        # Directly claim the +X notch (simulating a directional cut on one side)
        g_tilt._destruction_claimed[plus_x_cut] = True
        g_tilt.slash_system.claimed[plus_x_cut] = True
        g_tilt.rasterizer.active[plus_x_cut] = False

        collapsed_tilt = ssr.solve_cohesive_structural_collapse(
            g_tilt, g_tilt.collision.vector_buildings, all_ids, np.array([2.4, 4.8, 0.0], np.float32), 2.2
        )
        self.assertGreater(collapsed_tilt, 50)
        sc = g_tilt._last_structural_collapse
        self.assertEqual(sc["collapse_mode"], "tilt_topple")
        self.assertEqual(sc["segments_total"], 1, "Slender chimney upper trunk must stay 1 coherent macro body")

        blk = g_tilt.debris_chunks[0].blocks[0]
        self.assertEqual(blk.collapse_mode, "tilt_topple")
        self.assertEqual(blk.collapse_phase, "tilting")
        self.assertIsNotNone(blk.hinge_pivot)

        # Step physics: verify Phase 1 (tilting) -> Phase 2 (snap & toppling toward +X)
        init_top_x = float((blk.centroid[None, :] + blk.local_pts)[:, 0].max())
        saw_tilting = False
        saw_toppling = False
        for _ in range(90):
            scene_destruction.update(g_tilt, 1.0 / 60.0)
            if blk.collapse_phase == "tilting" and blk.tilt_angle > 0.05:
                saw_tilting = True
            if blk.collapse_phase == "toppling" and blk.hinge_pivot is None:
                saw_toppling = True
        final_top_x = float((blk.centroid[None, :] + blk.local_pts)[:, 0].max())
        self.assertTrue(saw_tilting, "Chimney must visibly hinge-tilt first before snapping")
        self.assertTrue(saw_toppling, "Chimney hinge must snap into free topple once past snap_angle")
        self.assertGreater(
            final_top_x - init_top_x,
            4.0,
            f"Toppling chimney should swing significantly toward +X cut side, got delta={final_top_x - init_top_x:.2f}m",
        )
        # Lower stump below y=3.5 must remain standing & unclaimed
        lower_stump = all_ids[pos[:, 1] < 3.0]
        self.assertFalse(g_tilt._destruction_claimed[lower_stump].any(), "Lower stump must stay standing")

        # --- RUN B: Full-ring cut on the EXACT same chimney at y in [3.5, 6.2] ---
        g_drop = _MiniGame("synthetic_chimney", prop, profile)
        pos_d = g_drop.rasterizer.positions
        full_ring_cut = all_ids[(pos_d[:, 1] >= 3.5) & (pos_d[:, 1] <= 6.2)]
        g_drop._destruction_claimed[full_ring_cut] = True
        g_drop.slash_system.claimed[full_ring_cut] = True
        g_drop.rasterizer.active[full_ring_cut] = False

        collapsed_drop = ssr.solve_cohesive_structural_collapse(
            g_drop, g_drop.collision.vector_buildings, all_ids, np.array([0.0, 4.8, 0.0], np.float32), 2.2
        )
        self.assertGreater(collapsed_drop, 50)
        sc_d = g_drop._last_structural_collapse
        self.assertEqual(sc_d["collapse_mode"], "vertical_drop")

        drop_blocks = [b for ch in g_drop.debris_chunks for b in ch.blocks]
        self.assertTrue(all(b.hinge_pivot is None for b in drop_blocks))
        init_xs = [float(b.centroid[0]) for b in drop_blocks]
        init_ys = [float(b.centroid[1]) for b in drop_blocks]
        for _ in range(35):
            scene_destruction.update(g_drop, 1.0 / 60.0)
        final_xs = [float(b.centroid[0]) for b in drop_blocks]
        final_ys = [float(b.centroid[1]) for b in drop_blocks]
        max_lat_drift = max(abs(fx - ix) for fx, ix in zip(final_xs, init_xs))
        avg_drop = sum(iy - fy for iy, fy in zip(init_ys, final_ys)) / len(init_ys)
        self.assertLess(max_lat_drift, 0.35, f"Full-ring vertical drop should not tilt sideways: drift={max_lat_drift:.2f}m")
        self.assertGreater(avg_drop, 1.5, f"Full-ring upper section must drop vertically: drop={avg_drop:.2f}m")
        self.assertFalse(g_drop._destruction_claimed[lower_stump].any(), "Lower stump must stay standing after full-ring cut")

    def test_03_qfront_combat_route_intact_vs_projectile_hole_vs_dash_breach(self):
        """QFRONT south wall: intact blocks -> 1-cell hole blocks human (projectile passes) -> dash breach lets real Shift+W dash in."""
        bridge = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(bridge.close)
        g = bridge.game
        c = g.collision
        vb = c.vector_buildings
        _, q_ids = _find_part(bridge, ":557eda346632")
        pos = g.rasterizer.positions

        # Pick an accessible point along QFRONT's south facade (max Z edge of QFRONT)
        max_z = float(pos[q_ids, 2].max())
        south_wall = q_ids[np.abs(pos[q_ids, 2] - max_z) < 0.65]
        # Choose a mid-span X column away from corners
        xs = np.unique(np.round(pos[south_wall, 0], 2))
        target_x = float(xs[len(xs) // 2])
        wall_z = max_z
        outside_z = wall_z + 2.6
        inside_z = wall_z - 2.6

        player = bridge._duelist("gojo_satoru")
        other = bridge._duelist("ryomen_sukuna")
        other.ai_cooldown = 999.0
        other.anchor = (60.0, 60.0)
        player.anchor = (target_x, outside_z)
        player.base_y = float(c.support_height(target_x, 0.0, outside_z))
        player.grounded = True

        sweep = PlayerSweep(g, player, vb.solid, vb.half_sizes, 0.45)

        # 1) Intact wall blocks player completely
        landing_intact, blocked_intact = sweep.resolve((target_x, outside_z), (target_x, inside_z))
        self.assertTrue(blocked_intact, "Intact QFRONT wall must block player")
        self.assertGreater(landing_intact[1], wall_z, "Player must not cross intact wall plane")

        # 2) Small projectile-sized 1-cell hole at chest height (~1.8m): projectile passes, human STILL blocked!
        hole_1cell = south_wall[
            (np.abs(pos[south_wall, 0] - target_x) < 0.65)
            & (pos[south_wall, 1] >= 1.2)
            & (pos[south_wall, 1] <= 2.4)
        ]
        self.assertGreater(len(hole_1cell), 0)
        g._destruction_claimed[hole_1cell] = True
        g.slash_system.claimed[hole_1cell] = True
        g.rasterizer.active[hole_1cell] = False
        g.erased_env_indexes.update(hole_1cell.tolist())
        hole_y = float(pos[hole_1cell[0], 1])

        # Projectile (small 0.35m radius, 0.4m height) CAN fly through the 1-cell hole
        self.assertFalse(
            vb.blocked(target_x, hole_y - 0.15, wall_z, radius=0.30, height=0.35),
            "Small projectile should pass through a 1-cell hole",
        )
        # Human player (feet at ground, head ~1.75m, radius 0.45m) is STILL blocked by intact sill + jambs!
        landing_small, blocked_small = sweep.resolve((target_x, outside_z), (target_x, inside_z))
        self.assertTrue(blocked_small, "Projectile-sized 1-cell hole must NOT let human player pass")
        self.assertGreater(landing_small[1], wall_z, "Human must not squeeze through 1-cell hole")

        # 3) Dash-sized breach (>= 2.8m wide x >= 2.8m tall from ground up) -> real Shift+W dash input passes inside!
        breach_cells = south_wall[
            (np.abs(pos[south_wall, 0] - target_x) <= 1.85)
            & (pos[south_wall, 1] <= 3.6)
        ]
        self.assertGreater(len(breach_cells), 3)
        g._destruction_claimed[breach_cells] = True
        g.slash_system.claimed[breach_cells] = True
        g.rasterizer.active[breach_cells] = False
        g.erased_env_indexes.update(breach_cells.tolist())

        # Send REAL player_control Shift dash + W input aimed North (-Z, yaw=pi in world or compute exact yaw)
        # In web_bridge, forward is (-sin(yaw), -cos(yaw)) or (sin(yaw), -cos(yaw)): verify yaw=0 -> -Z
        player.anchor = (target_x, outside_z)
        player.base_y = float(c.support_height(target_x, 0.0, outside_z))
        player.grounded = True
        # Take player control and dash straight North (-Z) through the breach
        ack = bridge.apply_command(dict(
            type="player_control", actor_id=player.identifier, active=True,
            view="first_person", yaw=0.0, pitch=0.0, forward=1.0, dash=True,
        ))
        self.assertTrue(ack["ok"])
        for step in range(20):
            if step == 1:
                bridge.apply_command(dict(
                    type="player_control", actor_id=player.identifier, active=True,
                    view="first_person", yaw=0.0, pitch=0.0, forward=1.0, sprint=True,
                ))
            bridge.advance(1.0 / 60.0)
        self.assertLess(
            player.anchor[1],
            wall_z - 0.5,
            f"Real Shift+W player input must dash through breach into QFRONT (wall_z={wall_z:.2f}, player_z={player.anchor[1]:.2f})",
        )

        # 4) Reset restores intact wall & full rooftop
        scene_destruction.reset(g)
        landing_reset, blocked_reset = sweep.resolve((target_x, outside_z), (target_x, inside_z))
        self.assertTrue(blocked_reset, "Reset must restore intact wall collision")
        self.assertAlmostEqual(c.rooftop_height(-12.6, -29.4, 46.0), 45.9, places=1)

    def test_04_light_debris_pushable_vs_heavy_blocks_solid(self):
        """Light debris can be physically pushed aside by player; heavy structural blocks remain solid blockers."""
        bridge = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(bridge.close)
        g = bridge.game
        c = g.collision
        vb = c.vector_buildings
        _, q_ids = _find_part(bridge, ":557eda346632")
        glyphs = g.world.entity.glyphs

        # Pick 2 glass voxels for a light debris block (mass ~ 0.30 <= 2.2)
        glass_ids = q_ids[[glyphs[i].part == "struct-glass" for i in q_ids]][:2]
        # Pick 6 load-bearing voxels for a heavy structural block (mass = 6.0 > 2.2)
        heavy_ids = q_ids[[glyphs[i].part == "struct-bearing" for i in q_ids]][:6]

        player = bridge._duelist("gojo_satoru")
        # Clear street corridor at (0.0, 6.0) -> (0.0, 2.0)
        start_xz = (0.0, 6.5)
        end_xz = (0.0, 3.5)
        mid_z = 5.0
        ground_y = float(c.support_height(0.0, 0.0, mid_z))
        player.anchor = start_xz
        player.base_y = ground_y
        player.grounded = True
        sweep = PlayerSweep(g, player, vb.solid, vb.half_sizes, 0.45)

        def place_settled_block(ids, cx, cy, cz):
            idx = np.asarray(ids, dtype=np.intp)
            base = g.rasterizer.positions[idx].astype(np.float32).copy()
            # Compact local offsets so block sits cleanly in corridor at (cx, cy, cz)
            local = np.zeros((len(idx), 3), dtype=np.float32)
            for k in range(len(idx)):
                local[k, 0] = (k % 2) * 0.4 - 0.2
                local[k, 1] = (k // 2) * 0.4
            centroid = np.array([cx, cy, cz], dtype=np.float32)
            blk = scene_destruction.RigidBlock(
                indices=idx,
                base_positions=base,
                local_pts=local,
                centroid=centroid,
                velocity=np.zeros(3, dtype=np.float32),
                omega=np.zeros(3, dtype=np.float32),
                radius_y=0.6,
                settled=True,
                mass=ssr.estimate_block_mass(g, idx),
            )
            g._destruction_claimed[idx] = True
            g.slash_system.claimed[idx] = True
            g.rasterizer.active[idx] = True
            scene_destruction._publish_block_pose(g, blk)
            g._settled_debris[int(idx[0])] = blk
            return blk

        # A) Light glass debris block in corridor -> player physically pushes it aside!
        light_blk = place_settled_block(glass_ids, 0.0, ground_y + 0.7, mid_z)
        self.assertLessEqual(light_blk.mass, ssr.LIGHT_DEBRIS_MAX_MASS)
        # A second fragment further along the same dash isn't touched yet.
        glass2 = q_ids[[glyphs[i].part == "struct-glass" for i in q_ids]][2:4]
        behind = place_settled_block(glass2, 0.0, ground_y + 0.7, 2.6)
        behind_pose = behind.centroid.copy()
        before_light_z = float(light_blk.centroid[2])
        before = light_blk.centroid.copy()
        sweep.resolve(start_xz, end_xz, allow_push=False)
        np.testing.assert_array_equal(light_blk.centroid, before)
        landing_l, _ = sweep.resolve(start_xz, end_xz, slide=True)
        np.testing.assert_array_equal(behind.centroid, behind_pose)
        self.assertTrue(behind.settled)
        self.assertGreater(abs(float(light_blk.centroid[0])), .25)
        self.assertLessEqual(float(np.linalg.norm(light_blk.centroid - before)), .851)
        after_light_z = float(light_blk.centroid[2])
        self.assertLess(
            after_light_z,
            before_light_z - 0.25,
            f"Light debris must physically move along push direction (before={before_light_z:.2f}, after={after_light_z:.2f})",
        )
        self.assertFalse(light_blk.settled, "Pushed light debris should wake into active physics")

        # Clean reset before heavy block test
        scene_destruction.reset(g)

        # B) Heavy concrete load-bearing block in corridor -> stays immovable solid blocker!
        heavy_blk = place_settled_block(heavy_ids, 0.0, ground_y + 0.7, mid_z)
        self.assertGreater(heavy_blk.mass, ssr.LIGHT_DEBRIS_MAX_MASS)
        before_heavy_z = float(heavy_blk.centroid[2])
        landing_h, blocked_h = sweep.resolve(start_xz, end_xz)
        after_heavy_z = float(heavy_blk.centroid[2])
        self.assertTrue(blocked_h, "Heavy structural block must block player movement")
        self.assertAlmostEqual(after_heavy_z, before_heavy_z, places=4, msg="Heavy block must not be pushed aside")
        self.assertGreater(landing_h[1], mid_z, "Player must stop in front of heavy block")

    def test_05_material_evidence_policy_shibuya_scramble_no_high_strength_overrides(self):
        """Honor docs/material_evidence_shibuya_shinjuku/: shibuya_scramble has zero high-strength concrete overrides."""
        cfg = ssr.load_structural_config("shibuya_scramble")
        self.assertIsNotNone(cfg)
        policy = cfg.get("material_tier_policy", {})
        self.assertFalse(policy.get("shibuya_scramble_high_strength_overrides", True))
        for pid, prof in cfg.get("profiles", {}).items():
            self.assertEqual(
                prof.get("component_material_tiers", {}),
                {},
                f"shibuya_scramble profile {pid} must not add unverified high-strength overrides",
            )


if __name__ == "__main__":
    unittest.main()
