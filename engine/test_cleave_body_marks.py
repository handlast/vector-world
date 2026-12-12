"""Actor-cut marks come from authored, scaled, yawed body collision parts."""
import math
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import boss_ai
import cleave_body_marks as marks
import slash_charge
import web_bridge


def hostile(a,b):
    return a!=b


class VolumeTest(unittest.TestCase):
    @staticmethod
    def actor(name, anchor, *, visible=True, alive=True, y=.0, size=1.):
        return SimpleNamespace(
            identifier=name,preset="gojo_satoru",anchor=anchor,base_y=y,
            roster_visible=visible,alive=alive,faction=name,size=size,center_height=3.8,
        )

    def test_lower_legs_do_not_fill_fake_proxy_volume(self):
        attacker,target=self.actor("a",(0,5)),self.actor("b",(0,0))
        line=((0.,.09,2.),(0.,.09,-2.))
        self.assertIsNotNone(slash_charge.first_body(*line,[target],width=0,allowed=lambda _a:True))
        self.assertIsNone(marks.part_contact(*line,target,[attacker,target],hostile))
        scale=marks.ARENA_UNITS_PER_METRE
        foot=marks._profile(target)["Foot_L"]
        xx=(foot[0]+foot[3])*.5*scale
        hit=marks.part_contact((xx,.09,2.),(xx,.09,-2.),target,[attacker,target],hostile)
        _,point,payload=hit
        self.assertEqual(payload["body_part"],"Foot_L")
        self.assertEqual(payload["body_uv"][2],1.0)
        self.assertEqual(payload["body_normal"],[0,0,1])
        self.assertAlmostEqual(point[2],foot[5]*scale)

    def test_yaw_and_scale_apply_and_friendly_hidden_dead_are_not_chopped(self):
        attacker=self.actor("a",(13.,5.))
        target=self.actor("bad",(10.,5.),y=1.,size=1.8)
        scale=marks.ARENA_UNITS_PER_METRE*1.8
        Torso=marks._profile(target)["Torso"]
        y=1.+scale*(Torso[1]+Torso[4])*.5
        a,b=(13.,y,5.),(10.,y,5.)
        fake=SimpleNamespace(
            roster=SimpleNamespace(actors={x.identifier:x for x in [
                attacker,target,self.actor("a",(12.,5.)),
                self.actor("dead",(12.,5.),alive=False),self.actor("hidden",(12.,5.),visible=False)]}),
            collision=SimpleNamespace(blocked_3d=lambda *_a,**_k: False),
        )
        chosen=marks.first_ordinary_body(fake,attacker,a,b,.12,hostile)
        self.assertIs(chosen[1],target)
        payload=chosen[3][2]
        self.assertEqual(payload["body_part"],"Torso")
        self.assertEqual(payload["body_normal"],[0,0,1])
        self.assertAlmostEqual(chosen[2][0],10+scale*Torso[5])
        fake.collision.blocked_3d=lambda x,*_a,**_k: x>12
        self.assertIsNone(marks.ordinary_attachment(fake,attacker,target,a,b,.12,hostile))

    def test_web_marks_do_not_cross_a_wall_or_stamp_an_immune_body(self):
        attacker,target=self.actor("a",(0,5)),self.actor("b",(0,0))
        target.adaptation_immune={"slash"}
        emitted=[]
        fake=SimpleNamespace(roster=SimpleNamespace(actors={"a":attacker,"b":target}),
            combat_feel=SimpleNamespace(observe_skill_contact=lambda *a,**kw:emitted.append((a,kw))),
            collision=SimpleNamespace(blocked_3d=lambda *_a,**_k: False))
        foot=marks._profile(target)["Foot_L"]
        xx=(foot[0]+foot[3])*.5*marks.ARENA_UNITS_PER_METRE
        lane=[((xx,0.,2.),(xx,0.,-2.))]
        marks.emit_spiderweb_marks(fake,attacker,lane,1,1.0,hostile)
        self.assertFalse(emitted)
        target.adaptation_immune.clear()
        fake.collision.blocked_3d=lambda x,y,z,**_k: 1.0<z<1.8
        marks.emit_spiderweb_marks(fake,attacker,lane,1,1.0,hostile)
        self.assertFalse(emitted)

    def test_dismantle_probe_respects_finite_reach_and_thin_vector_cover(self):
        attacker,target=self.actor("a",(0,5)),self.actor("b",(0,0))
        fake=SimpleNamespace(roster=SimpleNamespace(actors={"a":attacker,"b":target}),
            collision=SimpleNamespace(blocked_3d=lambda *_a,**_k:False))
        form=lambda end:marks.dismantle_attachment(fake,attacker,target,(0.,4.55,5.),end,.65,hostile)
        self.assertIsNone(form((0.,4.55,1.19)))
        self.assertEqual(form((0.,4.55,0.))[2]["body_part"],"Torso")
        fake.collision.vector_buildings=object()
        with patch("surface_cut.first_face", return_value=(.4,2,1.)):
            self.assertIsNone(form((0.,4.55,0.)))


class RoofReceiptTest(unittest.TestCase):
    def setUp(self):
        self.arena=web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(self.arena.close)
        self.game=self.arena.game
        self.caster=self.arena._duelist("ryomen_sukuna")
        self.target=self.arena._duelist("gojo_satoru")
        self.caster.anchor=(-69.8,18.)
        self.caster.base_y=self.game.collision.support_height(-69.8,65,18.)
        self.caster._player_controlled=True
        self.target.base_y=self.caster.base_y
        self.target.domain_burnout=1.
        self.feel=self.game.combat_feel

    def test_ordinary_lock_on_mark_uses_actual_chest_face(self):
        self.target.anchor=(-66.2,18)
        old=self.target.hp
        self.assertTrue(self.arena.apply_command({"type":"cast_skill","skill":"cleave"})["ok"])
        mark,=self.feel.skill_contacts
        self.assertEqual(mark["kind"],"actor_hit")
        self.assertEqual(mark["target_id"],self.target.identifier)
        self.assertEqual(mark["body_part"],"Torso")
        self.assertEqual(mark["body_normal"],[0,0,1])
        self.assertGreater(mark["damage"],0)
        self.assertLess(self.target.hp,old)

    def test_dismantle_lock_on_projectile_stamps_once_on_the_mesh(self):
        self.target.anchor=(-63.8,18.)
        before=self.target.hp
        self.assertTrue(self.arena.apply_command({"type":"cast_skill","skill":"dismantle"})["ok"])
        for _ in range(20):
            self.feel.step_projectiles(self.game,1/60)
        hit,=self.arena.public_state()["skill_contacts"]
        self.assertEqual((hit["skill"],hit["kind"],hit["target_id"]),
                         ("dismantle","actor_hit",self.target.identifier))
        self.assertEqual(hit["body_part"],"Hips")
        self.assertEqual(hit["body_normal"],[0,0,1])
        self.assertLess(self.target.hp,before)

    def test_legacy_ai_close_dismantle_uses_release_line(self):
        self.target.anchor=(-63.8,18.)
        profile=boss_ai.resolve_profile(self.caster)
        with patch("scene_destruction.destroy", return_value=0):
            damage=boss_ai._resolve_skill_hit(self.game,self.caster,self.target,"dismantle",profile)
        hit,=self.feel.skill_contacts
        self.assertGreater(damage,0)
        self.assertEqual((hit["skill"],hit["kind"],hit["body_part"]),
                         ("dismantle","actor_hit","Hips"))

    def _web(self):
        command={"type":"slash_charge","actor_id":self.caster.identifier,"view":"first_person",
                 "skill":"cleave","yaw":-math.pi/2,"pitch":-.94}
        self.assertTrue(self.arena.apply_command(dict(command,phase="start"))["ok"])
        self.game.elapsed+=1.2
        reply=self.arena.apply_command(dict(command,phase="release"))
        self.assertEqual(reply["outcome"],"spiderweb")

    def test_web_marks_real_foot_not_air_or_other_hp(self):
        self.target.anchor=(-65.1,18.323)
        HP=self.caster.hp,self.target.hp
        self._web()
        web,mark=self.feel.skill_contacts
        self.assertEqual(mark["kind"],"spiderweb_actor_contact")
        self.assertEqual(mark["web_seq"],web["seq"])
        self.assertEqual(mark["target_id"],self.target.identifier)
        self.assertEqual(mark["body_part"],"Foot_R")
        self.assertAlmostEqual(mark["point"][1],self.target.base_y+.065,places=3)
        self.assertEqual(mark["damage"],0.0)
        self.assertEqual(HP,(self.caster.hp,self.target.hp))
        self.game.elapsed+=.4
        self.target.base_y+=1.0
        self._web()
        self.assertEqual([e["kind"] for e in self.feel.skill_contacts],
            ["spiderweb","spiderweb_actor_contact","spiderweb"])
        self.assertEqual(HP,(self.caster.hp,self.target.hp))


if __name__=="__main__":
    unittest.main()
