import math
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import numpy as np
import web_bridge

class FpsAimTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b=web_bridge.ArenaBridge("shibuya_crossing")
        cls.addClassCleanup(cls.b.close)

    def setUp(self):
        self.g=self.b._duelist("gojo_satoru"); self.s=self.b._duelist("ryomen_sukuna")
        self.g.anchor,self.s.anchor=(-2.,-4.),(.5,-4.)
        self.g.base_y=self.s.base_y=0.;self.g._player_controlled=True
        self.g._vector_loadout=None;self.g._player_combo_idx=0
        self.b.game.combat_feel.projectiles.clear()

    def fire(self,yaw=-math.pi/2,pitch=-.17,**extras):
        return self.b.apply_command(dict(type="player_attack",actor_id=self.g.identifier,
                                    view="first_person", yaw=yaw, pitch=pitch, **extras))

    def test_misses_do_not_home_snap_or_advance_combo(self):
        hp=self.s.hp
        original=self.g.anchor
        for yaw,pitch in ((0.,0.),(math.pi/2,0.),(-math.pi/2,1.25)):
            r=self.fire(yaw,pitch,target_id=self.s.identifier,origin=[900,0,0])
            self.assertFalse(r["ok"]);self.assertEqual(self.g.anchor,original)
        self.s.anchor=(35.,-4.)
        self.assertFalse(self.fire()["ok"]);self.assertEqual(self.g.anchor,original)
        self.assertEqual(self.s.hp,hp);self.assertEqual(self.g._player_combo_idx,0)
        self.assertFalse(self.b.director.dash_trails)
        self.assertEqual(self.b.apply_command({"type":"player_attack","actor_id":self.g.identifier})["reason"],"aim_required")
        with self.assertRaises(ValueError): self.fire(float('nan'))

    def test_damage_callout_is_a_measured_hit_not_an_aim_miss_or_animated_origin(self):
        feel = self.b.game.combat_feel
        feel.floating_texts.clear()
        hp = self.s.hp
        self.assertFalse(self.fire(yaw=0.)["ok"])
        self.assertFalse(self.b.public_state()["floating_texts"])
        with patch("melee_combos._roll_passive_black_flash", return_value=False):
            self.assertTrue(self.fire()["ok"])
        cue, = self.b.public_state()["floating_texts"]
        self.assertEqual(cue["target_id"], self.s.identifier)
        self.assertAlmostEqual(cue["damage"], hp-self.s.hp)
        feel.step_feel_timers(.11)
        later, = self.b.public_state()["floating_texts"]
        self.assertEqual((cue["id"],cue["pos"]), (later["id"],later["pos"]))
        self.assertLess(later["remaining"], cue["remaining"])
        self.assertNotEqual(feel.floating_texts[0].position[1], cue["pos"][1])  # ASCII still rises.

    def test_real_combo_hits_only_frontmost_target_never_moves_owner(self):
        hp=self.s.hp;original=self.g.anchor
        for step in range(1,5):
            r=self.fire();self.assertTrue(r["ok"],r)
            self.assertEqual((r["target"],r["combo_step"]),(self.s.identifier,step))
            self.assertLess(r["contact"][0],self.s.anchor[0])
            self.assertEqual(self.g.anchor,original)
        self.assertLess(self.s.hp,hp)
        other=SimpleNamespace(**{k:getattr(self.s,k) for k in
                              ("name","alive","roster_visible","faction","size","preset","base_y") if hasattr(self.s,k)})
        other.identifier="other";other.anchor=(-.6,-4.)
        ray=self.b._fps_aim(self.g,dict(view='first_person',yaw=-math.pi/2,pitch=-.17))
        with patch.dict(self.b.game.roster.actors,{"other":other}):
            self.assertIs(self.b._fps_trace(self.g,ray,3.5)[1],other)

    def test_visible_thin_relocated_vector_occludes_then_removed_block_stops_occluding(self):
        b=self.b;raster=b.game.rasterizer; mask=b.game.slash_system.claimed
        n=len(b._vector_solid)
        i=int(np.flatnonzero(b._vector_solid & (raster.positions[:n,0]>30))[0])
        offset,half,claimed,active=raster.offsets[i].copy(),b._vector_half_sizes[i],mask[i],raster.active[i]
        try:
            sight=self.b._fps_aim(self.g,dict(view='first_person',yaw=-math.pi/2,pitch=-.17))
            raster.offsets[i]=np.array(sight.point(.77))-raster.positions[i]
            b._vector_half_sizes[i]=.018;mask[i]=True;raster.active[i]=True
            hp=self.s.hp;self.assertEqual(self.fire()["reason"],"path_blocked");self.assertEqual(self.s.hp,hp)
            raster.active[i]=False
            self.assertEqual(self.fire()["target"],self.s.identifier)
        finally:
            raster.offsets[i],b._vector_half_sizes[i],mask[i],raster.active[i]=offset,half,claimed,active

    def test_equipped_lmb_splits_around_crosshair_not_nearest_foe(self):
        reply=self.b.apply_command(dict(type="set_loadout",actor_id=self.g.identifier,slot="LMB",
                               components=["dismantle","multicast_split"]))
        self.assertTrue(reply["ok"])
        self.assertTrue(self.fire(0.,.3)["ok"])
        shots=self.b.game.combat_feel.projectiles
        self.assertEqual(len(shots),3)
        center=shots[1];v=np.array(center.velocity);v/=np.linalg.norm(v)
        np.testing.assert_allclose(v,[0,math.sin(.3),-math.cos(.3)],atol=1e-6)
        self.assertEqual(tuple(center.position),(-2.,self.b._body_dims(self.g)[0],-4.))
        self.assertEqual(self.g.anchor,(-2.,-4.))

    def test_melee_off_crosshair_cannot_hit_with_black_flash_or_cleave(self):
        hp=self.g.hp
        for key in ("2","4"):
            r=self.b.apply_command(dict(type="player_control",actor_id=self.s.identifier,active=True,
                                        view="first_person",yaw=0.,pitch=.15,skill_key=key))
            if key=="2":
                self.assertTrue(r["ok"]);self.b.game.elapsed+=.41;self.b._advance_manual_cleave()
            else:
                self.assertFalse(r["ok"])
            self.assertEqual(self.g.hp,hp)
        r=self.b.apply_command(dict(type="player_control",actor_id=self.s.identifier,active=True,
                                    view="first_person",yaw=0.,pitch=.2,skill_key="1"))
        self.assertTrue(r["ok"]);self.assertNotIn("variant",r)
        self.assertLess(self.b.game.combat_feel.projectiles[-1].velocity[2],0)

if __name__=="__main__":
    unittest.main()
