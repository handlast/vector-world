"""Offline reference-model tests, not a Ward integration or frame benchmark."""
from dataclasses import replace
import copy
import json
import unittest

from vw141_rigid_residency_contract import (
    ContractViolation, FragmentSnapshot, LogicalOwner, PendingHitIntent,
    PendingAoEPolicy, ResidencyState as R, RigidResidencyPool as Pool,
)


def fragment(i, *, scene="ward", epoch=0, chunk="q", **kw):
    default = dict(owner=LogicalOwner(scene,chunk,"wall",str(i),epoch),
                   group_id="family",phase="air",base_position=(1,2,3),
                   centroid=(1.2,5,3),velocity=(-1,.5,4),omega=(1,0,.2),
                   local_offsets=((1,2,3),),radius_y=.6,support_ref="ledge",
                   remaining_lifetime_s=3.25, displacement_eps=.006,
                   fracture_stage=2,parent_fragment_id="parent",
                   collapse_mode="drop",collapse_phase="falling",
                   damage_by_member={str(i):5},destroyed_members=frozenset({"a"}))
    return FragmentSnapshot(**(default|kw))


def wire(p):
    return json.dumps(p.to_dict(), allow_nan=False,sort_keys=True,separators=(",",":"))


def clone(p):
    return Pool.from_dict(json.loads(wire(p)))


class Revised(unittest.TestCase):
    def test_snapshot_json_complete_nonaliased(self):
        s=fragment(1)
        d=json.loads(json.dumps(s.to_dict(),allow_nan=False))
        r=FragmentSnapshot.from_dict(d)
        self.assertEqual(s,r)
        d["damage_by_member"]["1"]=0
        self.assertEqual(r.damage_by_member["1"],5)

    def test_malformed_snapshot_exact_schema(self):
        s=fragment(1).to_dict()
        for k,v in [("owner",dict(s["owner"],slot=7)),("owner",dict(s["owner"],generation=True)),
                    ("radius_y",True),("displacement_eps",float("inf")),("remaining_lifetime_s",-1),
                    ("pending_hits",[{"wave_token":"x","damage_delta":1,"impulse":[0,0,0],"omega_delta":[0,0,0]}]),
                    ("velocity",[float("nan"),1,2]),("velocity",["1",2,3]),("velocity",[]),
                    ("phase",1),("local_offsets",[]),("damage_by_member",{"x":-2}),("settled",1),
                    ("wave_history",["a","a"]),("destroyed_members",["1"]),("destroyed_members",["a","a"]),
                    ("schema_version",True),("original_pool","trash")]:
            with self.subTest(k=k,v=v),self.assertRaises(ContractViolation):
                FragmentSnapshot.from_dict(s|{k:v})
        with self.assertRaises(ContractViolation):
            FragmentSnapshot.from_dict({k:v for k,v in s.items() if k != "remaining_lifetime_s"})

    def test_checkpoint_tamper_rejects_state_or_capacity(self):
        p=Pool(ordinary_capacity=1,reserve_capacity=1)
        a=fragment(0); p.admit_live(a)
        for mode in ("duplicate","dead_as_live","foreign_live","bad_policy","invalid_generation","over_capacity","extra_bucket"):
            d=json.loads(wire(p))
            if mode=="duplicate":
                d["records"]["reserve"].append(copy.deepcopy(d["records"]["ordinary"][0]))
            elif mode=="dead_as_live":
                d["records"]["ordinary"][0]["destroyed"]=True
            elif mode=="foreign_live":
                d["active_scene"]="other"; d["generations"]["other"]=1
            elif mode=="bad_policy":
                d["policy"]="other"
            elif mode=="invalid_generation":
                d["records"]["ordinary"][0]["owner"]["generation"]=1
            elif mode=="over_capacity":
                d["ordinary_capacity"]=0
            else:
                d["records"]["stale"]=[]
            with self.subTest(mode=mode),self.assertRaises(ContractViolation): Pool.from_dict(d)

    def test_resume_deferred_recipient_and_event_idempotence(self):
        p=Pool(ordinary_capacity=1,reserve_capacity=0)
        p.select_scene("ward",4)
        g=fragment("guard",epoch=4,chunk="other")
        a=fragment(1,epoch=4,settled=True)
        b=fragment(2,epoch=4)
        for s in (g,a,b): p.admit_live(s)
        h=PendingHitIntent("pulse",7,(1,0,0),(.25,0,0))
        self.assertEqual(p.apply_aoe_hit(a.owner,h),"deferred_logical_hit")
        q=clone(p)
        self.assertEqual(wire(p),wire(q))
        self.assertEqual(q.apply_aoe_hit(a.owner,h),"ignored_duplicate_wave")
        q.release_slot(g.owner)
        out=q.restore_active_chunks({"q"},scope=("ward",4))
        self.assertEqual((out["restored_ordinary"],out["still_pending"]),([a.owner],[b.owner]))
        s=clone(q).state_of(a.owner).snapshot
        self.assertEqual((s.velocity,s.omega,s.damage_by_member,s.pending_hits,s.remaining_lifetime_s,s.settled),
                         ((0,.5,4),(1.25,0,.2),{"1":12},(),3.25,False))
        self.assertEqual(clone(q).apply_aoe_hit(a.owner,h),"ignored_duplicate_wave")

    def test_stale_epoch_and_delayed_scene_callbacks(self):
        p=Pool(ordinary_capacity=1,reserve_capacity=1)
        a=fragment(1); p.admit_live(a); p.destroy(a.owner)
        p.select_scene("ward",1)
        live=fragment(1,epoch=1)
        p.admit_live(live)
        before=wire(p)
        for f in (lambda:p.admit_live(replace(a,destroyed=True)),lambda:p.destroy(a.owner),
                  lambda:p.select_scene("ward",0),lambda:p.unload_chunk("q",scope=("ward",0)),
                  lambda:p.restore_active_chunks({"q"},scope=("ward",0))):
            with self.assertRaises(ContractViolation): f()
            self.assertEqual(before,wire(p))
        self.assertIsNone(p.state_of(a.owner)); self.assertTrue(p.state_of(live.owner).visible)
        p.select_scene("next",2)
        with self.assertRaises(ContractViolation): p.restore_active_chunks({"q"},scope=("ward",1))
        self.assertEqual(p.state_of(live.owner).state,R.PENDING_RESTORE)
        p.select_scene("ward",1); p.restore_active_chunks({"q"},scope=("ward",1))
        self.assertTrue(p.state_of(live.owner).visible)

    def test_reject_poison_before_ack_or_mutation(self):
        for capacity in (1,0):
            p=Pool(ordinary_capacity=capacity,reserve_capacity=0)
            a=fragment(1,velocity=(1e308,0,0)); p.admit_live(a)
            before=wire(p)
            for h in (PendingHitIntent("bad",1,(1e308,0,0)),PendingHitIntent("bad",True,(0,0,0)),
                      PendingHitIntent("",0,(0,0,0)), PendingHitIntent("bad",1,(0,0,0),(float("nan"),0,0))):
                with self.assertRaises(ContractViolation): p.apply_aoe_hit(a.owner,h)
                self.assertEqual(wire(p),before)
            self.assertNotIn("bad",p.state_of(a.owner).snapshot.wave_history)

    def test_whole_batch_atomic_fifo_checkpoint(self):
        p=Pool(ordinary_capacity=2,reserve_capacity=1)
        members=[fragment(i,chunk=str(i)) for i in range(4)]
        for s in members:
            p.admit_live(s); p.unload_chunk(s.owner.chunk_key)
        p=clone(p)
        for s in members[:3]:
            before=wire(p),copy.deepcopy(p.events)
            with self.assertRaises(RuntimeError):
                p.restore_active_chunks({"0","1","2","3"},inject_failure_for=s.owner)
            self.assertEqual((wire(p),p.events),before)
        out=p.restore_active_chunks({"0","1","2","3"})
        self.assertEqual(out["restored_ordinary"],[m.owner for m in members[:2]])
        self.assertEqual(out["restored_reserve"],[members[2].owner])
        self.assertEqual(out["still_pending"],[members[3].owner])

    def test_original_pool_when_fallback_and_archived_lifetime(self):
        p=Pool(ordinary_capacity=1,reserve_capacity=1)
        a=fragment(1); b=fragment(2,chunk="other")
        p.admit_live(a,prefer_reserve=True); p.unload_chunk("q")
        p.admit_live(b,prefer_reserve=True)
        p.restore_active_chunks({"q"})
        v=p.state_of(a.owner)
        self.assertEqual((v.state,v.snapshot.original_pool),(R.RESIDENT_ORDINARY,"reserve"))
        p.release_slot(a.owner)
        q=clone(p)
        self.assertFalse(q.state_of(a.owner).visible)
        self.assertEqual(q.state_of(a.owner).state,R.ARCHIVED)
        q.destroy(b.owner); self.assertTrue(q.request_archived(a.owner))
        q.restore_active_chunks({"q"})
        self.assertEqual(q.state_of(a.owner).state,R.RESIDENT_RESERVE)
        self.assertEqual(q.state_of(a.owner).snapshot.remaining_lifetime_s,3.25)

    def test_tombstone_roundtrip_and_conflict(self):
        p=Pool(ordinary_capacity=0,reserve_capacity=0)
        a=fragment(1,destroyed=True)
        self.assertEqual(p.admit_live(a),R.DESTROYED)
        q=clone(p)
        self.assertEqual(q.admit_live(a),R.DESTROYED)
        with self.assertRaises(ContractViolation): q.admit_live(replace(a,destroyed=False))
        self.assertEqual(q.state_of(a.owner).state,R.DESTROYED)

    def test_angular_only_wakes_both_paths(self):
        for capacity in (1,2):
            p=Pool(ordinary_capacity=capacity,reserve_capacity=0)
            g=fragment(0,chunk="other"); a=fragment(1,settled=True,velocity=(0,0,0),omega=(0,0,0))
            p.admit_live(g); p.admit_live(a)
            p.apply_aoe_hit(a.owner,PendingHitIntent("spin",0,(0,0,0),(0,0,3)))
            p.release_slot(g.owner); p.restore_active_chunks({"q"})
            self.assertFalse(p.state_of(a.owner).snapshot.settled)
            self.assertEqual(p.state_of(a.owner).snapshot.omega,(0,0,3))

    def test_same_scene_reused_residency_rejects_old_tombstone_and_hit(self):
        p=Pool(ordinary_capacity=1,reserve_capacity=0)
        a=fragment("one")
        p.admit_live(a); epoch=p.mount_epoch(a.owner)
        p.unload_chunk("q",scope=("ward",0))
        p.restore_active_chunks({"q"},scope=("ward",0)); p=clone(p)
        self.assertGreater(p.mount_epoch(a.owner),epoch)
        before=wire(p)
        for call in (lambda: p.destroy(a.owner,expected_epoch=epoch),
                     lambda: p.release_slot(a.owner,expected_epoch=epoch),
                     lambda: p.apply_aoe_hit(a.owner,PendingHitIntent("stale",7,(1,0,0)),expected_epoch=epoch)):
            with self.assertRaises(ContractViolation): call()
            self.assertEqual(before,wire(p))
        self.assertEqual(p.apply_aoe_hit(a.owner,PendingHitIntent("real",7,(1,0,0)),expected_epoch=p.mount_epoch(a.owner)),"applied_live")
