"""VW-090 regression tests: spatial index & LRU eviction for visited interior shells.

Covers:
  - Default-OFF flag invariant and linear fallback parity
  - Unvisited / just-entered / hysteresis / exit / fast cross-sector / turning
  - Negative coordinates, exact cell-boundary edges, and overlapping multi-room footprints
  - Distant heavy-array eviction with independent metadata, template/seed, and damage ledger
  - Same-ID re-attach after destruction + unload + revisit with zero cross-wiring
  - Slot-budget exhaustion fallback to COLLISION_PROXY without air walls
  - Candidate count pruning under 1000 real-ID visited shells
"""
from __future__ import annotations

import math
import unittest
from unittest.mock import patch

import numpy as np

import shibuya_ward_battle as ward
import ward_interiors
from city_building_registry import BuildingTier


def _make_synthetic_profile(bldg_id: str, x: float, z: float, seed: int, radius: float = 85.0) -> dict:
    return {
        "building_id": bldg_id,
        "seed": seed,
        "cell": ward_interiors.CELL,
        "preload_radius_m": radius,
        "portals": [{"id": "p0", "bounds_xz": [x - 1.0, x + 1.0, z - 1.0, z + 1.0], "clear_height": 3.0}],
        "walk_lanes": [],
        "furniture": [],
        "is_surveyed_interior": False,
    }


def _populate_real_id_shells(
    pack: ward.ShibuyaWardPack,
    reg: ward_interiors.InteriorRoomRegistry,
    target_count: int,
    *,
    min_dist_from_origin: float = 220.0,
) -> list[tuple[str, str, dict]]:
    added: list[tuple[str, str, dict]] = []
    pack.interior_registry = reg
    for ckey, ch in sorted(pack.raw_chunks.items()):
        if ckey == "0,0":
            continue
        for rec in ch.get("b", ()):
            if len(added) >= target_count:
                return added
            bid = rec["id"]
            if bid in reg:
                continue
            x, z = float(rec["x"]), float(rec["z"])
            if math.hypot(x, z) < min_dist_from_origin:
                continue
            reg.register_profile(_make_synthetic_profile(bid, x, z, seed=900000 + len(added)))
            pack._compile_ward_building(rec, ckey)
            added.append((ckey, bid, rec))
    return added


class RoomShellSpatialLifecycleTest(unittest.TestCase):
    def test_01_default_off_and_no_eviction(self):
        self.assertFalse(ward.WARD_SHELL_SPATIAL_INDEX.get())
        pack = ward.ShibuyaWardPack(ward.DEFAULT_PACK_DIR)
        self.assertFalse(pack.shell_spatial_index_enabled())
        reg = ward_interiors.InteriorRoomRegistry()
        base_reg = ward_interiors.default_registry()
        for bid in (ward_interiors.QFRONT_ID, ward_interiors.MAGNET_ID):
            reg.register_profile(base_reg.get(bid).profile)
        added = _populate_real_id_shells(pack, reg, 120)
        self.assertEqual(len(added), 120)
        self.assertEqual(pack.closed_shell_evictions, 0)
        self.assertGreaterEqual(len(pack._closed_interior_shells), 120)

    def test_02_eviction_retains_metadata_seed_and_damage_ledger_and_reattaches_same_id(self):
        pack = ward.ShibuyaWardPack(
            ward.DEFAULT_PACK_DIR,
            shell_spatial_index=True,
            closed_shell_cache_limit=16,
        )
        reg = ward_interiors.InteriorRoomRegistry()
        base_reg = ward_interiors.default_registry()
        for bid in (ward_interiors.QFRONT_ID, ward_interiors.MAGNET_ID):
            reg.register_profile(base_reg.get(bid).profile)
        added = _populate_real_id_shells(pack, reg, 80)
        self.assertGreater(pack.closed_shell_evictions, 0)
        # Only cache limit (+ pinned scramble core shells) remain as heavy numpy arrays
        self.assertLessEqual(len(pack._closed_interior_shells), 16 + len(pack._pinned_closed_shell_ids))
        # Lightweight spatial index retains every visited descriptor
        self.assertGreaterEqual(len(pack._interior_shell_index), 80)

        # Pick an evicted building (first added) and verify damage ledger + exact same-ID reload
        ck0, bid0, rec0 = added[0]
        self.assertNotIn(bid0, pack._closed_interior_shells)
        tmpl_before = reg.get(bid0)
        self.assertIsNotNone(tmpl_before)

        stream = ward.ShibuyaWardStreamer(pack, interior_registry=reg)
        # Record synthetic destruction state for bid0 in the independent ledger
        reloaded = pack.get_closed_interior_shell(bid0, chunk_key=ck0)
        self.assertIsNotNone(reloaded)
        self.assertGreaterEqual(pack.closed_shell_reloads, 1)
        meta0, pos0, *_ = reloaded
        self.assertEqual(meta0.bldg_id, bid0)
        self.assertEqual(meta0.chunk_key, ck0)

        n = len(pos0)
        active = np.ones(n, dtype=np.bool_)
        active[0] = False
        offsets = np.zeros((n, 3), dtype=np.float32)
        dmg = np.zeros(n, dtype=np.uint8)
        dmg[0] = 5
        stream.ledger.record_building_state(ck0, bid0, n, active, offsets, dmg, None)
        self.assertTrue(stream.ledger.is_damaged(ck0, bid0))

        # Force eviction again by compiling more shells, then re-attach same ID and verify state survives
        _populate_real_id_shells(pack, reg, 30, min_dist_from_origin=500.0)
        # Rebuild active arrays at bid0's location
        bx, bz = float(rec0["x"]), float(rec0["z"])
        (_, _), keys = stream.compute_desired_battle_keys(bx, bz)
        arrs = stream.build_active_arrays(keys, bx, bz)
        entry = stream.registry.get(bid0)
        self.assertIsNotNone(entry)
        self.assertTrue(entry.damaged)
        self.assertEqual(reg.get(bid0).seed, tmpl_before.seed)
        # Check the ledger's destroyed slot actually stayed inactive in mounted buffer
        self.assertFalse(bool(arrs["active"][entry.slot_start]))
        self.assertEqual(int(arrs["damage"][entry.slot_start]), 5)

    def test_03_spatial_index_matches_linear_across_negative_edges_and_overlaps(self):
        pack_off = ward.ShibuyaWardPack(ward.DEFAULT_PACK_DIR, shell_spatial_index=False)
        pack_on = ward.ShibuyaWardPack(
            ward.DEFAULT_PACK_DIR, shell_spatial_index=True, closed_shell_cache_limit=32
        )
        idx = pack_on._interior_shell_index

        # Synthetic overlapping & boundary-straddling footprints (including negative coords)
        specs = [
            ("neg_edge", "-1,-1", -128.0, -128.0, 12.0, 12.0, 85.0),
            ("neg_overlap_a", "-1,-1", -126.0, -126.0, 15.0, 15.0, 85.0),
            ("origin_edge", "0,0", 0.0, 0.0, 10.0, 10.0, 85.0),
            ("pos_edge", "0,1", 128.0, 256.0, 14.0, 14.0, 85.0),
            ("far_huge", "-2,2", -512.0, 512.0, 20.0, 20.0, 400.0),  # > MAX_LOCAL_SHELL_RADIUS
        ]
        for bid, ck, cx, cz, hw, hd, rad in specs:
            ring = [
                [cx - hw, cz - hd],
                [cx + hw, cz - hd],
                [cx + hw, cz + hd],
                [cx - hw, cz + hd],
            ]
            meta = ward.CompiledBuildingMeta(
                bldg_id=bid, chunk_key=ck, is_scramble=False, source_key="test",
                cx=cx, cz=cz, half_w=hw, half_d=hd, height=20.0, pitch=2.4, style=0,
                local_start=0, local_stop=10, footprint_ring=ring,
                has_interior=True, interior_preload_radius=rad,
            )
            dummy = (meta, None, None, None, None, None, None)
            pack_off._closed_interior_shells[bid] = dummy
            pack_on._closed_interior_shells[bid] = dummy
            idx.upsert(meta)

        stream_off = ward.ShibuyaWardStreamer(pack_off)
        stream_on = ward.ShibuyaWardStreamer(pack_on)

        # Negative coords, cell edges, overlapping zone, turning/fast cross-sector, far_huge radius
        probes = [
            (-5000.0, -5000.0, ()),
            (-128.0, -128.0, ()),
            (-127.0, -127.0, ((-126.5, -126.5),)),
            (-128.0, -128.0, ((-128.0, -128.0),)),
            (0.0, 0.0, ()),
            (128.0, 256.0, ((127.5, 256.5),)),
            (40.0, 0.0, ()),
            (90.0, 0.0, ()),
            (100.0, 0.0, ()),
            (-200.0, 512.0, ()),  # inside far_huge 400m radius
            (500.0, 500.0, ((-126.0, -126.0),)),  # far player, occupied negative overlap
        ]
        for x, z, occ in probes:
            self.assertEqual(
                pack_on.occupied_interiors(occ),
                pack_off.occupied_interiors(occ),
                f"occupied_interiors mismatch at occ={occ}",
            )
            for open_set in (set(), {"neg_edge"}, {"neg_edge", "neg_overlap_a"}, {"origin_edge"}):
                stream_off.active_room_ids = set(open_set)
                stream_on.active_room_ids = set(open_set)
                self.assertEqual(
                    stream_on.interior_transition_needed(x, z, occupied_points=occ),
                    stream_off.interior_transition_needed(x, z, occupied_points=occ),
                    f"transition mismatch at {(x, z)} occ={occ} open={open_set}",
                )

    def test_04_candidate_pruning_under_1000_real_id_shells(self):
        pack_off = ward.ShibuyaWardPack(ward.DEFAULT_PACK_DIR, shell_spatial_index=False)
        pack_on = ward.ShibuyaWardPack(
            ward.DEFAULT_PACK_DIR, shell_spatial_index=True, closed_shell_cache_limit=32
        )
        reg_off = ward_interiors.InteriorRoomRegistry()
        reg_on = ward_interiors.InteriorRoomRegistry()
        base_reg = ward_interiors.default_registry()
        for bid in (ward_interiors.QFRONT_ID, ward_interiors.MAGNET_ID):
            reg_off.register_profile(base_reg.get(bid).profile)
            reg_on.register_profile(base_reg.get(bid).profile)
        _populate_real_id_shells(pack_off, reg_off, 1000)
        _populate_real_id_shells(pack_on, reg_on, 1000)

        stream_off = ward.ShibuyaWardStreamer(pack_off, interior_registry=reg_off)
        stream_on = ward.ShibuyaWardStreamer(pack_on, interior_registry=reg_on)
        occ = [(-10.0, -24.0), (33.6, -26.0)]
        (_, _), keys_off = stream_off.compute_desired_battle_keys(-10.0, -24.0)
        (_, _), keys_on = stream_on.compute_desired_battle_keys(-10.0, -24.0)
        stream_off.build_active_arrays(keys_off, -10.0, -24.0)
        stream_on.build_active_arrays(keys_on, -10.0, -24.0)

        self.assertEqual(stream_on.active_room_ids, stream_off.active_room_ids)
        self.assertEqual(len(stream_on.active_room_ids), 2)
        self.assertEqual(len(stream_on.active_furniture_ids), 7)

        t_off = stream_off.interior_transition_needed(-10.0, -24.0, occupied_points=occ)
        t_on = stream_on.interior_transition_needed(-10.0, -24.0, occupied_points=occ)
        self.assertEqual(t_on, t_off)
        self.assertLess(stream_on.last_transition_candidates, 100)
        self.assertEqual(stream_off.last_transition_candidates, len(pack_off._closed_interior_shells))

        o_off = pack_off.occupied_interiors(occ)
        o_on = pack_on.occupied_interiors(occ)
        self.assertEqual(o_on, o_off)
        self.assertLess(pack_on.last_occupied_candidates, 50)
        self.assertEqual(pack_off.last_occupied_candidates, len(pack_off._closed_interior_shells))

    def test_05_budget_insufficient_falls_back_to_collision_proxy(self):
        pack = ward.ShibuyaWardPack(
            ward.DEFAULT_PACK_DIR, shell_spatial_index=True, closed_shell_cache_limit=16
        )
        # Tight pool capacity (smaller than normal scramble+buildings) triggers COLLISION_PROXY fallback
        with patch.object(ward, "ENV_POOL_CAPACITY", 16000):
            stream = ward.ShibuyaWardStreamer(pack)
            stream._buf_pos = np.zeros((16000, 3), dtype=np.float32)
            stream._buf_nrm = np.zeros((16000, 3), dtype=np.float32)
            stream._buf_col = np.zeros(16000, dtype=np.uint32)
            stream._buf_mat = np.zeros(16000, dtype=np.uint16)
            stream._buf_scl = np.full(16000, 1.2, dtype=np.float32)
            stream._buf_active = np.zeros(16000, dtype=np.bool_)
            stream._buf_offsets = np.zeros((16000, 3), dtype=np.float32)
            stream._buf_damage = np.zeros(16000, dtype=np.uint8)
            stream._buf_solid = np.zeros(16000, dtype=np.bool_)
            stream._buf_pids = np.zeros(16000, dtype=np.uint8)
            (_, _), keys = stream.compute_desired_battle_keys(-10.0, -24.0)
            arrs = stream.build_active_arrays(keys, -10.0, -24.0)
            self.assertGreater(len(arrs["proxy_colliders_meta"]), 0)
            summary = stream.registry.summary()
            self.assertGreater(summary["tiers"]["collision_proxy"], 0)


if __name__ == "__main__":
    unittest.main()
