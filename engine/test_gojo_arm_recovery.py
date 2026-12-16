"""A severed arm is an actual gameplay state, not a permanent hidden rig."""
import math
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

import arm_recovery
import body_links
import melee_combos
from web_bridge import ArenaBridge
from world_boss import MonsterActor


class ArmRecoveryTest(TestCase):
    def test_focus_first_arm_swing_with_it_then_regrow_other_at_full_hp(self):
        b = ArenaBridge("shibuya_scramble")
        self.addCleanup(b.close)
        g, s = b._duelist("gojo_satoru"), b._duelist("ryomen_sukuna")
        g.anchor, g.base_y = (-7., -4.), 0.
        s.anchor, s.base_y = (-5., -4.), 0.

        def command(kind, **extra):
            return b.apply_command({"type": kind, "actor_id": g.identifier, **extra})

        def snapshot():
            return next(a for a in b.public_state()["actors"] if a["id"] == g.identifier)

        def punch(yaw):
            return command("player_attack", view="first_person", yaw=yaw, pitch=-.15)

        self.assertTrue(command("player_control", active=True)["ok"])
        body_links.record_hit(b.game, g, "cleave", 78., parts=["UpperArm_L"])
        b.game.elapsed += .01
        body_links.record_hit(b.game, g, "cleave", 78., parts=["UpperArm_R"])
        before = s.hp
        missed = punch(math.pi/2)
        self.assertEqual(missed["motion"], "aerial_downward_kick")
        self.assertEqual(s.hp, before)
        with patch("melee_combos._roll_passive_black_flash", return_value=False), \
             patch.object(b._manual_blue, "consume_for_punch") as consume, \
             patch.object(b, "_cast_loadout_slot") as cast:
            g._vector_loadout = {"LMB": "reserved"}
            kick = punch(-math.pi/2)
            g._vector_loadout = None
            cast.assert_not_called()
            consume.assert_not_called()
        self.assertTrue(kick["ok"], kick)
        self.assertEqual(kick["action"], "combo_kick")
        self.assertEqual(kick["motion"], "aerial_downward_kick")
        self.assertEqual(before - s.hp, 26.)
        self.assertNotIn("imbued", kick)
        before = s.hp
        self.assertEqual(snapshot()["domain_status"]["arm_rct"],
                         {"zone": "arm_left", "remaining": 2.4, "can_focus": True})
        self.assertTrue(command("rct_arm_recovery")["ok"])
        for _ in range(15):
            b.director._step_gojo_limitless_and_rct(b, .05)
        self.assertFalse(command("rct_arm_recovery")["ok"])
        self.assertEqual(len(snapshot()["body_breaks"]), 2)
        b.director._step_gojo_limitless_and_rct(b, .05)
        self.assertEqual(snapshot()["body_breaks"], ["arm_right"])
        miss = punch(math.pi/2)
        self.assertFalse(miss["ok"])
        self.assertEqual(miss["motion"], "wingchun_left_punch")
        self.assertEqual(b.director.actor_actions[g.identifier].motion, miss["motion"])
        self.assertEqual(s.hp, before)
        with patch("melee_combos._roll_passive_black_flash", return_value=False):
            hit = punch(-math.pi/2)
        self.assertTrue(hit["ok"], hit)
        self.assertEqual(hit["motion"], miss["motion"])
        self.assertEqual(hit["combo_step"], 2)
        self.assertLess(s.hp, before)
        g._player_controlled = False
        for _ in range(48):
            b.director._step_gojo_limitless_and_rct(b, .05)
        self.assertFalse(snapshot()["body_breaks"])
        self.assertNotIn("arm_rct", snapshot()["domain_status"])
        self.assertEqual(g.hp, g.max_hp)

    def test_shared_contact_keeps_non_gojo_kicks_inside_their_normal_damage_budget(self):
        b = ArenaBridge("shibuya_scramble")
        self.addCleanup(b.close)
        g = b._duelist("gojo_satoru")
        for preset, motion in (("ryomen_sukuna", "shrine_slash_kick"), ("mahoraga", "aerial_downward_kick")):
            a = MonsterActor("a", preset, (0, 0), (), 0, 500, 500)
            a.severed_parts.update(("arm_left", "arm_right", "mahoraga-leg-right"))
            hp = g.hp
            with patch("melee_combos._roll_passive_black_flash", return_value=False):
                hit = melee_combos.resolve_melee_contact(b.game, a, g, (0., 1., 0.), imbued_skill="reversal_red")
            self.assertEqual(hit["motion"], motion)
            self.assertEqual(hit["action"], "combo_kick")
            self.assertNotIn("imbued", hit)
            self.assertEqual(hp - g.hp, melee_combos.get_melee_kit(preset)[0].damage)
            a.severed_parts.add("mahoraga-leg-left")
            self.assertFalse(melee_combos.can_swing(a))

    def test_focus_cannot_bypass_or_accidentally_pay_burnout_cost(self):
        b = ArenaBridge("shibuya_scramble")
        self.addCleanup(b.close)
        g = b._duelist("gojo_satoru")
        g._player_controlled = True
        body_links.record_hit(b.game, g, "cleave", 78., parts=["UpperArm_R"])
        g.domain_burnout = 2.
        hp = g.hp
        self.assertFalse(b.apply_command({"type": "rct_arm_recovery", "actor_id": g.identifier})["ok"])
        self.assertEqual(g.hp, hp)
        self.assertEqual(g.domain_burnout, 2.)
        cost = b.apply_command({"type": "rct_ct_recovery", "actor_id": g.identifier})
        self.assertEqual(cost["hp_cost"], 55)
        self.assertEqual(hp - g.hp, 55)
        self.assertEqual(arm_recovery.status(g)["remaining"], 2.4)
        self.assertEqual(body_links.broken(g), {"arm_right"})

    def test_restore_only_one_side_then_allow_fresh_damage_without_resurrecting(self):
        a = MonsterActor("a", "gojo_satoru", (0, 0), (0, 1, 2), 0, 500, 500)
        a.part_glyphs = {"UpperArm_L": (1,), "UpperArm_R": (2,)}
        raster = SimpleNamespace(positions=np.array([[0.,0,0],[1,2,0],[0,3,0]]), offsets=np.ones((3,3)))
        game = SimpleNamespace(elapsed=1., rasterizer=raster)
        body_links.record_hit(game, a, "cleave", 80., parts=list(a.part_glyphs))
        a.cut_offsets = {1: (1., 1., 1.), 2: (1., 1., 1.)}
        a.severed_parts.update(a.part_glyphs)
        a.part_damage.update(dict.fromkeys(a.part_glyphs, 80.))
        a.severed_drop.update(dict.fromkeys(a.part_glyphs, .3))
        a._void_lock_sources = {"test"}
        arm_recovery.advance(game, a, 3.)
        self.assertEqual(arm_recovery.status(a)["remaining"], 2.4)
        a._void_lock_sources.clear()
        self.assertTrue(body_links.restore_arm(a, "arm_left", raster))
        self.assertFalse(body_links.restore_arm(a, "arm_left", raster))
        self.assertEqual(set(a.detached_glyphs), {"arm_right"})
        self.assertEqual(set(a.cut_offsets), {2})
        self.assertEqual(set(a.link_damage), {"arm_right"})
        self.assertEqual(set(a.part_damage), {"UpperArm_R"})
        self.assertEqual(set(a.severed_drop), {"UpperArm_R"})
        np.testing.assert_array_equal(raster.offsets[:,0], [1., 0., 1.])
        body_links.record_hit(game, a, "cleave", 1., parts=["UpperArm_L"])
        self.assertEqual(body_links.broken(a), {"arm_right"})
        body_links.record_hit(game, a, "world_cutting_slash", a.apply_hp_damage(a.hp))
        arm_recovery.advance(game, a, 4.)
        self.assertFalse(body_links.restore_arm(a, "arm_right", raster))
        self.assertEqual(body_links.broken(a), {"arm_right", "waist"})
