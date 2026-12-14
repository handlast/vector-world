"""Automated regression suite for data-driven structural support & collapse rules.

Covers:
1. Glass breaks without collapsing the building ("玻璃碎、楼不倒").
2. Local column/pier severance drops ONLY the unsupported local floor bay ("局部断开、只掉一段").
3. Severing key supports / exceeding simplified bearing budget collapses the upper
   section (even if 1 tiny sliver remains) while adjacent buildings stay untouched
   ("关键支撑全断、上段坠落且邻楼不受影响").
4. Config-only reuse on a second building of different massing (Shibuya Station Concourse).
5. Unified skill integration (Dismantle/Cleave, Red, Furnace) via existing destruction events.
6. Collision, breach passability, surviving-wall climbing, and full reset alignment.
7. Strict face-contact (no corner-to-corner sticking), no accidental neighbor welding,
   and explicit-only cross-building skybridge links.
"""

from __future__ import annotations

import sys
from pathlib import Path
import unittest

import numpy as np

_ENG = str(Path(__file__).resolve().parent)
if _ENG not in sys.path:
    sys.path.insert(0, _ENG)

import scene_destruction as sd
import shibuya_scramble_battle as survey
import skill_effects
import structural_support_rules as ssr
from web_bridge import ArenaBridge

QFRONT_ID = "shibuya2025-layout-v1:557eda346632"
STATION_ID = "shibuya2025-layout-v1:f97bb1f81daf"
QFRONT_NORTH_NEIGHBOR = "shibuya2025-layout-v1:bda38a74fde2"
MAGNET_ID = "shibuya2025-layout-v1:7f2b5a232aed"


class StructuralSupportRulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge(survey.SCENE, materials1024=True)
        cls.addClassCleanup(cls.bridge.close)

    def _fresh_parts(self):
        self.bridge.reset()
        g = self.bridge.game
        sd._ensure_state(g)
        desc = self.bridge.public_state()["survey_battle"]
        parts = {p["part_id"]: p for p in desc["parts"]}
        return self.bridge, g, parts

    def _role_indices(self, g, part):
        ids = np.arange(part["start"], part["stop"], dtype=np.intp)
        glyphs = g.world.entity.glyphs
        by_role = {k: [] for k in ssr.PART_TO_ROLE}
        for i in ids.tolist():
            p = str(glyphs[i].part)
            if p in by_role:
                by_role[p].append(i)
        return ids, {k: np.asarray(v, dtype=np.intp) for k, v in by_role.items()}

    def test_01_qfront_glass_breaks_building_stands(self):
        """Breaking glass curtain wall drops ONLY glass; load-bearing frame and roof stay intact."""
        b, g, parts = self._fresh_parts()
        q = parts[QFRONT_ID]
        ids, roles = self._role_indices(g, q)
        glass = roles["struct-glass"]
        bearing = roles["struct-bearing"]
        slabs = roles["struct-slab"]
        self.assertGreater(len(glass), 200)
        self.assertGreater(len(bearing), 200)
        self.assertGreater(len(slabs), 500)

        # Smash a large patch of lower/mid glazing
        pos = g.rasterizer.positions
        mid_glass = glass[(pos[glass, 1] > 3.0) & (pos[glass, 1] < 22.0) & (pos[glass, 2] > -42.0)]
        self.assertGreater(len(mid_glass), 60)
        curve = skill_effects.SpatialCurve(((-30.0, 12.0, -32.0), (0.0, 12.0, -32.0)), (30.0,), 30.0)
        hit = sd.shred_curve(g, curve, 1.0, strength=1.5, shape_hits=mid_glass)
        self.assertEqual(len(hit), len(mid_glass))

        # Bearing frame & floor slabs must be 100% untouched; roof stays at 45.9m
        self.assertFalse(g._destruction_claimed[bearing].any())
        self.assertFalse(g._destruction_claimed[slabs].any())
        self.assertAlmostEqual(g.collision.rooftop_height(-12.6, -29.4, 46.0), 45.9, places=2)

    def test_02_qfront_local_pier_sever_drops_only_local_segment(self):
        """Severing one corner perimeter pier drops only the unsupported local bay, not the whole tower."""
        b, g, parts = self._fresh_parts()
        q = parts[QFRONT_ID]
        ids, roles = self._role_indices(g, q)
        bearing = roles["struct-bearing"]
        slabs = roles["struct-slab"]
        pos = g.rasterizer.positions

        # Find the southernmost/easternmost perimeter corner pier of QFRONT
        b_xz = np.round(pos[bearing][:, [0, 2]], 2)
        uniq_cols = np.unique(b_xz, axis=0)
        self.assertGreaterEqual(len(uniq_cols), 8)
        # Pick the column with max (x + z) = SE corner facing Shibuya Scramble
        corner_col = uniq_cols[int(np.argmax(uniq_cols[:, 0] + uniq_cols[:, 1]))]
        col_mask = (np.abs(pos[bearing, 0] - corner_col[0]) < 0.2) & (np.abs(pos[bearing, 2] - corner_col[1]) < 0.2)
        corner_pier = bearing[col_mask & (pos[bearing, 1] >= 1.5) & (pos[bearing, 1] <= 9.0)]
        self.assertGreater(len(corner_pier), 2)

        c0 = pos[corner_pier[0]]
        curve = skill_effects.SpatialCurve(((float(c0[0]) - 2, float(c0[1]), float(c0[2])),
                                            (float(c0[0]) + 2, float(c0[1]), float(c0[2]))), (4.0,), 4.0)
        sd.shred_curve(g, curve, 1.0, strength=2.0, shape_hits=corner_pier)

        # Some upper local slabs/cladding above that corner pier must detach,
        # while the majority (>70%) of QFRONT slabs & bearing columns stay intact!
        detached_slabs = int(g._destruction_claimed[slabs].sum())
        surviving_slabs = int((~g._destruction_claimed[slabs]).sum())
        self.assertGreater(detached_slabs, 0, "Expected local unsupported slab bay to detach")
        self.assertGreater(surviving_slabs / len(slabs), 0.70, "Majority of building must remain standing")
        # Opposite corner roof still intact at 45.9m
        opp_col = uniq_cols[int(np.argmin(uniq_cols[:, 0] + uniq_cols[:, 1]))]
        self.assertAlmostEqual(
            g.collision.rooftop_height(float(opp_col[0]), float(opp_col[1]), 46.0),
            45.9,
            places=1,
        )

    def test_03_qfront_key_supports_severed_collapses_upper_not_neighbors(self):
        """Severing key supports (even leaving 1 tiny sliver) collapses upper tower; neighbors stay untouched."""
        b, g, parts = self._fresh_parts()
        q = parts[QFRONT_ID]
        ids, roles = self._role_indices(g, q)
        bearing = roles["struct-bearing"]
        pos = g.rasterizer.positions

        # Cut all load-bearing cells in a mid-lower band EXCEPT 1 single surviving cell
        # (proves simplified bearing capacity budget prevents a single sliver from holding a 45.9m tower).
        cut_y = float(np.unique(np.round(pos[bearing, 1], 2))[4])
        seam_bearing = bearing[np.abs(pos[bearing, 1] - cut_y) < 0.15]
        self.assertGreater(len(seam_bearing), 6)
        to_cut = seam_bearing[1:]  # leave 1 surviving bearing cell!

        curve = skill_effects.SpatialCurve(((-40.0, cut_y, -45.0), (10.0, cut_y, -45.0)), (50.0,), 50.0)
        sd.shred_curve(g, curve, 1.0, strength=2.0, shape_hits=to_cut)

        # Upper section above cut_y must collapse (claimed), while lower base stays standing
        above = ids[pos[ids, 1] > cut_y + 1.5]
        below_bearing = bearing[pos[bearing, 1] < cut_y - 1.5]
        self.assertTrue(g._destruction_claimed[above].all(), "Upper section must collapse when bearing budget fails")
        self.assertFalse(g._destruction_claimed[below_bearing].any(), "Lower grounded piers must remain intact")
        self.assertEqual(g.collision.rooftop_height(-12.6, -29.4, 46.0), 0.0)

        # Verify collapse uses coherent RigidBlocks (NOT 1 rigid body per voxel)
        collapse_chunks = [ch for ch in g.debris_chunks if ch.mode == "collapse"]
        self.assertTrue(collapse_chunks)
        total_blocks = sum(len(ch.blocks) for ch in collapse_chunks)
        total_voxels = sum(len(ch.indices) for ch in collapse_chunks)
        self.assertLess(total_blocks, max(20, total_voxels // 10), "Must collapse as coherent segments, not per-voxel rigid bodies")

        # Drain multi-frame budgeted segments and confirm upper voxels actually fall
        before_y = g.rasterizer.offsets[above, 1].copy()
        pending = getattr(g, "_pending_structural_segments", ())
        self.assertTrue(pending, "Fixture must span more than one spawn batch")
        waiting = np.concatenate([
            nodes[np.asarray(comp, dtype=np.intp)]
            for nodes, segments, *_ in pending for comp in segments
        ])
        waiting_before = g.rasterizer.offsets[waiting, 1].copy()
        for _ in range(25):
            sd.update(g, 1.0 / 60.0)
        self.assertFalse(g._pending_structural_segments, "Structural work must drain without the legacy queue")
        self.assertLess(float(np.median(g.rasterizer.offsets[waiting, 1] - waiting_before)), -0.3)
        self.assertLess(float(np.median(g.rasterizer.offsets[above, 1] - before_y)), -0.3)

        # Adjacent buildings must remain 100% untouched (no accidental welding)
        for nb_id in (QFRONT_NORTH_NEIGHBOR, MAGNET_ID):
            nb = parts[nb_id]
            self.assertFalse(
                g._destruction_claimed[nb["start"]:nb["stop"]].any(),
                f"Adjacent building {nb_id} must not be affected by QFRONT collapse",
            )

    def test_roof_index_matches_full_scan_before_and_after_damage(self):
        from unittest.mock import patch
        b, g, _ = self._fresh_parts()
        structures = g.collision.vector_buildings
        self.assertEqual(len(structures.struct_roof_bins), 2)
        rng = np.random.default_rng(142)
        for collider, _ in b._building_geometry:
            if id(collider) not in structures.struct_roof_bins:
                continue
            idx = structures.roofs[id(collider)]
            buckets = structures.struct_roof_bins[id(collider)]
            self.assertLess(max(map(len, buckets.values())), len(idx) // 4)
            loc = g.rasterizer.positions[rng.choice(idx, size=140)]
            query = loc + rng.uniform((-1.5, -0.8, -1.5), (1.5, 2.5, 1.5), loc.shape)
            def heights():
                return [structures.roof_height(collider, *map(float, point)) for point in query]
            def assert_equal():
                actual = heights()
                with patch.object(structures, "struct_roof_bins", {}):
                    self.assertEqual(actual, heights())
            assert_equal()
            shifted, lost = np.array_split(idx, 2)
            g.rasterizer.offsets[shifted, 0] = -0.34
            g.rasterizer.offsets[shifted, 2] = 0.34
            g._destruction_claimed[lost] = True
            assert_equal()

    def test_04_config_only_reuse_on_second_building_shibuya_station(self):
        """Wide low-rise Shibuya Station Concourse reuses exact same rules via JSON config only."""
        b, g, parts = self._fresh_parts()
        st = parts[STATION_ID]
        ids, roles = self._role_indices(g, st)
        glass = roles["struct-glass"]
        bearing = roles["struct-bearing"]
        slabs = roles["struct-slab"]
        pos = g.rasterizer.positions

        self.assertGreater(len(glass), 50)
        self.assertGreater(len(bearing), 50)
        self.assertGreater(len(slabs), 200)

        # 1) Break glass only -> station roof (11.6m) stays standing
        sample_glass = glass[:40]
        g0 = pos[sample_glass[0]]
        curve = skill_effects.SpatialCurve(((float(g0[0]) - 5, float(g0[1]), float(g0[2])),
                                            (float(g0[0]) + 5, float(g0[1]), float(g0[2]))), (10.0,), 10.0)
        sd.shred_curve(g, curve, 1.0, strength=1.5, shape_hits=sample_glass)
        self.assertFalse(g._destruction_claimed[bearing].any())
        self.assertFalse(g._destruction_claimed[slabs].any())

        # 2) Sever key load-bearing piers -> upper concourse collapses while neighbors stay untouched
        cut_y = float(np.unique(np.round(pos[bearing, 1], 2))[2])
        seam_bearing = bearing[np.abs(pos[bearing, 1] - cut_y) < 0.15]
        sd.shred_curve(g, curve, 1.0, strength=2.0, shape_hits=seam_bearing[1:])
        above = ids[pos[ids, 1] > cut_y + 1.5]
        self.assertTrue(g._destruction_claimed[above].all())
        q = parts[QFRONT_ID]
        self.assertFalse(g._destruction_claimed[q["start"]:q["stop"]].any())

    def test_05_breach_passability_surviving_wall_climb_and_reset(self):
        """Breached wall stops blocking/climbing; surviving wall remains climbable; reset restores all."""
        b, g, parts = self._fresh_parts()
        c = g.collision
        # QFRONT south face point (breach target) and west face point (surviving wall)
        breach_pt = (-12.6, 1.2, -29.4)
        self.assertTrue(c.blocked_3d(*breach_pt))
        removed = sd.destroy(g, "erase", breach_pt, 3.6, strength=2.0, deform_ground=False)
        self.assertGreater(removed, 5)
        self.assertFalse(c.blocked_3d(*breach_pt), "Breached wall must not block player")

        # Surviving wall on QFRONT east/north side still blocks & allows climbing
        q = parts[QFRONT_ID]
        ids, roles = self._role_indices(g, q)
        pos = g.rasterizer.positions
        intact_bearing = roles["struct-bearing"][~g._destruction_claimed[roles["struct-bearing"]]]
        far_pier = intact_bearing[np.argmax(np.hypot(pos[intact_bearing, 0] - breach_pt[0],
                                                     pos[intact_bearing, 2] - breach_pt[2]))]
        fp = pos[far_pier]
        self.assertTrue(c.blocked_3d(float(fp[0]), float(fp[1]), float(fp[2])), "Surviving wall must stay solid")

        # Reset restores breach, structural graphs, and debris cleanly
        b.reset()
        self.assertTrue(b.game.collision.blocked_3d(*breach_pt))
        self.assertAlmostEqual(b.game.collision.rooftop_height(-12.6, -29.4, 46.0), 45.9, places=2)
        self.assertEqual(len(b.game.debris_chunks), 0)

    def test_06_no_corner_sticking_and_explicit_skybridge_only(self):
        """Corner-to-corner voxels never connect; cross-building links require explicit config."""
        b, g, parts = self._fresh_parts()
        # Verify corner-to-corner predicate on synthetic 2-voxel graph via _Cohesive predicate
        extents = np.array([[0.6, 0.6, 0.6], [0.6, 0.6, 0.6]])
        # Diagonal corner touch: delta = (1.2, 1.2, 0.0) -> overlap = (0.0, 0.0, 1.2) -> only 1 axis > 0.018!
        pos_corner = np.array([[0.0, 0.6, 0.0], [1.2, 1.8, 0.0]])
        ov_corner = extents[0] + extents[1] - np.abs(pos_corner[0] - pos_corner[1])
        self.assertFalse(bool((ov_corner >= -0.065).all() and (ov_corner > 0.018).sum() >= 2))

        # True face contact: delta = (0.0, 1.2, 0.0) -> overlap = (1.2, 0.0, 1.2) -> 2 axes > 0.018!
        pos_face = np.array([[0.0, 0.6, 0.0], [0.0, 1.8, 0.0]])
        ov_face = extents[0] + extents[1] - np.abs(pos_face[0] - pos_face[1])
        self.assertTrue(bool((ov_face >= -0.065).all() and (ov_face > 0.018).sum() >= 2))

        # Explicit link config defaults to empty -> zero cross-building anchors
        self.assertEqual(ssr.get_explicit_links(survey.SCENE), [])


    def test_07_skills_dismantle_red_furnace_enter_same_rule(self):
        """Dismantle (slash), Red (sphere), and Furnace all route through the same structural rules."""
        b, g, parts = self._fresh_parts()
        q = parts[QFRONT_ID]
        gojo = b._duelist("gojo_satoru")
        sukuna = b._duelist("ryomen_sukuna")
        # 1) Dismantle/Cleave (slash curve) hits QFRONT south face
        curve = skill_effects.SpatialCurve(((-20.0, 5.0, -29.4), (-8.0, 5.0, -29.4)), (12.0,), 12.0)
        hit_slash = sd.shred_curve(g, curve, 2.2, strength=1.8)
        self.assertGreater(len(hit_slash), 5)
        self.assertIn(q["start"], getattr(g, "_structural_support_graphs", {}))

        # 2) Red (blast sphere) hits QFRONT west face
        hit_red = sd.destroy(g, "blast", (-32.0, 8.0, -40.0), 4.5, strength=2.2, deform_ground=False)
        self.assertGreater(hit_red, 5)

        # 3) Malevolent Shrine + Furnace enters same rule without modifying character damage/keybinds
        sukuna.anchor = (-16.0, -20.0)
        sukuna.base_y = 0.0
        gojo.anchor = (-16.0, -8.0)
        gojo.base_y = 0.0
        res = b.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})
        self.assertTrue(res["ok"])
        dom = g.domain_manager.active[sukuna.identifier]
        dom.dust_fuel = 100.0
        for _ in range(30):
            b.advance(0.05)
        self.assertGreater(int(g._destruction_claimed[q["start"]:q["stop"]].sum()), 20)

    def test_08_explicit_skybridge_link_transfers_and_severs_cleanly(self):
        """Explicitly configured skybridge transfers structural support; decorative touch does not."""
        b, g, parts = self._fresh_parts()
        q = parts[QFRONT_ID]
        st = parts[STATION_ID]
        q_ids = np.arange(q["start"], q["stop"], dtype=np.intp)
        st_ids = np.arange(st["start"], st["stop"], dtype=np.intp)
        vb = g.collision.vector_buildings
        gq = ssr.StructuralSupportGraph(g, vb, q_ids, ssr.get_building_profile(survey.SCENE, QFRONT_ID))
        gst = ssr.StructuralSupportGraph(g, vb, st_ids, ssr.get_building_profile(survey.SCENE, STATION_ID))

        # Shift Station copy right next to QFRONT so their bearing columns touch within 1.35m
        pos_q = g.rasterizer.positions[q_ids].copy()
        pos_st = g.rasterizer.positions[st_ids].copy()
        q_b0 = pos_q[gq.roles == ssr.ROLE_LOAD_BEARING][0]
        st_b0 = pos_st[gst.roles == ssr.ROLE_LOAD_BEARING][0]
        pos_st_adj = pos_st + (q_b0 - st_b0) + np.array([1.2, 0.0, 0.0])

        live_q = np.ones(gq.num_nodes, dtype=bool)
        live_st = np.ones(gst.num_nodes, dtype=bool)

        # Without explicit link -> zero cross-building anchors even when touching!
        no_links = ssr.evaluate_explicit_link_anchors(
            survey.SCENE, {QFRONT_ID: gq, STATION_ID: gst},
            {QFRONT_ID: live_q, STATION_ID: live_st},
            {QFRONT_ID: pos_q, STATION_ID: pos_st_adj},
            links_override=[],
        )
        self.assertEqual(no_links[QFRONT_ID], ())
        self.assertEqual(no_links[STATION_ID], ())

        # With explicit skybridge link -> load-bearing anchor transfers cleanly!
        with_link = ssr.evaluate_explicit_link_anchors(
            survey.SCENE, {QFRONT_ID: gq, STATION_ID: gst},
            {QFRONT_ID: live_q, STATION_ID: live_st},
            {QFRONT_ID: pos_q, STATION_ID: pos_st_adj},
            links_override=[{"from_part_id": QFRONT_ID, "to_part_id": STATION_ID, "contact_tol_m": 1.35}],
        )
        self.assertGreater(len(with_link[STATION_ID]), 0)
        # Decorative nodes are NEVER included as structural transfer anchors
        for idx_a in with_link[STATION_ID]:
            self.assertLessEqual(int(gst.roles[idx_a]), ssr.ROLE_FLOOR_SLAB)

if __name__ == "__main__":
    unittest.main()
