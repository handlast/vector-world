"""Independent VW-141 residency audit. No production changes or replay input.

Default emits a JSON result. --strict exits 1 when the submitted model or the
existing production pressure control does not meet the proposed contract.
The production control intentionally seeds physics pressure in actual Ward
members; it does not claim natural battle pressure or the city runtime.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
import json
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

from vw141_rigid_residency_contract import (
    ContractViolation, FragmentSnapshot, LogicalOwner, PendingAoEPolicy,
    PendingHitIntent, RigidResidencyPool, ResidencyState,
    reject_forbidden_slot_fields,
)


def snapshot(i, chunk="0,0", *, scene="ward", **kwargs):
    vals = dict(owner=LogicalOwner(scene, chunk, "wall", f"m{i}"),
                group_id="group", phase="airborne", base_position=(0.0, 9.0, 0.0),
                centroid=(1.0, 9.0, 2.0), velocity=(1.0, -2.0, 3.0),
                omega=(0.1, 0.2, 0.3), local_offsets=((0.0, 0.0, 0.0),),
                radius_y=0.6, support_ref="ledge", collapse_mode="fall",
                collapse_phase="airborne", fracture_stage=1, parent_fragment_id="parent",
                damage_by_member={f"m{i}": 23}, destroyed_members=frozenset({"dead"}))
    vals.update(kwargs)
    return FragmentSnapshot(**vals)


def fingerprint(p):
    return ([(k, v.to_dict()) for k, v in p.ordinary.items()],
            [(k, v.to_dict()) for k, v in p.reserve.items()],
            [(k, v.to_dict()) for k, v in p.pending_restore.items()],
            list(p.pending_order), [(k, v.to_dict()) for k, v in p.destroyed.items()],
            [dict(e) for e in p.events], set(p._applied_wave_tokens))


def pure_audit():
    cases = {}
    def check(name, ok, evidence):
        cases[name] = {"status": "PASS" if ok else "FAIL", "evidence": evidence}

    # Exact ordinary pressure, declared prospective reserve pressure, then one extra.
    p = RigidResidencyPool(ordinary_capacity=112, reserve_capacity=64)
    guards = [snapshot(i, "9,9", unhit_ordinary=True) for i in range(112)]
    backup = [snapshot(i + 112, "8,8") for i in range(64)]
    for s in guards + backup:
        p.admit_live(s)
    target = snapshot(176, "1,0", centroid=(0.0, 9.0, 0.0))
    target_state = p.admit_live(target)
    hidden = p.state_of(target.owner)
    old_guard_data = {s.owner: p.state_of(s.owner).snapshot.to_dict() for s in guards}
    skipped = p.restore_active_chunks({"1,0"})
    p.release_slot(backup[-1].owner)
    restored = p.restore_active_chunks({"0,0", "1,0"})
    p.assert_invariants()
    now = p.state_of(target.owner)
    same_guards = all(p.state_of(o).snapshot.to_dict() == snap
                      for o, snap in old_guard_data.items())
    check("standalone_full_112_plus_64_plus_1", (
        target_state == ResidencyState.PENDING_RESTORE
        and not hidden.visible and not hidden.collidable_as_live
        and skipped["still_pending"] == [target.owner]
        and restored["restored_reserve"] == [target.owner]
        and now.snapshot.to_dict() == target.to_dict() and same_guards),
        {"normal_unchanged": len(guards) if same_guards else 0,
         "pending_invisible": not hidden.visible, "pending_noncollidable": not hidden.collidable_as_live,
         "restored_reserve": len(restored["restored_reserve"]),
         "pose_velocity_damage_lineage_equal": now.snapshot.to_dict() == target.to_dict()})

    # Two windows return at once; fail the second commit after the first fits.
    p = RigidResidencyPool(ordinary_capacity=1, reserve_capacity=1)
    a, b = snapshot(1, "1,0"), snapshot(2, "2,0")
    for s in (a,b):
        p.admit_live(s)
        p.unload_chunk(s.owner.chunk_key)
    before = fingerprint(p)
    failed = False
    try:
        p.restore_active_chunks({"1,0", "2,0"}, inject_failure_for=b.owner)
    except RuntimeError:
        failed = True
    check("two_window_batch_atomicity", failed and before == fingerprint(p),
          {"injected": failed, "first_record_state": p.state_of(a.owner).state.value,
           "second_record_state": p.state_of(b.owner).state.value, "state_unchanged": before == fingerprint(p)})

    # A conflicting duplicate cannot change state, but accepting as a clean
    # replay hides freshness conflicts. No generation field exists at all.
    p = RigidResidencyPool(ordinary_capacity=1, reserve_capacity=0)
    current = snapshot(3)
    p.admit_live(current)
    exact_replay = p.admit_live(current)
    stale = replace(current, destroyed=True, damage_by_member={"m3": 1})
    # There is deliberately no generation input: the model cannot separate
    # a delayed tombstone from the current state for the same logical ID.
    stale_rejected = False
    try:
        p.admit_live(stale)
    except ContractViolation:
        stale_rejected = True
    check("stale_tombstone_cannot_delete_live", stale_rejected and p.state_of(current.owner).visible,
          {"exact_replay": exact_replay.value, "conflict_rejected": stale_rejected,
           "live_state_after_tombstone": p.state_of(current.owner).state.value,
           "schema_has_generation": "generation" in current.to_dict()["owner"]})

    # A returning backup fragment should preserve whether it was in a backup
    # pool (not conflate it with current allocation) and all replay fields.
    p = RigidResidencyPool(ordinary_capacity=1, reserve_capacity=1)
    s = snapshot(4, displacement_eps=0.125)
    p.admit_live(s, prefer_reserve=True)
    p.unload_chunk("0,0")
    pending = p.state_of(s.owner).snapshot.to_dict()
    p.restore_active_chunks({"0,0"})
    check("record_original_pool_and_serialized_pose", (
        pending.get("original_pool") == "reserve"
        and pending.get("displacement_eps") == 0.125),
        {"persisted_fields": sorted(pending), "result_pool": p.state_of(s.owner).state.value,
         "round_trip_reader": hasattr(FragmentSnapshot, "from_dict")})

    p = RigidResidencyPool(ordinary_capacity=1, reserve_capacity=0)
    a, b = snapshot(5), snapshot(6, scene="other_ward")
    for s in (a,b):
        p.admit_live(s)
        p.unload_chunk(s.owner.chunk_key)
    # Model has a scene in the identity, but selectors only receive chunk numbers.
    p.restore_active_chunks({"0,0"})
    p.release_slot(a.owner)
    p.restore_active_chunks({"0,0"})
    check("activation_scoped_to_scene", p.state_of(b.owner).state == ResidencyState.PENDING_RESTORE,
          {"inactive_scene_state": p.state_of(b.owner).state.value})

    for policy in PendingAoEPolicy:
        p = RigidResidencyPool(ordinary_capacity=1, reserve_capacity=0, aoe_policy=policy)
        blocker, target = snapshot(7, "9,9", unhit_ordinary=True), snapshot(8, settled=True)
        p.admit_live(blocker)
        p.admit_live(target)
        intent = PendingHitIntent("wave_once", 9, (1.0, 2.0, 3.0))
        first, duplicate = p.apply_aoe_hit(target.owner, intent), p.apply_aoe_hit(target.owner, intent)
        p.release_slot(blocker.owner)
        p.restore_active_chunks({"0,0"})
        live = p.state_of(target.owner).snapshot
        did_defer = policy == PendingAoEPolicy.DEFER_LOGICAL_HIT_RECORD
        check(f"standalone_policy_{policy.value}", (
            first == ("deferred_logical_hit" if did_defer else "rejected_pending_policy")
            and duplicate == ("ignored_duplicate_wave" if did_defer else "rejected_pending_policy")
            and live.damage_by_member["m8"] == (32 if did_defer else 23)
            and live.velocity == ((2.0, 0.0, 6.0) if did_defer else target.velocity)),
            {"first": first, "duplicate_before_restore": duplicate,
             "damage_after_restore": live.damage_by_member["m8"], "velocity": live.velocity})

    # Reject invalid hits before they poison live/pending; both code paths
    # exist and an admitted NaN can also block any later restore in that queue.
    for pending in (False,True):
        p = RigidResidencyPool(ordinary_capacity=0 if pending else 1, reserve_capacity=0)
        s = snapshot(9)
        p.admit_live(s)
        before = fingerprint(p)
        rejected = False
        try:
            p.apply_aoe_hit(s.owner, PendingHitIntent("bad", -2, (float("nan"), 0.0, 0.0)))
        except ContractViolation:
            rejected = True
        after = fingerprint(p)
        check(f"non_finite_hit_atomic_{'pending' if pending else 'live'}", rejected and before == after,
              {"rejected": rejected, "state_unchanged": before == after})

    p = RigidResidencyPool(ordinary_capacity=1, reserve_capacity=0)
    s = snapshot(10, settled=True, velocity=(0.0,0.0,0.0))
    p.admit_live(s)
    p.apply_aoe_hit(s.owner, PendingHitIntent("wake", 1, (1.0, 0.0, 0.0)))
    altered = p.state_of(s.owner).snapshot
    check("standalone_live_impulse_wakes", not altered.settled,
          {"settled": altered.settled, "velocity": altered.velocity})

    p = RigidResidencyPool(ordinary_capacity=1, reserve_capacity=0)
    s = snapshot(11, settled=False)
    p.admit_live(s)
    p.apply_aoe_hit(s.owner, PendingHitIntent("kept", 1, (0.0,0.0,0.0)))
    p.release_slot(s.owner)
    view = p.state_of(s.owner)
    check("live_slot_release_cannot_discard_motion_or_damage", view is not None,
          {"tracked_after_release": view is not None})

    invalid = {"nested": [{"sloT_StARt": 13}]}
    try:
        reject_forbidden_slot_fields(invalid)
    except ContractViolation:
        rejected = True
    else:
        rejected = False
    check("nested_forbidden_slot_field", rejected, {"rejected": rejected})
    return cases


def ward_pressure_audit():
    import numpy as np
    from web_bridge import ArenaBridge
    from scene_destruction import DebrisChunk, RigidBlock, find_debris_block, MAX_ACTIVE_BLOCKS

    begin = time.perf_counter()
    bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
    try:
        g, streamer = bridge.game, bridge._ward_streamer
        ras = g.rasterizer
        go, su = bridge._duelist("gojo_satoru"), bridge._duelist("ryomen_sukuna")
        go._player_controlled = True
        go.anchor, su.anchor = (0., 12.), (18., 0.)
        bridge._sync_ward_streamer()
        bid = "shibuya2025-layout-v1:557eda346632"  # existing QFRONT test fixture
        def part():
            return next((v for v in streamer.active_parts if v["bldg_id"] == bid), None)
        building = part()
        sl = np.arange(building["start"], building["stop"], dtype=np.intp)
        suitable = sl[ras.active[sl] & (ras.positions[sl,1] > 3.0)]
        if len(suitable) < MAX_ACTIVE_BLOCKS+1:
            raise RuntimeError("QA fixture has insufficient live source members")
        rigid_ids, dead = suitable[:MAX_ACTIVE_BLOCKS], int(suitable[MAX_ACTIVE_BLOCKS])
        local_zero, local_moved = [int(x-building["start"]) for x in rigid_ids[:2]]
        local_dead = int(dead-building["start"])
        blocks = []
        for j, i in enumerate(rigid_ids):
            i = int(i)
            ix = np.array([i], dtype=np.intp)
            p = ras.positions[ix].astype(np.float32)
            offset = (0.35, -0.1, 0.15) if j == 1 else (0.0,0.0,0.0)
            ras.offsets[i] = offset
            vel = (2.5,-1.2,0.9) if j < 2 else (0.0,0.0,0.0)
            omega = (0.125, -0.25, 0.75) if j < 2 else (0.0,0.0,0.0)
            blocks.append(RigidBlock(ix, p, np.zeros((1,3), dtype=np.float32),
                (p[0] + offset).astype(np.float32), np.array(vel, dtype=np.float32),
                np.array(omega, dtype=np.float32), 0.6,
                fracture_stage=1 if j==1 else 0, collapse_mode="fall", collapse_phase="airborne"))
        g.debris_chunks = [DebrisChunk(rigid_ids.copy(), blocks, 4.0, "blast", (0., 0., 0.))]
        g._destruction_claimed[rigid_ids] = True
        g.slash_system.claimed[rigid_ids] = True
        g._destruction_damage[rigid_ids[:2]] = [9,31]
        g._destruction_claimed[dead] = True
        g.slash_system.claimed[dead] = True
        ras.active[dead] = False

        def capture(part_record):
            def member(local):
                i = part_record["start"]+local
                block = find_debris_block(g, i)
                return {"slot": i, "render_active": bool(ras.active[i]),
                        "claimed": bool(g._destruction_claimed[i]),
                        "offset": ras.offsets[i].tolist(),
                        "damage": int(g._destruction_damage[i]),
                        "rigid_body": None if block is None else {
                            "position": block.centroid.tolist(), "velocity": block.velocity.tolist(),
                            "omega": block.omega.tolist(), "settled": bool(block.settled),
                            "fracture_stage": block.fracture_stage}}
            return {"zero": member(local_zero), "moved": member(local_moved), "dead": member(local_dead),
                    "ordinary_count": sum(len(ch.blocks) for ch in g.debris_chunks),
                    "reserve_count": len(getattr(g, "_small_freefall_blocks", ())),
                    "reserve_present": hasattr(g, "_small_freefall_blocks")}
        before = capture(building)
        oldslot = before["zero"]["slot"]
        visits = []
        for _ in range(2):
            # Real streamer, no mock in the data path; direct QA fixture movement,
            # no claims of natural input or real-time GPU.
            go.anchor, su.anchor = (1100., 0.), (1100., 10.)
            bridge._sync_ward_streamer()
            absent = part() is None
            alias = next((p["bldg_id"] for p in streamer.active_parts
                          if p["start"] <= oldslot < p["stop"]), None)
            go.anchor, su.anchor = (0., 12.), (18., 0.)
            bridge._sync_ward_streamer()
            after = capture(part())
            visits.append({"truly_unloaded": absent, "away_owner_at_old_slot": alias,
                           "returned": after})
        return {"status": "PASS" if all(v["truly_unloaded"] and
                    all(v["returned"][m]["rigid_body"] == before[m]["rigid_body"]
                        for m in ("zero","moved")) and
                    not v["returned"]["dead"]["render_active"] for v in visits) else "FAIL",
                "fixture": "112 live ordinary production rigid records + one destroyed-member control; production reserve not implemented",
                "before": before, "visits": visits,
                "elapsed_ms": (time.perf_counter()-begin)*1000.0}
    finally:
        bridge.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--pure-only", action="store_true")
    args = parser.parse_args()
    audit = {"standalone":pure_audit(),
             "ward_production_pressure_control": {"status":"UNTESTED"} if args.pure_only else ward_pressure_audit(),
             "actual_city_connected_runtime":"WAIT_INPUT",
             "game_input_browser_GL_GPU_pixels":"UNTESTED"}
    print(json.dumps(audit, indent=2, allow_nan=False))
    return int(args.strict and (
        any(c["status"]!="PASS" for c in audit["standalone"].values())
        or audit["ward_production_pressure_control"]["status"]!="PASS"))


if __name__ == "__main__":
    raise SystemExit(main())
