import math
import unittest

import numpy as np
import web_bridge


class SustainedBlueTest(unittest.TestCase):
    def setUp(self):
        self.b = web_bridge.ArenaBridge("shibuya_crossing")
        self.addCleanup(self.b.close)
        self.d = self.b.director
        self.g = self.b._duelist("gojo_satoru")
        self.s = self.b._duelist("ryomen_sukuna")
        self.g.anchor, self.g.base_y = (-7., -4.), 0.
        self.s.anchor, self.s.base_y = (16., -4.), 0.
        self.b.apply_command(dict(type="player_control", actor_id=self.g.identifier, active=True))
        self.g.ai_cooldown = self.s.ai_cooldown = 999.

    def shot(self, who, skill, at, to):
        return self.b.game.combat_feel.spawn_projectile(who.identifier, who.faction, skill, at, to,
                    power=25., dest_mode="impact", dest_radius=.5, strength=.5)

    def native(self):
        self.shot(self.g, "lapse_blue", (-7.,3.4,-4.), (16.,3.4,-4.))
        self.d.step(self.b, .02)
        return self.d.limitless_orbs[0]

    def focus(self, orb, mode, owner=None):
        return self.b.apply_command(dict(type="blue_focus", actor_id=(owner or self.g).identifier,
                                          field_id=orb["id"], mode=mode))

    def tick(self, n, dt=.02):
        for _ in range(n):
            self.d._step_limitless_orbs(self.b, dt)

    def test_real_player_release_single_anchor_and_tick_only_rechant(self):
        res = self.b.apply_command(dict(type="player_control", actor_id=self.g.identifier, active=True,skill_key="1"))
        self.assertTrue(res["ok"])
        self.assertFalse(self.d.limitless_orbs)
        for _ in range(100):
            self.b.advance(.04)
            if self.d.limitless_orbs and self.d.active_chant is None: break
        self.assertEqual(len(self.d.limitless_orbs),1)
        f=self.d.limitless_orbs[0]
        self.assertEqual(f["owner"],self.g.identifier)
        self.assertGreater(f["remaining"],0)
        self.b.apply_command(dict(type="player_control", actor_id=self.g.identifier, active=True))
        self.assertFalse(self.focus(f,"stronger",self.s)["ok"])
        self.assertFalse(self.focus(f,"softer")["ok"])
        self.assertTrue(self.focus(f,"stronger")["ok"])
        for _ in range(12): self.d._step_limitless_orbs(self.b,0.)
        self.assertAlmostEqual(f["focus"][1],.60)
        self.assertFalse(self.focus(f,"ride")["ok"])
        self.tick(29)
        self.assertEqual(f["level"],1)
        self.tick(1)
        packet=self.b.public_state()["director"]["limitless_orbs"][0]
        self.assertEqual((packet["level"],packet["influence_radius"]),(2,13.))
        self.tick(28)
        self.assertTrue(self.focus(f,"softer")["ok"])
        self.tick(30)
        self.assertEqual(f["level"],1)

    def test_swept_pull_stops_at_new_wall_even_if_open_when_cast(self):
        orb=self.native()
        self.assertGreater(orb["pos"][0],1.)
        game=self.b.game
        raster=game.rasterizer
        n=len(self.b._vector_solid)
        i=int(np.flatnonzero(self.b._vector_solid & (np.abs(raster.positions[:n,0])>30))[0])
        raster.active[i]=game.slash_system.claimed[i]=True
        self.b._vector_half_sizes[i]=.05
        # A 10cm box centered at 2m clears the metric actor's head by
        # 5cm. It must not become an invisible wall; then lower it into
        # the body sweep after the cast and verify ride stops on contact.
        raster.offsets[i]=np.asarray((-4.,2.,-4.))-raster.positions[i]
        self.assertFalse(self.b._player_sweep(self.g).resolve(self.g.anchor,(-3.,-4.))[1])
        raster.offsets[i]=np.asarray((-4.,1.,-4.))-raster.positions[i]
        self.assertTrue(self.focus(orb,"ride")["ok"])
        self.tick(51)
        self.assertGreater(self.g.anchor[0],-7.)
        self.assertLess(self.g.anchor[0],-4.)
        self.assertAlmostEqual(self.g.anchor[1],-4.)
        self.assertFalse(getattr(self.g,"_blue_evasion",False))

    def test_real_carrier_bends_without_duplicates_or_speed_damage_changes(self):
        f=self.native()
        x,y,z=f["pos"]
        at=(x-2.,y,z+3.); to=(x+20.,y,z+3.)
        rival=self.shot(self.s,"dismantle",at,to)
        own=self.shot(self.g,"dismantle",at,to)
        locked=self.shot(self.s,"world_cutting_slash",at,to)
        high=self.shot(self.s,"dismantle",(x-2.,y+15.,z+3.),(x+20.,y+15.,z+3.))
        speed=math.hypot(*rival.velocity)
        before=[q.identifier for q in self.b.game.combat_feel.projectiles]
        self.tick(4)
        self.assertLess(rival.velocity[2],0.)
        self.assertAlmostEqual(math.hypot(*rival.velocity),speed)
        self.assertEqual([own.velocity[2],locked.velocity[2],high.velocity[2]],[0.,0.,0.])
        self.assertEqual(f["bent_count"],1)
        self.assertEqual(before,[q.identifier for q in self.b.game.combat_feel.projectiles])
        self.assertEqual(rival.power,25.)  # the field itself never amplifies or drains damage
        self.b.game.combat_feel.step_projectiles(self.b.game,.02)
        self.assertLess(rival.position[2],at[2])

    def test_sealed_real_facade_blocks_influence_in_both_directions(self):
        from skill_scene_interactions import clear_segment
        f=self.native()
        f["pos"][:]=[34.,3.4,24.]
        self.s.anchor=(37.,24.)
        at=(37.,3.4,24.)
        lane=self.shot(self.s,"dismantle",at,(37.,3.4,32.))
        self.assertFalse(clear_segment(self.b.game,f["pos"],at,reach=8.))
        self.tick(5)
        self.assertEqual(lane.velocity[0],0.)
        self.assertEqual(self.s.anchor,(37.,24.))
        self.assertEqual(f["bent_count"],0)
        self.s.anchor=(33.,21.)
        self.s.faction="neutral"
        self.tick(5)
        self.assertEqual(self.s.anchor,(33.,21.))

    def test_visible_incoming_lane_ai_chants_and_moves_sideways_without_immunity(self):
        f=self.native()
        self.g._player_controlled=False
        # A real, slower incoming bolt along Z; the anchor is lateral along X.
        x,z=self.g.anchor
        shot=self.shot(self.s,"dismantle",(x,3.4,z-7.),(x,3.4,z+3.))
        shot.velocity[:]=[0.,0.,9.]
        self.tick(1)
        self.assertEqual(f["focus"][0],"ride")
        start=self.g.anchor
        self.tick(30)
        self.assertGreater(self.g.anchor[0],start[0])
        self.assertNotIn(self.g.identifier,self.b.invincible_until)

    def test_native_multilane_one_anchor_expiry_death_and_reset(self):
        for off in (-1.,0.,1.):
            self.shot(self.g,"lapse_blue",(-7.,3.4,-4.),(16.,3.4,off-4.)).loadout_cast_id="composed-1"
        self.d.step(self.b,.02)
        self.assertEqual(len(self.d.limitless_orbs),1)
        first=self.d.limitless_orbs[0]["id"]
        self.tick(451)
        self.assertFalse(self.d.limitless_orbs)
        f=self.native()
        self.assertNotEqual(f["id"],first)
        self.assertTrue(self.focus(f,"stronger")["ok"])
        self.g.dead=True
        self.tick(1)
        self.assertFalse(self.d.limitless_orbs)
        self.assertTrue(any(e[1]["phase"]=="interrupted" for e in self.d._hud_events))
        self.d.reset()
        self.assertFalse(self.d.limitless_orbs)
