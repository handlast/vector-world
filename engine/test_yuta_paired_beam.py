"""The live slot and AI both use the exact same two-person eligibility."""
import math
import unittest
from unittest.mock import patch

import actor_cues
import boss_ai
import yuta_combat as y
from web_bridge import ArenaBridge


class BeamPlaytest(unittest.TestCase):
    def setUp(self):
        self.b = ArenaBridge("shibuya_scramble", materials1024=True, fighter="yuta", pilot=True)
        self.addCleanup(self.b.close)
        self.g = self.b.game
        self.y = self.b._duelist(y.YUTA)
        self.s = self.b._duelist("ryomen_sukuna")
        self.y.anchor, self.s.anchor = (-7., -4.), (4., -4.)
        self.y.base_y = self.s.base_y = 0.
        self.g.elapsed = 2.
        self.assertTrue(y.summon(self.g, self.y))
        self.r = y.companion(self.g, self.y)
        self.r.anchor = (-5., -2.)
        self.r.base_y = 0.

    def cast(self):
        return self.b.apply_live_command({"type": "player_control", "active": True, "actor_id": self.y.identifier,
                                          "skill_key": "3", "view": "first_person", "yaw": -math.pi/2,
                                          "pitch": -.06})

    def step(self, dt):
        self.g.elapsed += dt
        y.advance(self.b)

    def test_near_idle_pair_has_two_windups_and_one_hit(self):
        hp = self.s.hp
        self.assertTrue(self.cast()["ok"])
        for a in (self.y, self.r):
            self.assertEqual(actor_cues.sample(a,self.g.elapsed)["stage"], "windup")
            self.assertEqual(actor_cues.sample(a,self.g.elapsed)["skill"], y.BEAM)
        self.step(.35)
        self.assertEqual(self.s.hp, hp)
        with patch.object(boss_ai, "_apply_damage_to_actor", wraps=boss_ai._apply_damage_to_actor) as damage:
            self.step(.3)
            self.assertEqual(damage.call_count, 1)
        self.assertLess(self.s.hp,hp)
        for a in (self.y,self.r):
            self.assertEqual(actor_cues.sample(a,self.g.elapsed)["stage"], "release")
        self.assertIsNone(self.r._pair_assist)

    def test_start_rejects_far_blocked_or_busy_partner(self):
        origin = self.r.anchor
        self.r.anchor = (2.,-1.)
        self.assertEqual(self.cast()["reason"], "rika_out_of_link")
        self.r.anchor = origin
        with patch("yuta_combat.scene.clear_segment", return_value=False):
            self.assertEqual(self.cast()["reason"], "rika_link_blocked")
        self.r.ai_pending_skill, self.r.ai_telegraph = y.CLAW, .12
        self.assertEqual(self.cast()["reason"], "rika_busy")
        self.assertEqual(self.r.ai_pending_skill, y.CLAW)

    def test_partner_leaving_range_or_control_during_windup_cancels_before_spend(self):
        for failure in ("rika_out_of_link", "rika_interrupted"):
            with self.subTest(failure=failure):
                self.r.anchor = (-5.,-2.)
                self.r.time_lock_remaining = 0.
                self.assertTrue(self.cast()["ok"])
                hp = self.s.hp
                ce = getattr(self.y,"_domain_energy_spent",0.)
                if failure == "rika_out_of_link":
                    self.r.anchor = (3., -2.)
                else:
                    self.r.time_lock_remaining = .8
                self.step(.65)
                self.assertEqual(self.s.hp,hp)
                self.assertEqual(getattr(self.y,"_domain_energy_spent",0.),ce)
                self.assertIsNone(self.r._pair_assist)
                self.assertIsNone(self.y._pair_cast)
                self.assertEqual(y.status(self.g,self.y)["beam_cancel"], failure)

    def test_ai_pick_and_release_cannot_make_a_solo_beam(self):
        self.y._player_controlled = False
        self.s.anchor = (38.,-4.)
        prof = boss_ai.resolve_profile(self.y)
        self.g.domain_manager.can_expand = lambda a: False
        self.r.anchor = (9.,-2.)
        self.assertEqual(y.pick(self.y,self.s,prof,game=self.g), "")
        self.r.anchor = (-5.,-2.)
        with patch("yuta_combat.scene.clear_segment", return_value=True):
            self.assertEqual(y.pick(self.y,self.s,prof,game=self.g), y.BEAM)
            self.assertFalse(y.ai_release(self.g,self.y,self.s,y.BEAM), "no companion receipt")
            self.assertIsNotNone(y.coordinate_beam(self.g,self.y))
            self.r.ai_telegraph = .23
            self.r.ai_pending_skill = y.POUND
            self.assertFalse(y.ai_release(self.g,self.y,self.s,y.BEAM))
            self.assertEqual(self.r.ai_pending_skill,y.POUND)
            self.r.ai_telegraph = 0.
            self.assertIsNotNone(y.coordinate_beam(self.g,self.y))
            hp = self.s.hp
            self.g.elapsed += y.MOVES[y.BEAM][1]
            self.assertTrue(y.ai_release(self.g,self.y,self.s,y.BEAM))
            self.assertLess(self.s.hp,hp)
            self.assertIsNone(self.r._pair_assist)
