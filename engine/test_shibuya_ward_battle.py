"""Full Shibuya Ward (13113) 2025 PLATEAU battle map regression suite.

Verifies:
  1. Verifiable 2025 PLATEAU + MLIT N03 coverage, explicit fallback3m flagging, district styles.
  2. N03 ward boundary enforcement (no falling off map) & Scramble core preservation.
  3. Cross-district traversal, chunk unload/reload, velocity look-ahead preloading.
  4. W+Shift wall climb onto a real surveyed building roof & steady roof support.
  5. Local wall breach (Red / erase) collision drop + chunk unload/revisit persistence.
  6. Malevolent Shrine (200m) + full-dust Furnace (200m core vs 300m outer ring) cross-chunk
     destruction & unload/revisit persistence without conflating 200m and 300m radii.
"""
import math
import struct
import unittest

import numpy as np

import sys
from pathlib import Path
_ENG = str(Path(__file__).resolve().parent)
if _ENG not in sys.path:
    sys.path.insert(0, _ENG)
import scene_destruction as sd
import shibuya_ward_battle as ward
import vertical_traversal as traversal
from web_bridge import ArenaBridge, VEC1_MAGIC


class ShibuyaWardBattleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge(ward.SCENE, materials1024=True)
        cls.addClassCleanup(cls.bridge.close)

    def setUp(self):
        self.bridge.reset()

    def test_ward_swap_preserves_exact_moved_mask_and_shrine_cells(self):
        b = self.bridge
        stream = b._ward_streamer
        arrs = stream.build_active_arrays(stream.active_battle_keys, *stream.active_center)
        ids = np.flatnonzero(arrs["solid"][:arrs["used"]])
        tiny = np.nextafter(np.float32(0), np.float32(1))
        arrs["offsets"][ids[:4]] = [(tiny, 0, 0), (0, -tiny, 0), (0, 0, .25), (-0., 0, 0)]
        arrs["active"][ids[3]] = False
        b._apply_ward_arrays(arrs)

        slash = b.game.slash_system
        moved = np.any(arrs["offsets"] != 0, axis=1)
        np.testing.assert_array_equal(slash.claimed[:len(moved)], moved)
        np.testing.assert_array_equal(b.game._destruction_claimed[:len(moved)],
                                      moved | (arrs["solid"] & ~arrs["active"]))
        actual_ids, cells = slash._shrine_index
        np.testing.assert_array_equal(actual_ids, ids)
        expected = np.floor(arrs["pos"][ids] / slash.environment_cell_size).astype(np.int32)
        np.testing.assert_array_equal(cells, expected.T)
        self.assertTrue(cells.flags.c_contiguous)

    def test_pack_coverage_provenance_and_styles(self):
        b = self.bridge
        self.assertEqual(b.scene_id, ward.SCENE)
        self.assertIsNone(b._macro_streamer)
        self.assertIsNotNone(b._ward_streamer)
        full = b.vector_frame(force_full=True, include_actors=False)
        magic, flags, env_n, entries, _, _ = struct.unpack_from("<6I", full)
        self.assertEqual(magic, VEC1_MAGIC)
        self.assertTrue(flags & 1)
        self.assertGreaterEqual(env_n, ward.ENV_POOL_CAPACITY)
        self.assertEqual(entries, env_n)

        state = b.public_state()
        self.assertEqual(state["unit_system"], "metre")
        sw = state["shibuya_ward"]
        self.assertEqual(sw["region"], "shibuya-ward-13113")
        self.assertGreater(sw["ward_area_km2"], 14.5)
        self.assertLess(sw["ward_area_km2"], 16.0)
        cov = sw["coverage"]
        self.assertEqual(cov["total_plateau_buildings"], 41809)
        self.assertEqual(cov["fallback_3m_approximate_heights"], 681)
        self.assertEqual(cov["scramble_core_parts"], 23)
        self.assertGreater(cov["road_polygons"], 10000)
        self.assertGreater(cov["park_polygons"], 300)
        self.assertGreaterEqual(len(sw["featured_landmarks"]), 12)
        styles = cov["style_counts"]
        for key in ("shrine_temple", "station_transit", "park_pavilion", "commercial_retail", "office_highrise", "residential"):
            self.assertGreater(styles.get(key, 0), 0, f"Missing district style {key}")

    def test_n03_ward_boundary_prevents_falling_off_map(self):
        c = self.bridge.game.collision
        # Inside Shibuya Ward: Scramble, Harajuku, Meiji Jingu, Hatagaya
        for pt in ((0.0, 12.0), (185.0, -1304.0), (-234.0, -2277.0), (-2300.0, -1870.0)):
            self.assertTrue(self.bridge._ward_streamer.pack.contains_point(*pt))
        # Well outside Shibuya Ward (e.g. Tokyo Bay / Shinjuku north / Meguro far south)
        for out_pt in ((3500.0, 0.0), (-4500.0, 0.0), (0.0, 3200.0), (0.0, -4500.0)):
            self.assertTrue(c.blocked_3d(out_pt[0], 0.0, out_pt[1]), f"Outside ward point {out_pt} must be blocked")

    def test_cross_district_traversal_lookahead_and_revisit_persistence(self):
        b = self.bridge
        g = b.game
        c = g.collision
        point = (-12.6, 0.6, -29.4)  # QFRONT south-facing wall at Scramble
        self.assertTrue(c.blocked_3d(*point))
        removed = sd.destroy(g, "erase", point, 4.0, strength=2.0, deform_ground=False)
        self.assertGreater(removed, 10)
        self.assertFalse(c.blocked_3d(*point))

        # Predictive velocity look-ahead preloads chunk (1, 0) before crossing x=256m
        _, lookahead_keys = b._ward_streamer.compute_desired_battle_keys(245.0, 12.0, vx=40.0, vz=0.0)
        self.assertIn("2,0", lookahead_keys)

        # Travel 5+ chunks north to Harajuku Station (185, -1304) so chunk (0,0) unloads
        gojo = b._duelist("gojo_satoru")
        gojo._player_controlled = True
        gojo.anchor = (185.0, -1304.0)
        gojo.base_y = 0.0
        b.advance(1 / 60)
        self.assertNotIn("0,0", b._ward_streamer.active_battle_keys)
        self.assertGreaterEqual(len(b._ward_streamer.ledger), 1)

        # Return to Scramble (0, 12): QFRONT hole must STILL be open!
        gojo.anchor = (0.0, 12.0)
        gojo.base_y = 0.0
        b.advance(1 / 60)
        self.assertIn("0,0", b._ward_streamer.active_battle_keys)
        self.assertFalse(g.collision.blocked_3d(*point), "Breached QFRONT wall must NOT heal after chunk reload")

    def test_harajuku_player_crosses_two_chunks_and_revisits_opening(self):
        b = self.bridge
        g = b.game
        actor = b._duelist("gojo_satoru")
        # Controlled fixture only at the start. All subsequent motion is
        # first-person input through the actual player collision path.
        actor._player_controlled = True
        actor.anchor, actor.base_y = (185., -1304.), 0.
        b._sync_ward_streamer()
        stream = b._ward_streamer
        self.assertGreater(len(stream.active_parts), 100)
        for part in stream.active_parts:
            i = part["start"]
            pt = g.rasterizer.positions[i]
            self.assertIn(i, g.slash_system.environment_cells[g.slash_system._environment_cell(pt)])
            self.assertTrue(g.collision.blocked_3d(*pt), part["bldg_id"])
        point = (181.8, 1.8, -1319.4)
        self.assertTrue(g.collision.blocked_3d(*point))
        self.assertGreater(sd.destroy(g, "erase", point, 6., strength=3., deform_ground=False), 0)
        self.assertFalse(g.collision.blocked_3d(*point))
        visited = []
        for sign in (1, -1):
            for _ in range(2100):
                x, z = actor.anchor
                if (sign > 0 and x > 520) or (sign < 0 and x < 186):
                    break
                b.apply_command({"type": "player_control", "actor_id": actor.identifier,
                                 "view": "first_person", "yaw": 0., "pitch": 0., "strafe": sign})
                if abs(actor.anchor[0] - x) < .001:
                    # A real wall must stop us until it has actually been
                    # opened. The entire return leg must need no new edits.
                    self.assertGreater(sign, 0)
                    self.assertGreater(sd.destroy(g, "erase", (x+2, 1., z), 5.5,
                                                  strength=3., deform_ground=False), 0)
                if not visited or visited[-1] != stream.focus_chunk:
                    visited.append(stream.focus_chunk)
            else:
                self.fail("First-person traversal stalled")
        self.assertEqual(visited, [(0,-6), (1,-6), (2,-6), (1,-6), (0,-6)])
        self.assertFalse(g.collision.blocked_3d(*point))
        self.assertGreater(len(stream.ledger), 0)
        old_world = g.world
        b.reset("shibuya_scramble")
        self.assertIsNone(b._ward_streamer)
        self.assertEqual(ward.get_runtime(old_world), (None, None))
        self.assertEqual(b.game.collision.playable_radius, 71)
        self.assertTrue(b.game.collision.boundary_contains(76., 0.))
        self.assertFalse(b.game.collision.boundary_contains(185., -1304.))
        b.reset(ward.SCENE)

    def test_w_shift_climb_real_surveyed_building_roof(self):
        b = self.bridge
        g = b.game
        gojo = b._duelist("gojo_satoru")
        gojo._player_controlled = True
        sukuna = b._duelist("ryomen_sukuna")
        sukuna.anchor = (180.0, -180.0)
        sukuna.ai_cooldown = 1000.0
        gojo.anchor = (-12.6, -24.5)
        gojo.base_y = 0.0
        gojo._air_dash_used = True
        b.apply_command({
            "type": "player_shift", "actor_id": gojo.identifier, "phase": "down",
            "view": "first_person", "yaw": 0.0, "pitch": 0.0,
        })
        for tick in range(420):
            if tick % 3 == 0:
                b.apply_command({
                    "type": "player_control", "actor_id": gojo.identifier,
                    "continuous_walk": True, "shift_held": True, "forward": 1.0,
                    "view": "first_person", "yaw": 0.0, "pitch": 0.0,
                })
            b.advance(1 / 60)
            if gojo.base_y > 44.0 and gojo.anchor[1] < -29.2 and traversal.is_grounded(g, gojo):
                break
        b.apply_command({
            "type": "player_shift", "actor_id": gojo.identifier, "phase": "up",
            "view": "first_person", "yaw": 0.0, "pitch": 0.0,
        })
        b.apply_command({"type": "walk_stop", "actor_id": gojo.identifier})
        b.advance(0.1)
        roof_h = g.collision.rooftop_height(*gojo.anchor, gojo.base_y)
        self.assertAlmostEqual(gojo.base_y, 45.9, places=1)
        self.assertAlmostEqual(roof_h, gojo.base_y, places=2)
        self.assertTrue(traversal.is_grounded(g, gojo))

    def test_shrine_200m_and_furnace_300m_cross_chunk_and_radius_separation(self):
        b = self.bridge
        g = b.game
        sd._ensure_state(g)
        sukuna = b._duelist("ryomen_sukuna")
        gojo = b._duelist("gojo_satoru")
        # Cast near chunk border x=248m so 200m core spans multiple 256m chunks
        sukuna.anchor = (248.0, 20.0)
        sukuna.base_y = 0.0
        gojo.anchor = (263.0, 20.0)
        gojo.base_y = 0.0
        gojo.ai_telegraph = 5.0
        b._sync_ward_streamer()
        res = b.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})
        self.assertTrue(res["ok"])
        dom = g.domain_manager.active[sukuna.identifier]
        dom.dust_fuel = 100.0
        g.elapsed += 0.1
        g.domain_manager.update(g, 0.1)
        g.elapsed += 0.90
        g.domain_manager.update(g, 0.90)
        rel = next(e for e in g.domain_manager.domain_events if e["kind"] == "furnace_release")
        self.assertEqual(rel["radius"], 200.0)
        self.assertEqual(rel["terrain_radius"], 200.0)
        self.assertEqual(rel["shockwave_distance"], 100.0)  # 200m core + 100m outer shockwave = 300m

        for _ in range(110):
            g.elapsed += 0.05
            g.domain_manager.update(g, 0.05)
            sd.update(g, 0.05)

        b._ward_streamer.snapshot_active_destruction(g)
        n = b._vector_env_count
        pos = g.rasterizer.positions[:n]
        cx, _, cz = dom.center
        horiz = np.hypot(pos[:, 0] - cx, pos[:, 2] - cz)
        claimed = g._destruction_claimed[:n]

        # 1) Buildings near 180-200m core rim must be hit
        near_rim = (horiz >= 180.0) & (horiz <= 200.0) & g._destructible_env_mask[:n]
        self.assertTrue((claimed & near_rim).any(), "Buildings near 180-200m core rim must be hit")

        # 2) Buildings wholly inside 205-300m outer shockwave ring must NOT be directly demolished
        wholly_outer_checked = 0
        for p in b._ward_streamer.active_parts:
            s, e = p["start"], p["stop"]
            h = horiz[s:e]
            if h.min() >= 205.0 and h.max() <= 300.0:
                wholly_outer_checked += 1
                self.assertFalse(claimed[s:e].any(), f"Outer-ring building {p['bldg_id']} must not be demolished")
        self.assertGreater(wholly_outer_checked, 5, "Must have real buildings in 205-300m outer ring to verify separation")

        # 3) Cross-chunk propagation across >= 2 chunks
        damaged_chunks = {ck for (ck, _bid) in b._ward_streamer.ledger._records}
        self.assertGreaterEqual(len(damaged_chunks), 2)

        # 4) After domain ends, unload chunks by traveling to Meiji Jingu (-234, -2277) and revisit (248, 20)
        g.domain_manager.active.clear()
        if hasattr(g.domain_manager, '_furnace_waves'):
            g.domain_manager._furnace_waves.clear()
        gojo.anchor = (-234.0, -2277.0)
        sukuna.anchor = (-234.0, -2277.0)
        b._sync_ward_streamer()
        self.assertNotIn("1,0", b._ward_streamer.active_battle_keys)
        gojo.anchor = (248.0, 20.0)
        sukuna.anchor = (248.0, 20.0)
        b._sync_ward_streamer()
        self.assertIn("1,0", b._ward_streamer.active_battle_keys)
        damaged_after = sum(1 for p in b._ward_streamer.active_parts if p["damaged"])
        self.assertGreaterEqual(damaged_after, 10)


if __name__ == "__main__":
    unittest.main()
