import unittest
from dataclasses import replace
import numpy as np
from unittest.mock import patch
import domain_engine as de
from test_domain_geometry import actor,world,VOID,SHRINE
import scene_destruction as sd
from web_bridge import ArenaBridge

class FieldFollowup(unittest.TestCase):
    def test_paid_void_exposure_locks_late_cast_not_first_tick_and_does_not_freeze_allies(self):
        a=actor("void","a",0,skill=VOID.domain_id);b=actor("foe","b",2,skill=SHRINE.domain_id)
        immune=actor("adapted","b",3);immune.adaptation_immune={"domain_void"};immune.adaptation_stacks={}
        ally=actor("ally","a",2); g=world(a,b,immune,ally);dm=de.DomainManager()
        f=dm.expand(g,a,VOID);b.ai_pending_skill="pending"
        self.assertFalse(de.void_controlled(b))
        dm.update(g,.01)
        self.assertTrue(de.void_controlled(b));self.assertIs(b._void_lock_sources[a.identifier],f)
        self.assertEqual(b.ai_pending_skill,"");self.assertFalse(de.void_controlled(immune));self.assertFalse(de.void_controlled(ally))
        self.assertIsNone(dm.expand(g,b,SHRINE));b.anchor=(20.,0.)
        dm.update(g,.01);self.assertFalse(de.void_controlled(b))
        b.anchor=(2.,0.);dm.update(g,.01);self.assertTrue(de.void_controlled(b))
        dm.reset();self.assertFalse(de.void_controlled(b));self.assertIsNotNone(dm.expand(g,b,SHRINE))

    def test_explicit_ally_counter_releases_held_target_only_with_real_overlap(self):
        a=actor("void","a",0,skill=VOID.domain_id);b=actor("victim","b",3)
        c=actor("helper","b",11,skill=SHRINE.domain_id)
        g=world(a,b,c);dm=de.DomainManager();dm.expand(g,a,VOID);dm.update(g,.02)
        self.assertTrue(de.void_controlled(b));dm.expand(g,c,replace(SHRINE,radius=12.))
        self.assertIsNotNone(dm.clash);self.assertFalse(de.void_controlled(b))
        dm.update(g,.02);self.assertFalse(de.void_controlled(b))

    def test_furnace_wider_than_shrine_hurts_in_new_annulus_not_beyond_boundary(self):
        s=actor("shrine","b",0,skill=SHRINE.domain_id);t=actor("target","a",3)
        rim=actor("rim","a",58);out=actor("out","a",72.01);ally=actor("ally","b",58)
        g=world(s,t,rim,out,ally);dm=de.DomainManager();dom=dm.expand(g,s,de.BUILTIN_DOMAINS["malevolent_shrine"])
        dom.dust_fuel=100;t.ai_telegraph=5.
        with patch("scene_destruction.queue_wave") as q:
            dm.update(g,.1);dm.update(g,.90)
        self.assertEqual(dom.spec.radius,42);self.assertEqual(q.call_args.args[3],72)
        self.assertAlmostEqual(rim.hp,rim.max_hp-175)
        self.assertEqual(out.hp,out.max_hp);self.assertEqual(ally.hp,ally.max_hp)
        self.assertEqual(dm.domain_events[-1]["terrain_radius"],72)
        self.assertEqual(dm.domain_events[-1]["radius"],72)

    def test_repeated_direct_cuts_break_steel_support_in_real_district(self):
        b=ArenaBridge("shibuya_open");self.addCleanup(b.close);g=b.game
        sd._ensure_state(g); bldg=min(g._bonded_assemblies,key=lambda a:abs(g.rasterizer.positions[a.all_ids,0].mean()-55))
        ids=bldg.ids["post-0-0"];x,y,z=g.rasterizer.positions[ids[0]]
        s=b._duelist("ryomen_sukuna");s.anchor=(float(x),float(z));s.base_y=float(y)-1.5
        f=g.domain_manager.expand(g,s);g.domain_manager.update(g,.65)
        self.assertFalse(g._destruction_claimed[ids].all())
        for i in range(15):
            g.domain_manager.update(g,.65)
            if g._destruction_claimed[ids].all():break
        self.assertTrue(g._destruction_claimed[ids].all());self.assertTrue(any(bldg.groups))
        self.assertTrue(any(blk.assembly is bldg for ch in g.debris_chunks for blk in ch.blocks))
        self.assertLessEqual(len(f.terrain_field.contacts),4)

    def test_real_prepared_rescue_from_public_player_lock_until_contact(self):
        from test_ten_shadows_rescue import TenShadowsRescueTests
        import ten_shadows as ts
        import math
        case=TenShadowsRescueTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.prepare()  # four distinct opposed casts; never assign turn counts or immunity
        gojo,owner,bridge,dm=case.gojo,case.s,case.b,case.dm
        # Shortened clash fixtures leave real burnout on both fighters. Only
        # Gojo actually pays for RCT recovery; Sukuna cannot early-counter.
        self.assertTrue(bridge.apply_command({"type":"player_control","actor_id":gojo.identifier,"active":True})["ok"])
        rec=bridge.apply_command({"type":"rct_ct_recovery","actor_id":gojo.identifier})
        self.assertTrue(rec["ok"],rec)
        owner._player_controlled=False
        reply=bridge.apply_command({"type":"cast_skill","skill":"unlimited_void","actor_id":gojo.identifier})
        self.assertTrue(reply["ok"],reply);field=dm.active[gojo.identifier]
        bridge.advance(.033)
        self.assertTrue(de.void_controlled(owner))
        maho=case.actor(ts.MAHO);self.assertIsNotNone(maho)
        self.assertTrue(bridge.apply_command({"type":"cast_skill","skill":"malevolent_shrine","actor_id":owner.identifier})["reason"]=="void_control")
        def state_lock():
            return next(a for a in bridge.public_state()["actors"] if a["id"]==owner.identifier)["void_controlled"]
        self.assertTrue(state_lock()); self.assertIs(dm.active[gojo.identifier],field)
        for _ in range(140):
            bridge.advance(.033)
            if gojo.identifier not in dm.active: break
        hit=next(e for e in dm.domain_events if e["reason"]=="adapted_blade_contact")
        self.assertEqual(hit["owner"],maho.identifier)
        self.assertAlmostEqual(math.dist(hit["point"],field.center),field.spec.radius,places=3)
        self.assertNotIn(gojo.identifier,dm.active);self.assertFalse(state_lock())

    def test_real_legacy_glass_in_outer_furnace_band_moves_but_outside_does_not(self):
        b=ArenaBridge("shibuya_crossing");self.addCleanup(b.close);g=b.game
        sd._ensure_state(g);pos=g.rasterizer.positions[:len(g._destructible_env_mask)]
        origin=(5.,0.,-4.);d=np.linalg.norm(pos-origin,axis=1)
        soft=g._destructible_env_mask & ~g._bonded_mask & (g._material_min_strength<=.65)
        rim=(d>44)&(d<65)&soft;outer=(d>73)&soft
        self.assertTrue(rim.any());self.assertTrue(outer.any())
        sd.queue_wave(g,"blast",origin,72.,strength=4.2,edge_strength=.55,speed=30.)
        for i in range(52):sd.update(g,1/20)
        self.assertFalse(g.destruction_waves)
        claimed=g._destruction_claimed[:len(pos)]
        self.assertTrue((claimed&rim).any())
        # No unbounded splash on a far intact site.
        self.assertFalse((claimed&((d>88)&soft)).any())
