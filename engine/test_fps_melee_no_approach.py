import math
import unittest

import web_bridge


class FpsMeleeNoApproach(unittest.TestCase):
    def test_aimed_attack_out_of_range_does_not_move_player_or_target(self):
        b=web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(b.close)
        gojo,sukuna=(b._duelist(p) for p in ("gojo_satoru","ryomen_sukuna"))
        gojo.anchor=(0.,-8.)
        sukuna.anchor=(0.,1.)
        gojo.base_y=sukuna.base_y=0.
        hp=sukuna.hp
        r=b.apply_command({"type":"player_attack","actor_id":gojo.identifier,
                           "yaw":math.pi,"pitch":0.,"view":"first_person"})
        self.assertFalse(r["ok"])
        self.assertEqual(r["reason"],"target_out_of_reach")
        self.assertEqual(tuple(gojo.anchor),(0.,-8.))
        self.assertEqual(tuple(sukuna.anchor),(0.,1.))
        self.assertEqual(sukuna.hp,hp)
