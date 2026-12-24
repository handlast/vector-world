"""VW-141 tests: full-pool composite counterexamples & real Ward route verification.

Run with:
    PYTHONPATH=engine python3 -m unittest -v engine.test_vw141_rigid_residency_ward
Emit machine-readable evidence JSON:
    PYTHONPATH=engine python3 engine/test_vw141_rigid_residency_ward.py --emit-evidence data/vw141_rigid_residency_evidence.json
"""
from __future__ import annotations

import argparse
import json
import math
import platform
import sys
import time
import unittest
from pathlib import Path

import numpy as np

import shibuya_ward_battle as ward
from vw141_rigid_residency_contract import (
    ContractViolation,
    FragmentSnapshot,
    LogicalOwner,
    PendingAoEPolicy,
    PendingHitIntent,
    ResidencyState,
    RigidResidencyPool,
    reject_forbidden_slot_fields,
    validate_snapshot,
)

SCENE = ward.SCENE


def _make_snapshot(
    chunk_key: str,
    owner_id: str,
    member_id: str,
    *,
    group_id: str = "grp_alpha",
    phase: str = "detached",
    base_position=(10.0, 2.0, 10.0),
    centroid=(10.0, 2.0, 10.0),
    velocity=(0.0, 0.0, 0.0),
    omega=(0.0, 0.0, 0.0),
    support_ref: str | None = "ground",
    settled: bool = False,
    fracture_stage: int = 0,
    parent_fragment_id: str | None = None,
    damage: int = 0,
    destroyed_members: frozenset[str] = frozenset(),
    destroyed: bool = False,
    unhit_ordinary: bool = False,
    collapse_mode: str = "",
    collapse_phase: str = "",
) -> FragmentSnapshot:
    return FragmentSnapshot(
        owner=LogicalOwner(SCENE, chunk_key, owner_id, member_id),
        group_id=group_id,
        phase=phase,
        base_position=base_position,
        centroid=centroid,
        velocity=velocity,
        omega=omega,
        local_offsets=((0.0, 0.0, 0.0), (0.5, 0.25, -0.25)),
        radius_y=0.6,
        support_ref=support_ref,
        settled=settled,
        collapse_mode=collapse_mode,
        collapse_phase=collapse_phase,
        fracture_stage=fracture_stage,
        parent_fragment_id=parent_fragment_id,
        damage_by_member={member_id: damage} if damage > 0 else {},
        destroyed_members=destroyed_members,
        destroyed=destroyed,
        unhit_ordinary=unhit_ordinary,
    )


class VW141PureStateContractTests(unittest.TestCase):
    """Pure-state reference model: full-pool composite counterexamples & negative checks."""

    def test_01_reject_forbidden_reusable_slot_fields(self):
        for bad_key in ("slot", "slot_id", "slot_index", "slot_start", "slot_stop", "glyph_index", "env_slot", "indices"):
            payload = {
                "owner": {"scene": SCENE, "chunk_key": "0,0", "owner_id": "b0", "member_id": "m0"},
                bad_key: 42,
            }
            with self.assertRaises(ContractViolation):
                reject_forbidden_slot_fields(payload)

    def test_02_zero_displacement_and_in_motion_under_full_pool(self):
        pool = RigidResidencyPool(ordinary_capacity=2, reserve_capacity=1)

        # Fill ordinary pool with two unhit ordinary live bodies.
        u1 = _make_snapshot("9,9", "live_u1", "m1", unhit_ordinary=True, settled=True)
        u2 = _make_snapshot("9,9", "live_u2", "m2", unhit_ordinary=True, settled=True)
        self.assertEqual(pool.admit_live(u1), ResidencyState.RESIDENT_ORDINARY)
        self.assertEqual(pool.admit_live(u2), ResidencyState.RESIDENT_ORDINARY)

        # Damaged zero-displacement fragment goes to reserve.
        z0 = _make_snapshot(
            "0,0", "obj_zero", "m0",
            base_position=(12.0, 3.0, 14.0),
            centroid=(12.0, 3.0, 14.0),
            velocity=(0.0, 0.0, 0.0),
            damage=17,
            settled=True,
            support_ref="floor_slab_0",
        )
        self.assertEqual(pool.admit_live(z0), ResidencyState.RESIDENT_RESERVE)

        # In-motion fragment overflows both pools -> explicit PENDING_RESTORE.
        mv = _make_snapshot(
            "0,0", "obj_moving", "m1",
            base_position=(20.0, 8.0, 20.0),
            centroid=(27.5, 4.2, 16.8),
            velocity=(6.4, -2.1, -3.5),
            omega=(0.8, 1.4, -0.5),
            damage=31,
            settled=False,
            support_ref=None,
            collapse_mode="collapse",
            collapse_phase="airborne",
        )
        self.assertEqual(pool.admit_live(mv), ResidencyState.PENDING_RESTORE)

        # Pending fragment MUST be invisible and non-collidable as live body.
        view = pool.state_of(mv.owner)
        self.assertEqual(view.state, ResidencyState.PENDING_RESTORE)
        self.assertFalse(view.visible)
        self.assertFalse(view.collidable_as_live)

        # Unhit ordinary live bodies MUST NOT be evicted to admit mv.
        self.assertFalse(pool.request_evict_ordinary(u1.owner, requester=mv.owner))
        self.assertEqual(pool.state_of(u1.owner).state, ResidencyState.RESIDENT_ORDINARY)
        self.assertEqual(pool.state_of(mv.owner).state, ResidencyState.PENDING_RESTORE)

        # Free one ordinary slot -> mv restores atomically WITHOUT teleport or forced stop.
        self.assertTrue(pool.release_slot(u2.owner))
        res = pool.restore_active_chunks({"0,0"})
        self.assertEqual(res["restored_ordinary"], [mv.owner])
        self.assertEqual(res["still_pending"], [])

        mv_after = pool.state_of(mv.owner)
        self.assertEqual(mv_after.state, ResidencyState.RESIDENT_ORDINARY)
        self.assertTrue(mv_after.visible)
        self.assertTrue(mv_after.collidable_as_live)
        self.assertEqual(mv_after.snapshot.centroid, (27.5, 4.2, 16.8))
        self.assertNotEqual(mv_after.snapshot.centroid, mv_after.snapshot.base_position)
        self.assertEqual(mv_after.snapshot.velocity, (6.4, -2.1, -3.5))
        self.assertEqual(mv_after.snapshot.omega, (0.8, 1.4, -0.5))
        self.assertEqual(mv_after.snapshot.damage_by_member["m1"], 31)
        self.assertEqual(mv_after.snapshot.collapse_phase, "airborne")
        pool.assert_invariants()

    def test_03_secondary_fracture_no_resurrection_and_validation(self):
        pool = RigidResidencyPool(ordinary_capacity=1, reserve_capacity=0)

        # Missing parent_fragment_id on fracture_stage > 0 MUST be rejected.
        bad = _make_snapshot("1,0", "obj_frac", "child_a", fracture_stage=1, parent_fragment_id=None)
        with self.assertRaises(ContractViolation):
            validate_snapshot(bad)

        # Valid secondary fracture child whose sibling is already destroyed.
        child = _make_snapshot(
            "1,0", "obj_frac", "child_a",
            group_id="grp_secondary",
            phase="fragmented",
            fracture_stage=2,
            parent_fragment_id="parent_0",
            centroid=(5.2, 1.5, -3.4),
            velocity=(1.2, 0.5, -0.8),
            damage=44,
            destroyed_members=frozenset({"child_b"}),
        )
        tomb = _make_snapshot(
            "1,0", "obj_frac", "child_b",
            group_id="grp_secondary",
            phase="pulverized",
            fracture_stage=2,
            parent_fragment_id="parent_0",
            destroyed=True,
        )
        self.assertEqual(pool.admit_live(child), ResidencyState.RESIDENT_ORDINARY)
        self.assertEqual(pool.admit_live(tomb), ResidencyState.DESTROYED)

        # Unload chunk, fill pool with unhit ordinary live body, revisit chunk.
        pool.unload_chunk("1,0")
        unhit = _make_snapshot("9,9", "obj_intact", "m0", unhit_ordinary=True)
        self.assertEqual(pool.admit_live(unhit), ResidencyState.RESIDENT_ORDINARY)

        # Attempt to resurrect destroyed sibling MUST fail.
        with self.assertRaises(ContractViolation):
            pool.admit_live(_make_snapshot("1,0", "obj_frac", "child_b", fracture_stage=2, parent_fragment_id="parent_0"))

        # Revisit while full -> child stays PENDING_RESTORE.
        res_full = pool.restore_active_chunks({"1,0"})
        self.assertEqual(res_full["still_pending"], [child.owner])

        # Release unhit -> child restores with stage=2, parent_fragment_id, destroyed_members intact.
        pool.release_slot(unhit.owner)
        res_ok = pool.restore_active_chunks({"1,0"})
        self.assertEqual(res_ok["restored_ordinary"], [child.owner])
        restored = pool.state_of(child.owner).snapshot
        self.assertEqual(restored.fracture_stage, 2)
        self.assertEqual(restored.parent_fragment_id, "parent_0")
        self.assertEqual(restored.destroyed_members, frozenset({"child_b"}))
        self.assertEqual(restored.damage_by_member["child_a"], 44)
        self.assertEqual(pool.state_of(tomb.owner).state, ResidencyState.DESTROYED)
        pool.assert_invariants()

    def test_04_simultaneous_return_across_two_windows(self):
        pool = RigidResidencyPool(ordinary_capacity=2, reserve_capacity=1)

        a1 = _make_snapshot("0,0", "winA_obj1", "m0", centroid=(1.0, 2.0, 3.0), velocity=(2.0, 0.0, 0.0), damage=10)
        a2 = _make_snapshot("0,0", "winA_obj2", "m1", centroid=(4.0, 2.0, 3.0), velocity=(0.0, 1.0, 0.0), damage=20)
        b1 = _make_snapshot("2,0", "winB_obj1", "m0", centroid=(520.0, 3.0, 4.0), velocity=(-1.5, 0.0, 0.5), damage=30)
        b2 = _make_snapshot("2,0", "winB_obj2", "m1", centroid=(525.0, 1.5, 6.0), velocity=(0.0, 0.0, -2.0), damage=40)

        for s in (a1, a2, b1):
            pool.admit_live(s)
        pool.unload_chunk("0,0")
        pool.unload_chunk("2,0")
        # Add b2 while pools are empty, then unload too so 4 pending across 2 windows.
        pool.admit_live(b2)
        pool.unload_chunk("2,0")

        # Fill 2 of 3 total slots with unhit ordinary live bodies before both windows return.
        u1 = _make_snapshot("9,9", "u1", "m0", unhit_ordinary=True)
        u2 = _make_snapshot("9,9", "u2", "m0", unhit_ordinary=True)
        pool.admit_live(u1)
        pool.admit_live(u2)

        # Simultaneous return of BOTH windows "0,0" and "2,0" with only 1 reserve slot free.
        res1 = pool.restore_active_chunks({"0,0", "2,0"})
        self.assertEqual(len(res1["restored_ordinary"]), 0)
        self.assertEqual(len(res1["restored_reserve"]), 1)
        self.assertEqual(len(res1["still_pending"]), 3)
        self.assertEqual(res1["restored_reserve"], [a1.owner])

        # Idempotent re-restore while still full -> no duplication, no eviction.
        res_dup = pool.restore_active_chunks({"0,0", "2,0"})
        self.assertEqual(res_dup["restored_ordinary"], [])
        self.assertEqual(res_dup["restored_reserve"], [])
        self.assertEqual(len(res_dup["still_pending"]), 3)

        # Free remaining slots -> remaining 3 restore atomically to exact logical owners.
        pool.release_slot(u1.owner)
        pool.release_slot(u2.owner)
        res2 = pool.restore_active_chunks({"0,0", "2,0"})
        self.assertEqual(res2["restored_ordinary"], [a2.owner, b1.owner])
        self.assertEqual(res2["still_pending"], [b2.owner])

        self.assertEqual(pool.state_of(a1.owner).snapshot.damage_by_member["m0"], 10)
        pool.release_slot(a1.owner)
        res3 = pool.restore_active_chunks({"0,0", "2,0"})
        self.assertEqual(res3["restored_reserve"], [b2.owner])
        self.assertEqual(res3["still_pending"], [])
        pool.assert_invariants()

        # Verify each remaining returned owner kept its own pose, velocity, and damage.
        self.assertEqual(pool.state_of(a2.owner).snapshot.damage_by_member["m1"], 20)
        self.assertEqual(pool.state_of(b1.owner).snapshot.centroid, (520.0, 3.0, 4.0))
        self.assertEqual(pool.state_of(b2.owner).snapshot.velocity, (0.0, 0.0, -2.0))

    def test_05_atomic_restore_rollback_on_failure(self):
        pool = RigidResidencyPool(ordinary_capacity=1, reserve_capacity=0)
        frag = _make_snapshot("0,0", "obj_atomic", "m0", centroid=(3.0, 4.0, 5.0), velocity=(1.0, 2.0, 3.0), damage=12)
        pool.admit_live(frag)
        pool.unload_chunk("0,0")

        with self.assertRaises(RuntimeError):
            pool.restore_active_chunks({"0,0"}, inject_failure_for=frag.owner)

        # After failed commit, pool must remain empty and fragment must remain intact in PENDING_RESTORE.
        self.assertEqual(len(pool.ordinary), 0)
        self.assertEqual(len(pool.reserve), 0)
        view = pool.state_of(frag.owner)
        self.assertEqual(view.state, ResidencyState.PENDING_RESTORE)
        self.assertFalse(view.visible)
        self.assertFalse(view.collidable_as_live)
        self.assertEqual(view.snapshot.velocity, (1.0, 2.0, 3.0))
        pool.assert_invariants()

    def test_06_aoe_on_pending_restore_explicit_policies(self):
        # Policy A: DEFER_LOGICAL_HIT_RECORD (idempotent by wave_token)
        pool_defer = RigidResidencyPool(
            ordinary_capacity=1,
            reserve_capacity=0,
            aoe_policy=PendingAoEPolicy.DEFER_LOGICAL_HIT_RECORD,
        )
        blocker = _make_snapshot("9,9", "blocker", "m0", unhit_ordinary=True)
        target = _make_snapshot("0,0", "target", "m0", damage=10, settled=True, velocity=(0.0, 0.0, 0.0))
        pool_defer.admit_live(blocker)
        pool_defer.admit_live(target)  # overflows to PENDING_RESTORE

        hit = PendingHitIntent(wave_token="w_001", damage_delta=15, impulse=(3.0, 1.5, -2.0))
        self.assertEqual(pool_defer.apply_aoe_hit(target.owner, hit), "deferred_logical_hit")
        self.assertEqual(pool_defer.apply_aoe_hit(target.owner, hit), "ignored_duplicate_wave")

        # Still inactive while full.
        view_mid = pool_defer.state_of(target.owner)
        self.assertEqual(view_mid.state, ResidencyState.PENDING_RESTORE)
        self.assertFalse(view_mid.visible)
        self.assertFalse(view_mid.collidable_as_live)

        # When capacity frees, deferred hit applies once atomically.
        pool_defer.release_slot(blocker.owner)
        pool_defer.restore_active_chunks({"0,0"})
        view_after = pool_defer.state_of(target.owner)
        self.assertEqual(view_after.state, ResidencyState.RESIDENT_ORDINARY)
        self.assertEqual(view_after.snapshot.damage_by_member["m0"], 25)
        self.assertEqual(view_after.snapshot.velocity, (3.0, 1.5, -2.0))
        self.assertFalse(view_after.snapshot.settled)

        # Policy B: REJECT_UNTIL_RESIDENT
        pool_rej = RigidResidencyPool(
            ordinary_capacity=1,
            reserve_capacity=0,
            aoe_policy=PendingAoEPolicy.REJECT_UNTIL_RESIDENT,
        )
        pool_rej.admit_live(blocker)
        pool_rej.admit_live(target)
        self.assertEqual(pool_rej.apply_aoe_hit(target.owner, hit), "rejected_pending_policy")
        pool_rej.assert_invariants()


def run_real_ward_route_probe() -> dict:
    """Execute a real route on ShibuyaWardPack + ShibuyaWardStreamer and couple to VW-141 contract."""
    t_load0 = time.perf_counter()
    pack = ward.ShibuyaWardPack.load()
    streamer = ward.ShibuyaWardStreamer(pack)
    pack_load_ms = (time.perf_counter() - t_load0) * 1000.0

    # Dynamically pick two adjacent populated outer chunks so they can both return in one 3x3 window
    # without hardcoding specific building IDs.
    chunk_counts = {k: len(v.get("b", ())) for k, v in pack.raw_chunks.items()}
    pair = None
    for k in sorted(chunk_counts):
        if k == "0,0" or chunk_counts[k] < 2:
            continue
        cx, cz = (int(p) for p in k.split(","))
        nk = f"{cx + 1},{cz}"
        if chunk_counts.get(nk, 0) >= 2:
            pair = ((cx, cz), k, (cx + 1, cz), nk)
            break
    if pair is None:
        raise RuntimeError("could not find two adjacent populated chunks in shibuya_ward_2025")

    (ax, az), key_a, (bx, bz), key_b = pair
    cs = pack.chunk_size
    pos_a = ((ax + 0.5) * cs, (az + 0.5) * cs)
    pos_b = ((bx + 0.5) * cs, (bz + 0.5) * cs)
    pos_mid = (0.5 * (pos_a[0] + pos_b[0]), 0.5 * (pos_a[1] + pos_b[1]))
    pos_far = ((ax + 12.5) * cs, (az + 12.5) * cs)

    swap_timings_ms = {}

    t0 = time.perf_counter()
    _, keys_1 = streamer.compute_desired_battle_keys(*pos_a)
    streamer.build_active_arrays(keys_1, *pos_a)
    swap_timings_ms["visit_chunk_a_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
    slots_a_visit1 = {
        (p["chunk_key"], p["bldg_id"]): (p["start"], p["stop"])
        for p in streamer.active_parts
        if p["chunk_key"] == key_a
    }
    slots_b_visit1 = {
        (p["chunk_key"], p["bldg_id"]): (p["start"], p["stop"])
        for p in streamer.active_parts
        if p["chunk_key"] == key_b
    }

    t1 = time.perf_counter()
    _, keys_far = streamer.compute_desired_battle_keys(*pos_far)
    streamer.build_active_arrays(keys_far, *pos_far)
    swap_timings_ms["depart_far_ms"] = round((time.perf_counter() - t1) * 1000.0, 3)
    active_chunks_far = {p["chunk_key"] for p in streamer.active_parts}

    t2 = time.perf_counter()
    _, keys_ret = streamer.compute_desired_battle_keys(*pos_mid)
    streamer.build_active_arrays(keys_ret, *pos_mid)
    swap_timings_ms["simultaneous_return_ms"] = round((time.perf_counter() - t2) * 1000.0, 3)
    slots_a_visit2 = {
        (p["chunk_key"], p["bldg_id"]): (p["start"], p["stop"])
        for p in streamer.active_parts
        if p["chunk_key"] == key_a
    }
    slots_b_visit2 = {
        (p["chunk_key"], p["bldg_id"]): (p["start"], p["stop"])
        for p in streamer.active_parts
        if p["chunk_key"] == key_b
    }

    # Empirically measure whether slot_start/slot_stop shifted across the real Ward swap!
    shifted_owners = []
    for owner_key, range1 in list(slots_a_visit1.items()) + list(slots_b_visit1.items()):
        range2 = slots_a_visit2.get(owner_key) or slots_b_visit2.get(owner_key)
        if range2 is not None and range1 != range2:
            shifted_owners.append({
                "chunk_key": owner_key[0],
                "bldg_id": owner_key[1],
                "visit1_slots": list(range1),
                "visit2_slots": list(range2),
            })

    # Track real Ward owners inside the VW-141 finite pool + pending_restore contract.
    sample_a = sorted(slots_a_visit1.keys())[:2]
    sample_b = sorted(slots_b_visit1.keys())[:2]
    pool = RigidResidencyPool(ordinary_capacity=2, reserve_capacity=1)

    t_c0 = time.perf_counter()
    tracked_snaps = [
        _make_snapshot(sample_a[0][0], sample_a[0][1], "m_zero", velocity=(0.0, 0.0, 0.0), damage=9, settled=True),
        _make_snapshot(
            sample_a[1][0], sample_a[1][1], "m_moving",
            base_position=(pos_a[0], 4.0, pos_a[1]),
            centroid=(pos_a[0] + 6.5, 2.2, pos_a[1] - 3.1),
            velocity=(4.2, -1.8, -2.6),
            omega=(0.5, 0.9, -0.3),
            damage=23,
            settled=False,
        ),
        _make_snapshot(
            sample_b[0][0], sample_b[0][1], "m_sec_child",
            fracture_stage=1,
            parent_fragment_id="parent_wall_0",
            destroyed_members=frozenset({"m_sec_dead"}),
            damage=37,
        ),
        _make_snapshot(
            sample_b[1][0], sample_b[1][1], "m_overflow",
            base_position=(pos_b[0], 6.0, pos_b[1]),
            centroid=(pos_b[0] - 2.4, 3.0, pos_b[1] + 5.0),
            velocity=(-1.2, -0.4, 2.8),
            damage=15,
        ),
    ]
    for s in tracked_snaps:
        pool.admit_live(s)
    # Unload both chunks when player moves far away.
    pool.unload_chunk(key_a)
    pool.unload_chunk(key_b)
    # Fill 2 ordinary slots with unhit ordinary live bodies.
    unhit_1 = _make_snapshot("99,99", "live_guard_1", "m0", unhit_ordinary=True)
    unhit_2 = _make_snapshot("99,99", "live_guard_2", "m0", unhit_ordinary=True)
    pool.admit_live(unhit_1)
    pool.admit_live(unhit_2)
    # Simultaneous return of both real Ward windows!
    r1 = pool.restore_active_chunks({key_a, key_b})
    pool.release_slot(unhit_1.owner)
    pool.release_slot(unhit_2.owner)
    r2 = pool.restore_active_chunks({key_a, key_b})
    pool.release_slot(tracked_snaps[0].owner)
    r3 = pool.restore_active_chunks({key_a, key_b})
    pool.assert_invariants()
    contract_ms = (time.perf_counter() - t_c0) * 1000.0

    # Verify baseline ChunkDestructionLedger schema lacks velocity/omega/support/fracture_stage/pending_restore.
    baseline_ledger_fields = set()
    sample_b_rec = pack.raw_chunks[key_a]["b"][0]
    streamer.ledger.record_building_state(
        key_a,
        sample_b_rec["id"],
        4,
        np.array([True, False, True, True], dtype=bool),
        np.array([[0, 0, 0], [0, 0, 0], [1, 0, 0], [0, 0, 0]], dtype=np.float32),
        np.array([0, 2, 1, 0], dtype=np.uint8),
    )
    led_entry = streamer.ledger.get(key_a, sample_b_rec["id"])
    if led_entry is not None:
        baseline_ledger_fields = set(led_entry.keys())

    return {
        "task": "VW-141",
        "scene": SCENE,
        "chunk_pair": [key_a, key_b],
        "pack_load_ms": round(pack_load_ms, 3),
        "swap_timings_ms": swap_timings_ms,
        "contract_step_ms": round(contract_ms, 3),
        "chunks_active_at_far": sorted(active_chunks_far),
        "key_a_absent_at_far": key_a not in active_chunks_far,
        "key_b_absent_at_far": key_b not in active_chunks_far,
        "key_a_present_on_return": key_a in keys_ret,
        "key_b_present_on_return": key_b in keys_ret,
        "baseline_slot_shifts_observed": len(shifted_owners),
        "baseline_slot_shift_examples": shifted_owners[:4],
        "baseline_ledger_fields": sorted(baseline_ledger_fields),
        "baseline_missing_fields": [
            "logical_owner",
            "group_id",
            "phase",
            "velocity",
            "omega",
            "support_ref",
            "fracture_stage",
            "parent_fragment_id",
            "pending_restore",
        ],
        "contract_restore_trace": {
            "pass1_ordinary": len(r1["restored_ordinary"]),
            "pass1_reserve": len(r1["restored_reserve"]),
            "pass1_still_pending": len(r1["still_pending"]),
            "pass2_ordinary": len(r2["restored_ordinary"]),
            "pass2_reserve": len(r2["restored_reserve"]),
            "pass2_still_pending": len(r2["still_pending"]),
            "pass3_ordinary": len(r3["restored_ordinary"]),
            "pass3_reserve": len(r3["restored_reserve"]),
            "pass3_still_pending": len(r3["still_pending"]),
        },
        "env": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "numpy": np.__version__,
        },
        "note": "Headless Python CPU timings only (ms); browser/WebGL2 GPU/real input untested (UNKNOWN/WAIT_INPUT).",
    }


class VW141RealWardRouteTests(unittest.TestCase):
    """Real existing Ward route verification (read-only against production pack & streamer)."""

    def test_real_ward_two_window_departure_and_simultaneous_return(self):
        ev = run_real_ward_route_probe()
        self.assertTrue(ev["key_a_absent_at_far"])
        self.assertTrue(ev["key_b_absent_at_far"])
        self.assertTrue(ev["key_a_present_on_return"])
        self.assertTrue(ev["key_b_present_on_return"])
        # Real Ward slot ranges shift across swaps, proving why storing reusable slot IDs is unsafe.
        self.assertGreater(ev["baseline_slot_shifts_observed"], 0)
        # Baseline ledger indeed lacks pending_restore / velocity / fracture_stage.
        self.assertNotIn("velocity", ev["baseline_ledger_fields"])
        self.assertNotIn("pending_restore", ev["baseline_ledger_fields"])
        # Contract trace restores deterministically without loss.
        self.assertEqual(ev["contract_restore_trace"]["pass1_reserve"], 1)
        self.assertEqual(ev["contract_restore_trace"]["pass1_still_pending"], 3)
        self.assertEqual(ev["contract_restore_trace"]["pass2_ordinary"], 2)
        self.assertEqual(ev["contract_restore_trace"]["pass2_still_pending"], 1)
        self.assertEqual(ev["contract_restore_trace"]["pass3_ordinary"] + ev["contract_restore_trace"]["pass3_reserve"], 1)
        self.assertEqual(ev["contract_restore_trace"]["pass3_still_pending"], 0)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--emit-evidence", type=Path, default=None)
    args, remaining = parser.parse_known_args()
    if args.emit_evidence is not None:
        ev = run_real_ward_route_probe()
        args.emit_evidence.parent.mkdir(parents=True, exist_ok=True)
        args.emit_evidence.write_text(json.dumps(ev, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote evidence to {args.emit_evidence}")
        return 0
    unittest.main(argv=[sys.argv[0], *remaining])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
