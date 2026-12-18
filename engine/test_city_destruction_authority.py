"""Regression tests for single building authority, slot packing, and real gameplay destruction."""
from __future__ import annotations

import math
import unittest
from unittest.mock import patch

import numpy as np

import boss_ai
from city_building_registry import BuildingTier, NonDestructibleReason
import shibuya_ward_battle as sw
from web_bridge import ArenaBridge


class CityDestructionAuthorityTest(unittest.TestCase):
    def test_01_shibuya_ward_slot_packing_registers_40_slot_building_and_records_oversized_reason(self):
        bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
        self.addCleanup(bridge.close)
        ws = bridge._ward_streamer
        reg = bridge.game.building_registry

        # Previously: 898 slots remained, 975-slot tower triggered `break`, stranding 40-slot building.
        rec_small = reg.get("bldg_3b0bb007-1edf-4417-898e-82c7db795f1b")
        self.assertIsNotNone(rec_small)
        self.assertEqual(rec_small.tier, BuildingTier.DESTRUCTIBLE_ENTITY)
        self.assertEqual(rec_small.non_destructible_reason, NonDestructibleReason.NONE)
        self.assertEqual(rec_small.slot_count, 40)
        self.assertEqual(reg.can_take_damage(rec_small.bldg_id), (True, NonDestructibleReason.NONE))
        self.assertTrue(bridge.game.collision.blocked(rec_small.cx, rec_small.cz))
        self.assertEqual(reg.owner_of_slot(rec_small.slot_start).bldg_id, rec_small.bldg_id)

        # Oversized 975-slot tower stays solid as COLLISION_PROXY with SLOT_BUDGET_EXCEEDED (never air!).
        rec_big = reg.get("bldg_9e7ffc67-d31e-40fb-89fd-17ac9baf948d")
        self.assertIsNotNone(rec_big)
        self.assertEqual(rec_big.tier, BuildingTier.COLLISION_PROXY)
        self.assertTrue(bridge.game.collision.blocked(rec_big.cx, rec_big.cz))
        self.assertEqual(rec_big.non_destructible_reason, NonDestructibleReason.SLOT_BUDGET_EXCEEDED)
        self.assertEqual(
            reg.can_take_damage(rec_big.bldg_id),
            (False, NonDestructibleReason.SLOT_BUDGET_EXCEEDED),
        )
        # Pool stays strictly within fixed 92,000 budget and uses remaining slots efficiently.
        self.assertLessEqual(ws.used_voxels, sw.ENV_POOL_CAPACITY)
        self.assertGreater(ws.used_voxels, 91_500)

    def test_02_tokyo_10km_single_authority_distinguishes_core_entity_and_macro_proxy(self):
        bridge = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(bridge.close)
        game = bridge.game
        reg = game.building_registry

        # Core building is a DESTRUCTIBLE_ENTITY
        core_rec = reg.get("building-0")
        self.assertIsNotNone(core_rec)
        self.assertEqual(core_rec.tier, BuildingTier.DESTRUCTIBLE_ENTITY)
        self.assertTrue(core_rec.is_destructible)

        # Move focus to outer macro district (800, 0) so streamed proxies mount
        _, cols = bridge._macro_streamer.update_focus(
            800.0, 0.0, type(game.world.colliders[0]), emit_delta=False
        )
        game.collision.set_streamed_colliders(cols, district=bridge._macro_streamer)
        bridge._sync_building_registry()

        proxies = [r for r in reg.in_radius(800.0, 0.0, 80.0) if r.tier is BuildingTier.COLLISION_PROXY]
        self.assertGreater(len(proxies), 0)
        p0 = proxies[0]
        self.assertTrue(p0.has_collision)
        self.assertFalse(p0.is_destructible)
        self.assertEqual(
            reg.can_take_damage(p0.bldg_id),
            (False, NonDestructibleReason.MACRO_PROXY_UNPROMOTED),
        )

    @patch.object(boss_ai, "step_all", lambda game, dt: game.combat_feel.step_projectiles(game, dt))
    def test_03_real_red_breach_wasd_pass_neighbor_blocks_and_cross_tile_persists(self):
        bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
        self.addCleanup(bridge.close)
        game = bridge.game
        ws = bridge._ward_streamer
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        # Position Gojo facing QFRONT south facade along north (-Z)
        gojo.anchor = (-12.6, -22.0)
        sukuna.anchor = (-12.6, -42.0)
        gojo.base_y = sukuna.base_y = 0.0

        def walk_north(actor, ticks=35):
            for _ in range(ticks):
                bridge.apply_command({
                    "type": "player_control",
                    "actor_id": actor.identifier,
                    "active": True,
                    "view": "first_person",
                    "yaw": 0.0,
                    "pitch": 0.0,
                    "forward": 1.0,
                })
                bridge.advance(1.0 / 60.0)

        # Counterexample 1: Intact wall blocks WASD forward walk
        walk_north(gojo, ticks=40)
        self.assertGreater(gojo.anchor[1], -29.0, "Intact QFRONT wall must block WASD")

        # Real player command: cast Reversal Red (skill_key="2")
        gojo.anchor = (-12.6, -22.0)
        gojo.base_y = 0.0
        bridge.advance(1.0 / 60.0)
        claimed_before = int(game._destruction_claimed.sum())
        res = bridge.apply_command({
            "type": "player_control",
            "actor_id": gojo.identifier,
            "active": True,
            "view": "first_person",
            "yaw": 0.0,
            "pitch": 0.0,
            "skill_key": "2",
        })
        self.assertTrue(res["ok"])
        for _ in range(180):
            bridge.advance(1.0 / 60.0)
        claimed_after = int(game._destruction_claimed.sum())
        self.assertGreater(claimed_after, claimed_before, "Real Red must destroy building voxels")

        # Identify damaged building in unified registry
        damaged_ids = [
            p["bldg_id"] for p in ws.active_parts
            if game._destruction_claimed[p["start"]:p["stop"]].any()
        ]
        self.assertGreater(len(damaged_ids), 0)
        target_bid = damaged_ids[0]
        rec = game.building_registry.get(target_bid)
        self.assertIsNotNone(rec)
        # Count destroyed voxels on target building before leaving tile
        ws.snapshot_active_destruction(game)
        ledger_rec = ws.ledger.get(rec.chunk_key, target_bid)
        self.assertIsNotNone(ledger_rec)
        destroyed_before_leave = len(ledger_rec["destroyed"] | set(ledger_rec["offsets"].keys()))
        self.assertGreater(destroyed_before_leave, 0)

        # Walk WASD through the breach
        gojo.anchor = (-12.6, -22.0)
        gojo.base_y = 0.0
        walk_north(gojo, ticks=75)
        breach_z = gojo.anchor[1]
        self.assertLess(breach_z, -29.5, f"WASD should walk through Red breach, got z={breach_z:.2f}")

        # Counterexample 2: Intact neighboring section/building still blocks WASD
        gojo.anchor = (30.0, 56.0)
        gojo.base_y = 0.0
        # Walk south (+Z, yaw=pi) toward intact building at (30.0, 64.2)
        for _ in range(45):
            bridge.apply_command({
                "type": "player_control",
                "actor_id": gojo.identifier,
                "active": True,
                "view": "first_person",
                "yaw": math.pi,
                "pitch": 0.0,
                "forward": 1.0,
            })
            bridge.advance(1.0 / 60.0)
        self.assertLess(gojo.anchor[1], 62.5, "Intact neighbor building must still block WASD")

        # Cross-tile persistence via REAL player running (no anchor teleport!):
        # Start on open scramble crossing (0, 0), sprint east-southeast along open avenue until >=80m swap triggers,
        # then turn around and sprint back via real player_control inputs to trigger return swap.
        swaps_before = ws.swap_count
        gojo.anchor = (0.0, 0.0)
        gojo.base_y = 0.0
        # Sprint south (+Z, yaw=pi) along open Shibuya crossing / Meiji-dori until pool swaps (>=80m)
        for _ in range(420):
            bridge.apply_command({
                "type": "player_control",
                "actor_id": gojo.identifier,
                "active": True,
                "view": "first_person",
                "yaw": math.pi * 0.5,
                "pitch": 0.0,
                "forward": 1.0,
                "sprint": True,
            })
            bridge.advance(1.0 / 60.0)
            if ws.swap_count > swaps_before:
                break
        self.assertGreater(
            ws.swap_count,
            swaps_before,
            f"Real sprinting >=80m must trigger chunk swap (reached {gojo.anchor})",
        )

        # Turn around and sprint north (yaw=0) back toward QFRONT until return swap triggers
        swaps_mid = ws.swap_count
        for _ in range(480):
            bridge.apply_command({
                "type": "player_control",
                "actor_id": gojo.identifier,
                "active": True,
                "view": "first_person",
                "yaw": -math.pi * 0.5,
                "pitch": 0.0,
                "forward": 1.0,
                "sprint": True,
            })
            bridge.advance(1.0 / 60.0)
            if ws.swap_count > swaps_mid:
                break
        self.assertGreater(
            ws.swap_count,
            swaps_mid,
            f"Real sprinting back must trigger return chunk swap (reached {gojo.anchor})",
        )

        # Verify building did NOT regrow back to intact and WASD STILL passes through the breach!
        rec_after = game.building_registry.get(target_bid)
        self.assertIsNotNone(rec_after)
        self.assertTrue(rec_after.damaged)
        s_a, e_a = rec_after.slot_start, rec_after.slot_stop
        affected_after = int((~game.rasterizer.active[s_a:e_a] | np.any(game.rasterizer.offsets[s_a:e_a] != 0, axis=1)).sum())
        self.assertGreaterEqual(affected_after, destroyed_before_leave)

        gojo.anchor = (-12.6, -22.0)
        gojo.base_y = 0.0
        walk_north(gojo, ticks=75)
        self.assertLess(
            gojo.anchor[1],
            -29.5,
            f"Breach must remain traversable after cross-tile return, got z={gojo.anchor[1]:.2f}",
        )

    def test_04_real_malevolent_shrine_damages_inside_and_spares_outside_domain(self):
        bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
        self.addCleanup(bridge.close)
        game = bridge.game
        ws = bridge._ward_streamer
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo = bridge._duelist("gojo_satoru")
        sukuna.anchor = (0.0, 0.0)
        gojo.anchor = (18.0, 0.0)
        sukuna.base_y = gojo.base_y = 0.0

        # Real player command: cast Malevolent Shrine
        res = bridge.apply_command({
            "type": "cast_skill",
            "actor_id": sukuna.identifier,
            "skill": "malevolent_shrine",
        })
        self.assertTrue(res["ok"])
        for _ in range(210):
            bridge.advance(1.0 / 60.0)

        dom = next(
            (d for d in game.domain_manager.active.values() if d.spec.domain_id == "malevolent_shrine"),
            None,
        )
        self.assertIsNotNone(dom, "Malevolent Shrine must be active")
        radius = float(getattr(dom, "radius", getattr(dom.spec, "radius", 200.0)))
        cx, cz = float(dom.center[0]), float(dom.center[2])

        # Verify buildings inside domain took real voxel loss
        inside_claimed = 0
        outside_claimed = 0
        outside_checked = 0
        pos = game.rasterizer.positions
        ws.snapshot_active_destruction(game)
        n_env = sw.ENV_POOL_CAPACITY
        claimed = game._destruction_claimed[:n_env] | (game._destructible_env_mask[:n_env] & ~game.rasterizer.active[:n_env]) | game.slash_system.claimed[:n_env]
        for p in ws.active_parts:
            s, e = p["start"], p["stop"]
            pts = pos[s:e]
            dists = np.hypot(pts[:, 0] - cx, pts[:, 2] - cz)
            if float(dists.max()) < radius - 5.0:
                inside_claimed += int(claimed[s:e].sum())
            elif float(dists.min()) > radius + 12.0:
                outside_checked += 1
                outside_claimed += int(claimed[s:e].sum())

        self.assertGreater(inside_claimed, 0, "Malevolent Shrine must destroy voxels inside domain")
        self.assertGreater(outside_checked, 0, "Test requires active buildings outside domain radius")
        self.assertEqual(outside_claimed, 0, "Buildings outside Malevolent Shrine radius must not be damaged")



    def test_05_counterexample_no_fittable_tiny_building_skipped_when_slots_remain(self):
        bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
        self.addCleanup(bridge.close)
        ws = bridge._ward_streamer
        rem = sw.ENV_POOL_CAPACITY - ws.used_voxels
        sx, sz = ws.active_center
        active_ids = {p["bldg_id"] for p in ws.active_parts}
        fittable_skipped = [
            (bm.bldg_id, len(bp))
            for bm, bp, *_ in ws.pack.nearby_buildings(ws.active_battle_keys, sx, sz)
            if bm.bldg_id not in active_ids and len(bp) <= rem
        ]
        self.assertEqual(
            fittable_skipped,
            [],
            f"No fittable tiny building may be skipped when {rem} slots remain: {fittable_skipped[:5]}",
        )

    def test_06_counterexample_shrine_at_100_100_mounts_202_136_inside_200m_domain(self):
        bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
        self.addCleanup(bridge.close)
        ws = bridge._ward_streamer
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo.anchor = (0.0, 12.0)
        sukuna.anchor = (100.0, 100.0)
        gojo.base_y = sukuna.base_y = 0.0
        bridge.apply_command({
            "type": "player_control",
            "actor_id": gojo.identifier,
            "active": True,
            "view": "first_person",
            "yaw": 0.0,
            "pitch": 0.0,
        })
        res = bridge.apply_command({
            "type": "cast_skill",
            "actor_id": sukuna.identifier,
            "skill": "malevolent_shrine",
        })
        self.assertTrue(res["ok"])
        for _ in range(15):
            bridge.advance(1.0 / 60.0)
        target_id = "bldg_f4c64d6a-f461-403e-a639-85a3cb160f55"
        rec = bridge.game.building_registry.get(target_id)
        self.assertIsNotNone(rec)
        self.assertEqual(
            rec.tier,
            BuildingTier.DESTRUCTIBLE_ENTITY,
            f"Building {target_id} at (201.5, 136.1) is 107.7m from Shrine (100,100) and must be mounted",
        )
        self.assertTrue(any(p["bldg_id"] == target_id for p in ws.active_parts))
        self.assertLessEqual(ws.used_voxels, sw.ENV_POOL_CAPACITY)

    def test_07_counterexample_demoted_building_clears_slot_owner_immediately(self):
        from city_building_registry import CityBuildingRegistry
        reg = CityBuildingRegistry("shibuya_ward_2025")
        reg.register_destructible(
            "b_demote_test",
            chunk_key="0,0",
            cx=10.0, cz=10.0, half_w=5.0, half_d=5.0, height=10.0,
            slot_start=100, slot_stop=150,
        )
        self.assertEqual(reg.owner_of_slot(120).bldg_id, "b_demote_test")
        self.assertEqual(reg.can_take_damage("b_demote_test"), (True, NonDestructibleReason.NONE))

        reg.register_display_only(
            "b_demote_test",
            chunk_key="0,0",
            cx=10.0, cz=10.0, half_w=5.0, half_d=5.0, height=10.0,
            reason=NonDestructibleReason.DISPLAY_ONLY_FAR,
        )
        self.assertEqual(reg.can_take_damage("b_demote_test"), (False, NonDestructibleReason.DISPLAY_ONLY_FAR))
        self.assertIsNone(
            reg.owner_of_slot(120),
            "Demoted display_only building must never still be returned by owner_of_slot",
        )



    def test_08_counterexample_distant_shrine_preserves_player_walls_through_open_active_end(self):
        bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
        self.addCleanup(bridge.close)
        g = bridge.game
        ws = bridge._ward_streamer
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo.anchor = (0.0, 12.0)
        sukuna.anchor = (-330.0, 0.0)
        gojo.base_y = sukuna.base_y = 0.0
        bridge.apply_command({
            "type": "player_control",
            "actor_id": gojo.identifier,
            "active": True,
            "view": "first_person",
            "yaw": 0.0,
            "pitch": 0.0,
        })
        bridge.advance(1.0 / 60.0)

        # Sample pre-domain intact colliding buildings outside (-330, 0) 200m domain
        all_samples = []
        near_samples = []
        for part in ws.active_parts:
            rec = g.building_registry.get(part["bldg_id"])
            if rec is None:
                continue
            d_shrine = math.hypot(rec.cx - (-330.0), rec.cz - 0.0)
            d_gojo = math.hypot(rec.cx - 0.0, rec.cz - 12.0)
            if d_shrine > 205.0 and g.collision.blocked(rec.cx, rec.cz):
                all_samples.append((rec.bldg_id, rec.cx, rec.cz, d_gojo))
                if d_gojo <= 160.0:
                    near_samples.append((rec.bldg_id, rec.cx, rec.cz, d_gojo))
        self.assertGreater(len(near_samples), 20)
        self.assertGreater(len(all_samples), 50)

        # Phase 1: Open distant Shrine at (-330, 0)
        res = bridge.apply_command({
            "type": "cast_skill",
            "actor_id": sukuna.identifier,
            "skill": "malevolent_shrine",
        })
        self.assertTrue(res["ok"])
        bridge.advance(1.0 / 60.0)
        lost_open = [s for s in near_samples if not g.collision.blocked(s[1], s[2])]
        self.assertEqual(
            lost_open,
            [],
            f"Opening distant Shrine evicted {len(lost_open)}/{len(near_samples)} intact walls near Gojo",
        )

        # Phase 2: Sustained active domain (30 ticks) — player's nearby walls stay solid AND domain uses remaining budget
        for _ in range(30):
            bridge.advance(1.0 / 60.0)
        lost_active = [s for s in near_samples if not g.collision.blocked(s[1], s[2])]
        self.assertEqual(
            lost_active,
            [],
            f"Active distant Shrine evicted {len(lost_active)}/{len(near_samples)} intact walls near Gojo",
        )
        in_shrine_mounted = [
            p for p in ws.active_parts
            if (r := g.building_registry.get(p["bldg_id"])) is not None
            and math.hypot(r.cx - (-330.0), r.cz - 0.0) <= 200.0
        ]
        self.assertGreater(len(in_shrine_mounted), 0, "Distant Shrine should still use remaining slot budget")

        # Phase 3: End domain cleanly — ALL pre-domain colliding walls must restore collision
        g.domain_manager.active.clear()
        bridge.advance(1.0 / 60.0)
        lost_after_end = [s for s in all_samples if not g.collision.blocked(s[1], s[2])]
        self.assertEqual(
            lost_after_end,
            [],
            f"Ending distant Shrine left {len(lost_after_end)}/{len(all_samples)} walls without collision",
        )



    @patch.object(boss_ai, "step_all", lambda game, dt: game.combat_feel.step_projectiles(game, dt))
    def test_09_tokyo_10km_outer_proxy_promotes_breaks_and_persists_across_revisit(self):
        bridge = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(bridge.close)
        g = bridge.game
        reg = g.building_registry
        promo = bridge._macro_promoter
        self.assertIsNotNone(promo)
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")

        # Approach outer macro proxy building at (774.6, 5.0), hw=24.1 -> west facade around x=750.5
        gojo.anchor = (736.0, 5.0)
        sukuna.anchor = (774.6, 5.0)
        gojo.base_y = sukuna.base_y = 0.0
        bridge.apply_command({
            "type": "player_control",
            "actor_id": gojo.identifier,
            "active": True,
            "view": "first_person",
            "yaw": -math.pi * 0.5,
            "pitch": 0.0,
        })
        bridge.advance(1.0 / 60.0)

        target_id = "macro:774.6:5.0:48.2:40.3:82.6"
        rec = reg.get(target_id)
        self.assertIsNotNone(rec)
        self.assertEqual(rec.tier, BuildingTier.DESTRUCTIBLE_ENTITY)
        self.assertTrue(promo.is_promoted(target_id))
        self.assertGreater(rec.slot_count, 0)
        self.assertLessEqual(promo.used_slots, promo.capacity)

        # Intact promoted outer wall blocks WASD walking east (+X, yaw=pi/2)
        for _ in range(40):
            bridge.apply_command({
                "type": "player_control",
                "actor_id": gojo.identifier,
                "active": True,
                "view": "first_person",
                "yaw": -math.pi * 0.5,
                "pitch": 0.0,
                "forward": 1.0,
            })
            bridge.advance(1.0 / 60.0)
        self.assertLess(gojo.anchor[0], 752.0, f"Intact promoted outer wall must block WASD (x={gojo.anchor[0]:.2f})")

        # Cast REAL Reversal Red (skill_key="2") at the promoted outer building
        gojo.anchor = (738.0, 5.0)
        gojo.base_y = 0.0
        bridge.advance(1.0 / 60.0)
        s, e = rec.slot_start, rec.slot_stop
        claimed_before = int(g._destruction_claimed[s:e].sum())
        res = bridge.apply_command({
            "type": "player_control",
            "actor_id": gojo.identifier,
            "active": True,
            "view": "first_person",
            "yaw": -math.pi * 0.5,
            "pitch": 0.0,
            "skill_key": "2",
        })
        self.assertTrue(res["ok"])
        for _ in range(180):
            bridge.advance(1.0 / 60.0)
        claimed_after = int(g._destruction_claimed[s:e].sum())
        self.assertGreater(claimed_after, claimed_before, "Real Red must destroy voxels on promoted tokyo_10km outer building")
        promo.snapshot_active_destruction(g)
        lrec = promo.ledger.get(rec.chunk_key, target_id)
        self.assertIsNotNone(lrec)
        affected_before = len(lrec["destroyed"] | set(lrec["offsets"].keys()))
        self.assertGreater(affected_before, 0)

        # Helper: press real W (forward=1) facing east (+X, yaw=-pi/2)
        def walk_east(start_x: float, start_z: float, ticks: int = 75) -> float:
            gojo.anchor = (start_x, start_z)
            gojo.base_y = 0.0
            bridge.advance(1.0 / 60.0)
            for _ in range(ticks):
                bridge.apply_command({
                    "type": "player_control",
                    "actor_id": gojo.identifier,
                    "active": True,
                    "view": "first_person",
                    "yaw": -math.pi * 0.5,
                    "pitch": 0.0,
                    "forward": 1.0,
                })
                bridge.advance(1.0 / 60.0)
            return float(gojo.anchor[0])

        # After 1 real Red, WASD walks right through the west wall breach (west face ~750.5 -> interior >753.0)
        x_after_breach = walk_east(742.0, 5.0, ticks=75)
        self.assertGreater(
            x_after_breach, 753.0,
            f"Player must walk through breached outer proxy wall after Red (got x={x_after_breach:.2f})",
        )

        # Intact neighbor wall segment along same west facade (z=21.0, 16m north of breach) STILL blocks WASD
        x_neighbor_wall = walk_east(742.0, 21.0, ticks=55)
        self.assertLess(
            x_neighbor_wall, 751.0,
            f"Intact neighbor wall segment must still block WASD (got x={x_neighbor_wall:.2f})",
        )

        # Leave >140m away so the outer building truly unloads from the 4,096-slot promotion pool
        gojo.anchor = (560.0, 5.0)
        bridge.advance(1.0 / 60.0)
        self.assertFalse(promo.is_promoted(target_id), "Leaving >95m must unload outer building from promo pool")

        # Return to (742.0, 5.0) -> re-promotes with exact prior damage restored (never heals!)
        gojo.anchor = (742.0, 5.0)
        bridge.advance(1.0 / 60.0)
        self.assertTrue(promo.is_promoted(target_id))
        rec_back = reg.get(target_id)
        self.assertEqual(rec_back.tier, BuildingTier.DESTRUCTIBLE_ENTITY)
        self.assertTrue(rec_back.damaged)
        s2, e2 = rec_back.slot_start, rec_back.slot_stop
        affected_back = int((~g.rasterizer.active[s2:e2] | np.any(g.rasterizer.offsets[s2:e2] != 0, axis=1)).sum())
        self.assertGreaterEqual(affected_back, affected_before)

        # After unload & revisit, breach MUST remain walkable and intact neighbor wall MUST still block
        x_revisit_breach = walk_east(742.0, 5.0, ticks=75)
        self.assertGreater(
            x_revisit_breach, 753.0,
            f"Breach must stay walkable after unload & revisit (got x={x_revisit_breach:.2f})",
        )
        x_revisit_neighbor = walk_east(742.0, 21.0, ticks=55)
        self.assertLess(
            x_revisit_neighbor, 751.0,
            f"Intact neighbor wall must still block after unload & revisit (got x={x_revisit_neighbor:.2f})",
        )

    @patch.object(boss_ai, "step_all", lambda game, dt: game.combat_feel.step_projectiles(game, dt))
    def test_10_shibuya_true_building_unload_and_revisit_preserves_breach(self):
        bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
        self.addCleanup(bridge.close)
        g = bridge.game
        ws = bridge._ward_streamer
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo.anchor = (-12.6, -22.0)
        sukuna.anchor = (-12.6, -42.0)
        gojo.base_y = sukuna.base_y = 0.0

        # Cast real Red on QFRONT
        res = bridge.apply_command({
            "type": "player_control",
            "actor_id": gojo.identifier,
            "active": True,
            "view": "first_person",
            "yaw": 0.0,
            "pitch": 0.0,
            "skill_key": "2",
        })
        self.assertTrue(res["ok"])
        for _ in range(180):
            bridge.advance(1.0 / 60.0)
        damaged_ids = [
            p["bldg_id"] for p in ws.active_parts
            if g._destruction_claimed[p["start"]:p["stop"]].any()
        ]
        self.assertGreater(len(damaged_ids), 0)
        target_bid = damaged_ids[0]
        rec = g.building_registry.get(target_bid)
        ws.snapshot_active_destruction(g)
        lrec_q = ws.ledger.get(rec.chunk_key, target_bid)
        affected_before = len(lrec_q["destroyed"] | set(lrec_q["offsets"].keys()))
        self.assertGreater(affected_before, 0)

        # Move both duelists far enough (>700m, multiple 256m chunks away) that QFRONT is unoccupied and TRULY UNLOADS!
        gojo.anchor = (760.0, 0.0)
        sukuna.anchor = (760.0, -20.0)
        bridge.advance(1.0 / 60.0)
        self.assertFalse(
            any(p["bldg_id"] == target_bid for p in ws.active_parts),
            "QFRONT must truly unload from active_parts when player is >700m away",
        )
        self.assertIsNone(g.building_registry.get(target_bid))

        # Return to QFRONT -> remounts with breach preserved and WASD passes through!
        gojo.anchor = (-12.6, -22.0)
        gojo.base_y = 0.0
        bridge.advance(1.0 / 60.0)
        rec_back = g.building_registry.get(target_bid)
        self.assertIsNotNone(rec_back)
        self.assertEqual(rec_back.tier, BuildingTier.DESTRUCTIBLE_ENTITY)
        self.assertTrue(rec_back.damaged)
        s2, e2 = rec_back.slot_start, rec_back.slot_stop
        affected_after = int((~g.rasterizer.active[s2:e2] | np.any(g.rasterizer.offsets[s2:e2] != 0, axis=1)).sum())
        self.assertGreaterEqual(affected_after, affected_before)
        for _ in range(75):
            bridge.apply_command({
                "type": "player_control",
                "actor_id": gojo.identifier,
                "active": True,
                "view": "first_person",
                "yaw": 0.0,
                "pitch": 0.0,
                "forward": 1.0,
            })
            bridge.advance(1.0 / 60.0)
        self.assertLess(gojo.anchor[1], -29.5, "Breach must stay walkable after true building unload & revisit")


    @patch.object(boss_ai, "step_all", lambda game, dt: game.combat_feel.step_projectiles(game, dt))
    def test_11_tokyo_10km_repeated_promote_unload_no_spatial_index_leak(self):
        bridge = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(bridge.close)
        g = bridge.game
        promo = bridge._macro_promoter
        self.assertIsNotNone(promo)
        gojo = bridge._duelist("gojo_satoru")
        s, e = promo.base, promo.base + promo.capacity

        def index_counts():
            cells = g.slash_system.environment_cells
            total = 0
            pool = 0
            for bucket in cells.values():
                total += len(bucket)
                for idx in bucket:
                    if s <= idx < e:
                        pool += 1
            return total, pool

        baseline_a = None
        baseline_b = None
        baseline_zero = None
        for cycle in range(10):
            # Stop A: (736.0, 5.0) -> promotes macro:774.6:5.0
            gojo.anchor = (736.0, 5.0)
            gojo.base_y = 0.0
            bridge.advance(1.0 / 60.0)
            self.assertTrue(promo.is_promoted("macro:774.6:5.0:48.2:40.3:82.6"))
            self.assertGreater(promo.used_slots, 0)
            tot_a, pool_a = index_counts()
            self.assertEqual(
                pool_a, promo.used_slots,
                f"Cycle {cycle} A: pool index ({pool_a}) != used_slots ({promo.used_slots})",
            )
            if baseline_a is None:
                baseline_a = tot_a
            else:
                self.assertEqual(tot_a, baseline_a, f"Cycle {cycle} A: index grew ({tot_a} vs {baseline_a})")

            # Stop B: (560.0, 5.0) -> unloads macro:774.6:5.0, swaps to different outer buildings
            gojo.anchor = (560.0, 5.0)
            gojo.base_y = 0.0
            bridge.advance(1.0 / 60.0)
            self.assertFalse(promo.is_promoted("macro:774.6:5.0:48.2:40.3:82.6"))
            tot_b, pool_b = index_counts()
            self.assertEqual(
                pool_b, promo.used_slots,
                f"Cycle {cycle} B: pool index ({pool_b}) != used_slots ({promo.used_slots})",
            )
            if baseline_b is None:
                baseline_b = tot_b
            else:
                self.assertEqual(tot_b, baseline_b, f"Cycle {cycle} B: index grew ({tot_b} vs {baseline_b})")

            # Stop C: (0.0, 0.0) -> central authored district, 0 outer macro proxies promoted
            gojo.anchor = (0.0, 0.0)
            gojo.base_y = 0.0
            bridge.advance(1.0 / 60.0)
            self.assertEqual(promo.used_slots, 0)
            tot_z, pool_z = index_counts()
            self.assertEqual(pool_z, 0, f"Cycle {cycle} C: leaked {pool_z} pool entries when unloaded")
            if baseline_zero is None:
                baseline_zero = tot_z
            else:
                self.assertEqual(tot_z, baseline_zero, f"Cycle {cycle} C: index grew ({tot_z} vs {baseline_zero})")

    @patch.object(boss_ai, "step_all", lambda game, dt: game.combat_feel.step_projectiles(game, dt))
    def test_12_shibuya_distant_shrine_proxy_footprint_no_road_air_walls(self):
        bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
        self.addCleanup(bridge.close)
        g = bridge.game
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo.anchor = (0.0, 12.0)
        sukuna.anchor = (-330.0, 0.0)
        gojo.base_y = sukuna.base_y = 0.0
        bridge.apply_command({
            "type": "player_control",
            "actor_id": gojo.identifier,
            "active": True,
            "view": "first_person",
            "yaw": 0.0,
            "pitch": 0.0,
        })
        bridge.advance(1.0 / 60.0)

        # Open distant Malevolent Shrine at (-330, 0) while Gojo stays at (0, 12)
        res = bridge.apply_command({
            "type": "cast_skill",
            "actor_id": sukuna.identifier,
            "skill": "malevolent_shrine",
        })
        self.assertTrue(res.get("ok"), res)
        bridge.advance(1.0 / 60.0)

        # Check every COLLISION_PROXY with a polygon footprint:
        # points that fall inside its coarse AABB but OUTSIDE its actual building footprint
        # (the exact road corners where coarse AABB proxies created air walls) must NOT be blocked!
        from world_game import _point_in_or_near_polygon, PLAYER_RADIUS
        proxy_boxes = [c for c in g.collision.colliders if getattr(c, "footprint", None) is not None]
        self.assertGreater(len(proxy_boxes), 0)
        aabb_corner_road_pts = []
        for c in proxy_boxes:
            for sx in (-1.0, 1.0):
                for sz in (-1.0, 1.0):
                    px = c.x + sx * max(0.0, c.half_width - 0.5)
                    pz = c.z + sz * max(0.0, c.half_depth - 0.5)
                    if not any(
                        _point_in_or_near_polygon(other.footprint, px, pz, PLAYER_RADIUS)
                        for other in proxy_boxes
                        if abs(px - other.x) <= other.half_width + PLAYER_RADIUS
                        and abs(pz - other.z) <= other.half_depth + PLAYER_RADIUS
                    ) and not g.collision.vector_buildings.blocked(px, 0.0, pz):
                        aabb_corner_road_pts.append((px, pz))
        self.assertGreater(len(aabb_corner_road_pts), 10, "Expected rotated/L-shaped proxies with AABB road corners")
        air_walls = [pt for pt in aabb_corner_road_pts if g.collision.blocked_3d(pt[0], 0.0, pt[1])]
        self.assertEqual(
            len(air_walls), 0,
            f"Polygon COLLISION_PROXY still created {len(air_walls)} air walls at AABB road corners: {air_walls[:5]}",
        )
        # Rooftop support above those exact AABB road corners (excluding real voxel roofs of neighboring
        # DESTRUCTIBLE_ENTITY buildings) must ALSO be 0.0 — no fake hovering rooftops from COLLISION_PROXY!
        vb = g.collision.vector_buildings
        fake_roofs = []
        for px, pz in aabb_corner_road_pts:
            # Check if any non-voxel COLLISION_PROXY claims a rooftop here
            for c in proxy_boxes:
                if abs(px - c.x) <= c.half_width + 0.35 and abs(pz - c.z) <= c.half_depth + 0.35:
                    # Query rooftop_height with only this proxy active via WorldCollision logic
                    h = float(getattr(c, "height", 0.0))
                    if h >= 4.0 and _point_in_or_near_polygon(c.footprint, px, pz, 0.35):
                        fake_roofs.append(((px, pz), h))
        self.assertEqual(len(fake_roofs), 0, f"Polygon COLLISION_PROXY reported fake rooftops: {fake_roofs[:5]}")
        # Also verify WorldCollision.rooftop_height directly on open-sky AABB road corners (not under any voxel roof)
        open_sky_corners = [
            pt for pt in aabb_corner_road_pts
            if not any(
                vb.owns(bc) and vb.roof_height(bc, pt[0], 80.0, pt[1]) > 0.0
                for bc in g.collision._base_colliders
            )
        ]
        self.assertGreater(len(open_sky_corners), 10)
        hovering_roofs = [
            (pt, g.collision.rooftop_height(pt[0], pt[1], 80.0))
            for pt in open_sky_corners
            if g.collision.rooftop_height(pt[0], pt[1], 80.0) > 0.0
        ]
        self.assertEqual(
            len(hovering_roofs), 0,
            f"WorldCollision.rooftop_height reported {len(hovering_roofs)} fake rooftops over open-sky roads: {hovering_roofs[:5]}",
        )

        # Verify COLLISION_PROXY buildings themselves are still solid at their interior centers
        solid_proxies = sum(1 for c in proxy_boxes[:20] if g.collision.blocked_3d(c.x, 0.0, c.z))
        self.assertGreater(solid_proxies, 0, "COLLISION_PROXY interiors must remain solid")

    @patch.object(boss_ai, "step_all", lambda game, dt: game.combat_feel.step_projectiles(game, dt))
    def test_13_tokyo_10km_promoted_payload_hides_old_shell_and_demoted_breach_stays_open(self):
        bridge = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(bridge.close)
        g = bridge.game
        promo = bridge._macro_promoter
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo.anchor = (738.0, 5.0)
        sukuna.anchor = (774.6, 5.0)
        gojo.base_y = sukuna.base_y = 0.0
        bridge.advance(1.0 / 60.0)

        target_id = "macro:774.6:5.0:48.2:40.3:82.6"
        self.assertTrue(promo.is_promoted(target_id))
        upd = bridge._consume_macro_update()
        self.assertIn("macro_promoted", upd)
        self.assertIn(target_id, upd["macro_promoted"])

        # Cast real Red to breach the west wall of macro:774.6:5.0
        res = bridge.apply_command({
            "type": "player_control",
            "actor_id": gojo.identifier,
            "active": True,
            "view": "first_person",
            "yaw": -math.pi * 0.5,
            "pitch": 0.0,
            "skill_key": "2",
        })
        self.assertTrue(res["ok"])
        for _ in range(180):
            bridge.advance(1.0 / 60.0)

        # Demote macro:774.6:5.0 by moving >95m away
        gojo.anchor = (560.0, 5.0)
        bridge.advance(1.0 / 60.0)
        self.assertFalse(promo.is_promoted(target_id))
        upd_after = bridge._consume_macro_update()
        self.assertIn("macro_promoted", upd_after)
        self.assertIn("macro_damaged", upd_after)
        # Frontend must NOT redraw the intact old shell: either hidden (demolished) or marked in macro_damaged
        self.assertTrue(
            target_id in upd_after["macro_promoted"] or target_id in upd_after["macro_damaged"],
            f"Demoted damaged building must stay hidden or in macro_damaged (got promoted={upd_after['macro_promoted']}, damaged={list(upd_after['macro_damaged'].keys())})",
        )

        # Even while demoted to COLLISION_PROXY, walking through the breach AND several meters deeper
        # into the hollow interior MUST NOT be re-blocked, while intact neighbor wall at z=21.0 stays solid!
        for probe_x in (751.0, 758.0, 765.0):
            self.assertFalse(
                g.collision.blocked_3d(probe_x, 0.0, 5.0, swept_move=True),
                f"Demoted breached outer building re-blocked at x={probe_x} inside breach/interior",
            )
        self.assertNotIn(target_id, promo.demolished_ids, "Single Red breach must not demolish entire building")
        self.assertTrue(
            g.collision.blocked_3d(751.0, 0.0, 21.0, swept_move=True),
            "Intact neighbor wall of demoted breached outer building must remain solid",
        )

    @patch.object(boss_ai, "step_all", lambda game, dt: (game.combat_feel.step_projectiles(game, dt), game.domain_manager.update(game, dt)))
    def test_14_tokyo_10km_promoted_building_damaged_by_malevolent_shrine(self):
        bridge = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(bridge.close)
        g = bridge.game
        promo = bridge._macro_promoter
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        # Move both near macro:774.6:5.0 so it promotes into the 4,096-slot pool
        gojo.anchor = (736.0, 5.0)
        sukuna.anchor = (745.0, 5.0)
        gojo.base_y = sukuna.base_y = 0.0
        bridge.advance(1.0 / 60.0)

        target_id = "macro:774.6:5.0:48.2:40.3:82.6"
        self.assertTrue(promo.is_promoted(target_id))
        rec = g.building_registry.get(target_id)
        self.assertIsNotNone(rec)
        s, e = rec.slot_start, rec.slot_stop
        self.assertEqual(int(g._destruction_claimed[s:e].sum()), 0)

        # Open real Malevolent Shrine via player command WITHOUT any manual _shrine_index refresh
        res = bridge.apply_command({
            "type": "player_control",
            "actor_id": sukuna.identifier,
            "active": True,
            "view": "first_person",
            "yaw": -math.pi * 0.5,
            "pitch": 0.0,
            "skill_key": "5",
        })
        self.assertTrue(res.get("ok"), res)
        for _ in range(210):
            bridge.advance(1.0 / 60.0)
        dom = next((d for d in g.domain_manager.active.values() if d.spec.domain_id == "malevolent_shrine"), None)
        self.assertIsNotNone(dom, "Malevolent Shrine must be active")

        claimed = int(g._destruction_claimed[s:e].sum())
        damaged = int((g._destruction_damage[s:e] > 0).sum())
        self.assertGreater(
            claimed + damaged, 0,
            f"Malevolent Shrine must damage promoted tokyo_10km building without manual reindex (claimed={claimed}, damaged={damaged})",
        )
        # Step enough ticks for Shrine to demolish the building, then back away >95m:
        # demolished building MUST NOT resurrect collision, fake rooftop, or intact frontend shell!
        promo.snapshot_active_destruction(g)
        if promo.ledger.damaged_ratio(rec.chunk_key, target_id) < 0.35:
            for _ in range(180):
                bridge.advance(1.0 / 60.0)
            promo.snapshot_active_destruction(g)
        self.assertIn(target_id, promo.demolished_ids, "Shrine-demolished building must be marked demolished")
        gojo.anchor = (560.0, 5.0)
        sukuna.anchor = (560.0, 5.0)
        bridge.advance(1.0 / 60.0)
        self.assertFalse(promo.is_promoted(target_id))
        upd_far = bridge._consume_macro_update()
        self.assertIn(target_id, upd_far.get("macro_promoted", []), "Demolished building must stay hidden in frontend after backing away")
        self.assertFalse(g.collision.blocked_3d(774.6, 0.0, 5.0, swept_move=True), "Demolished building must not regain center collision")
        self.assertFalse(g.collision.blocked_3d(751.0, 0.0, 21.0, swept_move=True), "Demolished building must not regain wall collision")
        self.assertEqual(g.collision.rooftop_height(774.6, 5.0, 82.6), 0.0, "Demolished building must not leave fake rooftop")

    @patch.object(boss_ai, "step_all", lambda game, dt: game.combat_feel.step_projectiles(game, dt))
    def test_15_docomo_podium_and_tower_distinct_ids_and_independent_lifecycle(self):
        bridge = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(bridge.close)
        g = bridge.game
        promo = bridge._macro_promoter
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")

        podium_id = "macro:140.0:-2520.0:52.0:52.0:185.0"
        tower_id = "macro:140.0:-2520.0:26.0:26.0:240.0"

        # Approach NTT Docomo (140, -2520)
        gojo.anchor = (100.0, -2520.0)
        sukuna.anchor = (100.0, -2560.0)
        gojo.base_y = sukuna.base_y = 0.0
        bridge.advance(1.0 / 60.0)

        podium_rec = g.building_registry.get(podium_id)
        tower_rec = g.building_registry.get(tower_id)
        self.assertIsNotNone(podium_rec, f"Docomo podium {podium_id} missing from registry")
        self.assertIsNotNone(tower_rec, f"Docomo tower {tower_id} missing from registry")
        self.assertNotEqual(podium_rec.bldg_id, tower_rec.bldg_id)
        self.assertAlmostEqual(podium_rec.half_w, 26.0, places=1)
        self.assertAlmostEqual(podium_rec.height, 185.0, places=1)
        self.assertAlmostEqual(tower_rec.half_w, 13.0, places=1)
        self.assertAlmostEqual(tower_rec.height, 240.0, places=1)
        self.assertTrue(promo.is_promoted(podium_id))
        self.assertTrue(promo.is_promoted(tower_id))

        # Cast real Red at elevated height (y=205m, above 185m podium) to hit ONLY the narrow tower
        gojo.anchor = (112.0, -2520.0)
        sukuna.anchor = (140.0, -2520.0)
        gojo.base_y = 205.0
        sukuna.base_y = 205.0
        gojo.vy = 0.0
        bridge.advance(1.0 / 60.0)
        res = bridge.apply_command({
            "type": "player_control",
            "actor_id": gojo.identifier,
            "active": True,
            "view": "first_person",
            "yaw": -math.pi * 0.5,
            "pitch": 0.0,
            "skill_key": "2",
        })
        self.assertTrue(res.get("ok"), res)
        for _ in range(180):
            gojo.base_y = 205.0
            gojo.vy = 0.0
            bridge.advance(1.0 / 60.0)
        promo.snapshot_active_destruction(g)

        tower_ratio = promo.ledger.damaged_ratio("macro", tower_id)
        podium_ratio = promo.ledger.damaged_ratio("macro", podium_id)
        self.assertGreater(tower_ratio, 0.0, "Real Red aimed at upper tower must damage Docomo tower")
        self.assertEqual(podium_ratio, 0.0, f"Damaging only Docomo tower must not damage podium (got {podium_ratio})")
        # Podium outer wall at ground level must still block (neither vanished nor turned into ghost)
        self.assertTrue(
            g.collision.blocked_3d(115.0, 0.0, -2520.0, swept_move=True),
            "Intact Docomo podium outer wall must remain solid when only tower is damaged",
        )

        # Unload both by moving >150m away, then reload: identities and damage states must stay distinct and intact
        gojo.anchor = (-120.0, -2520.0)
        gojo.base_y = 0.0
        bridge.advance(1.0 / 60.0)
        self.assertFalse(promo.is_promoted(podium_id))
        self.assertFalse(promo.is_promoted(tower_id))
        self.assertTrue(
            g.collision.blocked_3d(115.0, 0.0, -2520.0, swept_move=True),
            "Demoted intact Docomo podium must remain solid",
        )
        upd_far = bridge._consume_macro_update()
        self.assertNotIn(podium_id, upd_far.get("macro_promoted", []))
        self.assertNotIn(podium_id, upd_far.get("macro_damaged", {}))

        # Reload near Docomo
        gojo.anchor = (100.0, -2520.0)
        gojo.base_y = 0.0
        bridge.advance(1.0 / 60.0)
        self.assertTrue(promo.is_promoted(podium_id))
        self.assertTrue(promo.is_promoted(tower_id))
        self.assertGreater(promo.ledger.damaged_ratio("macro", tower_id), 0.0)
        self.assertEqual(promo.ledger.damaged_ratio("macro", podium_id), 0.0)
        self.assertTrue(g.collision.blocked_3d(115.0, 0.0, -2520.0, swept_move=True))

    @patch.object(boss_ai, "step_all", lambda game, dt: game.combat_feel.step_projectiles(game, dt))
    def test_16_shinjuku_station_and_tocho_stationary_8_frames_no_repack(self):
        bridge = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(bridge.close)
        promo = bridge._macro_promoter
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo.base_y = sukuna.base_y = 0.0

        # 1. Shinjuku Station (-120, -3420): stand still 8 frames -> 0 repacks
        gojo.anchor = (-120.0, -3420.0)
        sukuna.anchor = (-120.0, -3460.0)
        bridge.advance(1.0 / 60.0)
        self.assertGreater(len(promo.promoted), 0)
        swaps_shinjuku = promo.promotion_swaps
        for _ in range(8):
            bridge.advance(1.0 / 60.0)
        self.assertEqual(
            promo.promotion_swaps - swaps_shinjuku,
            0,
            f"Shinjuku Station stationary 8 frames must not repack (delta={promo.promotion_swaps - swaps_shinjuku})",
        )

        # 2. Tokyo Metro Gov (-980, -3480): stand still 8 frames -> 0 repacks
        gojo.anchor = (-980.0, -3480.0)
        sukuna.anchor = (-980.0, -3520.0)
        bridge.advance(1.0 / 60.0)
        self.assertGreater(len(promo.promoted), 0)
        swaps_tocho = promo.promotion_swaps
        for _ in range(8):
            bridge.advance(1.0 / 60.0)
        self.assertEqual(
            promo.promotion_swaps - swaps_tocho,
            0,
            f"Tokyo Metro Gov stationary 8 frames must not repack (delta={promo.promotion_swaps - swaps_tocho})",
        )

        # 3. Moving to a new location still loads normally
        gojo.anchor = (736.0, 5.0)
        bridge.advance(1.0 / 60.0)
        self.assertGreater(promo.promotion_swaps, swaps_tocho)
        self.assertTrue(promo.is_promoted("macro:774.6:5.0:48.2:40.3:82.6"))

    @patch.object(boss_ai, "step_all", lambda game, dt: game.combat_feel.step_projectiles(game, dt))
    def test_17_tokyo_10km_real_red_and_wasd_run_away_far_lod_and_return(self):
        bridge = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(bridge.close)
        g = bridge.game
        promo = bridge._macro_promoter
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")

        target_id = "macro:774.6:5.0:48.2:40.3:82.6"
        gojo.anchor = (738.0, 5.0)
        sukuna.anchor = (774.6, 5.0)
        gojo.base_y = sukuna.base_y = 0.0
        bridge.advance(1.0 / 60.0)
        self.assertTrue(promo.is_promoted(target_id))

        # Step 1: Control — intact west wall (x ~= 750.5) blocks real W
        for _ in range(120):
            bridge.apply_command({
                "type": "player_control",
                "actor_id": gojo.identifier,
                "active": True,
                "view": "first_person",
                "yaw": -math.pi * 0.5,
                "pitch": 0.0,
                "forward": 1,
                "sprint": True,
            })
            bridge.advance(1.0 / 60.0)
        self.assertLess(gojo.anchor[0], 752.0, f"Intact outer wall must block W (got x={gojo.anchor[0]:.2f})")

        # Step 2: Cast real Red to breach the west wall (no manual voxel deletion)
        gojo.anchor = (738.0, 5.0)
        gojo.base_y = 0.0
        res = bridge.apply_command({
            "type": "player_control",
            "actor_id": gojo.identifier,
            "active": True,
            "view": "first_person",
            "yaw": -math.pi * 0.5,
            "pitch": 0.0,
            "skill_key": "2",
        })
        self.assertTrue(res.get("ok"), res)
        for _ in range(180):
            bridge.advance(1.0 / 60.0)

        # Step 3: Near-LOD real W walks all the way through the breach into the interior
        for _ in range(240):
            bridge.apply_command({
                "type": "player_control",
                "actor_id": gojo.identifier,
                "active": True,
                "view": "first_person",
                "yaw": -math.pi * 0.5,
                "pitch": 0.0,
                "forward": 1,
                "sprint": True,
            })
            bridge.advance(1.0 / 60.0)
        self.assertGreaterEqual(
            gojo.anchor[0], 764.0,
            f"Near-LOD real W must walk deep into interior through Red breach (got x={gojo.anchor[0]:.2f})",
        )
        self.assertTrue(
            g.collision.blocked_3d(751.0, 0.0, 21.0, swept_move=True),
            "Near-LOD intact neighbor wall at z=21.0 must remain solid",
        )

        # Step 4: Real WASD+Sprint back out to the street (x <= 738) then sprint south along clear avenue >95m (NO teleport!)
        for _ in range(300):
            bridge.apply_command({
                "type": "player_control",
                "actor_id": gojo.identifier,
                "active": True,
                "view": "first_person",
                "yaw": math.pi * 0.5,
                "pitch": 0.0,
                "forward": 1,
                "sprint": True,
            })
            bridge.advance(1.0 / 60.0)
            if gojo.anchor[0] <= 738.5:
                break
        # Sprint south (+z, yaw=math.pi) along the clear avenue until demoted (>95m from z=25.15 -> z > 125)
        for _ in range(900):
            bridge.apply_command({
                "type": "player_control",
                "actor_id": gojo.identifier,
                "active": True,
                "view": "first_person",
                "yaw": math.pi,
                "pitch": 0.0,
                "forward": 1,
                "sprint": True,
            })
            bridge.advance(1.0 / 60.0)
            if not promo.is_promoted(target_id) and gojo.anchor[1] > 126.0:
                break
        self.assertFalse(
            promo.is_promoted(target_id),
            f"Running away via real WASD must demote target to far-LOD (ended at {gojo.anchor})",
        )
        upd_far = bridge._consume_macro_update()
        self.assertIn(target_id, upd_far.get("macro_damaged", {}), "Far-LOD payload must include breached target in macro_damaged")
        dmg_info = upd_far["macro_damaged"][target_id]
        self.assertTrue(dmg_info.get("openings"), "Far-LOD damaged info must carry breach openings")
        # Intact neighbor wall (z=21.0) must NOT be swallowed by breach openings
        self.assertTrue(
            g.collision.blocked_3d(751.0, 0.0, 21.0, swept_move=True),
            "Far-LOD demoted intact neighbor wall at z=21.0 must remain solid",
        )
        self.assertFalse(
            g.collision.blocked_3d(758.0, 0.0, 5.0, swept_move=True),
            "Far-LOD demoted interior behind breach must stay passable",
        )

        # Step 5: Real WASD+Sprint run north back to z <= 5.5, then east through the SAME breach into interior (NO teleport!)
        for _ in range(900):
            bridge.apply_command({
                "type": "player_control",
                "actor_id": gojo.identifier,
                "active": True,
                "view": "first_person",
                "yaw": 0.0,
                "pitch": 0.0,
                "forward": 1,
                "sprint": True,
            })
            bridge.advance(1.0 / 60.0)
            if gojo.anchor[1] <= 5.5:
                break
        for _ in range(360):
            bridge.apply_command({
                "type": "player_control",
                "actor_id": gojo.identifier,
                "active": True,
                "view": "first_person",
                "yaw": -math.pi * 0.5,
                "pitch": 0.0,
                "forward": 1,
                "sprint": True,
            })
            bridge.advance(1.0 / 60.0)
            if gojo.anchor[0] >= 764.0:
                break
        self.assertTrue(promo.is_promoted(target_id), "Running back via real WASD must re-promote target")
        self.assertGreaterEqual(
            gojo.anchor[0], 764.0,
            f"After real WASD run-away and return, real W must still walk deep into interior (got x={gojo.anchor[0]:.2f})",
        )
        self.assertTrue(
            g.collision.blocked_3d(751.0, 0.0, 21.0, swept_move=True),
            "After revisit, intact neighbor wall at z=21.0 must still block",
        )

    @patch.object(boss_ai, "step_all", lambda game, dt: game.combat_feel.step_projectiles(game, dt))
    def test_18_tokyo_10km_dual_separate_breaches_preserve_middle_intact_wall_in_far_lod(self):
        bridge = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(bridge.close)
        g = bridge.game
        promo = bridge._macro_promoter
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")

        target_id = "macro:774.6:5.0:48.2:40.3:82.6"
        gojo.anchor = (738.0, -11.0)
        sukuna.anchor = (774.6, 5.0)
        gojo.base_y = sukuna.base_y = 0.0
        bridge.advance(1.0 / 60.0)
        self.assertTrue(promo.is_promoted(target_id))

        # Breach 1 (south end of west wall, z=-11.0) via real Red
        res1 = bridge.apply_command({
            "type": "player_control",
            "actor_id": gojo.identifier,
            "active": True,
            "view": "first_person",
            "yaw": -math.pi * 0.5,
            "pitch": 0.0,
            "skill_key": "2",
        })
        self.assertTrue(res1.get("ok"), res1)
        # Wait for Red impact + natural cooldown recovery (no cooldown cheat)
        for _ in range(540):
            bridge.advance(1.0 / 60.0)

        # Breach 2 (north end of west wall, z=21.0) via second real Red
        gojo.anchor = (738.0, 21.0)
        gojo.base_y = 0.0
        res2 = bridge.apply_command({
            "type": "player_control",
            "actor_id": gojo.identifier,
            "active": True,
            "view": "first_person",
            "yaw": -math.pi * 0.5,
            "pitch": 0.0,
            "skill_key": "2",
        })
        self.assertTrue(res2.get("ok"), res2)
        for _ in range(180):
            bridge.advance(1.0 / 60.0)

        # Near-LOD: both breaches passable, middle intact wall (z=5.0) still blocks
        self.assertFalse(g.collision.blocked_3d(752.5, 0.0, -11.0, swept_move=True), "Near-LOD south breach must be open")
        self.assertFalse(g.collision.blocked_3d(752.5, 0.0, 21.0, swept_move=True), "Near-LOD north breach must be open")
        self.assertTrue(g.collision.blocked_3d(751.0, 0.0, 5.0, swept_move=True), "Near-LOD intact wall between two breaches must block")

        # Run away via real WASD+Sprint south along clear avenue to trigger far-LOD demotion
        gojo.anchor = (738.0, 21.0)
        for _ in range(900):
            bridge.apply_command({
                "type": "player_control",
                "actor_id": gojo.identifier,
                "active": True,
                "view": "first_person",
                "yaw": math.pi,
                "pitch": 0.0,
                "forward": 1,
                "sprint": True,
            })
            bridge.advance(1.0 / 60.0)
            if not promo.is_promoted(target_id) and gojo.anchor[1] > 126.0:
                break
        self.assertFalse(promo.is_promoted(target_id), "Target must demote to far-LOD after running away")
        self.assertNotIn(target_id, promo.demolished_ids, "Two localized breaches must not demolish entire building")

        upd_far = bridge._consume_macro_update()
        self.assertIn(target_id, upd_far.get("macro_damaged", {}), "Far-LOD payload must include dual-breached target")
        openings = upd_far["macro_damaged"][target_id].get("openings", [])
        self.assertGreaterEqual(len(openings), 2, "Dual-breach payload must contain separate openings")
        def _in_any_opening(px, pz):
            return any(o[0] <= px <= o[1] and o[2] <= pz <= o[3] for o in openings)
        self.assertTrue(_in_any_opening(752.5, -11.0), "South breach must be represented in far-LOD openings")
        self.assertTrue(_in_any_opening(752.5, 21.0), "North breach must be represented in far-LOD openings")
        self.assertFalse(_in_any_opening(752.5, 5.0), "Middle intact wall between breaches must NOT be inside any opening")

        # Far-LOD collision: both breaches stay open AND middle wall between them still blocks
        self.assertFalse(g.collision.blocked_3d(752.5, 0.0, -11.0, swept_move=True), "Far-LOD south breach must stay passable")
        self.assertFalse(g.collision.blocked_3d(752.5, 0.0, 21.0, swept_move=True), "Far-LOD north breach must stay passable")
        self.assertTrue(g.collision.blocked_3d(751.0, 0.0, 5.0, swept_move=True), "Far-LOD intact middle wall between two breaches must remain solid")

    def test_19_tokyo_10km_unequal_height_dual_openings_collision_matches_per_opening_height(self):
        bridge = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(bridge.close)
        g = bridge.game
        promo = bridge._macro_promoter
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")

        target_id = "macro:774.6:5.0:48.2:40.3:82.6"
        # Stay far from target so it remains in demoted far-LOD proxy state
        gojo.anchor = (560.0, 5.0)
        sukuna.anchor = (560.0, 5.0)
        gojo.base_y = sukuna.base_y = 0.0
        bridge.advance(1.0 / 60.0)
        self.assertFalse(promo.is_promoted(target_id))

        # Inject two unequal-height openings (2.4m short south opening vs 5.2m tall north opening)
        promo._demoted_breaches[target_id] = {
            "openings": [
                (750.5, 754.9, -11.0, -5.0, 2.4),
                (750.5, 754.9, 13.0, 19.0, 5.2),
            ],
            "interior": (755.5, 793.7, -10.15, 20.15, 77.6),
            "breach_top": 5.2,
            "damaged_ratio": 0.14,
        }
        payload = promo.demoted_damaged_payload()
        self.assertIn(target_id, payload)
        heights = sorted(o[4] for o in payload[target_id]["openings"])
        self.assertEqual(heights, [2.4, 5.2], "Payload must preserve each opening's individual height")

        # Short 2.4m opening: passable at y=1.2m, blocked at y=3.5m (intact lintel wall above 2.4m)
        self.assertFalse(g.collision.blocked_3d(752.5, 1.2, -8.0, swept_move=True), "Short 2.4m opening must pass at y=1.2m")
        self.assertTrue(g.collision.blocked_3d(752.5, 3.5, -8.0, swept_move=True), "Intact wall above 2.4m opening must block at y=3.5m")

        # Tall 5.2m opening: passable at y=1.2m and y=3.5m, blocked above 5.2m (y=6.0m)
        self.assertFalse(g.collision.blocked_3d(752.5, 1.2, 16.0, swept_move=True), "Tall 5.2m opening must pass at y=1.2m")
        self.assertFalse(g.collision.blocked_3d(752.5, 3.5, 16.0, swept_move=True), "Tall 5.2m opening must pass at y=3.5m")
        self.assertTrue(g.collision.blocked_3d(752.5, 6.0, 16.0, swept_move=True), "Upper wall above 5.2m opening must block at y=6.0m")

        # Middle intact wall between both openings blocks at both y=1.2m and y=3.5m
        self.assertTrue(g.collision.blocked_3d(752.5, 1.2, 4.0, swept_move=True), "Middle intact wall must block at y=1.2m")
        self.assertTrue(g.collision.blocked_3d(752.5, 3.5, 4.0, swept_move=True), "Middle intact wall must block at y=3.5m")

if __name__ == "__main__":
    unittest.main()
