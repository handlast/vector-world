"""A real player_control request aims in 3D; a spectator/NPC still directs its own duel."""
import math
import unittest

import web_bridge
import shinjuku_duel


class NativeSightTest(unittest.TestCase):
    def setUp(self):
        self.b=web_bridge.ArenaBridge("shibuya_crossing")
        self.addCleanup(self.b.close)
        self.d=self.b.director
        self.g=self.b._duelist("gojo_satoru")
        self.s=self.b._duelist("ryomen_sukuna")
        self.g.anchor,self.s.anchor=(0.,-40.),(8.,-40.)
        self.g.base_y=self.s.base_y=0.
        self.g.ai_cooldown=self.s.ai_cooldown=999.

    def press(self,key,yaw=0.,pitch=0.,actor=None):
        who=actor or self.g
        ack=self.b.apply_command(dict(type="player_control",actor_id=who.identifier,active=True,
                           skill_key=key,view="first_person",yaw=yaw,pitch=pitch))
        self.assertTrue(ack["ok"],ack)
        return self.d.active_chant

    def release(self,chant):
        for _ in range(140):
            self.d.step(self.b,.04)
            if chant.released: return
        self.fail("chant did not release")

    def recover(self):
        for _ in range(24): self.d.step(self.b,.04)

    def test_native_up_side_miss_not_opponent_and_no_forced_backstep_or_hover(self):
        c=self.press("3",pitch=.87)
        self.assertEqual(self.g.anchor,(0.,-40.))
        self.assertFalse(self.d.dash_trails)
        self.assertEqual(c.target_id,"")
        self.s.anchor=(-7.,-40.)
        self.g.anchor=(1.5,-42.)  # legal movement after keypress
        self.g.base_y=1.9  # standing on a different support must survive release & recovery
        self.release(c)
        self.assertEqual(self.g.base_y,1.9)
        shot=next(p for p in self.b.game.combat_feel.projectiles if p.skill_name=="hollow_purple")
        speed=math.hypot(*shot.velocity)
        self.assertGreater(shot.velocity[1]/speed,.57)
        self.assertLess(shot.velocity[2]/speed,-.4)
        self.assertLess(abs(shot.velocity[0]/speed),.04)
        self.assertEqual(tuple(shot.position),c.origin)
        eye=self.b._body_dims(self.g)[0]+1.9
        self.assertLess(shot.position[1],eye)  # real small hand/eye parallax
        self.assertGreater(shot.position[1],eye-.4)
        self.assertGreater(self.d.signature_beams[-1].target[1],c.origin[1])
        hp=self.s.hp
        for _ in range(5): self.b.game.combat_feel.step_projectiles(self.b.game,.035)
        self.assertEqual(self.s.hp,hp)
        self.recover()
        self.assertEqual(self.g.base_y,1.9)

    def prime_elevated_blue(self):
        self.s.anchor=(28.,-40.)
        c=self.press("1",yaw=1.1,pitch=.52);self.release(c)
        orb=next(o for o in self.d.limitless_orbs if o["kind"]=="blue_persistent")
        self.assertGreater(orb["pos"][1],self.b._body_dims(self.g)[0]+2.)
        self.assertLess(orb["pos"][0],self.g.anchor[0]-3.)
        self.assertGreater(c.origin[1],0.)
        # Advance the original Blue projectile too; director-only ticks leave it at the muzzle.
        for _ in range(24):
            self.b.game.combat_feel.step_projectiles(self.b.game,.04)
            self.d.step(self.b,.04)
        return orb

    def test_red_missing_blue_leaves_anchor_and_cannot_immediately_recast(self):
        orb=self.prime_elevated_blue()
        c=self.press("2",yaw=-1.1,pitch=.50);self.release(c)
        for _ in range(24):
            self.b.game.combat_feel.step_projectiles(self.b.game,.04)
            self.d.step(self.b,.04)
        self.assertTrue(any(o["id"]==orb["id"] for o in self.d.limitless_orbs))
        self.assertFalse(any(o["kind"]=="unlimited_purple" for o in self.d.limitless_orbs))
        retry=self.b.apply_command(dict(type="player_control",actor_id=self.g.identifier,active=True,
                                      skill_key="2",view="first_person",yaw=1.1,pitch=.52))
        self.assertFalse(retry["ok"])
        self.assertEqual(retry["reason"],"technique_cooldown")

    def test_fresh_red_crossing_elevated_blue_creates_purple(self):
        orb=self.prime_elevated_blue()
        c=self.press("2",yaw=1.1,pitch=.52);self.release(c)
        for _ in range(12):
            self.b.game.combat_feel.step_projectiles(self.b.game,.04)
            self.d.step(self.b,.04)
        self.assertTrue(any(o["kind"]=="unlimited_purple" for o in self.d.limitless_orbs))
        self.assertFalse(any(o["id"]==orb["id"] for o in self.d.limitless_orbs))

    def test_blue_wall_face_clips_3d_anchor_before_obstructed_opponent(self):
        self.g.anchor=(32.,24.);self.s.anchor=(46.,24.)
        sight=self.b._fps_aim(self.g,dict(view="first_person",yaw=-math.pi/2,pitch=0.))
        dist,obj,wall=self.b._fps_trace(self.g,sight,30.)
        self.assertTrue(wall);self.assertIsNone(obj)
        self.assertLess(dist,9.)
        c=self.press("1",yaw=-math.pi/2);self.release(c)
        o=self.d.limitless_orbs[0]
        self.assertAlmostEqual(o["pos"][0],32.+dist-.30,places=4)
        self.assertAlmostEqual(o["pos"][1],sight.origin[1])
        self.assertAlmostEqual(c.target_pos[0],32.+dist,places=4)
        self.assertEqual(c.target_pos,tuple(self.d.active_chant.target_pos))
        self.assertEqual(self.g.anchor,(32.,24.))

    def test_domains_are_centered_and_do_not_move_casting_player(self):
        self.g.anchor=(0.,-40.);self.s.anchor=(12.,-40.)
        c=self.press("5",yaw=1.2,pitch=.9)
        self.assertEqual(c.target_pos,c.origin)
        self.release(c)
        domain=next(d for d in self.b.game.domain_manager.active.values() if d.owner_id==self.g.identifier)
        self.assertEqual(tuple(c.target_pos),tuple(domain.center))
        self.assertEqual((domain.center[0],domain.center[2]),self.g.anchor)
        self.assertEqual(self.g.anchor,(0.,-40.))
        self.assertFalse(self.d.dash_trails)

    def test_world_slash_requires_progress_but_keeps_deliberately_missed_aim(self):
        command = dict(type="player_control",active=True,actor_id=self.s.identifier,skill_key="6",
                       view="first_person",yaw=.35,pitch=.62)
        self.assertEqual(self.b.apply_command(command)["reason"],"world_slash_locked")
        for skill in ("dismantle","cleave","dismantle","cleave","dismantle"):
            shinjuku_duel.record_completed_duel_skill(self.s,self.g,skill)
        c=self.press("6",actor=self.s,yaw=.35,pitch=.62)
        self.assertTrue(shinjuku_duel.world_slash_ready(self.s,self.g))
        self.g.anchor=(24.,-40.)  # acquired Gojo now moved opposite the intended lane
        self.release(c)
        shot=self.b.game.combat_feel.projectiles[-1]
        self.assertEqual(shot.skill_name,"world_cutting_slash")
        self.assertEqual(self.s._duel_slash_progress, (self.g.identifier, 0, 0))
        self.assertEqual(self.b.apply_command(command)["reason"], "world_slash_locked")
        self.assertEqual(shot.slash_lock,(c.origin,c.target_pos))
        self.assertLess(shot.velocity[0],0.)
        self.assertGreater(shot.velocity[1],0.)
        self.assertLess(shot.velocity[2],0.)
        self.assertLess(c.target_pos[0],self.s.anchor[0])
        self.assertNotEqual(c.target_pos[0],self.g.anchor[0])

    def test_world_slash_interruption_does_not_spend_progress(self):
        for skill in ("dismantle","cleave","dismantle","cleave","dismantle"):
            shinjuku_duel.record_completed_duel_skill(self.s,self.g,skill)
        c=self.press("6",actor=self.s)
        self.s.stagger_remaining=1.0
        self.d._release_chant(self.b,c)
        self.assertFalse(c.released)
        self.assertTrue(shinjuku_duel.world_slash_ready(self.s,self.g))
        self.assertFalse(any(p.skill_name == "world_cutting_slash" for p in self.b.game.combat_feel.projectiles))

    def test_furnace_flies_along_player_pitch_without_unearned_hit_feedback(self):
        c=self.press("3",actor=self.s,yaw=-1.2,pitch=.45)
        hp=self.g.hp
        self.release(c)
        p=self.b.game.combat_feel.projectiles[-1]
        self.assertEqual(p.skill_name,"fuga_flame")
        speed=math.hypot(*p.velocity)
        self.assertGreater(p.velocity[0]/speed,.68)
        self.assertGreater(p.velocity[1],0.)
        for _ in range(5): self.b.game.combat_feel.step_projectiles(self.b.game,.035)
        self.assertEqual(self.g.hp,hp)
        self.assertFalse(self.d.dash_trails)

    def test_uncontrolled_actor_still_tracks_target_and_uses_original_choreography(self):
        self.assertTrue(self.d.start_chant(self.b,self.g,"lapse_blue",self.s))
        c=self.d.active_chant
        self.assertIsNone(c.fps_direction);self.assertEqual(c.target_id,self.s.identifier)
        self.assertTrue(self.d.dash_trails)
        self.d.step(self.b,.04)
        self.assertGreater(self.g.base_y,0.)
        self.assertEqual((c.target_pos[0],c.target_pos[2]),self.s.anchor)
